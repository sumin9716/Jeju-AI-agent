"""브로커 쪽 포트(6.3절). 구현: 자체 클라이언트, 스타터킷 어댑터, 시뮬레이터용 가짜.

서비스는 이 프로토콜만 안다. 와이어 형식(TR 식별자·경로·헤더·필드 이름)은 어댑터 안에만 있고
이 파일에는 없다. 포트가 주고받는 것은 `core` 모델과 기본 타입뿐이다.

공통 규칙
- 밖으로 내는 예외는 `core/errors.py`의 브로커 오류뿐이다(전송 계층 예외를 그대로 흘리지 않는다).
- 조회는 **모든 페이지가 성공해야** 값을 돌려준다. 일부만 읽은 결과는 없다.
- 주문·취소는 호출 한 번에 HTTP 요청이 최대 한 번이다. 재전송 여부는 실행 서비스가 정한다.
- 시도마다 호출 기록 한 행을 남긴다. 주문·취소의 기록은 결과(`OrderAck.call`)나 예외
  (`BrokerError.call_log`)에 붙여 돌려주고, 그 밖의 기록은 구현이 로그 큐에 넣는다.
"""

from collections.abc import Awaitable, Callable, Mapping
from datetime import date, datetime
from typing import Protocol, runtime_checkable

from pydantic import Field, SecretStr

from kiwoom_agent.core.enums import CallLane, CallPriority, KiwoomEnv, Market, WsState
from kiwoom_agent.core.model import NonEmptyStr, Value
from kiwoom_agent.core.models_account import (
    AccountIdentity,
    BalanceEvent,
    CashBalance,
    HoldingsSnapshot,
)
from kiwoom_agent.core.models_market import (
    Bar,
    BookTop,
    Instrument,
    Quote,
    SessionEvent,
    ViEvent,
    WatchPlan,
    WatchReport,
)
from kiwoom_agent.core.models_trading import (
    BrokerOrder,
    CancelAck,
    CancelRequest,
    FillsSnapshot,
    OpenOrdersSnapshot,
    OrderAck,
    OrderEvent,
    OrderRequest,
)
from kiwoom_agent.core.timeutil import UtcDateTime

# --------------------------------------------------------------------------- 값


class AccessToken(Value):
    """접근 토큰. 값은 `SecretStr`이라 repr·로그·직렬화에 드러나지 않는다."""

    value: SecretStr
    env: KiwoomEnv
    issued_at: UtcDateTime
    expires_at: UtcDateTime

    def usable(self, now: datetime, margin_s: float = 0.0) -> bool:
        """만료까지 `margin_s`초 넘게 남았는가."""
        return (self.expires_at - now).total_seconds() > margin_s


class LearnedLimit(Value):
    """유량 거절에서 학습한 TR별 호출 간격."""

    api_id: NonEmptyStr
    lane: CallLane
    base_interval_ms: int = Field(ge=0)  # 설정된 간격
    interval_ms: int = Field(ge=0)  # 지금 적용 중인 간격(학습으로 늘어난 값)
    advertised_limit_n: int | None = None  # 서버가 알려 준 초당 건수(알 때)
    hits: int = Field(default=0, ge=0)  # 유량 거절 횟수
    learned_at: UtcDateTime | None = None


# --------------------------------------------------------------------------- REST


class BrokerPort(Protocol):
    """브로커 REST 전체.

    기한: `deadline_at`이 None이면 구현이 설정의 전체 기한을 쓴다(조회 20초, 주문 12초가 기본).
    기한 안에 끝내지 못하면 조회는 `BrokerAmbiguous`(보냈을 수 있음) 또는 `BrokerNotSent`
    (limiter·차단기에서 끝남)로 끝난다. 내장 `TimeoutError`는 밖으로 나오지 않는다.

    공통 오류: `BrokerNotSent`, `BrokerAmbiguous`, `BrokerRejected`, `BrokerRateLimited`,
    `BrokerAuthExpired`, `BrokerAuthFatal`, `BrokerMaintenance`, `BrokerUnavailable`,
    `WireContractError`(응답에 필수 값이 없음 — 닫힌 실패).
    """

    async def ensure_session(self) -> None:
        """쓸 수 있는 세션(유효한 토큰)을 보장한다. 멱등이며 여러 번 불러도 발급은 간격당 한 번이다.

        킷 구현(수준 B)은 토큰만으로 성공하지 않는다. 서버와 키를 킷이 고르므로, 킷 토큰의 계좌가
        `KIWOOM_ENV`의 서버에 있음을 조회로 증명한 뒤에만 성공한다(서버 증명, 6.6절). 다른 서버의
        것이면 `BrokerAuthFatal`이고, 확인하지 못했으면 그 조회의 오류다.

        Raises:
            BrokerAuthFatal: 자격 증명 자체가 거부됨(재시도 무의미, 래치).
            BrokerUnavailable: 발급 간격 때문에 지금은 발급할 수 없음.
            BrokerNotSent, BrokerAmbiguous: 발급 요청의 전송 실패.
        """
        ...

    async def account_identity(self) -> AccountIdentity:
        """연결된 계좌의 지문. 계좌번호 원문은 돌려주지 않는다.

        Raises:
            NotSupported: 계좌 확인이 꺼져 있거나 구현이 확인할 수 없음(호출자는 대체 지문을 쓴다).
        """
        ...

    async def get_quote(
        self,
        symbol: str,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> Quote:
        """현재가 한 건(`source=rest`). 가격이 0이거나 해석 불가면 `WireContractError`."""
        ...

    async def get_book(
        self,
        symbol: str,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> BookTop:
        """최우선 호가. 호가가 비었거나 뒤집혔으면 `WireContractError`."""
        ...

    async def get_minute_bars(
        self, symbol: str, n: int, *, deadline_at: datetime | None = None
    ) -> tuple[Bar, ...]:
        """최근 1분봉 최대 `n`개, **오래된 것부터**. 진행 중인 봉은 `complete=False`."""
        ...

    async def get_daily_bars(
        self, symbol: str, n: int, *, deadline_at: datetime | None = None
    ) -> tuple[Bar, ...]:
        """최근 일봉 최대 `n`개, 오래된 것부터. 오늘 봉은 장중이면 `complete=False`."""
        ...

    async def list_instruments(
        self, market: Market, *, deadline_at: datetime | None = None
    ) -> tuple[Instrument, ...]:
        """그 시장의 종목 기준 정보 전체(모든 페이지). 종목 코드는 접두·접미가 제거된 6자다."""
        ...

    async def place_order(
        self,
        request: OrderRequest,
        *,
        deadline_at: datetime,
        may_send: Callable[[], bool] | None = None,
    ) -> OrderAck:
        """주문 한 건을 **정확히 한 번** 보낸다. 내부 재시도·재인증 재전송이 없다.

        멱등이 아니다. 같은 요청을 다시 부르면 주문이 하나 더 나간다. 호출자는 부르기 전에
        선기록을 끝내고, 결과가 애매하면 다시 부르지 않는다.

        `deadline_at`은 limiter 대기를 포함한 전체 기한이다. 차례가 오기 전에 기한이 지나면
        `BrokerNotSent`(사유 `limiter_timeout`)이고 요청은 나가지 않는다.

        `may_send`를 주면 전송을 시작하기 바로 전(limiter·토큰 대기가 끝난 뒤, 그 확인과 POST 사이에
        await 없음)에 한 번 부른다. 거짓이면 보내지 않고 `BrokerNotSent`(사유 `gate_closed`)를 낸다.
        차례를 기다리는 동안 kill·정지·종료가 오거나, 주문 창이 끝나거나, VI·거래정지가 시작된
        주문이 나가지 않게 한다. 동기 함수이고 I/O를 하지 않으며 예외를 내지 않는다.

        Raises:
            BrokerNotSent: 서버에 닿지 않았음이 증명됨(호출자가 1회 다시 부를 수 있다. 사유가
                `limiter_timeout`·`gate_closed`면 다시 부르지 않는다).
            BrokerAmbiguous: 닿았을 수 있음(전송 후 시간 초과, 응답 중 끊김, 5xx, 해석 불가 본문,
                주문번호 없는 성공, 킷 예외). 주문은 UNKNOWN이 된다.
            BrokerActionMismatch: 응답 문구가 요청과 다른 동작을 명시했다(주문 결과는 UNKNOWN,
                재전송 금지). `BrokerAmbiguous`의 하위 클래스다.
            BrokerRejected: 업무 거부(접수되지 않음).
            BrokerRateLimited: 유량 거부. 접수되지 않았다는 보장이 없으므로 재전송하지 않는다.
            BrokerAuthExpired: 토큰 만료 응답. 본문의 재인증 코드로 미접수가 증명된 경우에만
                `not_accepted_proven=True`로 올린다(그때만 재발급 뒤 1회 재전송).
            BrokerAuthFatal, BrokerMaintenance, BrokerUnavailable, WireContractError.
        다음 행동은 호출자가 `errors.classify_order_failure(error)`로 정한다. 모든 예외에는
        `call_log`가 붙어 있다.
        """
        ...

    async def cancel_order(self, request: CancelRequest, *, deadline_at: datetime) -> CancelAck:
        """취소 요청 한 건을 정확히 한 번 보낸다. 접수는 취소 확정이 아니다(확정은 별도 관찰).

        오류 의미는 `place_order`와 같다. 애매한 결과 뒤에는 미체결을 다시 조회하고, 아직 살아
        있을 때만 다시 부른다(전송된 시도 기준 최대 3회. 세는 것과 간격은 실행 서비스의 일이다).

        Raises:
            BrokerActionMismatch: 응답 문구가 요청과 다른 동작을 명시했다(취소 결과는 UNKNOWN,
                재전송 금지).
            그 밖의 오류는 `place_order`의 목록과 같다.
        """
        ...

    async def list_open_orders(
        self,
        symbol: str | None = None,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> OpenOrdersSnapshot:
        """미체결 주문 전체(모든 페이지). `symbol`을 주면 그 종목만."""
        ...

    async def list_fills_today(
        self,
        symbol: str | None = None,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> FillsSnapshot:
        """당일 체결을 주문별 **누적**으로 돌려준다(모든 페이지)."""
        ...

    async def list_order_history(
        self, trade_date: date, *, deadline_at: datetime | None = None
    ) -> tuple[BrokerOrder, ...]:
        """그 거래일의 주문 내역 전체(마감 감사용). 취소·정정 행도 포함한다."""
        ...

    async def get_cash(self, *, deadline_at: datetime | None = None) -> CashBalance:
        """예수금·주문 가능 금액."""
        ...

    async def get_holdings(self, *, deadline_at: datetime | None = None) -> HoldingsSnapshot:
        """보유 종목 전체(모든 페이지)."""
        ...

    async def aclose(self) -> None:
        """HTTP 클라이언트를 닫는다. 멱등. 진행 중인 주문 전송을 끊지 않는다(종료 순서가 보장)."""
        ...


class CallRunnerPort(Protocol):
    """구현체와 무관한 유량 제한·재시도·차단기. 자체 클라이언트와 킷 어댑터가 함께 쓴다.

    `send`는 인자 없는 코루틴 팩토리이며 부를 때마다 **요청을 새로 만들어** HTTP 한 번을 보낸다.
    `send`가 내는 예외는 브로커 오류여야 한다. 다른 예외는 러너가 `BrokerAmbiguous`로 바꾼다.
    """

    async def run_query[T](
        self,
        api_id: str,
        send: Callable[[], Awaitable[T]],
        *,
        deadline_at: datetime,
        priority: CallPriority = CallPriority.NORMAL,
    ) -> T:
        """조회 한 페이지를 보낸다. 재시도는 여기서만 한다(최대 3회, 기한 안에서만).

        재시도 대상: 미도달, 애매, 5xx, 유량 거절(학습한 간격만큼 대기), 일시 과부하.
        조회는 중복돼도 무해하므로 애매한 결과도 다시 보낸다.

        Raises:
            마지막 시도의 브로커 오류. 차단기가 열려 있으면 `BrokerUnavailable`,
            차례가 오기 전에 기한이 지나면 `BrokerNotSent`.
        """
        ...

    async def run_order[T](
        self,
        api_id: str,
        send: Callable[[], Awaitable[T]],
        *,
        deadline_at: datetime,
    ) -> T:
        """주문·취소를 주문 차선(최우선)에서 **정확히 한 번** 보낸다. 자동 재시도가 없다.

        `api_id`가 주문 화이트리스트에 없으면 보내지 않고 `ContractError`.
        반환값이 있으면 완전한 응답을 받은 것이고(`Delivery.RESPONDED`), 그 밖의 결과는
        `delivery`가 실린 브로커 오류다. `send`를 부르기 전에 끝나면 반드시 `BrokerNotSent`.
        `send`가 낸 `BrokerNotSent`(사유 `gate_closed`)는 우리가 보내지 않기로 한 것이므로 서버의
        실패로 세지 않는다(차단기와 무관하다).
        """
        ...

    def learned_limits(self) -> tuple[LearnedLimit, ...]:
        """지금까지 학습한 TR별 간격(메모리 조회, I/O 없음)."""
        ...

    def clock_skew_s(self) -> float | None:
        """서버 시각 − 우리 시각(초). 응답의 날짜 헤더로 잰 최근 값. 아직 못 쟀으면 None."""
        ...


# --------------------------------------------------------------------------- 실시간


class RealtimeSinks(Protocol):
    """실시간 수신처 묶음. **동기 콜백**이며 블로킹하면 안 된다(큐에 넣기만 한다).

    콜백의 예외는 스트림을 죽이지 않는다(구현이 잡아 기록한다).
    """

    def on_quote(self, quote: Quote) -> None:
        """체결 틱 하나(시세 캐시 갱신). 넘치면 종목별 최신 값만 남겨도 된다."""
        ...

    def on_book(self, book: BookTop) -> None:
        """최우선 호가 갱신. 넘치면 종목별 최신 값만 남겨도 된다."""
        ...

    def on_order_event(self, event: OrderEvent) -> None:
        """주문·체결 신호. 버리지 않는 큐로 전달된다(순서 보존)."""
        ...

    def on_balance_event(self, event: BalanceEvent) -> None:
        """잔고 변동 신호. 원장을 직접 바꾸지 않고 대사를 깨우는 데만 쓴다."""
        ...

    def on_session_code(self, event: SessionEvent) -> None:
        """장운영 신호(개장·마감 단계). 개장 확인의 근거 중 하나다."""
        ...

    def on_vi(self, event: ViEvent) -> None:
        """변동성 완화장치 발동·해제 신호(그 종목의 주문을 잠시 보류한다)."""
        ...

    def on_state_change(self, previous: WsState, current: WsState, reason: str | None) -> None:
        """연결 상태가 `previous`에서 `current`로 바뀌었다. `reason`은 기록용 짧은 설명이다."""
        ...


class RealtimePort(Protocol):
    """실시간 세션 하나. 예외를 밖으로 내지 않고, 끊기면 스스로 백오프해 다시 붙는다.

    재연결 뒤에는 로컬에 기억한 등록 상태로 로그인과 등록을 다시 한다.
    """

    async def start(self, sinks: RealtimeSinks) -> None:
        """연결을 시작한다(즉시 반환, 진행은 `on_state_change`로 알린다). 두 번째 호출은 무시."""
        ...

    async def stop(self) -> None:
        """연결을 닫고 reader 태스크가 끝나기를 기다린다. 멱등."""
        ...

    async def set_subscriptions(self, plan: WatchPlan) -> WatchReport:
        """감시 계획을 적용한다(현재 등록과의 차이만 보낸다). 멱등.

        연결이 없으면 계획만 기억하고 `registered`가 빈 보고를 돌려준다(다음 연결에서 적용).
        """
        ...

    def state(self) -> WsState:
        """현재 연결 상태(메모리 조회)."""
        ...


class WsConnection(Protocol):
    """열린 소켓 하나. 텍스트 프레임만 다룬다."""

    async def send(self, text: str) -> None:
        """텍스트 프레임 하나를 보낸다. 끊겼으면 `WsClosed`."""
        ...

    async def recv(self) -> str:
        """다음 텍스트 프레임. 끊기면 `WsClosed(close_code, reason, clean=...)`."""
        ...

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """멱등. 예외를 내지 않는다."""
        ...


class WsConnector(Protocol):
    """소켓 추상화(실제 소켓 / 메모리)."""

    async def connect(self, url: str, *, open_timeout_s: float) -> WsConnection:
        """연결한다. 실패는 `WsClosed(clean=False)`. 자동 재연결·자동 핑 응답을 하지 않는다."""
        ...


# --------------------------------------------------------------------------- 토큰


class TokenStore(Protocol):
    """토큰 캐시(trader 전용 상태 디렉터리, 권한 0600). 프로세스 재시작 사이에 발급을 아낀다.

    발급 간격 도장은 토큰과 따로 보존한다. 토큰 파일이 깨져도 "언제 발급을 시도했는가"는 남아야
    재시작 직후 발급을 연달아 시도하지 않는다.
    """

    async def load(self) -> AccessToken | None:
        """캐시된 토큰. 파일이 없거나 깨졌거나 환경이 다르면 None(예외 없음)."""
        ...

    async def save(self, token: AccessToken) -> None:
        """원자적으로 저장한다(임시 파일 → 교체)."""
        ...

    async def clear(self) -> None:
        """토큰만 지운다(서버가 만료라고 한 토큰을 다시 쓰지 않게). 도장은 보존. 멱등."""
        ...

    async def last_issue_attempt(self) -> datetime | None:
        """마지막 발급 **시도** 시각(성공 여부와 무관). 없으면 None."""
        ...

    async def record_issue_attempt(self, at: datetime) -> None:
        """발급 요청을 **보내기 전에** 도장을 찍는다."""
        ...


# --------------------------------------------------------------------------- 스타터킷


@runtime_checkable
class KitResponse(Protocol):
    """킷이 돌려주는 가공하지 않은 응답."""

    @property
    def http_status(self) -> int: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    @property
    def body(self) -> Mapping[str, object]: ...


@runtime_checkable
class KitFacade(Protocol):
    """스타터킷 객체가 제공해야 하는 최소 표면(6.6절). `doctor --kit`이 이 모양을 검사한다.

    킷은 남의 코드라서 동기·비동기를 모두 허용한다. 동기 구현은 어댑터가 스레드에서 기한을 두고
    한 번에 하나씩 부른다. 킷 예외는 어댑터가 `BrokerAmbiguous`로 바꾼다 — 킷을 거친 주문은
    **절대 `BrokerNotSent`가 되지 않는다**(킷 안에서 무슨 일이 있었는지 증명할 수 없다).
    """

    def call(
        self,
        api_id: str,
        body: Mapping[str, object],
        *,
        cont_yn: str = "N",
        next_key: str = "",
    ) -> KitResponse | Awaitable[KitResponse]:
        """TR 한 번을 보내고 상태·헤더(연속 조회 헤더 포함)·본문을 가공 없이 돌려준다.

        내부 재시도가 없어야 한다(있다면 조회에만 쓸 수 있고 주문에는 쓸 수 없다).
        """
        ...

    def access_token(self) -> str | Awaitable[str]:
        """현재 유효한 토큰. 갱신은 킷이 한다. 값을 로그·이벤트·오류 메시지에 넣지 않는다."""
        ...

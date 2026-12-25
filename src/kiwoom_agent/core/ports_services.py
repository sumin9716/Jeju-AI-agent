"""서비스 포트(6.4절). 영역 사이의 호출은 전부 이 프로토콜을 거친다.

구현 클래스의 이름은 조립 루트 밖에 나타나지 않는다. 같은 웨이브의 다른 패키지에 기대야 하면
이 포트에만 기대고 가짜 구현으로 단위 테스트한다.

동기·비동기 규칙
- 기본은 `async`다(원장·네트워크를 건드릴 수 있다).
- **프로세스 안의 메모리 거울을 읽는 메서드만 동기**다: 거래 상태, 캘린더, 시세 캐시, 연결 상태,
  진행 중 실행 목록, 그리고 깨우는 신호(`request`, `kick`). 동기 메서드는 I/O를 하지 않으므로
  "확인하고 곧바로 행동"하는 사이에 다른 코루틴이 끼어들지 않는다 — 전송 직전의 거래 상태
  확인이 그래서 동기다.
- 리스크 판정(`evaluate`, `presubmit`)은 순수 함수다. 같은 입력이면 같은 판정이 나와야 기록을
  다시 설명할 수 있다. 프롬프트 렌더링(`PromptPort`)도 순수 함수라 동기다.

값으로 말하는 것은 예외로 말하지 않는다: 리스크 판정, 판단 실패, 제출 결과, 조이기 거부.
"""

from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from kiwoom_agent.core.enums import (
    ApprovalVerdict,
    BarInterval,
    CallPriority,
    CancelReason,
    InstrumentClass,
    IntentPurpose,
    IntentReason,
    JobId,
    JobTrigger,
    Market,
    OrderActionState,
    OutcomeHorizon,
    ReconcileScope,
    ReconcileTrigger,
    ResolveAction,
    RunKind,
    RunStatus,
    SessionPhase,
    Side,
    StateReason,
    SubmitResult,
    TradingTrigger,
)
from kiwoom_agent.core.events import EventRecord, NewEvent
from kiwoom_agent.core.model import JsonPlain
from kiwoom_agent.core.models_account import (
    AccountSnapshot,
    DailySummary,
    EquityPoint,
    Position,
    PositionPlan,
    ReconcileRun,
    TightenResult,
)
from kiwoom_agent.core.models_agent import (
    AgentRun,
    ApprovalRequest,
    CycleContext,
    CycleRequest,
    DecisionOutcome,
    PromptVersion,
)
from kiwoom_agent.core.models_market import (
    ActiveRates,
    Bar,
    BookTop,
    CalendarYear,
    CostEstimate,
    FeedHealth,
    FillCosts,
    Instrument,
    MarketDay,
    OpenEvidence,
    Quote,
    SessionEvent,
    SessionInstants,
    SymbolStatus,
    WatchlistEntry,
    WatchPlan,
    WatchReport,
)
from kiwoom_agent.core.models_ops import (
    Artifact,
    DailyReport,
    JobRun,
    NotificationDraft,
    TradingStateRecord,
)
from kiwoom_agent.core.models_trading import (
    CancelAllOutcome,
    IntentDraft,
    IntentFilter,
    Order,
    OrderFilter,
    OrderIntent,
    ProposeResult,
    RecoveryReport,
    RiskVerdict,
    RiskView,
)
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings

# --------------------------------------------------------------------------- 주입되는 난수


class Rng(Protocol):
    """주입되는 난수(백오프 지터 등). 모듈 수준 `random`은 쓰지 않는다 — 재현이 깨진다."""

    def random(self) -> float:
        """[0, 1) 구간의 균등 난수."""
        ...

    def uniform(self, a: float, b: float) -> float:
        """`a`와 `b` 사이의 균등 난수(백오프 지터)."""
        ...


# --------------------------------------------------------------------------- 시장 규칙


class MarketCalendarPort(Protocol):
    """거래일과 세션 시각. 조회는 메모리에서만 한다(`reload`가 원장에서 다시 읽는다).

    모든 조회는 그 연도의 캘린더가 없으면 `CalendarMissing`을 낸다 — 닫힌 실패다. 모르는 날을
    거래일로 가정하지 않는다.
    """

    def day(self, day: date) -> MarketDay:
        """그 날짜의 캘린더 행(거래일 여부와 세션 시각의 근거).

        Raises:
            CalendarMissing: 그 연도의 캘린더가 없다.
        """
        ...

    def is_open_day(self, day: date) -> bool:
        """그 날짜가 거래일인가. 모르는 연도는 `CalendarMissing`(거래일로 가정하지 않는다)."""
        ...

    def session(self, day: date) -> SessionInstants | None:
        """그날의 모든 기준 시각. 휴장일이면 None. 시각을 직접 더하거나 빼지 말고 이것만 쓴다."""
        ...

    def phase(self, now: datetime) -> SessionPhase:
        """`now`가 속한 세션 단계(캘린더와 시각만으로 계산, 실제 개장 확인과는 별개)."""
        ...

    def next_open_day(self, day: date) -> date:
        """`day` **다음의** 첫 거래일."""
        ...

    def prev_open_day(self, day: date) -> date:
        """`day` **이전의** 마지막 거래일."""
        ...

    def add_open_days(self, day: date, n: int) -> date:
        """`day`에서 거래일 `n`일 뒤(`n >= 0`).

        `n == 0`이면 `day`가 거래일일 때 `day`, 아니면 다음 거래일이다.
        """
        ...

    def coverage_days_left(self, today: date) -> int:
        """캘린더가 확정으로 덮는 마지막 날까지 남은 달력 일수(만료 경고용)."""
        ...

    def year(self, year: int) -> CalendarYear | None:
        """그 연도의 캘린더 상태(확정·예상). 행이 없으면 None."""
        ...

    async def reload(self) -> None:
        """원장에서 다시 읽는다(운영자가 캘린더를 고친 뒤)."""
        ...


class CostPort(Protocol):
    """수수료·세금 일정과 비용 추정.

    그 날짜에 유효한 행이 없으면 알려진 행 중 가장 보수적인(높은) 값을 `confidence=expired`로
    돌려주고 경고 이벤트를 낸다. 그 환경·종목군의 행이 **하나도 없으면 None** — 호출자는 진입을
    거절한다(`cost_schedule_missing`). 0으로 가정하지 않는다.
    """

    async def rates(
        self, market: Market, instrument_class: InstrumentClass, trade_date: date
    ) -> ActiveRates | None:
        """그 거래일에 그 시장·종목군에 적용되는 요율 묶음. 행이 하나도 없으면 None."""
        ...

    async def round_trip_cost(
        self, symbol: str, spread_bps: Decimal, trade_date: date
    ) -> CostEstimate | None:
        """왕복 비용 추정(%). `spread_bps`는 지금의 스프레드(bps)."""
        ...

    async def estimate_fill_costs(
        self, symbol: str, side: Side, amount_krw: int, trade_date: date
    ) -> FillCosts | None:
        """체결 금액(원)에 대한 수수료·세금 추정(원, 일정의 반올림 규칙 적용)."""
        ...

    async def reload(self) -> None:
        """요율 일정을 원장에서 다시 읽는다(보정으로 행이 추가된 뒤)."""
        ...


# --------------------------------------------------------------------------- 시세


class MarketDataPort(Protocol):
    """시세 캐시와 감시 계획. 캐시 조회(동기)는 값이 없으면 None이고 신선도를 보장하지 않는다 —
    나이는 호출자가 `received_at`으로 본다.
    """

    def quote(self, symbol: str) -> Quote | None:
        """캐시의 최신 체결 시세. 받은 적이 없으면 None."""
        ...

    def book(self, symbol: str) -> BookTop | None:
        """캐시의 최우선 호가. 받은 적이 없으면 None."""
        ...

    def status(self, symbol: str) -> SymbolStatus | None:
        """종목의 주문 가능 상태(VI 보류·거래정지·낡은 시세). 모르는 종목이면 None."""
        ...

    def feed_health(self) -> FeedHealth:
        """시세 공급 상태 요약(연결 상태, 마지막 수신 시각, 낡은 종목 수)."""
        ...

    def open_evidence(self, trade_date: date) -> OpenEvidence | None:
        """그 거래일에 개장했다고 볼 근거(첫 체결 틱 또는 장운영 신호). 아직 없으면 None."""
        ...

    def last_session_event(self) -> SessionEvent | None:
        """가장 최근에 받은 장운영 신호. 받은 적이 없으면 None."""
        ...

    def add_tick_listener(self, callback: Callable[[Quote], None]) -> None:
        """체결 틱마다 부를 **동기** 콜백을 등록한다(보호 청산의 가격 감시).

        콜백은 O(1)이어야 하고 I/O를 하지 않는다. 예외는 기록되고 삼켜진다. 해제는 없다.
        """
        ...

    async def bars(self, symbol: str, interval: BarInterval, n: int) -> tuple[Bar, ...]:
        """최근 `n`개 봉, 오래된 것부터. 캐시와 원장에서만 읽는다(브로커 호출 없음)."""
        ...

    async def ensure_quote(
        self,
        symbol: str,
        max_age_s: float,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> Quote:
        """캐시가 `max_age_s`초 안이면 그대로, 아니면 REST로 한 번 갱신해 돌려준다.

        Raises:
            MarketDataStale: 기한 안에 신선한 값을 얻지 못함.
        """
        ...

    async def ensure_book(
        self,
        symbol: str,
        max_age_s: float,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> BookTop:
        """`ensure_quote`의 호가판. 주문 가격은 이 값으로 정한다. 오류도 같다."""
        ...

    async def set_watch_plan(self, plan: WatchPlan) -> WatchReport:
        """감시 계획을 그대로 적용한다. 멱등."""
        ...

    async def refresh_watch_plan(self, *, holdings_only: bool = False) -> WatchReport:
        """보유(P0)·국면 대용(P1)·후보(P2)·나머지(P3) 순으로 계획을 만들어 적용한다.

        `holdings_only`면 보유 종목만 남긴다(장 마감 뒤).
        """
        ...

    async def refresh_universe(self, trade_date: date) -> tuple[WatchlistEntry, ...]:
        """종목 기준 정보를 새로 받고 그날의 유니버스를 다시 만들어 저장한다(장전)."""
        ...

    async def backfill_bars(self, symbols: Collection[str] | None = None) -> int:
        """일봉·분봉을 REST로 채운다. None이면 유니버스 전체. 채운 종목 수."""
        ...


# --------------------------------------------------------------------------- 계좌·대사


class PortfolioPort(Protocol):
    """계좌 스냅샷과 그 위의 두 계산식(가용 현금, 매도 가능 수량)."""

    async def ensure_fresh(
        self, max_age_s: float, *, scope: ReconcileScope = ReconcileScope.FULL
    ) -> AccountSnapshot:
        """스냅샷이 `max_age_s`초 안이면 그대로, 아니면 대사를 한 번 돌려 새로 만든다.

        `max_age_s=0`이면 언제나 대사를 한 번 돌린다(판단 사이클이 이렇게 부른다). 요청 범위를 덮는
        대사가 이미 돌고 있으면 그 결과를 함께 쓴다. 그 대사가 `FAILED`가 아니면 새 스냅샷을 그대로
        돌려준다 — 방금 만든 스냅샷의 나이를 `max_age_s`로 다시 재지 않는다.

        Raises:
            AccountStale: 갱신하지 못함(조회 실패는 전부-아니면-전무라 이전 스냅샷이 나이만 먹는다).
        """
        ...

    async def snapshot(self) -> AccountSnapshot | None:
        """가장 최근에 저장된 스냅샷. 아직 없으면 None."""
        ...

    async def available_cash(self) -> int:
        """지금 새 매수에 쓸 수 있는 현금(원, 0 이상). 열린 매수 의도의 예약과 완충분을 뺀 값이다.

        Raises:
            AccountStale: 스냅샷이 하나도 없다.
        """
        ...

    async def cash_headroom(self) -> int:
        """예약·지출·완충분을 뺀 현금(원). **음수일 수 있다**(예약이 주문 가능 금액을 넘었을 때).

        `available_cash`는 `max(0, cash_headroom)`이다. 전송 직전 재검사(P7)는 자기 의도의 예약을
        되돌려 더해야 하므로 0에서 자르기 전의 이 값을 쓴다(`RiskView.cash_headroom_krw`).

        Raises:
            AccountStale: 스냅샷이 하나도 없다.
        """
        ...

    async def sellable_qty(self, symbol: str) -> int:
        """지금 매도할 수 있는 수량(주). 살아 있는 매도 주문의 잔량을 뺀 값. 보유가 없으면 0."""
        ...

    async def positions(self) -> tuple[Position, ...]:
        """수량이 있는 원장 포지션."""
        ...

    async def equity(self) -> EquityPoint | None:
        """가장 최근의 평가 자산 점."""
        ...


class ReconcilerPort(Protocol):
    """원장과 브로커의 대사."""

    async def run(self, scope: ReconcileScope, trigger: ReconcileTrigger) -> ReconcileRun:
        """대사를 한 번 돌리고 결과 행을 돌려준다. **예외를 내지 않는다** — 조회 실패는
        `outcome=FAILED`다. 진행 중인 대사가 있으면 새로 시작하지 않고 그 결과를 함께 기다린다.
        """
        ...

    def request(
        self, scope: ReconcileScope, trigger: ReconcileTrigger = ReconcileTrigger.EVENT
    ) -> None:
        """대사를 곧 돌려 달라는 신호. 묶어서(디바운스) 처리하며 즉시 반환한다.

        이 요청보다 먼저 조회를 시작한 실행은 요청을 채우지 못한다 — 그 실행이 끝난 뒤 한 번 더
        돈다(방금 기록된 체결이 빠진 계좌를 최신으로 여기지 않게).
        """
        ...


# --------------------------------------------------------------------------- 리스크


class RiskPort(Protocol):
    """리스크 게이트. 모델이 말한 수량·가격은 어디에도 쓰지 않는다 — 수량과 가격은 여기서 정한다."""

    async def build_view(self, symbols: Collection[str], *, run_id: str | None = None) -> RiskView:
        """판정에 필요한 모든 입력을 모은다(원장·캐시·카운터). 브로커를 부르지 않는다.

        `symbols`는 곧 판정할 종목들이다. 신선한 시세가 필요하면 호출자가 먼저 확보한다.
        """
        ...

    def evaluate(self, draft: IntentDraft, view: RiskView) -> RiskVerdict:
        """초안을 판정한다(단계 GATE). **순수·동기, 예외 없음.**

        모든 규칙을 평가하고 규칙별 결과를 남긴다. 규칙 안의 오류는 그 규칙의 `REJECT`다.
        통과하면 수량·가격 정책·승인 필요 여부가 판정에 들어 있다.
        """
        ...

    def presubmit(self, intent: OrderIntent, view: RiskView) -> RiskVerdict:
        """전송 직전 재검사(단계 PRESUBMIT). 순수·동기, 예외 없음. 수량을 늘리지 않는다."""
        ...


# --------------------------------------------------------------------------- 의도·주문


class IntentSink(Protocol):
    """의도를 만드는 유일한 입구. 주문으로 가는 길은 여기서 시작한다."""

    async def propose(self, drafts: Sequence[IntentDraft]) -> list[ProposeResult]:
        """초안마다 한 트랜잭션으로 삽입·리스크 판정·수량 산정·예약·(필요하면) 승인 요청까지 끝낸다.

        - **멱등**: 같은 `intent_id`를 다시 내면 `created=False`와 현재 상태를 돌려준다.
        - 처리 순서는 매도 먼저, 매수 나중이다. 반환 순서는 입력 순서와 같다.
        - 초안 하나의 실패가 다른 초안을 무효화하지 않는다.
        - 새 진입 초안은 게이트 전에 현재가와 호가를 한 번 확보한다(`ensure_quote`·`ensure_book`).
          기준 나이는 `RISK_MAX_QUOTE_AGE_BUY_S`의 절반이다 — 확보와 판정 사이에 흐르는 시간 때문에
          다시 낡지 않게. `propose` 한 번이 기한 `EXEC_SUBMIT_WAIT_S`를 나눠 쓴다. 트랜잭션 밖의
          일이고, 확보하지 못하면 신선도 규칙(B12)이 거절한다.
        - 모의 주문 모드(`paper`)면 통과한 의도가 `SHADOWED`로 끝난다.

        Raises:
            LedgerUnavailableError: 원장에 쓸 수 없다.
        """
        ...

    async def cancel_open(self, flt: IntentFilter, reason: IntentReason) -> int:
        """조건에 맞는 **미청구** 의도(AWAITING_APPROVAL, APPROVED)를 취소하고 예약을 푼다.

        그 의도의 승인 요청도 같은 트랜잭션에서 `canceled`가 된다. 취소한 수를 돌려준다. 멱등.
        이미 청구된 의도(SUBMITTING)는 건드리지 않는다 — 주문 쪽이 끝까지 책임진다.
        """
        ...

    async def expire_due(self) -> int:
        """`valid_until`이 지난 미청구 의도를 `EXPIRED`로 닫는다. 닫은 수. 멱등."""
        ...


class OrderExecutionPort(Protocol):
    """주문의 제출·취소·해소·복구."""

    async def submit(self, intent_id: str, *, wait_s: float | None = None) -> SubmitResult:
        """`APPROVED` 의도를 청구해 주문을 낸다. **예외 대신 `SubmitResult`.**

        - `SUBMITTED`: 접수됨. `PENDING`: `wait_s`초 안에 결과가 나오지 않음(전송은 계속된다).
        - `ALREADY_HANDLED`: 의도가 `APPROVED`가 아니다(이미 청구됐거나 끝남). 그래서 멱등이다.
        - `BLOCKED`: 지금은 낼 수 없다(거래 상태, 종목 차단, 세션, 살아 있는 주문). 의도는 남는다.
        - `REJECTED`: 전송 직전 재검사나 브로커가 거부.
        - `NOT_SENT`: 접수되지 않았음이 증명됨(미도달, 재전송 소진, 전송 직전 확인이 거짓).
          `UNKNOWN`: 결과를 알 수 없음(재전송하지 않는다). 실패의 분류는
          `errors.classify_order_failure`를 따른다.

        `wait_s`가 None이면 설정의 기본 대기 시간을 쓴다. 전송은 호출자가 취소돼도 끝까지 가서
        결과를 원장에 기록한다.
        """
        ...

    async def cancel(self, order_id: int, reason: CancelReason) -> OrderActionState:
        """주문 하나를 취소한다(취소 선기록 → 전송 → 확인). 취소 시도의 마지막 상태를 돌려준다.

        이미 끝난 주문이면 `MOOT`. 취소는 위험을 줄이는 동작이라 `permits_cancel`만 본다.
        그것이 거짓이면(주문 경로를 믿을 수 없는 사유) 취소 시도를 기록하지도 보내지도 않고
        `NOT_SENT`를 돌려준다(주문은 그대로 살아 있다).

        재시도 상한 3회는 요청이 나갔을 수 있는 시도만 센다. 미전송이 증명된 시도는 세지 않고 간격을
        두고 다시 보낸다. 사유가 `KILL`·`PREEMPT`·`OPERATOR`·`EOD`인 호출은 **자기가 보낸 시도만**
        센다 — 앞선 자동 취소가 상한을 다 쓴 주문에도 다시 나간다.

        Raises:
            NotFound: 그 주문이 없다.
        """
        ...

    async def cancel_all(
        self, flt: OrderFilter, reason: CancelReason, *, deadline_at: datetime
    ) -> CancelAllOutcome:
        """조건에 맞는 살아 있는 주문을 모두 취소한다. 기한까지 확인된 수를 보고한다."""
        ...

    async def resolve_unknown(
        self, order_id: int, action: ResolveAction, broker_order_no: str | None = None
    ) -> Order:
        """운영자의 `UNKNOWN` 해소: 브로커 주문을 채택하거나 부재를 선언한다. 바뀐 주문을 돌려준다.

        Raises:
            NotFound: 그 주문이 없다.
            StaleStateError: 주문이 `UNKNOWN`이 아니다(`current`에 현재 행).
            BrokerError: 채택에 필요한 조회 실패.
        """
        ...

    async def recover(self) -> RecoveryReport:
        """시작 시 주문 복구(전송 전 → NOT_SENT, 전송 중 → UNKNOWN, 취소 진행 중 → 확인)."""
        ...

    async def expire_day_orders(self, trade_date: date) -> int:
        """장이 끝난 뒤 그날의 남은 주문을 `EXPIRED`로 닫는다(당일 주문은 장 종료로 소멸한다).

        닫기 전에 빠진 체결을 먼저 채운다. 닫은 주문 수를 돌려준다. 멱등.
        """
        ...

    async def live_orders(self, symbol: str | None = None) -> tuple[Order, ...]:
        """살아 있는 주문(원장 기준). 종목을 주면 그 종목만이며 최대 하나다."""
        ...


class ProtectiveStopsPort(Protocol):
    """보호 청산(손절·익절·시간 손절). 보호 청산 의도를 만들 수 있는 유일한 서비스다."""

    async def sync_position(self, symbol: str) -> PositionPlan | None:
        """포지션에 맞춰 계획을 만들거나 고치거나 닫고, 현재 계획을 돌려준다.

        보유가 없거나, 오늘의 가격을 몰라 기본 계획을 미뤘으면 None.

        계획 없는 보유에는 기본 계획을 붙이고 알린다. 오늘의 가격을 모르면 알게 될 때까지
        미룬다(틀린 기준으로 곧바로 파는 것보다 낫다). 멱등.
        """
        ...

    async def sync_all(self) -> int:
        """모든 보유에 대해 `sync_position`. 새로 만든 계획 수."""
        ...

    async def tighten(
        self, position_id: str, new_stop_pct: Decimal, source_key: str
    ) -> TightenResult:
        """손절을 조인다. 더 느슨한 값은 거부한다(거부는 `TightenResult.reason`으로 말한다).

        `new_stop_pct`는 손절가가 평균단가에서 **아래로** 떨어진 거리(%)다(2.5 = 평균단가보다
        2.5% 아래). **0 이하일 수 있다** — 0이면 평균단가, 음수면 평균단가보다 위다(수익 중인
        포지션의 조이기). 새 손절가 = 호가 단위 내림(`avg_cost × (1 − new_stop_pct / 100)`).

        `source_key`가 멱등 키다. 같은 키로 다시 부르면 `applied=False, reason="duplicate"`.
        """
        ...

    async def preclose_guard(self) -> tuple[str, ...]:
        """마감 전 점검(시간 손절, 익일 노출 한도, 전량 청산 조건). 만든 의도 id들."""
        ...

    async def plans(self) -> tuple[PositionPlan, ...]:
        """살아 있는 계획(ACTIVE, EXITING)."""
        ...


# --------------------------------------------------------------------------- 에이전트


class DecisionModel(Protocol):
    """판단 모델(LLM, 규칙 모델, 킷 템플릿, 테스트용 스크립트)."""

    @property
    def name(self) -> str:
        """기록에 남는 이름(예: `anthropic:<model>`, `rules:v1`)."""
        ...

    async def decide_cycle(self, request: CycleRequest) -> DecisionOutcome:
        """한 사이클을 판단한다. **절대 예외를 내지 않는다**(`CancelledError` 제외).

        실패는 `status`로 말한다. `request.deadline_s + 1`초 안에 반환한다. 자기 제공자 말고는
        아무것도 건드리지 않는다(원장·브로커·시계 설정에 손대지 않는다). 제공자 요청 한 건마다
        `ModelCall` 하나를 `calls`에 담는다.

        예외는 하나다: `llm/factory.py`의 차단기 래퍼는 kv `KV_LLM_BREAKER`와 이벤트
        `agent.model_fallback`을 쓴다(그 둘만 쓴다).
        """
        ...

    async def aclose(self) -> None:
        """제공자 연결을 닫는다. 멱등."""
        ...


class PromptPort(Protocol):
    """프롬프트 렌더링(순수, I/O 없음). 같은 입력이면 같은 바이트다.

    렌더러는 `llm`에 있고 스냅샷·프롬프트 버전 행은 모델을 부르기 **전에** `agent`가 만든다.
    둘은 서로를 import할 수 없으므로(4.3절) 이 포트로 잇는다. 현재 시각·환경을 읽지 않는다.
    """

    def render_day_block(
        self,
        trade_date: date,
        session: SessionInstants,
        settings: TraderSettings,
        rates: Mapping[InstrumentClass, ActiveRates],
        watchlist: Sequence[WatchlistEntry],
        instruments: Mapping[str, Instrument],
    ) -> str:
        """하루 동안 바이트 단위로 같은 일일 블록(`CycleRequest.day_block`, 캐시 대상)."""
        ...

    def render_user(self, context: CycleContext) -> str:
        """그 사이클의 user 메시지 원문(`ContextSnapshot.rendered_text`에 그대로 저장한다)."""
        ...

    def system_version(self, day_block: str, created_at: datetime) -> PromptVersion:
        """system 본문(고정 규칙 + 일일 블록)의 버전 행. 본문이 바뀌면 `version`도 바뀐다."""
        ...


class CyclePort(Protocol):
    """에이전트 사이클의 입구(일정 작업과 수동 실행 명령이 부른다)."""

    async def run_cycle(self, kind: RunKind, slot: str) -> AgentRun:
        """그 슬롯의 사이클을 한 번 돈다(대사 → 게이트 → 스냅샷 → 그래프). 실행 행을 돌려준다.

        그 `(거래일, kind, slot)`의 실행이 이미 있으면 다시 돌지 않고 그 행을 돌려준다(멱등).
        승인 대기에 들어가면 `WAITING_APPROVAL`인 채로 반환한다. 예외 대신 실행의 상태로 말한다.
        """
        ...


class ApprovalPort(Protocol):
    """사람 승인."""

    async def count_pending(self, run_id: str) -> int:
        """그 실행의 대기 중인 승인 요청 수."""
        ...

    async def pending(self) -> tuple[ApprovalRequest, ...]:
        """대기 중인 승인 요청 전부, 요청 순."""
        ...

    async def decide(
        self,
        approval_id: str,
        verdict: ApprovalVerdict,
        actor: str,
        note: str | None = None,
    ) -> ApprovalRequest:
        """승인하거나 거부한다(CAS 한 문장). 바뀐 행을 돌려준다. 만료는 거부다.

        Raises:
            NotFound: 그 요청이 없다.
            StaleStateError: 이미 닫혔다(`current`에 현재 행). 호출자는 현재 상태를 그대로 알린다.
        """
        ...

    def kick(self) -> None:
        """스위퍼를 지금 깨운다(판정·만료 직후). 즉시 반환."""
        ...


class RunControlPort(Protocol):
    """그래프 실행의 수명. 존재하는 스레드에 새 입력을 주지 않는다 — 재개는 깨움 값만 쓴다."""

    async def launch(self, run_id: str, initial_state: Mapping[str, JsonPlain]) -> RunStatus:
        """새 스레드(`thread_id = run_id`)로 그래프를 시작하고, 끝나거나 승인 대기에 들어갈 때까지
        기다린다. 그때의 실행 상태를 돌려준다(`DONE`, `FAILED`, `WAITING_APPROVAL`, `ABANDONED`).

        `ABANDONED`는 시작하지 못했거나 도중에 버려졌다는 뜻이다: 종료 드레인 중이거나
        체크포인터가 없으면 그래프를 시작하지 않고 실행을 `ABANDONED`로 닫는다.
        `initial_state`는 JSON-plain이어야 한다(id와 플래그만, 2 KB 미만).

        Raises:
            ContractError: 그 `run_id`의 스레드가 이미 있다.
        """
        ...

    async def resume(self, run_id: str) -> bool:
        """승인 대기 중인 실행을 깨운다. 실행 행의 CAS(`WAITING_APPROVAL → RUNNING`)에 이긴 호출만
        실제로 재개하고 True를 돌려준다. 진 쪽은 아무것도 하지 않고 False.
        """
        ...

    async def abandon(self, run_id: str, reason: str) -> bool:
        """실행을 `ABANDONED`로 닫고 그 실행의 미청구 의도를 취소한다. 이미 끝났으면 False."""
        ...

    async def request_drain(self, reason: str) -> None:
        """종료 준비: 새 실행을 받지 않고, 진행 중인 모델 호출을 취소하고, 실행들이 체크포인트
        경계에 닿기를 기다린다.
        """
        ...

    def inflight(self) -> tuple[str, ...]:
        """지금 이 프로세스에서 돌고 있는 실행의 id들."""
        ...


# --------------------------------------------------------------------------- 제어


class TradingStatePort(Protocol):
    """거래 상태(RUNNING / PAUSED / HALTED / KILLED). trader 안의 유일한 작성자다.

    조회는 메모리 거울을 읽는다(동기). 변경은 내구성 쓰기이고 같은 트랜잭션에서
    `trading.state_changed` 이벤트를 남긴다.
    """

    def current(self) -> TradingStateRecord:
        """현재 거래 상태 기록(메모리 거울). 시작 복구가 끝난 뒤부터 유효하다."""
        ...

    def permits(self, purpose: IntentPurpose) -> bool:
        """그 목적의 **새 주문**을 지금 낼 수 있는가."""
        ...

    def permits_cancel(self) -> bool:
        """취소를 지금 보내도 되는가. 주문 경로를 믿을 수 없는 사유에서만 False다."""
        ...

    async def apply(
        self,
        trigger: TradingTrigger,
        reason: StateReason | None,
        actor: str,
        *,
        expect_version: int | None = None,
        detail: str | None = None,
    ) -> TradingStateRecord:
        """전이를 적용하고 새 기록을 돌려준다. 상태·사유·복귀 상태(`prev_state`)가 모두 그대로면
        쓰지 않고 현재 기록을 돌려준다(멱등).

        Raises:
            IllegalTransition: 전이표에 없는 전이.
            StaleStateError: `expect_version`이 현재 버전과 다르다.
        """
        ...

    async def halt(self, reason: StateReason, detail: str | None = None) -> TradingStateRecord:
        """시스템이 스스로 멈춘다. 사유가 정하는 상태(PAUSED·HALTED·KILLED)로 가며, 이미 그 사유가
        있으면 아무것도 쓰지 않는다. 예외를 내지 않도록 구현한다(멈추는 길은 막히면 안 된다) —
        원장에 쓸 수 없으면 메모리 거울만이라도 바꾸고 기록한다.
        """
        ...


class NotifierPort(Protocol):
    """Telegram outbox. 알림은 보내기 전에 원장에 남기고, 보내는 일은 별도 태스크가 한다."""

    async def enqueue(self, tx: Tx, draft: NotificationDraft) -> int:
        """알림을 outbox에 넣는다(호출자의 트랜잭션 안에서). 새로 만든 행 수를 돌려준다.

        `draft.chat_id`가 None이면 알림 대상 채팅마다 한 행. 같은 `dedupe_key`는 채팅당 한 번만
        들어간다(멱등). Telegram이 꺼져 있으면 0. outbox가 한도를 넘으면 낮은 우선순위부터 버린다.
        """
        ...

    async def flush(self, deadline_at: datetime) -> int:
        """기한까지 대기 중인 알림을 보낸다(종료 시). 아직 남은 수를 돌려준다."""
        ...


class EventPublisher(Protocol):
    """이벤트를 만드는 유일한 길."""

    async def append(self, tx: Tx, event: NewEvent) -> int:
        """이벤트를 그 트랜잭션에 추가하고 id를 돌려준다.

        같은 트랜잭션에서 알림 규칙에 따라 outbox에도 넣고, 커밋 뒤 버스 발행을 예약한다.

        Raises:
            ContractError: payload가 카탈로그와 맞지 않거나 너무 크다(트랜잭션 전체가 롤백된다).
        """
        ...


class Subscription(Protocol):
    """`EventBus.subscribe`가 돌려주는 구독 핸들."""

    @property
    def name(self) -> str:
        """구독자 이름(로그와 지표에 쓴다)."""
        ...

    async def aclose(self) -> None:
        """구독을 끝내고 처리 태스크가 멈추기를 기다린다. 멱등."""
        ...


class EventBus(Protocol):
    """프로세스 안의 깨움 신호. **payload로 판단하지 말고 원장을 다시 읽는다.**

    커밋된 순서대로, 구독자별 유한 큐와 전용 태스크로 전달한다. 한 구독자의 예외·지연은 다른
    구독자를 막지 않는다. 큐가 넘치면 가장 오래된 것을 버린다 — 잃는 것은 지연뿐이다.
    """

    def subscribe(
        self,
        topics: Collection[str],
        handler: Callable[[EventRecord], Awaitable[None]],
        *,
        name: str,
    ) -> Subscription:
        """`topics`(이벤트 type의 첫 마디)의 이벤트를 `handler`로 보낸다. 빈 집합이면 전부."""
        ...

    def publish(self, record: EventRecord) -> None:
        """커밋 뒤 훅에서만 부른다. 블로킹하지 않는다."""
        ...

    async def aclose(self) -> None:
        """모든 구독을 끝내고 처리 태스크가 멈추기를 기다린다. 멱등. 그 뒤의 `publish`는 버린다."""
        ...


# --------------------------------------------------------------------------- 일정·리포트·유지보수


class SchedulerPort(Protocol):
    """일정 구동기에 대한 운영자 조작."""

    async def run_job(
        self,
        job_id: JobId,
        trigger: JobTrigger = JobTrigger.MANUAL,
        *,
        slot: str | None = None,
    ) -> JobRun:
        """작업을 지금 한 번 실행하고 그 실행 기록을 돌려준다. 가드와 단일 비행은 그대로 적용된다
        (불통이면 `skipped` 기록이 돌아온다).

        `slot`은 실행 키(`ids.job_run_key`)의 슬롯 이름이다. 수동 실행 명령은
        `ids.manual_slot(command_id)`를 넘긴다 — 명령 하나가 실행 하나가 되고, 같은 명령이 다시
        실행돼도 같은 키라 한 번만 돈다. None이면 구현이 정한다.
        """
        ...

    async def replan(self, trade_date: date) -> None:
        """그날의 일정을 다시 계산해 등록한다(캘린더 수정 뒤). 이미 지난 시각은 등록하지 않는다."""
        ...


class ReportingPort(Protocol):
    """집계·리포트·내보내기. 원장만 읽고, 자기 표에만 쓴다."""

    async def summarize_day(self, trade_date: date) -> DailySummary:
        """그 거래일의 집계를 계산해 저장한다. 멱등(다시 부르면 덮어쓴다)."""
        ...

    async def build_daily(self, trade_date: date) -> DailyReport:
        """일일 리포트를 만들어 저장한다. 멱등."""
        ...

    async def label_outcomes(
        self, trade_date: date, horizons: Collection[OutcomeHorizon] | None = None
    ) -> int:
        """판단 항목의 사후 결과를 라벨링한다. 새로 붙인 라벨 수. 멱등."""
        ...

    async def calibrate_costs(self, trade_date: date) -> int:
        """실제 체결의 수수료·세금으로 요율 일정을 보정한다. 추가한 일정 행 수."""
        ...

    async def check_invariants(self, trade_date: date) -> tuple[str, ...]:
        """원장 불변식을 검사한다. 위반 설명 목록(없으면 빈 튜플). 쓰지 않는다."""
        ...

    async def export(self, date_from: date, date_to: date, actor: str) -> tuple[Artifact, ...]:
        """기간의 Markdown + CSV 묶음을 만든다(양 끝 포함)."""
        ...


class MaintenancePort(Protocol):
    """백업과 보존 정리."""

    async def backup(self, actor: str) -> Artifact:
        """원장을 온라인 백업한다(무결성 검사 → 해시 → 원자적 교체)."""
        ...

    async def prune(self) -> int:
        """보존 기간이 지난 행·파일을 지운다(작은 묶음으로 나눠서). 지운 행 수."""
        ...

    async def cleanup_checkpoints(self) -> int:
        """종결된 지 오래된 실행의 체크포인트 스레드를 지운다. 지운 스레드 수."""
        ...

    async def wal_checkpoint(self) -> None:
        """WAL을 원장 파일로 내린다. 읽는 쪽 때문에 일부만 내려가도 오류가 아니다."""
        ...

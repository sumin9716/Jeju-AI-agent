"""오류 계층(5.4절). 프로젝트의 모든 예외는 `AgentError` 아래에 있다.

원칙
- 모든 오류는 안정된 snake_case `code`와 운영자에게 보여도 되는 `safe_message_ko`를 가진다.
  비밀 값·원문 응답 본문·계좌번호는 메시지에 넣지 않는다(로그·이벤트·API로 그대로 나간다).
- 브로커 오류는 "요청이 서버에 닿았는가"(`delivery`)를 반드시 싣는다. 주문은 **접수되지
  않았음이 증명된 경우에만** 다시 보낼 수 있다. 그 판정은 `classify_order_failure` 하나가
  한다(주문 경로가 예외 클래스를 제각각 해석하지 않게): 미도달(`never_reached_server`)이면
  1회, 미접수가 증명된 토큰 만료면 재발급 뒤 1회, 그 밖에는 절대 다시 보내지 않는다.
- 기한 초과는 내장 `TimeoutError`를 그대로 쓴다(`Clock.wait_for`).
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING, ClassVar, Final

from kiwoom_agent.core.about import EXIT_CONFIG
from kiwoom_agent.core.enums import CallLane, CommandErrorCode, Delivery, OrderFailureKind

if TYPE_CHECKING:
    # 런타임에는 import하지 않는다(models_ops → transitions → errors 순환을 피한다).
    from kiwoom_agent.core.models_ops import BrokerCallLog

# 저장소가 `DuplicateKeyError.constraint`에 넣는 잘 알려진 제약 이름.
CONSTRAINT_LIVE_ORDER_PER_SYMBOL: Final = "ux_orders_one_live_per_symbol"
CONSTRAINT_ORDER_CLIENT_KEY: Final = "ux_orders_client_key"
CONSTRAINT_ORDER_BROKER_NO: Final = "ux_orders_broker_no"

# `BrokerNotSent.cause_kind`: `BrokerPort.place_order(may_send=…)`의 전송 직전 확인이 거짓이었다.
NOT_SENT_GATE_CLOSED: Final = "gate_closed"


class AgentError(Exception):
    """프로젝트 공통 기반 예외."""

    code: ClassVar[str] = "agent_error"
    default_message_ko: ClassVar[str] = "내부 오류가 발생했습니다."

    def __init__(self, safe_message_ko: str | None = None) -> None:
        self.safe_message_ko: str = safe_message_ko or self.default_message_ko
        super().__init__(self.safe_message_ko)

    def __str__(self) -> str:
        return f"{self.code}: {self.safe_message_ko}"


# --------------------------------------------------------------------------- 설정·계약


class ConfigError(AgentError):
    """잘못된·모순된·모르는 설정. 시작을 거부하고 종료 코드 78로 끝낸다.

    `problems`에는 변수 이름과 이유만 담는다(값은 담지 않는다).
    """

    code = "config_error"
    default_message_ko = "설정이 올바르지 않습니다."
    exit_code: ClassVar[int] = EXIT_CONFIG

    def __init__(self, safe_message_ko: str | None = None, *, problems: Sequence[str] = ()) -> None:
        self.problems: tuple[str, ...] = tuple(problems)
        if safe_message_ko is None and self.problems:
            safe_message_ko = "설정 오류: " + "; ".join(self.problems)
        super().__init__(safe_message_ko)


class ContractError(AgentError):
    """계약 위반(카탈로그에 없는 타입, payload 불일치, 불변식 위반). 프로그램 오류다."""

    code = "contract_error"
    default_message_ko = "내부 계약을 위반했습니다."


class IllegalTransition(ContractError):
    """전이표에 없는 상태 전이. 호출자는 원장을 건드리기 전에 이 검사를 한다."""

    code = "illegal_transition"
    default_message_ko = "허용되지 않는 상태 전이입니다."

    def __init__(self, machine: str, state: str | None, trigger: str) -> None:
        self.machine = machine
        self.state = state
        self.trigger = trigger
        super().__init__(f"허용되지 않는 전이: {machine} {state or '(없음)'} + {trigger}")


class NotFound(AgentError):
    """서비스 포트에 준 id의 대상이 없다(저장소 포트는 예외 대신 None을 돌려준다)."""

    code = "not_found"
    default_message_ko = "대상을 찾을 수 없습니다."

    def __init__(self, kind: str, key: object) -> None:
        self.kind = kind
        self.key = str(key)
        super().__init__(f"{kind}을(를) 찾을 수 없습니다: {self.key}")


class NotSupported(AgentError):
    """구현이 이 선택 기능을 제공하지 않는다(예: 계좌 지문을 줄 수 없는 킷)."""

    code = "not_supported"
    default_message_ko = "지원하지 않는 기능입니다."


# --------------------------------------------------------------------------- 브로커


class BrokerError(AgentError):
    """브로커 호출 실패의 기반. `BrokerPort`는 이 계층의 예외만 밖으로 낸다.

    Attributes:
        delivery: 전송 사실. NOT_SENT일 때만 요청이 서버에 닿지 않았음이 증명된 것이다.
        api_id: 호출한 TR 식별자(알 때). 값 자체는 어댑터가 넣는다.
        http_status: HTTP 상태(응답을 받았을 때).
        broker_code: 브로커가 준 업무 코드(문자열로 정규화).
        call_log: 이 시도의 호출 기록(비밀을 지운 것). 주문·취소 호출이면 어댑터가 반드시 붙이고,
            실행 서비스가 그 주문의 결과 트랜잭션에 함께 쓴다(주문 기록이 로그 지연에 기대지 않게).
    """

    code = "broker_error"
    default_message_ko = "증권사 호출에 실패했습니다."
    call_log: "BrokerCallLog | None" = None

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        delivery: Delivery,
        api_id: str | None = None,
        http_status: int | None = None,
        broker_code: str | None = None,
    ) -> None:
        self.delivery = delivery
        self.api_id = api_id
        self.http_status = http_status
        self.broker_code = broker_code
        super().__init__(safe_message_ko)

    @property
    def never_reached_server(self) -> bool:
        """요청이 서버에 닿지 않았음이 증명됐는가. 주문 경로는 `classify_order_failure`로 묻는다."""
        return self.delivery is Delivery.NOT_SENT


class BrokerNotSent(BrokerError):
    """서버에 닿지 않았음이 증명된 실패: 연결 실패, 풀 대기 초과, limiter 거절, 로컬 검증 실패.

    `cause_kind` 가운데 두 값은 계약이다. `limiter_timeout`(차례가 오기 전에 기한이 지났다)과
    `gate_closed`(`NOT_SENT_GATE_CLOSED`, 전송 직전 확인이 거짓이었다)면 실행 서비스는 다시 보내지
    않고 닫는다. 나머지 값은 진단용이고 뜻에 기대지 않는다.
    """

    code = "broker_not_sent"
    default_message_ko = "요청을 보내지 못했습니다(서버에 닿지 않음)."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        cause_kind: str | None = None,
    ) -> None:
        self.cause_kind = cause_kind
        super().__init__(safe_message_ko, delivery=Delivery.NOT_SENT, api_id=api_id)


class BrokerAmbiguous(BrokerError):
    """닿았는지 알 수 없는 실패: 전송 뒤 타임아웃, 응답 중 끊김, 5xx, 주문번호 없는 성공.

    주문이면 절대 다시 보내지 않고 UNKNOWN으로 두어 조회로 해소한다. 완전한 응답을 받았지만
    아무것도 증명하지 못하는 경우는 `delivery=RESPONDED`로 만든다.
    """

    code = "broker_ambiguous"
    default_message_ko = "요청 결과를 확인할 수 없습니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        delivery: Delivery = Delivery.AMBIGUOUS,
        http_status: int | None = None,
        hint_order_no: str | None = None,
    ) -> None:
        if delivery is Delivery.NOT_SENT:
            raise ValueError("BrokerAmbiguous는 NOT_SENT일 수 없다. BrokerNotSent를 써라")
        self.hint_order_no = hint_order_no
        super().__init__(safe_message_ko, delivery=delivery, api_id=api_id, http_status=http_status)


class BrokerActionMismatch(BrokerAmbiguous):
    """주문 응답 문구가 요청과 다른 동작을 명시했다(방향 트립와이어, I-9). 주문 결과는 UNKNOWN이다.

    완전한 응답을 받았으므로 `delivery`는 언제나 `RESPONDED`다. `classify_order_failure`는
    이것을 `UNKNOWN`으로 분류하고(재전송 금지), 실행 서비스가 `isinstance`로 알아보고 종목 차단
    `TRIPWIRE`와 `HALTED(order_path_fault)`를 건다(7.1절). 동작 낱말은 와이어 어휘라 어댑터만
    판정한다.
    """

    code = "broker_action_mismatch"
    default_message_ko = "증권사 응답이 요청과 다른 동작을 가리킵니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        http_status: int | None = None,
        hint_order_no: str | None = None,
    ) -> None:
        super().__init__(
            safe_message_ko,
            api_id=api_id,
            delivery=Delivery.RESPONDED,
            http_status=http_status,
            hint_order_no=hint_order_no,
        )


class BrokerRejected(BrokerError):
    """브로커의 업무 거절(잔고 부족, 가격 범위 등). 서버가 분명히 거절했으므로 주문은 없다."""

    code = "broker_rejected"
    default_message_ko = "증권사가 요청을 거절했습니다."

    def __init__(
        self,
        reject_code: str,
        text: str,
        *,
        api_id: str | None = None,
        http_status: int | None = None,
        symbol_level: bool = False,
    ) -> None:
        self.reject_code = reject_code
        self.text = text
        # 종목 자체가 사유인 거절이면 그날 그 종목을 차단한다(7.1절).
        self.symbol_level = symbol_level
        super().__init__(
            f"증권사 거절({reject_code})",
            delivery=Delivery.RESPONDED,
            api_id=api_id,
            http_status=http_status,
            broker_code=reject_code,
        )


class BrokerRateLimited(BrokerError):
    """서버의 유량 거절. 조회는 간격을 학습해 재시도하고, 주문은 재전송하지 않는다.

    Attributes:
        api_id: 거절당한 TR. 항상 채운다.
        limit_n: 서버가 알려 준 한도(초당 건수 등)를 읽을 수 있었을 때만.
        retry_after_s: 서버가 알려 준 대기 시간(있을 때).
    """

    code = "broker_rate_limited"
    default_message_ko = "증권사 호출 한도를 넘었습니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str,
        limit_n: int | None = None,
        retry_after_s: float | None = None,
        http_status: int | None = None,
        broker_code: str | None = None,
    ) -> None:
        self.limit_n = limit_n
        self.retry_after_s = retry_after_s
        super().__init__(
            safe_message_ko,
            delivery=Delivery.RESPONDED,
            api_id=api_id,
            http_status=http_status,
            broker_code=broker_code,
        )


class BrokerAuthExpired(BrokerError):
    """토큰 만료 신호. 재발급 1회 + 재시도 1회까지만 한다.

    Attributes:
        not_accepted_proven: 주문·취소 호출에서 이 응답이 "접수되지 않았다"를 증명하는가.
            어댑터는 **본문의 재인증 코드**를 받았고 "그 코드는 미접수를 뜻한다"는 와이어 가정이
            켜져 있을 때만 True로 만든다. HTTP 상태만으로 만료를 안 경우는 False이며, 그때
            주문은 다시 보내지 않고 UNKNOWN으로 둔다(7.1절). 조회에는 쓰이지 않는다.
    """

    code = "broker_auth_expired"
    default_message_ko = "접근 토큰이 만료됐습니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        http_status: int | None = None,
        broker_code: str | None = None,
        not_accepted_proven: bool = False,
    ) -> None:
        self.not_accepted_proven = not_accepted_proven
        super().__init__(
            safe_message_ko,
            delivery=Delivery.RESPONDED,
            api_id=api_id,
            http_status=http_status,
            broker_code=broker_code,
        )


class BrokerAuthFatal(BrokerError):
    """고칠 수 없는 인증 실패(잘못된 키 등). 래치가 걸리고 거래 상태는 HALTED(broker_auth)."""

    code = "broker_auth_fatal"
    default_message_ko = "증권사 인증에 실패했습니다. 키 설정을 확인하세요."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        delivery: Delivery = Delivery.RESPONDED,
        api_id: str | None = None,
        http_status: int | None = None,
        broker_code: str | None = None,
    ) -> None:
        super().__init__(
            safe_message_ko,
            delivery=delivery,
            api_id=api_id,
            http_status=http_status,
            broker_code=broker_code,
        )


class BrokerMaintenance(BrokerError):
    """점검 중으로 보이는 응답(JSON이 아닌 본문 등). 120초 물러난다.

    응답은 받았지만 요청이 처리됐는지는 증명하지 못하므로 주문 경로는 UNKNOWN으로 다룬다.
    """

    code = "broker_maintenance"
    default_message_ko = "증권사 서버가 점검 중인 것으로 보입니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        http_status: int | None = None,
        retry_after_s: float = 120.0,
    ) -> None:
        self.retry_after_s = retry_after_s
        super().__init__(
            safe_message_ko, delivery=Delivery.RESPONDED, api_id=api_id, http_status=http_status
        )


class WireContractError(BrokerError):
    """응답이 가정한 모양과 다르다(필수 키 없음, 값 해석 불가). 응답을 버리고 wire_drift를 낸다."""

    code = "wire_contract_error"
    default_message_ko = "증권사 응답 형식이 예상과 다릅니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        missing_keys: Sequence[str] = (),
        unexpected_keys: Sequence[str] = (),
        http_status: int | None = None,
    ) -> None:
        self.missing_keys: tuple[str, ...] = tuple(missing_keys)
        self.unexpected_keys: tuple[str, ...] = tuple(unexpected_keys)
        super().__init__(
            safe_message_ko, delivery=Delivery.RESPONDED, api_id=api_id, http_status=http_status
        )


class BrokerUnavailable(BrokerError):
    """회로 차단기가 열려 호출하지 않았다. 요청은 서버에 닿지 않았다."""

    code = "broker_unavailable"
    default_message_ko = "증권사 연결이 일시 차단됐습니다."

    def __init__(
        self,
        safe_message_ko: str | None = None,
        *,
        api_id: str | None = None,
        lane: CallLane | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        self.lane = lane
        self.retry_after_s = retry_after_s
        super().__init__(safe_message_ko, delivery=Delivery.NOT_SENT, api_id=api_id)


def classify_order_failure(error: BrokerError) -> OrderFailureKind:
    """주문·취소 전송이 실패했을 때 다음 행동을 정하는 유일한 해석(7.1절 8단계).

    - REJECTED: 업무 거부. 주문은 없다.
    - NOT_SENT: 서버에 닿지 않았음이 증명됐다. 재전송 횟수가 남았으면 1회 다시 보낸다(사유가
      `limiter_timeout`·`gate_closed`면 다시 보내지 않는다 — `BrokerNotSent` 설명).
    - REAUTH: 미접수가 증명된 토큰 만료. 토큰을 재발급한 뒤 1회 다시 보낸다.
    - UNKNOWN: 그 밖의 전부(애매, 유량 거부, 점검, 해석 불가, 증명 없는 만료). **다시 보내지
      않는다.** 모르는 종류의 브로커 오류가 새로 생겨도 여기로 떨어진다(닫힌 실패).

    재전송 횟수와 기한은 호출자가 주문 행의 카운터로 따로 본다.
    """
    if isinstance(error, BrokerRejected):
        return OrderFailureKind.REJECTED
    if error.never_reached_server:
        return OrderFailureKind.NOT_SENT
    if isinstance(error, BrokerAuthExpired) and error.not_accepted_proven:
        return OrderFailureKind.REAUTH
    return OrderFailureKind.UNKNOWN


class WsClosed(AgentError):
    """실시간 소켓이 닫혔다. `clean`은 정상 종료 핸드셰이크 여부."""

    code = "ws_closed"
    default_message_ko = "실시간 연결이 끊겼습니다."

    def __init__(self, close_code: int | None, reason: str, *, clean: bool) -> None:
        self.close_code = close_code
        self.reason = reason
        self.clean = clean
        super().__init__(f"실시간 연결 종료(code={close_code}, clean={clean})")


# --------------------------------------------------------------------------- 저장소


class StorageError(AgentError):
    """원장 접근 실패의 기반."""

    code = "storage_error"
    default_message_ko = "원장 접근에 실패했습니다."


class DuplicateKeyError(StorageError):
    """유일 제약 위반. 멱등 삽입(`created=False`)으로 표현되지 않는 경우에만 올린다."""

    code = "duplicate_key"
    default_message_ko = "이미 존재하는 키입니다."

    def __init__(
        self, safe_message_ko: str | None = None, *, constraint: str | None = None
    ) -> None:
        self.constraint = constraint
        super().__init__(safe_message_ko)


class StaleStateError(StorageError):
    """CAS 패배. `current`에는 지금의 행(코어 모델)이 담긴다."""

    code = "stale_state"
    default_message_ko = "다른 처리로 상태가 이미 바뀌었습니다."

    def __init__(
        self, safe_message_ko: str | None = None, *, current: object | None = None
    ) -> None:
        self.current = current
        super().__init__(safe_message_ko)


class WriteNotAllowedError(StorageError):
    """이 프로세스가 쓸 수 없는 테이블에 쓰려 했다(api 쓰기 가드)."""

    code = "write_not_allowed"
    default_message_ko = "이 프로세스는 해당 테이블에 쓸 수 없습니다."


class LedgerUnavailableError(StorageError):
    """원장에 쓸 수 없다(busy 재시도 소진, 디스크 오류). 거래 상태는 HALTED(ledger_fault)."""

    code = "ledger_unavailable"
    default_message_ko = "원장에 기록할 수 없습니다."


class SchemaMismatchError(StorageError):
    """원장의 스키마 버전이 `SCHEMA_VERSION`과 다르다. 고쳐 쓰지 않고 시작을 거부한다."""

    code = "schema_mismatch"
    default_message_ko = "원장 스키마 버전이 프로그램과 다릅니다. migrate를 실행하세요."

    def __init__(self, *, expected: int, found: int | None) -> None:
        self.expected = expected
        self.found = found
        super().__init__(f"원장 스키마 버전 불일치(기대 {expected}, 실제 {found})")


# --------------------------------------------------------------------------- 서비스


class CommandRejected(AgentError):
    """명령 처리기가 업무 규칙으로 거절했다. 디스패처가 `rejected(error_code)`로 끝낸다."""

    code = "command_rejected"
    default_message_ko = "명령을 수행할 수 없습니다."

    def __init__(
        self,
        error_code: CommandErrorCode,
        safe_message_ko: str | None = None,
        *,
        detail: dict[str, object] | None = None,
    ) -> None:
        self.error_code = error_code
        self.detail = detail
        super().__init__(safe_message_ko)


class MarketDataStale(AgentError):
    """기한 안에 신선한 시세를 얻지 못했다. 오래된 값으로 주문 가격을 정하지 않는다."""

    code = "market_data_stale"
    default_message_ko = "시세가 오래됐거나 없습니다."

    def __init__(self, symbol: str, *, age_s: float | None = None) -> None:
        self.symbol = symbol
        self.age_s = age_s
        super().__init__(f"시세가 오래됐거나 없습니다({symbol})")


class AccountStale(AgentError):
    """기한 안에 완전한 계좌 스냅샷을 얻지 못했다. 진입은 건너뛴다."""

    code = "account_stale"
    default_message_ko = "계좌 스냅샷을 제때 새로 고치지 못했습니다."

    def __init__(self, safe_message_ko: str | None = None, *, age_s: float | None = None) -> None:
        self.age_s = age_s
        super().__init__(safe_message_ko)


class CalendarMissing(AgentError):
    """그 날짜의 캘린더 행이 없다. 닫힌 실패: 거래일로 추정하지 않는다."""

    code = "calendar_missing"
    default_message_ko = "거래일 캘린더에 해당 날짜가 없습니다."

    def __init__(self, date_text: str) -> None:
        self.date_text = date_text
        super().__init__(f"거래일 캘린더에 {date_text}이(가) 없습니다")

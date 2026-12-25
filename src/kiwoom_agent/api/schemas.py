"""대시보드 와이어 계약: 요청·응답·스트림 모델과 api 계층의 공용 이름(api.md 2절, 3절).

규칙
- 모든 와이어 모델은 `ApiModel` 아래에 있고 이 파일에만 있다. 이 파일과 여기서 만들어지는
  `web/openapi.json`, `web/src/api/schema.d.ts`는 동결 파일이다(바꾸려면 요청 파일을 쓴다).
- 응답 쪽 필드에는 기본값이 없다. 모르는 값은 생략하지 않고 `null`로 보낸다 — 화면이 "값이 없음"과
  "서버가 빠뜨림"을 헷갈리지 않게 한다. 기본값은 요청 본문(`*In`)의 선택 필드에만 있다.
- core 모델을 상속하지 않고 필드를 다시 적는다. core에 필드가 늘어도 응답이 저절로 넓어지지 않게
  해서 비밀이 새는 길을 막는다. 둘이 어긋나면 `PROJECTIONS`를 읽는 단위 테스트가 실패한다.
- `of(...)`의 키워드 이름은 그 모델이 더한 필드의 이름과 같다. 원본만으로(또는 `now`로) 정해지는
  파생 값은 `of`가 계산하고, 다른 원천이 필요한 값은 경로 함수가 넘긴다.
- docstring은 OpenAPI의 `description`이 되므로 계약의 일부다.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Any, Final, Literal, Self

from fastapi import Header, Path, Query
from pydantic import AfterValidator, AwareDatetime, Field, Strict, StringConstraints

from kiwoom_agent.core.about import PAGE_LIMIT_MAX
from kiwoom_agent.core.enums import (
    ApprovalStatus,
    ApprovalVerdict,
    ArtifactKind,
    AuditOutcome,
    BarInterval,
    BlockScope,
    CalendarYearStatus,
    CallLane,
    CancelReason,
    CancelScope,
    ClockKind,
    CommandErrorCode,
    CommandSource,
    CommandStatus,
    ComponentStatus,
    Conviction,
    DataQuality,
    DayKind,
    DecisionAction,
    DecisionItemKind,
    DecisionRecordStatus,
    DecisionStatus,
    Delivery,
    DiffAction,
    DiffCode,
    DiffResolveAction,
    DiffSeverity,
    EntryStyle,
    EvidenceTag,
    ExitUrgency,
    FeeTaxSource,
    FillKind,
    FillSource,
    FlattenScope,
    InstrumentClass,
    InstrumentFlag,
    IntentPurpose,
    IntentResult,
    IntentSource,
    IntentState,
    ItemResult,
    JobId,
    JobRunStatus,
    JobTrigger,
    KiwoomEnv,
    Market,
    MarketView,
    NotificationOp,
    NotificationStatus,
    OrderActionKind,
    OrderActionState,
    OrderAttribution,
    OrderState,
    OrderType,
    OutcomeHorizon,
    PlanEventKind,
    PlanOrigin,
    PlanState,
    PositionOrigin,
    PriceStyle,
    ProcessKind,
    QuoteSource,
    RateConfidence,
    RateSource,
    ReconcileOutcome,
    ReconcileScope,
    ReconcileTrigger,
    ReportBlockKind,
    ResolveAction,
    RiskDecision,
    RiskStage,
    Rounding,
    RuleOutcome,
    RunKind,
    RunOutcome,
    RunStatus,
    SessionPhase,
    SettingSource,
    Severity,
    Side,
    SizeBucket,
    SizeConstraint,
    SkipReason,
    StateReason,
    StopKind,
    SymbolBlockReason,
    TradingMode,
    TradingState,
    WatchRole,
)
from kiwoom_agent.core.events import EventRecord
from kiwoom_agent.core.model import (
    HhMm,
    JsonObject,
    JsonPlain,
    KoText,
    NonEmptyStr,
    Sha256Hex,
    ShortText,
    Symbol,
    Value,
)
from kiwoom_agent.core.models_account import (
    AccountSnapshot,
    DailySummary,
    EquityPoint,
    Holding,
    Position,
    PositionPlan,
    PositionPlanEvent,
    ReconcileDiff,
    ReconcileRun,
    SymbolBlock,
)
from kiwoom_agent.core.models_agent import (
    AgentRun,
    ApprovalRequest,
    ContextSnapshot,
    DecisionItem,
    DecisionRecord,
    LlmUsage,
    ModelCall,
    OutcomeLabel,
    PromptVersion,
)
from kiwoom_agent.core.models_market import (
    Bar,
    CalendarYear,
    FeeRate,
    Instrument,
    MarketDay,
    Quote,
    SessionInstants,
    TaxRate,
    WatchlistEntry,
)
from kiwoom_agent.core.models_ops import (
    Artifact,
    AuditEntry,
    BrokerCallLog,
    CommandRecord,
    ConformanceFinding,
    ConformanceRun,
    DailyReport,
    Heartbeat,
    JobRun,
    Notification,
    ReportBlock,
    TradingStateRecord,
)
from kiwoom_agent.core.models_trading import (
    Fill,
    Order,
    OrderAction,
    OrderIntent,
    PricePolicy,
    RiskVerdict,
    RuleResult,
)
from kiwoom_agent.core.money import (
    Krw,
    KrwNonNeg,
    Price,
    Qty,
    QtyPos,
    Ratio,
    avg_price,
    decimal_to_text,
    pct_change,
)
from kiwoom_agent.core.settings import RuntimeSettingSpec, SettingInfo
from kiwoom_agent.core.timeutil import UtcDateTime, to_utc
from kiwoom_agent.core.transitions import CANCELABLE_ORDER_STATES, REASON_RULES

# --------------------------------------------------------------------------- 와이어 전용 열거형


class ErrorCode(StrEnum):
    """오류 봉투의 코드. 화면은 HTTP 상태가 아니라 이 값으로 갈라진다."""

    BAD_REQUEST = "bad_request"
    UNAUTHENTICATED = "unauthenticated"
    ORIGIN_REJECTED = "origin_rejected"
    CSRF_FAILED = "csrf_failed"
    NOT_FOUND = "not_found"
    IDEMPOTENCY_KEY_REUSE = "idempotency_key_reuse"
    EXPECTATION_FAILED = "expectation_failed"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    VALIDATION_ERROR = "validation_error"
    IDEMPOTENCY_KEY_REQUIRED = "idempotency_key_required"
    LOGIN_THROTTLED = "login_throttled"
    INTERNAL_ERROR = "internal_error"
    LEDGER_UNAVAILABLE = "ledger_unavailable"
    SHUTTING_DOWN = "shutting_down"
    TRADER_UNAVAILABLE = "trader_unavailable"
    LOGIN_UNAVAILABLE = "login_unavailable"


class ControlAction(StrEnum):
    """거래 상태 화면의 버튼. 켜고 끄는 힌트일 뿐이고 판정은 trader가 한다."""

    KILL = "kill"
    PAUSE = "pause"
    RESUME = "resume"
    RESET = "reset"
    FLATTEN = "flatten"


class ResetReason(StrEnum):
    """재개할 수 없어서 클라이언트가 전부 다시 조회해야 하는 이유."""

    BAD_LAST_EVENT_ID = "bad_last_event_id"
    EPOCH_CHANGED = "epoch_changed"
    AHEAD_OF_SERVER = "ahead_of_server"
    TOO_FAR_BEHIND = "too_far_behind"


class ByeReason(StrEnum):
    """서버가 스트림을 끝낸 이유. 다시 붙을지, 로그인으로 갈지를 정한다."""

    SHUTDOWN = "shutdown"
    SESSION_EXPIRED = "session_expired"
    TOO_MANY_STREAMS = "too_many_streams"
    TOO_SLOW = "too_slow"


class MarkerKind(StrEnum):
    """차트 표식의 종류."""

    FILL = "fill"
    DECISION = "decision"


class RiskLimitKey(StrEnum):
    """리스크 화면의 한도 행."""

    DAILY_LOSS = "daily_loss"
    DRAWDOWN = "drawdown"
    ENTRIES = "entries"
    ENTRY_ORDERS = "entry_orders"
    POSITIONS = "positions"
    GROSS_EXPOSURE = "gross_exposure"


class ApprovalStatusQuery(StrEnum):
    """승인 목록의 상태 필터. `all` 말고는 core `ApprovalStatus`와 같은 값이다."""

    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    CANCELED = "canceled"
    ALL = "all"


# --------------------------------------------------------------------------- 기반과 도우미


class ApiModel(Value):
    """모든 와이어 모델의 기반: 불변이고 모르는 필드를 거부한다."""


def _project[M: ApiModel](cls: type[M], src: object, /, **extra: object) -> M:
    """원본에서 같은 이름의 필드를 옮겨 담는다. `extra`는 더하거나 바꿔 넣을 값이다."""
    values = {name: getattr(src, name) for name in cls.model_fields if name not in extra}
    return cls.model_validate({**values, **extra})


def _maybe[S, T](convert: Callable[[S], T], value: S | None) -> T | None:
    return None if value is None else convert(value)


def _unix_s(at: datetime) -> int:
    """차트 축에 쓰는 unix 초."""
    return int(at.timestamp())


# --------------------------------------------------------------------------- 오류 봉투 (2.5절)


class ErrorBody(ApiModel):
    """오류의 내용. `message`는 운영자에게 보여도 되는 한국어 문구, `details`는 코드별 자료다."""

    code: ErrorCode
    message: str
    request_id: str
    details: JsonObject


class ErrorOut(ApiModel):
    """모든 오류 응답의 봉투. 입력값은 되돌려 보내지 않는다."""

    error: ErrorBody


ERROR_STATUS: Final[Mapping[ErrorCode, int]] = MappingProxyType(
    {
        ErrorCode.BAD_REQUEST: 400,
        ErrorCode.UNAUTHENTICATED: 401,
        ErrorCode.ORIGIN_REJECTED: 403,
        ErrorCode.CSRF_FAILED: 403,
        ErrorCode.NOT_FOUND: 404,
        ErrorCode.IDEMPOTENCY_KEY_REUSE: 409,
        ErrorCode.EXPECTATION_FAILED: 409,
        ErrorCode.PAYLOAD_TOO_LARGE: 413,
        ErrorCode.UNSUPPORTED_MEDIA_TYPE: 415,
        ErrorCode.VALIDATION_ERROR: 422,
        ErrorCode.IDEMPOTENCY_KEY_REQUIRED: 428,
        ErrorCode.LOGIN_THROTTLED: 429,
        ErrorCode.INTERNAL_ERROR: 500,
        ErrorCode.LEDGER_UNAVAILABLE: 503,
        ErrorCode.SHUTTING_DOWN: 503,
        ErrorCode.TRADER_UNAVAILABLE: 503,
        ErrorCode.LOGIN_UNAVAILABLE: 503,
    }
)

# 고정 문구. 예외의 원문이나 입력값이 응답으로 새지 않도록 코드마다 하나만 쓴다.
ERROR_MESSAGES_KO: Final[Mapping[ErrorCode, str]] = MappingProxyType(
    {
        ErrorCode.BAD_REQUEST: "요청 형식이 올바르지 않습니다.",
        ErrorCode.UNAUTHENTICATED: "로그인이 필요합니다.",
        ErrorCode.ORIGIN_REJECTED: "허용되지 않은 접속 주소입니다.",
        ErrorCode.CSRF_FAILED: "보안 토큰이 맞지 않습니다. 새로 고친 뒤 다시 시도하세요.",
        ErrorCode.NOT_FOUND: "대상을 찾을 수 없습니다.",
        ErrorCode.IDEMPOTENCY_KEY_REUSE: "같은 요청 키가 다른 내용의 요청에 이미 쓰였습니다.",
        ErrorCode.EXPECTATION_FAILED: "서버의 프로필이 화면과 다릅니다. 새로 고친 뒤 확인하세요.",
        ErrorCode.PAYLOAD_TOO_LARGE: "요청 본문이 너무 큽니다.",
        ErrorCode.UNSUPPORTED_MEDIA_TYPE: "요청 본문은 JSON이어야 합니다.",
        ErrorCode.VALIDATION_ERROR: "입력값을 확인하세요.",
        ErrorCode.IDEMPOTENCY_KEY_REQUIRED: "명령에는 Idempotency-Key 헤더가 필요합니다.",
        ErrorCode.LOGIN_THROTTLED: "로그인 시도가 너무 많습니다. 잠시 뒤 다시 시도하세요.",
        ErrorCode.INTERNAL_ERROR: "서버 오류가 발생했습니다.",
        ErrorCode.LEDGER_UNAVAILABLE: "원장이 잠시 응답하지 않습니다.",
        ErrorCode.SHUTTING_DOWN: "서버가 종료 중입니다.",
        ErrorCode.TRADER_UNAVAILABLE: "트레이더가 응답하지 않아 이 명령을 받을 수 없습니다.",
        ErrorCode.LOGIN_UNAVAILABLE: "대시보드 로그인이 설정되지 않았습니다.",
    }
)


class ApiError(Exception):
    """api 계층의 예외. 오류 처리기가 `envelope()`를 그대로 응답 본문으로 쓴다.

    `message`를 주지 않으면 코드의 고정 문구를 쓴다. `message`·`details`는 응답에 그대로
    나가므로 비밀이나 입력값을 넣지 않는다.
    """

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        details: JsonObject | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.code: ErrorCode = code
        self.status: int = ERROR_STATUS[code]
        self.message: str = message or ERROR_MESSAGES_KO[code]
        self.details: JsonObject = dict(details) if details is not None else {}
        self.headers: dict[str, str] = dict(headers) if headers is not None else {}
        super().__init__(f"{code.value}: {self.message}")

    def envelope(self, request_id: str) -> ErrorOut:
        return ErrorOut(
            error=ErrorBody(
                code=self.code,
                message=self.message,
                request_id=request_id,
                details=self.details,
            )
        )


# --------------------------------------------------------------------------- 매개변수 별칭 (2.4절)

_SYMBOL_PATTERN: Final = r"^[0-9A-Z]{6}$"
# 브라우저가 정확히 다루는 정수의 상한. 더 큰 id는 저장소까지 가면 SQLite의 OverflowError(500)가
# 되므로 입구에서 422로 막는다.
_ROW_ID_MAX: Final = 2**53 - 1
# 조회 구간의 날짜·시각은 캘린더의 `year`와 같은 2000~2100년만 받는다. 끝값 근처의 날짜는 UTC 변환과
# 기본 구간 계산(`to + 1일`, `to - 90일`)에서 OverflowError(500)가 된다.
_RangeDate = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))]
_RangeInstant = Annotated[
    AwareDatetime,
    # to_utc보다 먼저 걸러야 한다. OverflowError는 pydantic이 422로 바꾸지 않는다.
    Field(ge=datetime(2000, 1, 1, tzinfo=UTC), lt=datetime(2101, 1, 1, tzinfo=UTC)),
    AfterValidator(to_utc),
]

CursorParam = Annotated[str | None, Query(max_length=256, pattern=r"^[A-Za-z0-9_-]+$")]
LimitParam = Annotated[int | None, Query(ge=1, le=PAGE_LIMIT_MAX)]
IdPath = Annotated[str, Path(min_length=1, max_length=200)]
SymbolPath = Annotated[str, Path(pattern=_SYMBOL_PATTERN)]
RowIdPath = Annotated[int, Path(gt=0, le=_ROW_ID_MAX)]
# 템플릿이 `{id}`인 경로용. 처리 함수의 인자 이름이 내장 함수 `id`를 가리지 않게 한다.
RowIdAliasPath = Annotated[int, Path(alias="id", gt=0, le=_ROW_ID_MAX)]
RowIdQuery = Annotated[int | None, Query(gt=0, le=_ROW_ID_MAX)]
# 이벤트 위치. 0은 "맨 처음부터"다.
EventIdQuery = Annotated[int | None, Query(ge=0, le=_ROW_ID_MAX)]
# 저장소 필터(core)가 같은 형식을 요구한다. 여기서 막지 않으면 틀린 종목이 500이 된다.
SymbolQuery = Annotated[str | None, Query(pattern=_SYMBOL_PATTERN)]
FromDateQuery = Annotated[_RangeDate | None, Query(alias="from")]
ToDateQuery = Annotated[_RangeDate | None, Query(alias="to")]
FromInstantQuery = Annotated[_RangeInstant | None, Query(alias="from")]
ToInstantQuery = Annotated[_RangeInstant | None, Query(alias="to")]
# 선택 매개변수인 이유: 없으면 422가 아니라 428로 답한다. 형식도 여기서 보지 않는다 —
# 판정은 submit_command 한 곳(core.ids.is_valid_idempotency_key)이 한다.
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]

# --------------------------------------------------------------------------- 공통 응답 (3.2절)


class OkOut(ApiModel):
    """돌려줄 자료가 없는 성공 응답."""

    ok: bool


class HealthOut(ApiModel):
    """프로세스가 살아 있다. 원장은 보지 않는다."""

    status: Literal["ok"]


class ReadyOut(ApiModel):
    """원장이 열려 있고 프로필이 설정과 같다."""

    status: Literal["ready"]
    profile: str


# --------------------------------------------------------------------------- 명령 요청 (3.2절)


class ExpectIn(ApiModel):
    """화면이 믿고 있는 서버의 모습. 프로필이 다르면 명령을 받지 않는다."""

    profile: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    version: Annotated[int, Strict(), Field(ge=0)] | None = None


class ExpectVersionIn(ExpectIn):
    """화면이 본 버전까지 맞아야 하는 명령의 기대값. 그 사이 바뀌었으면 trader가 거절한다."""

    version: Annotated[int, Strict(), Field(ge=0)]


class CommandIn(ApiModel):
    """모든 명령 본문의 기반. 내용이 더 없는 명령은 이것을 그대로 쓴다."""

    expect: ExpectIn


class ReasonIn(CommandIn):
    """긴급 정지·일시정지."""

    reason_text: ShortText | None = None


class ResumeIn(CommandIn):
    """거래 재개. 프로필 이름을 다시 입력해야 한다."""

    expect: ExpectVersionIn
    confirm_profile: str


class ResetIn(CommandIn):
    """자동 중단·긴급 정지의 초기화. 확인한 사유를 모두 적어야 한다."""

    expect: ExpectVersionIn
    confirm_profile: str
    ack_reasons: tuple[StateReason, ...]


class FlattenIn(CommandIn):
    """전량 청산. `scope`가 `symbol`이면 종목이 필요하다."""

    scope: FlattenScope
    symbol: Symbol | None = None


class ManualExitIn(CommandIn):
    """수동 청산. 수량이 없으면 매도 가능한 전량이다."""

    qty: QtyPos | None = None
    urgency: ExitUrgency = ExitUrgency.NORMAL


class CancelAllIn(CommandIn):
    """미체결 주문 일괄 취소."""

    scope: CancelScope


class ResolveOrderIn(CommandIn):
    """결과를 알 수 없는 주문의 수동 해소. `adopt`에는 브로커 주문번호가 필요하다."""

    action: ResolveAction
    broker_order_no: str | None = None


class ApprovalDecisionIn(CommandIn):
    """진입 승인 판정."""

    verdict: ApprovalVerdict
    note: ShortText | None = None


class SettingSetIn(CommandIn):
    """런타임 설정 변경. 느슨해지는 변경이면 `confirm_profile`이 필요하다."""

    expect: ExpectVersionIn
    value: JsonPlain
    confirm_profile: str | None = None


class CalendarDayIn(CommandIn):
    """거래일 캘린더의 하루. 휴장일에는 시각을 넣지 않는다."""

    is_open: bool
    kind: DayKind
    open_time: HhMm | None = None
    close_time: HhMm | None = None
    note: ShortText | None = None


class BlockIn(CommandIn):
    """종목 차단."""

    symbol: Symbol
    scope: BlockScope = BlockScope.ALL
    note: ShortText | None = None


class UnblockIn(CommandIn):
    """종목 차단 해제."""

    scope: BlockScope = BlockScope.ALL
    note: ShortText | None = None


class ReconcileRunIn(CommandIn):
    """수동 대사."""

    scope: ReconcileScope = ReconcileScope.FULL


class ResolveDiffIn(CommandIn):
    """대사 차이의 수동 해소."""

    action: DiffResolveAction
    note: ShortText | None = None


class ExportIn(CommandIn):
    """기간 리포트 내보내기. 양 끝을 포함한다."""

    date_from: date
    date_to: date


# --------------------------------------------------------------------------- 명령 응답 (3.2절)


class CommandOut(ApiModel):
    """명령의 현재 상태. 실패·거절도 HTTP 200이며 `status`와 `error_code`로 읽는다."""

    command_id: int
    type: NonEmptyStr
    status: CommandStatus
    result: JsonObject | None
    error_code: CommandErrorCode | None
    error_message: ShortText | None
    created_at: UtcDateTime
    finished_at: UtcDateTime | None

    @classmethod
    def of(cls, rec: CommandRecord, /) -> Self:
        return _project(cls, rec, command_id=rec.id)


class CommandRowOut(CommandOut):
    """명령 이력의 한 줄. 멱등 키와 청구한 인스턴스는 내보내지 않는다."""

    payload: JsonObject
    source: CommandSource
    actor: NonEmptyStr
    priority: int
    expires_at: UtcDateTime
    claimed_at: UtcDateTime | None


class CommandPage(ApiModel):
    items: tuple[CommandRowOut, ...]
    next_cursor: str | None


# --------------------------------------------------------------------------- 인증·메타 (3.2절)


class LoginIn(ApiModel):
    """로그인 요청."""

    username: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    # repr에서 뺀다. 본문을 로그에 적는 코드가 생겨도 비밀번호는 남지 않는다.
    password: Annotated[str, StringConstraints(min_length=1, max_length=256), Field(repr=False)]


class SessionOut(ApiModel):
    """로그인한 세션. `csrf_token`은 변경 요청의 `X-CSRF-Token` 헤더로 되돌려 보낸다."""

    username: str
    csrf_token: Annotated[str, Field(repr=False)]
    created_at: UtcDateTime
    expires_at: UtcDateTime
    profile: str


class MetaOut(ApiModel):
    """로그인 전에도 보이는 서버 정보. 로그인 화면의 모드 배너와 버전 어긋남 검사에 쓴다."""

    profile: str
    env: KiwoomEnv
    trading_mode: TradingMode
    build_id: str
    contract_version: str


# --------------------------------------------------------------------------- 계좌 (3.3절)


class HoldingOut(ApiModel):
    """브로커가 말하는 보유 한 종목."""

    symbol: Symbol
    name: str | None
    qty: Qty
    sellable_qty: Qty
    avg_cost: Ratio
    eval_price: Price | None

    @classmethod
    def of(cls, holding: Holding, /) -> Self:
        return _project(cls, holding)


class EquityPointOut(ApiModel):
    """평가 자산 시계열의 한 점. `t`는 차트 축에 쓰는 unix 초다."""

    t: int
    at: UtcDateTime
    trade_date: date
    equity_krw: Krw
    cash_krw: Krw
    exposure_krw: KrwNonNeg
    realized_today_krw: Krw
    unrealized_krw: Krw

    @classmethod
    def of(cls, point: EquityPoint, /) -> Self:
        return _project(cls, point, t=_unix_s(point.at))


class EquityPointList(ApiModel):
    items: tuple[EquityPointOut, ...]
    next_cursor: str | None


class DailySummaryOut(ApiModel):
    """거래일 하루의 집계. `return_pct`는 시작 자산이 0 이하면 `null`이다."""

    trade_date: date
    start_equity_krw: Krw
    end_equity_krw: Krw
    realized_pnl_krw: Krw
    unrealized_pnl_krw: Krw
    fees_krw: KrwNonNeg
    taxes_krw: KrwNonNeg
    turnover_krw: KrwNonNeg
    n_entries: int
    n_exits: int
    n_round_trips: int
    n_wins: int
    n_losses: int
    max_drawdown_pct: Ratio | None
    llm_cost_usd_micros: int
    n_cycles: int
    n_llm_calls: int
    return_pct: Ratio | None

    @classmethod
    def of(cls, summary: DailySummary, /) -> Self:
        start = summary.start_equity_krw
        return _project(
            cls,
            summary,
            return_pct=pct_change(summary.end_equity_krw, start) if start > 0 else None,
        )


class DailySummaryList(ApiModel):
    items: tuple[DailySummaryOut, ...]
    next_cursor: str | None


class AccountBriefOut(ApiModel):
    """최신 계좌 스냅샷의 요약(보유 목록 대신 종목 수)."""

    snapshot_id: int
    broker_as_of: UtcDateTime
    deposit_krw: Krw
    orderable_krw: Krw
    orderable_cash_only_krw: Krw
    d2_estimated_krw: Krw | None
    unsettled_debt_krw: KrwNonNeg
    equity_krw: Krw
    complete: bool
    n_holdings: int

    @classmethod
    def of(cls, snapshot: AccountSnapshot, /) -> Self:
        return _project(cls, snapshot, n_holdings=len(snapshot.holdings))


class SymbolBlockOut(ApiModel):
    """종목 차단. `active`는 응답을 만든 시각의 값이다."""

    id: int
    symbol: Symbol
    reason: SymbolBlockReason
    scope: BlockScope
    ref_order_id: int | None
    note: ShortText | None
    created_at: UtcDateTime
    expires_at: UtcDateTime | None
    cleared_at: UtcDateTime | None
    cleared_by: str | None
    name: str | None
    active: bool

    @classmethod
    def of(cls, block: SymbolBlock, /, *, name: str | None, now: datetime) -> Self:
        return _project(cls, block, name=name, active=block.active(now))


class BlockList(ApiModel):
    items: tuple[SymbolBlockOut, ...]
    next_cursor: str | None


class PositionPlanOut(ApiModel):
    """포지션의 보호 계획(손절·익절·시간 손절)."""

    position_id: NonEmptyStr
    symbol: Symbol
    state: PlanState
    plan_version: int
    origin: PlanOrigin
    stop_price: Price
    stop_kind: StopKind
    tp_price: Price | None
    high_water: Price | None
    time_stop_date: date | None
    entry_cost_pct: Ratio | None
    thesis_ko: KoText | None
    invalidation_ko: KoText | None
    opened_at: UtcDateTime
    updated_at: UtcDateTime

    @classmethod
    def of(cls, plan: PositionPlan, /) -> Self:
        return _project(cls, plan)


class PlanEventOut(ApiModel):
    """보호 계획 변경 이력 한 건."""

    source_key: NonEmptyStr
    position_id: NonEmptyStr
    symbol: Symbol
    plan_version: int
    kind: PlanEventKind
    stop_price_before: Price | None
    stop_price_after: Price | None
    stop_kind: StopKind | None
    tp_price_after: Price | None
    note_ko: ShortText | None
    at: UtcDateTime

    @classmethod
    def of(cls, event: PositionPlanEvent, /) -> Self:
        return _project(cls, event)


class PositionOut(ApiModel):
    """원장의 포지션과 표시용 평가값.

    시세에서 나온 값은 매도 비용을 빼기 전의 표시값이고, 시세가 없으면 모두 `null`이다.
    """

    symbol: Symbol
    position_id: NonEmptyStr
    qty: Qty
    cost_basis_krw: KrwNonNeg
    avg_cost: Ratio
    buy_fee_pool_krw: KrwNonNeg
    realized_pnl_today_krw: Krw
    realized_trade_date: date | None
    origin: PositionOrigin
    broker_qty: Qty | None
    broker_sellable_qty: Qty | None
    broker_seen_at: UtcDateTime | None
    opened_at: UtcDateTime | None
    updated_at: UtcDateTime
    name: str | None
    last_price: Price | None
    last_price_at: UtcDateTime | None
    quote_stale: bool | None
    eval_krw: Krw | None
    unrealized_pnl_krw: Krw | None
    unrealized_pnl_pct: Ratio | None
    plan: PositionPlanOut | None
    blocks: tuple[SymbolBlockOut, ...]
    live_order_id: int | None

    @classmethod
    def of(
        cls,
        position: Position,
        /,
        *,
        name: str | None,
        last_price: int | None,
        last_price_at: datetime | None,
        quote_stale: bool | None,
        eval_krw: int | None,
        unrealized_pnl_krw: int | None,
        unrealized_pnl_pct: Ratio | None,
        plan: PositionPlan | None,
        blocks: Iterable[SymbolBlockOut],
        live_order_id: int | None,
    ) -> Self:
        return _project(
            cls,
            position,
            name=name,
            last_price=last_price,
            last_price_at=last_price_at,
            quote_stale=quote_stale,
            eval_krw=eval_krw,
            unrealized_pnl_krw=unrealized_pnl_krw,
            unrealized_pnl_pct=unrealized_pnl_pct,
            plan=_maybe(PositionPlanOut.of, plan),
            blocks=tuple(blocks),
            live_order_id=live_order_id,
        )


class PositionList(ApiModel):
    items: tuple[PositionOut, ...]
    next_cursor: str | None


class ReconcileRunOut(ApiModel):
    """대사 실행 한 번. 진행 중이면 `outcome`이 `null`이다."""

    id: int
    scope: ReconcileScope
    trigger: ReconcileTrigger
    outcome: ReconcileOutcome | None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None
    calls: int
    diffs: int
    error: ShortText | None

    @classmethod
    def of(cls, run: ReconcileRun, /) -> Self:
        return _project(cls, run)


class ReconcileRunPage(ApiModel):
    items: tuple[ReconcileRunOut, ...]
    next_cursor: str | None


class ReconcileDiffOut(ApiModel):
    """원장과 브로커의 차이 한 건."""

    id: int
    reconcile_id: int
    code: DiffCode
    severity: DiffSeverity
    symbol: Symbol | None
    order_id: int | None
    ledger_json: JsonObject | None
    broker_json: JsonObject | None
    action: DiffAction | None
    confirmed: int
    created_at: UtcDateTime
    resolved_at: UtcDateTime | None
    resolved_by: str | None
    name: str | None

    @classmethod
    def of(cls, diff: ReconcileDiff, /, *, name: str | None) -> Self:
        return _project(cls, diff, name=name)


class ReconcileDiffPage(ApiModel):
    items: tuple[ReconcileDiffOut, ...]
    next_cursor: str | None


# --------------------------------------------------------------------------- 시장 (3.5절)


class InstrumentOut(ApiModel):
    """종목 기준 정보(하루 단위)."""

    symbol: Symbol
    name: str
    market: Market
    instrument_class: InstrumentClass
    tradable: bool
    flags: tuple[InstrumentFlag, ...]
    prev_close: Price | None
    upper_limit: Price | None
    lower_limit: Price | None
    as_of: date

    @classmethod
    def of(cls, instrument: Instrument, /) -> Self:
        return _project(cls, instrument)


class MarketDayOut(ApiModel):
    """캘린더의 하루. 시각은 KST `HH:MM`이고 휴장일이면 `null`이다."""

    date: date
    is_open: bool
    kind: DayKind
    open_time: HhMm | None
    close_time: HhMm | None
    note: ShortText | None

    @classmethod
    def of(cls, day: MarketDay, /) -> Self:
        return _project(cls, day)


class CalendarYearOut(ApiModel):
    """캘린더가 그 연도를 어디까지 믿을 수 있는가."""

    year: int
    status: CalendarYearStatus
    source: ShortText
    verified_on: date | None

    @classmethod
    def of(cls, year: CalendarYear, /) -> Self:
        return _project(cls, year)


class SessionInstantsOut(ApiModel):
    """거래일 하루의 모든 기준 시각."""

    trade_date: date
    open: UtcDateTime
    cont_end: UtcDateTime
    close: UtcDateTime
    entry_window_start: UtcDateTime
    cycle_slots: tuple[UtcDateTime, ...]
    entry_cutoff: UtcDateTime
    pre_close_at: UtcDateTime
    last_order_at: UtcDateTime
    close_job_at: UtcDateTime
    eod_report_at: UtcDateTime

    @classmethod
    def of(cls, session: SessionInstants, /) -> Self:
        return _project(cls, session)


class MarketSessionOut(ApiModel):
    """지금의 장 상태. 기준 시각은 trader의 업무 시계다. 캘린더가 없는 값은 `null`이다."""

    now: UtcDateTime
    clock_kind: ClockKind
    clock_speed: Ratio | None
    trade_date: date
    phase: SessionPhase | None
    day: MarketDayOut | None
    session: SessionInstantsOut | None
    next_open_day: date | None
    prev_open_day: date | None
    coverage_days_left: int | None
    open_confirmed: JsonPlain


class CalendarOut(ApiModel):
    """한 해의 거래일 캘린더."""

    year: int
    status: CalendarYearOut | None
    years: tuple[CalendarYearOut, ...]
    items: tuple[MarketDayOut, ...]


class QuoteOut(ApiModel):
    """최신 시세. `bid1`·`ask1`은 계약 1.x에서 언제나 `null`이다."""

    symbol: Symbol
    name: str | None
    last: Price
    prev_close: Price | None
    change_pct: Ratio | None
    bid1: Price | None
    ask1: Price | None
    volume: Qty | None
    turnover_krw: KrwNonNeg | None
    at: UtcDateTime
    received_at: UtcDateTime
    source: QuoteSource
    stale: bool

    @classmethod
    def of(cls, quote: Quote, /, *, name: str | None, stale: bool) -> Self:
        return _project(cls, quote, name=name, last=quote.price, bid1=None, ask1=None, stale=stale)


class QuoteList(ApiModel):
    items: tuple[QuoteOut, ...]
    next_cursor: str | None


class WatchlistRowOut(ApiModel):
    """유니버스 한 행과 그 시세."""

    trade_date: date
    symbol: Symbol
    rank: int
    role: WatchRole
    adv_krw: Krw | None
    note: ShortText | None
    name: str | None
    quote: QuoteOut | None

    @classmethod
    def of(cls, entry: WatchlistEntry, /, *, name: str | None, quote: QuoteOut | None) -> Self:
        return _project(cls, entry, name=name, quote=quote)


class WatchlistOut(ApiModel):
    """오늘의 유니버스. 비어 있으면 `trade_date`가 `null`이다."""

    trade_date: date | None
    items: tuple[WatchlistRowOut, ...]


class InstrumentDetailOut(ApiModel):
    """종목 화면의 머리 부분."""

    instrument: InstrumentOut
    quote: QuoteOut | None
    blocks: tuple[SymbolBlockOut, ...]
    in_watchlist: bool
    position_qty: Qty


class CandleOut(ApiModel):
    """봉 하나. `t`는 봉 시작 시각의 unix 초, `complete`가 거짓이면 아직 진행 중이다."""

    t: int
    start_at: UtcDateTime
    open: Price
    high: Price
    low: Price
    close: Price
    volume: Qty
    turnover_krw: KrwNonNeg | None
    complete: bool

    @classmethod
    def of(cls, bar: Bar, /) -> Self:
        return _project(cls, bar, t=_unix_s(bar.start_at))


class CandleList(ApiModel):
    """한 종목의 봉. 오래된 것부터다."""

    symbol: Symbol
    interval: BarInterval
    items: tuple[CandleOut, ...]
    next_cursor: str | None


class MarkerOut(ApiModel):
    """차트 위의 체결 또는 판단. 종류에 맞지 않는 필드는 `null`이다."""

    t: int
    at: UtcDateTime
    kind: MarkerKind
    ref_id: str
    side: Side | None
    qty: Qty | None
    price: Price | None
    action: DecisionAction | None
    result: ItemResult | None
    order_id: int | None
    run_id: str | None
    text_ko: str | None


class MarkerList(ApiModel):
    """한 종목의 표식. 오래된 것부터다."""

    symbol: Symbol
    items: tuple[MarkerOut, ...]
    next_cursor: str | None


# --------------------------------------------------------------------------- 의도·주문·체결 (3.3절)


class PricePolicyOut(ApiModel):
    """주문 가격 정책."""

    style: PriceStyle
    limit_price: Price
    ttl_s: int
    reprice_after_s: int | None
    max_reprices: int
    final_market: bool

    @classmethod
    def of(cls, policy: PricePolicy, /) -> Self:
        return _project(cls, policy)


class RuleResultOut(ApiModel):
    """리스크 규칙 하나의 평가 결과."""

    rule_id: NonEmptyStr
    outcome: RuleOutcome
    observed: ShortText | None
    limit: ShortText | None
    note_ko: ShortText | None

    @classmethod
    def of(cls, result: RuleResult, /) -> Self:
        return _project(cls, result)


class RiskVerdictOut(ApiModel):
    """리스크 판정 한 번(게이트 또는 전송 직전)."""

    intent_id: NonEmptyStr
    stage: RiskStage
    decision: RiskDecision
    reason_code: str | None
    rules: tuple[RuleResultOut, ...]
    qty: Qty
    price_policy: PricePolicyOut | None
    size_binding: SizeConstraint | None
    requires_approval: bool
    stop_loss_pct: Ratio | None
    take_profit_pct: Ratio | None
    cost_pct: Ratio | None
    est_cost_krw: KrwNonNeg | None
    halt_reason: StateReason | None
    evaluated_at: UtcDateTime

    @classmethod
    def of(cls, verdict: RiskVerdict, /) -> Self:
        return _project(
            cls,
            verdict,
            rules=tuple(RuleResultOut.of(rule) for rule in verdict.rules),
            price_policy=_maybe(PricePolicyOut.of, verdict.price_policy),
        )


class IntentOut(ApiModel):
    """주문 의도와 그 주문 사슬의 집계."""

    intent_id: NonEmptyStr
    source: IntentSource
    purpose: IntentPurpose
    symbol: Symbol
    side: Side
    trade_date: date
    state: IntentState
    result: IntentResult | None
    state_reason: str | None
    requested_qty: QtyPos | None
    qty: Qty
    size_bucket: SizeBucket | None
    conviction: Conviction | None
    stop_loss_pct: Ratio | None
    take_profit_pct: Ratio | None
    expected_move_pct: Ratio | None
    max_hold_days: int | None
    price_style: PriceStyle
    price_policy: PricePolicyOut | None
    ref_price: Price | None
    reserved_cash_krw: KrwNonNeg
    reserved_qty: Qty
    requires_approval: bool
    valid_until: UtcDateTime
    run_id: str | None
    decision_item_id: str | None
    position_id: str | None
    rationale_ko: KoText
    created_at: UtcDateTime
    updated_at: UtcDateTime
    name: str | None
    n_orders: int
    filled_qty: Qty
    filled_amount_krw: KrwNonNeg
    last_order_id: int | None
    last_order_state: OrderState | None
    needs_operator: bool

    @classmethod
    def of(
        cls,
        intent: OrderIntent,
        /,
        *,
        name: str | None,
        n_orders: int,
        filled_qty: int,
        filled_amount_krw: int,
        last_order_id: int | None,
        last_order_state: OrderState | None,
        needs_operator: bool,
    ) -> Self:
        """주문이 없는 의도면 0·None·False를 적어 넘긴다.

        기본값을 두면 집계를 빠뜨린 경로가 "주문 0건, 개입 필요 없음"이라고 답하게 된다.
        """
        return _project(
            cls,
            intent,
            price_policy=_maybe(PricePolicyOut.of, intent.price_policy),
            name=name,
            n_orders=n_orders,
            filled_qty=filled_qty,
            filled_amount_krw=filled_amount_krw,
            last_order_id=last_order_id,
            last_order_state=last_order_state,
            needs_operator=needs_operator,
        )


class IntentPage(ApiModel):
    items: tuple[IntentOut, ...]
    next_cursor: str | None


class OrderOut(ApiModel):
    """원장의 주문. `cancelable`은 취소, `resolvable`은 수동 해소 버튼을 켤 수 있는 상태다."""

    id: int
    client_key: NonEmptyStr
    intent_id: NonEmptyStr
    seq: int
    replaces_order_id: int | None
    trade_date: date
    symbol: Symbol
    side: Side
    order_type: OrderType
    qty: QtyPos
    limit_price: Price | None
    purpose: IntentPurpose
    state: OrderState
    state_reason: str | None
    reject_code: str | None
    attribution: OrderAttribution | None
    needs_operator: bool
    broker_order_no: str | None
    hint_order_no: str | None
    filled_qty: Qty
    filled_amount_krw: KrwNonNeg
    canceled_qty: Qty
    fee_krw: KrwNonNeg
    tax_krw: KrwNonNeg
    fee_tax_source: FeeTaxSource
    not_sent_resends: int
    reauth_resend_used: bool
    reprice_count: int
    created_at: UtcDateTime
    sent_at: UtcDateTime | None
    acked_at: UtcDateTime | None
    closed_at: UtcDateTime | None
    updated_at: UtcDateTime
    name: str | None
    remaining_qty: Qty
    avg_fill_price: Ratio | None
    cancelable: bool
    resolvable: bool

    @classmethod
    def of(cls, order: Order, /, *, name: str | None) -> Self:
        filled = order.filled_qty
        return _project(
            cls,
            order,
            name=name,
            remaining_qty=max(0, order.qty - filled - order.canceled_qty),
            avg_fill_price=avg_price(order.filled_amount_krw, filled) if filled > 0 else None,
            cancelable=order.state in CANCELABLE_ORDER_STATES,
            resolvable=order.state is OrderState.UNKNOWN,
        )


class OrderPage(ApiModel):
    items: tuple[OrderOut, ...]
    next_cursor: str | None


class OrderActionOut(ApiModel):
    """취소 시도 한 번."""

    id: int
    order_id: int
    action: OrderActionKind
    attempt: int
    reason: CancelReason
    state: OrderActionState
    broker_order_no: str | None
    result_code: str | None
    created_at: UtcDateTime
    sent_at: UtcDateTime | None
    closed_at: UtcDateTime | None

    @classmethod
    def of(cls, action: OrderAction, /) -> Self:
        return _project(cls, action)


class FillOut(ApiModel):
    """체결 한 건과 그 주문의 식별 정보."""

    id: int
    order_id: int
    kind: FillKind
    cum_qty_after: Qty
    qty: Qty
    price: Price | None
    amount_krw: Krw
    broker_exec_no: str | None
    source: FillSource
    price_estimated: bool
    fee_krw: Krw
    tax_krw: Krw
    fee_tax_source: FeeTaxSource
    realized_pnl_krw: Krw | None
    executed_at: UtcDateTime
    recorded_at: UtcDateTime
    symbol: Symbol
    side: Side
    intent_id: NonEmptyStr
    purpose: IntentPurpose
    name: str | None

    @classmethod
    def of(
        cls,
        fill: Fill,
        /,
        *,
        symbol: Symbol,
        side: Side,
        intent_id: NonEmptyStr,
        purpose: IntentPurpose,
        name: str | None,
    ) -> Self:
        return _project(
            cls,
            fill,
            symbol=symbol,
            side=side,
            intent_id=intent_id,
            purpose=purpose,
            name=name,
        )


class FillPage(ApiModel):
    items: tuple[FillOut, ...]
    next_cursor: str | None


class BrokerCallOut(ApiModel):
    """브로커 호출 기록. 본문 두 필드는 비밀을 지운 것이고 요청했을 때만 채운다."""

    id: int
    at: UtcDateTime
    api_id: NonEmptyStr
    lane: CallLane
    order_id: int | None
    action_id: int | None
    attempt: int
    delivery: Delivery
    http_status: int | None
    broker_code: str | None
    error_kind: ShortText | None
    elapsed_ms: int
    request_json: str | None
    response_text: str | None

    @classmethod
    def of(cls, call: BrokerCallLog, /, *, bodies: bool) -> Self:
        """`bodies`가 거짓이면 저장돼 있어도 본문을 내보내지 않는다(목록을 가볍게 한다)."""
        if bodies:
            return _project(cls, call)
        return _project(cls, call, request_json=None, response_text=None)


class BrokerCallPage(ApiModel):
    items: tuple[BrokerCallOut, ...]
    next_cursor: str | None


class OrderDetailOut(ApiModel):
    """주문 상세. `chain`은 같은 의도의 주문 전부(재호가 사슬), `broker_calls`는 본문을 담는다."""

    order: OrderOut
    chain: tuple[OrderOut, ...]
    actions: tuple[OrderActionOut, ...]
    fills: tuple[FillOut, ...]
    broker_calls: tuple[BrokerCallOut, ...]


class PositionDetailOut(ApiModel):
    """포지션 상세."""

    position: PositionOut
    instrument: InstrumentOut | None
    plan_events: tuple[PlanEventOut, ...]
    live_orders: tuple[OrderOut, ...]
    recent_intents: tuple[IntentOut, ...]


# --------------------------------------------------------------------------- 에이전트 (3.4절)


class OutcomeLabelOut(ApiModel):
    """판단 항목의 사후 수익률."""

    item_id: NonEmptyStr
    horizon: OutcomeHorizon
    ref_price: Price
    price: Price
    ret_pct: Ratio
    net_ret_pct: Ratio
    labelled_at: UtcDateTime

    @classmethod
    def of(cls, label: OutcomeLabel, /) -> Self:
        return _project(cls, label)


class DecisionItemOut(ApiModel):
    """판단 항목 하나와 그 검증 결과, 사후 라벨."""

    item_id: NonEmptyStr
    decision_id: NonEmptyStr
    kind: DecisionItemKind
    slot: NonEmptyStr
    symbol: Symbol
    name: str | None
    action: DecisionAction
    result: ItemResult
    reject_reason: ShortText | None
    conviction: Conviction | None
    size_bucket: SizeBucket | None
    entry_style: EntryStyle | None
    stop_loss_pct: Ratio | None
    take_profit_pct: Ratio | None
    expected_move_pct: Ratio | None
    new_stop_loss_pct: Ratio | None
    max_hold_days: int | None
    text_ko: KoText | None
    invalidation_ko: KoText | None
    evidence: tuple[EvidenceTag, ...]
    ref_price: Price | None
    raw: JsonObject | None
    intent_id: str | None
    outcomes: tuple[OutcomeLabelOut, ...]

    @classmethod
    def of(cls, item: DecisionItem, /, *, outcomes: Iterable[OutcomeLabel]) -> Self:
        return _project(cls, item, outcomes=tuple(OutcomeLabelOut.of(o) for o in outcomes))


class DecisionOut(ApiModel):
    """한 실행의 판단. 모델이 실패하면 `HOLD_FALLBACK`이고 이유가 붙는다."""

    decision_id: NonEmptyStr
    run_id: NonEmptyStr
    snapshot_id: NonEmptyStr
    status: DecisionRecordStatus
    fallback_reason: DecisionStatus | None
    model_name: NonEmptyStr
    market_view: MarketView | None
    data_quality: DataQuality | None
    summary_ko: KoText
    no_entry_reason_ko: KoText | None
    valid_until: UtcDateTime
    created_at: UtcDateTime

    @classmethod
    def of(cls, record: DecisionRecord, /) -> Self:
        return _project(cls, record)


class LlmCallBriefOut(ApiModel):
    """모델 호출 한 번(본문 제외)."""

    id: int
    run_id: NonEmptyStr
    provider: NonEmptyStr
    model: NonEmptyStr
    model_served: str | None
    status: DecisionStatus
    stop_reason: str | None
    attempt: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd_micros: int
    latency_ms: int
    started_at: UtcDateTime
    finished_at: UtcDateTime
    http_status: int | None
    request_id: str | None
    error_code: str | None
    error_text: str | None
    prompt_version: NonEmptyStr
    schema_version: NonEmptyStr
    request_hash: Sha256Hex

    @classmethod
    def of(cls, call: ModelCall, /) -> Self:
        return _project(cls, call)


class LlmCallOut(ApiModel):
    """모델 호출 한 번의 전체 기록. 프롬프트 판이 지워졌으면 `prompt_*`가 `null`이다."""

    id: int
    run_id: NonEmptyStr
    provider: NonEmptyStr
    model: NonEmptyStr
    model_served: str | None
    status: DecisionStatus
    stop_reason: str | None
    attempt: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd_micros: int
    latency_ms: int
    started_at: UtcDateTime
    finished_at: UtcDateTime
    http_status: int | None
    request_id: str | None
    error_code: str | None
    error_text: str | None
    prompt_version: NonEmptyStr
    schema_version: NonEmptyStr
    request_hash: Sha256Hex
    user_text: str
    response_text: str | None
    prompt_sha256: Sha256Hex | None
    prompt_text: str | None

    @classmethod
    def of(cls, call: ModelCall, /, *, prompt: PromptVersion | None) -> Self:
        return _project(
            cls,
            call,
            prompt_sha256=prompt.sha256 if prompt is not None else None,
            prompt_text=prompt.text if prompt is not None else None,
        )


class LlmUsageRowOut(ApiModel):
    """하루·모델별 호출 집계."""

    trade_date: date
    provider: NonEmptyStr
    model: NonEmptyStr
    n_calls: int
    n_failed: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd_micros: int

    @classmethod
    def of(cls, usage: LlmUsage, /) -> Self:
        return _project(cls, usage)


class LlmUsageOut(ApiModel):
    """모델 비용. `daily_budget_usd`는 USD 십진 문자열이다(`null`이면 모름)."""

    trade_date: date
    spend_today_usd_micros: int
    daily_budget_usd: str | None
    breaker: JsonPlain
    items: tuple[LlmUsageRowOut, ...]


class RunOut(ApiModel):
    """에이전트 실행 한 번과 판단 요약. 판단 전이면 요약 필드가 `null`이다."""

    run_id: NonEmptyStr
    kind: RunKind
    trade_date: date
    slot: NonEmptyStr
    status: RunStatus
    skip_reason: SkipReason | None
    snapshot_id: str | None
    decision_id: str | None
    outcome: RunOutcome | None
    model_name: str | None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None
    timings: dict[str, int]
    errors: tuple[ShortText, ...]
    decision_status: DecisionRecordStatus | None
    fallback_reason: DecisionStatus | None
    market_view: MarketView | None
    summary_ko: str | None
    n_items: int
    n_entry_items: int
    n_intents: int

    @classmethod
    def of(
        cls,
        run: AgentRun,
        /,
        *,
        decision_status: DecisionRecordStatus | None,
        fallback_reason: DecisionStatus | None,
        market_view: MarketView | None,
        summary_ko: str | None,
        n_items: int,
        n_entry_items: int,
        n_intents: int,
    ) -> Self:
        """판단이 아직 없는 실행이면 None과 0을 적어 넘긴다(`IntentOut.of`와 같은 이유)."""
        return _project(
            cls,
            run,
            decision_status=decision_status,
            fallback_reason=fallback_reason,
            market_view=market_view,
            summary_ko=summary_ko,
            n_items=n_items,
            n_entry_items=n_entry_items,
            n_intents=n_intents,
        )


class RunPage(ApiModel):
    items: tuple[RunOut, ...]
    next_cursor: str | None


class RunDetailOut(ApiModel):
    """실행 상세: 판단 → 항목 → 의도로 이어지는 사슬."""

    run: RunOut
    decision: DecisionOut | None
    items: tuple[DecisionItemOut, ...]
    intents: tuple[IntentOut, ...]
    llm_calls: tuple[LlmCallBriefOut, ...]
    approvals_pending: int


class SnapshotOut(ApiModel):
    """모델에 준 입력 전체. `context`의 모양은 core `CycleContext`가 정하는 표시용 자료다."""

    snapshot_id: NonEmptyStr
    run_id: NonEmptyStr
    token: NonEmptyStr
    as_of: UtcDateTime
    feature_version: NonEmptyStr
    context: JsonObject
    rendered_text: str
    token_estimate: int

    @classmethod
    def of(cls, snapshot: ContextSnapshot, /) -> Self:
        return _project(cls, snapshot, context=snapshot.context.model_dump(mode="json"))


# --------------------------------------------------------------------------- 승인·알림 (3.4절)


class IntentBriefOut(ApiModel):
    """승인 카드에 필요한 만큼의 의도."""

    intent_id: NonEmptyStr
    symbol: Symbol
    name: str | None
    side: Side
    purpose: IntentPurpose
    state: IntentState
    qty: Qty
    requested_qty: QtyPos | None
    ref_price: Price | None
    limit_price: Price | None
    price_style: PriceStyle
    stop_loss_pct: Ratio | None
    take_profit_pct: Ratio | None
    rationale_ko: str
    run_id: str | None


class ApprovalOut(ApiModel):
    """승인 요청. `remaining_s`는 대기 중일 때만 있다. 콜백용 난수는 내보내지 않는다."""

    approval_id: NonEmptyStr
    approval_no: int
    intent_id: NonEmptyStr
    run_id: str | None
    status: ApprovalStatus
    summary_ko: KoText
    est_cost_krw: KrwNonNeg
    requested_at: UtcDateTime
    expires_at: UtcDateTime
    resolved_at: UtcDateTime | None
    resolved_by: str | None
    note: ShortText | None
    remaining_s: int | None
    intent: IntentBriefOut | None

    @classmethod
    def of(
        cls,
        approval: ApprovalRequest,
        /,
        *,
        remaining_s: int | None,
        intent: IntentBriefOut | None,
    ) -> Self:
        return _project(cls, approval, remaining_s=remaining_s, intent=intent)


class ApprovalPage(ApiModel):
    items: tuple[ApprovalOut, ...]
    next_cursor: str | None


class NotificationOut(ApiModel):
    """Telegram으로 보냈거나 보낼 알림. 대화방 id와 버튼은 내보내지 않는다."""

    id: int
    kind: NonEmptyStr
    priority: int
    dedupe_key: NonEmptyStr
    text_html: str
    op: NotificationOp
    edit_of_id: int | None
    status: NotificationStatus
    attempts: int
    next_attempt_at: UtcDateTime | None
    created_at: UtcDateTime
    expires_at: UtcDateTime | None
    sent_at: UtcDateTime | None
    telegram_message_id: int | None
    approval_id: str | None
    event_id: int | None
    last_error: ShortText | None
    drop_reason: ShortText | None

    @classmethod
    def of(cls, notification: Notification, /) -> Self:
        return _project(cls, notification)


class NotificationPage(ApiModel):
    items: tuple[NotificationOut, ...]
    next_cursor: str | None


class ApprovalDetailOut(ApiModel):
    """승인 상세."""

    approval: ApprovalOut
    intent: IntentOut | None
    verdicts: tuple[RiskVerdictOut, ...]
    notifications: tuple[NotificationOut, ...]


class IntentDetailOut(ApiModel):
    """의도 상세: 근거가 된 판단 항목, 리스크 판정, 승인, 주문 사슬."""

    intent: IntentOut
    verdicts: tuple[RiskVerdictOut, ...]
    approval: ApprovalOut | None
    orders: tuple[OrderOut, ...]
    decision_item: DecisionItemOut | None


# --------------------------------------------------------------------------- 개요·제어 (3.3, 3.6절)


class TickTraderOut(ApiModel):
    """trader의 생사. `age_s`는 마지막 heartbeat의 나이다."""

    status: ComponentStatus
    age_s: int | None
    detail: str | None


class TickTradingStateOut(ApiModel):
    """틱에 싣는 거래 상태. 화면은 버전이 바뀌면 제어 상태를 다시 읽는다."""

    state: TradingState
    version: int

    @classmethod
    def of(cls, rec: TradingStateRecord, /) -> Self:
        return _project(cls, rec)


class TradingBriefOut(ApiModel):
    """거래 상태 요약."""

    state: TradingState
    reasons: tuple[StateReason, ...]
    version: int
    changed_at: UtcDateTime

    @classmethod
    def of(cls, rec: TradingStateRecord, /) -> Self:
        return _project(cls, rec)


class DayCountersOut(ApiModel):
    """오늘의 표시용 카운터. 한도 판정에 쓰이는 값은 trader만 계산한다."""

    entries_today: int
    entry_orders_today: int
    live_orders: int
    needs_operator_orders: int
    open_intents: int
    pending_approvals: int
    open_positions: int
    blocking_diffs: int
    active_blocks: int
    fills_today: int
    runs_today: int


class OverviewOut(ApiModel):
    """첫 화면의 요약. 당일 손익 셋은 기준점이 없으면 함께 `null`이다."""

    as_of: UtcDateTime
    trade_date: date
    phase: SessionPhase | None
    trading: TradingBriefOut | None
    trader: TickTraderOut
    equity: EquityPointOut | None
    day_start_equity_krw: Krw | None
    day_pnl_krw: Krw | None
    day_pnl_pct: Ratio | None
    account: AccountBriefOut | None
    counts: DayCountersOut
    last_run: RunOut | None
    last_reconcile: ReconcileRunOut | None
    llm_spend_usd_micros: int


class StateReasonOut(ApiModel):
    """거래를 멈춘 사유 하나와 그 성질. `auto_release`가 `null`이면 수동으로만 풀린다."""

    reason: StateReason
    state: TradingState
    blocks_exits: bool
    blocks_cancel: bool
    auto_release: str | None

    @classmethod
    def of(cls, reason: StateReason, /) -> Self:
        rule = REASON_RULES[reason]
        return cls(
            reason=reason,
            state=rule.state,
            blocks_exits=rule.blocks_exits,
            blocks_cancel=rule.blocks_cancel,
            auto_release=rule.auto_release.value if rule.auto_release is not None else None,
        )


class ControlStateOut(ApiModel):
    """거래 상태와 지금 할 수 있는 일. 새 원장이면 `state`가 `null`, `version`이 0이다."""

    profile: str
    state: TradingState | None
    reasons: tuple[StateReasonOut, ...]
    prev_state: TradingState | None
    version: int
    changed_at: UtcDateTime | None
    changed_by: str | None
    allowed_actions: tuple[ControlAction, ...]
    permits_entries: bool
    permits_exits: bool
    permits_cancel: bool
    trader: TickTraderOut


class RiskLimitOut(ApiModel):
    """한도 한 줄. `used`와 `limit`는 십진 문자열이고 모르면 `null`이다."""

    key: RiskLimitKey
    label_ko: str
    setting: str
    unit: str
    used: str | None
    limit: str | None
    breached: bool | None


class RiskStatusOut(ApiModel):
    """리스크 화면. 표시용이며 한도 판정과 자동 중단은 trader의 리스크 엔진만 한다."""

    as_of: UtcDateTime
    trade_date: date
    equity_krw: Krw | None
    day_start_equity_krw: Krw | None
    peak_equity_krw: Krw | None
    day_pnl_krw: Krw | None
    day_pnl_pct: Ratio | None
    drawdown_pct: Ratio | None
    exposure_krw: Krw | None
    exposure_pct: Ratio | None
    limits: tuple[RiskLimitOut, ...]
    counts: DayCountersOut
    canary: JsonPlain


class RuntimeSettingOut(ApiModel):
    """런타임에 바꿀 수 있는 설정 하나. 화면은 이 명세만으로 편집기를 그린다."""

    key: str
    kind: str
    label_ko: str
    unit: str | None
    looser_is: str
    minimum: str | None
    min_exclusive: bool
    maximum: str | None
    choices: tuple[str, ...]
    nullable: bool
    value: JsonPlain
    source: SettingSource | None
    version: int
    updated_at: UtcDateTime | None
    updated_by: str | None

    @classmethod
    def of(
        cls,
        spec: RuntimeSettingSpec,
        /,
        *,
        value: JsonPlain,
        source: SettingSource | None,
        version: int,
        updated_at: datetime | None,
        updated_by: str | None,
    ) -> Self:
        return _project(
            cls,
            spec,
            kind=spec.kind.value,
            looser_is=spec.looser_is.value,
            minimum=_maybe(decimal_to_text, spec.minimum),
            maximum=_maybe(decimal_to_text, spec.maximum),
            value=value,
            source=source,
            version=version,
            updated_at=updated_at,
            updated_by=updated_by,
        )


class RuntimeSettingsOut(ApiModel):
    """런타임 설정 전부. `config_written_at`은 trader가 유효 설정을 적은 시각이다."""

    config_written_at: UtcDateTime | None
    items: tuple[RuntimeSettingOut, ...]


# --------------------------------------------------------------------------- 활동·리포트 (3.7절)


class EventOut(ApiModel):
    """원장의 이벤트. 조회 목록과 스트림이 같은 모양을 쓴다."""

    id: int
    ts: UtcDateTime
    type: NonEmptyStr
    topic: NonEmptyStr
    severity: Severity
    subject: str | None
    symbol: Symbol | None
    correlation: str | None
    trade_date: date | None
    summary_ko: ShortText
    payload: JsonObject

    @classmethod
    def of(cls, rec: EventRecord, /) -> Self:
        return _project(cls, rec)


class EventPage(ApiModel):
    """이벤트 목록. `last_id`는 앞으로 따라잡을 때 이어 부를 위치다."""

    items: tuple[EventOut, ...]
    next_cursor: str | None
    last_id: int


class AuditOut(ApiModel):
    """감사 기록 한 줄."""

    id: int
    at: UtcDateTime
    actor: NonEmptyStr
    source: CommandSource
    action: NonEmptyStr
    target: ShortText | None
    outcome: AuditOutcome
    ip: ShortText | None
    user_agent: ShortText | None
    command_id: int | None
    detail: JsonObject

    @classmethod
    def of(cls, entry: AuditEntry, /) -> Self:
        return _project(cls, entry)


class AuditPage(ApiModel):
    items: tuple[AuditOut, ...]
    next_cursor: str | None


class ArtifactOut(ApiModel):
    """리포트·내보내기·백업 파일. 백업은 원장 전체라서 내려받을 수 없다."""

    id: int
    kind: ArtifactKind
    rel_path: NonEmptyStr
    sha256: Sha256Hex
    size_bytes: int
    trade_date: date | None
    created_at: UtcDateTime
    created_by: NonEmptyStr
    meta: JsonObject
    deleted_at: UtcDateTime | None
    downloadable: bool

    @classmethod
    def of(cls, artifact: Artifact, /, *, downloadable: bool) -> Self:
        return _project(cls, artifact, downloadable=downloadable)


class ArtifactList(ApiModel):
    items: tuple[ArtifactOut, ...]
    next_cursor: str | None


class BackupList(ApiModel):
    items: tuple[ArtifactOut, ...]
    next_cursor: str | None


class ReportBlockOut(ApiModel):
    """일일 리포트의 한 구역. `data`의 단위는 키 접미사로 드러난다."""

    kind: ReportBlockKind
    title_ko: ShortText
    data: JsonObject

    @classmethod
    def of(cls, block: ReportBlock, /) -> Self:
        return _project(cls, block)


class ReportBriefOut(ApiModel):
    """리포트가 있는 거래일 한 줄."""

    trade_date: date
    summary: DailySummaryOut | None


class ReportList(ApiModel):
    items: tuple[ReportBriefOut, ...]
    next_cursor: str | None


class DailyReportOut(ApiModel):
    """일일 리포트와 그날의 집계, 산출물."""

    trade_date: date
    blocks: tuple[ReportBlockOut, ...]
    generated_at: UtcDateTime
    summary: DailySummaryOut | None
    artifacts: tuple[ArtifactOut, ...]

    @classmethod
    def of(
        cls,
        report: DailyReport,
        /,
        *,
        summary: DailySummaryOut | None,
        artifacts: Iterable[ArtifactOut],
    ) -> Self:
        return _project(
            cls,
            report,
            blocks=tuple(ReportBlockOut.of(block) for block in report.blocks),
            summary=summary,
            artifacts=tuple(artifacts),
        )


# --------------------------------------------------------------------------- 시스템 (3.7절)


class HeartbeatOut(ApiModel):
    """구성요소의 heartbeat. `age_s`와 `stale`은 벽시계 기준이다."""

    component: NonEmptyStr
    process: ProcessKind
    instance_id: NonEmptyStr
    status: ComponentStatus
    seq: int
    started_at: UtcDateTime
    wall_at: UtcDateTime
    clock_now: UtcDateTime
    clock_kind: ClockKind
    clock_speed: Ratio | None
    detail: JsonObject
    age_s: int
    stale: bool

    @classmethod
    def of(cls, heartbeat: Heartbeat, /, *, age_s: int, stale: bool) -> Self:
        return _project(cls, heartbeat, age_s=age_s, stale=stale)


class ClockOut(ApiModel):
    """trader의 업무 시계."""

    now: UtcDateTime
    kind: ClockKind
    speed: Ratio | None


class StreamStatsOut(ApiModel):
    """이벤트 스트림의 현재 상태."""

    stream_epoch: str
    last_event_id: int
    connections: int
    max_connections: int
    published: int
    dropped_lossy: int
    closed_too_slow: int


class SystemStatusOut(ApiModel):
    """시스템 화면의 요약. `as_of`는 벽시계다."""

    as_of: UtcDateTime
    profile: str
    env: KiwoomEnv
    trading_mode: TradingMode
    build_id: str
    trader: TickTraderOut
    clock: ClockOut
    heartbeats: tuple[HeartbeatOut, ...]
    stream: StreamStatsOut
    account_masked: str | None
    broker_limits: JsonPlain
    llm_breaker: JsonPlain
    canary: JsonPlain
    open_confirmed: JsonPlain


class ConfigItemOut(ApiModel):
    """설정 한 줄. 비밀은 이미 가려진 값이다."""

    name: str
    section: str
    section_title_ko: str
    description_ko: str
    type_text: str
    default_text: str
    value: JsonPlain
    source: SettingSource | None
    secret: bool
    runtime: bool

    @classmethod
    def of(cls, info: SettingInfo, /, *, value: JsonPlain, source: SettingSource | None) -> Self:
        return _project(cls, info, value=value, source=source)


class SystemConfigOut(ApiModel):
    """두 프로세스의 유효 설정. trader 쪽은 trader가 원장에 적어 둔 것이다."""

    api: tuple[ConfigItemOut, ...]
    trader: tuple[ConfigItemOut, ...]
    trader_written_at: UtcDateTime | None
    trader_instance_id: str | None


class JobRunOut(ApiModel):
    """일정 작업의 실행 기록."""

    run_key: NonEmptyStr
    job_id: JobId
    trade_date: date
    scheduled_for: UtcDateTime
    trigger: JobTrigger
    status: JobRunStatus
    skip_reason: ShortText | None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None
    duration_ms: int | None
    error_type: ShortText | None
    error_message: ShortText | None
    detail: JsonObject

    @classmethod
    def of(cls, run: JobRun, /) -> Self:
        return _project(cls, run)


class JobRunList(ApiModel):
    items: tuple[JobRunOut, ...]
    next_cursor: str | None


class JobOut(ApiModel):
    """오늘의 작업 한 줄. 계획에 없던 실행(수동·따라잡기)은 `due`가 `null`이다."""

    job_id: JobId
    due: UtcDateTime | None
    run_key: str | None
    manual_allowed: bool
    run: JobRunOut | None


class JobsOut(ApiModel):
    """오늘의 작업 일정. trader가 아직 계획을 적지 않았으면 `plan_published`가 거짓이다."""

    trade_date: date
    plan_published: bool
    items: tuple[JobOut, ...]


class WireSwitchOut(ApiModel):
    """브로커 와이어 가정 하나의 현재 값과 적합성 검사가 권하는 값."""

    name: str
    description_ko: str
    type_text: str
    value: JsonPlain
    source: SettingSource | None
    suggested_value: str | None


class ConformanceRunOut(ApiModel):
    """적합성 검사 실행 한 번."""

    id: int
    env: KiwoomEnv
    started_at: UtcDateTime
    finished_at: UtcDateTime
    passed: int
    failed: int
    skipped: int
    artifact_id: int | None

    @classmethod
    def of(cls, run: ConformanceRun, /) -> Self:
        return _project(cls, run)


class ConformanceFindingOut(ApiModel):
    """적합성 검사 항목 하나. `passed`가 `null`이면 건너뛴 것이다."""

    probe_id: NonEmptyStr
    passed: bool | None
    detail: ShortText | None
    suggested_switch: ShortText | None
    suggested_value: ShortText | None

    @classmethod
    def of(cls, finding: ConformanceFinding, /) -> Self:
        return _project(cls, finding)


class ConformanceOut(ApiModel):
    """이 환경의 최신 적합성 검사."""

    env: KiwoomEnv
    run: ConformanceRunOut | None
    findings: tuple[ConformanceFindingOut, ...]


class WireAssumptionsOut(ApiModel):
    """와이어 가정과 그 근거."""

    env: KiwoomEnv
    switches: tuple[WireSwitchOut, ...]
    conformance: ConformanceOut


class FeeRateOut(ApiModel):
    """위탁 수수료율 한 행. `side`가 `null`이면 매수·매도 공통이다."""

    env: KiwoomEnv
    instrument_class: InstrumentClass
    side: Side | None
    rate: Ratio
    rounding: Rounding
    round_unit: int
    min_fee_krw: KrwNonNeg
    effective_from: date
    effective_to: date | None
    source: RateSource
    confidence: RateConfidence

    @classmethod
    def of(cls, rate: FeeRate, /) -> Self:
        return _project(cls, rate)


class TaxRateOut(ApiModel):
    """매도 거래세율(농어촌특별세 포함) 한 행."""

    env: KiwoomEnv
    market: Market
    instrument_class: InstrumentClass
    rate: Ratio
    round_unit: int
    effective_from: date
    effective_to: date
    source: RateSource
    confidence: RateConfidence

    @classmethod
    def of(cls, rate: TaxRate, /) -> Self:
        return _project(cls, rate)


class FeeScheduleOut(ApiModel):
    """이 환경의 수수료·세율표."""

    env: KiwoomEnv
    fees: tuple[FeeRateOut, ...]
    taxes: tuple[TaxRateOut, ...]


# --------------------------------------------------------------------------- 스트림 프레임 (3.8절)


class HelloFrame(ApiModel):
    """연결의 첫 프레임. `replay_count`만큼의 이벤트가 이어서 온다."""

    stream_epoch: str
    last_event_id: int
    build_id: str
    contract_version: str
    profile: str
    env: KiwoomEnv
    trading_mode: TradingMode
    replay_count: int


class TickFrame(ApiModel):
    """1초마다 오는 생존 신호와 trader의 시계.

    `trader.detail`은 `sim_finished`, `no_heartbeat`, `stale`, `null` 가운데 하나다.
    """

    now: UtcDateTime
    clock_kind: ClockKind
    clock_speed: Ratio | None
    trade_date: date
    phase: SessionPhase | None
    last_event_id: int
    trader: TickTraderOut
    trading_state: TickTradingStateOut | None


class QuoteItem(ApiModel):
    """스트림의 시세 한 종목. `bid1`·`ask1`은 계약 1.x에서 언제나 `null`이다."""

    symbol: Symbol
    last: Price
    change_pct: Ratio | None
    bid1: Price | None
    ask1: Price | None
    volume: Qty | None
    at: UtcDateTime
    stale: bool

    @classmethod
    def of(cls, quote: Quote, /, *, stale: bool) -> Self:
        return _project(cls, quote, last=quote.price, bid1=None, ask1=None, stale=stale)


class QuoteFrame(ApiModel):
    """바뀐 시세 묶음. 손실을 허용한다(밀리면 건너뛴다)."""

    quotes: tuple[QuoteItem, ...]


class ResetFrame(ApiModel):
    """이어받을 수 없다. 화면은 캐시를 버리고 다시 조회한 뒤 `last_event_id`부터 이어 간다."""

    reason: ResetReason
    stream_epoch: str
    last_event_id: int


class ByeFrame(ApiModel):
    """서버가 보내는 마지막 프레임."""

    reason: ByeReason


# OpenAPI에 직접 합칠 프레임 모델(스트림 경로의 응답 스키마에는 나타나지 않는다).
STREAM_FRAME_MODELS: Final = (
    EventOut,
    HelloFrame,
    TickFrame,
    QuoteFrame,
    ResetFrame,
    ByeFrame,
)

# --------------------------------------------------------------------------- 응답 선언 (10.1절)

ERROR_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    status: {"model": ErrorOut} for status in (400, 401, 403, 404, 409, 422, 503)
}
COMMAND_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    202: {"model": CommandOut},
    428: {"model": ErrorOut},
}

# --------------------------------------------------------------------------- 투영 표 (2.2절 5항)


@dataclass(frozen=True, slots=True)
class Projection:
    """`*Out` 하나가 core 모델에서 무엇을 빼고 무엇을 더했는가.

    이름은 같지만 타입이 다른 필드(예: `SnapshotOut.context`)는 `drop`과 `add` 양쪽에 적는다.
    """

    source: type[Value]
    drop: frozenset[str] = frozenset()
    add: frozenset[str] = frozenset()


def _projection(source: type[Value], *, drop: str = "", add: str = "") -> Projection:
    return Projection(source, frozenset(drop.split()), frozenset(add.split()))


# core가 바뀌면 이 표를 읽는 단위 테스트가 어긋난 모델을 짚는다.
PROJECTIONS: Final[Mapping[type[ApiModel], Projection]] = MappingProxyType(
    {
        CommandOut: _projection(
            CommandRecord,
            drop=(
                "id payload priority source actor idempotency_key expires_at claimed_at claimed_by"
            ),
            add="command_id",
        ),
        CommandRowOut: _projection(
            CommandRecord, drop="id idempotency_key claimed_by", add="command_id"
        ),
        HoldingOut: _projection(Holding),
        EquityPointOut: _projection(EquityPoint, add="t"),
        DailySummaryOut: _projection(DailySummary, add="return_pct"),
        AccountBriefOut: _projection(AccountSnapshot, drop="holdings", add="n_holdings"),
        SymbolBlockOut: _projection(SymbolBlock, add="name active"),
        PositionPlanOut: _projection(PositionPlan),
        PlanEventOut: _projection(PositionPlanEvent),
        PositionOut: _projection(
            Position,
            add=(
                "name last_price last_price_at quote_stale eval_krw unrealized_pnl_krw"
                " unrealized_pnl_pct plan blocks live_order_id"
            ),
        ),
        ReconcileRunOut: _projection(ReconcileRun),
        ReconcileDiffOut: _projection(ReconcileDiff, add="name"),
        InstrumentOut: _projection(Instrument),
        MarketDayOut: _projection(MarketDay),
        CalendarYearOut: _projection(CalendarYear),
        SessionInstantsOut: _projection(SessionInstants),
        QuoteOut: _projection(Quote, drop="price", add="name last bid1 ask1 stale"),
        WatchlistRowOut: _projection(WatchlistEntry, add="name quote"),
        CandleOut: _projection(Bar, drop="symbol interval", add="t"),
        PricePolicyOut: _projection(PricePolicy),
        RuleResultOut: _projection(RuleResult),
        RiskVerdictOut: _projection(RiskVerdict),
        IntentOut: _projection(
            OrderIntent,
            add=(
                "name n_orders filled_qty filled_amount_krw last_order_id last_order_state"
                " needs_operator"
            ),
        ),
        OrderOut: _projection(Order, add="name remaining_qty avg_fill_price cancelable resolvable"),
        OrderActionOut: _projection(OrderAction),
        FillOut: _projection(Fill, add="symbol side intent_id purpose name"),
        BrokerCallOut: _projection(BrokerCallLog),
        OutcomeLabelOut: _projection(OutcomeLabel),
        DecisionItemOut: _projection(DecisionItem, add="outcomes"),
        DecisionOut: _projection(DecisionRecord),
        LlmCallBriefOut: _projection(ModelCall, drop="user_text response_text"),
        LlmCallOut: _projection(ModelCall, add="prompt_sha256 prompt_text"),
        LlmUsageRowOut: _projection(LlmUsage),
        RunOut: _projection(
            AgentRun,
            add=(
                "decision_status fallback_reason market_view summary_ko n_items n_entry_items"
                " n_intents"
            ),
        ),
        SnapshotOut: _projection(ContextSnapshot, drop="context", add="context"),
        ApprovalOut: _projection(ApprovalRequest, drop="nonce", add="remaining_s intent"),
        NotificationOut: _projection(Notification, drop="chat_id reply_markup"),
        TickTradingStateOut: _projection(
            TradingStateRecord, drop="reasons prev_state changed_at changed_by"
        ),
        TradingBriefOut: _projection(TradingStateRecord, drop="prev_state changed_by"),
        EventOut: _projection(EventRecord, drop="v"),
        AuditOut: _projection(AuditEntry),
        ArtifactOut: _projection(Artifact, add="downloadable"),
        ReportBlockOut: _projection(ReportBlock),
        DailyReportOut: _projection(DailyReport, add="summary artifacts"),
        HeartbeatOut: _projection(Heartbeat, add="age_s stale"),
        JobRunOut: _projection(JobRun),
        ConformanceRunOut: _projection(ConformanceRun),
        ConformanceFindingOut: _projection(ConformanceFinding),
        FeeRateOut: _projection(FeeRate),
        TaxRateOut: _projection(TaxRate),
        QuoteItem: _projection(
            Quote,
            drop="price prev_close turnover_krw received_at source",
            add="last bid1 ask1 stale",
        ),
    }
)

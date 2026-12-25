"""모든 열거형. 값은 SQLite에 저장되고 브라우저로 나가므로 한 번 정하면 바꾸지 않는다.

규칙: 도메인 상태 기계는 대문자, 제어 평면·설정·표시용 상태는 소문자(6.1절).
값을 바꾸거나 지우면 원장 CHECK 제약·프런트엔드 타입·저장된 행이 함께 깨진다.
새 멤버는 계약 버전을 올리고 추가한다. `tests/unit/core/test_enums.py`가 전체 스냅샷을 고정한다.
"""

from enum import StrEnum

# --------------------------------------------------------------------------- 모드·설정


class KiwoomEnv(StrEnum):
    """어느 서버와 말하는가. `sim`은 내장 시뮬레이터, `mock`은 모의투자, `prod`는 실전."""

    SIM = "sim"
    MOCK = "mock"
    PROD = "prod"


class TradingMode(StrEnum):
    """`paper`는 주문을 보내지 않고 의도를 SHADOWED로 끝낸다."""

    LIVE = "live"
    PAPER = "paper"


class LlmMode(StrEnum):
    LLM = "llm"
    RULES = "rules"
    OFF = "off"


class LlmProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI_COMPAT = "openai_compat"
    KIT = "kit"


class ApprovalMode(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"
    MANUAL_ABOVE = "manual_above"


class BrokerImpl(StrEnum):
    KIWOOM = "kiwoom"
    KIT = "kit"


class CanaryMode(StrEnum):
    AUTO = "auto"
    ON = "on"
    OFF = "off"


class ViExitPolicy(StrEnum):
    DEFER = "defer"
    LIMIT = "limit"


class ClockKind(StrEnum):
    SYSTEM = "system"
    SCALED = "scaled"
    VIRTUAL = "virtual"


class InitialState(StrEnum):
    """새 원장의 첫 거래 상태(I-6). `auto`는 sim이면 RUNNING, 그 밖은 PAUSED."""

    AUTO = "auto"
    PAUSED = "PAUSED"
    RUNNING = "RUNNING"


class LogFormat(StrEnum):
    JSON = "json"
    CONSOLE = "console"


class LlmEffort(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class LlmCacheTtl(StrEnum):
    ONE_HOUR = "1h"
    FIVE_MIN = "5m"
    OFF = "off"


class LlmFallbacks(StrEnum):
    DEFAULT = "default"
    OFF = "off"


class LlmJsonMode(StrEnum):
    JSON_SCHEMA = "json_schema"
    JSON_OBJECT = "json_object"
    NONE = "none"


class CookieSecure(StrEnum):
    AUTO = "auto"
    TRUE = "true"
    FALSE = "false"


class ProcessKind(StrEnum):
    TRADER = "trader"
    API = "api"


# --------------------------------------------------------------------------- 시장


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(StrEnum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"


class Market(StrEnum):
    KOSPI = "KOSPI"
    KOSDAQ = "KOSDAQ"


class InstrumentClass(StrEnum):
    STOCK = "STOCK"
    ETF = "ETF"
    ETN = "ETN"


class InstrumentFlag(StrEnum):
    """종목 경고 표시의 정규화된 집합. 브로커 표기는 어댑터가 이 값으로 옮긴다."""

    ADMINISTRATIVE = "administrative"  # 관리종목
    INVESTMENT_CAUTION = "investment_caution"  # 투자주의
    INVESTMENT_WARNING = "investment_warning"  # 투자경고
    INVESTMENT_RISK = "investment_risk"  # 투자위험
    OVERHEATED = "overheated"  # 단기과열
    TRADING_HALT = "trading_halt"  # 거래정지
    LIQUIDATION = "liquidation"  # 정리매매
    UNFAITHFUL_DISCLOSURE = "unfaithful_disclosure"  # 불성실공시
    NEW_LISTING = "new_listing"  # 신규상장(가격제한 특례)
    PREFERRED = "preferred"  # 우선주
    SPAC = "spac"
    CREDIT_RESTRICTED = "credit_restricted"  # 증거금 100% 등 신용 제한
    OTHER = "other"  # 분류하지 못한 표시(보수적으로 진입 금지 사유)


class SessionPhase(StrEnum):
    CLOSED_DAY = "CLOSED_DAY"
    PRE_OPEN = "PRE_OPEN"
    OPENING_AUCTION = "OPENING_AUCTION"
    CONTINUOUS = "CONTINUOUS"
    CLOSING_AUCTION = "CLOSING_AUCTION"
    POST_CLOSE = "POST_CLOSE"


class DayKind(StrEnum):
    NORMAL = "normal"
    LATE_OPEN = "late_open"
    EARLY_CLOSE = "early_close"
    SPECIAL = "special"
    WEEKEND = "weekend"
    HOLIDAY = "holiday"
    YEAR_END_CLOSED = "year_end_closed"
    MANUAL_CLOSED = "manual_closed"


class CalendarYearStatus(StrEnum):
    FINAL = "final"
    PROJECTED = "projected"


class BarInterval(StrEnum):
    MIN_1 = "1m"
    DAY_1 = "1d"


class QuoteSource(StrEnum):
    WS = "ws"
    REST = "rest"


class ViState(StrEnum):
    """변동성 완화장치 신호의 뜻. 해제 표기를 못 읽으면 UNKNOWN(보류를 유지한다)."""

    TRIGGERED = "TRIGGERED"
    RELEASED = "RELEASED"
    UNKNOWN = "UNKNOWN"


class OpenEvidenceKind(StrEnum):
    """오늘 개장했다고 본 근거."""

    FIRST_TICK = "first_tick"  # 감시 종목의 첫 체결 틱
    SESSION_SIGNAL = "session_signal"  # 실시간 장운영 신호


class WatchRole(StrEnum):
    """유니버스 행의 역할."""

    TRADE = "trade"  # 진입 후보군
    REGIME = "regime"  # 국면 대용 종목(매매하지 않는다)
    HOLDING = "holding"  # 후보군 밖이지만 보유 중이라 감시한다


class Rounding(StrEnum):
    FLOOR = "floor"
    ROUND = "round"
    CEIL = "ceil"


class RateSource(StrEnum):
    SEED = "seed"
    OPERATOR = "operator"
    CALIBRATED = "calibrated"


class RateConfidence(StrEnum):
    VERIFIED = "verified"
    RECALL = "recall"
    MEASURED = "measured"
    EXPIRED = "expired"  # 유효 기간이 지난 행을 보수적으로 쓰는 중


class WsState(StrEnum):
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    LOGGING_IN = "LOGGING_IN"
    REGISTERING = "REGISTERING"
    LIVE = "LIVE"
    BACKOFF = "BACKOFF"
    SUSPENDED = "SUSPENDED"
    CLOSED = "CLOSED"


class WsTrigger(StrEnum):
    """실시간 연결 상태 기계의 입력(8.4절)."""

    START = "start"
    CONNECTED = "connected"
    LOGGED_IN = "logged_in"
    REGISTERED = "registered"
    REFRESH = "refresh"  # 연결 유지 프레임 에코, 감시 계획 변경: LIVE에 머문다
    FAIL = "fail"
    RETRY = "retry"
    SUSPEND = "suspend"
    STOP = "stop"


# --------------------------------------------------------------------------- 거래 상태


class TradingState(StrEnum):
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    HALTED = "HALTED"
    KILLED = "KILLED"


class StateReason(StrEnum):
    OPERATOR = "operator"
    STARTUP = "startup"
    FRESH_LEDGER = "fresh_ledger"
    MARKET_NOT_OPEN = "market_not_open"
    DAILY_LOSS = "daily_loss"
    CONSECUTIVE_LOSSES = "consecutive_losses"
    DRAWDOWN = "drawdown"
    RECONCILE_MISMATCH = "reconcile_mismatch"
    EXECUTION_FAULT = "execution_fault"
    ORDER_PATH_FAULT = "order_path_fault"
    BROKER_AUTH = "broker_auth"
    LEDGER_FAULT = "ledger_fault"
    CRASH_LOOP = "crash_loop"
    CALENDAR_MISSING = "calendar_missing"
    OPERATOR_KILL = "operator_kill"
    ACCOUNT_MISMATCH = "account_mismatch"


class TradingTrigger(StrEnum):
    """거래 상태 기계의 입력(8.3절). `TradingStatePort.apply`의 `trigger`."""

    PAUSE = "pause"
    RESUME = "resume"
    RESET = "reset"
    KILL = "kill"
    HALT = "halt"
    MARKET_NOT_OPEN = "market_not_open"
    OPEN_CONFIRMED = "open_confirmed"
    AUTO_RELEASE = "auto_release"


class CycleMode(StrEnum):
    """거래 상태가 에이전트 사이클에 주는 효과(3.4절 허용 행렬의 마지막 열)."""

    FULL = "full"
    MANAGE_ONLY = "manage_only"  # 보유가 있을 때만, entries_allowed=false
    SKIP = "skip"


# --------------------------------------------------------------------------- 의도·주문


class IntentSource(StrEnum):
    AGENT = "AGENT"
    STOP = "STOP"
    MANUAL = "MANUAL"
    EOD = "EOD"
    RECOVERY = "RECOVERY"


class IntentPurpose(StrEnum):
    ENTRY = "ENTRY"
    EXIT_DISCRETIONARY = "EXIT_DISCRETIONARY"
    EXIT_PROTECTIVE = "EXIT_PROTECTIVE"
    EXIT_MANUAL = "EXIT_MANUAL"
    EXIT_EOD = "EXIT_EOD"


class IntentState(StrEnum):
    RISK_REJECTED = "RISK_REJECTED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    DENIED = "DENIED"
    EXPIRED = "EXPIRED"
    CANCELED = "CANCELED"
    SHADOWED = "SHADOWED"
    SUBMITTING = "SUBMITTING"
    DONE = "DONE"


class IntentResult(StrEnum):
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    UNFILLED = "UNFILLED"
    BROKER_REJECTED = "BROKER_REJECTED"
    NOT_SENT = "NOT_SENT"


class IntentTrigger(StrEnum):
    """의도 상태 기계의 입력(8.1절)."""

    PROPOSE_REJECTED = "propose_rejected"
    PROPOSE_SHADOWED = "propose_shadowed"
    PROPOSE_NEEDS_APPROVAL = "propose_needs_approval"
    PROPOSE_APPROVED = "propose_approved"
    APPROVE = "approve"
    DENY = "deny"
    EXPIRE = "expire"
    CANCEL = "cancel"
    CLAIM = "claim"
    PRESUBMIT_REJECT = "presubmit_reject"
    COMPLETE = "complete"


class IntentReason(StrEnum):
    """`OrderIntent.state_reason`의 표준 어휘. 리스크 거절은 규칙 id(B07 등)를 그대로 쓴다."""

    APPROVAL_DENIED = "approval_denied"
    APPROVAL_EXPIRED = "approval_expired"
    VALID_UNTIL_PASSED = "valid_until_passed"
    RUN_ABANDONED = "run_abandoned"
    TRADING_KILLED = "trading_killed"
    TRADING_PAUSED = "trading_paused"
    TRADING_HALTED = "trading_halted"
    OPERATOR_CANCEL = "operator_cancel"
    SHUTDOWN_DRAIN = "shutdown_drain"
    SESSION_CLOSED = "session_closed"
    PAPER_MODE = "paper_mode"
    CHAIN_FINISHED = "chain_finished"


class OrderState(StrEnum):
    PENDING_SUBMIT = "PENDING_SUBMIT"
    SUBMITTING = "SUBMITTING"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCEL_PENDING = "CANCEL_PENDING"
    UNKNOWN = "UNKNOWN"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    NOT_SENT = "NOT_SENT"


class OrderTrigger(StrEnum):
    """주문 상태 기계의 입력(8.2절). 대상 상태가 하나로 정해지도록 잘게 나눴다."""

    CREATE = "create"
    SEND = "send"
    ABORT_BEFORE_SEND = "abort_before_send"
    ACK = "ack"
    REJECT = "reject"
    REQUEUE = "requeue"
    GIVE_UP = "give_up"
    LOSE_TRACK = "lose_track"
    PARTIAL_FILL = "partial_fill"
    FILL = "fill"
    REQUEST_CANCEL = "request_cancel"
    CANCEL_CONFIRMED = "cancel_confirmed"
    CANCEL_FAILED_OPEN = "cancel_failed_open"
    CANCEL_FAILED_PARTIAL = "cancel_failed_partial"
    BROKER_CANCELED = "broker_canceled"
    EXPIRE = "expire"
    ADOPT_SUBMITTED = "adopt_submitted"
    ADOPT_PARTIAL = "adopt_partial"
    ADOPT_FILLED = "adopt_filled"
    ADOPT_CANCELED = "adopt_canceled"
    DECLARE_ABSENT = "declare_absent"
    LATE_ADOPT_SUBMITTED = "late_adopt_submitted"
    LATE_ADOPT_PARTIAL = "late_adopt_partial"
    LATE_ADOPT_FILLED = "late_adopt_filled"
    LATE_ADOPT_CANCELED = "late_adopt_canceled"


class OrderReason(StrEnum):
    """`Order.state_reason`의 표준 어휘(7.1·7.2·8.2절). 화면과 리포트가 이 값으로 분기한다."""

    LIMITER_TIMEOUT = "limiter_timeout"
    RESEND_EXHAUSTED = "resend_exhausted"
    KILL_BEFORE_SEND = "kill_before_send"
    SHUTDOWN_BEFORE_SEND = "shutdown_before_send"
    MARKET_BEFORE_SEND = "market_before_send"  # 기다리는 사이 주문 창 끝·VI·거래정지
    RECOVERY_NOT_SENT = "recovery_not_sent"  # 시작 복구에서 PENDING_SUBMIT으로 발견
    RECOVERY_UNKNOWN = "recovery_unknown"  # 시작 복구에서 SUBMITTING으로 발견
    SHUTDOWN_INFLIGHT = "shutdown_inflight"  # 종료 T6에서 전송 중이던 주문
    AMBIGUOUS = "ambiguous"
    RATE_LIMITED_REFUSAL = "rate_limited_refusal"
    TRIPWIRE = "tripwire"
    BROKER_REJECTED = "broker_rejected"
    BROKER_SIDE = "broker_side"  # 브로커 쪽에서 사라짐(직접 취소·소멸)
    ABSENT_PROVEN = "absent_proven"  # 부재 증명(R5). 이 사유의 NOT_SENT만 늦은 채택이 가능
    EOD_EXPIRED = "eod_expired"
    CANCEL_CONFIRMED = "cancel_confirmed"
    OPERATOR_ADOPT = "operator_adopt"
    OPERATOR_DECLARED_ABSENT = "operator_declared_absent"


class OrderAttribution(StrEnum):
    CERTAIN = "certain"
    ADOPTED = "adopted"
    AMBIGUOUS = "ambiguous"
    LATE_ADOPTED = "late_adopted"


class CancelReason(StrEnum):
    STALE = "STALE"
    TTL = "TTL"
    REPRICE = "REPRICE"
    EOD = "EOD"
    PREEMPT = "PREEMPT"
    OPERATOR = "OPERATOR"
    KILL = "KILL"
    SHUTDOWN = "SHUTDOWN"
    DUPLICATE = "DUPLICATE"


class OrderActionKind(StrEnum):
    CANCEL = "CANCEL"


class OrderActionState(StrEnum):
    PENDING = "PENDING"
    SENDING = "SENDING"
    ACKED = "ACKED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    NOT_SENT = "NOT_SENT"
    CONFIRMED = "CONFIRMED"
    MOOT = "MOOT"


class OrderActionTrigger(StrEnum):
    """취소 시도(order_actions) 상태 기계의 입력."""

    CREATE = "create"
    SEND = "send"
    ACK = "ack"
    REJECT = "reject"
    NOT_SENT = "not_sent"
    LOSE_TRACK = "lose_track"
    CONFIRM = "confirm"
    MOOT = "moot"


class OrderEventKind(StrEnum):
    """실시간 주문 이벤트의 종류. 상태 문구가 아니라 숫자 필드에서 유도한다."""

    ACK = "ACK"
    FILL = "FILL"
    CANCEL_OR_MODIFY = "CANCEL_OR_MODIFY"
    REJECT = "REJECT"
    OTHER = "OTHER"


class FillKind(StrEnum):
    EXEC = "EXEC"
    ADJ = "ADJ"


class FillSource(StrEnum):
    WS = "ws"
    REST = "rest"
    RECOVERY = "recovery"
    REST_TRUEUP = "rest_trueup"
    EOD_AUDIT = "eod_audit"


class FeeTaxSource(StrEnum):
    ESTIMATED = "estimated"
    BROKER = "broker"
    MISSING = "missing"


class Delivery(StrEnum):
    """요청이 서버에 닿았는가에 대한 전송 사실. 주문 재전송 안전성의 근거다."""

    NOT_SENT = "NOT_SENT"  # 서버에 닿지 않았음이 증명됨
    AMBIGUOUS = "AMBIGUOUS"  # 닿았을 수도 있음
    RESPONDED = "RESPONDED"  # 완전한 응답을 받음


class OrderFailureKind(StrEnum):
    """주문·취소 전송 실패의 분류(7.1절 8단계). `errors.classify_order_failure`만 정한다."""

    REJECTED = "REJECTED"  # 업무 거부: 접수되지 않았다. 재전송 없음
    NOT_SENT = "NOT_SENT"  # 미도달이 증명됨: 1회 재전송할 수 있다
    REAUTH = "REAUTH"  # 미접수가 증명된 토큰 만료: 재발급 뒤 1회 재전송할 수 있다
    UNKNOWN = "UNKNOWN"  # 그 밖의 전부: 다시 보내지 않고 조회로 해소한다


class SubmitResult(StrEnum):
    SUBMITTED = "SUBMITTED"
    ALREADY_HANDLED = "ALREADY_HANDLED"
    BLOCKED = "BLOCKED"
    REJECTED = "REJECTED"
    NOT_SENT = "NOT_SENT"
    UNKNOWN = "UNKNOWN"
    PENDING = "PENDING"


class CallPriority(StrEnum):
    HIGH = "HIGH"  # 주문·취소·UNKNOWN 해소·보호 청산용 시세
    NORMAL = "NORMAL"


class CallLane(StrEnum):
    """유량 차선(부록 B.2). limiter와 차단기가 차선별로 돈다."""

    QUOTE = "quote"
    ACCOUNT = "account"
    ORDER = "order"
    AUTH = "auth"


# --------------------------------------------------------------------------- 리스크


class RiskStage(StrEnum):
    GATE = "GATE"
    PRESUBMIT = "PRESUBMIT"


class RiskDecision(StrEnum):
    APPROVE = "APPROVE"
    APPROVE_REDUCED = "APPROVE_REDUCED"
    REJECT = "REJECT"


class RuleOutcome(StrEnum):
    PASS = "PASS"
    CLAMP = "CLAMP"
    REDUCE = "REDUCE"
    REJECT = "REJECT"
    SKIP = "SKIP"


class PriceStyle(StrEnum):
    MARKETABLE_LIMIT = "MARKETABLE_LIMIT"
    PASSIVE_LIMIT = "PASSIVE_LIMIT"
    EXIT_NORMAL = "EXIT_NORMAL"
    EXIT_URGENT = "EXIT_URGENT"


class SizeConstraint(StrEnum):
    """수량을 실제로 묶은 제약(10절 수량 산정). 판정에 함께 기록한다."""

    REQUESTED = "requested"
    RISK = "risk"
    WEIGHT = "weight"
    EXPOSURE = "exposure"
    CASH = "cash"
    LIQUIDITY = "liquidity"
    TURNOVER = "turnover"
    ORDER = "order"
    CANARY = "canary"
    SELLABLE = "sellable"


# --------------------------------------------------------------------------- 승인·에이전트


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    CANCELED = "canceled"


class ApprovalTrigger(StrEnum):
    REQUEST = "request"
    APPROVE = "approve"
    DENY = "deny"
    EXPIRE = "expire"
    CANCEL = "cancel"


class ApprovalVerdict(StrEnum):
    APPROVE = "approve"
    DENY = "deny"


class RunKind(StrEnum):
    CYCLE = "cycle"
    MANUAL = "manual"


class RunStatus(StrEnum):
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    DONE = "DONE"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    ABANDONED = "ABANDONED"


class RunTrigger(StrEnum):
    BEGIN = "begin"
    SKIP = "skip"
    WAIT_APPROVAL = "wait_approval"
    WAKE = "wake"
    FINISH = "finish"
    FAIL = "fail"
    ABANDON = "abandon"


class RunOutcome(StrEnum):
    """끝난 실행이 무엇을 했는가(리포트·대시보드용 요약)."""

    ACTED = "ACTED"
    NO_ACTION = "NO_ACTION"
    LLM_HOLD = "LLM_HOLD"
    SKIPPED = "SKIPPED"
    STALE = "STALE"
    ERROR = "ERROR"


class SkipReason(StrEnum):
    LLM_MODE_OFF = "llm_mode_off"
    TRADING_KILLED = "trading_killed"
    NOT_IN_SESSION = "not_in_session"
    ACCOUNT_STALE = "account_stale"
    MARKET_DATA_STALE = "market_data_stale"
    LLM_BUDGET_EXHAUSTED = "llm_budget_exhausted"
    NOTHING_TO_DECIDE = "nothing_to_decide"
    NO_MATERIAL_CHANGE = "no_material_change"


class DecisionStatus(StrEnum):
    OK = "OK"
    TIMEOUT = "TIMEOUT"
    REFUSED = "REFUSED"
    TRUNCATED = "TRUNCATED"
    SCHEMA_FAILED = "SCHEMA_FAILED"
    INVALID_OUTPUT = "INVALID_OUTPUT"
    EMPTY_OUTPUT = "EMPTY_OUTPUT"
    UNEXPECTED_STOP = "UNEXPECTED_STOP"
    RATE_LIMITED = "RATE_LIMITED"
    REQUEST_REJECTED = "REQUEST_REJECTED"
    API_ERROR = "API_ERROR"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    CANCELLED = "CANCELLED"
    DISABLED = "DISABLED"
    BREAKER_OPEN = "BREAKER_OPEN"
    STALE_DISCARDED = "STALE_DISCARDED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class DecisionRecordStatus(StrEnum):
    OK = "OK"
    HOLD_FALLBACK = "HOLD_FALLBACK"


class DecisionItemKind(StrEnum):
    ENTRY = "E"
    HOLDING = "H"


class DecisionAction(StrEnum):
    """판단 항목의 정규화된 행동. 진입은 ENTER, 보유는 HoldingActionKind와 같은 값."""

    ENTER = "ENTER"
    HOLD = "HOLD"
    TIGHTEN_STOP = "TIGHTEN_STOP"
    REDUCE_HALF = "REDUCE_HALF"
    EXIT = "EXIT"


class ItemResult(StrEnum):
    ACCEPTED = "ACCEPTED"
    CLAMPED = "CLAMPED"
    REJECTED = "REJECTED"
    IMPLICIT = "IMPLICIT"


class Conviction(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SizeBucket(StrEnum):
    QUARTER = "quarter"
    HALF = "half"
    FULL = "full"


class EntryStyle(StrEnum):
    MARKETABLE_LIMIT = "marketable_limit"
    PASSIVE_LIMIT = "passive_limit"


class HoldingActionKind(StrEnum):
    HOLD = "HOLD"
    TIGHTEN_STOP = "TIGHTEN_STOP"
    REDUCE_HALF = "REDUCE_HALF"
    EXIT = "EXIT"


class MarketView(StrEnum):
    RISK_ON = "risk_on"
    NEUTRAL = "neutral"
    RISK_OFF = "risk_off"


class DataQuality(StrEnum):
    OK = "ok"
    STALE_OR_MISSING = "stale_or_missing"
    INCONSISTENT = "inconsistent"


class EvidenceTag(StrEnum):
    TREND = "trend"
    BREAKOUT = "breakout"
    PULLBACK = "pullback"
    MOMENTUM = "momentum"
    VOLUME = "volume"
    VWAP = "vwap"
    ORDERBOOK = "orderbook"
    REGIME = "regime"
    STOP_NEAR = "stop_near"
    TARGET_NEAR = "target_near"
    COST = "cost"
    TIME_IN_TRADE = "time_in_trade"
    DATA_QUALITY = "data_quality"


class Trend(StrEnum):
    UP = "up"
    DOWN = "down"
    MIXED = "mixed"


class OutcomeHorizon(StrEnum):
    """판단 사후 결과를 라벨링하는 시점."""

    MIN_15 = "15m"
    MIN_60 = "60m"
    CLOSE = "close"
    DAY_1 = "1d"
    DAY_3 = "3d"


# --------------------------------------------------------------------------- 포지션·대사


class PlanState(StrEnum):
    ACTIVE = "ACTIVE"
    EXITING = "EXITING"
    CLOSED = "CLOSED"


class PlanTrigger(StrEnum):
    OPEN = "open"
    UPDATE_LEVELS = "update_levels"
    TRIGGER_EXIT = "trigger_exit"
    REARM = "rearm"
    CLOSE = "close"


class StopKind(StrEnum):
    INITIAL = "initial"
    TIGHTENED = "tightened"
    BREAKEVEN = "breakeven"
    TRAILING = "trailing"


class StopTrigger(StrEnum):
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    TIME_STOP = "time_stop"


class PlanOrigin(StrEnum):
    DECISION = "decision"
    DEFAULT = "default"
    MANUAL = "manual"


class PlanEventKind(StrEnum):
    """보호 계획 변경 이력의 종류."""

    OPEN = "open"
    TIGHTEN = "tighten"  # 모델의 조이기
    BREAKEVEN = "breakeven"
    TRAIL = "trail"
    TRIGGER = "trigger"  # 보호 청산 발동(ACTIVE → EXITING)
    REARM = "rearm"  # 청산 실패 뒤 재무장(EXITING → ACTIVE)
    CLOSE = "close"
    MANUAL = "manual"  # 운영자 조정


class TightenReject(StrEnum):
    """손절 조이기를 적용하지 않은 이유."""

    NO_PLAN = "no_plan"  # 그 포지션에 ACTIVE 계획이 없다(없거나 EXITING·CLOSED)
    NOT_TIGHTER = "not_tighter"  # 지금 손절가보다 높지 않다
    BELOW_MIN_CHANGE = "below_min_change"  # 변화가 최소 폭보다 작다
    DUPLICATE = "duplicate"  # 같은 source_key가 이미 적용됐다


class PositionOrigin(StrEnum):
    AGENT = "AGENT"
    EXTERNAL = "EXTERNAL"


class ReconcileScope(StrEnum):
    ORDERS = "ORDERS"
    POSITIONS = "POSITIONS"
    FULL = "FULL"
    EOD = "EOD"


class ReconcileTrigger(StrEnum):
    """대사를 일으킨 계기(7.3절)."""

    SCHEDULE = "schedule"  # 주기
    EVENT = "event"  # 실시간 주문·잔고 신호(디바운스)
    COMMAND = "command"  # 운영자 명령
    STARTUP = "startup"  # 시작 복구
    ENSURE_FRESH = "ensure_fresh"  # 사이클·주문 직전의 신선도 확보
    PRE_MARKET = "pre_market"
    CLOSE = "close"


class ReconcileOutcome(StrEnum):
    CLEAN = "CLEAN"
    HEALED = "HEALED"
    BLOCKING = "BLOCKING"
    FAILED = "FAILED"


class DiffSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"


class DiffCode(StrEnum):
    """대사 차이의 분류(7.3절)."""

    FOREIGN_ORDER = "FOREIGN_ORDER"
    ORDER_MISMATCH = "ORDER_MISMATCH"
    FILL_GAP = "FILL_GAP"
    FILL_EXCESS = "FILL_EXCESS"
    SIDE_MISMATCH = "SIDE_MISMATCH"
    POSITION_MISMATCH = "POSITION_MISMATCH"
    UNEXPECTED_POSITION = "UNEXPECTED_POSITION"
    CASH_DIFF = "CASH_DIFF"


class DiffAction(StrEnum):
    """대사가 차이에 대해 한 일."""

    HEALED = "healed"  # 원장을 브로커에 맞췄다
    BLOCKED = "blocked"  # 종목을 차단했다
    HALTED = "halted"  # 거래를 멈췄다
    RECORDED = "recorded"  # 기록만 했다


class DiffResolveAction(StrEnum):
    ACCEPT_BROKER = "accept_broker"
    KEEP_BLOCK = "keep_block"


class AdjustmentKind(StrEnum):
    POSITION_QTY = "POSITION_QTY"
    AVG_COST = "AVG_COST"
    CASH = "CASH"
    EXTERNAL_POSITION = "EXTERNAL_POSITION"


class ForeignOrderStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    ADOPTED = "ADOPTED"


class SymbolBlockReason(StrEnum):
    UNKNOWN_ORDER = "UNKNOWN_ORDER"
    FOREIGN_ORDER = "FOREIGN_ORDER"
    POSITION_MISMATCH = "POSITION_MISMATCH"
    UNEXPECTED_POSITION = "UNEXPECTED_POSITION"
    SIDE_MISMATCH = "SIDE_MISMATCH"
    FILL_EXCESS = "FILL_EXCESS"
    LATE_ADOPTION = "LATE_ADOPTION"
    AMBIGUOUS_ADOPTION = "AMBIGUOUS_ADOPTION"
    TRIPWIRE = "TRIPWIRE"
    SYMBOL_REJECTED = "SYMBOL_REJECTED"
    OPERATOR = "OPERATOR"


class BlockScope(StrEnum):
    ALL = "ALL"
    ENTRY = "ENTRY"


# --------------------------------------------------------------------------- 제어 평면


class CommandStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"
    EXPIRED = "expired"


class CommandSource(StrEnum):
    DASHBOARD = "dashboard"
    TELEGRAM = "telegram"
    CLI = "cli"
    SYSTEM = "system"


class CommandErrorCode(StrEnum):
    INVALID_PAYLOAD = "invalid_payload"
    UNKNOWN_TYPE = "unknown_type"
    STATE_FORBIDDEN = "state_forbidden"
    PRECONDITION_FAILED = "precondition_failed"
    EXPECTATION_FAILED = "expectation_failed"
    NOT_FOUND = "not_found"
    DISABLED = "disabled"
    MARKET_CLOSED = "market_closed"
    JOB_RUNNING = "job_running"
    BROKER_UNAVAILABLE = "broker_unavailable"
    TIMEOUT = "timeout"
    INTERRUPTED = "interrupted"
    HANDLER_ERROR = "handler_error"


class ConfirmLevel(StrEnum):
    """대시보드가 명령을 보내기 전에 요구하는 확인 수준."""

    NONE = "none"
    CONFIRM = "confirm"  # 확인 대화상자
    TYPE_PROFILE = "type_profile"  # 프로필 이름을 직접 입력


class FlattenScope(StrEnum):
    ALL = "all"
    SYMBOL = "symbol"


class CancelScope(StrEnum):
    ALL = "all"
    ENTRIES = "entries"


class ExitUrgency(StrEnum):
    NORMAL = "normal"
    URGENT = "urgent"


class ResolveAction(StrEnum):
    ADOPT = "adopt"
    DECLARE_ABSENT = "declare_absent"


class Severity(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    NOTICE = "notice"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ComponentStatus(StrEnum):
    STARTING = "starting"
    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"
    STOPPING = "stopping"
    STOPPED = "stopped"
    DISABLED = "disabled"


class JobTrigger(StrEnum):
    SCHEDULE = "schedule"
    CATCH_UP = "catch_up"
    MANUAL = "manual"
    BOOT = "boot"
    VIRTUAL = "virtual"


class JobRunStatus(StrEnum):
    RUNNING = "running"
    OK = "ok"
    SKIPPED = "skipped"
    ERROR = "error"
    MISSED = "missed"
    INTERRUPTED = "interrupted"


class JobId(StrEnum):
    """일정 작업 id(12.1절). `scheduler_runs.job_id`와 `scheduler.run_job` 명령이 쓴다."""

    PLAN_DAY = "plan_day"
    MORNING_NOTICE = "morning_notice"
    BROKER_WARMUP = "broker_warmup"
    PRE_MARKET = "pre_market"
    MARKET_OPEN_CHECK = "market_open_check"
    INTRADAY_CYCLE = "intraday_cycle"
    PRE_CLOSE = "pre_close"
    CLOSE = "close"
    EOD_REPORT = "eod_report"
    MAINTENANCE_DAILY = "maintenance_daily"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    DROPPED = "dropped"


class NotificationOp(StrEnum):
    SEND = "send"
    EDIT = "edit"


class TelegramRule(StrEnum):
    """이벤트가 Telegram outbox로 가는 규칙. EventWriter가 `events.should_notify`로 판정한다."""

    NEVER = "never"
    ALWAYS = "always"
    PAYLOAD = "payload"  # 카탈로그의 payload 술어가 참일 때
    EMITTER = "emitter"  # 발생시킨 쪽이 NewEvent.notify=True로 표시했을 때


class AuditOutcome(StrEnum):
    OK = "ok"
    DENIED = "denied"
    ERROR = "error"


class ArtifactKind(StrEnum):
    BACKUP_LEDGER = "backup_ledger"
    BACKUP_CHECKPOINTS = "backup_checkpoints"
    EXPORT_MD = "export_md"
    EXPORT_CSV = "export_csv"
    DAILY_REPORT_MD = "daily_report_md"
    CONFORMANCE_JSONL = "conformance_jsonl"
    OTHER = "other"


class ReportBlockKind(StrEnum):
    """일일 리포트 블록의 종류. 화면과 Markdown 내보내기가 종류별로 그린다."""

    SUMMARY = "summary"
    TRADES = "trades"
    DECISIONS = "decisions"
    RISK = "risk"
    COSTS = "costs"
    INCIDENTS = "incidents"
    NOTES = "notes"


class ResourceKind(StrEnum):
    DISK = "disk"
    WAL = "wal"
    CLOCK_SKEW = "clock_skew"
    LOOP_LAG = "loop_lag"
    TX_SLOW = "tx_slow"


class ConfigWarningCode(StrEnum):
    CALENDAR_EXPIRING = "calendar_expiring"
    CALENDAR_PROJECTED = "calendar_projected"
    FEE_SCHEDULE_EXPIRING = "fee_schedule_expiring"
    TAX_SCHEDULE_MISSING = "tax_schedule_missing"
    PROBE_NEVER_RUN = "probe_never_run"
    ACCOUNT_GUARD_OFF = "account_guard_off"


class SettingKind(StrEnum):
    """런타임 설정 값의 종류. 화면의 편집기가 이 값으로 입력 방식을 고른다."""

    INT = "int"
    DECIMAL = "decimal"  # JSON에서는 소수 문자열
    BOOL = "bool"
    ENUM = "enum"


class SettingSource(StrEnum):
    """유효 설정 값이 어디서 왔는가."""

    DEFAULT = "default"
    ENV = "env"  # 환경 변수 또는 env 파일
    RUNTIME = "runtime"  # runtime_settings 테이블(명령 settings.set)


class LooserIs(StrEnum):
    """런타임 설정에서 어느 방향이 위험을 늘리는가. prod는 조이는 방향만 허용한다."""

    HIGHER = "higher"
    LOWER = "lower"
    NEITHER = "neither"  # 방향이 없는 설정(예: 알림 토글)
    CUSTOM = "custom"  # 열거형 순서로 판단(runtime setting spec의 order)

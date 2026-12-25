"""이벤트 카탈로그(6.7절). 타입 문자열 하나에 payload 모델 하나가 대응한다.

이벤트는 상태를 바꾼 트랜잭션 안에서 `EventPublisher.append(tx, NewEvent)`로만 생긴다.
저장소는 `type`으로 payload 모델을 찾아 직렬화·역직렬화하고, API는 같은 카탈로그로 스키마를
설명한다. 그래서 이벤트의 모양은 이 파일에서만 정한다.

payload 규칙
- `extra="forbid"`, JSON-plain(float 없음), 직렬화 4 KB 미만.
- 엔터티 전체를 싣지 않는다(id와 바뀐 값만). 비밀을 연상시키는 필드 이름을 쓰지 않는다.
- `from`·`to`처럼 예약어인 키는 별칭으로 표현한다. 직렬화는 항상 별칭 기준이다.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from types import MappingProxyType
from typing import Any, ClassVar, Final, Protocol

from pydantic import ConfigDict, Field, ValidationError

from kiwoom_agent.core.about import EVENT_PAYLOAD_MAX_BYTES
from kiwoom_agent.core.enums import (
    ApprovalStatus,
    BlockScope,
    CallLane,
    CommandErrorCode,
    CommandSource,
    CommandStatus,
    ComponentStatus,
    ConfigWarningCode,
    DayKind,
    DecisionRecordStatus,
    DecisionStatus,
    Delivery,
    DiffAction,
    DiffCode,
    DiffSeverity,
    FillSource,
    IntentPurpose,
    IntentResult,
    IntentSource,
    IntentState,
    JobId,
    JobRunStatus,
    OpenEvidenceKind,
    OrderAttribution,
    OrderState,
    OrderType,
    PlanState,
    ReconcileOutcome,
    ReconcileScope,
    ReconcileTrigger,
    ResourceKind,
    RiskDecision,
    RiskStage,
    RunKind,
    RunOutcome,
    RunStatus,
    SessionPhase,
    Severity,
    Side,
    SkipReason,
    StateReason,
    StopKind,
    StopTrigger,
    SymbolBlockReason,
    TelegramRule,
    TradingState,
    TradingTrigger,
    WsState,
)
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.model import (
    JsonObject,
    JsonPlain,
    NonEmptyStr,
    ShortText,
    Symbol,
    Value,
)
from kiwoom_agent.core.money import Krw, KrwNonNeg, Price, Qty, QtyPos, Ratio
from kiwoom_agent.core.timeutil import UtcDateTime, trade_date_of

_DAY_S: Final = 86400


class EventPayload(Value):
    """모든 이벤트 payload의 기반. 하위 클래스는 `@_event`로 카탈로그에 등록된다."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
    )

    EVENT_TYPE: ClassVar[str] = ""


# 아래 dataclass에는 `type`이라는 필드가 있어 클래스 본문에서 내장 `type[...]`을 쓸 수 없다.
_PayloadModel = type[EventPayload]


@dataclass(frozen=True, slots=True)
class EventSpec:
    """이벤트 타입 하나의 명세."""

    type: str
    topic: str
    v: int
    severity: Severity  # 기본 심각도. NewEvent가 덮어쓸 수 있다
    payload_model: _PayloadModel
    telegram: TelegramRule
    notify_when: Callable[[Any], bool] | None  # telegram=PAYLOAD일 때의 술어
    throttle_s: int | None  # 이 간격 안의 같은 알림은 한 번만 보낸다
    throttle_fields: tuple[str, ...]  # 간격 제한을 가르는 payload 필드
    description_ko: str


_REGISTRY: dict[str, EventSpec] = {}
_BY_MODEL: dict[type[EventPayload], EventSpec] = {}


class _Register(Protocol):
    def __call__[P: EventPayload](self, model: type[P], /) -> type[P]: ...


def _event(
    event_type: str,
    severity: Severity,
    description_ko: str,
    *,
    telegram: TelegramRule = TelegramRule.NEVER,
    notify_when: Callable[[Any], bool] | None = None,
    throttle_s: int | None = None,
    throttle_fields: tuple[str, ...] = (),
) -> _Register:
    def register[P: EventPayload](model: type[P], /) -> type[P]:
        if event_type in _REGISTRY:
            raise RuntimeError(f"이벤트 타입이 중복 등록됐다: {event_type}")
        if (telegram is TelegramRule.PAYLOAD) != (notify_when is not None):
            raise RuntimeError(f"PAYLOAD 규칙과 술어는 함께 있어야 한다: {event_type}")
        model.EVENT_TYPE = event_type
        spec = EventSpec(
            type=event_type,
            topic=event_type.split(".", 1)[0],
            v=1,
            severity=severity,
            payload_model=model,
            telegram=telegram,
            notify_when=notify_when,
            throttle_s=throttle_s,
            throttle_fields=throttle_fields,
            description_ko=description_ko,
        )
        _REGISTRY[event_type] = spec
        _BY_MODEL[model] = spec
        return model

    return register


_S = Severity
_T = TelegramRule

# =========================================================================== system


@_event("system.trader_starting", _S.INFO, "trader 프로세스가 시작 절차에 들어갔다")
class TraderStarting(EventPayload):
    profile: NonEmptyStr
    version: NonEmptyStr
    git_sha: str
    instance_id: NonEmptyStr


@_event(
    "system.trader_started",
    _S.NOTICE,
    "시작 절차가 끝나 거래 루프가 돈다(모드 배너와 함께 알림)",
    telegram=_T.ALWAYS,
)
class TraderStarted(EventPayload):
    profile: NonEmptyStr
    trading_state: TradingState
    startup_s: Ratio
    orders_resolved: int = Field(ge=0)
    unknown_left: int = Field(ge=0)
    runs_abandoned: int = Field(ge=0)


@_event("system.trader_stopping", _S.INFO, "종료 신호를 받아 종료 절차에 들어갔다")
class TraderStopping(EventPayload):
    reason: ShortText


@_event("system.trader_stopped", _S.NOTICE, "종료 절차가 끝났다", telegram=_T.ALWAYS)
class TraderStopped(EventPayload):
    reason: ShortText
    clean: bool
    budget_used_s: Ratio
    orders_marked_unknown: int = Field(ge=0)
    entries_canceled: int = Field(ge=0)
    entries_left: int = Field(ge=0)


@_event(
    "system.unclean_shutdown_detected",
    _S.WARNING,
    "직전 실행이 정상 종료 없이 끝난 흔적을 발견했다",
    telegram=_T.ALWAYS,
)
class UncleanShutdownDetected(EventPayload):
    previous_instance_id: str | None
    last_beat_at: UtcDateTime | None


@_event(
    "system.component_status",
    _S.INFO,
    "구성 요소의 상태가 바뀌었다(down과 복구는 발생시킨 쪽이 알림을 표시)",
    telegram=_T.EMITTER,
)
class ComponentStatusChanged(EventPayload):
    component: NonEmptyStr
    status: ComponentStatus
    detail: ShortText | None = None


@_event(
    "system.resource_warning",
    _S.WARNING,
    "자원 경고. 단위는 kind가 정한다(disk: MB, wal: bytes, clock_skew: s, loop_lag·tx_slow: ms)",
    telegram=_T.ALWAYS,
    throttle_s=600,
    throttle_fields=("kind",),
)
class ResourceWarning_(EventPayload):
    kind: ResourceKind
    observed: Ratio
    limit: Ratio


@_event(
    "system.config_warning",
    _S.WARNING,
    "설정·기준 데이터 경고(하루 한 번 알림)",
    telegram=_T.ALWAYS,
    throttle_s=_DAY_S,
    throttle_fields=("code",),
)
class ConfigWarning(EventPayload):
    code: ConfigWarningCode
    detail: ShortText | None = None


@_event("system.maintenance_finished", _S.INFO, "일일 유지보수(백업·보존 정리)가 끝났다")
class MaintenanceFinished(EventPayload):
    backup_artifact_id: int | None
    pruned_rows: int = Field(ge=0)
    checkpoints_deleted: int = Field(ge=0)


@_event("system.sim_finished", _S.INFO, "가상 하루 실행이 끝났다")
class SimFinished(EventPayload):
    trade_date: date
    ok: bool
    wall_s: Ratio


# =========================================================================== trading


@_event(
    "trading.state_changed",
    _S.NOTICE,
    "거래 상태가 바뀌었다(항상 알림)",
    telegram=_T.ALWAYS,
)
class TradingStateChanged(EventPayload):
    from_state: TradingState | None = Field(alias="from")  # 새 원장의 첫 상태면 None
    to_state: TradingState = Field(alias="to")
    reasons: tuple[StateReason, ...]
    trigger: TradingTrigger | None  # 새 원장 초기화면 None
    actor: NonEmptyStr
    version: int = Field(ge=1)


@_event("trading.settings_changed", _S.NOTICE, "런타임 설정이 바뀌었다", telegram=_T.ALWAYS)
class TradingSettingsChanged(EventPayload):
    key: NonEmptyStr
    old: JsonPlain
    new: JsonPlain
    actor: NonEmptyStr


@_event(
    "trading.canary_promoted",
    _S.NOTICE,
    "카나리아 단계가 끝나 정상 크기 주문이 허용됐다",
    telegram=_T.ALWAYS,
)
class CanaryPromoted(EventPayload):
    intent_ids: tuple[str, ...]


# =========================================================================== command


@_event("command.started", _S.INFO, "명령을 청구해 실행을 시작했다")
class CommandStarted(EventPayload):
    command_id: int
    type: NonEmptyStr
    source: CommandSource
    actor: NonEmptyStr


@_event("command.finished", _S.INFO, "명령이 끝났다(성공·실패·거절·만료)")
class CommandFinished(EventPayload):
    command_id: int
    type: NonEmptyStr
    source: CommandSource
    actor: NonEmptyStr
    status: CommandStatus
    error_code: CommandErrorCode | None = None


# =========================================================================== scheduler


class SessionTimes(Value):
    """계획 이벤트에 싣는 그날의 세션 시각."""

    open: UtcDateTime
    cont_end: UtcDateTime
    close: UtcDateTime


@_event("scheduler.plan_published", _S.INFO, "그날의 일정 계획을 계산해 게시했다")
class PlanPublished(EventPayload):
    trade_date: date
    is_open: bool
    session: SessionTimes | None  # 휴장일이면 None
    slot_count: int = Field(ge=0)


def _job_needs_attention(payload: "JobFinished") -> bool:
    return payload.status in (JobRunStatus.ERROR, JobRunStatus.MISSED)


@_event(
    "scheduler.job_finished",
    _S.INFO,
    "일정 작업 하나가 끝났다(error·missed만 알림)",
    telegram=_T.PAYLOAD,
    notify_when=_job_needs_attention,
)
class JobFinished(EventPayload):
    job_id: JobId
    run_key: NonEmptyStr
    status: JobRunStatus
    skip_reason: ShortText | None = None
    elapsed_ms: int = Field(ge=0)


# =========================================================================== market


@_event("market.session_changed", _S.INFO, "세션 단계가 바뀌었다")
class SessionChanged(EventPayload):
    phase: SessionPhase
    trade_date: date


@_event("market.open_confirmed", _S.INFO, "개장을 확인했다(첫 체결 틱 또는 장운영 신호)")
class OpenConfirmed(EventPayload):
    at: UtcDateTime
    evidence: OpenEvidenceKind


@_event(
    "market.open_unconfirmed",
    _S.WARNING,
    "개장 예정 시각이 지났는데 개장을 확인하지 못했다",
    telegram=_T.ALWAYS,
)
class OpenUnconfirmed(EventPayload):
    waited_s: int = Field(ge=0)


@_event("market.calendar_changed", _S.NOTICE, "운영자가 캘린더 행을 고쳤다", telegram=_T.ALWAYS)
class CalendarChanged(EventPayload):
    date: date
    is_open: bool
    kind: DayKind
    actor: NonEmptyStr


@_event("market.symbol_status", _S.INFO, "종목의 주문 가능 상태가 바뀌었다")
class SymbolStatusChanged(EventPayload):
    symbol: Symbol
    vi_hold_until: UtcDateTime | None
    halted: bool
    stale: bool


@_event("market.watch_plan_applied", _S.INFO, "실시간 감시 계획을 적용했다")
class WatchPlanApplied(EventPayload):
    registered: int = Field(ge=0)
    dropped: int = Field(ge=0)
    rejected: tuple[Symbol, ...]


# =========================================================================== agent


@_event("agent.run_started", _S.INFO, "에이전트 실행이 시작됐다")
class RunStarted(EventPayload):
    run_id: NonEmptyStr
    kind: RunKind
    slot: NonEmptyStr


@_event("agent.run_finished", _S.INFO, "에이전트 실행이 끝났다")
class RunFinished(EventPayload):
    run_id: NonEmptyStr
    kind: RunKind
    slot: NonEmptyStr
    status: RunStatus
    skip_reason: SkipReason | None = None
    outcome: RunOutcome | None = None
    n_entries: int = Field(ge=0)
    n_exits: int = Field(ge=0)
    elapsed_ms: int = Field(ge=0)


@_event("agent.decision_recorded", _S.INFO, "판단을 저장했다")
class DecisionRecorded(EventPayload):
    run_id: NonEmptyStr
    decision_id: NonEmptyStr
    status: DecisionRecordStatus
    fallback_reason: DecisionStatus | None = None
    model_name: NonEmptyStr
    n_items: int = Field(ge=0)


@_event(
    "agent.model_fallback",
    _S.WARNING,
    "모델 호출이 실패해 HOLD로 끝냈다(차단기가 열리거나 닫힐 때만 알림)",
    telegram=_T.EMITTER,
)
class ModelFallback(EventPayload):
    run_id: NonEmptyStr
    status: DecisionStatus
    streak: int = Field(ge=0)
    breaker_open: bool


# =========================================================================== risk


@_event("risk.verdict_recorded", _S.INFO, "리스크 판정을 기록했다")
class VerdictRecorded(EventPayload):
    intent_id: NonEmptyStr
    stage: RiskStage
    decision: RiskDecision
    reason_code: str | None = None
    symbol: Symbol


@_event(
    "risk.limit_breached",
    _S.ERROR,
    "계좌 수준 한도를 넘어 거래를 멈췄다",
    telegram=_T.ALWAYS,
)
class LimitBreached(EventPayload):
    reason: StateReason
    observed: Ratio
    limit: Ratio


@_event(
    "risk.symbol_block_changed",
    _S.WARNING,
    "종목 차단이 생기거나 풀렸다",
    telegram=_T.ALWAYS,
)
class SymbolBlockChanged(EventPayload):
    symbol: Symbol
    reason: SymbolBlockReason
    scope: BlockScope
    active: bool


@_event(
    "risk.protective_exit",
    _S.NOTICE,
    "보호 청산(손절·익절·시간 손절)이 발동했다",
    telegram=_T.ALWAYS,
)
class ProtectiveExit(EventPayload):
    symbol: Symbol
    position_id: NonEmptyStr
    trigger: StopTrigger
    stop_price: Price | None
    last_price: Price | None
    intent_id: NonEmptyStr


# =========================================================================== approval


@_event(
    "approval.requested",
    _S.NOTICE,
    "진입 승인을 요청했다(승인·거부 버튼과 함께 알림)",
    telegram=_T.ALWAYS,
)
class ApprovalRequested(EventPayload):
    approval_id: NonEmptyStr
    approval_no: int = Field(gt=0)
    intent_id: NonEmptyStr
    symbol: Symbol
    side: Side
    qty: QtyPos
    est_cost_krw: KrwNonNeg
    expires_at: UtcDateTime


@_event(
    "approval.decided",
    _S.NOTICE,
    "승인 요청이 판정됐다(원래 메시지를 고친다)",
    telegram=_T.ALWAYS,
)
class ApprovalDecided(EventPayload):
    approval_id: NonEmptyStr
    status: ApprovalStatus
    actor: NonEmptyStr


@_event(
    "approval.expired",
    _S.NOTICE,
    "승인 요청이 만료됐다(만료는 거부다)",
    telegram=_T.ALWAYS,
)
class ApprovalExpired(EventPayload):
    approval_id: NonEmptyStr


# =========================================================================== intent


@_event("intent.created", _S.INFO, "의도가 생겼다")
class IntentCreated(EventPayload):
    intent_id: NonEmptyStr
    source: IntentSource
    purpose: IntentPurpose
    symbol: Symbol
    side: Side
    qty: Qty
    state: IntentState


@_event("intent.updated", _S.INFO, "의도의 상태가 바뀌었다")
class IntentUpdated(EventPayload):
    intent_id: NonEmptyStr
    state: IntentState
    result: IntentResult | None = None
    state_reason: str | None = None


# =========================================================================== order


@_event("order.created", _S.INFO, "주문을 선기록했다(아직 전송 전)")
class OrderCreated(EventPayload):
    order_id: int = Field(gt=0)
    intent_id: NonEmptyStr
    seq: int = Field(ge=1)
    symbol: Symbol
    side: Side
    order_type: OrderType
    qty: QtyPos
    limit_price: Price | None


def _order_needs_attention(payload: "OrderUpdated") -> bool:
    return payload.state is OrderState.REJECTED or payload.needs_operator


@_event(
    "order.updated",
    _S.INFO,
    "주문 상태가 바뀌었다(거절·운영자 개입 필요만 알림, 같은 주문·상태는 10분에 한 번. "
    "접수 알림은 설정에 따라 발생시킨 쪽이)",
    telegram=_T.PAYLOAD,
    notify_when=_order_needs_attention,
    # 거부되는 취소를 kill·보호 청산이 되풀이하면 `needs_operator`가 내려갔다 다시 선다(5.10절).
    throttle_s=600,
    throttle_fields=("order_id", "state", "needs_operator"),
)
class OrderUpdated(EventPayload):
    order_id: int = Field(gt=0)
    state: OrderState
    state_reason: str | None = None
    filled_qty: Qty
    canceled_qty: Qty
    needs_operator: bool


@_event(
    "order.unknown",
    _S.ERROR,
    "주문 결과를 알 수 없다. 재전송하지 않고 조회로 해소한다",
    telegram=_T.ALWAYS,
)
class OrderUnknown(EventPayload):
    order_id: int = Field(gt=0)
    symbol: Symbol
    delivery: Delivery


@_event("order.resolved", _S.NOTICE, "UNKNOWN 주문이 해소됐다", telegram=_T.ALWAYS)
class OrderResolved(EventPayload):
    order_id: int = Field(gt=0)
    attribution: OrderAttribution | None
    state: OrderState


# =========================================================================== fill·position·account


def _fill_has_quantity(payload: "FillRecorded") -> bool:
    return payload.qty > 0


@_event(
    "fill.recorded",
    _S.NOTICE,
    "체결을 기록했다(수량이 있는 체결만 알림. 금액·비용 보정 행은 수량이 0이다)",
    telegram=_T.PAYLOAD,
    notify_when=_fill_has_quantity,
)
class FillRecorded(EventPayload):
    fill_id: int = Field(gt=0)
    order_id: int = Field(gt=0)
    symbol: Symbol
    side: Side
    qty: Qty
    price: Price | None
    cum_qty_after: Qty
    source: FillSource


@_event("position.updated", _S.INFO, "포지션이 바뀌었다")
class PositionUpdated(EventPayload):
    symbol: Symbol
    position_id: NonEmptyStr
    qty: Qty
    avg_cost: Ratio


@_event("position.plan_updated", _S.INFO, "보호 계획이 바뀌었다")
class PlanUpdated(EventPayload):
    position_id: NonEmptyStr
    symbol: Symbol
    state: PlanState
    stop_price: Price
    stop_kind: StopKind
    tp_price: Price | None
    plan_version: int = Field(ge=1)


@_event("account.updated", _S.DEBUG, "계좌 스냅샷을 새로 저장했다")
class AccountUpdated(EventPayload):
    snapshot_id: int = Field(gt=0)
    equity_krw: Krw
    orderable_krw: Krw
    broker_as_of: UtcDateTime


# =========================================================================== reconcile


def _reconcile_needs_attention(payload: "ReconcileFinished") -> bool:
    return payload.outcome in (ReconcileOutcome.BLOCKING, ReconcileOutcome.FAILED)


@_event(
    "reconcile.finished",
    _S.INFO,
    "대사가 끝났다(BLOCKING·FAILED만 알림)",
    telegram=_T.PAYLOAD,
    notify_when=_reconcile_needs_attention,
)
class ReconcileFinished(EventPayload):
    reconcile_id: int = Field(gt=0)
    scope: ReconcileScope
    trigger: ReconcileTrigger
    outcome: ReconcileOutcome
    diffs: int = Field(ge=0)


def _diff_is_blocking(payload: "DiffFound") -> bool:
    return payload.severity is DiffSeverity.BLOCKING


@_event(
    "reconcile.diff_found",
    _S.WARNING,
    "원장과 브로커의 차이를 발견했다(blocking만 알림)",
    telegram=_T.PAYLOAD,
    notify_when=_diff_is_blocking,
)
class DiffFound(EventPayload):
    diff_id: int = Field(gt=0)
    code: DiffCode
    severity: DiffSeverity
    symbol: Symbol | None = None
    action: DiffAction | None = None


# =========================================================================== broker


@_event("broker.auth_failed", _S.ERROR, "브로커 인증에 실패했다", telegram=_T.ALWAYS)
class BrokerAuthFailed(EventPayload):
    code: str | None
    fatal: bool
    latched: bool


@_event(
    "broker.rate_limited",
    _S.WARNING,
    "서버가 유량 한도로 거절했다(10분에 한 번 알림)",
    telegram=_T.ALWAYS,
    throttle_s=600,
)
class BrokerRateLimitedEvent(EventPayload):
    api_id: NonEmptyStr
    learned_n: int | None  # 학습한 한도(초당 건수). 모르면 None
    lane: CallLane


@_event(
    "broker.call_failed",
    _S.WARNING,
    "브로커 호출이 연속으로 실패했다(차단기가 열릴 때 발생시킨 쪽이 알림을 표시)",
    telegram=_T.EMITTER,
)
class BrokerCallFailed(EventPayload):
    api_id: NonEmptyStr
    error_kind: NonEmptyStr
    consecutive: int = Field(ge=1)


@_event(
    "broker.account_mismatch",
    _S.CRITICAL,
    "연결된 계좌가 이 원장의 계좌와 다르다",
    telegram=_T.ALWAYS,
)
class BrokerAccountMismatch(EventPayload):
    expected_fp: NonEmptyStr
    observed_fp: NonEmptyStr


def _drift_is_breaking(payload: "BrokerWireDrift") -> bool:
    return len(payload.missing_keys) > 0


@_event(
    "broker.wire_drift",
    _S.WARNING,
    "응답 모양이 가정과 다르다(필수 키가 없을 때만 알림)",
    telegram=_T.PAYLOAD,
    notify_when=_drift_is_breaking,
)
class BrokerWireDrift(EventPayload):
    api_id: NonEmptyStr
    missing_keys: tuple[str, ...]
    unexpected_keys: tuple[str, ...]


def _stream_suspended(payload: "BrokerStreamState") -> bool:
    return payload.to_state is WsState.SUSPENDED


@_event(
    "broker.stream_state",
    _S.INFO,
    "실시간 연결 상태가 바뀌었다(SUSPENDED는 항상, 60초 이상 끊김은 발생시킨 쪽이 알림을 표시)",
    telegram=_T.PAYLOAD,
    notify_when=_stream_suspended,
)
class BrokerStreamState(EventPayload):
    from_state: WsState = Field(alias="from")
    to_state: WsState = Field(alias="to")
    reason: ShortText | None = None


# =========================================================================== security·notify·report


def _login_failed(payload: "DashboardLogin") -> bool:
    return not payload.ok


@_event(
    "security.dashboard_login",
    _S.INFO,
    "대시보드 로그인 시도(실패만 알림)",
    telegram=_T.PAYLOAD,
    notify_when=_login_failed,
)
class DashboardLogin(EventPayload):
    username: ShortText
    ok: bool
    ip: ShortText | None


@_event(
    "security.dashboard_lockout",
    _S.WARNING,
    "로그인 실패가 반복돼 그 주소를 잠갔다",
    telegram=_T.ALWAYS,
)
class DashboardLockout(EventPayload):
    ip: ShortText
    until: UtcDateTime


@_event("notify.dropped", _S.WARNING, "보내지 못한 알림을 버렸다")
class NotifyDropped(EventPayload):
    kind: NonEmptyStr
    count: int = Field(ge=1)
    reason: ShortText


@_event(
    "report.daily_published",
    _S.NOTICE,
    "일일 리포트를 만들었다(일일 요약 알림)",
    telegram=_T.ALWAYS,
)
class DailyPublished(EventPayload):
    trade_date: date


@_event("report.export_finished", _S.INFO, "내보내기가 끝났다")
class ExportFinished(EventPayload):
    artifact_ids: tuple[int, ...]
    out_dir: NonEmptyStr


@_event("conformance.finished", _S.INFO, "적합성 탐침이 끝났다")
class ConformanceFinished(EventPayload):
    conformance_id: int = Field(gt=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)


# =========================================================================== 카탈로그와 봉투

EVENT_CATALOGUE: Final[Mapping[str, EventSpec]] = MappingProxyType(_REGISTRY)
TOPICS: Final = frozenset(spec.topic for spec in _REGISTRY.values())


class NewEvent(Value):
    """추가할 이벤트. 상태를 바꾼 쪽이 같은 트랜잭션에서 만든다.

    Attributes:
        payload: 카탈로그에 등록된 payload 모델의 인스턴스. 타입은 여기서 정해진다.
        summary_ko: 사람이 읽는 한 줄(대시보드 타임라인과 알림 제목).
        subject: 주 대상의 id(주문 id, 의도 id, 종목 등).
        correlation: `run_id`, `intent_id`, `command:<id>` 중 하나. 한 흐름을 잇는 실이다.
        severity: 기본 심각도를 덮어쓸 때만.
        notify: Telegram 규칙이 EMITTER·PAYLOAD인 이벤트를 알림으로 보내라는 표시.
    """

    payload: EventPayload
    summary_ko: ShortText
    subject: str | None = None
    symbol: Symbol | None = None
    correlation: str | None = None
    trade_date: date | None = None
    severity: Severity | None = None
    notify: bool = False

    @property
    def type(self) -> str:
        return spec_of(self.payload).type


class EventRecord(Value):
    """저장된 이벤트. `id`는 커밋 순서이며 SSE 커서로 쓴다."""

    id: int = Field(ge=0)  # 0 = 아직 삽입 전
    ts: UtcDateTime
    type: NonEmptyStr  # `<topic>.<verb>`
    topic: NonEmptyStr
    v: int = Field(ge=1)
    severity: Severity
    subject: str | None = None
    symbol: Symbol | None = None
    correlation: str | None = None
    trade_date: date | None = None
    summary_ko: ShortText
    payload: JsonObject

    def typed_payload(self) -> EventPayload:
        """payload를 카탈로그의 모델로 되살린다. 모르는 타입·맞지 않는 모양은 ContractError."""
        return parse_payload(self.type, self.payload)


def event_spec(event_type: str) -> EventSpec:
    """타입 문자열 → 명세. 카탈로그에 없으면 ContractError."""
    try:
        return _REGISTRY[event_type]
    except KeyError:
        raise ContractError(f"카탈로그에 없는 이벤트 타입: {event_type}") from None


def spec_of(payload: EventPayload) -> EventSpec:
    """payload 인스턴스 → 명세. 등록되지 않은 모델이면 ContractError."""
    try:
        return _BY_MODEL[type(payload)]
    except KeyError:
        raise ContractError(
            f"카탈로그에 등록되지 않은 payload 모델: {type(payload).__name__}"
        ) from None


def dump_payload(payload: EventPayload) -> JsonObject:
    """payload → 저장용 JSON-plain dict(별칭 기준). 4 KB를 넘으면 ContractError."""
    spec_of(payload)
    encoded = payload.model_dump_json(by_alias=True)
    if len(encoded.encode()) >= EVENT_PAYLOAD_MAX_BYTES:
        raise ContractError(f"이벤트 payload가 너무 크다: {payload.EVENT_TYPE}")
    data: JsonObject = payload.model_dump(mode="json", by_alias=True)
    return data


def parse_payload(event_type: str, data: Mapping[str, object]) -> EventPayload:
    """저장된 dict → payload 모델. 모양이 맞지 않으면 ContractError."""
    spec = event_spec(event_type)
    try:
        return spec.payload_model.model_validate(dict(data))
    except ValidationError as exc:
        raise ContractError(
            f"이벤트 payload가 카탈로그와 맞지 않는다: {event_type} ({exc.error_count()}건)"
        ) from None


def to_record(event: NewEvent, *, event_id: int, ts: datetime) -> EventRecord:
    """NewEvent → 저장할 봉투. EventWriter만 부른다(`event_id=0`으로 만들어 삽입 뒤 채운다)."""
    spec = spec_of(event.payload)
    return EventRecord(
        id=event_id,
        ts=ts,
        type=spec.type,
        topic=spec.topic,
        v=spec.v,
        severity=event.severity or spec.severity,
        subject=event.subject,
        symbol=event.symbol,
        correlation=event.correlation,
        trade_date=event.trade_date,
        summary_ko=event.summary_ko,
        payload=dump_payload(event.payload),
    )


def should_notify(event: NewEvent) -> bool:
    """이 이벤트를 Telegram outbox에 넣어야 하는가(카탈로그 규칙의 유일한 해석)."""
    spec = spec_of(event.payload)
    if spec.telegram is TelegramRule.NEVER:
        return False
    if spec.telegram is TelegramRule.ALWAYS:
        return True
    if spec.telegram is TelegramRule.PAYLOAD and spec.notify_when is not None:
        return event.notify or spec.notify_when(event.payload)
    return event.notify


def notification_dedupe_key(record: EventRecord) -> str:
    """이벤트 알림의 dedupe 키. 간격 제한이 있으면 같은 구간의 알림이 같은 키를 갖는다."""
    spec = event_spec(record.type)
    if spec.throttle_s is None:
        return f"evt:{record.id}"
    if spec.throttle_s >= _DAY_S:
        # 하루 단위 제한은 UTC 경계가 아니라 KST 날짜로 가른다(09:00 KST에 끊기지 않게).
        bucket = trade_date_of(record.ts).isoformat()
    else:
        bucket = str(int(record.ts.timestamp()) // spec.throttle_s)
    parts = [str(record.payload.get(name)) for name in spec.throttle_fields]
    return ":".join(["evt", record.type, *parts, bucket])


def describe_events() -> list[JsonObject]:
    """카탈로그 전체의 설명(타입·심각도·알림 규칙·payload JSON 스키마). API 문서용."""
    described: list[JsonObject] = []
    for spec in sorted(_REGISTRY.values(), key=lambda item: item.type):
        schema: JsonObject = spec.payload_model.model_json_schema(by_alias=True)
        described.append(
            {
                "type": spec.type,
                "topic": spec.topic,
                "v": spec.v,
                "severity": spec.severity.value,
                "telegram": spec.telegram.value,
                "throttle_s": spec.throttle_s,
                "description_ko": spec.description_ko,
                "payload_schema": schema,
            }
        )
    return described

"""명령 카탈로그(6.8절). 운영자의 모든 조작은 원장의 `commands` 행을 거친다.

api·Telegram·CLI는 명령을 **삽입만** 하고, trader의 디스패처가 청구해 실행한다. 그래서 명령의
모양(payload·결과), 우선순위, 수명, 허용 출처를 여기 한 곳에서 정한다.

원칙: 위험을 줄이는 명령은 오래 살고(TTL 김, 재시작 후 재실행), 위험을 늘리는 명령은 빨리 죽는다.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from types import MappingProxyType
from typing import ClassVar, Final, Protocol, Self

from pydantic import Field, ValidationError, model_validator

from kiwoom_agent.core.enums import (
    ApprovalStatus,
    ApprovalVerdict,
    BlockScope,
    CancelScope,
    CommandErrorCode,
    CommandSource,
    ConfirmLevel,
    DayKind,
    DiffResolveAction,
    ExitUrgency,
    FlattenScope,
    IntentState,
    JobId,
    JobRunStatus,
    OrderActionState,
    OrderState,
    ReconcileOutcome,
    ReconcileScope,
    ResolveAction,
    StateReason,
    TradingState,
)
from kiwoom_agent.core.errors import CommandRejected, ContractError
from kiwoom_agent.core.model import (
    HhMm,
    JsonObject,
    JsonPlain,
    NonEmptyStr,
    ShortText,
    Symbol,
    Value,
)
from kiwoom_agent.core.models_market import MarketDay
from kiwoom_agent.core.models_ops import NewCommand
from kiwoom_agent.core.money import QtyPos

_ALL: Final = frozenset(CommandSource)
_OPERATOR: Final = frozenset({CommandSource.DASHBOARD, CommandSource.CLI})
_OPERATOR_TG: Final = frozenset(
    {CommandSource.DASHBOARD, CommandSource.TELEGRAM, CommandSource.CLI}
)

# `scheduler.run_job`으로 수동 실행할 수 있는 작업(그 밖은 시각에 묶여 있어 수동 실행이 위험하다).
MANUAL_JOB_IDS: Final = frozenset(
    {JobId.PLAN_DAY, JobId.PRE_MARKET, JobId.EOD_REPORT, JobId.MAINTENANCE_DAILY}
)


class CommandPayload(Value):
    """명령 payload의 기반. 하위 클래스는 `@_command`로 카탈로그에 등록된다."""

    COMMAND_TYPE: ClassVar[str] = ""


class CommandResult(Value):
    """명령 결과의 기반."""


class Empty(CommandPayload):
    """payload가 없는 명령용."""


# `type`이라는 필드가 있는 dataclass 본문에서는 내장 `type[...]`을 쓸 수 없어 별칭을 둔다.
_PayloadModel = type[CommandPayload]
_ResultModel = type[CommandResult]


@dataclass(frozen=True, slots=True)
class CommandSpec:
    """명령 타입 하나의 명세."""

    type: str
    payload_model: _PayloadModel
    result_model: _ResultModel
    priority: int  # 0이 가장 급함
    ttl_s: int  # 이 시간 안에 청구되지 않으면 expired
    timeout_s: int | None  # 처리기 제한 시간. None이면 설정값(일반·장시간)을 쓴다
    sources: frozenset[CommandSource]
    confirm: ConfirmLevel
    long_running: bool
    rerun_on_restart: bool  # 실행 중에 죽었으면 재시작 뒤 다시 실행한다(멱등한 안전 명령만)
    restricted_ok: bool  # 제한 모드(브로커·원장 이상)에서도 청구한다
    risk_increasing: bool  # trader가 stale이면 api가 받지 않는다(503)
    description_ko: str


_REGISTRY: dict[str, CommandSpec] = {}


class _Register(Protocol):
    def __call__[P: CommandPayload](self, model: type[P], /) -> type[P]: ...


def _command(
    command_type: str,
    result_model: type[CommandResult],
    description_ko: str,
    *,
    priority: int,
    ttl_s: int,
    sources: frozenset[CommandSource],
    confirm: ConfirmLevel = ConfirmLevel.NONE,
    timeout_s: int | None = None,
    long_running: bool = False,
    rerun_on_restart: bool = False,
    restricted_ok: bool = False,
    risk_increasing: bool = False,
) -> _Register:
    def register[P: CommandPayload](model: type[P], /) -> type[P]:
        if command_type in _REGISTRY:
            raise RuntimeError(f"명령 타입이 중복 등록됐다: {command_type}")
        model.COMMAND_TYPE = command_type
        _REGISTRY[command_type] = CommandSpec(
            type=command_type,
            payload_model=model,
            result_model=result_model,
            priority=priority,
            ttl_s=ttl_s,
            timeout_s=timeout_s,
            sources=sources,
            confirm=confirm,
            long_running=long_running,
            rerun_on_restart=rerun_on_restart,
            restricted_ok=restricted_ok,
            risk_increasing=risk_increasing,
            description_ko=description_ko,
        )
        return model

    return register


# =========================================================================== 결과 모델


class StateResult(CommandResult):
    state: TradingState


class KillResult(CommandResult):
    state: TradingState
    cancel_requested: int = Field(ge=0)
    cancel_confirmed: int = Field(ge=0)
    cancel_pending: int = Field(default=0, ge=0)  # 요청했지만 기한까지 확인되지 않은 취소
    orders_left: int = Field(default=0, ge=0)  # 돌려주는 시점에 원장에 살아 있는 주문 전부
    # 지금은 취소를 보낼 수 없어 미뤘다(주문 경로 미준비, permits_cancel 거짓). 되는 대로 다시 한다
    deferred: bool = False


class IntentIdsResult(CommandResult):
    intent_ids: tuple[str, ...]
    # 종목 → 청산 주문을 내지 못한 사유 코드. 비어 있어야 대상 전부를 처리한 것이다
    skipped: dict[str, str] = Field(default_factory=dict)


class CancelResult(CommandResult):
    action_state: OrderActionState


class CancelAllResult(CommandResult):
    requested: int = Field(ge=0)
    confirmed: int = Field(ge=0)


class ManualExitResult(CommandResult):
    intent_id: NonEmptyStr
    state: IntentState


class ResolveUnknownResult(CommandResult):
    order_state: OrderState


class ApprovalDecideResult(CommandResult):
    status: ApprovalStatus


class RunNowResult(CommandResult):
    run_id: NonEmptyStr


class SettingsSetResult(CommandResult):
    key: NonEmptyStr
    old: JsonPlain
    new: JsonPlain


class CalendarSetDayResult(CommandResult):
    date: date


class SymbolBlockResult(CommandResult):
    active: bool


class ReconcileRunResult(CommandResult):
    outcome: ReconcileOutcome
    diffs: int = Field(ge=0)


class ResolveDiffResult(CommandResult):
    resolved: bool


class RunJobResult(CommandResult):
    run_key: NonEmptyStr
    status: JobRunStatus


class ExportResult(CommandResult):
    artifact_ids: tuple[int, ...]


class BackupResult(CommandResult):
    artifact_id: int


class NotifyTestResult(CommandResult):
    notification_id: int


# =========================================================================== trading


@_command(
    "trading.kill",
    KillResult,
    "즉시 KILLED. 열린 의도 취소·승인 거부, 전 주문 취소 절차",
    priority=0,
    ttl_s=86400,
    sources=_ALL,
    confirm=ConfirmLevel.CONFIRM,
    timeout_s=90,
    rerun_on_restart=True,
    restricted_ok=True,
)
class TradingKill(CommandPayload):
    reason_text: ShortText | None = None


@_command(
    "trading.pause",
    StateResult,
    "PAUSED(operator). 대기 중 진입 의도 취소",
    priority=0,
    ttl_s=86400,
    sources=_ALL,
    rerun_on_restart=True,
    restricted_ok=True,
)
class TradingPause(CommandPayload):
    reason_text: ShortText | None = None


@_command(
    "trading.resume",
    StateResult,
    "PAUSED → RUNNING. 전제: 브로커 세션 정상, 계좌 일치, 새로 돌린 FULL 대사가 CLEAN/HEALED",
    priority=1,
    ttl_s=30,
    sources=_OPERATOR_TG,
    confirm=ConfirmLevel.TYPE_PROFILE,
    timeout_s=120,
    risk_increasing=True,
)
class TradingResume(CommandPayload):
    expect_version: int = Field(ge=1)


@_command(
    "trading.reset",
    StateResult,
    "HALTED/KILLED → PAUSED. 운영자가 사유를 하나씩 확인한다",
    priority=1,
    ttl_s=30,
    sources=_OPERATOR,
    confirm=ConfirmLevel.TYPE_PROFILE,
    risk_increasing=True,
)
class TradingReset(CommandPayload):
    expect_version: int = Field(ge=1)
    ack_reasons: tuple[StateReason, ...]


@_command(
    "trading.flatten",
    IntentIdsResult,
    "보유 전부(또는 한 종목)에 EXIT_MANUAL 의도 생성. KILLED에서는 거부",
    priority=1,
    ttl_s=60,
    sources=_OPERATOR_TG,
    confirm=ConfirmLevel.CONFIRM,
)
class TradingFlatten(CommandPayload):
    scope: FlattenScope
    symbol: Symbol | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.scope is FlattenScope.SYMBOL) != (self.symbol is not None):
            raise ValueError("symbol은 scope=symbol일 때만, 그리고 반드시 있어야 한다")
        return self


# =========================================================================== order


@_command(
    "order.cancel",
    CancelResult,
    "한 주문 취소(OPERATOR)",
    priority=2,
    ttl_s=120,
    sources=_OPERATOR,
    confirm=ConfirmLevel.CONFIRM,
)
class OrderCancel(CommandPayload):
    order_id: int = Field(gt=0)


@_command(
    "order.cancel_all",
    CancelAllResult,
    "일괄 취소",
    priority=1,
    ttl_s=120,
    sources=_ALL,
    confirm=ConfirmLevel.CONFIRM,
    timeout_s=90,
)
class OrderCancelAll(CommandPayload):
    scope: CancelScope


@_command(
    "order.manual_exit",
    ManualExitResult,
    "EXIT_MANUAL 의도 생성. TRADING_MANUAL_ORDERS_ENABLED 필요. 수동 매수는 없다",
    priority=2,
    ttl_s=60,
    sources=_OPERATOR,
    confirm=ConfirmLevel.CONFIRM,
)
class OrderManualExit(CommandPayload):
    symbol: Symbol
    qty: QtyPos | None = None  # None = 매도 가능 전량
    urgency: ExitUrgency = ExitUrgency.NORMAL


@_command(
    "order.resolve_unknown",
    ResolveUnknownResult,
    "needs_operator 주문의 수동 해소",
    priority=2,
    ttl_s=300,
    sources=_OPERATOR,
    confirm=ConfirmLevel.CONFIRM,
)
class OrderResolveUnknown(CommandPayload):
    order_id: int = Field(gt=0)
    action: ResolveAction
    broker_order_no: str | None = None  # adopt에서 후보가 여럿일 때 고른 주문번호

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.action is ResolveAction.DECLARE_ABSENT and self.broker_order_no is not None:
            raise ValueError("declare_absent에는 주문번호를 주지 않는다")
        return self


# =========================================================================== approval·agent·설정


@_command(
    "approval.decide",
    ApprovalDecideResult,
    "승인 CAS. 이미 닫혔으면 precondition_failed와 현재 상태",
    priority=1,
    ttl_s=120,
    sources=frozenset({CommandSource.DASHBOARD, CommandSource.TELEGRAM}),
)
class ApprovalDecide(CommandPayload):
    approval_id: str | None = None
    approval_no: int | None = Field(default=None, gt=0)
    nonce: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}$")
    verdict: ApprovalVerdict
    note: ShortText | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        by_id = self.approval_id is not None
        by_no = self.approval_no is not None and self.nonce is not None
        partial_no = (self.approval_no is None) != (self.nonce is None)
        if partial_no or by_id == by_no:
            raise ValueError("approval_id 하나만, 또는 (approval_no, nonce) 쌍만 준다")
        return self


@_command(
    "agent.run_now",
    RunNowResult,
    "수동 사이클 1회(kind=manual). 접속매매 구간에서만",
    priority=3,
    ttl_s=60,
    sources=_OPERATOR,
    risk_increasing=True,
)
class AgentRunNow(Empty):
    """수동 사이클 요청(payload 없음)."""


@_command(
    "settings.set",
    SettingsSetResult,
    "런타임 설정 변경. 화이트리스트 키만, prod는 조이는 방향만",
    priority=3,
    ttl_s=60,
    sources=_OPERATOR,
    confirm=ConfirmLevel.CONFIRM,
    risk_increasing=True,
)
class SettingsSet(CommandPayload):
    key: NonEmptyStr
    value: JsonPlain
    expect_version: int = Field(ge=0)  # 0 = 아직 런타임 값이 없음


@_command(
    "calendar.set_day",
    CalendarSetDayResult,
    "캘린더 행 수정 후 그날 일정 재계획",
    priority=3,
    ttl_s=300,
    sources=_OPERATOR,
    confirm=ConfirmLevel.CONFIRM,
)
class CalendarSetDay(CommandPayload):
    date: date
    is_open: bool
    kind: DayKind
    open_time: HhMm | None = None
    close_time: HhMm | None = None
    note: ShortText | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        self.to_market_day()
        return self

    def to_market_day(self) -> MarketDay:
        """캘린더 행으로 바꾼다. 모순된 조합은 MarketDay의 검증이 거부한다."""
        return MarketDay(
            date=self.date,
            is_open=self.is_open,
            kind=self.kind,
            open_time=self.open_time,
            close_time=self.close_time,
            note=self.note,
        )


class SymbolBlockPayload(CommandPayload):
    symbol: Symbol
    scope: BlockScope = BlockScope.ALL
    note: ShortText | None = None


@_command(
    "symbol.block",
    SymbolBlockResult,
    "운영자 종목 차단",
    priority=2,
    ttl_s=300,
    sources=_OPERATOR_TG,
)
class SymbolBlockCmd(SymbolBlockPayload):
    """종목 차단 요청."""


@_command(
    "symbol.unblock",
    SymbolBlockResult,
    "운영자 종목 차단 해제(OPERATOR 사유만 풀 수 있다)",
    priority=2,
    ttl_s=300,
    sources=_OPERATOR_TG,
)
class SymbolUnblockCmd(SymbolBlockPayload):
    """종목 차단 해제 요청."""


# =========================================================================== reconcile·일정·운영


@_command(
    "reconcile.run",
    ReconcileRunResult,
    "즉시 대사",
    priority=2,
    ttl_s=120,
    sources=_ALL,
    timeout_s=120,
)
class ReconcileRunCmd(CommandPayload):
    scope: ReconcileScope = ReconcileScope.FULL


@_command(
    "reconcile.resolve_diff",
    ResolveDiffResult,
    "차단성 차이를 운영자가 정리",
    priority=3,
    ttl_s=300,
    sources=_OPERATOR,
    confirm=ConfirmLevel.CONFIRM,
)
class ReconcileResolveDiff(CommandPayload):
    diff_id: int = Field(gt=0)
    action: DiffResolveAction
    note: ShortText | None = None


@_command(
    "scheduler.run_job",
    RunJobResult,
    "일정 작업 수동 실행(plan_day, pre_market, eod_report, maintenance_daily만)",
    priority=3,
    ttl_s=60,
    sources=_OPERATOR,
)
class SchedulerRunJob(CommandPayload):
    job_id: JobId

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.job_id not in MANUAL_JOB_IDS:
            raise ValueError("수동으로 실행할 수 없는 작업이다")
        return self


@_command(
    "report.export",
    ExportResult,
    "기간 내보내기(Markdown + CSV)",
    priority=5,
    ttl_s=600,
    sources=_OPERATOR,
    long_running=True,
)
class ReportExport(CommandPayload):
    date_from: date
    date_to: date

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.date_to < self.date_from:
            raise ValueError("기간이 뒤집혔다")
        return self


@_command(
    "backup.run",
    BackupResult,
    "즉시 백업",
    priority=5,
    ttl_s=600,
    sources=_OPERATOR,
    long_running=True,
)
class BackupRun(Empty):
    """즉시 백업 요청(payload 없음)."""


@_command(
    "notify.test",
    NotifyTestResult,
    "Telegram 시험 메시지",
    priority=5,
    ttl_s=60,
    sources=_OPERATOR,
    restricted_ok=True,
)
class NotifyTest(Empty):
    """시험 알림 요청(payload 없음)."""


# =========================================================================== 카탈로그와 함수

COMMAND_CATALOGUE: Final[Mapping[str, CommandSpec]] = MappingProxyType(_REGISTRY)

RESTRICTED_COMMAND_TYPES: Final = frozenset(
    spec.type for spec in _REGISTRY.values() if spec.restricted_ok
)
RISK_INCREASING_COMMAND_TYPES: Final = frozenset(
    spec.type for spec in _REGISTRY.values() if spec.risk_increasing
)
RERUN_ON_RESTART_TYPES: Final = frozenset(
    spec.type for spec in _REGISTRY.values() if spec.rerun_on_restart
)


def command_spec(command_type: str) -> CommandSpec:
    """타입 문자열 → 명세. 카탈로그에 없으면 `CommandRejected(unknown_type)`."""
    try:
        return _REGISTRY[command_type]
    except KeyError:
        raise CommandRejected(
            CommandErrorCode.UNKNOWN_TYPE, f"알 수 없는 명령입니다: {command_type}"
        ) from None


def command_type_of(payload: CommandPayload) -> str:
    """payload 인스턴스 → 명령 타입."""
    if not payload.COMMAND_TYPE or payload.COMMAND_TYPE not in _REGISTRY:
        raise ContractError(f"카탈로그에 등록되지 않은 명령 payload: {type(payload).__name__}")
    return payload.COMMAND_TYPE


def parse_command_payload(command_type: str, data: Mapping[str, object]) -> CommandPayload:
    """저장된·요청받은 dict → payload 모델. 실패는 `CommandRejected(invalid_payload)`."""
    spec = command_spec(command_type)
    try:
        return spec.payload_model.model_validate(dict(data))
    except ValidationError as exc:
        # 값은 싣지 않고 어느 필드가 틀렸는지만 알린다.
        fields = sorted(
            {".".join(str(part) for part in err["loc"]) or "payload" for err in exc.errors()}
        )
        raise CommandRejected(
            CommandErrorCode.INVALID_PAYLOAD,
            "명령 내용이 올바르지 않습니다: " + ", ".join(fields),
            detail={"fields": fields},
        ) from None


def parse_command_result(command_type: str, data: Mapping[str, object]) -> CommandResult:
    """저장된 결과 dict → 결과 모델. 모양이 맞지 않으면 ContractError."""
    spec = command_spec(command_type)
    try:
        return spec.result_model.model_validate(dict(data))
    except ValidationError as exc:
        raise ContractError(
            f"명령 결과가 카탈로그와 맞지 않는다: {command_type} ({exc.error_count()}건)"
        ) from None


def dump_command_payload(payload: CommandPayload) -> JsonObject:
    data: JsonObject = payload.model_dump(mode="json")
    return data


def dump_command_result(command_type: str, result: CommandResult) -> JsonObject:
    """결과 → 저장용 dict. 그 명령의 결과 모델이 아니면 ContractError."""
    spec = command_spec(command_type)
    if not isinstance(result, spec.result_model):
        raise ContractError(f"명령 결과 모델이 다르다: {command_type}")
    data: JsonObject = result.model_dump(mode="json")
    return data


def new_command(
    payload: CommandPayload,
    *,
    source: CommandSource,
    actor: str,
    idempotency_key: str,
    wall_now: datetime,
) -> NewCommand:
    """검증된 payload로 삽입할 명령을 만든다. 우선순위와 만료는 카탈로그가 정한다.

    Raises:
        CommandRejected(disabled): 그 출처에서는 쓸 수 없는 명령.
    """
    spec = command_spec(command_type_of(payload))
    if source not in spec.sources:
        raise CommandRejected(
            CommandErrorCode.DISABLED, f"{source.value}에서는 쓸 수 없는 명령입니다: {spec.type}"
        )
    return NewCommand(
        type=spec.type,
        payload=dump_command_payload(payload),
        priority=spec.priority,
        source=source,
        actor=actor,
        idempotency_key=idempotency_key,
        created_at=wall_now,
        expires_at=wall_now + timedelta(seconds=spec.ttl_s),
    )


def describe_commands() -> list[JsonObject]:
    """카탈로그 전체의 설명(우선순위·수명·출처·확인 수준·payload와 결과의 JSON 스키마)."""
    described: list[JsonObject] = []
    for spec in sorted(_REGISTRY.values(), key=lambda item: item.type):
        payload_schema: JsonObject = spec.payload_model.model_json_schema()
        result_schema: JsonObject = spec.result_model.model_json_schema()
        sources: list[JsonPlain] = [*sorted(source.value for source in spec.sources)]
        described.append(
            {
                "type": spec.type,
                "priority": spec.priority,
                "ttl_s": spec.ttl_s,
                "timeout_s": spec.timeout_s,
                "sources": sources,
                "confirm": spec.confirm.value,
                "long_running": spec.long_running,
                "rerun_on_restart": spec.rerun_on_restart,
                "restricted_ok": spec.restricted_ok,
                "risk_increasing": spec.risk_increasing,
                "description_ko": spec.description_ko,
                "payload_schema": payload_schema,
                "result_schema": result_schema,
            }
        )
    return described

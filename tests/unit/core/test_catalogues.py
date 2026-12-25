"""이벤트·명령 카탈로그(6.7절, 6.8절)의 왕복과 스냅샷.

- 왕복: 카탈로그의 모든 타입에 대해 모델 → JSON → 모델이 같은 값으로 돌아온다. 저장소와 SSE,
  명령 큐가 이 경로에 기대므로 하나라도 깨지면 프로세스 사이의 대화가 끊긴다.
- 스냅샷: 타입 목록, 규칙(심각도·알림·우선순위·수명), payload 필드 서명을 이 파일에 적어 둔
  값과 비교한다. 계약을 바꾸면 반드시 이 파일도 함께 바꾸게 된다.
"""

import json
import re
import types
import typing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

import pytest
from pydantic import AwareDatetime, BaseModel, ValidationError

from kiwoom_agent.core import commands, events
from kiwoom_agent.core.about import EVENT_PAYLOAD_MAX_BYTES
from kiwoom_agent.core.commands import COMMAND_CATALOGUE, CommandSpec
from kiwoom_agent.core.enums import (
    ApprovalVerdict,
    CommandErrorCode,
    CommandSource,
    ConfirmLevel,
    DayKind,
    DiffSeverity,
    FlattenScope,
    JobId,
    JobRunStatus,
    OrderState,
    ReconcileOutcome,
    ResolveAction,
    ResourceKind,
    Severity,
    TelegramRule,
    TradingState,
    WsState,
)
from kiwoom_agent.core.errors import CommandRejected, ContractError
from kiwoom_agent.core.events import EVENT_CATALOGUE, EventPayload, EventRecord, EventSpec, NewEvent

T0 = datetime(2026, 12, 23, 0, 30, tzinfo=UTC)
D0 = date(2026, 12, 23)

# --------------------------------------------------------------------------- 스냅샷

EVENT_RULES: dict[str, str] = {
    "system.trader_starting": "info never",
    "system.trader_started": "notice always",
    "system.trader_stopping": "info never",
    "system.trader_stopped": "notice always",
    "system.unclean_shutdown_detected": "warning always",
    "system.component_status": "info emitter",
    "system.resource_warning": "warning always throttle=600:kind",
    "system.config_warning": "warning always throttle=86400:code",
    "system.maintenance_finished": "info never",
    "system.sim_finished": "info never",
    "trading.state_changed": "notice always",
    "trading.settings_changed": "notice always",
    "trading.canary_promoted": "notice always",
    "command.started": "info never",
    "command.finished": "info never",
    "scheduler.plan_published": "info never",
    "scheduler.job_finished": "info payload",
    "market.session_changed": "info never",
    "market.open_confirmed": "info never",
    "market.open_unconfirmed": "warning always",
    "market.calendar_changed": "notice always",
    "market.symbol_status": "info never",
    "market.watch_plan_applied": "info never",
    "agent.run_started": "info never",
    "agent.run_finished": "info never",
    "agent.decision_recorded": "info never",
    "agent.model_fallback": "warning emitter",
    "risk.verdict_recorded": "info never",
    "risk.limit_breached": "error always",
    "risk.symbol_block_changed": "warning always",
    "risk.protective_exit": "notice always",
    "approval.requested": "notice always",
    "approval.decided": "notice always",
    "approval.expired": "notice always",
    "intent.created": "info never",
    "intent.updated": "info never",
    "order.created": "info never",
    "order.updated": "info payload throttle=600:order_id,state,needs_operator",
    "order.unknown": "error always",
    "order.resolved": "notice always",
    "fill.recorded": "notice payload",
    "position.updated": "info never",
    "position.plan_updated": "info never",
    "account.updated": "debug never",
    "reconcile.finished": "info payload",
    "reconcile.diff_found": "warning payload",
    "broker.auth_failed": "error always",
    "broker.rate_limited": "warning always throttle=600:",
    "broker.call_failed": "warning emitter",
    "broker.account_mismatch": "critical always",
    "broker.wire_drift": "warning payload",
    "broker.stream_state": "info payload",
    "security.dashboard_login": "info payload",
    "security.dashboard_lockout": "warning always",
    "notify.dropped": "warning never",
    "report.daily_published": "notice always",
    "report.export_finished": "info never",
    "conformance.finished": "info never",
}

EVENT_FIELDS: dict[str, str] = {
    "system.trader_starting": "profile:str version:str git_sha:str instance_id:str",
    "system.trader_started": (
        "profile:str trading_state:TradingState startup_s:Decimal orders_resolved:int "
        "unknown_left:int runs_abandoned:int"
    ),
    "system.trader_stopping": "reason:str",
    "system.trader_stopped": (
        "reason:str clean:bool budget_used_s:Decimal orders_marked_unknown:int "
        "entries_canceled:int entries_left:int"
    ),
    "system.unclean_shutdown_detected": "previous_instance_id:str|None last_beat_at:datetime|None",
    "system.component_status": "component:str status:ComponentStatus detail:str|None?",
    "system.resource_warning": "kind:ResourceKind observed:Decimal limit:Decimal",
    "system.config_warning": "code:ConfigWarningCode detail:str|None?",
    "system.maintenance_finished": (
        "backup_artifact_id:int|None pruned_rows:int checkpoints_deleted:int"
    ),
    "system.sim_finished": "trade_date:date ok:bool wall_s:Decimal",
    "trading.state_changed": (
        "from:TradingState|None to:TradingState reasons:(StateReason,...) "
        "trigger:TradingTrigger|None actor:str version:int"
    ),
    "trading.settings_changed": "key:str old:JsonPlain new:JsonPlain actor:str",
    "trading.canary_promoted": "intent_ids:(str,...)",
    "command.started": "command_id:int type:str source:CommandSource actor:str",
    "command.finished": (
        "command_id:int type:str source:CommandSource actor:str status:CommandStatus "
        "error_code:CommandErrorCode|None?"
    ),
    "scheduler.plan_published": (
        "trade_date:date is_open:bool session:SessionTimes|None slot_count:int"
    ),
    "scheduler.job_finished": (
        "job_id:JobId run_key:str status:JobRunStatus skip_reason:str|None? elapsed_ms:int"
    ),
    "market.session_changed": "phase:SessionPhase trade_date:date",
    "market.open_confirmed": "at:datetime evidence:OpenEvidenceKind",
    "market.open_unconfirmed": "waited_s:int",
    "market.calendar_changed": "date:date is_open:bool kind:DayKind actor:str",
    "market.symbol_status": "symbol:str vi_hold_until:datetime|None halted:bool stale:bool",
    "market.watch_plan_applied": "registered:int dropped:int rejected:(str,...)",
    "agent.run_started": "run_id:str kind:RunKind slot:str",
    "agent.run_finished": (
        "run_id:str kind:RunKind slot:str status:RunStatus skip_reason:SkipReason|None? "
        "outcome:RunOutcome|None? n_entries:int n_exits:int elapsed_ms:int"
    ),
    "agent.decision_recorded": (
        "run_id:str decision_id:str status:DecisionRecordStatus "
        "fallback_reason:DecisionStatus|None? model_name:str n_items:int"
    ),
    "agent.model_fallback": "run_id:str status:DecisionStatus streak:int breaker_open:bool",
    "risk.verdict_recorded": (
        "intent_id:str stage:RiskStage decision:RiskDecision reason_code:str|None? symbol:str"
    ),
    "risk.limit_breached": "reason:StateReason observed:Decimal limit:Decimal",
    "risk.symbol_block_changed": "symbol:str reason:SymbolBlockReason scope:BlockScope active:bool",
    "risk.protective_exit": (
        "symbol:str position_id:str trigger:StopTrigger stop_price:int|None last_price:int|None "
        "intent_id:str"
    ),
    "approval.requested": (
        "approval_id:str approval_no:int intent_id:str symbol:str side:Side qty:int "
        "est_cost_krw:int expires_at:datetime"
    ),
    "approval.decided": "approval_id:str status:ApprovalStatus actor:str",
    "approval.expired": "approval_id:str",
    "intent.created": (
        "intent_id:str source:IntentSource purpose:IntentPurpose symbol:str side:Side qty:int "
        "state:IntentState"
    ),
    "intent.updated": (
        "intent_id:str state:IntentState result:IntentResult|None? state_reason:str|None?"
    ),
    "order.created": (
        "order_id:int intent_id:str seq:int symbol:str side:Side order_type:OrderType qty:int "
        "limit_price:int|None"
    ),
    "order.updated": (
        "order_id:int state:OrderState state_reason:str|None? filled_qty:int canceled_qty:int "
        "needs_operator:bool"
    ),
    "order.unknown": "order_id:int symbol:str delivery:Delivery",
    "order.resolved": "order_id:int attribution:OrderAttribution|None state:OrderState",
    "fill.recorded": (
        "fill_id:int order_id:int symbol:str side:Side qty:int price:int|None cum_qty_after:int "
        "source:FillSource"
    ),
    "position.updated": "symbol:str position_id:str qty:int avg_cost:Decimal",
    "position.plan_updated": (
        "position_id:str symbol:str state:PlanState stop_price:int stop_kind:StopKind "
        "tp_price:int|None plan_version:int"
    ),
    "account.updated": "snapshot_id:int equity_krw:int orderable_krw:int broker_as_of:datetime",
    "reconcile.finished": (
        "reconcile_id:int scope:ReconcileScope trigger:ReconcileTrigger outcome:ReconcileOutcome "
        "diffs:int"
    ),
    "reconcile.diff_found": (
        "diff_id:int code:DiffCode severity:DiffSeverity symbol:str|None? action:DiffAction|None?"
    ),
    "broker.auth_failed": "code:str|None fatal:bool latched:bool",
    "broker.rate_limited": "api_id:str learned_n:int|None lane:CallLane",
    "broker.call_failed": "api_id:str error_kind:str consecutive:int",
    "broker.account_mismatch": "expected_fp:str observed_fp:str",
    "broker.wire_drift": "api_id:str missing_keys:(str,...) unexpected_keys:(str,...)",
    "broker.stream_state": "from:WsState to:WsState reason:str|None?",
    "security.dashboard_login": "username:str ok:bool ip:str|None",
    "security.dashboard_lockout": "ip:str until:datetime",
    "notify.dropped": "kind:str count:int reason:str",
    "report.daily_published": "trade_date:date",
    "report.export_finished": "artifact_ids:(int,...) out_dir:str",
    "conformance.finished": "conformance_id:int passed:int failed:int",
}

COMMAND_RULES: dict[str, str] = {
    "trading.kill": (
        "p0 ttl=86400 timeout=90 src=cli,dashboard,system,telegram confirm=confirm "
        "flags=rerun_on_restart,restricted_ok"
    ),
    "trading.pause": (
        "p0 ttl=86400 timeout=None src=cli,dashboard,system,telegram confirm=none "
        "flags=rerun_on_restart,restricted_ok"
    ),
    "trading.resume": (
        "p1 ttl=30 timeout=120 src=cli,dashboard,telegram confirm=type_profile "
        "flags=risk_increasing"
    ),
    "trading.reset": (
        "p1 ttl=30 timeout=None src=cli,dashboard confirm=type_profile flags=risk_increasing"
    ),
    "trading.flatten": "p1 ttl=60 timeout=None src=cli,dashboard,telegram confirm=confirm flags=-",
    "order.cancel": "p2 ttl=120 timeout=None src=cli,dashboard confirm=confirm flags=-",
    "order.cancel_all": (
        "p1 ttl=120 timeout=90 src=cli,dashboard,system,telegram confirm=confirm flags=-"
    ),
    "order.manual_exit": "p2 ttl=60 timeout=None src=cli,dashboard confirm=confirm flags=-",
    "order.resolve_unknown": "p2 ttl=300 timeout=None src=cli,dashboard confirm=confirm flags=-",
    "approval.decide": "p1 ttl=120 timeout=None src=dashboard,telegram confirm=none flags=-",
    "agent.run_now": "p3 ttl=60 timeout=None src=cli,dashboard confirm=none flags=risk_increasing",
    "settings.set": (
        "p3 ttl=60 timeout=None src=cli,dashboard confirm=confirm flags=risk_increasing"
    ),
    "calendar.set_day": "p3 ttl=300 timeout=None src=cli,dashboard confirm=confirm flags=-",
    "symbol.block": "p2 ttl=300 timeout=None src=cli,dashboard,telegram confirm=none flags=-",
    "symbol.unblock": "p2 ttl=300 timeout=None src=cli,dashboard,telegram confirm=none flags=-",
    "reconcile.run": (
        "p2 ttl=120 timeout=120 src=cli,dashboard,system,telegram confirm=none flags=-"
    ),
    "reconcile.resolve_diff": "p3 ttl=300 timeout=None src=cli,dashboard confirm=confirm flags=-",
    "scheduler.run_job": "p3 ttl=60 timeout=None src=cli,dashboard confirm=none flags=-",
    "report.export": "p5 ttl=600 timeout=None src=cli,dashboard confirm=none flags=long_running",
    "backup.run": "p5 ttl=600 timeout=None src=cli,dashboard confirm=none flags=long_running",
    "notify.test": "p5 ttl=60 timeout=None src=cli,dashboard confirm=none flags=restricted_ok",
}

COMMAND_PAYLOADS: dict[str, str] = {
    "trading.kill": "reason_text:str|None?",
    "trading.pause": "reason_text:str|None?",
    "trading.resume": "expect_version:int",
    "trading.reset": "expect_version:int ack_reasons:(StateReason,...)",
    "trading.flatten": "scope:FlattenScope symbol:str|None?",
    "order.cancel": "order_id:int",
    "order.cancel_all": "scope:CancelScope",
    "order.manual_exit": "symbol:str qty:int|None? urgency:ExitUrgency?",
    "order.resolve_unknown": "order_id:int action:ResolveAction broker_order_no:str|None?",
    "approval.decide": (
        "approval_id:str|None? approval_no:int|None? nonce:str|None? verdict:ApprovalVerdict "
        "note:str|None?"
    ),
    "agent.run_now": "-",
    "settings.set": "key:str value:JsonPlain expect_version:int",
    "calendar.set_day": (
        "date:date is_open:bool kind:DayKind open_time:str|None? close_time:str|None? "
        "note:str|None?"
    ),
    "symbol.block": "symbol:str scope:BlockScope? note:str|None?",
    "symbol.unblock": "symbol:str scope:BlockScope? note:str|None?",
    "reconcile.run": "scope:ReconcileScope?",
    "reconcile.resolve_diff": "diff_id:int action:DiffResolveAction note:str|None?",
    "scheduler.run_job": "job_id:JobId",
    "report.export": "date_from:date date_to:date",
    "backup.run": "-",
    "notify.test": "-",
}

COMMAND_RESULTS: dict[str, str] = {
    "trading.kill": (
        "KillResult state:TradingState cancel_requested:int cancel_confirmed:int "
        "cancel_pending:int? orders_left:int? deferred:bool?"
    ),
    "trading.pause": "StateResult state:TradingState",
    "trading.resume": "StateResult state:TradingState",
    "trading.reset": "StateResult state:TradingState",
    "trading.flatten": "IntentIdsResult intent_ids:(str,...) skipped:{str:str}?",
    "order.cancel": "CancelResult action_state:OrderActionState",
    "order.cancel_all": "CancelAllResult requested:int confirmed:int",
    "order.manual_exit": "ManualExitResult intent_id:str state:IntentState",
    "order.resolve_unknown": "ResolveUnknownResult order_state:OrderState",
    "approval.decide": "ApprovalDecideResult status:ApprovalStatus",
    "agent.run_now": "RunNowResult run_id:str",
    "settings.set": "SettingsSetResult key:str old:JsonPlain new:JsonPlain",
    "calendar.set_day": "CalendarSetDayResult date:date",
    "symbol.block": "SymbolBlockResult active:bool",
    "symbol.unblock": "SymbolBlockResult active:bool",
    "reconcile.run": "ReconcileRunResult outcome:ReconcileOutcome diffs:int",
    "reconcile.resolve_diff": "ResolveDiffResult resolved:bool",
    "scheduler.run_job": "RunJobResult run_key:str status:JobRunStatus",
    "report.export": "ExportResult artifact_ids:(int,...)",
    "backup.run": "BackupResult artifact_id:int",
    "notify.test": "NotifyTestResult notification_id:int",
}

EVENT_TOPICS = {
    "account",
    "agent",
    "approval",
    "broker",
    "command",
    "conformance",
    "fill",
    "intent",
    "market",
    "notify",
    "order",
    "position",
    "reconcile",
    "report",
    "risk",
    "scheduler",
    "security",
    "system",
    "trading",
}


# --------------------------------------------------------------------------- 서명과 표본


def type_sig(annotation: Any) -> str:
    """타입 표현을 짧은 문자열로 만든다(스냅샷용)."""
    if annotation is None or annotation is type(None):
        return "None"
    if isinstance(annotation, typing.TypeAliasType):
        return annotation.__name__
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Annotated:
        return type_sig(args[0])
    if origin in (typing.Union, types.UnionType):
        return "|".join(type_sig(arg) for arg in args)
    if origin is typing.Literal:
        return "Literal[" + ",".join(str(arg) for arg in args) + "]"
    if origin is tuple:
        return "(" + type_sig(args[0]) + ",...)"
    if origin is list:
        return "[" + type_sig(args[0]) + "]"
    if origin is dict:
        return "{" + type_sig(args[0]) + ":" + type_sig(args[1]) + "}"
    if annotation is AwareDatetime:
        return "datetime"
    if isinstance(annotation, type):
        return annotation.__name__
    raise TypeError(repr(annotation))


def model_sig(model: type[BaseModel]) -> str:
    """모델의 필드 서명: `이름:타입` 나열(별칭 기준). 기본값이 있으면 끝에 `?`."""
    hints = typing.get_type_hints(model, include_extras=True)
    parts = []
    for name, field in model.model_fields.items():
        label = field.alias or name
        mark = "" if field.is_required() else "?"
        parts.append(f"{label}:{type_sig(hints[name])}{mark}")
    return " ".join(parts) or "-"


def event_rule(spec: EventSpec) -> str:
    text = f"{spec.severity.value} {spec.telegram.value}"
    if spec.throttle_s is not None:
        text += f" throttle={spec.throttle_s}:{','.join(spec.throttle_fields)}"
    return text


def command_rule(spec: CommandSpec) -> str:
    flags = [
        name
        for name in ("long_running", "rerun_on_restart", "restricted_ok", "risk_increasing")
        if getattr(spec, name)
    ]
    sources = ",".join(sorted(source.value for source in spec.sources))
    return (
        f"p{spec.priority} ttl={spec.ttl_s} timeout={spec.timeout_s} src={sources} "
        f"confirm={spec.confirm.value} flags={','.join(flags) or '-'}"
    )


_PATTERN_SAMPLES = {
    r"^[0-9A-Z]{6}$": "005930",
    r"^([01]\d|2[0-3]):[0-5]\d$": "09:00",
    r"^[0-9a-f]{64}$": "0" * 64,
    r"^[0-9a-f]{8}$": "0a1b2c3d",
}


def _constraints(metadata: tuple[Any, ...]) -> tuple[Any, str | None, int]:
    low: Any = None
    pattern: str | None = None
    min_len = 0
    for item in metadata:
        for attr in ("gt", "ge"):
            bound = getattr(item, attr, None)
            if bound is not None:
                low = bound + 1 if attr == "gt" else bound
        pattern = getattr(item, "pattern", None) or pattern
        min_len = getattr(item, "min_length", None) or min_len
    return low, pattern, min_len


def sample(annotation: Any, metadata: tuple[Any, ...] = ()) -> Any:
    """타입에 맞는 결정적인 표본 값 하나. 선택 필드는 None이 아닌 쪽을 고른다."""
    if isinstance(annotation, typing.TypeAliasType):
        if annotation.__name__ == "JsonPlain":
            return ["v", 1, True, None, {"k": "v"}]
        if annotation.__name__ == "JsonObject":
            return {"k": 1, "nested": {"list": [1, "a"]}}
        return sample(annotation.__value__, metadata)
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Annotated:
        return sample(args[0], (*args[1:], *metadata))
    if origin in (typing.Union, types.UnionType):
        return sample(next(arg for arg in args if arg is not type(None)), metadata)
    if origin is typing.Literal:
        return args[0]
    if origin is tuple:
        return (sample(args[0]),)
    if origin is list:
        return [sample(args[0])]
    if origin is dict:
        return {sample(args[0]): sample(args[1])}
    low, pattern, min_len = _constraints(metadata)
    if annotation is AwareDatetime or annotation is datetime:
        return T0
    if annotation is date:
        return D0
    if isinstance(annotation, type):
        if issubclass(annotation, BaseModel):
            return build(annotation)
        if issubclass(annotation, StrEnum):
            return next(iter(annotation))
        if annotation is bool:
            return True
        if annotation is int:
            return int(low) if low is not None else 1
        if annotation is Decimal:
            return Decimal(str(low)) if low is not None else Decimal("1.5")
        if annotation is str:
            return _PATTERN_SAMPLES[pattern] if pattern else "x" * max(min_len, 1)
    raise TypeError(f"표본을 만들 수 없는 타입: {annotation!r}")


# 교차 검증이 있어 기계적으로 만든 값이 통과하지 못하는 모델의 보정값.
OVERRIDES: dict[str, dict[str, Any]] = {
    "TradingFlatten": {"scope": FlattenScope.SYMBOL, "symbol": "005930"},
    "ApprovalDecide": {"approval_id": "ap:int:man:1", "approval_no": None, "nonce": None},
    "CalendarSetDay": {
        "is_open": True,
        "kind": DayKind.NORMAL,
        "open_time": "09:00",
        "close_time": "15:30",
    },
    "SchedulerRunJob": {"job_id": JobId.PRE_MARKET},
}


def build(model: type[BaseModel], *, minimal: bool = False, **over: Any) -> Any:
    """모델의 표본. `minimal`이면 필수 필드만 채운다(선택 필드는 기본값)."""
    hints = typing.get_type_hints(model, include_extras=True)
    values: dict[str, Any] = {}
    for name, field in model.model_fields.items():
        if minimal and not field.is_required():
            continue
        values[name] = sample(hints[name])
    values.update(OVERRIDES.get(model.__name__, {}))
    values.update(over)
    return model(**values)


def _has_float(value: Any) -> bool:
    if isinstance(value, float):
        return True
    if isinstance(value, dict):
        return any(_has_float(item) for item in value.values())
    if isinstance(value, list | tuple):
        return any(_has_float(item) for item in value)
    return False


def _through_json(data: Any) -> Any:
    """저장소가 하는 일: JSON 텍스트로 썼다가 다시 읽는다."""
    return json.loads(json.dumps(data, ensure_ascii=False))


EVENT_TYPES = sorted(EVENT_CATALOGUE)
COMMAND_TYPES = sorted(COMMAND_CATALOGUE)


# =========================================================================== 이벤트


def test_event_catalogue_matches_the_snapshot() -> None:
    assert len(EVENT_CATALOGUE) == 58
    assert events.TOPICS == EVENT_TOPICS
    assert {name: event_rule(spec) for name, spec in EVENT_CATALOGUE.items()} == EVENT_RULES
    assert {
        name: model_sig(spec.payload_model) for name, spec in EVENT_CATALOGUE.items()
    } == EVENT_FIELDS


@pytest.mark.parametrize("event_type", EVENT_TYPES)
def test_event_spec_is_well_formed(event_type: str) -> None:
    spec = EVENT_CATALOGUE[event_type]
    assert re.fullmatch(r"[a-z]+\.[a-z0-9_]+", event_type)
    assert spec.type == event_type
    assert spec.topic == event_type.split(".")[0]
    assert spec.v == 1
    assert spec.description_ko
    model = spec.payload_model
    assert issubclass(model, EventPayload)
    assert event_type == model.EVENT_TYPE
    assert model.model_config["frozen"] is True
    assert model.model_config["extra"] == "forbid"
    assert (spec.telegram is TelegramRule.PAYLOAD) == (spec.notify_when is not None)
    assert spec.throttle_s is None or spec.throttle_s > 0
    assert set(spec.throttle_fields) <= {
        field.alias or name for name, field in model.model_fields.items()
    }
    assert events.event_spec(event_type) is spec


def test_each_payload_model_is_registered_once() -> None:
    models = [spec.payload_model for spec in EVENT_CATALOGUE.values()]
    assert len(models) == len(set(models))
    with pytest.raises(TypeError):
        EVENT_CATALOGUE["x.y"] = EVENT_CATALOGUE["order.created"]


@pytest.mark.parametrize("minimal", [False, True], ids=["full", "minimal"])
@pytest.mark.parametrize("event_type", EVENT_TYPES)
def test_event_payload_round_trip(event_type: str, minimal: bool) -> None:
    spec = EVENT_CATALOGUE[event_type]
    payload = build(spec.payload_model, minimal=minimal)
    assert events.spec_of(payload) is spec
    data = events.dump_payload(payload)
    assert not _has_float(data)
    assert len(json.dumps(data, ensure_ascii=False).encode()) < EVENT_PAYLOAD_MAX_BYTES
    restored = events.parse_payload(event_type, _through_json(data))
    assert type(restored) is spec.payload_model
    assert restored == payload
    # 다시 써도 같은 JSON이 나온다(직렬화가 안정적이다).
    assert events.dump_payload(restored) == data


@pytest.mark.parametrize("event_type", EVENT_TYPES)
def test_event_record_round_trip(event_type: str) -> None:
    spec = EVENT_CATALOGUE[event_type]
    payload = build(spec.payload_model)
    event = NewEvent(
        payload=payload,
        summary_ko="요약 한 줄",
        subject="subject-1",
        symbol="005930",
        correlation="run:2026-12-23:cycle:0930",
        trade_date=D0,
    )
    assert event.type == event_type
    record = events.to_record(event, event_id=41, ts=T0)
    assert (record.id, record.ts, record.type, record.topic) == (41, T0, event_type, spec.topic)
    assert (record.v, record.severity) == (spec.v, spec.severity)
    assert (record.subject, record.symbol, record.trade_date) == ("subject-1", "005930", D0)
    restored = EventRecord.model_validate_json(record.model_dump_json())
    assert restored == record
    assert restored.typed_payload() == payload
    assert not _has_float(_through_json(record.model_dump(mode="json")))


def test_event_severity_can_be_overridden_per_event() -> None:
    payload = build(EVENT_CATALOGUE["system.component_status"].payload_model)
    default = events.to_record(NewEvent(payload=payload, summary_ko="x"), event_id=0, ts=T0)
    raised = events.to_record(
        NewEvent(payload=payload, summary_ko="x", severity=Severity.ERROR), event_id=0, ts=T0
    )
    assert default.severity is Severity.INFO
    assert raised.severity is Severity.ERROR


def test_reserved_words_are_serialised_through_aliases() -> None:
    spec = EVENT_CATALOGUE["trading.state_changed"]
    payload = build(spec.payload_model)
    data = events.dump_payload(payload)
    assert {"from", "to"} <= set(data)
    assert not {"from_state", "to_state"} & set(data)
    by_name = dict(data)
    by_name["from_state"] = by_name.pop("from")
    by_name["to_state"] = by_name.pop("to")
    assert events.parse_payload(spec.type, by_name) == payload


def test_unknown_event_type_is_a_contract_error() -> None:
    with pytest.raises(ContractError):
        events.event_spec("order.exploded")
    with pytest.raises(ContractError):
        events.parse_payload("order.exploded", {})
    record = EventRecord(
        id=1,
        ts=T0,
        type="order.exploded",
        topic="order",
        v=1,
        severity=Severity.INFO,
        summary_ko="x",
        payload={},
    )
    with pytest.raises(ContractError):
        record.typed_payload()


@pytest.mark.parametrize("event_type", EVENT_TYPES)
def test_payloads_reject_unknown_keys(event_type: str) -> None:
    data = events.dump_payload(build(EVENT_CATALOGUE[event_type].payload_model))
    with pytest.raises(ContractError):
        events.parse_payload(event_type, {**data, "surprise": 1})


def test_malformed_payload_is_a_contract_error_without_the_values() -> None:
    with pytest.raises(ContractError) as caught:
        events.parse_payload("order.created", {"order_id": "secret-looking-value"})
    assert "secret-looking-value" not in str(caught.value)
    assert "order.created" in str(caught.value)


def test_unregistered_payload_model_is_refused() -> None:
    class Stray(EventPayload):
        note: str = "x"

    with pytest.raises(ContractError):
        events.spec_of(Stray())
    with pytest.raises(ContractError):
        events.dump_payload(Stray())
    stray_event = NewEvent(payload=Stray(), summary_ko="x")
    with pytest.raises(ContractError):
        _ = stray_event.type
    assert "Stray" not in {spec.payload_model.__name__ for spec in EVENT_CATALOGUE.values()}


def test_oversized_payload_is_refused() -> None:
    model = EVENT_CATALOGUE["trading.settings_changed"].payload_model
    small = build(model, old="가" * 100)
    assert events.dump_payload(small)["old"] == "가" * 100
    with pytest.raises(ContractError):
        events.dump_payload(build(model, old="가" * 2000))


def test_payloads_never_carry_floats() -> None:
    model = EVENT_CATALOGUE["trading.settings_changed"].payload_model
    with pytest.raises(ValidationError):
        build(model, new=0.5)


# --------------------------------------------------------------------------- 알림 규칙


def _event(event_type: str, *, notify: bool = False, **over: Any) -> NewEvent:
    payload = build(EVENT_CATALOGUE[event_type].payload_model, **over)
    return NewEvent(payload=payload, summary_ko="요약", notify=notify)


@pytest.mark.parametrize("event_type", EVENT_TYPES)
def test_notification_rule_is_the_only_interpretation(event_type: str) -> None:
    spec = EVENT_CATALOGUE[event_type]
    quiet = events.should_notify(_event(event_type))
    flagged = events.should_notify(_event(event_type, notify=True))
    if spec.telegram is TelegramRule.NEVER:
        assert (quiet, flagged) == (False, False)
    elif spec.telegram is TelegramRule.ALWAYS:
        assert (quiet, flagged) == (True, True)
    elif spec.telegram is TelegramRule.EMITTER:
        assert (quiet, flagged) == (False, True)
    else:
        assert flagged is True


@pytest.mark.parametrize(
    ("event_type", "loud", "calm"),
    [
        ("scheduler.job_finished", {"status": JobRunStatus.ERROR}, {"status": JobRunStatus.OK}),
        (
            "scheduler.job_finished",
            {"status": JobRunStatus.MISSED},
            {"status": JobRunStatus.SKIPPED},
        ),
        (
            "order.updated",
            {"state": OrderState.REJECTED, "needs_operator": False},
            {"state": OrderState.SUBMITTED, "needs_operator": False},
        ),
        (
            "order.updated",
            {"state": OrderState.UNKNOWN, "needs_operator": True},
            {"state": OrderState.FILLED, "needs_operator": False},
        ),
        # 금액·비용만 고친 보정 행은 수량이 0이다. "0주 체결" 알림을 내지 않는다.
        ("fill.recorded", {"qty": 3, "price": 70_000}, {"qty": 0, "price": None}),
        (
            "reconcile.finished",
            {"outcome": ReconcileOutcome.BLOCKING},
            {"outcome": ReconcileOutcome.HEALED},
        ),
        (
            "reconcile.finished",
            {"outcome": ReconcileOutcome.FAILED},
            {"outcome": ReconcileOutcome.CLEAN},
        ),
        (
            "reconcile.diff_found",
            {"severity": DiffSeverity.BLOCKING},
            {"severity": DiffSeverity.WARNING},
        ),
        ("broker.wire_drift", {"missing_keys": ("price",)}, {"missing_keys": ()}),
        ("broker.stream_state", {"to_state": WsState.SUSPENDED}, {"to_state": WsState.BACKOFF}),
        ("security.dashboard_login", {"ok": False}, {"ok": True}),
    ],
)
def test_payload_rules_notify_only_when_attention_is_needed(
    event_type: str, loud: dict[str, Any], calm: dict[str, Any]
) -> None:
    assert EVENT_CATALOGUE[event_type].telegram is TelegramRule.PAYLOAD
    assert events.should_notify(_event(event_type, **loud)) is True
    assert events.should_notify(_event(event_type, **calm)) is False
    assert events.should_notify(_event(event_type, notify=True, **calm)) is True


def test_every_payload_rule_has_a_case_above() -> None:
    with_predicate = {
        name for name, spec in EVENT_CATALOGUE.items() if spec.telegram is TelegramRule.PAYLOAD
    }
    assert with_predicate == {
        "scheduler.job_finished",
        "order.updated",
        "fill.recorded",
        "reconcile.finished",
        "reconcile.diff_found",
        "broker.wire_drift",
        "broker.stream_state",
        "security.dashboard_login",
    }


def _record(event_type: str, *, event_id: int, ts: datetime, **over: Any) -> EventRecord:
    return events.to_record(_event(event_type, **over), event_id=event_id, ts=ts)


def test_dedupe_key_without_throttle_is_the_event_id() -> None:
    assert events.notification_dedupe_key(_record("fill.recorded", event_id=7, ts=T0)) == "evt:7"
    assert events.notification_dedupe_key(_record("fill.recorded", event_id=8, ts=T0)) == "evt:8"


def test_throttled_events_share_a_key_inside_the_window() -> None:
    name = "system.resource_warning"
    assert EVENT_CATALOGUE[name].throttle_s == 600
    first = _record(name, event_id=1, ts=T0, kind=ResourceKind.DISK)
    same_window = _record(name, event_id=2, ts=T0 + timedelta(seconds=599), kind=ResourceKind.DISK)
    next_window = _record(name, event_id=3, ts=T0 + timedelta(seconds=600), kind=ResourceKind.DISK)
    other_kind = _record(name, event_id=4, ts=T0, kind=ResourceKind.WAL)
    key = events.notification_dedupe_key
    assert key(first) == key(same_window)
    assert key(first).startswith("evt:system.resource_warning:disk:")
    assert key(first) != key(next_window)
    assert key(first) != key(other_kind)
    # 필드가 없는 간격 제한은 타입 전체에 하나다.
    limited = _record("broker.rate_limited", event_id=5, ts=T0)
    assert re.fullmatch(r"evt:broker\.rate_limited:\d+", key(limited))


def test_repeated_operator_alert_of_an_order_is_sent_once_per_window() -> None:
    """거부되는 취소를 되풀이하면 `needs_operator`가 내려갔다 다시 선다. 알림은 한 번이다."""
    name = "order.updated"
    key = events.notification_dedupe_key
    stuck: dict[str, Any] = {"state": OrderState.SUBMITTED, "needs_operator": True}
    first = _record(name, event_id=1, ts=T0, order_id=17, **stuck)
    again = _record(name, event_id=2, ts=T0 + timedelta(seconds=75), order_id=17, **stuck)
    assert key(first) == key(again)
    for other in (
        _record(name, event_id=3, ts=T0 + timedelta(seconds=600), order_id=17, **stuck),
        _record(name, event_id=4, ts=T0, order_id=18, **stuck),
        _record(name, event_id=5, ts=T0, order_id=17, **{**stuck, "needs_operator": False}),
        _record(name, event_id=6, ts=T0, order_id=17, **{**stuck, "state": OrderState.UNKNOWN}),
    ):
        assert key(other) != key(first)


def test_daily_throttle_uses_the_kst_date() -> None:
    name = "system.config_warning"
    assert EVENT_CATALOGUE[name].throttle_s == 86_400
    key = events.notification_dedupe_key
    kst_midnight = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)  # 12-23 00:00 KST
    morning = key(_record(name, event_id=1, ts=kst_midnight))
    evening = key(_record(name, event_id=2, ts=kst_midnight + timedelta(hours=23, minutes=59)))
    previous = key(_record(name, event_id=3, ts=kst_midnight - timedelta(seconds=1)))
    assert morning == evening
    assert morning.endswith(":2026-12-23")
    assert previous.endswith(":2026-12-22")


def test_describe_events_is_json_ready() -> None:
    described = events.describe_events()
    assert [item["type"] for item in described] == EVENT_TYPES
    assert _through_json(described) == described
    for item in described:
        assert set(item) == {
            "type",
            "topic",
            "v",
            "severity",
            "telegram",
            "throttle_s",
            "description_ko",
            "payload_schema",
        }
        schema = item["payload_schema"]
        assert isinstance(schema, dict)
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
    changed = next(item for item in described if item["type"] == "trading.state_changed")
    assert {"from", "to"} <= set(changed["payload_schema"]["properties"])


# =========================================================================== 명령


def test_command_catalogue_matches_the_snapshot() -> None:
    assert len(COMMAND_CATALOGUE) == 21
    assert {name: command_rule(spec) for name, spec in COMMAND_CATALOGUE.items()} == COMMAND_RULES
    assert {
        name: model_sig(spec.payload_model) for name, spec in COMMAND_CATALOGUE.items()
    } == COMMAND_PAYLOADS
    assert {
        name: f"{spec.result_model.__name__} {model_sig(spec.result_model)}"
        for name, spec in COMMAND_CATALOGUE.items()
    } == COMMAND_RESULTS


@pytest.mark.parametrize("command_type", COMMAND_TYPES)
def test_command_spec_is_well_formed(command_type: str) -> None:
    spec = COMMAND_CATALOGUE[command_type]
    assert re.fullmatch(r"[a-z]+\.[a-z_]+", command_type)
    assert spec.type == command_type
    assert command_type == spec.payload_model.COMMAND_TYPE
    assert issubclass(spec.payload_model, commands.CommandPayload)
    assert issubclass(spec.result_model, commands.CommandResult)
    assert 0 <= spec.priority <= 9
    assert spec.ttl_s > 0
    assert spec.timeout_s is None or spec.timeout_s > 0
    assert spec.sources
    assert spec.description_ko
    assert commands.command_spec(command_type) is spec
    for model in (spec.payload_model, spec.result_model):
        assert model.model_config["frozen"] is True
        assert model.model_config["extra"] == "forbid"


def test_each_command_payload_model_is_registered_once() -> None:
    models = [spec.payload_model for spec in COMMAND_CATALOGUE.values()]
    assert len(models) == len(set(models))
    assert commands.Empty not in models


@pytest.mark.parametrize("minimal", [False, True], ids=["full", "minimal"])
@pytest.mark.parametrize("command_type", COMMAND_TYPES)
def test_command_payload_round_trip(command_type: str, minimal: bool) -> None:
    spec = COMMAND_CATALOGUE[command_type]
    payload = build(spec.payload_model, minimal=minimal)
    assert commands.command_type_of(payload) == command_type
    data = commands.dump_command_payload(payload)
    assert not _has_float(data)
    restored = commands.parse_command_payload(command_type, _through_json(data))
    assert type(restored) is spec.payload_model
    assert restored == payload


@pytest.mark.parametrize("command_type", COMMAND_TYPES)
def test_command_result_round_trip(command_type: str) -> None:
    spec = COMMAND_CATALOGUE[command_type]
    result = build(spec.result_model)
    data = commands.dump_command_result(command_type, result)
    assert not _has_float(data)
    restored = commands.parse_command_result(command_type, _through_json(data))
    assert type(restored) is spec.result_model
    assert restored == result


@pytest.mark.parametrize("command_type", COMMAND_TYPES)
def test_new_command_takes_priority_and_ttl_from_the_catalogue(command_type: str) -> None:
    spec = COMMAND_CATALOGUE[command_type]
    payload = build(spec.payload_model)
    for source in CommandSource:
        if source not in spec.sources:
            with pytest.raises(CommandRejected) as caught:
                commands.new_command(
                    payload, source=source, actor="x:y", idempotency_key="k" * 16, wall_now=T0
                )
            assert caught.value.error_code is CommandErrorCode.DISABLED
            continue
        command = commands.new_command(
            payload,
            source=source,
            actor=f"{source.value}:operator",
            idempotency_key="0123456789abcdef",
            wall_now=T0,
        )
        assert (command.type, command.priority, command.source) == (
            command_type,
            spec.priority,
            source,
        )
        assert command.created_at == T0
        assert command.expires_at == T0 + timedelta(seconds=spec.ttl_s)
        stored = _through_json(command.model_dump(mode="json"))
        assert commands.parse_command_payload(stored["type"], stored["payload"]) == payload


def test_unknown_command_type_is_rejected() -> None:
    with pytest.raises(CommandRejected) as caught:
        commands.command_spec("trading.launch_rocket")
    assert caught.value.error_code is CommandErrorCode.UNKNOWN_TYPE
    with pytest.raises(CommandRejected):
        commands.parse_command_payload("trading.launch_rocket", {})
    with pytest.raises(ContractError):
        commands.command_type_of(commands.Empty())


@pytest.mark.parametrize(
    ("command_type", "data", "fields"),
    [
        ("order.cancel", {"order_id": "private-text"}, ["order_id"]),
        ("order.cancel", {}, ["order_id"]),
        ("order.cancel", {"order_id": 0}, ["order_id"]),
        ("order.cancel", {"order_id": 1, "surprise": "private-text"}, ["surprise"]),
        ("trading.flatten", {"scope": "symbol"}, ["payload"]),
        ("order.manual_exit", {"symbol": "private-text", "qty": 0}, ["qty", "symbol"]),
        ("settings.set", {"key": "RISK_MAX_POSITIONS", "value": 0.5, "expect_version": 0}, None),
        ("backup.run", {"surprise": 1}, ["surprise"]),
    ],
)
def test_invalid_payload_names_fields_but_never_values(
    command_type: str, data: dict[str, Any], fields: list[str] | None
) -> None:
    with pytest.raises(CommandRejected) as caught:
        commands.parse_command_payload(command_type, data)
    error = caught.value
    assert error.error_code is CommandErrorCode.INVALID_PAYLOAD
    assert error.detail is not None
    if fields is not None:
        assert error.detail == {"fields": fields}
    assert "private-text" not in error.safe_message_ko
    assert "private-text" not in json.dumps(error.detail)


def test_result_must_be_the_commands_own_model() -> None:
    wrong = build(COMMAND_CATALOGUE["trading.pause"].result_model)
    with pytest.raises(ContractError):
        commands.dump_command_result("trading.kill", wrong)
    with pytest.raises(ContractError):
        commands.parse_command_result("trading.kill", {})
    with pytest.raises(ContractError):
        commands.parse_command_result("trading.kill", {"state": "KILLED", "extra": 1})
    with pytest.raises(CommandRejected):
        commands.parse_command_result("no.such", {})


def test_safety_commands_outlive_risk_increasing_ones() -> None:
    """위험을 줄이는 명령은 오래 살고 재시작 뒤에도 실행된다. 위험을 늘리는 명령은 빨리 죽는다."""
    assert {"trading.kill", "trading.pause"} == commands.RERUN_ON_RESTART_TYPES
    assert {"trading.kill", "trading.pause", "notify.test"} == commands.RESTRICTED_COMMAND_TYPES
    assert {
        "trading.resume",
        "trading.reset",
        "agent.run_now",
        "settings.set",
    } == commands.RISK_INCREASING_COMMAND_TYPES
    for name in commands.RERUN_ON_RESTART_TYPES:
        spec = COMMAND_CATALOGUE[name]
        assert spec.priority == 0
        assert spec.ttl_s == 86_400
        assert spec.sources == frozenset(CommandSource)
    for name in commands.RISK_INCREASING_COMMAND_TYPES:
        spec = COMMAND_CATALOGUE[name]
        assert spec.ttl_s <= 60
        assert not spec.rerun_on_restart
        assert not spec.restricted_ok
        assert CommandSource.SYSTEM not in spec.sources
    longest_risky = max(
        COMMAND_CATALOGUE[name].ttl_s for name in commands.RISK_INCREASING_COMMAND_TYPES
    )
    assert COMMAND_CATALOGUE["trading.kill"].ttl_s > longest_risky


def test_who_may_issue_what() -> None:
    by_system = {
        name for name, spec in COMMAND_CATALOGUE.items() if CommandSource.SYSTEM in spec.sources
    }
    assert by_system == {"trading.kill", "trading.pause", "order.cancel_all", "reconcile.run"}
    by_telegram = {
        name for name, spec in COMMAND_CATALOGUE.items() if CommandSource.TELEGRAM in spec.sources
    }
    assert by_telegram == {
        "trading.kill",
        "trading.pause",
        "trading.resume",
        "trading.flatten",
        "order.cancel_all",
        "approval.decide",
        "symbol.block",
        "symbol.unblock",
        "reconcile.run",
    }
    typed = {
        name
        for name, spec in COMMAND_CATALOGUE.items()
        if spec.confirm is ConfirmLevel.TYPE_PROFILE
    }
    assert typed == {"trading.resume", "trading.reset"}
    # 수동 매수 명령은 없다.
    assert not [name for name in COMMAND_CATALOGUE if "buy" in name or "entry" in name]


def _payload(command_type: str, **values: Any) -> Any:
    return COMMAND_CATALOGUE[command_type].payload_model(**values)


def test_flatten_symbol_goes_with_symbol_scope() -> None:
    assert _payload("trading.flatten", scope=FlattenScope.ALL).symbol is None
    assert _payload("trading.flatten", scope=FlattenScope.SYMBOL, symbol="005930").symbol
    with pytest.raises(ValidationError):
        _payload("trading.flatten", scope=FlattenScope.SYMBOL)
    with pytest.raises(ValidationError):
        _payload("trading.flatten", scope=FlattenScope.ALL, symbol="005930")


def test_resolve_unknown_absence_takes_no_order_number() -> None:
    adopt = _payload(
        "order.resolve_unknown", order_id=3, action=ResolveAction.ADOPT, broker_order_no="0001234"
    )
    assert adopt.broker_order_no == "0001234"
    assert _payload("order.resolve_unknown", order_id=3, action=ResolveAction.ADOPT)
    assert _payload("order.resolve_unknown", order_id=3, action=ResolveAction.DECLARE_ABSENT)
    with pytest.raises(ValidationError):
        _payload(
            "order.resolve_unknown",
            order_id=3,
            action=ResolveAction.DECLARE_ABSENT,
            broker_order_no="0001234",
        )


@pytest.mark.parametrize(
    ("values", "valid"),
    [
        ({"approval_id": "ap:int:man:1"}, True),
        ({"approval_no": 7, "nonce": "0a1b2c3d"}, True),
        ({}, False),
        ({"approval_no": 7}, False),
        ({"nonce": "0a1b2c3d"}, False),
        ({"approval_id": "ap:int:man:1", "approval_no": 7, "nonce": "0a1b2c3d"}, False),
        ({"approval_id": "ap:int:man:1", "approval_no": 7}, False),
        ({"approval_no": 7, "nonce": "0A1B2C3D"}, False),
        ({"approval_no": 0, "nonce": "0a1b2c3d"}, False),
    ],
)
def test_approval_decide_addresses_exactly_one_request(values: dict[str, Any], valid: bool) -> None:
    if valid:
        assert _payload("approval.decide", verdict=ApprovalVerdict.APPROVE, **values)
    else:
        with pytest.raises(ValidationError):
            _payload("approval.decide", verdict=ApprovalVerdict.DENY, **values)


def test_calendar_set_day_obeys_market_day_rules() -> None:
    opened = _payload(
        "calendar.set_day",
        date=date(2027, 1, 4),
        is_open=True,
        kind=DayKind.LATE_OPEN,
        open_time="10:00",
        close_time="15:30",
    )
    assert opened.to_market_day().open_time == "10:00"
    closed = _payload(
        "calendar.set_day", date=date(2026, 12, 31), is_open=False, kind=DayKind.YEAR_END_CLOSED
    )
    assert closed.to_market_day().is_open is False
    with pytest.raises(ValidationError):
        _payload("calendar.set_day", date=D0, is_open=True, kind=DayKind.NORMAL)
    with pytest.raises(ValidationError):
        _payload("calendar.set_day", date=D0, is_open=True, kind=DayKind.HOLIDAY)
    with pytest.raises(ValidationError):
        _payload(
            "calendar.set_day",
            date=D0,
            is_open=False,
            kind=DayKind.HOLIDAY,
            open_time="09:00",
            close_time="15:30",
        )


def test_only_some_jobs_can_be_run_by_hand() -> None:
    assert {
        JobId.PLAN_DAY,
        JobId.PRE_MARKET,
        JobId.EOD_REPORT,
        JobId.MAINTENANCE_DAILY,
    } == commands.MANUAL_JOB_IDS
    for job in JobId:
        if job in commands.MANUAL_JOB_IDS:
            assert _payload("scheduler.run_job", job_id=job).job_id is job
        else:
            with pytest.raises(ValidationError):
                _payload("scheduler.run_job", job_id=job)


def test_other_payload_bounds() -> None:
    assert _payload("report.export", date_from=D0, date_to=D0)
    with pytest.raises(ValidationError):
        _payload("report.export", date_from=D0, date_to=D0 - timedelta(days=1))
    with pytest.raises(ValidationError):
        _payload("trading.resume", expect_version=0)
    assert _payload("settings.set", key="RISK_MAX_POSITIONS", value=3, expect_version=0)
    with pytest.raises(ValidationError):
        _payload("order.manual_exit", symbol="005930", qty=0)
    kill = COMMAND_CATALOGUE["trading.kill"].result_model(
        state=TradingState.KILLED, cancel_requested=2, cancel_confirmed=1
    )
    assert commands.dump_command_result("trading.kill", kill) == {
        "state": "KILLED",
        "cancel_requested": 2,
        "cancel_confirmed": 1,
        "cancel_pending": 0,
        "orders_left": 0,
        "deferred": False,
    }


def test_results_show_what_kill_and_flatten_left_behind() -> None:
    """취소를 미뤘거나 건너뛴 종목이 있으면 결과에 그대로 실린다("0건 요청"으로 뭉개지 않는다)."""
    stored = {"state": "KILLED", "cancel_requested": 0, "cancel_confirmed": 0}
    old = commands.parse_command_result("trading.kill", stored)
    assert commands.dump_command_result("trading.kill", old) == {
        **stored,
        "cancel_pending": 0,
        "orders_left": 0,
        "deferred": False,
    }
    kill = COMMAND_CATALOGUE["trading.kill"].result_model
    left = kill(
        state=TradingState.KILLED,
        cancel_requested=0,
        cancel_confirmed=0,
        orders_left=2,
        deferred=True,
    )
    dumped = commands.dump_command_result("trading.kill", left)
    assert (dumped["orders_left"], dumped["deferred"]) == (2, True)
    for field in ("cancel_pending", "orders_left"):
        with pytest.raises(ValidationError):
            kill(state=TradingState.KILLED, cancel_requested=0, cancel_confirmed=0, **{field: -1})
    flatten = COMMAND_CATALOGUE["trading.flatten"].result_model
    partial = flatten(intent_ids=("int:man:7:005930",), skipped={"000660": "live_order_exists"})
    assert commands.dump_command_result("trading.flatten", partial) == {
        "intent_ids": ["int:man:7:005930"],
        "skipped": {"000660": "live_order_exists"},
    }
    assert flatten(intent_ids=()) == flatten(intent_ids=(), skipped={})


def test_describe_commands_is_json_ready() -> None:
    described = commands.describe_commands()
    assert [item["type"] for item in described] == COMMAND_TYPES
    assert _through_json(described) == described
    for item in described:
        assert set(item) == {
            "type",
            "priority",
            "ttl_s",
            "timeout_s",
            "sources",
            "confirm",
            "long_running",
            "rerun_on_restart",
            "restricted_ok",
            "risk_increasing",
            "description_ko",
            "payload_schema",
            "result_schema",
        }
        assert item["sources"] == sorted(item["sources"])
        for key in ("payload_schema", "result_schema"):
            schema = item[key]
            assert isinstance(schema, dict)
            assert schema["type"] == "object"
            assert schema["additionalProperties"] is False

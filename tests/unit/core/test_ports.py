"""포트(6.3~6.5절)의 모양과 `core` 패키지의 경계.

포트는 마흔 명이 서로 묻지 않고 맞춰 코딩하는 기준선이다. 여기서는 구현이 없는 포트에 대해
확인할 수 있는 것만 확인한다: 서명이 완전한가, 동기·비동기 구분이 그대로인가, 쓰기는 언제나
트랜잭션을 받는가, 그리고 `core`가 표준 라이브러리와 pydantic 밖으로 새지 않는가.
"""

import ast
import importlib
import inspect
import os
import pkgutil
import re
import subprocess
import sys
import typing
from collections.abc import Callable
from pathlib import Path
from types import MappingProxyType, ModuleType, NoneType, UnionType

import pytest

import kiwoom_agent.core as core_pkg
from kiwoom_agent.core import about, ports_broker, ports_repos, ports_services
from kiwoom_agent.core.enums import JobTrigger
from kiwoom_agent.core.models_agent import CycleContext, PromptVersion
from kiwoom_agent.core.models_market import SessionInstants
from kiwoom_agent.core.models_ops import Page
from kiwoom_agent.core.ports_repos import DatabasePort, Tx
from kiwoom_agent.core.settings import TraderSettings

CORE_DIR = Path(core_pkg.__path__[0])
CORE_MODULES = sorted(info.name for info in pkgutil.iter_modules([str(CORE_DIR)]))
PORT_MODULES = (ports_broker, ports_repos, ports_services)


def load(name: str) -> ModuleType:
    return importlib.import_module(f"kiwoom_agent.core.{name}")


def protocols_of(module: ModuleType) -> dict[str, type]:
    return {
        name: obj
        for name, obj in vars(module).items()
        if inspect.isclass(obj)
        and not name.startswith("_")
        and obj.__module__ == module.__name__
        and getattr(obj, "_is_protocol", False)
    }


def all_protocols() -> dict[str, type]:
    found: dict[str, type] = {}
    for name in CORE_MODULES:
        for proto_name, proto in protocols_of(load(name)).items():
            assert proto_name not in found, proto_name
            found[proto_name] = proto
    return found


def methods_of(proto: type) -> dict[str, typing.Any]:
    return {
        name: member
        for name, member in vars(proto).items()
        if not name.startswith("_") and inspect.isfunction(member)
    }


def properties_of(proto: type) -> dict[str, property]:
    return {
        name: member
        for name, member in vars(proto).items()
        if not name.startswith("_") and isinstance(member, property)
    }


PROTOCOLS = all_protocols()
METHODS = [
    pytest.param(proto, name, id=f"{proto_name}.{name}")
    for proto_name, proto in PROTOCOLS.items()
    for name in methods_of(proto)
]

# --------------------------------------------------------------------------- 포트 목록

EXPECTED_PROTOCOLS = {
    "clock": ["Clock", "WallClock"],
    "ids": ["IdFactory"],
    "ports_broker": [
        "BrokerPort",
        "CallRunnerPort",
        "KitFacade",
        "KitResponse",
        "RealtimePort",
        "RealtimeSinks",
        "TokenStore",
        "WsConnection",
        "WsConnector",
    ],
    "ports_repos": [
        "AccountRepo",
        "AgentRunRepo",
        "ApprovalRepo",
        "AuditRepo",
        "BrokerLogRepo",
        "CommandRepo",
        "DatabasePort",
        "EventRepo",
        "HeartbeatRepo",
        "IntentRepo",
        "KvRepo",
        "LlmCallRepo",
        "MarketDataRepo",
        "NotificationRepo",
        "OpsRepo",
        "OrderRepo",
        "PositionRepo",
        "ReferenceRepo",
        "ReportRepo",
        "TradingStateRepo",
        "Tx",
    ],
    "ports_services": [
        "ApprovalPort",
        "CostPort",
        "CyclePort",
        "DecisionModel",
        "EventBus",
        "EventPublisher",
        "IntentSink",
        "MaintenancePort",
        "MarketCalendarPort",
        "MarketDataPort",
        "NotifierPort",
        "OrderExecutionPort",
        "PortfolioPort",
        "PromptPort",
        "ProtectiveStopsPort",
        "ReconcilerPort",
        "ReportingPort",
        "RiskPort",
        "Rng",
        "RunControlPort",
        "SchedulerPort",
        "Subscription",
        "TradingStatePort",
    ],
}

# 동기 메서드는 메모리 안의 거울을 읽거나 깨우기 신호만 보낸다(I/O 없음, 기다리지 않음).
# 이 목록에 없는 포트 메서드는 모두 `async def`다. 바꾸면 호출하는 쪽이 전부 깨진다.
EXPECTED_SYNC = {
    "ApprovalPort": ["kick"],
    "CallRunnerPort": ["clock_skew_s", "learned_limits"],
    "Clock": ["monotonic", "now"],
    "EventBus": ["publish", "subscribe"],
    "IdFactory": ["token_hex", "uuid"],
    "KitFacade": ["access_token", "call"],
    "MarketCalendarPort": [
        "add_open_days",
        "coverage_days_left",
        "day",
        "is_open_day",
        "next_open_day",
        "phase",
        "prev_open_day",
        "session",
        "year",
    ],
    "MarketDataPort": [
        "add_tick_listener",
        "book",
        "feed_health",
        "last_session_event",
        "open_evidence",
        "quote",
        "status",
    ],
    "PromptPort": ["render_day_block", "render_user", "system_version"],
    "RealtimePort": ["state"],
    "RealtimeSinks": [
        "on_balance_event",
        "on_book",
        "on_order_event",
        "on_quote",
        "on_session_code",
        "on_state_change",
        "on_vi",
    ],
    "ReconcilerPort": ["request"],
    "RiskPort": ["evaluate", "presubmit"],
    "Rng": ["random", "uniform"],
    "RunControlPort": ["inflight"],
    "TradingStatePort": ["current", "permits", "permits_cancel"],
    "Tx": ["after_commit"],
    "WallClock": ["wall_monotonic", "wall_now"],
}

EXPECTED_PROPERTIES = {
    "DecisionModel": ["name"],
    "KitResponse": ["body", "headers", "http_status"],
    "Subscription": ["name"],
    "Tx": ["now", "wall"],
}


def test_protocol_inventory() -> None:
    actual = {
        name: sorted(protocols_of(load(name))) for name in CORE_MODULES if protocols_of(load(name))
    }
    assert actual == EXPECTED_PROTOCOLS


def test_sync_methods_are_exactly_the_listed_ones() -> None:
    actual: dict[str, list[str]] = {}
    for proto_name, proto in PROTOCOLS.items():
        sync = sorted(
            name
            for name, member in methods_of(proto).items()
            if not inspect.iscoroutinefunction(member) and not inspect.isasyncgenfunction(member)
        )
        if sync:
            actual[proto_name] = sync
    assert actual == EXPECTED_SYNC


def test_properties_are_exactly_the_listed_ones() -> None:
    actual = {
        proto_name: sorted(properties_of(proto))
        for proto_name, proto in PROTOCOLS.items()
        if properties_of(proto)
    }
    assert actual == EXPECTED_PROPERTIES


def test_no_port_uses_async_generators() -> None:
    """스트림은 `Subscription`·콜백으로만 준다(취소 의미가 분명한 쪽)."""
    for proto in PROTOCOLS.values():
        for member in methods_of(proto).values():
            assert not inspect.isasyncgenfunction(member)


# --------------------------------------------------------------------------- 서명과 문서


@pytest.mark.parametrize(("proto", "name"), METHODS)
def test_method_signature_is_complete(proto: type, name: str) -> None:
    member = methods_of(proto)[name]
    signature = inspect.signature(member)
    params = list(signature.parameters.values())
    assert params[0].name == "self"
    for param in params[1:]:
        assert param.annotation is not inspect.Parameter.empty, param.name
        assert param.kind not in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ), param.name
    assert signature.return_annotation is not inspect.Signature.empty
    # 주석이 실제 타입으로 풀린다(오타 난 전방 참조가 없다).
    hints = typing.get_type_hints(member)
    assert set(hints) == {param.name for param in params[1:]} | {"return"}
    assert typing.Any not in hints.values()


@pytest.mark.parametrize(("proto", "name"), METHODS)
def test_method_is_documented_in_korean(proto: type, name: str) -> None:
    doc = inspect.getdoc(methods_of(proto)[name])
    assert doc, f"{proto.__name__}.{name}"
    assert re.search(r"[가-힣]", doc), f"{proto.__name__}.{name}"


@pytest.mark.parametrize("proto", list(PROTOCOLS.values()), ids=list(PROTOCOLS))
def test_protocol_is_documented_and_has_members(proto: type) -> None:
    doc = proto.__doc__
    assert doc
    assert re.search(r"[가-힣]", doc)
    assert methods_of(proto) or properties_of(proto)
    for prop in properties_of(proto).values():
        assert prop.fget is not None
        assert "return" in typing.get_type_hints(prop.fget)
        assert prop.fset is None


@pytest.mark.parametrize("module", PORT_MODULES, ids=lambda module: module.__name__)
def test_port_methods_have_no_bodies(module: ModuleType) -> None:
    """포트는 서명과 설명뿐이다. 로직이 들어오면 구현마다 달라질 틈이 생긴다."""
    tree = ast.parse(Path(inspect.getfile(module)).read_text(encoding="utf-8"))
    protocol_names = set(protocols_of(module))
    checked = 0
    for node in tree.body:
        if not (isinstance(node, ast.ClassDef) and node.name in protocol_names):
            continue
        for item in node.body:
            if not isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            statements = [
                statement
                for statement in item.body
                if not (
                    isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Constant)
                    and (isinstance(statement.value.value, str) or statement.value.value is ...)
                )
            ]
            assert statements == [], f"{node.name}.{item.name}"
            checked += 1
    assert checked >= 20


def test_only_the_kit_seam_is_runtime_checkable() -> None:
    """킷 객체는 우리가 만들지 않으므로 `isinstance`로 모양을 확인한다. 나머지는 mypy가 본다."""
    runtime = sorted(
        name for name, proto in PROTOCOLS.items() if getattr(proto, "_is_runtime_protocol", False)
    )
    assert runtime == ["KitFacade", "KitResponse"]


def test_kit_seam_accepts_duck_typed_objects() -> None:
    class Response:
        http_status = 200
        headers: typing.ClassVar[dict[str, str]] = {}
        body: typing.ClassVar[dict[str, object]] = {}

    class Facade:
        def call(self, api_id: str, body: dict[str, object], **options: object) -> Response:
            return Response()

        def access_token(self) -> str:
            return "token"

    class NotAFacade:
        def access_token(self) -> str:
            return "token"

    assert isinstance(Facade(), ports_broker.KitFacade)
    assert isinstance(Response(), ports_broker.KitResponse)
    assert not isinstance(NotAFacade(), ports_broker.KitFacade)
    assert not isinstance(object(), ports_broker.KitResponse)


# --------------------------------------------------------------------------- 저장소 규칙 (5.8절)

WRITE_VERBS = frozenset(
    {
        "add",
        "append",
        "beat",
        "begin",
        "cancel",
        "cas",
        "claim",
        "clear",
        "create",
        "decide",
        "delete",
        "drop",
        "enqueue",
        "ensure",
        "expire",
        "fail",
        "finish",
        "insert",
        "interrupt",
        "link",
        "mark",
        "put",
        "record",
        "replace",
        "requeue",
        "reset",
        "resolve",
        "revoke",
        "save",
        "set",
        "update",
        "upsert",
    }
)

REPOS = {
    name: proto
    for name, proto in protocols_of(ports_repos).items()
    if name not in {"Tx", "DatabasePort"}
}
REPO_METHODS = [
    pytest.param(proto, name, id=f"{proto_name}.{name}")
    for proto_name, proto in REPOS.items()
    for name in methods_of(proto)
]


def _tx_parameter(member: typing.Any) -> tuple[int, inspect.Parameter] | None:
    params = list(inspect.signature(member).parameters.values())[1:]
    for index, param in enumerate(params):
        if param.name == "tx":
            return index, param
    return None


def test_repository_inventory() -> None:
    assert len(REPOS) == 19
    assert all(name.endswith("Repo") for name in REPOS)
    assert len(REPO_METHODS) > 150


@pytest.mark.parametrize(("proto", "name"), REPO_METHODS)
def test_repository_method_follows_the_transaction_rule(proto: type, name: str) -> None:
    """쓰기는 `tx`가 첫 인자이고 필수다. 읽기는 `tx`가 없거나 선택이다."""
    member = methods_of(proto)[name]
    assert inspect.iscoroutinefunction(member)
    hints = typing.get_type_hints(member)
    found = _tx_parameter(member)
    is_write = name.split("_")[0] in WRITE_VERBS or name.endswith("_cas")
    if is_write:
        assert found is not None, "쓰기 메서드는 tx를 받는다"
        index, param = found
        assert index == 0
        assert param.default is inspect.Parameter.empty
        assert hints["tx"] is Tx
    elif found is not None:
        _, param = found
        assert param.default is None
        annotation = hints["tx"]
        assert isinstance(annotation, UnionType)
        assert set(typing.get_args(annotation)) == {Tx, NoneType}


@pytest.mark.parametrize(("proto", "name"), REPO_METHODS)
def test_compare_and_set_methods_report_whether_they_applied(proto: type, name: str) -> None:
    if name.startswith("cas_") or name.endswith("_cas"):
        assert typing.get_type_hints(methods_of(proto)[name])["return"] is bool


@pytest.mark.parametrize(("proto", "name"), REPO_METHODS)
def test_repository_collections_are_immutable(proto: type, name: str) -> None:
    """여러 행은 튜플이나 `Page`로 준다(list를 주면 호출자가 캐시를 고칠 수 있다)."""
    returned = typing.get_type_hints(methods_of(proto)[name])["return"]
    origin = typing.get_origin(returned)
    assert origin not in (list, set, frozenset, dict)


PAGE_METHODS = [
    pytest.param(proto, name, id=f"{proto_name}.{name}")
    for proto_name, proto in REPOS.items()
    for name in methods_of(proto)
    if name == "page" or name.endswith("_page")
]


def test_page_method_inventory() -> None:
    assert len(PAGE_METHODS) == 11


@pytest.mark.parametrize(("proto", "name"), PAGE_METHODS)
def test_page_methods_share_one_shape(proto: type, name: str) -> None:
    """목록은 모두 `(조건, cursor=None, limit=기본값) -> Page[...]`이고 트랜잭션 밖에서 읽는다."""
    member = methods_of(proto)[name]
    params = list(inspect.signature(member).parameters.values())[1:]
    assert [param.name for param in params[1:3]] == ["cursor", "limit"]
    assert params[1].default is None
    assert params[2].default == about.PAGE_LIMIT_DEFAULT
    assert all(param.name != "tx" for param in params)
    assert all(param.default is not inspect.Parameter.empty for param in params)
    hints = typing.get_type_hints(member)
    assert set(typing.get_args(hints["cursor"])) == {str, NoneType}
    assert hints["limit"] is int
    returned = hints["return"]
    assert isinstance(returned, type)
    assert issubclass(returned, Page)
    assert returned is not Page


# 대시보드 읽기 경로(13.2절) 가운데 한 집계만 읽는 것은 저장소 포트로 충분해야 한다.
# 여러 집계를 잇는 화면(개요·성과·타임라인)은 `storage/repos/readmodels.py`가 맡는데, 그 모듈은
# 포트가 없는 구체 구현이다. 아래 표는 포트가 내놓는 읽기의 목록이지 경로의 전체 구현이 아니다.
DASHBOARD_READS = {
    "GET /api/overview": ("AccountRepo.latest_equity", "AccountRepo.first_equity"),
    "GET /api/equity": ("AccountRepo.equity_points",),
    "GET /api/performance/daily": ("AccountRepo.daily_summaries",),
    "GET /api/positions": ("PositionRepo.open_positions", "PositionRepo.live_plans"),
    "GET /api/positions/{symbol}": ("PositionRepo.get", "PositionRepo.plan_events"),
    "GET /api/intents": ("IntentRepo.page",),
    "GET /api/intents/{intent_id}": (
        "IntentRepo.get",
        "IntentRepo.verdicts",
        "ApprovalRepo.get_by_intent",
        "OrderRepo.by_intent",
    ),
    "GET /api/orders": ("OrderRepo.page",),
    "GET /api/orders/{order_id}": (
        "OrderRepo.get",
        "OrderRepo.actions",
        "OrderRepo.fills",
        "BrokerLogRepo.calls_for_order",
    ),
    "GET /api/fills": ("OrderRepo.day_fills", "OrderRepo.day_orders"),
    "GET /api/runs": ("AgentRunRepo.page",),
    "GET /api/runs/{run_id}": (
        "AgentRunRepo.get",
        "AgentRunRepo.decision",
        "IntentRepo.by_run",
        "LlmCallRepo.calls",
    ),
    "GET /api/runs/{run_id}/snapshot": ("AgentRunRepo.snapshot",),
    "GET /api/llm-calls/{id}": ("LlmCallRepo.get", "LlmCallRepo.prompt_version"),
    "GET /api/llm/usage": ("LlmCallRepo.usage",),
    "GET /api/approvals": ("ApprovalRepo.page",),
    "GET /api/approvals/{approval_id}": ("ApprovalRepo.get",),
    "GET /api/market/calendar": ("ReferenceRepo.market_days", "ReferenceRepo.calendar_years"),
    "GET /api/market/watchlist": ("ReferenceRepo.watchlist",),
    "GET /api/market/quotes": ("MarketDataRepo.latest_quotes",),
    "GET /api/market/instruments/{symbol}": ("ReferenceRepo.instrument",),
    "GET /api/market/candles/{symbol}": ("MarketDataRepo.bars_between",),
    "GET /api/control/state": ("TradingStateRepo.load",),
    "GET /api/risk/blocks": ("AccountRepo.active_blocks",),
    "GET /api/settings/runtime": ("KvRepo.runtime_settings",),
    "GET /api/events": ("EventRepo.page",),
    "GET /api/stream": ("EventRepo.after", "EventRepo.bounds"),
    "GET /api/audit": ("AuditRepo.page",),
    "GET /api/commands": ("CommandRepo.page",),
    "GET /api/commands/{id}": ("CommandRepo.get",),
    "GET /api/notifications": ("NotificationRepo.page",),
    "GET /api/reports": ("ReportRepo.dates",),
    "GET /api/reports/{trade_date}": ("ReportRepo.get",),
    "GET /api/artifacts": ("OpsRepo.artifacts", "OpsRepo.artifact"),
    "GET /api/system/status": ("HeartbeatRepo.all",),
    "GET /api/system/config": ("KvRepo.get",),
    "GET /api/system/job-runs": ("OpsRepo.job_runs",),
    "GET /api/system/reconcile/runs": ("AccountRepo.reconcile_page",),
    "GET /api/system/reconcile/diffs": ("AccountRepo.diff_page",),
    "GET /api/system/broker-calls": ("BrokerLogRepo.page",),
    "GET /api/system/conformance": (
        "BrokerLogRepo.latest_conformance",
        "BrokerLogRepo.conformance_findings",
    ),
    "GET /api/system/fee-schedule": ("ReferenceRepo.fee_rows", "ReferenceRepo.tax_rows"),
}


@pytest.mark.parametrize("endpoint", list(DASHBOARD_READS))
def test_dashboard_reads_are_served_by_repository_methods(endpoint: str) -> None:
    for dotted in DASHBOARD_READS[endpoint]:
        repo_name, method = dotted.split(".")
        member = methods_of(REPOS[repo_name])[method]
        params = inspect.signature(member).parameters
        tx = params.get("tx")
        assert tx is None or tx.default is None, (
            f"{dotted}: 읽기는 트랜잭션 없이 부를 수 있어야 한다"
        )


def test_ledger_adjustments_can_be_read_back() -> None:
    """체결 없이 원장을 바꾼 유일한 흔적이라, 쓰기만 있고 읽기가 없으면 감사할 수 없다."""
    hints = typing.get_type_hints(methods_of(REPOS["AccountRepo"])["adjustments"])
    assert typing.get_origin(hints["return"]) is tuple


def test_services_that_write_inside_a_callers_transaction_take_tx_first() -> None:
    for proto, name in (
        (ports_services.EventPublisher, "append"),
        (ports_services.NotifierPort, "enqueue"),
    ):
        member = methods_of(proto)[name]
        found = _tx_parameter(member)
        assert found is not None
        assert found[0] == 0
        assert typing.get_type_hints(member)["tx"] is Tx


def test_manual_job_runs_can_name_their_slot() -> None:
    """수동 실행 명령은 `ids.manual_slot(command_id)`를 슬롯으로 넘긴다(명령 하나 = 실행 하나)."""
    member = methods_of(ports_services.SchedulerPort)["run_job"]
    params = list(inspect.signature(member).parameters.values())[1:]
    assert [(param.name, param.kind.name) for param in params] == [
        ("job_id", "POSITIONAL_OR_KEYWORD"),
        ("trigger", "POSITIONAL_OR_KEYWORD"),
        ("slot", "KEYWORD_ONLY"),
    ]
    assert params[1].default is JobTrigger.MANUAL
    assert params[2].default is None
    assert typing.get_type_hints(member)["slot"] == str | None
    assert "manual_slot" in (inspect.getdoc(member) or "")


def test_prompt_port_is_a_pure_renderer() -> None:
    """프롬프트 렌더링은 동기 순수 함수 셋이다(`agent`가 모델을 부르기 전에 쓴다)."""
    proto = ports_services.PromptPort
    assert sorted(methods_of(proto)) == ["render_day_block", "render_user", "system_version"]
    for member in methods_of(proto).values():
        assert not inspect.iscoroutinefunction(member)
    day = typing.get_type_hints(methods_of(proto)["render_day_block"])
    assert list(day) == [
        "trade_date",
        "session",
        "settings",
        "rates",
        "watchlist",
        "instruments",
        "return",
    ]
    assert day["settings"] is TraderSettings
    assert day["session"] is SessionInstants
    assert day["return"] is str
    user = typing.get_type_hints(methods_of(proto)["render_user"])
    assert user == {"context": CycleContext, "return": str}
    version = typing.get_type_hints(methods_of(proto)["system_version"])
    assert list(version) == ["day_block", "created_at", "return"]
    assert version["return"] is PromptVersion


def test_documented_edges_of_service_ports() -> None:
    """포트의 독스트링이 구현자에게 약속하는 경계값들."""
    tighten = inspect.getdoc(methods_of(ports_services.ProtectiveStopsPort)["tighten"]) or ""
    assert "0 이하" in tighten
    assert "avg_cost × (1 − new_stop_pct / 100)" in tighten
    launch = inspect.getdoc(methods_of(ports_services.RunControlPort)["launch"]) or ""
    for status in ("DONE", "FAILED", "WAITING_APPROVAL", "ABANDONED"):
        assert f"`{status}`" in launch
    decide = inspect.getdoc(methods_of(ports_services.DecisionModel)["decide_cycle"]) or ""
    assert "KV_LLM_BREAKER" in decide
    assert "agent.model_fallback" in decide
    for name in ("place_order", "cancel_order"):
        doc = inspect.getdoc(methods_of(ports_broker.BrokerPort)[name]) or ""
        assert "BrokerActionMismatch" in doc, name


def test_an_order_can_be_stopped_right_before_it_is_sent() -> None:
    """차례를 기다리는 동안 온 kill이 이긴다. 확인은 선택이고, 없으면 예전과 같다."""
    member = methods_of(ports_broker.BrokerPort)["place_order"]
    params = list(inspect.signature(member).parameters.values())[1:]
    assert [(param.name, param.kind.name) for param in params] == [
        ("request", "POSITIONAL_OR_KEYWORD"),
        ("deadline_at", "KEYWORD_ONLY"),
        ("may_send", "KEYWORD_ONLY"),
    ]
    assert params[2].default is None
    assert typing.get_type_hints(member)["may_send"] == Callable[[], bool] | None
    doc = inspect.getdoc(member) or ""
    assert "gate_closed" in doc
    assert "limiter_timeout" in doc
    runner = inspect.getdoc(methods_of(ports_broker.CallRunnerPort)["run_order"]) or ""
    assert "gate_closed" in runner
    # 취소는 위험을 줄이는 동작이라 이 확인을 받지 않는다.
    cancel = inspect.signature(methods_of(ports_broker.BrokerPort)["cancel_order"])
    assert "may_send" not in cancel.parameters


def test_cash_headroom_keeps_the_shortfall_that_available_cash_hides() -> None:
    proto = ports_services.PortfolioPort
    member = methods_of(proto)["cash_headroom"]
    assert inspect.iscoroutinefunction(member)
    assert typing.get_type_hints(member) == {"return": int}
    assert "max(0, cash_headroom)" in (inspect.getdoc(member) or "")
    fresh = inspect.getdoc(methods_of(proto)["ensure_fresh"]) or ""
    assert "`max_age_s=0`이면 언제나 대사를 한 번" in fresh


def test_database_port_is_the_single_write_entry() -> None:
    assert sorted(methods_of(DatabasePort)) == ["write"]
    signature = inspect.signature(methods_of(DatabasePort)["write"])
    params = list(signature.parameters.values())[1:]
    assert [(param.name, param.kind.name) for param in params] == [
        ("fn", "POSITIONAL_OR_KEYWORD"),
        ("durable", "KEYWORD_ONLY"),
        ("critical", "KEYWORD_ONLY"),
    ]
    assert params[1].default is False
    assert params[2].default is False
    assert inspect.iscoroutinefunction(methods_of(DatabasePort)["write"])


def test_kv_keys_are_unique_namespace_key_pairs() -> None:
    keys = {name: value for name, value in vars(ports_repos).items() if name.startswith("KV_")}
    assert sorted(keys) == [
        "KV_BROKER_LEARNED_LIMITS",
        "KV_BROKER_WIRE_SWITCHES",
        "KV_LLM_BREAKER",
        "KV_MARKET_OPEN_CONFIRMED",
        "KV_META_ACCOUNT",
        "KV_META_LEDGER_ID",
        "KV_META_PROFILE",
        "KV_META_STREAM_EPOCH",
        "KV_RISK_CANARY",
        "KV_SCHEDULER_PLAN",
        "KV_SYSTEM_CONFIG",
        "KV_TELEGRAM_UPDATE_OFFSET",
    ]
    assert len(set(keys.values())) == len(keys)
    for name, value in keys.items():
        assert isinstance(value, tuple), name
        assert len(value) == 2, name
        assert all(isinstance(part, str) and re.fullmatch(r"[a-z][a-z_]*", part) for part in value)
    assert keys["KV_META_PROFILE"] == ("meta", "profile")
    assert keys["KV_META_ACCOUNT"] == ("meta", "account")
    assert keys["KV_SYSTEM_CONFIG"] == ("system", "config")
    assert keys["KV_BROKER_WIRE_SWITCHES"] == ("broker", "wire_switches")


# --------------------------------------------------------------------------- core의 경계

ALLOWED_THIRD_PARTY = {"pydantic", "pydantic_settings"}
# 시각은 clock.py에서만, 난수·식별자는 ids.py에서만 만든다(테스트가 시간을 지배하려면 그래야 한다).
OWNERS_OF = {
    "asyncio": {"clock"},
    "time": {"clock"},
    "uuid": {"ids"},
    "secrets": {"ids"},
    "random": set(),
    "os": {"settings"},
    "threading": set(),
    "socket": set(),
    "subprocess": set(),
    "sqlite3": set(),
    "logging": set(),
}


def _imports(path: Path) -> list[tuple[str, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name}:{node.lineno} 상대 import 금지"
            assert node.module is not None
            found.append((node.module, node.lineno))
    return found


def test_core_module_map() -> None:
    assert CORE_MODULES == [
        "about",
        "clock",
        "commands",
        "enums",
        "errors",
        "events",
        "ids",
        "model",
        "models_account",
        "models_agent",
        "models_market",
        "models_ops",
        "models_trading",
        "money",
        "ports_broker",
        "ports_repos",
        "ports_services",
        "settings",
        "timeutil",
        "transitions",
    ]
    assert sorted(path.name for path in CORE_DIR.iterdir() if path.suffix == ".py") == sorted(
        [f"{name}.py" for name in CORE_MODULES] + ["__init__.py"]
    )


def test_core_init_is_empty() -> None:
    """재수출 금지: 항상 모듈 전체 경로로 import한다."""
    assert (CORE_DIR / "__init__.py").read_bytes() == b""


@pytest.mark.parametrize("name", CORE_MODULES)
def test_core_imports_only_stdlib_pydantic_and_itself(name: str) -> None:
    for module, lineno in _imports(CORE_DIR / f"{name}.py"):
        top = module.split(".")[0]
        where = f"{name}.py:{lineno} import {module}"
        if top == "kiwoom_agent":
            assert module.startswith("kiwoom_agent.core."), where
            assert module.removeprefix("kiwoom_agent.core.") in CORE_MODULES, where
        elif top in sys.stdlib_module_names:
            owners = OWNERS_OF.get(top)
            assert owners is None or name in owners, where
        else:
            assert top in ALLOWED_THIRD_PARTY, where


@pytest.mark.parametrize("name", CORE_MODULES)
def test_core_module_has_a_korean_docstring(name: str) -> None:
    doc = load(name).__doc__
    assert doc
    assert re.search(r"[가-힣]", doc)


@pytest.mark.parametrize("name", [name for name in CORE_MODULES if name not in {"clock", "ids"}])
def test_wall_clock_and_randomness_have_single_owners(name: str) -> None:
    source = (CORE_DIR / f"{name}.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden = {"now", "utcnow", "today", "fromtimestamp", "monotonic", "perf_counter", "uuid4"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in forbidden or not isinstance(
                node.func.value, ast.Name | ast.Attribute
            ), f"{name}.py:{node.lineno} {ast.unparse(node.func)}"


def test_core_has_no_dependency_cycles_through_ports() -> None:
    """모델은 포트를 모른다. 포트만 모델을 안다."""
    for name in CORE_MODULES:
        if name.startswith("ports_"):
            continue
        for module, _ in _imports(CORE_DIR / f"{name}.py"):
            assert not module.startswith("kiwoom_agent.core.ports_"), f"{name} -> {module}"


def test_importing_core_pulls_in_no_io_stack_and_starts_nothing() -> None:
    """새 인터프리터에서 core 전체를 import해 본다(다른 테스트가 올린 모듈과 섞이지 않게)."""
    forbidden = [
        "aiosqlite",
        "anthropic",
        "apscheduler",
        "fastapi",
        "httpcore",
        "httpx",
        "langchain_core",
        "langgraph",
        "openai",
        "sqlite3",
        "starlette",
        "structlog",
        "telegram",
        "uvicorn",
        "websockets",
    ]
    code = "\n".join(
        [
            "import asyncio, importlib, sys, threading",
            f"for name in {CORE_MODULES!r}:",
            "    importlib.import_module('kiwoom_agent.core.' + name)",
            f"loaded = sorted(m for m in {forbidden!r} if m in sys.modules)",
            "assert loaded == [], loaded",
            "assert threading.active_count() == 1",
            "assert asyncio.all_tasks.__module__",
            "print('ok')",
        ]
    )
    env = {
        "PYTHONPATH": os.pathsep.join(path for path in sys.path if path),
        "PATH": os.environ.get("PATH", ""),
    }
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
        env=env,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "ok"


def test_registries_are_read_only() -> None:
    """공유 표는 읽기 전용이다. 한 모듈이 고치면 다른 모듈의 판단이 달라진다."""
    events = load("events")
    commands = load("commands")
    settings = load("settings")
    transitions = load("transitions")
    for registry in (
        events.EVENT_CATALOGUE,
        commands.COMMAND_CATALOGUE,
        settings.RUNTIME_SETTING_SPECS,
        settings.HARD_LIMITS,
        transitions.INTENT_TRANSITIONS,
        transitions.ORDER_TRANSITIONS,
        transitions.TRADING_TRANSITIONS,
    ):
        assert isinstance(registry, MappingProxyType)

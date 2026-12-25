"""경로 계약과 OpenAPI 문서(api.md 4절, 10.1절, 10.6절, 12.1절).

아래 표는 문서에서 옮겨 적은 것이다. 코드에서 뽑으면 틀린 계약도 자기 자신과는 언제나 같다. 처리
함수의 본문은 보지 않으므로 뒤 패키지가 스텁을 채워도 이 검사는 그대로 통과해야 한다.
"""

import ast
import inspect
import json
import re
from collections.abc import AsyncIterator, Callable, Iterator, MutableMapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, NamedTuple

import pytest
from fastapi import FastAPI, Request
from fastapi.routing import iter_route_contexts
from pydantic import BaseModel, PlainSerializer
from starlette.routing import compile_path

from kiwoom_agent.api import openapi, schemas
from kiwoom_agent.core.about import CONTRACT_VERSION
from kiwoom_agent.core.commands import COMMAND_CATALOGUE
from kiwoom_agent.core.errors import ContractError

_ROOT = Path(__file__).resolve().parents[3]
_REF = "#/components/schemas/"

# 메서드, 경로, operation_id, 성공 응답 모델, 본문 모델(없으면 -).
_ROUTES = """
GET  /healthz                                         healthz                HealthOut            -
GET  /readyz                                          readyz                 ReadyOut             -
POST /api/auth/login                                  login                  SessionOut           LoginIn
POST /api/auth/logout                                 logout                 OkOut                -
GET  /api/auth/session                                get_session            SessionOut           -
GET  /api/meta                                        get_meta               MetaOut              -
GET  /api/stream                                      stream                 -                    -
GET  /api/overview                                    get_overview           OverviewOut          -
GET  /api/equity                                      get_equity             EquityPointList      -
GET  /api/performance/daily                           list_daily_performance DailySummaryList     -
GET  /api/positions                                   list_positions         PositionList         -
GET  /api/positions/{symbol}                          get_position           PositionDetailOut    -
POST /api/positions/{symbol}/exit                     exit_position          CommandOut           ManualExitIn
GET  /api/intents                                     list_intents           IntentPage           -
GET  /api/intents/{intent_id}                         get_intent             IntentDetailOut      -
GET  /api/orders                                      list_orders            OrderPage            -
GET  /api/orders/{order_id}                           get_order              OrderDetailOut       -
GET  /api/fills                                       list_fills             FillPage             -
POST /api/orders/{order_id}/cancel                    cancel_order           CommandOut           CommandIn
POST /api/orders/cancel-all                           cancel_all_orders      CommandOut           CancelAllIn
POST /api/orders/{order_id}/resolve                   resolve_order          CommandOut           ResolveOrderIn
GET  /api/runs                                        list_runs              RunPage              -
GET  /api/runs/{run_id}                               get_run                RunDetailOut         -
GET  /api/runs/{run_id}/snapshot                      get_run_snapshot       SnapshotOut          -
GET  /api/llm-calls/{id}                              get_llm_call           LlmCallOut           -
GET  /api/llm/usage                                   get_llm_usage          LlmUsageOut          -
POST /api/agent/run-now                               run_agent_now          CommandOut           CommandIn
GET  /api/approvals                                   list_approvals         ApprovalPage         -
GET  /api/approvals/{approval_id}                     get_approval           ApprovalDetailOut    -
POST /api/approvals/{approval_id}/decision            decide_approval        CommandOut           ApprovalDecisionIn
GET  /api/market/session                              get_market_session     MarketSessionOut     -
GET  /api/market/calendar                             get_market_calendar    CalendarOut          -
POST /api/market/calendar/{date}                      set_market_day         CommandOut           CalendarDayIn
GET  /api/market/watchlist                            get_watchlist          WatchlistOut         -
GET  /api/market/quotes                               list_quotes            QuoteList            -
GET  /api/market/instruments/{symbol}                 get_instrument         InstrumentDetailOut  -
GET  /api/market/candles/{symbol}                     list_candles           CandleList           -
GET  /api/market/markers/{symbol}                     list_markers           MarkerList           -
GET  /api/control/state                               get_control_state      ControlStateOut      -
POST /api/control/kill                                kill_trading           CommandOut           ReasonIn
POST /api/control/pause                               pause_trading          CommandOut           ReasonIn
POST /api/control/resume                              resume_trading         CommandOut           ResumeIn
POST /api/control/reset                               reset_trading          CommandOut           ResetIn
POST /api/control/flatten                             flatten_positions      CommandOut           FlattenIn
GET  /api/risk/status                                 get_risk_status        RiskStatusOut        -
GET  /api/risk/blocks                                 list_blocks            BlockList            -
POST /api/risk/blocks                                 block_symbol           CommandOut           BlockIn
POST /api/risk/blocks/{symbol}/clear                  unblock_symbol         CommandOut           UnblockIn
GET  /api/settings/runtime                            get_runtime_settings   RuntimeSettingsOut   -
POST /api/settings/runtime/{key}                      set_runtime_setting    CommandOut           SettingSetIn
GET  /api/events                                      list_events            EventPage            -
GET  /api/audit                                       list_audit             AuditPage            -
GET  /api/commands                                    list_commands          CommandPage          -
GET  /api/commands/{id}                               get_command            CommandOut           -
GET  /api/notifications                               list_notifications     NotificationPage     -
GET  /api/reports                                     list_reports           ReportList           -
GET  /api/reports/{trade_date}                        get_report             DailyReportOut       -
GET  /api/artifacts                                   list_artifacts         ArtifactList         -
GET  /api/artifacts/{id}/download                     download_artifact      -                    -
POST /api/reports/export                              export_reports         CommandOut           ExportIn
GET  /api/system/status                               get_system_status      SystemStatusOut      -
GET  /api/system/config                               get_system_config      SystemConfigOut      -
GET  /api/system/jobs                                 list_jobs              JobsOut              -
GET  /api/system/job-runs                             list_job_runs          JobRunList           -
POST /api/system/jobs/{job_id}/run                    run_job                CommandOut           CommandIn
GET  /api/system/reconcile/runs                       list_reconcile_runs    ReconcileRunPage     -
GET  /api/system/reconcile/diffs                      list_reconcile_diffs   ReconcileDiffPage    -
POST /api/system/reconcile/run                        run_reconcile          CommandOut           ReconcileRunIn
POST /api/system/reconcile/diffs/{diff_id}/resolve    resolve_reconcile_diff CommandOut           ResolveDiffIn
GET  /api/system/broker-calls                         list_broker_calls      BrokerCallPage       -
GET  /api/system/wire-assumptions                     get_wire_assumptions   WireAssumptionsOut   -
GET  /api/system/conformance                          get_conformance        ConformanceOut       -
GET  /api/system/fee-schedule                         get_fee_schedule       FeeScheduleOut       -
GET  /api/system/backups                              list_backups           BackupList           -
POST /api/system/backups/run                          run_backup             CommandOut           CommandIn
POST /api/system/notify-test                          send_notify_test       CommandOut           CommandIn
"""  # noqa: E501 — 문서의 표와 나란히 놓고 읽는 표다

# 질의 매개변수(여기 없는 경로에는 질의가 없다). 표기는 `이름:타입`이고 `[]`는 반복, `=`은 기본값,
# `!`는 필수다. 둘 다 없으면 선택이고 생략하면 null이다.
_PAGE = "cursor:string limit:integer"
_QUERIES = {
    "stream": "last_event_id:string",
    "get_equity": "from:date to:date",
    "list_daily_performance": "from:date to:date",
    "list_positions": "include_closed:boolean=false",
    "list_intents": (
        "states:IntentState[] purposes:IntentPurpose[] sources:IntentSource[] symbol:Symbol"
        f" run_id:string trade_date:date {_PAGE}"
    ),
    "list_orders": (
        "states:OrderState[] live:boolean=false purposes:IntentPurpose[] symbol:Symbol side:Side"
        f" intent_id:string trade_date:date needs_operator:boolean {_PAGE}"
    ),
    "list_fills": (
        f"symbol:Symbol side:Side trade_date:date order_id:integer intent_id:string {_PAGE}"
    ),
    "list_runs": f"trade_date:date kind:RunKind statuses:RunStatus[] {_PAGE}",
    "get_llm_usage": "from:date to:date",
    "list_approvals": f"status:ApprovalStatusQuery=pending {_PAGE}",
    "get_market_calendar": "year:integer",
    "list_quotes": "symbols:string",
    "list_candles": "interval:BarInterval! from:date-time to:date-time limit:integer=300",
    "list_markers": "from:date-time to:date-time limit:integer=500",
    "list_blocks": "symbol:Symbol",
    "list_events": (
        "after_id:integer types:string[] topics:string[] severity:Severity symbol:Symbol"
        f" subject:string correlation:string trade_date:date {_PAGE}"
    ),
    "list_audit": f"actor:string action_prefix:string outcome:AuditOutcome {_PAGE}",
    "list_commands": f"statuses:CommandStatus[] types:string[] source:CommandSource {_PAGE}",
    "get_command": "wait_ms:integer=0",
    "list_notifications": f"statuses:NotificationStatus[] kind:string approval_id:string {_PAGE}",
    "list_artifacts": "kinds:ArtifactKind[] trade_date:date",
    "list_job_runs": "trade_date:date job_id:JobId",
    "list_reconcile_runs": f"scope:ReconcileScope {_PAGE}",
    "list_reconcile_diffs": f"open_only:boolean=false reconcile_id:integer {_PAGE}",
    "list_broker_calls": (
        f"api_id:string order_id:integer errors_only:boolean=false bodies:boolean=false {_PAGE}"
    ),
}

_ROW_ID = {"type": "integer", "exclusiveMinimum": 0, "maximum": 2**53 - 1}
_SYMBOL = {"type": "string", "pattern": "^[0-9A-Z]{6}$"}


class _Row(NamedTuple):
    method: str
    path: str
    operation: str
    response: str
    body: str


def _expected_rows() -> set[_Row]:
    return {_Row(*line.split()) for line in _ROUTES.split("\n") if line}


# --------------------------------------------------------------------------- 도우미


@pytest.fixture(scope="module")
def app() -> FastAPI:
    return openapi.contract_app()


@pytest.fixture(scope="module")
def document() -> dict[str, Any]:
    """문서 하나를 만드는 데 0.5초쯤 걸려 모듈에서 한 번만 만든다. 고치지 않는다."""
    return openapi.build_openapi()


def _operations(document: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, methods in document["paths"].items():
        for method, operation in methods.items():
            yield method.upper(), path, operation


def _by_id(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {operation["operationId"]: operation for _, _, operation in _operations(document)}


def _json_model(container: dict[str, Any]) -> str:
    """JSON 본문·응답이 가리키는 모델 이름. JSON이 아니면 `-`."""
    schema = container.get("content", {}).get("application/json", {}).get("schema", {})
    return str(schema.get("$ref", "-")).removeprefix(_REF)


def _parameters(operation: dict[str, Any], where: str) -> dict[str, dict[str, Any]]:
    return {p["name"]: p for p in operation.get("parameters", ()) if p["in"] == where}


def _notation(parameter: dict[str, Any]) -> str:
    """매개변수 하나를 `_QUERIES`의 표기로 적는다."""
    schema = parameter["schema"]
    options = [option for option in schema.get("anyOf", [schema]) if option != {"type": "null"}]
    assert len(options) == 1, parameter["name"]
    # 널을 받지 않으면서 기본값도 없는 선택 매개변수는 없다.
    assert "anyOf" in schema or "default" in schema or parameter["required"], parameter["name"]

    option, repeated = options[0], ""
    if option.get("type") == "array":
        option, repeated = option["items"], "[]"
    if "$ref" in option:
        kind = option["$ref"].removeprefix(_REF)
    elif option.get("pattern") == _SYMBOL["pattern"]:
        kind = "Symbol"
    else:
        kind = option.get("format", option["type"])
    default = f"={json.dumps(schema['default']).strip('"')}" if "default" in schema else ""
    required = "!" if parameter["required"] else ""
    return f"{parameter['name']}:{kind}{repeated}{default}{required}"


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


# --------------------------------------------------------------------------- 경로


def test_route_table_complete(document: dict[str, Any]) -> None:
    expected = _expected_rows()
    assert len(expected) == 76

    actual = [
        _Row(
            method,
            path,
            operation["operationId"],
            _json_model(operation["responses"]["200"]),
            _json_model(operation.get("requestBody", {})),
        )
        for method, path, operation in _operations(document)
    ]

    assert set(actual) == expected
    assert len({row.operation for row in actual}) == len(actual) == 76


def test_handlers_follow_the_stub_rules(app: FastAPI) -> None:
    contexts = list(iter_route_contexts(app.routes))
    assert len(contexts) == 76
    for context in contexts:
        endpoint = context.endpoint
        first = next(iter(inspect.signature(endpoint).parameters.values()))
        assert (first.name, first.annotation) == ("request", Request), context.name
        # 의존성을 Depends로 받으면 OpenAPI가 구현에 따라 달라진다.
        assert context.route.dependant.dependencies == [], context.name
        assert endpoint.__name__ == context.name


def test_fixed_paths_are_not_shadowed(app: FastAPI) -> None:
    """`/orders/cancel-all`이 먼저 선언된 `/orders/{order_id}`에 잡히면 안 된다."""
    paths = [context.path for context in iter_route_contexts(app.routes)]
    for index, path in enumerate(paths):
        for earlier in paths[:index]:
            if "{" not in path and "{" in earlier:
                assert compile_path(earlier)[0].match(path) is None, (earlier, path)


def test_query_parameters(document: dict[str, Any]) -> None:
    queries = {
        name: " ".join(map(_notation, _parameters(operation, "query").values()))
        for name, operation in _by_id(document).items()
    }
    assert {name: query for name, query in queries.items() if query} == _QUERIES


@pytest.mark.parametrize(
    ("operation", "where", "name", "schema"),
    [
        ("stream", "query", "last_event_id", {"type": "string", "maxLength": 64}),
        ("list_orders", "query", "cursor", {"maxLength": 256, "pattern": "^[A-Za-z0-9_-]+$"}),
        ("list_orders", "query", "limit", {"type": "integer", "minimum": 1}),
        ("list_orders", "query", "symbol", _SYMBOL),
        ("list_candles", "query", "limit", {"minimum": 1, "maximum": 1000, "default": 300}),
        ("list_markers", "query", "limit", {"minimum": 1, "maximum": 2000, "default": 500}),
        ("get_market_calendar", "query", "year", {"minimum": 2000, "maximum": 2100}),
        ("get_command", "query", "wait_ms", {"minimum": 0, "maximum": 10_000, "default": 0}),
        ("list_events", "query", "after_id", {"type": "integer", "minimum": 0}),
        ("list_fills", "query", "order_id", _ROW_ID),
        ("list_broker_calls", "query", "order_id", _ROW_ID),
        ("list_reconcile_diffs", "query", "reconcile_id", _ROW_ID),
        ("get_position", "path", "symbol", _SYMBOL),
        ("get_run", "path", "run_id", {"type": "string", "minLength": 1, "maxLength": 200}),
        ("get_order", "path", "order_id", _ROW_ID),
        ("get_command", "path", "id", _ROW_ID),
        ("resolve_reconcile_diff", "path", "diff_id", _ROW_ID),
        ("set_market_day", "path", "date", {"type": "string", "format": "date"}),
    ],
)
def test_parameter_rules(
    document: dict[str, Any], operation: str, where: str, name: str, schema: dict[str, Any]
) -> None:
    declared = _parameters(_by_id(document)[operation], where)[name]["schema"]
    options = [option for option in declared.get("anyOf", ()) if option != {"type": "null"}]
    flat = {**declared, **(options[0] if options else {})}
    assert {key: flat.get(key) for key in schema} == schema


async def _get(app: FastAPI, path: str, query: str) -> int:
    """앱에 GET 하나를 보내고 상태 코드를 돌려준다."""
    sent: list[MutableMapping[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "query_string": query.encode(),
        "headers": [],
    }
    await app(scope, receive, send)
    return int(sent[0]["status"])


@pytest.mark.parametrize("name", ["from", "to"])
@pytest.mark.parametrize(
    ("path", "suffix"),
    [
        ("/api/equity", ""),
        ("/api/performance/daily", ""),
        ("/api/llm/usage", ""),
        ("/api/market/candles/005930", "T00:00:00%2B09:00&interval=1m"),
        ("/api/market/markers/005930", "T23:59:59-09:00"),
    ],
)
async def test_ranges_far_from_today_are_rejected_at_the_door(
    app: FastAPI, path: str, suffix: str, name: str
) -> None:
    """끝값 근처의 날짜는 UTC 변환과 기본 구간 계산이 OverflowError(500)를 낸다."""
    for day in ("0001-01-01", "1999-12-30", "2101-01-02", "9999-12-31"):
        assert await _get(app, path, f"{name}={day}{suffix}") == 422, day


def test_error_responses(document: dict[str, Any]) -> None:
    """모든 경로가 같은 봉투를 선언한다. 로그인의 429와 명령의 428만 더 있다."""
    extra = {"login": {"429"}} | {
        row.operation: {"428"}
        for row in _expected_rows()
        if (row.method, row.response) == ("POST", "CommandOut")
    }
    for name, operation in _by_id(document).items():
        errors = {code: body for code, body in operation["responses"].items() if code >= "400"}
        common = {"400", "401", "403", "404", "409", "422", "503"}
        assert set(errors) == common | extra.get(name, set()), name
        # 스트림 경로의 오류만 매체 형식이 text/event-stream으로 적힌다. 모델은 같다.
        contents = [content for body in errors.values() for content in body["content"].values()]
        assert {content["schema"]["$ref"] for content in contents} == {f"{_REF}ErrorOut"}, name


def test_command_routes_cover_catalogue(document: dict[str, Any]) -> None:
    components = document["components"]["schemas"]
    described = []
    for method, _, operation in _operations(document):
        name = operation["operationId"]
        is_command = method == "POST" and _json_model(operation["responses"]["200"]) == "CommandOut"
        headers = {n: p["required"] for n, p in _parameters(operation, "header").items()}
        # 키가 없으면 FastAPI의 422가 아니라 428로 답하므로 헤더는 선택으로 선언한다.
        assert headers == ({"Idempotency-Key": False} if is_command else {}), name
        if is_command:
            assert _json_model(operation["responses"]["202"]) == "CommandOut", name
            assert _json_model(operation["responses"]["428"]) == "ErrorOut", name
            body = components[_json_model(operation["requestBody"])]
            assert "expect" in body["required"], name
            # 처리 함수의 설명은 "명령 `<type>`: …"으로 시작한다.
            described += re.findall(r"^명령 `([a-z_.]+)`", operation["description"])

    assert len(described) == 21
    assert set(described) == set(COMMAND_CATALOGUE)


def test_command_bodies_carry_their_payload(document: dict[str, Any]) -> None:
    """core의 payload에 필수 필드가 생겼는데 요청 모델이 그대로면 그 명령은 영영 거절된다."""
    components = document["components"]["schemas"]
    checked = 0
    for name, operation in _by_id(document).items():
        found = re.match(r"명령 `([a-z_.]+)`", operation["description"])
        if found is None:
            continue
        fields = COMMAND_CATALOGUE[found[1]].payload_model.model_fields
        body = components[_json_model(operation["requestBody"])]["properties"]
        # 버전을 비교하는 명령은 버전이 필수인 expect를 쓴다.
        versioned = "expect_version" in fields
        expect = "ExpectVersionIn" if versioned else "ExpectIn"
        assert body["expect"] == {"$ref": _REF + expect}, name

        carried = set(body) | set(_parameters(operation, "path"))
        carried |= {"expect_version"} if versioned else set()
        assert {key for key, field in fields.items() if field.is_required()} <= carried, name
        checked += 1
    assert checked == 21


def test_every_route_is_described_in_korean(document: dict[str, Any]) -> None:
    for name, operation in _by_id(document).items():
        assert re.search(r"[가-힣]", operation["description"]), name


def test_non_json_responses(document: dict[str, Any]) -> None:
    operations = _by_id(document)
    assert set(operations["stream"]["responses"]["200"]["content"]) == {"text/event-stream"}
    assert set(operations["download_artifact"]["responses"]["200"]["content"]) == {
        "text/markdown",
        "text/csv",
        "application/x-ndjson",
    }


# --------------------------------------------------------------------------- 문서


def test_openapi_deterministic(document: dict[str, Any]) -> None:
    assert openapi.render_openapi() == openapi.render_openapi(document)

    assert (document["info"]["title"], document["info"]["version"]) == (
        "kiwoom-agent API",
        CONTRACT_VERSION,
    )
    names = set(document["components"]["schemas"])
    assert names.isdisjoint({"HTTPValidationError", "ValidationError"})
    assert {model.__name__ for model in schemas.STREAM_FRAME_MODELS} <= names
    # 같은 모델이 입력용·출력용 둘로 나뉘면 화면이 고를 타입이 둘이 된다.
    assert [name for name in names if name.endswith(("-Input", "-Output"))] == []


def test_every_reference_resolves(document: dict[str, Any]) -> None:
    refs = {node["$ref"] for node in _walk(document) if isinstance(node.get("$ref"), str)}
    assert {ref.removeprefix(_REF) for ref in refs} <= set(document["components"]["schemas"])


def test_response_schemas_have_no_optional_fields(document: dict[str, Any]) -> None:
    """생성된 타입에 `?`가 생기면 화면이 없는 값과 null을 따로 다뤄야 한다."""
    requests = {row.body for row in _expected_rows()} | {"ExpectIn", "ExpectVersionIn"}
    checked = 0
    for name, schema in document["components"]["schemas"].items():
        if "properties" in schema and name not in requests:
            assert set(schema["required"]) == set(schema["properties"]), name
            assert schema["additionalProperties"] is False, name
            checked += 1
    assert checked > 90


def test_json_value_type_survives_type_generation(document: dict[str, Any]) -> None:
    """배열의 원소가 자기 자신을 가리키면 TypeScript가 타입 전체를 any로 만든다."""
    options = document["components"]["schemas"]["JsonPlain"]["anyOf"]
    assert [option["items"] for option in options if option.get("type") == "array"] == [{}]
    assert {option.get("type") for option in options} == {
        "string",
        "integer",
        "boolean",
        "null",
        "array",
        "object",
    }


def test_same_name_for_different_schemas_is_an_error() -> None:
    class TickFrame(BaseModel):
        other: int

    app = openapi.new_fastapi()

    @app.get("/clash")
    async def clash() -> TickFrame:
        raise NotImplementedError

    with pytest.raises(ContractError, match="TickFrame"):
        openapi.build_openapi(app)


def test_split_schema_that_really_differs_is_an_error() -> None:
    class Split(BaseModel):
        value: Annotated[int, PlainSerializer(str, return_type=str)]

    app = openapi.new_fastapi()

    @app.post("/split")
    async def split(body: Split) -> Split:
        raise NotImplementedError

    with pytest.raises(ContractError, match="Split"):
        openapi.build_openapi(app)


def test_openapi_file_up_to_date() -> None:
    assert openapi.check_openapi(_ROOT / "web/openapi.json"), (
        "스텁이나 스키마가 바뀌었다. schemas.py → openapi.json → schema.d.ts → 픽스처 순서로 "
        "다시 만든다(docs/modules/W0-05.md)"
    )


def test_command_catalogue_file_up_to_date() -> None:
    path = _ROOT / "web/src/api/fixtures/command_catalogue.json"
    assert openapi.check_command_catalogue(path)

    items = json.loads(path.read_text(encoding="utf-8"))
    types = [item["type"] for item in items]
    assert len(types) == 21
    assert types == sorted(COMMAND_CATALOGUE)


@pytest.mark.parametrize(
    ("render", "write", "check"),
    [
        ("render_openapi", openapi.write_openapi, openapi.check_openapi),
        (
            "render_command_catalogue",
            openapi.write_command_catalogue,
            openapi.check_command_catalogue,
        ),
    ],
    ids=["openapi", "catalogue"],
)
def test_generated_files_are_written_only_when_stale(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    render: str,
    write: Callable[[Path], bool],
    check: Callable[[Path], bool],
) -> None:
    monkeypatch.setattr(openapi, render, lambda: '{"한글": 1}\n')
    path = tmp_path / "web" / "generated.json"  # 폴더가 없어도 만든다

    assert check(path) is False
    assert write(path) is True
    assert path.read_bytes() == '{"한글": 1}\n'.encode()
    assert (check(path), write(path)) == (True, False)

    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert (check(path), write(path), check(path)) == (False, True, True)


# --------------------------------------------------------------------------- 앱 설정


@pytest.mark.parametrize(
    ("enabled", "docs", "document_url"),
    [(False, None, None), (True, "/api/docs", "/api/openapi.json")],
)
def test_docs_are_served_only_when_enabled(
    enabled: bool, docs: str | None, document_url: str | None
) -> None:
    app = openapi.new_fastapi(docs_enabled=enabled)
    assert (app.docs_url, app.openapi_url, app.redoc_url) == (docs, document_url, None)


async def test_lifespan_is_passed_on() -> None:
    seen: list[str] = []

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        seen.append("start")
        yield
        seen.append("stop")

    app = openapi.new_fastapi(lifespan=lifespan)
    async with app.router.lifespan_context(app):
        assert seen == ["start"]
    assert seen == ["start", "stop"]


def test_no_future_annotations() -> None:
    """미룬 주석은 FastAPI가 경로 함수의 타입을 읽지 못하게 만든다(api.md 2.7절)."""
    sources = sorted((_ROOT / "src/kiwoom_agent/api").glob("*.py"))
    assert len(sources) >= 11
    offenders = [
        path.name
        for path in sources
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ImportFrom) and node.module == "__future__"
    ]
    assert offenders == []

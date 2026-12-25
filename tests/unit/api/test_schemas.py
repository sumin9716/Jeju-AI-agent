"""와이어 계약 모델: core 투영, 기본값 금지, 오류 코드표, 파생 필드(api.md 2절, 3절, 12.1절).

실제 core 값을 손으로 쉰 개 넘게 적는 대신, 필드 타입만 보고 값을 만드는 작은 표본기를 쓴다. 숫자와
글자는 매번 다른 값이라 필드가 서로 바뀌어 담겨도 드러난다.
"""

import inspect
import re
import types
import typing
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal, get_args, get_origin

import annotated_types
import pytest
from pydantic import AwareDatetime, BaseModel, TypeAdapter, ValidationError
from pydantic_core import to_jsonable_python

from kiwoom_agent.api import schemas as wire
from kiwoom_agent.api.schemas import (
    ERROR_MESSAGES_KO,
    ERROR_STATUS,
    PROJECTIONS,
    ApiError,
    ApiModel,
    ErrorCode,
)
from kiwoom_agent.core.enums import (
    ApprovalStatus,
    DecisionStatus,
    OrderState,
    SettingSource,
    StateReason,
    TradingState,
)
from kiwoom_agent.core.model import JsonObject, JsonPlain, Value
from kiwoom_agent.core.models_account import AccountSnapshot, DailySummary, EquityPoint, SymbolBlock
from kiwoom_agent.core.models_agent import (
    ContextSnapshot,
    DecisionItem,
    ModelCall,
    OutcomeLabel,
    PromptVersion,
)
from kiwoom_agent.core.models_market import Bar, Quote
from kiwoom_agent.core.models_ops import BrokerCallLog, CommandRecord, DailyReport
from kiwoom_agent.core.models_trading import Order
from kiwoom_agent.core.settings import RUNTIME_SETTING_SPECS, setting_catalogue
from kiwoom_agent.core.transitions import REASON_RULES

_AT = datetime(2026, 12, 23, 0, 10, 0, 120000, tzinfo=UTC)

# --------------------------------------------------------------------------- 표본기

_BY_PATTERN = {
    r"^[0-9A-Z]{6}$": "005930",
    r"^([01]\d|2[0-3]):[0-5]\d$": "09:00",
    r"^[0-9a-f]{64}$": "ab" * 32,
    r"^[0-9a-f]{8}$": "0a1b2c3d",
}


class _Sampler:
    """타입을 보고 값을 만든다. `full`이 거짓이면 선택 필드는 None, 모음은 비어 있다."""

    def __init__(self, *, full: bool) -> None:
        self.full = full
        self._n = 0

    def _next(self) -> int:
        self._n += 1
        return self._n

    def value(self, tp: Any, meta: tuple[Any, ...] = ()) -> Any:
        if isinstance(tp, typing.TypeAliasType):
            assert tp in (JsonObject, JsonPlain)
            return {"k": [self._next(), "x", None]}
        origin, args = get_origin(tp), get_args(tp)
        if origin is Annotated:
            return self.value(args[0], (*args[1:], *meta))
        if origin in (typing.Union, types.UnionType):
            if type(None) in args and not self.full:
                return None
            return self.value(next(arg for arg in args if arg is not type(None)), meta)
        if origin in (tuple, Iterable):
            return (self.value(args[0]),) if self.full else ()
        if origin is dict:
            return {"gather": self._next()} if self.full else {}
        if origin is Literal:
            return args[0]
        return self._scalar(tp, meta)

    def _scalar(self, tp: Any, meta: tuple[Any, ...]) -> Any:
        if tp is bool:
            return self.full
        if tp is int:
            return self._next()
        if tp is str:
            patterns = [getattr(m, "pattern", None) for m in meta]
            pattern = next((p for p in patterns if p is not None), None)
            return _BY_PATTERN[pattern] if pattern is not None else f"글자{self._next()}"
        if tp is Decimal:
            return Decimal(self._next()) + Decimal("0.25")
        if tp is date:
            return date(2026, 12, 23) + timedelta(days=self._next())
        if tp in (datetime, AwareDatetime):
            return _AT + timedelta(seconds=self._next())
        if issubclass(tp, StrEnum):
            return next(iter(tp))
        assert issubclass(tp, BaseModel), tp
        return self.model(tp)

    def model[M: BaseModel](self, cls: type[M], **over: Any) -> M:
        """검증 없이 만든 원본. 모순된 조합을 막는 core의 규칙은 여기서 볼 것이 아니다."""
        values = {
            name: self.value(field.annotation, tuple(field.metadata))
            for name, field in cls.model_fields.items()
            if name not in over
        }
        return cls.model_construct(**values, **over)

    def keywords(self, of: Any) -> dict[str, Any]:
        """`of`의 키워드 인자마다 그 타입의 값."""
        return {
            name: self.value(param.annotation)
            for name, param in inspect.signature(of).parameters.items()
            if param.kind is inspect.Parameter.KEYWORD_ONLY
        }


def _wire_models() -> list[type[ApiModel]]:
    found = [
        value
        for value in vars(wire).values()
        if isinstance(value, type) and issubclass(value, ApiModel) and value is not ApiModel
    ]
    assert len(found) > 100  # 모으는 방법이 깨지면 아래 검사가 모두 헛돈다
    return found


_MODELS = _wire_models()
_REQUESTS = [model for model in _MODELS if model.__name__.endswith("In")]
_RESPONSES = [model for model in _MODELS if model not in _REQUESTS]


def _name(value: object) -> str:
    return value.__name__ if isinstance(value, type) else str(value)


# --------------------------------------------------------------------------- 투영


def _shape(tp: Any) -> Any:
    """비교용 타입 모양. 중첩된 `*Out`은 그 원본 모델로 되돌린다."""
    if isinstance(tp, type) and tp in PROJECTIONS:
        return PROJECTIONS[tp].source
    args = get_args(tp)
    if get_origin(tp) is Annotated:
        return (_shape(args[0]), *args[1:])
    return (get_origin(tp), *(_shape(arg) for arg in args)) if args else tp


# 범위와 길이는 core가 이미 검증한 값에 대한 것이라 응답 모델이 되풀이하지 않아도 된다.
_LIMITS = (
    annotated_types.Ge,
    annotated_types.Gt,
    annotated_types.Le,
    annotated_types.Lt,
    annotated_types.MaxLen,
)


def _field_type(model: type[BaseModel], name: str) -> Any:
    """필드의 타입과, 값의 형식을 바꾸는 규칙(검증기·직렬화기·패턴)."""
    field = model.model_fields[name]
    return _shape(field.annotation), [m for m in field.metadata if not isinstance(m, _LIMITS)]


@pytest.mark.parametrize("out", PROJECTIONS, ids=_name)
def test_projection_parity(out: type[ApiModel]) -> None:
    projection = PROJECTIONS[out]
    source = set(projection.source.model_fields)

    assert projection.drop <= source, "원본에 없는 필드를 뺀다고 적었다"
    assert set(out.model_fields) == (source - projection.drop) | projection.add
    for name in set(out.model_fields) - projection.add:
        assert _field_type(out, name) == _field_type(projection.source, name), name


def test_every_projection_constructor_is_in_the_table() -> None:
    """core 모델을 옮기는 `of`가 표에 빠지면 위의 검사가 그 모델을 보지 못한다."""
    from_core = set()
    for model in _MODELS:
        if "of" in vars(model):
            first = next(iter(inspect.signature(model.of).parameters.values()))
            if isinstance(first.annotation, type) and issubclass(first.annotation, Value):
                from_core.add(model)
                assert PROJECTIONS[model].source is first.annotation, model.__name__
    # CommandRowOut은 CommandOut의 `of`를 물려받는다.
    assert from_core == set(PROJECTIONS) - {wire.CommandRowOut}


@pytest.mark.parametrize("full", [True, False], ids=["full", "minimal"])
@pytest.mark.parametrize("out", PROJECTIONS, ids=_name)
def test_of_carries_every_field(out: Any, full: bool) -> None:
    """같은 이름의 필드는 원본의 값 그대로, 더한 필드는 넘긴 값 그대로 JSON에 나간다."""
    sampler = _Sampler(full=full)
    source = sampler.model(PROJECTIONS[out].source)
    added = sampler.keywords(out.of)

    result = out.of(source, **added)

    dumped = result.model_dump(mode="json")
    original = source.model_dump(mode="json")
    assert list(dumped) == list(out.model_fields)
    assert {k: v for k, v in dumped.items() if k in original} == {
        k: v for k, v in original.items() if k in dumped
    }
    passed = {k: to_jsonable_python(v) for k, v in added.items() if k in dumped}
    assert {k: dumped[k] for k in passed} == passed


def test_factories_have_no_defaults() -> None:
    """기본값이 있으면 집계를 빠뜨린 경로가 "주문 0건, 개입 필요 없음"이라고 답한다."""
    factories = {model.__name__: model.of for model in _MODELS if hasattr(model, "of")}
    assert len(factories) > 50
    optional = {
        (name, parameter.name)
        for name, of in factories.items()
        for parameter in inspect.signature(of).parameters.values()
        if parameter.default is not inspect.Parameter.empty
    }
    assert optional == set()


# --------------------------------------------------------------------------- 모델 규칙


@pytest.mark.parametrize("model", _RESPONSES, ids=_name)
def test_out_models_have_no_defaults(model: type[ApiModel]) -> None:
    optional = [name for name, field in model.model_fields.items() if not field.is_required()]
    assert optional == [], "응답 필드에는 기본값이 없다(없는 값은 null로 보낸다)"


@pytest.mark.parametrize("model", _MODELS, ids=_name)
def test_models_are_frozen_and_reject_unknown_fields(model: type[ApiModel]) -> None:
    assert model.model_config.get("frozen") is True
    assert model.model_config.get("extra") == "forbid"
    assert model.__module__ == wire.__name__


def test_model_names_tell_their_role() -> None:
    allowed = re.compile(r"(Out|In|Page|List|Frame)$")
    # 봉투의 안쪽과 시세 프레임의 원소만 예외다(api.md 3절의 이름).
    assert {m.__name__ for m in _MODELS if not allowed.search(m.__name__)} == {
        "ErrorBody",
        "QuoteItem",
    }


def test_lists_share_one_shape() -> None:
    lists = [m for m in _RESPONSES if re.search(r"(Page|List)$", m.__name__)]
    assert len(lists) == 23  # Page 12개, List 11개(3절)
    for model in lists:
        assert get_origin(model.model_fields["items"].annotation) is tuple, model.__name__
        assert model.model_fields["next_cursor"].annotation == (str | None), model.__name__


# 3절이 `null`일 수 있다고 적은 필드. 여기 없는 필드에 None이 오면 응답 모델이 거부해 500이 된다.
# 원본에서 그대로 옮긴 필드(투영 검사가 본다)와 목록의 `next_cursor`는 적지 않는다.
_NULLABLE = {
    "ApprovalDetailOut": "intent",
    "ApprovalOut": "remaining_s intent",
    "CalendarOut": "status",
    "ClockOut": "speed",
    "ConfigItemOut": "source",
    "ConformanceOut": "run",
    "ControlStateOut": "state prev_state changed_at changed_by",
    "DailyReportOut": "summary",
    "DailySummaryOut": "return_pct",
    "FillOut": "name",
    "InstrumentDetailOut": "quote",
    "IntentBriefOut": (
        "name requested_qty ref_price limit_price stop_loss_pct take_profit_pct run_id"
    ),
    "IntentDetailOut": "approval decision_item",
    "IntentOut": "name last_order_id last_order_state",
    "JobOut": "due run_key run",
    "LlmCallOut": "prompt_sha256 prompt_text",
    "LlmUsageOut": "daily_budget_usd",
    "MarkerOut": "side qty price action result order_id run_id text_ko",
    "MarketSessionOut": (
        "clock_speed phase day session next_open_day prev_open_day coverage_days_left"
    ),
    "OrderOut": "name avg_fill_price",
    "OverviewOut": (
        "phase trading equity day_start_equity_krw day_pnl_krw day_pnl_pct account last_run"
        " last_reconcile"
    ),
    "PositionDetailOut": "instrument",
    "PositionOut": (
        "name last_price last_price_at quote_stale eval_krw unrealized_pnl_krw"
        " unrealized_pnl_pct plan live_order_id"
    ),
    "QuoteItem": "bid1 ask1",
    "QuoteOut": "name bid1 ask1",
    "ReconcileDiffOut": "name",
    "ReportBriefOut": "summary",
    "RiskLimitOut": "used limit breached",
    "RiskStatusOut": (
        "equity_krw day_start_equity_krw peak_equity_krw day_pnl_krw day_pnl_pct drawdown_pct"
        " exposure_krw exposure_pct"
    ),
    "RunDetailOut": "decision",
    "RunOut": "decision_status fallback_reason market_view summary_ko",
    "RuntimeSettingOut": "unit minimum maximum source updated_at updated_by",
    "RuntimeSettingsOut": "config_written_at",
    "StateReasonOut": "auto_release",
    "SymbolBlockOut": "name",
    "SystemConfigOut": "trader_written_at trader_instance_id",
    "SystemStatusOut": "account_masked",
    "TickFrame": "clock_speed phase trading_state",
    "TickTraderOut": "age_s detail",
    "WatchlistOut": "trade_date",
    "WatchlistRowOut": "name quote",
    "WireSwitchOut": "source suggested_value",
}


def test_nullable_fields_match_the_document() -> None:
    actual = {}
    for model in _RESPONSES:
        names = set(model.model_fields) - {"next_cursor"}
        if model in PROJECTIONS:
            names &= PROJECTIONS[model].add
        fields = [
            name
            for name, field in model.model_fields.items()
            if name in names and type(None) in get_args(field.annotation)
        ]
        if fields:
            actual[model.__name__] = " ".join(fields)
    assert actual == _NULLABLE


def test_core_models_do_not_leak_into_responses() -> None:
    """중첩된 core 모델도 `*Out`으로 바꾼다. 그대로 두면 core에 더한 필드가 저절로 새어 나간다."""
    for model in _MODELS:
        definitions = model.model_json_schema(mode="serialization").get("$defs", {})
        objects = {name for name, schema in definitions.items() if "properties" in schema}
        assert objects <= {m.__name__ for m in _MODELS}, model.__name__


def test_no_secret_leaves_through_a_response() -> None:
    names = {name for model in _RESPONSES for name in model.model_fields}
    assert names.isdisjoint(
        {"nonce", "chat_id", "reply_markup", "idempotency_key", "claimed_by", "password", "sid"}
    )


def test_credentials_do_not_show_in_text() -> None:
    """요청 모델 하나를 로그에 적는 것만으로 비밀번호가 남으면 안 된다. 와이어의 값은 그대로다."""
    login = wire.LoginIn(username="operator", password="pw-secret")
    session = wire.SessionOut(
        username="operator",
        csrf_token="csrf-secret",
        created_at=_AT,
        expires_at=_AT + timedelta(hours=1),
        profile="sim-live",
    )
    for value in (login, session):
        assert "operator" in repr(value)
        assert "secret" not in f"{value!r} {value}", type(value).__name__
    assert login.password == "pw-secret"
    assert session.model_dump(mode="json")["csrf_token"] == "csrf-secret"


# --------------------------------------------------------------------------- 오류 코드

# api.md 2.5절의 표.
_ERROR_TABLE = {
    "bad_request": 400,
    "unauthenticated": 401,
    "origin_rejected": 403,
    "csrf_failed": 403,
    "not_found": 404,
    "idempotency_key_reuse": 409,
    "expectation_failed": 409,
    "payload_too_large": 413,
    "unsupported_media_type": 415,
    "validation_error": 422,
    "idempotency_key_required": 428,
    "login_throttled": 429,
    "internal_error": 500,
    "ledger_unavailable": 503,
    "shutting_down": 503,
    "trader_unavailable": 503,
    "login_unavailable": 503,
}


def test_error_codes_cover_architecture() -> None:
    assert {code.value: ERROR_STATUS[code] for code in ErrorCode} == _ERROR_TABLE
    assert set(ERROR_STATUS) == set(ERROR_MESSAGES_KO) == set(ErrorCode)
    for message in ERROR_MESSAGES_KO.values():
        assert re.search(r"[가-힣]", message)
        assert message.endswith(".")
    assert len(set(ERROR_MESSAGES_KO.values())) == len(ErrorCode)


def test_api_error_defaults_to_the_fixed_message() -> None:
    error = ApiError(ErrorCode.NOT_FOUND)

    assert (error.status, error.details, error.headers) == (404, {}, {})
    assert error.envelope("r1").model_dump(mode="json") == {
        "error": {
            "code": "not_found",
            "message": ERROR_MESSAGES_KO[ErrorCode.NOT_FOUND],
            "request_id": "r1",
            "details": {},
        }
    }


def test_api_error_keeps_its_own_copy() -> None:
    details: JsonObject = {"retry_after_s": 30}
    headers = {"Retry-After": "30"}
    error = ApiError(ErrorCode.LOGIN_THROTTLED, "잠겼습니다.", details=details, headers=headers)
    details["password"] = "leak"
    headers["X-Leak"] = "1"

    assert (error.status, error.headers) == (429, {"Retry-After": "30"})
    body = error.envelope("r2").error
    assert (body.message, body.details) == ("잠겼습니다.", {"retry_after_s": 30})
    assert str(error) == "login_throttled: 잠겼습니다."  # 로그에 남는 글자에 details가 없다


# --------------------------------------------------------------------------- 파생 필드


@pytest.mark.parametrize(
    ("qty", "filled", "amount", "canceled", "remaining", "average"),
    [
        (10, 0, 0, 0, 10, None),
        (10, 3, 214_500, 0, 7, "71500.0000"),
        (10, 3, 214_400, 7, 0, "71466.6667"),
        (10, 10, 715_000, 0, 0, "71500.0000"),
        (10, 11, 786_500, 0, 0, "71500.0000"),  # 초과 체결이 와도 남은 수량은 음수가 아니다
    ],
)
def test_order_quantities(
    qty: int, filled: int, amount: int, canceled: int, remaining: int, average: str | None
) -> None:
    order = _Sampler(full=True).model(
        Order, qty=qty, filled_qty=filled, filled_amount_krw=amount, canceled_qty=canceled
    )
    out = wire.OrderOut.of(order, name=None).model_dump(mode="json")
    assert (out["remaining_qty"], out["avg_fill_price"]) == (remaining, average)


def test_order_buttons_follow_the_state() -> None:
    sampler = _Sampler(full=True)
    orders = {
        state: wire.OrderOut.of(sampler.model(Order, state=state), name=None)
        for state in OrderState
    }
    assert {state for state, out in orders.items() if out.cancelable} == {
        OrderState.SUBMITTED,
        OrderState.PARTIALLY_FILLED,
    }
    assert {state for state, out in orders.items() if out.resolvable} == {OrderState.UNKNOWN}


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (10_000_000, 10_125_000, "1.2500"),
        (10_000_000, 9_900_000, "-1.0000"),
        (10_000_000, 10_000_000, "0.0000"),
        (0, 5, None),
        (-1, 5, None),
    ],
)
def test_daily_return_needs_a_positive_start(start: int, end: int, expected: str | None) -> None:
    summary = _Sampler(full=True).model(DailySummary, start_equity_krw=start, end_equity_krw=end)
    assert wire.DailySummaryOut.of(summary).model_dump(mode="json")["return_pct"] == expected


def test_chart_time_is_unix_seconds() -> None:
    at = datetime(2026, 12, 23, 9, 10, 0, 999_999, tzinfo=UTC)
    sampler = _Sampler(full=True)
    assert wire.EquityPointOut.of(sampler.model(EquityPoint, at=at)).t == 1_798_017_000
    assert wire.CandleOut.of(sampler.model(Bar, start_at=at)).t == 1_798_017_000


def test_account_brief_counts_holdings() -> None:
    sampler = _Sampler(full=True)
    snapshot = sampler.model(AccountSnapshot, holdings=(None,) * 3)
    assert wire.AccountBriefOut.of(snapshot).n_holdings == 3


@pytest.mark.parametrize(
    ("expires", "cleared", "active"),
    [
        (None, None, True),
        (_AT + timedelta(seconds=1), None, True),
        (_AT, None, False),  # 만료 시각 그 순간부터 풀린 것이다
        (None, _AT, False),
        (_AT + timedelta(seconds=1), _AT, False),
    ],
)
def test_block_activity_at_the_given_moment(
    expires: datetime | None, cleared: datetime | None, active: bool
) -> None:
    block = _Sampler(full=True).model(SymbolBlock, expires_at=expires, cleared_at=cleared)
    assert wire.SymbolBlockOut.of(block, name=None, now=_AT).active is active


def test_quote_price_becomes_last_without_an_order_book() -> None:
    quote = _Sampler(full=True).model(Quote, price=71_500)
    row = wire.QuoteOut.of(quote, name="가상전자", stale=False)
    item = wire.QuoteItem.of(quote, stale=True)
    assert (row.last, row.bid1, row.ask1, row.stale) == (71_500, None, None, False)
    assert (item.last, item.bid1, item.ask1, item.stale) == (71_500, None, None, True)


@pytest.mark.parametrize("bodies", [True, False])
def test_broker_call_bodies_are_opt_in(bodies: bool) -> None:
    call = _Sampler(full=True).model(BrokerCallLog, request_json="{}", response_text="ok")
    out = wire.BrokerCallOut.of(call, bodies=bodies)
    assert (out.request_json, out.response_text) == (("{}", "ok") if bodies else (None, None))


def test_llm_call_prompt_may_be_gone() -> None:
    sampler = _Sampler(full=True)
    call = sampler.model(ModelCall)
    prompt = sampler.model(PromptVersion, sha256="cd" * 32, text="규칙")

    kept = wire.LlmCallOut.of(call, prompt=prompt)
    gone = wire.LlmCallOut.of(call, prompt=None)
    assert (kept.prompt_sha256, kept.prompt_text) == ("cd" * 32, "규칙")
    assert (gone.prompt_sha256, gone.prompt_text) == (None, None)


def test_snapshot_context_is_plain_json() -> None:
    snapshot = _Sampler(full=True).model(ContextSnapshot)
    out = wire.SnapshotOut.of(snapshot)
    assert out.context == snapshot.context.model_dump(mode="json")
    assert out.model_validate_json(out.model_dump_json()) == out


def test_nested_models_become_wire_models() -> None:
    sampler = _Sampler(full=True)
    outcomes = [sampler.model(OutcomeLabel) for _ in range(2)]
    item = wire.DecisionItemOut.of(sampler.model(DecisionItem), outcomes=outcomes)
    assert [type(outcome) for outcome in item.outcomes] == [wire.OutcomeLabelOut] * 2

    report = wire.DailyReportOut.of(sampler.model(DailyReport), summary=None, artifacts=())
    assert [type(block) for block in report.blocks] == [wire.ReportBlockOut]


@pytest.mark.parametrize("model", [wire.CommandOut, wire.CommandRowOut], ids=_name)
def test_command_identity(model: type[wire.CommandOut]) -> None:
    record = _Sampler(full=True).model(CommandRecord, id=77)
    out = model.of(record)
    assert type(out) is model
    assert out.command_id == 77


@pytest.mark.parametrize("reason", StateReason, ids=str)
def test_state_reason_shows_its_rule(reason: StateReason) -> None:
    rule = REASON_RULES[reason]
    out = wire.StateReasonOut.of(reason)
    assert (out.reason, out.state) == (reason, rule.state)
    assert (out.blocks_exits, out.blocks_cancel) == (rule.blocks_exits, rule.blocks_cancel)
    assert out.auto_release == (rule.auto_release.value if rule.auto_release else None)


@pytest.mark.parametrize("key", RUNTIME_SETTING_SPECS)
def test_runtime_setting_spec_is_readable_by_the_editor(key: str) -> None:
    spec = RUNTIME_SETTING_SPECS[key]
    out = wire.RuntimeSettingOut.of(
        spec,
        value="1.5",
        source=SettingSource.RUNTIME,
        version=4,
        updated_at=_AT,
        updated_by="dashboard:operator",
    ).model_dump(mode="json")

    assert (out["key"], out["kind"], out["looser_is"]) == (
        spec.key,
        spec.kind.value,
        spec.looser_is.value,
    )
    for bound in ("minimum", "maximum"):
        core_value = getattr(spec, bound)
        assert (out[bound] is None) == (core_value is None)
        if core_value is not None:
            assert "E" not in out[bound]
            assert Decimal(out[bound]) == core_value
    assert out["choices"] == list(spec.choices)
    assert (out["value"], out["source"], out["version"]) == ("1.5", "runtime", 4)


def test_config_items_describe_every_setting() -> None:
    items = [wire.ConfigItemOut.of(info, value=None, source=None) for info in setting_catalogue()]
    assert len({item.name for item in items}) == len(items) > 100
    assert any(item.secret for item in items)
    assert {item.name for item in items if item.runtime} == set(RUNTIME_SETTING_SPECS)


def test_approval_status_filter_adds_only_all() -> None:
    assert {s.value for s in wire.ApprovalStatusQuery} == {s.value for s in ApprovalStatus} | {
        "all"
    }


# --------------------------------------------------------------------------- 와이어 표현


def test_decimals_and_times_serialize_as_text() -> None:
    tick = wire.TickFrame.model_validate(
        {
            "now": "2026-12-23T09:10:02+09:00",
            "clock_kind": "virtual",
            "clock_speed": "60",
            "trade_date": "2026-12-23",
            "phase": None,
            "last_event_id": 0,
            "trader": {"status": "down", "age_s": None, "detail": "no_heartbeat"},
            "trading_state": None,
        }
    )
    dumped = tick.model_dump(mode="json")
    assert (dumped["now"], dumped["clock_speed"]) == ("2026-12-23T00:10:02Z", "60")
    assert dumped["trading_state"] is None  # 없는 값도 자리는 남는다


def test_enum_values_reach_the_wire() -> None:
    state = wire.TickTradingStateOut(state=TradingState.RUNNING, version=3)
    assert state.model_dump_json() == '{"state":"RUNNING","version":3}'
    assert (
        DecisionStatus.OK.value
        in wire.LlmCallOut.model_json_schema()["$defs"]["DecisionStatus"]["enum"]
    )


# --------------------------------------------------------------------------- 요청 본문

_EXPECT = {"profile": "sim-live"}
_EXPECT_V = {"profile": "sim-live", "version": 0}


@pytest.mark.parametrize(
    ("model", "body", "dumped"),
    [
        (wire.CommandIn, {"expect": _EXPECT}, {}),
        (wire.ReasonIn, {"expect": _EXPECT}, {"reason_text": None}),
        (wire.ManualExitIn, {"expect": _EXPECT}, {"qty": None, "urgency": "normal"}),
        (wire.BlockIn, {"expect": _EXPECT, "symbol": "005930"}, {"scope": "ALL", "note": None}),
        (wire.UnblockIn, {"expect": _EXPECT}, {"scope": "ALL", "note": None}),
        (wire.ReconcileRunIn, {"expect": _EXPECT}, {"scope": "FULL"}),
        (wire.ResetIn, {"expect": _EXPECT_V, "confirm_profile": "x", "ack_reasons": []}, {}),
        (wire.SettingSetIn, {"expect": _EXPECT_V, "value": None}, {"confirm_profile": None}),
        (wire.ResolveOrderIn, {"expect": _EXPECT, "action": "adopt"}, {"broker_order_no": None}),
    ],
    ids=_name,
)
def test_command_bodies_fill_in_optional_fields(
    model: type[ApiModel], body: dict[str, object], dumped: dict[str, object]
) -> None:
    out = model.model_validate(body).model_dump(mode="json")
    assert {key: out[key] for key in dumped} == dumped


@pytest.mark.parametrize(
    ("model", "body", "where"),
    [
        (wire.CommandIn, {}, "expect"),
        (wire.CommandIn, {"expect": {"profile": ""}}, "expect.profile"),
        (wire.CommandIn, {"expect": {"profile": "p" * 65}}, "expect.profile"),
        (wire.CommandIn, {"expect": {"profile": "p", "version": -1}}, "expect.version"),
        (wire.CommandIn, {"expect": {"profile": "p", "version": "3"}}, "expect.version"),
        (wire.CommandIn, {"expect": _EXPECT, "extra": 1}, "extra"),
        (wire.ResumeIn, {"expect": _EXPECT, "confirm_profile": "sim-live"}, "expect.version"),
        (wire.ResumeIn, {"expect": _EXPECT_V}, "confirm_profile"),
        (wire.ResetIn, {"expect": _EXPECT_V, "confirm_profile": "x"}, "ack_reasons"),
        (wire.SettingSetIn, {"expect": _EXPECT, "value": 1}, "expect.version"),
        (wire.SettingSetIn, {"expect": _EXPECT_V}, "value"),
        (wire.SettingSetIn, {"expect": _EXPECT_V, "value": 1.5}, "value"),
        (wire.ManualExitIn, {"expect": _EXPECT, "qty": 0}, "qty"),
        (wire.ManualExitIn, {"expect": _EXPECT, "qty": True}, "qty"),
        (wire.BlockIn, {"expect": _EXPECT, "symbol": "5930"}, "symbol"),
        (wire.FlattenIn, {"expect": _EXPECT, "scope": "everything"}, "scope"),
        (wire.ReasonIn, {"expect": _EXPECT, "reason_text": "가" * 201}, "reason_text"),
        (
            wire.CalendarDayIn,
            {"expect": _EXPECT, "is_open": True, "kind": "normal", "open_time": "9:00"},
            "open_time",
        ),
        (wire.ExportIn, {"expect": _EXPECT, "date_from": "2026-12-23"}, "date_to"),
        (wire.LoginIn, {"username": "u", "password": "p" * 257}, "password"),
        (wire.LoginIn, {"username": "", "password": "p"}, "username"),
    ],
)
def test_bad_bodies_are_rejected(model: type[ApiModel], body: object, where: str) -> None:
    with pytest.raises(ValidationError) as caught:
        model.model_validate(body)
    located = {".".join(map(str, error["loc"])) for error in caught.value.errors()}
    assert any(loc == where or loc.startswith(f"{where}.") for loc in located), located


@pytest.mark.parametrize(
    ("alias", "text", "value"),
    [
        (wire.FromDateQuery, "2000-01-01", date(2000, 1, 1)),
        (wire.ToDateQuery, "2100-12-31", date(2100, 12, 31)),
        (wire.FromInstantQuery, "2000-01-01T00:00:00Z", datetime(2000, 1, 1, tzinfo=UTC)),
        (
            wire.ToInstantQuery,
            "2100-12-31T23:59:59.999999Z",
            datetime(2100, 12, 31, 23, 59, 59, 999_999, tzinfo=UTC),
        ),
        # 저장소는 시각을 UTC 글자로 비교한다. 다른 오프셋이 그대로 들어가면 구간이 어긋난다.
        (wire.FromInstantQuery, "2026-12-23T09:00:00+09:00", datetime(2026, 12, 23, tzinfo=UTC)),
        (wire.ToInstantQuery, "2026-12-23T09:00:00+09:00", datetime(2026, 12, 23, tzinfo=UTC)),
        (wire.FromInstantQuery, "2026-12-23T09:00:00", None),
        (wire.ToInstantQuery, "2026-12-23T09:00:00", None),
    ],
)
def test_range_queries_accept_the_whole_calendar(alias: Any, text: str, value: Any) -> None:
    """None은 거부다: 오프셋이 없는 시각이 어느 시간대인지 추측하지 않는다."""
    adapter: TypeAdapter[Any] = TypeAdapter(get_args(alias)[0])
    if value is None:
        with pytest.raises(ValidationError, match="timezone"):
            adapter.validate_python(text)
    else:
        assert str(adapter.validate_python(text)) == str(value)


@pytest.mark.parametrize(
    ("model", "field"),
    [(model, name) for model in _REQUESTS for name in model.model_fields if name == "note"]
    + [(wire.ReasonIn, "reason_text")],
    ids=_name,
)
def test_free_text_limit_is_visible_in_the_schema(model: type[ApiModel], field: str) -> None:
    """입력 칸이 같은 한도를 쓰려면 200자 제한이 스키마에 보여야 한다."""
    options = model.model_json_schema()["properties"][field]["anyOf"]
    assert options == [{"type": "string", "maxLength": 200}, {"type": "null"}]

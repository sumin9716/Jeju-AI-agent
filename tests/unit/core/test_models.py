"""도메인 모델의 불변식(6.2절).

모델이 직접 막아야 하는 것만 본다: 서로 모르는 모듈들이 같은 값을 다르게 해석하면 그 결과는
중복 주문이나 풀리지 않는 예약이다. 각 영역마다 "올바른 값 하나"를 만드는 빌더를 두고,
한 필드씩 어겨 보며 거부되는지 확인한다.
"""

import inspect
import json
import types
import typing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from pydantic import AwareDatetime, BaseModel, SecretStr, TypeAdapter, ValidationError

from kiwoom_agent.core import (
    models_account,
    models_agent,
    models_market,
    models_ops,
    models_trading,
    ports_broker,
)
from kiwoom_agent.core.commands import COMMAND_CATALOGUE
from kiwoom_agent.core.enums import (
    ApprovalStatus,
    ArtifactKind,
    BarInterval,
    BlockScope,
    CancelReason,
    CommandSource,
    Conviction,
    DataQuality,
    DayKind,
    DecisionAction,
    DecisionItemKind,
    DecisionRecordStatus,
    DecisionStatus,
    EntryStyle,
    EvidenceTag,
    FillKind,
    FillSource,
    HoldingActionKind,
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
    OrderActionState,
    OrderEventKind,
    OrderState,
    OrderType,
    PlanOrigin,
    PlanState,
    PositionOrigin,
    PriceStyle,
    QuoteSource,
    RateConfidence,
    RateSource,
    ReconcileOutcome,
    ReconcileScope,
    ReconcileTrigger,
    RiskDecision,
    RiskStage,
    RunKind,
    RunStatus,
    SessionPhase,
    Side,
    SizeBucket,
    SkipReason,
    StateReason,
    StopKind,
    SymbolBlockReason,
    TightenReject,
    TradingState,
)
from kiwoom_agent.core.model import JsonPlain, Value, WireModel
from kiwoom_agent.core.models_account import (
    AccountSnapshot,
    Holding,
    HoldingsSnapshot,
    Position,
    PositionPlan,
    ReconcileRun,
    SymbolBlock,
    TightenResult,
)
from kiwoom_agent.core.models_agent import (
    AccountBlock,
    AgentRun,
    ApprovalRequest,
    CandidateRow,
    CostBlock,
    CycleContext,
    CycleDecision,
    DecisionItem,
    DecisionOutcome,
    DecisionRecord,
    EntryProposal,
    FeatureRow,
    HoldingAction,
    HoldingRow,
    LlmUsage,
    MarketBlock,
    SlotMapRow,
    candidate_slot,
    holding_slot,
    wire_pct,
)
from kiwoom_agent.core.models_market import (
    Bar,
    BookTop,
    FeeRate,
    Instrument,
    MarketDay,
    Quote,
    SessionInstants,
    SymbolStatus,
    TaxRate,
    WatchPlan,
)
from kiwoom_agent.core.models_ops import (
    Artifact,
    JobRun,
    NewCommand,
    NotificationDraft,
    Page,
    TradingStateRecord,
)
from kiwoom_agent.core.models_trading import (
    Fill,
    IntentDraft,
    IntentPatch,
    Order,
    OrderEvent,
    OrderIntent,
    OrderRequest,
    PricePolicy,
    RiskVerdict,
    RiskView,
)
from kiwoom_agent.core.ports_broker import AccessToken

D0 = date(2026, 12, 23)
# 2026-12-23 09:30 KST
T0 = datetime(2026, 12, 23, 0, 30, tzinfo=UTC)
SYMBOL = "005930"
INTENT_ID = "int:run:2026-12-23:cycle:0930:E:C01"

MODEL_MODULES = (
    models_market,
    models_trading,
    models_account,
    models_agent,
    models_ops,
    ports_broker,
)


def _at(hour: int, minute: int = 0) -> datetime:
    """D0의 UTC 시각."""
    return datetime(2026, 12, 23, hour, minute, tzinfo=UTC)


def _rejects(build: Any, **over: Any) -> None:
    with pytest.raises(ValidationError):
        build(**over)


# --------------------------------------------------------------------------- 빌더


def instrument(**over: Any) -> Instrument:
    values: dict[str, Any] = {
        "symbol": SYMBOL,
        "name": "삼성전자",
        "market": Market.KOSPI,
        "instrument_class": InstrumentClass.STOCK,
        "tradable": True,
        "as_of": D0,
    }
    return Instrument(**(values | over))


def quote(**over: Any) -> Quote:
    values: dict[str, Any] = {
        "symbol": SYMBOL,
        "price": 70_000,
        "at": T0,
        "received_at": T0,
        "source": QuoteSource.WS,
    }
    return Quote(**(values | over))


def book(**over: Any) -> BookTop:
    values: dict[str, Any] = {
        "symbol": SYMBOL,
        "bid1": 69_900,
        "ask1": 70_000,
        "bid1_qty": 100,
        "ask1_qty": 200,
        "at": T0,
        "received_at": T0,
    }
    return BookTop(**(values | over))


def bar(**over: Any) -> Bar:
    values: dict[str, Any] = {
        "symbol": SYMBOL,
        "interval": BarInterval.MIN_1,
        "start_at": T0,
        "open": 100,
        "high": 110,
        "low": 95,
        "close": 105,
        "volume": 10,
        "complete": True,
    }
    return Bar(**(values | over))


def market_day(**over: Any) -> MarketDay:
    values: dict[str, Any] = {
        "date": D0,
        "is_open": True,
        "kind": DayKind.NORMAL,
        "open_time": "09:00",
        "close_time": "15:30",
    }
    return MarketDay(**(values | over))


def session(**over: Any) -> SessionInstants:
    values: dict[str, Any] = {
        "trade_date": D0,
        "open": _at(0, 0),
        "cont_end": _at(6, 20),
        "close": _at(6, 30),
        "entry_window_start": _at(0, 10),
        "cycle_slots": (_at(0, 10), _at(0, 20), _at(0, 30)),
        "entry_cutoff": _at(5, 50),
        "pre_close_at": _at(6, 0),
        "last_order_at": _at(6, 15),
        "close_job_at": _at(6, 40),
        "eod_report_at": _at(7, 0),
    }
    return SessionInstants(**(values | over))


def fee_rate(**over: Any) -> FeeRate:
    values: dict[str, Any] = {
        "env": KiwoomEnv.MOCK,
        "instrument_class": InstrumentClass.STOCK,
        "rate": Decimal("0.0035"),
        "effective_from": date(2026, 1, 1),
        "source": RateSource.SEED,
        "confidence": RateConfidence.RECALL,
    }
    return FeeRate(**(values | over))


def tax_rate(**over: Any) -> TaxRate:
    values: dict[str, Any] = {
        "env": KiwoomEnv.MOCK,
        "market": Market.KOSPI,
        "instrument_class": InstrumentClass.STOCK,
        "rate": Decimal("0.0020"),
        "effective_from": date(2026, 1, 1),
        "effective_to": date(2026, 12, 31),
        "source": RateSource.SEED,
        "confidence": RateConfidence.RECALL,
    }
    return TaxRate(**(values | over))


def draft(**over: Any) -> IntentDraft:
    values: dict[str, Any] = {
        "intent_id": INTENT_ID,
        "source": IntentSource.AGENT,
        "purpose": IntentPurpose.ENTRY,
        "symbol": SYMBOL,
        "side": Side.BUY,
        "size_bucket": SizeBucket.HALF,
        "conviction": Conviction.MEDIUM,
        "stop_loss_pct": Decimal("3.0"),
        "take_profit_pct": Decimal("6.0"),
        "price_style": PriceStyle.MARKETABLE_LIMIT,
        "ref_price": 70_000,
        "valid_until": T0 + timedelta(minutes=10),
        "rationale_ko": "20일 고점 돌파와 거래량 증가.",
    }
    return IntentDraft(**(values | over))


def policy(**over: Any) -> PricePolicy:
    values: dict[str, Any] = {
        "style": PriceStyle.MARKETABLE_LIMIT,
        "limit_price": 70_100,
        "ttl_s": 60,
    }
    return PricePolicy(**(values | over))


def exit_policy(**over: Any) -> PricePolicy:
    values: dict[str, Any] = {
        "style": PriceStyle.EXIT_NORMAL,
        "limit_price": 69_900,
        "ttl_s": 30,
        "reprice_after_s": 10,
        "max_reprices": 2,
        "final_market": True,
    }
    return PricePolicy(**(values | over))


def intent(**over: Any) -> OrderIntent:
    """승인돼 전송을 기다리는 매수 의도."""
    values: dict[str, Any] = {
        "intent_id": INTENT_ID,
        "source": IntentSource.AGENT,
        "purpose": IntentPurpose.ENTRY,
        "symbol": SYMBOL,
        "side": Side.BUY,
        "trade_date": D0,
        "state": IntentState.APPROVED,
        "qty": 10,
        "price_style": PriceStyle.MARKETABLE_LIMIT,
        "price_policy": policy(),
        "reserved_cash_krw": 701_000,
        "valid_until": T0 + timedelta(minutes=10),
        "rationale_ko": "20일 고점 돌파와 거래량 증가.",
        "created_at": T0,
        "updated_at": T0,
    }
    return OrderIntent(**(values | over))


def exit_intent(**over: Any) -> OrderIntent:
    """승인돼 전송을 기다리는 보호 청산 의도."""
    values: dict[str, Any] = {
        "intent_id": "int:stop:pos:005930:2026-12-23:1:stop_loss:1",
        "source": IntentSource.STOP,
        "purpose": IntentPurpose.EXIT_PROTECTIVE,
        "side": Side.SELL,
        "price_style": PriceStyle.EXIT_NORMAL,
        "price_policy": exit_policy(),
        "reserved_cash_krw": 0,
        "reserved_qty": 10,
    }
    return intent(**(values | over))


def order(**over: Any) -> Order:
    """접수된 매수 지정가 주문."""
    values: dict[str, Any] = {
        "id": 1,
        "client_key": f"{INTENT_ID}:1",
        "intent_id": INTENT_ID,
        "seq": 1,
        "trade_date": D0,
        "symbol": SYMBOL,
        "side": Side.BUY,
        "order_type": OrderType.LIMIT,
        "qty": 10,
        "limit_price": 70_100,
        "purpose": IntentPurpose.ENTRY,
        "state": OrderState.SUBMITTED,
        "broker_order_no": "0001234",
        "created_at": T0,
        "updated_at": T0,
    }
    return Order(**(values | over))


def fill(**over: Any) -> Fill:
    values: dict[str, Any] = {
        "order_id": 1,
        "kind": FillKind.EXEC,
        "cum_qty_after": 4,
        "qty": 4,
        "price": 70_100,
        "amount_krw": 280_400,
        "source": FillSource.WS,
        "executed_at": T0,
        "recorded_at": T0,
    }
    return Fill(**(values | over))


def verdict(**over: Any) -> RiskVerdict:
    values: dict[str, Any] = {
        "intent_id": INTENT_ID,
        "stage": RiskStage.GATE,
        "decision": RiskDecision.APPROVE,
        "qty": 10,
        "price_policy": policy(),
        "evaluated_at": T0,
    }
    return RiskVerdict(**(values | over))


def position(**over: Any) -> Position:
    values: dict[str, Any] = {
        "symbol": SYMBOL,
        "position_id": "pos:005930:2026-12-23:1",
        "qty": 10,
        "cost_basis_krw": 701_000,
        "avg_cost": Decimal("70100"),
        "buy_fee_pool_krw": 105,
        "origin": PositionOrigin.AGENT,
        "updated_at": T0,
    }
    return Position(**(values | over))


def plan(**over: Any) -> PositionPlan:
    values: dict[str, Any] = {
        "position_id": "pos:005930:2026-12-23:1",
        "symbol": SYMBOL,
        "state": PlanState.ACTIVE,
        "plan_version": 1,
        "origin": PlanOrigin.DECISION,
        "stop_price": 68_000,
        "stop_kind": StopKind.INITIAL,
        "tp_price": 74_300,
        "opened_at": T0,
        "updated_at": T0,
    }
    return PositionPlan(**(values | over))


def holding(**over: Any) -> Holding:
    values: dict[str, Any] = {
        "symbol": SYMBOL,
        "qty": 10,
        "sellable_qty": 10,
        "avg_cost": Decimal("70100.5"),
    }
    return Holding(**(values | over))


def account(**over: Any) -> AccountSnapshot:
    values: dict[str, Any] = {
        "broker_as_of": T0,
        "deposit_krw": 9_000_000,
        "orderable_krw": 9_000_000,
        "orderable_cash_only_krw": 9_000_000,
        "holdings": (holding(), holding(symbol="000660")),
        "equity_krw": 10_400_000,
    }
    return AccountSnapshot(**(values | over))


def trading_record(**over: Any) -> TradingStateRecord:
    values: dict[str, Any] = {
        "state": TradingState.RUNNING,
        "changed_at": T0,
        "changed_by": "system:lifecycle",
        "version": 1,
    }
    return TradingStateRecord(**(values | over))


def holding_row(**over: Any) -> HoldingRow:
    values: dict[str, Any] = {
        "slot": "H01",
        "symbol": "000660",
        "name": "SK하이닉스",
        "position_id": "pos:000660:2026-12-22:1",
        "qty": 5,
        "sellable_qty": 5,
        "avg_cost": Decimal("180000"),
        "days_held": 1,
        "minutes_held": 400,
        "can_agent_exit": True,
        "features": FeatureRow(),
    }
    return HoldingRow(**(values | over))


def candidate_row(**over: Any) -> CandidateRow:
    values: dict[str, Any] = {
        "slot": "C01",
        "symbol": SYMBOL,
        "name": "삼성전자",
        "market": Market.KOSPI,
        "instrument_class": InstrumentClass.STOCK,
        "last_price": 70_000,
        "score": Decimal("1.25"),
        "features": FeatureRow(chg_pct=Decimal("1.2"), rvol=Decimal("2.1")),
    }
    return CandidateRow(**(values | over))


def context(**over: Any) -> CycleContext:
    values: dict[str, Any] = {
        "snapshot_id": "snap:run:2026-12-23:cycle:0930",
        "snapshot_token": "S-093000-a1b2",
        "as_of": T0,
        "trade_date": D0,
        "kind": RunKind.CYCLE,
        "feature_version": "f1",
        "account": AccountBlock(
            equity_krw=10_000_000,
            cash_orderable_krw=9_000_000,
            exposure_pct=Decimal("10.0"),
            day_pnl_pct=Decimal("0.2"),
            entries_today=1,
            entries_limit=6,
            entry_slots_left=3,
            positions=1,
            positions_limit=5,
            loss_headroom_pct=Decimal("1.8"),
        ),
        "market": MarketBlock(
            regime=MarketView.NEUTRAL,
            phase=SessionPhase.CONTINUOUS,
            minutes_since_open=30,
            minutes_to_cont_end=350,
        ),
        "cost": CostBlock(
            buy_fee_rate=Decimal("0.00015"),
            sell_fee_rate=Decimal("0.00015"),
            sell_tax_rate=Decimal("0.002"),
            slippage_bps=5,
            typical_round_trip_pct=Decimal("0.33"),
        ),
        "holdings": (holding_row(),),
        "candidates": (candidate_row(),),
        "entries_allowed": True,
        "slot_map": (
            SlotMapRow(
                slot="H01",
                kind=DecisionItemKind.HOLDING,
                symbol="000660",
                name="SK하이닉스",
                position_id="pos:000660:2026-12-22:1",
            ),
            SlotMapRow(
                slot="C01",
                kind=DecisionItemKind.ENTRY,
                symbol=SYMBOL,
                name="삼성전자",
                ref_price=70_000,
            ),
        ),
    }
    return CycleContext(**(values | over))


def wire_decision() -> dict[str, Any]:
    """LLM이 돌려줄 법한 JSON."""
    return {
        "snapshot_id": "S-093000-a1b2",
        "market_view": "neutral",
        "data_quality": "ok",
        "holdings": [
            {
                "slot": "H01",
                "action": "HOLD",
                "new_stop_loss_pct": None,
                "reason_ko": "추세 유지.",
                "evidence": ["trend"],
            }
        ],
        "entries": [
            {
                "slot": "C01",
                "conviction": "medium",
                "size_bucket": "half",
                "entry_style": "marketable_limit",
                "stop_loss_pct": 3.0,
                "take_profit_pct": 6.5,
                "expected_move_pct": 4.0,
                "max_hold_days": 3,
                "thesis_ko": "20일 고점 돌파.",
                "invalidation_ko": "돌파 가격 아래로 복귀.",
                "evidence": ["breakout", "volume"],
            }
        ],
        "no_entry_reason_ko": None,
        "summary_ko": "삼성전자 신규 진입, SK하이닉스 보유 유지.",
    }


def agent_run(**over: Any) -> AgentRun:
    values: dict[str, Any] = {
        "run_id": "run:2026-12-23:cycle:0930",
        "kind": RunKind.CYCLE,
        "trade_date": D0,
        "slot": "0930",
        "status": RunStatus.RUNNING,
        "started_at": T0,
    }
    return AgentRun(**(values | over))


def decision_record(**over: Any) -> DecisionRecord:
    values: dict[str, Any] = {
        "decision_id": "dec:run:2026-12-23:cycle:0930",
        "run_id": "run:2026-12-23:cycle:0930",
        "snapshot_id": "snap:run:2026-12-23:cycle:0930",
        "status": DecisionRecordStatus.OK,
        "model_name": "rules:v1",
        "summary_ko": "신규 진입 없음.",
        "valid_until": T0 + timedelta(minutes=2),
        "created_at": T0,
    }
    return DecisionRecord(**(values | over))


def decision_item(**over: Any) -> DecisionItem:
    values: dict[str, Any] = {
        "item_id": "dec:run:2026-12-23:cycle:0930:E:C01",
        "decision_id": "dec:run:2026-12-23:cycle:0930",
        "kind": DecisionItemKind.ENTRY,
        "slot": "C01",
        "symbol": SYMBOL,
        "action": DecisionAction.ENTER,
        "result": ItemResult.ACCEPTED,
        "stop_loss_pct": Decimal("3.0000"),
        "evidence": (EvidenceTag.BREAKOUT,),
    }
    return DecisionItem(**(values | over))


def approval(**over: Any) -> ApprovalRequest:
    values: dict[str, Any] = {
        "approval_id": f"ap:{INTENT_ID}",
        "approval_no": 7,
        "intent_id": INTENT_ID,
        "status": ApprovalStatus.PENDING,
        "nonce": "0a1b2c3d",
        "summary_ko": "삼성전자 10주 매수 승인 요청.",
        "est_cost_krw": 701_000,
        "requested_at": T0,
        "expires_at": T0 + timedelta(minutes=3),
    }
    return ApprovalRequest(**(values | over))


def new_command(**over: Any) -> NewCommand:
    values: dict[str, Any] = {
        "type": "trading.pause",
        "payload": {},
        "priority": 1,
        "source": CommandSource.DASHBOARD,
        "actor": "dashboard:admin",
        "idempotency_key": "0123456789abcdef",
        "created_at": T0,
        "expires_at": T0 + timedelta(seconds=60),
    }
    return NewCommand(**(values | over))


def notification(**over: Any) -> NotificationDraft:
    values: dict[str, Any] = {
        "kind": "test",
        "dedupe_key": "ntf:test:1",
        "text_html": "<b>테스트</b>",
    }
    return NotificationDraft(**(values | over))


def job_run(**over: Any) -> JobRun:
    values: dict[str, Any] = {
        "run_key": "job:pre_market:2026-12-23:0830",
        "job_id": JobId.PRE_MARKET,
        "trade_date": D0,
        "scheduled_for": T0,
        "trigger": JobTrigger.SCHEDULE,
        "status": JobRunStatus.RUNNING,
        "started_at": T0,
    }
    return JobRun(**(values | over))


BUILDERS: dict[str, Any] = {
    "Instrument": instrument,
    "Quote": quote,
    "BookTop": book,
    "Bar": bar,
    "MarketDay": market_day,
    "SessionInstants": session,
    "FeeRate": fee_rate,
    "TaxRate": tax_rate,
    "IntentDraft": draft,
    "PricePolicy": policy,
    "OrderIntent": intent,
    "Order": order,
    "Fill": fill,
    "RiskVerdict": verdict,
    "Position": position,
    "PositionPlan": plan,
    "Holding": holding,
    "AccountSnapshot": account,
    "TradingStateRecord": trading_record,
    "CycleContext": context,
    "AgentRun": agent_run,
    "DecisionRecord": decision_record,
    "DecisionItem": decision_item,
    "ApprovalRequest": approval,
    "NewCommand": new_command,
    "NotificationDraft": notification,
    "JobRun": job_run,
}


# --------------------------------------------------------------------------- 공통 규칙


def _model_classes() -> list[type[BaseModel]]:
    found: list[type[BaseModel]] = []
    for module in MODEL_MODULES:
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, BaseModel) and cls.__module__ == module.__name__:
                found.append(cls)
    return found


def _leaves(annotation: Any, seen: set[str] | None = None) -> set[Any]:
    """타입 표현을 풀어 잎 타입의 집합으로 만든다(Annotated·Union·컨테이너·별칭을 따라간다)."""
    seen = set() if seen is None else seen
    if isinstance(annotation, typing.TypeAliasType):
        if annotation.__name__ in seen:
            return set()
        seen.add(annotation.__name__)
        return _leaves(annotation.__value__, seen)
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        return _leaves(typing.get_args(annotation)[0], seen)
    if origin is typing.Literal:
        return {str}
    if origin is not None:
        leaves = {origin} if origin not in (typing.Union, types.UnionType) else set()
        for arg in typing.get_args(annotation):
            if arg is not Ellipsis:
                leaves |= _leaves(arg, seen)
        return leaves
    return {annotation}


def _field_leaves(cls: type[BaseModel]) -> dict[str, set[Any]]:
    hints = typing.get_type_hints(cls, include_extras=True)
    return {name: _leaves(hints[name]) for name in cls.model_fields}


def test_every_model_is_frozen_and_declares_its_extra_policy() -> None:
    classes = _model_classes()
    assert len(classes) > 120
    for cls in classes:
        assert issubclass(cls, Value | WireModel), cls.__name__
        assert cls.model_config.get("frozen") is True, cls.__name__
        expected = "ignore" if issubclass(cls, WireModel) else "forbid"
        assert cls.model_config.get("extra") == expected, cls.__name__


def test_only_the_llm_wire_models_ignore_unknown_keys() -> None:
    wire = {cls.__name__ for cls in _model_classes() if issubclass(cls, WireModel)}
    assert wire == {"CycleDecision", "EntryProposal", "HoldingAction"}


def test_float_appears_only_in_the_documented_exceptions() -> None:
    """C14: 원장·이벤트·체크포인트로 가는 값에는 float가 없다."""
    with_float = {
        f"{cls.__name__}.{name}"
        for cls in _model_classes()
        for name, leaves in _field_leaves(cls).items()
        if float in leaves
    }
    assert with_float == {
        "EntryProposal.stop_loss_pct",
        "EntryProposal.take_profit_pct",
        "EntryProposal.expected_move_pct",
        "HoldingAction.new_stop_loss_pct",
        "CycleRequest.deadline_s",
    }


@pytest.mark.parametrize("bad", [1.0, 0.0, 2.0, 1.5, b"x", {"pct": 1.0}, [1, [2.0]]])
def test_json_plain_refuses_floats_instead_of_converting_them(bad: Any) -> None:
    """느슨한 검증은 1.0을 True로, 2.0을 2로 바꿔 이벤트·명령·kv에 조용히 남긴다."""
    with pytest.raises(ValidationError):
        TypeAdapter(JsonPlain).validate_python(bad)


def test_json_plain_keeps_every_allowed_value_as_it_is() -> None:
    adapter = TypeAdapter(JsonPlain)
    value = {"a": True, "b": 1, "c": "x", "d": None, "e": [0, False, "1", {}], "f": {"g": -7}}
    text = json.dumps(value)
    # 글자로 비교해야 True와 1이 구별된다.
    assert json.dumps(adapter.validate_python(value)) == text
    assert json.dumps(adapter.validate_json(text)) == text
    for bad in ("1.0", "0.0", '{"pct": 2.0}', "[1.5]"):
        with pytest.raises(ValidationError):
            adapter.validate_json(bad)


def test_every_instant_field_is_timezone_aware() -> None:
    """naive datetime을 받는 필드가 하나도 없다(모두 UtcDateTime)."""
    aware_fields = 0
    for cls in _model_classes():
        for name, leaves in _field_leaves(cls).items():
            assert datetime not in leaves, f"{cls.__name__}.{name}"
            aware_fields += AwareDatetime in leaves
    assert aware_fields > 100


def test_stored_values_use_tuples_not_lists_or_sets() -> None:
    """직렬화 순서 고정: 값 모델의 묶음은 tuple과 dict뿐이고, list는 JSON 값 안에만 있다."""
    for cls in _model_classes():
        if issubclass(cls, WireModel):
            continue
        hints = typing.get_type_hints(cls, include_extras=True)
        for name, leaves in _field_leaves(cls).items():
            assert not leaves & {set, frozenset}, f"{cls.__name__}.{name}"
            if list in leaves:
                assert "Json" in repr(hints[name]), f"{cls.__name__}.{name}"


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_builders_produce_frozen_values_that_reject_unknown_fields(name: str) -> None:
    build = BUILDERS[name]
    value = build()
    field = next(iter(type(value).model_fields))
    with pytest.raises(ValidationError):
        setattr(value, field, getattr(value, field))
    with pytest.raises(ValidationError):
        build(not_a_field=1)


def _has_float(value: Any) -> bool:
    if isinstance(value, float):
        return True
    if isinstance(value, dict):
        return any(_has_float(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_float(item) for item in value)
    return False


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_json_round_trip_is_lossless_and_float_free(name: str) -> None:
    value = BUILDERS[name]()
    text = value.model_dump_json()
    assert type(value).model_validate_json(text) == value
    assert not _has_float(json.loads(text))
    # JSON 모드의 dict도 같은 값으로 돌아온다(이벤트 payload·체크포인트가 쓰는 경로).
    plain = value.model_dump(mode="json")
    assert type(value).model_validate(json.loads(json.dumps(plain))) == value


def test_ratios_survive_storage_as_exact_decimal_text() -> None:
    stored = json.loads(draft(stop_loss_pct=Decimal("2.50")).model_dump_json())
    assert stored["stop_loss_pct"] == "2.50"
    assert stored["ref_price"] == 70_000
    assert stored["valid_until"] == "2026-12-23T00:40:00Z"


@pytest.mark.parametrize(
    ("build", "field"),
    [(quote, "at"), (intent, "valid_until"), (order, "created_at"), (fill, "executed_at")],
)
def test_naive_instants_are_rejected_everywhere(build: Any, field: str) -> None:
    _rejects(build, **{field: datetime(2026, 12, 23, 9, 30)})


def test_instants_are_normalised_to_utc() -> None:
    kst = datetime.fromisoformat("2026-12-23T09:30:00+09:00")
    assert quote(at=kst).at == T0
    assert quote(at=kst).at.utcoffset() == timedelta(0)


@pytest.mark.parametrize("bad", ["5930", "0059300", "00593a", "005930 ", ""])
def test_symbol_format(bad: str) -> None:
    _rejects(quote, symbol=bad)
    assert quote(symbol="0001A0").symbol == "0001A0"


@pytest.mark.parametrize(
    ("build", "field", "bad"),
    [
        (quote, "price", 0),
        (quote, "price", 70_000.0),
        (quote, "price", "70000"),
        (quote, "volume", -1),
        (order, "qty", 0),
        (order, "qty", 1.0),
        (fill, "amount_krw", 1.5),
        (position, "cost_basis_krw", -1),
        (holding, "avg_cost", 70_100.5),
    ],
)
def test_money_and_quantity_fields_are_strict(build: Any, field: str, bad: Any) -> None:
    _rejects(build, **{field: bad})


# --------------------------------------------------------------------------- 시장


def test_instrument_flags_are_stored_sorted_and_unique() -> None:
    item = instrument(
        flags=(
            InstrumentFlag.OVERHEATED,
            InstrumentFlag.ADMINISTRATIVE,
            InstrumentFlag.OVERHEATED,
        )
    )
    assert item.flags == (InstrumentFlag.ADMINISTRATIVE, InstrumentFlag.OVERHEATED)
    assert instrument(lower_limit=49_000, upper_limit=91_000).upper_limit == 91_000
    _rejects(instrument, lower_limit=91_000, upper_limit=49_000)


def test_book_needs_a_positive_spread() -> None:
    assert book().bid1 < book().ask1
    _rejects(book, bid1=70_000, ask1=70_000)
    _rejects(book, bid1=70_100, ask1=70_000)


@pytest.mark.parametrize(
    "over",
    [{"high": 99}, {"low": 101}, {"close": 111}, {"close": 94}, {"open": 111}],
)
def test_bar_ohlc_order(over: dict[str, int]) -> None:
    _rejects(bar, **over)


def test_bar_may_be_flat() -> None:
    assert bar(open=100, high=100, low=100, close=100).high == 100


def test_symbol_status_orderable() -> None:
    hold_until = T0 + timedelta(minutes=2)
    assert SymbolStatus(symbol=SYMBOL).orderable(T0)
    assert not SymbolStatus(symbol=SYMBOL, halted=True).orderable(T0)
    held = SymbolStatus(symbol=SYMBOL, vi_hold_until=hold_until)
    assert not held.orderable(T0)
    assert held.orderable(hold_until)


@pytest.mark.parametrize(
    "kind", [DayKind.NORMAL, DayKind.LATE_OPEN, DayKind.EARLY_CLOSE, DayKind.SPECIAL]
)
def test_open_day_kinds_need_both_times(kind: DayKind) -> None:
    assert market_day(kind=kind).is_open
    _rejects(market_day, kind=kind, is_open=False)
    _rejects(market_day, kind=kind, open_time=None)
    _rejects(market_day, kind=kind, close_time=None)


@pytest.mark.parametrize(
    "kind",
    [DayKind.WEEKEND, DayKind.HOLIDAY, DayKind.YEAR_END_CLOSED, DayKind.MANUAL_CLOSED],
)
def test_closed_day_kinds_carry_no_times(kind: DayKind) -> None:
    closed = market_day(kind=kind, is_open=False, open_time=None, close_time=None)
    assert not closed.is_open
    _rejects(market_day, kind=kind, is_open=True)
    _rejects(market_day, kind=kind, is_open=False)  # 시각이 남아 있다
    _rejects(market_day, kind=kind, is_open=False, close_time=None)


def test_market_day_time_rules() -> None:
    late = market_day(date=date(2027, 1, 4), kind=DayKind.LATE_OPEN, open_time="10:00")
    assert late.open_time == "10:00"
    _rejects(market_day, open_time="15:30", close_time="09:00")
    _rejects(market_day, open_time="09:00", close_time="09:00")
    for bad in ("9:00", "24:00", "09:60", "0900"):
        _rejects(market_day, open_time=bad)


@pytest.mark.parametrize(
    "over",
    [
        {"cont_end": _at(0, 0)},  # open < cont_end
        {"cont_end": _at(6, 31)},  # cont_end <= close
        {"entry_window_start": _at(5, 51)},  # 창의 시작이 마감 뒤
        {"entry_cutoff": _at(6, 21)},  # 진입 마감이 접속매매 뒤
        {"last_order_at": _at(6, 21)},
        {"last_order_at": _at(0, 0)},
        {"pre_close_at": _at(6, 25)},
        {"close_job_at": _at(6, 29)},  # 폐장 전의 마감 작업
        {"eod_report_at": _at(6, 35)},  # 마감 작업보다 이른 리포트
        {"cycle_slots": (_at(0, 20), _at(0, 10))},  # 순서
        {"cycle_slots": (_at(0, 10), _at(0, 10))},  # 중복
        {"cycle_slots": (_at(0, 0), _at(0, 10))},  # 개장과 같은 시각
        {"cycle_slots": (_at(0, 10), _at(6, 20))},  # 접속매매 종료 시각
    ],
)
def test_session_instants_ordering(over: dict[str, Any]) -> None:
    _rejects(session, **over)


def test_session_instants_helpers() -> None:
    day = session()
    assert not day.in_entry_window(_at(0, 9))
    assert day.in_entry_window(_at(0, 10))
    assert not day.in_entry_window(_at(5, 50))
    assert day.orders_allowed(_at(0, 0))
    assert day.orders_allowed(_at(6, 14))
    assert not day.orders_allowed(_at(6, 15))
    assert session(cycle_slots=()).cycle_slots == ()


def test_rate_rows() -> None:
    assert fee_rate().effective_to is None
    _rejects(fee_rate, effective_to=date(2025, 12, 31))
    _rejects(fee_rate, rate=Decimal(1))
    _rejects(fee_rate, rate=Decimal("-0.001"))
    _rejects(fee_rate, round_unit=0)
    _rejects(tax_rate, effective_to=date(2025, 12, 31))
    # 세율의 끝 날짜는 필수다: 지난 세율을 조용히 연장하지 않는다.
    with pytest.raises(ValidationError):
        TaxRate(**{k: v for k, v in tax_rate().model_dump().items() if k != "effective_to"})


def test_watch_plan_priority_and_cap() -> None:
    watch = WatchPlan(
        p0_holdings=("000660",),
        p1_regime=("069500",),
        p2_candidates=(SYMBOL, "000660"),
        p3_rest=("035420", SYMBOL),
        max_symbols=3,
    )
    assert watch.ordered() == ("000660", "069500", SYMBOL, "035420")
    assert watch.selected() == ("000660", "069500", SYMBOL)
    assert watch.dropped() == ("035420",)
    with pytest.raises(ValidationError):
        WatchPlan(max_symbols=0)


# --------------------------------------------------------------------------- 의도


def test_entry_is_buy_and_exit_is_sell() -> None:
    _rejects(draft, side=Side.SELL)
    _rejects(draft, purpose=IntentPurpose.EXIT_MANUAL, price_style=PriceStyle.EXIT_NORMAL)
    _rejects(intent, side=Side.SELL, reserved_cash_krw=0)
    _rejects(exit_intent, side=Side.BUY, reserved_qty=0)
    _rejects(order, side=Side.SELL)


def test_price_style_must_match_the_purpose() -> None:
    _rejects(draft, price_style=PriceStyle.EXIT_URGENT)
    sell = draft(
        purpose=IntentPurpose.EXIT_DISCRETIONARY,
        side=Side.SELL,
        price_style=PriceStyle.EXIT_URGENT,
        size_bucket=None,
    )
    assert sell.side is Side.SELL
    _rejects(
        draft,
        purpose=IntentPurpose.EXIT_DISCRETIONARY,
        side=Side.SELL,
        price_style=PriceStyle.PASSIVE_LIMIT,
        size_bucket=None,
    )
    # size_bucket은 진입에만 쓴다.
    _rejects(
        draft,
        purpose=IntentPurpose.EXIT_DISCRETIONARY,
        side=Side.SELL,
        price_style=PriceStyle.EXIT_NORMAL,
    )


def test_draft_numeric_bounds() -> None:
    _rejects(draft, stop_loss_pct=Decimal(0))
    _rejects(draft, take_profit_pct=Decimal("-1"))
    _rejects(draft, expected_move_pct=Decimal("-0.1"))
    _rejects(draft, max_hold_days=-1)
    _rejects(draft, requested_qty=0)
    _rejects(draft, stop_loss_pct=3.0)
    _rejects(draft, rationale_ko="가" * 601)


def test_entry_price_policy_never_turns_into_a_market_order() -> None:
    _rejects(policy, final_market=True)
    _rejects(policy, max_reprices=1, reprice_after_s=10)
    _rejects(policy, style=PriceStyle.PASSIVE_LIMIT, final_market=True)
    assert exit_policy().final_market is True
    _rejects(exit_policy, reprice_after_s=None)
    assert exit_policy(max_reprices=0, reprice_after_s=None).max_reprices == 0
    _rejects(policy, ttl_s=0)
    _rejects(policy, limit_price=0)


def test_intent_result_exists_exactly_when_done() -> None:
    _rejects(intent, result=IntentResult.FILLED)
    _rejects(intent, state=IntentState.DONE, reserved_cash_krw=0)
    done = intent(state=IntentState.DONE, result=IntentResult.FILLED, reserved_cash_krw=0)
    assert done.result is IntentResult.FILLED


@pytest.mark.parametrize(
    "state",
    [
        IntentState.AWAITING_APPROVAL,
        IntentState.APPROVED,
        IntentState.SUBMITTING,
        IntentState.DONE,
        IntentState.SHADOWED,
    ],
)
def test_sized_states_need_quantity_and_price_policy(state: IntentState) -> None:
    over: dict[str, Any] = {"state": state}
    if state is IntentState.DONE:
        over["result"] = IntentResult.UNFILLED
    if state in (IntentState.DONE, IntentState.SHADOWED):
        over["reserved_cash_krw"] = 0
    assert intent(**over).qty == 10
    _rejects(intent, **over, qty=0)
    _rejects(intent, **over, price_policy=None)
    _rejects(intent, **over, price_policy=policy(style=PriceStyle.PASSIVE_LIMIT))


@pytest.mark.parametrize(
    "state",
    [IntentState.RISK_REJECTED, IntentState.DENIED, IntentState.EXPIRED, IntentState.CANCELED],
)
def test_unsized_terminal_states_may_have_no_quantity(state: IntentState) -> None:
    rejected = intent(state=state, qty=0, price_policy=None, reserved_cash_krw=0)
    assert rejected.qty == 0


@pytest.mark.parametrize(
    "state",
    [
        IntentState.RISK_REJECTED,
        IntentState.DENIED,
        IntentState.EXPIRED,
        IntentState.CANCELED,
        IntentState.SHADOWED,
        IntentState.DONE,
    ],
)
def test_terminal_intents_hold_no_reservation(state: IntentState) -> None:
    """종결과 예약 해제는 한 트랜잭션이다. 남은 예약은 가용 현금을 영원히 줄인다."""
    over: dict[str, Any] = {"state": state}
    if state is IntentState.DONE:
        over["result"] = IntentResult.UNFILLED
    _rejects(intent, **over)  # 매수 예약 701,000원이 남아 있다
    _rejects(exit_intent, **over)  # 매도 예약 10주가 남아 있다
    assert intent(**over, reserved_cash_krw=0).reserved_cash_krw == 0
    assert exit_intent(**over, reserved_qty=0).reserved_qty == 0


def test_reservation_kind_follows_the_side() -> None:
    _rejects(intent, reserved_qty=5)
    _rejects(exit_intent, reserved_cash_krw=1_000)
    assert exit_intent().reserved_qty == 10


def test_only_entries_wait_for_approval() -> None:
    waiting = intent(state=IntentState.AWAITING_APPROVAL, requires_approval=True)
    assert waiting.requires_approval
    _rejects(exit_intent, requires_approval=True)


def test_claimable() -> None:
    ready = intent()
    assert ready.claimable(T0)
    assert not ready.claimable(ready.valid_until)
    assert not intent(state=IntentState.AWAITING_APPROVAL).claimable(T0)
    assert not intent(state=IntentState.SUBMITTING).claimable(T0)


def test_patches_report_only_the_fields_that_were_set() -> None:
    patch = IntentPatch(reserved_cash_krw=0, state_reason=None)
    assert patch.model_fields_set == {"reserved_cash_krw", "state_reason"}
    assert IntentPatch().model_fields_set == set()


# --------------------------------------------------------------------------- 리스크 판정


def test_rejection_needs_a_reason_code() -> None:
    _rejects(verdict, decision=RiskDecision.REJECT, qty=0, price_policy=None)
    rejected = verdict(decision=RiskDecision.REJECT, qty=0, price_policy=None, reason_code="B03")
    assert rejected.approved is False


@pytest.mark.parametrize("decision", [RiskDecision.APPROVE, RiskDecision.APPROVE_REDUCED])
def test_gate_approval_fixes_quantity_and_price(decision: RiskDecision) -> None:
    assert verdict(decision=decision).approved is True
    _rejects(verdict, decision=decision, qty=0)
    _rejects(verdict, decision=decision, price_policy=None)


def test_presubmit_approval_needs_no_sizing() -> None:
    passed = verdict(stage=RiskStage.PRESUBMIT, qty=0, price_policy=None)
    assert passed.approved is True
    halting = verdict(
        stage=RiskStage.PRESUBMIT,
        decision=RiskDecision.REJECT,
        qty=0,
        price_policy=None,
        reason_code="P2",
        halt_reason=StateReason.DAILY_LOSS,
    )
    assert halting.halt_reason is StateReason.DAILY_LOSS


def test_risk_view_gives_an_empty_view_for_unprepared_symbols() -> None:
    view = RiskView(
        as_of=T0, trade_date=D0, trading=trading_record(), phase=SessionPhase.CONTINUOUS
    )
    empty = view.symbol(SYMBOL)
    assert empty.symbol == SYMBOL
    assert empty.quote is None
    assert empty.in_universe is False
    assert view.counters.entries_today == 0


def test_cash_headroom_may_be_negative_while_available_cash_may_not() -> None:
    """예약이 주문 가능 금액을 넘으면 그 부족분이 보여야 한다(P7이 자기 예약을 되돌려 더한다)."""
    base = {"as_of": T0, "trade_date": D0, "trading": trading_record()}
    view = RiskView(**base, phase=SessionPhase.CONTINUOUS, cash_headroom_krw=-400_000)
    assert view.available_cash_krw == 0
    assert view.cash_headroom_krw + 1_000_000 == 600_000
    with pytest.raises(ValidationError):
        RiskView(**base, phase=SessionPhase.CONTINUOUS, available_cash_krw=-1)


def test_reserved_totals_keep_reservation_and_spending_apart() -> None:
    empty = models_trading.ReservedTotals()
    assert (empty.cash_krw, empty.spent_cash_krw, empty.qty_by_symbol) == (0, 0, {})
    both = models_trading.ReservedTotals(cash_krw=700_000, spent_cash_krw=350_050)
    assert both.cash_krw + both.spent_cash_krw == 1_050_050
    with pytest.raises(ValidationError):
        models_trading.ReservedTotals(spent_cash_krw=-1)


# --------------------------------------------------------------------------- 주문·체결


def test_client_key_is_intent_id_and_sequence() -> None:
    assert order().client_key == f"{INTENT_ID}:1"
    _rejects(order, client_key=f"{INTENT_ID}:2")
    _rejects(order, seq=2)
    second = order(seq=2, client_key=f"{INTENT_ID}:2", replaces_order_id=1)
    assert second.replaces_order_id == 1
    _rejects(order, seq=0, client_key=f"{INTENT_ID}:0")


def test_order_type_and_price_go_together() -> None:
    _rejects(order, limit_price=None)
    _rejects(order, order_type=OrderType.MARKET)  # 지정가가 남아 있다
    _rejects(order, order_type=OrderType.MARKET, limit_price=None)  # 매수 시장가
    sell = order(
        side=Side.SELL,
        purpose=IntentPurpose.EXIT_PROTECTIVE,
        order_type=OrderType.MARKET,
        limit_price=None,
    )
    assert sell.limit_price is None
    for request_over in ({"limit_price": None}, {"order_type": OrderType.MARKET}):
        with pytest.raises(ValidationError):
            OrderRequest(
                **(
                    {
                        "client_key": f"{INTENT_ID}:1",
                        "symbol": SYMBOL,
                        "side": Side.BUY,
                        "qty": 10,
                        "order_type": OrderType.LIMIT,
                        "limit_price": 70_100,
                    }
                    | request_over
                )
            )


def test_order_quantity_accounting() -> None:
    partial = order(state=OrderState.PARTIALLY_FILLED, filled_qty=4, filled_amount_krw=280_400)
    assert partial.remaining_qty == 6
    _rejects(order, filled_qty=8, canceled_qty=3, filled_amount_krw=1)
    _rejects(order, state=OrderState.FILLED, filled_qty=9, filled_amount_krw=1)
    assert (
        order(state=OrderState.FILLED, filled_qty=10, filled_amount_krw=701_000).remaining_qty == 0
    )
    _rejects(order, state=OrderState.CANCELED, filled_qty=4, canceled_qty=5, filled_amount_krw=1)
    canceled = order(
        state=OrderState.CANCELED, filled_qty=4, canceled_qty=6, filled_amount_krw=280_400
    )
    assert canceled.remaining_qty == 0
    _rejects(order, filled_amount_krw=1)  # 체결 수량 0인데 금액이 있다


def test_pending_submit_order_has_no_broker_trace() -> None:
    fresh = order(state=OrderState.PENDING_SUBMIT, broker_order_no=None, id=0)
    assert fresh.broker_order_no is None
    _rejects(order, state=OrderState.PENDING_SUBMIT)  # 브로커 번호가 있다
    _rejects(
        order,
        state=OrderState.PENDING_SUBMIT,
        broker_order_no=None,
        filled_qty=1,
        filled_amount_krw=70_100,
    )


def test_resend_counter_is_capped_at_one() -> None:
    assert order(not_sent_resends=1).not_sent_resends == 1
    _rejects(order, not_sent_resends=2)


def test_cancel_attempts_are_numbered_without_an_upper_bound() -> None:
    """시도 행은 보내기 전에 쓴다. 번호에 상한이 있으면 그 뒤로는 kill도 취소를 보낼 수 없다."""
    base = {
        "order_id": 1,
        "reason": CancelReason.KILL,
        "state": OrderActionState.PENDING,
        "created_at": T0,
    }
    for attempt in (1, 3, 4, 17):
        assert models_trading.OrderAction(**base, attempt=attempt).attempt == attempt
    with pytest.raises(ValidationError):
        models_trading.OrderAction(**base, attempt=0)


def test_exec_fill_rules() -> None:
    assert fill().cum_qty_after == 4
    _rejects(fill, qty=0)
    _rejects(fill, price=None)
    _rejects(fill, cum_qty_after=3)  # 누적이 증가분보다 작다
    _rejects(fill, amount_krw=-1)
    _rejects(fill, fee_krw=-1)
    _rejects(fill, tax_krw=-1)
    _rejects(fill, order_id=0)


def test_adjustment_fill_carries_signed_amounts_but_no_quantity() -> None:
    adjustment = fill(
        kind=FillKind.ADJ, qty=0, cum_qty_after=10, price=None, amount_krw=-30, fee_krw=-2
    )
    assert adjustment.amount_krw == -30
    _rejects(fill, kind=FillKind.ADJ)  # 수량이 0이 아니다


def test_order_event_cumulative_quantity() -> None:
    def event(**over: Any) -> OrderEvent:
        values: dict[str, Any] = {
            "broker_order_no": "0001234",
            "symbol": SYMBOL,
            "kind": OrderEventKind.FILL,
            "received_at": T0,
        }
        return OrderEvent(**(values | over))

    assert event(order_qty=10, remaining_qty=6).cum_filled_qty == 4
    assert event(order_qty=10, remaining_qty=0).cum_filled_qty == 10
    assert event(order_qty=10).cum_filled_qty is None
    assert event(remaining_qty=6).cum_filled_qty is None
    # 말이 안 되는 값은 추측하지 않는다.
    assert event(order_qty=10, remaining_qty=11).cum_filled_qty is None


# --------------------------------------------------------------------------- 계좌


def test_holding_and_snapshot_rules() -> None:
    _rejects(holding, sellable_qty=11)
    _rejects(holding, avg_cost=Decimal("-1"))
    snapshot = account()
    assert snapshot.holding("000660") is not None
    assert snapshot.holding("035420") is None
    _rejects(account, holdings=(holding(), holding()))
    with pytest.raises(ValidationError):
        HoldingsSnapshot(holdings=(holding(), holding()), as_of=T0)


def test_flat_position_has_no_cost() -> None:
    assert position().is_open
    flat = position(qty=0, cost_basis_krw=0, buy_fee_pool_krw=0, avg_cost=Decimal(0))
    assert not flat.is_open
    _rejects(position, qty=0)
    _rejects(position, qty=0, cost_basis_krw=0)  # 수수료 풀이 남아 있다


def test_plan_levels() -> None:
    assert plan(tp_price=None).tp_price is None
    _rejects(plan, tp_price=68_000)
    _rejects(plan, tp_price=67_000)
    _rejects(plan, plan_version=0)


def test_tighten_result_explains_every_refusal() -> None:
    assert TightenResult(applied=True, stop_price=69_000).reason is None
    refused = TightenResult(applied=False, stop_price=68_000, reason=TightenReject.NOT_TIGHTER)
    assert refused.reason is TightenReject.NOT_TIGHTER
    with pytest.raises(ValidationError):
        TightenResult(applied=False)
    with pytest.raises(ValidationError):
        TightenResult(applied=True, reason=TightenReject.DUPLICATE)


def test_reconcile_run_outcome_and_finish_time_go_together() -> None:
    def run(**over: Any) -> ReconcileRun:
        values: dict[str, Any] = {
            "scope": ReconcileScope.FULL,
            "trigger": ReconcileTrigger.SCHEDULE,
            "started_at": T0,
        }
        return ReconcileRun(**(values | over))

    assert run().outcome is None
    finished = run(outcome=ReconcileOutcome.CLEAN, finished_at=T0 + timedelta(seconds=3))
    assert finished.outcome is ReconcileOutcome.CLEAN
    with pytest.raises(ValidationError):
        run(outcome=ReconcileOutcome.FAILED)
    with pytest.raises(ValidationError):
        run(finished_at=T0)


def test_symbol_block_activity() -> None:
    def block(**over: Any) -> SymbolBlock:
        values: dict[str, Any] = {
            "symbol": SYMBOL,
            "reason": SymbolBlockReason.UNKNOWN_ORDER,
            "scope": BlockScope.ALL,
            "created_at": T0,
        }
        return SymbolBlock(**(values | over))

    later = T0 + timedelta(hours=1)
    assert block().active(later)
    assert not block(cleared_at=T0).active(later)
    assert block(expires_at=later).active(T0)
    assert not block(expires_at=later).active(later)


# --------------------------------------------------------------------------- 에이전트


def test_slot_names() -> None:
    assert [candidate_slot(i) for i in (0, 11)] == ["C01", "C12"]
    assert [holding_slot(i) for i in (0, 9)] == ["H01", "H10"]
    _rejects(candidate_row, slot="C13")
    _rejects(candidate_row, slot="H01")
    _rejects(holding_row, slot="H11")


def test_wire_models_parse_provider_json_and_ignore_unknown_keys() -> None:
    raw = wire_decision()
    raw["confidence_note"] = "스키마에 없는 키"
    raw["entries"][0]["extra"] = 1
    decision = CycleDecision.model_validate_json(json.dumps(raw))
    assert decision.market_view is MarketView.NEUTRAL
    assert decision.data_quality is DataQuality.OK
    assert decision.holdings[0].action is HoldingActionKind.HOLD
    entry = decision.entries[0]
    assert entry.entry_style is EntryStyle.MARKETABLE_LIMIT
    assert entry.evidence == [EvidenceTag.BREAKOUT, EvidenceTag.VOLUME]
    assert not hasattr(decision, "confidence_note")
    with pytest.raises(ValidationError):
        decision.summary_ko = "바꿀 수 없다"


@pytest.mark.parametrize(
    "missing", ["snapshot_id", "holdings", "entries", "no_entry_reason_ko", "summary_ko"]
)
def test_wire_decision_requires_every_key(missing: str) -> None:
    raw = wire_decision()
    del raw[missing]
    with pytest.raises(ValidationError):
        CycleDecision.model_validate(raw)


def test_wire_items_reject_unknown_slots_and_empty_evidence() -> None:
    raw = wire_decision()
    raw["entries"][0]["slot"] = "C99"
    with pytest.raises(ValidationError):
        CycleDecision.model_validate(raw)
    raw = wire_decision()
    raw["holdings"][0]["evidence"] = []
    with pytest.raises(ValidationError):
        CycleDecision.model_validate(raw)
    raw = wire_decision()
    raw["entries"][0]["conviction"] = "certain"
    with pytest.raises(ValidationError):
        CycleDecision.model_validate(raw)


def _schema_nodes(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        found.append(node)
        for child in node.values():
            found.extend(_schema_nodes(child))
    elif isinstance(node, list):
        for child in node:
            found.extend(_schema_nodes(child))
    return found


@pytest.mark.parametrize("model", [CycleDecision, EntryProposal, HoldingAction])
def test_wire_schema_fits_structured_output_rules(model: type[BaseModel]) -> None:
    """제공자의 구조화 출력 제약: 모든 키 필수, 기본값·수치 범위·길이 제한 없음."""
    schema = model.model_json_schema()
    for node in _schema_nodes(schema):
        if node.get("type") == "object" and "properties" in node:
            assert sorted(node["required"]) == sorted(node["properties"]), node.get("title")
        assert "default" not in node or node.get("type") == "object"
        for keyword in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
            assert keyword not in node
        for keyword in ("maxLength", "minLength", "pattern", "maxItems", "prefixItems"):
            assert keyword not in node
        assert node.get("minItems", 1) in (0, 1)
    assert all("description" in prop for prop in schema["properties"].values())


@pytest.mark.parametrize(
    ("value", "expected"),
    [(3.0, "3.0000"), (2.5, "2.5000"), (0.1, "0.1000"), (1.23456, "1.2346"), (7, "7.0000")],
)
def test_wire_pct_turns_floats_into_exact_decimals(value: float, expected: str) -> None:
    assert str(wire_pct(value)) == expected


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True])
def test_wire_pct_rejects_non_finite_values(bad: float) -> None:
    with pytest.raises(ValueError, match="유한"):
        wire_pct(bad)


def test_context_slot_map_must_match_the_tables() -> None:
    ctx = context()
    candidate = ctx.resolve("C01")
    held = ctx.resolve("H01")
    assert candidate is not None
    assert held is not None
    assert (candidate.symbol, candidate.ref_price) == (SYMBOL, 70_000)
    assert held.position_id == "pos:000660:2026-12-22:1"
    assert ctx.resolve("C02") is None
    slots = ctx.slot_map
    _rejects(context, slot_map=slots[:1])  # 후보가 표에 없다
    _rejects(context, slot_map=(*slots, slots[0]))  # 같은 슬롯 두 번
    _rejects(context, candidates=())  # 표에 없는 슬롯이 대응표에 있다
    _rejects(context, candidates=(candidate_row(), candidate_row()))
    assert context(holdings=(), candidates=(), slot_map=()).slot_map == ()


def test_decision_outcome_has_a_value_exactly_when_ok() -> None:
    decision = CycleDecision.model_validate(wire_decision())
    ok = DecisionOutcome(status=DecisionStatus.OK, value=decision, model_name="rules:v1")
    assert ok.value is decision
    with pytest.raises(ValidationError):
        DecisionOutcome(status=DecisionStatus.OK, model_name="rules:v1")
    with pytest.raises(ValidationError):
        DecisionOutcome(status=DecisionStatus.TIMEOUT, value=decision, model_name="rules:v1")
    failed = DecisionOutcome(
        status=DecisionStatus.TIMEOUT, model_name="rules:v1", error="시간 초과"
    )
    assert failed.value is None


def test_llm_usage_counts_are_consistent() -> None:
    def usage(**overrides: Any) -> LlmUsage:
        fields: dict[str, Any] = {
            "trade_date": D0,
            "provider": "anthropic",
            "model": "model-x",
            "n_calls": 3,
            "n_failed": 1,
            "input_tokens": 1200,
            "output_tokens": 300,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "cost_usd_micros": 4500,
        }
        return LlmUsage(**{**fields, **overrides})

    row = usage()
    assert LlmUsage.model_validate_json(row.model_dump_json()) == row
    assert usage(n_calls=0, n_failed=0).n_calls == 0
    _rejects(usage, n_failed=4)  # 실패가 전체보다 많을 수 없다
    _rejects(usage, cost_usd_micros=-1)
    _rejects(usage, provider="")
    _rejects(usage, cost_usd_micros=1.5)  # 비용은 정수 micro-USD다


def test_run_skip_reason_exists_exactly_when_skipped() -> None:
    assert agent_run().skip_reason is None
    skipped = agent_run(status=RunStatus.SKIPPED, skip_reason=SkipReason.LLM_MODE_OFF)
    assert skipped.skip_reason is SkipReason.LLM_MODE_OFF
    _rejects(agent_run, status=RunStatus.SKIPPED)
    _rejects(agent_run, skip_reason=SkipReason.ACCOUNT_STALE)


def test_decision_record_fallback_reason() -> None:
    assert decision_record().fallback_reason is None
    fallback = decision_record(
        status=DecisionRecordStatus.HOLD_FALLBACK, fallback_reason=DecisionStatus.TIMEOUT
    )
    assert fallback.fallback_reason is DecisionStatus.TIMEOUT
    _rejects(decision_record, status=DecisionRecordStatus.HOLD_FALLBACK)
    _rejects(decision_record, fallback_reason=DecisionStatus.TIMEOUT)


def test_decision_item_kind_and_action() -> None:
    _rejects(decision_item, action=DecisionAction.HOLD)
    _rejects(decision_item, kind=DecisionItemKind.HOLDING)
    held = decision_item(
        kind=DecisionItemKind.HOLDING,
        action=DecisionAction.TIGHTEN_STOP,
        slot="H01",
        new_stop_loss_pct=Decimal("1.5"),
    )
    assert held.action is DecisionAction.TIGHTEN_STOP
    _rejects(decision_item, result=ItemResult.REJECTED)
    _rejects(decision_item, reject_reason="V2: 알 수 없는 슬롯")
    rejected = decision_item(result=ItemResult.REJECTED, reject_reason="V5: 범위 밖")
    assert rejected.reject_reason is not None


def test_approval_request_rules() -> None:
    assert approval().resolved_at is None
    _rejects(approval, expires_at=T0)
    _rejects(approval, resolved_at=T0)
    _rejects(approval, status=ApprovalStatus.APPROVED)
    done = approval(status=ApprovalStatus.APPROVED, resolved_at=T0, resolved_by="telegram:99")
    assert done.resolved_by == "telegram:99"
    for nonce in ("0A1B2C3D", "0a1b2c3", "0a1b2c3d4", "zzzzzzzz"):
        _rejects(approval, nonce=nonce)


# --------------------------------------------------------------------------- 운영


def test_running_has_no_reasons_and_other_states_need_their_own() -> None:
    assert trading_record().reasons == ()
    _rejects(trading_record, reasons=(StateReason.OPERATOR,))
    _rejects(trading_record, state=TradingState.PAUSED)
    _rejects(trading_record, state=TradingState.PAUSED, reasons=(StateReason.DAILY_LOSS,))
    _rejects(trading_record, state=TradingState.HALTED)
    _rejects(trading_record, state=TradingState.HALTED, reasons=(StateReason.OPERATOR,))
    _rejects(
        trading_record,
        state=TradingState.HALTED,
        reasons=(StateReason.DAILY_LOSS, StateReason.OPERATOR_KILL),
    )
    _rejects(trading_record, state=TradingState.KILLED, reasons=(StateReason.DAILY_LOSS,))
    _rejects(
        trading_record,
        state=TradingState.KILLED,
        reasons=(StateReason.OPERATOR_KILL, StateReason.OPERATOR),
    )
    killed = trading_record(
        state=TradingState.KILLED,
        reasons=(StateReason.ORDER_PATH_FAULT, StateReason.OPERATOR_KILL),
    )
    assert not killed.permits_cancel()


def test_trading_record_normalises_reasons_and_limits_prev_state() -> None:
    record = trading_record(
        state=TradingState.HALTED,
        reasons=(StateReason.DRAWDOWN, StateReason.DAILY_LOSS, StateReason.DRAWDOWN),
        prev_state=TradingState.RUNNING,
    )
    assert record.reasons == (StateReason.DAILY_LOSS, StateReason.DRAWDOWN)
    assert record.permits(IntentPurpose.EXIT_PROTECTIVE)
    assert not record.permits(IntentPurpose.ENTRY)
    assert record.permits_cancel()
    for bad in (TradingState.HALTED, TradingState.KILLED):
        _rejects(
            trading_record,
            state=TradingState.HALTED,
            reasons=(StateReason.DAILY_LOSS,),
            prev_state=bad,
        )
    _rejects(trading_record, version=0)


def test_new_command_rules() -> None:
    assert new_command().priority == 1
    _rejects(new_command, expires_at=T0)
    _rejects(new_command, idempotency_key="short")
    _rejects(new_command, idempotency_key="k" * 129)
    _rejects(new_command, priority=10)
    _rejects(new_command, payload={"ratio": 1.5})


def test_notification_edit_needs_a_target() -> None:
    assert notification().op is NotificationOp.SEND
    _rejects(notification, op=NotificationOp.EDIT)
    _rejects(notification, edit_of_id=3)
    assert notification(op=NotificationOp.EDIT, edit_of_id=3).edit_of_id == 3
    _rejects(notification, text_html="")
    _rejects(notification, text_html="가" * 4097)


def test_notification_kind_is_free_text_for_event_types_and_direct_kinds() -> None:
    """`kind`는 이벤트 type이거나 직접 알림의 이름이다(닫힌 enum이 아니다)."""
    for kind in (
        "morning_notice",
        "test",
        "reply",
        "command.confirm",
        "command.result",
        "approval.requested",
        "report.daily_published",
        "position.plan_updated",
    ):
        assert notification(kind=kind).kind == kind
    _rejects(notification, kind="")


def test_audit_action_names_are_shared_constants() -> None:
    """api(로그인)와 trader(명령 감사)가 쓰고 감사 감시기와 대시보드가 읽는 글자가 같다."""
    assert models_ops.AUDIT_ACTION_LOGIN == "login"
    assert models_ops.AUDIT_ACTION_LOGIN_LOCKOUT == "login_lockout"
    assert models_ops.AUDIT_ACTION_LOGOUT == "logout"
    assert models_ops.AUDIT_ACTION_COMMAND_PREFIX == "command:"
    names = sorted(name for name in vars(models_ops) if name.startswith("AUDIT_ACTION_"))
    assert names == [
        "AUDIT_ACTION_COMMAND_PREFIX",
        "AUDIT_ACTION_LOGIN",
        "AUDIT_ACTION_LOGIN_LOCKOUT",
        "AUDIT_ACTION_LOGOUT",
    ]
    # 명령 감사 행의 action은 접두사 + 명령 type이고, 로그인 계열과 겹치지 않는다.
    for command_type in COMMAND_CATALOGUE:
        action = models_ops.AUDIT_ACTION_COMMAND_PREFIX + command_type
        assert action.startswith("command:")
        assert action not in (
            models_ops.AUDIT_ACTION_LOGIN,
            models_ops.AUDIT_ACTION_LOGIN_LOCKOUT,
            models_ops.AUDIT_ACTION_LOGOUT,
        )


def test_job_run_finish_time() -> None:
    assert job_run().finished_at is None
    _rejects(job_run, finished_at=T0)
    _rejects(job_run, status=JobRunStatus.OK)
    done = job_run(status=JobRunStatus.OK, finished_at=T0, duration_ms=12)
    assert done.duration_ms == 12


@pytest.mark.parametrize("path", ["/abs/backup.sqlite3", "../escape", "a/../../b", "a/.."])
def test_artifact_path_stays_inside_the_data_directory(path: str) -> None:
    def artifact(rel_path: str) -> Artifact:
        return Artifact(
            kind=ArtifactKind.BACKUP_LEDGER,
            rel_path=rel_path,
            sha256="0" * 64,
            size_bytes=1,
            created_at=T0,
            created_by="system:maintenance",
        )

    assert artifact("backups/ledger-20261223.sqlite3").rel_path.startswith("backups/")
    with pytest.raises(ValidationError):
        artifact(path)


def test_page_is_generic_over_its_items() -> None:
    page = Page[int](items=(1, 2, 3), next_cursor="abc")
    assert page.items == (1, 2, 3)
    assert Page[Quote](items=(quote(),)).next_cursor is None
    with pytest.raises(ValidationError):
        Page[int](items=("x",))


def test_access_token_hides_its_value_and_knows_when_it_is_usable() -> None:
    token = AccessToken(
        value=SecretStr("tok-very-secret"),
        env=KiwoomEnv.MOCK,
        issued_at=T0,
        expires_at=T0 + timedelta(hours=1),
    )
    assert "tok-very-secret" not in repr(token)
    assert "tok-very-secret" not in str(token.model_dump())
    assert "tok-very-secret" not in token.model_dump_json()
    assert token.value.get_secret_value() == "tok-very-secret"
    assert token.usable(T0)
    assert token.usable(T0, margin_s=3_599)
    assert not token.usable(T0, margin_s=3_600)
    assert not token.usable(T0 + timedelta(hours=1))

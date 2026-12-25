"""`testkit/builders.py`: 기본값의 유효성, 상태를 따라오는 필드, 원장에 그대로 들어가는 한 장면."""

import inspect
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from kiwoom_agent.core import enums as e
from kiwoom_agent.core import (
    models_account,
    models_agent,
    models_market,
    models_ops,
    models_trading,
)
from kiwoom_agent.core.commands import OrderCancel, TradingPause
from kiwoom_agent.core.events import EventRecord, NewEvent, PositionUpdated
from kiwoom_agent.core.money import pct_change, spread_bps
from kiwoom_agent.core.timeutil import hhmm_text, kst_time_of, trade_date_of, utc_text
from kiwoom_agent.storage.sqlreg import encode_row
from kiwoom_agent.testkit import builders
from kiwoom_agent.testkit.dates import D0, D_HOLIDAY, D_LATE_OPEN, D_NEXT, D_SAT, kst
from kiwoom_agent.testkit.db import ledger_rows, trader_settings
from kiwoom_agent.testkit.ids import SYM_A, SYM_B, SYM_ETF

NOW = kst(D0, "09:30")
RUN = "run:2026-12-23:cycle:0930"
ENTRY = f"int:{RUN}:E:C01"  # 기본 의도: SYM_A 매수
EXIT = f"int:{RUN}:H:H01"  # 같은 종목을 에이전트가 파는 의도
POSITION = "pos:990001:2026-12-23:1"

# 빌더 → 만드는 모델. testing.md 5.3절의 목록에 api.md A-TK-01의 로그인 세션을 더했다.
MODELS: Mapping[str, type[BaseModel]] = {
    "an_instrument": models_market.Instrument,
    "a_quote": models_market.Quote,
    "a_book": models_market.BookTop,
    "a_bar": models_market.Bar,
    "a_market_day": models_market.MarketDay,
    "a_session": models_market.SessionInstants,
    "a_symbol_status": models_market.SymbolStatus,
    "a_fee_rate": models_market.FeeRate,
    "a_tax_rate": models_market.TaxRate,
    "an_intent_draft": models_trading.IntentDraft,
    "an_intent": models_trading.OrderIntent,
    "a_verdict": models_trading.RiskVerdict,
    "an_order": models_trading.Order,
    "an_order_action": models_trading.OrderAction,
    "a_fill": models_trading.Fill,
    "an_order_request": models_trading.OrderRequest,
    "a_cancel_request": models_trading.CancelRequest,
    "an_order_ack": models_trading.OrderAck,
    "a_cancel_ack": models_trading.CancelAck,
    "a_broker_order": models_trading.BrokerOrder,
    "a_broker_fill": models_trading.BrokerFill,
    "an_order_event": models_trading.OrderEvent,
    "a_risk_view": models_trading.RiskView,
    "a_cash_balance": models_account.CashBalance,
    "a_holding": models_account.Holding,
    "a_holdings_snapshot": models_account.HoldingsSnapshot,
    "an_account_snapshot": models_account.AccountSnapshot,
    "a_balance_event": models_account.BalanceEvent,
    "a_position": models_account.Position,
    "a_plan": models_account.PositionPlan,
    "a_symbol_block": models_account.SymbolBlock,
    "a_reconcile_run": models_account.ReconcileRun,
    "a_reconcile_diff": models_account.ReconcileDiff,
    "a_ledger_adjustment": models_account.LedgerAdjustment,
    "a_foreign_order": models_account.ForeignOrder,
    "a_cycle_context": models_agent.CycleContext,
    "a_cycle_request": models_agent.CycleRequest,
    "an_entry_proposal": models_agent.EntryProposal,
    "a_holding_action": models_agent.HoldingAction,
    "a_cycle_decision": models_agent.CycleDecision,
    "a_model_call": models_agent.ModelCall,
    "a_decision_outcome": models_agent.DecisionOutcome,
    "an_agent_run": models_agent.AgentRun,
    "a_decision_record": models_agent.DecisionRecord,
    "a_decision_item": models_agent.DecisionItem,
    "an_approval": models_agent.ApprovalRequest,
    "a_command": models_ops.NewCommand,
    "a_command_record": models_ops.CommandRecord,
    "an_event": NewEvent,
    "an_event_record": EventRecord,
    "a_trading_state": models_ops.TradingStateRecord,
    "a_job_slot": models_ops.JobSlot,
    "a_job_run": models_ops.JobRun,
    "a_notification_draft": models_ops.NotificationDraft,
    "a_notification": models_ops.Notification,
    "a_heartbeat": models_ops.Heartbeat,
    "an_auth_session": models_ops.AuthSession,
}

_EVENT = PositionUpdated(symbol=SYM_B, position_id="pos", qty=5, avg_cost=Decimal(70_000))
_PAYLOADS = {"a_command": TradingPause(), "an_event": _EVENT, "an_event_record": _EVENT}


def _make(name: str, /, **overrides: Any) -> Any:
    build = getattr(builders, name)
    return build(_PAYLOADS[name], **overrides) if name in _PAYLOADS else build(**overrides)


def _after(seconds: float) -> datetime:
    return NOW + timedelta(seconds=seconds)


# --------------------------------------------------------------------------- 모든 빌더


def test_the_table_lists_every_builder() -> None:
    public = {
        name
        for name, item in vars(builders).items()
        if inspect.isfunction(item)
        and item.__module__ == builders.__name__
        and not name.startswith("_")
    }
    assert public == {*MODELS, "some_bars"}


@pytest.mark.parametrize("name", MODELS)
def test_defaults_are_a_valid_model(name: str) -> None:
    model = _make(name)
    assert type(model) is MODELS[name]
    if name != "an_event":
        # NewEvent의 payload는 타입이 이벤트마다 달라 덤프로 돌아오지 않는다. 원장에는
        # `to_record`를 거친 EventRecord가 들어가고, 그 왕복은 `an_event_record`가 확인한다.
        assert type(model).model_validate(model.model_dump()) == model


@pytest.mark.parametrize("name", MODELS)
def test_overrides_are_exactly_the_model_fields(name: str) -> None:
    model = _make(name)
    fields = dict(model)
    if name in ("a_command", "an_event", "an_event_record"):
        del fields["payload"]  # 위치 인자로 준다
    assert _make(name, **fields) == model
    with pytest.raises(TypeError, match="no_such_field"):
        _make(name, no_such_field=1)


def test_contradictions_are_refused_by_core() -> None:
    with pytest.raises(ValidationError, match="RUNNING"):
        builders.a_trading_state(state=e.TradingState.RUNNING, reasons=(e.StateReason.OPERATOR,))


# --------------------------------------------------------------------------- 기본값

DEFAULTS: Mapping[str, Mapping[str, Any]] = {
    "an_instrument": {"prev_close": 69_000, "upper_limit": 89_700, "lower_limit": 48_300},
    "a_quote": {"price": 70_000, "change_pct": Decimal("1.4493"), "turnover_krw": 8_400_000_000},
    "a_book": {"bid1": 69_900, "ask1": 70_000, "at": NOW, "received_at": NOW},
    "a_bar": {"start_at": _after(-60), "open": 69_900, "close": 70_000, "complete": True},
    "a_market_day": {"date": D0, "is_open": True, "open_time": "09:00", "close_time": "15:30"},
    "a_tax_rate": {"rate": Decimal("0.0020")},
    "an_intent_draft": {
        "purpose": e.IntentPurpose.ENTRY,
        "side": e.Side.BUY,
        "intent_id": ENTRY,
        "run_id": RUN,
        "decision_item_id": f"dec:{RUN}:E:C01",
        "position_id": None,
        "valid_until": _after(120),
    },
    "an_intent": {
        "state": e.IntentState.APPROVED,
        "qty": 10,
        "reserved_cash_krw": 702_450,
        "reserved_qty": 0,
        "requires_approval": False,
    },
    "a_verdict": {
        "decision": e.RiskDecision.APPROVE,
        "reason_code": None,
        "qty": 10,
        "size_binding": e.SizeConstraint.WEIGHT,
        "cost_pct": Decimal("1.1430"),
        "est_cost_krw": 702_450,
    },
    "an_order": {
        "id": 0,
        "state": e.OrderState.PENDING_SUBMIT,
        "client_key": f"{ENTRY}:1",
        "limit_price": 70_000,
        "broker_order_no": None,
        "filled_qty": 0,
        "sent_at": None,
        "updated_at": NOW,
    },
    "an_order_action": {"state": e.OrderActionState.PENDING, "attempt": 1, "sent_at": None},
    "a_fill": {"qty": 10, "cum_qty_after": 10, "amount_krw": 700_000, "fee_krw": 2_450},
    "a_broker_order": {"remaining_qty": 10, "filled_qty": 0, "filled_amount_krw": 0},
    "a_broker_fill": {"filled_amount_krw": 700_000, "fee_krw": 2_450, "tax_krw": 0},
    "an_order_event": {"kind": e.OrderEventKind.FILL, "cum_filled_qty": 10, "exec_qty_hint": 10},
    "a_holdings_snapshot": {"total_eval_krw": 700_000, "total_purchase_krw": 700_000},
    "an_account_snapshot": {"d2_estimated_krw": 9_300_000, "equity_krw": 10_000_000},
    "a_position": {
        "qty": 10,
        "cost_basis_krw": 700_000,
        "buy_fee_pool_krw": 2_450,
        "opened_at": NOW,
        "realized_trade_date": D0,
    },
    "a_reconcile_diff": {
        "severity": e.DiffSeverity.BLOCKING,
        "action": e.DiffAction.BLOCKED,
        "confirmed": 2,
    },
    "a_reconcile_run": {"outcome": None, "finished_at": None, "calls": 0},
    "a_foreign_order": {"status": e.ForeignOrderStatus.OPEN, "remaining_qty": 10},
    "an_agent_run": {"run_id": RUN, "slot": "0930", "status": e.RunStatus.RUNNING},
    "a_decision_record": {"decision_id": f"dec:{RUN}", "valid_until": _after(120)},
    "a_decision_item": {"item_id": f"dec:{RUN}:E:C01", "result": e.ItemResult.ACCEPTED},
    "a_model_call": {"status": e.DecisionStatus.OK, "finished_at": _after(1.2)},
    "an_approval": {
        "approval_id": f"ap:{ENTRY}",
        "est_cost_krw": 702_450,
        "expires_at": _after(120),
        "resolved_at": None,
    },
    "a_command": {"actor": "dashboard:operator", "created_at": NOW, "priority": 0},
    "a_command_record": {"id": 1, "status": e.CommandStatus.PENDING, "claimed_at": None},
    "an_event": {"symbol": SYM_B, "trade_date": D0},
    "an_event_record": {"id": 1, "type": "position.updated", "topic": "position", "ts": NOW},
    "a_trading_state": {"state": e.TradingState.RUNNING, "reasons": ()},
    "a_job_slot": {"run_key": "job:intraday_cycle:2026-12-23:0930", "due": NOW},
    "a_job_run": {"run_key": "job:intraday_cycle:2026-12-23:0930", "finished_at": None},
    "a_notification": {"status": e.NotificationStatus.PENDING, "attempts": 0},
    "an_auth_session": {"expires_at": _after(43_200), "revoked_at": None},
}


@pytest.mark.parametrize("name", DEFAULTS)
def test_default_values(name: str) -> None:
    model = _make(name)
    assert {field: getattr(model, field) for field in DEFAULTS[name]} == DEFAULTS[name]


# --------------------------------------------------------------------------- 따라오는 필드
#
# 준 값 → 기본값과 달라지는 필드 **전부**. 적지 않은 필드는 기본값 그대로다.

type Case = tuple[str, Mapping[str, Any], Mapping[str, Any]]


def _empty(*fields: str) -> dict[str, None]:
    return dict.fromkeys(fields)


_MARKET: list[Case] = [
    (
        "an_instrument",
        {"symbol": SYM_ETF},
        {"name": "시험 ETF", "instrument_class": e.InstrumentClass.ETF},
    ),
    ("an_instrument", {"symbol": "123456"}, {"name": "시험 123456"}),
    ("an_instrument", {"prev_close": 9_990}, {"upper_limit": 12_900, "lower_limit": 7_000}),
    ("an_instrument", {"prev_close": None}, _empty("upper_limit", "lower_limit")),
    (
        "a_quote",
        {"price": 71_000},
        {"change_pct": Decimal("2.8986"), "turnover_krw": 8_520_000_000},
    ),
    ("a_quote", {"price": 71_000, "change_pct": None}, {"turnover_krw": 8_520_000_000}),
    ("a_quote", {"prev_close": None, "volume": None}, _empty("change_pct", "turnover_krw")),
    ("a_quote", {"at": _after(-60)}, {"received_at": _after(-60)}),
    ("a_quote", {"received_at": _after(3)}, {"at": _after(3)}),
    ("a_book", {"bid1": 9_900, "at": _after(3)}, {"ask1": 10_000, "received_at": _after(3)}),
    ("a_book", {"ask1": 9_900, "received_at": _after(3)}, {"bid1": 9_800, "at": _after(3)}),
    ("a_bar", {"close": 50}, {"open": 50, "high": 50, "low": 50, "turnover_krw": 50_000}),
    ("a_bar", {"open": 50}, {"close": 50, "high": 50, "low": 50, "turnover_krw": 50_000}),
    ("a_bar", {"open": 100, "close": 90}, {"high": 100, "low": 90, "turnover_krw": 90_000}),
    ("a_bar", {"open": 100, "close": 90, "low": 80}, {"high": 100, "turnover_krw": 90_000}),
    ("a_bar", {"volume": 2}, {"turnover_krw": 140_000}),
    ("a_bar", {"interval": e.BarInterval.DAY_1}, {"start_at": kst(D0, "00:00") - timedelta(1)}),
    (
        "a_market_day",
        {"date": D_SAT},
        {"kind": e.DayKind.WEEKEND, "is_open": False, **_empty("open_time", "close_time")},
    ),
    (
        "a_market_day",
        {"is_open": False},
        {"kind": e.DayKind.MANUAL_CLOSED, **_empty("open_time", "close_time")},
    ),
    ("a_market_day", {"date": D_LATE_OPEN}, {"kind": e.DayKind.LATE_OPEN, "open_time": "10:00"}),
    ("a_market_day", {"date": D_HOLIDAY, "is_open": True}, {}),
    ("a_market_day", {"kind": e.DayKind.EARLY_CLOSE}, {"close_time": "12:30"}),
    ("a_tax_rate", {"instrument_class": e.InstrumentClass.ETF}, {"rate": Decimal(0)}),
]

_WITHOUT_RUN = _empty("run_id", "decision_item_id")
_EXIT = {
    "side": e.Side.SELL,
    "price_style": e.PriceStyle.EXIT_NORMAL,
    "position_id": POSITION,
    "rationale_ko": "보유 이유가 사라졌다.",
    **_empty("size_bucket", "conviction", "stop_loss_pct", "take_profit_pct"),
    **_empty("expected_move_pct", "max_hold_days"),
}
_AGENT_EXIT = _EXIT | {
    "purpose": e.IntentPurpose.EXIT_DISCRETIONARY,
    "intent_id": EXIT,
    "decision_item_id": f"dec:{RUN}:H:H01",
}
_DRAFTS: list[Case] = [
    (
        "an_intent_draft",
        {"symbol": SYM_B},
        {"intent_id": f"int:{RUN}:E:C02", "decision_item_id": f"dec:{RUN}:E:C02"},
    ),
    (
        "an_intent_draft",
        {"symbol": "123456"},
        {"intent_id": f"int:{RUN}:E:123456", "decision_item_id": f"dec:{RUN}:E:123456"},
    ),
    (
        "an_intent_draft",
        {"run_id": "run:x"},
        {"intent_id": "int:run:x:E:C01", "decision_item_id": "dec:run:x:E:C01"},
    ),
    ("an_intent_draft", {"side": e.Side.SELL}, _AGENT_EXIT),
    ("an_intent_draft", {"purpose": e.IntentPurpose.EXIT_DISCRETIONARY}, _AGENT_EXIT),
    (
        "an_intent_draft",
        {"purpose": e.IntentPurpose.EXIT_PROTECTIVE},
        _EXIT
        | _WITHOUT_RUN
        | {
            "source": e.IntentSource.STOP,
            "intent_id": f"int:stop:{POSITION}:stop_loss:1",
            "price_style": e.PriceStyle.EXIT_URGENT,
        },
    ),
    (
        # 같은 종목을 다시 산 포지션의 손절은 다른 의도다.
        "an_intent_draft",
        {"source": e.IntentSource.STOP, "position_id": "pos:x"},
        _EXIT
        | _WITHOUT_RUN
        | {
            "purpose": e.IntentPurpose.EXIT_PROTECTIVE,
            "intent_id": "int:stop:pos:x:stop_loss:1",
            "position_id": "pos:x",
            "price_style": e.PriceStyle.EXIT_URGENT,
        },
    ),
    (
        "an_intent_draft",
        {"source": e.IntentSource.MANUAL},
        _EXIT
        | _WITHOUT_RUN
        | {
            "purpose": e.IntentPurpose.EXIT_MANUAL,
            "intent_id": "int:man:1:990001",
            "price_style": e.PriceStyle.EXIT_URGENT,
        },
    ),
    (
        "an_intent_draft",
        {"purpose": e.IntentPurpose.EXIT_EOD},
        _EXIT
        | _WITHOUT_RUN
        | {
            "source": e.IntentSource.EOD,
            "intent_id": "int:eod:2026-12-23:990001:1",
            "price_style": e.PriceStyle.EXIT_URGENT,
        },
    ),
    (
        "an_intent_draft",
        {"source": e.IntentSource.RECOVERY},
        _WITHOUT_RUN | {"intent_id": "int:rec:2026-12-23:990001-B1"},
    ),
    (
        "an_intent_draft",
        {"source": e.IntentSource.RECOVERY, "side": e.Side.SELL},
        _AGENT_EXIT | _WITHOUT_RUN | {"intent_id": "int:rec:2026-12-23:990001-S1"},
    ),
]


def _ended(state: e.IntentState, reason: str, **expected: Any) -> Case:
    """끝난 의도는 예약을 쥐지 않는다."""
    return (
        "an_intent",
        {"state": state},
        {"state_reason": reason, "reserved_cash_krw": 0} | expected,
    )


def _buy_policy(limit_price: int) -> models_trading.PricePolicy:
    return models_trading.PricePolicy(
        style=e.PriceStyle.MARKETABLE_LIMIT, limit_price=limit_price, ttl_s=20
    )


def _judged(rule_id: str, outcome: e.RuleOutcome, *texts: str) -> dict[str, Any]:
    """판정을 정한 규칙 한 줄과 그 사유 코드. `texts`는 관측값, 한도, 원인이다."""
    observed, limit, note = texts if len(texts) == 3 else (None, None, *texts)
    rule = models_trading.RuleResult(
        rule_id=rule_id, outcome=outcome, observed=observed, limit=limit, note_ko=note
    )
    return {"reason_code": rule_id, "rules": (rule,)}


_STALE = (e.RuleOutcome.REJECT, "65초", "5초", "quote_stale: 시세가 오래됐다.")
_GATE_ONLY = _empty("stop_loss_pct", "take_profit_pct", "cost_pct", "est_cost_krw")
_REFUSED = {"qty": 0, **_GATE_ONLY, **_empty("price_policy", "size_binding")}
_NEXT_RUN = "run:2026-12-24:cycle:0930"
_NEXT_DAY = {
    "trade_date": D_NEXT,
    "run_id": _NEXT_RUN,
    "intent_id": f"int:{_NEXT_RUN}:E:C01",
    "decision_item_id": f"dec:{_NEXT_RUN}:E:C01",
}
_INTENTS: list[Case] = [
    _ended(e.IntentState.RISK_REJECTED, "B12", qty=0, price_policy=None),
    _ended(e.IntentState.DENIED, "approval_denied", requires_approval=True),
    _ended(e.IntentState.EXPIRED, "valid_until_passed"),
    _ended(e.IntentState.CANCELED, "operator_cancel"),
    _ended(e.IntentState.SHADOWED, "paper_mode"),
    _ended(e.IntentState.DONE, "chain_finished", result=e.IntentResult.FILLED),
    ("an_intent", {"state": e.IntentState.AWAITING_APPROVAL}, {"requires_approval": True}),
    ("an_intent", {"state": e.IntentState.SUBMITTING}, {}),
    ("an_intent", {"qty": 3}, {"reserved_cash_krw": 210_735}),
    ("an_intent", {"requested_qty": 3}, {"qty": 3, "reserved_cash_krw": 210_735}),
    ("an_intent", {"price_policy": _buy_policy(60_000)}, {"reserved_cash_krw": 602_100}),
    # 수수료 1,746.85원은 올린다. 내리면 묶은 현금이 1원 모자란다.
    ("an_intent", {"price_policy": _buy_policy(71_300), "qty": 7}, {"reserved_cash_krw": 500_847}),
    (
        "an_intent",
        {"trade_date": D_NEXT},
        _NEXT_DAY
        | dict.fromkeys(("created_at", "updated_at"), kst(D_NEXT, "09:30"))
        | {"valid_until": kst(D_NEXT, "09:32")},
    ),
    (
        "an_intent",
        {"created_at": kst(D_NEXT, "10:00")},
        _NEXT_DAY | {"updated_at": kst(D_NEXT, "10:00"), "valid_until": kst(D_NEXT, "10:02")},
    ),
    ("a_verdict", {"qty": 3}, {"est_cost_krw": 210_735}),
    (
        "a_verdict",
        {"decision": e.RiskDecision.APPROVE_REDUCED},
        _judged("B50", e.RuleOutcome.REDUCE, "cash_reduced")
        | {"qty": 5, "size_binding": e.SizeConstraint.CASH, "est_cost_krw": 351_225},
    ),
    ("a_verdict", {"decision": e.RiskDecision.REJECT}, _judged("B12", *_STALE) | _REFUSED),
    (
        "a_verdict",
        {"stage": e.RiskStage.PRESUBMIT},
        {
            "rules": (models_trading.RuleResult(rule_id="P7", outcome=e.RuleOutcome.PASS),),
            "size_binding": None,
            **_GATE_ONLY,
        },
    ),
    (
        "a_verdict",
        {"stage": e.RiskStage.PRESUBMIT, "decision": e.RiskDecision.APPROVE_REDUCED},
        _judged("P7", e.RuleOutcome.REDUCE, "cash_reduced")
        | {"qty": 5, "size_binding": e.SizeConstraint.CASH, **_GATE_ONLY},
    ),
    (
        "a_verdict",
        {"stage": e.RiskStage.PRESUBMIT, "decision": e.RiskDecision.REJECT},
        _judged("P5", *_STALE) | _REFUSED,
    ),
]

_SENT = {"sent_at": _after(1), "updated_at": _after(1)}
_ACKED = _SENT | {
    "acked_at": _after(2),
    "updated_at": _after(2),
    "broker_order_no": "990001-B1",
    "attribution": e.OrderAttribution.CERTAIN,
}
_CLOSED = {"closed_at": _after(3), "updated_at": _after(3)}
_BOUGHT = {
    "filled_qty": 10,
    "filled_amount_krw": 700_000,
    "fee_krw": 2_450,
    "fee_tax_source": e.FeeTaxSource.ESTIMATED,
}
_SELL_ORDER = {
    "side": e.Side.SELL,
    "purpose": e.IntentPurpose.EXIT_DISCRETIONARY,
    "intent_id": EXIT,
    "client_key": f"{EXIT}:1",
}
_SOLD = _BOUGHT | {
    "broker_order_no": "990001-S1",
    "filled_amount_krw": 699_000,
    "fee_krw": 2_440,
    "tax_krw": 1_398,
}


def _order(state: e.OrderState, *follows: Mapping[str, Any], **expected: Any) -> Case:
    fields: dict[str, Any] = {}
    for part in follows:
        fields |= part
    return "an_order", {"state": state}, fields | expected


_ORDERS: list[Case] = [
    _order(e.OrderState.SUBMITTING, _SENT),
    _order(e.OrderState.SUBMITTED, _ACKED),
    _order(
        e.OrderState.PARTIALLY_FILLED,
        _ACKED,
        _BOUGHT,
        filled_qty=5,
        filled_amount_krw=350_000,
        fee_krw=1_220,
    ),
    _order(e.OrderState.CANCEL_PENDING, _ACKED),
    _order(e.OrderState.UNKNOWN, _SENT, state_reason="ambiguous"),
    _order(e.OrderState.FILLED, _ACKED, _CLOSED, _BOUGHT),
    _order(
        e.OrderState.CANCELED, _ACKED, _CLOSED, state_reason="cancel_confirmed", canceled_qty=10
    ),
    _order(
        e.OrderState.REJECTED,
        _SENT,
        _CLOSED,
        state_reason="broker_rejected",
        reject_code="TEST-REJECT",
    ),
    _order(e.OrderState.EXPIRED, _ACKED, _CLOSED, state_reason="eod_expired"),
    # 유량 제한은 선기록 2(SUBMITTING)를 지난 뒤에 기다린다. 전송 시각이 이미 있다.
    _order(e.OrderState.NOT_SENT, _SENT, _CLOSED, state_reason="limiter_timeout"),
    (
        # 늦은 채택은 이 시각으로 브로커의 주문을 맞춘다.
        "an_order",
        {"state": e.OrderState.NOT_SENT, "state_reason": e.OrderReason.ABSENT_PROVEN},
        _SENT | _CLOSED,
    ),
    *(
        ("an_order", {"state": e.OrderState.NOT_SENT, "state_reason": reason}, _CLOSED)
        for reason in ("kill_before_send", "shutdown_before_send", "recovery_not_sent")
    ),
    (
        "an_order",
        {"state": e.OrderState.CANCELED, "filled_qty": 4},
        _ACKED
        | _CLOSED
        | {
            "state_reason": "cancel_confirmed",
            "canceled_qty": 6,
            "filled_amount_krw": 280_000,
            "fee_krw": 980,
            "fee_tax_source": e.FeeTaxSource.ESTIMATED,
        },
    ),
    (
        "an_order",
        {"state": e.OrderState.FILLED, "qty": 2},
        _ACKED
        | _CLOSED
        | _BOUGHT
        | {"filled_qty": 2, "filled_amount_krw": 140_000, "fee_krw": 490},
    ),
    (
        "an_order",
        {"state": e.OrderState.FILLED, "filled_amount_krw": 690_000},
        _ACKED | _CLOSED | _BOUGHT | {"filled_amount_krw": 690_000, "fee_krw": 2_410},
    ),
    (
        "an_order",
        {"state": e.OrderState.FILLED, "limit_price": 60_000},
        _ACKED | _CLOSED | _BOUGHT | {"filled_amount_krw": 600_000, "fee_krw": 2_100},
    ),
    (
        "an_order",
        {"state": e.OrderState.FILLED, "side": e.Side.SELL},
        _ACKED | _CLOSED | _SELL_ORDER | _SOLD | {"limit_price": 69_900},
    ),
    (
        "an_order",
        {"state": e.OrderState.FILLED, "side": e.Side.SELL, "order_type": e.OrderType.MARKET},
        _ACKED | _CLOSED | _SELL_ORDER | _SOLD | {"limit_price": None},
    ),
    (
        "an_order",
        {"side": e.Side.SELL, "limit_price": None},
        _SELL_ORDER | {"order_type": e.OrderType.MARKET},
    ),
    (
        "an_order",
        {"purpose": e.IntentPurpose.EXIT_EOD},
        {
            "side": e.Side.SELL,
            "limit_price": 69_900,
            "intent_id": "int:eod:2026-12-23:990001:1",
            "client_key": "int:eod:2026-12-23:990001:1:1",
        },
    ),
    (
        "an_order",
        {"symbol": SYM_B, "seq": 2, "state": e.OrderState.SUBMITTED},
        _ACKED
        | {
            "intent_id": f"int:{RUN}:E:C02",
            "client_key": f"int:{RUN}:E:C02:2",
            "broker_order_no": "990002-B2",
            "reprice_count": 1,
        },
    ),
    ("an_order", {"intent_id": "int:x"}, {"client_key": "int:x:1"}),
    (
        "an_order",
        {"trade_date": D_NEXT},
        {
            "intent_id": f"int:{_NEXT_RUN}:E:C01",
            "client_key": f"int:{_NEXT_RUN}:E:C01:1",
            **dict.fromkeys(("created_at", "updated_at"), kst(D_NEXT, "09:30")),
        },
    ),
    (
        "an_order_request",
        {"side": e.Side.SELL},
        {"client_key": f"{EXIT}:1", "limit_price": 69_900},
    ),
    (
        "an_order_request",
        {"side": e.Side.SELL, "order_type": e.OrderType.MARKET},
        {"client_key": f"{EXIT}:1", "limit_price": None},
    ),
    (
        "an_order_request",
        {"side": e.Side.SELL, "limit_price": None},
        {"client_key": f"{EXIT}:1", "order_type": e.OrderType.MARKET},
    ),
    ("an_order_request", {"symbol": SYM_B}, {"client_key": f"int:{RUN}:E:C02:1"}),
    (
        "a_cancel_request",
        {"symbol": SYM_B},
        {"client_key": f"int:{RUN}:E:C02:1", "orig_broker_order_no": "990002-B1"},
    ),
    ("a_cancel_ack", {"orig_order_no": "7"}, {"broker_order_no": "7-C1"}),
]


def _action(state: e.OrderActionState, sent: int | None, closed: int | None, **more: Any) -> Case:
    """`sent`와 `closed`는 시도를 만든 뒤 몇 초인지다."""
    times = {
        field: _after(seconds)
        for field, seconds in (("sent_at", sent), ("closed_at", closed))
        if seconds is not None
    }
    return "an_order_action", {"state": state}, times | more


_EXECUTION: list[Case] = [
    _action(e.OrderActionState.SENDING, 1, None),
    _action(e.OrderActionState.ACKED, 1, None, broker_order_no="990001-B1-C1"),
    _action(e.OrderActionState.REJECTED, 1, 2, result_code="TEST-REJECT"),
    _action(e.OrderActionState.UNKNOWN, 1, None),
    _action(e.OrderActionState.NOT_SENT, 1, 2),
    _action(e.OrderActionState.CONFIRMED, 1, 2, broker_order_no="990001-B1-C1"),
    _action(e.OrderActionState.MOOT, 1, 2),
    (
        "an_order_action",
        {"state": e.OrderActionState.ACKED, "attempt": 2, "created_at": _after(60)},
        {"broker_order_no": "990001-B1-C2", "sent_at": _after(61)},
    ),
    (
        "a_fill",
        {"qty": 4},
        {"cum_qty_after": 4, "amount_krw": 280_000, "fee_krw": 980, "broker_exec_no": "E4"},
    ),
    ("a_fill", {"qty": 6, "cum_qty_after": 10}, {"amount_krw": 420_000, "fee_krw": 1_470}),
    (
        "a_fill",
        {"cum_qty_after": 4, "price": 60_000},
        {"qty": 4, "amount_krw": 240_000, "fee_krw": 840, "broker_exec_no": "E4"},
    ),
    ("a_fill", {"amount_krw": 690_000}, {"fee_krw": 2_410}),
    ("a_fill", {"executed_at": _after(5)}, {"recorded_at": _after(5)}),
    (
        "a_fill",
        {"kind": e.FillKind.ADJ, "executed_at": _after(5)},
        {
            "qty": 0,
            "amount_krw": 0,
            "fee_krw": 0,
            "source": e.FillSource.REST_TRUEUP,
            "fee_tax_source": e.FeeTaxSource.BROKER,
            "recorded_at": _after(5),
            **_empty("price", "broker_exec_no"),
        },
    ),
    ("a_broker_order", {"symbol": SYM_B}, {"broker_order_no": "990002-B1"}),
    ("a_broker_order", {"side": e.Side.SELL}, {"broker_order_no": "990001-S1", "price": 69_900}),
    ("a_broker_order", {"side": None, "price": None}, {}),
    ("a_broker_order", {"qty": 7}, {"remaining_qty": 7}),
    ("a_broker_order", {"remaining_qty": 4}, {"filled_qty": 6, "filled_amount_krw": 420_000}),
    (
        "a_broker_order",
        {"filled_qty": 10, "price": 60_000},
        {"remaining_qty": 0, "filled_amount_krw": 600_000},
    ),
    (
        "a_broker_fill",
        {"cum_filled_qty": 4},
        {"exec_no": "E4", "filled_amount_krw": 280_000, "fee_krw": 980},
    ),
    (
        "a_broker_fill",
        {"cum_filled_qty": 30},
        {"order_qty": 30, "exec_no": "E30", "filled_amount_krw": 2_100_000, "fee_krw": 7_350},
    ),
    (
        "a_broker_fill",
        {"side": e.Side.SELL, "symbol": SYM_B},
        {
            "broker_order_no": "990002-S1",
            "avg_price": Decimal(69_900),
            "filled_amount_krw": 699_000,
            "fee_krw": 2_440,
            "tax_krw": 1_398,
        },
    ),
    ("a_broker_fill", {"filled_amount_krw": 690_000}, {"fee_krw": 2_410}),
    ("a_broker_fill", {"avg_price": None}, _empty("filled_amount_krw", "fee_krw", "tax_krw")),
    ("an_order_event", {"remaining_qty": 4}, {"exec_no": "E6", "exec_qty_hint": 6}),
    ("an_order_event", {"order_qty": 7}, {"exec_no": "E7", "exec_qty_hint": 7}),
    ("an_order_event", {"order_qty": None}, _empty("exec_no", "exec_qty_hint")),
    ("an_order_event", {"remaining_qty": None}, _empty("exec_no", "exec_qty_hint")),
    (
        "an_order_event",
        {"side": e.Side.SELL, "symbol": SYM_B},
        {"broker_order_no": "990002-S1", "order_price": 69_900, "exec_price": 69_900},
    ),
    (
        "an_order_event",
        {"kind": e.OrderEventKind.ACK},
        {"remaining_qty": 10, **_empty("exec_no", "exec_price", "exec_qty_hint")},
    ),
    (
        "an_order_event",
        {"kind": e.OrderEventKind.CANCEL_OR_MODIFY},
        {
            "broker_order_no": "990001-B1-C1",
            "orig_order_no": "990001-B1",
            **_empty("exec_no", "exec_price", "exec_qty_hint"),
        },
    ),
    (
        "an_order_event",
        {"kind": e.OrderEventKind.REJECT},
        {"reject_reason": "시험 거절", **_empty("exec_no", "exec_price", "exec_qty_hint")},
    ),
    ("an_order_event", {"event_at": _after(2)}, {"received_at": _after(2)}),
    ("an_order_event", {"received_at": _after(2)}, {"event_at": _after(2)}),
]

_ACCOUNT: list[Case] = [
    (
        "a_cash_balance",
        {"deposit_krw": 1_000_000},
        dict.fromkeys(("orderable_krw", "orderable_cash_only_krw", "d2_estimated_krw"), 1_000_000),
    ),
    ("a_holding", {"qty": 3, "symbol": SYM_B}, {"sellable_qty": 3, "name": "시험화학"}),
    ("a_holding", {"symbol": "123456"}, {"name": "시험 123456"}),
    ("a_holdings_snapshot", {"holdings": ()}, {"total_eval_krw": 0, "total_purchase_krw": 0}),
    (
        "a_holdings_snapshot",
        {"holdings": (builders.a_holding(eval_price=None),)},
        {"total_eval_krw": 0},
    ),
    (
        "an_account_snapshot",
        {"deposit_krw": 5, "holdings": ()},
        {
            **dict.fromkeys(("orderable_krw", "orderable_cash_only_krw", "d2_estimated_krw"), 5),
            "equity_krw": 5,
        },
    ),
    ("an_account_snapshot", {"d2_estimated_krw": 9_000_000}, {"equity_krw": 9_700_000}),
    ("an_account_snapshot", {"d2_estimated_krw": None}, {}),  # 모르면 예수금으로 계산한다
    ("a_balance_event", {"qty": 3}, {"sellable_qty": 3}),
    ("a_position", {"symbol": SYM_B}, {"position_id": "pos:990002:2026-12-23:1"}),
    (
        "a_position",
        {"qty": 4},
        {
            "cost_basis_krw": 280_000,
            "buy_fee_pool_krw": 980,
            **dict.fromkeys(("broker_qty", "broker_sellable_qty"), 4),
        },
    ),
    ("a_position", {"broker_qty": 8}, {"broker_sellable_qty": 8}),
    (
        "a_position",
        {"cost_basis_krw": 705_000},
        {"avg_cost": Decimal(70_500), "buy_fee_pool_krw": 2_460},
    ),
    (
        "a_position",
        {"avg_cost": Decimal(70_500)},
        {"cost_basis_krw": 705_000, "buy_fee_pool_krw": 2_460},
    ),
    (
        # 닫힌 행에도 연 시각과 마지막 체결의 거래일은 남는다. 기본값과 같으므로 여기에 적지 않는다.
        "a_position",
        {"qty": 0, "realized_pnl_today_krw": -1_000},
        {
            **dict.fromkeys(("cost_basis_krw", "avg_cost", "buy_fee_pool_krw"), 0),
            **dict.fromkeys(("broker_qty", "broker_sellable_qty"), 0),
        },
    ),
    ("a_position", {"updated_at": kst(D_NEXT, "10:00")}, {"realized_trade_date": D_NEXT}),
    (
        "a_plan",
        {"symbol": SYM_B, "opened_at": _after(9)},
        {"position_id": "pos:990002:2026-12-23:1", "updated_at": _after(9)},
    ),
    ("a_symbol_block", {"cleared_at": _after(5)}, {"cleared_by": "dashboard:operator"}),
    (
        "a_reconcile_run",
        {"outcome": e.ReconcileOutcome.HEALED, "started_at": _after(60)},
        {"finished_at": _after(62), "calls": 4, "diffs": 1},
    ),
    (
        "a_reconcile_run",
        {"outcome": e.ReconcileOutcome.BLOCKING},
        {"finished_at": _after(2), "calls": 4, "diffs": 1},
    ),
    (
        "a_reconcile_run",
        {"finished_at": _after(9)},
        {"outcome": e.ReconcileOutcome.CLEAN, "calls": 4},
    ),
    (
        "a_reconcile_run",
        {"outcome": e.ReconcileOutcome.FAILED},
        {"finished_at": _after(2), "calls": 4, "error": "시험 조회 실패"},
    ),
    ("a_reconcile_diff", {"severity": e.DiffSeverity.INFO}, {"action": None, "confirmed": 1}),
    ("a_reconcile_diff", {"resolved_at": _after(5)}, {"resolved_by": "dashboard:operator"}),
    ("a_foreign_order", {"symbol": SYM_B}, {"broker_order_no": "990002-F1"}),
    ("a_foreign_order", {"qty": 7, "filled_qty": 4}, {"remaining_qty": 3}),
    (
        "a_foreign_order",
        {"trade_date": D_NEXT},
        dict.fromkeys(("first_seen_at", "last_seen_at"), kst(D_NEXT, "09:30")),
    ),
    (
        "a_foreign_order",
        {"trade_date": D_NEXT, "first_seen_at": kst(D_NEXT, "13:00")},
        {"last_seen_at": kst(D_NEXT, "13:00")},
    ),
    ("a_foreign_order", {"status": e.ForeignOrderStatus.CLOSED}, {"remaining_qty": 0}),
    (
        "a_foreign_order",
        {"status": e.ForeignOrderStatus.ADOPTED},
        {"remaining_qty": 0, "adopted_order_id": 1},
    ),
]

_DECIDED = {
    "snapshot_id": f"snap:{RUN}",
    "decision_id": f"dec:{RUN}",
    "model_name": "anthropic:test-model",
}
_SKIPPED = {"outcome": e.RunOutcome.SKIPPED, "finished_at": _after(5)}
_FELL_BACK = {
    "status": e.DecisionRecordStatus.HOLD_FALLBACK,
    "summary_ko": "모델 없이 보유를 유지한다.",
    **_empty("market_view", "data_quality"),
}
_HOLDING_ITEM = {
    "item_id": f"dec:{RUN}:H:H01",
    "kind": e.DecisionItemKind.HOLDING,
    "slot": "H01",
    "text_ko": "추세가 이어지고 있다.",
    "evidence": (e.EvidenceTag.TREND,),
    "raw": {"slot": "H01"},
    **_empty("conviction", "size_bucket", "entry_style", "stop_loss_pct", "take_profit_pct"),
    **_empty("expected_move_pct", "max_hold_days", "invalidation_ko"),
}
_AGENT: list[Case] = [
    ("an_agent_run", {"status": e.RunStatus.WAITING_APPROVAL}, _DECIDED),
    (
        "an_agent_run",
        {"status": e.RunStatus.DONE},
        _DECIDED | {"outcome": e.RunOutcome.ACTED, "finished_at": _after(5)},
    ),
    (
        "an_agent_run",
        {"status": e.RunStatus.FAILED},
        {
            "outcome": e.RunOutcome.ERROR,
            "errors": ("graph:RuntimeError",),
            "finished_at": _after(5),
        },
    ),
    (
        "an_agent_run",
        {"status": e.RunStatus.SKIPPED},
        _SKIPPED | {"skip_reason": e.SkipReason.NOTHING_TO_DECIDE},
    ),
    (
        "an_agent_run",
        {"skip_reason": e.SkipReason.ACCOUNT_STALE},
        _SKIPPED | {"status": e.RunStatus.SKIPPED},
    ),
    (
        "an_agent_run",
        {"status": e.RunStatus.ABANDONED},
        {"errors": ("process_restart",), "finished_at": _after(5)},
    ),
    (
        "an_agent_run",
        {"started_at": kst(D_NEXT, "13:10")},
        {"run_id": "run:2026-12-24:cycle:1310", "slot": "1310", "trade_date": D_NEXT},
    ),
    ("an_agent_run", {"slot": "1310"}, {"run_id": "run:2026-12-23:cycle:1310"}),
    (
        "an_agent_run",
        {"kind": e.RunKind.MANUAL},
        {"run_id": "run:2026-12-23:manual:c1", "slot": "c1"},
    ),
    (
        "an_agent_run",
        {"run_id": "run:x", "status": e.RunStatus.WAITING_APPROVAL},
        _DECIDED | {"snapshot_id": "snap:run:x", "decision_id": "dec:run:x"},
    ),
    (
        "a_decision_record",
        {"run_id": "run:x"},
        {"decision_id": "dec:run:x", "snapshot_id": "snap:run:x"},
    ),
    ("a_decision_record", {"created_at": _after(60)}, {"valid_until": _after(180)}),
    (
        "a_decision_record",
        {"status": e.DecisionRecordStatus.HOLD_FALLBACK},
        _FELL_BACK | {"fallback_reason": e.DecisionStatus.TIMEOUT},
    ),
    ("a_decision_record", {"fallback_reason": e.DecisionStatus.BREAKER_OPEN}, _FELL_BACK),
    (
        "a_decision_item",
        {"symbol": SYM_B},
        {
            "item_id": f"dec:{RUN}:E:C02",
            "slot": "C02",
            "name": "시험화학",
            "raw": {"slot": "C02"},
        },
    ),
    (
        "a_decision_item",
        {"decision_id": "dec:x", "slot": "C05"},
        {"item_id": "dec:x:E:C05", "raw": {"slot": "C05"}},
    ),
    (
        "a_decision_item",
        {"action": e.DecisionAction.TIGHTEN_STOP},
        _HOLDING_ITEM | {"new_stop_loss_pct": Decimal(2)},
    ),
    (
        "a_decision_item",
        {"kind": e.DecisionItemKind.HOLDING, "result": e.ItemResult.IMPLICIT},
        _HOLDING_ITEM | {"action": e.DecisionAction.HOLD, "raw": None, "evidence": ()},
    ),
    (
        "a_decision_item",
        {"kind": e.DecisionItemKind.HOLDING, "result": e.ItemResult.REJECTED},
        _HOLDING_ITEM | {"action": e.DecisionAction.HOLD, "reject_reason": "V6 not_tighter"},
    ),
    (
        "a_decision_item",
        {"result": e.ItemResult.REJECTED},
        {"reject_reason": "V7 over_cycle_limit"},
    ),
    (
        "a_model_call",
        {"status": e.DecisionStatus.TIMEOUT, "latency_ms": 500, "started_at": _after(1)},
        {
            "finished_at": _after(1.5),
            "error_code": "timeout",
            "error_text": "시험 오류",
            **dict.fromkeys(("output_tokens", "cost_usd_micros"), 0),
            **_empty("model_served", "stop_reason", "http_status", "response_text"),
        },
    ),
    ("a_model_call", {"model": "other"}, {"model_served": "other"}),
    *(
        # 제공자가 답한 적이 없으므로 호출 기록이 없다.
        (
            "a_decision_outcome",
            {"status": status},
            {"value": None, "calls": (), "error": "시험 오류"},
        )
        for status in ("DISABLED", "BREAKER_OPEN", "STALE_DISCARDED", "CANCELLED")
    ),
    (
        "a_cycle_decision",
        {"entries": []},
        {"no_entry_reason_ko": "조건에 맞는 후보가 없다.", "summary_ko": "보유를 유지한다."},
    ),
    (
        "a_holding_action",
        {"action": e.HoldingActionKind.TIGHTEN_STOP},
        {"new_stop_loss_pct": 2.0},
    ),
    ("an_approval", {"intent_id": "int:x"}, {"approval_id": "ap:int:x"}),
    (
        "an_approval",
        {"status": e.ApprovalStatus.APPROVED, "requested_at": _after(60)},
        {
            "expires_at": _after(180),
            "resolved_at": _after(90),
            "resolved_by": "dashboard:operator",
        },
    ),
    (
        "an_approval",
        {"status": e.ApprovalStatus.DENIED},
        {"resolved_at": _after(30), "resolved_by": "dashboard:operator"},
    ),
    (
        "an_approval",
        {"status": e.ApprovalStatus.EXPIRED, "expires_at": _after(10)},
        {"resolved_at": _after(10)},
    ),
    ("an_approval", {"status": e.ApprovalStatus.CANCELED}, {"resolved_at": _after(30)}),
]

_CLAIMED = {"claimed_at": _after(1), "claimed_by": "000000000001"}
_FINISHED = _CLAIMED | {"finished_at": _after(2)}
_JOB_ENDED = {"finished_at": _after(1), "duration_ms": 1_000}
_OPS: list[Case] = [
    ("a_command", {"source": e.CommandSource.TELEGRAM}, {"actor": "telegram:1001"}),
    (
        "a_command",
        {"created_at": _after(60)},
        {"expires_at": kst(D_NEXT, "09:31")},  # 하루 뒤
    ),
    ("a_command_record", {"status": e.CommandStatus.RUNNING}, _CLAIMED),
    (
        "a_command_record",
        {"status": e.CommandStatus.SUCCEEDED},
        _FINISHED | {"result": {"state": "PAUSED"}},
    ),
    (
        "a_command_record",
        {"status": e.CommandStatus.FAILED},
        _FINISHED | {"error_code": "handler_error", "error_message": "시험 오류"},
    ),
    (
        "a_command_record",
        {"status": e.CommandStatus.REJECTED},
        _FINISHED | {"error_code": "state_forbidden", "error_message": "시험 오류"},
    ),
    (
        "a_command_record",
        {"status": e.CommandStatus.EXPIRED},
        {"finished_at": kst(D_NEXT, "09:30")},
    ),
    (
        "a_command_record",
        {"status": e.CommandStatus.EXPIRED, "expires_at": _after(30)},
        {"finished_at": _after(30)},
    ),
    (
        "a_command_record",
        {"source": e.CommandSource.CLI, "created_at": _after(60)},
        {"actor": "cli:operator", "expires_at": kst(D_NEXT, "09:31")},
    ),
    ("an_event_record", {"ts": kst(D_NEXT, "09:00")}, {"trade_date": D_NEXT}),
    (
        "a_trading_state",
        {"state": e.TradingState.PAUSED},
        {"reasons": (e.StateReason.OPERATOR,)},
    ),
    (
        "a_trading_state",
        {"state": e.TradingState.HALTED},
        {"reasons": (e.StateReason.DAILY_LOSS,), "prev_state": e.TradingState.RUNNING},
    ),
    (
        "a_trading_state",
        {"reasons": (e.StateReason.MARKET_NOT_OPEN,)},
        {"state": e.TradingState.PAUSED, "prev_state": e.TradingState.RUNNING},
    ),
    (
        "a_trading_state",
        {"reasons": (e.StateReason.MARKET_NOT_OPEN, e.StateReason.OPERATOR)},
        {"state": e.TradingState.PAUSED},
    ),
    (
        "a_trading_state",
        {"state": e.TradingState.KILLED},
        {"reasons": (e.StateReason.OPERATOR_KILL,)},
    ),
    (
        "a_trading_state",
        {"reasons": (e.StateReason.BROKER_AUTH, e.StateReason.OPERATOR_KILL)},
        {"state": e.TradingState.KILLED},
    ),
    (
        "a_job_slot",
        {"due": kst(D_NEXT, "08:30"), "job_id": e.JobId.PRE_MARKET},
        {"trade_date": D_NEXT, "run_key": "job:pre_market:2026-12-24:0830"},
    ),
    (
        "a_job_run",
        {"scheduled_for": _after(60)},
        {"run_key": "job:intraday_cycle:2026-12-23:0931", "started_at": _after(60)},
    ),
    (
        "a_job_run",
        {"status": e.JobRunStatus.OK, "started_at": _after(60)},
        {"finished_at": _after(61), "duration_ms": 1_000},
    ),
    (
        "a_job_run",
        {"status": e.JobRunStatus.SKIPPED},
        _JOB_ENDED | {"skip_reason": "closed_day"},
    ),
    ("a_job_run", {"status": e.JobRunStatus.INTERRUPTED}, {"finished_at": _after(1)}),
    (
        "a_job_run",
        {"status": e.JobRunStatus.ERROR},
        _JOB_ENDED | {"error_type": "RuntimeError", "error_message": "시험 오류"},
    ),
    ("a_notification_draft", {"op": e.NotificationOp.EDIT}, {"edit_of_id": 1}),
    ("a_notification", {"edit_of_id": 7}, {"op": e.NotificationOp.EDIT}),
    # 청구만으로는 횟수가 늘지 않는다. 시도의 결과를 적을 때 1이 된다.
    ("a_notification", {"status": e.NotificationStatus.SENDING}, {}),
    (
        "a_notification",
        {"status": e.NotificationStatus.SENT, "created_at": _after(60)},
        {"attempts": 1, "sent_at": _after(61), "telegram_message_id": 501},
    ),
    (
        "a_notification",
        {"status": e.NotificationStatus.FAILED},
        {"attempts": 1, "last_error": "시험 오류", "drop_reason": "rejected"},
    ),
    ("a_notification", {"status": e.NotificationStatus.DROPPED}, {"drop_reason": "expired"}),
    ("a_heartbeat", {"process": e.ProcessKind.API}, {"component": "api"}),
    ("a_heartbeat", {"clock_kind": e.ClockKind.SCALED}, {"clock_speed": Decimal(60)}),
    ("an_auth_session", {"created_at": _after(60)}, {"expires_at": _after(43_260)}),
]

CASES = [*_MARKET, *_DRAFTS, *_INTENTS, *_ORDERS, *_EXECUTION, *_ACCOUNT, *_AGENT, *_OPS]


@pytest.mark.parametrize(
    ("name", "given", "expected"),
    CASES,
    ids=[f"{name}-{'-'.join(map(str, given))}-{i}" for i, (name, given, _) in enumerate(CASES)],
)
def test_other_fields_follow_what_is_given(
    name: str, given: Mapping[str, Any], expected: Mapping[str, Any]
) -> None:
    usual, wanted = _make(name), {**given, **expected}
    assert {
        field: value
        for field, value in _make(name, **given)
        if field in wanted or value != getattr(usual, field)
    } == wanted


def test_selling_intent_reserves_shares_instead_of_cash() -> None:
    intent = builders.an_intent(side=e.Side.SELL, qty=4)
    draft = builders.an_intent_draft(side=e.Side.SELL)
    assert {field: getattr(intent, field) for field, _ in draft if field != "requested_qty"} == {
        field: value for field, value in draft if field != "requested_qty"
    }
    assert (intent.reserved_cash_krw, intent.reserved_qty) == (0, 4)
    assert intent.price_policy.limit_price == 69_900
    assert builders.an_intent(side=e.Side.SELL, state=e.IntentState.DONE).reserved_qty == 0


def test_price_policies_match_the_default_settings(tmp_path: Path) -> None:
    """risk.md 3.5절의 표. 기본 설정이 바뀌면 빌더도 따라가야 한다."""
    settings = trader_settings(tmp_path)

    def policy(**given: Any) -> tuple[Any, ...]:
        made = builders.an_intent(**given).price_policy
        return made.ttl_s, made.reprice_after_s, made.max_reprices, made.final_market

    chases = settings.exec_exit_max_reprices
    normal, urgent = settings.exec_exit_reprice_after_s, settings.exec_exit_urgent_reprice_after_s
    shortest = settings.exec_reprice_min_interval_s
    assert policy() == (settings.exec_entry_marketable_ttl_s, None, 0, False)
    assert policy(price_style=e.PriceStyle.PASSIVE_LIMIT) == (
        settings.exec_entry_passive_ttl_s,
        None,
        0,
        False,
    )
    assert policy(side=e.Side.SELL) == (max(normal, shortest), normal, chases, False)
    # 에이전트의 재량 청산만 급하지 않다. 나머지는 마지막에 시장가로 끝낸다.
    must_go = (max(urgent, shortest), urgent, chases, settings.exec_exit_final_market)
    assert policy(purpose=e.IntentPurpose.EXIT_PROTECTIVE) == must_go
    assert policy(purpose=e.IntentPurpose.EXIT_MANUAL) == must_go
    assert policy(purpose=e.IntentPurpose.EXIT_EOD) == must_go


# --------------------------------------------------------------------------- 봉과 시각표


def test_minute_bars_rise_from_the_opening_minute() -> None:
    bars = builders.some_bars(3, start_price=1_000, symbol=SYM_B)
    assert [(bar.start_at, bar.open, bar.close) for bar in bars] == [
        (kst(D0, "09:00"), 1_000, 1_100),
        (kst(D0, "09:01"), 1_100, 1_200),
        (kst(D0, "09:02"), 1_200, 1_300),
    ]
    assert {bar.symbol for bar in bars} == {SYM_B}
    assert builders.some_bars(0) == ()


def test_daily_bars_are_weekdays() -> None:
    def days(**given: Any) -> list[int]:
        bars = builders.some_bars(4, interval=e.BarInterval.DAY_1, **given)
        return [trade_date_of(bar.start_at).day for bar in bars]

    assert days() == [17, 18, 21, 22]  # D0 전날에 끝난다
    assert days(start_at=kst(date(2026, 12, 4), "00:00")) == [4, 7, 8, 9]


@pytest.mark.parametrize(
    ("day", "given", "marks", "slots"),
    [
        (D0, {}, "09:00 09:10 15:00 15:08 15:18 15:20 15:30 15:35 15:50", ("09:10", "14:50", 35)),
        (
            D_LATE_OPEN,
            {"open": kst(D_LATE_OPEN, "10:00")},
            "10:00 10:10 15:00 15:08 15:18 15:20 15:30 15:35 15:50",
            ("10:10", "14:50", 29),
        ),
        (
            D0,
            {"close": kst(D0, "12:30")},
            "09:00 09:10 12:00 12:08 12:18 12:20 12:30 12:35 12:50",
            ("09:10", "11:50", 17),
        ),
        (
            D0,
            {"cont_end": kst(D0, "15:10")},
            "09:00 09:10 14:50 14:58 15:08 15:10 15:30 15:35 15:50",
            ("09:10", "14:40", 34),
        ),
    ],
    ids=["normal", "late-open", "early-close", "early-auction"],
)
def test_session_keeps_the_default_timetable(
    day: date, given: Mapping[str, Any], marks: str, slots: tuple[str, str, int]
) -> None:
    """marketdata.md 3.2절의 식을 기본 설정으로 푼 값이다."""
    session = builders.a_session(day, **given)

    def shown(*instants: datetime) -> list[str]:
        return [hhmm_text(kst_time_of(at)) for at in instants]

    assert session.trade_date == day
    assert (
        " ".join(
            shown(
                session.open,
                session.entry_window_start,
                session.entry_cutoff,
                session.pre_close_at,
                session.last_order_at,
                session.cont_end,
                session.close,
                session.close_job_at,
                session.eod_report_at,
            )
        )
        == marks
    )
    first, *_, last = session.cycle_slots
    assert (*shown(first, last), len(session.cycle_slots)) == slots
    assert builders.a_session(trade_date=day, **given) == session


# --------------------------------------------------------------------------- 묶음끼리의 일관성


def test_context_summarises_its_rows() -> None:
    context = builders.a_cycle_context()
    assert [(row.slot, row.symbol) for row in context.slot_map] == [("H01", SYM_B), ("C01", SYM_A)]
    assert (context.account.equity_krw, context.account.exposure_pct) == (10_000_000, 7)
    assert (context.market.minutes_since_open, context.market.minutes_to_cont_end) == (30, 350)
    closing_time = builders.a_cycle_context(as_of=kst(D0, "15:25")).market
    assert (closing_time.minutes_since_open, closing_time.minutes_to_cont_end) == (385, 0)

    blocked = builders.a_cycle_context(entries_allowed=False)
    assert blocked.candidates == ()
    assert blocked.entries_block_reason == "trading_state"
    assert [row.slot for row in blocked.slot_map] == ["H01"]
    assert blocked.account.entry_slots_left == 0

    flat = builders.a_cycle_context(holdings=(), candidates=())
    assert flat.slot_map == ()
    assert (flat.account.positions, flat.account.exposure_pct) == (0, 0)
    assert flat.account.equity_krw == flat.account.cash_orderable_krw


def test_context_counts_the_entry_slots_left(tmp_path: Path) -> None:
    """agent.md 8.1절의 식을 기본 설정으로 푼 값이다. 모델이 이 수만큼만 새로 살 수 있다."""
    settings = trader_settings(tmp_path)
    (row,) = builders.a_cycle_context().holdings
    for held in range(settings.risk_max_positions + 1):
        rows = tuple(
            row.model_copy(update={"slot": models_agent.holding_slot(n)}) for n in range(held)
        )
        account = builders.a_cycle_context(holdings=rows).account
        assert (account.entries_limit, account.positions_limit) == (
            settings.risk_max_entries_per_day,
            settings.risk_max_positions,
        )
        assert account.entry_slots_left == min(
            account.entries_limit - account.entries_today,
            account.positions_limit - held,
            settings.risk_max_entries_per_cycle,
        )


def test_request_and_decision_belong_to_the_context() -> None:
    context = builders.a_cycle_context(trade_date=D_NEXT)
    request = builders.a_cycle_request(context=context)
    assert request.run_id == "run:2026-12-24:cycle:0930"
    assert (request.snapshot_id, request.snapshot_token) == (
        context.snapshot_id,
        context.snapshot_token,
    )
    decision = builders.a_cycle_decision()
    assert decision.snapshot_id == context.snapshot_token
    answered = [item.slot for item in (*decision.holdings, *decision.entries)]
    assert answered == [row.slot for row in context.slot_map]


def test_outcome_logs_the_answer_it_returns() -> None:
    value = builders.a_cycle_decision(entries=[])
    (call,) = builders.a_decision_outcome(value=value).calls
    assert models_agent.CycleDecision.model_validate_json(call.response_text) == value

    (failed,) = builders.a_decision_outcome(status=e.DecisionStatus.TIMEOUT).calls
    assert (failed.status, failed.response_text) == (e.DecisionStatus.TIMEOUT, None)


def test_entry_terms_are_the_frozen_ones(tmp_path: Path) -> None:
    """testing.md 5.3절의 둘째 표. 다른 문서와 e2e가 이 값에 기댄다."""
    proposal, draft = builders.an_entry_proposal(), builders.an_intent_draft()
    terms = {
        "conviction": e.Conviction.MEDIUM,
        "size_bucket": e.SizeBucket.HALF,
        "stop_loss_pct": 3,
        "take_profit_pct": 6,
        "expected_move_pct": 5,
        "max_hold_days": 3,
    }
    for made in (proposal, draft):
        assert {field: getattr(made, field) for field in terms} == terms
    assert (proposal.slot, proposal.entry_style) == ("C01", e.EntryStyle.MARKETABLE_LIMIT)
    assert (draft.source, draft.ref_price) == (e.IntentSource.AGENT, 70_000)
    assert draft.price_style is e.PriceStyle.MARKETABLE_LIMIT
    validity = timedelta(seconds=trader_settings(tmp_path).agent_decision_ttl_s)
    assert draft.valid_until == kst(D0, "09:30") + validity


def test_risk_view_has_no_reason_to_block_an_entry(tmp_path: Path) -> None:
    """기본 설정의 한도에 하나라도 걸리면 거절을 보는 테스트가 엉뚱한 규칙 때문에 통과한다."""
    settings = trader_settings(tmp_path)
    view = builders.a_risk_view(as_of=_after(600))
    assert view.trading.permits(e.IntentPurpose.ENTRY)
    assert (view.phase, view.open_confirmed) == (e.SessionPhase.CONTINUOUS, True)
    assert view.session.entry_window_start <= view.as_of < view.session.entry_cutoff
    assert (view.stream_live, view.system_ok, view.run_entries_allowed) == (True, True, True)
    assert view.account_age_s <= settings.risk_max_account_age_s
    assert view.counters.day_start_equity_krw == view.counters.peak_equity_krw == view.equity_krw

    symbol = view.symbols[SYM_A]
    quote, book, instrument = symbol.quote, symbol.book, symbol.instrument
    assert (symbol.in_universe, instrument.tradable, instrument.as_of) == (True, True, D0)
    assert quote.at == book.at == symbol.status.last_tick_at == view.as_of
    assert quote.price == book.ask1 >= settings.risk_min_price_krw
    assert pct_change(quote.price, quote.prev_close) <= settings.risk_max_chase_pct
    room_pct = pct_change(instrument.upper_limit, quote.price)
    assert room_pct >= settings.risk_min_upper_limit_dist_pct
    assert spread_bps(book.bid1, book.ask1) <= settings.risk_max_spread_bps
    assert symbol.adv20_krw >= settings.risk_min_adv_krw

    draft, cost_pct = builders.an_intent_draft(), symbol.cost.round_trip_pct
    assert draft.ref_price == book.ask1  # 제안한 뒤로 가격이 움직이지 않았다
    assert draft.conviction is settings.risk_min_conviction
    assert draft.stop_loss_pct <= settings.risk_max_stop_pct
    assert draft.stop_loss_pct >= max(
        settings.risk_min_stop_pct, settings.risk_min_stop_atr_mult * symbol.atr_pct
    )
    assert draft.take_profit_pct >= settings.risk_min_rr * draft.stop_loss_pct
    assert draft.take_profit_pct >= settings.risk_tp_cost_mult * cost_pct
    assert draft.expected_move_pct >= settings.risk_edge_cost_mult * cost_pct
    assert draft.max_hold_days <= settings.risk_max_hold_days


@pytest.mark.parametrize(
    ("given", "headroom"),
    [
        ({}, 10_000_000),
        ({"equity_krw": 5_000_000, "exposure_krw": 2_000_000}, 3_000_000),
        ({"exposure_krw": 2_000_000, "reserved_cash_krw": 702_450}, 7_297_550),
        ({"reserved_cash_krw": 10_400_000}, -400_000),  # 예약이 주문 가능 금액을 넘었다
        ({"cash_headroom_krw": -400_000}, -400_000),
        ({"cash_headroom_krw": 1_000_000, "exposure_krw": 2_000_000}, 1_000_000),
        ({"available_cash_krw": 0}, 0),
        ({"available_cash_krw": 1_000_000, "reserved_cash_krw": 702_450}, 1_000_000),
    ],
)
def test_risk_view_cash_is_one_value_cut_at_zero(given: Mapping[str, Any], headroom: int) -> None:
    """전송 직전 검사는 자르기 전의 값에 자기 의도의 예약을 되돌려 더한다(`PortfolioPort`)."""
    view = builders.a_risk_view(**given)
    assert (view.cash_headroom_krw, view.available_cash_krw) == (headroom, max(headroom, 0))


def test_risk_view_follows_the_equity_and_the_day() -> None:
    richer = builders.a_risk_view(equity_krw=20_000_000)
    assert richer.counters.day_start_equity_krw == richer.counters.peak_equity_krw == 20_000_000
    later = builders.a_risk_view(trade_date=D_NEXT)
    assert (later.as_of, later.run_id) == (kst(D_NEXT, "09:30"), "run:2026-12-24:cycle:0930")
    assert later.session == builders.a_session(D_NEXT)


def test_broker_records_name_the_same_order() -> None:
    sent = builders.an_order(state=e.OrderState.SUBMITTED)
    number = sent.broker_order_no
    assert builders.an_order_request().client_key == sent.client_key
    assert builders.a_cancel_request().client_key == sent.client_key
    assert {
        builders.an_order_ack().broker_order_no,
        builders.a_cancel_request().orig_broker_order_no,
        builders.a_cancel_ack().orig_order_no,
        builders.a_broker_order().broker_order_no,
        builders.a_broker_fill().broker_order_no,
        builders.an_order_event().broker_order_no,
    } == {number}
    assert builders.a_foreign_order().broker_order_no != number


def test_any_command_can_become_a_row() -> None:
    command = dict(builders.a_command(OrderCancel(order_id=3), source=e.CommandSource.CLI))
    record = builders.a_command_record(**command)
    assert (record.type, record.payload) == ("order.cancel", {"order_id": 3})
    assert command.items() <= dict(record).items()


def test_the_logged_in_operator_is_the_one_who_acts() -> None:
    session = builders.an_auth_session()
    assert f"dashboard:{session.username}" == _make("a_command").actor
    assert len(session.sid) == 64  # sha256의 16진수. 쿠키에 든 원문은 43자다


def test_adjustment_settles_the_default_diff() -> None:
    diff, fixed = builders.a_reconcile_diff(), builders.a_ledger_adjustment()
    assert (fixed.before_json, fixed.after_json) == (diff.ledger_json, diff.broker_json)
    assert fixed.delta_qty == fixed.after_json["qty"] - fixed.before_json["qty"]
    assert fixed.delta_krw == fixed.delta_qty * builders.a_position().avg_cost
    assert fixed.reconcile_id == diff.reconcile_id
    assert fixed.reason == "position_mismatch"  # 대사가 적는 코드(execution.md 7.3절)


# --------------------------------------------------------------------------- 원장 스키마


def _insert(conn: sqlite3.Connection, table: str, model: BaseModel, extra: dict[str, Any]) -> None:
    """모델을 표의 한 행으로 넣는다. 저장하지 않은 행(id 0)의 id는 원장이 매긴다."""
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    nested = [
        field
        for field in type(model).model_fields
        if field.endswith("_json") or f"{field}_json" in columns
    ]
    row = encode_row(model, json_fields=nested, extra=extra)
    if row.get("id") == 0:
        del row["id"]
    values = ", ".join(f":{column}" for column in row)
    conn.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({values})", row)


def test_the_default_scene_goes_into_the_ledger(ledger_path: Path) -> None:
    """사이클 → 판단 → 의도 → 주문 → 체결 → 포지션을 외래 키를 켜고 넣는다."""
    now = {"updated_at": utc_text(NOW)}
    scene: list[tuple[str, BaseModel, dict[str, Any]]] = [
        ("instruments", builders.an_instrument(), now),
        ("agent_runs", builders.an_agent_run(status=e.RunStatus.DONE), {}),
        ("decisions", builders.a_decision_record(), {}),
        ("decision_items", builders.a_decision_item(intent_id=ENTRY), {}),
        ("order_intents", builders.an_intent(state=e.IntentState.DONE), {}),
        ("risk_verdicts", builders.a_verdict(), {"seq": 1}),
        ("approvals", builders.an_approval(status=e.ApprovalStatus.APPROVED), {}),
        ("orders", builders.an_order(state=e.OrderState.FILLED), {}),
        ("order_actions", builders.an_order_action(), {}),
        ("fills", builders.a_fill(), {}),
        ("positions", builders.a_position(), {}),
        ("position_plans", builders.a_plan(), {}),
        ("symbol_blocks", builders.a_symbol_block(), {}),
        ("reconcile_runs", builders.a_reconcile_run(), {}),
        ("reconcile_diffs", builders.a_reconcile_diff(), {}),
        ("ledger_adjustments", builders.a_ledger_adjustment(), {}),
        ("foreign_orders", builders.a_foreign_order(), {}),
        ("quotes_latest", builders.a_quote(), {"rev": 0}),
        ("auth_sessions", builders.an_auth_session(), {}),
        *(("bars", bar, {}) for bar in builders.some_bars(3)),
    ]
    with closing(sqlite3.connect(ledger_path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for table, model, extra in scene:
            _insert(conn, table, model, extra)
        conn.commit()

    assert ledger_rows(
        ledger_path,
        """
        SELECT i.run_id, o.filled_qty, f.qty, p.qty AS held, o.filled_amount_krw, f.amount_krw,
               p.cost_basis_krw, o.fee_krw, f.fee_krw AS fill_fee, p.buy_fee_pool_krw,
               v.est_cost_krw, a.est_cost_krw AS approved_krw, l.stop_price
          FROM fills AS f
          JOIN orders AS o ON o.id = f.order_id
          JOIN order_intents AS i ON i.intent_id = o.intent_id
          JOIN decision_items AS d ON d.item_id = i.decision_item_id AND d.intent_id = i.intent_id
          JOIN risk_verdicts AS v ON v.intent_id = i.intent_id
          JOIN approvals AS a ON a.intent_id = i.intent_id
          JOIN positions AS p ON p.symbol = o.symbol
          JOIN position_plans AS l ON l.position_id = p.position_id
        """,
    ) == [
        {
            "run_id": RUN,
            "filled_qty": 10,
            "qty": 10,
            "held": 10,
            "filled_amount_krw": 700_000,
            "amount_krw": 700_000,
            "cost_basis_krw": 700_000,
            "fee_krw": 2_450,
            "fill_fee": 2_450,
            "buy_fee_pool_krw": 2_450,
            "est_cost_krw": 702_450,
            "approved_krw": 702_450,
            "stop_price": 67_900,
        }
    ]


@pytest.mark.parametrize(
    ("table", "name", "field", "values", "extra"),
    [
        ("agent_runs", "an_agent_run", "status", e.RunStatus, {}),
        ("agent_runs", "an_agent_run", "skip_reason", e.SkipReason, {}),
        ("decisions", "a_decision_record", "status", e.DecisionRecordStatus, {}),
        ("decision_items", "a_decision_item", "action", e.DecisionAction, {}),
        ("decision_items", "a_decision_item", "result", e.ItemResult, {}),
        ("llm_calls", "a_model_call", "status", e.DecisionStatus, {}),
        ("order_intents", "an_intent", "state", e.IntentState, {}),
        ("order_intents", "an_intent", "purpose", e.IntentPurpose, {}),
        ("order_intents", "an_intent", "source", e.IntentSource, {}),
        ("risk_verdicts", "a_verdict", "decision", e.RiskDecision, {"seq": 1}),
        ("risk_verdicts", "a_verdict", "stage", e.RiskStage, {"seq": 1}),
        ("approvals", "an_approval", "status", e.ApprovalStatus, {}),
        ("orders", "an_order", "state", e.OrderState, {}),
        ("orders", "an_order", "purpose", e.IntentPurpose, {}),
        ("order_actions", "an_order_action", "state", e.OrderActionState, {}),
        ("fills", "a_fill", "kind", e.FillKind, {}),
        ("positions", "a_position", "qty", (0, 1), {}),
        ("position_plans", "a_plan", "state", e.PlanState, {}),
        ("reconcile_runs", "a_reconcile_run", "outcome", (None, *e.ReconcileOutcome), {}),
        ("reconcile_diffs", "a_reconcile_diff", "severity", e.DiffSeverity, {}),
        ("foreign_orders", "a_foreign_order", "status", e.ForeignOrderStatus, {}),
        ("commands", "a_command_record", "status", e.CommandStatus, {}),
        ("scheduler_runs", "a_job_run", "status", e.JobRunStatus, {}),
        ("notifications", "a_notification", "status", e.NotificationStatus, {}),
        ("notifications", "a_notification", "op", e.NotificationOp, {}),
        ("heartbeats", "a_heartbeat", "process", e.ProcessKind, {}),
        ("trading_state", "a_trading_state", "state", e.TradingState, {"id": 1}),
    ],
)
def test_every_state_passes_the_ledger_checks(
    ledger_path: Path,
    table: str,
    name: str,
    field: str,
    values: Iterable[Any],
    extra: dict[str, Any],
) -> None:
    """core가 받아들이는 상태라도 원장의 CHECK가 거부하면 저장소 테스트에 쓸 수 없다."""
    with closing(sqlite3.connect(ledger_path)) as conn:
        for value in values:
            _insert(conn, table, _make(name, **{field: value}), extra)
            conn.rollback()  # 유일 키가 겹치지 않게 한 행씩만 본다

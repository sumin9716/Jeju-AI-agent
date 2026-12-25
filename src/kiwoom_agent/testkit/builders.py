"""core 모델을 만드는 빌더(testing.md 5.3절). 함수 하나가 모델 하나를 만든다.

- 인자는 모델 필드 이름 그대로인 키워드다. 없는 이름은 `TypeError`다.
- 기본값은 서로 맞물린 한 장면이다: `D0` 09:30의 사이클이 `SYM_A`의 매수를 제안해 10주를 70,000원에
  샀다. 그래서 실행 → 의도 → 주문 → 체결을 기본값 그대로 원장에 넣어도 외래 키와 합계가 맞는다.
- 상태·방향·종목·거래일처럼 다른 필드를 정하는 값을 주면 나머지 기본값이 따라간다. 직접 준 값이
  언제나 이긴다.
- 늘 모델의 생성자를 거친다. 모순된 조합은 core의 검증이 거부한다.
"""

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import count, islice
from typing import Any, Final

from pydantic import BaseModel

from kiwoom_agent.core import ids
from kiwoom_agent.core.about import DECISION_SCHEMA_VERSION, FEATURE_VERSION, PROMPT_VERSION
from kiwoom_agent.core.commands import CommandPayload, TradingPause, new_command
from kiwoom_agent.core.enums import (
    AdjustmentKind,
    ApprovalStatus,
    BarInterval,
    BlockScope,
    CancelReason,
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
    DiffAction,
    DiffCode,
    DiffSeverity,
    EntryStyle,
    EvidenceTag,
    FeeTaxSource,
    FillKind,
    FillSource,
    ForeignOrderStatus,
    HoldingActionKind,
    InstrumentClass,
    IntentPurpose,
    IntentReason,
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
    OrderActionState,
    OrderAttribution,
    OrderEventKind,
    OrderReason,
    OrderState,
    OrderType,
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
    RiskDecision,
    RiskStage,
    Rounding,
    RuleOutcome,
    RunKind,
    RunOutcome,
    RunStatus,
    SessionPhase,
    Side,
    SizeBucket,
    SizeConstraint,
    SkipReason,
    StateReason,
    StopKind,
    StopTrigger,
    SymbolBlockReason,
    TradingState,
    Trend,
)
from kiwoom_agent.core.events import EventPayload, EventRecord, NewEvent, to_record
from kiwoom_agent.core.models_account import (
    AccountSnapshot,
    BalanceEvent,
    CashBalance,
    ForeignOrder,
    Holding,
    HoldingsSnapshot,
    LedgerAdjustment,
    Position,
    PositionPlan,
    ReconcileDiff,
    ReconcileRun,
    SymbolBlock,
)
from kiwoom_agent.core.models_agent import (
    AccountBlock,
    AgentRun,
    ApprovalRequest,
    CandidateRow,
    CostBlock,
    CycleContext,
    CycleDecision,
    CycleRequest,
    DecisionItem,
    DecisionOutcome,
    DecisionRecord,
    EntryProposal,
    FeatureRow,
    HoldingAction,
    HoldingRow,
    MarketBlock,
    ModelCall,
    SlotMapRow,
    candidate_slot,
    holding_slot,
)
from kiwoom_agent.core.models_market import (
    Bar,
    BookTop,
    CostEstimate,
    FeeRate,
    Instrument,
    MarketDay,
    Quote,
    SessionInstants,
    SymbolStatus,
    TaxRate,
)
from kiwoom_agent.core.models_ops import (
    AuthSession,
    CommandRecord,
    Heartbeat,
    JobRun,
    JobSlot,
    NewCommand,
    Notification,
    NotificationDraft,
    TradingStateRecord,
)
from kiwoom_agent.core.models_trading import (
    BrokerFill,
    BrokerOrder,
    CancelAck,
    CancelRequest,
    Fill,
    IntentDraft,
    Order,
    OrderAck,
    OrderAction,
    OrderEvent,
    OrderIntent,
    OrderRequest,
    PricePolicy,
    RiskCounters,
    RiskVerdict,
    RiskView,
    RuleResult,
    SymbolView,
)
from kiwoom_agent.core.money import (
    avg_price,
    bps_to_pct,
    charge_krw,
    pct_change,
    pct_of,
    quantize_pct,
    rate_to_pct,
    spread_bps,
)
from kiwoom_agent.core.timeutil import slot_text, trade_date_of
from kiwoom_agent.core.transitions import (
    OPEN_INTENT_STATES,
    REASON_RULES,
    TERMINAL_ACTION_STATES,
    TERMINAL_ORDER_STATES,
    TERMINAL_RUN_STATUSES,
)
from kiwoom_agent.testkit.dates import D0, D_HOLIDAY, D_LATE_OPEN, DAY_START, kst
from kiwoom_agent.testkit.ids import SYM_A, SYM_B, SYM_C, SYM_ETF

type _Given = Mapping[str, Any]  # 호출자가 준 필드

_NOW: Final = kst(D0, "09:30")
_YESTERDAY: Final = kst(D0, "00:00") - timedelta(days=1)  # 화요일. 마지막으로 끝난 일봉의 시작
_SECOND: Final = timedelta(seconds=1)
_MINUTE: Final = timedelta(minutes=1)
_TTL: Final = timedelta(seconds=120)  # 판단과 승인 요청의 유효 시간

_NAMES: Final = {SYM_A: "시험전자", SYM_B: "시험화학", SYM_C: "시험제약", SYM_ETF: "시험 ETF"}
_LAST: Final = 70_000  # 현재가이자 최우선 매도 호가. 매수가 체결되는 값
_BID: Final = 69_900
_PREV_CLOSE: Final = 69_000
_QTY: Final = 10
_CASH_KRW: Final = 9_300_000  # 10주를 산 뒤의 예수금. 보유 평가액을 더하면 1천만 원이다
_ADV_KRW: Final = 50_000_000_000

# 시드의 `sim` 요율과 같다.
_FEE_RATE: Final = Decimal("0.0035")
_FEE_UNIT: Final = 10
_TAX_RATE: Final = Decimal("0.0020")
_SLIPPAGE_BPS: Final = 5
# 스프레드를 뺀 왕복 비용(%).
_BASE_COST_PCT: Final = rate_to_pct(2 * _FEE_RATE + _TAX_RATE) + 2 * bps_to_pct(_SLIPPAGE_BPS)

_STOP_PCT: Final = Decimal("3")
_TARGET_PCT: Final = Decimal("6")
_MOVE_PCT: Final = Decimal("5")
_STOP_PRICE: Final = 67_900
_TARGET_PRICE: Final = 74_200
_HOLD_DAYS: Final = 3
_MAX_POSITIONS: Final = 5  # 기본 설정의 최대 보유 종목 수
_TIME_STOP: Final = date(2026, 12, 29)  # D0에서 세 거래일 뒤

_THESIS: Final = "거래량을 동반해 전고점을 넘었다."
_INVALIDATION: Final = "전고점 아래로 되돌아온다."
_EVIDENCE: Final = (EvidenceTag.BREAKOUT, EvidenceTag.VOLUME)

_SNAPSHOT_TOKEN: Final = ids.snapshot_token(_NOW, "0001")
_PROVIDER: Final = "anthropic"
_MODEL: Final = "test-model"
_MODEL_NAME: Final = f"{_PROVIDER}:{_MODEL}"

_USERNAME: Final = "operator"
_OPERATOR: Final = f"dashboard:{_USERNAME}"
_INSTANCE: Final = "000000000001"


def _build[M: BaseModel](model: type[M], given: _Given, /, **defaults: Any) -> M:
    """기본값 위에 준 값을 덮어 생성자를 부른다."""
    unknown = given.keys() - model.model_fields.keys()
    if unknown:
        # `WireModel`은 모르는 키를 조용히 버린다. 오타가 기본값으로 통과하지 않게 여기서 막는다.
        raise TypeError(f"{model.__name__}에 없는 필드다: {', '.join(sorted(unknown))}")
    return model(**{**defaults, **given})


def _when(given: _Given, field: str) -> tuple[date, datetime]:
    """거래일과 기준 시각. 하나만 주면 다른 하나가 같은 날로 따라온다."""
    if "trade_date" in given:
        day = given["trade_date"]
        return day, given.get(field, kst(day, "09:30"))
    at = given.get(field, _NOW)
    return trade_date_of(at), at


def _fee(amount_krw: int) -> int:
    return charge_krw(amount_krw, _FEE_RATE, round_unit=_FEE_UNIT)


def _tax(amount_krw: int) -> int:
    return charge_krw(amount_krw, _TAX_RATE)


def _buy_cost(price: int, qty: int) -> int:
    """매수에 묶이는 현금. 모자라지 않게 수수료를 올림한다."""
    return price * qty + charge_krw(price * qty, _FEE_RATE, rounding=Rounding.CEIL)


# --------------------------------------------------------------------------- 서로 맞물리는 id


def _run(day: date) -> str:
    return ids.run_id(day, RunKind.CYCLE, slot_text(_NOW))


def _slot(kind: DecisionItemKind, symbol: str) -> str:
    """종목마다 다른 슬롯. 기본 종목이 아니면 코드를 그대로 써서 id가 겹치지 않는다."""
    if symbol not in _NAMES:
        return symbol
    index = list(_NAMES).index(symbol)
    return candidate_slot(index) if kind is DecisionItemKind.ENTRY else holding_slot(index)


def _position_id(symbol: str) -> str:
    return ids.position_id(symbol, D0, 1)


def _broker_no(symbol: str, side: Side | None, seq: int = 1) -> str:
    """브로커 주문번호. 숫자가 아니어서 번호를 정수로 바꾸는 코드가 바로 드러난다."""
    return f"{symbol}-{(side or Side.BUY)[0]}{seq}"


_SOURCE_OF: Final = {
    IntentPurpose.ENTRY: IntentSource.AGENT,
    IntentPurpose.EXIT_DISCRETIONARY: IntentSource.AGENT,
    IntentPurpose.EXIT_PROTECTIVE: IntentSource.STOP,
    IntentPurpose.EXIT_MANUAL: IntentSource.MANUAL,
    IntentPurpose.EXIT_EOD: IntentSource.EOD,
}
_PURPOSE_OF: Final = {
    IntentSource.STOP: IntentPurpose.EXIT_PROTECTIVE,
    IntentSource.MANUAL: IntentPurpose.EXIT_MANUAL,
    IntentSource.EOD: IntentPurpose.EXIT_EOD,
}


def _purpose(given: _Given) -> IntentPurpose:
    """주문 목적. 주지 않았으면 출처, 그다음 방향에서 고른다(아무것도 없으면 진입)."""
    if "purpose" in given:
        return IntentPurpose(given["purpose"])
    sells = given.get("side") == Side.SELL
    fallback = IntentPurpose.EXIT_DISCRETIONARY if sells else IntentPurpose.ENTRY
    return _PURPOSE_OF.get(given.get("source", IntentSource.AGENT), fallback)


def _side(purpose: IntentPurpose) -> Side:
    return Side.BUY if purpose is IntentPurpose.ENTRY else Side.SELL


def _item_kind(purpose: IntentPurpose) -> DecisionItemKind:
    entry = purpose is IntentPurpose.ENTRY
    return DecisionItemKind.ENTRY if entry else DecisionItemKind.HOLDING


def _intent_id(
    purpose: IntentPurpose,
    symbol: str,
    day: date,
    *,
    source: IntentSource | None = None,
    run: str | None = None,
    position: str | None = None,
) -> str:
    source = source or _SOURCE_OF[purpose]
    if source is IntentSource.STOP:
        return ids.stop_intent_id(position or _position_id(symbol), StopTrigger.STOP_LOSS, 1)
    if source is IntentSource.MANUAL:
        return ids.flatten_intent_id(1, symbol)
    if source is IntentSource.EOD:
        return ids.eod_intent_id(day, symbol, 1)
    if source is IntentSource.RECOVERY:
        return ids.recovery_intent_id(day, _broker_no(symbol, _side(purpose)))
    kind = _item_kind(purpose)
    return ids.agent_intent_id(run or _run(day), kind, _slot(kind, symbol))


_ENTRY_INTENT: Final = _intent_id(IntentPurpose.ENTRY, SYM_A, D0)

# --------------------------------------------------------------------------- 시장


def an_instrument(**overrides: Any) -> Instrument:
    """매매할 수 있는 종목. 상·하한가는 전일 종가의 ±30% 안쪽에 있는 100원 단위 값이다."""
    symbol = overrides.get("symbol", SYM_A)
    prev_close = overrides.get("prev_close", _PREV_CLOSE)
    return _build(
        Instrument,
        overrides,
        symbol=symbol,
        name=_NAMES.get(symbol, f"시험 {symbol}"),
        market=Market.KOSPI,
        instrument_class=InstrumentClass.ETF if symbol == SYM_ETF else InstrumentClass.STOCK,
        tradable=True,
        prev_close=prev_close,
        upper_limit=None if prev_close is None else prev_close * 13 // 1_000 * 100,
        lower_limit=None if prev_close is None else -(-prev_close * 7 // 1_000) * 100,
        as_of=D0,
    )


def a_quote(**overrides: Any) -> Quote:
    """현재가. 등락률과 거래대금은 가격·전일 종가·거래량에서 계산한다."""
    price = overrides.get("price", _LAST)
    prev_close = overrides.get("prev_close", _PREV_CLOSE)
    volume = overrides.get("volume", 120_000)
    at = overrides.get("at", overrides.get("received_at", _NOW))
    return _build(
        Quote,
        overrides,
        symbol=SYM_A,
        price=price,
        prev_close=prev_close,
        change_pct=None if prev_close is None else pct_change(price, prev_close),
        volume=volume,
        turnover_krw=None if volume is None else price * volume,
        at=at,
        received_at=at,
        source=QuoteSource.WS,
    )


def a_book(**overrides: Any) -> BookTop:
    """최우선 호가. 한쪽만 주면 다른 쪽은 100원 옆이다."""
    ask = overrides.get("ask1", overrides.get("bid1", _BID) + 100)
    at = overrides.get("at", overrides.get("received_at", _NOW))
    return _build(
        BookTop,
        overrides,
        symbol=SYM_A,
        bid1=ask - 100,
        ask1=ask,
        bid1_qty=300,
        ask1_qty=250,
        at=at,
        received_at=at,
    )


def a_bar(**overrides: Any) -> Bar:
    """끝난 봉 하나(기본은 09:29 분봉). 고가·저가는 시가와 종가를 감싼다."""
    daily = overrides.get("interval") == BarInterval.DAY_1
    open_ = overrides.get("open", overrides.get("close", _BID))
    close = overrides.get("close", overrides.get("open", _LAST))
    volume = overrides.get("volume", 1_000)
    return _build(
        Bar,
        overrides,
        symbol=SYM_A,
        interval=BarInterval.MIN_1,
        start_at=_YESTERDAY if daily else kst(D0, "09:29"),
        open=open_,
        high=max(open_, close),
        low=min(open_, close),
        close=close,
        volume=volume,
        turnover_krw=close * volume,
        complete=True,
    )


def some_bars(n: int, *, start_price: int = _LAST, **overrides: Any) -> tuple[Bar, ...]:
    """봉마다 100원씩 오르는 끝난 봉 `n`개. `overrides`는 모든 봉에 똑같이 들어간다.

    분봉은 `D0` 09:00부터 1분 간격이고, 일봉은 `D0` 전날에 끝나는 평일들이다(공휴일은 보지 않는다).
    `start_at`을 주면 첫 봉의 시작 시각이 된다.
    """
    first = overrides.pop("start_at", None)
    if overrides.get("interval") != BarInterval.DAY_1:
        starts = [(first or kst(D0, "09:00")) + timedelta(minutes=i) for i in range(n)]
    elif first is None:
        starts = _weekdays(_YESTERDAY, -1, n)[::-1]
    else:
        starts = _weekdays(first, 1, n)
    bars = []
    for i, start in enumerate(starts):
        price = start_price + 100 * i
        bars.append(a_bar(**{"start_at": start, "open": price, "close": price + 100} | overrides))
    return tuple(bars)


def _weekdays(first: datetime, step: int, n: int) -> list[datetime]:
    """`first`부터 하루씩(`step`은 1이나 -1) 옮겨 가며 만난 평일 `n`개."""
    days = (first + timedelta(days=step * i) for i in count())
    return list(islice((at for at in days if trade_date_of(at).weekday() < 5), n))


_OPEN_HOURS: Final = {
    DayKind.NORMAL: ("09:00", "15:30"),
    DayKind.LATE_OPEN: ("10:00", "15:30"),
    DayKind.EARLY_CLOSE: ("09:00", "12:30"),
    DayKind.SPECIAL: ("10:00", "16:30"),
}
_KIND_OF_DAY: Final = {D_HOLIDAY: DayKind.HOLIDAY, D_LATE_OPEN: DayKind.LATE_OPEN}


def a_market_day(**overrides: Any) -> MarketDay:
    """캘린더의 하루. 주말과 `dates.py`의 특별한 날은 그 뜻대로 종류가 정해진다."""
    day = overrides.get("date", D0)
    usual = DayKind.WEEKEND if day.weekday() >= 5 else _KIND_OF_DAY.get(day, DayKind.NORMAL)
    is_open = overrides.get("is_open")
    if is_open is not None and is_open != (usual in _OPEN_HOURS):
        usual = DayKind.NORMAL if is_open else DayKind.MANUAL_CLOSED
    kind = DayKind(overrides.get("kind", usual))
    opens, closes = _OPEN_HOURS.get(kind, (None, None))
    return _build(
        MarketDay,
        overrides,
        date=day,
        is_open=kind in _OPEN_HOURS,
        kind=kind,
        open_time=opens,
        close_time=closes,
    )


def a_session(day: date = D0, **overrides: Any) -> SessionInstants:
    """정상일의 시각표(기본 설정). `open`이나 `close`를 주면 나머지가 같은 간격으로 따라온다."""
    day = overrides.get("trade_date", day)
    opens = overrides.get("open", kst(day, "09:00"))
    closes = overrides.get("close", kst(day, "15:30"))
    cont_end = overrides.get("cont_end", closes - timedelta(minutes=10))
    first_slot = opens + timedelta(minutes=10)
    n_slots = (cont_end - timedelta(minutes=30) - first_slot) // timedelta(minutes=10) + 1
    return _build(
        SessionInstants,
        overrides,
        trade_date=day,
        open=opens,
        cont_end=cont_end,
        close=closes,
        entry_window_start=first_slot,
        cycle_slots=tuple(first_slot + timedelta(minutes=10 * i) for i in range(n_slots)),
        entry_cutoff=cont_end - timedelta(minutes=20),
        pre_close_at=cont_end - timedelta(minutes=12),
        last_order_at=cont_end - timedelta(minutes=2),
        close_job_at=closes + timedelta(minutes=5),
        eod_report_at=closes + timedelta(minutes=20),
    )


def a_symbol_status(**overrides: Any) -> SymbolStatus:
    """주문할 수 있는 종목의 상태."""
    return _build(SymbolStatus, overrides, symbol=SYM_A, last_tick_at=_NOW)


def a_fee_rate(**overrides: Any) -> FeeRate:
    return _build(
        FeeRate,
        overrides,
        env=KiwoomEnv.SIM,
        instrument_class=InstrumentClass.STOCK,
        rate=_FEE_RATE,
        round_unit=_FEE_UNIT,
        effective_from=date(2026, 1, 1),
        source=RateSource.SEED,
        confidence=RateConfidence.VERIFIED,
    )


def a_tax_rate(**overrides: Any) -> TaxRate:
    """매도 세율. ETF와 ETN은 0이다."""
    stock = overrides.get("instrument_class", InstrumentClass.STOCK) == InstrumentClass.STOCK
    return _build(
        TaxRate,
        overrides,
        env=KiwoomEnv.SIM,
        market=Market.KOSPI,
        instrument_class=InstrumentClass.STOCK,
        rate=_TAX_RATE if stock else Decimal(0),
        effective_from=date(2026, 1, 1),
        effective_to=date(2027, 12, 31),
        source=RateSource.SEED,
        confidence=RateConfidence.VERIFIED,
    )


# --------------------------------------------------------------------------- 거래


def _draft_fields(given: _Given, day: date, now: datetime) -> dict[str, Any]:
    """의도 초안의 기본값. 진입이면 크기·손절을, 청산이면 대상 포지션을 채운다."""
    purpose = _purpose(given)
    source = IntentSource(given.get("source", _SOURCE_OF[purpose]))
    symbol = given.get("symbol", SYM_A)
    run = given.get("run_id", _run(day) if source is IntentSource.AGENT else None)
    position = given.get("position_id", _position_id(symbol))
    kind = _item_kind(purpose)
    fields: dict[str, Any] = {
        "intent_id": _intent_id(purpose, symbol, day, source=source, run=run, position=position),
        "source": source,
        "purpose": purpose,
        "symbol": symbol,
        "side": _side(purpose),
        "ref_price": _LAST,
        "valid_until": now + _TTL,
        "run_id": run,
    }
    if run is not None:
        slot = _slot(kind, symbol)
        fields["decision_item_id"] = ids.decision_item_id(ids.decision_id(run), kind, slot)
    if purpose is IntentPurpose.ENTRY:
        return fields | {
            "size_bucket": SizeBucket.HALF,
            "conviction": Conviction.MEDIUM,
            "stop_loss_pct": _STOP_PCT,
            "take_profit_pct": _TARGET_PCT,
            "expected_move_pct": _MOVE_PCT,
            "max_hold_days": _HOLD_DAYS,
            "price_style": PriceStyle.MARKETABLE_LIMIT,
            "rationale_ko": _THESIS,
        }
    # 에이전트의 재량 청산만 급하지 않다. 보호·전량·마감 청산은 마지막에 시장가로 끝낸다.
    urgent = purpose is not IntentPurpose.EXIT_DISCRETIONARY
    return fields | {
        "price_style": PriceStyle.EXIT_URGENT if urgent else PriceStyle.EXIT_NORMAL,
        "position_id": position,
        "rationale_ko": "보유 이유가 사라졌다.",
    }


def _policy(style: PriceStyle, limit_price: int) -> PricePolicy:
    """가격 말고는 기본 설정이 채우는 값이다(risk.md 3.5절)."""
    if style == PriceStyle.MARKETABLE_LIMIT:
        return PricePolicy(style=style, limit_price=limit_price, ttl_s=20)
    if style == PriceStyle.PASSIVE_LIMIT:
        return PricePolicy(style=style, limit_price=limit_price, ttl_s=120)
    return PricePolicy(
        style=style,
        limit_price=limit_price,
        ttl_s=5,
        reprice_after_s=5,
        max_reprices=2,
        final_market=style == PriceStyle.EXIT_URGENT,
    )


def an_intent_draft(**overrides: Any) -> IntentDraft:
    """의도 초안. 기본은 에이전트의 매수이고 `purpose`·`side`·`source`가 청산 초안으로 바꾼다."""
    return _build(IntentDraft, overrides, **_draft_fields(overrides, D0, _NOW))


_INTENT_REASON: Final = {
    IntentState.RISK_REJECTED: "B12",
    IntentState.DENIED: IntentReason.APPROVAL_DENIED,
    IntentState.EXPIRED: IntentReason.VALID_UNTIL_PASSED,
    IntentState.CANCELED: IntentReason.OPERATOR_CANCEL,
    IntentState.SHADOWED: IntentReason.PAPER_MODE,
    IntentState.DONE: IntentReason.CHAIN_FINISHED,
}


def an_intent(**overrides: Any) -> OrderIntent:
    """의도 행. 기본은 승인된 매수다. 수량·가격 정책·예약·사유는 `state`와 방향을 따라온다."""
    day, created = _when(overrides, "created_at")
    fields = _draft_fields(overrides, day, created)
    state = IntentState(overrides.get("state", IntentState.APPROVED))
    buys = fields["side"] is Side.BUY
    sized = overrides.get("requested_qty") or _QTY
    qty = overrides.get("qty", 0 if state is IntentState.RISK_REJECTED else sized)
    style = overrides.get("price_style", fields["price_style"])
    policy = overrides.get("price_policy", _policy(style, _LAST if buys else _BID) if qty else None)
    cash_krw = _buy_cost(policy.limit_price, qty) if buys and policy is not None else 0
    holds = state in OPEN_INTENT_STATES  # 예약은 열린 의도만 쥔다
    return _build(
        OrderIntent,
        overrides,
        **fields,
        trade_date=day,
        state=state,
        result=IntentResult.FILLED if state is IntentState.DONE else None,
        state_reason=_INTENT_REASON.get(state),
        qty=qty,
        price_policy=policy,
        reserved_cash_krw=cash_krw if holds else 0,
        reserved_qty=qty if holds and not buys else 0,
        requires_approval=state in (IntentState.AWAITING_APPROVAL, IntentState.DENIED),
        created_at=created,
        updated_at=created,
    )


# 판정을 정한 규칙: 게이트의 것과 전송 직전의 것(risk.md 6.2절, 5절).
_DECIDED_BY: Final = {
    RiskDecision.APPROVE: ("B30", "P7"),
    RiskDecision.APPROVE_REDUCED: ("B50", "P7"),
    RiskDecision.REJECT: ("B12", "P5"),
}


def a_verdict(**overrides: Any) -> RiskVerdict:
    """매수 의도의 판정. `decision`이 거절이면 사유만, 축소면 줄인 수량을 채운다.

    `stage=PRESUBMIT`이면 P 규칙의 판정이다. 손절·익절·비용은 게이트의 판정에만 있다.
    """
    decision = RiskDecision(overrides.get("decision", RiskDecision.APPROVE))
    stage = RiskStage(overrides.get("stage", RiskStage.GATE))
    gate_rule, presubmit_rule = _DECIDED_BY[decision]
    at_gate = stage is RiskStage.GATE
    rule_id = gate_rule if at_gate else presubmit_rule
    if decision is RiskDecision.REJECT:
        rule = RuleResult(
            rule_id=rule_id,
            outcome=RuleOutcome.REJECT,
            observed="65초",
            limit="5초",
            note_ko="quote_stale: 시세가 오래됐다.",
        )
        fields: dict[str, Any] = {"reason_code": rule_id}
    else:
        reduced = decision is RiskDecision.APPROVE_REDUCED
        rule = RuleResult(
            rule_id=rule_id,
            outcome=RuleOutcome.REDUCE if reduced else RuleOutcome.PASS,
            note_ko="cash_reduced" if reduced else None,
        )
        qty = overrides.get("qty", _QTY // 2 if reduced else _QTY)
        usual_binding = SizeConstraint.WEIGHT if at_gate else None
        fields = {
            "reason_code": rule_id if reduced else None,
            "qty": qty,
            "price_policy": _policy(PriceStyle.MARKETABLE_LIMIT, _LAST),
            "size_binding": SizeConstraint.CASH if reduced else usual_binding,
        }
        if at_gate:
            fields |= {
                "stop_loss_pct": _STOP_PCT,
                "take_profit_pct": _TARGET_PCT,
                "cost_pct": _cost().round_trip_pct,
                "est_cost_krw": _buy_cost(_LAST, qty),
            }
    return _build(
        RiskVerdict,
        overrides,
        intent_id=_ENTRY_INTENT,
        stage=stage,
        decision=decision,
        rules=(rule,),
        evaluated_at=_NOW,
        **fields,
    )


_ACKED_ORDER_STATES: Final = frozenset(
    {
        OrderState.SUBMITTED,
        OrderState.PARTIALLY_FILLED,
        OrderState.CANCEL_PENDING,
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
    }
)
_ORDER_REASON: Final = {
    OrderState.UNKNOWN: OrderReason.AMBIGUOUS,
    OrderState.CANCELED: OrderReason.CANCEL_CONFIRMED,
    OrderState.REJECTED: OrderReason.BROKER_REJECTED,
    OrderState.EXPIRED: OrderReason.EOD_EXPIRED,
    OrderState.NOT_SENT: OrderReason.LIMITER_TIMEOUT,
}
# 선기록 2(전송 시각을 남기는 SUBMITTING)에 이르기 전에 닫힌 주문의 사유. 다른 사유의 NOT_SENT는
# 유량 제한이나 네트워크에서 멈췄거나 부재가 증명된 주문이라 전송 시각이 남아 있다. 앞의 두 사유는
# 선기록 2 뒤 전송 직전 확인에 막힌 주문(`gate_closed`)에도 쓴다. 그런 행이면 `sent_at`을 함께 준다.
_CLOSED_BEFORE_SEND: Final = frozenset(
    {
        OrderReason.KILL_BEFORE_SEND,
        OrderReason.SHUTDOWN_BEFORE_SEND,
        OrderReason.RECOVERY_NOT_SENT,
    }
)


def an_order(**overrides: Any) -> Order:
    """주문 행. 기본은 아직 삽입도 전송도 하지 않은 매수 지정가다.

    `state`를 주면 그 상태에 이르기까지 채워졌을 시각·번호·체결·비용·사유가 함께 찬다.
    보내지 못한 주문(`NOT_SENT`)의 전송 시각은 `state_reason`을 따라온다. `seq`가 2부터면 재호가다.
    """
    day, created = _when(overrides, "created_at")
    purpose = _purpose(overrides)
    side = _side(purpose)
    symbol = overrides.get("symbol", SYM_A)
    seq = overrides.get("seq", 1)
    intent = overrides.get("intent_id", _intent_id(purpose, symbol, day))
    state = OrderState(overrides.get("state", OrderState.PENDING_SUBMIT))
    reason = overrides.get("state_reason", _ORDER_REASON.get(state))
    sent = state is not OrderState.PENDING_SUBMIT and reason not in _CLOSED_BEFORE_SEND
    acked = state in _ACKED_ORDER_STATES
    closed = state in TERMINAL_ORDER_STATES

    at_market = overrides.get("order_type") == OrderType.MARKET
    price = _LAST if side == Side.BUY else _BID
    limit_price = overrides.get("limit_price", None if at_market else price)
    qty = overrides.get("qty", _QTY)
    usual_fill = {OrderState.FILLED: qty, OrderState.PARTIALLY_FILLED: qty // 2}.get(state, 0)
    filled = overrides.get("filled_qty", usual_fill)
    amount = overrides.get("filled_amount_krw", filled * (limit_price or price))
    last_at = created + _SECOND * (3 if closed else 2 if acked else 1 if sent else 0)
    return _build(
        Order,
        overrides,
        client_key=ids.client_key(intent, seq),
        intent_id=intent,
        seq=seq,
        trade_date=day,
        symbol=symbol,
        side=side,
        order_type=OrderType.MARKET if limit_price is None else OrderType.LIMIT,
        qty=qty,
        limit_price=limit_price,
        purpose=purpose,
        state=state,
        state_reason=reason,
        reject_code="TEST-REJECT" if state is OrderState.REJECTED else None,
        attribution=OrderAttribution.CERTAIN if acked else None,
        broker_order_no=_broker_no(symbol, side, seq) if acked else None,
        filled_qty=filled,
        filled_amount_krw=amount,
        canceled_qty=qty - filled if state is OrderState.CANCELED else 0,
        fee_krw=_fee(amount),
        tax_krw=_tax(amount) if side == Side.SELL else 0,
        fee_tax_source=FeeTaxSource.ESTIMATED if filled else FeeTaxSource.MISSING,
        reprice_count=seq - 1,
        created_at=created,
        sent_at=created + _SECOND if sent else None,
        acked_at=created + 2 * _SECOND if acked else None,
        closed_at=last_at if closed else None,
        updated_at=last_at,
    )


def an_order_action(**overrides: Any) -> OrderAction:
    """기본 매수 주문(id 1)의 첫 취소 시도. 전송 시각·접수 번호·종결 시각이 `state`를 따라온다.

    전송 시각은 보내기 전에 적는다. 그래서 닿지 못한 시도(`NOT_SENT`)와 소용없어진 시도(`MOOT`)에도
    남아 있다.
    """
    state = OrderActionState(overrides.get("state", OrderActionState.PENDING))
    attempt = overrides.get("attempt", 1)
    created = overrides.get("created_at", _NOW)
    acked = state in (OrderActionState.ACKED, OrderActionState.CONFIRMED)
    return _build(
        OrderAction,
        overrides,
        order_id=1,
        attempt=attempt,
        reason=CancelReason.OPERATOR,
        state=state,
        broker_order_no=f"{_broker_no(SYM_A, Side.BUY)}-C{attempt}" if acked else None,
        result_code="TEST-REJECT" if state is OrderActionState.REJECTED else None,
        created_at=created,
        sent_at=None if state is OrderActionState.PENDING else created + _SECOND,
        closed_at=created + 2 * _SECOND if state in TERMINAL_ACTION_STATES else None,
    )


def a_fill(**overrides: Any) -> Fill:
    """기본 매수 주문(id 1)의 전량 체결. `kind=ADJ`면 금액 변화가 없는 보정 행이다.

    체결은 방향을 모른다. 매도 체결이면 `tax_krw`와 `realized_pnl_krw`를 함께 준다.
    """
    if overrides.get("kind") == FillKind.ADJ:
        return _build(
            Fill,
            overrides,
            order_id=1,
            cum_qty_after=_QTY,
            qty=0,
            amount_krw=0,
            source=FillSource.REST_TRUEUP,
            fee_tax_source=FeeTaxSource.BROKER,
            executed_at=_NOW,
            recorded_at=overrides.get("executed_at", _NOW),
        )
    qty = overrides.get("qty", overrides.get("cum_qty_after", _QTY))
    cum = overrides.get("cum_qty_after", qty)
    price = overrides.get("price", _LAST)
    amount = overrides.get("amount_krw", qty * price)
    executed = overrides.get("executed_at", _NOW)
    return _build(
        Fill,
        overrides,
        order_id=1,
        kind=FillKind.EXEC,
        cum_qty_after=cum,
        qty=qty,
        price=price,
        amount_krw=amount,
        broker_exec_no=f"E{cum}",
        source=FillSource.WS,
        fee_krw=_fee(amount),
        executed_at=executed,
        recorded_at=executed,
    )


def an_order_request(**overrides: Any) -> OrderRequest:
    purpose = _purpose(overrides)
    side = _side(purpose)
    symbol = overrides.get("symbol", SYM_A)
    at_market = overrides.get("order_type") == OrderType.MARKET
    price = None if at_market else _LAST if side == Side.BUY else _BID
    limit_price = overrides.get("limit_price", price)
    return _build(
        OrderRequest,
        overrides,
        client_key=ids.client_key(_intent_id(purpose, symbol, D0), 1),
        symbol=symbol,
        side=side,
        qty=_QTY,
        order_type=OrderType.MARKET if limit_price is None else OrderType.LIMIT,
        limit_price=limit_price,
    )


def a_cancel_request(**overrides: Any) -> CancelRequest:
    symbol = overrides.get("symbol", SYM_A)
    return _build(
        CancelRequest,
        overrides,
        client_key=ids.client_key(_intent_id(IntentPurpose.ENTRY, symbol, D0), 1),
        symbol=symbol,
        orig_broker_order_no=_broker_no(symbol, Side.BUY),
    )


def an_order_ack(**overrides: Any) -> OrderAck:
    return _build(
        OrderAck,
        overrides,
        broker_order_no=_broker_no(SYM_A, Side.BUY),
        accepted_at=_NOW,
    )


def a_cancel_ack(**overrides: Any) -> CancelAck:
    orig = overrides.get("orig_order_no", _broker_no(SYM_A, Side.BUY))
    return _build(
        CancelAck, overrides, broker_order_no=f"{orig}-C1", orig_order_no=orig, canceled_qty=_QTY
    )


def a_broker_order(**overrides: Any) -> BrokerOrder:
    """브로커가 말하는 미체결 매수 주문. 번호는 접수된 `an_order`의 번호와 같다."""
    symbol = overrides.get("symbol", SYM_A)
    side = overrides.get("side", Side.BUY)
    qty = overrides.get("qty", _QTY)
    price = overrides.get("price", _BID if side == Side.SELL else _LAST)
    filled = overrides.get("filled_qty", qty - overrides.get("remaining_qty", qty))
    return _build(
        BrokerOrder,
        overrides,
        broker_order_no=_broker_no(symbol, side),
        symbol=symbol,
        side=side,
        qty=qty,
        price=price,
        remaining_qty=qty - filled,
        filled_qty=filled,
        filled_amount_krw=filled * (price or _BID),
        order_time=_NOW,
    )


def a_broker_fill(**overrides: Any) -> BrokerFill:
    """브로커가 말하는 매수 주문의 누적 체결(전량)."""
    symbol = overrides.get("symbol", SYM_A)
    side = overrides.get("side", Side.BUY)
    cum = overrides.get("cum_filled_qty", _QTY)
    price = overrides.get("avg_price", Decimal(_BID if side == Side.SELL else _LAST))
    amount = overrides.get("filled_amount_krw", None if price is None else round(cum * price))
    return _build(
        BrokerFill,
        overrides,
        broker_order_no=_broker_no(symbol, side),
        exec_no=f"E{cum}",
        symbol=symbol,
        side=side,
        order_qty=max(cum, _QTY),
        cum_filled_qty=cum,
        avg_price=price,
        filled_amount_krw=amount,
        fee_krw=None if amount is None else _fee(amount),
        tax_krw=None if amount is None else _tax(amount) if side == Side.SELL else 0,
        last_exec_at=_NOW,
    )


def an_order_event(**overrides: Any) -> OrderEvent:
    """실시간 주문 신호. 기본은 매수 주문의 전량 체결이고 `kind`가 채울 필드를 정한다."""
    kind = OrderEventKind(overrides.get("kind", OrderEventKind.FILL))
    symbol = overrides.get("symbol", SYM_A)
    side = overrides.get("side", Side.BUY)
    order_no = _broker_no(symbol, side)
    qty = overrides.get("order_qty", _QTY)
    price = _BID if side == Side.SELL else _LAST
    at = overrides.get("event_at", overrides.get("received_at", _NOW))
    fields: dict[str, Any] = {"broker_order_no": order_no, "remaining_qty": qty}
    if kind is OrderEventKind.FILL:
        left = overrides.get("remaining_qty", 0)
        known = qty is not None and left is not None
        fields |= {
            "remaining_qty": left,
            "exec_no": f"E{qty - left}" if known else None,
            "exec_price": price,
            "exec_qty_hint": qty - left if known else None,
        }
    elif kind is OrderEventKind.CANCEL_OR_MODIFY:
        fields = {
            "broker_order_no": f"{order_no}-C1",
            "orig_order_no": order_no,
            "remaining_qty": 0,
        }
    elif kind is OrderEventKind.REJECT:
        fields |= {"remaining_qty": 0, "reject_reason": "시험 거절"}
    return _build(
        OrderEvent,
        overrides,
        symbol=symbol,
        kind=kind,
        side=side,
        order_qty=qty,
        order_price=price,
        event_at=at,
        received_at=at,
        **fields,
    )


def _cost() -> CostEstimate:
    spread = spread_bps(_BID, _LAST)
    return CostEstimate(
        buy_fee_rate=_FEE_RATE,
        sell_fee_rate=_FEE_RATE,
        sell_tax_rate=_TAX_RATE,
        spread_bps=spread,
        slippage_bps=_SLIPPAGE_BPS,
        round_trip_pct=quantize_pct(_BASE_COST_PCT + bps_to_pct(spread)),
        confidence=RateConfidence.VERIFIED,
    )


def a_risk_view(**overrides: Any) -> RiskView:
    """매수가 막힐 이유가 없는 기준 view: 접속매매 중이고 보유가 없으며 `SYM_A`의 시세가 신선하다.

    자산을 주면 카운터의 시작 자산과 고점도 같은 값이라 손실이 0에서 시작한다. 현금은 자산에서
    노출과 예약을 뺀 값이다(완충분은 빼지 않는다). 모자라면 `cash_headroom_krw`는 음수로 남고
    `available_cash_krw`는 0에서 잘린다.
    """
    day, now = _when(overrides, "as_of")
    equity = overrides.get("equity_krw", 10_000_000)
    left = equity - overrides.get("exposure_krw", 0) - overrides.get("reserved_cash_krw", 0)
    headroom = overrides.get("cash_headroom_krw", overrides.get("available_cash_krw", left))
    return _build(
        RiskView,
        overrides,
        as_of=now,
        trade_date=day,
        trading=a_trading_state(),
        phase=SessionPhase.CONTINUOUS,
        session=a_session(day),
        open_confirmed=True,
        account_age_s=5,
        equity_krw=equity,
        available_cash_krw=max(headroom, 0),
        cash_headroom_krw=headroom,
        stream_live=True,
        regime=MarketView.NEUTRAL,
        run_id=_run(day),
        run_entries_allowed=True,
        counters=RiskCounters(day_start_equity_krw=equity, peak_equity_krw=equity),
        symbols={
            SYM_A: SymbolView(
                symbol=SYM_A,
                in_universe=True,
                instrument=an_instrument(as_of=day),
                quote=a_quote(at=now),
                book=a_book(at=now),
                status=a_symbol_status(last_tick_at=now),
                adv20_krw=_ADV_KRW,
                atr_pct=Decimal("2.5"),
                cost=_cost(),
            )
        },
    )


# --------------------------------------------------------------------------- 계좌


def _cash_fields(given: _Given) -> dict[str, Any]:
    deposit = given.get("deposit_krw", _CASH_KRW)
    return {
        "deposit_krw": deposit,
        "orderable_krw": deposit,
        "orderable_cash_only_krw": deposit,
        "d2_estimated_krw": deposit,
    }


def _eval_krw(holdings: tuple[Holding, ...]) -> int:
    return sum(holding.qty * (holding.eval_price or 0) for holding in holdings)


def a_cash_balance(**overrides: Any) -> CashBalance:
    """현금. 주문 가능 금액과 D+2 추정은 예수금을 따라온다."""
    return _build(CashBalance, overrides, **_cash_fields(overrides), as_of=_NOW)


def a_holding(**overrides: Any) -> Holding:
    """전량 팔 수 있는 보유 종목."""
    symbol = overrides.get("symbol", SYM_A)
    return _build(
        Holding,
        overrides,
        symbol=symbol,
        name=_NAMES.get(symbol, f"시험 {symbol}"),
        qty=_QTY,
        sellable_qty=overrides.get("qty", _QTY),
        avg_cost=Decimal(_LAST),
        eval_price=_LAST,
    )


def a_holdings_snapshot(**overrides: Any) -> HoldingsSnapshot:
    """`SYM_A` 한 종목의 보유 조회. 합계는 보유에서 계산한다."""
    holdings = tuple(overrides.get("holdings", (a_holding(),)))
    return _build(
        HoldingsSnapshot,
        overrides,
        holdings=holdings,
        total_eval_krw=_eval_krw(holdings),
        total_purchase_krw=sum(round(holding.qty * holding.avg_cost) for holding in holdings),
        as_of=_NOW,
    )


def an_account_snapshot(**overrides: Any) -> AccountSnapshot:
    """아직 삽입하지 않은 계좌 스냅샷. 평가 자산은 D+2 추정 예수금과 보유 평가액의 합이다."""
    cash = _cash_fields(overrides)
    holdings = tuple(overrides.get("holdings", (a_holding(),)))
    d2 = overrides.get("d2_estimated_krw", cash["d2_estimated_krw"])
    settled = cash["deposit_krw"] if d2 is None else d2
    return _build(
        AccountSnapshot,
        overrides,
        **cash,
        broker_as_of=_NOW,
        holdings=holdings,
        equity_krw=settled + _eval_krw(holdings),
    )


def a_balance_event(**overrides: Any) -> BalanceEvent:
    return _build(
        BalanceEvent,
        overrides,
        symbol=SYM_A,
        qty=_QTY,
        sellable_qty=overrides.get("qty", _QTY),
        avg_cost=Decimal(_LAST),
        received_at=_NOW,
    )


def a_position(**overrides: Any) -> Position:
    """원장의 포지션. 원가·평균 단가·수수료 풀은 서로 맞고, `qty=0`이면 닫힌 포지션이다.

    닫힌 행에도 연 시각은 남는다. 실현손익의 날짜는 마지막으로 원장을 바꾼 체결의 거래일이다.
    """
    symbol = overrides.get("symbol", SYM_A)
    qty = overrides.get("qty", _QTY)
    cost = overrides.get("cost_basis_krw", round(qty * overrides.get("avg_cost", _LAST)))
    updated = overrides.get("updated_at", _NOW)
    return _build(
        Position,
        overrides,
        symbol=symbol,
        position_id=_position_id(symbol),
        qty=qty,
        cost_basis_krw=cost,
        avg_cost=avg_price(cost, qty) if qty else Decimal(0),
        buy_fee_pool_krw=_fee(cost),
        realized_trade_date=trade_date_of(updated),
        origin=PositionOrigin.AGENT,
        broker_qty=qty,
        broker_sellable_qty=overrides.get("broker_qty", qty),
        broker_seen_at=_NOW,
        opened_at=_NOW,
        updated_at=updated,
    )


def a_plan(**overrides: Any) -> PositionPlan:
    """`a_position`의 보호 계획: 손절 3%, 익절 6%, 세 거래일."""
    symbol = overrides.get("symbol", SYM_A)
    opened = overrides.get("opened_at", _NOW)
    return _build(
        PositionPlan,
        overrides,
        position_id=_position_id(symbol),
        symbol=symbol,
        state=PlanState.ACTIVE,
        plan_version=1,
        origin=PlanOrigin.DECISION,
        stop_price=_STOP_PRICE,
        stop_kind=StopKind.INITIAL,
        tp_price=_TARGET_PRICE,
        high_water=_LAST,
        time_stop_date=_TIME_STOP,
        entry_cost_pct=_cost().round_trip_pct,
        thesis_ko=_THESIS,
        invalidation_ko=_INVALIDATION,
        opened_at=opened,
        updated_at=opened,
    )


def a_symbol_block(**overrides: Any) -> SymbolBlock:
    """운영자가 건 활성 차단."""
    return _build(
        SymbolBlock,
        overrides,
        symbol=SYM_A,
        reason=SymbolBlockReason.OPERATOR,
        scope=BlockScope.ALL,
        created_at=_NOW,
        cleared_by=_OPERATOR if overrides.get("cleared_at") else None,
    )


def a_reconcile_run(**overrides: Any) -> ReconcileRun:
    """진행 중인 대사. `outcome`이나 `finished_at`을 주면 끝난 대사가 된다."""
    started = overrides.get("started_at", _NOW)
    outcome = overrides.get("outcome")
    ended = outcome is not None or overrides.get("finished_at") is not None
    found = outcome in (ReconcileOutcome.HEALED, ReconcileOutcome.BLOCKING)
    return _build(
        ReconcileRun,
        overrides,
        scope=ReconcileScope.FULL,
        trigger=ReconcileTrigger.SCHEDULE,
        outcome=ReconcileOutcome.CLEAN if ended else None,
        started_at=started,
        finished_at=started + 2 * _SECOND if ended else None,
        calls=4 if ended else 0,
        diffs=1 if found else 0,  # 고쳤거나 막았다면 차이가 있었다
        error="시험 조회 실패" if outcome == ReconcileOutcome.FAILED else None,
    )


def a_reconcile_diff(**overrides: Any) -> ReconcileDiff:
    """두 번 이어 확인된 차단성 수량 불일치. 원장은 10주, 브로커는 8주라고 말한다.

    차단성이 아니면 처음 본 차이다. `severity=INFO`가 확인을 기다리는 행이다.
    """
    blocking = overrides.get("severity", DiffSeverity.BLOCKING) == DiffSeverity.BLOCKING
    return _build(
        ReconcileDiff,
        overrides,
        reconcile_id=1,
        code=DiffCode.POSITION_MISMATCH,
        severity=DiffSeverity.BLOCKING,
        symbol=SYM_A,
        ledger_json={"qty": _QTY},
        broker_json={"qty": 8},
        action=DiffAction.BLOCKED if blocking else None,
        confirmed=2 if blocking else 1,
        created_at=_NOW,
        resolved_by=_OPERATOR if overrides.get("resolved_at") else None,
    )


def a_ledger_adjustment(**overrides: Any) -> LedgerAdjustment:
    """`a_reconcile_diff`를 브로커 쪽으로 맞춘 보정."""
    return _build(
        LedgerAdjustment,
        overrides,
        reconcile_id=1,
        kind=AdjustmentKind.POSITION_QTY,
        symbol=SYM_A,
        delta_qty=-2,
        delta_krw=-2 * _LAST,
        before_json={"qty": _QTY},
        after_json={"qty": 8},
        reason="position_mismatch",
        created_at=_NOW,
    )


def a_foreign_order(**overrides: Any) -> ForeignOrder:
    """원장에 없는 미체결 매수 주문. 번호가 `an_order`의 번호와 겹치지 않는다."""
    day, seen = _when(overrides, "first_seen_at")
    symbol = overrides.get("symbol", SYM_A)
    status = ForeignOrderStatus(overrides.get("status", ForeignOrderStatus.OPEN))
    qty = overrides.get("qty", _QTY)
    live = status is ForeignOrderStatus.OPEN
    return _build(
        ForeignOrder,
        overrides,
        trade_date=day,
        broker_order_no=f"{symbol}-F1",
        symbol=symbol,
        side=Side.BUY,
        qty=qty,
        price=_LAST,
        remaining_qty=qty - overrides.get("filled_qty", 0) if live else 0,
        status=status,
        adopted_order_id=1 if status is ForeignOrderStatus.ADOPTED else None,
        first_seen_at=seen,
        last_seen_at=seen,
    )


# --------------------------------------------------------------------------- 에이전트


def _features() -> FeatureRow:
    return FeatureRow(
        chg_pct=pct_change(_LAST, _PREV_CLOSE),
        r5_pct=Decimal("0.3000"),
        r15_pct=Decimal("0.8000"),
        vwap_pct=Decimal("0.4000"),
        rvol=Decimal("1.8000"),
        rsi_d=Decimal("58.0000"),
        atr_pct=Decimal("2.5000"),
        trend=Trend.UP,
        spread_ticks=Decimal(1),
        spread_bps=spread_bps(_BID, _LAST),
        adv20_krw=_ADV_KRW,
        cost_pct=_cost().round_trip_pct,
    )


def _holding_row() -> HoldingRow:
    return HoldingRow(
        slot="H01",
        symbol=SYM_B,
        name=_NAMES[SYM_B],
        position_id=_position_id(SYM_B),
        qty=_QTY,
        sellable_qty=_QTY,
        avg_cost=Decimal(_LAST),
        last_price=_LAST,
        unrealized_pnl_pct=Decimal(0),
        unrealized_pnl_krw=0,
        days_held=0,
        minutes_held=20,
        stop_price=_STOP_PRICE,
        stop_dist_pct=_STOP_PCT,
        tp_price=_TARGET_PRICE,
        tp_dist_pct=_TARGET_PCT,
        high_water=_LAST,
        days_to_time_stop=_HOLD_DAYS,
        can_agent_exit=True,
        thesis_ko=_THESIS,
        invalidation_ko=_INVALIDATION,
        features=_features(),
    )


def _candidate_row() -> CandidateRow:
    return CandidateRow(
        slot="C01",
        symbol=SYM_A,
        name=_NAMES[SYM_A],
        market=Market.KOSPI,
        instrument_class=InstrumentClass.STOCK,
        last_price=_LAST,
        triggers=("brk",),
        score=Decimal("1.2500"),
        features=_features(),
    )


def a_cycle_context(**overrides: Any) -> CycleContext:
    """보유 하나(`H01` = `SYM_B`)와 후보 하나(`C01` = `SYM_A`)가 있는 사이클 입력.

    슬롯 표와 계좌 요약은 보유와 후보에서 만든다. `entries_allowed=False`면 후보가 비고 사유가 찬다.
    남은 진입 자리는 기본 설정의 한도(사이클 1건, 포지션 5개)로 센다.
    """
    day, now = _when(overrides, "as_of")
    allowed = overrides.get("entries_allowed", True)
    holdings = tuple(overrides.get("holdings", (_holding_row(),)))
    candidates = tuple(overrides.get("candidates", (_candidate_row(),) if allowed else ()))
    held = tuple(
        SlotMapRow(
            slot=row.slot,
            kind=DecisionItemKind.HOLDING,
            symbol=row.symbol,
            name=row.name,
            position_id=row.position_id,
            ref_price=row.last_price,
        )
        for row in holdings
    )
    offered = tuple(
        SlotMapRow(
            slot=row.slot,
            kind=DecisionItemKind.ENTRY,
            symbol=row.symbol,
            name=row.name,
            ref_price=row.last_price,
        )
        for row in candidates
    )
    exposure = sum(row.qty * row.last_price for row in holdings)
    vacant = max(_MAX_POSITIONS - len(holdings), 0)
    session = a_session(day)
    return _build(
        CycleContext,
        overrides,
        snapshot_id=ids.snapshot_id(_run(day)),
        snapshot_token=_SNAPSHOT_TOKEN,
        as_of=now,
        trade_date=day,
        kind=RunKind.CYCLE,
        feature_version=FEATURE_VERSION,
        account=AccountBlock(
            equity_krw=_CASH_KRW + exposure,
            cash_orderable_krw=_CASH_KRW,
            exposure_pct=pct_of(exposure, _CASH_KRW + exposure),
            day_pnl_pct=Decimal(0),
            entries_today=0,
            entries_limit=3,
            entry_slots_left=min(vacant, 1) if allowed else 0,
            positions=len(holdings),
            positions_limit=_MAX_POSITIONS,
            loss_headroom_pct=Decimal("2.0000"),
        ),
        market=MarketBlock(
            regime=MarketView.NEUTRAL,
            phase=SessionPhase.CONTINUOUS,
            minutes_since_open=max((now - session.open) // _MINUTE, 0),
            minutes_to_cont_end=max((session.cont_end - now) // _MINUTE, 0),
            kospi_proxy_chg_pct=Decimal("0.3500"),
            kosdaq_proxy_chg_pct=Decimal("-0.1200"),
            breadth_pct=Decimal("55.0000"),
        ),
        cost=CostBlock(
            buy_fee_rate=_FEE_RATE,
            sell_fee_rate=_FEE_RATE,
            sell_tax_rate=_TAX_RATE,
            slippage_bps=_SLIPPAGE_BPS,
            typical_round_trip_pct=_BASE_COST_PCT,
        ),
        holdings=holdings,
        candidates=candidates,
        entries_allowed=allowed,
        entries_block_reason=None if allowed else "trading_state",
        slot_map=held + offered,
    )


def a_cycle_request(**overrides: Any) -> CycleRequest:
    """`a_cycle_context`를 담은 요청. 스냅샷 id와 토큰은 컨텍스트의 것이다."""
    context = overrides.get("context") or a_cycle_context()
    return _build(
        CycleRequest,
        overrides,
        run_id=_run(context.trade_date),
        snapshot_id=context.snapshot_id,
        snapshot_token=context.snapshot_token,
        context=context,
        day_block="시험용 하루 설명",
        deadline_s=45.0,
    )


def an_entry_proposal(**overrides: Any) -> EntryProposal:
    """기본 컨텍스트의 `C01`을 사자는 제안."""
    return _build(
        EntryProposal,
        overrides,
        slot="C01",
        conviction=Conviction.MEDIUM,
        size_bucket=SizeBucket.HALF,
        entry_style=EntryStyle.MARKETABLE_LIMIT,
        stop_loss_pct=float(_STOP_PCT),
        take_profit_pct=float(_TARGET_PCT),
        expected_move_pct=float(_MOVE_PCT),
        max_hold_days=_HOLD_DAYS,
        thesis_ko=_THESIS,
        invalidation_ko=_INVALIDATION,
        evidence=list(_EVIDENCE),
    )


def a_holding_action(**overrides: Any) -> HoldingAction:
    """기본 컨텍스트의 `H01`을 유지하자는 행동."""
    tighten = overrides.get("action") == HoldingActionKind.TIGHTEN_STOP
    return _build(
        HoldingAction,
        overrides,
        slot="H01",
        action=HoldingActionKind.HOLD,
        new_stop_loss_pct=2.0 if tighten else None,
        reason_ko="추세가 이어지고 있다.",
        evidence=[EvidenceTag.TREND],
    )


def a_cycle_decision(**overrides: Any) -> CycleDecision:
    """기본 컨텍스트에 대한 올바른 응답: `H01`은 유지하고 `C01`을 산다."""
    entries = overrides.get("entries", [an_entry_proposal()])
    return _build(
        CycleDecision,
        overrides,
        snapshot_id=_SNAPSHOT_TOKEN,
        market_view=MarketView.NEUTRAL,
        data_quality=DataQuality.OK,
        holdings=[a_holding_action()],
        entries=entries,
        no_entry_reason_ko=None if entries else "조건에 맞는 후보가 없다.",
        summary_ko="보유를 유지하고 돌파 종목을 산다." if entries else "보유를 유지한다.",
    )


def a_model_call(**overrides: Any) -> ModelCall:
    """성공한 LLM 호출. `status`가 OK가 아니면 응답 대신 오류가 찬다."""
    status = DecisionStatus(overrides.get("status", DecisionStatus.OK))
    ok = status is DecisionStatus.OK
    started = overrides.get("started_at", _NOW)
    latency_ms = overrides.get("latency_ms", 1_200)
    return _build(
        ModelCall,
        overrides,
        run_id=_run(D0),
        provider=_PROVIDER,
        model=_MODEL,
        model_served=overrides.get("model", _MODEL) if ok else None,
        status=status,
        stop_reason="end_turn" if ok else None,
        input_tokens=3_000,
        output_tokens=500 if ok else 0,
        cost_usd_micros=27_500 if ok else 0,
        latency_ms=latency_ms,
        started_at=started,
        finished_at=started + timedelta(milliseconds=latency_ms),
        http_status=200 if ok else None,
        error_code=None if ok else status.lower(),
        error_text=None if ok else "시험 오류",
        prompt_version=PROMPT_VERSION,
        schema_version=DECISION_SCHEMA_VERSION,
        request_hash="0" * 64,
        user_text="시험 요청",
        response_text=a_cycle_decision().model_dump_json() if ok else None,
    )


# 제공자의 응답을 기다린 적이 없는 결과. 호출 기록이 남지 않는다(agent.md 9.2절).
_UNCALLED: Final = frozenset(
    {
        DecisionStatus.DISABLED,
        DecisionStatus.BREAKER_OPEN,
        DecisionStatus.STALE_DISCARDED,
        DecisionStatus.CANCELLED,
    }
)


def a_decision_outcome(**overrides: Any) -> DecisionOutcome:
    """`decide_cycle`의 반환. 실패한 `status`면 값이 없고, 부르지도 않은 실패면 호출 기록도 없다."""
    status = DecisionStatus(overrides.get("status", DecisionStatus.OK))
    ok = status is DecisionStatus.OK
    value = overrides.get("value", a_cycle_decision() if ok else None)
    answer = None if value is None else value.model_dump_json()
    return _build(
        DecisionOutcome,
        overrides,
        status=status,
        value=value,
        calls=() if status in _UNCALLED else (a_model_call(status=status, response_text=answer),),
        model_name=_MODEL_NAME,
        error=None if ok else "시험 오류",
    )


_MANUAL: Final = ids.manual_slot(1)
_RUN_OUTCOME: Final = {
    RunStatus.DONE: RunOutcome.ACTED,
    RunStatus.FAILED: RunOutcome.ERROR,
    RunStatus.SKIPPED: RunOutcome.SKIPPED,
}
_RUN_ERRORS: Final = {
    RunStatus.FAILED: ("graph:RuntimeError",),
    RunStatus.ABANDONED: ("process_restart",),
}


def an_agent_run(**overrides: Any) -> AgentRun:
    """막 시작한 09:30 사이클. id와 슬롯은 시작 시각과 종류에서, 결과 필드는 `status`에서 온다."""
    day, started = _when(overrides, "started_at")
    kind = RunKind(overrides.get("kind", RunKind.CYCLE))
    slot = overrides.get("slot", slot_text(started) if kind is RunKind.CYCLE else _MANUAL)
    run = overrides.get("run_id", ids.run_id(day, kind, slot))
    skipped = overrides.get("skip_reason") is not None
    status = RunStatus(overrides.get("status", RunStatus.SKIPPED if skipped else RunStatus.RUNNING))
    decided = status in (RunStatus.WAITING_APPROVAL, RunStatus.DONE)
    return _build(
        AgentRun,
        overrides,
        run_id=run,
        kind=kind,
        trade_date=day,
        slot=slot,
        status=status,
        skip_reason=SkipReason.NOTHING_TO_DECIDE if status is RunStatus.SKIPPED else None,
        snapshot_id=ids.snapshot_id(run) if decided else None,
        decision_id=ids.decision_id(run) if decided else None,
        outcome=_RUN_OUTCOME.get(status),
        model_name=_MODEL_NAME if decided else None,
        started_at=started,
        finished_at=started + 5 * _SECOND if status in TERMINAL_RUN_STATUSES else None,
        errors=_RUN_ERRORS.get(status, ()),
    )


def a_decision_record(**overrides: Any) -> DecisionRecord:
    """저장된 판단. `fallback_reason`이나 `status=HOLD_FALLBACK`을 주면 모델 없이 유지한 판단."""
    run = overrides.get("run_id", _run(D0))
    created = overrides.get("created_at", _NOW)
    fell_back = overrides.get("fallback_reason") is not None
    usual = DecisionRecordStatus.HOLD_FALLBACK if fell_back else DecisionRecordStatus.OK
    ok = overrides.get("status", usual) == DecisionRecordStatus.OK
    return _build(
        DecisionRecord,
        overrides,
        decision_id=ids.decision_id(run),
        run_id=run,
        snapshot_id=ids.snapshot_id(run),
        status=usual,
        fallback_reason=None if ok else DecisionStatus.TIMEOUT,
        model_name=_MODEL_NAME,
        market_view=MarketView.NEUTRAL if ok else None,
        data_quality=DataQuality.OK if ok else None,
        summary_ko="보유를 유지하고 돌파 종목을 산다." if ok else "모델 없이 보유를 유지한다.",
        valid_until=created + _TTL,
        created_at=created,
    )


def a_decision_item(**overrides: Any) -> DecisionItem:
    """받아들인 매수 항목. `kind`나 `action`이 보유 쪽이면 보유 항목이 된다(기본은 유지)."""
    action = overrides.get("action", DecisionAction.ENTER)
    usual = DecisionItemKind.ENTRY if action == DecisionAction.ENTER else DecisionItemKind.HOLDING
    kind = DecisionItemKind(overrides.get("kind", usual))
    result = overrides.get("result", ItemResult.ACCEPTED)
    implicit = result == ItemResult.IMPLICIT
    symbol = overrides.get("symbol", SYM_A)
    slot = overrides.get("slot", _slot(kind, symbol))
    decision = overrides.get("decision_id", ids.decision_id(_run(D0)))
    if kind is DecisionItemKind.ENTRY:
        fields: dict[str, Any] = {
            "action": DecisionAction.ENTER,
            "reject_reason": "V7 over_cycle_limit" if result == ItemResult.REJECTED else None,
            "conviction": Conviction.MEDIUM,
            "size_bucket": SizeBucket.HALF,
            "entry_style": EntryStyle.MARKETABLE_LIMIT,
            "stop_loss_pct": _STOP_PCT,
            "take_profit_pct": _TARGET_PCT,
            "expected_move_pct": _MOVE_PCT,
            "max_hold_days": _HOLD_DAYS,
            "text_ko": _THESIS,
            "invalidation_ko": _INVALIDATION,
            "evidence": _EVIDENCE,
        }
    else:
        tighten = action == DecisionAction.TIGHTEN_STOP
        fields = {
            "action": DecisionAction.HOLD,
            "reject_reason": "V6 not_tighter" if result == ItemResult.REJECTED else None,
            "new_stop_loss_pct": Decimal("2") if tighten else None,
            "text_ko": "추세가 이어지고 있다.",
            "evidence": () if implicit else (EvidenceTag.TREND,),
        }
    return _build(
        DecisionItem,
        overrides,
        item_id=ids.decision_item_id(decision, kind, slot),
        decision_id=decision,
        kind=kind,
        slot=slot,
        symbol=symbol,
        name=_NAMES.get(symbol, f"시험 {symbol}"),
        result=ItemResult.ACCEPTED,
        ref_price=_LAST,
        raw=None if implicit else {"slot": slot},
        **fields,
    )


def an_approval(**overrides: Any) -> ApprovalRequest:
    """기본 매수 의도의 승인 요청(대기). `status`를 주면 처리 시각이 찬다.

    처리자는 사람이 답한 요청에만 있다. 만료와 취소는 처리한 사람이 없다.
    """
    intent = overrides.get("intent_id", _ENTRY_INTENT)
    requested = overrides.get("requested_at", _NOW)
    expires = overrides.get("expires_at", requested + _TTL)
    status = ApprovalStatus(overrides.get("status", ApprovalStatus.PENDING))
    by_person = status in (ApprovalStatus.APPROVED, ApprovalStatus.DENIED)
    resolved = {
        ApprovalStatus.PENDING: None,
        ApprovalStatus.EXPIRED: expires,
    }.get(status, requested + 30 * _SECOND)
    return _build(
        ApprovalRequest,
        overrides,
        approval_id=ids.approval_id(intent),
        intent_id=intent,
        run_id=_run(D0),
        status=status,
        nonce="00000001",
        summary_ko=f"{_NAMES[SYM_A]} {_QTY}주 매수",
        est_cost_krw=_buy_cost(_LAST, _QTY),
        requested_at=requested,
        expires_at=expires,
        resolved_at=resolved,
        resolved_by=_OPERATOR if by_person else None,
    )


# --------------------------------------------------------------------------- 운영

_ACTOR: Final = {
    CommandSource.DASHBOARD: _OPERATOR,
    CommandSource.TELEGRAM: ids.telegram_actor(1001),
    CommandSource.CLI: "cli:operator",
    CommandSource.SYSTEM: "system:control",
}


def a_command(payload: CommandPayload, **overrides: Any) -> NewCommand:
    """삽입할 명령. 우선순위와 만료는 카탈로그가 정한다.

    Raises:
        CommandRejected: 그 `source`에서는 쓸 수 없는 명령이다.
    """
    source = CommandSource(overrides.get("source", CommandSource.DASHBOARD))
    command = new_command(
        payload,
        source=source,
        actor=_ACTOR[source],
        idempotency_key=f"test-{payload.COMMAND_TYPE}",
        wall_now=overrides.get("created_at", _NOW),
    )
    return _build(NewCommand, overrides, **dict(command))


_COMMAND_ERROR: Final = {
    CommandStatus.FAILED: CommandErrorCode.HANDLER_ERROR,
    CommandStatus.REJECTED: CommandErrorCode.STATE_FORBIDDEN,
}


def a_command_record(**overrides: Any) -> CommandRecord:
    """대기 중인 `trading.pause` 명령 행. `status`를 주면 청구·종료·결과·오류가 찬다.

    다른 명령의 행은 `a_command_record(**dict(a_command(payload)))`로 만든다.
    """
    status = CommandStatus(overrides.get("status", CommandStatus.PENDING))
    created = overrides.get("created_at", _NOW)
    source = CommandSource(overrides.get("source", CommandSource.DASHBOARD))
    command = a_command(TradingPause(), source=source, created_at=created)
    expired = status is CommandStatus.EXPIRED
    claimed = status is not CommandStatus.PENDING and not expired
    finished_at = None
    if expired:
        finished_at = overrides.get("expires_at", command.expires_at)
    elif claimed and status is not CommandStatus.RUNNING:
        finished_at = created + 2 * _SECOND
    error = _COMMAND_ERROR.get(status)
    return _build(
        CommandRecord,
        overrides,
        **dict(command),
        id=1,
        status=status,
        claimed_at=created + _SECOND if claimed else None,
        claimed_by=_INSTANCE if claimed else None,
        finished_at=finished_at,
        result={"state": "PAUSED"} if status is CommandStatus.SUCCEEDED else None,
        error_code=error,
        error_message="시험 오류" if error else None,
    )


def an_event(payload: EventPayload, **overrides: Any) -> NewEvent:
    """추가할 이벤트. payload에 종목이 있으면 봉투에도 싣는다."""
    return _build(
        NewEvent,
        overrides,
        payload=payload,
        summary_ko=f"시험 이벤트 {payload.EVENT_TYPE}",
        symbol=getattr(payload, "symbol", None),
        trade_date=D0,
    )


def an_event_record(payload: EventPayload, **overrides: Any) -> EventRecord:
    """저장된 이벤트(id 1). 타입·주제·심각도는 카탈로그에서 온다."""
    ts = overrides.get("ts", _NOW)
    record = to_record(an_event(payload, trade_date=trade_date_of(ts)), event_id=1, ts=ts)
    return _build(EventRecord, overrides, **dict(record))


_STATE_REASONS: Final = {
    TradingState.RUNNING: (),
    TradingState.PAUSED: (StateReason.OPERATOR,),
    TradingState.HALTED: (StateReason.DAILY_LOSS,),
    TradingState.KILLED: (StateReason.OPERATOR_KILL,),
}


def a_trading_state(**overrides: Any) -> TradingStateRecord:
    """거래 상태. 기본은 RUNNING이다. 상태와 사유 중 하나만 주면 다른 하나가 맞춰진다.

    정지와 개장 대기에는 돌아갈 상태(`prev_state`)가 남는다.
    """
    severity = list(TradingState)
    implied = [REASON_RULES[StateReason(reason)].state for reason in overrides.get("reasons", ())]
    usual = max(implied, key=severity.index, default=TradingState.RUNNING)
    state = TradingState(overrides.get("state", usual))
    waits_for_open = tuple(overrides.get("reasons", ())) == (StateReason.MARKET_NOT_OPEN,)
    resumes = state is TradingState.HALTED or waits_for_open
    return _build(
        TradingStateRecord,
        overrides,
        state=state,
        reasons=_STATE_REASONS[state],
        prev_state=TradingState.RUNNING if resumes else None,
        changed_at=_NOW,
        changed_by=_OPERATOR,
        version=1,
    )


def _job_fields(given: _Given, due_field: str) -> dict[str, Any]:
    day, due = _when(given, due_field)
    job = JobId(given.get("job_id", JobId.INTRADAY_CYCLE))
    return {
        "job_id": job,
        due_field: due,
        "trade_date": day,
        "run_key": ids.job_run_key(job, day, slot_text(due)),
    }


def a_job_slot(**overrides: Any) -> JobSlot:
    """계획의 한 칸. 실행 키는 작업·거래일·예정 시각에서 만든다."""
    return _build(JobSlot, overrides, **_job_fields(overrides, "due"))


def a_job_run(**overrides: Any) -> JobRun:
    """실행 중인 일정 작업. `status`를 주면 끝난 시각과 건너뜀·오류 사유가 찬다.

    중단된 실행(`INTERRUPTED`)은 다음 시작이 닫으므로 걸린 시간을 모른다.
    """
    fields = _job_fields(overrides, "scheduled_for")
    started = overrides.get("started_at", fields["scheduled_for"])
    status = JobRunStatus(overrides.get("status", JobRunStatus.RUNNING))
    ended = status is not JobRunStatus.RUNNING
    timed = ended and status is not JobRunStatus.INTERRUPTED
    failed = status is JobRunStatus.ERROR
    return _build(
        JobRun,
        overrides,
        **fields,
        trigger=JobTrigger.SCHEDULE,
        status=status,
        skip_reason="closed_day" if status is JobRunStatus.SKIPPED else None,
        started_at=started,
        finished_at=started + _SECOND if ended else None,
        duration_ms=1_000 if timed else None,
        error_type="RuntimeError" if failed else None,
        error_message="시험 오류" if failed else None,
    )


def _message_fields(given: _Given) -> dict[str, Any]:
    edits = given.get("op") == NotificationOp.EDIT or given.get("edit_of_id") is not None
    return {
        "kind": "test",
        "priority": 5,
        "dedupe_key": "test:1",
        "text_html": "시험 알림",
        "op": NotificationOp.EDIT if edits else NotificationOp.SEND,
        "edit_of_id": 1 if edits else None,
    }


def a_notification_draft(**overrides: Any) -> NotificationDraft:
    """알림 대상 채팅 전부에 보낼 초안. `op=EDIT`이면 1번 알림을 고친다."""
    return _build(NotificationDraft, overrides, **_message_fields(overrides))


def a_notification(**overrides: Any) -> Notification:
    """보내기를 기다리는 알림 행. `status`를 주면 시도 수·전송 시각·사유가 찬다.

    시도 수는 결과를 적을 때 오른다. 보내는 중(`SENDING`)인 첫 시도는 아직 0이다.
    """
    status = NotificationStatus(overrides.get("status", NotificationStatus.PENDING))
    created = overrides.get("created_at", _NOW)
    sent = status is NotificationStatus.SENT
    failed = status is NotificationStatus.FAILED
    dropped = status is NotificationStatus.DROPPED
    return _build(
        Notification,
        overrides,
        **_message_fields(overrides),
        id=1,
        chat_id=1001,
        status=status,
        attempts=1 if sent or failed else 0,
        created_at=created,
        sent_at=created + _SECOND if sent else None,
        telegram_message_id=501 if sent else None,
        last_error="시험 오류" if failed else None,
        drop_reason="rejected" if failed else "expired" if dropped else None,
    )


def a_heartbeat(**overrides: Any) -> Heartbeat:
    """정상인 trader의 heartbeat. `process`를 주면 그 프로세스의 행이 된다."""
    process = ProcessKind(overrides.get("process", ProcessKind.TRADER))
    scaled = overrides.get("clock_kind") == ClockKind.SCALED
    return _build(
        Heartbeat,
        overrides,
        component=process.value,
        process=process,
        instance_id=_INSTANCE,
        status=ComponentStatus.OK,
        seq=1,
        started_at=kst(D0, DAY_START),
        wall_at=_NOW,
        clock_now=_NOW,
        clock_kind=ClockKind.SYSTEM,
        clock_speed=Decimal(60) if scaled else None,
    )


def an_auth_session(**overrides: Any) -> AuthSession:
    """명령을 내린 운영자의 로그인 세션. 만료는 로그인 시각에서 기본 수명만큼 뒤다(api.md 7.1절)."""
    created = overrides.get("created_at", _NOW)
    return _build(
        AuthSession,
        overrides,
        sid="0" * 63 + "1",  # 원문이 아니라 해시(16진수 64자)다
        username=_USERNAME,
        created_at=created,
        expires_at=created + timedelta(hours=12),
        ip="127.0.0.1",
        user_agent="test-agent",
    )

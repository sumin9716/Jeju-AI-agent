"""요율 일정과 비용 추정(marketdata.md 3.4절, 6.1절)."""

import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import cast

import pytest

from kiwoom_agent.core.clock import Clock
from kiwoom_agent.core.enums import (
    ConfigWarningCode,
    InstrumentClass,
    KiwoomEnv,
    Market,
    RateConfidence,
    RateSource,
    Rounding,
    Side,
)
from kiwoom_agent.core.errors import ContractError, LedgerUnavailableError
from kiwoom_agent.core.events import ConfigWarning, NewEvent
from kiwoom_agent.core.models_market import CostEstimate, FeeRate, FillCosts, Instrument, TaxRate
from kiwoom_agent.core.ports_repos import DatabasePort, ReferenceRepo, Tx
from kiwoom_agent.market.costs import CostService, select_fee, select_tax
from kiwoom_agent.testkit.dates import D0, D_LATE_OPEN, D_NEXT, kst
from kiwoom_agent.testkit.virtual import virtual

KOSPI, KOSDAQ = Market.KOSPI, Market.KOSDAQ
STOCK, ETF, ETN = InstrumentClass.STOCK, InstrumentClass.ETF, InstrumentClass.ETN
MOCK, PROD = KiwoomEnv.MOCK, KiwoomEnv.PROD
BUY, SELL = Side.BUY, Side.SELL
SEED, CALIBRATED, OPERATOR = RateSource.SEED, RateSource.CALIBRATED, RateSource.OPERATOR
EXPIRED, RECALL = RateConfidence.EXPIRED, RateConfidence.RECALL
MEASURED, VERIFIED = RateConfidence.MEASURED, RateConfidence.VERIFIED

NEW_YEAR = date(2026, 1, 1)
JUNE = date(2026, 6, 1)
YEAR_END = date(2026, 12, 31)
YESTERDAY = D0 - timedelta(days=1)

SAMSUNG = "005930"  # 코스피 주식
KODEX = "069500"  # 코스피 ETF
ECOPRO = "086520"  # 코스닥 주식
SPREAD = Decimal("14.2959")  # 69,900 / 70,000

# --------------------------------------------------------------------------- 도구


def _fee(
    rate: str = "0.0035",
    *,
    env: KiwoomEnv = MOCK,
    instrument_class: InstrumentClass = STOCK,
    side: Side | None = None,
    start: date = NEW_YEAR,
    end: date | None = None,
    source: RateSource = SEED,
    confidence: RateConfidence = RECALL,
    rounding: Rounding = Rounding.FLOOR,
    min_fee_krw: int = 0,
) -> FeeRate:
    return FeeRate(
        env=env,
        instrument_class=instrument_class,
        side=side,
        rate=Decimal(rate),
        rounding=rounding,
        round_unit=10,
        min_fee_krw=min_fee_krw,
        effective_from=start,
        effective_to=end,
        source=source,
        confidence=confidence,
    )


def _tax(
    rate: str = "0.0020",
    *,
    env: KiwoomEnv = MOCK,
    market: Market = KOSPI,
    instrument_class: InstrumentClass = STOCK,
    start: date = NEW_YEAR,
    end: date = YEAR_END,
    confidence: RateConfidence = VERIFIED,
    round_unit: int = 1,
) -> TaxRate:
    return TaxRate(
        env=env,
        market=market,
        instrument_class=instrument_class,
        rate=Decimal(rate),
        round_unit=round_unit,
        effective_from=start,
        effective_to=end,
        source=SEED,
        confidence=confidence,
    )


def _instrument(symbol: str, instrument_class: InstrumentClass) -> Instrument:
    return Instrument(
        symbol=symbol,
        name="시험 종목",
        market=KOSDAQ if symbol == ECOPRO else KOSPI,
        instrument_class=instrument_class,
        tradable=True,
        prev_close=70_000,
        upper_limit=91_000,
        lower_limit=49_000,
        as_of=D0,
    )


# 시드와 같은 요율.
FEES = (
    _fee(),
    _fee(instrument_class=ETF),
    _fee("0.00015", env=PROD),
    _fee("0.00015", env=PROD, instrument_class=ETF),
)
TAXES = (
    _tax(),
    _tax("0", instrument_class=ETF, confidence=RECALL),
    _tax(env=PROD),
    _tax("0", env=PROD, instrument_class=ETF, confidence=RECALL),
)


class MemReference:
    """요율과 종목만 있는 메모리 저장소. 무엇을 몇 번 읽었는지 센다."""

    def __init__(self, fees: Iterable[FeeRate], taxes: Iterable[TaxRate]) -> None:
        self.fees = tuple(fees)
        self.taxes = tuple(taxes)
        self.instruments = {SAMSUNG: STOCK, KODEX: ETF, ECOPRO: STOCK}
        self.reads: Counter[str] = Counter()
        self.broken = False
        self.gate = asyncio.Event()  # 닫으면 종목 조회가 이미 읽은 값을 들고 기다린다
        self.gate.set()

    async def fee_rows(self, env: KiwoomEnv) -> tuple[FeeRate, ...]:
        self.reads["fee_rows"] += 1
        return tuple(row for row in self.fees if row.env == env)

    async def tax_rows(self, env: KiwoomEnv) -> tuple[TaxRate, ...]:
        self.reads["tax_rows"] += 1
        if self.broken:  # 수수료는 이미 읽은 뒤다
            raise LedgerUnavailableError
        return tuple(row for row in self.taxes if row.env == env)

    async def instrument(self, symbol: str) -> Instrument | None:
        self.reads["instrument"] += 1
        found = self.instruments.get(symbol)
        await self.gate.wait()
        return None if found is None else _instrument(symbol, found)


class MemDb:
    """`fn`을 바로 부르는 쓰기 입구. 원장처럼, 쓰고 있는 태스크가 다시 부르면 거부한다."""

    def __init__(self) -> None:
        self.broken = False
        self.gate = asyncio.Event()  # 닫으면 쓰기가 여기서 기다린다
        self.gate.set()
        self.writer: asyncio.Task[object] | None = None

    async def write[T](self, fn: Callable[[Tx], Awaitable[T]]) -> T:
        if self.writer is asyncio.current_task():
            raise ContractError("쓰기 트랜잭션 안에서 다시 쓸 수 없다")
        await self.gate.wait()
        if self.broken:
            raise LedgerUnavailableError
        self.writer = asyncio.current_task()
        try:
            return await fn(cast(Tx, object()))
        finally:
            self.writer = None


class MemEvents:
    def __init__(self) -> None:
        self.appended: list[NewEvent] = []

    async def append(self, tx: Tx, event: NewEvent) -> int:
        self.appended.append(event)
        return len(self.appended)

    @property
    def details(self) -> list[str | None]:
        """남은 경고의 `detail`. 경고가 아닌 이벤트가 있으면 여기서 실패한다."""
        payloads = [event.payload for event in self.appended]
        assert all(isinstance(payload, ConfigWarning) for payload in payloads)
        return [cast(ConfigWarning, payload).detail for payload in payloads]


class Rig:
    """`CostService`와 그 둘레의 가짜."""

    def __init__(
        self,
        clock: Clock,
        *,
        env: KiwoomEnv = MOCK,
        fees: Iterable[FeeRate] = FEES,
        taxes: Iterable[TaxRate] = TAXES,
    ) -> None:
        self.reference = MemReference(fees, taxes)
        self.db = MemDb()
        self.events = MemEvents()
        self.costs = CostService(
            cast(ReferenceRepo, self.reference),
            env=env,
            slippage_est_bps=5,
            db=cast(DatabasePort, self.db),
            events=self.events,
            clock=clock,
        )


# --------------------------------------------------------------------------- 행 고르기


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param([_fee()], 0, id="only_one"),
        pytest.param([_fee(start=D_NEXT), _fee()], 1, id="not_started"),
        pytest.param([_fee(start=JUNE, end=YESTERDAY), _fee()], 1, id="ended"),
        pytest.param([_fee(start=D0, end=D0), _fee()], 0, id="both_ends_included"),
        pytest.param([_fee(start=NEW_YEAR), _fee(start=JUNE)], 1, id="later_start"),
        pytest.param([_fee(side=SELL, source=OPERATOR), _fee(start=JUNE)], 1, id="start_first"),
        pytest.param([_fee(side=SELL), _fee(source=OPERATOR)], 0, id="then_the_side"),
        pytest.param([_fee(source=OPERATOR), _fee(source=CALIBRATED)], 0, id="operator"),
        pytest.param([_fee(source=CALIBRATED), _fee(source=SEED)], 0, id="calibrated"),
        pytest.param([_fee(start=JUNE, side=BUY), _fee()], 1, id="other_side"),
        pytest.param([_fee(start=JUNE, instrument_class=ETF), _fee()], 1, id="other_class"),
    ],
)
def test_select_fee_table(rows: list[FeeRate], expected: int) -> None:
    """D0의 매도 수수료. 행의 순서는 상관없다."""
    assert select_fee(rows, STOCK, SELL, D0) is rows[expected]
    assert select_fee(rows[::-1], STOCK, SELL, D0) is rows[expected]


def test_select_fee_takes_the_last_of_equals() -> None:
    rows = [_fee("0.0035"), _fee("0.0033"), _fee("0.0034")]
    assert select_fee(rows, STOCK, SELL, D0) is rows[-1]


def test_calibrated_wins_from_its_effective_date() -> None:
    seed, measured = _fee(), _fee("0.0033", source=CALIBRATED, confidence=MEASURED, start=D0)
    found = [select_fee([seed, measured], STOCK, BUY, day) for day in (YESTERDAY, D0, D_NEXT)]
    assert found == [seed, measured, measured]


def test_select_tax_table() -> None:
    last_year = _tax("0.0015", start=date(2025, 1, 1), end=date(2025, 12, 31))
    this_year = _tax("0.0020")
    kosdaq = _tax("0.0021", market=KOSDAQ)
    etf = _tax("0", instrument_class=ETF)
    corrected = _tax("0.0018", start=D0)  # 겹치면 늦게 시작한 행
    rows = [this_year, last_year, corrected, kosdaq, etf]
    for market, instrument_class, day, expected in (
        (KOSPI, STOCK, date(2025, 12, 31), last_year),
        (KOSPI, STOCK, NEW_YEAR, this_year),
        (KOSPI, STOCK, YESTERDAY, this_year),
        (KOSPI, STOCK, D0, corrected),
        (KOSPI, STOCK, YEAR_END, corrected),
        (KOSDAQ, STOCK, D0, kosdaq),
        (KOSPI, ETF, D0, etf),
    ):
        assert select_tax(rows, market, instrument_class, day) is expected
        assert select_tax(rows[::-1], market, instrument_class, day) is expected


@pytest.mark.parametrize("day", [date(2025, 1, 2), D_LATE_OPEN], ids=["before", "after"])
def test_expired_uses_highest_rate(day: date) -> None:
    """유효한 행이 없으면 아는 것 가운데 가장 비싼 율. 비용을 낮게 보면 안 된다."""
    fees = [
        _fee("0.0030", end=JUNE),
        _fee("0.0036", end=JUNE, side=SELL),
        _fee("0.0040", end=JUNE, side=BUY),  # 반대 방향의 율은 상관없다
        _fee("0.0035", start=JUNE, end=YEAR_END),
    ]
    fee = select_fee(fees, STOCK, SELL, day)
    assert fee == fees[1].model_copy(update={"confidence": EXPIRED})
    assert fees[1].confidence is RECALL

    taxes = [_tax("0.0018", end=JUNE), _tax("0.0020"), _tax("0.0019", start=JUNE)]
    tax = select_tax(taxes, KOSPI, STOCK, day)
    assert tax == taxes[1].model_copy(update={"confidence": EXPIRED})
    assert taxes[1].confidence is VERIFIED


@virtual
async def test_none_when_no_rows(clock: Clock) -> None:
    assert select_fee([], STOCK, BUY, D0) is None
    assert select_fee([_fee(instrument_class=ETF), _fee(side=SELL)], STOCK, BUY, D0) is None
    assert select_tax([], KOSPI, STOCK, D0) is None
    assert select_tax([_tax(market=KOSDAQ), _tax(instrument_class=ETF)], KOSPI, STOCK, D0) is None

    # 다른 종목군의 행이 있어도 그 종목군은 모르는 것이다.
    rig = Rig(clock, taxes=[_tax(instrument_class=ETF)])
    assert await rig.costs.rates(KOSPI, STOCK, D0) is None
    assert await rig.costs.rates(KOSPI, ETF, D0) is not None


@pytest.mark.parametrize(
    ("fees", "taxes", "warned"),
    [
        pytest.param([_fee(side=SELL)], [_tax()], ["buy_fee"], id="buy_fee"),
        pytest.param([_fee(side=BUY)], [_tax()], ["sell_fee"], id="sell_fee"),
        pytest.param([_fee()], [], ["sell_tax"], id="sell_tax"),
        pytest.param([], [], ["buy_fee", "sell_tax"], id="everything"),  # 두 수수료는 같은 코드다
    ],
)
@virtual
async def test_none_when_any_component_is_unknown(
    fees: list[FeeRate], taxes: list[TaxRate], warned: list[str], clock: Clock
) -> None:
    """하나라도 모르면 그 종목군의 비용은 모르는 것이다. 0으로 치지 않는다."""
    rig = Rig(clock, fees=fees, taxes=taxes)
    assert await rig.costs.rates(KOSPI, STOCK, D0) is None
    assert await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D0) is None
    for side in Side:
        assert await rig.costs.estimate_fill_costs(SAMSUNG, side, 7_000_000, D0) is None
    assert rig.events.details == [f"mock KOSPI/STOCK 2026-12-23 {name} none" for name in warned]


# --------------------------------------------------------------------------- 요율


@pytest.mark.parametrize(
    ("buy", "sell", "tax", "weakest"),
    [
        (VERIFIED, VERIFIED, VERIFIED, VERIFIED),
        (MEASURED, VERIFIED, VERIFIED, MEASURED),
        (MEASURED, RECALL, VERIFIED, RECALL),
        (MEASURED, VERIFIED, RECALL, RECALL),
        (RECALL, MEASURED, EXPIRED, EXPIRED),
    ],
)
@virtual
async def test_rates_confidence_is_weakest(
    buy: RateConfidence,
    sell: RateConfidence,
    tax: RateConfidence,
    weakest: RateConfidence,
    clock: Clock,
) -> None:
    fees = [
        _fee("0.0031", side=BUY, confidence=buy),
        _fee("0.0032", side=SELL, confidence=sell),
    ]
    sell_tax = _tax(end=YESTERDAY) if tax is EXPIRED else _tax(confidence=tax)
    rates = await Rig(clock, fees=fees, taxes=[sell_tax]).costs.rates(KOSPI, STOCK, D0)
    assert rates is not None
    assert (rates.buy_fee, rates.sell_fee) == tuple(fees)
    assert rates.sell_tax == sell_tax.model_copy(update={"confidence": tax})
    assert rates.confidence is weakest


# --------------------------------------------------------------------------- 비용


@pytest.mark.parametrize(
    ("env", "symbol", "spread_bps", "round_trip_pct"),
    [
        (MOCK, SAMSUNG, SPREAD, "1.1430"),
        (MOCK, KODEX, SPREAD, "0.9430"),
        (PROD, SAMSUNG, SPREAD, "0.4730"),
        (MOCK, SAMSUNG, Decimal(0), "1.0000"),
    ],
)
@virtual
async def test_round_trip_golden(
    env: KiwoomEnv, symbol: str, spread_bps: Decimal, round_trip_pct: str, clock: Clock
) -> None:
    rig = Rig(clock, env=env)
    fee = Decimal("0.0035") if env is MOCK else Decimal("0.00015")
    assert await rig.costs.round_trip_cost(symbol, spread_bps, D0) == CostEstimate(
        buy_fee_rate=fee,
        sell_fee_rate=fee,
        sell_tax_rate=Decimal("0.0020") if symbol == SAMSUNG else Decimal(0),
        spread_bps=spread_bps,
        slippage_bps=5,
        round_trip_pct=Decimal(round_trip_pct),
        confidence=RECALL,
    )
    assert rig.events.appended == []


@pytest.mark.parametrize(
    ("symbol", "tax", "round_trip_pct", "tax_krw"),
    [(SAMSUNG, "0.0020", "1.1030", 14_200), (ECOPRO, "0.0018", "1.0830", 12_780)],
    ids=["kospi", "kosdaq"],
)
@virtual
async def test_each_rate_is_charged_once(
    symbol: str, tax: str, round_trip_pct: str, tax_krw: int, clock: Clock
) -> None:
    """보정 뒤에는 매수와 매도의 율이 다르다. 세율은 그 종목이 속한 시장의 것이다."""
    fees = [_fee("0.0030", side=BUY, confidence=MEASURED), _fee("0.0036", side=SELL)]
    costs = Rig(clock, fees=fees, taxes=[_tax("0.0020"), _tax("0.0018", market=KOSDAQ)]).costs
    assert await costs.round_trip_cost(symbol, SPREAD, D0) == CostEstimate(
        buy_fee_rate=Decimal("0.0030"),
        sell_fee_rate=Decimal("0.0036"),
        sell_tax_rate=Decimal(tax),
        spread_bps=SPREAD,
        slippage_bps=5,
        round_trip_pct=Decimal(round_trip_pct),
        confidence=RECALL,
    )
    bought = await costs.estimate_fill_costs(symbol, BUY, 7_000_000, D0)
    assert bought == FillCosts(fee_krw=21_000, tax_krw=0)
    sold = await costs.estimate_fill_costs(symbol, SELL, 7_100_000, D0)
    assert sold == FillCosts(fee_krw=25_560, tax_krw=tax_krw)


@pytest.mark.parametrize(
    ("env", "symbol", "side", "amount_krw", "fee_krw", "tax_krw"),
    [
        (MOCK, SAMSUNG, BUY, 7_000_000, 24_500, 0),
        (MOCK, SAMSUNG, SELL, 7_100_000, 24_850, 14_200),
        (PROD, SAMSUNG, BUY, 7_000_000, 1_050, 0),
        (PROD, SAMSUNG, SELL, 7_100_000, 1_060, 14_200),  # 1,065원의 10원 미만을 버린다
        (MOCK, SAMSUNG, SELL, 70_123, 240, 140),  # 245.43원과 140.24원
        (MOCK, KODEX, SELL, 7_100_000, 24_850, 0),
        (MOCK, SAMSUNG, SELL, 0, 0, 0),
    ],
)
@virtual
async def test_fill_costs_golden_rounding(
    env: KiwoomEnv,
    symbol: str,
    side: Side,
    amount_krw: int,
    fee_krw: int,
    tax_krw: int,
    clock: Clock,
) -> None:
    costs = Rig(clock, env=env).costs
    found = await costs.estimate_fill_costs(symbol, side, amount_krw, D0)
    assert found == FillCosts(fee_krw=fee_krw, tax_krw=tax_krw, estimated=True)


@virtual
async def test_fill_costs_use_the_row_of_the_side(clock: Clock) -> None:
    """수수료는 그 방향의 행으로 매기고, 최소 수수료는 체결이 있을 때만 붙는다."""
    fees = [_fee("0.0035", side=BUY, min_fee_krw=1_000), _fee("0.0010", side=SELL)]
    costs = Rig(clock, fees=fees).costs
    found = [
        await costs.estimate_fill_costs(SAMSUNG, side, amount_krw, D0)
        for side, amount_krw in ((BUY, 70_000), (BUY, 0), (BUY, 700_000), (SELL, 70_000))
    ]
    assert [row and (row.fee_krw, row.tax_krw) for row in found] == [
        (1_000, 0),
        (0, 0),
        (2_450, 0),
        (70, 140),
    ]


@pytest.mark.parametrize(
    ("rounding", "fees_krw"),
    [
        (Rounding.FLOOR, (240, 240)),
        (Rounding.ROUND, (250, 240)),
        (Rounding.CEIL, (250, 250)),
    ],
)
@virtual
async def test_fill_costs_round_as_the_row_says(
    rounding: Rounding, fees_krw: tuple[int, int], clock: Clock
) -> None:
    """수수료는 행이 정한 방향으로, 세금은 언제나 버림이다. 단위는 둘 다 그 행의 것이다."""
    costs = Rig(clock, fees=[_fee(rounding=rounding)], taxes=[_tax(round_unit=10)]).costs
    found = [  # 245.43원과 241.5원의 수수료, 159.98원의 세금
        await costs.estimate_fill_costs(SAMSUNG, side, amount_krw, D0)
        for side, amount_krw in ((BUY, 70_123), (BUY, 69_000), (SELL, 79_990))
    ]
    assert [row and row.fee_krw for row in found[:2]] == list(fees_krw)
    assert [row and row.tax_krw for row in found] == [0, 0, 150]


@virtual
async def test_unknown_symbol_none(clock: Clock) -> None:
    rig = Rig(clock)
    for _ in range(2):
        assert await rig.costs.round_trip_cost("000660", SPREAD, D0) is None
        assert await rig.costs.estimate_fill_costs("000660", BUY, 7_000_000, D0) is None
    assert rig.events.appended == []

    # 모른다는 것을 기억해 두지 않는다. 유니버스가 채워지면 바로 답한다.
    rig.reference.instruments["000660"] = STOCK
    assert await rig.costs.round_trip_cost("000660", SPREAD, D0) is not None


@virtual
async def test_negative_inputs_value_error(clock: Clock) -> None:
    rig = Rig(clock)
    with pytest.raises(ValueError, match="스프레드"):
        await rig.costs.round_trip_cost(SAMSUNG, Decimal("-0.0001"), D0)
    with pytest.raises(ValueError, match="체결 금액"):
        await rig.costs.estimate_fill_costs(SAMSUNG, SELL, -1, D0)
    assert not rig.reference.reads


# --------------------------------------------------------------------------- 경고(F24)


@virtual(start=kst(D_LATE_OPEN, "08:20"))
async def test_warning_once_per_day_per_code(clock: Clock) -> None:
    rig = Rig(clock)
    for _ in range(2):
        rates = await rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN)
        assert rates is not None
        assert rates.sell_tax == TAXES[0].model_copy(update={"confidence": EXPIRED})
        assert rates.confidence is EXPIRED
    # 종목군이나 묻는 거래일이 달라도 코드가 같으면 오늘은 이미 알렸다.
    tomorrow = D_LATE_OPEN + timedelta(days=1)
    await rig.costs.rates(KOSPI, ETF, D_LATE_OPEN)
    await rig.costs.rates(KOSPI, STOCK, tomorrow)

    (event,) = rig.events.appended
    assert event == NewEvent(
        payload=ConfigWarning(
            code=ConfigWarningCode.TAX_SCHEDULE_MISSING,
            detail="mock KOSPI/STOCK 2027-01-04 sell_tax expired",
        ),
        summary_ko="요율 일정에 유효한 행이 없다",
        trade_date=D_LATE_OPEN,
    )

    # 수수료까지 끝나면 다른 코드로 한 번 더. 매수와 매도는 같은 코드다.
    rig.reference.fees = (_fee(end=YEAR_END),)
    await rig.costs.reload()
    await rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN)
    assert rig.events.details[1:] == ["mock KOSPI/STOCK 2027-01-04 buy_fee expired"]
    assert cast(ConfigWarning, rig.events.appended[1].payload).code is (
        ConfigWarningCode.FEE_SCHEDULE_EXPIRING
    )

    # 날이 바뀌면(KST) 다시 한 번씩.
    await clock.sleep_until(kst(D_LATE_OPEN, "23:59:59"))
    await rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN)
    assert len(rig.events.appended) == 2
    await clock.sleep_until(kst(tomorrow, "00:00"))
    for _ in range(2):
        await rig.costs.rates(KOSPI, STOCK, tomorrow)
    assert rig.events.details[2:] == [
        "mock KOSPI/STOCK 2027-01-05 buy_fee expired",
        "mock KOSPI/STOCK 2027-01-05 sell_tax expired",
    ]


@pytest.mark.parametrize(("ended", "component"), [(BUY, "buy_fee"), (SELL, "sell_fee")])
@virtual
async def test_warning_names_the_side_that_ended(ended: Side, component: str, clock: Clock) -> None:
    fees = [_fee(side=side, end=YESTERDAY if side is ended else None) for side in (BUY, SELL)]
    rig = Rig(clock, fees=fees)
    rates = await rig.costs.rates(KOSPI, STOCK, D0)
    assert rates is not None
    found = {BUY: rates.buy_fee.confidence, SELL: rates.sell_fee.confidence}
    assert found == {BUY: RECALL, SELL: RECALL} | {ended: EXPIRED}
    assert rig.events.details == [f"mock KOSPI/STOCK 2026-12-23 {component} expired"]


@virtual
async def test_warning_is_about_the_day_asked(clock: Clock) -> None:
    """오늘(D0) 다른 거래일의 비용을 물으면 경고도 그 거래일의 것이다."""
    rig = Rig(clock)
    await rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN)
    (event,) = rig.events.appended
    assert event.trade_date == D_LATE_OPEN
    assert rig.events.details == ["mock KOSPI/STOCK 2027-01-04 sell_tax expired"]


@virtual(start=kst(D_LATE_OPEN, "08:20"))
async def test_lookup_inside_a_write_is_not_hidden(clock: Clock) -> None:
    """쓰기 트랜잭션 안에서 부른 것은 버그라 드러난다. 경고는 바깥에서 부른 다음 조회가 남긴다."""
    rig = Rig(clock)
    with pytest.raises(ContractError):
        await rig.db.write(lambda _: rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN))
    assert rig.events.appended == []
    assert await rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN) is not None
    assert rig.events.details == ["mock KOSPI/STOCK 2027-01-04 sell_tax expired"]


@virtual(start=kst(D_LATE_OPEN, "08:20"))
async def test_concurrent_lookups_warn_once(clock: Clock) -> None:
    rig = Rig(clock)
    rig.db.gate.clear()
    async with asyncio.TaskGroup() as group:
        for _ in range(5):
            group.create_task(rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN))
        await clock.sleep(0.01)
        rig.db.gate.set()
    assert len(rig.events.appended) == 1


@virtual(start=kst(D_LATE_OPEN, "08:20"))
async def test_warning_storage_error_keeps_result(
    clock: Clock, log_records: list[logging.LogRecord]
) -> None:
    rig = Rig(clock)
    rig.db.broken = True
    estimate = await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D_LATE_OPEN)
    assert estimate is not None
    assert estimate.round_trip_pct == Decimal("1.1430")
    assert estimate.confidence is EXPIRED
    (record,) = log_records
    assert record.levelno == logging.WARNING
    assert vars(record)["event"] == "cost_warning_not_written"

    # 남기지 못한 경고는 다음 조회가 남긴다.
    rig.db.broken = False
    assert await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D_LATE_OPEN) == estimate
    assert rig.events.details == ["mock KOSPI/STOCK 2027-01-04 sell_tax expired"]


@virtual(start=kst(D_LATE_OPEN, "08:20"))
async def test_cancelled_warning_is_written_by_the_next_lookup(clock: Clock) -> None:
    rig = Rig(clock)
    rig.db.gate.clear()
    lookup = asyncio.create_task(rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN))
    await clock.sleep(0.01)
    lookup.cancel()
    with pytest.raises(asyncio.CancelledError):
        await lookup
    assert rig.events.appended == []

    rig.db.gate.set()
    await rig.costs.rates(KOSPI, STOCK, D_LATE_OPEN)
    assert len(rig.events.appended) == 1


# --------------------------------------------------------------------------- 적재


@virtual
async def test_lazy_load_and_reload(clock: Clock) -> None:
    rig = Rig(clock)
    reads = rig.reference.reads
    assert not reads  # 만들 때는 읽지 않는다

    before = await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D0)
    assert await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D0) == before
    await rig.costs.estimate_fill_costs(SAMSUNG, BUY, 7_000_000, D0)
    assert reads == {"fee_rows": 1, "tax_rows": 1, "instrument": 1}

    # 일정도 종목군도 `reload`해야 바뀐다. 실패한 `reload`는 아무것도 바꾸지 않는다.
    rig.reference.fees = (_fee("0.0010"), _fee("0.0010", instrument_class=ETF))
    rig.reference.instruments[SAMSUNG] = ETF
    assert await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D0) == before
    rig.reference.broken = True
    with pytest.raises(LedgerUnavailableError):
        await rig.costs.reload()
    assert await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D0) == before

    rig.reference.broken = False
    await rig.costs.reload()
    after = await rig.costs.round_trip_cost(SAMSUNG, SPREAD, D0)
    assert after is not None
    assert (after.buy_fee_rate, after.sell_tax_rate) == (Decimal("0.0010"), Decimal(0))


@virtual
async def test_lookup_across_reload_leaves_nothing_stale(clock: Clock) -> None:
    """종목군을 읽는 사이에 `reload`가 끝나면 그 전에 읽은 종목군은 기억하지 않는다."""
    rig = Rig(clock)
    rig.reference.gate.clear()
    lookup = asyncio.create_task(rig.costs.estimate_fill_costs(SAMSUNG, SELL, 7_100_000, D0))
    await clock.sleep(0.01)
    rig.reference.instruments[SAMSUNG] = ETF
    await rig.costs.reload()
    rig.reference.gate.set()

    assert await lookup == FillCosts(fee_krw=24_850, tax_krw=14_200)
    again = await rig.costs.estimate_fill_costs(SAMSUNG, SELL, 7_100_000, D0)
    assert again == FillCosts(fee_krw=24_850, tax_krw=0)


@virtual
async def test_first_load_failure_is_the_callers(clock: Clock) -> None:
    """요율을 읽지 못한 것과 요율이 없는 것은 다르다. 앞의 것은 예외이고 다음 조회가 다시 읽는다."""
    rig = Rig(clock)
    rig.reference.broken = True
    with pytest.raises(LedgerUnavailableError):
        await rig.costs.rates(KOSPI, STOCK, D0)
    rig.reference.broken = False
    assert await rig.costs.rates(KOSPI, STOCK, D0) is not None

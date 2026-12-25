"""수수료·거래세 일정과 비용 추정(marketdata.md 3.4절).

요율을 모를 때 0으로 가정하지 않는다. 그날 유효한 행이 없으면 아는 행 가운데 가장 높은 율을
`EXPIRED`로 표시해 쓰면서 경고하고, 아는 행이 하나도 없으면 `None`을 돌려준다. 진입을 거절하는
것은 `None`을 받은 호출자다.
"""

import logging
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from typing import Final, NamedTuple

from kiwoom_agent.core import money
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
from kiwoom_agent.core.errors import StorageError
from kiwoom_agent.core.events import ConfigWarning, NewEvent
from kiwoom_agent.core.models_market import ActiveRates, CostEstimate, FeeRate, FillCosts, TaxRate
from kiwoom_agent.core.ports_repos import DatabasePort, ReferenceRepo
from kiwoom_agent.core.ports_services import EventPublisher
from kiwoom_agent.core.timeutil import date_text, trade_date_of

log = logging.getLogger(__name__)

# 같은 날 시작한 같은 방향의 행이 겹칠 때만 쓰는 순위. 사람이 적은 값이 이긴다.
_SOURCE_RANK: Final[Mapping[RateSource, int]] = {
    RateSource.SEED: 0,
    RateSource.CALIBRATED: 1,
    RateSource.OPERATOR: 2,
}
# 약한 것부터.
_CONFIDENCE_ORDER: Final = (
    RateConfidence.EXPIRED,
    RateConfidence.RECALL,
    RateConfidence.MEASURED,
    RateConfidence.VERIFIED,
)


class _Schedule(NamedTuple):
    fees: tuple[FeeRate, ...]
    taxes: tuple[TaxRate, ...]


# --------------------------------------------------------------------------- 그날의 행 고르기


def select_fee(
    rows: Sequence[FeeRate], instrument_class: InstrumentClass, side: Side, day: date
) -> FeeRate | None:
    """그날 그 방향에 쓰는 수수료 행.

    유효한 행 가운데 늦게 시작한 것, 같으면 방향을 지정한 것, 그래도 같으면 `_SOURCE_RANK`가 높은
    것이다. 유효한 행이 없으면 가장 높은 율의 `EXPIRED` 사본, 종목군의 행이 없으면 None.
    """
    known = [
        row for row in rows if row.instrument_class == instrument_class and row.side in (None, side)
    ]
    valid = [row for row in known if _covers(row, day)]
    if not valid:
        return _expired(known)
    # max는 같은 것 가운데 앞의 것을 고르므로 뒤집어서 나중 행이 이기게 한다.
    return max(
        reversed(valid),
        key=lambda row: (row.effective_from, row.side is not None, _SOURCE_RANK[row.source]),
    )


def select_tax(
    rows: Sequence[TaxRate], market: Market, instrument_class: InstrumentClass, day: date
) -> TaxRate | None:
    """그날의 매도 거래세 행. 유효한 행이 없을 때의 규칙은 `select_fee`와 같다."""
    known = [
        row for row in rows if row.market == market and row.instrument_class == instrument_class
    ]
    valid = [row for row in known if _covers(row, day)]
    if not valid:
        return _expired(known)
    return max(reversed(valid), key=lambda row: row.effective_from)


def _covers(row: FeeRate | TaxRate, day: date) -> bool:
    return row.effective_from <= day and (row.effective_to is None or day <= row.effective_to)


def _expired[R: (FeeRate, TaxRate)](known: Sequence[R]) -> R | None:
    if not known:
        return None
    highest = max(known, key=lambda row: row.rate)
    return highest.model_copy(update={"confidence": RateConfidence.EXPIRED})


# --------------------------------------------------------------------------- 서비스


class CostService:
    """`CostPort`의 구현. 일정은 처음 물을 때 읽고, `reload`할 때까지 메모리의 것을 쓴다.

    요율이 없다는 경고를 `db.write`로 남기므로, 쓰기 트랜잭션 안에서 부르면 안 된다.
    """

    def __init__(
        self,
        reference: ReferenceRepo,
        *,
        env: KiwoomEnv,
        slippage_est_bps: int,
        db: DatabasePort,
        events: EventPublisher,
        clock: Clock,
    ) -> None:
        self._reference = reference
        self._env = env
        self._slippage_est_bps = slippage_est_bps
        self._db = db
        self._events = events
        self._clock = clock
        self._schedule: _Schedule | None = None
        self._classes: dict[str, tuple[Market, InstrumentClass]] = {}
        self._warned: set[tuple[ConfigWarningCode, date]] = set()

    async def reload(self) -> None:
        """원장에서 다시 읽는다. 실패하면 이전 일정을 그대로 두고 예외를 올린다."""
        await self._load()
        self._classes = {}

    async def _load(self) -> _Schedule:
        fees = await self._reference.fee_rows(self._env)
        taxes = await self._reference.tax_rows(self._env)
        self._schedule = _Schedule(fees, taxes)
        return self._schedule

    # ----------------------------------------------------------------- 요율

    async def rates(
        self, market: Market, instrument_class: InstrumentClass, trade_date: date
    ) -> ActiveRates | None:
        schedule = self._schedule if self._schedule is not None else await self._load()
        buy = select_fee(schedule.fees, instrument_class, Side.BUY, trade_date)
        sell = select_fee(schedule.fees, instrument_class, Side.SELL, trade_date)
        tax = select_tax(schedule.taxes, market, instrument_class, trade_date)

        where = f"{self._env} {market}/{instrument_class} {date_text(trade_date)}"
        for component, code, row in (
            ("buy_fee", ConfigWarningCode.FEE_SCHEDULE_EXPIRING, buy),
            ("sell_fee", ConfigWarningCode.FEE_SCHEDULE_EXPIRING, sell),
            ("sell_tax", ConfigWarningCode.TAX_SCHEDULE_MISSING, tax),
        ):
            if row is None:
                await self._warn(code, f"{where} {component} none", trade_date)
            elif row.confidence is RateConfidence.EXPIRED:
                await self._warn(code, f"{where} {component} expired", trade_date)

        if buy is None or sell is None or tax is None:
            return None
        weakest = min(
            (buy.confidence, sell.confidence, tax.confidence), key=_CONFIDENCE_ORDER.index
        )
        return ActiveRates(buy_fee=buy, sell_fee=sell, sell_tax=tax, confidence=weakest)

    async def _rates_of(self, symbol: str, trade_date: date) -> ActiveRates | None:
        """종목의 요율. 모르는 종목이면 None."""
        classes = self._classes  # 기다리는 사이 reload가 새 사전으로 바꿔도 거기에는 적지 않는다
        if symbol not in classes:
            instrument = await self._reference.instrument(symbol)
            if instrument is None:
                return None
            classes[symbol] = (instrument.market, instrument.instrument_class)
        market, instrument_class = classes[symbol]
        return await self.rates(market, instrument_class, trade_date)

    # ----------------------------------------------------------------- 비용

    async def round_trip_cost(
        self, symbol: str, spread_bps: Decimal, trade_date: date
    ) -> CostEstimate | None:
        if spread_bps < 0:
            raise ValueError(f"스프레드는 음수일 수 없다: {spread_bps}")
        rates = await self._rates_of(symbol, trade_date)
        if rates is None:
            return None
        charges = rates.buy_fee.rate + rates.sell_fee.rate + rates.sell_tax.rate
        return CostEstimate(
            buy_fee_rate=rates.buy_fee.rate,
            sell_fee_rate=rates.sell_fee.rate,
            sell_tax_rate=rates.sell_tax.rate,
            spread_bps=spread_bps,
            slippage_bps=self._slippage_est_bps,
            round_trip_pct=money.quantize_pct(
                money.rate_to_pct(charges)
                + money.bps_to_pct(spread_bps)
                + 2 * money.bps_to_pct(self._slippage_est_bps)
            ),
            confidence=rates.confidence,
        )

    async def estimate_fill_costs(
        self, symbol: str, side: Side, amount_krw: int, trade_date: date
    ) -> FillCosts | None:
        if amount_krw < 0:
            raise ValueError(f"체결 금액은 음수일 수 없다: {amount_krw}")
        rates = await self._rates_of(symbol, trade_date)
        if rates is None:
            return None
        fee = rates.buy_fee if side == Side.BUY else rates.sell_fee
        fee_krw = money.charge_krw(
            amount_krw,
            fee.rate,
            rounding=fee.rounding,
            round_unit=fee.round_unit,
            min_charge_krw=fee.min_fee_krw,
        )
        tax_krw = 0
        if side == Side.SELL:
            tax = rates.sell_tax
            tax_krw = money.charge_krw(
                amount_krw, tax.rate, rounding=Rounding.FLOOR, round_unit=tax.round_unit
            )
        return FillCosts(fee_krw=fee_krw, tax_krw=tax_krw, estimated=True)

    # ----------------------------------------------------------------- 경고

    async def _warn(self, code: ConfigWarningCode, detail: str, trade_date: date) -> None:
        """코드마다 하루 한 번 이벤트로 남긴다. 남기지 못해도 조회의 결과는 그대로다."""
        today = trade_date_of(self._clock.now())
        key = (code, today)
        if key in self._warned:
            return
        # 쓰는 동안 들어온 다른 조회가 또 내지 않게 먼저 적는다. 지난 날의 것은 더 볼 일이 없다.
        self._warned = {past for past in self._warned if past[1] == today} | {key}
        event = NewEvent(
            payload=ConfigWarning(code=code, detail=detail),
            summary_ko="요율 일정에 유효한 행이 없다",
            trade_date=trade_date,
        )
        written = False
        try:
            await self._db.write(lambda tx: self._events.append(tx, event))
            written = True
        except StorageError:
            log.warning(
                "요율 경고를 남기지 못했다: %s",
                detail,
                extra={"event": "cost_warning_not_written"},
                exc_info=True,
            )
        finally:
            if not written:  # 취소도 여기로 온다. 다음 조회가 다시 시도한다
                self._warned.discard(key)

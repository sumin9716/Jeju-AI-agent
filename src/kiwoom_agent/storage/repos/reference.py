"""기준 데이터의 저장소: 종목, 거래일 캘린더, 수수료·거래세 일정, 유니버스.

storage.md 7.4절. 어느 요율이 그날 유효한지, 없는 연도를 어떻게 볼지는 `market/`이 정한다. 연도 행과
거래세 행은 시드와 `import_reference`만 만들므로 여기에는 쓰는 메서드가 없다.
"""

from collections.abc import Sequence
from datetime import date
from typing import Final

from kiwoom_agent.core.enums import KiwoomEnv, Market
from kiwoom_agent.core.models_market import (
    CalendarYear,
    FeeRate,
    Instrument,
    MarketDay,
    TaxRate,
    WatchlistEntry,
)
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.timeutil import date_text, utc_text
from kiwoom_agent.storage.db import RepoBase, Row
from kiwoom_agent.storage.sqlreg import decode_row, encode_row, register

# --------------------------------------------------------------------------- instruments

_UPSERT_INSTRUMENTS = register(
    "reference.upsert_instruments",
    """
    INSERT INTO instruments
           (symbol, name, market, instrument_class, tradable, flags_json,
            prev_close, upper_limit, lower_limit, as_of, updated_at)
    VALUES (:symbol, :name, :market, :instrument_class, :tradable, :flags_json,
            :prev_close, :upper_limit, :lower_limit, :as_of, :now)
    ON CONFLICT (symbol) DO UPDATE
       SET name = excluded.name, market = excluded.market,
           instrument_class = excluded.instrument_class, tradable = excluded.tradable,
           flags_json = excluded.flags_json, prev_close = excluded.prev_close,
           upper_limit = excluded.upper_limit, lower_limit = excluded.lower_limit,
           as_of = excluded.as_of, updated_at = excluded.updated_at
    """,
)

_INSTRUMENT = register(
    "reference.instrument",
    """
    SELECT symbol, name, market, instrument_class, tradable, flags_json,
           prev_close, upper_limit, lower_limit, as_of, updated_at
      FROM instruments
     WHERE symbol = :symbol
    """,
)

_INSTRUMENTS = register(
    "reference.instruments",
    """
    SELECT symbol, name, market, instrument_class, tradable, flags_json,
           prev_close, upper_limit, lower_limit, as_of, updated_at
      FROM instruments
     WHERE :market IS NULL OR market = :market
     ORDER BY symbol
    """,
    scan_ok=True,
)

# --------------------------------------------------------------------------- 캘린더

_MARKET_DAY = register(
    "reference.market_day",
    """
    SELECT date, year, is_open, kind, open_time, close_time, note, source, updated_at, updated_by
      FROM market_days
     WHERE date = :day
    """,
)

_MARKET_DAYS = register(
    "reference.market_days",
    """
    SELECT date, year, is_open, kind, open_time, close_time, note, source, updated_at, updated_by
      FROM market_days
     WHERE year = :year
     ORDER BY date
    """,
    index="ix_market_days_year",
)

_CALENDAR_YEARS = register(
    "reference.calendar_years",
    """
    SELECT year, status, source, verified_on, updated_at
      FROM market_calendar_years
     ORDER BY year
    """,
    scan_ok=True,
)

_SET_MARKET_DAY = register(
    "reference.set_market_day",
    """
    INSERT INTO market_days
           (date, year, is_open, kind, open_time, close_time, note, source, updated_at, updated_by)
    VALUES (:date, :year, :is_open, :kind, :open_time, :close_time, :note, 'operator', :now, :actor)
    ON CONFLICT (date) DO UPDATE
       SET year = excluded.year, is_open = excluded.is_open, kind = excluded.kind,
           open_time = excluded.open_time, close_time = excluded.close_time,
           note = excluded.note, source = excluded.source,
           updated_at = excluded.updated_at, updated_by = excluded.updated_by
    """,
)

# --------------------------------------------------------------------------- 요율

_FEE_ROWS = register(
    "reference.fee_rows",
    """
    SELECT id, env, instrument_class, side, rate, rounding, round_unit, min_fee_krw,
           effective_from, effective_to, source, confidence, created_at
      FROM fee_schedules
     WHERE env = :env
     ORDER BY effective_from, id
    """,
)

_TAX_ROWS = register(
    "reference.tax_rows",
    """
    SELECT id, env, market, instrument_class, rate, round_unit,
           effective_from, effective_to, source, confidence, created_at
      FROM tax_schedules
     WHERE env = :env
     ORDER BY effective_from, id
    """,
)

_ADD_FEE_ROW = register(
    "reference.add_fee_row",
    """
    INSERT INTO fee_schedules
           (env, instrument_class, side, rate, rounding, round_unit, min_fee_krw,
            effective_from, effective_to, source, confidence, created_at)
    VALUES (:env, :instrument_class, :side, :rate, :rounding, :round_unit, :min_fee_krw,
            :effective_from, :effective_to, :source, :confidence, :now)
    ON CONFLICT DO NOTHING
    """,
)

# --------------------------------------------------------------------------- watchlist_entries

_CLEAR_WATCHLIST = register(
    "reference.replace_watchlist_clear",
    "DELETE FROM watchlist_entries",
    scan_ok=True,
)

_FILL_WATCHLIST = register(
    "reference.replace_watchlist_fill",
    """
    INSERT INTO watchlist_entries (symbol, trade_date, rank, role, adv_krw, note)
    VALUES (:symbol, :trade_date, :rank, :role, :adv_krw, :note)
    """,
)

_WATCHLIST = register(
    "reference.watchlist",
    """
    SELECT symbol, trade_date, rank, role, adv_krw, note
      FROM watchlist_entries
     ORDER BY rank
    """,
    scan_ok=True,
)


# --------------------------------------------------------------------------- 저장소

_DAY_BOOKKEEPING: Final = ("year", "source", "updated_at", "updated_by")


class SqliteReferenceRepo(RepoBase):
    """`ReferenceRepo`의 구현."""

    async def upsert_instruments(self, tx: Tx, rows: Sequence[Instrument]) -> int:
        ledger = self._w(tx)
        extra = {"now": utc_text(ledger.now)}
        return await ledger.run_many(
            _UPSERT_INSTRUMENTS,
            [encode_row(row, json_fields=("flags",), extra=extra) for row in rows],
        )

    async def instrument(self, symbol: str) -> Instrument | None:
        row = await self._r(None).one(_INSTRUMENT, {"symbol": symbol})
        return None if row is None else _instrument(row)

    async def instruments(self, market: Market | None = None) -> tuple[Instrument, ...]:
        rows = await self._r(None).all(_INSTRUMENTS, {"market": market})
        return tuple(_instrument(row) for row in rows)

    async def market_day(self, day: date) -> MarketDay | None:
        row = await self._r(None).one(_MARKET_DAY, {"day": date_text(day)})
        return None if row is None else _market_day(row)

    async def market_days(self, year: int) -> tuple[MarketDay, ...]:
        rows = await self._r(None).all(_MARKET_DAYS, {"year": year})
        return tuple(_market_day(row) for row in rows)

    async def calendar_years(self) -> tuple[CalendarYear, ...]:
        rows = await self._r(None).all(_CALENDAR_YEARS)
        return tuple(decode_row(CalendarYear, row, drop=("updated_at",)) for row in rows)

    async def set_market_day(self, tx: Tx, day: MarketDay, actor: str) -> None:
        """운영자의 캘린더 수정.

        Raises:
            ContractError: 그 연도의 행이 없다. 연도는 캘린더 가져오기로만 생긴다.
        """
        ledger = self._w(tx)
        params = encode_row(
            day, extra={"year": day.date.year, "now": utc_text(ledger.now), "actor": actor}
        )
        await ledger.run(_SET_MARKET_DAY, params)

    async def fee_rows(self, env: KiwoomEnv) -> tuple[FeeRate, ...]:
        rows = await self._r(None).all(_FEE_ROWS, {"env": env})
        return tuple(decode_row(FeeRate, row, drop=("id", "created_at")) for row in rows)

    async def tax_rows(self, env: KiwoomEnv) -> tuple[TaxRate, ...]:
        rows = await self._r(None).all(_TAX_ROWS, {"env": env})
        return tuple(decode_row(TaxRate, row, drop=("id", "created_at")) for row in rows)

    async def add_fee_row(self, tx: Tx, row: FeeRate) -> bool:
        ledger = self._w(tx)
        params = encode_row(row, extra={"now": utc_text(ledger.now)})
        return await ledger.run(_ADD_FEE_ROW, params) == 1

    async def replace_watchlist(self, tx: Tx, rows: Sequence[WatchlistEntry]) -> None:
        """유니버스를 통째로 바꾼다.

        Raises:
            ContractError: 같은 종목이 두 번 있거나 `instruments`에 없는 종목이다. 트랜잭션이
                되돌려져 이전 목록이 남는다.
        """
        ledger = self._w(tx)
        await ledger.run(_CLEAR_WATCHLIST)
        await ledger.run_many(_FILL_WATCHLIST, [encode_row(row) for row in rows])

    async def watchlist(self) -> tuple[WatchlistEntry, ...]:
        rows = await self._r(None).all(_WATCHLIST)
        return tuple(decode_row(WatchlistEntry, row) for row in rows)


def _instrument(row: Row) -> Instrument:
    return decode_row(Instrument, row, json_fields=("flags",), drop=("updated_at",))


def _market_day(row: Row) -> MarketDay:
    return decode_row(MarketDay, row, drop=_DAY_BOOKKEEPING)

"""종목, 거래일 캘린더, 요율 일정, 유니버스의 저장소(storage.md 7.4절, 10.6절)."""

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from kiwoom_agent.core.enums import (
    CalendarYearStatus,
    DayKind,
    InstrumentClass,
    InstrumentFlag,
    KiwoomEnv,
    Market,
    RateConfidence,
    RateSource,
    Rounding,
    Side,
    WatchRole,
)
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.models_market import FeeRate, Instrument, MarketDay, WatchlistEntry
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage.db import Database
from kiwoom_agent.storage.guard import LedgerRole
from kiwoom_agent.storage.migrate import migrate
from kiwoom_agent.storage.repos.reference import SqliteReferenceRepo
from kiwoom_agent.testkit.dates import (
    D0,
    D_HOLIDAY,
    D_LAST,
    D_LATE_OPEN,
    D_NEXT,
    D_NO_CALENDAR,
)
from kiwoom_agent.testkit.db import ledger_rows
from kiwoom_agent.testkit.virtual import VIRTUAL_DEFAULT_START, virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

NOW = VIRTUAL_DEFAULT_START
STAMPS = ("2026-12-22T23:20:00.000000Z", "2026-12-22T23:21:00.000000Z")  # NOW와 그 1분 뒤

# --------------------------------------------------------------------------- 도구


class _Wall:
    """업무 시계와 하루 어긋난 벽시계. 이 저장소가 적는 시각은 전부 업무 시각이어야 한다."""

    def wall_now(self) -> datetime:
        return NOW + timedelta(days=1)

    def wall_monotonic(self) -> float:
        return 0.0


@pytest.fixture
def settings(tmp_path: Path) -> TraderSettings:
    """갓 만든 원장(시드 포함)을 가리키는 설정."""
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    migrate(settings, wall=_Wall(), ids=SystemIdFactory())
    return settings


@asynccontextmanager
async def _ledger(settings: TraderSettings, clock: VirtualClock) -> AsyncIterator[Database]:
    """trader로 연 원장. 열 때 등록된 문장이 모두 스키마와 맞는지도 검사된다."""
    db = Database(
        settings, role=LedgerRole.TRADER, clock=clock, wall=_Wall(), connect=tracked_connect
    )
    await db.open()
    try:
        yield db
    finally:
        await db.close()


SAMSUNG = Instrument(
    symbol="005930",
    name="삼성전자",
    market=Market.KOSPI,
    instrument_class=InstrumentClass.STOCK,
    tradable=True,
    prev_close=70_000,
    upper_limit=91_000,
    lower_limit=49_000,
    as_of=D0,
)
KODEX = Instrument(
    symbol="069500",
    name="KODEX 200",
    market=Market.KOSPI,
    instrument_class=InstrumentClass.ETF,
    tradable=True,
    prev_close=35_125,
    upper_limit=45_660,
    lower_limit=24_590,
    as_of=D0,
)
ECOPRO = Instrument(
    symbol="086520",
    name="에코프로",
    market=Market.KOSDAQ,
    instrument_class=InstrumentClass.STOCK,
    tradable=False,
    flags=(InstrumentFlag.TRADING_HALT, InstrumentFlag.INVESTMENT_WARNING),
    prev_close=None,
    upper_limit=None,
    lower_limit=None,
    as_of=D0,
)

# --------------------------------------------------------------------------- 캘린더


@virtual
async def test_market_day_and_years_from_seed(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    async with _ledger(settings, clock) as db:
        repo = SqliteReferenceRepo(db)
        normal = await repo.market_day(D0)
        assert normal == MarketDay(
            date=D0, is_open=True, kind=DayKind.NORMAL, open_time="09:00", close_time="15:30"
        )
        late = await repo.market_day(D_LATE_OPEN)
        assert late is not None
        assert (late.kind, late.open_time, late.close_time) == (
            DayKind.LATE_OPEN,
            "10:00",
            "15:30",
        )
        holiday = await repo.market_day(D_HOLIDAY)
        assert holiday is not None
        assert (holiday.is_open, holiday.kind, holiday.open_time) == (False, DayKind.HOLIDAY, None)
        assert await repo.market_day(D_NO_CALENDAR) is None

        days = await repo.market_days(2026)
        assert [row.date for row in days] == [
            date(2026, 1, 1) + timedelta(days=count) for count in range(365)
        ]
        assert normal in days
        assert await repo.market_days(D_NO_CALENDAR.year) == ()

        years = await repo.calendar_years()
        assert [(row.year, row.status) for row in years] == [
            (2026, CalendarYearStatus.FINAL),
            (2027, CalendarYearStatus.PROJECTED),
        ]


@virtual
async def test_set_market_day_upsert_and_missing_year(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    with closing(sqlite3.connect(settings.ledger_path)) as raw:  # 행이 빠진 날을 하나 만든다
        raw.execute("DELETE FROM market_days WHERE date = '2026-12-24'")
        raw.commit()

    async with _ledger(settings, clock) as db:
        repo = SqliteReferenceRepo(db)

        async def put(day: MarketDay, actor: str) -> None:
            await db.write(lambda tx: repo.set_market_day(tx, day, actor))

        closed = MarketDay(
            date=D0, is_open=False, kind=DayKind.MANUAL_CLOSED, note="거래소 전산 장애"
        )
        added = MarketDay(
            date=D_NEXT, is_open=True, kind=DayKind.NORMAL, open_time="09:00", close_time="15:30"
        )
        assert await repo.market_day(D_NEXT) is None  # 이웃한 날로 대신하지 않는다
        await put(closed, "telegram:1")
        await put(added, "telegram:1")
        assert await repo.market_day(D0) == closed
        assert await repo.market_day(D_NEXT) == added

        await clock.sleep(60)
        reopened = MarketDay(
            date=D0, is_open=True, kind=DayKind.SPECIAL, open_time="10:00", close_time="16:30"
        )
        await put(reopened, "dashboard:kim")
        assert await repo.market_day(D0) == reopened
        assert len(await repo.market_days(2026)) == 365

        # 날짜 하나로 새 연도가 생기지 않는다.
        with pytest.raises(ContractError):
            await put(added.model_copy(update={"date": D_NO_CALENDAR}), "dashboard:kim")
        assert await repo.market_day(D_NO_CALENDAR) is None
        assert len(await repo.calendar_years()) == 2

    rows = ledger_rows(
        settings.ledger_path,
        "SELECT date, updated_by, updated_at FROM market_days WHERE source = 'operator'"
        " ORDER BY date",
    )
    assert [tuple(row.values()) for row in rows] == [
        ("2026-12-23", "dashboard:kim", STAMPS[1]),
        ("2026-12-24", "telegram:1", STAMPS[0]),
    ]


# --------------------------------------------------------------------------- 종목과 유니버스


@virtual
async def test_instruments_upsert_and_filter(clock: VirtualClock, settings: TraderSettings) -> None:
    async with _ledger(settings, clock) as db:
        repo = SqliteReferenceRepo(db)

        async def upsert(*rows: Instrument) -> int:
            return await db.write(lambda tx: repo.upsert_instruments(tx, rows))

        assert await repo.instruments() == ()
        assert await upsert(ECOPRO, SAMSUNG, KODEX) == 3
        assert await upsert() == 0

        assert await repo.instruments() == (SAMSUNG, KODEX, ECOPRO)  # 종목 코드순
        assert await repo.instruments(Market.KOSPI) == (SAMSUNG, KODEX)
        assert await repo.instruments(Market.KOSDAQ) == (ECOPRO,)
        assert await repo.instrument("086520") == ECOPRO
        assert await repo.instrument("000660") is None

        # 두 번째부터는 모든 값을 덮는다.
        await clock.sleep(60)
        changed = Instrument(
            symbol=SAMSUNG.symbol,
            name="이름이 바뀐 종목",
            market=Market.KOSDAQ,
            instrument_class=InstrumentClass.ETN,
            tradable=False,
            flags=(InstrumentFlag.LIQUIDATION,),
            prev_close=80_000,
            upper_limit=None,
            lower_limit=56_000,
            as_of=D_NEXT,
        )
        assert await upsert(changed) == 1
        assert await repo.instruments() == (changed, KODEX, ECOPRO)

    rows = ledger_rows(settings.ledger_path, "SELECT updated_at FROM instruments ORDER BY symbol")
    assert [row["updated_at"] for row in rows] == [STAMPS[1], STAMPS[0], STAMPS[0]]


@virtual
async def test_replace_watchlist_atomic_and_fk(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    def entry(symbol: str, rank: int, role: WatchRole = WatchRole.TRADE) -> WatchlistEntry:
        return WatchlistEntry(trade_date=D0, symbol=symbol, rank=rank, role=role)

    first = (
        WatchlistEntry(
            trade_date=D0,
            symbol="086520",
            rank=1,
            role=WatchRole.TRADE,
            adv_krw=120_000_000_000,
            note="held",
        ),
        entry("005930", 2, WatchRole.HOLDING),
    )
    async with _ledger(settings, clock) as db:
        repo = SqliteReferenceRepo(db)

        async def replace(*rows: WatchlistEntry) -> None:
            await db.write(lambda tx: repo.replace_watchlist(tx, rows))

        async def build(tx: Tx) -> None:
            await repo.upsert_instruments(tx, [SAMSUNG, KODEX, ECOPRO])
            await repo.replace_watchlist(tx, first[::-1])

        await db.write(build)
        assert await repo.watchlist() == first  # rank순

        # 모르는 종목이나 같은 종목 둘이면 이전 목록이 그대로다. 비운 채로 남지 않는다.
        with pytest.raises(ContractError):
            await replace(entry("005930", 1), entry("000660", 2))
        assert await repo.watchlist() == first
        with pytest.raises(ContractError):
            await replace(entry("005930", 1), entry("005930", 2))
        assert await repo.watchlist() == first

        second = entry("069500", 1, WatchRole.REGIME)

        async def swap(tx: Tx) -> None:
            await repo.replace_watchlist(tx, [second])
            assert await repo.watchlist() == first  # 커밋 전에는 이전 목록만 보인다

        await db.write(swap)
        assert await repo.watchlist() == (second,)

        await replace()
        assert await repo.watchlist() == ()


# --------------------------------------------------------------------------- 요율


@pytest.mark.parametrize(
    ("env", "fee_rate", "tax_until"),
    [
        (KiwoomEnv.SIM, "0.0035", date(2027, 12, 31)),
        (KiwoomEnv.MOCK, "0.0035", date(2026, 12, 31)),
        (KiwoomEnv.PROD, "0.00015", date(2026, 12, 31)),
    ],
)
@virtual
async def test_fee_tax_rows_by_env(
    env: KiwoomEnv,
    fee_rate: str,
    tax_until: date,
    clock: VirtualClock,
    settings: TraderSettings,
) -> None:
    """시드의 요율이 환경마다 따로 온다."""
    async with _ledger(settings, clock) as db:
        repo = SqliteReferenceRepo(db)
        fees = await repo.fee_rows(env)
        taxes = await repo.tax_rows(env)

    assert {row.env for row in fees} == {row.env for row in taxes} == {env}
    assert sorted(row.instrument_class for row in fees) == sorted(InstrumentClass)
    for fee in fees:
        assert (fee.rate, fee.side, fee.round_unit) == (Decimal(fee_rate), None, 10)
        assert (fee.effective_from, fee.effective_to) == (date(2026, 1, 1), None)

    assert len(taxes) == len(Market) * len(InstrumentClass)
    for tax in taxes:
        stock = tax.instrument_class is InstrumentClass.STOCK
        assert tax.rate == (Decimal("0.0020") if stock else Decimal(0))
        assert (tax.effective_from, tax.effective_to) == (date(2026, 1, 1), tax_until)


@virtual
async def test_tax_rows_come_by_start_date(clock: VirtualClock, settings: TraderSettings) -> None:
    """나중에 들어온 지난해의 행이 앞에 온다."""
    with closing(sqlite3.connect(settings.ledger_path)) as raw:  # 세율은 가져오기로만 들어온다
        raw.execute(
            "INSERT INTO tax_schedules (env, market, instrument_class, rate, round_unit,"
            " effective_from, effective_to, source, confidence, created_at)"
            " SELECT env, market, instrument_class, '0.0015', round_unit,"
            " '2025-01-01', '2025-12-31', 'operator', confidence, created_at"
            " FROM tax_schedules WHERE env = 'mock' AND market = 'KOSDAQ'"
            " AND instrument_class = 'STOCK'"
        )
        raw.commit()

    async with _ledger(settings, clock) as db:
        first, *seeded = await SqliteReferenceRepo(db).tax_rows(KiwoomEnv.MOCK)
    assert (first.rate, first.source) == (Decimal("0.0015"), RateSource.OPERATOR)
    assert (first.effective_from, first.effective_to) == (date(2025, 1, 1), date(2025, 12, 31))
    rows = ledger_rows(  # 같은 날 시작한 것끼리는 넣은 순서
        settings.ledger_path,
        "SELECT market, instrument_class FROM tax_schedules"
        " WHERE env = 'mock' AND source = 'seed' ORDER BY id",
    )
    assert len(rows) == len(Market) * len(InstrumentClass)
    assert [(row.market, row.instrument_class) for row in seeded] == [
        tuple(row.values()) for row in rows
    ]


@virtual
async def test_add_fee_row_dedupe(clock: VirtualClock, settings: TraderSettings) -> None:
    measured = FeeRate(
        env=KiwoomEnv.MOCK,
        instrument_class=InstrumentClass.STOCK,
        side=Side.BUY,
        rate=Decimal("0.00345"),
        rounding=Rounding.CEIL,
        round_unit=1,
        min_fee_krw=100,
        effective_from=D_NEXT,
        effective_to=D_LAST,
        source=RateSource.CALIBRATED,
        confidence=RateConfidence.MEASURED,
    )
    async with _ledger(settings, clock) as db:
        repo = SqliteReferenceRepo(db)

        async def add(row: FeeRate) -> bool:
            return await db.write(lambda tx: repo.add_fee_row(tx, row))

        seeded = await repo.fee_rows(KiwoomEnv.MOCK)
        assert await add(measured) is True
        assert await add(measured) is False
        # 율은 유일 키가 아니다. 먼저 넣은 행이 남는다.
        assert await add(measured.model_copy(update={"rate": Decimal("0.0099")})) is False
        assert await repo.fee_rows(KiwoomEnv.MOCK) == (*seeded, measured)

        # 키의 어느 하나라도 다르면 다른 행이다.
        others = [
            measured.model_copy(update=change)
            for change in (
                {"side": None},
                {"side": Side.SELL},
                {"source": RateSource.OPERATOR},
                {"instrument_class": InstrumentClass.ETF},
                {"effective_from": D0},
            )
        ]
        assert [await add(row) for row in others] == [True] * 5
        assert await add(others[0]) is False  # 방향이 없는 행끼리도 겹친다
        found = await repo.fee_rows(KiwoomEnv.MOCK)
        assert found == (*seeded, others[4], measured, *others[:4])  # 시작일, 넣은 순서

        prod = measured.model_copy(update={"env": KiwoomEnv.PROD})
        assert await add(prod) is True
        assert await repo.fee_rows(KiwoomEnv.MOCK) == found
        assert (await repo.fee_rows(KiwoomEnv.PROD))[-1] == prod

    (row,) = ledger_rows(
        settings.ledger_path,
        "SELECT DISTINCT created_at FROM fee_schedules WHERE source <> 'seed'",
    )
    assert row["created_at"] == STAMPS[0]

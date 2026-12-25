"""거래일 캘린더(marketdata.md 3.3절, 6.1절)."""

import asyncio
from collections.abc import Callable, Collection, Mapping
from datetime import date, datetime, timedelta
from typing import cast

import pytest

from kiwoom_agent.core.enums import CalendarYearStatus, DayKind, SessionPhase
from kiwoom_agent.core.errors import CalendarMissing, LedgerUnavailableError
from kiwoom_agent.core.models_market import CalendarYear, MarketDay
from kiwoom_agent.core.ports_repos import ReferenceRepo
from kiwoom_agent.market.calendar import MarketCalendar
from kiwoom_agent.market.sessions import SessionParams, SessionPolicy
from kiwoom_agent.testkit.dates import (
    D0,
    D_HOLIDAY,
    D_LAST,
    D_LATE_OPEN,
    D_NEXT,
    D_NO_CALENDAR,
    D_SAT,
    kst,
)
from kiwoom_agent.testkit.virtual import virtual

FINAL, PROJECTED = CalendarYearStatus.FINAL, CalendarYearStatus.PROJECTED
MONDAY = date(2026, 12, 28)  # D_NEXT 다음의 거래일
POLICY = SessionPolicy(SessionParams())

# --------------------------------------------------------------------------- 도구


def _open(day: date, open_time: str = "09:00", kind: DayKind = DayKind.NORMAL) -> MarketDay:
    return MarketDay(date=day, is_open=True, kind=kind, open_time=open_time, close_time="15:30")


def _closed(day: date, kind: DayKind = DayKind.HOLIDAY) -> MarketDay:
    return MarketDay(date=day, is_open=False, kind=kind)


def _year(year: int, *special: MarketDay) -> dict[date, MarketDay]:
    """평일은 열고 주말은 닫은 한 해에 `special`을 덮은 것."""
    days: dict[date, MarketDay] = {}
    day = date(year, 1, 1)
    while day.year == year:
        days[day] = _open(day) if day.weekday() < 5 else _closed(day, DayKind.WEEKEND)
        day += timedelta(days=1)
    return days | {row.date: row for row in special}


class MemReference:
    """캘린더 두 메서드만 있는 메모리 저장소."""

    def __init__(
        self, status: Mapping[int, CalendarYearStatus], days: Mapping[date, MarketDay]
    ) -> None:
        self.status = dict(status)
        self.days = dict(days)
        self.failing_year: int | None = None
        self.gate: asyncio.Event | None = None  # 두면 날짜 조회가 여기서 기다린다

    async def calendar_years(self) -> tuple[CalendarYear, ...]:
        return tuple(
            CalendarYear(year=year, status=self.status[year], source="test")
            for year in sorted(self.status)
        )

    async def market_days(self, year: int) -> tuple[MarketDay, ...]:
        if self.gate is not None:
            await self.gate.wait()
        if year == self.failing_year:
            raise LedgerUnavailableError
        return tuple(self.days[day] for day in sorted(self.days) if day.year == year)


def _reference(*, without: Collection[date] = ()) -> MemReference:
    """시드와 같은 모양의 2026년(확정)과 2027년(예상)."""
    days = _year(2026, _closed(D_HOLIDAY), _closed(date(2026, 12, 31), DayKind.YEAR_END_CLOSED))
    days |= _year(2027, _closed(date(2027, 1, 1)), _open(D_LATE_OPEN, "10:00", DayKind.LATE_OPEN))
    kept = {day: row for day, row in days.items() if day not in without}
    return MemReference({2026: FINAL, 2027: PROJECTED}, kept)


def _calendar(reference: MemReference) -> MarketCalendar:
    """아직 아무것도 읽지 않은 캘린더."""
    return MarketCalendar(cast(ReferenceRepo, reference), POLICY)


async def _loaded(reference: MemReference) -> MarketCalendar:
    calendar = _calendar(reference)
    await calendar.reload()
    return calendar


LOOKUPS: dict[str, Callable[[MarketCalendar, date], object]] = {
    "day": lambda calendar, day: calendar.day(day),
    "is_open_day": lambda calendar, day: calendar.is_open_day(day),
    "session": lambda calendar, day: calendar.session(day),
    "phase": lambda calendar, day: calendar.phase(kst(day, "10:00")),
    "next_open_day": lambda calendar, day: calendar.next_open_day(day),
    "prev_open_day": lambda calendar, day: calendar.prev_open_day(day),
    "add_0": lambda calendar, day: calendar.add_open_days(day, 0),
    "add_1": lambda calendar, day: calendar.add_open_days(day, 1),
    "coverage_days_left": lambda calendar, day: calendar.coverage_days_left(day),
}


def _missing(calendar: MarketCalendar, day: date) -> dict[str, str | None]:
    """조회마다 `CalendarMissing`이 가리킨 날짜. 답을 준 조회는 None."""
    found: dict[str, str | None] = dict.fromkeys(LOOKUPS)
    for name, lookup in LOOKUPS.items():
        try:
            lookup(calendar, day)
        except CalendarMissing as error:
            found[name] = error.date_text
    return found


# --------------------------------------------------------------------------- 닫힌 실패


@virtual
async def test_unloaded_raises_calendar_missing() -> None:
    calendar = _calendar(_reference())
    assert calendar.loaded is False
    assert calendar.year(2026) is None
    assert None not in _missing(calendar, D0).values()

    await calendar.reload()
    assert calendar.loaded is True
    assert _missing(calendar, D0) == dict.fromkeys(LOOKUPS)


@virtual
async def test_missing_year_and_missing_row() -> None:
    calendar = await _loaded(_reference(without={MONDAY}))
    assert _missing(calendar, D_NO_CALENDAR) == {
        "day": "2029-03-05",
        "is_open_day": "2029-03-05",
        "session": "2029-03-05",
        "phase": "2029-03-05",
        "next_open_day": "2029-03-06",
        "prev_open_day": "2029-03-04",
        "add_0": "2029-03-05",
        "add_1": "2029-03-06",
        "coverage_days_left": "2029-03-05",
    }
    # 연도는 있는데 그 날짜의 행만 없다. 평일이라고 거래일로 짐작하지 않는다.
    about_the_day = ("day", "is_open_day", "session", "phase", "add_0")
    assert _missing(calendar, MONDAY) == dict.fromkeys(LOOKUPS) | dict.fromkeys(
        about_the_day, "2026-12-28"
    )


# --------------------------------------------------------------------------- 하루


@virtual
async def test_day_session_phase() -> None:
    calendar = await _loaded(_reference())

    assert calendar.day(D0) == _open(D0)
    assert calendar.is_open_day(D0) is True
    session = calendar.session(D0)
    assert session == POLICY.for_day(_open(D0))
    assert calendar.session(D0) is session  # 다시 계산하지 않는다

    late = calendar.session(D_LATE_OPEN)
    assert late is not None
    assert late.open == kst(D_LATE_OPEN, "10:00")

    for closed in (D_HOLIDAY, D_SAT):
        assert calendar.is_open_day(closed) is False
        assert calendar.session(closed) is None


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (kst(D0, "08:29:59"), SessionPhase.PRE_OPEN),
        (kst(D0, "08:30"), SessionPhase.OPENING_AUCTION),
        (kst(D0, "09:00"), SessionPhase.CONTINUOUS),
        (kst(D0, "15:20"), SessionPhase.CLOSING_AUCTION),
        (kst(D0, "15:30"), SessionPhase.POST_CLOSE),
        (kst(D_LATE_OPEN, "09:30"), SessionPhase.OPENING_AUCTION),
        (kst(D_HOLIDAY, "10:00"), SessionPhase.CLOSED_DAY),
        # 날짜는 KST로 넘어간다. UTC로는 아직 24일이다.
        (kst(D_HOLIDAY, "00:00"), SessionPhase.CLOSED_DAY),
        (kst(D_HOLIDAY, "00:00") - timedelta(microseconds=1), SessionPhase.POST_CLOSE),
    ],
)
@virtual
async def test_phase_uses_the_kst_day(now: datetime, expected: SessionPhase) -> None:
    calendar = await _loaded(_reference())
    assert calendar.phase(now) is expected


# --------------------------------------------------------------------------- 거래일 찾기


@virtual
async def test_next_prev_open_day_skip_closed() -> None:
    calendar = await _loaded(_reference())
    chain = [D0, D_NEXT, MONDAY, date(2026, 12, 29), D_LAST, D_LATE_OPEN, date(2027, 1, 5)]
    assert [calendar.next_open_day(day) for day in chain[:-1]] == chain[1:]
    assert [calendar.prev_open_day(day) for day in chain[1:]] == chain[:-1]
    # 휴장일에서 시작해도 된다.
    assert calendar.next_open_day(D_HOLIDAY) == calendar.next_open_day(D_SAT) == MONDAY
    assert calendar.prev_open_day(D_HOLIDAY) == calendar.prev_open_day(D_SAT) == D_NEXT


@virtual
async def test_scan_leaving_coverage_raises() -> None:
    calendar = await _loaded(_reference(without={MONDAY}))
    for scan, start, missing in (
        (calendar.next_open_day, date(2027, 12, 31), "2028-01-01"),
        (calendar.prev_open_day, date(2026, 1, 1), "2025-12-31"),
        # 빈 날을 건너뛰어 그다음 거래일을 주지 않는다.
        (calendar.next_open_day, D_NEXT, "2026-12-28"),
        (calendar.prev_open_day, date(2026, 12, 29), "2026-12-28"),
    ):
        with pytest.raises(CalendarMissing) as caught:
            scan(start)
        assert caught.value.date_text == missing
    with pytest.raises(CalendarMissing):
        calendar.add_open_days(D0, 2)


@virtual
async def test_scan_gives_up_at_the_limit() -> None:
    """캘린더가 전부 휴장으로 잘못 들어와도 끝없이 찾지 않는다."""
    only_open = date(2027, 6, 1)
    days = {day: _closed(day) for year in (2026, 2027) for day in _year(year)}
    reference = MemReference({2026: FINAL, 2027: FINAL}, days | {only_open: _open(only_open)})
    calendar = await _loaded(reference)

    farthest = only_open - timedelta(days=400)
    assert calendar.next_open_day(farthest) == only_open
    too_far = farthest - timedelta(days=1)
    with pytest.raises(CalendarMissing) as caught:
        calendar.next_open_day(too_far)
    assert caught.value.date_text == too_far.isoformat()


@pytest.mark.parametrize(
    ("start", "n", "expected"),
    [
        (D0, 0, D0),
        (D_HOLIDAY, 0, MONDAY),
        (D_SAT, 0, MONDAY),
        (D0, 1, D_NEXT),
        (D_HOLIDAY, 1, MONDAY),
        (D0, 3, date(2026, 12, 29)),
        (D0, 5, D_LATE_OPEN),  # 해를 넘긴다
    ],
)
@virtual
async def test_add_open_days(start: date, n: int, expected: date) -> None:
    calendar = await _loaded(_reference())
    assert calendar.add_open_days(start, n) == expected


@virtual
async def test_add_open_days_never_counts_back() -> None:
    calendar = await _loaded(_reference())
    with pytest.raises(ValueError, match="-1"):
        calendar.add_open_days(D0, -1)


# --------------------------------------------------------------------------- 범위


@pytest.mark.parametrize(
    ("status", "today", "expected"),
    [
        ({2026: FINAL, 2027: PROJECTED}, date(2026, 12, 22), 9),
        ({2026: FINAL, 2027: PROJECTED}, date(2026, 12, 31), 0),
        ({2026: FINAL, 2027: PROJECTED}, D_LATE_OPEN, -4),
        ({2026: FINAL, 2027: FINAL}, date(2026, 12, 22), 374),
        ({2026: FINAL}, date(2026, 12, 22), 9),
        # 사이가 비면 그 뒤의 확정 연도는 세지 않는다.
        ({2026: FINAL, 2028: FINAL}, date(2026, 12, 22), 9),
        ({2026: PROJECTED, 2027: FINAL}, date(2026, 12, 22), -356),
    ],
)
@virtual
async def test_coverage_days_left(
    status: dict[int, CalendarYearStatus], today: date, expected: int
) -> None:
    calendar = await _loaded(MemReference(status, {}))
    assert calendar.coverage_days_left(today) == expected


@virtual
async def test_year_lookup() -> None:
    calendar = await _loaded(_reference())
    found = [calendar.year(year) for year in (2025, 2026, 2027, 2029)]
    assert [row and row.status for row in found] == [None, FINAL, PROJECTED, None]


# --------------------------------------------------------------------------- reload


@virtual
async def test_reload_swaps_and_keeps_old_on_error() -> None:
    reference = _reference()
    calendar = await _loaded(reference)
    before = calendar.session(D0)

    reference.days[D0] = _closed(D0, DayKind.MANUAL_CLOSED)
    reference.status[2027] = FINAL
    reference.failing_year = 2027  # 첫 해는 읽고 다음 해에서 실패한다
    with pytest.raises(LedgerUnavailableError):
        await calendar.reload()
    assert calendar.loaded is True
    assert calendar.is_open_day(D0) is True
    assert calendar.session(D0) is before
    assert calendar.coverage_days_left(D0) == 8

    reference.failing_year = None
    await calendar.reload()
    assert calendar.is_open_day(D0) is False
    assert calendar.session(D0) is None
    assert calendar.next_open_day(date(2026, 12, 22)) == D_NEXT
    assert calendar.coverage_days_left(D0) == 373


@virtual
async def test_reload_forgets_what_left_the_ledger() -> None:
    """사라진 날과 연도를 계속 아는 척하면 닫힌 실패가 아니다."""
    reference = _reference()
    calendar = await _loaded(reference)
    del reference.days[D0]
    del reference.status[2027]
    await calendar.reload()
    with pytest.raises(CalendarMissing):
        calendar.is_open_day(D0)
    assert calendar.year(2027) is None
    assert None not in _missing(calendar, D_LATE_OPEN).values()


@virtual
async def test_empty_ledger_is_loaded_and_closed() -> None:
    """읽었는데 비어 있는 것은 읽지 못한 것과 다르다. 그래도 아는 날은 없다."""
    calendar = await _loaded(MemReference({}, {}))
    assert calendar.loaded is True
    assert None not in _missing(calendar, D0).values()


@virtual
async def test_first_reload_failure_stays_closed() -> None:
    reference = _reference()
    reference.failing_year = 2026
    calendar = _calendar(reference)
    with pytest.raises(LedgerUnavailableError):
        await calendar.reload()
    assert calendar.loaded is False
    with pytest.raises(CalendarMissing):
        calendar.is_open_day(D0)


@virtual
async def test_lookups_during_reload_see_the_old_calendar() -> None:
    reference = _reference()
    calendar = await _loaded(reference)
    reference.days[D0] = _closed(D0, DayKind.MANUAL_CLOSED)
    reference.status[2027] = FINAL
    reference.gate = asyncio.Event()

    async with asyncio.TaskGroup() as group:
        group.create_task(calendar.reload())
        await asyncio.sleep(0)
        assert calendar.is_open_day(D0) is True
        assert calendar.coverage_days_left(D0) == 8
        reference.gate.set()
    assert calendar.is_open_day(D0) is False
    assert calendar.coverage_days_left(D0) == 373


@virtual
async def test_session_cache_cleared_on_reload() -> None:
    reference = _reference()
    calendar = await _loaded(reference)
    normal = calendar.session(D0)
    assert normal is not None
    assert normal.open == kst(D0, "09:00")
    assert calendar.session(D_HOLIDAY) is None

    reference.days[D0] = _open(D0, "10:00", DayKind.LATE_OPEN)
    reference.days[D_HOLIDAY] = _open(D_HOLIDAY)
    await calendar.reload()

    late = calendar.session(D0)
    assert late is not None
    assert late.open == kst(D0, "10:00")
    assert late.cycle_slots[0] == kst(D0, "10:10")
    assert calendar.session(D_HOLIDAY) is not None

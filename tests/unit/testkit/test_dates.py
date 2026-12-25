"""`testkit/dates.py`: 고정 날짜의 뜻과 시각 변환."""

import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from kiwoom_agent.core.models_market import MarketDay
from kiwoom_agent.testkit.builders import a_market_day
from kiwoom_agent.testkit.dates import (
    D0,
    D_HOLIDAY,
    D_LAST,
    D_LATE_OPEN,
    D_NEXT,
    D_NO_CALENDAR,
    D_SAT,
    DAY_END,
    DAY_START,
    kst,
    utc,
)
from kiwoom_agent.testkit.db import ledger_rows

IN_CALENDAR = (D0, D_NEXT, D_HOLIDAY, D_SAT, D_LAST, D_LATE_OPEN)


@pytest.fixture
def far_timezone() -> Iterator[None]:
    """이 기계가 UTC+14에 있는 동안."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TZ", "Pacific/Kiritimati")
        time.tzset()
        yield
    time.tzset()


@pytest.mark.parametrize(
    ("day", "hhmm", "expected"),
    [
        (D0, "09:00", datetime(2026, 12, 23, 0, 0, tzinfo=UTC)),
        (D0, "00:00", datetime(2026, 12, 22, 15, 0, tzinfo=UTC)),
        (D0, "09:30:05", datetime(2026, 12, 23, 0, 30, 5, tzinfo=UTC)),
        (D0, "15:29:59.000001", datetime(2026, 12, 23, 6, 29, 59, 1, tzinfo=UTC)),
        (D_LATE_OPEN, "08:59", datetime(2027, 1, 3, 23, 59, tzinfo=UTC)),
        (D0, DAY_START, datetime(2026, 12, 22, 23, 20, tzinfo=UTC)),
        (D0, DAY_END, datetime(2026, 12, 23, 7, 5, tzinfo=UTC)),
    ],
)
def test_kst_gives_the_utc_instant(day: date, hhmm: str, expected: datetime) -> None:
    instant = kst(day, hhmm)
    assert instant == expected
    assert instant.utcoffset() == timedelta(0)


@pytest.mark.usefixtures("far_timezone")
def test_kst_ignores_the_machine_timezone() -> None:
    instant = kst(D0, "09:00")
    assert instant.astimezone().utcoffset() == timedelta(hours=14)  # 시간대가 실제로 바뀌었다
    assert instant == datetime(2026, 12, 23, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "text", ["", "9:00", "0900", "09:00 ", "09:00\n", "09:00:5", "09:00:00.5", "٠٩:٠٠"]
)
def test_kst_refuses_other_formats(text: str) -> None:
    with pytest.raises(ValueError, match="HH:MM"):
        kst(D0, text)


@pytest.mark.parametrize("text", ["24:00", "09:60", "09:00:60"])
def test_kst_refuses_times_that_do_not_exist(text: str) -> None:
    with pytest.raises(ValueError, match="must be in"):
        kst(D0, text)


def test_utc_reads_only_the_ledger_format() -> None:
    assert utc("2026-12-23T00:30:00.000000Z") == kst(D0, "09:30")
    for text in ("2026-12-23T00:30:00Z", "2026-12-23T09:30:00.000000+09:00", ""):
        with pytest.raises(ValueError, match="27자"):
            utc(text)


def test_seed_calendar_gives_each_date_its_meaning(ledger_path: Path) -> None:
    days = {
        date.fromisoformat(str(row["date"])): MarketDay.model_validate(row)
        for row in ledger_rows(
            ledger_path, "SELECT date, is_open, kind, open_time, close_time, note FROM market_days"
        )
    }
    assert [(day, days[day].kind, days[day].open_time) for day in IN_CALENDAR] == [
        (date(2026, 12, 23), "normal", "09:00"),
        (date(2026, 12, 24), "normal", "09:00"),
        (date(2026, 12, 25), "holiday", None),
        (date(2026, 12, 26), "weekend", None),
        (date(2026, 12, 30), "normal", "09:00"),
        (date(2027, 1, 4), "late_open", "10:00"),
    ]
    open_days = sorted(day for day in days if days[day].is_open)
    assert open_days[open_days.index(D0) + 1] == D_NEXT
    assert max(day for day in open_days if day.year == 2026) == D_LAST
    assert D_NO_CALENDAR not in days
    assert D_NO_CALENDAR.weekday() < 5  # 휴장이 주말 때문이 아니다

    # 빌더의 하루도 같은 뜻이다.
    for day in IN_CALENDAR:
        assert a_market_day(date=day, note=days[day].note) == days[day]

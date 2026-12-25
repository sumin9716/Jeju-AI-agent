"""하루의 기준 시각과 세션 단계(marketdata.md 3.2절, 6.1절)."""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

import pytest

from kiwoom_agent.core.enums import DayKind, SessionPhase
from kiwoom_agent.core.models_market import MarketDay, SessionInstants
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.market.sessions import SessionParams, SessionPolicy
from kiwoom_agent.testkit.dates import D0, D_HOLIDAY, D_LATE_OPEN, D_NEXT, kst

POLICY = SessionPolicy(SessionParams())
US = timedelta(microseconds=1)

# 3.2절의 표: 필드 → 설정 이름(원장에 남는 사본의 키). 설정 모델의 필드는 그 소문자다.
SETTING_OF = {
    "closing_auction_min": "MARKET_CLOSING_AUCTION_MIN",
    "no_entry_after_open_min": "RISK_NO_ENTRY_AFTER_OPEN_MIN",
    "first_cycle_after_open_min": "AGENT_FIRST_CYCLE_AFTER_OPEN_MIN",
    "cycle_interval_min": "AGENT_CYCLE_INTERVAL_MIN",
    "last_cycle_before_cont_end_min": "AGENT_LAST_CYCLE_BEFORE_CONT_END_MIN",
    "entry_cutoff_before_cont_end_min": "RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN",
    "pre_close_before_cont_end_min": "SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN",
    "no_new_order_before_cont_end_min": "EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN",
    "close_after_close_min": "SCHED_CLOSE_AFTER_CLOSE_MIN",
    "eod_report_after_close_min": "SCHED_EOD_REPORT_AFTER_CLOSE_MIN",
}
AT_LEAST_ONE = {"cycle_interval_min", "pre_close_before_cont_end_min"}


def _open_day(day: date, open_time: str, close_time: str, kind: DayKind) -> MarketDay:
    return MarketDay(date=day, is_open=True, kind=kind, open_time=open_time, close_time=close_time)


NORMAL = _open_day(D0, "09:00", "15:30", DayKind.NORMAL)
HOLIDAY = MarketDay(date=D_HOLIDAY, is_open=False, kind=DayKind.HOLIDAY)


def _slots(day: date, first: str, last: str, step_min: int = 10) -> tuple[datetime, ...]:
    count = (kst(day, last) - kst(day, first)) // timedelta(minutes=step_min) + 1
    return tuple(kst(day, first) + i * timedelta(minutes=step_min) for i in range(count))


# --------------------------------------------------------------------------- 골든 시각표


def test_normal_day_golden() -> None:
    session = POLICY.for_day(NORMAL)
    assert session == SessionInstants(
        trade_date=D0,
        open=kst(D0, "09:00"),
        cont_end=kst(D0, "15:20"),
        close=kst(D0, "15:30"),
        entry_window_start=kst(D0, "09:10"),
        cycle_slots=_slots(D0, "09:10", "14:50"),
        entry_cutoff=kst(D0, "15:00"),
        pre_close_at=kst(D0, "15:08"),
        last_order_at=kst(D0, "15:18"),
        close_job_at=kst(D0, "15:35"),
        eod_report_at=kst(D0, "15:50"),
    )
    assert len(session.cycle_slots) == 35
    assert session.open.isoformat() == "2026-12-23T00:00:00+00:00"  # KST로 적힌 시각의 UTC 순간


def test_late_open_golden() -> None:
    session = POLICY.for_day(_open_day(D_LATE_OPEN, "10:00", "15:30", DayKind.LATE_OPEN))
    assert session == SessionInstants(
        trade_date=D_LATE_OPEN,
        open=kst(D_LATE_OPEN, "10:00"),
        cont_end=kst(D_LATE_OPEN, "15:20"),
        close=kst(D_LATE_OPEN, "15:30"),
        entry_window_start=kst(D_LATE_OPEN, "10:10"),
        cycle_slots=_slots(D_LATE_OPEN, "10:10", "14:50"),
        entry_cutoff=kst(D_LATE_OPEN, "15:00"),
        pre_close_at=kst(D_LATE_OPEN, "15:08"),
        last_order_at=kst(D_LATE_OPEN, "15:18"),
        close_job_at=kst(D_LATE_OPEN, "15:35"),
        eod_report_at=kst(D_LATE_OPEN, "15:50"),
    )
    assert len(session.cycle_slots) == 29


def test_special_day_golden() -> None:
    """수능일처럼 개장과 폐장이 함께 밀린 날."""
    session = POLICY.for_day(_open_day(D0, "10:00", "16:30", DayKind.SPECIAL))
    assert session == SessionInstants(
        trade_date=D0,
        open=kst(D0, "10:00"),
        cont_end=kst(D0, "16:20"),
        close=kst(D0, "16:30"),
        entry_window_start=kst(D0, "10:10"),
        cycle_slots=_slots(D0, "10:10", "15:50"),
        entry_cutoff=kst(D0, "16:00"),
        pre_close_at=kst(D0, "16:08"),
        last_order_at=kst(D0, "16:18"),
        close_job_at=kst(D0, "16:35"),
        eod_report_at=kst(D0, "16:50"),
    )
    assert len(session.cycle_slots) == 35


@pytest.mark.parametrize(
    ("open_time", "close_time", "expected"),
    [
        # cont_end, 진입 창의 처음과 끝, pre_close, last_order, close 작업, 리포트
        (
            "13:00",
            "13:20",
            ("13:10", "13:10", "13:10", "13:01", "13:08", "13:25", "13:40"),
        ),
        (
            "09:00",
            "09:01",
            ("09:01", "09:01", "09:01", "09:01", "09:01", "09:06", "09:21"),
        ),
        # 폐장 - 10분이 정확히 개장이면 접속매매가 남지 않으므로 폐장까지로 본다.
        (
            "09:00",
            "09:10",
            ("09:10", "09:10", "09:10", "09:01", "09:08", "09:15", "09:30"),
        ),
        (
            "09:00",
            "09:11",
            ("09:01", "09:01", "09:01", "09:01", "09:01", "09:16", "09:31"),
        ),
    ],
)
def test_short_sessions_still_valid(
    open_time: str, close_time: str, expected: tuple[str, ...]
) -> None:
    session = POLICY.for_day(_open_day(D0, open_time, close_time, DayKind.SPECIAL))
    found = (
        session.cont_end,
        session.entry_window_start,
        session.entry_cutoff,
        session.pre_close_at,
        session.last_order_at,
        session.close_job_at,
        session.eod_report_at,
    )
    assert found == tuple(kst(D0, at) for at in expected)
    assert session.cycle_slots == ()


@pytest.mark.parametrize(
    "params",
    [
        SessionParams(),
        SessionParams(**{name: int(name in AT_LEAST_ONE) for name in SETTING_OF}),
        SessionParams(**dict.fromkeys(SETTING_OF, 7)),
        SessionParams(**dict.fromkeys(SETTING_OF, 600)),
    ],
    ids=["default", "minimum", "seven", "longer_than_the_day"],
)
def test_every_session_length_is_valid(params: SessionParams) -> None:
    """설정이 무엇이든, 세션이 얼마나 짧든 `SessionInstants`의 검증을 통과한다."""
    policy = SessionPolicy(params)
    opening = kst(D0, "09:00")
    for length in range(1, 121):
        close_time = f"{9 + length // 60:02d}:{length % 60:02d}"
        session = policy.for_day(_open_day(D0, "09:00", close_time, DayKind.SPECIAL))
        assert session.close == opening + timedelta(minutes=length)
        last_slot = session.cont_end - timedelta(minutes=params.last_cycle_before_cont_end_min)
        assert all(opening < slot <= last_slot for slot in session.cycle_slots)


def test_slots_leave_out_the_open_and_the_end() -> None:
    """여유가 0이면 격자가 개장과 접속매매 종료에 닿지만 그 두 시각은 슬롯이 아니다."""
    params = SessionParams(first_cycle_after_open_min=0, last_cycle_before_cont_end_min=0)
    session = SessionPolicy(params).for_day(NORMAL)
    assert session.cycle_slots == _slots(D0, "09:10", "15:10")


def test_slots_keep_the_interval_from_the_first_cycle() -> None:
    params = SessionParams(first_cycle_after_open_min=5, cycle_interval_min=45)
    session = SessionPolicy(params).for_day(NORMAL)
    assert session.cycle_slots == _slots(D0, "09:05", "14:20", step_min=45)


def test_report_never_precedes_the_close_job() -> None:
    params = SessionParams(close_after_close_min=30, eod_report_after_close_min=20)
    session = SessionPolicy(params).for_day(NORMAL)
    assert session.close_job_at == session.eod_report_at == kst(D0, "16:00")


def test_closed_day_value_error() -> None:
    with pytest.raises(ValueError, match="2026-12-25"):
        POLICY.for_day(HOLIDAY)


# --------------------------------------------------------------------------- 단계


@pytest.mark.parametrize(
    ("at", "before", "after"),
    [
        ("08:30", SessionPhase.PRE_OPEN, SessionPhase.OPENING_AUCTION),
        ("09:00", SessionPhase.OPENING_AUCTION, SessionPhase.CONTINUOUS),
        ("15:20", SessionPhase.CONTINUOUS, SessionPhase.CLOSING_AUCTION),
        ("15:30", SessionPhase.CLOSING_AUCTION, SessionPhase.POST_CLOSE),
    ],
)
def test_phase_boundaries(at: str, before: SessionPhase, after: SessionPhase) -> None:
    boundary = kst(D0, at)
    assert POLICY.phase_at(NORMAL, boundary - US) is before
    assert POLICY.phase_at(NORMAL, boundary) is after


def test_phase_covers_the_whole_day() -> None:
    assert POLICY.phase_at(NORMAL, kst(D0, "00:00")) is SessionPhase.PRE_OPEN
    assert POLICY.phase_at(NORMAL, kst(D_NEXT, "00:00") - US) is SessionPhase.POST_CLOSE


def test_phase_agrees_with_the_session_instants() -> None:
    """짧은 날에도 단계의 경계는 `for_day`가 준 시각이다."""
    short = _open_day(D0, "13:00", "13:05", DayKind.SPECIAL)
    session = POLICY.for_day(short)
    assert session.cont_end == session.close  # 종가 단일가 단계가 없다
    assert POLICY.phase_at(short, session.close - US) is SessionPhase.CONTINUOUS
    assert POLICY.phase_at(short, session.close) is SessionPhase.POST_CLOSE


@pytest.mark.parametrize("at", ["00:00", "09:30", "15:25", "23:59:59.999999"])
def test_phase_closed_day(at: str) -> None:
    assert POLICY.phase_at(HOLIDAY, kst(D_HOLIDAY, at)) is SessionPhase.CLOSED_DAY


@pytest.mark.parametrize(
    ("day", "now"),
    [
        (NORMAL, kst(D_NEXT, "00:00")),
        (NORMAL, kst(D0, "00:00") - US),
        (HOLIDAY, kst(D0, "10:00")),
        (NORMAL, datetime(2026, 12, 23, 10, 0)),
    ],
    ids=["next_midnight", "day_before", "closed_day", "naive"],
)
def test_phase_wrong_date_value_error(day: MarketDay, now: datetime) -> None:
    with pytest.raises(ValueError, match=r"시각이 아니다|naive"):
        POLICY.phase_at(day, now)


# --------------------------------------------------------------------------- 설정에서 만들기


def test_from_settings_maps_ten_fields() -> None:
    values = {name: 11 + index for index, name in enumerate(SETTING_OF)}
    fields: dict[str, Any] = {SETTING_OF[name].lower(): value for name, value in values.items()}
    settings = TraderSettings.model_construct(**fields)
    assert SessionParams.from_settings(settings) == SessionParams(**values)
    assert SessionPolicy(SessionParams(**values)).params == SessionParams(**values)


def test_defaults_are_the_settings_defaults(make_settings: Callable[..., TraderSettings]) -> None:
    assert SessionParams.from_settings(make_settings()) == SessionParams()


def test_from_values_reads_every_key(log_records: list[logging.LogRecord]) -> None:
    values = {name: 11 + index for index, name in enumerate(SETTING_OF)}
    copied: dict[str, object] = {SETTING_OF[name]: value for name, value in values.items()}
    copied["RISK_MAX_POSITIONS"] = "쓰지 않는 값"
    assert SessionParams.from_values(copied) == SessionParams(**values)
    assert log_records == []


def test_from_values_accepts_the_minimum(log_records: list[logging.LogRecord]) -> None:
    lowest = {name: int(name in AT_LEAST_ONE) for name in SETTING_OF}
    copied: dict[str, object] = {SETTING_OF[name]: value for name, value in lowest.items()}
    assert SessionParams.from_values(copied) == SessionParams(**lowest)
    assert log_records == []


@pytest.mark.parametrize("name", SETTING_OF)
@pytest.mark.parametrize("bad", ["missing", "15", True, 15.0, None, "below"])
def test_from_values_defaults_on_missing_or_invalid(
    name: str, bad: object, log_records: list[logging.LogRecord]
) -> None:
    values: dict[str, object] = dict.fromkeys(SETTING_OF.values(), 7)
    key = SETTING_OF[name]
    if bad == "missing":
        del values[key]
    else:
        values[key] = int(name in AT_LEAST_ONE) - 1 if bad == "below" else bad

    expected = dict.fromkeys(SETTING_OF, 7) | {name: getattr(SessionParams(), name)}
    assert SessionParams.from_values(values) == SessionParams(**expected)

    (record,) = log_records
    assert record.levelno == logging.WARNING
    assert vars(record)["event"] == "session_param_default"
    assert key in record.getMessage()


def test_from_values_survives_an_empty_copy(log_records: list[logging.LogRecord]) -> None:
    assert SessionParams.from_values({}) == SessionParams()
    assert len(log_records) == len(SETTING_OF)

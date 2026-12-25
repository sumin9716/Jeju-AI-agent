"""거래일 캘린더(marketdata.md 3.3절).

원장의 캘린더를 통째로 메모리에 들고 답한다. 모르는 날은 거래일로도 휴장일로도 보지 않고
`CalendarMissing`을 낸다. 거래를 멈추고 알리는 일은 그것을 받은 쪽(스케줄러)이 한다.
"""

from datetime import date, datetime, timedelta
from typing import Final

from kiwoom_agent.core.enums import CalendarYearStatus, SessionPhase
from kiwoom_agent.core.errors import CalendarMissing
from kiwoom_agent.core.models_market import CalendarYear, MarketDay, SessionInstants
from kiwoom_agent.core.ports_repos import ReferenceRepo
from kiwoom_agent.core.timeutil import date_text, trade_date_of
from kiwoom_agent.market.sessions import SessionPolicy

SCAN_LIMIT_DAYS: Final = 400  # 다음·이전 거래일을 찾아가는 한도(일)
_ONE_DAY: Final = timedelta(days=1)


class MarketCalendar:
    """`MarketCalendarPort`의 구현. 처음 `reload`하기 전에는 아는 날이 하나도 없다."""

    def __init__(self, reference: ReferenceRepo, policy: SessionPolicy) -> None:
        self._reference = reference
        self._policy = policy
        self._loaded = False
        self._years: dict[int, CalendarYear] = {}
        self._days: dict[date, MarketDay] = {}
        self._sessions: dict[date, SessionInstants | None] = {}  # 물어본 날만 계산해 둔다

    @property
    def loaded(self) -> bool:
        """`reload`가 한 번이라도 성공했는가."""
        return self._loaded

    async def reload(self) -> None:
        """원장에서 다시 읽는다. 도중에 실패하면 이전 캘린더를 그대로 두고 예외를 올린다."""
        years = await self._reference.calendar_years()
        days: dict[date, MarketDay] = {}
        for row in years:
            days |= {day.date: day for day in await self._reference.market_days(row.year)}
        # 여기부터 await가 없다. 다른 태스크는 이전 캘린더나 새 캘린더 하나만 본다.
        self._years = {row.year: row for row in years}
        self._days = days
        self._sessions = {}
        self._loaded = True

    # ----------------------------------------------------------------- 하루

    def day(self, day: date) -> MarketDay:
        found = self._days.get(day)
        if found is None:
            raise CalendarMissing(date_text(day))
        return found

    def is_open_day(self, day: date) -> bool:
        return self.day(day).is_open

    def session(self, day: date) -> SessionInstants | None:
        if day not in self._sessions:
            row = self.day(day)
            self._sessions[day] = self._policy.for_day(row) if row.is_open else None
        return self._sessions[day]

    def phase(self, now: datetime) -> SessionPhase:
        return self._policy.phase_at(self.day(trade_date_of(now)), now)

    # ----------------------------------------------------------------- 거래일 찾기

    def next_open_day(self, day: date) -> date:
        return self._nearest_open_day(day, _ONE_DAY)

    def prev_open_day(self, day: date) -> date:
        return self._nearest_open_day(day, -_ONE_DAY)

    def add_open_days(self, day: date, n: int) -> date:
        if n < 0:
            raise ValueError(f"거래일을 거꾸로 셀 수 없다: {n}")
        if n == 0 and not self.is_open_day(day):
            return self.next_open_day(day)
        for _ in range(n):
            day = self.next_open_day(day)
        return day

    def _nearest_open_day(self, start: date, step: timedelta) -> date:
        """`start`를 빼고 한 방향으로 처음 만나는 거래일. 캘린더가 끊긴 곳은 건너뛰지 않는다."""
        day = start
        for _ in range(SCAN_LIMIT_DAYS):
            day += step
            if self.is_open_day(day):
                return day
        raise CalendarMissing(date_text(start))

    # ----------------------------------------------------------------- 캘린더의 범위

    def coverage_days_left(self, today: date) -> int:
        """확정된 캘린더의 마지막 날까지 남은 일수. 올해가 아직 예상이면 음수다."""
        if today.year not in self._years:
            raise CalendarMissing(date_text(today))
        covered = today.year - 1
        while self._is_final(covered + 1):
            covered += 1
        return (date(covered, 12, 31) - today).days

    def year(self, year: int) -> CalendarYear | None:
        return self._years.get(year)

    def _is_final(self, year: int) -> bool:
        row = self._years.get(year)
        return row is not None and row.status is CalendarYearStatus.FINAL

"""거래일 하루의 기준 시각과 세션 단계(marketdata.md 3.2절). 순수 계산이고 I/O가 없다.

세션 시각을 더하고 빼는 곳은 여기뿐이다. 다른 곳은 `SessionInstants`에 있는 값만 쓴다.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from kiwoom_agent.core.enums import SessionPhase
from kiwoom_agent.core.models_market import MarketDay, SessionInstants
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.core.timeutil import date_text, kst_instant, parse_hhmm, trade_date_of

log = logging.getLogger(__name__)

OPENING_AUCTION_MIN: Final = 30  # 시가 단일가 구간의 길이(분)

# `SessionParams`의 필드 → (설정 필드, 하한). `from_values`의 키는 설정 필드 이름의 대문자다.
_SETTINGS: Final[Mapping[str, tuple[str, int]]] = {
    "closing_auction_min": ("market_closing_auction_min", 0),
    "no_entry_after_open_min": ("risk_no_entry_after_open_min", 0),
    "first_cycle_after_open_min": ("agent_first_cycle_after_open_min", 0),
    "cycle_interval_min": ("agent_cycle_interval_min", 1),
    "last_cycle_before_cont_end_min": ("agent_last_cycle_before_cont_end_min", 0),
    "entry_cutoff_before_cont_end_min": ("risk_entry_cutoff_before_cont_end_min", 0),
    "pre_close_before_cont_end_min": ("sched_pre_close_before_cont_end_min", 1),
    "no_new_order_before_cont_end_min": ("exec_no_new_order_before_cont_end_min", 0),
    "close_after_close_min": ("sched_close_after_close_min", 0),
    "eod_report_after_close_min": ("sched_eod_report_after_close_min", 0),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionParams:
    """세션 시각을 정하는 분 단위 설정."""

    closing_auction_min: int = 10
    no_entry_after_open_min: int = 10
    first_cycle_after_open_min: int = 10
    cycle_interval_min: int = 10
    last_cycle_before_cont_end_min: int = 30
    entry_cutoff_before_cont_end_min: int = 20
    pre_close_before_cont_end_min: int = 12
    no_new_order_before_cont_end_min: int = 2
    close_after_close_min: int = 5
    eod_report_after_close_min: int = 20

    @classmethod
    def from_settings(cls, settings: TraderSettings) -> "SessionParams":
        return cls(**{name: getattr(settings, setting) for name, (setting, _) in _SETTINGS.items()})

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> "SessionParams":
        """원장에 남은 유효 설정의 사본(`EffectiveConfig.values`)에서 만든다. api 프로세스용이다.

        없거나 쓸 수 없는 값은 기본값으로 두고 경고한다. 화면의 시각이 조금 다를 수는 있어도 사본
        하나 때문에 api가 뜨지 못하면 안 된다.
        """
        chosen: dict[str, int] = {}
        for name, (setting, minimum) in _SETTINGS.items():
            key = setting.upper()
            value = values.get(key)
            if type(value) is int and value >= minimum:  # bool은 int로 치지 않는다
                chosen[name] = value
            else:
                log.warning(
                    "설정 사본에 쓸 수 있는 값이 없어 기본값을 쓴다: %s",
                    key,
                    extra={"event": "session_param_default"},
                )
        return cls(**chosen)


class SessionPolicy:
    """캘린더 한 행에서 그날의 시각을 전부 계산한다."""

    def __init__(self, params: SessionParams) -> None:
        self._params = params

    @property
    def params(self) -> SessionParams:
        return self._params

    def for_day(self, day: MarketDay) -> SessionInstants:
        """거래일의 모든 기준 시각.

        `min`과 `max`는 세션이 설정된 여유보다 짧은 날에도 시각의 순서를 지키게 한다. 그런 날에는
        사이클 슬롯이 없거나 진입 창의 길이가 0일 수 있다.

        Raises:
            ValueError: 휴장일이다.
        """
        p = self._params
        open_at, cont_end, close = self._bounds(day)
        entry_start = min(open_at + _minutes(p.no_entry_after_open_min), cont_end)
        eod_after = max(p.close_after_close_min, p.eod_report_after_close_min)

        def before_cont_end(count: int) -> datetime:
            """접속매매 종료 `count`분 전. 개장 1분 뒤보다 이르지 않다."""
            return min(cont_end, max(open_at + _minutes(1), cont_end - _minutes(count)))

        return SessionInstants(
            trade_date=day.date,
            open=open_at,
            cont_end=cont_end,
            close=close,
            entry_window_start=entry_start,
            cycle_slots=self._slots(open_at, cont_end),
            entry_cutoff=max(entry_start, cont_end - _minutes(p.entry_cutoff_before_cont_end_min)),
            pre_close_at=before_cont_end(p.pre_close_before_cont_end_min),
            last_order_at=before_cont_end(p.no_new_order_before_cont_end_min),
            close_job_at=close + _minutes(p.close_after_close_min),
            eod_report_at=close + _minutes(eod_after),
        )

    def phase_at(self, day: MarketDay, now: datetime) -> SessionPhase:
        """캘린더 행과 시각만으로 정한 단계. 실제로 장이 열렸는지는 말하지 않는다.

        Raises:
            ValueError: `now`의 KST 날짜가 그날이 아니다.
        """
        if trade_date_of(now) != day.date:
            raise ValueError(f"{date_text(day.date)}의 시각이 아니다: {now.isoformat()}")
        if not day.is_open:
            return SessionPhase.CLOSED_DAY
        open_at, cont_end, close = self._bounds(day)
        if now < open_at - _minutes(OPENING_AUCTION_MIN):
            return SessionPhase.PRE_OPEN
        if now < open_at:
            return SessionPhase.OPENING_AUCTION
        if now < cont_end:
            return SessionPhase.CONTINUOUS
        if now < close:
            return SessionPhase.CLOSING_AUCTION
        return SessionPhase.POST_CLOSE

    def _bounds(self, day: MarketDay) -> tuple[datetime, datetime, datetime]:
        """(개장, 접속매매 종료, 폐장)."""
        if not day.is_open or day.open_time is None or day.close_time is None:
            raise ValueError(f"휴장일에는 세션이 없다: {date_text(day.date)}")
        open_at = kst_instant(day.date, parse_hhmm(day.open_time))
        close = kst_instant(day.date, parse_hhmm(day.close_time))
        cont_end = close - _minutes(self._params.closing_auction_min)
        if cont_end <= open_at:
            cont_end = close  # 종가 단일가보다 짧은 세션은 전부 접속매매로 본다
        return open_at, cont_end, close

    def _slots(self, open_at: datetime, cont_end: datetime) -> tuple[datetime, ...]:
        """사이클 시각. 개장과 접속매매 종료의 정각은 넣지 않는다."""
        p = self._params
        first = open_at + _minutes(p.first_cycle_after_open_min)
        last = cont_end - _minutes(p.last_cycle_before_cont_end_min)
        step = _minutes(p.cycle_interval_min)
        slots = (first + step * i for i in range((last - first) // step + 1))
        return tuple(slot for slot in slots if open_at < slot < cont_end)


def _minutes(count: int) -> timedelta:
    return timedelta(minutes=count)

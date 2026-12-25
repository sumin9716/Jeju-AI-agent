"""테스트가 공유하는 고정 날짜와 시각 변환(testing.md 2.4·5.1절). 벽시계를 읽지 않는다.

날짜마다 뜻이 있다. 시드 캘린더(`storage/seeds/krx_calendar.json`)도 같은 날을 같은 뜻으로 싣고
있으며, `tests/unit/testkit/test_dates.py`가 둘을 대조한다.
"""

import re
from datetime import date, datetime, time
from typing import Final

from kiwoom_agent.core.timeutil import kst_instant, parse_utc_text

D0: Final = date(2026, 12, 23)  # 수요일. 정상 거래일이고 모든 빌더의 기본 거래일
D_NEXT: Final = date(2026, 12, 24)  # 목요일. D0의 다음 거래일
D_HOLIDAY: Final = date(2026, 12, 25)  # 금요일. 평일 휴장
D_SAT: Final = date(2026, 12, 26)  # 토요일
D_LAST: Final = date(2026, 12, 30)  # 수요일. 그해의 마지막 거래일(31일은 연말 휴장)
D_LATE_OPEN: Final = date(2027, 1, 4)  # 월요일. 10시에 여는 거래일
D_NO_CALENDAR: Final = date(2029, 3, 5)  # 월요일. 시드에 그해의 캘린더가 없다

# 가상 하루의 시작과 끝(KST).
DAY_START: Final = "08:20"
DAY_END: Final = "16:05"

_KST_TIME: Final = re.compile(r"([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{6}))?)?")


def kst(day: date, hhmm: str) -> datetime:
    """KST 벽시각(`HH:MM`, `HH:MM:SS`, `HH:MM:SS.ffffff`)을 UTC 순간으로 바꾼다.

    Raises:
        ValueError: 형식이 다르거나 없는 시각이다.
    """
    parts = _KST_TIME.fullmatch(hhmm)
    if parts is None:
        raise ValueError(f"HH:MM[:SS[.ffffff]] 형식이 아니다: {hhmm!r}")
    hour, minute, second, micro = (int(part or 0) for part in parts.groups())
    return kst_instant(day, time(hour, minute, second, micro))


def utc(text: str) -> datetime:
    """원장의 27자 UTC 텍스트를 순간으로 바꾼다. 다른 형식은 ValueError."""
    return parse_utc_text(text)

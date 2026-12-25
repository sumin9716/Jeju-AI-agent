"""시간 표현 규칙(C14)과 순수 변환 함수. 벽시계를 읽지 않는다.

- 순간(instant)은 메모리에서 항상 tz-aware UTC `datetime`이다. naive는 거부한다.
- 원장에는 27자 UTC 텍스트(`YYYY-MM-DDTHH:MM:SS.ffffffZ`)로 저장한다. 길이가 고정이라
  문자열 정렬이 시간 정렬과 같다.
- 거래일(`trade_date`)은 KST 달력 날짜다.
"""

from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Annotated, Final

from pydantic import AfterValidator, AwareDatetime

# 고정 +09:00. 한국은 1988년 이후 일광절약시간이 없다. ZoneInfo를 쓰지 않는 이유:
# (1) import 시점에 tzdata 파일을 읽지 않게 하고, (2) LangGraph 체크포인트 왕복이 ZoneInfo를
# 어차피 고정 오프셋으로 바꾸기 때문이다. APScheduler에는 `KST_NAME`을 준다.
KST: Final = timezone(timedelta(hours=9), "KST")
KST_NAME: Final = "Asia/Seoul"

UTC_TEXT_LEN: Final = 27
_UTC_TEXT_FORMAT: Final = "%Y-%m-%dT%H:%M:%S.%fZ"


def to_utc(value: datetime) -> datetime:
    """aware datetime → UTC. naive이거나 옮기면 표현 범위를 벗어나는 시각이면 ValueError."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("naive datetime은 허용하지 않는다")
    try:
        return value.astimezone(UTC)
    except OverflowError as error:
        # 모델 검증은 ValueError만 검증 오류로 바꾼다. 그대로 두면 외부 입력 하나가 요청을 깬다.
        raise ValueError("UTC로 옮길 수 없는 시각이다") from error


def to_kst(value: datetime) -> datetime:
    return to_utc(value).astimezone(KST)


# 모델 필드용 타입: aware만 받고 UTC로 정규화한다.
UtcDateTime = Annotated[AwareDatetime, AfterValidator(to_utc)]


def utc_text(value: datetime) -> str:
    """원장 저장용 27자 UTC 텍스트."""
    return to_utc(value).strftime(_UTC_TEXT_FORMAT)


def parse_utc_text(text: str) -> datetime:
    """27자 UTC 텍스트 → aware UTC datetime. 다른 형식은 거부한다(조용한 오해를 막는다)."""
    if len(text) != UTC_TEXT_LEN or not text.endswith("Z"):
        raise ValueError("27자 UTC 텍스트가 아니다")
    return datetime.strptime(text, _UTC_TEXT_FORMAT).replace(tzinfo=UTC)


def trade_date_of(instant: datetime) -> date:
    """그 순간의 KST 달력 날짜."""
    return to_kst(instant).date()


def kst_instant(day: date, at: time) -> datetime:
    """KST 벽시각(날짜 + 시각) → UTC 순간."""
    if at.tzinfo is not None:
        raise ValueError("시각은 tz 없는 KST 벽시각으로 준다")
    return datetime.combine(day, at, tzinfo=KST).astimezone(UTC)


def kst_time_of(instant: datetime) -> time:
    """그 순간의 KST 벽시각(tz 없음)."""
    return to_kst(instant).time()


def date_text(day: date) -> str:
    return day.isoformat()


def parse_date_text(text: str) -> date:
    """`YYYY-MM-DD`만 받는다."""
    if len(text) != 10:
        raise ValueError("YYYY-MM-DD 형식이 아니다")
    return date.fromisoformat(text)


def hhmm_text(at: time) -> str:
    return f"{at.hour:02d}:{at.minute:02d}"


def parse_hhmm(text: str) -> time:
    """`HH:MM`(24시간) → time. 캘린더 행과 일정 설정이 쓰는 형식."""
    parts = text.split(":")
    if len(parts) != 2 or len(parts[0]) != 2 or len(parts[1]) != 2:
        raise ValueError("HH:MM 형식이 아니다")
    hour, minute = int(parts[0]), int(parts[1])
    return time(hour, minute)


def slot_text(instant: datetime) -> str:
    """사이클 슬롯 이름: KST `HHMM`. run_id의 마지막 조각."""
    local = to_kst(instant)
    return f"{local.hour:02d}{local.minute:02d}"


def seconds_between(earlier: datetime, later: datetime) -> float:
    return (to_utc(later) - to_utc(earlier)).total_seconds()

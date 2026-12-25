"""코어 모델의 공통 기반과 공용 필드 타입.

- `Value`: 모든 도메인 값의 기반. 불변(frozen)이고 모르는 필드를 거부한다. 계약에 없는 필드가
  조용히 섞여 들어오면 병렬로 일하는 다른 모듈이 그 필드에 기대게 되기 때문이다.
- `WireModel`: 외부(LLM)가 만든 JSON을 읽는 모델. 모르는 키는 버린다.
- `JsonPlain`: str·int·bool·None·list·dict만으로 된 값. float는 바꾸지 않고 **거부한다**. 이벤트
  payload, 명령 payload, kv 값, LangGraph 체크포인트 상태가 이 범위 안에 있어야 왕복이 보존된다.
"""

from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Strict, StringConstraints

# 스칼라는 엄격하게 본다. 엄격하지 않으면 1.0이 True가, 2.0이 2가 되어 틀린 값이 조용히 저장된다.
type JsonPlain = (
    Annotated[bool, Strict()]
    | Annotated[int, Strict()]
    | Annotated[str, Strict()]
    | list[JsonPlain]
    | dict[str, JsonPlain]
    | None
)
type JsonObject = dict[str, JsonPlain]

# 종목 코드: 접두·접미를 뗀 6자(숫자 또는 대문자). 브로커 표기의 정규화는 어댑터가 한다.
Symbol = Annotated[str, StringConstraints(pattern=r"^[0-9A-Z]{6}$")]
NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]
# 한 줄 요약·근거 문장. 화면과 알림에 그대로 나가므로 길이를 묶는다.
KoText = Annotated[str, StringConstraints(max_length=600)]
ShortText = Annotated[str, StringConstraints(max_length=200)]
# KST `HH:MM`.
HhMm = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Value(BaseModel):
    """불변 도메인 값. 바꾸려면 `model_copy(update=...)`로 새 값을 만든다."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class WireModel(BaseModel):
    """외부가 만든 JSON을 읽는 불변 모델. 모르는 키는 무시한다."""

    model_config = ConfigDict(frozen=True, extra="ignore")


def sorted_unique[E: StrEnum](items: Iterable[E]) -> tuple[E, ...]:
    """중복을 없애고 값 순으로 정렬한 튜플. 집합을 저장할 때 직렬화 순서를 고정한다."""
    return tuple(sorted(set(items), key=lambda item: item.value))


def unique_in_order[T](items: Iterable[T]) -> tuple[T, ...]:
    """처음 나온 순서를 지키며 중복을 없앤다."""
    return tuple(dict.fromkeys(items))

"""이벤트 흐름을 읽고 단언하는 도구(testing.md 6.3절).

이벤트 type·토픽·payload 필드 이름은 카탈로그(`core.events`)와 대조하고, 없는 이름이면 KeyError다.
오타가 "0건"으로 통과하면 테스트가 아무것도 지키지 못한다.
"""

from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from itertools import pairwise
from typing import Any, Final, overload

from kiwoom_agent.core.events import EVENT_CATALOGUE, TOPICS, EventRecord
from kiwoom_agent.core.ports_repos import EventRepo

_PAGE: Final = 500


class EventLog(Sequence[EventRecord]):
    """이벤트의 불변 목록. 거르는 메서드는 순서를 지킨 새 목록을 돌려준다.

    `**payload_equals`는 payload 필드의 이름이나 별칭으로 값을 비교한다. payload에 `type`이라는
    필드가 있는 이벤트가 있어 이벤트 type은 위치 인자로만 받는다.
    """

    __slots__ = ("_records",)

    def __init__(self, records: Iterable[EventRecord]) -> None:
        self._records = tuple(records)

    @overload
    def __getitem__(self, index: int) -> EventRecord: ...
    @overload
    def __getitem__(self, index: slice) -> "EventLog": ...
    def __getitem__(self, index: int | slice) -> "EventRecord | EventLog":
        if isinstance(index, slice):
            return EventLog(self._records[index])
        return self._records[index]

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self) -> Iterator[EventRecord]:
        return iter(self._records)

    def __repr__(self) -> str:
        return f"EventLog({self.types()})"

    # ----------------------------------------------------------------- 거르기

    def of_type(self, *types: str) -> "EventLog":
        wanted = _known_types(types)
        return EventLog(record for record in self if record.type in wanted)

    def of_topic(self, topic: str) -> "EventLog":
        if topic not in TOPICS:
            raise KeyError(f"카탈로그에 없는 토픽: {topic}")
        return EventLog(record for record in self if record.topic == topic)

    def for_symbol(self, symbol: str) -> "EventLog":
        """봉투의 `symbol`이 같은 이벤트. payload 안의 종목은 `count(..., symbol=…)`으로 묻는다."""
        return EventLog(record for record in self if record.symbol == symbol)

    def after(self, mark: int | datetime) -> "EventLog":
        """그 id 또는 시각 **뒤**의 이벤트(같은 것은 빼고)."""
        if isinstance(mark, datetime):
            return EventLog(record for record in self if record.ts > mark)
        return EventLog(record for record in self if record.id > mark)

    def between(self, start: datetime, end: datetime) -> "EventLog":
        """`start` 이상 `end` 이하. "그 사이에 없었다"를 물을 때 경계의 이벤트를 놓치지 않는다."""
        if end < start:
            raise ValueError("구간의 끝이 시작보다 이르다")
        return EventLog(record for record in self if start <= record.ts <= end)

    # ----------------------------------------------------------------- 묻기

    def count(self, type: str, /, **payload_equals: object) -> int:
        return len(self._matching(type, payload_equals))

    def first(self, type: str, /, **payload_equals: object) -> EventRecord:
        """조건에 맞는 첫 이벤트. 없으면 있던 type 목록을 담은 AssertionError."""
        return self._require(type, payload_equals)[0]

    def last(self, type: str, /, **payload_equals: object) -> EventRecord:
        return self._require(type, payload_equals)[-1]

    def payloads(self, type: str, /) -> list[Any]:
        """그 type의 payload를 카탈로그의 모델로 푼 목록."""
        return [record.typed_payload() for record in self.of_type(type)]

    def types(self) -> list[str]:
        """순서대로의 type 목록(되풀이 포함)."""
        return [record.type for record in self]

    # ----------------------------------------------------------------- 단언

    def assert_subsequence(self, *types: str) -> None:
        """이 순서로 나타난다. 사이에 다른 이벤트가 있어도 된다."""
        _known_types(types)
        rest = iter(self._records)
        for step, wanted in enumerate(types, start=1):
            if not any(record.type == wanted for record in rest):
                raise AssertionError(
                    f"{step}번째 {wanted}가 순서에 맞게 나타나지 않았다\n"
                    f"기대: {list(types)}\n실제: {self.types()}"
                )

    def assert_none(self, *types: str) -> None:
        found = self.of_type(*types)
        if found:
            listed = "\n".join(f"#{record.id} {record.type} {record.payload}" for record in found)
            raise AssertionError(f"없어야 할 이벤트가 {len(found)}건 있다\n{listed}")

    def assert_monotonic(self) -> None:
        """id가 엄격히 증가한다."""
        ids = [record.id for record in self]
        for earlier, later in pairwise(ids):
            if later <= earlier:
                raise AssertionError(f"이벤트 id가 늘지 않았다: {earlier} 다음에 {later}")

    # ----------------------------------------------------------------- 내부

    def _matching(self, type: str, wanted: dict[str, object]) -> "EventLog":
        found = self.of_type(type)
        names = {name: _payload_field(type, name) for name in wanted}
        return EventLog(
            record
            for record in found
            if all(_equals(record, names[name], value) for name, value in wanted.items())
        )

    def _require(self, type: str, wanted: dict[str, object]) -> "EventLog":
        found = self._matching(type, wanted)
        if not found:
            condition = f" {wanted}" if wanted else ""
            same = [record.payload for record in self.of_type(type)]
            raise AssertionError(
                f"{type}{condition} 이벤트가 없다\n같은 type의 payload: {same}\n"
                f"있던 type: {sorted(set(self.types()))}"
            )
        return found


async def read_events(repo: EventRepo, *, after_id: int = 0) -> EventLog:
    """`after_id` 뒤의 이벤트를 끝까지 읽는다."""
    records: list[EventRecord] = []
    cursor = after_id
    while page := await repo.after(cursor, _PAGE):
        if page[-1].id <= cursor:
            raise AssertionError(f"저장소가 커서 {cursor}보다 뒤로 가지 않는다")
        records.extend(page)
        cursor = page[-1].id
    return EventLog(records)


def _known_types(types: Sequence[str]) -> frozenset[str]:
    if not types:
        raise ValueError("이벤트 type을 하나 이상 줘야 한다")
    for name in types:
        if name not in EVENT_CATALOGUE:
            raise KeyError(f"카탈로그에 없는 이벤트 type: {name}")
    return frozenset(types)


def _payload_field(event_type: str, name: str) -> str:
    """payload 필드의 이름이나 별칭 → 모델의 필드 이름."""
    fields = EVENT_CATALOGUE[event_type].payload_model.model_fields
    for field, info in fields.items():
        if name in (field, info.alias):
            return field
    raise KeyError(f"{event_type}의 payload에 {name} 필드가 없다. 있는 필드: {sorted(fields)}")


def _equals(record: EventRecord, field: str, wanted: object) -> bool:
    # 모델의 값(Decimal·튜플·열거형)과 저장된 JSON 값 어느 쪽으로 물어도 되게 한다.
    model = EVENT_CATALOGUE[record.type].payload_model
    stored = record.payload.get(model.model_fields[field].alias or field)
    return bool(getattr(record.typed_payload(), field) == wanted or stored == wanted)

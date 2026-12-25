"""이벤트의 기록과 발행(storage.md 6.1절, 아키텍처 5.7절).

이벤트는 그것을 일으킨 변경과 **같은 트랜잭션**에 들어간다. 그래서 원장에 없는 일이 알려지거나,
일어난 일이 기록에서 빠지는 경우가 없다. Telegram 알림도 같은 트랜잭션에서 outbox에 들어가고,
버스에는 커밋된 뒤에만 나간다.
"""

import html
import logging
from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType
from typing import Final, cast

from kiwoom_agent.core.about import PAGE_LIMIT_DEFAULT
from kiwoom_agent.core.enums import Severity
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.events import (
    EventRecord,
    NewEvent,
    notification_dedupe_key,
    should_notify,
    to_record,
)
from kiwoom_agent.core.models_ops import EventFilter, NotificationDraft, Page
from kiwoom_agent.core.ports_repos import EventRepo, Tx
from kiwoom_agent.core.ports_services import EventBus, NotifierPort
from kiwoom_agent.core.timeutil import date_text
from kiwoom_agent.storage.db import RepoBase, Row
from kiwoom_agent.storage.sqlreg import (
    check_limit,
    decode_cursor,
    decode_row,
    encode_cursor,
    encode_row,
    register,
    to_json,
)

_log = logging.getLogger(__name__)

# 이벤트를 Telegram 문구로 바꾼다. 쓰기 트랜잭션 안에서 불리므로 동기이고 I/O가 없다. `None`이나
# 쓸 수 없는 초안을 주거나 예외를 내면 기본 문구가 간다.
type EventRenderer = Callable[[EventRecord], NotificationDraft | None]

# 기본 문구의 우선순위(0이 가장 급함).
NOTIFY_PRIORITY: Final[Mapping[Severity, int]] = MappingProxyType(
    {
        Severity.CRITICAL: 0,
        Severity.ERROR: 1,
        Severity.WARNING: 3,
        Severity.NOTICE: 5,
        Severity.INFO: 6,
        Severity.DEBUG: 9,
    }
)

_SEVERITIES: Final = tuple(Severity)  # 정의 순서가 심각한 정도의 순서다
_FIRST_PAGE: Final = 2**63 - 1  # 첫 쪽의 커서. 어떤 id보다도 크다

# --------------------------------------------------------------------------- events

_INSERT = register(
    "eventlog.insert",
    """
    INSERT INTO events
           (ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
            payload_json)
    VALUES (:ts, :type, :topic, :v, :severity, :subject, :symbol, :correlation, :trade_date,
            :summary_ko, :payload_json)
    """,
)

_AFTER = register(
    "eventlog.after",
    """
    SELECT id, ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
           payload_json
      FROM events
     WHERE id > :after_id
       AND (:topics IS NULL OR topic IN (SELECT value FROM json_each(:topics)))
     ORDER BY id
     LIMIT :limit
    """,
)

# min과 max를 한 SELECT에 나란히 쓰면 SQLite가 모든 행을 훑는다. 따로 물으면 양 끝만 본다.
_BOUNDS = register(
    "eventlog.bounds",
    """
    SELECT coalesce((SELECT min(id) FROM events), 0) AS min_id,
           coalesce((SELECT max(id) FROM events), 0) AS max_id
    """,
)

_GET = register(
    "eventlog.get",
    """
    SELECT id, ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
           payload_json
      FROM events
     WHERE id = :event_id
    """,
)

# 네 변형의 조건은 같다. 인덱스를 탈 수 있게 그 키의 조건만 `= :x`로 적는다.
_PAGE = register(
    "eventlog.page",
    """
    SELECT id, ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
           payload_json
      FROM events
     WHERE id < :before
       AND (:topics IS NULL OR topic IN (SELECT value FROM json_each(:topics)))
       AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
       AND (:severities IS NULL OR severity IN (SELECT value FROM json_each(:severities)))
       AND (:symbol IS NULL OR symbol = :symbol)
       AND (:subject IS NULL OR subject = :subject)
       AND (:correlation IS NULL OR correlation = :correlation)
       AND (:trade_date IS NULL OR trade_date = :trade_date)
     ORDER BY id DESC
     LIMIT :limit_plus_one
    """,
)

_PAGE_BY_CORRELATION = register(
    "eventlog.page_by_correlation",
    """
    SELECT id, ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
           payload_json
      FROM events INDEXED BY ix_events_correlation
     WHERE id < :before
       AND (:topics IS NULL OR topic IN (SELECT value FROM json_each(:topics)))
       AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
       AND (:severities IS NULL OR severity IN (SELECT value FROM json_each(:severities)))
       AND (:symbol IS NULL OR symbol = :symbol)
       AND (:subject IS NULL OR subject = :subject)
       AND correlation = :correlation
       AND (:trade_date IS NULL OR trade_date = :trade_date)
     ORDER BY id DESC
     LIMIT :limit_plus_one
    """,
    index="ix_events_correlation",
)

_PAGE_BY_SYMBOL = register(
    "eventlog.page_by_symbol",
    """
    SELECT id, ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
           payload_json
      FROM events INDEXED BY ix_events_symbol
     WHERE id < :before
       AND (:topics IS NULL OR topic IN (SELECT value FROM json_each(:topics)))
       AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
       AND (:severities IS NULL OR severity IN (SELECT value FROM json_each(:severities)))
       AND symbol = :symbol
       AND (:subject IS NULL OR subject = :subject)
       AND (:correlation IS NULL OR correlation = :correlation)
       AND (:trade_date IS NULL OR trade_date = :trade_date)
     ORDER BY id DESC
     LIMIT :limit_plus_one
    """,
    index="ix_events_symbol",
)

_PAGE_BY_DAY = register(
    "eventlog.page_by_day",
    """
    SELECT id, ts, type, topic, v, severity, subject, symbol, correlation, trade_date, summary_ko,
           payload_json
      FROM events INDEXED BY ix_events_day
     WHERE id < :before
       AND (:topics IS NULL OR topic IN (SELECT value FROM json_each(:topics)))
       AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
       AND (:severities IS NULL OR severity IN (SELECT value FROM json_each(:severities)))
       AND (:symbol IS NULL OR symbol = :symbol)
       AND (:subject IS NULL OR subject = :subject)
       AND (:correlation IS NULL OR correlation = :correlation)
       AND trade_date = :trade_date
     ORDER BY id DESC
     LIMIT :limit_plus_one
    """,
    index="ix_events_day",
)


# --------------------------------------------------------------------------- 저장소


class EventReader(RepoBase):
    """`EventRepo`의 구현. api의 SSE 꼬리는 `use_tail=True`로 전용 연결에서 읽는다."""

    async def insert(self, tx: Tx, record: EventRecord) -> int:
        """이벤트 행을 넣고 새 id를 돌려준다. `EventWriter`만 부른다. `record.id`는 쓰지 않는다."""
        params = encode_row(record, json_fields=("payload",))
        del params["id"]
        # ON CONFLICT가 없는 INSERT라 무시되는(None) 경우가 없다.
        return cast(int, await self._w(tx).insert(_INSERT, params))

    async def after(
        self,
        after_id: int,
        limit: int = 500,
        *,
        topics: Collection[str] | None = None,
    ) -> tuple[EventRecord, ...]:
        if limit < 1:
            raise ContractError(f"읽을 행 수는 1 이상이어야 합니다: {limit}")
        rows = await self._r(None).all(
            _AFTER, {"after_id": after_id, "topics": _json_set(topics), "limit": limit}
        )
        return tuple(map(_event, rows))

    async def bounds(self) -> tuple[int, int]:
        (row,) = await self._r(None).all(_BOUNDS)
        return row["min_id"], row["max_id"]

    async def get(self, event_id: int) -> EventRecord | None:
        row = await self._r(None).one(_GET, {"event_id": event_id})
        return None if row is None else _event(row)

    async def page(
        self,
        flt: EventFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[EventRecord]:
        flt = flt or EventFilter()
        if flt.correlation is not None:
            stmt = _PAGE_BY_CORRELATION
        elif flt.symbol is not None:
            stmt = _PAGE_BY_SYMBOL
        elif flt.trade_date is not None:
            stmt = _PAGE_BY_DAY
        else:
            stmt = _PAGE
        rows = await self._r(None).all(
            stmt,
            {
                "before": _FIRST_PAGE if cursor is None else decode_cursor(cursor, (int,))[0],
                "topics": _json_set(flt.topics),
                "types": _json_set(flt.types),
                "severities": None if flt.min_severity is None else _at_least(flt.min_severity),
                "symbol": flt.symbol,
                "subject": flt.subject,
                "correlation": flt.correlation,
                "trade_date": None if flt.trade_date is None else date_text(flt.trade_date),
                "limit_plus_one": check_limit(limit) + 1,
            },
        )
        items = tuple(map(_event, rows[:limit]))
        more = len(rows) > limit
        return Page(items=items, next_cursor=encode_cursor([items[-1].id]) if more else None)


# --------------------------------------------------------------------------- 기록


class EventWriter:
    """`EventPublisher`의 구현. 이벤트를 만드는 유일한 길이다."""

    def __init__(self, events: EventRepo, bus: EventBus) -> None:
        self._events = events
        self._bus = bus
        self._notifier: NotifierPort | None = None
        self._render: EventRenderer | None = None

    def bind_notifier(self, notifier: NotifierPort, render: EventRenderer | None = None) -> None:
        """알림을 붙인다. notifier의 구현이 이 객체를 받으므로 생성자로는 받을 수 없다.

        묶기 전에는 알릴 이벤트도 기록하고 발행하기만 한다.
        """
        self._notifier = notifier
        self._render = render

    async def append(self, tx: Tx, event: NewEvent) -> int:
        record = to_record(event, event_id=0, ts=tx.now)
        event_id = await self._events.insert(tx, record)
        record = record.model_copy(update={"id": event_id})
        # 알림보다 먼저 건다. outbox가 넘치면 `enqueue`가 이 트랜잭션에 `notify.dropped`를 더하는데,
        # 그 뒤에 걸면 id가 큰 그 이벤트가 먼저 발행된다.
        tx.after_commit(lambda: self._bus.publish(record))
        if self._notifier is not None and should_notify(event):
            await self._notifier.enqueue(tx, self._draft(record))
        return event_id

    def _draft(self, record: EventRecord) -> NotificationDraft:
        """알림의 초안. 렌더러가 없거나, `None`을 주거나, 쓸 수 없는 것을 내면 기본 문구다.

        여기서 예외가 나가면 이벤트를 일으킨 변경까지 되돌려진다. 문구의 버그 때문에 체결 기록이
        사라지거나 거래 정지가 걸리지 않는 일은 없어야 한다.
        """
        dedupe_key = notification_dedupe_key(record)
        try:
            draft = None if self._render is None else self._render(record)
            if draft is not None:
                # 렌더러가 무엇을 적었든 이 둘은 덮어쓴다. 알림 간격의 유일한 해석은 core다.
                # 검증하지 않은 복사본이 왔더라도 outbox의 제약에 걸리기 전에 여기서 드러난다.
                return NotificationDraft.model_validate(
                    {**draft.model_dump(), "dedupe_key": dedupe_key, "event_id": record.id}
                )
        except Exception:
            _log.exception(
                "알림 문구를 만들지 못해 기본 문구를 보낸다: %s",
                record.type,
                extra={"event": "text_render_failed"},
            )
        return NotificationDraft(
            kind=record.type,
            priority=NOTIFY_PRIORITY[record.severity],
            dedupe_key=dedupe_key,
            text_html=f"<b>{html.escape(record.type)}</b>\n{html.escape(record.summary_ko)}",
            event_id=record.id,
        )


# --------------------------------------------------------------------------- 도우미


def _event(row: Row) -> EventRecord:
    return decode_row(EventRecord, row, json_fields=("payload",))


def _json_set(values: Collection[str] | None) -> str | None:
    """집합 필터의 매개변수. `None`은 조건 없음, 빈 집합은 아무것도 맞지 않음이다."""
    return None if values is None else to_json(sorted(values))


def _at_least(severity: Severity) -> str:
    return to_json(_SEVERITIES[_SEVERITIES.index(severity) :])

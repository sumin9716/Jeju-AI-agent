"""이벤트의 기록과 발행, 읽기(storage.md 6.1·7.3절, 10.3절)."""

import inspect
import logging
import sqlite3
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.enums import ConfigWarningCode, ResourceKind, Severity, TradingState
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.events import (
    ConfigWarning,
    DashboardLogin,
    EventPayload,
    EventRecord,
    NewEvent,
    NotifyDropped,
    ResourceWarning_,
    TraderStarted,
    TraderStopping,
    notification_dedupe_key,
    to_record,
)
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.model import JsonObject
from kiwoom_agent.core.models_ops import EventFilter, NotificationDraft
from kiwoom_agent.core.ports_repos import (
    AuditRepo,
    CommandRepo,
    EventRepo,
    KvRepo,
    TradingStateRepo,
    Tx,
)
from kiwoom_agent.core.ports_services import EventPublisher
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.runtime.bus import InProcessEventBus
from kiwoom_agent.storage.db import Database, Param, Reader, Row
from kiwoom_agent.storage.eventlog import (
    NOTIFY_PRIORITY,
    EventReader,
    EventRenderer,
    EventWriter,
)
from kiwoom_agent.storage.guard import LedgerRole
from kiwoom_agent.storage.migrate import migrate
from kiwoom_agent.storage.repos.commands import SqliteAuditRepo, SqliteCommandRepo
from kiwoom_agent.storage.repos.kv import SqliteKvRepo, SqliteTradingStateRepo
from kiwoom_agent.storage.sqlreg import Stmt, all_statements, explain_all
from kiwoom_agent.testkit.dates import D0, D_NEXT
from kiwoom_agent.testkit.virtual import VIRTUAL_DEFAULT_START, virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

NOW = VIRTUAL_DEFAULT_START

STARTED = NewEvent(  # 언제나 알린다
    payload=TraderStarted(
        profile="sim",
        trading_state=TradingState.PAUSED,
        startup_s="1.5",
        orders_resolved=0,
        unknown_left=0,
        runs_abandoned=0,
    ),
    summary_ko="기동 <완료> & 대기",
)
STOPPING = NewEvent(payload=TraderStopping(reason="SIGTERM"), summary_ko="종료 시작")  # 안 알린다
BUTTONS: JsonObject = {"inline_keyboard": [[{"text": "승인", "callback_data": "ap:1"}]]}


# --------------------------------------------------------------------------- 도구


class _Wall:
    """업무 시계와 하루 어긋난 벽시계. 이벤트의 `ts`는 업무 시각이어야 한다."""

    def wall_now(self) -> datetime:
        return NOW + timedelta(days=1)

    def wall_monotonic(self) -> float:
        return 0.0


class _Bus(InProcessEventBus):
    """발행된 것을 적는 버스."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[EventRecord] = []

    def publish(self, record: EventRecord) -> None:
        self.published.append(record)
        super().publish(record)


class _Outbox:
    """받은 초안을 적는 `NotifierPort`."""

    def __init__(self) -> None:
        self.calls: list[tuple[Tx, NotificationDraft]] = []

    async def enqueue(self, tx: Tx, draft: NotificationDraft) -> int:
        self.calls.append((tx, draft))
        return 1

    async def flush(self, deadline_at: datetime) -> int:
        return 0


class _FullOutbox(_Outbox):
    """넘친 outbox. 버린 것을 같은 트랜잭션의 이벤트로 남긴다(notify_reporting.md 3.3절)."""

    def __init__(self, publisher: EventPublisher) -> None:
        super().__init__()
        self._publisher = publisher

    async def enqueue(self, tx: Tx, draft: NotificationDraft) -> int:
        dropped = NotifyDropped(kind=draft.kind, count=1, reason="overflow")
        await self._publisher.append(tx, NewEvent(payload=dropped, summary_ko="알림을 버렸다"))
        return await super().enqueue(tx, draft)


class _BrokenOutbox(_Outbox):
    async def enqueue(self, tx: Tx, draft: NotificationDraft) -> int:
        raise ContractError("outbox의 버그")


@pytest.fixture
def settings(tmp_path: Path) -> TraderSettings:
    """갓 만든 원장을 가리키는 설정."""
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    migrate(settings, wall=_Wall(), ids=SystemIdFactory())
    return settings


@asynccontextmanager
async def _ledger(
    settings: TraderSettings,
    clock: VirtualClock,
    role: LedgerRole = LedgerRole.TRADER,
    *,
    tail: bool = False,
) -> AsyncIterator[Database]:
    """열 때 등록된 문장이 모두 스키마와 맞는지도 검사된다."""
    db = Database(
        settings, role=role, clock=clock, wall=_Wall(), connect=tracked_connect, tail=tail
    )
    await db.open()
    try:
        yield db
    finally:
        await db.close()


def _default_draft(event_id: int) -> NotificationDraft:
    """`STARTED`를 렌더러 없이 알릴 때의 초안."""
    return NotificationDraft(
        kind="system.trader_started",
        priority=NOTIFY_PRIORITY[Severity.NOTICE],
        dedupe_key=f"evt:{event_id}",
        text_html="<b>system.trader_started</b>\n기동 &lt;완료&gt; &amp; 대기",
        event_id=event_id,
    )


def _render_failures(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    return [record for record in records if getattr(record, "event", None) == "text_render_failed"]


async def _append(db: Database, writer: EventPublisher, *events: NewEvent) -> list[int]:
    """한 트랜잭션에 차례로 넣는다."""

    async def fn(tx: Tx) -> list[int]:
        return [await writer.append(tx, event) for event in events]

    return await db.write(fn)


# --------------------------------------------------------------------------- 기록과 발행


@virtual
async def test_append_same_tx_and_rollback(clock: VirtualClock, settings: TraderSettings) -> None:
    async with _ledger(settings, clock) as db:
        kv, reader, bus, outbox = SqliteKvRepo(db), EventReader(db), _Bus(), _Outbox()
        writer = EventWriter(reader, bus)
        writer.bind_notifier(outbox)

        async def fn(tx: Tx, *, fail: bool) -> int:
            await kv.put(tx, "test", "원인", True)
            event_id = await writer.append(tx, STARTED)
            if fail:
                raise RuntimeError("되돌린다")
            return event_id

        with pytest.raises(RuntimeError):
            await db.write(lambda tx: fn(tx, fail=True))
        assert await reader.bounds() == (0, 0)
        assert await kv.get("test", "원인") is None
        assert bus.published == []

        await clock.sleep(30)
        event_id = await db.write(lambda tx: fn(tx, fail=False))
        assert await kv.get("test", "원인") is True
        expected = to_record(STARTED, event_id=event_id, ts=NOW + timedelta(seconds=30))
        assert await reader.get(event_id) == expected
        assert bus.published == [expected]  # 원장의 행과 같은 것이 나간다
        await bus.aclose()


@virtual
async def test_publish_after_commit_in_id_order(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    received: list[int] = []

    async def handler(record: EventRecord) -> None:
        received.append(record.id)

    async with _ledger(settings, clock) as db:
        bus = _Bus()
        bus.subscribe((), handler, name="test")
        writer = EventWriter(EventReader(db), bus)

        async def fn(tx: Tx) -> list[int]:
            before = len(bus.published)
            ids = [await writer.append(tx, STARTED) for _ in range(3)]
            assert len(bus.published) == before  # 아직 커밋되지 않았다
            return ids

        first = await db.write(fn)
        assert [record.id for record in bus.published] == first
        second = await db.write(fn)
        await clock.sleep(1)
        assert received == first + second == sorted(received)
        assert len(set(received)) == 6
        await bus.aclose()


@virtual
async def test_event_added_by_the_outbox_is_published_after_its_cause(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    async with _ledger(settings, clock) as db:
        bus = _Bus()
        writer = EventWriter(EventReader(db), bus)
        outbox = _FullOutbox(writer)
        writer.bind_notifier(outbox)

        (event_id,) = await _append(db, writer, STARTED)

        assert [(record.id, record.type) for record in bus.published] == [
            (event_id, "system.trader_started"),
            (event_id + 1, "notify.dropped"),
        ]
        assert len(outbox.calls) == 1  # notify.dropped는 알리지 않는다
        await bus.aclose()


@virtual
@pytest.mark.parametrize(
    "payload",
    [
        type("Unregistered", (EventPayload,), {})(),
        NotifyDropped(kind="k" * 5000, count=1, reason="너무 큰 payload"),
    ],
    ids=["카탈로그에 없음", "너무 큼"],
)
async def test_bad_payload_is_contract_error(
    clock: VirtualClock, settings: TraderSettings, payload: EventPayload
) -> None:
    async with _ledger(settings, clock) as db:
        reader, bus = EventReader(db), _Bus()
        writer = EventWriter(reader, bus)
        with pytest.raises(ContractError):
            await _append(db, writer, STOPPING, NewEvent(payload=payload, summary_ko="잘못"))
        assert await reader.bounds() == (0, 0)  # 앞서 넣은 이벤트도 함께 되돌린다
        assert bus.published == []
        await bus.aclose()


# --------------------------------------------------------------------------- 알림


@virtual
async def test_notify_enqueued_in_same_tx(
    clock: VirtualClock, settings: TraderSettings, log_records: list[logging.LogRecord]
) -> None:
    disk = NewEvent(
        payload=ResourceWarning_(kind=ResourceKind.DISK, observed="1", limit="2"),
        summary_ko="디스크 부족",
    )
    async with _ledger(settings, clock) as db:
        reader, bus, outbox = EventReader(db), _Bus(), _Outbox()
        writer = EventWriter(reader, bus)
        await _append(db, writer, STARTED)  # 묶기 전에는 기록만 한다
        writer.bind_notifier(outbox)
        used: list[Tx] = []

        async def fn(tx: Tx) -> list[int]:
            used.append(tx)
            return [await writer.append(tx, event) for event in (STARTED, STOPPING, disk, disk)]

        started, _, disk1, disk2 = await db.write(fn)

        assert [tx for tx, _ in outbox.calls] == used * 3
        first, second, third = (draft for _, draft in outbox.calls)
        assert first == _default_draft(started)
        assert (second.event_id, third.event_id) == (disk1, disk2)
        assert second.priority == NOTIFY_PRIORITY[Severity.WARNING]
        record = await reader.get(disk1)
        assert record is not None
        # 간격 제한이 있는 알림은 이벤트가 달라도 키가 같다. 두 번째는 outbox가 버린다.
        assert second.dedupe_key == third.dedupe_key == notification_dedupe_key(record)
        assert _render_failures(log_records) == []  # 렌더러가 없는 것은 실패가 아니다
        await bus.aclose()


@virtual
async def test_renderer_supplies_the_text(
    clock: VirtualClock, settings: TraderSettings, log_records: list[logging.LogRecord]
) -> None:
    rendered: list[EventRecord] = []

    def render(record: EventRecord) -> NotificationDraft | None:
        rendered.append(record)
        if record.summary_ko == "문구 없음":
            return None
        return NotificationDraft(
            kind="custom",
            priority=2,
            dedupe_key="renderer",
            text_html="<b>문구</b>",
            reply_markup=BUTTONS,
            chat_id=42,
            approval_id="apr_1",  # 이것이 있어야 outbox가 승인 버튼을 붙인다
            event_id=999,
            expires_at=record.ts + timedelta(hours=1),
        )

    async with _ledger(settings, clock) as db:
        reader, bus, outbox = EventReader(db), _Bus(), _Outbox()
        writer = EventWriter(reader, bus)
        writer.bind_notifier(outbox, render)
        plain = STARTED.model_copy(update={"summary_ko": "문구 없음"})
        ids = await _append(db, writer, STARTED, STOPPING, plain)

        assert rendered == [await reader.get(ids[0]), await reader.get(ids[2])]
        custom, default = (draft for _, draft in outbox.calls)
        assert custom == NotificationDraft(
            kind="custom",
            priority=2,
            dedupe_key=f"evt:{ids[0]}",
            text_html="<b>문구</b>",
            reply_markup=BUTTONS,
            chat_id=42,
            approval_id="apr_1",
            event_id=ids[0],
            expires_at=NOW + timedelta(hours=1),
        )
        assert default.text_html == "<b>system.trader_started</b>\n문구 없음"
        assert (default.dedupe_key, default.event_id) == (f"evt:{ids[2]}", ids[2])
        assert _render_failures(log_records) == []  # `None`은 "기본 문구로"라는 뜻이다
        await bus.aclose()


def _raises(record: EventRecord) -> NotificationDraft | None:
    raise KeyError("문구 표에 없는 값")


def _too_long(record: EventRecord) -> NotificationDraft | None:
    """`model_copy`는 검증하지 않는다. 이대로 넣으면 outbox의 CHECK가 트랜잭션을 되돌린다."""
    return _default_draft(record.id).model_copy(update={"text_html": "가" * 5000})


def _bare_text(record: EventRecord) -> Any:
    return "<b>문구</b>"


@virtual
@pytest.mark.parametrize("render", [_raises, _too_long, _bare_text])
async def test_failing_renderer_does_not_undo_the_cause(
    clock: VirtualClock,
    settings: TraderSettings,
    log_records: list[logging.LogRecord],
    render: EventRenderer,
) -> None:
    """문구의 버그 하나로 체결 기록이나 거래 정지가 되돌려지면 안 된다."""
    async with _ledger(settings, clock) as db:
        kv, reader, bus, outbox = SqliteKvRepo(db), EventReader(db), _Bus(), _Outbox()
        writer = EventWriter(reader, bus)
        writer.bind_notifier(outbox, render)

        async def fn(tx: Tx) -> int:
            await kv.put(tx, "test", "원인", True)
            return await writer.append(tx, STARTED)

        event_id = await db.write(fn)

        assert await kv.get("test", "원인") is True
        assert bus.published == [await reader.get(event_id)]
        assert [draft for _, draft in outbox.calls] == [_default_draft(event_id)]
        (error,) = _render_failures(log_records)
        assert error.levelno == logging.ERROR
        assert "system.trader_started" in error.getMessage()
        await bus.aclose()


@virtual
async def test_failed_enqueue_takes_the_event_with_it(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    async with _ledger(settings, clock) as db:
        reader, bus = EventReader(db), _Bus()
        writer = EventWriter(reader, bus)
        writer.bind_notifier(_BrokenOutbox())
        with pytest.raises(ContractError, match="outbox"):
            await _append(db, writer, STARTED)
        assert await reader.bounds() == (0, 0)
        assert bus.published == []
        await bus.aclose()


def test_priority_of_the_default_text() -> None:
    assert NOTIFY_PRIORITY == {
        Severity.CRITICAL: 0,
        Severity.ERROR: 1,
        Severity.WARNING: 3,
        Severity.NOTICE: 5,
        Severity.INFO: 6,
        Severity.DEBUG: 9,
    }


# --------------------------------------------------------------------------- 읽기

SEVERITIES = tuple(Severity)


def _varied(n: int) -> NewEvent:
    """봉투의 값이 서로 다른 주기로 도는 이벤트. 조건을 어떻게 묶어도 맞는 것과 아닌 것이 있다."""
    payloads: tuple[EventPayload, ...] = (
        TraderStopping(reason="a"),
        DashboardLogin(username="kim", ok=True, ip=None),
        NotifyDropped(kind="k", count=n + 1, reason="b"),
        ConfigWarning(code=ConfigWarningCode.PROBE_NEVER_RUN),
        TraderStopping(reason="c"),
    )
    return NewEvent(
        payload=payloads[n % 5],
        summary_ko=f"{n}번째",
        severity=SEVERITIES[n // 2 % 6],
        symbol=(None, "005930", "000660")[n % 3],
        subject=(None, "주문-1")[n % 2],
        correlation=(None, "run-1", "run-2")[n // 5 % 3],
        trade_date=(None, D0, D_NEXT, D0)[n // 7 % 4],
    )


def _matches(flt: EventFilter, record: EventRecord) -> bool:
    return (
        (flt.topics is None or record.topic in flt.topics)
        and (flt.types is None or record.type in flt.types)
        and (
            flt.min_severity is None
            or SEVERITIES.index(record.severity) >= SEVERITIES.index(flt.min_severity)
        )
        and flt.symbol in (None, record.symbol)
        and flt.subject in (None, record.subject)
        and flt.correlation in (None, record.correlation)
        and flt.trade_date in (None, record.trade_date)
    )


async def _fill(db: Database, count: int) -> tuple[EventRecord, ...]:
    """`count`건을 넣고 원장에 있어야 할 모습 그대로 돌려준다. id 오름차순."""
    bus = _Bus()
    await _append(db, EventWriter(EventReader(db), bus), *map(_varied, range(count)))
    await bus.aclose()
    return tuple(bus.published)


@virtual
async def test_reader_after_bounds_page(clock: VirtualClock, settings: TraderSettings) -> None:
    async with _ledger(settings, clock) as db:
        reader = EventReader(db)
        assert await reader.bounds() == (0, 0)
        assert await reader.after(0) == ()
        assert (await reader.page()).items == ()

        stored = await _fill(db, 150)
        first, last = stored[0].id, stored[-1].id

        assert await reader.bounds() == (first, last)
        assert await reader.get(first) == stored[0]
        assert await reader.get(last + 1) is None
        assert await reader.after(0) == stored
        assert await reader.after(first + 9, 5) == stored[10:15]
        assert await reader.after(first + 9, 1) == stored[10:11]
        assert await reader.after(last) == ()
        wanted = tuple(r for r in stored if r.id > first + 9 and r.topic in ("notify", "security"))
        assert await reader.after(first + 9, topics=("notify", "security")) == wanted
        assert await reader.after(first + 9, topics={"notify", "security"}) == wanted
        assert await reader.after(0, topics=()) == ()
        with pytest.raises(ContractError):
            await reader.after(0, 0)

        # 네 변형을 모든 조건의 조합으로 파이썬 필터와 견준다.
        matched = 0
        for topics, types, severity, symbol, subject, correlation, day in product(
            (None, ("system",), ("system", "notify")),
            (None, ("system.trader_stopping", "security.dashboard_login")),
            (None, Severity.WARNING),
            (None, "005930"),
            (None, "주문-1"),
            (None, "run-1"),
            (None, D0),
        ):
            flt = EventFilter(
                topics=topics,
                types=types,
                min_severity=severity,
                symbol=symbol,
                subject=subject,
                correlation=correlation,
                trade_date=day,
            )
            page = await reader.page(flt, None, 200)
            assert page.items == tuple(r for r in reversed(stored) if _matches(flt, r)), flt
            assert page.next_cursor is None
            matched += bool(page.items)
        assert matched > 150  # 빈 결과끼리 같다고 통과하지 않는다


@virtual
async def test_page_cursor_walk(clock: VirtualClock, settings: TraderSettings) -> None:
    async with _ledger(settings, clock) as db:
        reader = EventReader(db)
        stored = await _fill(db, 60)
        for flt in (
            None,
            EventFilter(correlation="run-1"),
            EventFilter(symbol="005930"),
            EventFilter(trade_date=D0),
        ):
            expected = [r for r in reversed(stored) if _matches(flt or EventFilter(), r)]
            for limit in (1, 7, len(expected)):
                walked: list[EventRecord] = []
                cursor: str | None = None
                while len(walked) < len(expected):
                    page = await reader.page(flt, cursor, limit)
                    assert len(page.items) == min(limit, len(expected) - len(walked))
                    walked += page.items
                    cursor = page.next_cursor
                assert walked == expected
                assert cursor is None  # 마지막 쪽이 꽉 차도 빈 쪽을 더 부르지 않는다
        for bad_cursor, limit in ((None, 0), (None, 201), ("쓰레기", 10), ("WyJhIl0", 10)):
            with pytest.raises(ContractError):
                await reader.page(None, bad_cursor, limit)


class _Spy:
    """실행된 문장을 적는 `Reader`."""

    def __init__(self, inner: Reader, used: list[Stmt]) -> None:
        self._inner = inner
        self._used = used

    async def one(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Row | None:
        return await self._inner.one(stmt, params)

    async def all(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> list[Row]:
        self._used.append(stmt)
        return await self._inner.all(stmt, params)

    async def scalar(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Any:
        return await self._inner.scalar(stmt, params)


@virtual
async def test_page_uses_the_most_selective_index(
    clock: VirtualClock, settings: TraderSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with _ledger(settings, clock) as db:
        used: list[Stmt] = []
        inner = db.reader()
        monkeypatch.setattr(db, "reader", lambda tx=None, *, tail=False: _Spy(inner, used))
        reader = EventReader(db)
        run, symbol, day = "run-1", "005930", D0
        cases = [
            (EventFilter(correlation=run, symbol=symbol, trade_date=day), "ix_events_correlation"),
            (EventFilter(symbol=symbol, trade_date=day), "ix_events_symbol"),
            (EventFilter(trade_date=day), "ix_events_day"),
            (EventFilter(topics=("system",)), None),
        ]
        for flt, _ in cases:
            await reader.page(flt)
        assert [stmt.index for stmt in used] == [index for _, index in cases]


@virtual
async def test_tail_reader_sees_commits_and_pruning(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    """api는 trader가 쓰는 동안 전용 연결로 읽는다. 보존 정리는 앞쪽 행을 지운다."""
    async with (
        _ledger(settings, clock) as db,
        _ledger(settings, clock, LedgerRole.API, tail=True) as api,
    ):
        tail = EventReader(api, use_tail=True)
        stored = await _fill(db, 10)
        assert await tail.after(0) == stored

        with closing(sqlite3.connect(settings.ledger_path)) as conn, conn:
            conn.execute("DELETE FROM events WHERE id < ?", (stored[4].id,))
        assert await tail.bounds() == (stored[4].id, stored[-1].id)
        assert await tail.get(stored[0].id) is None
        assert await tail.after(0) == stored[4:]


@virtual
async def test_insert_ignores_the_id_of_the_record(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    async with _ledger(settings, clock) as db:
        reader = EventReader(db)
        record = to_record(STOPPING, event_id=77, ts=NOW)
        event_id = await db.write(lambda tx: reader.insert(tx, record))
        assert event_id != 77
        assert await reader.after(0) == (record.model_copy(update={"id": event_id}),)


# --------------------------------------------------------------------------- 문장


def test_registered_statements_fit_the_schema(settings: TraderSettings) -> None:
    # 문장은 모듈을 import할 때 등록된다. 세 모듈 모두 위에서 import했다.
    assert {"commands", "eventlog", "kv"} <= {stmt.owner for stmt in all_statements()}
    with closing(sqlite3.connect(settings.ledger_path)) as conn:
        assert explain_all(conn) == ()


# --------------------------------------------------------------------------- 포트


@pytest.mark.parametrize(
    ("port", "implementation"),
    [
        (EventRepo, EventReader),
        (EventPublisher, EventWriter),
        (KvRepo, SqliteKvRepo),
        (TradingStateRepo, SqliteTradingStateRepo),
        (CommandRepo, SqliteCommandRepo),
        (AuditRepo, SqliteAuditRepo),
    ],
)
def test_signatures_match_the_port(port: type, implementation: type) -> None:
    """부르는 쪽은 포트만 본다. 기본값(한 번에 읽는 수 등)이 어긋나도 mypy는 알아채지 못한다."""
    methods = [name for name, value in vars(port).items() if inspect.isfunction(value)]
    checked = [name for name in methods if not name.startswith("_")]
    assert checked
    for name in checked:
        expected = inspect.signature(getattr(port, name))
        assert inspect.signature(getattr(implementation, name)) == expected, name

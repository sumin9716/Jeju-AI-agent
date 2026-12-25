"""원장 열기와 쓰기 트랜잭션: 커밋·롤백, 경합 재시도, 내구성, 취소, 장애(storage.md 5.1~5.3절)."""

import asyncio
import logging
import shutil
import sqlite3
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterator, Sequence
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import aiosqlite
import pytest

from kiwoom_agent.core.clock import WallClock
from kiwoom_agent.core.errors import (
    AgentError,
    ConfigError,
    ContractError,
    LedgerUnavailableError,
    SchemaMismatchError,
    StaleStateError,
    WriteNotAllowedError,
)
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage import db as db_module
from kiwoom_agent.storage import sqlreg
from kiwoom_agent.storage.db import (
    ConnectFn,
    Database,
    DbStats,
    LedgerTx,
    Reader,
    RepoBase,
    WalCheckpoint,
    as_database,
    as_ledger_tx,
)
from kiwoom_agent.storage.guard import LedgerRole
from kiwoom_agent.storage.migrate import migrate
from kiwoom_agent.storage.sqlreg import register
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

PUT = register(
    "kv.test_write_put",
    "INSERT INTO kv (namespace, key, value_json, updated_at)"
    " VALUES ('test', :key, :value_json, '2026-12-23T00:00:00.000000Z')",
)
ADD = register("kv.test_write_add", f"{PUT.sql} ON CONFLICT DO NOTHING")
SET = register(
    "kv.test_write_set",
    f"{PUT.sql} ON CONFLICT (namespace, key) DO UPDATE SET value_json = excluded.value_json"
    " RETURNING key, value_json",
)
TOUCH = register("kv.test_write_touch", "UPDATE kv SET value_json = '0' WHERE namespace = 'test'")
KEYS = register("kv.test_write_keys", "SELECT key FROM kv WHERE namespace = 'test' ORDER BY key")
VALUE = register(
    "kv.test_write_value", "SELECT value_json, key FROM kv WHERE namespace = 'test' AND key = :key"
)
ORPHAN = register(
    "reference.test_write_orphan",
    "INSERT INTO watchlist_entries (symbol, trade_date, rank, role)"
    " VALUES ('005930', '2026-12-23', 1, 'core')",
)

BEGIN, COMMIT, ROLLBACK, SETTLE = "BEGIN IMMEDIATE", "COMMIT", "ROLLBACK", "SELECT 1"
FULL, NORMAL = "PRAGMA synchronous = FULL", "PRAGMA synchronous = NORMAL"
CHECKPOINT = "PRAGMA wal_checkpoint(TRUNCATE)"

type Work[T] = Callable[[LedgerTx], Awaitable[T]]


class Wire:
    """`connect` 자리에 끼어 쓰기 연결을 지켜본다. `before`는 문장을 보내기 직전에 불린다."""

    def __init__(self, connect: ConnectFn = tracked_connect) -> None:
        self.before: Callable[[str], None] = lambda _sql: None
        self.sent: list[str] = []
        self.live = 0
        self.opened = 0
        self._connect = connect
        self._writer: aiosqlite.Connection | None = None

    async def connect(self, database: str, **kwargs: Any) -> aiosqlite.Connection:
        conn = await self._connect(database, **kwargs)
        self.opened += 1
        self.live += 1
        close = conn.close

        async def closing_one() -> None:
            try:
                await close()
            finally:
                self.live -= 1

        vars(conn)["close"] = closing_one
        if database.endswith("?mode=rw"):
            for name in ("execute", "execute_fetchall"):
                vars(conn)[name] = self._watched(getattr(conn, name))
            self._writer = conn
        return conn

    def _watched(self, send: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        async def sending(sql: str, *params: Any) -> Any:
            self.sent.append(sql)
            self.before(sql)
            return await send(sql, *params)

        return sending

    @property
    def writer(self) -> aiosqlite.Connection:
        assert self._writer is not None
        return self._writer

    async def synchronous(self) -> int:
        """쓰기 연결의 지금 `synchronous`. 1 = NORMAL, 2 = FULL."""
        rows = list(await self.writer.execute_fetchall("PRAGMA synchronous"))
        return int(rows[0][0])


def ledger_settings(tmp_path: Path, **overrides: object) -> TraderSettings:
    """잠금 경합에서 SQLite가 벽시계로 기다리지 않는 설정."""
    base: dict[str, object] = {
        "KIWOOM_ENV": "sim",
        "DATA_DIR": tmp_path / "data",
        "SQLITE_BUSY_TIMEOUT_MS": 0,
    }
    return TraderSettings.from_mapping(base | overrides)


def migrated(tmp_path: Path, clock: WallClock, **overrides: object) -> TraderSettings:
    settings = ledger_settings(tmp_path, **overrides)
    migrate(settings, wall=clock, ids=SystemIdFactory())
    return settings


@asynccontextmanager
async def opened(
    settings: TraderSettings,
    clock: VirtualClock,
    *,
    role: LedgerRole = LedgerRole.TRADER,
    connect: ConnectFn = tracked_connect,
    tail: bool = False,
) -> AsyncIterator[Database]:
    db = Database(settings, role=role, clock=clock, wall=clock, connect=connect, tail=tail)
    await db.open()
    try:
        yield db
    finally:
        await db.close()


async def write[T](
    db: Database, use: Work[T], *, durable: bool = False, critical: bool = False
) -> T:
    async def fn(tx: Tx) -> T:
        return await use(as_ledger_tx(tx))

    return await db.write(fn, durable=durable, critical=critical)


def putting(key: str) -> Work[int]:
    async def use(tx: LedgerTx) -> int:
        return await tx.run(PUT, {"key": key, "value_json": "1"})

    return use


async def keys(reader: Reader) -> list[str]:
    return [row["key"] for row in await reader.all(KEYS)]


@contextmanager
def rival(settings: TraderSettings) -> Iterator[sqlite3.Connection]:
    """다른 프로세스처럼 쓰기 잠금을 쥔 연결."""
    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def locked(name: str = "SQLITE_BUSY") -> sqlite3.OperationalError:
    error = sqlite3.OperationalError("database is locked")
    error.sqlite_errorcode = getattr(sqlite3, name)
    error.sqlite_errorname = name
    return error


def events(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [event for record in caplog.records if (event := getattr(record, "event", None))]


# --------------------------------------------------------------------------- 커밋과 롤백


@virtual
async def test_commit_returns_value_and_is_visible_after(
    tmp_path: Path, clock: VirtualClock
) -> None:
    async with opened(migrated(tmp_path, clock), clock) as db:

        async def use(tx: LedgerTx) -> str:
            await tx.run(PUT, {"key": "a", "value_json": "1"})
            assert await keys(db.reader(tx)) == ["a"]  # 자기 쓰기는 보인다
            assert await keys(db.reader()) == []  # 읽기 연결은 커밋된 것만 본다
            return "끝"

        assert await write(db, use) == "끝"
        assert await keys(db.reader()) == ["a"]
        assert db.stats() == DbStats(
            writes=1, busy_retries=0, failures=0, last_tx_ms=0, max_tx_ms=0
        )


@virtual
async def test_statement_results(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(migrated(tmp_path, clock), clock) as db:

        async def use(tx: LedgerTx) -> None:
            first = await tx.insert(ADD, {"key": "a", "value_json": "1"})
            second = await tx.insert(ADD, {"key": "b", "value_json": "1"})
            assert first is not None
            assert second == first + 1
            assert await tx.insert(ADD, {"key": "a", "value_json": "9"}) is None
            assert await tx.run(ADD, {"key": "a", "value_json": "9"}) == 0
            assert await tx.returning(SET, {"key": "a", "value_json": "2"}) == [
                {"key": "a", "value_json": "2"}
            ]
            more = [{"key": key, "value_json": "3"} for key in ("b", "c", "d")]
            assert await tx.run_many(ADD, more) == 2
            assert await tx.run_many(ADD, []) == 0
            assert await tx.run(TOUCH) == 4

        await write(db, use)
        reader = db.reader()
        assert await reader.one(VALUE, {"key": "a"}) == {"value_json": "0", "key": "a"}
        assert await reader.scalar(VALUE, {"key": "a"}) == "0"
        assert await reader.one(VALUE, {"key": "z"}) is None
        assert await reader.scalar(VALUE, {"key": "z"}) is None
        assert await keys(reader) == ["a", "b", "c", "d"]
        assert (await reader.one(KEYS), await reader.scalar(KEYS)) == ({"key": "a"}, "a")


class LateWall:
    """업무 시각보다 세 시간 앞선 벽시계."""

    def __init__(self, clock: VirtualClock) -> None:
        self._clock = clock

    def wall_now(self) -> datetime:
        return self._clock.now() + timedelta(hours=3)

    def wall_monotonic(self) -> float:
        return self._clock.monotonic()


@virtual
async def test_transaction_times_are_taken_at_begin(tmp_path: Path, clock: VirtualClock) -> None:
    """잠금을 기다렸거나 다시 시도했으면 그 뒤의 시각이다. 먼저 커밋된 것보다 이르면 안 된다."""
    settings = migrated(tmp_path, clock)
    wire = Wire()
    failures = [locked()]
    seen: list[tuple[datetime, datetime]] = []

    def fail_once(sql: str) -> None:
        if failures and sql == COMMIT:
            raise failures.pop()

    async def holding(tx: LedgerTx) -> None:
        await clock.sleep(0.2)

    async def use(tx: LedgerTx) -> None:
        await clock.sleep(0.05)
        seen.append((tx.now, tx.wall))

    db = Database(
        settings, role=LedgerRole.TRADER, clock=clock, wall=LateWall(clock), connect=wire.connect
    )
    await db.open()
    wire.before = fail_once
    start = clock.now()
    async with opened(settings, clock) as other, asyncio.TaskGroup() as group:
        group.create_task(write(other, holding))
        await clock.sleep(0.1)
        group.create_task(write(db, use))
    begun = [start + timedelta(seconds=at) for at in (0.2, 0.3)]  # 0.25에 밀려 0.05를 쉬었다
    assert seen == [(at, at + timedelta(hours=3)) for at in begun]
    await db.close()


@pytest.mark.parametrize("error", [ValueError("업무"), StaleStateError(), ContractError("규칙")])
@virtual
async def test_exception_rolls_back_and_connection_reusable(
    tmp_path: Path, clock: VirtualClock, error: Exception
) -> None:
    hooks: list[str] = []
    async with opened(migrated(tmp_path, clock), clock) as db:

        async def use(tx: LedgerTx) -> None:
            await putting("a")(tx)
            tx.after_commit(lambda: hooks.append("a"))
            raise error

        with pytest.raises(type(error)) as caught:
            await write(db, use)
        assert caught.value is error
        assert (await keys(db.reader()), hooks) == ([], [])

        await write(db, putting("b"))
        assert await keys(db.reader()) == ["b"]
        assert (db.stats().writes, db.stats().failures) == (1, 0)


# 동기 콜백은 취소를 받을 수 없다. 콜백이 올린 `CancelledError`는 언제나 남의 취소다(취소된
# Future의 `result()`).
BUGS = [
    pytest.param(RuntimeError("콜백의 버그"), id="error"),
    pytest.param(asyncio.CancelledError(), id="cancelled"),
]


@pytest.mark.parametrize("bug", BUGS)
@virtual
async def test_after_commit_hooks_order_and_isolation(
    tmp_path: Path, clock: VirtualClock, caplog: pytest.LogCaptureFixture, bug: BaseException
) -> None:
    calls: list[str] = []
    async with opened(migrated(tmp_path, clock), clock) as db:

        def committed(name: str) -> Callable[[], None]:
            def hook() -> None:
                with closing(sqlite3.connect(db.path)) as other:
                    rows = other.execute("SELECT key FROM kv WHERE namespace = 'test'").fetchall()
                calls.append(f"{name} {rows}")

            return hook

        def broken() -> None:
            calls.append("broken")
            raise bug

        async def use(tx: LedgerTx) -> str:
            tx.after_commit(committed("first"))
            tx.after_commit(broken)
            tx.after_commit(committed("last"))
            await putting("a")(tx)
            assert calls == []
            return "끝"

        assert await write(db, use) == "끝"
    assert calls == ["first [('a',)]", "broken", "last [('a',)]"]
    assert events(caplog) == ["db_after_commit_failed"]


@virtual
async def test_writes_do_not_interleave(tmp_path: Path, clock: VirtualClock) -> None:
    order: list[str] = []
    async with opened(migrated(tmp_path, clock), clock) as db:

        def stepping(name: str) -> Work[None]:
            async def use(tx: LedgerTx) -> None:
                order.append(f"{name} 시작")
                await putting(name)(tx)
                await clock.sleep(0.01)  # 다른 쓰기가 끼어들 틈
                tx.after_commit(lambda: order.append(f"{name} 훅"))
                order.append(f"{name} 끝")

            return use

        async with asyncio.TaskGroup() as group:
            for name in ("a", "b", "c"):
                group.create_task(write(db, stepping(name)))
        assert await keys(db.reader()) == ["a", "b", "c"]
    assert order == [f"{name} {step}" for name in "abc" for step in ("시작", "끝", "훅")]


@virtual
async def test_reentrant_write_is_contract_error(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(migrated(tmp_path, clock), clock) as db:

        def again() -> list[Coroutine[Any, Any, object]]:
            return [write(db, putting("b")), db.close(), db.self_check(), db.wal_checkpoint()]

        async def use(tx: LedgerTx) -> None:
            await putting("a")(tx)
            for attempt in again():
                with pytest.raises(ContractError, match="쓰기 락"):
                    await attempt
            # 기한을 걸면 자식 태스크가 부른다. `fn`이 그것을 기다리므로 똑같이 교착이다.
            for attempt in again():
                with pytest.raises(ContractError, match="쓰기 락"):
                    await clock.wait_for(attempt, 1.0)

        await write(db, use)  # 거부된 것만 실패하고 바깥 트랜잭션은 이어진다
        await write(db, putting("c"))
        assert await keys(db.reader()) == ["a", "c"]
        assert clock.monotonic() == 0
        assert db_module._INSIDE.get() == ()  # 오래 사는 태스크에 끝난 트랜잭션이 쌓이지 않는다


@virtual
async def test_reentry_is_seen_through_another_ledger(tmp_path: Path, clock: VirtualClock) -> None:
    async with (
        opened(migrated(tmp_path / "one", clock), clock) as one,
        opened(migrated(tmp_path / "two", clock), clock) as two,
    ):

        async def back(tx: LedgerTx) -> None:
            await putting("b")(tx)
            with pytest.raises(ContractError, match="쓰기 락"):
                await clock.wait_for(write(one, putting("c")), 1.0)

        async def use(tx: LedgerTx) -> None:
            await putting("a")(tx)
            await write(two, back)  # 다른 원장의 락은 다른 것이다

        await write(one, use)
        assert await keys(one.reader()) == ["a"]
        assert await keys(two.reader()) == ["b"]


@virtual
async def test_tasks_from_a_finished_transaction_may_write(
    tmp_path: Path, clock: VirtualClock
) -> None:
    """막는 것은 트랜잭션이 열려 있는 동안뿐이다. 그 안에서 만들어졌어도 끝난 뒤에는 쓴다."""
    over = asyncio.Event()
    started: list[asyncio.Task[int]] = []

    async def later() -> int:
        await over.wait()
        return await write(db, putting("later"))

    async def use(tx: LedgerTx) -> None:
        await putting("a")(tx)
        started.append(asyncio.create_task(later()))
        tx.after_commit(lambda: started.append(asyncio.create_task(write(db, putting("hook")))))

    async with opened(migrated(tmp_path, clock), clock) as db:
        await write(db, use)
        over.set()
        assert await asyncio.gather(*started) == [1, 1]
        assert await keys(db.reader()) == ["a", "hook", "later"]


@virtual
async def test_transaction_is_closed_before_its_commit_is_sent(
    tmp_path: Path, clock: VirtualClock
) -> None:
    """`fn`이 두고 간 태스크의 문장이 `COMMIT` 뒤에 줄을 서면 트랜잭션 없이 홀로 커밋된다."""
    wire = Wire()
    late: list[asyncio.Task[int]] = []

    async def use(tx: LedgerTx) -> None:
        def meddle(sql: str) -> None:
            if sql == COMMIT:
                late.append(asyncio.create_task(putting("b")(tx)))

        await putting("a")(tx)
        wire.before = meddle

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        await write(db, use)
        with pytest.raises(ContractError, match="끝난 트랜잭션"):
            await late[0]
        assert await keys(db.reader()) == ["a"]


# --------------------------------------------------------------------------- 경합


@pytest.mark.parametrize(
    ("critical", "attempts", "waited_s"), [(False, 3, 0.25), (True, 9, 0.05 + 0.2 + 0.8 * 6)]
)
@virtual
async def test_busy_retries_whole_closure(
    tmp_path: Path, clock: VirtualClock, critical: bool, attempts: int, waited_s: float
) -> None:
    """커밋이 번번이 밀리면 `fn`을 처음부터 다시 부르고, 시도를 다 쓰면 원장 장애다."""
    wire = Wire()
    seen: list[list[str]] = []
    hooks: list[str] = []

    def never_commit(sql: str) -> None:
        if sql == COMMIT:
            raise locked()

    async def use(tx: LedgerTx) -> None:
        seen.append(await keys(tx))
        await putting("a")(tx)
        tx.after_commit(lambda: hooks.append("a"))

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        wire.before = never_commit
        started = clock.monotonic()
        with pytest.raises(LedgerUnavailableError, match=f"{attempts}회 시도"):
            await write(db, use, critical=critical)
        assert clock.monotonic() - started == pytest.approx(waited_s)
        assert seen == [[]] * attempts  # 매번 깨끗한 원장에서 다시 시작했다
        assert (await keys(db.reader()), hooks) == ([], [])
        assert db.stats() == DbStats(
            writes=0, busy_retries=attempts - 1, failures=1, last_tx_ms=0, max_tx_ms=0
        )

        wire.before = lambda _sql: None
        await write(db, putting("b"))
        assert await keys(db.reader()) == ["b"]


@pytest.mark.parametrize(
    ("critical", "attempts", "waited_s"), [(False, 3, 0.25), (True, 9, 0.05 + 0.2 + 0.8 * 6)]
)
@virtual
async def test_rival_holding_the_lock_exhausts_attempts(
    tmp_path: Path, clock: VirtualClock, critical: bool, attempts: int, waited_s: float
) -> None:
    """다른 연결이 잠금을 쥐고 있으면 `BEGIN IMMEDIATE`부터 막혀 `fn`은 불리지 않는다."""
    wire = Wire()
    settings = migrated(tmp_path, clock)

    async def use(tx: LedgerTx) -> None:
        raise AssertionError("잠금 없이 불렸다")

    async with opened(settings, clock, connect=wire.connect) as db:
        with rival(settings), pytest.raises(LedgerUnavailableError):
            await write(db, use, critical=critical)
        assert wire.sent.count(BEGIN) == attempts
        assert clock.monotonic() == pytest.approx(waited_s)
        assert db.stats().busy_retries == attempts - 1


@virtual
async def test_busy_ends_while_waiting(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    async with opened(settings, clock) as db:
        with rival(settings) as holder:

            async def release() -> None:
                await clock.sleep(0.03)
                holder.execute("ROLLBACK")

            async with asyncio.TaskGroup() as group:
                group.create_task(release())
                assert await write(db, putting("a")) == 1
        assert await keys(db.reader()) == ["a"]
        assert clock.monotonic() == pytest.approx(0.05)
        assert (db.stats().busy_retries, db.stats().failures) == (1, 0)


@pytest.mark.parametrize("error", ["SQLITE_BUSY", "SQLITE_BUSY_SNAPSHOT", "SQLITE_LOCKED"])
@pytest.mark.parametrize(
    ("statement", "calls"), [(BEGIN, 1), ("INSERT INTO kv", 2), ("SELECT key", 2), (COMMIT, 2)]
)
@virtual
async def test_only_the_committed_attempt_counts(
    tmp_path: Path, clock: VirtualClock, statement: str, calls: int, error: str
) -> None:
    """어느 문장이 잠금에 밀렸든 처음부터 다시 하고, 훅은 커밋된 시도의 것만 부른다."""
    wire = Wire()
    failures = [locked(error)]
    called, hooks = 0, list[int]()

    def fail_once(sql: str) -> None:
        if failures and sql.startswith(statement):
            raise failures.pop()

    async def use(tx: LedgerTx) -> int:
        nonlocal called
        called += 1
        attempt = called
        tx.after_commit(lambda: hooks.append(attempt))
        await putting("a")(tx)
        assert await keys(tx) == ["a"]
        return attempt

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        wire.before = fail_once
        assert await write(db, use) == calls
        assert await keys(db.reader()) == ["a"]
        assert (db.stats().writes, db.stats().busy_retries) == (1, 1)
    assert hooks == [calls]


@virtual
async def test_order_of_writes_survives_a_retry(tmp_path: Path, clock: VirtualClock) -> None:
    """재시도를 기다리는 동안 뒤에 온 쓰기가 앞지르지 못한다."""
    settings = migrated(tmp_path, clock)
    order: list[str] = []

    def noting(name: str) -> Work[None]:
        async def use(tx: LedgerTx) -> None:
            tx.after_commit(lambda: order.append(name))

        return use

    async with opened(settings, clock) as db:
        with rival(settings) as holder:
            async with asyncio.TaskGroup() as group:
                group.create_task(write(db, noting("first")))
                await clock.sleep(0.01)
                holder.execute("ROLLBACK")
                group.create_task(write(db, noting("second")))  # 지금은 잠금이 풀려 있다
    assert order == ["first", "second"]


# --------------------------------------------------------------------------- 장애


@pytest.mark.parametrize("bug", BUGS)
@virtual
async def test_critical_failure_calls_listener_once(
    tmp_path: Path, clock: VirtualClock, caplog: pytest.LogCaptureFixture, bug: BaseException
) -> None:
    heard: list[LedgerUnavailableError] = []

    def broken(error: LedgerUnavailableError) -> None:
        heard.append(error)
        raise bug

    settings = migrated(tmp_path, clock)
    async with opened(settings, clock) as db:
        with rival(settings):
            with pytest.raises(LedgerUnavailableError):
                await write(db, putting("a"), critical=True)  # 리스너가 없어도 된다

            db.set_fault_listener(heard.append)
            with pytest.raises(LedgerUnavailableError) as caught:
                await write(db, putting("a"), critical=True)
            assert heard == [caught.value]
            with pytest.raises(LedgerUnavailableError):
                await write(db, putting("a"))
            assert len(heard) == 1

            db.set_fault_listener(broken)
            with pytest.raises(LedgerUnavailableError) as caught:
                await write(db, putting("a"), critical=True)
            assert heard[1:] == [caught.value]

        async def buggy(tx: LedgerTx) -> None:
            raise ContractError("원장 탓이 아니다")

        with pytest.raises(ContractError):
            await write(db, buggy, critical=True)
        assert await write(db, putting("a"), critical=True) == 1
        assert len(heard) == 2
        assert db.stats().failures == 4
    assert events(caplog) == ["db_fault_listener_failed"]


@virtual
async def test_rest_of_a_transaction_sqlite_gave_up_is_not_written(
    tmp_path: Path, clock: VirtualClock
) -> None:
    """디스크가 차면 SQLite가 트랜잭션을 스스로 되돌린다. 뒤의 문장이 따로 커밋되면 안 된다."""
    wire = Wire()

    async def use(tx: LedgerTx) -> None:
        await putting("before")(tx)
        with pytest.raises(LedgerUnavailableError, match="SQLITE_FULL"):
            await tx.run(PUT, {"key": "big", "value_json": f'"{"x" * 100_000}"'})
        for attempt in (putting("after")(tx), keys(tx)):
            with pytest.raises(LedgerUnavailableError, match="되돌렸"):
                await attempt

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        await wire.writer.execute_fetchall("PRAGMA max_page_count = 1")  # 지금 크기로 묶인다
        wire.sent.clear()
        with pytest.raises(LedgerUnavailableError, match="되돌렸"):
            await write(db, use)
        assert COMMIT not in wire.sent
        assert await keys(db.reader()) == []
        assert (db.stats().busy_retries, db.stats().failures) == (0, 1)

        await wire.writer.execute_fetchall("PRAGMA max_page_count = 100000")
        await write(db, putting("next"))
        assert await keys(db.reader()) == ["next"]


# --------------------------------------------------------------------------- 내구성


@virtual
async def test_durable_sets_full_then_restores(tmp_path: Path, clock: VirtualClock) -> None:
    wire = Wire()
    inside: list[int] = []

    async def measure(tx: LedgerTx) -> None:
        inside.append(await wire.synchronous())

    async def fail(tx: LedgerTx) -> None:
        await measure(tx)
        raise ValueError("업무 오류")

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        await write(db, measure)
        await write(db, measure, durable=True)
        assert await wire.synchronous() == 1
        with pytest.raises(ValueError, match="업무 오류"):
            await write(db, fail, durable=True)
        assert await wire.synchronous() == 1
    assert inside == [1, 2, 2]


@pytest.mark.parametrize("statement", [BEGIN, "INSERT INTO kv", COMMIT])
@virtual
async def test_durable_write_is_still_durable_after_a_retry(
    tmp_path: Path, clock: VirtualClock, statement: str
) -> None:
    """경합에 밀려 다시 한 커밋도 디스크까지 내려간다. 주문은 이 기록을 믿고 나간다."""
    wire = Wire()
    failures = [locked()]
    inside: list[int] = []

    def fail_once(sql: str) -> None:
        if failures and sql.startswith(statement):
            raise failures.pop()

    async def use(tx: LedgerTx) -> None:
        await putting("a")(tx)
        inside.append(await wire.synchronous())  # 트랜잭션 안에서는 바뀌지 않는다

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        wire.before = fail_once
        await write(db, use, durable=True, critical=True)
        assert db.stats().busy_retries == 1
        assert inside[-1] == 2
        assert await wire.synchronous() == 1


@virtual
async def test_failed_restore_does_not_undo_the_commit(
    tmp_path: Path, clock: VirtualClock, caplog: pytest.LogCaptureFixture
) -> None:
    wire = Wire()

    def refuse_normal(sql: str) -> None:
        if sql == NORMAL:
            raise locked()

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        wire.before = refuse_normal
        assert await write(db, putting("a"), durable=True) == 1
        assert await keys(db.reader()) == ["a"]
        assert db.stats().writes == 1
    assert events(caplog) == ["db_sync_restore_failed"]


# --------------------------------------------------------------------------- 취소


async def run_cancelled(
    wire: Wire,
    work: Coroutine[Any, Any, Any],
    statements: Sequence[str],
    *,
    every_task: bool = False,
) -> None:
    """`work`를 돌리며, 적힌 문장을 차례로 만날 때마다 그것을 보낸 순간 취소한다.

    `every_task`면 `asyncio.run`이 내려갈 때처럼 `work`가 안에서 만든 태스크까지 모두 취소한다.
    적힌 자리를 다 지나고 취소로 끝나야 한다.
    """
    left, passing, bystander = list(statements), wire.before, asyncio.current_task()

    def before(sql: str) -> None:
        if left and sql.startswith(left[0]):
            left.pop(0)
            for victim in asyncio.all_tasks() - {bystander} if every_task else {task}:
                victim.cancel()
        passing(sql)

    wire.before = before
    task = asyncio.create_task(work)
    await asyncio.wait((task,))
    wire.before = passing
    assert task.cancelled()
    assert left == []


# 보통의 aiosqlite 연결은 취소되면 문장이 도는 중에 돌아오고, 추적 연결은 끝난 뒤에 돌아온다.
CONNECTS = [
    pytest.param(aiosqlite.connect, id="aiosqlite"),
    pytest.param(tracked_connect, id="tracked"),
]


async def assert_clean(db: Database, wire: Wire, expected: list[str]) -> None:
    """남은 트랜잭션도 FULL도 없고, 다음 쓰기가 된다."""
    wire.before = lambda _sql: None
    assert not wire.writer.in_transaction
    assert await wire.synchronous() == 1
    assert await keys(db.reader()) == expected
    await write(db, putting("next"))
    assert await keys(db.reader()) == sorted([*expected, "next"])


@pytest.mark.parametrize("connect", CONNECTS)
@pytest.mark.parametrize(
    ("statements", "every_task"),
    [
        ([COMMIT], False),
        ([NORMAL], False),
        ([COMMIT, NORMAL], False),
        ([COMMIT], True),
        ([COMMIT, SETTLE, SETTLE, SETTLE], True),
        ([COMMIT, NORMAL, SETTLE], True),
    ],
    ids=lambda value: "+".join(value) if isinstance(value, list) else None,
)
@virtual
async def test_cancel_during_commit_keeps_commit(
    tmp_path: Path,
    clock: VirtualClock,
    connect: ConnectFn,
    statements: list[str],
    every_task: bool,
) -> None:
    wire = Wire(connect)
    hooks: list[str] = []

    async def use(tx: LedgerTx) -> None:
        await putting("a")(tx)
        tx.after_commit(lambda: hooks.append("a"))

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        work = write(db, use, durable=True)
        await run_cancelled(wire, work, statements, every_task=every_task)
        assert hooks == ["a"]
        assert db.stats().writes == 1
        await assert_clean(db, wire, ["a"])


@pytest.mark.parametrize("connect", CONNECTS)
@pytest.mark.parametrize(
    ("statements", "every_task", "fails"),
    [
        ([FULL], False, False),
        ([BEGIN], False, False),
        (["INSERT INTO kv"], False, False),
        (["INSERT INTO kv", SETTLE, ROLLBACK, NORMAL], False, False),
        ([ROLLBACK], False, True),
        ([SETTLE, ROLLBACK, NORMAL], False, True),
        ([FULL], True, False),
        ([BEGIN, SETTLE, SETTLE], True, False),
        (["INSERT INTO kv", SETTLE, ROLLBACK, SETTLE], True, False),
        ([ROLLBACK, SETTLE, NORMAL], True, True),
    ],
    ids=lambda value: "+".join(value) if isinstance(value, list) else None,
)
@virtual
async def test_cancel_before_commit_rolls_back(
    tmp_path: Path,
    clock: VirtualClock,
    connect: ConnectFn,
    statements: list[str],
    every_task: bool,
    fails: bool,
) -> None:
    """어느 문장에서 취소돼도 되돌리고 취소로 끝난다. `fn`의 오류를 되돌리던 중이어도 그렇다."""
    wire = Wire(connect)
    hooks: list[str] = []

    async def use(tx: LedgerTx) -> None:
        tx.after_commit(lambda: hooks.append("a"))
        await putting("a")(tx)
        if fails:
            raise ValueError("업무 오류")

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        work = write(db, use, durable=True)
        await run_cancelled(wire, work, statements, every_task=every_task)
        assert hooks == []
        assert db.stats().writes == 0
        await assert_clean(db, wire, [])


@pytest.mark.parametrize("every_task", [False, True])
@pytest.mark.parametrize(
    ("statement", "expected"), [(BEGIN, []), ("INSERT INTO kv", []), (COMMIT, ["a"])]
)
@virtual
async def test_cancelled_statement_is_judged_after_it_ended(
    tmp_path: Path, clock: VirtualClock, statement: str, expected: list[str], every_task: bool
) -> None:
    """취소를 받은 순간 문장은 아직 스레드에서 돌고 있다. 끝난 것을 보고 나서 판정한다."""
    wire = Wire(aiosqlite.connect)
    loop, ending = asyncio.get_running_loop(), threading.Event()
    hooks: list[str] = []

    def end_after(rounds: int) -> None:
        """취소가 전해지고, 서두르는 구현이라면 판정까지 마쳤을 만큼 루프가 돈 뒤에 놓아준다."""
        if rounds == 0:
            ending.set()
        else:
            loop.call_soon(end_after, rounds - 1)

    def before(sql: str) -> None:
        if sql.startswith(statement):
            end_after(20)

    def hold(sql: str) -> None:  # 작업 스레드에서, 문장을 시작할 때 불린다
        if sql.startswith(statement):
            ending.wait(10)

    async def use(tx: LedgerTx) -> None:
        tx.after_commit(lambda: hooks.append("a"))
        await putting("a")(tx)

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        await wire.writer.set_trace_callback(hold)
        wire.before = before
        await run_cancelled(wire, write(db, use), [statement], every_task=every_task)
        assert hooks == expected
        await assert_clean(db, wire, expected)


@pytest.mark.parametrize("connect", CONNECTS)
@pytest.mark.parametrize(
    ("statement", "expected"), [(BEGIN, []), ("INSERT INTO kv", []), (COMMIT, ["a"])]
)
@virtual
async def test_repeated_cancellation_cannot_hold_the_ledger(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn, statement: str, expected: list[str]
) -> None:
    """anyio의 취소 범위는 태스크가 나갈 때까지 루프가 돌 때마다 다시 취소한다."""
    wire = Wire(connect)
    loop, left = asyncio.get_running_loop(), 2_000  # 끝나지 않는 구현이 테스트까지 세우지 않게 한다
    hooks: list[str] = []

    def again() -> None:
        nonlocal left
        if left and not task.done():
            left -= 1
            task.cancel()
            loop.call_soon(again)

    def before(sql: str) -> None:
        if sql.startswith(statement):
            again()

    async def use(tx: LedgerTx) -> None:
        tx.after_commit(lambda: hooks.append("a"))
        await putting("a")(tx)

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        wire.before = before
        task = asyncio.create_task(write(db, use, durable=True))
        await asyncio.wait((task,))
        assert task.cancelled()
        assert hooks == expected
        assert wire.sent.count(SETTLE) <= 1  # 취소될 때마다 다시 확인하면 끝나지 않는다
        await assert_clean(db, wire, expected)


@pytest.mark.parametrize("fails", [False, True])
@virtual
async def test_control_statement_is_sent_even_if_its_task_never_started(
    tmp_path: Path, clock: VirtualClock, monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    """내려가는 루프가 모든 태스크를 취소하는 때가, 문장을 맡은 태스크의 첫걸음 앞이어도 된다."""
    wire = Wire(aiosqlite.connect)
    loop, bystander = asyncio.get_running_loop(), asyncio.current_task()
    look = vars(aiosqlite.Connection)["in_transaction"].fget
    hooks: list[str] = []
    ending = False

    def cancel_all() -> None:
        for victim in asyncio.all_tasks() - {bystander}:
            victim.cancel()

    def looking(conn: aiosqlite.Connection) -> bool:
        """쓰기는 COMMIT, ROLLBACK, `synchronous` 복원을 보내기 바로 앞에서 이것을 본다."""
        if ending:
            loop.call_soon(cancel_all)
        return bool(look(conn))

    async def use(tx: LedgerTx) -> None:
        nonlocal ending
        await putting("a")(tx)
        tx.after_commit(lambda: hooks.append("a"))
        ending = True
        if fails:
            raise ValueError("업무 오류")

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        monkeypatch.setattr(aiosqlite.Connection, "in_transaction", property(looking))
        task = asyncio.create_task(write(db, use, durable=True))
        await asyncio.wait((task,))
        ending = False
        assert task.cancelled()
        assert hooks == ([] if fails else ["a"])
        await assert_clean(db, wire, hooks)


@virtual
async def test_cancel_inside_fn_rolls_back(tmp_path: Path, clock: VirtualClock) -> None:
    wire = Wire()
    waiting = asyncio.Event()

    async def use(tx: LedgerTx) -> None:
        await putting("a")(tx)
        waiting.set()
        await asyncio.Event().wait()

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        task = asyncio.create_task(write(db, use, durable=True))
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await assert_clean(db, wire, [])


@virtual
async def test_cancel_outranks_a_failed_rollback(tmp_path: Path, clock: VirtualClock) -> None:
    """되돌리다 실패해도 취소는 취소로 끝난다. 남은 트랜잭션은 다음 쓰기가 실패하며 치운다."""
    wire = Wire()

    def refuse_rollback(sql: str) -> None:
        if sql == ROLLBACK:
            raise locked("SQLITE_IOERR")

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        wire.before = refuse_rollback
        await run_cancelled(wire, write(db, putting("a")), ["INSERT INTO kv"])
        assert wire.writer.in_transaction

        wire.before = lambda _sql: None
        with pytest.raises(LedgerUnavailableError):
            await write(db, putting("b"))
        await assert_clean(db, wire, [])


@pytest.mark.parametrize("every_task", [False, True])
@pytest.mark.parametrize("connect", CONNECTS)
@virtual
async def test_cancelled_commit_that_failed_is_rolled_back(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn, every_task: bool
) -> None:
    """COMMIT의 결과를 취소가 가렸어도 실패를 커밋으로 읽지 않는다."""
    wire = Wire(connect)
    hooks: list[str] = []

    async def use(tx: LedgerTx) -> None:
        # 외래 키 검사를 COMMIT으로 미루면 COMMIT이 실패하고 트랜잭션은 열린 채 남는다.
        await wire.writer.execute_fetchall("PRAGMA defer_foreign_keys = ON")
        await tx.run(ORPHAN)
        await putting("a")(tx)
        tx.after_commit(lambda: hooks.append("a"))

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        with pytest.raises(ContractError, match="FOREIGN KEY"):
            await write(db, use)
        await run_cancelled(wire, write(db, use), [COMMIT], every_task=every_task)
        assert (hooks, db.stats().writes) == ([], 0)
        await assert_clean(db, wire, [])


@pytest.mark.parametrize("cancelled", [False, True])
@pytest.mark.parametrize("connect", CONNECTS)
@virtual
async def test_commit_that_sqlite_undid_is_not_a_commit(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn, cancelled: bool
) -> None:
    """디스크가 차면 COMMIT이 실패하면서 트랜잭션도 사라진다. 취소와 겹쳐도 커밋으로 읽지 않는다."""
    wire = Wire(connect)
    hooks: list[str] = []

    async def use(tx: LedgerTx) -> None:
        await putting("a")(tx)
        tx.after_commit(lambda: hooks.append("a"))

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        send = wire.writer.execute_fetchall

        async def undone(sql: str, *params: Any) -> Any:
            if sql != COMMIT:
                return await send(sql, *params)
            await send(ROLLBACK)
            raise locked("SQLITE_IOERR_WRITE")

        vars(wire.writer)["execute_fetchall"] = undone
        if cancelled:
            await run_cancelled(wire, write(db, use), [ROLLBACK])
        else:
            with pytest.raises(LedgerUnavailableError, match="SQLITE_IOERR_WRITE"):
                await write(db, use)
        assert (hooks, db.stats().writes) == ([], 0)
        vars(wire.writer)["execute_fetchall"] = send
        await assert_clean(db, wire, [])


@virtual
async def test_cancelled_write_is_not_retried(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    async with opened(settings, clock) as db:
        with rival(settings):
            task = asyncio.create_task(write(db, putting("a"), critical=True))
            await clock.sleep(0.1)  # 두 번째 대기 중이다
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert clock.monotonic() == pytest.approx(0.1)
        assert (db.stats().busy_retries, db.stats().failures) == (2, 0)
        assert await write(db, putting("a")) == 1  # 락을 놓았다


@virtual
async def test_waiting_writer_cancelled_before_its_turn(
    tmp_path: Path, clock: VirtualClock
) -> None:
    async with opened(migrated(tmp_path, clock), clock) as db:

        async def slow(tx: LedgerTx) -> None:
            await putting("a")(tx)
            await clock.sleep(0.05)

        first = asyncio.create_task(write(db, slow))
        second = asyncio.create_task(write(db, putting("b")))
        await clock.sleep(0.01)
        second.cancel()
        await asyncio.wait((first, second))
        assert (first.cancelled(), second.cancelled()) == (False, True)
        await write(db, putting("c"))
        assert await keys(db.reader()) == ["a", "c"]


@virtual
async def test_write_waiting_for_another_connection_can_be_cancelled(
    tmp_path: Path, clock: VirtualClock
) -> None:
    """잠금을 쥔 쪽이 그 잠금을 기다리는 쓰기를 멈추고 끝나기를 기다린다.

    기다리던 `BEGIN`이 취소를 미루면 둘은 서로를 기다리며 멈춘다.
    """
    settings = migrated(tmp_path, clock)

    async def never(tx: LedgerTx) -> None:
        raise AssertionError("잠금 없이 불렸다")

    async def holding(tx: LedgerTx) -> None:
        await putting("a")(tx)
        waiting = asyncio.create_task(write(api, never))
        await clock.sleep(0.01)
        waiting.cancel()
        await asyncio.wait((waiting,))
        assert waiting.cancelled()
        with pytest.raises(TimeoutError):
            await clock.wait_for(write(api, never), 0.5)
        assert clock.monotonic() == pytest.approx(0.51)

    async def nothing(tx: LedgerTx) -> str:
        return "끝"

    async with (
        opened(settings, clock) as trader,
        opened(settings, clock, role=LedgerRole.API) as api,
    ):
        await write(trader, holding)
        assert await keys(trader.reader()) == ["a"]
        assert await write(api, nothing) == "끝"  # 놓친 차례가 뒤의 쓰기를 막지 않는다


# --------------------------------------------------------------------------- 관측


@virtual
async def test_slow_tx_logged_and_reported(
    tmp_path: Path, clock: VirtualClock, caplog: pytest.LogCaptureFixture
) -> None:
    def lasting(seconds: float) -> Work[None]:
        async def use(tx: LedgerTx) -> None:
            await clock.sleep(seconds)

        return use

    async with opened(migrated(tmp_path, clock), clock) as db:
        assert db.tx_slow_ms() is None
        for seconds in (0.0, 0.1, 0.15, 0.099):
            await write(db, lasting(seconds))
        slow = [record for record in caplog.records if getattr(record, "event", "") == "db_tx_slow"]
        assert [(vars(record)["elapsed_ms"], record.levelno) for record in slow] == [
            (100, logging.WARNING),
            (150, logging.WARNING),
        ]
        assert (db.stats().last_tx_ms, db.stats().max_tx_ms) == (99, 150)
        assert db.tx_slow_ms() == 150
        assert db.tx_slow_ms() is None  # 읽으면 비운다

        await write(db, lasting(0.0))
        assert db.tx_slow_ms() == 0
        assert db.stats().max_tx_ms == 150


@virtual
async def test_waiting_is_not_part_of_the_transaction_time(
    tmp_path: Path, clock: VirtualClock, caplog: pytest.LogCaptureFixture
) -> None:
    """앞의 쓰기와 재시도를 기다린 시간은 세지 않는다. 원장을 막는 것은 잠금을 쥔 시간뿐이다."""
    wire = Wire()
    failures = [locked(), locked()]

    def fail_twice(sql: str) -> None:
        if failures and sql == COMMIT:
            raise failures.pop()

    async def slow(tx: LedgerTx) -> None:
        await clock.sleep(0.15)

    async with opened(migrated(tmp_path, clock), clock, connect=wire.connect) as db:
        async with asyncio.TaskGroup() as group:
            group.create_task(write(db, slow))
            group.create_task(write(db, putting("a")))
        assert (db.stats().writes, db.stats().last_tx_ms) == (2, 0)

        wire.before = fail_twice
        await write(db, putting("b"))
        assert (db.stats().busy_retries, db.stats().last_tx_ms) == (2, 0)
    assert events(caplog) == ["db_tx_slow"]


@virtual
async def test_wal_checkpoint_reports_frames(
    tmp_path: Path, clock: VirtualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db_module, "WAL_CHECKPOINT_BUSY_MS", 1)  # SQLite가 실제로 기다리는 시간
    settings = migrated(tmp_path, clock, SQLITE_BUSY_TIMEOUT_MS=1234)
    wire = Wire()
    wal = settings.ledger_path.with_name(f"{settings.ledger_path.name}-wal")
    async with opened(settings, clock, connect=wire.connect) as db:
        with closing(sqlite3.connect(db.path, isolation_level=None)) as reading:
            reading.execute("BEGIN")
            reading.execute("SELECT count(*) FROM kv").fetchone()
            await write(db, putting("a"))
            blocked = await db.wal_checkpoint()
            assert blocked.busy
            assert 0 <= blocked.checkpointed_frames < blocked.log_frames
            assert wal.stat().st_size > 0

        assert await db.wal_checkpoint() == WalCheckpoint(
            busy=False, log_frames=0, checkpointed_frames=0
        )
        assert wal.stat().st_size == 0
        timeout = list(await wire.writer.execute_fetchall("PRAGMA busy_timeout"))
        assert timeout[0][0] == 1234
        assert await keys(db.reader()) == ["a"]


@virtual
async def test_cancelled_checkpoint_restores_the_timeout(
    tmp_path: Path, clock: VirtualClock
) -> None:
    wire = Wire()
    async with opened(
        migrated(tmp_path, clock, SQLITE_BUSY_TIMEOUT_MS=1234), clock, connect=wire.connect
    ) as db:
        for statement, checkpoints in (
            ("PRAGMA busy_timeout = 250", 0),  # 시작도 하지 않는다
            (CHECKPOINT, 1),
            ("PRAGMA busy_timeout = 1234", 2),
        ):
            await run_cancelled(wire, db.wal_checkpoint(), [statement])
            assert wire.sent.count(CHECKPOINT) == checkpoints
            timeout = list(await wire.writer.execute_fetchall("PRAGMA busy_timeout"))
            assert timeout[0][0] == 1234


# --------------------------------------------------------------------------- 열기와 닫기


@virtual
async def test_connections_are_prepared(tmp_path: Path, clock: VirtualClock) -> None:
    """아키텍처 5.8절의 PRAGMA가 역할마다 맞는 연결에 걸린다."""
    settings = migrated(tmp_path, clock, SQLITE_BUSY_TIMEOUT_MS=1234)
    connections: list[tuple[str, aiosqlite.Connection]] = []

    async def connect(database: str, **kwargs: Any) -> aiosqlite.Connection:
        assert kwargs == {"uri": True, "isolation_level": None, "cached_statements": 512}
        conn = await tracked_connect(database, **kwargs)
        connections.append((database.rpartition("?")[2], conn))
        return conn

    async def pragmas(conn: aiosqlite.Connection) -> list[int]:
        names = ("busy_timeout", "synchronous", "foreign_keys", "temp_store", "query_only")
        return [next(iter(await conn.execute_fetchall(f"PRAGMA {name}")))[0] for name in names]

    async with opened(settings, clock, connect=connect):
        assert [mode for mode, _ in connections] == ["mode=ro", "mode=rw"]
        assert await pragmas(connections[0][1]) == [1234, 1, 1, 2, 1]
        assert await pragmas(connections[1][1]) == [1234, 1, 1, 2, 0]
    for role, tail, modes in (
        (LedgerRole.API, True, ["mode=ro", "mode=rw", "mode=ro"]),
        (LedgerRole.API, False, ["mode=ro", "mode=rw"]),
        (LedgerRole.CLIENT, False, ["mode=ro", "mode=rw"]),
        (LedgerRole.READER, False, ["mode=ro"]),
    ):
        connections.clear()
        async with opened(settings, clock, role=role, connect=connect, tail=tail):
            assert [mode for mode, _ in connections] == modes


@virtual
async def test_ledger_path_is_not_read_as_a_uri(tmp_path: Path, clock: VirtualClock) -> None:
    """경로에 든 `?`, `#`, `%`가 연결 옵션이나 다른 경로로 읽히지 않는다."""
    settings = migrated(tmp_path / "원장 100%20?mode=memory#1", clock)
    async with opened(settings, clock) as db:
        await write(db, putting("a"))
    with closing(sqlite3.connect(settings.ledger_path)) as conn:
        assert conn.execute(KEYS.sql).fetchall() == [("a",)]


@pytest.mark.parametrize("name", ["foreign_keys", "query_only"])
@virtual
async def test_open_refuses_a_connection_that_ignores_a_pragma(
    tmp_path: Path, clock: VirtualClock, name: str
) -> None:
    """SQLite는 지원하지 않는 PRAGMA를 오류 없이 지나친다."""

    async def connect(database: str, **kwargs: Any) -> aiosqlite.Connection:
        conn = await tracked_connect(database, **kwargs)
        send = conn.execute_fetchall

        async def deaf(sql: str, *params: Any) -> Any:
            return await send(SETTLE if sql == f"PRAGMA {name} = ON" else sql, *params)

        vars(conn)["execute_fetchall"] = deaf
        return conn

    db = Database(
        migrated(tmp_path, clock),
        role=LedgerRole.TRADER,
        clock=clock,
        wall=clock,
        connect=connect,
    )
    with pytest.raises(LedgerUnavailableError, match=name):
        await db.open()


type Damage = Callable[[TraderSettings], None]


def on_ledger(sql: str) -> Damage:
    def damage(settings: TraderSettings) -> None:
        with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as conn:
            conn.execute(sql)

    return damage


def replaced_by(content: bytes) -> Damage:
    def damage(settings: TraderSettings) -> None:
        settings.ledger_path.write_bytes(content)

    return damage


@pytest.mark.parametrize(
    ("damage", "error", "reason"),
    [
        pytest.param(
            lambda settings: shutil.rmtree(settings.ledger_path.parent),
            SchemaMismatchError,
            "원장이 없다",
            id="missing",
        ),
        pytest.param(replaced_by(b""), SchemaMismatchError, "journal_mode", id="empty-file"),
        pytest.param(
            on_ledger("PRAGMA user_version = 0"), SchemaMismatchError, "실제 0", id="unmigrated"
        ),
        pytest.param(
            on_ledger("PRAGMA journal_mode = DELETE"), SchemaMismatchError, "delete", id="not-wal"
        ),
        pytest.param(
            on_ledger(f"UPDATE schema_migrations SET checksum = '{'0' * 64}'"),
            SchemaMismatchError,
            "적용 기록",
            id="checksum",
        ),
        pytest.param(
            on_ledger("DROP TABLE schema_migrations"),
            SchemaMismatchError,
            "실제 None",
            id="no-history",
        ),
        pytest.param(
            on_ledger("DROP TABLE artifacts"), SchemaMismatchError, "artifacts", id="table"
        ),
        pytest.param(
            on_ledger("UPDATE kv SET value_json = '\"prod-live\"' WHERE key = 'profile'"),
            ConfigError,
            "prod-live",
            id="profile",
        ),
        pytest.param(
            on_ledger("DELETE FROM kv WHERE key = 'profile'"),
            ConfigError,
            "기록 없음",
            id="no-profile",
        ),
        pytest.param(
            replaced_by(b"not a database, just some text" * 100),
            LedgerUnavailableError,
            "SQLITE_NOTADB",
            id="not-a-database",
        ),
    ],
)
@virtual
async def test_open_refuses_mismatch_and_leaves_no_connection(
    tmp_path: Path, clock: VirtualClock, damage: Damage, error: type[AgentError], reason: str
) -> None:
    settings = migrated(tmp_path, clock)
    damage(settings)
    wire = Wire()
    db = Database(settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=wire.connect)
    with pytest.raises(error) as caught:
        await db.open()
    assert reason in caught.value.safe_message_ko
    assert wire.live == 0
    with pytest.raises(LedgerUnavailableError, match="열려 있지"):
        await write(db, putting("a"))
    assert settings.ledger_path.exists() is (reason != "원장이 없다")  # 만들지 않는다


@virtual
async def test_open_checks_registered_statements(
    tmp_path: Path, clock: VirtualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sqlreg, "_REGISTRY", dict(sqlreg._REGISTRY))
    register("kv.test_write_bad", "SELECT missing FROM kv")
    register("kv.test_write_scan", "SELECT value_json FROM kv WHERE updated_at = :at")
    settings = migrated(tmp_path, clock)
    wire = Wire()

    def database(*, self_check: bool) -> Database:
        return Database(
            settings,
            role=LedgerRole.API,
            clock=clock,
            wall=clock,
            connect=wire.connect,
            tail=True,
            self_check=self_check,
        )

    with pytest.raises(ContractError) as caught:
        await database(self_check=True).open()
    for problem in ("kv.test_write_bad: no such column", "kv.test_write_scan: 표 전체를 훑는다"):
        assert problem in caught.value.safe_message_ko  # 문제를 한꺼번에 알린다
    assert (wire.opened, wire.live) == (3, 0)

    db = database(self_check=False)
    await db.open()
    with pytest.raises(ContractError, match=r"kv\.test_write_bad"):
        await db.self_check()
    await db.close()


@virtual
async def test_open_closes_what_it_opened_when_a_later_connection_fails(
    tmp_path: Path, clock: VirtualClock
) -> None:
    wire = Wire()

    async def connect(database: str, **kwargs: Any) -> aiosqlite.Connection:
        if database.endswith("?mode=rw"):
            raise sqlite3.OperationalError("unable to open database file")
        return await wire.connect(database, **kwargs)

    db = Database(
        migrated(tmp_path, clock), role=LedgerRole.TRADER, clock=clock, wall=clock, connect=connect
    )
    with pytest.raises(LedgerUnavailableError, match="connect"):
        await db.open()
    assert (wire.opened, wire.live) == (1, 0)


@virtual
async def test_failed_open_can_be_repeated(tmp_path: Path, clock: VirtualClock) -> None:
    settings = ledger_settings(tmp_path)
    db = Database(
        settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=tracked_connect
    )
    with pytest.raises(SchemaMismatchError):
        await db.open()
    migrate(settings, wall=clock, ids=SystemIdFactory())
    await db.open()
    with pytest.raises(ContractError, match="두 번"):
        await db.open()
    assert await write(db, putting("a")) == 1  # 거부된 두 번째 열기는 아무것도 망치지 않는다
    await db.close()
    with pytest.raises(ContractError, match="두 번"):
        await db.open()


@virtual
async def test_only_one_of_two_opens_wins(tmp_path: Path, clock: VirtualClock) -> None:
    wire = Wire()
    settings = migrated(tmp_path, clock)
    db = Database(settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=wire.connect)
    won, lost = await asyncio.gather(db.open(), db.open(), return_exceptions=True)
    assert won is None
    assert isinstance(lost, ContractError)
    assert (wire.opened, wire.live) == (2, 2)  # 진 쪽이 아무도 닫지 않을 연결을 남기지 않는다
    await db.close()
    assert wire.live == 0


@pytest.mark.parametrize("connect", CONNECTS)
@virtual
async def test_cancelled_open_leaves_no_connection(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn
) -> None:
    wire = Wire(connect)
    settings = migrated(tmp_path, clock)
    db = Database(settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=wire.connect)
    await run_cancelled(wire, db.open(), ["PRAGMA foreign_keys"])
    assert (wire.opened, wire.live) == (2, 0)


@pytest.mark.parametrize("connect", CONNECTS)
@pytest.mark.parametrize(
    ("mode", "fails", "handles"), [("ro", False, 1), ("rw", False, 2), ("rw", True, 1)]
)
@virtual
async def test_open_cancelled_while_connecting_leaves_no_handle(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn, mode: str, fails: bool, handles: int
) -> None:
    """열다가 취소된 aiosqlite는 그사이 열린 SQLite 연결을 닫지도 돌려주지도 않는다."""
    made, closed = list[sqlite3.Connection](), list[sqlite3.Connection]()

    class Handle(sqlite3.Connection):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            made.append(self)

        def close(self) -> None:
            super().close()
            closed.append(self)

    async def connecting(database: str, **kwargs: Any) -> aiosqlite.Connection:
        if database.endswith(f"?mode={mode}"):
            task.cancel()
            if fails:
                await asyncio.sleep(0)  # 취소가 먼저 닿는다
                raise sqlite3.OperationalError("unable to open database file")
        return await connect(database, factory=Handle, **kwargs)

    settings = migrated(tmp_path, clock)
    db = Database(settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=connecting)
    task = asyncio.create_task(db.open())
    await asyncio.wait((task,))
    assert task.cancelled()
    assert len(made) == handles
    assert set(closed) == set(made)


@virtual
async def test_closed_or_reader_role(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    db = Database(
        settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=tracked_connect
    )
    reader = db.reader()  # 조립 루트는 열기 전에 저장소를 엮는다
    heard: list[LedgerUnavailableError] = []
    db.set_fault_listener(heard.append)

    async def assert_unavailable() -> None:
        heard.clear()
        with pytest.raises(LedgerUnavailableError, match="열려 있지") as caught:
            await write(db, putting("a"), durable=True, critical=True)
        assert heard == [caught.value]
        for attempt in (
            write(db, putting("a")),
            keys(reader),
            keys(db.reader()),
            db.self_check(),
            db.wal_checkpoint(),
        ):
            with pytest.raises(LedgerUnavailableError, match="열려 있지"):
                await attempt

    await assert_unavailable()
    await db.open()
    assert await write(db, putting("a")) == 1
    assert await keys(reader) == ["a"]
    await db.close()
    await db.close()
    await assert_unavailable()

    async with opened(settings, clock, role=LedgerRole.READER) as read_only:
        assert await keys(read_only.reader()) == ["a"]
        with pytest.raises(WriteNotAllowedError):
            await write(read_only, putting("b"))
    with pytest.raises(LedgerUnavailableError, match="열려 있지"):
        await write(read_only, putting("b"))


@virtual
async def test_roles_other_than_trader(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    for role in (LedgerRole.API, LedgerRole.CLIENT, LedgerRole.READER):
        async with opened(settings, clock, role=role) as db:
            with pytest.raises(WriteNotAllowedError, match="TRADER"):
                await db.wal_checkpoint()
            if role is not LedgerRole.READER:
                with pytest.raises(ContractError, match="내구성"):
                    await write(db, putting("a"), durable=True)


@virtual
async def test_close_waits_for_the_running_write(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    started = asyncio.Event()

    async def slow(tx: LedgerTx) -> None:
        started.set()
        await clock.sleep(0.05)
        await putting("a")(tx)

    async with opened(settings, clock) as db:
        running = asyncio.create_task(write(db, slow))
        await started.wait()
        closing_db = asyncio.create_task(db.close())
        await clock.sleep(0.01)
        late = asyncio.create_task(write(db, putting("late")))
        await asyncio.wait((running, closing_db, late))
        assert running.exception() is None
        assert closing_db.exception() is None
        assert isinstance(late.exception(), LedgerUnavailableError)
    async with opened(settings, clock) as db:
        assert await keys(db.reader()) == ["a"]


@virtual
async def test_close_waits_for_the_running_check(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(migrated(tmp_path, clock), clock) as db:
        async with asyncio.TaskGroup() as group:  # 검사가 끊겼으면 여기서 올라온다
            group.create_task(db.self_check())
            group.create_task(db.close())
        with pytest.raises(LedgerUnavailableError):
            await db.self_check()


@virtual
async def test_close_folds_the_wal_into_the_ledger(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    async with opened(settings, clock) as db:
        await write(db, putting("a"))
    assert not settings.ledger_path.with_name(f"{settings.ledger_path.name}-wal").exists()


@virtual
async def test_close_goes_on_after_a_connection_fails_to_close(
    tmp_path: Path, clock: VirtualClock, caplog: pytest.LogCaptureFixture
) -> None:
    wire = Wire()

    async def connect(database: str, **kwargs: Any) -> aiosqlite.Connection:
        conn = await wire.connect(database, **kwargs)
        close = conn.close

        async def failing() -> None:
            await close()
            raise sqlite3.OperationalError("unable to close")

        vars(conn)["close"] = failing
        return conn

    async with opened(migrated(tmp_path, clock), clock, connect=connect):
        assert wire.live == 2
    assert wire.live == 0
    assert events(caplog) == ["db_close_failed"] * 2
    assert all(record.exc_info for record in caplog.records)  # 왜 못 닫았는지 남긴다


class Crash(BaseException):
    """SQLite의 오류도 취소도 아닌 것(충돌 시험이 연결에서 던지는 것 같은)."""


@virtual
async def test_close_does_not_hide_other_errors(tmp_path: Path, clock: VirtualClock) -> None:
    async def connect(database: str, **kwargs: Any) -> aiosqlite.Connection:
        conn = await tracked_connect(database, **kwargs)
        close = conn.close

        async def crashing() -> None:
            await close()
            raise Crash

        if database.endswith("?mode=rw"):
            vars(conn)["close"] = crashing
        return conn

    db = Database(
        migrated(tmp_path, clock), role=LedgerRole.TRADER, clock=clock, wall=clock, connect=connect
    )
    await db.open()
    with pytest.raises(Crash):
        await db.close()


@pytest.mark.parametrize(
    ("connect", "who", "turns"),
    [
        pytest.param(aiosqlite.connect, "caller", 1, id="aiosqlite-caller"),
        pytest.param(tracked_connect, "caller", 1, id="tracked-caller"),
        # 내려가는 루프는 닫기를 맡은 태스크도 취소한다. 그 태스크가 첫걸음을 떼기 앞과 뒤다.
        pytest.param(aiosqlite.connect, "everyone", 1, id="everyone-before-the-child-starts"),
        pytest.param(aiosqlite.connect, "everyone", 2, id="everyone-while-the-child-waits"),
        pytest.param(aiosqlite.connect, "child", 2, id="child-while-it-waits"),
    ],
)
@virtual
async def test_cancelled_close_still_closes_everything(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn, who: str, turns: int
) -> None:
    wire = Wire(connect)
    settings = migrated(tmp_path, clock)
    db = Database(
        settings, role=LedgerRole.API, clock=clock, wall=clock, connect=wire.connect, tail=True
    )
    await db.open()
    assert wire.live == 3
    task = asyncio.create_task(db.close())
    for _ in range(turns):
        await asyncio.sleep(0)  # 첫 연결을 닫는 중이다
    children = asyncio.all_tasks() - {task, asyncio.current_task()}
    victims = {"caller": {task}, "child": children, "everyone": {task, *children}}[who]
    assert victims
    assert all(victim.cancel() for victim in victims)
    await asyncio.wait((task,))
    assert task.cancelled()
    assert wire.live == 0
    with pytest.raises(LedgerUnavailableError):
        await keys(db.reader())


@pytest.mark.parametrize("connect", CONNECTS)
@virtual
async def test_repeated_cancellation_does_not_change_the_closing_order(
    tmp_path: Path, clock: VirtualClock, connect: ConnectFn
) -> None:
    """읽기 연결이 늦게 닫혀도 쓰기 연결이 앞지르지 않는다. 앞지르면 `-wal`이 남는다."""
    loop, ending = asyncio.get_running_loop(), threading.Event()

    class Slow(sqlite3.Connection):
        def close(self) -> None:  # 작업 스레드에서 불린다
            ending.wait(10)
            super().close()

    async def connecting(database: str, **kwargs: Any) -> aiosqlite.Connection:
        if database.endswith("?mode=ro"):
            kwargs["factory"] = Slow
        return await connect(database, **kwargs)

    def again(rounds: int) -> None:
        """루프가 돌 때마다 취소한다. 읽기 연결은 스무 번이 지나서야 닫힌다."""
        if rounds == 20:
            ending.set()
        if rounds < 2_000 and not task.done():
            task.cancel()
            loop.call_soon(again, rounds + 1)

    settings = migrated(tmp_path, clock)
    db = Database(settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=connecting)
    await db.open()
    await write(db, putting("a"))
    task = asyncio.create_task(db.close())
    loop.call_soon(again, 0)
    await asyncio.wait((task,))
    assert task.cancelled()
    assert not settings.ledger_path.with_name(f"{settings.ledger_path.name}-wal").exists()


# --------------------------------------------------------------------------- 저장소의 바탕


@virtual
async def test_tail_connection_is_for_the_api_role(tmp_path: Path, clock: VirtualClock) -> None:
    settings = migrated(tmp_path, clock)
    opened_modes: list[str] = []
    readers: list[int] = []

    async def connect(database: str, **kwargs: Any) -> aiosqlite.Connection:
        conn = await tracked_connect(database, **kwargs)
        number = len(opened_modes)
        opened_modes.append(database.rpartition("?")[2])
        await conn.set_trace_callback(
            lambda sql: readers.append(number) if sql == KEYS.sql else None
        )
        return conn

    async with (
        opened(settings, clock) as trader,
        opened(settings, clock, role=LedgerRole.API, connect=connect, tail=True) as api,
    ):
        assert opened_modes == ["mode=ro", "mode=rw", "mode=ro"]
        tailing = RepoBase(api, use_tail=True)
        assert await keys(tailing._r(None)) == []
        await write(trader, putting("a"))
        assert await keys(tailing._r(None)) == ["a"]
        assert await keys(api.reader(tail=True)) == ["a"]
        assert await keys(api.reader()) == ["a"]
        assert readers == [2, 2, 2, 0]  # 긴 꼬리 읽기가 화면 조회를 막지 않는다
        for wire_up in (lambda: trader.reader(tail=True), lambda: RepoBase(trader, use_tail=True)):
            with pytest.raises(ContractError, match="tail"):
                wire_up()

    wire = Wire()
    for role in (LedgerRole.TRADER, LedgerRole.CLIENT, LedgerRole.READER):
        db = Database(settings, role=role, clock=clock, wall=clock, connect=wire.connect, tail=True)
        with pytest.raises(ContractError, match="tail"):
            await db.open()
    assert wire.opened == 0


@virtual
async def test_repo_base_uses_the_transaction_it_is_given(
    tmp_path: Path, clock: VirtualClock
) -> None:
    async with (
        opened(migrated(tmp_path / "one", clock), clock) as db,
        opened(migrated(tmp_path / "two", clock), clock) as other,
    ):
        repo, stranger = RepoBase(db), RepoBase(other)

        async def fn(tx: Tx) -> None:
            assert repo._w(tx) is tx
            await repo._w(tx).run(PUT, {"key": "a", "value_json": "1"})
            assert await keys(repo._r(tx)) == ["a"]
            assert await keys(repo._r(None)) == []
            for use in (stranger._w, stranger._r):
                with pytest.raises(ContractError, match="다른 원장"):
                    use(tx)

        await db.write(fn)
        assert await keys(repo._r(None)) == ["a"]


class NotADatabase:
    async def write[T](
        self,
        fn: Callable[[Tx], Awaitable[T]],
        *,
        durable: bool = False,
        critical: bool = False,
    ) -> T:
        raise NotImplementedError


def test_repositories_need_the_concrete_database(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="NotADatabase"):
        as_database(NotADatabase())
    with pytest.raises(ContractError, match="NotADatabase"):
        RepoBase(NotADatabase())

"""추적 SQLite 연결(testing.md 4.7절, storage.md 5.3절의 연결 계약)."""

import asyncio
import inspect
import logging
import sqlite3
import threading
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

import aiosqlite
import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, StateGraph
from langgraph.graph import START as GRAPH_START
from langgraph.types import Command, interrupt

from kiwoom_agent.vtime import tracked_sqlite
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.loop import VirtualEventLoop, VirtualTimeError, run_virtual
from kiwoom_agent.vtime.quiescence import TRACKED_TASK_NAME
from kiwoom_agent.vtime.tracked_sqlite import TrackedConnection, tracked_connect

START = datetime(2026, 12, 22, 23, 20, tzinfo=UTC)

type Log = list[tuple[str, float]]


async def _open(database: str | Path = ":memory:", **options: Any) -> aiosqlite.Connection:
    """작업 스레드를 실제로 붙잡는 SQL 함수 `nap(초)`가 있는 연결."""
    conn = await tracked_connect(database, isolation_level=None, **options)
    await conn.create_function("nap", 1, time.sleep)
    return conn


async def _open_ledger(file: Path) -> aiosqlite.Connection:
    """잠금을 만나면 기다리지 않고 바로 실패하는 연결. 루프에서 기다리지 않으면 드러난다."""
    conn = await _open(file)
    await conn.execute("PRAGMA journal_mode = WAL")
    await conn.execute("PRAGMA busy_timeout = 0")
    await conn.execute("CREATE TABLE IF NOT EXISTS t (x TEXT)")
    return conn


async def _all(conn: aiosqlite.Connection, sql: str) -> list[Any]:
    return [tuple(row) for row in await conn.execute_fetchall(sql)]


# --------------------------------------------------------------------------- 시간과 순서


def test_time_frozen_during_statement() -> None:
    async def main(clock: VirtualClock) -> Log:
        log: Log = []

        async def timer() -> None:
            await clock.sleep(1)
            log.append(("timer", clock.monotonic()))

        async def query(conn: aiosqlite.Connection) -> None:
            await conn.execute("SELECT nap(0.08)")
            log.append(("query", clock.monotonic()))

        conn = await _open()
        await asyncio.gather(timer(), query(conn))
        await conn.close()
        return log

    assert run_virtual(main, start=START) == [("query", 0.0), ("timer", 1.0)]


def test_two_connections_ordered() -> None:
    """연결이 달라도 문장은 겹치지 않는다. 먼저 제출한 것이 느려도 그것이 끝나야 다음이 돈다."""

    async def main(_: VirtualClock) -> tuple[list[str], list[str]]:
        ran: list[str] = []  # 스레드에서 한 일
        delivered: list[str] = []  # 태스크가 결과를 받은 순서
        slow, fast = await _open(), await _open()
        for conn in (slow, fast):
            await conn.create_function("mark", 1, ran.append)

        async def query(name: str, conn: aiosqlite.Connection, seconds: float) -> None:
            await conn.execute(f"SELECT mark('{name} in'), nap({seconds}), mark('{name} out')")
            delivered.append(name)

        await asyncio.gather(query("first", slow, 0.05), query("second", fast, 0))
        await slow.close()
        await fast.close()
        return ran, delivered

    ran, delivered = run_virtual(main, start=START)
    assert ran == ["first in", "first out", "second in", "second out"]
    assert delivered == ["first", "second"]


def test_close_does_not_deadlock() -> None:
    async def main(clock: VirtualClock) -> float:
        busy, closing = await _open(), await _open()
        running = asyncio.create_task(busy.execute_fetchall("SELECT nap(0.03)"))
        await asyncio.sleep(0)
        await closing.close()  # 남의 작업이 돌고 있어도, 안에서 자기 작업을 불러도 끝난다
        await closing.close()
        await running
        await busy.close()

        async with tracked_connect(":memory:") as conn:
            assert await _all(conn, "SELECT 1") == [(1,)]
        with pytest.raises(ValueError, match=r"closed|no active"):
            await conn.execute("SELECT 1")

        assert clock.quiescence.inflight == 0
        await clock.sleep(1)
        return clock.monotonic()

    assert run_virtual(main, start=START) == 1.0


# --------------------------------------------------------------------------- 취소와 오류


@pytest.mark.parametrize("queued", [False, True], ids=["running", "queued"])
def test_cancel_waits_for_statement(tmp_path: Path, queued: bool) -> None:
    """돌고 있든 차례를 기다리든, 취소된 문장도 끝까지 돌고 그 뒤에야 취소가 올라온다.

    먼저 떠나면 시간이 문장보다 먼저 간다.
    """

    async def main(_: VirtualClock) -> None:
        conn = await _open(tmp_path / "ledger.sqlite3")
        await conn.execute("CREATE TABLE t (x)")
        other = await _open()
        loop = asyncio.get_running_loop()
        running, release = asyncio.Event(), threading.Event()

        def occupy() -> None:
            loop.call_soon_threadsafe(running.set)
            assert release.wait(5)

        for each in (conn, other):
            await each.create_function("occupy", 0, occupy)
        occupying = asyncio.create_task(other.execute_fetchall("SELECT occupy()"))
        if not queued:
            release.set()
            await occupying
            running.clear()
            release.clear()
        expression = "1" if queued else "occupy() IS NULL"
        writer = asyncio.create_task(conn.execute_fetchall(f"INSERT INTO t SELECT {expression}"))
        await running.wait()

        for _ in range(2):  # 여러 번 취소해도 같다
            writer.cancel("stop")
            await asyncio.sleep(0)
        assert not writer.done()
        release.set()
        with pytest.raises(asyncio.CancelledError, match="stop"):
            await writer
        await occupying

        assert await _all(conn, "SELECT x FROM t") == [(1,)]
        await conn.close()
        await other.close()

    run_virtual(main, start=START)


def test_cancel_drops_the_error_of_the_statement() -> None:
    """기다리던 쪽이 취소되면 문장의 오류는 받을 곳이 없다. 버려진 예외로 남지 않는다."""

    async def main(_: VirtualClock) -> None:
        conn = await _open()
        query = asyncio.create_task(conn.execute_fetchall("SELECT nap(0.02), nap('broken')"))
        await asyncio.sleep(0)
        query.cancel()
        with pytest.raises(asyncio.CancelledError):
            await query
        await conn.close()

    # 회수하지 않은 예외는 플러그인의 로그 검사가 잡는다.
    run_virtual(main, start=START)


def test_cancelled_read_does_not_keep_its_snapshot(tmp_path: Path) -> None:
    """읽다 만 커서가 남으면 그 연결은 옛 스냅샷에 묶여, 남이 커밋한 뒤로는 쓰지 못한다."""

    async def main(_: VirtualClock) -> None:
        conn, other = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]
        await other.execute("INSERT INTO t VALUES ('a'), ('b')")
        query = asyncio.create_task(conn.execute("SELECT x FROM t"))
        await asyncio.sleep(0)
        query.cancel()
        with pytest.raises(asyncio.CancelledError) as caught:
            await query
        await _all(conn, "SELECT 1")  # aiosqlite의 스레드가 쥔 마지막 결과를 밀어낸다

        await other.execute("INSERT INTO t VALUES ('c')")
        await conn.execute("BEGIN IMMEDIATE")
        # 취소된 태스크와 예외를 아직 쥐고 있어도 된다.
        assert query.cancelled()
        assert caught.value.__traceback__ is not None
        await conn.close()
        await other.close()

    run_virtual(main, start=START)


def test_cleanup_waits_for_the_running_statement() -> None:
    """main이 문장 도중에 끝나도 시간은 그 문장보다 먼저 가지 않는다."""
    ran: list[str] = []
    seen: list[list[str]] = []

    async def main(clock: VirtualClock) -> None:
        loop, running = asyncio.get_running_loop(), asyncio.Event()
        conn = await _open()

        def mark(text: str) -> None:
            ran.append(text)
            loop.call_soon_threadsafe(running.set)

        await conn.create_function("mark", 1, mark)

        async def background() -> None:
            try:
                await conn.execute("SELECT mark('in'), nap(0.03), mark('out')")
            finally:
                await clock.sleep(1)
                seen.append(list(ran))
                await conn.close()

        kept.append(asyncio.create_task(background()))
        await running.wait()

    kept: list[asyncio.Task[None]] = []
    run_virtual(main, start=START, leak_check=False)
    assert seen == [["in", "out"]]


def test_tracked_work_does_not_inherit_the_context() -> None:
    """문맥으로 앱의 태스크를 찾아 취소하는 하네스가, 스레드에서 도는 작업까지 끊지 않게 한다."""
    owner: ContextVar[str] = ContextVar("owner", default="nobody")

    async def main(_: VirtualClock) -> dict[str, str]:
        owner.set("trader-1")
        conn = await _open()
        query = asyncio.create_task(conn.execute("SELECT 1"), name="query")
        await asyncio.sleep(0)
        owners = {
            task.get_name(): task.get_context().get(owner, "nobody")
            for task in asyncio.all_tasks()
            if task is not asyncio.current_task()
        }
        await query
        await conn.close()
        return owners

    expected = {"query": "trader-1", TRACKED_TASK_NAME: "nobody"}
    assert run_virtual(main, start=START) == expected


def test_cancel_while_opening_leaves_no_thread(tmp_path: Path) -> None:
    opened: list[sqlite3.Connection] = []

    class SlowConnection(sqlite3.Connection):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            time.sleep(0.03)
            super().__init__(*args, **kwargs)
            opened.append(self)

    async def main(_: VirtualClock) -> None:
        before = set(threading.enumerate())

        async def open_connection() -> None:
            await tracked_connect(
                tmp_path / "ledger.sqlite3", factory=SlowConnection, check_same_thread=False
            )

        opening = asyncio.create_task(open_connection())
        await asyncio.sleep(0)
        opening.cancel()
        with pytest.raises(asyncio.CancelledError):
            await opening

        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            opened[0].execute("SELECT 1")
        for thread in set(threading.enumerate()) - before:
            thread.join(1)
            assert not thread.is_alive()

    run_virtual(main, start=START)


@pytest.mark.parametrize("on_virtual_time", [True, False])
def test_failed_open_waits_for_its_thread(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    on_virtual_time: bool,
) -> None:
    """열지 못한 연결의 스레드도 루프가 닫히기 전에 끝난다. 바쁜 기계에서만 어긋나던 일이다."""
    slowed: list[str] = []
    died: list[BaseException | None] = []

    class SlowStop(logging.Handler):
        """스레드가 정지를 처리하기 직전에 붙잡아, 늦게 깨어난 스레드를 흉내 낸다."""

        def emit(self, record: logging.LogRecord) -> None:
            text = record.getMessage()
            if text.startswith("executing") and "close_and_stop" in text:
                slowed.append(text)
                time.sleep(0.03)

    async def main(*_: Any) -> None:
        with pytest.raises(sqlite3.OperationalError, match="unable to open"):
            await tracked_connect(f"file:{tmp_path}/missing.sqlite3?mode=rw", uri=True)

    before = set(threading.enumerate())
    monkeypatch.setattr(threading, "excepthook", lambda args: died.append(args.exc_value))
    logger, slow_stop = logging.getLogger("aiosqlite"), SlowStop()
    logger.addHandler(slow_stop)
    try:
        with caplog.at_level(logging.DEBUG, logger="aiosqlite"):
            if on_virtual_time:
                run_virtual(main, start=START)
            else:
                asyncio.run(main())
            for thread in set(threading.enumerate()) - before:
                thread.join(5)
    finally:
        logger.removeHandler(slow_stop)
    assert (len(slowed), died) == (1, [])


def test_errors_pass_through_and_time_goes_on(tmp_path: Path) -> None:
    async def main(clock: VirtualClock) -> float:
        with pytest.raises(sqlite3.OperationalError, match="unable to open"):
            await tracked_connect(f"file:{tmp_path}/missing.sqlite3?mode=rw", uri=True)
        async with tracked_connect(":memory:") as conn:
            with pytest.raises(sqlite3.OperationalError) as caught:
                await conn.execute("SELECT * FROM missing")
            assert caught.value.sqlite_errorcode == sqlite3.SQLITE_ERROR
        await clock.sleep(1)
        return clock.monotonic()

    assert run_virtual(main, start=START) == 1.0


# --------------------------------------------------------------------------- 쓰기 차례


def test_second_writer_waits_for_the_first_transaction(tmp_path: Path) -> None:
    async def main(clock: VirtualClock) -> tuple[list[str], list[Any]]:
        file = tmp_path / "ledger.sqlite3"
        # 같은 파일을 다른 이름으로 열어도 알아본다.
        (tmp_path / "link.sqlite3").symlink_to(file)
        conns = [await _open_ledger(path) for path in (file, tmp_path / "link.sqlite3", file)]
        log: list[str] = []

        async def write(name: str, conn: aiosqlite.Connection) -> None:
            for turn in range(2):
                await conn.execute("BEGIN IMMEDIATE")
                await conn.execute("INSERT INTO t VALUES (?)", (f"{name}{turn}",))
                await asyncio.sleep(0)
                await conn.execute("COMMIT")
                log.append(f"{name}{turn}")

        await asyncio.gather(*(write(name, conn) for name, conn in zip("abc", conns, strict=True)))
        rows = await _all(conns[0], "SELECT x FROM t ORDER BY rowid")
        for conn in conns:
            await conn.close()
        assert clock.monotonic() == 0.0
        return log, rows

    log, rows = run_virtual(main, start=START)
    # 먼저 청한 쪽이 먼저 쓴다.
    assert log == ["a0", "b0", "c0", "a1", "b1", "c1"]
    assert rows == [(name,) for name in log]


async def _commit(conn: aiosqlite.Connection) -> None:
    await conn.commit()


async def _roll_back(conn: aiosqlite.Connection) -> None:
    await conn.execute("ROLLBACK")


async def _close(conn: aiosqlite.Connection) -> None:
    await conn.close()


@pytest.mark.parametrize(("finish", "kept"), [(_commit, ["first"]), (_roll_back, []), (_close, [])])
def test_write_turn_passes_when_the_transaction_ends(
    tmp_path: Path, finish: Callable[[aiosqlite.Connection], Awaitable[None]], kept: list[str]
) -> None:
    async def main(_: VirtualClock) -> list[Any]:
        first, second = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]
        await first.execute("BEGIN IMMEDIATE")
        await first.execute("INSERT INTO t VALUES ('first')")
        waiting = asyncio.create_task(second.execute("BEGIN EXCLUSIVE"))
        # 읽는 쪽은 쓰는 쪽을 기다리지 않는다.
        assert await _all(second, "SELECT x FROM t") == []
        assert not waiting.done()

        await finish(first)
        await waiting
        await second.execute("INSERT INTO t VALUES ('second')")
        await second.execute("COMMIT")
        rows = await _all(second, "SELECT x FROM t ORDER BY rowid")
        await first.close()
        await second.close()
        return rows

    assert run_virtual(main, start=START) == [(name,) for name in [*kept, "second"]]


def test_write_turn_survives_failure_and_cancellation(tmp_path: Path) -> None:
    async def main(_: VirtualClock) -> list[Any]:
        file = tmp_path / "ledger.sqlite3"
        first, second = [await _open_ledger(file) for _ in range(2)]

        # 추적하지 않는 바깥 연결이 잠갔다. SQLite의 오류가 그대로 온다.
        with sqlite3.connect(file, isolation_level=None) as outsider:
            outsider.execute("BEGIN IMMEDIATE")
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                await first.execute("BEGIN IMMEDIATE")
            outsider.execute("ROLLBACK")
        outsider.close()

        await second.execute("BEGIN IMMEDIATE")
        # 같은 연결의 겹친 BEGIN은 기다리지 않고 SQLite가 거절한다.
        with pytest.raises(sqlite3.OperationalError, match="within a transaction"):
            await second.execute("BEGIN IMMEDIATE")
        waiting = asyncio.create_task(first.execute("BEGIN IMMEDIATE"))
        await asyncio.sleep(0)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        assert not first.in_transaction

        # 받지 못한 차례를 남에게 넘기지 않는다. 넘겼다면 다음 BEGIN이 기다리지 않고 잠금에 걸린다.
        assert await _all(first, "SELECT x FROM t") == []
        waiting = asyncio.create_task(first.execute("BEGIN IMMEDIATE"))
        await second.execute("INSERT INTO t VALUES ('second')")
        await second.execute("COMMIT")

        # 앞의 실패와 취소가 차례를 쥔 채 남지도 않았다.
        await waiting
        await first.execute("INSERT INTO t VALUES ('first')")
        await first.execute("COMMIT")
        rows = await _all(second, "SELECT x FROM t ORDER BY rowid")
        await first.close()
        await second.close()
        return rows

    assert run_virtual(main, start=START) == [("second",), ("first",)]


def test_write_turn_returns_when_every_task_is_cancelled(tmp_path: Path) -> None:
    """루프의 태스크를 통째로 취소하는 코드는 내부 태스크까지 끊는다. 그래도 차례는 돌아온다."""

    async def main(_: VirtualClock) -> None:
        first, second = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]
        begin = asyncio.create_task(first.execute("BEGIN IMMEDIATE"))
        await asyncio.sleep(0)  # 문장을 맡은 내부 태스크가 생겼지만 아직 시작하지 않았다
        everyone = asyncio.all_tasks() - {asyncio.current_task()}
        assert {task.get_name() for task in everyone} == {begin.get_name(), TRACKED_TASK_NAME}
        for task in everyone:
            task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await begin
        assert not first.in_transaction

        await second.execute("BEGIN IMMEDIATE")
        await second.execute("COMMIT")
        await first.close()
        await second.close()

    run_virtual(main, start=START)


def test_statements_run_in_the_order_they_were_submitted(tmp_path: Path) -> None:
    """연결 계약 ②. 쓰기 차례를 기다리는 BEGIN을 같은 연결의 뒤 문장이 앞지르지 않는다."""

    async def main(_: VirtualClock) -> tuple[list[str], list[Any]]:
        first, second = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]
        ended: list[str] = []

        async def submit(sql: str) -> None:
            await second.execute(sql)
            ended.append(sql)

        await first.execute("BEGIN IMMEDIATE")
        await first.execute("INSERT INTO t VALUES ('first')")
        together = asyncio.gather(
            *map(submit, ("BEGIN IMMEDIATE", "INSERT INTO t VALUES ('second')", "COMMIT"))
        )
        await _all(first, "SELECT 1")
        assert ended == []

        await first.execute("COMMIT")
        await together
        rows = await _all(first, "SELECT x FROM t ORDER BY rowid")
        assert not second.in_transaction
        await first.close()
        await second.close()
        return ended, rows

    assert run_virtual(main, start=START) == (
        ["BEGIN IMMEDIATE", "INSERT INTO t VALUES ('second')", "COMMIT"],
        [("first",), ("second",)],
    )


def test_begin_right_behind_a_commit_takes_a_new_turn(tmp_path: Path) -> None:
    """앞 COMMIT이 끝나기 전에 낸 BEGIN이다. 차례 없이 시작하면 기다리던 쪽이 잠금에 걸린다."""

    async def main(_: VirtualClock) -> list[Any]:
        first, second = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]

        async def write(conn: aiosqlite.Connection, name: str) -> None:
            await conn.execute("BEGIN IMMEDIATE")
            await conn.execute("INSERT INTO t VALUES (?)", (name,))
            await conn.execute("COMMIT")

        await first.execute("BEGIN IMMEDIATE")
        waiting = asyncio.create_task(write(second, "second"))
        await asyncio.sleep(0)
        await asyncio.gather(first.execute("COMMIT"), write(first, "first again"), waiting)
        rows = await _all(first, "SELECT x FROM t ORDER BY rowid")
        await first.close()
        await second.close()
        return rows

    assert run_virtual(main, start=START) == [("second",), ("first again",)]


def test_write_turn_passes_at_the_handover(tmp_path: Path) -> None:
    """차례는 결과를 넘길 때 넘어간다. 스레드가 끝난 때 넘기면 그 빠르기가 문장의 순서를 바꾼다."""

    async def main(clock: VirtualClock) -> list[str]:
        first, second, other = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(3)]
        ran: list[str] = []  # 스레드가 실제로 돌린 순서
        for conn in (second, other):
            await conn.set_trace_callback(ran.append)
        loop, committing = asyncio.get_running_loop(), asyncio.Event()
        await first.execute("BEGIN IMMEDIATE")
        await first.set_trace_callback(lambda _: loop.call_soon_threadsafe(committing.set))

        waiting = asyncio.create_task(second.execute("BEGIN IMMEDIATE"))
        commit = asyncio.create_task(first.execute("COMMIT"))
        await committing.wait()
        # 이제부터 루프를 한가하게 두지 않는다. COMMIT은 스레드에서 끝나지만 넘겨지지 못한다. 결과가
        # 온 뒤로도 스무 바퀴를 더 돈다.
        turns_after = 0
        while turns_after < 20:
            turns_after += bool(clock.quiescence._ending)
            await asyncio.sleep(0)
        await asyncio.gather(other.execute("SELECT 1"), commit, waiting)
        for conn in (first, second, other):
            await conn.close()
        return ran

    assert run_virtual(main, start=START) == ["SELECT 1", "BEGIN IMMEDIATE"]


def test_statement_cancelled_in_line_does_not_run(tmp_path: Path) -> None:
    """차례를 기다리는 BEGIN 뒤에 선 문장이 취소되면 줄에서 빠지고, 나머지는 순서대로 돈다."""

    async def main(_: VirtualClock) -> list[Any]:
        first, second = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]
        await first.execute("BEGIN IMMEDIATE")
        begin, dropped, kept, commit = [
            asyncio.create_task(second.execute(sql))
            for sql in (
                "BEGIN IMMEDIATE",
                "INSERT INTO t VALUES ('dropped')",
                "INSERT INTO t VALUES ('kept')",
                "COMMIT",
            )
        ]
        await asyncio.sleep(0)
        dropped.cancel()
        with pytest.raises(asyncio.CancelledError):
            await dropped
        await first.execute("COMMIT")
        await asyncio.gather(begin, kept, commit)
        rows = await _all(first, "SELECT x FROM t")
        await first.close()
        await second.close()
        return rows

    assert run_virtual(main, start=START) == [("kept",)]


def test_memory_databases_do_not_share_a_write_turn() -> None:
    async def main(_: VirtualClock) -> list[bool]:
        conns = [await _open() for _ in range(2)]
        for conn in conns:
            await conn.execute("BEGIN IMMEDIATE")
        states = [conn.in_transaction for conn in conns]
        for conn in conns:
            await conn.close()
        return states

    assert run_virtual(main, start=START) == [True, True]


def test_write_turns_belong_to_the_loop(tmp_path: Path) -> None:
    """시계 하나를 새 루프에 다시 붙여도 앞 루프에서 쓰던 차례에 걸리지 않는다."""

    async def write_from_two_connections() -> list[Any]:
        conns = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]

        async def write(conn: aiosqlite.Connection) -> None:
            await conn.execute("BEGIN IMMEDIATE")
            await conn.execute("INSERT INTO t VALUES ('x')")
            await conn.execute("COMMIT")

        await asyncio.gather(*map(write, conns))
        rows = await _all(conns[0], "SELECT count(*) FROM t")
        for conn in conns:
            await conn.close()
        return rows

    clock = VirtualClock(START)
    counts = []
    for _ in range(2):
        with asyncio.Runner(loop_factory=VirtualEventLoop) as runner:
            loop = runner.get_loop()
            assert isinstance(loop, VirtualEventLoop)
            loop.attach(clock)
            counts += runner.run(write_from_two_connections())
            loop.detach()
    assert counts == [(2,), (4,)]


def test_write_turn_is_not_ended_by_other_statements(tmp_path: Path) -> None:
    """연결을 나눠 쓰는 다른 태스크의 문장은 아직 시작하지 않은 트랜잭션의 차례를 끝내지 않는다."""

    async def main(_: VirtualClock) -> list[str]:
        shared, other = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(2)]
        log: list[str] = []
        first_read = asyncio.Event()

        async def read(seconds: float) -> None:
            await shared.execute(f"SELECT nap({seconds})")
            first_read.set()

        async def write(name: str, conn: aiosqlite.Connection) -> None:
            await conn.execute("BEGIN IMMEDIATE")
            log.append(f"{name} began")
            await conn.execute("INSERT INTO t VALUES (?)", (name,))
            await conn.execute("COMMIT")
            log.append(f"{name} wrote")

        async def write_after_the_first_read() -> None:
            await first_read.wait()
            await write("other", other)

        # shared의 BEGIN은 앞의 두 읽기가 끝나야 스레드에 닿는다. 그사이 첫 읽기가 넘겨진다.
        # other가 먼저 쓰는 것은 보통의 aiosqlite 연결 둘에서도 같다.
        await asyncio.gather(
            read(0), read(0.03), write("shared", shared), write_after_the_first_read()
        )
        await shared.close()
        await other.close()
        return log

    assert run_virtual(main, start=START) == [
        "other began",
        "other wrote",
        "shared began",
        "shared wrote",
    ]


def test_write_turn_returns_when_the_connection_closed_meanwhile(tmp_path: Path) -> None:
    async def main(_: VirtualClock) -> None:
        holder, closed, last = [await _open_ledger(tmp_path / "ledger.sqlite3") for _ in range(3)]
        await holder.execute("BEGIN IMMEDIATE")
        waiting = asyncio.create_task(closed.execute("BEGIN IMMEDIATE"))
        await asyncio.sleep(0)
        await closed.close()
        await holder.execute("COMMIT")
        with pytest.raises(ValueError, match="closed"):
            await waiting

        await last.execute("BEGIN IMMEDIATE")
        assert last.in_transaction
        await holder.close()
        await last.close()

    run_virtual(main, start=START)


# --------------------------------------------------------------------------- 연결 계약


async def _contract(tmp_path: Path) -> None:
    """`storage`가 `aiosqlite.connect`와 `tracked_connect` 어느 쪽에서나 기대는 것."""
    file = tmp_path / "ledger.sqlite3"
    sqlite3.connect(file).close()
    options: dict[str, Any] = {"uri": True, "isolation_level": None, "cached_statements": 512}
    conn = await tracked_connect(f"file:{file}?mode=rw", iter_chunk_size=2, **options)
    assert isinstance(conn, TrackedConnection)
    conn.row_factory = sqlite3.Row
    await conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, x INTEGER)")

    await conn.execute("BEGIN IMMEDIATE")
    assert conn.in_transaction
    inserted = await conn.execute("INSERT INTO t (x) VALUES (:x)", {"x": 7})
    assert (inserted.rowcount, inserted.lastrowid) == (1, 1)
    many = await conn.executemany("INSERT INTO t (x) VALUES (?)", [(8,), (9,)])
    assert many.rowcount == 2
    await conn.execute("COMMIT")
    assert not conn.in_transaction
    rows = await conn.execute_fetchall("SELECT x FROM t ORDER BY id")
    assert [row["x"] for row in rows] == [7, 8, 9]
    async with conn.execute("SELECT x FROM t ORDER BY id") as cursor:
        assert cursor.iter_chunk_size == 2
        assert [row["x"] async for row in cursor] == [7, 8, 9]

    copy = await tracked_connect(tmp_path / "copy.sqlite3")
    await conn.backup(copy)
    assert await _all(copy, "SELECT count(*) FROM t") == [(3,)]
    await copy.close()

    def read_only(action: int, *_: Any) -> int:
        return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_INSERT else sqlite3.SQLITE_OK

    await conn.set_authorizer(read_only)
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        await conn.execute("INSERT INTO t (x) VALUES (10)")
    await conn.close()


def test_connection_contract_on_virtual_time(tmp_path: Path) -> None:
    async def main(clock: VirtualClock) -> float:
        await _contract(tmp_path)
        return clock.monotonic()

    assert run_virtual(main, start=START) == 0.0


def test_connection_contract_on_a_plain_loop(tmp_path: Path) -> None:
    asyncio.run(_contract(tmp_path))


def test_aiosqlite_private_surface() -> None:
    """추적은 `aiosqlite`의 비공개 표면에 기댄다. 판올림으로 바뀌면 여기서 먼저 안다."""
    assert aiosqlite.__version__.startswith("0.22.")
    surface = {
        "__init__": "(self, connector, iter_chunk_size, loop=None)",
        "_execute": "(self, fn, *args, **kwargs)",
        "_connect": "(self)",
        "close": "(self)",
        "stop": "(self)",
    }
    assert set(tracked_sqlite._RELIED_ON) == set(surface) - {"__init__"}
    for name, expected in surface.items():
        signature = inspect.signature(getattr(aiosqlite.Connection, name))
        plain = signature.replace(
            parameters=[
                item.replace(annotation=inspect.Parameter.empty)
                for item in signature.parameters.values()
            ],
            return_annotation=inspect.Signature.empty,
        )
        assert str(plain) == expected, name
        assert name in vars(TrackedConnection), name
    for name in ("_execute", "_connect", "close"):
        assert inspect.iscoroutinefunction(getattr(aiosqlite.Connection, name)), name

    async def main() -> list[bool]:
        conn = tracked_connect(":memory:")
        states = [conn._connection is None]
        await conn
        states.append(isinstance(conn._connection, sqlite3.Connection))
        await conn.close()
        return [*states, conn._connection is None]

    assert asyncio.run(main()) == [True, True, True]


@pytest.mark.parametrize("changed", ["version", "surface"])
def test_unknown_aiosqlite_is_refused(monkeypatch: pytest.MonkeyPatch, changed: str) -> None:
    """모르는 판이면 추적이 풀린 채 도는 대신 실패한다. `sim day`는 위의 테스트를 거치지 않는다."""
    if changed == "version":
        monkeypatch.setattr(aiosqlite, "__version__", "0.23.0")
    else:
        monkeypatch.delattr(aiosqlite.Connection, "_execute")

    with pytest.raises(VirtualTimeError, match="aiosqlite"):
        tracked_connect(":memory:")


# --------------------------------------------------------------------------- LangGraph


class _State(TypedDict, total=False):
    cycles: int
    answer: str


def test_langgraph_saver_on_tracked_connection(tmp_path: Path) -> None:
    async def main(clock: VirtualClock) -> None:
        async def decide(state: _State) -> _State:
            await clock.sleep(8)  # 모델의 응답 시간
            return {"cycles": state.get("cycles", 0) + 1}

        async def wait(_: _State) -> _State:
            return {"answer": str(interrupt({"need": "approval"}))}

        graph = StateGraph(_State)
        graph.add_node("decide", decide)
        graph.add_node("wait", wait)
        graph.add_edge(GRAPH_START, "decide")
        graph.add_edge("decide", "wait")
        graph.add_edge("wait", END)

        config: Any = {"configurable": {"thread_id": "run-1"}}
        async with tracked_connect(tmp_path / "checkpoints.sqlite3") as conn:
            app = graph.compile(checkpointer=AsyncSqliteSaver(conn))
            paused = await app.ainvoke({"cycles": 0}, config, durability="sync")
            assert (paused["cycles"], len(paused["__interrupt__"])) == (1, 1)
            assert clock.monotonic() == 8.0

        # 체크포인트는 파일에 있다. 새 연결에서 이어도 끝난 노드는 다시 돌지 않는다.
        async with tracked_connect(tmp_path / "checkpoints.sqlite3") as conn:
            app = graph.compile(checkpointer=AsyncSqliteSaver(conn))
            resume = Command(resume={"wake": "run-1"})
            done = await app.ainvoke(resume, config, durability="sync")
        assert (done["cycles"], done["answer"]) == (1, "{'wake': 'run-1'}")
        assert clock.monotonic() == 8.0

    run_virtual(main, start=START)

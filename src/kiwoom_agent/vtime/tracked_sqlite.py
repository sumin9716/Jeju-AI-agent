"""가상 시간이 앞지르지 않는 aiosqlite 연결(testing.md 4.7절).

aiosqlite는 문장을 작업 스레드에서 돌린다. 루프가 보기에는 그동안 할 일이 없으므로, 추적하지 않으면
가상 시간이 문장보다 먼저 가 버린다. 여기서는 문장마다 시계에 알리고, 연결이 여럿이어도 제출한
순서대로 하나씩 돌린다. 시계가 붙지 않은 루프에서는 보통의 aiosqlite 연결과 같다.
"""

import asyncio
import contextvars
import re
import sqlite3
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path
from typing import Any, Final

import aiosqlite

from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.loop import VirtualEventLoop, VirtualTimeError
from kiwoom_agent.vtime.quiescence import TRACKED_TASK_NAME

# 추적 중인 작업 안에서 시작한 작업은 따로 추적하지 않는다. `close()`가 안에서 `_execute`를
# 부르므로, 따로 추적하면 안쪽은 바깥이 끝나기를, 바깥은 안쪽이 끝나기를 기다린다.
_TRACKING: Final = contextvars.ContextVar("vtime_tracking", default=False)

_TAKES_WRITE_LOCK: Final = re.compile(r"\s*BEGIN\s+(IMMEDIATE|EXCLUSIVE)\b", re.IGNORECASE)

# 아래 클래스가 덮거나 기대는 aiosqlite의 메서드와, 그것을 확인한 판.
_KNOWN_AIOSQLITE: Final = "0.22."
_RELIED_ON: Final = ("_execute", "_connect", "close", "stop")


class TrackedConnection(aiosqlite.Connection):
    """문장·열기·닫기를 시계에 알리는 연결.

    기다리던 쪽이 취소돼도 스레드가 그 문장을 끝낼 때까지 떠나지 않고, 끝난 뒤에 취소를 올린다.

    **쓰기 차례**: `BEGIN IMMEDIATE`는 같은 파일의 다른 추적 연결이 쓰기 트랜잭션을 끝낼 때까지
    루프에서 기다린다. SQLite의 잠금 대기에 맡기면 교착한다: 문장은 하나씩만 돌므로, 이 `BEGIN`이
    스레드에서 잠금을 기다리는 동안 잠금을 쥔 쪽은 `COMMIT`을 시작하지 못한다(`busy_timeout`을 다
    쓰고 실패한다). `BEGIN IMMEDIATE` 없이 쓰는 문장은 차례를 받지 않으므로 그렇게 실패한다.

    기다리는 동안 같은 연결에 낸 문장은 그 뒤에 줄을 선다. 줄에서 취소된 문장은 돌지 않는다.
    """

    def __init__(self, connector: Callable[[], sqlite3.Connection], iter_chunk_size: int) -> None:
        self._opened_file: list[str] = []
        super().__init__(partial(_connect_and_name, connector, self._opened_file), iter_chunk_size)
        _check_aiosqlite()
        self._line = asyncio.Lock()  # 문장을 내는 줄. 쓰기 차례를 기다리는 BEGIN이 쥐고 있다
        self._unsettled: set[asyncio.Task[Any]] = set()  # 냈지만 아직 끝나지 않은 문장
        self._write_turn: asyncio.Lock | None = None
        self._stopped: asyncio.Future[Any] | None = None

    def stop(self) -> asyncio.Future[Any] | None:
        self._stopped = super().stop()
        return self._stopped

    async def _open(self) -> aiosqlite.Connection:
        try:
            return await super()._connect()
        except BaseException:
            # aiosqlite는 열지 못하면 스레드에 정지를 청하고 기다리지 않는다. 그사이 루프가 닫히면
            # 스레드가 마지막 결과를 넘기다 "Event loop is closed"로 죽는다.
            if self._stopped is not None:
                await self._stopped
            raise

    async def _connect(self) -> aiosqlite.Connection:
        try:
            return await _track(_driving_clock(), self._open)
        except asyncio.CancelledError:
            if self._connection is not None:
                # 열리기는 했지만 부른 쪽은 연결을 받지 못한다. 닫지 않으면 스레드가 남는다.
                await self.close()
            raise

    async def _execute(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        execute: Callable[..., Awaitable[Any]] = super()._execute
        clock = _driving_clock()
        if clock is None:
            return await execute(fn, *args, **kwargs)
        async with self._line:
            if _takes_write_lock(args):
                await self._take_write_turn()
            outcome = _outcome(self._submit(clock, partial(execute, fn, *args, **kwargs)))
        return await outcome

    def _submit(self, clock: VirtualClock, make: Callable[[], Awaitable[Any]]) -> asyncio.Task[Any]:
        statement = _launch(clock, make)
        self._unsettled.add(statement)
        # 태스크 안에서 부르지 않는다. 시작하기 전에 취소된 태스크는 본문을 한 줄도 돌지 않는다.
        statement.add_done_callback(self._settle)
        return statement

    async def _take_write_turn(self) -> None:
        """파일의 쓰기 차례를 받는다. 이미 트랜잭션 안이면 그대로 두어 SQLite가 거절하게 한다."""
        if self._unsettled:
            # 앞에 낸 COMMIT이 끝나야 이 BEGIN이 트랜잭션 밖에서 시작하는지 안다. 그리고 앞 문장의
            # _settle이 아직 돌지 않은 이 BEGIN의 차례를 넘겨 버리지 않는다.
            await asyncio.wait(self._unsettled)
        file = self._opened_file[0]
        if self._write_turn is None and file:  # 메모리 데이터베이스는 다른 연결과 겹치지 않는다
            turn = _write_turn_of(file)
            await turn.acquire()
            self._write_turn = turn

    def _settle(self, statement: asyncio.Task[Any]) -> None:
        """문장 하나가 끝났다. 트랜잭션 밖이면(커밋, 롤백, 실패한 BEGIN) 차례를 넘긴다."""
        self._unsettled.discard(statement)
        if not _in_transaction(self._connection):
            self._end_write_turn()

    async def close(self) -> None:
        try:
            await _track(_driving_clock(), super().close)
        finally:
            self._end_write_turn()

    def _end_write_turn(self) -> None:
        turn, self._write_turn = self._write_turn, None
        if turn is not None:
            turn.release()


def tracked_connect(
    database: str | Path, *, iter_chunk_size: int = 64, **kwargs: Any
) -> TrackedConnection:
    """`aiosqlite.connect`와 같은 모양(`await`하거나 `async with`)의 추적 연결."""
    return TrackedConnection(partial(sqlite3.connect, database, **kwargs), iter_chunk_size)


def _check_aiosqlite() -> None:
    """덮어쓴 메서드를 aiosqlite가 정말 부르는 판인지 본다.

    비공개 이름이 바뀌면 오류 없이 추적만 풀려, 가상 하루가 실행마다 달라진다.
    """
    surface = vars(aiosqlite.Connection)
    known = aiosqlite.__version__.startswith(_KNOWN_AIOSQLITE)
    if not known or any(name not in surface for name in _RELIED_ON):
        raise VirtualTimeError(
            f"aiosqlite {aiosqlite.__version__}의 연결은 추적할 줄 모른다. "
            "tracked_sqlite.py를 새 소스와 맞추고 test_aiosqlite_private_surface를 고친다"
        )


def _connect_and_name(
    connector: Callable[[], sqlite3.Connection], opened_file: list[str]
) -> sqlite3.Connection:
    """작업 스레드에서 연결을 열고 SQLite가 푼 실제 경로를 적는다(URI, 상대 경로, 링크)."""
    connection = connector()
    opened_file[:] = [connection.execute("PRAGMA database_list").fetchone()[2]]
    return connection


def _driving_clock() -> VirtualClock | None:
    """작업을 알릴 시계. 추적 중인 작업 안에서는 없다(바깥이 이미 알렸다)."""
    if _TRACKING.get():
        return None
    loop = asyncio.get_running_loop()
    return loop.clock if isinstance(loop, VirtualEventLoop) else None


def _takes_write_lock(args: tuple[Any, ...]) -> bool:
    return bool(args) and isinstance(args[0], str) and bool(_TAKES_WRITE_LOCK.match(args[0]))


def _write_turn_of(file: str) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    assert isinstance(loop, VirtualEventLoop)  # 시계가 붙은 루프에서만 차례를 받는다
    return loop._write_turns.setdefault(file, asyncio.Lock())


def _in_transaction(connection: sqlite3.Connection | None) -> bool:
    if connection is None:
        return False
    try:
        return connection.in_transaction
    except sqlite3.ProgrammingError:
        return False  # 이미 닫혔다


async def _track[T](clock: VirtualClock | None, make: Callable[[], Awaitable[T]]) -> T:
    """제 차례에 `make()`를 돌리고, 결과를 넘겨받을 때까지 가상 시간을 붙잡는다."""
    if clock is None:
        return await make()
    return await _outcome(_launch(clock, make))


def _launch[T](clock: VirtualClock, make: Callable[[], Awaitable[T]]) -> asyncio.Task[T]:
    """제 차례에 `make()`를 도는 내부 태스크를 띄운다."""

    async def in_turn() -> T:
        seq = clock.quiescence.begin()
        try:
            await clock.quiescence._start(seq)
            return await make()
        finally:
            await clock.quiescence.end(seq)

    # 빈 문맥에서 돌린다. 부른 쪽의 문맥을 물려주면, 문맥으로 앱의 태스크를 찾아 취소하는 e2e
    # 하네스(testing.md 7.2절)가 스레드에서 아직 도는 작업까지 끊는다.
    context = contextvars.Context()
    context.run(_TRACKING.set, True)
    return asyncio.get_running_loop().create_task(
        in_turn(), name=TRACKED_TASK_NAME, context=context
    )


async def _outcome[T](task: asyncio.Task[T]) -> T:
    """끝날 때까지 기다린다. 도중에 취소되면 기억해 두었다가 다 끝난 뒤에 올린다."""
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.wait((task,))
        except asyncio.CancelledError as exc:
            cancelled = exc
    if cancelled is None:
        return task.result()
    if not task.cancelled():
        task.exception()  # 회수하지 않으면 "exception was never retrieved" 로그가 남는다
    # 올라가는 예외는 traceback으로 지나온 프레임을 전부 붙든다. 거기에 태스크가 남으면 그 결과(읽다
    # 만 커서)도 살아남아, 읽기 스냅샷이 닫히지 않고 이 연결의 다음 쓰기가 "database is locked"다.
    del task
    raise cancelled.with_traceback(None)

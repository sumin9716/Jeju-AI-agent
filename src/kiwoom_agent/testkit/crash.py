"""프로세스 사망의 모사(testing.md 6.2절).

e2e는 한 프로세스 안에서 돈다. 그래서 프로세스의 죽음은 화신(incarnation) 하나가 바깥과 닿는 모든
경계를 한순간에 끊는 것으로 모사한다. 원장·HTTP·WebSocket의 경계가 `ProcessCell` 하나를 나눠 보고,
셀이 죽은 순간부터 아무것도 통과시키지 않는다. 남은 태스크와 핸들은 커널 대신 `reap`이 거둔다.

경계를 지나던 중에 죽으면 그 일은 끝까지 되고 결과만 잃는다. 이미 스레드나 서버에 닿은 것은 실제
충돌에서도 되돌릴 수 없고, 닿은 것이 언제나 끝나야 같은 실행이 같은 원장을 남긴다.
"""

import asyncio
import re
import sqlite3
from collections.abc import Callable, Collection, Generator, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, NoReturn, Self

from kiwoom_agent.core.ports_broker import WsConnection, WsConnector
from kiwoom_agent.vtime.tracked_sqlite import TrackedConnection

if TYPE_CHECKING:
    import aiosqlite
    import httpx

_COMMIT: Final = re.compile(r"\s*(COMMIT|END)\b", re.IGNORECASE)
_THREAD_EXIT_S: Final = 1.0


class SimulatedCrash(BaseException):
    """모사한 프로세스 사망. `except Exception`이 삼키지 못하도록 `BaseException`이다."""


class ProcessCell:
    """화신 하나의 생사. 처음에는 살아 있고, 한 번 죽으면 되살아나지 않는다."""

    def __init__(self) -> None:
        self._dead = asyncio.Event()
        self._reason = ""
        self._sockets: list[WsConnection] = []  # reap이 닫을 서버 쪽 세션

    @property
    def alive(self) -> bool:
        return not self._dead.is_set()

    def kill(self, reason: str = "") -> None:
        """이 순간부터 모든 경계가 `SimulatedCrash`다. 다시 불러도 처음의 이유가 남는다."""
        if self.alive:
            self._reason = reason
            self._dead.set()

    def check(self) -> None:
        """죽었으면 `SimulatedCrash`."""
        if not self.alive:
            raise SimulatedCrash(self._reason)

    def die(self, reason: str = "") -> NoReturn:
        """부른 자리에서 죽는다."""
        self.kill(reason)
        raise SimulatedCrash(self._reason)

    async def wait_dead(self) -> None:
        await self._dead.wait()

    @contextmanager
    def _crossing(self) -> Iterator[None]:
        """경계 하나를 지난다. 지나는 동안 죽었으면 결과도 오류도 돌려주지 않는다."""
        self.check()
        try:
            yield
        except Exception:
            self.check()
            raise
        self.check()


# --------------------------------------------------------------------------- 원장


class CrashingConnect:
    """`tracked_connect`와 같은 모양의 호출체. `on_commit`은 커밋이 끝날 때마다 불린다."""

    def __init__(self, cell: ProcessCell, *, on_commit: Callable[[], None] | None = None) -> None:
        self._cell = cell
        self._on_commit = on_commit
        self.connections: list[TrackedConnection] = []  # 지금까지 만든 것 전부. reap에 넘긴다

    def __call__(
        self, database: str | Path, *, iter_chunk_size: int = 64, **kwargs: Any
    ) -> TrackedConnection:
        self._cell.check()
        connector = partial(sqlite3.connect, database, **kwargs)
        connection = _CrashingConnection(connector, iter_chunk_size, self._cell, self._on_commit)
        self.connections.append(connection)
        return connection


class _CrashingConnection(TrackedConnection):
    def __init__(
        self,
        connector: Callable[[], sqlite3.Connection],
        iter_chunk_size: int,
        cell: ProcessCell,
        on_commit: Callable[[], None] | None,
    ) -> None:
        super().__init__(connector, iter_chunk_size)
        self._cell = cell
        self._on_commit = on_commit

    def __await__(self) -> "Generator[Any, None, aiosqlite.Connection]":
        self._cell.check()  # 스레드를 시작하기 전에 본다
        return super().__await__()

    async def _connect(self) -> "aiosqlite.Connection":
        with self._cell._crossing():
            return await super()._connect()

    async def _execute(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        if self._connection is not None and fn == self._connection.close:
            # `close`가 셀을 이미 봤거나 `reap`이 부른 것이다. 여기서 막으면 핸들이 샌다.
            return await super()._execute(fn, *args, **kwargs)
        done = False

        def run(*args: Any, **kwargs: Any) -> Any:
            nonlocal done
            result = fn(*args, **kwargs)
            done = True
            return result

        with self._cell._crossing():
            try:
                return await super()._execute(run, *args, **kwargs)
            finally:
                # 부른 쪽이 취소돼도 추적 연결은 문장이 끝난 뒤에 돌아온다. 그 커밋도 알린다.
                if done and _commits(fn, args) and self._on_commit and self._cell.alive:
                    self._on_commit()

    async def close(self) -> None:
        with self._cell._crossing():
            await super().close()


def _commits(fn: Callable[..., Any], args: tuple[Any, ...]) -> bool:
    if getattr(fn, "__name__", "") == "commit":
        return True
    return bool(args) and isinstance(args[0], str) and _COMMIT.match(args[0]) is not None


# --------------------------------------------------------------------------- HTTP


@dataclass(frozen=True, slots=True)
class RequestInfo:
    seq: int  # 이 전송이 받은 순서. 1부터
    method: str
    path: str
    headers: Mapping[str, str] = field(repr=False)  # 토큰이 들어 있다. 이름은 소문자


class CrashingTransport:
    """`httpx.AsyncBaseTransport`의 모양. `before` → `inner` → `after` 순서로 지난다.

    훅이 `cell.die()`를 부르면 그 자리에서 죽는다. `after`에서 죽은 요청은 서버에 닿았고 응답만
    잃은 것이다.
    """

    def __init__(
        self,
        inner: Any,
        cell: ProcessCell,
        *,
        before: Callable[[RequestInfo], None] | None = None,
        after: Callable[[RequestInfo], None] | None = None,
    ) -> None:
        self._inner = inner
        self._cell = cell
        self._before = before
        self._after = after
        self._seq = 0

    async def handle_async_request(self, request: "httpx.Request") -> "httpx.Response":
        self._seq += 1
        info = RequestInfo(self._seq, request.method, request.url.path, dict(request.headers))
        self._call(self._before, info)
        with self._cell._crossing():
            response: httpx.Response = await self._inner.handle_async_request(request)
        self._call(self._after, info)
        return response

    def _call(self, hook: Callable[[RequestInfo], None] | None, info: RequestInfo) -> None:
        with self._cell._crossing():
            if hook is not None:
                hook(info)

    async def aclose(self) -> None:
        if self._cell.alive:
            await self._inner.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()


# --------------------------------------------------------------------------- WebSocket


class CrashingWsConnector:
    """`WsConnector`. 안쪽 연결은 죽은 뒤 `reap`이 닫는다."""

    def __init__(self, inner: WsConnector, cell: ProcessCell) -> None:
        self._inner = inner
        self._cell = cell

    async def connect(self, url: str, *, open_timeout_s: float) -> WsConnection:
        with self._cell._crossing():
            connection = await self._inner.connect(url, open_timeout_s=open_timeout_s)
            self._cell._sockets.append(connection)
        return _CrashingWsConnection(connection, self._cell)


class _CrashingWsConnection:
    def __init__(self, inner: WsConnection, cell: ProcessCell) -> None:
        self._inner = inner
        self._cell = cell

    async def send(self, text: str) -> None:
        with self._cell._crossing():
            await self._inner.send(text)

    async def recv(self) -> str:
        with self._cell._crossing():
            return await self._inner.recv()

    async def close(self, code: int = 1000, reason: str = "") -> None:
        # 닫기는 예외를 내지 않는 것이 포트의 계약이라, 죽은 뒤에는 조용히 아무 일도 하지 않는다.
        if self._cell.alive:
            await self._inner.close(code, reason)


# --------------------------------------------------------------------------- 뒷정리


async def reap(
    cell: ProcessCell,
    tasks: Collection[asyncio.Task[Any]],
    connections: Collection[TrackedConnection],
) -> None:
    """죽은 화신이 남긴 것을 거둔다. 살아 있으면 먼저 죽인다. 여러 번 불러도 된다.

    태스크를 취소하고 끝나기를 기다린다. 그 정리 코드는 돌지만 어떤 경계도 지나지 못하고, 태스크가
    낸 예외는 버린다(죽은 프로세스의 예외는 아무도 보지 못한다). 그다음 핸들을 커밋 없이 닫으므로
    열린 트랜잭션은 롤백된다. 원장에는 아무것도 쓰지 않는다.

    Raises:
        AssertionError: 연결을 닫았는데도 그 스레드가 끝나지 않는다.
    """
    cell.kill("reap")
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks)
    for task in tasks:
        if not task.cancelled():
            task.exception()  # 회수하지 않으면 "exception was never retrieved" 로그가 남는다
    for connection in connections:
        await TrackedConnection.close(connection)  # 죽은 셀을 보지 않는 길
        thread = connection._thread
        if thread.is_alive():
            thread.join(_THREAD_EXIT_S)  # 마지막 결과는 이미 돌려줬다. 함수에서 나오기만 하면 된다
        if thread.is_alive():
            raise AssertionError("원장 연결을 닫았는데 스레드가 남아 있다")
    for socket in cell._sockets:
        await socket.close()

"""`testkit/crash.py`: 프로세스 사망의 모사. 죽은 뒤에는 어떤 경계도 통과하지 못한다."""

import asyncio
import sqlite3
import threading
from collections.abc import Awaitable, Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import pytest

from kiwoom_agent.core.errors import WsClosed
from kiwoom_agent.testkit.crash import (
    CrashingConnect,
    CrashingTransport,
    CrashingWsConnector,
    ProcessCell,
    RequestInfo,
    SimulatedCrash,
    reap,
)
from kiwoom_agent.testkit.fakes import FakeWsConnection, FakeWsConnector
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import TrackedConnection


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    path = tmp_path / "ledger.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("CREATE TABLE rows (v INTEGER UNIQUE)")
    return path


def _committed(path: Path) -> list[int]:
    """새 연결로 본 값."""
    with closing(sqlite3.connect(path)) as conn:
        return [value for (value,) in conn.execute("SELECT v FROM rows ORDER BY v")]


async def _begin(connection: TrackedConnection, value: int) -> None:
    await connection.execute("BEGIN IMMEDIATE")
    await connection.execute("INSERT INTO rows VALUES (?)", (value,))


# --------------------------------------------------------------------------- 셀


def test_except_exception_does_not_swallow_the_crash() -> None:
    cell = ProcessCell()

    def app() -> None:
        try:
            cell.die("전원이 나갔다")
        except Exception:
            pytest.fail("죽은 프로세스는 자기 죽음을 처리하지 못한다")

    with pytest.raises(SimulatedCrash, match="전원이 나갔다"):
        app()


@virtual
async def test_a_cell_dies_once(clock: VirtualClock) -> None:
    cell = ProcessCell()
    assert cell.alive
    cell.check()
    async with asyncio.TaskGroup() as group:
        watcher = group.create_task(cell.wait_dead())
        await clock.sleep(1)
        assert not watcher.done()
        cell.kill("첫 이유")
        cell.kill("둘째 이유")
    assert not cell.alive
    for touch in (cell.check, lambda: cell.die("셋째 이유")):
        with pytest.raises(SimulatedCrash, match="첫 이유"):
            touch()


# --------------------------------------------------------------------------- 원장


@pytest.mark.parametrize(
    "commit",
    [
        lambda connection: connection.execute("COMMIT"),
        lambda connection: connection.execute_fetchall("  end transaction"),
        lambda connection: connection.commit(),
    ],
    ids=["COMMIT", "END", "commit()"],
)
@virtual
async def test_a_commit_survives_the_crash_right_after_it(
    ledger: Path, commit: Callable[[TrackedConnection], Awaitable[object]]
) -> None:
    cell = ProcessCell()
    connect = CrashingConnect(cell, on_commit=lambda: cell.die("커밋 직후"))
    connection = await connect(ledger, isolation_level=None)
    await _begin(connection, 1)
    assert cell.alive  # 커밋이 아닌 문장은 알리지 않는다
    with pytest.raises(SimulatedCrash, match="커밋 직후"):
        await commit(connection)
    await reap(cell, [], connect.connections)
    assert _committed(ledger) == [1]


@virtual
async def test_on_commit_runs_before_the_caller_goes_on(ledger: Path) -> None:
    cell = ProcessCell()
    order: list[str] = []
    connect = CrashingConnect(cell, on_commit=lambda: order.append(f"훅 {_committed(ledger)}"))
    async with connect(ledger, isolation_level=None) as connection:
        with pytest.raises(sqlite3.OperationalError):
            await connection.execute("COMMIT")  # 열린 트랜잭션이 없다. 실패한 커밋은 알리지 않는다
        await _begin(connection, 1)
        await connection.execute("COMMIT")
        order.append("부른 쪽")
        await _begin(connection, 2)
        await connection.execute("ROLLBACK")
        assert await connection.execute_fetchall("SELECT v FROM rows") == [(1,)]
    assert order == ["훅 [1]", "부른 쪽"]


@virtual
async def test_an_open_transaction_dies_with_the_process(ledger: Path) -> None:
    cell = ProcessCell()
    connect = CrashingConnect(cell)
    connection = await connect(ledger, isolation_level=None)
    await _begin(connection, 1)
    cell.kill("트랜잭션 도중")
    for touch in (
        lambda: connection.execute("COMMIT"),
        lambda: connection.commit(),
        lambda: connection.execute("SELECT 1"),
        lambda: connection.close(),
    ):
        with pytest.raises(SimulatedCrash, match="트랜잭션 도중"):
            await touch()
    assert connection.in_transaction  # 아무것도 스레드에 닿지 않았다
    await reap(cell, [], connect.connections)
    assert _committed(ledger) == []
    # 잠금도 풀려서 다음 화신이 곧바로 쓴다.
    async with CrashingConnect(ProcessCell())(ledger, isolation_level=None) as successor:
        await _begin(successor, 2)
        await successor.execute("COMMIT")
    assert _committed(ledger) == [2]


@virtual
async def test_a_dead_process_opens_nothing(ledger: Path) -> None:
    cell = ProcessCell()
    connect = CrashingConnect(cell)
    not_yet_opened = connect(ledger)
    before = threading.active_count()
    cell.kill()
    with pytest.raises(SimulatedCrash):
        connect(ledger)
    with pytest.raises(SimulatedCrash):
        await not_yet_opened
    assert threading.active_count() == before
    await reap(cell, [], connect.connections)


@virtual
async def test_a_commit_already_in_the_thread_stands(ledger: Path) -> None:
    cell = ProcessCell()
    connect = CrashingConnect(cell, on_commit=lambda: pytest.fail("죽은 뒤에는 부르지 않는다"))
    connection = await connect(ledger, isolation_level=None)
    await _begin(connection, 1)

    async def commit() -> None:
        with pytest.raises(SimulatedCrash):
            await connection.execute("COMMIT")

    async with asyncio.TaskGroup() as group:
        group.create_task(commit())
        await asyncio.sleep(0)  # 문장이 스레드로 갔고 결과는 아직 돌아오지 않았다
        cell.kill()
    await reap(cell, [], connect.connections)
    assert _committed(ledger) == [1]


@virtual
async def test_a_commit_is_noted_even_if_its_caller_was_cancelled(ledger: Path) -> None:
    noted: list[int] = []
    cell = ProcessCell()
    connect = CrashingConnect(cell, on_commit=lambda: noted.extend(_committed(ledger)))
    async with connect(ledger, isolation_level=None) as connection:
        await _begin(connection, 1)
        async with asyncio.TaskGroup() as group:
            commit = group.create_task(connection.execute_fetchall("COMMIT"))
            await asyncio.sleep(0)
            commit.cancel()
        assert commit.cancelled()
        assert noted == [1]


@virtual
async def test_an_error_reaches_only_a_living_caller(ledger: Path) -> None:
    cell = ProcessCell()
    connect = CrashingConnect(cell)
    connection = await connect(ledger, isolation_level=None)
    await connection.execute("INSERT INTO rows VALUES (1)")
    with pytest.raises(sqlite3.IntegrityError):
        await connection.execute("INSERT INTO rows VALUES (1)")

    async def insert_again() -> None:
        with pytest.raises(SimulatedCrash):
            await connection.execute("INSERT INTO rows VALUES (1)")

    async with asyncio.TaskGroup() as group:
        group.create_task(insert_again())
        await asyncio.sleep(0)
        cell.kill()
    await reap(cell, [], connect.connections)


# --------------------------------------------------------------------------- HTTP


class _Server:
    """받은 경로를 적는 안쪽 전송. `reply`가 예외면 그것을 던진다."""

    def __init__(self, reply: Exception | None = None) -> None:
        self.received: list[str] = []
        self.closed = 0
        self._reply = reply

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.received.append(request.url.path)
        if self._reply is not None:
            raise self._reply
        return httpx.Response(200, json={"n": len(self.received)})

    async def aclose(self) -> None:
        self.closed += 1


def _client(transport: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=transport, base_url="http://broker.test")


@virtual
async def test_requests_pass_through_the_hooks_in_order() -> None:
    server = _Server()
    seen: list[tuple[str, RequestInfo, int]] = []
    transport = CrashingTransport(
        server,
        ProcessCell(),
        before=lambda info: seen.append(("before", info, len(server.received))),
        after=lambda info: seen.append(("after", info, len(server.received))),
    )
    async with _client(transport) as client:
        first = await client.post("/order", headers={"Authorization": "Bearer t0ken"})
        await client.get("/balance")
    assert first.json() == {"n": 1}
    assert [(when, info.seq, info.method, info.path, n) for when, info, n in seen] == [
        ("before", 1, "POST", "/order", 0),
        ("after", 1, "POST", "/order", 1),
        ("before", 2, "GET", "/balance", 1),
        ("after", 2, "GET", "/balance", 2),
    ]
    info = seen[0][1]
    assert info.headers["authorization"] == "Bearer t0ken"
    assert "t0ken" not in repr(info)  # 실패 메시지에 토큰이 찍히지 않는다
    assert server.closed == 1


@pytest.mark.parametrize(
    ("point", "received"),
    [
        pytest.param("before", [], id="before-the-request-left"),
        pytest.param("after", ["/order"], id="the-response-was-lost"),
    ],
)
@pytest.mark.parametrize("how", ["die", "kill"])
@virtual
async def test_dying_in_a_hook(point: str, received: list[str], how: str) -> None:
    cell = ProcessCell()
    server = _Server()

    def crash(_info: RequestInfo) -> None:
        getattr(cell, how)(point)

    hooks = {point: crash}
    async with _client(CrashingTransport(server, cell, **hooks)) as client:
        with pytest.raises(SimulatedCrash, match=point):
            await client.post("/order")
        assert server.received == received
        with pytest.raises(SimulatedCrash, match=point):
            await client.post("/order")
        assert server.received == received
    assert server.closed == 0  # 죽은 프로세스는 닫기 인사도 하지 못한다


@pytest.mark.parametrize("reply", [None, httpx.ReadTimeout("늦었다")], ids=["response", "error"])
@virtual
async def test_dying_while_the_server_answers(reply: Exception | None) -> None:
    cell = ProcessCell()

    class _Slow(_Server):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            cell.kill("응답을 기다리다가")
            return await super().handle_async_request(request)

    server = _Slow(reply)
    after: list[RequestInfo] = []
    async with _client(CrashingTransport(server, cell, after=after.append)) as client:
        with pytest.raises(SimulatedCrash):
            await client.post("/order")
    assert server.received == ["/order"]
    assert after == []


# --------------------------------------------------------------------------- WebSocket


@virtual
async def test_websocket_passes_through_while_alive() -> None:
    inner = FakeWsConnector()
    connector = CrashingWsConnector(inner, ProcessCell())
    connection = await connector.connect("ws://broker.test", open_timeout_s=1.0)
    server = inner.connections[0]
    assert server.url == "ws://broker.test"
    await connection.send("안녕")
    server.push("반가워")
    assert server.sent == ["안녕"]
    assert await connection.recv() == "반가워"
    await connection.close(1001, "이만")
    assert server.closed == (1001, "이만")
    with pytest.raises(WsClosed):
        await connection.recv()


@virtual
async def test_websocket_after_death() -> None:
    inner = FakeWsConnector()
    cell = ProcessCell()
    connector = CrashingWsConnector(inner, cell)
    connection = await connector.connect("ws://broker.test", open_timeout_s=1.0)
    server = inner.connections[0]

    async def listen() -> None:
        with pytest.raises(SimulatedCrash):
            await connection.recv()

    async with asyncio.TaskGroup() as group:
        group.create_task(listen())
        await asyncio.sleep(0)
        cell.kill()
        server.push("죽은 뒤에 온 체결")  # 받을 프로세스가 없다
    with pytest.raises(SimulatedCrash):
        await connection.send("주문")
    with pytest.raises(SimulatedCrash):
        await connector.connect("ws://broker.test", open_timeout_s=1.0)
    await connection.close()  # 닫기는 예외를 내지 않는 것이 포트의 계약이다
    assert (server.sent, server.closed) == ([], None)
    assert len(inner.connections) == 1

    await reap(cell, [], [])
    assert server.closed == (1000, "")


@virtual
async def test_dying_while_a_websocket_opens() -> None:
    cell = ProcessCell()

    class _Slow(FakeWsConnector):
        async def connect(self, url: str, *, open_timeout_s: float) -> FakeWsConnection:
            cell.kill("여는 동안")
            return await super().connect(url, open_timeout_s=open_timeout_s)

    inner = _Slow()
    with pytest.raises(SimulatedCrash, match="여는 동안"):
        await CrashingWsConnector(inner, cell).connect("ws://broker.test", open_timeout_s=1.0)
    await reap(cell, [], [])
    assert [server.closed for server in inner.connections] == [(1000, "")]  # 서버에 남지 않는다


# --------------------------------------------------------------------------- 뒷정리


@virtual
async def test_reap_leaves_nothing_behind(clock: VirtualClock, ledger: Path) -> None:
    threads = threading.active_count()
    cell = ProcessCell()
    connect = CrashingConnect(cell)
    connection = await connect(ledger, isolation_level=None)
    await _begin(connection, 1)
    cleaned: list[str] = []

    async def worker() -> None:
        """죽을 때 정리하면서 원장에 쓰려고 한다."""
        try:
            await clock.sleep(3600)
        finally:
            cleaned.append("worker")
            await connection.execute("COMMIT")

    async def failed() -> None:
        raise RuntimeError("죽기 직전의 버그")

    async def finished() -> str:
        return "끝"

    tasks = [asyncio.create_task(job()) for job in (worker, failed, finished)]
    await clock.sleep(1)
    assert cell.alive
    killed_at = clock.now()
    # 살아 있으면 먼저 죽인다. 태스크가 낸 예외를 회수하지 않으면 플러그인의 로그 검사가 실패한다.
    await reap(cell, tasks, connect.connections)
    assert not cell.alive
    assert clock.now() == killed_at  # 자던 태스크를 깨웠지, 다 잘 때까지 기다리지 않았다
    assert cleaned == ["worker"]
    assert all(task.done() for task in tasks)
    assert asyncio.all_tasks() == {asyncio.current_task()}
    assert threading.active_count() == threads
    assert _committed(ledger) == []


@virtual
async def test_reap_can_be_repeated(ledger: Path) -> None:
    cell = ProcessCell()
    connect = CrashingConnect(cell)
    await connect(ledger, isolation_level=None)
    task = asyncio.create_task(asyncio.Event().wait())
    for _ in range(2):
        await reap(cell, [task], connect.connections)
    assert task.cancelled()

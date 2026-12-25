"""`VirtualEventLoop`과 `run_virtual`(testing.md 4.4절, 4.5절)."""

import asyncio
import gc
import random
import socket
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.vtime import loop as vloop
from kiwoom_agent.vtime.clock import Pace, VirtualClock
from kiwoom_agent.vtime.loop import (
    RealIoForbidden,
    VirtualEventLoop,
    VirtualTimeError,
    VirtualTimeLeak,
    VirtualTimeRunaway,
    VirtualTimeStall,
    run_virtual,
)
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

START = datetime(2026, 12, 22, 23, 20, tzinfo=UTC)


async def _forever(_: VirtualClock | None = None) -> None:
    await asyncio.get_running_loop().create_future()


async def _turns(count: int) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


# --------------------------------------------------------------------------- 진행


@pytest.mark.parametrize("real_io", ["none", "timers", "sockets"])
def test_time_only_advances_when_idle(real_io: vloop.RealIo) -> None:
    async def main(clock: VirtualClock) -> list[tuple[str, float]]:
        log: list[tuple[str, float]] = []

        async def busy() -> None:
            await _turns(200)
            log.append(("busy", clock.monotonic()))

        async def sleeper() -> None:
            await clock.sleep(1e-6)
            log.append(("sleeper", clock.monotonic()))

        await asyncio.gather(sleeper(), busy())
        return log

    log = run_virtual(main, start=START, real_io=real_io)
    assert log == [("busy", 0.0), ("sleeper", 1e-6)]


def test_virtual_day_runs_in_seconds() -> None:
    """08:20~16:05의 1초 주기 27,900번. 수용 한도는 실제 5초다."""

    async def main(clock: VirtualClock) -> int:
        ticks = 0
        for _ in range(27_900):
            await clock.sleep(1)
            ticks += 1
        assert clock.monotonic() == 27_900.0
        return ticks

    began = time.monotonic()
    assert run_virtual(main, start=START) == 27_900
    assert time.monotonic() - began < 5.0


@pytest.mark.parametrize("debug", [False, True])
def test_debug_switches_the_loop(debug: bool) -> None:
    async def main(_: VirtualClock) -> bool:
        return asyncio.get_running_loop().get_debug()

    assert run_virtual(main, start=START, debug=debug) is debug


def test_returns_the_result_and_passes_the_error_through() -> None:
    async def value(clock: VirtualClock) -> float:
        await clock.sleep(2)
        return clock.monotonic()

    async def error(_: VirtualClock) -> None:
        raise LookupError("main failed")

    async def leave(_: VirtualClock) -> None:
        raise SystemExit(3)

    assert run_virtual(value, start=START) == 2.0
    with pytest.raises(LookupError, match="main failed"):
        run_virtual(error, start=START)
    with pytest.raises(SystemExit):
        run_virtual(leave, start=START)


def test_deterministic_under_thread_jitter(tmp_path: Path) -> None:
    """스레드가 얼마나 걸리든 사건의 순서와 시각, 읽은 값, 원장의 내용이 같다."""

    def run(attempt: int) -> bytes:
        jitter = random.Random(attempt)
        file = tmp_path / f"{attempt}.sqlite3"

        async def main(clock: VirtualClock) -> str:
            log: list[str] = []

            def note(text: str) -> None:
                log.append(f"{clock.now().isoformat()} {text}")

            async with (
                tracked_connect(file, isolation_level=None) as one,
                tracked_connect(file, isolation_level=None) as two,
            ):
                await one.execute("PRAGMA journal_mode = WAL")
                await one.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, who TEXT)")
                for conn in (one, two):
                    # 아래 뒤처리(200바퀴)보다 훨씬 짧거나 훨씬 길다.
                    await conn.create_function(
                        "jitter", 0, lambda: time.sleep(jitter.choice((0, 0.002)))
                    )

                async def write(name: str, conn: Any, turns: int) -> None:
                    for _ in range(4):
                        await clock.sleep(1)
                        await conn.execute("BEGIN IMMEDIATE")
                        await conn.execute("INSERT INTO t (who) VALUES (?)", (name,))
                        await conn.execute("SELECT jitter()")
                        await conn.execute("COMMIT")
                        await _turns(turns)
                        note(f"{name} wrote")

                async def read() -> None:
                    # 쓰는 쪽과 같은 순간에 잇따라 읽는다. 다른 연결의 커밋이 보이는 때도 같아야
                    # 한다.
                    for _ in range(4):
                        await clock.sleep(1)
                        for _ in range(4):
                            rows = await two.execute_fetchall("SELECT count(*), jitter() FROM t")
                            note(f"read {list(rows)}")

                await asyncio.gather(write("one", one, 200), write("two", two, 50), read())
                rows = await one.execute_fetchall("SELECT id, who FROM t ORDER BY id")
                return "\n".join([*log, str(list(rows))])

        return run_virtual(main, start=START).encode()

    first, *others = [run(attempt) for attempt in range(5)]
    assert (first.count(b" wrote"), first.count(b"read ")) == (8, 16)
    assert others == [first] * 4


def test_sets_of_tasks_are_walked_in_the_same_order_every_time() -> None:
    """태스크의 집합을 주소 순서로 훑으면 같은 seed가 프로세스마다 다른 원장을 만든다.

    같은 순간에 끝난 태스크(`done`), 실패한 `TaskGroup`이 취소하는 형제, `main`이 남긴 태스크를
    차례로 본다.
    """

    def run(attempt: int) -> list[list[str]]:
        orders: list[list[str]] = []
        kept: list[asyncio.Task[None]] = []

        def scatter(index: int) -> None:
            # 시도마다 태스크 사이에 다른 수의 객체를 끼워 주소를 흩뜨린다. 루프를 거치지 않고 만든
            # 것이라 프로그램이 만드는 태스크는 어느 시도나 같다.
            kept.extend(asyncio.Task(asyncio.sleep(0)) for _ in range(index * attempt % 5))

        async def main(clock: VirtualClock) -> None:
            async def work(name: str, order: list[str], *, fails: bool = False) -> None:
                try:
                    await clock.sleep(1)
                    if fails:
                        raise LookupError(name)
                    await clock.sleep(1)
                finally:
                    order.append(name)

            finished = set()
            for index in range(20):
                scatter(index)
                finished.add(asyncio.create_task(work("", []), name=f"done{index}"))
            done, _ = await asyncio.wait(finished)
            orders.append([task.get_name() for task in done])

            orders.append([])
            with suppress(BaseExceptionGroup):
                async with asyncio.TaskGroup() as group:
                    for index in range(20):
                        scatter(index)
                        group.create_task(work(f"child{index}", orders[-1], fails=index == 0))

            orders.append([])
            for index in range(20):
                scatter(index)
                kept.append(asyncio.create_task(work(f"left{index}", orders[-1])))
            await asyncio.sleep(0)

        run_virtual(main, start=START, leak_check=False)
        return orders

    first, *others = [run(attempt) for attempt in range(3)]
    assert [len(order) for order in first] == [20, 20, 20]
    assert others == [first] * 2


def test_tasks_are_made_as_on_a_plain_loop(caplog: pytest.LogCaptureFixture) -> None:
    """순서를 매기는 것 말고는 보통의 루프가 만드는 태스크와 같다."""

    class Mine(asyncio.Task[Any]): ...

    async def main(_: VirtualClock) -> VirtualEventLoop:
        loop = asyncio.get_running_loop()
        assert isinstance(loop, VirtualEventLoop)
        named, unnamed = (
            loop.create_task(asyncio.sleep(0), name="named"),
            loop.create_task(asyncio.sleep(0)),
        )
        # 디버그 모드의 repr은 태스크를 만든 줄을 가리킨다.
        assert f"created at {__file__}:" in repr(named)
        assert named.get_name() == "named"
        assert unnamed.get_name().startswith("Task-")

        loop.set_task_factory(lambda loop, coro, **options: Mine(coro, loop=loop, **options))
        made = loop.create_task(asyncio.sleep(0), name="mine")
        loop.set_task_factory(None)
        assert (type(made), made.get_name()) == (Mine, "mine")
        await asyncio.gather(named, unnamed, made)
        return loop

    closed = run_virtual(main, start=START, debug=True)
    late = asyncio.sleep(0)
    with pytest.raises(RuntimeError, match="closed"):
        closed.create_task(late)
    late.close()
    gc.collect()
    assert "destroyed but it is pending" not in caplog.text


def test_time_waits_for_a_timer_that_is_due_soon() -> None:
    """아주 짧은 실제 타이머가 남은 동안 가상 시간이 가면, 몇 초가 갈지가 실행마다 다르다."""

    async def main(clock: VirtualClock) -> list[float]:
        async def tick() -> None:
            while True:
                await clock.sleep(1)

        ticker = asyncio.create_task(tick())
        seen = []
        for _ in range(5):
            await asyncio.sleep(0.0005)
            seen.append(clock.monotonic())
        ticker.cancel()
        with suppress(asyncio.CancelledError):
            await ticker
        return seen

    assert run_virtual(main, start=START) == [0.0] * 5


# --------------------------------------------------------------------------- 나아가지 못하는 실행


@pytest.mark.parametrize("auto", [True, False])
def test_stall_detected_with_dump(monkeypatch: pytest.MonkeyPatch, auto: bool) -> None:
    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.2)
    cleaned: list[float] = []

    async def wait_for_nothing() -> None:
        await _forever()

    async def main(clock: VirtualClock) -> None:
        async with asyncio.TaskGroup() as group:
            for name in ("outbox", "audit"):
                group.create_task(wait_for_nothing(), name=name)
            try:
                await _forever()
            finally:
                await clock.sleep(30)  # 정리 코드의 가상 대기는 수동 시계에서도 풀린다
                cleaned.append(clock.monotonic())

    began = time.monotonic()
    with pytest.raises(VirtualTimeStall, match=r"stalled: .*오지 않을 것을 기다린다") as caught:
        run_virtual(main, start=START, auto=auto)

    assert 0.2 <= time.monotonic() - began < 5.0
    assert cleaned == [30.0]
    dump = caught.value.dump
    names = [line.split()[1] for line in dump.splitlines() if line.startswith("태스크 ")]
    assert names == ["main", "audit", "outbox"]
    # 태스크마다 멈춰 있는 자리를 바깥에서 안으로 적는다.
    waiting = dump.partition("태스크 outbox")[2].splitlines()[1:]
    assert [line.rpartition(".")[2].rpartition(" ")[2] for line in waiting] == [
        "wait_for_nothing",
        "_forever",
    ]
    assert all(line.strip().startswith(f"{__file__}:") for line in waiting)
    assert "2026-12-23T08:20:00.000000+09:00" in dump
    assert ("자동" if auto else "수동") in dump
    # pytest와 traceback이 덤프를 함께 찍는다.
    assert caught.value.__notes__ == [dump]
    # main이 멈춰 있던 자리가 원인으로 이어진다.
    assert isinstance(caught.value.__cause__, BaseException)


def test_manual_clock_without_advance_is_a_stall(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.1)

    async def main(clock: VirtualClock) -> None:
        await clock.sleep(1)

    with pytest.raises(VirtualTimeStall, match="advance를 부르는 쪽이 없다"):
        run_virtual(main, start=START, auto=False)


async def _timer(clock: VirtualClock) -> None:
    await clock.sleep(1)


async def _advance(clock: VirtualClock) -> None:
    await clock.advance(1)


async def _hold(clock: VirtualClock) -> None:
    async with clock.hold():
        await asyncio.sleep(0.002)


async def _statement(clock: VirtualClock) -> None:
    # 스레드가 아주 빨라서 "도는 중"인 때를 selector가 한 번도 보지 못한 문장이다.
    await clock.quiescence.end(clock.quiescence.begin())


@pytest.mark.parametrize("progress", [_timer, _advance, _hold, _statement])
def test_progress_restarts_the_stall_count(
    monkeypatch: pytest.MonkeyPatch, progress: Callable[[VirtualClock], Awaitable[None]]
) -> None:
    """정체는 마지막으로 나아간 뒤부터 센다. 실제 타이머가 섞인 실행의 빈 시간을 합치지 않는다."""
    real_s = 0.0
    monkeypatch.setattr(vloop, "_real_now", lambda: real_s)

    async def main(clock: VirtualClock) -> None:
        nonlocal real_s
        for _ in range(4):
            await asyncio.sleep(0.002)  # 할 일이 없는 지점을 selector가 본다
            real_s += vloop.VTIME_STALL_REAL_S * 0.6
            await progress(clock)

    run_virtual(main, start=START, auto=progress is not _advance, real_io="timers")
    assert real_s > vloop.VTIME_STALL_REAL_S * 2


def test_cleanup_gets_its_own_stall_count(monkeypatch: pytest.MonkeyPatch) -> None:
    """정체로 끝난 실행도 정리는 처음부터 센다. 이어서 세면 잠깐 기다리는 정리까지 끊긴다."""
    real_s = 0.0
    monkeypatch.setattr(vloop, "_real_now", lambda: real_s)
    cleaned: list[str] = []

    async def main(_: VirtualClock) -> None:
        nonlocal real_s
        try:
            await asyncio.sleep(0.002)  # 할 일이 없는 지점을 selector가 본다
            real_s += vloop.VTIME_STALL_REAL_S + 1
            await _forever()
        finally:
            await asyncio.sleep(0.002)
            cleaned.append("cleaned")

    with pytest.raises(VirtualTimeStall, match="stalled"):
        run_virtual(main, start=START, real_io="timers")
    assert cleaned == ["cleaned"]


def test_busy_spin_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vloop, "VTIME_BUSY_REAL_S", 0.1)

    async def spin() -> None:
        while True:
            await _turns(1)

    async def main(_: VirtualClock) -> None:
        await asyncio.create_task(spin(), name="spinner")

    with pytest.raises(VirtualTimeStall, match="no idle point") as caught:
        run_virtual(main, start=START)
    assert "태스크 spinner" in caught.value.dump


def test_long_run_is_not_a_spin(monkeypatch: pytest.MonkeyPatch) -> None:
    """한도는 한가한 지점마다 새로 센다. 콜백이 많고 오래 걸리는 실행이라고 멈춘 것은 아니다."""
    real_s = 0.0
    monkeypatch.setattr(vloop, "_real_now", lambda: real_s)

    async def main(clock: VirtualClock) -> float:
        nonlocal real_s
        for _ in range(3):
            real_s += vloop.VTIME_BUSY_REAL_S * 0.9
            await _turns(2_000)
            await clock.sleep(1)
        return clock.monotonic()

    assert run_virtual(main, start=START) == 3.0


def test_runaway_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vloop, "VTIME_MAX_SPAN_S", 100.0)
    ticks: list[float] = []
    cleaned: list[float] = []

    async def main(clock: VirtualClock) -> None:
        try:
            while True:
                await clock.sleep(1)
                ticks.append(clock.monotonic())
        finally:
            await clock.sleep(5)  # 한도를 넘긴 뒤의 정리도 잘 수 있다
            cleaned.append(clock.monotonic())

    with pytest.raises(VirtualTimeRunaway, match="runaway"):
        run_virtual(main, start=START)
    assert (ticks[-1], cleaned) == (100.0, [105.0])


def test_wall_budget() -> None:
    async def main(clock: VirtualClock) -> None:
        while True:
            await clock.sleep(0.001)

    began = time.monotonic()
    with pytest.raises(VirtualTimeStall, match="wall budget"):
        run_virtual(main, start=START, max_wall_s=0.05)
    assert 0.05 <= time.monotonic() - began < 5.0


def test_wall_budget_covers_a_hold() -> None:
    """`hold` 동안은 정체를 세지 않는다. 실제 시간의 예산만은 그대로 지킨다."""

    async def main(clock: VirtualClock) -> None:
        async with clock.hold():
            await _forever()

    with pytest.raises(VirtualTimeStall, match="wall budget") as caught:
        run_virtual(main, start=START, max_wall_s=0.05)
    assert "holds 1" in caught.value.dump


def test_stuck_thread_work_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vloop, "VTIME_INFLIGHT_REAL_S", 0.1)
    release = threading.Event()

    async def main(_: VirtualClock) -> None:
        try:
            await asyncio.get_running_loop().run_in_executor(None, release.wait, 5)
        finally:
            release.set()

    with pytest.raises(VirtualTimeStall, match="tracked operation stuck") as caught:
        run_virtual(main, start=START)
    assert "inflight 1" in caught.value.dump


class _WatchedReal:
    """손으로 보내는 실제 시계. 스레드의 일이 selector가 그 시각을 볼 때까지 기다릴 수 있다."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = 0.0
        self._looks = threading.Semaphore(0)
        monkeypatch.setattr(vloop, "_real_now", self._read)
        monkeypatch.setattr(vloop, "VTIME_IDLE_POLL_S", 0.001)

    def _read(self) -> float:
        self._looks.release()
        return self.now

    def let_the_loop_look(self) -> None:
        while self._looks.acquire(blocking=False):
            pass
        for _ in range(3):
            assert self._looks.acquire(timeout=5)


@pytest.mark.parametrize("at_once", [False, True])
def test_long_series_of_thread_work_is_not_stuck(
    monkeypatch: pytest.MonkeyPatch, at_once: bool
) -> None:
    """한도는 작업 하나의 것이다. 쉬지 않고 이어지는 짧은 작업은 합쳐서 세지 않는다."""
    real = _WatchedReal(monkeypatch)

    def work() -> None:
        real.now += vloop.VTIME_INFLIGHT_REAL_S * 0.9
        real.let_the_loop_look()

    async def main(clock: VirtualClock) -> float:
        loop = asyncio.get_running_loop()
        with ThreadPoolExecutor(1) as executor:
            if at_once:
                await asyncio.gather(*(loop.run_in_executor(executor, work) for _ in range(8)))
            else:
                for _ in range(8):
                    await loop.run_in_executor(executor, work)
        return clock.monotonic()

    assert run_virtual(main, start=START) == 0.0
    assert real.now > vloop.VTIME_INFLIGHT_REAL_S * 7


def test_long_thread_work_inside_hold_is_not_stuck(monkeypatch: pytest.MonkeyPatch) -> None:
    """실제 LLM 호출처럼 `hold` 안에서 오래 걸리는 일은 멈춘 것이 아니다."""
    real = _WatchedReal(monkeypatch)

    def work() -> str:
        real.let_the_loop_look()
        real.now += vloop.VTIME_INFLIGHT_REAL_S * 3
        real.let_the_loop_look()
        return "answer"

    async def main(clock: VirtualClock) -> str:
        async with clock.hold():
            return await asyncio.to_thread(work)

    assert run_virtual(main, start=START) == "answer"


def test_thread_work_is_timed_from_its_own_start(monkeypatch: pytest.MonkeyPatch) -> None:
    """빠르기를 맞춘 실행처럼 작업 사이에 흐른 실제 시간은 다음 작업이 쓴 시간이 아니다."""
    real = _WatchedReal(monkeypatch)

    async def main(clock: VirtualClock) -> float:
        for _ in range(2):
            await asyncio.to_thread(real.let_the_loop_look)
            real.now += vloop.VTIME_INFLIGHT_REAL_S * 2
        return clock.monotonic()

    assert run_virtual(main, start=START) == 0.0


# --------------------------------------------------------------------------- 실제 I/O


async def _echo_once() -> bytes:
    """루프백 서버를 열어 한 줄을 주고받고, 태스크와 소켓을 남기지 않고 닫는다."""
    served = asyncio.Event()

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(await reader.readline())
        writer.close()
        served.set()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    async with server:
        reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
        writer.write(b"hello\n")
        answer = await reader.readline()
        await served.wait()
        writer.close()
        await writer.wait_closed()
    return answer


@pytest.mark.parametrize("real_io", ["none", "timers"])
def test_real_socket_forbidden(real_io: vloop.RealIo) -> None:
    async def main(clock: VirtualClock) -> float:
        with (
            socket.create_server(("127.0.0.1", 0)) as listener,
            pytest.raises(RealIoForbidden, match="실제 소켓"),
        ):
            await asyncio.open_connection(*listener.getsockname())
        await clock.sleep(1)  # 막힌 뒤에도 실행은 이어진다
        return clock.monotonic()

    assert run_virtual(main, start=START, real_io=real_io) == 1.0


def test_sockets_mode_allows_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.0)  # 이 모드는 정체를 세지 않는다

    async def main(clock: VirtualClock) -> bytes:
        await asyncio.sleep(0.12)
        await clock.sleep(1)
        return await _echo_once()

    assert run_virtual(main, start=START, real_io="sockets") == b"hello\n"


@pytest.mark.parametrize(
    "use_timer",
    [
        lambda: asyncio.sleep(0.01),
        lambda: asyncio.wait_for(asyncio.get_running_loop().create_future(), 1),
        lambda: asyncio.wait([asyncio.get_running_loop().create_future()], timeout=1),
    ],
    ids=["sleep", "wait_for", "wait"],
)
def test_real_timer_forbidden(use_timer: Callable[[], Awaitable[Any]]) -> None:
    async def main(clock: VirtualClock) -> float:
        with pytest.raises(RealIoForbidden, match="실제 타이머"):
            await use_timer()
        loop = asyncio.get_running_loop()
        with pytest.raises(RealIoForbidden, match="_note_secret"):
            loop.call_later(0.5, _Holder("token-1234")._note_secret)
        # "곧"은 허용한다. 라이브러리가 양보하려고 쓰는 아주 짧은 타이머다.
        soon = loop.create_future()
        loop.call_later(0.0001, soon.set_result, None)
        await soon
        await clock.sleep(1)
        return clock.monotonic()

    assert run_virtual(main, start=START) == 1.0


class _Holder:
    """repr에 비밀이 드러나는 객체. 예외 메시지에 나오면 안 된다."""

    def __init__(self, secret: str) -> None:
        self.secret = secret

    def __repr__(self) -> str:
        return f"_Holder({self.secret})"

    def _note_secret(self) -> None: ...


def test_forbidden_timer_does_not_print_the_bound_object() -> None:
    async def main(_: VirtualClock) -> str:
        with pytest.raises(RealIoForbidden) as caught:
            asyncio.get_running_loop().call_later(1, _Holder("token-1234")._note_secret)
        return str(caught.value)

    assert "token-1234" not in run_virtual(main, start=START)


def test_timers_mode_allows_real_timer(monkeypatch: pytest.MonkeyPatch) -> None:
    # 한 번에 기다리는 시간이 길어도 실제 타이머는 제때 온다.
    monkeypatch.setattr(vloop, "VTIME_IDLE_POLL_S", 5.0)

    async def main(clock: VirtualClock) -> float:
        began = time.monotonic()
        await asyncio.sleep(0.02)
        await asyncio.wait_for(asyncio.sleep(0.001), 1)
        assert clock.monotonic() == 0.0
        return time.monotonic() - began

    assert 0.02 <= run_virtual(main, start=START, real_io="timers") < 2.0


def test_timers_mode_lets_time_pass_between_short_timers() -> None:
    """실제 타이머를 허용하는 모드에서는 아주 짧은 것도 가상 시간을 붙잡지 않는다."""

    async def main(clock: VirtualClock) -> float:
        async def poll() -> None:
            for _ in range(100_000):
                await asyncio.sleep(0.0005)

        poller = asyncio.create_task(poll())
        await clock.sleep(100)
        poller.cancel()
        with suppress(asyncio.CancelledError):
            await poller
        return clock.monotonic()

    assert run_virtual(main, start=START, real_io="timers") == 100.0


def test_hold_allows_real_io_in_the_strictest_mode() -> None:
    async def main(clock: VirtualClock) -> tuple[bytes, float]:
        asleep = asyncio.create_task(clock.sleep(1))
        async with clock.hold():
            await asyncio.sleep(0.002)
            answer = await _echo_once()
            assert not asleep.done()
            # 실제 클라이언트가 남기고 간 긴 타이머가 나온 뒤의 가상 시간을 붙잡지는 않는다.
            lingering = asyncio.get_running_loop().call_later(3600, print)
        await asleep
        lingering.cancel()
        with pytest.raises(RealIoForbidden):
            await asyncio.sleep(0.01)
        return answer, clock.monotonic()

    assert run_virtual(main, start=START) == (b"hello\n", 1.0)


def test_real_event_comes_before_virtual_time() -> None:
    """한가해지는 바로 그 순간에 와 있는 실제 I/O는 다음 타이머보다 먼저다."""

    async def main(clock: VirtualClock) -> tuple[float, float]:
        loop = asyncio.get_running_loop()
        arrived: asyncio.Future[float] = loop.create_future()
        reader, writer = socket.socketpair()
        with reader, writer:

            def read() -> None:
                reader.recv(1)
                arrived.set_result(clock.monotonic())

            async def write_then_sleep() -> None:
                writer.send(b"x")  # 이 뒤로 준비된 콜백이 없다
                await clock.sleep(1)

            loop.add_reader(reader, read)
            sleeping = asyncio.create_task(write_then_sleep())
            seen_at = await arrived
            loop.remove_reader(reader)
            await sleeping
        return seen_at, clock.monotonic()

    assert run_virtual(main, start=START, real_io="sockets") == (0.0, 1.0)


def test_unknown_real_io_mode_is_rejected() -> None:
    with pytest.raises(ValueError, match="timer'"):
        run_virtual(_forever, start=START, real_io="timer")  # type: ignore[arg-type]


# --------------------------------------------------------------------------- executor


def test_executor_work_is_tracked() -> None:
    async def main(clock: VirtualClock) -> list[tuple[str, float]]:
        log: list[tuple[str, float]] = []

        async def timer() -> None:
            await clock.sleep(1)
            log.append(("timer", clock.monotonic()))

        async def thread() -> None:
            for call in (
                asyncio.to_thread(time.sleep, 0.1),
                asyncio.get_running_loop().run_in_executor(None, time.sleep, 0.1),
            ):
                await call
                log.append(("thread", clock.monotonic()))

        await asyncio.gather(timer(), thread())
        assert clock.quiescence.inflight == 0
        return log

    assert run_virtual(main, start=START) == [("thread", 0.0), ("thread", 0.0), ("timer", 1.0)]


def test_failed_executor_work_does_not_freeze_time() -> None:
    def fail() -> None:
        raise LookupError("in thread")

    async def main(clock: VirtualClock) -> float:
        loop = asyncio.get_running_loop()
        with pytest.raises(LookupError, match="in thread"):
            await loop.run_in_executor(None, fail)
        closed = ThreadPoolExecutor(1)
        closed.shutdown()
        with pytest.raises(RuntimeError, match="shutdown"):
            await loop.run_in_executor(closed, fail)

        await clock.sleep(1)
        assert clock.quiescence.inflight == 0
        return clock.monotonic()

    assert run_virtual(main, start=START) == 1.0


def test_thread_may_wait_for_loop_work() -> None:
    """스레드 함수가 루프에 맡긴 SQLite 작업을 기다려도 서로를 기다리지 않는다."""

    async def main(clock: VirtualClock) -> tuple[list[Any], float]:
        loop = asyncio.get_running_loop()
        async with tracked_connect(":memory:") as conn:

            async def query() -> list[Any]:
                return [tuple(row) for row in await conn.execute_fetchall("SELECT 42")]

            def ask_loop() -> list[Any]:
                return asyncio.run_coroutine_threadsafe(query(), loop).result(5)

            return await asyncio.to_thread(ask_loop), clock.monotonic()

    assert run_virtual(main, start=START) == ([(42,)], 0.0)


# --------------------------------------------------------------------------- 끝과 정리


def test_leftover_tasks_reported() -> None:
    ended: list[str] = []

    async def background(name: str) -> None:
        try:
            await _forever()
        finally:
            ended.append(name)
            # 정리하다 남긴 태스크도 치운다. 그래도 이름은 main이 남긴 것을 댄다.
            background_tasks.append(asyncio.create_task(_forever(), name="respawned"))

    async def main(_: VirtualClock) -> str:
        for name in ("poller", "outbox"):
            background_tasks.append(asyncio.create_task(background(name), name=name))
        await asyncio.sleep(0)
        return "result"

    background_tasks: list[asyncio.Task[None]] = []
    with pytest.raises(VirtualTimeLeak) as caught:
        run_virtual(main, start=START)
    assert str(caught.value).endswith(": outbox, poller")
    assert sorted(ended) == ["outbox", "poller"]
    assert "background" in caught.value.dump

    ended.clear()
    assert run_virtual(main, start=START, leak_check=False) == "result"
    assert sorted(ended) == ["outbox", "poller"]
    assert all(task.cancelled() for task in background_tasks)


@pytest.mark.parametrize("auto", [True, False])
def test_cleanup_can_sleep_on_virtual_clock(auto: bool) -> None:
    ended: list[float] = []

    async def main(clock: VirtualClock) -> None:
        async def background() -> None:
            try:
                await _forever()
            finally:
                await clock.sleep(5)
                ended.append(clock.monotonic())
                more.append(asyncio.create_task(second()))
                await asyncio.sleep(0)  # second가 시작하게 한다

        async def second() -> None:
            try:
                await _forever()
            finally:
                await clock.sleep(2)
                ended.append(clock.monotonic())

        more = [asyncio.create_task(background())]
        await asyncio.sleep(0)

    run_virtual(main, start=START, auto=auto, leak_check=False)
    # 정리하다 새로 만든 태스크까지 가상 시계 위에서 정리된다.
    assert ended == [5.0, 7.0]


@pytest.mark.parametrize("in_use", [False, True])
def test_unfinished_async_generator_is_closed_on_virtual_time(
    caplog: pytest.LogCaptureFixture, in_use: bool
) -> None:
    """남은 태스크가 돌리던 것이면 태스크부터 멈춘다. 도는 제너레이터를 닫으려 하면 오류다."""
    closed: list[float] = []

    async def main(clock: VirtualClock) -> None:
        async def ticks() -> AsyncIterator[int]:
            try:
                while True:
                    yield 1
                    await clock.sleep(60)
            finally:
                await clock.sleep(3)
                closed.append(clock.monotonic())

        async def consume() -> None:
            async for _ in ticks():
                pass

        if in_use:
            kept.append(asyncio.create_task(consume()))
            await asyncio.sleep(0)
        else:
            kept.append(ticks())
            await anext(kept[0])

    kept: list[Any] = []
    run_virtual(main, start=START, leak_check=False)
    assert closed == [3.0]
    assert caplog.records == []  # asyncio는 닫다가 난 오류를 로그에만 남긴다


@pytest.mark.parametrize(
    ("wait", "reason"),
    [
        ("event", "stalled: 실제 0.1초"),
        ("spin", "no idle point: 실제 0.3초"),
        ("clock", "정리가 실제 0.3초"),
    ],
    ids=["event", "spin", "clock"],
)
def test_task_that_refuses_to_stop_does_not_hang(
    monkeypatch: pytest.MonkeyPatch, wait: str, reason: str
) -> None:
    monkeypatch.setattr(vloop, "VTIME_DRAIN_REAL_S", 0.1)
    monkeypatch.setattr(vloop, "VTIME_BUSY_REAL_S", 0.3)

    async def main(clock: VirtualClock) -> None:
        async def stubborn() -> None:
            while True:
                with suppress(asyncio.CancelledError):
                    if wait == "event":
                        await _forever()
                    elif wait == "spin":
                        await asyncio.sleep(0)
                    else:
                        await clock.sleep(0.001)

        kept.append(asyncio.create_task(stubborn(), name="stubborn"))
        await asyncio.sleep(0)

    kept: list[asyncio.Task[None]] = []
    began = time.monotonic()
    with pytest.raises(VirtualTimeStall, match=reason) as caught:
        run_virtual(main, start=START)
    assert time.monotonic() - began < 5.0
    assert "태스크 stubborn" in caught.value.dump
    assert isinstance(caught.value.__cause__, VirtualTimeLeak)
    kept.clear()


@pytest.mark.parametrize("then", ["return", "wait_again", "raise"])
def test_stall_is_reported_even_if_main_swallows_it(
    monkeypatch: pytest.MonkeyPatch, then: str
) -> None:
    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.05)
    monkeypatch.setattr(vloop, "VTIME_DRAIN_REAL_S", 0.05)

    async def main(_: VirtualClock) -> str:
        with suppress(asyncio.CancelledError):
            await _forever()
        if then == "wait_again":
            await _forever()
        if then == "raise":
            raise LookupError("cleanup failed")
        return "looks fine"

    with pytest.raises(VirtualTimeStall, match=r"0\.05") as caught:
        run_virtual(main, start=START)
    cause = {"return": type(None), "wait_again": VirtualTimeStall, "raise": LookupError}
    assert type(caught.value.__cause__) is cause[then]


@pytest.mark.parametrize("stubborn", [False, True])
def test_main_error_wins_over_leak(monkeypatch: pytest.MonkeyPatch, stubborn: bool) -> None:
    """main이 실패한 이유가 먼저다. 태스크가 남았거나 그것을 정리하지 못한 것은 그다음이다."""
    monkeypatch.setattr(vloop, "VTIME_DRAIN_REAL_S", 0.05)

    async def background() -> None:
        while stubborn:
            with suppress(asyncio.CancelledError):
                await _forever()
        await _forever()

    async def main(_: VirtualClock) -> None:
        kept.append(asyncio.create_task(background()))
        await asyncio.sleep(0)
        raise LookupError("main failed")

    kept: list[asyncio.Task[None]] = []
    with pytest.raises(LookupError, match="main failed"):
        run_virtual(main, start=START)
    assert kept[0].cancelled() is not stubborn


def test_error_during_cleanup_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    async def background() -> None:
        try:
            await _forever()
        finally:
            raise LookupError("cleanup broke")

    async def main(_: VirtualClock) -> str:
        kept.append(asyncio.create_task(background()))
        await asyncio.sleep(0)
        return "result"

    kept: list[asyncio.Task[None]] = []
    assert run_virtual(main, start=START, leak_check=False) == "result"
    (record,) = [record for record in caplog.records if record.name == "asyncio"]
    assert "정리하는 중에 난 예외" in record.getMessage()
    assert record.exc_info is not None
    assert str(record.exc_info[1]) == "cleanup broke"


def test_keyboard_interrupt_is_not_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ctrl-C는 정리 단계에서도 그대로 나간다."""
    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.05)

    async def main(_: VirtualClock) -> None:
        try:
            await _forever()
        finally:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_virtual(main, start=START)


@pytest.mark.parametrize(
    ("ending", "cause"),
    [("return", type(None)), ("raise", LookupError), ("stall", VirtualTimeStall)],
)
def test_interrupt_during_cleanup_leaves_at_once(
    monkeypatch: pytest.MonkeyPatch, ending: str, cause: type
) -> None:
    """정리하는 중에 온 Ctrl-C도 그대로 나간다. 테스트의 시간 제한도 같은 길이다.

    시계를 떼지 않고 나가면 루프를 닫으며 executor를 기다리는 실제 타이머가 막혀, Ctrl-C가
    `RealIoForbidden`으로 바뀐다. 취소를 거부하는 태스크를 루프에 남기면 닫다가 영영 멈춘다.
    """

    async def interrupted() -> None:
        try:
            await _forever()
        finally:
            raise KeyboardInterrupt

    async def stubborn() -> None:
        while True:
            with suppress(asyncio.CancelledError):
                await _forever()

    async def main(_: VirtualClock) -> None:
        await asyncio.to_thread(int)  # 기본 executor를 만든다
        kept.extend((asyncio.create_task(interrupted()), asyncio.create_task(stubborn())))
        await asyncio.sleep(0)
        if ending == "raise":
            raise LookupError("main failed")
        if ending == "stall":
            await _forever()

    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.01)
    kept: list[asyncio.Task[None]] = []
    with pytest.raises(KeyboardInterrupt) as caught:
        run_virtual(main, start=START)
    # 진짜 이유가 그 전의 실패였으면 원인으로 따라 나온다.
    assert type(caught.value.__cause__) is cause
    assert [task.done() for task in kept] == [True, False]
    assert kept[0].exception() is caught.value


# --------------------------------------------------------------------------- 붙이기와 떼기


def test_detached_loop_is_plain() -> None:
    async def use_real_things() -> bytes:
        await asyncio.sleep(0.005)
        assert await asyncio.to_thread(threading.get_ident) != threading.get_ident()
        return await _echo_once()

    clock = VirtualClock(START)
    with asyncio.Runner(loop_factory=VirtualEventLoop) as runner:
        loop = runner.get_loop()
        assert isinstance(loop, VirtualEventLoop)
        assert (loop.clock, loop.real_io) == (None, None)
        assert runner.run(use_real_things()) == b"hello\n"

        loop.attach(clock)
        assert (loop.clock, loop.real_io) == (clock, "none")
        runner.run(clock.sleep(3))
        assert clock.monotonic() == 3.0
        with pytest.raises(RealIoForbidden):
            runner.run(use_real_things())

        loop.detach()
        loop.detach()
        assert loop.clock is None
        assert runner.run(use_real_things()) == b"hello\n"
        with pytest.raises(RuntimeError, match="모는 루프가 없다"):
            runner.run(clock.sleep(1))
    assert clock.monotonic() == 3.0


def test_failure_without_main_leaves_the_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """`attach`만 쓰면 취소할 main을 모른다. 감지한 실패는 루프 밖으로 곧장 나온다."""
    monkeypatch.setattr(vloop, "VTIME_STALL_REAL_S", 0.05)
    with asyncio.Runner(loop_factory=VirtualEventLoop) as runner:
        loop = runner.get_loop()
        assert isinstance(loop, VirtualEventLoop)
        loop.attach(VirtualClock(START))
        with pytest.raises(VirtualTimeStall):
            runner.run(_forever())
        loop.detach()


def test_attach_rejects_conflicts() -> None:
    clock = VirtualClock(START)
    first, second = VirtualEventLoop(), VirtualEventLoop()
    try:
        first.attach(clock)
        with pytest.raises(RuntimeError, match="이미"):
            first.attach(VirtualClock(START))
        with pytest.raises(RuntimeError, match="이미"):
            second.attach(clock)
        with pytest.raises(ValueError, match="max_wall_s"):
            second.attach(VirtualClock(START), pace=Pace(1), max_wall_s=1)
        assert second.clock is None
    finally:
        first.close()
        second.close()


def test_run_virtual_rejects_a_running_loop() -> None:
    async def main() -> None:
        with pytest.raises(RuntimeError, match="도는 루프"):
            run_virtual(_forever, start=START)

    asyncio.run(main())


def test_every_error_has_a_dump() -> None:
    kinds = (VirtualTimeStall, VirtualTimeRunaway, VirtualTimeLeak, RealIoForbidden)
    for kind in kinds:
        assert issubclass(kind, VirtualTimeError)
        assert (kind("m").dump, str(kind("m", dump="state"))) == ("", "m")
        assert kind("m", dump="state").dump == "state"

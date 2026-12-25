"""`Watchdog`과 `NullWatchdog`(ops.md 3.5절). 벽시계는 손으로 밀고, 끝내는 함수는 바꿔 끼운다."""

import asyncio
import contextlib
import json
import os
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import NoReturn

import pytest

from kiwoom_agent.runtime import watchdog as module
from kiwoom_agent.runtime.watchdog import (
    CHECK_INTERVAL_S,
    LAG_WINDOW_S,
    STAMP_INTERVAL_S,
    NullWatchdog,
    Watchdog,
    WatchdogLike,
)

STALL_S = 30.0


class _Exited(Exception):
    """`os._exit` 대신 난다."""


class _ManualWall:
    def __init__(self) -> None:
        self.t = 1000.0
        self.looks = threading.Semaphore(0)  # 감시 스레드가 시계를 본 횟수

    def wall_now(self) -> datetime:
        return datetime(2026, 1, 5, tzinfo=UTC) + timedelta(seconds=self.t)

    def wall_monotonic(self) -> float:
        if threading.current_thread() is not threading.main_thread():
            self.looks.release()
        return self.t


class _Bench:
    def __init__(self, *, check_interval_s: float = CHECK_INTERVAL_S) -> None:
        self.wall = _ManualWall()
        self.exits: list[int] = []
        self.reader, self.writer = os.pipe()
        self.watchdog = Watchdog(
            self.wall,
            stall_s=STALL_S,
            check_interval_s=check_interval_s,
            exit_fn=self._exit,
            stderr_fd=self.writer,
        )

    def _exit(self, code: int) -> None:
        self.exits.append(code)
        # 스레드에서 난 예외는 pytest가 실패로 센다. 그쪽은 돌아가서 스스로 끝난다.
        if threading.current_thread() is threading.main_thread():
            raise _Exited(code)

    def check(self) -> int | None:
        return self.watchdog.check_once(self.wall.t)

    def stderr(self) -> str:
        """지금까지 적힌 것. 파이프가 비어 있어도 기다리지 않는다."""
        os.set_blocking(self.reader, False)
        try:
            return os.read(self.reader, 1 << 16).decode()
        except BlockingIOError:
            return ""

    def close(self) -> None:
        self.watchdog.stop()
        os.close(self.reader)
        with contextlib.suppress(OSError):
            os.close(self.writer)


@pytest.fixture
def bench() -> Iterator[_Bench]:
    made = _Bench()
    yield made
    made.close()


@pytest.fixture
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    made = asyncio.new_event_loop()
    yield made
    made.close()


# --------------------------------------------------------------------------- 판정


def test_documented_intervals() -> None:
    """아래 테스트는 상수를 가져다 쓰므로, 값이 문서와 달라진 것은 여기서만 드러난다."""
    assert (STAMP_INTERVAL_S, CHECK_INTERVAL_S, LAG_WINDOW_S) == (1, 5, 30)


def test_check_once_stall_70(bench: _Bench, loop: asyncio.AbstractEventLoop) -> None:
    bench.wall.t += 10_000
    assert bench.check() is None  # 시작 전에는 아무리 지나도 판정하지 않는다
    bench.watchdog.start(loop)
    assert bench.check() is None
    bench.wall.t += STALL_S  # 첫 도장 전에는 시작 시각이 기준이다
    assert bench.check() is None
    bench.wall.t += 0.1
    assert bench.check() == 70
    bench.watchdog.stop()
    assert bench.check() is None


def test_hard_stop_124(bench: _Bench, loop: asyncio.AbstractEventLoop) -> None:
    bench.watchdog.arm_hard_stop(25)
    bench.wall.t += 25
    assert bench.check() is None  # 감시를 시작하기 전이다
    bench.watchdog.start(loop)
    assert bench.check() == 124
    bench.wall.t += 1000
    assert bench.check() == 124  # 루프도 멈췄지만 하드스톱이 먼저다


@pytest.mark.parametrize("budgets", [(25, 40), (40, 25)])
def test_earlier_hard_stop_wins(
    bench: _Bench, loop: asyncio.AbstractEventLoop, budgets: tuple[float, float]
) -> None:
    bench.watchdog.start(loop)
    for budget in budgets:
        bench.watchdog.arm_hard_stop(budget)
    bench.wall.t += 24.9
    assert bench.check() is None
    bench.wall.t += 0.1
    assert bench.check() == 124


def test_disarm(bench: _Bench, loop: asyncio.AbstractEventLoop) -> None:
    bench.watchdog.start(loop)
    bench.watchdog.arm_hard_stop(5)
    bench.watchdog.disarm()
    bench.wall.t += 6
    assert bench.check() is None
    bench.watchdog.arm_hard_stop(20)  # 풀린 기한이 다음 기한에 섞이지 않는다
    bench.wall.t += 19
    assert bench.check() is None
    bench.wall.t += 1
    assert bench.check() == 124


# --------------------------------------------------------------------------- 도장


async def test_stamps_keep_it_alive_and_measure_lag(
    bench: _Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`asyncio.sleep`을 대본으로 바꾼다: 부탁한 시간에 더해 적힌 만큼 늦게 깨어난다."""
    lateness = [0.0, 0.25, 0.0, 0.004]
    asked: list[float] = []
    waiting = asyncio.Event()

    async def scripted_sleep(seconds: float) -> None:
        asked.append(seconds)
        if not lateness:
            waiting.set()
            await asyncio.Event().wait()
        bench.wall.t += seconds + lateness.pop(0)

    monkeypatch.setattr(module, "asyncio", SimpleNamespace(sleep=scripted_sleep))
    bench.watchdog.start(asyncio.get_running_loop())
    bench.wall.t += STALL_S + 1
    assert bench.check() == 70
    stamping = asyncio.ensure_future(bench.watchdog.run_stamp_loop())
    await waiting.wait()
    assert asked == [STAMP_INTERVAL_S] * 5
    assert bench.check() is None
    assert bench.watchdog.loop_lag_ms() == 250

    # 도장이 끊기면 마지막 도장부터 센다.
    bench.wall.t += STALL_S
    assert bench.check() is None
    bench.wall.t += 0.1
    assert bench.check() == 70
    assert bench.watchdog.loop_lag_ms() == 0  # 30초가 지난 지연은 최근 값이 아니다

    stamping.cancel()
    with pytest.raises(asyncio.CancelledError):
        await stamping


@pytest.mark.parametrize(("age_s", "expected"), [(LAG_WINDOW_S, 700), (LAG_WINDOW_S + 0.1, 40)])
def test_lag_window(bench: _Bench, age_s: float, expected: int) -> None:
    bench.watchdog._stamp(late_s=0.7)
    bench.wall.t += age_s
    bench.watchdog._stamp(late_s=0.04)
    assert bench.watchdog.loop_lag_ms() == expected


async def test_late_stamp_does_not_restart_a_stopped_watch(bench: _Bench) -> None:
    """멈춘 뒤에 도장 루프가 한 번 더 돌 수 있다. 그것이 감시를 되살리면 정상 종료가 70이 된다."""
    bench.watchdog.start(asyncio.get_running_loop())
    bench.watchdog.stop()
    bench.watchdog._stamp(late_s=0)
    bench.wall.t += STALL_S * 2
    assert bench.check() is None


# --------------------------------------------------------------------------- 스레드


@pytest.mark.parametrize(
    ("budget", "waited", "code", "reason"),
    [(None, STALL_S + 1, 70, "loop_stall"), (10.0, 10.0, 124, "hard_stop")],
)
def test_thread_ends_the_process(
    loop: asyncio.AbstractEventLoop, budget: float | None, waited: float, code: int, reason: str
) -> None:
    bench = _Bench(check_interval_s=0.001)
    try:
        bench.watchdog.start(loop)
        (thread,) = (thread for thread in threading.enumerate() if thread.name == "watchdog")
        assert thread.daemon  # 멈춘 프로세스의 정상 종료를 붙잡지 않는다
        if budget is not None:
            bench.watchdog.arm_hard_stop(budget)
        for _ in range(3):  # 멀쩡한 동안에는 몇 번을 봐도 끝내지 않는다
            assert bench.wall.looks.acquire(timeout=5)
        assert not bench.exits
        bench.wall.t += waited
        thread.join(5)
        assert not thread.is_alive()
        assert bench.exits == [code]  # 한 번만
        line = json.loads(bench.stderr().splitlines()[0])
        assert (line["code"], line["reason"], line["stalled_s"]) == (code, reason, waited)
    finally:
        bench.close()


def test_start_and_stop_are_idempotent_and_can_repeat(
    bench: _Bench, loop: asyncio.AbstractEventLoop
) -> None:
    def count() -> int:
        return sum(thread.name == "watchdog" for thread in threading.enumerate())

    bench.watchdog.stop()  # 시작한 적이 없어도 된다
    for _ in range(2):
        bench.watchdog.start(loop)
        bench.watchdog.start(loop)
        assert count() == 1
        bench.watchdog.stop()
        bench.watchdog.stop()
        assert count() == 0  # 점검 주기(5초)를 기다리지 않고 곧바로 끝났다
    assert bench.exits == []


# --------------------------------------------------------------------------- 끝내기


def test_exit_writes_stderr_json(bench: _Bench, loop: asyncio.AbstractEventLoop) -> None:
    bench.watchdog.start(loop)
    bench.wall.t += 31.26
    with pytest.raises(_Exited):
        bench.watchdog.exit_now(70, "essential_task: control.dispatcher")
    assert bench.exits == [70]
    first, _, trace = bench.stderr().partition("\n")
    assert json.loads(first) == {
        "event": "watchdog_exit",
        "code": 70,
        "reason": "essential_task: control.dispatcher",
        "stalled_s": 31.3,
    }
    assert "test_exit_writes_stderr_json" in trace  # 모든 스레드의 스택
    assert trace.count("most recent call first") >= 2


def test_exit_before_start_has_no_stall_time(bench: _Bench) -> None:
    with pytest.raises(_Exited):
        bench.watchdog.exit_now(70, "essential_task")
    assert json.loads(bench.stderr().splitlines()[0])["stalled_s"] is None


def test_full_log_pipe_does_not_hold_the_exit(bench: _Bench) -> None:
    """로그를 읽는 쪽이 멈춰 stderr가 가득 찼다. 여기서 기다리면 프로세스가 영영 끝나지 않는다."""
    os.set_blocking(bench.writer, False)
    with contextlib.suppress(BlockingIOError):
        while True:
            os.write(bench.writer, b"x" * 4096)
    os.set_blocking(bench.writer, True)
    with pytest.raises(_Exited):
        bench.watchdog.exit_now(70, "loop_stall")
    assert bench.exits == [70]
    assert os.get_blocking(bench.writer)


def test_closed_stderr_does_not_hold_the_exit(bench: _Bench) -> None:
    os.close(bench.writer)
    with pytest.raises(_Exited):
        bench.watchdog.exit_now(124, "hard_stop")
    assert bench.exits == [124]


# --------------------------------------------------------------------------- NullWatchdog


class _TimerlessLoop(asyncio.SelectorEventLoop):
    """`call_later`도 `call_at`을 거친다."""

    def call_at(self, *args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("타이머를 만들었다")


def test_null_watchdog_has_no_timers() -> None:
    watchdog: WatchdogLike = NullWatchdog()
    threads = threading.active_count()

    async def main() -> None:
        watchdog.start(asyncio.get_running_loop())
        stamping = asyncio.ensure_future(watchdog.run_stamp_loop())
        watchdog.arm_hard_stop(0)
        for _ in range(5):
            await asyncio.sleep(0)
        assert not stamping.done()
        assert watchdog.loop_lag_ms() == 0
        assert threading.active_count() == threads
        watchdog.disarm()
        watchdog.stop()
        stamping.cancel()
        with pytest.raises(asyncio.CancelledError):
            await stamping

    with asyncio.Runner(loop_factory=_TimerlessLoop) as runner:
        runner.run(main())
    with pytest.raises(SystemExit) as caught:
        watchdog.exit_now(70, "loop_stall")
    assert caught.value.code == 70


def test_real_watchdog_does_use_a_timer() -> None:
    """위 검사가 정말로 타이머를 알아보는지 확인한다."""
    with (
        asyncio.Runner(loop_factory=_TimerlessLoop) as runner,
        pytest.raises(AssertionError, match="타이머"),
    ):
        runner.run(Watchdog(_ManualWall(), stall_s=STALL_S).run_stamp_loop())

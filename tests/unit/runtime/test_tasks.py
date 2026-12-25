"""`start_task`와 `Supervisor`(ops.md 3.3절). 시계는 손으로 민다. 실제 타이머는 없다."""

import asyncio
import contextlib
import contextvars
import heapq
import itertools
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from kiwoom_agent.runtime.tasks import (
    BACKOFF_BASE_S,
    BACKOFF_JITTER,
    BACKOFF_MAX_S,
    ESSENTIAL_MAX_DEATHS,
    ESSENTIAL_WINDOW_S,
    EXITED,
    STABLE_AFTER_S,
    Supervisor,
    TaskInfo,
    TaskState,
    start_task,
)

START = datetime(2026, 1, 5, tzinfo=UTC)
RUNNING, BACKOFF, DONE, STOPPED, FAILED = TaskState


# --------------------------------------------------------------------------- 도구


async def _settle(turns: int = 25) -> None:
    """준비된 콜백을 모두 돌린다."""
    for _ in range(turns):
        await asyncio.sleep(0)


class _ManualClock:
    """`Clock`. `advance`가 기다리는 쪽을 시간 순서대로 깨운다."""

    def __init__(self) -> None:
        self._t = 0.0
        self._timers: list[tuple[float, int, asyncio.Future[None]]] = []
        self._order = itertools.count()

    def now(self) -> datetime:
        return START + timedelta(seconds=self._t)

    def monotonic(self) -> float:
        return self._t

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
        else:
            await self._timer(seconds)

    async def sleep_until(self, instant: datetime) -> None:
        await self.sleep((instant - self.now()).total_seconds())

    async def wait_for[T](self, awaitable: Awaitable[T], timeout_s: float) -> T:
        task = asyncio.ensure_future(awaitable)
        timer = self._timer(timeout_s)
        try:
            await asyncio.wait({task, timer}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            timer.cancel()
            if not task.done():
                task.cancel()
                await asyncio.wait({task})
        if task.cancelled():
            raise TimeoutError
        return task.result()

    def _timer(self, seconds: float) -> asyncio.Future[None]:
        future = asyncio.get_running_loop().create_future()
        heapq.heappush(self._timers, (self._t + seconds, next(self._order), future))
        return future

    async def advance(self, seconds: float) -> None:
        target = self._t + seconds
        await _settle()
        while self._timers and self._timers[0][0] <= target:
            self._t, _, future = heapq.heappop(self._timers)
            if not future.done():
                future.set_result(None)
                await _settle()
        self._t = target
        await _settle()


class _Rng:
    def __init__(self, factor: float = 1.0) -> None:
        self.factor = factor
        self.asked: list[tuple[float, float]] = []

    def random(self) -> float:
        return 0.5

    def uniform(self, low: float, high: float) -> float:
        self.asked.append((low, high))
        return self.factor


class _Bench:
    def __init__(self, *, factor: float = 1.0) -> None:
        self.clock = _ManualClock()
        self.pacer = _ManualClock()
        self.rng = _Rng(factor)
        self.fatal: list[str] = []
        self.supervisor = Supervisor(
            self.clock, self.rng, pacer=self.pacer, on_fatal=self.fatal.append
        )

    def info(self, name: str) -> TaskInfo:
        return next(info for info in self.supervisor.snapshot() if info.name == name)

    def states(self) -> list[tuple[str, TaskState]]:
        return [(info.name, info.state) for info in self.supervisor.drain_changes()]


@contextlib.asynccontextmanager
async def _bench(*, factor: float = 1.0) -> AsyncIterator[_Bench]:
    bench = _Bench(factor=factor)
    try:
        yield bench
    finally:
        await bench.supervisor.stop_all(timeout_s=1)


async def _forever() -> None:
    await asyncio.Event().wait()


def _events(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str]]:
    return [(record.levelname, getattr(record, "event", "")) for record in caplog.records]


# --------------------------------------------------------------------------- 되살리기


def test_documented_numbers() -> None:
    """아래 테스트는 상수를 가져다 쓰므로, 값이 문서와 달라진 것은 여기서만 드러난다."""
    assert (BACKOFF_BASE_S, BACKOFF_MAX_S, BACKOFF_JITTER) == (1, 60, (0.8, 1.2))
    assert (STABLE_AFTER_S, ESSENTIAL_MAX_DEATHS, ESSENTIAL_WINDOW_S) == (60, 5, 600)


async def test_spawn_restarts_with_backoff(caplog: pytest.LogCaptureFixture) -> None:
    async with _bench() as bench:
        starts: list[float] = []

        async def dies() -> None:
            starts.append(bench.clock.monotonic())
            raise ValueError("password=x")

        bench.supervisor.spawn("a.loop", dies)
        await _settle()
        assert bench.info("a.loop") == TaskInfo("a.loop", BACKOFF, 1, False, "ValueError", 0.0)
        assert bench.states() == [("a.loop", RUNNING), ("a.loop", BACKOFF)]
        assert bench.supervisor.drain_changes() == ()  # 꺼내면 비워진다

        await bench.clock.advance(7)
        assert starts == [0, 1, 3, 7]  # 1초, 2초, 4초 뒤
        assert bench.info("a.loop").restarts == 4
        assert bench.supervisor.is_alive("a.loop")
        assert bench.rng.asked == [BACKOFF_JITTER] * 4
        assert _events(caplog) == [("ERROR", "task_died")] * 4


async def test_backoff_is_capped_and_never_overflows() -> None:
    """2의 거듭제곱은 천 번쯤에서 float 범위를 넘는다. 감독 루프가 죽으면 아무도 되살리지 못한다."""
    async with _bench(factor=1.2) as bench:
        starts: list[float] = []

        async def dies() -> None:
            starts.append(bench.clock.monotonic())
            raise OSError

        logging.getLogger("kiwoom_agent.runtime.tasks").disabled = True
        try:
            bench.supervisor.spawn("a.loop", dies)
            await bench.clock.advance(72 * 1100)
        finally:
            logging.getLogger("kiwoom_agent.runtime.tasks").disabled = False
        assert len(starts) > 1100
        assert starts[-1] - starts[-2] == pytest.approx(72)  # 60초 x 지터
        assert bench.supervisor.is_alive("a.loop")


async def test_stable_run_resets_backoff() -> None:
    async with _bench() as bench:
        lives = iter([0.0, 0.0, 0.0, STABLE_AFTER_S, 0.0, 0.0])
        ended: list[float] = []
        starts: list[float] = []

        async def loop() -> None:
            starts.append(bench.clock.monotonic())
            await bench.clock.sleep(next(lives))
            ended.append(bench.clock.monotonic())
            raise ValueError

        bench.supervisor.spawn("a.loop", loop)
        await bench.clock.advance(7 + STABLE_AFTER_S + 1 + 1 + 2)
        gaps = [start - end for start, end in zip(starts[1:], ended, strict=False)]
        # 네 번째 실행은 60초를 살았으므로 다시 1초부터 센다(그대로 셌으면 8초다).
        assert gaps == [1, 2, 4, 1, 1, 2]


async def test_normal_return_of_a_loop_is_a_death(caplog: pytest.LogCaptureFixture) -> None:
    async with _bench() as bench:
        runs: list[int] = []

        async def returns() -> None:
            runs.append(1)

        bench.supervisor.spawn("a.loop", returns)
        await bench.clock.advance(1)
        assert len(runs) == 2
        assert (bench.info("a.loop").state, bench.info("a.loop").last_error) == (BACKOFF, EXITED)
        assert _events(caplog) == [("ERROR", "task_exited")] * 2


@pytest.mark.parametrize("error", [None, ValueError("x")])
async def test_without_restart_it_ends_once(error: Exception | None) -> None:
    async with _bench() as bench:
        runs: list[int] = []

        async def once() -> None:
            runs.append(1)
            if error is not None:
                raise error

        bench.supervisor.spawn("a.once", once, restart=False)
        await bench.clock.advance(1000)
        info = bench.info("a.once")
        assert (info.state, info.last_error) == ((FAILED, "ValueError") if error else (DONE, None))
        assert (len(runs), info.restarts, bench.fatal) == (1, 0, [])
        assert not bench.supervisor.is_alive("a.once")


async def test_factory_that_cannot_even_start_is_a_death() -> None:
    async with _bench() as bench:

        def broken() -> Coroutine[Any, Any, None]:
            raise KeyError("x")

        bench.supervisor.spawn("a.loop", broken)
        await _settle()
        assert bench.info("a.loop").last_error == "KeyError"
        assert bench.supervisor.is_alive("a.loop")


# --------------------------------------------------------------------------- 필수 태스크


async def test_essential_five_deaths_calls_on_fatal(caplog: pytest.LogCaptureFixture) -> None:
    async with _bench() as bench:

        async def dies() -> None:
            raise ValueError

        bench.supervisor.spawn("control.dispatcher", dies, essential=True)
        bench.supervisor.spawn("a.other", dies)
        await bench.clock.advance(1 + 2 + 4)
        assert bench.info("control.dispatcher").restarts == ESSENTIAL_MAX_DEATHS - 1
        assert bench.fatal == []

        await bench.clock.advance(8)
        info = bench.info("control.dispatcher")
        assert bench.fatal == ["control.dispatcher"]
        assert (info.state, info.last_error) == (FAILED, "ValueError")
        assert not bench.supervisor.is_alive("control.dispatcher")
        assert _events(caplog).count(("ERROR", "task_gave_up")) == 1

        await bench.clock.advance(1000)
        assert bench.fatal == ["control.dispatcher"]  # 한 번만. 필수가 아닌 쪽은 계속 산다
        assert bench.supervisor.is_alive("a.other")


@pytest.mark.parametrize(
    ("gap_s", "fatal"),
    [((ESSENTIAL_WINDOW_S) / 4, True), (ESSENTIAL_WINDOW_S / 4 + 1, False)],
    ids=["five_within_the_window", "just_outside"],
)
async def test_essential_counts_deaths_only_inside_the_window(gap_s: float, fatal: bool) -> None:
    async with _bench() as bench:

        async def lives_a_while() -> None:
            # 60초 넘게 살다 죽으면 백오프는 늘 1초다. 죽는 간격이 정확히 gap_s가 된다.
            await bench.clock.sleep(gap_s - 1)
            raise ValueError

        bench.supervisor.spawn("a.loop", lives_a_while, essential=True)
        await bench.clock.advance(gap_s * 12)
        assert bench.fatal == (["a.loop"] if fatal else [])


@pytest.mark.parametrize("dies", [True, False])
async def test_essential_without_restart_is_fatal_when_it_dies(dies: bool) -> None:
    async with _bench() as bench:

        async def once() -> None:
            if dies:
                raise ValueError

        bench.supervisor.spawn("sim.pump", once, restart=False, essential=True)
        await _settle()
        assert bench.fatal == (["sim.pump"] if dies else [])


# --------------------------------------------------------------------------- 취소와 멈춤


async def test_cancel_propagates(caplog: pytest.LogCaptureFixture) -> None:
    async with _bench() as bench:
        seen: list[str] = []

        async def loop() -> None:
            try:
                await _forever()
            except asyncio.CancelledError:
                seen.append("cancelled")
                raise

        bench.supervisor.spawn("a.loop", loop)
        await _settle()
        assert await bench.supervisor.stop("a.loop", timeout_s=1) is True
        assert seen == ["cancelled"]
        assert bench.info("a.loop").state is STOPPED
        assert bench.states() == [("a.loop", RUNNING), ("a.loop", STOPPED)]
        await bench.clock.advance(1000)
        assert not bench.supervisor.is_alive("a.loop")
        assert caplog.records == []  # 보통의 종료가 ERROR를 남기면 진짜 오류가 묻힌다


@pytest.mark.parametrize("wait_first", [False, True], ids=["before_first_step", "in_backoff"])
async def test_stop_outside_the_body(wait_first: bool) -> None:
    async with _bench() as bench:
        runs: list[int] = []

        async def dies() -> None:
            runs.append(1)
            raise ValueError

        bench.supervisor.spawn("a.loop", dies)
        if wait_first:
            await _settle()
        assert await bench.supervisor.stop("a.loop", timeout_s=1) is True
        await bench.clock.advance(1000)
        assert len(runs) == int(wait_first)
        assert bench.info("a.loop").state is STOPPED


@pytest.mark.parametrize("cleanup_fails", [False, True])
async def test_stopped_loop_is_never_revived(
    cleanup_fails: bool, caplog: pytest.LogCaptureFixture
) -> None:
    """취소를 삼키고 돌아온 본체, 정리하다 죽은 본체를 "예기치 않은 종료"로 되살리면 안 된다."""
    async with _bench() as bench:
        runs: list[int] = []

        async def stubborn() -> None:
            runs.append(1)
            try:
                await _forever()
            except asyncio.CancelledError:
                if cleanup_fails:
                    raise OSError("정리 실패") from None

        bench.supervisor.spawn("a.loop", stubborn, essential=True)
        await _settle()
        assert await bench.supervisor.stop("a.loop", timeout_s=1) is True
        await bench.clock.advance(1000)
        assert (len(runs), bench.info("a.loop").state) == (1, STOPPED)
        assert _events(caplog) == ([("ERROR", "task_cleanup_failed")] if cleanup_fails else [])


async def test_cancellation_leaking_from_inside_is_a_death() -> None:
    """안에서 기다리던 다른 태스크가 취소됐을 뿐이다. 멈춘 것으로 보면 루프가 말없이 사라진다."""
    async with _bench() as bench:
        inner: list[asyncio.Task[None]] = []

        async def waits_for_another() -> None:
            inner.append(start_task(_forever(), name="a.inner"))
            await inner[-1]

        bench.supervisor.spawn("a.loop", waits_for_another)
        await _settle()
        inner[0].cancel()
        await _settle()
        assert (bench.info("a.loop").state, bench.info("a.loop").last_error) == (
            BACKOFF,
            "CancelledError",
        )
        await bench.clock.advance(1)
        assert (len(inner), bench.info("a.loop").state) == (2, RUNNING)


async def test_stop_reports_a_task_that_overruns() -> None:
    async with _bench() as bench:
        release = asyncio.Event()

        async def slow_cleanup() -> None:
            try:
                await _forever()
            finally:
                await release.wait()

        bench.supervisor.spawn("a.slow", slow_cleanup)
        await _settle()
        stopping = asyncio.ensure_future(bench.supervisor.stop("a.slow", timeout_s=5))
        await bench.clock.advance(100)  # 업무 시계는 아무리 흘러도 상관없다
        await bench.pacer.advance(4.9)
        assert not stopping.done()
        await bench.pacer.advance(0.1)
        assert await stopping is False
        assert bench.supervisor.is_alive("a.slow")

        release.set()
        await _settle()
        assert await bench.supervisor.stop("a.slow", timeout_s=5) is True  # 이미 끝났다
        assert await bench.supervisor.stop("a.unknown", timeout_s=5) is True


async def test_stop_all_order_and_stragglers() -> None:
    async with _bench() as bench:
        canceled: list[str] = []
        release = asyncio.Event()

        def body(name: str, *, slow: bool = False) -> Callable[[], Coroutine[Any, Any, None]]:
            async def loop() -> None:
                try:
                    await _forever()
                finally:
                    canceled.append(name)
                    if slow:
                        await release.wait()

            return loop

        for name in ("a", "b", "c", "d"):
            bench.supervisor.spawn(name, body(name, slow=name == "b"))
        launched = bench.supervisor.launch("e", body("e")())
        await _settle()

        stopping = asyncio.ensure_future(
            bench.supervisor.stop_all(timeout_s=2, first=("c", "unknown", "a", "c"))
        )
        await bench.pacer.advance(2)
        assert canceled == ["c", "a", "e", "d", "b"]
        assert await stopping == ("b",)
        assert launched.cancelled()
        release.set()
        await _settle()
        assert await bench.supervisor.stop_all(timeout_s=2) == ()


async def test_stop_all_also_stops_what_appears_meanwhile() -> None:
    """멈추면서 뒷일을 띄우는 태스크가 있다. 그것이 원장을 닫은 뒤에도 도는 일이 없어야 한다."""
    async with _bench() as bench:
        late: list[asyncio.Task[None]] = []
        release = asyncio.Event()

        async def leaves_work_behind() -> None:
            try:
                await _forever()
            finally:
                await bench.pacer.sleep(1)
                late.append(bench.supervisor.launch("a.late", _forever()))

        async def stuck() -> None:
            try:
                await _forever()
            finally:
                await release.wait()

        bench.supervisor.spawn("a.stuck", stuck)
        bench.supervisor.spawn("a.loop", leaves_work_behind)
        await _settle()
        stopping = asyncio.ensure_future(bench.supervisor.stop_all(timeout_s=3))
        await bench.pacer.advance(1)
        assert late[0].cancelled()  # 멈추지 않는 태스크를 기다리느라 미루지 않는다
        await bench.pacer.advance(2)
        assert await stopping == ("a.stuck",)
        release.set()


async def test_stop_all_cancels_even_with_no_time_left() -> None:
    async with _bench() as bench:
        bench.supervisor.spawn("a.loop", _forever)
        await _settle()
        assert await bench.supervisor.stop_all(timeout_s=0) == ("a.loop",)
        await _settle()
        assert bench.info("a.loop").state is STOPPED


async def test_stop_all_spares_the_caller() -> None:
    async with _bench() as bench:
        bench.supervisor.spawn("a.loop", _forever)

        async def shutdown() -> tuple[str, ...]:
            return await bench.supervisor.stop_all(timeout_s=1)

        assert await bench.supervisor.launch("lifecycle.T10", shutdown()) == ()
        assert not bench.supervisor.is_alive("a.loop")


# --------------------------------------------------------------------------- 일회성 태스크


async def test_launch_named_and_duplicate() -> None:
    async with _bench() as bench:
        release = asyncio.Event()

        async def post() -> int:
            await release.wait()
            return 7

        task = bench.supervisor.launch("orders.post:1", post())
        assert task.get_name() == "orders.post:1"
        assert bench.info("orders.post:1") == TaskInfo("orders.post:1", RUNNING, 0, False, None, 0)
        spare = post()
        with pytest.raises(ValueError, match=r"orders\.post:1"):
            bench.supervisor.launch("orders.post:1", spare)
        assert spare.cr_frame is None  # 닫혔다: "never awaited" 경고가 남지 않는다
        with pytest.raises(ValueError, match=r"orders\.post:1"):
            bench.supervisor.spawn("orders.post:1", _forever)

        release.set()
        assert await task == 7
        assert bench.supervisor.snapshot() == ()  # 끝난 일회성 태스크는 쌓이지 않는다
        assert bench.states() == []
        assert await bench.supervisor.launch("orders.post:1", post()) == 7


async def test_name_reused_the_moment_it_ended_keeps_its_owner() -> None:
    """앞선 태스크의 뒷정리보다 먼저 같은 이름을 띄웠다. 등록이 지워지면 종료 때 멈추지 못한다."""
    async with _bench() as bench:

        async def once() -> None: ...

        first = bench.supervisor.launch("a.once", once())
        second: list[asyncio.Task[None]] = []
        # 첫 태스크의 걸음 바로 뒤, 그 걸음이 예약할 done 콜백보다는 앞이다.
        asyncio.get_running_loop().call_soon(
            lambda: second.append(bench.supervisor.launch("a.once", _forever()))
        )
        await _settle()
        assert first.done()
        assert bench.supervisor.is_alive("a.once")
        assert await bench.supervisor.stop_all(timeout_s=1) == ()
        assert second[0].cancelled()


@pytest.mark.parametrize("on_error", ["log", "ignore"])
async def test_launch_failure_reaches_the_log_and_the_waiter(
    on_error: Any, caplog: pytest.LogCaptureFixture
) -> None:
    async with _bench() as bench:

        async def fails() -> None:
            raise ValueError("x")

        waited = bench.supervisor.launch("scheduler.job:1", fails(), on_error=on_error)
        with pytest.raises(ValueError, match="x"):
            await waited
        bench.supervisor.launch("scheduler.job:2", fails(), on_error=on_error)
        await _settle()
        expected = [("ERROR", "task_failed")] * 2 if on_error == "log" else []
        assert _events(caplog) == expected  # 한 번씩만. `task_exception_unretrieved`는 없다
        assert all(vars(record)["component"] == "scheduler" for record in caplog.records)


@pytest.mark.parametrize("how", ["launch", "spawn"])
async def test_task_outlives_its_creator(how: str) -> None:
    """주문 POST는 부른 쪽이 취소돼도 끝까지 간다(execution.md O-1)."""
    async with _bench() as bench:
        release = asyncio.Event()
        finished: list[int] = []

        async def post() -> None:
            await release.wait()
            finished.append(1)

        async def caller() -> None:
            if how == "launch":
                await asyncio.shield(bench.supervisor.launch("orders.post:1", post()))
            else:
                bench.supervisor.spawn("orders.post:1", post, restart=False)
                await _forever()

        creator = asyncio.ensure_future(caller())
        await _settle()
        creator.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await creator
        assert bench.supervisor.is_alive("orders.post:1")
        release.set()
        await _settle()
        assert finished == [1]


# --------------------------------------------------------------------------- 이름과 기록


async def test_spawn_duplicate_and_respawn() -> None:
    async with _bench() as bench:
        bench.supervisor.spawn("a.loop", _forever)
        bench.supervisor.spawn("b.loop", _forever)
        with pytest.raises(ValueError, match=r"a\.loop"):
            bench.supervisor.spawn("a.loop", _forever)
        await bench.supervisor.stop("a.loop", timeout_s=1)
        bench.supervisor.spawn("a.loop", _forever)
        await _settle()
        assert [info.name for info in bench.supervisor.snapshot()] == ["b.loop", "a.loop"]
        assert bench.info("a.loop").state is RUNNING


async def test_changes_are_bounded_and_keep_the_newest() -> None:
    async with _bench() as bench:

        async def once() -> None: ...

        for number in range(100):
            bench.supervisor.spawn(f"a.{number}", once, restart=False)
        await _settle()
        changes = bench.supervisor.drain_changes()
        assert len(changes) == 128
        assert changes[-1].name == "a.99"


# --------------------------------------------------------------------------- start_task


async def test_start_task_reports_only_abandoned_failures(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = _ManualClock()

    async def fails() -> None:
        raise ValueError("x")

    async def awaited(task: asyncio.Task[None]) -> None:
        await task

    async def deadline(task: asyncio.Task[None]) -> None:
        await clock.wait_for(task, 1)

    async def nested(task: asyncio.Task[None]) -> None:
        await clock.wait_for(asyncio.wait([task]), 1)
        task.result()

    for wait in (awaited, deadline, nested):
        with pytest.raises(ValueError, match="x"):
            await wait(start_task(fails(), name="bus.waited"))
        await _settle()
        assert caplog.records == []

    task = start_task(fails(), name="bus.feed")
    await _settle()
    assert task.get_name() == "bus.feed"
    assert _events(caplog) == [("WARNING", "task_exception_unretrieved")]
    assert vars(caplog.records[0])["component"] == "bus"


@pytest.mark.parametrize("how", ["start_task", "launch"])
async def test_failure_is_logged_in_the_context_of_the_task(
    how: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """태스크가 묶어 둔 로그 문맥(order_id 등)이 실려야 어느 주문의 실패인지 안다."""
    bound = contextvars.ContextVar("bound", default="밖")
    seen: list[str] = []

    class Listener(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            seen.append(bound.get())

    monkeypatch.setattr(logging.getLogger(start_task.__module__), "handlers", [Listener()])

    async def fails() -> None:
        bound.set("안")
        raise ValueError

    async with _bench() as bench:
        if how == "launch":
            bench.supervisor.launch("orders.post:1", fails())
        else:
            start_task(fails(), name="orders.post:1")
        await _settle()
    assert seen == ["안"]


@pytest.mark.parametrize("how", ["start_task", "launch"])
async def test_success_and_cancellation_are_silent(
    how: str, caplog: pytest.LogCaptureFixture
) -> None:
    async def works() -> int:
        return 3

    async with _bench() as bench:

        def start[T](name: str, coro: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
            if how == "launch":
                return bench.supervisor.launch(name, coro)
            return start_task(coro, name=name)

        assert await start("a.ok", works()) == 3
        canceled = start("a.canceled", _forever())
        await _settle()
        canceled.cancel()
        await _settle()
        assert canceled.cancelled()
        assert caplog.records == []  # done 콜백에서 난 예외는 asyncio가 로그로 남긴다


@pytest.mark.parametrize("raised_by", ["on_fatal", "body", "launched"])
def test_exit_requests_end_the_program(raised_by: str, caplog: pytest.LogCaptureFixture) -> None:
    """가상 시계의 `exit_now`는 `SystemExit`를 낸다. 감독 루프가 죽음으로 세면 끝나지 않는다."""
    supervisors: list[Supervisor] = []

    def exit_now(name: str) -> None:
        raise SystemExit(70)

    async def body() -> None:
        if raised_by == "on_fatal":
            raise ValueError
        raise SystemExit(70)

    async def main() -> None:
        supervisor = Supervisor(_ManualClock(), _Rng(), on_fatal=exit_now)
        supervisors.append(supervisor)
        if raised_by == "launched":
            supervisor.launch("sim.pump", body())
        else:
            supervisor.spawn("sim.pump", body, restart=raised_by == "body", essential=True)
        await _forever()

    with pytest.raises(SystemExit) as caught:
        asyncio.run(main())
    assert caught.value.code == 70
    states = [info.state for info in supervisors[0].snapshot()]
    assert states == ([] if raised_by == "launched" else [FAILED])
    died = [("ERROR", "task_died")] if raised_by == "on_fatal" else []
    assert _events(caplog) == died  # 끝내는 예외는 사고로 적지 않는다

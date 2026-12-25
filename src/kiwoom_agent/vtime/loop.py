"""가상 시간으로 도는 이벤트 루프와 `run_virtual`(testing.md 4.4절, 4.5절).

루프 자신의 시계(`loop.time()`, `call_later`)는 실제 시간 그대로다. selector가 "루프가 한가한
지점"마다 `VirtualClock`의 타이머를 한 묶음씩 터뜨릴 뿐이다. 한가한 지점은 `select`의 인자로 안다:
CPython의 `_run_once`는 준비된 콜백이 있거나 멈추는 중이면 0을, 아니면 가장 이른 실제 타이머까지의
시간이나 `None`을 넘긴다.
"""

import asyncio
import math
import selectors
import time
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import Executor
from contextvars import Context
from datetime import datetime
from functools import partial
from typing import Any, Final, Literal, cast, get_args

from kiwoom_agent.core.timeutil import to_kst
from kiwoom_agent.vtime.clock import Pace, VirtualClock
from kiwoom_agent.vtime.quiescence import TRACKED_TASK_NAME

# 실제 초. 테스트가 줄여 쓰므로 쓸 때마다 모듈에서 읽는다.
VTIME_STALL_REAL_S: Final = 5.0  # 타이머도 추적 작업도 없이 흐른 시간
VTIME_IDLE_POLL_S: Final = 0.05  # 시간을 보낼 수 없을 때 한 번에 기다리는 시간
VTIME_BUSY_REAL_S: Final = 10.0  # 한가한 지점 없이 돈 시간. 정리 단계 전체의 한도이기도 하다
VTIME_INFLIGHT_REAL_S: Final = 30.0  # 추적 작업 하나가 끝나지 않은 시간
VTIME_DRAIN_REAL_S: Final = 2.0  # 정리 단계의 정체 한도
VTIME_REAL_TIMER_SLACK_S: Final = 0.001  # 이보다 짧은 실제 타이머는 "곧"으로 본다
# 가상 초. 시작부터 갈 수 있는 거리다.
VTIME_MAX_SPAN_S: Final = 172_800.0

_SPINS_PER_CHECK: Final = 1024
_DUMP_FRAMES: Final = 3
_MAX_AWAIT_DEPTH: Final = 200

# 실제 소켓과 실제 타이머를 어디까지 허용하는가. "sockets"에서는 정체도 감지하지 않는다.
RealIo = Literal["none", "timers", "sockets"]

type _Events = list[tuple[selectors.SelectorKey, int]]


class VirtualTimeError(RuntimeError):
    """가상 실행이 성립하지 않는다. `dump`에 그때의 시계와 태스크 상태가 있다(없으면 빈 문자열)."""

    def __init__(self, message: str, *, dump: str = "") -> None:
        super().__init__(message)
        self.dump = dump
        if dump:
            self.add_note(dump)


class VirtualTimeStall(VirtualTimeError):
    """영영 오지 않을 것을 기다리거나, 돌기만 하거나, 실제 시간 예산을 넘겼다."""


class VirtualTimeRunaway(VirtualTimeError):
    """타이머가 끝없이 생겨 가상 시간이 한도를 넘었다."""


class VirtualTimeLeak(VirtualTimeError):
    """main이 끝났는데 태스크가 남았다. 남은 것을 취소하고 정리한 뒤에 올린다."""


class RealIoForbidden(VirtualTimeError):
    """가상 시간에서 실제 소켓이나 실제 타이머를 썼다. 쓴 자리에서 난다."""


def _real_now() -> float:
    return time.monotonic()


# --------------------------------------------------------------------------- 진행


class _Driver:
    """루프에 붙은 시계 하나를 앞으로 보내고, 나아가지 못하는 실행을 알아챈다."""

    def __init__(
        self,
        loop: "VirtualEventLoop",
        poll: Callable[[float | None], _Events],
        clock: VirtualClock,
        real_io: RealIo,
        pace: Pace | None,
        max_wall_s: float | None,
    ) -> None:
        now = _real_now()
        self.clock = clock
        self.real_io: RealIo = real_io
        self.main: asyncio.Task[Any] | None = None
        self.failure: VirtualTimeError | None = None
        self._loop = loop
        self._poll = poll
        self._pace = pace
        self._pace_origin = (now, clock.monotonic())
        self._draining = False
        self._deadline = math.inf if max_wall_s is None else now + max_wall_s
        self._deadline_text = f"wall budget: 실제 {max_wall_s}초 안에 끝나지 않았다"
        self._span_limit_us = round(VTIME_MAX_SPAN_S * 1e6)
        self._idle_at = now
        self._spins = 0
        self._stalled_at: float | None = None
        self._moved_at = now
        self._seen_changes = -1

    @property
    def forbids_sockets(self) -> bool:
        return self.real_io != "sockets" and not self.clock._holders

    @property
    def forbids_timers(self) -> bool:
        return self.real_io == "none" and not self.clock._holders

    def select(self, timeout: float | None) -> _Events:
        if timeout is not None and (timeout <= 0 or self._is_soon(timeout)):
            self._count_spin()
            return self._poll(timeout)

        # 여기부터 한가한 지점이다: 지금 순간에 할 일이 없다.
        now = _real_now()
        self._idle_at, self._spins = now, 0
        if now > self._deadline:
            return self.fail(VirtualTimeStall, self._deadline_text)
        clock, quiescence = self.clock, self.clock.quiescence
        if quiescence._step():
            # SQLite 작업 하나를 시작했거나 넘겼다. 그 뒤처리가 끝나야 다음 걸음이다.
            self._stalled_at = None
            return []
        if clock._holders or quiescence.inflight > 0:
            self._stalled_at = None
            if self._is_stuck(now):
                text = f"스레드 작업이 실제 {VTIME_INFLIGHT_REAL_S}초 동안 끝나지 않았다"
                return self.fail(VirtualTimeStall, f"tracked operation stuck: {text}")
            return self._wait(VTIME_IDLE_POLL_S, timeout)
        # 이미 와 있는 실제 I/O와 스레드 깨움이 가상 시간보다 먼저다.
        return self._poll(0) or self._advance(now, timeout)

    def _advance(self, now: float, timeout: float | None) -> _Events:
        clock = self.clock
        due_us, target_us = clock._next_due_us(), clock._manual_target()
        if target_us is not None:
            self._stalled_at = None
            if due_us is not None and due_us <= target_us:
                clock._fire(due_us)
            else:
                clock._finish_manual()
            return []
        if due_us is None or not (clock.auto or self._draining):
            if self._is_stalled(now):
                return self.fail(VirtualTimeStall, self._stall_text())
            return self._wait(VTIME_IDLE_POLL_S, timeout)
        self._stalled_at = None
        if due_us > self._span_limit_us:
            text = f"시작에서 {VTIME_MAX_SPAN_S:g}초를 넘어가려 한다"
            return self.fail(VirtualTimeRunaway, f"virtual time runaway: {text}")
        early_s = self._early_s(due_us, now)
        if early_s > 0:
            return self._wait(min(early_s, VTIME_IDLE_POLL_S), timeout)
        clock._fire(due_us)
        return []

    def _is_soon(self, timeout: float) -> bool:
        """실제 타이머를 막는 모드에서 남은 것은 `call_at`이 "곧"이라고 받아 준 것뿐이다.

        준비된 콜백처럼 먼저 끝낸다. 그사이 시간을 보내면 몇 묶음이 갈지가 실행마다 다르다.
        """
        return timeout <= VTIME_REAL_TIMER_SLACK_S and self.forbids_timers

    def _wait(self, seconds: float, timeout: float | None) -> _Events:
        return self._poll(seconds if timeout is None else min(seconds, timeout))

    def _early_s(self, due_us: int, now: float) -> float:
        """맞춘 빠르기로 `due_us`까지 남은 실제 초. 뒤처졌으면 0 이하라서 곧바로 따라잡는다."""
        if self._pace is None:
            return 0.0
        real_origin, virtual_origin = self._pace_origin
        return real_origin + (due_us / 1e6 - virtual_origin) / self._pace.speed - now

    # ------------------------------------------------------------- 감지

    def _count_spin(self) -> None:
        self._spins += 1
        if self._spins % _SPINS_PER_CHECK == 0 and _real_now() - self._idle_at > VTIME_BUSY_REAL_S:
            text = f"실제 {VTIME_BUSY_REAL_S}초 동안 준비된 콜백이 끊이지 않았다"
            self.fail(VirtualTimeStall, f"no idle point: {text}(sleep(0)으로 기다리는 반복?)")

    def _is_stuck(self, now: float) -> bool:
        """추적 작업이 하나도 움직이지 않은 채 한도를 넘었는가. `hold` 동안은 세지 않는다."""
        changes = self.clock.quiescence._changes
        if self.clock._holders or changes != self._seen_changes:
            self._moved_at, self._seen_changes = now, changes
        return now - self._moved_at > VTIME_INFLIGHT_REAL_S

    def _is_stalled(self, now: float) -> bool:
        if self.real_io == "sockets":
            return False
        if self._stalled_at is None:
            self._stalled_at = now
        return now - self._stalled_at > self._stall_limit_s()

    def _stall_limit_s(self) -> float:
        return VTIME_DRAIN_REAL_S if self._draining else VTIME_STALL_REAL_S

    def _stall_text(self) -> str:
        why = (
            "수동 시계의 타이머가 남아 있는데 advance를 부르는 쪽이 없다"
            if self.clock.pending_timers()
            else "타이머도 진행 중인 작업도 없다. 오지 않을 것을 기다린다"
        )
        return f"virtual time stalled: 실제 {self._stall_limit_s()}초 동안 {why}"

    # ------------------------------------------------------------- 실패와 정리

    def fail(self, kind: type[VirtualTimeError], message: str) -> _Events:
        """main을 취소해 스스로 정리하게 한다. 취소할 main이 없거나 이미 정리 중이면 던진다."""
        error = kind(message, dump=self.describe())
        main = self.main
        if self._draining or main is None or main.done():
            raise error
        self.failure = error
        self.start_drain()
        main.cancel(message)
        return []

    def start_drain(self) -> None:
        """정리 단계로 바꾼다. 수동 시계도 스스로 가고, 빠르기를 맞추지 않고, 전체 시간을 묶는다."""
        now = _real_now()
        self._draining = True
        self._pace = None
        self._deadline = now + VTIME_BUSY_REAL_S
        self._deadline_text = f"정리가 실제 {VTIME_BUSY_REAL_S}초 안에 끝나지 않았다"
        # 폭주로 끝난 실행의 정리 코드도 가상 시계에서 잘 수 있어야 한다.
        self._span_limit_us = round((self.clock.monotonic() + VTIME_MAX_SPAN_S) * 1e6)
        self._idle_at, self._spins, self._stalled_at = now, 0, None

    def describe(self) -> str:
        """시계와 남은 태스크의 상태. 비밀이 섞일 수 있는 값(지역 변수, 인자)은 적지 않는다."""
        clock = self.clock
        lines = [
            f"가상 시각 {to_kst(clock.now()).isoformat(timespec='microseconds')}"
            f"(시작부터 {clock.monotonic():.6f}초, {'자동' if clock.auto else '수동'})",
            f"타이머 {clock.pending_timers()}, inflight {clock.quiescence.inflight}, "
            f"holds {len(clock._holders)}, real_io {self.real_io}",
        ]
        named = [
            ("main" if task is self.main else task.get_name(), task)
            for task in asyncio.all_tasks(self._loop)
        ]
        for name, task in sorted(named, key=lambda item: (item[0] != "main", item[0])):
            coro = task.get_coro()
            lines.append(f"태스크 {name} ({getattr(coro, '__qualname__', type(coro).__name__)})")
            lines += [f"    {frame}" for frame in _await_frames(coro)]
        return "\n".join(lines)


def _await_frames(coro: object) -> list[str]:
    """기다리는 사슬의 안쪽 몇 프레임. `Task.get_stack`은 가장 바깥 하나만 준다."""
    frames: list[str] = []
    for _ in range(_MAX_AWAIT_DEPTH):
        frame = _first_attribute(coro, "cr_frame", "gi_frame", "ag_frame")
        if frame is None:
            break
        code = frame.f_code
        frames.append(f"{code.co_filename}:{frame.f_lineno} {code.co_qualname}")
        coro = _first_attribute(coro, "cr_await", "gi_yieldfrom", "ag_await")
    return frames[-_DUMP_FRAMES:]


def _first_attribute(target: object, *names: str) -> Any:
    found = (getattr(target, name, None) for name in names)
    return next((value for value in found if value is not None), None)


# --------------------------------------------------------------------------- 루프


class VirtualTimeSelector(selectors.DefaultSelector):
    """한가한 지점마다 가상 시간을 한 묶음 보내는 selector. 시계가 없으면 부모와 똑같다."""

    def __init__(self) -> None:
        super().__init__()
        self._driver: _Driver | None = None

    def register(self, fileobj: Any, events: int, data: Any = None) -> selectors.SelectorKey:
        # 루프의 self-pipe는 시계가 붙기 전에 등록되므로 걸리지 않는다.
        if self._driver is not None and self._driver.forbids_sockets:
            raise RealIoForbidden(
                f"가상 시간에서는 실제 소켓을 쓸 수 없다(real_io={self._driver.real_io}). "
                "프로세스 안의 전송으로 바꾸거나 clock.hold() 안에서 한다"
            )
        return super().register(fileobj, events, data)

    def select(self, timeout: float | None = None) -> _Events:
        if self._driver is None:
            return super().select(timeout)
        return self._driver.select(timeout)


class _OrderedTask[T](asyncio.Task[T]):
    """만든 순서를 해시로 쓰는 태스크. 집합에 담아도 훑는 순서가 실행마다 같다.

    보통의 해시는 객체의 주소다. 그래서 `asyncio.wait`의 `done`을 훑는 순서와 실패한 `TaskGroup`이
    형제를 취소하는 순서가, `PYTHONHASHSEED`를 고정해도 프로세스마다 다르다. 가상 시간에서는 여럿이
    정확히 같은 순간에 끝나므로 그 순서가 그대로 원장에 남는다.
    """

    def __init__(self, order: int, coro: Coroutine[Any, Any, T], **options: Any) -> None:
        self._order = order  # 부모의 생성자가 이미 이 태스크를 집합에 넣는다
        super().__init__(coro, **options)

    def __hash__(self) -> int:
        return self._order


class VirtualEventLoop(asyncio.SelectorEventLoop):
    """시계를 붙이면 가상 시간으로 도는 루프. 붙이기 전과 뗀 뒤에는 보통 루프와 같다."""

    def __init__(self) -> None:
        self._virtual = VirtualTimeSelector()
        # 원장 파일 → 쓰기 차례. tracked_sqlite만 쓴다. asyncio.Lock은 처음 기다린 루프에 묶이므로
        # 시계가 아니라 루프가 갖는다.
        self._write_turns: dict[str, asyncio.Lock] = {}
        self._tasks_made = 0
        super().__init__(self._virtual)

    @property
    def clock(self) -> VirtualClock | None:
        """붙어 있는 시계."""
        driver = self._virtual._driver
        return None if driver is None else driver.clock

    @property
    def real_io(self) -> RealIo | None:
        """시계를 붙일 때 정한 모드."""
        driver = self._virtual._driver
        return None if driver is None else driver.real_io

    def attach(
        self,
        clock: VirtualClock,
        *,
        real_io: RealIo = "none",
        pace: Pace | None = None,
        max_wall_s: float | None = None,
    ) -> None:
        """이제부터 `clock`을 몬다.

        Raises:
            ValueError: 모르는 `real_io`, 또는 `pace`와 `max_wall_s`를 함께 줬다(빠르기를 맞추면
                걸릴 실제 시간은 이미 정해져 있다).
            RuntimeError: 이 루프에 이미 시계가 있거나, 다른 루프가 그 시계를 몰고 있다.
        """
        if real_io not in get_args(RealIo):
            raise ValueError(f"모르는 real_io: {real_io!r}")
        if pace is not None and max_wall_s is not None:
            raise ValueError("pace와 max_wall_s는 함께 쓰지 않는다")
        if self._virtual._driver is not None or clock._driven:
            raise RuntimeError("시계가 이미 붙어 있다")
        poll = partial(selectors.DefaultSelector.select, self._virtual)
        self._virtual._driver = _Driver(self, poll, clock, real_io, pace, max_wall_s)
        clock._drive(True)

    def detach(self) -> None:
        """시계를 뗀다. 붙어 있지 않으면 아무 일도 하지 않는다."""
        driver, self._virtual._driver = self._virtual._driver, None
        if driver is not None:
            driver.clock._drive(False)

    def create_task[T](
        self,
        coro: Coroutine[Any, Any, T],
        *,
        name: object = None,
        context: Context | None = None,
        **options: Any,
    ) -> asyncio.Task[T]:
        # asyncio.create_task, TaskGroup, gather, wait_for가 전부 이 길이다.
        if self.get_task_factory() is not None:
            return super().create_task(coro, name=name, context=context, **options)
        if self.is_closed():
            raise RuntimeError("Event loop is closed")
        self._tasks_made += 1
        task = _OrderedTask(
            self._tasks_made, coro, loop=self, name=name, context=context, **options
        )
        if task._source_traceback:  # type: ignore[attr-defined]
            # 디버그 모드의 repr이 여기가 아니라 태스크를 만든 줄을 가리키게 한다.
            del task._source_traceback[-2:]  # type: ignore[attr-defined]
        return task

    def call_at[*Ts](
        self,
        when: float,
        callback: Callable[[*Ts], object],
        *args: *Ts,
        context: Context | None = None,
    ) -> asyncio.TimerHandle:
        # call_later도 여기를 지난다. asyncio.sleep, timeout, wait_for가 전부 이 길이다.
        driver = self._virtual._driver
        if driver is not None and driver.forbids_timers:
            delay_s = when - self.time()
            if delay_s > VTIME_REAL_TIMER_SLACK_S:
                # 묶인 객체의 repr에는 비밀이 있을 수 있어 이름만 적는다.
                name = getattr(callback, "__qualname__", type(callback).__name__)
                raise RealIoForbidden(
                    f"가상 시간에서는 실제 타이머를 쓸 수 없다({delay_s:.3f}초 뒤 {name}). "
                    "주입된 Clock으로 기다린다"
                )
        return super().call_at(when, callback, *args, context=context)

    def run_in_executor[*Ts, T](
        self, executor: Executor | None, func: Callable[[*Ts], T], *args: *Ts
    ) -> asyncio.Future[T]:
        """막지 않고 추적한다. 결과를 기다리는 동안 가상 시간은 가지 않는다.

        기다리던 쪽이 취소되면 추적도 끝난다. 스레드가 아직 일하고 있어도 시간은 다시 간다.
        """
        clock = self.clock
        if clock is None:
            return super().run_in_executor(executor, func, *args)
        quiescence = clock.quiescence
        quiescence.enter()
        try:
            future = super().run_in_executor(executor, func, *args)
        except BaseException:
            quiescence.leave()
            raise
        future.add_done_callback(lambda _: quiescence.leave())
        return future


# --------------------------------------------------------------------------- 실행


def run_virtual[T](
    main: Callable[[VirtualClock], Awaitable[T]],
    *,
    start: datetime,
    auto: bool = True,
    real_io: RealIo = "none",
    pace: Pace | None = None,
    max_wall_s: float | None = None,
    leak_check: bool = True,
    debug: bool = False,
) -> T:
    """새 가상 루프에서 `main(clock)`을 끝까지 돌리고 결과를 돌려준다.

    `main`이 끝나면 남은 태스크를 취소하고 정리될 때까지 돌린다(정리 코드도 가상 시계로 잔다).

    Raises:
        VirtualTimeStall, VirtualTimeRunaway: 실행이 나아가지 못했다. `main`의 예외보다 우선한다.
        VirtualTimeLeak: `main`이 끝났을 때 태스크가 남아 있었다(`leak_check=True`). 취소만 하고
            기다리지 않은 태스크도 남은 것이다.
        ValueError: `attach`와 같다.
        RuntimeError: 이미 도는 루프 안에서 불렀다.
    """
    if asyncio._get_running_loop() is not None:
        raise RuntimeError("run_virtual은 도는 루프 안에서 부를 수 없다")
    clock = VirtualClock(start, auto=auto)
    results: list[T] = []
    error: BaseException | None = None
    with asyncio.Runner(loop_factory=VirtualEventLoop, debug=debug) as runner:
        loop = cast(VirtualEventLoop, runner.get_loop())
        loop.attach(clock, real_io=real_io, pace=pace, max_wall_s=max_wall_s)
        driver = cast(_Driver, loop._virtual._driver)

        async def entry() -> None:
            driver.main = asyncio.current_task()
            results.append(await main(clock))

        try:
            runner.run(entry())
        except BaseException as exc:
            error = exc
        try:
            leak, cleanup_error = _clean_up(loop, driver)
        except BaseException as exc:
            # 정리하는 중의 Ctrl-C나 테스트의 시간 제한이다. 곧장 나가되 앞의 실패를 원인에 남긴다.
            earlier = driver.failure or error
            if earlier is None:
                raise
            raise exc from earlier
        finally:
            # 어떻게 나가든 뗀다. 붙어 있으면 Runner.close()가 executor를 닫으며 거는 실제 타이머가
            # 막혀, 나가던 예외가 RealIoForbidden으로 바뀐다.
            loop.detach()
        if driver.failure is not None and not isinstance(error, KeyboardInterrupt):
            raise driver.failure from error
        if error is not None:
            raise error
        if cleanup_error is not None:
            raise cleanup_error from leak
        if leak is not None and leak_check:
            raise leak
    return results[0]


def _clean_up(
    loop: VirtualEventLoop, driver: _Driver
) -> tuple[VirtualTimeLeak | None, Exception | None]:
    """시계가 붙어 있는 동안 남은 태스크와 비동기 제너레이터를 끝낸다.

    남아 있던 것과, 정리 자체가 실패했으면 그 이유를 돌려준다.
    """
    leak: VirtualTimeLeak | None = None
    driver.start_drain()
    try:
        # 정리하던 태스크가 새 태스크를 남길 수 있어 없어질 때까지 되풀이한다.
        while left := _unfinished(loop):
            if leak is None:
                names = ", ".join(sorted(task.get_name() for task in left))
                text = f"main이 끝났는데 태스크가 남았다: {names}"
                leak = VirtualTimeLeak(text, dump=driver.describe())
            for task in left:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*left, return_exceptions=True))
            for task in left:
                if not task.cancelled() and (exc := task.exception()) is not None:
                    # 올릴 곳이 없다. asyncio.run()처럼 루프의 예외 처리기로 보낸다.
                    text = "가상 실행을 정리하는 중에 난 예외"
                    loop.call_exception_handler({"message": text, "exception": exc, "task": task})
        loop.run_until_complete(loop.shutdown_asyncgens())
    except BaseException as exc:
        # 취소를 거부하는 태스크다. 등록을 지우지 않으면 Runner.close()가 그것을 영영 기다린다.
        for task in asyncio.all_tasks(loop):
            asyncio._unregister_task(task)
            task._log_destroy_pending = False  # type: ignore[attr-defined]
        if not isinstance(exc, Exception):
            raise
        return leak, exc
    return leak, None


def _unfinished(loop: VirtualEventLoop) -> list[asyncio.Task[Any]]:
    # 추적 작업의 내부 태스크는 뺀다. 취소하면 스레드가 아직 만드는 결과를 버리게 되고, 그것을
    # 기다리는 주인 태스크가 어차피 이 목록에 있다.
    return [task for task in asyncio.all_tasks(loop) if task.get_name() != TRACKED_TASK_NAME]

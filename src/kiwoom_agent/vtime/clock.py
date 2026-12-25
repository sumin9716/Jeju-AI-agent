"""가상 시계 `VirtualClock`과 배속 시계 `ScaledClock`(testing.md 4.3절, 4.6절).

`VirtualClock`은 스스로 흐르지 않는다. 잠든 태스크를 타이머 힙에 모아 두고, 루프가 한가해질 때마다
`vtime/loop.py`의 selector가 가장 이른 묶음을 터뜨린다. 그래서 계산이 아무리 느려도 가상 시각은
같다. 시각은 정수 마이크로초로만 다룬다(부동소수 누적이 없다).
"""

import asyncio
import heapq
import math
from collections.abc import Awaitable
from contextlib import AbstractAsyncContextManager, nullcontext
from datetime import datetime, timedelta
from types import TracebackType
from typing import Any, Final

from kiwoom_agent.core.clock import Clock, SystemClock, WallClock
from kiwoom_agent.core.timeutil import to_utc
from kiwoom_agent.vtime.quiescence import Quiescence

_US: Final = timedelta(microseconds=1)

# 같은 순간의 타이머는 종류 순으로 터진다. 기한이 뒤라서, 기한과 같은 순간에 끝나는 작업은 루프를
# 몇 바퀴 더 돌아야 끝나더라도 결과가 이긴다.
_SLEEP: Final = 0
_DEADLINE: Final = 1

# 이보다 긴 대기는 이만큼으로 본다(약 31년). `math.inf`도 SystemClock에서처럼 "끝없이"로 받는다.
_FOREVER_S: Final = 1e9


def _ceil_us(seconds: float) -> int:
    """양수 초 → 마이크로초. 올림이고 최소 1이다.

    곱셈의 부동소수 오차(`2.007 * 1e6 == 2007000.0000000002`)까지 올리면 1 µs 늦은 시각이 된다.
    """
    return max(1, math.ceil(round(seconds * 1e6, 3)))


class VirtualClock:
    """한가할 때만 가는 시계. `Clock`이자 `WallClock`이다.

    `auto=True`면 다음 타이머까지 스스로 간다. `auto=False`면 `advance`·`advance_to`로만 간다.
    시계가 붙은 루프(`run_virtual`, `@virtual`) 안에서만 잘 수 있다.
    """

    def __init__(self, start: datetime, *, auto: bool = True) -> None:
        self._epoch = to_utc(start)
        self._auto = auto
        self._quiescence = Quiescence()
        self._now_us = 0
        self._heap: list[tuple[int, int, int, asyncio.Future[None]]] = []
        self._seq = 0
        self._holders: list[asyncio.Task[Any] | None] = []  # hold 안에 있는 태스크. 겹치면 여러 번
        self._manual: tuple[int, asyncio.Future[None]] | None = None
        self._driven = False

    @property
    def auto(self) -> bool:
        return self._auto

    @property
    def quiescence(self) -> Quiescence:
        return self._quiescence

    # ------------------------------------------------------------- Clock, WallClock

    def now(self) -> datetime:
        return self._epoch + timedelta(microseconds=self._now_us)

    def monotonic(self) -> float:
        """시작부터 흐른 가상 초."""
        return self._now_us / 1e6

    def wall_now(self) -> datetime:
        """`now()`와 같다. 순수 가상 실행에서는 벽시계 값까지 실행마다 같아야 한다."""
        return self.now()

    def wall_monotonic(self) -> float:
        return self.monotonic()

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
            return
        self._check_not_holding()
        await self._timer(self._now_us + _ceil_us(min(seconds, _FOREVER_S)), _SLEEP)

    async def sleep_until(self, instant: datetime) -> None:
        due_us = self._offset_us(instant)
        if due_us <= self._now_us:
            await asyncio.sleep(0)
            return
        self._check_not_holding()
        await self._timer(due_us, _SLEEP)

    async def wait_for[T](self, awaitable: Awaitable[T], timeout_s: float) -> T:
        """`SystemClock.wait_for`와 같은 동작을 가상 시간으로 한다."""
        # 실패할 것은 태스크를 만들기 전에 실패한다. 만든 뒤에 실패하면 떠도는 태스크가 된다.
        self._check_driven()
        timeout_us = _ceil_us(min(timeout_s, _FOREVER_S)) if timeout_s > 0 else 0
        task = asyncio.ensure_future(awaitable)
        deadline = self._timer(self._now_us + timeout_us, _DEADLINE)
        try:
            await asyncio.wait((task, deadline), return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            deadline.cancel()
            await _cancel_and_wait(task)
            raise
        deadline.cancel()
        if not task.done():
            await _cancel_and_wait(task)
            if task.cancelled() or task.exception() is not None:
                raise TimeoutError
        return task.result()

    # ------------------------------------------------------------- 수동 진행

    async def advance(self, seconds: float) -> None:
        """`seconds`초를 보낸다. 사이의 타이머를 순간마다 하나씩, 다 처리된 뒤 다음으로 간다.

        `advance(0)`은 시간을 보내지 않고 지금 순간에 할 일이 없어질 때까지 돌린다.
        """
        self._check_manual()
        if seconds < 0:
            raise ValueError("시간은 뒤로 갈 수 없다")
        await self._run_to(self._now_us + (_ceil_us(seconds) if seconds > 0 else 0))

    async def advance_to(self, instant: datetime) -> None:
        self._check_manual()
        target_us = self._offset_us(instant)
        if target_us < self._now_us:
            raise ValueError("시간은 뒤로 갈 수 없다")
        await self._run_to(target_us)

    def _check_manual(self) -> None:
        if self._auto:
            raise RuntimeError("자동 시계는 스스로 간다. advance는 auto=False에서만 쓴다")
        if self._manual is not None:
            raise RuntimeError("다른 advance가 아직 끝나지 않았다")

    async def _run_to(self, target_us: int) -> None:
        self._check_not_holding()
        done = self._future()
        self._manual = (target_us, done)
        try:
            await done
        finally:
            # 끝난 뒤에 다른 태스크가 새로 시작한 진행까지 지우지 않는다.
            if self._manual is not None and self._manual[1] is done:
                self._manual = None

    # ------------------------------------------------------------- 멈춤과 조회

    def hold(self, charge_s: float = 0.0) -> AbstractAsyncContextManager[None]:
        """실제 시간이 걸리는 일(실제 LLM 호출, 소켓) 동안 가상 시간을 **모두에게** 멈춘다.

        안에서는 실제 소켓과 실제 타이머를 써도 된다. 나갈 때 `charge_s`만큼 가상 시간을 쓴다.
        취소로 나가면 쓰지 않는다(정리를 늦추지 않는다).

        안에서 건 `wait_for`의 기한은 나올 때까지 오지 않는다. 안에서 자거나 `advance`하면, 그리고
        겹친 안쪽 `hold`가 시간을 쓰려 하면 `RuntimeError`다. 자기가 멈춘 시간은 오지 않는다.
        """
        return _Hold(self, charge_s)

    def pending_timers(self) -> int:
        """아직 터지지 않은 타이머 수(자는 태스크와 기한)."""
        return sum(not future.done() for *_, future in self._heap)

    def next_due(self) -> datetime | None:
        due_us = self._next_due_us()
        return None if due_us is None else self._epoch + timedelta(microseconds=due_us)

    # ------------------------------------------------------------- 내부

    def _offset_us(self, instant: datetime) -> int:
        # 초로 바꿨다가 되돌리지 않는다. 그 왕복에서 1 µs가 어긋난다.
        return (to_utc(instant) - self._epoch) // _US

    def _check_driven(self) -> None:
        # 모는 루프가 없으면 아무도 깨우지 않아 영영 잔다.
        if not self._driven:
            raise RuntimeError("이 시계를 모는 루프가 없다. run_virtual이나 @virtual 안에서 쓴다")

    def _check_not_holding(self) -> None:
        # hold 동안은 정체도 세지 않으므로, 여기서 막지 않으면 아무 말 없이 영영 멈춘다.
        if self._holders and asyncio.current_task() in self._holders:
            raise RuntimeError("자기 hold 안에서는 가상 시간이 가지 않는다. 나온 뒤에 기다린다")

    def _future(self) -> asyncio.Future[None]:
        self._check_driven()
        return asyncio.get_running_loop().create_future()

    def _timer(self, due_us: int, kind: int) -> asyncio.Future[None]:
        future = self._future()
        heapq.heappush(self._heap, (due_us, kind, self._seq, future))
        self._seq += 1
        return future

    # ------------------------------------------------------------- vtime/loop.py만 부른다

    def _drive(self, driven: bool) -> None:
        self._driven = driven
        self._quiescence._drive(driven)

    def _next_due_us(self) -> int | None:
        heap = self._heap
        while heap and heap[0][3].done():
            heapq.heappop(heap)  # 자던 쪽이 취소됐다
        return heap[0][0] if heap else None

    def _fire(self, due_us: int) -> None:
        """`due_us`로 가서 맨 위와 같은 순간·같은 종류의 타이머만 터뜨린다."""
        self._now_us = max(self._now_us, due_us)
        heap = self._heap
        group = heap[0][:2]
        while heap and heap[0][:2] == group:
            future = heapq.heappop(heap)[3]
            if not future.done():
                future.set_result(None)

    def _manual_target(self) -> int | None:
        return None if self._manual is None else self._manual[0]

    def _finish_manual(self) -> None:
        if self._manual is None:
            return
        target_us, done = self._manual
        self._manual = None
        self._now_us = max(self._now_us, target_us)
        if not done.done():
            done.set_result(None)


class _Hold:
    def __init__(self, clock: VirtualClock, charge_s: float) -> None:
        self._clock = clock
        self._charge_s = charge_s
        self._task: asyncio.Task[Any] | None = None

    async def __aenter__(self) -> None:
        self._task = asyncio.current_task()
        self._clock._holders.append(self._task)

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._clock._holders.remove(self._task)
        cancelled = exc_type is not None and not issubclass(exc_type, Exception)
        if self._charge_s > 0 and not cancelled:
            await self._clock.sleep(self._charge_s)


async def _cancel_and_wait[T](task: asyncio.Future[T]) -> None:
    """대상을 취소하고 끝날 때까지 기다린다. 대상이 낸 예외는 회수해 버린다(기한 초과가 우선)."""
    task.cancel()
    await asyncio.wait((task,))
    if not task.cancelled():
        task.exception()


def hold_if_virtual(clock: Clock, charge_s: float = 0.0) -> AbstractAsyncContextManager[None]:
    """가상 시계면 `clock.hold(charge_s)`, 아니면 아무 일도 하지 않는 컨텍스트."""
    return clock.hold(charge_s) if isinstance(clock, VirtualClock) else nullcontext()


# --------------------------------------------------------------------------- 실제 시간에 묶인 것


class Pace:
    """가상 시간을 실제 시간에 맞춰 보내는 빠르기(가상 초 / 실제 초)."""

    def __init__(self, speed: float) -> None:
        if not speed > 0:
            raise ValueError("speed는 0보다 커야 한다")
        self.speed = speed

    @classmethod
    def for_span(cls, virtual_s: float, wall_s: float) -> "Pace":
        """가상 `virtual_s`초를 실제 `wall_s`초에 보낸다."""
        if not wall_s > 0:
            raise ValueError("wall_s는 0보다 커야 한다")
        return cls(virtual_s / wall_s)


class ScaledClock:
    """실제 타이머로 자는 배속 시계(`SIM_CLOCK=scaled`). 어떤 루프에서도 돈다."""

    def __init__(self, start: datetime, speed: float, *, wall: WallClock | None = None) -> None:
        if not speed > 0:
            raise ValueError("speed는 0보다 커야 한다")
        self._start = to_utc(start)
        self._speed = speed
        self._system = SystemClock()
        self._wall = wall if wall is not None else self._system
        self._base = self._wall.wall_monotonic()

    def now(self) -> datetime:
        return self._start + timedelta(seconds=self.monotonic())

    def monotonic(self) -> float:
        return (self._wall.wall_monotonic() - self._base) * self._speed

    async def sleep(self, seconds: float) -> None:
        await self._system.sleep(seconds / self._speed)

    async def sleep_until(self, instant: datetime) -> None:
        # 실제 타이머는 조금 일찍 깰 수 있어, 남은 시간을 다시 계산하며 잔다.
        target = to_utc(instant)
        remaining = (target - self.now()).total_seconds()
        if remaining <= 0:
            await asyncio.sleep(0)
            return
        while remaining > 0:
            await self.sleep(remaining)
            remaining = (target - self.now()).total_seconds()

    async def wait_for[T](self, awaitable: Awaitable[T], timeout_s: float) -> T:
        return await self._system.wait_for(awaitable, timeout_s / self._speed)

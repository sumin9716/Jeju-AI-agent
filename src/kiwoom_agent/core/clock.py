"""시간의 유일한 출처(5.5절 시간 규칙).

서비스 코드는 `datetime.now`·`time.monotonic`·`asyncio.sleep(x > 0)`·`asyncio.wait_for`를 직접
부르지 않고 주입된 `Clock`만 쓴다. 그래야 가상 시계로 하루를 몇 초에 돌리고, 같은 seed로 같은
원장을 다시 만들 수 있다. 가상·배속 시계는 `vtime/clock.py`에 있고 `KIWOOM_ENV=sim`에서만 쓴다.

`WallClock`은 "진짜 시간"이 필요한 좁은 용도(명령 TTL, heartbeat, 세션 만료, 시계 오차 감시)에만
쓴다. 가상 시계에서도 이 값은 실제 벽시계다.
"""

import asyncio
import time
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Protocol

from kiwoom_agent.core.timeutil import to_utc


class Clock(Protocol):
    """업무 시간. 거래 판단·기한·주기는 전부 이 시계 기준이다."""

    def now(self) -> datetime:
        """현재 순간(tz-aware UTC)."""
        ...

    def monotonic(self) -> float:
        """경과 시간 측정용 단조 초. 가상 시계에서는 가상 시간과 함께 흐른다."""
        ...

    async def sleep(self, seconds: float) -> None:
        """`seconds`초(이 시계 기준) 쉰다. 0 이하는 한 번 양보하고 돌아온다. 취소 가능."""
        ...

    async def sleep_until(self, instant: datetime) -> None:
        """그 순간까지 쉰다. 이미 지났으면 한 번 양보하고 돌아온다."""
        ...

    async def wait_for[T](self, awaitable: Awaitable[T], timeout_s: float) -> T:
        """기한 안에 끝나면 결과를, 아니면 내장 `TimeoutError`를 낸다.

        기한이 지나면 대상을 취소하고 **취소가 끝날 때까지 기다린 뒤** TimeoutError를 올린다
        (떠도는 태스크를 남기지 않는다). 완료와 기한이 겹치면 결과가 이긴다. 호출자가 취소되면
        대상도 취소한다.
        """
        ...


class WallClock(Protocol):
    """실제 벽시계. 가상 시간과 무관해야 하는 곳에서만 쓴다."""

    def wall_now(self) -> datetime:
        """실제 현재 순간(tz-aware UTC)."""
        ...

    def wall_monotonic(self) -> float:
        """실제 단조 초."""
        ...


class SystemClock:
    """프로덕션 시계. `Clock`과 `WallClock`을 함께 구현한다."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def monotonic(self) -> float:
        return time.monotonic()

    def wall_now(self) -> datetime:
        return datetime.now(UTC)

    def wall_monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(0.0, seconds))

    async def sleep_until(self, instant: datetime) -> None:
        # 벽시계가 뒤로 조정되면 한 번에 다 못 잘 수 있어, 남은 시간을 다시 계산하며 잔다.
        target = to_utc(instant)
        remaining = (target - self.now()).total_seconds()
        if remaining <= 0:
            await asyncio.sleep(0)
            return
        while remaining > 0:
            await asyncio.sleep(remaining)
            remaining = (target - self.now()).total_seconds()

    async def wait_for[T](self, awaitable: Awaitable[T], timeout_s: float) -> T:
        task: asyncio.Future[T] = asyncio.ensure_future(awaitable)
        try:
            done, _ = await asyncio.wait({task}, timeout=max(0.0, timeout_s))
        except asyncio.CancelledError:
            await _cancel_and_wait(task)
            raise
        if task in done:
            return task.result()
        await _cancel_and_wait(task)
        if task.done() and not task.cancelled() and task.exception() is None:
            # 취소 직전에 끝났다: 결과가 이긴다.
            return task.result()
        raise TimeoutError


async def _cancel_and_wait[T](task: asyncio.Future[T]) -> None:
    """대상을 취소하고 끝날 때까지 기다린다. 대상이 낸 예외는 삼킨다(기한 초과가 우선)."""
    task.cancel()
    await asyncio.wait({task})
    if not task.cancelled():
        # 회수하지 않으면 "exception was never retrieved" 경고가 남는다.
        task.exception()

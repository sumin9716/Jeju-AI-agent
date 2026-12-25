"""시계 포트와 `SystemClock`(5.5절 시간 규칙).

실제로 기다리는 테스트는 없다: 기한은 0이거나, 대상이 이미 끝나 있거나, 곧바로 취소한다.
"""

import asyncio
import inspect
from datetime import UTC, datetime, timedelta

import pytest

from kiwoom_agent.core.clock import Clock, SystemClock, WallClock

PAST = datetime(2020, 1, 1, tzinfo=UTC)


async def _never() -> int:
    await asyncio.Event().wait()
    return 0


def _protocol_members(protocol: type) -> set[str]:
    return {
        name
        for name, member in vars(protocol).items()
        if not name.startswith("_") and inspect.isfunction(member)
    }


def test_system_clock_implements_both_protocols() -> None:
    clock = SystemClock()
    assert _protocol_members(Clock) == {"now", "monotonic", "sleep", "sleep_until", "wait_for"}
    assert _protocol_members(WallClock) == {"wall_now", "wall_monotonic"}
    for protocol in (Clock, WallClock):
        for name in _protocol_members(protocol):
            declared = getattr(protocol, name)
            implemented = getattr(clock, name)
            assert callable(implemented)
            assert inspect.iscoroutinefunction(implemented) == inspect.iscoroutinefunction(
                declared
            ), name


def test_only_waiting_methods_are_async() -> None:
    asynchronous = {
        name
        for name in _protocol_members(Clock)
        if inspect.iscoroutinefunction(getattr(Clock, name))
    }
    assert asynchronous == {"sleep", "sleep_until", "wait_for"}


def test_now_is_timezone_aware_utc() -> None:
    clock = SystemClock()
    for instant in (clock.now(), clock.wall_now()):
        assert instant.tzinfo is not None
        assert instant.utcoffset() == timedelta(0)


def test_monotonic_never_goes_backwards() -> None:
    clock = SystemClock()
    first = clock.monotonic()
    second = clock.monotonic()
    assert isinstance(first, float)
    assert second >= first
    assert clock.wall_monotonic() >= second


async def test_sleep_of_zero_or_less_returns_at_once() -> None:
    clock = SystemClock()
    await clock.sleep(0)
    await clock.sleep(-5)


async def test_sleep_until_a_past_instant_returns_at_once() -> None:
    await SystemClock().sleep_until(PAST)


async def test_sleep_until_rejects_naive_instants() -> None:
    naive = PAST.replace(tzinfo=None)
    with pytest.raises(ValueError, match="naive"):
        await SystemClock().sleep_until(naive)


async def test_sleep_can_be_cancelled() -> None:
    task = asyncio.ensure_future(SystemClock().sleep(3600))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_wait_for_returns_the_result() -> None:
    async def value() -> int:
        return 7

    assert await SystemClock().wait_for(value(), 60) == 7


async def test_wait_for_prefers_a_finished_result_over_an_expired_deadline() -> None:
    future: asyncio.Future[int] = asyncio.get_running_loop().create_future()
    future.set_result(3)
    assert await SystemClock().wait_for(future, 0) == 3
    assert await SystemClock().wait_for(future, -1) == 3


async def test_wait_for_propagates_the_targets_exception() -> None:
    async def boom() -> int:
        raise KeyError("boom")

    with pytest.raises(KeyError):
        await SystemClock().wait_for(boom(), 60)


async def test_wait_for_times_out_with_builtin_timeout_error_and_cancels_the_target() -> None:
    task = asyncio.ensure_future(_never())
    with pytest.raises(TimeoutError) as caught:
        await SystemClock().wait_for(task, 0)
    assert type(caught.value) is TimeoutError
    # 기한 초과가 올라온 시점에 대상은 이미 취소가 끝나 있다(떠도는 태스크가 없다).
    assert task.done()
    assert task.cancelled()


async def test_wait_for_waits_for_the_targets_cleanup_before_raising() -> None:
    steps: list[str] = []

    async def slow_to_cancel() -> int:
        try:
            await asyncio.Event().wait()
        finally:
            steps.append("cleanup-start")
            await asyncio.sleep(0)
            steps.append("cleanup-end")
        return 0

    task = asyncio.ensure_future(slow_to_cancel())
    await asyncio.sleep(0)  # 대상이 대기 지점까지 가게 한다
    with pytest.raises(TimeoutError):
        await SystemClock().wait_for(task, 0)
    assert steps == ["cleanup-start", "cleanup-end"]


async def test_result_wins_when_the_target_finishes_while_being_cancelled() -> None:
    async def stubborn() -> int:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            return 5
        return 0

    task = asyncio.ensure_future(stubborn())
    await asyncio.sleep(0)
    assert await SystemClock().wait_for(task, 0) == 5


async def test_timeout_wins_when_the_target_fails_while_being_cancelled() -> None:
    async def fails_on_cancel() -> int:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise RuntimeError("cleanup failed") from None
        return 0

    task = asyncio.ensure_future(fails_on_cancel())
    await asyncio.sleep(0)
    with pytest.raises(TimeoutError):
        await SystemClock().wait_for(task, 0)
    # 대상의 예외는 회수돼 있어 "never retrieved" 경고가 남지 않는다.
    assert isinstance(task.exception(), RuntimeError)


async def test_cancelling_the_caller_cancels_the_target() -> None:
    target = asyncio.ensure_future(_never())
    waiter = asyncio.ensure_future(SystemClock().wait_for(target, 3600))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert not waiter.done()
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert target.cancelled()

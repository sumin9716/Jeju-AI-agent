"""`Quiescence`: 스레드 결과의 순서 있는 전달(testing.md 4.2절)."""

import asyncio
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

import pytest

from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.loop import VirtualEventLoop, run_virtual
from kiwoom_agent.vtime.quiescence import Quiescence

START = datetime(2026, 12, 22, 23, 20, tzinfo=UTC)

type Scenario = Callable[[Quiescence], Coroutine[Any, Any, None]]


def _in_virtual_loop(scenario: Scenario) -> None:
    async def main(clock: VirtualClock) -> None:
        await scenario(clock.quiescence)

    run_virtual(main, start=START)


def _in_plain_loop(scenario: Scenario) -> None:
    asyncio.run(scenario(Quiescence()))


@pytest.mark.parametrize("run", [_in_virtual_loop, _in_plain_loop])
def test_ordered_handover(run: Callable[[Scenario], None]) -> None:
    async def scenario(quiescence: Quiescence) -> None:
        log: list[int] = []

        async def finish(seq: int) -> None:
            await quiescence.end(seq)
            log.append(seq)

        first, second, third = (quiescence.begin() for _ in range(3))
        assert (first, second, third) == (0, 1, 2)
        waiting = [asyncio.create_task(finish(seq)) for seq in (third, second)]
        for _ in range(5):
            await asyncio.sleep(0)
        assert (log, quiescence.inflight) == ([], 3)

        await finish(first)
        await asyncio.gather(*waiting)
        assert (log, quiescence.inflight) == ([0, 1, 2], 0)

    run(scenario)


def test_cancelled_waiter_still_passes_its_turn() -> None:
    async def scenario(quiescence: Quiescence) -> None:
        first, second, third = (quiescence.begin() for _ in range(3))
        waiter = asyncio.create_task(quiescence.end(second))
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert quiescence.inflight == 3

        await asyncio.gather(quiescence.end(first), quiescence.end(third))
        assert quiescence.inflight == 0

    _in_virtual_loop(scenario)


def test_one_result_at_a_time() -> None:
    """앞 결과의 뒤처리가 다 끝나야 다음 결과가 온다. 둘이 언제 도착했는지는 상관없다."""

    async def scenario(quiescence: Quiescence) -> None:
        log: list[str] = []

        async def work(name: str, seq: int) -> None:
            await quiescence.end(seq)
            for step in range(3):
                log.append(f"{name}{step}")
                await asyncio.sleep(0)

        a, b = quiescence.begin(), quiescence.begin()
        late = asyncio.create_task(work("b", b))  # b가 먼저 도착한다
        await asyncio.sleep(0)
        await asyncio.gather(work("a", a), late)
        assert log == ["a0", "a1", "a2", "b0", "b1", "b2"]

    _in_virtual_loop(scenario)


def test_unordered_work_only_counts() -> None:
    async def scenario(quiescence: Quiescence) -> None:
        quiescence.enter()
        quiescence.enter()
        assert quiescence.inflight == 2
        # 순서 없는 작업은 순번이 있는 결과를 막지 않는다.
        await quiescence.end(quiescence.begin())
        quiescence.leave()
        assert quiescence.inflight == 1
        quiescence.leave()
        assert quiescence.inflight == 0

    _in_virtual_loop(scenario)


def test_time_waits_for_unfinished_work() -> None:
    async def main(clock: VirtualClock) -> None:
        seq = clock.quiescence.begin()
        sleeper = asyncio.create_task(clock.sleep(1))
        async with clock.hold():  # 다른 이유로 멈춘 것과 섞이지 않게 실제 시간을 조금 보낸다
            await asyncio.sleep(0.005)
        await asyncio.sleep(0)
        assert (sleeper.done(), clock.monotonic()) == (False, 0.0)

        await clock.quiescence.end(seq)
        await sleeper
        assert clock.monotonic() == 1.0

    run_virtual(main, start=START)


def test_waiting_work_goes_on_after_detach() -> None:
    """시계를 떼면 한가한 지점마다 걸음을 떼 줄 selector가 없다. 기다리던 것은 곧바로 나아간다."""
    clock = VirtualClock(START)
    with asyncio.Runner(loop_factory=VirtualEventLoop) as runner:
        loop = runner.get_loop()
        assert isinstance(loop, VirtualEventLoop)
        loop.attach(clock)

        async def main() -> int:
            ending = asyncio.create_task(clock.quiescence.end(clock.quiescence.begin()))
            await asyncio.sleep(0)
            assert not ending.done()
            loop.detach()
            await asyncio.wait_for(ending, 2)
            return clock.quiescence.inflight

        assert runner.run(main()) == 0

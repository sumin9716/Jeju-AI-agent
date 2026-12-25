"""가상 시간을 실제 시간에 맞춰 보내기(testing.md 4.6절). 실제 시계는 가짜다."""

import asyncio
import selectors
from datetime import UTC, datetime
from typing import Any

import pytest

from kiwoom_agent.vtime import loop as vloop
from kiwoom_agent.vtime.clock import Pace, VirtualClock
from kiwoom_agent.vtime.loop import VirtualEventLoop, VirtualTimeRunaway, run_virtual

START = datetime(2026, 12, 22, 23, 20, tzinfo=UTC)


class _FakeReal:
    """selector가 기다린 만큼만 가는 실제 시계."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = 500.0
        self.waits: list[float] = []
        real_select = selectors.DefaultSelector.select

        def select(selector: Any, timeout: float | None = None) -> Any:
            if timeout is not None and timeout > 0:
                self.waits.append(timeout)
                self.now += timeout
            return real_select(selector, 0)

        monkeypatch.setattr(vloop, "_real_now", lambda: self.now)
        monkeypatch.setattr(selectors.DefaultSelector, "select", select)


@pytest.fixture
def real(monkeypatch: pytest.MonkeyPatch) -> _FakeReal:
    return _FakeReal(monkeypatch)


def test_pace_waits_real_time(real: _FakeReal) -> None:
    async def main(clock: VirtualClock) -> list[float]:
        seen = []
        for _ in range(3):
            await clock.sleep(10)
            seen.append(real.now - 500.0)
        return seen

    # 가상 10초 = 실제 0.5초.
    assert run_virtual(main, start=START, pace=Pace(20)) == pytest.approx([0.5, 1.0, 1.5])
    # 기다리는 동안에도 실제 I/O를 볼 수 있게 잘게 나눠 기다린다.
    assert max(real.waits) <= vloop.VTIME_IDLE_POLL_S


def test_pace_catches_up(real: _FakeReal) -> None:
    async def main(clock: VirtualClock) -> list[float]:
        await clock.sleep(1)
        real.now += 2.5  # 계산이 실제 2.5초 걸렸다
        seen = []
        for _ in range(4):
            await clock.sleep(1)
            seen.append(real.now - 500.0)
        return seen

    # 2~3초의 타이머는 이미 늦었으므로 기다리지 않는다. 따라잡은 뒤에는 다시 맞춘다.
    assert run_virtual(main, start=START, pace=Pace(1)) == pytest.approx([3.5, 3.5, 4.0, 5.0])


def test_pace_counts_from_the_moment_of_attaching(real: _FakeReal) -> None:
    """이미 간 시계를 붙이면 그때부터 맞춘다. 앞서 지나간 가상 시간을 실제로 기다리지 않는다."""
    clock = VirtualClock(START)
    with asyncio.Runner(loop_factory=VirtualEventLoop) as runner:
        loop = runner.get_loop()
        assert isinstance(loop, VirtualEventLoop)
        loop.attach(clock)
        runner.run(clock.sleep(100))
        loop.detach()
        assert real.now == 500.0

        loop.attach(clock, pace=Pace(20))
        runner.run(clock.sleep(10))
        loop.detach()
    assert clock.monotonic() == 110.0
    assert real.now - 500.0 == pytest.approx(0.5)


def test_pace_does_not_wait_for_a_runaway(real: _FakeReal) -> None:
    async def main(clock: VirtualClock) -> None:
        await clock.sleep(vloop.VTIME_MAX_SPAN_S + 1)

    with pytest.raises(VirtualTimeRunaway):
        run_virtual(main, start=START, pace=Pace(1))
    assert real.waits == []


def test_cleanup_is_not_paced(real: _FakeReal) -> None:
    async def main(clock: VirtualClock) -> None:
        async def background() -> None:
            try:
                await clock.sleep(1_000)
            finally:
                await clock.sleep(1_000)
                ended.append(clock.monotonic())

        tasks.append(asyncio.create_task(background()))
        await clock.sleep(1)

    tasks: list[Any] = []
    ended: list[float] = []
    run_virtual(main, start=START, pace=Pace(10), leak_check=False)
    assert ended == [1_001.0]
    assert real.now - 500.0 == pytest.approx(0.1)


def test_pace_for_span() -> None:
    assert Pace.for_span(27_900, 60).speed == 465.0
    assert Pace.for_span(60, 0.5).speed == 120.0


@pytest.mark.parametrize("speed", [0, -1, float("nan")])
def test_pace_rejects_speed_that_never_arrives(speed: float) -> None:
    with pytest.raises(ValueError, match="speed"):
        Pace(speed)


@pytest.mark.parametrize(("virtual_s", "wall_s"), [(100, 0), (100, -1), (0, 10)])
def test_pace_for_span_rejects_empty_span(virtual_s: float, wall_s: float) -> None:
    with pytest.raises(ValueError, match="0보다"):
        Pace.for_span(virtual_s, wall_s)

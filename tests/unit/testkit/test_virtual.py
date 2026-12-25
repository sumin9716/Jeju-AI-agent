"""`@virtual` 데코레이터(testing.md 4.8절). 여기 있는 테스트 대부분이 스스로 그 예다."""

import asyncio
import inspect
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.clock import SystemClock
from kiwoom_agent.testkit.virtual import VIRTUAL_DEFAULT_START, virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.loop import RealIoForbidden, VirtualTimeLeak

ELSEWHERE = datetime(2027, 1, 4, 0, 50, tzinfo=UTC)


@virtual
async def test_injects_clock(clock: VirtualClock) -> None:
    # 2026-12-23 08:20 KST
    assert clock.now() == VIRTUAL_DEFAULT_START == datetime(2026, 12, 22, 23, 20, tzinfo=UTC)
    assert clock.auto

    await clock.sleep(3_600)

    assert clock.now() == VIRTUAL_DEFAULT_START + timedelta(hours=1)


@virtual
async def test_clock_is_optional() -> None:
    assert await asyncio.sleep(0, "ran") == "ran"


@virtual(start=ELSEWHERE, auto=False)
async def test_manual_mode(clock: VirtualClock) -> None:
    ticks: list[datetime] = []

    async def tick() -> None:
        for _ in range(3):
            await clock.sleep(10)
            ticks.append(clock.now())

    async with asyncio.TaskGroup() as group:
        group.create_task(tick())
        await clock.advance(25)
        assert ticks == [ELSEWHERE + timedelta(seconds=s) for s in (10, 20)]
        await clock.advance_to(ELSEWHERE + timedelta(seconds=30))
        assert len(ticks) == 3


@pytest.mark.parametrize("seconds", [1.0, 2.5])
@virtual
async def test_parametrize(clock: VirtualClock, seconds: float) -> None:
    await clock.sleep(seconds)
    assert clock.monotonic() == seconds


class TestInClass:
    base_s = 4.0

    @virtual
    async def test_method_in_class(self, clock: VirtualClock) -> None:
        await clock.sleep(self.base_s)
        assert clock.monotonic() == 4.0

    @virtual(real_io="timers")
    @pytest.mark.parametrize("extra_s", [0.5])  # 표시가 안쪽에 있어도 된다
    async def test_method_with_options(self, extra_s: float, clock: VirtualClock) -> None:
        await SystemClock().sleep(0.002)  # 실제 타이머가 막히지 않는다
        await clock.sleep(self.base_s + extra_s)
        assert clock.monotonic() == 4.5


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[list[str]]:
    rows = [f"opened in {tmp_path.name[:10]}"]
    yield rows
    assert rows[1:] == ["written at 1.0"]  # 정리는 테스트의 루프가 닫힌 뒤에 돈다


@virtual
async def test_sync_fixtures_work(ledger: list[str], clock: VirtualClock) -> None:
    assert ledger == ["opened in test_sync_"]
    await clock.sleep(1)
    ledger.append(f"written at {clock.monotonic()}")


def _sync_test() -> None: ...


async def _async_generator() -> AsyncIterator[int]:
    yield 1


@pytest.mark.parametrize("fn", [_sync_test, _async_generator, "not a function"])
def test_rejects_sync_function(fn: Any) -> None:
    """테스트를 모으는 시점에 안다. 돌릴 때까지 기다리면 아무것도 검사하지 않고 통과한다."""
    with pytest.raises(TypeError, match="async def"):
        virtual(fn)
    with pytest.raises(TypeError, match="async def"):
        virtual(auto=False)(fn)


def test_wrapper_looks_like_a_sync_test_without_clock() -> None:
    @virtual
    async def test_something(ledger: str, clock: VirtualClock, limit: int = 3) -> str:
        """무엇을 본다."""
        return f"{ledger} {limit} {clock.monotonic()}"

    assert not inspect.iscoroutinefunction(test_something)
    assert list(inspect.signature(test_something).parameters) == ["ledger", "limit"]
    assert (test_something.__name__, test_something.__doc__) == ("test_something", "무엇을 본다.")
    assert not hasattr(test_something, "__wrapped__")
    assert vars(test_something)["__kiwoom_virtual__"] is True
    assert test_something("ledger", limit=1) == "ledger 1 0.0"


def test_every_call_gets_a_fresh_clock() -> None:
    clocks: list[VirtualClock] = []

    @virtual
    async def run(clock: VirtualClock) -> None:
        clocks.append(clock)
        await clock.sleep(1)

    run()
    run()
    assert clocks[0] is not clocks[1]
    assert [clock.monotonic() for clock in clocks] == [1.0, 1.0]


def test_failure_leak_and_real_io_reach_the_test() -> None:
    kept: list[asyncio.Task[Any]] = []

    @virtual
    async def fails(clock: VirtualClock) -> None:
        await clock.sleep(1)
        assert clock.monotonic() == 2.0, "one second only"

    async def leave_task() -> None:
        never = asyncio.get_running_loop().create_future()
        kept.append(asyncio.ensure_future(asyncio.wait([never])))

    @virtual
    async def uses_real_timer() -> None:
        await asyncio.wait([asyncio.get_running_loop().create_future()], timeout=5)

    with pytest.raises(AssertionError, match="one second only"):
        fails()
    with pytest.raises(VirtualTimeLeak):
        virtual(leave_task)()
    virtual(leak_check=False)(leave_task)()
    assert [task.cancelled() for task in kept] == [True, True]
    with pytest.raises(RealIoForbidden):
        uses_real_timer()

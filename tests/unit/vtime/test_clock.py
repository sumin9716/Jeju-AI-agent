"""`VirtualClock`과 `ScaledClock`(testing.md 4.3절, 4.6절)."""

import asyncio
import math
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from kiwoom_agent.core.clock import Clock, SystemClock
from kiwoom_agent.vtime.clock import ScaledClock, VirtualClock, hold_if_virtual
from kiwoom_agent.vtime.loop import run_virtual

START = datetime(2026, 12, 22, 23, 20, tzinfo=UTC)


async def _turns(count: int) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


async def _stop(task: asyncio.Task[Any]) -> None:
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


# --------------------------------------------------------------------------- 시각


def test_starts_at_the_given_instant_in_utc() -> None:
    clock = VirtualClock(START.astimezone(timezone(timedelta(hours=9))))

    assert (clock.now(), clock.now().tzinfo) == (START, UTC)
    assert clock.monotonic() == 0.0
    assert clock.auto is True
    with pytest.raises(ValueError, match="naive"):
        VirtualClock(datetime(2026, 12, 23, 8, 20))


def test_wall_time_is_virtual_time() -> None:
    async def main(clock: VirtualClock) -> None:
        await clock.sleep(90)

        assert clock.now() == clock.wall_now() == START + timedelta(seconds=90)
        assert clock.monotonic() == clock.wall_monotonic() == 90.0

    run_virtual(main, start=START)


# --------------------------------------------------------------------------- 자기


def test_timers_fire_in_due_then_seq_order() -> None:
    async def main(clock: VirtualClock) -> list[tuple[float, str]]:
        log: list[tuple[float, str]] = []

        async def nap(name: str, seconds: float) -> None:
            await clock.sleep(seconds)
            log.append((clock.monotonic(), name))

        await asyncio.gather(nap("a", 2), nap("b", 1), nap("c", 1), nap("d", 3), nap("e", 1))
        return log

    assert run_virtual(main, start=START) == [
        (1.0, "b"),
        (1.0, "c"),
        (1.0, "e"),
        (2.0, "a"),
        (3.0, "d"),
    ]


def test_timers_of_one_instant_wake_together() -> None:
    """같은 순간에 깬 태스크는 번갈아 돈다. 하나를 끝낸 뒤 다음을 깨우지 않는다."""

    async def main(clock: VirtualClock) -> list[str]:
        log: list[str] = []

        async def work(name: str) -> None:
            await clock.sleep(1)
            for step in range(2):
                log.append(f"{name}{step}")
                await asyncio.sleep(0)

        await asyncio.gather(work("a"), work("b"))
        return log

    assert run_virtual(main, start=START) == ["a0", "b0", "a1", "b1"]


@pytest.mark.parametrize(
    ("seconds", "expected_us"),
    [
        (1e-10, 1),  # 반올림하면 0이지만, 양수는 반드시 시간을 보낸다
        (1e-9, 1),
        (1e-6, 1),
        (1.2e-6, 2),
        # `s * 1e6`이 정수보다 아주 조금 큰 값들이다. 그대로 올리면 1 µs 늦는다.
        (2.007, 2_007_000),
        (16.1, 16_100_000),
        (3, 3_000_000),
    ],
)
def test_sleep_rounds_up_to_one_microsecond(seconds: float, expected_us: int) -> None:
    async def main(clock: VirtualClock) -> None:
        await clock.sleep(seconds)

        assert clock.monotonic() == expected_us / 1e6
        assert clock.now() == START + timedelta(microseconds=expected_us)

    run_virtual(main, start=START)


@pytest.mark.parametrize(
    "nap",
    [
        lambda clock: clock.sleep(0),
        lambda clock: clock.sleep(-3.5),
        lambda clock: clock.sleep_until(START),
        lambda clock: clock.sleep_until(START - timedelta(hours=1)),
    ],
    ids=["zero", "negative", "until_now", "until_past"],
)
def test_sleep_nonpositive_yields_once(nap: Callable[[VirtualClock], Awaitable[None]]) -> None:
    async def main(clock: VirtualClock) -> None:
        turns = 0

        async def count() -> None:
            nonlocal turns
            while True:
                turns += 1
                await asyncio.sleep(0)

        counter = asyncio.create_task(count())
        await asyncio.sleep(0)
        before = turns
        await nap(clock)

        assert turns == before + 1
        assert clock.monotonic() == 0.0
        await _stop(counter)

    run_virtual(main, start=START)


@pytest.mark.parametrize("offset_us", [1, 2_007_000, 27_899_999_999, 131_072_000_001])
def test_sleep_until_lands_exactly_on_the_instant(offset_us: int) -> None:
    async def main(clock: VirtualClock) -> None:
        # 시작이 아닌 곳에서 재도 어긋나지 않는다(초로 바꿨다 되돌리면 1 µs가 어긋나는 값이 있다).
        await clock.sleep(1e-6)
        target = START + timedelta(microseconds=1 + offset_us)
        await clock.sleep_until(target.astimezone(timezone(timedelta(hours=9))))

        assert clock.now() == target

    run_virtual(main, start=START)


def test_cancelled_sleep_leaves_no_timer() -> None:
    async def main(clock: VirtualClock) -> None:
        sleeper = asyncio.create_task(clock.sleep(5))
        await asyncio.sleep(0)
        assert (clock.pending_timers(), clock.next_due()) == (1, START + timedelta(seconds=5))

        await _stop(sleeper)

        assert (clock.pending_timers(), clock.next_due()) == (0, None)
        await clock.sleep(7)
        assert clock.monotonic() == 7.0

    run_virtual(main, start=START)


def test_cancelled_sleep_does_not_disturb_the_same_instant() -> None:
    """같은 순간에 깰 셋 가운데 하나가 취소돼도 나머지는 제때 깬다."""

    async def main(clock: VirtualClock) -> list[tuple[str, float]]:
        woken: list[tuple[str, float]] = []

        async def nap(name: str) -> None:
            await clock.sleep(5)
            woken.append((name, clock.monotonic()))

        first, second, third = [asyncio.create_task(nap(name)) for name in "abc"]
        await clock.sleep(1)
        await _stop(second)
        await asyncio.gather(first, third)
        return woken

    assert run_virtual(main, start=START) == [("a", 5.0), ("c", 5.0)]


def test_endless_sleep_lasts_until_cancelled() -> None:
    async def main(clock: VirtualClock) -> None:
        sleeper = asyncio.create_task(clock.sleep(math.inf))
        await clock.sleep(100_000)
        assert not sleeper.done()
        await _stop(sleeper)

    run_virtual(main, start=START)


def test_unattached_clock_refuses_to_wait() -> None:
    async def main() -> None:
        clock = VirtualClock(START, auto=False)
        target = _never_ends([])
        for wait in (
            lambda: clock.sleep(1),
            lambda: clock.sleep_until(START + timedelta(seconds=1)),
            lambda: clock.advance(1),
            lambda: clock.wait_for(target, 1),
        ):
            with pytest.raises(RuntimeError, match="모는 루프가 없다"):
                await wait()
        await clock.sleep(0)  # 양보는 시계 없이도 된다

        assert clock.pending_timers() == 0
        # 거절한 대상을 태스크로 만들어 버려 두지 않는다.
        assert asyncio.all_tasks() == {asyncio.current_task()}
        target.close()

    asyncio.run(main())


# --------------------------------------------------------------------------- wait_for


def test_wait_for_result_wins_on_same_instant() -> None:
    async def main(clock: VirtualClock) -> None:
        async def slow_finish() -> str:
            await clock.sleep(3)
            await _turns(5)
            return "done"

        # 기한이 대상의 타이머보다 먼저 걸려도 같은 순간이면 결과가 이긴다.
        assert await clock.wait_for(slow_finish(), 3) == "done"
        assert clock.monotonic() == 3.0
        assert clock.pending_timers() == 0

    run_virtual(main, start=START)


def test_wait_for_times_out_one_microsecond_earlier() -> None:
    async def main(clock: VirtualClock) -> None:
        ended: list[str] = []

        async def target() -> None:
            try:
                await clock.sleep(3)
            finally:
                await asyncio.sleep(0)
                ended.append("target")

        with pytest.raises(TimeoutError):
            await clock.wait_for(target(), 3 - 1e-6)

        # 대상의 정리까지 끝난 뒤에 올라온다.
        assert ended == ["target"]
        assert clock.monotonic() == 2.999999
        assert clock.pending_timers() == 0

    run_virtual(main, start=START)


def test_wait_for_caller_cancel_cancels_target() -> None:
    async def main(clock: VirtualClock) -> None:
        ended: list[str] = []

        async def target() -> None:
            try:
                await clock.sleep(60)
            finally:
                await clock.sleep(2)
                ended.append("target")

        caller = asyncio.create_task(clock.wait_for(target(), 30))
        await clock.sleep(1)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller

        assert ended == ["target"]
        assert clock.monotonic() == 3.0
        assert clock.pending_timers() == 0

    run_virtual(main, start=START)


def test_wait_for_caller_cancel_drops_the_error_of_the_target() -> None:
    async def main(clock: VirtualClock) -> None:
        seen: list[str] = []
        caller = asyncio.create_task(clock.wait_for(_raises_on_cancel(seen), 30))
        await clock.sleep(1)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert seen == ["cancelled"]

    # 회수하지 않은 예외는 플러그인의 로그 검사가 잡는다.
    run_virtual(main, start=START)


@pytest.mark.parametrize(("timeout_s", "spent_s"), [(-1.0, 0.0), (0, 0.0), (0.25, 0.25)])
def test_timeout_comes_exactly_at_the_deadline(timeout_s: float, spent_s: float) -> None:
    async def main(clock: VirtualClock) -> float:
        with pytest.raises(TimeoutError):
            await clock.wait_for(_never_ends([]), timeout_s)
        return clock.monotonic()

    assert run_virtual(main, start=START) == spent_s


async def _returns(_: list[str]) -> str:
    return "value"


async def _raises(_: list[str]) -> str:
    raise LookupError("broken")


async def _cancels_itself(_: list[str]) -> str:
    raise asyncio.CancelledError


async def _never_ends(seen: list[str]) -> str:
    try:
        return await asyncio.get_running_loop().create_future()
    except asyncio.CancelledError:
        seen.append("cancelled")
        raise


async def _returns_on_cancel(seen: list[str]) -> str:
    with suppress(asyncio.CancelledError):
        await _never_ends(seen)
    return "late value"


async def _raises_on_cancel(seen: list[str]) -> str:
    with suppress(asyncio.CancelledError):
        await _never_ends(seen)
    raise LookupError("broken cleanup")


WAIT_FOR_TABLE = [
    (_returns, 0.01, ("value", [])),
    (_returns, math.inf, ("value", [])),
    (_raises, 0.01, (LookupError, [])),
    (_cancels_itself, 0.01, (asyncio.CancelledError, [])),
    (_never_ends, 0.01, (TimeoutError, ["cancelled"])),
    (_never_ends, -1.0, (TimeoutError, [])),
    (_returns_on_cancel, 0.01, ("late value", ["cancelled"])),
    (_raises_on_cancel, 0.01, (TimeoutError, ["cancelled"])),
]


@pytest.mark.parametrize(("target", "timeout_s", "expected"), WAIT_FOR_TABLE)
def test_wait_for_matches_system_clock_table(
    target: Callable[[list[str]], Awaitable[str]], timeout_s: float, expected: tuple[object, Any]
) -> None:
    async def outcome(clock: Clock) -> tuple[object, list[str]]:
        seen: list[str] = []
        try:
            return await clock.wait_for(target(seen), timeout_s), seen
        except BaseException as exc:
            return type(exc), seen

    system = asyncio.run(outcome(SystemClock()))
    # 기한이 이미 지났으면 대상이 시작하기 전에 취소될 수 있어, 대상이 본 것은 비교하지 않는다.
    virtual = run_virtual(outcome, start=START)
    if timeout_s > 0:
        assert (system, virtual) == (expected, expected)
    else:
        assert (system[0], virtual[0]) == (expected[0], expected[0])


# --------------------------------------------------------------------------- 수동 진행


def test_manual_advance_settles_each_instant() -> None:
    async def main(clock: VirtualClock) -> None:
        log: list[tuple[str, float]] = []

        async def tick() -> None:
            while True:
                await clock.sleep(1)
                await _turns(3)  # 깬 순간의 일이 다 끝나야 다음 순간으로 간다
                log.append(("tick", clock.monotonic()))

        ticker = asyncio.create_task(tick())
        await clock.advance(3.2)

        assert log == [("tick", 1.0), ("tick", 2.0), ("tick", 3.0)]
        assert clock.monotonic() == 3.2
        await clock.advance(0.5)
        assert clock.monotonic() == 3.7
        assert clock.next_due() == START + timedelta(seconds=4)
        await clock.advance_to(START + timedelta(seconds=4))
        assert log[3:] == [("tick", 4.0)]
        await _stop(ticker)

    run_virtual(main, start=START, auto=False)


@pytest.mark.parametrize(
    "settle",
    [lambda clock: clock.advance(0), lambda clock: clock.advance_to(clock.now())],
    ids=["advance", "advance_to"],
)
def test_advance_zero_settles_the_current_instant(
    settle: Callable[[VirtualClock], Awaitable[None]],
) -> None:
    async def main(clock: VirtualClock) -> None:
        done: list[str] = []

        async def chain() -> None:
            await _turns(20)
            done.append("chain")

        task = asyncio.create_task(chain())
        await settle(clock)

        assert done == ["chain"]
        assert clock.monotonic() == 0.0
        await task

    run_virtual(main, start=START, auto=False)


def test_advance_rejected_in_auto_mode() -> None:
    async def main(clock: VirtualClock) -> None:
        # 자동 시계라는 이유가 음수보다 먼저다.
        with pytest.raises(RuntimeError, match="auto=False"):
            await clock.advance(-1)
        with pytest.raises(RuntimeError, match="auto=False"):
            await clock.advance_to(START)

    run_virtual(main, start=START)


def test_advance_rejects_going_back_and_overlapping() -> None:
    async def main(clock: VirtualClock) -> None:
        await clock.advance(5)
        with pytest.raises(ValueError, match="뒤로"):
            await clock.advance(-0.1)
        with pytest.raises(ValueError, match="뒤로"):
            await clock.advance_to(START + timedelta(seconds=4))

        first = asyncio.create_task(clock.advance(10))
        await asyncio.sleep(0)
        with pytest.raises(RuntimeError, match="끝나지 않았다"):
            await clock.advance(1)
        await first
        assert clock.monotonic() == 15.0

    run_virtual(main, start=START, auto=False)


def test_cancelled_advance_can_be_replaced() -> None:
    async def main(clock: VirtualClock) -> None:
        first = asyncio.create_task(clock.advance(10))
        await asyncio.sleep(0)
        first.cancel()
        await asyncio.sleep(0)
        await clock.advance(2)

        assert first.cancelled()
        assert clock.monotonic() == 2.0

    run_virtual(main, start=START, auto=False)


# --------------------------------------------------------------------------- hold


@pytest.mark.parametrize(
    ("leave_with", "charged_s"),
    [(None, 8.0), (LookupError("call failed"), 8.0), (asyncio.CancelledError(), 0.0)],
    ids=["normal", "error", "cancel"],
)
def test_hold_freezes_time_then_charges(leave_with: BaseException | None, charged_s: float) -> None:
    async def main(clock: VirtualClock) -> None:
        woken: list[float] = []

        async def other() -> None:
            await clock.sleep(1)
            woken.append(clock.monotonic())

        task = asyncio.create_task(other())
        with suppress(LookupError, asyncio.CancelledError):
            async with clock.hold(8.0):
                await asyncio.sleep(0.02)  # 실제 타이머. 그동안 다른 태스크의 시간도 멈춘다
                assert (woken, clock.monotonic()) == ([], 0.0)
                if leave_with is not None:
                    raise leave_with

        assert clock.monotonic() == charged_s
        await task
        assert woken == [1.0]

    run_virtual(main, start=START)


def test_nested_holds_release_time_at_the_last_exit() -> None:
    async def main(clock: VirtualClock) -> None:
        sleeper = asyncio.create_task(clock.sleep(1))
        async with clock.hold():
            async with clock.hold():
                await asyncio.sleep(0.005)
            await asyncio.sleep(0.005)
            assert not sleeper.done()
        await sleeper

        assert clock.monotonic() == 1.0

    run_virtual(main, start=START)


async def _enter_and_charge(clock: VirtualClock) -> None:
    async with clock.hold(1.0):
        pass


@pytest.mark.parametrize(
    ("auto", "wait"),
    [
        (True, lambda clock: clock.sleep(1)),
        (True, lambda clock: clock.sleep_until(START + timedelta(seconds=1))),
        (True, _enter_and_charge),
        (False, lambda clock: clock.advance(1)),
        (False, lambda clock: clock.advance(0)),
    ],
    ids=["sleep", "sleep_until", "inner_charge", "advance", "settle"],
)
def test_waiting_for_time_it_froze_is_an_error(
    auto: bool, wait: Callable[[VirtualClock], Awaitable[None]]
) -> None:
    """`hold` 동안은 정체도 세지 않는다. 막지 않으면 아무 말 없이 영영 멈춘다."""

    async def main(clock: VirtualClock) -> float:
        async with clock.hold():
            with pytest.raises(RuntimeError, match="hold"):
                await wait(clock)
            # 실제로 끝나는 일을 기한과 함께 기다리는 것은 된다.
            assert await clock.wait_for(asyncio.sleep(0.002, "value"), 1) == "value"
        sleeper = asyncio.create_task(clock.sleep(2))  # 나온 뒤에는 다시 간다
        if not auto:
            await clock.advance(2)
        await sleeper
        return clock.monotonic()

    assert run_virtual(main, start=START, auto=auto) == 2.0


def test_hold_if_virtual_ignores_other_clocks() -> None:
    async def main(clock: VirtualClock) -> None:
        async with hold_if_virtual(clock, 2.5):
            await asyncio.sleep(0.002)
        assert clock.monotonic() == 2.5

        async with hold_if_virtual(SystemClock(), 100.0):
            pass
        assert clock.monotonic() == 2.5

    run_virtual(main, start=START)


# --------------------------------------------------------------------------- 배속 시계


class _FakeWall:
    def __init__(self) -> None:
        self.seconds = 1_000.0

    def wall_now(self) -> datetime:
        raise AssertionError("배속 시계는 단조 시계만 읽는다")

    def wall_monotonic(self) -> float:
        return self.seconds


def test_scaled_clock_speed(monkeypatch: pytest.MonkeyPatch) -> None:
    wall = _FakeWall()
    clock, slow = ScaledClock(START, 60, wall=wall), ScaledClock(START, 0.5, wall=wall)
    naps: list[float] = []

    async def sleep(delay: float) -> None:
        # 실제 타이머처럼 조금 일찍 깬다. 가상 시각은 그만큼 다시 자야 맞는다.
        naps.append(delay)
        wall.seconds += delay * 0.75 if delay > 0.01 else delay

    async def main() -> None:
        await clock.sleep(30)
        assert naps == [0.5]
        naps.clear()

        for ahead_s in (120, 0.75):
            target = clock.now() + timedelta(seconds=ahead_s)
            await clock.sleep_until(target)
            assert naps[0] == pytest.approx(ahead_s / 60)
            assert len(naps) > 1
            assert target <= clock.now() < target + timedelta(milliseconds=1)
            naps.clear()

        await clock.sleep_until(START)
        await clock.sleep(-1)
        assert naps == [0, 0]

    assert (clock.now(), clock.monotonic()) == (START, 0.0)
    wall.seconds += 2
    assert (clock.now(), clock.monotonic()) == (START + timedelta(minutes=2), 120.0)
    assert slow.now() == START + timedelta(seconds=1)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    asyncio.run(main())


def test_scaled_clock_follows_the_real_clock_by_default() -> None:
    clock = ScaledClock(START, 1e6)  # 실제 1 µs가 1초다
    earlier, later = clock.now(), clock.now()
    assert START < earlier < later


def test_scaled_clock_deadline_is_scaled(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = ScaledClock(START, 60, wall=_FakeWall())
    waits: list[float | None] = []
    real_wait = asyncio.wait

    async def wait(tasks: Any, **options: Any) -> Any:
        waits.append(options.get("timeout"))
        return await real_wait(tasks, timeout=0 if "timeout" in options else None)

    async def main() -> None:
        monkeypatch.setattr(asyncio, "wait", wait)
        with pytest.raises(TimeoutError):
            await clock.wait_for(asyncio.get_running_loop().create_future(), 30)
        assert await clock.wait_for(asyncio.sleep(0, "value"), 6) == "value"

    asyncio.run(main())
    assert [timeout for timeout in waits if timeout is not None] == [0.5, 0.1]


@pytest.mark.parametrize("speed", [0, -1, float("nan")])
def test_scaled_clock_rejects_speed_that_never_arrives(speed: float) -> None:
    with pytest.raises(ValueError, match="speed"):
        ScaledClock(START, speed)

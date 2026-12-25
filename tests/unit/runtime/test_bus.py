"""프로세스 안의 이벤트 버스(storage.md 6.2절, 10.3절).

가상 시계는 모든 태스크가 할 일을 마쳐야 나아간다. 그래서 `await clock.sleep(1)`은 "구독자들이 받을
것을 다 받을 때까지"라는 뜻이다.
"""

import asyncio
import contextvars
import gc
import logging
import weakref
from collections.abc import Callable, Collection

import pytest

from kiwoom_agent.core.enums import Severity
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.events import EventRecord
from kiwoom_agent.runtime.bus import BusStats, InProcessEventBus
from kiwoom_agent.testkit.virtual import VIRTUAL_DEFAULT_START, virtual
from kiwoom_agent.vtime.clock import VirtualClock

# --------------------------------------------------------------------------- 도구


def _record(event_id: int, topic: str = "order") -> EventRecord:
    return EventRecord(
        id=event_id,
        ts=VIRTUAL_DEFAULT_START,
        type=f"{topic}.test",
        topic=topic,
        v=1,
        severity=Severity.INFO,
        summary_ko="시험",
        payload={},
    )


class _Fatal(BaseException):
    """`Exception`을 물려받지 않은 예외. `except Exception`에는 걸리지 않는다."""


class _Inbox:
    """받은 id를 적는 처리기. `fail_on`에 든 id에서는 `error`를 낸다."""

    def __init__(
        self, *, fail_on: Collection[int] = (), error: type[BaseException] = RuntimeError
    ) -> None:
        self.ids: list[int] = []
        self._fail_on = fail_on
        self._error = error

    async def __call__(self, record: EventRecord) -> None:
        self.ids.append(record.id)
        if record.id in self._fail_on:
            raise self._error("처리기의 버그")


class _Blocked:
    """풀어 줄 때까지 끝나지 않는 처리기. 취소되면 `cleanup`을 기다린 뒤에 끝난다."""

    def __init__(self) -> None:
        self.started: list[int] = []
        self.finished: list[int] = []
        self.cancels = 0
        self.release = asyncio.Event()
        self.cleanup = asyncio.Event()

    async def __call__(self, record: EventRecord) -> None:
        self.started.append(record.id)
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancels += 1
            await self.cleanup.wait()
            raise
        self.finished.append(record.id)


def _logged(records: list[logging.LogRecord], event: str) -> list[logging.LogRecord]:
    return [record for record in records if getattr(record, "event", None) == event]


def _bus_tasks() -> list[str]:
    """아직 살아 있는 소비 태스크의 이름."""
    return sorted(
        task.get_name() for task in asyncio.all_tasks() if task.get_name().startswith("bus.")
    )


# --------------------------------------------------------------------------- 전달


@virtual
async def test_delivery_order_and_topic_filter(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    trades, everything = _Inbox(), _Inbox()
    bus.subscribe(("order", "fill"), trades, name="trades")
    bus.subscribe((), everything, name="everything")

    for record in (_record(1), _record(2, "fill"), _record(3, "risk"), _record(4)):
        bus.publish(record)
    assert everything.ids == []  # 발행은 처리기를 기다리지 않는다
    assert [stats.queued for stats in bus.stats()] == [3, 4]
    await clock.sleep(1)

    assert trades.ids == [1, 2, 4]
    assert everything.ids == [1, 2, 3, 4]
    assert bus.stats() == (
        BusStats(name="trades", queued=0, delivered=3, dropped=0, errors=0),
        BusStats(name="everything", queued=0, delivered=4, dropped=0, errors=0),
    )

    bus.publish(_record(5))  # 비운 뒤에 온 신호에도 다시 깬다
    await clock.sleep(1)
    assert trades.ids == [1, 2, 4, 5]
    await bus.aclose()


@virtual
async def test_slow_subscriber_does_not_delay_others(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    slow, quick = _Blocked(), _Inbox()
    bus.subscribe((), slow, name="slow")
    bus.subscribe((), quick, name="quick")

    for event_id in (1, 2, 3):
        bus.publish(_record(event_id))
    await clock.sleep(1)

    assert quick.ids == [1, 2, 3]
    assert slow.started == [1]  # 구독자 하나에는 한 번에 하나씩
    assert bus.stats()[0] == BusStats(name="slow", queued=2, delivered=0, dropped=0, errors=0)

    slow.release.set()
    await clock.sleep(1)
    assert slow.finished == [1, 2, 3]
    await bus.aclose()


@virtual
async def test_overflow_drops_oldest_and_logs(
    clock: VirtualClock, log_records: list[logging.LogRecord]
) -> None:
    bus = InProcessEventBus(queue_size=2)
    inbox, blocked = _Inbox(), _Blocked()
    bus.subscribe((), inbox, name="inbox")
    bus.subscribe(("fill",), blocked, name="fills")

    for event_id in (1, 2, 3, 4):
        bus.publish(_record(event_id))
    await clock.sleep(1)

    assert inbox.ids == [3, 4]
    assert bus.stats() == (
        BusStats(name="inbox", queued=0, delivered=2, dropped=2, errors=0),
        BusStats(name="fills", queued=0, delivered=0, dropped=0, errors=0),
    )
    (warning,) = _logged(log_records, "bus_overflow")
    assert warning.levelno == logging.WARNING
    assert "inbox" in warning.getMessage()
    await bus.aclose()


@virtual
async def test_overflow_log_is_rate_limited(log_records: list[logging.LogRecord]) -> None:
    bus = InProcessEventBus(queue_size=1)
    bus.subscribe((), _Inbox(), name="inbox")

    for event_id in range(1, 102):
        bus.publish(_record(event_id))
    assert bus.stats()[0].dropped == 100
    assert len(_logged(log_records, "bus_overflow")) == 1

    bus.publish(_record(102))  # 101번째로 버린다
    assert len(_logged(log_records, "bus_overflow")) == 2
    await bus.aclose()


@virtual
async def test_default_queue_holds_a_thousand() -> None:
    bus = InProcessEventBus()
    bus.subscribe((), _Inbox(), name="inbox")
    record = _record(1)
    for _ in range(1001):
        bus.publish(record)
    assert bus.stats() == (BusStats(name="inbox", queued=1000, delivered=0, dropped=1, errors=0),)
    await bus.aclose()


# --------------------------------------------------------------------------- 처리기의 실패


@virtual
@pytest.mark.parametrize("failure", [RuntimeError, _Fatal])
async def test_handler_error_isolated(
    clock: VirtualClock, log_records: list[logging.LogRecord], failure: type[BaseException]
) -> None:
    bus = InProcessEventBus()
    broken, healthy = _Inbox(fail_on={1}, error=failure), _Inbox()
    bus.subscribe((), broken, name="broken")
    bus.subscribe((), healthy, name="healthy")

    bus.publish(_record(1))
    bus.publish(_record(2))
    await clock.sleep(1)

    assert broken.ids == [1, 2]
    assert healthy.ids == [1, 2]
    assert bus.stats() == (
        BusStats(name="broken", queued=0, delivered=1, dropped=0, errors=1),
        BusStats(name="healthy", queued=0, delivered=2, dropped=0, errors=0),
    )
    (error,) = _logged(log_records, "bus_handler_failed")
    assert error.levelno == logging.ERROR
    assert error.exc_info
    assert isinstance(error.exc_info[1], failure)
    assert "broken" in error.getMessage()
    await bus.aclose()


@virtual
async def test_leaked_cancellation_does_not_end_the_subscription(
    clock: VirtualClock, log_records: list[logging.LogRecord]
) -> None:
    """처리기가 기다리던 다른 태스크가 취소되면 `CancelledError`가 처리기 밖으로 나온다."""
    bus = InProcessEventBus()
    received: list[int] = []

    async def handler(record: EventRecord) -> None:
        received.append(record.id)
        if record.id == 1:
            other = asyncio.get_running_loop().create_future()
            other.cancel()
            await other

    bus.subscribe((), handler, name="leaky")
    bus.publish(_record(1))
    bus.publish(_record(2))
    await clock.sleep(1)

    assert received == [1, 2]
    assert bus.stats()[0] == BusStats(name="leaky", queued=0, delivered=1, dropped=0, errors=1)
    assert len(_logged(log_records, "bus_handler_failed")) == 1
    await bus.aclose()


@pytest.mark.parametrize("exit_type", [SystemExit, KeyboardInterrupt])
def test_exit_request_is_not_a_handler_error(exit_type: type[BaseException]) -> None:
    """처리기 하나가 아니라 프로세스를 끝내라는 뜻이다. 버스가 삼키면 끝나지 않는다."""
    bus = InProcessEventBus()
    bus.subscribe((), _Inbox(fail_on={1}, error=exit_type), name="exiting")

    @virtual
    async def run(clock: VirtualClock) -> None:
        bus.publish(_record(1))
        await clock.sleep(1)

    with pytest.raises(exit_type):
        run()
    assert bus.stats()[0].errors == 0


# --------------------------------------------------------------------------- 구독과 닫기


@virtual
async def test_duplicate_name_and_closed_bus(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    first, second = _Inbox(), _Inbox()
    subscription = bus.subscribe((), first, name="same")
    assert subscription.name == "same"
    with pytest.raises(ContractError, match="same"):
        bus.subscribe(("order",), second, name="same")

    await subscription.aclose()
    bus.subscribe((), second, name="same")  # 닫힌 구독의 이름은 다시 쓸 수 있다
    bus.publish(_record(1))
    await clock.sleep(1)
    assert (first.ids, second.ids) == ([], [1])

    await bus.aclose()
    bus.publish(_record(2))  # 닫힌 뒤의 발행은 버린다
    await clock.sleep(1)
    assert second.ids == [1]
    assert bus.stats() == ()
    with pytest.raises(ContractError, match="late"):
        bus.subscribe((), second, name="late")


@virtual
@pytest.mark.parametrize("topics", [("order", "ordr"), "order"], ids=["오타", "튜플을 빠뜨림"])
async def test_unknown_topic_is_refused(topics: Collection[str]) -> None:
    bus = InProcessEventBus()
    with pytest.raises(ContractError, match="토픽"):
        bus.subscribe(topics, _Inbox(), name="typo")
    assert bus.stats() == ()
    assert _bus_tasks() == []


@virtual
async def test_aclose_cancels_consumers_idempotent(
    clock: VirtualClock, log_records: list[logging.LogRecord]
) -> None:
    bus = InProcessEventBus()
    blocked, idle = _Blocked(), _Inbox()
    bus.subscribe((), blocked, name="blocked")
    bus.subscribe(("fill",), idle, name="idle")
    bus.publish(_record(1))
    bus.publish(_record(2))
    await clock.sleep(1)
    assert _bus_tasks() == ["bus.blocked", "bus.idle"]

    blocked.cleanup.set()
    await bus.aclose()

    assert _bus_tasks() == []
    assert blocked.started == [1]  # 기다리던 신호는 버린다
    assert (blocked.finished, blocked.cancels) == ([], 1)
    assert _logged(log_records, "bus_handler_failed") == []  # 멈추라고 한 것은 실패가 아니다
    await bus.aclose()
    assert blocked.cancels == 1


@virtual
async def test_every_closer_waits_and_cleanup_is_not_interrupted(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    blocked = _Blocked()
    subscription = bus.subscribe((), blocked, name="blocked")
    bus.publish(_record(1))
    await clock.sleep(1)

    async with asyncio.TaskGroup() as closers:
        waiting = [closers.create_task(subscription.aclose()) for _ in range(2)]
        waiting.append(closers.create_task(bus.aclose()))
        await clock.sleep(1)
        assert not any(task.done() for task in waiting)  # 처리기가 아직 정리하는 중이다
        assert bus.stats() == ()
        blocked.cleanup.set()

    assert blocked.cancels == 1  # 거듭 취소하면 정리가 끊긴다
    assert _bus_tasks() == []


@virtual
async def test_closing_one_subscription_leaves_the_others(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    leaving, staying = _Inbox(), _Inbox()
    subscription = bus.subscribe((), leaving, name="leaving")
    bus.subscribe((), staying, name="staying")
    (consumer,) = [weakref.ref(t) for t in asyncio.all_tasks() if t.get_name() == "bus.leaving"]

    bus.publish(_record(1))
    await subscription.aclose()  # 아직 처리하지 않은 신호는 버린다
    bus.publish(_record(2))
    await clock.sleep(1)

    assert leaving.ids == []
    assert staying.ids == [1, 2]
    assert _bus_tasks() == ["bus.staying"]
    del subscription
    gc.collect()
    assert consumer() is None  # 끝난 구독이 버스에 쌓이지 않는다
    await bus.aclose()


@virtual
async def test_old_handle_does_not_close_its_successor(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    inbox = _Inbox()
    old = bus.subscribe((), _Inbox(), name="same")
    await old.aclose()
    bus.subscribe((), inbox, name="same")

    await old.aclose()
    bus.publish(_record(1))
    await clock.sleep(1)
    assert inbox.ids == [1]
    await bus.aclose()


@virtual
async def test_handler_may_close_its_own_subscription(clock: VirtualClock) -> None:
    bus = InProcessEventBus()
    received: list[int] = []

    async def once(record: EventRecord) -> None:
        received.append(record.id)
        await subscription.aclose()

    subscription = bus.subscribe((), once, name="once")
    bus.publish(_record(1))
    bus.publish(_record(2))
    await clock.sleep(1)

    assert received == [1]
    assert bus.stats() == ()
    assert _bus_tasks() == []


def _swallow() -> None:
    """취소를 못 본 체한다."""


def _uncancel() -> None:
    task = asyncio.current_task()
    assert task is not None
    task.uncancel()


def _fail() -> None:
    raise RuntimeError("정리하다 실패했다")


@virtual
@pytest.mark.parametrize(("reaction", "errors"), [(_swallow, 0), (_uncancel, 0), (_fail, 1)])
async def test_handler_cannot_outlive_a_stop(
    clock: VirtualClock,
    log_records: list[logging.LogRecord],
    reaction: Callable[[], None],
    errors: int,
) -> None:
    bus = InProcessEventBus()
    received: list[int] = []

    async def stubborn(record: EventRecord) -> None:
        received.append(record.id)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            reaction()

    bus.subscribe((), stubborn, name="stubborn")
    bus.publish(_record(1))
    bus.publish(_record(2))
    await clock.sleep(1)
    await clock.wait_for(bus.aclose(), 5)

    assert received == [1]  # 닫은 뒤에는 기다리던 신호를 처리하지 않는다
    assert _bus_tasks() == []
    assert len(_logged(log_records, "bus_handler_failed")) == errors


@virtual
async def test_consumer_ends_when_only_its_task_is_cancelled(
    clock: VirtualClock, log_records: list[logging.LogRecord]
) -> None:
    """버스를 닫지 못하고 끝나는 길에서는 루프가 남은 태스크를 취소하고 끝나기를 기다린다."""
    bus = InProcessEventBus()
    blocked = _Blocked()
    blocked.cleanup.set()
    bus.subscribe((), blocked, name="left")
    bus.publish(_record(1))
    bus.publish(_record(2))
    await clock.sleep(1)

    (consumer,) = [task for task in asyncio.all_tasks() if task.get_name() == "bus.left"]
    consumer.cancel()
    await clock.sleep(1)

    assert consumer.cancelled()
    assert blocked.started == [1]
    assert _logged(log_records, "bus_handler_failed") == []
    await bus.aclose()


@virtual
async def test_closing_past_a_deadline(clock: VirtualClock) -> None:
    """종료 순서는 버스를 닫는 데 기한을 건다. 기한이 지나도 처리기의 정리는 끊기지 않는다."""
    bus = InProcessEventBus()
    first, second = _Blocked(), _Blocked()
    bus.subscribe((), first, name="first")
    bus.subscribe((), second, name="second")
    bus.publish(_record(1))
    await clock.sleep(1)

    with pytest.raises(TimeoutError):
        await clock.wait_for(bus.aclose(), 5)
    assert (first.cancels, second.cancels) == (1, 1)  # 앞의 정리가 늦어도 뒤의 것까지 멈춰 놓았다
    assert _bus_tasks() == ["bus.first", "bus.second"]
    with pytest.raises(ContractError):
        bus.subscribe((), _Inbox(), name="late")

    first.cleanup.set()
    with pytest.raises(TimeoutError):  # 하나라도 남아 있으면 기다린다
        await clock.wait_for(bus.aclose(), 5)
    assert _bus_tasks() == ["bus.second"]

    second.cleanup.set()
    await bus.aclose()
    assert _bus_tasks() == []
    assert (first.cancels, second.cancels) == (1, 1)


# --------------------------------------------------------------------------- 배선 순서


def test_subscribing_before_the_loop_runs() -> None:
    """조립 루트는 `asyncio.run` 앞에서 구독을 건다. 소비 태스크는 첫 발행에서 뜬다."""
    who: contextvars.ContextVar[str] = contextvars.ContextVar("who", default="배선")
    seen: list[tuple[int, str]] = []

    async def handler(record: EventRecord) -> None:
        seen.append((record.id, who.get()))

    bus = InProcessEventBus()
    bus.subscribe(("order",), handler, name="early")

    @virtual
    async def run(clock: VirtualClock) -> None:
        assert _bus_tasks() == []
        who.set("발행한 쪽")
        bus.publish(_record(1))
        await clock.sleep(1)
        bus.publish(_record(2))
        await clock.sleep(1)
        assert _bus_tasks() == ["bus.early"]
        await bus.aclose()

    run()
    # 발행한 쪽의 문맥(로그의 order_id 등)이 구독자에게 묻지 않는다.
    assert seen == [(1, "배선"), (2, "배선")]


def test_closing_a_bus_that_never_ran() -> None:
    bus = InProcessEventBus()
    early = bus.subscribe((), _Inbox(), name="early")
    bus.subscribe((), _Inbox(), name="other")

    @virtual
    async def run() -> None:
        await early.aclose()
        assert [stats.name for stats in bus.stats()] == ["other"]
        await bus.aclose()
        assert bus.stats() == ()

    run()

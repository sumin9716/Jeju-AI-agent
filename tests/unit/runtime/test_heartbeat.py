"""`HeartbeatWriter`(ops.md 3.4절). 원장·저장소·이벤트는 커밋된 것만 남기는 기록용 대역이다."""

import asyncio
import contextlib
import heapq
import itertools
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from kiwoom_agent.core.enums import ClockKind, ComponentStatus, ProcessKind, Severity
from kiwoom_agent.core.errors import ContractError, LedgerUnavailableError
from kiwoom_agent.core.events import ComponentStatusChanged, NewEvent
from kiwoom_agent.core.models_ops import Heartbeat
from kiwoom_agent.runtime.heartbeat import ComponentReport, HeartbeatWriter
from kiwoom_agent.runtime.tasks import STABLE_AFTER_S, Supervisor

BUSINESS_START = datetime(2026, 1, 5, tzinfo=UTC)
WALL_START = datetime(2026, 3, 2, 1, 2, 3, tzinfo=UTC)

STARTING, OK, DEGRADED, DOWN, STOPPING, STOPPED, DISABLED = ComponentStatus


# --------------------------------------------------------------------------- 도구


async def _settle(turns: int = 25) -> None:
    for _ in range(turns):
        await asyncio.sleep(0)


class _ManualClock:
    """`Clock`이자 `WallClock`. `advance`가 기다리는 쪽을 시간 순서대로 깨운다."""

    def __init__(self, start: datetime = BUSINESS_START) -> None:
        self._start = start
        self._t = 0.0
        self._timers: list[tuple[float, int, asyncio.Future[None]]] = []
        self._order = itertools.count()

    def now(self) -> datetime:
        return self._start + timedelta(seconds=self._t)

    def monotonic(self) -> float:
        return self._t

    wall_now = now
    wall_monotonic = monotonic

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
    def random(self) -> float:
        return 0.5

    def uniform(self, low: float, high: float) -> float:
        return 1.0


class _Tx:
    now = BUSINESS_START
    wall = WALL_START

    def __init__(self) -> None:
        self.rows: list[Heartbeat] = []
        self.events: list[NewEvent] = []
        self.hooks: list[Callable[[], None]] = []

    def after_commit(self, hook: Callable[[], None]) -> None:
        self.hooks.append(hook)


class _Ledger:
    """`DatabasePort`, `HeartbeatRepo`, `EventPublisher`를 겸한다. 롤백된 것은 남지 않는다."""

    def __init__(self) -> None:
        self.commits: list[_Tx] = []
        self.options: list[tuple[bool, bool]] = []
        self.busy = 0  # 다음 쓰기에서 처음부터 다시 실행하는 횟수
        self.fault: Exception | None = None
        self.reject_events = False

    async def write(
        self,
        fn: Callable[[_Tx], Awaitable[Any]],
        *,
        durable: bool = False,
        critical: bool = False,
    ) -> Any:
        self.options.append((durable, critical))
        for _ in range(self.busy):
            await fn(_Tx())
        tx = _Tx()
        result = await fn(tx)
        if self.fault is not None:
            raise self.fault  # 커밋이 실패했다
        self.commits.append(tx)
        for hook in tx.hooks:
            hook()
        return result

    async def beat(self, tx: _Tx, heartbeat: Heartbeat) -> None:
        tx.rows.append(heartbeat)

    async def append(self, tx: _Tx, event: NewEvent) -> int:
        if self.reject_events:
            raise ContractError("문구가 잘못됐다")
        tx.events.append(event)
        return len(tx.events)

    @property
    def rows(self) -> dict[str, Heartbeat]:
        """마지막 커밋의 행들."""
        return {row.component: row for row in self.commits[-1].rows}

    def take_events(self) -> list[tuple[str, ComponentStatus, str | None, bool]]:
        """아직 보지 않은 이벤트들: (구성 요소, 상태, detail, notify)."""
        found = []
        for tx in self.commits:
            for event in tx.events:
                assert isinstance(event.payload, ComponentStatusChanged)
                payload = event.payload
                assert event.summary_ko == f"{payload.component} 상태: {payload.status}"
                found.append((payload.component, payload.status, payload.detail, event.notify))
            tx.events = []
        return found


class _Probe:
    """상태를 바꿔 끼울 수 있는 탐침."""

    def __init__(self, status: ComponentStatus = OK, **detail: Any) -> None:
        self.status = status
        self.detail: dict[str, Any] = detail
        self.error: Exception | None = None

    def __call__(self) -> ComponentReport:
        if self.error is not None:
            raise self.error
        return ComponentReport(self.status, self.detail)


class _Bench:
    def __init__(self, *, process: ProcessKind = ProcessKind.TRADER, **options: Any) -> None:
        self.clock = _ManualClock()
        self.pacer = _ManualClock()
        self.wall = _ManualClock(WALL_START)
        self.ledger = _Ledger()
        trader = process is ProcessKind.TRADER
        self.supervisor = Supervisor(self.clock, _Rng(), pacer=self.pacer)
        self.writer = HeartbeatWriter(
            db=self.ledger,
            repo=self.ledger,
            clock=self.clock,
            wall=self.wall,
            process=process,
            instance_id="inst-1",
            interval_s=5,
            pacer=self.pacer,
            events=self.ledger if trader else None,
            supervisor=self.supervisor if trader else None,
            **{"clock_kind": ClockKind.SYSTEM, "clock_speed": None} | options,
        )

    async def beat(self) -> dict[str, Heartbeat]:
        await self.writer.beat_once()
        return self.ledger.rows


async def _forever() -> None:
    await asyncio.Event().wait()


def _events_logged(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str]]:
    return [(record.levelname, getattr(record, "event", "")) for record in caplog.records]


# --------------------------------------------------------------------------- 행


async def test_rows_and_seq() -> None:
    bench = _Bench(
        clock_kind=ClockKind.SCALED, clock_speed=60.0, static_detail={"version": "1", "stage": 0}
    )
    bench.writer.register("broker", _Probe(env="mock"))
    bench.writer.register("trader", _Probe(loop_lag_ms=3))
    await bench.beat()
    await bench.clock.advance(300)
    await bench.wall.advance(5)
    bench.writer.update_detail(stage=9, safe_mode=False)
    rows = await bench.beat()

    assert [len(tx.rows) for tx in bench.ledger.commits] == [2, 2]  # 한 트랜잭션에 전부
    assert bench.ledger.options == [(False, False)] * 2  # 내구성도 critical도 아니다
    assert rows["trader"] == Heartbeat(
        component="trader",
        process=ProcessKind.TRADER,
        instance_id="inst-1",
        status=STARTING,
        seq=2,
        started_at=WALL_START,
        wall_at=WALL_START + timedelta(seconds=5),
        clock_now=BUSINESS_START + timedelta(seconds=300),
        clock_kind=ClockKind.SCALED,
        clock_speed=Decimal("60.0"),
        detail={
            "version": "1",
            "stage": 9,
            "safe_mode": False,
            "loop_lag_ms": 3,
            "tasks": 0,
            "tasks_restarting": [],
        },
    )
    assert (rows["broker"].seq, rows["broker"].status, rows["broker"].detail) == (
        2,
        OK,
        {"env": "mock"},
    )

    bench.writer.register("stream", _Probe(STARTING))  # 늦게 단 탐침은 1부터 센다
    assert (await bench.beat())["stream"].seq == 1


async def test_busy_rerun_counts_and_reports_once() -> None:
    """잠금 경합이면 트랜잭션 함수가 처음부터 다시 돈다. 두 번 센 것이 남으면 안 된다."""
    bench = _Bench()
    probe = _Probe(OK)
    bench.writer.register("broker", probe)
    await bench.beat()
    probe.status = DOWN
    bench.ledger.busy = 3
    rows = await bench.beat()
    assert rows["broker"].seq == 2
    assert bench.ledger.take_events() == [("broker", DOWN, "ok→down", True)]


@pytest.mark.parametrize("broken", [KeyError("비밀 원문"), 1.0], ids=["raises", "float_detail"])
async def test_probe_exception_is_degraded(
    broken: Exception | float, caplog: pytest.LogCaptureFixture
) -> None:
    """1.0을 느슨하게 검증하면 말없이 true로 저장된다. 소수도 탐침의 오류로 드러낸다."""
    bench = _Bench()
    bad, good = _Probe(OK), _Probe(OK)
    if isinstance(broken, Exception):
        bad.error = broken
    else:
        bad.detail = {"clock_skew_s": broken}
    bench.writer.register("broker", bad)
    bench.writer.register("stream", good)
    for _ in range(3):
        rows = await bench.beat()
    name = "KeyError" if bad.error else "ValidationError"
    assert (rows["broker"].status, rows["broker"].detail) == (DEGRADED, {"probe_error": name})
    assert (rows["stream"].status, rows["trader"].status) == (OK, STARTING)
    assert _events_logged(caplog) == [("WARNING", "heartbeat_probe_failed")]  # 되풀이하지 않는다


# --------------------------------------------------------------------------- 프로세스 행


@pytest.mark.parametrize(
    ("given", "observed", "written"),
    [
        (OK, OK, OK),
        (OK, DEGRADED, DEGRADED),
        (OK, DOWN, DEGRADED),  # 이 행을 쓰고 있는 프로세스가 죽어 있을 수는 없다
        (OK, None, DEGRADED),
        (STARTING, DEGRADED, STARTING),
        (STOPPING, None, STOPPING),
        (STOPPED, DOWN, STOPPED),  # 다음 시작은 이 값으로 정상 종료를 알아본다
        (DEGRADED, OK, DEGRADED),
    ],
)
async def test_process_status_is_lowered_only_when_ok(
    given: ComponentStatus, observed: ComponentStatus | None, written: ComponentStatus
) -> None:
    bench = _Bench()
    probe = _Probe(observed or OK)
    probe.error = None if observed else ValueError()
    bench.writer.register("trader", probe)
    bench.writer.set_process_status(given)
    assert (await bench.beat())["trader"].status is written


async def test_each_outage_of_a_probe_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    """행에는 클래스 이름만 남는다. 회복한 뒤의 장애는 같은 종류라도 원인이 다를 수 있다."""
    bench = _Bench()
    broker, trader = _Probe(), _Probe()
    bench.writer.register("broker", broker)
    bench.writer.register("trader", trader)
    for fault in (KeyError("첫째"), None, KeyError("둘째"), None):
        broker.error = trader.error = fault
        for _ in range(3):
            await bench.beat()
    assert _events_logged(caplog) == [("WARNING", "heartbeat_probe_failed")] * 4
    causes = [str(record.exc_info[1]) for record in caplog.records if record.exc_info]
    assert causes == ["'첫째'"] * 2 + ["'둘째'"] * 2

    # 프로세스 행은 `update_detail`의 값도 검사한다. 탐침의 성공이 이쪽의 실패를 지우지 않는다.
    caplog.clear()
    fraction: Any = 1.5
    bench.writer.update_detail(skew=fraction)
    for _ in range(3):
        await bench.beat()
    assert [record.getMessage() for record in caplog.records] == [
        "heartbeat 탐침이 실패했다: trader.detail"
    ]


async def test_lifecycle_statuses_are_silent_and_the_rest_are_not() -> None:
    bench = _Bench()
    await bench.beat()
    for status in (OK, DEGRADED, OK, DOWN, OK, STOPPING, STOPPED, STARTING):
        bench.writer.set_process_status(status)
        await bench.beat()
    assert bench.ledger.take_events() == [
        ("trader", OK, "starting→ok", False),
        ("trader", DEGRADED, "ok→degraded", False),
        ("trader", OK, "degraded→ok", False),
        ("trader", DOWN, "ok→down", True),
        ("trader", OK, "down→ok", True),
    ]


async def test_every_announcement_is_sent_once() -> None:
    bench = _Bench()
    bench.writer.set_process_status(DEGRADED)
    await bench.beat()
    bench.writer.set_process_status(DEGRADED, notify=True, reason="이미 그 상태다")
    bench.writer.set_process_status(OK, notify=True, reason="한 주기 안에 두 번째다")
    await bench.beat()
    await bench.beat()
    assert bench.ledger.take_events() == [
        ("trader", DEGRADED, "이미 그 상태다", True),
        ("trader", OK, "한 주기 안에 두 번째다", True),
    ]


async def test_announced_transition_is_one_event_with_the_reason() -> None:
    bench = _Bench()
    await bench.beat()
    bench.writer.set_process_status(DEGRADED, notify=True, reason="startup_timeout" + "x" * 300)
    await bench.beat()
    ((component, status, detail, notify),) = bench.ledger.take_events()
    assert (component, status, notify) == ("trader", DEGRADED, True)
    assert detail is not None
    assert detail.startswith("startup_timeoutx")
    assert len(detail) == 200


# --------------------------------------------------------------------------- 전이 이벤트


@pytest.mark.parametrize(
    ("statuses", "events"),
    [
        ([DOWN], []),  # 첫 기록은 전이가 아니다
        ([OK, OK], []),
        ([OK, DOWN, DOWN], [(DOWN, "ok→down", True)]),
        ([DOWN, OK], [(OK, "down→ok", True)]),
        ([OK, DEGRADED, OK], [(DEGRADED, "ok→degraded", False), (OK, "degraded→ok", False)]),
        # 스트림은 DOWN → DEGRADED(연결 중) → OK로 돌아온다. DOWN을 알렸으니 회복도 알린다.
        (
            [OK, DOWN, DEGRADED, OK, DEGRADED, OK],
            [
                (DOWN, "ok→down", True),
                (DEGRADED, "down→degraded", False),
                (OK, "degraded→ok", True),
                (DEGRADED, "ok→degraded", False),
                (OK, "degraded→ok", False),
            ],
        ),
        (
            [OK, STOPPING, STOPPED],
            [(STOPPING, "ok→stopping", False), (STOPPED, "stopping→stopped", False)],
        ),
        ([DISABLED, OK], [(OK, "disabled→ok", False)]),
    ],
)
async def test_status_transition_emits_event(
    statuses: list[ComponentStatus], events: list[tuple[ComponentStatus, str, bool]]
) -> None:
    bench = _Bench()
    probe = _Probe()
    bench.writer.register("stream", probe)
    for status in statuses:
        probe.status = status
        await bench.beat()
    assert bench.ledger.take_events() == [("stream", *event) for event in events]


async def test_bad_news_that_is_told_is_a_warning() -> None:
    """대시보드는 경고부터 띄운다. 알림에는 나가는데 화면에는 안 보이는 일이 없어야 한다."""
    bench = _Bench()
    probe = _Probe(OK)
    bench.writer.register("broker", probe)
    await bench.beat()
    for status in (DEGRADED, DOWN, OK):
        probe.status = status
        await bench.beat()
    bench.writer.set_process_status(DEGRADED, notify=True, reason="startup_timeout")
    await bench.beat()
    events = [event for tx in bench.ledger.commits for event in tx.events]
    assert [(event.subject, event.severity) for event in events] == [
        ("broker", None),  # DEGRADED는 알리지 않는다. 카탈로그의 기본값(INFO)이다
        ("broker", Severity.WARNING),
        ("broker", None),
        ("trader", Severity.WARNING),
    ]


async def test_task_death_and_recovery() -> None:
    bench = _Bench()
    bench.writer.set_process_status(OK)
    failures = iter([ValueError("비밀 원문"), OSError()])

    async def loop() -> None:
        for error in failures:
            raise error
        await _forever()

    bench.supervisor.spawn("agent.loop", loop)
    bench.supervisor.spawn("stream.loop", _forever)
    job = bench.supervisor.launch("scheduler.job:1", _forever())
    await _settle()
    rows = await bench.beat()
    assert bench.ledger.take_events() == [("agent.loop", DEGRADED, "restarting: ValueError", False)]
    assert rows["trader"].status is DEGRADED
    assert rows["trader"].detail == {"tasks": 3, "tasks_restarting": ["agent.loop"]}

    await bench.clock.advance(1 + 2)  # 두 번째 죽음을 지나 세 번째로 떴다
    await bench.beat()
    assert bench.ledger.take_events() == [("agent.loop", DEGRADED, "restarting: OSError", False)]

    # 다시 떴다고 곧바로 정상은 아니다. 그랬으면 되풀이해 죽는 태스크가 주기마다 알림을 낸다.
    await bench.clock.advance(STABLE_AFTER_S - 1)
    assert (await bench.beat())["trader"].status is DEGRADED
    assert bench.ledger.take_events() == []

    await bench.clock.advance(1)
    rows = await bench.beat()
    assert bench.ledger.take_events() == [
        ("agent.loop", OK, "recovered", False),
        ("trader", OK, "degraded→ok", False),
    ]
    assert rows["trader"].detail["tasks_restarting"] == []

    await bench.supervisor.stop_all(timeout_s=1)
    assert job.cancelled()
    assert (await bench.beat())["trader"].detail["tasks"] == 0
    assert bench.ledger.take_events() == []  # 멈추라고 해서 멈춘 것은 사건이 아니다


async def test_given_up_task_is_down_and_its_recovery_is_told() -> None:
    bench = _Bench()

    async def dies() -> None:
        raise ValueError

    bench.supervisor.spawn("sim.pump", dies, restart=False)
    await _settle()
    await bench.beat()
    assert bench.ledger.take_events() == [("sim.pump", DOWN, "gave_up: ValueError", True)]
    await bench.clock.advance(1000)
    await bench.beat()
    assert bench.ledger.take_events() == []

    bench.supervisor.spawn("sim.pump", _forever)
    await bench.clock.advance(STABLE_AFTER_S)
    await bench.beat()
    await bench.beat()
    assert bench.ledger.take_events() == [("sim.pump", OK, "recovered", True)]
    await bench.supervisor.stop_all(timeout_s=1)


async def test_task_stopped_while_restarting_is_not_restarting_any_more() -> None:
    bench = _Bench()
    bench.writer.set_process_status(OK)

    async def dies() -> None:
        raise ValueError

    for number in range(12):
        bench.supervisor.spawn(f"a.{number}", dies)
    await _settle()
    shown = (await bench.beat())["trader"].detail["tasks_restarting"]
    assert shown == [f"a.{number}" for number in range(10)]  # 열 개까지만 보인다
    await bench.supervisor.stop_all(timeout_s=1)
    row = (await bench.beat())["trader"]
    assert (row.status, row.detail["tasks_restarting"]) == (OK, [])


# --------------------------------------------------------------------------- 실패


async def test_write_failure_does_not_raise(caplog: pytest.LogCaptureFixture) -> None:
    bench = _Bench()
    probe = _Probe(OK)
    bench.writer.register("broker", probe)
    await bench.beat()

    async def dies() -> None:
        raise ValueError

    bench.supervisor.spawn("agent.loop", dies, restart=False)
    await _settle()
    probe.status = DOWN
    bench.writer.set_process_status(DEGRADED, notify=True, reason="startup_timeout")
    bench.ledger.fault = LedgerUnavailableError()
    await bench.writer.beat_once()
    await bench.writer.beat_once()
    assert _events_logged(caplog)[-2:] == [("WARNING", "heartbeat_write_failed")] * 2
    assert len(bench.ledger.commits) == 1

    # 쓰지 못한 동안의 일은 다음에 쓸 수 있을 때 한 번 나온다.
    bench.ledger.fault = None
    rows = await bench.beat()
    assert rows["broker"].seq == 2
    assert sorted(bench.ledger.take_events()) == [
        ("agent.loop", DOWN, "gave_up: ValueError", True),
        ("broker", DOWN, "ok→down", True),
        ("trader", DEGRADED, "startup_timeout", True),
    ]
    await bench.beat()
    assert bench.ledger.take_events() == []


async def test_a_bad_event_never_stops_the_life_signal(caplog: pytest.LogCaptureFixture) -> None:
    """알림 문구 하나가 잘못됐다고 생존 신호가 끊기면, 살아 있는 trader가 죽은 것으로 보인다."""
    bench = _Bench()
    probe = _Probe(OK)
    bench.writer.register("broker", probe)
    await bench.beat()
    probe.status = DOWN
    bench.ledger.reject_events = True
    rows = await bench.beat()
    assert (rows["broker"].seq, rows["broker"].status) == (2, DOWN)
    assert _events_logged(caplog) == [("ERROR", "heartbeat_failed")]
    bench.ledger.reject_events = False
    await bench.beat()
    assert bench.ledger.take_events() == []


async def test_cancellation_is_not_swallowed() -> None:
    bench = _Bench()
    entered = asyncio.Event()

    async def stuck_write(fn: object, **options: object) -> None:
        entered.set()
        await _forever()

    bench.ledger.write = stuck_write
    beating = asyncio.ensure_future(bench.writer.beat_once())
    await entered.wait()
    beating.cancel()
    with pytest.raises(asyncio.CancelledError):
        await beating


# --------------------------------------------------------------------------- api와 주기


async def test_api_mode_writes_no_events() -> None:
    bench = _Bench(process=ProcessKind.API, static_detail={"version": "1"})
    probe = _Probe(OK, sse_connections=2)
    bench.writer.register("api", probe)
    for status in (OK, DOWN, OK, STOPPED):
        bench.writer.set_process_status(status, notify=True, reason="x")
        rows = await bench.beat()
        assert list(rows) == ["api"]
        assert rows["api"].status is status
    assert rows["api"].process is ProcessKind.API
    assert rows["api"].detail == {"version": "1", "sse_connections": 2}
    assert bench.ledger.take_events() == []


async def test_waits_on_pacer_and_wake() -> None:
    bench = _Bench()
    running = asyncio.ensure_future(bench.writer.run())
    try:
        await _settle()
        assert len(bench.ledger.commits) == 1
        await bench.clock.advance(3600)  # 60배속 업무 시계가 한 시간을 가도 더 쓰지 않는다
        assert len(bench.ledger.commits) == 1
        await bench.pacer.advance(4.9)
        assert len(bench.ledger.commits) == 1
        await bench.pacer.advance(0.1)
        assert len(bench.ledger.commits) == 2

        await bench.pacer.advance(2)
        bench.writer.set_process_status(OK)  # 단계 전환은 주기를 기다리지 않는다
        await _settle()
        assert len(bench.ledger.commits) == 3
        assert bench.ledger.rows["trader"].status is OK
        await bench.pacer.advance(4.9)
        assert len(bench.ledger.commits) == 3  # 주기는 마지막 기록부터 다시 센다
        bench.writer.wake()
        bench.writer.wake()
        await _settle()
        assert len(bench.ledger.commits) == 4
    finally:
        running.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await running


async def test_wake_during_a_write_is_not_lost() -> None:
    bench = _Bench()
    real_write = bench.ledger.write

    async def write(fn: Any, **options: Any) -> Any:
        result = await real_write(fn, **options)
        if len(bench.ledger.commits) == 1:
            bench.writer.set_process_status(OK)  # 이미 STARTING으로 커밋된 뒤에 바뀌었다
        return result

    bench.ledger.write = write
    running = asyncio.ensure_future(bench.writer.run())
    await _settle()
    running.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await running
    assert [tx.rows[0].status for tx in bench.ledger.commits] == [STARTING, OK]

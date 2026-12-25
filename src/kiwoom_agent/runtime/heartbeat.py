"""프로세스와 구성 요소의 생존 신호(ops.md 3.4절).

api는 여기서 쓴 행의 `wall_at`으로 trader가 살아 있는지 판단하고, 다음 시작은 마지막 상태로 비정상
종료를 알아낸다. 상태가 바뀌면 같은 트랜잭션에서 `system.component_status` 이벤트를 낸다.

벽시계가 허용된 파일이지만 기다리는 일은 주입된 진행 시계(`pacer`)로만 한다. 이 코드는 실제 타이머를
받지 않는 가상 하루에서도 돈다.
"""

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from functools import partial
from typing import Final

from pydantic import TypeAdapter

from kiwoom_agent.core.clock import Clock, WallClock
from kiwoom_agent.core.enums import ClockKind, ComponentStatus, ProcessKind, Severity
from kiwoom_agent.core.errors import StorageError
from kiwoom_agent.core.events import ComponentStatusChanged, NewEvent
from kiwoom_agent.core.model import JsonObject, JsonPlain
from kiwoom_agent.core.models_ops import Heartbeat
from kiwoom_agent.core.ports_repos import DatabasePort, HeartbeatRepo, Tx
from kiwoom_agent.core.ports_services import EventPublisher
from kiwoom_agent.runtime.tasks import STABLE_AFTER_S, Supervisor, TaskInfo, TaskState

log = logging.getLogger(__name__)

_RESTARTING_SHOWN_MAX: Final = 10
_CHANGES_MAX: Final = 128  # 원장이 오래 막혀도 메모리는 늘지 않는다(오래된 변화부터 버린다)
_TEXT_MAX: Final = 200  # core.model.ShortText

# 프로세스 행의 이 전환은 lifecycle이 `system.trader_*` 이벤트로 알린다.
_LIFECYCLE: Final = frozenset(
    {ComponentStatus.STARTING, ComponentStatus.STOPPING, ComponentStatus.STOPPED}
)
_UNWELL: Final = frozenset({ComponentStatus.DEGRADED, ComponentStatus.DOWN})
_ALIVE: Final = frozenset({TaskState.RUNNING, TaskState.BACKOFF})

_DETAIL: Final[TypeAdapter[JsonObject]] = TypeAdapter(JsonObject)


@dataclass(frozen=True, slots=True)
class ComponentReport:
    """탐침 하나가 본 구성 요소의 지금 상태."""

    status: ComponentStatus
    detail: Mapping[str, JsonPlain] = field(default_factory=dict)


# 동기 함수다. 기다리거나 파일·네트워크를 만지지 않는다. 예외를 내면 그 행은 DEGRADED가 된다.
ComponentProbe = Callable[[], ComponentReport]


@dataclass(slots=True)
class _Seen:
    """마지막으로 커밋된 기록이 본 것. 트랜잭션마다 사본을 고치고, 커밋된 뒤에만 갈아 끼운다."""

    seq: dict[str, int] = field(default_factory=dict)
    status: dict[str, ComponentStatus] = field(default_factory=dict)
    restarting: set[str] = field(default_factory=set)  # 죽은 뒤 아직 자리 잡지 못한 태스크
    down: set[str] = field(default_factory=set)  # DOWN이 된 뒤 아직 OK로 돌아오지 못한 이름

    def copy(self) -> "_Seen":
        return _Seen(dict(self.seq), dict(self.status), set(self.restarting), set(self.down))


class HeartbeatWriter:
    """프로세스 행 하나와 등록된 구성 요소의 행들을 한 트랜잭션으로 쓴다. 루프 스레드에서만 부른다.

    `events`와 `supervisor`는 trader에만 준다. api는 자기 행만 쓰고 이벤트를 내지 않는다. `clock`은
    `supervisor`가 쓰는 것과 같은 업무 시계여야 한다(태스크가 자리 잡았는지를 그 시각으로 잰다).
    """

    def __init__(
        self,
        *,
        db: DatabasePort,
        repo: HeartbeatRepo,
        clock: Clock,
        wall: WallClock,
        process: ProcessKind,
        instance_id: str,
        clock_kind: ClockKind,
        clock_speed: float | None,
        interval_s: float,
        pacer: Clock | None = None,
        events: EventPublisher | None = None,
        supervisor: Supervisor | None = None,
        static_detail: Mapping[str, JsonPlain] | None = None,
    ) -> None:
        self._db = db
        self._repo = repo
        self._clock = clock
        self._wall = wall
        self._process = process
        self._instance_id = instance_id
        self._clock_kind = clock_kind
        self._clock_speed = None if clock_speed is None else Decimal(str(clock_speed))
        self._interval_s = interval_s
        self._pacer = clock if pacer is None else pacer
        self._events = events
        self._supervisor = supervisor
        self._started_at = wall.wall_now()
        self._wake = asyncio.Event()

        self._status = ComponentStatus.STARTING
        self._detail: dict[str, JsonPlain] = dict(static_detail or {})
        self._probes: dict[str, ComponentProbe] = {}
        self._probe_errors: dict[str, str] = {}  # 로그로 남겼고 아직 회복하지 못한 탐침 오류

        self._seen = _Seen()
        # 커밋될 때까지 쥐고 있는다. 쓰기가 실패했다고 태스크의 죽음이 묻히면 안 된다.
        self._changes: deque[TaskInfo] = deque(maxlen=_CHANGES_MAX)
        self._announced: list[tuple[ComponentStatus, str | None]] = []

    # ------------------------------------------------------------------- 알려 주는 쪽

    def register(self, component: str, probe: ComponentProbe) -> None:
        """구성 요소의 탐침을 단다. 같은 이름이면 바꾼다.

        프로세스 이름(`trader`, `api`)으로 달면 새 행이 아니라 프로세스 행의 `detail`에 합쳐진다.
        """
        self._probes[component] = probe

    def set_process_status(
        self, status: ComponentStatus, *, notify: bool = False, reason: str | None = None
    ) -> None:
        """프로세스 행의 상태를 정하고 다음 기록을 앞당긴다.

        `notify=True`면 `reason`을 담은 알림 이벤트를 반드시 낸다(이미 그 상태였더라도).
        """
        self._status = status
        if notify:
            self._announced.append((status, reason))
        self.wake()

    def update_detail(self, **detail: JsonPlain) -> None:
        """프로세스 행의 `detail`에 덧쓴다. 다음 기록에 실린다."""
        self._detail.update(detail)

    def wake(self) -> None:
        """다음 기록을 주기까지 기다리지 않고 지금 하게 한다."""
        self._wake.set()

    # ------------------------------------------------------------------- 쓰는 쪽

    async def run(self) -> None:
        """`interval_s`마다 기록한다. 태스크 `runtime.heartbeat`(essential)."""
        while True:
            self._wake.clear()  # 기록하는 동안 온 깨움은 남아서 곧바로 한 번 더 쓰게 한다
            await self.beat_once()
            with contextlib.suppress(TimeoutError):
                await self._pacer.wait_for(self._wake.wait(), self._interval_s)

    async def beat_once(self) -> None:
        """지금 상태를 한 번 기록한다. 실패해도 예외를 내지 않는다(취소만 그대로 올린다)."""
        for with_events in (True, False) if self._events is not None else (False,):
            try:
                await self._db.write(partial(self._write, with_events=with_events))
            except StorageError as error:
                log.warning(
                    "heartbeat를 쓰지 못했다. 다음 주기에 다시 쓴다",
                    exc_info=error,
                    extra={"event": "heartbeat_write_failed"},
                )
            except Exception as error:
                # 원장 문제가 아니면 이벤트나 알림 문구가 잘못된 것이다. 그것 때문에 생존 신호까지
                # 끊기면 살아 있는 trader가 죽은 것으로 보인다. 이벤트를 버리고 행만 다시 쓴다.
                log.error(
                    "heartbeat 기록이 실패했다",
                    exc_info=error,
                    extra={"event": "heartbeat_failed"},
                )
                continue
            return

    async def _write(self, tx: Tx, *, with_events: bool) -> None:
        """한 트랜잭션. 잠금 경합이면 처음부터 다시 불리므로 기억은 커밋된 뒤에만 바꾼다."""
        seen = self._seen.copy()
        tasks: tuple[TaskInfo, ...] = ()
        if self._supervisor is not None:
            self._changes.extend(self._supervisor.drain_changes())
            tasks = self._supervisor.snapshot()
        changes, announced = tuple(self._changes), tuple(self._announced)

        events = self._task_events(seen, changes, tasks)
        rows = [self._process_row(seen, tasks)]
        events += self._process_events(seen, rows[0].status, announced)
        for component, probe in self._probes.items():
            if component != self._process:
                report = self._ask(component, probe)
                rows.append(self._row(seen, component, report))
                events += _transition(seen, component, report.status)

        for row in rows:
            await self._repo.beat(tx, row)
        if self._events is not None and with_events:
            for event in events:
                await self._events.append(tx, event)

        def committed() -> None:
            self._seen = seen
            for _ in changes:
                self._changes.popleft()
            del self._announced[: len(announced)]

        tx.after_commit(committed)

    def _process_row(self, seen: _Seen, tasks: Sequence[TaskInfo]) -> Heartbeat:
        own = ComponentReport(ComponentStatus.OK, self._detail)
        # 탐침과 다른 이름으로 묻는다. 같으면 이쪽의 성공이 탐침의 실패를 회복한 것으로 만든다.
        reports = [self._ask(f"{self._process}.detail", lambda: own)]
        if probe := self._probes.get(self._process):
            reports.append(self._ask(self._process, probe))
        detail = {key: value for report in reports for key, value in report.detail.items()}
        unwell = any(report.status in _UNWELL for report in reports)
        if self._supervisor is not None:
            restarting = [info.name for info in tasks if info.name in seen.restarting]
            unwell = unwell or bool(restarting)
            detail["tasks"] = sum(info.state in _ALIVE for info in tasks)
            detail["tasks_restarting"] = [*restarting[:_RESTARTING_SHOWN_MAX]]
        # 시작·종료 단계는 lifecycle만 안다. 관측한 것은 정상일 때만 상태를 낮춘다.
        status = self._status
        if status is ComponentStatus.OK and unwell:
            status = ComponentStatus.DEGRADED
        return self._row(seen, self._process, ComponentReport(status, detail))

    def _row(self, seen: _Seen, component: str, report: ComponentReport) -> Heartbeat:
        seen.seq[component] = seen.seq.get(component, 0) + 1
        return Heartbeat(
            component=component,
            process=self._process,
            instance_id=self._instance_id,
            status=report.status,
            seq=seen.seq[component],
            started_at=self._started_at,
            wall_at=self._wall.wall_now(),
            clock_now=self._clock.now(),
            clock_kind=self._clock_kind,
            clock_speed=self._clock_speed,
            detail=dict(report.detail),
        )

    def _ask(self, component: str, probe: ComponentProbe) -> ComponentReport:
        """탐침을 부른다. 예외를 내거나 JSON-plain이 아닌 값(소수 등)을 주면 DEGRADED로 바꾼다."""
        try:
            report = probe()
            # 느슨하게 검증하면 1.0이 말없이 true로 바뀌어 저장된다.
            detail = _DETAIL.validate_python(dict(report.detail), strict=True)
        except Exception as error:
            name = type(error).__name__
            if self._probe_errors.get(component) != name:
                self._probe_errors[component] = name
                log.warning(
                    "heartbeat 탐침이 실패했다: %s",
                    component,
                    exc_info=error,
                    extra={"event": "heartbeat_probe_failed"},
                )
            return ComponentReport(ComponentStatus.DEGRADED, {"probe_error": name})
        self._probe_errors.pop(component, None)  # 다음 장애는 같은 종류라도 원인이 다를 수 있다
        return ComponentReport(report.status, detail)

    # ------------------------------------------------------------------- 이벤트

    def _task_events(
        self, seen: _Seen, changes: Sequence[TaskInfo], tasks: Sequence[TaskInfo]
    ) -> list[NewEvent]:
        """태스크의 죽음과 회복. 다시 떴다고 곧바로 회복으로 보지 않고 자리 잡기를 기다린다."""
        events: list[NewEvent] = []
        for info in changes:
            if info.state is TaskState.BACKOFF:
                seen.restarting.add(info.name)
                events.append(
                    _event(info.name, ComponentStatus.DEGRADED, f"restarting: {info.last_error}")
                )
            elif info.state is not TaskState.RUNNING:
                seen.restarting.discard(info.name)
                if info.state is TaskState.FAILED:
                    seen.down.add(info.name)
                    detail = f"gave_up: {info.last_error}"
                    events.append(_event(info.name, ComponentStatus.DOWN, detail, notify=True))
        now = self._clock.monotonic()
        for info in tasks:
            if info.name not in seen.restarting and info.name not in seen.down:
                continue
            if info.state is TaskState.RUNNING and now - info.since_mono >= STABLE_AFTER_S:
                told = info.name in seen.down
                seen.restarting.discard(info.name)
                seen.down.discard(info.name)
                events.append(_event(info.name, ComponentStatus.OK, "recovered", notify=told))
        return events

    def _process_events(
        self,
        seen: _Seen,
        status: ComponentStatus,
        announced: Sequence[tuple[ComponentStatus, str | None]],
    ) -> list[NewEvent]:
        events = [_event(self._process, each, reason, notify=True) for each, reason in announced]
        transition = _transition(seen, self._process, status)
        already_said = status in {each for each, _ in announced}
        return events if already_said or status in _LIFECYCLE else events + transition


def _transition(seen: _Seen, component: str, status: ComponentStatus) -> list[NewEvent]:
    """상태를 기억에 적고, 직전 기록과 다르면 이벤트를 만든다(첫 기록은 알릴 전이가 아니다)."""
    before = seen.status.get(component)
    seen.status[component] = status
    # DOWN을 알렸으면 회복도 알린다. 대개 DEGRADED를 거쳐 돌아오므로 직전 상태만 보면 놓친다.
    recovered = status is ComponentStatus.OK and component in seen.down
    if status is ComponentStatus.DOWN:
        seen.down.add(component)
    elif recovered:
        seen.down.discard(component)
    if before is None or before is status:
        return []
    notify = status is ComponentStatus.DOWN or recovered
    return [_event(component, status, f"{before}→{status}", notify=notify)]


def _event(
    component: str, status: ComponentStatus, detail: str | None, *, notify: bool = False
) -> NewEvent:
    # 카탈로그 기본값(INFO)이면 대시보드가 띄워 보이지 않고 일일 보고의 경고 수에도 들지 않는다.
    bad_news = notify and status is not ComponentStatus.OK
    return NewEvent(
        payload=ComponentStatusChanged(
            component=component, status=status, detail=detail and detail[:_TEXT_MAX]
        ),
        summary_ko=f"{component} 상태: {status}"[:_TEXT_MAX],
        subject=component,
        severity=Severity.WARNING if bad_news else None,
        notify=notify,
    )

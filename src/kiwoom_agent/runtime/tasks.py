"""이름 있는 태스크와 그 주인(ops.md 3.3절, 아키텍처 5.7절).

이 저장소에서 `asyncio.create_task`를 부르는 곳은 `start_task` 하나다. 이름 없는 태스크, 예외가
조용히 사라지는 태스크, 종료 때 아무도 기다리지 않는 태스크가 생기지 않게 하려는 것이다.

`Supervisor`는 원장을 모른다. 상태 변화를 메모리에 쌓아 두면 `HeartbeatWriter`가 꺼내
`system.component_status` 이벤트로 바꾼다.
"""

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import partial
from typing import Any, Final, Literal

from kiwoom_agent.core.clock import Clock
from kiwoom_agent.core.ports_services import Rng

log = logging.getLogger(__name__)

BACKOFF_BASE_S: Final = 1.0
BACKOFF_MAX_S: Final = 60.0
BACKOFF_JITTER: Final = (0.8, 1.2)
STABLE_AFTER_S: Final = 60.0  # 이만큼 살아 있었으면 백오프 단계를 0으로
ESSENTIAL_MAX_DEATHS: Final = 5
ESSENTIAL_WINDOW_S: Final = 600.0  # 아키텍처 5.7절: 10분에 5번

# 예외 없이 돌아온 상시 태스크의 `last_error`. 알림 문구가 "restarting: None"이 되지 않게 한다.
EXITED: Final = "TaskExited"

_CHANGES_MAX: Final = 128
# 배수를 먼저 묶는다. 천 번 넘게 죽은 태스크의 2**attempt는 float 범위를 넘어 감독 루프를 죽인다.
_MAX_DOUBLINGS: Final = 16
# 예외를 받을 쪽에게 주는 루프 바퀴 수. `Clock.wait_for` 안에서 `asyncio.wait`로 기다리는 쪽이 가장
# 늦고, 네 바퀴 안에 꺼낸다.
_RETRIEVE_TURNS: Final = 4
# asyncio가 루프 밖으로 그대로 올리는 예외. 이미 프로세스를 끝내는 중이므로 다시 알리지 않는다.
_EXITING: Final = (KeyboardInterrupt, SystemExit)


# --------------------------------------------------------------------------- 태스크 하나


def start_task[T](coro: Coroutine[Any, Any, T], *, name: str) -> asyncio.Task[T]:
    """이름 있는 태스크를 띄운다. 루프는 약한 참조만 가지므로 **호출자가 태스크를 쥐고 있는다.**

    아무도 받지 않은 예외는 WARNING `task_exception_unretrieved`로 남는다(기다리는 쪽이 있으면
    그쪽이 받고 로그는 없다).
    """
    task = asyncio.create_task(coro, name=name)
    # 태스크 자신의 문맥에서 돌려, 태스크가 묶어 둔 로그 문맥(order_id 등)이 이 로그에도 실린다.
    task.add_done_callback(_watch_exception, context=task.get_context())
    return task


def _watch_exception(task: asyncio.Task[Any], turns: int = _RETRIEVE_TURNS) -> None:
    # "예외를 꺼낸 사람이 있는가"를 알려 주는 공개 API가 없어 asyncio가 스스로 쓰는 표시를 읽는다.
    if task.cancelled() or not getattr(task, "_log_traceback", True):
        return
    if turns:
        # 이 콜백은 태스크를 만들 때 등록돼 기다리는 쪽보다 먼저 불린다. 그쪽이 받을 틈을 준다.
        task.get_loop().call_soon(_watch_exception, task, turns - 1)
        return
    error = task.exception()
    if error is not None and not isinstance(error, _EXITING):
        name = task.get_name()
        log.warning(
            "태스크의 예외를 아무도 받지 않았다: %s",
            name,
            exc_info=error,
            extra={"event": "task_exception_unretrieved", "component": _component(name)},
        )


def _component(name: str) -> str:
    """태스크 이름 `<component>.<role>`의 첫 마디. done 콜백에는 현재 태스크가 없어 직접 넣는다."""
    return name.partition(".")[0]


# --------------------------------------------------------------------------- 상태


class TaskState(StrEnum):
    RUNNING = "running"
    BACKOFF = "backoff"  # 죽어서 다시 띄우기를 기다린다
    DONE = "done"  # restart=False인 태스크가 정상으로 끝났다
    STOPPED = "stopped"  # 취소됐다
    FAILED = "failed"  # 다시 띄우지 않는다


@dataclass(frozen=True, slots=True)
class TaskInfo:
    """태스크 하나의 상태. 밖으로 나가는 것은 이 값뿐이다."""

    name: str
    state: TaskState
    restarts: int
    essential: bool
    last_error: str | None  # 예외 클래스 이름만(메시지에는 무엇이 들었을지 모른다)
    since_mono: float  # 이 상태가 된 clock.monotonic()


@dataclass(slots=True, eq=False)
class _Entry:
    name: str
    essential: bool
    since_mono: float
    state: TaskState = TaskState.RUNNING
    restarts: int = 0
    last_error: str | None = None
    task: asyncio.Task[Any] = field(init=False)

    @property
    def alive(self) -> bool:
        return not self.task.done()

    def info(self) -> TaskInfo:
        return TaskInfo(
            name=self.name,
            state=self.state,
            restarts=self.restarts,
            essential=self.essential,
            last_error=self.last_error,
            since_mono=self.since_mono,
        )


# --------------------------------------------------------------------------- 감독자


class Supervisor:
    """장수 태스크(`spawn`)와 일회성 태스크(`launch`)의 주인. 루프 스레드에서만 부른다.

    여기서 만든 태스크는 만든 쪽이 취소돼도 함께 취소되지 않는다(주문 POST가 호출자의 취소와
    무관하게 끝까지 가는 근거다). 멈추는 길은 `stop`과 `stop_all`뿐이다.
    """

    def __init__(
        self,
        clock: Clock,
        rng: Rng,
        *,
        pacer: Clock | None = None,
        on_fatal: Callable[[str], None] | None = None,
    ) -> None:
        """`clock`은 백오프, `pacer`는 멈추기를 기다리는 시간을 잰다(기본은 같은 시계).

        `on_fatal(이름)`은 essential 태스크를 포기할 때 불린다. 조립 루트가 프로세스 종료를 건다.
        """
        self._clock = clock
        self._rng = rng
        self._pacer = clock if pacer is None else pacer
        self._on_fatal = on_fatal
        self._entries: dict[str, _Entry] = {}  # 만든 순서
        self._changes: deque[TaskInfo] = deque(maxlen=_CHANGES_MAX)

    # ------------------------------------------------------------------- 띄우기

    def spawn(
        self,
        name: str,
        factory: Callable[[], Coroutine[Any, Any, None]],
        *,
        restart: bool = True,
        essential: bool = False,
    ) -> None:
        """장수 태스크를 띄운다. 죽으면 백오프 뒤에 `factory()`를 다시 부른다.

        `restart=True`인 태스크는 정상으로 돌아와도 죽은 것으로 본다. `essential=True`인 태스크가
        `ESSENTIAL_WINDOW_S` 안에 `ESSENTIAL_MAX_DEATHS`번 죽거나, 다시 띄울 수 없는데
        (`restart=False`) 죽으면 `on_fatal`을 부른다.

        Raises:
            ValueError: 같은 이름의 태스크가 살아 있다.
        """
        if self.is_alive(name):
            raise ValueError(f"같은 이름의 태스크가 살아 있다: {name}")
        entry = _Entry(name, essential, self._clock.monotonic())
        entry.task = start_task(self._supervise(entry, factory, restart=restart), name=name)
        entry.task.add_done_callback(partial(self._supervision_ended, entry))
        self._register(entry)

    def launch[T](
        self,
        name: str,
        coro: Coroutine[Any, Any, T],
        *,
        on_error: Literal["log", "ignore"] = "log",
    ) -> asyncio.Task[T]:
        """한 번 돌고 끝나는 태스크를 띄운다. 끝날 때까지 여기서 쥐고 있다.

        `on_error="log"`면 예외를 ERROR `task_failed`로 남긴다. 어느 쪽이든 돌려받은 태스크를
        기다리는 쪽에는 예외가 그대로 간다.

        Raises:
            ValueError: 같은 이름의 태스크가 살아 있다.
        """
        if self.is_alive(name):
            coro.close()  # 시작하지 않은 코루틴을 그냥 버리면 "never awaited" 경고가 난다
            raise ValueError(f"같은 이름의 태스크가 살아 있다: {name}")
        entry = _Entry(name, essential=False, since_mono=self._clock.monotonic())
        entry.task = task = start_task(coro, name=name)
        task.add_done_callback(
            partial(self._launch_ended, entry, on_error), context=task.get_context()
        )
        self._register(entry)
        return task

    # ------------------------------------------------------------------- 멈추기

    async def stop(self, name: str, *, timeout_s: float) -> bool:
        """취소하고 `timeout_s`까지 기다린다. 끝났으면 True(모르는 이름과 이미 끝난 이름도 True).

        False면 취소는 전달됐지만 아직 정리 중이다. 그 태스크는 계속 살아 있는 것으로 남는다.
        """
        entry = self._entries.get(name)
        if entry is None or not entry.alive:
            return True
        entry.task.cancel()
        await self._wait([entry], timeout_s)
        return not entry.alive

    async def stop_all(self, *, timeout_s: float, first: Sequence[str] = ()) -> tuple[str, ...]:
        """전부 취소하고 한 번에 기다린 뒤, 제때 끝나지 않은 이름을 돌려준다.

        `first`를 적힌 순서로, 나머지는 만든 순서의 역순으로 취소한다(새 태스크를 만드는 쪽을
        먼저 멈춘다). 멈추는 동안 새로 생긴 태스크도 이어서 취소한다. 부르는 태스크 자신은
        건드리지 않는다.
        """
        deadline = self._pacer.monotonic() + timeout_s
        asked: list[_Entry] = []
        while True:
            for entry in self._stop_order(first):
                if entry not in asked:
                    entry.task.cancel()
                    asked.append(entry)
            left = deadline - self._pacer.monotonic()
            if left <= 0 or not any(entry.alive for entry in asked):
                return tuple(entry.name for entry in asked if entry.alive)
            # 하나가 끝날 때마다 다시 훑는다. 끝나면서 새 태스크를 남기는 태스크가 있다.
            await self._wait(asked, left)

    def _stop_order(self, first: Sequence[str]) -> list[_Entry]:
        me = asyncio.current_task()
        alive = {
            name: entry
            for name, entry in self._entries.items()
            if entry.alive and entry.task is not me
        }
        head = [alive.pop(name) for name in first if name in alive]
        return head + list(reversed(alive.values()))

    async def _wait(self, entries: Sequence[_Entry], timeout_s: float) -> None:
        """하나라도 끝나거나 `timeout_s`가 지날 때까지."""
        pending = [entry.task for entry in entries if entry.alive]
        # 태스크를 `wait_for`에 바로 넘기지 않는다. 기한이 지난 뒤에도 취소가 끝나기를 무한정
        # 기다리게 되는데, 끝나지 않는 태스크를 알아내는 것이 이 기한의 목적이다.
        with contextlib.suppress(TimeoutError):
            await self._pacer.wait_for(
                asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED), timeout_s
            )

    # ------------------------------------------------------------------- 들여다보기

    def snapshot(self) -> tuple[TaskInfo, ...]:
        """지금 아는 태스크 전부(만든 순서). 끝난 장수 태스크는 남고, 끝난 일회성 태스크는 없다."""
        return tuple(entry.info() for entry in self._entries.values())

    def drain_changes(self) -> tuple[TaskInfo, ...]:
        """지난번 뒤로 쌓인 장수 태스크의 상태 변화를 꺼내고 비운다(최근 128개)."""
        changes = tuple(self._changes)
        self._changes.clear()
        return changes

    def is_alive(self, name: str) -> bool:
        """그 이름의 태스크가 끝나지 않았는가. 다시 띄우기를 기다리는 중도 살아 있는 것이다."""
        entry = self._entries.get(name)
        return entry is not None and entry.alive

    # ------------------------------------------------------------------- 안쪽

    def _register(self, entry: _Entry) -> None:
        self._entries.pop(entry.name, None)  # 끝난 옛 항목의 자리를 물려받으면 만든 순서가 틀어진다
        self._entries[entry.name] = entry

    def _move(self, entry: _Entry, state: TaskState) -> None:
        entry.state = state
        entry.since_mono = self._clock.monotonic()
        self._changes.append(entry.info())

    async def _supervise(
        self,
        entry: _Entry,
        factory: Callable[[], Coroutine[Any, Any, None]],
        *,
        restart: bool,
    ) -> None:
        deaths: deque[float] = deque()
        attempt = 0
        while True:
            self._move(entry, TaskState.RUNNING)
            started = self._clock.monotonic()
            error = await _run_once(entry.name, factory)
            if error is None:
                if not restart:
                    self._move(entry, TaskState.DONE)
                    return
                log.error(
                    "끝나면 안 되는 태스크가 돌아왔다: %s",
                    entry.name,
                    extra={"event": "task_exited"},
                )
            entry.last_error = error or EXITED
            if not restart:
                self._give_up(entry)
                return
            now = self._clock.monotonic()
            attempt = 0 if now - started >= STABLE_AFTER_S else attempt + 1
            entry.restarts += 1
            deaths.append(now)
            while now - deaths[0] > ESSENTIAL_WINDOW_S:
                deaths.popleft()
            if entry.essential and len(deaths) >= ESSENTIAL_MAX_DEATHS:
                log.error(
                    "필수 태스크가 %d번 죽어 포기한다: %s",
                    len(deaths),
                    entry.name,
                    extra={"event": "task_gave_up"},
                )
                self._give_up(entry)
                return
            self._move(entry, TaskState.BACKOFF)
            await self._clock.sleep(_backoff_s(attempt) * self._rng.uniform(*BACKOFF_JITTER))

    def _give_up(self, entry: _Entry) -> None:
        self._move(entry, TaskState.FAILED)
        if entry.essential and self._on_fatal is not None:
            self._on_fatal(entry.name)

    def _supervision_ended(self, entry: _Entry, task: asyncio.Task[Any]) -> None:
        """감독 루프가 스스로 적지 못한 마지막 상태를 적는다: 취소(첫 걸음 전 포함)와 종료 예외."""
        if task.cancelled():
            self._move(entry, TaskState.STOPPED)
        elif entry.state in (TaskState.RUNNING, TaskState.BACKOFF):
            self._move(entry, TaskState.FAILED)

    def _launch_ended(
        self, entry: _Entry, on_error: Literal["log", "ignore"], task: asyncio.Task[Any]
    ) -> None:
        # 끝난 직후 같은 이름으로 다시 띄웠을 수 있다. 새 항목은 지우지 않는다.
        if self._entries.get(entry.name) is entry:
            del self._entries[entry.name]
        if task.cancelled():
            return
        error = task.exception()  # 여기서 꺼냈으므로 `start_task`의 경고는 나지 않는다
        if error is None or on_error == "ignore" or isinstance(error, _EXITING):
            return
        log.error(
            "일회성 태스크가 실패했다: %s",
            entry.name,
            exc_info=error,
            extra={"event": "task_failed", "component": _component(entry.name)},
        )


async def _run_once(name: str, factory: Callable[[], Coroutine[Any, Any, None]]) -> str | None:
    """본체를 한 번 돌린다. 스스로 돌아왔으면 None, 죽었으면 예외 클래스 이름.

    멈추라는 요청을 받은 뒤에는 본체가 어떻게 끝났든 `CancelledError`를 올린다. 정리하다 난 예외나
    취소를 삼킨 본체 때문에, 멈추라고 한 태스크가 다시 뜨는 일을 막는다.
    """
    try:
        await factory()
    except (GeneratorExit, *_EXITING):
        raise
    except BaseException as error:
        if not _stop_requested():
            # 요청이 없었는데 온 CancelledError는 안에서 기다리던 다른 태스크의 취소가 새어 나온
            # 것이다. 취소로 다루면 상시 루프가 알림 없이 영영 멈추므로 죽음으로 센다.
            log.error("태스크가 죽었다: %s", name, exc_info=error, extra={"event": "task_died"})
            return type(error).__name__
        if isinstance(error, asyncio.CancelledError):
            raise
        log.error(
            "멈추던 태스크의 정리가 실패했다: %s",
            name,
            exc_info=error,
            extra={"event": "task_cleanup_failed"},
        )
    if _stop_requested():
        raise asyncio.CancelledError
    return None


def _stop_requested() -> bool:
    task = asyncio.current_task()
    return task is not None and task.cancelling() > 0


def _backoff_s(attempt: int) -> float:
    doublings = min(max(0, attempt - 1), _MAX_DOUBLINGS)
    return min(BACKOFF_MAX_S, BACKOFF_BASE_S * 2.0**doublings)

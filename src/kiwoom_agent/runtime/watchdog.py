"""이벤트 루프가 멈추면 프로세스를 끝낸다(ops.md 3.5절).

Docker는 unhealthy 컨테이너를 다시 띄우지 않는다. 프로세스가 0이 아닌 코드로 스스로 끝나야 재시작
정책이 듣는다. 그래서 루프 밖의 스레드가 루프의 도장을 보다가, 도장이 끊기면 70으로, 종료 절차가
예산을 넘기면 124로 끝낸다.

벽시계와 스레드를 직접 쓰는 것이 허용된 파일이다. 감시 스레드는 `logging`을 쓰지 않는다: 멈춘 루프
스레드가 로그 핸들러의 락을 쥐고 있으면 끝내야 할 쪽도 함께 멈춘다.
"""

import asyncio
import faulthandler
import json
import os
import threading
from collections import deque
from collections.abc import Callable
from typing import Final, NoReturn, Protocol

from kiwoom_agent.core.about import EXIT_HARD_STOP, EXIT_WATCHDOG
from kiwoom_agent.core.clock import WallClock

STAMP_INTERVAL_S: Final = 1.0
CHECK_INTERVAL_S: Final = 5.0
LAG_WINDOW_S: Final = 30.0

_JOIN_TIMEOUT_S: Final = 1.0


class WatchdogLike(Protocol):
    """감시자. 가상 시계에서는 `NullWatchdog`이 자리를 채운다."""

    def start(self, loop: asyncio.AbstractEventLoop) -> None: ...

    async def run_stamp_loop(self) -> None:
        """감시받는 쪽의 일: 루프가 살아 있다는 도장을 찍는다. 태스크 `runtime.watchdog_stamp`."""
        ...

    def loop_lag_ms(self) -> int:
        """최근 `LAG_WINDOW_S`초 동안 루프가 예정보다 늦게 깨어난 최댓값."""
        ...

    def arm_hard_stop(self, budget_s: float) -> None:
        """`budget_s`초 안에 끝나지 않으면 강제로 끝낸다. 두 번 걸면 더 이른 기한이 남는다."""
        ...

    def disarm(self) -> None: ...

    def exit_now(self, code: int, reason: str) -> NoReturn:
        """원인을 stderr에 남기고 지금 끝낸다. 정리 절차를 밟지 않는다."""
        ...

    def stop(self) -> None: ...


class Watchdog:
    def __init__(
        self,
        wall: WallClock,
        *,
        stall_s: float,
        check_interval_s: float = CHECK_INTERVAL_S,
        exit_fn: Callable[[int], NoReturn] = os._exit,
        stderr_fd: int = 2,
    ) -> None:
        self._wall = wall
        self._stall_s = stall_s
        self._check_interval_s = check_interval_s
        self._exit_fn = exit_fn
        self._stderr_fd = stderr_fd
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._last_stamp: float | None = None  # None = 감시하지 않는 중
        self._deadline: float | None = None
        self._lags: deque[tuple[float, float]] = deque()  # (잰 시각, 늦은 초)

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        """감시 스레드를 띄운다. 이미 떠 있으면 아무것도 하지 않는다.

        `loop`는 도장 루프가 돌 루프를 호출하는 쪽에서 밝히는 자리다. 스레드는 루프를 만지지 않는다.
        """
        if self._thread is not None:
            return
        self._last_stamp = self._wall.wall_monotonic()  # 첫 도장이 찍히기 전의 기준
        self._stopping = threading.Event()
        self._thread = threading.Thread(
            target=self._watch, args=(self._stopping,), name="watchdog", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """감시를 끝낸다. 두 번 불러도 된다."""
        self._last_stamp = None
        self._stopping.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(_JOIN_TIMEOUT_S)

    async def run_stamp_loop(self) -> None:
        self._stamp(late_s=0.0)
        while True:
            due = self._wall.wall_monotonic() + STAMP_INTERVAL_S
            await asyncio.sleep(STAMP_INTERVAL_S)
            self._stamp(late_s=max(0.0, self._wall.wall_monotonic() - due))

    def _stamp(self, *, late_s: float) -> None:
        now = self._wall.wall_monotonic()
        if self._last_stamp is not None:
            self._last_stamp = now
        self._lags.append((now, late_s))
        self._forget_old_lags(now)

    def loop_lag_ms(self) -> int:
        self._forget_old_lags(self._wall.wall_monotonic())
        return round(max((late_s for _, late_s in self._lags), default=0.0) * 1000)

    def _forget_old_lags(self, now: float) -> None:
        while self._lags and now - self._lags[0][0] > LAG_WINDOW_S:
            self._lags.popleft()

    def arm_hard_stop(self, budget_s: float) -> None:
        deadline = self._wall.wall_monotonic() + budget_s
        self._deadline = deadline if self._deadline is None else min(self._deadline, deadline)

    def disarm(self) -> None:
        self._deadline = None

    def check_once(self, now_mono: float) -> int | None:
        """지금 끝내야 하면 종료 코드(124가 70보다 먼저), 아니면 None."""
        last_stamp, deadline = self._last_stamp, self._deadline
        if last_stamp is None:
            return None
        if deadline is not None and now_mono >= deadline:
            return EXIT_HARD_STOP
        if now_mono - last_stamp > self._stall_s:
            return EXIT_WATCHDOG
        return None

    def exit_now(self, code: int, reason: str) -> NoReturn:
        # 끝나는 것이 먼저다. stderr가 닫혔거나 가득 차 원인을 남기지 못해도 끝낸다.
        try:
            self._report(code, reason)
        finally:
            self._exit_fn(code)

    def _watch(self, stopping: threading.Event) -> None:
        while not stopping.wait(self._check_interval_s):
            code = self.check_once(self._wall.wall_monotonic())
            if code is not None:
                break
        else:
            return
        self.exit_now(code, "hard_stop" if code == EXIT_HARD_STOP else "loop_stall")

    def _report(self, code: int, reason: str) -> None:
        last_stamp = self._last_stamp
        stalled_s = None if last_stamp is None else self._wall.wall_monotonic() - last_stamp
        line = json.dumps(
            {
                "event": "watchdog_exit",
                "code": code,
                "reason": reason,
                "stalled_s": None if stalled_s is None else round(stalled_s, 1),
            }
        )
        # 로그를 받는 쪽이 밀려 파이프가 가득 찬 것이 루프가 멈춘 원인일 수 있다. 그때 여기서
        # 기다리면 영영 끝나지 못하므로, 들어가는 만큼만 쓴다.
        fd = self._stderr_fd
        blocking = os.get_blocking(fd)
        os.set_blocking(fd, False)
        try:
            os.write(fd, f"{line}\n".encode())
            faulthandler.dump_traceback(file=fd, all_threads=True)
        finally:
            os.set_blocking(fd, blocking)


class NullWatchdog:
    """스레드도 타이머도 없는 감시자. 가상 시간은 실제 시간과 무관하게 흘러 정체를 잴 수 없다."""

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        pass

    async def run_stamp_loop(self) -> None:
        await asyncio.Event().wait()  # 취소될 때까지

    def loop_lag_ms(self) -> int:
        return 0

    def arm_hard_stop(self, budget_s: float) -> None:
        pass

    def disarm(self) -> None:
        pass

    def exit_now(self, code: int, reason: str) -> NoReturn:
        raise SystemExit(code)

    def stop(self) -> None:
        pass

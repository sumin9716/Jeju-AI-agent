"""프로필마다 하나뿐인 trader를 지키는 파일 락(ops.md 3.6절).

진실은 파일이 있느냐가 아니라 커널의 `flock`이다. 그래서 파일은 지우지 않고, 프로세스가 어떻게
죽든 락은 풀린다. `flock`은 열린 파일마다 따로라 같은 프로세스의 두 번째 `ProcessLock`도 실패한다.

동기 함수다. 메타데이터 시스템 호출뿐이라 이벤트 루프에서 그대로 부른다. 데이터 디렉터리는 로컬
볼륨이어야 한다(NFS는 지원하지 않는다).
"""

import fcntl
import logging
import os
from pathlib import Path
from typing import ClassVar, Final, Self

from kiwoom_agent.core.about import EXIT_LOCKED
from kiwoom_agent.core.errors import AgentError

log = logging.getLogger(__name__)

_PID_TEXT_MAX: Final = 32


class LockHeldError(AgentError):
    """다른 프로세스(또는 이 프로세스의 다른 앱)가 같은 프로필을 쓰고 있다. 종료 코드 75."""

    code = "lock_held"
    default_message_ko = "같은 프로필의 trader가 이미 실행 중입니다."
    exit_code: ClassVar[int] = EXIT_LOCKED

    def __init__(
        self, safe_message_ko: str | None = None, *, holder_pid: int | None = None
    ) -> None:
        self.holder_pid = holder_pid  # 락 파일에 적힌 값. 읽지 못했으면 None
        if safe_message_ko is None and holder_pid is not None:
            safe_message_ko = f"같은 프로필의 trader가 이미 실행 중입니다(pid {holder_pid})."
        super().__init__(safe_message_ko)


class ProcessLock:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self) -> None:
        """락을 쥔다. 이미 쥐고 있으면 아무것도 하지 않는다.

        Raises:
            LockHeldError: 다른 쪽이 쥐고 있다.
        """
        if self._fd is not None:
            return
        # 첫 설치의 `migrate`는 락을 쥔 다음에 프로필 디렉터리를 만든다. 그때는 아직 없다.
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self._path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = _read_pid(fd)
            os.close(fd)
            raise LockHeldError(holder_pid=holder) from None
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd
        try:
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()}\n".encode())
        except OSError as error:
            # pid는 사람에게 보여 주는 값이고 락은 이미 쥐었다. 디스크가 찼다고 막지 않는다.
            log.warning(
                "락 파일에 pid를 적지 못했다: %s",
                type(error).__name__,
                extra={"event": "lock_pid_not_written"},
            )

    def release(self) -> None:
        """락을 놓는다. 두 번 불러도 된다."""
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def __enter__(self) -> Self:
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def lock_holder(path: Path) -> int | None:
    """락을 쥔 프로세스의 pid(적힌 값을 읽지 못하면 0). 아무도 쥐고 있지 않으면 None.

    잡아 보고 곧바로 놓는다. 공유 락으로 잡으므로 이 함수끼리는 서로를 trader로 잘못 보지 않는다.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return _read_pid(fd) or 0
    finally:
        os.close(fd)  # 잡았다면 여기서 풀린다
    return None


def _read_pid(fd: int) -> int | None:
    try:
        return int(os.pread(fd, _PID_TEXT_MAX, 0))
    except (OSError, ValueError):
        return None

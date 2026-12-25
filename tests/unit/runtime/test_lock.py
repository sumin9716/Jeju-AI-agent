"""프로필 락(ops.md 3.6절). `flock`은 열린 파일마다 따로라 자식 프로세스 없이 충돌을 만든다."""

import errno
import fcntl
import os
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from kiwoom_agent.core.errors import AgentError
from kiwoom_agent.runtime import lock as module
from kiwoom_agent.runtime.lock import LockHeldError, ProcessLock, lock_holder


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "trader.lock"


@pytest.fixture
def held(path: Path) -> Iterator[ProcessLock]:
    with ProcessLock(path) as lock:
        yield lock


def _descriptors() -> int:
    return len(os.listdir("/proc/self/fd"))


def test_second_acquire_fails_75(path: Path, held: ProcessLock) -> None:
    other = ProcessLock(path)
    with pytest.raises(LockHeldError) as caught:
        other.acquire()
    error = caught.value
    assert isinstance(error, AgentError)
    assert (error.exit_code, error.code, error.holder_pid) == (75, "lock_held", os.getpid())
    assert str(os.getpid()) in error.safe_message_ko
    assert (held.held, other.held) == (True, False)

    other.release()  # 쥐지 못한 쪽이 놓아도 쥔 쪽의 락은 그대로다
    assert lock_holder(path) == os.getpid()

    held.release()
    other.acquire()
    assert other.held
    other.release()


def test_failed_acquire_leaks_no_descriptor(path: Path, held: ProcessLock) -> None:
    before = _descriptors()
    for _ in range(5):
        with pytest.raises(LockHeldError):
            ProcessLock(path).acquire()
    assert _descriptors() == before


def test_acquire_again_is_a_no_op(path: Path, held: ProcessLock) -> None:
    held.acquire()
    held.release()
    assert lock_holder(path) is None  # 두 번 쥐었다고 두 번 놓아야 하는 것이 아니다


def test_release_idempotent(path: Path) -> None:
    before = _descriptors()
    lock = ProcessLock(path)
    lock.release()  # 쥔 적이 없어도 된다
    lock.acquire()
    lock.release()
    assert _descriptors() == before
    # 닫은 번호를 다른 파일이 물려받는다. 두 번째 해제가 그것을 닫으면 안 된다.
    with path.open() as reused:
        lock.release()
        assert not lock.held
        assert os.fstat(reused.fileno())
    assert path.exists()  # 지우면 새로 연 쪽과 기다리던 쪽이 서로 다른 파일을 잠근다


def test_context_manager_releases_on_error(path: Path) -> None:
    def fail_inside() -> None:
        with ProcessLock(path) as lock:
            assert lock.held
            raise RuntimeError

    with pytest.raises(RuntimeError):
        fail_inside()
    assert lock_holder(path) is None


def test_lock_holder_pid(path: Path) -> None:
    assert lock_holder(path) is None
    assert not path.exists()  # 물어보기만 했는데 파일이 생기면 안 된다
    with ProcessLock(path):
        assert lock_holder(path) == os.getpid()
        assert lock_holder(path) == os.getpid()  # 물어본다고 풀리지 않는다
        with pytest.raises(LockHeldError):
            ProcessLock(path).acquire()
    assert lock_holder(path) is None
    ProcessLock(path).acquire()  # 물어본 것이 락을 남기지도 않았다


@pytest.mark.parametrize("content", ["", "trader\n", "\x00\xff"])
def test_unreadable_pid(path: Path, held: ProcessLock, content: str) -> None:
    path.write_text(content)
    assert lock_holder(path) == 0
    with pytest.raises(LockHeldError) as caught:
        ProcessLock(path).acquire()
    assert caught.value.holder_pid is None
    assert caught.value.safe_message_ko == LockHeldError.default_message_ko


def test_two_questions_at_once_do_not_see_each_other(path: Path) -> None:
    """CLI와 healthcheck가 동시에 물을 수 있다. 서로를 trader로 보면 없는 trader가 생긴다."""
    path.touch()
    with path.open() as asking:
        fcntl.flock(asking, fcntl.LOCK_SH | fcntl.LOCK_NB)
        assert lock_holder(path) is None


def test_file_is_private_and_holds_only_the_pid(tmp_path: Path) -> None:
    path = tmp_path / "data" / "mock-live" / "trader.lock"  # 첫 설치: 디렉터리가 아직 없다
    with ProcessLock(path):
        assert path.read_text() == f"{os.getpid()}\n"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.write_text("이전 프로세스가 남긴 긴 내용\n" * 10)
    with ProcessLock(path):
        assert path.read_text() == f"{os.getpid()}\n"


def test_full_disk_does_not_block_the_start(
    path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def no_space(fd: int, data: bytes) -> int:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(module.os, "write", no_space)
    with ProcessLock(path) as lock:
        assert lock.held
        assert lock_holder(path) == 0
    assert [vars(record)["event"] for record in caplog.records] == ["lock_pid_not_written"]


def test_other_errors_are_not_lock_held(tmp_path: Path) -> None:
    (tmp_path / "trader.lock").mkdir()
    lock = ProcessLock(tmp_path / "trader.lock")
    with pytest.raises(IsADirectoryError):
        lock.acquire()
    assert not lock.held


def test_unsupported_lock_is_never_taken_for_a_lock(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """파일 시스템이 `flock`을 모른다. 쥔 것으로 치면 trader 둘이 같은 계좌로 주문을 낸다."""

    def unsupported(fd: int, operation: int) -> None:
        raise OSError(errno.ENOLCK, "No locks available")

    before = _descriptors()
    lock = ProcessLock(path)
    with monkeypatch.context() as patched:
        patched.setattr(module.fcntl, "flock", unsupported)
        with pytest.raises(OSError, match="No locks available"):
            lock.acquire()
    assert not lock.held
    assert _descriptors() == before

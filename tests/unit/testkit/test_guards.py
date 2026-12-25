"""`testkit/guards.py`: 모든 테스트에 자동으로 걸리는 안전망을 이 세션에서 직접 겪어 본다.

부품마다의 자세한 규칙과 일부러 새는 테스트는 `tests/unit/guards/test_shared_files.py`에 있다.
단위 테스트 가운데 이 파일만 루프백에 실제 소켓을 연다.
"""

import logging
import os
import re
import socket
import threading
from collections.abc import Callable, Iterator

import pytest

from kiwoom_agent.testkit import guards
from kiwoom_agent.testkit.guards import (
    CANARY,
    LeakCheck,
    LogCheck,
    NetworkBlocked,
    NetworkLog,
    block_network,
    eventually,
)

# RFC 5737의 문서용 주소. 차단이 풀려도 실제 상대가 없다.
OUTSIDE = ("192.0.2.1", 9)

_DEVELOPER_SHELL = {
    "KIWOOM_ENV": "prod",
    "ANTHROPIC_API_KEY": "sk-developer",  # LLM_API_KEY의 별칭
    "ANTHROPIC_CUSTOM_HEADERS": "x-api-key: sk-developer",
    # LangGraph에 딸려 오는 추적 SDK의 이름. 켜져 있으면 그래프의 입출력이 밖으로 나간다.
    "LANGSMITH_TRACING": "true",
    "LANGSMITH_API_KEY": "lsv2-developer",
    "LANGCHAIN_TRACING_V2": "true",
    "HTTPS_PROXY": "http://192.0.2.1:9",
    "https_proxy": "http://192.0.2.1:9",
    "APP_DOTENV": "true",
}


@pytest.fixture(scope="module", autouse=True)
def _developer_shell() -> Iterator[None]:
    """함수 범위인 안전망보다 먼저 돈다. 개발자의 셸에 실제 값이 있던 것과 같다."""
    with pytest.MonkeyPatch.context() as patch:
        for name, value in _DEVELOPER_SHELL.items():
            patch.setenv(name, value)
        yield


def test_the_developers_environment_does_not_reach_a_test() -> None:
    left = {name: os.environ[name] for name in _DEVELOPER_SHELL if name in os.environ}
    assert left == {"APP_DOTENV": "false"}


def test_every_test_is_cut_off_from_the_network(request: pytest.FixtureRequest) -> None:
    log: NetworkLog = request.getfixturevalue("_kia_network")
    with pytest.raises(NetworkBlocked, match=r"192\.0\.2\.1:9"):
        socket.create_connection(OUTSIDE, timeout=1)
    assert log.attempts == ["192.0.2.1:9"]
    log.attempts.clear()  # 비우지 않으면 이 테스트가 실패한다


def test_only_loopback_is_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    log = block_network(monkeypatch)
    with (
        socket.create_server(("127.0.0.1", 0)) as server,
        socket.create_connection(server.getsockname(), timeout=1) as client,
    ):
        accepted, _ = server.accept()
        with accepted:
            client.sendall(b"ping")
            assert accepted.recv(4) == b"ping"
    assert log.attempts == []

    with socket.socket() as sock:
        with pytest.raises(NetworkBlocked):
            sock.connect(OUTSIDE)
        with pytest.raises(NetworkBlocked):
            sock.connect_ex(OUTSIDE)
    with pytest.raises(NetworkBlocked):
        socket.getaddrinfo("api.example.com", 443)
    assert log.attempts == ["192.0.2.1:9", "192.0.2.1:9", "api.example.com:443"]


def _send_datagram(*arguments: object) -> None:
    with socket.socket(type=socket.SOCK_DGRAM) as sock:
        sock.sendto(b"x", *arguments)


@pytest.mark.parametrize(
    ("reach", "target"),
    [
        (lambda: _send_datagram(OUTSIDE), "192.0.2.1:9"),
        (lambda: _send_datagram(0, OUTSIDE), "192.0.2.1:9"),
        (lambda: socket.gethostbyname("api.example.com"), "api.example.com"),
        (lambda: socket.gethostbyname_ex("api.example.com"), "api.example.com"),
        (lambda: socket.gethostbyaddr("192.0.2.1"), "192.0.2.1"),
    ],
    ids=["sendto", "sendto-flags", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"],
)
def test_ways_out_without_a_connection_are_blocked(
    monkeypatch: pytest.MonkeyPatch, reach: Callable[[], object], target: str
) -> None:
    log = block_network(monkeypatch)
    with pytest.raises(NetworkBlocked, match=re.escape(target)):
        reach()
    assert log.attempts == [target]


def test_loopback_works_without_a_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    log = block_network(monkeypatch)
    datagram = {"family": socket.AF_INET, "type": socket.SOCK_DGRAM}
    with socket.socket(**datagram) as receiver, socket.socket(**datagram) as sender:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(1)
        assert sender.sendto(b"one", receiver.getsockname()) == 3
        assert sender.sendto(b"three", 0, receiver.getsockname()) == 5
        assert [receiver.recv(8), receiver.recv(8)] == [b"one", b"three"]
    assert socket.gethostbyname("127.0.0.1") == "127.0.0.1"
    assert log.attempts == []


async def test_eventually_waits_for_the_predicate() -> None:
    seen: list[int] = []

    def third_time() -> bool:
        seen.append(len(seen))
        return len(seen) == 3

    await eventually(third_time, interval_s=0)
    assert seen == [0, 1, 2]


async def test_eventually_gives_up_at_the_deadline() -> None:
    with pytest.raises(AssertionError, match="주문이 오지 않았다"):
        await eventually(lambda: False, timeout_s=0.01, what="주문이 오지 않았다")


def test_leak_check_names_a_thread_that_was_left_running(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guards, "LEAK_JOIN_BUDGET_S", 0.01)
    check = LeakCheck()
    release = threading.Event()
    thread = threading.Thread(target=release.wait, name="left-behind")
    thread.start()
    try:
        assert check.problems() == ["끝나지 않은 스레드: left-behind"]
    finally:
        release.set()
        thread.join()
    assert check.problems() == []


def test_log_check_names_the_setting_but_not_the_value() -> None:
    # 자동 안전망은 이 테스트의 로그도 본다. 로거를 거치지 않고 새 검사에 직접 넣는다.
    check = LogCheck()
    logger = logging.getLogger("kiwoom_agent.broker")
    secret = CANARY["KIWOOM_MOCK_APP_SECRET"]
    for extra in ({"event": "clean"}, {"event": "token_failed", "body": {"secret": secret}}):
        check.handle(
            logger.makeRecord(logger.name, logging.INFO, "", 0, "토큰", (), None, None, extra)
        )
    (problem,) = check.problems()
    assert problem == (
        "로그에 비밀 값: logger=kiwoom_agent.broker event=token_failed 설정=KIWOOM_MOCK_APP_SECRET"
    )

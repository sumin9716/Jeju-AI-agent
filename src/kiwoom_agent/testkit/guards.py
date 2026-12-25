"""모든 테스트에 자동으로 걸리는 안전망의 부품(testing.md 5.5절).

여기 있는 것은 전부 "조용히 새는" 사고를 막는다: 개발자 환경의 실제 키, 실제 브로커로 나가는 연결,
닫지 않은 연결·스레드, 로그에 남은 비밀. 픽스처로 거는 일은 `testkit/pytest_plugin.py`가 한다.

이 모듈의 import가 깨지면 모든 패키지의 테스트가 멈춘다. 표준 라이브러리, `pytest`, `core`만 쓴다.
"""

import inspect
import ipaddress
import logging
import os
import socket
import threading
import traceback
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

import pytest

from kiwoom_agent.core.clock import SystemClock
from kiwoom_agent.core.settings import is_setting_like, setting_aliases

# 설정 이름 → 카나리 값. 로그·원장·API 응답 어디에도 나오면 안 된다(불변식 I13).
CANARY: Final[Mapping[str, str]] = MappingProxyType(
    {
        "KIWOOM_MOCK_APP_KEY": "CANARY-appkey-7f3a9c",
        "KIWOOM_MOCK_APP_SECRET": "CANARY-secret-2b8d1e",
        "ANTHROPIC_API_KEY": "sk-CANARY-llm-9a4c2f",
        "TELEGRAM_BOT_TOKEN": "123456789:CANARY-tg-5e1f0a7c9d",
        "DASHBOARD_SESSION_SECRET": "CANARY-session-0123456789abcdef0123456789abcdef",
        # 설정이 아니라 로그인에 쓰는 평문이다. 해시는 harness가 만든다.
        "DASHBOARD_PASSWORD": "CANARY-password-4d7e",
    }
)

LEAK_JOIN_BUDGET_S: Final = 0.5
SLOW_TX_LIMIT_MS: Final = 1000

# SDK가 스스로 읽는 이름들. 남아 있으면 테스트가 실제 주소나 프록시로 나간다. 뒤의 두 접두사는
# LangGraph에 딸려 오는 추적 SDK의 것이다: 켜져 있으면 그래프의 입출력을 밖으로 보낸다.
_SDK_PREFIXES: Final = ("ANTHROPIC_", "LANGSMITH_", "LANGCHAIN_")
_PROXY_NAMES: Final = frozenset({"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"})

# pytest-timeout의 감시 타이머와 디버거 스레드의 이름. 테스트가 만든 것이 아니다.
_HARNESS_THREAD_PREFIXES: Final = ("pytest_timeout", "pydevd")

_ASYNCIO_LEAK_TEXTS: Final = (
    "Task was destroyed but it is pending",
    "exception was never retrieved",
)
_STANDARD_RECORD_KEYS: Final = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", None, None)).keys() | {"message", "asctime"}
)


# --------------------------------------------------------------------------- 환경


def scrub_environment(monkeypatch: pytest.MonkeyPatch) -> tuple[str, ...]:
    """설정·비밀·프록시로 읽힐 수 있는 환경 변수를 지우고, 지운 이름을 돌려준다.

    `APP_DOTENV`만은 지우지 않고 `false`로 둔다. 없으면 설정 로더가 작업 디렉터리의 `.env`를 읽는데,
    저장소 루트에서 도는 테스트와 그 자식 프로세스에게는 그것이 개발자의 실제 키다.

    값은 돌려주지 않는다(개발자의 실제 키일 수 있다). `TZ`는 검사 명령이 일부러 준 값이라 둔다.
    """
    removed = tuple(
        sorted(name for name in os.environ if _is_unsafe_env(name) and name != "APP_DOTENV")
    )
    for name in removed:
        monkeypatch.delenv(name)
    monkeypatch.setenv("APP_DOTENV", "false")
    return removed


def _is_unsafe_env(name: str) -> bool:
    # 설정 모델은 대소문자를 가리지 않고 읽으므로 여기서도 가리지 않는다.
    upper = name.upper()
    return (
        is_setting_like(upper)
        or upper in setting_aliases()
        or upper.startswith(_SDK_PREFIXES)
        or upper in _PROXY_NAMES
    )


# --------------------------------------------------------------------------- 네트워크


class NetworkBlocked(RuntimeError):
    """테스트가 루프백 밖으로 나가려 했다. `OSError`가 아니라서 재시도 층이 삼키지 못한다."""


@dataclass(slots=True)
class NetworkLog:
    """막은 시도의 기록(`host:port`). 비어 있지 않으면 플러그인이 그 테스트를 실패시킨다."""

    attempts: list[str]


def block_network(monkeypatch: pytest.MonkeyPatch) -> NetworkLog:
    """루프백과 유닉스 소켓만 남기고 이름 풀이와 연결, 연결 없는 전송을 막는다."""
    log = NetworkLog(attempts=[])
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_sendto = socket.socket.sendto
    real_getaddrinfo = socket.getaddrinfo

    def refuse(target: str) -> NetworkBlocked:
        log.attempts.append(target)
        return NetworkBlocked(f"테스트에서 루프백 밖의 네트워크는 막혀 있다: {target}")

    def connect(sock: socket.socket, address: object) -> None:
        if not _is_local_address(sock.family, address):
            raise refuse(_describe(address))
        real_connect(sock, address)  # type: ignore[arg-type]

    def connect_ex(sock: socket.socket, address: object) -> int:
        if not _is_local_address(sock.family, address):
            raise refuse(_describe(address))
        return real_connect_ex(sock, address)  # type: ignore[arg-type]

    def sendto(sock: socket.socket, data: object, *rest: object) -> int:
        # 주소는 언제나 마지막 인자다. 그 앞의 flags는 없어도 된다.
        if rest and not _is_local_address(sock.family, rest[-1]):
            raise refuse(_describe(rest[-1]))
        return real_sendto(sock, data, *rest)  # type: ignore[call-overload, no-any-return]

    def getaddrinfo(host: object, port: object, *args: object, **kwargs: object) -> object:
        # 이름 풀이도 밖으로 나가는 통신이다. host가 None·""이면 모든 인터페이스에 여는 서버다.
        if not _is_loopback_host(host):
            raise refuse(_describe((host, port)))
        return real_getaddrinfo(host, port, *args, **kwargs)  # type: ignore[arg-type]

    def loopback_only(real: Callable[[object], object]) -> Callable[[object], object]:
        def resolve(host: object) -> object:
            if not _is_loopback_host(host):
                raise refuse(_host_text(host) or repr(host))
            return real(host)

        return resolve

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket.socket, "sendto", sendto)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
        monkeypatch.setattr(socket, name, loopback_only(getattr(socket, name)))
    return log


def _is_local_address(family: int, address: object) -> bool:
    if family == socket.AF_UNIX:
        return True
    return isinstance(address, tuple) and bool(address) and _is_loopback_host(address[0])


def _is_loopback_host(host: object) -> bool:
    text = _host_text(host)
    if text.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(text).is_loopback
    except ValueError:
        return False


def _host_text(host: object) -> str:
    if isinstance(host, bytes | bytearray):
        return host.decode("ascii", "backslashreplace")
    return host if isinstance(host, str) else ""


def _describe(address: object) -> str:
    if isinstance(address, tuple) and len(address) >= 2:
        shown = _host_text(address[0]) or repr(address[0])
        return f"{shown}:{address[1]}"
    return repr(address)


# --------------------------------------------------------------------------- 실제 시간 대기


async def eventually(
    pred: Callable[[], bool | Awaitable[bool]],
    *,
    timeout_s: float = 2.0,
    interval_s: float = 0.005,
    what: str = "",
) -> None:
    """`pred`가 참이 될 때까지 실제 시간으로 기다린다. 기한이 지나면 `AssertionError(what)`.

    `tests/integration/`에서만 쓴다. 가상 루프에서는 `RealIoForbidden`이 나는 것이 맞다.
    """
    clock = SystemClock()
    deadline = clock.monotonic() + timeout_s
    while True:
        outcome = pred()
        if inspect.isawaitable(outcome):
            # 술어가 멈춰 있어도 기한은 지킨다. 술어 자신이 낸 TimeoutError는 숨기지 않는다.
            try:
                outcome = await clock.wait_for(outcome, deadline - clock.monotonic())
            except TimeoutError:
                if clock.monotonic() < deadline:
                    raise
                outcome = False
        if outcome:
            return
        if clock.monotonic() >= deadline:
            raise AssertionError(what or f"{timeout_s}초 안에 조건이 참이 되지 않았다")
        await clock.sleep(interval_s)


# --------------------------------------------------------------------------- 누수


class LeakCheck:
    """만든 뒤로 새로 생겨 아직 살아 있는 스레드를 찾는다.

    aiosqlite 연결 하나가 스레드 하나라서, 닫지 않은 연결이 여기서 드러난다(그대로 두면 프로세스가
    끝나지 않는다).
    """

    def __init__(self) -> None:
        # 스레드 이름·ident는 재사용되므로 객체로 기억한다.
        self._before = frozenset(threading.enumerate())

    def problems(self) -> list[str]:
        clock = SystemClock()
        deadline = clock.monotonic() + LEAK_JOIN_BUDGET_S
        found: list[str] = []
        for thread in threading.enumerate():
            if thread in self._before or thread.name.startswith(_HARNESS_THREAD_PREFIXES):
                continue
            # 닫는 중인 스레드에게는 끝날 시간을 준다. 예산은 스레드마다가 아니라 합계다.
            if _still_alive(thread, max(0.0, deadline - clock.monotonic())):
                found.append(f"끝나지 않은 스레드: {thread.name}")
        return found


def _still_alive(thread: threading.Thread, wait_s: float) -> bool:
    try:
        thread.join(wait_s)
    except RuntimeError:
        # threading 모듈 밖에서 만든 스레드의 대역 객체는 join할 수 없다. 목록에 있으면 살아 있다.
        return thread in threading.enumerate()
    return thread.is_alive()


# --------------------------------------------------------------------------- 로그


class LogCheck(logging.Handler):
    """테스트 동안의 로그를 모아, 테스트가 단언하지 않아도 실패여야 하는 것을 찾는다."""

    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)

    def problems(self) -> list[str]:
        return [problem for record in self.records for problem in _record_problems(record)]


def _record_problems(record: logging.LogRecord) -> Iterator[str]:
    event = getattr(record, "event", None)
    message = _message(record)
    written = _everything_in(record, message)
    leaked = [name for name, value in CANARY.items() if value in written]
    if leaked:
        # 값은 물론 메시지도 다시 찍지 않는다. 어디를 고칠지는 로거와 이벤트 이름이면 충분하다.
        shown = event if not any(CANARY[name] in str(event) for name in leaked) else "(비밀 값)"
        yield f"로그에 비밀 값: logger={record.name} event={shown} 설정={', '.join(leaked)}"
    if record.name == "asyncio" and record.levelno >= logging.ERROR:
        for text in _ASYNCIO_LEAK_TEXTS:
            if text in message:
                shown = text if leaked else message.splitlines()[0]
                yield f"떠도는 태스크·버려진 예외: {shown}"
    elapsed_ms = getattr(record, "elapsed_ms", None)
    if (
        event == "db_tx_slow"
        and isinstance(elapsed_ms, int | float)
        and elapsed_ms > SLOW_TX_LIMIT_MS
    ):
        yield f"느린 트랜잭션: logger={record.name} {elapsed_ms} ms > {SLOW_TX_LIMIT_MS} ms"


def _message(record: logging.LogRecord) -> str:
    try:
        return record.getMessage()
    except Exception:
        # 서식과 인자가 어긋난 로그다. 비밀 검사는 args를 따로 보므로 서식 문자열만으로 충분하다.
        return str(record.msg)


def _everything_in(record: logging.LogRecord, message: str) -> str:
    """어떤 서식으로 찍혀도 나올 수 있는 글 전부. 레코드마다 한 번만 만든다."""
    extras = [item for key, item in vars(record).items() if key not in _STANDARD_RECORD_KEYS]
    parts = [message, *(_plain(item) for item in (record.args, *extras))]
    if record.exc_info and record.exc_info[1] is not None:
        # 예외 사슬의 메시지도 로그 한 줄에 그대로 실린다.
        parts.extend(traceback.format_exception(record.exc_info[1]))
    return "\n".join(parts)


def _plain(item: object) -> str:
    """`%r`과 `%s` 어느 쪽으로 찍혀도 잡히도록 둘을 합친다."""
    try:
        return f"{item!r}\n{item!s}"
    except Exception:
        return ""

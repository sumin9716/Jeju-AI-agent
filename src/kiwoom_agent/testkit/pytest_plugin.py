"""모든 테스트가 공유하는 픽스처와 훅(testing.md 5.6절). `tests/conftest.py` 한 줄이 등록한다.

픽스처의 이름과 범위는 동결이다(가드 F7). **모듈 수준에서는 `pytest`, 표준 라이브러리, `core`,
`testkit.guards`만 import한다.** 나머지는 픽스처 함수 안에서 불러온다. 모든 패키지가 같은 작업
트리에서 동시에 일하므로, 여기의 import가 깨지면 전원의 테스트가 멈춘다.
"""

import _thread
import asyncio
import concurrent.futures.thread
import gc
import logging
import sys
import threading
import traceback
import tracemalloc
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, contextmanager
from dataclasses import dataclass
from functools import partial
from importlib import import_module
from itertools import count
from pathlib import Path
from typing import Any, Final
from weakref import WeakKeyDictionary

import pytest

from kiwoom_agent.core.clock import Clock
from kiwoom_agent.core.ids import IdFactory
from kiwoom_agent.core.ports_repos import DatabasePort
from kiwoom_agent.core.ports_services import Rng
from kiwoom_agent.core.settings import ApiSettings, TraderSettings
from kiwoom_agent.testkit.guards import (
    CANARY,
    LeakCheck,
    LogCheck,
    NetworkLog,
    block_network,
    scrub_environment,
)

# --------------------------------------------------------------------------- 계층


@dataclass(frozen=True, slots=True)
class _Layer:
    """테스트 계층 하나의 마커와 한도(testing.md 2.3절)."""

    marker: str
    directory: tuple[str, ...]  # tests/ 기준
    timeout_s: int
    slow_s: float | None  # 호출 구간이 이보다 길면 통과한 테스트도 실패다


# 앞에 있는 것이 이긴다(guards는 unit 안에 있다).
_LAYERS: Final = (
    _Layer("guard", ("unit", "guards"), 30, None),
    _Layer("unit", ("unit",), 10, 2.0),
    _Layer("contract", ("contract",), 20, 5.0),
    _Layer("integration", ("integration",), 30, None),
    _Layer("e2e", ("e2e",), 60, None),
)


def _layer_of(item: pytest.Item) -> _Layer | None:
    try:
        parts = item.path.relative_to(item.config.rootpath / "tests").parts
    except ValueError:
        return None
    return next(
        (layer for layer in _LAYERS if parts[: len(layer.directory)] == layer.directory), None
    )


# `-m`이 고르기 전에 마커가 붙어 있어야 한다.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        layer = _layer_of(item)
        if layer is None:
            continue
        item.add_marker(layer.marker)
        if item.get_closest_marker("timeout") is None:
            item.add_marker(pytest.mark.timeout(layer.timeout_s))


# 바로 앞 테스트가 실패했으면 그 이름이 들어 있다. 다음 테스트의 안전망이 잔해를 치우고 비운다.
_failed: Final[list[str]] = []


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if call.excinfo is not None:
        _failed.append(item.nodeid)
    layer = _layer_of(item)
    if (
        layer is not None
        and layer.slow_s is not None
        and report.when == "call"
        and report.passed
        and report.duration > layer.slow_s
    ):
        report.outcome = "failed"
        report.longrepr = f"slow test: {report.duration:.2f}s > {layer.slow_s:.1f}s"
    return report


# --------------------------------------------------------------------------- 자동 안전망
#
# 순서는 인자로 고정한다: env → network → logs → leaks. 정리는 거꾸로 돌아, 누수 검사가 버려진
# 객체를 회수할 때 나는 로그까지 로그 검사가 본다. 테스트의 `monkeypatch.undo()`가 안전망을 풀지
# 못하도록 각자 자기 MonkeyPatch를 쓴다.


def _fail_on(problems: Sequence[str]) -> None:
    if problems:
        pytest.fail("\n".join(problems), pytrace=False)


@contextmanager
def _collecting() -> Iterator[list[str]]:
    """블록이 놓은 것까지 버려진 객체를 지금 회수하고, 그때 난 경고와 예외를 글로 모은다.

    pytest에게 맡기면 정리 단계가 다른 이유로 실패했을 때 다음 테스트의 실패로 넘어간다.
    """
    found: list[str] = []

    def note(unraisable: "sys.UnraisableHookArgs") -> None:
        # 객체를 담아 두면 되살아나므로 여기서 바로 글로 바꾼다.
        what = traceback.format_exception_only(unraisable.exc_type, unraisable.exc_value)
        made_at = tracemalloc.get_object_traceback(unraisable.object)
        lines = [
            f"버려진 객체: {''.join(what)}",
            *traceback.format_tb(unraisable.exc_traceback),
            "만든 곳:",
            *(made_at.format() if made_at else ["  PYTHONTRACEMALLOC=10으로 돌리면 나온다"]),
        ]
        found.append("\n".join(line.rstrip() for line in lines))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "unraisablehook", note)
        yield found
        gc.collect()


@pytest.fixture(autouse=True)
def _kia_env() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        scrub_environment(patch)
        yield


@pytest.fixture(autouse=True)
def _kia_network(_kia_env: None) -> Iterator[NetworkLog]:
    with pytest.MonkeyPatch.context() as patch:
        log = block_network(patch)
        yield log
    # 재시도 층이 NetworkBlocked를 삼켜도 밖으로 나가려 한 사실은 남는다. 막힘 자체를 시험하는
    # 테스트는 자기 `block_network(monkeypatch)`를 쓰거나 `attempts`를 확인하고 비운다.
    _fail_on([f"막힌 네트워크 시도: {target}" for target in log.attempts])


def _app_would_log(record: logging.LogRecord) -> bool:
    """라이브러리의 INFO는 모으지 않는다. 앱도 남기지 않는다(ops.md 3.2절의 `QUIET_LOGGERS`).

    httpx의 INFO에는 Telegram 토큰이 든 URL이 그대로 있어서 모으면 헛경보가 난다.
    """
    return record.levelno >= logging.WARNING or record.name.startswith("kiwoom_agent")


def _clean_up_after_a_failure() -> None:
    """실패한 앞 테스트가 열어 둔 것을 조용히 치운다.

    그 스택은 pytest가 다음 테스트를 부를 때까지 쥐고 있다(`sys.last_exc` 등). 여기서 치우지 않으면
    이번 테스트가 남의 파일과 연결을 흘린 것이 된다.
    """
    with _collecting():
        for name in ("last_type", "last_value", "last_traceback", "last_exc"):
            if hasattr(sys, name):
                delattr(sys, name)


def _reopen_loggers() -> None:
    """앞 테스트가 끄거나 막아 둔 로거를 되돌린다. 꺼진 로거에 남긴 비밀은 검사가 보지 못한다."""
    logging.disable(logging.NOTSET)
    for logger in list(logging.root.manager.loggerDict.values()):
        if isinstance(logger, logging.Logger):
            logger.disabled, logger.propagate = False, True
            if logger.level != logging.NOTSET:
                logger.setLevel(logging.NOTSET)


@pytest.fixture(autouse=True)
def _kia_logs(_kia_network: NetworkLog) -> Iterator[LogCheck]:
    if _failed:
        _failed.clear()
        _clean_up_after_a_failure()
    _reopen_loggers()
    root = logging.getLogger()
    handlers = list(root.handlers)
    check = LogCheck()
    check.addFilter(_app_would_log)
    root.addHandler(check)
    # 운영 기본값(LOG_LEVEL)과 같다. 파이썬의 기본인 WARNING으로는 INFO에 남긴 비밀을 놓친다.
    root.setLevel(logging.INFO)
    yield check
    # 로깅 설정을 시험한 테스트가 루트 로거와 경고 경로를 바꿔 놓았을 수 있다.
    root.handlers[:] = handlers
    logging.captureWarnings(False)
    _fail_on(check.problems())


_tasks_left: Final = pytest.StashKey[list[str]]()


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(request: pytest.FixtureRequest) -> Generator[None, object, object]:
    value = yield
    if isinstance(value, asyncio.Runner):
        # pytest-asyncio가 이 테스트의 루프를 열었다. 정리는 거꾸로 도니까 이 검사는 async 픽스처가
        # 모두 끝난 뒤, 루프를 닫기 직전에 돈다.
        request.addfinalizer(partial(_note_tasks_left, value.get_loop(), request.node.stash))
    return value


def _note_tasks_left(loop: asyncio.AbstractEventLoop, stash: pytest.Stash) -> None:
    """아직 끝나지 않은 태스크를 적어 둔다. `asyncio.Runner`는 이것을 말없이 취소해 버린다.

    취소했더라도 기다리지 않아 정리를 마치지 못했으면 남은 것이다.
    """
    stash[_tasks_left] = sorted(
        " ".join(
            [
                f"끝나지 않은 태스크: {task.get_name()}",
                getattr(task.get_coro(), "__qualname__", ""),
                *(f"{at.f_code.co_filename}:{at.f_lineno}" for at in task.get_stack(limit=1)),
            ]
        )
        for task in asyncio.all_tasks(loop)
    )


def _start_as_daemon(function: Callable[[], object], **options: Any) -> object:
    """누수가 pytest 프로세스까지 멈추지 않게, 인터프리터가 종료할 때 기다리지 않는 스레드로 만든다.

    닫지 않은 aiosqlite 연결의 스레드는 daemon이 아니라서, 테스트가 실패한 뒤 프로세스가 끝나지
    않는다. `Thread.daemon`은 건드리지 않는다. 거기에 daemon을 빠뜨린 코드가 가려진다.
    """
    return _thread.start_joinable_thread(function, **{**options, "daemon": True})


# 테스트마다 전체 회수를 하면 모듈과 쌓인 보고서까지 매번 훑어 테스트보다 오래 걸린다. 아직 이
# 테스트의 객체가 없을 때 살아 있는 것은 끝까지 남는 것들이므로, 가끔 회수 대상에서 빼 둔다.
_FREEZE_EVERY: Final = 100
_leak_checks: Final = count()


@pytest.fixture(autouse=True)
def _kia_leaks(
    request: pytest.FixtureRequest, _kia_logs: LogCheck, caplog: pytest.LogCaptureFixture
) -> Iterator[None]:
    if next(_leak_checks) % _FREEZE_EVERY == 0:
        gc.collect()
        gc.freeze()
    check = LeakCheck()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(threading, "_start_joinable_thread", _start_as_daemon)
        # concurrent.futures는 daemon 스레드도 종료할 때 기다린다. 기다릴 명단을 따로 둔다.
        patch.setattr(concurrent.futures.thread, "_threads_queues", WeakKeyDictionary())
        yield
        # 버려진 태스크·연결의 경고는 객체가 회수될 때 난다. 지금 회수해야 이 테스트의 실패가 된다.
        # 픽스처 값과 로그 레코드(예외의 스택, 인자)가 쥔 것도 이 테스트가 버린 것이라 먼저 놓는다.
        logged = _kia_logs.problems()
        with _collecting() as dropped:
            _kia_logs.records.clear()  # 놓는 동안 새로 나는 로그는 남아야 하므로 맨 먼저 비운다
            caplog.get_records("setup").clear()
            caplog.get_records("call").clear()
            request.node.funcargs.clear()
        tasks = request.node.stash.get(_tasks_left, [])
        _fail_on([*logged, *tasks, *dropped, *check.problems()])


# --------------------------------------------------------------------------- 값과 팩토리
#
# async 픽스처는 두지 않는다. `@virtual` 테스트는 pytest가 보기에 동기 함수라서 다른 루프에 묶인다.
# 아직 없을 수 있는 testkit 모듈은 import_module로 부른다: 없으면 그 픽스처를 쓴 테스트만 실패한다.


@pytest.fixture
def log_records(_kia_logs: LogCheck) -> list[logging.LogRecord]:
    """이 테스트에서 지금까지 난 로그. 오류 로그 0건 같은 단언에 쓴다."""
    return _kia_logs.records


@pytest.fixture(scope="session")
def canary() -> Mapping[str, str]:
    """설정 이름 → 카나리 비밀 값."""
    return CANARY


@pytest.fixture
def ids() -> IdFactory:
    """순번 id 팩토리. 같은 순서로 부르면 같은 id가 나온다."""
    factory: IdFactory = import_module("kiwoom_agent.testkit.ids").SeqIdFactory()
    return factory


@pytest.fixture
def rng() -> Rng:
    """결정적 난수."""
    source: Rng = import_module("kiwoom_agent.testkit.ids").SeqRng()
    return source


@pytest.fixture(scope="session")
def ledger_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """세션에 한 번만 마이그레이션한 원장 파일. 테스트는 복사본(`ledger_path`)을 쓴다."""
    from kiwoom_agent.testkit.db import template_ledger

    return template_ledger(tmp_path_factory.mktemp("ledger"))


@pytest.fixture
def make_settings(tmp_path: Path) -> Callable[..., TraderSettings]:
    """`make_settings(RISK_MAX_POSITIONS=3)`처럼 이름으로 덮어쓰는 trader 설정."""
    from kiwoom_agent.testkit.db import trader_settings

    return partial(trader_settings, tmp_path)


@pytest.fixture
def make_api_settings(tmp_path: Path) -> Callable[..., ApiSettings]:
    """api 프로세스 설정판 `make_settings`."""
    from kiwoom_agent.testkit.db import api_settings

    return partial(api_settings, tmp_path)


@pytest.fixture
def ledger_path(ledger_template: Path, make_settings: Callable[..., TraderSettings]) -> Path:
    """이 테스트만의 마이그레이션된 원장."""
    from kiwoom_agent.testkit.db import copy_ledger

    return copy_ledger(ledger_template, make_settings()).ledger_path


@pytest.fixture
def open_db(
    ledger_path: Path, make_settings: Callable[..., TraderSettings]
) -> Callable[[Clock], AbstractAsyncContextManager[DatabasePort]]:
    """`async with open_db(clock) as db:`. 원장 파일은 이미 만들어져 있다."""
    from kiwoom_agent.testkit.db import open_database

    return partial(open_database, make_settings())


@pytest.fixture
def sim_trader(
    tmp_path: Path, ledger_template: Path
) -> Callable[..., AbstractAsyncContextManager[Any]]:
    """`async with sim_trader(...) as h:`. 조립 루트 전체와 시뮬레이터(testing.md 7.2절)."""
    harness = import_module("kiwoom_agent.testkit.harness")
    return partial(harness.sim_trader, tmp_path=tmp_path, template=ledger_template)


@pytest.fixture
def asgi_client() -> Callable[..., Any]:
    """소켓 없는 ASGI 클라이언트 `AsgiClient`(testing.md 6.4절)."""
    client: Callable[..., Any] = import_module("kiwoom_agent.testkit.asgi").AsgiClient
    return client

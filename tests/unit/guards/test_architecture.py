"""import 계층 가드(testing.md 3.4.1절, 아키텍처 4.3절).

소스를 실행하지 않고 AST만 읽는다. 그래서 함수 안의 지연 import와 `TYPE_CHECKING` 블록도 센다:
숨긴 의존도 의존이다. 아래 표가 규칙의 전부이고, 예외를 늘리는 일은 아키텍처를 고치는 일이다.
"""

import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

ROOT: Final = Path(__file__).resolve().parents[3]
PKG: Final = "kiwoom_agent"

LAYERS: Final[Mapping[str, int]] = {
    "core": 0,
    "obs": 1,
    "runtime": 1,
    "storage": 1,
    "vtime": 1,
    "market": 1,
    "broker": 2,
    "llm": 2,
    "notify": 2,
    "sim": 2,
    "marketdata": 3,
    "portfolio": 3,
    "risk": 3,
    "control": 3,
    "execution": 4,
    "stops": 4,
    "approval": 4,
    "agent": 4,
    "reporting": 4,
    "scheduler": 5,
    "api": 5,
    "app": 6,
    "testkit": 99,  # 계층 밖. A2와 A3이 따로 다룬다
}
# `from <패키지> import 이름`의 이름은 하위 모듈이다(모든 __init__.py가 0바이트이므로).
SUBPACKAGES: Final = (
    "storage.repos",
    "broker.kiwoom",
    "broker.resilience",
    "broker.starterkit",
)
PACKAGES: Final = frozenset(
    {PKG} | {f"{PKG}.{name}" for name in LAYERS} | {f"{PKG}.{name}" for name in SUBPACKAGES}
)

# A3. 가상 하루가 프로덕션 이미지에서 쓰는 testkit 모듈. pytest가 없는 곳에서도 import돼야 한다.
SHIPPED_TESTKIT: Final = ("testkit/invariants.py", "testkit/ledger_views.py")
SHIPPED_TESTKIT_MAY_IMPORT: Final = (
    "core",
    "sim",
    "reporting.invariants",
    "testkit.invariants",
    "testkit.ledger_views",
)
# A6. app 안에서 따로 좁힌 두 파일
NARROW_APP: Final[Mapping[str, tuple[str, ...]]] = {
    "app/doctor.py": ("core", "obs", "broker", "storage", "reporting.invariants"),
    "app/simday.py": (
        "core",
        "app.trader",
        "sim",
        "vtime",
        "testkit.invariants",
        "storage.migrate",
    ),
}
# A7. 서드파티마다 import할 수 있는 파일
ISOLATED: Final[Mapping[str, tuple[str, ...]]] = {
    "httpx": (
        "broker/kiwoom/http.py",
        "notify/telegram_client.py",
        "llm/openai_compat.py",
        "sim/front_inproc.py",
    ),
    "websockets": ("broker/kiwoom/ws.py", "sim/front_server.py"),
    "anthropic": ("llm/anthropic_model.py",),
    "langgraph": ("agent/graph.py", "agent/runtime.py", "storage/checkpoints.py"),
    "apscheduler": ("scheduler/aps_driver.py",),
    "aiosqlite": (
        "storage/db.py",
        "storage/checkpoints.py",
        "storage/backup.py",
        "vtime/tracked_sqlite.py",
    ),
    "fastapi": ("api/**",),
    "starlette": ("api/**",),
    "uvicorn": ("api/**",),
}
API_NEVER: Final = frozenset({"langgraph", "anthropic", "apscheduler", "websockets"})
# A8. 설치돼 있지 않은 라이브러리. 기억에 기대 쓴 import를 실행 전에 잡는다.
NOT_INSTALLED: Final = frozenset(
    {
        "h2",
        "itsdangerous",
        "multipart",
        "jinja2",
        "orjson",
        "sse_starlette",
        "asgi_lifespan",
        "jwt",
        "bcrypt",
        "sqlalchemy",
        "respx",
        "pytest_httpx",
        "telegram",
        "aiogram",
        "aiohttp",
        "aiolimiter",
        "pandas",
        "numpy",
        "exchange_calendars",
        "holidays",
        "langchain",
        "hypothesis",
        "coverage",
        "xdist",
    }
)
# A9. 이름을 실행 중에 정하는 import가 필요한 자리(킷 로더, CLI)
DYNAMIC_IMPORT: Final = (
    "broker/starterkit/**",
    "llm/kit_model.py",
    "app/cli.py",
    "app/doctor.py",
    "testkit/**",
)


# --------------------------------------------------------------------------- import 읽기


@dataclass(frozen=True, slots=True)
class Import:
    line: int
    target: str | None  # 점으로 이은 절대 이름. None이면 실행해 봐야 안다


def imports_of(tree: ast.Module, module: str, *, is_package: bool) -> Iterator[Import]:
    package = module if is_package else module.rpartition(".")[0]
    loaders = _loader_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield Import(node.lineno, alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = _absolute(package, node.level, node.module or "")
            for alias in node.names:
                target = f"{base}.{alias.name}" if base in PACKAGES else base
                yield Import(node.lineno, target)
        elif isinstance(node, ast.Call) and ast.unparse(node.func) in loaders:
            yield Import(node.lineno, _literal_module(node))


def _absolute(package: str, level: int, module: str) -> str:
    if level == 0:
        return module
    parts = package.split(".")
    base = ".".join(parts[: len(parts) - level + 1])
    return f"{base}.{module}" if module else base


def _loader_names(tree: ast.Module) -> frozenset[str]:
    """이 파일에서 `importlib.import_module`을 부르는 표기들(별칭 포함)과 `__import__`."""
    names = {"__import__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "importlib":
                    names.add(f"{alias.asname or alias.name}.import_module")
                elif alias.name.startswith("importlib.") and alias.asname is None:
                    names.add("importlib.import_module")  # `import importlib.util`도 묶는다
        elif isinstance(node, ast.ImportFrom) and node.module == "importlib":
            names.update(
                alias.asname or alias.name for alias in node.names if alias.name == "import_module"
            )
    return frozenset(names)


def _literal_module(call: ast.Call) -> str | None:
    name = next(iter(call.args), None) or next(
        (keyword.value for keyword in call.keywords if keyword.arg == "name"), None
    )
    if (
        isinstance(name, ast.Constant)
        and isinstance(name.value, str)
        and not name.value.startswith(".")
    ):
        return name.value
    return None


# --------------------------------------------------------------------------- 규칙


def violations(path: str, source: str) -> list[str]:
    """`path`는 저장소 기준(`src/…` 또는 `tests/…`). 돌려주는 것은 `"<경로>:<줄> <규칙> <설명>"`."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"{path}:{error.lineno} SYNTAX {error.msg}"]
    if path.startswith("tests/"):
        found = [
            (item.line, _not_installed(item.target) or "")
            for item in imports_of(tree, "tests", is_package=False)
        ]
    else:
        inside = path.removeprefix(f"src/{PKG}/")
        module = f"{PKG}.{inside.removesuffix('.py').replace('/', '.')}"
        is_package = module.endswith(".__init__")
        found = [
            (item.line, _source_problem(inside, item.target) or "")
            for item in imports_of(tree, module.removesuffix(".__init__"), is_package=is_package)
        ]
    return [f"{path}:{line} {problem}" for line, problem in sorted(found) if problem]


def _source_problem(inside: str, target: str | None) -> str | None:
    if target is None:
        if _matches(inside, DYNAMIC_IMPORT):
            return None
        return "A9 이름을 실행 중에 정하는 import는 킷 로더와 CLI에서만 쓴다"
    if target == PKG or target.startswith(f"{PKG}."):
        return _internal_problem(inside, target.removeprefix(PKG).removeprefix("."))
    return _not_installed(target) or _third_party_problem(inside, target.partition(".")[0])


def _internal_problem(inside: str, target: str) -> str | None:
    """`target`은 `kiwoom_agent.`을 뗀 이름(`broker.kiwoom.spec`)."""
    if not target:
        return None
    here, there = inside.partition("/")[0], target.partition(".")[0]
    if here not in LAYERS or there not in LAYERS:
        return f"A1 계층 표에 없는 패키지다: {here} → {target}"
    if inside in SHIPPED_TESTKIT:
        if _within(target, SHIPPED_TESTKIT_MAY_IMPORT):
            return None
        return f"A3 이미지에 실리는 testkit 모듈은 {target}을 쓸 수 없다"
    if here == "testkit":
        return None
    if inside in NARROW_APP:
        if _within(target, NARROW_APP[inside]):
            return None
        rule = "A3" if there == "testkit" else "A6"
        return f"{rule} {inside}는 {', '.join(NARROW_APP[inside])}만 import한다: {target}"
    if there == "testkit":
        return f"A3 프로덕션 코드는 testkit을 import하지 않는다: {target}"
    if inside.startswith("broker/resilience/") and _within(
        target, ("broker.kiwoom", "broker.starterkit")
    ):
        return f"A2 유량·재시도 층은 어댑터를 모른다: {target}"
    if here == there:
        return None
    if here == "sim" and there == "broker":
        if _within(target, ("broker.kiwoom.spec",)):
            return None
        return f"A2 시뮬레이터가 broker에서 쓰는 것은 broker.kiwoom.spec뿐이다: {target}"
    if there == "execution" and here in {"agent", "stops", "approval"}:
        return f"A4 {here}는 주문을 직접 내지 않는다. core 포트를 쓴다: {target}"
    if here in {"api", "scheduler"} and LAYERS[there] > 1:
        return f"A5 {here}는 core와 계층 1만 안다: {target}"
    if LAYERS[there] >= LAYERS[here]:
        return f"A1 아래 계층만 import한다: {here}({LAYERS[here]}) → {there}({LAYERS[there]})"
    return None


def _third_party_problem(inside: str, library: str) -> str | None:
    if inside in SHIPPED_TESTKIT and library in {"pytest", "_pytest"}:
        return f"A3 이미지에는 {library}가 없다"
    if inside.startswith("testkit/") or library not in ISOLATED:
        return None
    if inside.startswith("api/") and library in API_NEVER:
        return f"A5 api는 {library}를 import하지 않는다"
    if _matches(inside, ISOLATED[library]):
        return None
    return f"A7 {library}는 {', '.join(ISOLATED[library])}에서만 import한다"


def _not_installed(target: str | None) -> str | None:
    library = (target or "").partition(".")[0]
    return f"A8 설치돼 있지 않은 라이브러리다: {library}" if library in NOT_INSTALLED else None


def _within(target: str, prefixes: tuple[str, ...]) -> bool:
    return any(target == prefix or target.startswith(f"{prefix}.") for prefix in prefixes)


def _matches(inside: str, patterns: tuple[str, ...]) -> bool:
    return any(
        inside.startswith(pattern.removesuffix("**"))
        if pattern.endswith("/**")
        else inside == pattern
        for pattern in patterns
    )


# --------------------------------------------------------------------------- 저장소 검사


def test_the_repository_follows_the_import_rules() -> None:
    files = [*(ROOT / "src" / PKG).rglob("*.py"), *(ROOT / "tests").rglob("*.py")]
    found = [
        problem
        for path in sorted(files)
        for problem in violations(path.relative_to(ROOT).as_posix(), path.read_text("utf-8"))
    ]
    assert not found, "\n" + "\n".join(found)


def test_every_package_has_a_layer() -> None:
    """새 디렉터리가 계층 없이 들어오면 그 안의 import는 아무 규칙도 받지 않는다."""
    source = ROOT / "src" / PKG
    top = {path.parent.name for path in source.glob("*/__init__.py")}
    nested = {
        ".".join(path.parent.relative_to(source).parts) for path in source.glob("*/*/__init__.py")
    }
    assert top == set(LAYERS)
    assert nested == set(SUBPACKAGES)


# --------------------------------------------------------------------------- 가드 자신의 검사

# (파일, 소스, 기대하는 규칙). None이면 통과해야 한다.
CASES: Final[tuple[tuple[str, str, str | None], ...]] = (
    # A1: 위와 옆은 안 되고 아래와 자기 자신은 된다
    ("market/ticks.py", "from kiwoom_agent.risk.rules import check", "A1"),
    ("market/ticks.py", "import kiwoom_agent.storage.db", "A1"),
    ("market/ticks.py", "from kiwoom_agent import app", "A1"),
    ("market/ticks.py", "from ..risk import rules", "A1"),
    ("market/ticks.py", "def f():\n    from kiwoom_agent.app import trader", "A1"),
    (
        "market/ticks.py",
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import kiwoom_agent.risk.rules",
        "A1",
    ),
    ("market/ticks.py", "import importlib\nimportlib.import_module('kiwoom_agent.app.cli')", "A1"),
    (
        "market/ticks.py",
        "from importlib import import_module as load\nload(name='kiwoom_agent.app.cli')",
        "A1",
    ),
    ("market/ticks.py", "__import__('kiwoom_agent.app.cli')", "A1"),
    ("market/ticks.py", "import kiwoom_agent.marketing", "A1"),
    ("marketing/x.py", "import kiwoom_agent.core.clock", "A1"),
    ("risk/rules.py", "from kiwoom_agent.market import ticks", None),
    ("risk/rules.py", "from kiwoom_agent.core.clock import Clock\nimport kiwoom_agent", None),
    ("risk/rules.py", "from .sizing import size\nfrom . import pricing", None),
    ("storage/repos/orders.py", "from ..db import Database\nfrom .. import sqlreg", None),
    ("app/trader.py", "import kiwoom_agent.scheduler.driver\nimport kiwoom_agent.sim.model", None),
    # A2: 계층의 예외 셋
    ("sim/ws_hub.py", "from kiwoom_agent.broker.kiwoom.codec import price", "A2"),
    ("sim/ws_hub.py", "from kiwoom_agent.broker.kiwoom import http", "A2"),
    ("sim/ws_hub.py", "from kiwoom_agent.broker import kiwoom", "A2"),
    ("broker/resilience/limiter.py", "from kiwoom_agent.broker.kiwoom.client import X", "A2"),
    ("broker/resilience/limiter.py", "from ..starterkit import adapter", "A2"),
    ("sim/ws_hub.py", "from kiwoom_agent.broker.kiwoom.spec import TR", None),
    ("sim/ws_hub.py", "from kiwoom_agent.broker.kiwoom import spec", None),
    ("broker/factory.py", "from kiwoom_agent.broker.resilience import limiter", None),
    ("broker/kiwoom/client.py", "from ..resilience.limiter import RateLimiter", None),
    ("testkit/harness.py", "from kiwoom_agent.app.trader import build_trader_app", None),
    # A3: testkit은 테스트의 것이다
    ("risk/rules.py", "from kiwoom_agent.testkit.guards import CANARY", "A3"),
    ("app/trader.py", "from kiwoom_agent.testkit.invariants import check_all", "A3"),
    ("app/simday.py", "from kiwoom_agent.testkit.harness import sim_trader", "A3"),
    ("testkit/invariants.py", "import pytest", "A3"),
    ("testkit/ledger_views.py", "from _pytest.fixtures import fixture", "A3"),
    ("testkit/invariants.py", "from kiwoom_agent.storage.db import Database", "A3"),
    ("testkit/ledger_views.py", "from kiwoom_agent.reporting import daily", "A3"),
    ("app/simday.py", "from kiwoom_agent.testkit.invariants import check_all", None),
    ("app/simday.py", "from kiwoom_agent.testkit import invariants", None),
    (
        "testkit/invariants.py",
        "from kiwoom_agent.testkit.ledger_views import LedgerViews\n"
        "from kiwoom_agent.reporting.invariants import check\n"
        "import kiwoom_agent.core.enums, kiwoom_agent.sim.model",
        None,
    ),
    ("testkit/harness.py", "import pytest", None),
    # A4: 주문을 내는 것은 execution뿐이다
    ("agent/nodes.py", "from kiwoom_agent.execution.gateway import submit", "A4"),
    ("stops/service.py", "import kiwoom_agent.execution.gateway", "A4"),
    ("approval/service.py", "from kiwoom_agent import execution", "A4"),
    ("agent/nodes.py", "from kiwoom_agent.risk.manager import RiskManager", None),
    # A5: 바깥 면(api, scheduler)은 포트만 본다
    ("api/routes.py", "from kiwoom_agent.control.service import X", "A5"),
    ("scheduler/jobs.py", "from kiwoom_agent.agent.runtime import run", "A5"),
    ("api/routes.py", "import langgraph.graph", "A5"),
    ("api/ws.py", "from websockets.asyncio.server import serve", "A5"),
    ("api/routes.py", "from kiwoom_agent.storage.db import Database", None),
    ("scheduler/jobs.py", "from kiwoom_agent.runtime.tasks import Supervisor", None),
    # A6: app 안의 좁은 두 파일
    ("app/doctor.py", "from kiwoom_agent.app.trader import build_broker_stack", "A6"),
    ("app/doctor.py", "from kiwoom_agent.reporting.daily import build", "A6"),
    ("app/simday.py", "from kiwoom_agent.storage.db import Database", "A6"),
    ("app/simday.py", "from kiwoom_agent.app import api_main", "A6"),
    ("app/doctor.py", "from kiwoom_agent.reporting.invariants import check", None),
    ("app/doctor.py", "from kiwoom_agent.broker.kiwoom import spec", None),
    ("app/simday.py", "from kiwoom_agent.storage.migrate import migrate", None),
    ("app/simday.py", "from kiwoom_agent.app.trader import build_trader_app", None),
    # A7: 서드파티는 정해진 파일에만
    ("risk/rules.py", "import httpx", "A7"),
    ("sim/front_server.py", "import httpx", "A7"),
    ("broker/kiwoom/http.py", "import httpx", None),
    ("sim/front_inproc.py", "from httpx import AsyncBaseTransport", None),
    ("sim/front_inproc.py", "import websockets", "A7"),
    ("broker/kiwoom/ws.py", "from websockets.asyncio.client import connect", None),
    ("llm/openai_compat.py", "import anthropic", "A7"),
    ("llm/anthropic_model.py", "import anthropic", None),
    ("agent/nodes.py", "from langgraph.types import interrupt", "A7"),
    ("agent/graph.py", "from langgraph.graph import StateGraph", None),
    ("scheduler/driver.py", "import apscheduler", "A7"),
    ("scheduler/aps_driver.py", "from apscheduler.triggers.cron import CronTrigger", None),
    ("storage/repos/orders.py", "import aiosqlite", "A7"),
    ("vtime/tracked_sqlite.py", "import aiosqlite", None),
    ("app/api_main.py", "import uvicorn", "A7"),
    ("app/api_main.py", "from starlette.types import Receive", "A7"),
    ("notify/service.py", "import fastapi", "A7"),
    ("api/server.py", "import fastapi, starlette.types, uvicorn", None),
    ("testkit/asgi.py", "import aiosqlite, httpx, starlette", None),
    # A8: 없는 라이브러리는 테스트에서도 안 된다
    ("risk/sizing.py", "import numpy as np", "A8"),
    ("testkit/fakes.py", "from hypothesis import given", "A8"),
    ("risk/sizing.py", "import langchain_core.runnables", None),
    ("app/trader.py", "from kiwoom_agent.notify.telegram_client import TelegramClient", None),
    # A9: 실행 중에 이름을 정하는 import
    ("risk/rules.py", "import importlib as il\nil.import_module(name)", "A9"),
    ("risk/rules.py", "import importlib.util\nimportlib.import_module(name)", "A9"),
    ("risk/rules.py", "__import__(name)", "A9"),
    ("risk/rules.py", "import importlib\nimportlib.import_module('.rules', __package__)", "A9"),
    ("llm/kit_model.py", "import importlib\nimportlib.import_module(name)", None),
    ("broker/starterkit/loader.py", "import importlib\nimportlib.import_module(name)", None),
    ("risk/rules.py", "loader.import_module(name)", None),
)


@pytest.mark.parametrize(("inside", "source", "rule"), CASES)
def test_each_rule_catches_and_passes(inside: str, source: str, rule: str | None) -> None:
    found = violations(f"src/{PKG}/{inside}", source)
    assert [line.split()[1] for line in found] == ([rule] if rule else []), found


@pytest.mark.parametrize(
    ("source", "rule"),
    [
        ("from respx import mock", "A8"),
        ("def test_x():\n    import pandas", "A8"),
        # 테스트는 무엇이든 조립할 수 있다. 계층 규칙은 프로덕션 코드의 것이다.
        ("import httpx\nfrom kiwoom_agent.testkit.guards import CANARY", None),
    ],
)
def test_tests_only_answer_to_the_missing_library_rule(source: str, rule: str | None) -> None:
    found = violations("tests/unit/risk/test_rules.py", source)
    assert [line.split()[1] for line in found] == ([rule] if rule else []), found


def test_a_violation_names_the_file_and_line() -> None:
    source = "import json\n\nimport numpy\n"
    assert violations("tests/unit/risk/test_rules.py", source) == [
        "tests/unit/risk/test_rules.py:3 A8 설치돼 있지 않은 라이브러리다: numpy"
    ]


def test_a_half_written_file_is_reported_not_raised() -> None:
    [problem] = violations("src/kiwoom_agent/risk/rules.py", "def f(:\n")
    assert problem.startswith("src/kiwoom_agent/risk/rules.py:1 SYNTAX")

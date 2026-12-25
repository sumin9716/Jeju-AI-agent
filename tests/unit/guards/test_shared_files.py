"""공유 파일 가드(testing.md 3.4.4절): 스무 명이 동시에 기대는 파일이 약속한 모양인가.

F1~F7은 저장소를 읽어 본다. 규칙마다 위반을 글로 돌려주는 순수 함수가 있고, 그 함수가 위반을 정말
잡는지 바로 아래의 표가 시험한다. 그 뒤는 같은 공유 파일이 실제로 약속대로 움직이는지 본다:
`scripts/check.sh`(대역 파이썬으로), 자동 픽스처(별도 pytest 세션으로), `testkit/guards.py`.
"""

import ast
import asyncio
import json
import logging
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import tomllib
import xml.etree.ElementTree as ElementTree
from collections.abc import Awaitable, Callable, Collection, Iterable, Iterator, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

import pytest

from kiwoom_agent.testkit import guards, pytest_plugin

ROOT: Final = Path(__file__).resolve().parents[3]
SRC: Final = ROOT / "src/kiwoom_agent"
TESTS: Final = ROOT / "tests"
CHECK: Final = ROOT / "scripts/check.sh"

# --------------------------------------------------------------------------- F1 패키지 디렉터리

PACKAGE_DIRS: Final = (
    "",
    "core",
    "obs",
    "runtime",
    "storage",
    "storage/repos",
    "vtime",
    "market",
    "broker",
    "broker/kiwoom",
    "broker/resilience",
    "broker/starterkit",
    "llm",
    "notify",
    "sim",
    "marketdata",
    "portfolio",
    "risk",
    "control",
    "execution",
    "stops",
    "approval",
    "agent",
    "reporting",
    "scheduler",
    "api",
    "app",
    "testkit",
)
DATA_DIRS: Final = ("storage/migrations", "storage/seeds", "sim/scenarios")


def _init_of(directory: str) -> str:
    return f"{directory}/__init__.py".lstrip("/")


def init_problems(sizes: Mapping[str, int]) -> list[str]:
    """`sizes`는 `src/kiwoom_agent/` 기준 `__init__.py`의 경로 → 크기.

    재수출이 없어야 import 그래프가 파일 이름만으로 보인다.
    """
    needed, unwanted = map(_init_of, PACKAGE_DIRS), map(_init_of, DATA_DIRS)
    return [
        *(f"{path}: F1 없다" for path in needed if path not in sizes),
        *(f"{path}: F1 데이터 디렉터리에는 두지 않는다" for path in unwanted if path in sizes),
        *(f"{path}: F1 비어 있지 않다" for path, size in sizes.items() if size),
    ]


def test_f1_every_package_init_is_empty() -> None:
    files = SRC.rglob("__init__.py")
    assert not init_problems({f.relative_to(SRC).as_posix(): f.stat().st_size for f in files})


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, []),
        ({"broker/deep/__init__.py": 0}, []),
        ({"broker/kiwoom/__init__.py": None}, ["broker/kiwoom/__init__.py: F1 없다"]),
        ({"__init__.py": 1}, ["__init__.py: F1 비어 있지 않다"]),
        ({"broker/deep/__init__.py": 9}, ["broker/deep/__init__.py: F1 비어 있지 않다"]),
        (
            {"storage/seeds/__init__.py": 0},
            ["storage/seeds/__init__.py: F1 데이터 디렉터리에는 두지 않는다"],
        ),
    ],
)
def test_f1_rule(changes: Mapping[str, int | None], expected: list[str]) -> None:
    sizes = {**{_init_of(name): 0 for name in PACKAGE_DIRS}, **changes}
    assert init_problems({k: v for k, v in sizes.items() if v is not None}) == expected


# --------------------------------------------------------------------------- F2, F3 tests/의 배치


CONFTEST: Final = b'pytest_plugins = ["kiwoom_agent.testkit.pytest_plugin"]\n'


def conftest_problems(files: Mapping[str, bytes]) -> list[str]:
    """`files`는 `tests/` 기준 모든 `conftest.py`와 `__init__.py`의 경로 → 내용."""
    problems = [f"tests/{path}: F2 둘 수 없다" for path in files if path != "conftest.py"]
    if files.get("conftest.py") != CONFTEST:
        problems.append("tests/conftest.py: F2 정해진 한 줄이 아니다")
    return problems


def test_f2_one_conftest_with_one_line() -> None:
    files = [*TESTS.rglob("conftest.py"), *TESTS.rglob("__init__.py")]
    assert not conftest_problems({f.relative_to(TESTS).as_posix(): f.read_bytes() for f in files})


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"conftest.py": CONFTEST}, []),
        ({}, ["tests/conftest.py: F2 정해진 한 줄이 아니다"]),
        ({"conftest.py": CONFTEST + b"\n"}, ["tests/conftest.py: F2 정해진 한 줄이 아니다"]),
        (
            {"conftest.py": CONFTEST, "unit/risk/conftest.py": b"", "unit/__init__.py": b""},
            ["tests/unit/risk/conftest.py: F2 둘 수 없다", "tests/unit/__init__.py: F2 둘 수 없다"],
        ),
    ],
)
def test_f2_rule(files: Mapping[str, bytes], expected: list[str]) -> None:
    assert conftest_problems(files) == expected


GUARD_FILES: Final = frozenset(
    {
        "test_architecture.py",
        "test_time_sources.py",
        "test_wire_names.py",
        "test_shared_files.py",
    }
)
AREAS_WITH_HELPERS: Final[Mapping[str, frozenset[str]]] = {
    "contract": frozenset({"kiwoom", "storage", "api", "graph"}),
    "integration": frozenset({"kiwoom_http", "kiwoom_ws", "scheduler", "two_process", "crash"}),
}
HELPER_SUFFIXES: Final = (".py", ".json", ".toml")
E2E_FILES: Final = (
    "test_s01_normal_day.py",
    "test_s02_rate_storm.py",
    "test_s03_ws_outage.py",
    "test_s04_order_timeout.py",
    "test_s05_partial_fill_cancel.py",
    "test_s06_reconcile_mismatch.py",
    "test_s07_crash_during_order.py",
    "test_s08_crash_during_graph.py",
    "test_s09_human_approval.py",
    "test_s10_kill_switch.py",
    "test_s11_daily_loss_halt.py",
    "test_s12_llm_failures.py",
    "test_s13_token_lifecycle.py",
    "test_s14_vi_and_halt.py",
    "test_s15_reject_matrix.py",
    "test_s16_calendar.py",
    "test_s17_stop_between_cycles.py",
    "test_s18_shutdown_during_order.py",
    "test_s19_two_processes.py",
    "test_s20_fee_calibration.py",
)


def layout_problem(path: str, packages: Collection[str]) -> str | None:
    """`path`는 `tests/` 기준. 배치(testing.md 2.1절)에 맞으면 None."""
    name = path.rpartition("/")[2]
    is_test = name.startswith("test_") and name.endswith(".py")
    match path.split("/"):
        case ["conftest.py"]:
            return None
        case ["unit", "guards", _]:
            return None if name in GUARD_FILES else "가드는 정해진 네 파일뿐이다"
        case ["unit", package, _]:
            if package not in packages:
                return f"src/kiwoom_agent/에 없는 패키지다: {package}"
            return None if is_test else "단위 테스트 디렉터리에는 test_*.py만 둔다"
        case ["contract" | "integration" as layer, area, *_, _]:
            if area not in AREAS_WITH_HELPERS[layer]:
                return f"{layer}에 없는 영역이다: {area}"
            return None if name.endswith(HELPER_SUFFIXES) else "보조 파일은 py, json, toml뿐이다"
        case ["e2e", _]:
            return None if name in E2E_FILES else "e2e는 정해진 스무 파일뿐이다"
    return "정해진 위치가 아니다"


def test_f3_every_test_file_has_a_place() -> None:
    packages = {path.parent.name for path in SRC.glob("*/__init__.py")}
    found = [
        f"tests/{path}: F3 {problem}"
        for path in sorted(
            file.relative_to(TESTS).as_posix()
            for file in TESTS.rglob("*")
            if file.is_file() and "__pycache__" not in file.parts
        )
        if (problem := layout_problem(path, packages))
    ]
    assert not found, "\n" + "\n".join(found)


@pytest.mark.parametrize(
    ("path", "accepted"),
    [
        ("conftest.py", True),
        ("unit/guards/test_wire_names.py", True),
        ("unit/risk/test_sizing.py", True),
        ("contract/api/test_openapi.py", True),
        ("contract/kiwoom/bodies/balance.json", True),
        ("integration/crash/child.py", True),
        ("integration/scheduler/plan.toml", True),
        ("e2e/test_s19_two_processes.py", True),
        ("test_stray.py", False),
        ("helpers/builders.py", False),
        ("unit/test_stray.py", False),
        ("unit/guards/test_more.py", False),
        ("unit/riks/test_sizing.py", False),
        ("unit/risk/helpers.py", False),
        ("unit/risk/deep/test_sizing.py", False),
        ("contract/broker/test_x.py", False),
        ("contract/test_stray.py", False),
        ("integration/crash/ledger.sqlite3", False),
        ("e2e/test_s01_other_name.py", False),
        ("e2e/test_s21_extra.py", False),
        ("e2e/helpers.py", False),
    ],
)
def test_f3_layout_rule(path: str, accepted: bool) -> None:
    assert (layout_problem(path, {"risk", "sim"}) is None) is accepted


# --------------------------------------------------------------------------- F4, F5 설정, 무시 목록

# 계층 가드 A8의 import 이름과, 이름이 다른 배포판 몇 개. 설치하기로 정하면 A8부터 고친다.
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
        "pyjwt",
        "python_multipart",
        "python_telegram_bot",
        "pytest_cov",
        "pytest_xdist",
    }
)


ADDOPTS: Final = ("--strict-markers", "--strict-config", "--import-mode=importlib")
MARKERS: Final = ["guard", "unit", "contract", "integration", "e2e"]


def _distribution(requirement: str) -> str:
    """요구 문자열의 이름만, import 이름과 견줄 모양으로. 대소문자와 `-_.`는 구별하지 않는다."""
    name = re.match(r"\s*([A-Za-z0-9._-]+)", requirement)
    return re.sub(r"[-_.]+", "_", name[1]).lower() if name else requirement


def pyproject_problems(config: Mapping[str, Any]) -> list[str]:
    options = config["tool"]["pytest"]["ini_options"]
    project = config["project"]
    extras: Iterable[list[str]] = project["optional-dependencies"].values()
    names = {_distribution(line) for lines in (project["dependencies"], *extras) for line in lines}
    checks = {
        "asyncio_mode는 auto다": options["asyncio_mode"] == "auto",
        "filterwarnings의 첫 항목은 error다": options["filterwarnings"][:1] == ["error"],
        f"addopts에 {' '.join(ADDOPTS)}": set(ADDOPTS) <= set(options["addopts"].split()),
        "마커는 계층 다섯 개다": [m.partition(":")[0] for m in options["markers"]] == MARKERS,
        "ruff가 TID251을 고른다": "TID251" in config["tool"]["ruff"]["lint"]["select"],
    }
    return [
        *(f"pyproject.toml: F4 {what}" for what, holds in checks.items() if not holds),
        *(f"pyproject.toml: F4 쓰지 않기로 한 {name}" for name in sorted(names & NOT_INSTALLED)),
    ]


def test_f4_pyproject_keeps_the_test_contract() -> None:
    assert not pyproject_problems(tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8")))


PYPROJECT: Final = """
[project]
dependencies = ["httpx>=0.28", "langgraph>=1.0"]
[project.optional-dependencies]
dev = ["pytest-asyncio>=1.5"]
[tool.pytest.ini_options]
asyncio_mode = "auto"
addopts = "-q --strict-markers --strict-config --import-mode=importlib"
filterwarnings = ["error", "ignore:x:DeprecationWarning:y"]
markers = ["guard: a", "unit: b", "contract: c", "integration: d", "e2e: e"]
[tool.ruff.lint]
select = ["E", "TID251"]
"""


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("", "", None),
        ('"auto"', '"strict"', "asyncio_mode는 auto다"),
        ('["error", "ignore:x:DeprecationWarning:y"]', "[]", "filterwarnings의 첫 항목은 error다"),
        ('"error", ', "", "filterwarnings의 첫 항목은 error다"),
        ("--strict-markers ", "", "addopts에"),
        ("--strict-config ", "", "addopts에"),
        ("importlib", "prepend", "addopts에"),
        ('"e2e: e"', '"e2e: e", "slow: f"', "마커는 계층 다섯 개다"),
        ('"unit: b", ', "", "마커는 계층 다섯 개다"),
        (', "TID251"', "", "ruff가 TID251을 고른다"),
        # 이름 뒤에 올 수 있는 것이 무엇이든 이름을 알아본다.
        ("httpx>=0.28", "aiohttp", "쓰지 않기로 한 aiohttp"),
        ("httpx>=0.28", "numpy<3", "쓰지 않기로 한 numpy"),
        ("httpx>=0.28", "pandas~=2.2", "쓰지 않기로 한 pandas"),
        ("httpx>=0.28", "orjson!=3.10", "쓰지 않기로 한 orjson"),
        ("httpx>=0.28", "SQLAlchemy[asyncio] >= 2", "쓰지 않기로 한 sqlalchemy"),
        ("httpx>=0.28", "jinja2; python_version > '3'", "쓰지 않기로 한 jinja2"),
        ("httpx>=0.28", "respx @ https://example.com/respx.whl", "쓰지 않기로 한 respx"),
        ("pytest-asyncio>=1.5", "Pytest.Cov>=1", "쓰지 않기로 한 pytest_cov"),
        # dev가 아닌 묶음도 설치되는 것은 같다.
        ("dev = [", 'llm = ["langchain>=1"]\ndev = [', "쓰지 않기로 한 langchain"),
        # 이름이 이어질 뿐 다른 배포판이다.
        ("httpx>=0.28", "langchain-core>=1", None),
    ],
)
def test_f4_rule(old: str, new: str, expected: str | None) -> None:
    assert old in PYPROJECT
    problems = pyproject_problems(tomllib.loads(PYPROJECT.replace(old, new) if old else PYPROJECT))
    assert len(problems) == (expected is not None)
    assert all(f"F4 {expected}" in problem for problem in problems)


GIT_IGNORES: Final = (
    *("*.sqlite3", "*.sqlite3-wal", "*.sqlite3-shm"),
    *(".env*", "!.env.example", "kit/*", "!kit/.gitkeep"),
)
DOCKER_IGNORES: Final = ("*.sqlite3*", ".env*", ".git", "kit/*", "!kit/.gitkeep")


def ignore_problems(git: str, docker: str) -> list[str]:
    """비밀·원장·스타터킷이 커밋이나 이미지에 들어가지 않는가."""
    needed = ((".gitignore", git, GIT_IGNORES), (".dockerignore", docker, DOCKER_IGNORES))
    # 이미지의 test 단계가 저장소 테스트를 돌린다.
    kept = {"tests", "scripts"}
    return [
        *(
            f"{name}: F5 {line} 줄이 없다"
            for name, text, lines in needed
            for line in lines
            if line not in text.splitlines()
        ),
        *(
            f".dockerignore: F5 {line}는 이미지에 있어야 한다"
            for line in docker.splitlines()
            if line.strip("/*") in kept
        ),
    ]


def kit_problems(tracked: Iterable[str]) -> list[str]:
    return [f"{path}: F5 스타터킷은 커밋하지 않는다" for path in tracked if path != "kit/.gitkeep"]


def test_f5_secrets_ledgers_and_the_kit_are_ignored() -> None:
    git, docker = ((ROOT / name).read_text("utf-8") for name in (".gitignore", ".dockerignore"))
    assert not ignore_problems(git, docker)
    assert (ROOT / "kit/.gitkeep").read_bytes() == b""


@pytest.mark.parametrize(
    ("file", "old", "new", "expected"),
    [
        ("git", "", "", None),
        ("git", "*.sqlite3\n", "", ".gitignore: F5 *.sqlite3 줄이 없다"),
        ("git", ".env*\n", ".env\n", ".gitignore: F5 .env* 줄이 없다"),
        ("git", "!.env.example\n", "", ".gitignore: F5 !.env.example 줄이 없다"),
        ("git", "kit/*\n", "# kit/*\n", ".gitignore: F5 kit/* 줄이 없다"),
        ("docker", "*.sqlite3*\n", "", ".dockerignore: F5 *.sqlite3* 줄이 없다"),
        ("docker", ".env*\n", "", ".dockerignore: F5 .env* 줄이 없다"),
        ("docker", "kit/*\n", "", ".dockerignore: F5 kit/* 줄이 없다"),
        ("docker", ".git\n", ".git\ntests/\n", ".dockerignore: F5 tests/는 이미지에 있어야 한다"),
        ("docker", ".git\n", ".git\n**/scripts\n", ".dockerignore: F5 **/scripts는 이미지에"),
    ],
)
def test_f5_rule(file: str, old: str, new: str, expected: str | None) -> None:
    texts = {"git": "\n".join(GIT_IGNORES) + "\n", "docker": "\n".join(DOCKER_IGNORES) + "\n"}
    assert old in texts[file]
    texts[file] = texts[file].replace(old, new, 1) if old else texts[file]
    problems = ignore_problems(**texts)
    assert len(problems) == (expected is not None)
    assert all(problem.startswith(str(expected)) for problem in problems)


@pytest.mark.parametrize(
    ("tracked", "count"),
    [([], 0), (["kit/.gitkeep"], 0), (["kit/.gitkeep", "kit/facade.py", "kit/a/.gitkeep"], 2)],
)
def test_f5_kit_rule(tracked: list[str], count: int) -> None:
    assert len(kit_problems(tracked)) == count


def _git(*arguments: str) -> subprocess.CompletedProcess[str]:
    if shutil.which("git") is None:
        pytest.skip("git이 없다(이미지의 test 단계)")
    result = subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, text=True, timeout=20, check=False
    )
    if result.returncode >= 128:
        pytest.skip("git 저장소가 아니다")
    return result


def test_f5_nothing_of_the_kit_is_tracked() -> None:
    assert not kit_problems(_git("ls-files", "kit").stdout.splitlines())


@pytest.mark.parametrize(
    ("path", "ignored"),
    [
        (".env", True),
        (".env.api", True),
        ("web/.env.local", True),
        ("kit/facade.py", True),
        ("data/sim-live/trader.lock", True),
        ("state/token.json", True),
        ("backup.sqlite3", True),
        ("web/e2e/shots/overview.png", True),
        (".env.example", False),
        ("deploy/env.example", False),
        ("kit/.gitkeep", False),
        ("uv.lock", False),
        # 실행 디렉터리와 이름만 같은 소스 디렉터리
        ("web/src/state/store.ts", False),
        ("src/kiwoom_agent/sim/data/names.py", False),
        # git이 무시하는 파일은 휠에서도 빠진다(hatchling). 앱이 실행 중에 읽는 데이터다.
        ("src/kiwoom_agent/storage/schema_snapshot.sql", False),
        ("src/kiwoom_agent/storage/seeds/fees.json", False),
        ("src/kiwoom_agent/sim/scenarios/normal_day.toml", False),
    ],
)
def test_f5_git_agrees(path: str, ignored: bool) -> None:
    assert (_git("check-ignore", "-q", path).returncode == 0) is ignored


# --------------------------------------------------------------------------- F6 scripts/check.sh

STAGES: Final = frozenset(
    {"lint", "types", "guards", "unit", "contract", "integration", "e2e", "sim", "web", "py", "all"}
)

# 파이썬 자리에 서는 대역. 받은 인자와 환경을 적고, STUB_FAIL이 든 명령만 STUB_EXIT로 끝난다.
STUB: Final = r"""#!/usr/bin/env bash
if [ "$1" = -c ]; then
  code="$2"
  shift 2
  case "$code" in
    *kiwoom_agent.app.cli*) line="cli $*" ;;
    *) exec "$REAL_PYTHON" -c "$code" "$@" ;;
  esac
else
  line="$*"
fi
echo "TZ=${TZ:-} HASH=${PYTHONHASHSEED:-} PROFILE=${KIWOOM_ENV:-}-${TRADING_MODE:-} \
CACHES=${MYPY_CACHE_DIR:-},${RUFF_CACHE_DIR:-},${PYTEST_ADDOPTS:-} \
IGNORED=$(trap -p INT QUIT | wc -l) | $line" >>"$STUB_DIR/calls"
echo "output of: $line"
case "$line" in
  "cli sim day"*) cat "$STUB_DIR/report$PYTHONHASHSEED" ;;
esac
if [ -n "${STUB_MEET:-}" ]; then
  # 이름 있는 파이프는 양쪽이 다 열어야 열린다. 짝이 아직 시작하지 않았으면 여기서 멈춘다.
  case "$line" in
    "-m ruff check"*) : >"$STUB_DIR/meet1" ;;
    "-m mypy"*) : <"$STUB_DIR/meet1" ;;
    "-m ruff format"*) : >"$STUB_DIR/meet2" ;;
    "-m pytest"*) : <"$STUB_DIR/meet2" ;;
  esac
fi
if [ -n "${STUB_HANG:-}" ]; then
  exec 3>"$STUB_DIR/alive"
  echo started >&3
  : <"$STUB_DIR/never"
fi
if [ -n "${STUB_FAIL:-}" ] && [[ "$line" == *"$STUB_FAIL"* ]]; then
  exit "${STUB_EXIT:-1}"
fi
"""


class Sandbox:
    """`check.sh` 사본과 대역 파이썬만 있는 작은 저장소."""

    def __init__(self, root: Path, *paths: str) -> None:
        self.root = root / "repo"
        self.stub_dir = root / "stub"
        self.temp = root / "tmp"
        for directory in (self.root / "scripts", self.stub_dir, self.temp):
            directory.mkdir(parents=True)
        for path in paths:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch() if target.suffix else target.mkdir()
        shutil.copy2(CHECK, self.root / "scripts/check.sh")
        self.python = self.stub_dir / "python"
        self.python.write_text(STUB, "utf-8")
        self.python.chmod(0o755)

    def popen(self, *arguments: str, **environment: str) -> subprocess.Popen[str]:
        return subprocess.Popen(
            [self.root / "scripts/check.sh", *arguments],
            cwd=self.temp,  # 어디서 불러도 저장소 루트에서 돈다
            env={
                "PATH": os.environ["PATH"],
                "TMPDIR": str(self.temp),
                "CHECK_PYTHON": str(self.python),
                "REAL_PYTHON": sys.executable,
                "STUB_DIR": str(self.stub_dir),
                **environment,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )

    def run(self, *arguments: str, **environment: str) -> tuple[int, str]:
        process = self.popen(*arguments, **environment)
        try:
            output, _ = process.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            pytest.fail("check.sh가 끝나지 않는다")
        assert not list(self.temp.iterdir()), "임시 디렉터리가 남았다"
        return process.returncode, output

    def calls(self) -> list[str]:
        """대역이 받은 명령(시작한 순서는 정해져 있지 않다)."""
        log = self.stub_dir / "calls"
        return sorted(log.read_text("utf-8").splitlines()) if log.exists() else []

    def commands(self) -> list[str]:
        return sorted(line.partition(" | ")[2] for line in self.calls())


CORE: Final = ("src/kiwoom_agent/core", "tests/unit/guards", "tests/unit/core")
CORE_COMMANDS: Final = [
    "-m mypy --follow-imports=silent src/kiwoom_agent/core",
    "-m pytest tests/unit/guards tests/unit/core",
    "-m ruff check src/kiwoom_agent/core tests/unit/core",
    "-m ruff format --check src/kiwoom_agent/core tests/unit/core",
]


def area_problems(listed: list[str], packages: Collection[str]) -> list[str]:
    """`--list`가 찍은 줄이 최상위 패키지와 단계 이름 전부이고 그것뿐인가."""
    known = STAGES | set(packages)
    return [
        *(f"scripts/check.sh: F6 {name} 영역이 없다" for name in sorted(known - set(listed))),
        *(f"scripts/check.sh: F6 모르는 줄 {name!r}" for name in listed if name not in known),
        *(f"scripts/check.sh: F6 {n}이 두 번" for n in sorted(known) if listed.count(n) > 1),
    ]


def test_check_script_lists_areas() -> None:
    assert os.access(CHECK, os.X_OK)
    result = subprocess.run([CHECK, "--list"], capture_output=True, text=True, timeout=20)
    packages = {path.parent.name for path in SRC.glob("*/__init__.py")}
    assert result.returncode == 0
    assert not area_problems(result.stdout.splitlines(), packages)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda areas: areas, []),
        (lambda areas: areas - {"risk"}, ["scripts/check.sh: F6 risk 영역이 없다"]),
        (lambda areas: areas - {"e2e"}, ["scripts/check.sh: F6 e2e 영역이 없다"]),
        (lambda areas: areas | {"riks"}, ["scripts/check.sh: F6 모르는 줄 'riks'"]),
        (lambda areas: [*areas, "all"], ["scripts/check.sh: F6 all이 두 번"]),
    ],
)
def test_f6_rule(change: Callable[[frozenset[str]], Iterable[str]], expected: list[str]) -> None:
    packages = {"core", "risk", "sim"}
    assert area_problems(list(change(STAGES | packages)), packages) == expected


def test_check_ignores_cdpath(tmp_path: Path) -> None:
    """상대 경로로 부르면 cd가 CDPATH의 저장소로 가고, 옮겨 간 곳을 목록에 섞어 찍는다."""
    here, elsewhere = Sandbox(tmp_path / "here", *CORE), Sandbox(tmp_path / "elsewhere", *CORE)
    result = subprocess.run(
        ["scripts/check.sh", "--list"],
        cwd=here.root,
        env={
            "PATH": os.environ["PATH"],
            "TMPDIR": str(here.temp),
            "CDPATH": str(elsewhere.root),
        },
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    assert result.stdout.splitlines()[0] == "core"


def test_check_runs_the_four_package_commands(tmp_path: Path) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    code, output = sandbox.run("core")
    assert (code, sandbox.commands()) == (0, CORE_COMMANDS)
    # 통과한 명령의 출력도 전부 찍는다.
    assert all(f"output of: {command}" in output for command in CORE_COMMANDS)


def test_check_hands_the_environment_to_the_tools(tmp_path: Path) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    sandbox.run("core", MYPY_CACHE_DIR="/m", RUFF_CACHE_DIR="/r", PYTEST_ADDOPTS="-x")
    calls = sandbox.calls()
    assert len(calls) == 4
    assert all("CACHES=/m,/r,-x " in call for call in calls)
    [pytest_call] = [call for call in calls if "-m pytest" in call]
    assert pytest_call.startswith("TZ=Pacific/Kiritimati ")


def test_check_does_not_make_the_tools_deaf_to_ctrl_c(tmp_path: Path) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    # 무시된 채로 물려받은 신호는 셸도 되돌릴 수 없다. 이 테스트가 어떻게 불렸든 기본에서 시작한다.
    numbers = (signal.SIGINT, signal.SIGQUIT)
    before = [signal.signal(number, signal.SIG_DFL) for number in numbers]
    try:
        sandbox.run("core")
    finally:
        for number, handler in zip(numbers, before, strict=True):
            signal.signal(number, handler)
    calls = sandbox.calls()
    assert len(calls) == 4
    assert all("IGNORED=0 " in call for call in calls)


def test_check_runs_the_commands_of_one_area_together(tmp_path: Path) -> None:
    """차례로 돌면 첫 명령이 짝을 기다리다 영영 멈춘다."""
    sandbox = Sandbox(tmp_path, *CORE)
    for name in ("meet1", "meet2"):
        os.mkfifo(sandbox.stub_dir / name)
    assert sandbox.run("core", STUB_MEET="1")[0] == 0


@pytest.mark.parametrize("failing", ["ruff check", "ruff format", "mypy", "pytest"])
def test_check_reports_every_result_when_one_fails(tmp_path: Path, failing: str) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    code, output = sandbox.run("core", STUB_FAIL=failing)
    [summary] = [line for line in output.splitlines() if line.startswith("FAILED")]
    assert code == 1
    assert sandbox.commands() == CORE_COMMANDS
    assert output.count("-- ok ") == 3
    assert summary.startswith(f"FAILED  core: {failing}")


def test_check_goes_on_to_the_next_area_and_still_fails(tmp_path: Path) -> None:
    sandbox = Sandbox(tmp_path, *CORE, "src/kiwoom_agent/risk")
    code, output = sandbox.run(
        "core", "risk", STUB_FAIL="mypy --follow-imports=silent src/kiwoom_agent/core"
    )
    assert code == 1
    assert "-m mypy --follow-imports=silent src/kiwoom_agent/risk" in sandbox.commands()
    assert "skipped: tests/unit/risk" in output


def test_check_treats_an_empty_collection_as_failure(tmp_path: Path) -> None:
    sandbox = Sandbox(tmp_path, "tests/contract")
    assert sandbox.run("contract", STUB_FAIL="pytest", STUB_EXIT="5")[0] == 1


@pytest.mark.parametrize(
    ("arguments", "code", "skipped"),
    [
        (["all"], 0, "skipped: contract integration e2e sim-day web"),
        (["py"], 0, "skipped: contract integration e2e sim-day"),
        (["--strict", "all"], 1, "skipped: contract integration e2e sim-day web"),
        (["--strict", "lint", "types", "unit"], 0, None),
        (["web"], 2, "skipped: web"),
        (["lint", "e2e"], 2, "skipped: e2e"),
    ],
)
def test_check_skips_what_is_not_there_yet(
    tmp_path: Path, arguments: list[str], code: int, skipped: str | None
) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    actual, output = sandbox.run(*arguments)
    assert actual == code
    assert [line for line in output.splitlines() if line.startswith("skipped:")] == (
        [skipped] if skipped else []
    )


@pytest.mark.parametrize("arguments", [[], ["--strict"], ["core", "corr"], ["core lint"], ["-x"]])
def test_check_refuses_bad_usage_before_running_anything(
    tmp_path: Path, arguments: list[str]
) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    code, output = sandbox.run(*arguments)
    assert (code, sandbox.calls()) == (2, [])
    assert "사용법" in output


def test_check_takes_its_children_along_when_stopped(tmp_path: Path) -> None:
    sandbox = Sandbox(tmp_path, *CORE)
    for name in ("alive", "never"):
        os.mkfifo(sandbox.stub_dir / name)
    process = sandbox.popen("types", STUB_HANG="1")
    try:
        with (sandbox.stub_dir / "alive").open() as alive:
            assert alive.readline() == "started\n"
            process.terminate()
            # 자식이 쥔 파이프가 닫혀야(= 자식이 죽어야) 읽기가 끝난다.
            assert alive.read() == ""
        output, _ = process.communicate(timeout=20)
    except BaseException:
        os.killpg(process.pid, signal.SIGKILL)  # 이 테스트가 실패해도 멈춘 대역을 남기지 않는다
        raise
    assert process.returncode == 143
    # 무엇이 어디까지 돌다 멈췄는지 남는다.
    assert "-- 중단  mypy\noutput of: -m mypy\n" in output
    assert not list(sandbox.temp.iterdir())


DAY: Final[Mapping[str, object]] = {
    "ok": True,
    "problems": [],
    "round_trips": 1,
    "trade_date": "2026-12-23",
    "ledger_digest": "aa",
    "journal_digest": "bb",
}


def _day_sandbox(tmp_path: Path, second: Mapping[str, object] | None) -> Sandbox:
    sandbox = Sandbox(tmp_path, "src/kiwoom_agent/app/simday.py", "tests/unit")
    for seed, report in ((1, DAY), (2, second)):
        lines = [
            '{"event": "로그 줄"}',
            json.dumps(report or {}),
            '{"event": "뒤에 난 로그"}',
            "{끝",
        ]
        (sandbox.stub_dir / f"report{seed}").write_text("\n".join(lines), "utf-8")
    return sandbox


def test_check_runs_the_virtual_day_twice_and_exports_it(tmp_path: Path) -> None:
    sandbox = _day_sandbox(tmp_path, DAY)
    code, _ = sandbox.run("py")
    # contract·integration·e2e가 없어도 가상 하루까지 간다.
    days = [call for call in sandbox.calls() if "cli sim day --json --data-dir " in call]
    [export] = [call for call in sandbox.calls() if "| cli export " in call]
    first = next(call for call in days if "HASH=1 " in call).rpartition(" ")[2]
    assert code == 0
    assert [call.split()[1] for call in days] == ["HASH=1", "HASH=2"]
    assert "PROFILE=sim-live " in export
    assert export.endswith(f"--data-dir {first} --date 2026-12-23")


@pytest.mark.parametrize(
    ("second", "why"),
    [
        ({**DAY, "ledger_digest": "ax"}, "ledger_digest"),
        ({**DAY, "journal_digest": "bx"}, "journal_digest"),
        ({**DAY, "ok": False, "problems": ["I4 위반"]}, "I4 위반"),
        ({**DAY, "round_trips": 0}, "왕복 매매가 없다"),
        (None, "보고서가 없다"),
    ],
)
def test_check_fails_when_the_two_days_differ(
    tmp_path: Path, second: Mapping[str, object] | None, why: str
) -> None:
    sandbox = _day_sandbox(tmp_path, second)
    code, output = sandbox.run("sim")
    assert code == 1
    assert why in output
    assert not [call for call in sandbox.commands() if call.startswith("cli export")]


# --------------------------------------------------------------------------- F7 픽스처 동결 목록

# 이름 → (범위, 자동)
FIXTURES: Final[Mapping[str, tuple[str, bool]]] = {
    "_kia_env": ("function", True),
    "_kia_network": ("function", True),
    "_kia_leaks": ("function", True),
    "_kia_logs": ("function", True),
    "log_records": ("function", False),
    "canary": ("session", False),
    "ids": ("function", False),
    "rng": ("function", False),
    "ledger_template": ("session", False),
    "make_settings": ("function", False),
    "make_api_settings": ("function", False),
    "ledger_path": ("function", False),
    "open_db": ("function", False),
    "sim_trader": ("function", False),
    "asgi_client": ("function", False),
}


PLUGIN: Final = "src/kiwoom_agent/testkit/pytest_plugin.py"
SAFE_IMPORTS: Final = ("pytest", "kiwoom_agent.core", "kiwoom_agent.testkit.guards")


def fixture_problems(source: str) -> list[str]:
    """픽스처의 이름·범위·자동 여부가 동결 목록과 같은가."""
    found: dict[str, tuple[object, object]] = {}
    problems: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for decorator in node.decorator_list:
            call = decorator if isinstance(decorator, ast.Call) else None
            if ast.unparse(call.func if call else decorator).rpartition(".")[2] != "fixture":
                continue
            options = {
                keyword.arg: ast.literal_eval(keyword.value)
                for keyword in (call.keywords if call else [])
                if keyword.arg in ("name", "scope", "autouse")
            }
            name = options.get("name", node.name)
            found[name] = (options.get("scope", "function"), options.get("autouse", False))
            # 가상 루프의 테스트는 async 픽스처를 쓸 수 없다.
            if isinstance(node, ast.AsyncFunctionDef):
                problems.append(f"{PLUGIN}:{node.lineno} F7 async 픽스처 {name}")
    for name in sorted(found.keys() | FIXTURES.keys()):
        if found.get(name) != FIXTURES.get(name):
            problems.append(f"{PLUGIN} F7 {name}: {found.get(name)}, 목록은 {FIXTURES.get(name)}")
    return problems


def _imports_at_load(node: ast.AST) -> Iterator[tuple[int, str]]:
    """모듈을 불러올 때 도는 import 전부. `if`·`try`·클래스 안은 들어가고 함수 안은 뺀다."""
    for child in ast.iter_child_nodes(node):
        match child:
            case ast.Import(names=names):
                yield from ((child.lineno, alias.name) for alias in names)
            case ast.ImportFrom(module=module, names=names, level=level):
                origin = "." * level + (module or "")
                yield from ((child.lineno, f"{origin}.{alias.name}") for alias in names)
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Lambda():
                pass
            case _:
                yield from _imports_at_load(child)


def import_problems(source: str) -> list[str]:
    """다른 패키지의 미완성 모듈을 물면 전원의 테스트가 멈춘다."""
    return [
        f"{line}: F7 모듈 수준에서 {name}을 import한다"
        for line, name in _imports_at_load(ast.parse(source))
        if name.partition(".")[0] not in sys.stdlib_module_names
        and not any(f"{name}.".startswith(f"{safe}.") for safe in SAFE_IMPORTS)
    ]


def test_f7_the_fixture_list_is_frozen() -> None:
    assert not fixture_problems((ROOT / PLUGIN).read_text("utf-8"))


@pytest.mark.parametrize("module", ["pytest_plugin.py", "guards.py"])
def test_f7_the_plugin_imports_only_what_cannot_break(module: str) -> None:
    assert not import_problems((SRC / "testkit" / module).read_text("utf-8"))


FROZEN: Final = "".join(
    f"@pytest.fixture(scope={scope!r}, autouse={auto})\ndef {name}(): ...\n"
    for name, (scope, auto) in FIXTURES.items()
)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param(FROZEN, [], id="as listed"),
        pytest.param(FROZEN + "@contextmanager\ndef helper(): ...", [], id="no fixture"),
        pytest.param(FROZEN.replace("def rng(", "def dice("), ["dice", "rng"], id="renamed"),
        pytest.param(FROZEN.replace("'session'", "'module'", 1), ["canary"], id="scope"),
        pytest.param(FROZEN.replace("autouse=True", "autouse=False", 1), ["_kia_env"], id="auto"),
        pytest.param(
            FROZEN.replace("def ids(", "async def ids("), ["async 픽스처 ids"], id="async"
        ),
        # 다른 이름으로 불러온 fixture와 name=도 알아본다.
        pytest.param(FROZEN + "@fixture\ndef clock(): ...", ["clock"], id="alias"),
        pytest.param(FROZEN + "@pytest.fixture(name='x')\ndef y(): ...", ["x"], id="named"),
        pytest.param(FROZEN + "@pytest.fixture(params=P)\ndef p(): ...", ["p"], id="params"),
    ],
)
def test_f7_fixture_rule(source: str, expected: list[str]) -> None:
    problems = fixture_problems(source)
    assert [problem.partition(" F7 ")[2].partition(":")[0] for problem in problems] == expected


@pytest.mark.parametrize(
    ("source", "caught"),
    [
        ("import logging, os.path, pytest", None),
        ("from kiwoom_agent.core.clock import Clock", None),
        ("from kiwoom_agent.testkit.guards import CANARY", None),
        ("from kiwoom_agent.testkit import guards", None),
        ("def ids():\n    from kiwoom_agent.testkit.ids import SeqIdFactory", None),
        ("import httpx", "httpx"),
        ("import pytest_asyncio", "pytest_asyncio"),
        ("from kiwoom_agent.corelib import x", "kiwoom_agent.corelib.x"),
        ("from kiwoom_agent.testkit.db import trader_settings", "testkit.db.trader_settings"),
        ("from . import db", "..db"),
        ("try:\n    import httpx\nexcept ImportError:\n    pass", "httpx"),
        ("if True:\n    from kiwoom_agent.testkit import db", "kiwoom_agent.testkit.db"),
        ("class Layer:\n    import httpx", "httpx"),
    ],
)
def test_f7_import_rule(source: str, caught: str | None) -> None:
    problems = import_problems(source)
    assert len(problems) == (caught is not None)
    assert all(f"{caught}을 import" in problem for problem in problems)


# --------------------------------------------------------------------------- 계층 마커, 느린 테스트


class FakeItem:
    """수집 훅이 만지는 만큼만 있는 pytest 항목."""

    def __init__(self, path: str, *markers: pytest.MarkDecorator) -> None:
        self.path = Path("/repo") / path
        self.config = SimpleNamespace(rootpath=Path("/repo"))
        self.markers = [marker.mark for marker in markers]

    def add_marker(self, marker: str | pytest.MarkDecorator) -> None:
        self.markers.append(
            getattr(pytest.mark, marker) if isinstance(marker, str) else marker.mark
        )

    def get_closest_marker(self, name: str) -> Any:
        return next((marker for marker in reversed(self.markers) if marker.name == name), None)

    def summary(self) -> tuple[list[str], int | None]:
        timeout = self.get_closest_marker("timeout")
        names = [marker.name for marker in self.markers if marker.name != "timeout"]
        return names, timeout.args[0] if timeout else None


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/unit/guards/test_x.py", (["guard"], 30)),
        ("tests/unit/risk/test_x.py", (["unit"], 10)),
        ("tests/contract/api/test_x.py", (["contract"], 20)),
        ("tests/integration/crash/test_x.py", (["integration"], 30)),
        ("tests/e2e/test_s01_normal_day.py", (["e2e"], 60)),
        ("deploy/tests/test_x.py", ([], None)),
    ],
)
def test_markers_come_from_the_path(path: str, expected: tuple[list[str], int | None]) -> None:
    item = FakeItem(path)
    pytest_plugin.pytest_collection_modifyitems([item])  # type: ignore[list-item]
    assert item.summary() == expected


def test_a_test_keeps_its_own_timeout() -> None:
    item = FakeItem("tests/unit/risk/test_x.py", pytest.mark.timeout(3))
    pytest_plugin.pytest_collection_modifyitems([item])  # type: ignore[list-item]
    assert item.summary() == (["unit"], 3)


@pytest.mark.parametrize(
    ("path", "when", "outcome", "duration", "expected"),
    [
        ("tests/unit/risk/test_x.py", "call", "passed", 2.34, "slow test: 2.34s > 2.0s"),
        ("tests/contract/api/test_x.py", "call", "passed", 5.5, "slow test: 5.50s > 5.0s"),
        ("tests/unit/risk/test_x.py", "call", "passed", 2.0, None),
        ("tests/unit/risk/test_x.py", "setup", "passed", 9.0, None),
        ("tests/unit/risk/test_x.py", "call", "skipped", 9.0, None),
        ("tests/unit/guards/test_x.py", "call", "passed", 9.0, None),
        ("tests/integration/crash/test_x.py", "call", "passed", 9.0, None),
        ("tests/e2e/test_s01_normal_day.py", "call", "passed", 50.0, None),
        ("deploy/tests/test_x.py", "call", "passed", 50.0, None),
    ],
)
def test_a_slow_pass_is_a_failure(
    path: str, when: Any, outcome: Any, duration: float, expected: str | None
) -> None:
    report = pytest.TestReport(path, ("", 0, ""), {}, outcome, None, when, duration=duration)
    call = SimpleNamespace(excinfo=None)
    hook = pytest_plugin.pytest_runtest_makereport(FakeItem(path), call)  # type: ignore[arg-type]
    next(hook)
    with pytest.raises(StopIteration) as done:
        hook.send(report)
    assert done.value.value is report
    assert (report.outcome, report.longrepr) == (
        ("failed", expected) if expected else (outcome, None)
    )


# --------------------------------------------------------------------------- 자동 픽스처(별도 세션)

PROBE: Final = r"""
import asyncio
import gc
import logging
import os
import socket
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import aiosqlite
import pytest

from kiwoom_agent.core.settings import load_common_settings
from kiwoom_agent.testkit import db
from kiwoom_agent.testkit.guards import CANARY, NetworkBlocked

# 아직 없거나 스텁인 testkit 모듈의 대역. 픽스처가 무엇을 어떤 인자로 부르는지만 본다.
for name, members in {
    "ids": {"SeqIdFactory": lambda: "ids", "SeqRng": lambda: "rng"},
    "harness": {"sim_trader": lambda **options: options},
    "asgi": {"AsgiClient": "client"},
}.items():
    sys.modules[f"kiwoom_agent.testkit.{name}"] = types.SimpleNamespace(**members)
db.trader_settings = lambda root, **values: ("trader", root, values)
db.api_settings = lambda root, **values: ("api", root, values)
db.template_ledger = lambda directory: directory / "template"
db.copy_ledger = lambda template, settings: types.SimpleNamespace(ledger_path=(template, settings))
db.open_database = lambda settings, clock, **options: (settings, clock, options)


def ok_fixtures_delegate(
    tmp_path, canary, ids, rng, make_settings, make_api_settings, ledger_template, ledger_path,
    open_db, sim_trader, asgi_client,
):
    settings = ("trader", tmp_path, {})
    assert (canary, ids, rng, asgi_client) == (CANARY, "ids", "rng", "client")
    assert make_settings(RISK_MAX_POSITIONS=3) == ("trader", tmp_path, {"RISK_MAX_POSITIONS": 3})
    assert make_api_settings() == ("api", tmp_path, {})
    assert ledger_path == (ledger_template, settings)
    assert open_db("clock", connect="c") == (settings, "clock", {"connect": "c"})
    assert sim_trader(seed=1) == {"seed": 1, "tmp_path": tmp_path, "template": ledger_template}


def ok_environment_is_clean():
    assert not {"KIWOOM_ENV", "APP_KEY", "https_proxy", "DATA_DIR"} & os.environ.keys()
    assert os.environ["TZ"] == "Pacific/Kiritimati"


def ok_the_developers_env_file_is_not_read():
    # 작업 디렉터리에 실제 값이 든 `.env`가 있고 셸도 APP_DOTENV를 켜 두었다.
    assert "real-ledger" in Path(".env").read_text("utf-8")
    assert "real-ledger" not in str(load_common_settings().data_dir)
    assert os.environ["APP_DOTENV"] == "false"  # 자식 프로세스가 물려받는 값


def ok_undo_does_not_lift_the_net(monkeypatch, _kia_network):
    monkeypatch.undo()
    assert "KIWOOM_ENV" not in os.environ
    with pytest.raises(NetworkBlocked):
        socket.create_connection(("192.0.2.1", 9), timeout=1)
    assert _kia_network.attempts == ["192.0.2.1:9"]
    _kia_network.attempts.clear()


def bad_network_error_is_swallowed():
    try:
        socket.create_connection(("192.0.2.1", 9), timeout=1)
    except Exception:
        pass


async def bad_connection_is_left_open():
    connection = await aiosqlite.connect(":memory:")
    await connection.execute_fetchall("select 1")


async def bad_task_is_dropped():
    async def wait_forever():
        await asyncio.get_running_loop().create_future()

    asyncio.get_running_loop().create_task(wait_forever())
    await asyncio.sleep(0)
    gc.collect()


async def poll():
    await asyncio.get_running_loop().create_future()


async def bad_task_is_left_running():
    global poller
    poller = asyncio.get_running_loop().create_task(poll(), name="marketdata.poll")
    await asyncio.sleep(0)


async def bad_cancelled_task_is_still_closing():
    async def poll_and_close():
        try:
            await poll()
        finally:
            await poll()

    task = asyncio.get_running_loop().create_task(poll_and_close(), name="marketdata.poll")
    await asyncio.sleep(0)
    task.cancel()


@pytest.fixture
async def service_that_forgets():
    return asyncio.get_running_loop().create_task(poll(), name="marketdata.poll")


def bad_task_is_left_by_a_fixture(service_that_forgets):
    pass


@pytest.fixture
async def service():
    task = asyncio.get_running_loop().create_task(poll())
    yield
    task.cancel()
    await asyncio.wait([task])


async def ok_a_fixture_may_stop_its_task_after_the_test(service):
    pass


async def bad_exception_is_dropped():
    # 순환 안에 있어서, 안전망이 회수할 때 비로소 로그가 난다.
    future = asyncio.get_running_loop().create_future()
    future.set_exception(LookupError("nobody looks"))
    cycle = [future]
    cycle.append(cycle)


def bad_file_is_left_open(tmp_path):
    cycle = [(tmp_path / "x").open("w")]
    cycle.append(cycle)


# 여기부터는 테스트가 끝난 뒤에도 pytest나 로그가 쥐고 있는 것들이다.


def log_a_failure_that_holds_a_file(path):
    def fail():
        cycle = [path.open("w")]
        cycle.append(cycle)
        raise ValueError("inner")

    try:
        fail()
    except ValueError:
        logging.getLogger("kiwoom_agent.x").warning("실패", exc_info=True)


def bad_file_is_held_by_a_log(tmp_path):
    log_a_failure_that_holds_a_file(tmp_path / "x")


@pytest.fixture
def logged_failure(tmp_path):
    log_a_failure_that_holds_a_file(tmp_path / "x")


def bad_file_is_held_by_a_log_of_the_setup(logged_failure):
    pass


@pytest.fixture
def open_file(tmp_path):
    return (tmp_path / "x").open("w")


def bad_file_is_held_by_a_fixture(open_file):
    pass


@pytest.fixture
async def failed_future():
    future = asyncio.get_running_loop().create_future()
    future.set_exception(LookupError("nobody looks"))
    return future


async def bad_exception_is_held_by_a_fixture(failed_future):
    pass


async def bad_two_leaks_are_told_at_once(open_file):
    asyncio.get_running_loop().create_task(poll())


def ok_the_leaks_above_are_not_blamed_on_this():
    pass


# 실패한 테스트가 열어 둔 것은 그 실패의 결과다. 다음 테스트의 누수가 아니다.


def bad_assertion_fails_with_an_open_file(open_file):
    cycle = [open_file]
    cycle.append(cycle)
    assert cycle is None


def ok_after_a_failure():
    pass


@pytest.fixture
def broken_setup(tmp_path):
    cycle = [(tmp_path / "x").open("w")]
    cycle.append(cycle)
    raise RuntimeError("setup")


def bad_setup_fails_with_an_open_file(broken_setup):
    pass


def ok_after_a_failed_setup():
    pass


@pytest.fixture
def broken_teardown(tmp_path):
    cycle = [(tmp_path / "x").open("w")]
    cycle.append(cycle)
    yield
    raise RuntimeError("teardown")


def bad_teardown_fails_with_an_open_file(broken_teardown):
    pass


def ok_after_a_failed_teardown():
    pass


def bad_worker_never_ends():
    # concurrent.futures가 종료할 때 이 스레드를 기다리면 세션을 돌린 쪽의 제한 시간에 걸린다.
    ThreadPoolExecutor(1).submit(threading.Event().wait)


def ok_a_thread_keeps_the_daemon_flag_it_declared():
    seen = []
    for declared in (True, False):
        thread = threading.Thread(
            target=lambda: seen.append(threading.current_thread().daemon), daemon=declared
        )
        thread.start()
        thread.join()
    assert seen == [True, False]


def bad_secret_is_logged():
    logging.getLogger("kiwoom_agent.notify").info("url %s", CANARY["TELEGRAM_BOT_TOKEN"])


def ok_library_info_is_not_collected(log_records):
    logging.getLogger("httpx").info("HTTP Request: POST %s", CANARY["TELEGRAM_BOT_TOKEN"])
    logging.getLogger("httpx").warning("여기부터 모은다")
    assert [record.getMessage() for record in log_records] == ["여기부터 모은다"]


def bad_transaction_is_slow():
    extra = {"event": "db_tx_slow", "elapsed_ms": 1001}
    logging.getLogger("kiwoom_agent.storage").warning("tx", extra=extra)


def ok_logging_is_reconfigured(log_records):
    logging.getLogger().handlers[:] = [logging.NullHandler()]
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.captureWarnings(True)
    logging.getLogger("kiwoom_agent").setLevel(logging.CRITICAL)
    logging.getLogger("kiwoom_agent.notify").propagate = False
    logging.getLogger("kiwoom_agent.notify.telegram").disabled = True
    logging.disable(logging.CRITICAL)
    assert log_records == []


def ok_the_next_test_gets_the_loggers_back(log_records):
    logging.getLogger("kiwoom_agent.notify.telegram").info("다시 보인다")
    assert [record.getMessage() for record in log_records] == ["다시 보인다"]
    kinds = [type(handler).__name__ for handler in logging.getLogger().handlers]
    assert (kinds.count("LogCheck"), kinds.count("NullHandler")) == (1, 0)
    assert logging._warnings_showwarning is None
"""

# 실패해야 하는 테스트 → 보고서에 있어야 하는 말
MUST_FAIL: Final[Mapping[str, str]] = {
    "bad_network_error_is_swallowed": "막힌 네트워크 시도: 192.0.2.1:9",
    "bad_connection_is_left_open": "끝나지 않은 스레드",
    "bad_task_is_dropped": "Task was destroyed but it is pending",
    "bad_task_is_left_running": "끝나지 않은 태스크: marketdata.poll poll ",
    "bad_cancelled_task_is_still_closing": "끝나지 않은 태스크: marketdata.poll ",
    "bad_task_is_left_by_a_fixture": "끝나지 않은 태스크: marketdata.poll poll ",
    "bad_exception_is_dropped": "exception was never retrieved",
    "bad_file_is_left_open": "unclosed file",
    "bad_file_is_held_by_a_log": "unclosed file",
    "bad_file_is_held_by_a_log_of_the_setup": "unclosed file",
    "bad_file_is_held_by_a_fixture": "unclosed file",
    "bad_exception_is_held_by_a_fixture": "exception was never retrieved",
    "bad_two_leaks_are_told_at_once": "unclosed file",  # 태스크 다음에 적힌다
    "bad_assertion_fails_with_an_open_file": "AssertionError",
    "bad_setup_fails_with_an_open_file": "RuntimeError: setup",
    "bad_teardown_fails_with_an_open_file": "RuntimeError: teardown",
    "bad_worker_never_ends": "끝나지 않은 스레드: ThreadPoolExecutor",
    "bad_secret_is_logged": "로그에 비밀 값: logger=kiwoom_agent.notify",
    "bad_transaction_is_slow": "느린 트랜잭션: logger=kiwoom_agent.storage 1001 ms",
}


@pytest.fixture(scope="module")
def probe_session(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """진짜 pytest 세션 하나를 같은 설정으로 돌린 결과: 테스트 이름 → 실패·오류 글(통과면 빈 글)."""
    root = tmp_path_factory.mktemp("probe")
    probe = root / "tests/unit/core/test_probe.py"
    probe.parent.mkdir(parents=True)
    probe.write_text(PROBE, "utf-8")
    (root / ".env").write_text("DATA_DIR=/srv/real-ledger\n", "utf-8")
    shutil.copy2(ROOT / "pyproject.toml", root)
    shutil.copy2(TESTS / "conftest.py", root / "tests")
    result = subprocess.run(
        [
            sys.executable,
            *("-m", "pytest", "-p", "no:cacheprovider", "-o", "python_functions=ok_* bad_*"),
            # 마커는 고르기 전에 붙어 있어야 한다. 늦으면 하나도 골라지지 않는다.
            *("-m", "unit", "--junitxml=report.xml", "-o", "junit_logging=no"),
            f"--basetemp={root / 'tmp'}",
        ],
        cwd=root,
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(ROOT / "src"),
            "TZ": "Pacific/Kiritimati",
            "APP_DOTENV": "true",
            "KIWOOM_ENV": "prod",
            "APP_KEY": "not-a-real-key",
            "DATA_DIR": "/nonexistent",
            "https_proxy": "http://192.0.2.1:9",
        },
        capture_output=True,
        text=True,
        timeout=25,  # 새어 나온 스레드가 프로세스를 붙잡으면 여기서 걸린다
        check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    outcomes: dict[str, str] = {}
    for case in ElementTree.parse(root / "report.xml").iter("testcase"):
        texts = [f"{child.get('message')}\n{child.text}" for child in case]
        outcomes[case.attrib["name"]] = outcomes.get(case.attrib["name"], "") + "\n".join(texts)
    return outcomes


def test_the_net_fails_exactly_the_tests_that_leak(probe_session: Mapping[str, str]) -> None:
    assert set(probe_session) == set(re.findall(r"^(?:async )?def ((?:ok|bad)_\w+)", PROBE, re.M))
    assert {name for name, text in probe_session.items() if text} == set(MUST_FAIL)


@pytest.mark.parametrize(("name", "words"), MUST_FAIL.items())
def test_the_net_says_what_leaked(probe_session: Mapping[str, str], name: str, words: str) -> None:
    assert words in probe_session[name]


# --------------------------------------------------------------------------- testkit/guards.py


@pytest.mark.parametrize(
    ("name", "removed"),
    [
        ("KIWOOM_MOCK_APP_KEY", True),
        ("kiwoom_env", True),
        ("LLM_API_KEY", True),
        ("KIWOOM_MODE", True),
        ("APP_SECRET_MOCK", True),
        ("ANTHROPIC_API_KEY", True),
        ("ANTHROPIC_BASE_URL", True),
        ("ANTHROPIC_AUTH_TOKEN", True),
        ("HTTPS_PROXY", True),
        ("no_proxy", True),
        ("LIVE_TRADING_ACK", True),
        ("STATE_DIR", True),
        ("TZ", False),
        ("PATH", False),
        ("MY_KIWOOM_NOTE", False),
        ("PYTEST_ADDOPTS", False),
    ],
)
def test_scrub_environment(monkeypatch: pytest.MonkeyPatch, name: str, removed: bool) -> None:
    monkeypatch.setenv(name, "value")
    with pytest.MonkeyPatch.context() as patch:
        gone = guards.scrub_environment(patch)
        assert (name in gone, name in os.environ) == (removed, not removed)
    assert os.environ[name] == "value"


def test_scrub_environment_turns_the_env_file_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """변수만 지우면 설정 로더가 작업 디렉터리의 `.env`에서 실제 키를 읽는다."""
    monkeypatch.setenv("APP_DOTENV", "true")
    with pytest.MonkeyPatch.context() as patch:
        assert guards.scrub_environment(patch) == ()
        assert os.environ["APP_DOTENV"] == "false"
    assert os.environ["APP_DOTENV"] == "true"


@pytest.fixture
def reached(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """진짜 소켓 자리에 선 기록기. 차단기를 지나온 호출만 여기에 남는다."""
    seen: list[object] = []

    def record(result: object) -> Callable[..., object]:
        def call(*arguments: object) -> object:
            seen.append(arguments[-1] if len(arguments) == 2 else arguments)
            return result

        return call

    def connect(sock: socket.socket, address: object) -> None:
        seen.append(address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect)
    monkeypatch.setattr(socket, "getaddrinfo", record([]))
    return seen


@pytest.mark.parametrize(
    ("family", "address", "blocked"),
    [
        (socket.AF_INET, ("127.0.0.1", 80), None),
        (socket.AF_INET, ("127.9.9.9", 80), None),
        (socket.AF_INET, ("localhost", 80), None),
        (socket.AF_INET6, ("::1", 80, 0, 0), None),
        (socket.AF_UNIX, "/tmp/some.sock", None),
        (socket.AF_INET, ("192.0.2.1", 9), "192.0.2.1:9"),
        (socket.AF_INET, ("0.0.0.0", 80), "0.0.0.0:80"),
        (socket.AF_INET, ("api.example.com", 443), "api.example.com:443"),
        (socket.AF_INET, ("localhost.example.com", 443), "localhost.example.com:443"),
        (socket.AF_INET6, ("2001:db8::1", 443, 0, 0), "2001:db8::1:443"),
    ],
)
@pytest.mark.parametrize("method", ["connect", "connect_ex"])
def test_block_network_connections(
    monkeypatch: pytest.MonkeyPatch,
    reached: list[object],
    method: str,
    family: int,
    address: object,
    blocked: str | None,
) -> None:
    log = guards.block_network(monkeypatch)
    # 소켓은 열지 않는다. 차단기가 보는 것은 주소 체계뿐이고, IPv6이 없는 기계에서도 돌아야 한다.
    sock, call = SimpleNamespace(family=family), getattr(socket.socket, method)
    if blocked is None:
        call(sock, address)
    else:
        with pytest.raises(guards.NetworkBlocked, match="막혀 있다") as raised:
            call(sock, address)
        assert not isinstance(raised.value, OSError)
    assert reached == ([address] if blocked is None else [])
    assert log.attempts == ([blocked] if blocked else [])


@pytest.mark.parametrize(
    ("host", "blocked"),
    [
        ("localhost", None),
        (b"localhost", None),
        ("127.0.0.1", None),
        ("api.example.com", "api.example.com:80"),
        (b"api.example.com", "api.example.com:80"),
        ("192.0.2.1", "192.0.2.1:80"),
        # 모든 인터페이스에 여는 서버
        (None, "None:80"),
        ("", "'':80"),
    ],
)
def test_block_network_names(
    monkeypatch: pytest.MonkeyPatch, reached: list[object], host: object, blocked: str | None
) -> None:
    log = guards.block_network(monkeypatch)
    if blocked is None:
        assert socket.getaddrinfo(host, 80) == []  # type: ignore[arg-type]
    else:
        with pytest.raises(guards.NetworkBlocked):
            socket.getaddrinfo(host, 80)  # type: ignore[arg-type]
    assert len(reached) == (blocked is None)
    assert log.attempts == ([blocked] if blocked else [])


async def test_eventually_returns_when_the_predicate_turns_true() -> None:
    answers = iter([False, False, True])
    await guards.eventually(lambda: next(answers), interval_s=0)
    assert next(answers, "all asked") == "all asked"


async def test_eventually_awaits_an_async_predicate() -> None:
    answers = iter([False, True])

    async def ask() -> bool:
        return next(answers)

    await guards.eventually(ask, interval_s=0)
    assert next(answers, "all asked") == "all asked"


async def _never() -> bool:
    await asyncio.get_running_loop().create_future()
    return True


@pytest.mark.parametrize("pred", [lambda: False, _never])
async def test_eventually_gives_up_at_the_deadline(
    pred: Callable[[], bool | Awaitable[bool]],
) -> None:
    with pytest.raises(AssertionError, match=r"^주문이 접수된다$"):
        await guards.eventually(pred, timeout_s=0, what="주문이 접수된다")


async def test_eventually_does_not_hide_the_predicates_own_timeout() -> None:
    async def broken() -> bool:
        raise TimeoutError("inner")

    with pytest.raises(TimeoutError, match="inner"):
        await guards.eventually(broken)


def test_leak_check_names_only_threads_that_stay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guards, "LEAK_JOIN_BUDGET_S", 0.0)
    release = threading.Event()
    older = threading.Thread(target=release.wait, name="older")
    older.start()
    check = guards.LeakCheck()
    threads = [
        threading.Thread(target=release.wait, name=name)
        for name in ("left-behind", "pytest_timeout tests/x.py::test_y", "pydevd.Writer")
    ]
    for thread in threads:
        thread.start()
    try:
        assert check.problems() == ["끝나지 않은 스레드: left-behind"]
    finally:
        release.set()
        for thread in (older, *threads):
            thread.join()
    assert check.problems() == []


def _record(
    message: str = "주문 접수",
    *arguments: object,
    logger: str = "kiwoom_agent.execution",
    level: int = logging.WARNING,
    error: BaseException | None = None,
    **extra: object,
) -> logging.LogRecord:
    exc_info = (type(error), error, None) if error else None
    return logging.getLogger(logger).makeRecord(
        logger, level, "x.py", 1, message, arguments, exc_info, extra=extra
    )


SECRET: Final = guards.CANARY["KIWOOM_MOCK_APP_SECRET"]


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (_record(f"key={SECRET}"), "비밀"),
        (_record("key=%s", SECRET), "비밀"),
        (_record("headers=%r", {"x": SECRET}), "비밀"),
        (_record("서식과 인자가 %d 어긋남", SECRET), "비밀"),
        (_record(request={"body": [SECRET]}), "비밀"),
        (_record(event=f"failed {SECRET}"), "비밀"),
        (_record(error=ValueError(f"거부: {SECRET}")), "비밀"),
        (_record("Task was destroyed but it is pending!", logger="asyncio", level=40), "떠도는"),
        (_record("Future exception was never retrieved", logger="asyncio", level=40), "떠도는"),
        (_record(event="db_tx_slow", elapsed_ms=1001), "느린"),
        (_record(event="db_tx_slow", elapsed_ms=1000), None),
        (_record(event="http_slow", elapsed_ms=5000), None),
        (_record("Unclosed connection", logger="asyncio", level=40), None),
        (_record("Task was destroyed but it is pending!", logger="kiwoom_agent.obs"), None),
        (_record("key=***", body="CANARY"), None),
        (_record(error=ValueError("거부")), None),
    ],
)
def test_log_check(record: logging.LogRecord, expected: str | None) -> None:
    check = guards.LogCheck()
    check.handle(record)
    problems = check.problems()
    assert len(problems) == (expected is not None)
    assert all(expected in problem and SECRET not in problem for problem in problems if expected)


def test_log_check_points_at_the_source_of_a_leak() -> None:
    check = guards.LogCheck()
    check.handle(_record("%s", SECRET, logger="kiwoom_agent.broker.http", event="http_request"))
    assert check.problems() == [
        "로그에 비밀 값: logger=kiwoom_agent.broker.http event=http_request "
        "설정=KIWOOM_MOCK_APP_SECRET"
    ]


def test_canaries_do_not_hide_one_another() -> None:
    values = list(guards.CANARY.values())
    assert not [(a, b) for a in values for b in values if a is not b and a in b]
    with pytest.raises(TypeError):
        guards.CANARY["KIWOOM_MOCK_APP_KEY"] = "x"  # type: ignore[index]

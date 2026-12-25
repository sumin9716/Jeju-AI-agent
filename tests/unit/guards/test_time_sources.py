"""시간·난수·스레드·태스크를 어디서 얻는가(testing.md 3.4.2절, 아키텍처 5.1절).

서비스 코드가 포트를 거치지 않고 시계를 읽으면 가상 하루가 깨지고, 같은 seed가 같은 원장을 만들지
못한다. ruff의 `TID251`이 `src/`에서 같은 이름을 막지만, 별칭이 붙은 메서드 호출과 `tests/`는 보지
못한다. 허용 표가 유일한 예외 목록이고 `pyproject.toml`의 `TID251` 예외와 같아야 한다.
"""

import ast
import tomllib
from collections import defaultdict
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Final

import pytest

ROOT: Final = Path(__file__).resolve().parents[3]
SRC_PREFIX: Final = "src/kiwoom_agent/"

TIME_CALLS: Final = frozenset(
    {
        "datetime.datetime.now",
        "datetime.datetime.utcnow",
        "datetime.datetime.today",
        "datetime.date.today",
        "time.time",
        "time.time_ns",
        "time.monotonic",
        "time.monotonic_ns",
        "time.perf_counter",
        "time.sleep",
        "asyncio.wait_for",
        "asyncio.timeout",
        "asyncio.timeout_at",
    }
)
TIMER_METHODS: Final = frozenset({"call_later", "call_at"})
RANDOM_CALLS: Final = frozenset({"uuid.uuid1", "uuid.uuid4", "os.urandom"})
TASK_CALLS: Final = frozenset({"asyncio.create_task", "asyncio.ensure_future"})

ADVICE: Final[Mapping[str, str]] = {
    "TIME": "주입된 Clock(실제 시간이면 WallClock, 테스트면 SystemClock())을 쓴다",
    "THREAD": "블로킹 작업은 허용된 어댑터 안에서만 스레드로 보낸다",
    "RANDOM": "주입된 IdFactory·Rng를 쓴다",
    "TASK": "TaskGroup이나 runtime/tasks.py의 Supervisor가 태스크의 주인이 된다",
}

# 그룹마다 면제되는 파일(src/kiwoom_agent/ 기준). testkit/**과 app/simday.py는 어디에도 없다.
ALLOWED: Final[Mapping[str, tuple[str, ...]]] = {
    "TIME": (
        "core/clock.py",
        "runtime/watchdog.py",
        "runtime/heartbeat.py",
        "app/lifecycle.py",
        "app/healthcheck.py",
        "api/**",
        "vtime/**",
        "sim/front_server.py",
        "broker/kiwoom/http.py",
        "broker/kiwoom/ws.py",
        "notify/telegram_client.py",
        "llm/anthropic_model.py",
        "llm/openai_compat.py",
    ),
    "THREAD": (
        "storage/**",
        "broker/starterkit/adapter.py",
        "llm/kit_model.py",
        "api/auth.py",
        "runtime/watchdog.py",
        "vtime/tracked_sqlite.py",
    ),
    "RANDOM": ("core/ids.py", "api/auth.py"),
    "TASK": ("runtime/tasks.py", "vtime/**", "core/clock.py"),
}
# tests/에는 TIME만 적용한다. 가상 시계 자체의 시험만 실제 시간 함수를 비교 대상으로 부른다.
TESTS_EXEMPT: Final = "tests/unit/vtime/"

type Aliases = Mapping[str, frozenset[str]]


# --------------------------------------------------------------------------- 호출 읽기


def _aliases(tree: ast.Module) -> Aliases:
    """이 파일의 이름 → 그 이름이 가리킬 수 있는 점 이름들(`dt` → `datetime.datetime`)."""
    names: dict[str, set[str]] = defaultdict(set)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                # `import concurrent.futures`는 맨 앞 이름만 묶는다.
                bound = alias.asname or alias.name.partition(".")[0]
                names[bound].add(alias.name if alias.asname else bound)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            for alias in node.names:
                names[alias.asname or alias.name].add(f"{node.module}.{alias.name}")
    return {name: frozenset(targets) for name, targets in names.items()}


def _dotted(node: ast.expr, aliases: Aliases) -> frozenset[str]:
    """`dt.now` → {`datetime.datetime.now`}. import에서 온 이름이 아니면 비어 있다."""
    attributes: list[str] = []
    while isinstance(node, ast.Attribute):
        attributes.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return frozenset()
    tail = "".join(f".{name}" for name in reversed(attributes))
    return frozenset(f"{base}{tail}" for base in aliases.get(node.id, frozenset()))


def banned_uses(tree: ast.Module) -> Iterator[tuple[int, str, str]]:
    """(줄, 그룹, 표기)."""
    aliases = _aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            groups = {_named_group(name, node) for name in _dotted(node.func, aliases)}
            groups.add(_method_group(node.func))
            for group in sorted(group for group in groups if group):
                yield node.lineno, group, f"{ast.unparse(node.func)}(…)"
        elif isinstance(node, ast.ClassDef):
            # Thread를 상속해도 스레드의 주인이 되는 것은 같다.
            for base in node.bases:
                if any(_is_thread(name) for name in _dotted(base, aliases)):
                    yield node.lineno, "THREAD", f"class {node.name}({ast.unparse(base)})"


def _named_group(name: str, call: ast.Call) -> str | None:
    if name in TIME_CALLS or (name == "asyncio.sleep" and not _is_zero(call)):
        return "TIME"
    if name == "asyncio.to_thread" or _is_thread(name):
        return "THREAD"
    if name in TASK_CALLS:
        return "TASK"
    seeded = name == "random.Random" and bool(call.args or call.keywords)
    if name in RANDOM_CALLS or (name.startswith(("random.", "secrets.")) and not seeded):
        return "RANDOM"
    return None


def _is_zero(call: ast.Call) -> bool:
    """`asyncio.sleep(0)`은 양보이지 시간이 아니다."""
    delay = next(iter(call.args), None) or next(
        (keyword.value for keyword in call.keywords if keyword.arg == "delay"), None
    )
    return (
        isinstance(delay, ast.Constant) and type(delay.value) in (int, float) and delay.value == 0
    )


def _is_thread(name: str) -> bool:
    return name in {"threading.Thread", "threading.Timer"} or (
        name.startswith("concurrent.futures.") and name.endswith("Executor")
    )


def _method_group(func: ast.expr) -> str | None:
    """수신자의 형을 몰라도 이름으로 알 수 있는 루프 메서드."""
    if not isinstance(func, ast.Attribute):
        return None
    receiver = func.value.func if isinstance(func.value, ast.Call) else func.value
    name = (
        receiver.attr
        if isinstance(receiver, ast.Attribute)
        else receiver.id
        if isinstance(receiver, ast.Name)
        else ""
    )
    if func.attr in TIMER_METHODS:
        return "TIME"
    if func.attr == "run_in_executor" and name != "super":
        return "THREAD"
    if func.attr == "create_task" and (name == "loop" or name.endswith("_loop")):
        return "TASK"
    return None


# --------------------------------------------------------------------------- 규칙


def violations(path: str, source: str) -> list[str]:
    """`path`는 저장소 기준. 돌려주는 것은 `"<경로>:<줄> <그룹> <설명>"`."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"{path}:{error.lineno} SYNTAX {error.msg}"]
    return [
        f"{path}:{line} {group} {shown} — {ADVICE[group]}"
        for line, group, shown in sorted(banned_uses(tree))
        if not _exempt(path, group)
    ]


def _exempt(path: str, group: str) -> bool:
    if path.startswith("tests/"):
        return group != "TIME" or path.startswith(TESTS_EXEMPT)
    inside = path.removeprefix(SRC_PREFIX)
    return any(
        inside.startswith(pattern.removesuffix("**"))
        if pattern.endswith("/**")
        else inside == pattern
        for pattern in ALLOWED[group]
    )


# --------------------------------------------------------------------------- 저장소 검사


def test_the_repository_takes_time_and_randomness_from_ports() -> None:
    files = [*(ROOT / SRC_PREFIX).rglob("*.py"), *(ROOT / "tests").rglob("*.py")]
    found = [
        problem
        for path in sorted(files)
        for problem in violations(path.relative_to(ROOT).as_posix(), path.read_text("utf-8"))
    ]
    assert not found, "\n" + "\n".join(found)


def test_ruff_exempts_exactly_the_allowed_files() -> None:
    ignores = _ruff_lint()["per-file-ignores"]
    exempt = [
        path.removeprefix(SRC_PREFIX)
        for path, rules in ignores.items()
        if "TID251" in rules and path.startswith("src/")
    ]
    assert exempt == list(dict.fromkeys(path for paths in ALLOWED.values() for path in paths))


def test_ruff_bans_only_names_this_guard_also_catches() -> None:
    """두 검사가 갈라지면 한쪽 예외만 고친 코드가 통과한다."""
    banned = _ruff_lint()["flake8-tidy-imports"]["banned-api"]
    missed = [
        name
        for name in banned
        if not violations(
            f"{SRC_PREFIX}risk/rules.py", f"import {name.partition('.')[0]}\n{name}()"
        )
    ]
    assert len(banned) == 29
    assert not missed


def _ruff_lint() -> dict[str, dict[str, dict[str, object]]]:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    lint: dict[str, dict[str, dict[str, object]]] = config["tool"]["ruff"]["lint"]
    return lint


# --------------------------------------------------------------------------- 가드 자신의 검사

# (소스, 기대하는 그룹). None이면 통과해야 한다. 아무 면제도 없는 파일에서 본다.
CASES: Final[tuple[tuple[str, str | None], ...]] = (
    # TIME
    ("from datetime import UTC, datetime\ndatetime.now(UTC)", "TIME"),
    ("from datetime import datetime as dt\ndt.utcnow()", "TIME"),
    ("import datetime\ndatetime.datetime.today()", "TIME"),
    ("import datetime as d\nd.date.today()", "TIME"),
    ("import time as t\nt.time()", "TIME"),
    ("import time\ntime.time_ns()", "TIME"),
    ("from time import monotonic\nmonotonic()", "TIME"),
    ("import time\ntime.monotonic_ns()", "TIME"),
    ("import time\ntime.perf_counter()", "TIME"),
    ("def f():\n    import time\n    time.sleep(1)", "TIME"),
    ("import asyncio\nasyncio.sleep(1)", "TIME"),
    ("from asyncio import sleep\nsleep(delay)", "TIME"),
    ("from asyncio import sleep as nap\nnap(delay=0.1)", "TIME"),
    ("import asyncio\nasyncio.wait_for(task, 1)", "TIME"),
    ("import asyncio\nasyncio.timeout(1)", "TIME"),
    ("import asyncio\nasyncio.timeout_at(when)", "TIME"),
    ("loop.call_later(1, f)", "TIME"),
    ("self._anything.call_at(when, f)", "TIME"),
    ("import asyncio\nasyncio.sleep(0)", None),
    ("from asyncio import sleep\nsleep(delay=0.0)", None),
    ("from datetime import datetime\ndatetime.fromisoformat(text)", None),
    ("self._clock.now()\nclock.monotonic()\nclock.sleep(5)\nclock.wait_for(task, 1)", None),
    ("time.time()", None),  # import하지 않은 이름은 다른 객체다
    # THREAD
    ("import asyncio\nasyncio.to_thread(f)", "THREAD"),
    ("loop.run_in_executor(None, f)", "THREAD"),
    ("import asyncio\nasyncio.get_running_loop().run_in_executor(None, f)", "THREAD"),
    ("import threading\nthreading.Thread(target=f)", "THREAD"),
    ("from threading import Thread as T\nT(target=f)", "THREAD"),
    ("import threading\nthreading.Timer(1, f)", "THREAD"),
    ("import threading\nclass Worker(threading.Thread): ...", "THREAD"),
    ("from concurrent.futures import ThreadPoolExecutor\nThreadPoolExecutor(1)", "THREAD"),
    ("import concurrent.futures\nconcurrent.futures.ProcessPoolExecutor()", "THREAD"),
    ("super().run_in_executor(None, f)", None),
    ("import threading\nthreading.Lock()\nthreading.current_thread()", None),
    # RANDOM
    ("import random\nrandom.random()", "RANDOM"),
    ("from random import shuffle\nshuffle(items)", "RANDOM"),
    ("import random\nrandom.Random()", "RANDOM"),
    ("import random\nrandom.SystemRandom()", "RANDOM"),
    ("import uuid\nuuid.uuid4()", "RANDOM"),
    ("from uuid import uuid1\nuuid1()", "RANDOM"),
    ("import os\nos.urandom(8)", "RANDOM"),
    ("import secrets\nsecrets.token_hex(8)", "RANDOM"),
    ("import random\nrng = random.Random(7)\nrng.random()", None),
    ("import uuid\nuuid.UUID(text)", None),
    # TASK
    ("import asyncio\nasyncio.create_task(work())", "TASK"),
    ("from asyncio import ensure_future\nensure_future(work())", "TASK"),
    ("loop.create_task(work())", "TASK"),
    ("self._loop.create_task(work())", "TASK"),
    ("import asyncio\nasyncio.get_running_loop().create_task(work())", "TASK"),
    ("tg.create_task(work())\nself._tasks.create_task(work())", None),
)


@pytest.mark.parametrize(("source", "group"), CASES)
def test_each_group_catches_and_passes(source: str, group: str | None) -> None:
    found = violations(f"{SRC_PREFIX}risk/rules.py", source)
    assert [line.split()[1] for line in found] == ([group] if group else []), found


SAMPLES: Final[Mapping[str, str]] = {
    "TIME": "import time\ntime.time()",
    "THREAD": "import asyncio\nasyncio.to_thread(f)",
    "RANDOM": "import uuid\nuuid.uuid4()",
    "TASK": "import asyncio\nasyncio.create_task(work())",
}


@pytest.mark.parametrize(
    ("path", "caught"),
    [
        (f"{SRC_PREFIX}core/clock.py", {"THREAD", "RANDOM"}),
        (f"{SRC_PREFIX}core/ids.py", {"TIME", "THREAD", "TASK"}),
        (f"{SRC_PREFIX}storage/repos/orders.py", {"TIME", "RANDOM", "TASK"}),
        (f"{SRC_PREFIX}api/auth.py", {"TASK"}),
        (f"{SRC_PREFIX}api/routes/orders.py", {"THREAD", "RANDOM", "TASK"}),
        (f"{SRC_PREFIX}vtime/loop.py", {"THREAD", "RANDOM"}),
        (f"{SRC_PREFIX}runtime/tasks.py", {"TIME", "THREAD", "RANDOM"}),
        (f"{SRC_PREFIX}risk/rules.py", {"TIME", "THREAD", "RANDOM", "TASK"}),
        # 면제가 없다: 실제 시간이 필요하면 SystemClock()을 부른다
        (f"{SRC_PREFIX}testkit/guards.py", {"TIME", "THREAD", "RANDOM", "TASK"}),
        (f"{SRC_PREFIX}app/simday.py", {"TIME", "THREAD", "RANDOM", "TASK"}),
        ("tests/unit/risk/test_rules.py", {"TIME"}),
        ("tests/integration/crash/test_kill.py", {"TIME"}),
        ("tests/unit/vtime/test_clock.py", set()),
    ],
)
def test_exemptions_are_per_group(path: str, caught: set[str]) -> None:
    assert {group for group, source in SAMPLES.items() if violations(path, source)} == caught


def test_a_violation_names_the_file_line_and_way_out() -> None:
    source = "import time\n\ntime.sleep(1)\n"
    [problem] = violations(f"{SRC_PREFIX}risk/rules.py", source)
    assert problem.startswith("src/kiwoom_agent/risk/rules.py:3 TIME time.sleep(…)")
    assert "Clock" in problem


def test_a_half_written_file_is_reported_not_raised() -> None:
    [problem] = violations(f"{SRC_PREFIX}risk/rules.py", "def f(:\n")
    assert problem.startswith("src/kiwoom_agent/risk/rules.py:1 SYNTAX")

"""한 모듈 규칙(W-1): 키움 와이어 이름은 `broker/kiwoom/spec.py`에만 있다(testing.md 3.4.3절).

공식 스펙을 확인하기 전이라 와이어 이름은 전부 바뀔 수 있다. 한 파일에만 있어야 한 번에 고친다.
이 파일도 검사 대상이다. 예시 이름은 이어 붙여 만들어 자기 자신에게 걸리지 않게 한다.
"""

import ast
import enum
import importlib
import importlib.util
import pkgutil
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from pydantic import BaseModel

import kiwoom_agent.core
from kiwoom_agent.core.settings import setting_names

ROOT: Final = Path(__file__).resolve().parents[3]
SPEC: Final = "kiwoom_agent.broker.kiwoom.spec"

# 와이어 이름을 알아도 되는 곳: 어댑터, 시뮬레이터, 그 둘의 테스트
MAY_KNOW: Final = (
    "src/kiwoom_agent/broker/kiwoom/",
    "src/kiwoom_agent/sim/",
    "tests/unit/broker/",
    "tests/unit/sim/",
    "tests/integration/kiwoom_http/",
    "tests/integration/kiwoom_ws/",
)
# 아키텍처 2.3절 W-1의 두 식. TR id는 주석과 독스트링에도 쓰지 않는다. ASCII가 아니면 한글도 낱말
# 글자로 쳐서, 조사가 붙은 "<TR id>으로" 앞뒤에 `\b`가 생기지 않는다.
TR_ID: Final = re.compile(r"\bk[at]\d{5}\b|\bau1000\d\b", re.ASCII)


# --------------------------------------------------------------------------- 와이어 이름 모으기


def wire_names() -> frozenset[str]:
    """`spec.ALL_WIRE_NAMES`. 모듈이 아직 없으면 비어 있다(그때는 정규식 검사만 한다)."""
    if importlib.util.find_spec(SPEC) is None:
        return frozenset()
    # 있는데 import가 안 되거나 집합이 없으면 그대로 실패한다. 검사가 조용히 약해지면 안 된다.
    names: frozenset[str] = importlib.import_module(SPEC).ALL_WIRE_NAMES
    return names


def core_words() -> frozenset[str]:
    """core가 쓰는 낱말. core는 정의상 와이어를 모르므로, 겹치는 이름은 일반 낱말이다."""
    words = {name.lower() for name in setting_names()}
    for info in pkgutil.iter_modules(kiwoom_agent.core.__path__):
        module = importlib.import_module(f"kiwoom_agent.core.{info.name}")
        for value in vars(module).values():
            if isinstance(value, type) and issubclass(value, BaseModel):
                words.update(value.model_fields)
            elif isinstance(value, type) and issubclass(value, enum.Enum):
                words.update(str(member.value) for member in value)
    return frozenset(words)


# --------------------------------------------------------------------------- 규칙


def in_scope(path: str) -> bool:
    return "__pycache__" not in path and not path.startswith(MAY_KNOW)


def violations(path: str, text: str, names: frozenset[str]) -> list[str]:
    """`path`는 저장소 기준. 돌려주는 것은 `"<경로>:<줄> W-1 <설명>"`."""
    found = [
        (number, f"TR id {match}")
        for number, line in enumerate(text.splitlines(), start=1)
        for match in TR_ID.findall(line)
    ]
    if path.endswith(".py"):
        found += [
            (line, f"와이어 이름 {value!r}") for line, value in _literals(text) if value in names
        ]
    return [f"{path}:{line} W-1 {what}: spec.py의 상수로 옮긴다" for line, what in sorted(found)]


def _literals(source: str) -> Iterator[tuple[int, str]]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return  # 문법 오류는 계층 가드가 보고한다
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value


# --------------------------------------------------------------------------- 저장소 검사


def test_wire_names_live_in_one_module(capsys: pytest.CaptureFixture[str]) -> None:
    names, words = wire_names(), core_words()
    if common := sorted(names & words):
        # 검사에서 빠지는 이름은 눈에 보여야 한다. 하나씩 늘어 가드가 비는 일을 막는다.
        with capsys.disabled():
            print(f"\nW-1: core의 낱말과 겹쳐 검사하지 않는 와이어 이름: {', '.join(common)}")
    files = [
        (path, path.relative_to(ROOT).as_posix())
        for top in ("src/kiwoom_agent", "tests")
        for path in sorted((ROOT / top).rglob("*"))
        if path.is_file()
    ]
    found = [
        problem
        for path, relative in files
        if in_scope(relative)
        for problem in violations(relative, path.read_text("utf-8", "replace"), names - words)
    ]
    assert not found, "\n" + "\n".join(found)


def test_the_full_check_is_on_once_the_spec_exists() -> None:
    exists = (ROOT / "src/kiwoom_agent/broker/kiwoom/spec.py").exists()
    assert bool(wire_names() - core_words()) == exists


# --------------------------------------------------------------------------- 가드 자신의 검사

NAMES: Final = frozenset({"wire_field_a", "/wire/path"})
QUERY_TR: Final = "ka" + "10001"
ORDER_TR: Final = "kt" + "10000"
TOKEN_TR: Final = "au" + "10001"


@pytest.mark.parametrize(
    ("path", "text", "lines"),
    [
        # 문자열 리터럴 전체가 이름과 같다
        ("src/kiwoom_agent/risk/rules.py", "x = 1\nkey = 'wire_field_a'", [2]),
        ("src/kiwoom_agent/risk/rules.py", "row = {'wire_field_a': 1, '/wire/path': 2}", [1, 1]),
        ("src/kiwoom_agent/risk/rules.py", "url = f'{base}/wire/path'", [1]),
        ("src/kiwoom_agent/risk/rules.py", "match k:\n    case 'wire_field_a': ...", [2]),
        ("tests/contract/kiwoom/test_x.py", "assert 'wire_field_a' in body", [1]),
        # 이름의 일부이거나 문자열이 아니면 통과한다
        ("src/kiwoom_agent/risk/rules.py", "key = 'wire_field_a_total'", []),
        ("src/kiwoom_agent/risk/rules.py", "wire_field_a = 1  # wire_field_a", []),
        ("tests/contract/kiwoom/body.json", '{"wire_field_a": 1}', []),
        # TR id는 어디에 있든 걸린다
        ("src/kiwoom_agent/risk/rules.py", f"# {QUERY_TR}으로 조회한다", [1]),
        ("src/kiwoom_agent/risk/rules.py", f'"""{ORDER_TR} 주문."""', [1]),
        ("src/kiwoom_agent/storage/migrations/0001.sql", f"\n-- {TOKEN_TR}\n", [2]),
        ("tests/contract/kiwoom/body.json", f'{{"id": "{QUERY_TR}"}}', [1]),
        ("src/kiwoom_agent/risk/rules.py", f"def f(:  # {QUERY_TR}", [1]),
        ("src/kiwoom_agent/risk/rules.py", f"a = 'x{QUERY_TR}'  # {QUERY_TR}9 ka1000", []),
    ],
)
def test_each_form_is_caught_or_passed(path: str, text: str, lines: list[int]) -> None:
    found = violations(path, text, NAMES)
    assert [int(line.split(" ")[0].rpartition(":")[2]) for line in found] == lines, found


@pytest.mark.parametrize(
    ("path", "checked"),
    [
        ("src/kiwoom_agent/core/settings.py", True),
        ("src/kiwoom_agent/broker/resilience/limiter.py", True),
        ("src/kiwoom_agent/broker/factory.py", True),
        ("tests/contract/kiwoom/test_catalogue.py", True),
        ("tests/e2e/test_s01_normal_day.py", True),
        ("tests/unit/guards/test_wire_names.py", True),
        ("src/kiwoom_agent/broker/kiwoom/codec.py", False),
        ("src/kiwoom_agent/sim/rest_handlers.py", False),
        ("tests/unit/broker/test_spec.py", False),
        ("tests/unit/sim/test_model.py", False),
        ("tests/integration/kiwoom_ws/test_reconnect.py", False),
        ("src/kiwoom_agent/risk/__pycache__/rules.cpython-313.pyc", False),
    ],
)
def test_only_the_adapter_and_the_simulator_may_know(path: str, checked: bool) -> None:
    assert in_scope(path) is checked


def test_core_words_cover_fields_enum_values_and_settings() -> None:
    assert {"symbol", "live", "kiwoom_env"} <= core_words()

"""SQL 등록부와 행 ↔ 모델 변환(storage.md 2장, 5.6절).

원장에 보내는 문장은 전부 여기 등록된 것이다. 등록은 모듈 import 때 일어나므로 규칙을 어긴 문장은
프로세스가 뜨기 전에 드러나고, `Database.open`과 계약 테스트가 모든 문장의 실행 계획을 한자리에서
검사할 수 있다.
"""

import base64
import json
import re
import sqlite3
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any, Final, Literal

from pydantic import BaseModel, ValidationError

from kiwoom_agent.core.about import PAGE_LIMIT_MAX
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.timeutil import utc_text
from kiwoom_agent.storage.migrate import EXPECTED_TABLES

type Param = str | int | None  # bool은 0/1로 저장된다
type Row = Mapping[str, Any]
type StatementKind = Literal["select", "insert", "update", "delete"]

CURSOR_MAX_CHARS: Final = 256

# --------------------------------------------------------------------------- 테이블의 주인

_TABLES_BY_OWNER: Final[Mapping[str, tuple[str, ...]]] = {
    "kv": ("kv", "runtime_settings", "trading_state"),
    "commands": ("commands", "audit_log", "auth_sessions"),
    "ops": ("heartbeats", "scheduler_runs", "process_starts", "artifacts"),
    "eventlog": ("events",),
    "notifications": ("notifications",),
    "reference": (
        "instruments",
        "market_calendar_years",
        "market_days",
        "fee_schedules",
        "tax_schedules",
        "watchlist_entries",
    ),
    "intents": ("order_intents", "risk_verdicts"),
    "approvals": ("approvals",),
    "orders": ("orders", "order_actions", "fills"),
    "positions": ("positions", "position_plans", "position_plan_events"),
    "account": (
        "account_snapshots",
        "equity_snapshots",
        "reconcile_runs",
        "reconcile_diffs",
        "ledger_adjustments",
        "symbol_blocks",
        "foreign_orders",
        "daily_summaries",
    ),
    "agent": (
        "agent_runs",
        "context_snapshots",
        "decisions",
        "decision_items",
        "decision_outcomes",
    ),
    "llm_calls": ("llm_calls", "prompt_versions"),
    "reports": ("daily_reports",),
    "marketdata": ("quotes_latest", "bars"),
    "brokerlog": ("broker_calls", "ws_raw_events", "conformance_runs", "conformance_findings"),
}

# 테이블 → 그 테이블에 쓰는 유일한 모듈.
TABLE_OWNER: Final[Mapping[str, str]] = MappingProxyType(
    {table: owner for owner, tables in _TABLES_BY_OWNER.items() for table in tables}
)

# 보존 정리(`backup`)가 지울 수 있는 테이블. 거래·판단·감사 기록은 여기 없다.
RETENTION_TABLES: Final[frozenset[str]] = frozenset(
    {
        "events",
        "notifications",
        "scheduler_runs",
        "auth_sessions",
        "equity_snapshots",
        "account_snapshots",
        "bars",
        "ws_raw_events",
        "broker_calls",
    }
)

# 표의 주인이 아니지만 문장을 등록하는 모듈: 보존 정리와 읽기 모델.
_BACKUP: Final = "backup"
_READMODELS: Final = "readmodels"
_OWNERS: Final[frozenset[str]] = frozenset({*_TABLES_BY_OWNER, _BACKUP, _READMODELS})


def _check_coverage() -> None:
    """스키마가 바뀌었는데 이 표를 고치지 않았으면 import를 막는다."""
    # schema_migrations에는 주인이 없다. migrate.py만 쓴다.
    differing = {*TABLE_OWNER, "schema_migrations"} ^ set(EXPECTED_TABLES)
    if differing:
        raise ContractError(f"TABLE_OWNER가 스키마와 다릅니다: {', '.join(sorted(differing))}")


_check_coverage()


# --------------------------------------------------------------------------- 등록


@dataclass(frozen=True, slots=True)
class Stmt:
    """등록된 SQL 문장. `register`만 만든다."""

    name: str
    sql: str
    kind: StatementKind
    params: frozenset[str]
    writes: frozenset[str]
    upsert: bool
    index: str | None
    scan_ok: bool
    owner: str
    returning: bool


_REGISTRY: dict[str, Stmt] = {}

_KINDS: Final[tuple[StatementKind, ...]] = ("select", "insert", "update", "delete")
_NAME: Final = re.compile(r"([a-z][a-z0-9_]*)\.[a-z][a-z0-9_]*")
_LITERAL_OR_COMMENT: Final = re.compile(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/", re.DOTALL)
_PARAM: Final = re.compile(r":([A-Za-z_]\w*)")
_HEAD: Final = re.compile(
    r"(?P<select>SELECT|WITH)\b"
    r"|INSERT\s+INTO\s+(?P<insert>\w+)"
    r"|UPDATE\s+(?P<update>\w+)"
    r"|DELETE\s+FROM\s+(?P<delete>\w+)",
    re.IGNORECASE,
)
_WRITE_WORD: Final = re.compile(r"\b(?:INSERT|UPDATE|DELETE)\b", re.IGNORECASE)
_UPSERT: Final = re.compile(r"\bDO\s+UPDATE\b", re.IGNORECASE)
_RETURNING: Final = re.compile(r"\bRETURNING\b", re.IGNORECASE)

_BANNED: Final[tuple[tuple[re.Pattern[str], str], ...]] = tuple(
    (re.compile(pattern, re.IGNORECASE), reason)
    for pattern, reason in (
        (r"'|/\*", "닫히지 않은 문자열이나 주석"),
        # 큰따옴표로 싼 낱말은 그런 컬럼이 없으면 조용히 문자열이 된다.
        (r'["`\[\]]', "따옴표로 싼 식별자"),
        (r"[?@$]", "이름 없는 자리표시자(:name만 쓴다)"),
        (r"(?:\bSELECT(?:\s+(?:DISTINCT|ALL))?|\bRETURNING|[,.])\s*\*", "* 컬럼 목록"),
        (
            r"\bCURRENT_(?:TIMESTAMP|DATE|TIME)\b"
            r"|\b(?:datetime|date|time|strftime|julianday|unixepoch|timediff|random|randomblob)\s*\(",
            "시간·난수 함수(매개변수로 넘긴다)",
        ),
        # OR IGNORE는 NOT NULL·CHECK 위반까지 조용히 삼킨다. 충돌 처리는 ON CONFLICT 절로만 한다.
        (r"\bREPLACE\s+INTO\b|\b(?:INSERT|UPDATE)\s+OR\b", "REPLACE와 OR 충돌 절"),
        (r"\b(?:PRAGMA\w*|ATTACH|DETACH|VACUUM|CREATE|DROP|ALTER)\b", "DDL과 PRAGMA"),
    )
)


def _code_of(sql: str) -> str:
    """문자열 리터럴과 주석을 지운 글. 남은 것은 전부 SQLite가 문법으로 읽는 부분이다."""
    return _LITERAL_OR_COMMENT.sub(lambda m: " 0 " if m[0].startswith("'") else " ", sql)


def _problem_with(sql: str, code: str) -> str | None:
    if any(literal[0].lower() == "'now'" for literal in _LITERAL_OR_COMMENT.finditer(sql)):
        return "'now'를 쓸 수 없다(시각은 매개변수로 넘긴다)"
    for pattern, reason in _BANNED:
        if pattern.search(code):
            return f"쓸 수 없는 표현이다: {reason}"
    if ":" in _PARAM.sub("", code):
        return "자리표시자의 이름이 올바르지 않다"
    if ";" in code.strip().removesuffix(";"):
        return "문장은 하나만 등록한다"
    return None


def _may_target(owner: str, kind: StatementKind, table: str) -> bool:
    if owner == _BACKUP:
        return kind == "delete" and table in RETENTION_TABLES
    # 읽기 모델은 주인인 테이블이 없으므로 어떤 쓰기도 통과하지 못한다.
    return TABLE_OWNER.get(table) == owner


def register(name: str, sql: str, *, index: str | None = None, scan_ok: bool = False) -> Stmt:
    """문장 하나를 등록한다. 모듈 수준 상수를 만들 때만 부른다.

    Args:
        name: `<모듈 파일 이름>.<snake_case>`. 프로세스 안에서 유일하다.
        index: 실행 계획에 반드시 나와야 하는 인덱스.
        scan_ok: 표 전체를 훑어도 되는 문장(5.6절 7번이 허용한 경우만).

    Raises:
        ContractError: 5.6절 1~5번 규칙을 어겼다. 그 모듈은 import되지 않는다.
    """
    named = _NAME.fullmatch(name)
    if named is None or named[1] not in _OWNERS:
        raise _refused(name, "이름은 <모듈 파일 이름>.<snake_case>여야 한다")
    if name in _REGISTRY:
        raise _refused(name, "같은 이름이 이미 등록돼 있다")

    code = _code_of(sql)
    if (problem := _problem_with(sql, code)) is not None:
        raise _refused(name, problem)
    head = _HEAD.match(code.strip())
    kind = next((kind for kind in _KINDS if head is not None and head[kind]), None)
    if head is None or kind is None:
        raise _refused(name, "SELECT·WITH·INSERT INTO·UPDATE·DELETE FROM으로 시작해야 한다")

    owner = named[1]
    writes: frozenset[str] = frozenset()
    if kind != "select":
        writes = frozenset({head[kind]})
        if not _may_target(owner, kind, head[kind]):
            raise _refused(name, f"{owner} 모듈은 {head[kind]}에 {kind}할 수 없다")
    elif _WRITE_WORD.search(code):
        raise _refused(name, "WITH는 읽기에만 쓴다")

    stmt = Stmt(
        name=name,
        sql=sql.strip(),
        kind=kind,
        params=frozenset(_PARAM.findall(code)),
        writes=writes,
        upsert=_UPSERT.search(code) is not None,
        index=index,
        scan_ok=scan_ok,
        owner=owner,
        returning=_RETURNING.search(code) is not None,
    )
    _REGISTRY[name] = stmt
    return stmt


def _refused(name: str, reason: str) -> ContractError:
    return ContractError(f"SQL 문장을 등록할 수 없습니다({name}): {reason}")


def is_registered(stmt: object) -> bool:
    """`register`가 돌려준 바로 그 객체인가. 실행기는 이것이 참인 문장만 받는다."""
    return isinstance(stmt, Stmt) and _REGISTRY.get(stmt.name) is stmt


def all_statements() -> tuple[Stmt, ...]:
    """지금까지 등록된 문장. 이름순."""
    return tuple(_REGISTRY[name] for name in sorted(_REGISTRY))


# --------------------------------------------------------------------------- 실행 계획 검사

# `SCAN x`의 x가 실제 표가 아니라 하위 질의인 경우. 앞에 `CO-ROUTINE x`나 `MATERIALIZE x`가 나온다.
_DERIVED: Final = re.compile(r"(?:CO-ROUTINE|MATERIALIZE) (\S+)")
_SCAN: Final = re.compile(r"SCAN (\S+)")
_NOT_A_TABLE_SCAN: Final = re.compile(
    r"\bUSING\b|VIRTUAL TABLE|CONSTANT ROW|SUBQUERY|CO-ROUTINE", re.IGNORECASE
)


def explain_jobs() -> tuple[tuple[Stmt, str, Mapping[str, None]], ...]:
    """등록된 문장마다 `(문장, EXPLAIN 문, NULL로 채운 매개변수)`."""
    return tuple(
        (stmt, f"EXPLAIN QUERY PLAN {stmt.sql}", dict.fromkeys(sorted(stmt.params)))
        for stmt in all_statements()
    )


def check_plan(stmt: Stmt, plan: Sequence[str]) -> str | None:
    """실행 계획(각 줄의 `detail`)이 등록할 때의 약속과 다르면 그 까닭, 같으면 `None`."""
    if stmt.index is not None:
        promised = re.compile(rf"\b{re.escape(stmt.index)}\b")
        if not any(promised.search(line) for line in plan):
            return f"{stmt.name}: 계획에 {stmt.index}가 없다"
    if stmt.scan_ok:
        return None
    if stmt.kind == "delete" and not plan:
        # `WHERE` 없는 DELETE는 표를 통째로 비우는 지름길로 돌아 계획에 한 줄도 남기지 않는다.
        return f"{stmt.name}: 표 전체를 지운다"
    # 하위 질의에 실제 표의 이름을 붙이면 구별할 수 없으므로 훑기로 본다.
    derived = {match[1] for line in plan if (match := _DERIVED.match(line))} - TABLE_OWNER.keys()
    for line in plan:
        scan = _SCAN.match(line)
        if scan and scan[1] not in derived and not _NOT_A_TABLE_SCAN.search(line):
            return f"{stmt.name}: 표 전체를 훑는다({line})"
    return None


def explain_all(conn: sqlite3.Connection) -> tuple[str, ...]:
    """등록된 문장을 전부 EXPLAIN해 문제를 모은다. 빈 튜플이면 통과. 계약 테스트와 doctor가 쓴다."""
    problems: list[str] = []
    for stmt, sql, params in explain_jobs():
        try:
            plan = [str(row[3]) for row in conn.execute(sql, params)]
        except sqlite3.Error as error:
            problems.append(f"{stmt.name}: {error}")
            continue
        if (problem := check_plan(stmt, plan)) is not None:
            problems.append(problem)
    return tuple(problems)


# --------------------------------------------------------------------------- JSON과 행


def to_json(value: object) -> str:
    """원장에 넣는 정규 JSON. 같은 값은 언제나 같은 글자다(원장 해시를 비교할 수 있게)."""
    try:
        return json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False
        )
    except (TypeError, ValueError) as error:
        raise ContractError(f"JSON으로 저장할 수 없는 값입니다({type(error).__name__})") from error


def from_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError) as error:
        raise ContractError(f"원장의 JSON을 읽을 수 없습니다({type(error).__name__})") from None


def _columns(
    model: type[BaseModel], json_fields: Collection[str], rename: Mapping[str, str] | None
) -> dict[str, str]:
    """필드 → 컬럼. 모델에 없는 이름(오타)과, 두 필드가 한 컬럼에 놓이는 것을 거부한다."""
    renamed = rename or {}
    unknown = {*json_fields, *renamed} - model.model_fields.keys()
    if unknown:
        raise ContractError(f"{model.__name__}에 없는 필드입니다: {', '.join(sorted(unknown))}")
    columns = {}
    for field in model.model_fields:
        is_json = field in json_fields and not field.endswith("_json")
        columns[field] = renamed.get(field, f"{field}_json" if is_json else field)
    shared = [column for column, count in Counter(columns.values()).items() if count > 1]
    if shared:
        raise ContractError(
            f"{model.__name__}의 여러 필드가 한 컬럼에 놓입니다: {', '.join(sorted(shared))}"
        )
    return columns


def encode_row(
    model: BaseModel,
    *,
    json_fields: Collection[str] = (),
    rename: Mapping[str, str] | None = None,
    extra: Mapping[str, Param] | None = None,
) -> dict[str, Param]:
    """모델 → 컬럼별 매개변수.

    Args:
        json_fields: JSON 글로 담는 필드. 컬럼 이름은 `<필드>_json`이다.
        rename: 필드 → 컬럼. 이름이 다른 것만.
        extra: 모델에 없는 부기 컬럼.

    Raises:
        ContractError: 모르는 필드, `json_fields`로 지정하지 않은 중첩 값, 모델과 겹치는 `extra`.
    """
    data = model.model_dump(mode="json")
    row: dict[str, Param] = {}
    for field, column in _columns(type(model), json_fields, rename).items():
        value = data[field]
        if value is None:
            row[column] = None
        elif field in json_fields:
            row[column] = to_json(value)
        elif isinstance(moment := getattr(model, field), datetime):
            # pydantic은 마이크로초가 0이면 소수부를 뺀다. 그러면 27자가 아니라서 CHECK에 걸리고,
            # 걸리지 않더라도 글자 순서가 시간 순서와 어긋난다.
            row[column] = utc_text(moment)
        elif isinstance(value, str | int):
            row[column] = value
        else:
            raise ContractError(f"{type(model).__name__}.{field}는 한 컬럼에 담을 수 없습니다")
    bookkeeping = extra or {}
    if clash := row.keys() & bookkeeping.keys():
        raise ContractError(f"모델에 이미 있는 컬럼입니다: {', '.join(sorted(clash))}")
    return {**row, **bookkeeping}


def decode_row[M: BaseModel](
    model: type[M],
    row: Row,
    *,
    json_fields: Collection[str] = (),
    rename: Mapping[str, str] | None = None,
    drop: Collection[str] = (),
    extra: Mapping[str, object] | None = None,
) -> M:
    """컬럼별 값 → 모델. `json_fields`와 `rename`은 `encode_row`에 준 것을 그대로 준다.

    Args:
        drop: 모델에 없는 컬럼(부기 컬럼).
        extra: 행에 없는 필드의 값.

    Raises:
        ContractError: 행이 모델과 다르다. 문구에는 모델 이름과 행의 첫 컬럼, 어긋난 필드만 싣는다.
    """
    fields = {column: field for field, column in _columns(model, json_fields, rename).items()}
    data: dict[str, object] = {}
    for column, value in row.items():
        if column in drop:
            continue
        field = fields.get(column, column)
        data[field] = from_json(value) if field in json_fields and value is not None else value
    data |= extra or {}
    try:
        return model.model_validate(data)
    except ValidationError as error:
        wrong = {".".join(map(str, item["loc"])) or "모델 규칙" for item in error.errors()}
        key = next((f"{column}={str(value)[:64]}" for column, value in row.items()), "빈 행")
        # 검증 오류에는 행의 값이 그대로 들어 있어 원인으로 잇지 않는다.
        raise ContractError(
            f"원장의 행이 {model.__name__}과 다릅니다({key}): {', '.join(sorted(wrong))}"
        ) from None


# --------------------------------------------------------------------------- 페이지


def encode_cursor(keys: Sequence[int | str]) -> str:
    """마지막으로 돌려준 행의 정렬 키 → 불투명 커서(2.3절)."""
    text = json.dumps(list(keys), separators=(",", ":"), ensure_ascii=True)
    return base64.urlsafe_b64encode(text.encode("ascii")).rstrip(b"=").decode("ascii")


def decode_cursor(cursor: str, kinds: Sequence[type[int] | type[str]]) -> tuple[int | str, ...]:
    """커서 → 정렬 키. `encode_cursor`가 만들지 않은 것은 모두 거부한다.

    Raises:
        ContractError: 길이, 표기, 키의 개수나 타입이 다르다.
    """
    keys: object = None
    if len(cursor) <= CURSOR_MAX_CHARS:
        try:
            padded = cursor.encode("ascii") + b"=" * (-len(cursor) % 4)
            keys = json.loads(base64.urlsafe_b64decode(padded))
        except ValueError:
            keys = None
    if (
        not isinstance(keys, list)
        or [type(key) for key in keys] != list(kinds)
        or encode_cursor(keys) != cursor
    ):
        raise ContractError("페이지 커서를 해석할 수 없습니다")
    return tuple(keys)


def check_limit(limit: int) -> int:
    """한 쪽의 행 수. 1..PAGE_LIMIT_MAX 밖이면 `ContractError`."""
    if not 1 <= limit <= PAGE_LIMIT_MAX:
        raise ContractError(f"한 쪽의 행 수는 1에서 {PAGE_LIMIT_MAX} 사이여야 합니다")
    return limit

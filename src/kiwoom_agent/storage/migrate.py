"""원장의 생성·마이그레이션·검증과 시드(storage.md 4절).

원장 파일을 만들고 스키마를 올리는 유일한 자리다. trader와 api는 검증만 한다(F51). 이벤트 루프가
없는 곳(CLI, 복원, 테스트 준비)에서 부르므로 동기이고 표준 `sqlite3`만 쓴다. 프로필 락은 호출자가
쥔다. 스레드 안전하지 않다.

- 거부(더 새 원장, 바뀐 마이그레이션, 다른 프로필)는 파일을 바꾸기 **전에** 판정한다.
- 마이그레이션 파일 하나가 트랜잭션 하나다. 실패하면 원장은 이전 버전 그대로다.
- 시드는 몇 번을 적재해도 같고, 운영자가 넣은 행을 덮어쓰지 않는다.
"""

import hashlib
import json
import os
import re
import sqlite3
from collections import Counter
from collections.abc import (
    Callable,
    Collection,
    Hashable,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, Final, Literal, Self

from pydantic import BaseModel, ValidationError, model_validator
from pydantic_core import ErrorDetails

from kiwoom_agent.core.about import SCHEMA_VERSION
from kiwoom_agent.core.clock import WallClock
from kiwoom_agent.core.enums import DayKind
from kiwoom_agent.core.errors import (
    ConfigError,
    ContractError,
    LedgerUnavailableError,
    SchemaMismatchError,
    StorageError,
)
from kiwoom_agent.core.ids import IdFactory, new_ledger_id, new_stream_epoch
from kiwoom_agent.core.model import HhMm, ShortText, Symbol, Value
from kiwoom_agent.core.models_market import CalendarYear, FeeRate, MarketDay, TaxRate
from kiwoom_agent.core.ports_repos import (
    KV_META_LEDGER_ID,
    KV_META_PROFILE,
    KV_META_STREAM_EPOCH,
)
from kiwoom_agent.core.settings import CommonSettings
from kiwoom_agent.core.timeutil import to_utc, utc_text

# 3.2절의 순서. `sqlreg.TABLE_OWNER`가 이 목록과 대조된다.
EXPECTED_TABLES: Final[tuple[str, ...]] = (
    "schema_migrations",
    "kv",
    "runtime_settings",
    "trading_state",
    "commands",
    "events",
    "heartbeats",
    "audit_log",
    "auth_sessions",
    "scheduler_runs",
    "process_starts",
    "notifications",
    "artifacts",
    "instruments",
    "market_calendar_years",
    "market_days",
    "fee_schedules",
    "tax_schedules",
    "watchlist_entries",
    "symbol_blocks",
    "prompt_versions",
    "agent_runs",
    "context_snapshots",
    "decisions",
    "decision_items",
    "llm_calls",
    "decision_outcomes",
    "daily_reports",
    "order_intents",
    "risk_verdicts",
    "approvals",
    "orders",
    "order_actions",
    "fills",
    "foreign_orders",
    "positions",
    "position_plans",
    "position_plan_events",
    "account_snapshots",
    "equity_snapshots",
    "reconcile_runs",
    "reconcile_diffs",
    "ledger_adjustments",
    "daily_summaries",
    "quotes_latest",
    "bars",
    "broker_calls",
    "ws_raw_events",
    "conformance_runs",
    "conformance_findings",
)
WAL_RETRIES: Final = 50

_SATURDAY: Final = 5
_INTEGER_LIMIT: Final = 2**63  # SQLite의 정수는 부호 있는 64비트다
# 국내 주식의 수수료와 세금은 1%에 한참 못 미친다. 그 이상이면 퍼센트를 적은 것이다.
_RATE_LIMIT: Final = Decimal("0.01")

_MIGRATION_NAME: Final = re.compile(r"([0-9]{4})_([a-z0-9]+(?:_[a-z0-9]+)*)\.sql")
# 따옴표 안의 `--`와 `/*`는 주석이 아니다. 따옴표 묶음을 먼저 집어 그대로 남긴다.
_QUOTED_OR_COMMENT: Final = re.compile(
    r"""('(?:[^']|'')*'|"(?:[^"]|"")*"|`[^`]*`|\[[^\]]*\])|--[^\n]*|/\*.*?(?:\*/|\Z)""", re.DOTALL
)
_FORBIDDEN_WORDS: Final = frozenset(
    {"BEGIN", "COMMIT", "ROLLBACK", "VACUUM", "PRAGMA", "ATTACH", "DETACH"}
)
# 4.3절 M5가 허용하는 문장. 여기 없는 것(트리거, 뷰, `COMMIT`과 같은 뜻의 `END` 등)은 거부한다.
_ALLOWED_STATEMENT: Final = re.compile(
    r"(?:CREATE (?:TABLE|(?:UNIQUE )?INDEX)|DROP (?:TABLE|INDEX)|ALTER TABLE|INSERT INTO|UPDATE)\b"
)


@dataclass(frozen=True, slots=True)
class MigrationFile:
    """마이그레이션 파일 하나. `name`은 번호와 확장자를 뺀 이름이다."""

    version: int
    name: str
    sql: str  # 줄바꿈은 LF로 통일돼 있다
    checksum: str  # `sql`의 sha256


@dataclass(frozen=True, slots=True)
class MigrateReport:
    """`migrate()` 한 번의 결과. CLI가 요약을 출력한다."""

    profile: str
    ledger_path: Path
    created: bool  # 이번에 원장을 만들었다(부르기 전의 버전이 0)
    version_before: int
    version_after: int
    applied: tuple[int, ...]
    pre_backup: Path | None
    seeded: Mapping[str, int]  # 테이블 → 실제로 쓴 행 수


@dataclass(frozen=True, slots=True)
class ImportReport:
    """`import_reference()` 한 번의 결과."""

    kind: str
    years: tuple[int, ...]
    days: int
    fees: int
    taxes: int


# --------------------------------------------------------------------------- 오류


def _error_name(exc: Exception) -> str:
    return str(getattr(exc, "sqlite_errorname", None) or type(exc).__name__)


def _is_busy(exc: sqlite3.Error) -> bool:
    primary = getattr(exc, "sqlite_errorcode", 0) & 0xFF
    return primary in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


@contextmanager
def _ledger_errors() -> Iterator[None]:
    """sqlite3·파일 오류를 core 오류로 옮긴다(5.5절의 표). 메시지에 행의 값을 싣지 않는다."""
    try:
        yield
    except (sqlite3.IntegrityError, sqlite3.ProgrammingError, sqlite3.InterfaceError) as exc:
        raise ContractError(f"원장의 제약이나 문장 규칙을 어겼습니다({_error_name(exc)})") from exc
    except (sqlite3.Error, OSError) as exc:
        raise LedgerUnavailableError(f"원장을 열거나 쓸 수 없습니다({_error_name(exc)})") from exc


def _mismatch(found: int | None, reason: str) -> SchemaMismatchError:
    """버전 숫자는 같은데 내용이 다른 경우가 있어 운영자 문구에 이유를 덧붙인다."""
    error = SchemaMismatchError(expected=SCHEMA_VERSION, found=found)
    error.safe_message_ko = f"{error.safe_message_ko}: {reason}"
    return error


# --------------------------------------------------------------------------- 마이그레이션 파일


def _data_root() -> Traversable:
    return resources.files("kiwoom_agent.storage")


def _packaged_text(directory: str, name: str) -> str:
    """패키지에 든 데이터 파일. 줄바꿈을 LF로 맞춰 체크섬이 체크아웃 설정에 흔들리지 않게 한다."""
    try:
        raw = (_data_root() / directory / name).read_bytes()
        return raw.decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError) as exc:
        raise ContractError(f"패키지의 {directory}/{name}을(를) 읽을 수 없습니다") from exc


def _packaged_names(directory: str) -> list[str]:
    try:
        return sorted(entry.name for entry in (_data_root() / directory).iterdir())
    except OSError as exc:
        raise ContractError(f"패키지의 {directory}/을(를) 읽을 수 없습니다") from exc


def _without_comments(sql: str) -> str:
    return _QUOTED_OR_COMMENT.sub(lambda match: match[1] or " ", sql)


def _statements(file: MigrationFile) -> tuple[str, ...]:
    """파일을 문장 단위로 자른다. 끝나지 않은 문장이 남으면 ContractError.

    `executescript`는 열린 트랜잭션을 먼저 커밋하므로 문장마다 `execute`해야 한다.
    """
    statements: list[str] = []
    start = 0
    for match in re.finditer(";", file.sql):
        candidate = file.sql[start : match.end()]
        if sqlite3.complete_statement(candidate):  # 따옴표·주석 안의 `;`에서는 거짓이다
            statements.append(candidate.strip())
            start = match.end()
    if _without_comments(file.sql[start:]).strip():
        raise ContractError(f"{file.version:04d}_{file.name}.sql: 끝나지 않은 문장이 있다")
    return tuple(statements)


def _check_rules(file: MigrationFile) -> None:
    """4.3절 M3·M5. 어기면 트랜잭션 하나로 적용·되돌리기가 되지 않으므로 싣기 전에 거부한다."""
    label = f"{file.version:04d}_{file.name}.sql"
    words = set(re.findall(r"[A-Z_][A-Z0-9_]*", _without_comments(file.sql).upper()))
    if forbidden := sorted(words & _FORBIDDEN_WORDS):
        raise ContractError(f"{label}: 쓸 수 없는 낱말이 있다({', '.join(forbidden)})")
    statements = _statements(file)
    if not statements:
        raise ContractError(f"{label}: 문장이 없다")
    for number, statement in enumerate(statements, start=1):
        head = " ".join(_without_comments(statement).upper().split())
        if not _ALLOWED_STATEMENT.match(head):
            raise ContractError(f"{label}: {number}번째 문장은 허용되지 않는 종류다")


def load_migrations() -> tuple[MigrationFile, ...]:
    """패키지의 마이그레이션 파일 전부, 번호순.

    Raises:
        ContractError: 이름·번호·내용이 4.3절의 규칙을 어겼다.
    """
    loaded: list[MigrationFile] = []
    for name in _packaged_names("migrations"):
        if not name.endswith(".sql"):
            continue
        parts = _MIGRATION_NAME.fullmatch(name)
        if parts is None:
            raise ContractError(f"마이그레이션 파일 이름이 NNNN_<snake_case>.sql이 아니다: {name}")
        sql = _packaged_text("migrations", name)
        checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        loaded.append(MigrationFile(int(parts[1]), parts[2], sql, checksum))
    if [file.version for file in loaded] != list(range(1, len(loaded) + 1)) or not loaded:
        raise ContractError("마이그레이션 번호가 0001부터 빈틈없이 이어지지 않는다")
    for file in loaded:
        _check_rules(file)
    return tuple(loaded)


# --------------------------------------------------------------------------- 스키마 검증


def _read_schema(
    conn: sqlite3.Connection,
) -> tuple[int, tuple[tuple[int, str], ...], frozenset[str]]:
    """`user_version`, 적용 기록 `(버전, 체크섬)`, 사용자 테이블 이름."""
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    tables = frozenset(
        str(row[0])
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    )
    applied: tuple[tuple[int, str], ...] = ()
    if "schema_migrations" in tables:
        rows = conn.execute("SELECT version, checksum FROM schema_migrations ORDER BY version")
        applied = tuple((int(row[0]), str(row[1])) for row in rows)
    return version, applied, tables


def verify_schema(
    *, user_version: int, applied: Sequence[tuple[int, str]], tables: Collection[str]
) -> None:
    """읽어 온 스키마 정보가 이 프로그램의 것과 같은지 본다. `Database.open`도 이것을 부른다.

    Raises:
        SchemaMismatchError: 버전, 적용 기록(버전·체크섬), 테이블 목록 가운데 하나라도 다르다.
    """
    found = user_version if "schema_migrations" in tables else None
    if user_version != SCHEMA_VERSION:
        raise _mismatch(found, "버전이 다르다")
    recorded = sorted((version, checksum) for version, checksum in applied)
    if recorded != [(file.version, file.checksum) for file in load_migrations()]:
        raise _mismatch(found, "적용 기록이 프로그램의 마이그레이션 파일과 다르다")
    differing = sorted(set(EXPECTED_TABLES) ^ set(tables))
    if differing:
        raise _mismatch(found, f"테이블 목록이 다르다({', '.join(differing)})")


@_ledger_errors()
def assert_schema(conn: sqlite3.Connection) -> None:
    """연결에서 스키마를 읽어 `verify_schema`로 검증한다."""
    version, applied, tables = _read_schema(conn)
    verify_schema(user_version=version, applied=applied, tables=tables)


@_ledger_errors()
def dump_schema(conn: sqlite3.Connection) -> str:
    """스키마의 정규화된 글. `schema_snapshot.sql`은 새 원장에 대한 이 출력 그대로다."""
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    rows = conn.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
        " ORDER BY (type <> 'table'), name"
    ).fetchall()
    lines = [f"-- schema_version: {version}"]
    lines += [f"{' '.join(str(row[2]).split())};" for row in rows]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- migrate


@contextmanager
def _open_ledger(settings: CommonSettings) -> Iterator[sqlite3.Connection]:
    """원장 연결. `_accept`를 부르기 전에 닫히면 강제 종료로 남은 `-wal`을 그대로 둔다.

    SQLite는 마지막 연결이 닫힐 때 그것을 주 파일에 합치고 지운다. 거부한 원장에는 그것도 변경이다.
    """
    ledger = settings.ledger_path
    left_behind = ledger.with_name(f"{ledger.name}-wal").exists()
    with closing(sqlite3.connect(ledger, isolation_level=None)) as conn:
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, left_behind)
        conn.execute(f"PRAGMA busy_timeout = {settings.sqlite_busy_timeout_ms:d}")
        yield conn


def _accept(conn: sqlite3.Connection) -> None:
    conn.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, False)


@contextmanager
def _transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """쓰기 잠금을 먼저 잡는 트랜잭션. 예외로 나가면 전부 되돌린다."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:  # 디스크 오류 등은 SQLite가 이미 되돌렸을 수 있다
            conn.execute("ROLLBACK")
        raise


def _meta(conn: sqlite3.Connection, key: tuple[str, str]) -> str | None:
    row = conn.execute(
        "SELECT value_json FROM kv WHERE namespace = :namespace AND key = :key",
        {"namespace": key[0], "key": key[1]},
    ).fetchone()
    return None if row is None else str(json.loads(row[0]))


def _wrong_profile(owner: str | None, settings: CommonSettings) -> ConfigError:
    return ConfigError(
        f"이 원장은 프로필 {owner or '(기록 없음)'}의 것입니다(지금 설정은 {settings.profile})."
    )


def _preflight(
    conn: sqlite3.Connection, settings: CommonSettings, files: Sequence[MigrationFile]
) -> int:
    """이 원장을 올려도 되는지 읽기만으로 판정하고 지금 버전(새 파일이면 0)을 돌려준다.

    WAL 전환·백업·마이그레이션보다 먼저 부른다. 거부할 원장은 한 바이트도 바꾸지 않는다.
    """
    current, applied, tables = _read_schema(conn)
    if current == 0:
        if tables:
            raise _mismatch(None, "버전 기록 없이 테이블이 있다")
        return 0
    if not 0 < current <= SCHEMA_VERSION:
        raise _mismatch(current, "프로그램이 모르는 버전이다. 내리지 않는다")
    if current == SCHEMA_VERSION:
        verify_schema(user_version=current, applied=applied, tables=tables)
    elif applied != tuple((file.version, file.checksum) for file in files[:current]):
        raise _mismatch(current, "적용 기록이 프로그램의 마이그레이션 파일과 다르다")
    owner = _meta(conn, KV_META_PROFILE)
    if owner is not None and owner != settings.profile:
        raise _wrong_profile(owner, settings)
    return current


def _enable_wal(conn: sqlite3.Connection, wall: WallClock, timeout_ms: int) -> None:
    """WAL로 바꾼다(파일에 남는 설정이고, 이미 WAL이면 아무 일도 없다).

    경합할 때 이 PRAGMA는 상대가 읽는 중이면 시도마다 `busy_timeout`을 다 쓰고, 쓰는 중이면 그것을
    무시하고 바로 실패한다. 그래서 전체 대기를 그 시간으로 묶고, 쓰는 상대는 쓰기 잠금을 청해
    SQLite가 기다리게 한다.
    """
    deadline = wall.wall_monotonic() + timeout_ms / 1000
    for attempt in range(1, WAL_RETRIES + 1):
        try:
            mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        except sqlite3.OperationalError as exc:
            if not _is_busy(exc) or attempt == WAL_RETRIES or wall.wall_monotonic() > deadline:
                raise
            with suppress(sqlite3.OperationalError):
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("ROLLBACK")
            continue
        if mode != "wal":
            raise LedgerUnavailableError(f"원장을 WAL로 바꿀 수 없습니다(journal_mode={mode})")
        return


def _pre_backup(
    conn: sqlite3.Connection, settings: CommonSettings, version: int, now: datetime
) -> Path:
    """스키마를 올리기 전의 사본. 되돌리는 길은 이 파일로의 복원뿐이라 실패하면 올리지 않는다."""
    final = settings.backups_dir / f"pre-migrate-v{version}-{now:%Y%m%dT%H%M%SZ}.sqlite3"
    partial = final.with_name(f"{final.name}.tmp")
    try:
        partial.unlink(missing_ok=True)
        with closing(sqlite3.connect(partial, isolation_level=None)) as copy:
            conn.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise StorageError("마이그레이션 전 백업이 무결성 검사를 통과하지 못했습니다.")
            # 사본도 WAL로 표시돼 있다. 곁 파일 없이 파일 하나로 남게 바꾼다.
            copy.execute("PRAGMA journal_mode=DELETE").fetchall()
        os.replace(partial, final)
    except (sqlite3.Error, OSError) as exc:
        raise StorageError(
            f"마이그레이션 전 백업에 실패해 원장을 바꾸지 않았습니다({_error_name(exc)})."
        ) from exc
    finally:
        partial.unlink(missing_ok=True)
    return final


def _apply(conn: sqlite3.Connection, file: MigrationFile, now_text: str) -> None:
    """파일 하나를 한 트랜잭션으로 적용한다. `user_version`도 그 트랜잭션에 든다."""
    label = f"{file.version:04d}_{file.name}"
    try:
        with _transaction(conn):
            for statement in _statements(file):
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, checksum, applied_at)"
                " VALUES (:version, :name, :checksum, :applied_at)",
                {
                    "version": file.version,
                    "name": file.name,
                    "checksum": file.checksum,
                    "applied_at": now_text,
                },
            )
            conn.execute(f"PRAGMA user_version = {file.version:d}")  # 자리표시자를 받지 않는다
            if conn.execute("PRAGMA foreign_key_check").fetchall():
                raise StorageError(f"마이그레이션 {label} 뒤에 외래 키가 어긋나 되돌렸습니다.")
    except sqlite3.Error as exc:
        if _is_busy(exc):
            raise
        raise StorageError(
            f"마이그레이션 {label}이(가) 실패해 되돌렸습니다({_error_name(exc)})."
        ) from exc


def _ensure_meta(
    conn: sqlite3.Connection, settings: CommonSettings, ids: IdFactory, now_text: str
) -> None:
    """`meta/*`를 없을 때만 넣는다. `meta/account`는 trader가 계좌를 확인한 뒤에 쓴다."""
    makers: dict[tuple[str, str], Callable[[], str]] = {
        KV_META_PROFILE: lambda: settings.profile,
        KV_META_LEDGER_ID: lambda: new_ledger_id(ids),
        KV_META_STREAM_EPOCH: lambda: new_stream_epoch(ids),
    }
    for key, make in makers.items():
        if _meta(conn, key) is None:
            conn.execute(
                "INSERT INTO kv (namespace, key, value_json, updated_at)"
                " VALUES (:namespace, :key, :value_json, :updated_at)",
                {
                    "namespace": key[0],
                    "key": key[1],
                    "value_json": json.dumps(make()),
                    "updated_at": now_text,
                },
            )


@_ledger_errors()
def migrate(settings: CommonSettings, *, wall: WallClock, ids: IdFactory) -> MigrateReport:
    """원장을 만들거나 최신 스키마로 올리고, `meta/*`와 시드를 채운다(4.2절). 다시 불러도 안전하다.

    돌아올 때 연결은 없다. 읽는 중인 다른 연결이 없었다면 `-wal`도 비었거나 없어서 주 파일 하나만
    복사해도 온전한 원장이다.

    Raises:
        SchemaMismatchError: 더 새 원장이거나 적용 기록·테이블 목록이 다르다.
        ConfigError: 다른 프로필의 원장이다.
        LedgerUnavailableError: 파일을 열 수 없거나 다른 프로세스가 잠그고 있다.
        StorageError: 마이그레이션 문장이나 사전 백업이 실패했다. 원장은 이전 버전 그대로다.
        ContractError: 패키지에 든 마이그레이션·시드 파일이 규칙을 어겼다.
    """
    for directory in (settings.profile_dir, settings.backups_dir, settings.reports_dir):
        directory.mkdir(parents=True, exist_ok=True)
    # 증권사와 주고받은 원문이 담긴다(ops.md: 0700). 이미 있는 디렉터리의 권한은 나중의 mkdir가
    # 좁혀 주지 않으므로 만들 때 정한다.
    settings.conformance_dir.mkdir(mode=0o700, exist_ok=True)
    files = load_migrations()
    if files[-1].version != SCHEMA_VERSION:
        raise ContractError(
            f"마이그레이션의 마지막 번호가 SCHEMA_VERSION({SCHEMA_VERSION})과 다르다"
        )
    now = to_utc(wall.wall_now())
    now_text = utc_text(now)
    with _open_ledger(settings) as conn:
        before = _preflight(conn, settings, files)
        _accept(conn)
        _enable_wal(conn, wall, settings.sqlite_busy_timeout_ms)
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA foreign_keys = OFF")  # 표를 다시 만드는 마이그레이션이 가능하게
        pending = files[before:]
        pre_backup = _pre_backup(conn, settings, before, now) if before and pending else None
        for file in pending:
            _apply(conn, file, now_text)
        conn.execute("PRAGMA foreign_keys = ON")
        with _transaction(conn):
            _ensure_meta(conn, settings, ids, now_text)
        with _transaction(conn):
            seeded = load_seeds(conn, now_text=now_text)
        assert_schema(conn)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    return MigrateReport(
        profile=settings.profile,
        ledger_path=settings.ledger_path,
        created=before == 0,
        version_before=before,
        version_after=SCHEMA_VERSION,
        applied=tuple(file.version for file in pending),
        pre_backup=pre_backup,
        seeded=seeded,
    )


# --------------------------------------------------------------------------- 시드 파일의 형식


class _Hours(Value):
    open_time: HhMm
    close_time: HhMm

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if not self.open_time < self.close_time:
            raise ValueError("개장 시각이 폐장 시각보다 빨라야 한다")
        return self


class _ClosedDay(Value):
    date: date
    kind: Literal["holiday", "year_end_closed"]
    note: ShortText | None = None

    def market_day(self) -> MarketDay:
        return MarketDay(date=self.date, is_open=False, kind=DayKind(self.kind), note=self.note)


class _SpecialDay(_Hours):
    date: date
    kind: Literal["late_open", "early_close", "special"]
    note: ShortText | None = None

    def market_day(self) -> MarketDay:
        return MarketDay(
            date=self.date,
            is_open=True,
            kind=DayKind(self.kind),
            open_time=self.open_time,
            close_time=self.close_time,
            note=self.note,
        )


class _YearEntry(CalendarYear):
    # 둘 다 필수다. 빠뜨린 목록을 "휴장일 없음"으로 읽으면 휴장일에 거래를 시도한다.
    closed: tuple[_ClosedDay, ...]
    special: tuple[_SpecialDay, ...]


class _CalendarFile(Value):
    format: Literal[1]
    kind: Literal["krx_calendar"]
    defaults: _Hours
    years: tuple[_YearEntry, ...]


class _RatesFile(Value):
    format: Literal[1]
    kind: Literal["fee_tax"]
    fees: tuple[FeeRate, ...] = ()
    taxes: tuple[TaxRate, ...] = ()


class _Candidate(Value):
    symbol: Symbol
    hint: str | None = None


class _UniverseFile(Value):
    format: Literal[1]
    kind: Literal["universe_seed"]
    as_of: date
    candidates: tuple[_Candidate, ...]


type _CalendarRows = tuple[tuple[CalendarYear, tuple[MarketDay, ...]], ...]

# pydantic의 오류 종류 → 운영자가 읽을 이유. 없는 종류는 첫 마디(`int_parsing` → `int`)로 찾는다.
_REASONS: Final[Mapping[str, str]] = {
    "missing": "필수 항목이 없다",
    "extra_forbidden": "모르는 항목이다",
    "enum": "허용된 값이 아니다(허용: {expected})",
    "literal_error": "허용된 값이 아니다(허용: {expected})",
    "greater_than_equal": "{ge} 이상이어야 한다",
    "less_than": "{lt}보다 작아야 한다",
    "less_than_equal": "{le} 이하여야 한다",
    "string_too_long": "{max_length}자를 넘는다",
    "string_pattern_mismatch": "형식이 틀렸다(시각은 HH:MM, 종목은 코드 6자)",
    "date": "YYYY-MM-DD 날짜가 아니다",  # 20260101은 유닉스 시각으로 읽히다 실패한다
    "decimal": "10진 문자열이 아니다",
    "finite": "정수가 아니다",
    "int": "정수가 아니다",
    "model": "중괄호로 묶은 항목이 아니다",
    "string": "따옴표로 묶은 글이 아니다",
    "tuple": "대괄호로 묶은 목록이 아니다",
}


class _RepeatedNameError(ValueError):
    pass


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """이름이 겹치는 JSON 객체를 거부한다. 파서는 마지막 것만 남겨 앞의 휴장일 목록이 사라진다."""
    counts = Counter(name for name, _ in pairs)
    if repeated := [name for name, count in counts.items() if count > 1]:
        raise _RepeatedNameError(f"같은 항목이 두 번 있다({', '.join(repeated)})")
    return dict(pairs)


def _parse_json(text: str, problems: list[str]) -> object:
    try:
        return json.loads(text, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        problems.append(f"{exc.lineno}번째 줄: JSON이 아니다")
    except _RepeatedNameError as exc:
        problems.append(str(exc))
    except (ValueError, RecursionError):  # 4300자리가 넘는 수, 수만 겹의 괄호
        problems.append("파일: 너무 긴 수나 너무 깊은 묶음이 있다")
    return None


def _describe(error: ErrorDetails) -> str:
    """pydantic 오류 한 건 → `자리: 이유`. 파일에 적힌 값은 되풀이하지 않는다."""
    where = "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in error["loc"])
    kind = error["type"]
    if kind == "value_error":  # core와 이 파일의 검증기가 쓴 문장
        reason = error["msg"].removeprefix("Value error, ")
    else:
        template = _REASONS.get(kind) or _REASONS.get(kind.partition("_")[0])
        reason = (template or f"값이 규칙과 다르다({kind})").format(**error.get("ctx", {}))
    return f"{where.lstrip('.') or '파일'}: {reason}"


def _rewritten(canonical: Any, given: Any, where: str) -> Iterator[str]:
    """파일의 값과 원장에 들어갈 표기가 다른 자리.

    pydantic은 `"10"`, `true`, `2026-01-01T00:00:00`을 조용히 고쳐 읽는다. 돈과 날짜에서는 고쳐
    읽은 값이 운영자의 뜻인지 알 수 없으므로 받지 않는다.
    """
    if isinstance(given, dict):
        for name, value in given.items():
            yield from _rewritten(canonical[name], value, f"{where}.{name}")
    elif isinstance(given, list):
        for index, value in enumerate(given):
            yield from _rewritten(canonical[index], value, f"{where}[{index}]")
    elif type(canonical) is not type(given) or canonical != given:
        yield (
            f"{where.lstrip('.')}: 표기가 규칙과 다르다"
            "(비율은 10진 문자열, 날짜는 YYYY-MM-DD, 단위와 금액은 정수)"
        )
    elif isinstance(given, int) and given >= _INTEGER_LIMIT:
        yield f"{where.lstrip('.')}: 너무 큰 수다"


def _read_as[M: BaseModel](model: type[M], document: object, problems: list[str]) -> M | None:
    """문서를 모델로 읽는다. 운영자가 한 번에 고칠 수 있게 문제를 전부 모은다."""
    try:
        parsed = model.model_validate(document)
    except ValidationError as exc:
        details = exc.errors(include_url=False, include_input=False)
        problems.extend(_describe(error) for error in details)
        return None
    problems.extend(_rewritten(parsed.model_dump(mode="json"), document, ""))
    return parsed


def _add_repeats(where: str, keys: Iterable[Hashable], problems: list[str]) -> None:
    seen: set[Hashable] = set()
    for index, key in enumerate(keys):
        if key in seen:
            problems.append(f"{where}[{index}]: 앞의 행과 키가 같다")
        seen.add(key)


def _plain_day(day: date, hours: _Hours) -> MarketDay:
    if day.weekday() >= _SATURDAY:
        return MarketDay(date=day, is_open=False, kind=DayKind.WEEKEND)
    return MarketDay(
        date=day,
        is_open=True,
        kind=DayKind.NORMAL,
        open_time=hours.open_time,
        close_time=hours.close_time,
    )


def _expand_year(
    entry: _YearEntry, hours: _Hours, where: str, problems: list[str]
) -> tuple[MarketDay, ...]:
    """그 해의 모든 날짜에 한 행. 행이 없는 날짜가 "모르는 연도"만을 뜻하게 한다(F23)."""
    lists: dict[str, Sequence[_ClosedDay | _SpecialDay]] = {
        "closed": entry.closed,
        "special": entry.special,
    }
    listed: dict[date, MarketDay] = {}
    for name, items in lists.items():
        for index, item in enumerate(items):
            at = f"{where}.{name}[{index}]({item.date})"
            if item.date.year != entry.year:
                problems.append(f"{at}: {entry.year}년의 날짜가 아니다")
            elif item.date in listed:
                problems.append(f"{at}: 같은 날짜가 두 번 나온다")
            elif name == "closed" and item.date.weekday() >= _SATURDAY:
                problems.append(f"{at}: 주말은 closed에 적지 않는다")
            else:
                listed[item.date] = item.market_day()
    first = date(entry.year, 1, 1)
    length = (date(entry.year + 1, 1, 1) - first).days
    days = (first + timedelta(days=offset) for offset in range(length))
    return tuple(listed.get(day) or _plain_day(day, hours) for day in days)


def _calendar_rows(document: object, problems: list[str]) -> _CalendarRows:
    parsed = _read_as(_CalendarFile, document, problems)
    if parsed is None:
        return ()
    if not parsed.years:
        problems.append("years: 비어 있다")
    _add_repeats("years", (entry.year for entry in parsed.years), problems)
    return tuple(
        (entry, _expand_year(entry, parsed.defaults, f"years[{index}]", problems))
        for index, entry in enumerate(parsed.years)
    )


def _rate_rows(
    document: object, problems: list[str]
) -> tuple[tuple[FeeRate, ...], tuple[TaxRate, ...]]:
    parsed = _read_as(_RatesFile, document, problems)
    if parsed is None:
        return (), ()
    if not parsed.fees and not parsed.taxes:
        problems.append("fees, taxes: 둘 다 비어 있다")
    lists: dict[str, Sequence[FeeRate | TaxRate]] = {"fees": parsed.fees, "taxes": parsed.taxes}
    for name, rates in lists.items():
        problems.extend(
            f"{name}[{index}].rate: 1% 이상이다. 퍼센트가 아니라 비율로 적는다(0.35%는 0.0035)"
            for index, row in enumerate(rates)
            if row.rate >= _RATE_LIMIT
        )
    _add_repeats(
        "fees",
        ((r.env, r.instrument_class, r.side, r.effective_from) for r in parsed.fees),
        problems,
    )
    _add_repeats(
        "taxes",
        ((r.env, r.market, r.instrument_class, r.effective_from) for r in parsed.taxes),
        problems,
    )
    return parsed.fees, parsed.taxes


# --------------------------------------------------------------------------- 시드 적재

_ADD_YEAR: Final = """
INSERT INTO market_calendar_years (year, status, source, verified_on, updated_at)
VALUES (:year, :status, :source, :verified_on, :updated_at)
"""
_ADD_DAY: Final = """
INSERT INTO market_days
  (date, year, is_open, kind, open_time, close_time, note, source, updated_at, updated_by)
VALUES
  (:date, :year, :is_open, :kind, :open_time, :close_time, :note, :source, :updated_at, :updated_by)
"""
_ADD_FEE: Final = """
INSERT INTO fee_schedules
  (env, instrument_class, side, rate, rounding, round_unit, min_fee_krw, effective_from,
   effective_to, source, confidence, created_at)
VALUES
  (:env, :instrument_class, :side, :rate, :rounding, :round_unit, :min_fee_krw, :effective_from,
   :effective_to, :source, :confidence, :created_at)
"""
_ADD_TAX: Final = """
INSERT INTO tax_schedules
  (env, market, instrument_class, rate, round_unit, effective_from, effective_to, source,
   confidence, created_at)
VALUES
  (:env, :market, :instrument_class, :rate, :round_unit, :effective_from, :effective_to, :source,
   :confidence, :created_at)
"""
_REPLACE_YEAR: Final = f"""{_ADD_YEAR}
ON CONFLICT (year) DO UPDATE SET
  status = excluded.status, source = excluded.source, verified_on = excluded.verified_on,
  updated_at = excluded.updated_at
"""

# 시드끼리만 고치고, 달라진 것이 없으면 쓰지 않는다(`rowcount`가 실제로 쓴 행 수가 된다).
_SEED_YEAR: Final = f"""{_REPLACE_YEAR}
WHERE market_calendar_years.source GLOB 'seed*'
  AND (market_calendar_years.status, market_calendar_years.source,
       market_calendar_years.verified_on)
      IS NOT (excluded.status, excluded.source, excluded.verified_on)
"""
_SEED_DAY: Final = f"""{_ADD_DAY}
ON CONFLICT (date) DO UPDATE SET
  is_open = excluded.is_open, kind = excluded.kind, open_time = excluded.open_time,
  close_time = excluded.close_time, note = excluded.note, updated_at = excluded.updated_at,
  updated_by = excluded.updated_by
WHERE market_days.source = 'seed'
  AND (market_days.is_open, market_days.kind, market_days.open_time, market_days.close_time,
       market_days.note)
      IS NOT (excluded.is_open, excluded.kind, excluded.open_time, excluded.close_time,
              excluded.note)
"""
_SEED_FEE: Final = f"{_ADD_FEE} ON CONFLICT DO NOTHING"
_SEED_TAX: Final = f"{_ADD_TAX} ON CONFLICT DO NOTHING"


def _year_params(year: CalendarYear, now_text: str) -> dict[str, Any]:
    fields = set(CalendarYear.model_fields)  # 파일의 연도 항목에는 closed·special이 더 있다
    return {**year.model_dump(mode="json", include=fields), "updated_at": now_text}


def _day_params(
    days: Iterable[MarketDay], *, source: str, actor: str, now_text: str
) -> list[dict[str, Any]]:
    return [
        {
            **day.model_dump(mode="json"),
            "year": day.date.year,
            "source": source,
            "updated_at": now_text,
            "updated_by": actor,
        }
        for day in days
    ]


def _rate_params(rows: Iterable[FeeRate | TaxRate], now_text: str) -> list[dict[str, Any]]:
    return [{**row.model_dump(mode="json"), "created_at": now_text} for row in rows]


def _seed_document(name: str, problems: list[str]) -> object:
    return _parse_json(_packaged_text("seeds", name), problems)


def _refuse_seed(name: str, problems: Sequence[str]) -> None:
    if problems:
        raise ContractError(f"시드 {name}이(가) 규칙을 어겼다: {'; '.join(problems)}")


@_ledger_errors()
def load_seeds(conn: sqlite3.Connection, *, now_text: str) -> Mapping[str, int]:
    """캘린더·수수료·세율 시드를 싣고 테이블별로 실제로 쓴 행 수를 돌려준다(4.5절).

    호출자의 트랜잭션 안에서 부른다(여기서 열거나 커밋하지 않는다). 운영자가 가져온 연도와 운영자가
    고친 날짜, 이미 있는 수수료·세율 행은 그대로 둔다.
    """
    problems: list[str] = []
    calendar = _calendar_rows(_seed_document("krx_calendar.json", problems), problems)
    _refuse_seed("krx_calendar.json", problems)
    fees, taxes = _rate_rows(_seed_document("fee_tax.json", problems), problems)
    _refuse_seed("fee_tax.json", problems)

    years = days = 0
    for year, rows in calendar:
        years += conn.execute(_SEED_YEAR, _year_params(year, now_text)).rowcount
        # 운영자가 가져온 연도는 날짜가 전부 운영자의 것이라 `_SEED_DAY`의 조건만으로 남는다.
        params = _day_params(rows, source="seed", actor="migrate", now_text=now_text)
        days += conn.executemany(_SEED_DAY, params).rowcount
    return {
        "market_calendar_years": years,
        "market_days": days,
        "fee_schedules": conn.executemany(_SEED_FEE, _rate_params(fees, now_text)).rowcount,
        "tax_schedules": conn.executemany(_SEED_TAX, _rate_params(taxes, now_text)).rowcount,
    }


def read_universe_seed() -> tuple[str, ...]:
    """유니버스 후보 종목 코드, 파일 순서. 이름·거래 가능 여부는 종목 마스터가 정한다.

    Raises:
        ContractError: 형식이 틀렸거나 같은 코드가 두 번 나온다.
    """
    problems: list[str] = []
    parsed = _read_as(_UniverseFile, _seed_document("universe_seed.json", problems), problems)
    symbols = tuple(item.symbol for item in parsed.candidates) if parsed else ()
    if parsed and not symbols:
        problems.append("candidates: 비어 있다")
    _add_repeats("candidates", symbols, problems)
    _refuse_seed("universe_seed.json", problems)
    return symbols


# --------------------------------------------------------------------------- 운영자의 가져오기

# 충돌 대상은 인덱스 `ux_fee_schedules_key`의 식과 같아야 한다.
_IMPORT_FEE: Final = f"""{_ADD_FEE}
ON CONFLICT (env, instrument_class, coalesce(side, '*'), effective_from, source) DO UPDATE SET
  rate = excluded.rate, rounding = excluded.rounding, round_unit = excluded.round_unit,
  min_fee_krw = excluded.min_fee_krw, effective_to = excluded.effective_to,
  confidence = excluded.confidence, created_at = excluded.created_at
"""
_IMPORT_TAX: Final = f"""{_ADD_TAX}
ON CONFLICT (env, market, instrument_class, effective_from) DO UPDATE SET
  rate = excluded.rate, round_unit = excluded.round_unit, effective_to = excluded.effective_to,
  source = excluded.source, confidence = excluded.confidence, created_at = excluded.created_at
"""


def _read_import_file(path: Path, problems: list[str]) -> dict[str, Any]:
    try:
        # 윈도 편집기가 붙이는 BOM을 받아 준다.
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        problems.append(f"파일을 UTF-8로 읽을 수 없다({type(exc).__name__})")
        return {}
    document = _parse_json(text, problems)
    if isinstance(document, dict):
        return document
    if not problems:
        problems.append("파일: JSON 객체가 아니다")
    return {}


def _claim(document: Mapping[str, Any], names: Iterable[str], source: str) -> None:
    """행의 출처를 운영자로 바꾼다. 시드 파일을 고쳐 가져오면 옛 출처가 적혀 있기 마련이다."""
    for name in names:
        rows = document.get(name)
        for row in rows if isinstance(rows, list) else ():
            if isinstance(row, dict):
                row["source"] = source


@contextmanager
def _current_ledger(settings: CommonSettings) -> Iterator[sqlite3.Connection]:
    """이미 있는 최신 원장을 쓰기로 연다. 만들거나 올리지 않는다."""
    if not settings.ledger_path.is_file():  # connect는 없는 파일을 만든다
        raise _mismatch(None, "원장이 없다. migrate를 먼저 실행한다")
    with _open_ledger(settings) as conn:
        assert_schema(conn)
        owner = _meta(conn, KV_META_PROFILE)
        if owner != settings.profile:
            raise _wrong_profile(owner, settings)
        _accept(conn)
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn


@_ledger_errors()
def import_reference(
    settings: CommonSettings, path: Path, *, wall: WallClock, actor: str
) -> ImportReport:
    """운영자가 확정한 캘린더(`krx_calendar`)나 요율(`fee_tax`) 파일을 싣는다(4.6절).

    캘린더는 파일에 든 연도 전체의 선언이다: 그 연도의 날짜 행을 모두 지우고 다시 넣는다. 전부 한
    트랜잭션이고, 문제가 하나라도 있으면 아무것도 쓰지 않는다. 감사 행은 호출자(CLI)가 쓴다.

    Raises:
        ConfigError: 파일의 내용이 틀렸거나(`problems`에 전부 나열) 다른 프로필의 원장이다.
        SchemaMismatchError: 원장이 없거나 스키마가 다르다.
        LedgerUnavailableError: 원장을 열 수 없거나 잠겨 있다.
    """
    problems: list[str] = []
    document = _read_import_file(path, problems)
    kind = document.get("kind")
    calendar: _CalendarRows = ()
    fees: tuple[FeeRate, ...] = ()
    taxes: tuple[TaxRate, ...] = ()
    if kind == "krx_calendar":
        _claim(document, ("years",), f"operator:{path.name}"[:200])  # source의 길이 한도
        calendar = _calendar_rows(document, problems)
    elif kind == "fee_tax":
        _claim(document, ("fees", "taxes"), "operator")
        fees, taxes = _rate_rows(document, problems)
    elif not problems:
        problems.append("kind: krx_calendar 또는 fee_tax여야 한다")
    if problems:
        raise ConfigError(
            f"{path.name}에 문제가 {len(problems)}건 있어 아무것도 가져오지 않았습니다.",
            problems=problems,
        )

    now_text = utc_text(wall.wall_now())
    days = 0
    with _current_ledger(settings) as conn, _transaction(conn):
        for year, rows in calendar:
            conn.execute(_REPLACE_YEAR, _year_params(year, now_text))
            conn.execute("DELETE FROM market_days WHERE year = :year", {"year": year.year})
            params = _day_params(rows, source="operator", actor=actor, now_text=now_text)
            days += conn.executemany(_ADD_DAY, params).rowcount
        conn.executemany(_IMPORT_FEE, _rate_params(fees, now_text))
        conn.executemany(_IMPORT_TAX, _rate_params(taxes, now_text))
    return ImportReport(
        kind=str(kind),
        years=tuple(year.year for year, _ in calendar),
        days=days,
        fees=len(fees),
        taxes=len(taxes),
    )

"""원장의 연결과 유일한 쓰기 입구(storage.md 5.1~5.5절, 아키텍처 5.8절).

- 쓰기는 `Database.write(fn)`뿐이고 한 프로세스에서 한 번에 하나다. 잠금 경합이면 `fn`을 통째로
  다시 부른다.
- 취소돼도 커밋과 롤백은 끝난다. 그 문장은 자식 태스크가 보내고, 쓰기는 온 취소를 맡아 둔 채
  그것이 끝나기를 기다린다(아키텍처 5.8절의 shield. 자식은 언제나 그 함수 안에서 끝난다).
- 취소된 `BEGIN`과 `fn`의 문장은 **정착**으로 확인한다: aiosqlite의 작업 스레드는 기다리던 쪽이
  취소돼도 큐에 든 문장을 순서대로 끝까지 실행하므로, `SELECT 1`이 다녀오면 앞의 문장은 모두 끝난
  것이다.
- 문장의 기한은 `busy_timeout`이다. 로컬 파일이라 그 밖에 기다릴 것이 없고, 작업 스레드에서 도는
  문장은 밖에서 끊을 수도 없다.
"""

import asyncio
import logging
import re
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Protocol

import aiosqlite

from kiwoom_agent.core.about import SCHEMA_VERSION
from kiwoom_agent.core.clock import Clock, WallClock
from kiwoom_agent.core.errors import (
    AgentError,
    ConfigError,
    ContractError,
    DuplicateKeyError,
    LedgerUnavailableError,
    SchemaMismatchError,
    WriteNotAllowedError,
)
from kiwoom_agent.core.ports_repos import KV_META_PROFILE, DatabasePort, Tx
from kiwoom_agent.core.settings import CommonSettings
from kiwoom_agent.storage import sqlreg
from kiwoom_agent.storage.guard import LedgerRole, make_authorizer, may_write
from kiwoom_agent.storage.migrate import verify_schema
from kiwoom_agent.storage.sqlreg import Stmt

type ConnectFn = Callable[..., Awaitable[aiosqlite.Connection]]  # aiosqlite.connect와 같은 모양
type Param = sqlreg.Param
type Row = sqlreg.Row

BUSY_BACKOFF_S: Final = (0.05, 0.2, 0.8)  # k번째 재시도 전의 대기. 마지막 값을 되풀이한다
WAL_CHECKPOINT_BUSY_MS: Final = 250

_log = logging.getLogger(__name__)

_BEGIN: Final = "BEGIN IMMEDIATE"
_COMMIT: Final = "COMMIT"
_ROLLBACK: Final = "ROLLBACK"
_SYNC_FULL: Final = "PRAGMA synchronous = FULL"
_SYNC_NORMAL: Final = "PRAGMA synchronous = NORMAL"

# 유일 인덱스와 그 컬럼. 표현식 컬럼은 이름이 NULL로 나온다.
_UNIQUE_INDEXES: Final = """
SELECT t.name AS table_name, l.name AS index_name, i.name AS column_name
  FROM sqlite_master AS t JOIN pragma_index_list(t.name) AS l JOIN pragma_index_info(l.name) AS i
 WHERE t.type = 'table' AND l."unique" = 1 AND l.origin <> 'pk'
 ORDER BY t.name, l.name, i.seqno"""


@dataclass(frozen=True, slots=True)
class DbStats:
    """연 뒤로 쌓인 쓰기 통계."""

    writes: int  # 커밋된 트랜잭션
    busy_retries: int  # 잠금 경합으로 `fn`을 다시 부른 횟수
    failures: int  # LedgerUnavailableError로 끝난 write
    last_tx_ms: int
    max_tx_ms: int


@dataclass(frozen=True, slots=True)
class WalCheckpoint:
    """`PRAGMA wal_checkpoint(TRUNCATE)`의 결과. `busy`면 읽는 쪽 때문에 일부만 내려갔다."""

    busy: bool
    log_frames: int
    checkpointed_frames: int


# --------------------------------------------------------------------------- 오류 매핑

# 연결이 내는 실패. 닫힌 aiosqlite 연결은 ValueError를, UTF-8로 옮길 수 없는 글자는 그 하위
# 클래스인 UnicodeError를 낸다.
_FAILURES: Final = (sqlite3.Error, ValueError)
_MISUSE: Final = (sqlite3.ProgrammingError, sqlite3.InterfaceError, UnicodeError)
_UNIQUE_CODES: Final = (sqlite3.SQLITE_CONSTRAINT_UNIQUE, sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY)
_BUSY_CODES: Final = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


class _LedgerBusy(LedgerUnavailableError):
    """쓰기 연결의 잠금 경합. `write`가 이것만 다시 시도한다."""


def _constraint_name(error: Exception, code: int, names: Mapping[str, str]) -> str | None:
    """`UNIQUE constraint failed: …`의 뒷부분에서 제약의 이름을 찾는다."""
    detail = str(error).partition(": ")[2]
    if code == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY:
        return f"pk_{detail.partition('.')[0]}"
    if named := re.fullmatch(r"index '(.+)'", detail):  # 표현식이 든 인덱스
        return named[1]
    return names.get(detail)


def _translated(
    error: Exception, what: str, names: Mapping[str, str], *, dup: bool, retry: bool
) -> AgentError:
    """SQLite 오류 → core 오류(5.5절의 표).

    문구에는 문장 이름과 SQLite의 설명만 싣는다. 제약 위반의 설명에는 제약과 컬럼의 이름뿐이고 행의
    값은 없다.
    """
    code: int = getattr(error, "sqlite_errorcode", 0)
    reason: str = getattr(error, "sqlite_errorname", type(error).__name__)
    if code in _UNIQUE_CODES:
        constraint = _constraint_name(error, code, names)
        if dup:
            return DuplicateKeyError(constraint=constraint)
        return ContractError(f"예상하지 않은 유일 키 충돌입니다({what}: {constraint})")
    if isinstance(error, sqlite3.IntegrityError):
        return ContractError(f"원장의 제약을 어겼습니다({what}: {error})")
    if isinstance(error, _MISUSE):
        return ContractError(f"SQLite에 넘길 수 없는 호출입니다({what}: {reason})")
    if code & 0xFF == sqlite3.SQLITE_AUTH:
        return WriteNotAllowedError(f"이 프로세스에 허용되지 않은 문장입니다({what})")
    if code & 0xFF in _BUSY_CODES:
        busy = _LedgerBusy if retry else LedgerUnavailableError
        return busy(f"원장이 잠겨 있습니다({what}: {reason})")
    return LedgerUnavailableError(f"원장 접근에 실패했습니다({what}: {reason})")


@contextmanager
def _core_errors(
    what: str, names: Mapping[str, str] | None = None, *, dup: bool = False, retry: bool = False
) -> Iterator[None]:
    """감싼 자리의 SQLite 오류를 core 오류로 바꿔 올린다.

    Args:
        what: 문장 이름 또는 제어 문장.
        names: `"<table>.<c1>, <table>.<c2>"` → 유일 인덱스 이름.
        dup: 유일 키 충돌을 `DuplicateKeyError`로 올린다.
        retry: 잠금 경합을 `_LedgerBusy`로 올린다(쓰기 연결에서만).
    """
    try:
        yield
    except _FAILURES as error:
        raise _translated(error, what, names or {}, dup=dup, retry=retry) from error


# --------------------------------------------------------------------------- 문장 실행


def _require_kind(stmt: Stmt, *, write: bool) -> None:
    if not sqlreg.is_registered(stmt):
        raise ContractError("sqlreg에 등록되지 않은 문장입니다")
    if write is (stmt.kind == "select"):
        wanted = "쓰기" if write else "조회"
        raise ContractError(f"{stmt.name}: {wanted} 메서드에 넘길 수 없는 {stmt.kind} 문장입니다")


def _bound(stmt: Stmt, params: Mapping[str, Param] | None) -> Mapping[str, Param]:
    """매개변수의 이름과 타입을 SQLite에 닿기 전에 본다.

    `datetime`과 `float`는 sqlite3가 말없이 다른 표현으로 저장하므로 반드시 여기서 막는다.
    """
    given = params or {}
    if given.keys() != stmt.params:
        missing = ", ".join(sorted(stmt.params - given.keys())) or "없음"
        unknown = ", ".join(sorted(given.keys() - stmt.params)) or "없음"
        raise ContractError(
            f"{stmt.name}: 매개변수가 문장과 다릅니다(빠짐: {missing} / 남음: {unknown})"
        )
    for name, value in given.items():
        if value is None or isinstance(value, str):
            continue
        if not isinstance(value, int) or not -(2**63) <= value < 2**63:
            raise ContractError(
                f"{stmt.name}: :{name}에 넘길 수 없는 값입니다({type(value).__name__})"
            )
    return given


def _rows(stmt: Stmt, fetched: Iterable[sqlite3.Row]) -> list[Row]:
    """SQLite의 행 → dict. 이름이 같은 컬럼은 하나만 남아 값이 조용히 사라지므로 거부한다."""
    rows = list(fetched)
    # `sqlite3.Row`는 대소문자를 가리지 않고 이름을 찾는다.
    if rows and len({name.lower() for name in dict(rows[0])}) < len(rows[0]):
        raise ContractError(f"{stmt.name}: 이름이 같은 컬럼이 있습니다(별칭을 붙여야 합니다)")
    return [dict(row) for row in rows]


class Reader(Protocol):
    """등록된 조회 문장을 실행한다. 행은 컬럼 이름 → 값이다."""

    async def one(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Row | None:
        """첫 행. 없으면 `None`."""
        ...

    async def all(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> list[Row]: ...

    async def scalar(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Any:
        """첫 행의 첫 컬럼. 행이 없으면 `None`."""
        ...


class _Queries(ABC):
    """`Reader`의 세 메서드. 어느 연결에서 읽는지만 하위 클래스가 정한다."""

    @abstractmethod
    async def _fetch(self, stmt: Stmt, params: Mapping[str, Param]) -> list[Row]: ...

    async def all(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> list[Row]:
        _require_kind(stmt, write=False)
        return await self._fetch(stmt, _bound(stmt, params))

    async def one(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Row | None:
        rows = await self.all(stmt, params)
        return rows[0] if rows else None

    async def scalar(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Any:
        row = await self.one(stmt, params)
        return None if row is None else next(iter(row.values()))


class _ConnectionReader(_Queries):
    """읽기 전용 연결. 문장마다 한 번 다녀온다. 트랜잭션을 열면 긴 스냅샷이 WAL을 붙잡는다."""

    def __init__(self, db: "Database", *, tail: bool) -> None:
        self._db = db
        self._tail = tail

    async def _fetch(self, stmt: Stmt, params: Mapping[str, Param]) -> list[Row]:
        # 읽을 때마다 연결을 묻는다. 이 객체는 원장을 열기 전에 만들어지고 닫힌 뒤에도 남는다.
        conn = self._db._read_connection(tail=self._tail)
        with _core_errors(stmt.name):
            return _rows(stmt, await conn.execute_fetchall(stmt.sql, params))


class LedgerTx(_Queries):
    """열려 있는 쓰기 트랜잭션. core `Tx`이자 `Reader`이고, 쓰기 문장의 실행기다.

    `Database.write`만 만들고, `fn`이 돌아오면 닫힌다. 읽기는 쓰기 연결에서 하므로 자기 쓰기를 본다.
    `dup=True`면 유일 키 충돌이 `DuplicateKeyError`이고, 아니면 버그로 보고 `ContractError`다.
    """

    def __init__(
        self, db: "Database", conn: aiosqlite.Connection, *, now: datetime, wall: datetime
    ) -> None:
        self._db = db
        self._conn = conn
        self._now = now
        self._wall = wall
        self._hooks: list[Callable[[], None]] = []
        self._open = True

    @property
    def now(self) -> datetime:
        return self._now

    @property
    def wall(self) -> datetime:
        return self._wall

    def after_commit(self, hook: Callable[[], None]) -> None:
        self._require_open()
        self._hooks.append(hook)

    async def run(
        self, stmt: Stmt, params: Mapping[str, Param] | None = None, *, dup: bool = False
    ) -> int:
        """바뀐 행 수."""
        return (await self._execute(stmt, params, dup=dup)).rowcount

    async def insert(
        self, stmt: Stmt, params: Mapping[str, Param] | None = None, *, dup: bool = False
    ) -> int | None:
        """새 행의 rowid. `ON CONFLICT DO NOTHING`으로 무시됐으면 `None`.

        `WITHOUT ROWID` 표에는 rowid가 없으므로 `run`을 쓴다.
        """
        if stmt.kind != "insert" or stmt.upsert:
            # 새 행을 넣지 않은 문장의 lastrowid는 앞서 넣은 다른 행의 것이다.
            raise ContractError(f"{stmt.name}: insert()는 DO UPDATE가 없는 INSERT만 받습니다")
        cursor = await self._execute(stmt, params, dup=dup)
        return cursor.lastrowid if cursor.rowcount else None

    async def returning(
        self, stmt: Stmt, params: Mapping[str, Param] | None = None, *, dup: bool = False
    ) -> list[Row]:
        """`RETURNING`이 돌려준 행. 순서는 정해져 있지 않다."""
        self._require_write(stmt, returning=True)
        given = _bound(stmt, params)
        with self._statement(stmt, dup=dup):
            return _rows(stmt, await self._conn.execute_fetchall(stmt.sql, given))

    async def run_many(self, stmt: Stmt, rows: Sequence[Mapping[str, Param]]) -> int:
        """같은 문장을 행마다 실행하고 바뀐 행 수의 합을 돌려준다.

        도중에 실패하면 앞의 행은 이미 들어가 있다. 예외를 잡고 이어 가지 않는다.
        """
        self._require_write(stmt)
        given = [_bound(stmt, row) for row in rows]
        with self._statement(stmt):
            return (await self._conn.executemany(stmt.sql, given)).rowcount

    async def _execute(
        self, stmt: Stmt, params: Mapping[str, Param] | None, *, dup: bool
    ) -> aiosqlite.Cursor:
        self._require_write(stmt)
        given = _bound(stmt, params)
        with self._statement(stmt, dup=dup):
            return await self._conn.execute(stmt.sql, given)

    async def _fetch(self, stmt: Stmt, params: Mapping[str, Param]) -> list[Row]:
        with self._statement(stmt):
            return _rows(stmt, await self._conn.execute_fetchall(stmt.sql, params))

    def _require_write(self, stmt: Stmt, *, returning: bool = False) -> None:
        _require_kind(stmt, write=True)
        if stmt.returning is not returning:
            # 돌려줄 행을 다 읽지 않은 문장은 끝나지 않은 것이라 COMMIT이 실패한다.
            raise ContractError(f"{stmt.name}: RETURNING이 있는 문장만 returning()으로 실행합니다")
        if not may_write(self._db.role, stmt):
            raise WriteNotAllowedError(
                f"{self._db.role} 역할은 이 테이블에 쓸 수 없습니다"
                f"({stmt.name}: {stmt.kind} {', '.join(sorted(stmt.writes))})"
            )

    @contextmanager
    def _entered(self) -> Iterator[None]:
        """`fn`이 도는 동안. 빠져나오면 트랜잭션이 닫힌다."""
        token = _INSIDE.set((*_INSIDE.get(), self))
        try:
            yield
        finally:
            _INSIDE.reset(token)
            self._open = False

    def _require_open(self) -> None:
        if not self._open:
            raise ContractError("이미 끝난 트랜잭션입니다")

    def _require_alive(self) -> None:
        """SQLite가 트랜잭션을 스스로 되돌리지 않았는가(디스크 부족, I/O 오류).

        되돌린 뒤의 문장은 하나하나 따로 커밋되므로 보내면 안 된다.
        """
        with _core_errors("in_transaction"):
            alive = self._conn.in_transaction
        if not alive:
            raise LedgerUnavailableError("원장이 트랜잭션을 되돌렸습니다")

    @contextmanager
    def _statement(self, stmt: Stmt, *, dup: bool = False) -> Iterator[None]:
        """문장 하나를 보내는 자리. 모든 문장이 여기를 지난다."""
        self._require_open()
        self._require_alive()
        with _core_errors(stmt.name, self._db._unique_names, dup=dup, retry=True):
            yield

    def _run_hooks(self) -> None:
        for hook in self._hooks:
            try:
                hook()
            except (Exception, asyncio.CancelledError):  # 동기 훅에 온 취소는 남의 것이다
                _log.exception("커밋 후 훅이 실패했다", extra={"event": "db_after_commit_failed"})


# 지금 어느 트랜잭션의 `fn` 안인가. 태스크는 만들어질 때 문맥을 물려받으므로 `fn`이 만든 태스크도
# 자기가 어디에 있는지 안다.
_INSIDE: Final[ContextVar[tuple[LedgerTx, ...]]] = ContextVar("ledger_tx", default=())


def as_ledger_tx(tx: Tx) -> LedgerTx:
    """열려 있는 `LedgerTx`가 아니면 `ContractError`."""
    if not isinstance(tx, LedgerTx):
        raise ContractError("Database.write가 준 트랜잭션이 아닙니다")
    tx._require_open()
    return tx


# --------------------------------------------------------------------------- 끊기면 안 되는 일


async def _to_the_end[T](
    work: Awaitable[T],
) -> tuple[T | BaseException, asyncio.CancelledError | None]:
    """`work`가 끝난 뒤에 그 결과나 예외와, 기다리는 동안 온 취소를 돌려준다.

    취소가 `work`를 기다리는 자리에 닿으면 그 성패를 잃고, 다시 물어도 다음 취소가 그 답까지 지운다.
    그래서 `work`는 자식 태스크가 기다리고 여기서는 자식이 끝나는 것만 본다.
    """
    started = False

    async def outcome() -> T | BaseException:
        nonlocal started
        started = True
        try:
            return await work
        except BaseException as error:
            return error

    child = asyncio.gather(outcome(), return_exceptions=True)
    cancelled: asyncio.CancelledError | None = None
    while not child.done():
        try:
            await asyncio.wait((child,))  # 취소돼도 기다리던 대상은 취소하지 않는다
        except asyncio.CancelledError as error:
            cancelled = error
    if not started:
        # 루프가 내려가며 모든 태스크를 취소했는데 자식은 첫걸음도 떼기 전이었다. 여기서 직접 한다.
        return await outcome(), cancelled
    return child.result()[0], cancelled


class _Control:
    """취소돼도 끝까지 가야 하는 제어 문장을 보내고, 그동안 온 취소를 맡아 둔다(5.3절)."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn
        self.cancelled: asyncio.CancelledError | None = None

    async def run(self, sql: str) -> list[Any]:
        """문장이 끝난 뒤에 돌아온다. 그동안 취소가 몇 번 오든 문장의 성패를 그대로 알린다."""
        outcome, cancelled = await _to_the_end(self._conn.execute_fetchall(sql))
        self.cancelled = cancelled or self.cancelled
        if isinstance(outcome, asyncio.CancelledError):
            # 루프가 내려가며 자식까지 취소했다. 성패는 부르는 쪽이 `in_transaction`으로 판정한다.
            self.cancelled = outcome
            await self.settle()
            return []
        with _core_errors(sql, retry=True):
            if isinstance(outcome, BaseException):
                raise outcome
        return list(outcome)

    async def settle(self) -> None:
        """앞서 보낸 문장이 모두 끝날 때까지 기다린다."""
        await self.run("SELECT 1")

    def raise_if_cancelled(self) -> None:
        if self.cancelled is not None:
            raise self.cancelled


async def _close_all(*connections: aiosqlite.Connection | None) -> None:
    """준 순서대로 전부 닫는다. 도중에 취소되면 나머지도 닫은 뒤 취소를 올린다."""
    cancelled: asyncio.CancelledError | None = None
    for conn in connections:
        if conn is None:
            continue
        outcome, interrupted = await _to_the_end(conn.close())
        cancelled = interrupted or cancelled
        if isinstance(outcome, asyncio.CancelledError):
            cancelled = outcome  # 루프가 내려가며 자식까지 취소했다. 닫기는 스레드가 마저 한다
        elif isinstance(outcome, _FAILURES):
            _log.warning(
                "원장 연결을 닫지 못했다", extra={"event": "db_close_failed"}, exc_info=outcome
            )
        elif isinstance(outcome, BaseException):
            raise outcome
    if cancelled is not None:
        raise cancelled


# --------------------------------------------------------------------------- Database


class Database:
    """`DatabasePort` 구현. 조립 루트와 `testkit.db`만 만든다.

    생성자는 I/O를 하지 않는다. 조립 루트가 열기 전에 저장소를 엮는다.
    """

    def __init__(
        self,
        settings: CommonSettings,
        *,
        role: LedgerRole,
        clock: Clock,
        wall: WallClock,
        connect: ConnectFn = aiosqlite.connect,
        tail: bool = False,
        self_check: bool = True,
    ) -> None:
        self._settings = settings
        self._role = role
        self._clock = clock
        self._wall = wall
        self._connect = connect
        self._has_tail = tail
        self._check_on_open = self_check

        self._opened = False
        self._writer: aiosqlite.Connection | None = None
        self._reading: aiosqlite.Connection | None = None
        self._tailing: aiosqlite.Connection | None = None
        self._unique_names: Mapping[str, str] = {}

        self._lock = asyncio.Lock()
        self._fault_listener: Callable[[LedgerUnavailableError], None] | None = None

        self._writes = 0
        self._busy_retries = 0
        self._failures = 0
        self._last_tx_ms = 0
        self._max_tx_ms = 0
        self._recent_max_ms: int | None = None

    @property
    def role(self) -> LedgerRole:
        return self._role

    @property
    def path(self) -> Path:
        return self._settings.ledger_path

    # ----------------------------------------------------------------- 열고 닫기

    async def open(self) -> None:
        """원장이 이 프로그램과 이 프로필의 것인지 확인하고 역할에 맞는 연결을 연다.

        실패하면 연 연결을 모두 닫고 올린다.

        Raises:
            SchemaMismatchError: 파일이 없다, WAL이 아니다, 스키마가 다르다. `migrate`가 필요하다.
            ConfigError: 다른 프로필의 원장이다.
            LedgerUnavailableError: 파일을 읽을 수 없다.
            ContractError: 두 번 열었다, `API`가 아닌데 tail을 원한다, 등록된 문장이 스키마에 맞지
                않는다.
        """
        if self._has_tail and self._role is not LedgerRole.API:
            raise ContractError("tail 연결은 API 역할만 가집니다")
        async with self._exclusive():
            if self._opened:
                raise ContractError("원장을 두 번 열 수 없습니다")
            reading = writer = tailing = None
            try:
                if not self.path.is_file():
                    raise self._mismatch("원장이 없다. migrate를 먼저 실행한다")
                reading = await self._link(writable=False)
                await self._verify(reading)
                self._unique_names = await self._read_unique_names(reading)
                if self._role is not LedgerRole.READER:
                    writer = await self._link(writable=True)
                if self._has_tail:
                    tailing = await self._link(writable=False)
                if self._check_on_open:
                    await self._explain_statements(reading)
            except BaseException:
                await _close_all(tailing, reading, writer)
                raise
            self._reading, self._writer, self._tailing = reading, writer, tailing
            self._opened = True

    async def close(self) -> None:
        """진행 중인 쓰기가 끝나기를 기다렸다가 모든 연결을 닫는다. 여러 번 불러도 된다."""
        async with self._exclusive():
            # 쓰기 연결을 마지막에 닫는다. 마지막으로 닫히는 연결이 읽기 전용이면 SQLite가 WAL을
            # 주 파일에 합치지 못하고 `-wal`이 남는다.
            connections = (self._tailing, self._reading, self._writer)
            self._tailing = self._reading = self._writer = None
            await _close_all(*connections)

    async def _link(self, *, writable: bool) -> aiosqlite.Connection:
        """연결 하나를 열고 5.1절의 순서대로 준비한다."""
        uri = f"{self.path.absolute().as_uri()}?mode={'rw' if writable else 'ro'}"
        with _core_errors("connect"):
            # 여는 중에 취소된 aiosqlite는 그사이 열린 연결을 닫지도 돌려주지도 않는다. 끝까지 연다.
            conn, cancelled = await _to_the_end(
                self._connect(uri, uri=True, isolation_level=None, cached_statements=512)
            )
            if isinstance(conn, BaseException):
                raise cancelled or conn
        try:
            if cancelled is not None:
                raise cancelled
            with _core_errors("PRAGMA"):
                conn.row_factory = sqlite3.Row
                await self._configure(conn, writable=writable)
                authorizer = make_authorizer(self._role) if writable else None
                if authorizer is not None:
                    await conn.set_authorizer(authorizer)  # 이 뒤로는 PRAGMA도 거부된다
        except BaseException:
            await _close_all(conn)
            raise
        return conn

    async def _configure(self, conn: aiosqlite.Connection, *, writable: bool) -> None:
        async def pragma(text: str) -> Any:
            rows = await conn.execute_fetchall(f"PRAGMA {text}")
            return next((row[0] for row in rows), None)

        async def switch_on(name: str) -> None:
            # SQLite는 지원하지 않는 PRAGMA를 오류 없이 무시한다. 다시 읽어 확인한다.
            await pragma(f"{name} = ON")
            if await pragma(name) != 1:
                raise LedgerUnavailableError(f"SQLite가 {name}을(를) 켜지 못했습니다")

        await pragma(f"busy_timeout = {self._settings.sqlite_busy_timeout_ms}")
        if (mode := await pragma("journal_mode")) != "wal":
            raise self._mismatch(f"journal_mode가 wal이 아니라 {mode}이다")
        await pragma("synchronous = NORMAL")
        await switch_on("foreign_keys")
        await pragma("temp_store = MEMORY")
        if not writable:
            await switch_on("query_only")

    def _mismatch(self, reason: str) -> SchemaMismatchError:
        error = SchemaMismatchError(expected=SCHEMA_VERSION, found=None)
        error.safe_message_ko = f"{error.safe_message_ko}: {reason}"
        return error

    async def _verify(self, conn: aiosqlite.Connection) -> None:
        """스키마와 프로필을 대조한다(F51)."""
        with _core_errors("schema"):
            version = next(iter(await conn.execute_fetchall("PRAGMA user_version")))[0]
            tables = {
                row["name"]
                for row in await conn.execute_fetchall(
                    "SELECT name FROM sqlite_master"
                    " WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            applied: list[tuple[int, str]] = []
            if "schema_migrations" in tables:
                applied = [
                    (row["version"], row["checksum"])
                    for row in await conn.execute_fetchall(
                        "SELECT version, checksum FROM schema_migrations"
                    )
                ]
        verify_schema(user_version=version, applied=applied, tables=tables)

        with _core_errors("profile"):
            stored = await conn.execute_fetchall(
                "SELECT value_json FROM kv WHERE namespace = ? AND key = ?", KV_META_PROFILE
            )
        owner = next((sqlreg.from_json(row["value_json"]) for row in stored), None)
        if owner != self._settings.profile:
            raise ConfigError(
                f"이 원장은 프로필 {owner or '(기록 없음)'}의 것입니다"
                f"(지금 설정은 {self._settings.profile})."
            )

    async def _read_unique_names(self, conn: aiosqlite.Connection) -> dict[str, str]:
        """SQLite가 오류에 적는 컬럼 목록 → 유일 인덱스 이름(5.5절)."""
        columns: dict[str, list[str]] = {}
        with _core_errors("schema"):
            for table, index, column in await conn.execute_fetchall(_UNIQUE_INDEXES):
                columns.setdefault(index, []).append(f"{table}.{column}")
        return {", ".join(names): index for index, names in columns.items()}

    # ----------------------------------------------------------------- 읽기

    def reader(self, tx: Tx | None = None, *, tail: bool = False) -> Reader:
        """`tx`가 있으면 그 트랜잭션, 없으면 읽기 연결(`tail=True`면 tail 연결).

        읽기 연결은 문장마다 그때까지 커밋된 상태를 본다.

        Raises:
            ContractError: 이 원장의 열린 트랜잭션이 아니다, tail 없이 만든 원장이다.
        """
        if tx is not None:
            return self._own(tx)
        if tail and not self._has_tail:
            raise ContractError("tail 연결 없이 만든 원장입니다")
        return _ConnectionReader(self, tail=tail)

    def _own(self, tx: Tx) -> LedgerTx:
        ledger_tx = as_ledger_tx(tx)
        if ledger_tx._db is not self:
            raise ContractError("다른 원장의 트랜잭션입니다")
        return ledger_tx

    def _read_connection(self, *, tail: bool) -> aiosqlite.Connection:
        return self._require(self._tailing if tail else self._reading)

    def _require(self, conn: aiosqlite.Connection | None) -> aiosqlite.Connection:
        if conn is None:
            raise LedgerUnavailableError("원장이 열려 있지 않습니다")
        return conn

    async def self_check(self) -> None:
        """등록된 문장 전부의 실행 계획을 검사한다. 문제가 있으면 `ContractError`."""
        async with self._exclusive():  # 도중에 `close`가 연결을 닫지 않게 한다
            await self._explain_statements(self._read_connection(tail=False))

    async def _explain_statements(self, conn: aiosqlite.Connection) -> None:
        problems: list[str] = []
        for stmt, sql, params in sqlreg.explain_jobs():
            try:
                plan = [str(row["detail"]) for row in await conn.execute_fetchall(sql, params)]
            except sqlite3.Error as error:
                problems.append(f"{stmt.name}: {error}")
                continue
            if (problem := sqlreg.check_plan(stmt, plan)) is not None:
                problems.append(problem)
        if problems:
            raise ContractError(f"등록된 SQL이 원장과 맞지 않습니다: {'; '.join(problems)}")

    # ----------------------------------------------------------------- 쓰기

    async def write[T](
        self,
        fn: Callable[[Tx], Awaitable[T]],
        *,
        durable: bool = False,
        critical: bool = False,
    ) -> T:
        """`BEGIN IMMEDIATE` → `fn(tx)` → `COMMIT`(계약은 `DatabasePort.write`).

        Args:
            durable: 이 커밋만 `synchronous=FULL`로 디스크까지 내린다. `TRADER`만 쓴다.
            critical: 잠금 경합을 더 오래 버티고, 끝내 실패하면 장애 리스너를 부른다.
        """
        try:
            return await self._write(fn, durable=durable, critical=critical)
        except LedgerUnavailableError as error:
            self._failures += 1
            if critical:
                self._report_fault(error)
            raise

    async def _write[T](
        self, fn: Callable[[Tx], Awaitable[T]], *, durable: bool, critical: bool
    ) -> T:
        self._read_connection(tail=False)  # 닫힌 원장은 역할 위반보다 먼저 알린다
        if self._role is LedgerRole.READER:
            raise WriteNotAllowedError("읽기 전용으로 연 원장입니다")
        if durable and self._role is not LedgerRole.TRADER:
            raise ContractError("내구성 쓰기는 TRADER 역할만 할 수 있습니다")
        settings = self._settings
        retries = (
            settings.sqlite_busy_retries_critical if critical else settings.sqlite_busy_retries
        )
        # 재시도를 기다리는 동안에도 락을 놓지 않는다. 쓰는 순서가 곧 이벤트의 순서다.
        async with self._exclusive():
            conn = self._require(self._writer)
            retried = 0
            while True:
                try:
                    return await self._attempt(conn, fn, durable=durable)
                except _LedgerBusy as busy:
                    if retried == retries:
                        raise LedgerUnavailableError(
                            f"원장이 계속 잠겨 있습니다({retries + 1}회 시도)"
                        ) from busy
                pause = BUSY_BACKOFF_S[min(retried, len(BUSY_BACKOFF_S) - 1)]
                retried += 1
                self._busy_retries += 1
                await self._clock.sleep(pause)

    async def _attempt[T](
        self, conn: aiosqlite.Connection, fn: Callable[[Tx], Awaitable[T]], *, durable: bool
    ) -> T:
        """트랜잭션 한 번. 어떻게 끝나든 열린 트랜잭션도 `synchronous=FULL`도 남기지 않는다."""
        started = self._wall.wall_monotonic()
        control = _Control(conn)
        try:
            for sql in (_SYNC_FULL, _BEGIN) if durable else (_BEGIN,):
                # 여기서 온 취소는 맡아 두지 않는다. 잠금을 쥔 쪽이 이 쓰기를 취소하고 끝나기를
                # 기다리면 교착하기 때문이다. 문장의 성패는 중단 절차가 정착한 뒤에 확인한다.
                with _core_errors(sql, retry=True):
                    await conn.execute_fetchall(sql)
            tx = LedgerTx(self, conn, now=self._clock.now(), wall=self._wall.wall_now())
            with tx._entered():
                result = await fn(tx)
            tx._require_alive()
            await control.run(_COMMIT)
            if conn.in_transaction:  # 성패를 잃은 COMMIT이 실패했다
                control.raise_if_cancelled()
        except BaseException as error:
            if isinstance(error, asyncio.CancelledError):
                control.cancelled = error
            try:
                await self._abort(conn, control, durable=durable)
            finally:
                control.raise_if_cancelled()  # 취소는 다른 어떤 오류에도 가려지지 않는다
            raise

        if durable:
            await self._relax(control)
        self._note_commit(round((self._wall.wall_monotonic() - started) * 1000))
        tx._run_hooks()
        control.raise_if_cancelled()  # 이미 커밋됐으므로 통계와 훅까지 마치고 올린다
        return result

    async def _abort(self, conn: aiosqlite.Connection, control: _Control, *, durable: bool) -> None:
        # `BEGIN`이나 `fn`이 취소됐으면 그 문장이 아직 도는 중일 수 있다.
        await control.settle()
        if conn.in_transaction:
            await control.run(_ROLLBACK)
        if durable:
            await self._relax(control)

    async def _relax(self, control: _Control) -> None:
        """`synchronous`를 되돌린다. 실패해도 FULL로 남아 느릴 뿐이므로 결과를 바꾸지 않는다."""
        try:
            await control.run(_SYNC_NORMAL)
        except AgentError:
            _log.warning(
                "synchronous를 NORMAL로 되돌리지 못했다",
                extra={"event": "db_sync_restore_failed"},
                exc_info=True,
            )

    @asynccontextmanager
    async def _exclusive(self) -> AsyncIterator[None]:
        """쓰기 연결을 혼자 쓴다. 이 원장의 트랜잭션 안에서 부르면 교착이므로 거부한다.

        부른 태스크만 보면 모자란다. `clock.wait_for`나 `TaskGroup`을 거치면 자식 태스크가 부르고,
        `fn`이 그것을 기다리면 똑같이 교착이다.
        """
        if any(tx._db is self and tx._open for tx in _INSIDE.get()):
            raise ContractError("쓰기 트랜잭션 안에서 원장의 쓰기 락을 다시 얻을 수 없습니다")
        async with self._lock:
            yield

    # ----------------------------------------------------------------- 관측과 정비

    def set_fault_listener(self, listener: Callable[[LedgerUnavailableError], None] | None) -> None:
        """`critical` 쓰기가 원장 장애로 끝날 때 예외를 올리기 직전에 동기로 부른다(F49)."""
        self._fault_listener = listener

    def _report_fault(self, error: LedgerUnavailableError) -> None:
        if self._fault_listener is None:
            return
        try:
            self._fault_listener(error)
        except (Exception, asyncio.CancelledError):  # 동기 콜백에 온 취소는 남의 것이다
            _log.exception(
                "원장 장애 리스너가 실패했다", extra={"event": "db_fault_listener_failed"}
            )

    def _note_commit(self, elapsed_ms: int) -> None:
        self._writes += 1
        self._last_tx_ms = elapsed_ms
        self._max_tx_ms = max(self._max_tx_ms, elapsed_ms)
        self._recent_max_ms = max(self._recent_max_ms or 0, elapsed_ms)
        if elapsed_ms >= self._settings.sqlite_tx_slow_ms:
            _log.warning(
                "원장 트랜잭션이 느리다", extra={"event": "db_tx_slow", "elapsed_ms": elapsed_ms}
            )

    def tx_slow_ms(self) -> int | None:
        """지난번에 부른 뒤로 커밋된 트랜잭션의 최대 소요(ms). 없었으면 `None`."""
        recent, self._recent_max_ms = self._recent_max_ms, None
        return recent

    def stats(self) -> DbStats:
        return DbStats(
            writes=self._writes,
            busy_retries=self._busy_retries,
            failures=self._failures,
            last_tx_ms=self._last_tx_ms,
            max_tx_ms=self._max_tx_ms,
        )

    async def wal_checkpoint(self) -> WalCheckpoint:
        """WAL을 주 파일에 합치고 비운다. 읽는 쪽이 있으면 오래 기다리지 않고 되는 만큼만 한다."""
        if self._role is not LedgerRole.TRADER:
            raise WriteNotAllowedError("WAL 정리는 TRADER 역할만 할 수 있습니다")
        async with self._exclusive():
            control = _Control(self._require(self._writer))
            try:
                await control.run(f"PRAGMA busy_timeout = {WAL_CHECKPOINT_BUSY_MS}")
                control.raise_if_cancelled()
                rows = await control.run("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                await control.run(f"PRAGMA busy_timeout = {self._settings.sqlite_busy_timeout_ms}")
                control.raise_if_cancelled()
            busy, log_frames, checkpointed = rows[0]
            return WalCheckpoint(bool(busy), log_frames, checkpointed)


def as_database(db: DatabasePort) -> Database:
    """저장소 구현은 구체 `Database`에만 붙는다. 아니면 `ContractError`."""
    if not isinstance(db, Database):
        raise ContractError(f"저장소는 storage.db.Database가 필요합니다({type(db).__name__})")
    return db


class RepoBase:
    """모든 `Sqlite*Repo`의 바탕. 바뀌는 상태가 없어 여러 태스크가 함께 써도 된다."""

    def __init__(self, db: DatabasePort, *, use_tail: bool = False) -> None:
        self._db = as_database(db)
        self._reads = self._db.reader(tail=use_tail)

    def _r(self, tx: Tx | None) -> Reader:
        """`tx`가 있으면 그 트랜잭션, 없으면 읽기 연결."""
        return self._reads if tx is None else self._db.reader(tx)

    def _w(self, tx: Tx) -> LedgerTx:
        """쓰기 실행기. 이 원장의 열린 트랜잭션이 아니면 `ContractError`."""
        return self._db._own(tx)

"""문장 실행기의 검사와 SQLite 오류 매핑(storage.md 5.4절, 5.5절)."""

import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager, closing
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Any

import aiosqlite
import pytest

from kiwoom_agent.core.errors import (
    CONSTRAINT_LIVE_ORDER_PER_SYMBOL,
    CONSTRAINT_ORDER_BROKER_NO,
    CONSTRAINT_ORDER_CLIENT_KEY,
    AgentError,
    ContractError,
    DuplicateKeyError,
    LedgerUnavailableError,
    WriteNotAllowedError,
)
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage.db import Database, LedgerTx, Reader, as_ledger_tx
from kiwoom_agent.storage.guard import LedgerRole
from kiwoom_agent.storage.migrate import migrate
from kiwoom_agent.storage.sqlreg import Param, Stmt, register
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

T0, T1 = "2026-12-23T00:00:00.000000Z", "2026-12-23T01:00:00.000000Z"
SID = "0123456789abcdef012345"

PUT = register(
    "kv.test_errors_put",
    "INSERT INTO kv (namespace, key, value_json, updated_at)"
    f" VALUES ('test', :key, :value_json, '{T0}')",
)
PUT_RETURNING = register("kv.test_errors_put_returning", f"{PUT.sql} RETURNING key")
UPSERT = register(
    "kv.test_errors_upsert",
    f"{PUT.sql} ON CONFLICT (namespace, key) DO UPDATE SET value_json = excluded.value_json",
)
TOUCH = register("kv.test_errors_touch", "UPDATE kv SET value_json = '0' WHERE namespace = 'test'")
KEYS = register("kv.test_errors_keys", "SELECT key FROM kv WHERE namespace = 'test' ORDER BY key")
ECHO = register("kv.test_errors_echo", "SELECT :value_json AS value_json, :key AS key")
PAIR = register(
    "kv.test_errors_pair",
    "SELECT a.key, b.key FROM kv AS a JOIN kv AS b USING (namespace, key)"
    " WHERE a.namespace = 'test' AND a.key = :key",
)
PUT_PAIR = register("kv.test_errors_put_pair", f"{PUT.sql} RETURNING key, value_json AS KEY")

BEAT = register(
    "ops.test_errors_beat",
    "INSERT INTO heartbeats (component, process, instance_id, status, seq, started_at, wall_at,"
    f" clock_now, clock_kind, detail_json) VALUES ('x', 'api', 'i', 'ok', 0, '{T0}', '{T0}',"
    f" '{T0}', 'system', '{{}}')",
)
SESSION = register(
    "commands.test_errors_session",
    "INSERT INTO auth_sessions (sid, username, created_at, expires_at)"
    f" VALUES ('{SID}', 'tester', '{T0}', '{T1}')",
)
COMMAND = register(
    "commands.test_errors_command",
    "INSERT INTO commands (type, payload_json, priority, status, source, actor, idempotency_key,"
    " created_at, expires_at) VALUES ('pause', '{}', :priority, 'pending', 'cli', :actor,"
    f" 'key-00001', '{T0}', '{T1}')",
)
BLOCK = register(
    "account.test_errors_block",
    "INSERT INTO symbol_blocks (symbol, reason, scope, created_at)"
    f" VALUES ('005930', 'manual', 'ALL', '{T0}')",
)
FEE = register(
    "reference.test_errors_fee",
    "INSERT INTO fee_schedules (env, instrument_class, side, rate, rounding, round_unit,"
    " min_fee_krw, effective_from, source, confidence, created_at) VALUES ('sim', 'STOCK', NULL,"
    f" '0.1', 'floor', 1, 0, '2026-12-23', 'operator', 'recall', '{T0}')",
)
WATCH = register(
    "reference.test_errors_watch",
    "INSERT INTO watchlist_entries (symbol, trade_date, rank, role)"
    " VALUES ('005930', '2026-12-23', 1, 'core')",
)
ORDER = register(
    "orders.test_errors_order",
    "INSERT INTO orders (id, client_key, intent_id, seq, trade_date, symbol, side, order_type, qty,"
    " limit_price, purpose, state, needs_operator, broker_order_no, filled_qty, filled_amount_krw,"
    " canceled_qty, fee_krw, tax_krw, fee_tax_source, not_sent_resends, reauth_resend_used,"
    " reprice_count, created_at, updated_at) VALUES (:id, :client_key, 'intent', 1, '2026-12-23',"
    " :symbol, 'BUY', 'LIMIT', 1, 1000, 'ENTRY', 'SUBMITTED', 0, :broker_no, 0, 0, 0, 0, 0,"
    f" 'estimated', 0, 0, 0, '{T0}', '{T0}')",
)
A = {"key": "a", "value_json": "1"}
COMMAND_1 = {"priority": 5, "actor": "tester"}
ORDER_1 = {"id": 1, "client_key": "c-1", "symbol": "005930", "broker_no": "0000001"}
ORDER_2 = {"id": 2, "client_key": "c-2", "symbol": "000660", "broker_no": "0000002"}


class Wire:
    """`connect` 자리에 끼어 연결을 붙잡고, SQLite가 실제로 실행한 문장을 적는다."""

    def __init__(self) -> None:
        self.connections: dict[str, aiosqlite.Connection] = {}
        self.executed: list[str] = []

    async def connect(self, database: str, **kwargs: Any) -> aiosqlite.Connection:
        conn = await tracked_connect(database, **kwargs)
        await conn.set_trace_callback(self.executed.append)
        self.connections[database.rpartition("mode=")[2]] = conn
        return conn

    @property
    def writer(self) -> aiosqlite.Connection:
        return self.connections["rw"]

    @property
    def reader(self) -> aiosqlite.Connection:
        return self.connections["ro"]


@asynccontextmanager
async def opened(
    tmp_path: Path, clock: VirtualClock, wire: Wire | None = None
) -> AsyncIterator[Database]:
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    migrate(settings, wall=clock, ids=SystemIdFactory())
    connect = tracked_connect if wire is None else wire.connect
    db = Database(settings, role=LedgerRole.TRADER, clock=clock, wall=clock, connect=connect)
    await db.open()
    try:
        yield db
    finally:
        await db.close()


async def in_tx[T](db: Database, use: Callable[[LedgerTx], Awaitable[T]]) -> T:
    async def fn(tx: Tx) -> T:
        return await use(as_ledger_tx(tx))

    return await db.write(fn)


async def keys(reader: Reader) -> list[str]:
    return [row["key"] for row in await reader.all(KEYS)]


# --------------------------------------------------------------------------- 매개변수


@pytest.mark.parametrize(
    ("params", "problem"),
    [
        (None, "빠짐: key, value_json / 남음: 없음"),
        ({"key": "a"}, "빠짐: value_json / 남음: 없음"),
        (A | {"ttl": 1, "extra": 2}, "빠짐: 없음 / 남음: extra, ttl"),
        ({"key": "a", "value": "1"}, "빠짐: value_json / 남음: value"),
        ({":key": "a", "value_json": "1"}, "빠짐: key / 남음: :key"),
        # 앞의 셋은 sqlite3가 말없이 다른 표현으로 저장한다.
        (A | {"value_json": datetime(2026, 12, 23, tzinfo=UTC)}, ":value_json에 넘길 수 없"),
        (A | {"value_json": date(2026, 12, 23)}, ":value_json에 넘길 수 없"),
        (A | {"value_json": 1.5}, ":value_json에 넘길 수 없"),
        (A | {"value_json": Decimal("1.5")}, ":value_json에 넘길 수 없"),
        (A | {"value_json": b"1"}, ":value_json에 넘길 수 없"),
        (A | {"value_json": {"a": 1}}, ":value_json에 넘길 수 없"),
        (A | {"value_json": ["a"]}, ":value_json에 넘길 수 없"),
        (A | {"value_json": 2**63}, ":value_json에 넘길 수 없"),
        (A | {"value_json": -(2**63) - 1}, ":value_json에 넘길 수 없"),
    ],
)
@virtual
async def test_param_names_and_types_checked(
    tmp_path: Path, clock: VirtualClock, params: Any, problem: str
) -> None:
    wire = Wire()

    async def use(tx: LedgerTx) -> None:
        before = len(wire.executed)
        for stmt, attempt in (
            (PUT, tx.run(PUT, params)),
            (PUT, tx.insert(PUT, params)),
            (PUT, tx.run_many(PUT, [A, params or {}])),
            (PUT_RETURNING, tx.returning(PUT_RETURNING, params)),
            (ECHO, tx.one(ECHO, params)),
            (ECHO, db.reader().one(ECHO, params)),
        ):
            with pytest.raises(ContractError) as caught:
                await attempt
            message = caught.value.safe_message_ko
            assert message.startswith(f"{stmt.name}: ")
            assert problem in message
        assert wire.executed[before:] == []  # SQLite에 닿기 전에 거부했다

    async with opened(tmp_path, clock, wire) as db:
        await in_tx(db, use)


class Color(StrEnum):
    RED = "red"


@virtual
async def test_accepted_values_come_back(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(tmp_path, clock) as db:
        for value, stored in (
            ("글", "글"),
            (Color.RED, "red"),
            (True, 1),
            (False, 0),
            (None, None),
            (2**63 - 1, 2**63 - 1),
            (-(2**63), -(2**63)),
        ):
            assert await db.reader().scalar(ECHO, A | {"value_json": value}) == stored
        with pytest.raises(ContractError):  # UTF-8로 옮길 수 없는 글자
            await db.reader().scalar(ECHO, A | {"value_json": "\ud800"})


# --------------------------------------------------------------------------- 문장과 메서드


@virtual
async def test_write_statement_on_reader_rejected(tmp_path: Path, clock: VirtualClock) -> None:
    async def use(tx: LedgerTx) -> None:
        for reader in (db.reader(), tx):
            for stmt in (PUT, PUT_RETURNING, UPSERT):
                for method in (reader.all, reader.one, reader.scalar):
                    with pytest.raises(ContractError, match=stmt.name):
                        await method(stmt, A)

    async with opened(tmp_path, clock) as db:
        await in_tx(db, use)
        assert await keys(db.reader()) == []


@virtual
async def test_write_methods_refuse_statements_they_cannot_report(
    tmp_path: Path, clock: VirtualClock
) -> None:
    unregistered = replace(PUT, name="kv.test_errors_unregistered")

    async def use(tx: LedgerTx) -> None:
        for attempt in (
            tx.run(KEYS),
            tx.insert(KEYS),
            tx.returning(KEYS),
            tx.run_many(KEYS, []),
            tx.insert(TOUCH),
            tx.insert(UPSERT, A),  # 갱신으로 끝나면 lastrowid가 다른 행의 것이다
            tx.run(PUT_RETURNING, A),  # 읽지 않은 행이 남아 COMMIT이 막힌다
            tx.run_many(PUT_RETURNING, [A]),
            tx.returning(PUT, A),
            tx.run(unregistered, A),
            tx.run_many(unregistered, []),
            tx.all(replace(KEYS)),
            db.reader().all(replace(KEYS)),
        ):
            with pytest.raises(ContractError):
                await attempt
        assert await keys(tx) == []

    async with opened(tmp_path, clock) as db:
        await in_tx(db, use)


@virtual
async def test_columns_of_one_name_are_refused(tmp_path: Path, clock: VirtualClock) -> None:
    """행은 dict라서 하나만 남는다. 조인에 별칭을 빠뜨린 값이 조용히 사라지면 안 된다."""

    async def use(tx: LedgerTx) -> None:
        await tx.run(PUT, A)
        with pytest.raises(ContractError, match=PAIR.name):
            await tx.one(PAIR, {"key": "a"})
        with pytest.raises(ContractError, match=PUT_PAIR.name):
            await tx.returning(PUT_PAIR, A | {"key": "b"})

    async with opened(tmp_path, clock) as db:
        await in_tx(db, use)
        with pytest.raises(ContractError, match=PAIR.name):
            await db.reader().scalar(PAIR, {"key": "a"})


@virtual
async def test_finished_transaction_is_unusable(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(tmp_path / "one", clock) as db, opened(tmp_path / "two", clock) as other:
        kept: list[LedgerTx] = []

        async def keep(tx: LedgerTx) -> None:
            with pytest.raises(ContractError, match="다른 원장"):
                other.reader(tx)
            kept.append(tx)
            if len(kept) == 2:
                raise ValueError("업무 오류")

        await in_tx(db, keep)
        with pytest.raises(ValueError, match="업무 오류"):
            await in_tx(db, keep)

        for tx in kept:  # 커밋된 것과 롤백된 것
            for attempt in (tx.run(PUT, A), tx.run_many(PUT, [A]), tx.all(KEYS)):
                with pytest.raises(ContractError, match="이미 끝난"):
                    await attempt
            for use in (
                partial(tx.after_commit, lambda: None),
                partial(as_ledger_tx, tx),
                partial(db.reader, tx),
            ):
                with pytest.raises(ContractError, match="이미 끝난"):
                    use()
        assert await keys(db.reader()) == []


class ForeignTx:
    """core `Tx`의 모양은 갖췄지만 `Database.write`가 만든 것이 아니다."""

    now = wall = datetime(2026, 12, 23, tzinfo=UTC)

    def after_commit(self, hook: Callable[[], None]) -> None: ...


def test_as_ledger_tx_refuses_other_implementations() -> None:
    with pytest.raises(ContractError):
        as_ledger_tx(ForeignTx())


# --------------------------------------------------------------------------- 제약 위반


@pytest.mark.parametrize(
    ("stmt", "present", "added", "constraint"),
    [
        pytest.param(PUT, A, A, "pk_kv", id="composite-primary-key"),
        pytest.param(SESSION, {}, {}, "pk_auth_sessions", id="text-primary-key"),
        pytest.param(BEAT, {}, {}, "pk_heartbeats", id="without-rowid"),
        pytest.param(ORDER, ORDER_1, ORDER_2 | {"id": 1}, "pk_orders", id="integer-primary-key"),
        pytest.param(COMMAND, COMMAND_1, COMMAND_1, "ux_commands_idem", id="two-columns"),
        pytest.param(BLOCK, {}, {}, "ux_symbol_blocks_active", id="partial"),
        pytest.param(FEE, {}, {}, "ux_fee_schedules_key", id="expression"),
        pytest.param(
            ORDER,
            ORDER_1,
            ORDER_2 | {"client_key": "c-1"},
            CONSTRAINT_ORDER_CLIENT_KEY,
            id="order-client-key",
        ),
        pytest.param(
            ORDER,
            ORDER_1,
            ORDER_2 | {"broker_no": "0000001"},
            CONSTRAINT_ORDER_BROKER_NO,
            id="order-broker-no",
        ),
        pytest.param(
            ORDER,
            ORDER_1,
            ORDER_2 | {"symbol": "005930"},
            CONSTRAINT_LIVE_ORDER_PER_SYMBOL,
            id="live-order-per-symbol",
        ),
    ],
)
@virtual
async def test_unique_violation_names_constraint(
    tmp_path: Path,
    clock: VirtualClock,
    stmt: Stmt,
    present: Mapping[str, Param],
    added: Mapping[str, Param],
    constraint: str,
) -> None:
    async def use(tx: LedgerTx) -> None:
        for attempt in (tx.run(stmt, added, dup=True), tx.insert(stmt, added, dup=True)):
            with pytest.raises(DuplicateKeyError) as caught:
                await attempt
            assert caught.value.constraint == constraint
            assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
        # `dup`를 주지 않은 문장의 충돌은 호출자가 예상하지 못한 것이다.
        for attempt in (tx.run(stmt, added), tx.run_many(stmt, [added])):
            with pytest.raises(ContractError, match=rf"{stmt.name}: {constraint}\)"):
                await attempt

    async with opened(tmp_path, clock) as db:
        # 부모 행 없이 넣으려고 외래 키를 보지 않는 보통의 연결을 쓴다.
        with closing(sqlite3.connect(db.path, isolation_level=None)) as conn:
            conn.execute(stmt.sql, present)
        await in_tx(db, use)


@virtual
async def test_returning_reports_duplicates_too(tmp_path: Path, clock: VirtualClock) -> None:
    async def use(tx: LedgerTx) -> None:
        assert await tx.returning(PUT_RETURNING, A) == [{"key": "a"}]
        with pytest.raises(DuplicateKeyError) as caught:
            await tx.returning(PUT_RETURNING, A, dup=True)
        assert caught.value.constraint == "pk_kv"
        with pytest.raises(ContractError, match="pk_kv"):
            await tx.returning(PUT_RETURNING, A)

    async with opened(tmp_path, clock) as db:
        await in_tx(db, use)


@pytest.mark.parametrize(
    ("stmt", "params", "problem"),
    [
        pytest.param(COMMAND, {"priority": 10, "actor": "가"}, "CHECK constraint", id="check"),
        pytest.param(COMMAND, {"priority": 1, "actor": None}, "commands.actor", id="not-null"),
        pytest.param(WATCH, {}, "FOREIGN KEY constraint", id="foreign-key"),
        pytest.param(COMMAND, {"priority": "비밀", "actor": "가"}, "commands.priority", id="type"),
    ],
)
@virtual
async def test_check_notnull_fk_are_contract_errors(
    tmp_path: Path, clock: VirtualClock, stmt: Stmt, params: Mapping[str, Param], problem: str
) -> None:
    async def use(tx: LedgerTx) -> None:
        for dup in (False, True):
            with pytest.raises(ContractError) as caught:
                await tx.run(stmt, params, dup=dup)
            assert stmt.name in caught.value.safe_message_ko
            assert problem in caught.value.safe_message_ko
            assert "비밀" not in caught.value.safe_message_ko

    async with opened(tmp_path, clock) as db:
        await in_tx(db, use)


@virtual
async def test_statement_error_keeps_tx_usable(tmp_path: Path, clock: VirtualClock) -> None:
    async def use(tx: LedgerTx) -> None:
        await tx.run(PUT, A)
        with pytest.raises(DuplicateKeyError):
            await tx.run(PUT, A, dup=True)
        with pytest.raises(ContractError):
            await tx.run(PUT, {"key": "", "value_json": "1"})
        await tx.run(PUT, {"key": "b", "value_json": "2"})

    async with opened(tmp_path, clock) as db:
        await in_tx(db, use)
        assert await keys(db.reader()) == ["a", "b"]


# --------------------------------------------------------------------------- 그 밖의 오류


def sqlite_error(kind: type[sqlite3.Error], name: str) -> sqlite3.Error:
    error = kind("injected")
    error.sqlite_errorcode = getattr(sqlite3, name)
    error.sqlite_errorname = name
    return error


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (sqlite_error(sqlite3.DatabaseError, "SQLITE_AUTH"), WriteNotAllowedError),
        (sqlite_error(sqlite3.IntegrityError, "SQLITE_CONSTRAINT_TRIGGER"), ContractError),
        (sqlite_error(sqlite3.InterfaceError, "SQLITE_MISUSE"), ContractError),
        (sqlite3.ProgrammingError("injected"), ContractError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_READONLY"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_FULL"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_IOERR_WRITE"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_CANTOPEN"), LedgerUnavailableError),
        (sqlite_error(sqlite3.DatabaseError, "SQLITE_CORRUPT"), LedgerUnavailableError),
        (sqlite_error(sqlite3.DatabaseError, "SQLITE_NOTADB"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_ERROR"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_BUSY"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_BUSY_SNAPSHOT"), LedgerUnavailableError),
        (sqlite_error(sqlite3.OperationalError, "SQLITE_LOCKED"), LedgerUnavailableError),
        (ValueError("Connection closed"), LedgerUnavailableError),
    ],
    ids=lambda value: getattr(value, "sqlite_errorname", None) or getattr(value, "__name__", None),
)
@virtual
async def test_sqlite_errors_become_core_errors(
    tmp_path: Path,
    clock: VirtualClock,
    monkeypatch: pytest.MonkeyPatch,
    raised: Exception,
    expected: type[AgentError],
) -> None:
    wire = Wire()

    async def fail(*args: object) -> None:
        raise raised

    async def use(tx: LedgerTx) -> None:
        with monkeypatch.context() as patch:
            patch.setattr(wire.writer, "execute", fail)
            with pytest.raises(expected) as caught:
                await tx.run(PUT, A)
        assert caught.value.__cause__ is raised
        assert PUT.name in caught.value.safe_message_ko

    async with opened(tmp_path, clock, wire) as db:
        await in_tx(db, use)
        with monkeypatch.context() as patch:
            patch.setattr(wire.reader, "execute_fetchall", fail)
            with pytest.raises(expected, match=KEYS.name):
                await db.reader().all(KEYS)
        assert (await db.reader().all(KEYS), db.stats().busy_retries) == ([], 0)


@virtual
async def test_busy_read_connection_is_not_retried(
    tmp_path: Path, clock: VirtualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """클로저를 다시 부르는 것은 쓰기 연결이 잠금에 밀렸을 때뿐이다."""
    wire = Wire()
    calls = 0

    async def busy(*args: object) -> None:
        raise sqlite_error(sqlite3.OperationalError, "SQLITE_BUSY")

    async def use(tx: LedgerTx) -> None:
        nonlocal calls
        calls += 1
        await db.reader().all(KEYS)

    async with opened(tmp_path, clock, wire) as db:
        monkeypatch.setattr(wire.reader, "execute_fetchall", busy)
        with pytest.raises(LedgerUnavailableError, match="SQLITE_BUSY"):
            await in_tx(db, use)
        assert (calls, db.stats().busy_retries, db.stats().failures) == (1, 0, 1)

"""프로세스 역할별 쓰기 가드(storage.md 5.7절).

두 방어를 따로 시험한다. `may_write`는 정직하게 등록된 문장을 거르고, SQLite의 authorizer는 등록
정보가 거짓인 문장까지 거른다.
"""

import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from kiwoom_agent.core.enums import ProcessKind
from kiwoom_agent.core.errors import WriteNotAllowedError
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage import sqlreg
from kiwoom_agent.storage.db import Database, as_ledger_tx
from kiwoom_agent.storage.guard import WRITE_POLICY, LedgerRole, make_authorizer, may_write
from kiwoom_agent.storage.migrate import EXPECTED_TABLES, migrate
from kiwoom_agent.storage.sqlreg import Param, StatementKind, Stmt, register
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

KINDS: tuple[StatementKind, ...] = ("insert", "update", "delete")
ACTIONS = dict(
    zip(KINDS, (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE), strict=True)
)
# 5.7절의 표. 여기 없는 테이블에는 아무것도 쓸 수 없다.
ALLOWED: Mapping[LedgerRole, Mapping[str, set[str]]] = {
    LedgerRole.API: {
        "commands": {"insert"},
        "audit_log": {"insert"},
        "auth_sessions": {"insert", "update"},
        "heartbeats": {"insert", "update"},
    },
    LedgerRole.CLIENT: {"commands": {"insert"}, "audit_log": {"insert"}},
    LedgerRole.READER: {},
}

T0, T1 = "2026-12-23T00:00:00.000000Z", "2026-12-23T01:00:00.000000Z"
SID = "a-session-id-hash-of-22+"

ADD_COMMAND = register(
    "commands.test_guard_add",
    "INSERT INTO commands (type, payload_json, priority, status, source, actor, idempotency_key,"
    " created_at, expires_at) VALUES ('pause', '{}', 5, 'pending', 'cli', 'tester', :key,"
    f" '{T0}', '{T1}')",
)
ADD_AUDIT = register(
    "commands.test_guard_audit",
    "INSERT INTO audit_log (at, actor, source, action, outcome, detail_json)"
    f" VALUES ('{T0}', 'tester', 'cli', 'login', 'ok', '{{}}')",
)
ADD_SESSION = register(
    "commands.test_guard_session",
    "INSERT INTO auth_sessions (sid, username, created_at, expires_at)"
    f" VALUES ('{SID}', 'tester', '{T0}', '{T1}')",
)
REVOKE_SESSION = register(
    "commands.test_guard_revoke",
    f"UPDATE auth_sessions SET revoked_at = '{T1}' WHERE sid = '{SID}'",
)
BEAT = register(
    "ops.test_guard_beat",
    "INSERT INTO heartbeats (component, process, instance_id, status, seq, started_at, wall_at,"
    f" clock_now, clock_kind, detail_json) VALUES ('api', 'api', 'i-1', 'ok', :seq, '{T0}', '{T0}',"
    f" '{T0}', 'system', '{{}}') ON CONFLICT (component) DO UPDATE SET seq = excluded.seq",
)
PUT_KV = register(
    "kv.test_guard_put",
    f"INSERT INTO kv (namespace, key, value_json, updated_at) VALUES ('test', 'key', '1', '{T0}')",
)
TAKE_KV = register("kv.test_guard_take", f"{PUT_KV.sql} RETURNING key")
START_COMMAND = register(
    "commands.test_guard_start", "UPDATE commands SET status = 'running' WHERE id = :id"
)
DROP_COMMAND = register("commands.test_guard_drop", "DELETE FROM commands WHERE id = :id")
COUNTS = register(
    "readmodels.test_guard_counts",
    "SELECT (SELECT count(*) FROM commands WHERE status = 'pending') AS commands,"
    " (SELECT count(*) FROM audit_log) AS audit, (SELECT count(*) FROM kv) AS kv",
    scan_ok=True,
)


def forged(sql: str, *, table: str = "commands") -> Stmt:
    """등록 정보가 거짓인 문장: 무엇을 하든 허용된 표에 넣는 INSERT라고 우긴다."""
    return Stmt(
        name="commands.test_guard_forged",
        sql=sql,
        kind="insert",
        params=frozenset(),
        writes=frozenset({table}),
        upsert=False,
        index=None,
        scan_ok=False,
        owner="commands",
        returning=False,
    )


@asynccontextmanager
async def opened(tmp_path: Path, clock: VirtualClock, role: LedgerRole) -> AsyncIterator[Database]:
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    migrate(settings, wall=clock, ids=SystemIdFactory())
    db = Database(settings, role=role, clock=clock, wall=clock, connect=tracked_connect)
    await db.open()
    try:
        yield db
    finally:
        await db.close()


def running(
    stmt: Stmt, params: Mapping[str, Param] | None = None
) -> Callable[[Tx], Awaitable[int]]:
    async def fn(tx: Tx) -> int:
        return await as_ledger_tx(tx).run(stmt, params)

    return fn


# --------------------------------------------------------------------------- 정책


def test_processes_open_the_ledger_in_their_own_role() -> None:
    roles = [LedgerRole(kind.value) for kind in ProcessKind]
    assert roles == [LedgerRole.TRADER, LedgerRole.API]


@pytest.mark.parametrize("role", [LedgerRole.API, LedgerRole.CLIENT, LedgerRole.READER])
@pytest.mark.parametrize("kind", KINDS)
def test_policy_matrix(role: LedgerRole, kind: StatementKind) -> None:
    allowed = {table for table in EXPECTED_TABLES if kind in ALLOWED[role].get(table, set[str]())}
    assert {
        table for table in EXPECTED_TABLES if may_write(role, _statement(kind, table))
    } == allowed

    authorize = make_authorizer(role)
    if role is LedgerRole.READER:
        assert authorize is None  # 쓰기 연결이 없다
        return
    assert authorize is not None
    verdicts = {
        table: authorize(ACTIONS[kind], table, None, "main", None) for table in EXPECTED_TABLES
    }
    assert {table for table, verdict in verdicts.items() if verdict == sqlite3.SQLITE_OK} == allowed
    assert set(verdicts.values()) <= {sqlite3.SQLITE_OK, sqlite3.SQLITE_DENY}


@pytest.mark.parametrize("kind", KINDS)
def test_trader_is_unrestricted(kind: StatementKind) -> None:
    assert WRITE_POLICY[LedgerRole.TRADER] is None
    assert make_authorizer(LedgerRole.TRADER) is None
    assert all(may_write(LedgerRole.TRADER, _statement(kind, table)) for table in EXPECTED_TABLES)


@pytest.mark.parametrize(
    ("role", "table", "allowed"),
    [
        (LedgerRole.API, "heartbeats", True),
        (LedgerRole.API, "auth_sessions", True),
        (LedgerRole.API, "commands", False),
        (LedgerRole.API, "audit_log", False),
        (LedgerRole.CLIENT, "commands", False),
        (LedgerRole.TRADER, "commands", True),
        (LedgerRole.READER, "heartbeats", False),
    ],
)
def test_upsert_also_needs_the_update_right(role: LedgerRole, table: str, allowed: bool) -> None:
    assert may_write(role, _statement("insert", table, upsert=True)) is allowed


@pytest.mark.parametrize("role", [LedgerRole.API, LedgerRole.CLIENT, LedgerRole.READER])
def test_a_query_is_not_a_permitted_write(role: LedgerRole) -> None:
    assert not may_write(role, COUNTS)


def test_authorizer_allows_reads_and_transactions_only() -> None:
    authorize = make_authorizer(LedgerRole.API)
    assert authorize is not None
    for action in (
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
        sqlite3.SQLITE_TRANSACTION,
        sqlite3.SQLITE_SAVEPOINT,
    ):
        assert authorize(action, "orders", None, "main", None) == sqlite3.SQLITE_OK
    for action in (
        sqlite3.SQLITE_PRAGMA,
        sqlite3.SQLITE_ATTACH,
        sqlite3.SQLITE_DETACH,
        sqlite3.SQLITE_ALTER_TABLE,
        sqlite3.SQLITE_CREATE_TABLE,
        sqlite3.SQLITE_CREATE_TEMP_TABLE,
        sqlite3.SQLITE_CREATE_TRIGGER,
        sqlite3.SQLITE_DROP_INDEX,
        sqlite3.SQLITE_REINDEX,
        sqlite3.SQLITE_ANALYZE,
        9999,  # 앞으로 생길 동작
    ):
        assert authorize(action, "commands", None, "main", None) == sqlite3.SQLITE_DENY


def _statement(kind: StatementKind, table: str, *, upsert: bool = False) -> Stmt:
    return Stmt(
        name=f"any.{table}",
        sql="",
        kind=kind,
        params=frozenset(),
        writes=frozenset({table}),
        upsert=upsert,
        index=None,
        scan_ok=False,
        owner="any",
        returning=False,
    )


# --------------------------------------------------------------------------- 실제 연결


@virtual
async def test_api_role_writes_only_its_own_tables(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(tmp_path, clock, LedgerRole.API) as db:

        async def allowed(tx: Tx) -> list[int]:
            ledger = as_ledger_tx(tx)
            return [
                await ledger.run(ADD_COMMAND, {"key": "key-0001"}),
                await ledger.run(ADD_AUDIT),
                await ledger.run(ADD_SESSION),
                await ledger.run(REVOKE_SESSION),
                await ledger.run(BEAT, {"seq": 1}),
                await ledger.run(BEAT, {"seq": 2}),
            ]

        assert await db.write(allowed) == [1] * 6
        before = await db.reader().one(COUNTS)

        for stmt, params in ((PUT_KV, {}), (START_COMMAND, {"id": 1}), (DROP_COMMAND, {"id": 1})):
            with pytest.raises(WriteNotAllowedError, match=stmt.name) as caught:
                await db.write(running(stmt, params))
            assert caught.value.__cause__ is None  # SQLite에 닿기 전에 막았다
        assert await db.reader().one(COUNTS) == before


@virtual
async def test_every_write_method_asks_the_policy_first(
    tmp_path: Path, clock: VirtualClock
) -> None:
    async with opened(tmp_path, clock, LedgerRole.API) as db:

        async def refused(tx: Tx) -> None:
            ledger = as_ledger_tx(tx)
            for attempt in (
                ledger.run(PUT_KV),
                ledger.insert(PUT_KV),
                ledger.run_many(PUT_KV, [{}]),
                ledger.returning(TAKE_KV),
            ):
                with pytest.raises(WriteNotAllowedError) as caught:
                    await attempt
                assert caught.value.__cause__ is None  # SQLite에 닿기 전에 막았다

        await db.write(refused)


@pytest.mark.parametrize("role", [LedgerRole.API, LedgerRole.CLIENT])
@virtual
async def test_api_connection_denies_other_tables(
    tmp_path: Path, clock: VirtualClock, role: LedgerRole, monkeypatch: pytest.MonkeyPatch
) -> None:
    """1차 방어를 통과한 문장도 SQLite가 막고, 거부된 뒤에도 트랜잭션은 이어진다."""
    monkeypatch.setattr(sqlreg, "_REGISTRY", dict(sqlreg._REGISTRY))
    denied = [
        PUT_KV.sql,
        "INSERT INTO orders (id) VALUES (1)",
        "UPDATE trading_state SET version = 2",
        "UPDATE commands SET status = 'running'",
        "DELETE FROM commands",
        "DELETE FROM events WHERE id = 1",
        "PRAGMA query_only = OFF",
        "PRAGMA foreign_keys = OFF",
        "PRAGMA user_version = 9",
        "CREATE TABLE smuggled (id INTEGER)",
        "CREATE TEMP TABLE smuggled (id INTEGER)",
        "ALTER TABLE commands RENAME TO smuggled",
        "DROP TABLE commands",
        "DROP INDEX ux_commands_idem",
        "ATTACH DATABASE ':memory:' AS smuggled",
    ]
    async with opened(tmp_path, clock, role) as db:

        async def smuggle(tx: Tx) -> int:
            ledger = as_ledger_tx(tx)
            for sql in denied:
                stmt = forged(sql)
                sqlreg._REGISTRY[stmt.name] = stmt
                assert may_write(role, stmt)
                with pytest.raises(WriteNotAllowedError) as caught:
                    await ledger.run(stmt)
                assert isinstance(caught.value.__cause__, sqlite3.DatabaseError)
            return await ledger.run(ADD_COMMAND, {"key": "key-0001"})

        before = await db.reader().one(COUNTS)
        assert before is not None
        assert await db.write(smuggle) == 1
        assert await db.reader().one(COUNTS) == {**before, "commands": 1}


@virtual
async def test_api_cannot_update_or_delete_commands(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(tmp_path, clock, LedgerRole.API) as db:
        await db.write(running(ADD_COMMAND, {"key": "key-0001"}))
        for stmt in (START_COMMAND, DROP_COMMAND):
            with pytest.raises(WriteNotAllowedError, match="commands"):
                await db.write(running(stmt, {"id": 1}))
        counts = await db.reader().one(COUNTS)
        assert counts is not None
        assert counts["commands"] == 1  # 아직 pending이다


@virtual
async def test_client_role_inserts_commands_only(tmp_path: Path, clock: VirtualClock) -> None:
    async with opened(tmp_path, clock, LedgerRole.CLIENT) as db:
        assert await db.write(running(ADD_COMMAND, {"key": "key-0001"})) == 1
        assert await db.write(running(ADD_AUDIT)) == 1
        for stmt, params in ((ADD_SESSION, {}), (BEAT, {"seq": 1}), (START_COMMAND, {"id": 1})):
            with pytest.raises(WriteNotAllowedError, match=stmt.name) as caught:
                await db.write(running(stmt, params))
            assert caught.value.__cause__ is None  # SQLite에 닿기 전에 막았다
        counts = await db.reader().one(COUNTS)
        assert counts is not None
        assert (counts["commands"], counts["audit"]) == (1, 1)

"""명령 큐, 감사 로그, 로그인 세션의 저장소(storage.md 7.3절, 10.3절)."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.commands import RERUN_ON_RESTART_TYPES
from kiwoom_agent.core.enums import AuditOutcome, CommandErrorCode, CommandSource, CommandStatus
from kiwoom_agent.core.errors import ContractError, DuplicateKeyError
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.model import JsonObject
from kiwoom_agent.core.models_ops import (
    AuditEntry,
    AuditFilter,
    AuthSession,
    CommandFilter,
    CommandRecord,
    CommandRecovery,
    NewCommand,
)
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage.db import Database
from kiwoom_agent.storage.guard import LedgerRole
from kiwoom_agent.storage.migrate import migrate
from kiwoom_agent.storage.repos.commands import SqliteAuditRepo, SqliteCommandRepo
from kiwoom_agent.testkit.db import ledger_rows
from kiwoom_agent.testkit.virtual import VIRTUAL_DEFAULT_START, virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

# 명령의 만료와 청구는 벽시계로 따진다. 업무 시계와 날짜부터 달라서 섞이면 드러난다.
WALL = VIRTUAL_DEFAULT_START + timedelta(days=30)
TTL_S = 60
SID = "s" * 22

# --------------------------------------------------------------------------- 도구


class _Wall:
    """시험이 직접 돌리는 벽시계."""

    def __init__(self) -> None:
        self.now = WALL

    def wall_now(self) -> datetime:
        return self.now

    def wall_monotonic(self) -> float:
        return 0.0


@pytest.fixture
def wall() -> _Wall:
    return _Wall()


@pytest.fixture
def settings(tmp_path: Path, wall: _Wall) -> TraderSettings:
    """갓 만든 원장을 가리키는 설정."""
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    migrate(settings, wall=wall, ids=SystemIdFactory())
    return settings


@asynccontextmanager
async def _ledger(
    settings: TraderSettings,
    clock: VirtualClock,
    wall: _Wall,
    role: LedgerRole = LedgerRole.TRADER,
) -> AsyncIterator[Database]:
    """열 때 등록된 문장이 모두 스키마와 맞는지도 검사된다."""
    db = Database(settings, role=role, clock=clock, wall=wall, connect=tracked_connect)
    await db.open()
    try:
        yield db
    finally:
        await db.close()


def _new(
    key: str,
    *,
    type: str = "agent.run",
    priority: int = 5,
    source: CommandSource = CommandSource.DASHBOARD,
    payload: JsonObject | None = None,
    ttl_s: int = TTL_S,
) -> NewCommand:
    return NewCommand(
        type=type,
        payload=payload or {},
        priority=priority,
        source=source,
        actor="dashboard:kim",
        idempotency_key=f"key-{key:0>8}",
        created_at=WALL,
        expires_at=WALL + timedelta(seconds=ttl_s),
    )


async def _insert(db: Database, *commands: NewCommand) -> list[int]:
    repo = SqliteCommandRepo(db)

    async def fn(tx: Tx) -> list[int]:
        return [(await repo.insert(tx, command))[0].id for command in commands]

    return await db.write(fn)


async def _claim(db: Database, allowed: Sequence[str] | None = None) -> CommandRecord | None:
    repo = SqliteCommandRepo(db)
    return await db.write(lambda tx: repo.claim_next(tx, allowed, "trader-1"))


def _entry(action: str, *, actor: str = "dashboard:kim", ok: bool = True) -> AuditEntry:
    return AuditEntry(
        at=WALL,
        actor=actor,
        source=CommandSource.DASHBOARD,
        action=action,
        outcome=AuditOutcome.OK if ok else AuditOutcome.DENIED,
    )


# --------------------------------------------------------------------------- 넣기


@virtual
async def test_insert_idempotent_by_key(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    new = _new("1", type="trading.pause", priority=1, payload={"사유": ["점검", 1, None]})
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        stored, created = await db.write(lambda tx: repo.insert(tx, new))
        assert created is True
        assert stored == CommandRecord(
            id=stored.id, status=CommandStatus.PENDING, **new.model_dump()
        )
        assert await repo.get(stored.id) == stored
        assert await repo.get_by_key(new.source, new.idempotency_key) == stored

        # 같은 키면 내용이 달라도 기존 행을 돌려준다. 내용의 비교는 호출자의 일이다.
        await _claim(db)
        running = await repo.get(stored.id)
        changed = _new("1", type="trading.kill", priority=0)
        assert await db.write(lambda tx: repo.insert(tx, changed)) == (running, False)

        # 키는 출처 안에서만 유일하다.
        telegram = _new("1", source=CommandSource.TELEGRAM)
        other, created = await db.write(lambda tx: repo.insert(tx, telegram))
        assert (created, other.id != stored.id) == (True, True)
        assert await repo.get_by_key(CommandSource.CLI, new.idempotency_key) is None
        assert await repo.get(other.id + 1) is None


@virtual
async def test_insert_in_one_transaction_sees_itself(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)

        async def fn(tx: Tx) -> None:
            stored, _ = await repo.insert(tx, _new("1"))
            assert await repo.insert(tx, _new("1")) == (stored, False)
            assert await repo.get(stored.id, tx) == stored
            assert await repo.get_by_key(stored.source, stored.idempotency_key, tx) == stored
            assert await repo.get(stored.id) is None  # 읽기 연결에는 아직 없다
            raise RuntimeError("되돌린다")

        with pytest.raises(RuntimeError):
            await db.write(fn)
        assert (await repo.page()).items == ()


@virtual
@pytest.mark.parametrize("role", [LedgerRole.API, LedgerRole.CLIENT])
async def test_other_processes_insert_commands_and_audit(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall, role: LedgerRole
) -> None:
    """api와 CLI는 쓰기가 제한된 연결로 명령과 감사 행을 한 트랜잭션에 넣는다."""
    async with _ledger(settings, clock, wall, role) as db:
        commands, audit = SqliteCommandRepo(db), SqliteAuditRepo(db)

        async def fn(tx: Tx) -> int:
            stored, created = await commands.insert(tx, _new("1"))
            repeated, again = await commands.insert(tx, _new("1"))
            assert (created, again, repeated) == (True, False, stored)
            entry = _entry("command:agent.run").model_copy(update={"command_id": stored.id})
            await audit.append(tx, entry)
            return stored.id

        command_id = await db.write(fn)
        assert [row.id for row in (await commands.page()).items] == [command_id]
        assert [row.command_id for row in await audit.after(0)] == [command_id]


# --------------------------------------------------------------------------- 청구


@virtual
async def test_claim_next_priority_order_once(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        low, first, second, urgent = await _insert(
            db,
            _new("1", priority=9),
            _new("2", priority=5),
            _new("3", priority=5),
            _new("4", priority=0, type="trading.kill"),
        )
        wall.now = WALL + timedelta(seconds=10)

        claimed = await _claim(db)
        assert claimed is not None
        assert claimed == await repo.get(urgent)
        assert (claimed.status, claimed.claimed_at, claimed.claimed_by, claimed.finished_at) == (
            CommandStatus.RUNNING,
            wall.now,
            "trader-1",
            None,
        )
        rest = [await _claim(db) for _ in range(4)]
        assert [command and command.id for command in rest] == [first, second, low, None]


@virtual
async def test_claim_next_skips_expired_and_disallowed(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        expiring, run, kill = await _insert(
            db,
            _new("1", priority=0, type="trading.kill", ttl_s=5),
            _new("2", priority=1),
            _new("3", priority=2, type="trading.kill"),
        )
        wall.now = WALL + timedelta(seconds=5)  # 만료 시각과 같으면 만료된 것이다

        assert await _claim(db, ()) is None
        assert await _claim(db, ("trading.pause",)) is None
        claimed = await _claim(db, ("trading.kill", "trading.pause"))
        assert claimed is not None
        assert claimed.id == kill
        statuses = {row.id: row.status for row in (await repo.page()).items}
        assert statuses == {
            expiring: CommandStatus.PENDING,
            run: CommandStatus.PENDING,
            kill: CommandStatus.RUNNING,
        }


@virtual
async def test_expire_due(clock: VirtualClock, settings: TraderSettings, wall: _Wall) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        running, late, on_time, alive = await _insert(
            db,
            _new("1", priority=0, ttl_s=1),
            _new("2", priority=9, ttl_s=5),
            _new("3", priority=1, ttl_s=10),
            _new("4", ttl_s=11),
        )
        await _claim(db)
        due = WALL + timedelta(seconds=10)

        expired = await db.write(lambda tx: repo.expire_due(tx, due))

        assert [command.id for command in expired] == [late, on_time]  # id 오름차순
        assert {(command.status, command.finished_at) for command in expired} == {
            (CommandStatus.EXPIRED, due)
        }
        assert await repo.get(late) == expired[0]
        for command_id, status in (
            (running, CommandStatus.RUNNING),
            (alive, CommandStatus.PENDING),
        ):
            command = await repo.get(command_id)
            assert command is not None
            assert (command.status, command.finished_at) == (status, None)
        assert await db.write(lambda tx: repo.expire_due(tx, due)) == ()


# --------------------------------------------------------------------------- 닫기


@virtual
async def test_finish_only_running_and_final_status(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        (command_id,) = await _insert(db, _new("1"))
        result: JsonObject = {"run_id": "r-1", "수": [1, None]}

        async def finish(id_: int, status: CommandStatus) -> bool:
            return await db.write(lambda tx: repo.finish(tx, id_, status, result=result))

        assert await finish(command_id, CommandStatus.SUCCEEDED) is False  # 아직 pending
        claimed = await _claim(db)
        assert claimed is not None
        for status in (CommandStatus.PENDING, CommandStatus.RUNNING, CommandStatus.EXPIRED):
            with pytest.raises(ContractError):
                await finish(command_id, status)
        assert await repo.get(command_id) == claimed

        wall.now = WALL + timedelta(seconds=3)
        assert await finish(command_id, CommandStatus.SUCCEEDED) is True
        closed = claimed.model_copy(
            update={
                "status": CommandStatus.SUCCEEDED,
                "finished_at": wall.now,
                "result": result,
            }
        )
        assert await repo.get(command_id) == closed

        assert await finish(command_id, CommandStatus.FAILED) is False  # 이미 닫혔다
        assert await finish(command_id + 1, CommandStatus.FAILED) is False
        assert await repo.get(command_id) == closed


@virtual
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (CommandStatus.FAILED, CommandErrorCode.HANDLER_ERROR),
        (CommandStatus.REJECTED, CommandErrorCode.STATE_FORBIDDEN),
    ],
)
async def test_finish_records_the_reason(
    clock: VirtualClock,
    settings: TraderSettings,
    wall: _Wall,
    status: CommandStatus,
    code: CommandErrorCode,
) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        (command_id,) = await _insert(db, _new("1"))
        await _claim(db)
        # 처리기의 예외 문구는 모델의 한도보다 길 수도, 바깥에서 온 깨진 글자를 담을 수도 있다.
        # 그래도 명령은 닫혀야 한다.
        message = "\ud83d" + "가" * 500
        assert await db.write(
            lambda tx: repo.finish(tx, command_id, status, error_code=code, error_message=message)
        )
        command = await repo.get(command_id)
        assert command is not None
        assert (command.status, command.error_code) == (status, code)
        assert command.error_message == "?" + "가" * 199
        assert command.result is None
    # 결과가 없는 것은 JSON null이 아니라 SQL NULL이다.
    assert ledger_rows(settings.ledger_path, "SELECT result_json FROM commands") == [
        {"result_json": None}
    ]


@virtual
async def test_unreadable_result_is_rolled_back(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    """읽을 수 없는 행이 남으면 그 행이 든 목록 전체가 읽히지 않는다."""
    result: Any = {"비율": 0.5}  # 결과는 JSON-plain이라 소수가 없다
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        (command_id,) = await _insert(db, _new("1"))
        claimed = await _claim(db)
        with pytest.raises(ContractError):
            await db.write(
                lambda tx: repo.finish(tx, command_id, CommandStatus.SUCCEEDED, result=result)
            )
        assert (await repo.page()).items == (claimed,)


@virtual
async def test_requeue_or_fail_running(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        ids = await _insert(
            db,
            _new("1", priority=0, type="trading.kill"),
            _new("2", priority=0),
            _new("3", priority=0, type="trading.pause"),
            _new("4", priority=0),
            _new("5", priority=9, type="trading.kill"),
        )
        kill, run, pause, other, waiting = ids
        for _ in range(4):
            await _claim(db)
        untouched = await repo.get(waiting)
        wall.now = WALL + timedelta(seconds=7)

        recovery = await db.write(
            lambda tx: repo.requeue_or_fail_running(tx, RERUN_ON_RESTART_TYPES)
        )

        assert recovery == CommandRecovery(requeued=(kill, pause), failed=(run, other))
        for command_id in (kill, pause):
            command = await repo.get(command_id)
            assert command is not None
            assert (command.status, command.claimed_at, command.claimed_by) == (
                CommandStatus.PENDING,
                None,
                None,
            )
        for command_id in (run, other):
            command = await repo.get(command_id)
            assert command is not None
            assert (command.status, command.error_code, command.finished_at) == (
                CommandStatus.FAILED,
                CommandErrorCode.INTERRUPTED,
                wall.now,
            )
            assert command.error_message
        assert await repo.get(waiting) == untouched

        claimed = await _claim(db)  # 되돌린 명령은 다시 청구된다
        assert claimed is not None
        assert claimed.id == kill
        everything = await db.write(lambda tx: repo.requeue_or_fail_running(tx, ()))
        assert everything == CommandRecovery(requeued=(), failed=(kill,))
        nothing = await db.write(lambda tx: repo.requeue_or_fail_running(tx, ()))
        assert nothing == CommandRecovery()


# --------------------------------------------------------------------------- 목록


@virtual
async def test_command_page_filters(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    pending, running = CommandStatus.PENDING, CommandStatus.RUNNING
    telegram = CommandSource.TELEGRAM
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteCommandRepo(db)
        kill, run, message = await _insert(
            db,
            _new("1", priority=0, type="trading.kill"),
            _new("2"),
            _new("3", source=telegram),
        )
        await _claim(db)
        cases: list[tuple[CommandFilter | None, list[int]]] = [
            (None, [message, run, kill]),
            (CommandFilter(), [message, run, kill]),
            (CommandFilter(statuses=(pending,)), [message, run]),
            (CommandFilter(statuses=(pending, running)), [message, run, kill]),
            (CommandFilter(types=("trading.kill", "trading.pause")), [kill]),
            (CommandFilter(source=telegram), [message]),
            (CommandFilter(statuses=(running,), source=telegram), []),
            (CommandFilter(statuses=()), []),  # 빈 튜플은 "조건 없음"이 아니다
        ]
        for flt, expected in cases:
            assert [row.id for row in (await repo.page(flt)).items] == expected, flt


@virtual
async def test_page_cursor_walk(clock: VirtualClock, settings: TraderSettings, wall: _Wall) -> None:
    async with _ledger(settings, clock, wall) as db:
        commands, audit = SqliteCommandRepo(db), SqliteAuditRepo(db)
        command_ids = await _insert(db, *(_new(str(n)) for n in range(5)))

        async def fn(tx: Tx) -> list[int]:
            return [await audit.append(tx, _entry(f"action-{n}")) for n in range(5)]

        audit_ids = await db.write(fn)
        repos = ((commands, command_ids), (audit, audit_ids))
        for repo, ids in repos:
            for limit, sizes in ((1, [1] * 5), (2, [2, 2, 1]), (5, [5]), (200, [5])):
                pages = [await repo.page(None, None, limit)]
                while pages[-1].next_cursor is not None:
                    pages.append(await repo.page(None, pages[-1].next_cursor, limit))
                assert [len(page.items) for page in pages] == sizes
                assert [row.id for page in pages for row in page.items] == ids[::-1]
            for cursor, limit in ((None, 0), (None, 201), ("쓰레기", 10), ("WyJhIl0", 10)):
                with pytest.raises(ContractError):
                    await repo.page(None, cursor, limit)


# --------------------------------------------------------------------------- 감사 로그


@virtual
async def test_audit_append_after_page(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    full = AuditEntry(
        id=999,  # 원장이 새로 매긴다
        at=WALL,
        actor="dashboard:kim",
        source=CommandSource.DASHBOARD,
        action="login",
        target="kim",
        outcome=AuditOutcome.DENIED,
        ip="127.0.0.1",
        user_agent="Mozilla/5.0",
        command_id=3,
        detail={"남은 횟수": 2},
    )
    entries = [
        full,
        _entry("command:trading.kill"),
        _entry("a_b%c\\d", actor="cli:lee"),
        _entry("a_b%x"),
        _entry("aXbYc", ok=False),
    ]
    async with _ledger(settings, clock, wall) as db:
        repo = SqliteAuditRepo(db)
        assert await repo.max_id() == 0
        assert await repo.after(0) == ()

        async def fn(tx: Tx) -> list[int]:
            return [await repo.append(tx, entry) for entry in entries]

        ids = await db.write(fn)
        stored = tuple(
            entry.model_copy(update={"id": id_}) for entry, id_ in zip(entries, ids, strict=True)
        )
        assert ids == sorted(ids)
        assert await repo.max_id() == ids[-1]
        assert await repo.after(0) == stored
        assert await repo.after(ids[1], 2) == stored[2:4]
        assert await repo.after(ids[1], 1) == stored[2:3]
        assert await repo.after(ids[-1]) == ()
        with pytest.raises(ContractError):
            await repo.after(0, 0)

        cases: list[tuple[AuditFilter, tuple[AuditEntry, ...]]] = [
            (AuditFilter(), stored[::-1]),
            (AuditFilter(actor="cli:lee"), (stored[2],)),
            (AuditFilter(outcome=AuditOutcome.DENIED), (stored[4], stored[0])),
            (AuditFilter(action_prefix="command:"), (stored[1],)),
            (AuditFilter(action_prefix="kill"), ()),  # 앞부분만 본다
            (AuditFilter(action_prefix=""), stored[::-1]),
            # `%`와 `_`와 `\`는 글자 그대로다. 와일드카드라면 aXbYc도 걸린다.
            (AuditFilter(action_prefix="a_b"), (stored[3], stored[2])),
            (AuditFilter(action_prefix="a_b%c\\"), (stored[2],)),
            (AuditFilter(action_prefix="%"), ()),
            (AuditFilter(action_prefix="a_b", actor="cli:lee"), (stored[2],)),
        ]
        for flt, expected in cases:
            assert (await repo.page(flt)).items == expected, flt


# --------------------------------------------------------------------------- 로그인 세션


@virtual
async def test_sessions_create_revoke(
    clock: VirtualClock, settings: TraderSettings, wall: _Wall
) -> None:
    session = AuthSession(
        sid=SID,
        username="kim",
        created_at=WALL,
        expires_at=WALL + timedelta(hours=12),
        ip="127.0.0.1",
    )
    other = session.model_copy(update={"sid": "t" * 22})
    first, later = WALL + timedelta(hours=1), WALL + timedelta(hours=2)
    async with _ledger(settings, clock, wall, LedgerRole.API) as db:
        repo = SqliteAuditRepo(db)
        assert await repo.get_session(SID) is None

        await db.write(lambda tx: repo.create_session(tx, session))
        await db.write(lambda tx: repo.create_session(tx, other))
        assert await repo.get_session(SID) == session
        stolen = session.model_copy(update={"username": "lee"})
        with pytest.raises(DuplicateKeyError) as duplicate:
            await db.write(lambda tx: repo.create_session(tx, stolen))
        assert duplicate.value.constraint == "pk_auth_sessions"
        assert await repo.get_session(SID) == session

        assert await db.write(lambda tx: repo.revoke_session(tx, SID, first)) is True
        assert await db.write(lambda tx: repo.revoke_session(tx, SID, later)) is False
        assert await repo.get_session(SID) == session.model_copy(update={"revoked_at": first})
        assert await repo.get_session(other.sid) == other
        assert await db.write(lambda tx: repo.revoke_session(tx, "u" * 22, first)) is False

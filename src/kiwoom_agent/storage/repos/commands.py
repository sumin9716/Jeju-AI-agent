"""명령 큐(`commands`), 감사 로그(`audit_log`), 로그인 세션(`auth_sessions`)의 저장소.

storage.md 7.3절. 명령은 api·Telegram·CLI가 넣고 trader만 청구하고 닫는다. 같은 멱등 키는 한 번만
들어가고 한 명령은 한 번만 청구된다. 둘 다 원장의 문장 하나로 판정하므로 프로세스가 몇이든 같다.
"""

from collections.abc import Collection
from datetime import datetime
from typing import Final, cast

from kiwoom_agent.core.about import PAGE_LIMIT_DEFAULT
from kiwoom_agent.core.enums import CommandErrorCode, CommandSource, CommandStatus
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.model import JsonObject
from kiwoom_agent.core.models_ops import (
    AuditEntry,
    AuditFilter,
    AuthSession,
    CommandFilter,
    CommandRecord,
    CommandRecovery,
    NewCommand,
    Page,
)
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.timeutil import utc_text
from kiwoom_agent.storage.db import RepoBase, Row
from kiwoom_agent.storage.sqlreg import (
    check_limit,
    decode_cursor,
    decode_row,
    encode_cursor,
    encode_row,
    register,
    to_json,
)

_ERROR_MESSAGE_MAX: Final = 200  # `CommandRecord.error_message`(ShortText)의 한도

_CLOSING: Final = frozenset({CommandStatus.SUCCEEDED, CommandStatus.FAILED, CommandStatus.REJECTED})
_INTERRUPTED_KO: Final = "실행 중에 프로세스가 종료되어 중단되었습니다"
_FIRST_PAGE: Final = 2**63 - 1  # 첫 쪽의 커서. 어떤 id보다도 크다

# --------------------------------------------------------------------------- commands

_INSERT = register(
    "commands.insert",
    """
    INSERT INTO commands
           (type, payload_json, priority, status, source, actor, idempotency_key,
            created_at, expires_at, claimed_at, claimed_by, finished_at,
            result_json, error_code, error_message)
    VALUES (:type, :payload_json, :priority, 'pending', :source, :actor, :idempotency_key,
            :created_at, :expires_at, NULL, NULL, NULL,
            NULL, NULL, NULL)
    ON CONFLICT DO NOTHING
    RETURNING id, type, payload_json, priority, status, source, actor, idempotency_key,
              created_at, expires_at, claimed_at, claimed_by, finished_at,
              result_json, error_code, error_message
    """,
)

_CLAIM_NEXT = register(
    "commands.claim_next",
    """
    UPDATE commands
       SET status = 'running', claimed_at = :wall, claimed_by = :instance_id
     WHERE id = (SELECT id
                   FROM commands INDEXED BY ix_commands_pending
                  WHERE status = 'pending'
                    AND expires_at > :wall
                    AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
                  ORDER BY priority, id
                  LIMIT 1)
       AND status = 'pending'
    RETURNING id, type, payload_json, priority, status, source, actor, idempotency_key,
              created_at, expires_at, claimed_at, claimed_by, finished_at,
              result_json, error_code, error_message
    """,
    index="ix_commands_pending",
)

_FINISH = register(
    "commands.finish",
    """
    UPDATE commands
       SET status = :status, finished_at = :wall, result_json = :result_json,
           error_code = :error_code, error_message = :error_message
     WHERE id = :command_id AND status = 'running'
    RETURNING id, type, payload_json, priority, status, source, actor, idempotency_key,
              created_at, expires_at, claimed_at, claimed_by, finished_at,
              result_json, error_code, error_message
    """,
)

_EXPIRE_DUE = register(
    "commands.expire_due",
    """
    UPDATE commands INDEXED BY ix_commands_pending
       SET status = 'expired', finished_at = :wall_now
     WHERE status = 'pending' AND expires_at <= :wall_now
    RETURNING id, type, payload_json, priority, status, source, actor, idempotency_key,
              created_at, expires_at, claimed_at, claimed_by, finished_at,
              result_json, error_code, error_message
    """,
    index="ix_commands_pending",
)

_REQUEUE_RUNNING = register(
    "commands.requeue_or_fail_running_requeue",
    """
    UPDATE commands INDEXED BY ix_commands_running
       SET status = 'pending', claimed_at = NULL, claimed_by = NULL
     WHERE status = 'running' AND type IN (SELECT value FROM json_each(:types))
    RETURNING id
    """,
    index="ix_commands_running",
)

_FAIL_RUNNING = register(
    "commands.requeue_or_fail_running_fail",
    """
    UPDATE commands INDEXED BY ix_commands_running
       SET status = 'failed', finished_at = :wall,
           error_code = :error_code, error_message = :error_message
     WHERE status = 'running'
    RETURNING id
    """,
    index="ix_commands_running",
)

_GET = register(
    "commands.get",
    """
    SELECT id, type, payload_json, priority, status, source, actor, idempotency_key,
           created_at, expires_at, claimed_at, claimed_by, finished_at,
           result_json, error_code, error_message
      FROM commands
     WHERE id = :command_id
    """,
)

_GET_BY_KEY = register(
    "commands.get_by_key",
    """
    SELECT id, type, payload_json, priority, status, source, actor, idempotency_key,
           created_at, expires_at, claimed_at, claimed_by, finished_at,
           result_json, error_code, error_message
      FROM commands
     WHERE source = :source AND idempotency_key = :idempotency_key
    """,
    index="ux_commands_idem",
)

_PAGE = register(
    "commands.page",
    """
    SELECT id, type, payload_json, priority, status, source, actor, idempotency_key,
           created_at, expires_at, claimed_at, claimed_by, finished_at,
           result_json, error_code, error_message
      FROM commands
     WHERE id < :before
       AND (:statuses IS NULL OR status IN (SELECT value FROM json_each(:statuses)))
       AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
       AND (:source IS NULL OR source = :source)
     ORDER BY id DESC
     LIMIT :limit_plus_one
    """,
)

# --------------------------------------------------------------------------- audit_log

# 두 저장소에 `page`가 있어 이름이 겹치므로 감사 로그의 문장에는 `audit_`를 붙인다.
_AUDIT_APPEND = register(
    "commands.audit_append",
    """
    INSERT INTO audit_log
           (at, actor, source, action, target, outcome, ip, user_agent, command_id, detail_json)
    VALUES (:at, :actor, :source, :action, :target, :outcome, :ip, :user_agent, :command_id,
            :detail_json)
    """,
)

_AUDIT_AFTER = register(
    "commands.audit_after",
    """
    SELECT id, at, actor, source, action, target, outcome, ip, user_agent, command_id, detail_json
      FROM audit_log
     WHERE id > :after_id
     ORDER BY id
     LIMIT :limit
    """,
)

_AUDIT_MAX_ID = register(
    "commands.audit_max_id",
    "SELECT coalesce(max(id), 0) AS max_id FROM audit_log",
)

_AUDIT_PAGE = register(
    "commands.audit_page",
    r"""
    SELECT id, at, actor, source, action, target, outcome, ip, user_agent, command_id, detail_json
      FROM audit_log
     WHERE id < :before
       AND (:actor IS NULL OR actor = :actor)
       AND (:prefix IS NULL OR action LIKE :prefix ESCAPE '\')
       AND (:outcome IS NULL OR outcome = :outcome)
     ORDER BY id DESC
     LIMIT :limit_plus_one
    """,
)

# --------------------------------------------------------------------------- auth_sessions

_CREATE_SESSION = register(
    "commands.create_session",
    """
    INSERT INTO auth_sessions (sid, username, created_at, expires_at, revoked_at, ip, user_agent)
    VALUES (:sid, :username, :created_at, :expires_at, :revoked_at, :ip, :user_agent)
    """,
)

_GET_SESSION = register(
    "commands.get_session",
    """
    SELECT sid, username, created_at, expires_at, revoked_at, ip, user_agent
      FROM auth_sessions
     WHERE sid = :sid
    """,
)

_REVOKE_SESSION = register(
    "commands.revoke_session",
    """
    UPDATE auth_sessions
       SET revoked_at = :at
     WHERE sid = :sid AND revoked_at IS NULL
    """,
)


# --------------------------------------------------------------------------- 저장소


class SqliteCommandRepo(RepoBase):
    """`CommandRepo`의 구현."""

    async def insert(self, tx: Tx, new: NewCommand) -> tuple[CommandRecord, bool]:
        ledger = self._w(tx)
        rows = await ledger.returning(_INSERT, encode_row(new, json_fields=("payload",)))
        if rows:
            return _command(rows[0]), True
        # 유일 제약은 멱등 키 하나뿐이라, 무시됐으면 그 키의 행이 반드시 있다.
        (existing,) = await ledger.all(
            _GET_BY_KEY,
            {"source": new.source.value, "idempotency_key": new.idempotency_key},
        )
        return _command(existing), False

    async def claim_next(
        self, tx: Tx, allowed_types: Collection[str] | None, instance_id: str
    ) -> CommandRecord | None:
        ledger = self._w(tx)
        rows = await ledger.returning(
            _CLAIM_NEXT,
            {
                "types": _json_set(allowed_types),
                "wall": utc_text(ledger.wall),
                "instance_id": instance_id,
            },
        )
        return _command(rows[0]) if rows else None

    async def finish(
        self,
        tx: Tx,
        command_id: int,
        status: CommandStatus,
        *,
        result: JsonObject | None = None,
        error_code: CommandErrorCode | None = None,
        error_message: str | None = None,
    ) -> bool:
        """`running`인 명령을 닫는다. 이미 닫혔으면 False.

        `error_message`는 한도를 넘는 뒤를 자르고, 원장에 담을 수 없는 글자를 `?`로 바꾼다. 설명
        때문에 종료 기록이 실패하면 명령이 `running`에 남고 다음 시작 때 `interrupted`로 잘못
        닫힌다.

        Raises:
            ContractError: `status`가 succeeded·failed·rejected가 아니다.
        """
        if status not in _CLOSING:
            raise ContractError(f"명령을 닫는 상태가 아닙니다: {status}")
        ledger = self._w(tx)
        rows = await ledger.returning(
            _FINISH,
            {
                "command_id": command_id,
                "status": status.value,
                "wall": utc_text(ledger.wall),
                "result_json": None if result is None else to_json(result),
                "error_code": None if error_code is None else error_code.value,
                "error_message": None if error_message is None else _storable(error_message),
            },
        )
        if not rows:
            return False
        _command(rows[0])  # 읽을 수 없는 행을 남기지 않는다. 예외가 전부 되돌린다
        return True

    async def expire_due(self, tx: Tx, wall_now: datetime) -> tuple[CommandRecord, ...]:
        """만료된 대기 명령을 닫고 id 오름차순으로 돌려준다."""
        rows = await self._w(tx).returning(_EXPIRE_DUE, {"wall_now": utc_text(wall_now)})
        return tuple(sorted(map(_command, rows), key=lambda command: command.id))

    async def requeue_or_fail_running(
        self, tx: Tx, rerun_types: Collection[str]
    ) -> CommandRecovery:
        ledger = self._w(tx)
        requeued = await ledger.returning(_REQUEUE_RUNNING, {"types": _json_set(rerun_types)})
        failed = await ledger.returning(
            _FAIL_RUNNING,
            {
                "wall": utc_text(ledger.wall),
                "error_code": CommandErrorCode.INTERRUPTED.value,
                "error_message": _INTERRUPTED_KO,
            },
        )
        return CommandRecovery(requeued=_ids(requeued), failed=_ids(failed))

    async def get(self, command_id: int, tx: Tx | None = None) -> CommandRecord | None:
        row = await self._r(tx).one(_GET, {"command_id": command_id})
        return None if row is None else _command(row)

    async def get_by_key(
        self, source: CommandSource, idempotency_key: str, tx: Tx | None = None
    ) -> CommandRecord | None:
        row = await self._r(tx).one(
            _GET_BY_KEY, {"source": source.value, "idempotency_key": idempotency_key}
        )
        return None if row is None else _command(row)

    async def page(
        self,
        flt: CommandFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[CommandRecord]:
        flt = flt or CommandFilter()
        rows = await self._r(None).all(
            _PAGE,
            {
                "before": _before(cursor),
                "statuses": _json_set(flt.statuses),
                "types": _json_set(flt.types),
                "source": None if flt.source is None else flt.source.value,
                "limit_plus_one": check_limit(limit) + 1,
            },
        )
        return _cut(tuple(map(_command, rows)), limit)


class SqliteAuditRepo(RepoBase):
    """`AuditRepo`의 구현."""

    async def append(self, tx: Tx, entry: AuditEntry) -> int:
        """감사 행을 추가하고 새 id를 돌려준다. `entry.id`는 쓰지 않는다."""
        params = encode_row(entry, json_fields=("detail",))
        del params["id"]
        # ON CONFLICT가 없는 INSERT라 무시되는(None) 경우가 없다.
        return cast(int, await self._w(tx).insert(_AUDIT_APPEND, params))

    async def after(self, after_id: int, limit: int = 200) -> tuple[AuditEntry, ...]:
        if limit < 1:
            raise ContractError(f"읽을 행 수는 1 이상이어야 합니다: {limit}")
        rows = await self._r(None).all(_AUDIT_AFTER, {"after_id": after_id, "limit": limit})
        return tuple(map(_audit, rows))

    async def max_id(self) -> int:
        return int(await self._r(None).scalar(_AUDIT_MAX_ID))

    async def page(
        self,
        flt: AuditFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[AuditEntry]:
        flt = flt or AuditFilter()
        rows = await self._r(None).all(
            _AUDIT_PAGE,
            {
                "before": _before(cursor),
                "actor": flt.actor,
                "prefix": None if flt.action_prefix is None else _like_prefix(flt.action_prefix),
                "outcome": None if flt.outcome is None else flt.outcome.value,
                "limit_plus_one": check_limit(limit) + 1,
            },
        )
        return _cut(tuple(map(_audit, rows)), limit)

    async def create_session(self, tx: Tx, session: AuthSession) -> None:
        """로그인 세션 행을 넣는다.

        Raises:
            DuplicateKeyError: 같은 `sid`가 이미 있다(`constraint="pk_auth_sessions"`).
        """
        await self._w(tx).run(_CREATE_SESSION, encode_row(session), dup=True)

    async def get_session(self, sid: str) -> AuthSession | None:
        row = await self._r(None).one(_GET_SESSION, {"sid": sid})
        return None if row is None else decode_row(AuthSession, row)

    async def revoke_session(self, tx: Tx, sid: str, at: datetime) -> bool:
        return await self._w(tx).run(_REVOKE_SESSION, {"sid": sid, "at": utc_text(at)}) == 1


# --------------------------------------------------------------------------- 도우미


def _command(row: Row) -> CommandRecord:
    return decode_row(CommandRecord, row, json_fields=("payload", "result"))


def _audit(row: Row) -> AuditEntry:
    return decode_row(AuditEntry, row, json_fields=("detail",))


def _ids(rows: Collection[Row]) -> tuple[int, ...]:
    return tuple(sorted(row["id"] for row in rows))


def _json_set(values: Collection[str] | None) -> str | None:
    """집합 필터의 매개변수. `None`은 조건 없음, 빈 집합은 아무것도 맞지 않음이다."""
    return None if values is None else to_json(sorted(values))


def _storable(message: str) -> str:
    """오류 문구를 원장에 담을 수 있는 꼴로. 바깥에서 온 글에는 짝 없는 서로게이트도 있다."""
    return message.encode("utf-8", "replace").decode("utf-8")[:_ERROR_MESSAGE_MAX]


def _like_prefix(prefix: str) -> str:
    """앞부분이 같은 것을 찾는 LIKE 패턴. 와일드카드 글자는 글자 그대로 찾는다."""
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"{escaped}%"


def _before(cursor: str | None) -> int | str:
    return _FIRST_PAGE if cursor is None else decode_cursor(cursor, (int,))[0]


def _cut[M: (CommandRecord, AuditEntry)](rows: tuple[M, ...], limit: int) -> Page[M]:
    """한 행 더 읽은 목록에서 한 쪽을 떼고, 남는 것이 있으면 다음 커서를 붙인다."""
    items = rows[:limit]
    return Page(items=items, next_cursor=encode_cursor([items[-1].id]) if rows[limit:] else None)

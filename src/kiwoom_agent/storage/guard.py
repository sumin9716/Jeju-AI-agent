"""누가 어느 테이블에 쓸 수 있는가(storage.md 5.7절, 아키텍처 9.2절).

막는 곳이 둘이다. `may_write`는 문장을 보내기 전에 등록 정보로 거르고, `make_authorizer`의 콜백은
SQLite가 문장을 준비할 때 다시 거른다. 등록 정보가 틀렸거나 문장이 실행기를 거치지 않아도 api
프로세스가 거래 원장을 고칠 수는 없다.
"""

import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from kiwoom_agent.storage.sqlreg import Stmt

type Authorizer = Callable[[int, str | None, str | None, str | None, str | None], int]


class LedgerRole(StrEnum):
    """원장을 여는 쪽의 역할. `TRADER`와 `API`의 값은 `ProcessKind`와 같다."""

    TRADER = "trader"  # 프로필 락을 쥔 프로세스
    API = "api"
    CLIENT = "client"  # 락 없이 명령만 넣는 CLI
    READER = "reader"


@dataclass(frozen=True, slots=True)
class WritePolicy:
    """문장 종류별로 쓸 수 있는 테이블."""

    insert: frozenset[str]
    update: frozenset[str]
    delete: frozenset[str]


_NONE: Final[frozenset[str]] = frozenset()

# None은 제한이 없다는 뜻이다. 그때는 테이블의 주인(`sqlreg.TABLE_OWNER`)만이 쓰는 쪽을 가른다.
WRITE_POLICY: Final[Mapping[LedgerRole, WritePolicy | None]] = MappingProxyType(
    {
        LedgerRole.TRADER: None,
        LedgerRole.API: WritePolicy(
            insert=frozenset({"commands", "audit_log", "auth_sessions", "heartbeats"}),
            update=frozenset({"auth_sessions", "heartbeats"}),
            delete=_NONE,
        ),
        LedgerRole.CLIENT: WritePolicy(
            insert=frozenset({"commands", "audit_log"}), update=_NONE, delete=_NONE
        ),
        LedgerRole.READER: WritePolicy(insert=_NONE, update=_NONE, delete=_NONE),
    }
)

# 읽기와 트랜잭션 제어. 여기 없는 동작(PRAGMA, DDL, ATTACH …)은 전부 거부한다.
_ALWAYS_ALLOWED: Final[frozenset[int]] = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
        sqlite3.SQLITE_TRANSACTION,
        sqlite3.SQLITE_SAVEPOINT,
    }
)


def may_write(role: LedgerRole, stmt: Stmt) -> bool:
    """이 역할이 이 쓰기 문장을 실행해도 되는가. 1차 방어다.

    행 단위 규칙(`heartbeats`의 자기 행)은 여기서 보지 못한다. 저장소의 문장이 막는다.
    """
    policy = WRITE_POLICY[role]
    if policy is None:
        return True
    allowed = {"insert": policy.insert, "update": policy.update, "delete": policy.delete}
    tables = allowed.get(stmt.kind, _NONE)
    if stmt.upsert:
        tables &= policy.update
    return bool(stmt.writes) and stmt.writes <= tables


def make_authorizer(role: LedgerRole) -> Authorizer | None:
    """쓰기 연결에 걸 SQLite authorizer. 제한이 없거나 쓰기 연결이 없는 역할은 `None`. 2차 방어다.

    콜백은 연결의 작업 스레드에서 불린다. 상태를 갖지 않는다.
    """
    policy = WRITE_POLICY[role]
    if policy is None or role is LedgerRole.READER:
        return None
    tables = {
        sqlite3.SQLITE_INSERT: policy.insert,
        sqlite3.SQLITE_UPDATE: policy.update,
        sqlite3.SQLITE_DELETE: policy.delete,
    }

    def authorize(
        action: int,
        target: str | None,
        _detail: str | None,
        _database: str | None,
        _source: str | None,
    ) -> int:
        allowed = target in tables[action] if action in tables else action in _ALWAYS_ALLOWED
        return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

    return authorize

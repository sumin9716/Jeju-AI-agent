"""작은 상태 값(`kv`), 런타임 설정(`runtime_settings`), 거래 상태(`trading_state`)의 저장소.

storage.md 7.2절. 값이나 전이가 정당한지는 호출자가 먼저 검사한다. 여기서는 버전이 맞을 때만
바꾸고, 원장에 남을 행이 계약과 맞는지만 본다.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pydantic import TypeAdapter, ValidationError

from kiwoom_agent.core.errors import ContractError, StaleStateError
from kiwoom_agent.core.model import JsonPlain
from kiwoom_agent.core.models_ops import RuntimeSettingRow, TradingStateRecord
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.timeutil import utc_text
from kiwoom_agent.storage.db import RepoBase, Row
from kiwoom_agent.storage.sqlreg import decode_row, encode_row, from_json, register, to_json

_JSON_PLAIN: Final[TypeAdapter[JsonPlain]] = TypeAdapter(JsonPlain)

# --------------------------------------------------------------------------- kv

_GET = register(
    "kv.get",
    "SELECT value_json FROM kv WHERE namespace = :namespace AND key = :key",
)

_PUT = register(
    "kv.put",
    """
    INSERT INTO kv (namespace, key, value_json, updated_at)
    VALUES (:namespace, :key, :value_json, :now)
    ON CONFLICT (namespace, key) DO UPDATE
       SET value_json = excluded.value_json, updated_at = excluded.updated_at
    """,
)

_DELETE = register(
    "kv.delete",
    "DELETE FROM kv WHERE namespace = :namespace AND key = :key",
)

_ITEMS = register(
    "kv.items",
    "SELECT key, value_json FROM kv WHERE namespace = :namespace ORDER BY key",
)

# --------------------------------------------------------------------------- runtime_settings

_RUNTIME_SETTINGS = register(
    "kv.runtime_settings",
    """
    SELECT key, value_json, version, updated_at, updated_by, command_id
      FROM runtime_settings
     ORDER BY key
    """,
    scan_ok=True,
)

_RUNTIME_SETTING = register(
    "kv.set_runtime_setting_current",
    """
    SELECT key, value_json, version, updated_at, updated_by, command_id
      FROM runtime_settings
     WHERE key = :key
    """,
)

_SET_RUNTIME_SETTING = register(
    "kv.set_runtime_setting",
    """
    INSERT INTO runtime_settings (key, value_json, version, updated_at, updated_by, command_id)
    VALUES (:key, :value_json, :version, :now, :actor, :command_id)
    ON CONFLICT (key) DO UPDATE
       SET value_json = excluded.value_json, version = excluded.version,
           updated_at = excluded.updated_at, updated_by = excluded.updated_by,
           command_id = excluded.command_id
    RETURNING key, value_json, version, updated_at, updated_by, command_id
    """,
)

# --------------------------------------------------------------------------- trading_state

_LOAD = register(
    "kv.load",
    """
    SELECT state, reasons_json, prev_state, changed_at, changed_by, version
      FROM trading_state
     WHERE id = 1
    """,
)

_INSERT_INITIAL = register(
    "kv.insert_initial",
    """
    INSERT INTO trading_state (id, state, reasons_json, prev_state, changed_at, changed_by, version)
    VALUES (1, :state, :reasons_json, :prev_state, :changed_at, :changed_by, :version)
    ON CONFLICT DO NOTHING
    """,
)

_CAS_UPDATE = register(
    "kv.cas_update",
    """
    UPDATE trading_state
       SET state = :state, reasons_json = :reasons_json, prev_state = :prev_state,
           changed_at = :changed_at, changed_by = :changed_by, version = :version
     WHERE id = 1 AND version = :expected_version
    RETURNING state, reasons_json, prev_state, changed_at, changed_by, version
    """,
)


# --------------------------------------------------------------------------- 저장소


class SqliteKvRepo(RepoBase):
    """`KvRepo`의 구현."""

    async def get(self, namespace: str, key: str, tx: Tx | None = None) -> JsonPlain:
        row = await self._r(tx).one(_GET, {"namespace": namespace, "key": key})
        return None if row is None else _value(row)

    async def put(self, tx: Tx, namespace: str, key: str, value: JsonPlain) -> None:
        """값을 넣거나 바꾼다.

        Raises:
            ContractError: 값이 None이다(읽을 때 "없음"과 구별되지 않는다. 지우려면 `delete`).
                JSON-plain이 아니다.
        """
        if value is None:
            raise ContractError(f"kv에 null을 저장할 수 없습니다: {namespace}/{key}")
        ledger = self._w(tx)
        await ledger.run(
            _PUT,
            {
                "namespace": namespace,
                "key": key,
                "value_json": _plain_json(value, f"{namespace}/{key}"),
                "now": utc_text(ledger.now),
            },
        )

    async def delete(self, tx: Tx, namespace: str, key: str) -> bool:
        return await self._w(tx).run(_DELETE, {"namespace": namespace, "key": key}) == 1

    async def items(self, namespace: str) -> Mapping[str, JsonPlain]:
        rows = await self._r(None).all(_ITEMS, {"namespace": namespace})
        return MappingProxyType({row["key"]: _value(row) for row in rows})

    async def runtime_settings(self, tx: Tx | None = None) -> tuple[RuntimeSettingRow, ...]:
        return tuple(_setting(row) for row in await self._r(tx).all(_RUNTIME_SETTINGS))

    async def set_runtime_setting(
        self,
        tx: Tx,
        key: str,
        value: JsonPlain,
        actor: str,
        *,
        expected_version: int | None = None,
        command_id: int | None = None,
    ) -> RuntimeSettingRow:
        # 쓰기 락 아래라 읽고 쓰는 사이에 끼어들 작성자가 없다.
        ledger = self._w(tx)
        found = await ledger.one(_RUNTIME_SETTING, {"key": key})
        current = None if found is None else _setting(found)
        version = 0 if current is None else current.version
        if expected_version is not None and expected_version != version:
            raise StaleStateError(
                f"런타임 설정이 이미 바뀌었습니다: {key}"
                f"(기대한 버전 {expected_version}, 현재 {version})",
                current=current,
            )
        (row,) = await ledger.returning(
            _SET_RUNTIME_SETTING,
            {
                "key": key,
                "value_json": _plain_json(value, key),
                "version": version + 1,
                "now": utc_text(ledger.now),
                "actor": actor,
                "command_id": command_id,
            },
        )
        return _setting(row)


class SqliteTradingStateRepo(RepoBase):
    """`TradingStateRepo`의 구현. 표에는 언제나 한 행(`id = 1`)만 있다."""

    async def load(self, tx: Tx | None = None) -> TradingStateRecord | None:
        row = await self._r(tx).one(_LOAD)
        return None if row is None else _state(row)

    async def insert_initial(self, tx: Tx, record: TradingStateRecord) -> bool:
        """첫 상태를 넣는다. 이미 행이 있으면 그대로 두고 False.

        Raises:
            ContractError: `record.version`이 1이 아니다.
        """
        if record.version != 1:
            raise ContractError(f"첫 거래 상태의 버전은 1이어야 합니다: {record.version}")
        params = encode_row(record, json_fields=("reasons",))
        return await self._w(tx).run(_INSERT_INITIAL, params) == 1

    async def cas_update(self, tx: Tx, expected_version: int, record: TradingStateRecord) -> bool:
        if record.version != expected_version + 1:
            raise ContractError(
                f"거래 상태의 버전은 1씩 올라야 합니다: {expected_version} → {record.version}"
            )
        params = encode_row(
            record, json_fields=("reasons",), extra={"expected_version": expected_version}
        )
        rows = await self._w(tx).returning(_CAS_UPDATE, params)
        if not rows:
            return False
        _state(rows[0])  # 읽을 수 없는 상태를 남기면 다음 시작이 막힌다. 예외가 전부 되돌린다
        return True


def _plain_json(value: JsonPlain, name: str) -> str:
    """값을 JSON으로. 계약(`JsonPlain`)이 거부하는 값은 여기서도 거부한다.

    json은 소수를 받아 주고 정수 키를 문자열로 바꾼다. 둘 다 말없이 해서, 읽을 때에야 드러난다.
    """
    try:
        _JSON_PLAIN.validate_python(value)
    except ValidationError:
        # 검증 오류의 문구에는 값이 들어 있다. 로그까지 따라가지 않게 잇지 않는다.
        raise ContractError(f"JSON-plain이 아닌 값은 저장할 수 없습니다: {name}") from None
    return to_json(value)


def _value(row: Row) -> JsonPlain:
    value: JsonPlain = from_json(row["value_json"])
    return value


def _setting(row: Row) -> RuntimeSettingRow:
    return decode_row(RuntimeSettingRow, row, json_fields=("value",))


def _state(row: Row) -> TradingStateRecord:
    return decode_row(TradingStateRecord, row, json_fields=("reasons",))

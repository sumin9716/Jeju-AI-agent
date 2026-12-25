"""SQL 등록 규칙, 실행 계획 검사, 행 ↔ 모델 변환, 페이지 커서(storage.md 2장, 5.6절)."""

import runpy
import sqlite3
from contextlib import closing, suppress
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.about import PAGE_LIMIT_MAX
from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.model import Value
from kiwoom_agent.core.money import Ratio
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.core.timeutil import UtcDateTime
from kiwoom_agent.storage import migrate as migrate_module
from kiwoom_agent.storage import sqlreg
from kiwoom_agent.storage.migrate import EXPECTED_TABLES, migrate
from kiwoom_agent.storage.sqlreg import (
    CURSOR_MAX_CHARS,
    RETENTION_TABLES,
    TABLE_OWNER,
    Stmt,
    all_statements,
    check_limit,
    check_plan,
    decode_cursor,
    decode_row,
    encode_cursor,
    encode_row,
    explain_all,
    from_json,
    is_registered,
    register,
    to_json,
)

GET = "SELECT value_json FROM kv WHERE namespace = :namespace AND key = :key"
PUT = (
    "INSERT INTO kv (namespace, key, value_json, updated_at)"
    " VALUES (:namespace, :key, :value_json, :updated_at)"
)


class FixedWall:
    def wall_now(self) -> datetime:
        return datetime(2026, 12, 22, 23, 0, tzinfo=UTC)

    def wall_monotonic(self) -> float:
        return 0.0


@pytest.fixture(autouse=True)
def _own_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """빈 등록부로 시작한다. 등록부는 프로세스 전체의 것이라, 여기서 일부러 등록한 나쁜 문장이
    다른 테스트의 `Database.open` 자가 검사에 걸리면 안 된다."""
    monkeypatch.setattr(sqlreg, "_REGISTRY", {})


# --------------------------------------------------------------------------- 등록 규칙


@pytest.mark.parametrize(
    ("name", "sql", "reason"),
    [
        # 1. 이름
        ("get", GET, "이름은"),
        ("nowhere.get", GET, "이름은"),
        ("kv.Get", GET, "이름은"),
        ("kv.get-one", GET, "이름은"),
        ("kv.get.one", GET, "이름은"),
        ("kv.", GET, "이름은"),
        # 2. 문장 하나, 정해진 첫 낱말
        ("kv.t", "", "시작해야"),
        ("kv.t", "EXPLAIN SELECT key FROM kv", "시작해야"),
        ("kv.t", "BEGIN", "시작해야"),
        ("kv.t", "INSERT kv (key) VALUES (:key)", "시작해야"),
        ("kv.t", f"{GET}; {GET}", "하나만"),
        ("kv.t", f"{GET};;", "하나만"),
        ("kv.t", "WITH x AS (SELECT 1 AS n) DELETE FROM kv", "WITH는 읽기에만"),
        # 3. 금지 표현
        ("kv.t", "SELECT key FROM kv WHERE key = ?", "자리표시자"),
        ("kv.t", "SELECT key FROM kv WHERE key = @key", "자리표시자"),
        ("kv.t", "SELECT key FROM kv WHERE key = $key", "자리표시자"),
        ("kv.t", "SELECT key FROM kv WHERE key = :1", "자리표시자"),
        ("kv.t", "SELECT * FROM kv", "* 컬럼"),
        ("kv.t", "select distinct * from kv", "* 컬럼"),
        ("kv.t", "SELECT kv.* FROM kv", "* 컬럼"),
        ("kv.t", "SELECT key, * FROM kv", "* 컬럼"),
        ("kv.t", f"{PUT} RETURNING *", "* 컬럼"),
        ("kv.t", "SELECT 'now' AS t", "'now'"),
        ("kv.t", "SELECT 'NOW' AS t", "'now'"),
        ("kv.t", "SELECT CURRENT_TIMESTAMP", "시간·난수"),
        ("kv.t", "SELECT key FROM kv WHERE updated_at > current_date", "시간·난수"),
        ("kv.t", "SELECT CURRENT_TIME", "시간·난수"),
        ("kv.t", "SELECT datetime(:t)", "시간·난수"),
        ("kv.t", "SELECT date(:t)", "시간·난수"),
        ("kv.t", "SELECT time(:t)", "시간·난수"),
        ("kv.t", "SELECT timediff(:t, :u)", "시간·난수"),
        ("kv.t", "SELECT strftime('%Y', :t)", "시간·난수"),
        ("kv.t", "SELECT julianday (:t)", "시간·난수"),
        ("kv.t", "SELECT unixepoch(:t)", "시간·난수"),
        ("kv.t", "SELECT key FROM kv ORDER BY random()", "시간·난수"),
        ("kv.t", "SELECT randomblob(8)", "시간·난수"),
        ("kv.t", PUT.replace("INSERT INTO", "REPLACE INTO"), "OR 충돌 절"),
        ("kv.t", PUT.replace("INSERT", "INSERT OR REPLACE"), "OR 충돌 절"),
        ("kv.t", PUT.replace("INSERT", "INSERT OR IGNORE"), "OR 충돌 절"),
        ("kv.t", "UPDATE OR IGNORE kv SET key = :key", "OR 충돌 절"),
        ("kv.t", "PRAGMA user_version", "DDL과 PRAGMA"),
        ("kv.t", "SELECT name FROM pragma_table_info('kv')", "DDL과 PRAGMA"),
        ("kv.t", "ATTACH DATABASE :path AS other", "DDL과 PRAGMA"),
        ("kv.t", "DETACH other", "DDL과 PRAGMA"),
        ("kv.t", "VACUUM", "DDL과 PRAGMA"),
        ("kv.t", "CREATE TABLE kv2 (key TEXT)", "DDL과 PRAGMA"),
        ("kv.t", "DROP TABLE kv", "DDL과 PRAGMA"),
        ("kv.t", "ALTER TABLE kv ADD COLUMN x TEXT", "DDL과 PRAGMA"),
        ("kv.t", 'SELECT "key" FROM kv', "따옴표로 싼"),
        ("kv.t", "SELECT `key` FROM kv", "따옴표로 싼"),
        ("kv.t", "SELECT [key] FROM kv", "따옴표로 싼"),
        ("kv.t", "SELECT key FROM kv WHERE key = 'a", "닫히지 않은"),
        ("kv.t", "SELECT key FROM kv /* 설명", "닫히지 않은"),
        # 5. 테이블의 주인
        ("kv.t", "INSERT INTO events (type) VALUES (:type)", "kv 모듈은 events에 insert"),
        ("kv.t", "UPDATE orders SET qty = :qty", "kv 모듈은 orders에 update"),
        ("kv.t", "DELETE FROM commands WHERE id = :id", "kv 모듈은 commands에 delete"),
        ("kv.t", "DELETE FROM schema_migrations", "schema_migrations"),
        ("kv.t", "DELETE FROM no_such_table", "no_such_table"),
        ("readmodels.t", "DELETE FROM kv WHERE key = :key", "readmodels 모듈은 kv에 delete"),
        ("backup.t", "DELETE FROM orders WHERE id = :id", "backup 모듈은 orders에 delete"),
        ("backup.t", "UPDATE events SET topic = :topic", "backup 모듈은 events에 update"),
        ("backup.t", "INSERT INTO events (type) VALUES (:type)", "backup 모듈은 events에 insert"),
    ],
)
def test_register_rules(name: str, sql: str, reason: str) -> None:
    with pytest.raises(ContractError) as caught:
        register(name, sql)
    assert name in caught.value.safe_message_ko
    assert reason in caught.value.safe_message_ko
    assert all_statements() == ()


def test_register_refuses_a_name_already_taken() -> None:
    first = register("kv.t", GET)
    with pytest.raises(ContractError, match="이미 등록돼"):
        register("kv.t", PUT)
    assert all_statements() == (first,)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT key FROM kv WHERE key = 'what? CURRENT_DATE; DROP TABLE kv'",
        "SELECT key FROM kv WHERE key = 'it''s :not_a_param'",
        "SELECT key FROM kv -- datetime('now')는 쓰지 않는다\n WHERE key = 'a'",
        "SELECT key /* SELECT * FROM kv? */ FROM kv",
        "SELECT json_extract(value_json, '$.a[0]') AS a FROM kv",
        "SELECT count(*) AS n FROM kv",
        "SELECT length(key) * 2 AS n, replace(key, 'a', 'b') AS k FROM kv;",
    ],
)
def test_rules_look_only_at_code(sql: str) -> None:
    """금지어가 문자열·주석 안에 있거나 뜻이 다르면 막지 않는다."""
    stmt = register("kv.t", sql)
    assert (stmt.kind, stmt.params) == ("select", frozenset())


@pytest.mark.parametrize(
    ("name", "sql", "kind", "params", "writes", "upsert", "returning"),
    [
        ("kv.get", GET, "select", {"namespace", "key"}, set(), False, False),
        (
            "readmodels.latest",
            "WITH x AS (SELECT id FROM orders WHERE symbol = :symbol) SELECT id FROM x",
            "select",
            {"symbol"},
            set(),
            False,
            False,
        ),
        (
            "kv.add",
            f"{PUT} ON CONFLICT DO NOTHING",
            "insert",
            {"namespace", "key", "value_json", "updated_at"},
            {"kv"},
            False,
            False,
        ),
        (
            "kv.put",
            f"{PUT} ON CONFLICT (namespace, key)\n do  update SET key = :key returning key",
            "insert",
            {"namespace", "key", "value_json", "updated_at"},
            {"kv"},
            True,
            True,
        ),
        (
            "orders.close",
            "UPDATE orders INDEXED BY ix_orders_open SET state = :state WHERE id = :id",
            "update",
            {"state", "id"},
            {"orders"},
            False,
            False,
        ),
        (
            "backup.prune",
            "delete from events where ts < :cutoff",
            "delete",
            {"cutoff"},
            {"events"},
            False,
            False,
        ),
    ],
)
def test_stmt_metadata(
    name: str,
    sql: str,
    kind: str,
    params: set[str],
    writes: set[str],
    upsert: bool,
    returning: bool,
) -> None:
    stmt = register(name, sql, index="ix_any", scan_ok=True)
    assert stmt == Stmt(
        name=name,
        sql=sql,
        kind=kind,  # type: ignore[arg-type]  # 매개변수 표에서는 그냥 str이다
        params=frozenset(params),
        writes=frozenset(writes),
        upsert=upsert,
        index="ix_any",
        scan_ok=True,
        owner=name.partition(".")[0],
        returning=returning,
    )


def test_backup_deletes_from_retention_tables_only() -> None:
    deletable: set[str] = set()
    for table in TABLE_OWNER:
        with suppress(ContractError):
            deletable |= register(f"backup.{table}", f"DELETE FROM {table} WHERE id = :id").writes
    assert deletable == {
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


def test_only_the_registered_object_counts_as_registered() -> None:
    late = register("kv.z", GET)
    early = register("kv.a", GET)
    assert all_statements() == (early, late)
    assert is_registered(late)
    assert not is_registered(replace(late))  # 내용이 같아도 `register`를 거치지 않았다
    assert not is_registered(GET)


def test_table_owner_covers_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    assert {*TABLE_OWNER, "schema_migrations"} == set(EXPECTED_TABLES)
    assert TABLE_OWNER.keys() >= RETENTION_TABLES

    # 스키마에 표를 더하고 주인을 정하지 않으면 이 모듈은 import되지 않는다.
    monkeypatch.setattr(migrate_module, "EXPECTED_TABLES", (*EXPECTED_TABLES, "newcomers"))
    with pytest.raises(ContractError, match="newcomers"):
        runpy.run_path(sqlreg.__file__)


# --------------------------------------------------------------------------- 실행 계획


@pytest.mark.parametrize(
    ("index", "scan_ok", "plan", "problem"),
    [
        ("ix_a", False, ["SEARCH kv USING INDEX ix_a (key=?)"], None),
        ("ix_a", False, ["SEARCH kv USING INDEX ix_a_b (key=?)"], "계획에 ix_a가 없다"),
        ("ix_a", True, ["SCAN kv"], "계획에 ix_a가 없다"),
        ("ix_a", False, [], "계획에 ix_a가 없다"),
        (None, False, ["SCAN kv"], "표 전체를 훑는다(SCAN kv)"),
        (None, False, ["SEARCH o USING INDEX ix_a (id=?)", "SCAN i"], "표 전체를 훑는다(SCAN i)"),
        (None, True, ["SCAN kv"], None),
        (None, False, ["SCAN kv USING COVERING INDEX ix_a"], None),
        (None, False, ["SCAN json_each VIRTUAL TABLE INDEX 1:"], None),
        (None, False, ["SCAN CONSTANT ROW"], None),
        (None, False, ["CO-ROUTINE q", "SEARCH kv USING INDEX ix_a (key=?)", "SCAN q"], None),
        (None, False, ["MATERIALIZE q", "SEARCH kv USING INDEX ix_a (key=?)", "SCAN q"], None),
        (None, False, ["CO-ROUTINE q", "SCAN kv", "SCAN q"], "표 전체를 훑는다(SCAN kv)"),
        # 하위 질의에 실제 표의 이름을 붙이면 구별할 수 없으므로 훑기로 본다.
        (None, False, ["CO-ROUTINE kv", "SCAN kv"], "표 전체를 훑는다(SCAN kv)"),
        (None, False, [], None),
    ],
)
def test_check_plan(index: str | None, scan_ok: bool, plan: list[str], problem: str | None) -> None:
    stmt = register("kv.t", GET, index=index, scan_ok=scan_ok)
    expected = None if problem is None else f"kv.t: {problem}"
    assert check_plan(stmt, plan) == expected


def test_explain_all_reports_each_statement_that_breaks_its_promise(tmp_path: Path) -> None:
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    ledger = migrate(settings, wall=FixedWall(), ids=SystemIdFactory()).ledger_path
    register("kv.fine", GET)
    register("kv.fine_scan", "SELECT value_json FROM kv", scan_ok=True)
    register(
        "commands.fine_index",
        "SELECT id FROM commands WHERE status = 'pending' ORDER BY priority, id LIMIT 1",
        index="ix_commands_pending",
    )
    register("kv.fine_write", f"{PUT} ON CONFLICT DO NOTHING")
    register("kv.fine_delete", "DELETE FROM kv WHERE namespace = :namespace AND key = :key")
    register("kv.fine_delete_all", "DELETE FROM kv", scan_ok=True)

    with closing(sqlite3.connect(f"{ledger.as_uri()}?mode=ro", uri=True)) as conn:
        assert explain_all(conn) == ()

        register("kv.bad_scan", "SELECT value_json FROM kv")
        register("kv.bad_column", "SELECT missing FROM kv")
        register("kv.bad_delete", "DELETE FROM kv")  # 계획이 비어 있다
        register("kv.bad_index", GET, index="ix_commands_pending")
        problems = explain_all(conn)
    assert problems == (
        "kv.bad_column: no such column: missing",
        "kv.bad_delete: 표 전체를 지운다",
        "kv.bad_index: 계획에 ix_commands_pending가 없다",
        "kv.bad_scan: 표 전체를 훑는다(SCAN kv)",
    )


# --------------------------------------------------------------------------- JSON과 행


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ({"b": 1, "a": {"d": None, "c": True}}, '{"a":{"c":true,"d":null},"b":1}'),
        ({"이름": "가나"}, '{"이름":"가나"}'),
        ([1, "2"], '[1,"2"]'),
        ("글", '"글"'),
    ],
)
def test_to_json_is_canonical(value: object, text: str) -> None:
    assert to_json(value) == text
    assert from_json(text) == value


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {1, 2}, Decimal(1), object()])
def test_to_json_refuses_what_json_cannot_hold(value: object) -> None:
    with pytest.raises(ContractError):
        to_json({"value": value})


def test_from_json_error_hides_the_text() -> None:
    with pytest.raises(ContractError) as caught:
        from_json('{"account": "8000-1234')
    assert "8000" not in caught.value.safe_message_ko


class Color(StrEnum):
    RED = "red"


class Part(Value):
    at: UtcDateTime
    ratio: Ratio


class Sample(Value):
    sample_id: int
    at: UtcDateTime
    at_fraction: UtcDateTime
    done_at: UtcDateTime | None
    day: date
    ratio: Ratio
    active: bool
    color: Color
    part: Part | None
    parts: tuple[Part, ...]
    raw_json: dict[str, int]
    text: str


PART = Part(at=datetime(2026, 12, 23, 0, 10, tzinfo=UTC), ratio=Decimal("0.0000001"))
SAMPLE = Sample(
    sample_id=7,
    at=datetime(2026, 12, 23, 0, 10, tzinfo=UTC),
    at_fraction=datetime(2026, 12, 23, 0, 10, 1, 250000, tzinfo=UTC),
    done_at=None,
    day=date(2026, 12, 23),
    ratio=Decimal("0.00015"),
    active=True,
    color=Color.RED,
    part=PART,
    parts=(PART, PART),
    raw_json={"b": 2, "a": 1},
    text="근거",
)
CODEC: dict[str, Any] = {
    "json_fields": {"part", "parts", "raw_json"},
    "rename": {"text": "body_ko", "sample_id": "id"},
}
PART_JSON = '{"at":"2026-12-23T00:10:00Z","ratio":"0.0000001"}'


def test_encode_row_makes_ledger_columns() -> None:
    assert encode_row(SAMPLE, **CODEC, extra={"attempt": 3, "note": None}) == {
        "id": 7,
        "at": "2026-12-23T00:10:00.000000Z",  # 마이크로초가 0이어도 27자
        "at_fraction": "2026-12-23T00:10:01.250000Z",
        "done_at": None,
        "day": "2026-12-23",
        "ratio": "0.00015",
        "active": True,
        "color": "red",
        "part_json": PART_JSON,
        "parts_json": f"[{PART_JSON},{PART_JSON}]",
        "raw_json": '{"a":1,"b":2}',
        "body_ko": "근거",
        "attempt": 3,
        "note": None,
    }


@pytest.mark.parametrize("sample", [SAMPLE, SAMPLE.model_copy(update={"part": None, "parts": ()})])
def test_codec_roundtrip(sample: Sample) -> None:
    """STRICT 표에 넣었다가 꺼내도 같은 모델이다. bool은 0/1로 돌아온다."""
    encoded = encode_row(sample, **CODEC, extra={"attempt": 3})
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        types = ["INTEGER" if isinstance(value, int) else "TEXT" for value in encoded.values()]
        columns = ", ".join(f"{name} {kind}" for name, kind in zip(encoded, types, strict=True))
        conn.execute(f"CREATE TABLE samples ({columns}) STRICT")
        names = ", ".join(f":{name}" for name in encoded)
        conn.execute(f"INSERT INTO samples VALUES ({names})", encoded)
        row = dict(conn.execute("SELECT * FROM samples").fetchone())
    assert row["active"] == 1
    assert decode_row(Sample, row, **CODEC, drop={"attempt"}) == sample


def test_decode_row_takes_fields_the_row_lacks_from_extra() -> None:
    row = encode_row(SAMPLE, **CODEC)
    del row["day"]
    assert decode_row(Sample, row, **CODEC, extra={"day": date(2026, 12, 23)}) == SAMPLE


@pytest.mark.parametrize(
    ("change", "wrong"),
    [
        ({"color": "비밀값"}, "color"),
        ({"ratio": "비밀값"}, "ratio"),
        ({"parts_json": '[{"at":"비밀값","ratio":"1"}]'}, "parts.0.at"),
        ({"unknown_column": "비밀값"}, "unknown_column"),
        ({"part_json": '{"비밀값'}, "JSON"),
    ],
)
def test_broken_row_is_contract_error_naming_only_key_and_field(
    change: dict[str, str], wrong: str
) -> None:
    row = encode_row(SAMPLE, **CODEC) | change
    with pytest.raises(ContractError) as caught:
        decode_row(Sample, row, **CODEC)
    message = caught.value.safe_message_ko
    assert wrong in message
    assert "비밀값" not in message
    # 검증 오류에는 행의 값이 들어 있다. 트레이스백으로도 이어지면 안 된다.
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_missing_column_is_contract_error() -> None:
    row = encode_row(SAMPLE, **CODEC)
    del row["color"]
    with pytest.raises(ContractError, match=r"Sample과 다릅니다\(id=7\): color"):
        decode_row(Sample, row, **CODEC)


@pytest.mark.parametrize(
    ("codec", "problem"),
    [
        ({"json_fields": {"part"}}, "parts는 한 컬럼에"),
        ({"json_fields": {"part", "parts", "raw_json", "nope"}}, "없는 필드입니다: nope"),
        (CODEC | {"rename": {"nope": "x"}}, "없는 필드입니다: nope"),
        (CODEC | {"rename": {"text": "color"}}, "한 컬럼에 놓입니다: color"),
        (CODEC | {"extra": {"day": "2026-01-01"}}, "이미 있는 컬럼입니다: day"),
    ],
)
def test_encode_row_refuses_a_wrong_description(codec: dict[str, Any], problem: str) -> None:
    with pytest.raises(ContractError, match=problem):
        encode_row(SAMPLE, **codec)


# --------------------------------------------------------------------------- 페이지


@pytest.mark.parametrize(
    ("keys", "kinds", "cursor"),
    [
        ([1234], [int], "WzEyMzRd"),
        ([12], [int], "WzEyXQ"),  # 채움 문자를 뺀다
        (["2026-12-23", 7], [str, int], "WyIyMDI2LTEyLTIzIiw3XQ"),
        (["가?>"], [str], None),
        ([], [], "W10"),
    ],
)
def test_cursor_roundtrip(
    keys: list[int | str], kinds: list[type[int] | type[str]], cursor: str | None
) -> None:
    encoded = encode_cursor(keys)
    assert cursor in (None, encoded)
    assert decode_cursor(encoded, kinds) == tuple(keys)


@pytest.mark.parametrize(
    ("cursor", "kinds"),
    [
        pytest.param(encode_cursor(["1234"]), [int], id="wrong-type"),
        pytest.param(encode_cursor([True]), [int], id="bool-is-not-int"),
        pytest.param(encode_cursor([1234]), [int, int], id="too-few"),
        pytest.param(encode_cursor([1234, 5]), [int], id="too-many"),
        pytest.param("WzEyXQ==", [int], id="padded"),
        pytest.param("WzEyMzRd\n", [int], id="newline"),
        pytest.param("WyAxMjM0XQ", [int], id="not-canonical-json"),  # "[ 1234]"
        pytest.param("MTIzNA", [int], id="not-a-list"),
        pytest.param("e30", [], id="object"),
        pytest.param("!!!!", [int], id="not-base64"),
        pytest.param("W", [int], id="impossible-length"),
        pytest.param("커서", [int], id="not-ascii"),
        pytest.param("", [int], id="empty"),
    ],
)
def test_cursor_rejects(cursor: str, kinds: list[type[int] | type[str]]) -> None:
    with pytest.raises(ContractError):
        decode_cursor(cursor, kinds)


def test_cursor_length_is_bounded() -> None:
    longest = encode_cursor(["a" * 188])
    assert len(longest) == CURSOR_MAX_CHARS
    assert decode_cursor(longest, [str]) == ("a" * 188,)
    with pytest.raises(ContractError):
        decode_cursor(encode_cursor(["a" * 189]), [str])


def test_check_limit() -> None:
    assert [check_limit(1), check_limit(PAGE_LIMIT_MAX)] == [1, PAGE_LIMIT_MAX]
    for limit in (-1, 0, PAGE_LIMIT_MAX + 1):
        with pytest.raises(ContractError):
            check_limit(limit)

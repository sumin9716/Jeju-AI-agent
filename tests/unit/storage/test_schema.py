"""스키마와 core 계약의 일치(storage.md 3장).

core의 모델·열거형·전이표가 바뀌었는데 DDL이 그대로면 저장소는 실행 중에야 실패한다. 여기서 먼저
깨지게 한다.
"""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from itertools import product
from pathlib import Path
from typing import Annotated, Any, TypeAliasType, get_args, get_origin

import pytest
from pydantic import AwareDatetime, BaseModel, ValidationError

from kiwoom_agent.core import enums, errors
from kiwoom_agent.core.enums import OrderState, PlanState, RunStatus
from kiwoom_agent.core.events import EventRecord
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.models_account import (
    AccountSnapshot,
    DailySummary,
    EquityPoint,
    ForeignOrder,
    LedgerAdjustment,
    Position,
    PositionPlan,
    PositionPlanEvent,
    ReconcileDiff,
    ReconcileRun,
    SymbolBlock,
)
from kiwoom_agent.core.models_agent import (
    AgentRun,
    ApprovalRequest,
    ContextSnapshot,
    DecisionItem,
    DecisionRecord,
    ModelCall,
    OutcomeLabel,
    PromptVersion,
)
from kiwoom_agent.core.models_market import (
    Bar,
    CalendarYear,
    FeeRate,
    Instrument,
    MarketDay,
    Quote,
    TaxRate,
    WatchlistEntry,
)
from kiwoom_agent.core.models_ops import (
    Artifact,
    AuditEntry,
    AuthSession,
    BrokerCallLog,
    CommandRecord,
    ConformanceFinding,
    ConformanceRun,
    DailyReport,
    Heartbeat,
    JobRun,
    Notification,
    ProcessStart,
    RuntimeSettingRow,
    TradingStateRecord,
    WsFrameLog,
)
from kiwoom_agent.core.models_trading import Fill, Order, OrderAction, OrderIntent, RiskVerdict
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.core.transitions import (
    LIVE_ORDER_STATES,
    OPEN_INTENT_STATES,
    PLAN_TRANSITIONS,
    TERMINAL_RUN_STATUSES,
)
from kiwoom_agent.storage import migrate as migrate_module
from kiwoom_agent.storage.migrate import EXPECTED_TABLES, dump_schema, load_migrations, migrate

TS = "2026-12-22T23:00:00.000000Z"

# 테이블 ↔ 한 행의 출처가 되는 모델. `schema_migrations`와 `kv`에만 모델이 없다.
MODELS: dict[str, type[BaseModel]] = {
    "runtime_settings": RuntimeSettingRow,
    "trading_state": TradingStateRecord,
    "commands": CommandRecord,
    "events": EventRecord,
    "heartbeats": Heartbeat,
    "audit_log": AuditEntry,
    "auth_sessions": AuthSession,
    "scheduler_runs": JobRun,
    "process_starts": ProcessStart,
    "notifications": Notification,
    "artifacts": Artifact,
    "instruments": Instrument,
    "market_calendar_years": CalendarYear,
    "market_days": MarketDay,
    "fee_schedules": FeeRate,
    "tax_schedules": TaxRate,
    "watchlist_entries": WatchlistEntry,
    "symbol_blocks": SymbolBlock,
    "prompt_versions": PromptVersion,
    "agent_runs": AgentRun,
    "context_snapshots": ContextSnapshot,
    "decisions": DecisionRecord,
    "decision_items": DecisionItem,
    "llm_calls": ModelCall,
    "decision_outcomes": OutcomeLabel,
    "daily_reports": DailyReport,
    "order_intents": OrderIntent,
    "risk_verdicts": RiskVerdict,
    "approvals": ApprovalRequest,
    "orders": Order,
    "order_actions": OrderAction,
    "fills": Fill,
    "foreign_orders": ForeignOrder,
    "positions": Position,
    "position_plans": PositionPlan,
    "position_plan_events": PositionPlanEvent,
    "account_snapshots": AccountSnapshot,
    "equity_snapshots": EquityPoint,
    "reconcile_runs": ReconcileRun,
    "reconcile_diffs": ReconcileDiff,
    "ledger_adjustments": LedgerAdjustment,
    "daily_summaries": DailySummary,
    "quotes_latest": Quote,
    "bars": Bar,
    "broker_calls": BrokerCallLog,
    "ws_raw_events": WsFrameLog,
    "conformance_runs": ConformanceRun,
    "conformance_findings": ConformanceFinding,
}
# 모델에 없는 부기 열(3.3절).
EXTRA_COLUMNS = {
    "trading_state": {"id"},
    "scheduler_runs": {"id"},
    "process_starts": {"id"},
    "instruments": {"updated_at"},
    "market_calendar_years": {"updated_at"},
    "market_days": {"year", "source", "updated_at", "updated_by"},
    "fee_schedules": {"id", "created_at"},
    "tax_schedules": {"id", "created_at"},
    "context_snapshots": {"created_at"},
    "decision_outcomes": {"id"},
    "risk_verdicts": {"id", "seq"},
    "foreign_orders": {"id"},
    "position_plan_events": {"id"},
    "account_snapshots": {"id", "reconcile_id", "trade_date", "created_at"},
    "equity_snapshots": {"id"},
    "daily_summaries": {"updated_at"},
    "quotes_latest": {"rev"},
    "conformance_findings": {"id", "conformance_id"},
}
# `snapshot_id`는 대리 키 `id`로 저장되고, `complete`는 저장된 스냅샷이면 언제나 참이다(7.7절).
UNSTORED_FIELDS = {"account_snapshots": {"snapshot_id", "complete"}}

# 값이 늘어날 수 있는 카탈로그성 열거형에는 `CHECK`가 없다(3.1절). 나머지 열거형은 전부 있다.
OPEN_ENUMS: set[type[StrEnum]] = {
    enums.ArtifactKind,
    enums.CancelReason,
    enums.CommandErrorCode,
    enums.Conviction,
    enums.DataQuality,
    enums.DecisionStatus,
    enums.DiffCode,
    enums.EntryStyle,
    enums.JobId,
    enums.JobTrigger,
    enums.MarketView,
    enums.PlanEventKind,
    enums.ReconcileTrigger,
    enums.RunOutcome,
    enums.SizeBucket,
    enums.SizeConstraint,
    enums.SkipReason,
    enums.StateReason,
    enums.SymbolBlockReason,
    enums.WatchRole,
}
# 닫힌 열거형인데 목록이 없는 열. 같은 `StopKind`가 `position_plans`에서는 검사된다.
UNLISTED = {("position_plan_events", "stop_kind")}
# 열거형 전체가 아닌 목록과, 열거형 필드가 아닌 열의 목록.
OTHER_LISTS = {
    "trading_state": {"prev_state": {"RUNNING", "PAUSED"}},  # 정지에서 되돌아갈 상태
    "orders": {"not_sent_resends": {"0", "1"}},
    "market_days": {"source": {"seed", "operator"}},
}
# JSON 이름이거나 JSON을 담지만 가린 뒤의 원문이라 검사하지 않는다(3.1절).
RAW_TEXT = {("broker_calls", "request_json")}


@pytest.fixture
def db() -> Iterator[sqlite3.Connection]:
    """마이그레이션 파일만 적용한 빈 스키마. 외래 키는 켜지 않는다."""
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as conn:
        for file in load_migrations():
            conn.executescript(file.sql)
        yield conn


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """시드까지 실은 실제 원장."""

    class Wall:
        def wall_now(self) -> datetime:
            return datetime(2026, 12, 22, 23, 0, tzinfo=UTC)

        def wall_monotonic(self) -> float:
            return 0.0

    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": str(tmp_path / "d")})
    migrate(settings, wall=Wall(), ids=SystemIdFactory())
    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn


def sql_of(db: sqlite3.Connection, name: str) -> str:
    ((sql,),) = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchall()
    return " ".join(str(sql).split())


def plain(annotation: Any) -> tuple[Any, bool]:
    """별칭, `Annotated`, `| None`을 벗긴 타입과 `None` 가능 여부."""
    nullable = False
    while True:
        others = [arg for arg in get_args(annotation) if arg is not type(None)]
        if isinstance(annotation, TypeAliasType):
            annotation = annotation.__value__
        elif get_origin(annotation) is Annotated:
            annotation = others[0]
        elif type(None) in get_args(annotation) and len(others) == 1:
            annotation, nullable = others[0], True
        else:
            return datetime if annotation is AwareDatetime else annotation, nullable


def stored_fields(table: str) -> dict[str, tuple[Any, bool]]:
    """열 이름 → (필드의 타입, `None` 가능 여부). 구조가 있는 값의 열은 `_json`으로 끝난다."""
    fields = {}
    for name, info in MODELS[table].model_fields.items():
        if name in UNSTORED_FIELDS.get(table, ()):
            continue
        kind, nullable = plain(info.annotation)
        scalar = isinstance(kind, type) and issubclass(kind, (int, str, Decimal, date))
        column = name if scalar else f"{name.removesuffix('_json')}_json"
        fields[column] = (kind, nullable)
    return fields


# --------------------------------------------------------------------------- 전체 모양


def test_snapshot_matches_migrations(ledger: sqlite3.Connection) -> None:
    snapshot = Path(migrate_module.__file__).with_name("schema_snapshot.sql").read_bytes()

    assert dump_schema(ledger).encode() == snapshot


def test_snapshot_is_loadable(ledger: sqlite3.Connection) -> None:
    text = dump_schema(ledger)
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as copy:
        copy.executescript(text)
        copy.execute("PRAGMA user_version = 1")
        assert dump_schema(copy) == text


def test_fifty_strict_tables(db: sqlite3.Connection) -> None:
    rows = db.execute(
        "SELECT t.name, t.wr, t.strict FROM pragma_table_list AS t"
        " JOIN sqlite_master AS m ON m.name = t.name"
        " WHERE t.schema = 'main' AND t.name NOT LIKE 'sqlite_%' ORDER BY m.rowid"
    ).fetchall()

    assert tuple(name for name, _, _ in rows) == EXPECTED_TABLES  # 순서까지 3.2절과 같다
    assert len(EXPECTED_TABLES) == 50
    assert all(strict for _, _, strict in rows)
    without_rowid = {name for name, wr, _ in rows if wr}
    assert without_rowid == {"heartbeats", "market_days", "quotes_latest", "bars"}
    kinds = {kind for (kind,) in db.execute("SELECT DISTINCT type FROM sqlite_master")}
    assert kinds == {"table", "index"}  # 트리거와 뷰가 없다


def test_ledger_is_sound_after_seeding(ledger: sqlite3.Connection) -> None:
    assert ledger.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert ledger.execute("PRAGMA foreign_key_check").fetchall() == []


# --------------------------------------------------------------------------- core 모델과 열거형


def test_every_table_has_a_model() -> None:
    assert set(EXPECTED_TABLES) - set(MODELS) == {"schema_migrations", "kv"}


@pytest.mark.parametrize("table", MODELS)
def test_columns_match_core_models(db: sqlite3.Connection, table: str) -> None:
    rows = db.execute(f"PRAGMA table_xinfo({table})").fetchall()
    columns = {name: (kind, bool(notnull or pk)) for _, name, kind, notnull, _, pk, _ in rows}
    fields = stored_fields(table)
    extra = EXTRA_COLUMNS.get(table, set())

    assert set(columns) == set(fields) | extra
    assert not extra & set(fields)
    for name, (kind, nullable) in fields.items():
        integer = isinstance(kind, type) and issubclass(kind, int)
        assert columns[name] == ("INTEGER" if integer else "TEXT", not nullable), name


@pytest.mark.parametrize("table", MODELS)
def test_check_lists_match_core_enums(db: sqlite3.Connection, table: str) -> None:
    expected: dict[str, set[str]] = {}
    for name, (kind, _) in stored_fields(table).items():
        if kind is bool:
            expected[name] = {"0", "1"}
        elif (
            isinstance(kind, type)
            and issubclass(kind, StrEnum)
            and kind not in OPEN_ENUMS
            and (table, name) not in UNLISTED
        ):
            expected[name] = {member.value for member in kind}
    expected |= OTHER_LISTS.get(table, {})

    found = re.findall(r"CHECK \((\w+) IN \(([^)]*)\)\)", sql_of(db, table))
    assert {name: set(re.findall(r"\w+", values)) for name, values in found} == expected


@pytest.mark.parametrize("table", MODELS)
def test_text_formats_are_checked(db: sqlite3.Connection, table: str) -> None:
    """시각과 날짜의 다른 표현, 깨진 JSON이 섞여 들어오지 못한다."""
    sql = sql_of(db, table)
    lengths = dict(re.findall(r"CHECK \(length\((\w+)\) = (\d+)\)", sql))
    valid_json = set(re.findall(r"CHECK \(json_valid\((\w+)\)\)", sql))

    for name, (kind, _) in stored_fields(table).items():
        if kind is datetime:
            assert lengths.get(name) == "27", name
        elif kind is date:
            assert lengths.get(name) == "10", name
        elif name.endswith("_json"):
            assert (name in valid_json) == ((table, name) not in RAW_TEXT), name


def test_partial_index_literals_match_transitions(db: sqlite3.Connection) -> None:
    def literals(index: str) -> set[str]:
        (values,) = re.findall(r"WHERE \w+ IN \(([^)]*)\)$", sql_of(db, index))
        return set(re.findall(r"\w+", values))

    live_plans = {state for state in PlanState if any(state is key[0] for key in PLAN_TRANSITIONS)}
    assert literals("ux_orders_one_live_per_symbol") == {s.value for s in LIVE_ORDER_STATES}
    assert literals("ix_order_intents_open") == {s.value for s in OPEN_INTENT_STATES}
    assert literals("ix_agent_runs_open") == {
        s.value for s in set(RunStatus) - set(TERMINAL_RUN_STATUSES)
    }
    assert literals("ix_position_plans_live") == {s.value for s in live_plans}


# --------------------------------------------------------------------------- DDL 규약


def test_ddl_conventions(db: sqlite3.Connection) -> None:
    statements = [
        sql_of(db, name)
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE sql IS NOT NULL")
    ]
    ddl = "\n".join(statements)
    # 값은 core와 Clock이 정한다. DB가 만들어 넣는 값이 있으면 가상 시계와 재생이 어긋난다.
    assert not re.search(r"\bDEFAULT\b|CURRENT_|\b(?:datetime|strftime|unixepoch|random)\b", ddl)
    assert not re.search(r"\b(?:REAL|NUMERIC|BLOB|ANY)\b", ddl)  # 돈과 비율에 부동소수점이 없다
    autoincrement = {name for name in EXPECTED_TABLES if "AUTOINCREMENT" in sql_of(db, name)}
    assert autoincrement == {
        "events",
        "notifications",
        "scheduler_runs",
        "account_snapshots",
        "equity_snapshots",
        "broker_calls",
        "ws_raw_events",
    }


def unique_indexes(db: sqlite3.Connection, table: str) -> dict[str, tuple[str | None, ...]]:
    """이름 있는 유일 인덱스 → 열 목록. 식으로 된 자리는 `None`이다."""
    return {
        name: tuple(column for _, _, column in db.execute(f"PRAGMA index_info({name})"))
        for _, name, unique, origin, _ in db.execute(f"PRAGMA index_list({table})").fetchall()
        if unique and origin == "c"
    }


def test_named_indexes(db: sqlite3.Connection) -> None:
    names = []
    for table in EXPECTED_TABLES:
        for _, name, unique, origin, _ in db.execute(f"PRAGMA index_list({table})").fetchall():
            assert origin in {"c", "pk"}, f"{table}: 이름 없는 유일 키"
            if origin == "c":
                assert name.startswith("ux_" if unique else "ix_"), name
                names.append(name)
    assert len(names) == 63


def test_core_constraint_names_exist(db: sqlite3.Connection) -> None:
    assert unique_indexes(db, "orders") == {
        errors.CONSTRAINT_ORDER_CLIENT_KEY: ("client_key",),
        errors.CONSTRAINT_ORDER_BROKER_NO: ("trade_date", "broker_order_no"),
        errors.CONSTRAINT_LIVE_ORDER_PER_SYMBOL: ("symbol",),
    }


@pytest.mark.parametrize("table", EXPECTED_TABLES)
def test_unique_column_lists_unambiguous(db: sqlite3.Connection, table: str) -> None:
    """SQLite는 어긴 인덱스의 이름이 아니라 열 목록만 알려 준다(5.5절). 겹치면 이름을 못 찾는다."""
    lists = [columns for columns in unique_indexes(db, table).values() if None not in columns]
    rows = db.execute(f"PRAGMA table_xinfo({table})").fetchall()
    primary = tuple(row[1] for row in sorted(rows, key=lambda row: row[5]) if row[5])

    assert len({*lists, primary}) == len(lists) + 1


def test_foreign_keys(db: sqlite3.Connection) -> None:
    keys = [
        (table, column, parent, target)
        for table in EXPECTED_TABLES
        for _, _, parent, column, target, *_ in db.execute(f"PRAGMA foreign_key_list({table})")
    ]

    assert len(keys) == 20
    for table, column, parent, target in keys:
        rows = db.execute(f"PRAGMA table_xinfo({parent})").fetchall()
        assert [row[1] for row in rows if row[5]] == [target], (table, column)


# --------------------------------------------------------------------------- 원장의 마지막 방어선

ORDER: dict[str, object] = {
    "client_key": "intent-1:1",
    "intent_id": "intent-1",
    "seq": 1,
    "trade_date": "2026-12-23",
    "symbol": "005930",
    "side": "BUY",
    "order_type": "LIMIT",
    "qty": 10,
    "limit_price": 70_000,
    "purpose": "ENTRY",
    "state": "SUBMITTED",
    "needs_operator": 0,
    "broker_order_no": "0000001",
    "filled_qty": 0,
    "filled_amount_krw": 0,
    "canceled_qty": 0,
    "fee_krw": 0,
    "tax_krw": 0,
    "fee_tax_source": "estimated",
    "not_sent_resends": 0,
    "reauth_resend_used": 0,
    "reprice_count": 0,
    "created_at": TS,
    "updated_at": TS,
}
OTHER_ORDER = {"client_key": "intent-2:1", "intent_id": "intent-2", "broker_order_no": "0000002"}
FILL: dict[str, object] = {
    "order_id": 1,
    "kind": "EXEC",
    "cum_qty_after": 4,
    "qty": 4,
    "price": 70_000,
    "amount_krw": 280_000,
    "source": "ws",
    "price_estimated": 0,
    "fee_krw": 980,
    "tax_krw": 0,
    "fee_tax_source": "estimated",
    "executed_at": TS,
    "recorded_at": TS,
}
ADJUSTMENT = {"kind": "ADJ", "qty": 0, "price": None, "amount_krw": 0, "fee_krw": -20}
INTENT: dict[str, object] = {
    "intent_id": "intent-1",
    "source": "AGENT",
    "purpose": "ENTRY",
    "symbol": "005930",
    "side": "BUY",
    "trade_date": "2026-12-23",
    "state": "APPROVED",
    "qty": 10,
    "price_style": "MARKETABLE_LIMIT",
    "reserved_cash_krw": 700_000,
    "reserved_qty": 0,
    "requires_approval": 0,
    "valid_until": TS,
    "rationale_ko": "거래량을 동반한 돌파",
    "created_at": TS,
    "updated_at": TS,
}


def insert(db: sqlite3.Connection, table: str, row: dict[str, object]) -> None:
    marks = ", ".join(f":{name}" for name in row)
    db.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})", row)


def model_accepts(table: str, row: dict[str, object]) -> bool:
    try:
        MODELS[table].model_validate(row)
    except ValidationError:
        return False
    return True


def ledger_accepts(db: sqlite3.Connection, table: str, row: dict[str, object]) -> bool:
    try:
        insert(db, table, row)
    except sqlite3.IntegrityError:
        return False
    db.execute(f"DELETE FROM {table}")
    return True


@pytest.mark.parametrize(
    ("table", "row", "broken"),
    [
        ("orders", ORDER, {"filled_qty": 11, "filled_amount_krw": 770_000}),
        ("orders", ORDER, {"filled_qty": 6, "filled_amount_krw": 420_000, "canceled_qty": 5}),
        ("orders", ORDER, {"filled_amount_krw": 1}),
        ("orders", ORDER, {"state": "FILLED", "filled_qty": 9, "filled_amount_krw": 630_000}),
        ("orders", ORDER, {"state": "CANCELED", "canceled_qty": 9}),
        ("orders", ORDER, {"state": "PENDING_SUBMIT"}),
        ("orders", ORDER, {"state": "LOST"}),
        ("orders", ORDER, {"qty": 0}),
        ("orders", ORDER, {"limit_price": None}),
        ("orders", ORDER, {"order_type": "MARKET", "limit_price": None}),
        ("orders", ORDER, {"side": "SELL"}),
        ("orders", ORDER, {"created_at": "2026-12-22 23:00:00"}),
        ("orders", ORDER, {"qty": "열 주"}),
        ("fills", FILL, {"qty": 0}),
        ("fills", FILL, {"price": None}),
        ("fills", FILL, {"cum_qty_after": 3}),
        ("fills", FILL, {"amount_krw": -1}),
        ("fills", FILL, {**ADJUSTMENT, "qty": 1}),
        ("order_intents", INTENT, {"state": "DONE", "reserved_cash_krw": 0}),
        ("order_intents", INTENT, {"result": "FILLED"}),
        ("order_intents", INTENT, {"state": "EXPIRED"}),
        ("order_intents", INTENT, {"reserved_qty": 1}),
        ("order_intents", INTENT, {"side": "SELL"}),
        ("order_intents", INTENT, {"price_policy_json": "{잘린"}),
    ],
)
def test_broken_rows_are_refused(
    db: sqlite3.Connection, table: str, row: dict[str, object], broken: dict[str, object]
) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert(db, table, row | broken)

    insert(db, table, row)  # 고친 값만이 거절의 이유였다


@pytest.mark.parametrize(
    ("table", "row", "choices"),
    [
        (
            "orders",
            ORDER,
            {
                "state": list(OrderState),
                "side": ["BUY", "SELL"],
                "purpose": ["ENTRY", "EXIT_PROTECTIVE"],
                "order_type": ["LIMIT", "MARKET"],
                "limit_price": [None, 70_000],
                "broker_order_no": [None, "0000001"],
                "filled_qty": [0, 4, 10],
                "canceled_qty": [0, 6, 10],
                "filled_amount_krw": [0, 280_000],
            },
        ),
        (
            "fills",
            FILL,
            {
                "kind": ["EXEC", "ADJ"],
                "cum_qty_after": [0, 4],
                "qty": [0, 4, 5],
                "price": [None, 70_000],
                "amount_krw": [-1, 0, 280_000],
                "fee_krw": [-1, 0],
                "tax_krw": [-1, 0],
            },
        ),
    ],
    ids=["orders", "fills"],
)
def test_ledger_and_model_accept_the_same_rows(
    db: sqlite3.Connection, table: str, row: dict[str, object], choices: dict[str, list[object]]
) -> None:
    """원장이 더 엄격하면 정상 체결의 기록이 실패하고, 더 느슨하면 patch가 깬 불변식이 남는다."""
    outcomes = set()
    for values in product(*choices.values()):
        candidate = row | dict(zip(choices, values, strict=True))
        valid = model_accepts(table, candidate)
        assert ledger_accepts(db, table, candidate) == valid, candidate
        outcomes.add(valid)
    assert outcomes == {True, False}


@pytest.mark.parametrize("state", OrderState)
def test_one_live_order_per_symbol(db: sqlite3.Connection, state: OrderState) -> None:
    """어떤 경로로든 한 종목에 살아 있는 주문이 둘이 될 수 없다. 끝난 주문은 막지 않는다."""
    shape = {
        OrderState.PENDING_SUBMIT: {"broker_order_no": None},
        OrderState.FILLED: {"filled_qty": 10, "filled_amount_krw": 700_000},
        OrderState.CANCELED: {"canceled_qty": 10},
    }
    insert(db, "orders", ORDER | {"state": state.value} | shape.get(state, {}))

    if state in LIVE_ORDER_STATES:
        with pytest.raises(sqlite3.IntegrityError, match=r"orders\.symbol$"):
            insert(db, "orders", ORDER | OTHER_ORDER)
    else:
        insert(db, "orders", ORDER | OTHER_ORDER)
    insert(
        db,
        "orders",
        ORDER | OTHER_ORDER | {"client_key": "k", "symbol": "000660", "broker_order_no": "0000003"},
    )


def test_order_numbers_are_unique_within_a_day(db: sqlite3.Connection) -> None:
    insert(db, "orders", ORDER)
    other = ORDER | OTHER_ORDER | {"symbol": "000660"}

    with pytest.raises(
        sqlite3.IntegrityError, match=r"orders\.trade_date, orders\.broker_order_no"
    ):
        insert(db, "orders", other | {"broker_order_no": "0000001"})
    with pytest.raises(sqlite3.IntegrityError, match=r"orders\.client_key"):
        insert(db, "orders", other | {"client_key": "intent-1:1"})

    # 주문 번호는 날마다 다시 쓰이고, 아직 번호를 못 받은 주문은 여럿일 수 있다.
    insert(db, "orders", other | {"trade_date": "2026-12-24", "broker_order_no": "0000001"})
    for symbol in ("035420", "035720"):
        insert(
            db, "orders", other | {"client_key": symbol, "symbol": symbol, "broker_order_no": None}
        )


def test_the_same_fill_is_recorded_once(db: sqlite3.Connection) -> None:
    """같은 체결이 실시간과 조회 양쪽으로 온다. 누적 수량이나 체결 번호가 같으면 같은 체결이다."""
    first = FILL | {"broker_exec_no": "E1"}
    insert(db, "fills", first)

    with pytest.raises(sqlite3.IntegrityError, match=r"fills\.order_id, fills\.cum_qty_after"):
        insert(db, "fills", first | {"broker_exec_no": None, "source": "rest"})
    with pytest.raises(sqlite3.IntegrityError, match=r"fills\.order_id, fills\.broker_exec_no"):
        insert(db, "fills", first | {"cum_qty_after": 8})

    insert(db, "fills", first | {"broker_exec_no": None, "cum_qty_after": 8})
    insert(db, "fills", first | {"order_id": 2})
    insert(db, "fills", first | {"broker_exec_no": None} | ADJUSTMENT)
    with pytest.raises(sqlite3.IntegrityError, match=r"fills\.order_id$"):
        insert(db, "fills", first | {"broker_exec_no": None} | ADJUSTMENT)


def test_orphans_are_refused(ledger: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        insert(ledger, "orders", ORDER)

    insert(ledger, "order_intents", INTENT)
    insert(ledger, "orders", ORDER)
    insert(ledger, "fills", FILL)

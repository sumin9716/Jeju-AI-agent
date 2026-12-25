"""`testkit/db.py`: 임시 설정, 임시 원장, 원장 들여다보기."""

import sqlite3
import threading
from collections.abc import Awaitable, Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.clock import Clock, SystemClock
from kiwoom_agent.core.enums import KiwoomEnv, ProcessKind, TradingMode
from kiwoom_agent.core.errors import ConfigError, LedgerUnavailableError, WriteNotAllowedError
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import load_trader_settings
from kiwoom_agent.core.timeutil import utc_text
from kiwoom_agent.storage.db import Database, as_ledger_tx
from kiwoom_agent.storage.sqlreg import from_json, register
from kiwoom_agent.testkit.dates import D0, kst
from kiwoom_agent.testkit.db import (
    LedgerFiles,
    api_settings,
    base_settings_map,
    copy_ledger,
    ledger_rows,
    migrate_ledger,
    open_database,
    template_ledger,
    trader_settings,
)
from kiwoom_agent.testkit.guards import CANARY, LeakCheck
from kiwoom_agent.testkit.ids import SeqIdFactory
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

PUT = register(
    "kv.test_testkit_put",
    "INSERT INTO kv (namespace, key, value_json, updated_at) VALUES ('test', :key, '1', :at)",
)


def _put(key: str) -> Callable[[Tx], Awaitable[None]]:
    async def put(tx: Tx) -> None:
        await as_ledger_tx(tx).run(PUT, {"key": key, "at": utc_text(tx.now)})

    return put


def _put_directly(ledger: Path, key: str) -> None:
    with closing(sqlite3.connect(ledger)) as conn:
        conn.execute(PUT.sql, {"key": key, "at": utc_text(kst(D0, "09:00"))})
        conn.commit()


def _keys(ledger: Path) -> list[object]:
    sql = "SELECT key FROM kv WHERE namespace = 'test' ORDER BY key"
    return [row["key"] for row in ledger_rows(ledger, sql)]


def _meta(ledger: Path) -> dict[str, object]:
    rows = ledger_rows(ledger, "SELECT key, value_json FROM kv WHERE namespace = ?", ("meta",))
    return {str(row["key"]): from_json(str(row["value_json"])) for row in rows}


# --------------------------------------------------------------------------- 설정


def test_settings_live_under_the_root_with_canary_secrets(tmp_path: Path) -> None:
    trader = trader_settings(tmp_path)
    assert (trader.kiwoom_env, trader.trading_mode) == (KiwoomEnv.SIM, TradingMode.LIVE)
    assert (trader.data_dir, trader.state_dir) == (tmp_path / "data", tmp_path / "state")
    assert trader.kiwoom_mock_app_key.get_secret_value() == CANARY["KIWOOM_MOCK_APP_KEY"]
    assert trader.kiwoom_mock_app_secret.get_secret_value() == CANARY["KIWOOM_MOCK_APP_SECRET"]
    assert trader.llm_api_key.get_secret_value() == CANARY["ANTHROPIC_API_KEY"]

    api = api_settings(tmp_path)
    secret = CANARY["DASHBOARD_SESSION_SECRET"]
    assert api.dashboard_session_secret.get_secret_value() == secret
    assert api.ledger_path == trader.ledger_path
    with pytest.raises(ConfigError, match="DASHBOARD_SESSION_SECRET"):
        api_settings(tmp_path, dashboard_session_secret=None)


@pytest.mark.parametrize(
    ("overrides", "field", "expected"),
    [
        ({"RISK_MAX_POSITIONS": 3}, "risk_max_positions", 3),
        ({"risk_max_positions": "3"}, "risk_max_positions", 3),
        ({"TRADING_MODE": "paper"}, "profile", "sim-paper"),
        ({"KIWOOM_MODE": "mock"}, "profile", "mock-live"),  # KIWOOM_ENV의 별칭
        ({"ANTHROPIC_API_KEY": None}, "llm_api_key", None),
        ({"LLM_API_KEY": None}, "llm_api_key", None),  # 기본값은 별칭 쪽 이름으로 들어 있다
    ],
)
def test_overrides_replace_the_defaults(
    tmp_path: Path, overrides: dict[str, object], field: str, expected: object
) -> None:
    assert getattr(trader_settings(tmp_path, **overrides), field) == expected


def test_misspelled_settings_are_refused(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="NOT_A_SETTING"):
        trader_settings(tmp_path, NOT_A_SETTING=1)
    with pytest.raises(ConfigError, match="RISK_MAX_POSITION"):
        trader_settings(tmp_path, RISK_MAX_POSITION=3)


@pytest.mark.parametrize("name", ["DATA_DIR", "STATE_DIR", "KIWOOM_TOKEN_CACHE_PATH"])
@pytest.mark.parametrize("where", ["/var/lib/kiwoom", "data", "{root}/../data", "{root}-other"])
def test_paths_outside_the_root_are_refused(tmp_path: Path, name: str, where: str) -> None:
    with pytest.raises(ValueError, match=name):
        trader_settings(tmp_path, **{name: where.format(root=tmp_path)})


@pytest.mark.parametrize("name", ["DATA_DIR", "STATE_DIR"])
def test_ledger_directories_cannot_fall_back_to_the_code_default(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match=name):
        trader_settings(tmp_path, **{name: None})


def test_a_child_process_does_not_read_the_developers_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """testing.md 8.2절의 자식 프로세스는 `base_settings_map`의 값만 환경으로 받는다."""
    env_file = "TELEGRAM_BOT_TOKEN=1:developer\nTELEGRAM_ALLOWED_CHAT_IDS=1\n"
    (tmp_path / ".env").write_text(env_file, "utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("APP_DOTENV")  # 자동 안전망이 넣어 둔 값
    assert load_trader_settings().telegram_bot_token is not None

    for name, value in base_settings_map(tmp_path, ANTHROPIC_API_KEY=None).items():
        monkeypatch.setenv(name, str(value))
    child = load_trader_settings()
    assert (child.telegram_bot_token, child.data_dir) == (None, tmp_path / "data")
    assert child.llm_api_key is None  # "None"이라는 글자가 키가 되지 않는다


def test_process_environment_is_ignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KIWOOM_ENV", "prod")
    monkeypatch.setenv("RISK_MAX_POSITIONS", "1")
    settings = trader_settings(tmp_path)
    assert settings.kiwoom_env is KiwoomEnv.SIM
    assert settings.risk_max_positions != 1


# --------------------------------------------------------------------------- 원장 파일


def test_migrated_ledger_is_wal_and_belongs_to_the_profile(tmp_path: Path) -> None:
    settings = trader_settings(tmp_path)
    files = migrate_ledger(settings)
    assert files == LedgerFiles(
        data_dir=tmp_path / "data",
        state_dir=tmp_path / "state",
        profile="sim-live",
        ledger_path=settings.ledger_path,
        checkpoint_path=settings.checkpoint_path,
    )
    with closing(sqlite3.connect(files.ledger_path)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    assert _meta(files.ledger_path) == {
        "profile": "sim-live",
        "ledger_id": "1".zfill(32),
        "stream_epoch": "00000002",
    }
    stamps = ledger_rows(files.ledger_path, "SELECT DISTINCT updated_at AS at FROM kv")
    assert stamps == [{"at": utc_text(kst(D0, "00:00"))}]


def test_files_are_where_the_settings_put_them(tmp_path: Path) -> None:
    given = {"DATA_DIR": tmp_path / "ledger", "STATE_DIR": tmp_path / "elsewhere" / "state"}
    files = migrate_ledger(trader_settings(tmp_path, **given))
    assert (files.data_dir, files.state_dir) == (given["DATA_DIR"], given["STATE_DIR"])
    assert files.ledger_path.is_relative_to(files.data_dir)


def test_migration_takes_the_given_ids_and_wall_clock(tmp_path: Path) -> None:
    wall = VirtualClock(kst(D0, "07:00"))
    files = migrate_ledger(trader_settings(tmp_path), ids=SeqIdFactory(start=9), wall=wall)
    assert _meta(files.ledger_path)["stream_epoch"] == "0000000a"
    stamps = ledger_rows(files.ledger_path, "SELECT DISTINCT updated_at AS at FROM kv")
    assert stamps == [{"at": utc_text(kst(D0, "07:00"))}]


def test_copies_are_independent(tmp_path: Path) -> None:
    template = template_ledger(tmp_path / "template")
    assert list(template.parent.glob(f"{template.name}*")) == [template]  # -wal도 -shm도 없다

    first = copy_ledger(template, trader_settings(tmp_path / "first"))
    second = copy_ledger(template, trader_settings(tmp_path / "second"))
    _put_directly(first.ledger_path, "only-in-first")
    assert _keys(first.ledger_path) == ["only-in-first"]
    assert _keys(second.ledger_path) == _keys(template) == []


@pytest.mark.parametrize("make", [trader_settings, api_settings])
def test_copy_equals_a_fresh_ledger(
    tmp_path: Path, ledger_template: Path, make: Callable[[Path], Any]
) -> None:
    def contents(files: LedgerFiles, root: Path) -> tuple[list[tuple[str, int]], list[str]]:
        tree = [(str(path.relative_to(root)), path.stat().st_mode) for path in root.rglob("*")]
        with closing(sqlite3.connect(files.ledger_path)) as conn:
            return sorted(tree), list(conn.iterdump())

    copied = copy_ledger(ledger_template, make(tmp_path / "copied"))
    fresh = migrate_ledger(make(tmp_path / "fresh"))
    assert contents(copied, tmp_path / "copied") == contents(fresh, tmp_path / "fresh")
    assert copied.state_dir == tmp_path / "copied" / "state"
    assert copied.checkpoint_path.is_relative_to(tmp_path / "copied")


def test_other_profile_is_migrated_instead_of_copied(tmp_path: Path) -> None:
    settings = trader_settings(tmp_path, TRADING_MODE="paper")
    files = copy_ledger(tmp_path / "no-template", settings)
    assert files.profile == _meta(files.ledger_path)["profile"] == "sim-paper"


@pytest.mark.parametrize("mode", TradingMode)
def test_copy_never_overwrites_a_ledger(
    tmp_path: Path, ledger_template: Path, mode: TradingMode
) -> None:
    settings = trader_settings(tmp_path, TRADING_MODE=mode)
    files = copy_ledger(ledger_template, settings)
    _put_directly(files.ledger_path, "mine")
    with pytest.raises(FileExistsError):
        copy_ledger(ledger_template, settings)
    assert _keys(files.ledger_path) == ["mine"]


def test_copy_refuses_what_a_deleted_ledger_left_behind(
    tmp_path: Path, ledger_template: Path
) -> None:
    """주 파일만 지우고 복사하면 SQLite가 남은 `-wal`의 행을 새 원장에 섞는다."""
    settings = trader_settings(tmp_path)
    ledger = copy_ledger(ledger_template, settings).ledger_path
    wal = ledger.with_name(f"{ledger.name}-wal")
    with closing(sqlite3.connect(ledger)) as conn:
        conn.execute(PUT.sql, {"key": "ghost", "at": utc_text(kst(D0, "09:00"))})
        conn.commit()
        left = wal.read_bytes()
    ledger.unlink()
    wal.write_bytes(left)  # 죽은 프로세스는 이렇게 남긴다
    with pytest.raises(FileExistsError, match="-wal"):
        copy_ledger(ledger_template, settings)
    assert not ledger.exists()

    wal.write_bytes(b"")  # 비어 있으면 섞일 행이 없다
    assert _keys(copy_ledger(ledger_template, settings).ledger_path) == []


def test_a_template_someone_only_reads_can_be_copied(tmp_path: Path) -> None:
    template = template_ledger(tmp_path / "template")
    with closing(sqlite3.connect(template)) as conn:
        conn.execute("SELECT count(*) FROM kv").fetchone()
        assert template.with_name(f"{template.name}-wal").exists()  # 읽기만 해도 빈 파일이 생긴다
        copied = copy_ledger(template, trader_settings(tmp_path / "copy"))
    assert _meta(copied.ledger_path) == _meta(template)


def test_copy_refuses_a_template_someone_is_writing(tmp_path: Path) -> None:
    template = template_ledger(tmp_path / "template")
    settings = trader_settings(tmp_path / "copy")
    with closing(sqlite3.connect(template)) as conn:
        conn.execute(PUT.sql, {"key": "late", "at": utc_text(kst(D0, "09:00"))})
        conn.commit()  # 아직 -wal에만 있다
        with pytest.raises(ValueError, match="템플릿"):
            copy_ledger(template, settings)
    assert not settings.ledger_path.exists()
    # 마지막 연결이 닫히며 주 파일에 합쳐졌다.
    assert _keys(copy_ledger(template, settings).ledger_path) == ["late"]


# --------------------------------------------------------------------------- Database


@virtual
async def test_write_commits_and_leaves_no_thread(
    clock: VirtualClock, ledger_path: Path, make_settings: Callable[..., Any]
) -> None:
    threads = LeakCheck()
    before = threading.active_count()
    async with open_database(make_settings(), clock) as db:
        assert isinstance(db, Database)
        assert threading.active_count() == before + 2  # 읽기와 쓰기 연결의 작업 스레드

        async def put_and_look(tx: Tx) -> list[object]:
            await _put("a")(tx)
            return _keys(ledger_path)

        assert await db.write(put_and_look) == []  # 커밋 전에는 밖에서 보이지 않는다
        assert _keys(ledger_path) == ["a"]
    assert threads.problems() == []


@virtual
async def test_database_is_closed_when_the_body_fails(
    clock: VirtualClock, ledger_path: Path, make_settings: Callable[..., Any]
) -> None:
    threads = LeakCheck()
    with pytest.raises(RuntimeError, match="본문의 오류"):
        async with open_database(make_settings(), clock) as db:
            raise RuntimeError("본문의 오류")
    assert threads.problems() == []
    with pytest.raises(LedgerUnavailableError):
        await db.write(_put("late"))
    assert _keys(ledger_path) == []


@pytest.mark.usefixtures("ledger_path")
@virtual
async def test_process_decides_what_may_be_written(
    clock: VirtualClock, make_api_settings: Callable[..., Any]
) -> None:
    async with open_database(make_api_settings(), clock, process=ProcessKind.API) as db:
        with pytest.raises(WriteNotAllowedError):
            await db.write(_put("a"))


class _BusinessClockOnly:
    """`Clock`이지만 `WallClock`은 아닌 시계."""

    def __init__(self, clock: Clock) -> None:
        self.now = clock.now
        self.monotonic = clock.monotonic
        self.sleep = clock.sleep
        self.sleep_until = clock.sleep_until
        self.wait_for = clock.wait_for


@pytest.mark.usefixtures("ledger_path")
@virtual
async def test_wall_clock_defaults_to_the_given_clock(
    clock: VirtualClock, make_settings: Callable[..., Any]
) -> None:
    async def stamps(tx: Tx) -> tuple[datetime, datetime]:
        return tx.now, tx.wall

    async def written(given: Clock, **options: Any) -> tuple[datetime, datetime]:
        async with open_database(make_settings(), given, **options) as db:
            return await db.write(stamps)

    await clock.sleep(90)
    now = kst(D0, "08:21:30")
    assert await written(clock) == (now, now)
    assert await written(clock, wall=VirtualClock(kst(D0, "12:00"))) == (now, kst(D0, "12:00"))

    real = SystemClock()
    started = real.wall_now()
    at, wall = await written(_BusinessClockOnly(clock))
    assert at == now
    assert started <= wall <= real.wall_now()


@virtual
async def test_every_connection_comes_from_the_given_function(
    clock: VirtualClock, ledger_path: Path, make_settings: Callable[..., Any]
) -> None:
    opened: list[str] = []

    def connect(database: str, **options: Any) -> Any:
        opened.append(database)
        return tracked_connect(database, **options)

    async with open_database(make_settings(), clock, connect=connect) as db:
        await db.write(_put("a"))
    assert [ledger_path.name in database for database in opened] == [True, True]


# --------------------------------------------------------------------------- ledger_rows


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM kv",
        "  update kv SET value_json = '0'",
        "INSERT INTO kv SELECT 'test', 'x', '1', updated_at FROM kv LIMIT 1",
        "PRAGMA user_version = 9",
        "SELECTED",
        "",
        "WITH old AS (SELECT key FROM kv) DELETE FROM kv WHERE key IN (SELECT key FROM old)",
    ],
)
def test_ledger_rows_only_reads(ledger_path: Path, sql: str) -> None:
    before = _meta(ledger_path)
    with pytest.raises(ValueError, match=r"SELECT나 WITH|쓰는 문장"):
        ledger_rows(ledger_path, sql)
    assert before
    assert _meta(ledger_path) == before


def test_ledger_rows_binds_parameters_and_names_columns(ledger_path: Path) -> None:
    sql = "WITH pair AS (SELECT ? AS a, ? AS b) SELECT b, a FROM pair"
    assert ledger_rows(ledger_path, sql, (1, "x")) == [{"b": "x", "a": 1}]
    with pytest.raises(ValueError, match="이름이 같은 열"):
        ledger_rows(ledger_path, "SELECT 1 AS a, 2 AS a")


def test_ledger_rows_keeps_the_error_of_a_broken_query(ledger_path: Path) -> None:
    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        ledger_rows(ledger_path, "SELECT 1 FROM no_such_table")


def test_ledger_rows_does_not_create_a_missing_ledger(tmp_path: Path) -> None:
    missing = tmp_path / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        ledger_rows(missing, "SELECT 1")
    assert not missing.exists()


def test_ledger_may_live_in_an_oddly_named_directory(tmp_path: Path) -> None:
    files = migrate_ledger(trader_settings(tmp_path / "a b#c?d%41"))
    assert _meta(files.ledger_path)["profile"] == "sim-live"

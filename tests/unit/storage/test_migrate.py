"""원장의 생성, 재실행, 거부, 업그레이드와 실패(storage.md 4.2~4.4절)."""

import hashlib
import json
import os
import re
import shutil
import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.about import SCHEMA_VERSION
from kiwoom_agent.core.errors import (
    ConfigError,
    ContractError,
    LedgerUnavailableError,
    SchemaMismatchError,
    StorageError,
)
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage import migrate as migrate_module
from kiwoom_agent.storage.migrate import (
    EXPECTED_TABLES,
    MigrateReport,
    assert_schema,
    dump_schema,
    load_migrations,
    load_seeds,
    migrate,
    verify_schema,
)

NOW = datetime(2026, 12, 22, 23, 0, tzinfo=UTC)
NOW_TEXT = "2026-12-22T23:00:00.000000Z"
NO_SEEDS = {"market_calendar_years": 0, "market_days": 0, "fee_schedules": 0, "tax_schedules": 0}
VALID = "CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT NOT NULL) STRICT;"


class StubWall:
    """시험이 정한 시각만 말하는 벽시계. `on_wait`는 잠긴 원장에 다시 시도할 때마다 불린다."""

    def __init__(self, now: datetime = NOW, on_wait: Callable[[int], float] | None = None) -> None:
        self.now = now
        self.calls = 0
        self._on_wait = on_wait

    def wall_now(self) -> datetime:
        return self.now

    def wall_monotonic(self) -> float:
        self.calls += 1
        return self._on_wait(self.calls) if self._on_wait else 0.0


def settings_for(tmp_path: Path, **extra: str) -> TraderSettings:
    data = tmp_path / "data"
    return TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": str(data), **extra})


def run(settings: TraderSettings, wall: StubWall | None = None) -> MigrateReport:
    return migrate(settings, wall=wall or StubWall(), ids=SystemIdFactory())


def leave_wal(path: Path, statement: str) -> None:
    """`statement`를 커밋하자마자 강제로 죽은 프로세스의 흔적. 새 내용은 아직 `-wal`에만 있다."""
    with closing(sqlite3.connect(path, isolation_level=None)) as dying:
        dying.execute("PRAGMA wal_autocheckpoint = 0")
        dying.execute(statement)
        left = ledger_files(path)
    for name, content in left.items():  # 닫으면서 합쳐진 것을 되돌린다
        path.with_name(name).write_bytes(content)


def ledger_files(path: Path) -> dict[str, bytes]:
    """내용이 든 파일들. `-shm`은 언제든 다시 만드는 색인이라 뺀다."""
    files = (path, path.with_name(f"{path.name}-wal"))
    return {file.name: file.read_bytes() for file in files if file.exists()}


def query(path: Path, sql: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute(sql).fetchall()


def alter(path: Path, *statements: str) -> None:
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        for statement in statements:
            conn.execute(statement).fetchall()


def schema_of(path: Path) -> str:
    with closing(sqlite3.connect(path)) as conn:
        return dump_schema(conn)


def meta_of(path: Path) -> dict[str, object]:
    rows = query(path, "SELECT key, value_json FROM kv WHERE namespace = 'meta'")
    return {str(key): json.loads(str(value)) for key, value in rows}


def names_in(directory: Path) -> list[str]:
    return sorted(entry.name for entry in directory.iterdir())


@pytest.fixture
def settings(tmp_path: Path) -> TraderSettings:
    return settings_for(tmp_path)


@pytest.fixture
def package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """고쳐 쓸 수 있는 패키지 데이터(`migrations/`, `seeds/`)의 사본."""
    source = Path(migrate_module.__file__).parent
    root = tmp_path / "package"
    for name in ("migrations", "seeds"):
        shutil.copytree(source / name, root / name)
    monkeypatch.setattr(migrate_module, "_data_root", lambda: root)
    return root


@pytest.fixture
def release(package: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """다음 버전의 프로그램이 된다: 마이그레이션 파일을 더하고 버전과 테이블 목록을 맞춘다."""

    def apply(files: Mapping[str, str], *, tables: tuple[str, ...] = ()) -> None:
        for name, sql in files.items():
            (package / "migrations" / name).write_text(sql, encoding="utf-8")
        monkeypatch.setattr(migrate_module, "SCHEMA_VERSION", SCHEMA_VERSION + len(files))
        monkeypatch.setattr(migrate_module, "EXPECTED_TABLES", EXPECTED_TABLES + tables)

    return apply


# --------------------------------------------------------------------------- 생성과 재실행


def test_fresh_migrate_creates_wal_ledger(settings: TraderSettings) -> None:
    report = run(settings)

    ledger = settings.ledger_path
    assert report == MigrateReport(
        profile="sim-live",
        ledger_path=ledger,
        created=True,
        version_before=0,
        version_after=SCHEMA_VERSION,
        applied=(1,),
        pre_backup=None,
        seeded={
            "market_calendar_years": 2,
            "market_days": 730,
            "fee_schedules": 9,
            "tax_schedules": 18,
        },
    )
    # 곁 파일(-wal, -shm) 없이 주 파일 하나로 끝난다. testkit이 이 파일만 복사한다.
    assert names_in(settings.profile_dir) == [
        "backups",
        "conformance",
        "ledger.sqlite3",
        "reports",
    ]
    assert settings.conformance_dir.stat().st_mode & 0o777 == 0o700  # 갈무리한 원문이 담긴다
    assert query(ledger, "PRAGMA journal_mode") == [("wal",)]
    assert query(ledger, "PRAGMA user_version") == [(SCHEMA_VERSION,)]
    assert query(ledger, "PRAGMA integrity_check") == [("ok",)]
    assert query(ledger, "SELECT * FROM schema_migrations") == [
        (1, "initial", load_migrations()[0].checksum, NOW_TEXT)
    ]


def test_meta_identifies_the_ledger(tmp_path: Path) -> None:
    first, second = settings_for(tmp_path / "a"), settings_for(tmp_path / "b")
    run(first)
    run(second)

    meta = meta_of(first.ledger_path)
    assert set(meta) == {"profile", "ledger_id", "stream_epoch"}  # account는 trader가 쓴다
    assert meta["profile"] == "sim-live"
    assert re.fullmatch(r"[0-9a-f]{32}", str(meta["ledger_id"]))
    assert re.fullmatch(r"[0-9a-f]{8}", str(meta["stream_epoch"]))
    assert meta_of(second.ledger_path)["ledger_id"] != meta["ledger_id"]


def test_migrate_twice_is_noop(settings: TraderSettings) -> None:
    run(settings)
    before = settings.ledger_path.read_bytes()

    report = run(settings, StubWall(NOW + timedelta(days=3)))

    assert (report.created, report.version_before, report.applied) == (False, SCHEMA_VERSION, ())
    assert report.seeded == NO_SEEDS
    assert report.pre_backup is None
    assert settings.ledger_path.read_bytes() == before  # 스키마도 시드도 meta도 그대로다
    assert names_in(settings.backups_dir) == []


def test_restored_copy_returns_to_wal(settings: TraderSettings) -> None:
    """복원이 놓아 준 사본은 DELETE 저널이다(8.4절). migrate가 WAL로 되돌린다."""
    run(settings)
    meta = meta_of(settings.ledger_path)
    alter(settings.ledger_path, "PRAGMA journal_mode=DELETE")

    run(settings)

    assert query(settings.ledger_path, "PRAGMA journal_mode") == [("wal",)]
    assert meta_of(settings.ledger_path) == meta


def test_interrupted_creation_is_completed(
    settings: TraderSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """시드를 싣기 전에 죽은 원장도 다시 부르면 완성된다. 신원은 처음 것을 지킨다."""

    def die(conn: sqlite3.Connection, *, now_text: str) -> Mapping[str, int]:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(migrate_module, "load_seeds", die)
        with pytest.raises(KeyboardInterrupt):
            run(settings)
    ledger_id = meta_of(settings.ledger_path)["ledger_id"]
    assert query(settings.ledger_path, "SELECT count(*) FROM market_days") == [(0,)]

    report = run(settings)

    assert (report.created, report.applied) == (False, ())
    assert report.seeded["market_days"] == 730
    assert meta_of(settings.ledger_path)["ledger_id"] == ledger_id


def test_ledger_without_an_owner_is_claimed(settings: TraderSettings) -> None:
    """스키마만 커밋하고 죽으면 프로필 기록이 없다. 남의 원장으로 읽으면 영영 열리지 않는다."""

    class DyingIds(SystemIdFactory):
        def token_hex(self, nbytes: int) -> str:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        migrate(settings, wall=StubWall(), ids=DyingIds())
    assert query(settings.ledger_path, "PRAGMA user_version") == [(SCHEMA_VERSION,)]
    assert meta_of(settings.ledger_path) == {}  # 셋을 한꺼번에 넣거나 하나도 넣지 않는다

    assert run(settings).seeded["market_days"] == 730
    assert meta_of(settings.ledger_path)["profile"] == "sim-live"


def test_reference_rows_are_written_under_the_ledger_rules(
    settings: TraderSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """마이그레이션 때문에 끈 외래 키를 다시 켜고, 쓰기 잠금을 쥔 뒤에 시드를 쓴다."""
    seen: dict[str, object] = {}

    def spy(conn: sqlite3.Connection, *, now_text: str) -> Mapping[str, int]:
        for name in ("foreign_keys", "synchronous", "busy_timeout"):
            (seen[name],) = conn.execute(f"PRAGMA {name}").fetchone()
        with (
            closing(
                sqlite3.connect(settings.ledger_path, timeout=0, isolation_level=None)
            ) as other,
            pytest.raises(sqlite3.OperationalError, match="locked"),
        ):
            other.execute("BEGIN IMMEDIATE")
        return load_seeds(conn, now_text=now_text)

    monkeypatch.setattr(migrate_module, "load_seeds", spy)
    run(settings)

    assert seen == {"foreign_keys": 1, "synchronous": 2, "busy_timeout": 5000}  # 2 = FULL


# --------------------------------------------------------------------------- 거부(파일은 그대로)


@pytest.mark.parametrize(
    ("damage", "found", "reason"),
    [
        (f"PRAGMA user_version = {SCHEMA_VERSION + 1}", SCHEMA_VERSION + 1, "모르는 버전"),
        ("PRAGMA user_version = -1", -1, "모르는 버전"),
        ("UPDATE schema_migrations SET checksum = substr(checksum || '0', 2)", 1, "적용 기록"),
        ("DELETE FROM schema_migrations", 1, "적용 기록"),
        ("UPDATE schema_migrations SET version = 2", 1, "적용 기록"),
        ("DROP TABLE conformance_findings", 1, "conformance_findings"),
        ("CREATE TABLE stray (id INTEGER PRIMARY KEY) STRICT", 1, "stray"),
        ("PRAGMA user_version = 0", None, "버전 기록 없이"),
        ("DROP TABLE schema_migrations", None, "적용 기록"),
    ],
)
def test_newer_or_tampered_ledger_refused(
    settings: TraderSettings, damage: str, found: int | None, reason: str
) -> None:
    run(settings)
    alter(settings.ledger_path, "PRAGMA journal_mode=DELETE", damage)
    before = settings.ledger_path.read_bytes()

    with pytest.raises(SchemaMismatchError, match=reason) as caught:
        run(settings)

    assert (caught.value.expected, caught.value.found) == (SCHEMA_VERSION, found)
    assert settings.ledger_path.read_bytes() == before
    assert names_in(settings.backups_dir) == []


def test_tampered_older_ledger_refused_before_backup(
    settings: TraderSettings, release: Callable[..., None]
) -> None:
    run(settings)
    alter(settings.ledger_path, f"UPDATE schema_migrations SET checksum = '{'0' * 64}'")
    before = settings.ledger_path.read_bytes()
    release({"0002_add_notes.sql": VALID}, tables=("notes",))

    with pytest.raises(SchemaMismatchError, match="적용 기록"):
        run(settings)

    assert settings.ledger_path.read_bytes() == before
    assert names_in(settings.backups_dir) == []


def test_other_profile_refused(tmp_path: Path, settings: TraderSettings) -> None:
    """잘못 복사한 원장. 실거래 원장에 종이 매매 프로필이 붙는 것과 같은 사고다."""
    run(settings)
    paper = settings_for(tmp_path, TRADING_MODE="paper")
    paper.profile_dir.mkdir()
    shutil.copy(settings.ledger_path, paper.ledger_path)
    before = paper.ledger_path.read_bytes()

    with pytest.raises(ConfigError, match=r"sim-live.*sim-paper"):
        run(paper)

    assert paper.ledger_path.read_bytes() == before


@pytest.mark.parametrize(
    ("last_commit", "error"),
    [
        (f"PRAGMA user_version = {SCHEMA_VERSION + 1}", SchemaMismatchError),
        ("UPDATE schema_migrations SET checksum = upper(checksum)", SchemaMismatchError),
        ("UPDATE kv SET value_json = '\"mock-live\"' WHERE key = 'profile'", ConfigError),
    ],
    ids=["더 새 원장", "바뀐 체크섬", "다른 프로필"],
)
def test_refusal_keeps_what_a_crash_left(
    settings: TraderSettings, last_commit: str, error: type[Exception]
) -> None:
    """마지막 연결이 닫힐 때 SQLite는 남은 `-wal`을 주 파일에 합치고 지운다. 그것도 막는다."""
    run(settings)
    leave_wal(settings.ledger_path, last_commit)
    before = ledger_files(settings.ledger_path)
    assert len(before) == 2

    with pytest.raises(error):
        run(settings)

    assert ledger_files(settings.ledger_path) == before


def test_refusal_leaves_no_new_files(settings: TraderSettings) -> None:
    run(settings)
    alter(settings.ledger_path, f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    before = names_in(settings.profile_dir)

    with pytest.raises(SchemaMismatchError):
        run(settings)

    assert names_in(settings.profile_dir) == before


def test_own_ledger_is_tidied_after_a_crash(settings: TraderSettings) -> None:
    run(settings)
    before = names_in(settings.profile_dir)
    leave_wal(settings.ledger_path, "DELETE FROM tax_schedules")

    assert run(settings).seeded["tax_schedules"] == 18

    assert names_in(settings.profile_dir) == before  # 남은 `-wal`을 합치고 주 파일 하나로 끝난다


def test_file_that_is_not_a_ledger_is_refused(settings: TraderSettings) -> None:
    settings.profile_dir.mkdir(parents=True)
    settings.ledger_path.write_bytes(b"not a database\n" * 200)
    before = settings.ledger_path.read_bytes()

    with pytest.raises(LedgerUnavailableError, match="SQLITE_NOTADB"):
        run(settings)

    assert settings.ledger_path.read_bytes() == before


def test_unusable_data_directory_names_the_cause(tmp_path: Path, settings: TraderSettings) -> None:
    (tmp_path / "data").write_text("디렉터리가 아니다", encoding="utf-8")

    with pytest.raises(LedgerUnavailableError, match="NotADirectoryError"):
        run(settings)


# --------------------------------------------------------------------------- 다른 연결과의 경합


@contextmanager
def write_lock(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        yield other


@pytest.mark.parametrize("journal", ["WAL", "DELETE"])
def test_locked_ledger_is_unavailable(tmp_path: Path, journal: str) -> None:
    """DELETE는 WAL 전환에서, WAL은 그 뒤의 쓰기에서 걸린다. 멈춘 시계로도 되풀이가 끝난다."""
    settings = settings_for(tmp_path, SQLITE_BUSY_TIMEOUT_MS="0")
    run(settings)
    alter(settings.ledger_path, f"PRAGMA journal_mode={journal}")

    with (
        write_lock(settings.ledger_path),
        pytest.raises(LedgerUnavailableError, match="SQLITE_BUSY"),
    ):
        run(settings)


def test_upgrade_of_a_locked_ledger_can_be_retried(
    tmp_path: Path, release: Callable[..., None]
) -> None:
    settings = settings_for(tmp_path, SQLITE_BUSY_TIMEOUT_MS="0")
    run(settings)
    release({"0002_add_notes.sql": VALID}, tables=("notes",))

    with (
        write_lock(settings.ledger_path),
        pytest.raises(LedgerUnavailableError, match="SQLITE_BUSY"),
    ):
        run(settings)

    assert query(settings.ledger_path, "PRAGMA user_version") == [(1,)]
    assert run(settings).applied == (2,)


def test_wal_switch_resumes_when_the_lock_is_released(tmp_path: Path) -> None:
    settings = settings_for(tmp_path, SQLITE_BUSY_TIMEOUT_MS="0")
    run(settings)
    alter(settings.ledger_path, "PRAGMA journal_mode=DELETE")

    with write_lock(settings.ledger_path) as other:

        def release_on_third(call: int) -> float:
            if call == 3:
                other.execute("ROLLBACK")
            return 0.0

        wall = StubWall(on_wait=release_on_third)
        run(settings, wall)

    assert wall.calls == 3
    assert query(settings.ledger_path, "PRAGMA journal_mode") == [("wal",)]


def test_wal_switch_gives_up_at_the_deadline(tmp_path: Path) -> None:
    """읽는 연결이 버티면 시도마다 busy_timeout을 다 쓴다. 전체 대기도 그 시간으로 묶는다."""
    settings = settings_for(tmp_path, SQLITE_BUSY_TIMEOUT_MS="0")
    run(settings)
    alter(settings.ledger_path, "PRAGMA journal_mode=DELETE")
    wall = StubWall(on_wait=lambda call: float(call))  # 시도마다 1초씩 간다

    with (
        write_lock(settings.ledger_path),
        pytest.raises(LedgerUnavailableError, match="SQLITE_BUSY"),
    ):
        run(settings, wall)

    assert wall.calls == 2  # 시작할 때 한 번, 첫 실패 뒤 한 번


def test_wal_switch_waits_for_a_writer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """상대가 쓰는 중이면 PRAGMA는 `busy_timeout`을 무시하고 바로 실패한다. 되풀이만 하면 50번이
    1 ms 안에 끝나므로, 쓰기 잠금을 청해 SQLite가 기다리게 한다. 그 사이에 상대가 끝나는 경우다."""
    settings = settings_for(tmp_path)
    run(settings)
    alter(settings.ledger_path, "PRAGMA journal_mode=DELETE")

    with write_lock(settings.ledger_path) as other:

        class Waiting(sqlite3.Connection):
            def execute(self, sql: str, *parameters: Any) -> sqlite3.Cursor:
                if sql == "BEGIN IMMEDIATE" and other.in_transaction:
                    other.execute("ROLLBACK")
                return super().execute(sql, *parameters)

        monkeypatch.setattr(sqlite3, "connect", partial(sqlite3.connect, factory=Waiting))
        wall = StubWall()
        run(settings, wall)

    assert wall.calls == 2  # 시작할 때 한 번, 첫 실패 뒤 한 번. 두 번째 시도에서 바뀐다
    assert query(settings.ledger_path, "PRAGMA journal_mode") == [("wal",)]


def test_file_system_without_wal_is_refused(
    settings: TraderSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """네트워크 드라이브처럼 공유 메모리가 없는 곳에서는 SQLite가 오류 없이 다른 저널로 남는다."""
    connect = sqlite3.connect

    def without_shared_memory(path: Path, **options: Any) -> sqlite3.Connection:
        return connect(f"file:{path}?vfs=unix-dotfile", uri=True, **options)

    monkeypatch.setattr(sqlite3, "connect", without_shared_memory)

    with pytest.raises(LedgerUnavailableError, match="journal_mode=delete"):
        run(settings)

    assert settings.ledger_path.stat().st_size == 0  # 스키마를 만들기 전에 멈춘다


def test_reader_does_not_block_migrate(tmp_path: Path, release: Callable[..., None]) -> None:
    """api가 읽는 동안에도 올릴 수 있다. 읽던 쪽은 자기 스냅샷을 계속 본다."""
    settings = settings_for(tmp_path, SQLITE_BUSY_TIMEOUT_MS="0")
    run(settings)
    release({"0002_add_notes.sql": VALID}, tables=("notes",))

    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as reader:
        reader.execute("BEGIN")
        assert reader.execute("PRAGMA user_version").fetchone() == (1,)
        assert run(settings).applied == (2,)
        assert reader.execute("PRAGMA user_version").fetchone() == (1,)
        reader.execute("ROLLBACK")

    assert query(settings.ledger_path, "PRAGMA user_version") == [(2,)]


def test_main_file_is_complete_while_others_stay_connected(settings: TraderSettings) -> None:
    """다른 연결이 남아 있으면 닫을 때의 자동 정리가 없다. 그래도 `-wal`을 비우고 돌아온다."""
    run(settings)
    alter(settings.ledger_path, "DELETE FROM tax_schedules")

    with closing(sqlite3.connect(settings.ledger_path)) as idle:
        assert idle.execute("SELECT count(*) FROM tax_schedules").fetchone() == (0,)
        assert run(settings).seeded["tax_schedules"] == 18
        assert settings.ledger_path.with_name("ledger.sqlite3-wal").stat().st_size == 0


# --------------------------------------------------------------------------- 업그레이드


def test_upgrade_applies_pending_files_in_order(
    settings: TraderSettings, release: Callable[..., None]
) -> None:
    run(settings)
    meta = meta_of(settings.ledger_path)
    old_schema = schema_of(settings.ledger_path)
    release(
        {
            "0002_add_notes.sql": (
                f"-- 표 추가; COMMIT 아님\n{VALID}\nCREATE INDEX ix_notes ON notes (body);"
            ),
            "0003_fill_notes.sql": (
                "INSERT INTO notes (id, body) VALUES (1, 'a;b -- c /* d */');\n"
                "ALTER TABLE notes ADD COLUMN tag TEXT; /* 끝; */"
            ),
        },
        tables=("notes",),
    )

    report = run(settings, StubWall(datetime(2027, 1, 4, 0, 15, 30, tzinfo=UTC)))

    assert (report.created, report.version_before, report.version_after) == (False, 1, 3)
    assert report.applied == (2, 3)
    ledger = settings.ledger_path
    assert query(ledger, "SELECT id, body, tag FROM notes") == [(1, "a;b -- c /* d */", None)]
    assert query(ledger, "SELECT version, name, applied_at FROM schema_migrations") == [
        (1, "initial", NOW_TEXT),
        (2, "add_notes", "2027-01-04T00:15:30.000000Z"),
        (3, "fill_notes", "2027-01-04T00:15:30.000000Z"),
    ]
    assert meta_of(ledger) == meta

    # 되돌리는 길은 이 사본뿐이다(M4). 곁 파일 없는 온전한 이전 버전이어야 한다.
    backup = settings.backups_dir / "pre-migrate-v1-20270104T001530Z.sqlite3"
    assert report.pre_backup == backup
    assert names_in(settings.backups_dir) == [backup.name]
    assert query(backup, "PRAGMA journal_mode") == [("delete",)]
    assert query(backup, "PRAGMA integrity_check") == [("ok",)]
    assert schema_of(backup) == old_schema
    assert meta_of(backup) == meta


def test_upgrade_can_rebuild_a_referenced_table(
    settings: TraderSettings, release: Callable[..., None]
) -> None:
    """표 다시 만들기(M5). 외래 키가 켜져 있으면 730개의 날짜 행이 `DROP`을 막는다."""
    run(settings)
    columns = "year, status, source, verified_on, updated_at"
    release(
        {
            "0002_rebuild_years.sql": f"""
CREATE TABLE years_new (year INTEGER PRIMARY KEY, status TEXT NOT NULL, source TEXT NOT NULL,
  verified_on TEXT, updated_at TEXT NOT NULL, reviewed_by TEXT) STRICT;
INSERT INTO years_new ({columns}) SELECT {columns} FROM market_calendar_years;
DROP TABLE market_calendar_years;
ALTER TABLE years_new RENAME TO market_calendar_years;
"""
        }
    )

    assert run(settings).seeded == NO_SEEDS
    ledger = settings.ledger_path
    assert query(ledger, "SELECT year, reviewed_by FROM market_calendar_years") == [
        (2026, None),
        (2027, None),
    ]
    assert query(ledger, "SELECT count(*) FROM market_days") == [(730,)]
    assert query(ledger, "PRAGMA foreign_key_check") == []


@pytest.mark.parametrize(
    ("second_file", "reason"),
    [
        (f"{VALID}\nINSERT INTO nowhere (id) VALUES (1);", "SQLITE_ERROR"),
        (f"{VALID}\nINSERT INTO notes (id, body) VALUES (1, NULL);", "SQLITE_CONSTRAINT_NOTNULL"),
        (
            "CREATE TABLE notes (id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders (id))"
            " STRICT;\nINSERT INTO notes (id, order_id) VALUES (1, 999);",
            "외래 키",
        ),
    ],
    ids=["없는 테이블", "제약 위반", "고아 행"],
)
def test_failed_file_rolls_back_and_keeps_pre_backup(
    settings: TraderSettings, release: Callable[..., None], second_file: str, reason: str
) -> None:
    run(settings)
    before = settings.ledger_path.read_bytes()
    release({"0002_broken.sql": second_file}, tables=("notes",))

    with pytest.raises(StorageError, match=rf"0002_broken.*{reason}") as caught:
        run(settings)

    assert not isinstance(caught.value, LedgerUnavailableError)  # 다시 시도해도 같은 결과다
    assert settings.ledger_path.read_bytes() == before
    (name,) = names_in(settings.backups_dir)
    assert name.startswith("pre-migrate-v1-")
    assert query(settings.backups_dir / name, "PRAGMA integrity_check") == [("ok",)]
    assert query(settings.backups_dir / name, "PRAGMA user_version") == [(1,)]


def test_earlier_files_stay_applied_when_a_later_one_fails(
    settings: TraderSettings, release: Callable[..., None]
) -> None:
    run(settings)
    release(
        {"0002_add_notes.sql": VALID, "0003_broken.sql": "INSERT INTO nowhere VALUES (1);"},
        tables=("notes",),
    )

    with pytest.raises(StorageError, match="0003_broken"):
        run(settings)

    assert query(settings.ledger_path, "PRAGMA user_version") == [(2,)]
    versions = query(settings.ledger_path, "SELECT version FROM schema_migrations")
    assert versions == [(1,), (2,)]


def test_release_with_a_stale_table_list_is_caught(
    settings: TraderSettings, release: Callable[..., None]
) -> None:
    """스키마 변경 묶음(M6)에서 `EXPECTED_TABLES`를 빠뜨린 릴리스."""
    run(settings)
    release({"0002_add_notes.sql": VALID})

    with pytest.raises(SchemaMismatchError, match="notes"):
        run(settings)


def test_no_backup_no_migration(
    settings: TraderSettings, release: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    run(settings)
    before = settings.ledger_path.read_bytes()
    release({"0002_add_notes.sql": VALID}, tables=("notes",))

    def full_disk(source: object, target: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", full_disk)
    with pytest.raises(StorageError, match="백업에 실패"):
        run(settings)

    assert settings.ledger_path.read_bytes() == before
    assert names_in(settings.backups_dir) == []  # 반쪽 파일을 남기지 않는다


def test_damaged_ledger_is_not_migrated(
    settings: TraderSettings, release: Callable[..., None]
) -> None:
    run(settings)
    ((root, page_size),) = query(
        settings.ledger_path,
        "SELECT rootpage, page_size FROM sqlite_master, pragma_page_size"
        " WHERE name = 'ix_orders_day'",
    )
    assert isinstance(root, int)
    assert isinstance(page_size, int)
    with settings.ledger_path.open("r+b") as ledger:
        ledger.seek((root - 1) * page_size)
        ledger.write(b"\xff" * 64)
    release({"0002_add_notes.sql": VALID}, tables=("notes",))

    with pytest.raises(StorageError, match="백업"):
        run(settings)

    assert query(settings.ledger_path, "PRAGMA user_version") == [(1,)]
    assert names_in(settings.backups_dir) == []


# --------------------------------------------------------------------------- 파일 규칙


def write_only(package: Path, files: Mapping[str, str]) -> None:
    """`migrations/`를 이 파일들만으로 바꾼다."""
    directory = package / "migrations"
    shutil.rmtree(directory)
    directory.mkdir()
    for name, sql in files.items():
        (directory / name).write_bytes(sql.encode())


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        ([], "번호"),
        (["0002_a.sql"], "번호"),
        (["0001_a.sql", "0003_b.sql"], "번호"),
        (["0001_a.sql", "0001_b.sql"], "번호"),
        (["0001_Initial.sql"], "이름"),
        (["1_initial.sql"], "이름"),
        (["0001-initial.sql"], "이름"),
        (["0001_.sql"], "이름"),
        (["0001_a.sql", "notes.sql"], "이름"),
    ],
)
def test_load_migrations_rules(package: Path, names: list[str], reason: str) -> None:
    write_only(package, dict.fromkeys(names, VALID))

    with pytest.raises(ContractError, match=reason):
        load_migrations()


@pytest.mark.parametrize(
    "body",
    [
        "BEGIN;",
        "commit;",
        "/* 주석 */ Rollback;",
        "VACUUM;",
        "PRAGMA user_version = 9;",
        "ATTACH 'other.sqlite3' AS other;",
        "DETACH other;",
        "END;",
        "SAVEPOINT s;",
        "RELEASE s;",
        "CREATE VIEW v AS SELECT id FROM notes;",
        "CREATE TRIGGER t AFTER INSERT ON notes BEGIN SELECT 1; END;",
        "CREATE TEMP TABLE t (id INTEGER);",
        "DELETE FROM kv;",
        "SELECT 1;",
        # 제약을 어기는 순간 SQLite가 바깥 트랜잭션 전체를 되돌린다.
        "CREATE TABLE t (id INTEGER PRIMARY KEY ON CONFLICT ROLLBACK) STRICT;",
        "UPDATE OR ROLLBACK notes SET body = '';",
        ";",
        "CREATE TABLE unfinished (id INTEGER)",
        "INSERT INTO notes (id, body) VALUES (1, 'unfinished;",
    ],
)
def test_statements_outside_the_rules_are_refused(package: Path, body: str) -> None:
    write_only(package, {"0001_a.sql": f"{VALID}\n{body}\n"})

    with pytest.raises(ContractError, match=r"0001_a\.sql"):
        load_migrations()


@pytest.mark.parametrize("body", ["", "\n\n", "-- 주석뿐이다;\n"])
def test_file_without_statements_is_refused(package: Path, body: str) -> None:
    write_only(package, {"0001_a.sql": body})

    with pytest.raises(ContractError, match="문장이 없다"):
        load_migrations()


def test_checksum_ignores_line_endings(package: Path) -> None:
    """Windows 체크아웃의 CRLF가 이미 적용된 원장을 거부하게 만들면 안 된다."""
    sql = f"-- 첫 줄\n{VALID}\n"
    write_only(package, {"0001_a.sql": sql, "README.md": "# 읽지 않는 파일"})
    unix = load_migrations()
    write_only(package, {"0001_a.sql": sql.replace("\n", "\r\n")})

    assert load_migrations() == unix
    assert unix[0].checksum == hashlib.sha256(sql.encode()).hexdigest()
    assert (unix[0].version, unix[0].name, unix[0].sql) == (1, "a", sql)


def test_unreadable_file_is_refused(package: Path) -> None:
    (package / "migrations" / "0001_initial.sql").write_bytes(b"\xff\xfe")

    with pytest.raises(ContractError, match=r"0001_initial\.sql"):
        load_migrations()


def test_package_without_migrations_is_a_program_error(
    settings: TraderSettings, package: Path
) -> None:
    """설치본에 `.sql`이 빠진 경우. 원장 탓으로 말하면 운영자가 엉뚱한 곳을 고친다."""
    run(settings)
    shutil.rmtree(package / "migrations")

    with pytest.raises(ContractError, match="migrations"):
        load_migrations()
    with pytest.raises(ContractError, match="migrations"):
        run(settings)
    with pytest.raises(ContractError, match="migrations"):  # `Database.open`이 부르는 길
        verify_schema(user_version=SCHEMA_VERSION, applied=[], tables=EXPECTED_TABLES)


def test_schema_version_must_match_the_last_file(
    settings: TraderSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(migrate_module, "SCHEMA_VERSION", SCHEMA_VERSION + 1)

    with pytest.raises(ContractError, match="SCHEMA_VERSION"):
        run(settings)

    assert not settings.ledger_path.exists()


# --------------------------------------------------------------------------- 검증 함수


def test_verify_schema_accepts_only_this_program() -> None:
    applied = [(file.version, file.checksum) for file in load_migrations()]
    good = {"user_version": SCHEMA_VERSION, "applied": applied, "tables": EXPECTED_TABLES}
    verify_schema(**good)
    verify_schema(**{**good, "tables": set(EXPECTED_TABLES)})

    missing = set(EXPECTED_TABLES) - {"orders"}
    for change, found in (
        ({"user_version": 0}, 0),
        ({"user_version": SCHEMA_VERSION + 1}, SCHEMA_VERSION + 1),
        ({"applied": []}, SCHEMA_VERSION),
        ({"applied": [(1, "0" * 64)]}, SCHEMA_VERSION),
        ({"applied": [*applied, (SCHEMA_VERSION + 1, "0" * 64)]}, SCHEMA_VERSION),
        ({"tables": missing}, SCHEMA_VERSION),
        ({"tables": {*EXPECTED_TABLES, "stray"}}, SCHEMA_VERSION),
        ({"tables": set(EXPECTED_TABLES) - {"schema_migrations"}}, None),
    ):
        with pytest.raises(SchemaMismatchError) as caught:
            verify_schema(**{**good, **change})
        assert caught.value.found == found, change


def test_verify_schema_ignores_the_order_of_the_records(release: Callable[..., None]) -> None:
    """부르는 쪽(`Database.open`)이 정렬 없이 읽어 온다."""
    release({"0002_add_notes.sql": VALID}, tables=("notes",))
    applied = [(file.version, file.checksum) for file in load_migrations()]

    verify_schema(user_version=2, applied=applied[::-1], tables={"notes", *EXPECTED_TABLES})
    with pytest.raises(SchemaMismatchError):
        verify_schema(user_version=2, applied=applied[:1], tables=(*EXPECTED_TABLES, "notes"))


def test_assert_schema_reads_the_connection(settings: TraderSettings) -> None:
    run(settings)
    with closing(sqlite3.connect(settings.ledger_path)) as conn:
        assert_schema(conn)
    # 닫힌 연결을 넘긴 것은 코드의 잘못이다
    with pytest.raises(ContractError, match="ProgrammingError"):
        assert_schema(conn)
    with (
        closing(sqlite3.connect(":memory:")) as empty,
        pytest.raises(SchemaMismatchError) as caught,
    ):
        assert_schema(empty)
    assert caught.value.found is None

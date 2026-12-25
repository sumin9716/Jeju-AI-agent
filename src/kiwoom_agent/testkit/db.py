"""테스트 원장과 설정을 만드는 유일한 자리(testing.md 5.4절).

원장 스키마와 `Database`의 생성 방법이 바뀌어도 고칠 곳이 여기 하나이게 한다. 저장소와 가상 시간
모듈은 함수 안에서만 import한다: 그쪽이 깨져도 설정만 쓰는 테스트는 돈다.
"""

import re
import shutil
import sqlite3
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager, closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

from kiwoom_agent.core.clock import Clock, SystemClock, WallClock
from kiwoom_agent.core.enums import KiwoomEnv, ProcessKind, TradingMode
from kiwoom_agent.core.ids import IdFactory, profile_name
from kiwoom_agent.core.ports_repos import DatabasePort
from kiwoom_agent.core.settings import (
    ApiSettings,
    CommonSettings,
    TraderSettings,
    is_setting_like,
    setting_aliases,
)
from kiwoom_agent.testkit.dates import D0, kst
from kiwoom_agent.testkit.guards import CANARY
from kiwoom_agent.testkit.ids import SeqIdFactory

if TYPE_CHECKING:
    from kiwoom_agent.storage.db import Database

_TEMPLATE_PROFILE: Final = profile_name(KiwoomEnv.SIM, TradingMode.LIVE)
_CANARY_NAMES: Final = ("KIWOOM_MOCK_APP_KEY", "KIWOOM_MOCK_APP_SECRET", "ANTHROPIC_API_KEY")
_QUERY: Final = re.compile(r"\s*(SELECT|WITH)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class LedgerFiles:
    """마이그레이션이 끝난 원장 하나의 위치."""

    data_dir: Path
    state_dir: Path
    profile: str
    ledger_path: Path
    checkpoint_path: Path


class _FrozenWall:
    """멈춘 벽시계. 시드 행의 시각이 실행마다 같아진다."""

    def wall_now(self) -> datetime:
        return kst(D0, "00:00")

    def wall_monotonic(self) -> float:
        return 0.0


# --------------------------------------------------------------------------- 설정


def base_settings_map(root: Path, **overrides: object) -> dict[str, object]:
    """`root` 아래만 쓰는 `sim`·`live` 설정 값(비밀은 카나리) 위에 `overrides`를 덮는다.

    자식 프로세스에게는 이것이 환경의 전부다(testing.md 8.2절). 그래서 env 파일도 끈다. 켜 두면
    자식이 작업 디렉터리의 `.env`에서 개발자의 실제 비밀을 읽는다.

    이름은 대소문자를 가리지 않고 별칭도 받는다. 같은 설정이면 기본값이 빠진다: 정식 이름과 별칭이
    함께 남으면 설정 모델이 충돌로 거부한다. `None`은 그 설정을 뺀다. 남겨 두면 환경 변수로 옮길 때
    "None"이라는 글자가 값이 된다.

    Raises:
        ValueError: 원장이나 상태 파일의 자리가 `root` 밖이다.
        TypeError: 설정 이름이 아니다. 설정 모델은 이런 키를 조용히 버리므로 여기서 막는다.
    """
    aliases = setting_aliases()
    given = {name.upper(): value for name, value in overrides.items()}
    strangers = [name for name in given if not is_setting_like(name) and name not in aliases]
    if strangers:
        raise TypeError(f"설정 이름이 아니다: {', '.join(strangers)}")

    replaced = {aliases.get(name, name) for name in given}
    base: dict[str, object] = {
        "APP_DOTENV": "false",
        "KIWOOM_ENV": KiwoomEnv.SIM.value,
        "TRADING_MODE": TradingMode.LIVE.value,
        "DATA_DIR": root / "data",
        "STATE_DIR": root / "state",
        **{name: CANARY[name] for name in _CANARY_NAMES},
    }
    values = {name: base[name] for name in base if aliases.get(name, name) not in replaced}
    values |= {name: value for name, value in given.items() if value is not None}

    # 비우면 작업 디렉터리의 ./data 같은 코드 기본값으로 돌아가므로 앞의 둘은 비울 수도 없다.
    _require_inside(root, "DATA_DIR", values.get("DATA_DIR"))
    _require_inside(root, "STATE_DIR", values.get("STATE_DIR"))
    if token_cache := values.get("KIWOOM_TOKEN_CACHE_PATH"):
        _require_inside(root, "KIWOOM_TOKEN_CACHE_PATH", token_cache)
    return values


def _require_inside(root: Path, name: str, value: object) -> None:
    if not value or not Path(str(value)).resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{name}: 테스트가 쓰는 경로는 {root} 아래여야 한다")


def trader_settings(root: Path, **overrides: object) -> TraderSettings:
    """`base_settings_map`으로 만든 trader 설정. 프로세스 환경과 env 파일을 읽지 않는다."""
    return TraderSettings.from_mapping(base_settings_map(root, **overrides))


def api_settings(root: Path, **overrides: object) -> ApiSettings:
    """`base_settings_map`에 대시보드 세션 비밀(카나리)을 더한 api 설정."""
    secret = {"DASHBOARD_SESSION_SECRET": CANARY["DASHBOARD_SESSION_SECRET"]}
    return ApiSettings.from_mapping(base_settings_map(root, **(secret | overrides)))


# --------------------------------------------------------------------------- 원장 파일


def migrate_ledger(
    settings: CommonSettings, *, ids: IdFactory | None = None, wall: WallClock | None = None
) -> LedgerFiles:
    """`storage/migrate.py`를 부르는 testkit의 유일한 자리. 동기."""
    from kiwoom_agent.storage.migrate import migrate

    migrate(settings, wall=wall or _FrozenWall(), ids=ids or SeqIdFactory())
    return _files(settings)


def _files(settings: CommonSettings) -> LedgerFiles:
    # 상태 디렉터리는 trader만 아는 설정이다. 다른 모델이면 base_settings_map이 두는 자리로 본다.
    beside = settings.data_dir.parent / "state"
    return LedgerFiles(
        data_dir=settings.data_dir,
        state_dir=settings.state_dir if isinstance(settings, TraderSettings) else beside,
        profile=settings.profile,
        ledger_path=settings.ledger_path,
        checkpoint_path=settings.checkpoint_path,
    )


def template_ledger(cache_dir: Path) -> Path:
    """`sim-live` 원장을 한 번 만들어 둔 파일(`-wal`·`-shm` 없음)."""
    return migrate_ledger(trader_settings(cache_dir)).ledger_path


def _unmerged(ledger: Path) -> Path | None:
    """주 파일에 아직 합쳐지지 않은 쓰기가 든 `-wal`. 없거나 비었으면 None."""
    wal = ledger.with_name(f"{ledger.name}-wal")
    return wal if wal.exists() and wal.stat().st_size else None


def copy_ledger(template: Path, settings: CommonSettings) -> LedgerFiles:
    """템플릿을 `settings.ledger_path`로 복사한다. 프로필이 다르면 새로 마이그레이션한다.

    Raises:
        FileExistsError: 그 자리에 이미 원장이 있다. 주 파일이 지워지고 `-wal`만 남았어도 같다:
            그 안의 행이 새 원장에 섞인다.
        ValueError: 템플릿을 누가 열어 써서 주 파일만으로는 온전하지 않다.
    """
    files = _files(settings)
    leftover = files.ledger_path if files.ledger_path.exists() else _unmerged(files.ledger_path)
    if leftover is not None:
        raise FileExistsError(f"이미 원장이 있다: {leftover}")
    if settings.profile != _TEMPLATE_PROFILE:
        return migrate_ledger(settings)
    if (wal := _unmerged(template)) is not None:
        raise ValueError(f"템플릿에 아직 합쳐지지 않은 쓰기가 있다: {wal}")
    # migrate()가 만드는 디렉터리까지 있어야 새로 만든 원장과 같다.
    for directory in (settings.backups_dir, settings.reports_dir):
        directory.mkdir(parents=True, exist_ok=True)
    settings.conformance_dir.mkdir(mode=0o700, exist_ok=True)
    shutil.copyfile(template, files.ledger_path)
    return files


# --------------------------------------------------------------------------- 열기와 읽기


def open_database(
    settings: CommonSettings,
    clock: Clock,
    *,
    process: ProcessKind = ProcessKind.TRADER,
    wall: WallClock | None = None,
    connect: Callable[..., Any] | None = None,
) -> AbstractAsyncContextManager[DatabasePort]:
    """`storage/db.py`의 `Database`를 여는 유일한 자리. 나갈 때 닫는다."""
    from kiwoom_agent.storage.db import Database
    from kiwoom_agent.storage.guard import LedgerRole
    from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

    return _opened(
        Database(
            settings,
            role=LedgerRole(process.value),
            clock=clock,
            wall=wall or _wall_of(clock),
            connect=connect or tracked_connect,
        )
    )


@asynccontextmanager
async def _opened(db: "Database") -> AsyncIterator[DatabasePort]:
    await db.open()
    try:
        yield db
    finally:
        await db.close()


def _wall_of(clock: Clock) -> WallClock:
    # 가상 시계는 벽시계이기도 하다. 그것을 써야 `wall_now`가 든 행까지 실행마다 같다.
    if hasattr(clock, "wall_now") and hasattr(clock, "wall_monotonic"):
        return cast(WallClock, clock)
    return SystemClock()


def ledger_rows(
    ledger_path: Path, sql: str, params: Sequence[object] = ()
) -> list[dict[str, object]]:
    """커밋된 행만 보는 읽기 전용 `SELECT` 한 번. 동기.

    Raises:
        ValueError: 조회가 아니거나, 이름이 같은 열이 둘이라 한쪽이 사라진다.
    """
    if _QUERY.match(sql) is None:
        raise ValueError("SELECT나 WITH로 시작하는 조회만 할 수 있다")
    uri = f"{ledger_path.absolute().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.execute("PRAGMA query_only = ON")
        try:
            cursor = conn.execute(sql, params)
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_READONLY:
                raise
            raise ValueError("WITH로 시작해도 쓰는 문장은 돌리지 않는다") from exc
        names = [column[0] for column in cursor.description]
        if len(set(names)) != len(names):
            raise ValueError(f"이름이 같은 열이 있다. AS로 구별하라: {', '.join(names)}")
        return [dict(zip(names, row, strict=True)) for row in cursor]

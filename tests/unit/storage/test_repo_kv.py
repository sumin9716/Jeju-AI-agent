"""작은 상태 값, 런타임 설정, 거래 상태의 저장소(storage.md 7.2절, 10.3절)."""

import traceback
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.enums import StateReason, TradingState
from kiwoom_agent.core.errors import ContractError, StaleStateError
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.model import JsonPlain
from kiwoom_agent.core.models_ops import RuntimeSettingRow, TradingStateRecord
from kiwoom_agent.core.ports_repos import Tx
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage.db import Database
from kiwoom_agent.storage.guard import LedgerRole
from kiwoom_agent.storage.migrate import migrate
from kiwoom_agent.storage.repos.kv import SqliteKvRepo, SqliteTradingStateRepo
from kiwoom_agent.testkit.db import ledger_rows
from kiwoom_agent.testkit.virtual import VIRTUAL_DEFAULT_START, virtual
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.tracked_sqlite import tracked_connect

NOW = VIRTUAL_DEFAULT_START

# --------------------------------------------------------------------------- 도구


class _Wall:
    """업무 시계와 하루 어긋난 벽시계. 이 저장소가 적는 시각은 전부 업무 시각이어야 한다."""

    def wall_now(self) -> datetime:
        return NOW + timedelta(days=1)

    def wall_monotonic(self) -> float:
        return 0.0


@pytest.fixture
def settings(tmp_path: Path) -> TraderSettings:
    """갓 만든 원장을 가리키는 설정."""
    settings = TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data"})
    migrate(settings, wall=_Wall(), ids=SystemIdFactory())
    return settings


@asynccontextmanager
async def _ledger(settings: TraderSettings, clock: VirtualClock) -> AsyncIterator[Database]:
    """trader로 연 원장. 열 때 등록된 문장이 모두 스키마와 맞는지도 검사된다."""
    db = Database(
        settings, role=LedgerRole.TRADER, clock=clock, wall=_Wall(), connect=tracked_connect
    )
    await db.open()
    try:
        yield db
    finally:
        await db.close()


async def _put(db: Database, repo: SqliteKvRepo, key: str, value: JsonPlain) -> None:
    await db.write(lambda tx: repo.put(tx, "test", key, value))


async def _set(
    db: Database, repo: SqliteKvRepo, value: JsonPlain, expected_version: int | None = None
) -> RuntimeSettingRow:
    return await db.write(
        lambda tx: repo.set_runtime_setting(
            tx, "RISK_MAX_POSITIONS", value, "dashboard:kim", expected_version=expected_version
        )
    )


def _state(version: int, state: TradingState, *reasons: StateReason) -> TradingStateRecord:
    return TradingStateRecord(
        state=state,
        reasons=reasons,
        prev_state=TradingState.RUNNING if state is TradingState.HALTED else None,
        changed_at=NOW + timedelta(minutes=version),
        changed_by=f"system:test-{version}",
        version=version,
    )


async def _cas(db: Database, expected_version: int, record: TradingStateRecord) -> bool:
    repo = SqliteTradingStateRepo(db)
    return await db.write(lambda tx: repo.cas_update(tx, expected_version, record))


# --------------------------------------------------------------------------- kv


@virtual
async def test_put_get_delete_items(clock: VirtualClock, settings: TraderSettings) -> None:
    values: dict[str, JsonPlain] = {
        "flag": True,
        "list": [1, "둘", None, [False]],
        "map": {"나": {"깊이": None}, "가": 1},
        "text": 'O\'Reilly "인용" %_\\',
        "zero": 0,
    }
    async with _ledger(settings, clock) as db:
        repo = SqliteKvRepo(db)
        assert await repo.get("test", "flag") is None
        assert await repo.items("test") == {}

        for key in reversed(values):
            await _put(db, repo, key, values[key])
        await db.write(lambda tx: repo.put(tx, "other", "flag", "다른 이름공간"))

        assert {key: await repo.get("test", key) for key in values} == values
        assert await repo.get("test", "flag") is True  # 1이 아니다
        items = await repo.items("test")
        assert list(items.items()) == list(values.items())  # 키 오름차순
        with pytest.raises(TypeError):
            items["flag"] = False  # type: ignore[index]

        await clock.sleep(60)
        await _put(db, repo, "zero", 7)
        assert await repo.get("test", "zero") == 7

        assert await db.write(lambda tx: repo.delete(tx, "test", "flag")) is True
        assert await db.write(lambda tx: repo.delete(tx, "test", "flag")) is False
        assert await repo.get("test", "flag") is None
        assert await repo.get("other", "flag") == "다른 이름공간"

    stamps = ledger_rows(
        settings.ledger_path, "SELECT key, updated_at FROM kv WHERE namespace = 'test'"
    )
    assert {row["key"]: row["updated_at"] for row in stamps} == {
        "list": "2026-12-22T23:20:00.000000Z",
        "map": "2026-12-22T23:20:00.000000Z",
        "text": "2026-12-22T23:20:00.000000Z",
        "zero": "2026-12-22T23:21:00.000000Z",
    }


@virtual
async def test_null_is_not_a_value(clock: VirtualClock, settings: TraderSettings) -> None:
    async with _ledger(settings, clock) as db:
        repo = SqliteKvRepo(db)
        await _put(db, repo, "cursor", 5)
        with pytest.raises(ContractError, match="test/cursor"):
            await _put(db, repo, "cursor", None)
        assert await repo.get("test", "cursor") == 5


@virtual
@pytest.mark.parametrize(
    "value",
    [1.5, {"비율": [1, 2.0]}, {1: "가"}, {"표": {None: "가"}}],
    ids=["소수", "안쪽의 소수", "정수 키", "안쪽의 null 키"],
)
async def test_value_that_would_not_come_back_is_refused(
    clock: VirtualClock, settings: TraderSettings, value: Any
) -> None:
    """json은 소수를 받아 주고 문자열이 아닌 키를 문자열로 바꾼다. 둘 다 말없이 한다."""
    async with _ledger(settings, clock) as db:
        repo = SqliteKvRepo(db)
        with pytest.raises(ContractError, match="test/cursor") as refused:
            await _put(db, repo, "cursor", value)
        # pydantic의 문구에는 값이 들어 있다. 로그에 찍히는 예외의 사슬에 끼지 않아야 한다.
        assert "input_value" not in "".join(traceback.format_exception(refused.value))
        with pytest.raises(ContractError, match="RISK_MAX_POSITIONS"):
            await _set(db, repo, value)
        assert await repo.items("test") == {}
        assert await repo.runtime_settings() == ()


@virtual
async def test_reads_with_tx_see_uncommitted_writes(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    async with _ledger(settings, clock) as db:
        kv, trading = SqliteKvRepo(db), SqliteTradingStateRepo(db)

        async def fn(tx: Tx) -> None:
            await kv.put(tx, "test", "a", 1)
            row = await kv.set_runtime_setting(tx, "LOG_LEVEL", "DEBUG", "cli:kim")
            state = _state(1, TradingState.PAUSED, StateReason.FRESH_LEDGER)
            await trading.insert_initial(tx, state)

            assert await kv.get("test", "a", tx) == 1
            assert await kv.runtime_settings(tx) == (row,)
            assert await trading.load(tx) == state
            assert await kv.get("test", "a") is None
            assert await kv.runtime_settings() == ()
            assert await trading.load() is None

        await db.write(fn)
        assert await kv.get("test", "a") == 1


# --------------------------------------------------------------------------- runtime_settings


@virtual
async def test_runtime_setting_versions(clock: VirtualClock, settings: TraderSettings) -> None:
    async with _ledger(settings, clock) as db:
        repo = SqliteKvRepo(db)
        assert await repo.runtime_settings() == ()

        first = await _set(db, repo, 3, expected_version=0)
        assert first == RuntimeSettingRow(
            key="RISK_MAX_POSITIONS",
            value=3,
            version=1,
            updated_at=NOW,
            updated_by="dashboard:kim",
            command_id=None,
        )

        await clock.sleep(1)
        second = await db.write(
            lambda tx: repo.set_runtime_setting(
                tx, "RISK_MAX_POSITIONS", [1, {"b": 2}], "telegram:1", command_id=42
            )
        )
        assert second == RuntimeSettingRow(
            key="RISK_MAX_POSITIONS",
            value=[1, {"b": 2}],
            version=2,
            updated_at=NOW + timedelta(seconds=1),
            updated_by="telegram:1",
            command_id=42,
        )
        third = await _set(db, repo, None, expected_version=2)
        assert (third.value, third.version) == (None, 3)  # kv와 달리 null도 값이다

        other = await db.write(lambda tx: repo.set_runtime_setting(tx, "LOG_LEVEL", "INFO", "cli"))
        assert await repo.runtime_settings() == (other, third)  # 키 오름차순


@virtual
async def test_stale_runtime_setting_is_refused(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    async with _ledger(settings, clock) as db:
        repo = SqliteKvRepo(db)
        with pytest.raises(StaleStateError) as missing:
            await _set(db, repo, 3, expected_version=1)
        assert missing.value.current is None
        assert await repo.runtime_settings() == ()

        await _set(db, repo, 3)
        current = await _set(db, repo, 4)
        for expected_version in (0, 1, 3):
            with pytest.raises(StaleStateError) as stale:
                await _set(db, repo, 5, expected_version=expected_version)
            assert stale.value.current == current
        assert await repo.runtime_settings() == (current,)


# --------------------------------------------------------------------------- trading_state


@virtual
async def test_trading_state_insert_and_cas(clock: VirtualClock, settings: TraderSettings) -> None:
    initial = _state(1, TradingState.PAUSED, StateReason.FRESH_LEDGER, StateReason.OPERATOR)
    running = _state(2, TradingState.RUNNING)
    halted = _state(3, TradingState.HALTED, StateReason.DAILY_LOSS)
    paused = _state(4, TradingState.PAUSED, StateReason.OPERATOR)
    async with _ledger(settings, clock) as db:
        repo = SqliteTradingStateRepo(db)
        assert await repo.load() is None  # 마이그레이션은 이 행을 만들지 않는다
        assert await _cas(db, 1, running) is False

        assert await db.write(lambda tx: repo.insert_initial(tx, initial)) is True
        assert await repo.load() == initial
        again = _state(1, TradingState.RUNNING)
        assert await db.write(lambda tx: repo.insert_initial(tx, again)) is False
        assert await repo.load() == initial

        assert await _cas(db, 1, running) is True
        assert await repo.load() == running
        lost = _state(2, TradingState.HALTED, StateReason.LEDGER_FAULT)
        assert await _cas(db, 1, lost) is False
        assert await repo.load() == running

        assert await _cas(db, 2, halted) is True
        assert await repo.load() == halted
        assert await _cas(db, 3, paused) is True
        assert await repo.load() == paused  # 비워진 `prev_state`에 앞의 값이 남지 않는다


@virtual
async def test_unreadable_trading_state_is_rolled_back(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    """모델이 거부하는 행이 남으면 다음 시작이 거래 상태를 읽지 못한다."""
    initial = _state(1, TradingState.RUNNING)
    halted = _state(2, TradingState.HALTED, StateReason.DAILY_LOSS)
    async with _ledger(settings, clock) as db:
        repo = SqliteTradingStateRepo(db)
        await db.write(lambda tx: repo.insert_initial(tx, initial))
        with pytest.raises(ContractError):
            await _cas(db, 1, halted.model_copy(update={"reasons": ()}))
        assert await repo.load() == initial


@virtual
async def test_trading_state_versions_step_by_one(
    clock: VirtualClock, settings: TraderSettings
) -> None:
    initial = _state(1, TradingState.RUNNING)
    async with _ledger(settings, clock) as db:
        repo = SqliteTradingStateRepo(db)
        with pytest.raises(ContractError):
            await db.write(lambda tx: repo.insert_initial(tx, _state(2, TradingState.RUNNING)))
        assert await repo.load() is None

        await db.write(lambda tx: repo.insert_initial(tx, initial))
        for version in (1, 3):
            with pytest.raises(ContractError):
                await _cas(db, 1, _state(version, TradingState.PAUSED, StateReason.OPERATOR))
        assert await repo.load() == initial

"""`testkit/pytest_plugin.py`: 지금 도는 이 세션에 플러그인이 약속대로 걸려 있는가.

훅의 한도와 자동 안전망의 판정은 `tests/unit/guards/test_shared_files.py`가 시험한다.
"""

import inspect
import logging
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.clock import Clock
from kiwoom_agent.core.ids import IdFactory
from kiwoom_agent.core.ports_repos import DatabasePort
from kiwoom_agent.core.ports_services import Rng
from kiwoom_agent.core.settings import ApiSettings, TraderSettings
from kiwoom_agent.testkit import pytest_plugin
from kiwoom_agent.testkit.asgi import AsgiClient
from kiwoom_agent.testkit.db import ledger_rows
from kiwoom_agent.testkit.guards import CANARY, LogCheck, NetworkLog
from kiwoom_agent.testkit.ids import SeqIdFactory, SeqRng
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock

# testing.md 5.6절의 표: 이름 → 범위, 자동 여부, 돌려주는 것.
FIXTURES: Mapping[str, tuple[str, bool, object]] = {
    "_kia_env": ("function", True, Iterator[None]),
    "_kia_network": ("function", True, Iterator[NetworkLog]),
    "_kia_leaks": ("function", True, Iterator[None]),
    "_kia_logs": ("function", True, Iterator[LogCheck]),
    "log_records": ("function", False, list[logging.LogRecord]),
    "canary": ("session", False, Mapping[str, str]),
    "ids": ("function", False, IdFactory),
    "rng": ("function", False, Rng),
    "ledger_template": ("session", False, Path),
    "make_settings": ("function", False, Callable[..., TraderSettings]),
    "make_api_settings": ("function", False, Callable[..., ApiSettings]),
    "ledger_path": ("function", False, Path),
    "open_db": ("function", False, Callable[[Clock], AbstractAsyncContextManager[DatabasePort]]),
    "sim_trader": ("function", False, Callable[..., AbstractAsyncContextManager[Any]]),
    "asgi_client": ("function", False, Callable[..., Any]),
}


def test_the_layer_comes_from_the_path(request: pytest.FixtureRequest) -> None:
    marks = {mark.name: mark.args for mark in request.node.iter_markers()}
    assert marks == {"unit": (), "timeout": (10,)}


def test_the_session_has_exactly_the_agreed_fixtures(request: pytest.FixtureRequest) -> None:
    """가드 F7은 소스를 보고, 여기서는 pytest가 등록한 것을 본다."""
    registered = request.session._fixturemanager._get_all_fixture_defs()
    assert {
        item.argname: (
            item.scope,
            item.argname in request.fixturenames,
            inspect.signature(item.func).return_annotation,
        )
        for item in registered
        if inspect.getmodule(item.func) is pytest_plugin
    } == FIXTURES


def test_value_fixtures(
    canary: Mapping[str, str],
    ids: IdFactory,
    rng: Rng,
    asgi_client: Callable[..., Any],
    log_records: list[logging.LogRecord],
) -> None:
    assert canary is CANARY
    assert (type(ids), ids.uuid()) == (SeqIdFactory, SeqIdFactory().uuid())
    assert (type(rng), rng.random()) == (SeqRng, SeqRng().random())
    assert asgi_client is AsgiClient
    logging.getLogger("kiwoom_agent.testkit").info("한 줄")
    assert [record.getMessage() for record in log_records] == ["한 줄"]


def test_ledger_fixtures_share_one_directory(
    tmp_path: Path,
    ledger_template: Path,
    ledger_path: Path,
    make_settings: Callable[..., TraderSettings],
    make_api_settings: Callable[..., ApiSettings],
) -> None:
    trader = make_settings(RISK_MAX_POSITIONS=3)
    assert (type(trader), trader.risk_max_positions) == (TraderSettings, 3)
    api = make_api_settings()
    assert type(api) is ApiSettings
    # api와 trader는 같은 원장을 다른 프로세스에서 연다.
    assert ledger_path == trader.ledger_path == api.ledger_path
    assert ledger_path.is_relative_to(tmp_path)
    assert ledger_path.read_bytes() == ledger_template.read_bytes()


@virtual
async def test_open_db_opens_the_ledger_of_this_test(
    clock: VirtualClock,
    open_db: Callable[[Clock], AbstractAsyncContextManager[DatabasePort]],
    make_settings: Callable[..., TraderSettings],
) -> None:
    async def now(tx: Any) -> object:
        return tx.now

    async with open_db(clock) as db:
        assert await db.write(now) == clock.now()
        assert ledger_rows(make_settings().ledger_path, "SELECT count(*) AS n FROM orders") == [
            {"n": 0}
        ]

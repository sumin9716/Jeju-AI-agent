"""설정(5.6절, 6.9절): 기본값, 실거래 관문, 교차 검증, 환경 해석, 비밀 가림.

설정 오류의 원칙은 둘이다. (1) 모르는 이름과 모순은 조용히 넘어가지 않고 시작을 멈춘다.
(2) 오류와 요약 어디에도 값은 나오지 않는다 — 이름과 이유만 나온다.
"""

import json
import os
import re
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from kiwoom_agent.core import settings as st
from kiwoom_agent.core.about import LIVE_TRADING_ACK_PHRASE
from kiwoom_agent.core.enums import (
    ApprovalMode,
    CanaryMode,
    ClockKind,
    InitialState,
    KiwoomEnv,
    LlmMode,
    LlmProvider,
    LooserIs,
    ProcessKind,
    SettingKind,
    SettingSource,
    TradingMode,
    TradingState,
)
from kiwoom_agent.core.errors import ConfigError
from kiwoom_agent.core.settings import ApiSettings, CommonSettings, TraderSettings

REPO_ROOT = Path(__file__).resolve().parents[3]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

SESSION_SECRET = "s" * 32
API_BASE = {"DASHBOARD_SESSION_SECRET": SESSION_SECRET}
MOCK_KEYS = {"KIWOOM_MOCK_APP_KEY": "mock-app-key", "KIWOOM_MOCK_APP_SECRET": "mock-app-secret"}
PROD_KEYS = {"KIWOOM_PROD_APP_KEY": "prod-app-key", "KIWOOM_PROD_APP_SECRET": "prod-app-secret"}
MOCK = {"KIWOOM_ENV": "mock", **MOCK_KEYS}
# 실거래로 시작할 수 있는 가장 작은 설정.
REAL = {
    "KIWOOM_ENV": "prod",
    "TRADING_MODE": "live",
    "LIVE_TRADING_ACK": LIVE_TRADING_ACK_PHRASE,
    "APPROVAL_MODE": "manual",
    **PROD_KEYS,
}


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """실행 환경에 남아 있는 설정 변수와 작업 디렉터리의 `.env`가 테스트에 섞이지 않게 한다."""
    for name in list(os.environ):
        if st.is_setting_like(name) or name.upper() in st.setting_aliases():
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)


def trader(values: Mapping[str, object] | None = None) -> TraderSettings:
    return TraderSettings.from_mapping(values)


def problems_of(build: Callable[[], object]) -> tuple[str, ...]:
    with pytest.raises(ConfigError) as caught:
        build()
    assert caught.value.exit_code == 78
    return caught.value.problems


def names_in(problems: tuple[str, ...]) -> set[str]:
    return {problem.split(":", 1)[0] for problem in problems}


def trader_problem_names(values: Mapping[str, object]) -> set[str]:
    return names_in(problems_of(lambda: trader(values)))


def write_env(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- 기본값


def test_defaults_are_the_safe_simulator_profile() -> None:
    s = trader()
    assert (s.kiwoom_env, s.trading_mode, s.profile) == (
        KiwoomEnv.SIM,
        TradingMode.LIVE,
        "sim-live",
    )
    assert s.is_real_money is False
    assert s.llm_mode is LlmMode.RULES
    assert s.approval_mode is ApprovalMode.AUTO
    assert s.risk_canary_mode is CanaryMode.AUTO
    assert s.live_trading_ack == ""
    assert s.clock_kind is ClockKind.VIRTUAL
    assert s.initial_trading_state() is TradingState.RUNNING
    assert s.kiwoom_credentials() is None
    assert s.telegram_enabled is False
    assert s.wire_switch_overrides() == {}
    assert s.model_fields_set == set()


def test_default_values_of_the_main_thresholds() -> None:
    """발표 자료와 운영 문서가 인용하는 기본값. 바꾸려면 아키텍처 문서와 함께 바꾼다."""
    s = trader()
    assert {
        "RISK_PER_TRADE_PCT": s.risk_per_trade_pct,
        "RISK_MAX_POSITION_PCT": s.risk_max_position_pct,
        "RISK_MAX_GROSS_EXPOSURE_PCT": s.risk_max_gross_exposure_pct,
        "RISK_DAILY_LOSS_LIMIT_PCT": s.risk_daily_loss_limit_pct,
        "RISK_MAX_DRAWDOWN_PCT": s.risk_max_drawdown_pct,
    } == {
        "RISK_PER_TRADE_PCT": Decimal("0.5"),
        "RISK_MAX_POSITION_PCT": Decimal(15),
        "RISK_MAX_GROSS_EXPOSURE_PCT": Decimal(80),
        "RISK_DAILY_LOSS_LIMIT_PCT": Decimal("2.0"),
        "RISK_MAX_DRAWDOWN_PCT": Decimal("8.0"),
    }
    assert (s.risk_max_positions, s.risk_max_entries_per_day, s.risk_max_entries_per_cycle) == (
        5,
        3,
        1,
    )
    assert s.risk_max_order_krw is None
    assert s.effective_max_order_krw == 50_000_000
    assert (s.agent_cycle_interval_min, s.agent_cycle_deadline_s, s.agent_decision_ttl_s) == (
        10,
        240,
        120,
    )
    assert (s.llm_deadline_s, s.llm_max_tokens, s.llm_daily_budget_usd) == (
        45,
        16_000,
        Decimal("5.00"),
    )
    assert (s.shutdown_budget_s, s.stop_grace_period_s) == (35, 45)
    assert (s.approval_ttl_s, s.approval_manual_above_krw) == (120, 1_000_000)
    assert s.agent_regime_proxies == ("069500", "229200")
    assert s.sim_trade_date == date(2026, 12, 23)


def test_every_wire_switch_defaults_to_none() -> None:
    """와이어 스위치는 타입만 선언한다. 기본값(실제 와이어 값)은 브로커 어댑터에만 있다."""
    s = trader()
    wire = [name for name in TraderSettings.model_fields if name.startswith("kiwoom_wire_")]
    assert len(wire) == 33
    assert all(getattr(s, name) is None for name in wire)
    assert all(TraderSettings.model_fields[name].default is None for name in wire)


def test_settings_are_frozen() -> None:
    s = trader()
    with pytest.raises(ValidationError):
        s.risk_max_positions = 9


def test_profile_paths() -> None:
    s = trader({**MOCK, "TRADING_MODE": "paper", "DATA_DIR": "/data", "STATE_DIR": "/state"})
    assert s.profile == "mock-paper"
    assert s.profile_dir == Path("/data/mock-paper")
    assert s.ledger_path == Path("/data/mock-paper/ledger.sqlite3")
    assert s.checkpoint_path == Path("/data/mock-paper/checkpoints.sqlite3")
    assert s.lock_path == Path("/data/mock-paper/trader.lock")
    assert s.reports_dir == Path("/data/mock-paper/reports")
    assert s.backups_dir == Path("/data/mock-paper/backups")
    assert s.conformance_dir == Path("/data/mock-paper/conformance")
    assert s.state_profile_dir == Path("/state/mock-paper")
    assert s.token_cache_path == Path("/state/mock-paper/kiwoom_token.json")
    custom = trader({"KIWOOM_TOKEN_CACHE_PATH": "/run/token.json"})
    assert custom.token_cache_path == Path("/run/token.json")


def test_both_services_derive_the_same_profile_and_ledger() -> None:
    shared = {"KIWOOM_ENV": "mock", "TRADING_MODE": "paper", "DATA_DIR": "/data"}
    t = trader({**shared, **MOCK_KEYS})
    a = ApiSettings.from_mapping({**shared, **API_BASE})
    c = CommonSettings.from_mapping(shared)
    assert t.profile == a.profile == c.profile == "mock-paper"
    assert t.ledger_path == a.ledger_path == c.ledger_path
    assert a.session_cookie_name == "kia_session_mock-paper"


# --------------------------------------------------------------------------- 실거래 관문 (I-1)


def test_real_money_needs_the_exact_acknowledgement() -> None:
    assert trader(REAL).is_real_money is True
    without = {key: value for key, value in REAL.items() if key != "LIVE_TRADING_ACK"}
    assert "LIVE_TRADING_ACK" in trader_problem_names(without)
    for wrong in ("yes", "true", LIVE_TRADING_ACK_PHRASE.lower(), LIVE_TRADING_ACK_PHRASE + "!"):
        assert "LIVE_TRADING_ACK" in trader_problem_names({**REAL, "LIVE_TRADING_ACK": wrong})


def test_the_acknowledgement_phrase_is_fixed() -> None:
    assert LIVE_TRADING_ACK_PHRASE == "I-UNDERSTAND-REAL-MONEY"


def test_real_money_does_not_auto_approve_by_default() -> None:
    auto = {**REAL, "APPROVAL_MODE": "auto"}
    assert trader_problem_names(auto) == {"APPROVAL_MODE"}
    assert trader({**auto, "APPROVAL_ALLOW_AUTO_LIVE": "true"}).approval_mode is ApprovalMode.AUTO
    assert trader({**REAL, "APPROVAL_MODE": "manual_above"}).is_real_money


@pytest.mark.parametrize(
    "values",
    [
        {"KIWOOM_ENV": "prod", "TRADING_MODE": "paper", **PROD_KEYS},
        {**MOCK, "TRADING_MODE": "live"},
        {"KIWOOM_ENV": "sim", "TRADING_MODE": "live"},
    ],
)
def test_other_profiles_need_no_acknowledgement(values: dict[str, str]) -> None:
    s = trader(values)
    assert s.is_real_money is False
    assert s.live_trading_ack == ""


def test_a_bare_prod_live_request_reports_every_missing_piece_at_once() -> None:
    names = trader_problem_names({"KIWOOM_ENV": "prod"})
    assert names == {
        "LIVE_TRADING_ACK",
        "APPROVAL_MODE",
        "KIWOOM_PROD_APP_KEY, KIWOOM_PROD_APP_SECRET",
    }


def test_initial_trading_state_follows_the_environment() -> None:
    assert trader().initial_trading_state() is TradingState.RUNNING
    assert trader(MOCK).initial_trading_state() is TradingState.PAUSED
    assert trader(REAL).initial_trading_state() is TradingState.PAUSED
    assert trader(MOCK).trading_initial_state is InitialState.AUTO
    forced = trader({**MOCK, "TRADING_INITIAL_STATE": "RUNNING"})
    assert forced.initial_trading_state() is TradingState.RUNNING
    held = trader({"TRADING_INITIAL_STATE": "PAUSED"})
    assert held.initial_trading_state() is TradingState.PAUSED


def test_only_the_simulator_may_use_a_virtual_clock() -> None:
    assert trader({"SIM_CLOCK": "scaled"}).clock_kind is ClockKind.SCALED
    assert trader({**MOCK, "SIM_CLOCK": "virtual"}).clock_kind is ClockKind.SYSTEM
    assert trader({**REAL, "SIM_CLOCK": "virtual"}).clock_kind is ClockKind.SYSTEM


# --------------------------------------------------------------------------- 키 쌍과 호스트 (I-2)


def test_each_environment_uses_only_its_own_key_pair() -> None:
    assert trader_problem_names({"KIWOOM_ENV": "mock"}) == {
        "KIWOOM_MOCK_APP_KEY, KIWOOM_MOCK_APP_SECRET"
    }
    # 실전 키만 있는 모의 설정은 시작하지 않는다(모의가 실전 키를 쓰는 일은 없다).
    assert trader_problem_names({"KIWOOM_ENV": "mock", **PROD_KEYS}) == {
        "KIWOOM_MOCK_APP_KEY, KIWOOM_MOCK_APP_SECRET"
    }
    assert trader_problem_names({"KIWOOM_ENV": "mock", "KIWOOM_MOCK_APP_KEY": "only-key"}) == {
        "KIWOOM_MOCK_APP_KEY, KIWOOM_MOCK_APP_SECRET"
    }
    both = trader({**MOCK, **PROD_KEYS})
    pair = both.kiwoom_credentials()
    assert pair is not None
    assert [part.get_secret_value() for part in pair] == ["mock-app-key", "mock-app-secret"]
    real = trader({**REAL, **MOCK_KEYS}).kiwoom_credentials()
    assert real is not None
    assert real[0].get_secret_value() == "prod-app-key"
    assert trader({**MOCK_KEYS, **PROD_KEYS}).kiwoom_credentials() is None  # sim


def test_kit_broker_needs_no_key_pair_but_needs_a_facade() -> None:
    assert trader_problem_names({"KIWOOM_ENV": "mock", "KIWOOM_BROKER_IMPL": "kit"}) == {
        "KIT_FACADE"
    }
    kit = trader(
        {"KIWOOM_ENV": "mock", "KIWOOM_BROKER_IMPL": "kit", "KIT_FACADE": "kit.api:client"}
    )
    assert kit.kiwoom_credentials() is None
    assert kit.kit_orders_route is False
    assert trader_problem_names({"KIT_FACADE": "not a reference"}) == {"KIT_FACADE"}


def test_orders_go_through_the_kit_only_with_all_three_switches() -> None:
    base = {"KIWOOM_ENV": "mock", "KIWOOM_BROKER_IMPL": "kit", "KIT_FACADE": "kit.api:client"}
    assert trader_problem_names({**base, "KIT_ORDERS_VIA_KIT": "true"}) == {
        "KIT_ORDER_RETRY_FREE_ACK"
    }
    assert "KIT_ORDERS_VIA_KIT" in trader_problem_names(
        {**MOCK, "KIT_ORDERS_VIA_KIT": "true", "KIT_ORDER_RETRY_FREE_ACK": "true"}
    )
    routed = trader({**base, "KIT_ORDERS_VIA_KIT": "true", "KIT_ORDER_RETRY_FREE_ACK": "true"})
    assert routed.kit_orders_route is True
    assert trader({**base, "KIT_ORDER_RETRY_FREE_ACK": "true"}).kit_orders_route is False


@pytest.mark.parametrize(
    ("values", "ok"),
    [
        ({"KIWOOM_REST_BASE_URL": "http://127.0.0.1:18080"}, True),
        ({"KIWOOM_REST_BASE_URL": "http://localhost:18080"}, True),
        ({"KIWOOM_WS_URL": "ws://127.0.0.1:18081/ws"}, True),
        ({"KIWOOM_REST_BASE_URL": "https://broker.example.com"}, False),  # sim은 루프백만
        ({"KIWOOM_REST_BASE_URL": "ftp://127.0.0.1"}, False),
        ({"KIWOOM_REST_BASE_URL": "not-a-url"}, False),
        ({**MOCK, "KIWOOM_REST_BASE_URL": "https://mockapi.broker.example.com"}, True),
        ({**MOCK, "KIWOOM_REST_BASE_URL": "https://api.broker.example.com"}, False),
        ({**MOCK, "KIWOOM_REST_BASE_URL": "http://mockapi.broker.example.com"}, False),
        ({**MOCK, "KIWOOM_REST_BASE_URL": "https://user:pw@mockapi.broker.example.com"}, False),
        ({**MOCK, "KIWOOM_WS_URL": "wss://mockapi.broker.example.com:10000/ws"}, True),
        ({**MOCK, "KIWOOM_WS_URL": "ws://mockapi.broker.example.com:10000/ws"}, False),
        ({**MOCK, "KIWOOM_WS_URL": "wss://api.broker.example.com:10000/ws"}, False),
        ({**REAL, "KIWOOM_REST_BASE_URL": "https://api.broker.example.com"}, True),
        ({**REAL, "KIWOOM_REST_BASE_URL": "https://mockapi.broker.example.com"}, False),
        ({**REAL, "KIWOOM_WS_URL": "wss://mockapi.broker.example.com:10000"}, False),
    ],
)
def test_host_override_must_match_the_environment(values: dict[str, str], ok: bool) -> None:
    name = "KIWOOM_REST_BASE_URL" if "KIWOOM_REST_BASE_URL" in values else "KIWOOM_WS_URL"
    if ok:
        assert getattr(trader(values), name.lower()) == values[name]
    else:
        assert trader_problem_names(values) == {name}


# --------------------------------------------------------------------------- 별칭과 모르는 이름


def test_starter_kit_aliases() -> None:
    assert dict(st.setting_aliases()) == {
        "KIWOOM_MODE": "KIWOOM_ENV",
        "APP_KEY": "KIWOOM_PROD_APP_KEY",
        "APP_SECRET": "KIWOOM_PROD_APP_SECRET",
        "APP_KEY_MOCK": "KIWOOM_MOCK_APP_KEY",
        "APP_SECRET_MOCK": "KIWOOM_MOCK_APP_SECRET",
        "ANTHROPIC_API_KEY": "LLM_API_KEY",
    }
    demo = trader({"KIWOOM_MODE": "demo", "APP_KEY_MOCK": "k", "APP_SECRET_MOCK": "s"})
    assert demo.kiwoom_env is KiwoomEnv.MOCK
    assert demo.kiwoom_credentials() is not None
    real = trader(
        {
            "KIWOOM_MODE": "real",
            "APP_KEY": "k",
            "APP_SECRET": "s",
            "LIVE_TRADING_ACK": LIVE_TRADING_ACK_PHRASE,
            "APPROVAL_MODE": "manual",
        }
    )
    assert real.kiwoom_env is KiwoomEnv.PROD
    assert real.is_real_money
    llm = trader({"LLM_MODE": "claude", "ANTHROPIC_API_KEY": "sk-test-key"})
    assert llm.llm_mode is LlmMode.LLM
    assert llm.llm_api_key is not None
    assert llm.llm_api_key.get_secret_value() == "sk-test-key"


def test_alias_values_work_under_the_canonical_name_too() -> None:
    assert trader({"KIWOOM_ENV": "demo", **MOCK_KEYS}).kiwoom_env is KiwoomEnv.MOCK
    assert (
        ApiSettings.from_mapping({**API_BASE, "KIWOOM_MODE": "DEMO"}).kiwoom_env is KiwoomEnv.MOCK
    )


@pytest.mark.parametrize(
    ("values", "canonical"),
    [
        ({"KIWOOM_ENV": "mock", "KIWOOM_MODE": "demo"}, "KIWOOM_ENV"),
        ({"LLM_API_KEY": "a", "ANTHROPIC_API_KEY": "b"}, "LLM_API_KEY"),
        ({"KIWOOM_PROD_APP_KEY": "a", "APP_KEY": "a"}, "KIWOOM_PROD_APP_KEY"),
    ],
)
def test_alias_and_canonical_name_together_are_refused(
    values: dict[str, str], canonical: str
) -> None:
    assert trader_problem_names(values) == {canonical}


def test_unknown_setting_like_names_stop_the_process() -> None:
    assert trader_problem_names({"RISK_MAX_POSITONS": "3"}) == {"RISK_MAX_POSITONS"}
    assert trader_problem_names({"kiwoom_foo": "1", "LOG_COLOUR": "1"}) == {
        "kiwoom_foo",
        "LOG_COLOUR",
    }
    # 접두사가 다른 이름은 우리 것이 아니다.
    assert trader({"PATH": "/usr/bin", "HOME": "/root", "FOO_BAR": "1"}).model_fields_set == set()


def test_setting_name_space() -> None:
    prefixless = set(st.PREFIXLESS_NAMES)
    assert prefixless == {"DATA_DIR", "STATE_DIR", "LIVE_TRADING_ACK", "STOP_GRACE_PERIOD_S"}
    assert len(st.KNOWN_PREFIXES) == 25
    assert all(prefix.endswith("_") and prefix.isupper() for prefix in st.KNOWN_PREFIXES)
    assert st.is_setting_like("risk_anything")
    assert st.is_setting_like("STATE_DIR")
    assert not st.is_setting_like("STATE_DIRECTORY")
    assert not st.is_setting_like("PYTHONPATH")
    assert st.unknown_setting_names(["RISK_X", "RISK_MAX_POSITIONS", "APP_KEY", "TZ"]) == (
        "RISK_X",
    )


def test_each_service_ignores_the_other_services_settings() -> None:
    api = ApiSettings.from_mapping({**API_BASE, "RISK_MAX_POSITIONS": "3", "LLM_API_KEY": "sk-x"})
    assert not hasattr(api, "risk_max_positions")
    assert not hasattr(api, "llm_api_key")
    t = trader({"DASHBOARD_SESSION_SECRET": SESSION_SECRET, "API_PORT": "9000"})
    assert not hasattr(t, "dashboard_session_secret")
    assert not hasattr(t, "api_port")


def test_secrets_are_split_by_service() -> None:
    secret = {info.name: info.services for info in st.setting_catalogue() if info.secret}
    trader_only, api_only = (ProcessKind.TRADER,), (ProcessKind.API,)
    assert secret == {
        "KIWOOM_MOCK_APP_KEY": trader_only,
        "KIWOOM_MOCK_APP_SECRET": trader_only,
        "KIWOOM_PROD_APP_KEY": trader_only,
        "KIWOOM_PROD_APP_SECRET": trader_only,
        "KIWOOM_ACCOUNT_NO": trader_only,
        "LLM_API_KEY": trader_only,
        "TELEGRAM_BOT_TOKEN": trader_only,
        "DASHBOARD_PASSWORD_HASH": api_only,
        "DASHBOARD_SESSION_SECRET": api_only,
    }


# --------------------------------------------------------------------------- 한도와 교차 검증


def test_hard_limits_are_code_constants() -> None:
    assert dict(st.HARD_LIMITS) == {
        "RISK_PER_TRADE_PCT": Decimal("2.0"),
        "RISK_MAX_POSITION_PCT": Decimal(30),
        "RISK_MAX_GROSS_EXPOSURE_PCT": Decimal(100),
        "RISK_MAX_POSITIONS": Decimal(20),
        "RISK_MAX_ENTRIES_PER_DAY": Decimal(20),
        "RISK_DAILY_LOSS_LIMIT_PCT": Decimal(10),
        "RISK_MAX_ORDER_KRW": Decimal(50_000_000),
    }
    with pytest.raises(TypeError):
        st.HARD_LIMITS["RISK_MAX_POSITIONS"] = Decimal(99)


@pytest.mark.parametrize("name", sorted(st.HARD_LIMITS))
def test_no_setting_can_exceed_its_hard_limit(name: str) -> None:
    limit = st.HARD_LIMITS[name]
    at_limit = trader({name: str(limit)})
    assert Decimal(str(getattr(at_limit, name.lower()))) == limit
    over = limit + (Decimal(1) if limit == limit.to_integral_value() else Decimal("0.1"))
    assert trader_problem_names({name: str(over)}) == {name}


@pytest.mark.parametrize(
    ("values", "blamed"),
    [
        ({"AGENT_DECISION_TTL_S": "59"}, "AGENT_DECISION_TTL_S"),
        ({"LLM_DEADLINE_S": "106", "RISK_MAX_ACCOUNT_AGE_S": "121"}, "AGENT_DECISION_TTL_S"),
        ({"LLM_DEADLINE_S": "76"}, "RISK_MAX_ACCOUNT_AGE_S"),
        ({"RISK_MAX_ACCOUNT_AGE_S": "59"}, "RISK_MAX_ACCOUNT_AGE_S"),
        ({"AGENT_CYCLE_DEADLINE_S": "119"}, "AGENT_CYCLE_DEADLINE_S"),
        ({"AGENT_CYCLE_DEADLINE_S": "571"}, "AGENT_CYCLE_DEADLINE_S"),
        ({"AGENT_CYCLE_INTERVAL_MIN": "4"}, "AGENT_CYCLE_DEADLINE_S"),
        ({"STOP_GRACE_PERIOD_S": "44"}, "STOP_GRACE_PERIOD_S"),
        ({"SHUTDOWN_BUDGET_S": "36"}, "STOP_GRACE_PERIOD_S"),
        ({"EXEC_EXIT_REPRICE_AFTER_S": "4"}, "EXEC_EXIT_REPRICE_AFTER_S"),
        ({"EXEC_EXIT_URGENT_REPRICE_AFTER_S": "4"}, "EXEC_EXIT_URGENT_REPRICE_AFTER_S"),
        ({"SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN": "2"}, "SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN"),
        ({"RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN": "1"}, "RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN"),
        ({"RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN": "11"}, "RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN"),
        ({"SCHED_OPEN_CHECK_UNTIL_MIN": "1"}, "SCHED_OPEN_CHECK_UNTIL_MIN"),
        ({"RISK_MIN_STOP_PCT": "7"}, "RISK_MAX_STOP_PCT"),
        ({"RISK_MAX_ORDER_KRW": "50000"}, "RISK_MAX_ORDER_KRW"),
        ({"AGENT_UNIVERSE_MIN_SIZE": "41"}, "AGENT_UNIVERSE_MIN_SIZE"),
        ({"AGENT_UNIVERSE_ETF_QUOTA": "41"}, "AGENT_UNIVERSE_ETF_QUOTA"),
        ({"EXEC_UNKNOWN_MAX_AGE_S": "19"}, "EXEC_UNKNOWN_MAX_AGE_S"),
        ({"EXEC_UNKNOWN_ABSENCE_WINDOW_S": "16"}, "EXEC_UNKNOWN_ABSENCE_WINDOW_S"),
        ({"KIWOOM_ORDER_TOTAL_TIMEOUT_S": "15.5"}, "EXEC_UNKNOWN_ABSENCE_WINDOW_S"),
        ({"MARKETDATA_VI_HOLD_S": "181"}, "MARKETDATA_VI_HOLD_TIMEOUT_S"),
        ({"SYSTEM_CLOCK_SKEW_WARN_S": "31"}, "SYSTEM_CLOCK_SKEW_BLOCK_S"),
        ({"CONTROL_HEARTBEAT_STALE_S": "9"}, "CONTROL_HEARTBEAT_STALE_S"),
        ({"SQLITE_BUSY_RETRIES": "9"}, "SQLITE_BUSY_RETRIES_CRITICAL"),
        ({"TELEGRAM_BOT_TOKEN": "123:abc"}, "TELEGRAM_ALLOWED_CHAT_IDS"),
        ({"LLM_MODE": "llm"}, "LLM_API_KEY"),
        ({"LLM_MODE": "llm", "LLM_PROVIDER": "openai_compat"}, "LLM_BASE_URL"),
        ({"LLM_MODE": "llm", "LLM_PROVIDER": "kit"}, "KIT_AGENT"),
        ({"AGENT_SHORTLIST_SIZE": "13"}, "AGENT_SHORTLIST_SIZE"),
        ({"AGENT_MAX_HOLDINGS_SHOWN": "11"}, "AGENT_MAX_HOLDINGS_SHOWN"),
        ({"LLM_MAX_TOKENS": "21334"}, "LLM_MAX_TOKENS"),
        ({"SIM_SPEED": "61"}, "SIM_SPEED"),
        ({"RISK_MAX_POSITIONS": "0"}, "RISK_MAX_POSITIONS"),
        ({"RISK_PER_TRADE_PCT": "0"}, "RISK_PER_TRADE_PCT"),
        ({"SCHED_PLAN_TIME": "24:00"}, "SCHED_PLAN_TIME"),
        ({"LOG_LEVEL": "loud"}, "LOG_LEVEL"),
        ({"AGENT_REGIME_PROXIES": "0695,229200"}, "AGENT_REGIME_PROXIES"),
        ({"LLM_BASE_URL": "ftp://llm.example.com"}, "LLM_BASE_URL"),
        ({"TELEGRAM_API_BASE_URL": "https://user:pw@tg.example.com"}, "TELEGRAM_API_BASE_URL"),
        ({"KIWOOM_WIRE_TOKEN_EXPIRES_TZ": "PST"}, "KIWOOM_WIRE_TOKEN_EXPIRES_TZ"),
        ({"KIWOOM_WIRE_LIMIT_OVERRIDES": '{"alpha": -1}'}, "KIWOOM_WIRE_LIMIT_OVERRIDES"),
        ({"KIWOOM_WIRE_LIMIT_OVERRIDES": '{"alpha": 0}'}, "KIWOOM_WIRE_LIMIT_OVERRIDES"),
        ({"KIWOOM_WIRE_LIMIT_OVERRIDES": "{broken"}, "KIWOOM_WIRE_LIMIT_OVERRIDES"),
        ({"KIWOOM_BROKER_IMPL": "kit", "KIT_FACADE": "kit.api:client"}, "KIWOOM_ENV"),
    ],
)
def test_contradictions_are_reported_by_name(values: dict[str, str], blamed: str) -> None:
    assert trader_problem_names(values) == {blamed}


@pytest.mark.parametrize(
    "name",
    [
        "KIWOOM_WIRE_TOKEN_MIN_ISSUE_INTERVAL_S",
        "KIWOOM_WIRE_WS_CONTROL_SPACING_MS",
        "KIWOOM_WIRE_LIMIT_MOCK_PER_TR_MS",
        "KIWOOM_WIRE_LIMIT_PROD_ACCOUNT_MS",
        "KIWOOM_WIRE_LIMIT_PROD_QUOTE_MS",
        "KIWOOM_WIRE_LIMIT_PROD_ORDER_MS",
        "KIWOOM_WIRE_LIMIT_GLOBAL_MS",
    ],
)
def test_wire_intervals_must_be_positive(name: str) -> None:
    """0은 "끔"이 아니다. 브로커 조립이 거부할 값은 check-env에서 이미 걸려야 한다."""
    assert trader_problem_names({name: "0"}) == {name}
    assert getattr(trader({name: "1"}), name.lower()) == 1


def test_safety_margins_accept_their_exact_boundaries() -> None:
    """부재 증명의 창, 진입 마감, 계좌 나이는 "정확히 그 값"까지 허용한다."""
    assert trader({"EXEC_UNKNOWN_ABSENCE_WINDOW_S": "17"}).exec_unknown_absence_window_s == 17
    cutoff = trader({"RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN": "12"})
    assert (
        cutoff.risk_entry_cutoff_before_cont_end_min == cutoff.sched_pre_close_before_cont_end_min
    )
    assert trader({"RISK_MAX_ACCOUNT_AGE_S": "60"}).risk_max_account_age_s == 60


def test_the_time_chain_accepts_its_exact_boundaries() -> None:
    s = trader(
        {
            "LLM_DEADLINE_S": "45",
            "AGENT_DECISION_TTL_S": "60",
            "AGENT_CYCLE_DEADLINE_S": "60",
            "AGENT_CYCLE_INTERVAL_MIN": "2",
        }
    )
    assert s.agent_cycle_deadline_s == 60
    assert s.agent_cycle_interval_min * 60 - 30 >= s.agent_cycle_deadline_s
    assert trader({"SHUTDOWN_BUDGET_S": "35", "STOP_GRACE_PERIOD_S": "45"}).shutdown_budget_s == 35


def test_reprice_interval_is_checked_against_the_order_interval() -> None:
    s = trader()
    assert s.exec_reprice_min_interval_s == 5
    assert s.reprice_interval_problem(1_500) is None  # 2 x 1.5 + 2 = 5
    problem = s.reprice_interval_problem(1_501)
    assert problem is not None
    assert problem.startswith("EXEC_REPRICE_MIN_INTERVAL_S:")
    # 스위치로 주문 간격을 덮어쓴 환경에서는 모델이 직접 검사한다.
    slow_mock = {**MOCK, "KIWOOM_WIRE_LIMIT_MOCK_PER_TR_MS": "2000"}
    assert trader_problem_names(slow_mock) == {"EXEC_REPRICE_MIN_INTERVAL_S"}
    fixed = {
        **slow_mock,
        "EXEC_REPRICE_MIN_INTERVAL_S": "6",
        "EXEC_EXIT_REPRICE_AFTER_S": "6",
        "EXEC_EXIT_URGENT_REPRICE_AFTER_S": "6",
    }
    assert trader(fixed).exec_reprice_min_interval_s == 6
    # 다른 환경의 스위치는 이 환경의 검사에 쓰이지 않는다.
    assert trader({**MOCK, "KIWOOM_WIRE_LIMIT_PROD_ORDER_MS": "9000"}).kiwoom_env is KiwoomEnv.MOCK
    assert trader({"KIWOOM_WIRE_LIMIT_MOCK_PER_TR_MS": "9000"}).kiwoom_env is KiwoomEnv.SIM


def test_llm_mode_requirements_are_met_by_the_right_setting() -> None:
    assert trader({"LLM_MODE": "llm", "LLM_API_KEY": "sk-x"}).llm_provider is LlmProvider.ANTHROPIC
    compat = trader(
        {"LLM_MODE": "llm", "LLM_PROVIDER": "openai_compat", "LLM_BASE_URL": "https://llm.test/v1"}
    )
    assert compat.llm_api_key is None
    assert trader(
        {"LLM_MODE": "llm", "LLM_PROVIDER": "kit", "KIT_AGENT": "kit.agent:run"}
    ).kit_agent
    # 규칙 모델과 off는 키가 필요 없다.
    assert trader({"LLM_MODE": "off"}).llm_mode is LlmMode.OFF


def test_telegram_targets() -> None:
    s = trader({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_ALLOWED_CHAT_IDS": "5, 6"})
    assert s.telegram_enabled is True
    assert s.telegram_notify_targets == (5, 6)
    split = trader(
        {
            "TELEGRAM_BOT_TOKEN": "123:abc",
            "TELEGRAM_ALLOWED_CHAT_IDS": "5",
            "TELEGRAM_NOTIFY_CHAT_IDS": "-1001",
        }
    )
    assert split.telegram_notify_targets == (-1001,)
    assert trader({"TELEGRAM_API_BASE_URL": "http://127.0.0.1:9/"}).telegram_api_base_url == (
        "http://127.0.0.1:9"
    )


def test_effective_max_order() -> None:
    assert trader({"RISK_MAX_ORDER_KRW": "3000000"}).effective_max_order_krw == 3_000_000
    assert trader().effective_max_order_krw == int(st.HARD_LIMITS["RISK_MAX_ORDER_KRW"])


def test_wire_switch_overrides_lists_only_what_the_operator_set() -> None:
    s = trader(
        {
            "KIWOOM_WIRE_TOKEN_EXPIRES_TZ": "UTC",
            "KIWOOM_WIRE_PRICE_ABS": "false",
            "KIWOOM_WIRE_EXPIRED_TOKEN_SIGNALS": "body_code,http_401",
            "KIWOOM_WIRE_FILLS_PRICE_KEYS": "first_key, second_key",
            "KIWOOM_WIRE_LIMIT_OVERRIDES": '{"alpha": 300}',
            "KIWOOM_WIRE_WS_MAX_SYMBOLS": "40",
        }
    )
    assert s.wire_switch_overrides() == {
        "TOKEN_EXPIRES_TZ": "UTC",
        "PRICE_ABS": False,
        "EXPIRED_TOKEN_SIGNALS": ("body_code", "http_401"),
        "FILLS_PRICE_KEYS": ("first_key", "second_key"),
        "LIMIT_OVERRIDES": {"alpha": 300},
        "WS_MAX_SYMBOLS": 40,
    }


# --------------------------------------------------------------------------- 값 해석


@pytest.mark.parametrize(
    ("text", "expected"),
    [("true", True), ("1", True), ("yes", True), ("on", True), ("false", False), ("0", False)],
)
def test_boolean_words(text: str, expected: bool) -> None:
    assert trader({"RISK_ALLOW_ADD": text}).risk_allow_add is expected


def test_list_and_number_formats() -> None:
    s = trader(
        {
            "AGENT_REGIME_PROXIES": " 069500 , 229200,122630 ",
            "RISK_FLATTEN_ON_DATES": "2026-12-30,2026-12-31",
            "TELEGRAM_ALLOWED_USER_IDS": "[1, 2]",
            "RISK_PER_TRADE_PCT": "0.25",
            "LLM_DAILY_BUDGET_USD": "2.50",
            "SIM_SPEED": "30",
            "SIM_TRADE_DATE": "2027-01-04",
        }
    )
    assert s.agent_regime_proxies == ("069500", "229200", "122630")
    assert s.risk_flatten_on_dates == (date(2026, 12, 30), date(2026, 12, 31))
    assert s.telegram_allowed_user_ids == (1, 2)
    assert s.risk_per_trade_pct == Decimal("0.25")
    assert str(s.llm_daily_budget_usd) == "2.50"
    assert s.sim_speed == 30.0
    assert s.sim_trade_date == date(2027, 1, 4)


def test_from_mapping_accepts_field_names_typed_values_and_skips_blanks() -> None:
    s = trader(
        {
            "risk_max_positions": 7,
            "Risk_Per_Trade_Pct": Decimal("1.0"),
            "kiwoom_env": KiwoomEnv.SIM,
            "RISK_MAX_ORDER_KRW": "",
            "LLM_API_KEY": None,
            "AGENT_REGIME_PROXIES": ("069500",),
        }
    )
    assert (s.risk_max_positions, s.risk_per_trade_pct) == (7, Decimal("1.0"))
    assert s.agent_regime_proxies == ("069500",)
    assert s.model_fields_set == {
        "risk_max_positions",
        "risk_per_trade_pct",
        "kiwoom_env",
        "agent_regime_proxies",
    }


def test_whitespace_around_values_is_stripped() -> None:
    s = trader({"TELEGRAM_BOT_TOKEN": " 123:abc \n", "TELEGRAM_ALLOWED_CHAT_IDS": "5"})
    assert s.telegram_bot_token is not None
    assert s.telegram_bot_token.get_secret_value() == "123:abc"
    assert trader({"LOG_LEVEL": " debug "}).log_level == "DEBUG"


def test_from_mapping_never_reads_the_process_environment_or_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("RISK_MAX_POSITIONS", "9")
    monkeypatch.setenv("KIWOOM_ENV", "prod")
    write_env(tmp_path / ".env", ["RISK_MAX_ENTRIES_PER_DAY=9", "KIWOOM_FOO=typo"])
    s = trader()
    assert (s.kiwoom_env, s.risk_max_positions, s.risk_max_entries_per_day) == (KiwoomEnv.SIM, 5, 3)


# --------------------------------------------------------------------------- 환경 변수와 env 파일


def test_load_without_any_source_gives_the_defaults() -> None:
    loaded = st.load_trader_settings()
    assert loaded.model_dump() == trader().model_dump()
    assert loaded.model_fields_set == set()
    assert st.load_common_settings().profile == "sim-live"


def test_environment_beats_file_beats_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = write_env(
        tmp_path / "trader.env",
        [
            "# 주석 줄",
            "RISK_MAX_POSITIONS=7",
            "export RISK_MAX_ENTRIES_PER_DAY=4",
            'LOG_LEVEL="warning"',
            "STOPS_TRAIL_PCT=",
        ],
    )
    monkeypatch.setenv("RISK_MAX_POSITIONS", "9")
    s = st.load_trader_settings(env_file=env_file)
    assert s.risk_max_positions == 9  # 환경 변수
    assert s.risk_max_entries_per_day == 4  # 파일
    assert s.log_level == "WARNING"
    assert s.stops_trail_pct == Decimal("2.5")  # 빈 값 = 기본값
    assert s.risk_max_entries_per_cycle == 1  # 기본값
    assert s.model_fields_set == {"risk_max_positions", "risk_max_entries_per_day", "log_level"}


def test_default_env_file_is_dot_env_in_the_working_directory(tmp_path: Path) -> None:
    assert st.DEFAULT_ENV_FILE == ".env"
    write_env(tmp_path / ".env", ["RISK_MAX_POSITIONS=8"])
    assert st.load_trader_settings().risk_max_positions == 8
    assert st.load_trader_settings(env_file=None).risk_max_positions == 5
    assert st.load_trader_settings(env_file=tmp_path / "missing.env").risk_max_positions == 5


def test_empty_environment_variables_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RISK_MAX_POSITIONS", "")
    monkeypatch.setenv("LIVE_TRADING_ACK", "")
    assert st.load_trader_settings().risk_max_positions == 5


def test_app_dotenv_is_decided_by_the_process_environment_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = write_env(tmp_path / "trader.env", ["APP_DOTENV=false", "RISK_MAX_POSITIONS=7"])
    # 파일 안의 값으로는 그 파일을 끌 수 없다.
    assert st.load_trader_settings(env_file=env_file).risk_max_positions == 7
    monkeypatch.setenv("APP_DOTENV", "false")
    off = st.load_trader_settings(env_file=env_file)
    assert off.risk_max_positions == 5
    assert off.app_dotenv is False
    monkeypatch.setenv("APP_DOTENV", "maybe")
    assert problems_of(lambda: st.load_trader_settings(env_file=env_file)) == (
        "APP_DOTENV: true 또는 false여야 한다",
    )


def test_file_only_mode_ignores_the_process_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = write_env(tmp_path / "trader.env", ["RISK_MAX_POSITIONS=7"])
    monkeypatch.setenv("RISK_MAX_POSITIONS", "9")
    monkeypatch.setenv("KIWOOM_FOO", "typo-in-environment")
    monkeypatch.setenv("APP_DOTENV", "false")
    checked = st.load_trader_settings(env_file=env_file, use_process_env=False)
    assert checked.risk_max_positions == 7


def test_unknown_names_are_found_in_both_sources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = write_env(tmp_path / "trader.env", ["RISK_MAX_POSITONS=3", "UNRELATED=1"])
    assert problems_of(lambda: st.load_trader_settings(env_file=env_file)) == (
        "RISK_MAX_POSITONS: 카탈로그에 없는 설정 이름이다(오타 확인)",
    )
    monkeypatch.setenv("KIWOOM_FOO", "1")
    names = names_in(problems_of(lambda: st.load_trader_settings(env_file=env_file)))
    assert names == {"KIWOOM_FOO", "RISK_MAX_POSITONS"}
    # api도 같은 이름 공간을 검사한다(다른 서비스의 올바른 이름은 통과).
    monkeypatch.delenv("KIWOOM_FOO")
    monkeypatch.setenv("RISK_MAX_POSITIONS", "3")
    monkeypatch.setenv("DASHBOARD_SESSION_SECRET", SESSION_SECRET)
    assert st.load_api_settings(env_file=None).api_port == 8000


def test_alias_conflict_across_sources(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env_file = write_env(tmp_path / "trader.env", ["KIWOOM_MODE=demo", *_pairs(MOCK_KEYS)])
    assert st.load_trader_settings(env_file=env_file).kiwoom_env is KiwoomEnv.MOCK
    monkeypatch.setenv("KIWOOM_ENV", "sim")
    assert names_in(problems_of(lambda: st.load_trader_settings(env_file=env_file))) == {
        "KIWOOM_ENV"
    }


def _pairs(values: Mapping[str, str]) -> list[str]:
    return [f"{name}={value}" for name, value in values.items()]


def test_environment_parsing_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {**REAL, "RISK_FLATTEN_ON_DATES": "2026-12-30"}.items():
        monkeypatch.setenv(name, value)
    s = st.load_trader_settings()
    assert s.profile == "prod-live"
    assert s.is_real_money
    assert s.risk_flatten_on_dates == (date(2026, 12, 30),)
    monkeypatch.delenv("LIVE_TRADING_ACK")
    assert names_in(problems_of(st.load_trader_settings)) == {"LIVE_TRADING_ACK"}


def test_quoted_values_with_dollar_signs_survive_the_env_file(tmp_path: Path) -> None:
    hashed = "scrypt$32768$8$1$c2FsdHNhbHQ=$aGFzaGhhc2g="
    env_file = write_env(
        tmp_path / "api.env",
        [f"DASHBOARD_PASSWORD_HASH='{hashed}'", f"DASHBOARD_SESSION_SECRET={SESSION_SECRET}"],
    )
    api = st.load_api_settings(env_file=env_file)
    assert api.dashboard_password_hash is not None
    assert api.dashboard_password_hash.get_secret_value() == hashed


def test_unreadable_env_file_is_a_config_error(tmp_path: Path) -> None:
    bad = tmp_path / "binary.env"
    bad.write_bytes(b"\xff\xfe\x00RISK")
    assert problems_of(lambda: st.load_trader_settings(env_file=bad)) == (
        "binary.env: env 파일을 읽을 수 없다",
    )


def test_scan_env_file_reports_names_only() -> None:
    text = "\n".join(
        [
            "# comment",
            "",
            "A_NAME=value",
            "export B_NAME = spaced",
            "EMPTY=",
            "QUOTED_EMPTY=''",
            'DOUBLE_EMPTY=""',
            "COMMENT_ONLY= # nothing",
            "not a line",
            "SECRET_TOKEN=super-secret-value",
        ]
    )
    scanned = st.scan_env_file(text)
    assert scanned == {
        "A_NAME": True,
        "B_NAME": True,
        "EMPTY": False,
        "QUOTED_EMPTY": False,
        "DOUBLE_EMPTY": False,
        "COMMENT_ONLY": False,
        "SECRET_TOKEN": True,
    }
    assert "super-secret-value" not in repr(scanned)


# --------------------------------------------------------------------------- 비밀


SECRETS = {
    "KIWOOM_MOCK_APP_KEY": "mock-key-AAAA1111",
    "KIWOOM_MOCK_APP_SECRET": "mock-secret-BBBB2222",
    "KIWOOM_PROD_APP_KEY": "prod-key-CCCC3333",
    "KIWOOM_PROD_APP_SECRET": "prod-secret-DDDD4444",
    "KIWOOM_ACCOUNT_NO": "5555666677",
    "LLM_API_KEY": "sk-llm-EEEE5555",
    "TELEGRAM_BOT_TOKEN": "777888:FFFF6666",
}


def _with_secrets() -> TraderSettings:
    return trader({"KIWOOM_ENV": "mock", "TELEGRAM_ALLOWED_CHAT_IDS": "5", **SECRETS})


def test_secrets_never_appear_in_summaries_or_reprs() -> None:
    s = _with_secrets()
    summary = st.redacted_summary(s)
    rendered = st.render_redacted_summary(s)
    outputs = [
        repr(s),
        str(s),
        json.dumps(summary, ensure_ascii=False),
        rendered,
        st.render_redacted_summary(s, explicit_only=True),
        repr(s.model_dump()),
        s.model_dump_json(),
    ]
    for secret in SECRETS.values():
        for output in outputs:
            assert secret not in output
    for name in SECRETS:
        assert summary[name] == st.REDACTED == "***"
        assert f"{name}=***" in rendered


def test_unset_secrets_are_shown_as_absent_not_as_masked() -> None:
    summary = st.redacted_summary(trader())
    assert summary["LLM_API_KEY"] is None
    assert summary["KIWOOM_PROD_APP_KEY"] is None
    assert "LLM_API_KEY=\n" in st.render_redacted_summary(trader()) + "\n"


def test_secret_values_feeds_the_log_redaction_registry() -> None:
    assert set(st.secret_values(_with_secrets())) == set(SECRETS.values())
    assert st.secret_values(trader()) == ()
    api = ApiSettings.from_mapping(API_BASE)
    assert st.secret_values(api) == (SESSION_SECRET,)


@pytest.mark.parametrize(
    "values",
    [
        {"LLM_API_KEY": "sk-leak-me-123", "LLM_MAX_TOKENS": "999999"},
        {"RISK_MAX_POSITIONS": "leak-me-123"},
        {"KIWOOM_ENV": "prod", "KIWOOM_PROD_APP_KEY": "leak-me-123"},
        {"KIWOOM_REST_BASE_URL": "https://user:leak-me-123@host.example.com"},
        {"LIVE_TRADING_ACK": "leak-me-123", "KIWOOM_ENV": "prod", **PROD_KEYS},
        {"KIWOOM_WIRE_LIMIT_OVERRIDES": '{"leak-me-123": "x"}'},
        {"TELEGRAM_ALLOWED_CHAT_IDS": "leak-me-123"},
    ],
)
def test_config_errors_name_the_setting_but_never_echo_the_value(values: dict[str, str]) -> None:
    with pytest.raises(ConfigError) as caught:
        trader(values)
    text = " ".join([str(caught.value), caught.value.safe_message_ko, *caught.value.problems])
    assert "leak-me-123" not in text
    assert all(re.match(r"^[A-Z][A-Z0-9_, ]*: ", problem) for problem in caught.value.problems)


def test_redacted_summary_is_json_plain_and_covers_the_model() -> None:
    s = trader({"RISK_FLATTEN_ON_DATES": "2026-12-30", "KIWOOM_WIRE_LIMIT_OVERRIDES": '{"a": 1}'})
    summary = st.redacted_summary(s)
    assert json.loads(json.dumps(summary)) == summary
    assert set(summary) == {name.upper() for name in TraderSettings.model_fields}
    assert summary["RISK_PER_TRADE_PCT"] == "0.5"
    assert summary["RISK_MAX_POSITIONS"] == 5
    assert summary["RISK_ALLOW_ADD"] is False
    assert summary["KIWOOM_ENV"] == "sim"
    assert summary["DATA_DIR"] == "./data"
    assert summary["AGENT_REGIME_PROXIES"] == ["069500", "229200"]
    assert summary["RISK_FLATTEN_ON_DATES"] == ["2026-12-30"]
    assert summary["KIWOOM_WIRE_LIMIT_OVERRIDES"] == {"a": 1}
    api_summary = st.redacted_summary(ApiSettings.from_mapping(API_BASE))
    assert set(api_summary) == {name.upper() for name in ApiSettings.model_fields}
    assert api_summary["DASHBOARD_SESSION_SECRET"] == "***"


def test_rendered_summary_groups_by_section_and_can_show_only_changes() -> None:
    s = trader({"RISK_MAX_POSITIONS": "7", "LOG_LEVEL": "debug"})
    full = st.render_redacted_summary(s).splitlines()
    assert full[0] == "[common]"
    assert "KIWOOM_ENV=sim" in full
    assert "RISK_MAX_POSITIONS=7" in full
    assert 'AGENT_REGIME_PROXIES=["069500", "229200"]' in full
    changed = st.render_redacted_summary(s, explicit_only=True).splitlines()
    assert changed == ["[common]", "LOG_LEVEL=DEBUG", "[risk]", "RISK_MAX_POSITIONS=7"]
    assert st.render_redacted_summary(trader(), explicit_only=True) == ""


def test_setting_sources() -> None:
    s = trader({"RISK_MAX_POSITIONS": "7", "RISK_PER_TRADE_PCT": "0.4"})
    sources = st.setting_sources(s, runtime_keys=["risk_per_trade_pct", "LLM_MODE"])
    assert sources["RISK_MAX_POSITIONS"] is SettingSource.ENV
    assert sources["RISK_PER_TRADE_PCT"] is SettingSource.RUNTIME
    assert sources["LLM_MODE"] is SettingSource.RUNTIME
    assert sources["RISK_MAX_ENTRIES_PER_DAY"] is SettingSource.DEFAULT
    assert set(sources) == set(st.redacted_summary(s))


# --------------------------------------------------------------------------- 카탈로그와 예시 파일


def test_catalogue_covers_both_models_exactly_once() -> None:
    catalogue = st.setting_catalogue()
    names = [info.name for info in catalogue]
    assert len(names) == len(set(names)) == 302
    assert st.setting_names() == set(names)
    declared = {name.upper() for name in TraderSettings.model_fields} | {
        name.upper() for name in ApiSettings.model_fields
    }
    assert set(names) == declared
    for info in catalogue:
        assert info.field == info.name.lower()
        assert info.description_ko, info.name
        assert info.type_text, info.name
        assert info.section_title_ko, info.name
        assert info.services, info.name
        assert st.is_setting_like(info.name), info.name
        if info.secret:
            assert info.default_text == "", info.name


def test_common_settings_are_shared_and_the_rest_are_not() -> None:
    by_name = {info.name: info for info in st.setting_catalogue()}
    both = (ProcessKind.TRADER, ProcessKind.API)
    shared = {name for name, info in by_name.items() if info.services == both}
    assert shared == {name.upper() for name in CommonSettings.model_fields}
    assert shared == {
        "KIWOOM_ENV",
        "TRADING_MODE",
        "DATA_DIR",
        "APP_DOTENV",
        "APP_GIT_SHA",
        "LOG_LEVEL",
        "LOG_FORMAT",
        "CONTROL_HEARTBEAT_INTERVAL_S",
        "CONTROL_HEARTBEAT_STALE_S",
        "CONTROL_EVENT_TAIL_INTERVAL_S",
        "CONTROL_QUOTE_TAIL_INTERVAL_S",
        "SQLITE_BUSY_TIMEOUT_MS",
        "SQLITE_BUSY_RETRIES",
        "SQLITE_BUSY_RETRIES_CRITICAL",
        "SQLITE_TX_SLOW_MS",
    }
    assert by_name["DASHBOARD_SESSION_SECRET"].services == (ProcessKind.API,)
    assert by_name["RISK_MAX_POSITIONS"].services == (ProcessKind.TRADER,)
    assert by_name["KIWOOM_ENV"].aliases == ("KIWOOM_MODE",)
    assert by_name["RISK_MAX_POSITIONS"].runtime is True
    assert by_name["RISK_MAX_DRAWDOWN_PCT"].runtime is False


def test_section_sizes() -> None:
    sizes: dict[str, int] = {}
    for info in st.setting_catalogue():
        sizes[info.section] = sizes.get(info.section, 0) + 1
    assert sizes == {
        "common": 15,
        "trading": 5,
        "kiwoom": 18,
        "kit": 6,
        "llm": 20,
        "agent": 17,
        "approval": 6,
        "risk": 46,
        "stops": 14,
        "exec": 23,
        "reconcile": 6,
        "marketdata": 10,
        "sched": 12,
        "control": 3,
        "system": 10,
        "retention": 10,
        "shutdown": 5,
        "telegram": 13,
        "dashboard": 7,
        "api": 14,
        "sim": 9,
        "wire": 33,
    }


def test_status_recheck_interval_can_be_switched_off() -> None:
    """장중 종목 기준 정보 재조회(거래정지 감지). 0은 "끔"이고 음수는 없다."""
    name = "MARKETDATA_STATUS_RECHECK_INTERVAL_S"
    assert trader().marketdata_status_recheck_interval_s == 300
    assert trader({name: "0"}).marketdata_status_recheck_interval_s == 0
    assert trader({name: "60"}).marketdata_status_recheck_interval_s == 60
    assert trader_problem_names({name: "-1"}) == {name}
    info = {item.name: item for item in st.setting_catalogue()}[name]
    assert info.section == "marketdata"
    assert info.default_text == "300"
    assert not info.secret
    assert not info.runtime
    assert info.services == (ProcessKind.TRADER,)
    assert name.lower() not in ApiSettings.model_fields


def test_env_example_on_disk_is_the_rendered_catalogue() -> None:
    assert ENV_EXAMPLE.read_text(encoding="utf-8") == st.render_env_example()


def test_env_example_lists_every_setting_with_a_korean_comment() -> None:
    text = st.render_env_example()
    lines = text.splitlines()
    scanned = st.scan_env_file(text)
    assert set(scanned) == st.setting_names()
    assert st.unknown_setting_names(scanned) == ()
    by_name = {info.name: info for info in st.setting_catalogue()}
    for index, line in enumerate(lines):
        if not line or line.startswith("#"):
            continue
        name = line.split("=", 1)[0]
        info = by_name[name]
        assert lines[index - 2] == f"# {info.description_ko}"
        assert re.search(r"[가-힣]", lines[index - 2]), name
        assert lines[index - 1].startswith("#   ["), name
        assert line == f"{name}={info.default_text}"
    assert all(len(line) <= 120 for line in lines)


def test_env_example_holds_no_secrets_and_no_wire_values() -> None:
    scanned = st.scan_env_file(st.render_env_example())
    for info in st.setting_catalogue():
        if info.secret or info.name.startswith(st.WIRE_PREFIX):
            assert scanned[info.name] is False, info.name
    assert scanned["LIVE_TRADING_ACK"] is False
    assert scanned["KIWOOM_REST_BASE_URL"] is False
    assert scanned["KIWOOM_WS_URL"] is False


def test_env_example_loads_as_the_safe_defaults() -> None:
    loaded = st.load_trader_settings(env_file=ENV_EXAMPLE, use_process_env=False)
    assert loaded.model_dump() == trader().model_dump()
    assert loaded.profile == "sim-live"
    assert loaded.is_real_money is False
    assert st.load_common_settings(env_file=ENV_EXAMPLE, use_process_env=False).profile == (
        "sim-live"
    )
    # api는 세션 비밀이 비어 있어 예시 그대로는 뜨지 않는다(일부러 그렇다).
    api_problems = problems_of(
        lambda: st.load_api_settings(env_file=ENV_EXAMPLE, use_process_env=False)
    )
    assert names_in(api_problems) == {"DASHBOARD_SESSION_SECRET"}


def test_per_service_examples_are_subsets() -> None:
    union = st.scan_env_file(st.render_env_example())
    for_trader = st.scan_env_file(st.render_env_example(TraderSettings))
    for_api = st.scan_env_file(st.render_env_example(ApiSettings))
    assert set(for_trader) == {name.upper() for name in TraderSettings.model_fields}
    assert set(for_api) == {name.upper() for name in ApiSettings.model_fields}
    assert set(for_trader) | set(for_api) == set(union)
    assert "DASHBOARD_SESSION_SECRET" not in for_trader
    assert not {"LLM_API_KEY", "KIWOOM_PROD_APP_KEY", "TELEGRAM_BOT_TOKEN"} & set(for_api)


@pytest.mark.parametrize(
    "pattern",
    [r"\bk[at]\d{5}\b", r"\bau1000\d\b", r"openapi\.com", r"/api/dostk"],
)
def test_settings_and_example_contain_no_broker_wire_names(pattern: str) -> None:
    """한 모듈 규칙(W-1): 와이어 이름과 브로커 호스트는 브로커 어댑터에만 있다."""
    source = Path(st.__file__).read_text(encoding="utf-8")
    for text in (source, st.render_env_example()):
        assert re.search(pattern, text, flags=re.IGNORECASE) is None


# --------------------------------------------------------------------------- api


def test_api_needs_a_long_session_secret() -> None:
    assert names_in(problems_of(lambda: ApiSettings.from_mapping({}))) == {
        "DASHBOARD_SESSION_SECRET"
    }
    short = problems_of(lambda: ApiSettings.from_mapping({"DASHBOARD_SESSION_SECRET": "s" * 31}))
    assert short == ("DASHBOARD_SESSION_SECRET: 32자 이상이어야 한다",)
    api = ApiSettings.from_mapping(API_BASE)
    assert (api.api_host, api.api_port, api.dashboard_admin_username) == ("0.0.0.0", 8000, "admin")
    assert api.dashboard_password_hash is None
    assert api.api_docs_enabled is False
    assert api.dashboard_session_ttl_s == 43_200


@pytest.mark.parametrize(
    "broken",
    [
        "scrypt",  # `$` 뒤가 보간으로 사라진 모양
        "scrypt$32768$8$1$c2FsdA==",
        "scrypt$16384$8$1$c2FsdA==$aGFzaA==",
        "bcrypt$32768$8$1$c2FsdA==$aGFzaA==",
        "plain-password",
    ],
)
def test_broken_password_hash_points_at_dollar_interpolation(broken: str) -> None:
    problems = problems_of(
        lambda: ApiSettings.from_mapping({**API_BASE, "DASHBOARD_PASSWORD_HASH": broken})
    )
    assert names_in(problems) == {"DASHBOARD_PASSWORD_HASH"}
    assert "작은따옴표" in problems[0]
    assert broken not in problems[0]


def test_api_bounds() -> None:
    def names(values: dict[str, str]) -> set[str]:
        return names_in(problems_of(lambda: ApiSettings.from_mapping({**API_BASE, **values})))

    assert names({"API_PAGE_LIMIT_DEFAULT": "100", "API_PAGE_LIMIT_MAX": "50"}) == {
        "API_PAGE_LIMIT_DEFAULT"
    }
    assert names({"API_PAGE_LIMIT_MAX": "201"}) == {"API_PAGE_LIMIT_MAX"}
    assert names({"DASHBOARD_SESSION_TTL_S": "86401"}) == {"DASHBOARD_SESSION_TTL_S"}
    assert names({"API_PORT": "70000"}) == {"API_PORT"}
    for origin in ("https://ops.example.com/", "ops.example.com", "https://ops.example.com/x"):
        assert names({"API_ALLOWED_ORIGINS": origin}) == {"API_ALLOWED_ORIGINS"}
    ok = ApiSettings.from_mapping(
        {**API_BASE, "API_ALLOWED_ORIGINS": "https://ops.example.com, http://127.0.0.1:8000"}
    )
    assert ok.api_allowed_origins == ("https://ops.example.com", "http://127.0.0.1:8000")


def test_common_settings_load_without_any_secret() -> None:
    common = CommonSettings.from_mapping({"KIWOOM_ENV": "prod", "DATA_DIR": "/data"})
    assert common.ledger_path == Path("/data/prod-live/ledger.sqlite3")
    assert names_in(
        problems_of(lambda: CommonSettings.from_mapping({"CONTROL_HEARTBEAT_STALE_S": "9"}))
    ) == {"CONTROL_HEARTBEAT_STALE_S"}


# --------------------------------------------------------------------------- 런타임 설정


def test_runtime_whitelist() -> None:
    specs = st.RUNTIME_SETTING_SPECS
    assert {
        key: (
            spec.kind,
            spec.looser_is,
            None if spec.minimum is None else str(spec.minimum),
            spec.min_exclusive,
            None if spec.maximum is None else str(spec.maximum),
            spec.nullable,
        )
        for key, spec in specs.items()
    } == {
        "APPROVAL_MODE": (SettingKind.ENUM, LooserIs.CUSTOM, None, False, None, False),
        "APPROVAL_MANUAL_ABOVE_KRW": (SettingKind.INT, LooserIs.HIGHER, "0", False, None, False),
        "LLM_MODE": (SettingKind.ENUM, LooserIs.CUSTOM, None, False, None, False),
        "RISK_MAX_POSITIONS": (SettingKind.INT, LooserIs.HIGHER, "1", False, "20", False),
        "RISK_MAX_ENTRIES_PER_DAY": (SettingKind.INT, LooserIs.HIGHER, "0", False, "20", False),
        "RISK_PER_TRADE_PCT": (SettingKind.DECIMAL, LooserIs.HIGHER, "0", True, "2.0", False),
        "RISK_MAX_POSITION_PCT": (SettingKind.DECIMAL, LooserIs.HIGHER, "0", True, "30", False),
        "RISK_MAX_GROSS_EXPOSURE_PCT": (
            SettingKind.DECIMAL,
            LooserIs.HIGHER,
            "0",
            True,
            "100",
            False,
        ),
        "RISK_DAILY_LOSS_LIMIT_PCT": (SettingKind.DECIMAL, LooserIs.HIGHER, "0", True, "10", False),
        "RISK_MAX_ORDER_KRW": (SettingKind.INT, LooserIs.HIGHER, "1", False, "50000000", True),
        "TELEGRAM_NOTIFY_ORDER_ACCEPTED": (
            SettingKind.BOOL,
            LooserIs.NEITHER,
            None,
            False,
            None,
            False,
        ),
    }
    assert specs["APPROVAL_MODE"].choices == ("manual", "manual_above", "auto")
    assert specs["LLM_MODE"].choices == ("off", "rules", "llm")
    for key, spec in specs.items():
        assert spec.key == key
        assert spec.label_ko
        assert key.lower() in TraderSettings.model_fields
        if key in st.HARD_LIMITS:
            assert spec.maximum == st.HARD_LIMITS[key]
    assert st.runtime_setting_spec("risk_max_positions") is specs["RISK_MAX_POSITIONS"]
    assert problems_of(lambda: st.runtime_setting_spec("RISK_MAX_DRAWDOWN_PCT")) == (
        "RISK_MAX_DRAWDOWN_PCT: 런타임에 바꿀 수 없는 설정이다",
    )


@pytest.mark.parametrize(
    ("key", "value", "stored"),
    [
        ("RISK_MAX_POSITIONS", 3, 3),
        ("RISK_MAX_POSITIONS", "3", 3),
        ("risk_max_positions", 20, 20),
        ("RISK_PER_TRADE_PCT", "0.50", "0.50"),
        ("RISK_PER_TRADE_PCT", 1, "1"),
        ("RISK_PER_TRADE_PCT", "2.0", "2.0"),
        ("RISK_MAX_ENTRIES_PER_DAY", 0, 0),
        ("RISK_MAX_ORDER_KRW", None, None),
        ("RISK_MAX_ORDER_KRW", 50_000_000, 50_000_000),
        ("APPROVAL_MODE", "manual", "manual"),
        ("LLM_MODE", "off", "off"),
        ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", True, True),
        ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", "false", False),
    ],
)
def test_runtime_values_are_normalised_for_storage(key: str, value: Any, stored: Any) -> None:
    result = st.normalize_runtime_value(key, value)
    assert result == stored
    assert type(result) is type(stored)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RISK_MAX_POSITIONS", 21),
        ("RISK_MAX_POSITIONS", 0),
        ("RISK_MAX_POSITIONS", "2.5"),
        ("RISK_MAX_POSITIONS", True),
        ("RISK_MAX_POSITIONS", None),
        ("RISK_MAX_POSITIONS", [3]),
        ("RISK_PER_TRADE_PCT", "0"),
        ("RISK_PER_TRADE_PCT", "2.01"),
        ("RISK_PER_TRADE_PCT", "NaN"),
        ("RISK_PER_TRADE_PCT", "abc"),
        ("RISK_MAX_ORDER_KRW", 50_000_001),
        ("RISK_MAX_ORDER_KRW", 0),
        ("APPROVAL_MODE", "AUTO"),
        ("APPROVAL_MODE", "sometimes"),
        ("LLM_MODE", 1),
        ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", "maybe"),
        ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", 1),
        ("RISK_MAX_DRAWDOWN_PCT", "5"),
        ("LIVE_TRADING_ACK", LIVE_TRADING_ACK_PHRASE),
        ("KIWOOM_ENV", "prod"),
    ],
)
def test_runtime_values_outside_the_whitelist_or_range_are_refused(key: str, value: Any) -> None:
    problems = problems_of(lambda: st.normalize_runtime_value(key, value))
    assert names_in(problems) == {key.upper()}


@pytest.mark.parametrize(
    ("key", "old", "new", "loosening"),
    [
        ("RISK_MAX_POSITIONS", 5, 6, True),
        ("RISK_MAX_POSITIONS", 5, 4, False),
        ("RISK_MAX_POSITIONS", 5, 5, False),
        ("RISK_PER_TRADE_PCT", "0.5", "0.50", False),
        ("RISK_PER_TRADE_PCT", "0.5", "1.0", True),
        ("RISK_PER_TRADE_PCT", "0.9", "0.10", False),
        ("RISK_MAX_ORDER_KRW", 1_000_000, None, True),
        ("RISK_MAX_ORDER_KRW", None, 1_000_000, False),
        ("RISK_MAX_ORDER_KRW", None, None, False),
        ("APPROVAL_MANUAL_ABOVE_KRW", 1_000_000, 2_000_000, True),
        ("APPROVAL_MODE", "manual", "auto", True),
        ("APPROVAL_MODE", "manual", "manual_above", True),
        ("APPROVAL_MODE", "auto", "manual_above", False),
        ("LLM_MODE", "off", "rules", True),
        ("LLM_MODE", "rules", "llm", True),
        ("LLM_MODE", "llm", "off", False),
        ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", False, True, False),
        ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", True, False, False),
    ],
)
def test_loosening_direction(key: str, old: Any, new: Any, loosening: bool) -> None:
    assert st.is_loosening(key, old, new) is loosening


def test_runtime_value_of_matches_the_stored_form() -> None:
    s = trader({"RISK_MAX_ORDER_KRW": "3000000"})
    assert {key: st.runtime_value_of(s, key) for key in st.RUNTIME_SETTING_SPECS} == {
        "APPROVAL_MODE": "auto",
        "APPROVAL_MANUAL_ABOVE_KRW": 1_000_000,
        "LLM_MODE": "rules",
        "RISK_MAX_POSITIONS": 5,
        "RISK_MAX_ENTRIES_PER_DAY": 3,
        "RISK_PER_TRADE_PCT": "0.5",
        "RISK_MAX_POSITION_PCT": "15",
        "RISK_MAX_GROSS_EXPOSURE_PCT": "80",
        "RISK_DAILY_LOSS_LIMIT_PCT": "2.0",
        "RISK_MAX_ORDER_KRW": 3_000_000,
        "TELEGRAM_NOTIFY_ORDER_ACCEPTED": False,
    }
    for key in st.RUNTIME_SETTING_SPECS:
        current = st.runtime_value_of(s, key)
        assert st.normalize_runtime_value(key, current) == current
        assert st.is_loosening(key, current, current) is False


def test_runtime_overrides_produce_a_fully_validated_copy() -> None:
    base = trader({**MOCK, "RISK_MAX_POSITIONS": "4", "RISK_MAX_ORDER_KRW": "3000000"})
    assert base.with_runtime_overrides({}) is base
    changed = base.with_runtime_overrides(
        {
            "RISK_MAX_POSITIONS": 2,
            "RISK_PER_TRADE_PCT": "0.25",
            "APPROVAL_MODE": "manual",
            "RISK_MAX_ORDER_KRW": None,
            "TELEGRAM_NOTIFY_ORDER_ACCEPTED": True,
        }
    )
    assert (changed.risk_max_positions, changed.risk_per_trade_pct) == (2, Decimal("0.25"))
    assert changed.approval_mode is ApprovalMode.MANUAL
    assert changed.risk_max_order_krw is None
    assert changed.telegram_notify_order_accepted is True
    # 나머지는 그대로이고, 원본은 바뀌지 않는다.
    assert changed.profile == "mock-live"
    assert changed.kiwoom_credentials() is not None
    assert (base.risk_max_positions, base.risk_max_order_krw) == (4, 3_000_000)


def test_runtime_overrides_cannot_bypass_validation() -> None:
    base = trader({"RISK_MIN_ORDER_KRW": "100000"})
    assert names_in(
        problems_of(lambda: base.with_runtime_overrides({"RISK_MAX_POSITIONS": 21}))
    ) == {"RISK_MAX_POSITIONS"}
    assert names_in(problems_of(lambda: base.with_runtime_overrides({"KIWOOM_ENV": "prod"}))) == {
        "KIWOOM_ENV"
    }
    # 덮어쓴 뒤의 모순도 잡는다.
    assert names_in(
        problems_of(lambda: base.with_runtime_overrides({"RISK_MAX_ORDER_KRW": 50_000}))
    ) == {"RISK_MAX_ORDER_KRW"}
    # 실거래에서 자동 승인으로 돌아가는 길은 런타임 설정으로도 열리지 않는다.
    real = trader(REAL)
    assert names_in(
        problems_of(lambda: real.with_runtime_overrides({"APPROVAL_MODE": "auto"}))
    ) == {"APPROVAL_MODE"}
    several = problems_of(
        lambda: base.with_runtime_overrides({"RISK_MAX_POSITIONS": 0, "LLM_MODE": "maybe"})
    )
    assert names_in(several) == {"RISK_MAX_POSITIONS", "LLM_MODE"}


def test_secret_fields_stay_secret_typed() -> None:
    s = _with_secrets()
    for name in SECRETS:
        assert isinstance(getattr(s, name.lower()), SecretStr)

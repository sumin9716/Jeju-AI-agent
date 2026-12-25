"""설정 카탈로그(5.6절, 6.9절, 10절, 부록 B.1). 설정 이름은 전부 여기에만 선언한다.

읽는 법
- 환경 변수 이름 = 필드 이름의 대문자(`risk_max_positions` ↔ `RISK_MAX_POSITIONS`). 중첩 없음.
- 우선순위: 환경 변수 > env 파일(`APP_DOTENV=true`일 때만) > 코드 기본값. 화이트리스트
  (`RUNTIME_SETTING_SPECS`)의 키만 `runtime_settings` 테이블이 그 위를 덮는다.
- 모델은 `TraderSettings`와 `ApiSettings` 둘이다. ★ 항목(`CommonSettings`)은 둘 다 갖는다.
  비밀은 서비스별로 나뉜다: trader는 키움 키·LLM 키·Telegram 토큰, api는 대시보드 비밀만 받는다.
- 프로덕션은 `load_trader_settings()` / `load_api_settings()`로 읽는다. 모르는 변수와 모순을 모두
  모아 `ConfigError`(종료 코드 78)로 올리며, 메시지에는 **이름과 이유만** 담긴다(값은 없다).
- 테스트·시뮬레이터는 `TraderSettings.from_mapping({...})`를 쓴다. 프로세스 환경과 env 파일을 전혀
  읽지 않으므로 실행 환경에 좌우되지 않는다.

지키는 것
- 실거래 관문(I-1): `prod` + `live`는 `LIVE_TRADING_ACK`가 정해진 문구일 때만 만들어진다.
- 와이어 스위치(`KIWOOM_WIRE_*`)는 **타입만** 선언한다. 기본값은 `None`이고 그 뜻은 "브로커
  어댑터의 기본값"이다. 실제 와이어 값은 이 파일에 없다(한 모듈 규칙).
- import 시점에 환경이나 파일을 읽지 않는다.
"""

import json
import os
import re
from collections.abc import Iterable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from functools import cache
from pathlib import Path
from types import MappingProxyType, NoneType, UnionType
from typing import Annotated, Any, ClassVar, Final, Literal, Self, Union, get_args, get_origin
from urllib.parse import urlsplit

from pydantic import (
    AliasChoices,
    BeforeValidator,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from kiwoom_agent.core.about import (
    LIVE_TRADING_ACK_PHRASE,
    MAX_CANDIDATE_SLOTS,
    MAX_HOLDING_SLOTS,
    PAGE_LIMIT_MAX,
)
from kiwoom_agent.core.enums import (
    ApprovalMode,
    BrokerImpl,
    CanaryMode,
    ClockKind,
    Conviction,
    CookieSecure,
    InitialState,
    KiwoomEnv,
    LlmCacheTtl,
    LlmEffort,
    LlmFallbacks,
    LlmJsonMode,
    LlmMode,
    LlmProvider,
    LogFormat,
    LooserIs,
    ProcessKind,
    SettingKind,
    SettingSource,
    TradingMode,
    TradingState,
    ViExitPolicy,
)
from kiwoom_agent.core.errors import ConfigError
from kiwoom_agent.core.ids import profile_name
from kiwoom_agent.core.model import HhMm, JsonPlain
from kiwoom_agent.core.money import decimal_to_text

# --------------------------------------------------------------------------- 상수

# 설정 이름의 접두사(5.6절). 이 접두사로 시작하는데 카탈로그에 없는 변수는 오타로 보고 멈춘다.
KNOWN_PREFIXES: Final[tuple[str, ...]] = (
    "KIWOOM_",
    "TRADING_",
    "LLM_",
    "AGENT_",
    "APPROVAL_",
    "RISK_",
    "STOPS_",
    "EXEC_",
    "RECONCILE_",
    "MARKETDATA_",
    "MARKET_",
    "SCHED_",
    "CONTROL_",
    "SQLITE_",
    "RETENTION_",
    "BACKUP_",
    "TELEGRAM_",
    "DASHBOARD_",
    "API_",
    "SHUTDOWN_",
    "SYSTEM_",
    "SIM_",
    "KIT_",
    "LOG_",
    "APP_",
)
WIRE_PREFIX: Final = "KIWOOM_WIRE_"
# 접두사가 없는 이름은 이 넷뿐이다.
PREFIXLESS_NAMES: Final[frozenset[str]] = frozenset(
    {"DATA_DIR", "STATE_DIR", "LIVE_TRADING_ACK", "STOP_GRACE_PERIOD_S"}
)

# 런타임 설정으로도, 환경 변수로도 넘을 수 없는 한도(코드 상수). 값의 단위는 각 설정과 같다.
HARD_LIMITS: Final[Mapping[str, Decimal]] = MappingProxyType(
    {
        "RISK_PER_TRADE_PCT": Decimal("2.0"),
        "RISK_MAX_POSITION_PCT": Decimal("30"),
        "RISK_MAX_GROSS_EXPOSURE_PCT": Decimal("100"),
        "RISK_MAX_POSITIONS": Decimal("20"),
        "RISK_MAX_ENTRIES_PER_DAY": Decimal("20"),
        "RISK_DAILY_LOSS_LIMIT_PCT": Decimal("10"),
        "RISK_MAX_ORDER_KRW": Decimal("50000000"),
    }
)

# 스트리밍 없이 받을 수 있는 출력 토큰 상한(6.9절).
LLM_MAX_TOKENS_CEILING: Final = 21333
DASHBOARD_SESSION_TTL_MAX_S: Final = 86400
DASHBOARD_SESSION_SECRET_MIN_LEN: Final = 32
SIM_SPEED_MAX: Final = 60.0
DEFAULT_ENV_FILE: Final = ".env"
REDACTED: Final = "***"

_LOG_LEVELS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
_MODULE_REF: Final = r"^[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_.]*$"
_SYMBOL_RE: Final = re.compile(r"^[0-9A-Z]{6}$")
# `admin hash-password`가 만드는 형식. 다르면 env 파일의 `$` 보간으로 깨진 것으로 본다.
_PASSWORD_HASH_RE: Final = re.compile(
    r"^scrypt\$32768\$8\$1\$[A-Za-z0-9+/=_-]+\$[A-Za-z0-9+/=_-]+$"
)
_ENV_LINE_RE: Final = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_TRUE_WORDS: Final = frozenset({"1", "true", "t", "yes", "y", "on"})
_FALSE_WORDS: Final = frozenset({"0", "false", "f", "no", "n", "off"})

# 와이어 스위치의 선택지. 우리 쪽 이름이며 와이어 값이 아니다.
TokenTz = Literal["KST", "UTC"]
ExpiredTokenSignal = Literal["body_code", "top_code", "http_401"]
PagingFirstRequest = Literal["send_n", "omit"]
MarketPriceValue = Literal["empty", "omit", "zero"]
OpenOrdersShape = Literal["all_symbols", "by_symbol"]
WsAccountRegItem = Literal["empty_list", "blank_string"]
WsFillQtySource = Literal["crosscheck", "cumulative_only"]


# --------------------------------------------------------------------------- 값 변환


def _split_commas(value: object) -> object:
    """`a,b,c` 문자열을 튜플로 바꾼다(JSON 배열 표기도 받는다). 이미 목록이면 그대로."""
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except ValueError:
                raise ValueError("목록 형식이 아니다(쉼표로 구분하거나 JSON 배열)") from None
            return tuple(parsed) if isinstance(parsed, list) else parsed
        return tuple(part.strip() for part in text.split(",") if part.strip())
    if isinstance(value, list):
        return tuple(value)
    return value


def _parse_json_object(value: object) -> object:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            raise ValueError("JSON 객체 형식이 아니다") from None
    return value


# 쉼표로 구분한 목록. pydantic-settings의 JSON 해석을 끄고 직접 나눈다.
CommaStrs = Annotated[tuple[str, ...], NoDecode, BeforeValidator(_split_commas)]
CommaInts = Annotated[tuple[int, ...], NoDecode, BeforeValidator(_split_commas)]
CommaDates = Annotated[tuple[date, ...], NoDecode, BeforeValidator(_split_commas)]
OptCommaStrs = Annotated[tuple[str, ...] | None, NoDecode, BeforeValidator(_split_commas)]
OptSignals = Annotated[
    tuple[ExpiredTokenSignal, ...] | None, NoDecode, BeforeValidator(_split_commas)
]
OptIntMap = Annotated[dict[str, int] | None, NoDecode, BeforeValidator(_parse_json_object)]


def _f(default: Any, doc: str, /, **constraints: Any) -> Any:
    """`Field` 선언을 한 줄로 줄인다. `doc`은 `.env.example`과 설정 화면의 설명이 된다."""
    return Field(default, description=doc, **constraints)


def _is_loopback(host: str) -> bool:
    return host in {"localhost", "::1"} or host.startswith("127.")


def _http_url_problem(url: str) -> str | None:
    """http(s) 주소의 모양만 본다. 주소에 자격 증명을 넣으면 로그로 샐 수 있어 거부한다."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return "http(s):// 주소여야 한다"
    if parts.username or parts.password:
        return "주소에 사용자 이름·비밀번호를 넣지 않는다"
    return None


# --------------------------------------------------------------------------- 기반


_SourceMode = Literal["all", "file", "init"]
# 생성 한 번 동안 어떤 출처를 읽을지. 기본은 pydantic-settings의 관례(환경 + 넘겨받은 env 파일).
_SOURCE_MODE: ContextVar[_SourceMode] = ContextVar("kiwoom_agent_settings_sources", default="all")


class SettingsBase(BaseSettings):
    """모든 설정 모델의 기반. 불변이고, 모르는 키는 무시하며, 오류에 입력값을 싣지 않는다."""

    model_config = SettingsConfigDict(
        frozen=True,
        extra="ignore",
        hide_input_in_errors=True,
        env_ignore_empty=True,
        case_sensitive=False,
        env_file=None,
        str_strip_whitespace=True,
    )

    SECTION: ClassVar[str] = ""
    TITLE_KO: ClassVar[str] = ""

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        mode = _SOURCE_MODE.get()
        if mode == "init":
            return (init_settings,)
        if mode == "file":
            return (init_settings, dotenv_settings)
        return (init_settings, env_settings, dotenv_settings)

    @classmethod
    def from_mapping(cls, values: Mapping[str, object] | None = None) -> Self:
        """주어진 값만으로 만든다(프로세스 환경·env 파일을 읽지 않는다).

        키는 환경 변수 이름이나 필드 이름이고 대소문자를 가리지 않는다. 값은 문자열(환경 변수와 같은
        표기)이나 이미 변환된 값이다. 빈 문자열과 None은 "설정하지 않음"이다. 다른 서비스의 설정은
        무시하고, 설정 접두사를 가졌는데 카탈로그에 없는 키는 오류다.

        Raises:
            ConfigError: 모르는 키, 별칭 충돌, 검증 실패. `problems`에 이름과 이유가 담긴다.
        """
        given = {key: value for key, value in (values or {}).items() if value not in (None, "")}
        problems = [_unknown_problem(name) for name in unknown_setting_names(given)]
        problems += _alias_conflicts(given)
        if problems:
            raise ConfigError(problems=problems)
        accepted = _accepted_keys(cls)
        data: dict[str, Any] = {
            key.lower(): value for key, value in given.items() if key.lower() in accepted
        }
        token = _SOURCE_MODE.set("init")
        try:
            return cls(**data)
        except ValidationError as exc:
            raise ConfigError(problems=_validation_problems(exc)) from None
        finally:
            _SOURCE_MODE.reset(token)


# --------------------------------------------------------------------------- ★ 공통


class CommonSettings(SettingsBase):
    """★ 두 서비스가 같은 값을 받아야 하는 설정. 원장 위치만 필요한 도구도 이 모델을 쓴다."""

    SECTION: ClassVar[str] = "common"
    TITLE_KO: ClassVar[str] = "공통 (★ trader와 api에 같은 값을 준다)"

    kiwoom_env: KiwoomEnv = Field(
        KiwoomEnv.SIM,
        validation_alias=AliasChoices("kiwoom_env", "kiwoom_mode"),
        description="브로커 환경. 별칭 KIWOOM_MODE의 값 demo는 mock, real은 prod",
    )
    trading_mode: TradingMode = _f(TradingMode.LIVE, "paper는 주문을 보내지 않고 기록만 남긴다")
    data_dir: Path = _f(Path("./data"), "원장 루트 디렉터리(이미지에서는 /data)")
    app_dotenv: bool = _f(True, "env 파일을 읽을지(이미지에서는 false). 프로세스 환경에서만 판정")
    app_git_sha: str = _f("unknown", "빌드 식별자")
    log_level: str = _f("INFO", "로그 수준(DEBUG|INFO|WARNING|ERROR|CRITICAL)")
    log_format: LogFormat = _f(LogFormat.JSON, "로그 형식")
    control_heartbeat_interval_s: int = _f(5, "heartbeat 주기(초)", ge=1)
    control_heartbeat_stale_s: int = _f(20, "heartbeat가 이보다 오래되면 trader 다운(초)", ge=2)
    control_event_tail_interval_s: float = _f(0.25, "api의 이벤트 꼬리 읽기 주기(초)", gt=0)
    control_quote_tail_interval_s: float = _f(1.0, "api의 시세 꼬리 읽기 주기(초)", gt=0)
    sqlite_busy_timeout_ms: int = _f(5000, "잠금 대기 한도인 SQLite busy_timeout(ms)", ge=0)
    sqlite_busy_retries: int = _f(2, "쓰기 잠금 경합 시 재시도 횟수", ge=0)
    sqlite_busy_retries_critical: int = _f(8, "중요한 쓰기의 재시도 횟수", ge=0)
    sqlite_tx_slow_ms: int = _f(100, "이보다 느린 트랜잭션을 경고(ms)", ge=1)

    @field_validator("kiwoom_env", mode="before")
    @classmethod
    def _env_value_alias(cls, value: object) -> object:
        # 스타터킷 관례(demo/real)를 그대로 받아 준다.
        if isinstance(value, str):
            text = value.strip().lower()
            return {"demo": "mock", "real": "prod"}.get(text, text)
        return value

    @field_validator("log_level", mode="after")
    @classmethod
    def _log_level_name(cls, value: str) -> str:
        level = value.upper()
        if level not in _LOG_LEVELS:
            raise ValueError("DEBUG, INFO, WARNING, ERROR, CRITICAL 중 하나여야 한다")
        return level

    @model_validator(mode="after")
    def _check_common(self) -> Self:
        _raise_if(_common_problems(self))
        return self

    @property
    def profile(self) -> str:
        """`<KIWOOM_ENV>-<TRADING_MODE>`. 원장 디렉터리·쿠키 이름·토큰 캐시를 가른다."""
        return profile_name(self.kiwoom_env, self.trading_mode)

    @property
    def profile_dir(self) -> Path:
        return self.data_dir / self.profile

    @property
    def ledger_path(self) -> Path:
        return self.profile_dir / "ledger.sqlite3"

    @property
    def checkpoint_path(self) -> Path:
        return self.profile_dir / "checkpoints.sqlite3"

    @property
    def lock_path(self) -> Path:
        return self.profile_dir / "trader.lock"

    @property
    def reports_dir(self) -> Path:
        return self.profile_dir / "reports"

    @property
    def backups_dir(self) -> Path:
        return self.profile_dir / "backups"

    @property
    def conformance_dir(self) -> Path:
        return self.profile_dir / "conformance"


# --------------------------------------------------------------------------- trader 구역


class _TradingSection(SettingsBase):
    SECTION: ClassVar[str] = "trading"
    TITLE_KO: ClassVar[str] = "거래 모드와 안전 인터록"

    live_trading_ack: str = _f("", "prod + live에 필요한 확인 문구(I-UNDERSTAND-REAL-MONEY)")
    trading_initial_state: InitialState = _f(
        InitialState.AUTO, "새 원장의 첫 거래 상태. auto는 sim이면 RUNNING, 그 밖은 PAUSED"
    )
    trading_resume_after_restart: bool = _f(
        True, "RUNNING이었고 복구가 깨끗하면 재시작 뒤에도 RUNNING 유지"
    )
    trading_manual_orders_enabled: bool = _f(True, "수동 청산 명령 허용")
    state_dir: Path = _f(
        Path("./state"), "trader 전용 상태 디렉터리(토큰 캐시, 이미지에서는 /state)"
    )


class _KiwoomSection(SettingsBase):
    SECTION: ClassVar[str] = "kiwoom"
    TITLE_KO: ClassVar[str] = "키움 연결"

    kiwoom_broker_impl: BrokerImpl = _f(
        BrokerImpl.KIWOOM, "kit이면 스타터킷이 토큰과 조회를 맡는다"
    )
    kiwoom_mock_app_key: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices("kiwoom_mock_app_key", "app_key_mock"),
        description="모의투자 앱 키. 별칭 APP_KEY_MOCK",
    )
    kiwoom_mock_app_secret: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices("kiwoom_mock_app_secret", "app_secret_mock"),
        description="모의투자 시크릿 키. 별칭 APP_SECRET_MOCK",
    )
    kiwoom_prod_app_key: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices("kiwoom_prod_app_key", "app_key"),
        description="실전 앱 키. 별칭 APP_KEY",
    )
    kiwoom_prod_app_secret: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices("kiwoom_prod_app_secret", "app_secret"),
        description="실전 시크릿 키. 별칭 APP_SECRET",
    )
    kiwoom_account_no: SecretStr | None = _f(
        None, "계좌번호. 있으면 계좌 확인 결과와 대조하고 다르면 KILLED로 멈춘다(sim 제외)"
    )
    kiwoom_rest_base_url: str | None = _f(None, "REST 호스트 덮어쓰기(비우면 환경별 기본값)")
    kiwoom_ws_url: str | None = _f(None, "WebSocket 주소 덮어쓰기(비우면 환경별 기본값)")
    kiwoom_http_connect_timeout_s: float = _f(3.0, "HTTP 연결 타임아웃(초)", gt=0)
    kiwoom_http_read_timeout_s: float = _f(8.0, "HTTP 읽기 타임아웃(초)", gt=0)
    kiwoom_http_write_timeout_s: float = _f(5.0, "HTTP 쓰기 타임아웃(초)", gt=0)
    kiwoom_http_pool_timeout_s: float = _f(2.0, "HTTP 연결 풀 대기 타임아웃(초)", gt=0)
    kiwoom_query_total_timeout_s: float = _f(
        20.0, "조회 메서드 하나(페이지·재시도 포함)의 전체 기한(초)", gt=0
    )
    kiwoom_order_total_timeout_s: float = _f(
        12.0, "주문·취소 요청 하나의 전체 기한(초, 유량 대기 포함)", gt=0
    )
    kiwoom_token_cache_path: Path | None = _f(
        None, "토큰 캐시 파일(비우면 STATE_DIR/<프로필>/kiwoom_token.json, 권한 0600)"
    )
    kiwoom_token_refresh_margin_s: int = _f(600, "만료까지 이만큼 남으면 미리 재발급(초)", ge=0)
    kiwoom_breaker_fail_threshold: int = _f(5, "회로 차단기를 여는 연속 실패 수", ge=1)
    kiwoom_breaker_open_s: int = _f(30, "회로 차단 유지 시간(초)", ge=1)


class _KitSection(SettingsBase):
    SECTION: ClassVar[str] = "kit"
    TITLE_KO: ClassVar[str] = "스타터킷"

    kit_facade: str | None = _f(None, "킷 브로커 객체 위치(module:object)", pattern=_MODULE_REF)
    kit_agent: str | None = _f(
        None, "킷 에이전트 템플릿 위치(module:callable)", pattern=_MODULE_REF
    )
    kit_orders_via_kit: bool = _f(False, "주문도 킷으로 보낸다(아래 확인이 함께 있어야 한다)")
    kit_order_retry_free_ack: bool = _f(
        False, "킷이 주문을 스스로 재시도하지 않음을 운영자가 확인했다"
    )
    kit_call_deadline_s: float = _f(12.0, "킷 동기 호출 기한(초)", gt=0)
    kit_path: Path = _f(Path("/app/kit"), "킷 코드 위치")


class _LlmSection(SettingsBase):
    SECTION: ClassVar[str] = "llm"
    TITLE_KO: ClassVar[str] = "LLM"

    llm_mode: LlmMode = _f(LlmMode.RULES, "llm|rules|off. 별칭 값 claude는 llm")
    llm_provider: LlmProvider = _f(LlmProvider.ANTHROPIC, "LLM 제공자")
    llm_model: str = _f("claude-opus-5-6", "모델 id(제공자별)", min_length=1)
    llm_api_key: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices("llm_api_key", "anthropic_api_key"),
        description="LLM API 키. 별칭 ANTHROPIC_API_KEY",
    )
    llm_base_url: str | None = _f(None, "제공자 엔드포인트 덮어쓰기")
    llm_deadline_s: int = _f(45, "호출 1회(재전송 포함)의 기한(초)", ge=5)
    llm_max_tokens: int = _f(16000, "출력 토큰 상한", ge=256, le=LLM_MAX_TOKENS_CEILING)
    llm_effort: LlmEffort = _f(LlmEffort.MEDIUM, "추론 강도")
    llm_cache_ttl: LlmCacheTtl = _f(LlmCacheTtl.ONE_HOUR, "프롬프트 캐시 수명")
    llm_fallbacks: LlmFallbacks = _f(LlmFallbacks.DEFAULT, "거절 시 서버 측 대체 모델 사용")
    llm_json_mode: LlmJsonMode = _f(LlmJsonMode.JSON_SCHEMA, "openai_compat의 출력 강제 방식")
    llm_retry_min_budget_s: int = _f(20, "재전송에 필요한 최소 잔여 예산(초)", ge=0)
    llm_daily_budget_usd: Decimal = _f(Decimal("5.00"), "일일 비용 상한(USD)", ge=0)
    llm_fail_streak: int = _f(3, "차단기를 여는 연속 실패 수", ge=1)
    llm_breaker_cooldown_s: int = _f(900, "차단기 유지 시간(초)", ge=1)
    llm_fallback_allow_entries: bool = _f(
        False, "차단기가 열린 동안 규칙 모델의 진입을 허용(기본은 보유 관리만)"
    )
    llm_price_input_usd_per_mtok: Decimal | None = _f(
        None, "입력 단가 덮어쓰기(USD/100만 토큰)", ge=0
    )
    llm_price_output_usd_per_mtok: Decimal | None = _f(
        None, "출력 단가 덮어쓰기(USD/100만 토큰)", ge=0
    )
    llm_price_cache_read_usd_per_mtok: Decimal | None = _f(
        None, "캐시 읽기 단가 덮어쓰기(USD/100만 토큰)", ge=0
    )
    llm_price_cache_write_usd_per_mtok: Decimal | None = _f(
        None, "캐시 쓰기 단가 덮어쓰기(USD/100만 토큰)", ge=0
    )

    @field_validator("llm_mode", mode="before")
    @classmethod
    def _mode_value_alias(cls, value: object) -> object:
        if isinstance(value, str):
            text = value.strip().lower()
            return "llm" if text == "claude" else text
        return value

    @field_validator("llm_base_url", mode="after")
    @classmethod
    def _base_url_shape(cls, value: str | None) -> str | None:
        if value is not None and (problem := _http_url_problem(value)):
            raise ValueError(problem)
        return value


class _AgentSection(SettingsBase):
    SECTION: ClassVar[str] = "agent"
    TITLE_KO: ClassVar[str] = "에이전트 사이클"

    agent_cycle_interval_min: int = _f(10, "사이클 간격(분)", ge=1)
    agent_first_cycle_after_open_min: int = _f(10, "첫 사이클 = 개장 + 이 값(분)", ge=0)
    agent_last_cycle_before_cont_end_min: int = _f(
        30, "마지막 사이클 = 접속매매 종료 - 이 값(분)", ge=0
    )
    agent_cycle_deadline_s: int = _f(240, "사이클 전체 기한(초, 승인 대기 제외)", ge=1)
    agent_decision_ttl_s: int = _f(120, "스냅샷 시각부터 판단이 유효한 시간(초)", ge=1)
    agent_recursion_limit: int = _f(25, "그래프 재귀 한도", ge=5)
    agent_universe_size: int = _f(40, "유니버스 크기", ge=1)
    agent_universe_etf_quota: int = _f(8, "유니버스의 ETF 몫", ge=0)
    agent_universe_min_size: int = _f(10, "유니버스가 이보다 작으면 진입 차단", ge=0)
    agent_universe_min_adv_krw: int = _f(
        5_000_000_000, "유니버스 편입 최소 일평균 거래대금(원)", ge=0
    )
    agent_shortlist_size: int = _f(12, "후보 슬롯 수", ge=1, le=MAX_CANDIDATE_SLOTS)
    agent_max_holdings_shown: int = _f(10, "보유 슬롯 수", ge=1, le=MAX_HOLDING_SLOTS)
    agent_regime_proxies: CommaStrs = _f(("069500", "229200"), "국면 대용 ETF 종목 코드(쉼표 구분)")
    agent_gate_max_skip_min: int = _f(45, "변화가 없어도 이 시간마다 한 번은 판단(분)", ge=1)
    agent_gate_holding_move_pct: Decimal = _f(
        Decimal("1.0"), "보유 종목의 의미 있는 변화 문턱(%)", ge=0
    )
    agent_gate_stop_near_pct: Decimal = _f(Decimal("1.0"), "손절가 근접 문턱(%)", ge=0)
    agent_context_max_stale_frac: Decimal = _f(
        Decimal("0.3"), "후보 중 시세가 오래된 비율이 이보다 크면 건너뜀", ge=0, le=1
    )

    @field_validator("agent_regime_proxies", mode="after")
    @classmethod
    def _proxy_symbols(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(_SYMBOL_RE.fullmatch(symbol) is None for symbol in value):
            raise ValueError("종목 코드는 6자(숫자·대문자)여야 한다")
        return value


class _ApprovalSection(SettingsBase):
    SECTION: ClassVar[str] = "approval"
    TITLE_KO: ClassVar[str] = "사람 승인"

    approval_mode: ApprovalMode = _f(ApprovalMode.AUTO, "진입 주문의 승인 방식")
    approval_manual_above_krw: int = _f(
        1_000_000, "manual_above에서 승인이 필요한 예상 주문 금액(원)", ge=0
    )
    approval_ttl_s: int = _f(120, "승인 요청의 수명(초)", ge=5)
    approval_submit_grace_s: int = _f(20, "승인 뒤 제출까지의 여유(초)", ge=0)
    approval_sweep_interval_s: int = _f(2, "승인 스위퍼 주기(초)", ge=1)
    approval_allow_auto_live: bool = _f(False, "prod + live에서 자동 승인을 허용")


class _RiskSection(SettingsBase):
    SECTION: ClassVar[str] = "risk"
    TITLE_KO: ClassVar[str] = "리스크 (10.1절, 10.3절)"

    risk_canary_mode: CanaryMode = _f(CanaryMode.AUTO, "카나리(1주·1종목) 단계")
    risk_no_entry_after_open_min: int = _f(10, "개장 뒤 진입을 막는 시간(분)", ge=0)
    risk_entry_cutoff_before_cont_end_min: int = _f(
        20, "접속매매 종료 전 진입을 막는 시간(분)", ge=0
    )
    risk_max_account_age_s: int = _f(90, "진입에 허용하는 계좌 스냅샷 나이(초)", ge=1)
    risk_daily_loss_limit_pct: Decimal = _f(
        Decimal("2.0"),
        "일일 손실 한도(시작 자산 대비 %)",
        gt=0,
        le=HARD_LIMITS["RISK_DAILY_LOSS_LIMIT_PCT"],
    )
    risk_max_drawdown_pct: Decimal = _f(Decimal("8.0"), "고점 대비 낙폭 한도(%)", gt=0, le=100)
    risk_max_consec_losses: int = _f(3, "당일 연속 손실 왕복 한도", ge=1)
    risk_max_entries_per_day: int = _f(
        3, "하루 진입 수 한도", ge=0, le=int(HARD_LIMITS["RISK_MAX_ENTRIES_PER_DAY"])
    )
    risk_max_entries_per_cycle: int = _f(1, "사이클당 진입 수 한도", ge=0)
    risk_max_entry_orders_per_day: int = _f(12, "하루 진입 주문 수 한도", ge=0)
    risk_block_entries_in_risk_off: bool = _f(True, "국면이 risk_off면 진입 거부")
    risk_max_quote_age_buy_s: int = _f(5, "매수에 허용하는 시세 나이(초)", ge=1)
    risk_min_price_krw: int = _f(1000, "진입 최소 가격(원)", ge=0)
    risk_min_upper_limit_dist_pct: Decimal = _f(Decimal("8.0"), "상한가까지 최소 거리(%)", ge=0)
    risk_max_chase_pct: Decimal = _f(Decimal("12.0"), "당일 상승률 한도(%)", ge=0)
    risk_max_spread_bps: int = _f(30, "스프레드 한도(bps)", ge=0)
    risk_max_spread_ticks: int = _f(3, "스프레드 한도(틱)", ge=1)
    risk_min_adv_krw: int = _f(5_000_000_000, "20일 평균 거래대금 하한(원)", ge=0)
    risk_max_positions: int = _f(
        5, "최대 보유 종목 수", ge=1, le=int(HARD_LIMITS["RISK_MAX_POSITIONS"])
    )
    risk_allow_add: bool = _f(False, "보유 종목 추가 매수 허용")
    risk_reentry_cooldown_min: int = _f(60, "청산 뒤 재진입 대기(분)", ge=0)
    risk_max_roundtrips_per_symbol_day: int = _f(1, "종목당 하루 왕복 수 한도", ge=1)
    risk_min_conviction: Conviction = _f(Conviction.MEDIUM, "진입에 필요한 최소 확신도")
    risk_max_entry_drift_bps: int = _f(50, "스냅샷 기준가 대비 상승 이탈 한도(bps)", ge=0)
    risk_max_entry_drop_bps: int = _f(100, "스냅샷 기준가 대비 하락 이탈 한도(bps)", ge=0)
    risk_min_stop_pct: Decimal = _f(Decimal("1.5"), "손절 폭 하한(%)", gt=0)
    risk_min_stop_atr_mult: Decimal = _f(Decimal("0.5"), "손절 폭 하한의 ATR 배수", ge=0)
    risk_max_stop_pct: Decimal = _f(Decimal("6.0"), "손절 폭 상한(%)", gt=0)
    risk_min_rr: Decimal = _f(Decimal("1.5"), "익절 폭 / 손절 폭 하한", gt=0)
    risk_tp_cost_mult: Decimal = _f(Decimal("2.0"), "익절 폭이 넘어야 하는 비용 배수", ge=0)
    risk_edge_cost_mult: Decimal = _f(Decimal("3.0"), "기대 변동이 넘어야 하는 비용 배수", ge=0)
    risk_slippage_est_bps: int = _f(5, "편도 슬리피지 추정(bps)", ge=0)
    risk_max_hold_days: int = _f(5, "최대 보유 거래일", ge=1)
    risk_min_order_krw: int = _f(100_000, "최소 주문 금액(원)", ge=0)
    risk_cash_buffer_pct: Decimal = _f(Decimal("1.0"), "남겨 두는 현금 완충(%)", ge=0, le=100)
    risk_max_quote_age_sell_s: int = _f(10, "매도에 허용하는 시세 나이(초)", ge=1)
    risk_min_hold_min_for_agent_exit: int = _f(15, "재량 청산의 최소 보유 시간(분)", ge=0)
    risk_per_trade_pct: Decimal = _f(
        Decimal("0.5"), "거래당 위험(자산 대비 %)", gt=0, le=HARD_LIMITS["RISK_PER_TRADE_PCT"]
    )
    risk_max_position_pct: Decimal = _f(
        Decimal("15"), "종목당 비중 한도(%)", gt=0, le=HARD_LIMITS["RISK_MAX_POSITION_PCT"]
    )
    risk_max_gross_exposure_pct: Decimal = _f(
        Decimal("80"), "총 노출 한도(%)", gt=0, le=HARD_LIMITS["RISK_MAX_GROSS_EXPOSURE_PCT"]
    )
    risk_max_adv_participation_pct: Decimal = _f(
        Decimal("0.5"), "평균 거래대금 대비 주문 한도(%)", gt=0, le=100
    )
    risk_max_daily_turnover_pct: Decimal = _f(
        Decimal("100"), "하루 거래대금 한도(자산 대비 %)", gt=0
    )
    risk_max_order_krw: int | None = _f(
        None,
        "주문 한 건의 금액 한도(원, 비우면 절대 한도만 적용)",
        ge=1,
        le=int(HARD_LIMITS["RISK_MAX_ORDER_KRW"]),
    )
    risk_hold_overnight: bool = _f(True, "익일 보유 허용")
    risk_max_overnight_exposure_pct: Decimal = _f(Decimal("50"), "익일 노출 한도(%)", ge=0, le=100)
    risk_flatten_on_dates: CommaDates = _f(
        (), "마감 전에 전량 청산하는 날짜들(YYYY-MM-DD, 쉼표 구분)"
    )


class _StopsSection(SettingsBase):
    SECTION: ClassVar[str] = "stops"
    TITLE_KO: ClassVar[str] = "보호 청산 (10.2절)"

    stops_breakeven_arm_pct: Decimal = _f(Decimal("2.0"), "본전 손절을 거는 수익 폭(%)", ge=0)
    stops_trail_activate_pct: Decimal = _f(Decimal("3.0"), "추적 손절을 켜는 수익 폭(%)", ge=0)
    stops_trail_pct: Decimal = _f(Decimal("2.5"), "추적 손절 폭(고점 대비 %)", gt=0)
    stops_min_tighten_ticks: int = _f(2, "손절가를 조일 때의 최소 변화(틱)", ge=1)
    stops_default_stop_pct: Decimal = _f(Decimal("3.0"), "기본 계획의 손절 폭(%)", gt=0)
    stops_default_tp_pct: Decimal = _f(Decimal("7.0"), "기본 계획의 익절 폭(%)", gt=0)
    stops_confirm_ticks: int = _f(2, "이탈을 확정하는 연속 틱 수", ge=1)
    stops_hard_breach_ticks: int = _f(3, "확인 없이 즉시 청산하는 이탈 깊이(틱)", ge=1)
    stops_open_guard_s: int = _f(30, "개장 직후 판정을 미루는 시간(초)", ge=0)
    stops_retry_s: int = _f(5, "보호 청산 재시도 간격(초)", ge=1)
    stops_stale_tick_s: int = _f(30, "이 시간 틱이 없으면 사각지대로 본다(초)", ge=1)
    stops_poll_fallback_s: int = _f(10, "사각지대에서의 REST 폴링 주기(초)", ge=1)
    stops_blind_alert_s: int = _f(60, "사각지대가 이보다 길면 알림(초)", ge=1)
    stops_intent_ttl_s: int = _f(30, "보호 청산 의도의 수명(초)", ge=1)


class _ExecSection(SettingsBase):
    SECTION: ClassVar[str] = "exec"
    TITLE_KO: ClassVar[str] = "주문 실행"

    exec_submit_wait_s: float = _f(3.0, "submit의 접수 대기와 주문 전 시세 확보의 기한(초)", ge=0)
    exec_entry_marketable_ttl_s: int = _f(20, "체결 가능한 진입 주문의 수명(초)", ge=1)
    exec_entry_passive_ttl_s: int = _f(120, "수동적 진입 주문의 수명(초)", ge=1)
    exec_entry_marketable_ticks: int = _f(2, "매수 지정가 = 매도 1호가 + 이 값(틱)", ge=0)
    exec_entry_marketable_max_bps: int = _f(30, "매수 지정가의 매도 1호가 대비 상한(bps)", ge=0)
    exec_exit_normal_ticks_through: int = _f(3, "매도 지정가 = 매수 1호가 - 이 값(틱)", ge=0)
    exec_exit_urgent_ticks_through: int = _f(5, "긴급 매도 지정가의 깊이(틱)", ge=0)
    exec_exit_reprice_after_s: int = _f(5, "청산 주문 재호가까지의 시간(초)", ge=1)
    exec_exit_urgent_reprice_after_s: int = _f(5, "긴급 청산 주문 재호가까지의 시간(초)", ge=1)
    exec_exit_max_reprices: int = _f(2, "청산 주문의 재호가 횟수", ge=0)
    exec_exit_final_market: bool = _f(True, "재호가를 다 쓰면 시장가로 전환")
    exec_reprice_min_interval_s: int = _f(5, "재호가 최소 주기(초). 2 x 주문 간격 + 2 이상", ge=1)
    exec_no_new_order_before_cont_end_min: int = _f(
        2, "접속매매 종료 직전 신규 주문 금지 구간(분)", ge=0
    )
    exec_preempt_confirm_timeout_s: int = _f(5, "선점 취소 확인 대기(초)", ge=1)
    exec_cancel_confirm_timeout_s: int = _f(5, "취소 확인 대기(초)", ge=1)
    exec_unknown_first_probe_delay_s: int = _f(2, "UNKNOWN 첫 조회까지의 지연(초)", ge=0)
    exec_unknown_probe_interval_s: int = _f(5, "UNKNOWN 조회 주기(초)", ge=1)
    exec_unknown_match_window_s: int = _f(30, "후보 주문을 같은 것으로 보는 시간 창(초)", ge=1)
    exec_unknown_absence_window_s: int = _f(20, "부재 증명에 필요한 관찰 시간(초)", ge=1)
    exec_unknown_max_age_s: int = _f(120, "이 시간이 지나면 운영자에게 넘긴다(초)", ge=1)
    exec_order_poll_interval_s: int = _f(10, "살아 있는 주문의 보조 폴링 주기(초)", ge=1)
    exec_cancel_all_deadline_s: int = _f(60, "일괄 취소 전체 기한(초)", ge=1)
    exec_vi_exit_policy: ViExitPolicy = _f(ViExitPolicy.DEFER, "VI 보류 중 청산 정책")


class _ReconcileSection(SettingsBase):
    SECTION: ClassVar[str] = "reconcile"
    TITLE_KO: ClassVar[str] = "대사"

    reconcile_light_interval_s: int = _f(60, "주문·체결 범위 대사 주기(초)", ge=1)
    reconcile_full_interval_s: int = _f(300, "전체 대사 주기(초)", ge=1)
    reconcile_event_debounce_s: int = _f(2, "대사 요청을 묶는 시간(초)", ge=0)
    reconcile_mismatch_confirmations: int = _f(
        2, "불일치를 차단으로 올리기 전 연속 확인 횟수", ge=1
    )
    reconcile_cash_tolerance_krw: int = _f(10_000, "현금 추정 오차 경고 문턱(원)", ge=0)
    reconcile_adopt_external: bool = _f(True, "예상 밖 보유를 받아들여 기본 보호 계획을 붙인다")


class _MarketDataSection(SettingsBase):
    SECTION: ClassVar[str] = "marketdata"
    TITLE_KO: ClassVar[str] = "시세"

    marketdata_quote_flush_interval_s: float = _f(1.0, "최신 시세 저장 주기(초)", gt=0)
    marketdata_stale_after_s: int = _f(15, "감시 종목의 무틱 허용 시간(초)", ge=1)
    marketdata_vi_hold_s: int = _f(150, "VI 뒤 최소 보류 시간(초)", ge=0)
    marketdata_vi_hold_timeout_s: int = _f(
        180, "틱이 없어도 REST로 확인하고 보류를 푸는 시한(초)", ge=1
    )
    marketdata_rest_fallback_interval_s: int = _f(10, "스트림 단절 시 REST 보충 주기(초)", ge=1)
    marketdata_rest_fallback_max_symbols: int = _f(20, "REST 보충 대상 종목 수 상한", ge=0)
    marketdata_status_recheck_interval_s: int = _f(
        300, "장중 종목 기준 정보 재조회 주기(초). 거래정지 감지용이며 0이면 끈다", ge=0
    )
    marketdata_daily_backfill_bars: int = _f(80, "장전에 채우는 일봉 수", ge=1)
    marketdata_minute_backfill_bars: int = _f(120, "장전에 채우는 분봉 수", ge=1)
    market_closing_auction_min: int = _f(10, "종가 동시호가 길이(분)", ge=0)


class _SchedSection(SettingsBase):
    SECTION: ClassVar[str] = "sched"
    TITLE_KO: ClassVar[str] = "일정"

    sched_plan_time: HhMm = _f("00:05", "하루 일정 계획 시각(KST HH:MM)")
    sched_morning_notice_time: HhMm = _f("08:00", "아침 알림 시각(KST HH:MM)")
    sched_maintenance_time: HhMm = _f("20:30", "유지보수 시각(KST HH:MM)")
    sched_warmup_before_open_min: int = _f(45, "브로커 예열 = 개장 - 이 값(분)", ge=1)
    sched_pre_market_before_open_min: int = _f(30, "장전 작업 = 개장 - 이 값(분)", ge=1)
    sched_open_check_after_open_min: int = _f(1, "개장 확인 시작 = 개장 + 이 값(분)", ge=0)
    sched_open_check_until_min: int = _f(15, "개장 확인을 포기하는 시점 = 개장 + 이 값(분)", ge=1)
    sched_pre_close_before_cont_end_min: int = _f(
        12, "마감 전 점검 = 접속매매 종료 - 이 값(분)", ge=1
    )
    sched_close_after_close_min: int = _f(5, "마감 작업 = 장 종료 + 이 값(분)", ge=0)
    sched_eod_report_after_close_min: int = _f(20, "일일 리포트 = 장 종료 + 이 값(분)", ge=0)
    sched_default_misfire_grace_s: int = _f(60, "기본 지각 허용 시간(초)", ge=1)
    sched_calendar_warn_days: int = _f(30, "캘린더·세율 만료 경고 기준(일)", ge=1)


class _ControlSection(SettingsBase):
    SECTION: ClassVar[str] = "control"
    TITLE_KO: ClassVar[str] = "명령 처리"

    control_command_poll_interval_s: float = _f(0.25, "명령 폴링 주기(초)", gt=0)
    control_command_timeout_s: int = _f(30, "명령 실행 기한(초)", ge=1)
    control_long_command_timeout_s: int = _f(600, "오래 걸리는 명령의 실행 기한(초)", ge=1)


class _SystemSection(SettingsBase):
    SECTION: ClassVar[str] = "system"
    TITLE_KO: ClassVar[str] = "시스템 감시"

    system_clock_skew_margin_s: int = _f(2, "주문 가능 창의 양 끝에서 줄이는 여유(초)", ge=0)
    system_clock_skew_warn_s: int = _f(2, "시계 오차가 이 이상이면 경고(초)", ge=0)
    system_clock_skew_block_s: int = _f(30, "시계 오차가 이 이상이면 진입 차단(초)", ge=1)
    system_min_free_disk_mb: int = _f(500, "여유 디스크가 이보다 적으면 진입 차단(MB)", ge=0)
    system_crash_loop_starts: int = _f(5, "충돌 루프로 보는 시작 횟수", ge=2)
    system_crash_loop_window_s: int = _f(300, "충돌 루프 판정 시간 창(초)", ge=1)
    system_watchdog_loop_stall_s: int = _f(30, "이벤트 루프가 이만큼 멈추면 스스로 종료(초)", ge=1)
    system_startup_timeout_s: int = _f(180, "브로커 단계 시작 기한(초)", ge=1)
    system_guard_interval_s: int = _f(30, "시스템 감시 주기(초)", ge=1)
    sqlite_wal_warn_bytes: int = _f(268_435_456, "WAL 파일 크기 경고 문턱(바이트)", ge=1)


class _RetentionSection(SettingsBase):
    SECTION: ClassVar[str] = "retention"
    TITLE_KO: ClassVar[str] = "보존과 백업"

    retention_events_days: int = _f(90, "이벤트 보존 기간(일)", ge=1)
    retention_notifications_days: int = _f(30, "알림 보존 기간(일)", ge=1)
    retention_scheduler_runs_days: int = _f(90, "일정 실행 기록 보존 기간(일)", ge=1)
    retention_bars_1m_days: int = _f(30, "분봉 보존 기간(일)", ge=1)
    retention_ws_raw_days: int = _f(14, "실시간 원문 보존 기간(일)", ge=1)
    retention_broker_calls_days: int = _f(30, "브로커 호출 기록 보존 기간(일)", ge=1)
    retention_checkpoint_days: int = _f(7, "끝난 실행의 체크포인트 보존 기간(일)", ge=1)
    retention_equity_intraday_days: int = _f(30, "장중 자산 점 보존 기간(일)", ge=1)
    retention_sessions_days: int = _f(30, "로그인 세션 기록 보존 기간(일)", ge=1)
    backup_keep_daily: int = _f(14, "일일 백업 보관 개수", ge=1)


class _ShutdownSection(SettingsBase):
    SECTION: ClassVar[str] = "shutdown"
    TITLE_KO: ClassVar[str] = "종료"

    shutdown_budget_s: int = _f(35, "종료 예산(초)", ge=1)
    stop_grace_period_s: int = _f(
        45, "compose stop_grace_period와 같은 값(초). 예산 + 10 이상", ge=1
    )
    shutdown_graph_drain_s: int = _f(5, "그래프 실행이 경계에 닿기를 기다리는 시간(초)", ge=0)
    shutdown_cancel_entries_s: int = _f(6, "대기 중인 진입 주문 취소에 쓰는 시간(초)", ge=0)
    shutdown_notify_drain_s: int = _f(5, "남은 알림을 보내는 시간(초)", ge=0)


class _TelegramSection(SettingsBase):
    SECTION: ClassVar[str] = "telegram"
    TITLE_KO: ClassVar[str] = "Telegram (trader 전용)"

    telegram_bot_token: SecretStr | None = _f(None, "봇 토큰. 없으면 Telegram 전체가 꺼진다")
    telegram_allowed_chat_ids: CommaInts = _f((), "명령·승인을 받아들이는 채팅 id(쉼표 구분)")
    telegram_allowed_user_ids: CommaInts = _f((), "명령·승인을 받아들이는 사용자 id(쉼표 구분)")
    telegram_notify_chat_ids: CommaInts = _f((), "알림 수신 채팅 id(비우면 허용 채팅과 같다)")
    telegram_commands_enabled: bool = _f(True, "명령 수신(끄면 알림 전용)")
    telegram_api_base_url: str = _f("https://api.telegram.org", "Bot API 주소(테스트용 덮어쓰기)")
    telegram_poll_timeout_s: float = _f(25.0, "장폴링 시간(초)", gt=0)
    telegram_min_interval_s: float = _f(1.05, "송신 최소 간격(초)", ge=0)
    telegram_max_attempts: int = _f(8, "송신 시도 상한(긴급 알림은 만료까지 보낸다)", ge=1)
    telegram_outbox_max_pending: int = _f(500, "대기 알림 상한", ge=1)
    telegram_max_command_age_s: int = _f(120, "이보다 오래된 명령 메시지는 무시(초)", ge=1)
    telegram_confirm_ttl_s: int = _f(30, "확인 버튼의 수명(초)", ge=1)
    telegram_notify_order_accepted: bool = _f(False, "주문 접수도 알린다")

    @field_validator("telegram_api_base_url", mode="after")
    @classmethod
    def _api_url_shape(cls, value: str) -> str:
        if problem := _http_url_problem(value):
            raise ValueError(problem)
        return value.rstrip("/")


class _SimSection(SettingsBase):
    SECTION: ClassVar[str] = "sim"
    TITLE_KO: ClassVar[str] = "시뮬레이터 (KIWOOM_ENV=sim에서만 읽는다)"

    sim_clock: ClockKind = _f(ClockKind.VIRTUAL, "시계 종류. sim 밖에서는 언제나 system이다")
    sim_speed: float = _f(60.0, "배속(scaled) 또는 가상 시계의 진행 속도", gt=0, le=SIM_SPEED_MAX)
    sim_trade_date: date = _f(date(2026, 12, 23), "가상 하루의 날짜")
    sim_seed: int = _f(20261223, "난수 씨앗")
    sim_scenario: str = _f("normal_day", "시나리오 이름", min_length=1)
    sim_initial_cash_krw: int = _f(100_000_000, "시작 현금(원)", ge=0)
    sim_tick_interval_s: int = _f(5, "종목당 합성 틱 주기(초)", ge=1)
    sim_llm_latency_s: int = _f(8, "실제 LLM 호출에 가상 시간으로 청구하는 지연(초)", ge=0)
    sim_dialect: str = _f("default", "와이어 방언 프리셋", min_length=1)


class _WireSection(SettingsBase):
    """부록 B.1의 스위치. 비워 두면 브로커 어댑터의 기본값을 쓴다."""

    SECTION: ClassVar[str] = "wire"
    TITLE_KO: ClassVar[str] = "키움 와이어 스위치 (부록 B.1 — 탐침 결과가 요구할 때만 채운다)"

    kiwoom_wire_auth_send_api_id_header: bool | None = _f(
        None, "토큰 발급 요청에 TR 식별 헤더를 보낸다"
    )
    kiwoom_wire_auth_require_return_code: bool | None = _f(
        None, "발급 응답에 결과 코드가 반드시 있어야 한다"
    )
    kiwoom_wire_token_expires_tz: TokenTz | None = _f(None, "토큰 만료 시각의 시간대")
    kiwoom_wire_token_min_issue_interval_s: int | None = _f(None, "토큰 발급 최소 간격(초)", ge=1)
    kiwoom_wire_expired_token_signals: OptSignals = _f(None, "토큰 만료로 볼 신호(쉼표 구분)")
    kiwoom_wire_paging_first_request: PagingFirstRequest | None = _f(
        None, "연속조회 첫 요청의 헤더 처리"
    )
    kiwoom_wire_send_account_no: bool | None = _f(None, "요청에 계좌번호를 싣는다")
    kiwoom_wire_account_guard: bool | None = _f(None, "계좌 확인 조회로 계좌 지문을 고정한다")
    kiwoom_wire_order_venue: str | None = _f(None, "주문의 거래소 구분 값")
    kiwoom_wire_order_type_code_limit: str | None = _f(None, "지정가 주문 유형 코드")
    kiwoom_wire_order_type_code_market: str | None = _f(None, "시장가 주문 유형 코드")
    kiwoom_wire_order_market_price_value: MarketPriceValue | None = _f(
        None, "시장가 주문의 단가 표현"
    )
    kiwoom_wire_cancel_all_qty_value: str | None = _f(None, "잔량 전부 취소를 뜻하는 수량 값")
    kiwoom_wire_orders_resend_after_reauth: bool | None = _f(
        None, "재인증 신호를 받은 주문을 다시 보낸다"
    )
    kiwoom_wire_orders_resend_on_rate_limit: bool | None = _f(
        None, "유량 거부된 주문을 다시 보낸다(중복 주문 위험)"
    )
    kiwoom_wire_open_orders_shape: OpenOrdersShape | None = _f(None, "미체결 조회의 요청 모양")
    kiwoom_wire_query_venue_code: str | None = _f(None, "조회의 거래소 구분 값")
    kiwoom_wire_fills_price_keys: OptCommaStrs = _f(
        None, "체결가를 읽을 키 이름들(쉼표 구분, 앞에서부터 시도)"
    )
    kiwoom_wire_price_abs: bool | None = _f(None, "가격 값의 부호를 버리고 절댓값을 쓴다")
    kiwoom_wire_query_busy_retry: bool | None = _f(None, "일시 과부하 응답을 조회에서 재시도한다")
    kiwoom_wire_ws_account_reg_item: WsAccountRegItem | None = _f(
        None, "계좌 실시간 등록의 종목 항목 표현"
    )
    kiwoom_wire_ws_session_info_separate_reg: bool | None = _f(
        None, "장운영 정보를 별도 등록 메시지로 보낸다"
    )
    kiwoom_wire_ws_max_symbols: int | None = _f(None, "실시간 등록 종목 수 상한", ge=1)
    kiwoom_wire_ws_use_book_stream: bool | None = _f(None, "호가 실시간을 쓴다(끄면 REST 호가)")
    kiwoom_wire_ws_fill_qty_source: WsFillQtySource | None = _f(None, "체결 수량의 보조 검증 방식")
    kiwoom_wire_ws_watchdog_s: int | None = _f(
        None, "이 시간 프레임이 없으면 죽은 연결로 본다(초)", ge=1
    )
    kiwoom_wire_ws_control_spacing_ms: int | None = _f(None, "등록·해제 프레임 간격(ms)", ge=1)
    kiwoom_wire_limit_mock_per_tr_ms: int | None = _f(None, "모의: TR당 최소 간격(ms)", ge=1)
    kiwoom_wire_limit_prod_account_ms: int | None = _f(None, "실전: 계좌 조회 최소 간격(ms)", ge=1)
    kiwoom_wire_limit_prod_quote_ms: int | None = _f(None, "실전: 시세 조회 최소 간격(ms)", ge=1)
    kiwoom_wire_limit_prod_order_ms: int | None = _f(None, "실전: 주문 최소 간격(ms)", ge=1)
    kiwoom_wire_limit_global_ms: int | None = _f(None, "서로 다른 TR 사이 최소 간격(ms)", ge=1)
    kiwoom_wire_limit_overrides: OptIntMap = _f(
        None, "TR별 최소 간격 덮어쓰기(JSON 객체: TR 식별자 -> ms)"
    )

    @field_validator("kiwoom_wire_limit_overrides", mode="after")
    @classmethod
    def _override_intervals(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        if value is not None and any(interval <= 0 for interval in value.values()):
            raise ValueError("간격은 1 이상이어야 한다")
        return value


# --------------------------------------------------------------------------- api 구역


class _DashboardSection(SettingsBase):
    SECTION: ClassVar[str] = "dashboard"
    TITLE_KO: ClassVar[str] = "대시보드 인증 (api 전용)"

    dashboard_admin_username: str = _f("admin", "단일 관리자 이름", min_length=1)
    dashboard_password_hash: SecretStr | None = _f(
        None, "비밀번호 해시(admin hash-password 출력). 값에 $가 있으니 작은따옴표로 감싼다"
    )
    dashboard_session_secret: SecretStr | None = _f(
        None, "세션 쿠키·CSRF 서명 키. api에 필수이며 32자 이상"
    )
    dashboard_session_ttl_s: int = _f(
        43200, "세션 고정 수명(초, 연장 없음)", ge=60, le=DASHBOARD_SESSION_TTL_MAX_S
    )
    dashboard_cookie_secure: CookieSecure = _f(CookieSecure.AUTO, "쿠키 Secure 속성")
    dashboard_login_max_failures: int = _f(5, "로그인 실패 허용 횟수", ge=1)
    dashboard_login_window_s: int = _f(300, "로그인 제한 시간 창(초)", ge=1)


class _ApiSection(SettingsBase):
    SECTION: ClassVar[str] = "api"
    TITLE_KO: ClassVar[str] = "API 서버 (api 전용)"

    api_host: str = _f("0.0.0.0", "컨테이너 안 바인드 주소(호스트에는 127.0.0.1로만 게시)")
    api_port: int = _f(8000, "바인드 포트", ge=1, le=65535)
    api_allowed_origins: CommaStrs = _f(
        ("http://127.0.0.1:8000", "http://localhost:8000"), "Origin 검사 허용 목록(쉼표 구분)"
    )
    api_docs_enabled: bool = _f(False, "OpenAPI UI 노출")
    api_web_dist_dir: Path = _f(Path("/app/web/dist"), "대시보드 빌드 위치")
    api_command_wait_ms: int = _f(3000, "명령 결과를 기다리는 시간(ms, 넘으면 202)", ge=0)
    api_page_limit_default: int = _f(50, "기본 페이지 크기", ge=1, le=PAGE_LIMIT_MAX)
    api_page_limit_max: int = _f(200, "최대 페이지 크기", ge=1, le=PAGE_LIMIT_MAX)
    api_sse_max_connections: int = _f(16, "동시 스트림 상한", ge=1)
    api_sse_max_per_session: int = _f(4, "세션당 스트림 상한", ge=1)
    api_sse_queue_size: int = _f(1000, "스트림별 큐 크기", ge=1)
    api_sse_replay_max: int = _f(2000, "재접속 때 재생하는 이벤트 상한", ge=0)
    api_sse_tick_interval_s: float = _f(1.0, "tick 이벤트 주기(실시간 초)", gt=0)
    api_shutdown_grace_s: int = _f(5, "정상 종료 대기(초)", ge=0)

    @field_validator("api_allowed_origins", mode="after")
    @classmethod
    def _origin_shape(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for origin in value:
            parts = urlsplit(origin)
            if _http_url_problem(origin) or parts.path or parts.query or parts.fragment:
                raise ValueError("origin은 scheme://host[:port] 꼴이어야 한다(경로·끝 슬래시 없음)")
        return value


# --------------------------------------------------------------------------- 조립된 모델


class TraderSettings(
    _SimSection,
    _TelegramSection,
    _ShutdownSection,
    _RetentionSection,
    _SystemSection,
    _ControlSection,
    _SchedSection,
    _MarketDataSection,
    _ReconcileSection,
    _ExecSection,
    _StopsSection,
    _RiskSection,
    _ApprovalSection,
    _AgentSection,
    _LlmSection,
    _WireSection,
    _KitSection,
    _KiwoomSection,
    _TradingSection,
    CommonSettings,
):
    """trader 프로세스의 설정. 주문 경로의 모든 문턱이 여기 있다."""

    @model_validator(mode="after")
    def _check_trader(self) -> Self:
        _raise_if(_trader_problems(self))
        return self

    # ----- 파생 값 (여러 패키지가 같은 계산을 되풀이하지 않게 한 곳에 둔다)

    @property
    def is_real_money(self) -> bool:
        """실제 돈이 움직이는 조합인가(`prod` + `live`)."""
        return self.kiwoom_env is KiwoomEnv.PROD and self.trading_mode is TradingMode.LIVE

    @property
    def clock_kind(self) -> ClockKind:
        """쓸 시계. `SystemClock`이 아닌 시계는 sim에서만 허용된다."""
        return self.sim_clock if self.kiwoom_env is KiwoomEnv.SIM else ClockKind.SYSTEM

    @property
    def state_profile_dir(self) -> Path:
        return self.state_dir / self.profile

    @property
    def token_cache_path(self) -> Path:
        return self.kiwoom_token_cache_path or (self.state_profile_dir / "kiwoom_token.json")

    @property
    def telegram_enabled(self) -> bool:
        return self.telegram_bot_token is not None

    @property
    def telegram_notify_targets(self) -> tuple[int, ...]:
        """알림을 보낼 채팅들. 따로 정하지 않았으면 허용 채팅과 같다."""
        return self.telegram_notify_chat_ids or self.telegram_allowed_chat_ids

    @property
    def kit_orders_route(self) -> bool:
        """주문을 킷으로 보내는가. 세 조건이 모두 참일 때만이다(6.6절)."""
        return (
            self.kiwoom_broker_impl is BrokerImpl.KIT
            and self.kit_orders_via_kit
            and self.kit_order_retry_free_ack
        )

    @property
    def effective_max_order_krw(self) -> int:
        """주문 한 건의 금액 한도(원). 설정이 없으면 절대 한도다."""
        hard = int(HARD_LIMITS["RISK_MAX_ORDER_KRW"])
        return hard if self.risk_max_order_krw is None else min(self.risk_max_order_krw, hard)

    def initial_trading_state(self) -> TradingState:
        """새 원장의 첫 거래 상태(I-6)."""
        if self.trading_initial_state is InitialState.RUNNING:
            return TradingState.RUNNING
        if self.trading_initial_state is InitialState.PAUSED:
            return TradingState.PAUSED
        return TradingState.RUNNING if self.kiwoom_env is KiwoomEnv.SIM else TradingState.PAUSED

    def kiwoom_credentials(self) -> tuple[SecretStr, SecretStr] | None:
        """이 환경의 (앱 키, 시크릿 키). sim이거나 키가 없으면 None.

        다른 환경의 키는 절대 주지 않는다(모의 설정이 실전 키를 쓰는 일을 막는다).
        """
        if self.kiwoom_env is KiwoomEnv.MOCK:
            pair = (self.kiwoom_mock_app_key, self.kiwoom_mock_app_secret)
        elif self.kiwoom_env is KiwoomEnv.PROD:
            pair = (self.kiwoom_prod_app_key, self.kiwoom_prod_app_secret)
        else:
            return None
        key, secret = pair
        return (key, secret) if key is not None and secret is not None else None

    def wire_switch_overrides(self) -> dict[str, object]:
        """운영자가 채운 와이어 스위치만. 키는 접두사를 뗀 이름(예: `TOKEN_EXPIRES_TZ`)."""
        prefix = WIRE_PREFIX.lower()
        return {
            name.removeprefix(prefix).upper(): getattr(self, name)
            for name in type(self).model_fields
            if name.startswith(prefix) and getattr(self, name) is not None
        }

    def reprice_interval_problem(self, order_interval_ms: int) -> str | None:
        """재호가 최소 주기가 주문 간격에 비해 짧으면 그 이유를 돌려준다(5.6절).

        주문 간격의 기본값은 브로커 어댑터만 알기 때문에, 스위치로 덮어쓰지 않은 경우의 검사는
        조립 단계가 어댑터의 값을 넣어 이 메서드로 한다.
        """
        if self.exec_reprice_min_interval_s * 1000 >= 2 * order_interval_ms + 2000:
            return None
        return (
            "EXEC_REPRICE_MIN_INTERVAL_S: 2 x 주문 간격 + 2초 이상이어야 한다"
            f"(주문 간격 {order_interval_ms}ms)"
        )

    def with_runtime_overrides(self, overrides: Mapping[str, JsonPlain]) -> Self:
        """`runtime_settings`의 값(키 → JSON-plain)을 덮어쓴 새 설정. 전체 검증을 다시 한다.

        Raises:
            ConfigError: 화이트리스트에 없는 키, 범위 밖의 값, 덮어쓴 뒤의 모순.
        """
        if not overrides:
            return self
        data: dict[str, object] = {name: getattr(self, name) for name in self.model_fields_set}
        problems: list[str] = []
        for key, raw in overrides.items():
            try:
                value = normalize_runtime_value(key, raw)
            except ConfigError as exc:
                problems.extend(exc.problems)
                continue
            if value is None:
                data.pop(key.lower(), None)  # 한도 없음 = 기본값
            else:
                data[key.lower()] = value
        if problems:
            raise ConfigError(problems=problems)
        return type(self).from_mapping(data)


class ApiSettings(_ApiSection, _DashboardSection, CommonSettings):
    """api 프로세스의 설정. 키움 키·LLM 키·Telegram 토큰은 받지 않는다."""

    @model_validator(mode="after")
    def _check_api(self) -> Self:
        _raise_if(_api_problems(self))
        return self

    @property
    def session_cookie_name(self) -> str:
        """프로필별 쿠키 이름(같은 호스트의 다른 프로필과 섞이지 않게)."""
        return f"kia_session_{self.profile}"


# --------------------------------------------------------------------------- 교차 검증


def _raise_if(problems: list[str]) -> None:
    if problems:
        raise ValueError("\n".join(problems))


def _common_problems(s: CommonSettings) -> list[str]:
    problems: list[str] = []
    if s.control_heartbeat_stale_s < 2 * s.control_heartbeat_interval_s:
        problems.append(
            "CONTROL_HEARTBEAT_STALE_S: CONTROL_HEARTBEAT_INTERVAL_S의 2배 이상이어야 한다"
        )
    if s.sqlite_busy_retries_critical < s.sqlite_busy_retries:
        problems.append("SQLITE_BUSY_RETRIES_CRITICAL: SQLITE_BUSY_RETRIES 이상이어야 한다")
    return problems


def _endpoint_problem(
    name: str, url: str | None, env: KiwoomEnv, *, secure: str, plain: str
) -> str | None:
    """호스트 덮어쓰기가 환경과 맞는지(I-2). 모의 설정으로 실전 호스트를 부르는 사고를 막는다.

    정확한 호스트 이름은 브로커 어댑터만 안다. 여기서는 이름에 기대지 않는 규칙만 본다:
    암호화되지 않은 연결은 루프백만, sim은 루프백만, mock의 호스트 이름에는 `mock`이 있어야 하고
    prod의 호스트 이름에는 없어야 한다.
    """
    if url is None:
        return None
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in {secure, plain} or not host:
        return f"{name}: {secure}:// 주소여야 한다"
    if parts.username or parts.password:
        return f"{name}: 주소에 사용자 이름·비밀번호를 넣지 않는다"
    if _is_loopback(host):
        return None
    if parts.scheme == plain:
        return f"{name}: 암호화되지 않은 연결은 루프백 주소에만 허용한다"
    if env is KiwoomEnv.SIM:
        return f"{name}: sim 환경에서는 루프백 주소만 허용한다"
    looks_mock = "mock" in host
    if env is KiwoomEnv.MOCK and not looks_mock:
        return f"{name}: mock 환경인데 모의투자 호스트로 보이지 않는다(실전 호스트 오지정 방지)"
    if env is KiwoomEnv.PROD and looks_mock:
        return f"{name}: prod 환경인데 모의투자 호스트로 보인다"
    return None


def _trader_problems(s: TraderSettings) -> list[str]:
    problems: list[str] = []
    add = problems.append

    # I-1 실거래 관문
    if s.is_real_money and s.live_trading_ack != LIVE_TRADING_ACK_PHRASE:
        add("LIVE_TRADING_ACK: prod + live는 확인 문구가 정확히 있어야 시작한다(실거래 관문)")
    if s.is_real_money and s.approval_mode is ApprovalMode.AUTO and not s.approval_allow_auto_live:
        add("APPROVAL_MODE: prod + live에서 auto는 APPROVAL_ALLOW_AUTO_LIVE=true가 필요하다")

    # I-2 환경이 키 쌍과 호스트를 정한다
    needs_keys = s.kiwoom_broker_impl is BrokerImpl.KIWOOM and s.kiwoom_env is not KiwoomEnv.SIM
    if needs_keys and s.kiwoom_credentials() is None:
        names = (
            "KIWOOM_MOCK_APP_KEY, KIWOOM_MOCK_APP_SECRET"
            if s.kiwoom_env is KiwoomEnv.MOCK
            else "KIWOOM_PROD_APP_KEY, KIWOOM_PROD_APP_SECRET"
        )
        add(f"{names}: {s.kiwoom_env.value} 환경의 키 쌍이 필요하다")
    for name, url, secure, plain in (
        ("KIWOOM_REST_BASE_URL", s.kiwoom_rest_base_url, "https", "http"),
        ("KIWOOM_WS_URL", s.kiwoom_ws_url, "wss", "ws"),
    ):
        if problem := _endpoint_problem(name, url, s.kiwoom_env, secure=secure, plain=plain):
            add(problem)

    # 스타터킷
    if s.kiwoom_broker_impl is BrokerImpl.KIT and s.kit_facade is None:
        add("KIT_FACADE: KIWOOM_BROKER_IMPL=kit이면 필요하다")
    if s.kiwoom_broker_impl is BrokerImpl.KIT and s.kiwoom_env is KiwoomEnv.SIM:
        # sim의 초기 상태·카나리 해제·가상 시계를 들고 진짜 서버와 말하게 된다
        add("KIWOOM_ENV: 킷은 sim에서 쓸 수 없다(mock 또는 prod를 지정한다)")
    if s.kit_orders_via_kit and s.kiwoom_broker_impl is not BrokerImpl.KIT:
        add("KIT_ORDERS_VIA_KIT: KIWOOM_BROKER_IMPL=kit일 때만 쓸 수 있다")
    if s.kit_orders_via_kit and not s.kit_order_retry_free_ack:
        add("KIT_ORDER_RETRY_FREE_ACK: 킷으로 주문을 보내려면 재시도 없음 확인이 필요하다")

    # LLM
    if s.llm_mode is LlmMode.LLM:
        if s.llm_provider is LlmProvider.ANTHROPIC and s.llm_api_key is None:
            add("LLM_API_KEY: LLM_MODE=llm, LLM_PROVIDER=anthropic이면 필요하다")
        if s.llm_provider is LlmProvider.OPENAI_COMPAT and s.llm_base_url is None:
            add("LLM_BASE_URL: LLM_PROVIDER=openai_compat이면 필요하다")
        if s.llm_provider is LlmProvider.KIT and s.kit_agent is None:
            add("KIT_AGENT: LLM_PROVIDER=kit이면 필요하다")

    # 시간 사슬: 모델 호출 < 판단 유효 시간 <= 사이클 기한 < 사이클 간격
    if s.llm_deadline_s + 15 > s.agent_decision_ttl_s:
        add("AGENT_DECISION_TTL_S: LLM_DEADLINE_S + 15 이상이어야 한다")
    if s.agent_decision_ttl_s > s.agent_cycle_deadline_s:
        add("AGENT_CYCLE_DEADLINE_S: AGENT_DECISION_TTL_S 이상이어야 한다")
    if s.agent_cycle_deadline_s > s.agent_cycle_interval_min * 60 - 30:
        add("AGENT_CYCLE_DEADLINE_S: AGENT_CYCLE_INTERVAL_MIN x 60 - 30 이하여야 한다")
    # 사이클의 대사와 진입 게이트(B04) 사이에 모델 호출이 있다
    if s.llm_deadline_s + 15 > s.risk_max_account_age_s:
        add("RISK_MAX_ACCOUNT_AGE_S: LLM_DEADLINE_S + 15 이상이어야 한다")
    if s.shutdown_budget_s + 10 > s.stop_grace_period_s:
        add("STOP_GRACE_PERIOD_S: SHUTDOWN_BUDGET_S + 10 이상이어야 한다")

    # 재호가 주기
    if s.exec_exit_reprice_after_s < s.exec_reprice_min_interval_s:
        add("EXEC_EXIT_REPRICE_AFTER_S: EXEC_REPRICE_MIN_INTERVAL_S 이상이어야 한다")
    if s.exec_exit_urgent_reprice_after_s < s.exec_reprice_min_interval_s:
        add("EXEC_EXIT_URGENT_REPRICE_AFTER_S: EXEC_REPRICE_MIN_INTERVAL_S 이상이어야 한다")
    order_interval_ms = {
        KiwoomEnv.MOCK: s.kiwoom_wire_limit_mock_per_tr_ms,
        KiwoomEnv.PROD: s.kiwoom_wire_limit_prod_order_ms,
    }.get(s.kiwoom_env)
    if order_interval_ms is not None and (problem := s.reprice_interval_problem(order_interval_ms)):
        add(problem)

    # 세션 시각: 마감 전 점검의 청산 주문이 신규 주문 금지 구간에 걸리면 보낼 수 없다
    if s.sched_pre_close_before_cont_end_min <= s.exec_no_new_order_before_cont_end_min:
        add(
            "SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN: "
            "EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN보다 커야 한다"
        )
    # 점검 뒤에 나간 진입은 하루 넘김 한도와 당일 청산을 비껴간다. 위 검사와 합쳐 신규 주문 금지
    # 구간보다도 앞선다
    if s.risk_entry_cutoff_before_cont_end_min < s.sched_pre_close_before_cont_end_min:
        add(
            "RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN: "
            "SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN 이상이어야 한다"
        )
    if s.sched_open_check_until_min <= s.sched_open_check_after_open_min:
        add("SCHED_OPEN_CHECK_UNTIL_MIN: SCHED_OPEN_CHECK_AFTER_OPEN_MIN보다 커야 한다")

    # 범위의 앞뒤
    if s.risk_min_stop_pct > s.risk_max_stop_pct:
        add("RISK_MAX_STOP_PCT: RISK_MIN_STOP_PCT 이상이어야 한다")
    if s.risk_max_order_krw is not None and s.risk_max_order_krw < s.risk_min_order_krw:
        add("RISK_MAX_ORDER_KRW: RISK_MIN_ORDER_KRW 이상이어야 한다")
    if s.agent_universe_min_size > s.agent_universe_size:
        add("AGENT_UNIVERSE_MIN_SIZE: AGENT_UNIVERSE_SIZE 이하여야 한다")
    if s.agent_universe_etf_quota > s.agent_universe_size:
        add("AGENT_UNIVERSE_ETF_QUOTA: AGENT_UNIVERSE_SIZE 이하여야 한다")
    if s.exec_unknown_absence_window_s > s.exec_unknown_max_age_s:
        add("EXEC_UNKNOWN_MAX_AGE_S: EXEC_UNKNOWN_ABSENCE_WINDOW_S 이상이어야 한다")
    # 부재 증명의 창은 우리 요청이 나갈 수 있는 마지막 순간을 여유 있게 덮어야 한다
    if (
        s.exec_unknown_absence_window_s
        < s.kiwoom_order_total_timeout_s + s.exec_unknown_probe_interval_s
    ):
        add(
            "EXEC_UNKNOWN_ABSENCE_WINDOW_S: "
            "KIWOOM_ORDER_TOTAL_TIMEOUT_S + EXEC_UNKNOWN_PROBE_INTERVAL_S 이상이어야 한다"
        )
    if s.marketdata_vi_hold_s > s.marketdata_vi_hold_timeout_s:
        add("MARKETDATA_VI_HOLD_TIMEOUT_S: MARKETDATA_VI_HOLD_S 이상이어야 한다")
    if s.system_clock_skew_warn_s > s.system_clock_skew_block_s:
        add("SYSTEM_CLOCK_SKEW_BLOCK_S: SYSTEM_CLOCK_SKEW_WARN_S 이상이어야 한다")

    # Telegram: 토큰만 있고 받을 곳이 없으면 알림이 조용히 사라진다
    if s.telegram_enabled and not s.telegram_notify_targets:
        add("TELEGRAM_ALLOWED_CHAT_IDS: 봇 토큰이 있으면 채팅 id가 하나 이상 필요하다")
    return problems


def _api_problems(s: ApiSettings) -> list[str]:
    problems: list[str] = []
    secret = s.dashboard_session_secret
    if secret is None:
        problems.append("DASHBOARD_SESSION_SECRET: api에 필수다(세션 쿠키·CSRF 서명 키)")
    elif len(secret.get_secret_value()) < DASHBOARD_SESSION_SECRET_MIN_LEN:
        problems.append(
            f"DASHBOARD_SESSION_SECRET: {DASHBOARD_SESSION_SECRET_MIN_LEN}자 이상이어야 한다"
        )
    password_hash = s.dashboard_password_hash
    if password_hash is not None and not _PASSWORD_HASH_RE.fullmatch(
        password_hash.get_secret_value()
    ):
        problems.append(
            "DASHBOARD_PASSWORD_HASH: 형식이 맞지 않는다. `$` 보간 의심 — env 파일에서 값을 "
            "작은따옴표로 감쌌는지 확인하라"
        )
    if s.api_page_limit_default > s.api_page_limit_max:
        problems.append("API_PAGE_LIMIT_DEFAULT: API_PAGE_LIMIT_MAX 이하여야 한다")
    return problems


def _validation_problems(exc: ValidationError) -> list[str]:
    """pydantic 오류를 `이름: 이유` 목록으로 바꾼다. 입력값은 절대 싣지 않는다."""
    problems: list[str] = []
    for error in exc.errors(include_url=False, include_input=False, include_context=False):
        message = str(error["msg"]).removeprefix("Value error, ")
        location = error["loc"]
        if not location:
            problems.extend(line for line in message.split("\n") if line)
        else:
            problems.append(f"{str(location[0]).upper()}: {message}")
    return problems


# --------------------------------------------------------------------------- 카탈로그


@dataclass(frozen=True, slots=True)
class SettingInfo:
    """카탈로그의 한 줄. 예시 파일 생성, 설정 화면, `admin check-env`가 함께 쓴다."""

    name: str  # 환경 변수 이름
    field: str  # 설정 객체의 속성 이름
    section: str
    section_title_ko: str
    description_ko: str
    type_text: str
    default_text: str  # env 파일 표기. 기본값이 없거나 비밀이면 빈 문자열
    secret: bool
    aliases: tuple[str, ...]
    services: tuple[ProcessKind, ...]
    runtime: bool  # 런타임 변경 가능 키인가


# 예시 파일과 화면에서의 구역 순서.
_SECTION_ORDER: Final[tuple[type[SettingsBase], ...]] = (
    CommonSettings,
    _TradingSection,
    _KiwoomSection,
    _KitSection,
    _LlmSection,
    _AgentSection,
    _ApprovalSection,
    _RiskSection,
    _StopsSection,
    _ExecSection,
    _ReconcileSection,
    _MarketDataSection,
    _SchedSection,
    _ControlSection,
    _SystemSection,
    _RetentionSection,
    _ShutdownSection,
    _TelegramSection,
    _DashboardSection,
    _ApiSection,
    _SimSection,
    _WireSection,
)

# 런타임 변경 가능 키(6.9절)와 그 방향. 범위는 모델 필드의 제약에서 가져온다.
_RUNTIME_KEYS: Final[tuple[tuple[str, str, str | None, LooserIs, tuple[str, ...]], ...]] = (
    ("APPROVAL_MODE", "진입 승인 방식", None, LooserIs.CUSTOM, ("manual", "manual_above", "auto")),
    ("APPROVAL_MANUAL_ABOVE_KRW", "수동 승인 문턱 금액", "원", LooserIs.HIGHER, ()),
    ("LLM_MODE", "판단 모델 모드", None, LooserIs.CUSTOM, ("off", "rules", "llm")),
    ("RISK_MAX_POSITIONS", "최대 보유 종목 수", "개", LooserIs.HIGHER, ()),
    ("RISK_MAX_ENTRIES_PER_DAY", "하루 진입 수 한도", "회", LooserIs.HIGHER, ()),
    ("RISK_PER_TRADE_PCT", "거래당 위험", "%", LooserIs.HIGHER, ()),
    ("RISK_MAX_POSITION_PCT", "종목당 비중 한도", "%", LooserIs.HIGHER, ()),
    ("RISK_MAX_GROSS_EXPOSURE_PCT", "총 노출 한도", "%", LooserIs.HIGHER, ()),
    ("RISK_DAILY_LOSS_LIMIT_PCT", "일일 손실 한도", "%", LooserIs.HIGHER, ()),
    ("RISK_MAX_ORDER_KRW", "주문 한 건의 금액 한도", "원", LooserIs.HIGHER, ()),
    ("TELEGRAM_NOTIFY_ORDER_ACCEPTED", "주문 접수 알림", None, LooserIs.NEITHER, ()),
)


def _strip_optional(annotation: object) -> tuple[object, bool]:
    """`X | None`에서 X와 "None 허용" 여부를 꺼낸다."""
    if get_origin(annotation) in {UnionType, Union}:
        members = [member for member in get_args(annotation) if member is not NoneType]
        if len(members) == 1:
            return members[0], True
    return annotation, False


def _is_secret(field: FieldInfo) -> bool:
    return _strip_optional(field.annotation)[0] is SecretStr


def _type_text(annotation: object) -> str:
    inner, _ = _strip_optional(annotation)
    if isinstance(inner, type):
        if issubclass(inner, StrEnum):
            return "|".join(member.value for member in inner)
        names: dict[type, str] = {
            bool: "bool",
            int: "int",
            float: "float",
            str: "str",
            Decimal: "decimal",
            Path: "path",
            date: "date",
            SecretStr: "secret",
        }
        return names.get(inner, inner.__name__)
    origin = get_origin(inner)
    if origin is Literal:
        return "|".join(str(choice) for choice in get_args(inner))
    if origin is tuple:
        return f"list[{_type_text(get_args(inner)[0])}]"
    if origin is dict:
        return "json"
    return "str"


def _env_text(value: object) -> str:
    """값을 env 파일 표기로 바꾼다."""
    if value is None or isinstance(value, SecretStr):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, Decimal):
        return decimal_to_text(value)
    if isinstance(value, Path):
        return str(value) if value.is_absolute() else f"./{value}"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple):
        return ",".join(_env_text(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _aliases(name: str, field: FieldInfo) -> tuple[str, ...]:
    alias = field.validation_alias
    if not isinstance(alias, AliasChoices):
        return ()
    return tuple(
        str(choice).upper() for choice in alias.choices if str(choice).lower() != name.lower()
    )


@cache
def setting_catalogue() -> tuple[SettingInfo, ...]:
    """모든 설정(두 서비스의 합집합)을 구역 순서대로."""
    runtime_names = {key for key, *_ in _RUNTIME_KEYS}
    infos: list[SettingInfo] = []
    for section in _SECTION_ORDER:
        for name in vars(section).get("__annotations__", {}):
            field = section.model_fields.get(name)
            if field is None:
                continue  # ClassVar
            services = tuple(
                kind
                for kind, model in (
                    (ProcessKind.TRADER, TraderSettings),
                    (ProcessKind.API, ApiSettings),
                )
                if name in model.model_fields
            )
            infos.append(
                SettingInfo(
                    name=name.upper(),
                    field=name,
                    section=section.SECTION,
                    section_title_ko=section.TITLE_KO,
                    description_ko=field.description or "",
                    type_text=_type_text(field.annotation),
                    default_text=_env_text(field.default),
                    secret=_is_secret(field),
                    aliases=_aliases(name, field),
                    services=services,
                    runtime=name.upper() in runtime_names,
                )
            )
    return tuple(infos)


@cache
def setting_names() -> frozenset[str]:
    """카탈로그의 정식 이름들(환경 변수 이름)."""
    return frozenset(info.name for info in setting_catalogue())


@cache
def setting_aliases() -> Mapping[str, str]:
    """등록된 별칭 → 정식 이름."""
    return MappingProxyType(
        {alias: info.name for info in setting_catalogue() for alias in info.aliases}
    )


@cache
def _accepted_keys(model: type[SettingsBase]) -> frozenset[str]:
    """그 모델이 받는 키(소문자): 필드 이름과 별칭."""
    keys = set(model.model_fields)
    for name, field in model.model_fields.items():
        keys.update(alias.lower() for alias in _aliases(name, field))
    return frozenset(keys)


def is_setting_like(name: str) -> bool:
    """이 이름이 우리 설정의 이름 공간에 속하는가(접두사 또는 접두사 없는 네 이름)."""
    upper = name.upper()
    return upper in PREFIXLESS_NAMES or upper.startswith(KNOWN_PREFIXES)


def unknown_setting_names(names: Iterable[str]) -> tuple[str, ...]:
    """설정처럼 보이지만 카탈로그에 없는 이름들(정렬). 오타가 조용히 기본값이 되는 일을 막는다."""
    known = setting_names() | setting_aliases().keys()
    return tuple(
        sorted({name for name in names if is_setting_like(name) and name.upper() not in known})
    )


def _unknown_problem(name: str) -> str:
    return f"{name}: 카탈로그에 없는 설정 이름이다(오타 확인)"


def _alias_conflicts(names: Iterable[str]) -> list[str]:
    """정식 이름과 별칭을 함께 주면 어느 쪽이 이길지 출처마다 달라진다. 둘 다 있으면 멈춘다."""
    present = {name.upper() for name in names}
    return [
        f"{canonical}: 별칭 {alias}와 함께 쓸 수 없다(하나만 남겨라)"
        for alias, canonical in sorted(setting_aliases().items())
        if alias in present and canonical in present
    ]


def scan_env_file(text: str) -> dict[str, bool]:
    """env 파일 본문에서 이름과 "값이 있는가"만 읽는다. 값 자체는 돌려주지 않는다."""
    found: dict[str, bool] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _ENV_LINE_RE.match(line)
        if match is None:
            continue
        rest = match.group(2).strip()
        found[match.group(1)] = bool(rest) and rest not in {"''", '""'} and not rest.startswith("#")
    return found


# --------------------------------------------------------------------------- 읽기


def _parse_flag(text: str) -> bool | None:
    word = text.strip().lower()
    if word in _TRUE_WORDS:
        return True
    if word in _FALSE_WORDS:
        return False
    return None


def _dotenv_enabled(environ: Mapping[str, str]) -> bool:
    """`APP_DOTENV`는 프로세스 환경에서만 판정한다(파일 안의 값으로는 그 파일을 끌 수 없다)."""
    for name, value in environ.items():
        if name.upper() == "APP_DOTENV" and value != "":
            flag = _parse_flag(value)
            if flag is None:
                raise ConfigError(problems=["APP_DOTENV: true 또는 false여야 한다"])
            return flag
    return True


def _load[S: SettingsBase](model: type[S], env_file: str | Path | None, use_process_env: bool) -> S:
    environ: Mapping[str, str] = os.environ if use_process_env else {}
    path: Path | None = None
    if env_file is not None and _dotenv_enabled(environ):
        candidate = Path(env_file)
        path = candidate if candidate.is_file() else None
    present = {name: value != "" for name, value in environ.items()}
    if path is not None:
        try:
            file_names = scan_env_file(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            raise ConfigError(problems=[f"{path.name}: env 파일을 읽을 수 없다"]) from None
        present = {**file_names, **{k: v or file_names.get(k, False) for k, v in present.items()}}
    problems = [_unknown_problem(name) for name in unknown_setting_names(present)]
    problems += _alias_conflicts(name for name, has_value in present.items() if has_value)
    if problems:
        raise ConfigError(problems=problems)
    token = _SOURCE_MODE.set("all" if use_process_env else "file")
    try:
        return model(_env_file=path)
    except ValidationError as exc:
        raise ConfigError(problems=_validation_problems(exc)) from None
    finally:
        _SOURCE_MODE.reset(token)


def load_trader_settings(
    *, env_file: str | Path | None = DEFAULT_ENV_FILE, use_process_env: bool = True
) -> TraderSettings:
    """trader 설정을 읽는다: 환경 변수 > env 파일(`APP_DOTENV`가 켜져 있고 파일이 있을 때) > 기본값.

    `use_process_env=False`면 env 파일만 읽는다(`admin check-env`가 파일 하나를 검사할 때).

    Raises:
        ConfigError: 모르는 변수, 별칭 충돌, 검증 실패, 실거래 관문 미통과. 종료 코드 78.
    """
    return _load(TraderSettings, env_file, use_process_env)


def load_api_settings(
    *, env_file: str | Path | None = DEFAULT_ENV_FILE, use_process_env: bool = True
) -> ApiSettings:
    """api 설정을 읽는다. 규칙은 `load_trader_settings`와 같다."""
    return _load(ApiSettings, env_file, use_process_env)


def load_common_settings(
    *, env_file: str | Path | None = DEFAULT_ENV_FILE, use_process_env: bool = True
) -> CommonSettings:
    """★ 항목만 읽는다(원장 위치만 필요한 migrate·백업·내보내기·healthcheck)."""
    return _load(CommonSettings, env_file, use_process_env)


# --------------------------------------------------------------------------- 요약과 예시 파일


def _plain(value: object) -> JsonPlain:
    """값을 JSON-plain으로. 비밀은 가리고, 소수·경로·날짜는 문자열로 바꾼다."""
    if value is None:
        return None
    if isinstance(value, SecretStr):
        return REDACTED
    if isinstance(value, bool | int):
        return value
    if isinstance(value, tuple | list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    return _env_text(value)


def redacted_summary(settings: SettingsBase) -> dict[str, JsonPlain]:
    """환경 변수 이름 → 값(JSON-plain). 로그·`doctor`·설정 화면에 그대로 내보내도 된다.

    비밀은 설정됐으면 `***`, 없으면 None이다. 값이 원문으로 나가는 일은 없다.
    """
    fields = type(settings).model_fields
    return {
        info.name: _plain(getattr(settings, info.field))
        for info in setting_catalogue()
        if info.field in fields
    }


def setting_sources(
    settings: SettingsBase, runtime_keys: Iterable[str] = ()
) -> dict[str, SettingSource]:
    """환경 변수 이름 → 값의 출처. `runtime_keys`는 `runtime_settings`에 행이 있는 키들."""
    runtime = {key.upper() for key in runtime_keys}
    fields = type(settings).model_fields
    sources: dict[str, SettingSource] = {}
    for info in setting_catalogue():
        if info.field not in fields:
            continue
        if info.name in runtime:
            sources[info.name] = SettingSource.RUNTIME
        elif info.field in settings.model_fields_set:
            sources[info.name] = SettingSource.ENV
        else:
            sources[info.name] = SettingSource.DEFAULT
    return sources


def render_redacted_summary(settings: SettingsBase, *, explicit_only: bool = False) -> str:
    """사람이 읽는 요약(`NAME=값` 줄들, 구역별). 비밀은 가려져 있다.

    `explicit_only`면 기본값에서 바뀐 항목만 낸다(시작 로그용).
    """
    summary = redacted_summary(settings)
    lines: list[str] = []
    section = ""
    for info in setting_catalogue():
        if info.name not in summary:
            continue
        if explicit_only and info.field not in settings.model_fields_set:
            continue
        if info.section != section:
            section = info.section
            lines.append(f"[{section}]")
        value = summary[info.name]
        shown = json.dumps(value, ensure_ascii=False) if isinstance(value, list | dict) else value
        lines.append(f"{info.name}={'' if shown is None else shown}")
    return "\n".join(lines)


def secret_values(settings: SettingsBase) -> tuple[str, ...]:
    """설정된 비밀의 **원문**. 로그 가림 등록부(`obs/redact.py`)에 넣는 용도로만 쓴다.

    돌려받은 값을 기록하거나 내보내지 않는다.
    """
    values: list[str] = []
    for name, field in type(settings).model_fields.items():
        value = getattr(settings, name)
        if _is_secret(field) and isinstance(value, SecretStr) and value.get_secret_value():
            values.append(value.get_secret_value())
    return tuple(values)


_EXAMPLE_HEADER: Final = """\
# 키움 자동투자 에이전트 설정 예시 — `kiwoom_agent.core.settings.render_env_example()`의 출력이다.
# 손으로 고치지 않는다(카탈로그가 바뀌면 다시 생성한다).
#
# - 이 파일을 `.env`로 복사해 채운다. `.env`는 커밋하지 않는다.
# - 우선순위: 환경 변수 > env 파일(APP_DOTENV=true일 때만) > 코드 기본값.
# - 값을 비워 두면 기본값이다. 아래 값들은 모두 코드 기본값이며 실제 비밀은 없다.
# - 목록은 쉼표로 구분한다. 참·거짓은 true / false.
# - 값에 `$`가 있으면(비밀번호 해시) 작은따옴표로 감싼다.
# - 접두사가 같은데 여기 없는 이름을 쓰면 시작을 거부한다(오타 방지).
# - 기본값(KIWOOM_ENV=sim)은 내장 시뮬레이터라 외부로 아무 주문도 나가지 않는다.
#   실거래(prod + live)는 LIVE_TRADING_ACK 문구 없이는 시작하지 않는다.
"""


def _example_services(info: SettingInfo) -> str:
    if len(info.services) == 2:
        return "trader·api"
    return info.services[0].value if info.services else ""


def render_env_example(model: type[SettingsBase] | None = None) -> str:
    """env 예시 파일의 본문. `model`을 주면 그 서비스의 설정만, 없으면 전부.

    모든 설정이 한국어 설명과 코드 기본값으로 나온다. 비밀과 기본값이 없는 항목은 비어 있다.
    """
    lines: list[str] = [_EXAMPLE_HEADER]
    section = ""
    for info in setting_catalogue():
        if model is not None and info.field not in model.model_fields:
            continue
        if info.section != section:
            section = info.section
            lines.append(f"# ===== {info.section_title_ko} =====")
            lines.append("")
        tags = [info.type_text, _example_services(info)]
        if info.secret:
            tags.append("비밀")
        if info.runtime:
            tags.append("런타임 변경 가능")
        if info.aliases:
            tags.append("별칭 " + ", ".join(info.aliases))
        lines.append(f"# {info.description_ko}")
        lines.append(f"#   [{' / '.join(tag for tag in tags if tag)}]")
        lines.append(f"{info.name}={info.default_text}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


# --------------------------------------------------------------------------- 런타임 설정


@dataclass(frozen=True, slots=True)
class RuntimeSettingSpec:
    """런타임에 바꿀 수 있는 설정 하나의 명세. 설정 화면은 이것만으로 편집기를 그린다.

    `minimum`·`maximum`은 포함 경계다(`min_exclusive`면 최솟값은 제외). `maximum`에는
    `HARD_LIMITS`가 이미 반영돼 있다. `choices`는 조이는 쪽에서 느슨한 쪽 순서다.
    `nullable`이면 None(한도 없음)을 받고, 그것이 가장 느슨한 값이다.
    """

    key: str
    kind: SettingKind
    label_ko: str
    unit: str | None
    looser_is: LooserIs
    minimum: Decimal | None = None
    min_exclusive: bool = False
    maximum: Decimal | None = None
    choices: tuple[str, ...] = ()
    nullable: bool = False


def _build_runtime_specs() -> Mapping[str, RuntimeSettingSpec]:
    kinds: dict[type, SettingKind] = {
        bool: SettingKind.BOOL,
        int: SettingKind.INT,
        Decimal: SettingKind.DECIMAL,
    }
    specs: dict[str, RuntimeSettingSpec] = {}
    for key, label, unit, looser_is, order in _RUNTIME_KEYS:
        field = TraderSettings.model_fields[key.lower()]
        inner, nullable = _strip_optional(field.annotation)
        if not isinstance(inner, type):
            raise TypeError(f"런타임 설정으로 쓸 수 없는 타입: {key}")
        minimum: Decimal | None = None
        maximum: Decimal | None = None
        exclusive = False
        for constraint in field.metadata:
            # annotated_types의 Ge / Gt / Le를 이름으로 읽는다(직접 import하지 않는다).
            if (ge := getattr(constraint, "ge", None)) is not None:
                minimum = Decimal(str(ge))
            if (gt := getattr(constraint, "gt", None)) is not None:
                minimum, exclusive = Decimal(str(gt)), True
            if (le := getattr(constraint, "le", None)) is not None:
                maximum = Decimal(str(le))
        if issubclass(inner, StrEnum):
            kind = SettingKind.ENUM
            if set(order) != {member.value for member in inner}:
                raise ValueError(f"선택지 순서가 enum과 다르다: {key}")
        else:
            kind = kinds[inner]
        specs[key] = RuntimeSettingSpec(
            key=key,
            kind=kind,
            label_ko=label,
            unit=unit,
            looser_is=looser_is,
            minimum=minimum,
            min_exclusive=exclusive,
            maximum=maximum,
            choices=order,
            nullable=nullable,
        )
    return MappingProxyType(specs)


RUNTIME_SETTING_SPECS: Final[Mapping[str, RuntimeSettingSpec]] = _build_runtime_specs()


def runtime_setting_spec(key: str) -> RuntimeSettingSpec:
    """Raises: ConfigError — 화이트리스트에 없는 키."""
    spec = RUNTIME_SETTING_SPECS.get(key.upper())
    if spec is None:
        raise ConfigError(problems=[f"{key.upper()}: 런타임에 바꿀 수 없는 설정이다"])
    return spec


def _runtime_number(spec: RuntimeSettingSpec, value: JsonPlain) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise ConfigError(problems=[f"{spec.key}: 숫자(소수는 10진 문자열)여야 한다"])
    try:
        number = Decimal(value) if isinstance(value, int) else Decimal(value.strip())
    except InvalidOperation:
        raise ConfigError(problems=[f"{spec.key}: 숫자가 아니다"]) from None
    if not number.is_finite():
        raise ConfigError(problems=[f"{spec.key}: 유한한 숫자여야 한다"])
    low, high = spec.minimum, spec.maximum
    if low is not None and (number < low or (spec.min_exclusive and number == low)):
        bound = "초과" if spec.min_exclusive else "이상"
        raise ConfigError(problems=[f"{spec.key}: {decimal_to_text(low)} {bound}이어야 한다"])
    if high is not None and number > high:
        raise ConfigError(problems=[f"{spec.key}: {decimal_to_text(high)} 이하여야 한다"])
    return number


def normalize_runtime_value(key: str, value: JsonPlain) -> JsonPlain:
    """런타임 설정 값을 검증해 저장 형태로 바꾼다: 정수는 int, 소수는 10진 문자열, enum은 값 문자열.

    Raises:
        ConfigError: 화이트리스트에 없는 키, 타입·범위·선택지 위반.
    """
    spec = runtime_setting_spec(key)
    if value is None:
        if spec.nullable:
            return None
        raise ConfigError(problems=[f"{spec.key}: 값이 필요하다"])
    if spec.kind is SettingKind.BOOL:
        flag = value if isinstance(value, bool) else None
        if isinstance(value, str):
            flag = _parse_flag(value)
        if flag is None:
            raise ConfigError(problems=[f"{spec.key}: true 또는 false여야 한다"])
        return flag
    if spec.kind is SettingKind.ENUM:
        if isinstance(value, str) and value in spec.choices:
            return value
        raise ConfigError(problems=[f"{spec.key}: {', '.join(spec.choices)} 중 하나여야 한다"])
    number = _runtime_number(spec, value)
    if spec.kind is SettingKind.INT:
        if number != number.to_integral_value():
            raise ConfigError(problems=[f"{spec.key}: 정수여야 한다"])
        return int(number)
    return decimal_to_text(number)


def runtime_value_of(settings: TraderSettings, key: str) -> JsonPlain:
    """그 키의 현재 유효 값을 `normalize_runtime_value`와 같은 형태로."""
    spec = runtime_setting_spec(key)
    value = getattr(settings, spec.key.lower())
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, Decimal):
        return decimal_to_text(value)
    if value is None or isinstance(value, bool | int):
        return value
    raise TypeError(f"런타임 설정으로 표현할 수 없는 값: {spec.key}")


def is_loosening(key: str, old: JsonPlain, new: JsonPlain) -> bool:
    """`old → new`가 위험을 늘리는 방향인가. `prod`는 이것이 False인 변경만 받는다.

    두 값은 `normalize_runtime_value`를 거친 형태여야 한다. 방향이 없는 설정은 언제나 False다.
    """
    spec = runtime_setting_spec(key)
    if spec.looser_is is LooserIs.NEITHER or old == new:
        return False
    if spec.looser_is is LooserIs.CUSTOM:
        return spec.choices.index(str(new)) > spec.choices.index(str(old))
    if old is None or new is None:
        # None은 "한도 없음" — 가장 느슨하다.
        return (new is None) == (spec.looser_is is LooserIs.HIGHER)
    grew = Decimal(str(new)) > Decimal(str(old))
    return grew == (spec.looser_is is LooserIs.HIGHER)

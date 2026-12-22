"""시장 영역의 값: 종목·시세·봉·세션·비용·감시 계획.

키움 필드 이름은 여기 없다. 어댑터(`broker/kiwoom`)가 부호·0 채움·코드값을 풀어 이 모델로 옮긴다.
"""

from datetime import date, datetime
from typing import Self

from pydantic import Field, field_validator, model_validator

from kiwoom_agent.core.enums import (
    BarInterval,
    CalendarYearStatus,
    DayKind,
    InstrumentClass,
    InstrumentFlag,
    KiwoomEnv,
    Market,
    OpenEvidenceKind,
    QuoteSource,
    RateConfidence,
    RateSource,
    Rounding,
    SessionPhase,
    Side,
    ViState,
    WatchRole,
    WsState,
)
from kiwoom_agent.core.model import (
    HhMm,
    ShortText,
    Symbol,
    Value,
    sorted_unique,
    unique_in_order,
)
from kiwoom_agent.core.money import Krw, KrwNonNeg, Price, Qty, Ratio
from kiwoom_agent.core.timeutil import UtcDateTime

_OPEN_KINDS = frozenset({DayKind.NORMAL, DayKind.LATE_OPEN, DayKind.EARLY_CLOSE, DayKind.SPECIAL})


class Instrument(Value):
    """종목 기준 정보(하루 단위)."""

    symbol: Symbol
    name: str
    market: Market
    instrument_class: InstrumentClass
    tradable: bool
    flags: tuple[InstrumentFlag, ...] = ()
    prev_close: Price | None = None
    upper_limit: Price | None = None
    lower_limit: Price | None = None
    as_of: date  # 이 정보가 유효한 거래일

    @field_validator("flags")
    @classmethod
    def _normalize_flags(cls, value: tuple[InstrumentFlag, ...]) -> tuple[InstrumentFlag, ...]:
        return sorted_unique(value)

    @model_validator(mode="after")
    def _check_limits(self) -> Self:
        if (
            self.upper_limit is not None
            and self.lower_limit is not None
            and self.lower_limit > self.upper_limit
        ):
            raise ValueError("하한가가 상한가보다 높다")
        return self


class Quote(Value):
    """현재가. 가격이 0이거나 가격제한폭 밖이면 만들지 않고 종목을 stale로 표시한다."""

    symbol: Symbol
    price: Price
    prev_close: Price | None = None
    change_pct: Ratio | None = None
    volume: Qty | None = None  # 당일 누적 거래량
    turnover_krw: KrwNonNeg | None = None  # 당일 누적 거래대금
    at: UtcDateTime  # 거래소(브로커)가 말한 시각
    received_at: UtcDateTime  # 우리가 받은 시각(신선도 판단 기준)
    source: QuoteSource


class BookTop(Value):
    """최우선 호가 한 단계."""

    symbol: Symbol
    bid1: Price
    ask1: Price
    bid1_qty: Qty
    ask1_qty: Qty
    at: UtcDateTime
    received_at: UtcDateTime

    @model_validator(mode="after")
    def _check_spread(self) -> Self:
        if not self.bid1 < self.ask1:
            raise ValueError("매수 호가는 매도 호가보다 낮아야 한다")
        return self


class Bar(Value):
    """봉. `complete=False`인 봉(진행 중)은 지표 계산에 쓰지 않는다."""

    symbol: Symbol
    interval: BarInterval
    start_at: UtcDateTime
    open: Price
    high: Price
    low: Price
    close: Price
    volume: Qty
    turnover_krw: KrwNonNeg | None = None
    complete: bool

    @model_validator(mode="after")
    def _check_ohlc(self) -> Self:
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError("OHLC 순서가 맞지 않는다")
        return self


class SymbolStatus(Value):
    """종목의 주문 가능 상태."""

    symbol: Symbol
    vi_hold_until: UtcDateTime | None = None
    halted: bool = False
    stale: bool = False
    last_tick_at: UtcDateTime | None = None

    def orderable(self, now: datetime) -> bool:
        """거래정지가 아니고 VI 보류가 끝났는가."""
        return not self.halted and (self.vi_hold_until is None or now >= self.vi_hold_until)


class MarketDay(Value):
    """캘린더의 하루. 닫힌 날에는 시각이 없다."""

    date: date
    is_open: bool
    kind: DayKind
    open_time: HhMm | None = None  # KST
    close_time: HhMm | None = None  # KST
    note: ShortText | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.is_open != (self.kind in _OPEN_KINDS):
            raise ValueError("is_open과 kind가 서로 맞지 않는다")
        has_times = self.open_time is not None and self.close_time is not None
        if self.is_open and not has_times:
            raise ValueError("거래일에는 개장·폐장 시각이 있어야 한다")
        if not self.is_open and (self.open_time is not None or self.close_time is not None):
            raise ValueError("휴장일에는 시각을 두지 않는다")
        if has_times and not str(self.open_time) < str(self.close_time):
            raise ValueError("개장 시각이 폐장 시각보다 빨라야 한다")
        return self


class CalendarYear(Value):
    """캘린더가 그 연도를 어디까지 믿을 수 있는가."""

    year: int = Field(ge=2000, le=2100)
    status: CalendarYearStatus
    source: ShortText
    verified_on: date | None = None


class SessionInstants(Value):
    """거래일 하루의 모든 기준 시각(5.1절). `SessionPolicy`가 캘린더 행과 설정으로 계산한다."""

    trade_date: date
    open: UtcDateTime
    cont_end: UtcDateTime  # 접속매매 종료 = 종가 단일가 시작
    close: UtcDateTime
    entry_window_start: UtcDateTime
    cycle_slots: tuple[UtcDateTime, ...]
    entry_cutoff: UtcDateTime
    pre_close_at: UtcDateTime
    last_order_at: UtcDateTime
    close_job_at: UtcDateTime
    eod_report_at: UtcDateTime

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if not self.open < self.cont_end <= self.close:
            raise ValueError("open < cont_end <= close 여야 한다")
        if not self.open <= self.entry_window_start <= self.entry_cutoff <= self.cont_end:
            raise ValueError("진입 창이 세션 안에 있어야 한다")
        if not self.open < self.last_order_at <= self.cont_end:
            raise ValueError("마지막 주문 시각이 접속매매 구간 안에 있어야 한다")
        if not self.open < self.pre_close_at <= self.cont_end:
            raise ValueError("마감 전 점검 시각이 접속매매 구간 안에 있어야 한다")
        if not self.close <= self.close_job_at <= self.eod_report_at:
            raise ValueError("마감 작업은 폐장 뒤, 리포트는 그 뒤여야 한다")
        if list(self.cycle_slots) != sorted(set(self.cycle_slots)):
            raise ValueError("사이클 슬롯은 중복 없이 시간순이어야 한다")
        if self.cycle_slots and not (
            self.open < self.cycle_slots[0] and self.cycle_slots[-1] < self.cont_end
        ):
            raise ValueError("사이클 슬롯은 접속매매 구간 안에 있어야 한다")
        return self

    def in_entry_window(self, now: datetime) -> bool:
        return self.entry_window_start <= now < self.entry_cutoff

    def orders_allowed(self, now: datetime) -> bool:
        """새 주문을 낼 수 있는 시간대인가(접속매매 중이고 마지막 주문 시각 전)."""
        return self.open <= now < self.last_order_at


class SessionEvent(Value):
    """실시간 장운영 신호. `phase`는 어댑터가 코드에서 옮긴 값이고, 모르는 코드면 None."""

    phase: SessionPhase | None
    code: str  # 원문 코드(대소문자 구분). 로그·진단용이며 분기하지 않는다
    exchange_time: UtcDateTime | None = None
    received_at: UtcDateTime


class ViEvent(Value):
    """변동성 완화장치 신호."""

    symbol: Symbol
    state: ViState
    release_at: UtcDateTime | None = None  # 브로커가 준 해제 예정 시각(있을 때)
    received_at: UtcDateTime


class FeeRate(Value):
    """위탁 수수료율 한 행. `side=None`은 매수·매도 공통."""

    env: KiwoomEnv
    instrument_class: InstrumentClass
    side: Side | None = None
    rate: Ratio = Field(ge=0, lt=1)
    rounding: Rounding = Rounding.FLOOR
    round_unit: int = Field(default=1, ge=1)
    min_fee_krw: KrwNonNeg = 0
    effective_from: date
    effective_to: date | None = None
    source: RateSource
    confidence: RateConfidence

    @model_validator(mode="after")
    def _check_period(self) -> Self:
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("유효 기간이 뒤집혔다")
        return self


class TaxRate(Value):
    """매도 거래세율(농특세 포함) 한 행. 끝 날짜는 필수다 — 지난 세율을 조용히 연장하지 않는다."""

    env: KiwoomEnv
    market: Market
    instrument_class: InstrumentClass
    rate: Ratio = Field(ge=0, lt=1)
    round_unit: int = Field(default=1, ge=1)
    effective_from: date
    effective_to: date
    source: RateSource
    confidence: RateConfidence

    @model_validator(mode="after")
    def _check_period(self) -> Self:
        if self.effective_to < self.effective_from:
            raise ValueError("유효 기간이 뒤집혔다")
        return self


class ActiveRates(Value):
    """어느 날 한 종목군에 적용되는 요율 묶음."""

    buy_fee: FeeRate
    sell_fee: FeeRate
    sell_tax: TaxRate
    confidence: RateConfidence  # 셋 중 가장 약한 신뢰도


class CostEstimate(Value):
    """왕복 비용 추정.

    `round_trip_pct = 100 × (매수 수수료 + 매도 수수료 + 매도 세금) + 스프레드 + 2 × 슬리피지`.
    """

    buy_fee_rate: Ratio
    sell_fee_rate: Ratio
    sell_tax_rate: Ratio
    spread_bps: Ratio
    slippage_bps: int = Field(ge=0)
    round_trip_pct: Ratio
    confidence: RateConfidence


class FillCosts(Value):
    """체결 한 건의 추정 수수료·세금."""

    fee_krw: KrwNonNeg
    tax_krw: KrwNonNeg
    estimated: bool = True


class WatchPlan(Value):
    """실시간 감시 대상의 우선순위 계획. 한도를 넘으면 뒤 순위부터 떨어진다."""

    p0_holdings: tuple[Symbol, ...] = ()
    p1_regime: tuple[Symbol, ...] = ()
    p2_candidates: tuple[Symbol, ...] = ()
    p3_rest: tuple[Symbol, ...] = ()
    max_symbols: int = Field(ge=1)

    def ordered(self) -> tuple[str, ...]:
        """우선순위 순서의 전체 목록(중복 제거)."""
        return unique_in_order(
            (*self.p0_holdings, *self.p1_regime, *self.p2_candidates, *self.p3_rest)
        )

    def selected(self) -> tuple[str, ...]:
        return self.ordered()[: self.max_symbols]

    def dropped(self) -> tuple[str, ...]:
        return self.ordered()[self.max_symbols :]


class WatchReport(Value):
    """감시 계획 적용 결과."""

    registered: tuple[Symbol, ...] = ()
    dropped: tuple[Symbol, ...] = ()  # 한도 때문에 등록하지 않음
    rejected: tuple[Symbol, ...] = ()  # 서버가 거절함


class FeedHealth(Value):
    """시세 공급 상태 요약."""

    ws_state: WsState
    last_frame_at: UtcDateTime | None = None
    watched: int = Field(ge=0)
    stale_symbols: int = Field(ge=0)
    rest_fallback_active: bool = False


class QuoteBatch(Value):
    """`quotes_latest`에서 어떤 개정 번호 이후에 바뀐 시세 묶음(api의 시세 꼬리용)."""

    rev: int = Field(ge=0)  # 이 묶음까지 반영한 개정 번호. 다음 조회의 기준이다
    quotes: tuple[Quote, ...] = ()


class OpenEvidence(Value):
    """오늘 개장했다고 볼 근거."""

    at: UtcDateTime
    kind: OpenEvidenceKind


class WatchlistEntry(Value):
    """유니버스 한 행(`watchlist_entries`)."""

    trade_date: date
    symbol: Symbol
    rank: int = Field(ge=1)
    role: WatchRole
    adv_krw: Krw | None = None
    note: ShortText | None = None

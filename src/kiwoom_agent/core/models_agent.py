"""에이전트 영역의 값: 실행, 컨텍스트, LLM 출력 스키마, 판단 기록, 승인.

두 종류의 모델이 섞여 있어 구분한다.
- **와이어 모델**(`CycleDecision`, `EntryProposal`, `HoldingAction`): LLM이 채우는 JSON의 스키마다.
  제공자의 구조화 출력 제약을 따른다 — 모든 키 필수(기본값 없음), 선택 값은 `X | None`,
  dict·tuple·set·재귀 금지, 수치 범위는 스키마가 아니라 검증기(`agent/validator.py`)에서.
  수치가 JSON number여야 해서 **여기에만 float가 있다**(5.2절의 예외). 검증기가 받은 즉시
  `Decimal`로 정규화하고, float는 원장·이벤트·체크포인트로 넘어가지 않는다.
- 그 밖은 전부 내부 값이며 `Value` 규칙(불변, 모르는 필드 거부, float 없음)을 따른다.

와이어 모델의 `Field(description=...)`은 모델에게 보이는 프롬프트의 일부라 영어로 쓴다.
"""

import math
from datetime import date
from decimal import Decimal
from typing import Final, Literal, Self

from pydantic import Field, model_validator

from kiwoom_agent.core.enums import (
    ApprovalStatus,
    Conviction,
    DataQuality,
    DecisionAction,
    DecisionItemKind,
    DecisionRecordStatus,
    DecisionStatus,
    EntryStyle,
    EvidenceTag,
    HoldingActionKind,
    InstrumentClass,
    IntentPurpose,
    ItemResult,
    Market,
    MarketView,
    OutcomeHorizon,
    RunKind,
    RunOutcome,
    RunStatus,
    SessionPhase,
    Side,
    SizeBucket,
    SkipReason,
    Trend,
)
from kiwoom_agent.core.model import (
    JsonObject,
    KoText,
    NonEmptyStr,
    Sha256Hex,
    ShortText,
    Symbol,
    Value,
    WireModel,
)
from kiwoom_agent.core.money import Krw, KrwNonNeg, Price, Qty, Ratio, quantize_pct
from kiwoom_agent.core.timeutil import UtcDateTime

# 검증기 V5·V6의 범위 봉투. 스키마에는 넣지 못하므로(제공자가 강제하지 않는다) 상수로 공유한다.
STOP_LOSS_PCT_RANGE: Final = (Decimal("1.0"), Decimal("8.0"))
TAKE_PROFIT_PCT_RANGE: Final = (Decimal("1.0"), Decimal("30.0"))
EXPECTED_MOVE_PCT_RANGE: Final = (Decimal("0.0"), Decimal("30.0"))
MAX_HOLD_DAYS_RANGE: Final = (0, 10)
TIGHTEN_STOP_PCT_RANGE: Final = (Decimal("0.7"), Decimal("8.0"))
MAX_EVIDENCE_TAGS: Final = 4
MAX_TEXT_CHARS: Final = 600

CandidateSlot = Literal[
    "C01", "C02", "C03", "C04", "C05", "C06", "C07", "C08", "C09", "C10", "C11", "C12"
]
HoldingSlot = Literal["H01", "H02", "H03", "H04", "H05", "H06", "H07", "H08", "H09", "H10"]


def candidate_slot(index: int) -> str:
    """0부터 세는 순번 → `C01`… 슬롯 이름."""
    return f"C{index + 1:02d}"


def holding_slot(index: int) -> str:
    return f"H{index + 1:02d}"


# --------------------------------------------------------------------------- LLM 와이어 모델


class EntryProposal(WireModel):
    """신규 진입 제안 하나. 종목 코드·수량·가격은 없다(슬롯만 고른다)."""

    slot: CandidateSlot = Field(description="Candidate slot from the CANDIDATES table.")
    conviction: Conviction = Field(description="Confidence in this entry.")
    size_bucket: SizeBucket = Field(description="Fraction of the per-trade risk budget to use.")
    entry_style: EntryStyle = Field(description="How aggressively to price the entry order.")
    stop_loss_pct: float = Field(description="Stop distance below entry, percent. 1.0 to 8.0.")
    take_profit_pct: float = Field(description="Target distance above entry, percent. 1.0 to 30.")
    expected_move_pct: float = Field(description="Expected favourable move, percent. 0 to 30.")
    max_hold_days: int = Field(description="Maximum holding period in trading days. 0 to 10.")
    thesis_ko: str = Field(description="Why enter now. Korean, one or two sentences.")
    invalidation_ko: str = Field(description="What would prove the thesis wrong. Korean.")
    evidence: list[EvidenceTag] = Field(min_length=1, description="1 to 4 evidence tags.")


class HoldingAction(WireModel):
    """보유 종목 하나에 대한 행동."""

    slot: HoldingSlot = Field(description="Holding slot from the HOLDINGS table.")
    action: HoldingActionKind = Field(description="HOLD keeps the position unchanged.")
    new_stop_loss_pct: float | None = Field(
        description="Only for TIGHTEN_STOP: new stop distance below the last price, percent."
    )
    reason_ko: str = Field(description="Reason in Korean, one sentence.")
    evidence: list[EvidenceTag] = Field(min_length=1, description="1 to 4 evidence tags.")


class CycleDecision(WireModel):
    """한 사이클의 판단 전체. 실패·불확실은 빈 `entries`와 `HOLD`로 표현한다."""

    snapshot_id: str = Field(description="Echo the snapshot token shown in the request.")
    market_view: MarketView = Field(description="Your read of the market regime.")
    data_quality: DataQuality = Field(description="Whether the provided data looked usable.")
    holdings: list[HoldingAction] = Field(description="One item per holding shown.")
    entries: list[EntryProposal] = Field(description="New entries. Empty when none.")
    no_entry_reason_ko: str | None = Field(
        description="Korean reason when entries is empty, otherwise null."
    )
    summary_ko: str = Field(description="One-line Korean summary of this decision.")


def wire_pct(value: float) -> Decimal:
    """와이어 수치(float) → 저장용 Decimal(소수 4자리). float가 내부로 들어오는 유일한 문이다.

    NaN·무한대는 ValueError(V4: 항목 거부).
    """
    if isinstance(value, bool) or not math.isfinite(value):
        raise ValueError("유한한 수가 아니다")
    return quantize_pct(Decimal(repr(float(value))))


# --------------------------------------------------------------------------- 컨텍스트


class AccountBlock(Value):
    """프롬프트의 계좌 요약. 대사 스냅샷과 원장에서 계산한다."""

    equity_krw: Krw
    cash_orderable_krw: Krw
    exposure_pct: Ratio
    day_pnl_pct: Ratio
    entries_today: int = Field(ge=0)
    entries_limit: int = Field(ge=0)
    entry_slots_left: int = Field(ge=0)
    positions: int = Field(ge=0)
    positions_limit: int = Field(ge=0)
    loss_headroom_pct: Ratio


class MarketBlock(Value):
    """프롬프트의 시장 국면 요약(결정적으로 계산한 값)."""

    regime: MarketView
    phase: SessionPhase
    minutes_since_open: int = Field(ge=0)
    minutes_to_cont_end: int = Field(ge=0)
    kospi_proxy_chg_pct: Ratio | None = None
    kosdaq_proxy_chg_pct: Ratio | None = None
    breadth_pct: Ratio | None = None  # 유니버스 중 상승 종목 비율


class CostBlock(Value):
    buy_fee_rate: Ratio
    sell_fee_rate: Ratio
    sell_tax_rate: Ratio
    slippage_bps: int = Field(ge=0)
    typical_round_trip_pct: Ratio


class FeatureRow(Value):
    """종목 피처(FEATURE_VERSION f1). 입력이 없으면 0이 아니라 None이다."""

    chg_pct: Ratio | None = None
    open_pct: Ratio | None = None
    gap_pct: Ratio | None = None
    r5_pct: Ratio | None = None
    r15_pct: Ratio | None = None
    r60_pct: Ratio | None = None
    vwap_pct: Ratio | None = None
    vwap_approx: bool = False  # 재시작 뒤 분봉으로 다시 만든 근사 VWAP
    rvol: Ratio | None = None
    vburst: Ratio | None = None
    rsi_d: Ratio | None = None
    rsi_5m: Ratio | None = None
    atr_pct: Ratio | None = None
    vol20_pct: Ratio | None = None
    ma5: Ratio | None = None
    ma20: Ratio | None = None
    ma60: Ratio | None = None
    trend: Trend | None = None
    brk20_pct: Ratio | None = None
    mom20_pct: Ratio | None = None
    obi5: Ratio | None = None
    spread_ticks: Ratio | None = None
    spread_bps: Ratio | None = None
    to_ul_pct: Ratio | None = None  # 상한가까지 거리
    to_ll_pct: Ratio | None = None
    adv20_krw: KrwNonNeg | None = None
    cost_pct: Ratio | None = None


class HoldingRow(Value):
    """프롬프트 HOLDINGS 표의 한 줄."""

    slot: HoldingSlot
    symbol: Symbol
    name: str
    position_id: NonEmptyStr
    qty: Qty
    sellable_qty: Qty
    avg_cost: Ratio
    last_price: Price | None = None
    unrealized_pnl_pct: Ratio | None = None
    unrealized_pnl_krw: Krw | None = None
    days_held: int = Field(ge=0)
    minutes_held: int = Field(ge=0)
    stop_price: Price | None = None
    stop_dist_pct: Ratio | None = None
    tp_price: Price | None = None
    tp_dist_pct: Ratio | None = None
    high_water: Price | None = None
    days_to_time_stop: int | None = None
    can_agent_exit: bool  # 최소 보유 시간 안이면 False
    thesis_ko: KoText | None = None
    invalidation_ko: KoText | None = None
    features: FeatureRow


class CandidateRow(Value):
    """프롬프트 CANDIDATES 표의 한 줄."""

    slot: CandidateSlot
    symbol: Symbol
    name: str
    market: Market
    instrument_class: InstrumentClass
    last_price: Price
    triggers: tuple[ShortText, ...] = ()  # 선정 계기(brk, pull, mom, plan)
    score: Ratio
    seen: int = Field(default=0, ge=0)  # 최근 호출에서 제시됐지만 선택되지 않은 횟수
    features: FeatureRow


class PendingRow(Value):
    """진행 중인 의도·주문 한 줄(모델이 같은 종목을 또 고르지 않게 보여 준다)."""

    symbol: Symbol
    side: Side
    purpose: IntentPurpose
    qty: Qty
    state: ShortText


class RecentRow(Value):
    """오늘의 최근 판단 한 줄."""

    at: UtcDateTime
    summary_ko: ShortText
    n_entries: int = Field(ge=0)
    n_exits: int = Field(ge=0)


class ClosedRow(Value):
    """오늘 종결한 거래 한 줄."""

    symbol: Symbol
    net_pnl_pct: Ratio
    exit_reason: ShortText


class SlotMapRow(Value):
    """슬롯 → 종목 대응. 모델 출력의 슬롯은 이 표로만 종목이 된다."""

    slot: NonEmptyStr
    kind: DecisionItemKind
    symbol: Symbol
    name: str
    position_id: str | None = None
    ref_price: Price | None = None  # 스냅샷 시점 가격(의도 초안의 기준가)


class ExcludedRow(Value):
    symbol: Symbol
    reason: ShortText


class CycleContext(Value):
    """한 사이클의 입력 전체. 저장된 스냅샷이 곧 "모델이 무엇을 보고 판단했는가"의 증거다."""

    snapshot_id: NonEmptyStr
    snapshot_token: NonEmptyStr
    as_of: UtcDateTime
    trade_date: date
    kind: RunKind
    feature_version: NonEmptyStr
    account: AccountBlock
    market: MarketBlock
    cost: CostBlock
    holdings: tuple[HoldingRow, ...] = ()
    candidates: tuple[CandidateRow, ...] = ()
    pending: tuple[PendingRow, ...] = ()
    recent: tuple[RecentRow, ...] = ()
    closed_today: tuple[ClosedRow, ...] = ()
    entries_allowed: bool
    entries_block_reason: ShortText | None = None
    slot_map: tuple[SlotMapRow, ...] = ()
    excluded: tuple[ExcludedRow, ...] = ()

    @model_validator(mode="after")
    def _check_slots(self) -> Self:
        shown = [row.slot for row in self.holdings] + [row.slot for row in self.candidates]
        mapped = [row.slot for row in self.slot_map]
        if len(mapped) != len(set(mapped)):
            raise ValueError("슬롯 표에 같은 슬롯이 두 번 있다")
        if set(shown) != set(mapped) or len(shown) != len(mapped):
            raise ValueError("표에 보인 슬롯과 슬롯 표가 일치해야 한다")
        return self

    def resolve(self, slot: str) -> SlotMapRow | None:
        return next((row for row in self.slot_map if row.slot == slot), None)


class ContextSnapshot(Value):
    """저장된 컨텍스트(`context_snapshots`). 실행과 1:1."""

    snapshot_id: NonEmptyStr
    run_id: NonEmptyStr
    token: NonEmptyStr
    as_of: UtcDateTime
    feature_version: NonEmptyStr
    context: CycleContext
    rendered_text: str  # 모델에게 보낸 user 메시지 원문
    token_estimate: int = Field(ge=0)


class CycleRequest(Value):
    """`DecisionModel.decide_cycle`의 입력."""

    run_id: NonEmptyStr
    snapshot_id: NonEmptyStr
    snapshot_token: NonEmptyStr
    context: CycleContext
    day_block: str  # 하루 동안 바이트 단위로 같은 system 블록 2(캐시 대상)
    deadline_s: float = Field(gt=0)  # 저장되지 않는 실행 매개변수라 float를 쓴다


# --------------------------------------------------------------------------- 모델 호출 기록


class ModelCall(Value):
    """LLM 요청 한 번의 기록(`llm_calls` 한 행). 본문 전체를 남겨 발표 자료의 근거로 쓴다."""

    id: int = Field(default=0, ge=0)
    run_id: NonEmptyStr
    provider: NonEmptyStr  # anthropic | openai_compat | kit | rules
    model: NonEmptyStr  # 요청한 모델 이름
    model_served: str | None = None  # 응답이 말한 모델 이름
    status: DecisionStatus
    stop_reason: str | None = None
    attempt: int = Field(default=1, ge=1)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cache_read_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    cost_usd_micros: int = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)
    started_at: UtcDateTime
    finished_at: UtcDateTime
    http_status: int | None = None
    request_id: str | None = None
    error_code: str | None = None
    error_text: str | None = Field(default=None, max_length=300)  # 비밀을 지운 요약
    prompt_version: NonEmptyStr
    schema_version: NonEmptyStr
    request_hash: Sha256Hex
    user_text: str
    response_text: str | None = None


class DecisionOutcome(Value):
    """`decide_cycle`의 반환. 예외 대신 `status`로 실패를 말한다. `value`는 OK일 때만 있다."""

    status: DecisionStatus
    value: CycleDecision | None = None
    calls: tuple[ModelCall, ...] = ()
    model_name: NonEmptyStr  # 예: `anthropic:<model>`, `rules:v1`
    error: ShortText | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.status is DecisionStatus.OK) != (self.value is not None):
            raise ValueError("value는 status가 OK일 때만, 그리고 반드시 있어야 한다")
        return self


class LlmUsage(Value):
    """거래일·제공자·모델별 LLM 호출 집계(`LlmCallRepo.usage`). 본문 없이 숫자만 담는다."""

    trade_date: date
    provider: NonEmptyStr
    model: NonEmptyStr
    n_calls: int = Field(ge=0)
    n_failed: int = Field(ge=0)  # status가 OK가 아닌 호출
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cache_read_tokens: int = Field(ge=0)
    cache_write_tokens: int = Field(ge=0)
    cost_usd_micros: int = Field(ge=0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.n_failed > self.n_calls:
            raise ValueError("실패한 호출 수가 전체 호출 수보다 많다")
        return self


class PromptVersion(Value):
    version: NonEmptyStr
    sha256: Sha256Hex
    text: str
    created_at: UtcDateTime


# --------------------------------------------------------------------------- 실행과 판단 기록


class AgentRun(Value):
    """에이전트 실행 한 번. `(trade_date, kind, slot)`이 유일해 슬롯당 한 번만 돈다."""

    run_id: NonEmptyStr
    kind: RunKind
    trade_date: date
    slot: NonEmptyStr
    status: RunStatus
    skip_reason: SkipReason | None = None
    snapshot_id: str | None = None
    decision_id: str | None = None
    outcome: RunOutcome | None = None
    model_name: str | None = None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None = None
    timings: dict[str, int] = Field(default_factory=dict)  # 단계 이름 → 밀리초
    errors: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.status is RunStatus.SKIPPED) != (self.skip_reason is not None):
            raise ValueError("skip_reason은 SKIPPED일 때만, 그리고 반드시 있어야 한다")
        return self


class AgentRunPatch(Value):
    """실행 CAS와 함께 바꿀 필드. 설정한 필드만 갱신한다."""

    skip_reason: SkipReason | None = None
    snapshot_id: str | None = None
    decision_id: str | None = None
    outcome: RunOutcome | None = None
    model_name: str | None = None
    finished_at: UtcDateTime | None = None
    timings: dict[str, int] | None = None
    errors: tuple[ShortText, ...] | None = None


class DecisionRecord(Value):
    """저장된 판단(`decisions`). 실행과 1:1이며 다시 실행돼도 모델을 다시 부르지 않는다."""

    decision_id: NonEmptyStr
    run_id: NonEmptyStr
    snapshot_id: NonEmptyStr
    status: DecisionRecordStatus
    fallback_reason: DecisionStatus | None = None  # HOLD_FALLBACK의 원인
    model_name: NonEmptyStr
    market_view: MarketView | None = None
    data_quality: DataQuality | None = None
    summary_ko: KoText
    no_entry_reason_ko: KoText | None = None
    valid_until: UtcDateTime
    created_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.status is DecisionRecordStatus.HOLD_FALLBACK) != (
            self.fallback_reason is not None
        ):
            raise ValueError("fallback_reason은 HOLD_FALLBACK일 때만, 그리고 반드시 있어야 한다")
        return self


class DecisionItem(Value):
    """검증을 거친 판단 항목. 정규화된 값과 모델이 낸 원문을 함께 남긴다."""

    item_id: NonEmptyStr  # `{decision_id}:E:{slot}` / `{decision_id}:H:{slot}`
    decision_id: NonEmptyStr
    kind: DecisionItemKind
    slot: NonEmptyStr
    symbol: Symbol
    name: str | None = None
    action: DecisionAction
    result: ItemResult
    reject_reason: ShortText | None = None  # 검증기 규칙 id(V2 등)와 설명
    conviction: Conviction | None = None
    size_bucket: SizeBucket | None = None
    entry_style: EntryStyle | None = None
    stop_loss_pct: Ratio | None = None
    take_profit_pct: Ratio | None = None
    expected_move_pct: Ratio | None = None
    new_stop_loss_pct: Ratio | None = None
    max_hold_days: int | None = None
    text_ko: KoText | None = None  # 진입 논지 또는 보유 행동의 이유
    invalidation_ko: KoText | None = None
    evidence: tuple[EvidenceTag, ...] = ()
    ref_price: Price | None = None
    raw: JsonObject | None = None  # 모델이 낸 항목 원문(조임·거부 전). 암묵적 HOLD면 None
    intent_id: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        is_entry = self.kind is DecisionItemKind.ENTRY
        if is_entry != (self.action is DecisionAction.ENTER):
            raise ValueError("진입 항목의 행동은 ENTER, 보유 항목은 그 밖이어야 한다")
        if (self.result is ItemResult.REJECTED) != (self.reject_reason is not None):
            raise ValueError("reject_reason은 REJECTED일 때만, 그리고 반드시 있어야 한다")
        return self


class StoredDecision(Value):
    """저장된 판단과 그 항목들(`AgentRunRepo.decision`의 반환)."""

    record: DecisionRecord
    items: tuple[DecisionItem, ...] = ()


class OutcomeLabel(Value):
    """판단 항목의 사후 결과(`decision_outcomes`). `(item_id, horizon)`이 유일하다."""

    item_id: NonEmptyStr
    horizon: OutcomeHorizon
    ref_price: Price
    price: Price
    ret_pct: Ratio
    net_ret_pct: Ratio  # 왕복 비용을 뺀 값
    labelled_at: UtcDateTime


# --------------------------------------------------------------------------- 승인


class ApprovalRequest(Value):
    """승인 요청(`approvals`). 승인의 유일한 권위는 이 행의 CAS다."""

    approval_id: NonEmptyStr  # `ap:{intent_id}`
    approval_no: int = Field(default=0, ge=0)  # 정수 기본 키(Telegram 콜백용). 0 = 삽입 전
    intent_id: NonEmptyStr
    run_id: str | None = None
    status: ApprovalStatus
    nonce: str = Field(pattern=r"^[0-9a-f]{8}$")
    summary_ko: KoText
    est_cost_krw: KrwNonNeg
    requested_at: UtcDateTime
    expires_at: UtcDateTime
    resolved_at: UtcDateTime | None = None
    resolved_by: str | None = None
    note: ShortText | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.expires_at <= self.requested_at:
            raise ValueError("만료 시각은 요청 시각보다 뒤여야 한다")
        if (self.status is ApprovalStatus.PENDING) != (self.resolved_at is None):
            raise ValueError("resolved_at은 pending이 아닐 때만, 그리고 반드시 있어야 한다")
        return self

"""계좌 영역의 값: 스냅샷·포지션·보호 계획·대사 결과·종목 차단.

브로커가 말하는 것(`AccountSnapshot`, `Holding`)과 원장이 믿는 것(`Position`)을 타입으로 가른다.
둘을 맞추는 일은 대사(reconcile)만 한다.
"""

from datetime import date, datetime
from typing import Self

from pydantic import Field, model_validator

from kiwoom_agent.core.enums import (
    AdjustmentKind,
    BlockScope,
    DiffAction,
    DiffCode,
    DiffSeverity,
    ForeignOrderStatus,
    PlanEventKind,
    PlanOrigin,
    PlanState,
    PositionOrigin,
    ReconcileOutcome,
    ReconcileScope,
    ReconcileTrigger,
    Side,
    StopKind,
    SymbolBlockReason,
    TightenReject,
)
from kiwoom_agent.core.model import (
    JsonObject,
    KoText,
    NonEmptyStr,
    ShortText,
    Symbol,
    Value,
)
from kiwoom_agent.core.money import Krw, KrwNonNeg, Price, Qty, Ratio
from kiwoom_agent.core.timeutil import UtcDateTime

# --------------------------------------------------------------------------- 브로커가 말하는 계좌


class AccountIdentity(Value):
    """계좌 지문. 계좌번호 원문은 어디에도 싣지 않는다."""

    fingerprint: NonEmptyStr  # 계좌번호의 단방향 해시(프로필 고정 검증용)
    masked: NonEmptyStr  # 끝 4자리만 보이는 표시용 문자열


class Holding(Value):
    """브로커가 말하는 보유 한 종목."""

    symbol: Symbol
    name: str | None = None
    qty: Qty
    sellable_qty: Qty
    avg_cost: Ratio = Field(ge=0)  # 평균 매입 단가(소수 가능)
    eval_price: Price | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.sellable_qty > self.qty:
            raise ValueError("매도 가능 수량이 보유 수량을 넘는다")
        return self


class CashBalance(Value):
    """`BrokerPort.get_cash`의 결과."""

    deposit_krw: Krw
    orderable_krw: Krw  # 주문 가능 금액(미수 포함일 수 있다)
    orderable_cash_only_krw: Krw  # 현금만으로 살 수 있는 금액. 가용 현금 계산의 기준
    d2_estimated_krw: Krw | None = None
    unsettled_debt_krw: KrwNonNeg = 0
    as_of: UtcDateTime


class HoldingsSnapshot(Value):
    """`BrokerPort.get_holdings`의 결과. 모든 페이지를 다 읽었을 때만 만들어진다."""

    holdings: tuple[Holding, ...]
    total_eval_krw: Krw | None = None
    total_purchase_krw: Krw | None = None
    as_of: UtcDateTime

    @model_validator(mode="after")
    def _check_unique(self) -> Self:
        symbols = [holding.symbol for holding in self.holdings]
        if len(symbols) != len(set(symbols)):
            raise ValueError("같은 종목이 두 번 들어 있다")
        return self


class AccountSnapshot(Value):
    """계좌 스냅샷. 전부-아니면-전무: 일부만 읽은 스냅샷은 저장하지 않는다."""

    snapshot_id: int = Field(default=0, ge=0)  # 0 = 아직 삽입 전
    broker_as_of: UtcDateTime  # 브로커 조회를 **시작한** 시각(이후 접수된 주문은 미반영으로 본다)
    deposit_krw: Krw
    orderable_krw: Krw
    orderable_cash_only_krw: Krw
    d2_estimated_krw: Krw | None = None
    unsettled_debt_krw: KrwNonNeg = 0
    holdings: tuple[Holding, ...] = ()
    equity_krw: Krw  # 평가 자산 = 예수금(D+2 추정) + 보유 평가액
    complete: bool = True

    @model_validator(mode="after")
    def _check_unique(self) -> Self:
        symbols = [holding.symbol for holding in self.holdings]
        if len(symbols) != len(set(symbols)):
            raise ValueError("같은 종목이 두 번 들어 있다")
        return self

    def holding(self, symbol: str) -> Holding | None:
        return next((h for h in self.holdings if h.symbol == symbol), None)


class BalanceEvent(Value):
    """실시간 잔고 신호. 원장을 직접 바꾸지 않고 대사를 깨우는 데만 쓴다."""

    symbol: Symbol
    qty: Qty | None = None
    sellable_qty: Qty | None = None
    avg_cost: Ratio | None = None
    received_at: UtcDateTime


# --------------------------------------------------------------------------- 원장의 포지션


class Position(Value):
    """원장의 포지션(종목당 한 행, 지우지 않는다). 수량이 0에서 양수가 되면 새 position_id."""

    symbol: Symbol
    position_id: NonEmptyStr
    qty: Qty
    cost_basis_krw: KrwNonNeg  # 남은 수량의 매입 원가 합(수수료 제외)
    avg_cost: Ratio = Field(ge=0)
    buy_fee_pool_krw: KrwNonNeg = 0  # 남은 수량에 배분된 매수 수수료
    realized_pnl_today_krw: Krw = 0
    realized_trade_date: date | None = None  # realized_pnl_today_krw가 속한 거래일
    origin: PositionOrigin
    broker_qty: Qty | None = None  # 마지막으로 본 브로커 값(대사용)
    broker_sellable_qty: Qty | None = None
    broker_seen_at: UtcDateTime | None = None
    opened_at: UtcDateTime | None = None
    updated_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.qty == 0 and (self.cost_basis_krw != 0 or self.buy_fee_pool_krw != 0):
            raise ValueError("수량이 0이면 원가와 수수료 풀도 0이어야 한다")
        return self

    @property
    def is_open(self) -> bool:
        return self.qty > 0


class PositionPlan(Value):
    """포지션의 보호 계획(손절·익절·시간 손절). 손절가는 올라가기만 한다."""

    position_id: NonEmptyStr
    symbol: Symbol
    state: PlanState
    plan_version: int = Field(ge=1)  # 재무장할 때마다 +1. 보호 청산 의도 id에 들어간다
    origin: PlanOrigin
    stop_price: Price
    stop_kind: StopKind
    tp_price: Price | None = None
    high_water: Price | None = None  # 진입 후 최고가(추적 손절 기준)
    time_stop_date: date | None = None
    entry_cost_pct: Ratio | None = None  # 진입 당시 왕복 비용 추정
    thesis_ko: KoText | None = None
    invalidation_ko: KoText | None = None
    opened_at: UtcDateTime
    updated_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.tp_price is not None and self.tp_price <= self.stop_price:
            raise ValueError("익절가는 손절가보다 높아야 한다")
        return self


class PositionPlanPatch(Value):
    """보호 계획 CAS와 함께 바꿀 필드. 설정한 필드만 갱신한다. plan_version은 저장소가 올린다."""

    stop_price: Price | None = None
    stop_kind: StopKind | None = None
    tp_price: Price | None = None
    high_water: Price | None = None
    time_stop_date: date | None = None


class TightenResult(Value):
    """손절 조이기 요청의 결과. 거부는 예외가 아니라 값이다."""

    applied: bool
    stop_price: Price | None = None  # 적용 뒤(또는 현재)의 손절가. 계획이 없으면 None
    reason: TightenReject | None = None  # 적용하지 않은 이유

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.applied != (self.reason is None):
            raise ValueError("reason은 적용하지 않았을 때만, 그리고 반드시 있어야 한다")
        return self


class PositionPlanEvent(Value):
    """보호 계획 변경 이력. `source_key`가 유일해 같은 변경이 두 번 적용되지 않는다."""

    source_key: NonEmptyStr  # 예: `{item_id}:tighten`
    position_id: NonEmptyStr
    symbol: Symbol
    plan_version: int = Field(ge=1)
    kind: PlanEventKind
    stop_price_before: Price | None = None
    stop_price_after: Price | None = None
    stop_kind: StopKind | None = None
    tp_price_after: Price | None = None
    note_ko: ShortText | None = None
    at: UtcDateTime


class EquityPoint(Value):
    """평가 자산 시계열의 한 점."""

    at: UtcDateTime
    trade_date: date
    equity_krw: Krw
    cash_krw: Krw
    exposure_krw: KrwNonNeg
    realized_today_krw: Krw
    unrealized_krw: Krw


class DailySummary(Value):
    """거래일 하루의 집계(`daily_summaries`). close 작업이 만든다."""

    trade_date: date
    start_equity_krw: Krw
    end_equity_krw: Krw
    realized_pnl_krw: Krw
    unrealized_pnl_krw: Krw
    fees_krw: KrwNonNeg
    taxes_krw: KrwNonNeg
    turnover_krw: KrwNonNeg
    n_entries: int = Field(ge=0)
    n_exits: int = Field(ge=0)
    n_round_trips: int = Field(ge=0)
    n_wins: int = Field(ge=0)
    n_losses: int = Field(ge=0)
    max_drawdown_pct: Ratio | None = None
    llm_cost_usd_micros: int = Field(default=0, ge=0)
    n_cycles: int = Field(default=0, ge=0)
    n_llm_calls: int = Field(default=0, ge=0)


# --------------------------------------------------------------------------- 대사


class ReconcileRun(Value):
    """대사 실행 한 번. 실패도 예외가 아니라 `outcome=FAILED`로 기록한다."""

    id: int = Field(default=0, ge=0)
    scope: ReconcileScope
    trigger: ReconcileTrigger
    outcome: ReconcileOutcome | None = None  # 진행 중이면 None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None = None
    calls: int = Field(default=0, ge=0)  # 브로커 호출 수
    diffs: int = Field(default=0, ge=0)
    error: ShortText | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.outcome is None) != (self.finished_at is None):
            raise ValueError("outcome과 finished_at은 함께 채워진다")
        return self


class ReconcileDiff(Value):
    """원장과 브로커의 차이 한 건."""

    id: int = Field(default=0, ge=0)
    reconcile_id: int = Field(gt=0)
    code: DiffCode
    severity: DiffSeverity
    symbol: Symbol | None = None
    order_id: int | None = None
    ledger_json: JsonObject | None = None
    broker_json: JsonObject | None = None
    action: DiffAction | None = None  # 대사가 한 일
    confirmed: int = Field(default=1, ge=1)  # 연속으로 관측된 횟수
    created_at: UtcDateTime
    resolved_at: UtcDateTime | None = None
    resolved_by: str | None = None


class LedgerAdjustment(Value):
    """대사가 원장을 고친 기록. 체결 없이 수량·원가·현금을 바꾼 유일한 흔적이다."""

    id: int = Field(default=0, ge=0)
    reconcile_id: int | None = None
    kind: AdjustmentKind
    symbol: Symbol | None = None
    delta_qty: int = 0
    delta_krw: Krw = 0
    before_json: JsonObject | None = None
    after_json: JsonObject | None = None
    reason: ShortText
    created_at: UtcDateTime


class SymbolBlock(Value):
    """종목 차단. 같은 (종목, 사유)의 활성 행은 하나뿐이다."""

    id: int = Field(default=0, ge=0)
    symbol: Symbol
    reason: SymbolBlockReason
    scope: BlockScope
    ref_order_id: int | None = None
    note: ShortText | None = None
    created_at: UtcDateTime
    expires_at: UtcDateTime | None = None  # 당일 한정 차단 등
    cleared_at: UtcDateTime | None = None
    cleared_by: str | None = None

    def active(self, now: datetime) -> bool:
        if self.cleared_at is not None:
            return False
        return self.expires_at is None or now < self.expires_at


class ForeignOrder(Value):
    """원장에 없는데 브로커에 있는 주문. 유일 키는 `(trade_date, broker_order_no)`."""

    trade_date: date
    broker_order_no: NonEmptyStr
    symbol: Symbol
    side: Side | None = None
    qty: Qty
    price: Price | None = None
    filled_qty: Qty = 0
    remaining_qty: Qty = 0
    status: ForeignOrderStatus
    suspected_duplicate: bool = False  # 우리 UNKNOWN 주문과 모양이 같다
    adopted_order_id: int | None = None
    first_seen_at: UtcDateTime
    last_seen_at: UtcDateTime

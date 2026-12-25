"""거래 영역의 값: 의도·리스크 판정·주문·취소·체결과 브로커가 돌려주는 주문 정보.

불변식을 모델이 직접 지킨다. 여기서 막지 못하면 서로 모르는 모듈들이 각자 다른 가정으로
원장에 쓰게 되고, 그 결과는 중복 주문이나 풀리지 않는 예약이다.
"""

from datetime import date, datetime
from typing import Self

from pydantic import Field, model_validator

from kiwoom_agent.core.enums import (
    CancelReason,
    Conviction,
    FeeTaxSource,
    FillKind,
    FillSource,
    IntentPurpose,
    IntentResult,
    IntentSource,
    IntentState,
    MarketView,
    OrderActionKind,
    OrderActionState,
    OrderAttribution,
    OrderEventKind,
    OrderState,
    OrderType,
    PriceStyle,
    RiskDecision,
    RiskStage,
    RuleOutcome,
    SessionPhase,
    Side,
    SizeBucket,
    SizeConstraint,
    StateReason,
)
from kiwoom_agent.core.ids import client_key as make_client_key
from kiwoom_agent.core.model import KoText, NonEmptyStr, ShortText, Symbol, Value
from kiwoom_agent.core.models_account import Position, PositionPlan, SymbolBlock
from kiwoom_agent.core.models_market import (
    BookTop,
    CostEstimate,
    Instrument,
    Quote,
    SessionInstants,
    SymbolStatus,
)
from kiwoom_agent.core.models_ops import BrokerCallLog, TradingStateRecord
from kiwoom_agent.core.money import Krw, KrwNonNeg, Price, Qty, QtyPos, Ratio
from kiwoom_agent.core.timeutil import UtcDateTime
from kiwoom_agent.core.transitions import OPEN_INTENT_STATES

_ENTRY_STYLES = frozenset({PriceStyle.MARKETABLE_LIMIT, PriceStyle.PASSIVE_LIMIT})
_EXIT_STYLES = frozenset({PriceStyle.EXIT_NORMAL, PriceStyle.EXIT_URGENT})
# 수량·가격 정책이 확정돼 있어야 하는 의도 상태.
_SIZED_STATES = frozenset(
    {
        IntentState.AWAITING_APPROVAL,
        IntentState.APPROVED,
        IntentState.SUBMITTING,
        IntentState.DONE,
        IntentState.SHADOWED,
    }
)


def _check_side(purpose: IntentPurpose, side: Side) -> None:
    """진입은 매수뿐, 청산은 매도뿐이다(공매도·수동 매수 없음)."""
    if (purpose is IntentPurpose.ENTRY) != (side is Side.BUY):
        raise ValueError("ENTRY는 BUY, EXIT_*는 SELL이어야 한다")


def _check_style(purpose: IntentPurpose, style: PriceStyle) -> None:
    allowed = _ENTRY_STYLES if purpose is IntentPurpose.ENTRY else _EXIT_STYLES
    if style not in allowed:
        raise ValueError("가격 방식이 주문 목적과 맞지 않는다")


# --------------------------------------------------------------------------- 의도


class IntentDraft(Value):
    """의도 초안. 수량·가격은 아직 없다 — 리스크 게이트가 정한다.

    `intent_id`는 결정적이며 멱등 키다(`core/ids.py`). 같은 초안을 두 번 제안해도 의도는 하나다.
    """

    intent_id: NonEmptyStr
    source: IntentSource
    purpose: IntentPurpose
    symbol: Symbol
    side: Side
    requested_qty: QtyPos | None = None  # None이면 수량 산정에 맡긴다(청산은 매도 가능 전량)
    size_bucket: SizeBucket | None = None  # 진입만
    conviction: Conviction | None = None  # 진입만
    stop_loss_pct: Ratio | None = Field(default=None, gt=0)
    take_profit_pct: Ratio | None = Field(default=None, gt=0)
    expected_move_pct: Ratio | None = Field(default=None, ge=0)
    max_hold_days: int | None = Field(default=None, ge=0)
    price_style: PriceStyle
    ref_price: Price | None = None  # 판단 시점의 기준가(전송 직전 가격 이탈 검사에 쓴다)
    valid_until: UtcDateTime
    run_id: str | None = None
    decision_item_id: str | None = None
    position_id: str | None = None  # 청산 대상 포지션
    rationale_ko: KoText

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_side(self.purpose, self.side)
        _check_style(self.purpose, self.price_style)
        if self.purpose is not IntentPurpose.ENTRY and self.size_bucket is not None:
            raise ValueError("size_bucket은 진입에만 쓴다")
        return self


class PricePolicy(Value):
    """주문 가격 정책. 재호가와 마지막 시장가 전환은 청산에만 있다."""

    style: PriceStyle
    limit_price: Price
    ttl_s: int = Field(gt=0)
    reprice_after_s: int | None = Field(default=None, gt=0)
    max_reprices: int = Field(default=0, ge=0)
    final_market: bool = False

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.style in _ENTRY_STYLES and (self.final_market or self.max_reprices > 0):
            raise ValueError("매수는 시장가로 바꾸지 않고 재호가하지 않는다")
        if self.max_reprices > 0 and self.reprice_after_s is None:
            raise ValueError("재호가하려면 reprice_after_s가 필요하다")
        return self


class OrderIntent(Value):
    """원장의 의도 행. 수량·가격 정책·예약·승인 필요 여부가 확정된 초안이다."""

    intent_id: NonEmptyStr
    source: IntentSource
    purpose: IntentPurpose
    symbol: Symbol
    side: Side
    trade_date: date
    state: IntentState
    result: IntentResult | None = None
    state_reason: str | None = None  # IntentReason 값 또는 리스크 규칙 id
    requested_qty: QtyPos | None = None
    qty: Qty = 0  # 확정 수량. 게이트에서 거절되면 0
    size_bucket: SizeBucket | None = None
    conviction: Conviction | None = None
    stop_loss_pct: Ratio | None = Field(default=None, gt=0)
    take_profit_pct: Ratio | None = Field(default=None, gt=0)
    expected_move_pct: Ratio | None = Field(default=None, ge=0)
    max_hold_days: int | None = Field(default=None, ge=0)
    price_style: PriceStyle
    price_policy: PricePolicy | None = None
    ref_price: Price | None = None
    reserved_cash_krw: KrwNonNeg = 0  # 매수 의도가 쥔 현금
    reserved_qty: Qty = 0  # 매도 의도가 쥔 수량
    requires_approval: bool = False
    valid_until: UtcDateTime
    run_id: str | None = None
    decision_item_id: str | None = None
    position_id: str | None = None
    rationale_ko: KoText
    created_at: UtcDateTime
    updated_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_side(self.purpose, self.side)
        _check_style(self.purpose, self.price_style)
        if (self.state is IntentState.DONE) != (self.result is not None):
            raise ValueError("result는 DONE일 때만, 그리고 반드시 있어야 한다")
        if self.state in _SIZED_STATES:
            if self.qty <= 0 or self.price_policy is None:
                raise ValueError("이 상태의 의도는 수량과 가격 정책이 확정돼 있어야 한다")
            if self.price_policy.style is not self.price_style:
                raise ValueError("가격 정책의 방식이 의도의 price_style과 다르다")
        if self.side is Side.BUY and self.reserved_qty != 0:
            raise ValueError("매수 의도는 수량을 예약하지 않는다")
        if self.side is Side.SELL and self.reserved_cash_krw != 0:
            raise ValueError("매도 의도는 현금을 예약하지 않는다")
        if self.state not in OPEN_INTENT_STATES and (self.reserved_cash_krw or self.reserved_qty):
            # 종결과 예약 해제는 같은 트랜잭션이다. 남은 예약은 가용 현금을 영원히 줄인다.
            raise ValueError("종결된 의도에 예약이 남아 있다")
        if self.requires_approval and self.purpose is not IntentPurpose.ENTRY:
            raise ValueError("승인은 진입에만 건다(위험을 줄이는 주문은 기다리지 않는다)")
        return self

    def claimable(self, now: datetime) -> bool:
        """전송을 위해 청구할 수 있는가: APPROVED이고 아직 유효한가."""
        return self.state is IntentState.APPROVED and self.valid_until > now


class IntentPatch(Value):
    """의도 CAS와 함께 바꿀 필드. **설정한 필드만**(`model_fields_set`) 갱신한다."""

    result: IntentResult | None = None
    state_reason: str | None = None
    qty: Qty | None = None
    price_policy: PricePolicy | None = None
    reserved_cash_krw: KrwNonNeg | None = None
    reserved_qty: Qty | None = None
    requires_approval: bool | None = None
    valid_until: UtcDateTime | None = None


class IntentFilter(Value):
    """의도 선택 조건. 비어 있는 조건은 "전부"다. 조건들은 AND로 묶인다."""

    purposes: tuple[IntentPurpose, ...] | None = None
    sources: tuple[IntentSource, ...] | None = None
    states: tuple[IntentState, ...] | None = None
    symbol: Symbol | None = None
    run_id: str | None = None
    trade_date: date | None = None


class ReservedTotals(Value):
    """열린 의도가 쥐고 있는 예약의 합과, 계좌 스냅샷이 아직 모르는 매수 지출.

    두 현금 값은 겹치지 않는다: 의도가 종결되면 예약은 0이 되고, 그때부터 같은 매수를
    `spent_cash_krw`로 센다. 한 번의 조회가 둘을 같은 시점에서 읽으므로 그 사이에 빠지는 돈이 없다.
    """

    cash_krw: KrwNonNeg = 0  # 열린 매수 의도의 예약 합
    # 기준 시각 뒤에 접수돼 이미 종결된 매수 주문의 체결 금액 + 수수료. 기준 시각을 안 주면 0
    spent_cash_krw: KrwNonNeg = 0
    qty_by_symbol: dict[Symbol, QtyPos] = Field(default_factory=dict)


# --------------------------------------------------------------------------- 리스크


class RuleResult(Value):
    """규칙 하나의 평가 결과. 관측값과 한도는 사람이 읽는 문자열이다(단위 포함)."""

    rule_id: NonEmptyStr  # B00.., S01.., P1..
    outcome: RuleOutcome
    observed: ShortText | None = None
    limit: ShortText | None = None
    note_ko: ShortText | None = None


class RiskVerdict(Value):
    """리스크 판정. 게이트(GATE)와 전송 직전(PRESUBMIT) 두 단계가 같은 모양을 쓴다."""

    intent_id: NonEmptyStr
    stage: RiskStage
    decision: RiskDecision
    reason_code: str | None = None  # 거절·축소를 결정한 규칙 id
    rules: tuple[RuleResult, ...] = ()
    qty: Qty = 0
    price_policy: PricePolicy | None = None
    size_binding: SizeConstraint | None = None  # 수량을 실제로 묶은 제약
    requires_approval: bool = False
    stop_loss_pct: Ratio | None = None  # 조임 뒤의 값
    take_profit_pct: Ratio | None = None
    cost_pct: Ratio | None = None  # 왕복 비용 추정
    est_cost_krw: KrwNonNeg | None = None  # 예상 주문 금액
    halt_reason: StateReason | None = None  # 계좌 수준 한도 위반: 호출자가 거래를 멈춰야 한다
    evaluated_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.decision is RiskDecision.REJECT:
            if self.reason_code is None:
                raise ValueError("거절에는 사유 코드가 있어야 한다")
        elif self.stage is RiskStage.GATE and (self.qty <= 0 or self.price_policy is None):
            raise ValueError("게이트를 통과한 판정은 수량과 가격 정책을 정해야 한다")
        return self

    @property
    def approved(self) -> bool:
        return self.decision is not RiskDecision.REJECT


class ProposeResult(Value):
    """`IntentSink.propose`가 초안마다 돌려주는 결과."""

    intent_id: NonEmptyStr
    state: IntentState
    created: bool  # False면 이미 있던 의도이며 state는 현재 상태다
    reason_code: str | None = None


# --------------------------------------------------------------------------- 주문


class Order(Value):
    """원장의 주문 행. 의도 하나에 주문 사슬(seq 1, 2, …)이 달린다."""

    id: int = Field(default=0, ge=0)  # 0 = 아직 삽입 전
    client_key: NonEmptyStr  # `{intent_id}:{seq}`. 우리 쪽 유일 키(브로커로 보내지 않는다)
    intent_id: NonEmptyStr
    seq: int = Field(ge=1)
    replaces_order_id: int | None = None  # 재호가가 대체한 이전 주문
    trade_date: date
    symbol: Symbol
    side: Side
    order_type: OrderType
    qty: QtyPos
    limit_price: Price | None = None
    purpose: IntentPurpose
    state: OrderState
    state_reason: str | None = None  # OrderReason 값
    reject_code: str | None = None  # 브로커 거절 코드
    attribution: OrderAttribution | None = None  # 브로커 주문과의 연결이 얼마나 확실한가
    needs_operator: bool = False
    broker_order_no: str | None = None  # 불투명 문자열. 거래일 안에서만 유일하다
    hint_order_no: str | None = None  # UNKNOWN 해소용 힌트(확정 전)
    filled_qty: Qty = 0
    filled_amount_krw: KrwNonNeg = 0
    canceled_qty: Qty = 0
    fee_krw: KrwNonNeg = 0
    tax_krw: KrwNonNeg = 0
    fee_tax_source: FeeTaxSource = FeeTaxSource.MISSING
    not_sent_resends: int = Field(default=0, ge=0, le=1)
    reauth_resend_used: bool = False
    reprice_count: int = Field(default=0, ge=0)
    created_at: UtcDateTime
    sent_at: UtcDateTime | None = None  # 선기록 2의 시각(UNKNOWN 해소의 시간 창 기준)
    acked_at: UtcDateTime | None = None
    closed_at: UtcDateTime | None = None
    updated_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_side(self.purpose, self.side)
        if self.client_key != make_client_key(self.intent_id, self.seq):
            raise ValueError("client_key는 `{intent_id}:{seq}`여야 한다")
        if (self.order_type is OrderType.LIMIT) != (self.limit_price is not None):
            raise ValueError("지정가에는 가격이 있고 시장가에는 없어야 한다")
        if self.side is Side.BUY and self.order_type is OrderType.MARKET:
            raise ValueError("매수는 시장가로 내지 않는다")
        if self.filled_qty + self.canceled_qty > self.qty:
            raise ValueError("체결 + 취소 수량이 주문 수량을 넘는다")
        if self.state is OrderState.FILLED and self.filled_qty != self.qty:
            raise ValueError("FILLED면 체결 수량이 주문 수량과 같아야 한다")
        if self.state is OrderState.CANCELED and self.filled_qty + self.canceled_qty != self.qty:
            raise ValueError("CANCELED면 취소 수량 = 주문 수량 − 체결 수량이어야 한다")
        if self.state is OrderState.PENDING_SUBMIT and (
            self.broker_order_no is not None or self.filled_qty
        ):
            raise ValueError("전송 전 주문에 브로커 번호나 체결이 있을 수 없다")
        if self.filled_qty == 0 and self.filled_amount_krw != 0:
            raise ValueError("체결 수량이 0이면 체결 금액도 0이어야 한다")
        return self

    @property
    def remaining_qty(self) -> int:
        return self.qty - self.filled_qty - self.canceled_qty


class OrderPatch(Value):
    """주문 CAS와 함께 바꿀 필드. **설정한 필드만**(`model_fields_set`) 갱신한다."""

    state_reason: str | None = None
    reject_code: str | None = None
    attribution: OrderAttribution | None = None
    needs_operator: bool | None = None
    broker_order_no: str | None = None
    hint_order_no: str | None = None
    filled_qty: Qty | None = None
    filled_amount_krw: KrwNonNeg | None = None
    canceled_qty: Qty | None = None
    fee_krw: KrwNonNeg | None = None
    tax_krw: KrwNonNeg | None = None
    fee_tax_source: FeeTaxSource | None = None
    not_sent_resends: int | None = Field(default=None, ge=0, le=1)
    reauth_resend_used: bool | None = None
    reprice_count: int | None = Field(default=None, ge=0)
    sent_at: UtcDateTime | None = None
    acked_at: UtcDateTime | None = None
    closed_at: UtcDateTime | None = None


class OrderFilter(Value):
    """주문 선택 조건(일괄 취소·목록). 조건들은 AND로 묶인다."""

    symbol: Symbol | None = None
    side: Side | None = None
    purposes: tuple[IntentPurpose, ...] | None = None
    states: tuple[OrderState, ...] | None = None
    intent_id: str | None = None
    trade_date: date | None = None
    needs_operator: bool | None = None


class OrderAction(Value):
    """주문에 대한 취소 시도 한 번. 전송 전에 먼저 기록한다(취소 선기록)."""

    id: int = Field(default=0, ge=0)
    order_id: int = Field(gt=0)
    action: OrderActionKind = OrderActionKind.CANCEL
    # 주문 안의 일련번호(미전송 시도 포함). 재시도 상한은 실행 서비스가 전송된 시도만 세어 정한다
    attempt: int = Field(ge=1)
    reason: CancelReason
    state: OrderActionState
    broker_order_no: str | None = None  # 취소 접수 번호
    result_code: str | None = None
    created_at: UtcDateTime
    sent_at: UtcDateTime | None = None
    closed_at: UtcDateTime | None = None


class OrderActionPatch(Value):
    """취소 시도 CAS와 함께 바꿀 필드. 설정한 필드만 갱신한다."""

    broker_order_no: str | None = None
    result_code: str | None = None
    sent_at: UtcDateTime | None = None
    closed_at: UtcDateTime | None = None


class Fill(Value):
    """체결 행. 식별은 **누적 수량**(`cum_qty_after`)으로 한다 — 건별 수량을 더하지 않는다.

    `EXEC`는 수량 증가분, `ADJ`는 종결 뒤 금액(수수료·세금·평균가) 보정이며 주문당 하나다.
    """

    id: int = Field(default=0, ge=0)
    order_id: int = Field(gt=0)
    kind: FillKind
    cum_qty_after: Qty
    qty: Qty
    price: Price | None = None  # 이 행의 평균 체결가(원, 반올림). 금액은 amount_krw가 기준이다
    amount_krw: Krw  # EXEC: 체결 금액(≥ 0). ADJ: 체결 금액 보정분(부호 있음)
    broker_exec_no: str | None = None
    source: FillSource
    price_estimated: bool = False  # 가격을 직접 받지 못해 추정했는가
    fee_krw: Krw = 0  # ADJ에서는 보정분(부호 있음)
    tax_krw: Krw = 0
    fee_tax_source: FeeTaxSource = FeeTaxSource.ESTIMATED
    realized_pnl_krw: Krw | None = None  # 매도 체결에서만
    executed_at: UtcDateTime
    recorded_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.kind is FillKind.EXEC:
            if self.qty <= 0 or self.price is None:
                raise ValueError("EXEC 체결은 수량과 가격이 있어야 한다")
            if self.cum_qty_after < self.qty:
                raise ValueError("누적 수량이 이번 증가분보다 작다")
            if self.amount_krw < 0 or self.fee_krw < 0 or self.tax_krw < 0:
                raise ValueError("EXEC 체결의 금액·수수료·세금은 음수일 수 없다")
        elif self.qty != 0:
            raise ValueError("ADJ 행의 수량은 0이다")
        return self


class CancelAllOutcome(Value):
    """일괄 취소의 결과. 기한 안에 확인되지 못한 것은 `pending`으로 남는다."""

    requested: int = Field(ge=0)
    confirmed: int = Field(ge=0)
    pending: int = Field(default=0, ge=0)
    order_ids: tuple[int, ...] = ()


class RecoveryReport(Value):
    """시작 시 주문 복구의 결과(7.7.2절). `clean`이 거짓이면 거래 상태가 그 사유를 지닌다."""

    not_sent: int = Field(default=0, ge=0)  # 전송 전이었음이 증명돼 닫은 주문
    marked_unknown: int = Field(default=0, ge=0)  # 전송 중이던 주문 → UNKNOWN
    unknown_left: int = Field(default=0, ge=0)  # 아직 해소되지 않은 UNKNOWN
    expired: int = Field(default=0, ge=0)  # 전날 주문
    cancels_resumed: int = Field(default=0, ge=0)
    clean: bool = True


# --------------------------------------------------------------------------- 브로커 요청·응답


class OrderRequest(Value):
    """`BrokerPort.place_order`의 요청. `client_key`는 로그 연결용이며 브로커로 가지 않는다."""

    client_key: NonEmptyStr
    symbol: Symbol
    side: Side
    qty: QtyPos
    order_type: OrderType
    limit_price: Price | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.order_type is OrderType.LIMIT) != (self.limit_price is not None):
            raise ValueError("지정가에는 가격이 있고 시장가에는 없어야 한다")
        if self.side is Side.BUY and self.order_type is OrderType.MARKET:
            raise ValueError("매수는 시장가로 내지 않는다")
        return self


class CancelRequest(Value):
    """`BrokerPort.cancel_order`의 요청. `qty=None`은 남은 수량 전부."""

    client_key: NonEmptyStr
    symbol: Symbol
    orig_broker_order_no: NonEmptyStr
    qty: QtyPos | None = None


class OrderAck(Value):
    """주문 접수 응답. 주문번호는 불투명 문자열이다(정수 변환·길이 검사 금지)."""

    broker_order_no: NonEmptyStr
    accepted_at: UtcDateTime
    raw_action_text: str | None = None  # 브로커의 응답 문구(기록용, 분기 금지)
    call: BrokerCallLog | None = None  # 이 시도의 호출 기록. 결과 트랜잭션에 함께 쓴다


class CancelAck(Value):
    broker_order_no: NonEmptyStr  # 취소 접수 번호
    orig_order_no: str | None = None
    canceled_qty: Qty | None = None
    call: BrokerCallLog | None = None  # 이 시도의 호출 기록. 결과 트랜잭션에 함께 쓴다


class BrokerOrder(Value):
    """브로커가 말하는 주문 한 건(미체결 조회·주문 내역)."""

    broker_order_no: NonEmptyStr
    orig_order_no: str | None = None
    symbol: Symbol
    side: Side | None = None  # 방향 표기를 해석하지 못하면 None(채택 후보에서 제외)
    qty: Qty
    price: Price | None = None  # 시장가면 None
    remaining_qty: Qty
    filled_qty: Qty
    filled_amount_krw: KrwNonNeg | None = None
    is_cancel_or_modify: bool = False  # 취소·정정 주문 자체의 행인가
    order_time: UtcDateTime | None = None


class BrokerFill(Value):
    """브로커가 말하는 주문별 **누적** 체결(당일 체결 조회)."""

    broker_order_no: NonEmptyStr
    exec_no: str | None = None
    symbol: Symbol
    side: Side | None = None
    order_qty: Qty | None = None
    cum_filled_qty: Qty
    avg_price: Ratio | None = None
    filled_amount_krw: KrwNonNeg | None = None
    fee_krw: KrwNonNeg | None = None
    tax_krw: KrwNonNeg | None = None
    last_exec_at: UtcDateTime | None = None


class OpenOrdersSnapshot(Value):
    """한 번의 **완전한** 미체결 조회(모든 페이지 성공). `UNKNOWN` 해소의 유효한 관찰 단위다."""

    orders: tuple[BrokerOrder, ...]
    symbol: Symbol | None = None  # 조회 범위. None = 전 종목
    fetch_started_at: UtcDateTime  # 조회를 시작한 우리 시각(이후 접수된 주문은 없을 수 있다)
    server_time: UtcDateTime | None = None  # 마지막 응답의 서버 시각. 부재 증명의 기준


class FillsSnapshot(Value):
    """한 번의 **완전한** 당일 체결 조회(주문별 누적)."""

    fills: tuple[BrokerFill, ...]
    symbol: Symbol | None = None
    fetch_started_at: UtcDateTime
    server_time: UtcDateTime | None = None


class OrderEvent(Value):
    """실시간 주문·체결 신호. 체결 식별은 `cum_filled_qty`(= 주문 수량 − 미체결)로 한다."""

    broker_order_no: NonEmptyStr
    orig_order_no: str | None = None
    symbol: Symbol
    kind: OrderEventKind
    side: Side | None = None
    order_qty: Qty | None = None
    order_price: Price | None = None
    remaining_qty: Qty | None = None
    exec_no: str | None = None
    exec_price: Price | None = None
    exec_qty_hint: Qty | None = None  # 건별 체결량으로 보이는 값. 교차 확인용이며 더하지 않는다
    reject_reason: ShortText | None = None
    status_text: ShortText | None = None  # 브로커 상태 문구(기록용, 분기 금지)
    fee_krw_hint: KrwNonNeg | None = None
    tax_krw_hint: KrwNonNeg | None = None
    event_at: UtcDateTime | None = None
    received_at: UtcDateTime

    @property
    def cum_filled_qty(self) -> int | None:
        """누적 체결 수량. 주문 수량과 미체결 수량을 둘 다 알 때만."""
        if self.order_qty is None or self.remaining_qty is None:
            return None
        if self.remaining_qty > self.order_qty:
            return None
        return self.order_qty - self.remaining_qty


# --------------------------------------------------------------------------- 리스크 입력


class RiskCounters(Value):
    """원장에서 계산한 카운터(`risk/counters.py`). 메모리 상태가 아니라 매번 원장에서 만든다."""

    # 오늘 받아들여진 진입 의도 수(전송된 것 + 아직 열려 있는 것 + `SHADOWED`)
    entries_today: int = Field(default=0, ge=0)
    entry_orders_today: int = Field(default=0, ge=0)  # 오늘의 진입 주문 수(재전송·재호가 포함)
    entries_in_run: int = Field(default=0, ge=0)  # 이 실행(사이클)에서 이미 낸 진입 수
    consecutive_losses: int = Field(default=0, ge=0)  # 오늘 연속 손실 왕복 수
    day_start_equity_krw: Krw | None = None
    day_pnl_krw: Krw = 0  # 실현 + 평가
    peak_equity_krw: Krw | None = None  # 낙폭 계산의 고점
    turnover_today_krw: KrwNonNeg = 0
    roundtrips_today: dict[Symbol, int] = Field(default_factory=dict)
    last_exit_at: dict[Symbol, UtcDateTime] = Field(default_factory=dict)
    stopped_out_today: tuple[Symbol, ...] = ()  # 오늘 손절로 나온 종목(당일 재진입 금지)


class SymbolView(Value):
    """한 종목에 대해 리스크 규칙이 보는 모든 것. 없는 값은 None이고 규칙이 보수적으로 다룬다."""

    symbol: Symbol
    in_universe: bool = False
    instrument: Instrument | None = None
    quote: Quote | None = None
    book: BookTop | None = None
    status: SymbolStatus | None = None
    adv20_krw: KrwNonNeg | None = None
    atr_pct: Ratio | None = None
    cost: CostEstimate | None = None
    position: Position | None = None
    plan: PositionPlan | None = None
    sellable_qty: Qty = 0  # funds.py가 계산한 값(살아 있는 매도 주문의 잔량을 뺀 것)
    blocks: tuple[SymbolBlock, ...] = ()  # 활성 차단만
    live_order: "Order | None" = None  # 그 종목의 살아 있는 주문(종목당 최대 하나)
    open_intent_ids: tuple[str, ...] = ()


class RiskView(Value):
    """리스크 판정의 입력 전체. `RiskPort.build_view`가 만들고 `evaluate`·`presubmit`은 이것만 본다.

    판정 함수가 순수하도록 I/O로 얻는 값을 모두 여기에 담는다. 같은 view와 같은 설정이면
    같은 판정이 나와야 한다(재현 가능한 기록).
    """

    as_of: UtcDateTime
    trade_date: date
    trading: TradingStateRecord
    phase: SessionPhase
    session: SessionInstants | None = None  # 휴장일이면 None
    open_confirmed: bool = False
    account_age_s: int | None = Field(default=None, ge=0)  # 스냅샷이 없으면 None
    equity_krw: Krw = 0
    available_cash_krw: KrwNonNeg = 0  # funds.py의 가용 현금(예약·완충 반영)
    # 0에서 자르기 전의 값(음수일 수 있다). P7은 여기에 자기 의도의 예약을 되돌려 더한다
    cash_headroom_krw: Krw = 0
    exposure_krw: KrwNonNeg = 0  # 보유 평가액 합
    reserved_cash_krw: KrwNonNeg = 0  # 열린 매수 의도의 예약 합
    unsettled_debt_krw: KrwNonNeg = 0
    open_positions: int = Field(default=0, ge=0)
    open_entry_intents: int = Field(default=0, ge=0)
    unknown_orders: int = Field(default=0, ge=0)
    blocking_diffs: int = Field(default=0, ge=0)
    stream_live: bool = False
    system_ok: bool = True  # 시계 오차·디스크 감시 결과
    regime: MarketView | None = None  # 코드가 계산한 국면
    canary_active: bool = False
    run_id: str | None = None
    run_entries_allowed: bool | None = None  # 그 실행의 게이트 결과(실행이 없으면 None)
    counters: RiskCounters = Field(default_factory=RiskCounters)
    symbols: dict[Symbol, SymbolView] = Field(default_factory=dict)

    def symbol(self, symbol: str) -> SymbolView:
        """종목 view. 준비되지 않은 종목이면 빈 view(규칙이 데이터 없음으로 거절한다)."""
        found = self.symbols.get(symbol)
        return found if found is not None else SymbolView(symbol=symbol)

"""상태 기계의 전이표(8절)와 거래 상태 허용 행렬(3.4절). 전부 순수 데이터와 순수 함수다.

쓰는 법: 서비스는 원장을 건드리기 **전에** `apply(table, state, trigger)`로 전이가 정당한지
확인하고, 그다음 저장소의 CAS(`WHERE state = ?`)로 경쟁을 가른다. 저장소는 판단하지 않는다.
표에 없는 조합은 전부 `IllegalTransition`이다(닫힌 실패).

표의 키는 `(현재 상태 | None, 트리거)`, 값은 다음 상태다. `None`은 "아직 행이 없음"이다.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NamedTuple

from kiwoom_agent.core.enums import (
    ApprovalStatus,
    ApprovalTrigger,
    CycleMode,
    IntentPurpose,
    IntentResult,
    IntentState,
    IntentTrigger,
    OrderActionState,
    OrderActionTrigger,
    OrderReason,
    OrderState,
    OrderTrigger,
    PlanState,
    PlanTrigger,
    RunStatus,
    RunTrigger,
    StateReason,
    TradingState,
    TradingTrigger,
    WsState,
    WsTrigger,
)
from kiwoom_agent.core.errors import IllegalTransition

__all__ = [
    "APPROVAL_TRANSITIONS",
    "CANCELABLE_ORDER_STATES",
    "HALT_REASONS",
    "INTENT_TRANSITIONS",
    "KILL_REASONS",
    "LATE_ADOPT_TRIGGERS",
    "LIVE_ORDER_STATES",
    "OPEN_INTENT_STATES",
    "ORDER_ACTION_TRANSITIONS",
    "ORDER_TRANSITIONS",
    "PAUSE_REASONS",
    "PLAN_TRANSITIONS",
    "REASON_RULES",
    "RUN_TRANSITIONS",
    "TERMINAL_ACTION_STATES",
    "TERMINAL_INTENT_STATES",
    "TERMINAL_ORDER_STATES",
    "TERMINAL_RUN_STATUSES",
    "TRADING_PERMISSIONS",
    "TRADING_TRANSITIONS",
    "UNCLAIMED_INTENT_STATES",
    "WS_TRANSITIONS",
    "AutoRelease",
    "IllegalTransition",
    "ReasonRule",
    "TradingChange",
    "TradingPermission",
    "allowed_triggers",
    "apply",
    "apply_order",
    "auto_release_kind",
    "can",
    "cycle_mode",
    "intent_result",
    "is_terminal",
    "permits",
    "permits_cancel",
    "plan_trading_change",
    "targets",
    "triggers",
]

# --------------------------------------------------------------------------- 의도 (8.1절)

_I = IntentState
_IT = IntentTrigger

INTENT_TRANSITIONS: Final[Mapping[tuple[IntentState | None, IntentTrigger], IntentState]] = (
    MappingProxyType(
        {
            (None, _IT.PROPOSE_REJECTED): _I.RISK_REJECTED,
            (None, _IT.PROPOSE_SHADOWED): _I.SHADOWED,
            (None, _IT.PROPOSE_NEEDS_APPROVAL): _I.AWAITING_APPROVAL,
            (None, _IT.PROPOSE_APPROVED): _I.APPROVED,
            (_I.AWAITING_APPROVAL, _IT.APPROVE): _I.APPROVED,
            (_I.AWAITING_APPROVAL, _IT.DENY): _I.DENIED,
            (_I.AWAITING_APPROVAL, _IT.EXPIRE): _I.EXPIRED,
            (_I.AWAITING_APPROVAL, _IT.CANCEL): _I.CANCELED,
            (_I.APPROVED, _IT.CLAIM): _I.SUBMITTING,
            (_I.APPROVED, _IT.PRESUBMIT_REJECT): _I.RISK_REJECTED,
            (_I.APPROVED, _IT.EXPIRE): _I.EXPIRED,
            (_I.APPROVED, _IT.CANCEL): _I.CANCELED,
            # SUBMITTING은 주문 사슬의 마지막 주문이 종결될 때만 끝난다(UNKNOWN 동안에도 유지).
            (_I.SUBMITTING, _IT.COMPLETE): _I.DONE,
        }
    )
)

TERMINAL_INTENT_STATES: Final = frozenset(
    {_I.RISK_REJECTED, _I.DENIED, _I.EXPIRED, _I.CANCELED, _I.SHADOWED, _I.DONE}
)
# 예약(현금·수량)을 쥐고 있는 상태. 종결과 같은 트랜잭션에서 예약을 푼다.
OPEN_INTENT_STATES: Final = frozenset({_I.AWAITING_APPROVAL, _I.APPROVED, _I.SUBMITTING})
# 아직 청구되지 않아 취소할 수 있는 상태.
UNCLAIMED_INTENT_STATES: Final = frozenset({_I.AWAITING_APPROVAL, _I.APPROVED})

# --------------------------------------------------------------------------- 주문 (8.2절)

_O = OrderState
_OT = OrderTrigger

ORDER_TRANSITIONS: Final[Mapping[tuple[OrderState | None, OrderTrigger], OrderState]] = (
    MappingProxyType(
        {
            (None, _OT.CREATE): _O.PENDING_SUBMIT,
            (_O.PENDING_SUBMIT, _OT.SEND): _O.SUBMITTING,
            (_O.PENDING_SUBMIT, _OT.ABORT_BEFORE_SEND): _O.NOT_SENT,
            (_O.SUBMITTING, _OT.ACK): _O.SUBMITTED,
            (_O.SUBMITTING, _OT.REJECT): _O.REJECTED,
            (_O.SUBMITTING, _OT.REQUEUE): _O.PENDING_SUBMIT,
            (_O.SUBMITTING, _OT.GIVE_UP): _O.NOT_SENT,
            (_O.SUBMITTING, _OT.LOSE_TRACK): _O.UNKNOWN,
            (_O.SUBMITTED, _OT.PARTIAL_FILL): _O.PARTIALLY_FILLED,
            (_O.SUBMITTED, _OT.FILL): _O.FILLED,
            (_O.SUBMITTED, _OT.REQUEST_CANCEL): _O.CANCEL_PENDING,
            (_O.SUBMITTED, _OT.BROKER_CANCELED): _O.CANCELED,
            (_O.SUBMITTED, _OT.EXPIRE): _O.EXPIRED,
            (_O.PARTIALLY_FILLED, _OT.PARTIAL_FILL): _O.PARTIALLY_FILLED,
            (_O.PARTIALLY_FILLED, _OT.FILL): _O.FILLED,
            (_O.PARTIALLY_FILLED, _OT.REQUEST_CANCEL): _O.CANCEL_PENDING,
            (_O.PARTIALLY_FILLED, _OT.BROKER_CANCELED): _O.CANCELED,
            (_O.PARTIALLY_FILLED, _OT.EXPIRE): _O.EXPIRED,
            (_O.CANCEL_PENDING, _OT.PARTIAL_FILL): _O.CANCEL_PENDING,
            (_O.CANCEL_PENDING, _OT.FILL): _O.FILLED,
            (_O.CANCEL_PENDING, _OT.CANCEL_CONFIRMED): _O.CANCELED,
            (_O.CANCEL_PENDING, _OT.CANCEL_FAILED_OPEN): _O.SUBMITTED,
            (_O.CANCEL_PENDING, _OT.CANCEL_FAILED_PARTIAL): _O.PARTIALLY_FILLED,
            (_O.UNKNOWN, _OT.ADOPT_SUBMITTED): _O.SUBMITTED,
            (_O.UNKNOWN, _OT.ADOPT_PARTIAL): _O.PARTIALLY_FILLED,
            (_O.UNKNOWN, _OT.ADOPT_FILLED): _O.FILLED,
            (_O.UNKNOWN, _OT.ADOPT_CANCELED): _O.CANCELED,
            (_O.UNKNOWN, _OT.DECLARE_ABSENT): _O.NOT_SENT,
            # 종결 상태를 벗어나는 유일한 전이: 부재 증명으로 닫았는데 나중에 브로커에서 발견됨.
            # `apply_order`가 state_reason == absent_proven을 추가로 요구한다.
            (_O.NOT_SENT, _OT.LATE_ADOPT_SUBMITTED): _O.SUBMITTED,
            (_O.NOT_SENT, _OT.LATE_ADOPT_PARTIAL): _O.PARTIALLY_FILLED,
            (_O.NOT_SENT, _OT.LATE_ADOPT_FILLED): _O.FILLED,
            (_O.NOT_SENT, _OT.LATE_ADOPT_CANCELED): _O.CANCELED,
        }
    )
)

# 살아 있는 주문: 종목당 하나만 허용되는 부분 유일 인덱스의 조건과 같다.
LIVE_ORDER_STATES: Final = frozenset(
    {
        _O.PENDING_SUBMIT,
        _O.SUBMITTING,
        _O.SUBMITTED,
        _O.PARTIALLY_FILLED,
        _O.CANCEL_PENDING,
        _O.UNKNOWN,
    }
)
TERMINAL_ORDER_STATES: Final = frozenset(
    {_O.FILLED, _O.CANCELED, _O.REJECTED, _O.EXPIRED, _O.NOT_SENT}
)
# 브로커에 접수된 것이 확실해 취소를 요청할 수 있는 상태.
CANCELABLE_ORDER_STATES: Final = frozenset({_O.SUBMITTED, _O.PARTIALLY_FILLED})
LATE_ADOPT_TRIGGERS: Final = frozenset(
    {
        _OT.LATE_ADOPT_SUBMITTED,
        _OT.LATE_ADOPT_PARTIAL,
        _OT.LATE_ADOPT_FILLED,
        _OT.LATE_ADOPT_CANCELED,
    }
)

# --------------------------------------------------------------------------- 취소 시도

_A = OrderActionState
_AT = OrderActionTrigger

ORDER_ACTION_TRANSITIONS: Final[
    Mapping[tuple[OrderActionState | None, OrderActionTrigger], OrderActionState]
] = MappingProxyType(
    {
        (None, _AT.CREATE): _A.PENDING,
        (_A.PENDING, _AT.SEND): _A.SENDING,
        (_A.PENDING, _AT.NOT_SENT): _A.NOT_SENT,
        (_A.PENDING, _AT.MOOT): _A.MOOT,
        (_A.SENDING, _AT.ACK): _A.ACKED,
        (_A.SENDING, _AT.REJECT): _A.REJECTED,
        (_A.SENDING, _AT.NOT_SENT): _A.NOT_SENT,
        (_A.SENDING, _AT.LOSE_TRACK): _A.UNKNOWN,
        (_A.ACKED, _AT.CONFIRM): _A.CONFIRMED,
        (_A.ACKED, _AT.MOOT): _A.MOOT,
        (_A.UNKNOWN, _AT.CONFIRM): _A.CONFIRMED,
        (_A.UNKNOWN, _AT.MOOT): _A.MOOT,
        (_A.UNKNOWN, _AT.REJECT): _A.REJECTED,
        (_A.UNKNOWN, _AT.NOT_SENT): _A.NOT_SENT,
    }
)

TERMINAL_ACTION_STATES: Final = frozenset({_A.REJECTED, _A.NOT_SENT, _A.CONFIRMED, _A.MOOT})

# --------------------------------------------------------------------------- 승인 (8.5절)

_AP = ApprovalStatus
_APT = ApprovalTrigger

APPROVAL_TRANSITIONS: Final[
    Mapping[tuple[ApprovalStatus | None, ApprovalTrigger], ApprovalStatus]
] = MappingProxyType(
    {
        (None, _APT.REQUEST): _AP.PENDING,
        (_AP.PENDING, _APT.APPROVE): _AP.APPROVED,
        (_AP.PENDING, _APT.DENY): _AP.DENIED,
        (_AP.PENDING, _APT.EXPIRE): _AP.EXPIRED,
        (_AP.PENDING, _APT.CANCEL): _AP.CANCELED,
    }
)

# --------------------------------------------------------------------------- 실행·보호 계획 (8.6절)

_R = RunStatus
_RT = RunTrigger

RUN_TRANSITIONS: Final[Mapping[tuple[RunStatus | None, RunTrigger], RunStatus]] = MappingProxyType(
    {
        (None, _RT.BEGIN): _R.RUNNING,
        (_R.RUNNING, _RT.SKIP): _R.SKIPPED,
        (_R.RUNNING, _RT.WAIT_APPROVAL): _R.WAITING_APPROVAL,
        (_R.RUNNING, _RT.FINISH): _R.DONE,
        (_R.RUNNING, _RT.FAIL): _R.FAILED,
        (_R.RUNNING, _RT.ABANDON): _R.ABANDONED,
        (_R.WAITING_APPROVAL, _RT.WAKE): _R.RUNNING,
        (_R.WAITING_APPROVAL, _RT.ABANDON): _R.ABANDONED,
    }
)

TERMINAL_RUN_STATUSES: Final = frozenset({_R.DONE, _R.FAILED, _R.SKIPPED, _R.ABANDONED})

_P = PlanState
_PT = PlanTrigger

PLAN_TRANSITIONS: Final[Mapping[tuple[PlanState | None, PlanTrigger], PlanState]] = (
    MappingProxyType(
        {
            (None, _PT.OPEN): _P.ACTIVE,
            (_P.ACTIVE, _PT.UPDATE_LEVELS): _P.ACTIVE,
            (_P.ACTIVE, _PT.TRIGGER_EXIT): _P.EXITING,
            (_P.ACTIVE, _PT.CLOSE): _P.CLOSED,
            (_P.EXITING, _PT.REARM): _P.ACTIVE,
            (_P.EXITING, _PT.CLOSE): _P.CLOSED,
        }
    )
)

# --------------------------------------------------------------------------- 실시간 연결 (8.4절)

_W = WsState
_WT = WsTrigger

WS_TRANSITIONS: Final[Mapping[tuple[WsState | None, WsTrigger], WsState]] = MappingProxyType(
    {
        (_W.DISCONNECTED, _WT.START): _W.CONNECTING,
        (_W.CONNECTING, _WT.CONNECTED): _W.LOGGING_IN,
        (_W.CONNECTING, _WT.FAIL): _W.BACKOFF,
        (_W.LOGGING_IN, _WT.LOGGED_IN): _W.REGISTERING,
        (_W.LOGGING_IN, _WT.FAIL): _W.BACKOFF,
        (_W.REGISTERING, _WT.REGISTERED): _W.LIVE,
        (_W.REGISTERING, _WT.FAIL): _W.BACKOFF,
        (_W.LIVE, _WT.REFRESH): _W.LIVE,
        (_W.LIVE, _WT.FAIL): _W.BACKOFF,
        (_W.BACKOFF, _WT.RETRY): _W.CONNECTING,
        (_W.BACKOFF, _WT.SUSPEND): _W.SUSPENDED,
        (_W.SUSPENDED, _WT.RETRY): _W.CONNECTING,
        # stop()은 어느 상태에서든 CLOSED로 간다. CLOSED는 종결이다.
        **{(state, _WT.STOP): _W.CLOSED for state in WsState if state is not _W.CLOSED},
    }
)

# --------------------------------------------------------------------------- 일반 함수


def apply[S: StrEnum, T: StrEnum](
    table: Mapping[tuple[S | None, T], S], state: S | None, trigger: T
) -> S:
    """전이가 표에 있으면 다음 상태를, 없으면 `IllegalTransition`을 낸다."""
    try:
        return table[(state, trigger)]
    except KeyError:
        machine = type(trigger).__name__.removesuffix("Trigger")
        raise IllegalTransition(
            machine, None if state is None else state.value, trigger.value
        ) from None


def can[S: StrEnum, T: StrEnum](
    table: Mapping[tuple[S | None, T], S], state: S | None, trigger: T
) -> bool:
    return (state, trigger) in table


def targets[S: StrEnum, T: StrEnum](
    table: Mapping[tuple[S | None, T], S], state: S | None
) -> frozenset[S]:
    """그 상태에서 갈 수 있는 다음 상태의 집합(자기 자신 포함 가능)."""
    return frozenset(to for (src, _), to in table.items() if src == state)


def triggers[S: StrEnum, T: StrEnum](
    table: Mapping[tuple[S | None, T], S], state: S | None
) -> frozenset[T]:
    return frozenset(trigger for (src, trigger) in table if src == state)


def is_terminal[S: StrEnum, T: StrEnum](table: Mapping[tuple[S | None, T], S], state: S) -> bool:
    """나가는 전이가 하나도 없는 상태인가."""
    return not any(src == state for (src, _) in table)


def apply_order(
    state: OrderState | None, trigger: OrderTrigger, *, state_reason: str | None = None
) -> OrderState:
    """주문 전이 검사. 늦은 채택은 `absent_proven`으로 닫힌 NOT_SENT에서만 허용한다."""
    if trigger in LATE_ADOPT_TRIGGERS and state_reason != OrderReason.ABSENT_PROVEN:
        raise IllegalTransition("Order", None if state is None else state.value, trigger.value)
    return apply(ORDER_TRANSITIONS, state, trigger)


def intent_result(*, qty: int, filled_qty: int, last_order_state: OrderState) -> IntentResult:
    """사슬의 마지막 주문이 종결됐을 때 의도의 결과(8.1절). 체결 수량은 사슬 전체의 합이다."""
    if last_order_state not in TERMINAL_ORDER_STATES:
        raise ValueError("마지막 주문이 종결되지 않았다")
    if qty <= 0 or filled_qty < 0 or filled_qty > qty:
        raise ValueError("수량이 올바르지 않다")
    if filled_qty == qty:
        return IntentResult.FILLED
    if filled_qty > 0:
        return IntentResult.PARTIALLY_FILLED
    if last_order_state is OrderState.REJECTED:
        return IntentResult.BROKER_REJECTED
    if last_order_state is OrderState.NOT_SENT:
        return IntentResult.NOT_SENT
    if last_order_state is OrderState.FILLED:
        raise ValueError("체결 수량 0인 FILLED 주문은 있을 수 없다")
    return IntentResult.UNFILLED


# --------------------------------------------------------------------------- 거래 상태 (3.4·8.3절)


class TradingPermission(NamedTuple):
    """한 거래 상태에서 허용되는 일. 사유별 추가 차단은 `REASON_RULES`가 덧씌운다."""

    purposes: frozenset[IntentPurpose]
    cancel: bool
    cycle: CycleMode


_EXITS: Final = frozenset(
    {
        IntentPurpose.EXIT_DISCRETIONARY,
        IntentPurpose.EXIT_PROTECTIVE,
        IntentPurpose.EXIT_MANUAL,
        IntentPurpose.EXIT_EOD,
    }
)
_TS = TradingState

TRADING_PERMISSIONS: Final[Mapping[TradingState, TradingPermission]] = MappingProxyType(
    {
        _TS.RUNNING: TradingPermission(_EXITS | {IntentPurpose.ENTRY}, True, CycleMode.FULL),
        _TS.PAUSED: TradingPermission(_EXITS, True, CycleMode.MANAGE_ONLY),
        _TS.HALTED: TradingPermission(_EXITS, True, CycleMode.MANAGE_ONLY),
        # KILLED에서는 취소만 된다. 위험을 줄이는 청산도 운영자가 reset한 뒤에 한다.
        _TS.KILLED: TradingPermission(frozenset(), True, CycleMode.SKIP),
    }
)


class AutoRelease(StrEnum):
    NEXT_TRADING_DAY = "next_trading_day"  # 다음 거래일 pre_market
    CALENDAR_ROW = "calendar_row"  # 캘린더 행이 생기면
    OPEN_CONFIRMED = "open_confirmed"  # 개장이 확인되면


class ReasonRule(NamedTuple):
    """사유 하나의 성질: 어느 상태의 사유인가, 무엇을 더 막는가, 저절로 풀리는가."""

    state: TradingState
    blocks_exits: bool = False
    blocks_cancel: bool = False
    auto_release: AutoRelease | None = None


_SR = StateReason

REASON_RULES: Final[Mapping[StateReason, ReasonRule]] = MappingProxyType(
    {
        _SR.OPERATOR: ReasonRule(_TS.PAUSED),
        _SR.STARTUP: ReasonRule(_TS.PAUSED),
        _SR.FRESH_LEDGER: ReasonRule(_TS.PAUSED),
        _SR.MARKET_NOT_OPEN: ReasonRule(_TS.PAUSED, auto_release=AutoRelease.OPEN_CONFIRMED),
        _SR.DAILY_LOSS: ReasonRule(_TS.HALTED, auto_release=AutoRelease.NEXT_TRADING_DAY),
        _SR.CONSECUTIVE_LOSSES: ReasonRule(_TS.HALTED, auto_release=AutoRelease.NEXT_TRADING_DAY),
        _SR.DRAWDOWN: ReasonRule(_TS.HALTED),
        _SR.RECONCILE_MISMATCH: ReasonRule(_TS.HALTED),
        # 체결 경로를 믿을 수 없다: 청산 주문도 보내지 않는다(취소는 허용).
        _SR.EXECUTION_FAULT: ReasonRule(_TS.HALTED, blocks_exits=True),
        # 주문 경로 자체가 의심스럽다: 취소 전송까지 막는다.
        _SR.ORDER_PATH_FAULT: ReasonRule(_TS.HALTED, blocks_exits=True, blocks_cancel=True),
        _SR.BROKER_AUTH: ReasonRule(_TS.HALTED, blocks_exits=True, blocks_cancel=True),
        _SR.LEDGER_FAULT: ReasonRule(_TS.HALTED, blocks_exits=True, blocks_cancel=True),
        _SR.CRASH_LOOP: ReasonRule(_TS.HALTED),
        _SR.CALENDAR_MISSING: ReasonRule(_TS.HALTED, auto_release=AutoRelease.CALENDAR_ROW),
        _SR.OPERATOR_KILL: ReasonRule(_TS.KILLED),
        _SR.ACCOUNT_MISMATCH: ReasonRule(_TS.KILLED),
    }
)

HALT_REASONS: Final = frozenset(r for r, rule in REASON_RULES.items() if rule.state is _TS.HALTED)
KILL_REASONS: Final = frozenset(r for r, rule in REASON_RULES.items() if rule.state is _TS.KILLED)
PAUSE_REASONS: Final = frozenset(r for r, rule in REASON_RULES.items() if rule.state is _TS.PAUSED)

_TT = TradingTrigger

# (상태, 트리거) → 갈 수 있는 상태의 집합. 사유 집합과 prev_state가 실제 대상을 정한다
# (`plan_trading_change`). 표에 없는 조합은 금지다(명령이면 state_forbidden).
TRADING_TRANSITIONS: Final[
    Mapping[tuple[TradingState, TradingTrigger], frozenset[TradingState]]
] = MappingProxyType(
    {
        (_TS.RUNNING, _TT.PAUSE): frozenset({_TS.PAUSED}),
        (_TS.RUNNING, _TT.RESUME): frozenset({_TS.RUNNING}),
        (_TS.RUNNING, _TT.HALT): frozenset({_TS.HALTED}),
        (_TS.RUNNING, _TT.KILL): frozenset({_TS.KILLED}),
        (_TS.RUNNING, _TT.MARKET_NOT_OPEN): frozenset({_TS.PAUSED}),
        (_TS.RUNNING, _TT.OPEN_CONFIRMED): frozenset({_TS.RUNNING}),
        (_TS.PAUSED, _TT.PAUSE): frozenset({_TS.PAUSED}),
        (_TS.PAUSED, _TT.RESUME): frozenset({_TS.RUNNING}),
        (_TS.PAUSED, _TT.HALT): frozenset({_TS.HALTED}),
        (_TS.PAUSED, _TT.KILL): frozenset({_TS.KILLED}),
        (_TS.PAUSED, _TT.MARKET_NOT_OPEN): frozenset({_TS.PAUSED}),
        (_TS.PAUSED, _TT.OPEN_CONFIRMED): frozenset({_TS.RUNNING, _TS.PAUSED}),
        (_TS.HALTED, _TT.PAUSE): frozenset({_TS.HALTED}),
        (_TS.HALTED, _TT.HALT): frozenset({_TS.HALTED}),
        (_TS.HALTED, _TT.KILL): frozenset({_TS.KILLED}),
        (_TS.HALTED, _TT.RESET): frozenset({_TS.PAUSED}),
        (_TS.HALTED, _TT.AUTO_RELEASE): frozenset({_TS.RUNNING, _TS.PAUSED}),
        (_TS.HALTED, _TT.MARKET_NOT_OPEN): frozenset({_TS.HALTED}),
        (_TS.HALTED, _TT.OPEN_CONFIRMED): frozenset({_TS.HALTED}),
        (_TS.KILLED, _TT.PAUSE): frozenset({_TS.KILLED}),
        (_TS.KILLED, _TT.HALT): frozenset({_TS.KILLED}),
        (_TS.KILLED, _TT.KILL): frozenset({_TS.KILLED}),
        (_TS.KILLED, _TT.RESET): frozenset({_TS.PAUSED}),
        (_TS.KILLED, _TT.MARKET_NOT_OPEN): frozenset({_TS.KILLED}),
        (_TS.KILLED, _TT.OPEN_CONFIRMED): frozenset({_TS.KILLED}),
    }
)


def permits(state: TradingState, reasons: frozenset[StateReason], purpose: IntentPurpose) -> bool:
    """이 거래 상태·사유에서 그 목적의 주문을 **새로 보내도** 되는가."""
    if purpose not in TRADING_PERMISSIONS[state].purposes:
        return False
    return not any(REASON_RULES[reason].blocks_exits for reason in reasons)


def permits_cancel(state: TradingState, reasons: frozenset[StateReason]) -> bool:
    """취소를 보내도 되는가. 주문 경로를 믿을 수 없는 사유만 막는다."""
    if not TRADING_PERMISSIONS[state].cancel:
        return False
    return not any(REASON_RULES[reason].blocks_cancel for reason in reasons)


def cycle_mode(state: TradingState) -> CycleMode:
    return TRADING_PERMISSIONS[state].cycle


def allowed_triggers(state: TradingState) -> frozenset[TradingTrigger]:
    """그 상태에서 받아들이는 트리거(API의 allowed_actions가 여기서 유도된다)."""
    return frozenset(trigger for (src, trigger) in TRADING_TRANSITIONS if src is state)


def auto_release_kind(reasons: frozenset[StateReason]) -> AutoRelease | None:
    """HALTED가 저절로 풀릴 수 있는 사유 집합인가(8.3절). 시점 판단은 호출자 몫이다."""
    if not reasons:
        return None
    if reasons <= {_SR.DAILY_LOSS, _SR.CONSECUTIVE_LOSSES}:
        return AutoRelease.NEXT_TRADING_DAY
    if reasons == {_SR.CALENDAR_MISSING}:
        return AutoRelease.CALENDAR_ROW
    return None


class TradingChange(NamedTuple):
    """전이 계획. `changed`가 거짓이면 멱등 성공이며 원장·버전·이벤트를 건드리지 않는다."""

    state: TradingState
    reasons: frozenset[StateReason]
    prev_state: TradingState | None
    changed: bool


def plan_trading_change(
    state: TradingState,
    reasons: frozenset[StateReason],
    prev_state: TradingState | None,
    trigger: TradingTrigger,
    reason: StateReason | None = None,
) -> TradingChange:
    """거래 상태 전이의 결과(상태·사유 집합·복귀 상태)를 계산한다. 순수 함수.

    `reason`은 HALT(HALTED 사유)와 KILL(KILLED 사유)에 필수다. 그 밖의 트리거는 무시한다.
    금지된 조합은 `IllegalTransition`, 잘못된 사유는 `ValueError`.
    """
    if (state, trigger) not in TRADING_TRANSITIONS:
        raise IllegalTransition("TradingState", state.value, trigger.value)
    new_state, new_reasons, new_prev = state, reasons, prev_state

    if trigger is _TT.PAUSE:
        if state is _TS.RUNNING:
            new_state, new_reasons, new_prev = _TS.PAUSED, frozenset({_SR.OPERATOR}), None
        elif state is _TS.PAUSED:
            new_reasons = reasons | {_SR.OPERATOR}
        elif state is _TS.HALTED:
            # 정지 중의 pause는 "풀려도 멈춰 있어라"는 뜻이다. 자동 해제의 복귀 상태만 바꾼다.
            new_prev = _TS.PAUSED
    elif trigger is _TT.RESUME:
        if state is _TS.PAUSED:
            new_state, new_reasons, new_prev = _TS.RUNNING, frozenset(), None
    elif trigger is _TT.HALT:
        if reason not in HALT_REASONS:
            raise ValueError("HALT에는 HALTED 사유가 필요하다")
        if state in (_TS.RUNNING, _TS.PAUSED):
            new_state, new_reasons, new_prev = _TS.HALTED, frozenset({reason}), state
        else:
            new_reasons = reasons | {reason}
    elif trigger is _TT.KILL:
        if reason not in KILL_REASONS:
            raise ValueError("KILL에는 KILLED 사유가 필요하다")
        kept = reasons if state in (_TS.HALTED, _TS.KILLED) else frozenset()
        new_state, new_reasons, new_prev = _TS.KILLED, kept | {reason}, None
    elif trigger is _TT.RESET:
        new_state, new_reasons, new_prev = _TS.PAUSED, frozenset({_SR.OPERATOR}), None
    elif trigger is _TT.MARKET_NOT_OPEN:
        if state is _TS.RUNNING:
            new_state, new_reasons, new_prev = (
                _TS.PAUSED,
                frozenset({_SR.MARKET_NOT_OPEN}),
                _TS.RUNNING,
            )
        elif state is _TS.PAUSED:
            new_reasons = reasons | {_SR.MARKET_NOT_OPEN}
    elif trigger is _TT.OPEN_CONFIRMED:
        if state is _TS.PAUSED and _SR.MARKET_NOT_OPEN in reasons:
            new_reasons = reasons - {_SR.MARKET_NOT_OPEN}
            if not new_reasons:
                new_state, new_prev = _TS.RUNNING, None
    else:  # AUTO_RELEASE
        if auto_release_kind(reasons) is None:
            raise IllegalTransition("TradingState", state.value, trigger.value)
        if prev_state is _TS.RUNNING:
            new_state, new_reasons, new_prev = _TS.RUNNING, frozenset(), None
        else:
            new_state, new_reasons, new_prev = _TS.PAUSED, frozenset({_SR.OPERATOR}), None

    changed = (new_state, new_reasons, new_prev) != (state, reasons, prev_state)
    return TradingChange(new_state, new_reasons, new_prev, changed)

"""상태 기계 전이표의 전수 검사(8절).

각 표를 이 파일에 **따로 적어 둔 기대값**과 통째로 비교한다. 그래서 표의 행을 더하거나 빼거나
대상을 바꾸면 반드시 이 테스트가 깨진다. 표에 있는 모든 행은 `apply`로 통과해야 하고, 표에 없는
(상태, 트리거) 조합은 하나도 빠짐없이 `IllegalTransition`이어야 한다.
"""

from datetime import UTC, datetime
from enum import StrEnum
from itertools import product
from typing import Any

import pytest

from kiwoom_agent.core import transitions as tr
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
from kiwoom_agent.core.errors import ContractError, IllegalTransition
from kiwoom_agent.core.models_ops import TradingStateRecord

# 한 줄에 "현재상태 트리거 다음상태". 현재상태 "-"는 "아직 행이 없음"이다.
EXPECTED_INTENT = """
- propose_rejected RISK_REJECTED
- propose_shadowed SHADOWED
- propose_needs_approval AWAITING_APPROVAL
- propose_approved APPROVED
AWAITING_APPROVAL approve APPROVED
AWAITING_APPROVAL deny DENIED
AWAITING_APPROVAL expire EXPIRED
AWAITING_APPROVAL cancel CANCELED
APPROVED claim SUBMITTING
APPROVED presubmit_reject RISK_REJECTED
APPROVED expire EXPIRED
APPROVED cancel CANCELED
SUBMITTING complete DONE
"""

EXPECTED_ORDER = """
- create PENDING_SUBMIT
PENDING_SUBMIT send SUBMITTING
PENDING_SUBMIT abort_before_send NOT_SENT
SUBMITTING ack SUBMITTED
SUBMITTING reject REJECTED
SUBMITTING requeue PENDING_SUBMIT
SUBMITTING give_up NOT_SENT
SUBMITTING lose_track UNKNOWN
SUBMITTED partial_fill PARTIALLY_FILLED
SUBMITTED fill FILLED
SUBMITTED request_cancel CANCEL_PENDING
SUBMITTED broker_canceled CANCELED
SUBMITTED expire EXPIRED
PARTIALLY_FILLED partial_fill PARTIALLY_FILLED
PARTIALLY_FILLED fill FILLED
PARTIALLY_FILLED request_cancel CANCEL_PENDING
PARTIALLY_FILLED broker_canceled CANCELED
PARTIALLY_FILLED expire EXPIRED
CANCEL_PENDING partial_fill CANCEL_PENDING
CANCEL_PENDING fill FILLED
CANCEL_PENDING cancel_confirmed CANCELED
CANCEL_PENDING cancel_failed_open SUBMITTED
CANCEL_PENDING cancel_failed_partial PARTIALLY_FILLED
UNKNOWN adopt_submitted SUBMITTED
UNKNOWN adopt_partial PARTIALLY_FILLED
UNKNOWN adopt_filled FILLED
UNKNOWN adopt_canceled CANCELED
UNKNOWN declare_absent NOT_SENT
NOT_SENT late_adopt_submitted SUBMITTED
NOT_SENT late_adopt_partial PARTIALLY_FILLED
NOT_SENT late_adopt_filled FILLED
NOT_SENT late_adopt_canceled CANCELED
"""

EXPECTED_ORDER_ACTION = """
- create PENDING
PENDING send SENDING
PENDING not_sent NOT_SENT
PENDING moot MOOT
SENDING ack ACKED
SENDING reject REJECTED
SENDING not_sent NOT_SENT
SENDING lose_track UNKNOWN
ACKED confirm CONFIRMED
ACKED moot MOOT
UNKNOWN confirm CONFIRMED
UNKNOWN moot MOOT
UNKNOWN reject REJECTED
UNKNOWN not_sent NOT_SENT
"""

EXPECTED_APPROVAL = """
- request pending
pending approve approved
pending deny denied
pending expire expired
pending cancel canceled
"""

EXPECTED_RUN = """
- begin RUNNING
RUNNING skip SKIPPED
RUNNING wait_approval WAITING_APPROVAL
RUNNING finish DONE
RUNNING fail FAILED
RUNNING abandon ABANDONED
WAITING_APPROVAL wake RUNNING
WAITING_APPROVAL abandon ABANDONED
"""

EXPECTED_PLAN = """
- open ACTIVE
ACTIVE update_levels ACTIVE
ACTIVE trigger_exit EXITING
ACTIVE close CLOSED
EXITING rearm ACTIVE
EXITING close CLOSED
"""

EXPECTED_WS = """
DISCONNECTED start CONNECTING
CONNECTING connected LOGGING_IN
CONNECTING fail BACKOFF
LOGGING_IN logged_in REGISTERING
LOGGING_IN fail BACKOFF
REGISTERING registered LIVE
REGISTERING fail BACKOFF
LIVE refresh LIVE
LIVE fail BACKOFF
BACKOFF retry CONNECTING
BACKOFF suspend SUSPENDED
SUSPENDED retry CONNECTING
DISCONNECTED stop CLOSED
CONNECTING stop CLOSED
LOGGING_IN stop CLOSED
REGISTERING stop CLOSED
LIVE stop CLOSED
BACKOFF stop CLOSED
SUSPENDED stop CLOSED
"""

# 한 줄에 "현재상태 트리거 갈수있는상태들(쉼표)".
EXPECTED_TRADING = """
RUNNING pause PAUSED
RUNNING resume RUNNING
RUNNING halt HALTED
RUNNING kill KILLED
RUNNING market_not_open PAUSED
RUNNING open_confirmed RUNNING
PAUSED pause PAUSED
PAUSED resume RUNNING
PAUSED halt HALTED
PAUSED kill KILLED
PAUSED market_not_open PAUSED
PAUSED open_confirmed RUNNING,PAUSED
HALTED pause HALTED
HALTED halt HALTED
HALTED kill KILLED
HALTED reset PAUSED
HALTED auto_release RUNNING,PAUSED
HALTED market_not_open HALTED
HALTED open_confirmed HALTED
KILLED pause KILLED
KILLED halt KILLED
KILLED kill KILLED
KILLED reset PAUSED
KILLED market_not_open KILLED
KILLED open_confirmed KILLED
"""


def _parse[S: StrEnum, T: StrEnum](
    text: str, states: type[S], triggers: type[T]
) -> dict[tuple[S | None, T], S]:
    table: dict[tuple[S | None, T], S] = {}
    for line in text.strip().splitlines():
        src, trigger, dst = line.split()
        key = (None if src == "-" else states(src), triggers(trigger))
        assert key not in table, line
        table[key] = states(dst)
    return table


# (이름, 전이표, 상태 enum, 트리거 enum, 기대 행). 표마다 enum이 달라 Any로 묶는다.
type _Case = tuple[str, Any, Any, Any, str]

MACHINES: list[_Case] = [
    ("OrderIntent", tr.INTENT_TRANSITIONS, IntentState, IntentTrigger, EXPECTED_INTENT),
    ("Order", tr.ORDER_TRANSITIONS, OrderState, OrderTrigger, EXPECTED_ORDER),
    (
        "OrderAction",
        tr.ORDER_ACTION_TRANSITIONS,
        OrderActionState,
        OrderActionTrigger,
        EXPECTED_ORDER_ACTION,
    ),
    ("Approval", tr.APPROVAL_TRANSITIONS, ApprovalStatus, ApprovalTrigger, EXPECTED_APPROVAL),
    ("Run", tr.RUN_TRANSITIONS, RunStatus, RunTrigger, EXPECTED_RUN),
    ("Plan", tr.PLAN_TRANSITIONS, PlanState, PlanTrigger, EXPECTED_PLAN),
    ("Ws", tr.WS_TRANSITIONS, WsState, WsTrigger, EXPECTED_WS),
]
MACHINE_IDS = [case[0] for case in MACHINES]


@pytest.mark.parametrize("case", MACHINES, ids=MACHINE_IDS)
def test_table_matches_the_expected_rows_exactly(case: _Case) -> None:
    _, table, states, triggers, expected = case
    assert dict(table) == _parse(expected, states, triggers)


@pytest.mark.parametrize("case", MACHINES, ids=MACHINE_IDS)
def test_every_allowed_transition_applies(case: _Case) -> None:
    _, table, _, _, _ = case
    for (state, trigger), target in table.items():
        assert tr.apply(table, state, trigger) is target
        assert tr.can(table, state, trigger)
        assert target in tr.targets(table, state)
        assert trigger in tr.triggers(table, state)


@pytest.mark.parametrize("case", MACHINES, ids=MACHINE_IDS)
def test_every_other_combination_is_illegal(case: _Case) -> None:
    _, table, states, triggers, _ = case
    forbidden = 0
    for state, trigger in product([None, *states], triggers):
        if (state, trigger) in table:
            continue
        forbidden += 1
        assert not tr.can(table, state, trigger)
        with pytest.raises(IllegalTransition) as caught:
            tr.apply(table, state, trigger)
        assert caught.value.state == (None if state is None else state.value)
        assert caught.value.trigger == trigger.value
        assert caught.value.machine == triggers.__name__.removesuffix("Trigger")
    assert forbidden == (len(states) + 1) * len(triggers) - len(table)
    assert forbidden > 0


@pytest.mark.parametrize("case", MACHINES, ids=MACHINE_IDS)
def test_every_state_and_trigger_is_used(case: _Case) -> None:
    _, table, states, triggers, _ = case
    reachable = set(table.values()) | {state for state, _ in table if state is not None}
    assert reachable == set(states)
    assert {trigger for _, trigger in table} == set(triggers)


def test_illegal_transition_is_a_contract_error() -> None:
    with pytest.raises(ContractError):
        tr.apply(tr.ORDER_TRANSITIONS, OrderState.FILLED, OrderTrigger.FILL)


# --------------------------------------------------------------------------- 의도


def test_intent_state_sets_partition_the_enum() -> None:
    assert set(IntentState) == tr.TERMINAL_INTENT_STATES | tr.OPEN_INTENT_STATES
    assert not tr.TERMINAL_INTENT_STATES & tr.OPEN_INTENT_STATES
    assert tr.OPEN_INTENT_STATES - {IntentState.SUBMITTING} == tr.UNCLAIMED_INTENT_STATES
    for state in IntentState:
        assert tr.is_terminal(tr.INTENT_TRANSITIONS, state) == (state in tr.TERMINAL_INTENT_STATES)


def test_submitting_intent_only_leaves_by_completion() -> None:
    """청구된 의도는 취소·만료되지 않는다 — 주문 사슬이 끝나야만 닫힌다."""
    assert tr.triggers(tr.INTENT_TRANSITIONS, IntentState.SUBMITTING) == {IntentTrigger.COMPLETE}


@pytest.mark.parametrize(
    ("qty", "filled", "last", "expected"),
    [
        (10, 10, OrderState.FILLED, IntentResult.FILLED),
        (10, 10, OrderState.CANCELED, IntentResult.FILLED),
        (10, 4, OrderState.CANCELED, IntentResult.PARTIALLY_FILLED),
        (10, 4, OrderState.EXPIRED, IntentResult.PARTIALLY_FILLED),
        (10, 0, OrderState.REJECTED, IntentResult.BROKER_REJECTED),
        (10, 0, OrderState.NOT_SENT, IntentResult.NOT_SENT),
        (10, 0, OrderState.CANCELED, IntentResult.UNFILLED),
        (10, 0, OrderState.EXPIRED, IntentResult.UNFILLED),
    ],
)
def test_intent_result(qty: int, filled: int, last: OrderState, expected: IntentResult) -> None:
    assert tr.intent_result(qty=qty, filled_qty=filled, last_order_state=last) is expected


@pytest.mark.parametrize(
    ("qty", "filled", "last"),
    [
        (10, 0, OrderState.SUBMITTED),  # 아직 살아 있는 주문
        (10, 0, OrderState.UNKNOWN),
        (10, 11, OrderState.CANCELED),  # 초과 체결
        (10, -1, OrderState.CANCELED),
        (0, 0, OrderState.CANCELED),
        (10, 0, OrderState.FILLED),  # 체결 0인 FILLED
    ],
)
def test_intent_result_rejects_impossible_inputs(qty: int, filled: int, last: OrderState) -> None:
    with pytest.raises(ValueError, match=r"."):
        tr.intent_result(qty=qty, filled_qty=filled, last_order_state=last)


# --------------------------------------------------------------------------- 주문


def test_order_state_sets_partition_the_enum() -> None:
    assert set(OrderState) == tr.LIVE_ORDER_STATES | tr.TERMINAL_ORDER_STATES
    assert not tr.LIVE_ORDER_STATES & tr.TERMINAL_ORDER_STATES
    assert tr.CANCELABLE_ORDER_STATES <= tr.LIVE_ORDER_STATES
    assert OrderState.UNKNOWN in tr.LIVE_ORDER_STATES  # UNKNOWN은 종목을 계속 점유한다


def test_only_not_sent_leaves_a_terminal_order_state_and_only_by_late_adoption() -> None:
    for state in tr.TERMINAL_ORDER_STATES:
        outgoing = tr.triggers(tr.ORDER_TRANSITIONS, state)
        if state is OrderState.NOT_SENT:
            assert outgoing == tr.LATE_ADOPT_TRIGGERS
        else:
            assert outgoing == frozenset()


def test_unknown_order_is_never_resent() -> None:
    """UNKNOWN에서 다시 보내는 길(PENDING_SUBMIT·SUBMITTING)은 없다."""
    targets = tr.targets(tr.ORDER_TRANSITIONS, OrderState.UNKNOWN)
    assert OrderState.PENDING_SUBMIT not in targets
    assert OrderState.SUBMITTING not in targets
    assert OrderTrigger.SEND not in tr.triggers(tr.ORDER_TRANSITIONS, OrderState.UNKNOWN)


def test_resend_is_possible_only_from_submitting() -> None:
    sources = {
        state
        for (state, _), target in tr.ORDER_TRANSITIONS.items()
        if target is OrderState.PENDING_SUBMIT and state is not None
    }
    assert sources == {OrderState.SUBMITTING}


@pytest.mark.parametrize("trigger", sorted(tr.LATE_ADOPT_TRIGGERS))
def test_late_adoption_requires_absence_proof(trigger: OrderTrigger) -> None:
    expected = tr.ORDER_TRANSITIONS[(OrderState.NOT_SENT, trigger)]
    assert (
        tr.apply_order(OrderState.NOT_SENT, trigger, state_reason=OrderReason.ABSENT_PROVEN)
        is expected
    )
    assert tr.apply_order(OrderState.NOT_SENT, trigger, state_reason="absent_proven") is expected
    for reason in (None, OrderReason.LIMITER_TIMEOUT, OrderReason.KILL_BEFORE_SEND):
        with pytest.raises(IllegalTransition):
            tr.apply_order(OrderState.NOT_SENT, trigger, state_reason=reason)


def test_apply_order_follows_the_table_for_ordinary_triggers() -> None:
    for (state, trigger), target in tr.ORDER_TRANSITIONS.items():
        if trigger in tr.LATE_ADOPT_TRIGGERS:
            continue
        assert tr.apply_order(state, trigger) is target
    with pytest.raises(IllegalTransition):
        tr.apply_order(OrderState.FILLED, OrderTrigger.REQUEST_CANCEL)


def test_action_terminal_states() -> None:
    for state in OrderActionState:
        assert tr.is_terminal(tr.ORDER_ACTION_TRANSITIONS, state) == (
            state in tr.TERMINAL_ACTION_STATES
        )


def test_run_terminal_statuses() -> None:
    for status in RunStatus:
        assert tr.is_terminal(tr.RUN_TRANSITIONS, status) == (status in tr.TERMINAL_RUN_STATUSES)


# --------------------------------------------------------------------------- 거래 상태

_EXITS = frozenset(
    {
        IntentPurpose.EXIT_DISCRETIONARY,
        IntentPurpose.EXIT_PROTECTIVE,
        IntentPurpose.EXIT_MANUAL,
        IntentPurpose.EXIT_EOD,
    }
)
_HALT = sorted(tr.HALT_REASONS)
_KILL = sorted(tr.KILL_REASONS)


def _expected_trading() -> dict[tuple[TradingState, TradingTrigger], frozenset[TradingState]]:
    table: dict[tuple[TradingState, TradingTrigger], frozenset[TradingState]] = {}
    for line in EXPECTED_TRADING.strip().splitlines():
        src, trigger, targets = line.split()
        table[(TradingState(src), TradingTrigger(trigger))] = frozenset(
            TradingState(name) for name in targets.split(",")
        )
    return table


def test_trading_table_matches_the_expected_rows_exactly() -> None:
    assert dict(tr.TRADING_TRANSITIONS) == _expected_trading()


def test_trading_permission_matrix() -> None:
    """허용 행렬(3.4절): 진입은 RUNNING에서만, KILLED에서는 취소만."""
    matrix = tr.TRADING_PERMISSIONS
    assert set(matrix) == set(TradingState)
    assert matrix[TradingState.RUNNING].purposes == _EXITS | {IntentPurpose.ENTRY}
    assert matrix[TradingState.PAUSED].purposes == _EXITS
    assert matrix[TradingState.HALTED].purposes == _EXITS
    assert matrix[TradingState.KILLED].purposes == frozenset()
    assert all(permission.cancel for permission in matrix.values())
    assert {state: matrix[state].cycle for state in TradingState} == {
        TradingState.RUNNING: CycleMode.FULL,
        TradingState.PAUSED: CycleMode.MANAGE_ONLY,
        TradingState.HALTED: CycleMode.MANAGE_ONLY,
        TradingState.KILLED: CycleMode.SKIP,
    }
    for state in TradingState:
        assert tr.cycle_mode(state) is matrix[state].cycle


def test_reason_rules_cover_every_reason_once() -> None:
    assert set(tr.REASON_RULES) == set(StateReason)
    assert set(StateReason) == tr.PAUSE_REASONS | tr.HALT_REASONS | tr.KILL_REASONS
    assert not tr.PAUSE_REASONS & tr.HALT_REASONS
    assert not tr.HALT_REASONS & tr.KILL_REASONS
    assert {StateReason.OPERATOR_KILL, StateReason.ACCOUNT_MISMATCH} == tr.KILL_REASONS
    assert {
        StateReason.OPERATOR,
        StateReason.STARTUP,
        StateReason.FRESH_LEDGER,
        StateReason.MARKET_NOT_OPEN,
    } == tr.PAUSE_REASONS
    # 사유가 무엇을 막든, 그 사유는 RUNNING의 것이 아니다.
    assert all(rule.state is not TradingState.RUNNING for rule in tr.REASON_RULES.values())


def test_reasons_that_block_exits_and_cancels() -> None:
    blocks_exits = {reason for reason, rule in tr.REASON_RULES.items() if rule.blocks_exits}
    blocks_cancel = {reason for reason, rule in tr.REASON_RULES.items() if rule.blocks_cancel}
    assert blocks_exits == {
        StateReason.EXECUTION_FAULT,
        StateReason.ORDER_PATH_FAULT,
        StateReason.BROKER_AUTH,
        StateReason.LEDGER_FAULT,
    }
    assert blocks_cancel == blocks_exits - {StateReason.EXECUTION_FAULT}
    assert blocks_cancel <= blocks_exits


def test_permits_combines_state_and_reasons() -> None:
    none: frozenset[StateReason] = frozenset()
    assert tr.permits(TradingState.RUNNING, none, IntentPurpose.ENTRY)
    for state in (TradingState.PAUSED, TradingState.HALTED, TradingState.KILLED):
        reasons = frozenset({next(iter(sorted(_reasons_of(state))))})
        assert not tr.permits(state, reasons, IntentPurpose.ENTRY)
    drawdown = frozenset({StateReason.DRAWDOWN})
    for purpose in _EXITS:
        assert tr.permits(TradingState.HALTED, drawdown, purpose)
        assert tr.permits(TradingState.PAUSED, frozenset({StateReason.OPERATOR}), purpose)
        assert not tr.permits(TradingState.KILLED, frozenset({StateReason.OPERATOR_KILL}), purpose)
    fault = frozenset({StateReason.DRAWDOWN, StateReason.EXECUTION_FAULT})
    for purpose in IntentPurpose:
        assert not tr.permits(TradingState.HALTED, fault, purpose)
    assert tr.permits_cancel(TradingState.HALTED, fault)
    assert tr.permits_cancel(TradingState.KILLED, frozenset({StateReason.OPERATOR_KILL}))
    for reason in (StateReason.ORDER_PATH_FAULT, StateReason.BROKER_AUTH, StateReason.LEDGER_FAULT):
        assert not tr.permits_cancel(TradingState.HALTED, frozenset({reason}))
        # KILL로 올라가도 주문 경로 불신은 그대로 남아 취소를 막는다.
        assert not tr.permits_cancel(
            TradingState.KILLED, frozenset({reason, StateReason.OPERATOR_KILL})
        )


def _reasons_of(state: TradingState) -> frozenset[StateReason]:
    return frozenset(reason for reason, rule in tr.REASON_RULES.items() if rule.state is state)


def test_allowed_triggers_follow_the_table() -> None:
    expected = _expected_trading()
    for state in TradingState:
        assert tr.allowed_triggers(state) == {
            trigger for (src, trigger) in expected if src is state
        }
    assert TradingTrigger.RESUME not in tr.allowed_triggers(TradingState.HALTED)
    assert TradingTrigger.RESUME not in tr.allowed_triggers(TradingState.KILLED)
    assert TradingTrigger.RESET not in tr.allowed_triggers(TradingState.RUNNING)
    assert TradingTrigger.AUTO_RELEASE in tr.allowed_triggers(TradingState.HALTED)
    assert tr.allowed_triggers(TradingState.HALTED) - tr.allowed_triggers(TradingState.KILLED) == {
        TradingTrigger.AUTO_RELEASE
    }


def test_auto_release_kind() -> None:
    kind = tr.auto_release_kind
    assert kind(frozenset()) is None
    assert kind(frozenset({StateReason.DAILY_LOSS})) is tr.AutoRelease.NEXT_TRADING_DAY
    assert (
        kind(frozenset({StateReason.DAILY_LOSS, StateReason.CONSECUTIVE_LOSSES}))
        is tr.AutoRelease.NEXT_TRADING_DAY
    )
    assert kind(frozenset({StateReason.CALENDAR_MISSING})) is tr.AutoRelease.CALENDAR_ROW
    # 하나라도 저절로 풀리지 않는 사유가 섞이면 자동 해제는 없다.
    assert kind(frozenset({StateReason.DAILY_LOSS, StateReason.DRAWDOWN})) is None
    assert kind(frozenset({StateReason.DAILY_LOSS, StateReason.CALENDAR_MISSING})) is None
    assert kind(frozenset({StateReason.RECONCILE_MISMATCH})) is None
    assert [member.value for member in tr.AutoRelease] == [
        "next_trading_day",
        "calendar_row",
        "open_confirmed",
    ]


def _start(state: TradingState) -> tuple[frozenset[StateReason], TradingState | None]:
    """각 상태의 대표적인 (사유, 복귀 상태)."""
    if state is TradingState.RUNNING:
        return frozenset(), None
    if state is TradingState.PAUSED:
        return frozenset({StateReason.OPERATOR}), None
    if state is TradingState.HALTED:
        return frozenset({StateReason.DAILY_LOSS}), TradingState.RUNNING
    return frozenset({StateReason.OPERATOR_KILL}), None


def _reason_for(trigger: TradingTrigger) -> StateReason | None:
    if trigger is TradingTrigger.HALT:
        return StateReason.DRAWDOWN
    if trigger is TradingTrigger.KILL:
        return StateReason.OPERATOR_KILL
    return None


@pytest.mark.parametrize(
    ("state", "trigger"), list(product(TradingState, TradingTrigger)), ids=lambda v: v.value
)
def test_plan_trading_change_obeys_the_table(state: TradingState, trigger: TradingTrigger) -> None:
    reasons, prev = _start(state)
    allowed = tr.TRADING_TRANSITIONS.get((state, trigger))
    if allowed is None:
        with pytest.raises(IllegalTransition) as caught:
            tr.plan_trading_change(state, reasons, prev, trigger, _reason_for(trigger))
        assert caught.value.machine == "TradingState"
        assert caught.value.state == state.value
        assert caught.value.trigger == trigger.value
        return
    change = tr.plan_trading_change(state, reasons, prev, trigger, _reason_for(trigger))
    assert change.state in allowed
    assert change.changed == (
        (change.state, change.reasons, change.prev_state) != (state, reasons, prev)
    )


def test_forbidden_trading_combinations_are_exactly_these() -> None:
    forbidden = {
        (state.value, trigger.value)
        for state, trigger in product(TradingState, TradingTrigger)
        if (state, trigger) not in tr.TRADING_TRANSITIONS
    }
    assert forbidden == {
        ("RUNNING", "reset"),
        ("RUNNING", "auto_release"),
        ("PAUSED", "reset"),
        ("PAUSED", "auto_release"),
        ("HALTED", "resume"),
        ("KILLED", "resume"),
        ("KILLED", "auto_release"),
    }


def test_pause_and_resume() -> None:
    none: frozenset[StateReason] = frozenset()
    paused = tr.plan_trading_change(TradingState.RUNNING, none, None, TradingTrigger.PAUSE)
    assert paused == (TradingState.PAUSED, frozenset({StateReason.OPERATOR}), None, True)
    again = tr.plan_trading_change(TradingState.PAUSED, paused.reasons, None, TradingTrigger.PAUSE)
    assert again.changed is False  # 멱등: 원장·버전·이벤트를 건드리지 않는다
    resumed = tr.plan_trading_change(
        TradingState.PAUSED, paused.reasons, None, TradingTrigger.RESUME
    )
    assert resumed == (TradingState.RUNNING, none, None, True)
    noop = tr.plan_trading_change(TradingState.RUNNING, none, None, TradingTrigger.RESUME)
    assert noop.changed is False


def test_resume_clears_every_pause_reason() -> None:
    reasons = frozenset({StateReason.STARTUP, StateReason.MARKET_NOT_OPEN})
    change = tr.plan_trading_change(
        TradingState.PAUSED, reasons, TradingState.RUNNING, TradingTrigger.RESUME
    )
    assert change == (TradingState.RUNNING, frozenset(), None, True)


@pytest.mark.parametrize("origin", [TradingState.RUNNING, TradingState.PAUSED])
def test_halt_remembers_where_it_came_from(origin: TradingState) -> None:
    reasons, prev = _start(origin)
    change = tr.plan_trading_change(
        origin, reasons, prev, TradingTrigger.HALT, StateReason.DAILY_LOSS
    )
    assert change == (TradingState.HALTED, frozenset({StateReason.DAILY_LOSS}), origin, True)
    # 사유가 겹쳐 쌓인다. 복귀 상태는 처음 멈춘 때의 것을 지킨다.
    more = tr.plan_trading_change(
        change.state, change.reasons, change.prev_state, TradingTrigger.HALT, StateReason.DRAWDOWN
    )
    assert more.state is TradingState.HALTED
    assert more.reasons == {StateReason.DAILY_LOSS, StateReason.DRAWDOWN}
    assert more.prev_state is origin
    same = tr.plan_trading_change(
        more.state, more.reasons, more.prev_state, TradingTrigger.HALT, StateReason.DRAWDOWN
    )
    assert same.changed is False


@pytest.mark.parametrize("reason", [None, StateReason.OPERATOR, StateReason.OPERATOR_KILL])
def test_halt_needs_a_halt_reason(reason: StateReason | None) -> None:
    with pytest.raises(ValueError, match="HALT"):
        tr.plan_trading_change(TradingState.RUNNING, frozenset(), None, TradingTrigger.HALT, reason)


@pytest.mark.parametrize("reason", [None, StateReason.OPERATOR, StateReason.DAILY_LOSS])
def test_kill_needs_a_kill_reason(reason: StateReason | None) -> None:
    with pytest.raises(ValueError, match="KILL"):
        tr.plan_trading_change(TradingState.RUNNING, frozenset(), None, TradingTrigger.KILL, reason)


@pytest.mark.parametrize("state", list(TradingState), ids=lambda v: v.value)
def test_kill_works_from_every_state(state: TradingState) -> None:
    reasons, prev = _start(state)
    change = tr.plan_trading_change(
        state, reasons, prev, TradingTrigger.KILL, StateReason.OPERATOR_KILL
    )
    assert change.state is TradingState.KILLED
    assert StateReason.OPERATOR_KILL in change.reasons
    assert change.prev_state is None
    assert change.changed == (state is not TradingState.KILLED)


def test_kill_keeps_halt_reasons_but_drops_pause_reasons() -> None:
    halted = frozenset({StateReason.ORDER_PATH_FAULT})
    from_halt = tr.plan_trading_change(
        TradingState.HALTED,
        halted,
        TradingState.RUNNING,
        TradingTrigger.KILL,
        StateReason.OPERATOR_KILL,
    )
    assert from_halt.reasons == {StateReason.ORDER_PATH_FAULT, StateReason.OPERATOR_KILL}
    # 주문 경로를 믿을 수 없다는 사실은 KILL 뒤에도 남아 취소 전송을 막는다.
    assert not tr.permits_cancel(from_halt.state, from_halt.reasons)
    from_pause = tr.plan_trading_change(
        TradingState.PAUSED,
        frozenset({StateReason.OPERATOR}),
        None,
        TradingTrigger.KILL,
        StateReason.ACCOUNT_MISMATCH,
    )
    assert from_pause.reasons == {StateReason.ACCOUNT_MISMATCH}


@pytest.mark.parametrize("state", [TradingState.HALTED, TradingState.KILLED])
def test_reset_always_lands_in_operator_pause(state: TradingState) -> None:
    reasons, prev = _start(state)
    change = tr.plan_trading_change(state, reasons, prev, TradingTrigger.RESET)
    assert change == (TradingState.PAUSED, frozenset({StateReason.OPERATOR}), None, True)


def test_auto_release_returns_to_the_previous_state() -> None:
    reasons = frozenset({StateReason.DAILY_LOSS, StateReason.CONSECUTIVE_LOSSES})
    to_running = tr.plan_trading_change(
        TradingState.HALTED, reasons, TradingState.RUNNING, TradingTrigger.AUTO_RELEASE
    )
    assert to_running == (TradingState.RUNNING, frozenset(), None, True)
    for prev in (TradingState.PAUSED, None):
        to_paused = tr.plan_trading_change(
            TradingState.HALTED, reasons, prev, TradingTrigger.AUTO_RELEASE
        )
        assert to_paused == (TradingState.PAUSED, frozenset({StateReason.OPERATOR}), None, True)


@pytest.mark.parametrize(
    "reasons",
    [
        frozenset({StateReason.DRAWDOWN}),
        frozenset({StateReason.DAILY_LOSS, StateReason.RECONCILE_MISMATCH}),
        frozenset({StateReason.BROKER_AUTH}),
    ],
)
def test_auto_release_refuses_reasons_that_need_an_operator(
    reasons: frozenset[StateReason],
) -> None:
    with pytest.raises(IllegalTransition):
        tr.plan_trading_change(
            TradingState.HALTED, reasons, TradingState.RUNNING, TradingTrigger.AUTO_RELEASE
        )


def test_pause_while_halted_only_changes_where_release_returns() -> None:
    reasons = frozenset({StateReason.DAILY_LOSS})
    change = tr.plan_trading_change(
        TradingState.HALTED, reasons, TradingState.RUNNING, TradingTrigger.PAUSE
    )
    assert change == (TradingState.HALTED, reasons, TradingState.PAUSED, True)
    released = tr.plan_trading_change(
        change.state, change.reasons, change.prev_state, TradingTrigger.AUTO_RELEASE
    )
    assert released.state is TradingState.PAUSED


def test_market_not_open_and_open_confirmed() -> None:
    none: frozenset[StateReason] = frozenset()
    waiting = tr.plan_trading_change(
        TradingState.RUNNING, none, None, TradingTrigger.MARKET_NOT_OPEN
    )
    assert waiting == (
        TradingState.PAUSED,
        frozenset({StateReason.MARKET_NOT_OPEN}),
        TradingState.RUNNING,
        True,
    )
    opened = tr.plan_trading_change(
        waiting.state, waiting.reasons, waiting.prev_state, TradingTrigger.OPEN_CONFIRMED
    )
    assert opened == (TradingState.RUNNING, none, None, True)
    # 운영자가 멈춘 상태에서 개장 미확인이 겹치면, 개장이 확인돼도 운영자 정지는 남는다.
    both = tr.plan_trading_change(
        TradingState.PAUSED,
        frozenset({StateReason.OPERATOR}),
        None,
        TradingTrigger.MARKET_NOT_OPEN,
    )
    assert both.reasons == {StateReason.OPERATOR, StateReason.MARKET_NOT_OPEN}
    still = tr.plan_trading_change(
        both.state, both.reasons, both.prev_state, TradingTrigger.OPEN_CONFIRMED
    )
    assert still.state is TradingState.PAUSED
    assert still.reasons == {StateReason.OPERATOR}
    # 관련 없는 상태에서는 아무 일도 일어나지 않는다.
    for state in (TradingState.RUNNING, TradingState.HALTED, TradingState.KILLED):
        reasons, prev = _start(state)
        assert not tr.plan_trading_change(
            state, reasons, prev, TradingTrigger.OPEN_CONFIRMED
        ).changed
    for state in (TradingState.HALTED, TradingState.KILLED):
        reasons, prev = _start(state)
        assert not tr.plan_trading_change(
            state, reasons, prev, TradingTrigger.MARKET_NOT_OPEN
        ).changed


def test_every_reachable_trading_state_is_a_valid_record() -> None:
    """전이 함수를 닫힐 때까지 돌려 얻은 모든 (상태, 사유, 복귀 상태)가 모델의 불변식을 지킨다."""
    at = datetime(2026, 12, 23, 0, 0, tzinfo=UTC)
    start: tuple[TradingState, frozenset[StateReason], TradingState | None] = (
        TradingState.RUNNING,
        frozenset(),
        None,
    )
    seen = {start}
    frontier = [start]
    while frontier:
        state, reasons, prev = frontier.pop()
        record = TradingStateRecord(
            state=state,
            reasons=tuple(reasons),
            prev_state=prev,
            changed_at=at,
            changed_by="system:test",
            version=1,
        )
        assert frozenset(record.reasons) == reasons
        assert (state is TradingState.RUNNING) == (not reasons)
        for trigger in TradingTrigger:
            if (state, trigger) not in tr.TRADING_TRANSITIONS:
                continue
            choices: list[StateReason | None] = [None]
            if trigger is TradingTrigger.HALT:
                choices = list(_HALT)
            elif trigger is TradingTrigger.KILL:
                choices = list(_KILL)
            for reason in choices:
                try:
                    change = tr.plan_trading_change(state, reasons, prev, trigger, reason)
                except IllegalTransition:
                    assert trigger is TradingTrigger.AUTO_RELEASE
                    continue
                assert change.state in tr.TRADING_TRANSITIONS[(state, trigger)]
                nxt = (change.state, change.reasons, change.prev_state)
                if nxt not in seen and len(change.reasons) <= 3:
                    seen.add(nxt)
                    frontier.append(nxt)
    assert {state for state, _, _ in seen} == set(TradingState)
    assert len(seen) > 100


def test_export_list_names_every_public_object() -> None:
    """`__all__`이 일부만 담으면 "이 이름은 공개인가"가 모호해진다. 공개 이름 전부여야 한다."""
    exported = set(tr.__all__)
    defined = {
        name
        for name, value in vars(tr).items()
        if not name.startswith("_") and getattr(value, "__module__", tr.__name__) == tr.__name__
    }
    tables_and_sets = {name for name in vars(tr) if name.isupper() and not name.startswith("_")}
    assert defined | tables_and_sets | {"IllegalTransition"} == exported
    assert len(tr.__all__) == len(exported)
    assert tr.IllegalTransition is IllegalTransition

"""`testkit/events.py`: 이벤트를 거르고 묻고 단언하는 도구."""

from collections.abc import Callable
from decimal import Decimal

import pytest

from kiwoom_agent.core.enums import CommandSource, CommandStatus, Delivery, WsState
from kiwoom_agent.core.events import (
    BrokerStreamState,
    CommandFinished,
    EventPayload,
    OrderUnknown,
    PositionUpdated,
)
from kiwoom_agent.core.ports_repos import EventRepo
from kiwoom_agent.testkit.builders import an_event_record
from kiwoom_agent.testkit.dates import D0, kst
from kiwoom_agent.testkit.events import EventLog, read_events
from kiwoom_agent.testkit.fakes import Call, PortSpy
from kiwoom_agent.testkit.ids import SYM_A, SYM_B
from kiwoom_agent.testkit.virtual import virtual


def _position(symbol: str, qty: int) -> PositionUpdated:
    return PositionUpdated(symbol=symbol, position_id="pos", qty=qty, avg_cost=Decimal("70000.5"))


def _log() -> EventLog:
    """id 1~6. 2번과 3번은 같은 순간이다."""
    rows: list[tuple[str, EventPayload]] = [
        ("09:00", BrokerStreamState(from_state=WsState.CONNECTING, to_state=WsState.LIVE)),
        ("09:10", _position(SYM_A, 10)),
        ("09:10", OrderUnknown(order_id=7, symbol=SYM_A, delivery=Delivery.AMBIGUOUS)),
        ("09:20", _position(SYM_B, 5)),
        ("09:30", _position(SYM_A, 4)),
        (
            "09:40",
            CommandFinished(
                command_id=1,
                type="trading.pause",
                source=CommandSource.CLI,
                actor="cli:test",
                status=CommandStatus.SUCCEEDED,
            ),
        ),
    ]
    return EventLog(
        an_event_record(payload, id=n, ts=kst(D0, at)) for n, (at, payload) in enumerate(rows, 1)
    )


@pytest.mark.parametrize(
    ("pick", "expected"),
    [
        pytest.param(lambda log: log, [1, 2, 3, 4, 5, 6], id="all"),
        pytest.param(lambda log: log.of_type("position.updated"), [2, 4, 5], id="type"),
        pytest.param(
            lambda log: log.of_type("command.finished", "order.unknown"), [3, 6], id="types"
        ),
        pytest.param(lambda log: log.of_type("fill.recorded"), [], id="type-absent"),
        pytest.param(lambda log: log.of_topic("position"), [2, 4, 5], id="topic"),
        pytest.param(lambda log: log.for_symbol(SYM_A), [2, 3, 5], id="symbol"),
        pytest.param(lambda log: log.after(3), [4, 5, 6], id="after-id"),
        pytest.param(lambda log: log.after(kst(D0, "09:10")), [4, 5, 6], id="after-instant"),
        pytest.param(
            lambda log: log.between(kst(D0, "09:10"), kst(D0, "09:30")), [2, 3, 4, 5], id="between"
        ),
        pytest.param(lambda log: log[1:3], [2, 3], id="slice"),
        pytest.param(
            lambda log: log.after(2).for_symbol(SYM_A).of_topic("position"), [5], id="chained"
        ),
    ],
)
def test_filters_keep_the_order(pick: Callable[[EventLog], EventLog], expected: list[int]) -> None:
    picked = pick(_log())
    assert isinstance(picked, EventLog)
    assert [record.id for record in picked] == expected
    assert len(picked) == len(expected)


@pytest.mark.parametrize(
    ("wanted", "expected"),
    [
        pytest.param({}, 3, id="no-condition"),
        pytest.param({"symbol": SYM_A}, 2, id="one-field"),
        pytest.param({"symbol": SYM_A, "qty": 4}, 1, id="every-field-must-match"),
        pytest.param({"avg_cost": Decimal("70000.5")}, 3, id="typed-value"),
        pytest.param({"avg_cost": "70000.5"}, 3, id="stored-value"),
        pytest.param({"qty": 99}, 0, id="no-match"),
    ],
)
def test_count_matches_payload_fields(wanted: dict[str, object], expected: int) -> None:
    assert _log().count("position.updated", **wanted) == expected


@pytest.mark.parametrize(
    "wanted",
    [
        {"from_state": WsState.CONNECTING},
        {"from_state": "CONNECTING"},
        {"from": "CONNECTING"},  # 저장된 이름은 별칭이다
    ],
)
def test_payload_fields_are_found_by_name_or_alias(wanted: dict[str, object]) -> None:
    assert _log().count("broker.stream_state", **wanted) == 1


def test_a_payload_field_may_be_called_type() -> None:
    log = _log()
    assert log.count("command.finished", type="trading.pause") == 1
    assert log.count("command.finished", type="trading.kill") == 0


def test_first_and_last_return_the_record() -> None:
    log = _log()
    assert log.first("position.updated").id == 2
    assert log.last("position.updated").id == 5
    assert log.first("position.updated", symbol=SYM_B).id == 4
    assert log.last("position.updated", qty=10).id == 2


@pytest.mark.parametrize("ask", [EventLog.first, EventLog.last])
def test_a_missing_event_names_what_was_there(ask: Callable[..., object]) -> None:
    with pytest.raises(AssertionError, match=r"fill\.recorded") as absent:
        ask(_log(), "fill.recorded")
    assert "'order.unknown', 'position.updated'" in str(absent.value)
    # 조건이 안 맞은 것이면 있던 payload를 보여 준다.
    with pytest.raises(AssertionError, match="'qty': 5"):
        ask(_log(), "position.updated", qty=99)


def test_payloads_and_types() -> None:
    log = _log()
    assert log.payloads("position.updated") == [
        _position(SYM_A, 10),
        _position(SYM_B, 5),
        _position(SYM_A, 4),
    ]
    assert log.types() == [
        "broker.stream_state",
        "position.updated",
        "order.unknown",
        "position.updated",
        "position.updated",
        "command.finished",
    ]
    assert repr(log[:1]) == "EventLog(['broker.stream_state'])"


@pytest.mark.parametrize(
    "ask",
    [
        lambda log, name: log.of_type(name),
        lambda log, name: log.of_type("position.updated", name),
        lambda log, name: log.count(name),
        lambda log, name: log.first(name),
        lambda log, name: log.last(name),
        lambda log, name: log.payloads(name),
        lambda log, name: log.assert_subsequence(name),
        lambda log, name: log.assert_none(name),
    ],
)
def test_an_unknown_type_is_an_error_not_zero_events(ask: Callable[..., object]) -> None:
    with pytest.raises(KeyError, match=r"position\.update"):
        ask(_log(), "position.update")


def test_other_names_are_checked_too() -> None:
    log = _log()
    with pytest.raises(KeyError, match="positions"):
        log.of_topic("positions")
    with pytest.raises(KeyError, match="quantity"):
        log.count("position.updated", quantity=10)
    with pytest.raises(ValueError, match="하나 이상"):
        log.assert_none()
    with pytest.raises(ValueError, match="이르다"):
        log.between(kst(D0, "09:30"), kst(D0, "09:10"))


@pytest.mark.parametrize(
    "types",
    [
        ("position.updated", "command.finished"),
        ("broker.stream_state", "order.unknown", "position.updated"),
        ("position.updated",) * 3,
    ],
)
def test_subsequence_allows_other_events_between(types: tuple[str, ...]) -> None:
    _log().assert_subsequence(*types)


@pytest.mark.parametrize(
    ("types", "missing"),
    [
        pytest.param(("command.finished", "order.unknown"), "2번째 order.unknown", id="reversed"),
        pytest.param(("position.updated",) * 4, "4번째 position.updated", id="too-many"),
        pytest.param(("order.unknown", "fill.recorded"), "2번째 fill.recorded", id="absent"),
    ],
)
def test_subsequence_reports_the_missing_step(types: tuple[str, ...], missing: str) -> None:
    with pytest.raises(AssertionError, match=missing):
        _log().assert_subsequence(*types)


def test_assert_none() -> None:
    _log().assert_none("fill.recorded", "order.created")
    with pytest.raises(AssertionError, match=r"#3 order\.unknown"):
        _log().assert_none("fill.recorded", "order.unknown")


def test_assert_monotonic() -> None:
    log = _log()
    log.assert_monotonic()
    with pytest.raises(AssertionError, match="3 다음에 3"):
        EventLog([*log[:3], *log[2:]]).assert_monotonic()
    with pytest.raises(AssertionError, match="6 다음에 5"):
        EventLog(reversed(log)).assert_monotonic()


@virtual
async def test_read_events_reads_every_page() -> None:
    records = [an_event_record(_position(SYM_A, n), id=n) for n in range(1, 1002)]
    repo = PortSpy(EventRepo, after=lambda after, limit: tuple(records[after : after + limit]))
    assert list(await read_events(repo.as_port())) == records
    assert repo.calls() == [Call("after", (n, 500), {}) for n in (0, 500, 1000, 1001)]
    assert [record.id for record in await read_events(repo.as_port(), after_id=999)] == [1000, 1001]


@virtual
async def test_read_events_refuses_a_page_that_does_not_advance() -> None:
    page = (an_event_record(_position(SYM_A, 1), id=1),)
    repo = PortSpy(EventRepo, after=page)
    with pytest.raises(AssertionError, match="커서 1"):
        await read_events(repo.as_port())

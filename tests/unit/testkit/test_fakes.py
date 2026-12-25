"""`testkit/fakes.py`: 포트별 가짜. 표면이 포트와 같고, 대본대로만 움직이며, 계약을 지킨다."""

import asyncio
import inspect
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Final, Protocol, get_protocol_members

import httpx
import pytest

from kiwoom_agent.core.clock import Clock, WallClock
from kiwoom_agent.core.enums import (
    BarInterval,
    CallLane,
    CallPriority,
    Conviction,
    DecisionStatus,
    Delivery,
    EntryStyle,
    EvidenceTag,
    HoldingActionKind,
    Market,
    OrderFailureKind,
    QuoteSource,
    SessionPhase,
    Side,
    SizeBucket,
    ViState,
    WsState,
)
from kiwoom_agent.core.errors import (
    NOT_SENT_GATE_CLOSED,
    BrokerAmbiguous,
    BrokerNotSent,
    BrokerRejected,
    ContractError,
    LedgerUnavailableError,
    WsClosed,
    classify_order_failure,
)
from kiwoom_agent.core.events import (
    BrokerStreamState,
    EventPayload,
    EventRecord,
    PositionUpdated,
)
from kiwoom_agent.core.models_agent import (
    CycleContext,
    CycleDecision,
    CycleRequest,
    ModelCall,
)
from kiwoom_agent.core.models_market import SessionEvent, ViEvent, WatchPlan, WatchReport
from kiwoom_agent.core.models_ops import BrokerCallLog
from kiwoom_agent.core.models_trading import BrokerFill, BrokerOrder
from kiwoom_agent.core.ports_broker import (
    BrokerPort,
    RealtimePort,
    RealtimeSinks,
    WsConnection,
    WsConnector,
)
from kiwoom_agent.core.ports_repos import DatabasePort, EventRepo, Tx
from kiwoom_agent.core.ports_services import (
    CostPort,
    DecisionModel,
    EventBus,
    EventPublisher,
    IntentSink,
    MarketCalendarPort,
    MarketDataPort,
    NotifierPort,
    ReconcilerPort,
    RiskPort,
    Subscription,
    TradingStatePort,
)
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.core.timeutil import seconds_between
from kiwoom_agent.storage.repos.kv import SqliteKvRepo
from kiwoom_agent.testkit.builders import (
    a_balance_event,
    a_book,
    a_broker_fill,
    a_broker_order,
    a_cancel_request,
    a_cash_balance,
    a_cycle_context,
    a_cycle_request,
    a_holding,
    a_notification_draft,
    a_quote,
    an_event,
    an_event_record,
    an_instrument,
    an_order_event,
    an_order_request,
    some_bars,
)
from kiwoom_agent.testkit.crash import ProcessCell, SimulatedCrash
from kiwoom_agent.testkit.dates import D0, D_NEXT, kst
from kiwoom_agent.testkit.fakes import (
    Call,
    DirectBus,
    FakeBroker,
    FakeRealtime,
    FakeTelegram,
    FakeWallClock,
    FakeWsConnection,
    FakeWsConnector,
    PortSpy,
    RecordingEvents,
    RecordingNotifier,
    ScriptedDecisionModel,
    SpyDatabase,
    Step,
    TgMessage,
    WriteCall,
    crash,
    decide,
    enter_decision,
    exit_decision,
    fail,
    hang,
    hold,
    hold_decision,
)
from kiwoom_agent.testkit.ids import SYM_A, SYM_B, SYM_C, SeqIdFactory
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock

# 트랜잭션을 받기만 하고 쓰지 않는 가짜에 넘긴다. 무엇이든 부르면 실패한다.
TX: Final = PortSpy(Tx).as_port()


# --------------------------------------------------------------------------- 포트의 표면


class _SamplePort(Protocol):
    """코루틴 메서드, 동기 메서드, 속성이 하나씩 있는 포트."""

    @property
    def label(self) -> str: ...

    async def fetch(self, symbol: str, *, limit: int = 1) -> str: ...

    def ready(self) -> bool: ...


def _shape(owner: type, name: str) -> tuple[object, ...]:
    member = inspect.getattr_static(owner, name, None)
    if member is None:
        return ("없음",)
    if not inspect.isfunction(member):
        return ("속성",)
    kind = "코루틴" if inspect.iscoroutinefunction(member) else "동기"
    parameters = inspect.signature(member).parameters.values()
    return (kind, *((item.name, item.kind, item.default) for item in parameters))


def _surface(owner: type, port: type) -> dict[str, tuple[object, ...]]:
    """포트의 공개 멤버마다 `owner`에 있는 것의 종류와 인자."""
    return {name: _shape(owner, name) for name in get_protocol_members(port)}


@pytest.mark.parametrize(
    ("fake", "port"),
    [
        (FakeBroker, BrokerPort),
        (FakeRealtime, RealtimePort),
        (FakeWsConnector, WsConnector),
        (FakeWsConnection, WsConnection),
        (ScriptedDecisionModel, DecisionModel),
        (RecordingNotifier, NotifierPort),
        (RecordingEvents, EventPublisher),
        (DirectBus, EventBus),
        (SpyDatabase, DatabasePort),
        (FakeWallClock, WallClock),
    ],
)
def test_fakes_have_the_surface_of_their_port(fake: type, port: type) -> None:
    assert _surface(fake, port) == _surface(port, port)


def test_the_surface_check_sees_every_kind_of_drift() -> None:
    class Drifted:
        def label(self) -> str:
            return ""

        def fetch(self, symbol: str, *, limit: int = 1) -> str:
            return symbol * limit

    wanted = _surface(_SamplePort, _SamplePort)
    assert {name: shape[0] for name, shape in wanted.items()} == {
        "label": "속성",
        "fetch": "코루틴",
        "ready": "동기",
    }
    found = _surface(Drifted, _SamplePort)
    assert {name: shape[0] for name, shape in found.items()} == {
        "label": "동기",
        "fetch": "동기",
        "ready": "없음",
    }
    assert wanted["fetch"][1:] == found["fetch"][1:]  # 인자는 같다


# --------------------------------------------------------------------------- 임의의 포트


@pytest.mark.parametrize(
    "port",
    [
        CostPort,
        EventRepo,
        IntentSink,
        MarketCalendarPort,
        MarketDataPort,
        ReconcilerPort,
        RiskPort,
        TradingStatePort,
        _SamplePort,
    ],
)
def test_a_spy_is_async_where_the_port_is(port: type) -> None:
    proxy = type(PortSpy(port).as_port())
    kinds = {name: shape[0] for name, shape in _surface(proxy, port).items()}
    assert kinds == {name: shape[0] for name, shape in _surface(port, port).items()}


@virtual
async def test_a_spy_plays_its_script_and_records_the_calls() -> None:
    async def slow(symbol: str, *, limit: int = 1) -> str:
        return f"{symbol}x{limit}"

    spy = PortSpy(_SamplePort, label="이름", ready=lambda: True)
    spy.script("fetch", "첫째", RuntimeError("둘째"), lambda symbol: f"{symbol}!", slow)
    port = spy.as_port()
    assert (port.label, port.ready()) == ("이름", True)
    assert await port.fetch("A") == "첫째"
    with pytest.raises(RuntimeError, match="둘째"):
        await port.fetch("B")
    assert await port.fetch("C") == "C!"
    assert await port.fetch("D", limit=3) == "Dx3"
    assert await port.fetch("E") == "Ex1"  # 마지막 대본은 되풀이한다
    assert spy.calls("fetch") == [
        Call("fetch", ("A",), {}),
        Call("fetch", ("B",), {}),
        Call("fetch", ("C",), {}),
        Call("fetch", ("D",), {"limit": 3}),
        Call("fetch", ("E",), {}),
    ]
    assert [call.method for call in spy.calls()] == ["ready", *["fetch"] * 5]
    spy.script("fetch", "새 대본")
    assert await port.fetch("F") == "새 대본"


@virtual
async def test_a_spy_refuses_what_the_test_did_not_expect() -> None:
    spy = PortSpy(_SamplePort)
    port = spy.as_port()
    with pytest.raises(AssertionError, match=r"unexpected call _SamplePort\.fetch"):
        await port.fetch("A")
    with pytest.raises(AssertionError, match=r"unexpected call _SamplePort\.ready"):
        port.ready()
    with pytest.raises(AssertionError, match=r"unexpected call _SamplePort\.label"):
        _ = port.label
    assert [call.method for call in spy.calls()] == ["fetch", "ready"]


@virtual
async def test_a_spy_keeps_the_signature_of_the_port() -> None:
    spy = PortSpy(_SamplePort, fetch="값", ready=True)
    port: Any = spy.as_port()
    with pytest.raises(TypeError):
        await port.fetch()
    with pytest.raises(TypeError):
        await port.fetch("A", 3)  # limit는 키워드 전용이다
    with pytest.raises(TypeError):
        port.ready(strict=True)
    assert spy.calls() == []


@pytest.mark.parametrize(
    ("misuse", "error"),
    [
        pytest.param(lambda: PortSpy(_SamplePort, fetsh=1), AttributeError, id="ctor-typo"),
        pytest.param(lambda: PortSpy(_SamplePort).script("fetsh", 1), AttributeError, id="typo"),
        pytest.param(lambda: PortSpy(_SamplePort).calls("fetsh"), AttributeError, id="calls-typo"),
        pytest.param(lambda: PortSpy(_SamplePort).script("fetch"), ValueError, id="empty-script"),
        pytest.param(lambda: PortSpy(_SamplePort, fetch=OSError), TypeError, id="exception-class"),
    ],
)
def test_a_misused_spy_fails_at_once(misuse: Callable[[], object], error: type[Exception]) -> None:
    with pytest.raises(error):
        misuse()


# --------------------------------------------------------------------------- 브로커: 조회


def _in(clock: Clock, seconds: float) -> datetime:
    return clock.now() + timedelta(seconds=seconds)


@virtual
async def test_queries_return_the_state(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    minutes, days = some_bars(5), some_bars(3, interval=BarInterval.DAY_1)
    kospi, kosdaq = an_instrument(), an_instrument(symbol=SYM_B, market=Market.KOSDAQ)
    broker.minute_bars[SYM_A], broker.daily_bars[SYM_A] = minutes, days
    broker.instruments = [kospi, kosdaq]
    broker.holdings = [a_holding()]
    broker.cash = a_cash_balance(deposit_krw=5_000_000)

    await broker.ensure_session()
    assert await broker.account_identity() == broker.identity
    assert await broker.get_minute_bars(SYM_A, 2) == minutes[-2:]
    assert await broker.get_minute_bars(SYM_A, 7) == minutes  # 있는 것보다 많이 물어도 된다
    assert await broker.get_minute_bars(SYM_B, 2) == ()
    assert await broker.get_daily_bars(SYM_A, 1) == days[-1:]
    assert await broker.list_instruments(Market.KOSPI) == (kospi,)
    assert await broker.list_instruments(Market.KOSDAQ) == (kosdaq,)
    assert await broker.get_cash() == a_cash_balance(deposit_krw=5_000_000, as_of=clock.now())
    assert (await broker.get_holdings()).holdings == (a_holding(),)
    await broker.aclose()
    assert [call.method for call in broker.calls][:2] == ["ensure_session", "account_identity"]
    assert broker.calls[-1].method == "aclose"


@virtual
async def test_quotes_are_stamped_when_the_answer_arrives(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.quotes[SYM_A], broker.books[SYM_A] = a_quote(), a_book()
    broker.delay("get_quote", 0.3)
    arrival = _in(clock, 0.3)
    traded_at = a_quote().at
    assert await broker.get_quote(SYM_A) == a_quote(
        at=traded_at, received_at=arrival, source=QuoteSource.REST
    )
    assert clock.now() == arrival
    assert await broker.get_book(SYM_A) == a_book(at=traded_at, received_at=arrival)


@virtual
async def test_snapshots_say_when_the_fetch_started(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    started, arrival = clock.now(), _in(clock, 2)
    for method in ("list_open_orders", "list_fills_today", "get_holdings"):
        broker.delay(method, 2)
    async with asyncio.TaskGroup() as group:
        orders = group.create_task(broker.list_open_orders(SYM_A))
        fills = group.create_task(broker.list_fills_today(SYM_A))
        holdings = group.create_task(broker.get_holdings())
    for snapshot in (orders.result(), fills.result()):
        assert (snapshot.fetch_started_at, snapshot.server_time) == (started, arrival)
        assert snapshot.symbol == SYM_A
    assert holdings.result().as_of == started


@pytest.mark.parametrize("method", ["get_quote", "get_book"])
@virtual
async def test_an_unknown_symbol_is_rejected(clock: VirtualClock, method: str) -> None:
    with pytest.raises(BrokerRejected) as caught:
        await getattr(FakeBroker(clock), method)(SYM_A)
    assert caught.value.reject_code == "unknown_symbol"


@virtual
async def test_order_queries_pick_the_symbol_and_the_day(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    today, tomorrow = kst(D0, "10:00"), kst(D_NEXT, "10:00")
    mine, other = a_broker_order(), a_broker_order(symbol=SYM_B)
    broker.open_orders = [mine, other]
    assert (await broker.list_open_orders()).orders == (mine, other)
    assert (await broker.list_open_orders(SYM_B)).orders == (other,)

    done = a_broker_fill(last_exec_at=today)
    untimed = a_broker_fill(symbol=SYM_B, last_exec_at=None)
    later = a_broker_fill(broker_order_no="9", last_exec_at=tomorrow)
    broker.fills = [done, untimed, later]
    assert (await broker.list_fills_today()).fills == (done, untimed)
    assert (await broker.list_fills_today(SYM_A)).fills == (done,)

    old = a_broker_order(order_time=today)
    new = a_broker_order(broker_order_no="9", order_time=tomorrow)
    broker.history = [old, new]
    assert await broker.list_order_history(D0) == (old,)
    assert await broker.list_order_history(D_NEXT) == (new,)


@virtual
async def test_calls_are_recorded_with_what_was_given(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.quotes[SYM_A] = a_quote()
    deadline = _in(clock, 20)
    await broker.get_quote(SYM_A, priority=CallPriority.NORMAL, deadline_at=None)
    await clock.sleep(5)
    await broker.get_quote(SYM_A, priority=CallPriority.HIGH, deadline_at=deadline)
    await broker.list_open_orders()
    await broker.list_open_orders(SYM_A)
    await broker.list_fills_today(symbol=SYM_B)
    urgent = {"priority": CallPriority.HIGH, "deadline_at": deadline}
    assert broker.calls == [
        Call("get_quote", (SYM_A,), {}),  # 기본값을 적어 불러도 같은 호출이다
        Call("get_quote", (SYM_A,), urgent),
        Call("list_open_orders", (), {}),
        Call("list_open_orders", (SYM_A,), {}),
        Call("list_fills_today", (SYM_B,), {}),
    ]
    first, second, *_ = (call.at for call in broker.calls)
    assert first is not None
    assert second == first + timedelta(seconds=5)


# --------------------------------------------------------------------------- 브로커: 주문


@virtual
async def test_an_order_goes_from_open_to_filled(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    placed_at = clock.now()
    request = an_order_request(qty=10, limit_price=70_100)
    ack = await broker.place_order(request, deadline_at=_in(clock, 12))
    assert (ack.broker_order_no, ack.accepted_at) == ("0000001", placed_at)
    order = BrokerOrder(
        broker_order_no="0000001",
        symbol=SYM_A,
        side=Side.BUY,
        qty=10,
        price=70_100,
        remaining_qty=10,
        filled_qty=0,
        filled_amount_krw=0,
        order_time=placed_at,
    )
    assert (await broker.list_open_orders()).orders == (order,)
    assert (await broker.list_fills_today()).fills == ()

    await clock.sleep(1)
    first = broker.fill("0000001", 4, 70_000)
    assert first == BrokerFill(
        broker_order_no="0000001",
        exec_no="E000001",
        symbol=SYM_A,
        side=Side.BUY,
        order_qty=10,
        cum_filled_qty=4,
        avg_price=Decimal("70000.0000"),
        filled_amount_krw=280_000,
        last_exec_at=clock.now(),
    )
    assert (await broker.list_open_orders()).orders == (
        order.model_copy(
            update={"remaining_qty": 6, "filled_qty": 4, "filled_amount_krw": 280_000}
        ),
    )

    second = broker.fill("0000001", 6, 70_100)
    assert (second.exec_no, second.cum_filled_qty) == ("E000002", 10)
    assert (second.filled_amount_krw, second.avg_price) == (700_600, Decimal("70060.0000"))
    # 체결 조회는 주문별 누적이라 주문 하나에 행 하나다. 다 체결된 주문은 미체결에서 빠진다.
    assert (await broker.list_fills_today()).fills == (second,)
    assert (await broker.list_open_orders()).orders == ()
    assert broker.placed == [request]


@virtual
async def test_fill_refuses_what_cannot_happen(clock: VirtualClock) -> None:
    broker = FakeBroker(clock, ids=SeqIdFactory())
    order = a_broker_order(broker_order_no="7", qty=10)
    broker.open_orders = [order]
    with pytest.raises(LookupError, match="7"):
        broker.fill("8", 1, 70_000)
    for qty in (0, 11):
        with pytest.raises(ValueError, match="잔량 10"):
            broker.fill("7", qty, 70_000)
    assert (broker.open_orders, broker.fills) == ([order], [])
    assert broker.fill("7", 10, 70_000).exec_no == "00000001"  # 번호는 준 팩토리에서 나온다


@virtual
async def test_fills_add_up_from_what_the_order_already_has(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    half = {"qty": 10, "filled_qty": 4}
    known = a_broker_order(broker_order_no="7", filled_amount_krw=276_000, **half)
    unknown = a_broker_order(broker_order_no="8", filled_amount_krw=None, **half)
    untouched = a_broker_order(broker_order_no="9", qty=10, filled_amount_krw=None)
    broker.open_orders = [known, unknown, untouched]
    fill = broker.fill("7", 6, 70_000)
    assert (fill.filled_amount_krw, fill.avg_price) == (696_000, Decimal("69600.0000"))
    # 앞의 4주를 0원으로 세면 평균 단가가 조용히 틀린다.
    with pytest.raises(ValueError, match="filled_amount_krw"):
        broker.fill("8", 6, 70_000)
    assert (broker.open_orders, broker.fills) == ([unknown, untouched], [fill])
    assert broker.fill("9", 1, 70_000).filled_amount_krw == 70_000


@virtual
async def test_cancels_shrink_or_remove_the_open_order(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    order_no = (
        await broker.place_order(an_order_request(qty=10), deadline_at=_in(clock, 12))
    ).broker_order_no
    partial = a_cancel_request(orig_broker_order_no=order_no, qty=3)
    ack = await broker.cancel_order(partial, deadline_at=_in(clock, 12))
    assert (ack.broker_order_no, ack.orig_order_no, ack.canceled_qty) == ("0000002", order_no, 3)
    assert [row.remaining_qty for row in broker.open_orders] == [7]

    rest = a_cancel_request(orig_broker_order_no=order_no)
    ack = await broker.cancel_order(rest, deadline_at=_in(clock, 12))
    assert (ack.broker_order_no, ack.canceled_qty) == ("0000003", 7)
    assert broker.open_orders == []
    assert broker.canceled == [partial, rest]


@pytest.mark.parametrize(
    ("overrides", "reject_code"),
    [
        ({"orig_broker_order_no": "모르는 번호"}, "no_open_order"),
        ({"symbol": SYM_B}, "no_open_order"),
        ({"qty": 11}, "cancel_qty"),
    ],
)
@virtual
async def test_impossible_cancels_are_rejected(
    clock: VirtualClock, overrides: dict[str, object], reject_code: str
) -> None:
    broker = FakeBroker(clock)
    order = a_broker_order(broker_order_no="7", qty=10)
    broker.open_orders = [order]
    request = a_cancel_request(**{"orig_broker_order_no": "7"} | overrides)
    with pytest.raises(BrokerRejected) as caught:
        await broker.cancel_order(request, deadline_at=_in(clock, 12))
    assert caught.value.reject_code == reject_code
    assert caught.value.call_log is not None
    assert broker.open_orders == [order]
    assert broker.canceled == [request]


# --------------------------------------------------------------------------- 브로커: 대본


async def _place(broker: FakeBroker, clock: Clock, *, deadline_s: float = 12) -> object:
    return await broker.place_order(an_order_request(), deadline_at=_in(clock, deadline_s))


@virtual
async def test_an_armed_failure_is_used_once(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.fail_next("place_order", BrokerAmbiguous())
    with pytest.raises(BrokerAmbiguous) as caught:
        await _place(broker, clock)
    assert classify_order_failure(caught.value) is OrderFailureKind.UNKNOWN
    assert broker.open_orders == []
    await _place(broker, clock)
    assert [row.broker_order_no for row in broker.open_orders] == ["0000001"]
    assert len(broker.placed) == 2  # 실패한 요청도 센다


@virtual
async def test_failures_queue_up_and_carry_their_own_call_log(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.fail_next("place_order", BrokerNotSent(), times=2)
    broker.fail_next("place_order", BrokerRejected("no_cash", "잔고 부족"))
    broker.delay("place_order", 0.25)
    for kind, delivery, broker_code in (
        (BrokerNotSent, Delivery.NOT_SENT, None),
        (BrokerNotSent, Delivery.NOT_SENT, None),  # 같은 오류의 되풀이에 앞의 기록이 남지 않는다
        (BrokerRejected, Delivery.RESPONDED, "no_cash"),
    ):
        started = clock.now()
        with pytest.raises(kind) as caught:
            await _place(broker, clock)
        assert caught.value.call_log == BrokerCallLog(
            at=started,
            api_id="fake:place_order",
            lane=CallLane.ORDER,
            delivery=delivery,
            broker_code=broker_code,
            error_kind=kind.code,
            elapsed_ms=250,
        )


@virtual
async def test_a_given_call_log_is_kept(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    error = BrokerAmbiguous(http_status=502)
    given = BrokerCallLog(
        at=clock.now(), api_id="x", lane=CallLane.ORDER, delivery=Delivery.AMBIGUOUS, elapsed_ms=1
    )
    error.call_log = given
    broker.fail_next("cancel_order", error)
    with pytest.raises(BrokerAmbiguous) as caught:
        await broker.cancel_order(a_cancel_request(), deadline_at=_in(clock, 12))
    assert caught.value.call_log is given


@virtual
async def test_accepted_orders_and_cancels_carry_a_call_log(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.delay("place_order", 0.25)
    started = clock.now()
    ack = await broker.place_order(an_order_request(), deadline_at=_in(clock, 12))
    assert ack.call == BrokerCallLog(
        at=started,
        api_id="fake:place_order",
        lane=CallLane.ORDER,
        delivery=Delivery.RESPONDED,
        http_status=200,
        elapsed_ms=250,
    )
    request = a_cancel_request(orig_broker_order_no=ack.broker_order_no)
    canceled = await broker.cancel_order(request, deadline_at=_in(clock, 12))
    assert canceled.call is not None
    assert (canceled.call.api_id, canceled.call.elapsed_ms) == ("fake:cancel_order", 0)


@virtual
async def test_delays_run_on_the_clock(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    started = clock.now()
    broker.delay("get_cash", 3)
    await broker.get_cash()
    assert seconds_between(started, clock.now()) == 3
    broker.delay("get_cash", 0)
    await broker.get_cash()
    assert seconds_between(started, clock.now()) == 3


_ARGS: Final[dict[str, tuple[object, ...]]] = {
    "place_order": (an_order_request(),),
    "cancel_order": (a_cancel_request(orig_broker_order_no="7"),),
    "get_quote": (SYM_A,),
    "get_book": (SYM_A,),
    "get_minute_bars": (SYM_A, 1),
    "get_daily_bars": (SYM_A, 1),
    "list_instruments": (Market.KOSPI,),
    "list_order_history": (D0,),
}
_WITH_DEADLINE: Final = sorted(
    name
    for name in get_protocol_members(BrokerPort)
    if "deadline_at" in inspect.signature(getattr(BrokerPort, name)).parameters
)


@pytest.mark.parametrize("method", _WITH_DEADLINE)
@virtual
async def test_an_expired_deadline_never_reaches_the_broker(
    clock: VirtualClock, method: str
) -> None:
    broker = FakeBroker(clock)
    order = a_broker_order(broker_order_no="7")
    broker.open_orders = [order]
    broker.fail_next(method, BrokerAmbiguous())
    gate = broker.gate(method)
    with pytest.raises(BrokerNotSent) as caught:
        await getattr(broker, method)(*_ARGS.get(method, ()), deadline_at=clock.now())
    assert caught.value.cause_kind == "limiter_timeout"
    # 호출 기록은 주문과 취소의 오류에만 붙는다.
    assert (caught.value.call_log is not None) is (method in ("place_order", "cancel_order"))
    assert (gate.waiting, broker.open_orders) == (0, [order])
    # 닿지 않은 호출은 준비해 둔 실패를 쓰지 않는다. 다음에 닿은 호출이 쓴다.
    gate.release()
    with pytest.raises(BrokerAmbiguous):
        await getattr(broker, method)(*_ARGS.get(method, ()), deadline_at=_in(clock, 1))


@pytest.mark.parametrize(
    ("delay_s", "accepted"),
    [(1.9, True), (2, True), (2.1, False), (30, False)],  # 완료와 기한이 겹치면 결과가 이긴다
)
@virtual
async def test_an_answer_later_than_the_deadline_is_ambiguous(
    clock: VirtualClock, delay_s: float, accepted: bool
) -> None:
    broker = FakeBroker(clock)
    broker.delay("place_order", delay_s)
    started = clock.now()
    if accepted:
        await _place(broker, clock, deadline_s=2)
    else:
        with pytest.raises(BrokerAmbiguous):
            await _place(broker, clock, deadline_s=2)
    assert seconds_between(started, clock.now()) == min(delay_s, 2)
    assert len(broker.open_orders) == accepted


@virtual
async def test_a_handler_replaces_the_default_answer(clock: VirtualClock) -> None:
    async def quote(symbol: str, **given: object) -> object:
        return a_quote(symbol=symbol, price=100 if given else 200)

    broker = FakeBroker(clock)
    broker.on("get_quote", quote)
    broker.on("get_cash", lambda: a_cash_balance(deposit_krw=1))
    # 받은 값에는 손대지 않는다. 시각을 다시 찍지도 않는다.
    assert await broker.get_quote(SYM_B) == a_quote(symbol=SYM_B, price=200)
    urgent = await broker.get_quote(SYM_B, priority=CallPriority.HIGH)
    assert urgent == a_quote(symbol=SYM_B, price=100)
    assert await broker.get_cash() == a_cash_balance(deposit_krw=1)
    broker.fail_next("get_cash", BrokerNotSent())
    with pytest.raises(BrokerNotSent):  # 준비해 둔 실패가 먼저다
        await broker.get_cash()


@virtual
async def test_hooks_run_first_and_may_stop_the_call(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    seen: list[tuple[str, int, int]] = []
    broker.hook(
        "place_order", lambda call: seen.append(("첫째", len(broker.calls), len(call.args)))
    )
    broker.hook("place_order", lambda _call: seen.append(("둘째", len(broker.placed), 0)))
    await _place(broker, clock)
    assert seen == [("첫째", 1, 1), ("둘째", 1, 0)]  # 기록이 먼저 남는다
    assert len(broker.open_orders) == 1

    cell = ProcessCell()
    broker.hook("place_order", lambda _call: cell.die("보내기 직전"))
    broker.fail_next("place_order", BrokerNotSent())
    gate = broker.gate("place_order")
    with pytest.raises(SimulatedCrash, match="보내기 직전"):
        await _place(broker, clock)
    assert (gate.waiting, len(broker.open_orders), len(broker.calls)) == (0, 1, 2)


@virtual
async def test_a_gate_holds_calls_until_released(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.delay("get_cash", 1)
    gate = broker.gate("get_cash")
    assert broker.gate("get_cash") is gate
    done: list[tuple[int, datetime]] = []

    async def caller(n: int) -> None:
        await broker.get_cash()
        done.append((n, clock.now()))

    async with asyncio.TaskGroup() as group:
        for n in range(3):
            group.create_task(caller(n))
        await clock.sleep(60)  # 관문에는 타이머가 없다. 시간이 흘러도 풀리지 않는다
        assert (gate.waiting, done) == (3, [])
        await broker.get_holdings()  # 다른 메서드는 지나간다
        first = _in(clock, 1)  # 지연은 관문을 지난 뒤에 시작한다
        gate.release(1)
        assert gate.waiting == 2  # 풀린 호출은 아직 깨어나지 않았어도 세지 않는다
        await clock.sleep(5)
        assert done == [(0, first)]
        rest = _in(clock, 1)
        gate.release()
    assert done == [(0, first), (1, rest), (2, rest)]
    assert broker.gate("get_cash") is not gate  # 관문이 없어졌었다


@virtual
async def test_an_old_gate_does_not_open_the_next_one(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    old = broker.gate("place_order")
    old.release()
    gate = broker.gate("place_order")
    old.release()  # 이미 없어진 관문이다. 정리 코드가 한 번 더 부를 수 있다
    async with asyncio.TaskGroup() as group:
        group.create_task(_place(broker, clock))
        await clock.sleep(1)
        assert (gate.waiting, broker.open_orders) == (1, [])
        gate.release()
    assert len(broker.open_orders) == 1
    await _place(broker, clock)  # 관문이 하나도 남지 않았다
    assert len(broker.open_orders) == 2


@virtual
async def test_a_cancelled_caller_leaves_the_gate(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    gate = broker.gate("place_order")
    async with asyncio.TaskGroup() as group:
        quitter = group.create_task(_place(broker, clock))
        group.create_task(_place(broker, clock))
        await clock.sleep(1)
        quitter.cancel()
        assert gate.waiting == 1  # 취소된 호출은 아직 깨어나지 않았어도 세지 않는다
        for count in (0, 2):
            with pytest.raises(ValueError, match="1개"):
                gate.release(count)
        gate.release()
    assert quitter.cancelled()
    assert (len(broker.placed), len(broker.open_orders)) == (2, 1)


@virtual
async def test_a_turn_that_comes_after_the_deadline_is_not_used(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    causes: list[str | None] = []

    async def late() -> None:
        with pytest.raises(BrokerNotSent) as caught:
            await _place(broker, clock, deadline_s=2)
        causes.append(caught.value.cause_kind)

    gate = broker.gate("place_order")
    async with asyncio.TaskGroup() as group:
        group.create_task(late())
        await clock.sleep(3)
        gate.release()
    assert causes == ["limiter_timeout"]
    assert broker.open_orders == []


@virtual
async def test_an_order_is_checked_once_right_before_it_goes_out(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.delay("place_order", 2)
    gate = broker.gate("place_order")
    running = True
    asked: list[datetime] = []
    outcomes: list[str | None] = []

    def may_send() -> bool:
        asked.append(clock.now())
        return running

    async def submit() -> None:
        try:
            ack = await broker.place_order(
                an_order_request(), deadline_at=_in(clock, 12), may_send=may_send
            )
            outcomes.append(ack.broker_order_no)
        except BrokerNotSent as error:
            outcomes.append(error.cause_kind)

    async with asyncio.TaskGroup() as group:
        for _ in range(2):
            group.create_task(submit())
        await clock.sleep(1)
        assert asked == []  # 차례를 기다리는 동안에는 묻지 않는다
        first_turn = clock.now()
        gate.release(1)
        await clock.sleep(1)
        running = False  # 첫 주문은 이미 나가서 응답만 기다리고, 둘째는 아직 차례를 기다린다
        gate.release()
    assert outcomes == [NOT_SENT_GATE_CLOSED, "0000001"]
    assert asked == [first_turn, first_turn + timedelta(seconds=1)]
    assert len(broker.open_orders) == 1


@virtual
async def test_an_order_held_back_does_not_reach_the_broker(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    broker.fail_next("place_order", BrokerAmbiguous())
    request, deadline = an_order_request(), _in(clock, 12)
    with pytest.raises(BrokerNotSent) as caught:
        await broker.place_order(request, deadline_at=deadline, may_send=lambda: False)
    assert caught.value.call_log is not None
    assert (broker.placed, broker.open_orders) == ([request], [])
    with pytest.raises(BrokerAmbiguous):  # 준비해 둔 실패는 나간 주문이 쓴다
        await broker.place_order(request, deadline_at=deadline, may_send=lambda: True)


@pytest.mark.parametrize(
    "misuse",
    [
        lambda broker: broker.fail_next("place_orders", BrokerNotSent()),
        lambda broker: broker.delay("place_orders", 1),
        lambda broker: broker.on("place_orders", lambda: None),
        lambda broker: broker.hook("place_orders", lambda _call: None),
        lambda broker: broker.gate("place_orders"),
    ],
    ids=["fail_next", "delay", "on", "hook", "gate"],
)
@virtual
async def test_a_misspelled_method_is_refused(
    clock: VirtualClock, misuse: Callable[[FakeBroker], object]
) -> None:
    with pytest.raises(AttributeError, match="place_orders"):
        misuse(FakeBroker(clock))


@virtual
async def test_impossible_scripts_are_refused(clock: VirtualClock) -> None:
    broker = FakeBroker(clock)
    with pytest.raises(ValueError, match="times"):
        broker.fail_next("get_cash", BrokerNotSent(), times=0)
    with pytest.raises(ValueError, match="음수"):
        broker.delay("get_cash", -1)


# --------------------------------------------------------------------------- 실시간


@pytest.mark.parametrize(
    ("emit", "value", "sink"),
    [
        ("emit_quote", a_quote(), "on_quote"),
        ("emit_book", a_book(), "on_book"),
        ("emit_order_event", an_order_event(), "on_order_event"),
        ("emit_balance_event", a_balance_event(), "on_balance_event"),
        (
            "emit_session",
            SessionEvent(phase=SessionPhase.CONTINUOUS, code="3", received_at=kst(D0, "09:00")),
            "on_session_code",
        ),
        (
            "emit_vi",
            ViEvent(symbol=SYM_A, state=ViState.TRIGGERED, received_at=kst(D0, "09:00")),
            "on_vi",
        ),
    ],
)
@virtual
async def test_emitted_events_reach_their_sink(emit: str, value: object, sink: str) -> None:
    realtime, sinks = FakeRealtime(), PortSpy(RealtimeSinks, **{sink: None})
    with pytest.raises(AssertionError, match="start"):
        getattr(realtime, emit)(value)
    await realtime.start(sinks.as_port())
    getattr(realtime, emit)(value)
    assert sinks.calls() == [Call(sink, (value,), {})]


@virtual
async def test_state_changes_are_reported_with_both_ends() -> None:
    realtime = FakeRealtime()
    with pytest.raises(AssertionError, match="start"):
        realtime.set_state(WsState.LIVE)
    await realtime.stop()  # 시작하기 전에 멈춰도 된다
    assert realtime.state() is WsState.DISCONNECTED

    first, second = (PortSpy(RealtimeSinks, on_state_change=None) for _ in range(2))
    await realtime.start(first.as_port())
    await realtime.start(second.as_port())  # 두 번째 시작은 무시한다
    assert realtime.sinks is first.as_port()
    realtime.set_state(WsState.LIVE)
    assert realtime.state() is WsState.LIVE
    realtime.set_state(WsState.BACKOFF, "끊김")
    await realtime.stop()
    await realtime.stop()
    assert realtime.state() is WsState.CLOSED
    assert [call.args for call in first.calls()] == [
        (WsState.DISCONNECTED, WsState.LIVE, None),
        (WsState.LIVE, WsState.BACKOFF, "끊김"),
        (WsState.BACKOFF, WsState.CLOSED, "stop"),
    ]
    assert second.calls() == []


@pytest.mark.parametrize(
    ("state", "registered"),
    [
        (None, (SYM_A, SYM_B)),  # 상태를 정하지 않은 테스트에서는 전부 받아들인다
        (WsState.LIVE, (SYM_A, SYM_B)),
        (WsState.BACKOFF, ()),
        (WsState.CLOSED, ()),
    ],
)
@virtual
async def test_plans_are_registered_only_while_connected(
    state: WsState | None, registered: tuple[str, ...]
) -> None:
    realtime = FakeRealtime()
    await realtime.start(PortSpy(RealtimeSinks, on_state_change=None).as_port())
    if state is not None:
        realtime.set_state(state)
    plan = WatchPlan(p0_holdings=(SYM_A,), p2_candidates=(SYM_B, SYM_C), max_symbols=2)
    report = await realtime.set_subscriptions(plan)
    assert report == WatchReport(registered=registered, dropped=(SYM_C,))
    assert realtime.plans == [plan]


# --------------------------------------------------------------------------- 소켓


@virtual
async def test_frames_flow_both_ways(clock: VirtualClock) -> None:
    connector = FakeWsConnector()
    connection = await connector.connect("wss://test/ws", open_timeout_s=5)
    assert connector.connections == [connection]
    assert connection.url == "wss://test/ws"
    await connection.send("보냄")
    assert connection.sent == ["보냄"]
    connection.push("하나")
    connection.push("둘")
    assert [await connection.recv(), await connection.recv()] == ["하나", "둘"]
    async with asyncio.TaskGroup() as group:
        waiting = group.create_task(connection.recv())
        await clock.sleep(600)  # 프레임이 없으면 시간이 흘러도 끝나지 않는다
        assert not waiting.done()
        connection.push("셋")
    assert waiting.result() == "셋"


@virtual
async def test_a_dropped_connection_wakes_the_reader(clock: VirtualClock) -> None:
    connection = FakeWsConnection()
    outcomes: list[tuple[int | None, bool]] = []

    async def read() -> None:
        with pytest.raises(WsClosed) as caught:
            await connection.recv()
        outcomes.append((caught.value.close_code, caught.value.clean))

    async with asyncio.TaskGroup() as group:
        group.create_task(read())
        await clock.sleep(1)
        connection.drop()
    connection.drop()
    await read()
    with pytest.raises(WsClosed):
        await connection.send("늦은 전송")
    assert outcomes == [(1006, False), (1006, False)]
    assert (connection.sent, connection.closed) == ([], None)  # 이쪽에서 닫은 것이 아니다
    with pytest.raises(AssertionError):
        connection.push("늦은 프레임")


@virtual
async def test_frames_not_read_before_the_drop_are_lost() -> None:
    connection = FakeWsConnection()
    connection.push("읽지 않은 프레임")
    connection.drop()
    with pytest.raises(WsClosed):
        await connection.recv()


@virtual
async def test_closing_is_idempotent_and_clean() -> None:
    connection = FakeWsConnection()
    await connection.close(1001, "끝")
    await connection.close()
    assert connection.closed == (1001, "끝")
    with pytest.raises(WsClosed) as caught:
        await connection.recv()
    assert (caught.value.close_code, caught.value.reason, caught.value.clean) == (1001, "끝", True)

    dropped = FakeWsConnection()
    dropped.drop()
    await dropped.close()  # 끊긴 뒤의 정리도 예외를 내지 않는다
    assert dropped.closed == (1000, "")


@virtual
async def test_connection_attempts_fail_in_order() -> None:
    connector = FakeWsConnector()
    connector.fail_next(WsClosed(None, "거절", clean=False))
    connector.fail_next(WsClosed(1013, "나중에", clean=False))
    for reason in ("거절", "나중에"):
        with pytest.raises(WsClosed) as caught:
            await connector.connect("wss://test/ws", open_timeout_s=5)
        assert caught.value.reason == reason
    assert connector.connections == []
    await connector.connect("wss://test/ws", open_timeout_s=5)
    assert len(connector.connections) == 1


# --------------------------------------------------------------------------- 판단 모델


@pytest.mark.parametrize(
    ("step", "status", "seconds"),
    [
        pytest.param(hold(), DecisionStatus.OK, 8, id="hold"),
        pytest.param(decide(enter_decision, latency_s=0), DecisionStatus.OK, 0, id="decide"),
        pytest.param(fail(DecisionStatus.REFUSED), DecisionStatus.REFUSED, 1, id="fail"),
        pytest.param(
            fail(DecisionStatus.API_ERROR, latency_s=3), DecisionStatus.API_ERROR, 3, id="slow-fail"
        ),
        pytest.param(hang(), DecisionStatus.TIMEOUT, 45, id="hang"),
        pytest.param(hold(latency_s=45), DecisionStatus.OK, 45, id="just-in-time"),
        pytest.param(hold(latency_s=46), DecisionStatus.TIMEOUT, 45, id="too-late"),
        pytest.param(
            fail(DecisionStatus.REFUSED, latency_s=46), DecisionStatus.TIMEOUT, 45, id="late-fail"
        ),
    ],
)
@virtual
async def test_each_step_answers_in_its_time(
    clock: VirtualClock, step: Step, status: DecisionStatus, seconds: int
) -> None:
    request = a_cycle_request(deadline_s=45.0)
    model = ScriptedDecisionModel(clock, [step], name="scripted:test")
    started = clock.now()
    outcome = await model.decide_cycle(request)
    assert seconds_between(started, clock.now()) == seconds
    assert (outcome.status, outcome.model_name, outcome.error) == (status, "scripted:test", None)
    assert (outcome.value is not None) == (status is DecisionStatus.OK)
    [call] = outcome.calls
    assert call == ModelCall(
        run_id=request.run_id,
        provider="scripted",
        model="scripted:test",
        status=status,
        latency_ms=seconds * 1000,
        started_at=started,
        finished_at=clock.now(),
        prompt_version="scripted",
        schema_version="scripted",
        request_hash=call.request_hash,
        user_text=call.user_text,
        response_text=None if outcome.value is None else outcome.value.model_dump_json(),
    )
    assert (model.requests, model.errors, model.name) == ([request], [], "scripted:test")


def _raising(_request: CycleRequest) -> CycleDecision:
    raise LookupError("후보가 없다")


def _returning_none(_request: CycleRequest) -> Any:
    return None


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        pytest.param(decide(_raising), "LookupError: 후보가 없다", id="fn-raises"),
        pytest.param(decide(_returning_none), "ValidationError", id="fn-returns-none"),
        pytest.param(crash(), "on_crash", id="crash-without-a-killer"),
    ],
)
@virtual
async def test_a_broken_script_is_an_internal_error(
    clock: VirtualClock, step: Step, expected: str
) -> None:
    model = ScriptedDecisionModel(clock, [step])
    outcome = await model.decide_cycle(a_cycle_request())
    assert (outcome.status, outcome.value) == (DecisionStatus.INTERNAL_ERROR, None)
    [error] = model.errors
    assert expected in error
    assert outcome.error is not None
    assert error.startswith(outcome.error)


@virtual
async def test_a_crash_step_kills_the_process_at_once(clock: VirtualClock) -> None:
    cell = ProcessCell()
    model = ScriptedDecisionModel(clock, [crash()])
    model.on_crash = cell.die  # 셀은 모델보다 나중에 만들어질 수 있다
    started = clock.now()
    with pytest.raises(SimulatedCrash):
        await model.decide_cycle(a_cycle_request())
    assert not cell.alive
    assert clock.now() == started
    assert (len(model.requests), model.errors) == (1, [])


@virtual
async def test_timed_steps_come_before_the_queue_and_the_default(clock: VirtualClock) -> None:
    model = ScriptedDecisionModel(
        clock,
        [fail(DecisionStatus.REFUSED)],
        at={"10:05": fail(DecisionStatus.TRUNCATED)},
        default=fail(DecisionStatus.DISABLED),
    )
    model.push(fail(DecisionStatus.EMPTY_OUTPUT))
    model.at["10:10"] = fail(DecisionStatus.API_ERROR)  # 실행 중에 더한다
    statuses = []
    for asked_at in ("10:05", "10:05:30", "10:10", "10:11", "10:12"):
        context = a_cycle_context(as_of=kst(D0, asked_at))
        outcome = await model.decide_cycle(a_cycle_request(context=context))
        statuses.append(outcome.status)
    assert statuses == [
        DecisionStatus.TRUNCATED,
        DecisionStatus.REFUSED,  # 그 분의 단계는 한 번만 쓴다
        DecisionStatus.API_ERROR,
        DecisionStatus.EMPTY_OUTPUT,
        DecisionStatus.DISABLED,
    ]
    assert model.at == {}


@virtual
async def test_the_model_holds_when_nothing_is_scripted(clock: VirtualClock) -> None:
    model = ScriptedDecisionModel(clock)
    request = a_cycle_request()
    assert (await model.decide_cycle(request)).value == hold_decision(request)
    assert not model.closed
    await model.aclose()
    assert model.closed
    # 재시작한 화신이 같은 모델을 이어 쓴다. 닫혔다고 입을 다물면 그 뒤의 사이클이 전부 실패다.
    assert (await model.decide_cycle(request)).status is DecisionStatus.OK
    assert model.requests == [request, request]


@pytest.mark.parametrize(
    "wrong",
    [
        lambda: Step("decide"),
        lambda: Step("hang", fn=hold_decision),
        lambda: Step("fail"),
        lambda: Step("crash", status=DecisionStatus.TIMEOUT),
        lambda: hold(latency_s=-1),
    ],
    ids=["decide-without-fn", "hang-with-fn", "fail-without-status", "crash-with-status", "past"],
)
def test_impossible_steps_are_refused(wrong: Callable[[], Step]) -> None:
    with pytest.raises(ValueError, match=r"단계에만|음수"):
        wrong()


def _busy_context() -> CycleContext:
    """보유 둘(`H01` = `SYM_B`, `H02` = `SYM_C`)과 후보 둘(`C01` = `SYM_A`, `C02` = `SYM_C`)."""
    [held], [candidate] = a_cycle_context().holdings, a_cycle_context().candidates
    return a_cycle_context(
        holdings=(held, held.model_copy(update={"slot": "H02", "symbol": SYM_C})),
        candidates=(candidate, candidate.model_copy(update={"slot": "C02", "symbol": SYM_C})),
    )


HOLD, EXIT = HoldingActionKind.HOLD, HoldingActionKind.EXIT


@pytest.mark.parametrize(
    ("decision_of", "actions", "entries"),
    [
        pytest.param(hold_decision, {"H01": HOLD, "H02": HOLD}, [], id="hold"),
        pytest.param(enter_decision, {"H01": HOLD, "H02": HOLD}, ["C01"], id="enter-first"),
        pytest.param(
            lambda request: enter_decision(request, symbol=SYM_C),
            {"H01": HOLD, "H02": HOLD},
            ["C02"],
            id="enter-symbol",
        ),
        pytest.param(exit_decision, {"H01": EXIT, "H02": HOLD}, [], id="exit-first"),
        pytest.param(
            lambda request: exit_decision(request, symbol=SYM_C),
            {"H01": HOLD, "H02": EXIT},
            [],
            id="exit-symbol",
        ),
    ],
)
def test_ready_made_decisions_are_valid_and_cover_every_holding(
    decision_of: Callable[[CycleRequest], CycleDecision],
    actions: dict[str, HoldingActionKind],
    entries: list[str],
) -> None:
    request = a_cycle_request(context=_busy_context())
    decision = decision_of(request)
    assert CycleDecision.model_validate_json(decision.model_dump_json()) == decision
    assert decision.snapshot_id == request.snapshot_token
    assert decision.market_view is request.context.market.regime
    assert len(decision.holdings) == len(actions)
    assert {item.slot: item.action for item in decision.holdings} == actions
    assert [item.slot for item in decision.entries] == entries
    assert (decision.no_entry_reason_ko is None) == bool(entries)


def test_ready_made_decisions_take_overrides() -> None:
    request = a_cycle_request(context=_busy_context())
    [entry] = enter_decision(request, size_bucket="full", stop_loss_pct=2.5).entries
    assert (entry.size_bucket, entry.stop_loss_pct) == (SizeBucket.FULL, 2.5)
    tightened = exit_decision(
        request, symbol=SYM_C, action=HoldingActionKind.TIGHTEN_STOP, new_stop_loss_pct=1.5
    )
    chosen = next(item for item in tightened.holdings if item.slot == "H02")
    assert (chosen.action, chosen.new_stop_loss_pct) == (HoldingActionKind.TIGHTEN_STOP, 1.5)


@pytest.mark.parametrize(
    ("make", "error", "message"),
    [
        (lambda r: enter_decision(r, symbol=SYM_B), LookupError, f"{SYM_A}.*{SYM_C}"),
        (lambda r: exit_decision(r, symbol=SYM_A), LookupError, f"{SYM_B}.*{SYM_C}"),
        (lambda r: enter_decision(r, stop_loss=3.0), TypeError, "stop_loss"),
        (lambda r: exit_decision(r, reason="이유"), TypeError, "reason"),
    ],
    ids=["not-a-candidate", "not-a-holding", "unknown-entry-field", "unknown-action-field"],
)
def test_impossible_decisions_are_refused(
    make: Callable[[CycleRequest], object], error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        make(a_cycle_request(context=_busy_context()))


def test_there_is_nothing_to_pick_from_empty_tables() -> None:
    empty = a_cycle_request(context=a_cycle_context(holdings=(), candidates=()))
    assert hold_decision(empty).holdings == []
    for make in (enter_decision, exit_decision):
        with pytest.raises(LookupError):
            make(empty)


def test_the_ready_made_entry_is_the_documented_one() -> None:
    """e2e의 수량과 손실 한도가 이 값에 맞춰져 있다. 바꾸면 다른 패키지의 시나리오가 틀어진다."""
    [entry] = enter_decision(a_cycle_request()).entries
    assert entry.model_dump(exclude={"slot", "thesis_ko", "invalidation_ko"}) == {
        "conviction": Conviction.HIGH,
        "size_bucket": SizeBucket.HALF,
        "entry_style": EntryStyle.MARKETABLE_LIMIT,
        "stop_loss_pct": 3.0,
        "take_profit_pct": 7.0,
        "expected_move_pct": 5.0,
        "max_hold_days": 1,
        "evidence": [EvidenceTag.MOMENTUM],
    }


def test_the_ready_made_entry_passes_the_default_limits(
    make_settings: Callable[..., TraderSettings],
) -> None:
    settings, request = make_settings(), a_cycle_request()
    [entry] = enter_decision(request).entries
    stop, target, move = (
        Decimal(str(value))
        for value in (entry.stop_loss_pct, entry.take_profit_pct, entry.expected_move_pct)
    )
    cost = request.context.cost.typical_round_trip_pct
    ranks = list(Conviction)
    assert ranks.index(entry.conviction) >= ranks.index(settings.risk_min_conviction)
    assert settings.risk_min_stop_pct <= stop <= settings.risk_max_stop_pct
    assert target / stop >= settings.risk_min_rr
    assert target >= settings.risk_tp_cost_mult * cost
    assert move >= settings.risk_edge_cost_mult * cost
    assert entry.max_hold_days <= settings.risk_max_hold_days


# --------------------------------------------------------------------------- 알림·이벤트·원장


@virtual
async def test_drafts_are_kept_once_per_chat(clock: VirtualClock) -> None:
    notifier = RecordingNotifier()
    first, again, other, private = (
        a_notification_draft(),
        a_notification_draft(text_html="같은 키의 다른 글"),
        a_notification_draft(dedupe_key="test:2"),
        a_notification_draft(chat_id=7),
    )
    added = [await notifier.enqueue(TX, draft) for draft in (first, again, other, private)]
    assert added == [1, 0, 1, 1]
    assert notifier.drafts == [first, other, private]
    assert await notifier.flush(clock.now()) == 0
    assert notifier.flushed == 1


@virtual
async def test_a_disabled_notifier_keeps_nothing() -> None:
    notifier = RecordingNotifier(enabled=False)
    assert await notifier.enqueue(TX, a_notification_draft()) == 0
    assert notifier.drafts == []


def _stream_live() -> EventPayload:
    return BrokerStreamState(from_state=WsState.CONNECTING, to_state=WsState.LIVE)


def _position(symbol: str = SYM_A) -> EventPayload:
    return PositionUpdated(symbol=symbol, position_id="pos", qty=1, avg_cost=Decimal(70_000))


@virtual
async def test_recorded_events_look_like_stored_ones(clock: VirtualClock) -> None:
    events = RecordingEvents(clock)
    assert await events.append(TX, an_event(_stream_live())) == 1
    await clock.sleep(1)
    assert await events.append(TX, an_event(_position())) == 2
    assert events.records[1] == an_event_record(_position(), id=2, ts=clock.now())
    assert events.log().payloads("position.updated") == [_position()]
    assert events.log().types() == ["broker.stream_state", "position.updated"]


@virtual
async def test_events_are_delivered_in_order_on_drain(clock: VirtualClock) -> None:
    bus = DirectBus()
    events = RecordingEvents(clock, bus)
    seen: list[tuple[str, int]] = []

    async def everything(record: EventRecord) -> None:
        seen.append(("전부", record.id))

    async def positions(record: EventRecord) -> None:
        seen.append(("포지션", record.id))
        if record.id == 2:
            await events.append(TX, an_event(_position(SYM_B)))

    subscription = bus.subscribe([], everything, name="everything")
    assert _surface(type(subscription), Subscription) == _surface(Subscription, Subscription)
    assert subscription.name == "everything"
    bus.subscribe(["position"], positions, name="positions")
    await events.append(TX, an_event(_stream_live()))
    await events.append(TX, an_event(_position()))
    assert bus.published == events.records
    assert seen == []  # publish는 쌓기만 한다
    await bus.drain()
    # 핸들러가 새로 낸 3번도 같은 drain에서 전한다.
    assert seen == [("전부", 1), ("전부", 2), ("포지션", 2), ("전부", 3), ("포지션", 3)]
    await bus.drain()
    assert len(seen) == 5


@virtual
async def test_one_subscriber_does_not_break_another() -> None:
    bus = DirectBus()
    seen: list[int] = []
    boom = RuntimeError("구독자의 실수")

    async def broken(_record: EventRecord) -> None:
        raise boom

    async def working(record: EventRecord) -> None:
        seen.append(record.id)

    bus.subscribe(["position"], broken, name="broken")
    bus.subscribe(["position"], working, name="working")
    bus.publish(an_event_record(_position(), id=5))
    await bus.drain()
    assert (seen, bus.errors) == ([5], [boom])

    async def dying(_record: EventRecord) -> None:
        raise SimulatedCrash("전원")

    bus.subscribe(["broker"], dying, name="dying")
    bus.publish(an_event_record(_stream_live(), id=6))
    with pytest.raises(SimulatedCrash):  # 프로세스의 죽음은 구독자의 실수가 아니다
        await bus.drain()


@virtual
async def test_only_live_subscriptions_hear_an_event() -> None:
    bus = DirectBus()
    heard: list[tuple[str, int]] = []

    def listen(name: str) -> Subscription:
        async def note(record: EventRecord) -> None:
            heard.append((name, record.id))

        return bus.subscribe(["position"], note, name=name)

    leaver = listen("떠난")
    bus.publish(an_event_record(_position(), id=1))
    listen("늦은")  # 먼저 발행된 것은 받지 못한다
    await leaver.aclose()
    await leaver.aclose()
    await bus.drain()
    assert heard == []
    bus.publish(an_event_record(_position(), id=2))
    await bus.drain()
    assert heard == [("늦은", 2)]

    bus.publish(an_event_record(_position(), id=3))
    await bus.aclose()
    await bus.aclose()
    bus.publish(an_event_record(_position(), id=4))  # 닫힌 뒤의 발행은 버린다
    await bus.drain()
    assert heard == [("늦은", 2)]
    assert [record.id for record in bus.published] == [1, 2, 3]


@virtual
async def test_the_bus_refuses_what_the_real_one_refuses() -> None:
    async def ignore(_record: EventRecord) -> None: ...

    bus = DirectBus()
    with pytest.raises(ContractError, match="positions"):
        bus.subscribe(["position", "positions"], ignore, name="오타")
    first = bus.subscribe(["position"], ignore, name="하나")
    with pytest.raises(ContractError, match="하나"):
        bus.subscribe(["order"], ignore, name="하나")
    await first.aclose()
    bus.subscribe(["order"], ignore, name="하나")  # 끝난 구독의 이름은 다시 쓴다
    await bus.aclose()
    with pytest.raises(ContractError, match="늦은"):
        bus.subscribe(["order"], ignore, name="늦은")


@virtual
async def test_the_spy_fails_the_chosen_write_before_it_starts(
    clock: VirtualClock, open_db: Callable[[Clock], AbstractAsyncContextManager[DatabasePort]]
) -> None:
    async with open_db(clock) as inner:
        kv, db = SqliteKvRepo(inner), SpyDatabase(inner)
        started: list[str] = []

        async def put(key: str, **flags: bool) -> str:
            async def write(tx: Tx) -> str:
                started.append(key)
                await kv.put(tx, "test", key, 1)
                if key == "undone":
                    raise RuntimeError("fn의 실패")
                return key

            return await db.write(write, **flags)

        db.fail_write(2, LedgerUnavailableError("디스크가 가득 찼다"))
        db.fail_write(4, SimulatedCrash("전원"))
        assert await put("first", durable=True) == "first"
        with pytest.raises(LedgerUnavailableError, match="디스크"):
            await put("second", critical=True)
        with pytest.raises(RuntimeError, match="fn의 실패"):
            await put("undone")
        with pytest.raises(SimulatedCrash):
            await put("fourth")
        await put("fifth", durable=True, critical=True)
        with pytest.raises(ValueError, match="이미 지났다"):
            db.fail_write(5, LedgerUnavailableError())
        assert started == ["first", "undone", "fifth"]
        assert sorted(await kv.items("test")) == ["fifth", "first"]
    assert db.writes == [
        WriteCall(durable=True, critical=False, ok=True),
        WriteCall(durable=False, critical=True, ok=False),
        WriteCall(durable=False, critical=False, ok=False),
        WriteCall(durable=False, critical=False, ok=False),
        WriteCall(durable=True, critical=True, ok=True),
    ]


@virtual
async def test_the_spy_passes_everything_on() -> None:
    async def fn(_tx: Tx) -> str:
        return "안쪽이 부른다"

    inner = PortSpy(DatabasePort, write="안쪽의 결과")
    result = await SpyDatabase(inner.as_port()).write(fn, durable=True, critical=True)
    assert result == "안쪽의 결과"
    assert inner.calls() == [Call("write", (fn,), {"durable": True, "critical": True})]


# --------------------------------------------------------------------------- Telegram

TOKEN: Final = "123456:not-a-real-token"


def _bot(telegram: FakeTelegram, *, token: str = TOKEN) -> httpx.AsyncClient:
    transport: Any = telegram
    return httpx.AsyncClient(transport=transport, base_url=f"https://telegram.test/bot{token}/")


async def _ask(bot: httpx.AsyncClient, method: str, **body: object) -> Any:
    response = await bot.post(method, json=body)
    answer = response.json()
    assert (response.status_code, answer["ok"]) == (200, True), answer
    return answer["result"]


def _keyboard(*rows: list[tuple[str, str]]) -> dict[str, object]:
    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": data} for label, data in row] for row in rows
        ]
    }


@virtual
async def test_a_long_poll_ends_the_moment_a_message_arrives(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    started = clock.now()
    async with _bot(telegram) as bot, asyncio.TaskGroup() as group:
        poll = group.create_task(_ask(bot, "getUpdates", offset=0, timeout=50))
        await clock.sleep(20)
        assert not poll.done()
        update_id = telegram.say("/status", age_s=90)
        [update] = await poll
        assert seconds_between(started, clock.now()) == 20
    assert update_id == 10_000
    assert update == {
        "update_id": update_id,
        "message": {
            "message_id": 1,
            "date": int(_in(clock, -90).timestamp()),
            "chat": {"id": 1001, "type": "group"},
            "from": {"id": 2002, "is_bot": False, "first_name": "user2002"},
            "text": "/status",
        },
    }


@virtual
async def test_an_empty_poll_lasts_its_timeout(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    started = clock.now()
    async with _bot(telegram) as bot:
        assert await _ask(bot, "getUpdates", timeout=50) == []
        assert seconds_between(started, clock.now()) == 50
        assert await _ask(bot, "getUpdates") == []  # timeout이 없으면 곧바로 답한다
        assert seconds_between(started, clock.now()) == 50


@virtual
async def test_updates_stay_until_a_later_offset_confirms_them(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    first, second, third = (telegram.say(text) for text in ("하나", "둘", "셋"))
    started = clock.now()
    async with _bot(telegram) as bot:

        async def poll(**body: int) -> list[int]:
            return [item["update_id"] for item in await _ask(bot, "getUpdates", timeout=9, **body)]

        assert await poll(offset=0) == [first, second, third]
        assert await poll(offset=0, limit=2) == [first, second]
        assert await poll(offset=second) == [second, third]
        assert await poll(offset=first) == [second, third]  # 확인된 것은 되돌아오지 않는다
        assert await poll(offset=-1) == [third]
        assert await poll(offset=0) == [third]  # 음수 offset은 그 앞의 것을 버린다
        assert clock.now() == started  # 줄 것이 있으면 기다리지 않는다

        telegram.redeliver(first)
        assert await poll(offset=third + 1) == [first]
        assert await poll(offset=third + 1) == []

        for update_id in (first, second, third):
            telegram.redeliver(update_id)
        fourth = telegram.say("넷")
        # limit에 걸린 재전달은 다음 요청에 온다.
        got = [await poll(offset=third + 1, limit=1) for _ in range(5)]
        assert got == [[first], [second], [third], [fourth], [fourth]]
    with pytest.raises(LookupError):
        telegram.redeliver(fourth + 1)


@virtual
async def test_a_redelivery_also_ends_a_long_poll(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    update_id = telegram.say("한 번 더")
    started = clock.now()
    async with _bot(telegram) as bot, asyncio.TaskGroup() as group:
        body = {"offset": update_id + 1, "timeout": 50}  # 이미 확인한 뒤다
        poll = group.create_task(_ask(bot, "getUpdates", **body))
        await clock.sleep(20)
        telegram.redeliver(update_id)
        [again] = await poll
    assert again["update_id"] == update_id
    assert seconds_between(started, clock.now()) == 20


@virtual
async def test_a_sent_message_can_be_pressed_edited_and_answered(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    async with _bot(telegram) as bot:
        sent = await _ask(
            bot,
            "sendMessage",
            chat_id=1001,
            text="승인할까요?",
            reply_markup=_keyboard([("승인", "ap:1:y")], [("거절", "ap:1:n")]),
            link_preview_options={"is_disabled": True},  # 모르는 필드는 무시한다
        )
        message = telegram.last("승인")
        assert message == TgMessage(
            message_id=sent["message_id"],
            chat_id=1001,
            text="승인할까요?",
            buttons=(("승인", "ap:1:y"), ("거절", "ap:1:n")),
            at=clock.now(),
            edits=[],
        )

        telegram.press(message, "승인")
        telegram.press(message, "ap:1:n", user_id=9)
        by_label, by_data = (
            item["callback_query"] for item in await _ask(bot, "getUpdates", offset=0)
        )
        assert (by_label["data"], by_label["from"]["id"]) == ("ap:1:y", 2002)
        assert (by_data["data"], by_data["from"]["id"]) == ("ap:1:n", 9)
        assert by_label["message"]["message_id"] == message.message_id
        assert by_label["message"]["chat"]["id"] == 1001
        assert await _ask(bot, "answerCallbackQuery", callback_query_id=by_label["id"]) is True

        target = {"chat_id": 1001, "message_id": message.message_id}
        await _ask(bot, "editMessageReplyMarkup", **target, reply_markup=_keyboard([("취소", "x")]))
        assert (message.text, message.buttons) == ("승인할까요?", (("취소", "x"),))
        await _ask(bot, "editMessageText", **target, text="승인됨")
        assert (message.text, message.buttons, message.edits) == ("승인됨", (), ["승인됨"])
        with pytest.raises(LookupError, match="취소"):  # 버튼은 글을 고칠 때 사라졌다
            telegram.press(message, "취소")
    assert telegram.sent == [message]


@virtual
async def test_the_bot_can_ask_who_it_is(clock: VirtualClock) -> None:
    async with _bot(FakeTelegram(clock, token=TOKEN)) as bot:
        me = await _ask(bot, "getMe")
    assert me["is_bot"] is True
    assert isinstance(me["id"], int)
    assert me["username"]


@virtual
async def test_private_and_group_chats_look_different(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN, chat_id=5, user_id=5)
    telegram.say("혼자")
    telegram.say("남의 방에서", chat_id=-77, user_id=6)
    async with _bot(telegram) as bot:
        messages = [item["message"] for item in await _ask(bot, "getUpdates")]
    assert [(item["chat"], item["from"]["id"]) for item in messages] == [
        ({"id": 5, "type": "private"}, 5),
        ({"id": -77, "type": "group"}, 6),
    ]


# 클라이언트는 400을 설명의 글자로 나눈다(notify_reporting.md 3.1.4절).
@pytest.mark.parametrize(
    ("method", "body", "description"),
    [
        pytest.param("sendMessage", {"text": "글"}, "chat_id is empty", id="no-chat"),
        pytest.param(
            "sendMessage", {"chat_id": 1, "text": ""}, "message text is empty", id="no-text"
        ),
        pytest.param(
            "sendMessage",
            {"chat_id": 1, "text": "글", "reply_markup": _keyboard([("버튼", "x" * 65)])},
            "BUTTON_DATA_INVALID",
            id="long-button-data",
        ),
        pytest.param(
            "editMessageText",
            {"chat_id": 1, "message_id": 9, "text": "글"},
            "message to edit not found",
            id="no-message",
        ),
        pytest.param(
            "editMessageText",
            {"chat_id": 1, "message_id": 1, "text": "원래 글"},
            "message is not modified",
            id="same",
        ),
        pytest.param(
            "editMessageText",
            {"chat_id": 1, "message_id": 1, "text": "<b>글", "parse_mode": "HTML"},
            "can't parse entities",
            id="broken-edit",
        ),
        pytest.param(
            "answerCallbackQuery",
            {"callback_query_id": "없는 것"},
            "query is too old",
            id="no-query",
        ),
    ],
)
@virtual
async def test_the_server_refuses_what_telegram_refuses(
    clock: VirtualClock, method: str, body: dict[str, object], description: str
) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    async with _bot(telegram) as bot:
        await _ask(bot, "sendMessage", chat_id=1, text="원래 글")
        response = await bot.post(method, json=body)
    answer = response.json()
    assert (response.status_code, answer["ok"], answer["error_code"]) == (400, False, 400)
    assert description in answer["description"]
    assert telegram.requests[-1] == Call(method, (), body)  # 거절한 요청도 남는다
    assert [(row.text, row.edits) for row in telegram.sent] == [("원래 글", [])]


@pytest.mark.parametrize(
    ("text", "html_error", "plain_error"),
    [
        pytest.param("<b>제목 &lt;A&gt; &amp;</b>\n<code>1,000</code>", None, None, id="ours"),
        pytest.param('<b><a href="https://a.test/?b=1">링크</a></b>', None, None, id="nested"),
        pytest.param("3 > 2 & 1", None, None, id="only-an-opening-bracket-matters"),
        pytest.param("PER < 10", "can't parse entities", None, id="bare-bracket"),
        pytest.param("<x>글</x>", "can't parse entities", None, id="unknown-tag"),
        pytest.param("<b>글<x></b>", "can't parse entities", None, id="unknown-tag-inside"),
        pytest.param("<b>글", "can't parse entities", None, id="unclosed"),
        pytest.param("글</b>", "can't parse entities", None, id="unopened"),
        pytest.param("<b><i>글</b></i>", "can't parse entities", None, id="crossed"),
        pytest.param("가" * 4096, None, None, id="longest"),
        pytest.param("가" * 4097, "message is too long", "message is too long", id="too-long"),
        # 길이는 태그와 이스케이프를 푼 뒤에 잰다.
        pytest.param(f"<b>{'&lt;' * 4096}</b>", None, "message is too long", id="longest-html"),
        pytest.param("&lt;" * 4097, *["message is too long"] * 2, id="too-long-html"),
    ],
)
@virtual
async def test_only_what_telegram_can_show_is_sent(
    clock: VirtualClock, text: str, html_error: str | None, plain_error: str | None
) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    async with _bot(telegram) as bot:
        for options, error in (({"parse_mode": "HTML"}, html_error), ({}, plain_error)):
            before = len(telegram.sent)
            answer = (
                await bot.post("sendMessage", json={"chat_id": 1, "text": text, **options})
            ).json()
            assert answer["ok"] is (error is None)
            assert answer.get("error_code") == (400 if error else None)
            assert (error or "") in answer.get("description", "")
            assert [message.text for message in telegram.sent[before:]] == [text] * answer["ok"]


@virtual
async def test_scripted_failures_are_used_once(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    telegram.fail_next("sendMessage", status=429, retry_after=3)
    telegram.fail_next("sendMessage", times=2)
    async with _bot(telegram) as bot:
        answers = [
            await bot.post("sendMessage", json={"chat_id": 1, "text": f"{n}"}) for n in range(4)
        ]
    limited, *broken, sent = answers
    assert limited.status_code == 429
    assert limited.json() == {
        "ok": False,
        "error_code": 429,
        "description": "Too Many Requests: retry after 3",
        "parameters": {"retry_after": 3},
    }
    for response in broken:
        assert response.status_code == 500
        assert "parameters" not in response.json()
    assert sent.status_code == 200
    assert [message.text for message in telegram.sent] == ["3"]  # 실패한 전송은 도착하지 않는다


@virtual
async def test_a_wrong_token_is_unauthorized_and_never_recorded(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    telegram.fail_next("getMe")
    async with _bot(telegram, token="123456:wrong") as stranger, _bot(telegram) as bot:
        assert (await stranger.post("getMe", json={})).status_code == 401
        assert (await bot.post("getMe", json={})).status_code == 500  # 준비한 실패는 그대로 남았다
        assert (await bot.get("https://telegram.test/elsewhere")).status_code == 404
        assert (await bot.post("sendMessages", json={})).status_code == 404
        assert (await bot.post("getMe", content=b"[1]")).status_code == 400
    assert [call.method for call in telegram.requests] == [
        "getMe",
        "getMe",
        "sendMessages",
        "getMe",
    ]
    assert "123456" not in repr(telegram.requests)


@virtual
async def test_the_server_outlives_a_client(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    for text in ("죽기 전", "다시 시작한 뒤"):
        async with _bot(telegram) as bot:
            await _ask(bot, "sendMessage", chat_id=1, text=text)
    assert telegram.last().text == "다시 시작한 뒤"
    with pytest.raises(AssertionError, match="다시 시작한 뒤"):
        telegram.last("없는 글")


@virtual
async def test_impossible_telegram_scripts_are_refused(clock: VirtualClock) -> None:
    telegram = FakeTelegram(clock, token=TOKEN)
    with pytest.raises(AttributeError, match="sendMessages"):
        telegram.fail_next("sendMessages")
    for wrong in ({"status": 200}, {"times": 0}):
        with pytest.raises(ValueError, match="400 이상"):
            telegram.fail_next("getMe", **wrong)


# --------------------------------------------------------------------------- 벽시계


@virtual
async def test_the_wall_clock_moves_only_by_hand(clock: VirtualClock) -> None:
    wall = FakeWallClock(kst(D0, "09:00"))
    await clock.sleep(3600)
    assert (wall.wall_now(), wall.wall_monotonic()) == (kst(D0, "09:00"), 0)
    wall.advance(90)
    wall.advance(0.5)
    assert wall.wall_now() == kst(D0, "09:01:30.500000")
    assert wall.wall_monotonic() == 90.5
    with pytest.raises(ValueError, match="뒤로"):
        wall.advance(-1)

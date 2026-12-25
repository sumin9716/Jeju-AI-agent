"""포트별 가짜(testing.md 6.1절).

가짜는 포트의 docstring에 적힌 계약을 지킨다. 계약보다 너그러운 가짜로 통과한 테스트는 실제 구현을
끼우는 웨이브에서 깨진다. 시간은 주입된 시계로만 흐르고 백그라운드 태스크를 만들지 않으므로,
같은 순서로 부르면 결과도 같다.
"""

import asyncio
import hashlib
import html
import inspect
import json
import re
from collections import deque
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final, Literal, Self, cast, get_protocol_members

from kiwoom_agent.core.clock import Clock
from kiwoom_agent.core.enums import (
    CallLane,
    CallPriority,
    Conviction,
    DataQuality,
    DecisionStatus,
    Delivery,
    EntryStyle,
    EvidenceTag,
    HoldingActionKind,
    Market,
    QuoteSource,
    SizeBucket,
    WsState,
)
from kiwoom_agent.core.errors import (
    NOT_SENT_GATE_CLOSED,
    BrokerAmbiguous,
    BrokerError,
    BrokerNotSent,
    BrokerRejected,
    ContractError,
    WsClosed,
)
from kiwoom_agent.core.events import TOPICS, EventRecord, NewEvent, to_record
from kiwoom_agent.core.ids import IdFactory
from kiwoom_agent.core.model import WireModel
from kiwoom_agent.core.models_account import (
    AccountIdentity,
    BalanceEvent,
    CashBalance,
    Holding,
    HoldingsSnapshot,
)
from kiwoom_agent.core.models_agent import (
    CandidateRow,
    CycleDecision,
    CycleRequest,
    DecisionOutcome,
    EntryProposal,
    HoldingAction,
    HoldingRow,
    ModelCall,
)
from kiwoom_agent.core.models_market import (
    Bar,
    BookTop,
    Instrument,
    Quote,
    SessionEvent,
    ViEvent,
    WatchPlan,
    WatchReport,
)
from kiwoom_agent.core.models_ops import BrokerCallLog, NotificationDraft
from kiwoom_agent.core.models_trading import (
    BrokerFill,
    BrokerOrder,
    CancelAck,
    CancelRequest,
    FillsSnapshot,
    OpenOrdersSnapshot,
    OrderAck,
    OrderEvent,
    OrderRequest,
)
from kiwoom_agent.core.money import avg_price, notional_krw
from kiwoom_agent.core.ports_broker import BrokerPort, RealtimeSinks
from kiwoom_agent.core.ports_repos import DatabasePort, Tx
from kiwoom_agent.core.ports_services import EventBus
from kiwoom_agent.core.timeutil import (
    hhmm_text,
    kst_time_of,
    seconds_between,
    to_utc,
    trade_date_of,
)
from kiwoom_agent.testkit.events import EventLog

if TYPE_CHECKING:
    import httpx


@dataclass(frozen=True, slots=True)
class Call:
    """가짜가 받은 호출 하나. `at`은 시계를 가진 가짜만 채우고 비교에는 쓰지 않는다."""

    method: str
    args: tuple[Any, ...]
    kwargs: Mapping[str, Any]
    at: datetime | None = field(default=None, compare=False)


# --------------------------------------------------------------------------- 임의의 포트


class PortSpy[P]:
    """전용 가짜가 없는 Protocol 포트를 대본으로 흉내 낸다.

    대본은 값, 예외 인스턴스(던진다), 호출체(같은 인자로 부른 결과)다. 차례로 쓰고 마지막 것은
    되풀이한다. 대본이 없는 메서드를 부르거나 포트의 시그니처와 다르게 부르면 실패한다.
    """

    def __init__(self, port: type[P], /, **scripts: object) -> None:
        self._port = port
        self._members = get_protocol_members(port)
        self._scripts: dict[str, deque[object]] = {}
        self._calls: list[Call] = []
        for name, result in scripts.items():
            self.script(name, result)
        self._proxy = self._build()

    def as_port(self) -> P:
        return self._proxy

    def script(self, method: str, *results: object) -> None:
        """그 메서드의 대본을 새로 정한다(남아 있던 것은 버린다)."""
        self._require_member(method)
        if not results:
            raise ValueError("대본에는 결과가 하나 이상 있어야 한다")
        for result in results:
            if isinstance(result, type) and issubclass(result, BaseException):
                raise TypeError(f"예외는 클래스가 아니라 인스턴스로 준다: {result.__name__}")
        self._scripts[method] = deque(results)

    def calls(self, method: str | None = None) -> list[Call]:
        if method is None:
            return list(self._calls)
        self._require_member(method)
        return [call for call in self._calls if call.method == method]

    def _require_member(self, name: str) -> None:
        if name not in self._members:
            raise AttributeError(f"{self._port.__name__}에 없는 이름이다: {name}")

    def _build(self) -> P:
        namespace: dict[str, object] = {}
        for name in self._members:
            declared = inspect.getattr_static(self._port, name, None)
            if not inspect.isfunction(declared):
                namespace[name] = self._value(name)
            elif inspect.iscoroutinefunction(declared):
                namespace[name] = self._coroutine_method(name, inspect.signature(declared))
            else:
                namespace[name] = self._plain_method(name, inspect.signature(declared))
        return cast(P, type(f"{self._port.__name__}Spy", (), namespace)())

    def _value(self, name: str) -> property:
        def read(_proxy: object) -> object:
            return self._next(name, "값 읽기")

        return property(read)

    def _coroutine_method(self, name: str, signature: inspect.Signature) -> Callable[..., object]:
        async def method(_proxy: object, /, *args: Any, **kwargs: Any) -> object:
            result = self._answer(name, signature, args, kwargs)
            return await result if inspect.isawaitable(result) else result

        return method

    def _plain_method(self, name: str, signature: inspect.Signature) -> Callable[..., object]:
        def method(_proxy: object, /, *args: Any, **kwargs: Any) -> object:
            return self._answer(name, signature, args, kwargs)

        return method

    def _answer(
        self, name: str, signature: inspect.Signature, args: tuple[Any, ...], kwargs: dict[str, Any]
    ) -> object:
        # 실제 구현이었다면 TypeError였을 호출을 통과시키지 않는다.
        signature.bind(None, *args, **kwargs)
        self._calls.append(Call(name, args, kwargs))
        result = self._next(name, f"args={args} kwargs={kwargs}")
        return result(*args, **kwargs) if callable(result) else result

    def _next(self, name: str, how: str) -> object:
        script = self._scripts.get(name)
        if script is None:
            raise AssertionError(f"unexpected call {self._port.__name__}.{name}: {how}")
        result = script.popleft() if len(script) > 1 else script[0]
        if isinstance(result, BaseException):
            raise result
        return result


# --------------------------------------------------------------------------- 브로커

_BROKER_METHODS: Final = get_protocol_members(BrokerPort)
_ORDER_METHODS: Final = frozenset({"place_order", "cancel_order"})
_DEFAULT_CASH_KRW: Final = 10_000_000


class Gate:
    """한 메서드의 호출을 붙잡아 두는 관문. 타이머가 없어 가상 시간을 건드리지 않는다."""

    def __init__(self) -> None:
        self._removed = False
        self._waiters: list[asyncio.Future[None]] = []

    @property
    def waiting(self) -> int:
        """지금 붙잡혀 있는 호출 수."""
        return len(self._blocked())

    def release(self, count: int | None = None) -> None:
        """먼저 온 것부터 `count`개를 푼다. None이면 전부 풀고 관문을 없앤다."""
        blocked = self._blocked()
        if count is None:
            self._removed = True
        elif not 0 < count <= len(blocked):
            raise ValueError(f"{count}개를 풀 수 없다. 붙잡힌 호출: {len(blocked)}개")
        for waiter in blocked[:count]:
            waiter.set_result(None)

    def _blocked(self) -> list[asyncio.Future[None]]:
        # 방금 풀렸거나 취소됐지만 아직 깨어나지 않은 호출은 뺀다.
        return [waiter for waiter in self._waiters if not waiter.done()]

    async def _block(self) -> None:
        waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._waiters.append(waiter)
        try:
            await waiter
        finally:
            self._waiters.remove(waiter)


class FakeBroker:
    """상태를 직접 고쳐 쓰는 메모리 브로커(`BrokerPort`). 현금과 보유는 검사하지도 바꾸지도 않는다.

    호출은 `calls` 기록 → `hook` → `gate` → 전송 직전 확인 → `delay` → `fail_next` → `on` 또는 기본
    동작 순서로 지난다. `gate`는 보내기 전에 차례를 기다리는 자리, `delay`는 보낸 뒤 응답을 기다리는
    시간이다. 그래서 보내기 전에 기한이 지났거나 `may_send`가 거짓이면 `BrokerNotSent`, 지연이
    기한을 넘기면 `BrokerAmbiguous`다. 오류로 끝난 호출은 상태를 바꾸지 않는다.

    `placed`와 `canceled`에는 결과와 무관하게 부른 요청이 전부 남는다(재전송을 세기 위해).
    시세의 `received_at`과 현금의 `as_of`는 응답한 순간으로 채운다. 그 밖의 값은 상태 그대로다.
    """

    def __init__(self, clock: Clock, *, ids: IdFactory | None = None) -> None:
        self._clock = clock
        self._ids = ids
        self.identity = AccountIdentity(fingerprint="fa4e" * 16, masked="******0001")
        self.instruments: list[Instrument] = []
        self.quotes: dict[str, Quote] = {}
        self.books: dict[str, BookTop] = {}
        self.minute_bars: dict[str, tuple[Bar, ...]] = {}
        self.daily_bars: dict[str, tuple[Bar, ...]] = {}
        self.cash = CashBalance(
            deposit_krw=_DEFAULT_CASH_KRW,
            orderable_krw=_DEFAULT_CASH_KRW,
            orderable_cash_only_krw=_DEFAULT_CASH_KRW,
            as_of=clock.now(),
        )
        self.holdings: list[Holding] = []
        self.open_orders: list[BrokerOrder] = []
        self.fills: list[BrokerFill] = []
        self.history: list[BrokerOrder] = []
        self.calls: list[Call] = []
        self.placed: list[OrderRequest] = []
        self.canceled: list[CancelRequest] = []
        self._last_order_no = 0
        self._last_exec_no = 0
        self._failures: dict[str, deque[tuple[BaseException, BrokerCallLog | None]]] = {}
        self._delays: dict[str, float] = {}
        self._handlers: dict[str, Callable[..., object]] = {}
        self._hooks: dict[str, list[Callable[[Call], None]]] = {}
        self._gates: dict[str, Gate] = {}

    # ----------------------------------------------------------------- 대본

    def fail_next(self, method: str, error: BaseException, *, times: int = 1) -> None:
        """그 메서드의 다음 `times`번을 이 오류로 끝낸다. 여러 번 부르면 차례로 쌓인다."""
        _require_broker_method(method)
        if times < 1:
            raise ValueError("times는 1 이상이어야 한다")
        call_log = error.call_log if isinstance(error, BrokerError) else None
        self._failures.setdefault(method, deque()).extend([(error, call_log)] * times)

    def delay(self, method: str, seconds: float) -> None:
        """그 메서드의 응답을 지금부터 `seconds`초씩 늦춘다. 0이면 없앤다."""
        _require_broker_method(method)
        if seconds < 0:
            raise ValueError("지연은 음수일 수 없다")
        self._delays[method] = seconds

    def on(self, method: str, handler: Callable[..., object]) -> None:
        """기본 동작을 바꾼다. 포트와 같은 인자를 받고, 기본값과 같은 키워드 인자는 받지 않는다."""
        _require_broker_method(method)
        self._handlers[method] = handler

    def hook(self, method: str, fn: Callable[[Call], None]) -> None:
        """그 메서드가 불릴 때마다 무엇보다 먼저 동기로 부른다. 여러 개면 등록 순서대로다."""
        _require_broker_method(method)
        self._hooks.setdefault(method, []).append(fn)

    def gate(self, method: str) -> Gate:
        """그 메서드의 호출을 `release()`까지 붙잡는 관문. 이미 있으면 그것을 돌려준다."""
        _require_broker_method(method)
        gate = self._gates.get(method)
        if gate is None or gate._removed:
            gate = self._gates[method] = Gate()
        return gate

    def fill(self, broker_order_no: str, qty: int, price: int) -> BrokerFill:
        """미체결 주문을 체결시키고 그 주문의 누적 체결을 돌려준다. 다 체결되면 미체결에서 빠진다.

        Raises:
            LookupError: 그 번호의 미체결 주문이 없다.
            ValueError: 수량이 잔량을 넘거나 1보다 작다. 앞선 체결의 금액을 몰라 누적을 셀 수 없다.
        """
        order = self._open_order(broker_order_no)
        if order is None:
            known = [row.broker_order_no for row in self.open_orders]
            raise LookupError(f"미체결에 {broker_order_no}가 없다. 있는 것: {known}")
        if not 0 < qty <= order.remaining_qty:
            raise ValueError(f"체결 수량 {qty}가 잔량 {order.remaining_qty}에 맞지 않는다")
        if order.filled_qty and order.filled_amount_krw is None:
            raise ValueError(f"{broker_order_no}의 filled_amount_krw를 채워야 누적을 셀 수 있다")
        filled_qty = order.filled_qty + qty
        amount = (order.filled_amount_krw or 0) + notional_krw(price, qty)
        self._last_exec_no += 1
        fill = BrokerFill(
            broker_order_no=broker_order_no,
            exec_no=self._ids.token_hex(4) if self._ids else f"E{self._last_exec_no:06d}",
            symbol=order.symbol,
            side=order.side,
            order_qty=order.qty,
            cum_filled_qty=filled_qty,
            avg_price=avg_price(amount, filled_qty),
            filled_amount_krw=amount,
            last_exec_at=self._clock.now(),
        )
        # 포트가 말하는 체결은 주문별 누적이라 주문 하나에 행 하나다.
        self.fills = [row for row in self.fills if row.broker_order_no != broker_order_no]
        self.fills.append(fill)
        self._update_open(
            order,
            remaining_qty=order.remaining_qty - qty,
            filled_qty=filled_qty,
            filled_amount_krw=amount,
        )
        return fill

    # ----------------------------------------------------------------- BrokerPort

    async def ensure_session(self) -> None:
        await self._call("ensure_session", (), {}, lambda _started: None)

    async def account_identity(self) -> AccountIdentity:
        return await self._call("account_identity", (), {}, lambda _started: self.identity)

    async def get_quote(
        self,
        symbol: str,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> Quote:
        def answer(_started: datetime) -> Quote:
            stamp = {"received_at": self._clock.now(), "source": QuoteSource.REST}
            return _listed(self.quotes, symbol).model_copy(update=stamp)

        return await self._call("get_quote", (symbol,), _given(priority, deadline_at), answer)

    async def get_book(
        self,
        symbol: str,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> BookTop:
        def answer(_started: datetime) -> BookTop:
            stamp = {"received_at": self._clock.now()}
            return _listed(self.books, symbol).model_copy(update=stamp)

        return await self._call("get_book", (symbol,), _given(priority, deadline_at), answer)

    async def get_minute_bars(
        self, symbol: str, n: int, *, deadline_at: datetime | None = None
    ) -> tuple[Bar, ...]:
        return await self._call(
            "get_minute_bars",
            (symbol, n),
            _given(deadline_at=deadline_at),
            lambda _started: _latest(self.minute_bars, symbol, n),
        )

    async def get_daily_bars(
        self, symbol: str, n: int, *, deadline_at: datetime | None = None
    ) -> tuple[Bar, ...]:
        return await self._call(
            "get_daily_bars",
            (symbol, n),
            _given(deadline_at=deadline_at),
            lambda _started: _latest(self.daily_bars, symbol, n),
        )

    async def list_instruments(
        self, market: Market, *, deadline_at: datetime | None = None
    ) -> tuple[Instrument, ...]:
        return await self._call(
            "list_instruments",
            (market,),
            _given(deadline_at=deadline_at),
            lambda _started: tuple(row for row in self.instruments if row.market is market),
        )

    async def place_order(
        self,
        request: OrderRequest,
        *,
        deadline_at: datetime,
        may_send: Callable[[], bool] | None = None,
    ) -> OrderAck:
        def accept(started: datetime) -> OrderAck:
            now = self._clock.now()
            order = BrokerOrder(
                broker_order_no=self._new_order_no(),
                symbol=request.symbol,
                side=request.side,
                qty=request.qty,
                price=request.limit_price,
                remaining_qty=request.qty,
                filled_qty=0,
                filled_amount_krw=0,
                order_time=now,
            )
            self.open_orders.append(order)
            return OrderAck(
                broker_order_no=order.broker_order_no,
                accepted_at=now,
                call=self._call_log("place_order", started),
            )

        self.placed.append(request)
        given = _given(deadline_at=deadline_at, may_send=may_send)
        return await self._call("place_order", (request,), given, accept)

    async def cancel_order(self, request: CancelRequest, *, deadline_at: datetime) -> CancelAck:
        def accept(started: datetime) -> CancelAck:
            order = self._open_order(request.orig_broker_order_no)
            if order is None or order.symbol != request.symbol:
                raise BrokerRejected("no_open_order", "취소할 미체결 주문이 없다")
            qty = order.remaining_qty if request.qty is None else request.qty
            if qty > order.remaining_qty:
                raise BrokerRejected("cancel_qty", "취소 수량이 잔량보다 많다")
            self._update_open(order, remaining_qty=order.remaining_qty - qty)
            return CancelAck(
                broker_order_no=self._new_order_no(),
                orig_order_no=order.broker_order_no,
                canceled_qty=qty,
                call=self._call_log("cancel_order", started),
            )

        self.canceled.append(request)
        given = _given(deadline_at=deadline_at)
        return await self._call("cancel_order", (request,), given, accept)

    async def list_open_orders(
        self,
        symbol: str | None = None,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> OpenOrdersSnapshot:
        def answer(started: datetime) -> OpenOrdersSnapshot:
            return OpenOrdersSnapshot(
                orders=tuple(row for row in self.open_orders if symbol in (None, row.symbol)),
                symbol=symbol,
                fetch_started_at=started,
                server_time=self._clock.now(),
            )

        args = () if symbol is None else (symbol,)
        return await self._call("list_open_orders", args, _given(priority, deadline_at), answer)

    async def list_fills_today(
        self,
        symbol: str | None = None,
        *,
        priority: CallPriority = CallPriority.NORMAL,
        deadline_at: datetime | None = None,
    ) -> FillsSnapshot:
        def answer(started: datetime) -> FillsSnapshot:
            today = trade_date_of(self._clock.now())
            return FillsSnapshot(
                fills=tuple(
                    row
                    for row in self.fills
                    if symbol in (None, row.symbol) and _on_day(row.last_exec_at, today)
                ),
                symbol=symbol,
                fetch_started_at=started,
                server_time=self._clock.now(),
            )

        args = () if symbol is None else (symbol,)
        return await self._call("list_fills_today", args, _given(priority, deadline_at), answer)

    async def list_order_history(
        self, trade_date: date, *, deadline_at: datetime | None = None
    ) -> tuple[BrokerOrder, ...]:
        """`history`는 테스트가 채운다. 주문과 취소가 저절로 옮겨 가지 않는다."""
        return await self._call(
            "list_order_history",
            (trade_date,),
            _given(deadline_at=deadline_at),
            lambda _started: tuple(
                row for row in self.history if _on_day(row.order_time, trade_date)
            ),
        )

    async def get_cash(self, *, deadline_at: datetime | None = None) -> CashBalance:
        return await self._call(
            "get_cash",
            (),
            _given(deadline_at=deadline_at),
            lambda _started: self.cash.model_copy(update={"as_of": self._clock.now()}),
        )

    async def get_holdings(self, *, deadline_at: datetime | None = None) -> HoldingsSnapshot:
        return await self._call(
            "get_holdings",
            (),
            _given(deadline_at=deadline_at),
            lambda started: HoldingsSnapshot(holdings=tuple(self.holdings), as_of=started),
        )

    async def aclose(self) -> None:
        await self._call("aclose", (), {}, lambda _started: None)

    # ----------------------------------------------------------------- 내부

    async def _call[T](
        self,
        method: str,
        args: tuple[object, ...],
        kwargs: dict[str, Any],
        default: Callable[[datetime], T],
    ) -> T:
        started = self._clock.now()
        call = Call(method, args, kwargs, at=started)
        self.calls.append(call)
        try:
            for hook in self._hooks.get(method, ()):
                hook(call)
            await self._send(method, **kwargs)
            if failures := self._failures.get(method):
                error, call_log = failures.popleft()
                if isinstance(error, BrokerError):
                    error.call_log = call_log  # 같은 오류를 되풀이해도 앞 호출의 기록이 남지 않는다
                raise error.with_traceback(None)
            handler = self._handlers.get(method)
            if handler is None:
                return default(started)
            result = handler(*args, **kwargs)
            return cast(T, await result if inspect.isawaitable(result) else result)
        except BrokerError as error:
            # 주문·취소의 오류에는 반드시 호출 기록이 붙는다(포트의 계약).
            if method in _ORDER_METHODS and error.call_log is None:
                error.call_log = self._call_log(method, started, error)
            raise

    async def _send(
        self,
        method: str,
        *,
        deadline_at: datetime | None = None,
        may_send: Callable[[], bool] | None = None,
        **_: object,
    ) -> None:
        """차례를 기다려 보내고 응답을 기다린다.

        관문에는 타이머가 없어서 기다리는 동안 지난 기한은 풀려난 뒤에 드러난다. 응답이 늦으면
        기한이 된 순간에 끝난다.
        """

        def expired() -> bool:
            return deadline_at is not None and self._clock.now() >= deadline_at

        gate = self._gates.get(method)
        if gate and not gate._removed and not expired():
            await gate._block()
        if expired():
            raise BrokerNotSent(cause_kind="limiter_timeout")
        if may_send is not None and not may_send():
            raise BrokerNotSent(cause_kind=NOT_SENT_GATE_CLOSED)
        delay = self._delays.get(method, 0.0)
        if deadline_at is not None:
            left = seconds_between(self._clock.now(), deadline_at)
            if left < delay:
                await self._clock.sleep(left)
                raise BrokerAmbiguous
        if delay:
            await self._clock.sleep(delay)

    def _call_log(
        self, method: str, started: datetime, error: BrokerError | None = None
    ) -> BrokerCallLog:
        return BrokerCallLog(
            at=started,
            api_id=f"fake:{method}",
            lane=CallLane.ORDER,
            delivery=error.delivery if error else Delivery.RESPONDED,
            http_status=error.http_status if error else 200,
            broker_code=error.broker_code if error else None,
            error_kind=error.code if error else None,
            elapsed_ms=round(seconds_between(started, self._clock.now()) * 1000),
        )

    def _new_order_no(self) -> str:
        self._last_order_no += 1
        return f"{self._last_order_no:07d}"

    def _open_order(self, broker_order_no: str) -> BrokerOrder | None:
        rows = (row for row in self.open_orders if row.broker_order_no == broker_order_no)
        return next(rows, None)

    def _update_open(self, order: BrokerOrder, *, remaining_qty: int, **changes: object) -> None:
        index = self.open_orders.index(order)
        if remaining_qty == 0:
            del self.open_orders[index]
            return
        update = {"remaining_qty": remaining_qty, **changes}
        self.open_orders[index] = order.model_copy(update=update)


def _require_broker_method(method: str) -> None:
    if method not in _BROKER_METHODS:
        raise AttributeError(f"BrokerPort에 없는 메서드다: {method}")


def _given(
    priority: CallPriority = CallPriority.NORMAL,
    deadline_at: datetime | None = None,
    may_send: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """기본값과 다른 키워드 인자만. 같은 뜻의 호출은 `calls`에 같은 모양으로 남는다."""
    given: dict[str, Any] = {}
    if priority is not CallPriority.NORMAL:
        given["priority"] = priority
    if deadline_at is not None:
        given["deadline_at"] = deadline_at
    if may_send is not None:
        given["may_send"] = may_send
    return given


def _listed[T](table: Mapping[str, T], symbol: str) -> T:
    if symbol not in table:
        raise BrokerRejected("unknown_symbol", f"모르는 종목: {symbol}")
    return table[symbol]


def _latest(table: Mapping[str, tuple[Bar, ...]], symbol: str, n: int) -> tuple[Bar, ...]:
    bars = table.get(symbol, ())
    return bars[max(len(bars) - n, 0) :]


def _on_day(at: datetime | None, day: date) -> bool:
    """시각을 모르는 행은 거르지 않는다."""
    return at is None or trade_date_of(at) == day


# --------------------------------------------------------------------------- 실시간


class FakeRealtime:
    """`RealtimePort`. 수신은 테스트가 `emit_*`로, 연결 상태는 `set_state`로 움직인다.

    테스트가 상태를 한 번도 정하지 않았으면 감시 계획을 전부 등록한 것으로 답한다. 상태를 정한
    뒤에는 포트의 계약대로 `LIVE`가 아닐 때 `registered`가 빈 보고를 준다.
    """

    def __init__(self) -> None:
        self.sinks: RealtimeSinks | None = None
        self.plans: list[WatchPlan] = []
        self._state = WsState.DISCONNECTED
        self._state_given = False

    async def start(self, sinks: RealtimeSinks) -> None:
        if self.sinks is None:
            self.sinks = sinks

    async def stop(self) -> None:
        if self.sinks is not None and self._state is not WsState.CLOSED:
            self.set_state(WsState.CLOSED, "stop")

    async def set_subscriptions(self, plan: WatchPlan) -> WatchReport:
        self.plans.append(plan)
        connected = self._state is WsState.LIVE or not self._state_given
        return WatchReport(registered=plan.selected() if connected else (), dropped=plan.dropped())

    def state(self) -> WsState:
        return self._state

    def set_state(self, state: WsState, reason: str | None = None) -> None:
        sinks = self._started()
        previous, self._state = self._state, state
        self._state_given = True
        sinks.on_state_change(previous, state, reason)

    def emit_quote(self, quote: Quote) -> None:
        self._started().on_quote(quote)

    def emit_book(self, book: BookTop) -> None:
        self._started().on_book(book)

    def emit_order_event(self, event: OrderEvent) -> None:
        self._started().on_order_event(event)

    def emit_balance_event(self, event: BalanceEvent) -> None:
        self._started().on_balance_event(event)

    def emit_session(self, event: SessionEvent) -> None:
        self._started().on_session_code(event)

    def emit_vi(self, event: ViEvent) -> None:
        self._started().on_vi(event)

    def _started(self) -> RealtimeSinks:
        if self.sinks is None:
            raise AssertionError("start(sinks)를 부르기 전이라 받을 곳이 없다")
        return self.sinks


class FakeWsConnection:
    """`WsConnection`. 서버 쪽은 테스트가 `push`와 `drop`으로 움직인다."""

    def __init__(self, url: str = "") -> None:
        self.url = url
        self.sent: list[str] = []
        self.closed: tuple[int, str] | None = None  # 클라이언트가 처음 닫을 때 준 코드와 이유
        self._frames: asyncio.Queue[str | None] = asyncio.Queue()  # None은 연결이 끝났다는 표시
        self._end: tuple[int, str, bool] | None = None

    def push(self, text: str) -> None:
        """서버가 보낸 텍스트 프레임."""
        if self._end is not None:
            raise AssertionError("끝난 연결에는 프레임이 오지 않는다")
        self._frames.put_nowait(text)

    def drop(self) -> None:
        """연결이 끊긴다. 아직 읽지 않은 프레임도 사라지고, 기다리던 `recv`도 곧바로 깨어난다."""
        self._finish(1006, "dropped", clean=False)

    async def send(self, text: str) -> None:
        self._check_open()
        self.sent.append(text)

    async def recv(self) -> str:
        self._check_open()
        frame = await self._frames.get()
        self._check_open()
        assert frame is not None  # 끝난 연결이면 위에서 예외가 났다
        return frame

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if self.closed is None:
            self.closed = (code, reason)
        self._finish(code, reason, clean=True)

    def _finish(self, code: int, reason: str, *, clean: bool) -> None:
        if self._end is None:
            self._end = (code, reason, clean)
            self._frames.put_nowait(None)

    def _check_open(self) -> None:
        if self._end is not None:
            code, reason, clean = self._end
            raise WsClosed(code, reason, clean=clean)


class FakeWsConnector:
    """`WsConnector`. 연 순서대로 `connections`에 남는다."""

    def __init__(self) -> None:
        self.connections: list[FakeWsConnection] = []
        self._failures: deque[BaseException] = deque()

    def fail_next(self, error: BaseException) -> None:
        """다음 연결 시도 하나를 이 오류로 끝낸다. 여러 번 부르면 차례로 쌓인다."""
        self._failures.append(error)

    async def connect(self, url: str, *, open_timeout_s: float) -> FakeWsConnection:
        if self._failures:
            raise self._failures.popleft()
        connection = FakeWsConnection(url)
        self.connections.append(connection)
        return connection


# --------------------------------------------------------------------------- 판단 모델


@dataclass(frozen=True, slots=True)
class Step:
    """대본의 한 단계. `decide`·`hold`·`fail`·`hang`·`crash`로 만든다."""

    kind: Literal["decide", "fail", "hang", "crash"]
    fn: Callable[[CycleRequest], CycleDecision] | None = None
    status: DecisionStatus = DecisionStatus.OK
    latency_s: float = 8.0

    def __post_init__(self) -> None:
        if (self.kind == "decide") != (self.fn is not None):
            raise ValueError("fn은 decide 단계에만, 그리고 반드시 있어야 한다")
        if (self.kind == "fail") != (self.status is not DecisionStatus.OK):
            raise ValueError("실패 상태는 fail 단계에만, 그리고 반드시 있어야 한다")
        if self.latency_s < 0:
            raise ValueError("걸리는 시간은 음수일 수 없다")


def decide(fn: Callable[[CycleRequest], CycleDecision], *, latency_s: float = 8.0) -> Step:
    """`fn(request)`를 판단으로 낸다."""
    return Step("decide", fn=fn, latency_s=latency_s)


def hold(*, latency_s: float = 8.0) -> Step:
    """아무것도 하지 않는 판단."""
    return decide(hold_decision, latency_s=latency_s)


def fail(status: DecisionStatus, *, latency_s: float = 1.0) -> Step:
    """제공자 실패."""
    return Step("fail", status=status, latency_s=latency_s)


def hang() -> Step:
    """답하지 않다가 기한에 `TIMEOUT`으로 끝난다."""
    return Step("hang")


def crash() -> Step:
    """부르는 즉시 `on_crash`로 프로세스를 죽인다."""
    return Step("crash")


class ScriptedDecisionModel:
    """대본대로 답하는 `DecisionModel`.

    단계는 요청 시각(KST `HH:MM`)이 `at`에 있으면 그것을 꺼내 쓰고, 없으면 차례 대본의 다음 것,
    그것도 없으면 `default`다. 걸리는 시간이 `deadline_s`를 넘으면 포트의 계약대로 기한에
    `TIMEOUT`으로 끝난다. 예외를 내지 않으므로 대본의 잘못은 `errors`에 남는다 — 테스트 끝에서
    `errors == []`를 확인한다. 예외 하나는 `crash()`가 부르는 `on_crash`의 것이다.
    """

    def __init__(
        self,
        clock: Clock,
        steps: Sequence[Step] = (),
        *,
        at: Mapping[str, Step] | None = None,
        default: Step | None = None,
        name: str = "scripted:v1",
        on_crash: Callable[[], None] | None = None,
    ) -> None:
        self._clock = clock
        self._steps = deque(steps)
        self._default = default or hold()
        self._name = name
        self.at: dict[str, Step] = dict(at or {})
        self.on_crash = on_crash
        self.requests: list[CycleRequest] = []
        self.errors: list[str] = []
        self.closed = False

    @property
    def name(self) -> str:
        return self._name

    def push(self, *steps: Step) -> None:
        """차례 대본의 끝에 더한다."""
        self._steps.extend(steps)

    async def decide_cycle(self, request: CycleRequest) -> DecisionOutcome:
        self.requests.append(request)
        started = self._clock.now()
        step = self._next_step(request)
        if step.kind == "crash":
            if self.on_crash is not None:
                self.on_crash()
            return self._broken(request, started, "crash 단계인데 on_crash가 죽이지 않았다")
        if step.kind == "hang" or step.latency_s > request.deadline_s:
            await self._clock.sleep(request.deadline_s)
            return self._outcome(request, started, DecisionStatus.TIMEOUT)
        await self._clock.sleep(step.latency_s)
        if step.fn is None:
            return self._outcome(request, started, step.status)
        try:
            return self._outcome(request, started, DecisionStatus.OK, value=step.fn(request))
        except Exception as error:
            return self._broken(request, started, f"{type(error).__name__}: {error}")

    async def aclose(self) -> None:
        self.closed = True

    def _next_step(self, request: CycleRequest) -> Step:
        minute = hhmm_text(kst_time_of(request.context.as_of))
        if minute in self.at:
            return self.at.pop(minute)
        return self._steps.popleft() if self._steps else self._default

    def _broken(self, request: CycleRequest, started: datetime, error: str) -> DecisionOutcome:
        self.errors.append(error)
        return self._outcome(request, started, DecisionStatus.INTERNAL_ERROR, error=error[:200])

    def _outcome(
        self,
        request: CycleRequest,
        started: datetime,
        status: DecisionStatus,
        *,
        value: CycleDecision | None = None,
        error: str | None = None,
    ) -> DecisionOutcome:
        finished = self._clock.now()
        user_text = f"scripted {request.snapshot_token}"
        call = ModelCall(
            run_id=request.run_id,
            provider="scripted",
            model=self._name,
            status=status,
            latency_ms=round(seconds_between(started, finished) * 1000),
            started_at=started,
            finished_at=finished,
            error_text=error,
            prompt_version="scripted",
            schema_version="scripted",
            request_hash=hashlib.sha256(user_text.encode()).hexdigest(),
            user_text=user_text,
            response_text=None if value is None else value.model_dump_json(),
        )
        return DecisionOutcome(
            status=status, value=value, calls=(call,), model_name=self._name, error=error
        )


def hold_decision(request: CycleRequest) -> CycleDecision:
    """보유는 전부 유지하고 새로 사지 않는 판단."""
    return _decision(request, holdings=_holds(request), entries=[])


def enter_decision(
    request: CycleRequest, *, symbol: str | None = None, **proposal: Any
) -> CycleDecision:
    """후보 하나를 사자는 판단. `proposal`은 `EntryProposal`의 필드를 덮는다.

    기본값은 동결된 수치다(testing.md 6.1절). 설정의 기본 한도(확신도·손절 폭·손익비·비용 문턱)를
    통과하고, e2e 시나리오의 수량과 손실 한도가 여기에 맞춰져 있다.

    Raises:
        LookupError: 그 종목(또는 어떤 후보도)이 후보 표에 없다.
    """
    row = _pick(request.context.candidates, symbol, "후보")
    entry = {
        "slot": row.slot,
        "conviction": Conviction.HIGH,
        "size_bucket": SizeBucket.HALF,
        "entry_style": EntryStyle.MARKETABLE_LIMIT,
        "stop_loss_pct": 3.0,
        "take_profit_pct": 7.0,
        "expected_move_pct": 5.0,
        "max_hold_days": 1,
        "thesis_ko": "대본에 따른 진입",
        "invalidation_ko": "대본에 따른 무효화 조건",
        "evidence": [EvidenceTag.MOMENTUM],
    }
    entries = [_overridden(EntryProposal, entry, proposal)]
    return _decision(request, holdings=_holds(request), entries=entries)


def exit_decision(
    request: CycleRequest, *, symbol: str | None = None, **action: Any
) -> CycleDecision:
    """보유 하나를 청산하자는 판단. `action`은 `HoldingAction`의 필드를 덮는다. 나머지는 유지.

    Raises:
        LookupError: 그 종목(또는 어떤 보유도)이 보유 표에 없다.
    """
    row = _pick(request.context.holdings, symbol, "보유")
    exit_action = {
        "slot": row.slot,
        "action": HoldingActionKind.EXIT,
        "new_stop_loss_pct": None,
        "reason_ko": "대본에 따른 청산",
        "evidence": [EvidenceTag.TIME_IN_TRADE],
    }
    chosen = _overridden(HoldingAction, exit_action, action)
    others = [other for other in _holds(request) if other.slot != row.slot]
    return _decision(request, holdings=[chosen, *others], entries=[])


def _decision(
    request: CycleRequest, *, holdings: list[HoldingAction], entries: list[EntryProposal]
) -> CycleDecision:
    return CycleDecision(
        snapshot_id=request.snapshot_token,
        market_view=request.context.market.regime,
        data_quality=DataQuality.OK,
        holdings=holdings,
        entries=entries,
        no_entry_reason_ko=None if entries else "대본에 진입이 없다",
        summary_ko="대본에 따른 판단",
    )


def _holds(request: CycleRequest) -> list[HoldingAction]:
    return [
        HoldingAction(
            slot=row.slot,
            action=HoldingActionKind.HOLD,
            new_stop_loss_pct=None,
            reason_ko="대본에 따른 유지",
            evidence=[EvidenceTag.TREND],
        )
        for row in request.context.holdings
    ]


def _pick[R: (CandidateRow, HoldingRow)](rows: tuple[R, ...], symbol: str | None, what: str) -> R:
    for row in rows:
        if symbol in (None, row.symbol):
            return row
    listed = [row.symbol for row in rows]
    raise LookupError(f"{what} 표에서 {symbol or '첫 행'}을(를) 찾지 못했다. 있는 종목: {listed}")


def _overridden[M: WireModel](model: type[M], base: dict[str, Any], given: dict[str, Any]) -> M:
    # 와이어 모델은 모르는 필드를 조용히 버린다. 오타가 기본값으로 통과하지 않게 여기서 막는다.
    if unknown := given.keys() - model.model_fields.keys():
        raise TypeError(f"{model.__name__}에 없는 필드다: {sorted(unknown)}")
    return model.model_validate(base | given)


# --------------------------------------------------------------------------- 알림·이벤트·원장


class RecordingNotifier:
    """`NotifierPort`. 초안을 모으기만 한다. 같은 채팅에 같은 `dedupe_key`는 한 번만 담는다."""

    def __init__(self, *, enabled: bool = True) -> None:
        self.enabled = enabled
        self.drafts: list[NotificationDraft] = []
        self.flushed = 0

    async def enqueue(self, tx: Tx, draft: NotificationDraft) -> int:
        seen = {(known.chat_id, known.dedupe_key) for known in self.drafts}
        if not self.enabled or (draft.chat_id, draft.dedupe_key) in seen:
            return 0
        self.drafts.append(draft)
        return 1

    async def flush(self, deadline_at: datetime) -> int:
        self.flushed += 1
        return 0


class RecordingEvents:
    """`EventPublisher`. 원장 없이 이벤트를 모으고, 버스가 있으면 곧바로 발행한다.

    트랜잭션을 모르므로 롤백해도 이벤트가 남는다. 롤백의 의미가 필요하면 실제 저장소를 쓴다.
    """

    def __init__(self, clock: Clock, bus: EventBus | None = None) -> None:
        self._clock = clock
        self._bus = bus
        self._last_id = 0
        self.records: list[EventRecord] = []

    async def append(self, tx: Tx, event: NewEvent) -> int:
        record = to_record(event, event_id=self._last_id + 1, ts=self._clock.now())
        self._last_id = record.id
        self.records.append(record)
        if self._bus is not None:
            self._bus.publish(record)
        return record.id

    def log(self) -> EventLog:
        return EventLog(self.records)


@dataclass(slots=True, eq=False)
class _DirectSubscription:
    name: str
    topics: frozenset[str]
    handler: Callable[[EventRecord], Awaitable[None]]
    active: bool = True

    async def aclose(self) -> None:
        self.active = False


class DirectBus:
    """`EventBus`. 백그라운드 태스크가 없다: `publish`는 쌓기만 하고 `drain`이 전달한다.

    실제 버스가 거절하는 구독(닫힌 버스, 살아 있는 같은 이름, 없는 토픽)은 똑같이 거절한다.
    """

    def __init__(self) -> None:
        self.published: list[EventRecord] = []
        self.errors: list[BaseException] = []
        self._subscriptions: list[_DirectSubscription] = []
        self._pending: deque[tuple[_DirectSubscription, EventRecord]] = deque()
        self._closed = False

    def subscribe(
        self,
        topics: Collection[str],
        handler: Callable[[EventRecord], Awaitable[None]],
        *,
        name: str,
    ) -> _DirectSubscription:
        if self._closed:
            raise ContractError(f"닫힌 버스에 구독할 수 없다: {name}")
        if any(known.active and known.name == name for known in self._subscriptions):
            raise ContractError(f"같은 이름의 구독이 살아 있다: {name}")
        if unknown := set(topics) - TOPICS:
            raise ContractError(f"카탈로그에 없는 토픽: {sorted(unknown)}")
        subscription = _DirectSubscription(name, frozenset(topics), handler)
        self._subscriptions.append(subscription)
        return subscription

    def publish(self, record: EventRecord) -> None:
        if self._closed:
            return
        self.published.append(record)
        for subscription in self._subscriptions:
            if not subscription.topics or record.topic in subscription.topics:
                self._pending.append((subscription, record))

    async def drain(self) -> None:
        """밀린 전달을 발행 순서대로 하나씩 기다린다. 핸들러가 새로 발행한 것까지 전한다."""
        while self._pending:
            subscription, record = self._pending.popleft()
            if not subscription.active:
                continue
            try:
                await subscription.handler(record)
            except Exception as error:  # 한 구독자의 예외는 다른 구독자를 막지 않는다
                self.errors.append(error)

    async def aclose(self) -> None:
        self._closed = True
        self._pending.clear()
        for subscription in self._subscriptions:
            await subscription.aclose()


@dataclass(frozen=True, slots=True)
class WriteCall:
    """`DatabasePort.write` 한 번의 인자와 성공 여부."""

    durable: bool
    critical: bool
    ok: bool


class SpyDatabase:
    """실제 `Database`를 감싸 쓰기를 기록하고 정한 순번의 쓰기를 실패시킨다(`DatabasePort`)."""

    def __init__(self, inner: DatabasePort) -> None:
        self._inner = inner
        self._started = 0
        self._failures: dict[int, BaseException] = {}
        self.writes: list[WriteCall] = []  # 끝난 순서

    def fail_write(self, nth: int, error: BaseException) -> None:
        """처음부터 세어 `nth`번째(1부터) `write`를 `fn`을 부르기 전에 이 오류로 끝낸다."""
        if nth <= self._started:
            raise ValueError(f"{nth}번째 쓰기는 이미 지났다(지금까지 {self._started}번)")
        self._failures[nth] = error

    async def write[T](
        self,
        fn: Callable[[Tx], Awaitable[T]],
        *,
        durable: bool = False,
        critical: bool = False,
    ) -> T:
        self._started += 1
        error = self._failures.pop(self._started, None)
        ok = False
        try:
            if error is not None:
                raise error
            result = await self._inner.write(fn, durable=durable, critical=critical)
            ok = True
            return result
        finally:
            self.writes.append(WriteCall(durable, critical, ok))


# --------------------------------------------------------------------------- Telegram

type _Json = dict[str, Any]

_BOT_PATH: Final = re.compile(r"/bot(?P<token>[^/]+)/(?P<method>[A-Za-z]+)$")
_BOT_METHODS: Final = frozenset(
    {
        "getMe",
        "getUpdates",
        "sendMessage",
        "editMessageText",
        "editMessageReplyMarkup",
        "answerCallbackQuery",
    }
)
_BOT_ERRORS: Final = {
    400: "Bad Request: refused by the test",
    401: "Unauthorized",
    403: "Forbidden: bot was blocked by the user",
    404: "Not Found",
    409: "Conflict: terminated by other getUpdates request",
    429: "Too Many Requests",
}
_BOT_ID: Final = 900_000_001
_TEXT_LIMIT: Final = 4096
# 모르는 태그와 이스케이프를 빠뜨린 `<`도 이름 없이 잡힌다.
_TAG: Final = re.compile(
    r"<(?:(/?)(b|strong|i|em|u|ins|s|strike|del|span|tg-spoiler|a|code|pre|blockquote|tg-emoji)"
    r"(?: [^<>]*)?>)?"
)


@dataclass(slots=True)
class TgMessage:
    """봇이 보낸 메시지의 지금 모습. `edits`에는 고친 글이 고친 순서대로 쌓인다."""

    message_id: int
    chat_id: int
    text: str
    buttons: tuple[tuple[str, str], ...]  # (글자, callback_data). 줄 구분은 없앤다
    at: datetime
    edits: list[str]


class _BotError(Exception):
    def __init__(
        self, status: int, description: str | None = None, retry_after: int | None = None
    ) -> None:
        super().__init__(description)
        self.status = status
        self.description = description or _BOT_ERRORS.get(status, "Internal Server Error")
        self.retry_after = retry_after


class FakeTelegram:
    """Bot API 서버. `httpx.AsyncBaseTransport`의 모양이라 `AsyncClient(transport=…)`에 넘긴다.

    사람 쪽은 `say`·`press`로 움직이고, 봇이 보낸 메시지는 `sent`에서 본다(글은 태그까지 보낸
    그대로다). `requests`에는 메서드 이름과 JSON 본문이 남는다 — 토큰이 든 URL은 남기지 않는다.
    이스케이프를 빠뜨린 HTML이나 너무 긴 글처럼 Telegram이 거절하는 요청은 똑같이 400으로
    거절한다. 다시 시작한 프로세스가 같은 서버에 붙을 수 있게 `aclose()` 뒤에도 답한다.
    """

    def __init__(
        self, clock: Clock, *, token: str, chat_id: int = 1001, user_id: int = 2002
    ) -> None:
        self._clock = clock
        self._token = token
        self._chat_id = chat_id
        self._user_id = user_id
        self.sent: list[TgMessage] = []
        self.requests: list[Call] = []
        self._last_message_id = 0
        self._updates: list[_Json] = []  # 지금까지 만든 업데이트 전부. 번호는 10000부터 이어진다
        self._unconfirmed: list[_Json] = []
        self._redelivered: list[_Json] = []
        self._arrived = asyncio.Event()
        self._failures: dict[str, deque[_BotError]] = {}

    # ----------------------------------------------------------------- 사람 쪽

    def say(
        self,
        text: str,
        *,
        chat_id: int | None = None,
        user_id: int | None = None,
        age_s: float = 0.0,
    ) -> int:
        """사람이 메시지를 보낸다. `age_s`초 전에 쓴 것으로 둔다. `update_id`를 돌려준다."""
        chat = self._chat_id if chat_id is None else chat_id
        user = self._user_id if user_id is None else user_id
        written_at = self._clock.now() - timedelta(seconds=age_s)
        message = _message_json(self._new_message_id(), chat, user, written_at, text)
        return self._add_update("message", message | {"from": _user_json(user)})

    def press(self, message: TgMessage, label_or_data: str, *, user_id: int | None = None) -> int:
        """메시지에 지금 달린 버튼을 누른다(글자나 데이터로 고른다). `update_id`를 돌려준다."""
        user = self._user_id if user_id is None else user_id
        data = next(
            (data for label, data in message.buttons if label_or_data in (label, data)), None
        )
        if data is None:
            raise LookupError(f"{label_or_data!r} 버튼이 없다. 있는 버튼: {message.buttons}")
        query = {
            "id": f"cbq-{len(self._updates) + 1}",
            "from": _user_json(user),
            "message": _message_json(
                message.message_id, message.chat_id, user, message.at, message.text
            ),
            "chat_instance": str(message.chat_id),
            "data": data,
        }
        return self._add_update("callback_query", query)

    def redeliver(self, update_id: int) -> None:
        """이미 확인된 업데이트를 서버가 한 번 더 준다. 요청의 `offset`보다 앞이어도 준다."""
        known = {update["update_id"]: update for update in self._updates}
        if update_id not in known:
            raise LookupError(f"만든 적 없는 update_id: {update_id}")
        self._redelivered.append(known[update_id])
        self._arrived.set()

    def fail_next(
        self, method: str, *, status: int = 500, retry_after: int | None = None, times: int = 1
    ) -> None:
        """그 메서드의 다음 `times`번에 오류로 답한다."""
        if method not in _BOT_METHODS:
            raise AttributeError(f"Bot API에 없는 메서드다: {method}")
        if status < 400 or times < 1:
            raise ValueError("status는 400 이상, times는 1 이상이어야 한다")
        description = (
            None if retry_after is None else f"Too Many Requests: retry after {retry_after}"
        )
        errors = [_BotError(status, description, retry_after) for _ in range(times)]
        self._failures.setdefault(method, deque()).extend(errors)

    def last(self, containing: str = "") -> TgMessage:
        """지금 글에 `containing`이 든 가장 최근 메시지."""
        for message in reversed(self.sent):
            if containing in message.text:
                return message
        texts = [message.text for message in self.sent[-5:]]
        raise AssertionError(f"{containing!r}가 든 메시지가 없다. 최근 메시지: {texts}")

    # ----------------------------------------------------------------- 전송 계층의 모양

    async def handle_async_request(self, request: "httpx.Request") -> "httpx.Response":
        import httpx

        content = await request.aread()
        try:
            result = await self._serve(request.url.path, content)
        except _BotError as error:
            body: _Json = {
                "ok": False,
                "error_code": error.status,
                "description": error.description,
            }
            if error.retry_after is not None:
                body["parameters"] = {"retry_after": error.retry_after}
            return httpx.Response(error.status, json=body)
        return httpx.Response(200, json={"ok": True, "result": result})

    async def aclose(self) -> None:
        """할 일이 없다. 전송 계층은 닫혀도 서버는 남는다."""

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    # ----------------------------------------------------------------- 서버 쪽

    async def _serve(self, path: str, content: bytes) -> object:
        target = _BOT_PATH.search(path)
        if target is None:
            raise _BotError(404)
        method = target["method"]
        body = _json_object(content)
        self.requests.append(Call(method, (), body or {}, at=self._clock.now()))
        if target["token"] != self._token:
            raise _BotError(401)
        if body is None:
            raise _BotError(400, "Bad Request: can't parse the request body as a JSON object")
        if failures := self._failures.get(method):
            raise failures.popleft()
        match method:
            case "getMe":
                return _user_json(_BOT_ID) | {"is_bot": True, "username": "fake_kiwoom_bot"}
            case "getUpdates":
                return await self._get_updates(body)
            case "sendMessage":
                return self._send(body)
            case "editMessageText":
                return self._edit(body, text=_text(body))
            case "editMessageReplyMarkup":
                return self._edit(body)
            case "answerCallbackQuery":
                return self._answer(body)
            case _:
                raise _BotError(404)

    async def _get_updates(self, body: _Json) -> list[_Json]:
        until = self._clock.now() + timedelta(seconds=body.get("timeout", 0))
        while True:
            batch = self._take(body.get("offset", 0), body.get("limit", 100))
            left = seconds_between(self._clock.now(), until)
            if batch or left <= 0:
                return batch
            self._arrived.clear()
            with suppress(TimeoutError):
                await self._clock.wait_for(self._arrived.wait(), left)

    def _take(self, offset: int, limit: int) -> list[_Json]:
        """`offset`보다 앞의 업데이트는 확인된 것으로 버리고, 남은 것을 번호 순으로 준다."""
        if offset < 0:
            self._unconfirmed = self._unconfirmed[offset:]  # 뒤에서부터 센 것만 남긴다
        else:
            self._unconfirmed = [item for item in self._unconfirmed if item["update_id"] >= offset]
        again = [item for item in self._redelivered if item not in self._unconfirmed]
        batch = sorted([*again, *self._unconfirmed], key=lambda item: int(item["update_id"]))
        # `limit`에 걸려 이번에 나가지 못한 재전달은 다음 요청에 준다.
        self._redelivered = [item for item in batch[limit:] if item not in self._unconfirmed]
        return batch[:limit]

    def _send(self, body: _Json) -> _Json:
        chat_id = body.get("chat_id")
        if not isinstance(chat_id, int):
            raise _BotError(400, "Bad Request: chat_id is empty")
        message = TgMessage(
            message_id=self._new_message_id(),
            chat_id=chat_id,
            text=_text(body),
            buttons=_buttons(body),
            at=self._clock.now(),
            edits=[],
        )
        self.sent.append(message)
        return self._sent_json(message)

    def _edit(self, body: _Json, *, text: str | None = None) -> _Json:
        """`reply_markup`이 없으면 버튼이 사라진다."""
        wanted = (body.get("chat_id"), body.get("message_id"))
        rows = (row for row in self.sent if (row.chat_id, row.message_id) == wanted)
        message = next(rows, None)
        if message is None:
            raise _BotError(400, "Bad Request: message to edit not found")
        buttons = _buttons(body)
        if (text or message.text, buttons) == (message.text, message.buttons):
            raise _BotError(400, "Bad Request: message is not modified")
        message.buttons = buttons
        if text is not None:
            message.text = text
            message.edits.append(text)
        return self._sent_json(message)

    def _answer(self, body: _Json) -> bool:
        queries = [
            item["callback_query"]["id"] for item in self._updates if "callback_query" in item
        ]
        if body.get("callback_query_id") not in queries:
            raise _BotError(400, "Bad Request: query is too old or query ID is invalid")
        return True

    def _add_update(self, kind: str, content: _Json) -> int:
        update_id = 10_000 + len(self._updates)
        update = {"update_id": update_id, kind: content}
        self._updates.append(update)
        self._unconfirmed.append(update)
        self._arrived.set()
        return update_id

    def _new_message_id(self) -> int:
        self._last_message_id += 1
        return self._last_message_id

    def _sent_json(self, message: TgMessage) -> _Json:
        return _message_json(
            message.message_id, message.chat_id, self._user_id, message.at, message.text
        )


def _json_object(content: bytes) -> _Json | None:
    try:
        body = json.loads(content or b"{}")
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _text(body: _Json) -> str:
    text = body.get("text")
    if not isinstance(text, str) or not text:
        raise _BotError(400, "Bad Request: message text is empty")
    shown = _parsed_html(text) if body.get("parse_mode") == "HTML" else text
    if len(shown) > _TEXT_LIMIT:
        raise _BotError(400, "Bad Request: message is too long")
    return text


def _parsed_html(text: str) -> str:
    """화면에 보이는 글. 모르는 태그, 짝이 맞지 않는 태그, 태그가 아닌 `<`는 400이다."""
    refused = "Bad Request: can't parse entities"
    open_tags: list[str] = []
    for tag in _TAG.finditer(text):
        closing, name = tag.groups()
        if name and not closing:
            open_tags.append(name)
        elif not open_tags or open_tags.pop() != name:
            raise _BotError(400, f"{refused}: unexpected tag at offset {tag.start()}")
    if open_tags:
        raise _BotError(400, f"{refused}: can't find end tag for <{open_tags[-1]}>")
    return html.unescape(_TAG.sub("", text))


def _buttons(body: _Json) -> tuple[tuple[str, str], ...]:
    keyboard = (body.get("reply_markup") or {}).get("inline_keyboard", [])
    buttons = tuple(
        (item["text"], item.get("callback_data", "")) for row in keyboard for item in row
    )
    if any(len(data.encode()) > 64 for _, data in buttons):
        raise _BotError(400, "Bad Request: BUTTON_DATA_INVALID")
    return buttons


def _user_json(user_id: int) -> _Json:
    return {"id": user_id, "is_bot": False, "first_name": f"user{user_id}"}


def _message_json(message_id: int, chat_id: int, user_id: int, at: datetime, text: str) -> _Json:
    # 1:1 대화방의 id는 그 사람의 id와 같다. 다르면 그룹이다.
    chat = {"id": chat_id, "type": "private" if chat_id == user_id else "group"}
    return {"message_id": message_id, "date": int(at.timestamp()), "chat": chat, "text": text}


# --------------------------------------------------------------------------- 벽시계


class FakeWallClock:
    """`WallClock`. 가상 시계와 무관하게 `advance`로만 간다."""

    def __init__(self, start: datetime) -> None:
        self._start = self._now = to_utc(start)

    def wall_now(self) -> datetime:
        return self._now

    def wall_monotonic(self) -> float:
        return seconds_between(self._start, self._now)

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("벽시계는 뒤로 가지 않는다")
        self._now += timedelta(seconds=seconds)

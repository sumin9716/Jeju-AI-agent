"""프로세스 안의 이벤트 버스(storage.md 6.2절, 아키텍처 5.7절).

버스는 **깨우는 신호일 뿐이다.** 구독자는 payload로 판단하지 않고 원장을 다시 읽으므로, 여기서
무엇을 잃어도 잃는 것은 지연뿐이다. 그래서 발행은 기다리지도 실패하지도 않고, 느린 구독자의 큐가
차면 가장 오래된 신호부터 버린다.

발행은 커밋 뒤 훅(쓰기 락 아래)에서만 온다. 구독자가 받는 순서가 곧 커밋 순서, `events.id` 순서다.
"""

import asyncio
import contextvars
import logging
from collections import deque
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from typing import Final

from kiwoom_agent.core.errors import ContractError
from kiwoom_agent.core.events import TOPICS, EventRecord
from kiwoom_agent.core.ports_services import Subscription
from kiwoom_agent.runtime.tasks import start_task

log = logging.getLogger(__name__)

BUS_QUEUE_SIZE: Final = 1000
DROP_LOG_EVERY: Final = 100

type _Handler = Callable[[EventRecord], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class BusStats:
    """구독 하나의 숫자. `queued`만 지금 값이고 나머지는 구독한 뒤의 합계다."""

    name: str
    queued: int  # 큐에서 기다리는 신호(처리 중인 것은 뺀다)
    delivered: int  # 처리기가 정상으로 끝낸 신호
    dropped: int  # 큐가 넘쳐 버린 신호
    errors: int  # 처리기가 예외를 낸 신호


class InProcessEventBus:
    """`EventBus`의 구현. 구독자마다 유한 큐와 소비 태스크가 하나씩 있다. 한 스레드에서만 쓴다."""

    def __init__(self, *, queue_size: int = BUS_QUEUE_SIZE) -> None:
        self._queue_size = queue_size
        self._live: dict[str, _Subscription] = {}  # 구독한 순서
        # 끝나지 않은 소비 태스크. 닫는 중이라 `_live`에서는 이미 빠진 것도 여기 남는다.
        self._consumers: set[asyncio.Task[None]] = set()
        self._closed = False

    def subscribe(
        self,
        topics: Collection[str],
        handler: Callable[[EventRecord], Awaitable[None]],
        *,
        name: str,
    ) -> Subscription:
        """`topics`의 이벤트를 `handler`로 보낸다. 비어 있으면 전부.

        루프가 돌기 전에도 부를 수 있다: 조립 루트는 `asyncio.run` 앞에서 배선한다. 그때는 소비
        태스크가 첫 발행에서 뜬다.

        Raises:
            ContractError: 버스가 닫혔다, 같은 이름의 구독이 살아 있다, 카탈로그에 없는 토픽이다
                (오타 하나로 영영 깨어나지 않는 구독을 배선할 때 드러낸다).
        """
        if self._closed:
            raise ContractError(f"닫힌 이벤트 버스에 구독할 수 없습니다: {name}")
        if name in self._live:
            raise ContractError(f"같은 이름의 구독이 살아 있습니다: {name}")
        wanted = frozenset(topics)
        if unknown := wanted - TOPICS:
            names = ", ".join(sorted(unknown))
            raise ContractError(f"카탈로그에 없는 토픽입니다: {name} ← {names}")
        subscription = _Subscription(self, name, wanted, handler, self._queue_size)
        self._live[name] = subscription
        subscription.ensure_consumer()
        return subscription

    def publish(self, record: EventRecord) -> None:
        """토픽이 맞는 구독자를 깨운다. 막지 않고 예외도 내지 않는다. 닫힌 뒤에는 버린다."""
        for subscription in self._live.values():
            subscription.offer(record)

    async def aclose(self) -> None:
        """모든 구독을 끝내고 소비 태스크가 멈추기를 기다린다. 멱등.

        기다리는 도중에 취소됐거나 다른 곳에서 이미 닫는 중이어도, 다시 부르면 남은 태스크를 마저
        기다린다. 기한은 부르는 쪽(종료 순서)이 건다.
        """
        self._closed = True
        for subscription in tuple(self._live.values()):
            subscription.stop()  # 전부 먼저 취소해 놓고 한 번에 기다린다
        if self._consumers:
            await asyncio.wait(self._consumers)

    def stats(self) -> tuple[BusStats, ...]:
        """살아 있는 구독의 숫자(구독한 순서)."""
        return tuple(subscription.stats() for subscription in self._live.values())


class _Subscription:
    """구독 하나: 유한 큐, 깨움 신호, 처리기를 하나씩 부르는 소비 태스크."""

    def __init__(
        self,
        bus: InProcessEventBus,
        name: str,
        topics: frozenset[str],
        handler: _Handler,
        queue_size: int,
    ) -> None:
        self._bus = bus
        self._name = name
        self._topics = topics
        self._handler = handler
        self._queue: deque[EventRecord] = deque(maxlen=queue_size)
        self._wake = asyncio.Event()
        # 태스크는 만든 자리의 로그 문맥을 베낀다. 첫 발행이 태스크를 띄우더라도 발행한 쪽의
        # order_id가 이 구독의 로그에 묻지 않게, 구독한 때의 문맥을 쥐고 있는다.
        self._context = contextvars.copy_context()
        self._task: asyncio.Task[None] | None = None
        self._stopped = False
        self._delivered = 0
        self._dropped = 0
        self._errors = 0

    @property
    def name(self) -> str:
        return self._name

    def stats(self) -> BusStats:
        return BusStats(
            name=self._name,
            queued=len(self._queue),
            delivered=self._delivered,
            dropped=self._dropped,
            errors=self._errors,
        )

    def ensure_consumer(self) -> None:
        """소비 태스크가 없으면 띄운다. 도는 루프가 없으면 다음 발행이 다시 부른다."""
        if self._task is not None or not _loop_is_running():
            return
        self._task = self._context.run(start_task, self._consume(), name=f"bus.{self._name}")
        self._bus._consumers.add(self._task)
        self._task.add_done_callback(self._bus._consumers.discard)

    def offer(self, record: EventRecord) -> None:
        if self._topics and record.topic not in self._topics:
            return
        if len(self._queue) == self._queue.maxlen:
            self._dropped += 1
            if self._dropped % DROP_LOG_EVERY == 1:  # 첫 번째에 알리고, 그 뒤로는 드문드문
                log.warning(
                    "구독자가 밀려 오래된 신호를 버린다: %s (지금까지 %d건)",
                    self._name,
                    self._dropped,
                    extra={"event": "bus_overflow"},
                )
        self._queue.append(record)  # 꽉 찬 deque는 가장 오래된 것을 스스로 밀어낸다
        self._wake.set()
        self.ensure_consumer()

    def stop(self) -> None:
        """더 받지 않고 소비 태스크를 취소한다. 기다리지 않는다.

        취소는 한 번만 건다. 거듭 걸면 취소된 처리기가 하던 정리(원장 롤백 등)를 다시 끊는다.
        """
        if self._stopped:
            return
        self._stopped = True
        del self._bus._live[self._name]
        if self._task is not None:
            self._task.cancel()

    async def aclose(self) -> None:
        """구독을 끝내고 처리기가 멈추기를 기다린다. 남은 신호는 버린다. 멱등.

        처리기 안에서 부르면 그 처리기가 그 자리에서 취소된다(자기 자신을 기다릴 수는 없다).
        """
        self.stop()
        if self._task is not None:
            await asyncio.wait((self._task,))

    async def _consume(self) -> None:
        while True:
            await self._wake.wait()
            self._wake.clear()
            while self._queue:
                await self._handle(self._queue.popleft())

    async def _handle(self, record: EventRecord) -> None:
        """처리기를 한 번 부른다. 처리기가 무엇을 하든 구독은 멈추라고 할 때만 끝난다."""
        try:
            await self._handler(record)
        except (GeneratorExit, KeyboardInterrupt, SystemExit):
            raise
        except BaseException as error:
            if isinstance(error, asyncio.CancelledError) and self._stopping():
                raise
            # 멈추라고 한 적이 없는 `CancelledError`는 처리기가 기다리던 다른 태스크의 취소가 새어
            # 나온 것이다. 이것이든 `Exception`이 아닌 다른 실패든 그대로 올리면, 구독은 남은 채
            # 소비 태스크만 끝나 다시는 깨어나지 않는다.
            self._note_error(record)
        else:
            self._delivered += 1
        if self._stopping():
            raise asyncio.CancelledError  # 처리기가 취소를 삼켰거나 정리하다 다른 예외를 냈다

    def _stopping(self) -> bool:
        """멈추라는 요청을 받았는가.

        닫힌 구독은 처리기가 `uncancel()`로 취소를 거둬들여도 닫힌 것이다. 루프가 끝나며 남은
        태스크를 거둘 때처럼, 구독을 닫지 않고 태스크만 취소한 것도 요청이다.
        """
        task = asyncio.current_task()
        return self._stopped or (task is not None and task.cancelling() > 0)

    def _note_error(self, record: EventRecord) -> None:
        self._errors += 1
        log.exception(
            "이벤트 처리기가 실패했다: %s ← %s #%d",
            self._name,
            record.type,
            record.id,
            extra={"event": "bus_handler_failed"},
        )


def _loop_is_running() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True

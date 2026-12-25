"""스레드에서 도는 작업을 세고, 순서 있는 작업(SQLite)을 한 번에 하나씩 돌린다(testing.md 4.2절).

여기 적힌 작업이 하나라도 남아 있으면 가상 시간은 가지 않는다.

시계가 붙은 루프에서 순서 있는 작업은 **루프가 한가할 때만** 제출한 순서대로 시작하고, 끝나면 다시
한가할 때 넘긴다. 결과를 넘기는 순서만 맞추는 것으로는 모자라다. 스레드 여럿이 함께 돌면 한 연결의
읽기가 다른 연결의 커밋을 보는지가 스레드의 빠르기에 달리고, 도착하는 대로 넘기면 앞뒤 작업의
뒤처리가 섞인다. 어느 쪽이든 같은 seed가 다른 원장을 만든다.
"""

import asyncio
from typing import Final

# 추적 작업을 도는 내부 태스크의 이름. 주인 태스크가 끝까지 기다리므로 누수로 세지 않는다.
TRACKED_TASK_NAME: Final = "vtime.tracked"


class Quiescence:
    """루프 스레드에서만 쓴다."""

    def __init__(self) -> None:
        self._inflight = 0
        self._next = 0  # 다음에 내줄 순번
        self._head = 0  # 지금 돌고 있거나 다음에 돌 순번
        self._starting: dict[int, asyncio.Future[None]] = {}  # 시작할 차례를 기다린다
        self._ending: dict[int, asyncio.Future[None]] = {}  # 스레드에서 끝나 넘겨지기를 기다린다
        # 참이면 selector가 한가한 지점마다 _step을 부른다. 거짓이면 차례가 오는 즉시 나아간다.
        self._driven = False
        # 무엇이든 움직일 때마다 오른다. 멈춘 작업과 줄줄이 이어지는 작업을 가르는 데 쓴다.
        self._changes = 0

    @property
    def inflight(self) -> int:
        """아직 넘기지 않은 작업 수."""
        return self._inflight

    def begin(self) -> int:
        """순서 있는 작업을 적고 순번을 받는다. 받은 순번은 반드시 `end`로 끝낸다."""
        seq = self._next
        self._next += 1
        self.enter()
        return seq

    async def end(self, seq: int) -> None:
        """더 낮은 순번이 전부 넘겨질 때까지 기다린 뒤 끝낸다.

        기다리던 쪽이 취소돼도 순번은 제 차례에 넘어간다(뒤 작업이 막히지 않는다).
        """
        await self._turn(self._ending, seq)

    def enter(self) -> None:
        """순서 없는 작업(executor)을 시작한다.

        순서를 주지 않는 이유: 스레드 함수가 `run_coroutine_threadsafe`로 루프의 일을 기다릴 수
        있다. 그 일의 SQLite 작업이 이 작업 뒤로 밀리면 서로를 기다린다.
        """
        self._inflight += 1
        self._changes += 1

    def leave(self) -> None:
        self._inflight -= 1
        self._changes += 1

    # ------------------------------------------------------------- vtime 안에서만 쓴다

    async def _start(self, seq: int) -> None:
        """앞의 작업이 전부 넘겨질 때까지 기다린다. 돌아오면 이 작업만 돈다."""
        await self._turn(self._starting, seq)

    async def _turn(self, waiting: dict[int, asyncio.Future[None]], seq: int) -> None:
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        waiting[seq] = turn
        self._changes += 1
        if not self._driven:
            self._run_ready()
        await turn

    def _drive(self, driven: bool) -> None:
        self._driven = driven
        if not driven:
            self._run_ready()

    def _step(self) -> bool:
        """맨 앞 작업을 한 걸음 보낸다(시작하거나 넘긴다). 도는 중이거나 작업이 없으면 거짓."""
        turn = self._starting.pop(self._head, None)
        if turn is None:
            turn = self._ending.pop(self._head, None)
            if turn is None:
                return False
            self._head += 1
            self.leave()
        if not turn.done():
            turn.set_result(None)
        return True

    def _run_ready(self) -> None:
        while self._step():
            pass

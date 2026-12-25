"""`@virtual`: 비동기 테스트를 가상 시간으로 돌리는 데코레이터(testing.md 4.8절)."""

import functools
import inspect
from collections.abc import Callable, Coroutine
from datetime import date, datetime, time
from typing import Any, Final, overload

from kiwoom_agent.core.timeutil import kst_instant
from kiwoom_agent.vtime.clock import VirtualClock
from kiwoom_agent.vtime.loop import RealIo, run_virtual

# 정상일(testkit.dates.D0)의 하루 시작. 이 모듈은 core와 vtime만 import하므로 직접 만든다.
VIRTUAL_DEFAULT_START: Final[datetime] = kst_instant(date(2026, 12, 23), time(8, 20))


@overload
def virtual[T](fn: Callable[..., Coroutine[Any, Any, T]], /) -> Callable[..., T]: ...


@overload
def virtual[T](
    *,
    start: datetime | None = None,
    auto: bool = True,
    real_io: RealIo = "none",
    leak_check: bool = True,
) -> Callable[[Callable[..., Coroutine[Any, Any, T]]], Callable[..., T]]: ...


def virtual(
    fn: Callable[..., Coroutine[Any, Any, Any]] | None = None,
    *,
    start: datetime | None = None,
    auto: bool = True,
    real_io: RealIo = "none",
    leak_check: bool = True,
) -> Any:
    """테스트마다 새 가상 루프를 만들어 돌린다. `clock` 인자가 있으면 그 시계를 키워드로 넣는다.

    pytest가 보기에는 동기 함수다. 그래서 동기 픽스처, `parametrize`, 클래스 메서드와는 함께 쓰고
    비동기 픽스처와는 함께 쓰지 못한다.

    Raises:
        TypeError: `async def`가 아닌 것에 붙였다(데코레이션 시점).
    """

    def decorate(test: Callable[..., Coroutine[Any, Any, Any]]) -> Callable[..., Any]:
        if not inspect.iscoroutinefunction(test):
            raise TypeError(f"@virtual은 async def 함수에만 붙인다: {test!r}")
        signature = inspect.signature(test)
        wants_clock = "clock" in signature.parameters

        @functools.wraps(test)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            async def main(clock: VirtualClock) -> Any:
                injected = {"clock": clock} if wants_clock else {}
                return await test(*args, **kwargs, **injected)

            return run_virtual(
                main,
                start=start or VIRTUAL_DEFAULT_START,
                auto=auto,
                real_io=real_io,
                leak_check=leak_check,
            )

        attributes = vars(wrapper)
        # 남겨 두면 플러그인이 원래의 코루틴 함수를 찾아내 자기 루프에서 돌리려 한다.
        del attributes["__wrapped__"]
        # pytest가 `clock`을 픽스처로 찾지 않게 한다.
        attributes["__signature__"] = signature.replace(
            parameters=[item for item in signature.parameters.values() if item.name != "clock"]
        )
        # 플러그인이 알아보는 표시: 루프의 누수 검사는 run_virtual이 한다.
        attributes["__kiwoom_virtual__"] = True
        return wrapper

    return decorate if fn is None else decorate(fn)

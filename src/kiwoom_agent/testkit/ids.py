"""결정적인 id·난수와 기본 종목(testing.md 5.2절).

프로덕션이 무작위로 받는 값을 순번으로 준다. 같은 순서로 부르면 같은 값이 나오므로 두 번 돌린
원장이 서로 같다.
"""

from collections.abc import Sequence
from itertools import cycle
from typing import Final

SEED0: Final = 20261223

# 빌더의 기본 종목. 실제로 상장된 종목이 아니라서 시드나 실서버의 데이터와 섞이지 않는다.
SYM_A: Final = "990001"
SYM_B: Final = "990002"
SYM_C: Final = "990003"
SYM_ETF: Final = "990101"

_UUID_DIGITS: Final = 12


class SeqIdFactory:
    """`core.ids.IdFactory`의 순번 구현. `token_hex`와 `uuid`가 순번 하나를 나눠 쓴다."""

    def __init__(self, start: int = 1) -> None:
        if start < 0:
            raise ValueError("start는 0 이상이어야 한다")
        self._start = start
        self.count = 0  # 지금까지 부른 횟수

    def token_hex(self, nbytes: int) -> str:
        return self._next_hex(2 * nbytes)

    def uuid(self) -> str:
        """UUID 버전 4 모양의 32자. 포트의 계약대로 하이픈이 없다."""
        return "00000000" + "0000" + "4000" + "8000" + self._next_hex(_UUID_DIGITS)

    def _next_hex(self, digits: int) -> str:
        text = format(self._start + self.count, "x").zfill(digits)
        self.count += 1
        # 짧은 토큰에서 순번이 넘치면 아래 자리만 남긴다. 길이가 계약이다.
        return text[len(text) - digits :]


class SeqRng:
    """`core.ports_services.Rng`의 구현. 정해 둔 값을 차례로 돌려쓴다."""

    def __init__(self, values: Sequence[float] = (0.5,)) -> None:
        if not values or not all(0.0 <= value < 1.0 for value in values):
            raise ValueError("[0, 1) 안의 값이 하나 이상 있어야 한다")
        self._values = cycle(tuple(values))

    def random(self) -> float:
        return next(self._values)

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * next(self._values)

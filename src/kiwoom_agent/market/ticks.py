"""호가 단위와 가격제한폭(marketdata.md 3.1절). 순수 함수이고 I/O가 없다.

유효 가격은 자기 구간의 호가 단위로 나누어떨어지는 양의 정수다. 매수는 내리고 매도는 올린다는
선택은 호출자의 몫이다. 신규 상장일·정리매매·배수형 상품의 제한폭은 ±30%가 아니므로 호출자가
`price_limits`를 부르지 않는다.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from types import MappingProxyType
from typing import Final, NamedTuple

from kiwoom_agent.core.enums import InstrumentClass, Market, Rounding

LIMIT_PCT: Final = 30  # 가격제한폭(%)

# (구간의 첫 가격, 호가 단위), 높은 구간부터. 2023-01-25 이후 유가증권·코스닥 공통이다.
_STOCK: Final = (
    (500_000, 1_000),
    (200_000, 500),
    (50_000, 100),
    (20_000, 50),
    (5_000, 10),
    (2_000, 5),
    (1, 1),
)
_ETP: Final = ((2_000, 5), (1, 1))

# 구간의 경계는 양쪽 구간의 호가 단위로 나누어떨어져야 한다. 아래 함수들은 이 성질 덕에 반올림이
# 구간을 넘어가도 유효 가격을 낸다.
TICK_BANDS: Final[Mapping[tuple[Market, InstrumentClass], tuple[tuple[int, int], ...]]] = (
    MappingProxyType(
        {
            (Market.KOSPI, InstrumentClass.STOCK): _STOCK,
            (Market.KOSPI, InstrumentClass.ETF): _ETP,
            (Market.KOSPI, InstrumentClass.ETN): _ETP,
            (Market.KOSDAQ, InstrumentClass.STOCK): _STOCK,
            (Market.KOSDAQ, InstrumentClass.ETF): _ETP,
            (Market.KOSDAQ, InstrumentClass.ETN): _ETP,
        }
    )
)


class PriceLimits(NamedTuple):
    lower: int  # 하한가
    upper: int  # 상한가


# --------------------------------------------------------------------------- 호가 단위


def tick_size(price: int, market: Market, instrument_class: InstrumentClass) -> int:
    """`price`가 속한 구간의 호가 단위. 가격이 양수가 아니면 ValueError."""
    for start, tick in TICK_BANDS[market, instrument_class]:
        if price >= start:
            return tick
    raise ValueError(f"가격은 양수여야 한다: {price}")


def is_on_tick(price: int, market: Market, instrument_class: InstrumentClass) -> bool:
    """유효 가격인가. 0 이하도 예외 없이 거짓이다."""
    return price > 0 and price % tick_size(price, market, instrument_class) == 0


# --------------------------------------------------------------------------- 반올림


def _whole(value: int | Decimal, rounding: str) -> int:
    return value if isinstance(value, int) else int(value.to_integral_value(rounding=rounding))


def floor_tick(value: int | Decimal, market: Market, instrument_class: InstrumentClass) -> int:
    """`value` 이하의 가장 높은 유효 가격. 1원 미만이면 그런 가격이 없으므로 ValueError."""
    price = _whole(value, ROUND_FLOOR)
    return price - price % tick_size(price, market, instrument_class)


def ceil_tick(value: int | Decimal, market: Market, instrument_class: InstrumentClass) -> int:
    """`value` 이상의 가장 낮은 유효 가격.

    1원 미만은 1원으로 올린다. 청산 가격의 식이 0 이하로 내려가도 예외로 죽지 않아야 한다.
    """
    price = max(1, _whole(value, ROUND_CEILING))
    to_next = -price % tick_size(price, market, instrument_class)
    return price + to_next


def round_to_tick(
    value: int | Decimal, market: Market, instrument_class: InstrumentClass, *, mode: Rounding
) -> int:
    """`mode` 방향의 유효 가격. `ROUND`는 가까운 쪽이고 거리가 같으면 아래다.

    Raises:
        ValueError: `FLOOR`나 `ROUND`인데 `value`가 1원 미만이다.
    """
    match mode:
        case Rounding.FLOOR:
            return floor_tick(value, market, instrument_class)
        case Rounding.CEIL:
            return ceil_tick(value, market, instrument_class)
        case Rounding.ROUND:
            below = floor_tick(value, market, instrument_class)
            above = ceil_tick(value, market, instrument_class)
            return above if above - value < value - below else below


# --------------------------------------------------------------------------- 틱 단위의 이동


def _require_on_tick(price: int, market: Market, instrument_class: InstrumentClass) -> None:
    if not is_on_tick(price, market, instrument_class):
        raise ValueError(f"호가 단위에 맞지 않는 가격이다: {price}")


def add_ticks(price: int, n: int, market: Market, instrument_class: InstrumentClass) -> int:
    """유효 가격에서 `n`틱 옮긴 가격(음수면 아래로).

    Raises:
        ValueError: `price`가 유효 가격이 아니거나 1원 아래로 내려간다.
    """
    _require_on_tick(price, market, instrument_class)
    for _ in range(abs(n)):
        # 경계에서 내려갈 때는 아래 구간의 단위를 쓴다(50,000 → 49,950).
        if n > 0:
            price += tick_size(price, market, instrument_class)
        else:
            price -= tick_size(price - 1, market, instrument_class)
    return price


def ticks_between(low: int, high: int, market: Market, instrument_class: InstrumentClass) -> int:
    """두 유효 가격 사이의 틱 수.

    Raises:
        ValueError: 유효 가격이 아니거나 `low`가 `high`보다 높다.
    """
    _require_on_tick(low, market, instrument_class)
    _require_on_tick(high, market, instrument_class)
    if low > high:
        raise ValueError(f"낮은 가격이 높은 가격보다 높다: {low} > {high}")
    count = 0
    for start, tick in TICK_BANDS[market, instrument_class]:
        bottom = max(low, start)
        if high > bottom:
            count += (high - bottom) // tick
            high = bottom
    return count


# --------------------------------------------------------------------------- 가격제한폭


def price_limits(prev_close: int, market: Market, instrument_class: InstrumentClass) -> PriceLimits:
    """기준가의 상·하한가. 폭은 기준가의 호가 단위 미만을 버리고, 두 가격은 안쪽으로 맞춘다.

    Raises:
        ValueError: 기준가가 양수가 아니다.
    """
    width = prev_close * LIMIT_PCT // 100
    width -= width % tick_size(prev_close, market, instrument_class)
    return PriceLimits(
        lower=ceil_tick(prev_close - width, market, instrument_class),
        upper=floor_tick(prev_close + width, market, instrument_class),
    )


# --------------------------------------------------------------------------- 종목군에 묶은 규칙


@dataclass(frozen=True, slots=True)
class TickRule:
    """한 종목군에 묶은 위의 함수들."""

    market: Market
    instrument_class: InstrumentClass

    def size(self, price: int) -> int:
        return tick_size(price, self.market, self.instrument_class)

    def floor(self, value: int | Decimal) -> int:
        return floor_tick(value, self.market, self.instrument_class)

    def ceil(self, value: int | Decimal) -> int:
        return ceil_tick(value, self.market, self.instrument_class)

    def add(self, price: int, n: int) -> int:
        return add_ticks(price, n, self.market, self.instrument_class)

    def between(self, low: int, high: int) -> int:
        return ticks_between(low, high, self.market, self.instrument_class)

    def limits(self, prev_close: int) -> PriceLimits:
        return price_limits(prev_close, self.market, self.instrument_class)


def rule_for(market: Market, instrument_class: InstrumentClass) -> TickRule:
    return TickRule(market, instrument_class)

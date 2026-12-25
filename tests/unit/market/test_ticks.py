"""호가 단위와 가격제한폭(marketdata.md 3.1절, 6.1절)."""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterator
from decimal import Decimal
from functools import cache
from itertools import pairwise, product

import pytest

from kiwoom_agent.core.enums import InstrumentClass, Market, Rounding
from kiwoom_agent.market.ticks import (
    TICK_BANDS,
    PriceLimits,
    add_ticks,
    ceil_tick,
    floor_tick,
    is_on_tick,
    price_limits,
    round_to_tick,
    rule_for,
    tick_size,
    ticks_between,
)

type Group = tuple[Market, InstrumentClass]

STOCK: Group = (Market.KOSPI, InstrumentClass.STOCK)
ETF: Group = (Market.KOSPI, InstrumentClass.ETF)
BOTH = pytest.mark.parametrize("group", [STOCK, ETF], ids=["stock", "etf"])

# 전수 검사는 나눠 돌린다. 한 번에 돌리면 단위 테스트 하나의 시간 한도를 넘는다.
CHUNK = 50_000

# 규정의 표를 구현과 따로 옮겨 적은 것: (이 가격 미만, 호가 단위). 끝은 시험하는 범위의 끝이다.
END = 2_100_000
TABLE = {
    STOCK: (
        (2_000, 1),
        (5_000, 5),
        (20_000, 10),
        (50_000, 50),
        (200_000, 100),
        (500_000, 500),
        (END, 1_000),
    ),
    ETF: ((2_000, 1), (END, 5)),
}


@cache
def _valid_prices(group: Group) -> tuple[int, ...]:
    """1원부터 `END` 아래까지 한 틱씩 올라간 유효 가격 전부."""

    def climb() -> Iterator[int]:
        price = 1
        for below, tick in TABLE[group]:
            while price < below:
                yield price
                price += tick

    return tuple(climb())


# --------------------------------------------------------------------------- 표


def test_tick_table_golden() -> None:
    stock = {
        1: 1,
        1_999: 1,
        2_000: 5,
        4_999: 5,
        5_000: 10,
        19_999: 10,
        20_000: 50,
        49_999: 50,
        50_000: 100,
        199_999: 100,
        200_000: 500,
        499_999: 500,
        500_000: 1_000,
        1_000_000: 1_000,
    }
    etp = {1: 1, 1_999: 1, 2_000: 5, 50_000: 5, 1_000_000: 5}
    for market, instrument_class in product(Market, InstrumentClass):
        golden = stock if instrument_class is InstrumentClass.STOCK else etp
        found = {price: tick_size(price, market, instrument_class) for price in golden}
        assert found == golden, (market, instrument_class)


def test_band_edges_divisible() -> None:
    assert set(TICK_BANDS) == set(product(Market, InstrumentClass))
    for bands in TICK_BANDS.values():
        assert bands[-1][0] == 1
        for (edge, above), (next_edge, below) in pairwise(bands):
            assert edge > next_edge
            assert edge % above == 0
            assert edge % below == 0


# --------------------------------------------------------------------------- 반올림


@pytest.mark.parametrize(
    ("function", "value", "expected"),
    [
        (floor_tick, Decimal("70123.4"), 70_100),
        (ceil_tick, Decimal("70123.4"), 70_200),
        (floor_tick, 49_990, 49_950),
        (ceil_tick, 49_990, 50_000),
        (ceil_tick, 49_960, 50_000),
        (ceil_tick, Decimal("199950.01"), 200_000),
        (floor_tick, 2_003, 2_000),
        (ceil_tick, 1_999, 1_999),
        (ceil_tick, Decimal("1999.5"), 2_000),
        (ceil_tick, 0, 1),
        # 소수부가 아무리 작아도 방향을 지킨다.
        (floor_tick, Decimal("69999.9999999999999999999999999999"), 69_900),
        (ceil_tick, Decimal("70000.0000000000000000000000000001"), 70_100),
        (floor_tick, Decimal("7.0E+4"), 70_000),
    ],
)
def test_floor_ceil_golden(
    function: Callable[[int | Decimal, Market, InstrumentClass], int],
    value: int | Decimal,
    expected: int,
) -> None:
    assert function(value, *STOCK) == expected


@BOTH
@pytest.mark.parametrize("start", range(1, 600_001, CHUNK))
def test_floor_ceil_exhaustive(group: Group, start: int) -> None:
    """1~600,000원 전부. 유효 가격은 그대로고, 그 사이의 값은 양옆의 유효 가격이 된다."""
    prices = _valid_prices(group)
    first, last = bisect_right(prices, start) - 1, bisect_left(prices, start + CHUNK)
    wrong = []
    for low, high in pairwise(prices[first : last + 1]):
        for value in range(low, high):
            on_tick = value == low
            expected = (low, low if on_tick else high, on_tick)
            found = (
                floor_tick(value, *group),
                ceil_tick(value, *group),
                is_on_tick(value, *group),
            )
            if found != expected:
                wrong.append((value, found, expected))
    assert wrong[:5] == []


@pytest.mark.parametrize(
    ("group", "value", "floor", "ceil", "nearest"),
    [
        (STOCK, 70_000, 70_000, 70_000, 70_000),
        (STOCK, 70_049, 70_000, 70_100, 70_000),
        (STOCK, 70_050, 70_000, 70_100, 70_000),  # 거리가 같으면 아래
        (STOCK, Decimal("70050.0001"), 70_000, 70_100, 70_100),
        (STOCK, 49_975, 49_950, 50_000, 49_950),
        (STOCK, 49_976, 49_950, 50_000, 50_000),  # 구간의 경계로 올라간다
        (ETF, Decimal("10002.5"), 10_000, 10_005, 10_000),
        (ETF, 10_003, 10_000, 10_005, 10_005),
    ],
)
def test_round_to_tick_modes(
    group: Group, value: int | Decimal, floor: int, ceil: int, nearest: int
) -> None:
    found = {mode: round_to_tick(value, *group, mode=mode) for mode in Rounding}
    assert found == {Rounding.FLOOR: floor, Rounding.CEIL: ceil, Rounding.ROUND: nearest}


# --------------------------------------------------------------------------- 틱 단위의 이동


@BOTH
def test_add_ticks_and_between_inverse(group: Group) -> None:
    prices = _valid_prices(group)[:20_000]
    for low, high in pairwise(prices):
        assert add_ticks(low, 1, *group) == high
        assert add_ticks(high, -1, *group) == low
        assert ticks_between(low, high, *group) == 1

    for start in range(0, len(prices), 997):
        for distance in (0, 1, 7, 400):
            landed = add_ticks(prices[start], distance, *group)
            assert ticks_between(prices[start], landed, *group) == distance
            assert add_ticks(landed, -distance, *group) == prices[start]


@pytest.mark.parametrize(
    ("price", "n", "expected"),
    [
        (50_000, -1, 49_950),
        (50_000, 1, 50_100),
        (49_950, 2, 50_100),
        (2_000, -3, 1_997),
        (70_000, -3, 69_700),
        (70_000, 0, 70_000),
        (3, -2, 1),
    ],
)
def test_add_ticks_golden(price: int, n: int, expected: int) -> None:
    assert add_ticks(price, n, *STOCK) == expected


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (49_900, 50_200, 4),
        (69_900, 70_000, 1),
        (1_998, 2_010, 4),
        (70_000, 70_000, 0),
        # 모든 구간을 한 번에 지난다.
        (1, 501_000, 1_999 + 600 + 1_500 + 600 + 1_500 + 600 + 1),
    ],
)
def test_ticks_between_golden(low: int, high: int, expected: int) -> None:
    assert ticks_between(low, high, *STOCK) == expected


# --------------------------------------------------------------------------- 가격제한폭


@pytest.mark.parametrize(
    ("group", "prev_close", "lower", "upper"),
    [
        (STOCK, 70_000, 49_000, 91_000),
        (STOCK, 49_900, 34_950, 64_800),
        (STOCK, 1_995, 1_397, 2_590),
        (STOCK, 5_000, 3_500, 6_500),
        (STOCK, 199_900, 140_000, 259_500),
        (STOCK, 385_000, 269_500, 500_000),
        (STOCK, 1_000, 700, 1_300),
        (STOCK, 3, 3, 3),
        (STOCK, 1, 1, 1),
        # 폭(21,060원)을 기준가의 호가 단위로 버린다. 버리지 않으면 하한가가 49,150원이 된다.
        (STOCK, 70_200, 49_200, 91_200),
        (ETF, 10_000, 7_000, 13_000),
        (ETF, 35_125, 24_590, 45_660),
        (ETF, 1_990, 1_393, 2_585),
        (ETF, 2_005, 1_405, 2_605),
    ],
)
def test_price_limits_golden(group: Group, prev_close: int, lower: int, upper: int) -> None:
    limits = price_limits(prev_close, *group)
    assert limits == PriceLimits(lower=lower, upper=upper)
    assert (limits.lower, limits.upper) == (lower, upper)


@BOTH
@pytest.mark.parametrize("start", range(1, 1_500_001, CHUNK))
def test_price_limits_properties(group: Group, start: int) -> None:
    """1~1,500,000원 전부: 유효 가격이고, 기준가를 품고, ±30% 안이면서 필요 이상 좁지 않다."""
    wrong = []
    for base in range(start, start + CHUNK):
        lower, upper = price_limits(base, *group)
        valid = is_on_tick(lower, *group) and is_on_tick(upper, *group)
        inside = 7 * base <= 10 * lower and lower <= base <= upper and 10 * upper <= 13 * base
        # 폭의 절사가 줄이는 것은 기준가의 한 호가 미만, 안쪽으로 맞추는 것이 줄이는 것은 자기 한
        # 호가 미만이다.
        tick = tick_size(base, *group)
        reach_up = upper + tick_size(upper, *group) + tick
        reach_down = lower - tick_size(lower, *group) - tick
        wide = 10 * reach_up > 13 * base and 10 * reach_down < 7 * base
        if not (valid and inside and wide):
            wrong.append((base, lower, upper))
    assert wrong[:5] == []


# --------------------------------------------------------------------------- 묶은 규칙, 잘못된 입력


@pytest.mark.parametrize("group", list(product(Market, InstrumentClass)), ids="-".join)
def test_rule_for_matches_functions(group: Group) -> None:
    rule = rule_for(*group)
    assert (rule.market, rule.instrument_class) == group
    assert rule == rule_for(*group)
    for value in (1_998, 35_123, 70_123, Decimal("70123.4")):
        assert rule.floor(value) == floor_tick(value, *group)
        assert rule.ceil(value) == ceil_tick(value, *group)
    for price in (1_995, 35_000, 70_000):
        assert rule.size(price) == tick_size(price, *group)
        assert rule.add(price, 3) == add_ticks(price, 3, *group)
        assert rule.between(price, rule.add(price, 3)) == 3
    for prev_close in (1_990, 35_125, 70_000):  # 35,125원의 폭은 주식과 ETF가 다르다
        assert rule.limits(prev_close) == price_limits(prev_close, *group)


@pytest.mark.parametrize(
    "call",
    [
        lambda: tick_size(0, *STOCK),
        lambda: tick_size(-5, *STOCK),
        lambda: floor_tick(0, *STOCK),
        lambda: floor_tick(Decimal("0.99"), *STOCK),
        lambda: floor_tick(-1, *STOCK),
        lambda: round_to_tick(0, *STOCK, mode=Rounding.FLOOR),
        lambda: round_to_tick(Decimal("0.9"), *STOCK, mode=Rounding.ROUND),
        lambda: add_ticks(2_001, 1, *STOCK),
        lambda: add_ticks(2_001, 0, *STOCK),
        lambda: add_ticks(0, 1, *STOCK),
        lambda: add_ticks(1, -1, *STOCK),
        lambda: add_ticks(3, -4, *STOCK),
        lambda: ticks_between(2_001, 2_005, *STOCK),
        lambda: ticks_between(2_000, 2_003, *STOCK),
        lambda: ticks_between(0, 5, *STOCK),
        lambda: ticks_between(70_000, 69_900, *STOCK),
        lambda: price_limits(0, *STOCK),
        lambda: price_limits(-70_000, *STOCK),
    ],
)
def test_invalid_inputs(call: Callable[[], object]) -> None:
    with pytest.raises(ValueError, match="가격"):
        call()


def test_below_one_won_is_not_always_an_error() -> None:
    for value in (0, -100, Decimal("-0.5"), Decimal("0.2")):
        assert ceil_tick(value, *STOCK) == 1
        assert round_to_tick(value, *STOCK, mode=Rounding.CEIL) == 1
    assert [is_on_tick(price, *STOCK) for price in (0, -5, 1, 2_001, 2_005)] == [
        False,
        False,
        True,
        False,
        True,
    ]

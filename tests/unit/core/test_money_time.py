"""금액·수량·비율·시간의 표현 규칙(C14, 5.2절).

원화와 수량은 정수, 비율은 Decimal(JSON에서는 10진 문자열), 순간은 tz-aware UTC다.
이 규칙이 한 군데라도 새면 원장과 브로커의 대사가 반올림 오차로 어긋난다.
"""

import json
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import BaseModel, ValidationError

from kiwoom_agent.core import money, timeutil
from kiwoom_agent.core.enums import Rounding
from kiwoom_agent.core.money import Krw, KrwNonNeg, Price, Qty, QtyPos, Ratio
from kiwoom_agent.core.timeutil import KST, UtcDateTime


class _Amounts(BaseModel):
    krw: Krw = 0
    non_neg: KrwNonNeg = 0
    price: Price = 1
    qty: Qty = 0
    qty_pos: QtyPos = 1
    ratio: Ratio = Decimal(0)


class _Stamp(BaseModel):
    at: UtcDateTime


# --------------------------------------------------------------------------- 정수 타입


@pytest.mark.parametrize("bad", [1.0, "1", True, Decimal(1), None])
def test_krw_is_a_strict_integer(bad: object) -> None:
    with pytest.raises(ValidationError):
        _Amounts(krw=bad)


def test_krw_may_be_negative_but_bounded_types_are_not() -> None:
    assert _Amounts(krw=-1_500).krw == -1_500
    for field, value in (("non_neg", -1), ("price", 0), ("price", -5), ("qty", -1), ("qty_pos", 0)):
        with pytest.raises(ValidationError):
            _Amounts(**{field: value})
    assert _Amounts(non_neg=0, price=1, qty=0, qty_pos=1).qty == 0


@pytest.mark.parametrize("field", ["non_neg", "price", "qty", "qty_pos"])
def test_bounded_integer_types_reject_floats_and_strings(field: str) -> None:
    for bad in (2.0, "2", True):
        with pytest.raises(ValidationError):
            _Amounts(**{field: bad})


def test_integers_stay_integers_in_json() -> None:
    dumped = json.loads(_Amounts(krw=-7, price=70_000, qty=3).model_dump_json())
    assert dumped["krw"] == -7
    assert dumped["price"] == 70_000
    assert all(not isinstance(value, float) for value in dumped.values())
    with pytest.raises(ValidationError):
        _Amounts.model_validate_json('{"krw": 1.0}')


# --------------------------------------------------------------------------- 비율


@pytest.mark.parametrize(
    ("given", "expected"),
    [(Decimal("2.5"), Decimal("2.5")), (3, Decimal(3)), ("0.0015", Decimal("0.0015"))],
)
def test_ratio_accepts_decimal_int_and_decimal_text(given: object, expected: Decimal) -> None:
    assert _Amounts(ratio=given).ratio == expected


@pytest.mark.parametrize("bad", [2.5, 0.1, True, False, "NaN", "Infinity", "-Infinity", "abc", ""])
def test_ratio_rejects_floats_bools_and_non_finite(bad: object) -> None:
    with pytest.raises(ValidationError):
        _Amounts(ratio=bad)


def test_ratio_is_a_decimal_string_in_json_and_round_trips_exactly() -> None:
    original = _Amounts(ratio=Decimal("2.50"))
    text = original.model_dump_json()
    assert json.loads(text)["ratio"] == "2.50"
    restored = _Amounts.model_validate_json(text)
    assert restored == original
    assert str(restored.ratio) == "2.50"
    # 메모리에서는 Decimal 그대로다.
    assert original.model_dump()["ratio"] == Decimal("2.50")


def test_ratio_never_uses_exponent_notation_in_json() -> None:
    tiny = _Amounts(ratio=Decimal("1E-7"))
    assert json.loads(tiny.model_dump_json())["ratio"] == "0.0000001"
    assert json.loads(_Amounts(ratio=Decimal("1E+3")).model_dump_json())["ratio"] == "1000"


def test_json_numbers_with_a_fraction_are_refused_for_ratios() -> None:
    with pytest.raises(ValidationError):
        _Amounts.model_validate_json('{"ratio": 2.5}')
    assert _Amounts.model_validate_json('{"ratio": 2}').ratio == Decimal(2)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (Decimal("1E-7"), "0.0000001"),
        (Decimal("1E+3"), "1000"),
        (Decimal("-0.0"), "0.0"),
        (Decimal("2.50"), "2.50"),
        (Decimal("-12.3400"), "-12.3400"),
        (Decimal(0), "0"),
    ],
)
def test_decimal_to_text(value: Decimal, text: str) -> None:
    assert money.decimal_to_text(value) == text
    assert money.decimal_from_text(text) == value


@pytest.mark.parametrize("bad", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_decimal_to_text_rejects_non_finite(bad: Decimal) -> None:
    with pytest.raises(ValueError, match="유한"):
        money.decimal_to_text(bad)


@pytest.mark.parametrize("bad", ["", "  ", "abc", "NaN", "Infinity", "1,000", None])
def test_decimal_from_text_rejects_garbage(bad: object) -> None:
    with pytest.raises(ValueError, match=r"."):
        money.decimal_from_text(bad)


def test_decimal_from_text_strips_whitespace() -> None:
    assert money.decimal_from_text(" 2.5 ") == Decimal("2.5")


# --------------------------------------------------------------------------- 계산


def test_quantize_pct_rounds_half_up_to_four_places() -> None:
    assert money.PCT_PLACES == 4
    assert money.quantize_pct(Decimal("1.23455")) == Decimal("1.2346")
    assert money.quantize_pct(Decimal("1.23445")) == Decimal("1.2345")
    assert money.quantize_pct(Decimal("-1.23455")) == Decimal("-1.2346")
    assert money.quantize_pct(Decimal("1.5"), places=0) == Decimal(2)
    assert str(money.quantize_pct(Decimal(3))) == "3.0000"


def test_pct_change_and_pct_of() -> None:
    assert money.pct_change(10_500, 10_000) == Decimal("5.0000")
    assert money.pct_change(9_700, 10_000) == Decimal("-3.0000")
    assert money.pct_of(1, 3) == Decimal("33.3333")
    assert money.pct_of(Decimal("2.5"), 10) == Decimal("25.0000")
    # 기준이 0이면 0으로 채우지 않고 실패한다(없는 값을 지어내지 않는다).
    with pytest.raises(ValueError, match="기준값"):
        money.pct_change(100, 0)
    with pytest.raises(ValueError, match="전체"):
        money.pct_of(1, 0)


def test_krw_from_pct_always_rounds_toward_zero() -> None:
    assert money.krw_from_pct(1_000_001, Decimal("0.5")) == 5_000
    assert money.krw_from_pct(100_000_000, Decimal("15")) == 15_000_000
    assert money.krw_from_pct(999, Decimal("0.1")) == 0
    assert isinstance(money.krw_from_pct(1_000, Decimal("33.3")), int)


def test_unit_conversions() -> None:
    assert money.bps_to_pct(30) == Decimal("0.3")
    assert money.rate_to_pct(Decimal("0.0015")) == Decimal("0.15")
    assert money.notional_krw(70_000, 3) == 210_000
    assert money.spread_bps(9_990, 10_010) == Decimal("20.0000")
    for bid, ask in ((0, 10), (10, 0), (-1, 10)):
        with pytest.raises(ValueError, match="양수"):
            money.spread_bps(bid, ask)


@pytest.mark.parametrize(
    ("notional", "rate", "kwargs", "expected"),
    [
        (1_000_000, "0.00015", {}, 150),
        (999, "0.0015", {}, 1),  # 1.4985 → 버림
        (999, "0.0015", {"rounding": Rounding.CEIL}, 2),
        (999, "0.0015", {"rounding": Rounding.ROUND}, 1),
        (1_000, "0.0015", {"rounding": Rounding.ROUND}, 2),  # 1.5 → 사사오입
        (123_456, "0.0018", {"round_unit": 10}, 220),  # 222.2 → 10원 단위 버림
        (1_000, "0.00015", {"min_charge_krw": 100}, 100),
        (0, "0.00015", {"min_charge_krw": 100}, 0),  # 거래가 없으면 최소 수수료도 없다
        (5_000_000, "0", {}, 0),
    ],
)
def test_charge_krw(notional: int, rate: str, kwargs: dict[str, object], expected: int) -> None:
    charge = money.charge_krw(notional, Decimal(rate), **kwargs)
    assert charge == expected
    assert isinstance(charge, int)


def test_charge_krw_rejects_impossible_inputs() -> None:
    with pytest.raises(ValueError, match="음수"):
        money.charge_krw(-1, Decimal("0.001"))
    with pytest.raises(ValueError, match="단위"):
        money.charge_krw(1_000, Decimal("0.001"), round_unit=0)


def test_avg_price_and_usd_micros() -> None:
    assert money.avg_price(100_001, 3) == Decimal("33333.6667")
    with pytest.raises(ValueError, match="수량"):
        money.avg_price(100, 0)
    assert money.usd_to_micros(Decimal(5)) == 5_000_000
    assert money.usd_to_micros(Decimal("0.0000015")) == 2
    assert money.usd_to_micros(Decimal(0)) == 0


# --------------------------------------------------------------------------- 시간


def test_kst_is_a_fixed_offset() -> None:
    assert KST.utcoffset(None) == timedelta(hours=9)
    assert timeutil.KST_NAME == "Asia/Seoul"


def test_to_utc_requires_aware_datetimes() -> None:
    aware = datetime(2026, 12, 23, 9, 0, tzinfo=KST)
    converted = timeutil.to_utc(aware)
    assert converted == datetime(2026, 12, 23, 0, 0, tzinfo=UTC)
    assert converted.utcoffset() == timedelta(0)
    with pytest.raises(ValueError, match="naive"):
        timeutil.to_utc(datetime(2026, 12, 23, 9, 0))
    assert timeutil.to_kst(converted).hour == 9


@pytest.mark.parametrize(
    "edge",
    [
        datetime.min.replace(tzinfo=KST),
        datetime.max.replace(tzinfo=timezone(timedelta(hours=-5))),
    ],
)
def test_instants_outside_the_utc_range_are_ordinary_validation_errors(edge: datetime) -> None:
    """끝값의 OverflowError가 그대로 새면 외부 입력 하나가 검증 오류가 아니라 500이 된다."""
    with pytest.raises(ValueError, match="UTC로 옮길 수 없는"):
        timeutil.to_utc(edge)
    with pytest.raises(ValidationError):
        _Stamp(at=edge)


def test_model_instants_are_normalised_to_utc() -> None:
    stamp = _Stamp(at=datetime(2026, 12, 23, 9, 0, tzinfo=KST))
    assert stamp.at.utcoffset() == timedelta(0)
    assert stamp.at.hour == 0
    other = _Stamp(at=datetime(2026, 12, 22, 19, 0, tzinfo=timezone(timedelta(hours=-5))))
    assert other.at == stamp.at
    assert _Stamp.model_validate_json('{"at": "2026-12-23T09:00:00+09:00"}') == stamp
    assert json.loads(stamp.model_dump_json())["at"] == "2026-12-23T00:00:00Z"
    assert _Stamp.model_validate_json(stamp.model_dump_json()) == stamp


@pytest.mark.parametrize("bad", [datetime(2026, 12, 23, 9, 0), "2026-12-23T09:00:00", "x"])
def test_model_instants_reject_naive_values(bad: object) -> None:
    with pytest.raises(ValidationError):
        _Stamp(at=bad)


def test_utc_text_is_fixed_width_and_sorts_like_time() -> None:
    instants = [
        datetime(2026, 12, 23, 0, 0, tzinfo=UTC),
        datetime(2026, 12, 23, 0, 0, 0, 1, tzinfo=UTC),
        datetime(2026, 12, 23, 0, 0, 1, tzinfo=UTC),
        datetime(2026, 12, 23, 9, 30, tzinfo=KST) + timedelta(hours=1),
        datetime(2027, 1, 4, 1, 0, tzinfo=UTC),
    ]
    texts = [timeutil.utc_text(instant) for instant in instants]
    assert texts[0] == "2026-12-23T00:00:00.000000Z"
    assert all(len(text) == timeutil.UTC_TEXT_LEN == 27 for text in texts)
    assert texts == sorted(texts)
    assert [timeutil.parse_utc_text(text) for text in texts] == instants
    # KST로 준 값도 UTC로 적힌다.
    assert timeutil.utc_text(datetime(2026, 12, 23, 9, 0, tzinfo=KST)) == texts[0]


@pytest.mark.parametrize(
    "bad",
    ["2026-12-23T00:00:00Z", "2026-12-23T00:00:00.000000+00:00", "2026-12-23 00:00:00.000000Z", ""],
)
def test_parse_utc_text_accepts_only_the_storage_format(bad: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        timeutil.parse_utc_text(bad)


def test_trade_date_is_the_kst_calendar_date() -> None:
    midnight_kst = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    assert timeutil.trade_date_of(midnight_kst) == date(2026, 12, 23)
    assert timeutil.trade_date_of(midnight_kst - timedelta(seconds=1)) == date(2026, 12, 22)
    with pytest.raises(ValueError, match="naive"):
        timeutil.trade_date_of(datetime(2026, 12, 23, 0, 0))


def test_kst_wall_time_conversions() -> None:
    opening = timeutil.kst_instant(date(2026, 12, 23), time(9, 0))
    assert opening == datetime(2026, 12, 23, 0, 0, tzinfo=UTC)
    assert timeutil.kst_time_of(opening) == time(9, 0)
    assert timeutil.slot_text(opening + timedelta(minutes=10)) == "0910"
    # 새해 첫 거래일의 10시 개장도 같은 함수로 계산한다.
    late_open = timeutil.kst_instant(date(2027, 1, 4), time(10, 0))
    assert late_open == datetime(2027, 1, 4, 1, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="KST"):
        timeutil.kst_instant(date(2026, 12, 23), time(9, 0, tzinfo=UTC))
    assert timeutil.seconds_between(opening, late_open) == 12 * 86_400 + 3_600


def test_hhmm_and_date_text() -> None:
    assert timeutil.parse_hhmm("09:05") == time(9, 5)
    assert timeutil.hhmm_text(time(15, 30, 59)) == "15:30"
    assert timeutil.hhmm_text(timeutil.parse_hhmm("00:00")) == "00:00"
    for bad in ("9:05", "0905", "09:5", "24:00", "09:60", "09:05:00", ""):
        with pytest.raises(ValueError, match=r"."):
            timeutil.parse_hhmm(bad)
    assert timeutil.date_text(date(2026, 12, 23)) == "2026-12-23"
    assert timeutil.parse_date_text("2026-12-23") == date(2026, 12, 23)
    for bad in ("20261223", "2026-12-3", "2026-13-01", ""):
        with pytest.raises(ValueError, match=r"."):
            timeutil.parse_date_text(bad)

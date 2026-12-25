"""값 코덱(`codec.py`). 골든 사례는 broker.md 3.9절의 표 그대로다.

지키는 원칙은 셋이다. (1) 빈 값과 읽지 못한 값은 0이 아니라 `None`이다. (2) 필수 필드의 문제는
한 번에 모아 이름만 알린다. (3) 목록을 찾지 못한 것은 "0건"이 아니다.
"""

import ast
import dataclasses
import hashlib
from collections.abc import Callable
from datetime import UTC, date, datetime, time
from decimal import Decimal
from functools import partial
from pathlib import Path

import pytest

from kiwoom_agent.broker.kiwoom import codec, spec
from kiwoom_agent.broker.kiwoom.spec import F, Kind, WireConfig, resolve_wire
from kiwoom_agent.core.enums import KiwoomEnv
from kiwoom_agent.core.errors import WireContractError

D = Decimal


def wire_with(**overrides: object) -> WireConfig:
    return resolve_wire(KiwoomEnv.SIM, overrides)


WIRE = wire_with()

# --------------------------------------------------------------------------- 값 하나

signed_price = partial(codec.price, abs_sign=False)


@pytest.mark.parametrize(
    ("function", "raw", "expected"),
    [
        (codec.price, "+70000", 70000),
        (codec.price, "-16500", 16500),
        (codec.price, "000000073000", 73000),
        (codec.price, 71800, 71800),
        (codec.price, "0", None),
        (codec.price, "", None),
        (codec.price, "46.25", None),
        (codec.price, True, None),
        (signed_price, "-16500", None),
        (codec.qty, "000000000000003", 3),
        (codec.qty, "+82", 82),
        (codec.qty, "-17", 17),
        (codec.qty, "0", 0),
        (codec.amount, "-00000000196888", -196888),
        (codec.amount, "--714", -714),
        (codec.amount, "1,234", 1234),
        (codec.amount, "000000017598258", 17598258),
        (codec.rate, "-52.71", D("-52.71")),
        (codec.rate, "+0.16", D("0.16")),
        (codec.rate, "46.25", D("46.25")),
        (codec.symbol, "A005930", "005930"),
        (codec.symbol, "005930_AL", "005930"),
        (codec.symbol, "Q500001", "500001"),
        (codec.symbol, "0015B0", "0015B0"),
        (codec.symbol, "5930", None),
        (codec.order_no, "0000139", "0000139"),
        (codec.order_no, " 0000139 ", "0000139"),
        (codec.order_no, "", None),
        (codec.parent_no, "0000000", None),
        (codec.parent_no, "0000014", "0000014"),
        (codec.time_kst, "154113", time(15, 41, 13)),
        (codec.time_kst, "13:05:43", time(13, 5, 43)),
        (codec.time_kst, "2561", None),
        (codec.return_code, 0, 0),
        (codec.return_code, "0", 0),
        (codec.return_code, "0000", 0),
        (codec.return_code, 3, 3),
        (codec.return_code, "8005", 8005),
        (codec.return_code, None, None),
    ],
)
def test_golden_table(function: Callable[[object], object], raw: object, expected: object) -> None:
    result = function(raw)
    assert result == expected
    assert type(result) is type(expected)


def test_golden_datetime_is_aware_utc() -> None:
    raw = "20241107083713"
    from_kst = codec.datetime_kst(raw)
    from_utc = codec.datetime_kst(raw, tz=UTC)
    assert from_kst == datetime(2024, 11, 6, 23, 37, 13, tzinfo=UTC)
    assert from_utc == datetime(2024, 11, 7, 8, 37, 13, tzinfo=UTC)
    # 같은 순간이어도 KST로 남으면 `.date()`가 거래일처럼 보인다. 안에서는 늘 UTC다.
    assert from_kst.tzinfo is UTC


@pytest.mark.parametrize(
    ("function", "raw", "expected"),
    [
        # 부호는 하나라도 음수면 음수, 콤마는 자릿수와 상관없이 지운다.
        (codec.amount, "+-5", -5),
        (codec.amount, "-+5", -5),
        (codec.amount, "++5", 5),
        (codec.amount, " 1,234,567 ", 1234567),
        (codec.amount, -5, -5),
        (codec.amount, 5.0, 5),
        (codec.amount, "0", 0),
        (codec.amount, "-0", 0),
        (codec.qty, 3.0, 3),
        (codec.qty, -17, 17),
        (signed_price, "+70000", 70000),
        (codec.price, "-0", None),
        (codec.price, 0, None),
        (codec.price, "1", 1),
        (codec.rate, "0", D("0")),
        (codec.rate, 7, D("7")),
        (codec.rate, "1,234.50", D("1234.50")),
        # 접두·접미는 정해진 자리에서만 떼고, 코드 안의 글자는 건드리지 않는다.
        (codec.symbol, "A0015B0", "0015B0"),
        (codec.symbol, "J123456", "123456"),
        (codec.symbol, "A005930_NX", "005930"),
        (codec.symbol, " 005930 ", "005930"),
        (codec.symbol, "A12345", "A12345"),
        (codec.symbol, "B005930", None),
        (codec.symbol, "AA005930", None),
        (codec.symbol, "a005930", None),
        (codec.symbol, "005930_KS", None),
        (codec.symbol, "005930_", None),
        (codec.symbol, 5930, None),
        # 주문번호는 길이도 모양도 따지지 않는다.
        (codec.order_no, 139, "139"),
        (codec.order_no, "0000000", "0000000"),
        (codec.order_no, "AB-12", "AB-12"),
        (codec.parent_no, "0", None),
        (codec.parent_no, 0, None),
        (codec.text, " 삼성전자 ", "삼성전자"),
        (codec.text, 12, "12"),
        (codec.date_kst, "20240229", date(2024, 2, 29)),
        (codec.date_kst, 20240229, date(2024, 2, 29)),
        (codec.date_kst, "20230229", None),
        (codec.date_kst, "20241301", None),
        (codec.date_kst, "00000000", None),
        (codec.date_kst, "2024-02-29", None),
        (codec.date_kst, "202402291", None),
        (codec.time_kst, "000000", time(0, 0)),
        (codec.time_kst, "240000", None),
        (codec.time_kst, "156000", None),
        (codec.time_kst, "13:0543", None),
        (codec.time_kst, "9:05:43", None),
        (codec.datetime_kst, "20241107", None),
        (codec.datetime_kst, "20241107240000", None),
        (codec.datetime_kst, "20241307083713", None),
        (codec.datetime_kst, "00010101000000", None),  # UTC로 옮기면 달력 밖이다
        (codec.return_code, " 0 ", 0),
        (codec.return_code, "-1", -1),
    ],
)
def test_value_edges(function: Callable[[object], object], raw: object, expected: object) -> None:
    result = function(raw)
    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize("function", [codec.price, codec.qty, codec.amount, codec.rate])
@pytest.mark.parametrize(
    "raw",
    [
        "abc",
        "+",
        "--",
        "1.5.2",
        "12 34",
        "1_000",
        "1e3",
        ".5",
        "5.",
        ",5",
        "5원",
        "\uff11\uff12\uff13",  # 전각 숫자. int()는 읽어 버린다
        pytest.param("9" * 65, id="65자리"),
        pytest.param("9" * 5000, id="5000자리"),  # int()가 예외를 내는 길이
        1.5,
        1e300,
        float("nan"),
        float("inf"),
        b"100",
    ],
)
def test_unreadable_numbers_are_none(function: Callable[[object], object], raw: object) -> None:
    assert function(raw) is None


@pytest.mark.parametrize("raw", ["3.5", "3.00", "-0.0"])
@pytest.mark.parametrize("function", [codec.price, codec.qty, codec.amount])
def test_whole_numbers_reject_fractions(function: Callable[[object], object], raw: str) -> None:
    """끝자리가 0일 때만 읽히면 형식이 바뀐 것을 어떤 날은 알아채고 어떤 날은 놓친다."""
    assert function(raw) is None


def test_rate_has_no_negative_zero() -> None:
    assert str(codec.rate("-0.00")) == "0.00"


@pytest.mark.parametrize("raw", [True, False, "", " ", "0.0", "1,000", "--0", "abc", 0.0, "9" * 19])
def test_return_code_is_strict(raw: object) -> None:
    """0은 "성공"이다. 이상한 글을 0으로 읽느니 코드가 없다고 본다."""
    assert codec.return_code(raw) is None


# Kind마다 받은 글과 기대 값 한 쌍. 아래의 왕복 시험도 이 표를 쓴다.
SAMPLES: dict[Kind, tuple[str, object]] = {
    Kind.TEXT: (" 삼성전자 ", "삼성전자"),
    Kind.PRICE: ("-16500", 16500),
    Kind.QTY: ("-17", 17),
    Kind.AMOUNT: ("-1700", -1700),
    Kind.RATE: ("-52.71", D("-52.71")),
    Kind.CODE: ("A005930", "005930"),
    Kind.ORDER_NO: ("0000139", "0000139"),
    Kind.PARENT_NO: ("0000014", "0000014"),
    Kind.DATE: ("20241107", date(2024, 11, 7)),
    Kind.TIME: ("083713", time(8, 37, 13)),
    Kind.DATETIME: ("20241107083713", datetime(2024, 11, 6, 23, 37, 13, tzinfo=UTC)),
}


def test_convert_follows_the_kind() -> None:
    assert set(SAMPLES) == set(Kind)
    converted = {kind: codec.convert(kind, raw, wire=WIRE) for kind, (raw, _) in SAMPLES.items()}
    assert converted == {kind: value for kind, (_, value) in SAMPLES.items()}
    assert codec.convert(Kind.PARENT_NO, "0000000", wire=WIRE) is None
    assert codec.convert(Kind.ORDER_NO, "0000000", wire=WIRE) == "0000000"


@pytest.mark.parametrize("kind", Kind)
def test_empty_is_not_zero(kind: Kind) -> None:
    for blank in ("", "   ", "\t", None):
        assert codec.convert(kind, blank, wire=WIRE) is None
    for not_a_value in (True, False, [], ["1"], {}, {"a": 1}):
        assert codec.convert(kind, not_a_value, wire=WIRE) is None


def test_price_sign_switch() -> None:
    signed = wire_with(PRICE_ABS=False)
    assert codec.convert(Kind.PRICE, "-16500", wire=signed) is None
    assert codec.convert(Kind.PRICE, "+16500", wire=signed) == 16500


# --------------------------------------------------------------------------- 응답 한 건


def test_extract_converts_by_logical_name() -> None:
    fields = spec.TR[spec.API_QUOTE].scalars
    body = codec.to_wire_keys(
        fields, {"price": "-16500", "symbol": "A005930", "change": "-500", "volume": ""}
    )
    assert codec.extract(fields, body, wire=WIRE, api_id=spec.API_QUOTE) == {
        "price": 16500,
        "symbol": "005930",
        "base_price": None,
        "change": -500,
        "change_pct": None,
        "volume": None,  # 왔지만 비었다. 0주가 아니다
        "upper_limit": None,
        "lower_limit": None,
    }


def test_extract_missing_vs_empty() -> None:
    """키가 없는 것(모양이 바뀜)과 값이 빈 것(시장 상태일 수 있음)을 가르고, 문제를 전부 모은다."""
    fields = spec.TR[spec.API_BOOK].scalars
    body = codec.to_wire_keys(fields, {"ask1": "0", "bid1": "", "book_time": "읽을 수 없음"})
    with pytest.raises(WireContractError) as caught:
        codec.extract(fields, body, wire=WIRE, api_id=spec.API_BOOK)
    missing = codec.to_wire_keys(fields, {"ask1_qty": None, "bid1_qty": None})
    assert caught.value.api_id == spec.API_BOOK
    assert caught.value.missing_keys == tuple(missing)
    assert caught.value.unexpected_keys == ("ask1:empty", "bid1:empty")


def test_extract_error_carries_no_values() -> None:
    fields = (F("qty", ("k_qty",), Kind.QTY, required=True), F("no", ("k_no",), Kind.CODE, True))
    body = {"k_qty": "SECRET-1", "k_no": "SECRET-2"}
    with pytest.raises(WireContractError) as caught:
        codec.extract(fields, body, wire=WIRE, api_id="x")
    shown = f"{caught.value!s} {caught.value!r} {vars(caught.value)}"
    assert "qty:empty" in shown
    assert "SECRET" not in shown


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"a": "1", "b": "2"}, 1),  # 앞의 키가 이긴다
        ({"a": "", "b": "2"}, 2),
        ({"a": "?", "b": "2"}, 2),
        ({"b": "2"}, 2),
    ],
)
def test_extract_takes_the_first_readable_key(body: dict[str, object], expected: int) -> None:
    fields = (F("n", ("a", "b"), Kind.QTY, required=True),)
    assert codec.extract(fields, body, wire=WIRE, api_id="x") == {"n": expected}


def test_extract_reports_the_first_key_when_all_are_missing() -> None:
    fields = (F("n", ("a", "b"), Kind.QTY, required=True),)
    with pytest.raises(WireContractError) as caught:
        codec.extract(fields, {"c": "1"}, wire=WIRE, api_id="x")
    assert (caught.value.missing_keys, caught.value.unexpected_keys) == (("a",), ())


def test_fill_price_keys_follow_the_switch() -> None:
    """당일 체결의 단가 키는 표가 아니라 `FILLS_PRICE_KEYS`가 정한다(표에 없던 키도 된다)."""
    tr = spec.TR[spec.API_FILLS_TODAY]
    first, second = WIRE.fills_price_keys
    row = codec.to_wire_keys(tr.rows, {"order_no": "1", "symbol": "005930", "filled_qty": "3"})

    def fill_price(wire: WireConfig, **prices: object) -> object:
        return codec.extract(tr.rows, row | prices, wire=wire, api_id=tr.api_id)["fill_price"]

    both = {first: "70000", second: "69900"}
    assert fill_price(WIRE, **both) == 70000
    assert fill_price(WIRE, **{first: "", second: "69900"}) == 69900
    assert fill_price(wire_with(FILLS_PRICE_KEYS=[second]), **both) == 69900
    assert fill_price(wire_with(FILLS_PRICE_KEYS=["new_key"]), new_key="68000", **both) == 68000
    assert fill_price(wire_with(FILLS_PRICE_KEYS=["new_key"]), **both) is None

    # 이름이 같은 다른 TR의 단가는 이 스위치와 무관하다.
    history = spec.TR[spec.API_ORDER_HISTORY]
    named = ("order_no", "symbol", "qty", "remaining_qty", "filled_qty", "fill_price")
    past = codec.to_wire_keys(
        history.rows, dict(zip(named, ("1", "005930", "3", "0", "3", "70100"), strict=True))
    )
    values = codec.extract(
        history.rows, past, wire=wire_with(FILLS_PRICE_KEYS=["new_key"]), api_id=history.api_id
    )
    assert values["fill_price"] == 70100


@pytest.mark.parametrize(
    ("tz", "expected"),
    [
        ("KST", datetime(2024, 11, 6, 23, 37, 13, tzinfo=UTC)),
        ("UTC", datetime(2024, 11, 7, 8, 37, 13, tzinfo=UTC)),
    ],
)
def test_token_expiry_follows_the_switch(tz: str, expected: datetime) -> None:
    fields = spec.TR[spec.API_TOKEN_ISSUE].scalars
    body = codec.to_wire_keys(fields, {"token": "t", "expires_at": "20241107083713"})
    wire = wire_with(TOKEN_EXPIRES_TZ=tz)
    values = codec.extract(fields, body, wire=wire, api_id=spec.API_TOKEN_ISSUE)
    assert values["expires_at"] == expected


def test_bar_time_ignores_the_token_switch() -> None:
    fields = (F("at", ("k",), Kind.DATETIME, required=True),)
    wire = wire_with(TOKEN_EXPIRES_TZ="UTC")
    values = codec.extract(fields, {"k": "20241107083713"}, wire=wire, api_id=spec.API_MINUTE_BARS)
    assert values["at"] == datetime(2024, 11, 6, 23, 37, 13, tzinfo=UTC)


# --------------------------------------------------------------------------- 목록

OPEN = spec.TR[spec.API_OPEN_ORDERS]
FILLS = spec.TR[spec.API_FILLS_TODAY]
BARS = spec.TR[spec.API_MINUTE_BARS]


def _open_row(order_no: object = "0000139", **extra: object) -> dict[str, object]:
    values = {"order_no": order_no, "symbol": "005930", "qty": "3", "remaining_qty": "1"}
    return codec.to_wire_keys(OPEN.rows, values | extra)


def _padding_row(blank: object = "", quantity: object = "") -> dict[str, object]:
    """자리만 채운 행. 수량 칸은 다른 칸처럼 비어 오거나 0으로 채워 온다."""
    values = dict.fromkeys((field.name for field in OPEN.rows), blank)
    return codec.to_wire_keys(OPEN.rows, values | {"qty": quantity, "remaining_qty": quantity})


def test_rows_of_reads_the_list_in_order() -> None:
    rows = [_open_row("2"), _open_row("1"), _open_row("2")]
    assert codec.rows_of(OPEN, {"other": [_open_row("9")], str(OPEN.list_key): rows}) == rows
    assert codec.rows_of(OPEN, {str(OPEN.list_key): []}) == []


def test_rows_of_fallback_and_padding() -> None:
    """목록 키가 바뀌어도 행 표지로 찾는다. 패딩 행과 객체가 아닌 원소는 버린다."""
    real = [_open_row("0000139"), _open_row("0000140")]
    padding: list[object] = [_padding_row(), _padding_row("   ", "0000"), _padding_row(None, 0)]
    body = {
        "return_code": 0,
        "notices": [{"title": "공지"}],
        "empty": [],
        "renamed": [padding[0], real[0], "문자열", None, padding[1], {}, real[1], padding[2]],
        "later": [_open_row("0000999")],
    }
    assert codec.rows_of(OPEN, body) == real
    # 목록 키가 있어도 배열이 아니면 마찬가지다.
    assert codec.rows_of(OPEN, body | {str(OPEN.list_key): None}) == real
    # 패딩뿐이면 0건이다.
    assert codec.rows_of(OPEN, {str(OPEN.list_key): [*padding, {}, None, ""]}) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"return_code": 0, "return_msg": "정상"},
        {"renamed": []},  # 무엇의 목록인지 모르는 빈 배열은 "0건"의 증거가 아니다
        {"renamed": [{"title": "공지"}]},
        {str(OPEN.list_key): None},
        {str(OPEN.list_key): "없음"},
        {str(OPEN.list_key): [["0000139", "005930"]]},  # 행이 배열로 바뀌었다
        {str(OPEN.list_key): ["0000139", ""]},
    ],
)
def test_missing_list_is_not_an_empty_list(body: dict[str, object]) -> None:
    with pytest.raises(WireContractError) as caught:
        codec.rows_of(OPEN, body)
    assert caught.value.api_id == OPEN.api_id
    assert caught.value.missing_keys == (OPEN.list_key,)


def test_rows_without_marker_have_no_fallback() -> None:
    row = codec.to_wire_keys(BARS.rows, {"bar_time": "20241107090100"})
    with pytest.raises(WireContractError):
        codec.rows_of(BARS, {"renamed": [row]})


def test_padding_uses_marker_when_there_is_no_identity() -> None:
    values = {"symbol": "005930", "filled_qty": "0"}
    real = codec.to_wire_keys(FILLS.rows, values | {"order_no": "1"})
    padding = codec.to_wire_keys(FILLS.rows, values | {"order_no": ""})
    assert codec.rows_of(FILLS, {str(FILLS.list_key): [real, padding, real]}) == [real, real]


@pytest.mark.parametrize(
    ("api_id", "identity", "quantity"),
    [
        (spec.API_HOLDINGS, "symbol", "qty"),
        (spec.API_HOLDINGS, "symbol", "sellable_qty"),
        (spec.API_OPEN_ORDERS, "order_no", "qty"),
        (spec.API_OPEN_ORDERS, "order_no", "remaining_qty"),
        (spec.API_FILLS_TODAY, "order_no", "filled_qty"),
        (spec.API_ORDER_HISTORY, "order_no", "qty"),
        (spec.API_ORDER_HISTORY, "order_no", "remaining_qty"),
        (spec.API_ORDER_HISTORY, "order_no", "filled_qty"),
    ],
)
def test_account_row_with_a_quantity_is_never_padding(
    api_id: str, identity: str, quantity: str
) -> None:
    """번호나 종목만 비고 수량이 적힌 행을 버리면, 살아 있는 주문을 원장이 취소로 닫고 보유가
    사라진다. 남겨서 조회 전체가 닫힌 실패가 되게 한다(W-3)."""
    tr = spec.TR[api_id]
    for blank, written in (("", "000000000000010"), ("  ", "-3"), (None, 7), ("", "수량?")):
        values = dict.fromkeys((field.name for field in tr.rows), blank)
        row = codec.to_wire_keys(tr.rows, values | {quantity: written})
        assert codec.rows_of(tr, {str(tr.list_key): [row]}) == [row]
        with pytest.raises(WireContractError) as caught:
            codec.extract(tr.rows, row, wire=WIRE, api_id=api_id)
        assert f"{identity}:empty" in caught.value.unexpected_keys


def test_chart_row_without_a_time_is_padding() -> None:
    """차트는 빠진 봉이 있어도 되는 목록이라(`complete_required=False`) 식별 필드만 본다."""
    row = codec.to_wire_keys(BARS.rows, {"bar_time": "", "close": "70000", "volume": "10"})
    assert codec.rows_of(BARS, {str(BARS.list_key): [row]}) == []


def test_rows_are_kept_when_nothing_identifies_them() -> None:
    """표지도 식별도 없는 목록 TR이 생겼을 때 모든 행이 패딩으로 사라지면 안 된다."""
    plain = dataclasses.replace(OPEN, row_marker=None, row_identity=())
    rows = [_padding_row(), _open_row()]
    assert codec.rows_of(plain, {str(plain.list_key): rows}) == rows


def test_row_without_identity_key_is_not_padding() -> None:
    """행의 키 이름이 바뀌면 모든 행이 패딩처럼 보인다. 조용히 버리면 미체결 0건이 된다."""
    (key,) = codec.to_wire_keys(OPEN.rows, {"order_no": None})
    renamed = _open_row()
    renamed["new_order_no"] = renamed.pop(key)
    (row,) = codec.rows_of(OPEN, {str(OPEN.list_key): [renamed]})
    assert row == renamed
    with pytest.raises(WireContractError):
        codec.extract(OPEN.rows, row, wire=WIRE, api_id=OPEN.api_id)


def test_rows_of_scalar_tr_is_empty() -> None:
    assert codec.rows_of(spec.TR[spec.API_CASH], {"any": [{"a": 1}]}) == []


def test_unknown_top_keys_only_for_lists() -> None:
    holdings = spec.TR[spec.API_HOLDINGS]
    known = codec.to_wire_keys(holdings.scalars, {"total_eval": "1", "total_purchase": "1"})
    known |= dict.fromkeys((*holdings.extra_top, spec.K_RETURN_CODE, spec.K_RETURN_MSG))
    known[str(holdings.list_key)] = []
    assert codec.unknown_top_keys(holdings, known) == ()
    assert codec.unknown_top_keys(holdings, known | {"z_new": 1, "a_new": 2}) == ("a_new", "z_new")
    assert codec.unknown_top_keys(spec.TR[spec.API_QUOTE], {"z_new": 1}) == ()


# --------------------------------------------------------------------------- 보내는 방향


def test_enc_int_plain_decimal() -> None:
    assert [codec.enc_int(n) for n in (0, 7, 70000, 1234567)] == ["0", "7", "70000", "1234567"]


@pytest.mark.parametrize("value", [True, False, -1, 1.0, "3", None, D("3")])
def test_enc_int_rejects_bool_negative(value: object) -> None:
    with pytest.raises(ValueError, match="정수"):
        codec.enc_int(value)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", ["005930", "0015B0", "500001"])
def test_enc_symbol_passes_through(value: str) -> None:
    assert codec.enc_symbol(value) == value


@pytest.mark.parametrize(
    "value", ["", "5930", "A005930", "005930_NX", "005930_AL", "005930\n", " 005930", "0015b0"]
)
def test_enc_symbol_rejects_decorated_codes(value: str) -> None:
    """접미가 붙은 종목은 다른 거래소로 가는 주문이다."""
    with pytest.raises(ValueError, match="종목 코드"):
        codec.enc_symbol(value)


def test_enc_date() -> None:
    assert codec.enc_date(date(2024, 1, 5)) == "20240105"
    assert codec.enc_date(date(987, 1, 5)) == "09870105"  # strftime("%Y")는 네 자리를 채우지 않는다
    with pytest.raises(ValueError, match="순간"):
        codec.enc_date(datetime(2024, 1, 5, 20, 0, tzinfo=UTC))  # KST로는 이미 6일이다


@pytest.mark.parametrize("api_id", spec.TR)
def test_to_wire_keys_roundtrip(api_id: str) -> None:
    """16개 TR 전부: 논리 이름으로 만든 본문을 읽으면 처음의 값이 나온다."""
    tr = spec.TR[api_id]

    def raw(fields: tuple[F, ...]) -> dict[str, object]:
        return codec.to_wire_keys(fields, {field.name: SAMPLES[field.kind][0] for field in fields})

    def parsed(fields: tuple[F, ...]) -> dict[str, object]:
        return {field.name: SAMPLES[field.kind][1] for field in fields}

    body = raw(tr.scalars)
    assert len(body) == len(tr.scalars)
    assert codec.extract(tr.scalars, body, wire=WIRE, api_id=api_id) == parsed(tr.scalars)
    if tr.list_key is None:
        return
    body[tr.list_key] = [raw(tr.rows)]
    (row,) = codec.rows_of(tr, body)
    assert codec.extract(tr.rows, row, wire=WIRE, api_id=api_id) == parsed(tr.rows)
    assert codec.unknown_top_keys(tr, body) == ()


def test_to_wire_keys_builds_requests_and_rejects_typos() -> None:
    tr = spec.TR[spec.API_QUOTE]
    (only,) = tr.request
    assert codec.to_wire_keys(tr.request, {"symbol": "005930"}) == {only.key: "005930"}
    with pytest.raises(KeyError):
        codec.to_wire_keys(tr.request, {"simbol": "005930"})


# --------------------------------------------------------------------------- 키 대조


def test_key_diff() -> None:
    full = _open_row("1")
    (qty_key,) = codec.to_wire_keys(OPEN.rows, {"qty": None})
    without_qty = {key: value for key, value in full.items() if key != qty_key}
    rows = [full | {"new_row_key": "SECRET"}, without_qty, without_qty, _padding_row()]
    body = {
        spec.K_RETURN_CODE: 0,
        "z_top": "SECRET",
        "a_top": "SECRET",
        str(OPEN.list_key): rows,
    }
    diff = codec.key_diff(OPEN, body, wire=WIRE)
    assert diff.missing_required == (qty_key,)  # 두 행에서 빠졌어도 이름은 한 번이다
    assert diff.unknown_top == ("a_top", "z_top")
    assert diff.unknown_row == ("new_row_key",)
    assert diff.row_count == 3  # 패딩 행은 세지 않는다
    assert "SECRET" not in repr(diff)


def test_key_diff_reports_every_missing_scalar_in_order() -> None:
    cash = spec.TR[spec.API_CASH]
    required = {field.name: None for field in cash.scalars if field.required}
    diff = codec.key_diff(cash, {"unread_key": "1"}, wire=WIRE)
    assert diff.missing_required == tuple(codec.to_wire_keys(cash.scalars, required))
    # 실행 중의 드리프트(`unknown_top_keys`)와 달리 스칼라 TR의 모르는 키도 보여 준다.
    assert diff.unknown_top == ("unread_key",)
    assert (diff.unknown_row, diff.row_count) == ((), 0)


def test_key_diff_never_raises_when_the_list_is_missing() -> None:
    diff = codec.key_diff(OPEN, {"return_code": 0}, wire=WIRE)
    assert diff.missing_required == (OPEN.list_key,)
    assert diff.row_count == 0


def test_key_diff_looks_only_at_the_sample() -> None:
    rows = [_open_row(str(n)) for n in range(1, 4)]
    rows[2]["late_key"] = "1"
    body = {str(OPEN.list_key): rows}
    assert codec.key_diff(OPEN, body, wire=WIRE, sample_rows=2).unknown_row == ()
    assert codec.key_diff(OPEN, body, wire=WIRE, sample_rows=3).unknown_row == ("late_key",)
    assert codec.key_diff(OPEN, body, wire=WIRE, sample_rows=2).row_count == 3


def test_key_diff_knows_the_configured_fill_price_key() -> None:
    row = codec.to_wire_keys(FILLS.rows, {"order_no": "1", "symbol": "005930", "filled_qty": "3"})
    body = {str(FILLS.list_key): [row | {"new_key": "70000"}]}
    assert codec.key_diff(FILLS, body, wire=WIRE).unknown_row == ("new_key",)
    configured = wire_with(FILLS_PRICE_KEYS=["new_key"])
    assert codec.key_diff(FILLS, body, wire=configured).unknown_row == ()


# --------------------------------------------------------------------------- 지문과 가림


def test_key_fingerprint() -> None:
    assert codec.key_fingerprint("abc") == "ba7816bf"  # SHA-256("abc")의 공개된 값


@pytest.mark.parametrize("written", ["1234567890", "12345678-90", "1234-5678-90", " 1234 5678 90 "])
def test_account_identity_stable(written: str) -> None:
    """설정에 적은 표기와 조회로 받은 표기가 달라도 같은 계좌로 알아본다."""
    identity = codec.account_identity_of(written)
    assert identity.fingerprint == hashlib.sha256(b"acct:1234567890").hexdigest()
    assert identity.masked == "****7890"


def test_account_identity_differs_between_accounts() -> None:
    first, second = (codec.account_identity_of(n) for n in ("1234567890", "9934567890"))
    assert first.fingerprint != second.fingerprint
    assert codec.account_identity_of("1234").masked == "****1234"


@pytest.mark.parametrize("written", ["", "12", "1-2-3", "계좌없음", "\uff11\uff12\uff13\uff14"])
def test_account_identity_rejects_what_is_not_an_account(written: str) -> None:
    with pytest.raises(WireContractError) as caught:
        codec.account_identity_of(written)
    assert caught.value.api_id == spec.API_ACCOUNT_ID
    assert not written or written not in f"{caught.value} {vars(caught.value)}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"acctNo":"1234567890"}', '{"acctNo":"****7890"}'),
        ('{"acnt_no" : "12345678-90"}', '{"acnt_no" : "****7890"}'),
        ('{"acc_no":\n"1234567890","a":"1"}', '{"acc_no":\n"****7890","a":"1"}'),
        ('{"acctNo":1234567890}', '{"acctNo":"****7890"}'),
        (
            '[{"acctNo":"1234567890"},{"acctNo":"9876543210"}]',
            '[{"acctNo":"****7890"},{"acctNo":"****3210"}]',
        ),
        (  # 실시간 주문 프레임. 옆의 주문번호는 그대로 둔다
            '{"values":{"9201":"1234567890","9203":"0000139"}}',
            '{"values":{"9201":"****7890","9203":"0000139"}}',
        ),
        ('{"acctNo":"12345"}', '{"acctNo":"****2345"}'),
        ('{"acctNo":"1234"}', '{"acctNo":"****"}'),  # 끝 4자리가 곧 전부다
        ('{"acctNo":"abc"}', '{"acctNo":"****"}'),
        ('{"acctNo":"123456', '{"acctNo":"****3456'),  # 잘린 글도 가린다
        (  # 계좌가 여럿이면 배열로 올 수 있다. 배열 다음의 값은 그대로 둔다
            '{"acctNo":["1234567890", 9876543210],"ord_no":"1234567890"}',
            '{"acctNo":["****7890", "****3210"],"ord_no":"1234567890"}',
        ),
        (
            '{"acctNo":\n  [\n "1234567890"\n ]\n}',
            '{"acctNo":\n  [\n "****7890"\n ]\n}',
        ),
        (  # 안쪽 배열이 닫혀도 바깥 배열이 닫힐 때까지 가린다
            '{"acctNo":[["1234567890"],null,"12345678-90"],"a":"12345"}',
            '{"acctNo":[["****7890"],null,"****7890"],"a":"12345"}',
        ),
        (  # 안쪽 객체의 키 이름은 남기고 값을 가린다. 계좌번호로 보이는 키는 키도 가린다
            '{"acctNo":{"9201" : "1234567890","12345":"위탁"},"a":"12345"}',
            '{"acctNo":{"9201" : "****7890","****2345":"****"},"a":"12345"}',
        ),
        ('{"acctNo":[-,"1234567890"]}', '{"acctNo":[-,"****7890"]}'),  # JSON이 아닌 글
        ('{"acctNo":["1234567890","98765', '{"acctNo":["****7890","****8765'),
        ('{"acctNo":["12]34567890"],"a":"12345"}', '{"acctNo":["****7890"],"a":"12345"}'),
        ('{"acctNo":[],"a":"12345"}', '{"acctNo":[],"a":"12345"}'),
        ('{"acctNo":', '{"acctNo":'),
        ('{"acctNo":""}', '{"acctNo":""}'),
        ('{"acctNo":null}', '{"acctNo":null}'),
        ('{"ord_no":"1234567890"}', '{"ord_no":"1234567890"}'),
        ('{"my_acc_no":"1234567890"}', '{"my_acc_no":"1234567890"}'),
        ("계좌 정보 없음", "계좌 정보 없음"),
        ("", ""),
    ],
)
def test_mask_accounts(text: str, expected: str) -> None:
    assert codec.mask_accounts(text) == expected
    assert codec.mask_accounts(expected) == expected  # 두 번 가려도 같다


def test_mask_accounts_covers_every_account_key() -> None:
    fids = (spec.FID_ORDER["account"], spec.FID_BALANCE["account"])
    for key in (*spec.ACCOUNT_KEYS, *fids):
        assert codec.mask_accounts(f'{{"{key}":"1234567890"}}') == f'{{"{key}":"****7890"}}'


# --------------------------------------------------------------------------- 드리프트 억제


def test_drift_throttle_hourly() -> None:
    throttle = codec.DriftThrottle()

    def ask(at: float, api_id: str = "a", *, breaking: bool = False) -> bool:
        return throttle.should_report(api_id, breaking=breaking, now_monotonic=at)

    assert ask(100.0)
    assert not ask(100.0)
    assert not ask(3699.9)
    assert ask(3700.0)
    assert not ask(7299.9)  # 억제된 물음이 아니라 마지막으로 알린 때부터 센다
    assert ask(7300.0)


def test_drift_throttle_counts_separately() -> None:
    throttle = codec.DriftThrottle(interval_s=60.0)
    assert throttle.should_report("a", breaking=False, now_monotonic=0.0)
    # 사소한 드리프트를 방금 알렸어도 깨진 것은 알린다. 다른 TR도 마찬가지다.
    assert throttle.should_report("a", breaking=True, now_monotonic=1.0)
    assert throttle.should_report("b", breaking=False, now_monotonic=1.0)
    assert throttle.should_report("a", breaking=False, now_monotonic=60.0)
    assert not throttle.should_report("a", breaking=True, now_monotonic=60.0)


# --------------------------------------------------------------------------- 모듈의 성질


def test_codec_has_no_wire_literals() -> None:
    """이름 가드는 `broker/kiwoom/`을 보지 않는다. 이 파일이 규칙을 지키는지는 여기서 본다."""
    tree = ast.parse(Path(codec.__file__).read_text(encoding="utf-8"))
    literals = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    fids = {*spec.FID_ORDER.values(), *spec.FID_BALANCE.values()}
    assert literals & (spec.ALL_WIRE_NAMES | set(spec.ACCOUNT_KEYS) | fids) == set()

"""와이어 값과 파이썬 값 사이의 변환. 순수 함수뿐이고(예외: `DriftThrottle`의 메모리) 와이어 이름은
`spec`의 상수로만 가리킨다.

- **빈 값은 0이 아니다.** 빈 문자열·공백·`null`·읽지 못한 값은 모두 `None`이다. "0주"와 "모름"을
  섞으면 팔 수 없는 수량을 팔거나, 있는 포지션을 없다고 믿게 된다.
- 값 하나를 못 읽는 것은 예외가 아니다. 필수 필드인지는 `extract`가 보고, 응답 한 건의 문제를 전부
  모아 `WireContractError` 하나로 낸다.
- 오류에는 이름만 싣는다. 값은 계좌번호나 잔고일 수 있다.
"""

import hashlib
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, tzinfo
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from kiwoom_agent.broker.kiwoom import spec
from kiwoom_agent.broker.kiwoom.spec import F, Kind, Req, TrSpec, WireConfig
from kiwoom_agent.core.errors import WireContractError
from kiwoom_agent.core.models_account import AccountIdentity
from kiwoom_agent.core.timeutil import KST

# 부호는 여러 개가 올 수 있다("--714"). 콤마는 자릿수 구분이다.
_NUMBER: Final = re.compile(r"([+-]*)([0-9][0-9,]*(?:\.[0-9]+)?)")
# 이보다 긴 수는 금액도 수량도 아니다. 파이썬의 int()가 아주 긴 글에서 예외를 내는 것도 막는다.
_NUMBER_MAX_LEN: Final = 64
_RETURN_CODE: Final = re.compile(r"[+-]?[0-9]{1,18}")
_DATE: Final = re.compile(r"([0-9]{4})([0-9]{2})([0-9]{2})")
_TIME: Final = re.compile(r"([0-9]{2})(:?)([0-9]{2})\2([0-9]{2})")
_DATETIME: Final = re.compile(r"([0-9]{8})([0-9]{6})")
_PLAIN_SYMBOL: Final = re.compile(r"[0-9A-Z]{6}")

# --------------------------------------------------------------------------- 받는 방향: 값 하나


def text(raw: object) -> str | None:
    """앞뒤 공백을 뗀 글. 수는 글로 바꾸고, 글도 수도 아닌 값(객체·배열·참거짓)은 `None`이다."""
    if isinstance(raw, bool) or not isinstance(raw, str | int | float):
        return None
    return str(raw).strip() or None


def _number(raw: object) -> str | None:
    """부호 하나와 숫자만 남긴 글(`"-714"`, `"46.25"`). 부호열에 `-`가 하나라도 있으면 음수다."""
    if isinstance(raw, float):
        if not raw.is_integer():
            return None
        raw = int(raw)
    cleaned = text(raw) or ""
    match = _NUMBER.fullmatch(cleaned) if len(cleaned) <= _NUMBER_MAX_LEN else None
    if match is None:
        return None
    signs, digits = match.groups()
    return ("-" if "-" in signs else "") + digits.replace(",", "")


def _integer(raw: object) -> int | None:
    # "70000.00"도 거부한다. 소수 표기로 바뀐 응답이 끝자리에 따라 되다 말다 하지 않게 한다.
    number = _number(raw)
    return None if number is None or "." in number else int(number)


def price(raw: object, *, abs_sign: bool = True) -> int | None:
    """원 단위 가격. 부호는 등락 표시라 버린다(`abs_sign`). 0 이하는 "가격 없음"이다."""
    value = _integer(raw)
    if value is not None and abs_sign:
        value = abs(value)
    return value if value is not None and value > 0 else None


def qty(raw: object) -> int | None:
    """수량. 틱 거래량의 부호는 매수·매도 표시라 버린다."""
    value = _integer(raw)
    return None if value is None else abs(value)


def amount(raw: object) -> int | None:
    """부호를 지키는 원 단위 금액."""
    return _integer(raw)


def rate(raw: object) -> Decimal | None:
    """부호를 지키는 소수(비율, 평균 단가)."""
    number = _number(raw)
    if number is None:
        return None
    value = Decimal(number)
    return value if value else abs(value)  # "-0.00"을 "0.00"으로


def symbol(raw: object) -> str | None:
    """접두 한 글자와 거래소 접미를 뗀 6자 종목 코드. 코드 안의 글자는 지우지 않는다."""
    match = spec.RE_SYMBOL.fullmatch(raw.strip()) if isinstance(raw, str) else None
    return None if match is None else match.group(2)


def order_no(raw: object) -> str | None:
    """주문번호는 불투명한 글이다. 앞의 0도 번호의 일부라 수로 바꾸거나 다듬지 않는다."""
    return text(raw)


def parent_no(raw: object) -> str | None:
    """원주문번호. 전부 0이면 원주문이 없다는 뜻이다."""
    value = order_no(raw)
    return value if value is not None and value.strip("0") else None


def date_kst(raw: object) -> date | None:
    """`YYYYMMDD`."""
    match = _DATE.fullmatch(text(raw) or "")
    if match is None:
        return None
    try:
        return date(*map(int, match.groups()))
    except ValueError:
        return None


def time_kst(raw: object) -> time | None:
    """`HHMMSS` 또는 `HH:MM:SS`. tz 없는 KST 벽시각이다."""
    match = _TIME.fullmatch(text(raw) or "")
    if match is None:
        return None
    hour, _, minute, second = match.groups()
    try:
        return time(int(hour), int(minute), int(second))
    except ValueError:
        return None


def datetime_kst(raw: object, *, tz: tzinfo = KST) -> datetime | None:
    """시간대 표기 없는 14자리를 `tz`의 벽시각으로 읽어 aware UTC로 돌려준다."""
    match = _DATETIME.fullmatch(text(raw) or "")
    if match is None:
        return None
    day, at = date_kst(match.group(1)), time_kst(match.group(2))
    if day is None or at is None:
        return None
    try:
        return datetime.combine(day, at, tzinfo=tz).astimezone(UTC)
    except OverflowError:  # 달력의 끝(1년 1월 1일)에서 시간대를 옮길 수 없다
        return None


def return_code(raw: object) -> int | None:
    """결과 코드(0, "0", "0000" → 0). 0이 곧 "성공"이라 다른 수보다 엄격하게 읽는다."""
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    cleaned = raw.strip() if isinstance(raw, str) else ""
    return int(cleaned) if _RETURN_CODE.fullmatch(cleaned) else None


# 스위치와 무관한 종류. PRICE만 `price_abs`를 탄다.
_CONVERTERS: Final[Mapping[Kind, Callable[[object], object | None]]] = MappingProxyType(
    {
        Kind.TEXT: text,
        Kind.QTY: qty,
        Kind.AMOUNT: amount,
        Kind.RATE: rate,
        Kind.CODE: symbol,
        Kind.ORDER_NO: order_no,
        Kind.PARENT_NO: parent_no,
        Kind.DATE: date_kst,
        Kind.TIME: time_kst,
        Kind.DATETIME: datetime_kst,
    }
)


def convert(kind: Kind, raw: object, *, wire: WireConfig) -> object | None:
    """종류에 맞는 값. 비었거나 읽을 수 없으면 `None`.

    `DATETIME`은 언제나 KST로 읽는다. 시간대가 스위치에 달린 토큰 만료 시각은 `extract`나
    `datetime_kst(raw, tz=…)`로 읽는다.
    """
    if kind is Kind.PRICE:
        return price(raw, abs_sign=wire.price_abs)
    return _CONVERTERS[kind](raw)


# --------------------------------------------------------------------------- 받는 방향: 응답 한 건


def _wire_keys(field: F, *, wire: WireConfig, api_id: str) -> tuple[str, ...]:
    """이 필드를 읽을 와이어 키. 당일 체결의 단가만 표가 아니라 `FILLS_PRICE_KEYS`가 정한다."""
    if api_id == spec.API_FILLS_TODAY and field.name == "fill_price":
        return wire.fills_price_keys
    return field.keys


def _read(field: F, raw: object, *, wire: WireConfig, api_id: str) -> object | None:
    if api_id == spec.API_TOKEN_ISSUE and field.kind is Kind.DATETIME:
        return datetime_kst(raw, tz=UTC if wire.token_expires_tz == "UTC" else KST)
    return convert(field.kind, raw, wire=wire)


def extract(
    fields: Sequence[F], obj: Mapping[str, object], *, wire: WireConfig, api_id: str
) -> dict[str, object | None]:
    """논리 이름 → 변환한 값. 선택 필드는 없거나 읽을 수 없으면 `None`이다.

    키가 여럿이면 앞에서부터 읽을 수 있는 값을 찾는다. 뜻이 스위치에 달린 두 필드(토큰 만료 시각의
    시간대, 당일 체결의 단가 키)에는 스위치가 이미 적용돼 있으므로 부르는 쪽이 다시 옮기지 않는다.

    Raises:
        WireContractError: 필수 필드의 문제를 전부 모은 것. 키가 없으면 첫 와이어 키가
            `missing_keys`에, 키는 있는데 비었거나 읽을 수 없으면 "<논리 이름>:empty"가
            `unexpected_keys`에 들어간다. 둘을 가르는 이유: 앞은 모양이 바뀐 것(고쳐야 한다)이고,
            뒤는 0원 호가처럼 시장 상태일 수 있다.
    """
    values: dict[str, object | None] = {}
    missing: list[str] = []
    empty: list[str] = []
    for field in fields:
        keys = _wire_keys(field, wire=wire, api_id=api_id)
        present = [key for key in keys if key in obj]
        value = None
        for key in present:
            value = _read(field, obj[key], wire=wire, api_id=api_id)
            if value is not None:
                break
        values[field.name] = value
        if value is None and field.required:
            if present:
                empty.append(f"{field.name}:empty")
            else:
                missing.append(keys[0])
    if missing or empty:
        raise WireContractError(api_id=api_id, missing_keys=missing, unexpected_keys=empty)
    return values


def _is_blank(raw: object) -> bool:
    return raw is None or (isinstance(raw, str) and not raw.strip())


def _may_hold_quantity(raw: object) -> bool:
    """비어 있지도 0이지도 않다. 읽지 못한 글은 0이라고 말할 수 없으므로 참이다."""
    return not _is_blank(raw) and qty(raw) != 0


def _is_padding(row: Mapping[str, object], identity: Sequence[F], quantities: Sequence[F]) -> bool:
    """빈 객체이거나, 식별 필드의 키는 전부 있는데 값이 전부 비었고 수량도 없는 행.

    다른 행은 조용히 버리지 않고 남겨 `extract`가 실패하게 한다. 식별 키가 아예 없는 행은 이름이
    바뀐 것일 수 있고, 수량이 적힌 행은 번호나 종목만 비어 온 실제 주문·체결·보유다.
    """
    if not row:
        return True
    for field in identity:
        present = [key for key in field.keys if key in row]
        if not present or not all(_is_blank(row[key]) for key in present):
            return False
    if any(_may_hold_quantity(row.get(key)) for field in quantities for key in field.keys):
        return False
    return bool(identity)


def _find_list(tr: TrSpec, list_key: str, body: Mapping[str, object]) -> Sequence[object]:
    listed = body.get(list_key)
    if isinstance(listed, list | tuple):
        return listed
    marker_keys = {key for field in tr.rows if field.name == tr.row_marker for key in field.keys}
    for candidate in body.values():
        if isinstance(candidate, list | tuple) and any(
            isinstance(row, Mapping) and not marker_keys.isdisjoint(row) for row in candidate
        ):
            return candidate
    raise WireContractError(api_id=tr.api_id, missing_keys=(list_key,))


def rows_of(tr: TrSpec, body: Mapping[str, object]) -> list[Mapping[str, object]]:
    """목록 행. 목록이 없는 TR이면 빈 목록이다.

    목록 키가 배열이 아니면 `row_marker`의 와이어 키를 가진 객체가 든 첫 최상위 배열을 쓴다.
    빈 배열은 대신 쓰지 않는다: 무엇의 목록인지 알 수 없어 "0건"이라고 말할 수 없다. 객체가 아닌
    원소와 패딩 행(식별 필드가 전부 빈 행)은 버린다. 빠짐이 있으면 안 되는 목록
    (`complete_required`)에서는 수량까지 없어야 패딩이다: 살아 있는 주문의 행을 버리면 원장이
    그 주문을 취소된 것으로 닫는다.

    Raises:
        WireContractError: 목록을 찾지 못했거나, 원소는 있는데 객체가 하나도 없다. 이것을 "0건"으로
            읽으면 미체결 주문과 보유 종목이 사라진 것으로 보인다.
    """
    if tr.list_key is None:
        return []
    listed = _find_list(tr, tr.list_key, body)
    rows = [row for row in listed if isinstance(row, Mapping)]
    if not rows and not all(_is_blank(row) for row in listed):
        raise WireContractError(api_id=tr.api_id, missing_keys=(tr.list_key,))
    names = tr.row_identity or (tr.row_marker,)
    identity = [field for field in tr.rows if field.name in names]
    quantities = [
        field
        for field in tr.rows
        if tr.complete_required and field.required and field.kind is Kind.QTY
    ]
    return [row for row in rows if not _is_padding(row, identity, quantities)]


def _unknown(seen: Iterable[str], known: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(set(seen).difference(known)))


def _unknown_top(tr: TrSpec, body: Mapping[str, object]) -> tuple[str, ...]:
    known = {spec.K_RETURN_CODE, spec.K_RETURN_MSG, *tr.extra_top}
    known.update(key for field in tr.scalars for key in field.keys)
    if tr.list_key is not None:
        known.add(tr.list_key)
    return _unknown(body, known)


def unknown_top_keys(tr: TrSpec, body: Mapping[str, object]) -> tuple[str, ...]:
    """목록 TR의 모르는 최상위 키 이름(정렬). 목록 키가 바뀐 것을 실행 중에 알아채기 위한 것이다.

    스칼라 TR은 읽지 않는 키가 원래 많아 언제나 빈 튜플이다(`key_diff`는 스칼라 TR도 본다).
    """
    return () if tr.list_key is None else _unknown_top(tr, body)


# --------------------------------------------------------------------------- 보내는 방향


def enc_int(value: int) -> str:
    """0 채움·부호·콤마 없는 10진수.

    Raises:
        ValueError: 음수이거나 정수가 아니다(`True`가 1주로 나가지 않게 bool도 거부한다).
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("0 이상의 정수가 아니다")
    return str(int(value))


def enc_symbol(value: str) -> str:
    """6자 원 코드를 그대로. 접두·접미를 붙이지 않는다(접미는 다른 거래소를 뜻한다).

    Raises:
        ValueError: 6자 원 코드가 아니다.
    """
    if not _PLAIN_SYMBOL.fullmatch(value):
        raise ValueError("6자 종목 코드가 아니다")
    return value


def enc_date(day: date) -> str:
    """`YYYYMMDD`.

    Raises:
        ValueError: `datetime`을 줬다. UTC 순간의 날짜를 KST 날짜로 잘못 보내는 실수를 막는다
            (`timeutil.trade_date_of`로 먼저 바꾼다).
    """
    if isinstance(day, datetime):
        raise ValueError("날짜가 아니라 순간이다")
    return f"{day.year:04d}{day.month:02d}{day.day:02d}"


def to_wire_keys(fields: Sequence[F | Req], values: Mapping[str, object]) -> dict[str, object]:
    """논리 이름 → 와이어 키(응답 필드는 첫 키). 테스트가 와이어 이름 없이 본문을 만들 때 쓴다.

    Raises:
        KeyError: `fields`에 없는 논리 이름. 오타가 "선택 필드 없음"으로 통과하지 않게 한다.
    """
    keys = {field.name: field.key if isinstance(field, Req) else field.keys[0] for field in fields}
    return {keys[name]: value for name, value in values.items()}


# --------------------------------------------------------------------------- 키 대조(doctor)


@dataclass(frozen=True, slots=True)
class KeyDiff:
    """실제 응답과 `spec`의 키 대조 결과. 이름뿐이고 값은 없다."""

    missing_required: tuple[str, ...]  # 없는 필수 필드의 첫 와이어 키(최상위, 이어서 행)
    unknown_top: tuple[str, ...]
    unknown_row: tuple[str, ...]
    row_count: int  # 패딩 행을 뺀 수


def key_diff(
    tr: TrSpec, body: Mapping[str, object], *, wire: WireConfig, sample_rows: int = 20
) -> KeyDiff:
    """응답의 키를 `spec`과 견준다. 예외를 내지 않는다: 목록을 못 찾으면 목록 키를 없는 키로 적는다.

    행의 필수 키는 앞 `sample_rows`행 가운데 하나라도 빠졌으면 없는 것이다(파서도 거기서 실패한다).
    """

    def absent(fields: Sequence[F], obj: Mapping[str, object]) -> list[str]:
        required = [
            _wire_keys(field, wire=wire, api_id=tr.api_id) for field in fields if field.required
        ]
        return [keys[0] for keys in required if not any(key in obj for key in keys)]

    missing = absent(tr.scalars, body)
    rows: list[Mapping[str, object]] = []
    try:
        rows = rows_of(tr, body)
    except WireContractError as exc:
        missing.extend(exc.missing_keys)
    sample = rows[:sample_rows]
    for row in sample:
        missing.extend(absent(tr.rows, row))
    known_row = {key for field in tr.rows for key in field.keys}
    known_row.update(
        key for field in tr.rows for key in _wire_keys(field, wire=wire, api_id=tr.api_id)
    )
    return KeyDiff(
        missing_required=tuple(dict.fromkeys(missing)),
        unknown_top=_unknown_top(tr, body),
        unknown_row=_unknown((key for row in sample for key in row), known_row),
        row_count=len(rows),
    )


# --------------------------------------------------------------------------- 지문과 가림


def key_fingerprint(app_key: str) -> str:
    """앱 키를 드러내지 않고 "같은 키인가"만 견주는 짧은 지문(SHA-256의 앞 8자)."""
    return hashlib.sha256(app_key.encode()).hexdigest()[:8]


def _digits(value: str) -> str:
    return re.sub(r"[^0-9]", "", value)


def account_identity_of(account_no: str) -> AccountIdentity:
    """계좌 지문. 하이픈·공백 표기와 무관하게 같은 계좌는 같은 지문이다.

    계좌 확인 TR과 `KIWOOM_ACCOUNT_NO` 설정이 같은 지문을 내야 하므로 식은 이 함수 하나뿐이다.

    Raises:
        WireContractError: 숫자가 4자 미만이라 계좌번호로 볼 수 없다.
    """
    digits = _digits(account_no)
    if len(digits) < 4:
        raise WireContractError(
            api_id=spec.API_ACCOUNT_ID, unexpected_keys=("account_no:too_short",)
        )
    return AccountIdentity(
        fingerprint=hashlib.sha256(f"acct:{digits}".encode()).hexdigest(),
        masked="****" + digits[-4:],
    )


# 본문의 계좌 키에 실시간 프레임의 계좌 FID를 더한다. doctor가 프레임 글도 같은 함수로 가린다.
_ACCOUNT_KEY: Final = re.compile(
    r'"(?:'
    + "|".join(
        re.escape(key)
        for key in dict.fromkeys(
            (*spec.ACCOUNT_KEYS, spec.FID_ORDER["account"], spec.FID_BALANCE["account"])
        )
    )
    + r')"\s*:\s*'
)
# 계좌 키 뒤의 값을 앞에서부터 한 토막씩: 괄호, 글(뒤에 콜론이 붙으면 안쪽 객체의 키, 잘렸으면 닫는
# 따옴표가 없다), 수, 그 밖(null, 쉼표, 공백).
_VALUE_PART: Final = re.compile(
    r"(?P<open>[\[{])|(?P<close>[\]}])"
    r'|"(?P<text>(?:[^"\\]|\\.)*+)(?P<tail>"\s*:|"?)'
    r'|(?P<number>-?[0-9][0-9.eE+-]*)|[^"\[\]{}0-9-]+|.',
    re.DOTALL,
)
_ALREADY_MASKED: Final = re.compile(r"\*{4}[0-9]{0,4}")


def _mask_value(value: str) -> str:
    if not value.strip() or _ALREADY_MASKED.fullmatch(value):
        return value
    digits = _digits(value)
    # 5자가 안 되면 끝 4자리가 곧 전부라 하나도 남기지 않는다.
    return "****" + (digits[-4:] if len(digits) > 4 else "")


def mask_accounts(text_: str) -> str:
    """JSON 글에서 계좌번호 값을 끝 4자리만 남긴다. 두 번 적용해도 결과가 같다.

    값이 배열이나 객체면 닫는 괄호까지 그 안의 글과 수를 전부 가린다(계좌가 여럿일 때의 모양을 아직
    모른다). 파싱하지 않고 글에서 바꾼다. 로그로 갈 글은 잘렸거나 JSON이 아닐 수 있는데, 그때도
    가려야 한다.
    """
    pieces: list[str] = []
    at = 0
    while key := _ACCOUNT_KEY.search(text_, at):
        pieces.append(text_[at : key.end()])
        at, depth = key.end(), 0
        while part := _VALUE_PART.match(text_, at):
            piece = part.group()
            match part.lastgroup:
                case "open":
                    depth += 1
                case "close":
                    depth -= 1
                case "tail":
                    # 안쪽 객체의 키 이름은 응답의 모양이라 남긴다. 계좌번호가 키일 때만 가린다.
                    is_name = part["tail"].endswith(":") and len(_digits(part["text"])) <= 4
                    if not is_name:
                        piece = f'"{_mask_value(part["text"])}{part["tail"]}'
                case "number":
                    piece = f'"{_mask_value(piece)}"'
            pieces.append(piece)
            at = part.end()
            if depth <= 0:
                break
    return "".join((*pieces, text_[at:]))


# --------------------------------------------------------------------------- 드리프트 억제


class DriftThrottle:
    """같은 드리프트를 되풀이해 알리지 않게 한다(메모리뿐이라 재시작하면 다시 알린다).

    `breaking`(필수 키가 사라짐)과 그 밖을 따로 센다. 사소한 드리프트를 방금 알렸다는 이유로 깨진
    것을 묻어 버리지 않기 위해서다.
    """

    def __init__(self, interval_s: float = 3600.0) -> None:
        self._interval_s = interval_s
        self._reported_at: dict[tuple[str, bool], float] = {}

    def should_report(self, api_id: str, *, breaking: bool, now_monotonic: float) -> bool:
        """`(api_id, breaking)`마다 `interval_s`에 한 번만 참이다. 참을 돌려준 시각을 기억한다."""
        key = (api_id, breaking)
        last = self._reported_at.get(key)
        if last is not None and now_monotonic - last < self._interval_s:
            return False
        self._reported_at[key] = now_monotonic
        return True

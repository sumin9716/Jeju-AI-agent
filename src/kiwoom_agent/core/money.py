"""금액·수량·비율의 타입과 변환 규칙(C14, 5.2절).

- 원화와 수량은 정수다. float는 도메인 모델·원장·이벤트·체크포인트 어디에도 두지 않는다
  (2진 부동소수의 반올림이 대사 불일치로 번진다).
- 비율(`*_pct`: 2.5 = 2.5%, `*_rate`: 0.0015 = 0.15%)은 메모리에서 `Decimal`, 원장에서 TEXT,
  JSON에서 10진 문자열이다. 지수 표기를 피하려고 `str()`이 아니라 `format(d, "f")`를 쓴다.
- 수수료·세금은 기본적으로 원 미만을 버린다(브로커 규칙이 다르면 스케줄 행의 rounding이 정한다).
"""

from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Final

from pydantic import AfterValidator, BeforeValidator, Field, PlainSerializer, Strict

from kiwoom_agent.core.enums import Rounding

PCT_PLACES: Final = 4  # 비율을 저장할 때의 소수 자릿수
_Q_PCT: Final = Decimal(1).scaleb(-PCT_PLACES)
_ONE: Final = Decimal(1)
_HUNDRED: Final = Decimal(100)
_BPS: Final = Decimal(10000)


def decimal_to_text(value: Decimal) -> str:
    """Decimal → 원장·JSON용 문자열. 지수 표기 없이, 음의 0 없이."""
    if not value.is_finite():
        raise ValueError("유한한 Decimal만 저장할 수 있다")
    if value == 0:
        value = abs(value)
    return format(value, "f")


def decimal_from_text(text: str) -> Decimal:
    """원장·JSON 문자열 → Decimal. 빈 문자열·NaN·무한대는 거부한다."""
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError("10진 문자열이 아니다") from exc
    if not value.is_finite():
        raise ValueError("유한한 값이 아니다")
    return value


def _reject_float(value: object) -> object:
    # bool은 int의 하위형이라 Decimal(True)가 1이 된다. 실수로 들어온 플래그를 막는다.
    if isinstance(value, float | bool):
        raise ValueError("비율은 float/bool이 아니라 Decimal·정수·10진 문자열로 준다")
    return value


def _require_finite(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("유한한 값이어야 한다")
    return value


# 원화. 손익처럼 음수일 수 있다. Strict라 float·문자열·bool이 정수로 둔갑하지 않는다.
Krw = Annotated[int, Strict()]
KrwNonNeg = Annotated[int, Strict(), Field(ge=0)]
# 주당 가격(원). KRX 호가는 정수 원이다.
Price = Annotated[int, Strict(), Field(gt=0)]
# 수량(주).
Qty = Annotated[int, Strict(), Field(ge=0)]
QtyPos = Annotated[int, Strict(), Field(gt=0)]
# 비율. 필드 이름의 접미사(_pct, _rate)가 단위를 말한다.
Ratio = Annotated[
    Decimal,
    BeforeValidator(_reject_float),
    AfterValidator(_require_finite),
    PlainSerializer(decimal_to_text, return_type=str, when_used="json"),
]


def quantize_pct(value: Decimal, places: int = PCT_PLACES) -> Decimal:
    """비율을 저장 자릿수로 맞춘다(반올림은 사사오입)."""
    return value.quantize(_ONE.scaleb(-places), rounding=ROUND_HALF_UP)


def pct_change(new: int | Decimal, base: int | Decimal) -> Decimal:
    """(new / base − 1) × 100. base가 0이면 ValueError(0으로 채우지 않는다)."""
    if base == 0:
        raise ValueError("기준값이 0이면 등락률을 계산할 수 없다")
    return quantize_pct((Decimal(new) / Decimal(base) - _ONE) * _HUNDRED)


def pct_of(part: int | Decimal, whole: int | Decimal) -> Decimal:
    """part / whole × 100. whole이 0이면 ValueError."""
    if whole == 0:
        raise ValueError("전체가 0이면 비율을 계산할 수 없다")
    return quantize_pct(Decimal(part) / Decimal(whole) * _HUNDRED)


def krw_from_pct(amount_krw: int, pct: Decimal) -> int:
    """금액의 pct%를 원 미만 버림으로. 한도 계산이 한도를 넘지 않게 항상 버린다."""
    return int((Decimal(amount_krw) * pct / _HUNDRED).quantize(_ONE, rounding=ROUND_DOWN))


def bps_to_pct(bps: int | Decimal) -> Decimal:
    return Decimal(bps) / _HUNDRED


def rate_to_pct(rate: Decimal) -> Decimal:
    return rate * _HUNDRED


def spread_bps(bid: int, ask: int) -> Decimal:
    """(ask − bid) / 중간값 × 10000."""
    if bid <= 0 or ask <= 0:
        raise ValueError("호가는 양수여야 한다")
    return quantize_pct(Decimal(ask - bid) * 2 * _BPS / Decimal(ask + bid))


def charge_krw(
    notional_krw: int,
    rate: Decimal,
    *,
    rounding: Rounding = Rounding.FLOOR,
    round_unit: int = 1,
    min_charge_krw: int = 0,
) -> int:
    """수수료·세금 한 건의 금액. `round_unit` 단위로 `rounding`한다(기본: 원 미만 버림)."""
    if notional_krw < 0:
        raise ValueError("거래 대금은 음수일 수 없다")
    if round_unit <= 0:
        raise ValueError("반올림 단위는 양수여야 한다")
    mode = {
        Rounding.FLOOR: ROUND_DOWN,
        Rounding.ROUND: ROUND_HALF_UP,
        Rounding.CEIL: ROUND_CEILING,
    }[rounding]
    units = (Decimal(notional_krw) * rate / Decimal(round_unit)).quantize(_ONE, rounding=mode)
    return max(int(units) * round_unit, min_charge_krw if notional_krw > 0 else 0)


def notional_krw(price: int, qty: int) -> int:
    return price * qty


def avg_price(amount_krw: int, qty: int) -> Decimal:
    """평균 단가(소수 4자리). 수량이 0이면 ValueError."""
    if qty <= 0:
        raise ValueError("수량이 0이면 평균 단가가 없다")
    return quantize_pct(Decimal(amount_krw) / Decimal(qty))


def usd_to_micros(usd: Decimal) -> int:
    """USD → micro-USD 정수(반올림). LLM 비용 저장 단위."""
    return int((usd * Decimal(1_000_000)).quantize(_ONE, rounding=ROUND_HALF_UP))

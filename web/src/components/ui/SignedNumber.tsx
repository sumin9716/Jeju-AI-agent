import { DASH, type Dec, DIR, dirOf, fmtPrice, fmtSignedKRW, fmtSignedPct } from '../../lib/format.ts'

export interface SignedNumberProps {
  value: number | Dec | null
  kind: 'krw' | 'pct' | 'price'
  /** `pct`의 소수 자릿수. 기본 2. */
  digits?: number
}

const SIGN_RE = /^[+−]/

function signedText(value: number | Dec, kind: SignedNumberProps['kind'], digits?: number): string {
  if (kind === 'krw') return fmtSignedKRW(Number(value))
  if (kind === 'pct') return fmtSignedPct(String(value), digits)
  const price = fmtPrice(value)
  return Number(value) > 0 && price !== '0' ? `+${price}` : price
}

/** 부호 있는 숫자. 방향을 부호 + 화살표 + 색으로 함께 보인다(상승 빨강, 하락 파랑). */
export function SignedNumber({ value, kind, digits }: SignedNumberProps) {
  if (value === null) {
    return (
      <span className="dir-flat" role="img" aria-label="값 없음">
        {DASH}
      </span>
    )
  }
  const text = signedText(value, kind, digits)
  // 반올림해서 0으로 보이는 값에 화살표를 붙이면 숫자와 어긋난다. 보이는 부호를 기준으로 삼는다.
  const dir = DIR[SIGN_RE.test(text) ? dirOf(value) : 'flat']
  return (
    <span
      className={`${dir.cls} inline-flex items-baseline gap-[0.3em] whitespace-nowrap`}
      role="img"
      aria-label={`${dir.spoken} ${text.replace(SIGN_RE, '')}`}
    >
      <span aria-hidden className="text-[0.75em] leading-none">
        {dir.arrow}
      </span>
      {text}
    </span>
  )
}

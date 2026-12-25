/**
 * 숫자 표시. `null`은 전부 `DASH`이고 음수 기호는 언제나 U+2212(−)다.
 *
 * 비율은 서버가 준 10진 문자열을 **글자 그대로** 반올림한다. 부동소수로 바꾸면 `1.005` 같은 값이
 * 원장·리포트와 다르게 보인다.
 */

/** 10진 문자열(`*_pct`는 퍼센트 포인트, `*_rate`는 분수). */
export type Dec = string

export const DASH = '—'
const MINUS = '−'

interface Rounded {
  negative: boolean
  /** 자릿수 묶음 쉼표가 없는 정수부. */
  int: string
  frac: string
}

const DEC_RE = /^([+-]?)(\d+)(?:\.(\d+))?$/

/** half-up(0에서 먼 쪽) 반올림. 10진 문자열이 아니면 null. */
function roundDec(text: string, digits: number): Rounded | null {
  const m = DEC_RE.exec(text.trim())
  if (!m) return null
  const [, sign, int = '0', frac = ''] = m
  const kept = frac.slice(0, digits).padEnd(digits, '0')
  let scaled = BigInt(int + kept)
  if ((frac[digits] ?? '0') >= '5') scaled += 1n
  const all = scaled.toString().padStart(digits + 1, '0')
  return {
    // 반올림해서 0이 된 음수에 부호를 남기지 않는다.
    negative: sign === '-' && scaled !== 0n,
    int: all.slice(0, all.length - digits),
    frac: digits === 0 ? '' : all.slice(-digits),
  }
}

function group(int: string): string {
  return int.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

function isZero(r: Rounded): boolean {
  return /^0*$/.test(r.int + r.frac)
}

function join(r: Rounded, plus = false): string {
  const sign = r.negative ? MINUS : plus && !isZero(r) ? '+' : ''
  return `${sign}${group(r.int)}${r.frac === '' ? '' : `.${r.frac}`}`
}

/** 소수부 끝의 0을 뗀다('71200.50' → '71,200.5'). */
function joinTrimmed(r: Rounded): string {
  return join({ ...r, frac: r.frac.replace(/0+$/, '') })
}

/** 소수점을 오른쪽으로 두 칸 옮긴다(분수 → 퍼센트 포인트). */
function timesHundred(text: string): string {
  const m = DEC_RE.exec(text.trim())
  if (!m) return text
  const [, sign, int = '0', frac = ''] = m
  const padded = frac.padEnd(2, '0')
  const rest = padded.slice(2)
  return `${sign}${int}${padded.slice(0, 2)}${rest === '' ? '' : `.${rest}`}`
}

/** 정수. '1,234,567' */
export function fmtInt(n: number | null): string {
  if (n === null || !Number.isFinite(n)) return DASH
  const r = Math.round(n)
  return `${r < 0 ? MINUS : ''}${group(BigInt(Math.abs(r)).toString())}`
}

/** '712,000원' */
export function fmtKRW(n: number | null): string {
  return n === null ? DASH : `${fmtInt(n)}원`
}

/** '+12,300원' '−4,500원' '0원' */
export function fmtSignedKRW(n: number | null): string {
  if (n === null) return DASH
  return `${n > 0 ? '+' : ''}${fmtInt(n)}원`
}

/** '1.2억원' '3,400만원'. 1만 미만은 `fmtKRW`. 축 눈금이 겹치지 않게 억은 둘째, 만은 첫째 자리까지 둔다. */
export function fmtCompactKRW(n: number | null): string {
  if (n === null) return DASH
  const abs = Math.abs(n)
  if (abs < 10_000) return fmtKRW(n)
  const sign = n < 0 ? MINUS : ''
  const tenthsOfMan = Math.round(abs / 1_000)
  if (tenthsOfMan < 100_000) return `${sign}${scaledText(tenthsOfMan, 1)}만원`
  return `${sign}${scaledText(Math.round(abs / 1_000_000), 2)}억원`
}

/** 정수로 센 값(소수점 아래 `digits`자리)을 글자로. 끝의 0은 뗀다. */
function scaledText(scaled: number, digits: number): string {
  const all = String(scaled).padStart(digits + 1, '0')
  return joinTrimmed({ negative: false, int: all.slice(0, -digits), frac: all.slice(-digits) })
}

/** '10주' */
export function fmtQty(n: number | null): string {
  return n === null ? DASH : `${fmtInt(n)}주`
}

/** 정수는 '71,200', 소수(평단)는 둘째 자리까지. */
export function fmtPrice(v: number | Dec | null): string {
  if (v === null) return DASH
  const r = roundDec(String(v), 2)
  return r === null ? String(v) : joinTrimmed(r)
}

/** 퍼센트 포인트 입력. '2.5' → '2.50%' */
export function fmtPct(p: Dec | null, digits = 2): string {
  if (p === null) return DASH
  const r = roundDec(p, digits)
  return r === null ? p : `${join(r)}%`
}

/** '+2.50%' '−0.86%' '0.00%' */
export function fmtSignedPct(p: Dec | null, digits = 2): string {
  if (p === null) return DASH
  const r = roundDec(p, digits)
  return r === null ? p : `${join(r, true)}%`
}

/** 분수 입력(`*_rate`). '0.00015' → '0.015%' */
export function fmtRatePct(rate: Dec | null, digits = 3): string {
  return rate === null ? DASH : fmtPct(timesHundred(rate), digits)
}

/** 단위 없는 10진 값. `digits`가 없으면 받은 자릿수를 그대로 둔다. */
export function fmtDec(v: Dec | null, digits?: number): string {
  if (v === null) return DASH
  const frac = DEC_RE.exec(v.trim())?.[3] ?? ''
  const r = roundDec(v, digits ?? frac.length)
  return r === null ? v : join(r)
}

/** 100만분의 1달러 단위의 정수. '$0.4213' */
export function fmtUsdMicros(n: number | null): string {
  if (n === null) return DASH
  const all = String(Math.round(Math.abs(n) / 100)).padStart(5, '0')
  const negative = n < 0 && !/^0+$/.test(all)
  return `${negative ? MINUS : ''}$${group(all.slice(0, -4))}.${all.slice(-4)}`
}

/** '812' '12.3k' '1.2M' */
export function fmtTokens(n: number | null): string {
  if (n === null) return DASH
  if (n < 1_000) return fmtInt(n)
  // 999,950은 '1000.0k'가 아니라 '1.0M'이다.
  const tenthsOfK = Math.round(n / 100)
  if (tenthsOfK < 10_000) return `${(tenthsOfK / 10).toFixed(1)}k`
  return `${(Math.round(n / 100_000) / 10).toFixed(1)}M`
}

/** '812 B' '12.3 KB' '4.5 MB' */
export function fmtBytes(n: number | null): string {
  if (n === null) return DASH
  if (n < 1024) return `${fmtInt(n)} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let value = n / 1024
  let i = 0
  while (Math.round(value * 10) >= 10_240 && i < units.length - 1) {
    value /= 1024
    i += 1
  }
  return `${value.toFixed(1)} ${units[i]}`
}

export type Direction = 'up' | 'down' | 'flat'

/** 부호만 본다. `null`·0·'-0.00'은 'flat'이다. */
export function dirOf(v: number | Dec | null): Direction {
  if (v === null) return 'flat'
  const n = Number(v)
  if (Number.isNaN(n) || n === 0) return 'flat'
  return n > 0 ? 'up' : 'down'
}

/** 방향의 표시. 색(cls)만으로 뜻을 전하지 않도록 화살표와 낭독할 말을 함께 준다. */
export const DIR: Record<Direction, { cls: string; arrow: string; spoken: string }> = {
  up: { cls: 'dir-up', arrow: '▲', spoken: '상승' },
  down: { cls: 'dir-down', arrow: '▼', spoken: '하락' },
  flat: { cls: 'dir-flat', arrow: '–', spoken: '보합' },
}

/**
 * 상태값의 톤과 표시 도우미. 라벨은 공용 사전(`lib/labels.ts`)의 것만 쓰고, 거기 없는 값은 글자 그대로 보인다
 * (라벨 추가는 요청 W2-28-01).
 */
import { fmtRatePct } from '../../lib/format.ts'
import type { Schemas } from '../../lib/schema.ts'
import { kstDateOf, parseInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'

export const JOB_RUN_STATUS_TONE = {
  running: 'info',
  ok: 'good',
  skipped: 'neutral',
  error: 'serious',
  missed: 'warning',
  interrupted: 'warning',
} satisfies Record<Schemas['JobRunStatus'], Tone>

export const DIFF_SEVERITY_TONE = {
  info: 'neutral',
  warning: 'warning',
  blocking: 'critical',
} satisfies Record<Schemas['DiffSeverity'], Tone>

/** 결과를 모르는 전송만 도드라지게 한다. */
export const DELIVERY_TONE = {
  NOT_SENT: 'neutral',
  AMBIGUOUS: 'warning',
  RESPONDED: 'neutral',
} satisfies Record<Schemas['Delivery'], Tone>

export const RATE_CONFIDENCE_TONE = {
  verified: 'good',
  recall: 'warning',
  measured: 'good',
  expired: 'warning',
} satisfies Record<Schemas['RateConfidence'], Tone>

export const CALENDAR_STATUS_TONE = {
  final: 'good',
  projected: 'warning',
} satisfies Record<Schemas['CalendarYearStatus'], Tone>

/** 주소에 적힌 거래일. 달력에 없는 날이면 빈 글자다. `2026-02-30`은 오류 없이 3월 2일로 읽히므로 되돌려 견준다. */
export function knownDate(text: string): string {
  if (!/^20\d{2}-\d{2}-\d{2}$/.test(text)) return ''
  const ms = parseInstant(`${text}T00:00:00+09:00`)
  return !Number.isNaN(ms) && kstDateOf(ms) === text ? text : ''
}

/** 모양을 정하지 않은 값을 한 줄로. 와이어 스위치의 제안값도 이 모양의 글자다. */
export function plainText(value: Schemas['JsonPlain']): string {
  return typeof value === 'string' ? value : JSON.stringify(value)
}

/** 백만분의 몇짜리 요율이 `0.000%`로 뭉개지지 않게 받은 자릿수까지 보인다. */
export function rateText(rate: string): string {
  const fraction = rate.split('.')[1]?.replace(/0+$/, '') ?? ''
  return fmtRatePct(rate, Math.max(3, fraction.length - 2))
}

/** 시각 표시. 전부 KST(Asia/Seoul, 24시간제)로 그린다. 보는 사람의 시간대와 무관하다. */
import { DASH } from './format.ts'

export type IsoInstant = string
export type IsoDate = string

const KST_OFFSET_SEC = 9 * 3600
const DAY_MS = 86_400_000

const dateTimeFmt = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul',
  hourCycle: 'h23',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})
/** 달력 날짜(시각이 없는 값)의 요일. 날짜를 UTC 자정으로 만들므로 UTC로 읽는다. */
const weekdayFmt = new Intl.DateTimeFormat('ko-KR', { timeZone: 'UTC', weekday: 'short' })

type Field = 'year' | 'month' | 'day' | 'hour' | 'minute' | 'second'

function toMs(v: IsoInstant | number | null): number {
  if (v === null) return NaN
  return typeof v === 'number' ? v : parseInstant(v)
}

function kstFields(ms: number): Record<Field, string> {
  const out: Record<Field, string> = { year: '', month: '', day: '', hour: '', minute: '', second: '' }
  for (const { type, value } of dateTimeFmt.formatToParts(ms)) {
    if (type in out) out[type as Field] = value
  }
  return out
}

/** epoch ms. 형식 오류는 `NaN`이다. */
export function parseInstant(iso: IsoInstant): number {
  return Date.parse(iso)
}

/** `<time dateTime>`에 넣을 값. */
export function isoOf(ms: number): IsoInstant {
  return new Date(ms).toISOString()
}

/** 'HH:MM:SS' */
export function fmtTime(v: IsoInstant | number | null): string {
  const ms = toMs(v)
  if (Number.isNaN(ms)) return DASH
  const f = kstFields(ms)
  return `${f.hour}:${f.minute}:${f.second}`
}

/** 'HH:MM' */
export function fmtTimeShort(v: IsoInstant | number | null): string {
  const ms = toMs(v)
  if (Number.isNaN(ms)) return DASH
  const f = kstFields(ms)
  return `${f.hour}:${f.minute}`
}

/** 'YYYY-MM-DD HH:MM:SS' */
export function fmtDateTime(v: IsoInstant | number | null): string {
  const ms = toMs(v)
  if (Number.isNaN(ms)) return DASH
  const f = kstFields(ms)
  return `${f.year}-${f.month}-${f.day} ${f.hour}:${f.minute}:${f.second}`
}

/** '2026-12-23 (수)' */
export function fmtDate(d: IsoDate | null): string {
  if (d === null) return DASH
  const ms = Date.parse(`${d}T00:00:00Z`)
  return Number.isNaN(ms) ? d : `${d} (${weekdayFmt.format(ms)})`
}

/** 그 순간의 KST 달력 날짜. */
export function kstDateOf(ms: number): IsoDate {
  const f = kstFields(ms)
  return `${f.year}-${f.month}-${f.day}`
}

export function addDays(d: IsoDate, n: number): IsoDate {
  return new Date(Date.parse(`${d}T00:00:00Z`) + n * DAY_MS).toISOString().slice(0, 10)
}

/** '3초 전' '5분 전' '2시간 전' '3일 전'. `nowMs`는 서버 시계다(첫 틱 전에는 null). */
export function fmtAge(fromMs: number, nowMs: number | null): string {
  if (nowMs === null || Number.isNaN(fromMs)) return DASH
  // 틱은 1초 해상도라 방금 생긴 일이 서버 시계보다 앞설 수 있다. 음수는 0초로 본다.
  const s = Math.max(0, Math.floor((nowMs - fromMs) / 1000))
  if (s < 60) return `${s}초 전`
  if (s < 3600) return `${Math.floor(s / 60)}분 전`
  if (s < 86_400) return `${Math.floor(s / 3600)}시간 전`
  return `${Math.floor(s / 86_400)}일 전`
}

/** 'M:SS'. 음수는 '0:00'. */
export function fmtCountdown(s: number): string {
  const total = Math.max(0, Math.floor(s))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

/** '850ms' '2.4초' '1분 12초' */
export function fmtDuration(ms: number | null): string {
  if (ms === null) return DASH
  if (ms < 1000) return `${Math.round(ms)}ms`
  // 59.96초가 '60.0초'로 보이지 않게, 자릿수를 정한 뒤에 분으로 넘길지 가른다.
  const tenths = Math.round(ms / 100)
  if (tenths < 600) return `${(tenths / 10).toFixed(1)}초`
  const s = Math.round(ms / 1000)
  return `${Math.floor(s / 60)}분 ${s % 60}초`
}

/**
 * 차트의 시간 값. 차트는 시간대를 몰라 모든 값을 UTC로 그린다.
 * 분봉은 9시간을 더한 초, 일봉은 KST 날짜 문자열을 준다.
 */
export function chartTime(tSec: number, interval: '1m' | '1d'): number | string {
  return interval === '1m' ? tSec + KST_OFFSET_SEC : kstDateOf(tSec * 1000)
}

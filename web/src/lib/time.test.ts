import { expect, it } from 'vitest'
import { DASH } from './format.ts'
import {
  addDays,
  chartTime,
  fmtAge,
  fmtCountdown,
  fmtDate,
  fmtDateTime,
  fmtDuration,
  fmtTime,
  fmtTimeShort,
  kstDateOf,
  parseInstant,
} from './time.ts'

const at = (iso: string) => Date.parse(iso)

it('fmt_time_is_kst', () => {
  expect(fmtTime('2026-12-23T00:10:02Z')).toBe('09:10:02')
  expect(fmtTime(at('2026-12-23T00:10:02Z'))).toBe('09:10:02')
  // 자정은 24시가 아니라 00시다(h23).
  expect(fmtTime('2026-12-22T15:00:00Z')).toBe('00:00:00')
  expect(fmtTimeShort('2026-12-23T06:30:59Z')).toBe('15:30')
  expect(fmtDateTime('2026-12-22T15:00:00.123456Z')).toBe('2026-12-23 00:00:00')
  for (const fmt of [fmtTime, fmtTimeShort, fmtDateTime]) {
    expect(fmt(null)).toBe(DASH)
    expect(fmt('엉뚱한 글자')).toBe(DASH)
  }
})

it('fmt_date_weekday', () => {
  expect(fmtDate('2026-12-23')).toBe('2026-12-23 (수)')
  expect(fmtDate('2026-01-01')).toBe('2026-01-01 (목)')
  expect(fmtDate(null)).toBe(DASH)
})

it('chart_time_minute_shift', () => {
  const open = at('2026-12-23T00:00:00Z') / 1000
  // 차트는 UTC로 그린다. 9시간을 더해 축에 09:00이 찍히게 한다.
  expect(chartTime(open, '1m')).toBe(open + 32_400)
})

it('chart_time_day_string', () => {
  // 일봉의 시각은 KST 자정 = 전날 15:00 UTC다.
  expect(chartTime(at('2026-12-22T15:00:00Z') / 1000, '1d')).toBe('2026-12-23')
})

it('kst_date_midnight_boundary', () => {
  expect(kstDateOf(at('2026-12-22T14:59:59Z'))).toBe('2026-12-22')
  expect(kstDateOf(at('2026-12-22T15:00:00Z'))).toBe('2026-12-23')
  expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
  expect(addDays('2026-03-01', -1)).toBe('2026-02-28')
})

it('fmt_countdown', () => {
  const cases: [number, string][] = [
    [298, '4:58'],
    [60, '1:00'],
    [9, '0:09'],
    [0, '0:00'],
    [-3, '0:00'],
    [3_600, '60:00'],
  ]
  for (const [s, expected] of cases) expect(fmtCountdown(s), String(s)).toBe(expected)
})

it('fmt_age_steps', () => {
  const now = at('2026-12-23T00:10:00Z')
  const cases: [number, string][] = [
    [3, '3초 전'],
    [59, '59초 전'],
    [60, '1분 전'],
    [5 * 60, '5분 전'],
    [2 * 3_600, '2시간 전'],
    [3 * 86_400, '3일 전'],
    // 시계가 어긋나 미래로 보여도 음수를 쓰지 않는다.
    [-5, '0초 전'],
  ]
  for (const [s, expected] of cases) expect(fmtAge(now - s * 1000, now), String(s)).toBe(expected)
  expect(fmtAge(now, null)).toBe(DASH)
})

it('fmt_duration_steps', () => {
  const cases: [number, string][] = [
    [850, '850ms'],
    [2_400, '2.4초'],
    [59_949, '59.9초'],
    // '60.0초'나 '1분 60초'가 되지 않는다.
    [59_950, '1분 0초'],
    [72_000, '1분 12초'],
    [119_600, '2분 0초'],
  ]
  for (const [ms, expected] of cases) expect(fmtDuration(ms), String(ms)).toBe(expected)
  expect(fmtDuration(null)).toBe(DASH)
})

it('parse_instant_invalid_is_nan', () => {
  expect(parseInstant('2026-12-23T00:10:02Z')).toBe(at('2026-12-23T00:10:02Z'))
  for (const bad of ['', '어제', '2026-13-45T00:00:00Z']) expect(parseInstant(bad), bad).toBeNaN()
})

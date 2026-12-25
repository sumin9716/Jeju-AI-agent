import { expect, it } from 'vitest'
import { fmtTimeShort } from '../lib/time.ts'
import { dateTicks, krwAxis, timeTicks } from './axis.ts'

const at = (hhmm: string) => Date.parse(`2026-12-23T${hhmm}:00+09:00`)

it('time_ticks_fall_on_round_times', () => {
  const cases: [from: string, to: string, labels: string][] = [
    ['09:00', '15:30', '09:00 10:00 11:00 12:00 13:00 14:00 15:00'],
    ['09:03', '09:21', '09:05 09:10 09:15 09:20'],
    ['09:00', '09:01', '09:00 09:01'],
    ['08:47', '12:10', '09:00 09:30 10:00 10:30 11:00 11:30 12:00'],
    ['10:00', '12:00', '10:00 10:30 11:00 11:30 12:00'],
  ]
  for (const [from, to, labels] of cases) {
    expect(timeTicks(at(from), at(to)).map(fmtTimeShort).join(' '), `${from}~${to}`).toBe(labels)
  }
  // 하루를 넘겨도 끝없이 늘지 않고 KST의 정시에 놓인다.
  const day = timeTicks(at('00:00'), at('00:00') + 86_400_000).map(fmtTimeShort)
  expect(day).toEqual(['00:00', '03:00', '06:00', '09:00', '12:00', '15:00', '18:00', '21:00', '00:00'])
})

it('date_ticks_once_per_day', () => {
  expect(dateTicks(['2026-12-22', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-24'])).toEqual([0, 2, 3])
  expect(dateTicks([])).toEqual([])
})

/** 눈금의 글자를 다시 수로. 축에 적힌 대로 읽은 사람이 얻는 금액이다. */
function amountOf(label: string): number {
  const [, sign, digits = '', unit = ''] = /^(−?)([\d,.]+)(억|만)?원$/.exec(label) ?? []
  const scale = { 억: 100_000_000, 만: 10_000 }[unit] ?? 1
  return (sign === '−' ? -1 : 1) * Math.round(Number(digits.replaceAll(',', '')) * scale)
}

it('krw_axis_labels', () => {
  const cases: [name: string, from: number, to: number, labels: string][] = [
    ['1억 언저리의 하루', 99_610_000, 100_390_000, '9,980만원 10,000만원 10,020만원'],
    ['첫 거래 전의 1억', 99_935_000, 100_065_000, '9,995만원 10,000만원 10,005만원'],
    ['한 달에 8% 번 1억', 98_800_000, 109_200_000, '1억원 1.02억원 1.04억원 1.06억원 1.08억원'],
    ['천만원의 하루', 9_981_550, 10_141_450, '1,000만원 1,005만원 1,010만원'],
    ['0을 사이에 둔 손익', -36_400, 58_000, '−2만원 0원 2만원 4만원'],
    ['0 바로 아래에서 시작하는 손익', -4_108, 54_008, '0원 1만원 2만원 3만원 4만원 5만원'],
    ['몇천 원의 손익', -5_000, 5_000, '−4,000원 −2,000원 0원 2,000원 4,000원'],
  ]
  for (const [name, from, to, labels] of cases) {
    const axis = krwAxis(from, to)
    expect(axis.ticks.map(axis.tickFormatter).join(' '), name).toBe(labels)
    expect(axis.domain, name).toEqual([from, to])
  }
})

it('krw_axis_labels_are_exact_and_distinct', () => {
  for (const middle of [0, 500_000, 1_000_000, 9_990_000, 37_654_321, 100_000_000, 512_345_678, 3_000_000_000]) {
    for (const span of [10_000, 65_000, 130_000, 780_000, 2_600_000, 7_777_777, 40_000_000, 650_000_000]) {
      const [from, to] = [middle - span / 2, middle + span / 2]
      const { ticks, tickFormatter } = krwAxis(from, to)
      const where = `${middle} ± ${span / 2}`
      // 적힌 금액이 눈금의 금액 그대로다. 그러니 같은 글자의 눈금도 없다(0을 더하는 것은 -0도 0이어서다).
      expect(ticks.map(tickFormatter).map(amountOf), where).toEqual(ticks.map((v) => v + 0))
      expect(ticks.every((v) => v >= from && v <= to), where).toBe(true)
      expect(ticks.length, where).toBeGreaterThanOrEqual(2)
      expect(ticks.length, where).toBeLessThanOrEqual(7)
    }
  }
})

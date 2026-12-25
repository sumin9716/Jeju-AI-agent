import { describe, expect, it } from 'vitest'
import { aSetting, SETTINGS } from './fixtures.ts'
import { isLoosening } from './loosening.ts'
import type { SettingValue } from './settingValue.ts'

type Pair = [now: SettingValue, next: SettingValue]

/**
 * core `is_loosening`에 표본 값의 모든 짝을 물어 뽑은 답. `looser`가 참이라고 한 짝 전부이고 나머지는 거짓이었다.
 * 손으로 만든 표가 아니다. 명세가 바뀌면 다시 뽑는다(방법은 모듈 노트에 있다).
 */
const CORE: Record<string, { values: SettingValue[]; looser: Pair[] }> = {
  APPROVAL_MODE: {
    values: ['manual', 'manual_above', 'auto'],
    looser: [
      ['manual', 'manual_above'],
      ['manual', 'auto'],
      ['manual_above', 'auto'],
    ],
  },
  APPROVAL_MANUAL_ABOVE_KRW: {
    values: [0, 500_000, 1_000_000],
    looser: [
      [0, 500_000],
      [0, 1_000_000],
      [500_000, 1_000_000],
    ],
  },
  LLM_MODE: {
    values: ['off', 'rules', 'llm'],
    looser: [
      ['off', 'rules'],
      ['off', 'llm'],
      ['rules', 'llm'],
    ],
  },
  RISK_MAX_POSITIONS: {
    values: [1, 5, 20],
    looser: [
      [1, 5],
      [1, 20],
      [5, 20],
    ],
  },
  RISK_MAX_ENTRIES_PER_DAY: {
    values: [0, 3, 20],
    looser: [
      [0, 3],
      [0, 20],
      [3, 20],
    ],
  },
  RISK_PER_TRADE_PCT: {
    values: ['0.25', '0.5', '0.50', '2.0'],
    looser: [
      ['0.25', '0.5'],
      ['0.25', '0.50'],
      ['0.25', '2.0'],
      ['0.5', '2.0'],
      ['0.50', '2.0'],
    ],
  },
  RISK_MAX_POSITION_PCT: {
    // 글자로 비교하면 9.5가 15보다 크다.
    values: ['9.5', '15', '30'],
    looser: [
      ['9.5', '15'],
      ['9.5', '30'],
      ['15', '30'],
    ],
  },
  RISK_MAX_GROSS_EXPOSURE_PCT: {
    values: ['9', '80', '100'],
    looser: [
      ['9', '80'],
      ['9', '100'],
      ['80', '100'],
    ],
  },
  RISK_DAILY_LOSS_LIMIT_PCT: {
    values: ['1.5', '2', '2.0', '10'],
    looser: [
      ['1.5', '2'],
      ['1.5', '2.0'],
      ['1.5', '10'],
      ['2', '10'],
      ['2.0', '10'],
    ],
  },
  RISK_MAX_ORDER_KRW: {
    values: [1, 9_000_000, 50_000_000, null],
    looser: [
      [1, 9_000_000],
      [1, 50_000_000],
      [1, null],
      [9_000_000, 50_000_000],
      [9_000_000, null],
      [50_000_000, null],
    ],
  },
  TELEGRAM_NOTIFY_ORDER_ACCEPTED: { values: [false, true], looser: [] },
}

describe('느슨해지는 변경', () => {
  it('loosening_matrix_matches_core', () => {
    // 표에 빠진 설정이 없어야 한다.
    expect(Object.keys(CORE).toSorted()).toEqual(SETTINGS.map((s) => s.key).toSorted())
    for (const [key, { values, looser }] of Object.entries(CORE)) {
      const said = values.flatMap((now) =>
        values.filter((next) => isLoosening(aSetting(key, { value: now }), next)).map((next): Pair => [now, next]),
      )
      expect(said, key).toEqual(looser)
    }
  })

  it('lower_direction_mirrors_higher', () => {
    // 지금 명세에는 `lower`가 없지만 core의 규칙에는 있다.
    const item = (value: SettingValue) => aSetting('RISK_MAX_ORDER_KRW', { looser_is: 'lower', value })
    expect(isLoosening(item(5), 4)).toBe(true)
    expect(isLoosening(item(5), 6)).toBe(false)
    expect(isLoosening(item(5), null)).toBe(false)
    expect(isLoosening(item(null), 5)).toBe(true)
  })

  it('unknown_current_value_counts_as_loosening', () => {
    // 서버는 지금 값을 모르면 이름 확인을 요구한다. 지어낸 null을 "한도 없음"으로 읽어 조인다고 하지 않는다.
    for (const key of Object.keys(CORE)) {
      const item = aSetting(key, { value: null, source: null })
      for (const next of CORE[key]!.values) expect(isLoosening(item, next), `${key} → ${String(next)}`).toBe(true)
    }
  })

  it('unknown_direction_is_treated_strictly', () => {
    const item = aSetting('RISK_MAX_POSITIONS', { looser_is: 'sideways' })
    expect(isLoosening(item, 4)).toBe(true)
    expect(isLoosening(item, 6)).toBe(true)
    expect(isLoosening(item, 5)).toBe(false)
  })
})

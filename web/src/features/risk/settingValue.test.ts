import { describe, expect, it } from 'vitest'
import { aSetting, SETTINGS } from './fixtures.ts'
import {
  choicesFirst,
  currentText,
  type Draft,
  draftOf,
  isUnchanged,
  rangeText,
  type Reading,
  readDraft,
  settingText,
} from './settingValue.ts'

const typed = (entry: Draft['entry'], noLimit = false): Draft => ({ entry, noLimit })
const ok = (value: string | number | boolean | null): Reading => ({ ok: true, value })
const bad = (problem: string | undefined): Reading => ({ ok: false, problem })

describe('설정 값', () => {
  it('shows_values_with_units_and_choice_labels', () => {
    const rows: [string, string | number | boolean | null, string][] = [
      ['APPROVAL_MODE', 'manual_above', '문턱 금액 초과만 수동'],
      ['LLM_MODE', 'off', '판단 끔'],
      ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', true, '켬'],
      ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', false, '끔'],
      ['APPROVAL_MANUAL_ABOVE_KRW', 1_000_000, '1,000,000원'],
      ['RISK_MAX_ENTRIES_PER_DAY', 0, '0회'],
      ['RISK_PER_TRADE_PCT', '0.5', '0.5%'],
      ['RISK_MAX_ORDER_KRW', null, '한도 없음'],
      ['RISK_MAX_POSITIONS', null, '—'],
    ]
    for (const [key, value, text] of rows) expect(settingText(aSetting(key), value), `${key} ${value}`).toBe(text)
    // 서버가 새 선택지를 더하면 이름이 없어도 감추지 않는다.
    expect(settingText(aSetting('LLM_MODE'), 'hybrid')).toBe('hybrid')
  })

  it('unknown_value_is_not_no_limit', () => {
    expect(currentText(aSetting('RISK_MAX_ORDER_KRW', { value: null, source: 'default' }))).toBe('한도 없음')
    expect(currentText(aSetting('RISK_MAX_ORDER_KRW', { value: null, source: null }))).toBe('알 수 없음')
    expect(draftOf(aSetting('RISK_MAX_ORDER_KRW', { value: null, source: null }))).toEqual(typed(null))
    expect(draftOf(aSetting('RISK_MAX_ORDER_KRW', { value: null, source: 'default' }))).toEqual(typed(null, true))
  })

  it('range_text', () => {
    const rows: [string, string | undefined][] = [
      ['APPROVAL_MODE', undefined],
      ['APPROVAL_MANUAL_ABOVE_KRW', '0원 이상'],
      ['RISK_MAX_POSITIONS', '1개 이상, 20개 이하'],
      ['RISK_PER_TRADE_PCT', '0% 초과, 2.0% 이하'],
      ['RISK_MAX_ORDER_KRW', '1원 이상, 50,000,000원 이하'],
    ]
    for (const [key, text] of rows) expect(rangeText(aSetting(key)), key).toBe(text)
  })

  it('choices_come_first_in_server_order', () => {
    expect(choicesFirst(SETTINGS).map((s) => s.key)).toEqual([
      'APPROVAL_MODE',
      'LLM_MODE',
      'TELEGRAM_NOTIFY_ORDER_ACCEPTED',
      'APPROVAL_MANUAL_ABOVE_KRW',
      'RISK_MAX_POSITIONS',
      'RISK_MAX_ENTRIES_PER_DAY',
      'RISK_PER_TRADE_PCT',
      'RISK_MAX_POSITION_PCT',
      'RISK_MAX_GROSS_EXPOSURE_PCT',
      'RISK_DAILY_LOSS_LIMIT_PCT',
      'RISK_MAX_ORDER_KRW',
    ])
  })

  it('reads_what_was_typed', () => {
    const percent = 'RISK_PER_TRADE_PCT'
    const count = 'RISK_MAX_POSITIONS'
    const rows: [string, Draft, Reading][] = [
      ['APPROVAL_MODE', typed('auto'), ok('auto')],
      ['APPROVAL_MODE', typed(null), bad(undefined)],
      ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', typed('true'), ok(true)],
      ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', typed('false'), ok(false)],
      [count, typed(1), ok(1)],
      [count, typed(20), ok(20)],
      [count, typed(0), bad('범위를 벗어났습니다 — 1개 이상, 20개 이하')],
      [count, typed(21), bad('범위를 벗어났습니다 — 1개 이상, 20개 이하')],
      [count, typed(2.5), bad('정수로 입력하세요')],
      [count, typed(null), bad(undefined)],
      // 서버로는 친 글자 그대로 간다. 수로 바꾸면 0.1 같은 값이 달라질 수 있다.
      [percent, typed('0.10'), ok('0.10')],
      [percent, typed('2.0'), ok('2.0')],
      // 최솟값 자신은 받지 않는다.
      [percent, typed('0'), bad('범위를 벗어났습니다 — 0% 초과, 2.0% 이하')],
      [percent, typed('2.01'), bad('범위를 벗어났습니다 — 0% 초과, 2.0% 이하')],
      [percent, typed(''), bad(undefined)],
      // 1.5를 치는 도중에 오류가 번쩍이지 않게 한다. 그대로는 보낼 수도 없다.
      [percent, typed('1.'), bad(undefined)],
      ...['-1', '+1', '1e0', '.5', '1..', '1,5', '1.5%', 'NaN', '０.５'].map((text): [string, Draft, Reading] => [
        percent,
        typed(text),
        bad('숫자만 입력하세요(예: 2.5)'),
      ]),
      ['RISK_MAX_ORDER_KRW', typed(5, true), ok(null)],
      ['RISK_MAX_ORDER_KRW', typed(5), ok(5)],
      // 비울 수 없는 설정에 남은 표시는 듣지 않는다.
      [count, typed(5, true), ok(5)],
    ]
    for (const [key, draft, reading] of rows) {
      expect(readDraft(aSetting(key), draft), `${key} ${JSON.stringify(draft)}`).toEqual(reading)
    }
  })

  it('same_value_is_unchanged', () => {
    const rows: [string, string | number | boolean | null, string | number | boolean | null, boolean][] = [
      ['APPROVAL_MODE', 'auto', 'auto', true],
      ['APPROVAL_MODE', 'auto', 'manual', false],
      ['RISK_MAX_POSITIONS', 5, 5, true],
      ['RISK_MAX_POSITIONS', 5, 6, false],
      ['RISK_PER_TRADE_PCT', '0.5', '0.50', true],
      ['RISK_PER_TRADE_PCT', '0.5', '0.51', false],
      ['RISK_MAX_ORDER_KRW', null, null, true],
      ['RISK_MAX_ORDER_KRW', null, 1, false],
      ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', false, false, true],
    ]
    for (const [key, now, next, same] of rows) {
      expect(isUnchanged(aSetting(key, { value: now }), next), `${key} ${now} → ${next}`).toBe(same)
    }
    // 지금 값을 모르면 무엇을 골라도 변경이다.
    expect(isUnchanged(aSetting('RISK_MAX_ORDER_KRW', { value: null, source: null }), null)).toBe(false)
  })
})

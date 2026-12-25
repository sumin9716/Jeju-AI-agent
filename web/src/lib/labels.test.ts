import { expect, it } from 'vitest'
import { DASH } from './format.ts'
import * as labels from './labels.ts'

const { labelOf } = labels
const maps = Object.entries(labels).filter(([name]) => name.endsWith('_LABEL')) as [string, unknown][]

it('no_empty_labels', () => {
  const walk = (path: string, value: unknown): void => {
    if (typeof value === 'object' && value !== null) {
      expect(Object.keys(value).length, path).toBeGreaterThan(0)
      for (const [k, v] of Object.entries(value)) walk(`${path}.${k}`, v)
      return
    }
    expect(typeof value, path).toBe('string')
    expect((value as string).trim(), path).not.toBe('')
  }
  expect(maps.length).toBeGreaterThan(60)
  for (const [name, map] of maps) walk(name, map)
})

it('label_of_falls_back_to_raw', () => {
  expect(labelOf(labels.ORDER_REASON_LABEL, 'tripwire')).toBe('안전장치 발동')
  expect(labelOf(labels.ORDER_REASON_LABEL, 'brand_new_reason')).toBe('brand_new_reason')
  expect(labelOf(labels.ORDER_REASON_LABEL, null)).toBe(DASH)
  expect(labelOf(labels.ORDER_REASON_LABEL, undefined)).toBe(DASH)
  // 객체가 물려받은 이름이 라벨로 새지 않는다.
  expect(labelOf(labels.ORDER_REASON_LABEL, 'constructor')).toBe('constructor')
})

it('reason_maps_cover_listed_values', () => {
  const listed: [Record<string, string>, string[]][] = [
    [labels.AUTO_RELEASE_LABEL, ['next_trading_day', 'calendar_row', 'open_confirmed']],
    [
      labels.INTENT_REASON_LABEL,
      [
        'approval_denied',
        'approval_expired',
        'valid_until_passed',
        'run_abandoned',
        'trading_killed',
        'trading_paused',
        'trading_halted',
        'operator_cancel',
        'shutdown_drain',
        'session_closed',
        'paper_mode',
        'chain_finished',
      ],
    ],
    [
      labels.ORDER_REASON_LABEL,
      [
        'limiter_timeout',
        'resend_exhausted',
        'kill_before_send',
        'shutdown_before_send',
        'recovery_not_sent',
        'recovery_unknown',
        'shutdown_inflight',
        'ambiguous',
        'rate_limited_refusal',
        'tripwire',
        'broker_rejected',
        'broker_side',
        'absent_proven',
        'eod_expired',
        'cancel_confirmed',
        'operator_adopt',
        'operator_declared_absent',
      ],
    ],
    [
      labels.TOPIC_LABEL,
      [
        'system',
        'trading',
        'command',
        'scheduler',
        'market',
        'agent',
        'risk',
        'approval',
        'intent',
        'order',
        'fill',
        'position',
        'account',
        'reconcile',
        'broker',
        'security',
        'notify',
        'report',
        'conformance',
      ],
    ],
    [labels.COMPONENT_LABEL, ['trader', 'api', 'broker', 'stream', 'scheduler', 'agent', 'telegram']],
    [labels.VALIDATION_TYPE_LABEL, ['range_too_wide', 'range_inverted', 'conflict', 'too_many', 'confirm_mismatch']],
    [labels.SETTING_CHOICE_LABEL.APPROVAL_MODE ?? {}, ['manual', 'manual_above', 'auto']],
    [labels.SETTING_CHOICE_LABEL.LLM_MODE ?? {}, ['off', 'rules', 'llm']],
  ]
  for (const [map, values] of listed) {
    for (const value of values) expect(labelOf(map, value), value).not.toBe(value)
    expect(Object.keys(map).sort()).toEqual([...values].sort())
  }
})

it('mode_text_never_calls_real_money_safe', () => {
  const of = (env: string, trading_mode: string) => labels.modeOf({ env, trading_mode })
  expect(of('prod', 'live')).toEqual({ text: '실전투자 · 실제 주문 — 실제 자금이 거래됩니다', tone: 'critical' })
  expect(of('mock', 'live').tone).toBe('info')
  // 표에 없는 조합은 값 그대로, 가장 위험한 톤으로 보인다.
  const unknown = of('staging', 'dry')
  expect(unknown.tone).toBe('critical')
  expect(unknown.text).toContain('staging')
  expect(unknown.text).toContain('dry')
})

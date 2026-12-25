/** 리스크 화면의 표본. 설정의 명세는 core `RUNTIME_SETTING_SPECS`에서 옮긴 것이다(종류, 방향, 범위, 기본값). */
import type { Schemas } from '../../lib/schema.ts'

type Setting = Schemas['RuntimeSettingOut']

function setting(over: Pick<Setting, 'key' | 'label_ko' | 'kind' | 'looser_is' | 'value'> & Partial<Setting>): Setting {
  return {
    unit: null,
    choices: [],
    minimum: null,
    min_exclusive: false,
    maximum: null,
    nullable: false,
    source: 'default',
    version: 0,
    updated_at: null,
    updated_by: null,
    ...over,
  }
}

const COUNT = { kind: 'int', looser_is: 'higher' } as const
const PERCENT = { kind: 'decimal', looser_is: 'higher', unit: '%', minimum: '0', min_exclusive: true } as const

/** 서버가 주는 순서 그대로. */
export const SETTINGS: readonly Setting[] = [
  setting({
    key: 'APPROVAL_MODE',
    label_ko: '진입 승인 방식',
    kind: 'enum',
    looser_is: 'custom',
    choices: ['manual', 'manual_above', 'auto'],
    value: 'manual_above',
    source: 'runtime',
    version: 2,
    updated_at: '2026-12-23T00:05:00Z',
    updated_by: 'dashboard:operator',
  }),
  setting({
    ...COUNT,
    key: 'APPROVAL_MANUAL_ABOVE_KRW',
    label_ko: '수동 승인 문턱 금액',
    unit: '원',
    minimum: '0',
    value: 1_000_000,
  }),
  setting({
    key: 'LLM_MODE',
    label_ko: '판단 모델 모드',
    kind: 'enum',
    looser_is: 'custom',
    choices: ['off', 'rules', 'llm'],
    value: 'llm',
    source: 'env',
  }),
  setting({ ...COUNT, key: 'RISK_MAX_POSITIONS', label_ko: '최대 보유 종목 수', unit: '개', minimum: '1', maximum: '20', value: 5 }),
  setting({
    ...COUNT,
    key: 'RISK_MAX_ENTRIES_PER_DAY',
    label_ko: '하루 진입 수 한도',
    unit: '회',
    minimum: '0',
    maximum: '20',
    value: 3,
  }),
  setting({ ...PERCENT, key: 'RISK_PER_TRADE_PCT', label_ko: '거래당 위험', maximum: '2.0', value: '0.5' }),
  setting({ ...PERCENT, key: 'RISK_MAX_POSITION_PCT', label_ko: '종목당 비중 한도', maximum: '30', value: '15' }),
  setting({ ...PERCENT, key: 'RISK_MAX_GROSS_EXPOSURE_PCT', label_ko: '총 노출 한도', maximum: '100', value: '80' }),
  setting({ ...PERCENT, key: 'RISK_DAILY_LOSS_LIMIT_PCT', label_ko: '일일 손실 한도', maximum: '10', value: '2.0' }),
  setting({
    ...COUNT,
    key: 'RISK_MAX_ORDER_KRW',
    label_ko: '주문 한 건의 금액 한도',
    unit: '원',
    minimum: '1',
    maximum: '50000000',
    nullable: true,
    value: null,
  }),
  setting({ key: 'TELEGRAM_NOTIFY_ORDER_ACCEPTED', label_ko: '주문 접수 알림', kind: 'bool', looser_is: 'neither', value: false }),
]

export function aSetting(key: string, over: Partial<Setting> = {}): Setting {
  const found = SETTINGS.find((s) => s.key === key)
  if (found === undefined) throw new Error(`표본에 없는 설정: ${key}`)
  return { ...found, ...over }
}

export function someSettings(items: readonly Setting[] = SETTINGS): Schemas['RuntimeSettingsOut'] {
  return { config_written_at: '2026-12-22T23:30:00Z', items: [...items] }
}

export function aReason(
  reason: Schemas['StateReason'],
  over: Partial<Schemas['StateReasonOut']> = {},
): Schemas['StateReasonOut'] {
  return { reason, state: 'HALTED', blocks_exits: false, blocks_cancel: false, auto_release: null, ...over }
}

export function aLimit(over: Partial<Schemas['RiskLimitOut']> = {}): Schemas['RiskLimitOut'] {
  return {
    key: 'daily_loss',
    label_ko: '일일 손실',
    setting: 'RISK_DAILY_LOSS_LIMIT_PCT',
    unit: '%',
    used: '0.4000',
    limit: '2.0',
    breached: false,
    ...over,
  }
}

export function aBlock(over: Partial<Schemas['SymbolBlockOut']> = {}): Schemas['SymbolBlockOut'] {
  return {
    id: 4,
    symbol: '005930',
    name: '가나전자',
    reason: 'OPERATOR',
    scope: 'ALL',
    note: '실적 발표 전까지 보류',
    ref_order_id: null,
    active: true,
    created_at: '2026-12-23T00:07:00Z',
    expires_at: null,
    cleared_at: null,
    cleared_by: null,
    ...over,
  }
}

export function aVerdict(over: Partial<Schemas['RiskVerdictOut']> = {}): Schemas['RiskVerdictOut'] {
  return {
    intent_id: 'int:run:2026-12-23:cycle:0910:E:C01',
    stage: 'GATE',
    decision: 'APPROVE_REDUCED',
    qty: 10,
    reason_code: 'B50',
    requires_approval: true,
    size_binding: 'cash',
    cost_pct: '0.2300',
    est_cost_krw: 715_000,
    stop_loss_pct: '2.0000',
    take_profit_pct: '4.0000',
    halt_reason: null,
    price_policy: null,
    evaluated_at: '2026-12-23T00:10:00Z',
    rules: [
      { rule_id: 'B14', outcome: 'PASS', observed: '13.9179bps, 1틱', limit: '30.0000bps, 3틱', note_ko: null },
      { rule_id: 'B50', outcome: 'REDUCE', observed: '858,000원', limit: '720,000원', note_ko: 'cash_reduced: 가용 현금에 맞춰 줄였다' },
    ],
    ...over,
  }
}

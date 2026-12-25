import { describe, expect, it } from 'vitest'
import {
  type CommandIO,
  COMMANDS,
  type CommandType,
  type ConfirmLevel,
  type ResultSummary,
  stricter,
  summarizeResult,
} from './catalogue.ts'

interface OpenApi {
  paths: Record<string, Record<string, { parameters?: { name: string; in: string }[] }>>
}
interface CoreCommand {
  type: string
  confirm: ConfirmLevel
  risk_increasing: boolean
  long_running: boolean
  result_schema: { required?: string[] }
}

function only<T>(files: Record<string, T>): T {
  const [value] = Object.values(files)
  if (value === undefined) throw new Error('계약 파일이 없습니다')
  return value
}

const openapi = only(import.meta.glob<OpenApi>('../../openapi.json', { eager: true, import: 'default' }))
const core = only(
  import.meta.glob<CoreCommand[]>('../api/fixtures/command_catalogue.json', { eager: true, import: 'default' }),
)

const TYPES = Object.keys(COMMANDS) as CommandType[]

/** 멱등 키를 받는 경로가 곧 명령 경로다. */
const COMMAND_PATHS = Object.entries(openapi.paths)
  .filter(([, item]) => item.post?.parameters?.some((p) => p.in === 'header' && p.name === 'Idempotency-Key'))
  .map(([path]) => path)

describe('명령 표', () => {
  it('twenty_one_types', () => {
    expect(TYPES).toHaveLength(21)
    for (const type of TYPES) expect(COMMANDS[type].type).toBe(type)
    expect(new Set(TYPES.map((t) => COMMANDS[t].label)).size).toBe(21)
  })

  it('paths_are_post_in_openapi', () => {
    // 서버에 있는데 화면에 없는 명령도, 화면에만 있는 명령도 없다.
    expect(TYPES.map((t) => COMMANDS[t].path).sort()).toEqual([...COMMAND_PATHS].sort())
  })

  it('confirm_levels_match_table', () => {
    const at = (level: ConfirmLevel) => TYPES.filter((t) => COMMANDS[t].confirm === level).sort()
    expect(at('type_profile')).toEqual(['trading.reset', 'trading.resume'])
    expect(at('confirm')).toEqual([
      'calendar.set_day',
      'order.cancel',
      'order.cancel_all',
      'order.manual_exit',
      'order.resolve_unknown',
      'reconcile.resolve_diff',
      'settings.set',
      'trading.flatten',
      'trading.kill',
    ])
    expect(at('none')).toHaveLength(10)
  })

  it('risk_increasing_set', () => {
    expect(TYPES.filter((t) => COMMANDS[t].riskIncreasing).sort()).toEqual([
      'agent.run_now',
      'settings.set',
      'trading.reset',
      'trading.resume',
    ])
  })

  it('versioned_commands', () => {
    const versions = TYPES.filter((t) => COMMANDS[t].version !== null).map((t) => [t, COMMANDS[t].version])
    expect(versions).toEqual([
      ['trading.resume', 'trading'],
      ['trading.reset', 'trading'],
      ['settings.set', 'setting'],
    ])
  })

  /** frontend.md 4.7절의 표에서 옮겨 적은 것이다. 명령 이력(`commands`)은 언제나 들어간다. */
  it('invalidates_match_table', () => {
    const heads = Object.fromEntries(
      TYPES.map((type) => [type, COMMANDS[type].invalidates.map((key) => key.join('/')).join(' ')]),
    )
    expect(heads).toEqual({
      'trading.kill': 'commands control orders intents overview risk',
      'trading.pause': 'commands control overview',
      'trading.resume': 'commands control overview',
      'trading.reset': 'commands control overview',
      'trading.flatten': 'commands intents orders positions overview',
      'order.cancel': 'commands orders intents',
      'order.cancel_all': 'commands orders intents',
      'order.manual_exit': 'commands intents orders positions',
      'order.resolve_unknown': 'commands orders intents positions risk',
      'approval.decide': 'commands approvals intents runs overview',
      'agent.run_now': 'commands runs overview',
      'settings.set': 'commands settings risk control',
      'calendar.set_day': 'commands market system',
      'symbol.block': 'commands risk positions market',
      'symbol.unblock': 'commands risk positions market',
      'reconcile.run': 'commands system positions overview',
      'reconcile.resolve_diff': 'commands system positions risk overview',
      'scheduler.run_job': 'commands system',
      'report.export': 'commands artifacts reports',
      'backup.run': 'commands system',
      'notify.test': 'commands notifications',
    })
  })

  it('matches_command_catalogue_json_if_present', () => {
    const rows = core.map(({ type, confirm, risk_increasing, long_running }) => ({
      type,
      confirm,
      riskIncreasing: risk_increasing,
      longRunning: long_running,
    }))
    expect(
      TYPES.map((t) => COMMANDS[t])
        .map(({ type, confirm, riskIncreasing, longRunning }) => ({ type, confirm, riskIncreasing, longRunning }))
        .sort((a, b) => a.type.localeCompare(b.type)),
    ).toEqual(rows.sort((a, b) => a.type.localeCompare(b.type)))
  })
})

const RESULTS: { readonly [T in CommandType]: [result: CommandIO[T]['result'], summary: ResultSummary] } = {
  'trading.kill': [
    { state: 'KILLED', cancel_requested: 3, cancel_confirmed: 3 },
    { text: '긴급 정지됨 — 취소 요청 3건, 확인 3건', attention: false },
  ],
  'trading.pause': [{ state: 'PAUSED' }, { text: '거래 상태: 일시정지' }],
  'trading.resume': [{ state: 'RUNNING' }, { text: '거래 상태: 실행 중' }],
  'trading.reset': [{ state: 'PAUSED' }, { text: '거래 상태: 일시정지' }],
  'trading.flatten': [{ intent_ids: ['int:1', 'int:2'] }, { text: '청산 의도 2건 생성' }],
  'order.cancel': [{ action_state: 'CONFIRMED' }, { text: '취소 요청: 확인됨', attention: false }],
  'order.cancel_all': [{ requested: 4, confirmed: 4 }, { text: '취소 요청 4건, 확인 4건', attention: false }],
  'order.manual_exit': [
    { intent_id: 'int:9', state: 'APPROVED' },
    { text: '청산 의도 생성(승인됨)', link: { label: '의도 보기', to: '/orders/int:9' }, attention: false },
  ],
  'order.resolve_unknown': [{ order_state: 'REJECTED' }, { text: '주문 상태: 거절' }],
  'approval.decide': [{ status: 'approved' }, { text: '승인 상태: 승인' }],
  'agent.run_now': [
    { run_id: 'run:2026-12-23:manual:1' },
    { text: '실행을 시작했습니다', link: { label: '실행 보기', to: '/decisions/run:2026-12-23:manual:1' } },
  ],
  'settings.set': [{ key: 'RISK_MAX_ORDER_KRW', old: 500_000, new: null }, { text: 'RISK_MAX_ORDER_KRW: 500000 → 없음' }],
  'calendar.set_day': [{ date: '2026-12-31' }, { text: '2026-12-31 수정됨' }],
  'symbol.block': [{ active: true }, { text: '차단 활성' }],
  'symbol.unblock': [{ active: false }, { text: '차단 해제됨', attention: false }],
  'reconcile.run': [{ outcome: 'CLEAN', diffs: 0 }, { text: '대사 결과: 일치, 차이 0건', attention: false }],
  'reconcile.resolve_diff': [{ resolved: true }, { text: '해소됨', attention: false }],
  'scheduler.run_job': [{ run_key: 'close:2026-12-23', status: 'ok' }, { text: '작업 상태: 완료', attention: false }],
  'report.export': [{ artifact_ids: [1, 2, 3] }, { text: '파일 3개 생성', link: { label: '리포트 보기', to: '/reports' } }],
  'backup.run': [{ artifact_id: 8 }, { text: '백업 생성(#8)' }],
  'notify.test': [{ notification_id: 55 }, { text: '알림을 큐에 넣었습니다(#55)' }],
}

describe('결과 요약', () => {
  it.each(TYPES)('summarize_result_all_types: %s', (type) => {
    const [result, summary] = RESULTS[type]
    expect(summarizeResult(type, result)).toEqual(summary)
    // 손으로 옮긴 결과 타입이 서버의 결과 모델과 같은 칸을 갖는지 본다.
    const { required } = core.find((c) => c.type === type)!.result_schema
    expect(Object.keys(result).sort()).toEqual([...required!].sort())
  })

  it.each([
    [null, '없음'],
    ['0.5', '0.5'],
    ['manual', 'manual'],
    [true, 'true'],
    [3, '3'],
    [['a', 'b'], '["a","b"]'],
  ])('setting_values_read_as_text: %j', (value, text) => {
    expect(summarizeResult('settings.set', { key: 'K', old: value, new: value }).text).toBe(`K: ${text} → ${text}`)
  })

  it('unresolved_and_inactive_are_told_apart', () => {
    expect(summarizeResult('reconcile.resolve_diff', { resolved: false }).text).toBe('해소되지 않음')
    expect(summarizeResult('symbol.unblock', { active: true }).text).toBe('차단 활성')
  })

  /** 서버는 이것들도 `succeeded`로 돌려준다(ops.md 7.2절). 명령은 처리됐지만 바란 일은 일어나지 않았다. */
  const row = <T extends CommandType>(type: T, result: CommandIO[T]['result'], attention: boolean) =>
    [type, JSON.stringify(result), attention, () => summarizeResult(type, result)] as const
  it.each([
    row('trading.kill', { state: 'KILLED', cancel_requested: 3, cancel_confirmed: 2 }, true),
    row('trading.kill', { state: 'KILLED', cancel_requested: 0, cancel_confirmed: 0 }, false),
    row('trading.kill', { state: 'KILLED', cancel_requested: 0, cancel_confirmed: 0, orders_left: 1 }, true),
    row('trading.kill', { state: 'KILLED', cancel_requested: 0, cancel_confirmed: 0, deferred: true }, true),
    row(
      'trading.kill',
      { state: 'KILLED', cancel_requested: 2, cancel_confirmed: 2, cancel_pending: 0, orders_left: 0, deferred: false },
      false,
    ),
    row('trading.flatten', { intent_ids: ['int:1'], skipped: {} }, false),
    row('trading.flatten', { intent_ids: [], skipped: {} }, false),
    row('trading.flatten', { intent_ids: ['int:1'], skipped: { '000660': 'symbol_blocked' } }, true),
    row('order.cancel_all', { requested: 4, confirmed: 3 }, true),
    row('order.cancel_all', { requested: 0, confirmed: 0 }, false),
    ...(['PENDING', 'SENDING', 'ACKED', 'REJECTED', 'UNKNOWN', 'NOT_SENT', 'MOOT'] as const).map((s) =>
      row('order.cancel', { action_state: s }, true),
    ),
    // `DONE`은 전량 체결로도 브로커의 거절로도 끝난다. 결과만으로는 가를 수 없다.
    ...(['RISK_REJECTED', 'AWAITING_APPROVAL', 'DENIED', 'EXPIRED', 'CANCELED', 'DONE'] as const).map((s) =>
      row('order.manual_exit', { intent_id: 'int:9', state: s }, true),
    ),
    ...(['APPROVED', 'SUBMITTING', 'SHADOWED'] as const).map((s) =>
      row('order.manual_exit', { intent_id: 'int:9', state: s }, false),
    ),
    row('symbol.unblock', { active: true }, true),
    row('reconcile.run', { outcome: 'HEALED', diffs: 2 }, false),
    row('reconcile.run', { outcome: 'BLOCKING', diffs: 1 }, true),
    row('reconcile.run', { outcome: 'FAILED', diffs: 0 }, true),
    row('reconcile.resolve_diff', { resolved: false }, true),
    row('scheduler.run_job', { run_key: 'k', status: 'running' }, false),
    ...(['skipped', 'error', 'missed', 'interrupted'] as const).map((s) =>
      row('scheduler.run_job', { run_key: 'k', status: s }, true),
    ),
  ])('result_that_fell_short_needs_attention: %s %s', (_type, _result, attention, summarize) => {
    expect(summarize().attention ?? false).toBe(attention)
  })

  it('kill_says_what_is_still_alive', () => {
    const text = (left: number, deferred: boolean) =>
      summarizeResult('trading.kill', {
        state: 'KILLED',
        cancel_requested: 3,
        cancel_confirmed: 1,
        cancel_pending: 2,
        orders_left: left,
        deferred,
      }).text
    expect(text(2, false)).toBe('긴급 정지됨 — 취소 요청 3건, 확인 1건, 살아 있는 주문 2건')
    expect(text(4, true)).toBe(
      '긴급 정지됨 — 취소 요청 3건, 확인 1건, 살아 있는 주문 4건 — 지금은 취소를 보낼 수 없어 미뤘습니다',
    )
  })

  it('flatten_names_what_it_could_not_sell', () => {
    const skipped = { '000660': 'symbol_blocked', '035720': 'halted' }
    expect(summarizeResult('trading.flatten', { intent_ids: ['int:1'], skipped }).text).toBe(
      '청산 의도 1건 생성, 제외 2종목(000660, 035720)',
    )
  })

  it.each(TYPES)('unreadable_result_never_throws: %s', (type) => {
    for (const odd of [{}, { intent_ids: null, artifact_ids: null }, 'x', []]) {
      expect(summarizeResult(type, odd as never).text, JSON.stringify(odd)).toEqual(expect.any(String))
    }
  })

  it('unreadable_result_says_so', () => {
    expect(summarizeResult('trading.flatten', {} as never)).toEqual({ text: '결과를 읽지 못했습니다', attention: true })
  })
})

describe('확인 수준', () => {
  it.each([
    ['none', undefined, 'none'],
    ['none', 'confirm', 'confirm'],
    ['confirm', 'none', 'confirm'],
    ['confirm', 'type_profile', 'type_profile'],
    ['type_profile', 'confirm', 'type_profile'],
  ] as const)('stricter_only_raises: %s + %s', (a, b, expected) => {
    expect(stricter(a, b)).toBe(expected)
  })
})

/**
 * 명령 21종의 표: 경로, 확인 수준, 입력과 결과의 모양, 끝났을 때 다시 읽을 조회.
 * 확인 수준과 위험 표시는 서버 카탈로그의 값을 그대로 옮긴 것이다. 화면이 규칙을 새로 만들지 않는다.
 */
import {
  APPROVAL_STATUS_LABEL,
  INTENT_STATE_LABEL,
  JOB_RUN_STATUS_LABEL,
  labelOf,
  ORDER_ACTION_STATE_LABEL,
  ORDER_STATE_LABEL,
  RECONCILE_OUTCOME_LABEL,
  TRADING_STATE_LABEL,
} from '../lib/labels.ts'
import type { paths, Schemas } from '../lib/schema.ts'
import type { IsoDate } from '../lib/time.ts'

/** 본문이나 경로에 넣을 것이 없다. */
type Nothing = Record<string, never>
/** 본문에서 화면이 채우지 않는 칸을 뺀 것. `expect`와 `confirm_profile`은 제출할 때 붙는다. */
type BodyOf<K extends keyof Schemas> = Omit<Schemas[K], 'expect' | 'confirm_profile'>
/** 경로 매개변수. 계약에서 뽑으므로 서버가 이름을 바꾸면 타입 검사가 멈춘다. */
type PathOf<P extends keyof paths> = paths[P] extends { post: { parameters: { path: infer Params } } } ? Params : never

/** `result`만 손으로 적는다. 스키마에는 자유 형식 JSON으로만 나오기 때문이다. */
export interface CommandIO {
  'trading.kill': {
    path: Nothing
    body: BodyOf<'ReasonIn'>
    result: {
      state: Schemas['TradingState']
      cancel_requested: number
      cancel_confirmed: number
      // 계약 1.2.0에서 더해졌다. 그 전에 끝난 명령의 결과에는 없다(아래 `skipped`도 같다).
      cancel_pending?: number
      /** 돌려주는 시점에 원장에 살아 있는 주문 전부. */
      orders_left?: number
      /** 지금은 취소를 보낼 수 없어 미뤘다. */
      deferred?: boolean
    }
  }
  'trading.pause': { path: Nothing; body: BodyOf<'ReasonIn'>; result: { state: Schemas['TradingState'] } }
  'trading.resume': { path: Nothing; body: Nothing; result: { state: Schemas['TradingState'] } }
  'trading.reset': { path: Nothing; body: BodyOf<'ResetIn'>; result: { state: Schemas['TradingState'] } }
  'trading.flatten': {
    path: Nothing
    body: BodyOf<'FlattenIn'>
    /** `skipped`는 종목 → 청산 주문을 내지 못한 사유 코드. 비어 있어야 대상을 모두 처리한 것이다. */
    result: { intent_ids: string[]; skipped?: Record<string, string> }
  }
  'order.cancel': {
    path: PathOf<'/api/orders/{order_id}/cancel'>
    body: Nothing
    result: { action_state: Schemas['OrderActionState'] }
  }
  'order.cancel_all': {
    path: Nothing
    body: BodyOf<'CancelAllIn'>
    result: { requested: number; confirmed: number }
  }
  'order.manual_exit': {
    path: PathOf<'/api/positions/{symbol}/exit'>
    body: BodyOf<'ManualExitIn'>
    result: { intent_id: string; state: Schemas['IntentState'] }
  }
  'order.resolve_unknown': {
    path: PathOf<'/api/orders/{order_id}/resolve'>
    body: BodyOf<'ResolveOrderIn'>
    result: { order_state: Schemas['OrderState'] }
  }
  'approval.decide': {
    path: PathOf<'/api/approvals/{approval_id}/decision'>
    body: BodyOf<'ApprovalDecisionIn'>
    result: { status: Schemas['ApprovalStatus'] }
  }
  'agent.run_now': { path: Nothing; body: Nothing; result: { run_id: string } }
  'settings.set': {
    path: PathOf<'/api/settings/runtime/{key}'>
    body: BodyOf<'SettingSetIn'>
    result: { key: string; old: unknown; new: unknown }
  }
  'calendar.set_day': {
    path: PathOf<'/api/market/calendar/{date}'>
    body: BodyOf<'CalendarDayIn'>
    result: { date: IsoDate }
  }
  'symbol.block': { path: Nothing; body: BodyOf<'BlockIn'>; result: { active: boolean } }
  'symbol.unblock': {
    path: PathOf<'/api/risk/blocks/{symbol}/clear'>
    body: BodyOf<'UnblockIn'>
    result: { active: boolean }
  }
  'reconcile.run': {
    path: Nothing
    body: BodyOf<'ReconcileRunIn'>
    result: { outcome: Schemas['ReconcileOutcome']; diffs: number }
  }
  'reconcile.resolve_diff': {
    path: PathOf<'/api/system/reconcile/diffs/{diff_id}/resolve'>
    body: BodyOf<'ResolveDiffIn'>
    result: { resolved: boolean }
  }
  'scheduler.run_job': {
    path: PathOf<'/api/system/jobs/{job_id}/run'>
    body: Nothing
    result: { run_key: string; status: Schemas['JobRunStatus'] }
  }
  'report.export': { path: Nothing; body: BodyOf<'ExportIn'>; result: { artifact_ids: number[] } }
  'backup.run': { path: Nothing; body: Nothing; result: { artifact_id: number } }
  'notify.test': { path: Nothing; body: Nothing; result: { notification_id: number } }
}

export type CommandType = keyof CommandIO
/** `none`은 한 번 클릭, `confirm`은 대화상자 확인 1회, `type_profile`은 프로필 이름 입력까지. */
export type ConfirmLevel = 'none' | 'confirm' | 'type_profile'

const LEVELS: readonly ConfirmLevel[] = ['none', 'confirm', 'type_profile']

/** 둘 중 엄한 쪽. 화면은 카탈로그의 수준을 올릴 수만 있다. */
export function stricter(a: ConfirmLevel, b: ConfirmLevel = 'none'): ConfirmLevel {
  return LEVELS.indexOf(b) > LEVELS.indexOf(a) ? b : a
}

export interface CommandDef {
  type: CommandType
  path: keyof paths
  label: string
  confirm: ConfirmLevel
  /** 위험을 늘릴 수 있다. 트레이더가 응답하지 않으면 서버가 받지 않는다. */
  riskIncreasing: boolean
  longRunning: boolean
  /** `expect.version`에 넣을 버전의 출처. 그 사이 바뀌었으면 트레이더가 거절한다. */
  version: 'trading' | 'setting' | null
  /** 종료 상태에서 무효화할 키 접두사. */
  invalidates: readonly (readonly unknown[])[]
}

export interface CommandInput<T extends CommandType> {
  path: CommandIO[T]['path']
  body: CommandIO[T]['body']
  expectVersion?: number
}

/** 종료 상태에서 다시 읽을 조회. 명령 이력은 언제나 들어간다. */
function refresh(...heads: string[]): CommandDef['invalidates'] {
  return [['commands'], ...heads.map((head) => [head])]
}

/** 대부분의 명령에 맞는 값. 다른 명령만 아래 줄에서 덮어쓴다. */
const PLAIN = { riskIncreasing: false, longRunning: false, version: null } as const

export const COMMANDS: { readonly [T in CommandType]: CommandDef } = {
  'trading.kill': {
    ...PLAIN,
    type: 'trading.kill',
    path: '/api/control/kill',
    label: '긴급 정지',
    confirm: 'confirm',
    invalidates: refresh('control', 'orders', 'intents', 'overview', 'risk'),
  },
  'trading.pause': {
    ...PLAIN,
    type: 'trading.pause',
    path: '/api/control/pause',
    label: '일시정지',
    confirm: 'none',
    invalidates: refresh('control', 'overview'),
  },
  'trading.resume': {
    ...PLAIN,
    type: 'trading.resume',
    path: '/api/control/resume',
    label: '거래 재개',
    confirm: 'type_profile',
    riskIncreasing: true,
    version: 'trading',
    invalidates: refresh('control', 'overview'),
  },
  'trading.reset': {
    ...PLAIN,
    type: 'trading.reset',
    path: '/api/control/reset',
    label: '상태 초기화',
    confirm: 'type_profile',
    riskIncreasing: true,
    version: 'trading',
    invalidates: refresh('control', 'overview'),
  },
  'trading.flatten': {
    ...PLAIN,
    type: 'trading.flatten',
    path: '/api/control/flatten',
    label: '전량 청산',
    confirm: 'confirm',
    invalidates: refresh('intents', 'orders', 'positions', 'overview'),
  },
  'order.cancel': {
    ...PLAIN,
    type: 'order.cancel',
    path: '/api/orders/{order_id}/cancel',
    label: '주문 취소',
    confirm: 'confirm',
    invalidates: refresh('orders', 'intents'),
  },
  'order.cancel_all': {
    ...PLAIN,
    type: 'order.cancel_all',
    path: '/api/orders/cancel-all',
    label: '미체결 일괄 취소',
    confirm: 'confirm',
    invalidates: refresh('orders', 'intents'),
  },
  'order.manual_exit': {
    ...PLAIN,
    type: 'order.manual_exit',
    path: '/api/positions/{symbol}/exit',
    label: '수동 청산',
    confirm: 'confirm',
    invalidates: refresh('intents', 'orders', 'positions'),
  },
  'order.resolve_unknown': {
    ...PLAIN,
    type: 'order.resolve_unknown',
    path: '/api/orders/{order_id}/resolve',
    label: '미상 주문 해소',
    confirm: 'confirm',
    invalidates: refresh('orders', 'intents', 'positions', 'risk'),
  },
  'approval.decide': {
    ...PLAIN,
    type: 'approval.decide',
    path: '/api/approvals/{approval_id}/decision',
    label: '승인 판정',
    confirm: 'none',
    invalidates: refresh('approvals', 'intents', 'runs', 'overview'),
  },
  'agent.run_now': {
    ...PLAIN,
    type: 'agent.run_now',
    path: '/api/agent/run-now',
    label: '판단 즉시 실행',
    confirm: 'none',
    riskIncreasing: true,
    invalidates: refresh('runs', 'overview'),
  },
  // 느슨해지는 변경이면 서버가 프로필 이름까지 요구한다. 그때는 대화상자가 스스로 수준을 올린다.
  'settings.set': {
    ...PLAIN,
    type: 'settings.set',
    path: '/api/settings/runtime/{key}',
    label: '설정 변경',
    confirm: 'confirm',
    riskIncreasing: true,
    version: 'setting',
    invalidates: refresh('settings', 'risk', 'control'),
  },
  'calendar.set_day': {
    ...PLAIN,
    type: 'calendar.set_day',
    path: '/api/market/calendar/{date}',
    label: '거래일 수정',
    confirm: 'confirm',
    invalidates: refresh('market', 'system'),
  },
  'symbol.block': {
    ...PLAIN,
    type: 'symbol.block',
    path: '/api/risk/blocks',
    label: '종목 차단',
    confirm: 'none',
    invalidates: refresh('risk', 'positions', 'market'),
  },
  'symbol.unblock': {
    ...PLAIN,
    type: 'symbol.unblock',
    path: '/api/risk/blocks/{symbol}/clear',
    label: '종목 차단 해제',
    confirm: 'none',
    invalidates: refresh('risk', 'positions', 'market'),
  },
  'reconcile.run': {
    ...PLAIN,
    type: 'reconcile.run',
    path: '/api/system/reconcile/run',
    label: '대사 실행',
    confirm: 'none',
    invalidates: refresh('system', 'positions', 'overview'),
  },
  'reconcile.resolve_diff': {
    ...PLAIN,
    type: 'reconcile.resolve_diff',
    path: '/api/system/reconcile/diffs/{diff_id}/resolve',
    label: '대사 차이 해소',
    confirm: 'confirm',
    invalidates: refresh('system', 'positions', 'risk', 'overview'),
  },
  'scheduler.run_job': {
    ...PLAIN,
    type: 'scheduler.run_job',
    path: '/api/system/jobs/{job_id}/run',
    label: '작업 수동 실행',
    confirm: 'none',
    invalidates: refresh('system'),
  },
  'report.export': {
    ...PLAIN,
    type: 'report.export',
    path: '/api/reports/export',
    label: '리포트 내보내기',
    confirm: 'none',
    longRunning: true,
    invalidates: refresh('artifacts', 'reports'),
  },
  'backup.run': {
    ...PLAIN,
    type: 'backup.run',
    path: '/api/system/backups/run',
    label: '백업 실행',
    confirm: 'none',
    longRunning: true,
    invalidates: refresh('system'),
  },
  'notify.test': {
    ...PLAIN,
    type: 'notify.test',
    path: '/api/system/notify-test',
    label: '알림 시험 전송',
    confirm: 'none',
    invalidates: refresh('notifications'),
  },
}

export interface ResultSummary {
  text: string
  link?: { label: string; to: string }
  /** 명령은 처리됐지만 바란 일이 일어나지 않았거나 덜 됐다. 초록 `완료`로 알리면 된 줄 안다. */
  attention?: boolean
}

/** 설정 값은 종류마다 모양이 다르다. `null`은 값을 모르는 것이 아니라 한도를 두지 않는다는 뜻이다. */
function settingText(value: unknown): string {
  if (value === null) return '없음'
  return typeof value === 'string' ? value : JSON.stringify(value)
}

function tradingState(r: { state: Schemas['TradingState'] }): ResultSummary {
  return { text: `거래 상태: ${labelOf(TRADING_STATE_LABEL, r.state)}` }
}

function blockState(r: { active: boolean }): ResultSummary {
  return { text: r.active ? '차단 활성' : '차단 해제됨' }
}

/**
 * 청산이 바란 대로 나아간 의도 상태. 페이퍼 모드에서는 기록(`SHADOWED`)이 그 끝이다.
 * `DONE`은 넣지 않는다. 전량 체결로도 브로커의 거절로도 끝나는데 결과에는 어느 쪽인지가 없다.
 */
const EXIT_UNDER_WAY: readonly Schemas['IntentState'][] = ['APPROVED', 'SUBMITTING', 'SHADOWED']

const SUMMARIES: { readonly [T in CommandType]: (r: CommandIO[T]['result']) => ResultSummary } = {
  'trading.kill': ({ cancel_requested: asked, cancel_confirmed: done, orders_left: left = 0, deferred = false }) => ({
    text:
      `긴급 정지됨 — 취소 요청 ${asked}건, 확인 ${done}건` +
      (left > 0 ? `, 살아 있는 주문 ${left}건` : '') +
      (deferred ? ' — 지금은 취소를 보낼 수 없어 미뤘습니다' : ''),
    attention: done < asked || left > 0 || deferred,
  }),
  'trading.pause': tradingState,
  'trading.resume': tradingState,
  'trading.reset': tradingState,
  'trading.flatten': ({ intent_ids, skipped = {} }) => {
    const missed = Object.keys(skipped)
    const text = `청산 의도 ${intent_ids.length}건 생성`
    return missed.length === 0
      ? { text }
      : { text: `${text}, 제외 ${missed.length}종목(${missed.join(', ')})`, attention: true }
  },
  'order.cancel': (r) => ({
    text: `취소 요청: ${labelOf(ORDER_ACTION_STATE_LABEL, r.action_state)}`,
    attention: r.action_state !== 'CONFIRMED',
  }),
  'order.cancel_all': (r) => ({
    text: `취소 요청 ${r.requested}건, 확인 ${r.confirmed}건`,
    attention: r.confirmed < r.requested,
  }),
  'order.manual_exit': (r) => ({
    text: `청산 의도 생성(${labelOf(INTENT_STATE_LABEL, r.state)})`,
    link: { label: '의도 보기', to: `/orders/${r.intent_id}` },
    attention: !EXIT_UNDER_WAY.includes(r.state),
  }),
  'order.resolve_unknown': (r) => ({ text: `주문 상태: ${labelOf(ORDER_STATE_LABEL, r.order_state)}` }),
  'approval.decide': (r) => ({ text: `승인 상태: ${labelOf(APPROVAL_STATUS_LABEL, r.status)}` }),
  'agent.run_now': (r) => ({
    text: '실행을 시작했습니다',
    link: { label: '실행 보기', to: `/decisions/${r.run_id}` },
  }),
  'settings.set': (r) => ({ text: `${r.key}: ${settingText(r.old)} → ${settingText(r.new)}` }),
  'calendar.set_day': (r) => ({ text: `${r.date} 수정됨` }),
  'symbol.block': blockState,
  // 운영자의 차단을 풀어도 다른 사유의 차단이 남아 있을 수 있다.
  'symbol.unblock': (r) => ({ ...blockState(r), attention: r.active }),
  'reconcile.run': (r) => ({
    text: `대사 결과: ${labelOf(RECONCILE_OUTCOME_LABEL, r.outcome)}, 차이 ${r.diffs}건`,
    attention: r.outcome !== 'CLEAN' && r.outcome !== 'HEALED',
  }),
  'reconcile.resolve_diff': (r) => ({ text: r.resolved ? '해소됨' : '해소되지 않음', attention: !r.resolved }),
  'scheduler.run_job': (r) => ({
    text: `작업 상태: ${labelOf(JOB_RUN_STATUS_LABEL, r.status)}`,
    attention: r.status !== 'ok' && r.status !== 'running',
  }),
  'report.export': (r) => ({
    text: `파일 ${r.artifact_ids.length}개 생성`,
    link: { label: '리포트 보기', to: '/reports' },
  }),
  'backup.run': (r) => ({ text: `백업 생성(#${r.artifact_id})` }),
  'notify.test': (r) => ({ text: `알림을 큐에 넣었습니다(#${r.notification_id})` }),
}

/** 성공한 명령의 결과를 한 줄로. 자세한 내용은 링크한 화면이 보여 준다. */
export function summarizeResult<T extends CommandType>(type: T, result: CommandIO[T]['result']): ResultSummary {
  try {
    return SUMMARIES[type](result)
  } catch {
    // 결과 타입은 손으로 옮긴 것이다. 모양이 어긋났다고 대화상자가 `보내는 중`에 갇히면 안 된다.
    return { text: '결과를 읽지 못했습니다', attention: true }
  }
}

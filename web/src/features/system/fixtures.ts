/** 시스템 화면의 표본. 날짜는 2026-12-23(수)이고 종목과 호출 이름은 지어낸 것이다. */
import type { Schemas } from '../../lib/schema.ts'

const TRADE_DATE = '2026-12-23'

export function aHeartbeat(over: Partial<Schemas['HeartbeatOut']> = {}): Schemas['HeartbeatOut'] {
  return {
    process: 'trader',
    component: 'trader',
    instance_id: 'inst-01',
    status: 'ok',
    seq: 812,
    wall_at: '2026-12-23T00:10:01Z',
    clock_now: '2026-12-23T00:10:01Z',
    clock_kind: 'scaled',
    clock_speed: '60',
    started_at: '2026-12-22T23:20:00Z',
    age_s: 2,
    stale: false,
    detail: { version: '1.0.0', stage: 'running', trading_state: 'RUNNING', loop_lag_ms: 3 },
    ...over,
  }
}

/** 배속으로 돌고 있어 벽시계(`as_of`)와 업무 시계가 벌어져 있다. */
export const STATUS = {
  as_of: '2026-12-23T02:31:00Z',
  profile: 'sim-live',
  env: 'sim',
  trading_mode: 'live',
  build_id: 'test',
  account_masked: '****1234',
  clock: { now: '2026-12-23T00:10:03Z', kind: 'scaled', speed: '60' },
  trader: { status: 'ok', age_s: 2, detail: null },
  heartbeats: [
    aHeartbeat(),
    aHeartbeat({ component: 'broker', detail: { breaker: 'closed', calls_today: 412 } }),
    aHeartbeat({
      component: 'stream',
      status: 'degraded',
      age_s: 41,
      stale: true,
      detail: { state: 'RECONNECTING', attempt: 2 },
    }),
    aHeartbeat({ component: 'telegram', status: 'disabled', detail: {} }),
    aHeartbeat({ process: 'api', component: 'api', instance_id: 'inst-02', detail: { sse_connections: 3 } }),
  ],
  stream: {
    stream_epoch: 'epoch-01',
    last_event_id: 1041,
    connections: 3,
    max_connections: 8,
    published: 5120,
    dropped_lossy: 37,
    closed_too_slow: 1,
  },
  broker_limits: {
    v: 1,
    env: 'sim',
    limits: [{ api_id: 'sim-holdings', lane: 'account', base_interval_ms: 1100, interval_ms: 1375, hits: 2 }],
  },
  llm_breaker: { v: 1, model: 'rules', streak: 0, open_until: '', last_status: 'OK' },
  canary: null,
  open_confirmed: { trade_date: TRADE_DATE, at: '2026-12-23T00:00:01Z', evidence: 'tick' },
} satisfies Schemas['SystemStatusOut']

export const BACKUPS = {
  items: [
    {
      id: 31,
      kind: 'backup_ledger',
      rel_path: 'backups/ledger-20261222T200000Z.sqlite3',
      sha256: 'a3f1c2'.padEnd(64, '0'),
      size_bytes: 48_234_496,
      trade_date: '2026-12-22',
      created_at: '2026-12-22T11:00:00Z',
      created_by: 'scheduler',
      deleted_at: null,
      downloadable: false,
      meta: {},
    },
    {
      id: 30,
      kind: 'backup_checkpoints',
      rel_path: 'backups/checkpoints-20261222T200000Z.sqlite3',
      sha256: 'b7d209'.padEnd(64, '0'),
      size_bytes: 9_437_184,
      trade_date: '2026-12-22',
      created_at: '2026-12-22T11:00:04Z',
      created_by: 'scheduler',
      deleted_at: null,
      downloadable: false,
      meta: {},
    },
  ],
  next_cursor: null,
} satisfies Schemas['BackupList']

export function aJobRun(over: Partial<Schemas['JobRunOut']> = {}): Schemas['JobRunOut'] {
  return {
    job_id: 'pre_market',
    run_key: 'job:pre_market:2026-12-23:0830',
    trade_date: TRADE_DATE,
    trigger: 'schedule',
    scheduled_for: '2026-12-22T23:30:00Z',
    started_at: '2026-12-22T23:30:00Z',
    finished_at: '2026-12-22T23:30:42Z',
    status: 'ok',
    duration_ms: 42_100,
    skip_reason: null,
    error_type: null,
    error_message: null,
    detail: { candidates: 24 },
    ...over,
  }
}

const planRun = aJobRun({ job_id: 'plan_day', run_key: 'job:plan_day:2026-12-23:0600', duration_ms: 120 })
const noticeRun = aJobRun({
  job_id: 'morning_notice',
  run_key: 'job:morning_notice:2026-12-23:0750',
  status: 'error',
  error_type: 'timeout',
  error_message: '알림 채널이 응답하지 않았습니다',
  duration_ms: 30_000,
})
const openCheckRun = aJobRun({
  job_id: 'market_open_check',
  run_key: 'job:market_open_check:2026-12-23:0902',
  status: 'skipped',
  skip_reason: 'open_already_confirmed',
  duration_ms: null,
})

export const JOBS = {
  trade_date: TRADE_DATE,
  plan_published: true,
  items: [
    { job_id: 'plan_day', due: '2026-12-22T21:00:00Z', run_key: planRun.run_key, manual_allowed: true, run: planRun },
    {
      job_id: 'morning_notice',
      due: '2026-12-22T22:50:00Z',
      run_key: noticeRun.run_key,
      manual_allowed: false,
      run: noticeRun,
    },
    {
      job_id: 'pre_market',
      due: '2026-12-22T23:30:00Z',
      run_key: 'job:pre_market:2026-12-23:0830',
      manual_allowed: true,
      run: aJobRun(),
    },
    {
      job_id: 'market_open_check',
      due: '2026-12-23T00:02:00Z',
      run_key: openCheckRun.run_key,
      manual_allowed: false,
      run: openCheckRun,
    },
    {
      job_id: 'eod_report',
      due: '2026-12-23T07:00:00Z',
      run_key: 'job:eod_report:2026-12-23:1600',
      manual_allowed: true,
      run: null,
    },
  ],
} satisfies Schemas['JobsOut']

export const JOB_RUNS = {
  items: [openCheckRun, aJobRun(), noticeRun, planRun],
  next_cursor: null,
} satisfies Schemas['JobRunList']

export function aReconcileRun(over: Partial<Schemas['ReconcileRunOut']> = {}): Schemas['ReconcileRunOut'] {
  return {
    id: 210,
    scope: 'FULL',
    trigger: 'schedule',
    started_at: '2026-12-23T00:10:00Z',
    finished_at: '2026-12-23T00:10:03Z',
    outcome: 'CLEAN',
    calls: 4,
    diffs: 0,
    error: null,
    ...over,
  }
}

export const RECONCILE_RUNS = {
  items: [
    aReconcileRun({ id: 213, scope: 'ORDERS', trigger: 'event', outcome: null, finished_at: null, calls: 1 }),
    aReconcileRun({ id: 212, outcome: 'BLOCKING', diffs: 1 }),
    aReconcileRun({ id: 211, scope: 'POSITIONS', trigger: 'command', outcome: 'FAILED', error: '브로커 응답 시간 초과' }),
    aReconcileRun(),
  ],
  next_cursor: null,
} satisfies Schemas['ReconcileRunPage']

export function aDiff(over: Partial<Schemas['ReconcileDiffOut']> = {}): Schemas['ReconcileDiffOut'] {
  return {
    id: 9,
    reconcile_id: 212,
    code: 'POSITION_MISMATCH',
    severity: 'blocking',
    symbol: '005930',
    name: '가나전자',
    order_id: null,
    action: 'blocked',
    confirmed: 2,
    created_at: '2026-12-23T00:10:03Z',
    resolved_at: null,
    resolved_by: null,
    ledger_json: { qty: 10 },
    broker_json: { qty: 7 },
    ...over,
  }
}

export const DIFFS = {
  items: [
    aDiff(),
    aDiff({
      id: 8,
      code: 'FILL_GAP',
      severity: 'info',
      order_id: 17,
      action: 'healed',
      confirmed: 1,
      resolved_at: '2026-12-23T00:05:01Z',
      resolved_by: 'reconciler',
      ledger_json: { filled_qty: 3 },
      broker_json: { filled_qty: 5 },
    }),
  ],
  next_cursor: null,
} satisfies Schemas['ReconcileDiffPage']

export function aBrokerCall(over: Partial<Schemas['BrokerCallOut']> = {}): Schemas['BrokerCallOut'] {
  return {
    id: 4120,
    at: '2026-12-23T00:10:00.120000Z',
    api_id: 'sim-order-buy',
    lane: 'order',
    order_id: 17,
    action_id: 31,
    attempt: 1,
    delivery: 'RESPONDED',
    http_status: 200,
    broker_code: 'SIM-OK',
    error_kind: null,
    elapsed_ms: 84,
    request_json: null,
    response_text: null,
    ...over,
  }
}

export const BROKER_CALLS = {
  items: [
    aBrokerCall({
      id: 4122,
      api_id: 'sim-order-cancel',
      delivery: 'AMBIGUOUS',
      http_status: null,
      broker_code: null,
      error_kind: 'transport',
      elapsed_ms: 5_000,
    }),
    aBrokerCall({
      id: 4121,
      api_id: 'sim-holdings',
      lane: 'account',
      order_id: null,
      action_id: null,
      http_status: 429,
      broker_code: 'SIM-LIMIT',
      error_kind: 'rate_limited',
      elapsed_ms: 41,
    }),
    aBrokerCall(),
  ],
  next_cursor: null,
} satisfies Schemas['BrokerCallPage']

export const WIRE = {
  env: 'sim',
  switches: [
    {
      name: 'PRICE_ABS',
      description_ko: '시세의 가격에서 부호를 뗀다',
      type_text: 'bool',
      value: true,
      source: 'default',
      suggested_value: 'true',
    },
    {
      name: 'WS_FILL_QTY_SOURCE',
      description_ko: '체결 통보의 어느 수량을 믿는가',
      type_text: 'unit|cumulative',
      value: 'cumulative',
      source: 'env',
      suggested_value: 'unit',
    },
    {
      name: 'WS_MAX_SYMBOLS',
      description_ko: '한 연결에 등록할 수 있는 실시간 종목 수',
      type_text: 'int',
      value: 100,
      // 트레이더가 기록한 값이면 출처를 알 수 없다.
      source: null,
      suggested_value: null,
    },
  ],
  conformance: {
    env: 'sim',
    run: {
      id: 3,
      env: 'sim',
      artifact_id: 12,
      started_at: '2026-12-22T22:00:00Z',
      finished_at: '2026-12-22T22:01:10Z',
      passed: 1,
      failed: 1,
      skipped: 1,
    },
    findings: [
      { probe_id: 'P01', passed: true, detail: '토큰 발급 정상', suggested_switch: null, suggested_value: null },
      {
        probe_id: 'P07',
        passed: false,
        detail: '체결 통보의 수량이 이번 체결분입니다',
        suggested_switch: 'WS_FILL_QTY_SOURCE',
        suggested_value: 'unit',
      },
      {
        probe_id: 'P11',
        passed: null,
        detail: '장이 닫혀 있어 확인하지 않았습니다',
        suggested_switch: null,
        suggested_value: null,
      },
    ],
  },
} satisfies Schemas['WireAssumptionsOut']

export const FEES = {
  env: 'sim',
  fees: [
    {
      env: 'sim',
      instrument_class: 'STOCK',
      side: null,
      rate: '0.0035',
      round_unit: 10,
      rounding: 'floor',
      min_fee_krw: 0,
      effective_from: '2026-01-01',
      effective_to: null,
      source: 'seed',
      confidence: 'recall',
    },
    {
      env: 'sim',
      instrument_class: 'ETF',
      side: 'SELL',
      rate: '0.0000036396',
      round_unit: 1,
      rounding: 'floor',
      min_fee_krw: 0,
      effective_from: '2026-01-01',
      effective_to: null,
      source: 'calibrated',
      confidence: 'measured',
    },
  ],
  taxes: [
    {
      env: 'sim',
      instrument_class: 'STOCK',
      market: 'KOSPI',
      rate: '0.0020',
      round_unit: 1,
      effective_from: '2026-01-01',
      effective_to: '2026-12-31',
      source: 'operator',
      confidence: 'verified',
    },
    {
      env: 'sim',
      instrument_class: 'STOCK',
      market: 'KOSDAQ',
      rate: '0.0018',
      round_unit: 1,
      effective_from: '2025-01-01',
      effective_to: '2025-12-31',
      source: 'seed',
      confidence: 'expired',
    },
  ],
} satisfies Schemas['FeeScheduleOut']

export function aDay(date: string, over: Partial<Schemas['MarketDayOut']> = {}): Schemas['MarketDayOut'] {
  return { date, is_open: true, kind: 'normal', open_time: '09:00', close_time: '15:30', note: null, ...over }
}

const closed = { is_open: false, open_time: null, close_time: null } as const

export const CALENDAR = {
  year: 2026,
  status: { year: 2026, status: 'final', source: '한국거래소 공지', verified_on: '2025-12-18' },
  years: [
    { year: 2026, status: 'final', source: '한국거래소 공지', verified_on: '2025-12-18' },
    { year: 2027, status: 'projected', source: '공휴일 규칙으로 계산', verified_on: null },
  ],
  items: [
    aDay('2026-01-01', { ...closed, kind: 'holiday', note: '신정' }),
    aDay('2026-01-02', { kind: 'late_open', open_time: '10:00', note: '새해 첫 거래일' }),
    aDay('2026-12-23'),
    aDay('2026-12-24'),
    aDay('2026-12-25', { ...closed, kind: 'holiday', note: '성탄절' }),
    aDay('2026-12-26', { ...closed, kind: 'weekend' }),
    aDay('2026-12-31', { ...closed, kind: 'year_end_closed', note: '연말 휴장' }),
  ],
} satisfies Schemas['CalendarOut']

export function aConfigItem(over: Partial<Schemas['ConfigItemOut']> = {}): Schemas['ConfigItemOut'] {
  return {
    name: 'RISK_MAX_POSITIONS',
    section: 'risk',
    section_title_ko: '리스크',
    description_ko: '동시에 들고 있을 수 있는 종목 수',
    type_text: 'int',
    value: 5,
    default_text: '5',
    source: 'default',
    runtime: false,
    secret: false,
    ...over,
  }
}

export const CONFIG = {
  api: [
    aConfigItem({
      name: 'API_PORT',
      section: 'api',
      section_title_ko: '대시보드 API',
      description_ko: 'API가 듣는 포트',
      value: 8000,
      default_text: '8000',
    }),
    aConfigItem({
      name: 'DASHBOARD_SESSION_SECRET',
      section: 'api',
      section_title_ko: '대시보드 API',
      description_ko: '세션 쿠키의 서명 키',
      type_text: 'secret',
      value: '***',
      default_text: '(없음)',
      source: 'env',
      secret: true,
    }),
  ],
  trader: [
    aConfigItem(),
    aConfigItem({
      name: 'DAILY_LOSS_LIMIT_PCT',
      description_ko: '하루에 잃을 수 있는 최대 비율(%)',
      type_text: 'Decimal',
      value: '2.0',
      default_text: '3.0',
      source: 'runtime',
      runtime: true,
    }),
    aConfigItem({
      name: 'LLM_MODE',
      section: 'llm',
      section_title_ko: 'LLM',
      description_ko: '판단을 어떻게 만드는가',
      type_text: "'off' | 'rules' | 'llm'",
      value: 'rules',
      default_text: 'llm',
      source: 'env',
    }),
  ],
  trader_instance_id: 'inst-01',
  trader_written_at: '2026-12-22T23:20:05Z',
} satisfies Schemas['SystemConfigOut']

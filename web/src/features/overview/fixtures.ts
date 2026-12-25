/** 이 화면의 시험 표본. 2026-12-23 10:24, 오전에 한 종목을 사고 다른 종목을 판 뒤의 모습이다. 종목은 가짜다. */
import type { Schemas } from '../../lib/schema.ts'
import { type IsoDate, isoOf, parseInstant } from '../../lib/time.ts'

export const TRADE_DATE = '2026-12-23'
export const RUN_ID = 'run:2026-12-23:cycle:1020'

/** KST 'HH:MM'을 서버가 주는 꼴(UTC)의 순간으로. */
export const at = (kst: string, date: IsoDate = TRADE_DATE) => isoOf(parseInstant(`${date}T${kst}:00+09:00`))

/** 칸이 서로 바뀌면 드러나게 값을 모두 다르게 둔다. */
export function sampleCounts(over: Partial<Schemas['DayCountersOut']> = {}): Schemas['DayCountersOut'] {
  return {
    runs_today: 8,
    entries_today: 1,
    entry_orders_today: 6,
    fills_today: 5,
    open_positions: 3,
    open_intents: 4,
    live_orders: 2,
    needs_operator_orders: 0,
    pending_approvals: 0,
    active_blocks: 0,
    blocking_diffs: 0,
    ...over,
  }
}

export function sampleAccount(over: Partial<Schemas['AccountBriefOut']> = {}): Schemas['AccountBriefOut'] {
  return {
    snapshot_id: 412,
    broker_as_of: at('10:20'),
    complete: true,
    equity_krw: 10_121_500,
    deposit_krw: 8_412_300,
    d2_estimated_krw: 8_405_900,
    orderable_krw: 8_398_000,
    orderable_cash_only_krw: 8_390_000,
    unsettled_debt_krw: 0,
    n_holdings: 3,
    ...over,
  }
}

export function samplePoint(kst: string, equity_krw: number, date: IsoDate = TRADE_DATE): Schemas['EquityPointOut'] {
  return {
    at: at(kst, date),
    t: parseInstant(at(kst, date)) / 1000,
    trade_date: date,
    equity_krw,
    cash_krw: 8_405_900,
    exposure_krw: equity_krw - 8_405_900,
    realized_today_krw: 42_300,
    unrealized_krw: equity_krw - 10_042_300,
  }
}

export function sampleReconcile(over: Partial<Schemas['ReconcileRunOut']> = {}): Schemas['ReconcileRunOut'] {
  return {
    id: 87,
    scope: 'FULL',
    trigger: 'schedule',
    outcome: 'CLEAN',
    calls: 3,
    diffs: 0,
    error: null,
    started_at: '2026-12-23T01:19:58Z',
    finished_at: '2026-12-23T01:20:03Z',
    ...over,
  }
}

export function sampleOverview(over: Partial<Schemas['OverviewOut']> = {}): Schemas['OverviewOut'] {
  return {
    as_of: '2026-12-23T01:24:05Z',
    trade_date: TRADE_DATE,
    phase: 'CONTINUOUS',
    trading: { state: 'RUNNING', reasons: [], version: 3, changed_at: at('09:01') },
    trader: { status: 'ok', age_s: 1, detail: null },
    account: sampleAccount(),
    equity: samplePoint('10:20', 10_123_000),
    day_start_equity_krw: 10_000_000,
    day_pnl_krw: 123_000,
    day_pnl_pct: '1.2300',
    counts: sampleCounts(),
    last_run: null,
    last_reconcile: sampleReconcile(),
    llm_spend_usd_micros: 421_300,
    ...over,
  }
}

/** 장 시작부터 지금까지의 자산. */
export function sampleEquity(): Schemas['EquityPointList'] {
  return {
    items: [
      samplePoint('09:00', 10_000_000),
      samplePoint('09:20', 9_978_000),
      samplePoint('09:40', 10_031_000),
      samplePoint('10:00', 10_084_000),
      samplePoint('10:20', 10_123_000),
    ],
    next_cursor: null,
  }
}

function day(trade_date: string, start: number, end: number): Schemas['DailySummaryOut'] {
  return {
    trade_date,
    start_equity_krw: start,
    end_equity_krw: end,
    // 손익은 두 자산의 차이로 그려야 한다. 실현 손익은 일부러 다른 값이다.
    realized_pnl_krw: 1_000,
    unrealized_pnl_krw: 0,
    return_pct: '0.5000',
    fees_krw: 1_200,
    taxes_krw: 900,
    turnover_krw: 3_400_000,
    max_drawdown_pct: '0.4000',
    n_cycles: 35,
    n_entries: 1,
    n_exits: 1,
    n_round_trips: 1,
    n_wins: 1,
    n_losses: 0,
    n_llm_calls: 30,
    llm_cost_usd_micros: 1_900_000,
  }
}

export function samplePerformance(): Schemas['DailySummaryList'] {
  return {
    items: [
      day('2026-12-18', 9_930_000, 9_980_000),
      day('2026-12-21', 9_980_000, 9_950_000),
      day('2026-12-22', 9_950_000, 10_000_000),
    ],
    next_cursor: null,
  }
}

export function sampleRun(over: Partial<Schemas['RunOut']> = {}): Schemas['RunOut'] {
  return {
    run_id: RUN_ID,
    kind: 'cycle',
    slot: '1020',
    trade_date: TRADE_DATE,
    status: 'DONE',
    outcome: 'ACTED',
    skip_reason: null,
    decision_id: `dec:${RUN_ID}`,
    decision_status: 'OK',
    fallback_reason: null,
    market_view: 'neutral',
    summary_ko: '거래량이 붙은 한 종목에 진입하고 나머지는 관망한다.',
    model_name: 'claude-test',
    snapshot_id: `snap:${RUN_ID}`,
    n_items: 5,
    n_entry_items: 1,
    n_intents: 1,
    errors: [],
    timings: { pre: 420, decide: 11_840, total: 13_260 },
    started_at: at('10:20'),
    finished_at: '2026-12-23T01:20:13Z',
    ...over,
  }
}

/** 최신 먼저 여섯 건. 화면은 다섯 건만 보이므로 어제의 마지막 실행은 나오지 않는다. */
export function sampleRuns(): Schemas['RunPage'] {
  return {
    items: [
      sampleRun(),
      sampleRun({
        run_id: 'run:2026-12-23:cycle:1010',
        slot: '1010',
        outcome: 'NO_ACTION',
        summary_ko: '보유 3종목을 유지하고 새로 들어가지 않는다.',
        n_intents: 0,
        started_at: at('10:10'),
      }),
      sampleRun({
        run_id: 'run:2026-12-23:cycle:1000',
        slot: '1000',
        outcome: 'LLM_HOLD',
        decision_status: 'HOLD_FALLBACK',
        fallback_reason: 'TIMEOUT',
        summary_ko: '모델 판단을 쓰지 못해 이번 사이클은 유지한다(TIMEOUT).',
        n_intents: 0,
        started_at: at('10:00'),
      }),
      sampleRun({
        run_id: 'run:2026-12-23:cycle:0950',
        slot: '0950',
        status: 'SKIPPED',
        outcome: 'SKIPPED',
        skip_reason: 'market_data_stale',
        decision_id: null,
        decision_status: null,
        summary_ko: null,
        n_intents: 0,
        started_at: at('09:50'),
      }),
      sampleRun({
        run_id: 'run:2026-12-22:cycle:1450',
        slot: '1450',
        trade_date: '2026-12-22',
        outcome: 'NO_ACTION',
        summary_ko: '마감이 가까워 새로 들어가지 않는다.',
        n_intents: 0,
        started_at: at('14:50', '2026-12-22'),
      }),
      sampleRun({ run_id: 'run:2026-12-22:cycle:1440', slot: '1440', summary_ko: '여섯 번째 실행' }),
    ],
    next_cursor: '901',
  }
}

export function sampleFill(over: Partial<Schemas['FillOut']> = {}): Schemas['FillOut'] {
  return {
    id: 31,
    order_id: 17,
    intent_id: `int:${RUN_ID}:E:C01`,
    symbol: '005930',
    name: '가나전자',
    side: 'BUY',
    purpose: 'ENTRY',
    kind: 'EXEC',
    source: 'ws',
    qty: 10,
    price: 71_200,
    price_estimated: false,
    amount_krw: 712_000,
    cum_qty_after: 10,
    fee_krw: 107,
    tax_krw: 0,
    fee_tax_source: 'estimated',
    realized_pnl_krw: null,
    broker_exec_no: '000031',
    executed_at: at('10:21'),
    recorded_at: at('10:21'),
    ...over,
  }
}

export function sampleFills(): Schemas['FillPage'] {
  return {
    items: [
      sampleFill(),
      sampleFill({
        id: 30,
        order_id: 16,
        symbol: '000660',
        name: '다라반도체',
        side: 'SELL',
        purpose: 'EXIT_PROTECTIVE',
        qty: 3,
        price: 214_500,
        price_estimated: true,
        amount_krw: 643_500,
        realized_pnl_krw: 42_300,
        executed_at: at('09:47'),
      }),
    ],
    next_cursor: null,
  }
}

function jobRun(over: Partial<Schemas['JobRunOut']>): Schemas['JobRunOut'] {
  return {
    run_key: 'intraday_cycle:2026-12-23:0910',
    job_id: 'intraday_cycle',
    trade_date: TRADE_DATE,
    trigger: 'schedule',
    status: 'ok',
    scheduled_for: at('09:10'),
    started_at: at('09:10'),
    finished_at: at('09:11'),
    duration_ms: 13_400,
    skip_reason: null,
    error_type: null,
    error_message: null,
    detail: {},
    ...over,
  }
}

/** 일정의 한 칸. `status`가 null이면 아직 돌지 않았다. */
export function sampleJob(
  job_id: Schemas['JobId'],
  kst: string | null,
  status: Schemas['JobRunStatus'] | null,
  run: Partial<Schemas['JobRunOut']> = {},
): Schemas['JobOut'] {
  const due = kst === null ? null : at(kst)
  const run_key = `${job_id}:${TRADE_DATE}:${kst ?? 'extra'}`
  return {
    job_id,
    due,
    run_key,
    manual_allowed: false,
    run:
      status === null
        ? null
        : jobRun({ job_id, run_key, status, ...(due === null ? {} : { scheduled_for: due, started_at: due }), ...run }),
  }
}

/** 10:24의 일정. 장중 판단은 10분마다이고 10:00 칸이 오류로 끝났다. */
export function sampleJobs(): Schemas['JobsOut'] {
  return {
    trade_date: TRADE_DATE,
    plan_published: true,
    items: [
      sampleJob('pre_market', '08:30', 'ok'),
      sampleJob('intraday_cycle', '09:50', 'ok'),
      sampleJob('intraday_cycle', '10:00', 'error'),
      sampleJob('intraday_cycle', '10:10', 'ok'),
      sampleJob('intraday_cycle', '10:20', 'ok'),
      sampleJob('intraday_cycle', '10:30', null),
      sampleJob('intraday_cycle', '10:40', null),
      sampleJob('close', '15:35', null),
    ],
  }
}

export function sampleUsageRow(over: Partial<Schemas['LlmUsageRowOut']> = {}): Schemas['LlmUsageRowOut'] {
  return {
    trade_date: TRADE_DATE,
    provider: 'anthropic',
    model: 'claude-test',
    n_calls: 9,
    n_failed: 1,
    input_tokens: 182_400,
    output_tokens: 12_300,
    cache_read_tokens: 96_000,
    cache_write_tokens: 8_000,
    cost_usd_micros: 421_300,
    ...over,
  }
}

export function sampleUsage(over: Partial<Schemas['LlmUsageOut']> = {}): Schemas['LlmUsageOut'] {
  return {
    trade_date: TRADE_DATE,
    spend_today_usd_micros: 421_300,
    daily_budget_usd: '5.00',
    items: [sampleUsageRow(), sampleUsageRow({ trade_date: '2026-12-22', model: 'claude-yesterday', n_calls: 35 })],
    breaker: { v: 1, model: 'anthropic:claude-test', streak: 0, open_until: '', last_status: 'OK' },
    ...over,
  }
}

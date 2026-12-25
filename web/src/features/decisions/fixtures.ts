/** 이 화면의 시험 표본. 2026-12-23 09:10의 한 실행을 판단부터 체결까지 이어지게 적었다. 종목은 가짜다. */
import type { Schemas } from '../../lib/schema.ts'

type Item = Schemas['DecisionItemOut']
type Intent = Schemas['IntentOut']

const DATE = '2026-12-23'
export const RUN_ID = 'run:2026-12-23:cycle:0910'
const DECISION_ID = `dec:${RUN_ID}`
const SNAPSHOT_ID = `snap:${RUN_ID}`

const run = {
  run_id: RUN_ID,
  kind: 'cycle',
  slot: '0910',
  trade_date: DATE,
  status: 'DONE',
  outcome: 'ACTED',
  skip_reason: null,
  snapshot_id: SNAPSHOT_ID,
  decision_id: DECISION_ID,
  decision_status: 'OK',
  fallback_reason: null,
  market_view: 'risk_on',
  summary_ko: '거래량을 동반해 돌파한 한 종목에 진입하고, 목표에 가까워진 보유 종목은 손절을 올려 이익을 지킨다.',
  model_name: 'claude-opus-5-5',
  n_items: 6,
  n_entry_items: 2,
  n_intents: 2,
  errors: [],
  // 원장은 JSON의 키를 이름순으로 저장한다. 도는 순서가 아니다.
  timings: { decide: 11_840, pre: 420, total: 13_260 },
  started_at: '2026-12-23T00:10:00Z',
  finished_at: '2026-12-23T00:10:13.260000Z',
} satisfies Schemas['RunOut']

export function sampleRun(over: Partial<Schemas['RunOut']> = {}): Schemas['RunOut'] {
  return { ...run, ...over }
}

/** 판단까지 가지 못한 실행. */
export function skippedRun(over: Partial<Schemas['RunOut']> = {}): Schemas['RunOut'] {
  return sampleRun({
    run_id: 'run:2026-12-23:cycle:0900',
    slot: '0900',
    status: 'SKIPPED',
    outcome: 'SKIPPED',
    skip_reason: 'market_data_stale',
    snapshot_id: null,
    decision_id: null,
    decision_status: null,
    market_view: null,
    summary_ko: null,
    model_name: null,
    n_items: 0,
    n_entry_items: 0,
    n_intents: 0,
    timings: { total: 35 },
    started_at: '2026-12-23T00:00:00Z',
    finished_at: '2026-12-23T00:00:00.035000Z',
    ...over,
  })
}

/** 모델을 쓰지 못해 보류로 대신한 실행. */
export function fallbackRun(over: Partial<Schemas['RunOut']> = {}): Schemas['RunOut'] {
  return sampleRun({
    run_id: 'run:2026-12-23:cycle:0920',
    slot: '0920',
    outcome: 'LLM_HOLD',
    decision_status: 'HOLD_FALLBACK',
    fallback_reason: 'TIMEOUT',
    market_view: null,
    summary_ko: '모델 판단을 쓰지 못해 이번 사이클은 유지한다(TIMEOUT).',
    n_items: 3,
    n_entry_items: 0,
    n_intents: 0,
    started_at: '2026-12-23T00:20:00Z',
    finished_at: '2026-12-23T00:21:31Z',
    ...over,
  })
}

const decision = {
  decision_id: DECISION_ID,
  run_id: RUN_ID,
  snapshot_id: SNAPSHOT_ID,
  status: 'OK',
  fallback_reason: null,
  model_name: run.model_name,
  market_view: 'risk_on',
  data_quality: 'ok',
  summary_ko: run.summary_ko,
  no_entry_reason_ko: null,
  valid_until: '2026-12-23T00:14:00Z',
  created_at: '2026-12-23T00:10:12.260000Z',
} satisfies Schemas['DecisionOut']

export function sampleDecision(over: Partial<Schemas['DecisionOut']> = {}): Schemas['DecisionOut'] {
  return { ...decision, ...over }
}

function item(kind: Schemas['DecisionItemKind'], slot: string, over: Partial<Item>): Item {
  return {
    item_id: `${DECISION_ID}:${kind}:${slot}`,
    decision_id: DECISION_ID,
    kind,
    slot,
    symbol: '990000',
    name: null,
    action: 'HOLD',
    result: 'ACCEPTED',
    reject_reason: null,
    conviction: null,
    size_bucket: null,
    entry_style: null,
    stop_loss_pct: null,
    take_profit_pct: null,
    expected_move_pct: null,
    new_stop_loss_pct: null,
    max_hold_days: null,
    text_ko: null,
    invalidation_ko: null,
    evidence: [],
    ref_price: null,
    raw: null,
    intent_id: null,
    outcomes: [],
    ...over,
  }
}

/** 장이 끝나면 붙는 라벨. 기준가가 있으면 보류하거나 버린 항목에도 붙는다. 왕복 비용은 0.26%로 친다. */
export function outcomes(
  of: { item_id: string; ref_price: number | null },
  prices: Partial<Record<Schemas['OutcomeHorizon'], number>>,
): Schemas['OutcomeLabelOut'][] {
  const ref_price = of.ref_price ?? 0
  return (Object.entries(prices) as [Schemas['OutcomeHorizon'], number][]).map(([horizon, price]) => {
    const ret = (price / ref_price - 1) * 100
    return {
      item_id: of.item_id,
      horizon,
      ref_price,
      price,
      ret_pct: ret.toFixed(4),
      net_ret_pct: (ret - 0.26).toFixed(4),
      labelled_at: '2026-12-23T07:10:00Z',
    }
  })
}

const labelled = (of: Item, at15m: number, at60m: number, close: number): Item => ({
  ...of,
  outcomes: outcomes(of, { '15m': at15m, '60m': at60m, close }),
})

/** 채택된 진입과 기각된 진입, 유지·손절 조임·청산·암묵 보류를 하나씩 담는다. */
export const ITEMS: readonly Item[] = [
  labelled(
    item('E', 'C01', {
      symbol: '005930',
      name: '가나전자',
      action: 'ENTER',
      conviction: 'high',
      size_bucket: 'half',
      entry_style: 'marketable_limit',
      stop_loss_pct: '2.0000',
      take_profit_pct: '4.5000',
      expected_move_pct: '3.2000',
      max_hold_days: 3,
      text_ko:
        '20일 고점을 평소의 2.4배 거래량으로 돌파했다. 호가 잔량도 매수 쪽이 두꺼워 추세가 이어질 가능성이 높다고 본다.',
      invalidation_ko: '돌파한 70,900원 아래로 다시 내려오면 무효다.',
      evidence: ['breakout', 'volume', 'orderbook'],
      ref_price: 71_200,
      raw: { slot: 'C01', conviction: 'high' },
      intent_id: `int:${RUN_ID}:E:C01`,
    }),
    71_700,
    72_300,
    71_100,
  ),
  labelled(
    item('E', 'C04', {
      symbol: '990104',
      name: '다라화학',
      action: 'ENTER',
      result: 'REJECTED',
      reject_reason: 'V7 over_cycle_limit',
      conviction: 'medium',
      size_bucket: 'quarter',
      entry_style: 'passive_limit',
      stop_loss_pct: '1.8000',
      take_profit_pct: '3.6000',
      expected_move_pct: '2.4000',
      max_hold_days: 2,
      text_ko: '눌림 뒤 거래량이 다시 붙고 있어 분할 진입 후보로 본다.',
      invalidation_ko: '전일 저가를 밑돌면 무효다.',
      evidence: ['pullback', 'volume'],
      ref_price: 48_350,
    }),
    48_700,
    49_050,
    47_600,
  ),
  labelled(
    item('H', 'H01', {
      symbol: '990201',
      name: '마바중공업',
      text_ko: '추세가 살아 있고 손절까지 여유가 있어 그대로 둔다.',
      evidence: ['trend'],
      ref_price: 132_500,
    }),
    132_900,
    133_500,
    134_100,
  ),
  labelled(
    item('H', 'H02', {
      symbol: '990202',
      name: '사아바이오',
      action: 'TIGHTEN_STOP',
      result: 'CLAMPED',
      new_stop_loss_pct: '1.5000',
      text_ko: '목표가에 가까워져 손절을 올려 이익을 지킨다.',
      evidence: ['target_near', 'momentum'],
      ref_price: 88_900,
    }),
    89_300,
    88_400,
    89_600,
  ),
  labelled(
    item('H', 'H03', {
      symbol: '990203',
      name: '자차금융',
      action: 'EXIT',
      text_ko: '시장보다 약하고 손절가에 가까워 먼저 정리한다.',
      evidence: ['stop_near', 'regime'],
      ref_price: 21_450,
      intent_id: `int:${RUN_ID}:H:H03`,
    }),
    21_300,
    21_150,
    20_900,
  ),
  labelled(
    item('H', 'H04', {
      symbol: '990204',
      name: '카타소재',
      result: 'IMPLICIT',
      text_ko: '모델이 언급하지 않아 유지한다.',
      ref_price: 15_020,
    }),
    15_050,
    15_030,
    15_090,
  ),
]

const entryIntent = {
  intent_id: `int:${RUN_ID}:E:C01`,
  run_id: RUN_ID,
  decision_item_id: `${DECISION_ID}:E:C01`,
  position_id: 'pos:005930:1',
  trade_date: DATE,
  symbol: '005930',
  name: '가나전자',
  side: 'BUY',
  source: 'AGENT',
  purpose: 'ENTRY',
  state: 'DONE',
  state_reason: 'chain_finished',
  result: 'FILLED',
  qty: 10,
  requested_qty: null,
  filled_qty: 10,
  filled_amount_krw: 712_000,
  reserved_qty: 0,
  reserved_cash_krw: 0,
  ref_price: 71_200,
  price_style: 'MARKETABLE_LIMIT',
  price_policy: null,
  stop_loss_pct: '2.0000',
  take_profit_pct: '4.5000',
  max_hold_days: 3,
  expected_move_pct: '3.2000',
  conviction: 'high',
  size_bucket: 'half',
  rationale_ko: '20일 고점을 평소의 2.4배 거래량으로 돌파했다.',
  requires_approval: false,
  needs_operator: false,
  n_orders: 1,
  last_order_id: 17,
  last_order_state: 'FILLED',
  valid_until: '2026-12-23T00:14:00Z',
  created_at: '2026-12-23T00:10:12.400000Z',
  updated_at: '2026-12-23T00:10:13Z',
} satisfies Intent

export const INTENTS: readonly Intent[] = [
  entryIntent,
  {
    ...entryIntent,
    intent_id: `int:${RUN_ID}:H:H03`,
    decision_item_id: `${DECISION_ID}:H:H03`,
    position_id: 'pos:990203:1',
    symbol: '990203',
    name: '자차금융',
    side: 'SELL',
    purpose: 'EXIT_DISCRETIONARY',
    state: 'RISK_REJECTED',
    state_reason: 'S04',
    result: null,
    qty: 0,
    filled_qty: 0,
    filled_amount_krw: 0,
    ref_price: 21_450,
    price_style: 'EXIT_NORMAL',
    n_orders: 0,
    last_order_id: null,
    last_order_state: null,
  },
]

const call = {
  id: 42,
  run_id: RUN_ID,
  provider: 'anthropic',
  model: 'claude-opus-5-5',
  model_served: 'claude-opus-5-5',
  status: 'OK',
  stop_reason: 'end_turn',
  attempt: 2,
  input_tokens: 1_312,
  output_tokens: 2_105,
  cache_read_tokens: 2_240,
  cache_write_tokens: 0,
  cost_usd_micros: 61_350,
  latency_ms: 9_720,
  started_at: '2026-12-23T00:10:02.500000Z',
  finished_at: '2026-12-23T00:10:12.220000Z',
  http_status: 200,
  request_id: 'req_01sample',
  error_code: null,
  error_text: null,
  prompt_version: 'p1:2026-12-23',
  schema_version: 'd1',
  request_hash: '9f2c4d7a1b3e5f60718293a4b5c6d7e8f9012a3b4c5d6e7f8091a2b3c4d5e6f7',
} satisfies Schemas['LlmCallBriefOut']

/** 첫 시도가 호출 한도에 걸려 한 번 더 부른 경우. */
export const LLM_CALLS: readonly Schemas['LlmCallBriefOut'][] = [
  {
    ...call,
    id: 41,
    attempt: 1,
    model_served: null,
    status: 'RATE_LIMITED',
    stop_reason: null,
    input_tokens: 0,
    output_tokens: 0,
    cache_read_tokens: 0,
    cost_usd_micros: 0,
    latency_ms: 830,
    started_at: '2026-12-23T00:10:00.600000Z',
    finished_at: '2026-12-23T00:10:01.430000Z',
    http_status: 429,
    request_id: 'req_00sample',
    error_code: 'rate_limit_error',
    error_text: '분당 요청 한도를 넘었습니다',
  },
  call,
]

const RESPONSE = {
  snapshot_id: 'S-0910-7Q2F',
  market_view: 'risk_on',
  data_quality: 'ok',
  summary_ko: run.summary_ko,
  entries: [{ slot: 'C01', conviction: 'high', size_bucket: 'half', stop_loss_pct: 2, take_profit_pct: 4.5 }],
  holdings: [{ slot: 'H02', action: 'TIGHTEN_STOP', new_stop_loss_pct: 1.5 }],
}

const RENDERED = [
  'SNAPSHOT S-0910-7Q2F | 2026-12-23 09:10:00 KST | phase=CONTINUOUS kind=cycle | cont_end_in=370m',
  'ACCOUNT equity=10003000 cash=6120000 exposure=38.82% day_pnl=+0.03% entries=0/3 ENTRY_SLOTS_LEFT=1 positions=4/5 loss_headroom=1.97%',
  'MARKET regime=up | since_open=10m | KOSPI_proxy chg=+0.62% | KOSDAQ_proxy chg=+0.88% | breadth=64.10%',
  'COST buy_fee=0.015% sell_fee=0.015% sell_tax=0.150% slippage=3bps typical_round_trip=0.26%',
  'HOLDINGS (4)',
  'slot|name|qty|sellable|avg|last|pnl%|held|stop(dist%)|tp(dist%)|hiwater%|chg%|r15|r60|vwap%|rvol|rsi5|rsiD|atr%|trend|days_left|exit_ok|thesis|invalidation',
  'H01|마바중공업|6|6|129800|132500|+2.08|1d30m|127200(4.00)|138800(4.75)|+2.62|+0.91|+0.34|+0.91|+0.41|1.32|58|61|2.10|up|2|Y|추세 지속|전일 저가 이탈',
  'H02|사아바이오|9|9|84700|88900|+4.96|2d30m|83000(6.64)|89400(0.56)|+5.31|+1.72|+0.68|+1.72|+0.77|1.88|66|64|2.74|up|1|Y|목표 근접|손절가 이탈',
  'H03|자차금융|25|25|21900|21450|-2.05|1d30m|21350(0.47)|23000(7.23)|+0.68|-1.38|-0.70|-1.38|-0.92|0.81|34|41|1.95|down|2|Y|반등 기대|손절가 이탈',
  'H04|카타소재|40|40|14980|15020|+0.27|0d10m|14680(2.26)|15600(3.86)|+0.60|+0.20|+0.07|+0.20|+0.05|1.04|51|52|1.66|flat|3|N|박스권 하단|박스 이탈',
  'CANDIDATES (2)',
  'slot|name|mkt|last|chg%|open%|gap%|r5|r15|r60|vwap%|rvol|vburst|rsiD|rsi5|atr%|trend|brk20%|mom20%|obi|sprd|toUL%|cost%|trig|score|seen',
  'C01|가나전자|KOSPI|71200|+1.86|+1.13|+0.72|+0.56|+1.13|+1.13|+0.84|2.41|3.05|63|69|2.02|up|+0.42|+6.80|+0.31|1t/14.0bp|27.60|0.29|brk+mom|2.91|0',
  'C04|다라화학|KOSDAQ|48350|+0.94|+0.52|+0.42|+0.21|+0.52|+0.52|+0.37|1.62|1.74|57|60|2.35|up|-1.12|+4.10|+0.12|1t/10.3bp|28.80|0.25|pull|2.14|1',
  'PENDING (0)',
  'CLOSED (0)',
  'RECENT (0)',
  'TASK Decide for snapshot S-0910-7Q2F. HOLD and no entry are the defaults.',
].join('\n')

export const LLM_CALL_FULL = {
  ...call,
  prompt_sha256: '3d5f7a9c1e2b4d6f8091a2b3c4d5e6f7081920a1b2c3d4e5f60718293a4b5c6d',
  prompt_text: 'You are the decision step of an automated intraday agent for the KRX.\n## 1. What you receive\nOne snapshot per cycle.',
  user_text: RENDERED,
  response_text: JSON.stringify(RESPONSE),
} satisfies Schemas['LlmCallOut']

export const SNAPSHOT = {
  snapshot_id: SNAPSHOT_ID,
  run_id: RUN_ID,
  token: 'S-0910-7Q2F',
  as_of: '2026-12-23T00:10:00.420000Z',
  feature_version: 'f1',
  context: { entries_allowed: true, account: { equity_krw: 10_003_000, entry_slots_left: 1 } },
  rendered_text: RENDERED,
  token_estimate: 1_284,
} satisfies Schemas['SnapshotOut']

/** 판단부터 체결까지 다 채워진 실행. */
export function sampleDetail(over: Partial<Schemas['RunDetailOut']> = {}): Schemas['RunDetailOut'] {
  return {
    run: sampleRun(),
    decision: sampleDecision(),
    items: [...ITEMS],
    intents: [...INTENTS],
    llm_calls: [...LLM_CALLS],
    approvals_pending: 0,
    ...over,
  }
}

/** 판단 전에 끝났거나 아직 판단하는 중인 실행. */
export function undecidedDetail(of: Schemas['RunOut']): Schemas['RunDetailOut'] {
  return { run: of, decision: null, items: [], intents: [], llm_calls: [], approvals_pending: 0 }
}

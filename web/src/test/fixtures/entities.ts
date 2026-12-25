/** 화면이 자주 쓰는 자원의 표본. 날짜는 2026-12-23, 종목은 가짜 값이다. 화면 전용 표본은 기능 폴더에 둔다. */
import type { Schemas } from '../../lib/schema.ts'

const TRADE_DATE = '2026-12-23'
const RUN_ID = 'run:2026-12-23:cycle:0910'
const INTENT_ID = 'int:run:2026-12-23:cycle:0910:E:C01'

export function aTickTrader(over: Partial<Schemas['TickTraderOut']> = {}): Schemas['TickTraderOut'] {
  return { status: 'ok', age_s: 2, detail: null, ...over }
}

export function aControlState(over: Partial<Schemas['ControlStateOut']> = {}): Schemas['ControlStateOut'] {
  return {
    state: 'RUNNING',
    reasons: [],
    version: 3,
    prev_state: 'PAUSED',
    changed_at: '2026-12-23T00:01:00Z',
    changed_by: 'dashboard:operator',
    permits_entries: true,
    permits_exits: true,
    permits_cancel: true,
    allowed_actions: ['kill', 'pause', 'flatten'],
    trader: aTickTrader(),
    profile: 'sim-live',
    ...over,
  }
}

export function anApproval(over: Partial<Schemas['ApprovalOut']> = {}): Schemas['ApprovalOut'] {
  return {
    approval_id: 'apr:01',
    approval_no: 12,
    intent_id: INTENT_ID,
    run_id: RUN_ID,
    status: 'pending',
    summary_ko: '가나전자 10주 매수',
    est_cost_krw: 715_000,
    requested_at: '2026-12-23T00:10:00Z',
    expires_at: '2026-12-23T00:15:00Z',
    remaining_s: 298,
    resolved_at: null,
    resolved_by: null,
    note: null,
    intent: {
      intent_id: INTENT_ID,
      run_id: RUN_ID,
      symbol: '005930',
      name: '가나전자',
      side: 'BUY',
      purpose: 'ENTRY',
      state: 'AWAITING_APPROVAL',
      qty: 10,
      requested_qty: 12,
      ref_price: 71_500,
      limit_price: 71_600,
      price_style: 'MARKETABLE_LIMIT',
      stop_loss_pct: '2.0000',
      take_profit_pct: '4.0000',
      rationale_ko: '거래량을 동반한 상승 추세가 이어져 분할 진입한다.',
    },
    ...over,
  }
}

export function aCommandOut(over: Partial<Schemas['CommandOut']> = {}): Schemas['CommandOut'] {
  return {
    command_id: 7,
    type: 'trading.pause',
    status: 'succeeded',
    result: {},
    error_code: null,
    error_message: null,
    created_at: '2026-12-23T00:10:01Z',
    finished_at: '2026-12-23T00:10:02Z',
    ...over,
  }
}

export function anEvent(over: Partial<Schemas['EventOut']> = {}): Schemas['EventOut'] {
  return {
    id: 1041,
    ts: '2026-12-23T00:10:00.120000Z',
    type: 'order.updated',
    topic: 'order',
    severity: 'info',
    subject: 'order:17',
    symbol: '005930',
    correlation: INTENT_ID,
    trade_date: TRADE_DATE,
    summary_ko: '주문 FILLED 체결 10/10',
    payload: { order_id: 17, state: 'FILLED', filled_qty: 10 },
    ...over,
  }
}

export function aQuoteOut(over: Partial<Schemas['QuoteOut']> = {}): Schemas['QuoteOut'] {
  return {
    symbol: '005930',
    name: '가나전자',
    last: 71_500,
    prev_close: 70_600,
    change_pct: '1.2748',
    bid1: null,
    ask1: null,
    volume: 1_234_567,
    turnover_krw: 88_271_540_500,
    source: 'ws',
    at: '2026-12-23T00:10:01.800000Z',
    received_at: '2026-12-23T00:10:01.850000Z',
    stale: false,
    ...over,
  }
}

export function anInstrument(over: Partial<Schemas['InstrumentOut']> = {}): Schemas['InstrumentOut'] {
  return {
    symbol: '005930',
    name: '가나전자',
    market: 'KOSPI',
    instrument_class: 'STOCK',
    tradable: true,
    flags: [],
    prev_close: 70_600,
    upper_limit: 91_700,
    lower_limit: 49_500,
    as_of: TRADE_DATE,
    ...over,
  }
}

export function aPosition(over: Partial<Schemas['PositionOut']> = {}): Schemas['PositionOut'] {
  return {
    position_id: 'pos:005930:1',
    symbol: '005930',
    name: '가나전자',
    origin: 'AGENT',
    qty: 10,
    avg_cost: '71200.0000',
    cost_basis_krw: 712_000,
    buy_fee_pool_krw: 107,
    last_price: 71_500,
    last_price_at: '2026-12-23T00:10:01.800000Z',
    quote_stale: false,
    eval_krw: 715_000,
    unrealized_pnl_krw: 3_000,
    unrealized_pnl_pct: '0.4213',
    realized_pnl_today_krw: 0,
    realized_trade_date: null,
    broker_qty: 10,
    broker_sellable_qty: 10,
    broker_seen_at: '2026-12-23T00:10:00Z',
    live_order_id: null,
    plan: {
      position_id: 'pos:005930:1',
      symbol: '005930',
      state: 'ACTIVE',
      origin: 'decision',
      plan_version: 1,
      stop_kind: 'initial',
      stop_price: 69_800,
      tp_price: 74_000,
      time_stop_date: '2026-12-28',
      high_water: 71_800,
      entry_cost_pct: '0.0150',
      thesis_ko: '거래량을 동반한 추세 지속',
      invalidation_ko: '전일 저가를 밑돌면 무효',
      opened_at: '2026-12-23T00:05:00Z',
      updated_at: '2026-12-23T00:05:00Z',
    },
    blocks: [],
    opened_at: '2026-12-23T00:05:00Z',
    updated_at: '2026-12-23T00:10:01Z',
    ...over,
  }
}

export function anIntent(over: Partial<Schemas['IntentOut']> = {}): Schemas['IntentOut'] {
  return {
    intent_id: INTENT_ID,
    run_id: RUN_ID,
    decision_item_id: 'E:C01',
    position_id: 'pos:005930:1',
    trade_date: TRADE_DATE,
    symbol: '005930',
    name: '가나전자',
    side: 'BUY',
    source: 'AGENT',
    purpose: 'ENTRY',
    state: 'DONE',
    state_reason: 'chain_finished',
    result: 'FILLED',
    qty: 10,
    requested_qty: 12,
    filled_qty: 10,
    filled_amount_krw: 712_000,
    reserved_qty: 0,
    reserved_cash_krw: 0,
    ref_price: 71_200,
    price_style: 'MARKETABLE_LIMIT',
    price_policy: null,
    stop_loss_pct: '2.0000',
    take_profit_pct: '4.0000',
    max_hold_days: 3,
    expected_move_pct: '3.0000',
    conviction: 'medium',
    size_bucket: 'half',
    rationale_ko: '거래량을 동반한 상승 추세가 이어져 분할 진입한다.',
    requires_approval: false,
    needs_operator: false,
    n_orders: 1,
    last_order_id: 17,
    last_order_state: 'FILLED',
    valid_until: '2026-12-23T00:20:00Z',
    created_at: '2026-12-23T00:10:00Z',
    updated_at: '2026-12-23T00:10:01Z',
    ...over,
  }
}

export function anOrder(over: Partial<Schemas['OrderOut']> = {}): Schemas['OrderOut'] {
  return {
    id: 17,
    intent_id: INTENT_ID,
    seq: 1,
    client_key: 'ord-17',
    trade_date: TRADE_DATE,
    symbol: '005930',
    name: '가나전자',
    side: 'BUY',
    purpose: 'ENTRY',
    order_type: 'LIMIT',
    limit_price: 71_600,
    qty: 10,
    filled_qty: 10,
    remaining_qty: 0,
    canceled_qty: 0,
    filled_amount_krw: 712_000,
    avg_fill_price: '71200.0000',
    fee_krw: 107,
    tax_krw: 0,
    fee_tax_source: 'estimated',
    state: 'FILLED',
    state_reason: null,
    attribution: 'certain',
    broker_order_no: '0000117',
    hint_order_no: null,
    reject_code: null,
    replaces_order_id: null,
    reprice_count: 0,
    not_sent_resends: 0,
    reauth_resend_used: false,
    needs_operator: false,
    cancelable: false,
    resolvable: false,
    created_at: '2026-12-23T00:10:00Z',
    sent_at: '2026-12-23T00:10:00.050000Z',
    acked_at: '2026-12-23T00:10:00.080000Z',
    closed_at: '2026-12-23T00:10:01Z',
    updated_at: '2026-12-23T00:10:01Z',
    ...over,
  }
}

export function aFill(over: Partial<Schemas['FillOut']> = {}): Schemas['FillOut'] {
  return {
    id: 31,
    order_id: 17,
    intent_id: INTENT_ID,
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
    executed_at: '2026-12-23T00:10:01Z',
    recorded_at: '2026-12-23T00:10:01.100000Z',
    ...over,
  }
}

export function aRun(over: Partial<Schemas['RunOut']> = {}): Schemas['RunOut'] {
  return {
    run_id: RUN_ID,
    kind: 'cycle',
    slot: '0910',
    trade_date: TRADE_DATE,
    status: 'DONE',
    outcome: 'ACTED',
    skip_reason: null,
    decision_id: 'dec:run:2026-12-23:cycle:0910',
    decision_status: 'OK',
    fallback_reason: null,
    market_view: 'neutral',
    summary_ko: '거래량이 붙은 한 종목에 진입하고 나머지는 관망한다.',
    model_name: 'claude-test',
    snapshot_id: 'snap:run:2026-12-23:cycle:0910',
    n_items: 5,
    n_entry_items: 1,
    n_intents: 1,
    errors: [],
    timings: { collect: 120, decide: 2_400, risk: 8 },
    started_at: '2026-12-23T00:10:00Z',
    finished_at: '2026-12-23T00:10:03Z',
    ...over,
  }
}

export function aRiskStatus(over: Partial<Schemas['RiskStatusOut']> = {}): Schemas['RiskStatusOut'] {
  return {
    as_of: '2026-12-23T00:10:02Z',
    trade_date: TRADE_DATE,
    equity_krw: 10_003_000,
    day_start_equity_krw: 10_000_000,
    peak_equity_krw: 10_050_000,
    day_pnl_krw: 3_000,
    day_pnl_pct: '0.0300',
    drawdown_pct: '0.4677',
    exposure_krw: 715_000,
    exposure_pct: '7.1478',
    limits: [
      {
        key: 'daily_loss',
        label_ko: '일일 손실',
        setting: 'RISK_DAILY_LOSS_LIMIT_PCT',
        unit: '%',
        used: '0',
        limit: '2.0',
        breached: false,
      },
    ],
    counts: {
      runs_today: 1,
      entries_today: 1,
      entry_orders_today: 1,
      fills_today: 1,
      open_positions: 1,
      open_intents: 0,
      live_orders: 0,
      needs_operator_orders: 0,
      pending_approvals: 0,
      active_blocks: 0,
      blocking_diffs: 0,
    },
    canary: null,
    ...over,
  }
}

export function aRuntimeSetting(over: Partial<Schemas['RuntimeSettingOut']> = {}): Schemas['RuntimeSettingOut'] {
  return {
    key: 'APPROVAL_MODE',
    label_ko: '승인 방식',
    kind: 'choice',
    unit: null,
    choices: ['manual', 'manual_above', 'auto'],
    minimum: null,
    min_exclusive: false,
    maximum: null,
    nullable: false,
    looser_is: 'order',
    value: 'manual_above',
    source: 'default',
    version: 0,
    updated_at: null,
    updated_by: null,
    ...over,
  }
}

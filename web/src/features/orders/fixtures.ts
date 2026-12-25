/** 이 화면의 시험 표본. 2026-12-23 09:10의 매수 의도가 리스크를 지나 주문이 되기까지. 종목은 가짜다. */
import type { Schemas } from '../../lib/schema.ts'

export const INTENT_ID = 'int:run:2026-12-23:cycle:0910:E:C01'

/** 규칙은 평가한 순서대로 모두 남는다: 번호, 결과, 관측, 한도, 설명. */
type RuleRow = [string, Schemas['RuleOutcome'], string | null, string | null, string | null]

const ENTRY_RULES: RuleRow[] = [
  ['B00', 'SKIP', null, null, 'not_canary'],
  ['B01', 'PASS', 'RUNNING', null, null],
  ['B02', 'PASS', 'true', null, null],
  ['B03', 'PASS', '09:10:02', '09:10~15:00', null],
  ['B04', 'PASS', '계좌 2초 전, 미상 주문 0건', '90초', null],
  ['B05', 'PASS', '−0.12%', '−2.00%', null],
  ['B06', 'PASS', '0.40%', '8.00%', null],
  ['B07', 'PASS', '0회', '3회', null],
  ['B08', 'PASS', '하루 1건, 사이클 0건', '3건, 1건', null],
  ['B09', 'PASS', 'risk_on', null, null],
  ['B10', 'PASS', '표시 없음', null, null],
  ['B11', 'PASS', '정상', null, null],
  ['B12', 'PASS', '0.2초', '5초', null],
  ['B13', 'PASS', '71,500원, 상한가까지 28.2%', '1,000원, 8.0%', null],
  ['B14', 'PASS', '13.9179bps, 1틱', '30.0000bps, 3틱', null],
  ['B15', 'PASS', '88,271,540,500원', '5,000,000,000원', null],
  ['B16', 'PASS', '2종목', '5종목', null],
  ['B17', 'PASS', null, '60분', null],
  ['B18', 'PASS', 'medium', 'medium', null],
  ['B19', 'PASS', '4.2bps', '50bps', null],
  ['B20', 'CLAMP', '1.2000%', '1.5000~6.0000%', 'stop_widened: 손절 폭이 최소보다 좁아 1.5%로 넓혔다.'],
  ['B21', 'PASS', '2.00', '1.50', null],
  ['B22', 'PASS', '4.0000%', '0.4600%', null],
  ['B23', 'PASS', '3일', '5일', null],
  ['B30', 'REDUCE', '10주 (716,000원)', 'weight', 'binding_weight'],
  ['B40', 'PASS', '71,600원', null, null],
  ['B50', 'PASS', '716,107원', '4,832,000원', null],
  ['B60', 'PASS', 'auto', null, null],
]

const rulesOf = (rows: readonly RuleRow[]): Schemas['RuleResultOut'][] =>
  rows.map(([rule_id, outcome, observed, limit, note_ko]) => ({ rule_id, outcome, observed, limit, note_ko }))

/** 수량을 줄여 통과시킨 사전 심사. */
export function aVerdict(over: Partial<Schemas['RiskVerdictOut']> = {}): Schemas['RiskVerdictOut'] {
  return {
    intent_id: INTENT_ID,
    stage: 'GATE',
    decision: 'APPROVE_REDUCED',
    qty: 10,
    size_binding: 'weight',
    reason_code: null,
    price_policy: {
      style: 'MARKETABLE_LIMIT',
      limit_price: 71_600,
      ttl_s: 30,
      max_reprices: 2,
      reprice_after_s: 10,
      final_market: false,
    },
    stop_loss_pct: '1.5000',
    take_profit_pct: '4.0000',
    cost_pct: '0.2300',
    est_cost_krw: 716_107,
    requires_approval: false,
    halt_reason: null,
    rules: rulesOf(ENTRY_RULES),
    evaluated_at: '2026-12-23T00:10:02.100000Z',
    ...over,
  }
}

/** 보내기 직전의 재검사. 모두 통과했다. */
export function aPresubmitVerdict(over: Partial<Schemas['RiskVerdictOut']> = {}): Schemas['RiskVerdictOut'] {
  return aVerdict({
    stage: 'PRESUBMIT',
    decision: 'APPROVE',
    size_binding: null,
    rules: rulesOf([
      ['P1', 'PASS', 'RUNNING', null, null],
      ['P2', 'PASS', '597초 남음', null, null],
      ['P3', 'PASS', '09:10:02', '15:18:00', null],
      ['P5', 'PASS', '0.2초', '5초', null],
      ['P7', 'PASS', '716,107원', '4,832,000원', null],
      ['P8', 'PASS', '없음', null, null],
    ]),
    evaluated_at: '2026-12-23T00:10:02.310000Z',
    ...over,
  })
}

export function aDecisionItem(over: Partial<Schemas['DecisionItemOut']> = {}): Schemas['DecisionItemOut'] {
  return {
    decision_id: 'dec:run:2026-12-23:cycle:0910',
    item_id: 'E:C01',
    slot: 'C01',
    kind: 'E',
    symbol: '005930',
    name: '가나전자',
    action: 'ENTER',
    conviction: 'medium',
    entry_style: 'marketable_limit',
    size_bucket: 'half',
    stop_loss_pct: '1.2000',
    new_stop_loss_pct: null,
    take_profit_pct: '4.0000',
    max_hold_days: 3,
    expected_move_pct: '3.0000',
    ref_price: 71_200,
    evidence: ['breakout', 'volume'],
    text_ko: '20분 고점을 거래량 2.1배로 넘었다. 눌림 없이 이어질 때만 유효하다.',
    invalidation_ko: '전일 저가를 밑돌면 무효',
    result: 'ACCEPTED',
    reject_reason: null,
    raw: null,
    outcomes: [],
    intent_id: INTENT_ID,
    ...over,
  }
}

export function aCancelAction(over: Partial<Schemas['OrderActionOut']> = {}): Schemas['OrderActionOut'] {
  return {
    id: 3,
    order_id: 17,
    action: 'CANCEL',
    attempt: 1,
    reason: 'TTL',
    state: 'CONFIRMED',
    broker_order_no: '0000118',
    result_code: '0',
    created_at: '2026-12-23T00:10:32Z',
    sent_at: '2026-12-23T00:10:32.040000Z',
    closed_at: '2026-12-23T00:10:32.300000Z',
    ...over,
  }
}

export function aBrokerCall(over: Partial<Schemas['BrokerCallOut']> = {}): Schemas['BrokerCallOut'] {
  return {
    id: 901,
    order_id: 17,
    action_id: null,
    api_id: 'stock-buy',
    lane: 'order',
    attempt: 1,
    delivery: 'RESPONDED',
    http_status: 200,
    broker_code: '0',
    error_kind: null,
    elapsed_ms: 42,
    request_json: '{"qty": "10", "price": "71600"}',
    response_text: '{"message": "매수 주문이 완료되었습니다."}',
    at: '2026-12-23T00:10:00.050000Z',
    ...over,
  }
}

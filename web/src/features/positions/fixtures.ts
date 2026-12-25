/** 이 화면의 시험 표본. 2026-12-23에 산 가짜 종목의 하루다. */
import type { Schemas } from '../../lib/schema.ts'

const SYMBOL = '005930'
const POSITION_ID = 'pos:005930:1'

export function aPlanEvent(over: Partial<Schemas['PlanEventOut']> = {}): Schemas['PlanEventOut'] {
  return {
    source_key: 'fill:31',
    position_id: POSITION_ID,
    symbol: SYMBOL,
    plan_version: 1,
    kind: 'open',
    stop_kind: 'initial',
    stop_price_before: null,
    stop_price_after: 69_800,
    tp_price_after: 74_000,
    note_ko: null,
    at: '2026-12-23T00:10:01Z',
    ...over,
  }
}

/** 계획을 세우고, 본전으로 올리고, 고점을 따라 한 번 더 올렸다. */
export const PLAN_EVENTS: Schemas['PlanEventOut'][] = [
  aPlanEvent(),
  aPlanEvent({
    source_key: 'breakeven:2',
    plan_version: 2,
    kind: 'breakeven',
    stop_kind: 'breakeven',
    stop_price_before: 69_800,
    stop_price_after: 71_300,
    tp_price_after: null,
    note_ko: '기대 이익의 절반에 닿아 손절을 본전으로 올렸다.',
    at: '2026-12-23T00:58:12Z',
  }),
  aPlanEvent({
    source_key: 'trail:3',
    plan_version: 3,
    kind: 'trail',
    stop_kind: 'trailing',
    stop_price_before: 71_300,
    stop_price_after: 72_100,
    tp_price_after: null,
    at: '2026-12-23T01:24:40Z',
  }),
]

export function aBlock(over: Partial<Schemas['SymbolBlockOut']> = {}): Schemas['SymbolBlockOut'] {
  return {
    id: 5,
    symbol: SYMBOL,
    name: '가나전자',
    scope: 'ENTRY',
    reason: 'OPERATOR',
    note: null,
    ref_order_id: null,
    active: true,
    created_at: '2026-12-23T01:30:00Z',
    expires_at: null,
    cleared_at: null,
    cleared_by: null,
    ...over,
  }
}

const OPEN_T = Date.parse('2026-12-23T00:00:00Z') / 1000

/** 09:00부터 이어지는 1분봉. 값은 정해진 물결이라 언제나 같다. */
export function candleList(count = 90): Schemas['CandleList'] {
  const closeAt = (i: number) => Math.round((70_900 + 11 * i + 420 * Math.sin(i / 9) + 90 * Math.sin(i * 1.7)) / 100) * 100
  return {
    symbol: SYMBOL,
    interval: '1m',
    next_cursor: null,
    items: Array.from({ length: count }, (_, i) => {
      const open = closeAt(i - 1)
      const close = closeAt(i)
      const t = OPEN_T + 60 * i
      return {
        t,
        start_at: `2026-12-23T${String(Math.floor(i / 60)).padStart(2, '0')}:${String(i % 60).padStart(2, '0')}:00Z`,
        open,
        high: Math.max(open, close) + 100 * (i % 3),
        low: Math.min(open, close) - 100 * ((i + 1) % 3),
        close,
        volume: 21_000 + Math.round(9_000 * Math.abs(Math.sin(i / 5))),
        turnover_krw: null,
        complete: i < count - 1,
      }
    }),
  }
}

/** 09:10에 판단하고 체결한 표식. */
export const MARKERS: Schemas['MarkerList'] = {
  symbol: SYMBOL,
  next_cursor: null,
  items: [
    {
      ref_id: 'fill:31',
      kind: 'fill',
      side: 'BUY',
      action: null,
      result: null,
      price: 71_200,
      qty: 10,
      order_id: 17,
      run_id: null,
      text_ko: null,
      at: '2026-12-23T00:10:01Z',
      t: OPEN_T + 600,
    },
  ],
}

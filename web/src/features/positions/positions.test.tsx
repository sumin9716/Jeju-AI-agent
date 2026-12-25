import { act, screen, waitFor, within } from '@testing-library/react'
import { Link, Route, Routes, useLocation } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { q } from '../../api/keys.ts'
import type { CandleChartProps } from '../../charts/CandleChart.tsx'
import type { Schemas } from '../../lib/schema.ts'
import { aCommandOut, anInstrument, anIntent, anOrder, aPosition } from '../../test/fixtures/entities.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { apiError, reply, type StubCall, type StubReply, stubApi } from '../../test/stubApi.ts'
import { aBlock, aPlanEvent, candleList, MARKERS, PLAN_EVENTS } from './fixtures.ts'
import { PositionsPage } from './index.tsx'

type Position = Schemas['PositionOut']
type Detail = Schemas['PositionDetailOut']

// 캔버스는 jsdom에 없다. 차트에 무엇을 넘겼는지만 본다.
const chart = vi.hoisted(() => ({ props: null as CandleChartProps | null }))
vi.mock('../../charts/CandleChart.tsx', () => ({
  CandleChart: (props: CandleChartProps) => {
    chart.props = props
    return <div data-testid="candle-chart" />
  },
}))

const LIST = 'GET /api/positions'
const DETAIL = 'GET /api/positions/{symbol}'
const CANDLES = 'GET /api/market/candles/{symbol}'
const MARKS = 'GET /api/market/markers/{symbol}'
const EXIT = 'POST /api/positions/{symbol}/exit'
const BLOCK = 'POST /api/risk/blocks'

const NOW = '2026-12-23T01:24:00Z'
const plan = (over: Partial<Schemas['PositionPlanOut']> = {}) => ({ ...aPosition().plan!, ...over })
const listOf = (...items: Position[]): Schemas['PositionList'] => ({ items, next_cursor: null })
const detailOf = (over: Partial<Detail> = {}): Detail => ({
  position: aPosition(),
  instrument: anInstrument(),
  plan_events: PLAN_EVENTS,
  live_orders: [],
  recent_intents: [],
  ...over,
})

const Where = () => {
  const { pathname, search } = useLocation()
  return <output aria-label="주소">{pathname + search}</output>
}
const where = () => screen.getByLabelText('주소').textContent

function renderPage(route: string, routes: Record<string, StubReply>) {
  const stub = stubApi({ [CANDLES]: candleList(), [MARKS]: MARKERS, ...routes })
  const view = renderWithProviders(
    <>
      <Routes>
        <Route path="/positions/:symbol?" element={<PositionsPage />} />
        <Route path="*" element={null} />
      </Routes>
      <Where />
      <Link to="/positions/000660">다른 종목</Link>
    </>,
    { route },
  )
  return { stub, ...view }
}

/** 상세를 열고 본문이 그려질 때까지 기다린다. */
async function openDetail(over: Partial<Detail> = {}, routes: Record<string, StubReply> = {}, route = '/positions/005930') {
  const view = renderPage(route, { [DETAIL]: detailOf(over), ...routes })
  await screen.findByTestId('detail-position')
  return view
}

const row = (name: RegExp) => screen.getByRole('row', { name })
const cellsOf = (el: HTMLElement) => within(el).getAllByRole('cell').map((c) => c.textContent)
/** 이름표 옆의 값(`KeyValueList`). */
const valueOf = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling?.textContent
const cardOf = (title: string) => screen.getByRole('region', { name: title })
const banner = (title: string) => screen.getByText(title).closest('.banner')
const timesIn = (el: Element) => [...el.querySelectorAll('time')].map((t) => t.dateTime)
const dialog = () => screen.getByTestId('confirm-dialog')
const submit = () => screen.getByTestId('confirm-submit')

/** 명령에는 CSRF 토큰과 멱등 키가 실린다. */
function expectSigned(call: StubCall | undefined) {
  expect(call?.headers.get('X-CSRF-Token')).toBe('csrf-test')
  expect(call?.headers.get('Idempotency-Key')).toMatch(/\S{8,}/)
}

beforeEach(() => {
  chart.props = null
})

describe('포지션 목록', () => {
  it('table_columns_and_tags', async () => {
    renderPage('/positions', {
      [LIST]: listOf(
        aPosition({
          last_price: 73_400,
          eval_krw: 734_000,
          unrealized_pnl_krw: 22_000,
          unrealized_pnl_pct: '3.0899',
          realized_pnl_today_krw: -1_500,
          realized_trade_date: '2026-12-23',
          live_order_id: 21,
          origin: 'EXTERNAL',
          blocks: [aBlock({ reason: 'POSITION_MISMATCH', scope: 'ALL' })],
          plan: plan({ stop_price: 72_100, stop_kind: 'trailing' }),
        }),
      ),
    })
    setServerNow(NOW)
    const table = await screen.findByRole('table', { name: '포지션 목록' })
    expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(
      ['종목', '평가 손익', '현재가', '수량', '평단', '평가 금액', '당일 실현 손익', '손절가', '익절가', '표시'],
    )
    expect(within(row(/가나전자/)).getByRole('link', { name: /가나전자.*005930/ })).toBeInTheDocument()
    const cells = cellsOf(row(/가나전자/))
    expect(cells.slice(2, 6)).toEqual(['73,400', '10주', '71,200', '734,000원'])
    expect(cells.slice(7)).toEqual(['72,100추적', '74,000', '외부차단주문 중'])
    expect(within(row(/가나전자/)).getAllByRole('img').map((n) => n.getAttribute('aria-label'))).toEqual(
      ['상승 22,000원', '상승 3.09%', '하락 1,500원'],
    )
    expect(screen.getByText('차단')).toHaveAttribute('title', '잔고 불일치(전체)')
    expect(screen.getByRole('link', { name: '주문 중' })).toHaveAttribute('href', '/orders?order=21')
  })

  it('broker_qty_mismatch_tag', async () => {
    renderPage('/positions', {
      [LIST]: listOf(
        aPosition({ symbol: '000001', name: '다름', qty: 4, broker_qty: 6 }),
        aPosition({ symbol: '000002', name: '같음', qty: 4, broker_qty: 4 }),
        aPosition({ symbol: '000003', name: '모름', qty: 4, broker_qty: null }),
      ),
    })
    expect(await screen.findByText('브로커 수량 6주')).toHaveClass('tone-warning')
    expect(within(row(/다름/)).getByText('브로커 수량 6주')).toBeInTheDocument()
    expect(screen.getAllByText(/브로커 수량/)).toHaveLength(1)
  })

  it('stale_quote_keeps_values_and_says_so', async () => {
    renderPage('/positions', {
      [LIST]: listOf(
        aPosition({ symbol: '000001', name: '오래됨', quote_stale: true }),
        aPosition({ symbol: '000002', name: '새것', quote_stale: false }),
      ),
    })
    const delayed = await screen.findByText('지연')
    expect(delayed.closest('td')).toHaveTextContent('71,500')
    expect(cellsOf(row(/오래됨/))[5]).toBe('715,000원')
    // 현재가와 거기서 나온 값은 흐리게, 새 시세의 값은 그대로 둔다.
    const priceOf = (name: RegExp) => within(row(name)).getByText('71,500')
    expect(priceOf(/오래됨/)).toHaveClass('text-ink-2')
    expect(within(row(/오래됨/)).getByText('715,000원')).toHaveClass('text-ink-2')
    expect(priceOf(/새것/)).not.toHaveClass('text-ink-2')
  })

  it('holding_without_plan_is_flagged', async () => {
    renderPage('/positions', { [LIST]: listOf(aPosition({ plan: null })) })
    expect(await screen.findByText('보호 계획 없음')).toHaveClass('tone-serious')
    expect(row(/가나전자/)).toHaveClass('tone-serious')
  })

  it('closed_positions_follow_the_url_and_come_back', async () => {
    const closed = aPosition({ qty: 0, avg_cost: '0.0000', eval_krw: 0, unrealized_pnl_krw: 0, unrealized_pnl_pct: null, plan: null })
    const { stub, user } = renderPage('/positions', {
      [LIST]: (call: { query: URLSearchParams }) => listOf(...(call.query.get('include_closed') === 'true' ? [closed] : [])),
      [DETAIL]: detailOf({ position: closed, plan_events: [] }),
    })
    expect(await screen.findByText('보유 중인 종목이 없습니다')).toBeInTheDocument()
    await user.click(screen.getByRole('checkbox', { name: '청산된 포지션 포함' }))
    expect(await screen.findByText('청산됨')).toBeInTheDocument()
    expect(where()).toBe('/positions?closed=1')
    expect(stub.callsTo(LIST).map((c) => c.query.get('include_closed'))).toEqual(['false', 'true'])
    // 원가와 평가액 0은 값이 아니다. 계획이 없는 것도 경고가 아니다.
    expect(cellsOf(row(/가나전자/)).slice(1, 9)).toEqual(['—', '71,500', '0주', '—', '—', '–0원', '—', '—'])

    await user.click(screen.getByRole('link', { name: /가나전자/ }))
    await screen.findByTestId('detail-position')
    expect(where()).toBe('/positions/005930?closed=1')
    await user.click(screen.getByRole('link', { name: '목록으로' }))
    expect(where()).toBe('/positions?closed=1')
  })

  it('past_day_realized_pnl_shows_its_date', async () => {
    renderPage('/positions', {
      [LIST]: listOf(
        aPosition({ symbol: '000001', name: '어제', realized_pnl_today_krw: 900, realized_trade_date: '2026-12-22' }),
        aPosition({ symbol: '000002', name: '오늘', realized_pnl_today_krw: 700, realized_trade_date: '2026-12-23' }),
      ),
    })
    await screen.findByText('어제')
    setServerNow(NOW)
    expect(cellsOf(row(/어제/))[6]).toBe('▲+900원2026-12-22')
    expect(cellsOf(row(/오늘/))[6]).toBe('▲+700원')
  })

  it('closed_rows_do_not_sort_between_gain_and_loss', async () => {
    const { user } = renderPage('/positions?closed=1', {
      [LIST]: listOf(
        aPosition({ symbol: '000001', name: '이익', unrealized_pnl_krw: 3_000, eval_krw: 9_000 }),
        aPosition({ symbol: '000002', name: '청산', qty: 0, unrealized_pnl_krw: 0, eval_krw: 0, plan: null }),
        aPosition({ symbol: '000003', name: '손실', unrealized_pnl_krw: -5_000, eval_krw: 4_000 }),
      ),
    })
    const table = await screen.findByRole('table', { name: '포지션 목록' })
    const names = () => within(table).getAllByRole('row').slice(1).map((r) => cellsOf(r)[0]?.slice(0, 2))
    // 청산된 행의 칸은 `—`다. 0원이라 손실과 이익 사이에 끼지 않고 값이 있는 행 뒤로 간다.
    for (const column of ['평가 손익', '평가 금액']) {
      await user.click(within(table).getByRole('button', { name: column }))
      expect(names()).toEqual(['손실', '이익', '청산'])
    }
  })

  it('list_error_can_be_retried', async () => {
    const { stub, user } = renderPage('/positions', { [LIST]: apiError(503, 'ledger_unavailable') })
    const error = await screen.findByTestId('query-error')
    stub.set(LIST, listOf(aPosition()))
    await user.click(within(error).getByRole('button', { name: '다시 시도' }))
    expect(await screen.findByRole('table', { name: '포지션 목록' })).toBeInTheDocument()
  })
})

describe('포지션 상세', () => {
  it('detail_plan_and_timeline', async () => {
    await openDetail({ position: aPosition({ plan: plan({ stop_price: 72_100, stop_kind: 'trailing' }) }) })
    const card = cardOf('보호 계획')
    expect(within(card).getByText('감시 중')).toHaveClass('tone-good')
    expect(valueOf('손절가')).toBe('72,100원 추적')
    expect(valueOf('익절가')).toBe('74,000원')
    expect(valueOf('진입 뒤 고점')).toBe('71,800원')
    expect(valueOf('시간 손절일')).toBe('2026-12-28 (월)')
    expect(card).toHaveTextContent('거래량을 동반한 추세 지속')
    expect(card).toHaveTextContent('전일 저가를 밑돌면 무효')
    const [opened, breakeven, trail] = within(card).getAllByRole('listitem')
    expect(opened).toHaveTextContent('계획 시작2026-12-2309:10:01손절가 69,800원 (초기)익절가 74,000원')
    expect(breakeven).toHaveTextContent('본전 이동09:58:12손절가 69,800원 → 71,300원 (본전)기대 이익의 절반에 닿아')
    expect(trail).toHaveTextContent('추적 갱신10:24:40손절가 71,300원 → 72,100원 (추적)')
  })

  it('long_plan_history_starts_folded', async () => {
    const events = Array.from({ length: 9 }, (_, i) =>
      aPlanEvent({ source_key: `trail:${i}`, kind: 'trail', stop_price_before: 70_000 + i, stop_price_after: 70_001 + i }),
    )
    const { user } = await openDetail({ plan_events: events })
    const card = cardOf('보호 계획')
    expect(within(card).getAllByRole('listitem')).toHaveLength(6)
    // 가장 최근 것은 언제나 보인다.
    expect(card).toHaveTextContent('70,009원')
    await user.click(within(card).getByRole('button', { name: '이전 3건 더 보기' }))
    expect(within(card).getAllByRole('listitem')).toHaveLength(9)
  })

  it('detail_without_plan_is_serious', async () => {
    await openDetail({ position: aPosition({ plan: null }), plan_events: [] })
    expect(banner('보호 계획 없음')).toHaveClass('tone-serious')
  })

  it('closed_position_needs_no_plan', async () => {
    await openDetail({ position: aPosition({ qty: 0, plan: null }), plan_events: [] })
    expect(screen.queryByText('보호 계획 없음')).toBeNull()
    expect(cardOf('보호 계획')).toHaveTextContent('청산이 끝난 종목이라 지켜볼 계획이 없습니다.')
  })

  it.each([
    [10, true],
    [0, false],
  ])('closed_plan_guards_nothing (%i주)', async (qty, flagged) => {
    await openDetail({ position: aPosition({ qty, plan: plan({ state: 'CLOSED' }) }) })
    expect(within(cardOf('보호 계획')).getByText('종료')).toBeInTheDocument()
    // 상세는 닫힌 계획도 받는다. 남은 수량이 있으면 손절가가 적혀 있어도 아무도 지켜보지 않는다.
    expect(screen.queryAllByText('보호 계획 없음')).toHaveLength(flagged ? 1 : 0)
  })

  it('unmoved_stop_is_not_drawn_as_a_move', async () => {
    const event = aPlanEvent({ kind: 'manual', stop_price_before: 69_800, stop_price_after: 69_800, tp_price_after: 75_000 })
    await openDetail({ plan_events: [event] })
    expect(within(cardOf('보호 계획')).getByRole('listitem')).toHaveTextContent('손절가 69,800원 (초기)익절가 75,000원')
  })

  it('stale_detail_dims_what_the_quote_gave', async () => {
    await openDetail({ position: aPosition({ quote_stale: true }) })
    const tile = (label: string) => within(screen.getByText(label).parentElement!)
    expect(tile('현재가').getByText('71,500원')).toHaveClass('text-ink-2')
    expect(tile('평가 금액').getByText('715,000원')).toHaveClass('text-ink-2')
    expect(tile('현재가').getByText('지연')).toBeInTheDocument()
  })

  it('closed_position_has_no_unrealized_pnl', async () => {
    await openDetail({ position: aPosition({ qty: 0, eval_krw: 0, unrealized_pnl_krw: 0, unrealized_pnl_pct: null, plan: null }) })
    expect(screen.getByText('평가 손익').nextElementSibling).toHaveTextContent('—')
    expect(screen.getByText('평가 금액').nextElementSibling).toHaveTextContent('—')
  })

  it('candle_card_price_lines', async () => {
    const { stub } = await openDetail()
    await waitFor(() => expect(chart.props?.markers).toEqual(MARKERS.items))
    expect(stub.callsTo(MARKS).map((c) => c.path)).toEqual(['/api/market/markers/005930'])
    expect(chart.props?.priceLines).toEqual([
      { price: 71_200, title: '평단', style: 'dashed' },
      { price: 69_800, title: '손절', style: 'dashed' },
      { price: 74_000, title: '익절', style: 'dashed' },
    ])
    expect(chart.props?.candles).toHaveLength(90)
  })

  it('price_lines_skip_what_the_position_lacks', async () => {
    await openDetail({ position: aPosition({ qty: 0, avg_cost: '0.0000', plan: plan({ tp_price: null }) }) })
    await waitFor(() => expect(chart.props?.priceLines).toEqual([{ price: 69_800, title: '손절', style: 'dashed' }]))
  })

  it('interval_is_in_url_and_query', async () => {
    const { stub, user } = await openDetail()
    await user.click(screen.getByRole('radio', { name: '일' }))
    await waitFor(() => expect(chart.props?.interval).toBe('1d'))
    expect(where()).toBe('/positions/005930?interval=1d')
    expect(stub.callsTo(CANDLES).map((c) => c.query.get('interval'))).toEqual(['1m', '1d'])
  })

  it('markers_failure_keeps_the_candles', async () => {
    await openDetail({}, { [MARKS]: apiError(503, 'ledger_unavailable') })
    expect(await screen.findByText(/표식을 불러오지 못했습니다/)).toBeInTheDocument()
    expect(chart.props?.candles).toHaveLength(90)
  })

  it('orders_and_intents_link_to_their_pages', async () => {
    const { user } = await openDetail({
      live_orders: [anOrder({ id: 21, state: 'PARTIALLY_FILLED', filled_qty: 1_200, qty: 5_000 })],
      recent_intents: [anIntent({ intent_id: 'int:abc' })],
    })
    const orders = within(cardOf('미체결 주문'))
    expect(cellsOf(orders.getAllByRole('row')[1]!).slice(1)).toEqual(['매수', '71,600', '1,200/5,000주', '부분 체결'])
    await user.click(orders.getByRole('link'))
    expect(where()).toBe('/orders?order=21')
  })

  it('recent_intent_opens_its_detail', async () => {
    const { user } = await openDetail({ recent_intents: [anIntent({ intent_id: 'int:abc' })] })
    await user.click(within(cardOf('최근 의도')).getByRole('link'))
    expect(where()).toBe('/orders/int:abc')
  })

  it('blocks_and_mismatch_are_explained', async () => {
    await openDetail({
      position: aPosition({
        broker_qty: 12,
        blocks: [aBlock({ reason: 'FOREIGN_ORDER', scope: 'ALL', note: '모르는 주문', ref_order_id: 9 })],
      }),
    })
    expect(banner('주문이 차단된 종목입니다')).toHaveClass('tone-warning')
    expect(screen.getByText(/범위 전체 · 모르는 주문/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '주문 9' })).toHaveAttribute('href', '/orders?order=9')
    expect(banner('브로커 수량 12주가 원장과 다릅니다')).toHaveClass('tone-warning')
  })

  it('detail_times_keep_the_instant', async () => {
    const position = aPosition({ opened_at: '2026-12-23T00:05:01Z', broker_seen_at: '2026-12-23T00:10:02Z' })
    position.blocks = [aBlock({ created_at: '2026-12-23T01:30:03Z' })]
    await openDetail({ position, plan_events: [] })
    expect(timesIn(cardOf('요약'))).toEqual(['2026-12-23T00:05:01Z', '2026-12-23T00:10:02Z'])
    expect(timesIn(banner('주문이 차단된 종목입니다')!)).toEqual(['2026-12-23T01:30:03Z'])
    expect(valueOf('보유 시작')).toBe('2026-12-23 09:05:01')
  })

  it('detail_404_empty_state', async () => {
    renderPage('/positions/999999', { [DETAIL]: apiError(404, 'not_found') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '포지션 목록 보기' })).toHaveAttribute('href', '/positions')
    expect(screen.queryByTestId('query-error')).toBeNull()
    expect(screen.queryByTestId('btn-exit')).toBeNull()
  })

  it('malformed_symbol_reads_as_missing', async () => {
    renderPage('/positions/xx', { [DETAIL]: apiError(422, 'validation_error') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(screen.queryByTestId('query-error')).toBeNull()
  })

  it('missing_position_does_not_blink_while_polling', async () => {
    let answer: (value: unknown) => void = () => {}
    const { stub, queryClient } = renderPage('/positions/005930', { [DETAIL]: apiError(404, 'not_found') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    stub.set(DETAIL, () => new Promise((resolve) => (answer = resolve)))
    // 폴링이 다시 읽기 시작해도 답이 올 때까지 안내가 남아 있다.
    act(() => void queryClient.refetchQueries({ queryKey: ['positions'] }))
    await waitFor(() => expect(stub.callsTo(DETAIL)).toHaveLength(2))
    expect(screen.getByText('찾을 수 없습니다')).toBeInTheDocument()
    await act(async () => answer(detailOf()))
    expect(await screen.findByTestId('detail-position')).toBeInTheDocument()
  })

  it('other_failures_are_errors_not_missing', async () => {
    renderPage('/positions/005930', { [DETAIL]: apiError(503, 'ledger_unavailable') })
    expect(await screen.findByTestId('query-error')).toBeInTheDocument()
    expect(screen.queryByText('찾을 수 없습니다')).toBeNull()
  })
})

describe('수동 청산', () => {
  const accepted = aCommandOut({ type: 'order.manual_exit', result: { intent_id: 'int:manual:1', state: 'APPROVED' } })

  async function openExit(position: Partial<Position> = {}, answer: StubReply = accepted) {
    const view = await openDetail({ position: aPosition(position) }, { [EXIT]: answer })
    await view.user.click(screen.getByTestId('btn-exit'))
    return view
  }

  it('manual_exit_posts_qty_urgency_expect', async () => {
    const { stub, user } = await openExit()
    await user.type(screen.getByLabelText('수량'), '4')
    await user.click(screen.getByRole('radio', { name: '긴급' }))
    expect(dialog()).toHaveTextContent('가나전자 4주를 청산하는 매도 의도를 만듭니다')
    expect(dialog()).toHaveTextContent('거래 상태가 청산을 막고 있으면 거절됩니다')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(EXIT)).toHaveLength(1))
    const [call] = stub.callsTo(EXIT)
    expect(call?.path).toBe('/api/positions/005930/exit')
    expect(call?.body).toEqual({ qty: 4, urgency: 'urgent', expect: { profile: 'sim-live' } })
    expectSigned(call)
  })

  it('manual_exit_empty_qty_omits_field', async () => {
    const { stub, user } = await openExit()
    expect(dialog()).toHaveTextContent('가나전자 전량 10주를 청산하는 매도 의도를 만듭니다')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(EXIT)).toHaveLength(1))
    expect(stub.callsTo(EXIT)[0]?.body).toEqual({ urgency: 'normal', expect: { profile: 'sim-live' } })
    expectSigned(stub.callsTo(EXIT)[0])
  })

  it.each(['0', '11', '3.5', '-2', '4주'])('wrong_qty_cannot_be_sent (%s)', async (text) => {
    const { stub, user } = await openExit()
    await user.type(screen.getByLabelText('수량'), text)
    expect(screen.getByText('1부터 10까지의 정수를 입력하세요')).toBeInTheDocument()
    expect(submit()).toBeDisabled()
    // 고칠 때까지 전량으로도 나가지 않는다.
    expect(dialog()).not.toHaveTextContent('전량 10주')
    expect(stub.callsTo(EXIT)).toHaveLength(0)
  })

  it('whole_holding_can_be_typed', async () => {
    const { stub, user } = await openExit()
    await user.type(screen.getByLabelText('수량'), '10')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(EXIT)).toHaveLength(1))
    expect(stub.callsTo(EXIT)[0]?.body).toEqual({ qty: 10, urgency: 'normal', expect: { profile: 'sim-live' } })
  })

  /** 창을 열어 둔 사이 체결되어 보유가 바뀐다. */
  async function holdingBecomes({ stub, queryClient }: Awaited<ReturnType<typeof openExit>>, qty: number) {
    stub.set(DETAIL, detailOf({ position: aPosition({ qty }) }))
    await act(() => queryClient.refetchQueries({ queryKey: ['positions'] }))
    await waitFor(() => expect(screen.getByText('보유 수량').nextElementSibling).toHaveTextContent(`${qty}주`))
  }

  it('sent_quantity_is_not_judged_by_what_is_left', async () => {
    const page = await openExit({ qty: 120 }, apiError(503, 'ledger_unavailable'))
    await page.user.type(screen.getByLabelText('수량'), '80')
    await page.user.click(submit())
    const again = await screen.findByRole('button', { name: '같은 요청 다시 보내기' })
    // 답은 못 받았지만 접수돼 있었다. 보낸 80주는 잘못 친 수량이 아니다.
    await holdingBecomes(page, 40)
    expect(dialog()).toHaveTextContent('가나전자 80주를 청산하는 매도 의도를 만듭니다')
    // 이 청산이 체결돼 준 것일 수도 있어 경고로 그리지 않는다.
    expect(within(dialog()).getByText('보유 수량이 40주로 줄었습니다').closest('.banner')).toHaveClass('tone-info')
    expect(screen.getByLabelText('수량')).toBeValid()

    page.stub.set(EXIT, accepted)
    await page.user.click(again)
    await waitFor(() => expect(page.stub.callsTo(EXIT)).toHaveLength(2))
    const [first, second] = page.stub.callsTo(EXIT)
    expect(second?.body).toEqual(first?.body)
    expect(second?.headers.get('Idempotency-Key')).toBe(first?.headers.get('Idempotency-Key'))
  })

  it('shrunken_holding_is_announced_before_sending', async () => {
    const page = await openExit({ qty: 120 })
    const field = screen.getByLabelText('수량')
    await page.user.type(field, '80')
    await holdingBecomes(page, 40)
    expect(dialog()).toHaveTextContent('보유 수량이 40주로 줄었습니다')
    expect(submit()).toBeDisabled()
    // 다시 적으면 지금의 보유로 판정한다.
    await page.user.clear(field)
    await page.user.type(field, '41')
    expect(screen.getByText('1부터 40까지의 정수를 입력하세요')).toBeInTheDocument()
    await page.user.clear(field)
    await page.user.type(field, '40')
    expect(dialog()).not.toHaveTextContent('줄었습니다')
    await page.user.click(submit())
    await waitFor(() => expect(page.stub.callsTo(EXIT)).toHaveLength(1))
    expect(page.stub.callsTo(EXIT)[0]?.body).toMatchObject({ qty: 40 })
  })

  it('grown_holding_lifts_the_limit', async () => {
    const page = await openExit({ qty: 10 })
    await page.user.type(screen.getByLabelText('수량'), '12')
    expect(submit()).toBeDisabled()
    await holdingBecomes(page, 15)
    expect(screen.getByLabelText('수량')).toBeValid()
    expect(submit()).toBeEnabled()
  })

  it('nothing_left_cannot_be_sent', async () => {
    const page = await openExit()
    await holdingBecomes(page, 0)
    expect(dialog()).toHaveTextContent('보유 수량이 남아 있지 않습니다')
    expect(dialog()).toHaveTextContent('가나전자 전량을 청산하는 매도 의도를 만듭니다')
    expect(submit()).toBeDisabled()
    await page.user.type(screen.getByLabelText('수량'), '3')
    expect(dialog()).not.toHaveTextContent('까지의 정수')
    expect(submit()).toBeDisabled()
  })

  it.each([
    ['ALL', 'FOREIGN_ORDER', true],
    ['ENTRY', 'POSITION_MISMATCH', false],
  ] as const)('block_that_stops_sells_is_announced_before_exit (%s)', async (scope, reason, announced) => {
    await openExit({ blocks: [aBlock({ reason, scope })] })
    expect(within(dialog()).queryAllByText(/차단이 풀릴 때까지/)).toHaveLength(announced ? 1 : 0)
    // 화면이 옛것일 수 있으므로 막지는 않는다. 판정은 서버가 한다.
    expect(submit()).toBeEnabled()
  })

  it('refused_exit_can_still_cancel_the_running_sell', async () => {
    // 서버는 나가 있는 판단 청산을 먼저 취소하고 새 청산을 심사한다. 차단이 있으면 파는 주문이 하나도 남지 않는다.
    const blocks = [aBlock({ reason: 'FOREIGN_ORDER', scope: 'ALL' })]
    const { unmount } = await openExit({ blocks, live_order_id: 21 })
    expect(dialog()).toHaveTextContent('진행 중인 주문만 취소되고 끝날 수 있습니다')
    unmount()
    await openExit({ blocks, live_order_id: null })
    expect(dialog()).not.toHaveTextContent('진행 중인 주문만')
  })

  it('open_exit_is_not_carried_to_another_symbol', async () => {
    const page = await openExit()
    const other = detailOf({ position: aPosition({ symbol: '000660', name: '나다화학' }) })
    page.stub.set('GET /api/positions/000660', other)
    // 앞서 본 종목은 받아 둔 것이 있어 화면이 비지 않고 바로 바뀐다. 이때 창이 남으면 엉뚱한 종목을 판다.
    await act(() => page.queryClient.prefetchQuery(q.positions.detail('000660')))
    await page.user.type(screen.getByLabelText('수량'), '4')
    await page.user.click(screen.getByRole('link', { name: '다른 종목' }))
    expect(await screen.findByRole('heading', { name: '나다화학' })).toBeInTheDocument()
    expect(screen.queryByTestId('confirm-dialog')).toBeNull()
  })

  it('exit_disabled_when_qty_zero', async () => {
    await openDetail({ position: aPosition({ qty: 0, plan: null }) })
    const button = screen.getByTestId('btn-exit')
    expect(button).toBeDisabled()
    expect(document.getElementById(button.getAttribute('aria-describedby')!)).toHaveTextContent('보유 수량이 없습니다')
    expect(screen.getByTestId('btn-block')).toBeEnabled()
  })

  it('live_order_is_announced_before_exit', async () => {
    await openExit({ live_order_id: 21 })
    expect(screen.getByText('진행 중인 주문이 있습니다(주문 21)')).toBeInTheDocument()
    expect(submit()).toBeEnabled()
  })

  it('refused_exit_stays_open_with_the_reason', async () => {
    const { user } = await openExit({}, apiError(409, 'precondition_failed'))
    await user.click(submit())
    expect(await within(dialog()).findByText(/stub precondition_failed/)).toBeInTheDocument()
    expect(submit()).toBeEnabled()
  })
})

describe('종목 차단', () => {
  const done = reply(200, aCommandOut({ type: 'symbol.block', result: { active: true } }))
  const scopeNow = () => within(dialog()).getByRole('radiogroup', { name: '범위' }).querySelector('input:checked')?.parentElement?.textContent

  async function openBlock(blocks: Position['blocks'] = [], answer: StubReply = done) {
    const page = await openDetail({ position: aPosition({ blocks }) }, { [BLOCK]: answer })
    await page.user.click(screen.getByTestId('btn-block'))
    return page
  }

  /** 창을 열어 둔 사이 원장의 차단이 바뀐다. */
  async function blocksBecome({ stub, queryClient }: Awaited<ReturnType<typeof openBlock>>, blocks: Position['blocks']) {
    stub.set(DETAIL, detailOf({ position: aPosition({ blocks }) }))
    await act(() => queryClient.refetchQueries({ queryKey: ['positions'] }))
    expect(await screen.findByText('주문이 차단된 종목입니다')).toBeInTheDocument()
  }

  it('block_symbol_posts', async () => {
    const { stub, user } = await openDetail({}, { [BLOCK]: done })
    await user.click(screen.getByTestId('btn-block'))
    await user.click(screen.getByRole('radio', { name: '전체' }))
    await user.type(screen.getByLabelText('메모(선택)'), ' 공시 확인 ')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(BLOCK)).toHaveLength(1))
    const [call] = stub.callsTo(BLOCK)
    expect(call?.body).toEqual({ symbol: '005930', scope: 'ALL', note: '공시 확인', expect: { profile: 'sim-live' } })
    expectSigned(call)
  })

  it('block_defaults_to_entries_so_stops_keep_working', async () => {
    const { stub, user } = await openDetail({}, { [BLOCK]: done })
    await user.click(screen.getByTestId('btn-block'))
    expect(dialog()).toHaveTextContent('손절·익절과 청산은 막지 않습니다')
    expect(submit()).not.toHaveClass('btn-danger')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(BLOCK)).toHaveLength(1))
    expect(stub.callsTo(BLOCK)[0]?.body).toEqual({ symbol: '005930', scope: 'ENTRY', expect: { profile: 'sim-live' } })
  })

  it('block_all_warns_about_stops', async () => {
    const { user } = await openDetail({}, { [BLOCK]: done })
    await user.click(screen.getByTestId('btn-block'))
    await user.click(screen.getByRole('radio', { name: '전체' }))
    expect(dialog()).toHaveTextContent('손절과 수동 청산도 나가지 않습니다')
    expect(submit()).toHaveClass('btn-danger')
  })

  it('full_block_is_not_narrowed_by_default', async () => {
    const { stub, user } = await openBlock([aBlock({ scope: 'ALL' })])
    expect(scopeNow()).toBe('전체')
    expect(within(dialog()).getByText("이미 '전체' 범위로 차단한 종목입니다")).toBeInTheDocument()
    expect(dialog()).toHaveTextContent('메모를 포함해 아무것도 바뀌지 않습니다')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(BLOCK)).toHaveLength(1))
    expect(stub.callsTo(BLOCK)[0]?.body).toMatchObject({ scope: 'ALL' })
  })

  it('narrowing_a_full_block_says_that_sells_resume', async () => {
    const { stub, user } = await openBlock([aBlock({ scope: 'ALL' })])
    await user.click(screen.getByRole('radio', { name: '신규 진입만' }))
    expect(within(dialog()).getByText('차단 범위가 바뀝니다: 전체 → 신규 진입만').closest('.banner')).toHaveClass('tone-warning')
    expect(dialog()).toHaveTextContent('막아 두었던 손절·익절과 청산이 다시 나갈 수 있습니다')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(BLOCK)).toHaveLength(1))
    expect(stub.callsTo(BLOCK)[0]?.body).toMatchObject({ scope: 'ENTRY' })
  })

  it('widening_an_entry_block_is_named', async () => {
    const { user } = await openBlock([aBlock({ scope: 'ENTRY' })])
    expect(scopeNow()).toBe('신규 진입만')
    await user.click(screen.getByRole('radio', { name: '전체' }))
    expect(dialog()).toHaveTextContent('차단 범위가 바뀝니다: 신규 진입만 → 전체')
    expect(dialog()).not.toHaveTextContent('다시 나갈 수')
  })

  it('automatic_block_is_not_the_operators', async () => {
    // 사유가 다른 차단은 따로 산다. 새로 거는 운영자의 차단이 그것을 바꾸지 않는다.
    await openBlock([aBlock({ reason: 'FOREIGN_ORDER', scope: 'ALL' })])
    expect(scopeNow()).toBe('신규 진입만')
    expect(dialog()).not.toHaveTextContent(/이미|바뀝니다/)
  })

  it('own_block_is_not_read_as_an_earlier_one', async () => {
    const page = await openBlock([], () => new Promise(() => {}))
    await page.user.click(submit())
    await waitFor(() => expect(page.stub.callsTo(BLOCK)).toHaveLength(1))
    await blocksBecome(page, [aBlock({ scope: 'ENTRY' })])
    expect(dialog()).not.toHaveTextContent(/이미|바뀝니다/)
  })

  it('block_set_elsewhere_is_noticed', async () => {
    const page = await openBlock()
    // 텔레그램에서 전체로 막았다. 이대로 보내면 그 차단이 좁아진다.
    await blocksBecome(page, [aBlock({ scope: 'ALL' })])
    expect(dialog()).toHaveTextContent('차단 범위가 바뀝니다: 전체 → 신규 진입만')
  })
})

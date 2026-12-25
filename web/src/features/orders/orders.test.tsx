import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Link, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/schema.ts'
import { aCommandOut, aFill, anApproval, anIntent, anOrder } from '../../test/fixtures/entities.ts'
import { renderWithProviders } from '../../test/render.tsx'
import { apiError, reply, type StubCall, type StubReply, stubApi } from '../../test/stubApi.ts'
import { aBrokerCall, aCancelAction, aDecisionItem, aPresubmitVerdict, aVerdict, INTENT_ID } from './fixtures.ts'
import { OrdersPage } from './index.tsx'

type Order = Schemas['OrderOut']
type IntentDetail = Schemas['IntentDetailOut']

const ORDERS = 'GET /api/orders'
const ORDER = 'GET /api/orders/{id}'
const INTENTS = 'GET /api/intents'
const INTENT = 'GET /api/intents/{id}'
const FILLS = 'GET /api/fills'
const CANCEL = 'POST /api/orders/{id}/cancel'
const CANCEL_ALL = 'POST /api/orders/cancel-all'
const RESOLVE = 'POST /api/orders/{id}/resolve'

const PROFILE = { profile: 'sim-live' }

const live = (over: Partial<Order> = {}) =>
  anOrder({ id: 21, state: 'SUBMITTED', filled_qty: 0, remaining_qty: 10, cancelable: true, closed_at: null, ...over })
const unknown = (over: Partial<Order> = {}) =>
  live({ id: 22, state: 'UNKNOWN', state_reason: 'ambiguous', needs_operator: true, cancelable: false, resolvable: true, ...over })

const pageOf = <T,>(items: T[], next_cursor: string | null = null) => ({ items, next_cursor })
const orderDetail = (over: Partial<Schemas['OrderDetailOut']> = {}): Schemas['OrderDetailOut'] => ({
  order: anOrder(),
  chain: [],
  actions: [],
  fills: [],
  broker_calls: [],
  ...over,
})
const intentDetail = (over: Partial<IntentDetail> = {}): IntentDetail => ({
  intent: anIntent(),
  decision_item: aDecisionItem(),
  verdicts: [aVerdict(), aPresubmitVerdict()],
  approval: null,
  orders: [anOrder()],
  ...over,
})

const Where = () => {
  const { pathname, search } = useLocation()
  return <output aria-label="주소">{pathname + search}</output>
}
const where = () => screen.getByLabelText('주소').textContent

/** 주문 목록과 조치 띠는 같은 경로를 부른다. 띠의 답은 `attention`으로 따로 정한다. */
function renderPage(
  route: string,
  { list = pageOf([]), attention = pageOf([]), ...routes }: { list?: StubReply; attention?: StubReply; [k: string]: StubReply },
) {
  const isStrip = (call: StubCall) => call.query.get('needs_operator') === 'true'
  const answer = (r: StubReply, call: StubCall) => (typeof r === 'function' ? r(call) : r)
  const stub = stubApi({ [ORDERS]: (call: StubCall) => answer(isStrip(call) ? attention : list, call), ...routes })
  const view = renderWithProviders(
    <>
      <Routes>
        <Route path="/orders/:intentId?" element={<OrdersPage />} />
        <Route path="*" element={null} />
      </Routes>
      <Where />
      <Link to="/orders">메뉴의 주문·체결</Link>
    </>,
    { route },
  )
  /** 표가 보낸 조회만. */
  const listCalls = () => stub.callsTo(ORDERS).filter((call) => !isStrip(call))
  const lastList = () => listCalls().at(-1)!.query
  return { stub, listCalls, lastList, ...view }
}

const table = (name: string) => screen.findByRole('table', { name })
const row = (name: RegExp) => screen.getByRole('row', { name })
const cellsOf = (el: HTMLElement) => within(el).getAllByRole('cell').map((c) => c.textContent)
const field = (label: string) => screen.getByLabelText<HTMLInputElement>(label)
const view = (label: '미체결' | '전체') =>
  within(screen.getByRole('radiogroup', { name: '보기' })).getByRole('radio', { name: label })
const dialog = () => screen.getByTestId('confirm-dialog')
const submit = () => screen.getByTestId('confirm-submit')
const panel = (id: number) => screen.findByRole('dialog', { name: `주문 ${id}` })
/** 이름표 옆의 값에 든 시각의 원래 값. */
const instantsOf = (el: HTMLElement, label: string) =>
  [...within(el).getByText(label, { selector: 'dt' }).nextElementSibling!.querySelectorAll('time')].map((t) => t.dateTime)
/** 사슬의 단계 이름을 위에서 아래로. */
const steps = () => screen.getAllByRole('listitem').map((li) => li.querySelector('.font-bold')?.textContent)
const step = (title: RegExp) => screen.getAllByRole('listitem').find((li) => title.test(li.textContent ?? ''))!

/** 명령에는 CSRF 토큰과 멱등 키가 실린다. */
function expectSigned(call: StubCall | undefined) {
  expect(call?.headers.get('X-CSRF-Token')).toBe('csrf-test')
  expect(call?.headers.get('Idempotency-Key')).toMatch(/\S{8,}/)
}

/** 시험이 풀어 줄 때까지 답하지 않는 요청. */
function held() {
  const waiting: ((value: unknown) => void)[] = []
  const answer: StubReply = () => new Promise((resolve) => waiting.push(resolve))
  return {
    answer,
    arrived: () => waitFor(() => expect(waiting).toHaveLength(1)),
    release: (value: unknown) => act(async () => waiting.shift()!(value)),
  }
}

describe('조치 띠', () => {
  it('attention_strip_lists_needs_operator', async () => {
    const { user } = renderPage('/orders?tab=fills', {
      attention: pageOf([unknown(), unknown({ id: 23, name: '사아중공업', side: 'SELL', qty: 40 })]),
      [FILLS]: pageOf([]),
      [ORDER]: orderDetail({ order: unknown({ id: 23 }) }),
    })
    const strip = await screen.findByTestId('attention-strip')
    expect(strip).toHaveClass('tone-serious')
    expect(strip).toHaveTextContent('운영자 조치가 필요한 주문 2건')
    expect(within(strip).getAllByRole('link').map((a) => a.textContent)).toEqual([
      '주문 22 · 가나전자 매수 10주 · 상태 미상',
      '주문 23 · 사아중공업 매도 40주 · 상태 미상',
    ])
    await user.click(within(strip).getByRole('link', { name: /주문 23/ }))
    expect(await panel(23)).toBeInTheDocument()
    expect(where()).toBe('/orders?tab=fills&order=23')
  })

  it('strip_is_absent_when_nothing_needs_attention', async () => {
    renderPage('/orders', { list: pageOf([live()]) })
    await table('주문 목록')
    expect(screen.queryByTestId('attention-strip')).toBeNull()
    expect(screen.queryByText(/조치가 필요한 주문/)).toBeNull()
  })

  it('strip_says_when_there_are_more', async () => {
    renderPage('/orders', { attention: pageOf([unknown()], 'c2') })
    expect(await screen.findByText('운영자 조치가 필요한 주문 1건 이상')).toBeInTheDocument()
  })

  it('strip_failure_is_not_shown_as_none', async () => {
    let up = false
    const { user } = renderPage('/orders', {
      list: pageOf([live()]),
      attention: () => (up ? pageOf([unknown()]) : apiError(503, 'ledger_unavailable')),
    })
    expect(await screen.findByText('조치가 필요한 주문이 있는지 확인하지 못했습니다')).toBeInTheDocument()
    up = true
    await user.click(screen.getByRole('button', { name: '다시 시도' }))
    expect(await screen.findByTestId('attention-strip')).toBeInTheDocument()
  })

  it('strip_failure_stays_while_reading_again', async () => {
    const slow = held()
    let first = true
    const { queryClient } = renderPage('/orders', {
      list: pageOf([live()]),
      attention: () => {
        if (!first) return (slow.answer as () => unknown)()
        first = false
        return apiError(503, 'ledger_unavailable')
      },
    })
    const failure = '조치가 필요한 주문이 있는지 확인하지 못했습니다'
    expect(await screen.findByText(failure)).toBeInTheDocument()
    // 폴링이 다시 읽기 시작해도 답이 올 때까지 사라지지 않는다.
    act(() => void queryClient.refetchQueries({ queryKey: ['orders'] }))
    await slow.arrived()
    expect(screen.getByText(failure)).toBeInTheDocument()
    await slow.release(pageOf([]))
    await waitFor(() => expect(screen.queryByText(failure)).toBeNull())
  })

  it('strip_that_could_not_be_reread_is_not_trusted', async () => {
    let down = false
    const { queryClient } = renderPage('/orders', {
      list: pageOf([live()]),
      attention: () => (down ? apiError(503, 'ledger_unavailable') : pageOf([])),
    })
    await table('주문 목록')
    down = true
    await act(() => queryClient.refetchQueries({ queryKey: ['orders'] }))
    expect(await screen.findByText('조치가 필요한 주문이 있는지 확인하지 못했습니다')).toBeInTheDocument()
  })

  it('strip_marks_a_list_it_could_not_refresh', async () => {
    let down = false
    const { queryClient } = renderPage('/orders', {
      list: pageOf([live()]),
      attention: () => (down ? apiError(503, 'ledger_unavailable') : pageOf([unknown()])),
    })
    const strip = await screen.findByTestId('attention-strip')
    expect(within(strip).queryByText('갱신 실패')).toBeNull()
    down = true
    await act(() => queryClient.refetchQueries({ queryKey: ['orders'] }))
    // 마지막으로 읽은 것은 지우지 않는다. 이미 풀렸을 수도, 더 늘었을 수도 있다고 알린다.
    expect(await within(strip).findByText('갱신 실패')).toHaveClass('tone-warning')
    expect(within(strip).getByRole('link', { name: /주문 22/ })).toBeInTheDocument()
    down = false
    await act(() => queryClient.refetchQueries({ queryKey: ['orders'] }))
    await waitFor(() => expect(within(strip).queryByText('갱신 실패')).toBeNull())
  })
})

describe('주문 목록', () => {
  it('order_row_columns', async () => {
    renderPage('/orders', {
      list: pageOf([
        live({ side: 'SELL', purpose: 'EXIT_PROTECTIVE', qty: 10, filled_qty: 4, state: 'PARTIALLY_FILLED' }),
        unknown({ name: '나다화학', order_type: 'MARKET', limit_price: null, avg_fill_price: null }),
      ]),
    })
    const head = within(await table('주문 목록')).getAllByRole('columnheader').map((h) => h.textContent)
    expect(head).toEqual(
      ['시각', '종목', '매수·매도', '유형', '수량', '지정가', '체결', '평균 체결가', '상태', '사유', '목적', '조치'],
    )
    expect(cellsOf(row(/가나전자/))).toEqual([
      '09:10:002026-12-23 · #21', '가나전자005930', '매도', '지정가', '10주', '71,600', '4/10', '71,200',
      '부분 체결', '—', '보호 청산', '취소',
    ])
    expect(cellsOf(row(/나다화학/)).slice(3)).toEqual([
      '시장가', '10주', '—', '0/10', '—', '상태 미상조치 필요', '응답 모호', '진입', '해소',
    ])
  })

  it('live_and_states_never_sent_together', async () => {
    // 주소에 상태가 남아 있어도 미체결 보기에서는 보내지 않는다.
    const { user, listCalls, lastList } = renderPage('/orders?state=FILLED', { list: pageOf([live()]) })
    await table('주문 목록')
    expect(lastList().get('live')).toBe('true')
    expect(lastList().has('states')).toBe(false)
    expect(screen.queryByRole('group', { name: '상태' })).toBeNull()

    await user.click(view('전체'))
    await waitFor(() => expect(lastList().getAll('states')).toEqual(['FILLED']))
    await user.click(screen.getByRole('button', { name: '취소됨' }))
    await waitFor(() => expect(lastList().getAll('states')).toEqual(['FILLED', 'CANCELED']))
    await user.click(view('미체결'))
    await waitFor(() => expect(view('미체결')).toBeChecked())
    expect(listCalls().filter((c) => c.query.has('live') && c.query.has('states'))).toEqual([])
    expect(listCalls().filter((c) => !c.query.has('live') && !c.query.has('states'))).toEqual([])
  })

  it('cancel_only_if_cancelable', async () => {
    // 상태가 같아도 서버가 준 값만 따른다.
    renderPage('/orders', {
      list: pageOf([live({ id: 21, cancelable: true }), live({ id: 24, cancelable: false }), unknown({ cancelable: true })]),
    })
    await table('주문 목록')
    expect(screen.getAllByTestId('btn-cancel-order').map((b) => b.getAttribute('aria-label'))).toEqual(
      ['주문 21 취소', '주문 22 취소'],
    )
  })

  it('resolve_only_if_resolvable', async () => {
    renderPage('/orders', {
      list: pageOf([unknown({ id: 22, resolvable: true }), unknown({ id: 25, resolvable: false, cancelable: true })]),
    })
    await table('주문 목록')
    expect(screen.getAllByTestId('btn-resolve-order').map((b) => b.getAttribute('aria-label'))).toEqual(['주문 22 해소'])
    // 버튼이 없어도 사람이 봐야 한다는 표시는 남는다.
    expect(row(/#25/)).toHaveClass('tone-serious')
    expect(within(row(/#25/)).getByText('조치 필요')).toBeInTheDocument()
  })

  it('unknown_state_is_critical_chip', async () => {
    renderPage('/orders', { list: pageOf([unknown(), live()]) })
    await table('주문 목록')
    const chip = within(row(/#22/)).getByText('상태 미상')
    expect(chip).toHaveClass('chip', 'tone-critical')
    // 색만으로 말하지 않는다.
    expect(chip.querySelector('svg')).not.toBeNull()
    expect(within(row(/#21/)).getByText('접수')).not.toHaveClass('tone-critical')
  })

  it('filter_change_resets_cursor', async () => {
    const { user, lastList } = renderPage('/orders?show=all', {
      list: (call: StubCall) => {
        const second = call.query.get('cursor') === 'c2'
        return pageOf([live({ id: second ? 5 : 21 })], second ? null : 'c2')
      },
    })
    await table('주문 목록')
    await user.click(screen.getByTestId('pager-next'))
    expect(await screen.findByText('2쪽')).toBeInTheDocument()
    await waitFor(() => expect(row(/#5/)).toBeInTheDocument())
    expect(lastList().get('cursor')).toBe('c2')

    await user.selectOptions(field('매매 방향'), '매도')
    await waitFor(() => expect(lastList().get('side')).toBe('SELL'))
    expect(lastList().has('cursor')).toBe(false)
    expect(await screen.findByText('1쪽')).toBeInTheDocument()
  })

  it('next_page_waits_for_the_new_filter', async () => {
    const slow = held()
    const { user, listCalls } = renderPage('/orders?show=all', {
      list: (call: StubCall) => (call.query.has('side') ? (slow.answer as () => unknown)() : pageOf([live()], 'old-cursor')),
    })
    await table('주문 목록')
    expect(screen.getByTestId('pager-next')).toBeEnabled()
    await user.selectOptions(field('매매 방향'), '매도')
    // 앞 조건의 행은 남아 있지만 그 커서로는 넘어가지 않는다.
    await waitFor(() => expect(screen.getByTestId('pager-next')).toBeDisabled())
    expect(row(/#21/)).toBeInTheDocument()
    await slow.release(pageOf([live({ id: 30 })], 'new-cursor'))
    await waitFor(() => expect(screen.getByTestId('pager-next')).toBeEnabled())
    expect(listCalls().some((c) => c.query.get('cursor') === 'old-cursor')).toBe(false)
  })

  it('half_typed_filters_are_not_sent', async () => {
    const { user, listCalls, lastList } = renderPage('/orders?show=all', { list: pageOf([live()]) })
    await table('주문 목록')
    await user.type(field('종목 코드(6자리)'), '0126z')
    expect(field('종목 코드(6자리)')).toHaveValue('0126Z')
    expect(where()).toBe('/orders?show=all')
    await user.type(field('종목 코드(6자리)'), '0')
    await waitFor(() => expect(lastList().get('symbol')).toBe('0126Z0'))
    // 브라우저는 연도를 치는 동안에도 온전한 모양의 값을 준다.
    fireEvent.change(field('거래일'), { target: { value: '0002-12-23' } })
    expect(field('거래일')).toHaveValue('0002-12-23')
    expect(where()).toBe('/orders?show=all&symbol=0126Z0')
    fireEvent.change(field('거래일'), { target: { value: '2026-12-23' } })
    await waitFor(() => expect(lastList().get('trade_date')).toBe('2026-12-23'))
    expect(new Set(listCalls().map((c) => c.query.get('symbol')))).toEqual(new Set([null, '0126Z0']))
    expect(new Set(listCalls().map((c) => c.query.get('trade_date')))).toEqual(new Set([null, '2026-12-23']))
    expect(where()).toBe('/orders?show=all&symbol=0126Z0&date=2026-12-23')
  })

  it('short_symbol_explains_itself_after_leaving', async () => {
    const { user, listCalls } = renderPage('/orders?show=all', { list: pageOf([live()]) })
    await table('주문 목록')
    const symbol = field('종목 코드(6자리)')
    await user.type(symbol, '가나전자')
    expect(symbol).toBeValid()
    await user.tab()
    expect(symbol).toBeInvalid()
    expect(symbol).toHaveAccessibleDescription('6자리를 적으세요')
    expect(listCalls().every((c) => !c.query.has('symbol'))).toBe(true)
    // 고치려고 돌아오면 거두고, 비우고 떠나면 탓하지 않는다.
    await user.click(symbol)
    expect(symbol).toBeValid()
    await user.clear(symbol)
    await user.tab()
    expect(symbol).toBeValid()
  })

  it('deleting_a_character_only_lifts_the_filter', async () => {
    const { user, lastList } = renderPage('/orders?show=all&symbol=005930', { list: pageOf([live()]) })
    await table('주문 목록')
    await user.type(field('종목 코드(6자리)'), '{Backspace}')
    await waitFor(() => expect(lastList().has('symbol')).toBe(false))
    expect(field('종목 코드(6자리)')).toHaveValue('00593')
  })

  it('reset_clears_url_and_half_typed_text', async () => {
    const { user, lastList } = renderPage('/orders?show=all&side=SELL&state=FILLED', { list: pageOf([]) })
    expect(await screen.findByText('조건에 맞는 주문이 없습니다')).toBeInTheDocument()
    await user.type(field('종목 코드(6자리)'), '005')
    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    await waitFor(() => expect(where()).toBe('/orders?show=all'))
    expect(field('종목 코드(6자리)')).toHaveValue('')
    expect([...lastList().keys()]).toEqual(['limit'])
    expect(await screen.findByText('아직 낸 주문이 없습니다')).toBeInTheDocument()
  })

  it('fields_follow_the_address', async () => {
    const { user, lastList } = renderPage('/orders?show=all&symbol=005930&side=SELL&date=2026-12-23', {
      list: pageOf([live()]),
    })
    await table('주문 목록')
    const values = () => ['종목 코드(6자리)', '매매 방향', '거래일'].map((label) => field(label).value)
    expect(values()).toEqual(['005930', 'SELL', '2026-12-23'])
    expect(['symbol', 'side', 'trade_date'].map((name) => lastList().get(name))).toEqual(values())
    await user.click(screen.getByRole('link', { name: '메뉴의 주문·체결' }))
    expect(values()).toEqual(['', '', ''])
    await waitFor(() => expect(lastList().toString()).toBe('live=true&limit=50'))
  })

  it('unusable_url_values_are_ignored', async () => {
    const { lastList } = renderPage('/orders?tab=nope&show=all&state=WHAT,FILLED&side=UP&symbol=1&date=never', {
      list: pageOf([live()]),
    })
    await table('주문 목록')
    expect(screen.getByTestId('tab-orders')).toHaveAttribute('aria-selected', 'true')
    expect(lastList().toString()).toBe('states=FILLED&limit=50')
  })

  it.each(['2026-02-31', '2026-13-45', '2026-00-10'])('impossible_date_is_ignored (%s)', async (date) => {
    // 서버는 달력에 없는 날을 422로 거절한다. 칸은 빈칸인데 목록은 오류인 화면이 된다.
    const { lastList } = renderPage(`/orders?show=all&date=${date}`, { list: pageOf([live()]) })
    await table('주문 목록')
    expect(field('거래일')).toHaveValue('')
    expect(lastList().toString()).toBe('limit=50')
  })

  it('emptied_later_page_leads_back', async () => {
    const { user } = renderPage('/orders?show=all', {
      list: (call: StubCall) => (call.query.get('cursor') === 'c2' ? pageOf([]) : pageOf([live()], 'c2')),
    })
    await table('주문 목록')
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(screen.queryByRole('row', { name: /#21/ })).toBeNull())
    // 주문이 없는 것이 아니라 이 쪽이 비었다. 돌아갈 단추를 남긴다.
    expect(screen.queryByText('아직 낸 주문이 없습니다')).toBeNull()
    await user.click(screen.getByTestId('pager-prev'))
    expect(await screen.findByRole('row', { name: /#21/ })).toBeInTheDocument()
  })

  it('no_live_orders_leads_to_all', async () => {
    const { user } = renderPage('/orders', { list: pageOf([]) })
    expect(await screen.findByText('미체결 주문이 없습니다')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '전체 보기' }))
    expect(where()).toBe('/orders?show=all')
  })

  it('list_error_keeps_the_tabs', async () => {
    renderPage('/orders', { list: apiError(503, 'ledger_unavailable') })
    expect(await screen.findByTestId('query-error')).toBeInTheDocument()
    expect(screen.getByTestId('tab-intents')).toBeInTheDocument()
  })
})

describe('주문 명령', () => {
  it('cancel_confirms_then_posts', async () => {
    const { stub, user } = renderPage('/orders', {
      list: pageOf([live({ filled_qty: 4, remaining_qty: 6, state: 'PARTIALLY_FILLED' })]),
      [CANCEL]: reply(200, aCommandOut({ type: 'order.cancel', result: { action_state: 'CONFIRMED' } })),
    })
    await table('주문 목록')
    await user.click(screen.getByTestId('btn-cancel-order'))
    expect(dialog()).toHaveTextContent('주문 21: 가나전자 매수 10주, 71,600원')
    expect(dialog()).toHaveTextContent('미체결 6주의 취소를 요청합니다')
    expect(stub.callsTo(CANCEL)).toHaveLength(0)
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(CANCEL)).toHaveLength(1))
    const [call] = stub.callsTo(CANCEL)
    expect(call?.path).toBe('/api/orders/21/cancel')
    expect(call?.body).toEqual({ expect: PROFILE })
    expectSigned(call)
  })

  it('cancel_can_be_backed_out', async () => {
    const { stub, user } = renderPage('/orders', { list: pageOf([live()]) })
    await table('주문 목록')
    await user.click(screen.getByTestId('btn-cancel-order'))
    await user.click(screen.getByTestId('confirm-cancel'))
    expect(screen.queryByTestId('confirm-dialog')).toBeNull()
    expect(stub.callsTo(CANCEL)).toHaveLength(0)
    // 행의 버튼은 행을 누른 것으로 치지 않는다.
    expect(where()).toBe('/orders')
  })

  it('dialog_outlives_its_row', async () => {
    let filled = false
    const { user, queryClient } = renderPage('/orders', { list: () => pageOf(filled ? [] : [live()]) })
    await table('주문 목록')
    await user.click(screen.getByTestId('btn-cancel-order'))
    filled = true
    await act(() => queryClient.invalidateQueries({ queryKey: ['orders'] }))
    expect(await screen.findByText('미체결 주문이 없습니다')).toBeInTheDocument()
    expect(dialog()).toHaveTextContent('주문 21')
  })

  it('cancel_all_posts_scope', async () => {
    const { stub, user } = renderPage('/orders', {
      [CANCEL_ALL]: reply(200, aCommandOut({ type: 'order.cancel_all', result: { requested: 2, confirmed: 2 } })),
    })
    await screen.findByText('미체결 주문이 없습니다')
    await user.click(screen.getByTestId('btn-cancel-all'))
    expect(screen.getByRole('radio', { name: '전체 미체결' })).toBeChecked()
    expect(dialog()).toHaveTextContent('손절과 청산을 위해 낸 매도 주문도 함께 취소합니다')
    expect(dialog()).toHaveTextContent('발동한 손절·익절은 잠시 뒤 새 주문으로 다시 나갈 수 있습니다')
    expect(dialog()).toHaveTextContent('아직 주문을 내지 않은 의도와 승인 대기도 같은 범위에서 취소합니다')
    await user.click(screen.getByRole('radio', { name: '진입 주문만' }))
    expect(dialog()).toHaveTextContent('매도 주문은 그대로 둡니다')
    expect(dialog()).not.toHaveTextContent('다시 나갈 수')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(CANCEL_ALL)).toHaveLength(1))
    expect(stub.callsTo(CANCEL_ALL)[0]?.body).toEqual({ scope: 'entries', expect: PROFILE })
    expectSigned(stub.callsTo(CANCEL_ALL)[0])
  })

  async function openResolve(order: Partial<Order> = {}) {
    const page = renderPage('/orders', {
      list: pageOf([unknown(order)]),
      [RESOLVE]: reply(200, aCommandOut({ type: 'order.resolve_unknown', result: { order_state: 'SUBMITTED' } })),
    })
    await table('주문 목록')
    await page.user.click(screen.getByTestId('btn-resolve-order'))
    return page
  }

  it('resolve_adopt_requires_order_no', async () => {
    const { stub, user } = await openResolve()
    expect(screen.getByRole('radio', { name: '브로커 주문으로 채택' })).toBeChecked()
    expect(submit()).toBeDisabled()
    await user.type(field('브로커 주문번호'), '   ')
    expect(submit()).toBeDisabled()
    await user.type(field('브로커 주문번호'), '0000122 ')
    expect(submit()).toBeEnabled()
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(RESOLVE)).toHaveLength(1))
    expect(stub.callsTo(RESOLVE)[0]?.path).toBe('/api/orders/22/resolve')
    expect(stub.callsTo(RESOLVE)[0]?.body).toEqual({ action: 'adopt', broker_order_no: '0000122', expect: PROFILE })
    expectSigned(stub.callsTo(RESOLVE)[0])
  })

  it('resolve_declare_absent_posts', async () => {
    // 번호가 채워져 있었어도 없음 확정에는 싣지 않는다.
    const { stub, user } = await openResolve({ hint_order_no: '0000122' })
    await user.click(screen.getByRole('radio', { name: '브로커에 없음으로 확정' }))
    expect(screen.queryByLabelText('브로커 주문번호')).toBeNull()
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(RESOLVE)).toHaveLength(1))
    expect(stub.callsTo(RESOLVE)[0]?.body).toEqual({ action: 'declare_absent', expect: PROFILE })
    expectSigned(stub.callsTo(RESOLVE)[0])
  })

  it('resolve_names_the_order_to_look_for', async () => {
    // 브로커의 주문 내역에서 같은 주문을 찾으려면 종목과 수량과 가격이 있어야 한다.
    const { user } = await openResolve({ name: '사아중공업', side: 'SELL', qty: 40, limit_price: 9_900 })
    expect(dialog()).toHaveTextContent('주문 22: 사아중공업 매도 40주, 9,900원')
    expect(submit()).not.toHaveClass('btn-danger')
    await user.click(screen.getByRole('radio', { name: '브로커에 없음으로 확정' }))
    expect(dialog()).toHaveTextContent('주문 22: 사아중공업 매도 40주, 9,900원')
    expect(submit()).toHaveClass('btn-danger')
  })

  it('resolve_offers_the_number_seen_in_the_response', async () => {
    await openResolve({ hint_order_no: '0000122' })
    expect(field('브로커 주문번호')).toHaveValue('0000122')
    expect(submit()).toBeEnabled()
  })
})

describe('의도 목록', () => {
  it('intent_filters_go_to_the_server', async () => {
    const { stub, user } = renderPage('/orders?tab=intents&istate=RISK_REJECTED', { [INTENTS]: pageOf([anIntent()]) })
    await table('의도 목록')
    await user.selectOptions(field('목적'), '보호 청산')
    await waitFor(() =>
      expect(stub.callsTo(INTENTS).at(-1)?.query.toString()).toBe('states=RISK_REJECTED&purposes=EXIT_PROTECTIVE&limit=50'),
    )
  })

  it('intent_row_says_what_risk_did', async () => {
    renderPage('/orders?tab=intents', {
      [INTENTS]: pageOf([
        anIntent({ intent_id: 'int:1', name: '줄임', requested_qty: 12, qty: 10 }),
        anIntent({
          intent_id: 'int:2', name: '거절', state: 'RISK_REJECTED', state_reason: 'B14', result: null, qty: 0, filled_qty: 0, n_orders: 0,
        }),
        anIntent({ intent_id: 'int:3', name: '그대로', requested_qty: null, qty: 7 }),
        anIntent({ intent_id: 'int:4', name: '같음', requested_qty: 7, qty: 7 }),
      ]),
    })
    await table('의도 목록')
    expect(cellsOf(row(/줄임/)).slice(4, 10)).toEqual(['완료', '전량 체결', '주문 사슬 종료', '요청 12 → 10주', '10주', '1'])
    expect(cellsOf(row(/거절/)).slice(4, 10)).toEqual(['리스크 거절', '—', 'B14 스프레드', '요청 12 → 0주', '0주', '0'])
    expect(cellsOf(row(/그대로/))[7]).toBe('7주')
    expect(cellsOf(row(/같음/))[7]).toBe('7주')
  })

  it('intent_row_marks_what_needs_an_operator', async () => {
    renderPage('/orders?tab=intents', {
      [INTENTS]: pageOf([
        anIntent({ intent_id: 'int:1', name: '막힘', state: 'SUBMITTING', result: null, needs_operator: true }),
        anIntent({ intent_id: 'int:2', name: '보통', needs_operator: false }),
      ]),
    })
    await table('의도 목록')
    expect(within(row(/막힘/)).getByText('조치 필요')).toBeInTheDocument()
    expect(row(/막힘/)).toHaveClass('tone-serious')
    expect(within(row(/보통/)).queryByText('조치 필요')).toBeNull()
  })

  it('intent_row_opens_detail_and_back_keeps_filters', async () => {
    const { user } = renderPage('/orders?tab=intents&purpose=ENTRY', {
      [INTENTS]: pageOf([anIntent()]),
      [INTENT]: intentDetail(),
    })
    await user.click(within(await table('의도 목록')).getByRole('link', { name: /09:10:00/ }))
    expect(await screen.findByTestId('detail-intent')).toBeInTheDocument()
    expect(where()).toBe(`/orders/${INTENT_ID}?tab=intents&purpose=ENTRY`)
    await user.click(screen.getByRole('link', { name: '목록으로' }))
    expect(where()).toBe('/orders?tab=intents&purpose=ENTRY')
  })
})

describe('체결 목록', () => {
  it('fills_estimated_marks', async () => {
    renderPage('/orders?tab=fills', {
      [FILLS]: pageOf([
        aFill({ id: 1, name: '추정행', price_estimated: true, fee_tax_source: 'estimated', side: 'SELL', tax_krw: 1_424, realized_pnl_krw: 2_400 }),
        aFill({ id: 2, name: '확정행', price_estimated: false, fee_tax_source: 'broker' }),
        aFill({ id: 3, name: '모름행', price: null, price_estimated: true, fee_krw: 0, fee_tax_source: 'missing' }),
      ]),
    })
    const head = within(await table('체결 목록')).getAllByRole('columnheader').map((h) => h.textContent)
    expect(head.slice(3)).toEqual(['수량', '가격', '금액', '수수료', '세금', '실현 손익', '종류', '출처'])
    expect(cellsOf(row(/추정행/)).slice(3, 9)).toEqual(['10주', '71,200추정', '712,000원', '107원추정', '1,424원추정', '▲+2,400원'])
    expect(cellsOf(row(/확정행/)).slice(3, 9)).toEqual(['10주', '71,200', '712,000원', '107원', '0원', '—'])
    // 요율을 몰라 기장하지 못한 비용은 0원이 아니다.
    expect(cellsOf(row(/모름행/)).slice(4, 8)).toEqual(['—', '712,000원', '—', '—'])
  })

  it('adjustment_row_is_a_difference', async () => {
    renderPage('/orders?tab=fills', {
      [FILLS]: pageOf([aFill({ kind: 'ADJ', source: 'eod_audit', qty: 0, amount_krw: -1_000, fee_krw: 3, fee_tax_source: 'broker' })]),
    })
    await table('체결 목록')
    expect(cellsOf(row(/가나전자/)).slice(3, 8)).toEqual(['—', '71,200', '−1,000원', '+3원', '0원'])
  })

  it('fill_filters_go_to_the_server', async () => {
    const { stub } = renderPage('/orders?tab=fills&symbol=005930&side=SELL&date=2026-12-23', { [FILLS]: pageOf([aFill()]) })
    await table('체결 목록')
    expect(stub.callsTo(FILLS).map((c) => c.query.toString())).toEqual(
      ['symbol=005930&side=SELL&trade_date=2026-12-23&limit=50'],
    )
  })

  it('fill_row_opens_its_order', async () => {
    const { user } = renderPage('/orders?tab=fills', { [FILLS]: pageOf([aFill()]), [ORDER]: orderDetail() })
    await user.click(within(await table('체결 목록')).getByRole('link', { name: /09:10:01/ }))
    expect(await panel(17)).toBeInTheDocument()
    expect(where()).toBe('/orders?tab=fills&order=17')
  })
})

describe('주문 창', () => {
  it('order_panel_opens_from_query', async () => {
    const { stub, user } = renderPage('/orders?show=all&order=17', {
      list: pageOf([]),
      [ORDER]: orderDetail({
        order: anOrder({ qty: 10, filled_qty: 6, remaining_qty: 0, canceled_qty: 4, state: 'CANCELED', replaces_order_id: 16 }),
        fills: [aFill({ qty: 6 })],
        actions: [aCancelAction()],
      }),
    })
    const drawer = within(await panel(17))
    expect(await drawer.findByText('6 / 0 / 4')).toBeInTheDocument()
    expect(stub.callsTo(ORDER).map((c) => c.path)).toEqual(['/api/orders/17'])
    expect(cellsOf(within(drawer.getByRole('table', { name: '이 주문의 체결' })).getAllByRole('row')[1]!)[1]).toBe('6주')
    const attempt = within(drawer.getByRole('table', { name: '취소 시도' })).getAllByRole('row')[1]!
    expect(cellsOf(attempt).slice(1)).toEqual(['1', '유효 시간 경과', '확인됨', '0'])
    expect(drawer.getByText('이 주문으로 브로커를 부른 기록이 없습니다')).toBeInTheDocument()
    expect(drawer.getByRole('link', { name: '주문 16' })).toHaveAttribute('href', '/orders?show=all&order=16')
    expect(drawer.getByRole('link', { name: '의도 보기' })).toHaveAttribute('href', `/orders/${INTENT_ID}?show=all`)

    await user.click(drawer.getByRole('button', { name: '창 닫기' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(where()).toBe('/orders?show=all')
  })

  it('panel_times_keep_the_instant', async () => {
    const order = anOrder({
      created_at: '2026-12-23T00:10:01Z',
      sent_at: '2026-12-23T00:10:02.050000Z',
      acked_at: null,
      closed_at: '2026-12-23T00:10:04Z',
    })
    renderPage('/orders?order=17', { [ORDER]: orderDetail({ order, broker_calls: [aBrokerCall()] }) })
    const drawer = await panel(17)
    await within(drawer).findByText('만든 시각')
    expect(instantsOf(drawer, '만든 시각')).toEqual(['2026-12-23T00:10:01Z'])
    expect(instantsOf(drawer, '전송 / 접수')).toEqual(['2026-12-23T00:10:02.050000Z'])
    expect(instantsOf(drawer, '끝난 시각')).toEqual(['2026-12-23T00:10:04Z'])
    // 줄여 적은 시각은 날짜를 풍선 도움말에 둔다. 아직 없는 시각은 비워 둔다.
    const value = within(drawer).getByText('전송 / 접수').nextElementSibling!
    expect(value.textContent).toBe('09:10:02 / —')
    expect(value.querySelector('time')).toHaveAttribute('title', '2026-12-23 09:10:02')
    expect(drawer.querySelector('summary time')).toHaveAttribute('datetime', aBrokerCall().at)
  })

  it('order_row_opens_the_panel', async () => {
    const { user } = renderPage('/orders', { list: pageOf([live()]), [ORDER]: orderDetail({ order: live() }) })
    await user.click(within(await table('주문 목록')).getByRole('link', { name: /09:10:00/ }))
    expect(await panel(21)).toBeInTheDocument()
    expect(where()).toBe('/orders?order=21')
  })

  it('cancel_from_the_panel_keeps_it_open', async () => {
    const { user } = renderPage('/orders?order=21', { [ORDER]: orderDetail({ order: live() }) })
    const drawer = await panel(21)
    await user.click(await within(drawer).findByTestId('btn-cancel-order'))
    // 확인 창은 주문 창 안이 아니라 나란히 있다. 안에 있으면 창을 닫는 Esc가 둘 다 닫는다.
    expect(drawer).not.toContainElement(dialog())
    await user.click(screen.getByTestId('confirm-cancel'))
    expect(drawer).toBeInTheDocument()
  })

  it('number_seen_in_an_unsure_response_is_not_the_accepted_one', async () => {
    const order = unknown({ broker_order_no: null, hint_order_no: '0000122' })
    renderPage('/orders?order=22', { [ORDER]: orderDetail({ order }) })
    const drawer = within(await panel(22))
    const valueOf = (label: string) => drawer.getByText(label, { selector: 'dt' }).nextElementSibling
    expect(await drawer.findByText('응답에서 본 번호')).toBeInTheDocument()
    expect(valueOf('응답에서 본 번호')).toHaveTextContent('0000122')
    expect(valueOf('브로커 주문번호')).toHaveTextContent('—')
  })

  it('missing_order_is_not_an_error', async () => {
    renderPage('/orders?order=999', { [ORDER]: apiError(404, 'not_found') })
    const drawer = within(await panel(999))
    expect(await drawer.findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(drawer.queryByTestId('query-error')).toBeNull()
  })

  it.each(['abc', '0', '-3', '1.5', '17;1'])('unusable_order_number_opens_nothing (%s)', async (raw) => {
    const { stub } = renderPage(`/orders?order=${raw}`, { list: pageOf([live()]) })
    await table('주문 목록')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(stub.callsTo(ORDER)).toHaveLength(0)
  })

  it('broker_call_bodies_text_only', async () => {
    const request = '{"qty": "10", "note": "<b>굵게</b>"}'
    const response = '<img src="x" alt="침입"><a href="https://example.test">누르기</a>'
    renderPage('/orders?order=17', {
      [ORDER]: orderDetail({
        broker_calls: [
          aBrokerCall({ request_json: request, response_text: response }),
          aBrokerCall({ id: 902, delivery: 'AMBIGUOUS', http_status: null, broker_code: null, error_kind: 'timeout', response_text: null }),
        ],
      }),
    })
    const drawer = within(await panel(17))
    // 브로커가 준 글은 마크업으로 풀리지 않고 받은 글자 그대로 보인다.
    expect(await drawer.findByText(request)).toBeInTheDocument()
    expect(drawer.getByText(response)).toBeInTheDocument()
    expect(drawer.queryByAltText('침입')).toBeNull()
    expect(drawer.queryByRole('link', { name: '누르기' })).toBeNull()
    expect(drawer.getByText('모호')).toHaveClass('tone-warning')
    expect(drawer.getByText('timeout')).toBeInTheDocument()
  })
})

describe('의도 상세', () => {
  const open = async (over: Partial<IntentDetail> = {}, route = `/orders/${INTENT_ID}`) => {
    const page = renderPage(route, { [INTENT]: intentDetail(over) })
    await screen.findByTestId('detail-intent')
    return page
  }

  it('intent_chain_order', async () => {
    const { stub } = await open({
      approval: anApproval({ status: 'approved', resolved_at: '2026-12-23T00:11:00Z', resolved_by: 'operator' }),
      orders: [anOrder({ id: 17, seq: 1 }), anOrder({ id: 18, seq: 2 })],
    })
    expect(steps()).toEqual([
      '의도',
      '판단 항목',
      '리스크 판정(사전 심사)',
      '리스크 판정(전송 직전)',
      '승인',
      '1번째 주문 — 주문 17',
      '2번째 주문 — 주문 18',
      '결과',
    ])
    expect(decodeURIComponent(stub.callsTo(INTENT)[0]!.path)).toBe(`/api/intents/${INTENT_ID}`)
    expect(step(/^의도/)).toHaveTextContent('거래량을 동반한 상승 추세가 이어져 분할 진입한다.')
    expect(step(/^판단 항목/)).toHaveTextContent('근거돌파, 거래량')
    expect(step(/^승인/)).toHaveTextContent('상태승인요청2026-12-23 09:10:00')
    expect(step(/^승인/)).toHaveTextContent('처리자operator')
    expect(step(/^결과/)).toHaveTextContent('체결 금액712,000원')
  })

  it('chain_times_keep_the_instant', async () => {
    const at = { requested_at: '2026-12-23T00:10:05Z', expires_at: '2026-12-23T00:15:05Z', resolved_at: '2026-12-23T00:11:05Z' }
    await open({ approval: anApproval({ status: 'approved', resolved_by: 'operator', ...at }) })
    expect(instantsOf(step(/^의도/), '유효 시한')).toEqual([anIntent().valid_until])
    expect(instantsOf(step(/^승인/), '요청')).toEqual([at.requested_at])
    expect(instantsOf(step(/^승인/), '만료')).toEqual([at.expires_at])
    expect(instantsOf(step(/^승인/), '처리')).toEqual([at.resolved_at])
    expect(screen.getByRole('heading', { level: 1 }).parentElement).toHaveTextContent('진입 · 2026-12-23 09:10:00')
  })

  it('intent_without_approval', async () => {
    await open({ approval: null })
    expect(steps()).toContain('승인 불필요')
    expect(steps()).not.toContain('승인')
  })

  it('required_approval_without_record_is_flagged', async () => {
    await open({ intent: anIntent({ requires_approval: true }), approval: null })
    expect(steps()).not.toContain('승인 불필요')
    expect(step(/^승인/)).toHaveTextContent('승인 요청의 기록이 없습니다')
  })

  it('verdict_shows_what_changed_first', async () => {
    const { user } = await open({ verdicts: [aVerdict()] })
    const gate = within(step(/^리스크 판정/))
    expect(gate.getByText('축소 통과')).toHaveClass('tone-warning')
    expect(gate.getByText('규칙 28개: 통과 25 · 조정 1 · 축소 1 · 해당 없음 1')).toBeInTheDocument()
    const rules = gate.getByRole('table', { name: '사전 심사 규칙' })
    const names = () => within(rules).getAllByRole('row').slice(1).map((r) => cellsOf(r)[0])
    expect(names()).toEqual(['B20 손절 폭', 'B30 수량 산정'])
    // 사람이 읽을 문장을 앞세우고 원인 코드는 뒤에 둔다.
    expect(cellsOf(within(rules).getAllByRole('row')[1]!)[4]).toBe('손절 폭이 최소보다 좁아 1.5%로 넓혔다.stop_widened')
    await user.click(gate.getByRole('button', { name: '모든 규칙 보기' }))
    expect(names()).toHaveLength(28)
    await user.click(gate.getByRole('button', { name: '걸린 규칙만 보기' }))
    expect(names()).toHaveLength(2)
  })

  it('verdict_says_what_set_the_size_and_what_it_stopped', async () => {
    await open({ verdicts: [aVerdict({ size_binding: 'weight', halt_reason: 'daily_loss' })] })
    expect(step(/^리스크 판정/)).toHaveTextContent('수량을 정한 제약종목 비중')
    expect(step(/^리스크 판정/)).toHaveTextContent('거래 중단일일 손실 한도')
  })

  it('rejected_intent_names_the_rule_and_ends_without_orders', async () => {
    await open({
      intent: anIntent({ state: 'RISK_REJECTED', state_reason: 'B14', result: null, qty: 0, requested_qty: null, n_orders: 0, last_order_state: null }),
      verdicts: [aVerdict({ decision: 'REJECT', qty: 0, size_binding: null, reason_code: 'B14', price_policy: null, est_cost_krw: null })],
      orders: [],
    })
    expect(steps()).toEqual(['의도', '판단 항목', '리스크 판정(사전 심사)', '승인 불필요', '주문 없음', '결과'])
    expect(step(/^리스크 판정/)).toHaveTextContent('정한 규칙B14 스프레드')
    expect(step(/^결과/)).toHaveTextContent('사유B14 스프레드')
  })

  it('protective_exit_has_no_decision', async () => {
    await open({
      intent: anIntent({ source: 'STOP', purpose: 'EXIT_PROTECTIVE', side: 'SELL', run_id: null, decision_item_id: null, requested_qty: null, size_bucket: null }),
      decision_item: null,
    })
    expect(screen.getByRole('heading', { name: '가나전자 매도 의도' })).toBeInTheDocument()
    expect(step(/^판단 항목 없음/)).toHaveTextContent('에이전트의 판단을 거치지 않은 의도입니다(출처: 보호 청산).')
    expect(step(/^의도/)).toHaveTextContent('요청 수량전량')
    expect(screen.queryByRole('link', { name: /실행 보기/ })).toBeNull()
  })

  it('entry_sized_by_risk_does_not_claim_a_requested_quantity', async () => {
    await open({ intent: anIntent({ side: 'BUY', requested_qty: null }) })
    expect(step(/^의도/)).toHaveTextContent('규모')
    expect(step(/^의도/)).not.toHaveTextContent('요청 수량')
  })

  it('chain_order_link_opens_the_panel_over_the_chain', async () => {
    const page = renderPage(`/orders/${INTENT_ID}?tab=intents`, { [INTENT]: intentDetail(), [ORDER]: orderDetail() })
    await page.user.click(await screen.findByRole('link', { name: '주문 17' }))
    expect(await panel(17)).toBeInTheDocument()
    expect(where()).toBe(`/orders/${INTENT_ID}?tab=intents&order=17`)
    expect(screen.getByTestId('detail-intent')).toBeInTheDocument()
  })

  it.each([
    [404, 'not_found'],
    [422, 'validation_error'],
  ] as const)('missing_intent_is_not_an_error (%i)', async (status, code) => {
    renderPage('/orders/int:none', { [INTENT]: apiError(status, code) })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '의도 목록 보기' })).toHaveAttribute('href', '/orders?tab=intents')
    expect(screen.queryByTestId('query-error')).toBeNull()
  })

  it('missing_intent_does_not_blink_while_polling', async () => {
    const slow = held()
    const { stub, queryClient } = renderPage('/orders/int:none', { [INTENT]: apiError(404, 'not_found') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    stub.set(INTENT, slow.answer)
    act(() => void queryClient.refetchQueries({ queryKey: ['intents'] }))
    await slow.arrived()
    expect(screen.getByText('찾을 수 없습니다')).toBeInTheDocument()
    await slow.release(intentDetail())
    expect(await screen.findByTestId('detail-intent')).toBeInTheDocument()
    expect(screen.queryByText('찾을 수 없습니다')).toBeNull()
  })

  it('intent_failure_can_be_retried', async () => {
    const { stub, user } = renderPage(`/orders/${INTENT_ID}`, { [INTENT]: apiError(503, 'ledger_unavailable') })
    const error = await screen.findByTestId('query-error')
    stub.set(INTENT, intentDetail())
    await user.click(within(error).getByRole('button', { name: '다시 시도' }))
    expect(await screen.findByTestId('detail-intent')).toBeInTheDocument()
  })
})

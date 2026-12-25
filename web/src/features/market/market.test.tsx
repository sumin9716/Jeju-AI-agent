import { act, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { CandleChartProps } from '../../charts/CandleChart.tsx'
import { PRICE_FLASH_MS } from '../../config.ts'
import { resetClock } from '../../lib/clock.ts'
import { setStreamPhase } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { applyQuotes, clearQuotes } from '../../sse/quotes.ts'
import { renderRoutes, setServerNow } from '../../test/render.tsx'
import { apiError, type StubReply, stubApi } from '../../test/stubApi.ts'
import {
  at,
  sampleBlock,
  sampleCandles,
  sampleDetail,
  sampleHoliday,
  sampleInstrument,
  sampleQuote,
  sampleSession,
  sampleWatchlist,
  sampleWatchRow,
} from './fixtures.ts'
import { MarketPage } from './index.tsx'

// 봉 차트는 캔버스에 그린다. 여기서는 무엇을 넘겼는지만 본다.
vi.mock('../../charts/CandleChart.tsx', () => ({
  CandleChart: (props: CandleChartProps) => <pre data-testid="candle-chart">{JSON.stringify(props)}</pre>,
}))

beforeEach(() => setStreamPhase('live'))
// `act`의 반환값을 돌려주지 않는다. 훅이 그것을 기다리는 사이에 끝난 요청이 화면을 건드리면 경고가 난다.
afterEach(() => {
  act(clearQuotes)
})

const api = (over: Record<string, StubReply> = {}) =>
  stubApi({
    'GET /api/market/session': sampleSession(),
    'GET /api/market/watchlist': sampleWatchlist(),
    'GET /api/market/instruments/{symbol}': sampleDetail(),
    'GET /api/market/candles/{symbol}': ({ query }: { query: URLSearchParams }) =>
      sampleCandles(query.get('interval') === '1d' ? '1d' : '1m'),
    ...over,
  })

/** `now`가 null이면 틱을 아직 받지 못한 화면이다. */
function open(entry = '/market', now: string | null = at('10:24:05')) {
  const view = renderRoutes(
    [
      { path: '/market/:symbol?', Component: MarketPage },
      { path: '*', element: <p>다른 화면</p> },
    ],
    [entry],
  )
  if (now !== null) setServerNow(now)
  const url = () => view.router.state.location.pathname + view.router.state.location.search
  return { ...view, url }
}

/** 스트림으로 시세 하나가 온 것처럼. */
function live(over: Partial<Schemas['QuoteItem']> = {}): void {
  const quote: Schemas['QuoteItem'] = {
    symbol: '005930',
    last: 71_600,
    change_pct: '1.4164',
    bid1: null,
    ask1: null,
    volume: 8_240_100,
    at: at('10:24:09'),
    stale: false,
    ...over,
  }
  act(() => applyQuotes([quote]))
}

/** 제목으로 찾은 카드. 자료가 그려진 뒤의 것을 준다. */
async function card(title: string, content: string | RegExp) {
  const found = within((await screen.findByRole('heading', { level: 2, name: title })).closest('.card') as HTMLElement)
  await found.findByText(content)
  return found
}

/** 감시 목록의 한 행. */
const row = async (symbol: string) => (await screen.findByText(symbol)).closest('tr') as HTMLElement
const cells = (tr: HTMLElement) => [...tr.children].map((td) => td.textContent)

/** 이름표 바로 아래의 값. */
const valueOf = (scope: ReturnType<typeof within>, label: string | RegExp) =>
  scope.getByText(label).nextElementSibling as HTMLElement

it('session_card_phase_and_times', async () => {
  api()
  open()
  const session = await card('장 일정', '장 단계')
  expect(valueOf(session, '장 단계')).toHaveTextContent('정규장')
  const times: [label: RegExp, time: string][] = [
    [/^개장$/, '09:00'],
    [/^신규 진입 마감/, '14:50'],
    [/^마지막 주문/, '15:10'],
    [/^장 마감/, '15:30'],
  ]
  for (const [label, time] of times) expect(valueOf(session, label), time).toHaveTextContent(time)
  expect(valueOf(session, '거래일')).toHaveTextContent('2026-12-23 (수)')
  expect(valueOf(session, '거래일 종류')).toHaveTextContent('정상')
  expect(valueOf(session, '이전 거래일')).toHaveTextContent('2026-12-22 (화)')
  expect(valueOf(session, '다음 거래일')).toHaveTextContent('2026-12-24 (목)')
  expect(valueOf(session, '캘린더 잔여')).toHaveTextContent('8일')
  expect(session.getByText('확인됨')).toHaveClass('tone-good')
})

it('session_card_marks_the_next_milestone', async () => {
  const cases: [tick: string | null, asked: string, label: string | null][] = [
    ['08:40', '08:39', '개장'],
    ['10:24', '10:23', '신규 진입 마감'],
    // 정각에는 이미 지난 것이다.
    ['14:50', '14:49', '마지막 주문'],
    ['15:12', '15:11', '장 마감'],
    ['15:30', '15:29', null],
    // 스트림이 끊겨 틱이 멈췄거나 아직 없어도, 이어지는 조회의 시각으로 넘어간다.
    ['08:58', '15:01', '마지막 주문'],
    ['14:49', '15:30', null],
    [null, '10:24', '신규 진입 마감'],
  ]
  for (const [tick, asked, label] of cases) {
    api({ 'GET /api/market/session': sampleSession({ now: at(asked) }) })
    const { unmount } = open('/market', tick === null ? null : at(tick))
    const session = await card('장 일정', '장 단계')
    const marks = session.queryAllByText('다음').map((mark) => mark.parentElement?.textContent)
    expect(marks, `${tick} ${asked}`).toEqual(label === null ? [] : [`${label}다음`])
    unmount()
    act(resetClock)
  }
})

it('session_card_closed_day_and_missing_calendar', async () => {
  api({ 'GET /api/market/session': sampleHoliday() })
  const holiday = open('/market', at('10:24', '2026-12-25'))
  const closed = await card('장 일정', '장 단계')
  expect(valueOf(closed, '장 단계')).toHaveTextContent('휴장일')
  expect(closed.getByText(/^오늘은 장이 열리지 않습니다/)).toHaveTextContent('다음 거래일은 2026-12-28 (월)입니다.')
  expect(valueOf(closed, '거래일 종류')).toHaveTextContent('공휴일성탄절')
  // 열리지 않는 날에는 개장을 확인할 일도 없다.
  expect(valueOf(closed, '개장 확인')).toHaveTextContent(/^—$/)
  expect(closed.queryByText('신규 진입 마감')).not.toBeInTheDocument()
  holiday.unmount()

  api({
    'GET /api/market/session': sampleSession({
      phase: null,
      day: null,
      session: null,
      next_open_day: null,
      prev_open_day: null,
      coverage_days_left: null,
    }),
  })
  open()
  const missing = await card('장 일정', '장 단계')
  expect(valueOf(missing, '장 단계')).toHaveTextContent('캘린더 없음')
  expect(missing.getByText(/캘린더에 오늘이 없어/)).toBeInTheDocument()
  expect(missing.getByRole('link', { name: '캘린더 보기' })).toHaveAttribute('href', '/system?tab=calendar')
  expect(valueOf(missing, '캘린더 잔여')).toHaveTextContent(/^—$/)
})

it('session_card_open_confirmation_and_coverage', async () => {
  const cases: [over: Parameters<typeof sampleSession>[0], label: string, text: string | RegExp][] = [
    [{}, '개장 확인', '확인됨09:01:12'],
    [{ open_confirmed: null }, '개장 확인', '미확인'],
    // 값은 다음 개장까지 남는다. 어제의 확인은 오늘의 확인이 아니다.
    [
      { open_confirmed: { trade_date: '2026-12-22', at: at('09:01', '2026-12-22'), evidence: 'first_tick' } },
      '개장 확인',
      /^미확인$/,
    ],
    // 모르는 모양은 해석하지 않고 그대로 보인다.
    [{ open_confirmed: { confirmed: true } }, '개장 확인', /JSON 보기.*confirmed/s],
    [{ open_confirmed: ['2026-12-23'] }, '개장 확인', /JSON 보기.*2026-12-23/s],
    [{ coverage_days_left: 0 }, '캘린더 잔여', '0일'],
    [{ coverage_days_left: -4 }, '캘린더 잔여', '확정 일정 없음(예상 일정 사용 중)'],
  ]
  for (const [over, label, text] of cases) {
    api({ 'GET /api/market/session': sampleSession(over) })
    const { unmount } = open()
    expect(valueOf(await card('장 일정', '장 단계'), label)).toHaveTextContent(text)
    unmount()
  }
})

it('watchlist_merges_live_quote', async () => {
  api()
  open()
  const tr = await row('005930')
  expect(cells(tr)[0]).toBe('1가나전자 005930')
  expect(cells(tr)[5]).toBe('매매 후보')
  const quote = () => cells(tr).slice(1, 5)
  expect(quote()).toEqual(['71,500', '▲+1.27%', '8,213,400', '10:24:01'])

  live()
  expect(quote()).toEqual(['71,600', '▲+1.42%', '8,240,100', '10:24:09'])
  // 늦게 도착한 앞선 시세가 새 값을 덮지 않는다.
  live({ last: 70_000, change_pct: '-0.8500', at: at('10:23:00') })
  expect(quote()).toEqual(['71,500', '▲+1.27%', '8,213,400', '10:24:01'])

  // 다른 종목은 그대로이고, 시세가 없던 종목은 스트림의 첫 값부터 보인다.
  expect(cells(await row('000660')).slice(1)).toEqual(['214,500', '▼−1.15%', '2,004,100', '10:23:58', '보유'])
  const index = await row('069500')
  expect(cells(index)).toEqual(['3069500', '—', '—', '—', '시세 없음', '시장 지표'])
  live({ symbol: '069500', last: 41_235, change_pct: '0.4200', volume: 900 })
  expect(cells(index).slice(1, 5)).toEqual(['41,235', '▲+0.42%', '900', '10:24:09'])
})

it('watchlist_stale_when_stream_down', async () => {
  const stale = sampleWatchRow({ symbol: '035720', rank: 4, quote: sampleQuote({ symbol: '035720', stale: true }) })
  api({ 'GET /api/market/watchlist': { ...sampleWatchlist(), items: [...sampleWatchlist().items, stale] } })
  open()
  await row('005930')
  live()
  /** `지연`이라고 말하며 값을 옅게 그린 종목. */
  const late = async () => {
    const symbols = ['005930', '000660', '069500', '035720']
    const rows = await Promise.all(symbols.map(row))
    return symbols.filter((_, i) => {
      const tr = rows[i] as HTMLElement
      const marked = within(tr).queryByText('지연') !== null
      if (marked) expect(tr.querySelectorAll('.opacity-60'), symbols[i]).toHaveLength(4)
      return marked
    })
  }
  // 서버가 늦었다고 한 시세는 스트림과 무관하게 지연이다. 시세가 없는 종목은 지연이 아니라 없는 것이다.
  expect(await late()).toEqual(['035720'])
  act(() => setStreamPhase('backoff'))
  // 스트림에서 온 값만 새로 늦어진다. 값은 지우지 않는다.
  expect(await late()).toEqual(['005930', '035720'])
  expect(cells(await row('005930'))[1]).toContain('71,600')
  act(() => setStreamPhase('live'))
  expect(await late()).toEqual(['035720'])
})

it('price_change_flashes_briefly', async () => {
  api()
  const { container } = open()
  await row('005930')
  vi.useFakeTimers()
  try {
    const flashing = () =>
      [...container.querySelectorAll('.flash-up, .flash-down')].map((el) => [
        el.classList.contains('flash-up') ? '상승' : '하락',
        el.textContent,
      ])
    // 처음 보인 값과 값이 그대로인 갱신은 움직인 것이 아니다. 시세가 없던 종목의 첫 값도 그렇다.
    expect(flashing()).toEqual([])
    live({ last: 71_500 })
    live({ symbol: '069500', last: 41_235 })
    expect(flashing()).toEqual([])
    live({ last: 71_600, at: at('10:24:10') })
    expect(flashing()).toEqual([['상승', '71,600']])
    act(() => vi.advanceTimersByTime(PRICE_FLASH_MS - 1))
    expect(flashing()).toHaveLength(1)
    act(() => vi.advanceTimersByTime(1))
    expect(flashing()).toEqual([])
    live({ last: 71_400, at: at('10:24:11') })
    expect(flashing()).toEqual([['하락', '71,400']])
  } finally {
    vi.useRealTimers()
  }
})

it('quotes_from_another_day_say_so', async () => {
  // 장이 끝난 뒤의 시각만 보면 어제의 종가가 오늘 것으로 읽힌다.
  const old = sampleQuote({ at: at('15:29:58', '2026-12-22'), received_at: at('15:29:59', '2026-12-22'), stale: true })
  const [first = sampleWatchRow(), ...others] = sampleWatchlist().items
  const answers = {
    'GET /api/market/watchlist': { trade_date: '2026-12-23', items: [{ ...first, quote: old }, ...others] },
    'GET /api/market/instruments/{symbol}': sampleDetail({ quote: old }),
  }
  api(answers)
  const list = open('/market', at('16:10'))
  const timeOf = async (symbol: string) => cells(await row(symbol))[4]
  expect(await timeOf('005930')).toBe('15:29:5812-22')
  expect(await timeOf('000660')).toBe('10:23:58')
  // 오늘의 첫 시세가 오면 날짜가 사라진다.
  live({ at: at('16:10:01') })
  expect(await timeOf('005930')).toBe('16:10:01')
  list.unmount()

  act(clearQuotes)
  api(answers)
  const detail = open('/market/005930', at('16:10'))
  const panel = within(await screen.findByTestId('detail-symbol'))
  expect(panel.getByText('12-22 15:29:58').parentElement).toHaveTextContent(/^기준 12-22 15:29:58$/)
  expect(panel.getByText('지연')).toBeInTheDocument()
  live({ at: at('16:10:01') })
  expect(panel.getByText('16:10:01')).toBeInTheDocument()
  expect(panel.queryByText(/12-22/)).not.toBeInTheDocument()
  expect(panel.queryByText('지연')).not.toBeInTheDocument()
  detail.unmount()

  // 틱을 받기 전에는 오늘을 모른다. 그동안에는 날짜를 함께 적는다.
  act(clearQuotes)
  act(resetClock)
  api()
  open('/market/005930', null)
  expect(await screen.findByText('12-23 10:24:01')).toBeInTheDocument()
  setServerNow(at('10:24:05'))
  expect(screen.getByText('10:24:01')).toBeInTheDocument()
})

it('watchlist_row_opens_the_symbol', async () => {
  api()
  const { user, url } = open()
  await user.click(within(await row('005930')).getByRole('link', { name: /가나전자 005930/ }))
  expect(url()).toBe('/market/005930')
  expect(await screen.findByTestId('detail-symbol')).toBeInTheDocument()
  await user.click(screen.getByRole('link', { name: '목록으로' }))
  expect(url()).toBe('/market')
  expect(await row('000660')).toBeInTheDocument()
})

it('watchlist_empty_and_failed', async () => {
  api({ 'GET /api/market/watchlist': { trade_date: null, items: [] } })
  const empty = open()
  expect(await screen.findByText('감시할 종목이 아직 없습니다')).toBeInTheDocument()
  empty.unmount()

  const stub = api({ 'GET /api/market/watchlist': apiError(503, 'ledger_unavailable') })
  const { user } = open()
  const failed = await card('감시 목록', '원장이 잠시 응답하지 않습니다')
  // 한 카드의 실패가 옆 카드를 지우지 않는다.
  expect(valueOf(await card('장 일정', '장 단계'), '장 단계')).toHaveTextContent('정규장')
  stub.set('GET /api/market/watchlist', sampleWatchlist())
  await user.click(failed.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByText('2026-12-23 (수) · 3종목')).toBeInTheDocument()
})

it('symbol_panel_flags_blocks_position_link', async () => {
  const stub = api({
    'GET /api/market/instruments/{symbol}': sampleDetail({
      instrument: sampleInstrument({ flags: ['trading_halt', 'investment_warning', 'preferred'], tradable: false }),
      in_watchlist: false,
      blocks: [
        sampleBlock(),
        sampleBlock({ id: 6, reason: 'UNKNOWN_ORDER', scope: 'ALL', note: null, expires_at: at('15:30') }),
      ],
    }),
  })
  const { unmount } = open('/market/005930')
  const panel = within(await screen.findByTestId('detail-symbol'))
  expect(stub.callsTo('GET /api/market/instruments/005930')).toHaveLength(1)
  const heading = screen.getByRole('heading', { level: 1 })
  expect(heading).toHaveTextContent('가나전자')
  expect(heading.parentElement).toHaveTextContent('005930 · 코스피 주식')

  // 거래가 막히는 지정은 무겁게, 분류일 뿐인 표시는 중립으로.
  expect(panel.getByText('거래정지')).toHaveClass('tone-serious')
  expect(panel.getByText('투자경고')).toHaveClass('tone-warning')
  expect(panel.getByText('우선주')).toHaveClass('tone-neutral')
  expect(valueOf(panel, '거래')).toHaveTextContent('불가')
  expect(valueOf(panel, '감시 목록')).toHaveTextContent('미포함')
  expect(valueOf(panel, '전일 종가')).toHaveTextContent('70,600원')
  expect(valueOf(panel, '상한가')).toHaveTextContent('91,700원')
  expect(valueOf(panel, '하한가')).toHaveTextContent('49,500원')
  expect(panel.getByRole('link', { name: '10주' })).toHaveAttribute('href', '/positions/005930')

  expect(panel.getByText('주문이 차단된 종목입니다')).toBeInTheDocument()
  expect(panel.getAllByRole('listitem').map((li) => li.textContent.trim())).toEqual([
    '운영자 · 범위 신규 진입만 · 공시 확인 중 · 12-23 09:40부터',
    '미상 주문 · 범위 전체 · 12-23 09:40부터 12-23 15:30까지',
  ])
  unmount()

  api({ 'GET /api/market/instruments/{symbol}': sampleDetail({ position_qty: 0 }) })
  open('/market/005930')
  const plain = within(await screen.findByTestId('detail-symbol'))
  expect(plain.queryByText(/차단된 종목입니다/)).not.toBeInTheDocument()
  expect(valueOf(plain, '거래')).toHaveTextContent('가능')
  expect(valueOf(plain, '종목 표시')).toHaveTextContent('없음')
  expect(valueOf(plain, '감시 목록')).toHaveTextContent('포함')
  expect(valueOf(plain, '보유 수량')).toHaveTextContent('없음')
  expect(plain.queryByRole('link')).not.toBeInTheDocument()
})

it('only_active_blocks_warn', async () => {
  // 거절된 종목의 진입 차단은 다음 날 0시에 끝나지만, 행은 누가 치울 때까지 남아 함께 온다.
  const expired = sampleBlock({
    id: 7,
    reason: 'SYMBOL_REJECTED',
    note: null,
    created_at: at('10:20', '2026-12-22'),
    expires_at: at('00:00'),
    active: false,
  })
  const unknown = sampleBlock({ id: 8, reason: 'UNKNOWN_ORDER', scope: 'ALL', note: null })
  const cases: [blocks: Schemas['SymbolBlockOut'][], title: string | null, reasons: string[]][] = [
    [[expired], null, []],
    // 진입만 막힌 종목에서도 보호 청산은 나간다. 주문이 다 막혔다고 말하지 않는다.
    [[sampleBlock()], '신규 진입이 차단된 종목입니다', ['운영자']],
    [[expired, unknown], '주문이 차단된 종목입니다', ['미상 주문']],
    [[{ ...unknown, active: false }, sampleBlock()], '신규 진입이 차단된 종목입니다', ['운영자']],
  ]
  for (const [blocks, title, reasons] of cases) {
    api({ 'GET /api/market/instruments/{symbol}': sampleDetail({ blocks }) })
    const { unmount } = open('/market/005930')
    const panel = within(await screen.findByTestId('detail-symbol'))
    expect(panel.queryByText(/차단된 종목입니다/)?.textContent ?? null).toBe(title)
    expect(panel.queryAllByRole('listitem').map((li) => li.textContent.split(' · ')[0])).toEqual(reasons)
    unmount()
  }
})

it('symbol_facts_carry_their_trade_date', async () => {
  // 기준 정보의 `as_of`는 순간이 아니라 거래일이다. 순간으로 읽으면 언제나 오전 9시가 된다.
  api({
    'GET /api/market/instruments/{symbol}': sampleDetail({ instrument: sampleInstrument({ as_of: '2026-12-22' }) }),
  })
  open('/market/005930')
  const facts = await card('종목 정보', '상한가')
  expect(facts.getByText('2026-12-22 (화) 기준')).toBeInTheDocument()
  expect(facts.queryByText(/\d\d:\d\d/)).not.toBeInTheDocument()
})

it('symbol_panel_shows_the_live_price', async () => {
  api()
  const { container, unmount } = open('/market/005930')
  const panel = within(await screen.findByTestId('detail-symbol'))
  expect(panel.getByText('71,500원')).toBeInTheDocument()
  live()
  expect(panel.getByText('71,600원')).toHaveClass('flash-up')
  expect(panel.getByRole('img', { name: '상승 1.42%' })).toBeInTheDocument()
  expect(panel.getByText('거래량 8,240,100')).toBeInTheDocument()
  expect(panel.queryByText('지연')).not.toBeInTheDocument()
  act(() => setStreamPhase('backoff'))
  expect(panel.getByText('지연')).toBeInTheDocument()
  expect(container.querySelector('.opacity-60')).toHaveTextContent('71,600원')
  unmount()

  act(clearQuotes)
  api({ 'GET /api/market/instruments/{symbol}': sampleDetail({ quote: null, in_watchlist: false }) })
  open('/market/005930')
  expect(await screen.findByText('받은 시세가 없습니다. 지금 감시하지 않는 종목입니다.')).toBeInTheDocument()
})

it('hidden_text_stays_in_a_positioned_box', async () => {
  // 붙드는 상자가 없으면 본문의 스크롤을 빠져나가 문서가 따로 밀리고, 셸의 긴급 정지가 화면 밖으로 나간다.
  api()
  const { container } = open('/market/005930')
  await screen.findByTestId('detail-symbol')
  const hidden = [...container.querySelectorAll('.sr-only')]
  expect(hidden.map((el) => el.textContent)).toContain('현재가')
  expect(hidden.filter((el) => el.closest('.relative') === null)).toEqual([])
})

it('switching_symbols_is_not_a_price_move', async () => {
  api({
    'GET /api/market/instruments/{symbol}': ({ path }: { path: string }) => {
      const symbol = path.slice(-6)
      const last = symbol === '005930' ? 71_500 : 214_500
      return sampleDetail({ instrument: sampleInstrument({ symbol }), quote: sampleQuote({ symbol, last }) })
    },
  })
  const { container, router } = open('/market/005930')
  // 두 번째 방문부터는 받아 둔 값이 있어 앞 종목의 자리에 곧바로 그려진다.
  const visits: [symbol: string, price: string][] = [
    ['000660', '214,500원'],
    ['005930', '71,500원'],
    ['000660', '214,500원'],
  ]
  expect(await screen.findByText('71,500원')).toBeInTheDocument()
  for (const [symbol, price] of visits) {
    await act(() => router.navigate(`/market/${symbol}`))
    expect(await screen.findByText(price)).toBeInTheDocument()
    expect(container.querySelector('.flash-up, .flash-down')).toBeNull()
  }
})

it('unknown_symbol_offers_the_list', async () => {
  // 종목 코드가 아닌 글자는 서버가 422로 거절한다. 사람에게는 같은 일이다.
  for (const error of [apiError(404, 'not_found'), apiError(422, 'validation_error')]) {
    const stub = api({ 'GET /api/market/instruments/{symbol}': error })
    const { user, url, unmount } = open('/market/999999')
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(screen.queryByTestId('query-error')).not.toBeInTheDocument()
    expect(stub.callsTo('GET /api/market/candles/{symbol}')).toEqual([])
    await user.click(screen.getByRole('link', { name: '감시 목록 보기' }))
    expect(url()).toBe('/market')
    unmount()
  }
  // 서버의 고장은 없는 종목이 아니다.
  api({ 'GET /api/market/instruments/{symbol}': apiError(503, 'ledger_unavailable') })
  open('/market/005930')
  expect(await screen.findByTestId('query-error')).toBeInTheDocument()
  expect(screen.queryByText('찾을 수 없습니다')).not.toBeInTheDocument()
})

it('unknown_symbol_does_not_blink_while_polling', async () => {
  const stub = api({ 'GET /api/market/instruments/{symbol}': apiError(404, 'not_found') })
  const { queryClient } = open('/market/005930')
  expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
  let answer: (value: unknown) => void = () => {}
  stub.set('GET /api/market/instruments/{symbol}', () => new Promise((resolve) => (answer = resolve)))
  // 폴링이 다시 읽기 시작해도 답이 올 때까지 안내가 남아 있다.
  act(() => void queryClient.refetchQueries({ queryKey: ['market', 'instrument'] }))
  await waitFor(() => expect(stub.callsTo('GET /api/market/instruments/005930')).toHaveLength(2))
  expect(screen.getByText('찾을 수 없습니다')).toBeInTheDocument()
  // 장 전 점검이 그 종목을 들여놓으면 화면이 스스로 열린다.
  await act(async () => answer(sampleDetail()))
  expect(await screen.findByTestId('detail-symbol')).toBeInTheDocument()
  expect(screen.queryByText('찾을 수 없습니다')).not.toBeInTheDocument()
})

/** 차트가 받은 값. */
const chart = async () => JSON.parse((await screen.findByTestId('candle-chart')).textContent) as CandleChartProps

it('candle_interval_in_url', async () => {
  const stub = api()
  const { user, url, unmount } = open('/market/005930')
  const queries = () => stub.callsTo('GET /api/market/candles/005930').map((c) => c.query.toString())
  expect(await chart()).toMatchObject({ symbol: '005930', interval: '1m', candles: sampleCandles('1m').items })
  expect(queries()).toEqual(['interval=1m&limit=300'])

  await user.click(screen.getByRole('radio', { name: '일' }))
  expect(url()).toBe('/market/005930?interval=1d')
  expect(await chart()).toMatchObject({ interval: '1d', candles: sampleCandles('1d').items })
  expect(queries()).toEqual(['interval=1m&limit=300', 'interval=1d&limit=300'])

  await user.click(screen.getByRole('radio', { name: '1분' }))
  expect(url()).toBe('/market/005930')
  expect((await chart()).interval).toBe('1m')
  unmount()

  // 모르는 값은 기본 봉으로 읽는다.
  const entries: [query: string, interval: string][] = [
    ['?interval=1d', '1d'],
    ['?interval=5m', '1m'],
  ]
  for (const [entry, interval] of entries) {
    api()
    const again = open(`/market/005930${entry}`)
    expect((await chart()).interval, entry).toBe(interval)
    again.unmount()
  }
})

it('candle_chart_gets_limits_and_live_price', async () => {
  api()
  const first = open('/market/005930')
  expect(await chart()).toMatchObject({
    livePrice: 71_500,
    priceLines: [
      { price: 91_700, title: '상한가', style: 'dotted' },
      { price: 49_500, title: '하한가', style: 'dotted' },
    ],
  })
  live()
  expect((await chart()).livePrice).toBe(71_600)
  first.unmount()

  // 상·하한가를 모르는 종목에는 선을 긋지 않는다.
  api({
    'GET /api/market/instruments/{symbol}': sampleDetail({
      instrument: sampleInstrument({ upper_limit: null, lower_limit: null }),
    }),
  })
  open('/market/005930')
  expect((await chart()).priceLines).toEqual([])
})

it('sends_no_post', async () => {
  const stub = api({ 'GET /api/market/instruments/{symbol}': sampleDetail({ blocks: [sampleBlock()] }) })
  const { user } = open()
  await user.click(within(await row('005930')).getByRole('link'))
  await chart()
  for (const radio of screen.getAllByRole('radio').toReversed()) await user.click(radio)
  await user.click(screen.getByRole('link', { name: '목록으로' }))
  await row('005930')
  expect([...new Set(stub.calls.map((c) => c.path))].sort()).toEqual([
    '/api/market/candles/005930',
    '/api/market/instruments/005930',
    '/api/market/session',
    '/api/market/watchlist',
  ])
  expect(stub.calls.filter((c) => c.method !== 'GET')).toEqual([])
})

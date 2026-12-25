import { act, screen, waitFor, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { EquityChart } from '../../charts/EquityChart.tsx'
import { runtime } from '../../lib/runtime.ts'
import { renderRoutes, renderWithProviders, setServerNow } from '../../test/render.tsx'
import { apiError, type StubReply, stubApi } from '../../test/stubApi.ts'
import {
  at,
  RUN_ID,
  sampleAccount,
  sampleCounts,
  sampleEquity,
  sampleFill,
  sampleFills,
  sampleJob,
  sampleJobs,
  sampleOverview,
  samplePerformance,
  samplePoint,
  sampleReconcile,
  sampleRun,
  sampleRuns,
  sampleUsage,
  TRADE_DATE,
} from './fixtures.ts'
import { OverviewPage } from './index.tsx'
import { KpiRow, ReconcileChip } from './KpiRow.tsx'
import { LlmCostCard } from './LlmCostCard.tsx'
import { RecentRunsCard } from './RecentRunsCard.tsx'
import { ScheduleCard } from './ScheduleCard.tsx'

// 차트는 실제로 그리되, 어떤 값을 넘겼는지도 본다.
vi.mock('../../charts/EquityChart.tsx', { spy: true })

const api = (over: Record<string, StubReply> = {}) =>
  stubApi({
    'GET /api/overview': sampleOverview(),
    'GET /api/equity': sampleEquity(),
    'GET /api/performance/daily': samplePerformance(),
    'GET /api/runs': sampleRuns(),
    'GET /api/fills': sampleFills(),
    'GET /api/system/jobs': sampleJobs(),
    'GET /api/llm/usage': sampleUsage(),
    ...over,
  })

/** 화면과 그 밖의 모든 경로. 링크가 어디로 가는지 주소로 확인한다. */
function open(entry = '/', { tick = true } = {}) {
  const view = renderRoutes(
    [
      { path: '/', Component: OverviewPage },
      { path: '*', element: <p>다른 화면</p> },
    ],
    [entry],
  )
  if (tick) setServerNow('2026-12-23T01:24:05Z')
  const url = () => view.router.state.location.pathname + view.router.state.location.search
  return { ...view, url }
}

/** 제목으로 찾은 카드 하나. */
const card = async (title: string) =>
  within((await screen.findByRole('heading', { level: 2, name: title })).closest('.card') as HTMLElement)

/** 표의 본문을 행마다 칸의 글자로. */
const rowsOf = async (title: string) =>
  within(await (await card(title)).findByRole('table'))
    .getAllByRole('row')
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent))

/** 이름으로 찾은 KPI 한 칸. */
const tile = async (label: string) => (await screen.findByText(label)).closest('.card') as HTMLElement

async function expectTiles(rows: [label: string, ...texts: string[]][]) {
  for (const [label, ...texts] of rows) {
    for (const text of texts) expect(await tile(label), label).toHaveTextContent(text)
  }
}

it('tiles_from_overview_out', async () => {
  api()
  open()
  await expectTiles([
    ['총자산', '10,123,000원', '장 시작 10,000,000원'],
    ['노출', '1,717,100원', '현금 8,405,900원'],
    ['주문 가능 금액', '8,398,000원', '기준 10:20'],
    ['보유 종목', '3종목', '오늘 진입 1건'],
    ['미체결 주문', '2건', '진행 중 의도 4건'],
    ['조치 필요', '0건', '확인할 일이 없습니다'],
    ['승인 대기', '0건', '기다리는 요청이 없습니다'],
  ])
  const pnl = within(await tile('당일 손익'))
  expect(pnl.getByRole('img', { name: '상승 123,000원' })).toHaveClass('dir-up')
  expect(pnl.getByRole('img', { name: '상승 1.23%' })).toBeInTheDocument()
  const page = within(screen.getByTestId('page-overview'))
  expect(page.getByRole('heading', { level: 1 }).parentElement).toHaveTextContent('2026-12-23 (수) 기준 10:24:05')
  expect(page.getByRole('link', { name: /마지막 대사/ })).toHaveTextContent('일치 10:20')
})

/** 오늘 기록한 자산이 아직 없는 날. 세 값은 함께 null이 된다. */
const NO_START = { day_start_equity_krw: null, day_pnl_krw: null, day_pnl_pct: null }

it('null_account_and_incomplete_marks', async () => {
  const cases: [overview: Parameters<typeof sampleOverview>[0], ...tiles: [label: string, ...texts: string[]][]][] = [
    // 자산 기록이 아예 없으면 계좌 스냅샷의 평가액으로 대신하고, 그 스냅샷의 시각을 적는다.
    [
      { ...NO_START, equity: null },
      ['총자산', '10,121,500원', '기준 10:20'],
      ['당일 손익', '—', '장 시작 자산이 아직 없습니다'],
      ['노출', '—', '현금 —'],
    ],
    [
      { ...NO_START, equity: null, account: null },
      ['총자산', '—', '계좌 스냅샷 없음'],
      ['주문 가능 금액', '—', '계좌 스냅샷 없음'],
    ],
    [
      { account: sampleAccount({ complete: false }) },
      ['총자산', '10,123,000원', '계좌 스냅샷 불완전'],
      ['주문 가능 금액', '8,398,000원', '계좌 스냅샷 불완전'],
    ],
  ]
  for (const [over, ...tiles] of cases) {
    const { unmount } = renderWithProviders(<KpiRow overview={sampleOverview(over)} />)
    await expectTiles(tiles)
    unmount()
  }
})

it('values_from_another_day_say_so', async () => {
  // 이튿날 아침의 첫 대사 전에는 어제의 값뿐이다. 시각만 적으면 오늘 오후의 것으로 읽힌다.
  const day = '2026-12-22'
  api({
    'GET /api/overview': sampleOverview({
      ...NO_START,
      account: sampleAccount({ broker_as_of: at('15:35', day) }),
      equity: samplePoint('15:36', 9_998_000, day),
      last_reconcile: sampleReconcile({ started_at: at('15:35', day), finished_at: at('15:37', day) }),
    }),
  })
  open()
  await expectTiles([
    ['총자산', '9,998,000원', '기준 12-22 15:36'],
    ['당일 손익', '—', '장 시작 자산이 아직 없습니다'],
    ['주문 가능 금액', '8,398,000원', '기준 12-22 15:35'],
  ])
  expect(screen.getByRole('link', { name: /마지막 대사/ })).toHaveTextContent('일치 12-22 15:37')
})

it('reconcile_chip_tells_the_last_result', () => {
  const cases: [run: ReturnType<typeof sampleReconcile> | null, text: string, tone: string | null][] = [
    // 끝난 시각을 적고, 아직 끝나지 않았으면 시작한 시각을 적는다.
    [sampleReconcile(), '일치 10:20', 'tone-good'],
    [sampleReconcile({ outcome: 'BLOCKING', diffs: 2 }), '차단 차이 10:20', 'tone-critical'],
    [sampleReconcile({ outcome: null, finished_at: null }), '진행 중 10:19', 'tone-info'],
    [null, '대사 기록 없음', null],
  ]
  for (const [run, text, tone] of cases) {
    const { unmount } = renderWithProviders(<ReconcileChip run={run} today={TRADE_DATE} />)
    if (tone === null) {
      expect(screen.getByText(text)).toBeInTheDocument()
    } else {
      const link = screen.getByRole('link', { name: /마지막 대사/ })
      expect(link).toHaveTextContent(text)
      expect(link).toHaveAttribute('href', '/system?tab=reconcile')
      expect(link.querySelector('.chip'), text).toHaveClass(tone)
    }
    unmount()
  }
})

it('attention_tile_links_orders', async () => {
  const cases: [orders: number, diffs: number, total: string, links: [string, string][]][] = [
    [0, 0, '0건', []],
    [2, 0, '2건', [['주문 보기', '/orders']]],
    [1, 2, '3건', [['주문 보기', '/orders'], ['대사 차이 보기', '/system?tab=reconcile']]],
  ]
  for (const [orders, diffs, total, links] of cases) {
    const counts = sampleCounts({ needs_operator_orders: orders, blocking_diffs: diffs })
    const { unmount } = renderWithProviders(<KpiRow overview={sampleOverview({ counts })} />)
    const element = await tile('조치 필요')
    expect(element).toHaveTextContent(total)
    expect(element.classList.contains('tone-critical'), total).toBe(orders + diffs > 0)
    expect(within(element).queryAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])).toEqual(links)
    unmount()
  }
})

it('pending_approvals_open_the_tray', async () => {
  const overview = sampleOverview({ counts: sampleCounts({ pending_approvals: 2 }) })
  const { user } = renderWithProviders(<KpiRow overview={overview} />)
  const element = await tile('승인 대기')
  expect(element).toHaveClass('tone-warning')
  expect(element).toHaveTextContent('2건')
  expect(runtime.get().approvalTrayOpen).toBe(false)
  await user.click(within(element).getByRole('button', { name: '승인함 열기' }))
  expect(runtime.get().approvalTrayOpen).toBe(true)
})

it('equity_range_switch_queries', async () => {
  const stub = api()
  const { user, url } = open()
  const pick = (name: string) => user.click(screen.getByRole('radio', { name }))
  const queries = (route: string) => stub.callsTo(route).map((c) => c.query.toString())

  expect(await screen.findByRole('img', { name: '당일 자산: 시작 10,000,000원, 현재 10,123,000원' })).toBeInTheDocument()
  expect(queries('GET /api/equity')).toEqual([''])

  await pick('최근 30일')
  expect(await screen.findByRole('img', { name: /^최근 30일 자산:/ })).toBeInTheDocument()
  expect(queries('GET /api/equity')).toEqual(['', 'from=2026-11-23&to=2026-12-23'])
  expect(url()).toBe('/?range=30d')

  await pick('일별 손익')
  // 손익은 하루의 끝 자산에서 시작 자산을 뺀 값이다(실현 손익이 아니다).
  expect(await screen.findByTestId('chart-pnl')).toHaveAccessibleName(
    '일별 손익: 3거래일 가운데 이익 2일, 손실 1일. 마지막 2026-12-22 (화) +50,000원',
  )
  expect(queries('GET /api/performance/daily')).toEqual(['from=2026-09-24&to=2026-12-23'])
  expect(url()).toBe('/?range=daily')

  await pick('당일')
  expect(await screen.findByRole('img', { name: /^당일 자산:/ })).toBeInTheDocument()
  expect(url()).toBe('/')
})

it('equity_range_comes_from_the_address', async () => {
  const cases: [entry: string, picked: string, chart: RegExp][] = [
    ['/?range=daily', '일별 손익', /^일별 손익:/],
    ['/?range=30d', '최근 30일', /^최근 30일 자산:/],
    // 모르는 값이면 기본 구간이다.
    ['/?range=7y', '당일', /^당일 자산:/],
  ]
  for (const [entry, picked, chart] of cases) {
    api()
    const { unmount } = open(entry)
    expect(await screen.findByRole('img', { name: chart }), entry).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: picked }), entry).toBeChecked()
    unmount()
  }
})

it('equity_baseline_is_day_start', async () => {
  const props = () => vi.mocked(EquityChart).mock.lastCall?.[0]
  api({ 'GET /api/overview': sampleOverview({ day_start_equity_krw: 9_987_000 }) })
  const { user } = open()
  expect(await screen.findByText('장 시작 자산')).toBeInTheDocument()
  const [first] = sampleEquity().items
  expect(props()).toMatchObject({ mode: 'intraday', baseline: 9_987_000 })
  expect(props()?.points[0]).toEqual({ x: Date.parse(first?.at ?? ''), equity_krw: 10_000_000 })
  // 여러 날의 흐름에는 하루의 기준선이 뜻이 없다.
  await user.click(screen.getByRole('radio', { name: '최근 30일' }))
  await screen.findByRole('img', { name: /^최근 30일 자산:/ })
  expect(props()?.mode).toBe('daily')
  expect(screen.queryByText('장 시작 자산')).not.toBeInTheDocument()
})

it('recent_runs_and_fills_link', async () => {
  api()
  const { user, router, url } = open()
  await rowsOf('최근 판단')
  await rowsOf('최근 체결')
  const links: [card: string, link: string | RegExp, href: string][] = [
    ['최근 판단', '판단 기록', '/decisions'],
    ['최근 체결', /가나전자/, '/market/005930'],
    ['최근 체결', '체결 내역', '/orders?tab=fills'],
    ['오늘 일정', '전체 일정', '/system?tab=jobs'],
  ]
  for (const [title, name, href] of links) {
    expect((await card(title)).getByRole('link', { name }), title).toHaveAttribute('href', href)
  }
  // 행은 첫 칸을 눌러 연다.
  await user.click((await card('최근 판단')).getByRole('link', { name: '10:20' }))
  expect(url()).toBe(`/decisions/${RUN_ID}`)
  await act(() => router.navigate('/'))
  await user.click((await card('최근 체결')).getByRole('link', { name: '10:21' }))
  expect(url()).toBe('/orders?order=17')
})

it('recent_runs_show_result_reason_and_summary', async () => {
  api()
  open()
  expect(await rowsOf('최근 판단')).toEqual([
    ['10:20', '완료주문 의도 생성거래량이 붙은 한 종목에 진입하고 나머지는 관망한다.', '1건'],
    ['10:10', '완료조치 없음보유 3종목을 유지하고 새로 들어가지 않는다.', '0건'],
    // 모델을 쓰지 못한 실행은 그 원인을, 건너뛴 실행은 그 이유를 보인다.
    ['10:00', '완료모델 보류시간 초과모델 판단을 쓰지 못해 이번 사이클은 유지한다(TIMEOUT).', '0건'],
    ['09:50', '건너뜀시세 오래됨', '0건'],
    // 어제의 실행에는 날짜가 붙는다. 여섯 번째 실행은 나오지 않는다.
    ['14:5012-22', '완료조치 없음마감이 가까워 새로 들어가지 않는다.', '0건'],
  ])
})

it('recent_fills_show_side_price_and_realized_pnl', async () => {
  const stub = api()
  open()
  expect(await rowsOf('최근 체결')).toEqual([
    ['10:21', '가나전자005930', '매수 10주71,200'],
    ['09:47', '다라반도체000660', '매도 3주추정 214,500▲+42,300원'],
  ])
  const fills = await card('최근 체결')
  expect(fills.getByText('매수')).toHaveClass('dir-up')
  expect(fills.getByText('매도')).toHaveClass('dir-down')
  expect(fills.getByRole('img', { name: '상승 42,300원' })).toBeInTheDocument()
  // 오늘의 체결만 묻는다.
  expect(stub.callsTo('GET /api/fills').at(-1)?.query.get('trade_date')).toBe('2026-12-23')
})

it('corrections_are_not_trades', async () => {
  // 정정은 종결 뒤에 금액과 비용을 브로커 값에 맞춘 기록이다. 수량은 0, 가격은 없고 손익은 판 주문에만 있다.
  const fix = { kind: 'ADJ', source: 'rest_trueup', qty: 0, price: null, amount_krw: 0, broker_exec_no: null } as const
  const [buy = sampleFill(), sell = sampleFill()] = sampleFills().items
  api({
    'GET /api/fills': {
      items: [
        { ...sell, ...fix, id: 33, price_estimated: false, realized_pnl_krw: -320, executed_at: at('10:23') },
        { ...buy, ...fix, id: 32, fee_krw: 9, executed_at: at('10:22') },
        buy,
        sell,
      ],
      next_cursor: null,
    },
  })
  open()
  expect(await rowsOf('최근 체결')).toEqual([
    ['10:23', '다라반도체000660', '매도정정▼−320원'],
    ['10:22', '가나전자005930', '매수정정'],
    ['10:21', '가나전자005930', '매수 10주71,200'],
    ['09:47', '다라반도체000660', '매도 3주추정 214,500▲+42,300원'],
  ])
})

it('recent_fills_stop_at_eight', async () => {
  const items = Array.from({ length: 10 }, (_, i) => sampleFill({ id: 60 - i, qty: i + 1 }))
  api({ 'GET /api/fills': { items, next_cursor: '51' } })
  open()
  const trades = (await rowsOf('최근 체결')).map((cells) => cells[2])
  expect(trades).toEqual([1, 2, 3, 4, 5, 6, 7, 8].map((qty) => `매수 ${qty}주71,200`))
})

it('trouble_stands_out_from_success', async () => {
  // 실패와 놓침이 완료와 같은 회색이면 눈에 띄지 않는다.
  const run = (slot: string, over: Parameters<typeof sampleRun>[0]) =>
    sampleRun({ run_id: `run:2026-12-23:cycle:${slot}`, slot, summary_ko: null, ...over })
  api({
    'GET /api/runs': {
      items: [
        run('1020', { status: 'FAILED', outcome: 'ERROR' }),
        run('1010', { status: 'ABANDONED', outcome: null }),
        run('1000', { outcome: 'STALE' }),
        run('0950', { status: 'RUNNING', outcome: null }),
      ],
      next_cursor: null,
    },
    'GET /api/system/jobs': {
      ...sampleJobs(),
      items: [
        sampleJob('pre_market', '08:30', 'missed'),
        sampleJob('intraday_cycle', '09:50', 'interrupted'),
        sampleJob('intraday_cycle', '10:00', 'error'),
        sampleJob('intraday_cycle', '10:10', 'ok'),
        sampleJob('close', '15:35', null),
      ],
    },
  })
  /** 꼬리표와 그 톤을 놓인 순서대로. */
  const tones = (container: HTMLElement) =>
    [...container.querySelectorAll('.chip, .badge')].map((el) => [el.textContent, /tone-(\w+)/.exec(el.className)?.[1]])
  const runs = renderWithProviders(<RecentRunsCard today={TRADE_DATE} />)
  await rowsOf('최근 판단')
  expect(tones(runs.container)).toEqual([
    ['실패', 'serious'],
    ['오류', 'serious'],
    ['중단됨', 'warning'],
    ['완료', 'neutral'],
    ['시한 초과 폐기', 'warning'],
    ['실행 중', 'info'],
  ])
  runs.unmount()

  const { container } = renderWithProviders(<ScheduleCard />)
  await rowsOf('오늘 일정')
  expect(tones(container)).toEqual([
    ['놓침', 'warning'],
    ['완료', 'good'],
    ['오류 1회', 'serious'],
    ['중단됨 1회', 'warning'],
    ['예정', 'neutral'],
  ])
})

it('schedule_shows_progress_and_next', async () => {
  api({
    'GET /api/system/jobs': {
      ...sampleJobs(),
      items: [
        // 10:19에 켜서 앞의 칸에는 기록이 없고, 뒤에는 사람이 돌린 실행이 하나 붙는다.
        sampleJob('pre_market', '08:30', null),
        ...sampleJobs().items.slice(1),
        sampleJob('eod_report', null, 'ok', { trigger: 'manual', started_at: '2026-12-23T01:22:00Z' }),
      ],
    },
  })
  open()
  expect(await rowsOf('오늘 일정')).toEqual([
    ['장 전 점검', '08:30', '기록 없음'],
    ['장중 판단', '09:50 ~ 10:40', '완료오류 1회4/6회다음 10:30'],
    ['장 마감 처리', '15:35', '예정'],
    ['일일 리포트', '10:22 수동', '완료'],
  ])
})

it('schedule_not_published', async () => {
  const message = '오늘 일정이 아직 게시되지 않았습니다'
  api({ 'GET /api/system/jobs': { ...sampleJobs(), plan_published: false, items: [] } })
  const first = renderWithProviders(<ScheduleCard />)
  expect(await screen.findByText(message)).toBeInTheDocument()
  expect((await card('오늘 일정')).queryByRole('table')).not.toBeInTheDocument()
  first.unmount()

  // 일정이 없어도 이미 돈 작업은 보인다.
  const boot = sampleJob('plan_day', null, 'error', { trigger: 'boot', started_at: '2026-12-23T01:19:00Z' })
  api({ 'GET /api/system/jobs': { ...sampleJobs(), plan_published: false, items: [boot] } })
  const second = renderWithProviders(<ScheduleCard />)
  expect(await rowsOf('오늘 일정')).toEqual([['일정 수립', '10:19 시작', '오류']])
  expect(screen.getByText(message)).toBeInTheDocument()
  second.unmount()

  api()
  renderWithProviders(<ScheduleCard />)
  await rowsOf('오늘 일정')
  expect(screen.queryByText(message)).not.toBeInTheDocument()
})

it('llm_meter_null_budget', async () => {
  const unknown = /일일 한도를 아직 확인하지 못했습니다/
  api()
  const first = renderWithProviders(<LlmCostCard />)
  const known = await card('모델 비용')
  expect(await known.findByRole('meter')).toBeInTheDocument()
  expect(known.getByText('사용 0.4213 / 한도 5.00 USD')).toBeInTheDocument()
  expect(known.queryByText(unknown)).not.toBeInTheDocument()
  first.unmount()

  api({ 'GET /api/llm/usage': sampleUsage({ daily_budget_usd: null }) })
  renderWithProviders(<LlmCostCard />)
  const missing = await card('모델 비용')
  expect(await missing.findByText(unknown)).toBeInTheDocument()
  // 한도를 모르면 비율도 없다.
  expect(missing.queryByRole('meter')).not.toBeInTheDocument()
  expect(missing.getByText(/사용 0\.4213 USD/)).toBeInTheDocument()
})

it('llm_usage_lists_only_today', async () => {
  api()
  const first = renderWithProviders(<LlmCostCard />)
  const usage = await card('모델 비용')
  expect(await usage.findByRole('heading', { name: 'claude-test' })).toBeInTheDocument()
  expect(usage.queryByText('claude-yesterday')).not.toBeInTheDocument()
  const values = usage.getAllByRole('definition').map((dd) => [dd.previousElementSibling?.textContent, dd.textContent])
  expect(values).toEqual([
    ['호출', '9회'],
    ['실패', '1회'],
    ['입력 토큰', '182.4k'],
    ['출력 토큰', '12.3k'],
    ['비용', '$0.4213'],
  ])
  first.unmount()

  api({ 'GET /api/llm/usage': sampleUsage({ items: [], spend_today_usd_micros: 0, breaker: null }) })
  renderWithProviders(<LlmCostCard />)
  const idle = await card('모델 비용')
  expect(await idle.findByText('오늘 모델 호출이 없습니다.')).toBeInTheDocument()
  expect(idle.getByText('기록 없음')).toBeInTheDocument()
})

it('empty_day_says_what_is_missing', async () => {
  const none = { items: [], next_cursor: null }
  api({
    'GET /api/equity': none,
    'GET /api/runs': none,
    'GET /api/fills': none,
    'GET /api/system/jobs': { ...sampleJobs(), items: [] },
  })
  open()
  for (const [title, text] of [
    ['자산 흐름', '아직 그릴 자료가 부족합니다'],
    ['최근 판단', '아직 실행한 판단이 없습니다'],
    ['최근 체결', '오늘 체결이 없습니다'],
    ['오늘 일정', '오늘 예정된 작업이 없습니다'],
  ] as const) {
    expect(await (await card(title)).findByText(text), title).toBeInTheDocument()
  }
})

it('failed_card_leaves_the_others', async () => {
  const stub = api({ 'GET /api/runs': apiError(503, 'ledger_unavailable') })
  const { user } = open()
  const runs = await card('최근 판단')
  expect(await runs.findByText('원장이 잠시 응답하지 않습니다')).toBeInTheDocument()
  expect(await rowsOf('최근 체결')).toHaveLength(2)
  expect(await tile('총자산')).toHaveTextContent('10,123,000원')
  expect(screen.getAllByTestId('query-error')).toHaveLength(1)
  stub.set('GET /api/runs', sampleRuns())
  await user.click(runs.getByRole('button', { name: '다시 시도' }))
  expect(await rowsOf('최근 판단')).toHaveLength(5)
})

it('tiles_wait_in_place_then_fail_alone', async () => {
  let answer: (value: unknown) => void = () => {}
  const stub = api({ 'GET /api/overview': () => new Promise((resolve) => (answer = resolve)) })
  const { queryClient } = open()
  expect(await rowsOf('최근 체결')).toHaveLength(2)
  expect(screen.getAllByText('불러오는 중')).toHaveLength(8)
  await act(async () => answer(apiError(503, 'ledger_unavailable')))
  expect(await screen.findByTestId('query-error')).toBeInTheDocument()
  expect(screen.queryByText('불러오는 중')).not.toBeInTheDocument()
  // 숫자를 모르는 동안에는 기준 시각도 적지 않는다.
  expect(screen.getByRole('heading', { level: 1 }).parentElement).toHaveTextContent(/^개요$/)

  // 폴링이 다시 읽는 동안에도 안내와 단추가 그 자리에 있고, 답이 오면 숫자로 바뀐다.
  act(() => void queryClient.refetchQueries({ queryKey: ['overview'] }))
  await waitFor(() => expect(stub.callsTo('GET /api/overview')).toHaveLength(2))
  expect(screen.getByTestId('query-error')).toBeInTheDocument()
  expect(screen.queryByText('불러오는 중')).not.toBeInTheDocument()
  await act(async () => answer(sampleOverview()))
  expect(await tile('총자산')).toHaveTextContent('10,123,000원')
  expect(screen.queryByTestId('query-error')).not.toBeInTheDocument()
})

it('trade_date_falls_back_to_the_overview_without_ticks', async () => {
  const stub = api()
  open('/?range=30d', { tick: false })
  expect(await screen.findByRole('img', { name: /^최근 30일 자산:/ })).toBeInTheDocument()
  expect(stub.callsTo('GET /api/equity').map((c) => c.query.get('to'))).toEqual(['2026-12-23'])
})

it('today_follows_whichever_source_moved_on', async () => {
  const cases: [tick: string, asked: string, today: string][] = [
    // 스트림이 끊긴 채 자정을 넘기면 틱의 날짜는 멈춰 있고, 이어지는 조회만 새 거래일을 안다.
    ['2026-12-23', '2026-12-24', '2026-12-24'],
    // 자정 직후에는 틱이 먼저 바뀐다.
    ['2026-12-24', '2026-12-23', '2026-12-24'],
  ]
  for (const [tick, asked, today] of cases) {
    const stub = api({ 'GET /api/overview': sampleOverview({ trade_date: asked, as_of: at('08:40', asked) }) })
    const { unmount } = open('/?range=30d', { tick: false })
    setServerNow(at('08:41', tick))
    await tile('총자산')
    const last = (route: string, name: string) => stub.callsTo(route).at(-1)?.query.get(name)
    await waitFor(() => expect(last('GET /api/fills', 'trade_date'), `${tick} ${asked}`).toBe(today))
    expect(last('GET /api/equity', 'to')).toBe(today)
    unmount()
  }
})

it('ranges_without_today_mirror_the_overview', async () => {
  // 틱도 개요도 없으면 며칠부터 물어야 할지 모른다. 끝나지 않는 뼈대 대신 개요의 실패를 보인다.
  const stub = api({ 'GET /api/overview': apiError(503, 'ledger_unavailable') })
  const { user } = open('/?range=30d', { tick: false })
  const equity = await card('자산 흐름')
  expect(await equity.findByTestId('query-error')).toBeInTheDocument()
  expect(equity.queryByText('불러오는 중')).not.toBeInTheDocument()
  expect(stub.callsTo('GET /api/equity')).toEqual([])
  stub.set('GET /api/overview', sampleOverview())
  await user.click(equity.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByRole('img', { name: /^최근 30일 자산:/ })).toBeInTheDocument()
  expect(stub.callsTo('GET /api/equity').map((c) => c.query.get('to'))).toEqual(['2026-12-23'])
})

it('sends_no_post', async () => {
  const stub = api({
    'GET /api/overview': sampleOverview({
      counts: sampleCounts({ pending_approvals: 1, needs_operator_orders: 1, blocking_diffs: 1 }),
    }),
  })
  const { user } = open()
  await rowsOf('최근 판단')
  await rowsOf('최근 체결')
  await rowsOf('오늘 일정')
  for (const radio of screen.getAllByRole('radio')) await user.click(radio)
  for (const button of await screen.findAllByRole('button')) await user.click(button)
  const paths = [
    '/api/equity',
    '/api/fills',
    '/api/llm/usage',
    '/api/overview',
    '/api/performance/daily',
    '/api/runs',
    '/api/system/jobs',
  ]
  await waitFor(() => expect([...new Set(stub.calls.map((c) => c.path))].sort()).toEqual(paths))
  expect(stub.calls.filter((c) => c.method !== 'GET')).toEqual([])
})

/** recharts로 그리는 차트와 작은 꺾은선. jsdom에서도 100×100 크기로 실제 도형이 그려진다. */
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { expect, it } from 'vitest'
import { DASH } from '../lib/format.ts'
import { EquityChart, type EquityChartProps } from './EquityChart.tsx'
import { PnlBars, type PnlDay } from './PnlBars.tsx'
import { Sparkline } from './Sparkline.tsx'

const OPEN = Date.parse('2026-12-23T09:00:00+09:00')
/** 10시, 11시, 12시의 자산. */
const POINTS = [10_000_000, 10_050_000, 10_123_000].map((equity_krw, i) => ({ x: OPEN + (i + 1) * 3_600_000, equity_krw }))
const DAYS: PnlDay[] = [
  { trade_date: '2026-12-18', pnl_krw: 50_000 },
  { trade_date: '2026-12-21', pnl_krw: -30_000 },
  { trade_date: '2026-12-22', pnl_krw: 0 },
  { trade_date: '2026-12-23', pnl_krw: 20_000 },
]

const equity = (over: Partial<EquityChartProps> = {}) => (
  <EquityChart id="equity" title="당일 자산" mode="intraday" points={POINTS} {...over} />
)
const pnl = (days: readonly PnlDay[] = DAYS) => <PnlBars id="pnl" title="일별 손익" days={days} />

const texts = (root: ParentNode, selector: string) => [...root.querySelectorAll(selector)].map((el) => el.textContent)
const numberOf = (el: Element | null | undefined, name: string) => Number(el?.getAttribute(name))
const tableRows = () =>
  within(screen.getByTestId('chart-table'))
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))

it('empty_state_below_min_points', () => {
  const cases: [name: string, element: ReactElement, hasTable: boolean][] = [
    ['equity 0', equity({ points: [] }), false],
    ['equity 1', equity({ points: POINTS.slice(0, 1) }), true],
    ['pnl 0', pnl([]), false],
    ['pnl 1', pnl(DAYS.slice(0, 1)), true],
  ]
  for (const [name, element, hasTable] of cases) {
    const { container, unmount } = render(element)
    expect(screen.getByText('아직 그릴 자료가 부족합니다'), name).toBeInTheDocument()
    expect(container.querySelector('.recharts-wrapper'), name).toBeNull()
    expect(screen.queryByRole('img'), name).toBeNull()
    // 점이 하나라도 값은 표로 볼 수 있다. 하나도 없으면 바꿔 볼 표도 없다.
    expect(screen.queryByTestId('chart-table-toggle') !== null, name).toBe(hasTable)
    unmount()
  }
})

const SEVERAL_DAYS = [
  { x: '2026-12-22', equity_krw: 9_900_000 },
  { x: OPEN, equity_krw: 10_000_000 },
  { x: '2026-12-23T06:30:00Z', equity_krw: 10_123_000 },
]
const TABLES: [name: string, id: string, element: ReactElement, at: string, rows: string[][]][] = [
  ['하루 자산', 'equity', equity(), '시각', [['10:00:00', '10,000,000원'], ['11:00:00', '10,050,000원'], ['12:00:00', '10,123,000원']]],
  [
    // 여러 날을 볼 때 순간으로 온 점은 시각까지 적어야 같은 날의 점끼리 구분된다.
    '여러 날 자산',
    'equity',
    equity({ mode: 'daily', points: SEVERAL_DAYS }),
    '일시',
    [['2026-12-22 (화)', '9,900,000원'], ['2026-12-23 09:00', '10,000,000원'], ['2026-12-23 15:30', '10,123,000원']],
  ],
  [
    '일별 손익',
    'pnl',
    pnl(),
    '거래일',
    [['2026-12-18 (금)', '▲+50,000원'], ['2026-12-21 (월)', '▼−30,000원'], ['2026-12-22 (화)', '–0원'], ['2026-12-23 (수)', '▲+20,000원']],
  ],
]

it.each(TABLES)('table_toggle_shows_same_rows: %s', async (_name, id, element, at, rows) => {
  const user = userEvent.setup()
  render(element)
  const toggle = screen.getByTestId('chart-table-toggle')
  expect(toggle).toHaveTextContent('표로 보기')
  expect(screen.queryByTestId('chart-table')).toBeNull()

  await user.click(toggle)
  expect(screen.getAllByRole('columnheader')[0]).toHaveTextContent(at)
  expect(tableRows()).toEqual(rows)
  expect(screen.queryByTestId(`chart-${id}`)).toBeNull()
  // 이름이 바뀌는 단추에 눌림까지 알리면 "차트로 보기, 눌림"이 되어 뜻이 뒤집힌다.
  expect(toggle).toHaveTextContent('차트로 보기')
  expect(toggle).not.toHaveAttribute('aria-pressed')

  await user.click(toggle)
  expect(screen.getByTestId(`chart-${id}`)).toBeInTheDocument()
  expect(screen.queryByTestId('chart-table')).toBeNull()
})

it('table_keeps_points_of_the_same_second', async () => {
  // 가상 시계에서는 한 순간에 자산 기록이 둘 남을 수 있다. 행이 사라지거나 키 경고가 나면 실패한다.
  const twice = [POINTS[0]!, { ...POINTS[0]!, equity_krw: 10_010_000 }, POINTS[1]!]
  render(equity({ points: twice }))
  await userEvent.setup().click(screen.getByTestId('chart-table-toggle'))
  expect(tableRows()).toEqual([['10:00:00', '10,000,000원'], ['10:00:00', '10,010,000원'], ['11:00:00', '10,050,000원']])
})

it('role_img_with_summary', () => {
  const cases: [id: string, element: ReactElement, name: string, height: string][] = [
    ['equity', equity(), '당일 자산: 시작 10,000,000원, 현재 10,123,000원', '240px'],
    ['equity', equity({ height: 180 }), '당일 자산: 시작 10,000,000원, 현재 10,123,000원', '180px'],
    ['pnl', pnl(), '일별 손익: 4거래일 가운데 이익 2일, 손실 1일. 마지막 2026-12-23 (수) +20,000원', '240px'],
  ]
  for (const [id, element, name, height] of cases) {
    const { unmount } = render(element)
    const area = screen.getByRole('img', { name })
    expect(area).toBe(screen.getByTestId(`chart-${id}`))
    expect(area).toHaveStyle({ height })
    unmount()
  }
})

it('pnl_split_positive_negative', () => {
  const { container } = render(pnl())
  const zero = container.querySelector('.recharts-reference-line-line')
  const zeroY = numberOf(zero, 'y1')
  const bars = (fill: string) => [...container.querySelectorAll(`.recharts-bar-rectangle path[fill="${fill}"]`)]
  const up = bars('var(--color-up)')
  const down = bars('var(--color-down)')
  // 0인 날에는 막대가 없다.
  expect(up).toHaveLength(2)
  expect(down).toHaveLength(1)

  // 이익은 0에서 위로, 손실은 아래로 자란다. 길이는 금액에 비례한다.
  const span = (bar: Element | undefined) => [numberOf(bar, 'y'), numberOf(bar, 'y') + numberOf(bar, 'height')].toSorted((a, b) => a - b)
  for (const bar of up) expect(span(bar)[1]).toBeCloseTo(zeroY, 1)
  expect(span(down[0])[0]).toBeCloseTo(zeroY, 1)
  const length = (bar: Element | undefined) => Math.abs(numberOf(bar, 'height'))
  expect(length(up[0]) / length(down[0])).toBeCloseTo(50 / 30, 1)
  // 같은 자리에 쌓이므로 하루의 폭이 반으로 갈리지 않는다.
  const step = (numberOf(up[1], 'x') - numberOf(up[0], 'x')) / 3
  expect(numberOf(down[0], 'x') - numberOf(up[0], 'x')).toBeCloseTo(step, 1)
})

it('equity_line_is_straight_and_single', () => {
  const { container } = render(equity())
  const lines = container.querySelectorAll('.recharts-line-curve')
  expect(lines).toHaveLength(1)
  expect(lines[0]).toHaveAttribute('stroke', 'var(--color-series-1)')
  // 점과 점을 곧게 잇는다. 곡선은 없던 값을 지어낸다.
  expect(lines[0]?.getAttribute('d')).toMatch(/^M[\d.,]+(L[\d.,]+){2}$/)
  expect(container.querySelector('.recharts-line-dots')).toBeNull()
})

/** 눈금 글자는 축과 떨어진 층에 그려진다. */
const ticks = (root: ParentNode, axis: 'xAxis' | 'yAxis') => texts(root, `.recharts-${axis}-tick-labels text`)

it('axis_ticks_by_mode', () => {
  const { container, unmount } = render(equity())
  expect(ticks(container, 'xAxis')).toEqual(['10:00', '11:00', '12:00'])
  expect(ticks(container, 'yAxis')[0]).toBe('1,000만원')
  unmount()

  // 하루에 점이 여럿이어도 날짜는 한 번만 적는다(가운데 날은 좁아서 빠진다).
  const daily = ['2026-12-21', '2026-12-21', '2026-12-21', '2026-12-22', '2026-12-23'].map((x, i) => ({ x, equity_krw: 10_000_000 + i }))
  const month = render(equity({ mode: 'daily', points: daily }))
  expect(ticks(month.container, 'xAxis')).toEqual(['12-21', '12-23'])
  month.unmount()

  const bars = render(pnl()).container
  // 좁은 화면에서는 앞에서부터 들어갈 만큼만 적는다.
  expect(ticks(bars, 'xAxis')).toEqual(['12-18', '12-22'])
  expect(ticks(bars, 'yAxis')).toContain('0원')
})

it('equity_baseline_line', () => {
  const parts = (root: ParentNode) => {
    const line = root.querySelector('.recharts-reference-line-line')
    const label = [...root.querySelectorAll('.recharts-label')].find((el) => el.textContent === '장 시작 자산')
    return { line, lineY: numberOf(line, 'y1'), labelY: label === undefined ? null : numberOf(label, 'y') }
  }
  const { container, rerender } = render(equity())
  expect(parts(container).line).toBeNull()
  expect(parts(container).labelY).toBeNull()

  // 자산이 기준보다 위에서 끝나면 라벨은 선 아래에, 아래에서 끝나면 선 위에 둔다.
  rerender(equity({ baseline: 10_060_000 }))
  const above = parts(container)
  expect(above.line).toHaveAttribute('stroke-dasharray', '6 4')
  expect(above.labelY).toBeGreaterThan(above.lineY)
  rerender(equity({ baseline: 10_060_000, points: POINTS.toReversed().map((p, i) => ({ ...p, x: POINTS[i]?.x ?? 0 })) }))
  const below = parts(container)
  expect(below.labelY).toBeLessThan(below.lineY)

  // 자료의 범위를 벗어난 기준선도 축을 넓혀 보인다.
  rerender(equity({ baseline: 9_500_000 }))
  const far = parts(container)
  const lineEnd = Number(/^M[\d.]+,([\d.]+)/.exec(container.querySelector('.recharts-line-curve')?.getAttribute('d') ?? '')?.[1])
  expect(far.lineY).toBeGreaterThan(lineEnd)
})

// 처음 자산의 기본값이 1억원이다. 하루의 변동은 그 1% 안팎이고 첫 거래 전에는 0이다.
it('equity_axis_at_a_hundred_million', () => {
  const start = 100_000_000
  const cases: [name: string, amounts: number[], flat: boolean][] = [
    ['첫 거래 전', [start, start, start], true],
    // 1,500원은 1억원의 0.0015%다. 절벽처럼 그려지면 큰 손실로 읽힌다.
    ['수수료만 나간 날', [start, 99_998_500, 99_998_500], true],
    ['잃기만 한 날', [start, 99_700_000, 99_100_000], false],
    ['벌기만 한 날', [start, 100_400_000, 101_300_000], false],
  ]
  for (const [name, amounts, flat] of cases) {
    const points = amounts.map((equity_krw, i) => ({ x: OPEN + i * 1_800_000, equity_krw }))
    const { container, unmount } = render(equity({ points, baseline: start }))
    const labels = ticks(container, 'yAxis')
    expect(labels.length, name).toBeGreaterThan(1)
    expect(new Set(labels).size, name).toBe(labels.length)

    // 기준선이 가장자리에 붙으면 라벨(240px 높이에서 20px쯤)이 잘리거나 시각 눈금과 겹친다.
    const plot = container.querySelector('clipPath rect')
    const height = numberOf(plot, 'height')
    const line = numberOf(container.querySelector('.recharts-reference-line-line'), 'y1')
    const fromTop = (line - numberOf(plot, 'y')) / height
    expect(fromTop, name).toBeGreaterThan(0.1)
    expect(fromTop, name).toBeLessThan(0.9)

    const path = container.querySelector('.recharts-line-curve')?.getAttribute('d') ?? ''
    const ys = [...path.matchAll(/,([\d.]+)/g)].map((m) => Number(m[1]))
    expect(ys, name).toHaveLength(3)
    expect((Math.max(...ys) - Math.min(...ys)) / height < 0.05, name).toBe(flat)
    unmount()
  }
})

it('pnl_axis_with_little_or_no_money', () => {
  const cases: [name: string, amounts: number[], from: number, to: number][] = [
    // 거래가 없던 날들. 1원, 2원짜리 눈금은 없는 손익을 있는 것처럼 보이게 한다.
    ['없음', [0, 0, 0], -5_000, 5_000],
    ['몇백 원의 이익', [300, 0, 100], 0, 5_150],
    ['작은 이익뿐', [8_000, 0, 2_000], 0, 9_000],
    ['작은 손실뿐', [-9_900, -500, 0], -10_692, 0],
    ['이익과 손실', [50_000, -30_000, 0], -36_400, 56_400],
  ]
  for (const [name, amounts, from, to] of cases) {
    const days = amounts.map((pnl_krw, i) => ({ trade_date: `2026-12-2${i + 1}`, pnl_krw }))
    const { container, unmount } = render(pnl(days))
    const labels = ticks(container, 'yAxis')
    expect(labels, name).toContain('0원')
    expect(new Set(labels).size, name).toBe(labels.length)
    expect(labels, name).not.toContain('1원')

    // 축의 양 끝을 0과 막대의 자리에서 되짚는다. 막대가 축 밖으로 나가면 어긋난다.
    const plot = container.querySelector('clipPath rect')
    const [top, height] = [numberOf(plot, 'y'), numberOf(plot, 'height')]
    const zeroAt = (numberOf(container.querySelector('.recharts-reference-line-line'), 'y1') - top) / height
    expect(zeroAt, name).toBeCloseTo(to / (to - from), 2)
    const tallest = Math.max(...[...container.querySelectorAll('.recharts-bar-rectangle path')].map((b) => Math.abs(numberOf(b, 'height'))), 0)
    expect(tallest / height, name).toBeCloseTo(Math.max(...amounts.map(Math.abs)) / (to - from), 1)
    unmount()
  }
})

it('tooltip_reads_values_by_keyboard_and_pointer', () => {
  const { container, unmount } = render(equity())
  const tooltip = () => container.querySelector('.recharts-tooltip-wrapper')?.textContent
  expect(tooltip()).toBe('')
  act(() => container.querySelector('svg')?.focus())
  expect(tooltip()).toBe('10,000,000원10:00:00')
  fireEvent.keyDown(container.querySelector('svg')!, { key: 'ArrowRight' })
  expect(tooltip()).toBe('10,050,000원11:00:00')
  unmount()

  const bars = render(pnl()).container
  act(() => bars.querySelector('svg')?.focus())
  fireEvent.keyDown(bars.querySelector('svg')!, { key: 'ArrowRight' })
  expect(bars.querySelector('.recharts-tooltip-wrapper')).toHaveTextContent('▼−30,000원2026-12-21 (월)')
})

it('sparkline_draws_values_inside_its_box', () => {
  const points = () =>
    screen.getByRole('img', { name: '최근 종가' }).querySelector('polyline')?.getAttribute('points')?.split(' ')
  const { rerender } = render(<Sparkline values={[10, 30, 20]} label="최근 종가" width={102} height={22} />)
  // 큰 값이 위에 오고, 선 두께만큼 안쪽에 놓인다.
  expect(points()).toEqual(['1.0,21.0', '51.0,1.0', '101.0,11.0'])
  rerender(<Sparkline values={[5, 5]} label="최근 종가" width={102} height={22} />)
  expect(points()).toEqual(['1.0,11.0', '101.0,11.0'])

  rerender(<Sparkline values={[5]} label="최근 종가" />)
  expect(screen.getByRole('img', { name: '최근 종가: 자료 부족' })).toHaveTextContent(DASH)
})

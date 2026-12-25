/** 라이브러리를 어떻게 부르는지 본다. jsdom에는 캔버스가 없어 차트 자체는 가짜로 바꾼다. */
import { act, render, screen, within } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { StrictMode } from 'react'
import { beforeEach, expect, it, vi } from 'vitest'
import bundle from '../../node_modules/lightweight-charts/dist/lightweight-charts.production.mjs?raw'
import license from '../../node_modules/lightweight-charts/LICENSE?raw'
import type { Schemas } from '../lib/schema.ts'
import type { PriceLine } from './candleAdapter.ts'
import { CandleChart, type CandleChartProps } from './CandleChart.tsx'
import notice from './NOTICE.md?raw'

const lw = vi.hoisted(() => {
  /** 만들어진 차트들. 마지막이 지금 화면의 것이다. */
  const charts: ReturnType<typeof makeChart>[] = []
  /** `position`은 봉 단위로 잰, 오른쪽 끝에서 마지막 봉까지의 거리. 뒤에 봉이 붙으면 보기가 그대로인 만큼 줄어든다. */
  interface TimeState { position: number; barSpacing: number; last: unknown }
  function makeSeries(kind: unknown, options: Record<string, unknown>, pane: number, time: TimeState) {
    return {
      kind,
      options,
      pane,
      setData: vi.fn((data: { time: unknown }[]) => {
        const at = data.findIndex((d) => d.time === time.last)
        if (at >= 0) time.position -= data.length - 1 - at
        time.last = data.at(-1)?.time
      }),
      update: vi.fn(),
      createPriceLine: vi.fn((o: { price: number }) => ({ id: o.price })),
      removePriceLine: vi.fn(),
    }
  }
  function makeChart(el: HTMLElement, options: Record<string, never>) {
    const series: ReturnType<typeof makeSeries>[] = []
    const panes = [{ setStretchFactor: vi.fn() }, { setStretchFactor: vi.fn() }]
    const fitContent = vi.fn()
    const time: TimeState = { position: 0, barSpacing: 12, last: undefined }
    return {
      el,
      options,
      series,
      time,
      stretch: panes.map((p) => p.setStretchFactor),
      fitContent,
      setMarkers: vi.fn(),
      hover: null as ((param: { time?: unknown }) => void) | null,
      removed: vi.fn(),
      api: {
        addSeries: (kind: unknown, o: Record<string, unknown>, pane = 0) => {
          const s = makeSeries(kind, o, pane, time)
          series.push(s)
          return s
        },
        panes: () => panes,
        timeScale: () => ({
          fitContent,
          options: () => ({ barSpacing: time.barSpacing }),
          scrollPosition: () => time.position,
          scrollToPosition: (position: number) => {
            time.position = position
          },
        }),
        subscribeCrosshairMove(fn: (p: { time?: unknown }) => void) {
          const chart = charts.find((c) => c.api === this)
          if (chart) chart.hover = fn
        },
        remove() {
          charts.find((c) => c.api === this)?.removed()
        },
      },
    }
  }
  return {
    charts,
    createChart: (el: HTMLElement, options: Record<string, never>) => {
      const chart = makeChart(el, options)
      charts.push(chart)
      return chart.api
    },
    createSeriesMarkers: () => ({ setMarkers: charts.at(-1)?.setMarkers }),
  }
})

vi.mock('lightweight-charts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('lightweight-charts')>()),
  createChart: lw.createChart,
  createSeriesMarkers: lw.createSeriesMarkers,
}))

beforeEach(() => {
  lw.charts.length = 0
})

const T0 = Date.parse('2026-12-23T09:00:00+09:00') / 1000
const KST = 9 * 3600

function candle(i: number, over: Partial<Schemas['CandleOut']> = {}): Schemas['CandleOut'] {
  const t = T0 + i * 60
  const base = { open: 71_000 + i, high: 71_300 + i, low: 70_900 + i, close: 71_200 + i }
  return { t, start_at: new Date(t * 1000).toISOString(), ...base, volume: 10_000 + i, turnover_krw: null, complete: true, ...over }
}

function fill(i: number, over: Partial<Schemas['MarkerOut']> = {}): Schemas['MarkerOut'] {
  const t = T0 + i * 60 + 5
  return {
    t, at: new Date(t * 1000).toISOString(), kind: 'fill', ref_id: `f${i}`, side: 'BUY', qty: 10, price: 71_100,
    action: null, result: null, order_id: null, run_id: null, text_ko: null, ...over,
  }
}

const CANDLES = [candle(0), candle(1), candle(2)]
/** 사흘 치. */
const DAYS = [candle(-2 * 1440), candle(-1440), candle(0)]
const LINES: PriceLine[] = [
  { price: 71_400, title: '평단', style: 'dashed' },
  { price: 92_500, title: '상한가', style: 'dotted' },
]

function show(over: Partial<CandleChartProps> = {}) {
  const props: CandleChartProps = { symbol: '005930', interval: '1m', candles: CANDLES, ...over }
  const view = render(<CandleChart {...props} />)
  return {
    ...view,
    update: (next: Partial<CandleChartProps>) => view.rerender(<CandleChart {...props} {...next} />),
  }
}

/** 지금 화면의 차트. */
function chart() {
  const current = lw.charts.at(-1)
  if (current === undefined) throw new Error('차트를 만들지 않았습니다')
  const [candles, volumes] = current.series
  if (candles === undefined || volumes === undefined) throw new Error('계열이 둘이 아닙니다')
  return { ...current, candles, volumes, hoverAt: (time?: unknown) => act(() => current.hover?.({ time })) }
}

it('creates_chart_with_attribution_logo_off', () => {
  show()
  expect(lw.charts).toHaveLength(1)
  const { el, options } = chart()
  expect(el).toBe(screen.getByTestId('candle-chart'))
  // 로고를 켜면 라이브러리가 스타일 요소를 주입해 CSP에 막힌다.
  expect(options).toMatchObject({
    autoSize: true,
    layout: { attributionLogo: false, textColor: '#9c9c9c', background: { color: '#191919' }, panes: { enableResize: false } },
    grid: { vertLines: { visible: false }, horzLines: { color: '#303030' } },
    timeScale: { timeVisible: true, secondsVisible: false, shiftVisibleRangeOnNewBar: false },
    localization: { locale: 'ko-KR', dateFormat: 'yyyy-MM-dd' },
  })
  const { priceFormatter } = options.localization as { priceFormatter: (p: number) => string }
  expect(priceFormatter(71_234.6)).toBe('71,235')
})

it('time_axis_shows_clock_only_for_minutes', () => {
  show({ interval: '1d', candles: DAYS })
  expect(chart().options).toMatchObject({ timeScale: { timeVisible: false } })
})

it('volume_series_in_pane_one', async () => {
  const { CandlestickSeries, HistogramSeries } = await import('lightweight-charts')
  show()
  const { candles, volumes, series, stretch } = chart()
  expect(series).toHaveLength(2)
  expect(candles).toMatchObject({ kind: CandlestickSeries, pane: 0 })
  expect(candles.options).toMatchObject({
    upColor: '#eb6263', borderUpColor: '#eb6263', wickUpColor: '#eb6263',
    downColor: '#338ced', borderDownColor: '#338ced', wickDownColor: '#338ced',
    priceFormat: { type: 'price', precision: 0, minMove: 1 },
  })
  expect(volumes).toMatchObject({ kind: HistogramSeries, pane: 1 })
  expect(volumes.options).toMatchObject({ priceFormat: { type: 'volume' }, priceLineVisible: false })
  expect(stretch.map((s) => s.mock.calls)).toEqual([[[3]], [[1]]])
})

it('uses_set_data_never_update', () => {
  const view = show({ markers: [fill(1)] })
  const { candles, volumes, setMarkers } = chart()
  expect(candles.setData).toHaveBeenCalledOnce()
  expect(candles.setData.mock.lastCall?.[0]).toHaveLength(3)
  expect(setMarkers.mock.lastCall?.[0]).toMatchObject([{ time: T0 + 60 + KST, shape: 'arrowUp', text: '매수 10' }])

  // 마지막 봉이 고쳐지고 지난 봉이 늦게 와도 통째로 바꾼다.
  view.update({ candles: [candle(2, { close: 70_000 }), candle(1), candle(0)] })
  expect(lw.charts).toHaveLength(1)
  expect(candles.setData).toHaveBeenCalledTimes(2)
  expect(volumes.setData).toHaveBeenCalledTimes(2)
  const bars = candles.setData.mock.lastCall?.[0] as { time: number; close: number }[]
  expect(bars.map((b) => b.time)).toEqual([T0 + KST, T0 + 60 + KST, T0 + 120 + KST])
  expect(bars[2]?.close).toBe(70_000)
  expect(candles.update).not.toHaveBeenCalled()
  expect(volumes.update).not.toHaveBeenCalled()
})

it('live_price_does_not_touch_the_chart', () => {
  // 시세는 1초에 몇 번씩 온다. 화면이 다시 그려져도 봉과 가격선은 그대로다.
  const view = show({ livePrice: 71_000, priceLines: LINES })
  const { candles, setMarkers } = chart()
  view.update({ livePrice: 71_500, priceLines: structuredClone(LINES) })
  expect(screen.getByTestId('candle-readout')).toHaveTextContent('현재가 71,500')
  expect(candles.setData).toHaveBeenCalledOnce()
  expect(setMarkers).toHaveBeenCalledOnce()
  expect(candles.createPriceLine).toHaveBeenCalledTimes(2)
})

it('removes_chart_on_unmount', () => {
  const view = show()
  const { removed } = chart()
  expect(removed).not.toHaveBeenCalled()
  view.unmount()
  expect(removed).toHaveBeenCalledOnce()
})

it('strict_mode_leaves_one_live_chart', () => {
  render(
    <StrictMode>
      <CandleChart symbol="005930" interval="1m" candles={CANDLES} />
    </StrictMode>,
  )
  expect(lw.charts).toHaveLength(2)
  expect(lw.charts.map((c) => c.removed.mock.calls.length)).toEqual([1, 0])
  // 다시 만든 차트도 자료를 받고 화면에 맞춰진다.
  expect(chart().candles.setData).toHaveBeenCalled()
  expect(chart().fitContent).toHaveBeenCalledOnce()
})

it('fit_content_only_on_symbol_or_interval', () => {
  const view = show()
  const first = chart()
  expect(first.fitContent).toHaveBeenCalledOnce()

  // 봉이 더해져도 사용자가 확대해 둔 자리를 지킨다.
  view.update({ candles: [...CANDLES, candle(3)] })
  view.update({ markers: [fill(1)] })
  expect(first.fitContent).toHaveBeenCalledOnce()

  view.update({ symbol: '000660' })
  expect(first.fitContent).toHaveBeenCalledTimes(2)
  expect(lw.charts).toHaveLength(1)

  view.update({ symbol: '000660', interval: '1d', candles: DAYS })
  expect(lw.charts).toHaveLength(2)
  expect(first.removed).toHaveBeenCalledOnce()
  expect(chart().fitContent).toHaveBeenCalledOnce()
})

it('view_follows_new_and_backfilled_bars', () => {
  // 봉 하나가 12px이면 오른쪽에 남겨 두는 48px은 네 칸이다.
  const cases: [name: string, before: number, older: number, newer: number, after: number][] = [
    ['새 봉은 빈 자리부터 채운다', 50, 0, 3, 47],
    ['자리가 모자라면 여백을 남기고 민다', 5, 0, 3, 4],
    ['한꺼번에 많이 와도 마지막 봉이 보인다', 50, 0, 200, 4],
    ['사용자가 좁혀 둔 여백은 넓히지 않는다', 1, 0, 1, 1],
    ['새 봉이 없으면 움직이지 않는다', 50, 0, 0, 50],
    ['앞쪽이 뒤늦게 채워지면 빈 자리를 여백까지 줄인다', 50, 100, 0, 4],
    ['지난 봉을 보고 있으면 새 봉이 와도 그대로다', -20, 0, 2, -22],
    ['지난 봉을 보고 있으면 앞쪽이 채워져도 그대로다', -20, 100, 0, -20],
  ]
  for (const [name, before, older, newer, after] of cases) {
    const view = show()
    const { time } = chart()
    time.position = before
    view.update({ candles: Array.from({ length: older + CANDLES.length + newer }, (_, i) => candle(i - older)) })
    expect(time.position, name).toBe(after)
    view.unmount()
  }
})

it('price_lines_recreated', async () => {
  const { LineStyle } = await import('lightweight-charts')
  const view = show({ priceLines: LINES })
  const { candles } = chart()
  expect(candles.createPriceLine.mock.calls.map(([o]) => o)).toEqual([
    expect.objectContaining({ price: 71_400, title: '평단', lineStyle: LineStyle.Dashed, lineWidth: 1, color: '#9c9c9c' }),
    expect.objectContaining({ price: 92_500, title: '상한가', lineStyle: LineStyle.Dotted }),
  ])
  expect(candles.removePriceLine).not.toHaveBeenCalled()

  view.update({ priceLines: [{ price: 70_900, title: '손절', style: 'dashed' }] })
  expect(candles.removePriceLine.mock.calls).toEqual([[{ id: 71_400 }], [{ id: 92_500 }]])
  expect(candles.createPriceLine).toHaveBeenCalledTimes(3)
  view.update({ priceLines: [] })
  expect(candles.removePriceLine.mock.lastCall).toEqual([{ id: 70_900 }])

  // 축 밖의 선도 값은 읽을 수 있다.
  view.update({ priceLines: LINES })
  expect(screen.getByText('평단 71,400 · 상한가 92,500')).toBeInTheDocument()
})

it('autoscale_includes_nearby_price_lines', () => {
  const view = show({ priceLines: [{ price: 70_500, title: '손절', style: 'dashed' }] })
  const provider = chart().candles.options.autoscaleInfoProvider as (original: () => unknown) => unknown
  const margins = { above: 1, below: 2 }
  const original = () => ({ priceRange: { minValue: 70_900, maxValue: 71_300 }, margins })
  expect(provider(original)).toEqual({ priceRange: { minValue: 70_500, maxValue: 71_300 }, margins })
  view.update({ priceLines: [] })
  expect(provider(original)).toEqual(original())
  // 보이는 봉이 하나도 없을 때.
  expect(provider(() => null)).toBeNull()
  expect(provider(() => ({ priceRange: null }))).toEqual({ priceRange: null })
})

it('readout_shows_last_bar_and_live_price', () => {
  show({ livePrice: 71_999 })
  const readout = screen.getByTestId('candle-readout')
  expect(readout).toHaveTextContent('12-23 09:02시 71,002고 71,302저 70,902종 71,202거래량 10,002현재가 71,999')

  // 지난 봉을 가리키는 동안 현재가를 함께 두면 그 봉의 값으로 읽힌다.
  chart().hoverAt(T0 + KST)
  expect(readout).toHaveTextContent(/^12-23 09:00시 71,000고 71,300저 70,900종 71,200거래량 10,000$/)
  chart().hoverAt(undefined)
  expect(readout).toHaveTextContent('현재가 71,999')
  chart().hoverAt(T0 + KST - 60)
  expect(readout).toHaveTextContent('12-23 09:02')
})

it('readout_daily_shows_date', () => {
  show({ interval: '1d', candles: DAYS, livePrice: 71_999 })
  expect(screen.getByTestId('candle-readout')).toHaveTextContent(/^2026-12-23 \(수\).*현재가 71,999$/)
  chart().hoverAt('2026-12-21')
  expect(screen.getByTestId('candle-readout')).toHaveTextContent(/^2026-12-21 \(월\)시 68,120.*거래량 7,120$/)
})

it('unplaced_markers_listed_under_chart_and_in_table', async () => {
  show({ markers: [fill(-60, { qty: 3 }), fill(1), fill(1, { ref_id: 'd1', kind: 'decision', result: 'REJECTED' })] })
  expect(screen.getByText('차트에 없는 시각의 표식 1건')).toBeInTheDocument()
  expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['2026-12-23 08:00:05 매수 3 @ 71,100원'])
  expect(chart().setMarkers.mock.lastCall?.[0]).toHaveLength(2)

  await userEvent.click(screen.getByTestId('chart-table-toggle'))
  const rows = within(screen.getByTestId('chart-table')).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell').map((c) => c.textContent))
  expect(rows).toEqual([
    ['12-23 08:00', '—', '—', '—', '—', '—', '매수 3'],
    ['12-23 09:00', '71,000', '71,300', '70,900', '71,200', '10,000', ''],
    ['12-23 09:01', '71,001', '71,301', '70,901', '71,201', '10,001', '매수 10, 미실행'],
    ['12-23 09:02', '71,002', '71,302', '70,902', '71,202', '10,002', ''],
  ])
})

it('table_time_column_follows_interval', async () => {
  const cases: [over: Partial<CandleChartProps>, header: string, first: string][] = [
    [{}, '일시', '12-23 09:00'],
    [{ interval: '1d', candles: DAYS }, '거래일', '2026-12-21 (월)'],
  ]
  for (const [over, header, first] of cases) {
    const { unmount } = show(over)
    await userEvent.click(screen.getByTestId('chart-table-toggle'))
    expect(screen.getAllByRole('columnheader')[0]).toHaveTextContent(header)
    expect(screen.getAllByRole('cell')[0]).toHaveTextContent(first)
    unmount()
  }
})

it('too_few_candles_show_empty_state', () => {
  // 표식이 여럿이어도 봉이 모자라면 차트를 그리지 않는다.
  show({ candles: [candle(0)], markers: [fill(-9), fill(-8), fill(-7)] })
  expect(lw.charts).toHaveLength(0)
  expect(screen.queryByTestId('chart-candle')).toBeNull()
  expect(screen.getByText('아직 그릴 자료가 부족합니다')).toBeInTheDocument()
  expect(screen.getByTestId('chart-table-toggle')).toBeInTheDocument()
})

it('chart_area_is_described', () => {
  show({ height: 300 })
  const area = screen.getByRole('img', { name: '005930 1분봉 3개: 마지막 종가 71,202원, 최고 71,302원, 최저 70,900원' })
  expect(area).toBe(screen.getByTestId('chart-candle'))
  expect(area).toHaveStyle({ height: '300px' })
  // 그림으로 읽히는 영역 안의 글자와 링크는 낭독되지 않으므로 밖에 둔다.
  expect(within(area).queryByRole('link')).toBeNull()
  expect(area).not.toContainElement(screen.getByTestId('candle-readout'))
})

it('attribution_link_present', () => {
  show()
  const link = screen.getByRole('link', { name: '차트: TradingView Lightweight Charts' })
  expect(link).toHaveAttribute('href', 'https://www.tradingview.com/')
  expect(link).toHaveAttribute('target', '_blank')
  expect(link).toHaveAttribute('rel', 'noopener noreferrer')
})

it('notice_matches_installed_package', () => {
  const header = /\/\*!.*?\*\//s.exec(bundle)?.[0] ?? ''
  expect(license).toContain('Apache License')
  expect(header).toContain('TradingView')
  expect(notice).toContain(license.trim())
  expect(notice).toContain(header)
  // 화면의 출처 링크에도 같은 저작권 줄이 있다.
  show()
  const copyright = /Copyright .*Inc\./.exec(header)?.[0]
  const terms = /Licensed under Apache License [\d.]+/.exec(header)?.[0]
  expect(screen.getByRole('link')).toHaveAttribute('title', `${copyright} ${terms}`)
})

import { expect, it } from 'vitest'
import type { Schemas } from '../lib/schema.ts'
import { includeLines, markerText, type PriceLine, toCandleSeries, toMarkers } from './candleAdapter.ts'

const T0 = Date.parse('2026-12-23T09:00:00+09:00') / 1000
/** 라이브러리에는 시간대가 없어 KST의 벽시계 시각을 UTC인 것처럼 넘긴다. */
const KST = 9 * 3600

function candle(t: number, over: Partial<Schemas['CandleOut']> = {}): Schemas['CandleOut'] {
  const start_at = new Date(t * 1000).toISOString()
  return { t, start_at, open: 100, high: 120, low: 90, close: 110, volume: 7, turnover_krw: null, complete: true, ...over }
}

function marker(t: number, over: Partial<Schemas['MarkerOut']> = {}): Schemas['MarkerOut'] {
  return {
    t,
    at: new Date(t * 1000).toISOString(),
    kind: 'fill',
    ref_id: `m${t}`,
    side: 'BUY',
    qty: 10,
    price: 100,
    action: null,
    result: null,
    order_id: null,
    run_id: null,
    text_ko: null,
    ...over,
  }
}

const PRICE_COLORS = { up: '#ff0000', down: '#0000ff' }
const COLORS = { up: 'U', down: 'D', decision: 'S', rejected: 'I' }

it('sorts_and_dedupes_keep_last', () => {
  const items = [candle(T0 + 120), candle(T0, { close: 1 }), candle(T0 + 60), candle(T0, { close: 2, volume: 9 })]
  const before = structuredClone(items)
  const { bars, volumes } = toCandleSeries(items, '1m', PRICE_COLORS)
  expect(bars.map((b) => b.time)).toEqual([T0 + KST, T0 + 60 + KST, T0 + 120 + KST])
  expect(bars[0]).toEqual({ time: T0 + KST, open: 100, high: 120, low: 90, close: 2 })
  expect(volumes.map((v) => [v.time, v.value])).toEqual([[T0 + KST, 9], [T0 + 60 + KST, 7], [T0 + 120 + KST, 7]])
  // 조회 캐시의 배열이므로 제자리에서 정렬하면 안 된다.
  expect(items).toEqual(before)
})

it('minute_time_shifted_to_kst', () => {
  const [bar] = toCandleSeries([candle(T0)], '1m', PRICE_COLORS).bars
  expect(new Date(Number(bar?.time) * 1000).toISOString()).toBe('2026-12-23T09:00:00.000Z')
})

it('daily_time_is_date_string', () => {
  const midnight = Date.parse('2026-12-23T00:00:00+09:00') / 1000
  // KST 자정과 장 마감은 UTC로 날짜가 다르지만 같은 거래일이다. 같은 날의 봉은 하나만 남는다.
  const { bars } = toCandleSeries([candle(midnight, { close: 1 }), candle(midnight + 55_800, { close: 2 })], '1d', PRICE_COLORS)
  expect(bars.map((b) => [b.time, b.close])).toEqual([['2026-12-23', 2]])
})

it('volume_color_follows_candle', () => {
  const closes: [close: number, color: string][] = [
    [110, 'rgba(255, 0, 0, 0.5)'],
    [90, 'rgba(0, 0, 255, 0.5)'],
    [100, 'rgba(255, 0, 0, 0.5)'],
  ]
  for (const [close, color] of closes) {
    expect(toCandleSeries([candle(T0, { close })], '1m', PRICE_COLORS).volumes[0]?.color, String(close)).toBe(color)
  }
})

it('markers_snap_to_bar', () => {
  const minute = toCandleSeries([candle(T0), candle(T0 + 60)], '1m', PRICE_COLORS).bars
  const times = [T0 + 119, T0 + 59, T0]
  const { placed, unplaced } = toMarkers(times.map((t) => marker(t)), minute, '1m', COLORS)
  expect(placed.map((p) => p.time)).toEqual([T0 + KST, T0 + KST, T0 + 60 + KST])
  expect(unplaced).toEqual([])

  const daily = toCandleSeries([candle(T0 - 9 * 3600)], '1d', PRICE_COLORS).bars
  expect(toMarkers([marker(T0 + 19_000)], daily, '1d', COLORS).placed[0]?.time).toBe('2026-12-23')
})

it('unplaced_markers_returned', () => {
  const { bars } = toCandleSeries([candle(T0), candle(T0 + 120)], '1m', PRICE_COLORS)
  const early = marker(T0 - 1)
  const gap = marker(T0 + 61)
  const { placed, unplaced } = toMarkers([gap, marker(T0 + 1), early], bars, '1m', COLORS)
  expect(placed.map((p) => p.time)).toEqual([T0 + KST])
  expect(unplaced).toEqual([early, gap])
  expect(toMarkers([gap], [], '1m', COLORS)).toEqual({ placed: [], unplaced: [gap] })
})

it('marker_mapping_matrix', () => {
  const { bars } = toCandleSeries([candle(T0)], '1m', PRICE_COLORS)
  const cases: [Partial<Schemas['MarkerOut']>, position: string, shape: string, color: string, text: string][] = [
    [{ kind: 'fill', side: 'BUY', qty: 1200 }, 'belowBar', 'arrowUp', 'U', '매수 1,200'],
    [{ kind: 'fill', side: 'SELL', qty: 3 }, 'aboveBar', 'arrowDown', 'D', '매도 3'],
    [{ kind: 'decision', result: 'ACCEPTED', side: null, qty: null }, 'aboveBar', 'circle', 'S', '판단'],
    [{ kind: 'decision', result: 'CLAMPED', side: null, qty: null }, 'aboveBar', 'circle', 'S', '판단'],
    [{ kind: 'decision', result: 'REJECTED', side: null, qty: null }, 'aboveBar', 'square', 'I', '미실행'],
  ]
  for (const [over, position, shape, color, text] of cases) {
    const m = marker(T0, over)
    expect(toMarkers([m], bars, '1m', COLORS).placed).toEqual([{ time: T0 + KST, position, shape, color, text }])
    expect(markerText(m)).toBe(text)
  }
  expect(markerText(marker(T0, { qty: null }))).toBe('매수')
})

it('include_lines_widens_only_nearby', () => {
  const line = (price: number): PriceLine => ({ price, title: '선', style: 'dashed' })
  const range = { minValue: 100, maxValue: 200 }
  const cases: [prices: number[], min: number, max: number][] = [
    [[], 100, 200],
    [[150], 100, 200],
    [[80, 230], 80, 230],
    // 범위의 한 배를 넘는 선은 봉을 납작하게 만들므로 넣지 않는다.
    [[-1, 301], 100, 200],
    [[0, 300], 0, 300],
  ]
  for (const [prices, minValue, maxValue] of cases) {
    expect(includeLines(range, prices.map(line)), prices.join()).toEqual({ minValue, maxValue })
  }
})

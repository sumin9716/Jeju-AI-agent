/** API의 봉과 표식을 lightweight-charts의 자료로 바꾼다. DOM을 모르는 순수 함수다. */
import type { CandlestickData, HistogramData, PriceRange, SeriesMarker, Time } from 'lightweight-charts'
import { fmtInt } from '../lib/format.ts'
import type { Schemas } from '../lib/schema.ts'
import { chartTime } from '../lib/time.ts'
import { withAlpha } from './cssVar.ts'

export type CandleInterval = '1m' | '1d'

export interface MarkerColors {
  /** 매수 체결. */
  up: string
  /** 매도 체결. */
  down: string
  /** 채택된 판단. */
  decision: string
  /** 기각된 판단. */
  rejected: string
}

export interface PriceLine {
  price: number
  title: string
  style: 'dashed' | 'dotted'
}

const VOLUME_ALPHA = 0.5

function timeOf(tSec: number, interval: CandleInterval): Time {
  // 라이브러리의 초 단위 시각은 이름만 다른 number라 단언이 필요하다.
  return chartTime(tSec, interval) as Time
}

/**
 * 시각 오름차순, 같은 칸은 마지막 것만. 운영 빌드의 차트는 순서가 틀린 자료를 받아도
 * 알려 주지 않고 잘못 그리므로 여기서 보장한다.
 */
export function uniqueCandles(
  items: readonly Schemas['CandleOut'][],
  interval: CandleInterval,
): Schemas['CandleOut'][] {
  const bySlot = new Map<Time, Schemas['CandleOut']>()
  for (const item of items.toSorted((a, b) => a.t - b.t)) bySlot.set(timeOf(item.t, interval), item)
  return [...bySlot.values()]
}

export function toCandleSeries(
  items: readonly Schemas['CandleOut'][],
  interval: CandleInterval,
  colors: { up: string; down: string },
): { bars: CandlestickData[]; volumes: HistogramData[] } {
  const candles = uniqueCandles(items, interval)
  return {
    bars: candles.map((c) => ({
      time: timeOf(c.t, interval),
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    })),
    volumes: candles.map((c) => ({
      time: timeOf(c.t, interval),
      value: c.volume,
      color: withAlpha(c.close >= c.open ? colors.up : colors.down, VOLUME_ALPHA),
    })),
  }
}

/** 표식의 글자. 차트, 표, 배치되지 못한 목록이 같은 말을 쓴다. */
export function markerText(m: Schemas['MarkerOut']): string {
  if (m.kind === 'decision') return m.result === 'REJECTED' ? '미실행' : '판단'
  const side = m.side === 'SELL' ? '매도' : '매수'
  return m.qty === null ? side : `${side} ${fmtInt(m.qty)}`
}

/** 모양이 색과 따로 뜻을 전한다: 화살표는 체결, 원은 채택된 판단, 사각형은 기각된 판단. */
function markerStyle(m: Schemas['MarkerOut'], colors: MarkerColors) {
  if (m.kind === 'decision') {
    return m.result === 'REJECTED'
      ? ({ position: 'aboveBar', shape: 'square', color: colors.rejected } as const)
      : ({ position: 'aboveBar', shape: 'circle', color: colors.decision } as const)
  }
  return m.side === 'SELL'
    ? ({ position: 'aboveBar', shape: 'arrowDown', color: colors.down } as const)
    : ({ position: 'belowBar', shape: 'arrowUp', color: colors.up } as const)
}

/** 표식이 놓일 봉의 시각. 분봉은 분으로 내리고 일봉은 KST 날짜로 본다. */
export function markerTime(m: Schemas['MarkerOut'], interval: CandleInterval): Time {
  return timeOf(interval === '1m' ? m.t - (m.t % 60) : m.t, interval)
}

/** 봉이 있는 시각의 표식만 차트에 놓고, 나머지는 `unplaced`로 돌려 목록과 표에서 보이게 한다. */
export function toMarkers(
  markers: readonly Schemas['MarkerOut'][],
  bars: readonly CandlestickData[],
  interval: CandleInterval,
  colors: MarkerColors,
): { placed: SeriesMarker<Time>[]; unplaced: Schemas['MarkerOut'][] } {
  const slots = new Set(bars.map((b) => b.time))
  const placed: SeriesMarker<Time>[] = []
  const unplaced: Schemas['MarkerOut'][] = []
  for (const m of markers.toSorted((a, b) => a.t - b.t)) {
    const time = markerTime(m, interval)
    if (slots.has(time)) placed.push({ time, text: markerText(m), ...markerStyle(m, colors) })
    else unplaced.push(m)
  }
  return { placed, unplaced }
}

/**
 * 가격선이 보이도록 세로축을 넓힌다. 라이브러리는 봉만 보고 범위를 정해 손절선이 화면 밖에 남는다.
 * 위아래로 봉 범위의 한 배까지만 넓혀, 먼 선(상한가 등) 때문에 봉이 납작해지지 않게 한다.
 */
export function includeLines(range: PriceRange, lines: readonly PriceLine[]): PriceRange {
  const room = range.maxValue - range.minValue
  const near = lines
    .map((l) => l.price)
    .filter((price) => price >= range.minValue - room && price <= range.maxValue + room)
  return { minValue: Math.min(range.minValue, ...near), maxValue: Math.max(range.maxValue, ...near) }
}

import {
  type AutoscaleInfo,
  type CandlestickData,
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  CrosshairMode,
  type HistogramData,
  HistogramSeries,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  LineStyle,
  type SeriesMarker,
  type Time,
} from 'lightweight-charts'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Column } from '../components/ui/DataTable.tsx'
import { CHART_HEIGHT_PX } from '../config.ts'
import { DASH, fmtInt } from '../lib/format.ts'
import type { Schemas } from '../lib/schema.ts'
import { fmtDate, fmtDateTime, kstDateOf } from '../lib/time.ts'
import {
  type CandleInterval,
  includeLines,
  markerText,
  markerTime,
  type PriceLine,
  toCandleSeries,
  toMarkers,
  uniqueCandles,
} from './candleAdapter.ts'
import { ChartFrame } from './ChartFrame.tsx'
import { cssVar } from './cssVar.ts'

export interface CandleChartProps {
  symbol: string
  interval: CandleInterval
  candles: readonly Schemas['CandleOut'][]
  markers?: readonly Schemas['MarkerOut'][]
  priceLines?: readonly PriceLine[]
  /** 읽기 줄에만 보인다. 봉은 다시 읽을 때만 바뀐다. */
  livePrice?: number | null
  height?: number
}

// 기본값이 렌더마다 새 배열이면 효과가 매번 다시 돈다.
const NO_MARKERS: readonly Schemas['MarkerOut'][] = []
const NO_LINES: readonly PriceLine[] = []

const INTERVAL_LABEL: Record<CandleInterval, string> = { '1m': '1분봉', '1d': '일봉' }
/** 이보다 많으면 접어 둔다. */
const UNPLACED_OPEN_MAX = 5
/** 가격선의 이름표('상한가')가 가장 최근 봉을 덮지 않을 만큼의 오른쪽 여백. */
const RIGHT_GAP_PX = 48
/** 장이 막 열려 봉이 몇 개뿐일 때 봉 하나가 화면을 채우지 않게 하는 폭의 상한. */
const MAX_BAR_PX = 12

interface TableRow {
  key: string
  t: number
  at: string
  /** 봉이 없는 표식의 행이면 null. */
  candle: Schemas['CandleOut'] | null
  marks: string
}

const price = (pick: (c: Schemas['CandleOut']) => number) => (row: TableRow) =>
  row.candle === null ? DASH : fmtInt(pick(row.candle))

const columnsOf = (at: string): Column<TableRow>[] => [
  { id: 'at', header: at, cell: (r) => r.at, sortValue: (r) => r.t },
  { id: 'open', header: '시가', align: 'right', cell: price((c) => c.open) },
  { id: 'high', header: '고가', align: 'right', cell: price((c) => c.high) },
  { id: 'low', header: '저가', align: 'right', cell: price((c) => c.low) },
  { id: 'close', header: '종가', align: 'right', cell: price((c) => c.close) },
  { id: 'volume', header: '거래량', align: 'right', cell: price((c) => c.volume) },
  { id: 'marks', header: '표식', cell: (r) => r.marks },
]
const COLUMNS: Record<CandleInterval, Column<TableRow>[]> = { '1m': columnsOf('일시'), '1d': columnsOf('거래일') }

/** 분봉 300개는 이틀에 걸칠 수 있어 'MM-DD HH:MM'으로 적는다. */
function slotLabel(tSec: number, interval: CandleInterval): string {
  const ms = tSec * 1000
  return interval === '1m' ? fmtDateTime(ms).slice(5, 16) : fmtDate(kstDateOf(ms))
}

/** 봉 차트: 가격 창과 거래량 창, 체결·판단 표식, 평단·손절 같은 가격선. */
export function CandleChart({
  symbol,
  interval,
  candles,
  markers = NO_MARKERS,
  priceLines = NO_LINES,
  livePrice = null,
  height = CHART_HEIGHT_PX,
}: CandleChartProps) {
  const [hovered, setHovered] = useState<Time | null>(null)

  const { items, bars, volumes, placed, unplaced } = useMemo(() => {
    const up = cssVar('--color-up')
    const down = cssVar('--color-down')
    const series = toCandleSeries(candles, interval, { up, down })
    const colors = { up, down, decision: cssVar('--color-series-1'), rejected: cssVar('--color-ink-2') }
    return { items: uniqueCandles(candles, interval), ...series, ...toMarkers(markers, series.bars, interval, colors) }
  }, [candles, markers, interval])

  const rows = useMemo(() => {
    const marksAt = new Map<Time, string[]>()
    for (const m of markers) {
      const time = markerTime(m, interval)
      marksAt.set(time, [...(marksAt.get(time) ?? []), markerText(m)])
    }
    const placedRows = items.map((candle, i): TableRow => {
      const time = bars[i]?.time
      const marks = time === undefined ? undefined : marksAt.get(time)
      return { key: `c${candle.t}`, t: candle.t, at: slotLabel(candle.t, interval), candle, marks: marks?.join(', ') ?? '' }
    })
    const loose = unplaced.map(
      (m): TableRow => ({ key: `${m.kind}${m.ref_id}`, t: m.t, at: slotLabel(m.t, interval), candle: null, marks: markerText(m) }),
    )
    return [...placedRows, ...loose].toSorted((a, b) => a.t - b.t)
  }, [items, bars, markers, unplaced, interval])

  const title = `${symbol} ${INTERVAL_LABEL[interval]}`
  const last = items.at(-1)
  const shown = hovered === null ? undefined : items[bars.findIndex((b) => b.time === hovered)]
  const summary =
    last === undefined
      ? `${title}: 자료 없음`
      : `${title} ${items.length}개: 마지막 종가 ${fmtInt(last.close)}원, ` +
        `최고 ${fmtInt(Math.max(...items.map((c) => c.high)))}원, 최저 ${fmtInt(Math.min(...items.map((c) => c.low)))}원`

  return (
    <ChartFrame
      id="candle"
      title={title}
      summary={summary}
      height={height}
      points={items.length}
      table={{ caption: title, columns: COLUMNS[interval], rows, rowKey: (r) => r.key }}
      readout={<Readout candle={shown ?? last} interval={interval} livePrice={shown === undefined ? livePrice : null} />}
      footer={<Footer priceLines={priceLines} unplaced={unplaced} />}
    >
      <CandleCanvas
        viewKey={`${symbol} ${interval}`}
        interval={interval}
        bars={bars}
        volumes={volumes}
        markers={placed}
        priceLines={priceLines}
        onHover={setHovered}
      />
    </ChartFrame>
  )
}

function Readout({
  candle,
  interval,
  livePrice,
}: {
  candle: Schemas['CandleOut'] | undefined
  interval: CandleInterval
  livePrice: number | null
}) {
  if (candle === undefined) return null
  const cells = [
    ['시', candle.open],
    ['고', candle.high],
    ['저', candle.low],
    ['종', candle.close],
    ['거래량', candle.volume],
  ] as const
  return (
    <div data-testid="candle-readout" className="mb-1 flex flex-wrap gap-x-3 text-table text-ink-2 tabular-nums">
      <span>{slotLabel(candle.t, interval)}</span>
      {cells.map(([label, value]) => (
        <span key={label}>
          {label} <span className="text-ink">{fmtInt(value)}</span>
        </span>
      ))}
      {livePrice !== null && (
        <span className="ml-auto">
          현재가 <strong className="text-ink">{fmtInt(livePrice)}</strong>
        </span>
      )}
    </div>
  )
}

function Footer({ priceLines, unplaced }: { priceLines: readonly PriceLine[]; unplaced: Schemas['MarkerOut'][] }) {
  return (
    <div className="mt-1 text-caption text-ink-2">
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        {/* 축 밖에 있어 보이지 않는 선도 값은 읽을 수 있어야 한다. */}
        <span className="tabular-nums">{priceLines.map((l) => `${l.title} ${fmtInt(l.price)}`).join(' · ')}</span>
        <a
          href="https://www.tradingview.com/"
          target="_blank"
          rel="noopener noreferrer"
          title="Copyright (c) 2026 TradingView, Inc. Licensed under Apache License 2.0"
          className="inline-block leading-8 underline decoration-axis underline-offset-4 hover:text-ink"
        >
          차트: TradingView Lightweight Charts
        </a>
      </div>
      {unplaced.length > 0 && (
        <details open={unplaced.length <= UNPLACED_OPEN_MAX}>
          <summary className="cursor-pointer leading-8">차트에 없는 시각의 표식 {unplaced.length}건</summary>
          <ul className="max-h-40 overflow-y-auto tabular-nums">
            {unplaced.map((m) => (
              <li key={`${m.kind}${m.ref_id}`}>
                {fmtDateTime(m.at)} {markerText(m)}
                {m.price !== null && ` @ ${fmtInt(m.price)}원`}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

interface CandleCanvasProps {
  /** 이 값이 바뀔 때만 전체가 보이도록 맞춘다. 그 밖에는 사용자의 확대·이동을 지킨다. */
  viewKey: string
  interval: CandleInterval
  bars: CandlestickData[]
  volumes: HistogramData[]
  markers: SeriesMarker<Time>[]
  priceLines: readonly PriceLine[]
  onHover: (time: Time | null) => void
}

interface ChartHandle {
  chart: IChartApi
  candle: ISeriesApi<'Candlestick'>
  volume: ISeriesApi<'Histogram'>
  markers: ISeriesMarkersPluginApi<Time>
  drawnLines: IPriceLine[]
  fittedKey: string | null
  firstTime: Time | undefined
}

/** 라이브러리의 차트를 마운트 동안 소유한다. 표로 바꾸면 언마운트되고 돌아오면 새로 만든다. */
function CandleCanvas({ viewKey, interval, bars, volumes, markers, priceLines, onHover }: CandleCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const handleRef = useRef<ChartHandle | null>(null)
  const linesRef = useRef<readonly PriceLine[]>(NO_LINES)

  // 부모가 렌더마다 새 배열을 줘도(시세가 바뀔 때마다 다시 그린다) 내용이 같으면 차트를 건드리지 않는다.
  const linesKey = JSON.stringify(priceLines)
  const lines = useMemo(() => JSON.parse(linesKey) as PriceLine[], [linesKey])

  useEffect(() => {
    const el = containerRef.current
    if (el === null) return
    const up = cssVar('--color-up')
    const down = cssVar('--color-down')
    const borderColor = cssVar('--color-axis')
    const pointer = { color: cssVar('--color-control'), labelBackgroundColor: cssVar('--color-control') }
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: cssVar('--color-surface') },
        textColor: cssVar('--color-ink-2'),
        fontFamily: cssVar('--font-sans'),
        // 로고는 <style>을 주입해 CSP에 막힌다. 출처는 차트 아래의 글자 링크로 밝힌다.
        attributionLogo: false,
        panes: { separatorColor: borderColor, enableResize: false },
      },
      grid: { vertLines: { visible: false }, horzLines: { color: cssVar('--color-grid') } },
      crosshair: { mode: CrosshairMode.Normal, vertLine: pointer, horzLine: pointer },
      // 두 창의 맨 위아래 눈금은 글자가 반쯤 잘리면 그리지 않는다.
      rightPriceScale: { borderColor, entireTextOnly: true },
      // 왼쪽 끝을 고정하면 첫 눈금의 글자가 잘리지 않고, 자료가 없는 왼쪽으로 밀리지도 않는다.
      timeScale: {
        borderColor,
        timeVisible: interval !== '1d',
        secondsVisible: false,
        fixLeftEdge: true,
        rightOffsetPixels: RIGHT_GAP_PX,
        maxBarSpacing: MAX_BAR_PX,
        // 맡겨 두면 오른쪽의 빈 자리를 그대로 둔 채 지난 봉을 왼쪽으로 밀어낸다. 자리는 아래에서 옮긴다.
        shiftVisibleRangeOnNewBar: false,
      },
      localization: {
        locale: 'ko-KR',
        dateFormat: 'yyyy-MM-dd',
        priceFormatter: (p: number) => fmtInt(Math.round(p)),
      },
    })
    const candle = chart.addSeries(CandlestickSeries, {
      upColor: up,
      downColor: down,
      borderUpColor: up,
      borderDownColor: down,
      wickUpColor: up,
      wickDownColor: down,
      priceFormat: { type: 'price', precision: 0, minMove: 1 },
      autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
        const info = original()
        if (info === null || info.priceRange === null) return info
        return { ...info, priceRange: includeLines(info.priceRange, linesRef.current) }
      },
    })
    // 거래량은 제 축을 가진 별도 창에 둔다(가격 창에 축을 둘 두지 않는다).
    const volume = chart.addSeries(
      HistogramSeries,
      // 마지막 값은 읽기 줄에 있으므로 축을 가리는 꼬리표는 끈다.
      { priceFormat: { type: 'volume' }, priceLineVisible: false, lastValueVisible: false },
      1,
    )
    const [pricePane, volumePane] = chart.panes()
    pricePane?.setStretchFactor(3)
    volumePane?.setStretchFactor(1)
    chart.subscribeCrosshairMove((param) => onHover(param.time ?? null))
    handleRef.current = {
      chart,
      candle,
      volume,
      markers: createSeriesMarkers(candle, []),
      drawnLines: [],
      fittedKey: null,
      firstTime: undefined,
    }
    return () => {
      handleRef.current = null
      onHover(null)
      chart.remove()
    }
  }, [interval, onHover])

  useEffect(() => {
    const handle = handleRef.current
    if (handle === null) return
    linesRef.current = lines
    const time = handle.chart.timeScale()
    const gapBefore = time.scrollPosition()
    // update()는 지난 시각이 오면 던진다. 봉은 다시 읽을 때 통째로 오므로 언제나 통째로 바꾼다.
    handle.candle.setData(bars)
    handle.volume.setData(volumes)
    handle.markers.setMarkers(markers)
    for (const line of handle.drawnLines) handle.candle.removePriceLine(line)
    handle.drawnLines = lines.map((l) =>
      handle.candle.createPriceLine({
        price: l.price,
        title: l.title,
        color: cssVar('--color-ink-2'),
        lineWidth: 1,
        lineStyle: l.style === 'dashed' ? LineStyle.Dashed : LineStyle.Dotted,
        axisLabelVisible: true,
        // 맡겨 두면 중간 회색 위에 흰 글자를 얹어 읽기 어렵다.
        axisLabelTextColor: cssVar('--color-plane'),
      }),
    )
    const backfilled = bars.findIndex((b) => b.time === handle.firstTime) > 0
    handle.firstTime = bars[0]?.time
    if (handle.fittedKey !== viewKey) {
      time.fitContent()
      handle.fittedKey = viewKey
    } else if (gapBefore >= 0) {
      // 마지막 봉을 보던 중에 온 새 봉은 오른쪽의 빈 자리부터 채우고, 자리가 모자랄 때만 왼쪽으로 민다.
      // 앞쪽이 뒤늦게 채워졌으면 빈 자리를 여백까지 줄여 지난 봉을 보인다(왼쪽 끝은 라이브러리가 막는다).
      const gap = time.scrollPosition()
      const reserved = Math.min(gapBefore, RIGHT_GAP_PX / time.options().barSpacing)
      const target = backfilled ? reserved : Math.max(gap, reserved)
      if (target !== gap) time.scrollToPosition(target, false)
    }
  }, [viewKey, bars, volumes, markers, lines])

  return <div ref={containerRef} data-testid="candle-chart" className="h-full" />
}

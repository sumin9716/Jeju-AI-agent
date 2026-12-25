import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, type TooltipContentProps, XAxis, YAxis } from 'recharts'
import type { Column } from '../components/ui/DataTable.tsx'
import { fmtKRW } from '../lib/format.ts'
import { fmtDate, fmtDateTime, fmtTime, fmtTimeShort, type IsoDate, kstDateOf, parseInstant } from '../lib/time.ts'
import { dateTicks, krwAxis, MIN_SPAN_KRW, timeTicks, X_AXIS, Y_AXIS } from './axis.ts'
import { ChartFrame } from './ChartFrame.tsx'
import { TooltipBox } from './TooltipBox.tsx'

export interface EquityChartProps {
  id: string
  title: string
  /** x는 epoch ms나 시각 문자열, `daily`는 날짜도 된다. 오래된 것부터. */
  points: readonly { x: number | string; equity_krw: number }[]
  mode: 'intraday' | 'daily'
  /** 장 시작 자산. 넘기면 점선을 긋는다. */
  baseline?: number | null
  height?: number
}

const AXIS_LINE = { stroke: 'var(--color-axis)' }

/** 축은 적어도 자산의 0.1%를 보인다. 몇백 원의 수수료가 절벽처럼 그려지지 않는다. */
const MIN_SPAN_RATIO = 0.001
/** 위아래로 비우는 몫. 기준선이 자료의 끝에 있는 날(잃기만 하거나 벌기만 한 날)에도 라벨이 들어간다. */
const PADDING = 0.15

/** 자산은 0에서 멀리 떨어져 조금씩 움직이므로 자료의 범위를 가운데에 두고 본다. */
function equityAxis(amounts: readonly number[]) {
  const low = amounts.length === 0 ? 0 : Math.min(...amounts)
  const high = amounts.length === 0 ? 0 : Math.max(...amounts)
  const span = Math.max(high - low, high * MIN_SPAN_RATIO, MIN_SPAN_KRW)
  const middle = (low + high) / 2
  const reach = span * (0.5 + PADDING)
  return krwAxis(middle - reach, middle + reach)
}

interface Datum {
  /** 표의 행 이름. 같은 초에 기록이 둘 있을 수 있어 시각으로는 구분되지 않는다. */
  key: number
  /** 가로축 자리: `intraday`는 시각, `daily`는 순번(쉬는 날이 빈칸으로 벌어지지 않게). */
  pos: number
  label: string
  equity_krw: number
}

const columnsOf = (at: string): Column<Datum>[] => [
  { id: 'at', header: at, cell: (d) => d.label, sortValue: (d) => d.pos },
  { id: 'equity', header: '평가 자산', align: 'right', cell: (d) => fmtKRW(d.equity_krw), sortValue: (d) => d.equity_krw },
]
const COLUMNS = { intraday: columnsOf('시각'), daily: columnsOf('일시') }

function msOf(x: number | string): number {
  return typeof x === 'number' ? x : parseInstant(x)
}

/** 시각이 없는 날짜면 그 날짜, 순간이면 null. */
function dateOnly(x: number | string): IsoDate | null {
  return typeof x === 'string' && !x.includes('T') ? x : null
}

/** 여러 날의 자산은 하루에 점이 여럿이라 날짜만으로는 어느 순간인지 알 수 없다. */
function dailyLabel(x: number | string): string {
  const date = dateOnly(x)
  return date === null ? fmtDateTime(x).slice(0, 16) : fmtDate(date)
}

function EquityTooltip({ active, payload }: TooltipContentProps) {
  const datum = payload[0]?.payload as Datum | undefined
  if (!active || datum === undefined) return null
  return <TooltipBox value={fmtKRW(datum.equity_krw)} label={datum.label} />
}

/** 평가 자산의 흐름. 세로축을 0에서 시작하지 않으므로 면적이 아니라 선으로 그린다. */
export function EquityChart({ id, title, points, mode, baseline = null, height }: EquityChartProps) {
  const intraday = mode === 'intraday'
  const dates = intraday ? [] : points.map(({ x }) => dateOnly(x) ?? kstDateOf(msOf(x)))
  const data = points.map(({ x, equity_krw }, key): Datum => {
    if (intraday) return { key, pos: msOf(x), label: fmtTime(x), equity_krw }
    return { key, pos: key, label: dailyLabel(x), equity_krw }
  })
  const first = data[0]
  const last = data.at(-1)
  const summary =
    first === undefined || last === undefined
      ? `${title}: 자료 없음`
      : `${title}: 시작 ${fmtKRW(first.equity_krw)}, 현재 ${fmtKRW(last.equity_krw)}`
  // 선은 오른쪽 끝에서 기준선의 위나 아래에 있다. 라벨은 그 반대쪽에 두어 겹치지 않게 한다.
  // 높이가 없는 선에서 insideTop은 선 아래, insideBottom은 선 위다.
  const above = baseline !== null && last !== undefined && last.equity_krw >= baseline
  const amounts = points.map((p) => p.equity_krw)
  const yAxis = equityAxis(baseline === null ? amounts : [...amounts, baseline])

  return (
    <ChartFrame
      id={id}
      title={title}
      summary={summary}
      height={height}
      table={{ caption: title, columns: COLUMNS[mode], rows: data, rowKey: (d) => d.key }}
    >
      <LineChart
        responsive
        data={data}
        style={{ width: '100%', height: '100%' }}
        margin={{ top: 8, right: 0, bottom: 0, left: 0 }}
        accessibilityLayer
      >
        <CartesianGrid vertical={false} syncWithTicks stroke="var(--color-grid)" />
        <XAxis
          {...X_AXIS}
          dataKey="pos"
          type="number"
          domain={['dataMin', 'dataMax']}
          ticks={intraday ? timeTicks(first?.pos ?? 0, last?.pos ?? 0) : dateTicks(dates)}
          tickFormatter={(pos: number) => (intraday ? fmtTimeShort(pos) : (dates[pos] ?? '').slice(5))}
          axisLine={AXIS_LINE}
        />
        <YAxis {...Y_AXIS} {...yAxis} />
        <Tooltip content={EquityTooltip} cursor={AXIS_LINE} isAnimationActive={false} />
        {baseline !== null && (
          <ReferenceLine
            y={baseline}
            stroke="var(--color-ink-2)"
            strokeWidth={1.5}
            strokeDasharray="6 4"
            label={{
              value: '장 시작 자산',
              position: above ? 'insideTopRight' : 'insideBottomRight',
              fill: 'var(--color-ink-2)',
              fontSize: 12,
            }}
          />
        )}
        <Line
          type="linear"
          dataKey="equity_krw"
          name="평가 자산"
          stroke="var(--color-series-1)"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          dot={false}
          activeDot={{ r: 4, fill: 'var(--color-series-1)', stroke: 'var(--color-surface)', strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ChartFrame>
  )
}

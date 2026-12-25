import { Bar, BarChart, CartesianGrid, ReferenceLine, Tooltip, type TooltipContentProps, XAxis, YAxis } from 'recharts'
import type { Column } from '../components/ui/DataTable.tsx'
import { SignedNumber } from '../components/ui/SignedNumber.tsx'
import { fmtSignedKRW } from '../lib/format.ts'
import { fmtDate, type IsoDate } from '../lib/time.ts'
import { krwAxis, MIN_SPAN_KRW, X_AXIS, Y_AXIS } from './axis.ts'
import { ChartFrame } from './ChartFrame.tsx'
import { TooltipBox } from './TooltipBox.tsx'

export interface PnlDay {
  trade_date: IsoDate
  pnl_krw: number
}

export interface PnlBarsProps {
  id: string
  title: string
  days: readonly PnlDay[]
  height?: number
}

/** 한 막대에 색을 하나만 주려고 이익과 손실을 두 계열로 나눈다(같은 자리에 쌓이므로 하나만 보인다). */
interface Datum extends PnlDay {
  profit: number
  loss: number
}

const COLUMNS: Column<PnlDay>[] = [
  { id: 'date', header: '거래일', cell: (d) => fmtDate(d.trade_date), sortValue: (d) => d.trade_date },
  { id: 'pnl', header: '손익', align: 'right', cell: (d) => <SignedNumber value={d.pnl_krw} kind="krw" />, sortValue: (d) => d.pnl_krw },
]

/** 막대의 끝에서 축의 끝까지 비우는 몫. */
const PADDING = 0.08

/** 막대는 0에서 자라므로 0은 늘 축 안에 있다. 막대가 없는 쪽은 비우지 않는다. */
function pnlAxis(amounts: readonly number[]) {
  const low = Math.min(0, ...amounts)
  const high = Math.max(0, ...amounts)
  const gap = Math.max((high - low) * PADDING, (MIN_SPAN_KRW - (high - low)) / 2)
  return krwAxis(low < 0 || high === 0 ? low - gap : 0, high > 0 || low === 0 ? high + gap : 0)
}

function PnlTooltip({ active, payload }: TooltipContentProps) {
  const datum = payload[0]?.payload as Datum | undefined
  if (!active || datum === undefined) return null
  return <TooltipBox value={<SignedNumber value={datum.pnl_krw} kind="krw" />} label={fmtDate(datum.trade_date)} />
}

/** 하루 손익. 0의 위아래와 색으로 이익과 손실을 가른다. */
export function PnlBars({ id, title, days, height }: PnlBarsProps) {
  const data = days.map((d): Datum => ({ ...d, profit: Math.max(d.pnl_krw, 0), loss: Math.min(d.pnl_krw, 0) }))
  const gains = days.filter((d) => d.pnl_krw > 0).length
  const losses = days.filter((d) => d.pnl_krw < 0).length
  const last = days.at(-1)
  const summary =
    last === undefined
      ? `${title}: 자료 없음`
      : `${title}: ${days.length}거래일 가운데 이익 ${gains}일, 손실 ${losses}일. 마지막 ${fmtDate(last.trade_date)} ${fmtSignedKRW(last.pnl_krw)}`

  return (
    <ChartFrame
      id={id}
      title={title}
      summary={summary}
      height={height}
      table={{ caption: title, columns: COLUMNS, rows: days, rowKey: (d) => d.trade_date }}
    >
      <BarChart
        responsive
        data={data}
        style={{ width: '100%', height: '100%' }}
        margin={{ top: 8, right: 0, bottom: 0, left: 0 }}
        barCategoryGap="20%"
        accessibilityLayer
      >
        <CartesianGrid vertical={false} syncWithTicks stroke="var(--color-grid)" />
        <XAxis {...X_AXIS} dataKey="trade_date" tickFormatter={(d: string) => d.slice(5)} axisLine={false} />
        <YAxis {...Y_AXIS} {...pnlAxis(days.map((d) => d.pnl_krw))} />
        <Tooltip content={PnlTooltip} cursor={{ fill: 'var(--color-grid)', stroke: 'none' }} isAnimationActive={false} />
        <Bar dataKey="profit" name="이익" stackId="pnl" fill="var(--color-up)" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        <Bar dataKey="loss" name="손실" stackId="pnl" fill="var(--color-down)" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        <ReferenceLine y={0} stroke="var(--color-axis)" />
      </BarChart>
    </ChartFrame>
  )
}

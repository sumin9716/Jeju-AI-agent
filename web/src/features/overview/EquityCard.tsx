import { useQuery } from '@tanstack/react-query'
import { memo } from 'react'
import { q } from '../../api/keys.ts'
import { EquityChart } from '../../charts/EquityChart.tsx'
import { PnlBars } from '../../charts/PnlBars.tsx'
import { Card, QueryBoundary, SegmentedControl } from '../../components/ui/index.ts'
import { CHART_CARD_HEIGHT_PX, EQUITY_RANGE_DAYS, PERFORMANCE_RANGE_DAYS } from '../../config.ts'
import type { Schemas } from '../../lib/schema.ts'
import { addDays, type IsoDate } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'

const RANGES = [
  { value: 'today', label: '당일' },
  { value: '30d', label: '최근 30일' },
  { value: 'daily', label: '일별 손익' },
] as const

const DEFAULT = 'today'

const toPoint = (p: Schemas['EquityPointOut']) => ({ x: p.t * 1000, equity_krw: p.equity_krw })

function Today({ baseline }: { baseline: number | null }) {
  const query = useQuery(q.equity())
  return (
    <QueryBoundary query={query}>
      {({ items }) => (
        <EquityChart id="equity" title="당일 자산" mode="intraday" points={items.map(toPoint)} baseline={baseline} />
      )}
    </QueryBoundary>
  )
}

function Recent({ today }: { today: IsoDate }) {
  const query = useQuery(q.equity({ from: addDays(today, -EQUITY_RANGE_DAYS), to: today }))
  return (
    <QueryBoundary query={query}>
      {({ items }) => <EquityChart id="equity" title="최근 30일 자산" mode="daily" points={items.map(toPoint)} />}
    </QueryBoundary>
  )
}

function Daily({ today }: { today: IsoDate }) {
  const query = useQuery(q.performance({ from: addDays(today, -PERFORMANCE_RANGE_DAYS), to: today }))
  return (
    <QueryBoundary query={query}>
      {({ items }) => (
        <PnlBars
          id="pnl"
          title="일별 손익"
          days={items.map((d) => ({ trade_date: d.trade_date, pnl_krw: d.end_equity_krw - d.start_equity_krw }))}
        />
      )}
    </QueryBoundary>
  )
}

/** 두 구간은 오늘에서 거꾸로 센다. 오늘을 모르는 동안에는 그것을 알려 줄 개요의 대기와 실패를 그대로 보인다. */
function WaitForToday() {
  const query = useQuery(q.overview())
  return <QueryBoundary query={query}>{() => null}</QueryBoundary>
}

interface EquityCardProps {
  today: IsoDate | null
  /** 장 시작 자산. */
  baseline: number | null
}

/** 자산의 흐름. 하루 안의 움직임, 한 달의 추세, 하루하루의 손익을 같은 자리에서 바꿔 본다. */
export const EquityCard = memo(function EquityCard({ today, baseline }: EquityCardProps) {
  const [param, setParam] = useQueryParam('range', DEFAULT)
  const range = RANGES.find((r) => r.value === param)?.value ?? DEFAULT
  return (
    <Card
      title="자산 흐름"
      actions={
        <SegmentedControl
          label="구간"
          options={RANGES}
          value={range}
          onChange={(v) => setParam(v === DEFAULT ? null : v)}
        />
      }
    >
      {/* 구간을 바꿔 새로 읽는 동안에도 아래 카드가 올라왔다 내려가지 않게 자리를 잡아 둔다. */}
      <div style={{ minHeight: CHART_CARD_HEIGHT_PX }}>
        {range === 'today' ? (
          <Today baseline={baseline} />
        ) : today === null ? (
          <WaitForToday />
        ) : range === '30d' ? (
          <Recent today={today} />
        ) : (
          <Daily today={today} />
        )}
      </div>
    </Card>
  )
})

import { useQuery } from '@tanstack/react-query'
import { q } from '../../api/keys.ts'
import type { PriceLine } from '../../charts/candleAdapter.ts'
import { CandleChart } from '../../charts/CandleChart.tsx'
import { Card, QueryBoundary, SegmentedControl } from '../../components/ui/index.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'

type Position = Schemas['PositionOut']

const INTERVALS = [
  { value: '1m', label: '1분' },
  { value: '1d', label: '일' },
] as const

/** 평단·손절·익절 자리. 청산이 끝난 종목은 원가가 0이라 평단을 긋지 않는다. */
function linesOf({ qty, avg_cost, plan }: Position): PriceLine[] {
  const lines: PriceLine[] = []
  if (qty > 0) lines.push({ price: Number(avg_cost), title: '평단', style: 'dashed' })
  if (plan !== null) lines.push({ price: plan.stop_price, title: '손절', style: 'dashed' })
  if (plan !== null && plan.tp_price !== null) lines.push({ price: plan.tp_price, title: '익절', style: 'dashed' })
  return lines
}

/** 봉 차트 위에 체결·판단 표식과 이 포지션의 가격선을 얹는다. */
export function CandleCard({ position }: { position: Position }) {
  const { symbol } = position
  const [raw, select] = useQueryParam('interval', '1m')
  const interval = raw === '1d' ? '1d' : '1m'
  const candles = useQuery(q.market.candles(symbol, interval))
  const markers = useQuery(q.market.markers(symbol))
  return (
    <Card
      title="차트"
      actions={<SegmentedControl label="봉" options={INTERVALS} value={interval} onChange={select} />}
    >
      {/* 간격을 바꾸면 봉을 새로 받는다. 그동안 아래 내용이 밀려 올라오지 않게 자리를 지킨다. */}
      <div className="min-h-[480px]">
        <QueryBoundary query={candles}>
          {({ items }) => (
            <CandleChart
              symbol={symbol}
              interval={interval}
              candles={items}
              markers={markers.data?.items}
              priceLines={linesOf(position)}
              livePrice={position.last_price}
            />
          )}
        </QueryBoundary>
      </div>
      {markers.isError && markers.data === undefined && (
        <p role="status" className="mt-2 text-caption text-ink-2">
          체결과 판단의 표식을 불러오지 못했습니다. 봉은 그대로 볼 수 있습니다.
        </p>
      )}
    </Card>
  )
}

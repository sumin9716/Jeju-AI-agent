import { useQuery } from '@tanstack/react-query'
import { q } from '../../api/keys.ts'
import type { PriceLine } from '../../charts/candleAdapter.ts'
import { CandleChart } from '../../charts/CandleChart.tsx'
import { Card, QueryBoundary, SegmentedControl } from '../../components/ui/index.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'
import { useLiveQuote } from './liveQuote.ts'

const INTERVALS = [
  { value: '1m', label: '1분' },
  { value: '1d', label: '일' },
] as const

function limitLines({ upper_limit, lower_limit }: Schemas['InstrumentOut']): PriceLine[] {
  const lines: PriceLine[] = []
  if (upper_limit !== null) lines.push({ price: upper_limit, title: '상한가', style: 'dotted' })
  if (lower_limit !== null) lines.push({ price: lower_limit, title: '하한가', style: 'dotted' })
  return lines
}

/** 봉 차트. 현재가는 읽기 줄에만 실시간으로 보이고 봉은 다시 읽을 때 바뀐다. */
export function CandleCard({ instrument, quote }: Pick<Schemas['InstrumentDetailOut'], 'instrument' | 'quote'>) {
  const { symbol } = instrument
  const [param, select] = useQueryParam('interval', '1m')
  const interval = param === '1d' ? '1d' : '1m'
  const query = useQuery(q.market.candles(symbol, interval))
  const { last } = useLiveQuote(symbol, quote)
  return (
    <Card
      title="차트"
      actions={
        <SegmentedControl
          label="봉"
          options={INTERVALS}
          value={interval}
          onChange={(v) => select(v === '1m' ? null : v)}
        />
      }
    >
      {/* 간격을 바꾸면 봉을 새로 받는다. 그동안 아래 내용이 밀려 올라오지 않게 자리를 지킨다. */}
      <div className="min-h-[480px]">
        <QueryBoundary query={query}>
          {({ items }) => (
            <CandleChart
              symbol={symbol}
              interval={interval}
              candles={items}
              priceLines={limitLines(instrument)}
              livePrice={last}
            />
          )}
        </QueryBoundary>
      </div>
    </Card>
  )
}

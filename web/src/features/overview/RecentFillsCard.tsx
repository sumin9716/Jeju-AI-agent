import { useQuery } from '@tanstack/react-query'
import { memo } from 'react'
import { useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  QueryBoundary,
  SignedNumber,
  SymbolCell,
} from '../../components/ui/index.ts'
import { fmtPrice, fmtQty } from '../../lib/format.ts'
import { FILL_KIND_LABEL, SIDE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { IsoDate } from '../../lib/time.ts'
import { MoreLink, When } from './parts.tsx'

type Fill = Schemas['FillOut']

const SHOWN = 8

/**
 * 수량과 가격, 판 것이면 그 아래에 실현 손익. 칸을 나누지 않아 휴대폰에서도 옆으로 밀지 않고 다 보인다.
 * 정정은 거래가 아니라 금액과 비용을 브로커 값에 맞춘 기록이라 수량과 가격이 없다. 0주로 적으면 거래로 읽힌다.
 */
function Trade({ fill: f }: { fill: Fill }) {
  const side = <span className={f.side === 'BUY' ? 'dir-up' : 'dir-down'}>{SIDE_LABEL[f.side]}</span>
  return (
    <>
      {f.kind === 'ADJ' ? (
        <span className="inline-flex items-center gap-x-2">
          {side}
          <EnumChip value={f.kind} labels={FILL_KIND_LABEL} tones={{ ADJ: 'info' }} />
        </span>
      ) : (
        <span className="inline-flex flex-wrap justify-end gap-x-2">
          <span>
            {side} {fmtQty(f.qty)}
          </span>
          <span className="min-w-13 whitespace-nowrap">
            {f.price_estimated && <span className="text-caption text-ink-2">추정 </span>}
            {fmtPrice(f.price)}
          </span>
        </span>
      )}
      {f.realized_pnl_krw !== null && (
        <div>
          <SignedNumber value={f.realized_pnl_krw} kind="krw" />
        </div>
      )}
    </>
  )
}

const columnsFor = (today: IsoDate | null): Column<Fill>[] => [
  { id: 'at', header: '시각', cell: (f) => <When at={f.executed_at} today={today} /> },
  {
    id: 'symbol',
    header: '종목',
    cell: (f) => <SymbolCell symbol={f.symbol} name={f.name} to={`/market/${f.symbol}`} />,
  },
  { id: 'trade', header: '체결 · 실현 손익', align: 'right', cell: (f) => <Trade fill={f} /> },
]

/** 오늘의 체결. 종목을 누르면 시세, 행을 누르면 그 체결을 낳은 주문이 열린다. */
export const RecentFillsCard = memo(function RecentFillsCard({ today }: { today: IsoDate | null }) {
  const navigate = useNavigate()
  const query = useQuery(q.fills.list(today === null ? {} : { trade_date: today }, null))
  return (
    <Card title="최근 체결" actions={<MoreLink to="/orders?tab=fills">체결 내역</MoreLink>}>
      <QueryBoundary
        query={query}
        isEmpty={({ items }) => items.length === 0}
        empty={<EmptyState title={today === null ? '체결이 없습니다' : '오늘 체결이 없습니다'} />}
      >
        {({ items }) => (
          <DataTable
            caption={`최근 체결 ${SHOWN}건`}
            columns={columnsFor(today)}
            rows={items.slice(0, SHOWN)}
            rowKey={(f) => f.id}
            onRowClick={(f) => void navigate(`/orders?order=${f.order_id}`)}
          />
        )}
      </QueryBoundary>
    </Card>
  )
})

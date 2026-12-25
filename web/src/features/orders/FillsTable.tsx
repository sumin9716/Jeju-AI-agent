import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Card,
  type Column,
  DataTable,
  EmptyState,
  FilterBar,
  QueryBoundary,
  SymbolCell,
} from '../../components/ui/index.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { AMOUNT, FEE, KIND, PNL, PRICE, QTY, SOURCE, TAX } from './fillColumns.tsx'
import { CommonFields } from './FilterFields.tsx'
import { useCommonFilters } from './filters.ts'
import { ListPager } from './ListPager.tsx'
import { Moment, SideText } from './parts.tsx'

type Fill = Schemas['FillOut']

const COLUMNS: readonly Column<Fill>[] = [
  { id: 'at', header: '체결 시각', cell: (f) => <Moment at={f.executed_at} note={`주문 ${f.order_id}`} /> },
  { id: 'symbol', header: '종목', cell: (f) => <SymbolCell symbol={f.symbol} name={f.name} to={`/market/${f.symbol}`} /> },
  { id: 'side', header: '매수·매도', cell: (f) => <SideText side={f.side} /> },
  QTY,
  PRICE,
  AMOUNT,
  FEE,
  TAX,
  PNL,
  KIND,
  SOURCE,
]

/** 원장에 기장된 체결. */
export function FillsTable({ onOpenOrder }: { onOpenOrder: (orderId: number) => void }) {
  const common = useCommonFilters()
  const filter: ListFilter<'/api/fills'> = {
    symbol: common.symbol,
    side: common.side === '' ? undefined : common.side,
    trade_date: common.date,
  }
  const pager = useCursorStack(JSON.stringify(filter))
  const query = useQuery({ ...q.fills.list(filter, pager.cursor), placeholderData: keepPreviousData })
  return (
    <Card title="체결">
      <FilterBar onReset={common.active ? common.reset : undefined}>
        <CommonFields filters={common} withSide />
      </FilterBar>
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0 && pager.page === 1}
        empty={
          common.active ? (
            <EmptyState title="조건에 맞는 체결이 없습니다" hint="조건을 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState title="아직 체결된 주문이 없습니다" />
          )
        }
      >
        {({ items, next_cursor: next }) => (
          <>
            <DataTable
              caption="체결 목록"
              columns={COLUMNS}
              rows={items}
              rowKey={(f) => f.id}
              onRowClick={(f) => onOpenOrder(f.order_id)}
            />
            <ListPager pager={pager} next={next} busy={query.isPlaceholderData} />
          </>
        )}
      </QueryBoundary>
    </Card>
  )
}

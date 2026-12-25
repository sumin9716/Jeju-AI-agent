import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Button,
  Card,
  ChipToggleGroup,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  FilterBar,
  QueryBoundary,
  SegmentedControl,
  SymbolCell,
} from '../../components/ui/index.ts'
import { fmtInt, fmtPrice, fmtQty } from '../../lib/format.ts'
import {
  INTENT_PURPOSE_LABEL,
  labelOf,
  ORDER_REASON_LABEL,
  ORDER_STATE_LABEL,
  ORDER_STATE_TONE,
  ORDER_TYPE_LABEL,
} from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryList, useQueryParam } from '../../lib/url.ts'
import { CancelAllDialog } from './CancelAllDialog.tsx'
import { CommonFields } from './FilterFields.tsx'
import { known, useCommonFilters } from './filters.ts'
import { ListPager } from './ListPager.tsx'
import { OrderButtons, type OrderTask, OrderTaskDialog } from './OrderCommands.tsx'
import { Moment, NeedsOperator, SideText } from './parts.tsx'

type Order = Schemas['OrderOut']

const VIEWS = [
  { value: 'live', label: '미체결' },
  { value: 'all', label: '전체' },
] as const

const STATE_OPTIONS = known(ORDER_STATE_LABEL, Object.keys(ORDER_STATE_LABEL)).map((value) => ({
  value,
  label: ORDER_STATE_LABEL[value],
}))

const columnsWith = (pick: (task: OrderTask) => void): readonly Column<Order>[] => [
  { id: 'at', header: '시각', cell: (o) => <Moment at={o.created_at} note={`#${o.id}`} /> },
  { id: 'symbol', header: '종목', cell: (o) => <SymbolCell symbol={o.symbol} name={o.name} to={`/market/${o.symbol}`} /> },
  { id: 'side', header: '매수·매도', cell: (o) => <SideText side={o.side} /> },
  { id: 'type', header: '유형', cell: (o) => <span className="whitespace-nowrap">{ORDER_TYPE_LABEL[o.order_type]}</span> },
  { id: 'qty', header: '수량', align: 'right', cell: (o) => fmtQty(o.qty), sortValue: (o) => o.qty },
  {
    id: 'limit',
    header: '지정가',
    align: 'right',
    cell: (o) => fmtPrice(o.limit_price),
    sortValue: (o) => o.limit_price,
  },
  { id: 'filled', header: '체결', align: 'right', cell: (o) => `${fmtInt(o.filled_qty)}/${fmtInt(o.qty)}` },
  { id: 'avg', header: '평균 체결가', align: 'right', cell: (o) => fmtPrice(o.avg_fill_price) },
  {
    id: 'state',
    header: '상태',
    cell: (o) => (
      <span className="flex flex-wrap items-center gap-1">
        <EnumChip value={o.state} labels={ORDER_STATE_LABEL} tones={ORDER_STATE_TONE} />
        {o.needs_operator && <NeedsOperator />}
      </span>
    ),
  },
  {
    id: 'reason',
    header: '사유',
    cell: (o) => <span className="whitespace-nowrap">{labelOf(ORDER_REASON_LABEL, o.state_reason)}</span>,
  },
  {
    id: 'purpose',
    header: '목적',
    cell: (o) => <span className="whitespace-nowrap">{INTENT_PURPOSE_LABEL[o.purpose]}</span>,
  },
  { id: 'actions', header: '조치', cell: (o) => <OrderButtons order={o} size="sm" onPick={pick} /> },
]

/** 브로커에 낸 주문. 처음에는 살아 있는 것만 보인다. */
export function OrdersTable({ onOpen }: { onOpen: (orderId: number) => void }) {
  const common = useCommonFilters()
  const [show, setShow] = useQueryParam('show', 'live')
  const [rawStates, setStates] = useQueryList('state')
  const [task, setTask] = useState<OrderTask | null>(null)
  const [cancelingAll, setCancelingAll] = useState(false)
  const all = show === 'all'
  const states = known(ORDER_STATE_LABEL, rawStates)

  const filter: ListFilter<'/api/orders'> = {
    // 서버는 `live`와 `states`를 함께 받지 않는다.
    ...(all ? { states } : { live: true }),
    symbol: common.symbol,
    side: common.side === '' ? undefined : common.side,
    trade_date: common.date,
  }
  const pager = useCursorStack(JSON.stringify(filter))
  // 쪽이나 조건을 바꾸는 동안 표가 사라졌다 나타나지 않게 앞의 행을 흐리게 남긴다.
  const query = useQuery({ ...q.orders.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const filtered = common.active || (all && states.length > 0)

  return (
    <Card
      title="주문"
      actions={
        <Button onClick={() => setCancelingAll(true)} data-testid="btn-cancel-all">
          미체결 일괄 취소
        </Button>
      }
    >
      <FilterBar
        onReset={
          filtered
            ? () => {
                common.reset()
                setStates([])
              }
            : undefined
        }
      >
        <SegmentedControl
          label="보기"
          options={VIEWS}
          value={all ? 'all' : 'live'}
          onChange={(view) => setShow(view === 'all' ? 'all' : null)}
        />
        <CommonFields filters={common} withSide />
        {all && (
          <div className="basis-full">
            <ChipToggleGroup label="상태" options={STATE_OPTIONS} values={states} onChange={setStates} />
          </div>
        )}
      </FilterBar>
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0 && pager.page === 1}
        empty={
          filtered ? (
            <EmptyState title="조건에 맞는 주문이 없습니다" hint="조건을 바꾸거나 초기화해 보세요." />
          ) : all ? (
            <EmptyState title="아직 낸 주문이 없습니다" />
          ) : (
            <EmptyState
              title="미체결 주문이 없습니다"
              hint={
                <>
                  <p>끝난 주문은 전체 보기에 있습니다.</p>
                  <Button className="mt-2" onClick={() => setShow('all')}>
                    전체 보기
                  </Button>
                </>
              }
            />
          )
        }
      >
        {({ items, next_cursor: next }) => (
          <>
            <DataTable
              caption="주문 목록"
              columns={columnsWith(setTask)}
              rows={items}
              rowKey={(o) => o.id}
              rowTone={(o) => (o.needs_operator ? 'serious' : undefined)}
              onRowClick={(o) => onOpen(o.id)}
            />
            <ListPager pager={pager} next={next} busy={query.isPlaceholderData} />
          </>
        )}
      </QueryBoundary>
      <OrderTaskDialog task={task} onClose={() => setTask(null)} />
      {cancelingAll && <CancelAllDialog onClose={() => setCancelingAll(false)} />}
    </Card>
  )
}

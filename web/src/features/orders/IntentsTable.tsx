import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Card,
  ChipToggleGroup,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  FilterBar,
  type Option,
  QueryBoundary,
  Select,
  SymbolCell,
} from '../../components/ui/index.ts'
import { fmtInt, fmtQty } from '../../lib/format.ts'
import {
  INTENT_PURPOSE_LABEL,
  INTENT_RESULT_LABEL,
  INTENT_STATE_LABEL,
  INTENT_STATE_TONE,
} from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryList, useQueryParam } from '../../lib/url.ts'
import { CommonFields } from './FilterFields.tsx'
import { known, useCommonFilters } from './filters.ts'
import { ListPager } from './ListPager.tsx'
import { Moment, NeedsOperator, SideText } from './parts.tsx'
import { INTENT_RESULT_TONE, intentReason } from './terms.ts'

type Intent = Schemas['IntentOut']

const STATE_OPTIONS = known(INTENT_STATE_LABEL, Object.keys(INTENT_STATE_LABEL)).map((value) => ({
  value,
  label: INTENT_STATE_LABEL[value],
}))
const PURPOSE_OPTIONS: readonly Option<Schemas['IntentPurpose'] | ''>[] = [
  { value: '', label: '전체' },
  ...known(INTENT_PURPOSE_LABEL, Object.keys(INTENT_PURPOSE_LABEL)).map((value) => ({
    value,
    label: INTENT_PURPOSE_LABEL[value],
  })),
]

const COLUMNS: readonly Column<Intent>[] = [
  { id: 'at', header: '시각', cell: (i) => <Moment at={i.created_at} /> },
  { id: 'symbol', header: '종목', cell: (i) => <SymbolCell symbol={i.symbol} name={i.name} to={`/market/${i.symbol}`} /> },
  { id: 'side', header: '매수·매도', cell: (i) => <SideText side={i.side} /> },
  {
    id: 'purpose',
    header: '목적',
    cell: (i) => <span className="whitespace-nowrap">{INTENT_PURPOSE_LABEL[i.purpose]}</span>,
  },
  {
    id: 'state',
    header: '상태',
    cell: (i) => (
      <span className="flex flex-wrap items-center gap-1">
        <EnumChip value={i.state} labels={INTENT_STATE_LABEL} tones={INTENT_STATE_TONE} />
        {i.needs_operator && <NeedsOperator />}
      </span>
    ),
  },
  {
    id: 'result',
    header: '결과',
    cell: (i) => <EnumChip value={i.result} labels={INTENT_RESULT_LABEL} tones={INTENT_RESULT_TONE} />,
  },
  { id: 'reason', header: '사유', cell: (i) => <span className="whitespace-nowrap">{intentReason(i.state_reason)}</span> },
  {
    id: 'qty',
    header: '수량',
    align: 'right',
    // 리스크가 줄였거나 거절했으면 요청한 수량을 함께 보인다.
    cell: (i) =>
      i.requested_qty === null || i.requested_qty === i.qty
        ? fmtQty(i.qty)
        : `요청 ${fmtInt(i.requested_qty)} → ${fmtQty(i.qty)}`,
    sortValue: (i) => i.qty,
  },
  { id: 'filled', header: '체결 수량', align: 'right', cell: (i) => fmtQty(i.filled_qty), sortValue: (i) => i.filled_qty },
  { id: 'orders', header: '주문 수', align: 'right', cell: (i) => fmtInt(i.n_orders) },
  {
    id: 'why',
    header: '근거',
    cell: (i) => (
      <span className="block max-w-72 truncate" title={i.rationale_ko}>
        {i.rationale_ko}
      </span>
    ),
  },
]

/** 사고팔기로 한 결정과 그 끝. 리스크가 거절한 것도 남아 있다. */
export function IntentsTable({ onOpen }: { onOpen: (intentId: string) => void }) {
  const common = useCommonFilters()
  // 주문 탭의 상태 필터와 값의 종류가 달라 이름을 따로 쓴다.
  const [rawStates, setStates] = useQueryList('istate')
  const [rawPurpose, setPurpose] = useQueryParam('purpose', '')
  const states = known(INTENT_STATE_LABEL, rawStates)
  const purposes = known(INTENT_PURPOSE_LABEL, [rawPurpose])

  const filter: ListFilter<'/api/intents'> = {
    states,
    purposes,
    symbol: common.symbol,
    trade_date: common.date,
  }
  const pager = useCursorStack(JSON.stringify(filter))
  const query = useQuery({ ...q.intents.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const filtered = common.symbol !== '' || common.date !== '' || states.length > 0 || purposes.length > 0

  return (
    <Card title="의도">
      <FilterBar
        onReset={
          filtered
            ? () => {
                common.reset()
                setStates([])
                setPurpose(null)
              }
            : undefined
        }
      >
        <div className="w-32">
          <Select
            label="목적"
            value={purposes[0] ?? ''}
            options={PURPOSE_OPTIONS}
            onChange={(purpose) => setPurpose(purpose === '' ? null : purpose)}
          />
        </div>
        <CommonFields filters={common} />
        <div className="basis-full">
          <ChipToggleGroup label="상태" options={STATE_OPTIONS} values={states} onChange={setStates} />
        </div>
      </FilterBar>
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0 && pager.page === 1}
        empty={
          filtered ? (
            <EmptyState title="조건에 맞는 의도가 없습니다" hint="조건을 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState
              title="아직 만든 의도가 없습니다"
              hint="에이전트가 사거나 팔기로 하면 리스크 판정과 함께 여기에 남습니다."
            />
          )
        }
      >
        {({ items, next_cursor: next }) => (
          <>
            <DataTable
              caption="의도 목록"
              columns={COLUMNS}
              rows={items}
              rowKey={(i) => i.intent_id}
              rowTone={(i) => (i.needs_operator ? 'serious' : undefined)}
              onRowClick={(i) => onOpen(i.intent_id)}
            />
            <ListPager pager={pager} next={next} busy={query.isPlaceholderData} />
          </>
        )}
      </QueryBoundary>
    </Card>
  )
}

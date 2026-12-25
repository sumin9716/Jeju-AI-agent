/** 승인 이력. 행을 누르면 그 승인의 리스크 판정과 알림 이력을 옆에 연다. 고른 것은 주소에 남는다. */
import { useQuery } from '@tanstack/react-query'
import { type ApprovalStatusFilter, q } from '../../api/keys.ts'
import {
  Button,
  Card,
  type Column,
  DataTable,
  Drawer,
  EmptyState,
  EnumChip,
  Pager,
  QueryBoundary,
  Select,
  SymbolCell,
} from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtQty } from '../../lib/format.ts'
import { APPROVAL_STATUS_LABEL } from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import { setApprovalTrayOpen } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'
import { ApprovalDetail } from './ApprovalDetail.tsx'
import { Note, SideText, When } from './cells.tsx'
import { APPROVAL_STATUS_TONE } from './terms.ts'

type Approval = Schemas['ApprovalOut']

const FILTER_LABEL = { all: '전체', ...APPROVAL_STATUS_LABEL } satisfies Record<ApprovalStatusFilter, string>
const FILTERS = (Object.keys(FILTER_LABEL) as ApprovalStatusFilter[]).map((value) => ({
  value,
  label: FILTER_LABEL[value],
}))

/** 주소에 모르는 값이 적혀 있으면 전체를 보인다. */
function asFilter(raw: string): ApprovalStatusFilter {
  return FILTERS.find((f) => f.value === raw)?.value ?? 'all'
}

const COLUMNS: readonly Column<Approval>[] = [
  { id: 'no', header: '번호', cell: (a) => <span className="whitespace-nowrap">승인 {a.approval_no}번</span> },
  {
    id: 'symbol',
    header: '종목',
    cell: ({ intent, summary_ko }) =>
      intent === null ? summary_ko : <SymbolCell symbol={intent.symbol} name={intent.name} to={`/market/${intent.symbol}`} />,
  },
  { id: 'side', header: '매수·매도', cell: (a) => <SideText side={a.intent?.side} /> },
  { id: 'qty', header: '수량', align: 'right', cell: (a) => fmtQty(a.intent?.qty ?? null) },
  { id: 'cost', header: '예상 금액', align: 'right', cell: (a) => fmtKRW(a.est_cost_krw) },
  { id: 'status', header: '상태', cell: (a) => <Status approval={a} /> },
  { id: 'requested', header: '요청', cell: (a) => <When at={a.requested_at} /> },
  { id: 'resolved', header: '처리', cell: (a) => <When at={a.resolved_at} /> },
  { id: 'by', header: '처리자', cell: (a) => a.resolved_by ?? <span className="text-ink-2">{DASH}</span> },
  { id: 'note', header: '메모', cell: (a) => <Note text={a.note} /> },
]

/** 판정은 승인함에서만 한다. 남은 시간이 보이지 않는 표에서 한 번에 승인되지 않게 한다. */
function Status({ approval: { status, approval_no } }: { approval: Approval }) {
  const chip = <EnumChip value={status} labels={APPROVAL_STATUS_LABEL} tones={APPROVAL_STATUS_TONE} />
  if (status !== 'pending') return chip
  return (
    <span className="inline-flex items-center gap-2">
      {chip}
      <Button size="sm" aria-label={`승인 ${approval_no}번: 승인함 열기`} onClick={() => setApprovalTrayOpen(true)}>
        승인함 열기
      </Button>
    </span>
  )
}

export function ApprovalsHistory() {
  const [raw, setStatus] = useQueryParam('status', 'all')
  const status = asFilter(raw)
  const pager = useCursorStack(status)
  const query = useQuery(q.approvals.list(status, pager.cursor))
  const [selected, select] = useQueryParam('approval', '')
  const next = query.data?.next_cursor ?? null
  return (
    <Card
      title="승인 이력"
      actions={
        <div className="w-32">
          <Select
            label={<span className="sr-only">승인 상태</span>}
            value={status}
            onChange={(v) => setStatus(v === 'all' ? null : v)}
            options={FILTERS}
          />
        </div>
      }
    >
      <QueryBoundary
        query={query}
        // 앞의 쪽이 꽉 찼으면 다음 쪽이 비어 온다. 승인이 하나도 없었던 것이 아니다.
        isEmpty={(data) => data.items.length === 0 && pager.page === 1}
        empty={<EmptyState title={status === 'all' ? '승인 요청이 아직 없습니다' : '이 상태의 승인이 없습니다'} />}
      >
        {({ items }) => (
          <DataTable
            caption="승인 이력"
            columns={COLUMNS}
            rows={items}
            rowKey={(a) => a.approval_id}
            onRowClick={(a) => select(a.approval_id)}
          />
        )}
      </QueryBoundary>
      {(pager.page > 1 || next !== null) && (
        <Pager
          page={pager.page}
          hasPrev={pager.page > 1}
          hasNext={next !== null}
          onFirst={pager.first}
          onPrev={pager.prev}
          onNext={() => next !== null && pager.next(next)}
        />
      )}
      <Drawer open={selected !== ''} onClose={() => select(null)} title="승인 상세">
        <ApprovalDetail id={selected} />
      </Drawer>
    </Card>
  )
}

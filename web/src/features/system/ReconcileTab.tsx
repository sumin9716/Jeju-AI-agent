/** `대사` 탭: 원장이 브로커와 맞는가. 사람이 정해야 하는 차이를 여기서 닫는다. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import { CommandButton } from '../../commands/index.ts'
import {
  Button,
  Card,
  Checkbox,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  JsonView,
  QueryBoundary,
  SegmentedControl,
  SymbolCell,
} from '../../components/ui/index.ts'
import { fmtInt } from '../../lib/format.ts'
import {
  DIFF_ACTION_LABEL,
  DIFF_CODE_LABEL,
  DIFF_SEVERITY_LABEL,
  RECONCILE_OUTCOME_LABEL,
  RECONCILE_OUTCOME_TONE,
  RECONCILE_SCOPE_LABEL,
  RECONCILE_TRIGGER_LABEL,
} from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'
import { ListPager, When } from './parts.tsx'
import { ResolveDiffDialog } from './ResolveDiffDialog.tsx'
import { DIFF_SEVERITY_TONE } from './terms.ts'

type Run = Schemas['ReconcileRunOut']
type Diff = Schemas['ReconcileDiffOut']
type ManualScope = Exclude<Schemas['ReconcileScope'], 'EOD'>

/** 마감 대사는 장 마감 작업만 돌린다. */
const SCOPE_OPTIONS = (['ORDERS', 'POSITIONS', 'FULL'] as const).map((value) => ({
  value,
  label: RECONCILE_SCOPE_LABEL[value],
}))

const RUN_COLUMNS: readonly Column<Run>[] = [
  { id: 'started', header: '시작', cell: (r) => <When at={r.started_at} /> },
  { id: 'scope', header: '범위', cell: (r) => <EnumChip value={r.scope} labels={RECONCILE_SCOPE_LABEL} /> },
  { id: 'trigger', header: '계기', cell: (r) => <EnumChip value={r.trigger} labels={RECONCILE_TRIGGER_LABEL} /> },
  {
    id: 'outcome',
    header: '결과',
    cell: (r) =>
      r.outcome === null ? (
        <span className="chip tone-info">진행 중</span>
      ) : (
        <EnumChip value={r.outcome} labels={RECONCILE_OUTCOME_LABEL} tones={RECONCILE_OUTCOME_TONE} />
      ),
  },
  { id: 'calls', header: '호출', align: 'right', cell: (r) => `${fmtInt(r.calls)}회` },
  { id: 'diffs', header: '차이', align: 'right', cell: (r) => `${fmtInt(r.diffs)}건` },
  { id: 'error', header: '오류', width: '100%', cell: (r) => <span className="line-clamp-2 min-w-32">{r.error}</span> },
]

export function ReconcileTab() {
  return (
    <div className="grid grid-cols-1 gap-4">
      <RunsCard />
      <DiffsCard />
    </div>
  )
}

function RunsCard() {
  const [scope, setScope] = useState<ManualScope>('FULL')
  const pager = useCursorStack('')
  const runs = useQuery({ ...q.system.reconcileRuns({}, pager.cursor), placeholderData: keepPreviousData })
  return (
    <Card
      title="대사 기록"
      actions={
        <>
          <SegmentedControl label="범위" options={SCOPE_OPTIONS} value={scope} onChange={setScope} />
          <CommandButton type="reconcile.run" input={{ path: {}, body: { scope } }} variant="primary" />
        </>
      }
    >
      <QueryBoundary
        query={runs}
        isEmpty={(data) => data.items.length === 0}
        empty={<EmptyState title="아직 대사를 하지 않았습니다" hint="장중에는 정해진 간격으로 스스로 돕니다." />}
      >
        {(data) => (
          <DataTable
            caption="대사 실행 기록"
            columns={RUN_COLUMNS}
            rows={data.items}
            rowKey={(r) => r.id}
            maxHeight={280}
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={runs} />
    </Card>
  )
}

function DiffsCard() {
  const [open, setOpen] = useQueryParam('open', '1')
  const openOnly = open !== '0'
  const pager = useCursorStack(String(openOnly))
  const diffs = useQuery({
    ...q.system.reconcileDiffs({ open_only: openOnly }, pager.cursor),
    placeholderData: keepPreviousData,
  })
  const [opened, setOpened] = useState<Diff | null>(null)
  // 열어 둔 사이에 확인 대기이던 차이가 종목을 막을 수 있다. 목록에 있는 동안은 새로 읽은 행을 보인다.
  const resolving = opened && (diffs.data?.items.find((d) => d.id === opened.id) ?? opened)

  const columns: readonly Column<Diff>[] = [
    {
      id: 'code',
      header: '차이',
      cell: (d) => (
        <span className="grid justify-items-start gap-1">
          <span className="font-bold whitespace-nowrap">{DIFF_CODE_LABEL[d.code]}</span>
          <EnumChip value={d.severity} labels={DIFF_SEVERITY_LABEL} tones={DIFF_SEVERITY_TONE} />
        </span>
      ),
    },
    {
      id: 'target',
      header: '종목·주문',
      cell: (d) => (
        <span className="grid justify-items-start gap-1">
          {d.symbol !== null && <SymbolCell symbol={d.symbol} name={d.name} to={`/market/${d.symbol}`} />}
          {d.order_id !== null && (
            <Link
              to={`/orders?order=${d.order_id}`}
              className="whitespace-nowrap underline decoration-axis underline-offset-4 hover:decoration-ink"
            >
              주문 {d.order_id}
            </Link>
          )}
        </span>
      ),
    },
    { id: 'action', header: '조치', cell: (d) => <EnumChip value={d.action} labels={DIFF_ACTION_LABEL} /> },
    { id: 'confirmed', header: '확인', align: 'right', cell: (d) => `${fmtInt(d.confirmed)}회` },
    {
      id: 'at',
      header: '발견·해소',
      cell: (d) => (
        <span className="grid">
          <When at={d.created_at} />
          {d.resolved_at === null ? <span className="text-ink-2">미해소</span> : <When at={d.resolved_at} />}
        </span>
      ),
    },
    // 해소할 때 견줘 볼 값이므로 미해소 행은 펼쳐 둔다.
    { id: 'ledger', header: '원장', cell: (d) => <Side value={d.ledger_json} resolved={d.resolved_at !== null} /> },
    { id: 'broker', header: '브로커', cell: (d) => <Side value={d.broker_json} resolved={d.resolved_at !== null} /> },
    {
      id: 'resolve',
      header: <span className="sr-only">명령</span>,
      align: 'right',
      cell: (d) =>
        d.resolved_at === null && (
          <Button size="sm" aria-label={`${diffName(d)} 해소`} onClick={() => setOpened(d)}>
            해소
          </Button>
        ),
    },
  ]

  return (
    <Card
      title="대사 차이"
      actions={<Checkbox label="미해소만" value={openOnly} onChange={(on) => setOpen(on ? null : '0')} />}
    >
      <QueryBoundary
        query={diffs}
        isEmpty={(data) => data.items.length === 0}
        empty={
          openOnly ? (
            <EmptyState title="해소할 차이가 없습니다" hint="‘미해소만’을 끄면 지난 차이까지 보입니다." />
          ) : (
            <EmptyState title="기록된 차이가 없습니다" />
          )
        }
      >
        {(data) => (
          <DataTable
            caption="원장과 브로커의 차이"
            columns={columns}
            rows={data.items}
            rowKey={(d) => d.id}
            rowTone={(d) => (d.resolved_at === null && d.severity === 'blocking' ? 'critical' : undefined)}
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={diffs} />
      {resolving !== null && (
        <ResolveDiffDialog diff={resolving} name={diffName(resolving)} onClose={() => setOpened(null)} />
      )}
    </Card>
  )
}

function Side({ value, resolved }: { value: Schemas['JsonObject'] | null; resolved: boolean }) {
  return (
    <div className="min-w-40">
      <JsonView value={value} collapsed={resolved && value !== null} />
    </div>
  )
}

/** 단추와 대화상자가 어느 차이인지 말할 때 쓰는 이름. */
function diffName(d: Diff): string {
  const target = d.name ?? d.symbol ?? (d.order_id === null ? null : `주문 ${d.order_id}`)
  return target === null ? DIFF_CODE_LABEL[d.code] : `${target} ${DIFF_CODE_LABEL[d.code]}`
}

import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { type ListFilter, q } from '../../api/keys.ts'
import { CommandButton } from '../../commands/index.ts'
import {
  Card,
  ChipToggleGroup,
  type Column,
  DataTable,
  DateField,
  EmptyState,
  EnumChip,
  FilterBar,
  type Option,
  PageHeader,
  Pager,
  QueryBoundary,
  Select,
} from '../../components/ui/index.ts'
import { DASH, fmtInt } from '../../lib/format.ts'
import { MARKET_VIEW_LABEL, RUN_KIND_LABEL, RUN_STATUS_LABEL } from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtTime, kstDateOf, parseInstant } from '../../lib/time.ts'
import { useQueryList, useQueryParam } from '../../lib/url.ts'
import { Mono, RunResult } from './parts.tsx'
import { RUN_STATUS_TONE } from './terms.ts'

type Run = Schemas['RunOut']

const KIND_OPTIONS: readonly Option<Schemas['RunKind'] | ''>[] = [
  { value: '', label: '전체' },
  { value: 'cycle', label: RUN_KIND_LABEL.cycle },
  { value: 'manual', label: RUN_KIND_LABEL.manual },
]
const STATUS_OPTIONS = (Object.keys(RUN_STATUS_LABEL) as Schemas['RunStatus'][]).map((value) => ({
  value,
  label: RUN_STATUS_LABEL[value],
}))

const COLUMNS: readonly Column<Run>[] = [
  {
    id: 'started',
    header: '시작',
    // 하루의 실행을 훑는 표라 시각을 앞세우고 날짜는 아래에 작게 둔다.
    cell: (r) => (
      <time dateTime={r.started_at} className="whitespace-nowrap tabular-nums">
        {fmtTime(r.started_at)}
        <br />
        <span className="inline-block text-caption text-ink-2">{r.trade_date}</span>
      </time>
    ),
  },
  { id: 'kind', header: '종류', cell: (r) => <EnumChip value={r.kind} labels={RUN_KIND_LABEL} /> },
  { id: 'slot', header: '슬롯', cell: (r) => <span className="font-mono whitespace-nowrap">{r.slot}</span> },
  {
    id: 'status',
    header: '상태',
    cell: (r) => <EnumChip value={r.status} labels={RUN_STATUS_LABEL} tones={RUN_STATUS_TONE} />,
  },
  { id: 'outcome', header: '결과', cell: (r) => <RunResult run={r} /> },
  {
    id: 'model',
    header: '모델',
    cell: (r) => (
      <span className="text-caption whitespace-nowrap">
        <Mono text={r.model_name} />
      </span>
    ),
  },
  { id: 'view', header: '시장 관점', cell: (r) => <EnumChip value={r.market_view} labels={MARKET_VIEW_LABEL} /> },
  {
    id: 'summary',
    header: '요약',
    width: '100%',
    cell: (r) => <span className="line-clamp-2 min-w-56">{r.summary_ko ?? DASH}</span>,
  },
  {
    id: 'items',
    header: '항목',
    align: 'right',
    cell: (r) => `${fmtInt(r.n_items)} (진입 ${fmtInt(r.n_entry_items)})`,
  },
  { id: 'intents', header: '의도', align: 'right', cell: (r) => fmtInt(r.n_intents) },
]

/** 달력에 있는 날인가. `2026-02-30`은 오류 없이 3월 2일로 읽히므로 읽은 날을 다시 글자로 바꿔 견준다. */
function isCalendarDate(text: string): boolean {
  const ms = parseInstant(`${text}T00:00:00+09:00`)
  return !Number.isNaN(ms) && kstDateOf(ms) === text
}

/** 주소를 손으로 고쳐 모르는 값이 들어와도 서버의 422 대신 그 조건만 뺀 목록이 보이게 한다. */
function useRunFilter() {
  const [date, setDate] = useQueryParam('date', '')
  const [kind, setKind] = useQueryParam('kind', '')
  const [statuses, setStatuses] = useQueryList('status')
  const filter: ListFilter<'/api/runs'> = {
    trade_date: isCalendarDate(date) ? date : undefined,
    kind: kind === 'cycle' || kind === 'manual' ? kind : undefined,
    statuses: STATUS_OPTIONS.map((o) => o.value).filter((v) => statuses.includes(v)),
  }
  const active = date !== '' || kind !== '' || statuses.length > 0
  const reset = () => {
    setDate(null)
    setKind(null)
    setStatuses([])
  }
  return { filter, active, setDate, setKind, setStatuses, reset }
}

/** 실행 목록. 최신이 위다. */
export function RunsTable() {
  const navigate = useNavigate()
  const { filter, active, setDate, setKind, setStatuses, reset } = useRunFilter()
  const pager = useCursorStack(JSON.stringify(filter))
  // 쪽이나 필터를 바꾸는 동안 표가 사라졌다 나타나지 않게 앞의 행을 흐리게 남긴다.
  const query = useQuery({ ...q.runs.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const open = (runId: string) => void navigate(`/decisions/${runId}`)

  return (
    <>
      <PageHeader
        title="판단 기록"
        subtitle="에이전트가 언제 무엇을 보고 어떻게 판단했는지 남긴 기록입니다."
        actions={
          <CommandButton
            type="agent.run_now"
            input={{ path: {}, body: {} }}
            label="지금 판단 실행"
            variant="primary"
            testId="btn-run-now"
            onDone={({ result }) => {
              if (result !== null) open(result.run_id)
            }}
          />
        }
      />
      <Card>
        <FilterBar onReset={active ? reset : undefined}>
          <DateField label="거래일" value={filter.trade_date ?? ''} onChange={(v) => setDate(v === '' ? null : v)} />
          <Select
            label="종류"
            value={filter.kind ?? ''}
            options={KIND_OPTIONS}
            onChange={(v) => setKind(v === '' ? null : v)}
          />
          <ChipToggleGroup
            label="상태"
            options={STATUS_OPTIONS}
            values={filter.statuses ?? []}
            onChange={setStatuses}
          />
        </FilterBar>
        <QueryBoundary
          query={query}
          isEmpty={(data) => data.items.length === 0 && pager.page === 1}
          empty={
            active ? (
              <EmptyState title="조건에 맞는 실행이 없습니다" hint="필터를 바꾸거나 초기화해 보세요." />
            ) : (
              <EmptyState
                title="아직 판단을 실행하지 않았습니다"
                hint="장중에 정해진 간격으로 실행됩니다. 위의 단추로 바로 실행할 수도 있습니다."
              />
            )
          }
        >
          {({ items, next_cursor: next }) => (
            <>
              <DataTable
                caption="판단 실행 목록"
                columns={COLUMNS}
                rows={items}
                rowKey={(r) => r.run_id}
                onRowClick={(r) => open(r.run_id)}
              />
              {(pager.page > 1 || next !== null) && (
                <Pager
                  page={pager.page}
                  hasPrev={pager.page > 1}
                  hasNext={next !== null}
                  onFirst={pager.first}
                  onPrev={pager.prev}
                  onNext={() => {
                    if (next !== null) pager.next(next)
                  }}
                />
              )}
            </>
          )}
        </QueryBoundary>
      </Card>
    </>
  )
}

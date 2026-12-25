import { useQuery } from '@tanstack/react-query'
import { memo } from 'react'
import { useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import { Card, type Column, DataTable, EmptyState, EnumChip, QueryBoundary } from '../../components/ui/index.ts'
import { fmtInt } from '../../lib/format.ts'
import { DECISION_STATUS_LABEL, RUN_OUTCOME_LABEL, RUN_STATUS_LABEL, SKIP_REASON_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { IsoDate } from '../../lib/time.ts'
import { MoreLink, When } from './parts.tsx'
import { RUN_OUTCOME_TONE, RUN_STATUS_TONE } from './tones.ts'

type Run = Schemas['RunOut']

const SHOWN = 5

/** 건너뛴 실행은 "건너뜀"을 되풀이하지 않고 그 이유를, 모델이 실패한 실행은 그 원인을 덧붙인다. */
function RunSummary({ run }: { run: Run }) {
  const { outcome, skip_reason: skipped, fallback_reason: fallback } = run
  return (
    <>
      <span className="flex flex-wrap items-center gap-1">
        <EnumChip value={run.status} labels={RUN_STATUS_LABEL} tones={RUN_STATUS_TONE} />
        {skipped !== null && <EnumChip value={skipped} labels={SKIP_REASON_LABEL} />}
        {skipped === null && outcome !== null && (
          <EnumChip value={outcome} labels={RUN_OUTCOME_LABEL} tones={RUN_OUTCOME_TONE} />
        )}
        {fallback !== null && (
          <EnumChip value={fallback} labels={DECISION_STATUS_LABEL} tones={{ [fallback]: 'warning' }} />
        )}
      </span>
      {run.summary_ko !== null && <span className="mt-1 line-clamp-2">{run.summary_ko}</span>}
    </>
  )
}

const columnsFor = (today: IsoDate | null): Column<Run>[] => [
  { id: 'started', header: '시작', cell: (r) => <When at={r.started_at} today={today} /> },
  { id: 'result', header: '판단', width: '100%', cell: (r) => <RunSummary run={r} /> },
  { id: 'intents', header: '의도', align: 'right', cell: (r) => `${fmtInt(r.n_intents)}건` },
]

/** 최근 판단. 무엇을 왜 했는지 한 줄로 보고, 누르면 근거 전체가 열린다. */
export const RecentRunsCard = memo(function RecentRunsCard({ today }: { today: IsoDate | null }) {
  const navigate = useNavigate()
  const query = useQuery(q.runs.list({}, null))
  return (
    <Card title="최근 판단" actions={<MoreLink to="/decisions">판단 기록</MoreLink>}>
      <QueryBoundary
        query={query}
        isEmpty={({ items }) => items.length === 0}
        empty={<EmptyState title="아직 실행한 판단이 없습니다" hint="장중에 정해진 간격으로 실행됩니다" />}
      >
        {({ items }) => (
          <DataTable
            caption={`최근 판단 ${SHOWN}건`}
            columns={columnsFor(today)}
            rows={items.slice(0, SHOWN)}
            rowKey={(r) => r.run_id}
            onRowClick={(r) => void navigate(`/decisions/${r.run_id}`)}
          />
        )}
      </QueryBoundary>
    </Card>
  )
})

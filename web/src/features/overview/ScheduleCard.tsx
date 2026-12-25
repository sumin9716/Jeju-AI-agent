import { useQuery } from '@tanstack/react-query'
import { memo } from 'react'
import { q } from '../../api/keys.ts'
import {
  Card,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  QueryBoundary,
  StatusBadge,
} from '../../components/ui/index.ts'
import { fmtInt } from '../../lib/format.ts'
import { JOB_LABEL, JOB_RUN_STATUS_LABEL, JOB_TRIGGER_LABEL } from '../../lib/labels.ts'
import { fmtTimeShort } from '../../lib/time.ts'
import { MoreLink } from './parts.tsx'
import { type JobLine, jobLines } from './schedule.ts'
import { JOB_RUN_STATUS_TONE } from './tones.ts'

const NOT_PUBLISHED = '오늘 일정이 아직 게시되지 않았습니다'

function Due({ line }: { line: JobLine }) {
  const { planned, latest } = line
  if (planned === null) {
    return (
      <span className="whitespace-nowrap tabular-nums">
        {fmtTimeShort(latest?.started_at ?? null)}{' '}
        <EnumChip value={latest?.trigger ?? null} labels={JOB_TRIGGER_LABEL} />
      </span>
    )
  }
  const { first, last } = planned
  return (
    <span className="whitespace-nowrap tabular-nums">
      <time dateTime={first}>{fmtTimeShort(first)}</time>
      {last !== first && (
        <>
          {' ~ '}
          <time dateTime={last}>{fmtTimeShort(last)}</time>
        </>
      )}
    </span>
  )
}

function Progress({ line }: { line: JobLine }) {
  const { planned, ran, latest, next, troubles } = line
  const repeated = planned !== null && planned.slots > 1
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      {latest === null ? (
        <span className="chip tone-neutral text-ink-2">{next === null ? '기록 없음' : '예정'}</span>
      ) : (
        <EnumChip value={latest.status} labels={JOB_RUN_STATUS_LABEL} tones={JOB_RUN_STATUS_TONE} />
      )}
      {troubles.map(({ status, count }) => (
        <StatusBadge
          key={status}
          tone={JOB_RUN_STATUS_TONE[status]}
          label={`${JOB_RUN_STATUS_LABEL[status]} ${fmtInt(count)}회`}
        />
      ))}
      {repeated && (
        <span className="text-ink-2 tabular-nums">
          {ran}/{planned.slots}회
        </span>
      )}
      {repeated && next !== null && (
        <span className="whitespace-nowrap text-ink-2 tabular-nums">다음 {fmtTimeShort(next)}</span>
      )}
    </span>
  )
}

const COLUMNS: Column<JobLine>[] = [
  { id: 'job', header: '작업', cell: (l) => <span className="whitespace-nowrap">{JOB_LABEL[l.jobId]}</span> },
  { id: 'due', header: '예정', cell: (l) => <Due line={l} /> },
  { id: 'status', header: '상태', width: '100%', cell: (l) => <Progress line={l} /> },
]

/** 오늘의 일정. 무엇이 끝났고 다음은 무엇인지 본다. 칸마다의 기록과 수동 실행은 시스템 화면에 있다. */
export const ScheduleCard = memo(function ScheduleCard() {
  const query = useQuery(q.system.jobs())
  return (
    <Card title="오늘 일정" actions={<MoreLink to="/system?tab=jobs">전체 일정</MoreLink>}>
      <QueryBoundary
        query={query}
        isEmpty={({ items }) => items.length === 0}
        empty={
          query.data?.plan_published === false ? (
            <EmptyState title={NOT_PUBLISHED} hint="트레이더가 하루 일정을 세우면 여기에 나타납니다" />
          ) : (
            <EmptyState title="오늘 예정된 작업이 없습니다" />
          )
        }
      >
        {({ items, plan_published: published }) => (
          <>
            {!published && <p className="mb-2 text-table text-ink-2">{NOT_PUBLISHED}</p>}
            <DataTable caption="오늘 일정" columns={COLUMNS} rows={jobLines(items)} rowKey={(l) => l.key} />
          </>
        )}
      </QueryBoundary>
    </Card>
  )
})

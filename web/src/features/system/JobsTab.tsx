/** `일정` 탭: 오늘 무엇이 언제 돌고 어떻게 끝났는가. */
import { useQuery } from '@tanstack/react-query'
import { memo } from 'react'
import { q } from '../../api/keys.ts'
import { CommandButton } from '../../commands/index.ts'
import {
  Banner,
  Card,
  Checkbox,
  type Column,
  DataTable,
  DateField,
  EmptyState,
  EnumChip,
  FilterBar,
  JsonView,
  QueryBoundary,
} from '../../components/ui/index.ts'
import { useServerClock, useServerNow } from '../../lib/clock.ts'
import { JOB_LABEL, JOB_RUN_STATUS_LABEL, JOB_TRIGGER_LABEL } from '../../lib/labels.ts'
import { isTraderAlive, useRuntime } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtDateTime, fmtDuration, fmtTimeShort, type IsoDate } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { Code, When } from './parts.tsx'
import { keySlots, runTone, type Slot, slotsOf } from './slots.ts'
import { JOB_RUN_STATUS_TONE, knownDate } from './terms.ts'

type JobRun = Schemas['JobRunOut']

const MINUTE_MS = 60_000

/** `stacked`이면 좁은 화면에서 id를 아래 줄에 적는다. 시각이 두 줄로 서는 표에서 상태의 자리를 낸다. */
function JobName({ id, stacked = false }: { id: Schemas['JobId']; stacked?: boolean }) {
  return (
    <span className="whitespace-nowrap">
      {JOB_LABEL[id]}{' '}
      <span className={stacked ? 'block text-ink-2 sm:inline' : 'text-ink-2'}>
        <Code>{id}</Code>
      </span>
    </span>
  )
}

function RunStatus({ run }: { run: JobRun }) {
  return <EnumChip value={run.status} labels={JOB_RUN_STATUS_LABEL} tones={JOB_RUN_STATUS_TONE} />
}

/** 돌지 못했거나 실패한 까닭. */
function RunReason({ run }: { run: JobRun | null }) {
  if (run === null) return null
  const { error_type: type, error_message: message, skip_reason: skipped } = run
  if (type !== null || message !== null) {
    return (
      <span className="line-clamp-3 min-w-48">
        {type !== null && <Code>{type}</Code>} {message}
      </span>
    )
  }
  return skipped === null ? null : <Code>{skipped}</Code>
}

const JOB_COLUMNS: readonly Column<Slot>[] = [
  {
    id: 'due',
    header: '예정',
    cell: (job) =>
      job.due === null ? (
        <span className="whitespace-nowrap text-ink-2">계획 외</span>
      ) : (
        <time dateTime={job.due} title={fmtDateTime(job.due)} className="font-bold tabular-nums">
          {fmtTimeShort(job.due)}
        </time>
      ),
  },
  { id: 'job', header: '작업', cell: (job) => <JobName id={job.job_id} /> },
  {
    id: 'status',
    header: '상태',
    cell: (job) =>
      job.run === null ? (
        <span className="chip tone-neutral">{job.passed ? '기록 없음' : '예정'}</span>
      ) : (
        <RunStatus run={job.run} />
      ),
  },
  {
    id: 'trigger',
    header: '계기',
    cell: (job) => <EnumChip value={job.run?.trigger ?? null} labels={JOB_TRIGGER_LABEL} />,
  },
  { id: 'took', header: '걸린 시간', align: 'right', cell: (job) => fmtDuration(job.run?.duration_ms ?? null) },
  { id: 'reason', header: '사유', width: '100%', cell: (job) => <RunReason run={job.run} /> },
  {
    id: 'run',
    header: <span className="sr-only">명령</span>,
    align: 'right',
    cell: (job) =>
      job.manual_allowed && (
        <CommandButton
          type="scheduler.run_job"
          input={{ path: { job_id: job.job_id }, body: {} }}
          label="수동 실행"
          ariaLabel={`${JOB_LABEL[job.job_id]}(${job.due === null ? '계획 외' : fmtTimeShort(job.due)}) 수동 실행`}
          size="sm"
        />
      ),
  },
]

const RUN_COLUMNS: readonly Column<JobRun>[] = [
  { id: 'started', header: '시작', cell: (run) => <When at={run.started_at} /> },
  { id: 'job', header: '작업', cell: (run) => <JobName id={run.job_id} stacked /> },
  { id: 'status', header: '상태', cell: (run) => <RunStatus run={run} /> },
  { id: 'trigger', header: '계기', cell: (run) => <EnumChip value={run.trigger} labels={JOB_TRIGGER_LABEL} /> },
  { id: 'took', header: '걸린 시간', align: 'right', cell: (run) => fmtDuration(run.duration_ms) },
  { id: 'reason', header: '사유', cell: (run) => <RunReason run={run} /> },
  {
    id: 'detail',
    header: '결과',
    width: '100%',
    cell: (run) =>
      Object.keys(run.detail).length > 0 && (
        <div className="min-w-32">
          <JsonView value={run.detail} collapsed />
        </div>
      ),
  },
]

export function JobsTab() {
  return (
    <div className="grid grid-cols-1 gap-4">
      <ScheduleCard />
      <HistoryCard />
    </div>
  )
}

/** 틱마다 다시 그리는 것은 이 껍데기뿐이다. 표는 트레이더가 멈춰 있을 때, 그것도 분이 바뀔 때만 새로 그린다. */
function ScheduleCard() {
  const nowMs = useServerNow()
  const stopped = useRuntime((s) => s.trader !== null && !isTraderAlive(s.trader))
  return <Schedule stoppedAt={stopped && nowMs !== null ? Math.floor(nowMs / MINUTE_MS) * MINUTE_MS : null} />
}

const Schedule = memo(function Schedule({ stoppedAt }: { stoppedAt: number | null }) {
  const jobs = useQuery(q.system.jobs())
  const [slots, setSlots] = useQueryParam('slots', '')
  const all = slots === 'all'
  return (
    <Card
      title="오늘의 일정"
      actions={<Checkbox label="반복 작업 모두 보기" value={all} onChange={(on) => setSlots(on ? 'all' : null)} />}
    >
      <QueryBoundary query={jobs}>
        {({ items, plan_published: published, trade_date: date }) => {
          const rows = slotsOf(items, stoppedAt)
          return (
            <div className="grid grid-cols-1 gap-3">
              <p className="text-table text-ink-2">
                {fmtDate(date)} 거래일의 계획과 실행 결과입니다.
                {!all && ' 되풀이되는 작업은 마지막으로 돈 것, 다음 것, 실패한 것만 보입니다.'}
              </p>
              {!published && (
                <Banner tone="warning" title="오늘의 일정 계획이 아직 없습니다">
                  일정 수립 작업이 끝나면 계획이 보입니다. 그때까지는 이미 실행한 작업만 보입니다.
                </Banner>
              )}
              <DataTable
                caption="오늘의 작업 일정"
                columns={JOB_COLUMNS}
                rows={all ? rows : keySlots(rows)}
                rowKey={(job) => job.run_key ?? job.run?.run_key ?? job.job_id}
                rowTone={(job) => runTone(job.run)}
                maxHeight={640}
                empty={<EmptyState title="아직 실행한 작업이 없습니다" />}
              />
            </div>
          )
        }}
      </QueryBoundary>
    </Card>
  )
})

function HistoryCard() {
  // 틱마다 다시 그리는 것은 이 껍데기뿐이고, 표는 날짜가 바뀔 때만 새로 그린다.
  const { tradeDate } = useServerClock()
  const [param, setParam] = useQueryParam('run_date', '')
  const date = knownDate(param) || tradeDate
  return (
    <Card title="실행 이력">
      <FilterBar onReset={param === '' ? undefined : () => setParam(null)}>
        <DateField label="거래일" value={date ?? ''} onChange={(v) => setParam(v === '' ? null : v)} />
      </FilterBar>
      <RunHistory date={date} />
    </Card>
  )
}

/** 거래일을 모르면(첫 틱 전) 조건 없이 묻고 서버가 오늘로 정한다. */
const RunHistory = memo(function RunHistory({ date }: { date: IsoDate | null }) {
  const runs = useQuery(q.system.jobRuns({ trade_date: date }))
  return (
    <QueryBoundary
      query={runs}
      isEmpty={(data) => data.items.length === 0}
      empty={<EmptyState title="이 날에 실행한 작업이 없습니다" hint="다른 거래일을 골라 보세요." />}
    >
      {(data) => (
        <>
          <DataTable
            caption="작업 실행 이력"
            columns={RUN_COLUMNS}
            rows={data.items}
            rowKey={(run) => run.run_key}
            rowTone={runTone}
            maxHeight={480}
          />
          {data.next_cursor !== null && (
            <p className="mt-2 text-caption text-ink-2">실행이 많아 최근 {data.items.length}건만 보입니다.</p>
          )}
        </>
      )}
    </QueryBoundary>
  )
})

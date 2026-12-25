/** 하루 일정을 작업마다 한 줄로 묶는다. 장중 판단만 서른다섯 칸이라, 칸마다 한 줄이면 지금 어디쯤인지 보이지 않는다. */
import type { Schemas } from '../../lib/schema.ts'
import { type IsoInstant, parseInstant } from '../../lib/time.ts'

type Job = Schemas['JobOut']
type JobRun = Schemas['JobRunOut']

/** 끝났지만 제대로 돌지 못한 상태. 뒤의 칸이 잘 돌아도 묻히지 않게 따로 센다. */
export const TROUBLES = ['error', 'missed', 'interrupted'] as const satisfies readonly Schemas['JobRunStatus'][]
export type Trouble = (typeof TROUBLES)[number]

export interface JobLine {
  key: string
  jobId: Schemas['JobId']
  /** 계획된 첫 칸과 끝 칸. 계획에 없던 실행(수동 등)이면 null이다. */
  planned: { first: IsoInstant; last: IsoInstant; slots: number } | null
  /** 기록이 있는 칸의 수. */
  ran: number
  /** 마지막으로 기록된 실행. */
  latest: JobRun | null
  /** 앞으로 돌 첫 칸. 더 없으면 null. */
  next: IsoInstant | null
  /** `latest`보다 앞선 칸들의 문제. */
  troubles: { status: Trouble; count: number }[]
}

/**
 * 일정이 어디까지 왔는지. 트레이더가 꺼져 있던 동안의 칸에는 기록이 아예 남지 않으므로,
 * 이보다 앞선 빈 칸은 "예정"이 아니라 지나간 칸이다. 배속 시계에서도 맞도록 응답 안의 시각만 견준다.
 */
function reachedMs(items: readonly Job[]): number {
  return Math.max(...items.map(({ run }) => (run === null ? -Infinity : parseInstant(run.started_at))))
}

type PlannedJob = Job & { due: IsoInstant }

function plannedLine(slots: readonly PlannedJob[], reached: number): JobLine | null {
  const [first] = slots
  const last = slots.at(-1)
  if (first === undefined || last === undefined) return null
  const runs = slots.flatMap(({ run }) => (run === null ? [] : [run]))
  const earlier = runs.slice(0, -1)
  return {
    key: first.job_id,
    jobId: first.job_id,
    planned: { first: first.due, last: last.due, slots: slots.length },
    ran: runs.length,
    latest: runs.at(-1) ?? null,
    next: slots.find((s) => s.run === null && parseInstant(s.due) > reached)?.due ?? null,
    troubles: TROUBLES.map((status) => ({ status, count: earlier.filter((r) => r.status === status).length })).filter(
      (t) => t.count > 0,
    ),
  }
}

/** 계획된 작업을 첫 예정 시각 순으로, 그 뒤에 계획에 없던 실행을 하나씩. */
export function jobLines(items: readonly Job[]): JobLine[] {
  const reached = reachedMs(items)
  const byJob = new Map<Schemas['JobId'], PlannedJob[]>()
  const unplanned: JobLine[] = []
  for (const item of items) {
    const { due, job_id: jobId, run } = item
    if (due !== null) byJob.set(jobId, [...(byJob.get(jobId) ?? []), { ...item, due }])
    else if (run !== null)
      unplanned.push({ key: run.run_key, jobId, planned: null, ran: 1, latest: run, next: null, troubles: [] })
  }
  return [...[...byJob.values()].flatMap((slots) => plannedLine(slots, reached) ?? []), ...unplanned]
}

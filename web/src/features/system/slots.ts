/** 하루 계획의 칸 가운데 무엇이 지나갔고 무엇을 먼저 보일지. */
import type { Schemas } from '../../lib/schema.ts'
import { parseInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'
import { JOB_RUN_STATUS_TONE } from './terms.ts'

type Job = Schemas['JobOut']

/** `passed`는 돌지 않은 채 때가 지났다는 뜻이다. */
export interface Slot extends Job {
  passed: boolean
}

/** 같은 시각에 선 다른 작업이 먼저 시작했다고 해서 곧 돌 칸을 지나간 것으로 보지 않는다. */
const ABOUT_TO_RUN_MS = 60_000

/**
 * 트레이더가 꺼져 있던 동안의 칸에는 `missed`조차 남지 않는다(`ops.md` 5.3절). 그런 빈 칸을 앞으로 돌 것처럼
 * 보이지 않게, 가장 늦게 시작한 실행보다 앞선 칸은 지나간 것으로 본다. 배속 시계에서도 맞도록 응답 안의 시각끼리만 견준다.
 *
 * 트레이더가 멈춰 있으면 새로 시작하는 실행이 없어 그 기준도 멈춘다. 그때만 서버의 지금(`stoppedAt`)까지 지난 것으로 본다.
 */
export function slotsOf(jobs: readonly Job[], stoppedAt: number | null = null): Slot[] {
  const reached = Math.max(
    stoppedAt ?? -Infinity,
    ...jobs.map(({ run }) => (run === null ? -Infinity : parseInstant(run.started_at))),
  )
  return jobs.map((job) => ({
    ...job,
    passed: job.run === null && job.due !== null && parseInstant(job.due) < reached - ABOUT_TO_RUN_MS,
  }))
}

/** 끝까지 돌지 못한 실행. 건너뛴 것은 정해진 일이라 여기 들지 않는다. */
const BROKEN: readonly Schemas['JobRunStatus'][] = ['error', 'missed', 'interrupted']

/** 실패했거나 놓쳤거나 도중에 끊긴 실행만 행을 물들인다. */
export function runTone(run: Schemas['JobRunOut'] | null): Tone | undefined {
  return run !== null && BROKEN.includes(run.status) ? JOB_RUN_STATUS_TONE[run.status] : undefined
}

/**
 * 장중 판단은 5분마다, 개장 확인은 1분마다 도므로 하루 계획이 백 줄에 가깝다. 되풀이되는 작업은 마지막으로 돈 칸과
 * 다음 칸만 남긴다(한 번도 돌지 않았으면 마지막으로 지나간 칸). 끝까지 돌지 못한 칸과 계획 밖의 실행은 언제나 남긴다.
 */
export function keySlots(slots: readonly Slot[]): Slot[] {
  const last = new Map<string, Slot>()
  const next = new Map<string, Slot>()
  for (const slot of slots) {
    const { job_id: id } = slot
    if (slot.due === null) continue
    if (slot.run !== null) last.set(id, slot)
    else if (!slot.passed) next.set(id, next.get(id) ?? slot)
    else if ((last.get(id)?.run ?? null) === null) last.set(id, slot)
  }
  return slots.filter(
    (slot) =>
      slot.due === null ||
      runTone(slot.run) !== undefined ||
      last.get(slot.job_id) === slot ||
      next.get(slot.job_id) === slot,
  )
}

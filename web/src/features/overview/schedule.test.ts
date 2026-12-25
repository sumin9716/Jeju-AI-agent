import { expect, it } from 'vitest'
import type { Schemas } from '../../lib/schema.ts'
import { at, sampleJob, sampleJobs } from './fixtures.ts'
import { type JobLine, jobLines } from './schedule.ts'

/** 한 줄의 요점만 뽑아 견준다. */
const brief = ({ jobId, ran, planned, latest, next, troubles }: JobLine) => ({
  jobId,
  ran,
  slots: planned?.slots ?? null,
  latest: latest?.status ?? null,
  next,
  troubles,
})

it('slots_of_a_job_become_one_line', () => {
  const lines = jobLines(sampleJobs().items)
  expect(lines.map(brief)).toEqual([
    { jobId: 'pre_market', ran: 1, slots: 1, latest: 'ok', next: null, troubles: [] },
    {
      jobId: 'intraday_cycle',
      ran: 4,
      slots: 6,
      latest: 'ok',
      next: at('10:30'),
      troubles: [{ status: 'error', count: 1 }],
    },
    { jobId: 'close', ran: 0, slots: 1, latest: null, next: at('15:35'), troubles: [] },
  ])
  expect(lines[1]?.planned).toEqual({ first: at('09:50'), last: at('10:40'), slots: 6 })
})

it('trouble_in_the_latest_slot_is_its_status_not_a_count', () => {
  const cases: [Schemas['JobRunStatus'][], Schemas['JobRunStatus'], JobLine['troubles']][] = [
    [['ok', 'ok'], 'ok', []],
    [['ok', 'error'], 'error', []],
    [['error', 'error'], 'error', [{ status: 'error', count: 1 }]],
    [['missed', 'error', 'interrupted', 'missed', 'ok'], 'ok', [
      { status: 'error', count: 1 },
      { status: 'missed', count: 2 },
      { status: 'interrupted', count: 1 },
    ]],
    // 건너뜀은 정상적인 판단이다.
    [['skipped', 'ok'], 'ok', []],
  ]
  for (const [statuses, latest, troubles] of cases) {
    const [line] = jobLines(statuses.map((status, i) => sampleJob('intraday_cycle', `10:${i}0`, status)))
    expect(line && brief(line), statuses.join()).toMatchObject({ ran: statuses.length, latest, troubles })
  }
})

it('slots_before_the_last_recorded_run_are_not_upcoming', () => {
  // 10:19에 켠 트레이더: 앞의 칸에는 기록이 없지만 다시 돌지 않는다.
  const items = [
    sampleJob('plan_day', '00:05', 'ok', { trigger: 'boot', started_at: at('10:19') }),
    sampleJob('pre_market', '08:30', null),
    sampleJob('intraday_cycle', '10:10', null),
    sampleJob('intraday_cycle', '10:20', null),
  ]
  expect(jobLines(items).map(({ jobId, next }) => [jobId, next])).toEqual([
    ['plan_day', null],
    ['pre_market', null],
    ['intraday_cycle', at('10:20')],
  ])
  // 아직 아무것도 돌지 않았으면 모두 앞으로의 일이다.
  expect(jobLines(items.map((j) => ({ ...j, run: null }))).map((l) => l.next)).toEqual([
    at('00:05'),
    at('08:30'),
    at('10:10'),
  ])
})

it('runs_outside_the_plan_get_their_own_lines_at_the_end', () => {
  const extra = (kst: string) =>
    sampleJob('close', null, 'ok', { run_key: `close:manual:${kst}`, trigger: 'manual', started_at: at(kst) })
  const lines = jobLines([extra('10:21'), sampleJob('close', '15:35', null), extra('10:22')])
  expect(lines.map((l) => [l.planned?.first ?? null, l.latest?.started_at ?? null])).toEqual([
    [at('15:35'), null],
    [null, at('10:21')],
    [null, at('10:22')],
  ])
  expect(new Set(lines.map((l) => l.key)).size).toBe(3)
  expect(jobLines([])).toEqual([])
})

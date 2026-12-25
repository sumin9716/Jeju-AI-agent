import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { useLocation } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/schema.ts'
import { aCommandOut, aTickTrader } from '../../test/fixtures/entities.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { apiError, type ApiStub, type StubCall, type StubReply, stubApi } from '../../test/stubApi.ts'
import {
  aConfigItem,
  aDay,
  aDiff,
  aHeartbeat,
  aJobRun,
  BACKUPS,
  BROKER_CALLS,
  CALENDAR,
  CONFIG,
  DIFFS,
  FEES,
  JOB_RUNS,
  JOBS,
  RECONCILE_RUNS,
  STATUS,
  WIRE,
} from './fixtures.ts'
import { SystemPage } from './index.tsx'

const STATUS_GET = 'GET /api/system/status'
const BACKUPS_GET = 'GET /api/system/backups'
const JOBS_GET = 'GET /api/system/jobs'
const JOB_RUNS_GET = 'GET /api/system/job-runs'
const RUNS_GET = 'GET /api/system/reconcile/runs'
const DIFFS_GET = 'GET /api/system/reconcile/diffs'
const CALLS_GET = 'GET /api/system/broker-calls'
const WIRE_GET = 'GET /api/system/wire-assumptions'
const FEES_GET = 'GET /api/system/fee-schedule'
const CALENDAR_GET = 'GET /api/market/calendar'
const CONFIG_GET = 'GET /api/system/config'

const DEFAULTS: Record<string, StubReply> = {
  [STATUS_GET]: STATUS,
  [BACKUPS_GET]: BACKUPS,
  [JOBS_GET]: JOBS,
  [JOB_RUNS_GET]: JOB_RUNS,
  [RUNS_GET]: RECONCILE_RUNS,
  [DIFFS_GET]: ({ query }: StubCall) =>
    query.get('open_only') === 'true' ? { ...DIFFS, items: DIFFS.items.filter((d) => d.resolved_at === null) } : DIFFS,
  [CALLS_GET]: BROKER_CALLS,
  [WIRE_GET]: WIRE,
  [FEES_GET]: FEES,
  [CALENDAR_GET]: CALENDAR,
  [CONFIG_GET]: CONFIG,
}
/** 2026-12-23(수) 10:24 */
const NOW = '2026-12-23T01:24:00Z'
const EXPECT = { profile: 'sim-live' }

const Where = () => {
  const { pathname, search } = useLocation()
  return <output aria-label="주소">{pathname + search}</output>
}
const where = () => screen.getByLabelText('주소').textContent

function openPage(query = '', over: Record<string, StubReply> = {}) {
  const stub = stubApi({ ...DEFAULTS, ...over })
  const view = renderWithProviders(
    <>
      <SystemPage />
      <Where />
    </>,
    { route: `/system${query}` },
  )
  return { stub, ...view }
}

const card = (title: string) => within(screen.getByRole('region', { name: title }))
const table = (caption: string) => screen.findByRole('table', { name: caption })
/** 머리글을 뺀 행들의 칸 글자. */
const rowsOf = (el: HTMLElement) =>
  within(el)
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))
const headersOf = (el: HTMLElement) => within(el).getAllByRole('columnheader').map((h) => h.textContent.trim())
const valueOf = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling?.textContent
const chip = (scope: HTMLElement, text: string) => within(scope).getByText(text).closest('.chip')
const lastQuery = (stub: ApiStub, route: string) => Object.fromEntries(stub.callsTo(route).at(-1)?.query ?? [])
const dialog = () => screen.getByTestId('confirm-dialog')
const submit = () => screen.getByTestId('confirm-submit')
/** 답을 붙들어 둔다. `answer`를 부르면 그때까지 온 요청에 답한다. */
function held(body: unknown) {
  const waiting: (() => void)[] = []
  return {
    waiting,
    reply: () => new Promise((resolve) => waiting.push(() => resolve(body))),
    answer: () => act(async () => waiting.splice(0).forEach((resolve) => resolve())),
  }
}

/** 탭마다 그 탭에만 있는 카드 하나. */
const TABS = [
  ['status', '상태', '구성 요소'],
  ['jobs', '일정', '오늘의 일정'],
  ['reconcile', '대사', '대사 차이'],
  ['broker', '브로커', '브로커 호출'],
  ['calendar', '캘린더', '거래일 캘린더'],
  ['config', '구성', '트레이더'],
] as const

describe('탭', () => {
  it('tabs_in_url', async () => {
    const { user } = openPage()
    expect(screen.getByRole('tab', { selected: true })).toHaveTextContent('상태')
    expect(await screen.findByRole('region', { name: '구성 요소' })).toBeInTheDocument()
    for (const [id, label, title] of TABS.toReversed()) {
      await user.click(screen.getByTestId(`tab-${id}`))
      expect(where()).toBe(`/system?tab=${id}`)
      expect(screen.getByRole('tab', { selected: true })).toHaveTextContent(label)
      expect(await screen.findByRole('region', { name: title })).toBeInTheDocument()
    }
  })

  it.each(TABS)('tab_opens_from_url (%s)', async (id, label, title) => {
    openPage(`?tab=${id}`)
    expect(screen.getByRole('tab', { selected: true })).toHaveTextContent(label)
    expect(await screen.findByRole('region', { name: title })).toBeInTheDocument()
    const page = screen.getByTestId('page-system')
    expect(page).toContainElement(screen.getByRole('heading', { level: 1, name: '시스템' }))
    await screen.findAllByRole('table')
    // 절대 위치인 숨긴 글자가 페이지를 벗어나면 문서가 늘어나 셸이 화면 밖으로 밀린다.
    const hidden = [...page.querySelectorAll('.sr-only')]
    expect(hidden).not.toHaveLength(0)
    for (const el of hidden) expect(page).toContainElement(el.closest<HTMLElement>('.relative'))
  })

  it('unknown_tab_opens_the_first', async () => {
    openPage('?tab=nope')
    expect(screen.getByRole('tab', { selected: true })).toHaveTextContent('상태')
    expect(await screen.findByRole('region', { name: '구성 요소' })).toBeInTheDocument()
  })
})

describe('상태', () => {
  it('status_heartbeats_and_stream_stats', async () => {
    openPage()
    const beats = await table('구성 요소별 마지막 신호')
    expect(headersOf(beats)).toEqual(['구성 요소', '프로세스', '상태', '마지막 신호', '시작', '상세'])
    expect(rowsOf(beats).map((cells) => cells.slice(0, 5))).toEqual([
      ['트레이더', 'trader', '정상', '2초 전', '12-23 08:20:00'],
      ['브로커', 'trader', '정상', '2초 전', '12-23 08:20:00'],
      ['시세 스트림', 'trader', '저하지연', '41초 전', '12-23 08:20:00'],
      ['텔레그램', 'trader', '비활성', '2초 전', '12-23 08:20:00'],
      ['API', 'api', '정상', '2초 전', '12-23 08:20:00'],
    ])
    const [, trader, , stream] = within(beats).getAllByRole('row')
    expect(trader).not.toHaveClass('tone-warning')
    expect(stream).toHaveClass('tone-warning')
    expect(stream).toHaveTextContent('"state": "RECONNECTING"')

    expect(valueOf('프로필')).toBe('sim-live')
    expect(valueOf('환경')).toBe('시뮬레이터')
    expect(valueOf('모드')).toBe('주문 전송')
    expect(valueOf('트레이더')).toBe('정상2초 전')
    expect(valueOf('계좌')).toBe('****1234')
    expect(valueOf('시계')).toBe('배속 ×60')
    expect(valueOf('실제 시계')).toBe('12-23 11:31:00')
    // 다른 카드의 기준 시각과 같은 업무 시계다.
    expect(screen.getByRole('region', { name: '구성' })).toHaveTextContent('기준 09:10:03')
    expect(valueOf('빌드')).toBe('test')

    const meter = card('이벤트 스트림').getByRole('meter', { name: '대시보드 연결' })
    expect(meter).toHaveAttribute('aria-valuetext', '사용 3 / 한도 8개')
    expect(valueOf('보낸 이벤트')).toBe('5,120건')
    expect(valueOf('건너뛴 시세')).toBe('37건')
    expect(valueOf('느려서 끊은 연결')).toBe('1개')

    expect(screen.getByRole('region', { name: '브로커 호출 간격' })).toHaveTextContent('"interval_ms": 1375')
    expect(screen.getByRole('region', { name: 'LLM 차단기' })).toHaveTextContent('"streak": 0')
    expect(screen.getByRole('region', { name: '개장 확인' })).toHaveTextContent('"evidence": "tick"')
    expect(card('카나리').getByText('아직 기록이 없습니다')).toBeInTheDocument()
  })

  it('status_down_component_and_unknown_values', async () => {
    openPage('', {
      [STATUS_GET]: {
        ...STATUS,
        account_masked: null,
        trader: { status: 'down', age_s: null, detail: 'stale' },
        clock: { ...STATUS.clock, kind: 'system', speed: null },
        heartbeats: [
          aHeartbeat({ component: 'brand_new', status: 'down', age_s: 130 }),
          // 멀쩡하다고 적었어도 신호가 끊겼으면 믿지 않는다.
          aHeartbeat({ component: 'scheduler', status: 'ok', stale: true, age_s: 95 }),
        ],
      } satisfies Schemas['SystemStatusOut'],
    })
    const [, row, silent] = within(await table('구성 요소별 마지막 신호')).getAllByRole('row')
    expect(row).toHaveClass('tone-critical')
    expect(silent).toHaveClass('tone-warning')
    expect(silent).toHaveTextContent('정상지연')
    // 화면이 모르는 구성 요소도 숨기지 않는다.
    expect(row).toHaveTextContent('brand_new')
    expect(row).toHaveTextContent('2분 전')
    expect(valueOf('계좌')).toBe('—')
    expect(valueOf('트레이더')).toBe('중단stale')
    expect(valueOf('시계')).toBe('실시간')
    // 두 시계가 같으면 하나만 보인다.
    expect(screen.queryByText('실제 시계')).toBeNull()
  })

  it('real_clock_times_are_marked_while_the_clock_runs_apart', async () => {
    const { unmount } = openPage()
    const beats = await table('구성 요소별 마지막 신호')
    // 첫 틱 전에는 모른다.
    expect(headersOf(beats)).toContain('시작')
    setServerNow(NOW, { clock_kind: 'scaled', clock_speed: '60' })
    expect(headersOf(beats)).toContain('시작 실제 시계')
    setServerNow(NOW, { clock_kind: 'system', clock_speed: null })
    expect(headersOf(beats)).toContain('시작')
    unmount()

    openPage('?tab=config')
    const trader = await screen.findByRole('region', { name: '트레이더' })
    expect(trader).not.toHaveTextContent('실제 시계')
    setServerNow(NOW, { clock_kind: 'virtual', clock_speed: null })
    expect(trader).toHaveTextContent('기록 12-23 08:20:05 실제 시계')
  })

  it('notify_test_and_backup_post', async () => {
    const added = { ...BACKUPS.items[0], id: 32, rel_path: 'backups/new.sqlite3' }
    const { stub, user } = openPage('', {
      'POST /api/system/notify-test': aCommandOut({ type: 'notify.test', result: { notification_id: 57 } }),
      'POST /api/system/backups/run': () => {
        stub.set(BACKUPS_GET, { ...BACKUPS, items: [added, ...BACKUPS.items] })
        return aCommandOut({ type: 'backup.run', result: { artifact_id: 32 } })
      },
    })
    await user.click(await screen.findByRole('button', { name: '알림 시험 전송' }))
    await waitFor(() => expect(stub.callsTo('POST /api/system/notify-test')).toHaveLength(1))
    const [notify] = stub.callsTo('POST /api/system/notify-test')
    expect(notify?.body).toEqual({ expect: EXPECT })
    expect(notify?.headers.get('X-CSRF-Token')).toBe('csrf-test')
    expect(notify?.headers.get('Idempotency-Key')).toMatch(/\S{8,}/)

    await user.click(await screen.findByRole('button', { name: '백업 실행' }))
    await waitFor(() => expect(stub.callsTo('POST /api/system/backups/run')).toHaveLength(1))
    expect(stub.callsTo('POST /api/system/backups/run')[0]?.body).toEqual({ expect: EXPECT })
    // 끝나면 새 백업이 저절로 보인다.
    expect(await screen.findByText('backups/new.sqlite3')).toBeInTheDocument()
  })

  it('backups_have_no_download', async () => {
    // 서버가 실수로 내려받을 수 있다고 해도 이 화면에는 길이 없다.
    openPage('', {
      [BACKUPS_GET]: {
        ...BACKUPS,
        items: [
          { ...BACKUPS.items[0], downloadable: true },
          { ...BACKUPS.items[1], deleted_at: '2026-12-23T00:00:00Z' },
        ],
      } satisfies Schemas['BackupList'],
    })
    const list = await table('백업 목록')
    expect(rowsOf(list)).toEqual([
      ['12-22 20:00:00', '원장 백업', 'backups/ledger-20261222T200000Z.sqlite3', '46.0 MB', 'a3f1c2000000…복사'],
      ['12-22 20:00:04', '체크포인트 백업', 'backups/checkpoints-20261222T200000Z.sqlite3삭제됨', '9.0 MB', 'b7d209000000…복사'],
    ])
    expect(within(list).queryAllByRole('link')).toEqual([])
    expect(screen.queryByRole('button', { name: /내려받기/ })).toBeNull()
    expect(card('백업').getByText(/화면에서 내려받을 수 없습니다/)).toBeInTheDocument()
  })
})

describe('일정', () => {
  const rowOf = async (name: RegExp) => within(await table('오늘의 작업 일정')).getByRole('row', { name })

  it('schedule_rows_show_state_and_reason', async () => {
    openPage('?tab=jobs')
    const list = await table('오늘의 작업 일정')
    expect(headersOf(list)).toEqual(['예정', '작업', '상태', '계기', '걸린 시간', '사유', '명령'])
    expect(rowsOf(list).map((cells) => cells.slice(0, 6))).toEqual([
      ['06:00', '일정 수립 plan_day', '완료', '예약', '120ms', ''],
      ['07:50', '아침 알림 morning_notice', '오류', '예약', '30.0초', 'timeout 알림 채널이 응답하지 않았습니다'],
      ['08:30', '장 전 점검 pre_market', '완료', '예약', '42.1초', ''],
      ['09:02', '개장 확인 market_open_check', '건너뜀', '예약', '—', 'open_already_confirmed'],
      ['16:00', '일일 리포트 eod_report', '예정', '—', '—', ''],
    ])
    expect(await rowOf(/아침 알림/)).toHaveClass('tone-serious')
    expect(await rowOf(/개장 확인/)).not.toHaveClass('tone-serious')
  })

  it('manual_run_only_if_allowed', async () => {
    openPage('?tab=jobs')
    const list = within(await table('오늘의 작업 일정'))
    expect(list.getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual([
      '일정 수립(06:00) 수동 실행',
      '장 전 점검(08:30) 수동 실행',
      '일일 리포트(16:00) 수동 실행',
    ])
    expect(within(list.getByRole('row', { name: /아침 알림/ })).queryByRole('button')).toBeNull()
  })

  it('run_job_posts_job_id', async () => {
    const { stub, user } = openPage('?tab=jobs', {
      'POST /api/system/jobs/{job_id}/run': aCommandOut({
        type: 'scheduler.run_job',
        result: { run_key: 'job:eod_report:2026-12-23:cmd7', status: 'ok' },
      }),
    })
    await user.click(await screen.findByRole('button', { name: '일일 리포트(16:00) 수동 실행' }))
    const posts = () => stub.calls.filter((c) => c.method === 'POST')
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(posts()[0]?.path).toBe('/api/system/jobs/eod_report/run')
    expect(posts()[0]?.body).toEqual({ expect: EXPECT })
    await waitFor(() => expect(stub.callsTo(JOBS_GET)).toHaveLength(2))
  })

  it('compact_schedule_keeps_what_matters', async () => {
    const cycle = (hhmm: string, run: Partial<Schemas['JobRunOut']> | null): Schemas['JobOut'] => {
      const run_key = `job:intraday_cycle:2026-12-23:${hhmm.replace(':', '')}`
      return {
        job_id: 'intraday_cycle',
        due: `2026-12-23T${hhmm}:00+09:00`,
        run_key,
        manual_allowed: false,
        run: run && aJobRun({ job_id: 'intraday_cycle', run_key, ...run }),
      }
    }
    const planned = JOBS.items[2]
    const manual = aJobRun({ run_key: 'job:pre_market:2026-12-23:cmd12', trigger: 'manual' })
    const items = [
      planned,
      cycle('09:10', {}),
      cycle('09:15', { status: 'missed' }),
      cycle('09:20', { status: 'error', error_type: 'timeout' }),
      cycle('09:25', { status: 'skipped', skip_reason: 'safe_mode' }),
      cycle('09:30', { status: 'interrupted', finished_at: null, duration_ms: null }),
      cycle('09:35', {}),
      cycle('09:40', null),
      cycle('09:45', null),
      { ...planned, due: null, run_key: manual.run_key, run: manual },
    ] satisfies Schemas['JobOut'][]
    const { user } = openPage('?tab=jobs', { [JOBS_GET]: { ...JOBS, items } })
    const list = await table('오늘의 작업 일정')
    const shown = () => rowsOf(list).map((cells) => `${cells[0]} ${cells[2]}`)
    // 계획 밖의 수동 실행이 계획된 08:30을 밀어내지 않는다.
    expect(shown()).toEqual([
      '08:30 완료',
      '09:15 놓침',
      '09:20 오류',
      '09:30 중단됨',
      '09:35 완료',
      '09:40 예정',
      '계획 외 완료',
    ])
    expect(within(list).getByRole('row', { name: /중단됨/ })).toHaveClass('tone-warning')
    expect(screen.getByText(/마지막으로 돈 것, 다음 것, 실패한 것만/)).toBeInTheDocument()

    await user.click(screen.getByRole('checkbox', { name: '반복 작업 모두 보기' }))
    expect(shown()).toHaveLength(items.length)
    expect(where()).toBe('/system?tab=jobs&slots=all')
    expect(screen.queryByText(/실패한 것만/)).toBeNull()
  })

  it('slots_passed_without_a_record_are_not_planned', async () => {
    // 트레이더가 10:00에 떴다. 그 전의 칸에는 `missed`도 남지 않는다.
    const blank = (job_id: Schemas['JobId'], hhmm: string): Schemas['JobOut'] => ({
      job_id,
      due: `2026-12-23T${hhmm}:00+09:00`,
      run_key: `job:${job_id}:2026-12-23:${hhmm.replace(':', '')}`,
      manual_allowed: false,
      run: null,
    })
    const boot = aJobRun({
      run_key: 'job:plan_day:2026-12-23:boot-1',
      job_id: 'plan_day',
      trigger: 'boot',
      started_at: '2026-12-23T10:00:30+09:00',
    })
    const cycle = aJobRun({ job_id: 'intraday_cycle', started_at: '2026-12-23T09:45:01+09:00' })
    const items = [
      ...['09:01', '09:02', '09:03'].map((hhmm) => blank('market_open_check', hhmm)),
      { ...blank('intraday_cycle', '09:45'), run: cycle },
      ...['09:50', '09:55', '10:00', '10:05'].map((hhmm) => blank('intraday_cycle', hhmm)),
      blank('close', '15:35'),
      { ...blank('plan_day', '06:00'), due: null, run_key: boot.run_key, run: boot },
    ]
    const { user } = openPage('?tab=jobs', { [JOBS_GET]: { ...JOBS, items } })
    const list = await table('오늘의 작업 일정')
    const shown = () => rowsOf(list).map((cells) => `${cells[0]} ${cells[2]}`)
    // 한 번도 돌지 못한 작업은 마지막으로 지나간 칸이, 돈 적이 있으면 그 실행이 남는다.
    // 10:00은 곧 돌 수 있으므로 아직 지나간 칸이 아니다.
    expect(shown()).toEqual(['09:03 기록 없음', '09:45 완료', '10:00 예정', '15:35 예정', '계획 외 완료'])
    await user.click(screen.getByRole('checkbox', { name: '반복 작업 모두 보기' }))
    expect(shown().slice(3, 8)).toEqual(['09:45 완료', '09:50 기록 없음', '09:55 기록 없음', '10:00 예정', '10:05 예정'])
  })

  it('slots_behind_a_stopped_trader_are_not_planned', async () => {
    // 10:00을 끝으로 트레이더가 멈췄다. 새로 시작하는 실행이 없으므로 응답만 봐서는 시간이 흐른 줄 모른다.
    const items = ['10:00', '10:05', '10:10', '14:00', '14:05'].map((hhmm) => ({
      job_id: 'intraday_cycle',
      due: `2026-12-23T${hhmm}:00+09:00`,
      run_key: `job:intraday_cycle:2026-12-23:${hhmm.replace(':', '')}`,
      manual_allowed: false,
      run: hhmm === '10:00' ? aJobRun({ job_id: 'intraday_cycle', started_at: '2026-12-23T10:00:01+09:00' }) : null,
    })) satisfies Schemas['JobOut'][]
    const { user } = openPage('?tab=jobs', { [JOBS_GET]: { ...JOBS, items } })
    const list = await table('오늘의 작업 일정')
    const shown = () => rowsOf(list).map((cells) => `${cells[0]} ${cells[2]}`)
    // 살아 있으면 목록이 시계보다 늦을 뿐이다. 방금 돈 칸을 `기록 없음`이라고 하지 않는다.
    setServerNow('2026-12-23T05:03:40Z', { trader: aTickTrader({ status: 'degraded' }) })
    expect(shown()).toEqual(['10:00 완료', '10:05 예정'])
    for (const status of ['down', 'starting'] as const) {
      setServerNow('2026-12-23T05:03:40Z', { trader: aTickTrader({ status, age_s: 14_600 }) })
      expect(shown(), status).toEqual(['10:00 완료', '14:05 예정'])
    }
    await user.click(screen.getByRole('checkbox', { name: '반복 작업 모두 보기' }))
    expect(shown()).toEqual(['10:00 완료', '10:05 기록 없음', '10:10 기록 없음', '14:00 기록 없음', '14:05 예정'])
  })

  it('schedule_without_plan_warns', async () => {
    openPage('?tab=jobs', {
      [JOBS_GET]: { trade_date: '2026-12-23', plan_published: false, items: [] } satisfies Schemas['JobsOut'],
    })
    expect(await screen.findByText('오늘의 일정 계획이 아직 없습니다')).toBeInTheDocument()
    expect(screen.getByText('아직 실행한 작업이 없습니다')).toBeInTheDocument()
  })

  it('history_reads_the_chosen_date', async () => {
    const { stub, user } = openPage('?tab=jobs')
    const history = await table('작업 실행 이력')
    expect(rowsOf(history).map((cells) => cells.slice(1, 4))).toEqual([
      ['개장 확인 market_open_check', '건너뜀', '예약'],
      ['장 전 점검 pre_market', '완료', '예약'],
      ['아침 알림 morning_notice', '오류', '예약'],
      ['일정 수립 plan_day', '완료', '예약'],
    ])
    expect(within(history).getByRole('row', { name: /장 전 점검/ })).toHaveTextContent('"candidates": 24')
    // 첫 틱 전에는 서버가 오늘로 정한다.
    expect(lastQuery(stub, JOB_RUNS_GET)).not.toHaveProperty('trade_date')
    setServerNow(NOW)
    await waitFor(() => expect(lastQuery(stub, JOB_RUNS_GET)).toMatchObject({ trade_date: '2026-12-23' }))

    stub.set(JOB_RUNS_GET, { items: [], next_cursor: null })
    const field = screen.getByLabelText('거래일')
    expect(field).toHaveValue('2026-12-23')
    fireEvent.change(field, { target: { value: '2026-12-21' } })
    expect(await screen.findByText('이 날에 실행한 작업이 없습니다')).toBeInTheDocument()
    expect(lastQuery(stub, JOB_RUNS_GET)).toMatchObject({ trade_date: '2026-12-21' })
    expect(where()).toBe('/system?tab=jobs&run_date=2026-12-21')
    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(where()).toBe('/system?tab=jobs')
  })

  it.each(['2026-02-30', '2026-99-99', 'soon'])('history_ignores_a_date_that_does_not_exist (%s)', async (date) => {
    const { stub } = openPage(`?tab=jobs&run_date=${date}`)
    setServerNow(NOW)
    await table('작업 실행 이력')
    await waitFor(() => expect(lastQuery(stub, JOB_RUNS_GET)).toMatchObject({ trade_date: '2026-12-23' }))
    expect(stub.callsTo(JOB_RUNS_GET).map((c) => c.query.get('trade_date'))).not.toContain(date)
    expect(screen.getByLabelText('거래일')).toHaveValue('2026-12-23')
  })

  it('long_history_says_it_is_cut', async () => {
    openPage('?tab=jobs', { [JOB_RUNS_GET]: { ...JOB_RUNS, next_cursor: 'c2' } })
    expect(await screen.findByText('실행이 많아 최근 4건만 보입니다.')).toBeInTheDocument()
  })
})

describe('대사', () => {
  it('reconcile_runs_table', async () => {
    openPage('?tab=reconcile')
    const runs = await table('대사 실행 기록')
    expect(rowsOf(runs)).toEqual([
      ['12-23 09:10:00', '주문', '이벤트', '진행 중', '1회', '0건', ''],
      ['12-23 09:10:00', '전체', '정기', '차단 차이', '4회', '1건', ''],
      ['12-23 09:10:00', '잔고', '수동', '실패', '4회', '0건', '브로커 응답 시간 초과'],
      ['12-23 09:10:00', '전체', '정기', '일치', '4회', '0건', ''],
    ])
    expect(chip(runs, '차단 차이')).toHaveClass('tone-critical')
  })

  it('reconcile_run_posts_scope', async () => {
    const { stub, user } = openPage('?tab=reconcile', {
      'POST /api/system/reconcile/run': aCommandOut({ type: 'reconcile.run', result: { outcome: 'CLEAN', diffs: 0 } }),
    })
    const posts = () => stub.callsTo('POST /api/system/reconcile/run').map((c) => c.body)
    await user.click(screen.getByRole('button', { name: '대사 실행' }))
    await waitFor(() => expect(posts()).toEqual([{ scope: 'FULL', expect: EXPECT }]))
    // 마감 대사는 고를 수 없다.
    expect(screen.getAllByRole('radio').map((r) => r.closest('label')?.textContent)).toEqual(['주문', '잔고', '전체'])
    await user.click(screen.getByRole('radio', { name: '잔고' }))
    await waitFor(() => expect(screen.getByRole('button', { name: '대사 실행' })).toBeEnabled())
    await user.click(screen.getByRole('button', { name: '대사 실행' }))
    await waitFor(() => expect(posts()[1]).toEqual({ scope: 'POSITIONS', expect: EXPECT }))
  })

  it('diffs_open_only_toggle', async () => {
    const { stub, user } = openPage('?tab=reconcile')
    const list = await table('원장과 브로커의 차이')
    expect(lastQuery(stub, DIFFS_GET)).toMatchObject({ open_only: 'true' })
    const [open] = rowsOf(list)
    expect(rowsOf(list)).toHaveLength(1)
    expect(open?.slice(0, 5)).toEqual(['잔고 불일치차단', '가나전자005930', '종목 차단', '2회', '12-23 09:10:03미해소'])
    // 견줘 볼 두 값이 나란히 펼쳐져 있다.
    expect(open?.slice(5, 7).map((json) => JSON.parse(json ?? ''))).toEqual([{ qty: 10 }, { qty: 7 }])
    expect(within(list).getAllByRole('row')[1]).toHaveClass('tone-critical')

    const toggle = screen.getByRole('checkbox', { name: '미해소만' })
    expect(toggle).toBeChecked()
    await user.click(toggle)
    await waitFor(() => expect(rowsOf(list)).toHaveLength(2))
    expect(where()).toBe('/system?tab=reconcile&open=0')
    expect(lastQuery(stub, DIFFS_GET)).toMatchObject({ open_only: 'false' })
    const resolved = within(list).getByRole('row', { name: /체결 누락/ })
    expect(resolved).toHaveTextContent('12-23 09:05:01')
    expect(within(resolved).queryByRole('button', { name: /해소/ })).toBeNull()
    expect(within(resolved).getByRole('link', { name: '주문 17' })).toHaveAttribute('href', '/orders?order=17')

    await user.click(toggle)
    expect(where()).toBe('/system?tab=reconcile')
  })

  it('diffs_start_from_the_first_page_when_toggled', async () => {
    const { stub, user } = openPage('?tab=reconcile', {
      [DIFFS_GET]: ({ query }: StubCall) => ({ ...DIFFS, next_cursor: query.has('cursor') ? null : 'd2' }),
    })
    await table('원장과 브로커의 차이')
    await user.click(card('대사 차이').getByTestId('pager-next'))
    await waitFor(() => expect(lastQuery(stub, DIFFS_GET)).toMatchObject({ open_only: 'true', cursor: 'd2' }))
    await user.click(screen.getByRole('checkbox', { name: '미해소만' }))
    await waitFor(() => expect(lastQuery(stub, DIFFS_GET)).toMatchObject({ open_only: 'false' }))
    expect(lastQuery(stub, DIFFS_GET)).not.toHaveProperty('cursor')
  })

  it('resolve_diff_confirms_then_posts', async () => {
    const RESOLVE = 'POST /api/system/reconcile/diffs/{diff_id}/resolve'
    const { stub, user } = openPage('?tab=reconcile', {
      [RESOLVE]: () => {
        stub.set(DIFFS_GET, { items: [], next_cursor: null })
        return aCommandOut({ type: 'reconcile.resolve_diff', result: { resolved: true } })
      },
    })
    await user.click(await screen.findByRole('button', { name: '가나전자 잔고 불일치 해소' }))
    expect(dialog()).toHaveTextContent('대사 차이 해소: 가나전자 잔고 불일치')
    expect(dialog()).toHaveTextContent('브로커 값 채택: 차이를 닫고 종목 차단을 풉니다')
    expect(dialog()).toHaveTextContent('차단 유지: 차이만 닫고 종목은 계속 막아 둡니다. 나중에 리스크 화면에서 풉니다')
    // 어느 쪽인지 고르기 전에는 보낼 수 없다.
    expect(submit()).toBeDisabled()
    await user.click(screen.getByRole('radio', { name: '브로커 값 채택' }))
    await user.type(screen.getByLabelText('메모(선택)'), ' HTS에서 직접 팔았음 ')
    expect(stub.callsTo(RESOLVE)).toEqual([])
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(RESOLVE)).toHaveLength(1))
    const [call] = stub.callsTo(RESOLVE)
    expect(call?.path).toBe('/api/system/reconcile/diffs/9/resolve')
    expect(call?.body).toEqual({ action: 'accept_broker', note: 'HTS에서 직접 팔았음', expect: EXPECT })
    expect(await screen.findByTestId('command-result')).toHaveTextContent('해소됨')
    expect(await screen.findByText('해소할 차이가 없습니다')).toBeInTheDocument()
  })

  it('resolve_diff_keep_block_without_note', async () => {
    const RESOLVE = 'POST /api/system/reconcile/diffs/{diff_id}/resolve'
    const nameless = aDiff({ id: 12, code: 'FOREIGN_ORDER', symbol: '000660', name: null, ledger_json: null })
    const { stub, user } = openPage('?tab=reconcile', {
      [DIFFS_GET]: { items: [nameless], next_cursor: null },
      [RESOLVE]: aCommandOut({ type: 'reconcile.resolve_diff', result: { resolved: true } }),
    })
    await user.click(await screen.findByRole('button', { name: '000660 외부 주문 해소' }))
    await user.click(screen.getByRole('radio', { name: '차단 유지' }))
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(RESOLVE)).toHaveLength(1))
    expect(stub.callsTo(RESOLVE)[0]?.body).toEqual({ action: 'keep_block', expect: EXPECT })
  })

  it.each([
    ['blocked', { action: 'blocked' }, true],
    ['halted', { action: 'halted' }, true],
    // 입양한 보유분은 원장을 맞췄어도 신규 진입이 막혀 있다.
    ['adopted', { code: 'UNEXPECTED_POSITION', action: 'healed', severity: 'warning' }, true],
    ['unconfirmed', { action: null, severity: 'info' }, false],
    ['order mismatch', { code: 'ORDER_MISMATCH', action: 'recorded', severity: 'warning' }, false],
    ['finished foreign order', { code: 'FOREIGN_ORDER', action: 'recorded', severity: 'warning' }, false],
    ['no symbol', { code: 'ORDER_MISMATCH', symbol: null, name: null }, false],
  ] as const)('resolve_diff_never_promises_a_block_that_is_not_there (%s)', async (_, over, blocked) => {
    const { user } = openPage('?tab=reconcile', { [DIFFS_GET]: { items: [aDiff(over)], next_cursor: null } })
    await user.click(await screen.findByRole('button', { name: /해소$/ }))
    const said = [/종목 차단을 풉니다/, /종목은 계속 막아 둡니다/].map((text) => within(dialog()).queryByText(text) !== null)
    expect(said).toEqual([blocked, blocked])
    const nothing = within(dialog()).queryByText(/이 차이로 막은 종목이 없으므로 새로 막지도 않습니다/)
    expect(nothing !== null).toBe(!blocked)
  })

  it('resolve_diff_asks_again_when_the_diff_starts_to_block', async () => {
    const waiting = aDiff({ severity: 'info', action: null, confirmed: 1 })
    const { stub, user, queryClient } = openPage('?tab=reconcile', {
      [DIFFS_GET]: { items: [waiting], next_cursor: null },
    })
    await user.click(await screen.findByRole('button', { name: '가나전자 잔고 불일치 해소' }))
    await user.click(screen.getByRole('radio', { name: '차단 유지' }))
    await user.type(screen.getByLabelText('메모(선택)'), '확인 중')
    // 대사가 한 번 더 돌아 불일치를 확인하고 종목을 막았다.
    stub.set(DIFFS_GET, { items: [aDiff({ id: waiting.id })], next_cursor: null })
    await act(() => queryClient.refetchQueries({ queryKey: ['system'] }))
    expect(await screen.findByText('그 사이 내용이 바뀌었습니다. 다시 확인하세요')).toBeInTheDocument()
    expect(dialog()).toHaveTextContent('종목은 계속 막아 둡니다')
    expect(screen.getByRole('radio', { name: '차단 유지' })).toBeChecked()
    expect(screen.getByLabelText('메모(선택)')).toHaveValue('확인 중')
  })

  it('paging_keeps_each_list_apart', async () => {
    const second = held({ ...RECONCILE_RUNS, next_cursor: null })
    const { stub, user } = openPage('?tab=reconcile', {
      [RUNS_GET]: ({ query }: StubCall) =>
        query.has('cursor') ? second.reply() : { ...RECONCILE_RUNS, next_cursor: 'c2' },
    })
    await table('대사 실행 기록')
    await user.click(card('대사 기록').getByTestId('pager-next'))
    await waitFor(() => expect(lastQuery(stub, RUNS_GET)).toMatchObject({ cursor: 'c2' }))
    // 앞 쪽이 흐리게 남은 동안 그 쪽의 커서로 한 번 더 넘기지 않는다.
    expect(card('대사 기록').getByTestId('pager-next')).toBeDisabled()
    await second.answer()
    expect(await card('대사 기록').findByText('2쪽')).toBeInTheDocument()
    await waitFor(() => expect(card('대사 기록').getByTestId('pager-next')).toBeDisabled())
    // 한 쪽뿐인 차이 목록에는 쪽 넘기기가 없고, 커서도 섞이지 않는다.
    expect(card('대사 차이').queryByTestId('pager-next')).toBeNull()
    expect(lastQuery(stub, DIFFS_GET)).not.toHaveProperty('cursor')
  })
})

describe('브로커', () => {
  it('broker_calls_table', async () => {
    openPage('?tab=broker')
    const calls = await table('브로커 호출 기록')
    expect(headersOf(calls)).toEqual(
      ['시각', 'API', '차선', '전달', 'HTTP', '응답 코드', '오류', '시도', '걸린 시간', '주문'],
    )
    expect(rowsOf(calls)).toEqual([
      ['12-23 09:10:00', 'sim-order-cancel', 'order', '모호', '—', '—', 'transport', '1회', '5.0초', '17'],
      ['12-23 09:10:00', 'sim-holdings', 'account', '응답 받음', '429', 'SIM-LIMIT', 'rate_limited', '1회', '41ms', ''],
      ['12-23 09:10:00', 'sim-order-buy', 'order', '응답 받음', '200', 'SIM-OK', '', '1회', '84ms', '17'],
    ])
    expect(chip(calls, '모호')).toHaveClass('tone-warning')
    expect(within(calls).getAllByRole('link')[0]).toHaveAttribute('href', '/orders?order=17')
  })

  it('broker_call_filters', async () => {
    const { stub, user } = openPage('?tab=broker', {
      [CALLS_GET]: ({ query }: StubCall) => ({ ...BROKER_CALLS, next_cursor: query.has('cursor') ? null : 'c2' }),
    })
    await table('브로커 호출 기록')
    expect(lastQuery(stub, CALLS_GET)).toEqual({ errors_only: 'false', limit: '50' })
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(lastQuery(stub, CALLS_GET)).toMatchObject({ cursor: 'c2' }))

    // 조건이 바뀌면 첫 쪽부터 다시 본다. 글자마다 조회하지 않는다.
    const before = stub.callsTo(CALLS_GET).length
    await user.type(screen.getByLabelText('API'), 'sim-holdings{Enter}')
    await waitFor(() =>
      expect(lastQuery(stub, CALLS_GET)).toEqual({ errors_only: 'false', api_id: 'sim-holdings', limit: '50' }),
    )
    expect(stub.callsTo(CALLS_GET)).toHaveLength(before + 1)

    await user.type(screen.getByLabelText('주문 번호'), '17{Enter}')
    await user.click(screen.getByRole('checkbox', { name: '오류만' }))
    await waitFor(() =>
      expect(lastQuery(stub, CALLS_GET)).toEqual({
        errors_only: 'true',
        api_id: 'sim-holdings',
        order_id: '17',
        limit: '50',
      }),
    )
    expect(where()).toBe('/system?tab=broker&api_id=sim-holdings&order_id=17&errors=1')

    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(where()).toBe('/system?tab=broker')
    expect(screen.getByLabelText('API')).toHaveValue('')
    expect(screen.getByRole('checkbox', { name: '오류만' })).not.toBeChecked()
  })

  it('broker_order_filter_refuses_words', async () => {
    const { stub, user } = openPage('?tab=broker')
    await table('브로커 호출 기록')
    const field = screen.getByLabelText('주문 번호')
    await user.type(field, 'abc{Enter}')
    expect(field).toBeInvalid()
    expect(screen.getByText('주문 번호는 숫자입니다')).toBeInTheDocument()
    expect(where()).toBe('/system?tab=broker')
    expect(stub.callsTo(CALLS_GET)).toHaveLength(1)
    await user.clear(field)
    expect(field).toBeValid()

    // 거절당한 글자는 주소에 없지만 초기화하면 함께 지워진다.
    await user.click(screen.getByRole('checkbox', { name: '오류만' }))
    await user.type(field, 'abc{Enter}')
    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(screen.getByLabelText('주문 번호')).toHaveValue('')
    expect(screen.queryByText('주문 번호는 숫자입니다')).toBeNull()
  })

  it.each([
    ['API', 'sim'],
    ['주문 번호', '17'],
  ])('reset_clears_text_not_yet_applied (%s)', async (label, text) => {
    const { user } = openPage('?tab=broker&errors=1')
    await table('브로커 호출 기록')
    const field = screen.getByLabelText(label)
    await user.type(field, text)
    // 화면을 두드리면 칸을 떠나며 적용한 값과 초기화가 한 번에 그려진다.
    act(() => {
      fireEvent.blur(field)
      fireEvent.click(screen.getByRole('button', { name: '필터 초기화' }))
    })
    expect(where()).toBe('/system?tab=broker')
    expect(screen.getByLabelText(label)).toHaveValue('')
  })

  it('wire_switch_suggestion_warning', async () => {
    openPage('?tab=broker')
    const switches = await table('와이어 스위치')
    expect(rowsOf(switches)).toEqual([
      // 다른 값을 권한 것이 맨 위에 온다.
      [
        'WS_FILL_QTY_SOURCE unit|cumulative체결 통보의 어느 수량을 믿는가',
        'cumulative',
        '환경 변수',
        'unit탐침 제안값과 다름',
      ],
      ['PRICE_ABS bool시세의 가격에서 부호를 뗀다', 'true', '기본값', 'true'],
      ['WS_MAX_SYMBOLS int한 연결에 등록할 수 있는 실시간 종목 수', '100', '—', '—'],
    ])
    const [, first, second] = within(switches).getAllByRole('row')
    expect(first).toHaveClass('tone-warning')
    expect(second).not.toHaveClass('tone-warning')
  })

  it('conformance_null_is_skipped', async () => {
    openPage('?tab=broker')
    const findings = await table('적합성 탐침 결과')
    expect(rowsOf(findings)).toEqual([
      ['P01', '통과', '토큰 발급 정상', ''],
      ['P07', '실패', '체결 통보의 수량이 이번 체결분입니다', 'WS_FILL_QTY_SOURCE = unit'],
      ['P11', '건너뜀', '장이 닫혀 있어 확인하지 않았습니다', ''],
    ])
    expect(chip(findings, '건너뜀')).toHaveClass('tone-neutral')
    for (const summary of ['통과 1', '실패 1', '건너뜀 1']) {
      expect(card('적합성 탐침').getByText(summary)).toBeInTheDocument()
    }
    // 며칠 전 결과가 오늘 것으로 읽히지 않는다.
    expect(screen.getByRole('region', { name: '적합성 탐침' })).toHaveTextContent('시뮬레이터 · 12-23 07:01:10')
  })

  it('conformance_never_run', async () => {
    openPage('?tab=broker', { [WIRE_GET]: { ...WIRE, conformance: { env: 'mock', run: null, findings: [] } } })
    expect(await screen.findByText('모의투자에서 아직 탐침을 돌리지 않았습니다')).toBeInTheDocument()
    expect(screen.getByRole('table', { name: '와이어 스위치' })).toBeInTheDocument()
  })

  it('fee_rate_pct_and_confidence_warning', async () => {
    openPage('?tab=broker')
    const fees = await table('수수료')
    expect(rowsOf(fees)).toEqual([
      ['주식', '매수·매도', '0.350%', '10원 단위 floor', '0원', '2026-01-01 ~ ', '내장값', '미검증 기억값'],
      ['ETF', '매도', '0.00036396%', '1원 단위 floor', '0원', '2026-01-01 ~ ', '보정값', '실측'],
    ])
    expect(chip(fees, '미검증 기억값')).toHaveClass('tone-warning')
    expect(chip(fees, '실측')).toHaveClass('tone-good')
    const taxes = await table('세금')
    expect(rowsOf(taxes).map((cells) => [cells[1], cells[2], cells[4], cells[6]])).toEqual([
      ['코스피', '0.200%', '2026-01-01 ~ 2026-12-31', '검증됨'],
      ['코스닥', '0.180%', '2025-01-01 ~ 2025-12-31', '기한 지남'],
    ])
    expect(chip(taxes, '검증됨')).toHaveClass('tone-good')
    expect(chip(taxes, '기한 지남')).toHaveClass('tone-warning')
  })
})

describe('캘린더', () => {
  const datesOf = (el: HTMLElement) => rowsOf(el).map((cells) => cells[0]?.slice(0, 10))

  it('calendar_special_days_toggle', async () => {
    const { stub, user } = openPage('?tab=calendar')
    setServerNow(NOW)
    const days = await table('2026년 거래일')
    expect(lastQuery(stub, CALENDAR_GET)).toEqual({ year: '2026' })
    const toggle = screen.getByRole('checkbox', { name: '특이일만' })
    expect(toggle).toBeChecked()
    expect(rowsOf(days).map((cells) => cells.slice(0, 5))).toEqual([
      ['2026-01-01 (목)', '휴장', '공휴일', '—', '신정'],
      ['2026-01-02 (금)', '개장', '지연 개장', '10:00 ~ 15:30', '새해 첫 거래일'],
      ['2026-12-25 (금)', '휴장', '공휴일', '—', '성탄절'],
      ['2026-12-31 (목)', '휴장', '연말 휴장', '—', '연말 휴장'],
    ])
    await user.click(toggle)
    expect(datesOf(days)).toEqual(CALENDAR.items.map((day) => day.date))
    expect(where()).toBe('/system?tab=calendar&special=0')
    expect(within(days).getByRole('row', { name: /2026-12-23/ })).toHaveTextContent('오늘')
    expect(card('거래일 캘린더').getByText('출처: 한국거래소 공지')).toBeInTheDocument()
    expect(card('거래일 캘린더').getByText('확인한 날: 2025-12-18 (목)')).toBeInTheDocument()
  })

  it('calendar_year_choice', async () => {
    const next = {
      ...CALENDAR,
      year: 2027,
      status: CALENDAR.years[1],
      items: [aDay('2027-01-01', { is_open: false, kind: 'holiday', open_time: null, close_time: null })],
    } satisfies Schemas['CalendarOut']
    const { stub, user } = openPage('?tab=calendar', {
      [CALENDAR_GET]: ({ query }: StubCall) => (query.get('year') === '2027' ? next : CALENDAR),
    })
    setServerNow(NOW)
    await table('2026년 거래일')
    const select = screen.getByRole('combobox', { name: '연도' })
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['2026년 (확정)', '2027년 (예상)'])
    await user.selectOptions(select, '2027')
    expect(datesOf(await table('2027년 거래일'))).toEqual(['2027-01-01'])
    expect(lastQuery(stub, CALENDAR_GET)).toEqual({ year: '2027' })
    expect(where()).toBe('/system?tab=calendar&year=2027')
    const projected = card('거래일 캘린더').getByText('예상')
    expect(projected).toHaveClass('tone-warning')
  })

  it('calendar_year_without_data', async () => {
    openPage('?tab=calendar&year=2028', {
      [CALENDAR_GET]: { ...CALENDAR, year: 2028, status: null, items: [] } satisfies Schemas['CalendarOut'],
    })
    expect(await screen.findByText('이 해의 캘린더가 없습니다')).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: '연도' })).toHaveValue('2028')
  })

  it('past_days_cannot_be_edited', async () => {
    const { user } = openPage('?tab=calendar')
    const days = await table('2026년 거래일')
    await user.click(screen.getByRole('checkbox', { name: '특이일만' }))
    // 첫 틱 전에는 오늘을 모른다. 고칠 길을 막지 않고 서버의 검사에 맡긴다.
    expect(within(days).getAllByRole('button')).toHaveLength(CALENDAR.items.length)
    setServerNow(NOW)
    expect(within(days).getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual([
      '2026-12-23 (수) 수정',
      '2026-12-24 (목) 수정',
      '2026-12-25 (금) 수정',
      '2026-12-26 (토) 수정',
      '2026-12-31 (목) 수정',
    ])
  })

  it('calendar_day_dialog_posts', async () => {
    const SET_DAY = 'POST /api/market/calendar/{date}'
    const { stub, user } = openPage('?tab=calendar&special=0', {
      [SET_DAY]: aCommandOut({ type: 'calendar.set_day', result: { date: '2026-12-24' } }),
    })
    setServerNow(NOW)
    await user.click(await screen.findByRole('button', { name: '2026-12-24 (목) 수정' }))
    expect(dialog()).toHaveTextContent('거래일 수정: 2026-12-24 (목)')
    expect(dialog()).toHaveTextContent('오늘 이후의 일정과 장 판단에 바로 반영됩니다')
    expect(screen.getByLabelText('개장 시각')).toHaveValue('09:00')

    await user.click(screen.getByRole('radio', { name: '휴장' }))
    // 휴장일에는 장 시간이 없고, 구분도 휴장의 것만 고를 수 있다.
    expect(screen.queryByLabelText('개장 시각')).toBeNull()
    const kind = screen.getByRole('combobox', { name: '구분' })
    expect(kind).toHaveValue('manual_closed')
    expect(within(kind).getAllByRole('option').map((o) => o.getAttribute('value'))).toEqual(
      ['holiday', 'year_end_closed', 'manual_closed', 'weekend'],
    )
    expect(stub.callsTo(SET_DAY)).toEqual([])
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(SET_DAY)).toHaveLength(1))
    const [call] = stub.callsTo(SET_DAY)
    expect(call?.path).toBe('/api/market/calendar/2026-12-24')
    expect(call?.body).toEqual({
      is_open: false,
      kind: 'manual_closed',
      open_time: null,
      close_time: null,
      note: null,
      expect: EXPECT,
    })
    await waitFor(() => expect(stub.callsTo(CALENDAR_GET)).toHaveLength(2))
  })

  it('day_kind_comes_back_with_the_server_value', async () => {
    const { user } = openPage('?tab=calendar')
    setServerNow(NOW)
    await user.click(await screen.findByRole('button', { name: '2026-12-25 (금) 수정' }))
    const kind = screen.getByRole('combobox', { name: '구분' })
    expect(kind).toHaveValue('holiday')
    await user.click(screen.getByRole('radio', { name: '개장' }))
    expect(kind).toHaveValue('special')
    // 눌러 봤다가 되돌리면 공휴일이 `수동 휴장`으로 바뀌어 있지 않다.
    await user.click(screen.getByRole('radio', { name: '휴장' }))
    expect(kind).toHaveValue('holiday')
  })

  it('stream_reset_keeps_the_day_being_edited', async () => {
    const { stub, user, queryClient } = openPage('?tab=calendar')
    setServerNow(NOW)
    await user.click(await screen.findByRole('button', { name: '2026-12-25 (금) 수정' }))
    await user.clear(screen.getByLabelText('메모(선택)'))
    await user.type(screen.getByLabelText('메모(선택)'), '거래소 공지')
    // 스트림이 다시 맞춰지면 목록을 비우고 다시 읽는다.
    const reread = held(CALENDAR)
    stub.set(CALENDAR_GET, reread.reply)
    act(() => void queryClient.resetQueries({ queryKey: ['market'] }))
    await waitFor(() => expect(reread.waiting).toHaveLength(1))
    expect(screen.queryByRole('table', { name: '2026년 거래일' })).toBeNull()
    expect(screen.getByLabelText('메모(선택)')).toHaveValue('거래소 공지')
    await reread.answer()
    expect(await screen.findByRole('table', { name: '2026년 거래일' })).toBeInTheDocument()
    expect(screen.getByLabelText('메모(선택)')).toHaveValue('거래소 공지')
  })

  it('calendar_day_opens_with_checked_times', async () => {
    const SET_DAY = 'POST /api/market/calendar/{date}'
    const { stub, user } = openPage('?tab=calendar', {
      [SET_DAY]: aCommandOut({ type: 'calendar.set_day', result: { date: '2026-12-25' } }),
    })
    setServerNow(NOW)
    await user.click(await screen.findByRole('button', { name: '2026-12-25 (금) 수정' }))
    await user.click(screen.getByRole('radio', { name: '개장' }))
    // 휴장일에는 시각이 없으므로 그 해의 평범한 개장일에서 가져온다.
    const opens = screen.getByLabelText('개장 시각')
    const closes = screen.getByLabelText('마감 시각')
    expect([opens, closes].map((el) => (el as HTMLInputElement).value)).toEqual(['09:00', '15:30'])
    for (const [open, close, bad] of [
      ['9시', '15:30', '09:00처럼 적으세요'],
      ['10:00', '25:00', '15:30처럼 적으세요'],
      ['10:00', '10:00', '개장보다 늦어야 합니다'],
    ] as const) {
      await user.clear(opens)
      await user.type(opens, open)
      await user.clear(closes)
      await user.type(closes, close)
      expect(screen.getByText(bad)).toBeInTheDocument()
      expect(submit()).toBeDisabled()
    }
    await user.clear(closes)
    await user.type(closes, '16:30')
    await user.clear(screen.getByLabelText('메모(선택)'))
    await user.type(screen.getByLabelText('메모(선택)'), '임시 개장')
    await user.click(submit())
    await waitFor(() => expect(stub.callsTo(SET_DAY)).toHaveLength(1))
    expect(stub.callsTo(SET_DAY)[0]?.body).toEqual({
      is_open: true,
      kind: 'special',
      open_time: '10:00',
      close_time: '16:30',
      note: '임시 개장',
      expect: EXPECT,
    })
  })
})

describe('구성', () => {
  it('config_groups_and_empty_trader', async () => {
    const { stub, unmount } = openPage('?tab=config')
    expect(rowsOf(await table('API · 대시보드 API'))).toEqual([
      ['API_PORT intAPI가 듣는 포트', '8000', '8000', '기본값'],
      // 비밀은 서버가 가린 그대로다.
      ['DASHBOARD_SESSION_SECRET secret세션 쿠키의 서명 키', '***', '(없음)', '환경 변수'],
    ])
    const risk = await table('트레이더 · 리스크')
    expect(rowsOf(risk).map((cells) => cells.slice(1))).toEqual([
      ['5', '5', '기본값'],
      ['2.0', '3.0', '런타임 변경'],
    ])
    expect(rowsOf(await table('트레이더 · LLM'))).toHaveLength(1)
    expect(screen.getByRole('region', { name: '트레이더' })).toHaveTextContent('기록 12-23 08:20:05')
    // 런타임에 바꿀 수 있는 것만 리스크 화면으로 이어진다.
    expect(screen.getAllByRole('link').map((a) => [a.getAttribute('aria-label'), a.getAttribute('href')])).toEqual([
      ['DAILY_LOSS_LIMIT_PCT 바꾸러 가기', '/risk'],
    ])
    expect(stub.callsTo(CONFIG_GET)).toHaveLength(1)
    unmount()

    openPage('?tab=config', { [CONFIG_GET]: { ...CONFIG, trader: [], trader_written_at: null } })
    expect(await screen.findByText('트레이더가 아직 구성을 기록하지 않았습니다')).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'API · 대시보드 API' })).toBeInTheDocument()
  })

  it('config_before_the_trader_wrote_it', async () => {
    // 서버는 기록이 없을 때도 이름만 있는 목록을 준다. 값이 비었다고 읽히면 안 된다.
    const blank = CONFIG.trader.map((item) => ({ ...item, value: null, source: null }))
    openPage('?tab=config', { [CONFIG_GET]: { ...CONFIG, trader: blank, trader_written_at: null } })
    expect(await screen.findByText('트레이더가 아직 구성을 기록하지 않았습니다')).toBeInTheDocument()
    expect(screen.queryByText('LLM_MODE')).toBeNull()
  })

  it('config_search_and_changed_only', async () => {
    const list = aConfigItem({ name: 'API_ALLOWED_ORIGINS', value: ['http://a', 'http://b'], source: 'env' })
    const { user } = openPage('?tab=config', { [CONFIG_GET]: { ...CONFIG, api: [...CONFIG.api, list] } })
    await table('트레이더 · 리스크')
    expect(screen.getByText('["http://a","http://b"]')).toBeInTheDocument()

    await user.click(screen.getByRole('checkbox', { name: '기본값이 아닌 것만' }))
    expect(screen.queryByText('API_PORT')).toBeNull()
    expect(screen.queryByText('RISK_MAX_POSITIONS')).toBeNull()
    expect(screen.getByText('LLM_MODE')).toBeInTheDocument()

    await user.type(screen.getByLabelText('설정 찾기'), '손실')
    expect(screen.queryByText('LLM_MODE')).toBeNull()
    expect(screen.queryByText('DAILY_LOSS_LIMIT_PCT')).toBeNull()
    await user.clear(screen.getByLabelText('설정 찾기'))
    await user.type(screen.getByLabelText('설정 찾기'), 'daily_loss')
    expect(screen.getByText('DAILY_LOSS_LIMIT_PCT')).toBeInTheDocument()
    expect(card('API').getByText('조건에 맞는 설정이 없습니다')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(where()).toBe('/system?tab=config')
    expect(screen.getByText('API_PORT')).toBeInTheDocument()
    expect(screen.getByLabelText('설정 찾기')).toHaveValue('')
  })

  it('config_search_keeps_letters_while_the_router_is_behind', async () => {
    openPage('?tab=config&q=llm')
    await table('트레이더 · LLM')
    const field = screen.getByLabelText<HTMLInputElement>('설정 찾기')
    expect(field).toHaveValue('llm')
    expect(screen.queryByText('API_PORT')).toBeNull()
    // 라우터는 주소를 늦게 바꾼다. 그 사이 칸이 옛 글자로 되돌아가면 한글 조합이 깨진다. 바깥 act가 그 순간을 붙든다.
    let kept = ''
    act(() => {
      fireEvent.input(field, { target: { value: '손' } })
      kept = field.value
    })
    expect(kept).toBe('손')
    expect(field).toHaveValue('손')
    expect(where()).toBe('/system?tab=config&q=%EC%86%90')
  })
})

describe('빈 목록과 오류', () => {
  const none = { items: [], next_cursor: null }

  it.each([
    ['', BACKUPS_GET, none, '아직 백업이 없습니다'],
    ['', STATUS_GET, { ...STATUS, heartbeats: [] }, '아직 신호를 보낸 구성 요소가 없습니다'],
    ['?tab=reconcile', RUNS_GET, none, '아직 대사를 하지 않았습니다'],
    ['?tab=reconcile', DIFFS_GET, none, '해소할 차이가 없습니다'],
    ['?tab=reconcile&open=0', DIFFS_GET, none, '기록된 차이가 없습니다'],
    ['?tab=broker', CALLS_GET, none, '아직 브로커를 부르지 않았습니다'],
    ['?tab=broker&errors=1', CALLS_GET, none, '조건에 맞는 호출이 없습니다'],
    ['?tab=broker', FEES_GET, { ...FEES, fees: [] }, '수수료 요율이 없습니다'],
    ['?tab=broker', FEES_GET, { ...FEES, taxes: [] }, '세율이 없습니다'],
    ['?tab=calendar', CALENDAR_GET, { ...CALENDAR, items: [aDay('2026-12-23')] }, '특이일이 없습니다'],
  ])('empty_text %s %s', async (query, route, body, text) => {
    openPage(query, { [route]: body })
    expect(await screen.findByText(text)).toBeInTheDocument()
  })

  it.each([
    ['', STATUS_GET, '백업 목록'],
    ['', BACKUPS_GET, '구성 요소별 마지막 신호'],
    ['?tab=jobs', JOBS_GET, '작업 실행 이력'],
    ['?tab=jobs', JOB_RUNS_GET, '오늘의 작업 일정'],
    ['?tab=reconcile', RUNS_GET, '원장과 브로커의 차이'],
    ['?tab=reconcile', DIFFS_GET, '대사 실행 기록'],
    ['?tab=broker', CALLS_GET, '와이어 스위치'],
    ['?tab=broker', WIRE_GET, '수수료'],
    ['?tab=broker', FEES_GET, '브로커 호출 기록'],
    ['?tab=calendar', CALENDAR_GET, null],
    ['?tab=config', CONFIG_GET, null],
  ] as const)('one_failure_leaves_the_rest %s %s', async (query, route, other) => {
    const { stub, user } = openPage(query, { [route]: apiError(503, 'ledger_unavailable') })
    const error = await screen.findByTestId('query-error')
    if (other !== null) expect(await table(other)).toBeInTheDocument()
    stub.set(route, DEFAULTS[route])
    await user.click(within(error).getByRole('button', { name: '다시 시도' }))
    await waitFor(() => expect(screen.queryByTestId('query-error')).toBeNull())
    expect(stub.callsTo(route)).toHaveLength(2)
  })
})

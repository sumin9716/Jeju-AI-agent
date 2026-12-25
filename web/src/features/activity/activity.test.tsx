import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ACTIVITY_BUFFER_SIZE, SSE_INVALIDATE_WINDOW_MS } from '../../config.ts'
import { setStreamPhase } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { clearLiveEvents, pushLiveEvent } from '../../sse/activity.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { apiError, type ApiStub, type StubCall, type StubReply, stubApi } from '../../test/stubApi.ts'
import {
  aCommandRow,
  anActivity,
  aNotification,
  AUDIT,
  COMMAND_ROWS,
  EVENTS,
  INTENT_ID,
  NOTIFICATIONS,
  RUN_ID,
} from './fixtures.ts'
import { ActivityPage } from './index.tsx'

type Event = Schemas['EventOut']

const EVENTS_GET = 'GET /api/events'
const AUDIT_GET = 'GET /api/audit'
const COMMANDS_GET = 'GET /api/commands'
const NOTIFICATIONS_GET = 'GET /api/notifications'

const DEFAULTS: Record<string, StubReply> = {
  [EVENTS_GET]: EVENTS,
  [AUDIT_GET]: AUDIT,
  [COMMANDS_GET]: COMMAND_ROWS,
  [NOTIFICATIONS_GET]: NOTIFICATIONS,
}

const Where = () => {
  const { pathname, search } = useLocation()
  return <output aria-label="주소">{pathname + decodeURIComponent(search)}</output>
}
const where = () => screen.getByLabelText('주소').textContent

function openPage(query = '', over: Record<string, StubReply> = {}) {
  const stub = stubApi({ ...DEFAULTS, ...over })
  const view = renderWithProviders(
    <>
      <ActivityPage />
      <Where />
    </>,
    { route: `/activity${query}` },
  )
  return { stub, ...view }
}

const table = (caption: string) => screen.findByRole('table', { name: caption })
/** 펼침 단추 칸을 뺀 칸 글자. */
const rowsOf = (el: HTMLElement) =>
  within(el)
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell').slice(1).map((cell) => cell.textContent))
const eventRows = () => screen.queryAllByTestId('event-row')
/** 보이는 이벤트의 번호. 펼침 단추의 이름에 들어 있다. */
const shownIds = () =>
  eventRows().map((row) => Number(within(row).getByRole('button').getAttribute('aria-label')?.match(/\d+/)?.[0]))
const pageOf = (items: Event[], next: string | null = null): Schemas['EventPage'] => ({
  items,
  last_id: items[0]?.id ?? 0,
  next_cursor: next,
})
const lastCall = (stub: ApiStub, route: string) => stub.callsTo(route).at(-1)?.query ?? new URLSearchParams()
/** `from`부터 `to`까지, 최신이 앞이다. */
const range = (from: number, to: number, over: Partial<Event> = {}) =>
  Array.from({ length: from - to + 1 }, (_, i) => anActivity(from - i, over))
/** 답이 화면에 닿을 때까지. 조회의 결과는 타이머를 한 번 거쳐 온다. */
const settle = () => act(() => vi.advanceTimersByTimeAsync(1))

/** 스트림으로 이벤트가 온 것처럼 한다. 화면은 창 하나(300ms)가 지난 뒤에 안다. */
function receive(...events: Event[]) {
  act(() => {
    for (const event of events) pushLiveEvent(event)
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS)
  })
}

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  act(() => clearLiveEvents())
  vi.useRealTimers()
})

describe('탭', () => {
  it.each([
    ['events', '이벤트', '이벤트 목록'],
    ['audit', '감사', '감사 기록'],
    ['commands', '명령', '명령 기록'],
    ['notifications', '알림', '알림 기록'],
  ])('tab_opens_from_url_and_click (%s)', async (id, label, caption) => {
    const { user, unmount } = openPage(`?tab=${id}`)
    expect(screen.getByRole('tab', { selected: true })).toHaveTextContent(label)
    expect(await table(caption)).toBeInTheDocument()
    // 절대 위치인 숨긴 글자가 페이지를 벗어나면 문서가 늘어나 셸이 화면 밖으로 밀린다.
    const page = screen.getByTestId('page-activity')
    const hidden = [...page.querySelectorAll('.sr-only')]
    expect(hidden).not.toHaveLength(0)
    for (const el of hidden) expect(page).toContainElement(el.closest<HTMLElement>('.relative'))
    unmount()

    const again = openPage(id === 'events' ? '?tab=audit' : '')
    await user.click(screen.getByTestId(`tab-${id}`))
    expect(where()).toBe(`/activity?tab=${id}`)
    expect(await table(caption)).toBeInTheDocument()
    expect(within(again.container).getByRole('heading', { level: 1 })).toHaveTextContent('활동 로그')
  })
})

describe('이벤트', () => {
  it('event_rows_show_the_ledger_text', async () => {
    openPage()
    expect(rowsOf(await table('이벤트 목록')).slice(0, 5)).toEqual([
      ['12-23 09:10:00체결', '알림', '체결: 가나전자 매수 10주 71,500원fill.recorded005930주문 17'],
      ['12-23 09:10:00주문', '정보', '주문 FILLED 체결 10/10order.updated005930주문 17'],
      ['12-23 09:10:00의도', '정보', `의도 생성: 가나전자 매수 10주intent.created005930의도 ${INTENT_ID}`],
      ['12-23 09:10:00에이전트', '정보', `정기 판단을 마쳤습니다: 진입 1건agent.run_finished실행 ${RUN_ID}`],
      ['12-23 09:10:00대사', '주의', '대사 차이 POSITION_MISMATCH ·000660 — blockedreconcile.diff_found000660212'],
    ])
    // 경고는 칩으로만 알리고, 오류부터 행을 물들인다.
    expect(eventRows().map((row) => /tone-\w+/.exec(row.className)?.[0] ?? '')).toEqual(['', '', '', '', '', 'tone-serious'])
  })

  it('events_merge_live_over_first_page', async () => {
    const { stub, queryClient } = openPage()
    await table('이벤트 목록')
    const listed = EVENTS.items.map((e) => e.id)
    expect(shownIds()).toEqual(listed)
    act(() => setStreamPhase('live'))

    // 목록의 맨 위와 겹치는 것과 그보다 오래된 것은 붙지 않는다.
    receive(anActivity(1036), anActivity(1041), anActivity(1042), anActivity(1043))
    expect(shownIds()).toEqual([1043, 1042, ...listed])
    expect(stub.callsTo(EVENTS_GET)).toHaveLength(1)

    // 폴링이 같은 이벤트를 가져와도 두 번 보이지 않는다.
    stub.set(EVENTS_GET, pageOf([anActivity(1042, { summary_ko: '폴링으로 온 것' }), ...EVENTS.items]))
    await act(() => queryClient.refetchQueries({ queryKey: ['events'] }))
    await settle()
    expect(screen.getByText('폴링으로 온 것')).toBeInTheDocument()
    expect(shownIds()).toEqual([1043, 1042, ...listed])
  })

  it('stream_state_beside_the_list', async () => {
    openPage()
    await table('이벤트 목록')
    const states: [Parameters<typeof setStreamPhase>, string, string][] = [
      [['idle'], '연결 중', 'tone-neutral'],
      [['connecting'], '연결 중', 'tone-neutral'],
      [['live'], '실시간', 'tone-good'],
      [['recovering'], '실시간 끊김', 'tone-warning'],
      [['backoff', 1], '실시간 끊김', 'tone-warning'],
      // 끊긴 뒤에 다시 붙는 중이면 아직 끊긴 것이다.
      [['connecting', 1], '실시간 끊김', 'tone-warning'],
    ]
    for (const [phase, text, tone] of states) {
      act(() => setStreamPhase(...phase))
      expect(screen.getByText(text).closest('.chip'), phase.join()).toHaveClass(tone)
    }
  })

  it('live_events_wait_for_the_list_of_a_new_filter', async () => {
    let answer: (() => void) | undefined
    const { user } = openPage('', {
      [EVENTS_GET]: ({ query }: StubCall) =>
        query.has('topics')
          ? new Promise((resolve) => (answer = () => resolve(pageOf([anActivity(90, { topic: 'order' })]))))
          : pageOf(range(100, 98)),
    })
    await table('이벤트 목록')
    await user.click(screen.getByRole('button', { name: '주문' }))
    await waitFor(() => expect(answer).toBeDefined())
    // 흐리게 남은 목록은 옛 조건의 것이다. 새 조건의 이벤트를 그 위에 얹지 않는다.
    receive(anActivity(101, { topic: 'order' }))
    expect(shownIds()).toEqual([100, 99, 98])
    answer?.()
    await settle()
    expect(shownIds()).toEqual([101, 90])
  })

  it('live_events_show_before_the_list_has_any', async () => {
    openPage('', { [EVENTS_GET]: pageOf([]) })
    expect(await screen.findByText('아직 이벤트가 없습니다')).toBeInTheDocument()
    receive(anActivity(1))
    expect(shownIds()).toEqual([1])
    expect(screen.queryByText('아직 이벤트가 없습니다')).toBeNull()
  })

  it('events_no_merge_on_later_pages', async () => {
    const older = [anActivity(900), anActivity(899)]
    const { stub, user } = openPage('', {
      [EVENTS_GET]: ({ query }: StubCall) =>
        query.get('cursor') === 'c2' ? pageOf(older) : pageOf(EVENTS.items, 'c2'),
    })
    await table('이벤트 목록')
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(shownIds()).toEqual([900, 899]))
    receive(anActivity(1042))
    expect(shownIds()).toEqual([900, 899])
    expect(screen.getByText('지난 기록')).toBeInTheDocument()
    expect(screen.getByTestId('events-pause')).toBeDisabled()

    await user.click(screen.getByTestId('pager-prev'))
    await waitFor(() => expect(shownIds()[0]).toBe(1042))
    expect(lastCall(stub, EVENTS_GET).has('cursor')).toBe(false)
    expect(screen.getByTestId('events-pause')).toBeEnabled()
  })

  it('events_filter_applies_to_live', async () => {
    const { stub } = openPage('?topics=order,fill&severity=notice&symbol=005930&date=2026-12-23')
    await table('이벤트 목록')
    const sent = lastCall(stub, EVENTS_GET)
    expect(sent.getAll('topics')).toEqual(['order', 'fill'])
    expect([sent.get('severity'), sent.get('symbol'), sent.get('trade_date')]).toEqual(['notice', '005930', '2026-12-23'])
    const hit = { topic: 'fill', severity: 'warning', symbol: '005930' } as const
    receive(
      anActivity(1042, hit),
      anActivity(1043, { ...hit, topic: 'agent' }),
      anActivity(1044, { ...hit, severity: 'info' }),
      anActivity(1045, { ...hit, symbol: '000660' }),
      anActivity(1046, { ...hit, trade_date: '2026-12-22' }),
      anActivity(1047, hit),
    )
    expect(shownIds().slice(0, 3)).toEqual([1047, 1042, 1041])
  })

  it('event_filters_live_in_the_url', async () => {
    const { stub, user } = openPage()
    await table('이벤트 목록')
    await user.click(screen.getByRole('button', { name: '주문' }))
    await user.click(screen.getByRole('button', { name: '체결' }))
    await user.selectOptions(screen.getByRole('combobox', { name: '최소 심각도' }), 'warning')
    await user.type(screen.getByLabelText('종목 코드'), '0126z0{Enter}')
    expect(where()).toBe('/activity?topics=order,fill&severity=warning&symbol=0126Z0')
    await waitFor(() => expect(lastCall(stub, EVENTS_GET).get('symbol')).toBe('0126Z0'))
    expect(lastCall(stub, EVENTS_GET).getAll('topics')).toEqual(['order', 'fill'])

    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(where()).toBe('/activity')
    expect(screen.getByRole('button', { name: '주문' })).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByLabelText('종목 코드')).toHaveValue('')
  })

  it('event_symbol_filter_wants_six_letters', async () => {
    const { stub, user } = openPage()
    await table('이벤트 목록')
    await user.type(screen.getByLabelText('종목 코드'), '5930{Enter}')
    expect(screen.getByText('6자리 종목 코드를 적으세요')).toBeInTheDocument()
    expect(stub.callsTo(EVENTS_GET)).toHaveLength(1)

    // 거절당한 글자는 주소에 없지만 초기화하면 함께 지워진다.
    await user.click(screen.getByRole('button', { name: '주문' }))
    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(screen.getByLabelText('종목 코드')).toHaveValue('')
    expect(screen.queryByText('6자리 종목 코드를 적으세요')).toBeNull()
  })

  it('events_pause_freezes_and_counts', async () => {
    const { user } = openPage('?severity=notice')
    await table('이벤트 목록')
    const before = shownIds()
    const pause = screen.getByTestId('events-pause')
    await user.click(pause)
    expect(pause).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('새 이벤트 0건')).toBeInTheDocument()
    receive(
      anActivity(1042, { severity: 'error' }),
      anActivity(1043, { severity: 'debug' }),
      anActivity(1044, { severity: 'notice' }),
    )
    expect(shownIds()).toEqual(before)
    // 조건에 맞지 않아 어차피 보이지 않을 것은 세지 않는다.
    expect(screen.getByText('새 이벤트 2건')).toBeInTheDocument()

    await user.click(pause)
    expect(pause).toHaveAttribute('aria-pressed', 'false')
    expect(shownIds()).toEqual([1044, 1042, ...before])
    expect(screen.queryByText(/새 이벤트/)).toBeNull()
  })

  it('pause_count_survives_polls_and_a_full_buffer', async () => {
    const { stub, user, queryClient } = openPage('', { [EVENTS_GET]: pageOf(range(100, 95)) })
    await table('이벤트 목록')
    await user.click(screen.getByTestId('events-pause'))
    receive(...range(160, 101).toReversed())
    expect(screen.getByText('새 이벤트 60건')).toBeInTheDocument()

    // 폴링은 최신 한 쪽만 가져온다. 이미 센 것이 도로 줄지 않는다.
    stub.set(EVENTS_GET, pageOf(range(161, 112), 'c2'))
    await act(() => queryClient.refetchQueries({ queryKey: ['events'] }))
    await settle()
    expect(screen.getByText('새 이벤트 61건')).toBeInTheDocument()

    receive(...range(400, 162).toReversed())
    receive(...range(ACTIVITY_BUFFER_SIZE + 200, 401).toReversed())
    expect(screen.getByText(`새 이벤트 ${ACTIVITY_BUFFER_SIZE + 100}건`)).toBeInTheDocument()
    expect(shownIds()).toEqual([100, 99, 98, 97, 96, 95])
  })

  it('pause_outlives_a_resync_but_not_the_ledger', async () => {
    const { stub, user, queryClient } = openPage('', { [EVENTS_GET]: pageOf(range(100, 98)) })
    const pause = screen.getByTestId('events-pause')
    /** 스트림의 `reset`: 버퍼와 조회를 버리고 다시 읽는다. 답은 잠시 뒤에 온다. */
    const resync = async (items: Event[]) => {
      let answer: (() => void) | undefined
      stub.set(EVENTS_GET, () => new Promise((resolve) => (answer = () => resolve(pageOf(items)))))
      act(() => {
        clearLiveEvents()
        void queryClient.resetQueries({ queryKey: ['events'] })
      })
      await settle()
      expect(screen.queryByRole('table')).toBeNull()
      // 아직 견줄 목록이 없다.
      expect(pause).toHaveAttribute('aria-pressed', 'true')
      answer?.()
      await settle()
    }
    await table('이벤트 목록')
    await user.click(pause)
    await resync(range(102, 98))
    expect(pause).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('새 이벤트 2건')).toBeInTheDocument()
    expect(shownIds()).toEqual([100, 99, 98])

    // 새 원장은 번호를 1부터 센다. 멈춘 채로 두면 버린 원장의 행이 남고 수도 움직이지 않는다.
    await resync(range(2, 1))
    expect(pause).toHaveAttribute('aria-pressed', 'false')
    expect(shownIds()).toEqual([2, 1])
  })

  it('pause_ends_when_the_list_changes', async () => {
    const { user } = openPage('', { [EVENTS_GET]: pageOf(EVENTS.items, 'c2') })
    await table('이벤트 목록')
    const pause = screen.getByTestId('events-pause')
    await user.click(pause)
    await user.click(screen.getByRole('button', { name: '주문' }))
    await waitFor(() => expect(pause).toBeEnabled())
    expect(pause).toHaveAttribute('aria-pressed', 'false')
    await user.click(pause)
    await user.click(screen.getByTestId('pager-next'))
    expect(pause).toHaveAttribute('aria-pressed', 'false')
  })

  it('events_subject_links', async () => {
    const { user } = openPage('', {
      [EVENTS_GET]: pageOf([
        anActivity(9, { subject: '17', payload: { order_id: 17, intent_id: INTENT_ID } }),
        anActivity(8, { subject: INTENT_ID, payload: { intent_id: INTENT_ID } }),
        anActivity(7, { subject: RUN_ID, payload: { run_id: RUN_ID } }),
        anActivity(6, { subject: '31', symbol: '005930', payload: { fill_id: 31, order_id: 17 } }),
        anActivity(5, { subject: '005930', symbol: '005930' }),
        anActivity(4, { subject: 'dashboard:operator' }),
        anActivity(3),
      ]),
    })
    await table('이벤트 목록')
    const targets = eventRows().map((row) =>
      within(row).queryAllByRole('link').map((a) => `${a.textContent} → ${a.getAttribute('href')}`),
    )
    expect(targets).toEqual([
      ['주문 17 → /orders?order=17'],
      [`의도 ${INTENT_ID} → /orders/${INTENT_ID}`],
      [`실행 ${RUN_ID} → /decisions/${RUN_ID}`],
      ['005930 → /market/005930', '주문 17 → /orders?order=17'],
      ['005930 → /market/005930'],
      [],
      [],
    ])
    // 갈 화면이 없으면 글자로 보인다. 종목 자체가 대상이면 되풀이하지 않는다.
    const texts = eventRows().map((row) => row.textContent)
    expect(texts[4]?.match(/005930/g)).toHaveLength(1)
    expect(texts[5]).toContain('dashboard:operator')

    // 링크를 누르면 그 화면으로 갈 뿐 행을 펼치지 않는다.
    await user.click(screen.getAllByRole('link', { name: '주문 17' })[0]!)
    expect(where()).toBe('/orders?order=17')
    expect(screen.queryAllByRole('button', { expanded: true })).toEqual([])
  })

  it('event_row_opens_its_payload', async () => {
    const { user } = openPage()
    await table('이벤트 목록')
    const open = screen.getByRole('button', { name: '이벤트 1041 자세히' })
    expect(open).toHaveAttribute('aria-expanded', 'false')
    await user.click(open)
    expect(open).toHaveAttribute('aria-expanded', 'true')
    const detail = document.getElementById(open.getAttribute('aria-controls') ?? '')
    expect(JSON.parse(detail?.textContent ?? '')).toEqual(EVENTS.items[0]?.payload)

    // 새 이벤트가 위에 붙어도 펼친 행은 그대로 펼쳐져 있다.
    receive(anActivity(1042))
    expect(screen.getByRole('button', { name: '이벤트 1041 자세히' })).toHaveAttribute('aria-expanded', 'true')

    // 행의 빈 곳을 눌러도 여닫힌다.
    await user.click(screen.getByText('체결: 가나전자 매수 10주 71,500원'))
    expect(screen.getByRole('button', { name: '이벤트 1041 자세히' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('burst_beyond_the_buffer_rereads_the_list', async () => {
    // 조건에 맞는 것이 없게 하여 수백 행을 그리지 않는다.
    const { stub } = openPage('?severity=critical', { [EVENTS_GET]: pageOf([]) })
    await screen.findByText('조건에 맞는 이벤트가 없습니다')
    const burst = (from: number, count: number) =>
      receive(...Array.from({ length: count }, (_, i) => anActivity(from + i)))
    burst(1, ACTIVITY_BUFFER_SIZE - 1)
    expect(stub.callsTo(EVENTS_GET)).toHaveLength(1)
    // 버퍼에서 밀려난 이벤트는 목록에도 없으므로 다시 읽어야 이어진다.
    burst(ACTIVITY_BUFFER_SIZE, 5)
    await waitFor(() => expect(stub.callsTo(EVENTS_GET)).toHaveLength(2))
    // 다시 읽은 뒤로 넘치지 않았으면 또 읽지 않는다.
    burst(ACTIVITY_BUFFER_SIZE + 5, 20)
    await act(() => vi.advanceTimersByTimeAsync(1_000))
    expect(stub.callsTo(EVENTS_GET)).toHaveLength(2)
  })
})

describe('감사', () => {
  it('audit_filters', async () => {
    const { stub, user } = openPage('?tab=audit')
    const rows = rowsOf(await table('감사 기록'))
    expect(rows).toEqual([
      ['12-23 09:12:00', '일시정지command:trading.pause', '성공', 'dashboard:operator', '대시보드', '—', '10.0.0.4', '7'],
      ['12-23 09:01:00', 'login', '거부', 'operator', '대시보드', 'operator', '10.0.0.9', '—'],
    ])
    await user.type(screen.getByLabelText('주체'), 'operator{Enter}')
    await user.type(screen.getByLabelText('행위 앞부분'), 'command:trading')
    // 칸을 떠날 때도 적용된다.
    await user.tab()
    await user.selectOptions(screen.getByRole('combobox', { name: '결과' }), 'denied')
    await waitFor(() =>
      expect(Object.fromEntries(lastCall(stub, AUDIT_GET))).toEqual({
        actor: 'operator',
        action_prefix: 'command:trading',
        outcome: 'denied',
        limit: '50',
      }),
    )
    expect(where()).toBe('/activity?tab=audit&actor=operator&action=command:trading&outcome=denied')

    stub.set(AUDIT_GET, { items: [], next_cursor: null })
    await user.clear(screen.getByLabelText('주체'))
    await user.type(screen.getByLabelText('주체'), 'nobody{Enter}')
    expect(await screen.findByText('조건에 맞는 기록이 없습니다')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(where()).toBe('/activity?tab=audit')
  })

  it('audit_detail_and_browser', async () => {
    const { user } = openPage('?tab=audit')
    await user.click(await screen.findByRole('button', { name: '감사 기록 88 자세히' }))
    expect(screen.getByText(/"reason": "점검"/)).toBeInTheDocument()
    expect(screen.getByText('브라우저: Mozilla/5.0')).toBeInTheDocument()
  })
})

describe('명령', () => {
  it('commands_labels_and_error', async () => {
    const { user } = openPage('?tab=commands')
    expect(rowsOf(await table('명령 기록'))).toEqual([
      ['12-23 09:12:00', '작업 수동 실행scheduler.run_job · #9', '실행 중', '대시보드', 'dashboard:operator', '', '—'],
      [
        '12-23 09:12:00',
        '판단 즉시 실행agent.run_now · #8',
        '거절',
        '텔레그램',
        'telegram:4242',
        '장이 열려 있지 않습니다지금은 CLOSED 단계입니다',
        '12-23 09:12:01',
      ],
      ['12-23 09:12:00', '일시정지trading.pause · #7', '성공', '대시보드', 'dashboard:operator', '', '12-23 09:12:01'],
      // 화면이 모르는 명령은 받은 이름 그대로다.
      ['12-23 09:12:00', 'future.commandfuture.command · #6', '성공', 'CLI', 'cli:root', '', '12-23 09:12:01'],
    ])
    await user.click(screen.getByRole('button', { name: '일시정지 7 자세히' }))
    expect(screen.getByRole('heading', { name: '요청' }).nextElementSibling).toHaveTextContent('"reason": "점검"')
    expect(screen.getByRole('heading', { name: '결과' }).nextElementSibling).toHaveTextContent('"state": "PAUSED"')
  })

  it('unknown_error_code_is_shown_as_is', async () => {
    // 서버가 먼저 늘린 코드다. 타입에는 없다.
    const failed = { ...aCommandRow({ status: 'failed', result: null }), error_code: 'brand_new' }
    openPage('?tab=commands', { [COMMANDS_GET]: { items: [failed], next_cursor: null } })
    expect(rowsOf(await table('명령 기록'))[0]?.[5]).toBe('brand_new')
  })

  it('command_filters', async () => {
    const { stub, user } = openPage('?tab=commands')
    await table('명령 기록')
    await user.selectOptions(screen.getByRole('combobox', { name: '종류' }), '긴급 정지')
    await user.selectOptions(screen.getByRole('combobox', { name: '출처' }), 'telegram')
    await user.click(screen.getByRole('button', { name: '실패' }))
    await user.click(screen.getByRole('button', { name: '거절' }))
    await waitFor(() => expect(lastCall(stub, COMMANDS_GET).getAll('statuses')).toEqual(['failed', 'rejected']))
    const sent = lastCall(stub, COMMANDS_GET)
    expect([sent.getAll('types'), sent.get('source')]).toEqual([['trading.kill'], 'telegram'])
    expect(where()).toBe('/activity?tab=commands&type=trading.kill&source=telegram&status=failed,rejected')
  })
})

describe('알림', () => {
  it('notifications_text_html_is_plain', async () => {
    const text = '<b>[SIM] 체결</b>\n<img src="x" alt="그림"><a href="https://example.com">누르세요</a>'
    const { user, container } = openPage('?tab=notifications', {
      [NOTIFICATIONS_GET]: { items: [aNotification({ text_html: text })], next_cursor: null },
    })
    await user.click(await screen.findByRole('button', { name: '알림 55 자세히' }))
    expect(container.querySelector('pre')?.textContent).toBe(text)
    expect(container.querySelector('b, img, a')).toBeNull()
  })

  it('notification_rows_and_filters', async () => {
    const { stub, user } = openPage('?tab=notifications')
    expect(rowsOf(await table('알림 기록'))).toEqual([
      ['12-23 09:10:00', 'approval.requested', '대기', '2회', '—', 'HTTP 502', 'apr:01'],
      ['12-23 09:10:00', 'command.result', '실패', '8회', '—', 'rejectedHTTP 400: 메시지 형식 오류', '—'],
      ['12-23 09:10:00', 'fill.recorded', '전송됨', '1회', '12-23 09:10:01', '', '—'],
    ])
    await user.type(screen.getByLabelText('종류'), 'test{Enter}')
    await user.click(screen.getByRole('button', { name: '버림' }))
    await waitFor(() => expect(lastCall(stub, NOTIFICATIONS_GET).getAll('statuses')).toEqual(['dropped']))
    expect(lastCall(stub, NOTIFICATIONS_GET).get('kind')).toBe('test')
    // 명령 탭의 상태 필터와 이름이 겹치지 않는다.
    expect(where()).toBe('/activity?tab=notifications&kind=test&notify_status=dropped')
  })
})

describe('모든 탭', () => {
  const none = { items: [], next_cursor: null }
  const all = [
    ['events', EVENTS_GET, '아직 이벤트가 없습니다', '이벤트 목록'],
    ['audit', AUDIT_GET, '아직 감사 기록이 없습니다', '감사 기록'],
    ['commands', COMMANDS_GET, '아직 보낸 명령이 없습니다', '명령 기록'],
    ['notifications', NOTIFICATIONS_GET, '아직 보낸 알림이 없습니다', '알림 기록'],
  ] as const

  it.each(all)('empty_and_failed_list (%s)', async (id, route, text, caption) => {
    const { stub, user, unmount } = openPage(`?tab=${id}`, { [route]: { ...none, last_id: 0 } })
    expect(await screen.findByText(text)).toBeInTheDocument()
    unmount()

    stub.set(route, apiError(503, 'ledger_unavailable'))
    renderWithProviders(<ActivityPage />, { route: `/activity?tab=${id}` })
    const error = await screen.findByTestId('query-error')
    stub.set(route, DEFAULTS[route])
    await user.click(within(error).getByRole('button', { name: '다시 시도' }))
    expect(await table(caption)).toBeInTheDocument()
  })

  it.each([
    ['?severity=warning', '종목 코드', '005930'],
    ['?tab=audit&outcome=denied', '주체', 'operator'],
    ['?tab=audit&outcome=denied', '행위 앞부분', 'command:'],
    ['?tab=notifications&notify_status=dropped', '종류', 'fill'],
  ])('reset_clears_text_not_yet_applied (%s %s)', async (query, label, text) => {
    const { user } = openPage(query)
    await screen.findByRole('table')
    const field = screen.getByLabelText(label)
    await user.type(field, text)
    // 화면을 두드리면 칸을 떠나며 적용한 값과 초기화가 한 번에 그려진다.
    act(() => {
      fireEvent.blur(field)
      fireEvent.click(screen.getByRole('button', { name: '필터 초기화' }))
    })
    expect(where()).not.toMatch(/severity|outcome|status|symbol|actor|action|kind/)
    expect(screen.getByLabelText(label)).toHaveValue('')
  })

  it.each([
    ['events', EVENTS_GET, () => screen.getByRole('button', { name: '주문' })],
    ['audit', AUDIT_GET, null],
    ['commands', COMMANDS_GET, () => screen.getByRole('button', { name: '거절' })],
    ['notifications', NOTIFICATIONS_GET, () => screen.getByRole('button', { name: '버림' })],
  ] as const)('a_new_filter_starts_from_the_first_page (%s)', async (id, route, chip) => {
    const { stub, user } = openPage(`?tab=${id}`, {
      [route]: ({ query }: StubCall) => ({
        ...(DEFAULTS[route] as object),
        next_cursor: query.has('cursor') ? null : 'c2',
      }),
    })
    await screen.findByRole('table')
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(lastCall(stub, route).get('cursor')).toBe('c2'))
    // 커서는 그 조건의 목록에서만 뜻이 있다.
    if (chip === null) await user.selectOptions(screen.getByRole('combobox', { name: '결과' }), 'denied')
    else await user.click(chip())
    await waitFor(() => expect([...lastCall(stub, route).keys()]).toHaveLength(2))
    expect(lastCall(stub, route).has('cursor')).toBe(false)
  })

  it.each([
    ['events', EVENTS_GET, 'topics=nope&severity=loud&symbol=x&date=soon'],
    ['events', EVENTS_GET, 'date=2026-02-30'],
    ['events', EVENTS_GET, 'date=2026-99-99'],
    ['audit', AUDIT_GET, 'outcome=maybe'],
    ['commands', COMMANDS_GET, 'status=nope&type=nope&source=nope'],
    ['notifications', NOTIFICATIONS_GET, 'notify_status=nope'],
  ])('unknown_url_values_are_left_out (%s)', async (id, route, query) => {
    const { stub, user } = openPage(`?tab=${id}&${query}`)
    await screen.findByRole('table')
    expect([...lastCall(stub, route).keys()]).toEqual(['limit'])
    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    expect(where()).toBe(`/activity?tab=${id}`)
  })

  it.each([
    ['audit', '감사 기록', ['시각 실제 시계']],
    ['commands', '명령 기록', ['생성 실제 시계', '종료 실제 시계']],
    // 나머지 둘은 업무 시계로 적힌다.
    ['events', '이벤트 목록', []],
    ['notifications', '알림 기록', []],
  ])('real_clock_columns_are_marked (%s)', async (id, caption, marked) => {
    openPage(`?tab=${id}`)
    const list = await table(caption)
    const markedHeaders = () =>
      within(list)
        .getAllByRole('columnheader')
        .map((h) => h.textContent)
        .filter((text) => text.includes('실제 시계'))
    expect(markedHeaders()).toEqual([])
    setServerNow('2026-12-23T00:12:00Z', { clock_kind: 'scaled', clock_speed: '60' })
    expect(markedHeaders()).toEqual(marked)
    setServerNow('2026-12-23T00:12:01Z', { clock_kind: 'system', clock_speed: null })
    expect(markedHeaders()).toEqual([])
  })

  it('sends_no_post', async () => {
    const { stub, user } = openPage()
    for (const [id, , , caption] of all) {
      await user.click(screen.getByTestId(`tab-${id}`))
      const list = await table(caption)
      for (const button of within(list).getAllByRole('button')) await user.click(button)
    }
    expect(stub.calls.length).toBeGreaterThanOrEqual(all.length)
    expect(stub.calls.filter((call) => call.method !== 'GET')).toEqual([])

    // 이 폴더의 코드에는 명령을 보내는 길 자체가 없다.
    const sources = import.meta.glob<string>(['./*.ts', './*.tsx', '!./*.test.*'], {
      query: '?raw',
      import: 'default',
      eager: true,
    })
    expect(Object.keys(sources).length).toBeGreaterThan(5)
    for (const [file, source] of Object.entries(sources)) {
      expect(source, file).not.toMatch(/CommandButton|CommandDialog|useCommand\b|\b(?:POST|PUT|PATCH|DELETE)\b/)
    }
  })
})

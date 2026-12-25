import { act, screen, waitFor, within } from '@testing-library/react'
import { useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { q } from '../../api/keys.ts'
import { APPROVAL_ANNOUNCE_AT_S, APPROVAL_URGENT_S } from '../../config.ts'
import { runtime, setApprovalTrayOpen, setLock, setStreamPhase } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { isoOf, parseInstant } from '../../lib/time.ts'
import { aCommandOut, anApproval, anIntent, aTickTrader } from '../../test/fixtures/entities.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { apiError, type ApiStub, reply, type StubReply, stubApi } from '../../test/stubApi.ts'
import { ApprovalTray } from './index.tsx'

type Approval = Schemas['ApprovalOut']

const LIST = 'GET /api/approvals'
const DETAIL = 'GET /api/approvals/{approval_id}'
const DECIDE = 'POST /api/approvals/{approval_id}/decision'
const TRACK = 'GET /api/commands/{id}'

const EXPIRES = '2026-12-23T00:15:00Z'
/** 만료 `s`초 전. */
const before = (s: number) => isoOf(parseInstant(EXPIRES) - s * 1000)

/** 막 나타났거나 밀린 버튼이 클릭을 받지 않는 시간. */
const SETTLE_MS = 600
/** 가짜 시계를 옮긴다. 0이면 조회 결과가 화면에 오는 매크로태스크 하나다. */
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

const listOf = (...items: Approval[]): Schemas['ApprovalPage'] => ({ items, next_cursor: null })

const decided = aCommandOut({ type: 'approval.decide', result: { status: 'approved' } })
/** 접수됐지만 아직 처리되지 않았다. */
const waiting = aCommandOut({ type: 'approval.decide', status: 'pending', result: null })
const rejected = aCommandOut({
  type: 'approval.decide',
  status: 'rejected',
  error_code: 'precondition_failed',
  error_message: '이미 처리된 승인',
  result: { detail: { status: 'denied' } },
})

function detailOf(over: Partial<Approval>): Schemas['ApprovalDetailOut'] {
  return { approval: anApproval(over), intent: anIntent(), verdicts: [], notifications: [] }
}

const cards = () => screen.queryAllByTestId('approval-card')
const card = (no: number) => screen.getByRole('article', { name: `승인 ${no}번` })
const approve = (no = 12) => within(card(no)).getByTestId('btn-approve')
const deny = (no = 12) => within(card(no)).getByTestId('btn-deny')
const countdown = (no = 12) => within(card(no)).getByTestId('approval-countdown')
/** 지금까지 나간 판정. */
const verdicts = (stub: ApiStub) => stub.callsTo(DECIDE).map((c) => (c.body as { verdict: string }).verdict)

const reopen = () => {
  act(() => setApprovalTrayOpen(false))
  act(() => setApprovalTrayOpen(true))
}

/** 승인함을 열고 버튼이 클릭을 받을 때까지 기다린다. 가짜 시계는 여는 동안만 쓴다(켜 두고 부르면 그대로 둔다). */
async function openTray(list: StubReply, routes: Record<string, StubReply> = {}) {
  const borrowed = !vi.isFakeTimers()
  if (borrowed) vi.useFakeTimers()
  const stub = stubApi({ [LIST]: list, ...routes })
  const Where = () => <output>{useLocation().pathname}</output>
  const view = renderWithProviders(
    <>
      <ApprovalTray />
      <Where />
    </>,
  )
  act(() => setApprovalTrayOpen(true))
  await waitFor(() => expect(view.queryClient.getQueryState(['approvals', 'list', 'pending', null])?.status).toBe('success'))
  await pass(SETTLE_MS)
  if (borrowed) vi.useRealTimers()
  /** 이벤트가 목록을 다시 읽게 했다: 다른 곳에서 처리됐거나, 만료됐거나, 새로 생겼다. */
  const relist = async (...items: Approval[]) => {
    stub.set(LIST, listOf(...items))
    await act(async () => {
      await view.queryClient.invalidateQueries({ queryKey: ['approvals'] })
      // 조회 결과는 다음 매크로태스크에 화면으로 온다.
      if (vi.isFakeTimers()) await vi.advanceTimersByTimeAsync(0)
      else await new Promise((resolve) => setTimeout(resolve))
    })
  }
  return { stub, relist, ...view }
}

/** 시험이 풀어 줄 때까지 답하지 않는 요청. */
function held() {
  const waiting: ((value: unknown) => void)[] = []
  const answer: StubReply = () => new Promise((resolve) => waiting.push(resolve))
  return { answer, release: (value: unknown) => act(async () => waiting.shift()!(value)) }
}

afterEach(() => {
  vi.useRealTimers()
})

describe('승인함', () => {
  it('tray_sorted_by_expiry', async () => {
    await openTray(
      listOf(
        anApproval({ approval_id: 'apr:3', approval_no: 3, expires_at: '2026-12-23T00:15:00.500000Z' }),
        anApproval({ approval_id: 'apr:1', approval_no: 1, expires_at: '2026-12-23T00:20:00Z' }),
        anApproval({ approval_id: 'apr:2', approval_no: 2, expires_at: '2026-12-23T00:15:00Z' }),
      ),
    )
    // 글자로 비교하면 소수점이 있는 쪽이 앞에 온다('.' < 'Z').
    expect(cards().map((c) => c.getAttribute('aria-label'))).toEqual(['승인 2번', '승인 3번', '승인 1번'])
  })

  it('tray_empty', async () => {
    await openTray(listOf())
    expect(screen.getByText('대기 중인 승인이 없습니다')).toBeInTheDocument()
    expect(cards()).toHaveLength(0)
  })

  it('closed_tray_draws_nothing_and_close_button_closes', async () => {
    const { user } = await openTray(listOf(anApproval()))
    await user.click(screen.getByRole('button', { name: '창 닫기' }))
    expect(runtime.get().approvalTrayOpen).toBe(false)
    expect(screen.queryByTestId('approval-tray')).toBeNull()
  })

  it('failed_list_offers_retry', async () => {
    const stub = stubApi({ [LIST]: apiError(503, 'ledger_unavailable') })
    const { user } = renderWithProviders(<ApprovalTray />)
    act(() => setApprovalTrayOpen(true))
    const error = await screen.findByTestId('query-error')
    stub.set(LIST, listOf(anApproval()))
    await user.click(within(error).getByRole('button', { name: /다시/ }))
    await waitFor(() => expect(cards()).toHaveLength(1))
  })

  it('trader_down_note', async () => {
    await openTray(listOf(anApproval()))
    const note = () => screen.queryByText(/판정은 대기열에 들어가며 처리되지 않으면 만료됩니다/)?.textContent ?? null
    // 첫 틱 전에는 아직 모르는 것이지 죽은 것이 아니다.
    expect(note()).toBeNull()
    const rows: [Partial<Schemas['TickTraderOut']>, string | null][] = [
      [{ status: 'ok' }, null],
      [{ status: 'degraded' }, null],
      [{ status: 'down', age_s: 40 }, '트레이더 응답 없음'],
      [{ status: 'starting' }, '트레이더 시작 중'],
      [{ status: 'stopped', detail: 'sim_finished' }, '시뮬레이션 종료'],
    ]
    for (const [trader, text] of rows) {
      setServerNow(before(298), { trader: aTickTrader(trader) })
      expect(note(), JSON.stringify(trader)).toBe(
        text === null ? null : `${text} — 판정은 대기열에 들어가며 처리되지 않으면 만료됩니다`,
      )
      // 판정은 위험을 늘리는 명령이 아니다. 대기열에라도 넣을 수 있어야 한다.
      expect(approve()).toBeEnabled()
    }
  })

  it('no_approve_all_control', async () => {
    await openTray(
      listOf(...[1, 2, 3].map((n) => anApproval({ approval_id: `apr:${n}`, approval_no: n }))),
    )
    const names = within(screen.getByTestId('approval-tray'))
      .getAllByRole('button')
      .map((b) => b.getAttribute('aria-label') ?? b.textContent)
    const perCard = [1, 2, 3].flatMap((n) => [`승인 ${n}번 거부`, `승인 ${n}번 승인`])
    expect(names.filter((n) => !perCard.includes(n ?? ''))).toEqual(['창 닫기'])
  })

  it('more_than_one_page_points_to_history', async () => {
    const { user } = await openTray({ ...listOf(anApproval()), next_cursor: 'c2' })
    const link = screen.getByRole('link', { name: /더 있습니다/ })
    expect(link).toHaveAttribute('href', '/risk?status=pending')
    await user.click(link)
    expect(runtime.get().approvalTrayOpen).toBe(false)
  })
})

describe('카드의 내용', () => {
  it('shows_what_will_be_ordered', async () => {
    await openTray(listOf(anApproval()))
    const text = card(12).textContent ?? ''
    for (const part of [
      '가나전자 10주 매수',
      '715,000원',
      '005930',
      '매수 · 진입',
      '10주(요청 12주)',
      '71,500 · 71,600',
      '즉시 체결 지정가',
      '2.00% · 4.00%',
      '거래량을 동반한 상승 추세가 이어져 분할 진입한다.',
    ]) {
      expect(text).toContain(part)
    }
  })

  it.each([
    ['2.0000', '4.0000', '2.00% · 4.00%'],
    ['2.0000', null, '2.00% · —'],
    // 파는 의도에는 둘 다 없다.
    [null, null, '—'],
  ])('stop_and_target %s %s', async (stop_loss_pct, take_profit_pct, text) => {
    const { intent } = anApproval()
    await openTray(listOf(anApproval({ intent: { ...intent!, stop_loss_pct, take_profit_pct } })))
    expect(within(card(12)).getByText('손절 · 익절').nextElementSibling).toHaveTextContent(new RegExp(`^${text}$`))
  })

  it('missing_intent_and_run_still_decidable', async () => {
    await openTray(listOf(anApproval({ intent: null, run_id: null })))
    expect(card(12)).toHaveTextContent('가나전자 10주 매수')
    expect(within(card(12)).queryByRole('link')).toBeNull()
    expect(approve()).toBeEnabled()
  })

  it('run_link_closes_tray', async () => {
    const { user } = await openTray(listOf(anApproval()))
    await user.click(screen.getByRole('link', { name: '이 판단의 실행 보기' }))
    expect(screen.getByRole('status', { hidden: true })).toHaveTextContent('/decisions/run:2026-12-23:cycle:0910')
    expect(runtime.get().approvalTrayOpen).toBe(false)
  })
})

describe('남은 시간', () => {
  it('countdown_uses_server_clock', async () => {
    // 응답에 담긴 값은 받은 순간의 것이라 틀린 채로 남는다.
    await openTray(listOf(anApproval({ remaining_s: 9 })))
    setServerNow(before(298))
    expect(countdown()).toHaveTextContent('4:58 남음')
    setServerNow(before(296.6))
    expect(countdown()).toHaveTextContent('4:57 남음')
    setServerNow(before(296.4))
    expect(countdown()).toHaveTextContent('4:56 남음')
  })

  it('countdown_falls_back_to_remaining_s', async () => {
    await openTray(
      listOf(anApproval(), anApproval({ approval_id: 'apr:x', approval_no: 13, remaining_s: null })),
    )
    expect(countdown(12)).toHaveTextContent('4:58 남음')
    expect(countdown(13)).toHaveTextContent('남은 시간 —')
    expect(approve(13)).toBeEnabled()
  })

  it('stopped_clock_is_marked', async () => {
    await openTray(listOf(anApproval()))
    const late = () => within(card(12)).queryByText('지연')
    // 첫 틱 전에는 응답에 담긴 값이다. 목록을 다시 읽을 때마다 새로 온다.
    expect(late()).toBeNull()
    act(() => setStreamPhase('live'))
    setServerNow(before(45))
    expect(late()).toBeNull()
    // 서버 시계는 틱이 와야 간다. 끊기면 남은 시간이 멈춘 채로 만료된다.
    act(() => setStreamPhase('backoff', 1))
    expect(countdown()).toHaveTextContent('0:45 남음')
    expect(late()).toBeInTheDocument()
    // 만료된 뒤에는 더 갈 시간이 없다.
    setServerNow(before(0))
    expect(countdown()).toHaveTextContent('만료됨')
    expect(late()).toBeNull()
  })

  it('urgent_tone_at_threshold', async () => {
    await openTray(listOf(anApproval()))
    setServerNow(before(APPROVAL_URGENT_S + 1))
    expect(countdown()).toHaveClass('tone-neutral')
    setServerNow(before(APPROVAL_URGENT_S))
    expect(countdown()).toHaveClass('tone-critical')
  })

  it('announces_only_at_thresholds', async () => {
    await openTray(listOf(anApproval()))
    const live = () => card(12).querySelector('[aria-live="polite"]')!
    expect(live()).toBeEmptyDOMElement()
    // 카운트다운 자체는 실시간 영역이 아니다.
    expect(countdown().closest('[aria-live], [role="status"], [role="timer"]')).toBeNull()

    const heard: string[] = []
    for (let s = 65; s >= 0; s -= 1) {
      setServerNow(before(s))
      const now = live().textContent ?? ''
      if (now !== '' && now !== heard.at(-1)) heard.push(now)
    }
    expect(heard).toEqual(APPROVAL_ANNOUNCE_AT_S.map((s) => `승인 12번, ${s}초 남음`))
  })

  it('announces_once_when_ticks_jump', async () => {
    await openTray(listOf(anApproval()))
    const live = () => card(12).querySelector('[aria-live="polite"]')!
    setServerNow(before(45))
    // 응답의 298초에서 45초로: 60초를 지났다.
    expect(live()).toHaveTextContent('승인 12번, 45초 남음')
    // 두 시점을 한 번에 지나면 지금 값으로 한 번만 말한다.
    setServerNow(before(8))
    expect(live()).toHaveTextContent('승인 12번, 8초 남음')
    setServerNow(before(7))
    expect(live()).toHaveTextContent('승인 12번, 8초 남음')
  })

  it('thresholds_passed_before_opening_are_silent', async () => {
    const stub = stubApi({ [LIST]: listOf(anApproval()) })
    const { queryClient } = renderWithProviders(<ApprovalTray />)
    setServerNow(before(25))
    act(() => setApprovalTrayOpen(true))
    await waitFor(() => expect(cards()).toHaveLength(1))
    expect(card(12).querySelector('[aria-live="polite"]')).toBeEmptyDOMElement()
    setServerNow(before(10))
    expect(card(12).querySelector('[aria-live="polite"]')).toHaveTextContent('승인 12번, 10초 남음')
    expect(stub.callsTo(LIST)).toHaveLength(1)
    queryClient.clear()
  })

  it('expired_disables_and_invalidates', async () => {
    const { stub, queryClient } = await openTray(listOf(anApproval()))
    queryClient.setQueryData(['approvals', 'detail', 'apr:01'], detailOf({}))
    setServerNow(before(1))
    expect(approve()).toBeEnabled()
    expect(stub.callsTo(LIST)).toHaveLength(1)

    setServerNow(before(0))
    expect(countdown()).toHaveTextContent('만료됨')
    expect(approve()).toBeDisabled()
    expect(deny()).toBeDisabled()
    await waitFor(() => expect(stub.callsTo(LIST)).toHaveLength(2))
    expect(queryClient.getQueryState(['approvals', 'detail', 'apr:01'])?.isInvalidated).toBe(true)

    // 트레이더가 아직 치우지 않았으면 카드는 남지만, 초마다 다시 읽지는 않는다.
    setServerNow(before(-1))
    setServerNow(before(-2))
    await act(async () => {})
    expect(cards()).toHaveLength(1)
    expect(stub.callsTo(LIST)).toHaveLength(2)
  })
})

describe('판정', () => {
  it.each([
    ['approve_one_click_posts_verdict', 'approve', approve],
    ['deny_one_click_posts_verdict', 'deny', deny],
  ] as const)('%s', async (_name, verdict, button) => {
    const { stub, user } = await openTray(listOf(anApproval()), { [DECIDE]: decided })
    expect(stub.callsTo(DECIDE)).toHaveLength(0)
    await user.click(button())
    const [call, ...more] = stub.callsTo(DECIDE)
    expect(more).toEqual([])
    expect(screen.queryByTestId('confirm-dialog')).toBeNull()
    expect(call?.path).toBe('/api/approvals/apr%3A01/decision')
    expect(call?.body).toEqual({ verdict, expect: { profile: 'sim-live' } })
    expect(call?.headers.get('X-CSRF-Token')).toBe('csrf-test')
    expect(call?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('verdict_goes_to_its_own_card', async () => {
    const { stub, user } = await openTray(
      listOf(anApproval(), anApproval({ approval_id: 'apr:02', approval_no: 13, expires_at: '2026-12-23T00:16:00Z' })),
      { [DECIDE]: held().answer },
    )
    await user.click(deny(13))
    expect(stub.callsTo(DECIDE).map((c) => c.path)).toEqual(['/api/approvals/apr%3A02/decision'])
    // 다른 카드는 그대로 판정할 수 있다.
    expect(approve(12)).toBeEnabled()
    expect(approve(13)).toBeDisabled()
  })

  it('both_disabled_while_in_flight', async () => {
    const post = held()
    const track = held()
    const { stub, user } = await openTray(listOf(anApproval()), { [DECIDE]: post.answer, [TRACK]: track.answer })
    const bothOff = () => {
      expect(approve()).toBeDisabled()
      expect(deny()).toBeDisabled()
    }
    await user.dblClick(approve())
    bothOff()
    expect(approve()).toHaveTextContent('처리 중')
    expect(deny()).toHaveTextContent('거부')
    await user.click(deny())
    expect(stub.callsTo(DECIDE)).toHaveLength(1)

    // 접수된 뒤 결과를 기다리는 동안에도 같다.
    await post.release(reply(202, waiting))
    await waitFor(() => expect(stub.callsTo(TRACK)).toHaveLength(1))
    bothOff()
  })

  it('reopened_tray_remembers_verdict_in_flight', async () => {
    vi.useFakeTimers()
    const post = held()
    const { stub, user } = await openTray(listOf(anApproval()), { [DECIDE]: post.answer })
    await user.click(deny())
    reopen()
    await pass(SETTLE_MS)
    // 새로 그린 카드의 버튼이 살아 있으면 반대 판정이 하나 더 나간다.
    expect(deny()).toHaveTextContent('처리 중')
    expect(approve()).toBeDisabled()
    // 접수를 거절당했으면 다시 누를 수 있다.
    await post.release(apiError(422, 'validation_error'))
    await pass(0)
    expect(approve()).toBeEnabled()
    expect(stub.callsTo(DECIDE)).toHaveLength(1)
  })

  it.each([
    ['tray_open', true, false],
    ['tray_closed', true, true],
    // 처리된 뒤 목록을 다시 읽기 전에 스트림이 처음부터 다시 시작했다.
    ['list_not_reread', false, false],
  ])('same_id_on_a_new_ledger_can_be_decided %s', async (_, reread, closed) => {
    vi.useFakeTimers()
    const { stub, user, queryClient } = await openTray(listOf(anApproval()), { [DECIDE]: decided })
    stub.set(LIST, reread ? listOf() : held().answer)
    await user.click(approve())
    // 성공한 판정은 목록을 다시 읽게 한다.
    await waitFor(() => expect(stub.callsTo(LIST)).toHaveLength(2))
    await pass(0)
    expect(cards()).toHaveLength(reread ? 0 : 1)
    if (closed) act(() => setApprovalTrayOpen(false))

    // 승인 id는 날짜와 차례로 정해진다. 화면을 켜 둔 채 같은 하루를 새 원장에서 다시 돌리면 같은 id가 또 온다.
    const fresh = held()
    stub.set(LIST, fresh.answer)
    act(() => void queryClient.resetQueries())
    await pass(0)
    act(() => setApprovalTrayOpen(true))
    await waitFor(() => expect(stub.callsTo(LIST)).toHaveLength(3))
    await fresh.release(listOf(anApproval()))
    await pass(0)
    await pass(SETTLE_MS)
    expect(approve()).toBeEnabled()
    await user.click(deny())
    await waitFor(() => expect(verdicts(stub)).toEqual(['approve', 'deny']))
  })

  it('no_optimistic_removal', async () => {
    const { stub, user } = await openTray(listOf(anApproval()), { [DECIDE]: decided })
    const again = held()
    stub.set(LIST, again.answer)
    await user.click(approve())
    // 성공했지만 목록은 아직 옛것이다.
    await waitFor(() => expect(stub.callsTo(LIST)).toHaveLength(2))
    expect(cards()).toHaveLength(1)
    expect(approve()).toHaveTextContent('처리 중')
    expect(deny()).toBeDisabled()
    await again.release(listOf())
    await waitFor(() => expect(cards()).toHaveLength(0))
    expect(screen.getByText('대기 중인 승인이 없습니다')).toBeInTheDocument()
  })

  it('applied_verdict_leaves_even_if_the_list_came_first', async () => {
    const post = held()
    const { relist, user } = await openTray(listOf(anApproval()), { [DECIDE]: post.answer })
    await user.click(approve())
    // 처리됐다는 이벤트가 명령의 답보다 먼저 왔다. 아직은 내 판정이 반영된 것인지 모른다.
    await relist()
    expect(approve()).toHaveTextContent('처리 중')
    await post.release(decided)
    await waitFor(() => expect(cards()).toHaveLength(0))
  })

  it.each([
    ['tray_open', false],
    ['tray_reopened', true],
  ])('verdict_overtaken_elsewhere_is_explained %s', async (_, reopened) => {
    const post = held()
    const { relist, user } = await openTray(listOf(anApproval()), {
      [DECIDE]: post.answer,
      [DETAIL]: detailOf({ status: 'approved', resolved_by: 'telegram:42' }),
    })
    await user.click(deny())
    // 텔레그램에서 먼저 승인했고, 그 이벤트가 내 판정의 답보다 먼저 왔다.
    await relist()
    if (reopened) reopen()
    expect(deny()).toHaveTextContent('처리 중')
    await post.release(rejected)
    // 말없이 사라지면 거부된 줄 안다. 주문은 나간다.
    expect(await within(card(12)).findByText('이미 승인 처리되었습니다(telegram:42)')).toBeInTheDocument()
    await user.click(within(card(12)).getByRole('button', { name: '닫기' }))
    expect(cards()).toHaveLength(0)
  })

  it.each([
    ['unconfirmed', () => Promise.reject(new TypeError('연결이 끊겼다')), '이미 거부 처리되었습니다(dashboard:operator)', 200],
    ['lost_track', reply(202, waiting), '이미 거부 처리되었습니다(dashboard:operator)', 200],
    ['unreadable', reply(202, waiting), '판정 결과를 확인하지 못했습니다', 503],
  ] as const)('unknown_result_is_read_from_the_approval %s', async (_, answer, text, status) => {
    const { relist, user } = await openTray(listOf(anApproval()), {
      [DECIDE]: answer,
      [TRACK]: apiError(404, 'not_found'),
      [DETAIL]: status === 200 ? detailOf({ status: 'denied', resolved_by: 'dashboard:operator' }) : apiError(status, 'ledger_unavailable'),
    })
    await user.click(deny())
    await within(card(12)).findByRole('alert')
    await relist()
    // 반영됐는지 모른 채 목록에서 빠졌다. 거절됐다고도, 처리됐다고도 짐작하지 않는다.
    expect(await within(card(12)).findByText(text)).toBeInTheDocument()
    expect(within(card(12)).queryByText(/거절/)).toBeNull()
    await user.click(within(card(12)).getByRole('button', { name: '닫기' }))
    expect(cards()).toHaveLength(0)
  })

  it('rejected_shows_actual_status', async () => {
    const { stub, user } = await openTray(listOf(anApproval()), {
      [DECIDE]: rejected,
      [DETAIL]: detailOf({ status: 'denied', resolved_by: 'telegram:42', resolved_at: '2026-12-23T00:10:05Z' }),
    })
    // 서버의 대기 목록에서는 이미 빠졌다. 카드까지 사라지면 왜 안 됐는지 읽을 수 없다.
    stub.set(LIST, listOf())
    await user.click(approve())
    expect(await screen.findByText('이미 거부 처리되었습니다(telegram:42)')).toBeInTheDocument()
    await waitFor(() => expect(stub.callsTo(LIST)).toHaveLength(2))
    expect(within(card(12)).getByText('이미 거부 처리되었습니다(telegram:42)')).toBeInTheDocument()
    expect(within(card(12)).queryByTestId('btn-approve')).toBeNull()
    expect(within(card(12)).queryByTestId('approval-countdown')).toBeNull()

    await user.click(within(card(12)).getByRole('button', { name: '닫기' }))
    expect(cards()).toHaveLength(0)
  })

  it('rejected_by_expiry_without_actor', async () => {
    const { user } = await openTray(listOf(anApproval()), {
      [DECIDE]: rejected,
      [DETAIL]: detailOf({ status: 'expired', resolved_by: null }),
    })
    await user.click(approve())
    expect(await screen.findByText('이미 만료 처리되었습니다')).toBeInTheDocument()
  })

  it('rejected_but_still_pending_can_be_decided_again', async () => {
    vi.useFakeTimers()
    const { stub, user } = await openTray(listOf(anApproval()), { [DECIDE]: rejected, [DETAIL]: detailOf({}) })
    await user.click(approve())
    await user.click(await screen.findByRole('button', { name: '다시 판정' }))
    // 두 버튼은 `다시 판정`이 있던 자리에 나타난다. 더블 클릭의 두 번째가 판정이 되지 않는다.
    expect(approve()).toBeDisabled()
    await pass(SETTLE_MS)
    stub.set(DECIDE, decided)
    stub.set(LIST, listOf())
    await user.click(approve())
    // 처리됐으면 카드도 목록과 함께 떠난다.
    await waitFor(() => expect(cards()).toHaveLength(0))
    const keys = stub.callsTo(DECIDE).map((c) => c.headers.get('Idempotency-Key'))
    expect(keys).toHaveLength(2)
    expect(new Set(keys).size).toBe(2)
  })

  it('verdict_too_late_leaves_when_swept', async () => {
    const { relist, user } = await openTray(listOf(anApproval()), { [DECIDE]: rejected, [DETAIL]: detailOf({}) })
    // 트레이더가 판정을 볼 때는 시간이 지났지만, 아직 치우기 전이라 상태는 대기 중이다.
    await user.click(approve())
    setServerNow(before(0))
    await user.click(await screen.findByRole('button', { name: '다시 판정' }))
    expect(countdown()).toHaveTextContent('만료됨')
    expect(approve()).toBeDisabled()
    await relist()
    await waitFor(() => expect(cards()).toHaveLength(0))
  })

  it('refused_card_stays_refused_after_a_stream_reset', async () => {
    const { stub, user, queryClient } = await openTray(listOf(anApproval()), {
      [DECIDE]: rejected,
      [DETAIL]: detailOf({ status: 'denied', resolved_by: 'telegram:42' }),
    })
    await user.click(approve())
    await screen.findByText('이미 거부 처리되었습니다(telegram:42)')
    // 스트림이 처음부터 다시 시작하면 목록이 비었다가 다시 온다. 카드도 새로 그려진다.
    const again = held()
    stub.set(LIST, again.answer)
    act(() => void queryClient.resetQueries())
    await waitFor(() => expect(cards()).toHaveLength(0))
    await again.release(listOf())
    expect(await screen.findByText('이미 거부 처리되었습니다(telegram:42)')).toBeInTheDocument()
    expect(screen.queryByTestId('btn-approve')).toBeNull()
  })

  it('fresh_cache_does_not_stand_in_for_the_result', async () => {
    const { stub, queryClient, user } = await openTray(listOf(anApproval()), {
      [DECIDE]: () => Promise.reject(new TypeError('연결이 끊겼다')),
      [DETAIL]: detailOf({ status: 'denied', resolved_by: 'dashboard:operator' }),
    })
    // 방금 이력에서 열어 보았고, 목록은 이벤트가 아니라 폴링이 다시 읽었다. 상세를 낡았다고 표시한 것이 아무것도 없다.
    queryClient.setQueryDefaults(['approvals'], { staleTime: Infinity })
    queryClient.setQueryData(q.approvals.detail(anApproval().approval_id).queryKey, detailOf({}))
    await user.click(deny())
    await within(card(12)).findByRole('alert')
    stub.set(LIST, listOf())
    await act(() => queryClient.refetchQueries({ queryKey: ['approvals', 'list'] }))
    expect(await screen.findByText('이미 거부 처리되었습니다(dashboard:operator)')).toBeInTheDocument()
  })

  it('cached_pending_status_is_not_trusted', async () => {
    const status = held()
    const { queryClient, user } = await openTray(listOf(anApproval()), { [DECIDE]: rejected, [DETAIL]: status.answer })
    // 이력에서 열어 본 적이 있는 승인이다.
    queryClient.setQueryData(q.approvals.detail(anApproval().approval_id).queryKey, detailOf({}))
    await user.click(approve())
    expect(await screen.findByText('판정이 거절되었습니다 — 상태를 확인하고 있습니다')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '다시 판정' })).toBeNull()
    await status.release(detailOf({ status: 'approved', resolved_by: 'telegram:42' }))
    expect(await screen.findByText('이미 승인 처리되었습니다(telegram:42)')).toBeInTheDocument()
  })

  it.each([
    ['never_read', false],
    ['read_long_ago', true],
  ])('unreadable_status_after_rejection_says_why %s', async (_, cached) => {
    vi.useFakeTimers()
    const { stub, queryClient, user } = await openTray(listOf(anApproval()), {
      [DECIDE]: rejected,
      [DETAIL]: apiError(503, 'ledger_unavailable'),
    })
    if (cached) queryClient.setQueryData(q.approvals.detail(anApproval().approval_id).queryKey, detailOf({}))
    await user.click(approve())
    expect(await screen.findByText('판정이 거절되었습니다: 전제 조건이 맞지 않습니다')).toBeInTheDocument()
    expect(screen.queryByText('이 승인은 아직 대기 중입니다.')).toBeNull()

    // 목록에 남아 있으면 아직 처리되지 않은 것이다. 닫으면 다시 판정할 수 있어야 한다.
    await user.click(within(card(12)).getByRole('button', { name: '닫기' }))
    await pass(SETTLE_MS)
    await user.click(deny())
    await waitFor(() => expect(verdicts(stub)).toEqual(['approve', 'deny']))
  })

  it('lost_track_does_not_lock_the_reopened_tray', async () => {
    vi.useFakeTimers()
    const { user } = await openTray(listOf(anApproval()), { [DECIDE]: reply(202, waiting), [TRACK]: apiError(404, 'not_found') })
    await user.click(approve())
    expect(await within(card(12)).findByText(/결과 확인이 늦어지고 있습니다/)).toBeInTheDocument()
    expect(deny()).toBeDisabled()
    // 다시 그린 카드에는 그 설명이 없다. 끈 채로 두면 까닭 없이 만료까지 기다리게 된다.
    reopen()
    await pass(SETTLE_MS)
    expect(approve()).toBeEnabled()
    expect(deny()).toBeEnabled()
  })

  it.each([
    ['failed', 'handler_error', '처리 중 오류가 발생했습니다'],
    ['expired', null, '시간 안에 처리되지 않아 판정이 반영되지 않았습니다'],
  ] as const)('%s_command_allows_new_attempt', async (status, error_code, text) => {
    const { stub, user } = await openTray(listOf(anApproval()), {
      [DECIDE]: aCommandOut({ type: 'approval.decide', status, error_code, result: null }),
    })
    await user.click(approve())
    expect(await within(card(12)).findByText(text)).toBeInTheDocument()
    await user.click(deny())
    expect(verdicts(stub)).toEqual(['approve', 'deny'])
    expect(new Set(stub.callsTo(DECIDE).map((c) => c.headers.get('Idempotency-Key'))).size).toBe(2)
  })

  it('unconfirmed_offers_only_the_same_request', async () => {
    let answer: () => unknown = () => {
      throw new TypeError('연결이 끊겼다')
    }
    const { stub, user } = await openTray(listOf(anApproval()), { [DECIDE]: () => answer() })
    await user.click(deny())
    // 접수됐을 수도 있다. 반대 판정을 보내면 어느 쪽이 먼저일지 알 수 없다.
    const again = await within(card(12)).findByRole('button', { name: '같은 요청 다시 보내기(거부)' })
    expect(within(card(12)).queryByTestId('btn-approve')).toBeNull()
    answer = () => decided
    await user.click(again)
    await waitFor(() => expect(stub.callsTo(DECIDE)).toHaveLength(2))
    const [first, second] = stub.callsTo(DECIDE)
    expect(second?.headers.get('Idempotency-Key')).toBe(first?.headers.get('Idempotency-Key'))
    expect(second?.body).toEqual(first?.body)
  })

  it('locked_app_disables_with_reason', async () => {
    await openTray(listOf(anApproval()))
    act(() => setLock('profile_mismatch'))
    expect(approve()).toBeDisabled()
    expect(deny()).toBeDisabled()
    expect(within(card(12)).getByRole('status')).not.toBeEmptyDOMElement()
  })
})

describe('막 나타났거나 밀린 버튼', () => {
  const three = [1, 2, 3].map((n) =>
    anApproval({ approval_id: `apr:${n}`, approval_no: n, expires_at: `2026-12-23T00:1${n + 4}:00Z` }),
  )

  it('just_opened_tray_ignores_clicks_for_a_moment', async () => {
    vi.useFakeTimers()
    const stub = stubApi({ [LIST]: listOf(three[0]!), [DECIDE]: decided })
    const { queryClient, user } = renderWithProviders(<ApprovalTray />)
    // 목록은 상태 줄이 이미 읽어 두었으므로 카드는 여는 순간 나타난다.
    queryClient.setQueryData(q.approvals.list('pending', null).queryKey, listOf(three[0]!))
    act(() => setApprovalTrayOpen(true))
    // 승인함을 연 더블 클릭의 두 번째 클릭. 무엇인지 읽기도 전에 주문이 나가면 안 된다.
    await user.click(approve(1))
    await user.click(deny(1))
    await pass(SETTLE_MS - 1)
    expect(approve(1)).toBeDisabled()
    expect(deny(1)).toBeDisabled()
    await pass(1)
    expect(approve(1)).toBeEnabled()
    expect(deny(1)).toBeEnabled()
    expect(stub.callsTo(DECIDE)).toHaveLength(0)
  })

  it('moved_cards_ignore_clicks_for_a_moment', async () => {
    vi.useFakeTimers()
    const { relist } = await openTray(listOf(...three))
    expect(approve(2)).toBeEnabled()
    // 1번이 다른 곳에서 처리되면 3번의 버튼이 2번이 있던 자리로 올라온다.
    await relist(three[1]!, three[2]!)
    expect(cards()).toHaveLength(2)
    expect(approve(2)).toBeDisabled()
    expect(approve(3)).toBeDisabled()
    await pass(SETTLE_MS - 1)
    expect(approve(3)).toBeDisabled()
    await pass(1)
    expect(approve(2)).toBeEnabled()
    expect(approve(3)).toBeEnabled()
  })

  it('appended_card_does_not_hold_the_others', async () => {
    vi.useFakeTimers()
    const { relist } = await openTray(listOf(three[0]!, three[1]!))
    await relist(...three)
    // 앞의 카드들은 제자리다. 새로 나타난 카드만 잠깐 받지 않는다.
    expect(approve(1)).toBeEnabled()
    expect(approve(2)).toBeEnabled()
    expect(approve(3)).toBeDisabled()
    await pass(SETTLE_MS)
    expect(approve(3)).toBeEnabled()
  })

  it('urgent_newcomer_holds_only_those_it_pushed', async () => {
    vi.useFakeTimers()
    const { relist } = await openTray(listOf(three[0]!, three[2]!))
    await relist(...three)
    expect(approve(1)).toBeEnabled()
    expect(approve(2)).toBeDisabled()
    expect(approve(3)).toBeDisabled()
  })
})

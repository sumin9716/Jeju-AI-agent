import { type QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setCsrfToken } from '../api/client.ts'
import { qk } from '../api/keys.ts'
import { runtime, setBootMeta, setLock } from '../lib/runtime.ts'
import { useToasts } from '../lib/toast.ts'
import { aCommandOut, aControlState, aTickTrader } from '../test/fixtures/entities.ts'
import { META } from '../test/fixtures/meta.ts'
import { makeTestQueryClient, setServerNow } from '../test/render.tsx'
import { apiError, reply, type StubReply, stubApi } from '../test/stubApi.ts'
import { COMMANDS, type CommandType } from './catalogue.ts'
import { type CommandPhase, type CommandState, useCommand } from './useCommand.ts'

const NOW = '2026-12-23T00:10:02Z'
const PAUSE = 'POST /api/control/pause'
const TRACK = 'GET /api/commands/{id}'
const NOTHING = { path: {}, body: {} }

const pending = aCommandOut({ status: 'pending', result: null, finished_at: null })
const running = aCommandOut({ status: 'running', result: null, finished_at: null })
const paused = aCommandOut({ status: 'succeeded', result: { state: 'PAUSED' } })

let qc: QueryClient

beforeEach(() => {
  qc = makeTestQueryClient()
  setBootMeta(META)
  setCsrfToken('csrf-test')
})

afterEach(() => {
  qc.clear()
  vi.useRealTimers()
})

function renderCommand<T extends CommandType>(type: T) {
  const phases: CommandPhase[] = []
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  )
  const view = renderHook(
    (props: { type: T }) => {
      const command = useCommand(props.type)
      if (phases.at(-1) !== command.state.phase) phases.push(command.state.phase)
      return command
    },
    { wrapper, initialProps: { type } },
  )
  return { ...view, phases, state: () => view.result.current.state }
}

/** 문서 밖에서 읽는다. 문서에 그리면 그 변화가 `waitFor`를 곧바로 다시 깨워, 실패해야 할 시험이 끝나지 않고 돈다. */
const toasts = () => renderHook(() => useToasts(), { container: document.createElement('div') }).result.current

/** 시험이 정한 때에 답하는 요청들. */
function heldReplies() {
  const waiting: ((value: unknown) => void)[] = []
  const answer: StubReply = () => new Promise((resolve) => waiting.push(resolve))
  const next = async (value: unknown) => {
    await waitFor(() => expect(waiting.length).toBeGreaterThan(0))
    await act(async () => waiting.shift()!(value))
  }
  return { answer, next }
}

describe('수명주기', () => {
  it('lifecycle_to_succeeded', async () => {
    const track = heldReplies()
    stubApi({ [PAUSE]: reply(202, pending), [TRACK]: track.answer })
    const { result, phases, state } = renderCommand('trading.pause')
    let done!: Promise<CommandState<'trading.pause'>>
    act(() => {
      done = result.current.submit(NOTHING)
    })
    await track.next(running)
    await waitFor(() => expect(state().phase).toBe('running'))
    await track.next(paused)
    const final = await act(() => done)

    expect(phases).toEqual(['idle', 'submitting', 'queued', 'running', 'succeeded'])
    expect(final).toEqual(state())
    expect(state()).toEqual({
      phase: 'succeeded',
      command: paused,
      result: { state: 'PAUSED' },
      refusal: null,
      unconfirmed: false,
    })
    expect(toasts()).toMatchObject([{ tone: 'good', title: '일시정지 완료', body: '거래 상태: 일시정지' }])
  })

  it('immediate_answer_skips_tracking', async () => {
    const stub = stubApi({ [PAUSE]: paused })
    const { result, phases } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(phases).toEqual(['idle', 'submitting', 'succeeded'])
    expect(stub.calls).toHaveLength(1)
  })

  it.each([
    [{ run_id: 'run:1' }, '실행을 시작했습니다', { label: '실행 보기', to: '/decisions/run:1' }],
    [null, undefined, undefined],
  ])('success_toast_links_to_result: %j', async (result, body, link) => {
    stubApi({ 'POST /api/agent/run-now': aCommandOut({ type: 'agent.run_now', result }) })
    const view = renderCommand('agent.run_now')
    await act(() => view.result.current.submit(NOTHING))
    expect(view.state()).toMatchObject({ phase: 'succeeded', result })
    expect(toasts().map((t) => [t.title, t.body, t.link])).toEqual([['판단 즉시 실행 완료', body, link]])
  })

  it.each([
    ['failed', 'broker_unavailable', '브로커에 연결할 수 없습니다', '토큰 만료'],
    ['rejected', 'state_forbidden', '현재 거래 상태에서는 할 수 없습니다', null],
    ['expired', null, '시간 안에 처리되지 않아 만료되었습니다', null],
  ] as const)('lifecycle_failed_rejected_expired: %s', async (status, error_code, reason, error_message) => {
    const command = aCommandOut({ status, error_code, error_message, result: { detail: 'x' } })
    stubApi({ [PAUSE]: reply(202, running), [TRACK]: command })
    const { result, phases, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(phases).toEqual(['idle', 'submitting', 'running', status])
    // 실패의 `result`는 명령별 모양이 아니므로 내주지 않는다.
    expect(state()).toMatchObject({ command, result: null, refusal: null, unconfirmed: false })
    expect(toasts()).toMatchObject([{ tone: 'serious', title: `일시정지 실패: ${reason}`, sticky: true }])
    expect(toasts()[0]?.body).toBe(error_message ?? undefined)
  })

  it.each([
    ['order.cancel', { path: { order_id: 17 }, body: {} }, { action_state: 'REJECTED' }, '취소 요청: 거절'],
    [
      'order.manual_exit',
      { path: { symbol: '005930' }, body: { urgency: 'urgent' } },
      { intent_id: 'int:9', state: 'RISK_REJECTED' },
      '청산 의도 생성(리스크 거절)',
    ],
    ['reconcile.run', { path: {}, body: { scope: 'FULL' } }, { outcome: 'FAILED', diffs: 0 }, '대사 결과: 실패, 차이 0건'],
    ['trading.flatten', { path: {}, body: { scope: 'all' } }, {}, '결과를 읽지 못했습니다'],
    [
      'trading.kill',
      NOTHING,
      { state: 'KILLED', cancel_requested: 0, cancel_confirmed: 0, orders_left: 3, deferred: true },
      '긴급 정지됨 — 취소 요청 0건, 확인 0건, 살아 있는 주문 3건 — 지금은 취소를 보낼 수 없어 미뤘습니다',
    ],
  ] as const)('result_that_fell_short_is_not_done: %s', async (type, input, result, body) => {
    const { label, path } = COMMANDS[type]
    stubApi({ [`POST ${path}`]: aCommandOut({ type, result }) })
    const view = renderCommand<CommandType>(type)
    await act(() => view.result.current.submit(input as never))
    expect(view.state()).toMatchObject({ phase: 'succeeded', result })
    expect(toasts()).toMatchObject([{ tone: 'warning', sticky: true, title: `${label} — 결과를 확인하세요`, body }])
  })

  it('pending_is_queued', async () => {
    const track = heldReplies()
    stubApi({ [PAUSE]: reply(202, pending), [TRACK]: track.answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    await waitFor(() => expect(state().phase).toBe('queued'))
    expect(state().command).toEqual(pending)
    expect(toasts()).toEqual([])
    await track.next(paused)
  })

  it('invalidates_only_on_terminal', async () => {
    const watched = [qk.control.state, qk.overview, qk.commands.list({}, null), qk.orders.list({}, null)]
    for (const key of watched) qc.setQueryData(key, {})
    const invalidated = () => watched.filter((key) => qc.getQueryState(key)?.isInvalidated)
    const track = heldReplies()
    stubApi({ [PAUSE]: reply(202, pending), [TRACK]: track.answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    await track.next(running)
    await waitFor(() => expect(state().phase).toBe('running'))
    expect(invalidated()).toEqual([])

    await track.next(paused)
    await waitFor(() => expect(state().phase).toBe('succeeded'))
    expect(invalidated()).toEqual([qk.control.state, qk.overview, qk.commands.list({}, null)])
  })

  it('no_cache_write_before_terminal', async () => {
    const before = aControlState({ state: 'RUNNING' })
    qc.setQueryData(qk.control.state, before)
    const events: string[] = []
    const unsubscribe = qc.getQueryCache().subscribe((event) => events.push(event.type))
    const track = heldReplies()
    stubApi({ [PAUSE]: reply(202, pending), [TRACK]: track.answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    await track.next(running)
    await waitFor(() => expect(state().phase).toBe('running'))
    expect(events).toEqual([])
    await track.next(paused)
    await waitFor(() => expect(state().phase).toBe('succeeded'))
    // 끝난 뒤에도 화면이 값을 짐작해 쓰지 않는다. 다시 읽게 할 뿐이다.
    expect(qc.getQueryData(qk.control.state)).toBe(before)
    unsubscribe()
  })

  it('finishes_after_unmount', async () => {
    qc.setQueryData(qk.control.state, aControlState())
    const track = heldReplies()
    stubApi({ [PAUSE]: reply(202, pending), [TRACK]: track.answer })
    const { result, state, unmount } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    await waitFor(() => expect(state().phase).toBe('queued'))
    unmount()
    await track.next(paused)
    await waitFor(() => expect(toasts()).toMatchObject([{ title: '일시정지 완료' }]))
    expect(qc.getQueryState(qk.control.state)?.isInvalidated).toBe(true)
  })

  it.each([
    ['시간 초과', () => Promise.reject(new Error('unreachable')), true],
    ['없는 명령', () => apiError(404, 'not_found'), true],
    ['세션 만료', () => apiError(401, 'unauthenticated'), false],
  ])('lost_track_keeps_phase_and_warns: %s', async (name, answer, toasted) => {
    if (name === '시간 초과') vi.useFakeTimers()
    stubApi({ [PAUSE]: reply(202, running), [TRACK]: answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    if (name === '시간 초과') await act(() => vi.advanceTimersByTimeAsync(900_000))
    await waitFor(() => expect(state().refusal).not.toBeNull())
    expect(state()).toMatchObject({ phase: 'running', command: running, unconfirmed: false })
    expect(state().refusal?.message).toBe('결과 확인이 늦어지고 있습니다 — 활동 로그의 명령 이력에서 확인하세요')
    expect(toasts()).toMatchObject(toasted ? [{ tone: 'warning', link: { to: '/activity?tab=commands' } }] : [])
  })
})

describe('두 번 실행되지 않게', () => {
  it('double_click_sends_once', async () => {
    const stub = stubApi({ [PAUSE]: paused })
    const { result } = renderCommand('trading.pause')
    await act(() => Promise.all([result.current.submit(NOTHING), result.current.submit(NOTHING)]))
    await act(() => result.current.submit(NOTHING))
    expect(stub.calls).toHaveLength(1)
  })

  it.each([
    ['연결 실패', () => Promise.reject(new TypeError('network'))],
    ['원장 잠김', () => apiError(503, 'ledger_unavailable')],
    ['서버 종료 중', () => apiError(503, 'shutting_down')],
    ['서버 오류', () => apiError(500, 'internal_error')],
    ['읽지 못한 응답', () => reply(200, 'x', { 'Content-Type': 'application/json' })],
  ])('unconfirmed_keeps_key_and_body: %s', async (_, fail) => {
    vi.useFakeTimers()
    const stub = stubApi({ 'POST /api/control/kill': fail })
    const { result, state } = renderCommand('trading.kill')
    await act(() => result.current.submit({ path: {}, body: { reason_text: '처음' } }))
    expect(state()).toMatchObject({ phase: 'idle', unconfirmed: true, refusal: { kind: 'unconfirmed' } })

    // 스스로 다시 보내지 않고, 새 요청도 받지 않는다.
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    await act(() => result.current.submit({ path: {}, body: { reason_text: '다른 요청' } }))
    expect(stub.calls).toHaveLength(1)

    const kill = aCommandOut({
      type: 'trading.kill',
      result: { state: 'KILLED', cancel_requested: 0, cancel_confirmed: 0 },
    })
    stub.set('POST /api/control/kill', kill)
    await act(() => result.current.retry())
    const [first, second] = stub.calls
    expect(second?.headers.get('Idempotency-Key')).toBe(first?.headers.get('Idempotency-Key'))
    expect(second?.body).toEqual({ expect: { profile: 'sim-live' }, reason_text: '처음' })
    expect(state()).toMatchObject({ phase: 'succeeded', unconfirmed: false, refusal: null })
  })

  const keys = (stub: ReturnType<typeof stubApi>) => stub.calls.map((c) => c.headers.get('Idempotency-Key'))

  it.each([
    ['refused_gets_new_key', 422, 'validation_error'],
    ['key_reuse_gets_new_key', 409, 'idempotency_key_reuse'],
    ['trader_unavailable_gets_new_key', 503, 'trader_unavailable'],
  ])('%s', async (_, status, code) => {
    const stub = stubApi({ [PAUSE]: apiError(status, code) })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(state()).toMatchObject({ phase: 'idle', unconfirmed: false, refusal: { kind: 'refused' }, command: null })
    stub.set(PAUSE, paused)
    await act(() => result.current.submit(NOTHING))
    expect(new Set(keys(stub)).size).toBe(2)
    expect(state().phase).toBe('succeeded')
  })

  it.each([
    ['토큰', apiError(403, 'csrf_failed')],
    ['트레이더 무응답', apiError(503, 'trader_unavailable')],
  ])('retry_refused_at_door_keeps_key: %s', async (_, refused) => {
    const stub = stubApi({ [PAUSE]: apiError(503, 'ledger_unavailable') })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    stub.set(PAUSE, refused)
    await act(() => result.current.retry())
    expect(state()).toMatchObject({ unconfirmed: true, refusal: { kind: 'refused' } })

    // 내용을 보고 거절했다면 처음 것도 접수되지 않았다. 그때는 새 요청으로 시작한다.
    stub.set(PAUSE, apiError(422, 'validation_error'))
    await act(() => result.current.retry())
    expect(state().unconfirmed).toBe(false)
    stub.set(PAUSE, paused)
    await act(() => result.current.submit(NOTHING))
    const [first, second, third, fourth] = keys(stub)
    expect([second, third]).toEqual([first, first])
    expect(fourth).not.toBe(first)
  })

  it('retry_key_reuse_keeps_key', async () => {
    const stub = stubApi({ [PAUSE]: apiError(503, 'ledger_unavailable') })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    // 그 키의 행이 있다는 것은 처음 요청이 접수됐다는 뜻이다. 새 키로 보내면 두 번 실행된다.
    stub.set(PAUSE, apiError(409, 'idempotency_key_reuse'))
    await act(() => result.current.retry())
    expect(state()).toMatchObject({ unconfirmed: true, refusal: { kind: 'refused' } })
    await act(() => result.current.submit(NOTHING))
    await act(() => result.current.retry())
    expect(stub.calls).toHaveLength(3)
    expect(new Set(keys(stub)).size).toBe(1)
  })

  it('resent_success_may_be_the_earlier_one', async () => {
    const stub = stubApi({ [PAUSE]: apiError(503, 'ledger_unavailable') })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    // 서버는 같은 키에 앞서 끝난 행을 돌려준다. 지금 막 멈췄다고 읽히면 안 된다.
    stub.set(PAUSE, paused)
    await act(() => result.current.retry())
    expect(toasts()).toMatchObject([
      { tone: 'good', title: '일시정지 완료', body: '거래 상태: 일시정지 — 앞서 보낸 요청의 결과일 수 있습니다' },
    ])
    act(() => result.current.reset())
    await act(() => result.current.submit(NOTHING))
    expect(state().phase).toBe('succeeded')
    expect(toasts().at(-1)?.body).toBe('거래 상태: 일시정지')
  })

  it('unconfirmed_stays_true_while_resending', async () => {
    const answer = heldReplies()
    const stub = stubApi({ [PAUSE]: apiError(500, 'internal_error') })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    stub.set(PAUSE, answer.answer)
    act(() => void result.current.retry())
    expect(state()).toMatchObject({ phase: 'submitting', unconfirmed: true, refusal: null })
    act(() => void result.current.retry())
    await answer.next(paused)
    await waitFor(() => expect(state().phase).toBe('succeeded'))
    expect(stub.calls).toHaveLength(2)
  })

  it('programming_error_is_logged', async () => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => {})
    const stub = stubApi({})
    const { result, state } = renderCommand('trading.resume')
    await act(() => result.current.submit(NOTHING))
    expect(stub.calls).toEqual([])
    expect(log).toHaveBeenCalledTimes(1)
    expect(String(log.mock.calls[0]?.[0])).toContain('trading.resume: expectVersion이 없습니다')
    expect(state()).toMatchObject({ phase: 'idle', unconfirmed: true })
  })

  it('retry_without_unconfirmed_does_nothing', async () => {
    const stub = stubApi({ [PAUSE]: apiError(422, 'validation_error') })
    const { result } = renderCommand('trading.pause')
    await act(() => result.current.retry())
    expect(stub.calls).toEqual([])
    await act(() => result.current.submit(NOTHING))
    await act(() => result.current.retry())
    expect(stub.calls).toHaveLength(1)
  })

  it('late_refusal_does_not_change_key_of_new_attempt', async () => {
    const held = heldReplies()
    const stub = stubApi({ [PAUSE]: held.answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    act(() => result.current.reset())
    act(() => void result.current.submit(NOTHING))
    await held.next(apiError(422, 'validation_error'))
    expect(state()).toMatchObject({ phase: 'submitting', refusal: null })

    await held.next(apiError(500, 'internal_error'))
    await waitFor(() => expect(state().unconfirmed).toBe(true))
    stub.set(PAUSE, paused)
    await act(() => result.current.retry())
    const [first, second, third] = keys(stub)
    expect(second).not.toBe(first)
    expect(third).toBe(second)
  })

  it('reset_detaches_running_attempt', async () => {
    const track = heldReplies()
    const stub = stubApi({ [PAUSE]: reply(202, pending), [TRACK]: track.answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    await waitFor(() => expect(state().phase).toBe('queued'))
    act(() => result.current.reset())
    expect(state().phase).toBe('idle')

    // 앞의 명령은 끝까지 추적해 알리지만, 새로 시작한 화면을 덮어쓰지 않는다.
    await track.next(paused)
    await waitFor(() => expect(toasts()).toMatchObject([{ title: '일시정지 완료' }]))
    expect(state()).toMatchObject({ phase: 'idle', command: null })
    stub.set(PAUSE, paused)
    await act(() => result.current.submit(NOTHING))
    const sent = stub.callsTo(PAUSE).map((c) => c.headers.get('Idempotency-Key'))
    expect(new Set(sent).size).toBe(2)
  })

  it('type_change_starts_over', async () => {
    stubApi({ 'POST /api/risk/blocks': apiError(500, 'internal_error') })
    const { result, state, rerender } = renderCommand<'symbol.block' | 'symbol.unblock'>('symbol.block')
    await act(() => result.current.submit({ path: {}, body: { symbol: '005930', scope: 'ALL' } }))
    expect(state().unconfirmed).toBe(true)
    rerender({ type: 'symbol.unblock' })
    expect(state()).toMatchObject({ phase: 'idle', unconfirmed: false, refusal: null })
  })
})

describe('보여 줄 화면이 없을 때', () => {
  const HISTORY = '/activity?tab=commands'

  it.each([
    ['거절', apiError(422, 'validation_error'), '일시정지: 입력값을 확인하세요', undefined],
    [
      '접수를 모름',
      apiError(500, 'internal_error'),
      '일시정지: 서버 오류가 발생했습니다 — 요청이 접수됐는지 확인하지 못했습니다',
      HISTORY,
    ],
  ])('refusal_after_leaving_toasts: %s', async (_, refused, title, to) => {
    const held = heldReplies()
    stubApi({ [PAUSE]: held.answer })
    const { result, unmount } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    unmount()
    expect(toasts()).toEqual([])
    await held.next(refused)
    await waitFor(() => expect(toasts()).toHaveLength(1))
    expect(toasts()[0]).toMatchObject({ tone: 'serious', title })
    expect(toasts()[0]?.link?.to).toBe(to)
  })

  it('session_refusal_after_leaving_is_silent', async () => {
    const held = heldReplies()
    stubApi({ [PAUSE]: held.answer })
    const { result, unmount } = renderCommand('trading.pause')
    let after: CommandState<'trading.pause'> | undefined
    act(() => void result.current.submit(NOTHING).then((s) => (after = s)))
    unmount()
    // 로그인 화면으로 가면서 사라진 것이다. 처음 보낸 것이 접수되지 않았으니 덧붙일 말도 없다.
    await held.next(apiError(401, 'unauthenticated'))
    await waitFor(() => expect(after?.refusal?.kind).toBe('session'))
    expect(toasts()).toEqual([])
  })

  it('leaving_unconfirmed_warns_once', async () => {
    stubApi({ [PAUSE]: apiError(500, 'internal_error') })
    const { result, state, unmount } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(state().unconfirmed).toBe(true)
    expect(toasts()).toEqual([])
    unmount()
    expect(toasts()).toMatchObject([
      {
        tone: 'serious',
        title: '요청이 접수됐는지 확인하지 못했습니다 — 명령 이력을 확인하세요',
        body: '일시정지',
        link: { to: HISTORY },
        count: 1,
      },
    ])
  })

  it('leaving_while_resending_still_says_unknown', async () => {
    const stub = stubApi({ [PAUSE]: apiError(500, 'internal_error') })
    const { result, unmount } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    const held = heldReplies()
    stub.set(PAUSE, held.answer)
    act(() => void result.current.retry())
    unmount()
    expect(toasts()).toEqual([])
    // 다시 보낸 것은 문 앞에서 막혔다. 처음 보낸 것의 행방을 아는 사람은 아직 없다.
    await held.next(apiError(401, 'unauthenticated'))
    await waitFor(() => expect(toasts()).toHaveLength(1))
    expect(toasts()[0]).toMatchObject({ tone: 'serious', link: { to: HISTORY } })
    expect(toasts()[0]?.title).toContain('요청이 접수됐는지 확인하지 못했습니다')
  })

  it('refusal_of_detached_attempt_toasts', async () => {
    const held = heldReplies()
    stubApi({ [PAUSE]: held.answer })
    const { result, state } = renderCommand('trading.pause')
    act(() => void result.current.submit(NOTHING))
    act(() => result.current.reset())
    await held.next(apiError(422, 'validation_error'))
    await waitFor(() => expect(toasts()).toMatchObject([{ title: '일시정지: 입력값을 확인하세요' }]))
    expect(state().refusal).toBeNull()
  })

  it('shown_refusal_does_not_toast', async () => {
    stubApi({ [PAUSE]: apiError(422, 'validation_error') })
    const { result, state, unmount } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(state().refusal?.kind).toBe('refused')
    unmount()
    expect(toasts()).toEqual([])
  })
})

describe('보낼 수 없을 때', () => {
  it('profile_409_sets_lock', async () => {
    stubApi({ [PAUSE]: apiError(409, 'expectation_failed') })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(runtime.get().lock).toBe('profile_mismatch')
    expect(state()).toMatchObject({ phase: 'idle', refusal: { kind: 'locked' } })
    expect(result.current.blocked).toBe('서버 구성이 화면과 다릅니다 — 새로 고침하세요')
  })

  it('csrf_refusal_rereads_session', async () => {
    const queryFn = vi.fn(() => Promise.resolve(null))
    const unsubscribe = new QueryObserver(qc, { queryKey: qk.auth.session, queryFn }).subscribe(() => {})
    await waitFor(() => expect(queryFn).toHaveBeenCalledTimes(1))
    stubApi({ [PAUSE]: apiError(403, 'csrf_failed') })
    const { result, state } = renderCommand('trading.pause')
    await act(() => result.current.submit(NOTHING))
    expect(state().refusal?.message).toBe('보안 토큰이 맞지 않습니다 — 다시 시도하세요')
    expect(queryFn).toHaveBeenCalledTimes(2)
    unsubscribe()
  })

  it('blocked_when_locked', async () => {
    const stub = stubApi({})
    const { result, state } = renderCommand('trading.pause')
    expect(result.current.blocked).toBeNull()
    act(() => setLock('version_skew'))
    expect(result.current.blocked).toBe('서버 구성이 화면과 다릅니다 — 새로 고침하세요')
    await act(() => result.current.submit(NOTHING))
    expect(stub.calls).toEqual([])
    expect(state().phase).toBe('idle')
  })

  it.each([
    ['화면 잠금', () => act(() => setLock('version_skew'))],
    ['트레이더 무응답', () => setServerNow(NOW, { trader: aTickTrader({ status: 'down', age_s: 60 }) })],
  ])('blocked_retry_keeps_unconfirmed_request: %s', async (_, block) => {
    const stub = stubApi({ 'POST /api/agent/run-now': apiError(500, 'internal_error') })
    const { result, state } = renderCommand('agent.run_now')
    await act(() => result.current.submit(NOTHING))
    block()
    await act(() => result.current.retry())
    expect(stub.calls).toHaveLength(1)
    expect(state()).toMatchObject({ unconfirmed: true, refusal: { kind: 'unconfirmed' } })
  })

  it.each([
    ['ok', null, null],
    ['degraded', null, null],
    ['down', null, '트레이더 응답 없음'],
    ['stopped', null, '트레이더 응답 없음'],
    ['starting', null, '트레이더 시작 중'],
    ['stopped', 'sim_finished', '시뮬레이션 종료'],
  ] as const)('blocked_risk_increasing_when_trader_down: %s %s', async (status, detail, reason) => {
    const stub = stubApi({ 'POST /api/agent/run-now': aCommandOut({ result: { run_id: 'run:1' } }) })
    const { result } = renderCommand('agent.run_now')
    setServerNow(NOW, { trader: aTickTrader({ status, detail }) })
    expect(result.current.blocked).toBe(reason)
    await act(() => result.current.submit(NOTHING))
    expect(stub.calls).toHaveLength(reason === null ? 1 : 0)
  })

  it('not_blocked_before_first_tick', () => {
    expect(renderCommand('trading.resume').result.current.blocked).toBeNull()
  })

  it.each(['trading.kill', 'trading.pause', 'trading.flatten', 'order.cancel_all', 'approval.decide'] as const)(
    'kill_not_blocked_when_trader_down: %s',
    (type) => {
      const { result } = renderCommand(type)
      setServerNow(NOW, { trader: aTickTrader({ status: 'down', age_s: 60 }) })
      expect(result.current.blocked).toBeNull()
    },
  )
})

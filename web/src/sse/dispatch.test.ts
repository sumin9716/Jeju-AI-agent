import { type QueryClient, QueryObserver } from '@tanstack/react-query'
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { qk } from '../api/keys.ts'
import { SSE_INVALIDATE_WINDOW_FAST_MS, SSE_INVALIDATE_WINDOW_MS } from '../config.ts'
import { getServerClock } from '../lib/clock.ts'
import { runtime, setBootMeta } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { useToasts } from '../lib/toast.ts'
import { aControlState } from '../test/fixtures/entities.ts'
import { eventOf, frameData, helloOf, tickOf } from '../test/fixtures/frames.ts'
import { META, SESSION } from '../test/fixtures/meta.ts'
import { makeTestQueryClient } from '../test/render.tsx'
import { clearLiveEvents, useLiveEvents } from './activity.ts'
import type { StreamHandlers } from './controller.ts'
import { createDispatcher } from './dispatch.ts'
import type { EventOut, QuoteFrame, TickFrame } from './frames.ts'
import { clearQuotes, useQuote } from './quotes.ts'
import { TOPICS } from './topics.ts'

/** 무효화를 지켜볼 조회. 등급과 접두사가 고루 섞여 있다. */
const WATCHED = {
  overview: qk.overview,
  orders: qk.orders.list({}, null),
  intents: qk.intents.list({}, null),
  positions: qk.positions.list(false),
  'risk/status': qk.risk.status,
  'risk/blocks': qk.risk.blocks(),
  control: qk.control.state,
  settings: qk.settings.runtime,
  'market/quotes': qk.market.quotes(['005930']),
  'market/calendar': qk.market.calendar(2026),
  events: qk.events.list({}, null),
  session: qk.auth.session,
  meta: qk.meta,
}
type WatchedName = keyof typeof WATCHED
const LEDGER = Object.keys(WATCHED).filter((name) => name !== 'session' && name !== 'meta') as WatchedName[]

let qc: QueryClient
let handlers: StreamHandlers
const onSessionExpired = vi.fn()

beforeEach(() => {
  vi.useFakeTimers()
  setBootMeta(META)
  qc = makeTestQueryClient()
  for (const key of Object.values(WATCHED)) qc.setQueryData(key, {})
  qc.setQueryData(qk.auth.session, SESSION)
  qc.setQueryData(qk.control.state, aControlState({ version: 3 }))
  onSessionExpired.mockReset()
  handlers = createDispatcher(qc, { onSessionExpired })
})

afterEach(() => {
  act(() => {
    clearLiveEvents()
    clearQuotes()
  })
  qc.clear()
  vi.useRealTimers()
})

function invalidated(): WatchedName[] {
  const names = Object.keys(WATCHED) as WatchedName[]
  return names.filter((name) => qc.getQueryState(WATCHED[name])?.isInvalidated === true)
}

function send(over: Partial<EventOut>, replay = false): void {
  handlers.onEvent(eventOf(over.id ?? 1043, over), { replay })
}

function tick(over: Partial<TickFrame> = {}): void {
  act(() => handlers.onTick(tickOf(over)))
}

const toasts = () => renderHook(() => useToasts()).result.current

describe('토픽 묶음', () => {
  beforeEach(() => tick())

  it('topics_coalesced_into_one_flush', () => {
    const calls = vi.spyOn(qc, 'invalidateQueries')
    send({ id: 1, topic: 'order' })
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS - 1)
    send({ id: 2, topic: 'order' })
    send({ id: 3, topic: 'intent' })
    expect(invalidated()).toEqual([])

    // 창은 첫 이벤트가 열었다. 뒤에 온 이벤트가 미루지 않는다.
    vi.advanceTimersByTime(1)
    expect(invalidated()).toEqual(['overview', 'orders', 'intents', 'positions', 'risk/status'])
    const prefixes = calls.mock.calls.map(([filters]) => JSON.stringify(filters?.queryKey))
    expect(new Set(prefixes).size).toBe(prefixes.length)

    calls.mockClear()
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS * 5)
    expect(calls).not.toHaveBeenCalled()

    // 다음 이벤트는 새 창을 열고, 앞 창의 토픽을 끌고 오지 않는다.
    send({ id: 4, topic: 'trading' })
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS)
    expect(invalidated()).toContain('settings')
    expect(calls.mock.calls.map(([filters]) => filters?.queryKey)).not.toContainEqual(['orders'])
  })

  it('overlapping_topics_refetch_active_query_once', () => {
    const queryFn = vi.fn(() => new Promise<never>(() => {}))
    const observer = new QueryObserver(qc, { queryKey: qk.risk.status, queryFn, staleTime: Infinity })
    const unsubscribe = observer.subscribe(() => {})
    send({ id: 1, topic: 'order' })
    send({ id: 2, topic: 'risk' })
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS)
    expect(queryFn).toHaveBeenCalledTimes(1)
    unsubscribe()
  })

  it.each(['virtual', 'scaled'] as const)('fast_window_when_clock_not_system: %s', (clock_kind) => {
    tick({ clock_kind, clock_speed: '60' })
    send({ topic: 'order' })
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_FAST_MS - 1)
    expect(invalidated()).toEqual([])
    vi.advanceTimersByTime(1)
    expect(invalidated()).toContain('orders')
  })

  it('unknown_topic_invalidates_everything', () => {
    send({ topic: 'brand_new' })
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS)
    expect(invalidated()).toEqual(LEDGER)
  })

  it('events_key_never_invalidated', () => {
    for (const [i, topic] of TOPICS.entries()) send({ id: i + 1, topic })
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS)
    expect(invalidated()).toEqual(LEDGER.filter((name) => name !== 'events'))
  })
})

describe('hello', () => {
  it('matching_hello_does_not_lock', () => {
    handlers.onHello(helloOf())
    expect(runtime.get().lock).toBeNull()
  })

  it.each([{ build_id: 'next' }, { contract_version: '1.2.0' }, { build_id: 'next', profile: 'mock-live' }])(
    'hello_build_mismatch_locks: %j',
    (over) => {
      handlers.onHello(helloOf(over))
      expect(runtime.get().lock).toBe('version_skew')
    },
  )

  it.each([{ profile: 'mock-live' }, { env: 'mock' }, { trading_mode: 'paper' }] as const)(
    'hello_profile_mismatch_locks: %j',
    (over) => {
      handlers.onHello(helloOf(over))
      expect(runtime.get().lock).toBe('profile_mismatch')
    },
  )
})

describe('tick과 quote', () => {
  it('tick_updates_clock_and_runtime', () => {
    const down = frameData<TickFrame>('tick_trader_down')
    act(() => handlers.onTick(down))
    expect(getServerClock()).toMatchObject({
      nowMs: Date.UTC(2026, 11, 23, 0, 10, 45),
      clockKind: 'system',
      phase: 'CONTINUOUS',
    })
    expect(runtime.get().trader).toEqual(down.trader)
    expect(runtime.get().tradingState).toEqual({ state: 'RUNNING', version: 3 })
  })

  it('tick_state_version_change_invalidates_control', () => {
    tick({ trading_state: { state: 'RUNNING', version: 3 } })
    tick({ trading_state: null })
    expect(invalidated()).toEqual([])
    tick({ trading_state: { state: 'PAUSED', version: 4 } })
    expect(invalidated()).toEqual(['control'])
  })

  it('tick_does_not_restart_refetch_in_flight', () => {
    const queryFn = vi.fn(() => new Promise<Schemas['ControlStateOut']>(() => {}))
    const observer = new QueryObserver(qc, { queryKey: qk.control.state, queryFn, staleTime: Infinity })
    const unsubscribe = observer.subscribe(() => {})
    for (let i = 0; i < 3; i += 1) tick({ trading_state: { state: 'PAUSED', version: 4 } })
    expect(queryFn).toHaveBeenCalledTimes(1)
    unsubscribe()
  })

  it('tick_leaves_control_state_without_data_to_polling', async () => {
    qc.removeQueries({ queryKey: qk.control.state })
    tick({ trading_state: { state: 'PAUSED', version: 4 } })
    expect(qc.getQueryState(qk.control.state)).toBeUndefined()

    // 읽지 못하고 있는 조회를 틱마다 되풀이하면 아픈 서버를 매초 두드린다.
    const queryFn = vi.fn(() => Promise.reject(new Error('원장 잠김')))
    const unsubscribe = new QueryObserver(qc, { queryKey: qk.control.state, queryFn }).subscribe(() => {})
    await vi.advanceTimersByTimeAsync(0)
    tick({ trading_state: { state: 'PAUSED', version: 4 } })
    expect(queryFn).toHaveBeenCalledTimes(1)
    unsubscribe()
  })

  it('quote_frame_reaches_store_and_stop_clears_it', () => {
    const { result } = renderHook(() => useQuote('000660'))
    act(() => handlers.onQuote(frameData<QuoteFrame>('quote')))
    expect(result.current?.last).toBe(182_300)
    act(() => handlers.onPhase('recovering', 0))
    expect(result.current?.last).toBe(182_300)
    act(() => handlers.onPhase('stopped', 0))
    expect(result.current).toBeUndefined()
  })
})

describe('이벤트 토스트', () => {
  it.each([
    ['debug', null],
    ['info', null],
    ['notice', null],
    ['warning', 'warning'],
    ['error', 'serious'],
    ['critical', 'critical'],
  ] as const)('warning_event_toasts_summary: %s', (severity, tone) => {
    send({ severity, topic: 'broker', type: 'broker.token_refresh_failed', summary_ko: '토큰 갱신 실패' })
    const shown = toasts().map(({ tone: t, title, link }) => ({ tone: t, title, link }))
    expect(shown).toEqual(
      tone === null
        ? []
        : [{ tone, title: '토큰 갱신 실패', link: { label: '자세히', to: '/system?tab=broker' } }],
    )
  })

  it.each([
    ['order', '/orders'],
    ['intent', '/orders'],
    ['fill', '/orders'],
    ['risk', '/risk'],
    ['trading', '/risk'],
    ['approval', '/risk'],
    ['reconcile', '/system?tab=reconcile'],
    ['conformance', '/system?tab=broker'],
    ['market', '/market'],
    ['agent', '/activity'],
    ['brand_new', '/activity'],
  ])('toast_links_to_screen_of_topic: %s', (topic, to) => {
    send({ severity: 'warning', topic })
    expect(toasts()[0]?.link?.to).toBe(to)
  })

  it('same_type_collapses_into_one_toast', () => {
    send({ id: 1, severity: 'warning', type: 'risk.limit_near', topic: 'risk' })
    send({ id: 2, severity: 'warning', type: 'risk.limit_near', topic: 'risk' })
    send({ id: 3, severity: 'warning', type: 'broker.slow', topic: 'broker' })
    expect(toasts().map((t) => t.count)).toEqual([2, 1])
  })

  it.each(['info', 'warning'] as const)('approval_request_is_info_toast: %s', (severity) => {
    send({ type: 'approval.requested', topic: 'approval', severity, summary_ko: '승인 12번 요청' })
    expect(toasts()).toMatchObject([{ tone: 'info', title: '승인 12번 요청', link: { to: '/risk' } }])
  })

  it('replayed_events_do_not_toast', () => {
    send({ id: 1, severity: 'critical' }, true)
    send({ id: 2, type: 'approval.requested', topic: 'approval' }, true)
    expect(toasts()).toEqual([])
  })
})

describe('동기화와 수명', () => {
  it('reset_clears_buffer_and_resets_queries_except_auth_meta', () => {
    const { result } = renderHook(() => useLiveEvents())
    send({ id: 1, topic: 'order' })
    act(() => vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_FAST_MS))
    expect(result.current).toHaveLength(1)
    send({ id: 2, topic: 'order' })

    const calls = vi.spyOn(qc, 'invalidateQueries')
    act(() => handlers.resetCaches('epoch_changed'))
    expect(result.current).toEqual([])
    for (const name of LEDGER) expect(qc.getQueryData(WATCHED[name]), name).toBeUndefined()
    expect(qc.getQueryData(qk.auth.session)).toEqual(SESSION)
    expect(qc.getQueryData(qk.meta)).toEqual({})
    expect(toasts()).toMatchObject([{ tone: 'info', title: '서버와 다시 동기화했습니다' }])

    // 버린 원장의 이벤트가 모아 둔 무효화는 함께 버린다.
    act(() => vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_FAST_MS))
    expect(calls).not.toHaveBeenCalled()
  })

  it('reset_forgets_quotes_of_old_ledger', () => {
    const { result } = renderHook(() => useQuote('000660'))
    act(() => handlers.onQuote(frameData<QuoteFrame>('quote')))
    expect(result.current?.last).toBe(182_300)
    act(() => handlers.resetCaches('epoch_changed'))
    expect(result.current).toBeUndefined()
  })

  it('invalidate_all_keeps_data_and_session', () => {
    handlers.invalidateAll()
    expect(invalidated()).toEqual(LEDGER)
    expect(qc.getQueryData(qk.control.state)).toEqual(aControlState({ version: 3 }))
  })

  it.each(['recovering', 'backoff', 'stopped', 'capped'] as const)('leaving_live_invalidates_fast_queries: %s', (next) => {
    handlers.onPhase('connecting', 0)
    handlers.onPhase('live', 0)
    expect(invalidated()).toEqual([])
    handlers.onPhase(next, 1)
    expect(runtime.get().stream).toEqual({ phase: next, attempt: 1 })
    expect(invalidated()).toEqual(['overview', 'positions', 'risk/status', 'control', 'market/quotes'])
  })

  it('phase_changes_outside_live_do_not_refetch', () => {
    for (const phase of ['connecting', 'recovering', 'backoff', 'connecting', 'stopped'] as const) {
      handlers.onPhase(phase, 0)
    }
    expect(invalidated()).toEqual([])
  })

  it('sim_finished_event_marks', () => {
    expect(runtime.get().simFinished).toBe(false)
    send({ type: 'system.sim_finished', topic: 'system' })
    expect(runtime.get().simFinished).toBe(true)
  })

  it('session_expired_is_forwarded', () => {
    handlers.onSessionExpired()
    expect(onSessionExpired).toHaveBeenCalledTimes(1)
  })
})

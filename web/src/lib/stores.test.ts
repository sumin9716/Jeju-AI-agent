import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { TOAST_COLLAPSE_MS } from '../config.ts'
import { frameData, tickOf } from '../test/fixtures/frames.ts'
import { META } from '../test/fixtures/meta.ts'
import { applyTick, getServerClock, getServerNow, resetClock } from './clock.ts'
import {
  applyTickStatus,
  getBootMeta,
  isStreamLive,
  isTraderAlive,
  isTraderResponding,
  markSimFinished,
  runtime,
  setBootMeta,
  setLock,
  setStreamPhase,
} from './runtime.ts'
import type { Schemas } from './schema.ts'
import { createStore } from './store.ts'
import { clearToasts, dismissToast, pushToast, type Toast, useToasts } from './toast.ts'

beforeEach(() => {
  vi.useFakeTimers()
})
afterEach(() => {
  vi.useRealTimers()
})

function toastsNow(): readonly Toast[] {
  const { result, unmount } = renderHook(() => useToasts())
  const list = result.current
  unmount()
  return list
}

it('store_notifies_only_on_change', () => {
  const store = createStore({ n: 1 })
  const seen = vi.fn()
  const stop = store.subscribe(seen)
  const same = store.get()
  store.set(same)
  expect(seen).not.toHaveBeenCalled()
  store.set((s) => ({ n: s.n + 1 }))
  expect(seen).toHaveBeenCalledTimes(1)
  expect(store.get()).toEqual({ n: 2 })
  stop()
  store.set({ n: 9 })
  expect(seen).toHaveBeenCalledTimes(1)
})

it('apply_tick_updates_clock', () => {
  expect(getServerNow()).toBeNull()
  applyTick(tickOf({ clock_kind: 'scaled', clock_speed: '10' }))
  expect(getServerClock()).toEqual({
    nowMs: Date.parse('2026-12-23T00:10:02Z'),
    clockKind: 'scaled',
    clockSpeed: '10',
    tradeDate: '2026-12-23',
    phase: 'CONTINUOUS',
  })
  // 읽을 수 없는 시각은 버린다. 시계가 NaN이 되면 화면 전체의 나이 표시가 깨진다.
  applyTick(tickOf({ now: '엉뚱한 글자' }))
  expect(getServerNow()).toBe(Date.parse('2026-12-23T00:10:02Z'))
  resetClock()
  expect(getServerNow()).toBeNull()
})

it('no_interpolation_between_ticks', () => {
  applyTick(tickOf())
  const before = getServerNow()
  vi.advanceTimersByTime(60_000)
  expect(getServerNow()).toBe(before)
})

it('lock_is_sticky', () => {
  setLock('profile_mismatch')
  setLock('version_skew')
  expect(runtime.get().lock).toBe('profile_mismatch')
})

it('boot_meta_is_required', () => {
  expect(() => getBootMeta()).toThrow('boot meta not loaded')
  setBootMeta(META)
  expect(getBootMeta()).toEqual(META)
})

it('stream_live_only_in_live_phase', () => {
  for (const phase of ['idle', 'connecting', 'recovering', 'backoff', 'capped', 'expired', 'stopped'] as const) {
    setStreamPhase(phase)
    expect(isStreamLive(), phase).toBe(false)
  }
  setStreamPhase('live')
  expect(isStreamLive()).toBe(true)
  setStreamPhase('backoff', 3)
  expect(runtime.get().stream).toEqual({ phase: 'backoff', attempt: 3 })
})

it('is_trader_alive_matrix', () => {
  // [명령을 받을 수 있다, 신호가 오고 있다]
  const expected: Record<Schemas['ComponentStatus'], [boolean, boolean]> = {
    ok: [true, true],
    degraded: [true, true],
    starting: [false, true],
    down: [false, false],
    stopping: [false, false],
    stopped: [false, false],
    disabled: [false, false],
  }
  for (const [status, answers] of Object.entries(expected)) {
    const trader = { status: status as Schemas['ComponentStatus'], age_s: 1, detail: null }
    expect([isTraderAlive(trader), isTraderResponding(trader)], status).toEqual(answers)
  }
  expect(isTraderAlive(null)).toBe(false)
})

it('tick_status_keeps_references_when_unchanged', () => {
  applyTickStatus(tickOf())
  const first = runtime.get()
  applyTickStatus(tickOf({ now: '2026-12-23T00:10:03Z' }))
  expect(runtime.get()).toBe(first)
  applyTickStatus(tickOf({ trading_state: { state: 'PAUSED', version: 4 } }))
  expect(runtime.get().tradingState).toEqual({ state: 'PAUSED', version: 4 })
  expect(runtime.get().trader).toBe(first.trader)
  // 상태가 같아도 버전이 오르면 바뀐 것이다(풀었다가 다시 멈춘 경우).
  applyTickStatus(tickOf({ trading_state: { state: 'PAUSED', version: 6 } }))
  expect(runtime.get().tradingState).toEqual({ state: 'PAUSED', version: 6 })
})

it('sim_finished_from_tick_detail', () => {
  applyTickStatus(tickOf())
  expect(runtime.get().simFinished).toBe(false)
  applyTickStatus(frameData<Schemas['TickFrame']>('tick_sim_finished'))
  expect(runtime.get().simFinished).toBe(true)
  // 다음 날이 시작되면 트레이더가 다시 정상 틱을 보낸다.
  applyTickStatus(tickOf())
  expect(runtime.get().simFinished).toBe(false)
  markSimFinished()
  expect(runtime.get().simFinished).toBe(true)
})

it('toast_collapse_increments_count', () => {
  const first = pushToast({ tone: 'warning', title: '한도 주의', collapseKey: 'risk.limit' })
  const second = pushToast({ tone: 'warning', title: '한도 주의', collapseKey: 'risk.limit' })
  expect(second).toBe(first)
  expect(toastsNow()).toMatchObject([{ id: first, count: 2 }])
  // 다른 키와 키 없는 토스트는 겹치지 않는다.
  pushToast({ tone: 'warning', title: '한도 주의', collapseKey: 'other' })
  pushToast({ tone: 'info', title: '알림' })
  pushToast({ tone: 'info', title: '알림' })
  expect(toastsNow()).toHaveLength(4)
  vi.advanceTimersByTime(TOAST_COLLAPSE_MS)
  expect(pushToast({ tone: 'warning', title: '한도 주의', collapseKey: 'risk.limit' })).not.toBe(first)
})

it('toast_collapse_never_swallows_a_worse_one', () => {
  const mild = pushToast({ tone: 'warning', title: '연결 불안정', collapseKey: 'broker.link' })
  const worse = pushToast({ tone: 'critical', title: '연결 끊김', collapseKey: 'broker.link' })
  expect(worse).not.toBe(mild)
  expect(toastsNow().map((t) => [t.title, t.sticky])).toEqual([
    ['연결 불안정', false],
    ['연결 끊김', true],
  ])
})

it('serious_toast_is_sticky', () => {
  const sticky: Record<Toast['tone'], boolean> = {
    good: false,
    info: false,
    neutral: false,
    warning: false,
    serious: true,
    critical: true,
  }
  for (const [tone, expected] of Object.entries(sticky)) {
    clearToasts()
    pushToast({ tone: tone as Toast['tone'], title: tone })
    expect(toastsNow()[0]?.sticky, tone).toBe(expected)
  }
  clearToasts()
  pushToast({ tone: 'critical', title: '한 번만', sticky: false })
  expect(toastsNow()[0]?.sticky).toBe(false)
})

it('toast_dismiss_removes_one', () => {
  const { result } = renderHook(() => useToasts())
  let first = 0
  act(() => {
    first = pushToast({ tone: 'info', title: '하나' })
    pushToast({ tone: 'info', title: '둘' })
  })
  expect(result.current.map((t) => t.title)).toEqual(['하나', '둘'])
  act(() => dismissToast(first))
  expect(result.current.map((t) => t.title)).toEqual(['둘'])
  const before = result.current
  act(() => dismissToast(first))
  expect(result.current).toBe(before)
})

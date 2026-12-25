/**
 * 서버 시계. 화면의 "지금"은 언제나 마지막 틱의 `now`다.
 * 틱 사이를 보간하지 않는다. 배속·가상 시계에서는 벽시계로 채운 값이 틀리기 때문이다.
 */
import type { Dec } from './format.ts'
import type { Schemas } from './schema.ts'
import { createStore, useStore } from './store.ts'
import { type IsoDate, parseInstant } from './time.ts'

export interface ServerClock {
  /** 첫 틱 전에는 null. */
  nowMs: number | null
  clockKind: Schemas['ClockKind'] | null
  clockSpeed: Dec | null
  tradeDate: IsoDate | null
  phase: Schemas['SessionPhase'] | null
}

const EMPTY: ServerClock = { nowMs: null, clockKind: null, clockSpeed: null, tradeDate: null, phase: null }
const clock = createStore<ServerClock>(EMPTY)

export function applyTick(t: Schemas['TickFrame']): void {
  const nowMs = parseInstant(t.now)
  if (Number.isNaN(nowMs)) return
  clock.set({ nowMs, clockKind: t.clock_kind, clockSpeed: t.clock_speed, tradeDate: t.trade_date, phase: t.phase })
}

export function resetClock(): void {
  clock.set(EMPTY)
}

export function useServerClock(): ServerClock {
  return useStore(clock, (s) => s)
}

export function getServerClock(): ServerClock {
  return clock.get()
}

/** 서버의 지금(epoch ms). 초마다 다시 그려야 하는 컴포넌트만 쓴다. */
export function useServerNow(): number | null {
  return useStore(clock, (s) => s.nowMs)
}

export function getServerNow(): number | null {
  return clock.get().nowMs
}

/** 벽시계. 세션 만료처럼 서버도 벽시계로 재는 값에만 쓴다. */
export function wallNowMs(): number {
  return Date.now()
}

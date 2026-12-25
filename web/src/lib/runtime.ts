/**
 * 부팅 메타, 잠금, 스트림·트레이더 상태. 쓰는 쪽은 `sse/`와 `auth/`이고 읽는 쪽은 전부다.
 * 조회 캐시와 달리 서버가 밀어 준 휘발 상태라 외부 저장소에 둔다.
 */
import type { Schemas } from './schema.ts'
import { createStore, type Store, useStore } from './store.ts'

export type LockReason = 'version_skew' | 'profile_mismatch'
export type StreamPhase = 'idle' | 'connecting' | 'live' | 'recovering' | 'backoff' | 'capped' | 'expired' | 'stopped'

export interface RuntimeState {
  meta: Schemas['MetaOut'] | null
  lock: LockReason | null
  stream: { phase: StreamPhase; attempt: number }
  trader: Schemas['TickTraderOut'] | null
  tradingState: Schemas['TickTradingStateOut'] | null
  simFinished: boolean
  approvalTrayOpen: boolean
}

const INITIAL: RuntimeState = {
  meta: null,
  lock: null,
  stream: { phase: 'idle', attempt: 0 },
  trader: null,
  tradingState: null,
  simFinished: false,
  approvalTrayOpen: false,
}

export const runtime: Store<RuntimeState> = createStore(INITIAL)

export function useRuntime<S>(selector: (s: RuntimeState) => S): S {
  return useStore(runtime, selector)
}

function patch(part: Partial<RuntimeState>): void {
  runtime.set((s) => ({ ...s, ...part }))
}

export function setBootMeta(m: Schemas['MetaOut']): void {
  patch({ meta: m })
}

/** 모드를 모르면 동작하지 않는다: 메타 없이 불리면 던진다. */
export function getBootMeta(): Schemas['MetaOut'] {
  const { meta } = runtime.get()
  if (meta === null) throw new Error('boot meta not loaded')
  return meta
}

/** 한 번 걸리면 새로 고칠 때까지 풀리지 않는다. 뒤의 호출은 무시한다(처음 사유가 원인이다). */
export function setLock(r: LockReason): void {
  if (runtime.get().lock === null) patch({ lock: r })
}

export function setStreamPhase(p: StreamPhase, attempt = 0): void {
  const { stream } = runtime.get()
  if (stream.phase !== p || stream.attempt !== attempt) patch({ stream: { phase: p, attempt } })
}

export function isStreamLive(): boolean {
  return runtime.get().stream.phase === 'live'
}

function sameTrader(a: Schemas['TickTraderOut'] | null, b: Schemas['TickTraderOut']): boolean {
  return a !== null && a.status === b.status && a.age_s === b.age_s && a.detail === b.detail
}

/** 틱마다 불린다. 값이 그대로면 참조를 유지해 구독자를 깨우지 않는다. */
export function applyTickStatus(t: Schemas['TickFrame']): void {
  runtime.set((s) => {
    const trader = sameTrader(s.trader, t.trader) ? s.trader : t.trader
    const kept = s.tradingState?.state === t.trading_state?.state && s.tradingState?.version === t.trading_state?.version
    const tradingState = kept ? s.tradingState : t.trading_state
    const simFinished = t.trader.detail === 'sim_finished'
    if (trader === s.trader && tradingState === s.tradingState && simFinished === s.simFinished) return s
    return { ...s, trader, tradingState, simFinished }
  })
}

export function markSimFinished(): void {
  if (!runtime.get().simFinished) patch({ simFinished: true })
}

export function setApprovalTrayOpen(open: boolean): void {
  if (runtime.get().approvalTrayOpen !== open) patch({ approvalTrayOpen: open })
}

/** 테스트용: 처음 상태로. */
export function resetRuntime(): void {
  runtime.set(INITIAL)
}

/** `degraded`도 살아 있는 것이다(명령을 받는다). 틱을 아직 못 받았으면 거짓. */
export function isTraderAlive(t: Schemas['TickTraderOut'] | null): boolean {
  return t !== null && (t.status === 'ok' || t.status === 'degraded')
}

/** 신호가 오고 있다. 시작 중에는 아직 전부를 맡길 수 없지만 응답이 없는 것은 아니다. */
export function isTraderResponding(t: Schemas['TickTraderOut']): boolean {
  return t.status === 'starting' || isTraderAlive(t)
}

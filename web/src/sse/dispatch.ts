/**
 * 컨트롤러가 받은 것을 화면의 저장소와 조회 캐시로 옮긴다.
 * 이벤트 내용으로 캐시를 고치지 않는다. 토픽에 걸린 조회를 무효화해 서버의 값을 다시 읽을 뿐이다.
 */
import type { Query, QueryClient } from '@tanstack/react-query'
import { pollClassOf, qk } from '../api/keys.ts'
import { SSE_INVALIDATE_WINDOW_FAST_MS, SSE_INVALIDATE_WINDOW_MS } from '../config.ts'
import { applyTick, getServerClock } from '../lib/clock.ts'
import { applyTickStatus, getBootMeta, isStreamLive, markSimFinished, setLock, setStreamPhase } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { pushToast, type Tone } from '../lib/toast.ts'
import { clearLiveEvents, pushLiveEvent } from './activity.ts'
import type { StreamHandlers } from './controller.ts'
import type { EventOut, HelloFrame } from './frames.ts'
import { applyQuotes, clearQuotes } from './quotes.ts'
import { keysForTopics } from './topics.ts'

/** 사람이 알아야 하는 심각도만 토스트로 띄운다. */
const TOAST_TONE: Partial<Record<Schemas['Severity'], Tone>> = {
  warning: 'warning',
  error: 'serious',
  critical: 'critical',
}

const TOAST_LINK: Record<string, string> = {
  order: '/orders',
  intent: '/orders',
  fill: '/orders',
  risk: '/risk',
  trading: '/risk',
  approval: '/risk',
  reconcile: '/system?tab=reconcile',
  broker: '/system?tab=broker',
  conformance: '/system?tab=broker',
  market: '/market',
}
const TOAST_LINK_FALLBACK = '/activity'

/** 세션과 부팅 메타는 원장의 내용이 아니다. 이것까지 다시 읽으면 로그인 화면이 번쩍인다. */
function isLedgerQuery(query: Query): boolean {
  return query.queryKey[0] !== 'auth' && query.queryKey[0] !== 'meta'
}

function isFastQuery(query: Query): boolean {
  return pollClassOf(query.queryKey) === 'fast'
}

/** 화면을 띄운 뒤 서버가 바뀌었으면 명령을 잠근다. 옛 화면의 값으로 새 서버를 조작하지 못하게 한다. */
function checkServer(h: HelloFrame): void {
  const meta = getBootMeta()
  if (h.build_id !== meta.build_id || h.contract_version !== meta.contract_version) setLock('version_skew')
  else if (h.profile !== meta.profile || h.env !== meta.env || h.trading_mode !== meta.trading_mode) {
    setLock('profile_mismatch')
  }
}

function toastFor(e: EventOut): void {
  const tone = e.type === 'approval.requested' ? 'info' : TOAST_TONE[e.severity]
  if (tone === undefined) return
  const to = TOAST_LINK[e.topic] ?? TOAST_LINK_FALLBACK
  pushToast({ tone, title: e.summary_ko, collapseKey: e.type, link: { label: '자세히', to } })
}

export function createDispatcher(qc: QueryClient, opts: { onSessionExpired(): void }): StreamHandlers {
  const topics = new Set<string>()
  let flushTimer: ReturnType<typeof setTimeout> | undefined

  /** 첫 이벤트가 창을 열고, 뒤의 이벤트는 창을 미루지 않는다. 화면이 늦는 시간이 창 하나를 넘지 않는다. */
  function collect(topic: string): void {
    topics.add(topic)
    flushTimer ??= setTimeout(
      flush,
      getServerClock().clockKind === 'system' ? SSE_INVALIDATE_WINDOW_MS : SSE_INVALIDATE_WINDOW_FAST_MS,
    )
  }

  function flush(): void {
    const keys = keysForTopics(topics)
    dropCollected()
    for (const queryKey of keys) void qc.invalidateQueries({ queryKey, predicate: isLedgerQuery })
  }

  function dropCollected(): void {
    clearTimeout(flushTimer)
    flushTimer = undefined
    topics.clear()
  }

  return {
    onPhase(phase, attempt) {
      const leftLive = isStreamLive() && phase !== 'live'
      setStreamPhase(phase, attempt)
      // 주기가 짧아지는 것은 다음 조회부터다. 한 번 다시 읽게 해 바로 짧은 주기로 넘어간다.
      if (leftLive) void qc.invalidateQueries({ predicate: isFastQuery })
      if (phase === 'stopped') clearQuotes()
    },
    onHello: checkServer,
    onTick(t) {
      applyTick(t)
      applyTickStatus(t)
      const known = qc.getQueryData<Schemas['ControlStateOut']>(qk.control.state)
      if (t.trading_state !== null && known !== undefined && known.version !== t.trading_state.version) {
        // 틱은 매초 온다. 이미 읽는 중이면 그 요청을 끊고 다시 시작하지 않는다.
        void qc.invalidateQueries({ queryKey: qk.control.state }, { cancelRefetch: false })
      }
    },
    onQuote(f) {
      applyQuotes(f.quotes)
    },
    onEvent(e, { replay }) {
      pushLiveEvent(e)
      collect(e.topic)
      if (e.type === 'system.sim_finished') markSimFinished()
      // 재전송은 이미 지나간 일이다. 다시 붙을 때마다 묵은 알림이 쏟아지지 않게 한다.
      if (!replay) toastFor(e)
    },
    resetCaches() {
      clearLiveEvents()
      // 시계가 되돌아간 원장이면 옛 시세의 시각이 더 늦다. 남겨 두면 새로 읽은 값을 이기고 실시간인 척한다.
      clearQuotes()
      dropCollected()
      void qc.resetQueries({ predicate: isLedgerQuery })
      pushToast({ tone: 'info', title: '서버와 다시 동기화했습니다', collapseKey: 'stream.reset' })
    },
    invalidateAll() {
      void qc.invalidateQueries({ predicate: isLedgerQuery })
    },
    onSessionExpired() {
      opts.onSessionExpired()
    },
  }
}

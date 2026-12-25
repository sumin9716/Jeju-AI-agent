/** 스트림의 공개 진입점. 탭 하나에 연결 하나만 둔다. */
import type { QueryClient } from '@tanstack/react-query'
import { probeReady } from '../api/client.ts'
import { API_BASE } from '../config.ts'
import { createStreamController, type StreamController } from './controller.ts'
import { createDispatcher } from './dispatch.ts'

export { useLiveEvents } from './activity.ts'
export { type LiveQuote, mergeQuote, useQuote } from './quotes.ts'
export { type Topic, TOPICS } from './topics.ts'

interface StreamOptions {
  onSessionExpired(): void
}

let stream: { qc: QueryClient; controller: StreamController } | null = null
/** 셸이 다시 마운트되면 콜백도 새것이다. 언제나 마지막에 받은 것을 부른다. */
let options: StreamOptions | null = null

/** 이미 돌고 있으면 그대로 둔다. 멈췄다 다시 시작하면 멈춘 위치부터 이어받는다. */
export function startStream(qc: QueryClient, opts: StreamOptions): void {
  options = opts
  if (stream === null || stream.qc !== qc) {
    // 이어받을 위치는 캐시와 짝이다. 캐시가 바뀌었으면 앞의 연결을 닫고 처음부터 시작한다.
    stream?.controller.stop()
    const handlers = createDispatcher(qc, { onSessionExpired: () => options?.onSessionExpired() })
    const url = `${API_BASE}/api/stream`
    stream = { qc, controller: createStreamController(handlers, { url, probeReady: () => probeReady() }) }
  }
  stream.controller.start()
}

export function stopStream(): void {
  stream?.controller.stop()
}

/** 사람이 `다시 연결`을 눌렀을 때. 간격을 기다리지 않는다. */
export function reconnectStream(): void {
  stream?.controller.reconnectNow()
}

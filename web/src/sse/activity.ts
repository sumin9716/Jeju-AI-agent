/** 스트림으로 받은 최근 이벤트. 활동 화면이 서버에서 읽은 목록 앞에 덧붙인다. */
import { ACTIVITY_BUFFER_SIZE, SSE_INVALIDATE_WINDOW_MS } from '../config.ts'
import { createStore, useStore } from '../lib/store.ts'
import type { EventOut } from './frames.ts'

const EMPTY: readonly EventOut[] = []

/** 최신 먼저. 화면이 보는 `published`보다 앞서 있을 수 있다. */
let buffer = EMPTY
const published = createStore(EMPTY)
let publishTimer: ReturnType<typeof setTimeout> | undefined

/** 이벤트가 몰려와도 화면은 창 하나에 한 번만 다시 그린다. */
export function pushLiveEvent(e: EventOut): void {
  if (buffer.some((x) => x.id === e.id)) return
  buffer = [e, ...buffer].slice(0, ACTIVITY_BUFFER_SIZE)
  publishTimer ??= setTimeout(publish, SSE_INVALIDATE_WINDOW_MS)
}

export function clearLiveEvents(): void {
  buffer = EMPTY
  publish()
}

function publish(): void {
  clearTimeout(publishTimer)
  publishTimer = undefined
  published.set(buffer)
}

/** 최신 먼저. */
export function useLiveEvents(): readonly EventOut[] {
  return useStore(published, (s) => s)
}

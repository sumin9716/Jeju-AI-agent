import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { qk } from '../api/keys.ts'
import { API_BASE, SSE_BACKOFF_JITTER, SSE_BACKOFF_STEPS_MS, SSE_INVALIDATE_WINDOW_FAST_MS } from '../config.ts'
import { runtime, setBootMeta } from '../lib/runtime.ts'
import { FakeEventSource } from '../test/fakeEventSource.ts'
import { contract, eventOf, helloOf } from '../test/fixtures/frames.ts'
import { META } from '../test/fixtures/meta.ts'
import { makeTestQueryClient } from '../test/render.tsx'
import { stubApi } from '../test/stubApi.ts'
import { clearLiveEvents } from './activity.ts'
import { reconnectStream, startStream, stopStream } from './index.ts'

const STREAM_URL = `${API_BASE}/api/stream`
const RESUMED_URL = `${STREAM_URL}?last_event_id=${contract.stream_epoch}-1043`

beforeEach(() => {
  vi.useFakeTimers()
  FakeEventSource.install()
  setBootMeta(META)
})

afterEach(() => {
  stopStream()
  clearLiveEvents()
  vi.useRealTimers()
})

const urls = () => FakeEventSource.instances.map((es) => es.url)
const noop = { onSessionExpired: () => {} }

/** 이벤트 하나를 받은 연결. 위치는 1043이다. */
function startLive(qc = makeTestQueryClient()) {
  startStream(qc, noop)
  const es = FakeEventSource.last()
  es.emit('hello', helloOf())
  es.emit('message', eventOf(1043, { topic: 'order' }), `${contract.stream_epoch}-1043`)
  return { qc, es }
}

describe('탭 하나의 스트림', () => {
  it('start_wires_stream_to_cache_and_runtime', () => {
    const qc = makeTestQueryClient()
    const key = qk.orders.list({}, null)
    qc.setQueryData(key, {})
    startLive(qc)
    expect(urls()).toEqual([STREAM_URL])
    expect(runtime.get().stream.phase).toBe('live')
    vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_FAST_MS)
    expect(qc.getQueryState(key)?.isInvalidated).toBe(true)
  })

  it('start_twice_keeps_one_connection', () => {
    const { qc } = startLive()
    startStream(qc, noop)
    expect(urls()).toHaveLength(1)
  })

  it('restart_resumes_from_last_event', () => {
    const { qc, es } = startLive()
    stopStream()
    expect(es.readyState).toBe(FakeEventSource.CLOSED)
    expect(runtime.get().stream.phase).toBe('stopped')
    startStream(qc, noop)
    expect(urls()).toEqual([STREAM_URL, RESUMED_URL])
  })

  it('new_query_client_starts_from_scratch', () => {
    const { es } = startLive()
    startStream(makeTestQueryClient(), noop)
    expect(es.readyState).toBe(FakeEventSource.CLOSED)
    expect(urls()).toEqual([STREAM_URL, STREAM_URL])
  })

  it('latest_session_handler_is_called', () => {
    const qc = makeTestQueryClient()
    const first = vi.fn()
    const second = vi.fn()
    startStream(qc, { onSessionExpired: first })
    stopStream()
    startStream(qc, { onSessionExpired: second })
    FakeEventSource.last().emit('bye', { reason: 'session_expired' })
    expect(first).not.toHaveBeenCalled()
    expect(second).toHaveBeenCalledTimes(1)
  })

  it('reconnect_does_not_wait_for_backoff', () => {
    const { es } = startLive()
    es.emitError(2)
    expect(urls()).toHaveLength(1)
    reconnectStream()
    expect(urls()).toEqual([STREAM_URL, RESUMED_URL])
  })

  it('backoff_asks_readyz', async () => {
    const api = stubApi({ 'GET /readyz': {} })
    const { es } = startLive()
    es.emitError(2)
    await vi.advanceTimersByTimeAsync(SSE_BACKOFF_STEPS_MS[0] * (1 + SSE_BACKOFF_JITTER))
    expect(api.callsTo('GET /readyz')).toHaveLength(1)
    expect(urls()).toEqual([STREAM_URL, RESUMED_URL])
  })
})

import { focusManager, MutationObserver, onlineManager, type QueryClient, QueryObserver } from '@tanstack/react-query'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError, type ApiErrorCode } from '../api/errors.ts'
import { qk } from '../api/keys.ts'
import { POLL_MS, QUERY_RETRY_DELAY_MS, QUERY_STALE_MS } from '../config.ts'
import { createQueryClient, intervalFor } from './query.ts'
import { setStreamPhase } from './runtime.ts'

let client: QueryClient
beforeEach(() => {
  vi.useFakeTimers()
  client = createQueryClient()
  // 화면에서는 `QueryClientProvider`가 한다. 포커스와 온라인 신호를 듣기 시작한다.
  client.mount()
})
afterEach(() => {
  client.unmount()
  client.clear()
  focusManager.setFocused(undefined)
  onlineManager.setOnline(true)
  vi.useRealTimers()
})

const networkError = () => new ApiError({ status: 0, code: 'network', message: 'network' })
const pass = (ms: number) => vi.advanceTimersByTimeAsync(ms)

/** 화면이 조회 하나를 보고 있는 것처럼 둔다. `fetchQuery`는 스스로 재시도와 폴링을 끄므로 쓰지 않는다. */
function watch(queryKey: readonly unknown[], queryFn: () => Promise<unknown>) {
  const observer = new QueryObserver(client, { queryKey, queryFn })
  const stop = observer.subscribe(() => {})
  return { result: () => observer.getCurrentResult(), stop }
}

it('interval_depends_on_stream_live', () => {
  const cases: [readonly unknown[], number, number][] = [
    [qk.overview, 15_000, 3_000],
    [qk.orders.list({}, null), 60_000, 10_000],
    [qk.system.config, 300_000, 60_000],
  ]
  for (const [key, live, down] of cases) {
    setStreamPhase('live')
    expect(intervalFor(key), JSON.stringify(key)).toBe(live)
    setStreamPhase('backoff')
    expect(intervalFor(key), JSON.stringify(key)).toBe(down)
  }
})

it('static_never_polls', () => {
  setStreamPhase('backoff')
  for (const key of [qk.auth.session, qk.meta, qk.runs.snapshot('r'), qk.llm.call(1)]) {
    expect(intervalFor(key), JSON.stringify(key)).toBe(false)
  }
})

it('client_polls_at_that_interval', async () => {
  // 스트림이 끊긴 동안 화면을 새로 고치는 유일한 길이다.
  for (const [phase, every] of [['backoff', POLL_MS.fast[1]], ['live', POLL_MS.fast[0]]] as const) {
    setStreamPhase(phase)
    const read = vi.fn(async () => phase)
    const { stop } = watch(qk.control.state, read)
    await pass(0)
    expect(read, phase).toHaveBeenCalledTimes(1)
    await pass(every - 1)
    expect(read, phase).toHaveBeenCalledTimes(1)
    await pass(1)
    expect(read, phase).toHaveBeenCalledTimes(2)
    await pass(every)
    expect(read, phase).toHaveBeenCalledTimes(3)
    stop()
    client.clear()
  }
})

it('hidden_tab_rests_and_catches_up_when_shown', async () => {
  setStreamPhase('live')
  const read = vi.fn(async () => 1)
  watch(qk.control.state, read)
  await pass(0)
  focusManager.setFocused(false)
  await pass(POLL_MS.fast[0] * 4)
  expect(read).toHaveBeenCalledTimes(1)
  focusManager.setFocused(true)
  await pass(0)
  expect(read).toHaveBeenCalledTimes(2)
  // 방금 읽은 것은 창을 오갈 때마다 다시 읽지 않는다.
  focusManager.setFocused(false)
  await pass(QUERY_STALE_MS - 1)
  focusManager.setFocused(true)
  await pass(0)
  expect(read).toHaveBeenCalledTimes(2)
})

it('browser_offline_does_not_stop_queries', async () => {
  // `offline`은 랜카드가 끊겼다는 뜻이지 서버가 끊겼다는 뜻이 아니다(시뮬레이터는 같은 노트북에 있다).
  setStreamPhase('backoff')
  onlineManager.setOnline(false)
  const read = vi.fn((): Promise<unknown> => Promise.reject(networkError()))
  const { result } = watch(qk.control.state, read)
  // 정말 끊겼으면 한 번 다시 해 보고 실패로 끝난다. 기다리는 중으로 남으면 화면은 빈 뼈대에 멈춘다.
  await pass(QUERY_RETRY_DELAY_MS)
  expect(read).toHaveBeenCalledTimes(2)
  expect(result()).toMatchObject({ status: 'error', fetchStatus: 'idle', error: { code: 'network' } })
  // 폴링은 계속 시도하므로 서버가 답하는 대로 돌아온다.
  read.mockResolvedValue('RUNNING')
  await pass(POLL_MS.fast[1])
  expect(result()).toMatchObject({ status: 'success', data: 'RUNNING' })
  // 받아 둔 값이 있을 때의 실패도 드러난다. 드러나지 않으면 옛 값이 지금 값처럼 보인다.
  read.mockRejectedValue(networkError())
  await pass(POLL_MS.fast[1] + QUERY_RETRY_DELAY_MS)
  expect(result()).toMatchObject({ status: 'error', data: 'RUNNING' })
  // 다시 이어지면 폴링을 기다리지 않는다.
  read.mockResolvedValue('PAUSED')
  onlineManager.setOnline(true)
  await pass(0)
  expect(result()).toMatchObject({ status: 'success', data: 'PAUSED' })
})

it('retry_once_only_if_retryable', async () => {
  const callsFor = async (code: ApiErrorCode) => {
    const read = vi.fn(() => Promise.reject(new ApiError({ status: 0, code, message: code })))
    // 폴링하지 않는 등급의 키로 재시도만 센다.
    const { result, stop } = watch(qk.runs.snapshot(code), read)
    await pass(QUERY_RETRY_DELAY_MS * 5)
    expect(result().error).toMatchObject({ code })
    stop()
    return read.mock.calls.length
  }
  expect(await callsFor('network')).toBe(2)
  expect(await callsFor('ledger_unavailable')).toBe(2)
  expect(await callsFor('not_found')).toBe(1)
  expect(await callsFor('unauthenticated')).toBe(1)
})

it('changes_are_sent_once_and_now', async () => {
  // 변경 요청이 저절로 다시 나가거나, 오프라인에서 누른 것이 나중에 나가면 안 된다.
  for (const online of [true, false]) {
    onlineManager.setOnline(online)
    const send = vi.fn(() => Promise.reject(networkError()))
    const observer = new MutationObserver(client, { mutationFn: send })
    observer.subscribe(() => {})
    const outcome = observer.mutate().catch((e: unknown) => e)
    await pass(0)
    expect(send).toHaveBeenCalledTimes(1)
    onlineManager.setOnline(true)
    await pass(600_000)
    expect(send).toHaveBeenCalledTimes(1)
    expect(await outcome).toMatchObject({ code: 'network' })
  }
})

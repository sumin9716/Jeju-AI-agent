import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { SSE_BACKOFF_STEPS_MS, SSE_TOO_SLOW_WINDOW_MS, SSE_WATCHDOG_MS } from '../config.ts'
import { FakeEventSource, type StreamEventName } from '../test/fakeEventSource.ts'
import { contract, eventOf, frameData, helloOf, type SseScenario, tickOf } from '../test/fixtures/frames.ts'
import { createStreamController, type StreamDeps, type StreamHandlers } from './controller.ts'
import { type ByeFrame, formatPosition, parsePosition, type StreamPosition } from './frames.ts'

const URL = 'http://127.0.0.1/api/stream'
const EPOCH = contract.stream_epoch
const [FIRST_STEP] = SSE_BACKOFF_STEPS_MS

function setup(over: Partial<StreamDeps> = {}) {
  const handlers = {
    onPhase: vi.fn<StreamHandlers['onPhase']>(),
    onHello: vi.fn<StreamHandlers['onHello']>(),
    onTick: vi.fn<StreamHandlers['onTick']>(),
    onQuote: vi.fn<StreamHandlers['onQuote']>(),
    onEvent: vi.fn<StreamHandlers['onEvent']>(),
    resetCaches: vi.fn<StreamHandlers['resetCaches']>(),
    invalidateAll: vi.fn<StreamHandlers['invalidateAll']>(),
    onSessionExpired: vi.fn<StreamHandlers['onSessionExpired']>(),
  }
  const probeReady = vi.fn<StreamDeps['probeReady']>().mockResolvedValue(true)
  const controller = createStreamController(handlers, { url: URL, probeReady, random: () => 0.5, ...over })
  return { controller, handlers, probeReady }
}

/** hello까지 받은 연결. */
function live(over: Partial<StreamDeps> = {}) {
  const ctx = setup(over)
  ctx.controller.start()
  FakeEventSource.last().emit('hello', helloOf())
  return ctx
}

function at(n: number, epoch = EPOCH): StreamPosition {
  return { epoch, n }
}

function emitEvent(n: number, es = FakeEventSource.last()): void {
  es.emit('message', eventOf(n), formatPosition(at(n)))
}

function emitBye(reason: ByeFrame['reason']): void {
  FakeEventSource.last().emit('bye', { reason })
}

const urls = () => FakeEventSource.instances.map((es) => es.url)

/** 틱을 받으며 시간을 보낸다. 워치독이 끼어들지 않는다. */
async function stayLive(ms: number): Promise<void> {
  for (let t = 0; t < ms; t += 1_000) {
    await vi.advanceTimersByTimeAsync(1_000)
    FakeEventSource.last().emit('tick', tickOf())
  }
}

/** 시험이 정한 때에 답하는 탐침. */
function heldProbe() {
  let resolve!: (ready: boolean) => void
  const promise = new Promise<boolean>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

beforeEach(() => {
  vi.useFakeTimers()
  FakeEventSource.install()
})

afterEach(() => {
  vi.useRealTimers()
})

describe('서버와 나누는 계약', () => {
  const BASE_FRAME: Record<string, string> = { event: 'event_order_updated' }

  function feed(item: SseScenario['then'][number]): void {
    const name = item.frame === 'event' ? 'message' : (item.frame as StreamEventName)
    const base = frameData<object>(BASE_FRAME[item.frame] ?? item.frame)
    FakeEventSource.last().emit(name, { ...base, ...item.data }, item.id ?? '')
  }

  it.each(contract.scenarios)('contract_scenarios: $name', async ({ given, then, client }) => {
    const header = parsePosition(given.header as string | null)
    const initialPosition = header ?? parsePosition(given.query as string | null)
    const { controller, handlers } = setup({ initialPosition })
    controller.start()
    expect(urls()).toEqual([
      initialPosition === null ? URL : `${URL}?last_event_id=${formatPosition(initialPosition)}`,
    ])

    const frames = then.filter((item) => 'frame' in item)
    for (const item of frames) feed(item)

    // 이어받은 이벤트는 빠짐없이 한 번씩, 온 순서대로 전해진다.
    const events = frames.filter((item) => item.frame === 'event')
    expect(handlers.onEvent.mock.calls.map(([e]) => e.id)).toEqual(events.map((item) => item.data.id))

    // 판정을 미룬 것이 뒤 프레임에서 겹쳐 집행되지 않는지까지 본다.
    if (controller.phase() === 'live') FakeEventSource.last().emit('tick', tickOf())
    if (client.refetch === true) expect(handlers.resetCaches).toHaveBeenCalledTimes(1)
    if (client.refetch === false) {
      expect(handlers.resetCaches).not.toHaveBeenCalled()
      expect(handlers.invalidateAll).not.toHaveBeenCalled()
    }
    if (client.resume_from !== undefined) expect(controller.position()?.n).toBe(client.resume_from)
    expect(handlers.onSessionExpired).toHaveBeenCalledTimes(client.to_login === true ? 1 : 0)

    if (client.reconnect === 'immediate') {
      expect(urls()).toHaveLength(2)
      expect(urls()[1]).toBe(`${URL}?last_event_id=${formatPosition(controller.position()!)}`)
    }
    if (client.reconnect === 'backoff') {
      await vi.advanceTimersByTimeAsync(FIRST_STEP - 1)
      expect(urls()).toHaveLength(1)
      await vi.advanceTimersByTimeAsync(1)
      expect(urls()).toHaveLength(2)
    }
    if (client.reconnect === 'none') {
      await vi.advanceTimersByTimeAsync(60_000)
      expect(urls()).toHaveLength(1)
    }
  })

  it('fixture_has_sixteen_known_scenarios', () => {
    expect(contract.scenarios.map((s) => s.name)).toEqual([
      'fresh',
      'resume_replay',
      'resume_up_to_date',
      'header_beats_query',
      'query_only',
      'bad_last_event_id',
      'epoch_changed',
      'ahead_of_server',
      'too_far_behind_count',
      'too_far_behind_pruned',
      'live_event_after_hello',
      'refused_no_session',
      'refused_too_many',
      'bye_shutdown',
      'bye_too_slow',
      'bye_session_expired',
    ])
    // 여기 없는 기대가 픽스처에 늘면 위 검사가 조용히 건너뛰지 않고 여기서 멈춘다.
    const keys = new Set(contract.scenarios.flatMap((s) => Object.keys(s.client)))
    expect([...keys].sort()).toEqual(['reconnect', 'refetch', 'resume_from', 'to_login'])
  })
})

describe('끊김을 알아채기', () => {
  it('watchdog_reconnects_after_silence', async () => {
    const { controller, handlers, probeReady } = live()
    emitEvent(1043)
    await vi.advanceTimersByTimeAsync(SSE_WATCHDOG_MS - 1)
    expect(controller.phase()).toBe('live')

    await vi.advanceTimersByTimeAsync(1)
    expect(controller.phase()).toBe('backoff')
    expect(handlers.onPhase).toHaveBeenLastCalledWith('backoff', 1)
    expect(FakeEventSource.last().readyState).toBe(FakeEventSource.CLOSED)

    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    expect(probeReady).toHaveBeenCalledTimes(1)
    expect(urls()).toEqual([URL, `${URL}?last_event_id=${EPOCH}-1043`])
    expect(controller.phase()).toBe('connecting')
  })

  it('watchdog_covers_connection_that_never_answers', async () => {
    const { controller } = setup()
    controller.start()
    FakeEventSource.last().emitOpen()
    await vi.advanceTimersByTimeAsync(SSE_WATCHDOG_MS)
    expect(controller.phase()).toBe('backoff')
  })

  it.each([
    ['hello', helloOf()],
    ['tick', tickOf()],
    ['quote', frameData('quote')],
    ['reset', frameData('reset')],
    ['message', eventOf(1043)],
  ] as const)('watchdog_reset_by_any_frame: %s', async (name, data) => {
    const { controller } = live()
    await vi.advanceTimersByTimeAsync(SSE_WATCHDOG_MS - 1)
    FakeEventSource.last().emit(name, data, name === 'message' ? `${EPOCH}-1043` : '')
    await vi.advanceTimersByTimeAsync(SSE_WATCHDOG_MS - 1)
    expect(controller.phase()).toBe('live')
    await vi.advanceTimersByTimeAsync(1)
    expect(controller.phase()).toBe('backoff')
  })

  it('error_while_connecting_is_recovering', async () => {
    const { controller, handlers } = setup()
    controller.start()
    FakeEventSource.last().emitError(0)
    expect(controller.phase()).toBe('recovering')
    // 브라우저가 스스로 다시 붙는 동안 새 연결을 겹쳐 열지 않는다.
    expect(FakeEventSource.last().readyState).toBe(FakeEventSource.CONNECTING)
    FakeEventSource.last().emit('hello', helloOf())
    expect(handlers.onPhase.mock.calls).toEqual([
      ['connecting', 0],
      ['recovering', 0],
      ['live', 0],
    ])

    // 브라우저가 끝내 붙지 못하면 워치독이 넘겨받는다.
    FakeEventSource.last().emitError(0)
    await vi.advanceTimersByTimeAsync(SSE_WATCHDOG_MS)
    expect(controller.phase()).toBe('backoff')
    expect(urls()).toHaveLength(1)
  })

  it('error_closed_is_backoff', async () => {
    const { controller } = live()
    FakeEventSource.last().emitError(2)
    expect(controller.phase()).toBe('backoff')
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    expect(controller.phase()).toBe('connecting')
    expect(urls()).toHaveLength(2)
  })
})

describe('간격을 둔 재연결', () => {
  it.each([
    [0, 0.8],
    [0.5, 1],
    [1, 1.2],
  ])('backoff_steps_cap_and_jitter: random %d', async (random, factor) => {
    const { probeReady } = live({ random: () => random })
    probeReady.mockResolvedValue(false)
    FakeEventSource.last().emitError(2)
    const steps = [...SSE_BACKOFF_STEPS_MS, SSE_BACKOFF_STEPS_MS.at(-1)!]
    for (const [i, step] of steps.entries()) {
      await vi.advanceTimersByTimeAsync(step * factor - 1)
      expect(probeReady).toHaveBeenCalledTimes(i)
      await vi.advanceTimersByTimeAsync(1)
      expect(probeReady).toHaveBeenCalledTimes(i + 1)
    }
  })

  it('backoff_probes_readyz_first', async () => {
    const { controller, probeReady } = live()
    const probe = heldProbe()
    probeReady.mockReturnValue(probe.promise)
    FakeEventSource.last().emitError(2)
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    expect(probeReady).toHaveBeenCalledTimes(1)
    expect(urls()).toHaveLength(1)

    probe.resolve(true)
    await vi.advanceTimersByTimeAsync(0)
    expect(urls()).toHaveLength(2)
    expect(controller.phase()).toBe('connecting')
  })

  it.each([
    ['준비되지 않음', () => Promise.resolve(false)],
    ['탐침 자체의 실패', () => Promise.reject(new Error('probe'))],
  ])('probe_false_extends_backoff: %s', async (_, probe) => {
    const { controller, handlers, probeReady } = live()
    probeReady.mockImplementationOnce(probe)
    FakeEventSource.last().emitError(2)
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    expect(controller.phase()).toBe('backoff')
    expect(handlers.onPhase).toHaveBeenLastCalledWith('backoff', 2)

    await vi.advanceTimersByTimeAsync(SSE_BACKOFF_STEPS_MS[1] - 1)
    expect(urls()).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(urls()).toHaveLength(2)
  })

  it('attempt_resets_on_hello', async () => {
    const { handlers, probeReady } = live()
    probeReady.mockResolvedValueOnce(false)
    FakeEventSource.last().emitError(2)
    await vi.advanceTimersByTimeAsync(FIRST_STEP + SSE_BACKOFF_STEPS_MS[1])
    expect(handlers.onPhase).toHaveBeenLastCalledWith('connecting', 2)

    FakeEventSource.last().emit('hello', helloOf())
    expect(handlers.onPhase).toHaveBeenLastCalledWith('live', 0)
    FakeEventSource.last().emitError(2)
    expect(handlers.onPhase).toHaveBeenLastCalledWith('backoff', 1)
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    expect(urls()).toHaveLength(3)
  })

  it('manual_reconnect_uses_query_token', async () => {
    const { controller, handlers, probeReady } = live()
    emitEvent(1043)
    FakeEventSource.last().emitError(2)
    controller.reconnectNow()
    expect(urls()).toEqual([URL, `${URL}?last_event_id=${EPOCH}-1043`])
    expect(handlers.onPhase).toHaveBeenLastCalledWith('connecting', 0)

    // 걸려 있던 자동 재시도가 뒤늦게 연결을 하나 더 열지 않는다.
    FakeEventSource.last().emit('hello', helloOf({ last_event_id: 1043 }))
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    expect(probeReady).not.toHaveBeenCalled()
    expect(urls()).toHaveLength(2)
  })

  it('manual_reconnect_ignored_while_connected', () => {
    const { controller } = live()
    controller.reconnectNow()
    expect(urls()).toHaveLength(1)
    expect(controller.phase()).toBe('live')
  })

  it('first_connect_has_no_token', () => {
    const { controller } = setup()
    controller.start()
    expect(urls()).toEqual([URL])
    expect(controller.position()).toBeNull()
  })
})

describe('서버가 끊는 이유', () => {
  it.each(['shutdown', 'too_slow', 'session_expired', 'too_many_streams'] as const)(
    'bye_closes_source_synchronously: %s',
    (reason) => {
      live()
      const es = FakeEventSource.last()
      emitBye(reason)
      expect(es.readyState).toBe(FakeEventSource.CLOSED)
    },
  )

  it('bye_with_unknown_reason_backs_off', async () => {
    const { controller } = live()
    const es = FakeEventSource.last()
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    es.emit('bye', '{깨진 본문')
    expect(es.readyState).toBe(FakeEventSource.CLOSED)
    expect(controller.phase()).toBe('backoff')
  })

  it('too_slow_twice_backs_off', async () => {
    const { controller } = live()
    emitBye('too_slow')
    expect(controller.phase()).toBe('connecting')
    expect(urls()).toHaveLength(2)

    FakeEventSource.last().emit('hello', helloOf())
    emitBye('too_slow')
    expect(controller.phase()).toBe('backoff')
    expect(urls()).toHaveLength(2)

    // 창이 지나면 다시 한 번은 바로 붙는다.
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    FakeEventSource.last().emit('hello', helloOf())
    await stayLive(SSE_TOO_SLOW_WINDOW_MS)
    emitBye('too_slow')
    expect(controller.phase()).toBe('connecting')
    expect(urls()).toHaveLength(4)
  })

  it('stop_forgets_too_slow', async () => {
    const { controller } = live()
    emitBye('too_slow')
    await vi.advanceTimersByTimeAsync(SSE_WATCHDOG_MS - 1)
    controller.stop()
    controller.start()
    FakeEventSource.last().emit('hello', helloOf())
    emitBye('too_slow')
    expect(controller.phase()).toBe('connecting')

    // 멈추기 전에 연 창의 타이머가 새 창을 일찍 닫지 않는다.
    FakeEventSource.last().emit('hello', helloOf())
    await stayLive(SSE_TOO_SLOW_WINDOW_MS - 1_000)
    emitBye('too_slow')
    expect(controller.phase()).toBe('backoff')
  })

  it('bye_settles_pending_verdict', () => {
    const { controller, handlers } = live({ initialPosition: at(1040, '00000000') })
    emitBye('shutdown')
    expect(handlers.resetCaches.mock.calls).toEqual([['local']])
    expect(controller.position()).toEqual(at(1042))
  })

  it('capped_no_auto_retry_manual_ok', async () => {
    const { controller, probeReady } = setup()
    controller.start()
    emitBye('too_many_streams')
    expect(controller.phase()).toBe('capped')
    await vi.advanceTimersByTimeAsync(600_000)
    expect(probeReady).not.toHaveBeenCalled()
    expect(urls()).toHaveLength(1)

    controller.reconnectNow()
    expect(controller.phase()).toBe('connecting')
    expect(urls()).toHaveLength(2)
  })

  it('expired_calls_handler_once', async () => {
    const { controller, handlers } = live()
    emitBye('session_expired')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(handlers.onSessionExpired).toHaveBeenCalledTimes(1)
    expect(controller.phase()).toBe('expired')
    expect(urls()).toHaveLength(1)

    // 다시 로그인하면 멈춘 위치부터 잇는다.
    controller.start()
    expect(urls()[1]).toBe(`${URL}?last_event_id=${EPOCH}-1042`)
  })
})

describe('위치와 틈의 판정', () => {
  it('duplicate_event_dropped', () => {
    const { controller, handlers } = live()
    for (const n of [1042, 1043, 1043, 1041, 1044]) emitEvent(n)
    expect(handlers.onEvent.mock.calls.map(([e]) => e.id)).toEqual([1043, 1044])
    expect(controller.position()).toEqual(at(1044))
  })

  it('smaller_number_of_other_ledger_is_not_a_duplicate', () => {
    const { controller, handlers } = live()
    FakeEventSource.last().emit('message', eventOf(7), 'ffffffff-7')
    expect(handlers.onEvent).toHaveBeenCalledTimes(1)
    expect(controller.position()).toEqual(at(7, 'ffffffff'))
  })

  it('frames_before_hello_ignored', () => {
    const { controller, handlers } = setup()
    controller.start()
    const es = FakeEventSource.last()
    es.emitOpen()
    es.emit('tick', tickOf())
    es.emit('quote', frameData('quote'))
    es.emit('reset', frameData('reset'))
    emitEvent(1043)
    for (const name of ['onTick', 'onQuote', 'onEvent', 'resetCaches'] as const) {
      expect(handlers[name]).not.toHaveBeenCalled()
    }
    expect(controller.phase()).toBe('connecting')
    expect(controller.position()).toBeNull()
  })

  it.each([
    ['다른 원장', at(1040, '00000000')],
    ['서버보다 앞선 위치', at(2000)],
  ])('epoch_change_without_reset_frame_resets_locally: %s', (_, initialPosition) => {
    const { controller, handlers } = live({ initialPosition })
    expect(handlers.resetCaches).not.toHaveBeenCalled()
    FakeEventSource.last().emit('tick', tickOf())
    FakeEventSource.last().emit('tick', tickOf())
    expect(handlers.resetCaches.mock.calls).toEqual([['local']])
    expect(controller.position()).toEqual(at(1042))
    expect(handlers.onTick).toHaveBeenCalledTimes(2)
  })

  it('reset_frame_resets_exactly_once', () => {
    const { controller, handlers } = live({ initialPosition: at(1040, '00000000') })
    FakeEventSource.last().emit('reset', {
      ...frameData<object>('reset'),
      reason: 'epoch_changed',
      last_event_id: 1050,
    })
    FakeEventSource.last().emit('tick', tickOf())
    expect(handlers.resetCaches.mock.calls).toEqual([['epoch_changed']])
    expect(controller.position()).toEqual(at(1050))
    // 연결은 그대로 이어 쓰고, 그 뒤의 이벤트는 새 위치부터 받는다.
    emitEvent(1050)
    emitEvent(1051)
    expect(handlers.onEvent.mock.calls.map(([e]) => e.id)).toEqual([1051])
    expect(urls()).toHaveLength(1)
  })

  it('gap_invalidates_all', () => {
    const { controller, handlers } = live({ initialPosition: at(1040) })
    expect(handlers.invalidateAll).not.toHaveBeenCalled()
    FakeEventSource.last().emit('tick', tickOf())
    FakeEventSource.last().emit('tick', tickOf())
    expect(handlers.invalidateAll).toHaveBeenCalledTimes(1)
    expect(handlers.resetCaches).not.toHaveBeenCalled()
    expect(controller.position()).toEqual(at(1042))
  })

  it('gap_found_when_browser_reconnects_without_token', () => {
    const { handlers } = live()
    const es = FakeEventSource.last()
    es.emitError(0)
    es.emit('hello', helloOf({ last_event_id: 1045 }))
    es.emit('tick', tickOf())
    expect(handlers.invalidateAll).toHaveBeenCalledTimes(1)
  })

  it('next_hello_replaces_unsettled_verdict', () => {
    const { handlers } = live({ initialPosition: at(1040) })
    const es = FakeEventSource.last()
    es.emitError(0)
    // 이번에는 브라우저가 위치를 실어 놓친 것을 돌려받는다. 앞의 틈 판정이 남아 있으면 이 이벤트들을 버린다.
    es.emit('hello', helloOf({ replay_count: 2 }))
    for (const n of [1041, 1042]) emitEvent(n)
    expect(handlers.onEvent.mock.calls.map(([e]) => e.id)).toEqual([1041, 1042])
    expect(handlers.invalidateAll).not.toHaveBeenCalled()
  })

  it.each([
    ['끝까지 온 재전송', [1041, 1042, 1043], [true, true, false]],
    ['마지막이 빠진 재전송', [1041, 1043], [true, false]],
  ])('replayed_events_flagged: %s', (_, sent, replay) => {
    const { controller, handlers } = setup({ initialPosition: at(1040) })
    controller.start()
    FakeEventSource.last().emit('hello', helloOf({ replay_count: 2 }))
    for (const n of sent) emitEvent(n)
    expect(handlers.onEvent.mock.calls.map(([, ctx]) => ctx.replay)).toEqual(replay)
  })

  it('events_after_reset_are_not_replay', () => {
    const { controller, handlers } = setup({ initialPosition: at(1040) })
    controller.start()
    const es = FakeEventSource.last()
    es.emit('hello', helloOf({ replay_count: 2 }))
    es.emit('reset', { reason: 'epoch_changed', stream_epoch: 'ffffffff', last_event_id: 5 })
    es.emit('message', eventOf(6), 'ffffffff-6')
    expect(handlers.onEvent.mock.calls.map(([e, ctx]) => [e.id, ctx.replay])).toEqual([[6, false]])
  })

  it('malformed_data_dropped', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const { controller, handlers } = live()
    const es = FakeEventSource.last()
    es.emit('message', '{깨진 본문', `${EPOCH}-1043`)
    expect(warn).toHaveBeenCalledTimes(1)
    es.emit('message', eventOf(1043), '')
    es.emit('message', eventOf(1043), '1043')
    es.emit('tick', '')
    expect(handlers.onEvent).not.toHaveBeenCalled()
    expect(handlers.onTick).not.toHaveBeenCalled()
    expect(warn).toHaveBeenCalledTimes(1)

    // 깨진 프레임은 위치를 옮기지 않으므로 같은 번호의 온전한 이벤트를 놓치지 않는다.
    emitEvent(1043)
    expect(handlers.onEvent).toHaveBeenCalledTimes(1)
    expect(controller.phase()).toBe('live')
  })
})

describe('늦게 온 것과 겹친 것', () => {
  it('stale_source_events_ignored', async () => {
    const { controller, handlers } = live()
    const old = FakeEventSource.last()
    emitBye('too_slow')
    // 닫은 소스라도 이미 줄 서 있던 이벤트는 핸들러까지 올 수 있다.
    old.dispatchEvent(new MessageEvent('hello', { data: JSON.stringify(helloOf()) }))
    old.dispatchEvent(new MessageEvent('tick', { data: JSON.stringify(tickOf()) }))
    old.dispatchEvent(new MessageEvent('bye', { data: '{"reason":"session_expired"}' }))
    old.dispatchEvent(new Event('error'))
    expect(controller.phase()).toBe('connecting')
    expect(handlers.onHello).toHaveBeenCalledTimes(1)
    expect(handlers.onTick).not.toHaveBeenCalled()
    expect(handlers.onSessionExpired).not.toHaveBeenCalled()
    expect(urls()).toHaveLength(2)
  })

  it('late_probe_ignored_after_stop', async () => {
    const { controller, probeReady } = live()
    const probe = heldProbe()
    probeReady.mockReturnValue(probe.promise)
    FakeEventSource.last().emitError(2)
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    controller.stop()
    probe.resolve(true)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(controller.phase()).toBe('stopped')
    expect(urls()).toHaveLength(1)
  })

  it('late_probe_ignored_after_manual_reconnect', async () => {
    const { controller, probeReady } = live()
    const probe = heldProbe()
    probeReady.mockReturnValueOnce(probe.promise)
    FakeEventSource.last().emitError(2)
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    controller.reconnectNow()
    probe.resolve(true)
    await vi.advanceTimersByTimeAsync(0)
    expect(urls()).toHaveLength(2)
  })

  it('late_probe_ignored_after_next_failure', async () => {
    const { controller, probeReady } = live()
    const probe = heldProbe()
    probeReady.mockReturnValueOnce(probe.promise)
    FakeEventSource.last().emitError(2)
    await vi.advanceTimersByTimeAsync(FIRST_STEP)
    controller.reconnectNow()
    FakeEventSource.last().emitError(2)
    // 다시 기다리는 중이다. 앞의 탐침이 열면 뒤의 재시도와 겹쳐 연결이 둘이 된다.
    probe.resolve(true)
    await vi.advanceTimersByTimeAsync(0)
    expect(controller.phase()).toBe('backoff')
    expect(urls()).toHaveLength(2)
  })

  it('stop_cancels_pending_retry', async () => {
    const { controller, probeReady } = live()
    FakeEventSource.last().emitError(2)
    controller.stop()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(probeReady).not.toHaveBeenCalled()
  })

  it('start_stop_start_is_safe', async () => {
    const { controller, handlers } = setup()
    controller.start()
    controller.stop()
    controller.stop()
    controller.start()
    controller.start()
    expect(FakeEventSource.instances.map((es) => es.readyState)).toEqual([2, 0])
    expect(handlers.onPhase.mock.calls.map(([phase]) => phase)).toEqual(['connecting', 'stopped', 'connecting'])

    FakeEventSource.last().emit('hello', helloOf())
    emitEvent(1043)
    controller.stop()
    // 멈춘 뒤에는 워치독도 재시도도 돌지 않는다.
    await vi.advanceTimersByTimeAsync(60_000)
    expect(urls()).toHaveLength(2)
    controller.start()
    expect(urls()[2]).toBe(`${URL}?last_event_id=${EPOCH}-1043`)
  })

  it('stop_inside_hello_handler_stays_stopped', () => {
    const { controller, handlers } = setup()
    handlers.onHello.mockImplementation(() => controller.stop())
    controller.start()
    FakeEventSource.last().emit('hello', helloOf())
    expect(controller.phase()).toBe('stopped')
    controller.start()
    expect(controller.phase()).toBe('connecting')
  })

  it('stop_inside_expired_handler_stays_stopped', () => {
    const { controller, handlers } = live()
    handlers.onSessionExpired.mockImplementation(() => controller.stop())
    emitBye('session_expired')
    expect(controller.phase()).toBe('stopped')
  })
})

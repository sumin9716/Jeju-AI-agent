/**
 * 스트림 컨트롤러: 연결을 열고, 끊김을 알아채고, 놓친 이벤트가 있는지 판정한다.
 * 캐시와 화면은 모른다(그 일은 `dispatch.ts`가 한다). `new EventSource`는 이 파일에만 있다.
 *
 * 전부 한 스레드의 이벤트 핸들러이고, 닫힌 소스의 늦은 이벤트와 늦게 끝난 탐침은 `gen`으로 버린다.
 */
import { SSE_BACKOFF_JITTER, SSE_BACKOFF_STEPS_MS, SSE_TOO_SLOW_WINDOW_MS, SSE_WATCHDOG_MS } from '../config.ts'
import type { StreamPhase } from '../lib/runtime.ts'
import {
  type ByeFrame,
  type EventOut,
  formatPosition,
  type HelloFrame,
  parseData,
  parsePosition,
  type QuoteFrame,
  type ResetFrame,
  type StreamPosition,
  type TickFrame,
} from './frames.ts'

export interface EventSourceLike {
  readonly readyState: number
  addEventListener(type: string, fn: (ev: MessageEvent) => void): void
  close(): void
}

export interface StreamHandlers {
  onPhase(phase: StreamPhase, attempt: number): void
  onHello(f: HelloFrame): void
  onTick(f: TickFrame): void
  onQuote(f: QuoteFrame): void
  onEvent(e: EventOut, ctx: { replay: boolean }): void
  /** 캐시를 버리고 다시 읽는다. */
  resetCaches(reason: ResetFrame['reason'] | 'local'): void
  /** 캐시는 두고 전부 무효화한다(놓친 이벤트의 틈을 메운다). */
  invalidateAll(): void
  onSessionExpired(): void
}

export interface StreamDeps {
  url: string
  createSource?(url: string): EventSourceLike
  probeReady(): Promise<boolean>
  random?(): number
  /** 테스트용: 이어받을 위치를 미리 정한다. */
  initialPosition?: StreamPosition | null
}

export interface StreamController {
  start(): void
  stop(): void
  reconnectNow(): void
  phase(): StreamPhase
  /** 마지막으로 받아들인 위치. 다시 붙을 때 여기부터 이어받는다. */
  position(): StreamPosition | null
}

/** `EventSource.readyState`의 값. 전역이 없는 환경에서도 읽히도록 숫자로 둔다. */
const CONNECTING = 0
const CLOSED = 2

type Timer = ReturnType<typeof setTimeout>

export function createStreamController(handlers: StreamHandlers, deps: StreamDeps): StreamController {
  const createSource = deps.createSource ?? ((url: string): EventSourceLike => new EventSource(url))
  const random = deps.random ?? Math.random

  let phase: StreamPhase = 'idle'
  let attempt = 0
  let source: EventSourceLike | null = null
  let gen = 0
  let pos: StreamPosition | null = deps.initialPosition ?? null
  /** hello만 보고는 이어받기가 됐는지 모른다. 판정을 다음 프레임까지 미뤄 서버의 `reset`과 겹치지 않게 한다. */
  let pending: { verdict: 'gap' | 'reset'; at: StreamPosition } | null = null
  /** 이 번호까지는 재전송이다. */
  let replayUntil: number | null = null
  let tooSlowRecently = false
  let watchdog: Timer | undefined
  let retryTimer: Timer | undefined
  let tooSlowTimer: Timer | undefined

  function move(next: StreamPhase, nextAttempt = attempt): void {
    if (next === phase && nextAttempt === attempt) return
    phase = next
    attempt = nextAttempt
    handlers.onPhase(phase, attempt)
  }

  function open(nextAttempt = attempt): void {
    // 새 EventSource는 Last-Event-ID 헤더를 보내지 않으므로 위치를 질의로 싣는다.
    const src = createSource(pos === null ? deps.url : `${deps.url}?last_event_id=${formatPosition(pos)}`)
    source = src
    listen(src, gen)
    armWatchdog()
    move('connecting', nextAttempt)
  }

  function closeSource(): void {
    gen += 1
    source?.close()
    source = null
    clearTimeout(watchdog)
  }

  function armWatchdog(): void {
    clearTimeout(watchdog)
    watchdog = setTimeout(giveUp, SSE_WATCHDOG_MS)
  }

  /** 지금 연결을 버리고 간격을 둔 재연결로 넘어간다. */
  function giveUp(): void {
    closeSource()
    scheduleReconnect()
  }

  function scheduleReconnect(): void {
    const step = SSE_BACKOFF_STEPS_MS[Math.min(attempt, SSE_BACKOFF_STEPS_MS.length - 1)]
    retryTimer = setTimeout(() => void retry(), step * (1 + SSE_BACKOFF_JITTER * (2 * random() - 1)))
    move('backoff', attempt + 1)
  }

  /** 종료 중이거나 죽은 서버에 스트림을 열어 봐야 소용이 없으므로 `/readyz`를 먼저 본다. */
  async function retry(): Promise<void> {
    const mine = gen
    const ready = await deps.probeReady().catch(() => false)
    if (mine !== gen || phase !== 'backoff') return
    if (ready) open()
    else scheduleReconnect()
  }

  function listen(src: EventSourceLike, mine: number): void {
    let warned = false

    /** 형식이 깨진 프레임은 버린다. 콘솔을 채우지 않게 연결마다 한 번만 남긴다. */
    function read<T>(type: string, ev: MessageEvent): T | null {
      const data = parseData<T>(String(ev.data))
      if (data === null) warn(type)
      return data
    }

    function warn(type: string): void {
      if (warned) return
      warned = true
      console.warn(`해석하지 못한 스트림 프레임을 버렸습니다: ${type}`)
    }

    /** hello 다음에만 뜻이 있는 프레임. 틈 판정을 먼저 집행한 뒤 내용을 다룬다. */
    function onFrame(type: string, handle: (ev: MessageEvent) => void): void {
      src.addEventListener(type, (ev) => {
        if (mine !== gen) return
        armWatchdog()
        if (phase !== 'live') return
        if (type !== 'reset') settlePending()
        handle(ev)
      })
    }

    // `open`은 듣지 않는다. hello가 와야 연결된 것이다.
    src.addEventListener('error', () => {
      if (mine !== gen) return
      if (src.readyState === CLOSED) giveUp()
      // 브라우저가 스스로 다시 붙는 중이다. 워치독은 계속 돈다.
      else if (src.readyState === CONNECTING) move('recovering')
    })
    src.addEventListener('hello', (ev) => {
      if (mine !== gen) return
      armWatchdog()
      const h = read<HelloFrame>('hello', ev)
      if (h === null) return
      judge(h)
      handlers.onHello(h)
      if (mine === gen) move('live', 0)
    })
    onFrame('tick', (ev) => {
      const f = read<TickFrame>('tick', ev)
      if (f !== null) handlers.onTick(f)
    })
    onFrame('quote', (ev) => {
      const f = read<QuoteFrame>('quote', ev)
      if (f !== null) handlers.onQuote(f)
    })
    onFrame('message', (ev) => {
      const at = parsePosition(ev.lastEventId)
      const e = parseData<EventOut>(String(ev.data))
      if (at === null || e === null) warn('event')
      else accept(e, at)
    })
    onFrame('reset', (ev) => {
      const f = read<ResetFrame>('reset', ev)
      if (f === null) return
      pending = null
      replayUntil = null
      pos = { epoch: f.stream_epoch, n: f.last_event_id }
      handlers.resetCaches(f.reason)
    })
    src.addEventListener('bye', (ev) => {
      if (mine !== gen) return
      // 여기서 바로 닫지 않으면 브라우저가 끊긴 연결에 계속 다시 붙는다.
      closeSource()
      settlePending()
      onBye(read<ByeFrame>('bye', ev)?.reason)
    })
  }

  /** hello가 말하는 서버의 위치와 우리 위치를 견준다. */
  function judge(h: HelloFrame): void {
    const at = { epoch: h.stream_epoch, n: h.last_event_id }
    pending = null
    if (pos === null) pos = at
    else if (at.epoch !== pos.epoch || at.n < pos.n) pending = { verdict: 'reset', at }
    // 위치를 싣지 못한 자동 재연결: 서버는 앞서 있는데 재전송이 없다.
    else if (h.replay_count === 0 && at.n > pos.n) pending = { verdict: 'gap', at }
    replayUntil = h.replay_count > 0 ? h.last_event_id : null
  }

  function settlePending(): void {
    if (pending === null) return
    const { verdict, at } = pending
    pending = null
    pos = at
    if (verdict === 'reset') handlers.resetCaches('local')
    else handlers.invalidateAll()
  }

  function accept(e: EventOut, at: StreamPosition): void {
    if (pos !== null && at.epoch === pos.epoch && at.n <= pos.n) return
    pos = at
    const replay = replayUntil !== null && at.n <= replayUntil
    if (replayUntil !== null && at.n >= replayUntil) replayUntil = null
    handlers.onEvent(e, { replay })
  }

  /** 서버가 이유를 밝히고 끊었다. 이유마다 다시 붙는 방법이 다르다. */
  function onBye(reason: ByeFrame['reason'] | undefined): void {
    const mine = gen
    switch (reason) {
      case 'session_expired':
        handlers.onSessionExpired()
        if (mine === gen) move('expired')
        return
      case 'too_many_streams':
        move('capped')
        return
      case 'too_slow':
        if (tooSlowRecently) break
        tooSlowRecently = true
        tooSlowTimer = setTimeout(() => {
          tooSlowRecently = false
        }, SSE_TOO_SLOW_WINDOW_MS)
        open()
        return
    }
    scheduleReconnect()
  }

  return {
    start() {
      if (phase === 'idle' || phase === 'stopped' || phase === 'expired') open(0)
    },
    stop() {
      closeSource()
      clearTimeout(retryTimer)
      clearTimeout(tooSlowTimer)
      tooSlowRecently = false
      move('stopped')
    },
    reconnectNow() {
      if (phase !== 'backoff' && phase !== 'capped') return
      clearTimeout(retryTimer)
      open(0)
    },
    phase: () => phase,
    position: () => pos,
  }
}

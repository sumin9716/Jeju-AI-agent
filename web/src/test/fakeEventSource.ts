/** 손으로 움직이는 `EventSource` 대역. jsdom에는 이 전역이 없다. */
import { vi } from 'vitest'

export type StreamEventName = 'message' | 'hello' | 'tick' | 'quote' | 'reset' | 'bye'

export class FakeEventSource extends EventTarget {
  static readonly CONNECTING = 0
  static readonly OPEN = 1
  static readonly CLOSED = 2
  static instances: FakeEventSource[] = []

  readonly CONNECTING = 0
  readonly OPEN = 1
  readonly CLOSED = 2
  readonly url: string
  readonly withCredentials: boolean
  readyState: 0 | 1 | 2 = 0
  onopen: ((ev: Event) => void) | null = null
  onerror: ((ev: Event) => void) | null = null
  onmessage: ((ev: MessageEvent) => void) | null = null

  constructor(url: string | URL, init?: EventSourceInit) {
    super()
    this.url = String(url)
    this.withCredentials = init?.withCredentials ?? false
    FakeEventSource.instances.push(this)
  }

  static install(): void {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
  }

  static last(): FakeEventSource {
    const es = FakeEventSource.instances.at(-1)
    if (es === undefined) throw new Error('EventSource가 아직 만들어지지 않았습니다')
    return es
  }

  emitOpen(): void {
    if (this.readyState === 2) return
    this.readyState = 1
    const ev = new Event('open')
    this.onopen?.(ev)
    this.dispatchEvent(ev)
  }

  /** 닫힌 연결에서는 브라우저처럼 아무것도 오지 않는다. */
  emit(event: StreamEventName, data: unknown, lastEventId = ''): void {
    if (this.readyState === 2) return
    const ev = new MessageEvent(event, {
      data: typeof data === 'string' ? data : JSON.stringify(data),
      lastEventId,
    })
    if (event === 'message') this.onmessage?.(ev)
    this.dispatchEvent(ev)
  }

  /** 0이면 브라우저가 스스로 다시 붙는 중, 2면 포기한 것이다. */
  emitError(readyState: 0 | 2): void {
    if (this.readyState === 2) return
    this.readyState = readyState
    const ev = new Event('error')
    this.onerror?.(ev)
    this.dispatchEvent(ev)
  }

  close(): void {
    this.readyState = 2
  }
}

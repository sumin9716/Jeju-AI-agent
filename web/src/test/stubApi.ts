/** `fetch` 대역. 경로마다 답을 정하고 나간 요청을 기록한다. */
import { vi } from 'vitest'
import type { Schemas } from '../lib/schema.ts'
import { watchUnhandled } from './guards.ts'

export interface StubCall {
  method: string
  /** 부호화된 그대로의 경로. */
  path: string
  query: URLSearchParams
  headers: Headers
  /** JSON이면 해석한 값, 본문이 없으면 undefined. */
  body: unknown
}

export class StubResponse {
  readonly status: number
  readonly body: unknown
  readonly headers: Record<string, string>

  constructor(status: number, body: unknown, headers: Record<string, string>) {
    this.status = status
    this.body = body
    this.headers = headers
  }

  toResponse(): Response {
    const { status, body, headers } = this
    if (body === undefined) return new Response(null, { status, headers })
    // 글자나 Blob에 형식을 적어 주면 그대로 보낸다(JSON이 아닌 응답을 흉내 낼 때).
    const raw = body instanceof Blob || (typeof body === 'string' && 'Content-Type' in headers)
    return raw
      ? new Response(body, { status, headers })
      : new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } })
  }
}

/** 값(200 JSON), `reply(...)`, 또는 요청을 받아 둘 중 하나를 돌려주는 함수. 함수가 던지면 연결 실패가 된다. */
export type StubReply = unknown | StubResponse | ((call: StubCall) => unknown | StubResponse | Promise<unknown | StubResponse>)

export function reply(status: number, body?: unknown, headers: Record<string, string> = {}): StubResponse {
  return new StubResponse(status, body, headers)
}

/** 서버의 오류 봉투. */
export function apiError(
  status: number,
  code: Schemas['ErrorCode'] | (string & {}),
  details: Record<string, unknown> = {},
  headers: Record<string, string> = {},
): StubResponse {
  return reply(status, { error: { code, message: `stub ${code}`, request_id: 'req-stub', details } }, headers)
}

export interface ApiStub {
  calls: StubCall[]
  unhandled: StubCall[]
  /** `"GET /api/orders"`처럼 정확한 경로나 `"GET /api/orders/{id}"` 같은 패턴으로 고른다. */
  callsTo(route: string): StubCall[]
  set(route: string, r: StubReply): void
}

function matcher(route: string): RegExp {
  const pattern = route
    .split(/\{[^}]+\}/)
    .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .join('[^/]+')
  return new RegExp(`^${pattern}$`)
}

function rejectOnAbort(signal: AbortSignal): Promise<never> {
  return new Promise((_, reject) => {
    if (signal.aborted) reject(signal.reason)
    signal.addEventListener('abort', () => reject(signal.reason), { once: true })
  })
}

async function readBody(request: Request): Promise<unknown> {
  const text = await request.clone().text()
  if (text === '') return undefined
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

/**
 * 키는 `"METHOD /path"`이고 `{name}`은 경로 한 칸이다. 같은 글자의 키가 패턴보다 먼저다.
 * 맞는 키가 없는 요청은 404를 받고 테스트가 끝날 때 실패로 드러난다(`allowUnhandled`로 끈다).
 */
export function stubApi(routes: Record<string, StubReply>, opts: { allowUnhandled?: boolean } = {}): ApiStub {
  const table = new Map(Object.entries(routes))
  const stub: ApiStub = {
    calls: [],
    unhandled: [],
    callsTo: (route) => stub.calls.filter((c) => matcher(route).test(`${c.method} ${c.path}`)),
    set: (route, r) => {
      table.set(route, r)
    },
  }
  const find = (key: string): { found: boolean; value?: StubReply } => {
    if (table.has(key)) return { found: true, value: table.get(key) }
    for (const [route, value] of table) {
      if (route.includes('{') && matcher(route).test(key)) return { found: true, value }
    }
    return { found: false }
  }
  const answer = async (call: StubCall): Promise<Response> => {
    const { found, value } = find(`${call.method} ${call.path}`)
    if (!found) {
      stub.unhandled.push(call)
      return apiError(404, 'not_found').toResponse()
    }
    const out: unknown = typeof value === 'function' ? await value(call) : value
    return (out instanceof StubResponse ? out : reply(200, out)).toResponse()
  }
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const request = input instanceof Request ? input : new Request(input, init)
    const signal = init?.signal ?? request.signal
    if (signal.aborted) throw signal.reason
    const url = new URL(request.url)
    const call: StubCall = {
      method: request.method,
      path: url.pathname,
      query: url.searchParams,
      headers: request.headers,
      body: await readBody(request),
    }
    stub.calls.push(call)
    return Promise.race([answer(call), rejectOnAbort(signal)])
  })
  watchUnhandled({
    unhandledRoutes: () => (opts.allowUnhandled ? [] : stub.unhandled.map((c) => `${c.method} ${c.path}`)),
  })
  return stub
}

/** API 오류. 화면은 `code`로 문구를 고르고 `message`·`requestId`는 작은 글씨로 덧붙인다. */
import type { Schemas } from '../lib/schema.ts'

/** 서버의 오류 코드에, 응답을 받지 못했거나 읽지 못한 경우 둘을 더한 것. */
export type ApiErrorCode = Schemas['ErrorCode'] | 'network' | 'invalid_response'

interface ApiErrorInit {
  status: number
  code: ApiErrorCode
  message: string
  requestId?: string | null
  details?: Record<string, unknown>
  retryAfterS?: number | null
  cause?: unknown
}

export class ApiError extends Error {
  /** HTTP 상태. 응답이 없으면 0. */
  readonly status: number
  readonly code: ApiErrorCode
  readonly requestId: string | null
  readonly details: Record<string, unknown>
  /** `Retry-After` 헤더(초) 또는 `details.retry_after_s`. */
  readonly retryAfterS: number | null

  constructor(init: ApiErrorInit) {
    super(init.message, { cause: init.cause })
    this.name = 'ApiError'
    this.status = init.status
    this.code = init.code
    this.requestId = init.requestId ?? null
    this.details = init.details ?? {}
    this.retryAfterS = init.retryAfterS ?? null
  }
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

function retryAfter(response: Response, details: Record<string, unknown>): number | null {
  const header = Number(response.headers.get('Retry-After') ?? NaN)
  if (Number.isFinite(header) && header >= 0) return header
  const fromBody = details.retry_after_s
  return typeof fromBody === 'number' && fromBody >= 0 ? fromBody : null
}

/** `response`가 null이면 네트워크 실패다. 본문이 오류 봉투가 아니면 `invalid_response`로 본다. */
export function toApiError(response: Response | null, body: unknown, cause?: unknown): ApiError {
  if (response === null) {
    const timedOut = isRecord(cause) && cause.name === 'TimeoutError'
    const message = timedOut ? '서버가 제때 응답하지 않았습니다' : '서버에 연결하지 못했습니다'
    return new ApiError({ status: 0, code: 'network', message, cause })
  }
  const envelope = isRecord(body) && isRecord(body.error) ? body.error : null
  if (envelope === null || typeof envelope.code !== 'string') {
    return new ApiError({
      status: response.status,
      code: 'invalid_response',
      message: `HTTP ${response.status}: 응답을 해석하지 못했습니다`,
      requestId: response.headers.get('X-Request-Id'),
      retryAfterS: retryAfter(response, {}),
      cause,
    })
  }
  const details = isRecord(envelope.details) ? envelope.details : {}
  return new ApiError({
    status: response.status,
    code: envelope.code as Schemas['ErrorCode'],
    message: typeof envelope.message === 'string' ? envelope.message : envelope.code,
    requestId: typeof envelope.request_id === 'string' ? envelope.request_id : null,
    details,
    retryAfterS: retryAfter(response, details),
    cause,
  })
}

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError
}

/** 잠깐 뒤 같은 요청이 성공할 수 있는가. 나머지는 다시 보내도 같은 답이 온다. */
const RETRYABLE: ReadonlySet<ApiErrorCode> = new Set([
  'network',
  'internal_error',
  'ledger_unavailable',
  'shutting_down',
] satisfies ApiErrorCode[])

export function isRetryable(e: unknown): boolean {
  return isApiError(e) && RETRYABLE.has(e.code)
}

/** 422의 `details.fields`. 없거나 모양이 다르면 빈 배열. */
export function fieldProblems(e: ApiError): { loc: string; type: string }[] {
  const { fields } = e.details
  if (!Array.isArray(fields)) return []
  return fields.flatMap((f: unknown) =>
    isRecord(f) && typeof f.loc === 'string' && typeof f.type === 'string' ? [{ loc: f.loc, type: f.type }] : [],
  )
}

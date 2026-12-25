/**
 * HTTP 클라이언트. 화면에서 네트워크 요청이 나가는 유일한 자리다(구조 검사 A1).
 * 인증은 쿠키이고, 변경 요청에는 세션 조회가 준 CSRF 토큰을 헤더로 붙인다.
 */
import createClient, { type Client, type Middleware } from 'openapi-fetch'
import { API_BASE, DOWNLOAD_TIMEOUT_MS, PROBE_TIMEOUT_MS, REQUEST_TIMEOUT_MS } from '../config.ts'
import type { paths } from '../lib/schema.ts'
import { ApiError, toApiError } from './errors.ts'

export type { Schemas } from '../lib/schema.ts'

let csrfToken: string | null = null
const unauthenticatedHandlers = new Set<() => void>()

/** 로그인·세션 조회가 채우고 로그아웃이 비운다. 메모리에만 둔다. */
export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

/** 세션이 끊긴 응답(401)을 받을 때마다 불린다. 겹쳐 올 수 있으므로 핸들러는 멱등이어야 한다. */
export function onUnauthenticated(handler: () => void): () => void {
  unauthenticatedHandlers.add(handler)
  return () => {
    unauthenticatedHandlers.delete(handler)
  }
}

const security: Middleware = {
  onRequest({ request }) {
    if (csrfToken !== null && request.method !== 'GET' && request.method !== 'HEAD') {
      request.headers.set('X-CSRF-Token', csrfToken)
    }
    return request
  },
  onResponse({ response, schemaPath }) {
    // 로그인 실패와 세션 조회의 401은 부른 쪽이 직접 다룬다.
    if (response.status === 401 && !schemaPath.startsWith('/api/auth/')) {
      for (const handler of [...unauthenticatedHandlers]) handler()
    }
  },
}

/** 부른 쪽의 취소와 기한 가운데 먼저 온 것으로 끊는다. 기한은 본문을 다 받을 때까지 유효하다. */
function fetchWithin(ms: number): (request: Request) => Promise<Response> {
  // 호출할 때의 fetch를 부른다. 모듈을 읽을 때 묶어 두면 나중에 끼운 테스트 대역이 무시된다.
  return (request) =>
    globalThis.fetch(request, { signal: AbortSignal.any([request.signal, AbortSignal.timeout(ms)]) })
}

export const api: Client<paths> = createClient<paths>({
  baseUrl: API_BASE,
  credentials: 'same-origin',
  fetch: fetchWithin(REQUEST_TIMEOUT_MS),
})
api.use(security)

interface CallResult<T> {
  data?: T
  error?: unknown
  response: Response
}

/** `DOMException`은 실행 환경에 따라 `Error`의 인스턴스가 아닐 수 있어 이름으로 가린다. */
function isAbort(e: unknown): boolean {
  return typeof e === 'object' && e !== null && 'name' in e && e.name === 'AbortError'
}

/** 끝까지 받았으면 그 결과를, 끊겼으면 `ApiError`를 던진다. 취소(`AbortError`)는 그대로 다시 던진다. */
async function settle<T>(call: Promise<CallResult<T>>): Promise<CallResult<T>> {
  try {
    return await call
  } catch (e) {
    if (isAbort(e)) throw e
    // 2xx 본문의 JSON이 깨졌을 때만 여기로 온다(오류 응답의 본문은 openapi-fetch가 글자로 넘긴다).
    if (e instanceof SyntaxError) {
      throw new ApiError({ status: 200, code: 'invalid_response', message: '응답 본문이 JSON이 아닙니다', cause: e })
    }
    throw toApiError(null, undefined, e)
  }
}

/** 성공이면 본문, 실패면 `ApiError`. 조회 함수와 명령 제출이 모두 이것을 거친다. */
export async function unwrap<T>(call: Promise<CallResult<T>>): Promise<T> {
  const { data, error, response } = await settle(call)
  if (!response.ok) throw toApiError(response, error)
  if (data === undefined) {
    throw new ApiError({ status: response.status, code: 'invalid_response', message: '응답 본문이 비어 있습니다' })
  }
  return data
}

/** 서버가 요청을 받을 준비가 됐는가. 예외를 내지 않는다. */
export async function probeReady(signal?: AbortSignal): Promise<boolean> {
  try {
    const { response } = await api.GET('/readyz', { signal, fetch: fetchWithin(PROBE_TIMEOUT_MS) })
    return response.status === 200
  } catch {
    return false
  }
}

/** 산출물을 파일로 내려받는다. 실패하면 오류 본문을 저장하지 않고 `ApiError`를 던진다. */
export async function downloadArtifact(id: number, filename: string): Promise<void> {
  const { data, error, response } = await settle(
    api.GET('/api/artifacts/{id}/download', {
      params: { path: { id } },
      parseAs: 'blob',
      fetch: fetchWithin(DOWNLOAD_TIMEOUT_MS),
    }),
  )
  if (!response.ok) throw toApiError(response, error)
  const url = URL.createObjectURL(data ?? new Blob())
  try {
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
  } finally {
    URL.revokeObjectURL(url)
  }
}

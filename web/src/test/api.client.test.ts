import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import {
  api,
  downloadArtifact,
  onUnauthenticated,
  probeReady,
  setCsrfToken,
  unwrap,
} from '../api/client.ts'
import { isApiError } from '../api/errors.ts'
import { DOWNLOAD_TIMEOUT_MS, PROBE_TIMEOUT_MS, REQUEST_TIMEOUT_MS } from '../config.ts'
import { META, SESSION } from './fixtures/meta.ts'
import { apiError, reply, stubApi } from './stubApi.ts'

const failure = async (call: Promise<unknown>) => {
  const outcome = await call.then(
    () => 'resolved',
    (e: unknown) => e,
  )
  if (!isApiError(outcome)) throw new Error(`ApiError가 아닙니다: ${String(outcome)}`)
  return outcome
}

afterEach(() => {
  vi.useRealTimers()
})

it('client_adds_csrf_on_post_only', async () => {
  const stub = stubApi({ 'GET /api/meta': META, 'POST /api/auth/logout': { ok: true } })
  setCsrfToken('token-1')
  await unwrap(api.GET('/api/meta'))
  await unwrap(api.POST('/api/auth/logout'))
  setCsrfToken(null)
  await unwrap(api.POST('/api/auth/logout'))
  expect(stub.calls.map((c) => [c.method, c.headers.get('X-CSRF-Token')])).toEqual([
    ['GET', null],
    ['POST', 'token-1'],
    ['POST', null],
  ])
})

it('every_request_carries_the_session_cookie', async () => {
  // 로그인은 쿠키다. 하나라도 빼고 보내면 그 요청만 401을 받고 로그인 화면으로 튕긴다.
  const seen: [string, string][] = []
  vi.stubGlobal('fetch', async (request: Request) => {
    seen.push([new URL(request.url).pathname, request.credentials])
    return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
  await unwrap(api.GET('/api/meta'))
  await unwrap(api.POST('/api/auth/logout'))
  await downloadArtifact(3, 'report.md')
  expect(seen).toEqual([
    ['/api/meta', 'same-origin'],
    ['/api/auth/logout', 'same-origin'],
    ['/api/artifacts/3/download', 'same-origin'],
  ])
})

it('unwrap_returns_data_on_2xx', async () => {
  stubApi({ 'GET /api/meta': META })
  await expect(unwrap(api.GET('/api/meta'))).resolves.toEqual(META)
})

it('unwrap_throws_api_error_with_code_request_id_details', async () => {
  stubApi({ 'GET /api/meta': apiError(422, 'validation_error', { fields: [{ loc: 'query.year', type: 'int_parsing' }] }) })
  expect(await failure(unwrap(api.GET('/api/meta')))).toMatchObject({
    status: 422,
    code: 'validation_error',
    requestId: 'req-stub',
    message: 'stub validation_error',
    details: { fields: [{ loc: 'query.year', type: 'int_parsing' }] },
  })
})

it('unwrap_maps_network_failure', async () => {
  stubApi({
    'GET /api/meta': () => {
      throw new TypeError('Failed to fetch')
    },
  })
  expect(await failure(unwrap(api.GET('/api/meta')))).toMatchObject({ status: 0, code: 'network' })
})

it('unwrap_rethrows_abort', async () => {
  stubApi({ 'GET /api/meta': () => new Promise(() => {}) })
  const controller = new AbortController()
  const call = unwrap(api.GET('/api/meta', { signal: controller.signal }))
  controller.abort()
  // 취소는 오류 화면이 아니다. 조회 클라이언트가 알아보도록 그대로 던진다.
  const outcome = await call.catch((e: unknown) => e)
  expect(isApiError(outcome)).toBe(false)
  expect(outcome).toMatchObject({ name: 'AbortError' })
})

/** 가짜 타이머로 기한을 흘려보낸다. jsdom의 `AbortSignal.timeout`은 그것을 몰라 같은 일을 하는 것으로 바꿔 끼운다. */
function fakeDeadlines(): void {
  vi.useFakeTimers()
  vi.spyOn(AbortSignal, 'timeout').mockImplementation((ms) => {
    const controller = new AbortController()
    setTimeout(() => controller.abort(new DOMException('', 'TimeoutError')), ms)
    return controller.signal
  })
}

it('unwrap_gives_up_at_the_deadline', async () => {
  fakeDeadlines()
  stubApi({ 'GET /api/meta': () => new Promise(() => {}) })
  const call = failure(unwrap(api.GET('/api/meta')))
  await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS)
  expect(await call).toMatchObject({ status: 0, code: 'network', message: '서버가 제때 응답하지 않았습니다' })
})

it('each_kind_of_request_has_its_own_deadline', async () => {
  fakeDeadlines()
  const never = () => new Promise(() => {})
  stubApi({ 'GET /api/meta': never, 'GET /readyz': never, 'GET /api/artifacts/{id}/download': never })
  const cases: [string, () => Promise<unknown>, number][] = [
    ['보통 요청', () => unwrap(api.GET('/api/meta')), REQUEST_TIMEOUT_MS],
    // 탐침이 오래 걸리면 그만큼 스트림이 다시 붙지 못한다.
    ['탐침', () => probeReady(), PROBE_TIMEOUT_MS],
    // 큰 파일을 보통 요청의 기한에 끊지 않는다.
    ['내려받기', () => downloadArtifact(3, 'report.md'), DOWNLOAD_TIMEOUT_MS],
  ]
  for (const [name, send, ms] of cases) {
    const settled = vi.fn()
    void send().then(settled, settled)
    await vi.advanceTimersByTimeAsync(ms - 1)
    expect(settled, name).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(settled, name).toHaveBeenCalledTimes(1)
  }
})

it('unwrap_invalid_envelope', async () => {
  const html = '<html>502 Bad Gateway</html>'
  const cases: [string, ReturnType<typeof reply>, number, string | null][] = [
    ['프록시의 오류 화면', reply(502, html, { 'Content-Type': 'text/html' }), 502, null],
    // 서버 로그에서 그 요청을 찾을 번호는 본문을 못 읽어도 남긴다.
    ['봉투가 아닌 JSON', reply(500, { detail: 'x' }, { 'X-Request-Id': 'req-9' }), 500, 'req-9'],
    ['빈 2xx', reply(200), 200, null],
    ['깨진 2xx JSON', reply(200, '{"build_id": ', { 'Content-Type': 'application/json' }), 200, null],
  ]
  for (const [name, response, status, requestId] of cases) {
    stubApi({ 'GET /api/meta': response })
    const error = await failure(unwrap(api.GET('/api/meta')))
    expect(error, name).toMatchObject({ code: 'invalid_response', status, requestId })
  }
})

it('retry_after_parsed', async () => {
  const cases: [string, ReturnType<typeof apiError>, number | null][] = [
    ['헤더', apiError(429, 'login_throttled', {}, { 'Retry-After': '30' }), 30],
    ['본문', apiError(429, 'login_throttled', { retry_after_s: 12 }), 12],
    ['둘 다면 헤더', apiError(429, 'login_throttled', { retry_after_s: 12 }, { 'Retry-After': '30' }), 30],
    ['날짜 꼴 헤더는 모른다', apiError(503, 'shutting_down', {}, { 'Retry-After': 'Wed, 23 Dec 2026' }), null],
    ['음수는 모른다', apiError(429, 'login_throttled', {}, { 'Retry-After': '-5' }), null],
    ['없음', apiError(500, 'internal_error'), null],
  ]
  for (const [name, response, expected] of cases) {
    stubApi({ 'GET /api/meta': response })
    expect((await failure(unwrap(api.GET('/api/meta')))).retryAfterS, name).toBe(expected)
  }
})

it('unauthenticated_handler_skips_auth_paths', async () => {
  const handler = vi.fn()
  const stop = onUnauthenticated(handler)
  stubApi({
    'GET /api/auth/session': apiError(401, 'unauthenticated'),
    'POST /api/auth/login': apiError(401, 'unauthenticated'),
    'GET /api/overview': apiError(401, 'unauthenticated'),
    'GET /api/risk/status': apiError(403, 'origin_rejected'),
  })
  await failure(unwrap(api.GET('/api/auth/session')))
  await failure(unwrap(api.POST('/api/auth/login', { body: { username: 'a', password: 'b' } })))
  await failure(unwrap(api.GET('/api/risk/status')))
  expect(handler).not.toHaveBeenCalled()
  await failure(unwrap(api.GET('/api/overview')))
  expect(handler).toHaveBeenCalledTimes(1)
  stop()
  await failure(unwrap(api.GET('/api/overview')))
  expect(handler).toHaveBeenCalledTimes(1)
})

it('probe_ready_never_throws', async () => {
  const cases: [unknown, boolean][] = [
    [{ status: 'ready', profile: 'sim' }, true],
    [apiError(503, 'shutting_down'), false],
    [
      () => {
        throw new TypeError('Failed to fetch')
      },
      false,
    ],
  ]
  for (const [answer, expected] of cases) {
    stubApi({ 'GET /readyz': answer })
    expect(await probeReady()).toBe(expected)
  }
  stubApi({ 'GET /readyz': () => new Promise(() => {}) })
  const controller = new AbortController()
  const probe = probeReady(controller.signal)
  controller.abort()
  expect(await probe).toBe(false)
})

it('array_query_repeats_param', async () => {
  const stub = stubApi({ 'GET /api/orders': { items: [], next_cursor: null } })
  await unwrap(
    api.GET('/api/orders', { params: { query: { states: ['SUBMITTED', 'UNKNOWN'], symbol: undefined, side: null } } }),
  )
  expect(stub.calls[0]?.query.toString()).toBe('states=SUBMITTED&states=UNKNOWN')
})

it('path_param_encoded', async () => {
  const stub = stubApi({ 'GET /api/intents/{intent_id}': {} })
  const id = 'int:run:2026-12-23/cycle 0910?x'
  await unwrap(api.GET('/api/intents/{intent_id}', { params: { path: { intent_id: id } } }))
  const last = stub.calls[0]?.path.replace('/api/intents/', '') ?? ''
  expect(last).not.toContain('/')
  expect(decodeURIComponent(last)).toBe(id)
})

it('login_body_is_json', async () => {
  const stub = stubApi({ 'POST /api/auth/login': SESSION })
  await unwrap(api.POST('/api/auth/login', { body: { username: 'a', password: 'b' } }))
  expect(stub.calls[0]?.body).toEqual({ username: 'a', password: 'b' })
  expect(stub.calls[0]?.headers.get('Content-Type')).toBe('application/json')
})

let clicked: { href: string; download: string }[] = []
beforeEach(() => {
  clicked = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click(this: HTMLAnchorElement) {
    clicked.push({ href: this.href, download: this.download })
  })
})

it('download_saves_the_body_under_its_name', async () => {
  const saved: Blob[] = []
  vi.spyOn(URL, 'createObjectURL').mockImplementation((blob) => {
    saved.push(blob as Blob)
    return 'blob:report'
  })
  const revoked = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
  const stub = stubApi({ 'GET /api/artifacts/{id}/download': reply(200, '# 일일 리포트', { 'Content-Type': 'text/markdown' }) })
  await downloadArtifact(3, 'report.md')
  expect(stub.callsTo('GET /api/artifacts/3/download')).toHaveLength(1)
  expect(clicked).toEqual([{ href: 'blob:report', download: 'report.md' }])
  expect(await saved[0]?.text()).toBe('# 일일 리포트')
  expect(revoked).toHaveBeenCalledWith('blob:report')
})

it('download_error_does_not_save', async () => {
  const create = vi.spyOn(URL, 'createObjectURL')
  stubApi({ 'GET /api/artifacts/{id}/download': apiError(404, 'not_found') })
  expect(await failure(downloadArtifact(3, 'report.md'))).toMatchObject({ status: 404, code: 'not_found' })
  expect(create).not.toHaveBeenCalled()
  expect(clicked).toEqual([])
})

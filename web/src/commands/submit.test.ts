import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setCsrfToken } from '../api/client.ts'
import { toApiError } from '../api/errors.ts'
import { COMMAND_POLL_RETRY_MS, COMMAND_POLL_WAIT_MS, COMMAND_TRACK_MAX_MS } from '../config.ts'
import { setBootMeta, setLock } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { aCommandOut } from '../test/fixtures/entities.ts'
import { META } from '../test/fixtures/meta.ts'
import { apiError, reply, stubApi } from '../test/stubApi.ts'
import { type CommandInput, COMMANDS, type CommandType } from './catalogue.ts'
import {
  classifyRefusal,
  failureText,
  isAboutContent,
  isTerminal,
  type RefusalKind,
  submitCommand,
  trackCommand,
} from './submit.ts'

const KEY = '11111111-2222-4333-8444-555555555555'
const opts = { idempotencyKey: KEY }

/** 명령마다 필수 칸을 채운 입력. */
const FILLED: { readonly [T in CommandType]: CommandInput<T> } = {
  'trading.kill': { path: {}, body: {} },
  'trading.pause': { path: {}, body: {} },
  'trading.resume': { path: {}, body: {}, expectVersion: 3 },
  'trading.reset': { path: {}, body: { ack_reasons: ['operator_kill'] }, expectVersion: 3 },
  'trading.flatten': { path: {}, body: { scope: 'all' } },
  'order.cancel': { path: { order_id: 17 }, body: {} },
  'order.cancel_all': { path: {}, body: { scope: 'all' } },
  'order.manual_exit': { path: { symbol: '005930' }, body: { qty: 5, urgency: 'urgent' } },
  'order.resolve_unknown': { path: { order_id: 17 }, body: { action: 'declare_absent' } },
  'approval.decide': { path: { approval_id: 'apv:1' }, body: { verdict: 'approve' } },
  'agent.run_now': { path: {}, body: {} },
  'settings.set': { path: { key: 'RISK_MAX_POSITIONS' }, body: { value: 5 }, expectVersion: 4 },
  'calendar.set_day': { path: { date: '2026-12-31' }, body: { is_open: false, kind: 'holiday' } },
  'symbol.block': { path: {}, body: { symbol: '005930', scope: 'ALL' } },
  'symbol.unblock': { path: { symbol: '005930' }, body: { scope: 'ALL' } },
  'reconcile.run': { path: {}, body: { scope: 'FULL' } },
  'reconcile.resolve_diff': { path: { diff_id: 3 }, body: { action: 'accept_broker' } },
  'scheduler.run_job': { path: { job_id: 'close' }, body: {} },
  'report.export': { path: {}, body: { date_from: '2026-12-21', date_to: '2026-12-23' } },
  'backup.run': { path: {}, body: {} },
  'notify.test': { path: {}, body: {} },
}

interface OpenApi {
  paths: Record<string, { post: { requestBody: { content: Record<string, { schema: { $ref: string } }> } } }>
  components: {
    schemas: Record<string, { properties: object; required?: string[]; additionalProperties?: boolean }>
  }
}
const [openapi] = Object.values(import.meta.glob<OpenApi>('../../openapi.json', { eager: true, import: 'default' }))

/** 명령의 본문 모델. 서버는 모델에 없는 칸이 하나라도 있으면 422로 거절한다. */
function bodySchema(type: CommandType) {
  const { $ref } = openapi!.paths[COMMANDS[type].path]!.post.requestBody.content['application/json']!.schema
  return openapi!.components.schemas[$ref.split('/').at(-1)!]!
}

beforeEach(() => {
  setBootMeta(META)
  setCsrfToken('csrf-test')
})

afterEach(() => {
  vi.useRealTimers()
})

describe('submitCommand', () => {
  it('post_has_key_csrf_expect_profile', async () => {
    const stub = stubApi({ 'POST /api/control/kill': aCommandOut({ type: 'trading.kill' }) })
    await submitCommand('trading.kill', { path: {}, body: { reason_text: '점검' } }, opts)
    expect(stub.calls).toHaveLength(1)
    const [{ headers, body }] = stub.calls
    expect(headers.get('Idempotency-Key')).toBe(KEY)
    expect(headers.get('X-CSRF-Token')).toBe('csrf-test')
    expect(headers.get('Content-Type')).toContain('application/json')
    expect(body).toEqual({ expect: { profile: 'sim-live' }, reason_text: '점검' })
  })

  it('path_params_fill_url', async () => {
    const stub = stubApi({ 'POST /api/orders/{order_id}/cancel': aCommandOut({ type: 'order.cancel' }) })
    await submitCommand('order.cancel', { path: { order_id: 17 }, body: {} }, opts)
    expect(stub.calls[0]).toMatchObject({ path: '/api/orders/17/cancel', body: { expect: { profile: 'sim-live' } } })
  })

  it('expect_version_sent_when_versioned', async () => {
    const stub = stubApi({ 'POST /api/control/resume': aCommandOut({ type: 'trading.resume' }) })
    await submitCommand('trading.resume', { path: {}, body: {}, expectVersion: 0 }, opts)
    expect(stub.calls[0]?.body).toEqual({ expect: { profile: 'sim-live', version: 0 } })
  })

  it('version_not_sent_when_command_has_none', async () => {
    const stub = stubApi({ 'POST /api/control/pause': aCommandOut() })
    await submitCommand('trading.pause', { path: {}, body: {}, expectVersion: 3 }, opts)
    expect(stub.calls[0]?.body).toEqual({ expect: { profile: 'sim-live' } })
  })

  it('missing_expect_version_throws', async () => {
    const stub = stubApi({})
    await expect(submitCommand('trading.resume', { path: {}, body: {} }, opts)).rejects.toThrow('expectVersion')
    expect(stub.calls).toEqual([])
  })

  it('confirm_profile_only_when_given', async () => {
    const stub = stubApi({ 'POST /api/settings/runtime/{key}': aCommandOut({ type: 'settings.set' }) })
    const input = { path: { key: 'RISK_MAX_POSITIONS' }, body: { value: 5 }, expectVersion: 4 }
    await submitCommand('settings.set', input, opts)
    await submitCommand('settings.set', input, { ...opts, confirmProfile: 'sim-live' })
    expect(stub.calls.map((c) => c.body)).toEqual([
      { expect: { profile: 'sim-live', version: 4 }, value: 5 },
      { expect: { profile: 'sim-live', version: 4 }, value: 5, confirm_profile: 'sim-live' },
    ])
  })

  /** 화면은 어느 명령이든 이름 확인까지 올릴 수 있다(4.9절 `level`). 그래도 서버가 받는 본문이어야 한다. */
  it.each(Object.keys(COMMANDS) as CommandType[])('body_fits_contract_at_any_level: %s', async (type) => {
    const stub = stubApi({ [`POST ${COMMANDS[type].path}`]: aCommandOut({ type }) })
    await submitCommand(type, FILLED[type], opts)
    await submitCommand(type, FILLED[type], { ...opts, confirmProfile: 'sim-live' })
    const { properties, required = [], additionalProperties } = bodySchema(type)
    const known = Object.keys(properties)
    const [plain, raised] = stub.calls.map((c) => Object.keys(c.body as object))
    expect(additionalProperties).toBe(false)
    for (const keys of [plain, raised]) expect(known).toEqual(expect.arrayContaining(keys!))
    expect(raised).toEqual(expect.arrayContaining(required))
    // 이름을 받는 명령에서는 빠뜨리지 않는다.
    expect(raised!.includes('confirm_profile')).toBe(known.includes('confirm_profile'))
  })

  it('status_200_and_202_same', async () => {
    const stub = stubApi({})
    for (const [status, command] of [
      [200, aCommandOut()],
      [202, aCommandOut({ status: 'pending', result: null, finished_at: null })],
    ] as const) {
      stub.set('POST /api/control/pause', reply(status, command))
      await expect(submitCommand('trading.pause', { path: {}, body: {} }, opts)).resolves.toEqual(command)
    }
  })

  it('locked_never_leaves_browser', async () => {
    const stub = stubApi({})
    setLock('version_skew')
    const error: unknown = await submitCommand('trading.pause', { path: {}, body: {} }, opts).catch((e: unknown) => e)
    expect(classifyRefusal(error)).toMatchObject({ kind: 'locked', error: null })
    expect(stub.calls).toEqual([])
  })
})

describe('trackCommand', () => {
  const running = aCommandOut({ status: 'running', result: null, finished_at: null })
  const pending = { ...running, status: 'pending' as const }

  it.each([
    ['pending', false],
    ['running', false],
    ['succeeded', true],
    ['failed', true],
    ['rejected', true],
    ['expired', true],
  ] as const)('is_terminal: %s', (status, expected) => {
    expect(isTerminal(status)).toBe(expected)
  })

  it('track_polls_until_terminal', async () => {
    vi.useFakeTimers()
    const answers = [pending, running, aCommandOut()]
    const stub = stubApi({ 'GET /api/commands/{id}': () => answers.shift() })
    const seen: Schemas['CommandStatus'][] = []
    await expect(trackCommand(7, (c) => seen.push(c.status))).resolves.toEqual(aCommandOut())
    expect(seen).toEqual(['pending', 'running', 'succeeded'])
    expect(stub.calls.map((c) => [c.path, c.query.get('wait_ms')])).toEqual(
      Array(3).fill(['/api/commands/7', String(COMMAND_POLL_WAIT_MS)]),
    )
    expect(vi.getTimerCount()).toBe(0)
  })

  it.each([
    ['연결 실패', () => Promise.reject(new TypeError('network'))],
    ['원장 잠김', () => apiError(503, 'ledger_unavailable')],
    ['서버 종료 중', () => apiError(503, 'shutting_down')],
    ['서버 오류', () => apiError(500, 'internal_error')],
  ])('track_retries_retryable: %s', async (_, fail) => {
    vi.useFakeTimers()
    const answers = [fail, () => aCommandOut()]
    const stub = stubApi({ 'GET /api/commands/{id}': () => answers.shift()!() })
    const done = trackCommand(7)
    await vi.advanceTimersByTimeAsync(COMMAND_POLL_RETRY_MS - 1)
    expect(stub.calls).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    await expect(done).resolves.toEqual(aCommandOut())
    expect(stub.calls).toHaveLength(2)
  })

  it.each([
    [401, 'unauthenticated'],
    [404, 'not_found'],
  ] as const)('track_stops_on_final_error: %d', async (status, code) => {
    const stub = stubApi({ 'GET /api/commands/{id}': apiError(status, code) })
    await expect(trackCommand(7)).rejects.toMatchObject({ code })
    expect(stub.calls).toHaveLength(1)
  })

  it.each([
    [
      '끝나지 않는 명령',
      () => new Promise((resolve) => setTimeout(() => resolve(running), COMMAND_POLL_WAIT_MS)),
      COMMAND_TRACK_MAX_MS / COMMAND_POLL_WAIT_MS,
    ],
    ['답이 없는 요청', () => new Promise(() => {}), 1],
  ])('track_gives_up_after_max: %s', async (_, answer, polls) => {
    vi.useFakeTimers()
    const stub = stubApi({ 'GET /api/commands/{id}': answer })
    const outcome = trackCommand(7).catch((e: Error) => e.message)
    let settled = false
    void outcome.then(() => {
      settled = true
    })
    await vi.advanceTimersByTimeAsync(COMMAND_TRACK_MAX_MS - 1)
    expect(settled).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    await expect(outcome).resolves.toBe('track_timeout')
    expect(stub.calls.length).toBe(polls)
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('거절의 분류', () => {
  const ROWS: [status: number, code: string, kind: RefusalKind, message: string][] = [
    [401, 'unauthenticated', 'session', '로그인이 필요합니다'],
    [409, 'expectation_failed', 'locked', '서버 프로필이 화면과 다릅니다'],
    [422, 'validation_error', 'refused', '입력값을 확인하세요'],
    [400, 'bad_request', 'refused', '요청 형식이 올바르지 않습니다'],
    [404, 'not_found', 'refused', '대상을 찾을 수 없습니다'],
    [413, 'payload_too_large', 'refused', '요청이 너무 큽니다'],
    [415, 'unsupported_media_type', 'refused', '지원하지 않는 형식입니다'],
    [428, 'idempotency_key_required', 'refused', '요청 키가 없습니다'],
    [409, 'idempotency_key_reuse', 'refused', '요청 키가 겹쳤습니다 — 다시 시도하세요'],
    [403, 'csrf_failed', 'refused', '보안 토큰이 맞지 않습니다 — 다시 시도하세요'],
    [403, 'origin_rejected', 'refused', '허용되지 않은 접속 주소입니다'],
    [503, 'trader_unavailable', 'refused', '트레이더 응답 없음 — 위험을 늘리는 명령은 받을 수 없습니다'],
    [
      503,
      'ledger_unavailable',
      'unconfirmed',
      '원장이 잠시 응답하지 않습니다 — 요청이 접수됐는지 확인하지 못했습니다',
    ],
    [503, 'shutting_down', 'unconfirmed', '서버가 종료 중입니다 — 요청이 접수됐는지 확인하지 못했습니다'],
    [500, 'internal_error', 'unconfirmed', '서버 오류가 발생했습니다 — 요청이 접수됐는지 확인하지 못했습니다'],
  ]

  it.each(ROWS)('classify_refusal_matrix: %d %s', (status, code, kind, message) => {
    const body = { error: { code, message: '서버 문구', request_id: 'req-1', details: {} } }
    const refusal = classifyRefusal(toApiError(new Response(null, { status }), body))
    expect(refusal).toMatchObject({ kind, message, fields: [], error: { code, requestId: 'req-1' } })
  })

  it.each([
    ['연결 실패', toApiError(null, undefined), '서버에 연결할 수 없습니다'],
    ['읽지 못한 200', toApiError(new Response(null, { status: 200 }), 'x'), '서버 응답을 해석할 수 없습니다'],
    ['프록시의 502', toApiError(new Response(null, { status: 502 }), '<html>'), '서버 응답을 해석할 수 없습니다'],
  ])('classify_refusal_matrix: %s', (_, error, label) => {
    expect(classifyRefusal(error)).toEqual({
      kind: 'unconfirmed',
      message: `${label} — 요청이 접수됐는지 확인하지 못했습니다`,
      fields: [],
      error,
    })
  })

  it.each([
    ['body.confirm_profile', 'confirm_mismatch', 'escalate', '프로필 이름이 일치하지 않습니다'],
    ['body.confirm_profile', 'string_too_long', 'refused', '입력값을 확인하세요'],
    ['body.value', 'confirm_mismatch', 'refused', '입력값을 확인하세요'],
  ])('classify_refusal_matrix: 422 %s %s', (loc, type, kind, message) => {
    const fields = [{ loc, type }]
    const body = { error: { code: 'validation_error', message: 'x', request_id: 'r', details: { fields } } }
    const refusal = classifyRefusal(toApiError(new Response(null, { status: 422 }), body))
    expect(refusal).toMatchObject({ kind, message, fields })
    expect(isAboutContent(refusal)).toBe(true)
  })

  it('unknown_error_is_unconfirmed', () => {
    expect(classifyRefusal(new Error('뜻밖의 오류'))).toEqual({
      kind: 'unconfirmed',
      message: '요청이 접수됐는지 확인하지 못했습니다',
      fields: [],
      error: null,
    })
  })

  it.each([
    [422, 'validation_error', true],
    [404, 'not_found', true],
    // 그 키의 행이 이미 있다. 앞서 보낸 요청이 접수됐다는 뜻이다.
    [409, 'idempotency_key_reuse', false],
    [403, 'csrf_failed', false],
    [403, 'origin_rejected', false],
    [503, 'trader_unavailable', false],
    [401, 'unauthenticated', false],
    [409, 'expectation_failed', false],
    [500, 'internal_error', false],
  ])('is_about_content: %d %s', (status, code, expected) => {
    const body = { error: { code, message: 'x', request_id: 'r', details: {} } }
    expect(isAboutContent(classifyRefusal(toApiError(new Response(null, { status }), body)))).toBe(expected)
  })
})

describe('실패의 이유', () => {
  it.each([
    [{ status: 'expired', error_code: null }, '시간 안에 처리되지 않아 만료되었습니다'],
    [{ status: 'rejected', error_code: 'state_forbidden' }, '현재 거래 상태에서는 할 수 없습니다'],
    [{ status: 'failed', error_code: 'timeout' }, '처리 시간이 초과되었습니다'],
    [{ status: 'failed', error_code: null }, '처리하지 못했습니다'],
  ] as const)('failure_text: %j', (over, text) => {
    expect(failureText(aCommandOut(over))).toBe(text)
  })
})

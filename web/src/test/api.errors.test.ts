import { expect, it } from 'vitest'
import { ApiError, type ApiErrorCode, fieldProblems, isApiError, isRetryable, toApiError } from '../api/errors.ts'
import { API_ERROR_LABEL } from '../lib/labels.ts'

const errorOf = (code: ApiErrorCode, details: Record<string, unknown> = {}) =>
  new ApiError({ status: 0, code, message: code, details })

it('is_retryable_matrix', () => {
  const retryable = ['network', 'internal_error', 'ledger_unavailable', 'shutting_down']
  for (const code of Object.keys(API_ERROR_LABEL) as ApiErrorCode[]) {
    expect(isRetryable(errorOf(code)), code).toBe(retryable.includes(code))
  }
  // 우리 쪽 오류가 아닌 것(취소, 코드의 잘못)은 다시 보내지 않는다.
  for (const other of [new Error('network'), new DOMException('', 'AbortError'), null, 'network']) {
    expect(isRetryable(other)).toBe(false)
  }
})

it('field_problems_extracts', () => {
  const fields = [
    { loc: 'body.username', type: 'missing' },
    { loc: 'query.from', type: 'range_inverted' },
  ]
  expect(fieldProblems(errorOf('validation_error', { fields }))).toEqual(fields)
  // 모양이 어긋난 항목은 버리고 나머지를 살린다.
  expect(fieldProblems(errorOf('validation_error', { fields: [{ loc: 'a' }, null, 'x', fields[0]] }))).toEqual([
    fields[0],
  ])
  expect(fieldProblems(errorOf('validation_error'))).toEqual([])
  expect(fieldProblems(errorOf('validation_error', { fields: 'x' }))).toEqual([])
})

it('to_api_error_reads_envelope', () => {
  const body = { error: { code: 'not_found', message: '없음', request_id: 'req-1', details: { id: 3 } } }
  const error = toApiError(new Response(null, { status: 404 }), body)
  expect(isApiError(error)).toBe(true)
  expect(error).toMatchObject({
    status: 404,
    code: 'not_found',
    message: '없음',
    requestId: 'req-1',
    details: { id: 3 },
    retryAfterS: null,
  })
})

it('to_api_error_without_response_is_network', () => {
  const cause = new TypeError('Failed to fetch')
  expect(toApiError(null, undefined, cause)).toMatchObject({ status: 0, code: 'network', cause })
  const late = toApiError(null, undefined, new DOMException('', 'TimeoutError'))
  expect(late.code).toBe('network')
  expect(late.message).toBe('서버가 제때 응답하지 않았습니다')
})

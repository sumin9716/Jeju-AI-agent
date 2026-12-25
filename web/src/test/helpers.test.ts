import { screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api, unwrap } from '../api/client.ts'
import { FakeEventSource } from './fakeEventSource.ts'
import { contract, eventOf, frameData, helloOf, tickOf } from './fixtures/frames.ts'
import { META } from './fixtures/meta.ts'
import { takeProblems } from './guards.ts'
import { apiError, reply, stubApi } from './stubApi.ts'

beforeEach(() => {
  // 앞 테스트가 켜 둔 가짜 타이머(`slow_screens_are_waited_for`)는 여기까지 오지 않는다.
  expect(vi.isFakeTimers()).toBe(false)
})

afterEach(() => {
  // 일부러 만든 문제가 이 파일의 실패가 되지 않게, 각 테스트가 스스로 비웠는지 확인한다.
  expect(takeProblems()).toEqual([])
})

it('stub_unhandled_fails_test', async () => {
  const stub = stubApi({})
  const response = await fetch('http://localhost:3000/api/nowhere')
  expect(response.status).toBe(404)
  expect(await response.json()).toMatchObject({ error: { code: 'not_found' } })
  expect(stub.unhandled).toHaveLength(1)
  // `setup.ts`의 afterEach가 이 목록이 비어 있지 않으면 테스트를 실패시킨다.
  expect(takeProblems()).toEqual(['답을 정하지 않은 요청: GET /api/nowhere'])

  stubApi({}, { allowUnhandled: true })
  await fetch('http://localhost:3000/api/nowhere')
  expect(takeProblems()).toEqual([])
})

it('console_error_fails_test', () => {
  console.error('무언가 잘못됐다', new Error('원인'))
  const [problem] = takeProblems()
  expect(problem).toContain('무언가 잘못됐다')
  expect(problem).toContain('원인')
})

it('stub_pattern_match', async () => {
  const stub = stubApi({
    'GET /api/orders/{order_id}': (call: { path: string }) => ({ from: 'pattern', path: call.path }),
    'GET /api/orders/7': { from: 'exact' },
    'GET /api/orders': { from: 'list' },
    'POST /api/orders/{order_id}/cancel': reply(202, { ok: true }, { 'X-Test': '1' }),
  })
  const get = async (path: string, init?: RequestInit) => fetch(`http://localhost:3000${path}`, init)
  expect(await (await get('/api/orders/7')).json()).toEqual({ from: 'exact' })
  expect(await (await get('/api/orders/8')).json()).toEqual({ from: 'pattern', path: '/api/orders/8' })
  expect(await (await get('/api/orders?live=true')).json()).toEqual({ from: 'list' })
  const posted = await get('/api/orders/8/cancel', { method: 'POST', body: JSON.stringify({ reason: 'x' }) })
  expect([posted.status, posted.headers.get('X-Test')]).toEqual([202, '1'])
  expect(stub.callsTo('GET /api/orders/{order_id}').map((c) => c.path)).toEqual(['/api/orders/7', '/api/orders/8'])
  expect(stub.callsTo('GET /api/orders')[0]?.query.get('live')).toBe('true')
  expect(stub.callsTo('POST /api/orders/8/cancel')[0]?.body).toEqual({ reason: 'x' })

  stub.set('GET /api/orders/7', apiError(404, 'not_found'))
  expect((await get('/api/orders/7')).status).toBe(404)
  expect(stub.unhandled).toEqual([])
})

it('unstubbed_requests_never_leave_the_process', async () => {
  await expect(unwrap(api.GET('/api/meta'))).rejects.toMatchObject({ code: 'network' })
})

it('slow_screens_are_waited_for', async () => {
  vi.useFakeTimers()
  const late = document.createElement('p')
  late.textContent = '늦게 온 화면'
  setTimeout(() => document.body.append(late), 4_000)
  expect(await screen.findByText('늦게 온 화면')).toBe(late)
  late.remove()
})

it('fake_es_emit_sets_last_event_id', () => {
  FakeEventSource.install()
  const es = new EventSource('/api/stream')
  const fake = FakeEventSource.last()
  expect(fake).toBe(es)
  const seen: [string, string, unknown][] = []
  es.addEventListener('message', (e) => seen.push([e.type, e.lastEventId, JSON.parse(e.data as string)]))
  es.addEventListener('tick', (e) => seen.push([e.type, e.lastEventId, JSON.parse(e.data as string)]))
  fake.emitOpen()
  expect(es.readyState).toBe(EventSource.OPEN)
  fake.emit('message', { id: 1 }, '5f3a9c1e-1')
  fake.emit('tick', { now: 'x' })
  expect(seen).toEqual([
    ['message', '5f3a9c1e-1', { id: 1 }],
    ['tick', '', { now: 'x' }],
  ])
  const failed = vi.fn()
  es.onerror = failed
  fake.emitError(2)
  expect(failed).toHaveBeenCalledTimes(1)
  // 닫힌 뒤에는 브라우저처럼 아무것도 오지 않는다.
  fake.emit('tick', { now: 'y' })
  fake.emitError(0)
  expect(seen).toHaveLength(2)
  expect(failed).toHaveBeenCalledTimes(1)
})

it('frame_fixtures_match_boot_meta', () => {
  // 셸이 `hello`를 부팅 메타와 비교한다. 표본끼리 어긋나면 모든 화면 테스트가 잠긴다.
  expect(helloOf()).toMatchObject(META)
  expect(contract.contract_version).toBe(META.contract_version)
  expect(tickOf({ last_event_id: 9 }).last_event_id).toBe(9)
  expect(eventOf(12, { severity: 'warning' })).toMatchObject({ id: 12, severity: 'warning' })
  const copy = frameData<{ now: string }>('tick')
  copy.now = '고침'
  expect(frameData<{ now: string }>('tick').now).not.toBe('고침')
  expect(() => frameData('no_such_frame')).toThrow('no_such_frame')
})

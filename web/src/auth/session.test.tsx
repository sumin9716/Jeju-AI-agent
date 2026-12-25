import { act, renderHook, waitFor } from '@testing-library/react'
import { type QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { beforeEach, expect, it, vi } from 'vitest'
import { api, setCsrfToken, unwrap } from '../api/client.ts'
import { qk } from '../api/keys.ts'
import { runtime, setBootMeta } from '../lib/runtime.ts'
import { META, SESSION } from '../test/fixtures/meta.ts'
import { makeTestQueryClient } from '../test/render.tsx'
import { apiError, type StubCall, stubApi } from '../test/stubApi.ts'
import { installAuthHooks, lastSignOutReason, login, logout, signOutLocal, useSession } from './session.ts'

let client: QueryClient
beforeEach(() => {
  client = makeTestQueryClient()
  setBootMeta(META)
})

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={client}>{children}</QueryClientProvider>
)

/** 변경 요청에 붙는 토큰은 밖에서 읽을 수 없으므로 실제로 하나 보내 확인한다. */
async function csrfOnNextPost(): Promise<string | null> {
  const stub = stubApi({ 'POST /api/control/pause': {} })
  await unwrap(api.POST('/api/control/pause', { body: { reason: null, expect: null } as never }))
  return stub.calls[0]?.headers.get('X-CSRF-Token') ?? null
}

it('session_401_is_signed_out', async () => {
  stubApi({ 'GET /api/auth/session': apiError(401, 'unauthenticated') })
  const { result } = renderHook(() => useSession(), { wrapper })
  expect(result.current).toEqual({ status: 'loading', session: null })
  await waitFor(() => expect(result.current).toEqual({ status: 'signed_out', session: null }))
})

it('session_200_signs_in_and_sets_csrf', async () => {
  stubApi({ 'GET /api/auth/session': SESSION })
  const { result } = renderHook(() => useSession(), { wrapper })
  await waitFor(() => expect(result.current).toEqual({ status: 'signed_in', session: SESSION }))
  expect(await csrfOnNextPost()).toBe(SESSION.csrf_token)
})

it('login_sets_csrf_and_cache', async () => {
  const stub = stubApi({ 'POST /api/auth/login': { ...SESSION, csrf_token: 'fresh' } })
  const session = await login(client, 'operator', 'secret')
  expect(stub.calls[0]?.body).toEqual({ username: 'operator', password: 'secret' })
  expect(session.csrf_token).toBe('fresh')
  expect(client.getQueryData(qk.auth.session)).toEqual(session)
  expect(runtime.get().lock).toBeNull()
  expect(await csrfOnNextPost()).toBe('fresh')
})

it('login_forgets_why_the_last_session_ended', async () => {
  client.setQueryData(qk.auth.session, SESSION)
  signOutLocal(client, 'expired')
  expect(lastSignOutReason()).toBe('expired')
  stubApi({ 'POST /api/auth/login': SESSION })
  await login(client, 'operator', 'secret')
  expect(lastSignOutReason()).toBeNull()
})

it('login_failure_changes_nothing', async () => {
  client.setQueryData(qk.auth.session, null)
  stubApi({ 'POST /api/auth/login': apiError(401, 'unauthenticated') })
  await expect(login(client, 'operator', 'wrong')).rejects.toMatchObject({ status: 401 })
  expect(client.getQueryData(qk.auth.session)).toBeNull()
  expect(await csrfOnNextPost()).toBeNull()
})

it('login_beats_a_late_session_answer', async () => {
  // 처음 연 화면의 세션 조회가 아직 안 끝났는데 로그인이 먼저 성공한 경우.
  let release = () => {}
  const late = new Promise<void>((resolve) => {
    release = resolve
  })
  stubApi({
    'GET /api/auth/session': async () => {
      await late
      return apiError(401, 'unauthenticated')
    },
    'POST /api/auth/login': SESSION,
  })
  const { result } = renderHook(() => useSession(), { wrapper })
  await act(() => login(client, 'operator', 'secret'))
  release()
  await act(async () => {
    await Promise.resolve()
  })
  await waitFor(() => expect(result.current.status).toBe('signed_in'))
  expect(await csrfOnNextPost()).toBe(SESSION.csrf_token)
})

it('login_profile_mismatch_locks', async () => {
  stubApi({ 'POST /api/auth/login': { ...SESSION, profile: 'prod-live' } })
  await login(client, 'operator', 'secret')
  expect(runtime.get().lock).toBe('profile_mismatch')
})

it('logout_clears_queries_keeps_meta', async () => {
  client.setQueryData(qk.auth.session, SESSION)
  setCsrfToken(SESSION.csrf_token)
  client.setQueryData(qk.meta, META)
  client.setQueryData(qk.overview, { equity: 1 })
  client.setQueryData(qk.orders.list({}, null), { items: [] })
  const stub = stubApi({ 'POST /api/auth/logout': { ok: true } })
  await logout(client)
  expect(stub.callsTo('POST /api/auth/logout')).toHaveLength(1)
  expect(client.getQueryData(qk.auth.session)).toBeNull()
  expect(client.getQueryData(qk.meta)).toEqual(META)
  expect(client.getQueryCache().getAll().map((query) => query.queryKey)).toEqual([qk.auth.session, qk.meta])
  expect(lastSignOutReason()).toBe('logout')
  expect(await csrfOnNextPost()).toBeNull()
})

it('logout_of_a_dead_session_still_leaves', async () => {
  client.setQueryData(qk.auth.session, SESSION)
  stubApi({ 'POST /api/auth/logout': apiError(401, 'unauthenticated') })
  await logout(client)
  expect(client.getQueryData(qk.auth.session)).toBeNull()
})

it('logout_failure_keeps_session', async () => {
  client.setQueryData(qk.auth.session, SESSION)
  client.setQueryData(qk.overview, { equity: 1 })
  stubApi({ 'POST /api/auth/logout': apiError(503, 'ledger_unavailable') })
  await expect(logout(client)).rejects.toMatchObject({ code: 'ledger_unavailable' })
  expect(client.getQueryData(qk.auth.session)).toEqual(SESSION)
  expect(client.getQueryData(qk.overview)).toEqual({ equity: 1 })
})

it('logout_is_not_an_expiry', async () => {
  // 서버는 로그아웃에 답하기 전에 그 세션의 스트림부터 `bye {session_expired}`로 닫는다.
  client.setQueryData(qk.auth.session, SESSION)
  stubApi({
    'POST /api/auth/logout': () => {
      signOutLocal(client, 'expired')
      return { ok: true }
    },
  })
  await logout(client)
  expect(client.getQueryData(qk.auth.session)).toBeNull()
  expect(lastSignOutReason()).toBe('logout')
  // 로그아웃이 끝난 다음의 만료는 만료다.
  client.setQueryData(qk.auth.session, SESSION)
  signOutLocal(client, 'expired')
  expect(lastSignOutReason()).toBe('expired')
})

it('logout_whose_answer_is_lost_is_judged_by_the_session', async () => {
  const cases = [
    ['스트림이 먼저 끝났다고 알렸다', true],
    ['아무것도 듣지 못했다', false],
  ] as const
  for (const [name, closed] of cases) {
    client.setQueryData(qk.auth.session, SESSION)
    stubApi({
      'POST /api/auth/logout': () => {
        if (closed) signOutLocal(client, 'expired')
        throw new TypeError('Failed to fetch')
      },
    })
    const outcome = await logout(client).catch((e: unknown) => e)
    if (closed) {
      // 이미 로그인 화면이다. "로그아웃하지 못했습니다"는 거짓말이 된다.
      expect(outcome, name).toBeUndefined()
      expect(lastSignOutReason(), name).toBe('logout')
    } else {
      expect(outcome, name).toMatchObject({ code: 'network' })
      expect(client.getQueryData(qk.auth.session), name).toEqual(SESSION)
      // 실패한 로그아웃이 그 뒤의 만료를 로그아웃으로 바꾸지 않는다.
      signOutLocal(client, 'expired')
      expect(lastSignOutReason(), name).toBe('expired')
    }
  }
})

it('logout_csrf_failure_renews_the_token', async () => {
  const stub = stubApi({
    'GET /api/auth/session': SESSION,
    'POST /api/auth/logout': (call: StubCall) =>
      call.headers.get('X-CSRF-Token') === 'renewed' ? { ok: true } : apiError(403, 'csrf_failed'),
  })
  const { result } = renderHook(() => useSession(), { wrapper })
  await waitFor(() => expect(result.current.status).toBe('signed_in'))
  // 다른 탭이 다시 로그인해 서버의 토큰이 바뀌었다.
  stub.set('GET /api/auth/session', { ...SESSION, csrf_token: 'renewed' })
  await act(() => expect(logout(client)).rejects.toMatchObject({ code: 'csrf_failed' }))
  expect(result.current.status).toBe('signed_in')
  await act(() => logout(client))
  await waitFor(() => expect(result.current.status).toBe('signed_out'))
  expect(stub.callsTo('POST /api/auth/logout')).toHaveLength(2)
})

it('global_401_signs_out_once', async () => {
  client.setQueryData(qk.auth.session, SESSION)
  client.setQueryData(qk.overview, { equity: 1 })
  const removed = vi.spyOn(client, 'removeQueries')
  installAuthHooks(client)
  stubApi({
    'GET /api/overview': apiError(401, 'unauthenticated'),
    'GET /api/orders': apiError(401, 'unauthenticated'),
  })
  await Promise.allSettled([unwrap(api.GET('/api/overview')), unwrap(api.GET('/api/orders'))])
  expect(client.getQueryData(qk.auth.session)).toBeNull()
  expect(client.getQueryData(qk.overview)).toBeUndefined()
  expect(removed).toHaveBeenCalledTimes(1)
  expect(lastSignOutReason()).toBe('unauthenticated')
  // 이미 나간 뒤에 온 다른 신호가 처음 사유를 바꾸지 않는다.
  signOutLocal(client, 'expired')
  expect(lastSignOutReason()).toBe('unauthenticated')
})

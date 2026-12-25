import { act, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { Route, Routes, useLocation } from 'react-router'
import { routes } from '../router.tsx'
import { FakeEventSource } from '../test/fakeEventSource.ts'
import { SESSION } from '../test/fixtures/meta.ts'
import { makeTestQueryClient, renderRoutes, renderWithProviders } from '../test/render.tsx'
import { apiError, type StubReply, stubApi } from '../test/stubApi.ts'
import { LoginPage } from './LoginPage.tsx'
import { signOutLocal } from './session.ts'

function signedOut(reason: 'logout' | 'expired' | 'unauthenticated') {
  const client = makeTestQueryClient()
  client.setQueryData(['auth', 'session'], SESSION)
  signOutLocal(client, reason)
}

beforeEach(() => {
  // 직전 로그아웃 사유는 모듈에 남는다. 테스트의 순서에 기대지 않게 되돌린다.
  signedOut('logout')
})
afterEach(() => {
  vi.useRealTimers()
})

function Elsewhere() {
  const { pathname, search } = useLocation()
  return <p data-testid="elsewhere">{pathname + search}</p>
}

/** 로그아웃된 상태의 로그인 화면. 다른 경로로 나가면 그 주소를 보인다. */
function renderLogin(route = '/login') {
  return renderWithProviders(
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="*" element={<Elsewhere />} />
    </Routes>,
    { route, session: null },
  )
}

async function submit(answer: StubReply, password = 'secret') {
  const stub = stubApi({ 'POST /api/auth/login': answer }, { allowUnhandled: true })
  const view = renderLogin()
  await view.user.type(screen.getByLabelText('사용자 이름'), 'operator')
  await view.user.type(screen.getByLabelText('비밀번호'), password)
  await view.user.click(screen.getByRole('button', { name: '로그인' }))
  return { ...view, stub }
}

it('login_roundtrip_goes_to_next', async () => {
  FakeEventSource.install()
  let signedIn = false
  const stub = stubApi(
    {
      'GET /api/auth/session': () => (signedIn ? SESSION : apiError(401, 'unauthenticated')),
      'POST /api/auth/login': () => {
        signedIn = true
        return SESSION
      },
    },
    { allowUnhandled: true },
  )
  const { router, user } = renderRoutes(routes, ['/orders?tab=fills'])
  await screen.findByTestId('login-form')
  expect(screen.getByLabelText('사용자 이름')).toHaveFocus()
  expect(document.title).toBe('로그인 · 키움 에이전트 운영')
  await user.type(screen.getByLabelText('사용자 이름'), 'operator')
  await user.type(screen.getByLabelText('비밀번호'), 'secret{Enter}')
  expect(await screen.findByTestId('page-orders')).toBeInTheDocument()
  expect(router.state.location.pathname + router.state.location.search).toBe('/orders?tab=fills')
  expect(stub.callsTo('POST /api/auth/login').map((c) => c.body)).toEqual([
    { username: 'operator', password: 'secret' },
  ])
})

it('next_rejects_external_url', async () => {
  const cases: [string, string][] = [
    ['/positions/005930?tab=plan', '/positions/005930?tab=plan'],
    ['//evil.example/x', '/'],
    ['https://evil.example/x', '/'],
    ['javascript:alert(1)', '/'],
    ['/\\evil.example/x', '/'],
    ['/\t/evil.example/x', '/'],
    ['', '/'],
  ]
  for (const [next, expected] of cases) {
    stubApi({}, { allowUnhandled: true })
    const { unmount } = renderWithProviders(
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Elsewhere />} />
      </Routes>,
      { route: `/login?next=${encodeURIComponent(next)}` },
    )
    expect(await screen.findByTestId('elsewhere'), next).toHaveTextContent(expected)
    unmount()
  }
})

it('error_401_clears_password_and_focuses', async () => {
  const { stub } = await submit(apiError(401, 'unauthenticated'))
  expect(await screen.findByTestId('login-error')).toHaveTextContent('아이디 또는 비밀번호가 올바르지 않습니다')
  expect(screen.getByRole('alert')).toBe(screen.getByTestId('login-error'))
  expect(screen.getByLabelText('비밀번호')).toHaveValue('')
  expect(screen.getByLabelText('비밀번호')).toHaveFocus()
  expect(screen.getByLabelText('사용자 이름')).toHaveValue('operator')
  expect(screen.getByRole('button', { name: '로그인' })).toBeEnabled()
  expect(stub.callsTo('POST /api/auth/login')).toHaveLength(1)
})

it('error_429_counts_down_and_disables', async () => {
  vi.useFakeTimers()
  const { user, stub } = await submit(apiError(429, 'login_throttled', { retry_after_s: 3 }, { 'Retry-After': '3' }))
  const error = await screen.findByTestId('login-error')
  expect(error).toHaveTextContent('로그인 시도가 너무 많습니다. 3초 뒤에 다시 시도하세요')
  const button = screen.getByRole('button', { name: '로그인' })
  expect(button).toBeDisabled()
  await act(() => vi.advanceTimersByTimeAsync(1_000))
  expect(error).toHaveTextContent('2초 뒤에')
  // 줄어드는 초는 눈으로만 본다. 낭독되는 글자는 처음 그대로여야 매초 다시 읽지 않는다.
  expect(within(error).getByText('로그인 시도가 너무 많습니다. 2초 뒤에 다시 시도하세요')).toHaveAttribute('aria-hidden', 'true')
  expect(within(error).getByText('로그인 시도가 너무 많습니다. 3초 뒤에 다시 시도하세요')).not.toHaveAttribute('aria-hidden')
  // 버튼이 꺼져 있어도 Enter로 보낼 수 있으면 제한이 뜻을 잃는다.
  await user.type(screen.getByLabelText('비밀번호'), '{Enter}')
  expect(stub.callsTo('POST /api/auth/login')).toHaveLength(1)
  await act(() => vi.advanceTimersByTimeAsync(2_000))
  expect(button).toBeEnabled()
  expect(error).toHaveTextContent('이제 다시 시도할 수 있습니다')
})

it('error_429_without_wait_does_not_lock_the_button', async () => {
  await submit(apiError(429, 'login_throttled'))
  expect(await screen.findByTestId('login-error')).toHaveTextContent(/^로그인 시도가 너무 많습니다$/)
  expect(screen.getByRole('button', { name: '로그인' })).toBeEnabled()
})

it('error_503_login_unavailable', async () => {
  await submit(apiError(503, 'login_unavailable'))
  expect(await screen.findByTestId('login-error')).toHaveTextContent(
    '대시보드 비밀번호가 설정되지 않았습니다(DASHBOARD_PASSWORD_HASH)',
  )
})

it('error_403_origin', async () => {
  await submit(apiError(403, 'origin_rejected'))
  expect(await screen.findByTestId('login-error')).toHaveTextContent(
    '허용되지 않은 접속 주소입니다(API_ALLOWED_ORIGINS)',
  )
})

it('other_errors_use_the_common_label', async () => {
  await submit(() => {
    throw new TypeError('Failed to fetch')
  })
  expect(await screen.findByTestId('login-error')).toHaveTextContent('서버에 연결할 수 없습니다')
  // 연결이 끊긴 것뿐이면 친 비밀번호를 지우지 않는다.
  expect(screen.getByLabelText('비밀번호')).toHaveValue('secret')
})

it('button_is_off_while_submitting', async () => {
  let release = () => {}
  const held = new Promise<unknown>((resolve) => {
    release = () => resolve(apiError(401, 'unauthenticated'))
  })
  const { user, stub } = await submit(() => held)
  const button = screen.getByRole('button', { name: '확인 중…' })
  expect(button).toBeDisabled()
  await user.type(screen.getByLabelText('비밀번호'), '{Enter}')
  expect(stub.callsTo('POST /api/auth/login')).toHaveLength(1)
  release()
  expect(await screen.findByTestId('login-error')).toBeInTheDocument()
})

it('expired_reason_message', () => {
  stubApi({}, { allowUnhandled: true })
  const cases = [
    ['expired', '세션이 만료되었습니다. 다시 로그인하세요'],
    ['unauthenticated', '세션이 끊겼습니다. 다시 로그인하세요'],
  ] as const
  for (const [reason, message] of cases) {
    signedOut(reason)
    const { unmount } = renderLogin()
    expect(screen.getByText(message)).toBeInTheDocument()
    unmount()
  }
  signedOut('logout')
  renderLogin()
  expect(screen.queryByText(/다시 로그인하세요/)).not.toBeInTheDocument()
})

it('login_page_shows_which_server_it_is', () => {
  stubApi({}, { allowUnhandled: true })
  const { queryClient } = renderWithProviders(<LoginPage />, {
    session: null,
    meta: { profile: 'prod-live', env: 'prod', trading_mode: 'live' },
  })
  expect(screen.getByTestId('mode-banner')).toHaveTextContent('실전투자 · 실제 주문 — 실제 자금이 거래됩니다')
  expect(screen.getByTestId('mode-banner')).toHaveTextContent('prod-live')
  // 세션이 없는데 원장의 값을 묻지 않는다. 401만 돌아온다.
  expect(queryClient.isFetching()).toBe(0)
})

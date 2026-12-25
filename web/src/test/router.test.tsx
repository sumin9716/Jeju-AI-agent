import { screen } from '@testing-library/react'
import type { ComponentType } from 'react'
import type { RouteObject } from 'react-router'
import { beforeEach, expect, it } from 'vitest'
import { lazyScreen } from '../app/lazyScreen.ts'
import { NAV_ITEMS } from '../nav.ts'
import { routes } from '../router.tsx'
import { FakeEventSource } from './fakeEventSource.ts'
import { SESSION } from './fixtures/meta.ts'
import { allowConsoleError } from './guards.ts'
import { renderRoutes } from './render.tsx'
import { apiError, stubApi } from './stubApi.ts'

beforeEach(() => {
  FakeEventSource.install()
})

/** 화면마다 조회가 다르므로 세션만 답하고 나머지는 404로 둔다. 뿌리 요소는 그래도 그려져야 한다. */
function signedIn() {
  return stubApi({ 'GET /api/auth/session': SESSION }, { allowUnhandled: true })
}

it('every_nav_route_opens_its_page', async () => {
  signedIn()
  for (const item of NAV_ITEMS) {
    const { unmount } = renderRoutes(routes, [item.path])
    expect(await screen.findByTestId(`page-${item.name}`), item.path).toBeInTheDocument()
    expect(screen.getByTestId(`nav-${item.name}`)).toHaveAttribute('aria-current', 'page')
    expect(screen.getByTestId(`nav-${item.name}`)).toHaveTextContent(item.label)
    unmount()
  }
  renderRoutes(routes, ['/no/such/page'])
  expect(await screen.findByTestId('page-not-found')).toHaveTextContent('없는 경로입니다')
  // 없는 경로에서도 메뉴는 남아 돌아갈 수 있다.
  expect(screen.getByTestId('nav-overview')).toBeInTheDocument()
})

it('nav_click_changes_page', async () => {
  signedIn()
  const { user, router } = renderRoutes(routes, ['/'])
  await user.click(await screen.findByTestId('nav-risk'))
  expect(await screen.findByTestId('page-risk')).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/risk')
})

it('protected_redirects_with_next', async () => {
  stubApi({ 'GET /api/auth/session': apiError(401, 'unauthenticated') })
  const { router } = renderRoutes(routes, ['/decisions/run:1?view=present'])
  expect(await screen.findByTestId('login-form')).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/login')
  expect(new URLSearchParams(router.state.location.search).get('next')).toBe('/decisions/run:1?view=present')
})

it('session_failure_offers_retry_instead_of_login', async () => {
  const stub = stubApi({ 'GET /api/auth/session': apiError(503, 'ledger_unavailable') }, { allowUnhandled: true })
  const { user } = renderRoutes(routes, ['/risk'])
  expect(await screen.findByRole('alert')).toHaveTextContent('원장이 잠시 응답하지 않습니다')
  expect(screen.queryByTestId('login-form')).not.toBeInTheDocument()
  stub.set('GET /api/auth/session', SESSION)
  await user.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByTestId('page-risk')).toBeInTheDocument()
})

it('param_routes_open_same_page', async () => {
  signedIn()
  const cases: [string, string][] = [
    ['/positions/005930', 'page-positions'],
    ['/orders/int:run:2026-12-23:cycle:0910:E:C01', 'page-orders'],
    ['/decisions/run:2026-12-23:cycle:0910', 'page-decisions'],
    ['/market/005930', 'page-market'],
    ['/reports/2026-12-23', 'page-reports'],
  ]
  for (const [path, testId] of cases) {
    const { unmount } = renderRoutes(routes, [path])
    expect(await screen.findByTestId(testId), path).toBeInTheDocument()
    unmount()
  }
})

/** 실제 경로 표에서 시세 화면을 받아 오는 일만 바꾼다(셸과 오류 경계는 그대로). */
function withMarket(load: () => Promise<ComponentType>): RouteObject[] {
  return routes.map((route) => {
    if (route.path !== '/') return route
    const children = route.children?.map((child) =>
      child.path === 'market/:symbol?' ? ({ path: child.path, ...lazyScreen(load) } as RouteObject) : child,
    )
    return { ...route, children } as RouteObject
  })
}

it('child_error_keeps_shell', async () => {
  // React가 잡힌 렌더 오류를 스스로 기록한다.
  allowConsoleError()
  signedIn()
  const Broken = () => {
    throw new Error('시세 화면이 깨졌다')
  }
  const { user } = renderRoutes(withMarket(async () => Broken), ['/market'])
  expect(await screen.findByTestId('route-error')).toBeInTheDocument()
  expect(screen.getByTestId('mode-banner')).toBeInTheDocument()
  // 다른 화면으로 옮기면 오류가 풀린다.
  await user.click(screen.getByTestId('nav-risk'))
  expect(await screen.findByTestId('page-risk')).toBeInTheDocument()
  expect(screen.queryByTestId('route-error')).not.toBeInTheDocument()
})

it('chunk_failure_keeps_shell_and_suggests_reload', async () => {
  allowConsoleError()
  signedIn()
  // 배포로 청크 이름이 바뀐 뒤에 옛 화면이 새 화면을 받으려는 경우.
  const missing = () => Promise.reject(new TypeError('Failed to fetch dynamically imported module: /assets/x.js'))
  for (const path of ['/market', '/risk']) {
    const { user, unmount } = renderRoutes(withMarket(missing), [path])
    if (path === '/risk') await user.click(await screen.findByTestId('nav-market'))
    expect(await screen.findByTestId('route-error'), path).toHaveTextContent('새 버전이 배포됐을 수 있습니다')
    expect(screen.getByTestId('nav-overview')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '새로 고침' })).toBeInTheDocument()
    unmount()
  }
})

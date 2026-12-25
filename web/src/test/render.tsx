/** 화면을 그리는 도우미. 조회 클라이언트·라우터·부팅 메타·세션을 실제와 같은 순서로 갖춘다. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, type RenderResult } from '@testing-library/react'
import { userEvent, type UserEvent } from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { createMemoryRouter, MemoryRouter, type RouteObject, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { setCsrfToken } from '../api/client.ts'
import { qk } from '../api/keys.ts'
import { applyTick } from '../lib/clock.ts'
import { applyTickStatus, runtime, setBootMeta } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { kstDateOf, parseInstant } from '../lib/time.ts'
import { tickOf } from './fixtures/frames.ts'
import { META, SESSION } from './fixtures/meta.ts'

type Router = ReturnType<typeof createMemoryRouter>

/** 오류는 곧바로 드러나고, 스스로 다시 읽지 않는다. */
export function makeTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity, refetchInterval: false }, mutations: { retry: false } },
  })
}

/** 가짜 타이머를 켠 테스트에서도 입력이 멈추지 않는 사용자. */
function setupUser(): UserEvent {
  return userEvent.setup({
    advanceTimers: (ms) => {
      if (vi.isFakeTimers()) vi.advanceTimersByTime(ms)
    },
  })
}

function seedSession(client: QueryClient, session: Schemas['SessionOut'] | null): void {
  client.setQueryData(qk.auth.session, session)
  setCsrfToken(session?.csrf_token ?? null)
}

/** 컴포넌트 하나를 로그인된 상태로 그린다. `session: null`이면 로그아웃된 상태다. */
export function renderWithProviders(
  ui: ReactElement,
  opts: {
    route?: string
    queryClient?: QueryClient
    meta?: Partial<Schemas['MetaOut']>
    session?: Schemas['SessionOut'] | null
  } = {},
): RenderResult & { queryClient: QueryClient; user: UserEvent } {
  const queryClient = opts.queryClient ?? makeTestQueryClient()
  setBootMeta({ ...META, ...opts.meta })
  seedSession(queryClient, opts.session === undefined ? SESSION : opts.session)
  const result = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[opts.route ?? '/']}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
  return { ...result, queryClient, user: setupUser() }
}

/**
 * 라우트 표를 그대로 그린다. 세션은 심지 않으므로 `GET /api/auth/session`의 답을 스텁으로 정한다
 * (또는 세션을 심은 `queryClient`를 넘긴다). 메타는 비어 있을 때만 기본 표본을 넣는다.
 */
export function renderRoutes(
  routes: RouteObject[],
  initialEntries: string[],
  opts: { queryClient?: QueryClient } = {},
): RenderResult & { queryClient: QueryClient; user: UserEvent; router: Router } {
  const queryClient = opts.queryClient ?? makeTestQueryClient()
  if (runtime.get().meta === null) setBootMeta(META)
  const router = createMemoryRouter(routes, { initialEntries })
  const result = render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { ...result, queryClient, router, user: setupUser() }
}

/** 틱 하나를 받은 것처럼 서버 시계와 트레이더 상태를 바꾼다. */
export function setServerNow(iso: string, over: Partial<Schemas['TickFrame']> = {}): void {
  const tick = tickOf({ now: iso, trade_date: kstDateOf(parseInstant(iso)), ...over })
  act(() => {
    applyTick(tick)
    applyTickStatus(tick)
  })
}

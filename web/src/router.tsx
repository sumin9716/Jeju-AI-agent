/** 경로 표. 목록과 상세는 한 컴포넌트가 선택 매개변수로 가른다. */
import type { RouteObject } from 'react-router'
import { lazyScreen } from './app/lazyScreen.ts'
import { NotFound } from './app/NotFound.tsx'
import { Protected } from './app/Protected.tsx'
import { RouteError } from './app/RouteError.tsx'
import { Connecting } from './auth/FullScreen.tsx'
import { LoginPage } from './auth/LoginPage.tsx'

const overview = lazyScreen(() => import('./features/overview/index.tsx').then((m) => m.OverviewPage))
const positions = lazyScreen(() => import('./features/positions/index.tsx').then((m) => m.PositionsPage))
const orders = lazyScreen(() => import('./features/orders/index.tsx').then((m) => m.OrdersPage))
const decisions = lazyScreen(() => import('./features/decisions/index.tsx').then((m) => m.DecisionsPage))
const market = lazyScreen(() => import('./features/market/index.tsx').then((m) => m.MarketPage))
const risk = lazyScreen(() => import('./features/risk/index.tsx').then((m) => m.RiskPage))
const activity = lazyScreen(() => import('./features/activity/index.tsx').then((m) => m.ActivityPage))
const reports = lazyScreen(() => import('./features/reports/index.tsx').then((m) => m.ReportsPage))
const system = lazyScreen(() => import('./features/system/index.tsx').then((m) => m.SystemPage))

export const routes: RouteObject[] = [
  { path: '/login', Component: LoginPage },
  {
    path: '/',
    Component: Protected,
    ErrorBoundary: RouteError,
    // 첫 화면의 청크를 받는 동안. 없으면 라우터가 빈 화면을 그리고 콘솔에 경고한다.
    HydrateFallback: Connecting,
    children: [
      { index: true, ...overview },
      { path: 'positions/:symbol?', ...positions },
      { path: 'orders/:intentId?', ...orders },
      { path: 'decisions/:runId?', ...decisions },
      { path: 'market/:symbol?', ...market },
      { path: 'risk', ...risk },
      { path: 'activity', ...activity },
      { path: 'reports/:date?', ...reports },
      { path: 'system', ...system },
      { path: '*', Component: NotFound },
    ],
  },
]

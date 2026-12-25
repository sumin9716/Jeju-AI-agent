/**
 * 로그인한 화면의 뼈대. 머리(모드, 상태 줄, 배너)와 메뉴는 자리에 남고 본문만 스크롤한다.
 * 긴급 정지 버튼이 스크롤로 사라지지 않게 하기 위해서다.
 */
import { useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, type UIEvent, useEffect, useLayoutEffect, useRef } from 'react'
import { matchPath, Outlet, useLocation, useNavigation, useNavigationType } from 'react-router'
import { signOutLocal } from '../auth/session.ts'
import { APP_TITLE } from '../config.ts'
import { useQueryParam } from '../lib/url.ts'
import { NAV_ITEMS } from '../nav.ts'
import { startStream, stopStream } from '../sse/index.ts'
import { Banners } from './Banners.tsx'
import { ModeBanner } from './ModeBanner.tsx'
import { NavRail } from './NavRail.tsx'
import { StatusBar } from './StatusBar.tsx'
import { forceLight, useTheme } from './theme.ts'
import { Toaster } from './Toaster.tsx'
import { TrayBoundary } from './TrayBoundary.tsx'
import { VersionSkewBanner } from './VersionSkewBanner.tsx'

const ApprovalTray = lazy(() => import('../features/approvals/index.tsx').then((m) => ({ default: m.ApprovalTray })))

/**
 * 경로가 바뀌면 제목을 바꾸고 본문의 처음으로 보낸다. 목록에서 상세를 열어도 본문이 통째로 바뀌므로 같다.
 * 창이 아니라 본문이 스크롤하면 브라우저가 자리를 기억하지 않아, 뒤로 갔을 때 보던 자리도 여기서 돌려놓는다.
 */
function useMainOfPage() {
  const main = useRef<HTMLElement>(null)
  const { key, pathname } = useLocation()
  const back = useNavigationType() === 'POP'
  const label =
    NAV_ITEMS.find((item) => matchPath({ path: item.path, end: item.path === '/' }, pathname))?.label ?? '없는 경로'
  useEffect(() => {
    document.title = `${label} · ${APP_TITLE}`
  }, [label])

  const shown = useRef(pathname)
  const seen = useRef(new Map<string, number>())
  // 옛 자리에서 한 번 그려졌다가 튀지 않게 화면에 나타나기 전에 옮긴다.
  useLayoutEffect(() => {
    const element = main.current
    if (element === null) return
    if (shown.current !== pathname) {
      shown.current = pathname
      element.scrollTop = back ? (seen.current.get(key) ?? 0) : 0
      element.focus({ preventScroll: true })
    }
    // 탭·필터만 바뀌면 주소의 `key`만 새것이 된다. 자리를 이어받는다.
    seen.current.set(key, element.scrollTop)
  }, [key, pathname, back])
  const remember = (event: UIEvent<HTMLElement>) => {
    seen.current.set(key, event.currentTarget.scrollTop)
  }
  return { main, remember }
}

export function AppShell() {
  const queryClient = useQueryClient()
  const { main, remember } = useMainOfPage()
  const [view] = useQueryParam('view', '')
  const present = view === 'present'
  const theme = useTheme()
  const loading = useNavigation().state === 'loading'

  useEffect(() => {
    startStream(queryClient, { onSessionExpired: () => signOutLocal(queryClient, 'expired') })
    return stopStream
  }, [queryClient])

  useEffect(() => (present ? forceLight() : undefined), [present])

  return (
    <div className={present ? 'min-h-dvh' : 'flex h-dvh flex-col print:h-auto'}>
      {!present && (
        <a
          href="#main"
          className="skip-link"
          onClick={(event) => {
            // 주소에 `#main`을 남기지 않는다.
            event.preventDefault()
            main.current?.focus()
          }}
        >
          본문으로 건너뛰기
        </a>
      )}
      <VersionSkewBanner />
      {!present && (
        <header className="shrink-0">
          <ModeBanner />
          <StatusBar />
          <Banners />
          <TrayBoundary>
            <Suspense fallback={null}>
              <ApprovalTray />
            </Suspense>
          </TrayBoundary>
        </header>
      )}
      <div className={present ? undefined : 'relative flex min-h-0 flex-1 flex-col lg:flex-row'}>
        {loading && <div className="absolute inset-x-0 top-0 h-0.5 bg-ink print:hidden" />}
        {!present && <NavRail />}
        <main
          id="main"
          ref={main}
          tabIndex={-1}
          aria-busy={loading || undefined}
          onScroll={remember}
          className="min-h-0 min-w-0 flex-1 overflow-auto p-4 outline-none lg:p-5 print:overflow-visible print:p-0"
        >
          {/* 밝기가 바뀌면 본문을 새로 만든다. 캔버스 차트는 만들어질 때의 색으로 남기 때문이다. */}
          <Outlet key={theme} />
        </main>
      </div>
      {!present && <Toaster />}
    </div>
  )
}

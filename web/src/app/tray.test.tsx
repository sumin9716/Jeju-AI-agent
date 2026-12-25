import { act, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { setApprovalTrayOpen, useRuntime } from '../lib/runtime.ts'
import { FakeEventSource } from '../test/fakeEventSource.ts'
import { aControlState, aRiskStatus } from '../test/fixtures/entities.ts'
import { SESSION } from '../test/fixtures/meta.ts'
import { allowConsoleError } from '../test/guards.ts'
import { renderRoutes } from '../test/render.tsx'
import { stubApi } from '../test/stubApi.ts'
import { AppShell } from './AppShell.tsx'
import { RouteError } from './RouteError.tsx'

// 승인함의 내용은 다른 패키지가 만든다. 여기서는 셸이 그것을 끼우고 지키는 방식만 본다.
vi.mock('../features/approvals/index.tsx', () => ({
  ApprovalTray: () => {
    const open = useRuntime((s) => s.approvalTrayOpen)
    if (open) throw new Error('승인 카드의 값이 비었다')
    return <p>닫힌 승인함</p>
  },
}))

beforeEach(() => {
  FakeEventSource.install()
  stubApi({
    'GET /api/auth/session': SESSION,
    'GET /api/control/state': aControlState(),
    'GET /api/approvals': { items: [], next_cursor: null },
    'GET /api/risk/status': aRiskStatus(),
  })
})

function renderShell(path: string) {
  return renderRoutes(
    [
      {
        path: '/',
        Component: AppShell,
        ErrorBoundary: RouteError,
        children: [{ index: true, Component: () => <h1>개요 본문</h1> }],
      },
    ],
    [path],
  )
}

it('broken_tray_keeps_shell', async () => {
  allowConsoleError()
  renderShell('/')
  expect(await screen.findByText('닫힌 승인함')).toBeInTheDocument()
  act(() => setApprovalTrayOpen(true))
  expect(screen.getByText('승인함을 열지 못했습니다 — 새로 고침하세요').closest('[role="alert"]')).not.toBeNull()
  expect(screen.getByTestId('btn-kill')).toBeEnabled()
  expect(screen.getByText('개요 본문')).toBeInTheDocument()
  expect(screen.queryByTestId('route-error')).not.toBeInTheDocument()
})

it('present_view_has_no_tray', async () => {
  const { router } = renderShell('/')
  expect(await screen.findByText('닫힌 승인함')).toBeInTheDocument()
  await act(() => router.navigate('/?view=present'))
  expect(screen.getByText('개요 본문')).toBeInTheDocument()
  expect(screen.queryByText('닫힌 승인함')).not.toBeInTheDocument()
})

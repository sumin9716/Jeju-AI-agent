import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/schema.ts'
import { aControlState, anApproval, aRiskStatus } from '../../test/fixtures/entities.ts'
import { renderWithProviders } from '../../test/render.tsx'
import { apiError, type StubReply, stubApi } from '../../test/stubApi.ts'
import { aBlock, someSettings } from './fixtures.ts'
import { RiskPage } from './index.tsx'

const ROUTES: Record<string, StubReply> = {
  'GET /api/control/state': aControlState(),
  'GET /api/risk/status': aRiskStatus(),
  'GET /api/risk/blocks': { items: [aBlock()], next_cursor: null } satisfies Schemas['BlockList'],
  'GET /api/settings/runtime': someSettings(),
  'GET /api/approvals': { items: [anApproval()], next_cursor: null } satisfies Schemas['ApprovalPage'],
}

const headings = (level: number) => screen.getAllByRole('heading', { level }).map((h) => h.textContent)

describe('리스크·제어 화면', () => {
  it('sections_in_order_under_one_title', async () => {
    stubApi(ROUTES)
    renderWithProviders(<RiskPage />, { route: '/risk' })
    await waitFor(() =>
      expect(headings(2)).toEqual(['거래 상태', '리스크 한도', '오늘 집계', '종목 차단', '런타임 설정', '승인 이력']),
    )
    expect(headings(1)).toEqual(['리스크·제어'])
    expect(screen.getByTestId('page-risk')).toContainElement(screen.getByRole('heading', { level: 1 }))
  })

  it.each(Object.keys(ROUTES))('one_failure_keeps_the_rest: %s', async (broken) => {
    stubApi({ ...ROUTES, [broken]: apiError(503, 'ledger_unavailable') })
    renderWithProviders(<RiskPage />, { route: '/risk' })
    const page = screen.getByTestId('page-risk')
    await waitFor(() => expect(within(page).getAllByTestId('query-error')).toHaveLength(1))
    // 나머지는 제 내용을 보인다.
    const landmarks: Record<string, () => HTMLElement> = {
      'GET /api/control/state': () => screen.getByRole('list', { name: '지금 허용되는 주문' }),
      'GET /api/risk/status': () => screen.getByTestId('limit-daily_loss'),
      'GET /api/risk/blocks': () => screen.getByRole('table', { name: '종목 차단 목록' }),
      'GET /api/settings/runtime': () => screen.getByTestId('settings-row-APPROVAL_MODE'),
      'GET /api/approvals': () => screen.getByRole('table', { name: '승인 이력' }),
    }
    await waitFor(() => {
      for (const [route, find] of Object.entries(landmarks)) if (route !== broken) expect(find()).toBeInTheDocument()
    })
    // 무엇이 실패해도 멈추는 버튼은 남는다.
    expect(screen.getByRole('button', { name: '긴급 정지' })).toBeEnabled()
    expect(screen.getByRole('button', { name: '일시정지' })).toBeEnabled()
  })
})

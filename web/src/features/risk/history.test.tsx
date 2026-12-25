import { act, screen, waitFor, within } from '@testing-library/react'
import { useLocation } from 'react-router'
import { describe, expect, it } from 'vitest'
import { runtime } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { anApproval, anIntent } from '../../test/fixtures/entities.ts'
import { renderWithProviders } from '../../test/render.tsx'
import { apiError, type StubCall, type StubReply, stubApi } from '../../test/stubApi.ts'
import { ApprovalsHistory } from './ApprovalsHistory.tsx'
import { aVerdict } from './fixtures.ts'

const LIST = 'GET /api/approvals'
const DETAIL = 'GET /api/approvals/{approval_id}'

const APPROVED = anApproval({
  approval_id: 'apr:02',
  approval_no: 13,
  status: 'approved',
  remaining_s: null,
  resolved_at: '2026-12-23T00:11:30Z',
  resolved_by: 'telegram:42',
  note: '실적 확인',
})
const page = (items: Schemas['ApprovalOut'][], next_cursor: string | null = null): Schemas['ApprovalPage'] => ({
  items,
  next_cursor,
})

function aNotice(over: Partial<Schemas['NotificationOut']> = {}): Schemas['NotificationOut'] {
  return {
    id: 51,
    kind: 'approval_request',
    status: 'sent',
    op: 'send',
    priority: 0,
    dedupe_key: 'approval:apr:02',
    text_html: '<b>승인 요청</b>',
    approval_id: 'apr:02',
    event_id: 1040,
    edit_of_id: null,
    telegram_message_id: 900,
    attempts: 1,
    last_error: null,
    drop_reason: null,
    created_at: '2026-12-23T00:10:00Z',
    next_attempt_at: null,
    sent_at: '2026-12-23T00:10:01Z',
    expires_at: null,
    ...over,
  }
}

const DETAIL_OUT: Schemas['ApprovalDetailOut'] = {
  approval: APPROVED,
  intent: anIntent(),
  verdicts: [aVerdict(), aVerdict({ stage: 'PRESUBMIT', decision: 'APPROVE', evaluated_at: '2026-12-23T00:11:31Z', rules: [] })],
  notifications: [
    aNotice(),
    aNotice({ id: 52, status: 'failed', attempts: 3, last_error: 'timeout', sent_at: null, created_at: '2026-12-23T00:11:31Z' }),
  ],
}

async function renderHistory(list: StubReply, routes: Record<string, StubReply> = {}, route = '/risk') {
  const stub = stubApi({ [LIST]: list, ...routes })
  const Where = () => <output>{useLocation().search}</output>
  const view = renderWithProviders(
    <>
      <ApprovalsHistory />
      <Where />
    </>,
    { route },
  )
  await waitFor(() => expect(screen.queryByRole('table', { name: '승인 이력' }) ?? screen.queryByTestId('query-empty')).not.toBeNull())
  return { stub, ...view }
}

const queries = (calls: StubCall[]) => calls.map((c) => `${c.query.get('status')}${c.query.has('cursor') ? ` ${c.query.get('cursor')}` : ''}`)
const search = () => document.querySelector('output')!.textContent
const drawer = () => screen.getByRole('dialog', { name: '승인 상세' })
const table = () => screen.getByRole('table', { name: '승인 이력' })

/** 칩의 글자와 톤. */
const chip = (el: Element) => [el.textContent, /tone-\w+/.exec(el.className)?.[0]]

describe('승인 이력', () => {
  it('status_colours_tell_rows_apart', async () => {
    const statuses = ['pending', 'approved', 'denied', 'expired', 'canceled'] as const
    await renderHistory(page(statuses.map((status, i) => anApproval({ approval_id: `apr:${i}`, approval_no: i + 1, status }))))
    expect([...table().querySelectorAll('.chip')].map(chip)).toEqual([
      ['대기', 'tone-warning'],
      ['승인', 'tone-good'],
      ['거부', 'tone-serious'],
      ['만료', 'tone-warning'],
      ['취소', 'tone-neutral'],
    ])
  })

  it('clamp_is_not_drawn_as_a_warning', async () => {
    // 카나리 단계의 진입에는 언제나 `CLAMP`가 하나 있다. 늘 켜진 경고는 진짜 축소와 거절을 가린다.
    const rules = (['PASS', 'SKIP', 'CLAMP', 'REDUCE', 'REJECT'] as const).map((outcome, i) => ({
      ...aVerdict().rules[0]!,
      rule_id: `R${i}`,
      outcome,
    }))
    await renderHistory(page([APPROVED]), { [DETAIL]: { ...DETAIL_OUT, verdicts: [aVerdict({ rules })] } }, '/risk?approval=apr:02')
    const results = await within(drawer()).findByRole('table', { name: /규칙별 결과/ })
    expect([...results.querySelectorAll('.chip')].map((c) => chip(c)[1])).toEqual([
      'tone-neutral',
      'tone-neutral',
      'tone-info',
      'tone-warning',
      'tone-serious',
    ])
  })

  it('unknown_rule_number_is_shown_as_is', async () => {
    // 서버가 규칙을 먼저 늘릴 수 있다. 모르는 번호를 감추거나 남의 이름을 붙이지 않는다.
    const verdict = aVerdict({ reason_code: 'B99', rules: [{ ...aVerdict().rules[0]!, rule_id: 'B99' }] })
    await renderHistory(page([APPROVED]), { [DETAIL]: { ...DETAIL_OUT, verdicts: [verdict] } }, '/risk?approval=apr:02')
    expect((await within(drawer()).findAllByText(/B99/)).map((el) => el.textContent)).toEqual(['B99', 'B99'])
  })

  it('side_is_coloured_like_every_other_table', async () => {
    const { intent } = anApproval()
    const sell = anApproval({ approval_id: 'apr:9', approval_no: 9, intent: { ...intent!, side: 'SELL', purpose: 'EXIT_DISCRETIONARY' } })
    await renderHistory(page([APPROVED, sell]))
    expect(within(table()).getByRole('columnheader', { name: '매수·매도' })).toBeInTheDocument()
    expect(within(table()).getByText('매수')).toHaveClass('dir-up')
    expect(within(table()).getByText('매도')).toHaveClass('dir-down')
  })

  it('approvals_history_filter_and_expand', async () => {
    const { stub, user } = await renderHistory(page([APPROVED]), { [DETAIL]: DETAIL_OUT })
    const row = within(table()).getAllByRole('row')[1]!
    expect(within(row).getAllByRole('cell').map((c) => c.textContent)).toEqual([
      '승인 13번',
      expect.stringMatching(/^가나전자\s?005930$/),
      '매수',
      '10주',
      '715,000원',
      '승인',
      '2026-12-23 09:10:00',
      '2026-12-23 09:11:30',
      'telegram:42',
      '실적 확인',
    ])
    expect(queries(stub.callsTo(LIST))).toEqual(['all'])

    // 걸러 보기는 서버가 한다. 고른 것은 주소에 남아 새로 고쳐도 그대로다.
    await user.selectOptions(screen.getByLabelText('승인 상태'), '승인')
    await waitFor(() => expect(queries(stub.callsTo(LIST))).toEqual(['all', 'approved']))
    expect(search()).toBe('?status=approved')

    await user.click(within(table()).getByRole('link', { name: '승인 13번' }))
    expect(new URLSearchParams(search() ?? '').get('approval')).toBe('apr:02')
    expect(await within(drawer()).findByRole('heading', { name: '가나전자 10주 매수' })).toBeInTheDocument()

    const gate = within(drawer()).getByRole('heading', { name: '사전 심사' }).closest('div.min-w-0') as HTMLElement
    expect(gate).toHaveTextContent('축소 통과')
    expect(gate).toHaveTextContent('B50 현금승인 필요')
    expect(gate).toHaveTextContent('수량을 정한 것현금')
    const rules = within(within(gate).getByRole('table')).getAllByRole('row').slice(1)
    expect(rules.map((r) => within(r).getAllByRole('cell').map((c) => c.textContent))).toEqual([
      ['B14 스프레드', '통과', '13.9179bps, 1틱', '30.0000bps, 3틱', '—'],
      ['B50 현금', '축소', '858,000원', '720,000원', 'cash_reduced: 가용 현금에 맞춰 줄였다'],
    ])
    expect(within(drawer()).getByRole('heading', { name: '전송 직전' })).toBeInTheDocument()

    const notices = within(drawer()).getAllByRole('listitem').map((li) => li.textContent)
    expect(notices).toEqual([
      'approval_request전송됨2026-12-23 09:10:01',
      'approval_request실패2026-12-23 09:11:31시도 3회 · timeout',
    ])
    expect(within(drawer()).getByRole('link', { name: /의도 보기/ })).toHaveAttribute(
      'href',
      '/orders/int:run:2026-12-23:cycle:0910:E:C01',
    )
    expect(within(drawer()).getByRole('link', { name: '실행 보기' })).toHaveAttribute(
      'href',
      '/decisions/run:2026-12-23:cycle:0910',
    )

    await user.click(within(drawer()).getByRole('button', { name: '창 닫기' }))
    expect(search()).toBe('?status=approved')
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('pending_row_opens_tray', async () => {
    const { stub, user } = await renderHistory(page([anApproval(), APPROVED]))
    const buttons = within(table()).getAllByRole('button').map((b) => b.getAttribute('aria-label'))
    expect(buttons).toEqual(['승인 12번: 승인함 열기'])
    await user.click(screen.getByRole('button', { name: '승인 12번: 승인함 열기' }))
    expect(runtime.get().approvalTrayOpen).toBe(true)
    // 행을 누른 것이 아니다.
    expect(search()).toBe('')
    expect(stub.callsTo(DETAIL)).toHaveLength(0)
  })

  it('address_restores_filter_and_selection', async () => {
    const { stub } = await renderHistory(page([APPROVED]), { [DETAIL]: DETAIL_OUT }, '/risk?status=denied&approval=apr%3A02')
    expect(queries(stub.callsTo(LIST))).toEqual(['denied'])
    expect(screen.getByLabelText('승인 상태')).toHaveValue('denied')
    expect(await within(drawer()).findByText('승인 13번')).toBeInTheDocument()
    expect(stub.callsTo(DETAIL).map((c) => c.path)).toEqual(['/api/approvals/apr%3A02'])
  })

  it('unknown_filter_in_address_shows_all', async () => {
    const { stub } = await renderHistory(page([APPROVED]), {}, '/risk?status=whatever')
    expect(queries(stub.callsTo(LIST))).toEqual(['all'])
    expect(screen.getByLabelText('승인 상태')).toHaveValue('all')
  })

  it('pages_forward_and_back', async () => {
    const { stub, user } = await renderHistory((call: StubCall) =>
      call.query.get('cursor') === null ? page([APPROVED], 'c2') : page([anApproval({ approval_id: 'apr:01', status: 'expired' })]),
    )
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(table()).toHaveTextContent('승인 12번'))
    expect(screen.getByTestId('pager-next')).toBeDisabled()
    await user.click(screen.getByTestId('pager-prev'))
    await waitFor(() => expect(table()).toHaveTextContent('승인 13번'))
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(table()).toHaveTextContent('승인 12번'))
    // 다른 목록에서 옛 커서를 쓰지 않는다.
    await user.selectOptions(screen.getByLabelText('승인 상태'), '만료')
    await waitFor(() => expect(queries(stub.callsTo(LIST)).at(-1)).toBe('expired'))
  })

  it('an_empty_later_page_is_not_an_empty_history', async () => {
    // 앞의 쪽이 꽉 찼으면 다음 쪽이 비어 온다.
    const { user } = await renderHistory((call: StubCall) => (call.query.get('cursor') === null ? page([APPROVED], 'c2') : page([])))
    await user.click(screen.getByTestId('pager-next'))
    await waitFor(() => expect(table()).not.toHaveTextContent('승인 13번'))
    expect(screen.queryByText('승인 요청이 아직 없습니다')).toBeNull()
    await user.click(screen.getByTestId('pager-prev'))
    await waitFor(() => expect(table()).toHaveTextContent('승인 13번'))
  })

  it('missing_intent_falls_back_to_summary', async () => {
    const orphan = anApproval({ intent: null, status: 'expired' })
    await renderHistory(page([orphan]), {
      [DETAIL]: { approval: orphan, intent: null, verdicts: [], notifications: [] },
    }, '/risk?approval=apr%3A01')
    const [, symbol, side, qty] = within(within(table()).getAllByRole('row')[1]!).getAllByRole('cell')
    expect([symbol, side, qty].map((c) => c?.textContent)).toEqual(['가나전자 10주 매수', '—', '—'])
    expect(await within(drawer()).findByText('판정 기록이 없습니다')).toBeInTheDocument()
    expect(drawer()).toHaveTextContent('보낸 알림이 없습니다')
  })

  it.each([
    ['not_found', 404],
    // 주소에 적힌 것이 승인 번호의 모양조차 아니다. 다시 시도해도 같다.
    ['validation_error', 422],
  ])('unknown_approval_is_not_an_error %s', async (code, status) => {
    const { stub, user, queryClient } = await renderHistory(page([]), { [DETAIL]: apiError(status, code) }, '/risk?approval=nope')
    expect(await within(drawer()).findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(within(drawer()).queryByTestId('query-error')).toBeNull()
    expect(screen.getByText('승인 요청이 아직 없습니다')).toBeInTheDocument()

    // 주기적으로 다시 읽는 동안에도 그대로 있다.
    stub.set(DETAIL, () => new Promise(() => {}))
    void queryClient.invalidateQueries({ queryKey: ['approvals', 'detail'] })
    await waitFor(() => expect(stub.callsTo(DETAIL)).toHaveLength(2))
    await act(() => new Promise((resolve) => setTimeout(resolve)))
    expect(within(drawer()).getByText('찾을 수 없습니다')).toBeInTheDocument()

    await user.click(within(drawer()).getByRole('link', { name: '승인 이력 보기' }))
    expect(search()).toBe('')
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('failed_detail_can_be_retried', async () => {
    const { stub, user } = await renderHistory(page([APPROVED]), { [DETAIL]: apiError(503, 'ledger_unavailable') }, '/risk?approval=apr%3A02')
    const error = await within(drawer()).findByTestId('query-error')
    stub.set(DETAIL, DETAIL_OUT)
    await user.click(within(error).getByRole('button', { name: /다시/ }))
    expect(await within(drawer()).findByRole('heading', { name: '사전 심사' })).toBeInTheDocument()
  })

  it('server_markup_stays_text', async () => {
    const text = '<img src=x onerror="window.hacked = 1">가나'
    const nasty = anApproval({ status: 'denied', summary_ko: text, note: text, resolved_by: text, intent: null })
    await renderHistory(page([nasty]), {
      [DETAIL]: { approval: nasty, intent: null, verdicts: [aVerdict({ rules: [{ rule_id: 'B1', outcome: 'REJECT', observed: text, limit: null, note_ko: text }] })], notifications: [aNotice({ status: 'failed', last_error: text })] },
    }, '/risk?approval=apr%3A01')
    await within(drawer()).findByRole('heading', { name: text })
    expect(document.querySelector('img')).toBeNull()
  })
})

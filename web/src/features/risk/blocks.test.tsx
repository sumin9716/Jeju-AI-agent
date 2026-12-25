import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/schema.ts'
import { aCommandOut } from '../../test/fixtures/entities.ts'
import { renderWithProviders } from '../../test/render.tsx'
import { type StubReply, stubApi } from '../../test/stubApi.ts'
import { BlocksTable } from './BlocksTable.tsx'
import { aBlock } from './fixtures.ts'

type Block = Schemas['SymbolBlockOut']

const BLOCKS = 'GET /api/risk/blocks'
const BLOCK = 'POST /api/risk/blocks'
const CLEAR = 'POST /api/risk/blocks/{symbol}/clear'
const blocked = aCommandOut({ type: 'symbol.block', result: { active: true } })
const cleared = aCommandOut({ type: 'symbol.unblock', result: { active: false } })

async function renderBlocks(items: Block[], routes: Record<string, StubReply> = {}) {
  const list: Schemas['BlockList'] = { items, next_cursor: null }
  const stub = stubApi({ [BLOCKS]: list, ...routes })
  const view = renderWithProviders(<BlocksTable />)
  await (items.length === 0 ? screen.findByTestId('query-empty') : screen.findByRole('table'))
  return { stub, ...view }
}

const rows = () => within(screen.getByRole('table')).getAllByRole('row').slice(1)
const cells = (row: HTMLElement) => within(row).getAllByRole('cell').map((c) => c.textContent)
const submit = () => screen.getByTestId('confirm-submit')

describe('종목 차단', () => {
  it('shows_every_column', async () => {
    await renderBlocks([
      aBlock({ expires_at: '2026-12-23T15:00:00Z', ref_order_id: 17, scope: 'ENTRY' }),
      aBlock({ id: 5, name: null, note: null, active: false, expires_at: '2026-12-22T15:00:00Z' }),
    ])
    const [first, second] = rows()
    expect(cells(first!)).toEqual([
      expect.stringMatching(/^가나전자\s?005930$/),
      '운영자',
      '신규 진입만',
      '실적 발표 전까지 보류',
      '2026-12-23 09:07:00',
      '2026-12-24 00:00:00',
      '주문 17',
      '해제',
    ])
    expect(within(first!).getByRole('link', { name: /가나전자/ })).toHaveAttribute('href', '/market/005930')
    expect(within(first!).getByRole('link', { name: '주문 17' })).toHaveAttribute('href', '/orders?order=17')
    // 만료됐지만 아직 치워지지 않은 줄은 살아 있는 차단처럼 보이지 않는다.
    expect(cells(second!)[5]).toBe('2026-12-23 00:00:00만료됨')
  })

  it('empty_list_says_what_blocking_does', async () => {
    await renderBlocks([])
    expect(screen.getByText('차단된 종목이 없습니다')).toBeInTheDocument()
    // 어느 범위로 걸든 참인 말만 한다. 처음 범위에서는 손절과 청산이 계속 나간다.
    expect(screen.getByText('차단하면 그 종목을 새로 사지 않습니다')).toBeInTheDocument()
    expect(screen.getByTestId('btn-block')).toBeEnabled()
  })

  it.each(['ALL', 'ENTRY'] as const)('unblock_posts_scope %s', async (scope) => {
    const { stub, user } = await renderBlocks([aBlock({ scope })], { [CLEAR]: cleared })
    await user.click(screen.getByRole('button', { name: '가나전자 차단 해제' }))
    expect(screen.getByTestId('confirm-dialog')).toHaveTextContent('가나전자(005930)에 운영자가 건 차단')
    expect(stub.callsTo(CLEAR)).toHaveLength(0)
    await user.type(screen.getByLabelText('메모(선택)'), ' 공시 확인함 ')
    await user.click(submit())
    const [call, ...more] = stub.callsTo(CLEAR)
    expect(more).toEqual([])
    expect(call?.path).toBe('/api/risk/blocks/005930/clear')
    expect(call?.body).toEqual({ expect: { profile: 'sim-live' }, scope, note: '공시 확인함' })
  })

  it('note_is_optional', async () => {
    const { stub, user } = await renderBlocks([aBlock({ name: null })], { [CLEAR]: cleared })
    await user.click(screen.getByRole('button', { name: '005930 차단 해제' }))
    await user.click(submit())
    expect(stub.callsTo(CLEAR)[0]?.body).toMatchObject({ note: null })
  })

  it('automatic_blocks_point_to_their_release', async () => {
    const ORDER = '주문을 해소하면 풀림'
    const RECONCILE = '대사 차이를 해소하면 풀림'
    const expected: [Schemas['SymbolBlockReason'], string, string | null][] = [
      ['UNKNOWN_ORDER', ORDER, '/orders?order=17'],
      ['AMBIGUOUS_ADOPTION', ORDER, '/orders?order=17'],
      ['TRIPWIRE', ORDER, '/orders?order=17'],
      ['FOREIGN_ORDER', RECONCILE, '/system?tab=reconcile'],
      ['POSITION_MISMATCH', RECONCILE, '/system?tab=reconcile'],
      ['UNEXPECTED_POSITION', RECONCILE, '/system?tab=reconcile'],
      ['SIDE_MISMATCH', RECONCILE, '/system?tab=reconcile'],
      ['FILL_EXCESS', RECONCILE, '/system?tab=reconcile'],
      ['SYMBOL_REJECTED', '만료되면 풀림', null],
      // 이 줄에는 만료 시각이 없다.
      ['LATE_ADOPTION', '해제 명령 없음', null],
    ]
    await renderBlocks(expected.map(([reason], i) => aBlock({ id: 10 + i, reason, ref_order_id: 17, note: null })))
    // 서버의 해제 명령은 운영자가 건 차단만 푼다. 다른 줄의 버튼은 거절되거나 엉뚱한 차단을 푼다.
    expect(within(screen.getByRole('table')).queryAllByRole('button')).toEqual([])
    for (const [i, [reason, text, href]] of expected.entries()) {
      const last = within(rows()[i]!).getAllByRole('cell').at(-1)!
      expect(last.textContent, reason).toBe(text)
      const link = within(last).queryByRole('link')
      expect(link?.getAttribute('href') ?? null, reason).toBe(href)
    }
  })

  it('late_adoption_says_it_expires', async () => {
    // 푸는 명령은 없지만 다음 날 0시에 풀린다. 이 원장에서 다시는 살 수 없는 종목처럼 읽히지 않게 한다.
    await renderBlocks([aBlock({ reason: 'LATE_ADOPTION', scope: 'ENTRY', expires_at: '2026-12-23T15:00:00Z' })])
    expect(cells(rows()[0]!).at(-1)).toBe('해제 명령 없음 — 만료되면 풀림')
  })

  it('automatic_block_without_order_opens_order_list', async () => {
    await renderBlocks([aBlock({ reason: 'UNKNOWN_ORDER', ref_order_id: null })])
    expect(screen.getByRole('link', { name: '주문을 해소하면 풀림' })).toHaveAttribute('href', '/orders')
  })
})

describe('종목 차단하기', () => {
  it('needs_a_valid_symbol', async () => {
    const { stub, user } = await renderBlocks([])
    await user.click(screen.getByTestId('btn-block'))
    const code = screen.getByLabelText('종목 코드')
    expect(submit()).toBeDisabled()
    await user.type(code, '00593')
    // 치는 중에 틀렸다고 하지 않는다.
    expect(code).not.toHaveAttribute('aria-invalid')
    expect(submit()).toBeDisabled()
    await user.type(code, '-')
    expect(code).toHaveAttribute('aria-invalid', 'true')
    expect(submit()).toBeDisabled()
    await user.clear(code)
    await user.type(code, '0059301')
    expect(submit()).toBeDisabled()
    expect(stub.callsTo(BLOCK)).toHaveLength(0)
  })

  it('starts_with_the_scope_that_keeps_stop_loss', async () => {
    const { stub, user } = await renderBlocks([], { [BLOCK]: blocked })
    await user.click(screen.getByTestId('btn-block'))
    expect(screen.getAllByRole('radio').map((r) => (r as HTMLInputElement).checked)).toEqual([true, false])
    expect(screen.getByRole('radio', { name: '신규 진입만' })).toBeChecked()
    expect(submit()).not.toHaveClass('btn-danger')
    // 이 명령에는 확인이 없다. 코드만 치고 눌러도 가진 종목의 손절이 멈추지 않아야 한다.
    await user.type(screen.getByLabelText('종목 코드'), '005930')
    await user.click(submit())
    expect(stub.callsTo(BLOCK).map((c) => c.body)).toEqual([
      { expect: { profile: 'sim-live' }, symbol: '005930', scope: 'ENTRY', note: null },
    ])
  })

  it('posts_symbol_scope_and_note', async () => {
    const { stub, user } = await renderBlocks([], { [BLOCK]: blocked })
    await user.click(screen.getByTestId('btn-block'))
    // 새로 상장된 종목의 코드에는 영문자가 있다.
    await user.type(screen.getByLabelText('종목 코드'), '0088a0')
    expect(screen.getByLabelText('종목 코드')).toHaveValue('0088A0')
    await user.click(screen.getByRole('radio', { name: '전체' }))
    await user.type(screen.getByLabelText('메모(선택)'), '거래량 급감')
    await user.click(submit())
    expect(stub.callsTo(BLOCK).map((c) => c.body)).toEqual([
      { expect: { profile: 'sim-live' }, symbol: '0088A0', scope: 'ALL', note: '거래량 급감' },
    ])
  })

  it('full_block_warns_about_stop_loss', async () => {
    const { user } = await renderBlocks([])
    await user.click(screen.getByTestId('btn-block'))
    const dialog = screen.getByTestId('confirm-dialog')
    expect(dialog).toHaveTextContent('보유분의 손절·익절과 청산은 계속합니다')
    expect(dialog).not.toHaveTextContent('나가지 않습니다')
    await user.click(screen.getByRole('radio', { name: '전체' }))
    expect(dialog).toHaveTextContent('보유분의 손절·익절과 수동 청산도 나가지 않습니다')
    expect(submit()).toHaveClass('btn-danger')
  })
})

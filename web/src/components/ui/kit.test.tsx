/** 키트의 공개 동작. 화면이 기대는 역할·이름·상태를 본다. */
import { keepPreviousData, type QueryClient, useQuery, type UseQueryResult } from '@tanstack/react-query'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { type ReactNode, useState } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { SKELETON_DELAY_MS, TEXT_PREVIEW_CHARS } from '../../config.ts'
import { DASH } from '../../lib/format.ts'
import type { Tone } from '../../lib/toast.ts'
import { renderWithProviders } from '../../test/render.tsx'
import * as kit from './index.ts'
import {
  AsOf,
  Banner,
  Button,
  Card,
  Checkbox,
  ChipToggleGroup,
  type Column,
  CopyButton,
  DataTable,
  DateField,
  EnumChip,
  ErrorPanel,
  FilterBar,
  Icon,
  JsonView,
  KeyValueList,
  Meter,
  NumberField,
  PageHeader,
  Pager,
  QueryBoundary,
  SegmentedControl,
  Select,
  SignedNumber,
  Skeleton,
  Spinner,
  StatTile,
  StatusBadge,
  SymbolCell,
  Tabs,
  TextBlock,
  TextField,
  Timeline,
} from './index.ts'

afterEach(() => vi.useRealTimers())

const TONES: Tone[] = ['good', 'warning', 'serious', 'critical', 'neutral', 'info']

it('index_exports_every_component', () => {
  const internal = ['FieldShell', 'ModalFrame', 'ModalHeader', 'ToneIcon']
  const files = Object.keys(import.meta.glob('./[A-Z]*.tsx')).map((p) => p.slice(2, -4))
  expect(files.length).toBeGreaterThan(30)
  expect(Object.keys(kit).toSorted()).toEqual(files.filter((f) => !internal.includes(f)).toSorted())
})

it('signed_number_sign_arrow_class_aria', () => {
  const cases: [kit.SignedNumberProps, text: string, cls: string, spoken: string][] = [
    [{ value: 12300, kind: 'krw' }, '▲+12,300원', 'dir-up', '상승 12,300원'],
    [{ value: -4500, kind: 'krw' }, '▼−4,500원', 'dir-down', '하락 4,500원'],
    [{ value: 0, kind: 'krw' }, '–0원', 'dir-flat', '보합 0원'],
    [{ value: '2.5', kind: 'pct' }, '▲+2.50%', 'dir-up', '상승 2.50%'],
    [{ value: '-0.86', kind: 'pct' }, '▼−0.86%', 'dir-down', '하락 0.86%'],
    [{ value: '1.25', kind: 'pct', digits: 1 }, '▲+1.3%', 'dir-up', '상승 1.3%'],
    [{ value: 1200, kind: 'price' }, '▲+1,200', 'dir-up', '상승 1,200'],
    [{ value: -300, kind: 'price' }, '▼−300', 'dir-down', '하락 300'],
    [{ value: null, kind: 'pct' }, DASH, 'dir-flat', '값 없음'],
  ]
  for (const [props, text, cls, spoken] of cases) {
    const { container, unmount } = render(<SignedNumber {...props} />)
    const el = screen.getByRole('img', { name: spoken })
    expect(container).toHaveTextContent(text)
    expect(el, text).toHaveClass(cls)
    unmount()
  }
})

it('signed_number_rounding_to_zero_is_flat', () => {
  // 0.00%에 상승 화살표가 붙으면 숫자와 화살표가 다른 말을 한다.
  render(<><SignedNumber value="0.001" kind="pct" /><SignedNumber value="0.001" kind="price" /></>)
  expect(screen.getByRole('img', { name: '보합 0.00%' })).toHaveClass('dir-flat')
  expect(screen.getByRole('img', { name: '보합 0' })).toHaveTextContent(/^–0$/)
})

it('status_badge_has_icon_and_label', () => {
  const shapes = new Map<Tone, string | null>()
  for (const tone of TONES) {
    const { unmount } = render(<StatusBadge tone={tone} label="상태" testId="badge" />)
    const badge = screen.getByTestId('badge')
    expect(badge).toHaveTextContent(/^상태$/)
    expect(badge).toHaveClass('badge', `tone-${tone}`)
    const icon = badge.querySelector('svg')
    expect(icon, tone).toHaveAttribute('aria-hidden', 'true')
    shapes.set(tone, icon?.querySelector('path')?.getAttribute('d') ?? null)
    unmount()
  }
  // 색을 못 보아도 갈리도록 모양이 다르다.
  expect(new Set([shapes.get('good'), shapes.get('warning'), shapes.get('critical')]).size).toBe(3)

  render(<StatusBadge tone="good" label="시계" icon="clock" testId="badge" />)
  expect(screen.getByTestId('badge').querySelector('path')?.getAttribute('d')).not.toBe(shapes.get('good'))
})

it('enum_chip_falls_back_to_raw', () => {
  const labels = { FILLED: '체결 완료' }
  const tones = { FILLED: 'good' } as const
  const { container, rerender } = render(<EnumChip value="FILLED" labels={labels} tones={tones} />)
  expect(container).toHaveTextContent(/^체결 완료$/)
  expect(container.querySelector('.chip')).toHaveClass('tone-good')
  expect(container.querySelector('svg')).not.toBeNull()

  // 사전에 없는 값, 그리고 객체가 물려받은 이름과 같은 값도 그대로 보인다.
  for (const raw of ['BRAND_NEW', 'constructor', 'toString']) {
    rerender(<EnumChip value={raw} labels={labels} tones={tones} />)
    expect(container.querySelector('code.font-mono')).toHaveTextContent(raw)
    expect(container.querySelector('.chip')).toHaveClass('tone-neutral')
    expect(container.querySelector('svg')).toBeNull()
  }

  rerender(<EnumChip value={null} labels={labels} />)
  expect(container).toHaveTextContent(DASH)
  expect(container.querySelector('.chip')).toBeNull()
})

it('meter_role_values_tone', () => {
  const cases: [Pick<kit.MeterProps, 'used' | 'limit' | 'unit' | 'breached'>, now: number, fill: string, tone: Tone, text: string][] = [
    [{ used: '1.2', limit: '3.0', unit: '%' }, 1.2, '40%', 'neutral', '사용 1.2 / 한도 3.0%'],
    [{ used: '2.4', limit: '3.0', unit: '%', breached: null }, 2.4, '80%', 'warning', '사용 2.4 / 한도 3.0%'],
    [{ used: 1234, limit: 5000, unit: '회' }, 1234, '24.68%', 'neutral', '사용 1,234 / 한도 5,000회'],
    [{ used: 5, limit: 5, unit: '회' }, 5, '100%', 'critical', '사용 5 / 한도 5회'],
    // 서버의 판정이 비율보다 앞선다.
    [{ used: '1.0', limit: '4.0', unit: '%', breached: true }, 1, '25%', 'critical', '사용 1.0 / 한도 4.0%'],
    [{ used: '3.1', limit: '3.0', unit: '%', breached: false }, 3, '100%', 'warning', '사용 3.1 / 한도 3.0%'],
    [{ used: 0, limit: 0, unit: '회' }, 0, '100%', 'critical', '사용 0 / 한도 0회'],
    [{ used: '0.42', limit: '20', unit: 'USD' }, 0.42, '2.1%', 'neutral', '사용 0.42 / 한도 20 USD'],
  ]
  for (const [props, now, fill, tone, text] of cases) {
    const { container, unmount } = render(<Meter label="일일 손실" testId="limit-x" {...props} />)
    const meter = screen.getByRole('meter', { name: '일일 손실' })
    expect(meter).toHaveAttribute('aria-valuemin', '0')
    expect(meter).toHaveAttribute('aria-valuemax', String(Number(props.limit)))
    expect(meter).toHaveAttribute('aria-valuenow', String(now))
    expect(meter).toHaveAttribute('aria-valuetext', text)
    expect(screen.getByText(text)).toBeInTheDocument()
    const bar = meter.firstElementChild as HTMLElement
    expect(bar, text).toHaveClass(`tone-${tone}`)
    expect(Number.parseFloat(bar.style.width)).toBeCloseTo(Number.parseFloat(fill), 5)
    // 위험은 색만이 아니라 글자와 아이콘으로도 말한다.
    const word = { critical: '한도 도달', warning: '한도 근접' }[tone as string]
    expect(container.querySelectorAll('svg')).toHaveLength(word === undefined ? 0 : 1)
    if (word !== undefined) expect(screen.getByTestId('limit-x')).toHaveTextContent(word)
    unmount()
  }
})

it('meter_without_limit', () => {
  const { rerender } = render(<Meter label="진입" used={3} limit={null} unit="회" />)
  expect(screen.getByText('사용 3회 / 한도 없음')).toBeInTheDocument()
  expect(screen.queryByRole('meter')).toBeNull()

  // 사용량을 모르는 것은 0이 아니다. 빈 막대를 그리지 않는다.
  rerender(<Meter label="진입" used={null} limit="5" unit="회" />)
  expect(screen.getByText(`사용 ${DASH} / 한도 5회`)).toBeInTheDocument()
  expect(screen.queryByRole('meter')).toBeNull()
})

function Probe({ queryFn, ...parts }: { queryFn: () => Promise<string[]>; empty?: ReactNode; missing?: ReactNode }) {
  const query = useQuery({ queryKey: ['probe'], queryFn })
  return (
    <QueryBoundary query={query} isEmpty={(d) => d.length === 0} {...parts}>
      {(d) => <p>내용 {d.join()}</p>}
    </QueryBoundary>
  )
}

/** 폴링 한 번이 시작된 화면. TanStack은 알림을 타이머로 미루므로 시간을 흘려야 화면에 닿는다. */
function startPoll(client: QueryClient, key: readonly unknown[]): void {
  act(() => void client.refetchQueries({ queryKey: key }))
  act(() => vi.advanceTimersByTime(SKELETON_DELAY_MS))
  expect(client.isFetching({ queryKey: key })).toBe(1)
}

it('query_boundary_states', async () => {
  vi.useFakeTimers()
  let fail = (_reason: unknown) => {}
  const queryFn = vi.fn(() => new Promise<string[]>((_, reject) => (fail = reject)))
  const { user, queryClient } = renderWithProviders(<Probe queryFn={queryFn} />)

  // 금방 끝날 수 있는 동안에는 아무것도 번쩍이지 않는다.
  act(() => vi.advanceTimersByTime(SKELETON_DELAY_MS - 1))
  expect(screen.queryByRole('status')).toBeNull()
  act(() => vi.advanceTimersByTime(1))
  expect(screen.getByRole('status')).toHaveTextContent('불러오는 중')

  fail(Object.assign(new Error('잠김'), { code: 'ledger_unavailable' }))
  expect(await screen.findByTestId('query-error')).toHaveTextContent('잠김')
  expect(screen.queryByText('불러오는 중')).toBeNull()

  queryFn.mockResolvedValue(['가'])
  await user.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByText('내용 가')).toBeInTheDocument()
  expect(screen.queryByTestId('query-error')).toBeNull()

  // 다시 읽기에 실패해도 마지막 내용은 남는다.
  queryFn.mockRejectedValue(new Error('끊김'))
  await act(() => queryClient.refetchQueries({ queryKey: ['probe'] }))
  expect(await screen.findByText('갱신 실패')).toBeInTheDocument()
  expect(screen.getByText('내용 가')).toBeInTheDocument()
  expect(screen.queryByTestId('query-error')).toBeNull()

  queryFn.mockResolvedValue([])
  await user.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByTestId('query-empty')).toHaveTextContent('표시할 항목이 없습니다')
  expect(screen.queryByText('갱신 실패')).toBeNull()
})

// 데이터가 없는 조회는 다시 읽는 동안 오류가 지워진다(TanStack). 화면까지 지우면 폴링마다 오류와 뼈대가 번갈아 깜빡인다.
it('query_boundary_error_stays_through_polls', async () => {
  vi.useFakeTimers()
  let fail = (_reason: unknown) => {}
  const queryFn = () => new Promise<string[]>((_, reject) => (fail = reject))
  const { user, queryClient } = renderWithProviders(<Probe queryFn={queryFn} />)
  fail(new Error('첫 실패'))
  const retry = await screen.findByRole('button', { name: '다시 시도' })
  retry.focus()

  startPoll(queryClient, ['probe'])
  expect(screen.getByTestId('query-error')).toHaveTextContent('첫 실패')
  expect(screen.getByTestId('query-error')).not.toHaveAttribute('aria-busy')
  fail(new Error('다음 실패'))
  expect(await screen.findByText('다음 실패')).toBeInTheDocument()
  expect(retry).toHaveFocus()

  // 사람이 누른 다시 읽기는 끝날 때까지 나타낸다. 단추는 끄지 않아 포커스가 남는다.
  await user.keyboard('{Enter}')
  expect(screen.getByTestId('query-error')).toHaveAttribute('aria-busy', 'true')
  fail(new Error('또 실패'))
  expect(await screen.findByText('또 실패')).toBeInTheDocument()
  expect(screen.getByTestId('query-error')).not.toHaveAttribute('aria-busy')
  expect(retry).toHaveFocus()
})

it('query_boundary_retry_button_stays_on_during_polls', async () => {
  vi.useFakeTimers()
  let fail = (_reason: unknown) => {}
  const queryFn = vi.fn(() => Promise.resolve(['가']))
  const { user, queryClient } = renderWithProviders(<Probe queryFn={queryFn} />)
  await screen.findByText('내용 가')
  queryFn.mockImplementation(() => new Promise((_, reject) => (fail = reject)))
  startPoll(queryClient, ['probe'])
  fail(new Error('끊김'))
  const retry = await screen.findByRole('button', { name: '다시 시도' })
  retry.focus()

  // 몇 초마다 꺼졌다 켜지는 단추는 누르기 어렵고 포커스도 잃는다.
  startPoll(queryClient, ['probe'])
  expect(retry).toBeEnabled()
  expect(retry).toHaveFocus()
  expect(retry.closest('[aria-busy]')).toBeNull()
  fail(new Error('끊김'))
  await act(() => vi.advanceTimersByTimeAsync(0))

  await user.keyboard('{Enter}')
  expect(retry.closest('[aria-busy]')).not.toBeNull()
  fail(new Error('끊김'))
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(retry.closest('[aria-busy]')).toBeNull()
  expect(retry).toHaveFocus()
})

it('query_boundary_failed_page_does_not_fall_back_to_the_previous_one', async () => {
  vi.useFakeTimers()
  let fail = (_reason: unknown) => {}
  function Pages() {
    const [page, setPage] = useState(1)
    const query = useQuery({
      queryKey: ['paged', page],
      queryFn: () => (page === 1 ? Promise.resolve('첫 쪽의 행') : new Promise<string>((_, reject) => (fail = reject))),
      placeholderData: keepPreviousData,
    })
    return (
      <>
        <button type="button" onClick={() => setPage(page + 1)}>다음</button>
        <QueryBoundary query={query}>{(d) => <p>{d}</p>}</QueryBoundary>
      </>
    )
  }
  const { user, queryClient } = renderWithProviders(<Pages />)
  await screen.findByText('첫 쪽의 행')
  await user.click(screen.getByRole('button', { name: '다음' }))
  expect(screen.getByText('첫 쪽의 행').parentElement).toHaveAttribute('aria-busy', 'true')
  fail(new Error('둘째 쪽 실패'))
  await screen.findByText('둘째 쪽 실패')
  startPoll(queryClient, ['paged', 2])
  expect(screen.getByTestId('query-error')).toHaveTextContent('둘째 쪽 실패')
  expect(screen.queryByText('첫 쪽의 행')).toBeNull()

  // 붙들어 둔 실패는 그 조회의 것이다. 처음 읽는 셋째 쪽에까지 남지 않는다.
  await user.click(screen.getByRole('button', { name: '다음' }))
  expect(screen.queryByTestId('query-error')).toBeNull()
  expect(screen.getByText('첫 쪽의 행').parentElement).toHaveAttribute('aria-busy', 'true')
})

it('query_boundary_missing_stays_through_polls', async () => {
  vi.useFakeTimers()
  let fail = (_reason: unknown) => {}
  const queryFn = vi.fn(() => new Promise<string[]>((_, reject) => (fail = reject)))
  const { queryClient } = renderWithProviders(<Probe queryFn={queryFn} missing="그런 실행은 없습니다" />)
  const answer = async (status: number) => {
    fail(Object.assign(new Error(`응답 ${status}`), { status }))
    await act(() => vi.advanceTimersByTimeAsync(0))
  }
  // 422는 주소에 적힌 번호의 모양이 틀린 것이다.
  for (const status of [404, 422]) {
    await answer(status)
    expect(screen.getByText('그런 실행은 없습니다')).toBeInTheDocument()
    expect(screen.queryByTestId('query-error')).toBeNull()
    startPoll(queryClient, ['probe'])
    expect(screen.getByText('그런 실행은 없습니다')).toBeInTheDocument()
  }

  // 읽지 못한 것은 없는 것이 아니다.
  await answer(503)
  expect(screen.getByTestId('query-error')).toHaveTextContent('응답 503')
  expect(screen.queryByText('그런 실행은 없습니다')).toBeNull()

  // 뒤에 생기면 보인다. 그 뒤에 없어져도 보던 것은 남는다.
  queryFn.mockResolvedValue(['가'])
  await act(() => queryClient.refetchQueries({ queryKey: ['probe'] }))
  expect(await screen.findByText('내용 가')).toBeInTheDocument()
  queryFn.mockRejectedValue(Object.assign(new Error('응답 404'), { status: 404 }))
  await act(() => queryClient.refetchQueries({ queryKey: ['probe'] }))
  expect(await screen.findByText('갱신 실패')).toBeInTheDocument()
  expect(screen.getByText('내용 가')).toBeInTheDocument()
})

it('query_boundary_custom_empty', async () => {
  renderWithProviders(<Probe queryFn={() => Promise.resolve([])} empty={<p>오늘 체결이 없습니다</p>} />)
  expect(await screen.findByTestId('query-empty')).toHaveTextContent(/^오늘 체결이 없습니다$/)
})

it('query_boundary_marks_placeholder_data', () => {
  // 필터를 바꾼 뒤 새 결과가 오기 전까지 앞의 결과를 보이는 동안이다.
  const query = { data: '앞 결과', isError: false, isPlaceholderData: true } as UseQueryResult<string>
  const { container, rerender } = render(<QueryBoundary query={query}>{(d) => <p>{d}</p>}</QueryBoundary>)
  expect(container.firstElementChild).toHaveAttribute('aria-busy', 'true')
  rerender(<QueryBoundary query={{ ...query, isPlaceholderData: false } as typeof query}>{(d) => <p>{d}</p>}</QueryBoundary>)
  expect(container.firstElementChild).not.toHaveAttribute('aria-busy')
})

it('error_panel_shows_code_and_request_id', async () => {
  const cases: [error: unknown, title: string, texts: string[]][] = [
    [
      { code: 'ledger_unavailable', message: '원장이 잠겼습니다', requestId: 'r-1' },
      '원장이 잠시 응답하지 않습니다',
      ['원장이 잠겼습니다', 'ledger_unavailable · request_id r-1'],
    ],
    [{ code: 'brand_new', message: '처음 보는 오류' }, '화면을 그리는 중 문제가 생겼습니다', ['처음 보는 오류', 'brand_new']],
    [{ code: 'constructor' }, '화면을 그리는 중 문제가 생겼습니다', ['constructor']],
    [new Error('그리다 실패'), '화면을 그리는 중 문제가 생겼습니다', ['그리다 실패']],
    [null, '화면을 그리는 중 문제가 생겼습니다', []],
    ['글자', '화면을 그리는 중 문제가 생겼습니다', []],
  ]
  for (const [error, title, texts] of cases) {
    const { unmount } = render(<ErrorPanel error={error} />)
    expect(screen.getByText(title)).toBeInTheDocument()
    for (const text of texts) expect(screen.getByText(text)).toBeInTheDocument()
    expect(screen.queryByRole('button')).toBeNull()
    unmount()
  }
  const onRetry = vi.fn()
  render(<ErrorPanel error={null} onRetry={onRetry} />)
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(onRetry).toHaveBeenCalledOnce()
})

interface Row {
  id: number
  name: string
  qty: number | null
}
const ROWS: Row[] = [
  { id: 1, name: '나 10', qty: 30 },
  { id: 2, name: '가', qty: null },
  { id: 3, name: '나 9', qty: -5 },
]
const COLUMNS: Column<Row>[] = [
  { id: 'name', header: '종목', cell: (r) => r.name, sortValue: (r) => r.name },
  { id: 'qty', header: '수량', align: 'right', cell: (r) => r.qty ?? DASH, sortValue: (r) => r.qty },
  { id: 'note', header: '비고', cell: (r) => <button type="button">메모 {r.id}</button> },
]
const firstCells = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0]?.textContent)

it('data_table_caption_sort_aria', async () => {
  const user = userEvent.setup()
  render(<DataTable caption="보유 종목" columns={COLUMNS} rows={ROWS} rowKey={(r) => r.id} testId="t" />)
  expect(within(screen.getByTestId('t')).getByRole('table', { name: '보유 종목' })).toBeInTheDocument()
  const [name, qty, note] = screen.getAllByRole('columnheader')
  expect(name).toHaveAttribute('aria-sort', 'none')
  expect(note).not.toHaveAttribute('aria-sort')
  expect(within(note!).queryByRole('button')).toBeNull()
  expect(screen.getAllByRole('cell')[1]).toHaveClass('num')
  expect(firstCells()).toEqual(['나 10', '가', '나 9'])

  // 글자 속 숫자는 크기로 견준다('9'가 '10'보다 앞).
  await user.click(screen.getByRole('button', { name: '종목' }))
  expect(name).toHaveAttribute('aria-sort', 'ascending')
  expect(firstCells()).toEqual(['가', '나 9', '나 10'])

  // 값이 없는 행은 어느 방향이든 맨 뒤다.
  await user.click(screen.getByRole('button', { name: '수량' }))
  expect(name).toHaveAttribute('aria-sort', 'none')
  expect(qty).toHaveAttribute('aria-sort', 'ascending')
  expect(firstCells()).toEqual(['나 9', '나 10', '가'])
  await user.click(screen.getByRole('button', { name: '수량' }))
  expect(qty).toHaveAttribute('aria-sort', 'descending')
  expect(firstCells()).toEqual(['나 10', '나 9', '가'])

  await user.click(screen.getByRole('button', { name: '수량' }))
  expect(qty).toHaveAttribute('aria-sort', 'none')
  expect(firstCells()).toEqual(['나 10', '가', '나 9'])
})

it('data_table_row_link', async () => {
  const user = userEvent.setup()
  const onRowClick = vi.fn()
  render(<DataTable caption="실행" columns={COLUMNS} rows={ROWS} rowKey={(r) => r.id} onRowClick={onRowClick} />)

  // 링크를 눌러도 행의 클릭과 겹쳐 두 번 불리지 않는다.
  await user.click(screen.getByRole('link', { name: '가' }))
  expect(onRowClick.mock.calls).toEqual([[ROWS[1]]])
  await user.click(screen.getByText('30'))
  expect(onRowClick.mock.calls.at(-1)).toEqual([ROWS[0]])
  expect(onRowClick).toHaveBeenCalledTimes(2)

  // 행 안의 다른 단추는 제 일만 한다.
  await user.click(screen.getByRole('button', { name: '메모 3' }))
  expect(onRowClick).toHaveBeenCalledTimes(2)

  screen.getByRole('link', { name: '나 9' }).focus()
  await user.keyboard('{Enter}')
  expect(onRowClick.mock.calls.at(-1)).toEqual([ROWS[2]])
})

it('data_table_row_click_only_for_clicks_on_the_row', async () => {
  const user = userEvent.setup()
  const onRowClick = vi.fn()
  const columns: Column<Row>[] = [
    { id: 'id', header: '번호', cell: (r) => r.id },
    { id: 'raw', header: '원문', cell: () => <JsonView value={{ a: 1 }} collapsed /> },
    { id: 'memo', header: '메모', cell: () => <textarea aria-label="메모" /> },
    { id: 'no', header: '주문번호', cell: () => '0000123' },
  ]
  render(<DataTable caption="주문" columns={columns} rows={ROWS.slice(0, 1)} rowKey={(r) => r.id} onRowClick={onRowClick} />)
  await user.click(screen.getByText('JSON 보기'))
  await user.click(screen.getByLabelText('메모'))
  expect(onRowClick).not.toHaveBeenCalled()

  // 주문번호를 끌어서 고른 뒤 놓는 것도 클릭으로 온다. 옮겨 가면 고른 글자를 복사할 수 없다.
  const cell = screen.getByText('0000123')
  getSelection()?.selectAllChildren(cell)
  fireEvent.click(cell)
  expect(onRowClick).not.toHaveBeenCalled()
  getSelection()?.removeAllRanges()
  fireEvent.click(cell)
  expect(onRowClick).toHaveBeenCalledOnce()
})

// `sr-only`는 절대 위치다. 기준 상자가 없으면 셸의 스크롤을 빠져나가 문서 자체를 늘리고, 끝까지 내리면
// 상태 줄과 긴급 정지가 화면 밖으로 밀린다(크로뮴으로 확인). jsdom에는 배치가 없어 상자가 있는지만 본다.
it('hidden_text_stays_inside_a_positioned_box', () => {
  const columns: Column<Row>[] = [{ id: 'go', header: <span className="sr-only">명령</span>, cell: () => '해제' }]
  const { container } = render(
    <>
      <DataTable caption="차단된 종목" columns={columns} rows={ROWS} rowKey={(r) => r.id} />
      <Skeleton />
    </>,
  )
  const hidden = [...container.querySelectorAll('.sr-only')]
  expect(hidden.map((el) => el.textContent)).toEqual(['차단된 종목', '명령', '불러오는 중'])
  expect(hidden.filter((el) => el.closest('.relative') === null)).toEqual([])

  // 키트에서 글자를 숨기는 파일이 늘면 위의 목록에도 더한다.
  const sources = import.meta.glob<string>(['./*.tsx', '../../charts/*.tsx', '!**/*.test.tsx'], {
    query: '?raw',
    import: 'default',
    eager: true,
  })
  const hiding = Object.entries(sources).filter(([, text]) => text.includes('sr-only'))
  expect(hiding.map(([path]) => path)).toEqual(['./DataTable.tsx', './Skeleton.tsx'])
})

it('data_table_tone_and_empty', () => {
  const { rerender } = render(
    <DataTable
      caption="주문"
      columns={COLUMNS}
      rows={ROWS}
      rowKey={(r) => r.id}
      rowTone={(r) => (r.id === 2 ? 'critical' : undefined)}
    />,
  )
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.getAllByRole('row').map((r) => r.classList.contains('tone-critical'))).toEqual([false, false, true, false])

  rerender(<DataTable caption="주문" columns={COLUMNS} rows={[]} rowKey={(r) => r.id} />)
  expect(screen.getAllByRole('row')).toHaveLength(1)
  expect(screen.getByText('표시할 항목이 없습니다')).toBeInTheDocument()

  rerender(<DataTable caption="주문" columns={COLUMNS} rows={[]} rowKey={(r) => r.id} empty="미체결 주문 없음" />)
  expect(screen.getByText('미체결 주문 없음')).toBeInTheDocument()
  expect(screen.queryByText('표시할 항목이 없습니다')).toBeNull()
})

it('pager_buttons', async () => {
  const user = userEvent.setup()
  const calls = { onFirst: vi.fn(), onPrev: vi.fn(), onNext: vi.fn() }
  const { rerender } = render(<Pager page={1} hasPrev={false} hasNext {...calls} />)
  expect(screen.getByText('1쪽')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '처음' })).toBeDisabled()
  expect(screen.getByTestId('pager-prev')).toBeDisabled()
  await user.click(screen.getByTestId('pager-next'))
  expect(calls.onNext).toHaveBeenCalledOnce()

  rerender(<Pager page={3} hasPrev hasNext={false} {...calls} />)
  expect(screen.getByTestId('pager-next')).toBeDisabled()
  await user.click(screen.getByTestId('pager-prev'))
  await user.click(screen.getByRole('button', { name: '처음' }))
  expect(calls.onPrev).toHaveBeenCalledOnce()
  expect(calls.onFirst).toHaveBeenCalledOnce()
})

it('tabs_arrow_keys', async () => {
  const user = userEvent.setup()
  const tabs = [{ id: 'orders', label: '주문', badge: 3 }, { id: 'intents', label: '의도', badge: 0 }, { id: 'fills', label: '체결' }]
  function Host({ initial }: { initial: string }) {
    const [active, setActive] = useState(initial)
    return <Tabs tabs={tabs} active={active} onChange={setActive} />
  }
  const { unmount } = render(<Host initial="orders" />)
  const selected = () => screen.getByRole('tab', { selected: true })
  expect(within(screen.getByRole('tablist')).getAllByRole('tab')).toHaveLength(3)
  expect(screen.getByTestId('tab-orders')).toHaveTextContent('주문3')
  expect(screen.getByTestId('tab-intents')).toHaveTextContent(/^의도$/)

  await user.tab()
  const steps: [key: string, id: string][] = [
    ['{ArrowRight}', 'intents'],
    ['{ArrowRight}', 'fills'],
    ['{ArrowRight}', 'orders'],
    ['{ArrowLeft}', 'fills'],
    ['{Home}', 'orders'],
    ['{End}', 'fills'],
  ]
  for (const [key, id] of steps) {
    await user.keyboard(key)
    expect(selected(), key).toBe(screen.getByTestId(`tab-${id}`))
    expect(selected()).toHaveFocus()
    // 탭 목록은 Tab 키로 한 번만 멈춘다.
    expect(screen.getAllByRole('tab').filter((t) => t.tabIndex === 0)).toEqual([selected()])
  }
  await user.click(screen.getByTestId('tab-intents'))
  expect(selected()).toBe(screen.getByTestId('tab-intents'))
  unmount()

  // 주소에 모르는 탭이 있어도 키보드로 닿는다.
  render(<Host initial="nope" />)
  expect(screen.queryByRole('tab', { selected: true })).toBeNull()
  await user.tab()
  expect(screen.getByTestId('tab-orders')).toHaveFocus()
})

it('text_block_truncates_and_expands', async () => {
  const user = userEvent.setup()
  const { container, rerender } = render(<TextBlock text={'가나다라마'} maxChars={3} />)
  const shown = () => container.querySelector('pre')?.textContent
  expect(shown()).toBe('가나다…')
  await user.click(screen.getByRole('button', { name: '전체 보기 (5자)' }))
  expect(shown()).toBe('가나다라마')
  await user.click(screen.getByRole('button', { name: '접기' }))
  expect(shown()).toBe('가나다…')

  rerender(<TextBlock text={'가나😀다'} maxChars={3} />)
  expect(shown()).toBe('가나…')

  rerender(<TextBlock text={'가'.repeat(TEXT_PREVIEW_CHARS)} />)
  expect(shown()).toHaveLength(TEXT_PREVIEW_CHARS)
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<TextBlock text={'가'.repeat(TEXT_PREVIEW_CHARS + 1)} />)
  expect(shown()).toHaveLength(TEXT_PREVIEW_CHARS + 1)
  expect(screen.getByRole('button', { name: '전체 보기 (4,001자)' })).toBeInTheDocument()

  rerender(<TextBlock text={null} />)
  expect(container).toHaveTextContent(DASH)
})

it('json_view_is_text_only', () => {
  const value = { html: '<img src=x onerror=alert(1)>', n: [1, null] }
  const { container, rerender } = render(<JsonView value={value} />)
  expect(container.querySelector('img')).toBeNull()
  expect(container.querySelector('pre')?.textContent).toBe(JSON.stringify(value, null, 2))
  expect(container.querySelector('pre')?.childElementCount).toBe(0)

  rerender(<JsonView value={value} collapsed />)
  expect(container.querySelector('details')).not.toHaveAttribute('open')

  for (const nothing of [null, undefined]) {
    rerender(<JsonView value={nothing} />)
    expect(container).toHaveTextContent(DASH)
  }
})

it('fields_label_error_association', () => {
  const shared = { label: '칸', hint: '도움말', onChange: () => {} }
  const cases: [name: string, withError: (error?: string) => ReactNode][] = [
    ['TextField', (error) => <TextField {...shared} value="" error={error} />],
    ['NumberField', (error) => <NumberField {...shared} value={null} error={error} unit="주" />],
    ['DateField', (error) => <DateField {...shared} value="" error={error} />],
    ['Select', (error) => <Select {...shared} value="a" options={[{ value: 'a', label: 'A' }]} error={error} />],
    ['Checkbox', (error) => <Checkbox {...shared} value={false} error={error} />],
  ]
  for (const [name, field] of cases) {
    const { rerender, unmount } = render(field())
    expect(screen.getByLabelText('칸'), name).toBeValid()
    expect(screen.getByLabelText('칸'), name).toHaveAccessibleDescription('도움말')
    rerender(field('틀렸습니다'))
    expect(screen.getByLabelText('칸'), name).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('칸'), name).toHaveAccessibleDescription('도움말 틀렸습니다')
    unmount()
  }
})

it('fields_report_typed_values', async () => {
  const user = userEvent.setup()
  const seen: unknown[] = []
  function Host() {
    const [text, setText] = useState('')
    const [num, setNum] = useState<number | null>(null)
    const [date, setDate] = useState('')
    const [pick, setPick] = useState<'a' | 'b'>('a')
    const [on, setOn] = useState(false)
    const log = <V,>(set: (v: V) => void) => (v: V) => {
      seen.push(v)
      set(v)
    }
    return (
      <>
        <TextField label="글" value={text} onChange={log(setText)} />
        <NumberField label="수" value={num} onChange={log(setNum)} />
        <DateField label="날" value={date} onChange={log(setDate)} />
        <Select label="고름" value={pick} onChange={log(setPick)} options={[{ value: 'a', label: 'A' }, { value: 'b', label: 'B' }]} />
        <Checkbox label="켬" value={on} onChange={log(setOn)} />
      </>
    )
  }
  render(<Host />)
  const last = () => seen.at(-1)
  await user.type(screen.getByLabelText('글'), '가나')
  expect(last()).toBe('가나')
  await user.type(screen.getByLabelText('수'), '12.5')
  expect(last()).toBe(12.5)
  await user.clear(screen.getByLabelText('수'))
  expect(last()).toBeNull()
  fireEvent.change(screen.getByLabelText('날'), { target: { value: '2026-12-23' } })
  expect(last()).toBe('2026-12-23')
  await user.selectOptions(screen.getByLabelText('고름'), 'B')
  expect(last()).toBe('b')
  await user.click(screen.getByLabelText('켬'))
  expect(last()).toBe(true)
})

// 브라우저는 연도의 첫 글자를 치자마자 `0002-12-23`을 온전한 날짜라고 알린다(크로뮴으로 확인).
it('date_field_reports_only_whole_days', () => {
  const onChange = vi.fn()
  render(<DateField label="거래일" value="" onChange={onChange} />)
  const field = screen.getByLabelText('거래일')
  for (const text of ['0002-12-23', '0020-12-23', '0202-12-23', '2026-12-23', '']) {
    fireEvent.change(field, { target: { value: text } })
    expect(field).toHaveValue(text)
  }
  expect(onChange.mock.calls).toEqual([['2026-12-23'], ['']])
})

// 값을 주소에 두는 화면은 알린 날을 한발 늦게 돌려준다. 그사이 친 글자가 지워지면 남은 글자가 다른 날이 된다.
it('date_field_late_value_leaves_the_typing_alone', () => {
  const onChange = vi.fn()
  const show = (value: string) => <DateField label="거래일" value={value} onChange={onChange} />
  const { rerender } = render(show('2026-12-23'))
  const field = screen.getByLabelText('거래일')
  const type = (text: string) => fireEvent.change(field, { target: { value: text } })
  type('2026-11-19')
  type('0002-11-19')
  rerender(show('2026-11-19'))
  expect(field).toHaveValue('0002-11-19')
  type('2025-11-19')
  expect(onChange.mock.calls).toEqual([['2026-11-19'], ['2025-11-19']])
  rerender(show('2025-11-19'))
  expect(field).toHaveValue('2025-11-19')
})

it('date_field_follows_the_value_when_nobody_types', () => {
  const onBlur = vi.fn()
  const show = (value: string) => <DateField label="거래일" value={value} onChange={() => {}} onBlur={onBlur} />
  const { rerender } = render(show('2026-12-23'))
  const field = screen.getByLabelText('거래일')
  // 필터 초기화, 뒤로 가기, 손으로 고친 주소.
  for (const value of ['', '2026-12-22', '0002-12-23', '']) {
    rerender(show(value))
    expect(field).toHaveValue(value)
  }

  // 치다 만 날은 적용되지 않았다. 칸에 남아 있으면 그날로 거른 것처럼 보인다.
  rerender(show('2026-12-21'))
  fireEvent.change(field, { target: { value: '0026-12-23' } })
  expect(field).toHaveValue('0026-12-23')
  fireEvent.blur(field)
  expect(field).toHaveValue('2026-12-21')
  expect(onBlur).toHaveBeenCalledOnce()

  // 다 친 날은 아직 값이 돌아오지 않았어도 옛 날로 돌아가지 않는다.
  fireEvent.change(field, { target: { value: '2026-12-24' } })
  fireEvent.blur(field)
  expect(field).toHaveValue('2026-12-24')
})

it('number_field_refuses_text_that_is_not_a_number', () => {
  const onChange = vi.fn()
  const { rerender } = render(<NumberField label="수량" value={5} onChange={onChange} />)
  const input = screen.getByLabelText<HTMLInputElement>('수량')
  // "5-"를 친 브라우저의 모습: 값은 비고 badInput이 선다(jsdom은 흉내 내지 않는다). 이것을 빈 칸이라고 알리면
  // "비우면 전량"인 수량 칸에서 오타가 전량이 된다.
  Object.defineProperty(input, 'validity', { configurable: true, get: () => ({ badInput: input.value === '' }) })
  fireEvent.input(input, { target: { value: '' } })
  expect(input).toHaveValue(5)
  expect(onChange).not.toHaveBeenCalledWith(null)

  // 빈 칸에 친 "-"는 값이 그대로 비어 있어 React의 onChange가 오지 않는다. 화면에서는 지워야 한다.
  rerender(<NumberField label="수량" value={null} onChange={onChange} />)
  const shown = vi.spyOn(input, 'value', 'set')
  fireEvent.input(input)
  expect(shown).toHaveBeenCalledWith('')
})

it('number_field_wheel_leaves_the_field', () => {
  render(<NumberField label="수량" value={10} onChange={() => {}} />)
  const input = screen.getByLabelText('수량')
  input.focus()
  fireEvent.wheel(input)
  expect(input).not.toHaveFocus()
})

it('select_does_not_show_another_choice', () => {
  const select = (value: string) => (
    <Select label="종목" value={value} onChange={() => {}} options={[{ value: '000660', label: 'SK하이닉스' }]} />
  )
  const { rerender } = render(select('000660'))
  const box = screen.getByLabelText<HTMLSelectElement>('종목')
  const shown = () => box.selectedOptions[0]?.textContent
  expect(shown()).toBe('SK하이닉스')
  expect(box.options).toHaveLength(1)

  // 선택지에 없는 값이면 브라우저는 첫 선택지를 고른 것처럼 그린다. 청산할 종목이 보이는 것과 달라진다.
  rerender(select('005930'))
  expect(shown()).toBe('005930 (목록에 없음)')
  rerender(select(''))
  expect(shown()).toBe('선택하세요')
  expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['SK하이닉스'])
})

it('segmented_control_is_a_radio_group', async () => {
  const onChange = vi.fn()
  const options = [{ value: 'normal', label: '보통' }, { value: 'urgent', label: '긴급' }] as const
  render(<SegmentedControl label="긴급도" options={options} value="normal" onChange={onChange} />)
  const group = screen.getByRole('radiogroup', { name: '긴급도' })
  expect(within(group).getByRole('radio', { name: '보통' })).toBeChecked()
  await userEvent.click(within(group).getByRole('radio', { name: '긴급' }))
  expect(onChange.mock.calls).toEqual([['urgent']])
})

it('chip_toggle_group_keeps_option_order', async () => {
  const onChange = vi.fn()
  const options = ['a', 'b', 'c'].map((v) => ({ value: v, label: v.toUpperCase() }))
  render(<ChipToggleGroup label="토픽" options={options} values={['c', 'b']} onChange={onChange} />)
  const group = screen.getByRole('group', { name: '토픽' })
  expect(within(group).getByRole('button', { name: 'B' })).toHaveAttribute('aria-pressed', 'true')
  expect(within(group).getByRole('button', { name: 'A' })).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(within(group).getByRole('button', { name: 'A' }))
  await userEvent.click(within(group).getByRole('button', { name: 'C' }))
  expect(onChange.mock.calls).toEqual([[['a', 'b', 'c']], [['b']]])
})

it('button_pending_blocks_and_marks_busy', async () => {
  const onClick = vi.fn()
  const { rerender } = render(<Button onClick={onClick} icon="pause">일시정지</Button>)
  const button = screen.getByRole('button', { name: '일시정지' })
  // 양식 안에 두어도 양식을 보내지 않는다.
  expect(button).toHaveAttribute('type', 'button')
  await userEvent.click(button)
  expect(onClick).toHaveBeenCalledOnce()

  rerender(<Button onClick={onClick} icon="pause" pending>일시정지</Button>)
  expect(button).toBeDisabled()
  expect(button).toHaveAttribute('aria-busy', 'true')
  // 기다리는 표시가 아이콘을 대신한다.
  expect(button.querySelectorAll('svg')).toHaveLength(1)
  expect(button.querySelector('svg')).toHaveClass('animate-spin')
  await userEvent.click(button)
  expect(onClick).toHaveBeenCalledOnce()
})

it('icon_and_spinner_are_named_only_with_label', () => {
  const { container, rerender } = render(<><Icon name="link" /><Spinner /></>)
  for (const svg of container.querySelectorAll('svg')) expect(svg).toHaveAttribute('aria-hidden', 'true')
  expect(screen.queryByRole('img')).toBeNull()
  rerender(<><Icon name="link" label="연결" /><Spinner label="처리 중" /></>)
  expect(screen.getAllByRole('img').map((el) => el.getAttribute('aria-label'))).toEqual(['연결', '처리 중'])
})

it('copy_button_reports_result', async () => {
  vi.useFakeTimers()
  const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) })
  const write = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
  render(<CopyButton text="req-1" />)
  await user.click(screen.getByRole('button', { name: '복사' }))
  expect(write).toHaveBeenCalledWith('req-1')
  expect(await screen.findByText('복사됨')).toBeInTheDocument()
  act(() => vi.advanceTimersByTime(2_000))
  expect(screen.getByRole('button')).toHaveTextContent(/^복사$/)

  write.mockRejectedValue(new Error('막힘'))
  await user.click(screen.getByRole('button', { name: '복사' }))
  expect(await screen.findByText('복사 실패')).toBeInTheDocument()
})

it('banner_role_tone_and_parts', () => {
  const { rerender } = render(
    <Banner tone="critical" role="alert" title="응답 없음" testId="b" action={<Button>다시</Button>}>
      설명
    </Banner>,
  )
  const banner = screen.getByRole('alert')
  expect(banner).toBe(screen.getByTestId('b'))
  expect(banner).toHaveClass('banner', 'tone-critical')
  expect(banner).toHaveTextContent('응답 없음설명다시')
  expect(banner.querySelector('svg')).not.toBeNull()

  // 역할은 달라고 할 때만 붙인다. 모든 배너가 낭독을 끊으면 안 된다.
  rerender(<Banner tone="info" title="안내" testId="b" action={false} />)
  expect(screen.getByTestId('b')).not.toHaveAttribute('role')
  expect(screen.getByTestId('b')).toHaveTextContent(/^안내$/)
})

it('card_and_page_header_headings', () => {
  render(
    <>
      <PageHeader title="개요" subtitle="거래일" actions={<Button>새로 고침</Button>} />
      <Card title="자산" asOf="2026-12-23T01:41:05Z" actions={<Button>구간</Button>}>
        내용
      </Card>
      <Card asOf={null}>제목 없음</Card>
    </>,
  )
  expect(screen.getByRole('heading', { level: 1, name: '개요' })).toBeInTheDocument()
  const card = screen.getByRole('region', { name: '자산' })
  expect(within(card).getByRole('heading', { level: 2, name: '자산' })).toBeInTheDocument()
  expect(within(card).getByText('10:41:05')).toHaveAttribute('datetime', '2026-12-23T01:41:05Z')
  expect(screen.getByText('제목 없음')).toHaveTextContent(`기준 ${DASH}`)
})

it('as_of_marks_stale', () => {
  const { container, rerender } = render(<AsOf at="2026-12-23T01:41:05Z" />)
  expect(container).toHaveTextContent(/^기준 10:41:05$/)
  rerender(<AsOf at="2026-12-23T01:41:05Z" stale />)
  expect(container).toHaveTextContent(/^기준 10:41:05지연$/)
})

it('stat_tile_tone_adds_icon', () => {
  const { rerender } = render(<StatTile label="총자산" value="1원" sub="현금" testId="tile" />)
  const tile = screen.getByTestId('tile')
  expect(tile).toHaveTextContent('총자산1원현금')
  expect(tile.querySelector('svg')).toBeNull()
  rerender(<StatTile label="조치 필요" value="2건" tone="critical" testId="tile" />)
  expect(tile).toHaveClass('tone-critical')
  expect(tile.querySelector('svg')).not.toBeNull()
})

it('timeline_orders_items', () => {
  const { container } = render(
    <Timeline
      items={[
        { id: 1, title: '시작', at: '2026-12-23T00:42:23Z', body: '손절 70,200' },
        { id: 2, title: '발동', at: null, tone: 'warning' },
      ]}
    />,
  )
  expect(container.querySelector('ol')).not.toBeNull()
  expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['시작09:42:23손절 70,200', '발동'])
  expect(screen.getAllByRole('listitem')[1]?.querySelector('svg')).not.toBeNull()
  // 톤이 없는 단계의 테두리는 가장 조용해야 한다. 색을 주지 않으면 글자색(흰색)이 되어 가장 눈에 띈다.
  const quiet = [...container.querySelectorAll('li')].map((li) => li.querySelector('.border-axis') !== null)
  expect(quiet).toEqual([true, false])
})

it('key_value_list_and_filter_bar', async () => {
  const onReset = vi.fn()
  const { container } = render(
    <FilterBar onReset={onReset}>
      <KeyValueList items={[{ label: '수량', value: '10주' }, { label: '평단', value: '71,400원' }]} columns={2} />
    </FilterBar>,
  )
  expect([...container.querySelectorAll('dt')].map((e) => e.textContent)).toEqual(['수량', '평단'])
  expect([...container.querySelectorAll('dd')].map((e) => e.textContent)).toEqual(['10주', '71,400원'])
  await userEvent.click(within(screen.getByRole('group', { name: '필터' })).getByRole('button', { name: '필터 초기화' }))
  expect(onReset).toHaveBeenCalledOnce()
})

it('symbol_cell_links_only_with_to', () => {
  const { container, rerender } = render(<SymbolCell symbol="005930" name="삼성전자" />, { wrapper: MemoryRouter })
  expect(container).toHaveTextContent('삼성전자005930')
  expect(screen.queryByRole('link')).toBeNull()
  // 표가 첫 칸에 긋는 밑줄은 inline-flex 안으로 저절로 들어오지 않는다. 없으면 누를 수 있는 행인지 알 수 없다.
  expect(container.firstElementChild).toHaveClass('[text-decoration:inherit]')
  rerender(<SymbolCell symbol="005930" name={null} to="/market/005930" />)
  expect(screen.getByRole('link', { name: '005930' })).toHaveAttribute('href', '/market/005930')
})

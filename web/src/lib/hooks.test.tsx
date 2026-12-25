import { act, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, useLocation, useNavigationType } from 'react-router'
import { expect, it } from 'vitest'
import { useCursorStack } from './pager.ts'
import { useQueryList, useQueryParam } from './url.ts'

it('cursor_stack_moves_between_pages', () => {
  const { result } = renderHook(() => useCursorStack('all'))
  expect(result.current).toMatchObject({ cursor: null, page: 1 })
  act(() => result.current.next('c1'))
  act(() => result.current.next('c2'))
  expect(result.current).toMatchObject({ cursor: 'c2', page: 3 })
  act(() => result.current.prev())
  expect(result.current).toMatchObject({ cursor: 'c1', page: 2 })
  act(() => result.current.first())
  expect(result.current).toMatchObject({ cursor: null, page: 1 })
  act(() => result.current.prev())
  expect(result.current).toMatchObject({ cursor: null, page: 1 })
})

it('cursor_stack_ignores_a_repeated_next', () => {
  // 다음 쪽이 올 때까지 앞 쪽을 그대로 두는 목록에서는 두 번째 누름도 같은 `next_cursor`를 준다.
  const { result } = renderHook(() => useCursorStack('all'))
  act(() => {
    result.current.next('c1')
    result.current.next('c1')
  })
  expect(result.current).toMatchObject({ cursor: 'c1', page: 2 })
  act(() => result.current.next('c1'))
  expect(result.current).toMatchObject({ cursor: 'c1', page: 2 })
  act(() => result.current.next('c2'))
  expect(result.current).toMatchObject({ cursor: 'c2', page: 3 })
})

it('cursor_stack_resets_on_key', () => {
  const seen: (string | null)[] = []
  const { result, rerender } = renderHook(
    ({ key }) => {
      const pager = useCursorStack(key)
      if (key === 'b') seen.push(pager.cursor)
      return pager
    },
    { initialProps: { key: 'a' } },
  )
  act(() => result.current.next('c1'))
  expect(result.current.page).toBe(2)
  rerender({ key: 'b' })
  expect(result.current).toMatchObject({ cursor: null, page: 1 })
  // 새 필터에 옛 커서로 한 번 더 묻는 렌더가 끼어들지 않는다.
  expect(seen.every((cursor) => cursor === null)).toBe(true)
  act(() => result.current.next('d1'))
  expect(result.current).toMatchObject({ cursor: 'd1', page: 2 })
})

function inRouter(route: string) {
  return ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[route]}>{children}</MemoryRouter>
}

it('query_param_roundtrip', () => {
  const { result } = renderHook(
    () => {
      const [tab, setTab] = useQueryParam('tab', 'live')
      const [states, setStates] = useQueryList('states')
      return { tab, setTab, states, setStates, search: useLocation().search, moved: useNavigationType() }
    },
    { wrapper: inRouter('/orders?states=A,B') },
  )
  expect(result.current).toMatchObject({ tab: 'live', states: ['A', 'B'] })
  act(() => result.current.setTab('done'))
  // 필터를 바꿀 때마다 뒤로 가기에 한 칸씩 쌓이지 않는다.
  expect(result.current).toMatchObject({ tab: 'done', states: ['A', 'B'], moved: 'REPLACE' })
  act(() => result.current.setStates(['C']))
  expect(result.current.search).toBe('?states=C&tab=done')
  act(() => result.current.setStates([]))
  act(() => result.current.setTab(null))
  expect(result.current).toMatchObject({ tab: 'live', states: [], search: '' })
})

it('query_params_changed_together_all_stick', async () => {
  const { result } = renderHook(
    () => {
      const [, setTab] = useQueryParam('tab', '')
      const [, setSymbol] = useQueryParam('symbol', '')
      const [, setStates] = useQueryList('states')
      return { setTab, setSymbol, setStates, search: useLocation().search }
    },
    { wrapper: inRouter('/orders?tab=x&symbol=005930&states=A&keep=1') },
  )
  // "필터 초기화"처럼 한 번에 여럿을 지운다.
  act(() => {
    result.current.setTab(null)
    result.current.setSymbol(null)
    result.current.setStates([])
  })
  expect(result.current.search).toBe('?keep=1')
  // 다음 변경은 주소에 있는 지금 값에서 시작한다.
  await act(async () => {
    await Promise.resolve()
  })
  act(() => result.current.setSymbol('000660'))
  expect(result.current.search).toBe('?keep=1&symbol=000660')
})

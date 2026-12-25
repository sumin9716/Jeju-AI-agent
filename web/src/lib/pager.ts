/** keyset 목록의 쪽 넘기기. 한 화면은 한 쪽만 보므로 지나온 커서를 스택으로 기억한다. */
import { useState } from 'react'

export interface CursorStack {
  /** 지금 쪽의 커서. 첫 쪽은 null. */
  cursor: string | null
  /** 1부터 센다. */
  page: number
  next(cursor: string): void
  prev(): void
  first(): void
}

/** `resetKey`(직렬화한 필터)가 바뀌면 첫 쪽으로 돌아간다. */
export function useCursorStack(resetKey: string): CursorStack {
  const [state, setState] = useState<{ key: string; stack: readonly string[] }>({ key: resetKey, stack: [] })
  // 필터가 바뀐 그 렌더부터 첫 쪽을 쓴다. effect로 미루면 옛 커서로 한 번 더 조회한다.
  const stack = state.key === resetKey ? state.stack : []
  const replace = (fn: (prev: readonly string[]) => readonly string[]) =>
    setState((s) => ({ key: resetKey, stack: fn(s.key === resetKey ? s.stack : []) }))
  return {
    cursor: stack.at(-1) ?? null,
    page: stack.length + 1,
    // 다음 쪽이 오기 전에 한 번 더 누르면 같은 커서가 온다. 쌓으면 쪽 번호만 하나 더 간다.
    next: (cursor) => replace((s) => (s.at(-1) === cursor ? s : [...s, cursor])),
    prev: () => replace((s) => s.slice(0, -1)),
    first: () => replace(() => []),
  }
}

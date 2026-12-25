import { Pager } from '../../components/ui/index.ts'
import type { CursorStack } from '../../lib/pager.ts'

/** 쪽이 하나뿐이면 그리지 않는다. `busy`면 아직 앞 조건의 행을 보고 있으므로 그 커서로 넘어가지 않는다. */
export function ListPager({ pager, next, busy }: { pager: CursorStack; next: string | null; busy: boolean }) {
  if (pager.page === 1 && next === null) return null
  return (
    <Pager
      page={pager.page}
      hasPrev={pager.page > 1}
      hasNext={next !== null && !busy}
      onFirst={pager.first}
      onPrev={pager.prev}
      onNext={() => {
        if (next !== null) pager.next(next)
      }}
    />
  )
}

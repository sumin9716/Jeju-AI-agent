import { Button } from './Button.tsx'

export interface PagerProps {
  /** 1부터 센다. */
  page: number
  hasPrev: boolean
  hasNext: boolean
  onFirst: () => void
  onPrev: () => void
  onNext: () => void
}

/** 커서 목록의 쪽 넘기기(`useCursorStack`과 짝). 전체 쪽수는 서버가 주지 않으므로 보이지 않는다. */
export function Pager({ page, hasPrev, hasNext, onFirst, onPrev, onNext }: PagerProps) {
  return (
    <nav aria-label="쪽 이동" className="mt-3 flex items-center justify-end gap-2">
      <Button variant="ghost" disabled={!hasPrev} onClick={onFirst}>
        처음
      </Button>
      <Button disabled={!hasPrev} onClick={onPrev} data-testid="pager-prev">
        이전
      </Button>
      <span className="min-w-12 text-center text-table text-ink-2 tabular-nums" aria-current="page">
        {page}쪽
      </span>
      <Button disabled={!hasNext} onClick={onNext} data-testid="pager-next">
        다음
      </Button>
    </nav>
  )
}

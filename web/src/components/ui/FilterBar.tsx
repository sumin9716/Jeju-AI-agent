import type { ReactNode } from 'react'
import { Button } from './Button.tsx'

export interface FilterBarProps {
  children: ReactNode
  onReset?: () => void
}

/** 목록 위의 필터 한 줄. 배치만 하고 값은 화면이 URL에 둔다. */
export function FilterBar({ children, onReset }: FilterBarProps) {
  return (
    <div role="group" aria-label="필터" className="mb-3 flex flex-wrap items-end gap-3">
      {children}
      {onReset !== undefined && (
        <Button variant="ghost" onClick={onReset}>
          필터 초기화
        </Button>
      )}
    </div>
  )
}

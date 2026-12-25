import type { ReactNode } from 'react'

export interface EmptyStateProps {
  title: ReactNode
  /** 왜 비었는지, 다음에 무엇을 할 수 있는지. */
  hint?: ReactNode
}

export function EmptyState({ title, hint }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-1 px-4 py-8 text-center">
      <p>{title}</p>
      {hint !== undefined && <div className="text-table text-ink-2">{hint}</div>}
    </div>
  )
}

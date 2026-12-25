import type { ReactNode } from 'react'

/** 한 줄에 늘어놓는 이름과 값. */
export function Facts({ children }: { children: ReactNode }) {
  return <dl className="flex flex-wrap items-center gap-x-5 gap-y-1">{children}</dl>
}

/** 값이 `null`이면 항목을 통째로 뺀다. */
export function Fact({ label, children }: { label: string; children: ReactNode }) {
  if (children === null) return null
  return (
    <div className="flex items-center gap-1.5">
      <dt className="shrink-0 text-ink-2">{label}</dt>
      <dd className="tabular-nums">{children}</dd>
    </div>
  )
}

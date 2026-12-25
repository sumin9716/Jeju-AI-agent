import type { ReactNode } from 'react'

/** 툴팁의 모양. 값이 먼저, 무엇인지는 그 아래. */
export function TooltipBox({ value, label }: { value: ReactNode; label: string }) {
  return (
    <div className="rounded-md border border-control bg-raised px-3 py-1.5">
      <div className="font-bold tabular-nums">{value}</div>
      <div className="text-caption text-ink-2 tabular-nums">{label}</div>
    </div>
  )
}

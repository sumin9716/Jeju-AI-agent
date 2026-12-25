import type { ReactNode } from 'react'

export interface KeyValueItem {
  label: ReactNode
  value: ReactNode
}

export interface KeyValueListProps {
  items: readonly KeyValueItem[]
  columns?: 1 | 2 | 3
}

const GRID = { 1: 'grid-cols-1', 2: 'sm:grid-cols-2', 3: 'sm:grid-cols-2 lg:grid-cols-3' } as const

/** 이름과 값의 목록. */
export function KeyValueList({ items, columns = 1 }: KeyValueListProps) {
  return (
    // 마지막 줄의 밑줄만 잘라 낸다(열이 여럿이면 어느 칸이 마지막 줄인지 CSS로 고를 수 없다).
    <dl className={`grid grid-cols-1 gap-x-8 text-table [clip-path:inset(-1rem_-1rem_1px)] ${GRID[columns]}`}>
      {items.map((item, i) => (
        <div key={i} className="grid grid-cols-[minmax(6rem,2fr)_3fr] gap-x-3 border-b border-hairline py-1.5">
          <dt className="text-ink-2">{item.label}</dt>
          <dd className="min-w-0">{item.value}</dd>
        </div>
      ))}
    </dl>
  )
}

import { type KeyboardEvent, useRef } from 'react'
import { cx } from './cx.ts'

export interface TabItem {
  id: string
  label: string
  /** 0이면 보이지 않는다. */
  badge?: number
}

export interface TabsProps {
  tabs: readonly TabItem[]
  active: string
  onChange: (id: string) => void
}

/** 좌우 화살표와 Home·End가 옮길 자리. 그 밖의 키는 null. */
function targetIndex(key: string, from: number, count: number): number | null {
  if (key === 'ArrowRight') return (from + 1) % count
  if (key === 'ArrowLeft') return (from - 1 + count) % count
  if (key === 'Home') return 0
  if (key === 'End') return count - 1
  return null
}

export function Tabs({ tabs, active, onChange }: TabsProps) {
  const listRef = useRef<HTMLDivElement>(null)
  // 주소에 모르는 탭이 적혀 있어도 Tab 키로 닿을 자리는 남긴다.
  const focusable = tabs.some((t) => t.id === active) ? active : tabs[0]?.id

  const onKeyDown = (event: KeyboardEvent, index: number) => {
    const to = targetIndex(event.key, index, tabs.length)
    const next = to === null ? undefined : tabs[to]
    if (to === null || next === undefined) return
    event.preventDefault()
    listRef.current?.querySelectorAll<HTMLElement>('[role="tab"]')[to]?.focus()
    onChange(next.id)
  }

  return (
    <div ref={listRef} role="tablist" className="mb-4 flex overflow-x-auto border-b border-hairline">
      {tabs.map((tab, i) => {
        const selected = tab.id === active
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={selected}
            tabIndex={tab.id === focusable ? 0 : -1}
            data-testid={`tab-${tab.id}`}
            className={cx(
              '-mb-px inline-flex min-h-10 cursor-pointer items-center gap-2 border-b-2 px-3 whitespace-nowrap focus-visible:-outline-offset-2',
              selected ? 'border-ink font-bold' : 'border-transparent text-ink-2 hover:text-ink',
            )}
            onClick={() => onChange(tab.id)}
            onKeyDown={(event) => onKeyDown(event, i)}
          >
            {tab.label}
            {tab.badge !== undefined && tab.badge > 0 && (
              <span className="chip tabular-nums">{tab.badge}</span>
            )}
          </button>
        )
      })}
    </div>
  )
}

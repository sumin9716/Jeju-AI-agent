import { type MouseEvent, type ReactNode, useState } from 'react'
import type { Tone } from '../../lib/toast.ts'
import { cx } from './cx.ts'
import { EmptyState } from './EmptyState.tsx'
import { Icon } from './Icon.tsx'

export interface Column<Row> {
  id: string
  header: ReactNode
  cell: (row: Row) => ReactNode
  /** 숫자 칸은 `right`(tabular-nums). */
  align?: 'left' | 'right'
  /** 있으면 머리글을 눌러 정렬할 수 있다. `null`은 방향과 무관하게 맨 뒤다. */
  sortValue?: (row: Row) => number | string | null
  /** CSS 너비(예: `'8rem'`). */
  width?: number | string
}

export interface DataTableProps<Row> {
  caption: string
  columns: readonly Column<Row>[]
  rows: readonly Row[]
  rowKey: (row: Row) => string | number
  /** 행을 눌렀을 때. 키보드로도 닿도록 첫 칸이 링크가 되므로 그 칸에 다른 링크를 넣지 않는다. */
  onRowClick?: (row: Row) => void
  rowTone?: (row: Row) => Tone | undefined
  empty?: ReactNode
  /** 넘으면 표 안에서 스크롤하고 머리글을 위에 붙박는다. */
  maxHeight?: number
  testId?: string
}

interface Sort {
  id: string
  dir: 'ascending' | 'descending'
}

const collator = new Intl.Collator('ko', { numeric: true })

/** 눌렀을 때 제 할 일이 있는 것들. `summary`는 접힌 JSON을 편다. */
const OWN_CLICK = 'a, button, input, select, textarea, label, summary'

function compare(a: number | string, b: number | string): number {
  return typeof a === 'number' && typeof b === 'number' ? a - b : collator.compare(String(a), String(b))
}

function sortRows<Row>(rows: readonly Row[], sort: Sort, valueOf: (row: Row) => number | string | null): Row[] {
  const sign = sort.dir === 'ascending' ? 1 : -1
  return rows.toSorted((ra, rb) => {
    const a = valueOf(ra)
    const b = valueOf(rb)
    if (a === null || b === null) return Number(a === null) - Number(b === null)
    return sign * compare(a, b)
  })
}

/** 한 번 누르면 오름차순, 두 번이면 내림차순, 세 번이면 받은 순서로 돌아간다. */
function nextSort(current: Sort | null, id: string): Sort | null {
  if (current?.id !== id) return { id, dir: 'ascending' }
  return current.dir === 'ascending' ? { id, dir: 'descending' } : null
}

/** 받은 행만 정렬해 보여 주는 표. 서버가 쪽을 나누므로 전체 정렬이나 가상 스크롤은 없다. */
export function DataTable<Row>({
  caption,
  columns,
  rows,
  rowKey,
  onRowClick,
  rowTone,
  empty,
  maxHeight,
  testId,
}: DataTableProps<Row>) {
  const [sort, setSort] = useState<Sort | null>(null)
  const sortValue = columns.find((c) => c.id === sort?.id)?.sortValue
  const shown = sort !== null && sortValue !== undefined ? sortRows(rows, sort, sortValue) : rows

  const clickRow = (event: MouseEvent, row: Row) => {
    // 행 안의 버튼과 링크는 제 일만 한다.
    if (event.target instanceof Element && event.target.closest(OWN_CLICK) !== null) return
    // 복사하려고 행의 글자를 끌어 고른 것도 클릭으로 끝난다.
    const selection = getSelection()
    if (selection !== null && !selection.isCollapsed && event.currentTarget.contains(selection.anchorNode)) return
    onRowClick?.(row)
  }

  return (
    <div data-testid={testId}>
      {/* 본문의 '아무 데서나 줄바꿈'을 물려받으면 좁은 칸에서 종목 코드와 시각이 토막 난다. 좁으면 옆으로 민다.
          `relative`는 숨긴 글자(`sr-only`는 절대 위치다)를 이 안에 가둔다. 없으면 문서가 늘어나 긴급 정지가 밀려 나간다. */}
      <div
        className={cx('relative overflow-x-auto wrap-break-word', maxHeight !== undefined && 'border-b border-hairline')}
        style={{ maxHeight }}
      >
        <table className="w-full border-collapse text-table">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="text-left text-ink-2">
              {columns.map((column) => {
                const dir = sort?.id === column.id ? sort.dir : 'none'
                const right = column.align === 'right'
                return (
                  <th
                    key={column.id}
                    scope="col"
                    aria-sort={column.sortValue === undefined ? undefined : dir}
                    // 밑줄이 테두리면 머리글을 붙박았을 때 행과 함께 밀려 올라간다.
                    className={cx(
                      'px-2 py-1.5 font-normal whitespace-nowrap shadow-[inset_0_-1px_0_var(--color-axis)]',
                      right && 'text-right',
                      maxHeight !== undefined && 'sticky top-0 bg-surface',
                    )}
                    style={{ width: column.width }}
                  >
                    {column.sortValue === undefined ? (
                      column.header
                    ) : (
                      <button
                        type="button"
                        className={cx(
                          'inline-flex min-h-7 cursor-pointer items-center gap-1 hover:text-ink',
                          right && 'flex-row-reverse',
                          dir !== 'none' && 'text-ink',
                        )}
                        onClick={() => setSort((current) => nextSort(current, column.id))}
                      >
                        {column.header}
                        <span
                          className={cx(
                            'inline-flex text-[0.8em]',
                            dir === 'none' && 'opacity-40',
                            dir === 'ascending' && 'rotate-180',
                          )}
                        >
                          <Icon name="chevron-down" />
                        </span>
                      </button>
                    )}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => {
              const tone = rowTone?.(row)
              return (
                <tr
                  key={rowKey(row)}
                  className={cx(
                    'border-b border-hairline last:border-b-0',
                    tone !== undefined && `tone-${tone}`,
                    onRowClick !== undefined && 'cursor-pointer',
                    onRowClick !== undefined && tone === undefined && 'hover:bg-raised',
                  )}
                  onClick={onRowClick === undefined ? undefined : (event) => clickRow(event, row)}
                >
                  {columns.map((column, i) => {
                    const content = column.cell(row)
                    return (
                      <td
                        key={column.id}
                        className={cx('px-2 py-2', column.align === 'right' && 'num')}
                      >
                        {i === 0 && onRowClick !== undefined ? (
                          <button
                            type="button"
                            role="link"
                            className="-my-1 cursor-pointer py-1 text-left underline decoration-axis underline-offset-4 hover:decoration-ink"
                            onClick={() => onRowClick(row)}
                          >
                            {content}
                          </button>
                        ) : (
                          content
                        )}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {/* 표 안에 두면 넓은 표가 좁은 화면에서 스크롤될 때 글자가 화면 밖에 놓인다. */}
      {shown.length === 0 && (empty ?? <EmptyState title="표시할 항목이 없습니다" />)}
    </div>
  )
}

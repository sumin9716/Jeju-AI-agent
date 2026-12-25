/** 네 탭이 함께 쓰는 조각. */
import { type KeyboardEvent, memo, type MouseEvent, type ReactNode, useCallback, useId, useState } from 'react'
import { type Column, Icon, Pager, TextField } from '../../components/ui/index.ts'
import { useServerClock } from '../../lib/clock.ts'
import { DASH } from '../../lib/format.ts'
import type { CursorStack } from '../../lib/pager.ts'
import { fmtDateTime, type IsoInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'

/**
 * 표 한 칸에 들어가는 시각. 연도는 줄이고 전체는 올려놓으면 보인다. 좁은 화면에서는 날짜와 시각이 두 줄로 서서
 * 옆 칸에 자리를 내준다.
 */
export function When({ at }: { at: IsoInstant | null }) {
  if (at === null) return <span className="text-ink-2">{DASH}</span>
  const full = fmtDateTime(at)
  const [date, time] = full.slice('YYYY-'.length).split(' ')
  return (
    <time dateTime={at} title={full} className="tabular-nums sm:whitespace-nowrap">
      <span className="whitespace-nowrap">{date}</span> <span className="whitespace-nowrap">{time}</span>
    </time>
  )
}

/**
 * 벽시계로 적힌 시각 옆에 붙는 표시. 배속이나 가상 시계로 돌 때만 보인다. 그때는 위의 서버 시계와 날짜부터 다르다.
 */
export function RealClock() {
  const { clockKind } = useServerClock()
  if (clockKind === null || clockKind === 'system') return null
  return <span className="block text-caption text-ink-2 sm:inline">실제 시계</span>
}

/** 서버의 식별자나 코드. 받은 글자를 그대로 보인다. */
export function Code({ children }: { children: string | null }) {
  if (children === null) return <span className="text-ink-2">{DASH}</span>
  return <code className="font-mono text-caption">{children}</code>
}

export interface DraftFieldProps {
  label: string
  /** 지금 적용된 값. 없으면 빈 글자. */
  value: string
  /** 지우면 null. */
  onCommit: (value: string | null) => void
  /** 적용할 값으로 바꾼다. 쓸 수 없는 글자면 null. */
  parse?: (text: string) => string | null
  /** `parse`가 거절했을 때의 안내. */
  problem?: string
  placeholder?: string
  /** 칸의 너비(글자 수). */
  size?: number
}

/** 글자마다 조회하지 않는 필터 칸. 엔터를 치거나 칸을 떠날 때 적용한다. */
export function DraftField({ label, value, onCommit, parse, problem, placeholder, size = 14 }: DraftFieldProps) {
  const [draft, setDraft] = useState({ from: value, text: value, refused: false })
  // 필터 초기화나 뒤로 가기처럼 밖에서 바뀐 값은 치던 글자보다 우선한다.
  if (draft.from !== value) setDraft({ from: value, text: value, refused: false })

  const commit = () => {
    const text = draft.text.trim()
    const next = text === '' || parse === undefined ? text : parse(text)
    if (next === null) setDraft({ ...draft, refused: true })
    else if (next === value) setDraft({ from: value, text: value, refused: false })
    else onCommit(next === '' ? null : next)
  }
  return (
    <TextField
      label={label}
      value={draft.text}
      onChange={(text) => setDraft({ ...draft, text, refused: false })}
      onBlur={commit}
      onKeyDown={(event: KeyboardEvent) => {
        // 한글 조합을 끝내는 엔터는 입력기의 것이다.
        if (event.key === 'Enter' && !event.nativeEvent.isComposing) commit()
      }}
      error={draft.refused ? problem : undefined}
      placeholder={placeholder}
      autoComplete="off"
      spellCheck={false}
      size={size}
    />
  )
}

/** 목록의 쪽 넘기기. 한 쪽뿐이면 그리지 않는다. 조회 상태 밖에 두어, 다음 쪽을 읽다 실패해도 돌아올 수 있다. */
export function ListPager({
  pager,
  query,
}: {
  pager: CursorStack
  query: { data?: { next_cursor: string | null }; isPlaceholderData: boolean }
}) {
  // 앞 쪽을 흐리게 남겨 둔 동안에는 그 쪽의 커서를 또 쓰지 않는다.
  const next = query.isPlaceholderData ? null : (query.data?.next_cursor ?? null)
  if (pager.page === 1 && next === null) return null
  return (
    <Pager
      page={pager.page}
      hasPrev={pager.page > 1}
      hasNext={next !== null}
      onFirst={pager.first}
      onPrev={pager.prev}
      onNext={() => {
        if (next !== null) pager.next(next)
      }}
    />
  )
}

/** 행마다 부르는 함수들은 모듈에 둔 것을 넘긴다. 렌더마다 새로 만들면 바뀌지 않은 행까지 다시 그린다. */
interface RowProps<Row> {
  columns: readonly Column<Row>[]
  /** 펼침 단추가 어느 행의 것인지 말할 이름. */
  rowName: (row: Row) => string
  detail: (row: Row) => ReactNode
  rowTone?: (row: Row) => Tone | undefined
  rowTestId?: string
}

export interface ExpandableTableProps<Row> extends RowProps<Row> {
  caption: string
  rows: readonly Row[]
  rowKey: (row: Row) => string | number
}

/** 행을 펼쳐 원본을 볼 수 있는 기록표. 키트의 표에는 펼침이 없어 같은 모양으로 여기에 둔다. */
export function ExpandableTable<Row>({ caption, rows, rowKey, ...rowProps }: ExpandableTableProps<Row>) {
  const [opened, setOpened] = useState<ReadonlySet<string | number>>(new Set())
  const toggle = useCallback((key: string | number) => {
    setOpened((prev) => {
      const next = new Set(prev)
      if (!next.delete(key)) next.add(key)
      return next
    })
  }, [])
  return (
    // `relative`는 절대 위치인 숨긴 글자를 이 안에 가둔다. 없으면 문서가 늘어나 긴급 정지가 화면 밖으로 밀린다.
    <div className="@container relative overflow-x-auto wrap-break-word">
      <table className="w-full border-collapse text-table">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-axis text-left text-ink-2">
            <th scope="col" className="w-0">
              <span className="sr-only">펼치기</span>
            </th>
            {rowProps.columns.map((column) => (
              <th
                key={column.id}
                scope="col"
                className={`px-2 py-1.5 font-normal whitespace-nowrap ${column.align === 'right' ? 'text-right' : ''}`}
                style={{ width: column.width }}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const key = rowKey(row)
            return <ExpandableRow key={key} id={key} row={row} open={opened.has(key)} onToggle={toggle} {...rowProps} />
          })}
        </tbody>
      </table>
    </div>
  )
}

interface ExpandableRowProps<Row> extends RowProps<Row> {
  id: string | number
  row: Row
  open: boolean
  onToggle: (key: string | number) => void
}

function ExpandableRowView<Row>({
  id,
  row,
  open,
  onToggle,
  columns,
  rowName,
  detail,
  rowTone,
  rowTestId,
}: ExpandableRowProps<Row>) {
  const detailId = useId()
  const tone = rowTone?.(row)

  const clickRow = (event: MouseEvent) => {
    // 행 안의 링크와 단추는 제 일만 하고, 글자를 끌어 고른 것은 누른 것이 아니다.
    if (event.target instanceof Element && event.target.closest('a, button') !== null) return
    if (window.getSelection()?.type === 'Range') return
    onToggle(id)
  }

  return (
    <>
      <tr
        data-testid={rowTestId}
        className={`cursor-pointer border-b border-hairline ${tone === undefined ? 'hover:bg-raised' : `tone-${tone}`}`}
        onClick={clickRow}
      >
        <td className="py-1 pl-1 align-top">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? detailId : undefined}
            aria-label={`${rowName(row)} 자세히`}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded text-ink-2 hover:text-ink"
            onClick={() => onToggle(id)}
          >
            <Icon name={open ? 'chevron-down' : 'chevron-right'} />
          </button>
        </td>
        {columns.map((column) => (
          <td key={column.id} className={`px-2 py-2 align-top ${column.align === 'right' ? 'num' : ''}`}>
            {column.cell(row)}
          </td>
        ))}
      </tr>
      {open && (
        <tr id={detailId} className="border-b border-hairline">
          <td colSpan={columns.length + 1} className="p-0">
            {/* 표가 옆으로 밀려도 펼친 내용은 보이는 너비 안에 머문다. */}
            <div className="sticky left-0 w-[100cqw] px-2 pt-1 pb-3">{detail(row)}</div>
          </td>
        </tr>
      )}
    </>
  )
}

/** 실시간으로 앞에 행이 붙을 때 이미 있는 수백 행을 다시 그리지 않는다. */
const ExpandableRow = memo(ExpandableRowView) as typeof ExpandableRowView

/** 이 화면의 표들이 함께 쓰는 작은 조각. */
import { type KeyboardEvent, type ReactNode, useState } from 'react'
import { Pager, TextField } from '../../components/ui/index.ts'
import { useServerClock } from '../../lib/clock.ts'
import { DASH } from '../../lib/format.ts'
import type { CursorStack } from '../../lib/pager.ts'
import { fmtDateTime, type IsoInstant } from '../../lib/time.ts'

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

/** 설정이나 스위치 하나의 이름, 타입, 설명. 타입을 따로 칸으로 빼면 좁은 화면에서 값이 밀려난다. */
export function NameCell({
  item,
  children,
}: {
  item: { name: string; type_text: string; description_ko: string }
  children?: ReactNode
}) {
  return (
    <span className="grid min-w-52">
      <span>
        <Code>{item.name}</Code> <code className="font-mono text-caption text-ink-2">{item.type_text}</code>
      </span>
      <span className="text-ink-2">{item.description_ko}</span>
      {children}
    </span>
  )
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

/**
 * 목록의 쪽 넘기기. 한 쪽뿐이면 그리지 않는다. 조회 상태 밖에 두어, 다음 쪽을 읽다 실패해도 돌아올 수 있다.
 */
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

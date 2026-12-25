/** 개요의 카드들이 함께 쓰는 작은 조각. */
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Icon } from '../../components/ui/index.ts'
import { fmtDateTime, fmtTimeShort, type IsoDate, type IsoInstant, kstDateOf, parseInstant } from '../../lib/time.ts'

/** 최근 목록은 지난 날로 이어질 수 있다. 오늘 일이 아니면 시각 아래에 날짜를 작게 붙인다. */
export function When({ at, today }: { at: IsoInstant; today: IsoDate | null }) {
  const date = kstDateOf(parseInstant(at))
  return (
    <time dateTime={at} className="whitespace-nowrap tabular-nums">
      {fmtTimeShort(at)}
      {date !== today && <span className="block text-caption text-ink-2">{date.slice(5)}</span>}
    </time>
  )
}

/** 한 줄에 적는 시각. 오늘 것이 아니면 날짜를 앞세운다. 시각만 보면 어제의 값이 방금 것으로 읽힌다. */
export function Stamp({ at, today }: { at: IsoInstant; today: IsoDate }) {
  const past = kstDateOf(parseInstant(at)) !== today
  return (
    <time dateTime={at} className="whitespace-nowrap tabular-nums">
      {past ? fmtDateTime(at).slice(5, 16) : fmtTimeShort(at)}
    </time>
  )
}

/** 카드 머리의 링크. 카드에는 최근 몇 건만 있고 전부는 그 화면에 있다. */
export function MoreLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="inline-flex min-h-8 items-center gap-1 text-table text-ink-2 hover:text-ink">
      {children}
      <Icon name="chevron-right" />
    </Link>
  )
}

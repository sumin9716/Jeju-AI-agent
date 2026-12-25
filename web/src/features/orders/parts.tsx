/** 세 목록과 상세가 함께 쓰는 작은 조각. */
import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import { StatusBadge } from '../../components/ui/index.ts'
import { DASH } from '../../lib/format.ts'
import { SIDE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDateTime, fmtTime, type IsoInstant } from '../../lib/time.ts'

/** 시각을 앞세우고 날짜는 아래에 작게 둔다(행 링크의 밑줄은 시각에만 그린다). `note`는 날짜 뒤에 붙는다. */
export function Moment({ at, note }: { at: IsoInstant; note?: string }) {
  const [date, time] = fmtDateTime(at).split(' ')
  return (
    <time dateTime={at} className="whitespace-nowrap tabular-nums">
      {time}
      <br />
      <span className="inline-block text-caption text-ink-2">
        {date}
        {note !== undefined && ` · ${note}`}
      </span>
    </time>
  )
}

/** 글 속의 시각. 없으면 `—`다. `short`면 시각만 적고 날짜는 풍선 도움말에 둔다. */
export function Instant({ at, short = false }: { at: IsoInstant | null; short?: boolean }) {
  if (at === null) return DASH
  const full = fmtDateTime(at)
  return (
    <time dateTime={at} title={short ? full : undefined}>
      {short ? fmtTime(at) : full}
    </time>
  )
}

/** 매수는 상승색, 매도는 하락색(국내 관례). 뜻은 글자가 먼저 전한다. */
export function SideText({ side }: { side: Schemas['Side'] }) {
  return <span className={`${side === 'BUY' ? 'dir-up' : 'dir-down'} whitespace-nowrap`}>{SIDE_LABEL[side]}</span>
}

export function NeedsOperator() {
  return <StatusBadge tone="serious" label="조치 필요" />
}

const LINK = 'underline decoration-axis underline-offset-4 hover:decoration-ink'

/** 글 속의 링크. */
export function TextLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className={LINK}>
      {children}
    </Link>
  )
}

/** 보던 화면과 필터는 그대로 두고 주문 창만 연다. 뒤로 가기에 쌓이지 않는다. */
export function OrderLink({ id, children }: { id: number; children: ReactNode }) {
  const [params] = useSearchParams()
  const next = new URLSearchParams(params)
  next.set('order', String(id))
  return (
    <Link to={{ search: next.toString() }} replace className={`${LINK} inline-block py-1`}>
      {children}
    </Link>
  )
}

/** 브로커가 확정하기 전의 값에 붙는 표시. */
export function Estimated() {
  return <span className="ml-1 text-caption text-ink-2">추정</span>
}

/** 수수료·세금. 요율을 몰라 아직 기장하지 못한 0은 0원이 아니라 모르는 값이다. */
export function Charge({ value, source }: { value: string; source: Schemas['FeeTaxSource'] }) {
  if (source === 'missing') return DASH
  return (
    <>
      {value}
      {source === 'estimated' && <Estimated />}
    </>
  )
}

import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  EnumChip,
  JsonView,
  type KeyValueItem,
  KeyValueList,
  QueryBoundary,
  StatusBadge,
} from '../../components/ui/index.ts'
import { useServerNow } from '../../lib/clock.ts'
import { DASH, fmtInt } from '../../lib/format.ts'
import { DAY_KIND_LABEL, SESSION_PHASE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtTime, fmtTimeShort, type IsoInstant, parseInstant } from '../../lib/time.ts'

type Session = Schemas['MarketSessionOut']

function Cell({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div>
      <div className="flex min-h-6 items-center gap-1.5 text-table text-ink-2">{label}</div>
      <div className="text-title font-bold tabular-nums sm:text-stat">{children}</div>
    </div>
  )
}

/**
 * 하루의 네 고비. 다음에 올 것을 표시해 지금 무엇을 할 수 있는지 바로 알게 한다.
 * 틱이 없거나 스트림이 끊겨 멈췄어도 조회는 계속되므로, 응답을 만든 시각(`askedAt`)과 견줘 더 나중을 지금으로 본다.
 */
function Milestones({ session, askedAt }: { session: Schemas['SessionInstantsOut']; askedAt: IsoInstant }) {
  const now = Math.max(useServerNow() ?? 0, parseInstant(askedAt))
  const items = [
    { label: '개장', at: session.open },
    { label: '신규 진입 마감', at: session.entry_cutoff },
    { label: '마지막 주문', at: session.last_order_at },
    { label: '장 마감', at: session.close },
  ]
  const next = items.find(({ at }) => parseInstant(at) > now)
  return items.map((item) => (
    <Cell
      key={item.label}
      label={
        <>
          {item.label}
          {item === next && <span className="chip tone-info">다음</span>}
        </>
      }
    >
      <time dateTime={item.at}>{fmtTimeShort(item.at)}</time>
    </Cell>
  ))
}

/** 장이 서지 않는 날이거나, 캘린더에 오늘이 없어 알 수 없다. */
function NoSession({ day, next }: { day: Schemas['MarketDayOut'] | null; next: string | null }) {
  return (
    <p className="col-span-2 self-end text-ink-2 sm:col-span-4">
      {day === null ? (
        <>
          캘린더에 오늘이 없어 장이 서는 날인지 알 수 없습니다.{' '}
          <Link to="/system?tab=calendar" className="underline decoration-axis underline-offset-4 hover:decoration-ink">
            캘린더 보기
          </Link>
        </>
      ) : (
        <>
          오늘은 장이 열리지 않습니다.
          {next !== null && (
            <>
              {' '}
              다음 거래일은 <span className="whitespace-nowrap tabular-nums">{fmtDate(next)}입니다.</span>
            </>
          )}
        </>
      )}
    </p>
  )
}

/**
 * 개장 확인은 계약에 모양이 없는 JSON이다. 아는 모양이면 읽고 아니면 받은 대로 보인다.
 * 값은 다음 개장까지 남으므로 오늘의 것인지 함께 본다.
 */
function OpenConfirmed({ value, tradeDate }: { value: Schemas['JsonPlain']; tradeDate: string }) {
  if (value === null) return '미확인'
  const { trade_date: date, at }: { trade_date?: unknown; at?: unknown } = Array.isArray(value) ? {} : Object(value)
  if (typeof date !== 'string' || typeof at !== 'string') return <JsonView value={value} collapsed />
  if (date !== tradeDate) return '미확인'
  return (
    <span className="inline-flex flex-wrap items-center gap-x-2">
      <StatusBadge tone="good" label="확인됨" />
      <time dateTime={at}>{fmtTime(at)}</time>
    </span>
  )
}

/** 확정된 휴장 일정이 언제까지 있는지. 음수면 올해의 일정이 아직 예상치다. */
function coverage(days: number | null): string {
  if (days === null) return DASH
  return days < 0 ? '확정 일정 없음(예상 일정 사용 중)' : `${fmtInt(days)}일`
}

const factsOf = (s: Session): KeyValueItem[] => [
  { label: '거래일', value: fmtDate(s.trade_date) },
  {
    label: '거래일 종류',
    value: (
      <>
        <EnumChip value={s.day?.kind ?? null} labels={DAY_KIND_LABEL} />
        {s.day !== null && s.day.note !== null && <span className="ml-2 text-ink-2">{s.day.note}</span>}
      </>
    ),
  },
  {
    label: '개장 확인',
    value: s.day?.is_open === false ? DASH : <OpenConfirmed value={s.open_confirmed} tradeDate={s.trade_date} />,
  },
  { label: '이전 거래일', value: fmtDate(s.prev_open_day) },
  { label: '다음 거래일', value: fmtDate(s.next_open_day) },
  { label: '캘린더 잔여', value: coverage(s.coverage_days_left) },
]

/** 오늘의 장: 지금 단계, 하루의 고비, 앞뒤 거래일. */
export function SessionCard() {
  const query = useQuery(q.market.session())
  return (
    <Card title="장 일정">
      <QueryBoundary query={query}>
        {(data) => (
          <div className="grid gap-4">
            <div className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-5">
              <div className="col-span-2 sm:col-span-1">
                <Cell label="장 단계">{data.phase === null ? '캘린더 없음' : SESSION_PHASE_LABEL[data.phase]}</Cell>
              </div>
              {data.session === null ? (
                <NoSession day={data.day} next={data.next_open_day} />
              ) : (
                <Milestones session={data.session} askedAt={data.now} />
              )}
            </div>
            <div className="tabular-nums">
              <KeyValueList items={factsOf(data)} columns={3} />
            </div>
          </div>
        )}
      </QueryBoundary>
    </Card>
  )
}

/** 목록과 상세가 함께 쓰는 작은 조각. */
import type { ReactNode } from 'react'
import { Icon, type IconName, SignedNumber } from '../../components/ui/index.ts'
import { useServerClock } from '../../lib/clock.ts'
import { DASH } from '../../lib/format.ts'
import { SIDE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDateTime, type IsoInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'

type Position = Schemas['PositionOut']

/** 시각을 앞세우고 날짜는 아래에 작게 둔다(행 링크의 밑줄은 시각에만 그린다). */
export function Moment({ at }: { at: IsoInstant }) {
  const [date, time] = fmtDateTime(at).split(' ')
  return (
    <time dateTime={at} className="whitespace-nowrap tabular-nums">
      {time}
      <br />
      <span className="inline-block text-caption text-ink-2">{date}</span>
    </time>
  )
}

/** 글 속의 시각. 없으면 `—`다. */
export function Instant({ at }: { at: IsoInstant | null }) {
  return at === null ? DASH : <time dateTime={at}>{fmtDateTime(at)}</time>
}

/** 매수는 상승색, 매도는 하락색(국내 관례). 뜻은 글자가 먼저 전한다. */
export function SideText({ side }: { side: Schemas['Side'] }) {
  return <span className={`${side === 'BUY' ? 'dir-up' : 'dir-down'} whitespace-nowrap`}>{SIDE_LABEL[side]}</span>
}

/** 표 안의 꼬리표. 상태색을 쓰면 아이콘을 함께 준다. */
export function Tag({
  tone = 'neutral',
  icon,
  title,
  children,
}: {
  tone?: Tone
  icon?: IconName
  title?: string
  children: ReactNode
}) {
  return (
    <span className={`chip tone-${tone}`} title={title}>
      {icon !== undefined && (
        <span className="inline-flex text-(--tone-ink)">
          <Icon name={icon} />
        </span>
      )}
      {children}
    </span>
  )
}

/**
 * 오래된 시세에서 나온 값은 지우지 않고 흐리게 둔다. 투명하게 만들면 상승·하락색의 대비가 3 남짓으로
 * 떨어져 읽기 어려우므로 글자색과 채도만 낮춘다.
 */
export function Dimmed({ when, children }: { when: boolean; children: ReactNode }) {
  return <span className={when ? 'text-ink-2 saturate-50' : undefined}>{children}</span>
}

/**
 * 당일 실현 손익. 원장의 값은 마지막으로 판 거래일의 것이다. 그날이 오늘이 아니거나
 * 아직 서버 시계를 모르면 며칠의 값인지 함께 적는다.
 */
export function RealizedToday({ position }: { position: Position }) {
  const { tradeDate } = useServerClock()
  const date = position.realized_trade_date
  return (
    <>
      <SignedNumber value={position.realized_pnl_today_krw} kind="krw" />
      {date !== null && date !== tradeDate && (
        <span className="block text-caption font-normal text-ink-2 tabular-nums">{date}</span>
      )}
    </>
  )
}

/** 이 화면의 표와 목록이 함께 쓰는 칸. */
import { DASH } from '../../lib/format.ts'
import { SIDE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDateTime, type IsoInstant } from '../../lib/time.ts'

const NONE = <span className="text-ink-2">{DASH}</span>

/** 날짜까지 적는 시각. 이 화면의 기록은 며칠에 걸친다. */
export function When({ at }: { at: IsoInstant | null }) {
  if (at === null) return NONE
  return (
    <time dateTime={at} className="whitespace-nowrap tabular-nums">
      {fmtDateTime(at)}
    </time>
  )
}

/** 매수는 상승색, 매도는 하락색(국내 관례). 뜻은 글자가 먼저 전한다. */
export function SideText({ side }: { side: Schemas['Side'] | undefined }) {
  if (side === undefined) return NONE
  return <span className={`${side === 'BUY' ? 'dir-up' : 'dir-down'} whitespace-nowrap`}>{SIDE_LABEL[side]}</span>
}

/** 사람이 적은 글. 좁은 화면의 표에서 한 줄에 한 낱말로 눌리지 않게 폭을 지킨다. */
export function Note({ text }: { text: string | null }) {
  return text === null ? NONE : <span className="block min-w-44">{text}</span>
}

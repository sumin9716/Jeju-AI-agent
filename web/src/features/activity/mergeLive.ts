/**
 * 서버에서 읽은 이벤트 목록에 스트림으로 받은 것을 덧붙인다. 전부 순수 함수다.
 * 목록은 언제나 최신이 앞이고, 이벤트의 `id`는 원장에 적힌 순서다.
 */
import type { ListFilter } from '../../api/keys.ts'
import type { Schemas } from '../../lib/schema.ts'

export type Event = Schemas['EventOut']
export type EventFilter = Pick<ListFilter<'/api/events'>, 'topics' | 'severity' | 'symbol' | 'trade_date'>

/** 낮은 것부터. */
export const SEVERITIES = [
  'debug',
  'info',
  'notice',
  'warning',
  'error',
  'critical',
] as const satisfies readonly Schemas['Severity'][]

/** 서버의 목록 조회와 같은 조건이다. `severity`는 최소 심각도. */
export function matchesFilter(event: Event, { topics, severity, symbol, trade_date: date }: EventFilter): boolean {
  return (
    (!topics?.length || topics.includes(event.topic)) &&
    (!severity || SEVERITIES.indexOf(event.severity) >= SEVERITIES.indexOf(severity)) &&
    (!symbol || event.symbol === symbol) &&
    (!date || event.trade_date === date)
  )
}

const newestOf = (rows: readonly Event[]) => rows[0]?.id ?? 0

/** 목록보다 새로운 것만 앞에 붙인다. 오래된 것은 이미 목록이나 다음 쪽에 있다. */
export function mergeLive(live: readonly Event[], list: readonly Event[], filter: EventFilter): readonly Event[] {
  const newest = newestOf(list)
  const fresh = live.filter((event) => event.id > newest && matchesFilter(event, filter))
  return fresh.length === 0 ? list : [...fresh, ...list]
}

/** 멈춰 둔 목록. */
export interface Pause {
  /** 어느 조건과 쪽의 목록인가. */
  view: string
  rows: readonly Event[]
  /** 멈춘 뒤에 온 이벤트의 수. */
  missed: number
  /** 이 번호까지 셌다. */
  newest: number
}

export function pauseAt(view: string, rows: readonly Event[]): Pause {
  return { view, rows, missed: 0, newest: newestOf(rows) }
}

/**
 * 멈춘 동안 온 이벤트를 이어서 센다. `rows`에 지금 있는 것만 세면, 목록은 한 쪽이고 버퍼에는 끝이 있어 다시 읽거나
 * 넘칠 때 수가 도로 줄거나 멈춘다.
 *
 * 조건이나 쪽이 바뀌었으면 보던 목록이 아니고, 번호가 뒤로 갔으면 원장이 바뀐 것이다. 둘 다 null이고 멈춤이 풀린다.
 */
export function countMissed(pause: Pause, view: string, rows: readonly Event[]): Pause | null {
  const newest = newestOf(rows)
  if (pause.view !== view || newest < pause.newest) return null
  if (newest === pause.newest) return pause
  const fresh = rows.filter((event) => event.id > pause.newest)
  return { ...pause, missed: pause.missed + fresh.length, newest }
}

export interface SubjectLink {
  to: string
  text: string
}

/** 주소의 한 칸에 넣는다. 실행과 의도의 번호에 들어 있는 `:`은 그대로 두어 읽히게 한다. */
const segment = (id: string) => encodeURIComponent(id).replaceAll('%3A', ':')

/**
 * 이벤트가 말하는 대상의 화면. payload에 적힌 id 가운데 앞의 것 하나로 건다. 없으면 null이고, 그때는 `subject`를
 * 글자 그대로 보인다. `subject`는 접두사가 없는 맨 id라 거기서는 무엇의 번호인지 알 수 없다.
 */
export function subjectLink({ payload }: Pick<Event, 'payload'>): SubjectLink | null {
  const { order_id: orderId, intent_id: intentId, run_id: runId } = payload
  if (typeof orderId === 'number') return { to: `/orders?order=${orderId}`, text: `주문 ${orderId}` }
  if (typeof intentId === 'string') return { to: `/orders/${segment(intentId)}`, text: `의도 ${intentId}` }
  if (typeof runId === 'string') return { to: `/decisions/${segment(runId)}`, text: `실행 ${runId}` }
  return null
}

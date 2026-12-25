import { useState } from 'react'
import {
  Banner,
  Button,
  Card,
  EnumChip,
  type KeyValueItem,
  KeyValueList,
  Timeline,
  type TimelineItem,
} from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtPct } from '../../lib/format.ts'
import { PLAN_EVENT_LABEL, PLAN_ORIGIN_LABEL, PLAN_STATE_LABEL, STOP_KIND_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, kstDateOf, parseInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'

type Position = Schemas['PositionOut']
type Plan = Schemas['PositionPlanOut']
type PlanEvent = Schemas['PlanEventOut']

/** 추적 손절은 하루에도 여러 번 움직인다. 처음에는 최근 것만 편다. */
const EVENTS_SHOWN = 6

// 사전(`lib/labels.ts`)에 톤 표가 없어 여기 둔다. 요청 W2-25-01.
const PLAN_STATE_TONE = {
  ACTIVE: 'good',
  EXITING: 'warning',
  CLOSED: 'neutral',
} satisfies Record<Schemas['PlanState'], Tone>

const PLAN_EVENT_TONE: Partial<Record<Schemas['PlanEventKind'], Tone>> = { trigger: 'warning', manual: 'info' }

function planItems(plan: Plan): KeyValueItem[] {
  return [
    {
      label: '손절가',
      value: (
        <>
          <strong>{fmtKRW(plan.stop_price)}</strong>{' '}
          <span className="text-ink-2">{STOP_KIND_LABEL[plan.stop_kind]}</span>
        </>
      ),
    },
    { label: '익절가', value: <strong>{fmtKRW(plan.tp_price)}</strong> },
    { label: '진입 뒤 고점', value: fmtKRW(plan.high_water) },
    { label: '시간 손절일', value: fmtDate(plan.time_stop_date) },
    { label: '왕복 비용 추정', value: fmtPct(plan.entry_cost_pct) },
    { label: '계획 출처', value: PLAN_ORIGIN_LABEL[plan.origin] },
  ]
}

function Reasoning({ label, text }: { label: string; text: string | null }) {
  return (
    <div className="mt-3">
      <h3 className="text-table text-ink-2">{label}</h3>
      <p>{text ?? DASH}</p>
    </div>
  )
}

const dayOf = (event: PlanEvent) => kstDateOf(parseInstant(event.at))

/** 바뀐 값만 적는다. 날짜는 날이 바뀐 자리에만 둔다(시각은 `Timeline`이 붙인다). */
function eventItem(event: PlanEvent, previous: PlanEvent | undefined): TimelineItem {
  const { stop_price_before: before, stop_price_after: after, tp_price_after: target } = event
  const newDay = previous === undefined || dayOf(previous) !== dayOf(event)
  const changed = after !== null || target !== null || event.note_ko !== null
  return {
    id: event.source_key,
    at: event.at,
    tone: PLAN_EVENT_TONE[event.kind],
    title: (
      <>
        {PLAN_EVENT_LABEL[event.kind]}
        {newDay && <span className="ml-2 text-caption font-normal text-ink-2 tabular-nums">{dayOf(event)}</span>}
      </>
    ),
    body: changed ? (
      <div className="grid gap-0.5 text-ink-2 tabular-nums">
        {after !== null && (
          <p>
            손절가 {before !== null && before !== after && `${fmtKRW(before)} → `}
            <span className="text-ink">{fmtKRW(after)}</span>
            {event.stop_kind !== null && ` (${STOP_KIND_LABEL[event.stop_kind]})`}
          </p>
        )}
        {target !== null && (
          <p>
            익절가 <span className="text-ink">{fmtKRW(target)}</span>
          </p>
        )}
        {event.note_ko !== null && <p>{event.note_ko}</p>}
      </div>
    ) : undefined,
  }
}

function History({ events }: { events: readonly PlanEvent[] }) {
  const [all, setAll] = useState(false)
  const hidden = events.length - EVENTS_SHOWN
  const shown = all ? events : events.slice(-EVENTS_SHOWN)
  return (
    <div className="mt-4 border-t border-hairline pt-3">
      <div className="mb-2 flex min-h-8 items-center justify-between gap-2">
        <h3 className="font-bold">계획 이력</h3>
        {hidden > 0 && (
          <Button variant="ghost" className="text-table" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? '최근 것만 보기' : `이전 ${hidden}건 더 보기`}
          </Button>
        )}
      </div>
      <Timeline items={shown.map((event, i) => eventItem(event, shown[i - 1]))} />
    </div>
  )
}

/** 포지션을 지키는 손절·익절 계획과 그 이력. */
export function PlanCard({ position, events }: { position: Position; events: readonly PlanEvent[] }) {
  const { plan, qty } = position
  // 상세는 닫힌 계획도 받는다. 수량이 남았는데 계획이 닫혀 있으면 값은 적혀 있어도 지켜보는 것이 없다.
  const unguarded = qty > 0 && (plan === null || plan.state === 'CLOSED')
  return (
    <Card
      title="보호 계획"
      actions={
        plan === null ? undefined : <EnumChip value={plan.state} labels={PLAN_STATE_LABEL} tones={PLAN_STATE_TONE} />
      }
    >
      {unguarded && (
        <Banner tone="serious" role="status" title="보호 계획 없음">
          손절·익절 감시가 걸려 있지 않습니다. 직접 지켜보거나 수동으로 청산하세요.
        </Banner>
      )}
      {plan !== null && (
        <>
          <div className="tabular-nums">
            <KeyValueList items={planItems(plan)} />
          </div>
          <Reasoning label="진입 논리" text={plan.thesis_ko} />
          <Reasoning label="무효 조건" text={plan.invalidation_ko} />
        </>
      )}
      {plan === null && qty === 0 && <p className="text-ink-2">청산이 끝난 종목이라 지켜볼 계획이 없습니다.</p>}
      {events.length > 0 && <History events={events} />}
    </Card>
  )
}

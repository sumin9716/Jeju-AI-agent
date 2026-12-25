import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { useSearchParams } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  type Column,
  DataTable,
  Drawer,
  EmptyState,
  EnumChip,
  Icon,
  type KeyValueItem,
  KeyValueList,
  QueryBoundary,
  TextBlock,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtPrice, fmtQty } from '../../lib/format.ts'
import {
  CANCEL_REASON_LABEL,
  DELIVERY_LABEL,
  INTENT_PURPOSE_LABEL,
  labelOf,
  ORDER_ACTION_STATE_LABEL,
  ORDER_ATTRIBUTION_LABEL,
  ORDER_REASON_LABEL,
  ORDER_STATE_LABEL,
  ORDER_STATE_TONE,
  ORDER_TYPE_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDuration } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { AMOUNT, KIND, PRICE, QTY, SOURCE } from './fillColumns.tsx'
import { withoutOrder } from './filters.ts'
import { OrderButtons, type OrderTask, OrderTaskDialog } from './OrderCommands.tsx'
import { Charge, Instant, Moment, NeedsOperator, OrderLink, SideText, TextLink } from './parts.tsx'
import { DELIVERY_TONE, ORDER_ACTION_STATE_TONE } from './terms.ts'

type Order = Schemas['OrderOut']
type Action = Schemas['OrderActionOut']
type Fill = Schemas['FillOut']
type Call = Schemas['BrokerCallOut']

const ACTION_COLUMNS: readonly Column<Action>[] = [
  { id: 'at', header: '시각', cell: (a) => <Moment at={a.created_at} /> },
  { id: 'attempt', header: '차수', align: 'right', cell: (a) => fmtInt(a.attempt) },
  {
    id: 'reason',
    header: '사유',
    cell: (a) => <span className="whitespace-nowrap">{CANCEL_REASON_LABEL[a.reason]}</span>,
  },
  {
    id: 'state',
    header: '상태',
    cell: (a) => <EnumChip value={a.state} labels={ORDER_ACTION_STATE_LABEL} tones={ORDER_ACTION_STATE_TONE} />,
  },
  { id: 'code', header: '결과 코드', cell: (a) => <Code>{a.result_code}</Code> },
]

const FILL_COLUMNS: readonly Column<Fill>[] = [
  { id: 'at', header: '체결 시각', cell: (f) => <Moment at={f.executed_at} /> },
  QTY,
  PRICE,
  AMOUNT,
  KIND,
  SOURCE,
]

/** 브로커가 준 코드와 번호. 뜻을 옮기지 않고 그대로 보인다. */
function Code({ children }: { children: string | null }) {
  return children === null ? DASH : <code className="font-mono">{children}</code>
}

function summaryItems(o: Order): KeyValueItem[] {
  const items: KeyValueItem[] = [
    { label: '종목', value: <TextLink to={`/market/${o.symbol}`}>{o.name ?? o.symbol}</TextLink> },
    { label: '매수·매도', value: <SideText side={o.side} /> },
    { label: '목적', value: INTENT_PURPOSE_LABEL[o.purpose] },
    { label: '유형', value: ORDER_TYPE_LABEL[o.order_type] },
    { label: '지정가', value: fmtKRW(o.limit_price) },
    { label: '수량', value: fmtQty(o.qty) },
    {
      label: '체결 / 미체결 / 취소',
      value: `${fmtInt(o.filled_qty)} / ${fmtInt(o.remaining_qty)} / ${fmtInt(o.canceled_qty)}`,
    },
    { label: '평균 체결가', value: fmtPrice(o.avg_fill_price) },
    { label: '체결 금액', value: fmtKRW(o.filled_amount_krw) },
    {
      label: '수수료 / 세금',
      value: (
        <Charge value={`${fmtKRW(o.fee_krw)} / ${fmtKRW(o.tax_krw)}`} source={o.fee_tax_source} />
      ),
    },
    { label: '사유', value: labelOf(ORDER_REASON_LABEL, o.state_reason) },
    { label: '브로커 주문번호', value: <Code>{o.broker_order_no}</Code> },
    { label: '귀속', value: o.attribution === null ? DASH : ORDER_ATTRIBUTION_LABEL[o.attribution] },
    { label: '만든 시각', value: <Instant at={o.created_at} /> },
    {
      label: '전송 / 접수',
      value: (
        <>
          <Instant at={o.sent_at} short /> / <Instant at={o.acked_at} short />
        </>
      ),
    },
    { label: '끝난 시각', value: <Instant at={o.closed_at} /> },
  ]
  if (o.reject_code !== null) items.push({ label: '거절 코드', value: <Code>{o.reject_code}</Code> })
  // 접수된 번호가 아니라 불확실한 응답에서 본 번호다. 해소할 때의 단서로만 쓴다.
  if (o.hint_order_no !== null) items.push({ label: '응답에서 본 번호', value: <Code>{o.hint_order_no}</Code> })
  if (o.replaces_order_id !== null) {
    items.push({
      label: '앞선 주문',
      value: <OrderLink id={o.replaces_order_id}>주문 {o.replaces_order_id}</OrderLink>,
    })
  }
  return items
}

/** `none`은 내용이 없을 때의 문구다. */
function Section({ title, none, children }: { title: string; none: string | false; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-1 font-bold">{title}</h3>
      {none === false ? children : <p className="text-table text-ink-2">{none}</p>}
    </section>
  )
}

/** 한 번의 호출. 본문은 길고 드물게 보므로 접어 둔다. */
function BrokerCall({ call: c }: { call: Call }) {
  return (
    <details className="group border-b border-hairline py-2 last:border-b-0">
      {/* 기본 세모는 줄이 접히는 좁은 화면에서 혼자 한 줄을 차지한다. */}
      <summary className="flex cursor-pointer list-none gap-2 text-table [&::-webkit-details-marker]:hidden">
        <span className="mt-1 inline-flex shrink-0 self-start text-ink-2 group-open:rotate-90">
          <Icon name="chevron-right" />
        </span>
        <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 tabular-nums">
          <Instant at={c.at} short />
          <code className="font-mono">{c.api_id}</code>
          <EnumChip value={c.delivery} labels={DELIVERY_LABEL} tones={DELIVERY_TONE} />
          <span>HTTP {c.http_status ?? DASH}</span>
          <span>
            코드 <Code>{c.broker_code}</Code>
          </span>
          <span className="text-ink-2">{fmtDuration(c.elapsed_ms)}</span>
        </span>
      </summary>
      <div className="mt-2 grid grid-cols-1 gap-2">
        {c.error_kind !== null && (
          <p className="text-table">
            오류 종류 <Code>{c.error_kind}</Code>
          </p>
        )}
        <h4 className="text-table text-ink-2">요청</h4>
        <TextBlock text={c.request_json} />
        <h4 className="text-table text-ink-2">응답</h4>
        <TextBlock text={c.response_text} />
      </div>
    </details>
  )
}

function Contents({ detail, onPick }: { detail: Schemas['OrderDetailOut']; onPick: (task: OrderTask) => void }) {
  const { order, actions, fills, broker_calls: calls } = detail
  const [params] = useSearchParams()
  return (
    <div className="grid grid-cols-1 gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <EnumChip value={order.state} labels={ORDER_STATE_LABEL} tones={ORDER_STATE_TONE} />
        {order.needs_operator && <NeedsOperator />}
        <TextLink to={`/orders/${order.intent_id}?${withoutOrder(params).toString()}`}>의도 보기</TextLink>
        <span className="ml-auto">
          <OrderButtons order={order} onPick={onPick} />
        </span>
      </div>
      <div className="tabular-nums">
        <KeyValueList items={summaryItems(order)} />
      </div>
      <Section title="체결" none={fills.length === 0 && '아직 체결된 수량이 없습니다'}>
        <DataTable caption="이 주문의 체결" columns={FILL_COLUMNS} rows={fills} rowKey={(f) => f.id} />
      </Section>
      <Section title="취소 시도" none={actions.length === 0 && '취소를 요청한 적이 없습니다'}>
        <DataTable caption="취소 시도" columns={ACTION_COLUMNS} rows={actions} rowKey={(a) => a.id} />
      </Section>
      <Section title="브로커 호출" none={calls.length === 0 && '이 주문으로 브로커를 부른 기록이 없습니다'}>
        {calls.map((c) => (
          <BrokerCall key={c.id} call={c} />
        ))}
      </Section>
    </div>
  )
}

function OrderDrawer({ orderId, onClose }: { orderId: number; onClose: () => void }) {
  const query = useQuery(q.orders.detail(orderId))
  const [task, setTask] = useState<OrderTask | null>(null)
  return (
    <>
      <Drawer open onClose={onClose} title={`주문 ${orderId}`}>
        <QueryBoundary
          query={query}
          missing={<EmptyState title="찾을 수 없습니다" hint="이 번호의 주문이 원장에 없습니다." />}
        >
          {(detail) => <Contents detail={detail} onPick={setTask} />}
        </QueryBoundary>
      </Drawer>
      <OrderTaskDialog task={task} onClose={() => setTask(null)} />
    </>
  )
}

/** 주소에 `?order=<번호>`가 있으면 그 주문의 상세를 오른쪽 창으로 연다. */
export function OrderPanel() {
  const [raw, setRaw] = useQueryParam('order', '')
  if (!/^[1-9]\d{0,15}$/.test(raw)) return null
  return <OrderDrawer key={raw} orderId={Number(raw)} onClose={() => setRaw(null)} />
}

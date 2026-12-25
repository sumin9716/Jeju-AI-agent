import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  EmptyState,
  type KeyValueItem,
  KeyValueList,
  PageHeader,
  QueryBoundary,
  StatTile,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtPct, fmtQty } from '../../lib/format.ts'
import {
  CONVICTION_LABEL,
  INTENT_PURPOSE_LABEL,
  INTENT_RESULT_LABEL,
  INTENT_STATE_LABEL,
  INTENT_STATE_TONE,
  ORDER_STATE_LABEL,
  SIDE_LABEL,
  SIZE_BUCKET_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate } from '../../lib/time.ts'
import { ChainTimeline } from './ChainTimeline.tsx'
import { withoutOrder } from './filters.ts'
import { Instant, TextLink } from './parts.tsx'
import { INTENT_RESULT_TONE, intentReason } from './terms.ts'

type Intent = Schemas['IntentOut']

function Tiles({ intent: i }: { intent: Intent }) {
  const tone = i.result === null ? INTENT_STATE_TONE[i.state] : INTENT_RESULT_TONE[i.result]
  const reduced = i.requested_qty !== null && i.requested_qty !== i.qty
  return (
    <div className="flex flex-wrap gap-4">
      <StatTile
        label="상태"
        value={INTENT_STATE_LABEL[i.state]}
        tone={tone === 'neutral' ? undefined : tone}
        sub={i.result === null ? i.state_reason && intentReason(i.state_reason) : INTENT_RESULT_LABEL[i.result]}
      />
      <StatTile
        label="수량"
        value={fmtQty(i.qty)}
        sub={reduced ? `요청은 ${fmtQty(i.requested_qty)}` : undefined}
      />
      <StatTile label="체결" value={fmtQty(i.filled_qty)} sub={fmtKRW(i.filled_amount_krw)} />
      <StatTile
        label="주문 수"
        value={`${fmtInt(i.n_orders)}건`}
        sub={i.last_order_state === null ? undefined : `마지막 주문 ${ORDER_STATE_LABEL[i.last_order_state]}`}
      />
    </div>
  )
}

function summaryItems(i: Intent): KeyValueItem[] {
  const items: KeyValueItem[] = [
    { label: '종목', value: <TextLink to={`/market/${i.symbol}`}>{i.name ?? i.symbol}</TextLink> },
    { label: '거래일', value: fmtDate(i.trade_date) },
    { label: '기준가', value: fmtKRW(i.ref_price) },
    { label: '손절 폭', value: fmtPct(i.stop_loss_pct) },
    { label: '익절 폭', value: fmtPct(i.take_profit_pct) },
    { label: '기대 변동', value: fmtPct(i.expected_move_pct) },
    { label: '최대 보유', value: i.max_hold_days === null ? DASH : `${i.max_hold_days}거래일` },
    { label: '확신도', value: i.conviction === null ? DASH : CONVICTION_LABEL[i.conviction] },
    { label: '규모', value: i.size_bucket === null ? DASH : SIZE_BUCKET_LABEL[i.size_bucket] },
    { label: '유효 시한', value: <Instant at={i.valid_until} /> },
  ]
  // 끝난 의도의 예약은 0이다. 잡아 둔 것이 있을 때만 알린다.
  if (i.reserved_cash_krw > 0) items.push({ label: '예약한 현금', value: fmtKRW(i.reserved_cash_krw) })
  if (i.reserved_qty > 0) items.push({ label: '예약한 수량', value: fmtQty(i.reserved_qty) })
  if (i.run_id !== null) {
    items.push({ label: '실행', value: <TextLink to={`/decisions/${i.run_id}`}>판단한 실행 보기</TextLink> })
  }
  items.push({ label: '의도 번호', value: <code className="font-mono text-caption">{i.intent_id}</code> })
  return items
}

function Contents({ detail }: { detail: Schemas['IntentDetailOut'] }) {
  return (
    <div data-testid="detail-intent" className="grid grid-cols-1 gap-4">
      <Tiles intent={detail.intent} />
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card title="진행 과정">
          <ChainTimeline detail={detail} />
        </Card>
        <Card title="요약">
          <div className="tabular-nums">
            <KeyValueList items={summaryItems(detail.intent)} />
          </div>
        </Card>
      </div>
    </div>
  )
}

/** 의도 하나의 처음부터 끝까지. */
export function IntentDetail({ intentId }: { intentId: string }) {
  const query = useQuery(q.intents.detail(intentId))
  const [params] = useSearchParams()
  const intent = query.data?.intent

  // 보던 탭과 필터로 돌아간다. 주소로 바로 들어왔으면 의도 목록이다.
  const back = withoutOrder(params)
  if (!back.has('tab')) back.set('tab', 'intents')
  const list = (text: ReactNode) => <TextLink to={`/orders?${back.toString()}`}>{text}</TextLink>

  return (
    <>
      <p className="mb-2 text-table">{list('목록으로')}</p>
      <PageHeader
        title={intent === undefined ? '의도' : `${intent.name ?? intent.symbol} ${SIDE_LABEL[intent.side]} 의도`}
        subtitle={
          intent && (
            <>
              {INTENT_PURPOSE_LABEL[intent.purpose]} · <Instant at={intent.created_at} />
            </>
          )
        }
      />
      <QueryBoundary query={query} missing={<EmptyState title="찾을 수 없습니다" hint={list('의도 목록 보기')} />}>
        {(detail) => <Contents detail={detail} />}
      </QueryBoundary>
    </>
  )
}

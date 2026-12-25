import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useId, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  AsOf,
  Banner,
  Button,
  Card,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  type KeyValueItem,
  KeyValueList,
  PageHeader,
  QueryBoundary,
  SignedNumber,
  StatTile,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtPrice, fmtQty } from '../../lib/format.ts'
import {
  BLOCK_SCOPE_LABEL,
  INSTRUMENT_CLASS_LABEL,
  INSTRUMENT_FLAG_LABEL,
  INTENT_PURPOSE_LABEL,
  INTENT_RESULT_LABEL,
  INTENT_STATE_LABEL,
  INTENT_STATE_TONE,
  MARKET_LABEL,
  ORDER_STATE_LABEL,
  ORDER_STATE_TONE,
  POSITION_ORIGIN_LABEL,
  SYMBOL_BLOCK_REASON_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'
import { BlockSymbolDialog } from './BlockSymbolDialog.tsx'
import { CandleCard } from './CandleCard.tsx'
import { ManualExitDialog } from './ManualExitDialog.tsx'
import { Dimmed, Instant, Moment, RealizedToday, SideText } from './parts.tsx'
import { PlanCard } from './PlanCard.tsx'

type Position = Schemas['PositionOut']
type Order = Schemas['OrderOut']
type Intent = Schemas['IntentOut']

const LINK = 'underline decoration-axis underline-offset-4 hover:decoration-ink'

const ORDER_COLUMNS: readonly Column<Order>[] = [
  { id: 'at', header: '시각', cell: (o) => <Moment at={o.created_at} /> },
  { id: 'side', header: '매수·매도', cell: (o) => <SideText side={o.side} /> },
  { id: 'price', header: '지정가', align: 'right', cell: (o) => fmtPrice(o.limit_price) },
  { id: 'filled', header: '체결', align: 'right', cell: (o) => `${fmtInt(o.filled_qty)}/${fmtQty(o.qty)}` },
  {
    id: 'state',
    header: '상태',
    cell: (o) => <EnumChip value={o.state} labels={ORDER_STATE_LABEL} tones={ORDER_STATE_TONE} />,
  },
]

const INTENT_COLUMNS: readonly Column<Intent>[] = [
  { id: 'at', header: '시각', cell: (i) => <Moment at={i.created_at} /> },
  { id: 'side', header: '매수·매도', cell: (i) => <SideText side={i.side} /> },
  {
    id: 'purpose',
    header: '목적',
    cell: (i) => <span className="whitespace-nowrap">{INTENT_PURPOSE_LABEL[i.purpose]}</span>,
  },
  {
    id: 'state',
    header: '상태',
    cell: (i) => <EnumChip value={i.state} labels={INTENT_STATE_LABEL} tones={INTENT_STATE_TONE} />,
  },
  {
    id: 'result',
    header: '결과',
    cell: (i) => (
      <span className="whitespace-nowrap">{i.result === null ? DASH : INTENT_RESULT_LABEL[i.result]}</span>
    ),
  },
  { id: 'qty', header: '체결', align: 'right', cell: (i) => `${fmtInt(i.filled_qty)}/${fmtQty(i.qty)}` },
  {
    id: 'why',
    header: '근거',
    width: '100%',
    cell: (i) => <span className="line-clamp-2 min-w-56">{i.rationale_ko}</span>,
  },
]

function Tiles({ position: p }: { position: Position }) {
  const stale = p.quote_stale === true
  const held = p.qty > 0
  return (
    <div className="flex flex-wrap gap-4">
      <StatTile
        label="평가 손익"
        value={
          <Dimmed when={stale}>
            <SignedNumber value={held ? p.unrealized_pnl_krw : null} kind="krw" />
          </Dimmed>
        }
        sub={
          <Dimmed when={stale}>
            <SignedNumber value={held ? p.unrealized_pnl_pct : null} kind="pct" />
          </Dimmed>
        }
      />
      <StatTile
        label="현재가"
        value={<Dimmed when={stale}>{fmtKRW(p.last_price)}</Dimmed>}
        sub={<AsOf at={p.last_price_at} stale={stale} />}
      />
      <StatTile
        label="보유 수량"
        value={fmtQty(p.qty)}
        sub={held ? `평단 ${fmtPrice(p.avg_cost)}원` : '청산이 끝난 종목입니다'}
      />
      <StatTile
        label="평가 금액"
        value={<Dimmed when={stale}>{fmtKRW(held ? p.eval_krw : null)}</Dimmed>}
        sub={held ? `매입 원가 ${fmtKRW(p.cost_basis_krw)}` : undefined}
      />
      <StatTile label="당일 실현 손익" value={<RealizedToday position={p} />} />
    </div>
  )
}

function Warnings({ position: p }: { position: Position }) {
  const differs = p.broker_qty !== null && p.broker_qty !== p.qty
  return (
    <>
      {p.blocks.length > 0 && (
        <Banner
          tone="warning"
          title="주문이 차단된 종목입니다"
          action={
            <Link to="/risk" className={LINK}>
              종목 차단 보기
            </Link>
          }
        >
          <ul>
            {p.blocks.map((b) => (
              <li key={b.id}>
                {SYMBOL_BLOCK_REASON_LABEL[b.reason]} · 범위 {BLOCK_SCOPE_LABEL[b.scope]}
                {b.note !== null && ` · ${b.note}`}
                <span className="text-ink-2 tabular-nums">
                  {' · '}
                  <Instant at={b.created_at} />
                  부터
                </span>
                {b.ref_order_id !== null && (
                  <>
                    {' · '}
                    <Link to={`/orders?order=${b.ref_order_id}`} className={LINK}>
                      주문 {b.ref_order_id}
                    </Link>
                  </>
                )}
              </li>
            ))}
          </ul>
        </Banner>
      )}
      {differs && (
        <Banner tone="warning" title={`브로커 수량 ${fmtQty(p.broker_qty)}가 원장과 다릅니다`}>
          원장은 {fmtQty(p.qty)}입니다. 대사가 차이를 확인하면 브로커 수량으로 맞춥니다.
        </Banner>
      )}
    </>
  )
}

function summaryItems({ position: p, instrument }: Schemas['PositionDetailOut']): KeyValueItem[] {
  const items: KeyValueItem[] = [
    { label: '출처', value: POSITION_ORIGIN_LABEL[p.origin] },
    { label: '보유 시작', value: <Instant at={p.opened_at} /> },
    { label: '매수 수수료', value: fmtKRW(p.buy_fee_pool_krw) },
    { label: '브로커 수량', value: fmtQty(p.broker_qty) },
    { label: '매도 가능 수량', value: fmtQty(p.broker_sellable_qty) },
    { label: '브로커 확인 시각', value: <Instant at={p.broker_seen_at} /> },
  ]
  if (instrument === null) return items
  const { market, instrument_class: kind, prev_close, upper_limit, lower_limit, flags } = instrument
  return [
    ...items,
    { label: '시장', value: `${MARKET_LABEL[market]} ${INSTRUMENT_CLASS_LABEL[kind]}` },
    { label: '전일 종가', value: fmtKRW(prev_close) },
    { label: '상한가 / 하한가', value: `${fmtPrice(upper_limit)} / ${fmtPrice(lower_limit)}` },
    { label: '종목 표시', value: flags.length === 0 ? '없음' : flags.map((f) => INSTRUMENT_FLAG_LABEL[f]).join(', ') },
  ]
}

function Body({ detail }: { detail: Schemas['PositionDetailOut'] }) {
  const navigate = useNavigate()
  const { position, plan_events: events, live_orders: orders, recent_intents: intents } = detail
  return (
    <div data-testid="detail-position" className="grid grid-cols-1 gap-4">
      <Warnings position={position} />
      <Tiles position={position} />
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="grid grid-cols-1 gap-4">
          <CandleCard position={position} />
          <Card title="미체결 주문">
            <DataTable
              caption="미체결 주문"
              columns={ORDER_COLUMNS}
              rows={orders}
              rowKey={(o) => o.id}
              onRowClick={(o) => void navigate(`/orders?order=${o.id}`)}
              empty={<EmptyState title="진행 중인 주문이 없습니다" />}
            />
          </Card>
          <Card title="최근 의도">
            <DataTable
              caption="최근 의도"
              columns={INTENT_COLUMNS}
              rows={intents}
              rowKey={(i) => i.intent_id}
              onRowClick={(i) => void navigate(`/orders/${i.intent_id}`)}
              empty={<EmptyState title="이 종목으로 만든 의도가 없습니다" />}
            />
          </Card>
        </div>
        <div className="grid grid-cols-1 gap-4">
          <PlanCard position={position} events={events} />
          <Card title="요약">
            <div className="tabular-nums">
              <KeyValueList items={summaryItems(detail)} />
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}

/** 상단의 두 명령. 대화상자는 열려 있는 동안만 마운트한다. */
function Commands({ position }: { position: Position }) {
  const [open, setOpen] = useState<'exit' | 'block' | null>(null)
  const reasonId = useId()
  const nothing = position.qty === 0
  const close = () => setOpen(null)
  return (
    <>
      <Button onClick={() => setOpen('block')} data-testid="btn-block">
        종목 차단
      </Button>
      <Button
        variant="primary"
        disabled={nothing}
        aria-describedby={nothing ? reasonId : undefined}
        title={nothing ? '보유 수량이 없습니다' : undefined}
        onClick={() => setOpen('exit')}
        data-testid="btn-exit"
      >
        수동 청산
      </Button>
      {nothing && (
        <span id={reasonId} hidden>
          보유 수량이 없습니다
        </span>
      )}
      {open === 'exit' && <ManualExitDialog position={position} onClose={close} />}
      {open === 'block' && <BlockSymbolDialog position={position} onClose={close} />}
    </>
  )
}

/** 한 종목의 포지션: 손익, 보호 계획, 차트, 진행 중인 주문과 지난 의도. */
export function PositionDetail({ symbol }: { symbol: string }) {
  const query = useQuery(q.positions.detail(symbol))
  const [closed] = useQueryParam('closed', '')
  const back = closed === '1' ? '/positions?closed=1' : '/positions'
  const position = query.data?.position
  const list = (text: ReactNode) => (
    <Link to={back} className={LINK}>
      {text}
    </Link>
  )
  return (
    <>
      <p className="mb-2 text-table">{list('목록으로')}</p>
      <PageHeader
        title={position?.name ?? symbol}
        subtitle={
          <>
            <span className="font-mono">{symbol}</span>
            {' · '}
            <Link to={`/market/${symbol}`} className={LINK}>
              시세 보기
            </Link>
          </>
        }
        actions={position === undefined ? undefined : <Commands position={position} />}
      />
      <QueryBoundary
        query={query}
        missing={<EmptyState title="찾을 수 없습니다" hint={list('포지션 목록 보기')} />}
      >
        {(detail) => <Body detail={detail} />}
      </QueryBoundary>
    </>
  )
}

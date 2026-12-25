import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  Checkbox,
  type Column,
  DataTable,
  EmptyState,
  PageHeader,
  QueryBoundary,
  SignedNumber,
  SymbolCell,
} from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtPrice, fmtQty } from '../../lib/format.ts'
import {
  BLOCK_SCOPE_LABEL,
  POSITION_ORIGIN_LABEL,
  STOP_KIND_LABEL,
  SYMBOL_BLOCK_REASON_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'
import { Dimmed, RealizedToday, Tag } from './parts.tsx'

type Position = Schemas['PositionOut']

const differsFromBroker = (p: Position) => p.broker_qty !== null && p.broker_qty !== p.qty
const unprotected = (p: Position) => p.qty > 0 && p.plan === null

function LastPrice({ position: p }: { position: Position }) {
  const stale = p.quote_stale === true
  return (
    <>
      <Dimmed when={stale}>{fmtPrice(p.last_price)}</Dimmed>
      {stale && (
        <span className="mt-0.5 flex justify-end">
          <Tag tone="warning" icon="clock">
            지연
          </Tag>
        </span>
      )}
    </>
  )
}

function UnrealizedPnl({ position: p }: { position: Position }) {
  if (p.qty === 0) return DASH
  return (
    <Dimmed when={p.quote_stale === true}>
      <SignedNumber value={p.unrealized_pnl_krw} kind="krw" />
      {p.unrealized_pnl_pct !== null && (
        <span className="block text-caption">
          <SignedNumber value={p.unrealized_pnl_pct} kind="pct" />
        </span>
      )}
    </Dimmed>
  )
}

function StopPrice({ position: p }: { position: Position }) {
  if (unprotected(p)) {
    return (
      <Tag tone="serious" icon="alert">
        보호 계획 없음
      </Tag>
    )
  }
  if (p.plan === null) return DASH
  return (
    <>
      {fmtPrice(p.plan.stop_price)}
      <span className="block text-caption text-ink-2">{STOP_KIND_LABEL[p.plan.stop_kind]}</span>
    </>
  )
}

function Tags({ position: p }: { position: Position }) {
  return (
    <span className="flex flex-wrap items-center gap-1">
      {p.qty === 0 && <Tag>청산됨</Tag>}
      {p.origin === 'EXTERNAL' && <Tag>{POSITION_ORIGIN_LABEL.EXTERNAL}</Tag>}
      {p.blocks.length > 0 && (
        <Tag
          tone="warning"
          icon="alert"
          title={p.blocks.map((b) => `${SYMBOL_BLOCK_REASON_LABEL[b.reason]}(${BLOCK_SCOPE_LABEL[b.scope]})`).join(', ')}
        >
          차단
        </Tag>
      )}
      {p.live_order_id !== null && (
        <Link
          to={`/orders?order=${p.live_order_id}`}
          className="chip tone-info underline decoration-axis underline-offset-4 hover:decoration-ink"
        >
          주문 중
        </Link>
      )}
      {differsFromBroker(p) && (
        <Tag tone="warning" icon="alert">
          브로커 수량 {fmtQty(p.broker_qty)}
        </Tag>
      )}
    </span>
  )
}

/** 손익과 현재가를 앞에 둔다. 휴대폰에서도 옆으로 밀지 않고 보인다. */
const COLUMNS: readonly Column<Position>[] = [
  {
    id: 'symbol',
    header: '종목',
    cell: (p) => <SymbolCell symbol={p.symbol} name={p.name} />,
    sortValue: (p) => p.name ?? p.symbol,
  },
  {
    id: 'pnl',
    header: '평가 손익',
    align: 'right',
    cell: (p) => <UnrealizedPnl position={p} />,
    // 청산된 행은 칸이 비어 있다. 0원으로 치면 손실과 이익 사이에 낀다.
    sortValue: (p) => (p.qty === 0 ? null : p.unrealized_pnl_krw),
  },
  { id: 'last', header: '현재가', align: 'right', cell: (p) => <LastPrice position={p} /> },
  { id: 'qty', header: '수량', align: 'right', cell: (p) => fmtQty(p.qty), sortValue: (p) => p.qty },
  {
    id: 'avg',
    header: '평단',
    align: 'right',
    // 청산된 행의 원가는 0이다. 0원에 샀다고 읽히지 않게 비운다.
    cell: (p) => (p.qty === 0 ? DASH : fmtPrice(p.avg_cost)),
  },
  {
    id: 'eval',
    header: '평가 금액',
    align: 'right',
    cell: (p) => (p.qty === 0 ? DASH : <Dimmed when={p.quote_stale === true}>{fmtKRW(p.eval_krw)}</Dimmed>),
    sortValue: (p) => (p.qty === 0 ? null : p.eval_krw),
  },
  {
    id: 'realized',
    header: '당일 실현 손익',
    align: 'right',
    cell: (p) => <RealizedToday position={p} />,
    sortValue: (p) => p.realized_pnl_today_krw,
  },
  { id: 'stop', header: '손절가', align: 'right', cell: (p) => <StopPrice position={p} /> },
  { id: 'tp', header: '익절가', align: 'right', cell: (p) => fmtPrice(p.plan?.tp_price ?? null) },
  { id: 'tags', header: '표시', cell: (p) => <Tags position={p} /> },
]

/** 보유 종목 목록. 손익과 평가 금액은 서버가 계산한 값이고, 화면은 합계를 내지 않는다. */
export function PositionsTable() {
  const navigate = useNavigate()
  const [closed, setClosed] = useQueryParam('closed', '')
  const includeClosed = closed === '1'
  const query = useQuery({ ...q.positions.list(includeClosed), placeholderData: keepPreviousData })

  return (
    <>
      <PageHeader
        title="포지션"
        actions={
          <Checkbox
            label="청산된 포지션 포함"
            value={includeClosed}
            onChange={(on) => setClosed(on ? '1' : null)}
          />
        }
      />
      <Card>
        <QueryBoundary
          query={query}
          isEmpty={(data) => data.items.length === 0}
          empty={
            includeClosed ? (
              <EmptyState title="아직 거래한 종목이 없습니다" hint="첫 매수가 체결되면 여기에 나타납니다." />
            ) : (
              <EmptyState
                title="보유 중인 종목이 없습니다"
                hint="지난 거래는 '청산된 포지션 포함'을 켜면 보입니다."
              />
            )
          }
        >
          {({ items }) => (
            <>
              <DataTable
                caption="포지션 목록"
                columns={COLUMNS}
                rows={items}
                rowKey={(p) => p.symbol}
                rowTone={(p) => (unprotected(p) ? 'serious' : differsFromBroker(p) ? 'warning' : undefined)}
                // 돌아왔을 때 같은 목록이 보이도록 토글을 상세의 주소로 이어 준다.
                onRowClick={(p) => void navigate(`/positions/${p.symbol}${includeClosed ? '?closed=1' : ''}`)}
              />
              <p className="mt-3 text-caption text-ink-2">평가 손익은 수수료와 세금을 빼기 전의 값입니다.</p>
            </>
          )}
        </QueryBoundary>
      </Card>
    </>
  )
}

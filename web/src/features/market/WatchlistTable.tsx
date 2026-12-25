import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  QueryBoundary,
  SignedNumber,
} from '../../components/ui/index.ts'
import { fmtInt, fmtPrice } from '../../lib/format.ts'
import { WATCH_ROLE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtDateTime, fmtTime } from '../../lib/time.ts'
import { isOtherDay, useLiveQuote, usePriceFlash } from './liveQuote.ts'
import { Dimmed, StaleChip } from './parts.tsx'

type Row = Schemas['WatchlistRowOut']

/**
 * 누르면 상세로 가는 칸. 순위와 한 칸에 있어 키트의 `SymbolCell` 대신 글자로 둔다. 그것은 한 덩어리라 좁은 화면에서
 * 통째로 순위 아래로 밀린다. 글자면 코드만 다음 줄로 내려가고, 내어쓰기로 이름 아래에 놓인다.
 */
function RowName({ row }: { row: Row }) {
  return (
    <span className="block pl-7 -indent-7">
      <span className="mr-2 inline-block w-5 indent-0 text-right text-ink-2 tabular-nums">{row.rank}</span>
      {row.name !== null && (
        <>
          <span className="whitespace-nowrap">{row.name}</span>{' '}
        </>
      )}
      <span className="font-mono text-caption whitespace-nowrap text-ink-2">{row.symbol}</span>
    </span>
  )
}

/** 시세의 칸들은 저마다 구독한다. 그래야 한 종목이 움직일 때 표 전체가 다시 그려지지 않는다. */
function Price({ row }: { row: Row }) {
  const { last, stale, source } = useLiveQuote(row.symbol, row.quote)
  const flash = usePriceFlash(last)
  return (
    <span className="inline-flex flex-wrap items-center justify-end gap-x-1.5">
      {source !== 'none' && stale && <StaleChip />}
      <Dimmed when={stale}>
        <span className={`-mx-1 rounded px-1 ${flash ?? ''}`}>{fmtPrice(last)}</span>
      </Dimmed>
    </span>
  )
}

function Change({ row }: { row: Row }) {
  const { changePct, stale } = useLiveQuote(row.symbol, row.quote)
  return (
    <Dimmed when={stale}>
      <SignedNumber value={changePct} kind="pct" />
    </Dimmed>
  )
}

function Volume({ row }: { row: Row }) {
  const { volume, stale } = useLiveQuote(row.symbol, row.quote)
  return <Dimmed when={stale}>{fmtInt(volume)}</Dimmed>
}

/** 표 머리에 적힌 날의 시각이다. 다른 날의 시세면 날짜를 아래에 작게 붙인다. */
function At({ row }: { row: Row }) {
  const { at, stale } = useLiveQuote(row.symbol, row.quote)
  if (at === null) return <span className="whitespace-nowrap text-ink-2">시세 없음</span>
  return (
    <Dimmed when={stale}>
      <time dateTime={at}>
        {fmtTime(at)}
        {isOtherDay(at, row.trade_date) && (
          <span className="block text-caption">{fmtDateTime(at).slice(5, 10)}</span>
        )}
      </time>
    </Dimmed>
  )
}

/** 휴대폰에서 옆으로 밀지 않아도 가격과 등락률이 보이도록 역할을 뒤로 보낸다. */
const COLUMNS: Column<Row>[] = [
  { id: 'symbol', header: '순위 · 종목', cell: (r) => <RowName row={r} /> },
  { id: 'last', header: '현재가', align: 'right', cell: (r) => <Price row={r} /> },
  { id: 'change', header: '등락률', align: 'right', cell: (r) => <Change row={r} /> },
  { id: 'volume', header: '거래량', align: 'right', cell: (r) => <Volume row={r} /> },
  { id: 'at', header: '시각', align: 'right', cell: (r) => <At row={r} /> },
  { id: 'role', header: '역할', align: 'right', cell: (r) => <EnumChip value={r.role} labels={WATCH_ROLE_LABEL} /> },
]

/** 오늘 감시하는 종목과 지금 가격. */
export function WatchlistTable() {
  const navigate = useNavigate()
  const query = useQuery(q.market.watchlist())
  const { data } = query
  return (
    <Card
      title="감시 목록"
      actions={
        data !== undefined &&
        data.items.length > 0 && (
          <span className="text-table text-ink-2 tabular-nums">
            {fmtDate(data.trade_date)} · {fmtInt(data.items.length)}종목
          </span>
        )
      }
    >
      <QueryBoundary
        query={query}
        isEmpty={({ items }) => items.length === 0}
        empty={
          <EmptyState title="감시할 종목이 아직 없습니다" hint="장 전 점검이 그날의 종목을 고르면 여기에 나타납니다" />
        }
      >
        {({ items }) => (
          <DataTable
            caption="감시 목록"
            columns={COLUMNS}
            rows={items}
            rowKey={(r) => r.symbol}
            onRowClick={(r) => void navigate(`/market/${r.symbol}`)}
          />
        )}
      </QueryBoundary>
    </Card>
  )
}

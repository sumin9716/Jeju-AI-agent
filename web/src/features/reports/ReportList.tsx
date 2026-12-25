import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import { Card, type Column, DataTable, EmptyState, QueryBoundary, SignedNumber } from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtUsdMicros } from '../../lib/format.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate } from '../../lib/time.ts'

type Brief = Schemas['ReportBriefOut']
type Summary = Schemas['DailySummaryOut']

/** 요약이 없는 날(집계 전이거나 원장만 옮긴 날)은 값을 지어내지 않고 대시로 남긴다. */
function of(show: (s: Summary) => ReturnType<Column<Brief>['cell']>): Column<Brief>['cell'] {
  return ({ summary }) => (summary === null ? DASH : show(summary))
}

const COLUMNS: readonly Column<Brief>[] = [
  { id: 'date', header: '거래일', cell: (r) => <span className="whitespace-nowrap tabular-nums">{fmtDate(r.trade_date)}</span> },
  { id: 'start', header: '시작 자산', align: 'right', cell: of((s) => fmtKRW(s.start_equity_krw)) },
  { id: 'end', header: '종료 자산', align: 'right', cell: of((s) => fmtKRW(s.end_equity_krw)) },
  { id: 'return', header: '수익률', align: 'right', cell: of((s) => <SignedNumber value={s.return_pct} kind="pct" />) },
  { id: 'pnl', header: '실현 손익', align: 'right', cell: of((s) => <SignedNumber value={s.realized_pnl_krw} kind="krw" />) },
  { id: 'trips', header: '왕복 거래', align: 'right', cell: of((s) => `${fmtInt(s.n_round_trips)}회`) },
  { id: 'wins', header: '승 · 패', align: 'right', cell: of((s) => `${fmtInt(s.n_wins)}승 ${fmtInt(s.n_losses)}패`) },
  { id: 'fees', header: '수수료 · 세금', align: 'right', cell: of((s) => fmtKRW(s.fees_krw + s.taxes_krw)) },
  { id: 'llm', header: 'LLM 비용', align: 'right', cell: of((s) => fmtUsdMicros(s.llm_cost_usd_micros)) },
]

/** 거래일마다의 리포트. 행을 누르면 그날의 리포트를 연다. */
export function ReportList() {
  const navigate = useNavigate()
  const query = useQuery(q.reports.list())
  return (
    <Card title="일일 리포트">
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={
          <EmptyState title="아직 만들어진 리포트가 없습니다" hint="장이 끝나면 그날의 리포트가 저절로 만들어집니다." />
        }
      >
        {({ items }) => (
          <DataTable
            caption="일일 리포트 목록"
            columns={COLUMNS}
            rows={items}
            rowKey={(r) => r.trade_date}
            onRowClick={(r) => void navigate(`/reports/${r.trade_date}`)}
            maxHeight={420}
          />
        )}
      </QueryBoundary>
    </Card>
  )
}

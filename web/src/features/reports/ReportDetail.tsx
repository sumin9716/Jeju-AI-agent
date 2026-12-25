import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import { Card, EmptyState, Icon, PageHeader, QueryBoundary, SignedNumber, StatTile } from '../../components/ui/index.ts'
import { fmtInt, fmtKRW, fmtPct, fmtUsdMicros } from '../../lib/format.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtDateTime, type IsoDate } from '../../lib/time.ts'
import { ArtifactsTable } from './ArtifactsTable.tsx'
import { ReportBlockView } from './ReportBlockView.tsx'

/** 하루의 리포트. 요약 숫자를 앞세우고 블록은 서버가 준 순서대로 잇는다. */
export function ReportDetail({ date }: { date: IsoDate }) {
  const query = useQuery(q.reports.detail(date))
  const report = query.data
  return (
    <div data-testid="detail-report">
      <Link to="/reports" className="mb-1 inline-flex min-h-8 items-center gap-1 text-table text-ink-2 hover:text-ink">
        <span className="inline-flex rotate-180">
          <Icon name="chevron-right" />
        </span>
        목록으로
      </Link>
      <PageHeader
        title={`${fmtDate(date)} 리포트`}
        subtitle={report === undefined ? undefined : `${fmtDateTime(report.generated_at)}에 만들었습니다`}
      />
      <QueryBoundary
        query={query}
        missing={
          <EmptyState
            title="찾을 수 없습니다"
            hint={
              <Link to="/reports" className="underline underline-offset-4">
                리포트 목록 보기
              </Link>
            }
          />
        }
      >
        {(data) => <Body report={data} />}
      </QueryBoundary>
    </div>
  )
}

function Body({ report }: { report: Schemas['DailyReportOut'] }) {
  return (
    <div className="flex flex-col gap-4">
      {report.summary === null ? (
        <Card>
          <EmptyState title="이날의 집계가 아직 없습니다" hint="장 마감 처리가 끝나면 요약이 채워집니다." />
        </Card>
      ) : (
        <Tiles summary={report.summary} />
      )}
      {report.blocks.map((block, i) => (
        <ReportBlockView key={i} block={block} />
      ))}
      <Card title="이날의 파일">
        <ArtifactsTable artifacts={report.artifacts} />
      </Card>
    </div>
  )
}

function Tiles({ summary: s }: { summary: Schemas['DailySummaryOut'] }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <StatTile label="종료 자산" value={fmtKRW(s.end_equity_krw)} sub={`시작 ${fmtKRW(s.start_equity_krw)}`} />
      <StatTile
        label="수익률"
        value={<SignedNumber value={s.return_pct} kind="pct" />}
        sub={`최대 낙폭 ${fmtPct(s.max_drawdown_pct)}`}
      />
      <StatTile
        label="실현 손익"
        value={<SignedNumber value={s.realized_pnl_krw} kind="krw" />}
        sub={
          <>
            평가 손익 <SignedNumber value={s.unrealized_pnl_krw} kind="krw" />
          </>
        }
      />
      <StatTile
        label="왕복 거래"
        value={`${fmtInt(s.n_round_trips)}회`}
        sub={`${fmtInt(s.n_wins)}승 ${fmtInt(s.n_losses)}패`}
      />
      <StatTile
        label="진입 · 청산"
        value={`${fmtInt(s.n_entries)} · ${fmtInt(s.n_exits)}`}
        sub={`거래대금 ${fmtKRW(s.turnover_krw)}`}
      />
      <StatTile
        label="수수료 · 세금"
        value={fmtKRW(s.fees_krw + s.taxes_krw)}
        sub={`수수료 ${fmtKRW(s.fees_krw)} · 세금 ${fmtKRW(s.taxes_krw)}`}
      />
      <StatTile label="판단 실행" value={`${fmtInt(s.n_cycles)}회`} sub={`모델 호출 ${fmtInt(s.n_llm_calls)}회`} />
      <StatTile label="LLM 비용" value={fmtUsdMicros(s.llm_cost_usd_micros)} />
    </div>
  )
}

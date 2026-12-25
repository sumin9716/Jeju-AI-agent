import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router'
import { q } from '../../api/keys.ts'
import { Card, EmptyState, PageHeader, QueryBoundary } from '../../components/ui/index.ts'
import { ArtifactsTable } from './ArtifactsTable.tsx'
import { ExportCard } from './ExportCard.tsx'
import { ReportDetail } from './ReportDetail.tsx'
import { ReportList } from './ReportList.tsx'

/** `/reports` 목록과 내보내기, `/reports/:date` 하루의 리포트. */
export function ReportsPage() {
  const { date } = useParams()
  return (
    <section data-testid="page-reports">
      {date === undefined ? <Overview /> : <ReportDetail key={date} date={date} />}
    </section>
  )
}

function Overview() {
  return (
    <>
      <PageHeader title="리포트" subtitle="거래일마다의 성과와 내보낸 파일입니다." />
      <div className="flex flex-col gap-4">
        <ReportList />
        <ExportCard />
        <Exported />
      </div>
    </>
  )
}

/** 백업처럼 리포트가 아닌 산출물은 시스템 화면이 보인다. */
function Exported() {
  const query = useQuery(q.artifacts.list({ kinds: ['export_md', 'export_csv', 'daily_report_md'] }))
  return (
    <Card title="내보낸 파일">
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={<EmptyState title="내보낸 파일이 없습니다" hint="기간을 골라 내보내면 여기에 나타납니다." />}
      >
        {({ items }) => <ArtifactsTable artifacts={items} />}
      </QueryBoundary>
    </Card>
  )
}

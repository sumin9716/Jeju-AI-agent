import { Navigate, useParams } from 'react-router'
import { useQueryParam } from '../../lib/url.ts'
import { RunDetail } from './RunDetail.tsx'
import { RunPresentation } from './RunPresentation.tsx'
import { RunsTable } from './RunsTable.tsx'

/** `/decisions` 목록, `/decisions/:runId` 상세, 그 뒤에 `?view=present`가 붙으면 발표용 보기. */
export function DecisionsPage() {
  const { runId } = useParams()
  const [view] = useQueryParam('view', '')
  const present = view === 'present'
  // 고른 실행이 없으면 발표할 것이 없다. 그대로 두면 셸이 메뉴를 감춘 채라 나갈 길이 없는 화면이 된다.
  if (runId === undefined && present) return <Navigate to="/decisions" replace />
  return (
    <section data-testid="page-decisions">
      {runId === undefined ? (
        <RunsTable />
      ) : present ? (
        <RunPresentation runId={runId} />
      ) : (
        // 다른 실행으로 옮기면 펼침 상태를 물려주지 않는다.
        <RunDetail key={runId} runId={runId} />
      )}
    </section>
  )
}

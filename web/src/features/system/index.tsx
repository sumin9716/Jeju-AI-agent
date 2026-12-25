import type { ComponentType } from 'react'
import { PageHeader, Tabs } from '../../components/ui/index.ts'
import { useQueryParam } from '../../lib/url.ts'
import { BrokerTab } from './BrokerTab.tsx'
import { CalendarTab } from './CalendarTab.tsx'
import { ConfigTab } from './ConfigTab.tsx'
import { JobsTab } from './JobsTab.tsx'
import { ReconcileTab } from './ReconcileTab.tsx'
import { StatusTab } from './StatusTab.tsx'

/** `id`는 다른 화면이 `/system?tab=…`으로 거는 주소다. */
const TABS: readonly { id: string; label: string; Content: ComponentType }[] = [
  { id: 'status', label: '상태', Content: StatusTab },
  { id: 'jobs', label: '일정', Content: JobsTab },
  { id: 'reconcile', label: '대사', Content: ReconcileTab },
  { id: 'broker', label: '브로커', Content: BrokerTab },
  { id: 'calendar', label: '캘린더', Content: CalendarTab },
  { id: 'config', label: '구성', Content: ConfigTab },
]

export function SystemPage() {
  const [param, setTab] = useQueryParam('tab', 'status')
  const { id, label, Content } = TABS.find((tab) => tab.id === param) ?? TABS[0]
  return (
    <section data-testid="page-system">
      <PageHeader title="시스템" subtitle="트레이더의 상태와 일정, 원장 대사, 브로커 호출, 설정을 봅니다." />
      <Tabs tabs={TABS} active={id} onChange={setTab} />
      <div role="tabpanel" aria-label={label}>
        <Content />
      </div>
    </section>
  )
}

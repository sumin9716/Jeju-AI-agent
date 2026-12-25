import type { ComponentType } from 'react'
import { PageHeader, Tabs } from '../../components/ui/index.ts'
import { useQueryParam } from '../../lib/url.ts'
import { AuditTab } from './AuditTab.tsx'
import { CommandsTab } from './CommandsTab.tsx'
import { EventsTab } from './EventsTab.tsx'
import { NotificationsTab } from './NotificationsTab.tsx'

/** `id`는 다른 화면이 `/activity?tab=…`으로 거는 주소다. */
const TABS: readonly { id: string; label: string; Content: ComponentType }[] = [
  { id: 'events', label: '이벤트', Content: EventsTab },
  { id: 'audit', label: '감사', Content: AuditTab },
  { id: 'commands', label: '명령', Content: CommandsTab },
  { id: 'notifications', label: '알림', Content: NotificationsTab },
]

export function ActivityPage() {
  const [param, setTab] = useQueryParam('tab', 'events')
  const { id, label, Content } = TABS.find((tab) => tab.id === param) ?? TABS[0]
  return (
    <section data-testid="page-activity">
      <PageHeader title="활동 로그" subtitle="원장에 남은 이벤트, 감사, 명령, 알림을 최신부터 봅니다." />
      <Tabs tabs={TABS} active={id} onChange={setTab} />
      <div role="tabpanel" aria-label={label}>
        <Content />
      </div>
    </section>
  )
}

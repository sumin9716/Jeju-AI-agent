/** `/risk` — 거래를 멈추고 다시 여는 자리. 한도, 차단, 설정, 승인 이력을 함께 둔다. */
import { PageHeader } from '../../components/ui/index.ts'
import { ApprovalsHistory } from './ApprovalsHistory.tsx'
import { BlocksTable } from './BlocksTable.tsx'
import { LimitsCard, RiskTiles, TodayCard } from './LimitsCard.tsx'
import { SettingsEditor } from './SettingsEditor.tsx'
import { TradingStateCard } from './TradingStateCard.tsx'

export function RiskPage() {
  return (
    <section data-testid="page-risk">
      <PageHeader title="리스크·제어" subtitle="거래를 멈추거나 다시 열고, 한도와 차단·설정·승인 이력을 봅니다" />
      {/* 칸의 폭은 내용이 아니라 화면이 정한다. 아니면 넓은 표가 본문을 옆으로 민다. */}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
          <TradingStateCard />
          <LimitsCard />
        </div>
        <RiskTiles />
        <TodayCard />
        <BlocksTable />
        <SettingsEditor />
        <ApprovalsHistory />
      </div>
    </section>
  )
}

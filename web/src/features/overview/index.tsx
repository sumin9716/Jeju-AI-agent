/** 개요. 맨 위에서 돈과 조치할 일을 보고, 그 아래에서 자산의 흐름과 오늘의 판단·체결·일정을 확인한다. */
import { useQuery } from '@tanstack/react-query'
import { q } from '../../api/keys.ts'
import { AsOf, PageHeader, QueryBoundary } from '../../components/ui/index.ts'
import { useServerClock } from '../../lib/clock.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, type IsoDate } from '../../lib/time.ts'
import { EquityCard } from './EquityCard.tsx'
import { KpiRow, KpiSkeleton, ReconcileChip } from './KpiRow.tsx'
import { LlmCostCard } from './LlmCostCard.tsx'
import { RecentFillsCard } from './RecentFillsCard.tsx'
import { RecentRunsCard } from './RecentRunsCard.tsx'
import { ScheduleCard } from './ScheduleCard.tsx'

/**
 * 오늘의 거래일. 틱이 가장 빠르지만 첫 틱 전에는 없고, 스트림이 끊기면 끊긴 날에 멈춘다.
 * 조회는 그동안에도 이어지므로 개요의 응답이 더 나중 날을 말하면 그쪽을 따른다.
 */
function laterOf(tick: IsoDate | null, asked: IsoDate | null): IsoDate | null {
  if (tick === null || asked === null) return tick ?? asked
  return asked > tick ? asked : tick
}

/**
 * 두 열로 놓는다. 좁은 화면에서는 적힌 순서대로 한 줄로 이어진다.
 * 시계가 초마다 이 컴포넌트를 다시 그리지만 카드는 거래일 같은 값이 그대로면 다시 그려지지 않는다.
 */
function Cards({ overview }: { overview: Schemas['OverviewOut'] | undefined }) {
  const today = laterOf(useServerClock().tradeDate, overview?.trade_date ?? null)
  return (
    <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] xl:grid-rows-[auto_1fr]">
      <div className="grid grid-cols-1 content-start gap-4">
        <EquityCard today={today} baseline={overview?.day_start_equity_krw ?? null} />
        <RecentRunsCard today={today} />
      </div>
      <div className="grid grid-cols-1 content-start gap-4 xl:row-span-2">
        <RecentFillsCard today={today} />
        <ScheduleCard />
      </div>
      <div className="min-w-0">
        <LlmCostCard />
      </div>
    </div>
  )
}

export function OverviewPage() {
  const query = useQuery(q.overview())
  const { data } = query
  return (
    <section data-testid="page-overview">
      <PageHeader
        title="개요"
        subtitle={
          data && (
            <>
              {fmtDate(data.trade_date)} <AsOf at={data.as_of} />
            </>
          )
        }
        actions={data && <ReconcileChip run={data.last_reconcile} today={data.trade_date} />}
      />
      {/* 첫 결과까지만이다. `isPending`은 실패한 뒤 다시 읽을 때마다 참이 되어 오류 안내가 깜빡인다. */}
      {query.isFetched ? (
        <QueryBoundary query={query}>{(overview) => <KpiRow overview={overview} />}</QueryBoundary>
      ) : (
        <KpiSkeleton />
      )}
      <Cards overview={data} />
    </section>
  )
}

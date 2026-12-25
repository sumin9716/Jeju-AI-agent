import { useQuery } from '@tanstack/react-query'
import { memo, type ReactNode } from 'react'
import { q } from '../../api/keys.ts'
import { Card, JsonView, Meter, QueryBoundary, StatusBadge } from '../../components/ui/index.ts'
import { type Dec, fmtInt, fmtTokens, fmtUsdMicros } from '../../lib/format.ts'
import type { Schemas } from '../../lib/schema.ts'

/** 한도는 달러, 사용량은 100만분의 1달러로 온다. 한 막대에 놓으려고 단위를 맞춘다. */
const usdOf = (micros: number): Dec => (micros / 1_000_000).toFixed(4)

/** 하루에 쓰는 모델은 한둘이다. 표보다 이름 아래에 값을 펼치는 편이 좁은 화면에서도 다 보인다. */
function ModelUsage({ usage: u }: { usage: Schemas['LlmUsageRowOut'] }) {
  const cells: [label: string, value: ReactNode][] = [
    ['호출', `${fmtInt(u.n_calls)}회`],
    ['실패', u.n_failed === 0 ? '0회' : <StatusBadge tone="warning" label={`${fmtInt(u.n_failed)}회`} />],
    ['입력 토큰', fmtTokens(u.input_tokens)],
    ['출력 토큰', fmtTokens(u.output_tokens)],
    ['비용', fmtUsdMicros(u.cost_usd_micros)],
  ]
  return (
    <div>
      <h3 className="font-mono text-table">{u.model}</h3>
      <dl className="mt-1 grid grid-cols-3 gap-x-4 gap-y-2 sm:grid-cols-5">
        {cells.map(([label, value]) => (
          <div key={label}>
            <dt className="text-caption text-ink-2">{label}</dt>
            <dd className="font-bold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

/** 오늘의 모델 비용. 일일 한도에 닿으면 판단이 규칙 모델로 넘어가므로 남은 여유를 앞에 둔다. */
export const LlmCostCard = memo(function LlmCostCard() {
  const query = useQuery(q.llm.usage())
  return (
    <Card title="모델 비용">
      <QueryBoundary query={query}>
        {({ items, trade_date: today, spend_today_usd_micros: spent, daily_budget_usd: budget, breaker }) => {
          // 기본 응답에는 30일치가 들어 있다.
          const rows = items.filter((u) => u.trade_date === today)
          return (
            <div className="grid grid-cols-1 gap-4">
              <div>
                <Meter label="오늘 사용" used={usdOf(spent)} limit={budget} unit="USD" />
                {budget === null && (
                  <p className="text-table text-ink-2">
                    일일 한도를 아직 확인하지 못했습니다. 트레이더가 구성을 기록하면 나타납니다.
                  </p>
                )}
              </div>
              {rows.length === 0 && <p className="text-ink-2">오늘 모델 호출이 없습니다.</p>}
              {rows.map((u) => (
                <ModelUsage key={`${u.provider} ${u.model}`} usage={u} />
              ))}
              <div className="text-table">
                <h3 className="text-ink-2">모델 차단기</h3>
                {breaker === null ? '기록 없음' : <JsonView value={breaker} collapsed />}
              </div>
            </div>
          )
        }}
      </QueryBoundary>
    </Card>
  )
})

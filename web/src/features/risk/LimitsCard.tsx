/** 한도 대비 사용량과 계좌 숫자. 판정과 정지는 트레이더가 하고 이 화면은 보여 주기만 한다. */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  Icon,
  JsonView,
  type KeyValueItem,
  KeyValueList,
  Meter,
  QueryBoundary,
  SignedNumber,
  StatTile,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtPct } from '../../lib/format.ts'
import type { Schemas } from '../../lib/schema.ts'
import { When } from './cells.tsx'

type Counts = Schemas['DayCountersOut']

export function LimitsCard() {
  const query = useQuery(q.risk.status())
  return (
    <Card title="리스크 한도" asOf={query.data?.as_of}>
      <QueryBoundary query={query}>
        {({ limits, canary }) => (
          <div className="grid gap-4">
            {limits.map((l) => (
              <Meter
                key={l.key}
                label={l.label_ko}
                used={l.used}
                limit={l.limit}
                unit={l.unit}
                breached={l.breached}
                testId={`limit-${l.key}`}
              />
            ))}
            <div className="border-t border-hairline pt-3">
              <h3 className="mb-1 text-table text-ink-2">카나리 단계(소량 주문)</h3>
              <Canary value={canary} />
            </div>
          </div>
        )}
      </QueryBoundary>
    </Card>
  )
}

/** 카나리 기록의 칸 이름(`risk.md` 8.3절). null은 보일 필요가 없는 칸이다: 기록 형식의 번호와, 배너에 이미 있는 환경. */
const CANARY_FIELD: Record<string, string | null> = {
  v: null,
  env: null,
  active: '상태',
  mode: '방식',
  promoted_at: '해제 시각',
  position_id: '확인한 포지션',
  reconcile_id: '확인한 대사',
  intent_ids: '확인한 의도',
}

/** 트레이더가 적어 두는 자유 형식의 기록이다. 모르는 칸이나 다른 모양은 감추지 않고 있는 그대로 보인다. */
function Canary({ value }: { value: Schemas['JsonPlain'] }) {
  if (value === null) return <p className="text-ink-2">기록이 없습니다</p>
  if (typeof value !== 'object' || Array.isArray(value)) return <JsonView value={value} />
  const items = Object.entries(value).flatMap(([key, v]): KeyValueItem[] => {
    const label = CANARY_FIELD[key]
    if (label === undefined) return [{ label: <code className="font-mono">{key}</code>, value: canaryValue(key, v) }]
    // 아직 해제되지 않았으면 근거 칸은 모두 비어 있다.
    const blank = v === null || (Array.isArray(v) && v.length === 0)
    return label === null || blank ? [] : [{ label, value: canaryValue(key, v) }]
  })
  return <KeyValueList items={items} />
}

function canaryValue(key: string, v: Schemas['JsonPlain']): ReactNode {
  // 카나리 동안의 더 좁은 한도는 위의 막대에 나타나지 않는다.
  if (key === 'active' && typeof v === 'boolean') return v ? '켜짐 — 위의 한도보다 적게 주문합니다' : '꺼짐'
  if (key === 'promoted_at' && typeof v === 'string') return <When at={v} />
  if (v === null) return DASH
  return typeof v === 'object' ? <JsonView value={v} collapsed /> : <code className="font-mono">{String(v)}</code>
}

const NO_EQUITY = '평가 기록이 없습니다'

/** 오류와 로딩은 같은 조회를 쓰는 한도 카드가 한 번만 말한다. */
export function RiskTiles() {
  const { data } = useQuery(q.risk.status())
  if (data === undefined) return null
  // 자산이 두 칸을 차지해 다섯이 어느 너비에서나 줄을 꽉 채운다. 하나가 남으면 그 숫자만 커져 가장 중요한 것처럼 보인다.
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
      <div className="col-span-2 grid xl:col-span-1">
        <StatTile
          label="자산"
          value={fmtKRW(data.equity_krw)}
          sub={data.equity_krw === null ? NO_EQUITY : `오늘 시작 ${fmtKRW(data.day_start_equity_krw)}`}
        />
      </div>
      <StatTile
        label="당일 손익"
        value={<SignedNumber value={data.day_pnl_krw} kind="krw" />}
        sub={<SignedNumber value={data.day_pnl_pct} kind="pct" />}
      />
      <StatTile label="낙폭" value={fmtPct(data.drawdown_pct)} sub="고점 대비" />
      <StatTile label="고점" value={fmtKRW(data.peak_equity_krw)} sub="자산이 가장 컸을 때" />
      <StatTile
        label="노출"
        value={fmtKRW(data.exposure_krw)}
        sub={data.exposure_pct === null ? NO_EQUITY : `자산의 ${fmtPct(data.exposure_pct)}`}
      />
    </div>
  )
}

const COUNTERS: readonly { key: keyof Counts; label: string; to?: string; urgent?: true }[] = [
  { key: 'runs_today', label: '판단 실행', to: '/decisions' },
  { key: 'entries_today', label: '진입' },
  { key: 'entry_orders_today', label: '진입 주문' },
  { key: 'fills_today', label: '체결', to: '/orders?tab=fills' },
  { key: 'open_positions', label: '보유 종목', to: '/positions' },
  { key: 'open_intents', label: '열린 의도', to: '/orders?tab=intents' },
  { key: 'live_orders', label: '미체결 주문', to: '/orders' },
  { key: 'pending_approvals', label: '승인 대기' },
  { key: 'active_blocks', label: '종목 차단' },
  { key: 'needs_operator_orders', label: '조치할 주문', to: '/orders', urgent: true },
  { key: 'blocking_diffs', label: '차단성 대사 차이', to: '/system?tab=reconcile', urgent: true },
]

export function TodayCard() {
  const { data } = useQuery(q.risk.status())
  if (data === undefined) return null
  return (
    <Card title="오늘 집계">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4 xl:grid-cols-6">
        {COUNTERS.map(({ key, label, to, urgent }) => (
          <Counter key={key} label={label} count={data.counts[key]} to={to} urgent={urgent === true} />
        ))}
      </dl>
    </Card>
  )
}

/** 사람이 풀어야 하는 것은 하나라도 있으면 눈에 띄게 한다. */
function Counter({ label, count, to, urgent }: { label: string; count: number; to?: string; urgent: boolean }) {
  const text = fmtInt(count)
  let value: ReactNode = text
  if (to !== undefined && count > 0) {
    value = (
      <Link to={to} aria-label={`${label} ${text}건 보기`} className="underline decoration-axis underline-offset-4 hover:decoration-ink">
        {text}
      </Link>
    )
  }
  const alarmed = urgent && count > 0
  return (
    <div className={alarmed ? 'tone-critical -mx-1.5 -my-1 rounded-md border px-1.5 py-1' : undefined}>
      <dt className="flex items-center gap-1.5 text-table text-ink-2">
        {alarmed && (
          <span className="inline-flex text-(--tone-ink)">
            <Icon name="alert" />
          </span>
        )}
        {label}
      </dt>
      <dd className="text-title font-bold">{value}</dd>
    </div>
  )
}

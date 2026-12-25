/** 맨 위의 여덟 칸. 윗줄은 돈, 아랫줄은 건수다. 사람이 손대야 하는 칸만 톤으로 도드라지게 한다. */
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import {
  Button,
  EnumChip,
  SignedNumber,
  Skeleton,
  StatTile,
  StatusBadge,
} from '../../components/ui/index.ts'
import { fmtInt, fmtKRW } from '../../lib/format.ts'
import { RECONCILE_OUTCOME_LABEL, RECONCILE_OUTCOME_TONE } from '../../lib/labels.ts'
import { setApprovalTrayOpen } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { IsoDate } from '../../lib/time.ts'
import { Stamp } from './parts.tsx'

const GRID = 'grid grid-cols-2 gap-3 md:grid-cols-4'

const count = (n: number, unit = '건') => `${fmtInt(n)}${unit}`

function TileLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="inline-flex min-h-8 items-center text-ink underline decoration-axis underline-offset-4 hover:decoration-ink"
    >
      {children}
    </Link>
  )
}

/** 계좌에서 온 값의 단서. 온전하면 언제 받은 값인지만 적는다. */
function AccountNote({ account, today }: { account: Schemas['AccountBriefOut'] | null; today: IsoDate }) {
  if (account === null) return '계좌 스냅샷 없음'
  if (!account.complete) return <StatusBadge tone="warning" label="계좌 스냅샷 불완전" />
  return (
    <>
      기준 <Stamp at={account.broker_as_of} today={today} />
    </>
  )
}

/** 총자산의 단서. 자산도 계좌 스냅샷에서 계산한 값이라, 스냅샷이 온전하지 않으면 여기에도 밝힌다. */
function EquityNote({ overview }: { overview: Schemas['OverviewOut'] }) {
  const { account, equity, day_start_equity_krw: start, trade_date: today } = overview
  if (equity === null || account?.complete === false) return <AccountNote account={account} today={today} />
  if (start !== null) return `장 시작 ${fmtKRW(start)}`
  // 오늘 기록한 자산이 아직 없으면 위의 값은 지난번 것이다.
  return (
    <>
      기준 <Stamp at={equity.at} today={today} />
    </>
  )
}

/** 미상 주문은 주문 화면에서, 차단 차이는 대사 화면에서 푼다. */
function AttentionTile({ orders, diffs }: { orders: number; diffs: number }) {
  const total = orders + diffs
  if (total === 0) return <StatTile label="조치 필요" value={count(0)} sub="확인할 일이 없습니다" />
  return (
    <StatTile
      label="조치 필요"
      value={count(total)}
      tone="critical"
      sub={
        <>
          <span className="flex flex-wrap gap-x-3">
            <span>확인할 주문 {count(orders)}</span>
            <span>차단 차이 {count(diffs)}</span>
          </span>
          <span className="flex flex-wrap gap-x-4">
            <TileLink to="/orders">주문 보기</TileLink>
            {diffs > 0 && <TileLink to="/system?tab=reconcile">대사 차이 보기</TileLink>}
          </span>
        </>
      }
    />
  )
}

/** 승인에는 시한이 있다. 승인과 거부는 승인함에서만 한다. */
function ApprovalTile({ pending }: { pending: number }) {
  if (pending === 0) return <StatTile label="승인 대기" value={count(0)} sub="기다리는 요청이 없습니다" />
  return (
    <StatTile
      label="승인 대기"
      value={count(pending)}
      tone="warning"
      sub={
        <Button className="mt-1" onClick={() => setApprovalTrayOpen(true)}>
          승인함 열기
        </Button>
      }
    />
  )
}

export function KpiRow({ overview }: { overview: Schemas['OverviewOut'] }) {
  const { account, equity, counts, day_pnl_krw: pnl, day_pnl_pct: pnlPct } = overview
  return (
    <div className={GRID}>
      <StatTile
        label="총자산"
        value={fmtKRW(equity?.equity_krw ?? account?.equity_krw ?? null)}
        sub={<EquityNote overview={overview} />}
      />
      <StatTile
        label="당일 손익"
        value={<SignedNumber value={pnl} kind="krw" />}
        sub={pnl === null ? '장 시작 자산이 아직 없습니다' : <SignedNumber value={pnlPct} kind="pct" />}
      />
      <StatTile
        label="노출"
        value={fmtKRW(equity?.exposure_krw ?? null)}
        sub={`현금 ${fmtKRW(equity?.cash_krw ?? null)}`}
      />
      <StatTile
        label="주문 가능 금액"
        value={fmtKRW(account?.orderable_krw ?? null)}
        sub={<AccountNote account={account} today={overview.trade_date} />}
      />
      <StatTile label="보유 종목" value={count(counts.open_positions, '종목')} sub={`오늘 진입 ${count(counts.entries_today)}`} />
      <StatTile label="미체결 주문" value={count(counts.live_orders)} sub={`진행 중 의도 ${count(counts.open_intents)}`} />
      <AttentionTile orders={counts.needs_operator_orders} diffs={counts.blocking_diffs} />
      <ApprovalTile pending={counts.pending_approvals} />
    </div>
  )
}

/** 첫 응답을 기다리는 동안에도 같은 자리를 차지해, 값이 왔을 때 아래의 카드가 밀리지 않는다. */
export function KpiSkeleton() {
  return (
    <div className={GRID}>
      {Array.from({ length: 8 }, (_, i) => (
        <div key={i} className="card">
          <Skeleton />
        </div>
      ))}
    </div>
  )
}

/** 마지막 대사의 결과. 위의 숫자들이 브로커의 계좌와 맞는지를 말해 준다. */
export function ReconcileChip({ run, today }: { run: Schemas['ReconcileRunOut'] | null; today: IsoDate }) {
  if (run === null) return <span className="text-table text-ink-2">대사 기록 없음</span>
  return (
    <Link
      to="/system?tab=reconcile"
      className="inline-flex min-h-8 items-center gap-2 text-table text-ink-2 hover:text-ink"
    >
      마지막 대사{' '}
      {run.outcome === null ? (
        <span className="chip tone-info">진행 중</span>
      ) : (
        <EnumChip value={run.outcome} labels={RECONCILE_OUTCOME_LABEL} tones={RECONCILE_OUTCOME_TONE} />
      )}{' '}
      <Stamp at={run.finished_at ?? run.started_at} today={today} />
    </Link>
  )
}

/** 승인함. 어느 화면에서든 셸이 연다. 대기 중인 승인을 급한 순서로 보이고 한 건씩 판정한다. */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import { Banner, Drawer, EmptyState, QueryBoundary } from '../../components/ui/index.ts'
import { isTraderAlive, setApprovalTrayOpen, useRuntime } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { ApprovalCard, type ApprovalCardProps, type Sent } from './ApprovalCard.tsx'
import { bySoonest } from './remaining.ts'

type Approval = Schemas['ApprovalOut']

/** 이 화면이 보낸 판정. 승인 id로 찾는다. */
type SentVerdicts = ReadonlyMap<string, Sent>
type Remember = ApprovalCardProps['remember']

const close = () => setApprovalTrayOpen(false)

const has = (items: readonly Approval[], id: string) => items.some((a) => a.approval_id === id)

export function ApprovalTray() {
  const open = useRuntime((s) => s.approvalTrayOpen)
  // 카드가 아니라 여기서 기억한다. 승인함을 닫거나 목록을 처음부터 다시 읽으면 카드는 사라지지만 보낸 판정은 계속 간다.
  // 다시 그린 카드의 버튼이 살아 있으면 반대 판정이 하나 더 나간다.
  const [sent, setSent] = useState<SentVerdicts>(new Map())
  // 반영된 판정은 목록에서 빠지면 잊는다. 승인 id는 날짜와 차례로 정해지므로, 화면을 켜 둔 채 같은 하루를
  // 새 원장에서 다시 돌리면 같은 id가 또 온다. 읽는 일은 상태 줄과 서랍이 하고 여기서는 그 답만 본다.
  const { data } = useQuery({ ...q.approvals.list('pending', null), enabled: false })
  const unfinished = [...sent].filter(([id, { step }]) => step !== 'applied' || has(data?.items ?? [], id))
  if (unfinished.length < sent.size) setSent(new Map(unfinished))
  const remember: Remember = (id, verdict) =>
    setSent((prev) => {
      const next = new Map(prev)
      if (verdict === null) next.delete(id)
      else next.set(id, verdict)
      return next
    })
  return (
    <Drawer open={open} onClose={close} title="승인함" testId="approval-tray">
      <Tray sent={sent} remember={remember} />
    </Drawer>
  )
}

function Tray({ sent, remember }: { sent: SentVerdicts; remember: Remember }) {
  const query = useQuery(q.approvals.list('pending', null))
  // 판정을 보낸 카드는 목록에서 먼저 빠져도 결말을 읽고 닫을 때까지 자리에 둔다. 다른 곳에서 먼저 처리됐는데
  // 말없이 사라지면 내 판정대로 된 줄 안다.
  const cardsOf = (items: readonly Approval[]) =>
    [...items, ...[...sent.values()].map((s) => s.approval).filter((a) => !has(items, a.approval_id))].sort(bySoonest)
  return (
    <div className="grid gap-4">
      <TraderNote />
      <QueryBoundary
        query={query}
        isEmpty={(data) => cardsOf(data.items).length === 0}
        empty={<EmptyState title="대기 중인 승인이 없습니다" hint="승인이 필요한 의도가 생기면 여기에 나타납니다" />}
      >
        {({ items, next_cursor }) => (
          <div className="grid gap-4">
            <ul className="grid gap-4">
              {cardsOf(items).map((a, i, all) => (
                <li key={a.approval_id}>
                  <ApprovalCard
                    approval={a}
                    listed={has(items, a.approval_id)}
                    sent={sent.get(a.approval_id)}
                    place={all.slice(0, i).map((before) => before.approval_id).join()}
                    remember={remember}
                  />
                </li>
              ))}
            </ul>
            {next_cursor !== null && (
              <Link
                to="/risk?status=pending"
                onClick={close}
                className="w-fit underline decoration-axis underline-offset-4 hover:decoration-ink"
              >
                대기 중인 승인이 더 있습니다 — 승인 이력에서 보기
              </Link>
            )}
          </div>
        )}
      </QueryBoundary>
    </div>
  )
}

/** 상태 줄과 같은 말을 쓴다. 시작하는 중이거나 시뮬레이션이 끝난 것을 고장이라고 하지 않는다. */
function TraderNote() {
  const trader = useRuntime((s) => s.trader)
  if (trader === null || isTraderAlive(trader)) return null
  const what =
    trader.status === 'starting'
      ? '트레이더 시작 중'
      : trader.detail === 'sim_finished'
        ? '시뮬레이션 종료'
        : '트레이더 응답 없음'
  return (
    <Banner tone="warning" role="status" title={`${what} — 판정은 대기열에 들어가며 처리되지 않으면 만료됩니다`} />
  )
}

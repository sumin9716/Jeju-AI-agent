import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  type KeyValueItem,
  KeyValueList,
  QueryBoundary,
  SymbolCell,
} from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtPct, fmtQty } from '../../lib/format.ts'
import {
  APPROVAL_STATUS_LABEL,
  INTENT_STATE_LABEL,
  labelOf,
  NOTIFICATION_STATUS_LABEL,
  RISK_DECISION_LABEL,
  RISK_STAGE_LABEL,
  RULE_OUTCOME_LABEL,
  SIZE_CONSTRAINT_LABEL,
  STATE_REASON_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { SideText, When } from './cells.tsx'
import { APPROVAL_STATUS_TONE, NOTIFICATION_STATUS_TONE, RISK_DECISION_TONE, ruleName, RULE_OUTCOME_TONE } from './terms.ts'

type Rule = Schemas['RuleResultOut']
type Verdict = Schemas['RiskVerdictOut']

const LINK = 'underline decoration-axis underline-offset-4 hover:decoration-ink'

const RULE_COLUMNS: readonly Column<Rule>[] = [
  { id: 'rule', header: '규칙', cell: (r) => <span className="whitespace-nowrap">{ruleName(r.rule_id)}</span> },
  { id: 'outcome', header: '결과', cell: (r) => <EnumChip value={r.outcome} labels={RULE_OUTCOME_LABEL} tones={RULE_OUTCOME_TONE} /> },
  { id: 'observed', header: '관측', cell: (r) => r.observed ?? DASH },
  { id: 'limit', header: '한도', cell: (r) => r.limit ?? DASH },
  { id: 'note', header: '설명', cell: (r) => r.note_ko ?? DASH },
]

export function ApprovalDetail({ id }: { id: string }) {
  const query = useQuery(q.approvals.detail(id))
  const missing = (
    <EmptyState
      title="찾을 수 없습니다"
      hint={
        <>
          <p>다른 원장의 승인이거나 주소가 잘못되었습니다</p>
          <Link to="/risk" className={LINK}>
            승인 이력 보기
          </Link>
        </>
      }
    />
  )
  return (
    <QueryBoundary query={query} missing={missing}>
      {(detail) => (
        <div className="grid gap-6">
          <Request detail={detail} />
          <section>
            <h3 className="mb-2 text-section font-bold">리스크 판정</h3>
            {detail.verdicts.length === 0 && <p className="text-ink-2">판정 기록이 없습니다</p>}
            <div className="grid gap-5">
              {detail.verdicts.map((v) => (
                <VerdictBlock key={`${v.stage} ${v.evaluated_at}`} verdict={v} />
              ))}
            </div>
          </section>
          <section>
            <h3 className="mb-2 text-section font-bold">알림 이력</h3>
            <Notices items={detail.notifications} />
          </section>
        </div>
      )}
    </QueryBoundary>
  )
}

function Request({ detail: { approval, intent } }: { detail: Schemas['ApprovalDetailOut'] }) {
  const items: KeyValueItem[] = [
    { label: '상태', value: <EnumChip value={approval.status} labels={APPROVAL_STATUS_LABEL} tones={APPROVAL_STATUS_TONE} /> },
    { label: '예상 금액', value: fmtKRW(approval.est_cost_krw) },
    { label: '요청', value: <When at={approval.requested_at} /> },
    { label: '만료', value: <When at={approval.expires_at} /> },
    { label: '처리', value: <When at={approval.resolved_at} /> },
    { label: '처리자', value: approval.resolved_by ?? DASH },
    { label: '메모', value: approval.note ?? DASH },
    {
      label: '의도',
      value: (
        <Link to={`/orders/${approval.intent_id}`} className={LINK}>
          {intent === null ? '의도 보기' : `의도 보기(${INTENT_STATE_LABEL[intent.state]})`}
        </Link>
      ),
    },
  ]
  if (approval.run_id !== null) {
    items.push({
      label: '실행',
      value: (
        <Link to={`/decisions/${approval.run_id}`} className={LINK}>
          실행 보기
        </Link>
      ),
    })
  }
  return (
    <section>
      <p className="text-table text-ink-2">승인 {approval.approval_no}번</p>
      <h3 className="mb-2 text-title font-bold">{approval.summary_ko}</h3>
      {intent !== null && (
        <p className="mb-2 flex flex-wrap items-baseline gap-x-3">
          <SymbolCell symbol={intent.symbol} name={intent.name} />
          <span>
            <SideText side={intent.side} /> {fmtQty(intent.qty)}
          </span>
        </p>
      )}
      <KeyValueList items={items} />
    </section>
  )
}

function VerdictBlock({ verdict: v }: { verdict: Verdict }) {
  const items: KeyValueItem[] = [
    { label: '승인 수량', value: fmtQty(v.qty) },
    { label: '수량을 정한 것', value: labelOf(SIZE_CONSTRAINT_LABEL, v.size_binding) },
    { label: '예상 금액', value: fmtKRW(v.est_cost_krw) },
    { label: '예상 비용', value: fmtPct(v.cost_pct) },
    { label: '손절 · 익절', value: `${fmtPct(v.stop_loss_pct)} · ${fmtPct(v.take_profit_pct)}` },
  ]
  if (v.halt_reason !== null) items.push({ label: '거래 정지 사유', value: STATE_REASON_LABEL[v.halt_reason] })
  return (
    <div className="min-w-0">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <h4 className="font-bold">{RISK_STAGE_LABEL[v.stage]}</h4>
        <EnumChip value={v.decision} labels={RISK_DECISION_LABEL} tones={RISK_DECISION_TONE} />
        {v.reason_code !== null && <span className="text-caption">{ruleName(v.reason_code)}</span>}
        {v.requires_approval && <span className="chip">승인 필요</span>}
        <span className="ml-auto text-caption text-ink-2">
          <When at={v.evaluated_at} />
        </span>
      </div>
      <KeyValueList items={items} />
      {/* 고정된 머리글은 카드의 바탕색이다. 서랍의 바탕은 달라서, 표에 제 바탕을 주지 않으면 머리글만 떠 보인다. */}
      <div className="mt-2 overflow-hidden rounded-md bg-surface">
        <DataTable
          caption={`${RISK_STAGE_LABEL[v.stage]} 규칙별 결과`}
          columns={RULE_COLUMNS}
          rows={v.rules}
          rowKey={(r) => r.rule_id}
          maxHeight={280}
        />
      </div>
    </div>
  )
}

/** 텔레그램으로 나간 알림. 본문의 마크업은 해석하지 않으므로 여기서는 보이지 않고 활동 화면에 둔다. */
function Notices({ items }: { items: readonly Schemas['NotificationOut'][] }) {
  if (items.length === 0) return <p className="text-ink-2">보낸 알림이 없습니다</p>
  return (
    <ul className="border-t border-hairline text-table">
      {items.map((n) => (
        <li key={n.id} className="border-b border-hairline py-2">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <code className="font-mono">{n.kind}</code>
            <EnumChip value={n.status} labels={NOTIFICATION_STATUS_LABEL} tones={NOTIFICATION_STATUS_TONE} />
            <span className="ml-auto text-ink-2">
              <When at={n.sent_at ?? n.created_at} />
            </span>
          </div>
          {(n.last_error ?? n.drop_reason) !== null && (
            <p className="mt-1 text-caption text-ink-2">
              시도 {n.attempts}회 · {n.last_error ?? n.drop_reason}
            </p>
          )}
        </li>
      ))}
    </ul>
  )
}

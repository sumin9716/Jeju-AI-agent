import { useState } from 'react'
import { Button, type Column, DataTable, EnumChip } from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtQty } from '../../lib/format.ts'
import {
  labelOf,
  RISK_DECISION_LABEL,
  RISK_STAGE_LABEL,
  RULE_OUTCOME_LABEL,
  SIZE_CONSTRAINT_LABEL,
  STATE_REASON_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { Fact, Facts } from './Facts.tsx'
import { RISK_DECISION_TONE, RULE_OUTCOME_TONE, ruleName } from './terms.ts'

type Rule = Schemas['RuleResultOut']

/** 결과를 바꾸지 않은 규칙. 처음에는 접어 두어 무엇이 걸렸는지 먼저 보이게 한다. */
const isQuiet = (rule: Rule) => rule.outcome === 'PASS' || rule.outcome === 'SKIP'

/** 서버의 설명은 `원인 코드` 또는 `원인 코드: 한국어 문장`이다. 사람이 읽을 문장을 앞세운다. */
function Note({ text }: { text: string | null }) {
  if (text === null) return DASH
  const at = text.indexOf(': ')
  const [code, sentence] = at === -1 ? [text, null] : [text.slice(0, at), text.slice(at + 2)]
  return (
    <>
      {sentence}
      <code className="block font-mono text-caption text-ink-2">{code}</code>
    </>
  )
}

const COLUMNS: readonly Column<Rule>[] = [
  { id: 'rule', header: '규칙', cell: (r) => <span className="whitespace-nowrap">{ruleName(r.rule_id)}</span> },
  {
    id: 'outcome',
    header: '결과',
    cell: (r) => <EnumChip value={r.outcome} labels={RULE_OUTCOME_LABEL} tones={RULE_OUTCOME_TONE} />,
  },
  { id: 'observed', header: '관측', cell: (r) => r.observed ?? DASH },
  { id: 'limit', header: '한도', cell: (r) => r.limit ?? DASH },
  { id: 'note', header: '설명', cell: (r) => <Note text={r.note_ko} /> },
]

/** '규칙 28개: 통과 24 · 조정 1 · 해당 없음 3' */
function tally(rules: readonly Rule[]): string {
  const outcomes = Object.keys(RULE_OUTCOME_LABEL) as Schemas['RuleOutcome'][]
  const parts = outcomes.flatMap((outcome) => {
    const n = rules.filter((r) => r.outcome === outcome).length
    return n === 0 ? [] : [`${RULE_OUTCOME_LABEL[outcome]} ${n}`]
  })
  return `규칙 ${rules.length}개: ${parts.join(' · ')}`
}

function Rules({ rules, caption }: { rules: readonly Rule[]; caption: string }) {
  const [all, setAll] = useState(false)
  if (rules.length === 0) return null
  const shown = all ? rules : rules.filter((r) => !isQuiet(r))
  return (
    <div>
      <div className="flex min-h-8 flex-wrap items-center gap-x-3">
        <span className="text-ink-2 tabular-nums">{tally(rules)}</span>
        {rules.some(isQuiet) && (
          <Button variant="ghost" className="text-table" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? '걸린 규칙만 보기' : '모든 규칙 보기'}
          </Button>
        )}
      </div>
      {shown.length > 0 && <DataTable caption={caption} columns={COLUMNS} rows={shown} rowKey={(r) => r.rule_id} />}
    </div>
  )
}

/** 한 단계의 리스크 판정: 결정과 그것을 정한 규칙. */
export function Verdict({ verdict: v }: { verdict: Schemas['RiskVerdictOut'] }) {
  return (
    <div className="grid grid-cols-1 gap-1">
      <Facts>
        <Fact label="결정">
          <EnumChip value={v.decision} labels={RISK_DECISION_LABEL} tones={RISK_DECISION_TONE} />
        </Fact>
        <Fact label="수량">{fmtQty(v.qty)}</Fact>
        <Fact label="수량을 정한 제약">{v.size_binding && SIZE_CONSTRAINT_LABEL[v.size_binding]}</Fact>
        <Fact label="정한 규칙">{v.reason_code && ruleName(v.reason_code)}</Fact>
        <Fact label="지정가">{v.price_policy && fmtKRW(v.price_policy.limit_price)}</Fact>
        <Fact label="예상 금액">{v.est_cost_krw === null ? null : fmtKRW(v.est_cost_krw)}</Fact>
        <Fact label="거래 중단">{v.halt_reason && labelOf(STATE_REASON_LABEL, v.halt_reason)}</Fact>
      </Facts>
      <Rules rules={v.rules} caption={`${RISK_STAGE_LABEL[v.stage]} 규칙`} />
    </div>
  )
}

/** `감사` 탭: 누가 무엇을 시도했고 허용됐는가. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Card,
  type Column,
  EmptyState,
  EnumChip,
  FilterBar,
  JsonView,
  QueryBoundary,
  Select,
} from '../../components/ui/index.ts'
import { DASH } from '../../lib/format.ts'
import { AUDIT_OUTCOME_LABEL, COMMAND_SOURCE_LABEL } from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryParam } from '../../lib/url.ts'
import { Code, DraftField, ExpandableTable, ListPager, RealClock, When } from './parts.tsx'
import { AUDIT_OUTCOME_TONE, commandLabel, known, optionsOf, withAll } from './terms.ts'

type Audit = Schemas['AuditOut']

const OUTCOME_OPTIONS = optionsOf(AUDIT_OUTCOME_LABEL)

/** 명령의 감사 행위는 `command:<종류>`로 적힌다. */
function actionLabel(action: string): string | null {
  return action.startsWith('command:') ? commandLabel(action.slice('command:'.length)) : null
}

function Action({ code }: { code: string }) {
  const label = actionLabel(code)
  if (label === null) return <Code>{code}</Code>
  return (
    <span className="grid whitespace-nowrap">
      {label}
      {/* 이름이 있으면 좁은 화면에서는 이름만 보인다. */}
      <span className="hidden sm:block">
        <Code>{code}</Code>
      </span>
    </span>
  )
}

/** 무엇을 했고 어떻게 됐는지가 먼저 온다. 좁은 화면에서도 옆으로 밀지 않고 읽힌다. */
const COLUMNS: readonly Column<Audit>[] = [
  {
    id: 'at',
    header: (
      <>
        시각 <RealClock />
      </>
    ),
    cell: (a) => <When at={a.at} />,
  },
  { id: 'action', header: '행위', cell: (a) => <Action code={a.action} /> },
  {
    id: 'outcome',
    header: '결과',
    cell: (a) => <EnumChip value={a.outcome} labels={AUDIT_OUTCOME_LABEL} tones={AUDIT_OUTCOME_TONE} />,
  },
  { id: 'actor', header: '주체', cell: (a) => <Code>{a.actor}</Code> },
  { id: 'source', header: '출처', cell: (a) => <EnumChip value={a.source} labels={COMMAND_SOURCE_LABEL} /> },
  { id: 'target', header: '대상', width: '100%', cell: (a) => <Code>{a.target}</Code> },
  { id: 'ip', header: 'IP', cell: (a) => <Code>{a.ip}</Code> },
  { id: 'command', header: '명령 번호', align: 'right', cell: (a) => a.command_id ?? DASH },
]

export function AuditTab() {
  const [actor, setActor] = useQueryParam('actor', '')
  const [action, setAction] = useQueryParam('action', '')
  const [outcomeParam, setOutcome] = useQueryParam('outcome', '')
  const outcome = known(OUTCOME_OPTIONS, outcomeParam)
  const filter: ListFilter<'/api/audit'> = {
    actor,
    action_prefix: action,
    outcome: outcome === '' ? undefined : outcome,
  }
  const pager = useCursorStack(JSON.stringify(filter))
  const query = useQuery({ ...q.audit.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const active = actor !== '' || action !== '' || outcomeParam !== ''
  // 아직 적용하지 않았거나 거절당한 글자는 주소에 없으므로 칸을 새로 만들어 비운다.
  const [resets, setResets] = useState(0)
  const reset = () => {
    setResets(resets + 1)
    setActor(null)
    setAction(null)
    setOutcome(null)
  }
  return (
    <Card title="감사 기록">
      <FilterBar onReset={active ? reset : undefined}>
        <DraftField key={`actor ${resets}`} label="주체" value={actor} onCommit={setActor} />
        <DraftField
          key={`action ${resets}`}
          label="행위 앞부분"
          value={action}
          onCommit={setAction}
          placeholder="command:"
        />
        <Select
          label="결과"
          value={outcome}
          options={withAll(OUTCOME_OPTIONS)}
          onChange={(v) => setOutcome(v === '' ? null : v)}
        />
      </FilterBar>
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={
          active ? (
            <EmptyState title="조건에 맞는 기록이 없습니다" hint="필터를 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState title="아직 감사 기록이 없습니다" />
          )
        }
      >
        {(data) => (
          <ExpandableTable
            caption="감사 기록"
            columns={COLUMNS}
            rows={data.items}
            rowKey={auditKey}
            rowName={auditName}
            detail={auditDetail}
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={query} />
    </Card>
  )
}

const auditKey = (a: Audit) => a.id
const auditName = (a: Audit) => `감사 기록 ${a.id}`
const auditDetail = (a: Audit) => (
  <div className="grid gap-2">
    <JsonView value={a.detail} />
    {a.user_agent !== null && <p className="text-caption text-ink-2">브라우저: {a.user_agent}</p>}
  </div>
)

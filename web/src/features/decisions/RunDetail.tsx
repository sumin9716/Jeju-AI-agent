import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Banner,
  Button,
  Card,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  Icon,
  KeyValueList,
  PageHeader,
  SymbolCell,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtQty } from '../../lib/format.ts'
import {
  DATA_QUALITY_LABEL,
  DECISION_RECORD_STATUS_LABEL,
  INTENT_PURPOSE_LABEL,
  INTENT_RESULT_LABEL,
  INTENT_STATE_LABEL,
  INTENT_STATE_TONE,
  labelOf,
  MARKET_VIEW_LABEL,
  RUN_KIND_LABEL,
  RUN_STATUS_LABEL,
  SIDE_LABEL,
  SKIP_REASON_LABEL,
} from '../../lib/labels.ts'
import { setApprovalTrayOpen } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtDuration, fmtTimeShort } from '../../lib/time.ts'
import { ItemsTable } from './ItemsTable.tsx'
import { LlmCalls } from './LlmCallPanel.tsx'
import { FallbackChip, Moment, Mono, RunBoundary, RunResult } from './parts.tsx'
import { SnapshotPanel } from './SnapshotPanel.tsx'
import { DATA_QUALITY_TONE, INTENT_RESULT_TONE, intentReason, RUN_STATUS_TONE, RUN_STEP_LABEL } from './terms.ts'

type Run = Schemas['RunOut']
type Intent = Schemas['IntentOut']

/** 실행 한 건. 무엇을 보고(스냅샷) 어떻게 판단해(항목) 무엇이 나갔는지(의도)를 위에서 아래로 잇는다. */
export function RunDetail({ runId }: { runId: string }) {
  const query = useQuery(q.runs.detail(runId))
  const run = query.data?.run
  return (
    <div data-testid="detail-run">
      <Link
        to="/decisions"
        className="mb-1 inline-flex min-h-8 items-center gap-1 text-table text-ink-2 hover:text-ink"
      >
        <span className="inline-flex rotate-180">
          <Icon name="chevron-right" />
        </span>
        목록으로
      </Link>
      <PageHeader
        title={run === undefined ? '판단 실행' : `${fmtDate(run.trade_date)} ${fmtTimeShort(run.started_at)} 판단 실행`}
        subtitle={<Mono text={runId} />}
        actions={
          run !== undefined && (
            <Link to="?view=present" className="btn">
              발표용 보기
            </Link>
          )
        }
      />
      <RunBoundary query={query}>{(detail) => <DetailBody detail={detail} />}</RunBoundary>
    </div>
  )
}

function DetailBody({ detail }: { detail: Schemas['RunDetailOut'] }) {
  const { run, decision, items, intents, llm_calls: calls, approvals_pending: waiting } = detail
  // 판단까지 가지 못한 실행에 빈 표를 늘어놓지 않는다. 사유는 판단 요약 자리가 말한다.
  const decided = decision !== null
  return (
    <div className="flex flex-col gap-4">
      {waiting > 0 && (
        <Banner
          tone="warning"
          title={`승인을 기다리는 의도가 ${fmtInt(waiting)}건 있습니다`}
          action={<Button onClick={() => setApprovalTrayOpen(true)}>승인함 열기</Button>}
        >
          시한 안에 승인하지 않으면 만료되고 주문은 나가지 않습니다.
        </Banner>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        <RunSummary run={run} />
        <DecisionSummary run={run} decision={decision} />
      </div>
      {decided && <ItemsTable items={items} />}
      {(decided || intents.length > 0) && <Intents intents={intents} />}
      {(decided || calls.length > 0) && <LlmCalls calls={calls} />}
      {/* 건너뛴 실행만 스냅샷이 없다는 것을 미리 안다. 나머지는 펼쳤을 때 서버가 답한다. */}
      {run.skip_reason === null && <SnapshotPanel run={run} />}
    </div>
  )
}

/** 단계를 도는 순서로 세운다. 원장은 JSON의 키를 이름순으로 저장해 받은 순서에는 뜻이 없다. 모르는 단계는 뒤에 둔다. */
function stepsOf(timings: Run['timings']): [step: string, ms: number][] {
  const known = Object.keys(RUN_STEP_LABEL)
  const rank = (step: string) => (known.includes(step) ? known.indexOf(step) : known.length)
  return Object.entries(timings).toSorted(([a], [b]) => rank(a) - rank(b))
}

function RunSummary({ run }: { run: Run }) {
  const steps = stepsOf(run.timings)
  return (
    <Card title="실행 요약">
      <KeyValueList
        items={[
          { label: '상태', value: <EnumChip value={run.status} labels={RUN_STATUS_LABEL} tones={RUN_STATUS_TONE} /> },
          { label: '결과', value: <RunResult run={run} /> },
          {
            label: '종류 · 슬롯',
            value: (
              <>
                {RUN_KIND_LABEL[run.kind]} · <span className="font-mono">{run.slot}</span>
              </>
            ),
          },
          { label: '시작', value: <Moment at={run.started_at} /> },
          { label: '종료', value: <Moment at={run.finished_at} /> },
          {
            label: '단계별 소요',
            value:
              steps.length === 0 ? (
                DASH
              ) : (
                <ul className="flex flex-wrap gap-x-4">
                  {steps.map(([step, ms]) => (
                    <li key={step} className="whitespace-nowrap tabular-nums">
                      <span className="text-ink-2">{labelOf(RUN_STEP_LABEL, step)}</span> {fmtDuration(ms)}
                    </li>
                  ))}
                </ul>
              ),
          },
        ]}
      />
      {run.errors.length > 0 && (
        <div className="mt-3">
          <Banner tone="serious" title={`실행 오류 ${fmtInt(run.errors.length)}건`}>
            <ul>
              {run.errors.map((error, i) => (
                <li key={i}>
                  <Mono text={error} />
                </li>
              ))}
            </ul>
          </Banner>
        </div>
      )}
    </Card>
  )
}

function DecisionSummary({ run, decision }: { run: Run; decision: Schemas['DecisionOut'] | null }) {
  if (decision === null) {
    return (
      <Card title="판단 요약">
        <Undecided run={run} />
      </Card>
    )
  }
  return (
    <Card title="판단 요약">
      <p className="mb-2">{decision.summary_ko}</p>
      <KeyValueList
        items={[
          {
            label: '상태',
            value: (
              <span className="inline-flex flex-wrap gap-1">
                <EnumChip value={decision.status} labels={DECISION_RECORD_STATUS_LABEL} />
                {decision.fallback_reason !== null && <FallbackChip reason={decision.fallback_reason} />}
              </span>
            ),
          },
          { label: '모델', value: <Mono text={decision.model_name} /> },
          { label: '시장 관점', value: <EnumChip value={decision.market_view} labels={MARKET_VIEW_LABEL} /> },
          {
            label: '데이터 품질',
            value: <EnumChip value={decision.data_quality} labels={DATA_QUALITY_LABEL} tones={DATA_QUALITY_TONE} />,
          },
          { label: '유효 시한', value: <Moment at={decision.valid_until} /> },
          ...(decision.no_entry_reason_ko === null
            ? []
            : [{ label: '미진입 사유', value: decision.no_entry_reason_ko }]),
        ]}
      />
    </Card>
  )
}

function Undecided({ run }: { run: Run }) {
  if (run.status === 'RUNNING') {
    return <EmptyState title="판단하는 중입니다" hint="끝나면 이 화면이 저절로 채워집니다." />
  }
  if (run.skip_reason !== null) {
    return (
      <EmptyState title="판단하지 않고 넘어간 실행입니다" hint={`사유: ${labelOf(SKIP_REASON_LABEL, run.skip_reason)}`} />
    )
  }
  return <EmptyState title="판단에 이르지 못했습니다" hint="실행 요약의 상태와 오류를 확인하세요." />
}

const INTENT_COLUMNS: readonly Column<Intent>[] = [
  { id: 'symbol', header: '종목', cell: (i) => <SymbolCell symbol={i.symbol} name={i.name} /> },
  { id: 'side', header: '구분', cell: (i) => <EnumChip value={i.side} labels={SIDE_LABEL} /> },
  { id: 'purpose', header: '목적', cell: (i) => <EnumChip value={i.purpose} labels={INTENT_PURPOSE_LABEL} /> },
  {
    id: 'state',
    header: '상태',
    cell: (i) => <EnumChip value={i.state} labels={INTENT_STATE_LABEL} tones={INTENT_STATE_TONE} />,
  },
  { id: 'reason', header: '사유', cell: (i) => <span className="whitespace-nowrap">{intentReason(i.state_reason)}</span> },
  {
    id: 'result',
    header: '결과',
    cell: (i) => <EnumChip value={i.result} labels={INTENT_RESULT_LABEL} tones={INTENT_RESULT_TONE} />,
  },
  { id: 'qty', header: '수량', align: 'right', cell: (i) => fmtQty(i.qty) },
  { id: 'filled', header: '체결 수량', align: 'right', cell: (i) => fmtQty(i.filled_qty) },
  { id: 'amount', header: '체결 금액', align: 'right', cell: (i) => fmtKRW(i.filled_amount_krw) },
]

function Intents({ intents }: { intents: readonly Intent[] }) {
  const navigate = useNavigate()
  return (
    <Card title="주문 의도">
      <DataTable
        caption="이 판단에서 나온 주문 의도"
        columns={INTENT_COLUMNS}
        rows={intents}
        rowKey={(i) => i.intent_id}
        onRowClick={(i) => void navigate(`/orders/${i.intent_id}`)}
        empty={<EmptyState title="이 판단에서 나온 주문 의도가 없습니다" />}
      />
    </Card>
  )
}

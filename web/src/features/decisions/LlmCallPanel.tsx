import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { q } from '../../api/keys.ts'
import {
  Banner,
  Card,
  type Column,
  CopyButton,
  DataTable,
  Dialog,
  EmptyState,
  EnumChip,
  KeyValueList,
  QueryBoundary,
  TextBlock,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtTokens, fmtUsdMicros } from '../../lib/format.ts'
import { DECISION_STATUS_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDuration } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { Moment, Mono, SnapshotText } from './parts.tsx'
import { callTone } from './terms.ts'

type Call = Schemas['LlmCallBriefOut']

const COLUMNS: readonly Column<Call>[] = [
  { id: 'attempt', header: '시도', cell: (c) => <span className="whitespace-nowrap">{fmtInt(c.attempt)}차 시도</span> },
  { id: 'status', header: '상태', cell: (c) => <CallStatus status={c.status} /> },
  { id: 'model', header: '모델', cell: (c) => <OneLine text={c.model_served} /> },
  { id: 'input', header: '입력 토큰', align: 'right', cell: (c) => fmtTokens(c.input_tokens) },
  { id: 'output', header: '출력 토큰', align: 'right', cell: (c) => fmtTokens(c.output_tokens) },
  {
    id: 'cache',
    header: '캐시 읽기 / 쓰기',
    align: 'right',
    cell: (c) => `${fmtTokens(c.cache_read_tokens)} / ${fmtTokens(c.cache_write_tokens)}`,
  },
  { id: 'cost', header: '비용', align: 'right', cell: (c) => fmtUsdMicros(c.cost_usd_micros) },
  { id: 'latency', header: '지연', align: 'right', cell: (c) => fmtDuration(c.latency_ms) },
  { id: 'error', header: '오류 코드', cell: (c) => <OneLine text={c.error_code} /> },
]

function OneLine({ text }: { text: string | null }) {
  return (
    <span className="text-caption whitespace-nowrap">
      <Mono text={text} />
    </span>
  )
}

function CallStatus({ status }: { status: Call['status'] }) {
  return <EnumChip value={status} labels={DECISION_STATUS_LABEL} tones={{ [status]: callTone(status) }} />
}

/** 실행이 부른 모델 호출. 행을 누르면 주고받은 원문을 연다. 고른 호출은 주소에 남아 링크로 나눌 수 있다. */
export function LlmCalls({ calls }: { calls: readonly Call[] }) {
  const [selected, select] = useQueryParam('call', '')
  // 주소의 번호가 이 실행의 호출일 때만 연다. 다른 실행의 원문을 이 화면에 섞어 보이지 않는다.
  const open = calls.find((c) => String(c.id) === selected)
  return (
    <Card title="모델 호출">
      <DataTable
        caption="모델 호출 목록"
        columns={COLUMNS}
        rows={calls}
        rowKey={(c) => c.id}
        onRowClick={(c) => select(String(c.id))}
        empty={<EmptyState title="모델을 부르지 않은 실행입니다" />}
      />
      {open !== undefined && <LlmCallPanel call={open} onClose={() => select(null)} />}
    </Card>
  )
}

function LlmCallPanel({ call, onClose }: { call: Call; onClose: () => void }) {
  const query = useQuery(q.llm.call(call.id))
  return (
    <Dialog open onClose={onClose} size="lg" title={`모델 호출 — ${fmtInt(call.attempt)}차 시도`}>
      <QueryBoundary query={query}>{(full) => <CallDetail call={full} />}</QueryBoundary>
    </Dialog>
  )
}

function CallDetail({ call }: { call: Schemas['LlmCallOut'] }) {
  return (
    <div className="flex flex-col gap-5">
      {(call.error_code !== null || call.error_text !== null) && (
        <Banner tone="serious" title={call.error_text ?? '모델 호출이 실패했습니다'}>
          {call.error_code !== null && <Mono text={call.error_code} />}
        </Banner>
      )}
      <KeyValueList
        columns={2}
        items={[
          { label: '상태', value: <CallStatus status={call.status} /> },
          { label: '제공자', value: call.provider },
          { label: '요청한 모델', value: <Mono text={call.model} /> },
          { label: '응답한 모델', value: <Mono text={call.model_served} /> },
          { label: '시작', value: <Moment at={call.started_at} /> },
          { label: '종료', value: <Moment at={call.finished_at} /> },
          { label: 'HTTP 상태', value: call.http_status ?? DASH },
          { label: '종료 사유', value: <Mono text={call.stop_reason} /> },
          { label: '프롬프트 버전', value: <Mono text={call.prompt_version} /> },
          { label: '스키마 버전', value: <Mono text={call.schema_version} /> },
          { label: '프롬프트 해시', value: <Hash text={call.prompt_sha256} /> },
          { label: '요청 해시', value: <Hash text={call.request_hash} /> },
        ]}
      />
      <Source title="모델의 응답">
        <TextBlock text={call.response_text} />
      </Source>
      <Source title="모델에 준 입력">
        <SnapshotText text={call.user_text} />
      </Source>
      <Source title="시스템 프롬프트">
        <TextBlock text={call.prompt_text} />
      </Source>
    </div>
  )
}

function Source({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="min-w-0">
      <h3 className="mb-1.5 font-bold">{title}</h3>
      {children}
    </section>
  )
}

function Hash({ text }: { text: string | null }) {
  if (text === null) return <>{DASH}</>
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1" title={text}>
      <code className="font-mono">{text.slice(0, 12)}</code>
      <CopyButton text={text} />
    </span>
  )
}

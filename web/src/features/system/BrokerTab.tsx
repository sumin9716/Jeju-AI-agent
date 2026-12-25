/** `브로커` 탭: 호출이 어떻게 끝났고, 응답 모양의 가정과 비용표를 얼마나 믿을 수 있는가. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Card,
  Checkbox,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  FilterBar,
  QueryBoundary,
  StatusBadge,
} from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW } from '../../lib/format.ts'
import {
  DELIVERY_LABEL,
  ENV_LABEL,
  INSTRUMENT_CLASS_LABEL,
  MARKET_LABEL,
  RATE_CONFIDENCE_LABEL,
  RATE_SOURCE_LABEL,
  SETTING_SOURCE_LABEL,
  SIDE_LABEL,
} from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDuration } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { Code, DraftField, ListPager, NameCell, When } from './parts.tsx'
import { DELIVERY_TONE, plainText, RATE_CONFIDENCE_TONE, rateText } from './terms.ts'

type Call = Schemas['BrokerCallOut']
type Switch = Schemas['WireSwitchOut']
type Finding = Schemas['ConformanceFindingOut']
type Fee = Schemas['FeeRateOut']
type Tax = Schemas['TaxRateOut']

const CALL_COLUMNS: readonly Column<Call>[] = [
  { id: 'at', header: '시각', cell: (c) => <When at={c.at} /> },
  { id: 'api', header: 'API', cell: (c) => <Code>{c.api_id}</Code> },
  { id: 'lane', header: '차선', cell: (c) => <Code>{c.lane}</Code> },
  {
    id: 'delivery',
    header: '전달',
    cell: (c) => <EnumChip value={c.delivery} labels={DELIVERY_LABEL} tones={DELIVERY_TONE} />,
  },
  { id: 'http', header: 'HTTP', align: 'right', cell: (c) => c.http_status ?? DASH },
  { id: 'code', header: '응답 코드', cell: (c) => <Code>{c.broker_code}</Code> },
  {
    id: 'error',
    header: '오류',
    cell: (c) =>
      c.error_kind === null ? null : <EnumChip value={c.error_kind} labels={{}} tones={{ [c.error_kind]: 'serious' }} />,
  },
  { id: 'attempt', header: '시도', align: 'right', cell: (c) => `${fmtInt(c.attempt)}회` },
  { id: 'took', header: '걸린 시간', align: 'right', cell: (c) => fmtDuration(c.elapsed_ms) },
  {
    id: 'order',
    header: '주문',
    align: 'right',
    cell: (c) =>
      c.order_id === null ? null : (
        <Link
          to={`/orders?order=${c.order_id}`}
          aria-label={`주문 ${c.order_id}`}
          className="underline decoration-axis underline-offset-4 hover:decoration-ink"
        >
          {c.order_id}
        </Link>
      ),
  },
]

const FINDING_COLUMNS: readonly Column<Finding>[] = [
  { id: 'probe', header: '탐침', cell: (f) => <Code>{f.probe_id}</Code> },
  {
    id: 'passed',
    header: '결과',
    cell: (f) => {
      if (f.passed === null) return <span className="chip tone-neutral">건너뜀</span>
      return <StatusBadge tone={f.passed ? 'good' : 'serious'} label={f.passed ? '통과' : '실패'} />
    },
  },
  { id: 'detail', header: '내용', width: '100%', cell: (f) => <span className="block min-w-48">{f.detail ?? DASH}</span> },
  {
    id: 'suggestion',
    header: '제안',
    cell: (f) =>
      f.suggested_switch === null ? null : (
        <span className="whitespace-nowrap">
          <Code>{`${f.suggested_switch} = ${f.suggested_value ?? ''}`}</Code>
        </span>
      ),
  },
]

interface RateRow {
  confidence: Schemas['RateConfidence']
  source: Schemas['RateSource']
  effective_from: string
  effective_to: string | null
}

/** 수수료와 세금 표에 똑같이 붙는 뒤쪽 세 칸. */
const RATE_TAIL: readonly Column<RateRow>[] = [
  {
    id: 'period',
    header: '유효 기간',
    cell: (r) => (
      <span className="whitespace-nowrap tabular-nums">
        {r.effective_from} ~ {r.effective_to}
      </span>
    ),
  },
  { id: 'source', header: '출처', cell: (r) => <EnumChip value={r.source} labels={RATE_SOURCE_LABEL} /> },
  {
    id: 'confidence',
    header: '신뢰도',
    cell: (r) => <EnumChip value={r.confidence} labels={RATE_CONFIDENCE_LABEL} tones={RATE_CONFIDENCE_TONE} />,
  },
]

const FEE_COLUMNS: readonly Column<Fee>[] = [
  { id: 'class', header: '상품', cell: (f) => INSTRUMENT_CLASS_LABEL[f.instrument_class] },
  { id: 'side', header: '방향', cell: (f) => (f.side === null ? '매수·매도' : SIDE_LABEL[f.side]) },
  { id: 'rate', header: '요율', align: 'right', cell: (f) => <strong>{rateText(f.rate)}</strong> },
  {
    id: 'rounding',
    header: '반올림',
    cell: (f) => (
      <span className="whitespace-nowrap">
        {fmtInt(f.round_unit)}원 단위 <Code>{f.rounding}</Code>
      </span>
    ),
  },
  { id: 'min', header: '최소 수수료', align: 'right', cell: (f) => fmtKRW(f.min_fee_krw) },
  ...RATE_TAIL,
]

const TAX_COLUMNS: readonly Column<Tax>[] = [
  { id: 'class', header: '상품', cell: (t) => INSTRUMENT_CLASS_LABEL[t.instrument_class] },
  { id: 'market', header: '시장', cell: (t) => MARKET_LABEL[t.market] },
  { id: 'rate', header: '세율', align: 'right', cell: (t) => <strong>{rateText(t.rate)}</strong> },
  {
    id: 'rounding',
    header: '반올림',
    cell: (t) => <span className="whitespace-nowrap">{fmtInt(t.round_unit)}원 단위</span>,
  },
  ...RATE_TAIL,
]

export function BrokerTab() {
  return (
    <div className="grid grid-cols-1 gap-4">
      <CallsCard />
      <WireCards />
      <FeeCard />
    </div>
  )
}

const parseOrderId = (text: string) => (/^[1-9]\d{0,14}$/.test(text) ? text : null)

function CallsCard() {
  const [errors, setErrors] = useQueryParam('errors', '')
  const [apiId, setApiId] = useQueryParam('api_id', '')
  const [orderParam, setOrder] = useQueryParam('order_id', '')
  const orderId = parseOrderId(orderParam)
  const filter: ListFilter<'/api/system/broker-calls'> = {
    errors_only: errors === '1',
    api_id: apiId,
    order_id: orderId === null ? null : Number(orderId),
  }
  const pager = useCursorStack(JSON.stringify(filter))
  const calls = useQuery({ ...q.system.brokerCalls(filter, pager.cursor), placeholderData: keepPreviousData })
  const active = errors !== '' || apiId !== '' || orderParam !== ''
  // 아직 적용하지 않았거나 거절당한 글자는 주소에 없으므로 칸을 새로 만들어 비운다.
  const [resets, setResets] = useState(0)
  const reset = () => {
    setResets(resets + 1)
    setErrors(null)
    setApiId(null)
    setOrder(null)
  }
  return (
    <Card title="브로커 호출">
      <FilterBar onReset={active ? reset : undefined}>
        <DraftField
          key={`api ${resets}`}
          label="API"
          value={apiId}
          onCommit={setApiId}
          placeholder="호출 이름"
          size={10}
        />
        <DraftField
          key={`order ${resets}`}
          label="주문 번호"
          value={orderId ?? ''}
          onCommit={setOrder}
          parse={parseOrderId}
          problem="주문 번호는 숫자입니다"
          placeholder="숫자"
          size={10}
        />
        <Checkbox label="오류만" value={errors === '1'} onChange={(on) => setErrors(on ? '1' : null)} />
      </FilterBar>
      <QueryBoundary
        query={calls}
        isEmpty={(data) => data.items.length === 0}
        empty={
          active ? (
            <EmptyState title="조건에 맞는 호출이 없습니다" hint="필터를 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState title="아직 브로커를 부르지 않았습니다" />
          )
        }
      >
        {(data) => (
          <DataTable
            caption="브로커 호출 기록"
            columns={CALL_COLUMNS}
            rows={data.items}
            rowKey={(c) => c.id}
            maxHeight={480}
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={calls} />
    </Card>
  )
}

/** 탐침이 실제 응답을 보고 다른 값을 권했다. */
const differs = (s: Switch) => s.suggested_value !== null && s.suggested_value !== plainText(s.value)

const SWITCH_COLUMNS: readonly Column<Switch>[] = [
  { id: 'name', header: '스위치', width: '50%', cell: (s) => <NameCell item={s} /> },
  { id: 'value', header: '값', cell: (s) => <Code>{s.value === null ? null : plainText(s.value)}</Code> },
  { id: 'source', header: '출처', cell: (s) => <EnumChip value={s.source} labels={SETTING_SOURCE_LABEL} /> },
  {
    id: 'suggested',
    header: '탐침 제안',
    cell: (s) => (
      <span className="flex flex-wrap items-center gap-1.5">
        <Code>{s.suggested_value}</Code>
        {differs(s) && <StatusBadge tone="warning" label="탐침 제안값과 다름" />}
      </span>
    ),
  },
]

function WireCards() {
  const wire = useQuery(q.system.wireAssumptions())
  return (
    <QueryBoundary query={wire}>
      {({ switches, conformance }) => (
        <div className="grid grid-cols-1 gap-4">
          <Card title="와이어 스위치">
            <p className="mb-2 text-table text-ink-2">
              브로커 응답을 어떻게 읽을지 정한 가정입니다. 탐침이 다른 값을 권한 스위치가 위에 옵니다.
            </p>
            <DataTable
              caption="와이어 스위치"
              columns={SWITCH_COLUMNS}
              rows={switches.toSorted((a, b) => Number(differs(b)) - Number(differs(a)))}
              rowKey={(s) => s.name}
              rowTone={(s) => (differs(s) ? 'warning' : undefined)}
              maxHeight={480}
            />
          </Card>
          <ConformanceCard conformance={conformance} />
        </div>
      )}
    </QueryBoundary>
  )
}

function ConformanceCard({ conformance: { env, run, findings } }: { conformance: Schemas['ConformanceOut'] }) {
  return (
    <Card title="적합성 탐침">
      {run === null ? (
        <EmptyState title={`${ENV_LABEL[env]}에서 아직 탐침을 돌리지 않았습니다`} hint="탐침은 서버의 명령줄에서 돌립니다." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <span className="text-table text-ink-2">
              {ENV_LABEL[run.env]} · <When at={run.finished_at} />
            </span>
            <StatusBadge tone="good" label={`통과 ${fmtInt(run.passed)}`} />
            <StatusBadge tone={run.failed > 0 ? 'serious' : 'neutral'} label={`실패 ${fmtInt(run.failed)}`} />
            <StatusBadge tone="neutral" label={`건너뜀 ${fmtInt(run.skipped)}`} />
          </div>
          <DataTable
            caption="적합성 탐침 결과"
            columns={FINDING_COLUMNS}
            rows={findings}
            rowKey={(f) => f.probe_id}
            rowTone={(f) => (f.passed === false ? 'serious' : undefined)}
            maxHeight={480}
          />
        </>
      )}
    </Card>
  )
}

function FeeCard() {
  const schedule = useQuery(q.system.feeSchedule())
  return (
    <Card title="수수료와 세금">
      <QueryBoundary query={schedule}>
        {({ env, fees, taxes }) => (
          <div className="grid grid-cols-1 gap-4">
            <p className="text-table text-ink-2">{ENV_LABEL[env]}에서 손익과 주문 크기를 셈할 때 쓰는 요율입니다.</p>
            <DataTable
              caption="수수료"
              columns={FEE_COLUMNS}
              rows={fees}
              rowKey={(f) => `${f.instrument_class}/${f.side}/${f.effective_from}`}
              empty={<EmptyState title="수수료 요율이 없습니다" />}
            />
            <DataTable
              caption="세금"
              columns={TAX_COLUMNS}
              rows={taxes}
              rowKey={(t) => `${t.instrument_class}/${t.market}/${t.effective_from}`}
              empty={<EmptyState title="세율이 없습니다" />}
            />
          </div>
        )}
      </QueryBoundary>
    </Card>
  )
}

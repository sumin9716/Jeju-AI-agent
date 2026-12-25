/** `상태` 탭: 무엇이 어떤 구성으로 떠 있고, 지금 살아 있는가. */
import { useQuery } from '@tanstack/react-query'
import { q } from '../../api/keys.ts'
import { CommandButton } from '../../commands/index.ts'
import {
  Card,
  type Column,
  CopyButton,
  DataTable,
  EmptyState,
  EnumChip,
  JsonView,
  KeyValueList,
  Meter,
  QueryBoundary,
} from '../../components/ui/index.ts'
import { DASH, fmtBytes, fmtDec, fmtInt } from '../../lib/format.ts'
import {
  ARTIFACT_KIND_LABEL,
  CLOCK_KIND_LABEL,
  COMPONENT_LABEL,
  COMPONENT_STATUS_LABEL,
  COMPONENT_STATUS_TONE,
  ENV_LABEL,
  labelOf,
  TRADING_MODE_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtAge } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'
import { Code, RealClock, When } from './parts.tsx'

type Status = Schemas['SystemStatusOut']
type Heartbeat = Schemas['HeartbeatOut']
type Backup = Schemas['ArtifactOut']

/** 서버가 준 나이(초)를 그대로 읽는다. 화면의 시계로 다시 재지 않는다. */
const ageText = (seconds: number) => fmtAge(0, seconds * 1000)

function heartbeatTone(h: Heartbeat): Tone | undefined {
  if (h.status === 'down') return 'critical'
  return h.stale || h.status === 'degraded' ? 'warning' : undefined
}

const HEARTBEAT_COLUMNS: readonly Column<Heartbeat>[] = [
  {
    id: 'component',
    header: '구성 요소',
    cell: (h) => <span className="font-bold whitespace-nowrap">{labelOf(COMPONENT_LABEL, h.component)}</span>,
  },
  { id: 'process', header: '프로세스', cell: (h) => <Code>{h.process}</Code> },
  {
    id: 'status',
    header: '상태',
    cell: (h) => (
      <span className="inline-flex gap-1">
        <EnumChip value={h.status} labels={COMPONENT_STATUS_LABEL} tones={COMPONENT_STATUS_TONE} />
        {h.stale && <EnumChip value="stale" labels={{ stale: '지연' }} tones={{ stale: 'warning' }} />}
      </span>
    ),
  },
  { id: 'age', header: '마지막 신호', align: 'right', cell: (h) => ageText(h.age_s) },
  {
    id: 'started',
    header: (
      <>
        시작 <RealClock />
      </>
    ),
    cell: (h) => <When at={h.started_at} />,
  },
  {
    id: 'detail',
    header: '상세',
    width: '100%',
    cell: (h) => (
      <div className="min-w-40">
        <JsonView value={h.detail} collapsed />
      </div>
    ),
  },
]

const BACKUP_COLUMNS: readonly Column<Backup>[] = [
  { id: 'at', header: '만든 시각', cell: (b) => <When at={b.created_at} /> },
  { id: 'kind', header: '종류', cell: (b) => <EnumChip value={b.kind} labels={ARTIFACT_KIND_LABEL} /> },
  {
    id: 'path',
    header: '경로',
    width: '100%',
    cell: (b) => (
      <span className="inline-flex flex-wrap items-center gap-1.5">
        <Code>{b.rel_path}</Code>
        {b.deleted_at !== null && <span className="chip tone-neutral">삭제됨</span>}
      </span>
    ),
  },
  { id: 'size', header: '크기', align: 'right', cell: (b) => fmtBytes(b.size_bytes) },
  {
    id: 'hash',
    header: '해시(SHA-256)',
    cell: (b) => (
      <span className="inline-flex items-center gap-1 whitespace-nowrap" title={b.sha256}>
        <Code>{`${b.sha256.slice(0, 12)}…`}</Code>
        <CopyButton text={b.sha256} />
      </span>
    ),
  },
]

export function StatusTab() {
  const status = useQuery(q.system.status())
  return (
    <div className="grid grid-cols-1 gap-4">
      <QueryBoundary query={status}>{(data) => <StatusCards status={data} />}</QueryBoundary>
      <BackupCard />
    </div>
  )
}

function StatusCards({ status }: { status: Status }) {
  const { clock, stream, trader } = status
  return (
    <div className="grid grid-cols-1 gap-4">
      {/* 이 응답의 `as_of`만 벽시계다. 기준 시각은 다른 카드처럼 업무 시계로 적는다. */}
      <Card title="구성" asOf={clock.now}>
        <KeyValueList
          columns={3}
          items={[
            { label: '프로필', value: <Code>{status.profile}</Code> },
            { label: '환경', value: ENV_LABEL[status.env] },
            { label: '모드', value: TRADING_MODE_LABEL[status.trading_mode] },
            {
              label: '트레이더',
              value: (
                <span className="inline-flex flex-wrap items-center gap-x-2">
                  <EnumChip value={trader.status} labels={COMPONENT_STATUS_LABEL} tones={COMPONENT_STATUS_TONE} />
                  {trader.age_s !== null && <span className="text-ink-2">{ageText(trader.age_s)}</span>}
                  <span className="text-ink-2">{trader.detail}</span>
                </span>
              ),
            },
            { label: '계좌', value: <span className="tabular-nums">{status.account_masked ?? DASH}</span> },
            {
              label: '시계',
              value: `${CLOCK_KIND_LABEL[clock.kind]}${clock.speed === null ? '' : ` ×${fmtDec(clock.speed)}`}`,
            },
            ...(clock.kind === 'system' ? [] : [{ label: '실제 시계', value: <When at={status.as_of} /> }]),
            { label: '빌드', value: <Code>{status.build_id}</Code> },
          ]}
        />
      </Card>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card
          title="구성 요소"
          actions={<CommandButton type="notify.test" input={{ path: {}, body: {} }} label="알림 시험 전송" />}
        >
          <DataTable
            caption="구성 요소별 마지막 신호"
            columns={HEARTBEAT_COLUMNS}
            rows={status.heartbeats}
            rowKey={(h) => `${h.process}/${h.component}`}
            rowTone={heartbeatTone}
            empty={<EmptyState title="아직 신호를 보낸 구성 요소가 없습니다" />}
          />
        </Card>
        <Card title="이벤트 스트림">
          <div className="grid grid-cols-1 gap-3">
            <Meter label="대시보드 연결" used={stream.connections} limit={stream.max_connections} unit="개" />
            <KeyValueList
              items={[
                { label: '마지막 이벤트', value: `#${stream.last_event_id}` },
                { label: '보낸 이벤트', value: `${fmtInt(stream.published)}건` },
                { label: '건너뛴 시세', value: `${fmtInt(stream.dropped_lossy)}건` },
                { label: '느려서 끊은 연결', value: `${fmtInt(stream.closed_too_slow)}개` },
              ]}
            />
          </div>
        </Card>
      </div>
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        <Record title="브로커 호출 간격" value={status.broker_limits} />
        <div className="grid grid-cols-1 gap-4">
          <Record title="LLM 차단기" value={status.llm_breaker} />
          <Record title="카나리" value={status.canary} />
          <Record title="개장 확인" value={status.open_confirmed} />
        </div>
      </div>
    </div>
  )
}

/** 트레이더가 적어 둔 상태 문서 하나. 모양은 적은 쪽만 안다. */
function Record({ title, value }: { title: string; value: Schemas['JsonPlain'] }) {
  return (
    <Card title={title}>
      {value === null ? <p className="text-table text-ink-2">아직 기록이 없습니다</p> : <JsonView value={value} />}
    </Card>
  )
}

function BackupCard() {
  const backups = useQuery(q.system.backups())
  return (
    <Card title="백업" actions={<CommandButton type="backup.run" input={{ path: {}, body: {} }} />}>
      <QueryBoundary
        query={backups}
        isEmpty={(data) => data.items.length === 0}
        empty={<EmptyState title="아직 백업이 없습니다" hint="날마다 일일 정비가 만들고, 위의 단추로도 만들 수 있습니다." />}
      >
        {(data) => (
          <>
            <DataTable caption="백업 목록" columns={BACKUP_COLUMNS} rows={data.items} rowKey={(b) => b.id} />
            <p className="mt-2 text-caption text-ink-2">
              백업에는 거래 기록 전체가 들어 있어 화면에서 내려받을 수 없습니다. 서버의 데이터 폴더에서 꺼냅니다.
            </p>
          </>
        )}
      </QueryBoundary>
    </Card>
  )
}

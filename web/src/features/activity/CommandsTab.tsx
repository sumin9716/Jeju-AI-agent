/** `명령` 탭: 사람과 시스템이 보낸 명령이 어디까지 갔고 왜 거절됐는가. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Card,
  ChipToggleGroup,
  type Column,
  EmptyState,
  EnumChip,
  FilterBar,
  JsonView,
  QueryBoundary,
  Select,
} from '../../components/ui/index.ts'
import {
  COMMAND_ERROR_LABEL,
  COMMAND_SOURCE_LABEL,
  COMMAND_STATUS_LABEL,
  COMMAND_STATUS_TONE,
  labelOf,
} from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryList, useQueryParam } from '../../lib/url.ts'
import { Code, ExpandableTable, ListPager, RealClock, When } from './parts.tsx'
import { COMMAND_TYPES, commandLabel, known, optionsOf, withAll } from './terms.ts'

type Command = Schemas['CommandRowOut']

const STATUS_OPTIONS = optionsOf(COMMAND_STATUS_LABEL)
const SOURCE_OPTIONS = optionsOf(COMMAND_SOURCE_LABEL)
const TYPE_OPTIONS = COMMAND_TYPES.map((value) => ({ value, label: commandLabel(value) ?? value }))

const COLUMNS: readonly Column<Command>[] = [
  {
    id: 'created',
    header: (
      <>
        생성 <RealClock />
      </>
    ),
    cell: (c) => <When at={c.created_at} />,
  },
  {
    id: 'command',
    header: '명령',
    cell: (c) => (
      <span className="grid whitespace-nowrap">
        <span className="font-bold">{commandLabel(c.type) ?? c.type}</span>
        <code className="font-mono text-caption text-ink-2">
          {/* 좁은 화면에서는 번호만 남긴다. 상태가 화면 밖으로 밀리지 않는다. */}
          <span className="hidden sm:inline">{c.type} · </span>#{c.command_id}
        </code>
      </span>
    ),
  },
  {
    id: 'status',
    header: '상태',
    cell: (c) => <EnumChip value={c.status} labels={COMMAND_STATUS_LABEL} tones={COMMAND_STATUS_TONE} />,
  },
  { id: 'source', header: '출처', cell: (c) => <EnumChip value={c.source} labels={COMMAND_SOURCE_LABEL} /> },
  { id: 'actor', header: '주체', cell: (c) => <Code>{c.actor}</Code> },
  {
    id: 'error',
    header: '오류',
    width: '100%',
    cell: (c) => (
      <span className="grid min-w-32">
        {c.error_code !== null && <span>{labelOf(COMMAND_ERROR_LABEL, c.error_code)}</span>}
        <span className="text-caption text-ink-2">{c.error_message}</span>
      </span>
    ),
  },
  {
    id: 'finished',
    header: (
      <>
        종료 <RealClock />
      </>
    ),
    cell: (c) => <When at={c.finished_at} />,
  },
]

export function CommandsTab() {
  const [statusParam, setStatuses] = useQueryList('status')
  const [typeParam, setType] = useQueryParam('type', '')
  const [sourceParam, setSource] = useQueryParam('source', '')
  const statuses = STATUS_OPTIONS.map((o) => o.value).filter((v) => statusParam.includes(v))
  const type = known(TYPE_OPTIONS, typeParam)
  const source = known(SOURCE_OPTIONS, sourceParam)
  const filter: ListFilter<'/api/commands'> = {
    statuses,
    types: type === '' ? undefined : [type],
    source: source === '' ? undefined : source,
  }
  const pager = useCursorStack(JSON.stringify(filter))
  const query = useQuery({ ...q.commands.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const active = statusParam.length > 0 || typeParam !== '' || sourceParam !== ''
  const reset = () => {
    setStatuses([])
    setType(null)
    setSource(null)
  }
  return (
    <Card title="명령 기록">
      <FilterBar onReset={active ? reset : undefined}>
        <Select
          label="종류"
          value={type}
          options={withAll(TYPE_OPTIONS)}
          onChange={(v) => setType(v === '' ? null : v)}
        />
        <Select
          label="출처"
          value={source}
          options={withAll(SOURCE_OPTIONS)}
          onChange={(v) => setSource(v === '' ? null : v)}
        />
        <ChipToggleGroup label="상태" options={STATUS_OPTIONS} values={statuses} onChange={setStatuses} />
      </FilterBar>
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={
          active ? (
            <EmptyState title="조건에 맞는 명령이 없습니다" hint="필터를 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState title="아직 보낸 명령이 없습니다" />
          )
        }
      >
        {(data) => (
          <ExpandableTable
            caption="명령 기록"
            columns={COLUMNS}
            rows={data.items}
            rowKey={commandKey}
            rowName={commandName}
            detail={commandDetail}
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={query} />
    </Card>
  )
}

const commandKey = (c: Command) => c.command_id
const commandName = (c: Command) => `${commandLabel(c.type) ?? c.type} ${c.command_id}`
const commandDetail = (c: Command) => (
  <div className="grid gap-3 md:grid-cols-2">
    <div className="min-w-0">
      <h3 className="mb-1 text-ink-2">요청</h3>
      <JsonView value={c.payload} />
    </div>
    <div className="min-w-0">
      <h3 className="mb-1 text-ink-2">결과</h3>
      <JsonView value={c.result} />
    </div>
  </div>
)

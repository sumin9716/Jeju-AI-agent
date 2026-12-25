/** `이벤트` 탭: 원장에 적힌 일을 최신부터 본다. 첫 쪽에는 스트림으로 받은 것을 이어 붙인다. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Button,
  Card,
  ChipToggleGroup,
  type Column,
  DateField,
  EmptyState,
  EnumChip,
  FilterBar,
  JsonView,
  QueryBoundary,
  Select,
  SymbolCell,
} from '../../components/ui/index.ts'
import { ACTIVITY_BUFFER_SIZE } from '../../config.ts'
import { fmtInt } from '../../lib/format.ts'
import { labelOf, SEVERITY_LABEL, SEVERITY_TONE, TOPIC_LABEL } from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import { useRuntime } from '../../lib/runtime.ts'
import type { Tone } from '../../lib/toast.ts'
import { useQueryList, useQueryParam } from '../../lib/url.ts'
import { TOPICS, useLiveEvents } from '../../sse/index.ts'
import {
  countMissed,
  type Event,
  type EventFilter,
  mergeLive,
  type Pause,
  pauseAt,
  SEVERITIES,
  subjectLink,
} from './mergeLive.ts'
import { Code, DraftField, ExpandableTable, ListPager, When } from './parts.tsx'
import { known, knownDate, withAll } from './terms.ts'

const NONE: readonly Event[] = []
const TOPIC_OPTIONS = TOPICS.map((value) => ({ value: String(value), label: labelOf(TOPIC_LABEL, value) }))
/** 가장 낮은 단계부터 보는 것은 조건이 없는 것과 같다. */
const SEVERITY_OPTIONS = SEVERITIES.filter((s) => s !== 'debug').map((value) => ({
  value,
  label: SEVERITY_LABEL[value],
}))

const COLUMNS: readonly Column<Event>[] = [
  {
    id: 'at',
    header: '시각·토픽',
    cell: (e) => (
      <span className="grid">
        <When at={e.ts} />
        <span className="text-caption whitespace-nowrap text-ink-2">{labelOf(TOPIC_LABEL, e.topic)}</span>
      </span>
    ),
  },
  {
    id: 'severity',
    header: '심각도',
    cell: (e) => <EnumChip value={e.severity} labels={SEVERITY_LABEL} tones={SEVERITY_TONE} />,
  },
  {
    id: 'summary',
    header: '내용·대상',
    width: '100%',
    cell: (e) => (
      <span className="grid min-w-28 wrap-anywhere">
        <span>{e.summary_ko}</span>
        <span className="flex flex-wrap items-baseline gap-x-3 text-caption">
          <EventType type={e.type} />
          <Target event={e} />
        </span>
      </span>
    ),
  },
]

/** 좁은 칸에서는 단어 가운데가 아니라 점에서 줄이 바뀌게 한다. */
function EventType({ type }: { type: string }) {
  const [topic, ...rest] = type.split('.')
  return (
    <code className="font-mono text-ink-2">
      {topic}
      {rest.length > 0 && (
        <>
          .<wbr />
          {rest.join('.')}
        </>
      )}
    </code>
  )
}

/** 이벤트가 말하는 종목과 대상. 갈 화면이 없는 대상은 글자로만 보인다. */
function Target({ event }: { event: Event }) {
  const { symbol, subject } = event
  const link = subjectLink(event)
  return (
    <>
      {symbol !== null && <SymbolCell symbol={symbol} to={`/market/${symbol}`} />}
      {link !== null && (
        <Link to={link.to} className="underline decoration-axis underline-offset-4 hover:decoration-ink">
          {link.text}
        </Link>
      )}
      {/* 종목 자체가 대상이면 앞에 이미 있다. */}
      {link === null && subject !== null && subject !== symbol && <Code>{subject}</Code>}
    </>
  )
}

const eventTone = (e: Event): Tone | undefined =>
  e.severity === 'error' || e.severity === 'critical' ? SEVERITY_TONE[e.severity] : undefined

const parseSymbol = (text: string) => (/^[0-9A-Z]{6}$/.test(text.toUpperCase()) ? text.toUpperCase() : null)

function useEventFilter() {
  const [topicParam, setTopics] = useQueryList('topics')
  const [severityParam, setSeverity] = useQueryParam('severity', '')
  const [symbolParam, setSymbol] = useQueryParam('symbol', '')
  const [dateParam, setDate] = useQueryParam('date', '')
  const topics = TOPIC_OPTIONS.map((o) => o.value).filter((topic) => topicParam.includes(topic))
  const severity = known(SEVERITY_OPTIONS, severityParam)
  const symbol = parseSymbol(symbolParam) ?? ''
  const date = knownDate(dateParam)
  const filter: EventFilter = {
    topics,
    severity: severity === '' ? undefined : severity,
    symbol,
    trade_date: date,
  }
  return {
    filter,
    values: { topics, severity, symbol, date },
    set: { topics: setTopics, severity: setSeverity, symbol: setSymbol, date: setDate },
    active: topicParam.length > 0 || severityParam !== '' || symbolParam !== '' || dateParam !== '',
  }
}

export function EventsTab() {
  const { filter, values, set, active } = useEventFilter()
  const pager = useCursorStack(JSON.stringify(filter))
  const query = useQuery({ ...q.events.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const live = useLiveEvents()
  const firstPage = pager.cursor === null
  useOverflowRefetch(live, query, firstPage)

  const list = query.data?.items ?? NONE
  // 다른 조건의 목록을 흐리게 남겨 둔 동안에는 이어 붙이지 않는다.
  const merged = firstPage && !query.isPlaceholderData ? mergeLive(live, list, filter) : list

  const view = JSON.stringify([filter, pager.cursor])
  const [pause, setPause] = useState<Pause | null>(null)
  // 스트림이 `reset`되어 다시 읽는 동안에는 견줄 목록이 없다. 새 목록이 와야 이어 셀지 풀지 안다.
  const counted = pause === null || query.data === undefined ? pause : countMissed(pause, view, merged)
  if (counted !== pause) setPause(counted)
  const paused = counted !== null
  const rows = counted?.rows ?? merged

  const [topicsOpen, setTopicsOpen] = useState(false)
  // 아직 적용하지 않았거나 거절당한 글자는 주소에 없으므로 칸을 새로 만들어 비운다.
  const [resets, setResets] = useState(0)
  const reset = () => {
    setResets(resets + 1)
    set.topics([])
    set.severity(null)
    set.symbol(null)
    set.date(null)
  }
  return (
    <Card
      title="이벤트"
      actions={
        <>
          {counted === null ? (
            <Feed firstPage={firstPage} />
          ) : (
            <span className="chip tone-warning">새 이벤트 {fmtInt(counted.missed)}건</span>
          )}
          <Button
            data-testid="events-pause"
            aria-pressed={paused}
            variant={paused ? 'primary' : 'default'}
            icon={paused ? 'play' : 'pause'}
            disabled={!firstPage || query.data === undefined || query.isPlaceholderData}
            title={firstPage ? undefined : '지난 쪽에는 새 이벤트가 붙지 않습니다'}
            onClick={() => setPause(paused ? null : pauseAt(view, merged))}
          >
            목록 일시정지
          </Button>
        </>
      }
    >
      <FilterBar onReset={active ? reset : undefined}>
        <Select
          label="최소 심각도"
          value={values.severity}
          options={withAll(SEVERITY_OPTIONS)}
          onChange={(v) => set.severity(v === '' ? null : v)}
        />
        <DraftField
          key={resets}
          label="종목 코드"
          value={values.symbol}
          onCommit={set.symbol}
          parse={parseSymbol}
          problem="6자리 종목 코드를 적으세요"
          placeholder="6자리"
          size={10}
        />
        <DateField label="거래일" value={values.date} onChange={(v) => set.date(v === '' ? null : v)} />
        {/* 좁은 화면에서는 토픽 단추들이 목록을 밀어내므로 접어 둔다. */}
        <Button
          className="sm:hidden"
          icon="chevron-down"
          aria-expanded={topicsOpen}
          onClick={() => setTopicsOpen(!topicsOpen)}
        >
          토픽 {values.topics.length === 0 ? '전체' : `${values.topics.length}개`}
        </Button>
      </FilterBar>
      <div className={topicsOpen ? 'mb-3' : 'mb-3 max-sm:hidden'}>
        <ChipToggleGroup label="토픽" options={TOPIC_OPTIONS} values={values.topics} onChange={set.topics} />
      </div>
      <QueryBoundary
        query={query}
        isEmpty={() => rows.length === 0}
        empty={
          active ? (
            <EmptyState title="조건에 맞는 이벤트가 없습니다" hint="필터를 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState title="아직 이벤트가 없습니다" hint="트레이더가 움직이기 시작하면 여기에 이어서 나타납니다." />
          )
        }
      >
        {() => (
          <ExpandableTable
            caption="이벤트 목록"
            columns={COLUMNS}
            rows={rows}
            rowKey={eventKey}
            rowName={eventName}
            detail={eventDetail}
            rowTone={eventTone}
            rowTestId="event-row"
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={query} />
    </Card>
  )
}

const eventKey = (e: Event) => e.id
const eventName = (e: Event) => `이벤트 ${e.id}`
const eventDetail = (e: Event) => <JsonView value={e.payload} />

/** 지금 보는 목록에 새 이벤트가 저절로 붙는가. */
function Feed({ firstPage }: { firstPage: boolean }) {
  const { phase, attempt } = useRuntime((s) => s.stream)
  if (!firstPage) return <span className="chip tone-neutral">지난 기록</span>
  if (phase === 'live') return <EnumChip value="live" labels={{ live: '실시간' }} tones={{ live: 'good' }} />
  // 처음 붙는 동안은 끊긴 것이 아니다.
  if (attempt === 0 && (phase === 'idle' || phase === 'connecting')) {
    return <span className="chip tone-neutral">연결 중</span>
  }
  return <EnumChip value="down" labels={{ down: '실시간 끊김' }} tones={{ down: 'warning' }} />
}

/**
 * 이벤트가 몰려 실시간 버퍼가 넘치면 목록과 버퍼 사이의 이벤트가 빠진다. 다음 폴링을 기다리지 않고
 * 목록을 다시 읽어 이어지게 한다.
 */
function useOverflowRefetch(
  live: readonly Event[],
  { dataUpdatedAt, refetch }: { dataUpdatedAt: number; refetch: (o: { cancelRefetch: boolean }) => Promise<unknown> },
  enabled: boolean,
): void {
  const read = useRef({ at: 0, newest: 0 })
  useEffect(() => {
    if (!enabled || dataUpdatedAt === 0) return
    if (read.current.at !== dataUpdatedAt) read.current = { at: dataUpdatedAt, newest: live[0]?.id ?? 0 }
    const oldest = live.at(-1)?.id ?? 0
    if (live.length >= ACTIVITY_BUFFER_SIZE && oldest > read.current.newest + 1) void refetch({ cancelRefetch: false })
  }, [enabled, live, dataUpdatedAt, refetch])
}

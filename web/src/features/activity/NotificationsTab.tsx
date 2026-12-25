/** `알림` 탭: 텔레그램으로 무엇을 보냈고, 못 보낸 것은 왜인가. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { type ListFilter, q } from '../../api/keys.ts'
import {
  Card,
  ChipToggleGroup,
  type Column,
  EmptyState,
  EnumChip,
  FilterBar,
  QueryBoundary,
  TextBlock,
} from '../../components/ui/index.ts'
import { fmtInt } from '../../lib/format.ts'
import { NOTIFICATION_STATUS_LABEL } from '../../lib/labels.ts'
import { useCursorStack } from '../../lib/pager.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useQueryList, useQueryParam } from '../../lib/url.ts'
import { Code, DraftField, ExpandableTable, ListPager, When } from './parts.tsx'
import { NOTIFICATION_STATUS_TONE, optionsOf } from './terms.ts'

type Notification = Schemas['NotificationOut']

const STATUS_OPTIONS = optionsOf(NOTIFICATION_STATUS_LABEL)

const COLUMNS: readonly Column<Notification>[] = [
  { id: 'created', header: '생성', cell: (n) => <When at={n.created_at} /> },
  { id: 'kind', header: '종류', cell: (n) => <Code>{n.kind}</Code> },
  {
    id: 'status',
    header: '상태',
    cell: (n) => <EnumChip value={n.status} labels={NOTIFICATION_STATUS_LABEL} tones={NOTIFICATION_STATUS_TONE} />,
  },
  { id: 'attempts', header: '시도', align: 'right', cell: (n) => `${fmtInt(n.attempts)}회` },
  { id: 'sent', header: '전송', cell: (n) => <When at={n.sent_at} /> },
  {
    id: 'reason',
    header: '오류·버림 사유',
    width: '100%',
    cell: (n) => (
      <span className="grid min-w-32">
        {n.drop_reason !== null && <Code>{n.drop_reason}</Code>}
        <span>{n.last_error}</span>
      </span>
    ),
  },
  { id: 'approval', header: '승인', cell: (n) => <Code>{n.approval_id}</Code> },
]

export function NotificationsTab() {
  const [statusParam, setStatuses] = useQueryList('notify_status')
  const [kind, setKind] = useQueryParam('kind', '')
  const statuses = STATUS_OPTIONS.map((o) => o.value).filter((v) => statusParam.includes(v))
  const filter: ListFilter<'/api/notifications'> = { statuses, kind }
  const pager = useCursorStack(JSON.stringify(filter))
  const query = useQuery({ ...q.notifications.list(filter, pager.cursor), placeholderData: keepPreviousData })
  const active = statusParam.length > 0 || kind !== ''
  // 아직 적용하지 않았거나 거절당한 글자는 주소에 없으므로 칸을 새로 만들어 비운다.
  const [resets, setResets] = useState(0)
  const reset = () => {
    setResets(resets + 1)
    setStatuses([])
    setKind(null)
  }
  return (
    <Card title="알림 기록">
      <FilterBar onReset={active ? reset : undefined}>
        <DraftField key={resets} label="종류" value={kind} onCommit={setKind} placeholder="fill.recorded" />
        <ChipToggleGroup label="상태" options={STATUS_OPTIONS} values={statuses} onChange={setStatuses} />
      </FilterBar>
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={
          active ? (
            <EmptyState title="조건에 맞는 알림이 없습니다" hint="필터를 바꾸거나 초기화해 보세요." />
          ) : (
            <EmptyState title="아직 보낸 알림이 없습니다" hint="텔레그램을 설정하지 않았으면 알림을 만들지 않습니다." />
          )
        }
      >
        {(data) => (
          <ExpandableTable
            caption="알림 기록"
            columns={COLUMNS}
            rows={data.items}
            rowKey={notificationKey}
            rowName={notificationName}
            detail={notificationDetail}
          />
        )}
      </QueryBoundary>
      <ListPager pager={pager} query={query} />
    </Card>
  )
}

const notificationKey = (n: Notification) => n.id
const notificationName = (n: Notification) => `알림 ${n.id}`
/** 텔레그램에 보낸 글자 그대로다. 태그도 글자로 보인다. */
const notificationDetail = (n: Notification) => <TextBlock text={n.text_html} />

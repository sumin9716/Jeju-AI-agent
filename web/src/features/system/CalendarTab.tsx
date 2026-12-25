/** `캘린더` 탭: 어느 날 언제 장이 열리는가. 오늘과 앞날만 고칠 수 있다. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { memo, useState } from 'react'
import { q } from '../../api/keys.ts'
import {
  Button,
  Card,
  Checkbox,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  FilterBar,
  QueryBoundary,
  Select,
} from '../../components/ui/index.ts'
import { useServerClock, wallNowMs } from '../../lib/clock.ts'
import { DASH } from '../../lib/format.ts'
import { CALENDAR_STATUS_LABEL, DAY_KIND_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, type IsoDate, kstDateOf } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { CalendarDayDialog } from './CalendarDayDialog.tsx'
import { CALENDAR_STATUS_TONE } from './terms.ts'

type Day = Schemas['MarketDayOut']

/** 평일의 정규 개장도 주말도 아닌 날. */
const isSpecial = (day: Day) => day.kind !== 'normal' && day.kind !== 'weekend'

export function CalendarTab() {
  const { tradeDate } = useServerClock()
  const [param, setParam] = useQueryParam('year', '')
  // 첫 틱 전에는 벽시계의 해를 보이다가 서버의 거래일을 알면 그 해로 옮긴다.
  const year = /^20\d{2}$/.test(param) ? Number(param) : Number((tradeDate ?? kstDateOf(wallNowMs())).slice(0, 4))
  return <YearCard year={year} today={tradeDate} onYear={setParam} />
}

/** 서버 시계의 틱마다 한 해치 표를 다시 그리지 않는다. */
const YearCard = memo(function YearCard({
  year,
  today,
  onYear,
}: {
  year: number
  today: IsoDate | null
  onYear: (year: string) => void
}) {
  const calendar = useQuery({ ...q.market.calendar(year), placeholderData: keepPreviousData })
  const [special, setSpecial] = useQueryParam('special', '1')
  const specialOnly = special !== '0'
  const [editing, setEditing] = useState<Day | null>(null)

  const columns: readonly Column<Day>[] = [
    {
      id: 'date',
      header: '날짜',
      cell: (day) => (
        <span className="inline-flex items-center gap-1.5 whitespace-nowrap tabular-nums">
          <time dateTime={day.date}>{fmtDate(day.date)}</time>
          {day.date === today && <span className="chip tone-info">오늘</span>}
        </span>
      ),
    },
    {
      id: 'open',
      header: '개장',
      cell: (day) => <span className={`chip tone-${day.is_open ? 'good' : 'neutral'}`}>{day.is_open ? '개장' : '휴장'}</span>,
    },
    { id: 'kind', header: '구분', cell: (day) => <span className="whitespace-nowrap">{DAY_KIND_LABEL[day.kind]}</span> },
    {
      id: 'hours',
      header: '장 시간',
      cell: (day) => (
        <span className="whitespace-nowrap tabular-nums">
          {day.open_time === null || day.close_time === null ? DASH : `${day.open_time} ~ ${day.close_time}`}
        </span>
      ),
    },
    { id: 'note', header: '메모', width: '100%', cell: (day) => day.note },
    {
      id: 'edit',
      header: <span className="sr-only">명령</span>,
      align: 'right',
      // 지난 날은 서버가 고치지 않는다.
      cell: (day) =>
        (today === null || day.date >= today) && (
          <Button size="sm" aria-label={`${fmtDate(day.date)} 수정`} onClick={() => setEditing(day)}>
            수정
          </Button>
        ),
    },
  ]

  const years = calendar.data?.years ?? []
  const options = years.map((y) => ({
    value: String(y.year),
    label: `${y.year}년 (${CALENDAR_STATUS_LABEL[y.status]})`,
  }))
  if (!years.some((y) => y.year === year)) options.unshift({ value: String(year), label: `${year}년` })

  return (
    <Card title="거래일 캘린더">
      <FilterBar>
        <Select label="연도" value={String(year)} options={options} onChange={onYear} />
        <Checkbox label="특이일만" value={specialOnly} onChange={(on) => setSpecial(on ? null : '0')} />
      </FilterBar>
      <QueryBoundary
        query={calendar}
        isEmpty={(data) => data.items.length === 0}
        empty={
          <EmptyState
            title="이 해의 캘린더가 없습니다"
            hint="캘린더가 없는 해에는 거래하지 않습니다. 서버의 명령줄에서 그 해의 자료를 넣으세요."
          />
        }
      >
        {(data) => (
          <>
            {data.status !== null && <YearStatus status={data.status} />}
            <DataTable
              caption={`${data.year}년 거래일`}
              columns={columns}
              rows={specialOnly ? data.items.filter(isSpecial) : data.items}
              rowKey={(day) => day.date}
              maxHeight={560}
              empty={<EmptyState title="특이일이 없습니다" />}
            />
          </>
        )}
      </QueryBoundary>
      {/* 목록 밖에 둔다. 스트림이 다시 맞춰지면 목록은 비웠다 다시 읽는데, 그때 치던 값이 사라지면 안 된다. */}
      {editing !== null && (
        <CalendarDayDialog
          day={editing}
          regular={calendar.data?.items.find((day) => day.kind === 'normal') ?? null}
          onClose={() => setEditing(null)}
        />
      )}
    </Card>
  )
})

/** 그 해의 자료를 어디까지 믿을 수 있는가. */
function YearStatus({ status }: { status: Schemas['CalendarYearOut'] }) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-table text-ink-2">
      <EnumChip value={status.status} labels={CALENDAR_STATUS_LABEL} tones={CALENDAR_STATUS_TONE} />
      <span>출처: {status.source}</span>
      <span className="tabular-nums">확인한 날: {fmtDate(status.verified_on)}</span>
    </div>
  )
}

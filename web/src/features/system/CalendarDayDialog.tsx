/** 하루의 개장 여부와 장 시간을 고친다. */
import { useState } from 'react'
import { CommandDialog } from '../../commands/index.ts'
import { SegmentedControl, Select, TextField } from '../../components/ui/index.ts'
import { DAY_KIND_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate } from '../../lib/time.ts'

type Day = Schemas['MarketDayOut']
type Kind = Schemas['DayKind']

/** 구분마다 개장 여부가 정해져 있다. 서버는 둘이 어긋난 값을 받지 않는다. */
const KINDS = {
  open: ['normal', 'late_open', 'early_close', 'special'],
  closed: ['holiday', 'year_end_closed', 'manual_closed', 'weekend'],
} as const satisfies Record<string, readonly Kind[]>

const OPEN_OPTIONS = [
  { value: 'open', label: '개장' },
  { value: 'closed', label: '휴장' },
] as const

const TIME = /^([01]\d|2[0-3]):[0-5]\d$/

/** `regular`는 그 해의 평범한 개장일이다. 휴장일을 개장으로 바꿀 때 장 시간의 처음 값으로 쓴다. */
export function CalendarDayDialog({
  day,
  regular,
  onClose,
}: {
  day: Day
  regular: Day | null
  onClose: () => void
}) {
  const [mode, setMode] = useState<keyof typeof KINDS>(day.is_open ? 'open' : 'closed')
  const [kind, setKind] = useState<Kind>(day.kind)
  const [openTime, setOpenTime] = useState(day.open_time ?? regular?.open_time ?? '')
  const [closeTime, setCloseTime] = useState(day.close_time ?? regular?.close_time ?? '')
  const [note, setNote] = useState(day.note ?? '')

  const changeMode = (next: keyof typeof KINDS) => {
    setMode(next)
    const kept = (KINDS[next] as readonly Kind[]).includes(day.kind)
    setKind(kept ? day.kind : next === 'open' ? 'special' : 'manual_closed')
  }

  const isOpen = mode === 'open'
  const openError = TIME.test(openTime) ? undefined : '09:00처럼 적으세요'
  const closeError = !TIME.test(closeTime)
    ? '15:30처럼 적으세요'
    : openError === undefined && closeTime <= openTime
      ? '개장보다 늦어야 합니다'
      : undefined
  const valid = !isOpen || (openError === undefined && closeError === undefined)
  return (
    <CommandDialog
      type="calendar.set_day"
      open
      onClose={onClose}
      title={`거래일 수정: ${fmtDate(day.date)}`}
      lines={['오늘 이후의 일정과 장 판단에 바로 반영됩니다']}
      input={
        valid
          ? {
              path: { date: day.date },
              body: {
                is_open: isOpen,
                kind,
                open_time: isOpen ? openTime : null,
                close_time: isOpen ? closeTime : null,
                note: note.trim() === '' ? null : note.trim(),
              },
            }
          : null
      }
    >
      <SegmentedControl label="개장 여부" options={OPEN_OPTIONS} value={mode} onChange={changeMode} />
      <Select
        label="구분"
        value={kind}
        options={KINDS[mode].map((value) => ({ value, label: DAY_KIND_LABEL[value] }))}
        onChange={setKind}
      />
      {isOpen && (
        <div className="grid grid-cols-2 gap-3">
          <TextField label="개장 시각" value={openTime} onChange={setOpenTime} error={openError} maxLength={5} />
          <TextField label="마감 시각" value={closeTime} onChange={setCloseTime} error={closeError} maxLength={5} />
        </div>
      )}
      <TextField label="메모(선택)" value={note} onChange={setNote} maxLength={200} />
    </CommandDialog>
  )
}

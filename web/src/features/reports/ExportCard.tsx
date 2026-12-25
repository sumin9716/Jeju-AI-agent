import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { q } from '../../api/keys.ts'
import { CommandButton } from '../../commands/index.ts'
import { Card, DateField } from '../../components/ui/index.ts'
import { useServerClock } from '../../lib/clock.ts'
import { VALIDATION_TYPE_LABEL } from '../../lib/labels.ts'

/** 기본 기간에 담는 거래일 수. */
const RECENT_DAYS = 5

/** 기간을 골라 리포트와 표를 파일로 내보낸다. 처음에는 최근 5거래일이 골라져 있다. */
export function ExportCard() {
  const { data } = useQuery(q.reports.list())
  const { tradeDate } = useServerClock()
  // 손대지 않은 칸은 null로 두어, 목록이 늦게 오거나 하루가 더해지면 기본값이 따라 움직이게 한다.
  const [from, setFrom] = useState<string | null>(null)
  const [to, setTo] = useState<string | null>(null)

  const recent = (data?.items ?? []).map((report) => report.trade_date).toSorted().slice(-RECENT_DAYS)
  const date_from = from ?? recent[0] ?? tradeDate ?? ''
  const date_to = to ?? recent.at(-1) ?? tradeDate ?? ''
  const missing = date_from === '' || date_to === ''
  const inverted = !missing && date_from > date_to

  return (
    <Card title="기간 내보내기">
      <div className="flex flex-wrap items-start gap-3">
        <DateField label="시작일" value={date_from} max={date_to === '' ? undefined : date_to} onChange={setFrom} />
        <DateField
          label="종료일"
          value={date_to}
          min={date_from === '' ? undefined : date_from}
          onChange={setTo}
          error={inverted ? VALIDATION_TYPE_LABEL.range_inverted : undefined}
        />
        {/* 입력 칸의 라벨 높이만큼 내려 단추를 칸과 같은 줄에 맞춘다. 좁은 화면에서는 단추가 다음 줄로 간다. */}
        <div className="sm:pt-6">
          <CommandButton
            type="report.export"
            input={{ path: {}, body: { date_from, date_to } }}
            label="내보내기"
            disabled={missing || inverted}
            disabledReason={missing ? '기간을 고르세요' : VALIDATION_TYPE_LABEL.range_inverted}
          />
        </div>
        <p className="basis-full text-table text-ink-2 lg:max-w-md lg:basis-auto lg:pt-6">
          양 끝 날을 포함해 날마다 리포트(MD)와 주문·체결·판단 표(CSV)를 만듭니다. 끝나면 아래 목록에 나타납니다.
        </p>
      </div>
    </Card>
  )
}

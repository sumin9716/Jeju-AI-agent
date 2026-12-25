import type { ReactNode } from 'react'
import type { Tone } from '../../lib/toast.ts'
import { cx } from './cx.ts'
import { ToneIcon } from './ToneIcon.tsx'

export interface StatTileProps {
  label: ReactNode
  value: ReactNode
  sub?: ReactNode
  tone?: Tone
  testId?: string
}

/**
 * 큰 숫자 한 칸. 톤은 바탕과 아이콘으로 보이고 숫자는 물들이지 않는다(붉은 숫자는 상승으로 읽힌다).
 * 숫자의 크기는 칸의 너비를 따라 줄어, 좁은 화면에서도 억 단위 금액이 잘리지 않는다.
 */
export function StatTile({ label, value, sub, tone, testId }: StatTileProps) {
  return (
    <div
      className={cx('card @container grow basis-40', tone !== undefined && `tone-${tone}`)}
      data-testid={testId}
    >
      <div className="flex items-center gap-1.5 text-table text-ink-2">
        {tone !== undefined && <ToneIcon tone={tone} />}
        {label}
      </div>
      <div className="mt-1 text-[clamp(18px,13cqi,var(--text-stat))] leading-(--text-stat--line-height) font-bold">
        {value}
      </div>
      {sub !== undefined && <div className="text-table text-balance text-ink-2">{sub}</div>}
    </div>
  )
}

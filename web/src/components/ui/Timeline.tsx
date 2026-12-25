import type { ReactNode } from 'react'
import { fmtDateTime, fmtTime, type IsoInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'
import { cx } from './cx.ts'
import { ToneIcon } from './ToneIcon.tsx'

export interface TimelineItem {
  id: string | number
  title: ReactNode
  at?: IsoInstant | null
  tone?: Tone
  body?: ReactNode
}

/** 일어난 순서대로 이어지는 세로 사슬. */
export function Timeline({ items }: { items: readonly TimelineItem[] }) {
  return (
    <ol>
      {items.map((item) => {
        const tone = item.tone ?? 'neutral'
        return (
          <li key={item.id} className="group grid grid-cols-[24px_1fr] gap-x-3">
            <div className="flex flex-col items-center">
              <span
                className={cx(
                  `tone-${tone} flex size-6 shrink-0 items-center justify-center rounded-full border text-caption`,
                  tone === 'neutral' && 'border-axis',
                )}
              >
                {tone === 'neutral' ? <span className="size-1.5 rounded-full bg-ink-2" /> : <ToneIcon tone={tone} />}
              </span>
              <span className="w-px flex-1 bg-axis group-last:hidden" />
            </div>
            <div className="min-w-0 pb-5 group-last:pb-0">
              <div className="flex min-h-6 flex-wrap items-center gap-x-3">
                <span className="font-bold">{item.title}</span>
                {item.at !== undefined && item.at !== null && (
                  <time
                    dateTime={item.at}
                    title={fmtDateTime(item.at)}
                    className="text-caption text-ink-2 tabular-nums"
                  >
                    {fmtTime(item.at)}
                  </time>
                )}
              </div>
              {item.body !== undefined && <div className="mt-1 text-table">{item.body}</div>}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

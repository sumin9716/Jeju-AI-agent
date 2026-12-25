import { fmtDateTime, fmtTime, type IsoInstant } from '../../lib/time.ts'
import { ToneIcon } from './ToneIcon.tsx'

export interface AsOfProps {
  at: IsoInstant | null
  /** 서버가 오래됐다고 판정한 값. */
  stale?: boolean
}

/** 값의 기준 시각(KST). */
export function AsOf({ at, stale = false }: AsOfProps) {
  return (
    <span className="inline-flex items-center gap-1.5 text-caption whitespace-nowrap text-ink-2 tabular-nums">
      <span>
        기준{' '}
        {at === null ? (
          fmtTime(at)
        ) : (
          <time dateTime={at} title={fmtDateTime(at)}>
            {fmtTime(at)}
          </time>
        )}
      </span>
      {stale && (
        <span className="chip tone-warning text-ink">
          <ToneIcon tone="warning" icon="clock" />
          지연
        </span>
      )}
    </span>
  )
}

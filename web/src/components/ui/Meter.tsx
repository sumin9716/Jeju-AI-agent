import { useId } from 'react'
import { DASH, type Dec, fmtInt } from '../../lib/format.ts'
import type { Tone } from '../../lib/toast.ts'
import { ToneIcon } from './ToneIcon.tsx'

export interface MeterProps {
  label: string
  used: number | Dec | null
  limit: number | Dec | null
  unit: string
  /** 서버의 판정. 모르면 사용량과 한도로 정한다. */
  breached?: boolean | null
  testId?: string
}

/** 이 비율(80%)부터 주의 톤이다. 2.4 / 3.0이 0.7999…로 나오므로 오차만큼 낮춰 잡는다. */
const WARN_RATIO = 0.8 - 1e-9

/** 10진 문자열은 서버가 준 글자 그대로 보인다. */
function amountText(v: number | Dec): string {
  return typeof v === 'number' && Number.isInteger(v) ? fmtInt(v) : String(v)
}

/** 한도 대비 사용량. 한도나 사용량을 모르면 막대 없이 글자만 보인다. */
export function Meter({ label, used, limit, unit, breached, testId }: MeterProps) {
  const labelId = useId()
  const usedNum = used === null ? null : Number(used)
  const limitNum = limit === null ? null : Number(limit)
  // 한도가 0이면 쓸 수 있는 양이 없으므로 가득 찬 것으로 본다.
  const ratio = usedNum === null || limitNum === null ? null : limitNum > 0 ? usedNum / limitNum : 1
  const over = breached ?? (ratio !== null && ratio >= 1)
  const near = ratio !== null && ratio >= WARN_RATIO
  const tone: Tone = over ? 'critical' : near ? 'warning' : 'neutral'
  // 단위는 붙여 쓰되(3.0%, 5회) USD 같은 로마자 단위만 띄운다.
  const unitText = /^[A-Za-z]/.test(unit) ? ` ${unit}` : unit

  const usedText = used === null ? DASH : amountText(used)
  const text =
    limit === null
      ? `사용 ${usedText}${used === null ? '' : unitText} / 한도 없음`
      : `사용 ${usedText} / 한도 ${amountText(limit)}${unitText}`

  return (
    <div className="min-w-0" data-testid={testId}>
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-x-3 text-table">
        <span id={labelId}>{label}</span>
        <span className={`tone-${tone} inline-flex items-center gap-1.5 border-0 bg-transparent tabular-nums`}>
          {tone !== 'neutral' && <ToneIcon tone={tone} />}
          {tone !== 'neutral' && <strong>{over ? '한도 도달' : '한도 근접'}</strong>}
          <span className={tone === 'neutral' ? 'text-ink-2' : undefined}>{text}</span>
        </span>
      </div>
      {ratio !== null && limitNum !== null && usedNum !== null && (
        <div
          role="meter"
          aria-labelledby={labelId}
          aria-valuemin={0}
          aria-valuemax={limitNum}
          aria-valuenow={Math.min(Math.max(usedNum, 0), limitNum)}
          aria-valuetext={text}
          className="h-2 overflow-hidden rounded-full bg-grid forced-colors:border"
        >
          <div
            className={`tone-${tone} h-full rounded-full bg-(--tone) forced-color-adjust-none forced-colors:bg-[Highlight]`}
            style={{ width: `${Math.min(Math.max(ratio, 0), 1) * 100}%` }}
          />
        </div>
      )}
    </div>
  )
}

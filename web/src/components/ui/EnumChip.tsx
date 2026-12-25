import { DASH } from '../../lib/format.ts'
import type { Tone } from '../../lib/toast.ts'
import { ToneIcon } from './ToneIcon.tsx'

export interface EnumChipProps {
  value: string | null
  labels: Record<string, string>
  tones?: Record<string, Tone>
}

/** enum 값의 이름표. 사전에 없는 값은 숨기지 않고 고정폭 글꼴로 그대로 보인다. */
export function EnumChip({ value, labels, tones }: EnumChipProps) {
  if (value === null) return <span className="text-ink-2">{DASH}</span>
  const tone = (tones !== undefined && Object.hasOwn(tones, value) ? tones[value] : undefined) ?? 'neutral'
  const label = Object.hasOwn(labels, value) ? labels[value] : undefined
  return (
    <span className={`chip tone-${tone}`}>
      {/* 상태색을 쓰는 칩은 아이콘을 함께 보인다. */}
      {tone !== 'neutral' && tone !== 'info' && <ToneIcon tone={tone} />}
      {label ?? <code className="font-mono">{value}</code>}
    </span>
  )
}

import type { Tone } from '../../lib/toast.ts'
import type { IconName } from './Icon.tsx'
import { ToneIcon } from './ToneIcon.tsx'

export interface StatusBadgeProps {
  tone: Tone
  label: string
  /** 생략하면 톤의 기본 아이콘. */
  icon?: IconName
  testId?: string
}

/** 상태는 색 + 아이콘 + 글자로 말한다. 색만으로는 위험(critical)과 상승(up)이 구분되지 않는다. */
export function StatusBadge({ tone, label, icon, testId }: StatusBadgeProps) {
  return (
    <span className={`badge tone-${tone}`} data-testid={testId}>
      <ToneIcon tone={tone} icon={icon} />
      {label}
    </span>
  )
}

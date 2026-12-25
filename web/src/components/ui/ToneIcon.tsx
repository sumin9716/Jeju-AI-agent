import type { Tone } from '../../lib/toast.ts'
import { Icon, type IconName } from './Icon.tsx'

/** 색을 못 보아도 상태가 구분되도록 톤마다 모양이 다르다. */
const TONE_ICON: Record<Tone, IconName> = {
  good: 'check',
  warning: 'alert',
  serious: 'alert',
  critical: 'stop',
  neutral: 'info',
  info: 'info',
}

/** 톤의 색을 입은 아이콘(키트 안에서만 쓴다). 색은 `.tone-*`를 가진 바깥 요소에서 온다. */
export function ToneIcon({ tone, icon }: { tone: Tone; icon?: IconName }) {
  return (
    <span className="inline-flex shrink-0 text-(--tone-ink)">
      <Icon name={icon ?? TONE_ICON[tone]} />
    </span>
  )
}

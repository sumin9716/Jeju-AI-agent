/** 목록과 상세가 함께 쓰는 작은 조각. */
import type { ReactNode } from 'react'
import { Icon } from '../../components/ui/index.ts'

/** 오래된 시세는 지우지 않고 흐리게 둔다. */
export function Dimmed({ when, children }: { when: boolean; children: ReactNode }) {
  return <span className={when ? 'opacity-60' : undefined}>{children}</span>
}

export function StaleChip() {
  return (
    <span className="chip tone-warning">
      <span className="inline-flex text-(--tone-ink)">
        <Icon name="clock" />
      </span>
      지연
    </span>
  )
}

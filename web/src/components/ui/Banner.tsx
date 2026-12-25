import type { ReactNode } from 'react'
import type { Tone } from '../../lib/toast.ts'
import { ToneIcon } from './ToneIcon.tsx'

export interface BannerProps {
  tone: Tone
  title: ReactNode
  children?: ReactNode
  action?: ReactNode
  /** 낭독 방식. `alert`는 지금 조치할 일에만 쓴다. */
  role?: 'alert' | 'status'
  testId?: string
}

export function Banner({ tone, title, children, action, role, testId }: BannerProps) {
  return (
    <div className={`banner tone-${tone}`} role={role} data-testid={testId}>
      <span className="flex h-[22px] items-center text-section">
        <ToneIcon tone={tone} />
      </span>
      {/* `조건 && 내용`이 거짓으로 오면 빈 칸이 간격만 차지하므로 비었을 때 접는다. */}
      <div className="min-w-0 flex-1">
        <p className="font-bold">{title}</p>
        <div className="mt-0.5 text-table empty:hidden">{children}</div>
      </div>
      <div className="flex shrink-0 items-center gap-2 self-center empty:hidden">{action}</div>
    </div>
  )
}

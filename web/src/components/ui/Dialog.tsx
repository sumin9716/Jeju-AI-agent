import { type ReactNode, useId } from 'react'
import { cx } from './cx.ts'
import { ModalFrame } from './ModalFrame.tsx'
import { ModalHeader } from './ModalHeader.tsx'

export interface DialogProps {
  open: boolean
  onClose: () => void
  title: ReactNode
  children: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
  /** 거짓이면 Esc·바깥 클릭으로 닫히지 않고 닫기 단추도 없다. 기본 참. */
  dismissable?: boolean
  testId?: string
}

const WIDTH = { sm: 'w-[400px]', md: 'w-[560px]', lg: 'w-[880px]' } as const

export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
  size = 'md',
  dismissable = true,
  testId,
}: DialogProps) {
  const titleId = useId()
  if (!open) return null
  return (
    <ModalFrame
      onClose={onClose}
      dismissable={dismissable}
      labelledBy={titleId}
      testId={testId}
      className={cx('m-auto max-h-[calc(100dvh-32px)] max-w-[calc(100vw-32px)] rounded-lg', WIDTH[size])}
    >
      <ModalHeader id={titleId} title={title} onClose={dismissable ? onClose : undefined} />
      <div className="min-h-0 overflow-y-auto overscroll-contain px-5 py-4">{children}</div>
      {footer !== undefined && (
        <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-hairline px-5 py-3">
          {footer}
        </div>
      )}
    </ModalFrame>
  )
}

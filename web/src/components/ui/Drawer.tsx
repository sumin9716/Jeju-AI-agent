import { type ReactNode, useId } from 'react'
import { ModalFrame } from './ModalFrame.tsx'
import { ModalHeader } from './ModalHeader.tsx'

export interface DrawerProps {
  open: boolean
  onClose: () => void
  title: ReactNode
  children: ReactNode
  testId?: string
}

/** 오른쪽에 붙는 창. 목록을 보던 자리를 잃지 않고 한 건을 자세히 볼 때 쓴다. */
export function Drawer({ open, onClose, title, children, testId }: DrawerProps) {
  const titleId = useId()
  if (!open) return null
  return (
    <ModalFrame
      onClose={onClose}
      dismissable
      labelledBy={titleId}
      testId={testId}
      className="my-0 mr-0 ml-auto h-dvh max-h-none w-[520px] max-w-full border-y-0 border-r-0"
    >
      <ModalHeader id={titleId} title={title} onClose={onClose} />
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4">{children}</div>
    </ModalFrame>
  )
}

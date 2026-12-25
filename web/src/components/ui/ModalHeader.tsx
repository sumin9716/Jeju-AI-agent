import type { ReactNode } from 'react'
import { Button } from './Button.tsx'

/** 대화상자와 서랍의 제목 줄(키트 안에서만 쓴다). `onClose`가 없으면 닫기 단추도 없다. */
export function ModalHeader({ id, title, onClose }: { id: string; title: ReactNode; onClose?: () => void }) {
  return (
    <div className="flex shrink-0 items-center justify-between gap-4 border-b border-hairline py-2.5 pr-2.5 pl-5">
      <h2 id={id} className="min-w-0 text-section font-bold">
        {title}
      </h2>
      {onClose !== undefined && <Button variant="ghost" icon="x" aria-label="창 닫기" onClick={onClose} />}
    </div>
  )
}

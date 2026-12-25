import { type ReactNode, useEffectEvent, useLayoutEffect, useRef } from 'react'
import { cx } from './cx.ts'

export interface ModalFrameProps {
  onClose: () => void
  /** 거짓이면 Esc·바깥 클릭을 무시한다. */
  dismissable: boolean
  /** 제목 요소의 id. */
  labelledBy: string
  className: string
  testId?: string
  children: ReactNode
}

/**
 * 네이티브 대화상자는 맨 위에 그려져도 DOM의 자리에서 글자 모양을 물려받는다. 표의 칸에서 열면 오른쪽 정렬과 줄바꿈
 * 금지까지 따라와 확인할 문장이 창 밖으로 넘친다. 어디서 열어도 같게 본문의 값으로 되돌린다.
 */
const BODY_TEXT = 'cursor-auto text-left text-body whitespace-normal wrap-anywhere text-ink'

/**
 * 네이티브 `<dialog>`의 모달 동작(키트 안에서만 쓴다). 마운트된 동안 열려 있다 — 닫힌 대화상자는
 * 그리지 않으므로 열 때마다 입력이 새로 시작한다. 열고 닫는 결정은 언제나 부모의 상태가 한다.
 */
export function ModalFrame({ onClose, dismissable, labelledBy, className, testId, children }: ModalFrameProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const pressedBackdrop = useRef(false)

  const requestClose = () => {
    if (dismissable) onClose()
  }

  // 취소를 막아도 두 번째 Esc에는 스스로 닫는 브라우저가 있다. 다시 열어 화면을 상태와 맞춘 뒤 부모에게 묻는다.
  const onClosedByBrowser = useEffectEvent(() => {
    const el = ref.current
    if (el === null || el.open) return
    el.showModal()
    requestClose()
  })

  useLayoutEffect(() => {
    const el = ref.current
    if (el === null) return
    const opener = document.activeElement
    const onClosed = () => onClosedByBrowser()
    el.showModal()
    el.addEventListener('close', onClosed)
    return () => {
      el.removeEventListener('close', onClosed)
      el.close()
      if (opener instanceof HTMLElement) opener.focus({ preventScroll: true })
    }
  }, [])

  return (
    <dialog
      ref={ref}
      aria-labelledby={labelledBy}
      data-testid={testId}
      className={cx(
        // 누를 것이 하나도 없으면 창 자체가 포커스를 받는다. 창 둘레의 포커스 표시는 뜻이 없어 끈다.
        'flex flex-col border border-control bg-raised p-0 outline-none backdrop:bg-black/65',
        BODY_TEXT,
        className,
      )}
      onCancel={(event) => {
        event.preventDefault()
        requestClose()
      }}
      onKeyDown={(event) => {
        // 한글 조합을 취소하는 Esc는 입력기의 것이다.
        if (event.key !== 'Escape' || event.nativeEvent.isComposing) return
        event.preventDefault()
        event.stopPropagation()
        requestClose()
      }}
      // 안에서 글자를 끌다가 바깥에서 놓은 경우는 바깥 클릭이 아니다.
      onPointerDown={(event) => {
        pressedBackdrop.current = event.target === event.currentTarget
      }}
      onClick={(event) => {
        // 창 안의 클릭은 창을 연 자리의 클릭이 아니다. 막지 않으면 표의 행에서 연 창의 글을 누를 때 그 행이 열린다.
        event.stopPropagation()
        if (pressedBackdrop.current && event.target === event.currentTarget) requestClose()
      }}
    >
      {children}
    </dialog>
  )
}

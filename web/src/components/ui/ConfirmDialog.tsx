import { type ReactNode, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { Button } from './Button.tsx'
import { Icon } from './Icon.tsx'
import { ModalFrame } from './ModalFrame.tsx'
import { TextField } from './TextField.tsx'

export interface ConfirmDialogProps {
  open: boolean
  title: ReactNode
  /** 확인하면 일어나는 일. 한 줄에 한 가지. */
  lines: readonly string[]
  level: 'none' | 'confirm' | 'type_profile'
  /** `type_profile`에서 그대로 쳐야 하는 글자. */
  challenge?: string
  danger?: boolean
  /** null이면 확인 단추를 두지 않는다(결과만 보이는 단계). */
  confirmLabel: string | null
  /** 기본 `취소`. */
  cancelLabel?: string
  /** 보내는 중. 두 단추가 꺼지고 닫을 수 없다. */
  pending?: boolean
  canConfirm?: boolean
  /** 확인 단추가 꺼진 이유가 적힌 요소의 id. 그 요소는 `notice` 안에 그린다. */
  confirmDescribedBy?: string
  /** 확인을 막거나 다시 보게 하는 알림, 진행·결과. */
  notice?: ReactNode
  children?: ReactNode
  /** 단추 줄의 왼쪽. */
  footerExtra?: ReactNode
  /** `type_profile`이면 입력한 글자, 아니면 null. */
  onConfirm: (typed: string | null) => void
  onCancel: () => void
}

/** 되돌리기 어려운 일을 하기 전의 확인. 무엇을 확인하는지는 모르고 보여 주기만 한다. */
export function ConfirmDialog({ open, ...props }: ConfirmDialogProps) {
  return open ? <OpenConfirmDialog {...props} /> : null
}

function OpenConfirmDialog({
  title,
  lines,
  level,
  challenge = '',
  danger = false,
  confirmLabel,
  cancelLabel = '취소',
  pending = false,
  canConfirm = true,
  confirmDescribedBy,
  notice,
  children,
  footerExtra,
  onConfirm,
  onCancel,
}: Omit<ConfirmDialogProps, 'open'>) {
  const titleId = useId()
  const [typed, setTyped] = useState('')
  const cancelRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const typing = level === 'type_profile'
  const matched = !typing || (challenge !== '' && typed.trim() === challenge)

  // 엔터를 잘못 눌러도 아무 일이 없도록 처음 포커스는 취소에 둔다(자식인 ModalFrame이 연 뒤에 돈다).
  useLayoutEffect(() => cancelRef.current?.focus(), [])

  // 보내는 동안에는 단추가 모두 꺼져 포커스가 사라진다. 끝나면 취소로 되돌리고,
  // 그 사이 수준이 올라갔으면(서버가 이름 확인을 요구) 바로 칠 수 있게 입력 칸에 둔다.
  // 양식에 값을 치는 동안 오른 수준에는 포커스를 옮기지 않는다. 옮기면 남은 글자가 이름 칸으로 들어간다.
  const last = useRef({ level, pending })
  useEffect(() => {
    const before = last.current
    last.current = { level, pending }
    if (!before.pending || pending) return
    if (level === 'type_profile' && before.level !== level) inputRef.current?.focus()
    else cancelRef.current?.focus()
  }, [level, pending])

  return (
    <ModalFrame
      onClose={onCancel}
      dismissable={!pending}
      labelledBy={titleId}
      testId="confirm-dialog"
      className="m-auto max-h-[calc(100dvh-32px)] w-[480px] max-w-[calc(100vw-32px)] rounded-lg"
    >
      <div className="grid min-h-0 gap-4 overflow-y-auto overscroll-contain px-5 pt-4 pb-5">
        <h2 id={titleId} className="flex items-center gap-2 text-section font-bold">
          {danger && (
            <span className="inline-flex text-critical-ink">
              <Icon name="alert" />
            </span>
          )}
          {title}
        </h2>
        {lines.length > 0 && (
          <ul className="grid gap-1">
            {lines.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        )}
        {children}
        {typing && (
          <TextField
            ref={inputRef}
            label={`프로필 이름 ${challenge}을(를) 입력하세요`}
            value={typed}
            onChange={setTyped}
            disabled={pending}
            autoComplete="off"
            spellCheck={false}
            data-testid="confirm-input"
          />
        )}
        {notice}
      </div>
      <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-hairline px-5 py-3">
        {footerExtra !== undefined && <div className="mr-auto">{footerExtra}</div>}
        <Button ref={cancelRef} disabled={pending} onClick={onCancel} data-testid="confirm-cancel">
          {cancelLabel}
        </Button>
        {confirmLabel !== null && (
          <Button
            variant={danger ? 'danger' : 'primary'}
            pending={pending}
            disabled={!canConfirm || !matched}
            onClick={() => onConfirm(typing ? typed.trim() : null)}
            aria-describedby={confirmDescribedBy}
            data-testid="confirm-submit"
          >
            {confirmLabel}
          </Button>
        )}
      </div>
    </ModalFrame>
  )
}

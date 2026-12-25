import { type ReactNode, useId, useState } from 'react'
import { type CommandType, useCommand } from '../../commands/index.ts'
import { Button, type ButtonProps } from '../../components/ui/index.ts'

export interface DialogButtonProps extends Pick<ButtonProps, 'variant' | 'size'> {
  /** 여는 대화상자가 보낼 명령. 지금 받을 수 없는 명령이면 버튼을 끈다. */
  type: CommandType
  label: string
  /** 표의 행처럼 라벨만으로 대상을 알 수 없을 때의 접근 이름. */
  ariaLabel?: string
  /** 있으면 끄고 이유를 함께 말한다. */
  disabledReason?: string | null
  testId?: string
  /** 열려 있는 동안에만 그린다. 다시 열면 양식이 처음부터 시작한다. */
  children: (close: () => void) => ReactNode
}

/**
 * 양식이 있거나 화면의 상태를 따라가는 명령 대화상자를 여는 버튼(그런 것이 없으면 `CommandButton`을 쓴다).
 * 보내는 일은 모두 대화상자가 한다. 여기서는 `CommandButton`과 같은 때에 꺼지려고 막힌 이유만 읽는다.
 */
export function DialogButton({
  type,
  label,
  ariaLabel,
  disabledReason = null,
  testId,
  children,
  ...look
}: DialogButtonProps) {
  const [open, setOpen] = useState(false)
  const reasonId = useId()
  const reason = useCommand(type).blocked ?? disabledReason
  return (
    <>
      <Button
        {...look}
        disabled={reason !== null}
        aria-label={ariaLabel}
        aria-describedby={reason === null ? undefined : reasonId}
        title={reason ?? undefined}
        onClick={() => setOpen(true)}
        data-testid={testId}
      >
        {label}
      </Button>
      {reason !== null && (
        <span id={reasonId} hidden>
          {reason}
        </span>
      )}
      {open && children(() => setOpen(false))}
    </>
  )
}

/**
 * 명령을 보내는 버튼. 확인 수준이 `none`이면 누르는 즉시 보내고, 아니면 대화상자를 연다.
 * 명령은 사람이 이 버튼을 눌렀을 때만 나간다. 단축키나 주소로는 나가지 않는다.
 */
import { useEffect, useEffectEvent, useId, useState } from 'react'
import { Button, type ButtonProps } from '../components/ui/index.ts'
import { useRuntime } from '../lib/runtime.ts'
import { type CommandInput, COMMANDS, type CommandType, stricter } from './catalogue.ts'
import { CommandDialog, type CommandDialogProps } from './CommandDialog.tsx'
import { blockedReason, type CommandState, isFinished, useRunner } from './useCommand.ts'

export interface CommandButtonProps<T extends CommandType>
  extends Pick<CommandDialogProps<T>, 'lines' | 'level' | 'danger' | 'watch'>, Pick<ButtonProps, 'variant' | 'size'> {
  type: T
  /** 함수면 보낼 때 읽는다. 대화상자가 열려 있거나 답을 못 받은 요청이 있는 동안은 그릴 때마다 읽는다. */
  input: CommandInput<T> | (() => CommandInput<T>)
  /** 기본은 명령의 라벨. */
  label?: string
  /** 표의 행 버튼처럼 라벨만으로 대상을 알 수 없을 때의 접근 이름. */
  ariaLabel?: string
  /** 지금 상태에서는 할 수 없다는 뜻이다. 꺼지면 답을 못 받은 요청을 잊으므로 조회 중이라는 이유로 끄지 않는다. */
  disabled?: boolean
  disabledReason?: string
  testId?: string
  /** 종료 상태에서 한 번. 화면을 떠났거나 대화상자를 먼저 닫았으면 부르지 않는다. */
  onDone?: (state: CommandState<T>) => void
}

export function CommandButton<T extends CommandType>(props: CommandButtonProps<T>) {
  const level = stricter(COMMANDS[props.type].confirm, props.level)
  return level === 'none' ? <DirectButton {...props} /> : <DialogButton {...props} />
}

function readInput<T extends CommandType>(input: CommandButtonProps<T>['input']): CommandInput<T> {
  return typeof input === 'function' ? input() : input
}

function DirectButton<T extends CommandType>(props: CommandButtonProps<T>) {
  const { type, input, disabled = false, onDone } = props
  const { state, submit, retry, reset, sent } = useRunner(type)
  const { phase, refusal, unconfirmed } = state

  // 답을 못 받은 요청은 화면이 아직 같은 내용을 가리킬 때만 다시 보낸다. 고른 대상이 바뀌었으면 새 명령이다.
  const again = unconfirmed && JSON.stringify(readInput(input)) === JSON.stringify(sent())

  // 끝났거나 결과를 더 따라가지 못하면 다음 클릭을 받을 수 있게 처음으로 돌린다. 결과는 토스트가 알렸다.
  // 답을 못 받은 채 버튼이 꺼져도 그렇다. 상황이 바뀐 것이라, 다시 켜진 뒤의 클릭은 옛 요청이 아니다.
  const over = isFinished(phase) || (phase === 'idle' ? unconfirmed && disabled : refusal !== null)
  const settle = useEffectEvent(() => {
    if (isFinished(phase)) onDone?.(state)
    reset()
  })
  useEffect(() => {
    if (over) settle()
  }, [over])

  const press = () => {
    if (again) {
      void retry()
      return
    }
    if (unconfirmed) reset()
    void submit(readInput(input))
  }

  const name = again ? { label: '같은 요청 다시 보내기', ariaLabel: undefined } : {}
  return <Trigger {...props} {...name} pending={phase !== 'idle'} onPress={press} />
}

function DialogButton<T extends CommandType>(props: CommandButtonProps<T>) {
  const { type, input, lines, level, danger, watch, onDone } = props
  const [open, setOpen] = useState(false)
  return (
    <>
      <Trigger {...props} onPress={() => setOpen(true)} />
      <CommandDialog
        type={type}
        open={open}
        onClose={() => setOpen(false)}
        input={open ? readInput(input) : null}
        lines={lines}
        level={level}
        danger={danger}
        watch={watch}
        onDone={onDone}
      />
    </>
  )
}

/** 꺼져 있으면 이유를 함께 말한다. */
function Trigger<T extends CommandType>({
  type,
  label = COMMANDS[type].label,
  ariaLabel,
  variant,
  size,
  disabled = false,
  disabledReason,
  testId,
  pending,
  onPress,
}: CommandButtonProps<T> & { pending?: boolean; onPress: () => void }) {
  const reasonId = useId()
  const blocked = useRuntime((s) => blockedReason(type, s))
  const reason = blocked ?? (disabled ? disabledReason : undefined)
  return (
    <>
      <Button
        variant={variant}
        size={size}
        pending={pending}
        disabled={disabled || blocked !== null}
        aria-label={ariaLabel}
        aria-describedby={reason === undefined ? undefined : reasonId}
        title={reason}
        onClick={onPress}
        data-testid={testId}
      >
        {label}
      </Button>
      {reason !== undefined && (
        <span id={reasonId} hidden>
          {reason}
        </span>
      )}
    </>
  )
}

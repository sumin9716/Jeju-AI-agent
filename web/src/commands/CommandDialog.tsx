/** 명령 하나를 확인하고 보내고, 끝날 때까지 보여 주는 대화상자. */
import { type ReactNode, useEffect, useEffectEvent, useState } from 'react'
import type { ApiError } from '../api/errors.ts'
import { Banner, ConfirmDialog, Spinner } from '../components/ui/index.ts'
import { COMMAND_SUCCESS_CLOSE_MS } from '../config.ts'
import { VALIDATION_TYPE_FALLBACK, VALIDATION_TYPE_LABEL } from '../lib/labels.ts'
import { getBootMeta } from '../lib/runtime.ts'
import {
  type CommandInput,
  COMMANDS,
  type CommandType,
  type ConfirmLevel,
  stricter,
  summarizeResult,
} from './catalogue.ts'
import { failureText, type Refusal } from './submit.ts'
import { type CommandState, isFinished, useCommand } from './useCommand.ts'

export interface CommandDialogProps<T extends CommandType> {
  type: T
  open: boolean
  onClose: () => void
  /** 보낼 내용. null이면 양식이 덜 채워진 것이라 보낼 수 없다. */
  input: CommandInput<T> | null
  /** 기본은 명령의 라벨. */
  title?: string
  /** 확인하면 일어나는 일. */
  lines?: readonly string[]
  /** 카탈로그보다 엄하게만 바꿀 수 있다. */
  level?: Exclude<ConfirmLevel, 'none'>
  danger?: boolean
  /** 열린 뒤 이 값이 바뀌면 다시 확인시킨다(예: 거래 상태의 버전). */
  watch?: string | number | null
  /** 양식 칸. */
  children?: ReactNode
  /** 종료 상태에서 한 번. 먼저 닫았으면 부르지 않는다. */
  onDone?: (state: CommandState<T>) => void
}

/**
 * 열 때마다 새로 마운트한다. 멱등 키, 입력한 이름, 올라간 확인 수준이 앞 시도에서 넘어오지 않는다.
 * 닫아도 보낸 명령의 추적은 이어지고 결과는 토스트로 온다. 닫기를 누르지 않고 사라져도 같다.
 */
export function CommandDialog<T extends CommandType>({ open, ...props }: CommandDialogProps<T>) {
  return open ? <OpenDialog {...props} /> : null
}

function OpenDialog<T extends CommandType>({
  type,
  onClose,
  input,
  title,
  lines = [],
  level,
  danger,
  watch,
  children,
  onDone,
}: Omit<CommandDialogProps<T>, 'open'>) {
  const { state, blocked, submit, retry } = useCommand(type)
  const { phase, refusal, unconfirmed } = state
  const { confirm, label } = COMMANDS[type]
  const editing = phase === 'idle' && !unconfirmed

  // 화면이 몰랐던 이름 확인을 서버가 요구한 거절. 한 번 올라간 수준은 닫을 때까지 내려가지 않는다.
  const [raisedBy, setRaisedBy] = useState<Refusal | null>(null)
  const needed = raisedBy === null ? stricter(confirm, level) : 'type_profile'
  if (refusal?.kind === 'escalate' && needed !== 'type_profile') setRaisedBy(refusal)

  // 보낸 뒤에는 이 명령 자신이 값을 바꾸므로 보내기 전에만 본다.
  const [seen, setSeen] = useState({ watch, changes: 0 })
  if (editing && seen.watch !== watch) setSeen({ watch, changes: seen.changes + 1 })

  const finished = useEffectEvent(() => onDone?.(state))
  const close = useEffectEvent(onClose)
  useEffect(() => {
    if (!isFinished(phase)) return
    finished()
    if (phase !== 'succeeded') return
    const timer = setTimeout(() => close(), COMMAND_SUCCESS_CLOSE_MS)
    return () => clearTimeout(timer)
  }, [phase])

  /** 처음 보내기 전이거나 보내는 중이다. 이때의 닫기만이 취소다. */
  const fresh = (phase === 'idle' || phase === 'submitting') && !unconfirmed
  const inProgress = (phase === 'queued' || phase === 'running') && refusal === null
  return (
    <ConfirmDialog
      // 내용이 바뀌면 처음부터 다시 확인시킨다: 입력한 이름이 지워지고 포커스가 취소로 돌아간다.
      key={seen.changes}
      open
      title={title ?? label}
      lines={lines}
      level={fresh ? needed : 'none'}
      challenge={getBootMeta().profile}
      danger={danger}
      confirmLabel={fresh ? label : unconfirmed ? '같은 요청 다시 보내기' : null}
      cancelLabel={fresh ? '취소' : inProgress ? '닫기(계속 진행됩니다)' : '닫기'}
      pending={phase === 'submitting'}
      canConfirm={blocked === null && (unconfirmed || input !== null)}
      onConfirm={(typed) => {
        if (unconfirmed) void retry()
        else if (input !== null) void submit(input, typed ?? undefined)
      }}
      onCancel={onClose}
      notice={
        <>
          {editing && seen.changes > 0 && (
            <Banner tone="warning" role="status" title="그 사이 내용이 바뀌었습니다. 다시 확인하세요" />
          )}
          {phase === 'idle' && blocked !== null && refusal?.kind !== 'locked' && (
            <Banner tone="warning" role="status" title={blocked} />
          )}
          <Outcome type={type} state={state} nameAsked={refusal !== null && refusal === raisedBy} />
        </>
      }
    >
      {children ? (
        <fieldset disabled={!editing} className="grid min-w-0 gap-3">
          {children}
        </fieldset>
      ) : undefined}
    </ConfirmDialog>
  )
}

/** 보낸 명령이 지금 어디까지 왔는가. */
function Outcome<T extends CommandType>({
  type,
  state: { phase, command, result, refusal },
  nameAsked,
}: {
  type: T
  state: CommandState<T>
  /** 이 거절 때문에 이름 칸이 새로 생겼다. 아직 치지 않은 이름이 틀렸다고 말하지 않는다. */
  nameAsked: boolean
}) {
  if (refusal !== null) {
    const title = nameAsked ? '프로필 이름을 입력해야 하는 변경입니다' : refusal.message
    return (
      // 접수된 뒤의 거절은 실패가 아니라 결과를 아직 모르는 것이다.
      <Banner tone={phase === 'idle' ? 'serious' : 'warning'} role="alert" testId="command-error" title={title}>
        {refusal.kind === 'refused' && <Problems refusal={refusal} />}
        <SmallPrint title={title} error={refusal.error} />
      </Banner>
    )
  }
  if (phase === 'queued' || phase === 'running') {
    return (
      <p role="status" data-testid="command-progress" className="flex items-center gap-2">
        <Spinner />
        {phase === 'queued' ? '대기열에 들어갔습니다' : '실행 중입니다'}
      </p>
    )
  }
  if (phase === 'succeeded') {
    const { text, attention } = result === null ? { text: '완료' } : summarizeResult(type, result)
    return (
      <Banner
        tone={attention ? 'warning' : 'good'}
        role={attention ? 'alert' : 'status'}
        testId="command-result"
        title={text}
      />
    )
  }
  if (command !== null && isFinished(phase)) {
    return (
      <Banner tone="serious" role="alert" testId="command-error" title={failureText(command)}>
        {command.error_message ?? undefined}
      </Banner>
    )
  }
  return null
}

/** 서버가 짚어 준 칸과 이유. 설정 값의 검사는 칸 대신 이유를 글로 준다. */
function Problems({ refusal: { fields, error } }: { refusal: Refusal }) {
  const problems = error?.details.problems
  const reasons = Array.isArray(problems) ? problems.map(String) : []
  if (fields.length + reasons.length === 0) return null
  return (
    <ul>
      {fields.map(({ loc, type }) => (
        <li key={`${loc} ${type}`}>
          <code className="font-mono">{loc.replace(/^body\./, '')}</code>:{' '}
          {VALIDATION_TYPE_LABEL[type] ?? VALIDATION_TYPE_FALLBACK}
        </li>
      ))}
      {reasons.map((text) => (
        <li key={text}>{text}</li>
      ))}
    </ul>
  )
}

/** 서버의 문구는 대개 제목과 같은 말이다. 다를 때만 덧붙이고, 로그를 찾을 때 쓰는 번호는 언제나 보인다. */
function SmallPrint({ title, error }: { title: string; error: ApiError | null }) {
  if (error === null) return null
  const repeated = title.includes(error.message.replace(/\.$/, ''))
  return (
    <p className="text-caption text-ink-2">
      {!repeated && error.message}
      {!repeated && error.requestId !== null && ' · '}
      {error.requestId !== null && <span className="font-mono">request_id {error.requestId}</span>}
    </p>
  )
}

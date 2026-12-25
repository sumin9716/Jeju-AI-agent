/**
 * 명령 하나의 수명주기. 화면의 값은 서버가 확인한 뒤에만 바뀐다(낙관적 갱신이 없다).
 *
 * 상태를 컴포넌트가 아니라 실행기에 둔다. 대화상자를 닫거나 화면을 떠나도 추적은 이어지고,
 * 끝나면 조회 무효화와 토스트까지 마친다.
 */
import { type QueryClient, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { isApiError } from '../api/errors.ts'
import { qk } from '../api/keys.ts'
import { newIdempotencyKey } from '../lib/ids.ts'
import { isTraderAlive, runtime, type RuntimeState, setLock, useRuntime } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { createStore, type Store, useStore } from '../lib/store.ts'
import { pushToast } from '../lib/toast.ts'
import { type CommandInput, type CommandIO, COMMANDS, type CommandType, summarizeResult } from './catalogue.ts'
import {
  classifyRefusal,
  failureText,
  isAboutContent,
  isTerminal,
  LOCKED_TEXT,
  type Refusal,
  submitCommand,
  trackCommand,
  UNCONFIRMED_TEXT,
} from './submit.ts'

type CommandOut = Schemas['CommandOut']

/** 서버의 `pending`이 화면의 `queued`다. 나머지 이름은 같다. */
export type CommandPhase =
  | 'idle'
  | 'submitting'
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'rejected'
  | 'expired'

export interface CommandState<T extends CommandType> {
  phase: CommandPhase
  command: CommandOut | null
  /** 성공했을 때만 있다. */
  result: CommandIO[T]['result'] | null
  /** `idle`이면 접수 전에 거절된 이유, 진행 중이면 결과를 더 따라가지 못한 이유. */
  refusal: Refusal | null
  /** 접수됐는지 모른다. 같은 키와 본문으로만 다시 보낼 수 있고, 그 답이 올 때까지 참이다. */
  unconfirmed: boolean
}

/** 종료 상태에 이르렀다. */
export function isFinished(phase: CommandPhase): boolean {
  return phase === 'succeeded' || phase === 'failed' || phase === 'rejected' || phase === 'expired'
}

export interface UseCommand<T extends CommandType> {
  state: CommandState<T>
  /** 지금 보낼 수 없는 이유. null이면 보낼 수 있다. */
  blocked: string | null
  submit(input: CommandInput<T>, confirmProfile?: string): Promise<CommandState<T>>
  retry(): Promise<CommandState<T>>
  reset(): void
}

const HISTORY_LINK = { label: '명령 이력', to: '/activity?tab=commands' }
const IDLE = { phase: 'idle', command: null, result: null, refusal: null, unconfirmed: false } as const

export function blockedReason(type: CommandType, s: RuntimeState): string | null {
  if (s.lock !== null) return LOCKED_TEXT
  // 첫 틱 전에는 트레이더의 생사를 모른다. 막지 않고 서버의 판정에 맡긴다.
  if (!COMMANDS[type].riskIncreasing || s.trader === null || isTraderAlive(s.trader)) return null
  // 상태 줄과 같은 말을 쓴다. 시작하는 중이거나 시뮬레이션이 끝난 것을 고장이라고 하지 않는다.
  if (s.trader.status === 'starting') return '트레이더 시작 중'
  return s.trader.detail === 'sim_finished' ? '시뮬레이션 종료' : '트레이더 응답 없음'
}

interface Runner<T extends CommandType> extends Omit<UseCommand<T>, 'state' | 'blocked'> {
  type: T
  state: Store<CommandState<T>>
  /** 마지막으로 보낸 내용. `retry`가 다시 보내는 것이 이것이다. */
  sent(): CommandInput<T> | null
  /** 거절을 그리는 화면이 있는 동안 걸어 둔다. 없으면 토스트가 대신한다. */
  watch(): () => void
}

function createRunner<T extends CommandType>(type: T, qc: QueryClient): Runner<T> {
  const { label, invalidates } = COMMANDS[type]
  const state = createStore<CommandState<T>>(IDLE)
  let key = newIdempotencyKey()
  let request: { input: CommandInput<T>; confirmProfile?: string } | null = null
  /** 화면이 보고 있는 시도의 번호. `reset` 뒤에도 앞의 시도는 끝까지 돌지만 화면을 바꾸지는 않는다. */
  let shown = 0
  let watched = false

  async function send(req: NonNullable<typeof request>): Promise<CommandState<T>> {
    const mine = ++shown
    const retrying = state.get().unconfirmed
    let latest: CommandState<T> = IDLE
    const show = (next: Partial<CommandState<T>>): CommandState<T> => {
      latest = { ...latest, ...next }
      if (mine === shown) state.set(latest)
      return latest
    }
    const follow = (command: CommandOut): void => {
      // 종료 상태는 결과까지 갖춘 뒤 한 번에 보인다.
      if (!isTerminal(command.status)) show({ phase: command.status === 'pending' ? 'queued' : 'running', command })
    }

    show({ phase: 'submitting', unconfirmed: retrying })
    let command: CommandOut
    try {
      command = await submitCommand(type, req.input, { idempotencyKey: key, confirmProfile: req.confirmProfile })
    } catch (e) {
      const refusal = classifyRefusal(e)
      // 서버의 답이 아니라 화면 코드의 잘못이다(예: 빠진 `expectVersion`). 모르는 것으로 다루되 묻어 두지 않는다.
      if (refusal.kind === 'unconfirmed' && refusal.error === null) console.error(e)
      // 다시 보낸 것이 문 앞에서 막히면 처음 보낸 것이 접수됐는지는 여전히 모른다.
      const unconfirmed = refusal.kind === 'unconfirmed' || (retrying && !isAboutContent(refusal))
      // 거절된 키는 다시 쓰지 않는다. 모를 때만 키를 지켜 같은 명령이 두 번 실행되지 않게 한다.
      if (!unconfirmed && mine === shown) key = newIdempotencyKey()
      if (refusal.kind === 'locked') setLock('profile_mismatch')
      // 세션을 다시 읽으면 새 토큰이 온다.
      if (refusal.error?.code === 'csrf_failed') void qc.refetchQueries({ queryKey: qk.auth.session })
      // 화면이 없거나, 이미 다음 시도를 보고 있으면 이 거절을 그려 줄 곳이 없다.
      if (!watched || mine !== shown) tellRefusal(refusal, unconfirmed)
      return show({ phase: 'idle', refusal, unconfirmed })
    }
    latest = { ...latest, unconfirmed: false }
    follow(command)
    if (!isTerminal(command.status)) {
      try {
        command = await trackCommand(command.command_id, follow)
      } catch (e) {
        return show({ refusal: lostTrack(e) })
      }
    }
    return show(finish(command, retrying))
  }

  function tellRefusal({ kind, message }: Refusal, unconfirmed: boolean): void {
    // 세션이 끊긴 것이면 이미 로그인 화면으로 가고 있다. 행방을 모르는 요청이 남았을 때만 말한다.
    if (kind === 'session' && !unconfirmed) return
    const unknown = unconfirmed && kind !== 'unconfirmed' ? ` — ${UNCONFIRMED_TEXT}` : ''
    pushToast({
      tone: 'serious',
      title: `${label}: ${message}${unknown}`,
      link: unconfirmed ? HISTORY_LINK : undefined,
    })
  }

  /** 명령은 접수됐지만 결과를 모른다. 대화상자를 닫은 사람도 알 수 있게 토스트를 남긴다. */
  function lostTrack(e: unknown): Refusal {
    const error = isApiError(e) ? e : null
    const message = '결과 확인이 늦어지고 있습니다 — 활동 로그의 명령 이력에서 확인하세요'
    // 세션이 끊긴 것이면 이미 로그인 화면으로 가고 있다.
    if (error?.status !== 401) pushToast({ tone: 'warning', title: `${label}: ${message}`, link: HISTORY_LINK })
    return { kind: 'unconfirmed', message, fields: [], error }
  }

  function finish(command: CommandOut, resent: boolean): Partial<CommandState<T>> {
    for (const queryKey of invalidates) void qc.invalidateQueries({ queryKey })
    if (command.status !== 'succeeded') {
      pushToast({
        tone: 'serious',
        title: `${label} 실패: ${failureText(command)}`,
        body: command.error_message ?? undefined,
      })
      return { phase: command.status as 'failed' | 'rejected' | 'expired', command }
    }
    // 결과가 명령별 모양인 것은 성공했을 때뿐이다.
    const result = command.result as CommandIO[T]['result'] | null
    const { text, link, attention } = result === null ? { text: '' } : summarizeResult(type, result)
    // 앞서 보낸 것이 접수돼 있었으면 서버는 그때의 결과를 돌려준다. 지금 막 일어난 일로 읽히지 않게 한다.
    const body = [text, resent ? '앞서 보낸 요청의 결과일 수 있습니다' : ''].filter(Boolean).join(' — ')
    pushToast({
      tone: attention ? 'warning' : 'good',
      sticky: attention,
      title: attention ? `${label} — 결과를 확인하세요` : `${label} 완료`,
      body: body || undefined,
      link,
    })
    return { phase: 'succeeded', command, result }
  }

  return {
    type,
    state,
    submit(input, confirmProfile) {
      const now = state.get()
      if (now.phase !== 'idle' || now.unconfirmed || blockedReason(type, runtime.get()) !== null) {
        return Promise.resolve(now)
      }
      request = { input, confirmProfile }
      return send(request)
    },
    retry() {
      const now = state.get()
      const allowed = now.phase === 'idle' && now.unconfirmed && blockedReason(type, runtime.get()) === null
      return allowed && request !== null ? send(request) : Promise.resolve(now)
    },
    reset() {
      shown += 1
      key = newIdempotencyKey()
      state.set(IDLE)
    },
    sent: () => request?.input ?? null,
    watch() {
      watched = true
      return () => {
        watched = false
        const { phase, unconfirmed } = state.get()
        if (phase !== 'idle' || !unconfirmed) return
        // 행방을 모르는 채로 떠난다. 닫기를 눌렀든, 뒤로 갔든, 실시간 갱신으로 그 행이 사라졌든 같다.
        pushToast({
          tone: 'serious',
          title: `${UNCONFIRMED_TEXT} — 명령 이력을 확인하세요`,
          body: label,
          link: HISTORY_LINK,
        })
      }
    },
  }
}

/** 거절을 그릴 자리가 없는 버튼이 쓴다. 거절도 토스트로 알린다. */
export function useRunner<T extends CommandType>(type: T): UseCommand<T> & Pick<Runner<T>, 'sent' | 'watch'> {
  const qc = useQueryClient()
  const [runner, setRunner] = useState(() => createRunner(type, qc))
  // 같은 자리의 버튼이 다른 명령으로 바뀌면(차단 ↔ 해제) 앞 명령의 실행기를 물려받지 않는다.
  if (runner.type !== type) setRunner(createRunner(type, qc))
  const state = useStore(runner.state, (s) => s)
  const blocked = useRuntime((s) => blockedReason(type, s))
  const { submit, retry, reset, sent, watch } = runner
  return { state, blocked, submit, retry, reset, sent, watch }
}

/** 거절을 스스로 그리는 화면이 쓴다. 화면이 사라진 뒤의 거절은 토스트가 알린다. */
export function useCommand<T extends CommandType>(type: T): UseCommand<T> {
  const { watch, ...command } = useRunner(type)
  useEffect(() => watch(), [watch])
  return command
}

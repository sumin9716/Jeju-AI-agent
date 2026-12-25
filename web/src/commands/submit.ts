/**
 * 명령의 전송, 추적, 거절 분류. 화면 상태는 모른다.
 *
 * 보낸 명령의 결과를 못 받았을 때 새 키로 다시 보내면 두 번 실행될 수 있다. 그래서 자동으로 다시 보내지 않고,
 * "거절됐다"(다시 시작해도 된다)와 "모른다"(같은 키로만 다시 보낸다)를 여기서 가른다.
 */
import { api, unwrap } from '../api/client.ts'
import { type ApiError, fieldProblems, isApiError, isRetryable } from '../api/errors.ts'
import { COMMAND_POLL_RETRY_MS, COMMAND_POLL_WAIT_MS, COMMAND_TRACK_MAX_MS } from '../config.ts'
import { API_ERROR_LABEL, COMMAND_ERROR_LABEL, labelOf, VALIDATION_TYPE_LABEL } from '../lib/labels.ts'
import { getBootMeta, runtime } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { type CommandInput, COMMANDS, type CommandType } from './catalogue.ts'

type CommandOut = Schemas['CommandOut']

/** 본문에 프로필 이름 칸이 있는 명령. 서버는 모델에 없는 칸이 있는 본문을 거절하므로 나머지에는 싣지 않는다. */
const TAKES_NAME: ReadonlySet<CommandType> = new Set(['trading.resume', 'trading.reset', 'settings.set'])

/** 명령 하나를 보낸다. 화면이 믿는 프로필(과 버전)을 함께 실어, 다른 서버나 낡은 상태에는 듣지 않게 한다. */
export async function submitCommand<T extends CommandType>(
  type: T,
  input: CommandInput<T>,
  opts: { idempotencyKey: string; confirmProfile?: string },
): Promise<CommandOut> {
  // 버튼이 먼저 막는다. 누른 뒤에 잠금이 걸린 경우를 위한 마지막 문이다.
  if (runtime.get().lock !== null) throw new Error('locked')
  const { path, version } = COMMANDS[type]
  const { profile } = getBootMeta()
  if (version !== null && input.expectVersion === undefined) {
    throw new Error(`${type}: expectVersion이 없습니다`)
  }
  const { confirmProfile } = opts
  const init = {
    params: { path: input.path, header: { 'Idempotency-Key': opts.idempotencyKey } },
    body: {
      expect: version === null ? { profile } : { profile, version: input.expectVersion },
      ...input.body,
      ...(confirmProfile !== undefined && TAKES_NAME.has(type) ? { confirm_profile: confirmProfile } : {}),
    },
  }
  // 경로와 본문의 짝은 `CommandIO`가 지킨다. 어느 명령이든 응답은 같은 모양이라 한 경로의 타입을 빌린다.
  return unwrap(api.POST(path as '/api/control/kill', init as never))
}

export function isTerminal(status: Schemas['CommandStatus']): boolean {
  return status !== 'pending' && status !== 'running'
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

/** 끝날 때까지 따라간다. 명령은 서버에서 반드시 끝나므로(만료 포함) 잠깐의 장애는 기다렸다 다시 묻는다. */
export async function trackCommand(commandId: number, onUpdate?: (c: CommandOut) => void): Promise<CommandOut> {
  const deadline = new AbortController()
  const timer = setTimeout(() => deadline.abort(), COMMAND_TRACK_MAX_MS)
  try {
    while (!deadline.signal.aborted) {
      try {
        const command = await unwrap(
          api.GET('/api/commands/{id}', {
            params: { path: { id: commandId }, query: { wait_ms: COMMAND_POLL_WAIT_MS } },
            signal: deadline.signal,
          }),
        )
        onUpdate?.(command)
        if (isTerminal(command.status)) return command
      } catch (e) {
        if (deadline.signal.aborted) break
        if (!isRetryable(e)) throw e
        await sleep(COMMAND_POLL_RETRY_MS)
      }
    }
    throw new Error('track_timeout')
  } finally {
    clearTimeout(timer)
  }
}

export type RefusalKind = 'locked' | 'session' | 'escalate' | 'refused' | 'unconfirmed'

export interface Refusal {
  kind: RefusalKind
  message: string
  fields: { loc: string; type: string }[]
  error: ApiError | null
}

export const LOCKED_TEXT = '서버 구성이 화면과 다릅니다 — 새로 고침하세요'
export const UNCONFIRMED_TEXT = '요청이 접수됐는지 확인하지 못했습니다'

/** 서버가 답한 오류의 종류와 문구. 따로 정하지 않은 오류는 사전의 문구를 그대로 쓴다. */
function readApiError(e: ApiError): [RefusalKind, string] {
  const label = labelOf(API_ERROR_LABEL, e.code)
  if (e.status === 401) return ['session', label]
  switch (e.code) {
    case 'expectation_failed':
      return ['locked', label]
    case 'idempotency_key_reuse':
      return ['refused', '요청 키가 겹쳤습니다 — 다시 시도하세요']
    case 'csrf_failed':
      return ['refused', `${label} — 다시 시도하세요`]
    case 'trader_unavailable':
      return ['refused', '트레이더 응답 없음 — 위험을 늘리는 명령은 받을 수 없습니다']
  }
  // 5xx와 읽지 못한 응답은 명령이 원장에 적힌 뒤에 난 것일 수 있다.
  if (e.status === 0 || e.status >= 500 || e.code === 'invalid_response') {
    return ['unconfirmed', `${label} — ${UNCONFIRMED_TEXT}`]
  }
  return ['refused', label]
}

export function classifyRefusal(e: unknown): Refusal {
  if (!isApiError(e)) {
    return e instanceof Error && e.message === 'locked'
      ? { kind: 'locked', message: LOCKED_TEXT, fields: [], error: null }
      : { kind: 'unconfirmed', message: UNCONFIRMED_TEXT, fields: [], error: null }
  }
  const fields = fieldProblems(e)
  if (fields.some((f) => f.loc === 'body.confirm_profile' && f.type === 'confirm_mismatch')) {
    return { kind: 'escalate', message: VALIDATION_TYPE_LABEL.confirm_mismatch, fields, error: e }
  }
  const [kind, message] = readApiError(e)
  return { kind, message, fields, error: e }
}

/**
 * 서버가 요청의 내용을 보고 거절했는가. 그렇다면 앞서 보낸 같은 요청도 접수되지 않았다.
 * 토큰·접속 주소·트레이더 생존은 멱등 키를 찾아보기 전에 검사하므로 앞 요청의 행방을 말해 주지 않고,
 * 키가 이미 쓰였다는 답은 앞 요청이 접수됐다는 뜻이다.
 */
export function isAboutContent({ kind, error }: Refusal): boolean {
  if (kind !== 'refused') return kind === 'escalate'
  return error?.status !== 403 && error?.status !== 503 && error?.code !== 'idempotency_key_reuse'
}

/** 성공하지 못하고 끝난 명령의 이유. 서버가 준 세부는 `error_message`에 따로 있다. */
export function failureText(command: CommandOut): string {
  if (command.status === 'expired') return '시간 안에 처리되지 않아 만료되었습니다'
  return command.error_code === null ? '처리하지 못했습니다' : labelOf(COMMAND_ERROR_LABEL, command.error_code)
}

/**
 * 상태값의 톤. 라벨은 공용 사전(`lib/labels.ts`)의 것만 쓰고, 거기 없는 값은 글자 그대로 보인다
 * (라벨 추가는 요청 W2-28-01).
 */
import { COMMANDS, type CommandType } from '../../commands/index.ts'
import type { Option } from '../../components/ui/index.ts'
import type { Schemas } from '../../lib/schema.ts'
import { kstDateOf, parseInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'

export const AUDIT_OUTCOME_TONE = {
  ok: 'good',
  denied: 'warning',
  error: 'serious',
} satisfies Record<Schemas['AuditOutcome'], Tone>

export const NOTIFICATION_STATUS_TONE = {
  pending: 'info',
  sending: 'info',
  sent: 'good',
  failed: 'serious',
  dropped: 'warning',
} satisfies Record<Schemas['NotificationStatus'], Tone>

export const COMMAND_TYPES = Object.keys(COMMANDS) as CommandType[]

/** 화면이 모르는 명령(서버가 먼저 늘린 것)이면 null. 그때는 받은 글자를 보인다. */
export function commandLabel(type: string): string | null {
  return Object.hasOwn(COMMANDS, type) ? COMMANDS[type as CommandType].label : null
}

/** 사전의 순서대로 선택지를 만든다. */
export function optionsOf<V extends string>(labels: Record<V, string>): Option<V>[] {
  return (Object.keys(labels) as V[]).map((value) => ({ value, label: labels[value] }))
}

/** 하나 고르기의 선택지. 맨 앞이 조건 없음이다. */
export function withAll<V extends string>(options: readonly Option<V>[]): Option<V | ''>[] {
  return [{ value: '', label: '전체' }, ...options]
}

/** 주소를 손으로 고쳐 모르는 값이 들어오면 서버의 422 대신 그 조건만 뺀 목록이 보이게 한다. */
export function known<V extends string>(options: readonly Option<V>[], value: string): V | '' {
  return options.find((option) => option.value === value)?.value ?? ''
}

/** 주소에 적힌 거래일. 달력에 없는 날이면 빈 글자다. `2026-02-30`은 오류 없이 3월 2일로 읽히므로 되돌려 견준다. */
export function knownDate(text: string): string {
  if (!/^20\d{2}-\d{2}-\d{2}$/.test(text)) return ''
  const ms = parseInstant(`${text}T00:00:00+09:00`)
  return !Number.isNaN(ms) && kstDateOf(ms) === text ? text : ''
}

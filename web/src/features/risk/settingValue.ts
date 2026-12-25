/** 런타임 설정 값을 보이고 읽는 규칙. 보내는 값의 형태는 서버의 `normalize_runtime_value`가 받는 것과 같다. */
import { DASH, fmtDec, fmtInt } from '../../lib/format.ts'
import { labelOf, SETTING_CHOICE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

export type Setting = Schemas['RuntimeSettingOut']
export type SettingValue = Setting['value']

export const NO_LIMIT_TEXT = '한도 없음'

const KINDS: ReadonlySet<string> = new Set(['enum', 'bool', 'int', 'decimal'])
const DECIMAL_RE = /^\d+(\.\d+)?$/

/** 이 화면이 입력 칸을 가진 종류인가. */
export function isEditable(item: Setting): boolean {
  return KINDS.has(item.kind)
}

/** 고르는 값(enum, bool)을 먼저, 숫자를 뒤에. 같은 쪽 안에서는 서버의 순서를 지킨다. */
export function choicesFirst(items: readonly Setting[]): Setting[] {
  const isChoice = (item: Setting) => item.kind === 'enum' || item.kind === 'bool'
  return [...items.filter(isChoice), ...items.filter((item) => !isChoice(item))]
}

export function choiceLabel(key: string, value: string): string {
  return labelOf(SETTING_CHOICE_LABEL[key] ?? {}, value)
}

export function settingText(item: Setting, value: SettingValue): string {
  if (value === null) return item.nullable ? NO_LIMIT_TEXT : DASH
  if (item.kind === 'bool') return value === true ? '켬' : '끔'
  if (item.kind === 'enum') return choiceLabel(item.key, String(value))
  const number = typeof value === 'number' ? fmtInt(value) : fmtDec(String(value))
  return `${number}${item.unit ?? ''}`
}

/** 트레이더가 설정을 아직 남기지 않았으면 값도 출처도 `null`이다. 그것을 "한도 없음"으로 읽히게 두지 않는다. */
export function currentText(item: Setting): string {
  return item.source === null ? '알 수 없음' : settingText(item, item.value)
}

/** 받아들이는 범위. 없으면 undefined. */
export function rangeText(item: Setting): string | undefined {
  const bound = (v: string) => settingText(item, item.kind === 'int' ? Number(v) : v)
  const low = item.minimum === null ? null : `${bound(item.minimum)} ${item.min_exclusive ? '초과' : '이상'}`
  const high = item.maximum === null ? null : `${bound(item.maximum)} 이하`
  return [low, high].filter((part) => part !== null).join(', ') || undefined
}

/** 같은 뜻의 값인가. 0.5와 0.50은 같다. 지금 값을 모르면 무엇이든 변경이다. */
export function isUnchanged(item: Setting, next: SettingValue): boolean {
  if (item.source === null) return false
  if (item.kind === 'decimal' && item.value !== null && next !== null) return Number(item.value) === Number(next)
  return item.value === next
}

/** 입력 칸이 지금 들고 있는 것. 보낼 수 있는 값인지는 `readDraft`가 정한다. */
export interface Draft {
  /** 정수는 수(빈 칸이면 null), 나머지는 글자. */
  entry: string | number | null
  noLimit: boolean
}

export function draftOf(item: Setting): Draft {
  const known = item.source !== null && item.value !== null
  const entry = known ? (item.kind === 'int' ? Number(item.value) : String(item.value)) : null
  return { entry, noLimit: item.source !== null && item.value === null && item.nullable }
}

/** 보낼 값, 또는 보낼 수 없는 이유(아직 비어 있을 뿐이면 undefined). */
export type Reading = { ok: true; value: SettingValue } | { ok: false; problem: string | undefined }

export function readDraft(item: Setting, { entry, noLimit }: Draft): Reading {
  if (noLimit && item.nullable) return { ok: true, value: null }
  if (entry === null || entry === '') return { ok: false, problem: undefined }
  if (item.kind === 'enum') return { ok: true, value: entry }
  if (item.kind === 'bool') return { ok: true, value: entry === 'true' }
  if (item.kind === 'int') {
    if (!Number.isInteger(entry)) return { ok: false, problem: '정수로 입력하세요' }
  } else if (/^\d+\.$/.test(String(entry))) {
    // 소수를 치는 중이다. 아직 틀린 것이 아니다.
    return { ok: false, problem: undefined }
  } else if (!DECIMAL_RE.test(String(entry))) {
    return { ok: false, problem: '숫자만 입력하세요(예: 2.5)' }
  }
  if (!inRange(item, Number(entry))) return { ok: false, problem: `범위를 벗어났습니다 — ${rangeText(item)}` }
  return { ok: true, value: entry }
}

function inRange({ minimum, min_exclusive, maximum }: Setting, n: number): boolean {
  if (minimum !== null && (min_exclusive ? n <= Number(minimum) : n < Number(minimum))) return false
  return maximum === null || n <= Number(maximum)
}

/** 스트림 프레임의 타입 별칭과 위치(`<epoch>-<n>`) 읽기. 프레임 모양은 생성된 스키마가 정한다. */
import type { Schemas } from '../lib/schema.ts'

export type EventOut = Schemas['EventOut']
export type HelloFrame = Schemas['HelloFrame']
export type TickFrame = Schemas['TickFrame']
export type QuoteFrame = Schemas['QuoteFrame']
export type QuoteItem = Schemas['QuoteItem']
export type ResetFrame = Schemas['ResetFrame']
export type ByeFrame = Schemas['ByeFrame']

/** 원장 안의 위치. `n`은 이벤트 번호이고, `epoch`가 다르면 다른 원장이라 번호를 견줄 수 없다. */
export interface StreamPosition {
  epoch: string
  n: number
}

const POSITION_RE = /^([0-9a-f]{8})-([0-9]{1,18})$/

export function parsePosition(id: string | null | undefined): StreamPosition | null {
  const m = POSITION_RE.exec(id ?? '')
  return m === null ? null : { epoch: m[1], n: Number(m[2]) }
}

export function formatPosition(p: StreamPosition): string {
  return `${p.epoch}-${p.n}`
}

/** 깨진 프레임 하나가 스트림을 멈추지 않도록, 해석하지 못하면 null을 준다. */
export function parseData<T>(raw: string): T | null {
  try {
    return JSON.parse(raw) as T
  } catch {
    return null
  }
}

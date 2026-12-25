/** 스트림 프레임의 표본. 값은 서버가 만든 계약 픽스처에서 가져오고 여기서 손으로 적지 않는다. */
import type { Schemas } from '../../lib/schema.ts'

export interface ContractFrame<T = unknown> {
  event: string | null
  id: string | null
  model: string
  data: T
  raw: string
}

export interface SseScenario {
  name: string
  given: Record<string, unknown>
  then: { frame: string; id: string | null; data: Record<string, unknown> }[]
  client: Record<string, unknown>
}

export interface SseContract {
  version: number
  contract_version: string
  stream_epoch: string
  frames: Record<string, ContractFrame>
  scenarios: SseScenario[]
}

const files = import.meta.glob<SseContract>('../../api/fixtures/sse_contract.json', { eager: true, import: 'default' })
const [loaded] = Object.values(files)
if (loaded === undefined) throw new Error('api/fixtures/sse_contract.json이 없습니다')
export const contract: SseContract = loaded

/** 받은 쪽이 고쳐도 다른 테스트로 새지 않게 언제나 사본을 준다. */
export function frameData<T = unknown>(name: string): T {
  const frame = contract.frames[name]
  if (frame === undefined) throw new Error(`계약 픽스처에 없는 프레임: ${name}`)
  return structuredClone(frame.data) as T
}

export function helloOf(over: Partial<Schemas['HelloFrame']> = {}): Schemas['HelloFrame'] {
  return { ...frameData<Schemas['HelloFrame']>('hello'), ...over }
}

export function tickOf(over: Partial<Schemas['TickFrame']> = {}): Schemas['TickFrame'] {
  return { ...frameData<Schemas['TickFrame']>('tick'), ...over }
}

/** `n`번 이벤트. `lastEventId`로 쓸 `"<epoch>-<n>"`은 부르는 쪽이 만든다. */
export function eventOf(n: number, over: Partial<Schemas['EventOut']> = {}): Schemas['EventOut'] {
  return { ...frameData<Schemas['EventOut']>('event_order_updated'), id: n, ...over }
}

import { expect, it, vi } from 'vitest'
import { newIdempotencyKey } from './ids.ts'

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

it('idempotency_keys_are_unique_uuids', () => {
  const keys = Array.from({ length: 1_000 }, () => newIdempotencyKey())
  for (const key of keys) expect(key).toMatch(UUID_V4)
  expect(new Set(keys).size).toBe(keys.length)
})

it('idempotency_key_keeps_every_random_digit', () => {
  // 앞의 0이 떨어지면 길이가 달라지고, 판·변형 비트를 잘못 덮으면 서로 다른 난수가 같은 키가 된다.
  const cases: [number, string][] = [
    [0x00, '00000000-0000-4000-8000-000000000000'],
    [0x05, '05050505-0505-4505-8505-050505050505'],
    [0xff, 'ffffffff-ffff-4fff-bfff-ffffffffffff'],
  ]
  for (const [byte, expected] of cases) {
    vi.stubGlobal('crypto', { getRandomValues: (bytes: Uint8Array) => bytes.fill(byte) })
    expect(newIdempotencyKey()).toBe(expected)
  }
})

it('idempotency_key_outside_a_secure_context', () => {
  // 127.0.0.1이 아닌 주소를 http로 열면 `crypto.randomUUID`가 없다. 명령 버튼은 그릴 때 키를 만든다.
  vi.stubGlobal('crypto', { getRandomValues: crypto.getRandomValues.bind(crypto) })
  expect(newIdempotencyKey()).toMatch(UUID_V4)
})

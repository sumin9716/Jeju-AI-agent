import { describe, expect, it } from 'vitest'
import { formatPosition, parseData, parsePosition } from './frames.ts'

describe('스트림 위치', () => {
  it('position_roundtrip', () => {
    const position = { epoch: '0a1b2c3d', n: 1042 }
    expect(formatPosition(position)).toBe('0a1b2c3d-1042')
    expect(parsePosition('0a1b2c3d-1042')).toEqual(position)
  })

  // 서버가 받는 형식과 같다. 다른 것을 실어 보내면 서버는 위치가 없는 것으로 본다.
  it.each([
    null,
    undefined,
    '',
    '1042',
    '0a1b2c3d-',
    '0a1b2c3-1042',
    '0A1B2C3D-1042',
    ' 0a1b2c3d-1042',
    '0a1b2c3d-1042x',
    '0a1b2c3d--1',
    `0a1b2c3d-${'1'.repeat(19)}`,
  ])('parse_position_rejects: %j', (id) => {
    expect(parsePosition(id)).toBeNull()
  })

  it('parse_data_never_throws', () => {
    expect(parseData('{"last_event_id":1}')).toEqual({ last_event_id: 1 })
    expect(parseData('{깨진 본문')).toBeNull()
  })
})

/**
 * 느슨해지는(위험을 늘리는) 변경인가. 규칙은 서버의 `is_loosening`과 같다.
 * 화면에서는 힌트일 뿐이다: 확인 수준을 미리 올려 두 번 일하지 않게 하고, 판정은 서버가 한다.
 */
import type { Schemas } from '../../lib/schema.ts'

export function isLoosening(item: Schemas['RuntimeSettingOut'], next: unknown): boolean {
  const { value: now, looser_is: direction, choices } = item
  // 지금 값을 모르면 서버도 느슨해지는 것으로 보고 이름 확인을 요구한다.
  if (item.source === null) return true
  if (direction === 'neither' || next === now) return false
  if (direction === 'custom') return choices.indexOf(String(next)) > choices.indexOf(String(now))
  // 화면이 모르는 방향이 생기면 엄한 쪽으로 다룬다.
  if (direction !== 'higher' && direction !== 'lower') return true
  // `null`은 한도 없음이라 가장 느슨하다.
  if (now === null || next === null) return (next === null) === (direction === 'higher')
  const change = Number(next) - Number(now)
  return direction === 'higher' ? change > 0 : change < 0
}

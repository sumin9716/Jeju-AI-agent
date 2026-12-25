/** 승인의 남은 시간. 서버 시계로 잰다: 배속·가상 시계에서는 벽시계로 잰 값이 틀린다. */
import type { Schemas } from '../../lib/schema.ts'
import { parseInstant } from '../../lib/time.ts'

/** 남은 초. 첫 틱 전에는 응답에 담긴 값이고, 그것도 없으면 null이다. */
export function remainingS(
  { expires_at, remaining_s }: Pick<Schemas['ApprovalOut'], 'expires_at' | 'remaining_s'>,
  nowMs: number | null,
): number | null {
  if (nowMs === null) return remaining_s
  return Math.max(0, Math.round((parseInstant(expires_at) - nowMs) / 1000))
}

/** 급한 것 먼저. 시각의 소수 자릿수가 섞여 오므로 글자가 아니라 순간으로 비교한다. */
export function bySoonest(a: Schemas['ApprovalOut'], b: Schemas['ApprovalOut']): number {
  return parseInstant(a.expires_at) - parseInstant(b.expires_at) || a.approval_no - b.approval_no
}

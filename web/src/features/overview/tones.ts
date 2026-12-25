/**
 * 공용 사전(`lib/labels.ts`)에 아직 없는 톤. 사전은 다른 패키지의 파일이라 요청(W2-24-01)을 남겼고,
 * 받아들여지면 이 파일을 지우고 사전의 것을 쓴다. 실행의 두 표는 판단 기록 화면의 것과 같은 값이다.
 */
import type { Schemas } from '../../lib/schema.ts'
import type { Tone } from '../../lib/toast.ts'

export const RUN_STATUS_TONE = {
  RUNNING: 'info',
  WAITING_APPROVAL: 'warning',
  DONE: 'neutral',
  FAILED: 'serious',
  SKIPPED: 'neutral',
  ABANDONED: 'warning',
} satisfies Record<Schemas['RunStatus'], Tone>

/** 모델 보류는 옆의 대체 사유 칩이 경고하므로 여기서 한 번 더 물들이지 않는다. */
export const RUN_OUTCOME_TONE = {
  ACTED: 'info',
  NO_ACTION: 'neutral',
  LLM_HOLD: 'neutral',
  SKIPPED: 'neutral',
  STALE: 'warning',
  ERROR: 'serious',
} satisfies Record<Schemas['RunOutcome'], Tone>

export const JOB_RUN_STATUS_TONE = {
  running: 'info',
  ok: 'good',
  skipped: 'neutral',
  error: 'serious',
  missed: 'warning',
  interrupted: 'warning',
} satisfies Record<Schemas['JobRunStatus'], Tone>

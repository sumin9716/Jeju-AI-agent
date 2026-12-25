/**
 * 공용 사전(`lib/labels.ts`)에 아직 없는 톤과 라벨. 사전은 다른 패키지의 파일이라 요청(W2-26-01)을 남겼고,
 * 받아들여지면 이 파일을 지우고 사전의 것을 쓴다.
 */
import { INTENT_REASON_LABEL, labelOf } from '../../lib/labels.ts'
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

export const ITEM_RESULT_TONE = {
  ACCEPTED: 'good',
  CLAMPED: 'info',
  REJECTED: 'warning',
  IMPLICIT: 'neutral',
} satisfies Record<Schemas['ItemResult'], Tone>

export const INTENT_RESULT_TONE = {
  FILLED: 'good',
  PARTIALLY_FILLED: 'info',
  UNFILLED: 'neutral',
  BROKER_REJECTED: 'serious',
  NOT_SENT: 'warning',
} satisfies Record<Schemas['IntentResult'], Tone>

/** 보류가 아닌 행동만 도드라지게 한다. */
export const DECISION_ACTION_TONE = {
  ENTER: 'info',
  HOLD: 'neutral',
  TIGHTEN_STOP: 'info',
  REDUCE_HALF: 'info',
  EXIT: 'info',
} satisfies Record<Schemas['DecisionAction'], Tone>

export const DATA_QUALITY_TONE = {
  ok: 'neutral',
  stale_or_missing: 'warning',
  inconsistent: 'warning',
} satisfies Record<Schemas['DataQuality'], Tone>

/** 모델 호출의 실패는 어느 것이든 눈에 띄게 한다. */
export function callTone(status: Schemas['DecisionStatus']): Tone {
  return status === 'OK' ? 'good' : 'warning'
}

/** `RunOut.timings`의 단계 이름(`agent.md` 9.2절 `finalize`). */
export const RUN_STEP_LABEL: Record<string, string> = {
  pre: '입력 준비',
  decide: '모델 판단',
  total: '전체',
}

/** 검증기가 항목을 버린 사유(`agent.md` 6.1절). 서버는 `V7 over_cycle_limit`처럼 규칙 번호를 붙여 준다. */
const ITEM_REJECT_LABEL: Record<string, string> = {
  not_finite: '숫자가 아닌 값',
  entries_not_allowed: '신규 진입이 막힌 상태',
  data_quality: '입력 데이터 품질 미달',
  missing_value: '새 손절 값 없음',
  no_stop: '비교할 손절가 없음',
  not_tighter: '지금 손절보다 느슨함',
  over_cycle_limit: '사이클당 진입 수 초과',
}

/** 모르는 사유면 null. 그때는 받은 글자를 그대로 보인다. */
export function rejectLabel(reason: string): string | null {
  const code = /^V\d+ ([a-z_]+)/.exec(reason)?.[1]
  return code !== undefined && Object.hasOwn(ITEM_REJECT_LABEL, code) ? (ITEM_REJECT_LABEL[code] ?? null) : null
}

/** 리스크 규칙의 이름(아키텍처 10.1절의 표). */
const RULE_LABEL: Record<string, string> = {
  B00: '카나리 제한',
  B01: '거래 상태',
  B02: '진입 허용',
  B03: '진입 시간대',
  B04: '시스템 상태',
  B05: '일일 손실',
  B06: '낙폭',
  B07: '연속 손실',
  B08: '진입 횟수',
  B09: '시장 국면',
  B10: '종목 자격',
  B11: '종목 상태',
  B12: '시세 신선도',
  B13: '가격 범위',
  B14: '스프레드',
  B15: '유동성',
  B16: '보유 종목 수',
  B17: '재진입 제한',
  B18: '확신도',
  B19: '가격 이탈',
  B20: '손절 폭',
  B21: '손익비',
  B22: '비용 대비 기대',
  B23: '보유 기간',
  B30: '수량 산정',
  B40: '가격 산정',
  B50: '현금',
  B60: '승인 여부',
  S01: '거래 상태',
  S02: '주문 시간대',
  S03: '보유 확인',
  S04: '매도 가능 수량',
  S05: '종목 상태',
  S06: '진행 중 주문',
  S07: '최소 보유 시간',
  S08: '종목 차단',
  S09: '시세 신선도',
  S10: '가격 산정',
  P1: '거래 상태',
  P2: '의도 유효 시한',
  P3: '주문 시간대',
  P4: '종목 상태',
  P5: '시세 신선도',
  P6: '가격 재확인',
  P7: '자금과 수량',
  P8: '진행 중 주문',
  P9: '절대 한도',
}

/**
 * 의도의 사유. 리스크가 거절한 의도에는 사유 코드 대신 거절한 규칙의 번호가 온다. 번호는 로그·텔레그램과
 * 맞춰 보는 데 쓰므로 이름 앞에 남긴다.
 */
export function intentReason(reason: string | null): string {
  return reason !== null && Object.hasOwn(RULE_LABEL, reason)
    ? `${reason} ${RULE_LABEL[reason]}`
    : labelOf(INTENT_REASON_LABEL, reason)
}

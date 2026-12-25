/**
 * 공용 사전(`lib/labels.ts`)에 아직 없는 톤과 규칙 이름. 사전은 다른 패키지의 파일이라 요청(W2-25-01)을
 * 남겼고, 받아들여지면 이 파일을 지우고 사전의 것을 쓴다.
 */
import { INTENT_REASON_LABEL, labelOf } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { Tone } from '../../lib/toast.ts'

export const INTENT_RESULT_TONE = {
  FILLED: 'good',
  PARTIALLY_FILLED: 'info',
  UNFILLED: 'neutral',
  BROKER_REJECTED: 'serious',
  NOT_SENT: 'warning',
} satisfies Record<Schemas['IntentResult'], Tone>

export const ITEM_RESULT_TONE = {
  ACCEPTED: 'good',
  CLAMPED: 'info',
  REJECTED: 'warning',
  IMPLICIT: 'neutral',
} satisfies Record<Schemas['ItemResult'], Tone>

export const RISK_DECISION_TONE = {
  APPROVE: 'good',
  APPROVE_REDUCED: 'warning',
  REJECT: 'serious',
} satisfies Record<Schemas['RiskDecision'], Tone>

export const RULE_OUTCOME_TONE = {
  PASS: 'neutral',
  CLAMP: 'info',
  REDUCE: 'warning',
  REJECT: 'serious',
  SKIP: 'neutral',
} satisfies Record<Schemas['RuleOutcome'], Tone>

export const APPROVAL_STATUS_TONE = {
  pending: 'warning',
  approved: 'good',
  denied: 'serious',
  expired: 'warning',
  canceled: 'neutral',
} satisfies Record<Schemas['ApprovalStatus'], Tone>

export const ORDER_ACTION_STATE_TONE = {
  PENDING: 'neutral',
  SENDING: 'info',
  ACKED: 'info',
  REJECTED: 'serious',
  UNKNOWN: 'critical',
  NOT_SENT: 'neutral',
  CONFIRMED: 'good',
  MOOT: 'neutral',
} satisfies Record<Schemas['OrderActionState'], Tone>

export const DELIVERY_TONE = {
  NOT_SENT: 'neutral',
  AMBIGUOUS: 'warning',
  RESPONDED: 'neutral',
} satisfies Record<Schemas['Delivery'], Tone>

/** 리스크 규칙의 이름(아키텍처 10.1절의 표). 서버는 `B14` 같은 번호만 준다. */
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

/** 'B14 스프레드'. 번호는 로그·텔레그램과 맞춰 보는 데 쓰므로 함께 둔다. */
export function ruleName(id: string): string {
  return Object.hasOwn(RULE_LABEL, id) ? `${id} ${RULE_LABEL[id]}` : id
}

/** 의도의 사유. 리스크가 거절한 의도에는 사유 코드 대신 거절한 규칙의 번호가 온다. */
export function intentReason(reason: string | null): string {
  return reason !== null && Object.hasOwn(RULE_LABEL, reason) ? ruleName(reason) : labelOf(INTENT_REASON_LABEL, reason)
}

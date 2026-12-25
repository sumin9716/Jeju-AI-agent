/**
 * 이 화면이 함께 쓰는 말과 색. 톤 표와 규칙 이름은 공용 사전(`lib/labels.ts`)에 아직 없는 것이다(요청 W2-27-05,
 * W2-25-01). 같은 상태가 화면마다 다른 색이 되지 않게 값을 주문 화면(`orders/terms.ts`), 활동 화면(`activity/terms.ts`)과
 * 맞춘다.
 */
import { TRADING_STATE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { Tone } from '../../lib/toast.ts'

/** 새 원장에는 아직 상태가 없다. */
export const NO_STATE = '상태 없음'

/** 꺼진 버튼의 이유와 대화상자가 같은 말을 쓴다. */
export function whereText(control: Schemas['ControlStateOut'] | undefined): string {
  if (control === undefined) return '거래 상태를 아직 모릅니다'
  return `지금 상태: ${control.state === null ? NO_STATE : TRADING_STATE_LABEL[control.state]}`
}

export const APPROVAL_STATUS_TONE = {
  pending: 'warning',
  approved: 'good',
  denied: 'serious',
  expired: 'warning',
  canceled: 'neutral',
} satisfies Record<Schemas['ApprovalStatus'], Tone>

export const RISK_DECISION_TONE = {
  APPROVE: 'good',
  APPROVE_REDUCED: 'warning',
  REJECT: 'serious',
} satisfies Record<Schemas['RiskDecision'], Tone>

/** `CLAMP`는 판정을 바꾸지 않는다. 카나리 단계의 진입에는 언제나 하나 있으므로 경고로 물들이지 않는다. */
export const RULE_OUTCOME_TONE = {
  PASS: 'neutral',
  SKIP: 'neutral',
  CLAMP: 'info',
  REDUCE: 'warning',
  REJECT: 'serious',
} satisfies Record<Schemas['RuleOutcome'], Tone>

export const NOTIFICATION_STATUS_TONE = {
  pending: 'info',
  sending: 'info',
  sent: 'good',
  failed: 'serious',
  dropped: 'warning',
} satisfies Record<Schemas['NotificationStatus'], Tone>

/** 리스크 규칙의 이름. 서버는 `B14` 같은 번호만 준다. 값은 frontend.md 8.2절의 것이고 주문·판단 화면과 같다. */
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

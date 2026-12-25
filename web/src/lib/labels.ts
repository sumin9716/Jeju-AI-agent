/**
 * 한국어 라벨 사전. 화면은 enum 값을 그대로 보이지 않고 여기서 이름을 가져다 쓴다.
 * 스키마의 enum은 `satisfies Record<…>`로 묶어, 서버에 값이 늘면 타입 검사가 멈춘다.
 * 스키마가 `string`인 값은 모르는 값이 올 수 있으므로 `labelOf`로 읽는다.
 */
import { DASH } from './format.ts'
import type { Schemas } from './schema.ts'
import type { Tone } from './toast.ts'

/** 사전에 없으면 값 그대로, 값이 없으면 대시. */
export function labelOf(map: Record<string, string>, value: string | null | undefined): string {
  if (value === null || value === undefined) return DASH
  return Object.hasOwn(map, value) ? (map[value] ?? value) : value
}

// ── 거래 상태와 시장 ────────────────────────────────────────────────

export const TRADING_STATE_LABEL = {
  RUNNING: '실행 중',
  PAUSED: '일시정지',
  HALTED: '자동 중단',
  KILLED: '긴급 정지',
} satisfies Record<Schemas['TradingState'], string>

export const TRADING_STATE_TONE = {
  RUNNING: 'good',
  PAUSED: 'warning',
  HALTED: 'serious',
  KILLED: 'critical',
} satisfies Record<Schemas['TradingState'], Tone>

export const STATE_REASON_LABEL = {
  operator: '운영자 일시정지',
  startup: '시작 직후 대기',
  fresh_ledger: '새 원장',
  market_not_open: '장 개시 미확인',
  daily_loss: '일일 손실 한도',
  consecutive_losses: '연속 손실',
  drawdown: '낙폭 한도',
  reconcile_mismatch: '대사 불일치',
  execution_fault: '실행 계층 장애',
  order_path_fault: '주문 경로 장애',
  broker_auth: '브로커 인증 실패',
  ledger_fault: '원장 장애',
  crash_loop: '반복 비정상 종료',
  calendar_missing: '거래일 캘린더 없음',
  operator_kill: '운영자 긴급 정지',
  account_mismatch: '계좌 불일치',
} satisfies Record<Schemas['StateReason'], string>

export const AUTO_RELEASE_LABEL: Record<string, string> = {
  next_trading_day: '다음 거래일에 자동 해제',
  calendar_row: '캘린더가 등록되면 자동 해제',
  open_confirmed: '장 개시가 확인되면 자동 해제',
}
/** `auto_release`가 null인 사유. 사람이 풀어야 한다. */
export const NO_AUTO_RELEASE_LABEL = '수동 초기화 필요'

export const SESSION_PHASE_LABEL = {
  CLOSED_DAY: '휴장일',
  PRE_OPEN: '장 시작 전',
  OPENING_AUCTION: '시가 동시호가',
  CONTINUOUS: '정규장',
  CLOSING_AUCTION: '종가 동시호가',
  POST_CLOSE: '장 마감 후',
} satisfies Record<Schemas['SessionPhase'], string>

export const DAY_KIND_LABEL = {
  normal: '정상',
  late_open: '지연 개장',
  early_close: '조기 마감',
  special: '특별 일정',
  weekend: '주말',
  holiday: '공휴일',
  year_end_closed: '연말 휴장',
  manual_closed: '수동 휴장',
} satisfies Record<Schemas['DayKind'], string>

export const ENV_LABEL = {
  sim: '시뮬레이터',
  mock: '모의투자',
  prod: '실전투자',
} satisfies Record<Schemas['KiwoomEnv'], string>

export const TRADING_MODE_LABEL = {
  live: '주문 전송',
  paper: '주문 미전송',
} satisfies Record<Schemas['TradingMode'], string>

export const CLOCK_KIND_LABEL = {
  system: '실시간',
  scaled: '배속',
  virtual: '가상',
} satisfies Record<Schemas['ClockKind'], string>

/** 환경과 모드를 한 문장으로. 모의 화면이 실전으로, 실전 화면이 모의로 읽히지 않게 하는 문구다. */
export function modeOf(meta: { env: string; trading_mode: string }): { text: string; tone: Tone } {
  switch (`${meta.env}/${meta.trading_mode}`) {
    case 'sim/live':
    case 'sim/paper':
      return { text: '시뮬레이터 · 가상 시장 — 키움에 연결하지 않습니다', tone: 'neutral' }
    case 'mock/paper':
      return { text: '모의투자 시세 · 주문 미전송 — 의도만 기록합니다', tone: 'neutral' }
    case 'mock/live':
      return { text: '모의투자 · 주문 전송 — 키움 모의투자 서버로 주문이 나갑니다', tone: 'info' }
    case 'prod/paper':
      return { text: '실전 시세 · 주문 미전송 — 실제 주문은 나가지 않습니다', tone: 'warning' }
    case 'prod/live':
      return { text: '실전투자 · 실제 주문 — 실제 자금이 거래됩니다', tone: 'critical' }
    default:
      // 모르는 조합은 가장 위험하다고 본다. 값을 그대로 보여 사람이 확인하게 한다.
      return { text: `알 수 없는 모드 — ${meta.env} / ${meta.trading_mode}`, tone: 'critical' }
  }
}

export const SIDE_LABEL = { BUY: '매수', SELL: '매도' } satisfies Record<Schemas['Side'], string>

export const ORDER_TYPE_LABEL = { LIMIT: '지정가', MARKET: '시장가' } satisfies Record<Schemas['OrderType'], string>

export const MARKET_LABEL = { KOSPI: '코스피', KOSDAQ: '코스닥' } satisfies Record<Schemas['Market'], string>

export const INSTRUMENT_CLASS_LABEL = {
  STOCK: '주식',
  ETF: 'ETF',
  ETN: 'ETN',
} satisfies Record<Schemas['InstrumentClass'], string>

export const INSTRUMENT_FLAG_LABEL = {
  administrative: '관리종목',
  investment_caution: '투자주의',
  investment_warning: '투자경고',
  investment_risk: '투자위험',
  overheated: '단기과열',
  trading_halt: '거래정지',
  liquidation: '정리매매',
  unfaithful_disclosure: '불성실공시',
  new_listing: '신규상장',
  preferred: '우선주',
  spac: '스팩',
  credit_restricted: '신용 제한',
  other: '기타',
} satisfies Record<Schemas['InstrumentFlag'], string>

export const WATCH_ROLE_LABEL = {
  trade: '매매 후보',
  regime: '시장 지표',
  holding: '보유',
} satisfies Record<Schemas['WatchRole'], string>

export const CALENDAR_STATUS_LABEL = {
  final: '확정',
  projected: '예상',
} satisfies Record<Schemas['CalendarYearStatus'], string>

// ── 의도와 주문 ────────────────────────────────────────────────────

export const INTENT_SOURCE_LABEL = {
  AGENT: '에이전트',
  STOP: '보호 청산',
  MANUAL: '수동',
  EOD: '장 마감 정리',
  RECOVERY: '복구',
} satisfies Record<Schemas['IntentSource'], string>

export const INTENT_PURPOSE_LABEL = {
  ENTRY: '진입',
  EXIT_DISCRETIONARY: '판단 청산',
  EXIT_PROTECTIVE: '보호 청산',
  EXIT_MANUAL: '수동 청산',
  EXIT_EOD: '마감 청산',
} satisfies Record<Schemas['IntentPurpose'], string>

export const INTENT_STATE_LABEL = {
  RISK_REJECTED: '리스크 거절',
  AWAITING_APPROVAL: '승인 대기',
  APPROVED: '승인됨',
  DENIED: '거부됨',
  EXPIRED: '만료',
  CANCELED: '취소됨',
  SHADOWED: '기록만(페이퍼)',
  SUBMITTING: '주문 진행 중',
  DONE: '완료',
} satisfies Record<Schemas['IntentState'], string>

export const INTENT_STATE_TONE = {
  RISK_REJECTED: 'neutral',
  AWAITING_APPROVAL: 'warning',
  APPROVED: 'info',
  DENIED: 'neutral',
  EXPIRED: 'neutral',
  CANCELED: 'neutral',
  SHADOWED: 'info',
  SUBMITTING: 'info',
  DONE: 'neutral',
} satisfies Record<Schemas['IntentState'], Tone>

export const INTENT_RESULT_LABEL = {
  FILLED: '전량 체결',
  PARTIALLY_FILLED: '일부 체결',
  UNFILLED: '미체결 종료',
  BROKER_REJECTED: '브로커 거절',
  NOT_SENT: '미전송',
} satisfies Record<Schemas['IntentResult'], string>

export const INTENT_REASON_LABEL: Record<string, string> = {
  approval_denied: '승인 거부',
  approval_expired: '승인 만료',
  valid_until_passed: '유효 시한 경과',
  run_abandoned: '실행 중단',
  trading_killed: '긴급 정지',
  trading_paused: '일시정지',
  trading_halted: '자동 중단',
  operator_cancel: '운영자 취소',
  shutdown_drain: '종료 정리',
  session_closed: '장 종료',
  paper_mode: '페이퍼 모드',
  chain_finished: '주문 사슬 종료',
}

export const ORDER_STATE_LABEL = {
  PENDING_SUBMIT: '전송 대기',
  SUBMITTING: '전송 중',
  SUBMITTED: '접수',
  PARTIALLY_FILLED: '부분 체결',
  CANCEL_PENDING: '취소 중',
  UNKNOWN: '상태 미상',
  FILLED: '체결 완료',
  CANCELED: '취소됨',
  REJECTED: '거절',
  EXPIRED: '만료',
  NOT_SENT: '미전송',
} satisfies Record<Schemas['OrderState'], string>

export const ORDER_STATE_TONE = {
  PENDING_SUBMIT: 'neutral',
  SUBMITTING: 'neutral',
  SUBMITTED: 'info',
  PARTIALLY_FILLED: 'info',
  CANCEL_PENDING: 'warning',
  UNKNOWN: 'critical',
  FILLED: 'good',
  CANCELED: 'neutral',
  REJECTED: 'serious',
  EXPIRED: 'neutral',
  NOT_SENT: 'neutral',
} satisfies Record<Schemas['OrderState'], Tone>

export const ORDER_REASON_LABEL: Record<string, string> = {
  limiter_timeout: '호출 한도 대기 초과',
  resend_exhausted: '재전송 소진',
  kill_before_send: '전송 전 긴급 정지',
  shutdown_before_send: '전송 전 종료',
  recovery_not_sent: '복구: 미전송 확인',
  recovery_unknown: '복구: 미상',
  shutdown_inflight: '전송 중 종료',
  ambiguous: '응답 모호',
  rate_limited_refusal: '호출 한도 거절',
  tripwire: '안전장치 발동',
  broker_rejected: '브로커 거절',
  broker_side: '브로커 측 처리',
  absent_proven: '부재 확인',
  eod_expired: '장 마감 만료',
  cancel_confirmed: '취소 확인',
  operator_adopt: '운영자 채택',
  operator_declared_absent: '운영자 부재 확정',
}

export const ORDER_ATTRIBUTION_LABEL = {
  certain: '확정',
  adopted: '채택',
  ambiguous: '모호',
  late_adopted: '늦은 채택',
} satisfies Record<Schemas['OrderAttribution'], string>

export const CANCEL_REASON_LABEL = {
  STALE: '오래된 주문',
  TTL: '유효 시간 경과',
  REPRICE: '가격 재조정',
  EOD: '장 마감',
  PREEMPT: '청산 우선',
  OPERATOR: '운영자',
  KILL: '긴급 정지',
  SHUTDOWN: '종료',
  DUPLICATE: '중복',
} satisfies Record<Schemas['CancelReason'], string>

export const ORDER_ACTION_STATE_LABEL = {
  PENDING: '대기',
  SENDING: '전송 중',
  ACKED: '접수',
  REJECTED: '거절',
  UNKNOWN: '미상',
  NOT_SENT: '미전송',
  CONFIRMED: '확인됨',
  MOOT: '불필요',
} satisfies Record<Schemas['OrderActionState'], string>

export const FILL_KIND_LABEL = { EXEC: '체결', ADJ: '정정' } satisfies Record<Schemas['FillKind'], string>

export const FILL_SOURCE_LABEL = {
  ws: '실시간',
  rest: '조회',
  recovery: '복구',
  rest_trueup: '조회 보정',
  eod_audit: '마감 점검',
} satisfies Record<Schemas['FillSource'], string>

export const FEE_TAX_SOURCE_LABEL = {
  estimated: '추정',
  broker: '브로커 확정',
  missing: '없음',
} satisfies Record<Schemas['FeeTaxSource'], string>

export const DELIVERY_LABEL = {
  NOT_SENT: '미전송',
  AMBIGUOUS: '모호',
  RESPONDED: '응답 받음',
} satisfies Record<Schemas['Delivery'], string>

// ── 리스크와 승인 ──────────────────────────────────────────────────

export const RISK_STAGE_LABEL = {
  GATE: '사전 심사',
  PRESUBMIT: '전송 직전',
} satisfies Record<Schemas['RiskStage'], string>

export const RISK_DECISION_LABEL = {
  APPROVE: '통과',
  APPROVE_REDUCED: '축소 통과',
  REJECT: '거절',
} satisfies Record<Schemas['RiskDecision'], string>

export const RULE_OUTCOME_LABEL = {
  PASS: '통과',
  CLAMP: '조정',
  REDUCE: '축소',
  REJECT: '거절',
  SKIP: '해당 없음',
} satisfies Record<Schemas['RuleOutcome'], string>

export const PRICE_STYLE_LABEL = {
  MARKETABLE_LIMIT: '즉시 체결 지정가',
  PASSIVE_LIMIT: '대기 지정가',
  EXIT_NORMAL: '일반 청산',
  EXIT_URGENT: '긴급 청산',
} satisfies Record<Schemas['PriceStyle'], string>

export const SIZE_CONSTRAINT_LABEL = {
  requested: '요청 수량',
  risk: '거래당 위험',
  weight: '종목 비중',
  exposure: '총 노출',
  cash: '현금',
  liquidity: '유동성',
  turnover: '거래대금',
  order: '주문 금액 한도',
  canary: '카나리',
  sellable: '매도 가능 수량',
} satisfies Record<Schemas['SizeConstraint'], string>

export const APPROVAL_STATUS_LABEL = {
  pending: '대기',
  approved: '승인',
  denied: '거부',
  expired: '만료',
  canceled: '취소',
} satisfies Record<Schemas['ApprovalStatus'], string>

// ── 실행과 판단 ────────────────────────────────────────────────────

export const RUN_KIND_LABEL = { cycle: '정기', manual: '수동' } satisfies Record<Schemas['RunKind'], string>

export const RUN_STATUS_LABEL = {
  RUNNING: '실행 중',
  WAITING_APPROVAL: '승인 대기',
  DONE: '완료',
  FAILED: '실패',
  SKIPPED: '건너뜀',
  ABANDONED: '중단됨',
} satisfies Record<Schemas['RunStatus'], string>

export const RUN_OUTCOME_LABEL = {
  ACTED: '주문 의도 생성',
  NO_ACTION: '조치 없음',
  LLM_HOLD: '모델 보류',
  SKIPPED: '건너뜀',
  STALE: '시한 초과 폐기',
  ERROR: '오류',
} satisfies Record<Schemas['RunOutcome'], string>

export const SKIP_REASON_LABEL = {
  llm_mode_off: '판단 꺼짐',
  trading_killed: '긴급 정지',
  not_in_session: '장중 아님',
  account_stale: '계좌 정보 오래됨',
  market_data_stale: '시세 오래됨',
  llm_budget_exhausted: 'LLM 예산 소진',
  nothing_to_decide: '판단 대상 없음',
  no_material_change: '의미 있는 변화 없음',
} satisfies Record<Schemas['SkipReason'], string>

export const DECISION_STATUS_LABEL = {
  OK: '정상',
  TIMEOUT: '시간 초과',
  REFUSED: '모델 거부',
  TRUNCATED: '응답 잘림',
  SCHEMA_FAILED: '스키마 불일치',
  INVALID_OUTPUT: '검증 실패',
  EMPTY_OUTPUT: '빈 응답',
  UNEXPECTED_STOP: '예상 밖 종료',
  RATE_LIMITED: '호출 한도',
  REQUEST_REJECTED: '요청 거절',
  API_ERROR: 'API 오류',
  CONNECTION_ERROR: '연결 오류',
  CANCELLED: '취소됨',
  DISABLED: '비활성',
  BREAKER_OPEN: '차단기 열림',
  STALE_DISCARDED: '시한 초과 폐기',
  INTERNAL_ERROR: '내부 오류',
} satisfies Record<Schemas['DecisionStatus'], string>

export const DECISION_RECORD_STATUS_LABEL = {
  OK: '모델 판단',
  HOLD_FALLBACK: '보류 대체',
} satisfies Record<Schemas['DecisionRecordStatus'], string>

export const DECISION_ITEM_KIND_LABEL = {
  E: '진입 후보',
  H: '보유 종목',
} satisfies Record<Schemas['DecisionItemKind'], string>

export const DECISION_ACTION_LABEL = {
  ENTER: '진입',
  HOLD: '보류',
  TIGHTEN_STOP: '손절 조임',
  REDUCE_HALF: '절반 축소',
  EXIT: '청산',
} satisfies Record<Schemas['DecisionAction'], string>

export const ITEM_RESULT_LABEL = {
  ACCEPTED: '채택',
  CLAMPED: '조정 채택',
  REJECTED: '기각',
  IMPLICIT: '암묵 보류',
} satisfies Record<Schemas['ItemResult'], string>

export const CONVICTION_LABEL = {
  low: '낮음',
  medium: '보통',
  high: '높음',
} satisfies Record<Schemas['Conviction'], string>

export const SIZE_BUCKET_LABEL = {
  quarter: '1/4',
  half: '1/2',
  full: '전체',
} satisfies Record<Schemas['SizeBucket'], string>

export const ENTRY_STYLE_LABEL = {
  marketable_limit: '즉시 체결',
  passive_limit: '대기',
} satisfies Record<Schemas['EntryStyle'], string>

export const MARKET_VIEW_LABEL = {
  risk_on: '위험 선호',
  neutral: '중립',
  risk_off: '위험 회피',
} satisfies Record<Schemas['MarketView'], string>

export const DATA_QUALITY_LABEL = {
  ok: '정상',
  stale_or_missing: '오래됨·누락',
  inconsistent: '불일치',
} satisfies Record<Schemas['DataQuality'], string>

export const EVIDENCE_TAG_LABEL = {
  trend: '추세',
  breakout: '돌파',
  pullback: '눌림',
  momentum: '모멘텀',
  volume: '거래량',
  vwap: 'VWAP',
  orderbook: '호가',
  regime: '시장 국면',
  stop_near: '손절 근접',
  target_near: '목표 근접',
  cost: '비용',
  time_in_trade: '보유 기간',
  data_quality: '데이터 품질',
} satisfies Record<Schemas['EvidenceTag'], string>

export const OUTCOME_HORIZON_LABEL = {
  '15m': '15분 뒤',
  '60m': '60분 뒤',
  close: '종가',
  '1d': '1거래일 뒤',
  '3d': '3거래일 뒤',
} satisfies Record<Schemas['OutcomeHorizon'], string>

// ── 포지션과 보호 계획 ─────────────────────────────────────────────

export const PLAN_STATE_LABEL = {
  ACTIVE: '감시 중',
  EXITING: '청산 중',
  CLOSED: '종료',
} satisfies Record<Schemas['PlanState'], string>

export const STOP_KIND_LABEL = {
  initial: '초기',
  tightened: '조임',
  breakeven: '본전',
  trailing: '추적',
} satisfies Record<Schemas['StopKind'], string>

export const PLAN_ORIGIN_LABEL = {
  decision: '판단',
  default: '기본값',
  manual: '수동',
} satisfies Record<Schemas['PlanOrigin'], string>

export const PLAN_EVENT_LABEL = {
  open: '계획 시작',
  tighten: '손절 조임',
  breakeven: '본전 이동',
  trail: '추적 갱신',
  trigger: '발동',
  rearm: '재무장',
  close: '종료',
  manual: '수동 변경',
} satisfies Record<Schemas['PlanEventKind'], string>

export const POSITION_ORIGIN_LABEL = {
  AGENT: '에이전트',
  EXTERNAL: '외부',
} satisfies Record<Schemas['PositionOrigin'], string>

// ── 대사와 차단 ────────────────────────────────────────────────────

export const RECONCILE_SCOPE_LABEL = {
  ORDERS: '주문',
  POSITIONS: '잔고',
  FULL: '전체',
  EOD: '마감',
} satisfies Record<Schemas['ReconcileScope'], string>

export const RECONCILE_TRIGGER_LABEL = {
  schedule: '정기',
  event: '이벤트',
  command: '수동',
  startup: '시작',
  ensure_fresh: '신선도 확인',
  pre_market: '장 전',
  close: '장 마감',
} satisfies Record<Schemas['ReconcileTrigger'], string>

export const RECONCILE_OUTCOME_LABEL = {
  CLEAN: '일치',
  HEALED: '자동 보정',
  BLOCKING: '차단 차이',
  FAILED: '실패',
} satisfies Record<Schemas['ReconcileOutcome'], string>

export const RECONCILE_OUTCOME_TONE = {
  CLEAN: 'good',
  HEALED: 'info',
  BLOCKING: 'critical',
  FAILED: 'serious',
} satisfies Record<Schemas['ReconcileOutcome'], Tone>

export const DIFF_CODE_LABEL = {
  FOREIGN_ORDER: '외부 주문',
  ORDER_MISMATCH: '주문 불일치',
  FILL_GAP: '체결 누락',
  FILL_EXCESS: '체결 초과',
  SIDE_MISMATCH: '매매 방향 불일치',
  POSITION_MISMATCH: '잔고 불일치',
  UNEXPECTED_POSITION: '예상 밖 보유',
  CASH_DIFF: '예수금 차이',
} satisfies Record<Schemas['DiffCode'], string>

export const DIFF_SEVERITY_LABEL = {
  info: '정보',
  warning: '주의',
  blocking: '차단',
} satisfies Record<Schemas['DiffSeverity'], string>

export const DIFF_ACTION_LABEL = {
  healed: '보정됨',
  blocked: '종목 차단',
  halted: '거래 중단',
  recorded: '기록만',
} satisfies Record<Schemas['DiffAction'], string>

export const SYMBOL_BLOCK_REASON_LABEL = {
  UNKNOWN_ORDER: '미상 주문',
  FOREIGN_ORDER: '외부 주문',
  POSITION_MISMATCH: '잔고 불일치',
  UNEXPECTED_POSITION: '예상 밖 보유',
  SIDE_MISMATCH: '방향 불일치',
  FILL_EXCESS: '체결 초과',
  LATE_ADOPTION: '늦은 채택',
  AMBIGUOUS_ADOPTION: '모호한 채택',
  TRIPWIRE: '안전장치',
  SYMBOL_REJECTED: '종목 거절',
  OPERATOR: '운영자',
} satisfies Record<Schemas['SymbolBlockReason'], string>

export const BLOCK_SCOPE_LABEL = { ALL: '전체', ENTRY: '신규 진입만' } satisfies Record<Schemas['BlockScope'], string>

export const FLATTEN_SCOPE_LABEL = {
  all: '전 종목',
  symbol: '한 종목',
} satisfies Record<Schemas['FlattenScope'], string>

export const CANCEL_SCOPE_LABEL = {
  all: '전체 미체결',
  entries: '진입 주문만',
} satisfies Record<Schemas['CancelScope'], string>

export const EXIT_URGENCY_LABEL = {
  normal: '보통',
  urgent: '긴급',
} satisfies Record<Schemas['ExitUrgency'], string>

export const RESOLVE_ACTION_LABEL = {
  adopt: '브로커 주문으로 채택',
  declare_absent: '브로커에 없음으로 확정',
} satisfies Record<Schemas['ResolveAction'], string>

export const DIFF_RESOLVE_LABEL = {
  accept_broker: '브로커 값 채택',
  keep_block: '차단 유지',
} satisfies Record<Schemas['DiffResolveAction'], string>

// ── 명령·운영 ──────────────────────────────────────────────────────

export const COMMAND_STATUS_LABEL = {
  pending: '대기열',
  running: '실행 중',
  succeeded: '성공',
  failed: '실패',
  rejected: '거절',
  expired: '만료',
} satisfies Record<Schemas['CommandStatus'], string>

export const COMMAND_STATUS_TONE = {
  pending: 'info',
  running: 'info',
  succeeded: 'good',
  failed: 'serious',
  rejected: 'serious',
  expired: 'warning',
} satisfies Record<Schemas['CommandStatus'], Tone>

export const COMMAND_SOURCE_LABEL = {
  dashboard: '대시보드',
  telegram: '텔레그램',
  cli: 'CLI',
  system: '시스템',
} satisfies Record<Schemas['CommandSource'], string>

export const AUDIT_OUTCOME_LABEL = {
  ok: '성공',
  denied: '거부',
  error: '오류',
} satisfies Record<Schemas['AuditOutcome'], string>

export const SEVERITY_LABEL = {
  debug: '디버그',
  info: '정보',
  notice: '알림',
  warning: '주의',
  error: '오류',
  critical: '치명',
} satisfies Record<Schemas['Severity'], string>

export const SEVERITY_TONE = {
  debug: 'neutral',
  info: 'neutral',
  notice: 'info',
  warning: 'warning',
  error: 'serious',
  critical: 'critical',
} satisfies Record<Schemas['Severity'], Tone>

export const COMPONENT_STATUS_LABEL = {
  starting: '시작 중',
  ok: '정상',
  degraded: '저하',
  down: '중단',
  stopping: '종료 중',
  stopped: '종료됨',
  disabled: '비활성',
} satisfies Record<Schemas['ComponentStatus'], string>

export const COMPONENT_STATUS_TONE = {
  starting: 'info',
  ok: 'good',
  degraded: 'warning',
  down: 'critical',
  stopping: 'info',
  stopped: 'neutral',
  disabled: 'neutral',
} satisfies Record<Schemas['ComponentStatus'], Tone>

export const COMPONENT_LABEL: Record<string, string> = {
  trader: '트레이더',
  api: 'API',
  broker: '브로커',
  stream: '시세 스트림',
  scheduler: '스케줄러',
  agent: '에이전트',
  telegram: '텔레그램',
}

export const JOB_LABEL = {
  plan_day: '일정 수립',
  morning_notice: '아침 알림',
  broker_warmup: '브로커 예열',
  pre_market: '장 전 점검',
  market_open_check: '개장 확인',
  intraday_cycle: '장중 판단',
  pre_close: '마감 전 정리',
  close: '장 마감 처리',
  eod_report: '일일 리포트',
  maintenance_daily: '일일 정비',
} satisfies Record<Schemas['JobId'], string>

export const JOB_TRIGGER_LABEL = {
  schedule: '예약',
  catch_up: '따라잡기',
  manual: '수동',
  boot: '시작',
  virtual: '가상 시계',
} satisfies Record<Schemas['JobTrigger'], string>

export const JOB_RUN_STATUS_LABEL = {
  running: '실행 중',
  ok: '완료',
  skipped: '건너뜀',
  error: '오류',
  missed: '놓침',
  interrupted: '중단됨',
} satisfies Record<Schemas['JobRunStatus'], string>

export const NOTIFICATION_STATUS_LABEL = {
  pending: '대기',
  sending: '전송 중',
  sent: '전송됨',
  failed: '실패',
  dropped: '버림',
} satisfies Record<Schemas['NotificationStatus'], string>

export const ARTIFACT_KIND_LABEL = {
  backup_ledger: '원장 백업',
  backup_checkpoints: '체크포인트 백업',
  export_md: '내보내기(MD)',
  export_csv: '내보내기(CSV)',
  daily_report_md: '일일 리포트(MD)',
  conformance_jsonl: '적합성 기록',
  other: '기타',
} satisfies Record<Schemas['ArtifactKind'], string>

export const SETTING_SOURCE_LABEL = {
  default: '기본값',
  env: '환경 변수',
  runtime: '런타임 변경',
} satisfies Record<Schemas['SettingSource'], string>

export const RATE_SOURCE_LABEL = {
  seed: '내장값',
  operator: '운영자 입력',
  calibrated: '보정값',
} satisfies Record<Schemas['RateSource'], string>

export const RATE_CONFIDENCE_LABEL = {
  verified: '검증됨',
  recall: '미검증 기억값',
  measured: '실측',
  expired: '기한 지남',
} satisfies Record<Schemas['RateConfidence'], string>

export const TOPIC_LABEL: Record<string, string> = {
  system: '시스템',
  trading: '거래 상태',
  command: '명령',
  scheduler: '스케줄러',
  market: '시장',
  agent: '에이전트',
  risk: '리스크',
  approval: '승인',
  intent: '의도',
  order: '주문',
  fill: '체결',
  position: '포지션',
  account: '계좌',
  reconcile: '대사',
  broker: '브로커',
  security: '보안',
  notify: '알림',
  report: '리포트',
  conformance: '적합성',
}

/** 설정 키 → 선택지 → 라벨. 여기 없는 키의 선택지는 값 그대로 보인다. */
export const SETTING_CHOICE_LABEL: Record<string, Record<string, string>> = {
  APPROVAL_MODE: {
    manual: '전부 수동 승인',
    manual_above: '문턱 금액 초과만 수동',
    auto: '자동 승인',
  },
  LLM_MODE: { off: '판단 끔', rules: '규칙 기반', llm: 'LLM' },
}

// ── 오류 문구 ──────────────────────────────────────────────────────

/** `ApiErrorCode` 전부. 그 타입은 위층(`api/errors.ts`)에 있어 여기서는 같은 합집합을 적는다. */
export const API_ERROR_LABEL = {
  bad_request: '요청 형식이 올바르지 않습니다',
  unauthenticated: '로그인이 필요합니다',
  origin_rejected: '허용되지 않은 접속 주소입니다',
  csrf_failed: '보안 토큰이 맞지 않습니다',
  not_found: '대상을 찾을 수 없습니다',
  idempotency_key_reuse: '요청 키가 다른 요청에 쓰였습니다',
  expectation_failed: '서버 프로필이 화면과 다릅니다',
  payload_too_large: '요청이 너무 큽니다',
  unsupported_media_type: '지원하지 않는 형식입니다',
  validation_error: '입력값을 확인하세요',
  idempotency_key_required: '요청 키가 없습니다',
  login_throttled: '로그인 시도가 너무 많습니다',
  internal_error: '서버 오류가 발생했습니다',
  ledger_unavailable: '원장이 잠시 응답하지 않습니다',
  shutting_down: '서버가 종료 중입니다',
  trader_unavailable: '트레이더가 응답하지 않습니다',
  login_unavailable: '대시보드 로그인이 설정되지 않았습니다',
  network: '서버에 연결할 수 없습니다',
  invalid_response: '서버 응답을 해석할 수 없습니다',
} satisfies Record<Schemas['ErrorCode'] | 'network' | 'invalid_response', string>

export const COMMAND_ERROR_LABEL = {
  invalid_payload: '요청 내용이 올바르지 않습니다',
  unknown_type: '알 수 없는 명령입니다',
  state_forbidden: '현재 거래 상태에서는 할 수 없습니다',
  precondition_failed: '전제 조건이 맞지 않습니다',
  expectation_failed: '그 사이 상태가 바뀌었습니다 — 새 값을 확인하고 다시 시도하세요',
  not_found: '대상을 찾을 수 없습니다',
  disabled: '이 구성에서는 꺼져 있는 기능입니다',
  market_closed: '장이 열려 있지 않습니다',
  job_running: '같은 작업이 이미 실행 중입니다',
  broker_unavailable: '브로커에 연결할 수 없습니다',
  timeout: '처리 시간이 초과되었습니다',
  interrupted: '처리 도중 중단되었습니다(재시작)',
  handler_error: '처리 중 오류가 발생했습니다',
} satisfies Record<Schemas['CommandErrorCode'], string>

export const VALIDATION_TYPE_LABEL: Record<string, string> = {
  range_too_wide: '기간이 너무 깁니다',
  range_inverted: '시작이 끝보다 늦습니다',
  conflict: '함께 쓸 수 없는 조건입니다',
  too_many: '항목이 너무 많습니다',
  confirm_mismatch: '프로필 이름이 일치하지 않습니다',
}
/** 위 표에 없는 검증 오류. 원래 이름(`string_too_short` 등)은 사람에게 뜻이 없다. */
export const VALIDATION_TYPE_FALLBACK = '값이 올바르지 않습니다'

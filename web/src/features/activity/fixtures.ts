/** 활동 화면의 표본. 날짜는 2026-12-23(수)이고 종목은 지어낸 것이다. */
import type { Schemas } from '../../lib/schema.ts'

const TRADE_DATE = '2026-12-23'
export const RUN_ID = 'run:2026-12-23:cycle:0910'
export const INTENT_ID = 'int:run:2026-12-23:cycle:0910:E:C01'

/** `payload`는 넘긴 것으로 통째로 바뀐다(대상 링크가 그 안의 id를 보기 때문이다). */
export function anActivity(id: number, over: Partial<Schemas['EventOut']> = {}): Schemas['EventOut'] {
  return {
    id,
    ts: '2026-12-23T00:10:00.120000Z',
    type: 'system.component_status',
    topic: 'system',
    severity: 'info',
    subject: null,
    symbol: null,
    correlation: null,
    trade_date: TRADE_DATE,
    summary_ko: `사건 ${id}`,
    payload: {},
    ...over,
  }
}

/** 실제로 나는 모양의 이벤트들. 최신이 앞이다. */
export const EVENTS = {
  items: [
    anActivity(1041, {
      type: 'fill.recorded',
      topic: 'fill',
      severity: 'notice',
      subject: '31',
      symbol: '005930',
      correlation: INTENT_ID,
      summary_ko: '체결: 가나전자 매수 10주 71,500원',
      payload: { fill_id: 31, order_id: 17, symbol: '005930', side: 'BUY', qty: 10, price: 71_500 },
    }),
    anActivity(1040, {
      type: 'order.updated',
      topic: 'order',
      subject: '17',
      symbol: '005930',
      correlation: INTENT_ID,
      summary_ko: '주문 FILLED 체결 10/10',
      payload: { order_id: 17, state: 'FILLED', filled_qty: 10, canceled_qty: 0 },
    }),
    anActivity(1039, {
      type: 'intent.created',
      topic: 'intent',
      subject: INTENT_ID,
      symbol: '005930',
      correlation: INTENT_ID,
      summary_ko: '의도 생성: 가나전자 매수 10주',
      payload: { intent_id: INTENT_ID, source: 'AGENT', purpose: 'ENTRY', symbol: '005930', qty: 10 },
    }),
    anActivity(1038, {
      type: 'agent.run_finished',
      topic: 'agent',
      subject: RUN_ID,
      summary_ko: '정기 판단을 마쳤습니다: 진입 1건',
      payload: { run_id: RUN_ID, kind: 'cycle', status: 'DONE', outcome: 'ACTED', n_entries: 1, elapsed_ms: 2140 },
    }),
    anActivity(1037, {
      type: 'reconcile.diff_found',
      topic: 'reconcile',
      severity: 'warning',
      subject: '212',
      symbol: '000660',
      summary_ko: '대사 차이 POSITION_MISMATCH ·000660 — blocked',
      payload: { diff_id: 9, code: 'POSITION_MISMATCH', severity: 'blocking', action: 'blocked' },
    }),
    anActivity(1036, {
      type: 'broker.auth_failed',
      topic: 'broker',
      severity: 'error',
      summary_ko: '브로커 인증에 실패했습니다',
      payload: { fatal: false, latched: false },
    }),
  ],
  last_id: 1041,
  next_cursor: null,
} satisfies Schemas['EventPage']

export const AUDIT = {
  items: [
    {
      id: 88,
      at: '2026-12-23T00:12:00Z',
      actor: 'dashboard:operator',
      source: 'dashboard',
      action: 'command:trading.pause',
      target: null,
      command_id: 7,
      outcome: 'ok',
      ip: '10.0.0.4',
      user_agent: 'Mozilla/5.0',
      detail: { reason: '점검' },
    },
    {
      id: 87,
      at: '2026-12-23T00:01:00Z',
      actor: 'operator',
      source: 'dashboard',
      action: 'login',
      target: 'operator',
      command_id: null,
      outcome: 'denied',
      ip: '10.0.0.9',
      user_agent: null,
      detail: { failures: 3 },
    },
  ],
  next_cursor: null,
} satisfies Schemas['AuditPage']

export function aCommandRow(over: Partial<Schemas['CommandRowOut']> = {}): Schemas['CommandRowOut'] {
  return {
    command_id: 7,
    type: 'trading.pause',
    status: 'succeeded',
    source: 'dashboard',
    actor: 'dashboard:operator',
    priority: 5,
    payload: { reason: '점검' },
    result: { state: 'PAUSED' },
    error_code: null,
    error_message: null,
    created_at: '2026-12-23T00:12:00Z',
    claimed_at: '2026-12-23T00:12:00.200000Z',
    finished_at: '2026-12-23T00:12:01Z',
    expires_at: '2026-12-23T00:13:00Z',
    ...over,
  }
}

export const COMMAND_ROWS = {
  items: [
    aCommandRow({ command_id: 9, type: 'scheduler.run_job', status: 'running', finished_at: null, result: null }),
    aCommandRow({
      command_id: 8,
      type: 'agent.run_now',
      status: 'rejected',
      source: 'telegram',
      actor: 'telegram:4242',
      payload: {},
      result: null,
      error_code: 'market_closed',
      error_message: '지금은 CLOSED 단계입니다',
    }),
    aCommandRow(),
    aCommandRow({ command_id: 6, type: 'future.command', source: 'cli', actor: 'cli:root', payload: {}, result: {} }),
  ],
  next_cursor: null,
} satisfies Schemas['CommandPage']

export function aNotification(over: Partial<Schemas['NotificationOut']> = {}): Schemas['NotificationOut'] {
  return {
    id: 55,
    kind: 'fill.recorded',
    op: 'send',
    status: 'sent',
    priority: 5,
    dedupe_key: 'fill:31',
    event_id: 1041,
    approval_id: null,
    edit_of_id: null,
    telegram_message_id: 901,
    attempts: 1,
    created_at: '2026-12-23T00:10:00Z',
    next_attempt_at: null,
    expires_at: null,
    sent_at: '2026-12-23T00:10:01Z',
    last_error: null,
    drop_reason: null,
    text_html: '<b>[SIM] 체결</b>\n가나전자 매수 10주 71,500원',
    ...over,
  }
}

export const NOTIFICATIONS = {
  items: [
    aNotification({
      id: 57,
      kind: 'approval.requested',
      status: 'pending',
      approval_id: 'apr:01',
      attempts: 2,
      sent_at: null,
      last_error: 'HTTP 502',
      text_html: '<b>[SIM] 승인 요청 12</b>\n가나전자 10주 매수',
    }),
    aNotification({
      id: 56,
      kind: 'command.result',
      status: 'failed',
      attempts: 8,
      sent_at: null,
      last_error: 'HTTP 400: 메시지 형식 오류',
      drop_reason: 'rejected',
    }),
    aNotification(),
  ],
  next_cursor: null,
} satisfies Schemas['NotificationPage']

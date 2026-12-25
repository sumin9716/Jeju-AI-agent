import type { ReactNode } from 'react'
import { EnumChip, Timeline, type TimelineItem } from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtQty } from '../../lib/format.ts'
import {
  APPROVAL_STATUS_LABEL,
  CONVICTION_LABEL,
  DECISION_ACTION_LABEL,
  EVIDENCE_TAG_LABEL,
  INTENT_PURPOSE_LABEL,
  INTENT_RESULT_LABEL,
  INTENT_SOURCE_LABEL,
  INTENT_STATE_LABEL,
  INTENT_STATE_TONE,
  ITEM_RESULT_LABEL,
  labelOf,
  ORDER_ATTRIBUTION_LABEL,
  ORDER_REASON_LABEL,
  ORDER_STATE_LABEL,
  ORDER_STATE_TONE,
  PRICE_STYLE_LABEL,
  RISK_STAGE_LABEL,
  SIZE_BUCKET_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { Fact, Facts } from './Facts.tsx'
import { Instant, NeedsOperator, OrderLink, TextLink } from './parts.tsx'
import {
  APPROVAL_STATUS_TONE,
  INTENT_RESULT_TONE,
  intentReason,
  ITEM_RESULT_TONE,
  RISK_DECISION_TONE,
} from './terms.ts'
import { Verdict } from './Verdict.tsx'

type Detail = Schemas['IntentDetailOut']

function Body({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-1 gap-1.5">{children}</div>
}

/** 수량을 적지 않은 매도는 팔 수 있는 전량이다. 매수면 규모만 정해 두고 수량은 리스크가 산정한다. */
function requestedQty(i: Schemas['IntentOut']): string | null {
  if (i.requested_qty !== null) return fmtQty(i.requested_qty)
  return i.side === 'SELL' ? '전량' : null
}

function intentStep({ intent: i }: Detail): TimelineItem {
  return {
    id: 'intent',
    title: '의도',
    at: i.created_at,
    tone: 'info',
    body: (
      <Body>
        <Facts>
          <Fact label="출처">{INTENT_SOURCE_LABEL[i.source]}</Fact>
          <Fact label="목적">{INTENT_PURPOSE_LABEL[i.purpose]}</Fact>
          <Fact label="요청 수량">{requestedQty(i)}</Fact>
          <Fact label="규모">{i.size_bucket && SIZE_BUCKET_LABEL[i.size_bucket]}</Fact>
          <Fact label="가격 방식">{PRICE_STYLE_LABEL[i.price_style]}</Fact>
          <Fact label="유효 시한">
            <Instant at={i.valid_until} />
          </Fact>
        </Facts>
        <p>{i.rationale_ko}</p>
      </Body>
    ),
  }
}

function decisionStep({ intent, decision_item: d }: Detail): TimelineItem {
  if (d === null) {
    return {
      id: 'decision',
      title: '판단 항목 없음',
      body: (
        <p className="text-ink-2">
          {intent.source === 'AGENT'
            ? '이 의도에 이어진 판단 항목을 찾지 못했습니다.'
            : `에이전트의 판단을 거치지 않은 의도입니다(출처: ${INTENT_SOURCE_LABEL[intent.source]}).`}
        </p>
      ),
    }
  }
  return {
    id: 'decision',
    title: '판단 항목',
    tone: ITEM_RESULT_TONE[d.result],
    body: (
      <Body>
        <Facts>
          <Fact label="행동">{DECISION_ACTION_LABEL[d.action]}</Fact>
          <Fact label="확신도">{d.conviction && CONVICTION_LABEL[d.conviction]}</Fact>
          <Fact label="검증">
            <EnumChip value={d.result} labels={ITEM_RESULT_LABEL} tones={ITEM_RESULT_TONE} />
          </Fact>
          <Fact label="근거">
            {d.evidence.length === 0 ? null : d.evidence.map((tag) => EVIDENCE_TAG_LABEL[tag]).join(', ')}
          </Fact>
        </Facts>
        {d.text_ko !== null && <p>{d.text_ko}</p>}
        {intent.run_id !== null && (
          <p>
            <TextLink to={`/decisions/${intent.run_id}`}>이 판단을 한 실행 보기</TextLink>
          </p>
        )}
      </Body>
    ),
  }
}

function verdictSteps({ verdicts }: Detail): TimelineItem[] {
  if (verdicts.length === 0) {
    return [
      { id: 'verdict', title: '리스크 판정 없음', body: <p className="text-ink-2">남아 있는 판정 기록이 없습니다.</p> },
    ]
  }
  return verdicts.map((v, n) => ({
    id: `verdict-${n}`,
    title: `리스크 판정(${RISK_STAGE_LABEL[v.stage]})`,
    at: v.evaluated_at,
    tone: RISK_DECISION_TONE[v.decision],
    body: <Verdict verdict={v} />,
  }))
}

function approvalStep({ intent, approval: a }: Detail): TimelineItem {
  if (a === null) {
    return intent.requires_approval
      ? {
          id: 'approval',
          title: '승인',
          tone: 'warning',
          body: <p className="text-ink-2">승인이 필요한 의도인데 승인 요청의 기록이 없습니다.</p>,
        }
      : { id: 'approval', title: '승인 불필요' }
  }
  return {
    id: 'approval',
    title: '승인',
    at: a.resolved_at ?? a.requested_at,
    tone: APPROVAL_STATUS_TONE[a.status],
    body: (
      <Body>
        <Facts>
          <Fact label="상태">
            <EnumChip value={a.status} labels={APPROVAL_STATUS_LABEL} tones={APPROVAL_STATUS_TONE} />
          </Fact>
          <Fact label="요청">
            <Instant at={a.requested_at} />
          </Fact>
          <Fact label="만료">
            <Instant at={a.expires_at} />
          </Fact>
          <Fact label="처리">{a.resolved_at && <Instant at={a.resolved_at} />}</Fact>
          <Fact label="처리자">{a.resolved_by}</Fact>
          <Fact label="예상 금액">{fmtKRW(a.est_cost_krw)}</Fact>
        </Facts>
        {a.note !== null && <p>메모: {a.note}</p>}
      </Body>
    ),
  }
}

function orderSteps({ orders }: Detail): TimelineItem[] {
  if (orders.length === 0) {
    return [{ id: 'order', title: '주문 없음', body: <p className="text-ink-2">브로커에 낸 주문이 없습니다.</p> }]
  }
  return orders.map((o) => ({
    id: `order-${o.id}`,
    title: (
      <>
        {o.seq}번째 주문 — <OrderLink id={o.id}>주문 {o.id}</OrderLink>
      </>
    ),
    at: o.created_at,
    tone: ORDER_STATE_TONE[o.state],
    body: (
      <Facts>
        <Fact label="상태">
          <EnumChip value={o.state} labels={ORDER_STATE_LABEL} tones={ORDER_STATE_TONE} />
        </Fact>
        <Fact label="사유">{o.state_reason && labelOf(ORDER_REASON_LABEL, o.state_reason)}</Fact>
        <Fact label="수량">{fmtQty(o.qty)}</Fact>
        <Fact label="가격">{o.limit_price === null ? '시장가' : fmtKRW(o.limit_price)}</Fact>
        <Fact label="체결">{fmtQty(o.filled_qty)}</Fact>
        <Fact label="브로커 주문번호">
          {o.broker_order_no === null ? DASH : <code className="font-mono">{o.broker_order_no}</code>}
        </Fact>
        <Fact label="귀속">{o.attribution && ORDER_ATTRIBUTION_LABEL[o.attribution]}</Fact>
      </Facts>
    ),
  }))
}

function resultStep({ intent: i }: Detail): TimelineItem {
  return {
    id: 'result',
    title: '결과',
    at: i.updated_at,
    tone: i.result === null ? INTENT_STATE_TONE[i.state] : INTENT_RESULT_TONE[i.result],
    body: (
      <Body>
        <Facts>
          <Fact label="상태">
            <EnumChip value={i.state} labels={INTENT_STATE_LABEL} tones={INTENT_STATE_TONE} />
          </Fact>
          <Fact label="결과">
            <EnumChip value={i.result} labels={INTENT_RESULT_LABEL} tones={INTENT_RESULT_TONE} />
          </Fact>
          <Fact label="사유">{i.state_reason && intentReason(i.state_reason)}</Fact>
          <Fact label="체결 수량">{fmtQty(i.filled_qty)}</Fact>
          <Fact label="체결 금액">{fmtKRW(i.filled_amount_krw)}</Fact>
        </Facts>
        {i.needs_operator && (
          <p>
            <NeedsOperator />
          </p>
        )}
      </Body>
    ),
  }
}

/** 의도 하나가 지나온 길. 왜 샀고 무엇이 통과시켰으며 어떻게 끝났는지를 위에서 아래로 읽는다. */
export function ChainTimeline({ detail }: { detail: Detail }) {
  return (
    <Timeline
      items={[
        intentStep(detail),
        decisionStep(detail),
        ...verdictSteps(detail),
        approvalStep(detail),
        ...orderSteps(detail),
        resultStep(detail),
      ]}
    />
  )
}

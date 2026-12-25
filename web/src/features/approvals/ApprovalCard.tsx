/**
 * 승인 한 건. 승인과 거부는 확인 창 없이 한 번에 나가므로 카드가 스스로 지킨다: 진행 중이거나 만료됐거나
 * 버튼이 막 나타났거나 밀렸으면 누를 수 없고, 접수됐는지 모르면 같은 요청만 다시 보낼 수 있다.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import { type CommandPhase, type CommandState, useCommand } from '../../commands/index.ts'
import { Banner, Button, KeyValueList, SymbolCell } from '../../components/ui/index.ts'
import { useServerNow } from '../../lib/clock.ts'
import { DASH, fmtKRW, fmtPct, fmtPrice, fmtQty } from '../../lib/format.ts'
import {
  APPROVAL_STATUS_LABEL,
  COMMAND_ERROR_LABEL,
  INTENT_PURPOSE_LABEL,
  PRICE_STYLE_LABEL,
  SIDE_LABEL,
} from '../../lib/labels.ts'
import { setApprovalTrayOpen } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { Countdown } from './Countdown.tsx'
import { remainingS } from './remaining.ts'

type Approval = Schemas['ApprovalOut']
type Decision = CommandState<'approval.decide'>
type Verdict = Schemas['ApprovalVerdict']

// CONFIG-REQUEST(APPROVAL_SETTLE_MS, number, 600, 판정 버튼이 나타나거나 밀린 뒤 클릭을 받지 않는 시간)
const APPROVAL_SETTLE_MS = 600

const VERDICT_LABEL = { approve: '승인', deny: '거부' } satisfies Record<Verdict, string>

/** 다시 판정할 수 있는 단계. 나머지는 가는 중이거나 성공해서 목록에서 빠지기를 기다리는 중이다. */
const OPEN_PHASES: ReadonlySet<CommandPhase> = new Set(['idle', 'failed', 'rejected', 'expired'])

/** 이 화면이 보낸 판정 하나. */
export interface Sent {
  approval: Approval
  verdict: Verdict
  /** `sending` 결과를 기다린다. `applied` 반영됐다. `open` 반영되지 않았거나 어떻게 됐는지 모른다. */
  step: 'sending' | 'applied' | 'open'
}

export interface ApprovalCardProps {
  approval: Approval
  /** 대기 목록에 있다. 아니면 보낸 판정의 결말을 보이려고 남긴 카드다. */
  listed: boolean
  sent: Sent | undefined
  /** 앞에 놓인 카드들. 이것이 바뀌면 카드의 자리가 바뀐 것이다. */
  place: string
  /** 카드가 새로 그려져도 이어지도록 밖에 적어 둔다. null이면 지운다. */
  remember: (id: string, sent: Sent | null) => void
}

export function ApprovalCard({ approval, listed, sent, place, remember }: ApprovalCardProps) {
  const { approval_id, approval_no, summary_ko, est_cost_krw, intent, run_id } = approval
  const { state, blocked, submit, retry, reset } = useCommand('approval.decide')
  const { phase, unconfirmed } = state

  const left = remainingS(approval, useServerNow())
  const expired = left !== null && left <= 0
  // 트레이더가 만료시키면 목록에서 빠진다. 폴링을 기다리지 않고 한 번 다시 읽는다.
  const qc = useQueryClient()
  useEffect(() => {
    if (expired) void qc.invalidateQueries({ queryKey: ['approvals'] })
  }, [expired, qc])

  const follow = (verdict: Verdict, attempt: Promise<Decision>) => {
    remember(approval_id, { approval, verdict, step: 'sending' })
    void attempt.then((after) => {
      remember(approval_id, { approval, verdict, step: after.phase === 'succeeded' ? 'applied' : 'open' })
    })
  }
  const decide = (verdict: Verdict) => {
    // 끝난 시도 뒤에는 새 요청으로 시작한다. 진행 중인 것을 버리고 다시 보내는 일은 없다.
    if (phase === 'failed' || phase === 'expired') reset()
    follow(verdict, submit({ path: { approval_id }, body: { verdict } }))
  }
  /** 결말을 읽었다. 목록에 남아 있으면 아직 처리되지 않은 것이라 처음 모습으로 돌아가 다시 판정할 수 있다. */
  const dismiss = () => {
    reset()
    remember(approval_id, null)
  }

  const working = (sent !== undefined && sent.step !== 'open') || !OPEN_PHASES.has(phase)
  /** 이 판정은 끝났고 반영되지 않았다. 또는 반영됐는지 모르는 채로 목록에서 빠졌다. */
  const over = phase === 'rejected' || (!listed && sent?.step === 'open')
  return (
    <article data-testid="approval-card" aria-label={`승인 ${approval_no}번`} className="card grid gap-3 bg-plane">
      <div className="flex min-h-7 flex-wrap items-center justify-between gap-2">
        <span className="text-table text-ink-2">승인 {approval_no}번</span>
        {/* 이미 처리된 승인의 남은 시간은 뜻이 없다. */}
        {!over && <Countdown no={approval_no} left={left} />}
      </div>
      <h3 className="text-title font-bold">{summary_ko}</h3>
      <p>
        <span className="block text-table text-ink-2">예상 금액</span>
        <strong className="text-stat">{fmtKRW(est_cost_krw)}</strong>
      </p>
      {intent !== null && <IntentBrief intent={intent} />}
      {run_id !== null && (
        <Link
          to={`/decisions/${run_id}`}
          // 승인함은 화면을 덮는다. 열어 둔 채로는 이동한 화면이 보이지 않는다.
          onClick={() => setApprovalTrayOpen(false)}
          className="w-fit text-table underline decoration-axis underline-offset-4 hover:decoration-ink"
        >
          이 판단의 실행 보기
        </Link>
      )}
      {over ? (
        <Ending id={approval_id} state={state} onClose={dismiss} />
      ) : (
        <>
          <Problem state={state} blocked={blocked} />
          {unconfirmed && sent !== undefined ? (
            <Button
              variant="primary"
              disabled={blocked !== null}
              pending={working}
              onClick={() => follow(sent.verdict, retry())}
            >
              같은 요청 다시 보내기({VERDICT_LABEL[sent.verdict]})
            </Button>
          ) : (
            <Verdicts
              // 앞의 카드가 바뀌어 밀려온 버튼도 막 나타난 것과 같다. 뒤에 붙은 카드는 자리를 바꾸지 않아 상관없다.
              key={place}
              no={approval_no}
              closed={working || expired || blocked !== null}
              busy={working ? sent?.verdict : undefined}
              onPress={decide}
            />
          )}
        </>
      )}
    </article>
  )
}

/**
 * 한 번 클릭에 실제 주문이 나간다. 막 나타난 버튼은 잠시 받지 않는다: 승인함을 연 더블 클릭의 두 번째나 다른 카드를
 * 누르려던 클릭이 거기에 떨어진다.
 */
function Verdicts({
  no,
  closed,
  busy,
  onPress,
}: {
  no: number
  closed: boolean
  /** 처리 중인 판정. */
  busy: Verdict | undefined
  onPress: (verdict: Verdict) => void
}) {
  const [settled, setSettled] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(true), APPROVAL_SETTLE_MS)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div className="grid grid-cols-2 gap-3">
      {(['deny', 'approve'] as const).map((verdict) => (
        <VerdictButton
          key={verdict}
          verdict={verdict}
          no={no}
          disabled={closed || !settled}
          busy={busy === verdict}
          onPress={() => onPress(verdict)}
        />
      ))}
    </div>
  )
}

function VerdictButton({
  verdict,
  no,
  disabled,
  busy,
  onPress,
}: {
  verdict: Verdict
  no: number
  disabled: boolean
  busy: boolean
  onPress: () => void
}) {
  const label = VERDICT_LABEL[verdict]
  return (
    <Button
      variant={verdict === 'approve' ? 'primary' : 'default'}
      className="min-h-11 font-bold"
      disabled={disabled}
      pending={busy}
      aria-label={`승인 ${no}번 ${label}${busy ? ' 처리 중' : ''}`}
      onClick={onPress}
      data-testid={`btn-${verdict}`}
    >
      {busy ? '처리 중' : label}
    </Button>
  )
}

function IntentBrief({ intent }: { intent: Schemas['IntentBriefOut'] }) {
  const { side, purpose, qty, requested_qty, ref_price, limit_price, stop_loss_pct, take_profit_pct } = intent
  const cut = requested_qty !== null && requested_qty !== qty
  const hasExits = stop_loss_pct !== null || take_profit_pct !== null
  return (
    <>
      <KeyValueList
        items={[
          { label: '종목', value: <SymbolCell symbol={intent.symbol} name={intent.name} /> },
          {
            label: '매매',
            value: (
              <>
                <strong className={side === 'BUY' ? 'dir-up' : 'dir-down'}>{SIDE_LABEL[side]}</strong> ·{' '}
                {INTENT_PURPOSE_LABEL[purpose]}
              </>
            ),
          },
          { label: '수량', value: cut ? `${fmtQty(qty)}(요청 ${fmtQty(requested_qty)})` : fmtQty(qty) },
          { label: '기준가 · 지정가', value: `${fmtPrice(ref_price)} · ${fmtPrice(limit_price)}` },
          { label: '가격 방식', value: PRICE_STYLE_LABEL[intent.price_style] },
          { label: '손절 · 익절', value: hasExits ? `${fmtPct(stop_loss_pct)} · ${fmtPct(take_profit_pct)}` : DASH },
        ]}
      />
      <div>
        <span className="block text-table text-ink-2">근거</span>
        <p>{intent.rationale_ko}</p>
      </div>
    </>
  )
}

/** 아직 다시 해 볼 수 있는 문제. 누르기 전이거나 순조로우면 아무것도 보이지 않는다. */
function Problem({ state: { phase, refusal, command }, blocked }: { state: Decision; blocked: string | null }) {
  if (refusal !== null) {
    // 접수된 뒤의 거절은 실패가 아니라 결과를 아직 모르는 것이다.
    return <Banner tone={phase === 'idle' ? 'serious' : 'warning'} role="alert" title={refusal.message} />
  }
  if (phase === 'failed' || phase === 'expired') {
    return (
      <Banner tone="serious" role="alert" title={failureOf(command)}>
        다시 판정할 수 있습니다.
      </Banner>
    )
  }
  return blocked === null ? null : <Banner tone="warning" role="status" title={blocked} />
}

function failureOf(command: Decision['command']): string {
  if (command?.status === 'expired') return '시간 안에 처리되지 않아 판정이 반영되지 않았습니다'
  const code = command?.error_code ?? null
  return code === null ? '판정을 처리하지 못했습니다' : COMMAND_ERROR_LABEL[code]
}

/**
 * 반영되지 않은 판정의 결말. 대개 다른 곳에서 먼저 처리됐거나 만료된 것이라 승인의 실제 상태를 읽어 보인다.
 * 거절된 것과 결과를 모르는 것을 섞지 않는다.
 */
function Ending({ id, state: { phase, command }, onClose }: { id: string; state: Decision; onClose: () => void }) {
  // 이력에서 열어 본 적이 있으면 옛 답이 먼저 온다. 언제나 다시 읽고, 대기 중이라는 답은 새로 읽은 것만 믿는다.
  const { data, isError, isFetchedAfterMount } = useQuery({ ...q.approvals.detail(id), refetchOnMount: 'always' })
  const rejected = phase === 'rejected'
  const status = data?.approval.status
  if (status === undefined || (status === 'pending' && (isError || !isFetchedAfterMount))) {
    const what = rejected ? '판정이 거절되었습니다' : '대기 목록에서 빠졌습니다'
    const failed = rejected ? `${what}: ${failureOf(command)}` : '판정 결과를 확인하지 못했습니다'
    return (
      <Banner
        tone="warning"
        role="alert"
        title={isError ? failed : `${what} — 상태를 확인하고 있습니다`}
        action={<Button onClick={onClose}>닫기</Button>}
      />
    )
  }
  if (status === 'pending') {
    return (
      <Banner tone="serious" role="alert" title={failureOf(command)} action={<Button onClick={onClose}>다시 판정</Button>}>
        이 승인은 아직 대기 중입니다.
      </Banner>
    )
  }
  const by = data?.approval.resolved_by ?? null
  const title = `이미 ${APPROVAL_STATUS_LABEL[status]} 처리되었습니다${by === null ? '' : `(${by})`}`
  return <Banner tone="warning" role="alert" title={title} action={<Button onClick={onClose}>닫기</Button>} />
}

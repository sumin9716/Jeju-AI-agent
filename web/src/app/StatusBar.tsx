/** 상태 줄. 어느 화면에서든 거래 상태와 멈추는 버튼이 같은 자리에 있다. */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { q } from '../api/keys.ts'
import { CommandButton } from '../commands/index.ts'
import { Button, StatusBadge } from '../components/ui/index.ts'
import { APPROVAL_URGENT_S } from '../config.ts'
import { useServerClock, useServerNow } from '../lib/clock.ts'
import { DASH, fmtDec } from '../lib/format.ts'
import {
  COMPONENT_STATUS_LABEL,
  COMPONENT_STATUS_TONE,
  SESSION_PHASE_LABEL,
  STATE_REASON_LABEL,
  TRADING_STATE_LABEL,
  TRADING_STATE_TONE,
} from '../lib/labels.ts'
import { isTraderResponding, setApprovalTrayOpen, type StreamPhase, useRuntime } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { fmtDate, fmtTime, isoOf, parseInstant } from '../lib/time.ts'
import type { Tone } from '../lib/toast.ts'
import { UserMenu } from './UserMenu.tsx'

type TradingState = Schemas['TradingState']

/** 자동 중단과 긴급 정지로 바뀌는 순간만 한 번 읽어 준다. 처음 알게 된 상태는 바뀐 것이 아니다. */
function StateAnnouncer({ state }: { state: TradingState | null | undefined }) {
  const previous = useRef(state)
  const [message, setMessage] = useState('')
  useEffect(() => {
    if (state === undefined || state === previous.current) return
    const first = previous.current === undefined
    previous.current = state
    if (!first) setMessage(state === 'HALTED' || state === 'KILLED' ? `거래 상태: ${TRADING_STATE_LABEL[state]}` : '')
  }, [state])
  return (
    <p role="alert" className="sr-only">
      {message}
    </p>
  )
}

function StateLink() {
  const { data, isSuccess } = useQuery(q.control.state())
  const ticked = useRuntime((s) => s.trader !== null)
  const tick = useRuntime((s) => s.tradingState)
  // 조회가 실패했거나 아직 없으면 1초마다 오는 틱의 상태로 그린다. undefined는 아직 아무것도 모르는 것이다.
  const state = isSuccess ? data.state : ticked ? (tick?.state ?? null) : data?.state
  const reasons = isSuccess ? data.reasons : []
  const [first] = reasons
  return (
    <>
      <Link to="/risk" className="flex min-h-8 items-center gap-2 rounded-full">
        <span className="sr-only">거래 상태</span>
        {state === undefined || state === null ? (
          <StatusBadge tone="neutral" label={state === null ? '상태 없음' : '확인 중'} testId="state-badge" />
        ) : (
          <StatusBadge tone={TRADING_STATE_TONE[state]} label={TRADING_STATE_LABEL[state]} testId="state-badge" />
        )}
        {first !== undefined && (
          <span className="text-table">
            {STATE_REASON_LABEL[first.reason]}
            {reasons.length > 1 && <span className="text-ink-2"> 외 {reasons.length - 1}건</span>}
          </span>
        )}
        {!isSuccess && state !== undefined && <span className="text-caption text-ink-2">확인 중</span>}
      </Link>
      <StateAnnouncer state={state} />
    </>
  )
}

function TraderChip() {
  const trader = useRuntime((s) => s.trader)
  if (trader === null) return <StatusBadge tone="neutral" label="트레이더 확인 중" testId="trader-chip" />
  if (isTraderResponding(trader)) {
    const { status } = trader
    const label = `트레이더 ${COMPONENT_STATUS_LABEL[status]}`
    return <StatusBadge tone={COMPONENT_STATUS_TONE[status]} label={label} testId="trader-chip" />
  }
  if (trader.detail === 'sim_finished') {
    return <StatusBadge tone="neutral" label="시뮬레이션 종료" testId="trader-chip" />
  }
  const age = trader.age_s === null ? '' : ` ${trader.age_s}초`
  return <StatusBadge tone="critical" label={`트레이더 응답 없음${age}`} testId="trader-chip" />
}

function PhaseChip() {
  const { nowMs, phase } = useServerClock()
  if (nowMs === null) return <StatusBadge tone="neutral" icon="clock" label="장 단계 확인 중" testId="phase-chip" />
  if (phase === null) return <StatusBadge tone="serious" label="캘린더 없음" testId="phase-chip" />
  return <StatusBadge tone="neutral" icon="clock" label={SESSION_PHASE_LABEL[phase]} testId="phase-chip" />
}

/** 매초 바뀌지만 실시간 영역으로 두지 않는다. 화면 낭독기가 초마다 읽으면 다른 알림을 듣지 못한다. */
function ServerClock() {
  const { nowMs, clockKind, clockSpeed, tradeDate } = useServerClock()
  const live = useRuntime((s) => s.stream.phase === 'live')
  if (nowMs === null) {
    return (
      <span data-testid="server-clock" className="font-mono text-ink-2">
        --:--:--
      </span>
    )
  }
  return (
    <span data-testid="server-clock" className={`flex items-center gap-2 ${live ? '' : 'text-ink-2'}`}>
      <span className="text-table text-ink-2">{fmtDate(tradeDate)}</span>
      <time dateTime={isoOf(nowMs)} className="text-section font-bold tabular-nums">
        {fmtTime(nowMs)}
      </time>
      {clockKind === 'virtual' && <span className="chip tone-info">가상</span>}
      {clockKind === 'scaled' && <span className="chip tone-info">배속 ×{fmtDec(clockSpeed)}</span>}
      {!live && <span className="chip tone-warning">지연</span>}
    </span>
  )
}

const STREAM: Partial<Record<StreamPhase, { label: string; tone: Tone }>> = {
  live: { label: '실시간', tone: 'good' },
  connecting: { label: '연결 중', tone: 'neutral' },
  recovering: { label: '재연결 중', tone: 'warning' },
  backoff: { label: '재연결 중', tone: 'warning' },
  capped: { label: '연결 한도', tone: 'serious' },
}

function StreamChip() {
  const phase = useRuntime((s) => s.stream.phase)
  const { label, tone } = STREAM[phase] ?? { label: '끊김', tone: 'neutral' }
  return <StatusBadge tone={tone} label={label} testId="stream-chip" />
}

/** 남은 시간은 서버 시계로 잰다. 응답에 담긴 `remaining_s`는 받은 순간의 값이라 줄지 않는다. */
function remainingS(approval: Schemas['ApprovalOut'], nowMs: number | null): number {
  return nowMs === null ? (approval.remaining_s ?? Infinity) : (parseInstant(approval.expires_at) - nowMs) / 1000
}

function ApprovalButton() {
  const { data } = useQuery(q.approvals.list('pending', null))
  const nowMs = useServerNow()
  const pending = data?.items ?? []
  const urgent = pending.some((a) => remainingS(a, nowMs) <= APPROVAL_URGENT_S)
  return (
    <Button
      data-testid="approval-count"
      className={pending.length === 0 ? undefined : urgent ? 'tone-critical' : 'tone-warning'}
      onClick={() => setApprovalTrayOpen(true)}
    >
      승인 <strong className="tabular-nums">{data === undefined ? DASH : pending.length}</strong>
    </Button>
  )
}

const KILL_LINES = [
  '진입과 청산을 모두 막고 미체결 주문을 전부 취소합니다.',
  '보유 종목은 팔지 않습니다. 손절·익절도 멈춥니다.',
  '다시 거래하려면 상태 초기화와 거래 재개를 차례로 해야 합니다.',
]

function TradingControls() {
  const { data, isSuccess } = useQuery(q.control.state())
  // 상태를 모르면 켜 둔다. 화면이 조회하지 못한다고 멈추는 버튼까지 막아서는 안 된다.
  const refused = (action: Schemas['ControlAction']) => isSuccess && !data.allowed_actions.includes(action)
  const state = data?.state
  const reason = state === undefined || state === null ? undefined : `지금 상태: ${TRADING_STATE_LABEL[state]}`
  return (
    <>
      <CommandButton
        type="trading.pause"
        input={{ path: {}, body: {} }}
        disabled={refused('pause')}
        disabledReason={reason}
        testId="btn-pause"
      />
      <CommandButton
        type="trading.kill"
        input={{ path: {}, body: {} }}
        label={refused('kill') && state === 'KILLED' ? '긴급 정지됨' : undefined}
        variant="danger"
        danger
        lines={KILL_LINES}
        disabled={refused('kill')}
        disabledReason={reason}
        testId="btn-kill"
      />
    </>
  )
}

export function StatusBar() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-hairline px-4 py-2 print:hidden">
      <StateLink />
      <TraderChip />
      <PhaseChip />
      <ServerClock />
      <StreamChip />
      <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
        <ApprovalButton />
        <TradingControls />
        <UserMenu />
      </div>
    </div>
  )
}

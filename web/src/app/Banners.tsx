/** 화면 전체에 걸린 문제. 여러 개가 겹치면 급한 순서로 쌓는다. */
import { useEffect, useState } from 'react'
import { useSession } from '../auth/session.ts'
import { Banner, Button } from '../components/ui/index.ts'
import { SESSION_EXPIRY_WARN_S, SSE_DOWN_BANNER_AFTER_MS } from '../config.ts'
import { wallNowMs } from '../lib/clock.ts'
import { isTraderResponding, type StreamPhase, useRuntime } from '../lib/runtime.ts'
import { parseInstant } from '../lib/time.ts'
import { reconnectStream } from '../sse/index.ts'

function ReconnectButton() {
  return (
    <Button icon="refresh" onClick={() => reconnectStream()}>
      다시 연결
    </Button>
  )
}

function SimFinishedBanner() {
  return (
    <Banner
      tone="neutral"
      role="status"
      testId="banner-sim-finished"
      title="시뮬레이션이 끝났습니다 — 화면은 마지막 상태를 보여 줍니다"
    />
  )
}

function TraderDownBanner() {
  return (
    <Banner tone="critical" role="alert" testId="banner-trader-down" title="트레이더 응답 없음">
      일시정지·긴급 정지는 대기열에 들어가고, 재개·초기화·설정 변경·판단 실행은 받을 수 없습니다.
    </Banner>
  )
}

/** `live`가 아니어도 이 배너로 알리지 않는 단계. 한도 초과는 배너가 따로 있고, 만료되면 로그인 화면으로 간다. */
const NOT_DOWN: readonly StreamPhase[] = ['live', 'capped', 'expired']

/** 끊긴 채로 한참 지났을 때만 알린다. 재시도하며 단계가 오가는 동안에도 처음 끊긴 때부터 잰다. */
function StreamDownBanner({ phase }: { phase: StreamPhase }) {
  const down = !NOT_DOWN.includes(phase)
  const [late, setLate] = useState(false)
  useEffect(() => {
    if (!down) return undefined
    const timer = setTimeout(() => setLate(true), SSE_DOWN_BANNER_AFTER_MS)
    return () => {
      clearTimeout(timer)
      setLate(false)
    }
  }, [down])
  if (!down || !late) return null
  return (
    <Banner
      tone="warning"
      role="alert"
      testId="banner-stream-down"
      title="실시간 연결이 끊겼습니다 — 화면은 주기적으로 새로 고쳐집니다"
      action={<ReconnectButton />}
    />
  )
}

function StreamCappedBanner() {
  return (
    <Banner
      tone="serious"
      role="alert"
      testId="banner-stream-capped"
      title="실시간 연결 수가 한도를 넘었습니다 — 다른 탭을 닫고 다시 연결하세요"
      action={<ReconnectButton />}
    />
  )
}

const WARN_MS = SESSION_EXPIRY_WARN_S * 1000
/** 노트북이 잠든 동안에는 타이머도 멈춘다. 한 번에 오래 재지 않고 이 간격으로 벽시계를 다시 본다. */
const RECHECK_MS = 60_000

/** 만료까지 남은 분(올림). 알릴 때가 아니면 null. */
function useMinutesToExpiry(expiresAt: string | undefined): number | null {
  const [now, setNow] = useState(wallNowMs)
  const left = expiresAt === undefined ? NaN : parseInstant(expiresAt) - now
  useEffect(() => {
    if (!(left > 0)) return undefined
    // 글자가 다음에 바뀌는 때를 넘기지 않는다.
    const next = left > WARN_MS ? left - WARN_MS : left % 60_000 || 60_000
    const timer = setTimeout(() => setNow(wallNowMs()), Math.min(next, RECHECK_MS))
    return () => clearTimeout(timer)
  }, [left])
  return left > 0 && left <= WARN_MS ? Math.ceil(left / 60_000) : null
}

function SessionExpiryBanner() {
  const { session } = useSession()
  const minutes = useMinutesToExpiry(session?.expires_at)
  if (minutes === null) return null
  return (
    <Banner
      tone="warning"
      role="status"
      testId="banner-session-expiry"
      title={`세션이 ${minutes}분 뒤 만료됩니다 — 만료되면 다시 로그인해야 합니다`}
    />
  )
}

export function Banners() {
  const simFinished = useRuntime((s) => s.simFinished)
  // 첫 틱 전에는 트레이더의 생사를 모른다. 모르는 것을 고장이라고 하지 않는다.
  const traderDown = useRuntime((s) => s.trader !== null && !isTraderResponding(s.trader))
  const phase = useRuntime((s) => s.stream.phase)
  return (
    <div className="flex flex-col gap-2 border-b border-hairline px-4 py-2 empty:hidden print:hidden">
      {simFinished && <SimFinishedBanner />}
      {!simFinished && traderDown && <TraderDownBanner />}
      <StreamDownBanner phase={phase} />
      {phase === 'capped' && <StreamCappedBanner />}
      <SessionExpiryBanner />
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
import { StatusBadge } from '../../components/ui/index.ts'
import { APPROVAL_ANNOUNCE_AT_S, APPROVAL_URGENT_S } from '../../config.ts'
import { useServerNow } from '../../lib/clock.ts'
import { DASH } from '../../lib/format.ts'
import { useRuntime } from '../../lib/runtime.ts'
import { fmtCountdown } from '../../lib/time.ts'

/** 남은 시간. 매초 바뀌므로 실시간 영역으로 두지 않고, 정해진 시점에만 따로 알린다. */
export function Countdown({ no, left }: { no: number; left: number | null }) {
  const expired = left !== null && left <= 0
  const urgent = left !== null && left <= APPROVAL_URGENT_S
  const label = left === null ? `남은 시간 ${DASH}` : expired ? '만료됨' : `${fmtCountdown(left)} 남음`
  // 서버 시계는 틱이 와야 간다. 연결이 끊기면 숫자가 멈춘 채로 만료되므로 상태 줄의 시계처럼 그 사실을 적는다.
  const ticked = useServerNow() !== null
  const live = useRuntime((s) => s.stream.phase === 'live')
  return (
    <>
      <span className="flex items-center gap-2 tabular-nums">
        {ticked && !live && !expired && <span className="chip tone-warning">지연</span>}
        <StatusBadge tone={urgent ? 'critical' : 'neutral'} icon="clock" label={label} testId="approval-countdown" />
      </span>
      <Announcer no={no} left={left} />
    </>
  )
}

/**
 * 60·30·10초를 지날 때 한 번씩 읽어 준다. 배속 시계나 끊긴 연결에서는 틱이 여러 초를 건너뛰므로
 * 같은 값인지가 아니라 지나갔는지를 본다. 한꺼번에 여럿을 지났으면 지금 값으로 한 번만 말한다.
 */
function Announcer({ no, left }: { no: number; left: number | null }) {
  const [message, setMessage] = useState('')
  /** 지금까지 본 가장 작은 값. 카드를 열었을 때 이미 지난 시점은 알리지 않는다. */
  const lowest = useRef(left)
  useEffect(() => {
    if (left === null) return
    const before = lowest.current
    lowest.current = before === null ? left : Math.min(before, left)
    if (before !== null && left > 0 && APPROVAL_ANNOUNCE_AT_S.some((at) => before > at && left <= at)) {
      setMessage(`승인 ${no}번, ${left}초 남음`)
    }
  }, [no, left])
  return (
    <span aria-live="polite" className="sr-only">
      {message}
    </span>
  )
}

import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { q } from '../../api/keys.ts'
import { Banner, Button, StatusBadge } from '../../components/ui/index.ts'
import { fmtQty } from '../../lib/format.ts'
import { ORDER_STATE_LABEL, SIDE_LABEL } from '../../lib/labels.ts'
import { OrderLink } from './parts.tsx'

/** 사람이 봐야 풀리는 주문. 어느 탭에 있든 맨 위에 둔다. */
export function AttentionStrip() {
  const query = useQuery(q.orders.list({ needs_operator: true }, null))
  const [retrying, setRetrying] = useState(false)
  const { data, isError, isPaused, errorUpdatedAt } = query
  const unread = isError || isPaused

  if (data === undefined || data.items.length === 0) {
    // 확인하지 못한 것을 "없음"으로 보이게 두면 안 된다. 아직 한 번도 읽지 못한 조회는 다시 읽기 시작할 때
    // 오류를 잊으므로, 폴링마다 깜빡이지 않게 실패한 적이 있는지로 가린다.
    const failed = unread || (data === undefined && errorUpdatedAt > 0)
    if (!failed) return null
    const retry = async () => {
      setRetrying(true)
      await query.refetch()
      setRetrying(false)
    }
    return (
      <div className="mb-4">
        <Banner
          tone="warning"
          role="status"
          title="조치가 필요한 주문이 있는지 확인하지 못했습니다"
          action={
            // 연결이 끊겨 멈춘 조회는 이어지면 저절로 다시 읽는다.
            !isPaused && (
              <Button icon="refresh" pending={retrying} onClick={() => void retry()}>
                다시 시도
              </Button>
            )
          }
        />
      </div>
    )
  }

  const count = `${data.items.length}건${data.next_cursor === null ? '' : ' 이상'}`
  return (
    <div className="mb-4">
      <Banner
        tone="serious"
        role="status"
        testId="attention-strip"
        title={`운영자 조치가 필요한 주문 ${count}`}
        action={unread && <StatusBadge tone="warning" label="갱신 실패" />}
      >
        <ul className="mt-1 flex max-h-40 flex-wrap gap-x-5 gap-y-1 overflow-y-auto">
          {data.items.map((o) => (
            <li key={o.id}>
              <OrderLink id={o.id}>
                주문 {o.id} · {o.name ?? o.symbol} {SIDE_LABEL[o.side]} {fmtQty(o.qty)} · {ORDER_STATE_LABEL[o.state]}
              </OrderLink>
            </li>
          ))}
        </ul>
      </Banner>
    </div>
  )
}

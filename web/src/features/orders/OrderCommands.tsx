/** 주문 한 건에 내리는 두 명령: 취소와 미상 해소. 표의 행과 주문 창이 함께 쓴다. */
import { CommandDialog } from '../../commands/index.ts'
import { Button, type ButtonProps } from '../../components/ui/index.ts'
import { fmtPrice, fmtQty } from '../../lib/format.ts'
import { SIDE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { ResolveUnknownDialog } from './ResolveUnknownDialog.tsx'

type Order = Schemas['OrderOut']

export interface OrderTask {
  kind: 'cancel' | 'resolve'
  order: Order
}

/** 할 수 있는지는 서버가 정한다(`cancelable`, `resolvable`). 상태에서 짐작하지 않는다. */
export function OrderButtons({
  order,
  size,
  onPick,
}: Pick<ButtonProps, 'size'> & { order: Order; onPick: (task: OrderTask) => void }) {
  if (!order.cancelable && !order.resolvable) return null
  return (
    <span className="inline-flex gap-2">
      {order.cancelable && (
        <Button
          size={size}
          aria-label={`주문 ${order.id} 취소`}
          onClick={() => onPick({ kind: 'cancel', order })}
          data-testid="btn-cancel-order"
        >
          취소
        </Button>
      )}
      {order.resolvable && (
        <Button
          size={size}
          variant="primary"
          aria-label={`주문 ${order.id} 해소`}
          onClick={() => onPick({ kind: 'resolve', order })}
          data-testid="btn-resolve-order"
        >
          해소
        </Button>
      )}
    </span>
  )
}

/** 어느 주문인지. 창이 표를 가려도, 브로커의 주문 내역에서도 같은 것을 찾을 수 있게 적는다. */
function targetLine(o: Order): string {
  const price = o.limit_price === null ? '시장가' : `${fmtPrice(o.limit_price)}원`
  return `주문 ${o.id}: ${o.name ?? o.symbol} ${SIDE_LABEL[o.side]} ${fmtQty(o.qty)}, ${price}`
}

/**
 * 고른 명령의 대화상자. 표의 행 안이 아니라 밖에 둔다: 그 사이 체결되면 행이 미체결 목록에서 빠지는데,
 * 확인하던 창까지 말없이 사라지면 안 된다.
 */
export function OrderTaskDialog({ task, onClose }: { task: OrderTask | null; onClose: () => void }) {
  if (task === null) return null
  const { kind, order } = task
  const target = targetLine(order)
  if (kind === 'resolve') return <ResolveUnknownDialog order={order} target={target} onClose={onClose} />
  return (
    <CommandDialog
      type="order.cancel"
      open
      onClose={onClose}
      input={{ path: { order_id: order.id }, body: {} }}
      lines={[
        target,
        `미체결 ${fmtQty(order.remaining_qty)}의 취소를 요청합니다`,
        '이미 체결된 수량은 되돌릴 수 없습니다',
      ]}
    />
  )
}

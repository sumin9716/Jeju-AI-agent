import { useState } from 'react'
import { CommandDialog, type CommandInput } from '../../commands/index.ts'
import { Banner, SegmentedControl, TextField } from '../../components/ui/index.ts'
import { fmtInt, fmtQty } from '../../lib/format.ts'
import { BLOCK_SCOPE_LABEL, EXIT_URGENCY_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

type Urgency = Schemas['ExitUrgency']

const URGENCIES = [
  { value: 'normal', label: EXIT_URGENCY_LABEL.normal },
  { value: 'urgent', label: EXIT_URGENCY_LABEL.urgent },
] as const satisfies readonly { value: Urgency; label: string }[]

/**
 * 비었으면 `null`(전량), 1~max의 정수면 그 수, 아니면 `undefined`.
 * 숫자 칸(`NumberField`)은 잘못 친 글자를 지워 빈 칸, 곧 전량으로 되돌리므로 쓰지 않는다. 오타는 보이게 두고 막는다.
 */
function readQty(text: string, max: number): number | null | undefined {
  const digits = text.trim()
  if (digits === '') return null
  if (!/^\d+$/.test(digits)) return undefined
  const qty = Number(digits)
  return qty >= 1 && qty <= max ? qty : undefined
}

/** 창을 연 뒤에 팔려 이 수량을 다 팔 수 없게 되었으면 그 사실. */
function shortfall(qty: number | null | undefined, held: number): string | null {
  if (held === 0) return '보유 수량이 남아 있지 않습니다'
  return typeof qty === 'number' && qty > held ? `보유 수량이 ${fmtQty(held)}로 줄었습니다` : null
}

/** 열려 있는 동안만 마운트한다(다시 열면 칸이 비어 있다). */
export function ManualExitDialog({ position, onClose }: { position: Schemas['PositionOut']; onClose: () => void }) {
  const { symbol, qty: held, live_order_id: liveOrder } = position
  // 친 수량은 칠 때의 보유로도 본다. 보낸 뒤 이 청산이 체결되면 보유가 주는데, 맞게 친 수량을 틀렸다고 하면 안 된다.
  const [typed, setTyped] = useState({ text: '', held })
  const [urgency, setUrgency] = useState<Urgency>('normal')
  const qty = readQty(typed.text, Math.max(typed.held, held))
  const short = shortfall(qty, held)

  const input: CommandInput<'order.manual_exit'> | null =
    qty === undefined || short !== null
      ? null
      : { path: { symbol }, body: qty === null ? { urgency } : { qty, urgency } }
  let amount = '보유분을'
  if (typeof qty === 'number') amount = `${fmtQty(qty)}를`
  else if (qty === null) amount = held === 0 ? '전량을' : `전량 ${fmtQty(held)}를`

  return (
    <CommandDialog
      type="order.manual_exit"
      open
      onClose={onClose}
      input={input}
      danger
      lines={[
        `${position.name ?? symbol} ${amount} 청산하는 매도 의도를 만듭니다`,
        '거래 상태가 청산을 막고 있으면 거절됩니다',
      ]}
    >
      <TextField
        label="수량"
        value={typed.text}
        onChange={(text) => setTyped({ text, held })}
        inputMode="numeric"
        autoComplete="off"
        placeholder="전량"
        hint="비우면 가진 수량을 모두 청산합니다"
        error={qty === undefined && held > 0 ? `1부터 ${fmtInt(held)}까지의 정수를 입력하세요` : undefined}
      />
      <div>
        <SegmentedControl label="긴급도" options={URGENCIES} value={urgency} onChange={setUrgency} />
        <p className="mt-1 text-caption text-ink-2">긴급은 더 낮은 가격에 내어 빨리 체결시킵니다</p>
      </div>
      {/* 보낸 뒤라면 이 청산이 체결돼 준 것이다. 어느 쪽이든 맞는 사실만 적고 경고로 보이지 않게 한다. */}
      {short !== null && <Banner tone="info" role="status" title={short} />}
      {position.blocks.some((b) => b.scope === 'ALL') && (
        <Banner tone="warning" title={`'${BLOCK_SCOPE_LABEL.ALL}' 범위로 차단된 종목입니다`}>
          차단이 풀릴 때까지 리스크 심사가 청산을 거절합니다.
          {liveOrder !== null && ' 진행 중인 주문만 취소되고 끝날 수 있습니다.'}
        </Banner>
      )}
      {liveOrder !== null && (
        <Banner tone="warning" title={`진행 중인 주문이 있습니다(주문 ${liveOrder})`}>
          진입이나 판단 청산 주문이면 먼저 취소하고 청산합니다. 보호·마감·수동 청산 주문이 이미 나가 있으면 새로
          내지 않습니다.
        </Banner>
      )}
    </CommandDialog>
  )
}

import { useId, useState } from 'react'
import { CommandDialog, type CommandInput } from '../../commands/index.ts'
import { TextField } from '../../components/ui/index.ts'
import { RESOLVE_ACTION_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

type Action = Schemas['ResolveAction']

const LINES = [
  '채택: 입력한 번호의 브로커 주문을 이 주문에 이어 붙입니다',
  '없음 확정: 접수되지 않은 것으로 닫습니다. 실제로 접수돼 있었다면 대사에서 외부 주문으로 잡힙니다',
]

/**
 * 접수됐는지 모르는 주문을 사람이 닫는다. 틀리게 고르면 브로커에 살아 있는 주문을 놓치므로,
 * 응답에서 본 번호가 있으면 미리 채워 채택 쪽을 권한다. 열려 있는 동안만 마운트한다.
 */
export function ResolveUnknownDialog({
  order,
  target,
  onClose,
}: {
  order: Schemas['OrderOut']
  /** 어느 주문인지 적은 한 줄. */
  target: string
  onClose: () => void
}) {
  const name = useId()
  const [action, setAction] = useState<Action>('adopt')
  const [brokerNo, setBrokerNo] = useState(order.hint_order_no ?? '')
  const typed = brokerNo.trim()
  const adopting = action === 'adopt'

  const path = { order_id: order.id }
  let input: CommandInput<'order.resolve_unknown'> | null = { path, body: { action } }
  if (adopting) input = typed === '' ? null : { path, body: { action, broker_order_no: typed } }

  return (
    <CommandDialog
      type="order.resolve_unknown"
      title={`미상 주문 해소 (주문 ${order.id})`}
      open
      onClose={onClose}
      input={input}
      danger={!adopting}
      lines={[target, ...LINES]}
    >
      <div role="radiogroup" aria-label="해소 방법" className="grid gap-1">
        {(Object.keys(RESOLVE_ACTION_LABEL) as Action[]).map((value) => (
          <label key={value} className="flex min-h-8 cursor-pointer items-center gap-2">
            <input
              type="radio"
              name={name}
              className="size-4 shrink-0 cursor-pointer accent-ink"
              checked={action === value}
              onChange={() => setAction(value)}
            />
            {RESOLVE_ACTION_LABEL[value]}
          </label>
        ))}
      </div>
      {adopting && (
        <TextField
          label="브로커 주문번호"
          value={brokerNo}
          onChange={setBrokerNo}
          inputMode="numeric"
          autoComplete="off"
          hint={
            order.hint_order_no === null
              ? 'HTS나 MTS의 주문 내역에서 번호를 확인해 입력하세요'
              : '브로커 응답에서 본 번호를 채워 두었습니다. 맞는지 확인하세요'
          }
        />
      )}
    </CommandDialog>
  )
}

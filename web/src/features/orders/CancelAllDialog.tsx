import { useState } from 'react'
import { CommandDialog } from '../../commands/index.ts'
import { SegmentedControl } from '../../components/ui/index.ts'
import { CANCEL_SCOPE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

type Scope = Schemas['CancelScope']

const SCOPES = [
  { value: 'all', label: CANCEL_SCOPE_LABEL.all },
  { value: 'entries', label: CANCEL_SCOPE_LABEL.entries },
] as const satisfies readonly { value: Scope; label: string }[]

const EFFECT = {
  all: '손절과 청산을 위해 낸 매도 주문도 함께 취소합니다. 발동한 손절·익절은 잠시 뒤 새 주문으로 다시 나갈 수 있습니다.',
  entries: '새로 사려고 낸 주문만 취소하고 매도 주문은 그대로 둡니다.',
} satisfies Record<Scope, string>

/** 열려 있는 동안만 마운트한다. */
export function CancelAllDialog({ onClose }: { onClose: () => void }) {
  const [scope, setScope] = useState<Scope>('all')
  return (
    <CommandDialog
      type="order.cancel_all"
      open
      onClose={onClose}
      input={{ path: {}, body: { scope } }}
      lines={[
        '살아 있는 주문마다 취소를 요청합니다',
        '아직 주문을 내지 않은 의도와 승인 대기도 같은 범위에서 취소합니다',
        '이미 체결된 수량은 되돌릴 수 없습니다',
      ]}
    >
      <div>
        <SegmentedControl label="범위" options={SCOPES} value={scope} onChange={setScope} />
        <p className="mt-1 text-table">{EFFECT[scope]}</p>
      </div>
    </CommandDialog>
  )
}

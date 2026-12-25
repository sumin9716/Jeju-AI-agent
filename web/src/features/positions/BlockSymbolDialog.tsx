import { useState } from 'react'
import { CommandDialog } from '../../commands/index.ts'
import { Banner, SegmentedControl, TextField } from '../../components/ui/index.ts'
import { BLOCK_SCOPE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

type Scope = Schemas['BlockScope']

const SCOPES = [
  { value: 'ALL', label: BLOCK_SCOPE_LABEL.ALL },
  { value: 'ENTRY', label: BLOCK_SCOPE_LABEL.ENTRY },
] as const satisfies readonly { value: Scope; label: string }[]

/** 이 차단이 하는 일만 말한다. 다른 사유로 걸린 차단이 따로 청산을 막고 있을 수 있다. */
const SCOPE_EFFECT = {
  ALL: '새로 사는 것과 파는 것을 모두 막습니다. 손절과 수동 청산도 나가지 않습니다.',
  ENTRY: '새로 사는 것만 막습니다. 손절·익절과 청산은 막지 않습니다.',
} satisfies Record<Scope, string>

/** 운영자의 차단은 종목마다 하나뿐이라, 다시 걸면 있던 것의 범위가 바뀐다. */
function Replaced({ from, to }: { from: Scope; to: Scope }) {
  if (from === to) {
    return (
      <Banner tone="info" title={`이미 '${BLOCK_SCOPE_LABEL[from]}' 범위로 차단한 종목입니다`}>
        같은 범위로 보내면 메모를 포함해 아무것도 바뀌지 않습니다.
      </Banner>
    )
  }
  return (
    <Banner tone="warning" title={`차단 범위가 바뀝니다: ${BLOCK_SCOPE_LABEL[from]} → ${BLOCK_SCOPE_LABEL[to]}`}>
      {from === 'ALL' && '막아 두었던 손절·익절과 청산이 다시 나갈 수 있습니다.'}
    </Banner>
  )
}

/**
 * 열려 있는 동안만 마운트한다. 처음 범위는 `신규 진입만`이다. `전체`는 이미 가진 종목의 손절까지
 * 멈추므로 사람이 골라야 한다. 이미 걸어 둔 차단이 있으면 그 범위에서 시작해, 그냥 눌러서는 풀리지 않게 한다.
 */
export function BlockSymbolDialog({ position, onClose }: { position: Schemas['PositionOut']; onClose: () => void }) {
  const { symbol, name, blocks } = position
  const current = blocks.find((b) => b.reason === 'OPERATOR')?.scope
  const [atOpen] = useState(current)
  const [scope, setScope] = useState<Scope>(current ?? 'ENTRY')
  const [note, setNote] = useState('')
  // 고른 범위의 차단이 새로 보이면 방금 이 창이 건 것이다. 전부터 있던 것으로 말하지 않는다.
  const before = current === scope ? atOpen : current
  const memo = note.trim()
  return (
    <CommandDialog
      type="symbol.block"
      open
      onClose={onClose}
      input={{ path: {}, body: { symbol, scope, ...(memo === '' ? {} : { note: memo }) } }}
      danger={scope === 'ALL'}
      lines={[`${name ?? symbol}의 주문을 막습니다`, '풀 때는 리스크·제어 화면에서 해제합니다']}
    >
      <div>
        <SegmentedControl label="범위" options={SCOPES} value={scope} onChange={setScope} />
        <p className="mt-1 text-table">{SCOPE_EFFECT[scope]}</p>
      </div>
      {before !== undefined && <Replaced from={before} to={scope} />}
      <TextField label="메모(선택)" value={note} onChange={setNote} maxLength={200} autoComplete="off" />
    </CommandDialog>
  )
}

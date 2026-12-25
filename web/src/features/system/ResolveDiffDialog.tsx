/** 대사 차이 하나를 닫는다. 어느 쪽을 고를지 미리 정해 두지 않는다. */
import { useState } from 'react'
import { CommandDialog } from '../../commands/index.ts'
import { JsonView, SegmentedControl, TextField } from '../../components/ui/index.ts'
import { DIFF_RESOLVE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

type Action = Schemas['DiffResolveAction']
type Diff = Schemas['ReconcileDiffOut']

const OPTIONS = (Object.keys(DIFF_RESOLVE_LABEL) as Action[]).map((value) => ({
  value,
  label: DIFF_RESOLVE_LABEL[value],
}))

const BLOCKED = [
  '브로커 값 채택: 차이를 닫고 종목 차단을 풉니다',
  '차단 유지: 차이만 닫고 종목은 계속 막아 둡니다. 나중에 리스크 화면에서 풉니다',
]
const NOT_BLOCKED = [
  '브로커 값 채택: 차이를 닫습니다',
  '차단 유지: 차이만 닫습니다. 이 차이로 막은 종목이 없으므로 새로 막지도 않습니다. 막으려면 리스크 화면에서 차단하세요',
]

/**
 * 이 차이로 종목을 막아 두었는가(`execution.md` 7.4절). 확인 대기(조치 없음)와 기록만 남긴 차이에는 차단이 없고,
 * `차단 유지`는 있는 차단을 넘겨받을 뿐 새로 막지 않는다. 막힌 줄로 알고 두면 그 종목은 계속 거래된다.
 */
const blocksSymbol = ({ symbol, action }: Diff) => symbol !== null && action !== null && action !== 'recorded'

export function ResolveDiffDialog({ diff, name, onClose }: { diff: Diff; name: string; onClose: () => void }) {
  const [action, setAction] = useState<Action | ''>('')
  const [note, setNote] = useState('')
  const memo = note.trim()
  return (
    <CommandDialog
      type="reconcile.resolve_diff"
      open
      onClose={onClose}
      title={`대사 차이 해소: ${name}`}
      lines={blocksSymbol(diff) ? BLOCKED : NOT_BLOCKED}
      watch={diff.action}
      input={
        action === '' ? null : { path: { diff_id: diff.id }, body: { action, note: memo === '' ? undefined : memo } }
      }
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Side title="원장" value={diff.ledger_json} />
        <Side title="브로커" value={diff.broker_json} />
      </div>
      <SegmentedControl<Action | ''> label="처리" options={OPTIONS} value={action} onChange={setAction} />
      <TextField label="메모(선택)" value={note} onChange={setNote} maxLength={200} />
    </CommandDialog>
  )
}

function Side({ title, value }: { title: string; value: Schemas['JsonObject'] | null }) {
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-table text-ink-2">{title}</h3>
      <JsonView value={value} />
    </div>
  )
}

import { useState } from 'react'
import { CommandDialog } from '../../commands/index.ts'
import { Checkbox } from '../../components/ui/index.ts'
import { STATE_REASON_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { whereText } from './terms.ts'

/**
 * 멈춘 사유를 하나씩 확인해야 보낼 수 있다. 확인한 사유의 목록이 지금의 사유와 다르면 서버가 거절한다.
 * 상태의 버전이 바뀌면 확인도 처음부터다: 그 사이 새로 생긴 사유를 못 본 채 초기화하지 않게 한다.
 */
export function ResetDialog({
  control,
  onClose,
}: {
  control: Schemas['ControlStateOut'] | undefined
  onClose: () => void
}) {
  const version = control?.version
  const reasons = control?.reasons ?? []
  const [seen, setSeen] = useState<{ version: number | undefined; acked: readonly Schemas['StateReason'][] }>({
    version,
    acked: [],
  })
  const acked = seen.version === version ? seen.acked : []
  const toggle = (reason: Schemas['StateReason'], on: boolean) =>
    setSeen({ version, acked: on ? [...acked, reason] : acked.filter((r) => r !== reason) })

  const allowed = control?.allowed_actions.includes('reset') === true
  const ready = allowed && reasons.every((r) => acked.includes(r.reason))
  const lines = ['초기화하면 일시정지(운영자) 상태가 됩니다. 거래를 다시 시작하려면 재개를 따로 해야 합니다']
  // 초기화가 끝난 뒤에도 보이는 줄이다. "초기화할 수 없다"고 하면 바로 옆의 성공 문구와 어긋난다.
  if (control === undefined) lines.push(whereText(control))
  else if (!allowed) lines.push(`${whereText(control)} — 초기화할 것이 남아 있지 않습니다`)
  return (
    <CommandDialog
      type="trading.reset"
      open
      onClose={onClose}
      watch={version}
      input={ready ? { path: {}, body: { ack_reasons: reasons.map((r) => r.reason) }, expectVersion: version } : null}
      lines={lines}
    >
      {allowed && (
        <fieldset className="grid gap-1">
          <legend className="mb-1 text-table text-ink-2">멈춘 사유를 모두 확인해야 초기화할 수 있습니다</legend>
          {reasons.map(({ reason }) => (
            <Checkbox
              key={reason}
              label={`${STATE_REASON_LABEL[reason]} — 확인했습니다`}
              value={acked.includes(reason)}
              onChange={(on) => toggle(reason, on)}
            />
          ))}
        </fieldset>
      )}
    </CommandDialog>
  )
}

import { CommandDialog } from '../../commands/index.ts'
import { modeOf } from '../../lib/labels.ts'
import { getBootMeta } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { whereText } from './terms.ts'

/**
 * 열어 둔 사이 상태가 바뀌거나 다시 읽는 중일 수 있다. 그때는 보낼 내용이 없다: 상태의 버전 없이 보낸 요청은
 * 서버에 닿지도 못한 채 "접수됐는지 모르는 요청"으로 남아 다시 보낼 수도 없다.
 */
export function ResumeDialog({
  control,
  onClose,
}: {
  control: Schemas['ControlStateOut'] | undefined
  onClose: () => void
}) {
  const mode = modeOf(getBootMeta())
  const lines = ['거래 상태를 실행 중으로 바꿉니다 — 에이전트가 신규 진입 주문을 낼 수 있습니다', mode.text]
  const allowed = control?.allowed_actions.includes('resume') === true
  // 재개가 끝난 뒤에도 보이는 줄이다. 할 수 없다고 하지 않고 지금 상태만 말한다.
  if (!allowed) {
    const first = control?.allowed_actions.includes('reset') === true
    lines.push(first ? `${whereText(control)} — 먼저 초기화해야 합니다` : whereText(control))
  }
  return (
    <CommandDialog
      type="trading.resume"
      open
      onClose={onClose}
      watch={control?.version}
      input={allowed ? { path: {}, body: {}, expectVersion: control.version } : null}
      // 실제 돈이 움직이는 모드에서는 여는 쪽도 위험한 동작이다.
      danger={mode.tone === 'critical'}
      lines={lines}
    />
  )
}

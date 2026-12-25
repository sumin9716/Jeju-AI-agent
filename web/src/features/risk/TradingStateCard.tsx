/**
 * 거래 상태와 제어. 멈추는 쪽(일시정지, 긴급 정지)은 화면이 상태를 몰라도 누를 수 있고,
 * 여는 쪽(재개, 초기화)은 서버가 허락한 때에만 프로필 이름을 쳐서 확인한 뒤 나간다.
 */
import { useQuery } from '@tanstack/react-query'
import { q } from '../../api/keys.ts'
import { CommandButton } from '../../commands/index.ts'
import { Card, EnumChip, Icon, type IconName, KeyValueList, QueryBoundary } from '../../components/ui/index.ts'
import { DASH } from '../../lib/format.ts'
import {
  AUTO_RELEASE_LABEL,
  labelOf,
  NO_AUTO_RELEASE_LABEL,
  STATE_REASON_LABEL,
  TRADING_STATE_LABEL,
  TRADING_STATE_TONE,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { Tone } from '../../lib/toast.ts'
import { DialogButton } from './DialogButton.tsx'
import { FlattenDialog } from './FlattenDialog.tsx'
import { ResetDialog } from './ResetDialog.tsx'
import { ResumeDialog } from './ResumeDialog.tsx'
import { When } from './cells.tsx'
import { NO_STATE, whereText } from './terms.ts'

type Control = Schemas['ControlStateOut']
type Reason = Schemas['StateReasonOut']

const STATE_ICON: Record<Schemas['TradingState'], IconName> = {
  RUNNING: 'play',
  PAUSED: 'pause',
  HALTED: 'alert',
  KILLED: 'stop',
}

export function TradingStateCard() {
  const query = useQuery(q.control.state())
  return (
    <Card title="거래 상태">
      <div className="grid gap-4">
        <QueryBoundary query={query}>{(control) => <Summary control={control} />}</QueryBoundary>
        <Controls control={query.data} fresh={query.isSuccess} />
      </div>
    </Card>
  )
}

function Summary({ control }: { control: Control }) {
  const { state, prev_state, changed_at, changed_by, permits_entries, permits_exits, permits_cancel } = control
  // 새 원장에서 막혀 있는 것은 문제가 아니라 아직 시작하지 않은 것이다.
  const severe: BlockedTone = state === null ? 'neutral' : 'critical'
  return (
    <div className="grid gap-4">
      <p
        className={`${toneClass(state === null ? 'neutral' : TRADING_STATE_TONE[state])} flex items-center gap-4 rounded-lg border px-4 py-3 text-hero font-bold`}
      >
        <span className="inline-flex text-stat text-(--tone-ink)">
          <Icon name={state === null ? 'info' : STATE_ICON[state]} />
        </span>
        {state === null ? NO_STATE : TRADING_STATE_LABEL[state]}
      </p>
      <ul aria-label="지금 허용되는 주문" className="grid grid-cols-3 gap-2">
        <Permit label="신규 진입" allowed={permits_entries} blockedTone={state === null ? 'neutral' : 'warning'} />
        <Permit label="청산" allowed={permits_exits} blockedTone={severe} />
        <Permit label="취소" allowed={permits_cancel} blockedTone={severe} />
      </ul>
      <Reasons control={control} />
      <KeyValueList
        items={[
          { label: '이전 상태', value: <EnumChip value={prev_state} labels={TRADING_STATE_LABEL} /> },
          { label: '바뀐 시각', value: <When at={changed_at} /> },
          { label: '바꾼 주체', value: changed_by ?? DASH },
        ]}
      />
    </div>
  )
}

type BlockedTone = 'neutral' | 'warning' | 'critical'

/** 중립 톤은 테두리 색을 주지 않는다. 그대로 두면 글자색의 밝은 선이 된다. */
function toneClass(tone: Tone): string {
  return tone === 'neutral' ? 'tone-neutral border-hairline' : `tone-${tone}`
}

/** 진입이 막힌 것은 흔한 멈춤이지만, 청산이나 취소가 막히면 손절까지 나가지 않는다. */
function Permit({ label, allowed, blockedTone }: { label: string; allowed: boolean; blockedTone: BlockedTone }) {
  return (
    <li className={`${toneClass(allowed ? 'good' : blockedTone)} rounded-md border px-3 py-2`}>
      <span className="block text-table text-ink-2">{label}</span>
      <span className="flex items-center gap-1.5 text-section font-bold">
        <span className="inline-flex text-(--tone-ink)">
          <Icon name={allowed ? 'check' : 'x'} />
        </span>
        {allowed ? '허용' : '막힘'}
      </span>
    </li>
  )
}

function Reasons({ control: { state, reasons } }: { control: Control }) {
  if (reasons.length === 0) return null
  const note = heldNote(state, reasons)
  return (
    <div>
      <h3 className="mb-1 text-table text-ink-2">멈춘 사유</h3>
      <ul className="border-t border-hairline">
        {reasons.map((r) => (
          <li key={r.reason} className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-hairline py-2">
            <strong>{STATE_REASON_LABEL[r.reason]}</strong>
            <EnumChip value={r.state} labels={TRADING_STATE_LABEL} tones={TRADING_STATE_TONE} />
            {r.blocks_exits && <Flag text="청산 차단" />}
            {r.blocks_cancel && <Flag text="취소 차단" />}
            <span className="text-table text-ink-2 sm:ml-auto">{releaseText(r)}</span>
          </li>
        ))}
      </ul>
      {note !== null && (
        <p className="tone-warning mt-2 flex items-center gap-2 border-0 bg-transparent text-table">
          <span className="inline-flex text-(--tone-ink)">
            <Icon name="alert" />
          </span>
          {note}
        </p>
      )}
    </div>
  )
}

function Flag({ text }: { text: string }) {
  return (
    <span className="chip tone-critical">
      <span className="inline-flex text-(--tone-ink)">
        <Icon name="x" />
      </span>
      {text}
    </span>
  )
}

/** 일시정지의 사유는 초기화가 아니라 재개로 풀린다. */
function releaseText({ state, auto_release }: Reason): string {
  if (auto_release !== null) return labelOf(AUTO_RELEASE_LABEL, auto_release)
  return state === 'PAUSED' ? '재개하면 풀림' : NO_AUTO_RELEASE_LABEL
}

/**
 * 사유마다의 자동 해제 조건은 그 사유만 있을 때의 것이다. 긴급 정지이거나 조건이 다른 사유가 섞이면
 * 어느 것도 저절로 풀리지 않는다. 기다리면 될 것으로 읽히지 않게 덧붙인다.
 */
function heldNote(state: Control['state'], reasons: readonly Reason[]): string | null {
  if (!reasons.some((r) => r.auto_release !== null)) return null
  if (state === 'KILLED') return '긴급 정지는 저절로 풀리지 않습니다 — 초기화해야 합니다'
  if (state !== 'HALTED' || new Set(reasons.map((r) => r.auto_release)).size === 1) return null
  return '사유가 섞여 있어 저절로 풀리지 않습니다 — 초기화해야 합니다'
}

/** 상태 줄의 긴급 정지와 같은 문구다. */
const KILL_LINES = [
  '진입과 청산을 모두 막고 미체결 주문을 전부 취소합니다.',
  '보유 종목은 팔지 않습니다. 손절·익절도 멈춥니다.',
  '다시 거래하려면 상태 초기화와 거래 재개를 차례로 해야 합니다.',
]

const NOTHING = { path: {}, body: {} }

/** `fresh`가 거짓이면 상태를 읽지 못했거나 지난 답이다. 그때는 멈추는 버튼을 끄지 않는다(상태 줄과 같은 규칙). */
function Controls({ control, fresh }: { control: Control | undefined; fresh: boolean }) {
  const allows = (action: Schemas['ControlAction']) => control?.allowed_actions.includes(action) === true
  const refused = (action: Schemas['ControlAction']) => fresh && !allows(action)
  const where = whereText(control)
  return (
    <div role="group" aria-label="거래 제어" className="flex flex-wrap items-center gap-2 border-t border-hairline pt-4">
      <CommandButton type="trading.pause" input={NOTHING} disabled={refused('pause')} disabledReason={where} />
      <DialogButton
        type="trading.resume"
        label="재개"
        variant={allows('resume') ? 'primary' : 'default'}
        disabledReason={allows('resume') ? null : where}
        testId="btn-resume"
      >
        {(close) => <ResumeDialog control={control} onClose={close} />}
      </DialogButton>
      <DialogButton
        type="trading.reset"
        label="초기화"
        variant={allows('reset') ? 'primary' : 'default'}
        disabledReason={allows('reset') ? null : where}
        testId="btn-reset"
      >
        {(close) => <ResetDialog control={control} onClose={close} />}
      </DialogButton>
      <DialogButton
        type="trading.flatten"
        label="전량 청산"
        disabledReason={allows('flatten') ? null : where}
        testId="btn-flatten"
      >
        {(close) => <FlattenDialog entriesOpen={control?.permits_entries === true} onClose={close} />}
      </DialogButton>
      <div className="ml-auto">
        <CommandButton
          type="trading.kill"
          input={NOTHING}
          label={refused('kill') && control?.state === 'KILLED' ? '긴급 정지됨' : undefined}
          variant="danger"
          danger
          lines={KILL_LINES}
          disabled={refused('kill')}
          disabledReason={where}
        />
      </div>
    </div>
  )
}

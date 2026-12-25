import { useState } from 'react'
import { CommandDialog } from '../../commands/index.ts'
import { Banner, Checkbox, NumberField, SegmentedControl, Select, TextField } from '../../components/ui/index.ts'
import { getBootMeta } from '../../lib/runtime.ts'
import { isLoosening } from './loosening.ts'
import {
  choiceLabel,
  currentText,
  type Draft,
  draftOf,
  isUnchanged,
  NO_LIMIT_TEXT,
  rangeText,
  readDraft,
  type Setting,
  settingText,
} from './settingValue.ts'

/** 설정 하나를 바꾼다. 조이는 변경은 확인 한 번, 느슨해지는 변경은 프로필 이름까지 친다. */
export function SettingDialog({ item, onClose }: { item: Setting; onClose: () => void }) {
  // 손대기 전에는 서버의 값을 따라간다. 옛 값을 붙들고 있으면 남이 바꾼 값을 되돌리는 변경이 저절로 채워진다.
  const [edited, setDraft] = useState<Draft | null>(null)
  const draft = edited ?? draftOf(item)
  const reading = readDraft(item, draft)
  const changed = reading.ok && !isUnchanged(item, reading.value)
  const loosening = changed && isLoosening(item, reading.value)

  return (
    <CommandDialog
      type="settings.set"
      open
      onClose={onClose}
      title={`${item.label_ko} 변경`}
      watch={item.version}
      input={
        changed && reading.ok
          ? { path: { key: item.key }, body: { value: reading.value }, expectVersion: item.version }
          : null
      }
      lines={[
        changed && reading.ok
          ? `${item.label_ko}: ${currentText(item)} → ${settingText(item, reading.value)}`
          : `${item.label_ko}: 지금 ${currentText(item)}`,
      ]}
      level={loosening ? 'type_profile' : undefined}
    >
      <div className="grid gap-2">
        <ValueField item={item} draft={draft} problem={reading.ok ? undefined : reading.problem} onChange={setDraft} />
        {item.nullable && (
          <Checkbox label={NO_LIMIT_TEXT} value={draft.noLimit} onChange={(noLimit) => setDraft({ ...draft, noLimit })} />
        )}
      </div>
      {loosening && <Banner tone="warning" role="status" title="한도가 느슨해지는 변경입니다" />}
      {loosening && getBootMeta().env === 'prod' && (
        <Banner tone="serious" role="status" title="실전에서는 조이는 변경만 받습니다">
          보내면 트레이더가 거절합니다.
        </Banner>
      )}
    </CommandDialog>
  )
}

const ON_OFF = [
  { value: 'true', label: '켬' },
  { value: 'false', label: '끔' },
]

function ValueField({
  item,
  draft,
  problem,
  onChange,
}: {
  item: Setting
  draft: Draft
  problem: string | undefined
  onChange: (draft: Draft) => void
}) {
  const set = (entry: Draft['entry']) => onChange({ ...draft, entry })
  const text = String(draft.entry ?? '')
  const shared = { label: '새 값', error: problem, hint: rangeText(item), disabled: draft.noLimit }
  switch (item.kind) {
    case 'enum':
      return (
        <Select
          label="새 값"
          value={text}
          onChange={set}
          options={item.choices.map((value) => ({ value, label: choiceLabel(item.key, value) }))}
        />
      )
    case 'bool':
      return <SegmentedControl label="새 값" options={ON_OFF} value={text} onChange={set} />
    case 'int':
      return (
        <NumberField
          {...shared}
          value={draft.entry === null ? null : Number(draft.entry)}
          onChange={set}
          min={item.minimum === null ? undefined : Number(item.minimum)}
          max={item.maximum === null ? undefined : Number(item.maximum)}
          step={1}
          unit={item.unit ?? undefined}
        />
      )
    default:
      return (
        <TextField
          {...shared}
          label={item.unit === null ? '새 값' : `새 값(${item.unit})`}
          value={text}
          onChange={(v) => set(v.trim())}
          inputMode="decimal"
          autoComplete="off"
        />
      )
  }
}

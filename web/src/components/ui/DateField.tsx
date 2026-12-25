import { type ComponentProps, useState } from 'react'
import { type FieldBase, FieldShell } from './FieldShell.tsx'

export interface DateFieldProps
  extends FieldBase, Omit<ComponentProps<'input'>, 'id' | 'type' | 'className' | 'value' | 'onChange'> {
  /** 'YYYY-MM-DD'. 비었으면 빈 문자열. */
  value: string
  /** 비었거나 다 친 날만 알린다. */
  onChange: (value: string) => void
  min?: string
  max?: string
}

/** 브라우저는 연도의 첫 글자를 치자마자 `0002-12-23`을 온전한 날짜라고 알린다. */
function isWhole(text: string): boolean {
  return text === '' || /^20\d{2}-\d{2}-\d{2}$/.test(text)
}

export function DateField({ label, error, hint, value, onChange, onBlur, ...rest }: DateFieldProps) {
  // 치는 동안의 글자는 칸이 들고 있는다. 값을 주소에 두는 화면은 새 값을 한발 늦게 돌려주므로(라우터의 transition),
  // 값에 바로 묶으면 그사이 친 글자가 지워지고 남은 글자가 다른 날이 된다.
  const [draft, setDraft] = useState({ text: value, seen: value })
  if (draft.seen !== value) {
    // 연도를 치는 도중에 온 값은 앞서 알린 날이 이제야 돌아온 것이다.
    const typing = draft.text !== draft.seen && !isWhole(draft.text)
    setDraft({ text: typing ? draft.text : value, seen: value })
  }

  return (
    <FieldShell label={label} error={error} hint={hint}>
      {(a11y) => (
        <input
          {...rest}
          {...a11y}
          type="date"
          className="field tabular-nums"
          value={draft.text}
          onChange={(event) => {
            const text = event.target.value
            setDraft({ text, seen: value })
            if (isWhole(text)) onChange(text)
          }}
          onBlur={(event) => {
            // 치다 만 날은 적용되지 않았다. 칸에 남으면 그날로 거른 것처럼 보인다.
            if (!isWhole(draft.text)) setDraft({ text: value, seen: value })
            onBlur?.(event)
          }}
        />
      )}
    </FieldShell>
  )
}

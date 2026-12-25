import type { ComponentProps } from 'react'
import { type FieldBase, FieldShell } from './FieldShell.tsx'

export interface NumberFieldProps
  extends FieldBase, Omit<ComponentProps<'input'>, 'id' | 'type' | 'className' | 'value' | 'onChange'> {
  /** 빈 칸이면 null. 숫자가 아닌 글자는 칸에 들어가지 않는다. */
  value: number | null
  onChange: (value: number | null) => void
  min?: number
  max?: number
  step?: number
  unit?: string
}

/** 수량·횟수 같은 수. 정밀도를 지켜야 하는 10진 값은 `TextField`로 받는다. */
export function NumberField({ label, error, hint, value, onChange, unit, ...rest }: NumberFieldProps) {
  return (
    <FieldShell label={label} error={error} hint={hint}>
      {(a11y) => (
        <div className="flex items-center gap-2">
          <input
            {...rest}
            {...a11y}
            type="number"
            inputMode="decimal"
            className="field [appearance:textfield] tabular-nums [&::-webkit-inner-spin-button]:appearance-none"
            value={value ?? ''}
            // 브라우저는 숫자가 되지 못한 글자("5-", "1e")를 빈 값이라고 알린다. 비우면 전량이 되는 수량 칸에서는
            // 오타가 전량이 되므로, 마지막 값으로 되돌려 보이는 것과 넘기는 것이 늘 같게 한다.
            // onChange에서는 할 수 없다: 빈 칸에 친 "-"는 값이 그대로여서 React가 부르지 않는다.
            onInput={({ currentTarget: input }) => {
              if (input.validity.badInput) input.value = value === null ? '' : String(value)
            }}
            onChange={(event) => {
              const next = event.target.valueAsNumber
              onChange(Number.isNaN(next) ? null : next)
            }}
            // 화면을 굴리다가 포커스가 남은 칸의 수량이 바뀌는 사고를 막는다.
            onWheel={(event) => event.currentTarget.blur()}
          />
          {unit !== undefined && <span className="shrink-0 text-ink-2">{unit}</span>}
        </div>
      )}
    </FieldShell>
  )
}

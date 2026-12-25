import type { ComponentProps } from 'react'
import { type FieldBase, FieldShell } from './FieldShell.tsx'
import { Icon } from './Icon.tsx'

export interface Option<V extends string = string> {
  value: V
  label: string
}

export interface SelectProps<V extends string>
  extends FieldBase, Omit<ComponentProps<'select'>, 'id' | 'className' | 'value' | 'onChange' | 'children'> {
  value: V
  onChange: (value: V) => void
  options: readonly Option<V>[]
}

export function Select<V extends string>({ label, error, hint, value, onChange, options, ...rest }: SelectProps<V>) {
  const listed = options.some((o) => o.value === value)
  return (
    <FieldShell label={label} error={error} hint={hint}>
      {(a11y) => (
        <div className="relative">
          <select
            {...rest}
            {...a11y}
            className="field appearance-none pr-8"
            value={value}
            onChange={(event) => onChange(event.target.value as V)}
          >
            {/* 값이 선택지에 없으면 브라우저는 첫 선택지를 고른 것처럼 그린다. 청산할 종목이 보이는 것과 달라진다. */}
            {!listed && (
              <option value={value} disabled hidden>
                {value === '' ? '선택하세요' : `${value} (목록에 없음)`}
              </option>
            )}
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <span className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-ink-2">
            <Icon name="chevron-down" />
          </span>
        </div>
      )}
    </FieldShell>
  )
}

import type { ComponentProps } from 'react'
import { type FieldBase, FieldShell } from './FieldShell.tsx'

export interface TextFieldProps
  extends FieldBase, Omit<ComponentProps<'input'>, 'id' | 'type' | 'className' | 'value' | 'onChange'> {
  value: string
  onChange: (value: string) => void
}

export function TextField({ label, error, hint, value, onChange, ...rest }: TextFieldProps) {
  return (
    <FieldShell label={label} error={error} hint={hint}>
      {(a11y) => (
        <input
          {...rest}
          {...a11y}
          type="text"
          className="field"
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </FieldShell>
  )
}

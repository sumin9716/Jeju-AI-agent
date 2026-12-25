import { type ComponentProps, useId } from 'react'
import type { FieldBase } from './FieldShell.tsx'

export interface CheckboxProps
  extends FieldBase, Omit<ComponentProps<'input'>, 'id' | 'type' | 'className' | 'value' | 'checked' | 'onChange'> {
  value: boolean
  onChange: (value: boolean) => void
}

export function Checkbox({ label, error, hint, value, onChange, ...rest }: CheckboxProps) {
  const id = useId()
  const hintId = `${id}-hint`
  const errorId = `${id}-error`
  const describedBy = [hint !== undefined && hintId, error !== undefined && errorId].filter(Boolean).join(' ')
  return (
    <div>
      <label className="inline-flex min-h-8 cursor-pointer items-center gap-2">
        <input
          {...rest}
          type="checkbox"
          className="size-4 shrink-0 cursor-pointer accent-ink"
          checked={value}
          onChange={(event) => onChange(event.target.checked)}
          aria-invalid={error === undefined ? undefined : true}
          aria-describedby={describedBy === '' ? undefined : describedBy}
        />
        {label}
      </label>
      {hint !== undefined && (
        <p id={hintId} className="text-caption text-ink-2">
          {hint}
        </p>
      )}
      {error !== undefined && (
        <p id={errorId} className="field-error">
          {error}
        </p>
      )}
    </div>
  )
}

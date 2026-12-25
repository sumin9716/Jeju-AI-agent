import { type ReactNode, useId } from 'react'
import { Icon } from './Icon.tsx'

/** 모든 입력 칸이 함께 받는 것. */
export interface FieldBase {
  label: ReactNode
  error?: string
  hint?: string
}

/** 라벨과 오류를 입력에 잇는 속성. */
export interface ControlA11y {
  id: string
  'aria-invalid': true | undefined
  'aria-describedby': string | undefined
}

/** 라벨·도움말·오류를 입력에 연결하는 틀(키트 안에서만 쓴다). */
export function FieldShell({
  label,
  error,
  hint,
  children,
}: FieldBase & { children: (a11y: ControlA11y) => ReactNode }) {
  const id = useId()
  const hintId = `${id}-hint`
  const errorId = `${id}-error`
  const describedBy = [hint !== undefined && hintId, error !== undefined && errorId].filter(Boolean).join(' ')
  return (
    <div className="min-w-0">
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      {children({
        id,
        'aria-invalid': error === undefined ? undefined : true,
        'aria-describedby': describedBy === '' ? undefined : describedBy,
      })}
      {hint !== undefined && (
        <p id={hintId} className="mt-1 text-caption text-ink-2">
          {hint}
        </p>
      )}
      {error !== undefined && (
        <p id={errorId} className="field-error flex items-start gap-1">
          <span className="flex h-[18px] items-center">
            <Icon name="alert" />
          </span>
          {error}
        </p>
      )}
    </div>
  )
}

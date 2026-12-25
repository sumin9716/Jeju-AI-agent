import { useId } from 'react'
import { cx } from './cx.ts'
import { Icon } from './Icon.tsx'
import type { Option } from './Select.tsx'

export interface ChipToggleGroupProps<V extends string> {
  label: string
  options: readonly Option<V>[]
  values: readonly V[]
  onChange: (values: V[]) => void
}

/** 여럿 고르기. 고른 순서와 무관하게 `options`의 순서로 돌려줘 URL과 조회 키가 흔들리지 않는다. */
export function ChipToggleGroup<V extends string>({ label, options, values, onChange }: ChipToggleGroupProps<V>) {
  const id = useId()
  const toggle = (v: V) =>
    onChange(options.map((o) => o.value).filter((o) => (o === v ? !values.includes(o) : values.includes(o))))
  return (
    <div role="group" aria-labelledby={id} className="flex flex-wrap items-center gap-1.5">
      <span id={id} className="mr-1 text-table whitespace-nowrap text-ink-2">
        {label}
      </span>
      {options.map((o) => {
        const pressed = values.includes(o.value)
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={pressed}
            className={cx(
              'chip min-h-8 cursor-pointer rounded-md px-2.5 text-table',
              pressed ? 'border-ink bg-ink text-plane' : 'border-control text-ink-2 hover:text-ink',
            )}
            onClick={() => toggle(o.value)}
          >
            {pressed && <Icon name="check" />}
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

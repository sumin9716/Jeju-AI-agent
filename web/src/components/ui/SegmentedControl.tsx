import { useId } from 'react'
import type { Option } from './Select.tsx'

export interface SegmentedControlProps<V extends string> {
  label: string
  options: readonly Option<V>[]
  value: V
  onChange: (value: V) => void
}

/** 두셋 가운데 하나 고르기. 네이티브 라디오라서 화살표 키와 낭독이 그대로 동작한다. */
export function SegmentedControl<V extends string>({ label, options, value, onChange }: SegmentedControlProps<V>) {
  const id = useId()
  return (
    <div role="radiogroup" aria-labelledby={id} className="inline-flex items-center gap-2">
      <span id={id} className="text-table whitespace-nowrap text-ink-2">
        {label}
      </span>
      <div className="inline-flex rounded-md border border-control bg-plane">
        {options.map((o) => (
          // 누르는 자리는 칸 전체(32px)이고 칠해지는 자리는 그보다 2px 안쪽이다.
          // 고대비 모드는 바탕색을 지우므로 고른 칸에 밑줄을 긋는다.
          <label key={o.value} className="group relative inline-flex min-h-8 p-0.5">
            <input
              type="radio"
              name={id}
              className="peer absolute inset-0 size-full cursor-pointer opacity-0"
              checked={o.value === value}
              onChange={() => onChange(o.value)}
            />
            <span className="inline-flex items-center rounded px-3 text-table whitespace-nowrap text-ink-2 group-hover:text-ink peer-checked:bg-ink peer-checked:text-plane forced-colors:peer-checked:underline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ink">
              {o.label}
            </span>
          </label>
        ))}
      </div>
    </div>
  )
}

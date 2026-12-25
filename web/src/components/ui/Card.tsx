import { type ReactNode, useId } from 'react'
import type { IsoInstant } from '../../lib/time.ts'
import { AsOf } from './AsOf.tsx'

export interface CardProps {
  title?: ReactNode
  actions?: ReactNode
  /** 내용의 기준 시각. 넘기면 제목 옆에 보인다(모르면 null). */
  asOf?: IsoInstant | null
  children: ReactNode
}

export function Card({ title, actions, asOf, children }: CardProps) {
  const titleId = useId()
  const titled = title !== undefined
  return (
    <section className="card" aria-labelledby={titled ? titleId : undefined}>
      {(titled || actions !== undefined || asOf !== undefined) && (
        <div className="mb-3 flex min-h-7 flex-wrap items-center gap-x-3 gap-y-2">
          {titled && (
            <h2 id={titleId} className="text-section font-bold">
              {title}
            </h2>
          )}
          {asOf !== undefined && <AsOf at={asOf} />}
          {actions !== undefined && <div className="ml-auto flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

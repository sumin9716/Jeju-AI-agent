import { Link } from 'react-router'

export interface SymbolCellProps {
  symbol: string
  name?: string | null
  to?: string
}

/** 종목명과 코드. 이름을 모르면 코드만 보인다. */
export function SymbolCell({ symbol, name, to }: SymbolCellProps) {
  const body = (
    <>
      {name !== undefined && name !== null && <span className="whitespace-nowrap">{name}</span>}
      <span className="font-mono text-caption whitespace-nowrap text-ink-2">{symbol}</span>
    </>
  )
  const className = 'inline-flex flex-wrap items-baseline gap-x-1.5'
  // 표는 누를 수 있는 행의 첫 칸에 밑줄을 긋는다. CSS는 밑줄을 inline-flex 안으로 넘기지 않으므로 직접 물려받는다.
  if (to === undefined) return <span className={`${className} [text-decoration:inherit]`}>{body}</span>
  return (
    // 줄의 높이는 그대로 두고 누르는 자리만 위아래로 넓힌다.
    <Link to={to} className={`${className} -my-1 py-1 underline decoration-axis underline-offset-4 hover:decoration-ink`}>
      {body}
    </Link>
  )
}

import { useParams } from 'react-router'
import { PositionDetail } from './PositionDetail.tsx'
import { PositionsTable } from './PositionsTable.tsx'

/** 보유 종목. 주소에 종목 코드가 있으면 그 종목의 상세다. */
export function PositionsPage() {
  const { symbol } = useParams()
  return (
    <section data-testid="page-positions">
      {symbol === undefined ? <PositionsTable /> : <PositionDetail key={symbol} symbol={symbol} />}
    </section>
  )
}

/** 시세. 목록에서는 장 일정과 감시 종목의 지금 가격을, 종목을 고르면 봉과 거래 조건을 본다. */
import { useParams } from 'react-router'
import { PageHeader } from '../../components/ui/index.ts'
import { SessionCard } from './SessionCard.tsx'
import { SymbolPanel } from './SymbolPanel.tsx'
import { WatchlistTable } from './WatchlistTable.tsx'

export function MarketPage() {
  const { symbol } = useParams()
  return (
    <section data-testid="page-market">
      {symbol === undefined ? (
        <>
          <PageHeader title="시세" subtitle="장 일정과 감시 종목의 현재가를 봅니다." />
          <div className="grid grid-cols-1 gap-4">
            <SessionCard />
            <WatchlistTable />
          </div>
        </>
      ) : (
        // 종목을 바꾸면 앞 종목의 가격과 견줘 번쩍이지 않게 새로 시작한다.
        <SymbolPanel key={symbol} symbol={symbol} />
      )}
    </section>
  )
}

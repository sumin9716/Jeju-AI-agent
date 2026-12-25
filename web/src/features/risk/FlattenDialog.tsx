import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { q } from '../../api/keys.ts'
import { CommandDialog, type CommandInput } from '../../commands/index.ts'
import { Banner, QueryBoundary, SegmentedControl, Select, SymbolCell } from '../../components/ui/index.ts'
import { fmtKRW, fmtQty } from '../../lib/format.ts'
import { FLATTEN_SCOPE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'

type Scope = Schemas['FlattenScope']

const SCOPES = (['all', 'symbol'] as const).map((value) => ({ value, label: FLATTEN_SCOPE_LABEL[value] }))

/**
 * `전 종목`은 보유 목록을 읽지 못해도, 보유가 없어도 보낼 수 있다. 대상은 트레이더가 자기 원장에서 정하고,
 * 팔 것이 없어도 나가 있는 진입 주문은 취소한다.
 */
export function FlattenDialog({ entriesOpen, onClose }: { entriesOpen: boolean; onClose: () => void }) {
  const query = useQuery(q.positions.list(false))
  const [scope, setScope] = useState<Scope>('all')
  const [picked, setPicked] = useState('')
  let input: CommandInput<'trading.flatten'> | null = { path: {}, body: { scope } }
  if (scope === 'symbol') {
    // 고른 뒤에 다 팔렸으면 다시 고르게 한다.
    const held = query.data?.items.some((p) => p.symbol === picked) === true
    input = held ? { path: {}, body: { scope, symbol: picked } } : null
  }
  return (
    <CommandDialog
      type="trading.flatten"
      open
      onClose={onClose}
      danger
      input={input}
      lines={[
        '보유 수량 전부에 대해 청산 의도를 만듭니다 — 체결은 시장 상황에 달려 있습니다',
        '진입이나 판단 청산 주문이 나가 있으면 먼저 취소합니다',
      ]}
    >
      <SegmentedControl label="범위" options={SCOPES} value={scope} onChange={setScope} />
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={<p className="text-ink-2">보유 종목이 없습니다</p>}
      >
        {({ items }) => (
          <div className="grid gap-3">
            {scope === 'symbol' && (
              <Select
                label="종목"
                value={picked}
                onChange={setPicked}
                options={items.map((p) => ({ value: p.symbol, label: `${p.name ?? p.symbol} (${p.symbol})` }))}
              />
            )}
            <Targets items={scope === 'all' ? items : items.filter((p) => p.symbol === picked)} />
          </div>
        )}
      </QueryBoundary>
      {entriesOpen && (
        <Banner tone="warning" title="신규 진입이 열려 있어 청산한 뒤에 다시 살 수 있습니다">
          막으려면 먼저 일시정지하세요.
        </Banner>
      )}
    </CommandDialog>
  )
}

/** 무엇이 팔리는지 보내기 전에 보인다. */
function Targets({ items }: { items: readonly Schemas['PositionOut'][] }) {
  if (items.length === 0) return null
  return (
    <ul aria-label="청산 대상" className="max-h-44 overflow-y-auto rounded-md border border-hairline text-table">
      {items.map((p) => (
        <li key={p.position_id} className="flex items-baseline gap-3 border-b border-hairline px-3 py-1.5 last:border-b-0">
          <SymbolCell symbol={p.symbol} name={p.name} />
          <span className="num ml-auto">{fmtQty(p.qty)}</span>
          <span className="num w-28 text-ink-2">{fmtKRW(p.eval_krw)}</span>
        </li>
      ))}
    </ul>
  )
}

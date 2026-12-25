import { useState } from 'react'
import { DateField, type Option, Select, TextField } from '../../components/ui/index.ts'
import { SIDE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { type CommonFilters, isSymbol } from './filters.ts'

const SIDES: readonly Option<Schemas['Side'] | ''>[] = [
  { value: '', label: '전체' },
  { value: 'BUY', label: SIDE_LABEL.BUY },
  { value: 'SELL', label: SIDE_LABEL.SELL },
]

/**
 * 종목 코드. 치는 동안의 글자는 칸이 들고 있고 여섯 자리가 차야 주소에 적는다. 라우터는 주소를 transition으로
 * 바꾸므로 칸을 주소에 바로 묶으면 빨리 친 글자가 옛 값으로 되돌아간다. 날짜는 키트의 칸이 같은 일을 한다.
 */
function SymbolFilter({ value, onChange }: { value: string; onChange: (value: string | null) => void }) {
  const [draft, setDraft] = useState({ text: value, seen: value })
  const [left, setLeft] = useState(false)
  if (draft.seen !== value) {
    // 한 글자를 지워 스스로 비운 것이면 남은 글자를 지킨다. 그 밖에는 밖에서 주소가 바뀐 것이다.
    const typing = value === '' && !isSymbol(draft.text)
    setDraft({ text: typing ? draft.text : value, seen: value })
  }
  const { text } = draft
  return (
    <TextField
      label="종목 코드(6자리)"
      value={text}
      onChange={(raw) => {
        const next = raw.trim().toUpperCase()
        setDraft({ text: next, seen: draft.seen })
        onChange(isSymbol(next) ? next : null)
      }}
      onFocus={() => setLeft(false)}
      onBlur={() => setLeft(true)}
      // 종목 이름이나 치다 만 코드로는 걸러지지 않는다. 치는 동안에는 말하지 않고 칸을 떠나면 알린다.
      error={left && text !== '' && !isSymbol(text) ? '6자리를 적으세요' : undefined}
      autoComplete="off"
      spellCheck={false}
    />
  )
}

/** 세 목록이 함께 쓰는 칸. 매매 방향은 주문과 체결에만 있다. */
export function CommonFields({ filters, withSide = false }: { filters: CommonFilters; withSide?: boolean }) {
  return (
    <>
      <div className="w-36">
        <SymbolFilter key={filters.epoch} value={filters.symbol} onChange={filters.setSymbol} />
      </div>
      {withSide && (
        <div className="w-24">
          <Select
            label="매매 방향"
            value={filters.side}
            options={SIDES}
            onChange={(side) => filters.setSide(side === '' ? null : side)}
          />
        </div>
      )}
      <div className="w-38">
        <DateField
          key={filters.epoch}
          label="거래일"
          value={filters.date}
          onChange={(date) => filters.setDate(date === '' ? null : date)}
        />
      </div>
    </>
  )
}

/** 세 목록의 필터. 값은 주소에 두어 새로 고치거나 탭을 옮겨도 남는다. */
import { useState } from 'react'
import type { Schemas } from '../../lib/schema.ts'
import { kstDateOf, parseInstant } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'

export const isSymbol = (text: string) => /^[0-9A-Z]{6}$/.test(text)

/** 달력에 있는 날인가. `2026-02-31`은 모양이 맞아도 날짜 칸이 빈칸으로 보이고 서버는 422로 거절한다. */
function isDate(text: string): boolean {
  if (!/^20\d\d-\d\d-\d\d$/.test(text)) return false
  const ms = parseInstant(`${text}T00:00:00+09:00`)
  return !Number.isNaN(ms) && kstDateOf(ms) === text
}

/** 아는 값만 고른다. 손으로 고친 주소 때문에 목록이 422로 비지 않게 한다. */
export function known<V extends string>(labels: Record<V, string>, values: readonly string[]): V[] {
  return (Object.keys(labels) as V[]).filter((value) => values.includes(value))
}

/** 주문 창을 뺀 지금의 질의. 목록과 의도 상세를 오갈 때 이어 준다. */
export function withoutOrder(params: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(params)
  next.delete('order')
  return next
}

export interface CommonFilters {
  symbol: string
  side: Schemas['Side'] | ''
  date: string
  setSymbol: (value: string | null) => void
  setSide: (value: string | null) => void
  setDate: (value: string | null) => void
  active: boolean
  reset: () => void
  /** 초기화할 때마다 는다. 치다 만 칸까지 비우려고 칸의 `key`로 쓴다. */
  epoch: number
}

/** 종목·매매 방향·거래일. 어긋난 값은 없는 것으로 본다. */
export function useCommonFilters(): CommonFilters {
  const [symbol, setSymbol] = useQueryParam('symbol', '')
  const [side, setSide] = useQueryParam('side', '')
  const [date, setDate] = useQueryParam('date', '')
  const [epoch, setEpoch] = useState(0)
  const values = {
    symbol: isSymbol(symbol) ? symbol : '',
    side: side === 'BUY' || side === 'SELL' ? side : '',
    date: isDate(date) ? date : '',
  } as const
  return {
    ...values,
    setSymbol,
    setSide,
    setDate,
    active: values.symbol !== '' || values.side !== '' || values.date !== '',
    reset: () => {
      setSymbol(null)
      setSide(null)
      setDate(null)
      setEpoch((n) => n + 1)
    },
    epoch,
  }
}

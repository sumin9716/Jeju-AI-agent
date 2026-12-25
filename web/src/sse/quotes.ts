/** 스트림으로 받은 종목별 최신 시세. 손실을 허용하는 값이라 조회 캐시에 섞지 않고 화면에서 합친다. */
import type { Dec } from '../lib/format.ts'
import type { Schemas } from '../lib/schema.ts'
import { createStore, useStore } from '../lib/store.ts'
import { type IsoInstant, parseInstant } from '../lib/time.ts'
import type { QuoteItem } from './frames.ts'

const EMPTY: ReadonlyMap<string, QuoteItem> = new Map()
const quotes = createStore(EMPTY)

function sameQuote(a: QuoteItem | undefined, b: QuoteItem): boolean {
  return (
    a !== undefined &&
    a.at === b.at &&
    a.last === b.last &&
    a.change_pct === b.change_pct &&
    a.volume === b.volume &&
    a.stale === b.stale
  )
}

/** 값이 그대로인 종목은 참조를 유지한다. 그래야 바뀐 종목을 보는 컴포넌트만 다시 그려진다. */
export function applyQuotes(items: readonly QuoteItem[]): void {
  quotes.set((prev) => {
    const next = new Map(prev)
    for (const item of items) {
      if (!sameQuote(prev.get(item.symbol), item)) next.set(item.symbol, item)
    }
    return next
  })
}

export function clearQuotes(): void {
  quotes.set(EMPTY)
}

export function useQuote(symbol: string | null): QuoteItem | undefined {
  return useStore(quotes, (m) => (symbol === null ? undefined : m.get(symbol)))
}

export interface LiveQuote {
  last: number | null
  changePct: Dec | null
  volume: number | null
  at: IsoInstant | null
  stale: boolean
  source: 'stream' | 'rest' | 'none'
}

/** 조회로 받은 시세와 스트림 시세 가운데 늦은 쪽을 고른다. 스트림이 끊기면 스트림 값은 오래된 것으로 본다. */
export function mergeQuote(
  rest: Schemas['QuoteOut'] | null,
  live: QuoteItem | undefined,
  streamLive: boolean,
): LiveQuote {
  // 글자로 견주지 않는다. 소수점 아래 자릿수가 달라도 같은 순간일 수 있다.
  const useLive = live !== undefined && (rest === null || parseInstant(live.at) >= parseInstant(rest.at))
  const picked = useLive ? live : rest
  if (picked === null) return { last: null, changePct: null, volume: null, at: null, stale: true, source: 'none' }
  // 낡았다는 통지는 한 번뿐이고 재연결하는 사이에 놓칠 수 있다. 조회가 같은 시세를 낡았다고 하면 그 말을 따른다.
  const outdated = useLive && rest !== null && rest.stale && parseInstant(live.at) === parseInstant(rest.at)
  return {
    last: picked.last,
    changePct: picked.change_pct,
    volume: picked.volume,
    at: picked.at,
    stale: picked.stale || outdated || (useLive && !streamLive),
    source: useLive ? 'stream' : 'rest',
  }
}

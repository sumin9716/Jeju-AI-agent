/** 목록의 칸과 상세가 같은 규칙으로 합친 현재가를 보게 한다. */
import { useEffect, useRef, useState } from 'react'
import { PRICE_FLASH_MS } from '../../config.ts'
import { useRuntime } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { type IsoDate, type IsoInstant, kstDateOf, parseInstant } from '../../lib/time.ts'
import { type LiveQuote, mergeQuote, useQuote } from '../../sse/index.ts'

/** 조회로 받은 시세에 스트림의 시세를 얹는다. 그 종목의 시세가 바뀔 때만 다시 그려진다. */
export function useLiveQuote(symbol: string, rest: Schemas['QuoteOut'] | null): LiveQuote {
  const live = useQuote(symbol)
  const streamLive = useRuntime((s) => s.stream.phase === 'live')
  return mergeQuote(rest, live, streamLive)
}

/** 시세가 `day`의 것이 아닌지. 그러면 날짜를 함께 적는다. `day`를 아직 모를 때도 적는 편이 안전하다. */
export function isOtherDay(at: IsoInstant, day: IsoDate | null): boolean {
  return kstDateOf(parseInstant(at)) !== day
}

/** 가격이 움직인 직후에만 돌려주는 강조 클래스. 처음 나타난 값은 움직인 것이 아니다. */
export function usePriceFlash(price: number | null): 'flash-up' | 'flash-down' | undefined {
  const before = useRef(price)
  const [flash, setFlash] = useState<'flash-up' | 'flash-down'>()
  useEffect(() => {
    const from = before.current
    before.current = price
    if (from === null || price === null || from === price) {
      setFlash(undefined)
      return
    }
    setFlash(price > from ? 'flash-up' : 'flash-down')
    const timer = setTimeout(() => setFlash(undefined), PRICE_FLASH_MS)
    return () => clearTimeout(timer)
  }, [price])
  return flash
}

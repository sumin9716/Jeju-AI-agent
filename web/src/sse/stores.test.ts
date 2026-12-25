import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ACTIVITY_BUFFER_SIZE, SSE_INVALIDATE_WINDOW_MS } from '../config.ts'
import { aQuoteOut } from '../test/fixtures/entities.ts'
import { eventOf } from '../test/fixtures/frames.ts'
import { clearLiveEvents, pushLiveEvent, useLiveEvents } from './activity.ts'
import type { QuoteItem } from './frames.ts'
import { applyQuotes, clearQuotes, mergeQuote, useQuote } from './quotes.ts'

function aQuote(over: Partial<QuoteItem> = {}): QuoteItem {
  return {
    symbol: '005930',
    last: 71_600,
    change_pct: '1.4164',
    bid1: null,
    ask1: null,
    volume: 1_234_600,
    at: '2026-12-23T00:10:02Z',
    stale: false,
    ...over,
  }
}

afterEach(() => {
  act(() => {
    clearLiveEvents()
    clearQuotes()
  })
  vi.useRealTimers()
})

describe('실시간 이벤트 버퍼', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  function flush(): void {
    act(() => vi.advanceTimersByTime(SSE_INVALIDATE_WINDOW_MS))
  }

  it('ring_buffer_caps_and_dedupes', () => {
    const { result } = renderHook(() => useLiveEvents())
    for (let n = 1; n <= ACTIVITY_BUFFER_SIZE + 5; n += 1) {
      pushLiveEvent(eventOf(n))
      pushLiveEvent(eventOf(n))
    }
    flush()
    const ids = result.current.map((e) => e.id)
    expect(ids).toHaveLength(ACTIVITY_BUFFER_SIZE)
    expect(ids[0]).toBe(ACTIVITY_BUFFER_SIZE + 5)
    expect(ids.at(-1)).toBe(6)
    expect(new Set(ids).size).toBe(ids.length)
  })

  it('burst_renders_once', () => {
    let renders = 0
    const { result } = renderHook(() => {
      renders += 1
      return useLiveEvents()
    })
    for (let n = 1; n <= 100; n += 1) pushLiveEvent(eventOf(n))
    expect(result.current).toEqual([])
    flush()
    expect(result.current).toHaveLength(100)
    expect(renders).toBe(2)
  })

  it('clear_is_immediate_and_cancels_pending', () => {
    const { result } = renderHook(() => useLiveEvents())
    pushLiveEvent(eventOf(1))
    flush()
    pushLiveEvent(eventOf(2))
    act(() => clearLiveEvents())
    expect(result.current).toEqual([])
    flush()
    expect(result.current).toEqual([])
    // 비운 뒤에도 새 이벤트는 다시 창 하나 뒤에 보인다.
    pushLiveEvent(eventOf(3))
    flush()
    expect(result.current.map((e) => e.id)).toEqual([3])
  })
})

describe('시세', () => {
  it('use_quote_rerenders_only_its_symbol', () => {
    const renders: Record<string, number> = { '005930': 0, '000660': 0 }
    const watch = (symbol: string) =>
      renderHook(() => {
        renders[symbol] += 1
        return useQuote(symbol)
      }).result
    const a = watch('005930')
    const b = watch('000660')
    act(() => applyQuotes([aQuote(), aQuote({ symbol: '000660', last: 182_300 })]))
    expect(a.current?.last).toBe(71_600)
    expect(b.current?.last).toBe(182_300)
    expect(renders).toEqual({ '005930': 2, '000660': 2 })

    act(() => applyQuotes([aQuote({ last: 71_700 }), aQuote({ symbol: '000660', last: 182_300 })]))
    expect(a.current?.last).toBe(71_700)
    expect(renders).toEqual({ '005930': 3, '000660': 2 })
  })

  it.each([
    ['last', 71_700],
    ['change_pct', '1.5000'],
    ['volume', 1_234_700],
    ['at', '2026-12-23T00:10:03Z'],
    ['stale', true],
  ] as const)('any_shown_field_updates_quote: %s', (field, value) => {
    const { result } = renderHook(() => useQuote('005930'))
    act(() => applyQuotes([aQuote()]))
    act(() => applyQuotes([aQuote({ [field]: value })]))
    expect(result.current?.[field]).toBe(value)
  })

  it('unknown_or_missing_symbol_is_undefined', () => {
    act(() => applyQuotes([aQuote()]))
    expect(renderHook(() => useQuote(null)).result.current).toBeUndefined()
    expect(renderHook(() => useQuote('035720')).result.current).toBeUndefined()
    const { result } = renderHook(() => useQuote('005930'))
    act(() => clearQuotes())
    expect(result.current).toBeUndefined()
  })

  it.each([
    ['스트림이 늦으면 스트림', '2026-12-23T00:10:02Z', '2026-12-23T00:10:01.800000Z', 'stream'],
    ['같은 순간이면 스트림', '2026-12-23T00:10:02Z', '2026-12-23T00:10:02.000000Z', 'stream'],
    ['조회가 늦으면 조회', '2026-12-23T00:10:01Z', '2026-12-23T00:10:01.800000Z', 'rest'],
  ] as const)('merge_quote_prefers_newer: %s', (_, liveAt, restAt, source) => {
    const merged = mergeQuote(aQuoteOut({ at: restAt }), aQuote({ at: liveAt }), true)
    expect(merged).toEqual(
      source === 'stream'
        ? { last: 71_600, changePct: '1.4164', volume: 1_234_600, at: liveAt, stale: false, source }
        : { last: 71_500, changePct: '1.2748', volume: 1_234_567, at: restAt, stale: false, source },
    )
  })

  it('merge_quote_falls_back_to_what_exists', () => {
    expect(mergeQuote(null, aQuote(), true)).toMatchObject({ last: 71_600, source: 'stream', stale: false })
    expect(mergeQuote(aQuoteOut(), undefined, true)).toMatchObject({ last: 71_500, source: 'rest', stale: false })
    expect(mergeQuote(null, undefined, true)).toEqual({
      last: null,
      changePct: null,
      volume: null,
      at: null,
      stale: true,
      source: 'none',
    })
  })

  it.each([
    ['같은 순간', '2026-12-23T00:10:02Z', '2026-12-23T00:10:02.000000Z', true],
    ['그 뒤로 새 시세가 왔다', '2026-12-23T00:10:03Z', '2026-12-23T00:10:02Z', false],
  ])('merge_quote_heeds_staleness_it_missed: %s', (_, liveAt, restAt, stale) => {
    // 서버는 시세가 낡았다는 것을 한 번만 알린다. 그 프레임을 놓쳤어도 조회가 말해 준다.
    const merged = mergeQuote(aQuoteOut({ at: restAt, stale: true }), aQuote({ at: liveAt }), true)
    expect(merged).toMatchObject({ source: 'stream', last: 71_600, stale })
  })

  it('merge_quote_stale_when_stream_down', () => {
    expect(mergeQuote(null, aQuote(), false)).toMatchObject({ last: 71_600, source: 'stream', stale: true })
    // 조회로 받은 값의 신선도는 서버가 정한다. 스트림이 끊긴 것과는 무관하다.
    expect(mergeQuote(aQuoteOut(), undefined, false).stale).toBe(false)
    expect(mergeQuote(aQuoteOut({ stale: true }), undefined, true).stale).toBe(true)
    expect(mergeQuote(null, aQuote({ stale: true }), true).stale).toBe(true)
  })
})

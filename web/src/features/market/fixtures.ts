/** 이 화면의 시험 표본. 2026-12-23 10:24의 정규장이고 종목은 가짜다. */
import type { Schemas } from '../../lib/schema.ts'
import { type IsoDate, isoOf, parseInstant } from '../../lib/time.ts'

export const TRADE_DATE = '2026-12-23'

/** KST 'HH:MM' 또는 'HH:MM:SS'를 서버가 주는 꼴(UTC)의 순간으로. */
export const at = (kst: string, date: IsoDate = TRADE_DATE) =>
  isoOf(parseInstant(`${date}T${kst.length === 5 ? `${kst}:00` : kst}+09:00`))

export function sampleInstants(): Schemas['SessionInstantsOut'] {
  return {
    trade_date: TRADE_DATE,
    open: at('09:00'),
    entry_window_start: at('09:05'),
    cycle_slots: [at('09:10'), at('09:20')],
    entry_cutoff: at('14:50'),
    pre_close_at: at('15:08'),
    last_order_at: at('15:10'),
    cont_end: at('15:20'),
    close: at('15:30'),
    close_job_at: at('15:35'),
    eod_report_at: at('15:50'),
  }
}

export function sampleDay(over: Partial<Schemas['MarketDayOut']> = {}): Schemas['MarketDayOut'] {
  return {
    date: TRADE_DATE,
    is_open: true,
    kind: 'normal',
    open_time: '09:00',
    close_time: '15:30',
    note: null,
    ...over,
  }
}

export function sampleSession(over: Partial<Schemas['MarketSessionOut']> = {}): Schemas['MarketSessionOut'] {
  return {
    now: at('10:24:05'),
    clock_kind: 'virtual',
    clock_speed: '60',
    trade_date: TRADE_DATE,
    phase: 'CONTINUOUS',
    day: sampleDay(),
    session: sampleInstants(),
    next_open_day: '2026-12-24',
    prev_open_day: '2026-12-22',
    coverage_days_left: 8,
    open_confirmed: { trade_date: TRADE_DATE, at: at('09:01:12'), evidence: 'first_tick' },
    ...over,
  }
}

/** 공휴일. 단계는 휴장일이고 하루의 순간들이 없다. */
export function sampleHoliday(): Schemas['MarketSessionOut'] {
  return sampleSession({
    trade_date: '2026-12-25',
    phase: 'CLOSED_DAY',
    day: sampleDay({
      date: '2026-12-25',
      is_open: false,
      kind: 'holiday',
      open_time: null,
      close_time: null,
      note: '성탄절',
    }),
    session: null,
    next_open_day: '2026-12-28',
    prev_open_day: '2026-12-24',
    coverage_days_left: 6,
  })
}

export function sampleQuote(over: Partial<Schemas['QuoteOut']> = {}): Schemas['QuoteOut'] {
  return {
    symbol: '005930',
    name: '가나전자',
    last: 71_500,
    prev_close: 70_600,
    change_pct: '1.2748',
    ask1: null,
    bid1: null,
    volume: 8_213_400,
    turnover_krw: 586_000_000_000,
    at: at('10:24:01'),
    received_at: at('10:24:02'),
    source: 'ws',
    stale: false,
    ...over,
  }
}

export function sampleWatchRow(over: Partial<Schemas['WatchlistRowOut']> = {}): Schemas['WatchlistRowOut'] {
  return {
    trade_date: TRADE_DATE,
    symbol: '005930',
    name: '가나전자',
    rank: 1,
    role: 'trade',
    adv_krw: 612_000_000_000,
    note: null,
    quote: sampleQuote(),
    ...over,
  }
}

/** 오르는 종목, 내리는 종목, 아직 시세가 없는 종목. */
export function sampleWatchlist(): Schemas['WatchlistOut'] {
  return {
    trade_date: TRADE_DATE,
    items: [
      sampleWatchRow(),
      sampleWatchRow({
        symbol: '000660',
        name: '다라반도체',
        rank: 2,
        role: 'holding',
        quote: sampleQuote({
          symbol: '000660',
          name: '다라반도체',
          last: 214_500,
          prev_close: 217_000,
          change_pct: '-1.1521',
          volume: 2_004_100,
          at: at('10:23:58'),
        }),
      }),
      sampleWatchRow({ symbol: '069500', name: null, rank: 3, role: 'regime', quote: null }),
    ],
  }
}

export function sampleInstrument(over: Partial<Schemas['InstrumentOut']> = {}): Schemas['InstrumentOut'] {
  return {
    symbol: '005930',
    name: '가나전자',
    market: 'KOSPI',
    instrument_class: 'STOCK',
    prev_close: 70_600,
    upper_limit: 91_700,
    lower_limit: 49_500,
    flags: [],
    tradable: true,
    as_of: TRADE_DATE,
    ...over,
  }
}

export function sampleBlock(over: Partial<Schemas['SymbolBlockOut']> = {}): Schemas['SymbolBlockOut'] {
  return {
    id: 5,
    symbol: '005930',
    name: '가나전자',
    reason: 'OPERATOR',
    scope: 'ENTRY',
    ref_order_id: null,
    note: '공시 확인 중',
    created_at: at('09:40'),
    expires_at: null,
    cleared_at: null,
    cleared_by: null,
    active: true,
    ...over,
  }
}

export function sampleDetail(over: Partial<Schemas['InstrumentDetailOut']> = {}): Schemas['InstrumentDetailOut'] {
  return {
    instrument: sampleInstrument(),
    quote: sampleQuote(),
    blocks: [],
    in_watchlist: true,
    position_qty: 10,
    ...over,
  }
}

export function sampleCandles(interval: Schemas['BarInterval'] = '1m'): Schemas['CandleList'] {
  const bar = (start_at: string, close: number): Schemas['CandleOut'] => ({
    start_at,
    t: parseInstant(start_at) / 1000,
    open: close - 100,
    high: close + 200,
    low: close - 300,
    close,
    volume: 12_000,
    turnover_krw: null,
    complete: true,
  })
  const items =
    interval === '1m'
      ? [bar(at('10:22'), 71_200), bar(at('10:23'), 71_400)]
      : [bar(at('00:00', '2026-12-22'), 70_600), bar(at('00:00'), 71_400)]
  return { symbol: '005930', interval, items, next_cursor: null }
}

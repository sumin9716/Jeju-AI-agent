import { describe, expect, it } from 'vitest'
import { anActivity, INTENT_ID, RUN_ID } from './fixtures.ts'
import { countMissed, type EventFilter, matchesFilter, mergeLive, pauseAt, SEVERITIES, subjectLink } from './mergeLive.ts'

const ids = (events: readonly { id: number }[]) => events.map((e) => e.id)
/** `to`부터 `from`까지, 최신이 앞이다. */
const range = (from: number, to: number) => Array.from({ length: from - to + 1 }, (_, i) => anActivity(from - i))

describe('matchesFilter', () => {
  const event = anActivity(1, { topic: 'fill', severity: 'warning', symbol: '005930', trade_date: '2026-12-23' })

  it.each<[EventFilter, boolean]>([
    [{}, true],
    [{ topics: [] }, true],
    [{ topics: ['order', 'fill'] }, true],
    [{ topics: ['order'] }, false],
    [{ severity: 'warning' }, true],
    [{ severity: 'info' }, true],
    [{ severity: 'error' }, false],
    [{ symbol: '005930' }, true],
    [{ symbol: '000660' }, false],
    [{ symbol: '' }, true],
    [{ trade_date: '2026-12-23' }, true],
    [{ trade_date: '2026-12-22' }, false],
    [{ topics: ['fill'], severity: 'notice', symbol: '005930', trade_date: '2026-12-23' }, true],
    [{ topics: ['fill'], severity: 'notice', symbol: '000660', trade_date: '2026-12-23' }, false],
  ])('%j → %s', (filter, expected) => {
    expect(matchesFilter(event, filter)).toBe(expected)
  })

  it('severity_is_a_minimum', () => {
    const passing = (min: (typeof SEVERITIES)[number]) =>
      SEVERITIES.filter((severity) => matchesFilter(anActivity(1, { severity }), { severity: min }))
    expect(SEVERITIES.map((min) => passing(min).length)).toEqual([6, 5, 4, 3, 2, 1])
    expect(passing('error')).toEqual(['error', 'critical'])
  })

  it('events_without_symbol_or_date_fail_those_filters', () => {
    const bare = anActivity(1, { symbol: null, trade_date: null })
    expect(matchesFilter(bare, { symbol: '005930' })).toBe(false)
    expect(matchesFilter(bare, { trade_date: '2026-12-23' })).toBe(false)
  })
})

describe('mergeLive', () => {
  const list = [anActivity(12), anActivity(10), anActivity(9)]

  it.each<[string, number[], number[]]>([
    ['nothing new', [], [12, 10, 9]],
    ['newer than the list', [14, 13], [14, 13, 12, 10, 9]],
    ['overlaps the list', [13, 12, 10], [13, 12, 10, 9]],
    // 조회가 조건 때문에 빼놓은 번호다. 목록에 없다고 끼워 넣지 않는다.
    ['a hole in the list', [11], [12, 10, 9]],
  ])('%s', (_, live, expected) => {
    expect(ids(mergeLive(live.map((id) => anActivity(id)), list, {}))).toEqual(expected)
  })

  it('keeps_the_same_list_when_nothing_is_added', () => {
    expect(mergeLive([anActivity(12)], list, {})).toBe(list)
    expect(mergeLive([anActivity(13)], list, { severity: 'error' })).toBe(list)
  })

  it('empty_list_takes_everything_that_matches', () => {
    expect(ids(mergeLive([anActivity(2), anActivity(1)], [], {}))).toEqual([2, 1])
  })
})

describe('countMissed', () => {
  /** 멈춘 뒤 화면의 목록이 차례로 이렇게 바뀌었다. */
  const after = (start: readonly number[], ...lists: ReturnType<typeof range>[]) =>
    lists.reduce(
      (pause, rows) => pause && countMissed(pause, 'v', rows),
      countMissed(pauseAt('v', start.map((id) => anActivity(id))), 'v', start.map((id) => anActivity(id))),
    )

  it('adds_up_even_when_the_list_gets_shorter', () => {
    expect(after([100, 99])?.missed).toBe(0)
    expect(after([100, 99], range(160, 99))?.missed).toBe(60)
    // 폴링이 새 한 쪽을 가져왔다. 새로 온 것은 없다.
    expect(after([100, 99], range(160, 99), range(160, 111))?.missed).toBe(60)
    // 버퍼의 끝에서 밀려난 것도 이미 셌다.
    expect(after([100, 99], range(600, 101), range(900, 401))?.missed).toBe(800)
    expect(after([], range(3, 1), range(5, 1))?.missed).toBe(5)
  })

  it('keeps_the_rows_it_was_paused_on', () => {
    expect(ids(after([100, 99], range(160, 99))?.rows ?? [])).toEqual([100, 99])
    const pause = pauseAt('v', range(3, 1))
    expect(countMissed(pause, 'v', range(3, 1))).toBe(pause)
  })

  it('ends_with_another_list_or_another_ledger', () => {
    const pause = pauseAt('v', range(100, 99))
    expect(countMissed(pause, 'w', range(101, 99))).toBeNull()
    expect(countMissed(pause, 'v', range(7, 1))).toBeNull()
    expect(countMissed(pause, 'v', [])).toBeNull()
    // 이미 센 것보다 뒤로 가도 바뀐 원장이다.
    expect(after([100], range(160, 100), range(120, 100))).toBeNull()
  })
})

describe('subjectLink', () => {
  it.each([
    ['order', { order_id: 17 }, '/orders?order=17', '주문 17'],
    ['fill of an order', { fill_id: 31, order_id: 17 }, '/orders?order=17', '주문 17'],
    ['intent', { intent_id: INTENT_ID }, `/orders/${INTENT_ID}`, `의도 ${INTENT_ID}`],
    ['run', { run_id: RUN_ID }, `/decisions/${RUN_ID}`, `실행 ${RUN_ID}`],
    // `order.created`는 둘을 함께 싣는다.
    ['order before intent', { intent_id: INTENT_ID, order_id: 17 }, '/orders?order=17', '주문 17'],
    ['intent before run', { run_id: RUN_ID, intent_id: INTENT_ID }, `/orders/${INTENT_ID}`, `의도 ${INTENT_ID}`],
    ['id is escaped', { intent_id: 'a/b?c' }, '/orders/a%2Fb%3Fc', '의도 a/b?c'],
  ])('%s', (_, payload, to, text) => {
    expect(subjectLink({ payload })).toEqual({ to, text })
  })

  it.each([
    ['no ids', { diff_id: 9 }],
    ['id of another shape', { order_id: '17' }],
    ['null ids', { order_id: null, intent_id: null, run_id: null }],
  ])('%s has no link', (_, payload) => {
    expect(subjectLink({ payload })).toBeNull()
  })
})

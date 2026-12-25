import { hashKey } from '@tanstack/react-query'
import { expect, it } from 'vitest'
import { type PollClass, pollClassOf, Q_PATHS, q, qk } from '../api/keys.ts'
import { CANDLE_LIMIT, PAGE_LIMIT } from '../config.ts'
import { SESSION } from './fixtures/meta.ts'
import { makeTestQueryClient } from './render.tsx'
import { apiError, stubApi } from './stubApi.ts'

interface OpenApi {
  paths: Record<string, Record<string, unknown>>
}
const [openapi] = Object.values(
  import.meta.glob<OpenApi>('../../openapi.json', { eager: true, import: 'default' }),
)

/** 조회 옵션이 없는 GET. 앞의 둘은 탐침, 나머지는 스트림·명령 추적·내려받기가 직접 부른다. */
const EXCLUDED = ['/healthz', '/readyz', '/api/stream', '/api/commands/{id}', '/api/artifacts/{id}/download']

const RANGE = { from: '2026-12-01', to: '2026-12-23' }
const LIMIT = String(PAGE_LIMIT)

/** 모든 조회 옵션 한 번씩: [옵션, 경로 틀, 나가야 할 질의, 폴링 등급]. */
const OPTIONS: [{ queryKey: readonly unknown[] }, string, Record<string, string>, PollClass][] = [
  [q.auth.session(), '/api/auth/session', {}, 'static'],
  [q.meta(), '/api/meta', {}, 'static'],
  [q.overview(), '/api/overview', {}, 'fast'],
  [q.equity(), '/api/equity', {}, 'normal'],
  [q.equity(RANGE), '/api/equity', RANGE, 'normal'],
  [q.performance(RANGE), '/api/performance/daily', RANGE, 'slow'],
  [q.positions.list(true), '/api/positions', { include_closed: 'true' }, 'fast'],
  [q.positions.detail('005930'), '/api/positions/{symbol}', {}, 'fast'],
  [q.intents.list({ symbol: '005930' }, null), '/api/intents', { symbol: '005930', limit: LIMIT }, 'normal'],
  [q.intents.detail('int:1'), '/api/intents/{intent_id}', {}, 'normal'],
  [q.orders.list({ live: true }, 'c1'), '/api/orders', { live: 'true', limit: LIMIT, cursor: 'c1' }, 'normal'],
  [q.orders.detail(17), '/api/orders/{order_id}', {}, 'normal'],
  [q.fills.list({ order_id: 17 }, null), '/api/fills', { order_id: '17', limit: LIMIT }, 'normal'],
  [q.runs.list({ kind: 'cycle' }, null), '/api/runs', { kind: 'cycle', limit: LIMIT }, 'normal'],
  [q.runs.detail('run:1'), '/api/runs/{run_id}', {}, 'normal'],
  [q.runs.snapshot('run:1'), '/api/runs/{run_id}/snapshot', {}, 'static'],
  [q.llm.call(3), '/api/llm-calls/{id}', {}, 'static'],
  [q.llm.usage(), '/api/llm/usage', {}, 'slow'],
  [q.llm.usage(RANGE), '/api/llm/usage', RANGE, 'slow'],
  [q.approvals.list('pending', null), '/api/approvals', { status: 'pending', limit: LIMIT }, 'fast'],
  [q.approvals.detail('apr:1'), '/api/approvals/{approval_id}', {}, 'normal'],
  [q.market.session(), '/api/market/session', {}, 'fast'],
  [q.market.calendar(2026), '/api/market/calendar', { year: '2026' }, 'slow'],
  [q.market.watchlist(), '/api/market/watchlist', {}, 'normal'],
  [q.market.quotes(['005930', '000660']), '/api/market/quotes', { symbols: '000660,005930' }, 'fast'],
  [q.market.quotes([]), '/api/market/quotes', {}, 'fast'],
  [q.market.instrument('005930'), '/api/market/instruments/{symbol}', {}, 'normal'],
  [
    q.market.candles('005930', '1m'),
    '/api/market/candles/{symbol}',
    { interval: '1m', limit: String(CANDLE_LIMIT) },
    'fast',
  ],
  [q.market.markers('005930'), '/api/market/markers/{symbol}', {}, 'normal'],
  [q.control.state(), '/api/control/state', {}, 'fast'],
  [q.risk.status(), '/api/risk/status', {}, 'fast'],
  [q.risk.blocks(), '/api/risk/blocks', {}, 'normal'],
  [q.risk.blocks('005930'), '/api/risk/blocks', { symbol: '005930' }, 'normal'],
  [q.settings.runtime(), '/api/settings/runtime', {}, 'slow'],
  [q.events.list({ severity: 'warning' }, null), '/api/events', { severity: 'warning', limit: LIMIT }, 'normal'],
  [q.audit.list({ actor: 'operator' }, null), '/api/audit', { actor: 'operator', limit: LIMIT }, 'normal'],
  [q.commands.list({ source: 'cli' }, null), '/api/commands', { source: 'cli', limit: LIMIT }, 'normal'],
  [q.notifications.list({ kind: 'x' }, null), '/api/notifications', { kind: 'x', limit: LIMIT }, 'normal'],
  [q.reports.list(), '/api/reports', {}, 'slow'],
  [q.reports.detail('2026-12-23'), '/api/reports/{trade_date}', {}, 'slow'],
  [q.artifacts.list({ trade_date: '2026-12-23' }), '/api/artifacts', { trade_date: '2026-12-23' }, 'slow'],
  [q.system.status(), '/api/system/status', {}, 'fast'],
  [q.system.jobs(), '/api/system/jobs', {}, 'normal'],
  [q.system.jobRuns({ job_id: 'close' }), '/api/system/job-runs', { job_id: 'close' }, 'normal'],
  [q.system.reconcileRuns({}, 'c2'), '/api/system/reconcile/runs', { limit: LIMIT, cursor: 'c2' }, 'normal'],
  [
    q.system.reconcileDiffs({ open_only: true }, null),
    '/api/system/reconcile/diffs',
    { open_only: 'true', limit: LIMIT },
    'normal',
  ],
  [
    q.system.brokerCalls({ errors_only: true }, null),
    '/api/system/broker-calls',
    { errors_only: 'true', limit: LIMIT },
    'normal',
  ],
  [q.system.config(), '/api/system/config', {}, 'slow'],
  [q.system.wireAssumptions(), '/api/system/wire-assumptions', {}, 'slow'],
  [q.system.conformance(), '/api/system/conformance', {}, 'slow'],
  [q.system.feeSchedule(), '/api/system/fee-schedule', {}, 'slow'],
  [q.system.backups(), '/api/system/backups', {}, 'slow'],
]

it('every_get_path_has_option', async () => {
  const declared = Object.entries(openapi?.paths ?? {})
    .filter(([path, ops]) => 'get' in ops && !EXCLUDED.includes(path))
    .map(([path]) => path)
  expect(declared.length).toBeGreaterThan(40)
  expect([...Q_PATHS].sort()).toEqual(declared.sort())

  // 선언만 맞는 것이 아니라 실제로 그 경로를 그 질의로 부르는지 확인한다.
  const client = makeTestQueryClient()
  for (const [option, path, query] of OPTIONS) {
    const stub = stubApi({ [`GET ${path}`]: SESSION })
    await client.fetchQuery(option as Parameters<typeof client.fetchQuery>[0])
    expect(stub.callsTo(`GET ${path}`), path).toHaveLength(1)
    expect(Object.fromEntries(stub.calls[0]?.query ?? []), path).toEqual(query)
    client.clear()
  }
  expect([...new Set(OPTIONS.map(([, path]) => path))].sort()).toEqual([...Q_PATHS].sort())
})

it('poll_class_table', () => {
  for (const [option, path, , expected] of OPTIONS) expect(pollClassOf(option.queryKey), path).toBe(expected)
  expect(pollClassOf(['처음 보는 키'])).toBe('normal')
  expect(pollClassOf([])).toBe('normal')
})

it('filter_compaction_same_key', async () => {
  const empty = { symbol: '', states: [], side: undefined, trade_date: null }
  expect(qk.orders.list(empty, null)).toEqual(qk.orders.list({}, null))
  expect(hashKey(qk.orders.list({ symbol: '005930', side: 'BUY' }, null))).toBe(
    hashKey(qk.orders.list({ side: 'BUY', symbol: '005930' }, null)),
  )
  // false는 비어 있는 값이 아니다(운영자 확인이 필요 없는 것만 보기).
  expect(qk.orders.list({ needs_operator: false }, null)).not.toEqual(qk.orders.list({}, null))
  const stub = stubApi({ 'GET /api/orders': { items: [], next_cursor: null } })
  await makeTestQueryClient().fetchQuery(q.orders.list(empty, null))
  expect(stub.calls[0]?.query.toString()).toBe(`limit=${LIMIT}`)
})

it('quotes_key_sorted', () => {
  expect(qk.market.quotes(['005930', '000660'])).toEqual(['market', 'quotes', '000660,005930'])
  expect(qk.market.quotes(['000660', '005930', '000660'])).toEqual(qk.market.quotes(['005930', '000660']))
})

it('session_option_treats_401_as_signed_out', async () => {
  const client = makeTestQueryClient()
  stubApi({ 'GET /api/auth/session': apiError(401, 'unauthenticated') })
  expect(await client.fetchQuery(q.auth.session())).toBeNull()
  // 다른 실패는 "로그인하지 않음"이 아니다.
  stubApi({ 'GET /api/auth/session': apiError(503, 'ledger_unavailable') })
  await expect(client.fetchQuery({ ...q.auth.session(), staleTime: 0 })).rejects.toMatchObject({
    code: 'ledger_unavailable',
  })
})

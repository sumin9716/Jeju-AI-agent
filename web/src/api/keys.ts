/**
 * 조회 키(`qk`)와 조회 옵션(`q`). 화면은 `useQuery(q.orders.list(filter, cursor))`처럼만 쓴다.
 * 무효화에는 키의 접두사를 쓰므로(토픽 → 접두사 표는 `sse/`에 있다) 첫 두 칸의 모양을 바꾸면 안 된다.
 */
import { queryOptions } from '@tanstack/react-query'
import { CANDLE_LIMIT, PAGE_LIMIT } from '../config.ts'
import type { paths, Schemas } from '../lib/schema.ts'
import type { IsoDate } from '../lib/time.ts'
import { api, setCsrfToken, unwrap } from './client.ts'
import { isApiError } from './errors.ts'

export type PollClass = 'fast' | 'normal' | 'slow' | 'static'

export type QueryOf<P extends keyof paths> = NonNullable<
  paths[P] extends { get: { parameters: { query?: infer Q } } } ? Q : never
>
/** 목록의 필터. 쪽을 가르는 둘은 `lib/pager.ts`와 `PAGE_LIMIT`이 정한다. */
export type ListFilter<P extends keyof paths> = Omit<QueryOf<P>, 'cursor' | 'limit'>

export interface DateRange {
  from: IsoDate
  to: IsoDate
}
export type ApprovalStatusFilter = Schemas['ApprovalStatusQuery']
type Cursor = string | null

/** 비어 있는 필터 항목을 뺀다. `{}`와 `{ symbol: '' }`가 다른 캐시 항목이 되지 않게 한다. */
function compact<T extends object>(filter: T): Partial<T> {
  const kept = Object.entries(filter).filter(
    ([, v]) => v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && v.length === 0),
  )
  return Object.fromEntries(kept) as Partial<T>
}

function page<T extends object>(filter: T, cursor: Cursor): Partial<T> & { limit: number; cursor?: string } {
  return { ...compact(filter), limit: PAGE_LIMIT, ...(cursor === null ? {} : { cursor }) }
}

/** 순서만 다른 종목 묶음이 같은 조회를 나눠 쓰게 정렬해 잇는다. */
function joinSymbols(symbols: readonly string[]): string {
  return [...new Set(symbols)].sort().join(',')
}

export const qk = {
  auth: { session: ['auth', 'session'] as const },
  meta: ['meta'] as const,
  overview: ['overview'] as const,
  equity: (range?: DateRange) => ['equity', range ?? null] as const,
  performance: (range: DateRange) => ['performance', range] as const,
  positions: {
    list: (includeClosed: boolean) => ['positions', 'list', includeClosed] as const,
    detail: (symbol: string) => ['positions', 'detail', symbol] as const,
  },
  intents: {
    list: (f: ListFilter<'/api/intents'>, c: Cursor) => ['intents', 'list', compact(f), c] as const,
    detail: (id: string) => ['intents', 'detail', id] as const,
  },
  orders: {
    list: (f: ListFilter<'/api/orders'>, c: Cursor) => ['orders', 'list', compact(f), c] as const,
    detail: (id: number) => ['orders', 'detail', id] as const,
  },
  fills: {
    list: (f: ListFilter<'/api/fills'>, c: Cursor) => ['fills', 'list', compact(f), c] as const,
  },
  runs: {
    list: (f: ListFilter<'/api/runs'>, c: Cursor) => ['runs', 'list', compact(f), c] as const,
    detail: (id: string) => ['runs', 'detail', id] as const,
    snapshot: (id: string) => ['runs', 'snapshot', id] as const,
  },
  llm: {
    call: (id: number) => ['llm', 'call', id] as const,
    usage: (range?: DateRange) => ['llm', 'usage', range ?? null] as const,
  },
  approvals: {
    list: (status: ApprovalStatusFilter, c: Cursor) => ['approvals', 'list', status, c] as const,
    detail: (id: string) => ['approvals', 'detail', id] as const,
  },
  market: {
    session: ['market', 'session'] as const,
    calendar: (year: number) => ['market', 'calendar', year] as const,
    watchlist: ['market', 'watchlist'] as const,
    quotes: (symbols: readonly string[]) => ['market', 'quotes', joinSymbols(symbols)] as const,
    instrument: (symbol: string) => ['market', 'instrument', symbol] as const,
    candles: (symbol: string, interval: Schemas['BarInterval']) => ['market', 'candles', symbol, interval] as const,
    markers: (symbol: string) => ['market', 'markers', symbol] as const,
  },
  control: { state: ['control', 'state'] as const },
  risk: {
    status: ['risk', 'status'] as const,
    blocks: (symbol?: string) => ['risk', 'blocks', symbol ?? null] as const,
  },
  settings: { runtime: ['settings', 'runtime'] as const },
  events: {
    list: (f: ListFilter<'/api/events'>, c: Cursor) => ['events', 'list', compact(f), c] as const,
  },
  audit: {
    list: (f: ListFilter<'/api/audit'>, c: Cursor) => ['audit', 'list', compact(f), c] as const,
  },
  commands: {
    list: (f: ListFilter<'/api/commands'>, c: Cursor) => ['commands', 'list', compact(f), c] as const,
  },
  notifications: {
    list: (f: ListFilter<'/api/notifications'>, c: Cursor) => ['notifications', 'list', compact(f), c] as const,
  },
  reports: {
    list: ['reports', 'list'] as const,
    detail: (date: IsoDate) => ['reports', 'detail', date] as const,
  },
  artifacts: {
    list: (f: ListFilter<'/api/artifacts'>) => ['artifacts', 'list', compact(f)] as const,
  },
  system: {
    status: ['system', 'status'] as const,
    jobs: ['system', 'jobs'] as const,
    jobRuns: (f: ListFilter<'/api/system/job-runs'>) => ['system', 'job-runs', compact(f)] as const,
    reconcileRuns: (f: ListFilter<'/api/system/reconcile/runs'>, c: Cursor) =>
      ['system', 'reconcile-runs', compact(f), c] as const,
    reconcileDiffs: (f: ListFilter<'/api/system/reconcile/diffs'>, c: Cursor) =>
      ['system', 'reconcile-diffs', compact(f), c] as const,
    brokerCalls: (f: ListFilter<'/api/system/broker-calls'>, c: Cursor) =>
      ['system', 'broker-calls', compact(f), c] as const,
    config: ['system', 'config'] as const,
    wireAssumptions: ['system', 'wire-assumptions'] as const,
    conformance: ['system', 'conformance'] as const,
    feeSchedule: ['system', 'fee-schedule'] as const,
    backups: ['system', 'backups'] as const,
  },
}

/** 세션 조회만은 401이 오류가 아니라 "로그인하지 않음"이라는 답이다. */
async function readSession(signal: AbortSignal): Promise<Schemas['SessionOut'] | null> {
  try {
    const session = await unwrap(api.GET('/api/auth/session', { signal }))
    setCsrfToken(session.csrf_token)
    return session
  } catch (e) {
    if (!isApiError(e) || e.status !== 401) throw e
    setCsrfToken(null)
    return null
  }
}

export const q = {
  auth: {
    session: () =>
      queryOptions({
        queryKey: qk.auth.session,
        queryFn: ({ signal }) => readSession(signal),
        staleTime: Infinity,
        retry: false,
        refetchInterval: false,
        refetchOnWindowFocus: false,
      }),
  },
  /** 빌드와 모드는 서버가 다시 떠야 바뀌고, 그때는 스트림의 `hello`가 잠금을 건다. */
  meta: () =>
    queryOptions({
      queryKey: qk.meta,
      queryFn: ({ signal }) => unwrap(api.GET('/api/meta', { signal })),
      staleTime: Infinity,
    }),
  overview: () =>
    queryOptions({
      queryKey: qk.overview,
      queryFn: ({ signal }) => unwrap(api.GET('/api/overview', { signal })),
    }),
  /** 인자가 없으면 서버 기본(현재 거래일)이다. */
  equity: (range?: DateRange) =>
    queryOptions({
      queryKey: qk.equity(range),
      queryFn: ({ signal }) => unwrap(api.GET('/api/equity', { params: { query: range }, signal })),
    }),
  performance: (range: DateRange) =>
    queryOptions({
      queryKey: qk.performance(range),
      queryFn: ({ signal }) => unwrap(api.GET('/api/performance/daily', { params: { query: range }, signal })),
    }),
  positions: {
    list: (includeClosed: boolean) =>
      queryOptions({
        queryKey: qk.positions.list(includeClosed),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/positions', { params: { query: { include_closed: includeClosed } }, signal })),
      }),
    detail: (symbol: string) =>
      queryOptions({
        queryKey: qk.positions.detail(symbol),
        queryFn: ({ signal }) => unwrap(api.GET('/api/positions/{symbol}', { params: { path: { symbol } }, signal })),
      }),
  },
  intents: {
    list: (filter: ListFilter<'/api/intents'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.intents.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/intents', { params: { query: page(filter, cursor) }, signal })),
      }),
    detail: (id: string) =>
      queryOptions({
        queryKey: qk.intents.detail(id),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/intents/{intent_id}', { params: { path: { intent_id: id } }, signal })),
      }),
  },
  orders: {
    list: (filter: ListFilter<'/api/orders'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.orders.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/orders', { params: { query: page(filter, cursor) }, signal })),
      }),
    detail: (id: number) =>
      queryOptions({
        queryKey: qk.orders.detail(id),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/orders/{order_id}', { params: { path: { order_id: id } }, signal })),
      }),
  },
  fills: {
    list: (filter: ListFilter<'/api/fills'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.fills.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/fills', { params: { query: page(filter, cursor) }, signal })),
      }),
  },
  runs: {
    list: (filter: ListFilter<'/api/runs'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.runs.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/runs', { params: { query: page(filter, cursor) }, signal })),
      }),
    detail: (id: string) =>
      queryOptions({
        queryKey: qk.runs.detail(id),
        queryFn: ({ signal }) => unwrap(api.GET('/api/runs/{run_id}', { params: { path: { run_id: id } }, signal })),
      }),
    snapshot: (id: string) =>
      queryOptions({
        queryKey: qk.runs.snapshot(id),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/runs/{run_id}/snapshot', { params: { path: { run_id: id } }, signal })),
      }),
  },
  llm: {
    call: (id: number) =>
      queryOptions({
        queryKey: qk.llm.call(id),
        queryFn: ({ signal }) => unwrap(api.GET('/api/llm-calls/{id}', { params: { path: { id } }, signal })),
      }),
    usage: (range?: DateRange) =>
      queryOptions({
        queryKey: qk.llm.usage(range),
        queryFn: ({ signal }) => unwrap(api.GET('/api/llm/usage', { params: { query: range }, signal })),
      }),
  },
  approvals: {
    list: (status: ApprovalStatusFilter, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.approvals.list(status, cursor),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/approvals', { params: { query: page({ status }, cursor) }, signal })),
      }),
    detail: (id: string) =>
      queryOptions({
        queryKey: qk.approvals.detail(id),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/approvals/{approval_id}', { params: { path: { approval_id: id } }, signal })),
      }),
  },
  market: {
    session: () =>
      queryOptions({
        queryKey: qk.market.session,
        queryFn: ({ signal }) => unwrap(api.GET('/api/market/session', { signal })),
      }),
    calendar: (year: number) =>
      queryOptions({
        queryKey: qk.market.calendar(year),
        queryFn: ({ signal }) => unwrap(api.GET('/api/market/calendar', { params: { query: { year } }, signal })),
      }),
    watchlist: () =>
      queryOptions({
        queryKey: qk.market.watchlist,
        queryFn: ({ signal }) => unwrap(api.GET('/api/market/watchlist', { signal })),
      }),
    /** 빈 목록이면 질의 없이 보낸다. 서버는 그것을 "저장된 전부"로 읽는다. */
    quotes: (symbols: readonly string[]) =>
      queryOptions({
        queryKey: qk.market.quotes(symbols),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/market/quotes', { params: { query: compact({ symbols: joinSymbols(symbols) }) }, signal })),
      }),
    instrument: (symbol: string) =>
      queryOptions({
        queryKey: qk.market.instrument(symbol),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/market/instruments/{symbol}', { params: { path: { symbol } }, signal })),
      }),
    candles: (symbol: string, interval: Schemas['BarInterval']) =>
      queryOptions({
        queryKey: qk.market.candles(symbol, interval),
        queryFn: ({ signal }) =>
          unwrap(
            api.GET('/api/market/candles/{symbol}', {
              params: { path: { symbol }, query: { interval, limit: CANDLE_LIMIT } },
              signal,
            }),
          ),
      }),
    markers: (symbol: string) =>
      queryOptions({
        queryKey: qk.market.markers(symbol),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/market/markers/{symbol}', { params: { path: { symbol } }, signal })),
      }),
  },
  control: {
    state: () =>
      queryOptions({
        queryKey: qk.control.state,
        queryFn: ({ signal }) => unwrap(api.GET('/api/control/state', { signal })),
      }),
  },
  risk: {
    status: () =>
      queryOptions({
        queryKey: qk.risk.status,
        queryFn: ({ signal }) => unwrap(api.GET('/api/risk/status', { signal })),
      }),
    blocks: (symbol?: string) =>
      queryOptions({
        queryKey: qk.risk.blocks(symbol),
        queryFn: ({ signal }) => unwrap(api.GET('/api/risk/blocks', { params: { query: compact({ symbol }) }, signal })),
      }),
  },
  settings: {
    runtime: () =>
      queryOptions({
        queryKey: qk.settings.runtime,
        queryFn: ({ signal }) => unwrap(api.GET('/api/settings/runtime', { signal })),
      }),
  },
  /** 최신 먼저, 과거로 넘기는 방식. 앞으로 따라가는 일은 스트림이 한다. */
  events: {
    list: (filter: ListFilter<'/api/events'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.events.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/events', { params: { query: page(filter, cursor) }, signal })),
      }),
  },
  audit: {
    list: (filter: ListFilter<'/api/audit'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.audit.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/audit', { params: { query: page(filter, cursor) }, signal })),
      }),
  },
  commands: {
    list: (filter: ListFilter<'/api/commands'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.commands.list(filter, cursor),
        queryFn: ({ signal }) => unwrap(api.GET('/api/commands', { params: { query: page(filter, cursor) }, signal })),
      }),
  },
  notifications: {
    list: (filter: ListFilter<'/api/notifications'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.notifications.list(filter, cursor),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/notifications', { params: { query: page(filter, cursor) }, signal })),
      }),
  },
  reports: {
    list: () =>
      queryOptions({
        queryKey: qk.reports.list,
        queryFn: ({ signal }) => unwrap(api.GET('/api/reports', { signal })),
      }),
    detail: (date: IsoDate) =>
      queryOptions({
        queryKey: qk.reports.detail(date),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/reports/{trade_date}', { params: { path: { trade_date: date } }, signal })),
      }),
  },
  artifacts: {
    list: (filter: ListFilter<'/api/artifacts'>) =>
      queryOptions({
        queryKey: qk.artifacts.list(filter),
        queryFn: ({ signal }) => unwrap(api.GET('/api/artifacts', { params: { query: compact(filter) }, signal })),
      }),
  },
  system: {
    status: () =>
      queryOptions({
        queryKey: qk.system.status,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/status', { signal })),
      }),
    jobs: () =>
      queryOptions({
        queryKey: qk.system.jobs,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/jobs', { signal })),
      }),
    jobRuns: (filter: ListFilter<'/api/system/job-runs'>) =>
      queryOptions({
        queryKey: qk.system.jobRuns(filter),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/system/job-runs', { params: { query: compact(filter) }, signal })),
      }),
    reconcileRuns: (filter: ListFilter<'/api/system/reconcile/runs'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.system.reconcileRuns(filter, cursor),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/system/reconcile/runs', { params: { query: page(filter, cursor) }, signal })),
      }),
    reconcileDiffs: (filter: ListFilter<'/api/system/reconcile/diffs'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.system.reconcileDiffs(filter, cursor),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/system/reconcile/diffs', { params: { query: page(filter, cursor) }, signal })),
      }),
    brokerCalls: (filter: ListFilter<'/api/system/broker-calls'>, cursor: Cursor) =>
      queryOptions({
        queryKey: qk.system.brokerCalls(filter, cursor),
        queryFn: ({ signal }) =>
          unwrap(api.GET('/api/system/broker-calls', { params: { query: page(filter, cursor) }, signal })),
      }),
    config: () =>
      queryOptions({
        queryKey: qk.system.config,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/config', { signal })),
      }),
    wireAssumptions: () =>
      queryOptions({
        queryKey: qk.system.wireAssumptions,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/wire-assumptions', { signal })),
      }),
    conformance: () =>
      queryOptions({
        queryKey: qk.system.conformance,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/conformance', { signal })),
      }),
    feeSchedule: () =>
      queryOptions({
        queryKey: qk.system.feeSchedule,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/fee-schedule', { signal })),
      }),
    backups: () =>
      queryOptions({
        queryKey: qk.system.backups,
        queryFn: ({ signal }) => unwrap(api.GET('/api/system/backups', { signal })),
      }),
  },
}

/** 키의 첫 칸, 또는 `첫 칸/둘째 칸` → 폴링 등급. 둘째 것이 우선한다. 없으면 normal이다. */
const POLL_CLASS: ReadonlyMap<string, PollClass> = new Map([
  ['auth', 'static'],
  ['meta', 'static'],
  ['overview', 'fast'],
  ['equity', 'normal'],
  ['performance', 'slow'],
  ['positions', 'fast'],
  ['intents', 'normal'],
  ['orders', 'normal'],
  ['fills', 'normal'],
  ['runs', 'normal'],
  ['runs/snapshot', 'static'],
  ['llm/call', 'static'],
  ['llm/usage', 'slow'],
  ['approvals/list', 'fast'],
  ['approvals/detail', 'normal'],
  ['market/session', 'fast'],
  ['market/calendar', 'slow'],
  ['market/watchlist', 'normal'],
  ['market/quotes', 'fast'],
  ['market/instrument', 'normal'],
  ['market/candles', 'fast'],
  ['market/markers', 'normal'],
  ['control', 'fast'],
  ['risk/status', 'fast'],
  ['risk/blocks', 'normal'],
  ['settings', 'slow'],
  ['events', 'normal'],
  ['audit', 'normal'],
  ['commands', 'normal'],
  ['notifications', 'normal'],
  ['reports', 'slow'],
  ['artifacts', 'slow'],
  ['system/status', 'fast'],
  ['system/jobs', 'normal'],
  ['system/job-runs', 'normal'],
  ['system/reconcile-runs', 'normal'],
  ['system/reconcile-diffs', 'normal'],
  ['system/broker-calls', 'normal'],
  ['system/config', 'slow'],
  ['system/wire-assumptions', 'slow'],
  ['system/conformance', 'slow'],
  ['system/fee-schedule', 'slow'],
  ['system/backups', 'slow'],
])

export function pollClassOf(key: readonly unknown[]): PollClass {
  const [head, second] = key
  return POLL_CLASS.get(`${String(head)}/${String(second)}`) ?? POLL_CLASS.get(String(head)) ?? 'normal'
}

/** `q`가 다루는 GET 경로 전부. 계약에 경로가 늘면 `every_get_path_has_option`이 여기서 멈춘다. */
export const Q_PATHS: readonly (keyof paths)[] = [
  '/api/approvals',
  '/api/approvals/{approval_id}',
  '/api/artifacts',
  '/api/audit',
  '/api/auth/session',
  '/api/commands',
  '/api/control/state',
  '/api/equity',
  '/api/events',
  '/api/fills',
  '/api/intents',
  '/api/intents/{intent_id}',
  '/api/llm-calls/{id}',
  '/api/llm/usage',
  '/api/market/calendar',
  '/api/market/candles/{symbol}',
  '/api/market/instruments/{symbol}',
  '/api/market/markers/{symbol}',
  '/api/market/quotes',
  '/api/market/session',
  '/api/market/watchlist',
  '/api/meta',
  '/api/notifications',
  '/api/orders',
  '/api/orders/{order_id}',
  '/api/overview',
  '/api/performance/daily',
  '/api/positions',
  '/api/positions/{symbol}',
  '/api/reports',
  '/api/reports/{trade_date}',
  '/api/risk/blocks',
  '/api/risk/status',
  '/api/runs',
  '/api/runs/{run_id}',
  '/api/runs/{run_id}/snapshot',
  '/api/settings/runtime',
  '/api/system/backups',
  '/api/system/broker-calls',
  '/api/system/config',
  '/api/system/conformance',
  '/api/system/fee-schedule',
  '/api/system/job-runs',
  '/api/system/jobs',
  '/api/system/reconcile/diffs',
  '/api/system/reconcile/runs',
  '/api/system/status',
  '/api/system/wire-assumptions',
]

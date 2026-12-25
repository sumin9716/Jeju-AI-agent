/** 이 화면의 시험 표본. 블록의 종류, 키, 순서는 모두 `notify_reporting.md` 5.4.2절을 따른다. 종목은 가짜다. */
import type { Schemas } from '../../lib/schema.ts'

type Artifact = Schemas['ArtifactOut']
type Block = Schemas['ReportBlockOut']

export const DATE = '2026-12-23'

const summary = {
  trade_date: DATE,
  start_equity_krw: 10_000_000,
  end_equity_krw: 10_018_400,
  return_pct: '0.1840',
  realized_pnl_krw: 21_300,
  unrealized_pnl_krw: -2_900,
  fees_krw: 1_240,
  taxes_krw: 2_160,
  turnover_krw: 4_310_000,
  max_drawdown_pct: '0.4200',
  n_entries: 3,
  n_exits: 4,
  n_round_trips: 4,
  n_wins: 3,
  n_losses: 1,
  n_cycles: 39,
  n_llm_calls: 41,
  llm_cost_usd_micros: 1_284_300,
} satisfies Schemas['DailySummaryOut']

/** 그날의 시작 자산과 손익으로 나머지 숫자를 맞춘 목록의 한 줄. */
function brief(
  trade_date: string,
  start_equity_krw: number,
  realized_pnl_krw: number,
  over: Partial<Schemas['DailySummaryOut']> = {},
): Schemas['ReportBriefOut'] {
  const end_equity_krw = start_equity_krw + realized_pnl_krw
  const return_pct = ((realized_pnl_krw / start_equity_krw) * 100).toFixed(4)
  const day = { trade_date, start_equity_krw, end_equity_krw, return_pct, realized_pnl_krw }
  return { trade_date, summary: { ...summary, ...day, ...over } }
}

const NO_TRADES = { n_entries: 0, n_exits: 0, n_round_trips: 0, n_wins: 0, n_losses: 0, fees_krw: 0, taxes_krw: 0 }

/** 최신이 앞이다. 12월 18일은 집계가 없는 날이다. */
export const REPORTS = {
  items: [
    { trade_date: DATE, summary },
    brief('2026-12-22', 10_031_100, -31_100, { n_wins: 1, n_losses: 3 }),
    brief('2026-12-21', 10_031_100, 0, NO_TRADES),
    { trade_date: '2026-12-18', summary: null },
    brief('2026-12-17', 9_979_300, 51_800),
    brief('2026-12-16', 9_970_600, 8_700),
  ],
  next_cursor: null,
} satisfies Schemas['ReportList']

const HASH = '4f1d8a2c9b7e3f60518293a4b5c6d7e8f9012a3b4c5d6e7f8091a2b3c4d5e6f7'

export function artifact(over: Partial<Artifact> = {}): Artifact {
  return {
    id: 61,
    kind: 'daily_report_md',
    rel_path: `exports/sim-live/reports/${DATE}/report.md`,
    trade_date: DATE,
    size_bytes: 18_432,
    sha256: HASH,
    created_at: '2026-12-23T06:45:10.000000Z',
    created_by: 'scheduler',
    deleted_at: null,
    downloadable: true,
    meta: {},
    ...over,
  }
}

export const ARTIFACTS = {
  items: [
    artifact(),
    artifact({ id: 62, kind: 'export_md', rel_path: `exports/sim-live/reports/${DATE}/rationale.md`, size_bytes: 9_310 }),
    artifact({ id: 63, kind: 'export_csv', rel_path: `exports/sim-live/reports/${DATE}/orders.csv`, size_bytes: 2_048 }),
    artifact({
      id: 64,
      kind: 'export_csv',
      rel_path: 'exports/sim-live/reports/2026-12-17_2026-12-23/summaries.csv',
      trade_date: null,
      size_bytes: 640,
    }),
    artifact({
      id: 65,
      kind: 'export_csv',
      rel_path: 'exports/sim-live/reports/2026-12-16/fills.csv',
      trade_date: '2026-12-16',
      downloadable: false,
      deleted_at: '2026-12-22T21:00:00.000000Z',
    }),
  ],
  next_cursor: null,
} satisfies Schemas['ArtifactList']

/** 5분마다 한 점. 장중의 자산 곡선을 닮은 결정된 값이다. */
const EQUITY_CURVE = Array.from({ length: 40 }, (_, i) => {
  const minute = i * 10
  const hour = String(Math.floor(minute / 60)).padStart(2, '0')
  const equity = 10_000_000 + Math.round(9_200 * Math.sin(i / 7) + i * 460)
  const exposure = i < 3 ? 0 : 1_980_000 + (i % 5) * 21_000
  return {
    point_at: `2026-12-23T${hour}:${String(minute % 60).padStart(2, '0')}:00.000000Z`,
    equity_krw: equity,
    cash_krw: equity - exposure,
    exposure_krw: exposure,
  }
})

export const BLOCKS: readonly Block[] = [
  {
    kind: 'summary',
    title_ko: '요약',
    data: {
      start_equity_krw: 10_000_000,
      end_equity_krw: 10_018_400,
      return_pct: '0.1840',
      realized_pnl_krw: 21_300,
      unrealized_pnl_krw: -2_900,
      fees_krw: 1_240,
      taxes_krw: 2_160,
      turnover_krw: 4_310_000,
      n_entries: 3,
      n_exits: 4,
      n_round_trips: 4,
      n_wins: 3,
      n_losses: 1,
      win_rate_pct: '75.0000',
      max_drawdown_pct: '0.4200',
      n_cycles: 39,
      n_llm_calls: 41,
      llm_cost_usd_micros: 1_284_300,
      equity_curve: EQUITY_CURVE,
    },
  },
  {
    kind: 'trades',
    title_ko: '거래',
    data: {
      n_orders: 3,
      n_filled_orders: 2,
      n_fills: 3,
      orders: [
        {
          order_id: 17,
          created_at: '2026-12-23T00:10:12.600000Z',
          symbol: '005930',
          name: '가나전자',
          side: 'BUY',
          purpose: 'ENTRY',
          order_type: 'LIMIT',
          qty: 10,
          limit_price: 71_300,
          filled_qty: 10,
          avg_fill_price: '71200.0000',
          state: 'FILLED',
          state_reason: null,
          fee_krw: 106,
          tax_krw: 0,
        },
        {
          order_id: 18,
          created_at: '2026-12-23T01:42:03.000000Z',
          symbol: '990201',
          name: '마바중공업',
          side: 'SELL',
          purpose: 'EXIT_PROTECTIVE',
          order_type: 'LIMIT',
          qty: 6,
          limit_price: 131_900,
          filled_qty: 6,
          avg_fill_price: '132050.0000',
          state: 'FILLED',
          state_reason: null,
          fee_krw: 118,
          tax_krw: 1_188,
        },
        {
          order_id: 19,
          created_at: '2026-12-23T02:20:41.000000Z',
          symbol: '990104',
          name: '다라화학',
          side: 'BUY',
          purpose: 'ENTRY',
          order_type: 'LIMIT',
          qty: 4,
          limit_price: 48_300,
          filled_qty: 0,
          avg_fill_price: null,
          state: 'CANCELED',
          state_reason: 'cancel_confirmed',
          fee_krw: 0,
          tax_krw: 0,
        },
      ],
      round_trips: [
        { symbol: '990201', name: '마바중공업', position_id: 'pos:990201:1', exit_qty: 6, realized_pnl_krw: 12_200, closed: true },
        { symbol: '990203', name: '자차금융', position_id: 'pos:990203:1', exit_qty: 25, realized_pnl_krw: -11_250, closed: true },
      ],
      open_positions: [],
    },
  },
  {
    kind: 'decisions',
    title_ko: '판단',
    data: {
      n_runs: 39,
      n_acted: 5,
      n_no_action: 28,
      n_llm_hold: 1,
      n_skipped: 5,
      n_stale: 0,
      n_error: 0,
      n_fallback: 1,
      items: [
        {
          decided_at: '2026-12-23T00:10:12.260000Z',
          slot: 'C01',
          symbol: '005930',
          name: '가나전자',
          action: 'ENTER',
          result: 'ACCEPTED',
          conviction: 'high',
          reject_reason: null,
          intent_id: 'int:run:2026-12-23:cycle:0910:E:C01',
          text_ko: '20일 고점을 평소의 2.4배 거래량으로 돌파했다. 호가 잔량도 매수 쪽이 두꺼워 추세가 이어질 가능성이 높다고 본다.',
        },
        {
          decided_at: '2026-12-23T00:10:12.260000Z',
          slot: 'C04',
          symbol: '990104',
          name: '다라화학',
          action: 'ENTER',
          result: 'REJECTED',
          conviction: 'medium',
          reject_reason: 'V7 over_cycle_limit',
          intent_id: null,
          text_ko: '눌림 뒤 거래량이 다시 붙고 있어 분할 진입 후보로 본다.',
        },
      ],
      selection_value: [
        {
          horizon: '15m',
          n_selected: 3,
          mean_selected_net_pct: '0.4422',
          n_baseline: 36,
          mean_baseline_pct: '0.1130',
          value_pct: '0.3292',
          note_ko: '표본 부족',
        },
      ],
      skips: [{ skip_reason: 'no_material_change', n_runs: 5 }],
    },
  },
  {
    kind: 'risk',
    title_ko: '리스크',
    data: {
      n_intents: 7,
      n_gate_approved: 5,
      n_gate_reduced: 1,
      n_gate_rejected: 1,
      n_presubmit_rejected: 0,
      n_approvals_requested: 2,
      n_approvals_approved: 1,
      n_approvals_denied: 0,
      n_approvals_expired: 1,
      n_protective_exits: 1,
      rejections: [{ stage: 'GATE', reason_code: 'S04', n_verdicts: 1 }],
      state_changes: [
        {
          changed_at: '2026-12-23T00:01:00.000000Z',
          from_state: 'PAUSED',
          to_state: 'RUNNING',
          reasons_ko: 'market_not_open',
          actor: 'system',
        },
      ],
      blocks: [],
    },
  },
  {
    kind: 'costs',
    title_ko: '비용',
    data: {
      fees_krw: 1_240,
      taxes_krw: 2_160,
      cost_of_turnover_pct: '0.0789',
      llm_cost_usd_micros: 1_284_300,
      n_llm_calls: 41,
      fee_check: [
        {
          instrument_class: 'STOCK',
          side: 'BUY',
          n_orders: 1,
          amount_krw: 712_000,
          fee_krw: 106,
          effective_rate: '0.000149',
          schedule_rate: '0.000150',
          schedule_source: 'seed',
          matches: true,
          proposed_rate: null,
        },
      ],
      tax_check: [
        {
          market: 'KOSPI',
          instrument_class: 'STOCK',
          n_orders: 1,
          amount_krw: 792_300,
          tax_krw: 1_188,
          effective_rate: '0.001499',
          schedule_rate: '0.001500',
          matches: true,
        },
      ],
      llm_usage: [
        {
          provider: 'anthropic',
          model: 'claude-opus-5-5',
          n_calls: 41,
          n_failed: 1,
          input_tokens: 53_200,
          output_tokens: 84_100,
          cost_usd_micros: 1_284_300,
        },
      ],
    },
  },
  {
    kind: 'incidents',
    title_ko: '사건',
    data: {
      n_warnings: 1,
      n_errors: 0,
      n_unknown_orders: 0,
      n_reconciles: 42,
      n_cycles_reconciled: 38,
      n_reconcile_healed: 1,
      n_reconcile_blocking: 0,
      n_reconcile_failed: 0,
      n_blocking_diffs: 0,
      n_job_errors: 0,
      n_notifications_dropped: 0,
      events: [
        {
          event_at: '2026-12-23T02:21:03.000000Z',
          severity: 'warning',
          type: 'approval.expired',
          symbol: '990104',
          summary_ko: '다라화학 매수 승인이 시한 안에 오지 않아 만료되었습니다.',
        },
      ],
      jobs: [],
      diffs: [
        {
          created_at: '2026-12-23T01:43:10.000000Z',
          code: 'FILL_GAP',
          severity: 'info',
          symbol: '990201',
          action: 'healed',
          resolved_at: '2026-12-23T01:43:10.000000Z',
        },
      ],
      adjustments: [
        {
          created_at: '2026-12-23T01:43:10.000000Z',
          kind: 'cash',
          symbol: null,
          delta_qty: 0,
          delta_krw: -1_188,
          reason: 'reconcile',
        },
      ],
      notes: ['대사 없이 돈 사이클 1건'],
    },
  },
  {
    kind: 'notes',
    title_ko: '메모',
    data: {
      notes: ['프로필 sim-live · 거래일 2026-12-23 · 생성 2026-12-23 15:45:10', '15m: 표본 부족(3건)'],
    },
  },
]

export const REPORT = {
  trade_date: DATE,
  generated_at: '2026-12-23T06:45:10.000000Z',
  summary,
  blocks: [...BLOCKS],
  artifacts: ARTIFACTS.items.slice(0, 3),
} satisfies Schemas['DailyReportOut']

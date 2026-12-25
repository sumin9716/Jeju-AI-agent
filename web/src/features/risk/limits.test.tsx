import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/schema.ts'
import { aRiskStatus } from '../../test/fixtures/entities.ts'
import { renderWithProviders } from '../../test/render.tsx'
import { apiError, stubApi } from '../../test/stubApi.ts'
import { aLimit } from './fixtures.ts'
import { LimitsCard, RiskTiles, TodayCard } from './LimitsCard.tsx'

const STATUS = 'GET /api/risk/status'

async function renderLimits(over: Partial<Schemas['RiskStatusOut']>) {
  stubApi({ [STATUS]: aRiskStatus(over) })
  const view = renderWithProviders(
    <>
      <LimitsCard />
      <RiskTiles />
      <TodayCard />
    </>,
  )
  await screen.findByRole('heading', { name: '오늘 집계' })
  return view
}

/** 타일 하나의 글자. */
const tile = (label: string) => screen.getByText(label, { selector: 'div' }).closest('.card')!.textContent

describe('리스크 한도', () => {
  it('limit_meters_and_breached', async () => {
    await renderLimits({
      limits: [
        aLimit(),
        aLimit({ key: 'drawdown', label_ko: '낙폭', used: '2.6000', limit: '3.0' }),
        aLimit({ key: 'entries', label_ko: '진입 수', unit: '회', used: '3', limit: '3', breached: true }),
        aLimit({ key: 'positions', label_ko: '보유 종목 수', unit: '개', used: '2', limit: null, breached: null }),
        aLimit({ key: 'gross_exposure', label_ko: '총 노출', used: null, breached: null }),
      ],
    })
    const text = (key: string) => screen.getByTestId(`limit-${key}`).textContent
    expect(text('daily_loss')).toBe('일일 손실사용 0.4000 / 한도 2.0%')
    expect(text('drawdown')).toBe('낙폭한도 근접사용 2.6000 / 한도 3.0%')
    expect(text('entries')).toBe('진입 수한도 도달사용 3 / 한도 3회')
    expect(text('positions')).toBe('보유 종목 수사용 2개 / 한도 없음')
    expect(text('gross_exposure')).toBe('총 노출사용 — / 한도 2.0%')
    // 사용량이나 한도를 모르면 빈 막대를 그려 0%처럼 보이지 않는다.
    expect(within(screen.getByTestId('limit-gross_exposure')).queryByRole('meter')).toBeNull()
    expect(within(screen.getByTestId('limit-entries')).getByRole('meter')).toHaveAttribute('aria-valuenow', '3')
  })

  it('server_verdict_beats_the_bar', async () => {
    // 한도 설정을 방금 풀었어도 이미 걸린 정지는 그대로다. 비율로 다시 판단하지 않는다.
    await renderLimits({ limits: [aLimit({ used: '0.1000', breached: true })] })
    expect(screen.getByTestId('limit-daily_loss')).toHaveTextContent('한도 도달')
  })

  const canary = () => screen.getByRole('heading', { name: '카나리 단계(소량 주문)' }).parentElement!
  const CANARY = {
    v: 1,
    active: true,
    mode: 'auto',
    env: 'mock',
    promoted_at: null,
    position_id: null,
    reconcile_id: null,
    intent_ids: [],
  }

  it('canary_shapes', async () => {
    const shapes: [Schemas['JsonPlain'], string][] = [
      [null, '기록이 없습니다'],
      [CANARY, '상태켜짐 — 위의 한도보다 적게 주문합니다방식auto'],
      [
        { ...CANARY, active: false, promoted_at: '2026-12-23T01:02:03Z', position_id: 'pos:005930:1', reconcile_id: 9 },
        '상태꺼짐방식auto해제 시각2026-12-23 10:02:03확인한 포지션pos:005930:1확인한 대사9',
      ],
      // 모르는 칸과 뜻이 달라진 칸은 감추지 않는다.
      [{ v: 2, active: 'soon', budget: null }, '상태soonbudget—'],
      [[1, 'two'], '[ 1, "two" ]'],
      ['ok', '"ok"'],
    ]
    for (const [value, text] of shapes) {
      const { unmount } = await renderLimits({ canary: value })
      expect(canary().textContent?.replace(/\s+/g, ' ')).toBe(`카나리 단계(소량 주문)${text}`)
      unmount()
    }
  })

  it('nested_canary_value_stays_readable', async () => {
    await renderLimits({ canary: { ...CANARY, intent_ids: ['int:a', 'int:b'], report: { checks: 3 } } })
    expect(canary()).toHaveTextContent('"int:b"')
    expect(canary()).toHaveTextContent('"checks": 3')
    expect(canary()).not.toHaveTextContent('[object Object]')
  })
})

describe('계좌 숫자', () => {
  it('tiles_show_account_figures', async () => {
    await renderLimits({ day_pnl_krw: -152_000, day_pnl_pct: '-1.5200' })
    expect(tile('자산')).toBe('자산10,003,000원오늘 시작 10,000,000원')
    expect(tile('당일 손익')).toBe('당일 손익▼−152,000원▼−1.52%')
    expect(tile('낙폭')).toBe('낙폭0.47%고점 대비')
    expect(tile('고점')).toBe('고점10,050,000원자산이 가장 컸을 때')
    expect(tile('노출')).toBe('노출715,000원자산의 7.15%')
    // 하락은 파랑이다(한국식).
    expect(screen.getByText('−152,000원').closest('.dir-down')).not.toBeNull()
  })

  it('no_equity_record_yet', async () => {
    await renderLimits({
      equity_krw: null,
      day_start_equity_krw: null,
      peak_equity_krw: null,
      day_pnl_krw: null,
      day_pnl_pct: null,
      drawdown_pct: null,
      exposure_krw: null,
      exposure_pct: null,
    })
    expect(tile('자산')).toBe('자산—평가 기록이 없습니다')
    expect(tile('당일 손익')).toBe('당일 손익——')
    expect(tile('노출')).toBe('노출—평가 기록이 없습니다')
  })
})

describe('오늘 집계', () => {
  const counts = {
    runs_today: 7,
    entries_today: 2,
    entry_orders_today: 3,
    fills_today: 4,
    open_positions: 2,
    open_intents: 1,
    live_orders: 0,
    needs_operator_orders: 0,
    pending_approvals: 1,
    active_blocks: 5,
    blocking_diffs: 0,
  }
  const cell = (label: string) => screen.getByText(label, { selector: 'dt' }).parentElement!

  it('counts_and_links', async () => {
    await renderLimits({ counts })
    const shown = screen.getAllByRole('term').flatMap((dt) => {
      const count = dt.nextElementSibling
      return dt.closest('.card')?.textContent?.startsWith('오늘 집계') ? [[dt.textContent, count?.textContent]] : []
    })
    expect(shown).toEqual([
      ['판단 실행', '7'],
      ['진입', '2'],
      ['진입 주문', '3'],
      ['체결', '4'],
      ['보유 종목', '2'],
      ['열린 의도', '1'],
      ['미체결 주문', '0'],
      ['승인 대기', '1'],
      ['종목 차단', '5'],
      ['조치할 주문', '0'],
      ['차단성 대사 차이', '0'],
    ])
    expect(screen.getByRole('link', { name: '열린 의도 1건 보기' })).toHaveAttribute('href', '/orders?tab=intents')
    // 0건이면 갈 곳이 없다.
    expect(within(cell('미체결 주문')).queryByRole('link')).toBeNull()
  })

  it('things_for_a_person_stand_out', async () => {
    const { unmount } = await renderLimits({ counts })
    expect(cell('조치할 주문')).not.toHaveClass('tone-critical')
    unmount()
    await renderLimits({ counts: { ...counts, needs_operator_orders: 2, blocking_diffs: 1 } })
    expect(cell('조치할 주문')).toHaveClass('tone-critical')
    expect(cell('차단성 대사 차이')).toHaveClass('tone-critical')
    expect(screen.getByRole('link', { name: '차단성 대사 차이 1건 보기' })).toHaveAttribute('href', '/system?tab=reconcile')
  })
})

it('one_error_for_one_query', async () => {
  // 세 카드가 같은 조회를 쓴다. 같은 오류를 세 번 말하지 않는다.
  const stub = stubApi({ [STATUS]: apiError(503, 'ledger_unavailable') })
  renderWithProviders(
    <>
      <LimitsCard />
      <RiskTiles />
      <TodayCard />
    </>,
  )
  await waitFor(() => expect(screen.getAllByTestId('query-error')).toHaveLength(1))
  expect(stub.callsTo(STATUS)).toHaveLength(1)
  expect(screen.queryByRole('heading', { name: '오늘 집계' })).toBeNull()
})

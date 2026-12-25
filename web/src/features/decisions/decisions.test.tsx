import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Link, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { qk } from '../../api/keys.ts'
import { PRESENT_INPUT_CHARS } from '../../config.ts'
import {
  DATA_QUALITY_LABEL,
  DECISION_STATUS_LABEL,
  INTENT_RESULT_LABEL,
  ITEM_RESULT_LABEL,
  modeOf,
  RUN_OUTCOME_LABEL,
  RUN_STATUS_LABEL,
} from '../../lib/labels.ts'
import { runtime } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { aCommandOut, aTickTrader } from '../../test/fixtures/entities.ts'
import { META, SESSION } from '../../test/fixtures/meta.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { type ApiStub, apiError, type StubCall, type StubReply, stubApi } from '../../test/stubApi.ts'
import {
  fallbackRun,
  INTENTS,
  ITEMS,
  LLM_CALL_FULL,
  LLM_CALLS,
  outcomes,
  RUN_ID,
  sampleDecision,
  sampleDetail,
  sampleRun,
  skippedRun,
  SNAPSHOT,
  undecidedDetail,
} from './fixtures.ts'
import { DecisionsPage } from './index.tsx'
import { intentReason, rejectLabel } from './terms.ts'

type Item = Schemas['DecisionItemOut']
type Call = Schemas['LlmCallBriefOut']

const LIST = 'GET /api/runs'
const DETAIL = 'GET /api/runs/{run_id}'
const SNAP = 'GET /api/runs/{run_id}/snapshot'
const CALL = 'GET /api/llm-calls/{call_id}'
const RUN_NOW = 'POST /api/agent/run-now'

const HERE = `/decisions/${RUN_ID}`
const PRESENT = `${HERE}?view=present`
const NOW = '2026-12-23T01:24:05Z'

const pageOf = (items: Schemas['RunOut'][], next_cursor: string | null = null): Schemas['RunPage'] => ({
  items,
  next_cursor,
})

function Where() {
  const { pathname, search } = useLocation()
  return <output aria-label="주소">{pathname + search}</output>
}

const url = () => screen.getByLabelText('주소').textContent

/** 화면을 그 주소로 연다. 다른 화면으로 나간 것은 주소로 확인한다. */
function open(
  entry: string,
  routes: Record<string, StubReply> = {},
  { tick = {}, meta }: { tick?: Partial<Schemas['TickFrame']>; meta?: Partial<Schemas['MetaOut']> } = {},
) {
  const api = stubApi({
    [LIST]: pageOf([sampleRun()]),
    [DETAIL]: sampleDetail(),
    [SNAP]: SNAPSHOT,
    [CALL]: LLM_CALL_FULL,
    ...routes,
  })
  const view = renderWithProviders(
    <>
      <Routes>
        <Route path="/decisions/:runId?" element={<DecisionsPage />} />
        <Route path="*" element={<p>다른 화면</p>} />
      </Routes>
      <Link to={HERE}>이 실행</Link>
      <Link to="/decisions/run:other">다른 실행</Link>
      <Where />
    </>,
    { route: entry, meta },
  )
  setServerNow(NOW, tick)
  return { ...view, api }
}

/** 제목으로 찾은 카드나 칸. */
const region = (name: string) => screen.findByRole('region', { name })

/** 표의 본문을 행마다 칸의 글자로. */
async function rowsOf(caption: string) {
  const table = await screen.findByRole('table', { name: caption })
  return within(table)
    .getAllByRole('row')
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent))
}

/** 이름과 값의 목록을 객체로. */
const factsOf = (box: HTMLElement) =>
  Object.fromEntries([...box.querySelectorAll('dt')].map((dt) => [dt.textContent, dt.nextElementSibling?.textContent]))

/** 마지막 목록 조회의 질의. 이름순으로 늘어놓는다(같은 이름이 거듭 오면 받은 순서). */
function lastQuery(api: ApiStub): string {
  const query = new URLSearchParams(api.callsTo(LIST).at(-1)?.query)
  query.sort()
  return query.toString()
}

const methods = (api: ApiStub) => [...new Set(api.calls.map((c) => c.method))]

/** `지금 판단 실행`을 누른 직후의 실행. 아직 입력도 판단도 없다. */
const RUNNING = skippedRun({
  run_id: RUN_ID,
  kind: 'manual',
  status: 'RUNNING',
  outcome: null,
  skip_reason: null,
  finished_at: null,
  timings: {},
})
/** 도중에 끊긴 실행. `snapshot_id`는 끝맺을 때 채워지므로 입력을 남기고도 비어 있다. */
const ABANDONED = {
  status: 'ABANDONED',
  outcome: null,
  snapshot_id: null,
  errors: ['process_restart'],
} satisfies Partial<Schemas['RunOut']>

describe('실행 목록', () => {
  it('runs_show_every_column', async () => {
    open('/decisions', { [LIST]: pageOf([sampleRun({ n_intents: 3 }), skippedRun()]) })
    expect(await rowsOf('판단 실행 목록')).toEqual([
      [
        '09:10:002026-12-23',
        '정기',
        '0910',
        '완료',
        '주문 의도 생성',
        'claude-opus-5-5',
        '위험 선호',
        sampleRun().summary_ko,
        '6 (진입 2)',
        '3',
      ],
      // 건너뛴 실행의 결과 칸은 "건너뜀" 대신 이유를 말한다.
      ['09:00:002026-12-23', '정기', '0900', '건너뜀', '시세 오래됨', '—', '—', '—', '0 (진입 0)', '0'],
    ])
  })

  it('troubled_runs_stand_out', async () => {
    type Case = [status: Schemas['RunStatus'], tone: string, outcome: Schemas['RunOutcome'], tone: string]
    const cases: Case[] = [
      ['RUNNING', 'tone-info', 'ACTED', 'tone-info'],
      ['WAITING_APPROVAL', 'tone-warning', 'SKIPPED', 'tone-neutral'],
      ['DONE', 'tone-neutral', 'LLM_HOLD', 'tone-neutral'],
      ['FAILED', 'tone-serious', 'ERROR', 'tone-serious'],
      ['SKIPPED', 'tone-neutral', 'NO_ACTION', 'tone-neutral'],
      ['ABANDONED', 'tone-warning', 'STALE', 'tone-warning'],
    ]
    open('/decisions', {
      [LIST]: pageOf(cases.map(([status, , outcome], i) => sampleRun({ run_id: `run:${i}`, status, outcome }))),
    })
    const [, ...rows] = within(await screen.findByRole('table', { name: '판단 실행 목록' })).getAllByRole('row')
    for (const [i, [status, statusTone, outcome, outcomeTone]] of cases.entries()) {
      const row = within(rows[i] as HTMLElement)
      expect(row.getByText(RUN_STATUS_LABEL[status])).toHaveClass(statusTone)
      expect(row.getByText(RUN_OUTCOME_LABEL[outcome])).toHaveClass(outcomeTone)
    }
  })

  it('runs_fallback_chip', async () => {
    const cases: [run: Schemas['RunOut'], label: string][] = [
      [fallbackRun(), '시간 초과'],
      [fallbackRun({ fallback_reason: null }), '보류 대체'],
    ]
    for (const [run, label] of cases) {
      const { unmount } = open('/decisions', { [LIST]: pageOf([sampleRun(), run]) })
      const [normal, fallback] = (await rowsOf('판단 실행 목록')).map((row) => row[4])
      expect(normal).toBe('주문 의도 생성')
      expect(fallback).toBe(`모델 보류${label}`)
      expect(screen.getByText(label)).toHaveClass('tone-warning')
      unmount()
    }
    // 시한이 지나 버린 판단은 결과와 대체 사유의 이름이 같다. 두 번 말하지 않는다.
    open('/decisions', { [LIST]: pageOf([fallbackRun({ outcome: 'STALE', fallback_reason: 'STALE_DISCARDED' })]) })
    expect((await rowsOf('판단 실행 목록'))[0]?.[4]).toBe('시한 초과 폐기')
  })

  it('row_opens_detail', async () => {
    const { user } = open('/decisions')
    await user.click(await screen.findByRole('link', { name: /^09:10:00/ }))
    expect(await screen.findByTestId('detail-run')).toBeInTheDocument()
    expect(url()).toBe(HERE)
  })

  it('filters_live_in_url_and_query', async () => {
    const { user, api } = open('/decisions?status=ABANDONED')
    await screen.findByRole('table')
    expect(lastQuery(api)).toBe('limit=50&statuses=ABANDONED')

    await user.selectOptions(screen.getByLabelText('종류'), 'manual')
    await user.click(screen.getByRole('button', { name: '실패' }))
    fireEvent.change(screen.getByLabelText('거래일'), { target: { value: '2026-12-22' } })
    await waitFor(() =>
      expect(lastQuery(api)).toBe('kind=manual&limit=50&statuses=FAILED&statuses=ABANDONED&trade_date=2026-12-22'),
    )
    expect(new URLSearchParams(url()?.split('?')[1]).get('date')).toBe('2026-12-22')

    await user.click(screen.getByRole('button', { name: '필터 초기화' }))
    await waitFor(() => expect(lastQuery(api)).toBe('limit=50'))
    expect(url()).toBe('/decisions')
    expect(screen.getByLabelText('거래일')).toHaveValue('')
    expect(screen.queryByRole('button', { name: '필터 초기화' })).toBeNull()
  })

  it('typed_date_is_kept_until_it_is_whole', async () => {
    const { api } = open('/decisions')
    await screen.findByRole('table')
    const field = screen.getByLabelText('거래일')
    // 브라우저는 연도의 첫 글자를 치자마자 온전한 날짜라고 알린다.
    for (const typing of ['0002-12-23', '0020-12-23', '0202-12-23']) {
      fireEvent.change(field, { target: { value: typing } })
      expect(field).toHaveValue(typing)
    }
    expect(url()).toBe('/decisions')
    fireEvent.change(field, { target: { value: '2026-12-23' } })
    await waitFor(() => expect(url()).toBe('/decisions?date=2026-12-23'))
    expect(field).toHaveValue('2026-12-23')
    expect(api.callsTo(LIST).map((c) => c.query.get('trade_date'))).toEqual([null, '2026-12-23'])

    // 지우면 조건도 사라진다.
    fireEvent.change(field, { target: { value: '' } })
    await waitFor(() => expect(url()).toBe('/decisions'))
  })

  it('unknown_filter_values_are_dropped', async () => {
    // 달력에 없는 날도 그대로 보내면 서버의 422로 목록이 통째로 사라진다.
    for (const date of ['어제', '2026-13-45', '2026-02-30', '2026-00-10', '0002-12-23']) {
      const { user, api, unmount } = open(`/decisions?date=${date}&kind=weird&status=NOPE,DONE`)
      await screen.findByRole('table')
      expect(lastQuery(api), date).toBe('limit=50&statuses=DONE')
      expect(screen.getByLabelText('거래일')).toHaveValue('')
      await user.click(screen.getByRole('button', { name: '필터 초기화' }))
      expect(url()).toBe('/decisions')
      unmount()
    }
    const leap = open('/decisions?date=2028-02-29')
    await screen.findByRole('table')
    expect(lastQuery(leap.api)).toBe('limit=50&trade_date=2028-02-29')
  })

  it('pager_moves_by_cursor_and_filter_resets_it', async () => {
    let release = () => {}
    const second = new Promise<unknown>((resolve) => {
      release = () => resolve(pageOf([skippedRun()]))
    })
    const { user, api } = open('/decisions', {
      [LIST]: ({ query }: StubCall) => (query.has('cursor') ? second : pageOf([sampleRun()], 'c2')),
    })
    await user.click(await screen.findByTestId('pager-next'))
    expect(lastQuery(api)).toBe('cursor=c2&limit=50')
    // 다음 쪽을 기다리는 동안 앞의 행이 흐리게 남는다.
    expect(screen.getByRole('table').closest('[aria-busy]')).toHaveAttribute('aria-busy', 'true')
    release()
    expect(await screen.findByRole('link', { name: /^09:00:00/ })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^09:10:00/ })).toBeNull()
    expect(screen.getByTestId('pager-next')).toBeDisabled()

    await user.click(screen.getByRole('button', { name: '완료' }))
    expect(await screen.findByRole('link', { name: /^09:10:00/ })).toBeInTheDocument()
    expect(lastQuery(api)).toBe('limit=50&statuses=DONE')
  })

  // 커서가 가리키던 행이 마지막 쪽을 꽉 채웠으면 다음 쪽이 비어 온다. 기록이 없는 것이 아니다.
  it('an_empty_later_page_keeps_the_way_back', async () => {
    const { user } = open('/decisions', {
      [LIST]: ({ query }: StubCall) => (query.has('cursor') ? pageOf([]) : pageOf([sampleRun()], 'c2')),
    })
    await user.click(await screen.findByTestId('pager-next'))
    await waitFor(() => expect(screen.queryByRole('link', { name: /^09:10:00/ })).toBeNull())
    expect(screen.queryByText('아직 판단을 실행하지 않았습니다')).toBeNull()
    await user.click(screen.getByTestId('pager-prev'))
    expect(await screen.findByRole('link', { name: /^09:10:00/ })).toBeInTheDocument()
  })

  it('empty_list_says_why', async () => {
    const cases = [
      ['/decisions', '아직 판단을 실행하지 않았습니다'],
      ['/decisions?status=FAILED', '조건에 맞는 실행이 없습니다'],
    ] as const
    for (const [entry, title] of cases) {
      const { unmount } = open(entry, { [LIST]: pageOf([]) })
      expect(await screen.findByTestId('query-empty')).toHaveTextContent(title)
      unmount()
    }
  })

  it('failed_list_offers_retry', async () => {
    const { user, api } = open('/decisions', { [LIST]: apiError(400, 'bad_request') })
    const panel = await screen.findByTestId('query-error')
    api.set(LIST, pageOf([sampleRun()]))
    await user.click(within(panel).getByRole('button', { name: '다시 시도' }))
    expect(await screen.findByRole('table', { name: '판단 실행 목록' })).toBeInTheDocument()
  })
})

describe('지금 판단 실행', () => {
  it('run_now_posts_and_navigates', async () => {
    const { user, api } = open('/decisions', {
      [RUN_NOW]: aCommandOut({ type: 'agent.run_now', result: { run_id: RUN_ID } }),
    })
    await screen.findByRole('table')
    // 화면을 여는 것만으로는 명령이 나가지 않는다.
    expect(methods(api)).toEqual(['GET'])
    await user.click(screen.getByTestId('btn-run-now'))
    expect(await screen.findByTestId('detail-run')).toBeInTheDocument()
    expect(url()).toBe(HERE)
    const [call, ...again] = api.callsTo(RUN_NOW)
    expect(again).toEqual([])
    expect(call?.headers.get('X-CSRF-Token')).toBe(SESSION.csrf_token)
    expect(call?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/)
    expect(call?.body).toEqual({ expect: { profile: META.profile } })
  })

  it('run_now_that_fails_stays_on_the_list', async () => {
    const refusals = [
      aCommandOut({ type: 'agent.run_now', status: 'rejected', error_code: 'precondition_failed', result: null }),
      apiError(503, 'trader_unavailable'),
    ]
    for (const refusal of refusals) {
      const { user, api, unmount } = open('/decisions', { [RUN_NOW]: refusal })
      await user.click(screen.getByTestId('btn-run-now'))
      await waitFor(() => expect(screen.getByTestId('btn-run-now')).toBeEnabled())
      expect(api.callsTo(RUN_NOW)).toHaveLength(1)
      expect(url()).toBe('/decisions')
      unmount()
    }
  })

  it('run_now_blocked_when_trader_down', async () => {
    const { user, api } = open('/decisions', {}, { tick: { trader: aTickTrader({ status: 'down' }) } })
    await screen.findByRole('table')
    const button = screen.getByTestId('btn-run-now')
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription('트레이더 응답 없음')
    await user.click(button)
    expect(methods(api)).toEqual(['GET'])

    setServerNow('2026-12-23T01:24:07Z', { trader: aTickTrader() })
    expect(button).toBeEnabled()
  })
})

describe('실행 상세', () => {
  it('detail_sections_render', async () => {
    open(HERE, {
      [DETAIL]: sampleDetail({
        run: sampleRun({ errors: ['make_intents:timeout'] }),
        decision: sampleDecision({ no_entry_reason_ko: '남은 진입 자리가 하나뿐이다.' }),
      }),
    })
    const summary = await region('실행 요약')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('2026-12-23 (수) 09:10 판단 실행')
    expect(screen.getByRole('link', { name: '목록으로' })).toHaveAttribute('href', '/decisions')
    expect(screen.getByRole('link', { name: '발표용 보기' })).toHaveAttribute('href', PRESENT)

    expect(factsOf(summary)).toEqual({
      상태: '완료',
      결과: '주문 의도 생성',
      '종류 · 슬롯': '정기 · 0910',
      시작: '2026-12-23 09:10:00',
      종료: '2026-12-23 09:10:13',
      // 받은 순서(이름순)가 아니라 도는 순서다.
      '단계별 소요': '입력 준비 420ms모델 판단 11.8초전체 13.3초',
    })
    expect(summary.querySelector('.banner')).toHaveTextContent('실행 오류 1건make_intents:timeout')

    const decision = await region('판단 요약')
    expect(decision).toHaveTextContent('손절을 올려 이익을 지킨다.')
    expect(factsOf(decision)).toEqual({
      상태: '모델 판단',
      모델: 'claude-opus-5-5',
      '시장 관점': '위험 선호',
      '데이터 품질': '정상',
      '유효 시한': '2026-12-23 09:14:00',
      '미진입 사유': '남은 진입 자리가 하나뿐이다.',
    })

    const none = ['—', '—', '—', '—', '—']
    expect(await rowsOf('판단 항목과 검증 결과')).toEqual([
      ['', '진입 후보', '가나전자005930', '진입', '채택', '높음', '1/2', '2.00%', '4.50%', '3.20%', '돌파거래량호가', '보기'],
      [
        '',
        '진입 후보',
        '다라화학990104',
        '진입',
        '기각사이클당 진입 수 초과 V7 over_cycle_limit',
        '보통',
        '1/4',
        '1.80%',
        '3.60%',
        '2.40%',
        '눌림거래량',
        '—',
      ],
      ['', '보유 종목', '마바중공업990201', '보류', '채택', ...none, '추세', '—'],
      ['', '보유 종목', '사아바이오990202', '손절 조임', '조정 채택', ...none.with(2, '1.50%현재가 아래'), '목표 근접모멘텀', '—'],
      ['', '보유 종목', '자차금융990203', '청산', '채택', ...none, '손절 근접시장 국면', '보기'],
      ['', '보유 종목', '카타소재990204', '보류', '암묵 보류', ...none, '—', '—'],
    ])
    expect(await rowsOf('이 판단에서 나온 주문 의도')).toEqual([
      ['가나전자005930', '매수', '진입', '완료', '주문 사슬 종료', '전량 체결', '10주', '10주', '712,000원'],
      ['자차금융990203', '매도', '판단 청산', '리스크 거절', 'S04 매도 가능 수량', '—', '0주', '0주', '0원'],
    ])
    expect(await rowsOf('모델 호출 목록')).toEqual([
      ['1차 시도', '호출 한도', '—', '0', '0', '0 / 0', '$0.0000', '830ms', 'rate_limit_error'],
      ['2차 시도', '정상', 'claude-opus-5-5', '1.3k', '2.1k', '2.2k / 0', '$0.0614', '9.7초', '—'],
    ])
    expect(await region('입력 스냅샷')).toBeInTheDocument()
    // 승인을 기다리는 것이 없으면 안내도 없다.
    expect(screen.queryByRole('button', { name: '승인함 열기' })).toBeNull()
  })

  it('items_expand_text_and_outcomes', async () => {
    const [entered, rejected, held, ...rest] = ITEMS as [Item, Item, Item]
    const items = [
      // 서버는 구간을 이름순으로 준다.
      {
        ...entered,
        outcomes: outcomes(entered, { '15m': 71_700, '1d': 72_000, '3d': 70_500, '60m': 72_300, close: 71_100 }),
      },
      rejected,
      { ...held, outcomes: [] },
      ...rest,
    ]
    const { user } = open(HERE, { [DETAIL]: sampleDetail({ items }) })
    const toggle = await screen.findByRole('button', { name: '가나전자 근거' })
    const opened = () => document.getElementById(toggle.getAttribute('aria-controls') ?? '')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText(/평소의 2.4배 거래량/)).toBeNull()

    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    const box = opened() as HTMLElement
    expect(factsOf(box)).toMatchObject({
      근거: ITEMS[0]?.text_ko,
      '무효 조건': '돌파한 70,900원 아래로 다시 내려오면 무효다.',
      조건: '진입 방식 즉시 체결 · 최대 보유 3거래일 · 기준가 71,200원',
    })
    expect(factsOf(box)['비용 뺀 수익률']).toBe(
      '15분 뒤▲+0.44%60분 뒤▲+1.28%종가▼−0.40%1거래일 뒤▲+0.86%3거래일 뒤▼−1.24%',
    )
    await user.click(toggle)
    expect(opened()).toBeNull()

    // 결과 라벨이 아직 없으면 그 줄을 비워 두지 않고 뺀다. 행의 어디를 눌러도 열린다.
    await user.click(screen.getByText('990201').closest('tr')?.querySelector('td:nth-child(5)') as HTMLElement)
    expect(screen.getByText('추세가 살아 있고 손절까지 여유가 있어 그대로 둔다.')).toBeInTheDocument()
    expect(screen.queryByText('비용 뺀 수익률')).toBeNull()

    await user.click(screen.getByRole('button', { name: '근거 모두 펼치기' }))
    for (const { text_ko } of ITEMS) expect(screen.getByText(text_ko ?? '')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '근거 모두 접기' }))
    for (const { text_ko } of ITEMS) expect(screen.queryByText(text_ko ?? '')).toBeNull()
  })

  it('picking_text_in_a_row_does_not_toggle_it', async () => {
    open(HERE)
    // 사유를 복사하려고 끌어 고른 뒤 놓는 것도 클릭으로 온다.
    const reason = await screen.findByText('V7 over_cycle_limit')
    const toggle = screen.getByRole('button', { name: '다라화학 근거' })
    getSelection()?.selectAllChildren(reason)
    fireEvent.click(reason)
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    getSelection()?.removeAllRanges()
    fireEvent.click(reason)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
  })

  it('troubled_records_stand_out', async () => {
    const [entered] = ITEMS as [Item]
    const verdicts = { ACCEPTED: 'tone-good', CLAMPED: 'tone-info', REJECTED: 'tone-warning', IMPLICIT: 'tone-neutral' }
    const items = (Object.keys(verdicts) as Schemas['ItemResult'][]).map((result) => ({ ...entered, item_id: result, result }))
    const calls = (['OK', 'SCHEMA_FAILED', 'TIMEOUT'] as const).map((status, id) => ({ ...LLM_CALL_FULL, id, status }))
    for (const [data_quality, tone] of [
      ['ok', 'tone-neutral'],
      ['stale_or_missing', 'tone-warning'],
      ['inconsistent', 'tone-warning'],
    ] as const) {
      const decision = sampleDecision({ data_quality })
      const { unmount } = open(HERE, { [DETAIL]: sampleDetail({ decision, items, llm_calls: calls }) })
      expect(within(await region('판단 요약')).getByText(DATA_QUALITY_LABEL[data_quality])).toHaveClass(tone)
      const table = within(await screen.findByRole('table', { name: '판단 항목과 검증 결과' }))
      for (const { result } of items) expect(table.getByText(ITEM_RESULT_LABEL[result])).toHaveClass(verdicts[result])
      const list = within(await screen.findByRole('table', { name: '모델 호출 목록' }))
      for (const { status } of calls) {
        expect(list.getByText(DECISION_STATUS_LABEL[status])).toHaveClass(status === 'OK' ? 'tone-good' : 'tone-warning')
      }
      unmount()
    }
  })

  it('intent_results_say_good_or_bad', async () => {
    const tones = {
      FILLED: 'tone-good',
      PARTIALLY_FILLED: 'tone-info',
      UNFILLED: 'tone-neutral',
      BROKER_REJECTED: 'tone-serious',
      NOT_SENT: 'tone-warning',
    } satisfies Record<Schemas['IntentResult'], string>
    const results = Object.keys(tones) as Schemas['IntentResult'][]
    const intents = INTENTS.slice(0, 1).flatMap((intent) =>
      results.map((result) => ({ ...intent, intent_id: `int:${result}`, result, filled_qty: 4, filled_amount_krw: 284_800 })),
    )
    // 낸 수량과 체결된 수량이 다르다. 발표용 보기에는 체결된 수량만 있다.
    for (const [at, name, amounts] of [
      [HERE, '이 판단에서 나온 주문 의도', ['10주', '4주', '284,800원']],
      [PRESENT, '체결 결과', ['4주', '284,800원']],
    ] as const) {
      const { unmount } = open(at, { [DETAIL]: sampleDetail({ intents }) })
      const table = within(await screen.findByRole('table', { name }))
      for (const result of results) {
        const chip = table.getByText(INTENT_RESULT_LABEL[result])
        expect(chip).toHaveClass(tones[result])
        const cells = [...(chip.closest('tr')?.children ?? [])].map((td) => td.textContent)
        expect(cells.slice(-amounts.length)).toEqual(amounts)
      }
      unmount()
    }
  })

  it('items_and_intents_lead_to_other_screens', async () => {
    const { user } = open(HERE)
    const item = within(await screen.findByRole('table', { name: '판단 항목과 검증 결과' }))
    expect(item.getByRole('link', { name: /가나전자.*005930/ })).toHaveAttribute('href', '/market/005930')
    expect(item.getByRole('link', { name: '가나전자 의도 보기' })).toHaveAttribute('href', `/orders/${ITEMS[0]?.intent_id}`)
    const intents = within(await screen.findByRole('table', { name: '이 판단에서 나온 주문 의도' }))
    await user.click(intents.getByRole('link', { name: /자차금융/ }))
    expect(url()).toBe(`/orders/${INTENTS[1]?.intent_id}`)
  })

  it('llm_call_panel_lazy_query', async () => {
    const { user, api } = open(HERE)
    const table = await screen.findByRole('table', { name: '모델 호출 목록' })
    expect(api.callsTo(CALL)).toEqual([])

    await user.click(within(table).getByRole('link', { name: '2차 시도' }))
    const dialog = await screen.findByRole('dialog', { name: '모델 호출 — 2차 시도' })
    await within(dialog).findByRole('heading', { name: '모델의 응답' })
    expect(api.callsTo(CALL).map((c) => c.path)).toEqual(['/api/llm-calls/42'])
    expect(url()).toBe(`${HERE}?call=42`)
    expect([...dialog.querySelectorAll('pre')].map((pre) => pre.textContent)).toEqual([
      LLM_CALL_FULL.response_text,
      LLM_CALL_FULL.user_text,
      LLM_CALL_FULL.prompt_text,
    ])
    expect(factsOf(dialog)).toMatchObject({
      '프롬프트 버전': 'p1:2026-12-23',
      '스키마 버전': 'd1',
      '프롬프트 해시': '3d5f7a9c1e2b복사',
      '요청 해시': '9f2c4d7a1b3e복사',
    })

    await user.click(within(dialog).getByRole('button', { name: '창 닫기' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(url()).toBe(HERE)
  })

  it('call_opens_from_the_address_only_for_this_run', async () => {
    const failed = { ...LLM_CALL_FULL, ...LLM_CALLS[0], response_text: null }
    const { api, unmount } = open(`${HERE}?call=41`, { [CALL]: failed })
    const dialog = await screen.findByRole('dialog', { name: '모델 호출 — 1차 시도' })
    expect(await within(dialog).findByText('분당 요청 한도를 넘었습니다')).toBeInTheDocument()
    expect(dialog.querySelector('.banner')).toHaveTextContent('rate_limit_error')
    expect(api.callsTo(CALL).map((c) => c.path)).toEqual(['/api/llm-calls/41'])
    unmount()

    const other = open(`${HERE}?call=999`)
    await screen.findByRole('table', { name: '모델 호출 목록' })
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(other.api.callsTo(CALL)).toEqual([])
  })

  it('snapshot_lazy_and_text_only', async () => {
    const hostile = '<img src="x" onerror="alert(1)"> C01|가나전자|KOSPI'
    const { user, api } = open(HERE, { [SNAP]: { ...SNAPSHOT, rendered_text: hostile } })
    const card = await region('입력 스냅샷')
    expect(api.callsTo(SNAP)).toEqual([])

    await user.click(within(card).getByRole('button', { name: '펼치기' }))
    // 모델이 본 글은 무엇이 들어 있든 글자로만 보인다.
    expect(await within(card).findByText(hostile)).toBeInTheDocument()
    expect(card.querySelector('img')).toBeNull()
    expect(api.callsTo(SNAP)).toHaveLength(1)
    expect(factsOf(card)).toEqual({ '기준 시각': '2026-12-23 09:10:00', '추정 토큰': '1,284', '피처 버전': 'f1' })
    const json = card.querySelector('details')
    expect(json).not.toHaveAttribute('open')
    expect(json).toHaveTextContent('"entry_slots_left": 1')

    await user.click(within(card).getByRole('button', { name: '접기' }))
    expect(within(card).queryByText(hostile)).toBeNull()
  })

  it('approvals_pending_opens_tray', async () => {
    const run = sampleRun({ status: 'WAITING_APPROVAL', outcome: null, finished_at: null })
    const { user } = open(HERE, { [DETAIL]: sampleDetail({ run, approvals_pending: 1 }) })
    // 답하지 않으면 어떻게 되는지도 말한다. 기다리기만 하면 주문은 나가지 않는다.
    expect((await screen.findByText('승인을 기다리는 의도가 1건 있습니다')).closest('.banner')).toHaveTextContent(
      '시한 안에 승인하지 않으면 만료되고 주문은 나가지 않습니다.',
    )
    expect(runtime.get().approvalTrayOpen).toBe(false)
    await user.click(screen.getByRole('button', { name: '승인함 열기' }))
    expect(runtime.get().approvalTrayOpen).toBe(true)
  })

  it('undecided_run_says_why_instead_of_empty_tables', async () => {
    // 건너뛴 실행만 입력이 없다는 것을 묻지 않고도 안다.
    const cases: [run: Schemas['RunOut'], text: string, rest: string[]][] = [
      [skippedRun(), '판단하지 않고 넘어간 실행입니다사유: 시세 오래됨', []],
      [RUNNING, '판단하는 중입니다', ['입력 스냅샷']],
      [skippedRun({ status: 'FAILED', outcome: 'ERROR', skip_reason: null }), '판단에 이르지 못했습니다', ['입력 스냅샷']],
    ]
    for (const [run, text, rest] of cases) {
      const { api, unmount } = open(`/decisions/${run.run_id}`, { [DETAIL]: undecidedDetail(run) })
      expect(await region('판단 요약')).toHaveTextContent(text)
      const cards = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
      expect(cards).toEqual(['실행 요약', '판단 요약', ...rest])
      expect(api.calls).toHaveLength(1)
      unmount()
    }
  })

  it('an_interrupted_run_shows_what_it_left', async () => {
    // 모델을 부르다 끊겼다. 판단은 없지만 모델에 준 입력과 호출은 남아 있다.
    const run = skippedRun({ run_id: RUN_ID, skip_reason: null, ...ABANDONED })
    const { user } = open(HERE, {
      [DETAIL]: { ...undecidedDetail(run), llm_calls: [...LLM_CALLS], intents: INTENTS.slice(0, 1) },
    })
    expect(await region('실행 요약')).toHaveTextContent('실행 오류 1건process_restart')
    expect(await region('판단 요약')).toHaveTextContent('판단에 이르지 못했습니다')
    expect(await rowsOf('모델 호출 목록')).toHaveLength(2)
    expect(await rowsOf('이 판단에서 나온 주문 의도')).toHaveLength(1)
    const card = await region('입력 스냅샷')
    await user.click(within(card).getByRole('button', { name: '펼치기' }))
    expect(await within(card).findByText(/^SNAPSHOT S-0910/)).toBeInTheDocument()
  })

  it('a_missing_snapshot_is_explained_and_asked_again', async () => {
    const { user, api, queryClient } = open(HERE, {
      [DETAIL]: undecidedDetail(RUNNING),
      [SNAP]: apiError(404, 'not_found'),
    })
    const card = await region('입력 스냅샷')
    await user.click(within(card).getByRole('button', { name: '펼치기' }))
    expect(await within(card).findByText('아직 입력을 만드는 중입니다.')).toBeInTheDocument()

    // 상세는 폴링하지만 스냅샷은 하지 않는다. 실행의 상태가 바뀌면 펼친 채로도 다시 묻는다.
    const reload = async (run: Schemas['RunOut']) => {
      api.set(DETAIL, undecidedDetail(run))
      await act(() => queryClient.refetchQueries({ queryKey: qk.runs.detail(RUN_ID) }))
    }
    await reload(skippedRun({ run_id: RUN_ID, status: 'FAILED', outcome: 'ERROR', skip_reason: null }))
    expect(await within(card).findByText('입력을 만들기 전에 끝난 실행입니다.')).toBeInTheDocument()
    expect(api.callsTo(SNAP)).toHaveLength(2)
    api.set(SNAP, SNAPSHOT)
    await reload(skippedRun({ run_id: RUN_ID, skip_reason: null, ...ABANDONED }))
    expect(await within(card).findByText(/^SNAPSHOT S-0910/)).toBeInTheDocument()
  })

  it('fallback_decision_shows_the_reason_and_holds', async () => {
    const run = fallbackRun()
    const decision = sampleDecision({
      status: 'HOLD_FALLBACK',
      fallback_reason: 'TIMEOUT',
      market_view: null,
      data_quality: null,
    })
    open(HERE, { [DETAIL]: sampleDetail({ run, decision, items: [], intents: [], llm_calls: [] }) })
    const card = await region('판단 요약')
    expect(factsOf(card)).toMatchObject({ 상태: '보류 대체시간 초과', '시장 관점': '—', '데이터 품질': '—' })
    expect(within(card).getByText('시간 초과')).toHaveClass('tone-warning')
    expect(await region('판단 항목')).toHaveTextContent('판단한 항목이 없습니다')
    expect(await region('주문 의도')).toHaveTextContent('이 판단에서 나온 주문 의도가 없습니다')
    expect(await region('모델 호출')).toHaveTextContent('모델을 부르지 않은 실행입니다')
  })

  it('detail_404', async () => {
    // 너무 긴 주소는 422가 온다. 사람에게는 같은 말이다.
    for (const failure of [apiError(404, 'not_found'), apiError(422, 'validation_error')]) {
      const { unmount } = open('/decisions/run:none', { [DETAIL]: failure })
      expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
      expect(screen.getByRole('link', { name: '판단 기록 목록 보기' })).toHaveAttribute('href', '/decisions')
      expect(screen.queryByTestId('query-error')).toBeNull()
      expect(screen.queryByRole('link', { name: '발표용 보기' })).toBeNull()
      unmount()
    }
  })

  it('missing_run_does_not_blink_while_polling', async () => {
    let answer: (value: unknown) => void = () => {}
    const { api, queryClient } = open(HERE, { [DETAIL]: apiError(404, 'not_found') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    api.set(DETAIL, () => new Promise((resolve) => (answer = resolve)))
    act(() => void queryClient.refetchQueries({ queryKey: ['runs'] }))
    await waitFor(() => expect(api.callsTo(DETAIL)).toHaveLength(2))
    expect(screen.getByText('찾을 수 없습니다')).toBeInTheDocument()
    await act(async () => answer(sampleDetail()))
    expect(await region('실행 요약')).toBeInTheDocument()
    expect(screen.queryByText('찾을 수 없습니다')).toBeNull()
  })

  it('other_failures_offer_retry', async () => {
    const { user, api } = open(HERE, { [DETAIL]: apiError(400, 'bad_request') })
    const panel = await screen.findByTestId('query-error')
    api.set(DETAIL, sampleDetail())
    await user.click(within(panel).getByRole('button', { name: '다시 시도' }))
    expect(await region('실행 요약')).toBeInTheDocument()
  })

  it('another_run_starts_folded', async () => {
    const other = sampleDetail({ run: sampleRun({ run_id: 'run:other', slot: '1010' }) })
    const { user, api } = open('/decisions/run:other', { 'GET /api/runs/run%3Aother': other })
    // 옮겨 갈 실행이 캐시에 있어야 화면이 비지 않는다. 상태를 물려받는 것은 그때뿐이다.
    await region('실행 요약')
    await user.click(screen.getByRole('link', { name: '이 실행' }))
    await user.click(await screen.findByRole('button', { name: '펼치기' }))
    await user.click(screen.getByRole('button', { name: '근거 모두 펼치기' }))
    await user.click(screen.getByRole('link', { name: '다른 실행' }))
    expect(factsOf(await region('실행 요약'))).toMatchObject({ '종류 · 슬롯': '정기 · 1010' })
    expect(screen.getByRole('button', { name: '근거 모두 펼치기' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '펼치기' })).toHaveAttribute('aria-expanded', 'false')
    expect(api.callsTo(SNAP)).toHaveLength(1)
  })
})

describe('발표용 보기', () => {
  it('present_view_four_panels', async () => {
    open(PRESENT)
    const view = await screen.findByTestId('present-view')
    await within(view).findByText(/기준/)
    expect(within(view).getByRole('heading', { level: 1 })).toHaveTextContent('판단 기록 — 2026-12-23 (수) 09:10')
    expect(within(view).getAllByRole('region').map((panel) => within(panel).getByRole('heading').textContent)).toEqual([
      '1입력',
      '2모델 판단',
      '3검증 · 리스크',
      '4결과',
    ])

    const input = await region('입력')
    expect(input).toHaveTextContent('기준 09:10:00 · 약 1,284 토큰')
    expect(input.querySelector('pre')?.textContent).toBe(`${SNAPSHOT.rendered_text.slice(0, PRESENT_INPUT_CHARS)}…`)

    const judged = await region('모델 판단')
    expect(judged).toHaveTextContent(`claude-opus-5-5시장 관점위험 선호${sampleRun().summary_ko}`)
    expect((await rowsOf('판단 항목')).slice(0, 3)).toEqual([
      ['가나전자', '진입', '높음', `${ITEMS[0]?.text_ko}돌파거래량호가`],
      ['다라화학', '진입', '보통', `${ITEMS[1]?.text_ko}눌림거래량`],
      ['마바중공업', '보류', '—', `${ITEMS[2]?.text_ko}추세`],
    ])

    // 검증기의 처리와 그 항목이 낸 의도의 심사 결과가 한 줄에 선다.
    expect(await rowsOf('검증과 리스크 심사')).toEqual([
      ['가나전자', '채택', '완료주문 사슬 종료'],
      ['다라화학', '기각사이클당 진입 수 초과 V7 over_cycle_limit', ''],
      ['마바중공업', '채택', ''],
      ['사아바이오', '조정 채택', ''],
      ['자차금융', '채택', '리스크 거절S04 매도 가능 수량'],
      ['카타소재', '암묵 보류', ''],
    ])
    expect(await rowsOf('체결 결과')).toEqual([
      ['가나전자', '전량 체결', '10주', '712,000원'],
      ['자차금융', '—', '0주', '0원'],
    ])
    // 보류하거나 버린 항목에도 라벨이 붙는다. 항목마다 한 줄이다.
    expect(await rowsOf('비용 뺀 수익률')).toEqual([
      ['가나전자', '▲+0.44%', '▲+1.28%', '▼−0.40%'],
      ['다라화학', '▲+0.46%', '▲+1.19%', '▼−1.81%'],
      ['마바중공업', '▲+0.04%', '▲+0.49%', '▲+0.95%'],
      ['사아바이오', '▲+0.19%', '▼−0.82%', '▲+0.53%'],
      ['자차금융', '▼−0.96%', '▼−1.66%', '▼−2.82%'],
      ['카타소재', '▼−0.06%', '▼−0.19%', '▲+0.21%'],
    ])
  })

  it('present_view_traces_the_run', async () => {
    const [first, second] = LLM_CALLS as [Call, Call]
    const calls = [{ ...first, request_hash: 'a1b2c3d4e5f6'.padEnd(64, '0') }, second]
    open(PRESENT, { [DETAIL]: sampleDetail({ llm_calls: calls }) })
    await screen.findByText(/기준/)
    expect(screen.getByTestId('present-view').querySelector('footer')).toHaveTextContent(
      `실행 ${RUN_ID}판단 dec:${RUN_ID}스냅샷 snap:${RUN_ID}요청 해시 a1b2c3d4e5f6`,
    )
  })

  it('present_view_puts_each_return_under_its_horizon', async () => {
    const [entered, rejected, held] = ITEMS as [Item, Item, Item]
    const items = [
      // 서버는 구간을 이름순으로 준다.
      { ...entered, outcomes: outcomes(entered, { '15m': 71_700, '3d': 70_500, '60m': 72_300, close: 71_100 }) },
      { ...rejected, outcomes: outcomes(rejected, { '1d': 47_600 }) },
      { ...held, outcomes: [] },
    ]
    open(PRESENT, { [DETAIL]: sampleDetail({ items }) })
    const table = await screen.findByRole('table', { name: '비용 뺀 수익률' })
    expect(within(table).getAllByRole('columnheader').map((th) => th.textContent)).toEqual([
      '비용 뺀 수익률',
      '15분 뒤',
      '60분 뒤',
      '종가',
      '1거래일 뒤',
      '3거래일 뒤',
    ])
    expect(await rowsOf('비용 뺀 수익률')).toEqual([
      ['가나전자', '▲+0.44%', '▲+1.28%', '▼−0.40%', '—', '▼−1.24%'],
      ['다라화학', '—', '—', '—', '▼−1.81%', '—'],
    ])
  })

  it('present_view_says_why_the_model_held', async () => {
    const fallback = sampleDecision({ status: 'HOLD_FALLBACK', fallback_reason: 'TIMEOUT', no_entry_reason_ko: null })
    const cautious = sampleDecision({ no_entry_reason_ko: '장 초반이라 확신할 만한 후보가 없다.' })
    const held = open(PRESENT, { [DETAIL]: sampleDetail({ decision: fallback }) })
    expect(within(await region('모델 판단')).getByText('시간 초과')).toHaveClass('tone-warning')
    held.unmount()
    open(PRESENT, { [DETAIL]: sampleDetail({ decision: cautious }) })
    expect(await region('모델 판단')).toHaveTextContent('장 초반이라 확신할 만한 후보가 없다.')
  })

  it('present_view_sends_no_post', async () => {
    const print = vi.spyOn(window, 'print').mockImplementation(() => {})
    const { user, api } = open(PRESENT)
    await screen.findByText(/기준/)
    // 누를 수 있는 것은 둘뿐이고, 종이에는 찍히지 않는다.
    const buttons = screen.getAllByRole('button')
    expect(buttons.map((b) => b.textContent)).toEqual(['인쇄', '일반 보기'])
    for (const button of buttons) expect(button).toHaveClass('no-print')

    await user.click(screen.getByRole('button', { name: '인쇄' }))
    expect(print).toHaveBeenCalledOnce()
    await user.click(screen.getByRole('button', { name: '일반 보기' }))
    expect(await screen.findByTestId('detail-run')).toBeInTheDocument()
    expect(url()).toBe(HERE)
    expect(methods(api)).toEqual(['GET'])
  })

  // 모의투자 화면이 실전으로, 실전 화면이 연습으로 오해되지 않게 한다.
  it('present_view_names_the_environment', async () => {
    const cases = [
      { env: 'sim', trading_mode: 'live' },
      { env: 'mock', trading_mode: 'live' },
      { env: 'prod', trading_mode: 'live' },
      { env: 'prod', trading_mode: 'paper' },
    ] as const
    const seen = new Set<string>()
    for (const meta of cases) {
      const { unmount } = open(PRESENT, {}, { meta })
      const { text } = modeOf({ ...META, ...meta })
      expect(await screen.findByText(text)).toBeInTheDocument()
      seen.add(text)
      unmount()
    }
    expect(seen.size).toBe(cases.length)
  })

  it('present_view_cuts_long_input_between_characters', async () => {
    const cases: [text: string, shown: string][] = [
      ['가'.repeat(PRESENT_INPUT_CHARS), '가'.repeat(PRESENT_INPUT_CHARS)],
      ['가'.repeat(PRESENT_INPUT_CHARS + 1), `${'가'.repeat(PRESENT_INPUT_CHARS)}…`],
      // 자를 자리가 대리 쌍의 가운데면 그 글자를 통째로 뺀다.
      [`${'가'.repeat(PRESENT_INPUT_CHARS - 1)}📈끝`, `${'가'.repeat(PRESENT_INPUT_CHARS - 1)}…`],
    ]
    for (const [rendered_text, shown] of cases) {
      const { unmount } = open(PRESENT, { [SNAP]: { ...SNAPSHOT, rendered_text } })
      await screen.findByText(/기준/)
      expect((await region('입력')).querySelector('pre')?.textContent).toBe(shown)
      unmount()
    }
  })

  it('present_view_shortens_rationales_only_to_fit', async () => {
    // jsdom은 배치를 하지 않는다. 모든 근거의 한 줄씩을 더하면 60px인 칸이라고 친다.
    let height = 9_999
    let resize = () => {}
    const disconnect = vi.fn()
    vi.stubGlobal(
      'ResizeObserver',
      class {
        readonly disconnect = disconnect
        constructor(callback: () => void) {
          resize = callback
        }
        observe() {
          resize()
        }
      },
    )
    vi.spyOn(Element.prototype, 'clientHeight', 'get').mockImplementation(() => height)
    vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockImplementation(function scrollHeight(this: Element) {
      return this instanceof HTMLElement ? 60 * Number(this.style.getPropertyValue('--lines')) : 0
    })
    const { unmount } = open(PRESENT)
    const text = within(await region('모델 판단')).getByText(ITEMS[0]?.text_ko ?? '')
    const lines = () => text.closest<HTMLElement>('[style]')?.style.getPropertyValue('--lines')
    expect(lines()).toBe('30')
    for (const [px, kept] of [
      [240, '4'],
      [239, '3'],
      [10, '1'],
      [600, '10'],
    ] as const) {
      height = px
      resize()
      expect(lines()).toBe(kept)
    }
    // 정한 줄 수는 넓은 화면의 근거에만 쓴다. 종이에는 온전히 찍힌다.
    expect(text).toHaveClass('xl:line-clamp-(--lines)', 'print:line-clamp-none')
    unmount()
    expect(disconnect).toHaveBeenCalled()
  })

  it('present_view_of_a_skipped_run', async () => {
    const run = skippedRun()
    const { api } = open(`/decisions/${run.run_id}?view=present`, { [DETAIL]: undecidedDetail(run) })
    expect(await region('입력')).toHaveTextContent('입력을 만들기 전에 끝난 실행입니다.')
    expect(await region('모델 판단')).toHaveTextContent('판단하지 않고 넘어갔습니다. 사유: 시세 오래됨')
    expect(await region('검증 · 리스크')).toHaveTextContent('심사할 항목이 없었습니다.')
    expect(await region('결과')).toHaveTextContent('주문 의도가 나오지 않았습니다.')
    expect(screen.getByTestId('present-view').querySelector('footer')).toHaveTextContent('판단 —스냅샷 —요청 해시 —')
    // 스냅샷이 없는 실행의 스냅샷을 묻지 않는다.
    expect(api.callsTo(SNAP)).toEqual([])
  })

  // `지금 판단 실행`이 데려다주는 실행이다. 도는 동안에는 "없었다"고 하지 않고, 끝나면 저절로 채워진다.
  it('present_view_of_a_running_run_fills_in', async () => {
    const { api, queryClient } = open(PRESENT, {
      [DETAIL]: undecidedDetail(RUNNING),
      [SNAP]: apiError(404, 'not_found'),
    })
    expect(await screen.findByText('아직 입력을 만드는 중입니다.')).toBeInTheDocument()
    expect(await region('모델 판단')).toHaveTextContent('판단하는 중입니다.')
    for (const name of ['검증 · 리스크', '결과']) expect(await region(name)).toHaveTextContent('실행이 끝나면 채워집니다.')

    api.set(DETAIL, sampleDetail())
    api.set(SNAP, SNAPSHOT)
    await act(() => queryClient.refetchQueries({ queryKey: qk.runs.detail(RUN_ID) }))
    expect(await screen.findByText(/^SNAPSHOT S-0910/)).toBeInTheDocument()
    expect(await rowsOf('판단 항목')).toHaveLength(6)
    expect(screen.queryByText('실행이 끝나면 채워집니다.')).toBeNull()
  })

  it('present_view_of_an_interrupted_run_keeps_the_input', async () => {
    open(PRESENT, { [DETAIL]: sampleDetail({ run: sampleRun(ABANDONED), intents: [] }) })
    expect(await within(await region('입력')).findByText(/^SNAPSHOT S-0910/)).toBeInTheDocument()
    expect(screen.getByTestId('present-view').querySelector('footer')).toHaveTextContent(`스냅샷 snap:${RUN_ID}`)
  })

  it('present_view_of_a_failed_run_has_no_input', async () => {
    const run = skippedRun({ run_id: RUN_ID, status: 'FAILED', outcome: 'ERROR', skip_reason: null })
    open(PRESENT, { [DETAIL]: undecidedDetail(run), [SNAP]: apiError(404, 'not_found') })
    expect(await screen.findByText('입력을 만들기 전에 끝난 실행입니다.')).toBeInTheDocument()
    expect(await region('모델 판단')).toHaveTextContent('판단에 이르지 못한 실행입니다.')
    expect(await region('결과')).toHaveTextContent('주문 의도가 나오지 않았습니다.')
  })

  it('present_view_lists_intents_without_an_item', async () => {
    const lone = { ...INTENTS[0], decision_item_id: null, name: '파하기계' } as Schemas['IntentOut']
    open(PRESENT, { [DETAIL]: sampleDetail({ items: ITEMS.slice(1, 2), intents: [lone] }) })
    expect(await rowsOf('검증과 리스크 심사')).toEqual([
      ['다라화학', '기각사이클당 진입 수 초과 V7 over_cycle_limit', ''],
      ['파하기계', '—', '완료주문 사슬 종료'],
    ])
  })

  it('present_view_keeps_the_way_out_when_it_fails', async () => {
    const missing = open(PRESENT, { [DETAIL]: apiError(404, 'not_found') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '판단 기록 목록 보기' })).toHaveAttribute('href', '/decisions')
    missing.unmount()

    const { user } = open(PRESENT, { [DETAIL]: apiError(400, 'bad_request') })
    expect(await screen.findByTestId('query-error')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '일반 보기' }))
    expect(url()).toBe(HERE)
  })

  // 셸은 이 질의만 보고 메뉴를 감춘다. 목록에서 그대로 두면 나갈 길이 없다.
  it('present_without_a_run_goes_to_the_list', async () => {
    open('/decisions?view=present')
    expect(await screen.findByRole('table', { name: '판단 실행 목록' })).toBeInTheDocument()
    expect(url()).toBe('/decisions')
  })
})

it('reasons_keep_the_code_beside_the_name', () => {
  const intents = [
    ['S04', 'S04 매도 가능 수량'],
    ['approval_expired', '승인 만료'],
    ['brand_new', 'brand_new'],
    ['constructor', 'constructor'],
    [null, '—'],
  ] as const
  for (const [reason, text] of intents) expect(intentReason(reason)).toBe(text)
  const rejects = [
    ['V7 over_cycle_limit', '사이클당 진입 수 초과'],
    ['V6 not_tighter', '지금 손절보다 느슨함'],
    ['V99 brand_new', null],
    ['V7 constructor', null],
    ['', null],
  ] as const
  for (const [reason, label] of rejects) expect(rejectLabel(reason)).toBe(label)
})

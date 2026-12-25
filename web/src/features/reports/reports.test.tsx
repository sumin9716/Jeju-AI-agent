import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { labelOf } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useToasts } from '../../lib/toast.ts'
import { aCommandOut } from '../../test/fixtures/entities.ts'
import { META, SESSION } from '../../test/fixtures/meta.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { type ApiStub, apiError, reply, type StubReply, stubApi } from '../../test/stubApi.ts'
import { artifact, ARTIFACTS, BLOCKS, DATE, REPORT, REPORTS } from './fixtures.ts'
import { ReportsPage } from './index.tsx'
import { ReportBlockView } from './ReportBlockView.tsx'
import { REPORT_KEY_LABEL } from './terms.ts'

const LIST = 'GET /api/reports'
const DETAIL = 'GET /api/reports/{trade_date}'
const FILES = 'GET /api/artifacts'
const DOWNLOAD = 'GET /api/artifacts/{id}/download'
const EXPORT = 'POST /api/reports/export'

function Where() {
  return <output aria-label="주소">{useLocation().pathname}</output>
}

/** 토스트를 그리는 것은 셸이다. 여기서는 무엇이 올라왔는지만 본다. */
function Toasts() {
  return (
    <ul aria-label="토스트">
      {useToasts().map((t) => (
        <li key={t.id}>{`${t.tone} ${t.count}회 ${t.title} / ${t.body}`}</li>
      ))}
    </ul>
  )
}

const url = () => screen.getByLabelText('주소').textContent
const toasts = () => [...screen.getByLabelText('토스트').children].map((li) => li.textContent)

function open(entry: string, routes: Record<string, StubReply> = {}) {
  const api = stubApi({ [LIST]: REPORTS, [DETAIL]: REPORT, [FILES]: ARTIFACTS, ...routes })
  const view = renderWithProviders(
    <>
      <Routes>
        <Route path="/reports/:date?" element={<ReportsPage />} />
      </Routes>
      <Where />
      <Toasts />
    </>,
    { route: entry },
  )
  setServerNow('2026-12-23T07:00:00Z')
  return { ...view, api }
}

/** 제목으로 찾은 카드. */
const region = (name: string) => screen.findByRole('region', { name })

/** 표의 본문을 행마다 칸의 글자로. */
async function rowsOf(caption: string) {
  const table = await screen.findByRole('table', { name: caption })
  return within(table)
    .getAllByRole('row')
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent))
}

describe('일일 리포트 목록', () => {
  it('list_shows_every_column', async () => {
    open('/reports')
    const [today, yesterday, flat] = await rowsOf('일일 리포트 목록')
    expect(today).toEqual([
      '2026-12-23 (수)',
      '10,000,000원',
      '10,018,400원',
      expect.stringContaining('+0.18%'),
      expect.stringContaining('+21,300원'),
      '4회',
      '3승 1패',
      '3,400원',
      '$1.2843',
    ])
    expect(yesterday?.slice(3, 7)).toEqual([
      expect.stringContaining('−0.31%'),
      expect.stringContaining('−31,100원'),
      '4회',
      '1승 3패',
    ])
    expect(flat?.slice(5, 8)).toEqual(['0회', '0승 0패', '0원'])
    // 오르면 빨강, 내리면 파랑이다.
    const table = within(screen.getByRole('table', { name: '일일 리포트 목록' }))
    expect(table.getByRole('img', { name: '상승 0.18%' })).toHaveClass('dir-up')
    expect(table.getByRole('img', { name: '하락 0.31%' })).toHaveClass('dir-down')
  })

  it('list_null_summary_dash', async () => {
    const { user } = open('/reports')
    const row = (await rowsOf('일일 리포트 목록')).find(([date]) => date === '2026-12-18 (금)')
    expect(row).toEqual(['2026-12-18 (금)', ...Array<string>(8).fill('—')])
    // 집계가 없는 날도 리포트는 열 수 있다.
    await user.click(screen.getByRole('link', { name: '2026-12-18 (금)' }))
    expect(await screen.findByTestId('detail-report')).toBeInTheDocument()
    expect(url()).toBe('/reports/2026-12-18')
  })

  it('empty_lists_say_when_they_fill', async () => {
    open('/reports', { [LIST]: { items: [], next_cursor: null }, [FILES]: { items: [], next_cursor: null } })
    expect(await within(await region('일일 리포트')).findByTestId('query-empty')).toHaveTextContent(
      '아직 만들어진 리포트가 없습니다',
    )
    expect(await within(await region('내보낸 파일')).findByTestId('query-empty')).toHaveTextContent(
      '내보낸 파일이 없습니다',
    )
  })

  it('failed_list_leaves_the_other_cards', async () => {
    const { user, api } = open('/reports', { [LIST]: apiError(400, 'bad_request') })
    const panel = await within(await region('일일 리포트')).findByTestId('query-error')
    expect(await rowsOf('내보낸 파일 목록')).toHaveLength(5)
    expect(screen.getByRole('button', { name: '내보내기' })).toBeEnabled()
    api.set(LIST, REPORTS)
    await user.click(within(panel).getByRole('button', { name: '다시 시도' }))
    expect(await rowsOf('일일 리포트 목록')).toHaveLength(6)
  })
})

describe('기간 내보내기', () => {
  const done = aCommandOut({ type: 'report.export', result: { artifact_ids: [71, 72] } })
  const bodies = (api: ApiStub) => api.callsTo(EXPORT).map((call) => call.body)
  const range = () => [
    (screen.getByLabelText('시작일') as HTMLInputElement).value,
    (screen.getByLabelText('종료일') as HTMLInputElement).value,
  ]
  const pick = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

  it('export_posts_range', async () => {
    const { user, api } = open('/reports', { [EXPORT]: done })
    await rowsOf('일일 리포트 목록')
    await rowsOf('내보낸 파일 목록')
    // 처음에는 목록의 최근 5거래일이다. 여는 것만으로는 아무것도 보내지 않는다.
    expect(range()).toEqual(['2026-12-17', '2026-12-23'])
    expect(new Set(api.calls.map((c) => c.method))).toEqual(new Set(['GET']))

    const button = screen.getByRole('button', { name: '내보내기' })
    await user.click(button)
    await waitFor(() => expect(toasts()).toEqual([expect.stringMatching(/^good 1회 .*파일 2개 생성/)]))
    expect(screen.queryByRole('dialog')).toBeNull()
    // 새 파일이 보이게 목록을 다시 읽는다.
    await waitFor(() => expect(api.callsTo(FILES).length).toBeGreaterThan(1))

    pick('시작일', '2026-12-21')
    pick('종료일', '2026-12-22')
    await waitFor(() => expect(button).toBeEnabled())
    await user.click(button)
    await waitFor(() => expect(api.callsTo(EXPORT)).toHaveLength(2))
    const expected = { profile: META.profile }
    expect(bodies(api)).toEqual([
      { date_from: '2026-12-17', date_to: '2026-12-23', expect: expected },
      { date_from: '2026-12-21', date_to: '2026-12-22', expect: expected },
    ])
    const sent = api.callsTo(EXPORT).map((call) => call.headers)
    expect(sent.map((h) => h.get('X-CSRF-Token'))).toEqual([SESSION.csrf_token, SESSION.csrf_token])
    // 기간이 다르면 다른 명령이다. 키가 같으면 서버는 앞의 답을 돌려준다.
    const keys = sent.map((h) => h.get('Idempotency-Key'))
    for (const key of keys) expect(key).toMatch(/^[0-9a-f-]{36}$/)
    expect(new Set(keys).size).toBe(2)
  })

  it('default_range_follows_the_list_until_touched', async () => {
    const { api, queryClient } = open('/reports', { [LIST]: { items: [], next_cursor: null } })
    // 리포트가 하나도 없으면 오늘 하루다.
    await within(await region('일일 리포트')).findByTestId('query-empty')
    expect(range()).toEqual([DATE, DATE])

    const reload = async (items: Schemas['ReportBriefOut'][]) => {
      api.set(LIST, { items, next_cursor: null })
      await queryClient.invalidateQueries({ queryKey: ['reports'] })
    }
    await reload(REPORTS.items.slice(1, 3))
    await waitFor(() => expect(range()).toEqual(['2026-12-21', '2026-12-22']))

    pick('시작일', '2026-12-22')
    await reload(REPORTS.items)
    await waitFor(() => expect(range()).toEqual(['2026-12-22', '2026-12-23']))
  })

  it('export_blocked_for_a_wrong_range', async () => {
    const { user, api } = open('/reports')
    await rowsOf('일일 리포트 목록')
    const button = screen.getByRole('button', { name: '내보내기' })

    pick('시작일', '2026-12-24')
    expect(screen.getByLabelText('종료일')).toHaveAccessibleDescription('시작이 끝보다 늦습니다')
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription('시작이 끝보다 늦습니다')

    pick('시작일', '')
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription('기간을 고르세요')
    await user.click(button)
    expect(api.callsTo(EXPORT)).toEqual([])

    pick('시작일', '2026-12-23')
    expect(button).toBeEnabled()
  })
})

describe('내보낸 파일', () => {
  it('download_only_if_downloadable', async () => {
    const unreadable = artifact({ id: 66, kind: 'export_csv', rel_path: 'exports/orders-old.csv', downloadable: false })
    const { api } = open('/reports', { [FILES]: { ...ARTIFACTS, items: [...ARTIFACTS.items, unreadable] } })
    const rows = await rowsOf('내보낸 파일 목록')
    expect(rows[0]).toEqual([
      'report.md',
      '일일 리포트(MD)',
      '2026-12-23 (수)',
      '18.0 KB',
      '2026-12-23 15:45:10',
      '4f1d8a2c9b7e복사',
      '내려받기',
    ])
    expect(rows.map((row) => [row[0], row[2], row.at(-1)])).toEqual([
      ['report.md', '2026-12-23 (수)', '내려받기'],
      ['rationale.md', '2026-12-23 (수)', '내려받기'],
      ['orders.csv', '2026-12-23 (수)', '내려받기'],
      ['summaries.csv', '—', '내려받기'],
      ['fills.csv', '2026-12-16 (수)', '삭제됨'],
      ['orders-old.csv', '2026-12-23 (수)', '—'],
    ])
    expect(screen.getAllByRole('button', { name: /내려받기$/ }).map((b) => b.getAttribute('aria-label'))).toEqual([
      'report.md 내려받기',
      'rationale.md 내려받기',
      'orders.csv 내려받기',
      'summaries.csv 내려받기',
    ])
    // 백업 같은 다른 산출물은 묻지 않는다.
    expect(api.callsTo(FILES)[0]?.query.getAll('kinds')).toEqual(['export_md', 'export_csv', 'daily_report_md'])
  })

  it('download_saves_under_the_file_name', async () => {
    const saved: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click(this: HTMLAnchorElement) {
      saved.push(this.download)
    })
    const { user, api } = open('/reports', { [DOWNLOAD]: reply(200, '주문', { 'Content-Type': 'text/csv' }) })
    await user.click(await screen.findByRole('button', { name: 'orders.csv 내려받기' }))
    await waitFor(() => expect(saved).toEqual(['orders.csv']))
    expect(api.callsTo(DOWNLOAD).map((c) => c.path)).toEqual(['/api/artifacts/63/download'])
    expect(toasts()).toEqual([])
  })

  it('download_failure_toasts', async () => {
    const saved = vi.spyOn(HTMLAnchorElement.prototype, 'click')
    const lost = () => {
      throw new TypeError('연결 끊김')
    }
    const { user, api } = open('/reports', { [DOWNLOAD]: lost })
    const button = await screen.findByRole('button', { name: 'report.md 내려받기' })
    const attempt = async () => {
      await user.click(button)
      await waitFor(() => expect(button).toBeEnabled())
    }
    const title = '파일을 내려받지 못했습니다: report.md'

    await attempt()
    expect(toasts()).toEqual([`serious 1회 ${title} / 서버에 연결할 수 없습니다`])
    // 같은 이유는 한 장으로 접히고, 이유가 바뀌면 새로 뜬다.
    await attempt()
    api.set(DOWNLOAD, apiError(404, 'not_found'))
    await attempt()
    expect(toasts()).toEqual([
      `serious 2회 ${title} / 서버에 연결할 수 없습니다`,
      `serious 1회 ${title} / 대상을 찾을 수 없습니다`,
    ])
    // 오류 본문을 파일로 저장하지 않는다.
    expect(saved).not.toHaveBeenCalled()
  })
})

describe('하루의 리포트', () => {
  const HERE = `/reports/${DATE}`

  it('detail_shows_tiles_blocks_and_files', async () => {
    const { api } = open(HERE)
    const files = await region('이날의 파일')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('2026-12-23 (수) 리포트')
    expect(screen.getByText('2026-12-23 15:45:10에 만들었습니다')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '목록으로' })).toHaveAttribute('href', '/reports')

    const tiles: [label: string, ...texts: string[]][] = [
      ['종료 자산', '10,018,400원', '시작 10,000,000원'],
      ['수익률', '+0.18%', '최대 낙폭 0.42%'],
      ['실현 손익', '+21,300원', '평가 손익', '−2,900원'],
      ['왕복 거래', '4회', '3승 1패'],
      ['진입 · 청산', '3 · 4', '거래대금 4,310,000원'],
      ['수수료 · 세금', '3,400원', '수수료 1,240원 · 세금 2,160원'],
      ['판단 실행', '39회', '모델 호출 41회'],
      ['LLM 비용', '$1.2843'],
    ]
    for (const [label, ...texts] of tiles) {
      // 아래의 요약 블록에도 같은 이름이 있다. 타일이 먼저 선다.
      const tile = screen.getAllByText(label)[0]?.closest('.card')
      for (const text of texts) expect(tile, label).toHaveTextContent(text)
    }
    // 블록은 서버가 준 순서대로, 파일은 맨 뒤에 선다.
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual([
      '요약',
      '거래',
      '판단',
      '리스크',
      '비용',
      '사건',
      '메모',
      '이날의 파일',
    ])
    expect(within(files).getAllByRole('button', { name: /내려받기$/ })).toHaveLength(3)
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([`GET /api/reports/${DATE}`])
  })

  it('detail_without_summary_keeps_the_rest', async () => {
    open(HERE, { [DETAIL]: { ...REPORT, summary: null, artifacts: [] } })
    expect(await screen.findByText('이날의 집계가 아직 없습니다')).toBeInTheDocument()
    expect(screen.queryByText('진입 · 청산')).toBeNull()
    expect(await region('거래')).toBeInTheDocument()
    expect(await region('이날의 파일')).toHaveTextContent('만들어진 파일이 없습니다')
  })

  it('detail_404', async () => {
    // 날짜가 아닌 주소는 422가 온다. 사람에게는 같은 말이다.
    for (const failure of [apiError(404, 'not_found'), apiError(422, 'validation_error')]) {
      const { unmount } = open('/reports/2026-01-01', { [DETAIL]: failure })
      expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
      expect(screen.getByRole('link', { name: '리포트 목록 보기' })).toHaveAttribute('href', '/reports')
      expect(screen.queryByTestId('query-error')).toBeNull()
      unmount()
    }
  })

  it('missing_day_does_not_blink_while_polling', async () => {
    let answer: (value: unknown) => void = () => {}
    const { api, queryClient } = open(HERE, { [DETAIL]: apiError(404, 'not_found') })
    expect(await screen.findByText('찾을 수 없습니다')).toBeInTheDocument()
    api.set(DETAIL, () => new Promise((resolve) => (answer = resolve)))
    act(() => void queryClient.refetchQueries({ queryKey: ['reports'] }))
    await waitFor(() => expect(api.callsTo(DETAIL)).toHaveLength(2))
    expect(screen.getByText('찾을 수 없습니다')).toBeInTheDocument()
    await act(async () => answer(REPORT))
    expect(await region('요약')).toBeInTheDocument()
    expect(screen.queryByText('찾을 수 없습니다')).toBeNull()
  })

  it('other_failures_offer_retry', async () => {
    const { user, api } = open(HERE, { [DETAIL]: apiError(400, 'bad_request') })
    const panel = await screen.findByTestId('query-error')
    api.set(DETAIL, REPORT)
    await user.click(within(panel).getByRole('button', { name: '다시 시도' }))
    expect(await region('요약')).toBeInTheDocument()
  })
})

describe('리포트 블록', () => {
  /** 약속을 벗어난 모양도 넣어 보려고 타입을 지운다. */
  const show = (data: unknown) =>
    renderWithProviders(<ReportBlockView block={{ kind: 'notes', title_ko: '시험', data } as Schemas['ReportBlockOut']} />)
  const card = () => screen.getByRole('region', { name: '시험' })

  it('block_view_scalars_tables_lists_fallback', () => {
    show({
      n_orders: 3,
      side: 'BUY',
      orders: [
        { order_id: 17, symbol: '005930', avg_price: '71200.5000', state_reason: null },
        { order_id: 18, symbol: '990201', avg_price: null, state_reason: null, late: true },
      ],
      words: ['가', '나', null],
      nested: { deep: [1] },
      mixed: [1, { a: 1 }],
      nothing: [],
      n_last: 4,
    })
    // 지표를 한 목록으로 모아 앞에 두고, 나머지는 받은 순서 그대로 잇는다.
    const shape = [...card().querySelectorAll('dl, h3, table, ul, pre, p')].map(
      (el) => `${el.tagName}:${el.tagName === 'TABLE' ? '' : el.textContent}`,
    )
    expect(shape).toEqual([
      'DL:주문 수3매매 방향BUYn_last4',
      'H3:주문',
      'TABLE:',
      'H3:words',
      'UL:가나—',
      'H3:nested',
      `PRE:${JSON.stringify({ deep: [1] }, null, 2)}`,
      'H3:mixed',
      `PRE:${JSON.stringify([1, { a: 1 }], null, 2)}`,
      'H3:nothing',
      'P:없음',
    ])

    // 열은 첫 행의 키다. 뒤의 행에만 있는 키도 숨기지 않고 뒤에 붙인다.
    const table = within(card()).getByRole('table', { name: '주문' })
    expect(within(table).getAllByRole('columnheader').map((th) => th.textContent)).toEqual([
      '주문 번호',
      '종목 코드',
      'avg_price',
      '사유',
      'late',
    ])
    const cells = within(table)
      .getAllByRole('row')
      .slice(1)
      .map((row) => within(row).getAllByRole('cell'))
    expect(cells.map((row) => row.map((td) => td.textContent))).toEqual([
      ['17', '005930', '71200.5000', '—', '—'],
      ['18', '990201', '—', '—', 'true'],
    ])
    // 숫자 열만 오른쪽에 맞춘다. 종목 코드는 숫자처럼 생긴 글자다.
    expect(cells[0]?.map((td) => td.classList.contains('num'))).toEqual([true, false, true, false, false])
  })

  it('block_view_suffix_formatting', () => {
    const cases: [key: string, value: string | number | boolean | null, text: string][] = [
      ['fees_krw', 1_240, '1,240원'],
      ['return_pct', '0.1840', '0.18%'],
      ['drawdown_pct', '-1.5000', '−1.50%'],
      ['created_at', '2026-12-23T00:10:12.600000Z', '2026-12-23 09:10:12'],
      ['llm_cost_usd_micros', 1_284_300, '$1.2843'],
      ['note_ko', '표본 부족', '표본 부족'],
      ['symbol', '005930', '005930'],
      ['limit_price', 71_300, '71300'],
      ['avg_fill_price', '71200.0000', '71200.0000'],
      ['closed', true, 'true'],
      ['tax_krw', null, '—'],
      // 접미사와 값이 어긋나면 지어내지 않고 받은 글자를 보인다.
      ['cash_krw', '모름', '모름'],
      ['value_pct', '표본 부족', '표본 부족'],
      ['flag_pct', false, 'false'],
      ['step_at', '5', '5'],
      ['lost_at', '2026-99-99T00:00:00Z', '2026-99-99T00:00:00Z'],
      ['order_micros', 5, '5'],
    ]
    const row = Object.fromEntries(cases)
    show({ ...row, rows: [row] })
    const dl = card().querySelector('dl')
    expect([...(dl?.querySelectorAll('dt') ?? [])].map((dt) => [dt.textContent, dt.nextElementSibling?.textContent])).toEqual(
      cases.map(([key, , text]) => [labelOf(REPORT_KEY_LABEL, key), text]),
    )
    // 표의 칸도 같은 규칙이다.
    expect(within(card()).getAllByRole('cell').map((td) => td.textContent)).toEqual(cases.map(([, , text]) => text))
    expect(within(card()).getAllByText('2026-12-23 09:10:12')[0]).toHaveAttribute('datetime', '2026-12-23T00:10:12.600000Z')
  })

  it('block_view_labels_keys_with_raw_fallback', () => {
    // 이름이 놓이는 세 자리(지표, 표의 머리글, 묶음의 제목) 모두 아는 키는 한국어, 모르는 키는 받은 이름이다.
    show({
      realized_pnl_krw: 0,
      brand_new_krw: 1,
      constructor: 'c',
      orders: [{ side: 'BUY', filled_qty: 1, brand_new: 2 }],
      brand_new_rows: [{ symbol: '005930' }],
    })
    const names = (selector: string) => [...card().querySelectorAll(selector)].map((el) => el.textContent)
    expect(names('dt')).toEqual(['실현 손익', 'brand_new_krw', 'constructor'])
    expect(names('h3')).toEqual(['주문', 'brand_new_rows'])
    expect(names('caption')).toEqual(['주문', 'brand_new_rows'])
    expect(names('th')).toEqual(['매매 방향', '체결 수량', 'brand_new', '종목 코드'])
    // 값은 바꾸지 않는다. 내보낸 CSV와 맞춰 볼 수 있어야 한다.
    expect(within(card()).getByRole('cell', { name: 'BUY' })).toBeInTheDocument()
  })

  it('every_documented_key_has_a_korean_name', () => {
    for (const block of BLOCKS) {
      const { unmount } = renderWithProviders(<ReportBlockView block={block} />)
      const names = [...screen.getByRole('region').querySelectorAll('dt, h3, th')].map((el) => el.textContent)
      expect(names.filter((name) => /[a-z]_|^[a-z]/.test(name ?? '')), block.title_ko).toEqual([])
      unmount()
    }
  })

  // 원장은 JSON의 키를 이름순으로 저장한다. 그래도 지표 열여덟 개가 표의 앞뒤로 쪼개지지 않아야 한다.
  it('block_view_keeps_its_shape_when_keys_come_sorted', () => {
    const shapeOf = (data: Record<string, unknown>) => {
      const { unmount } = show(data)
      const shape = [...card().querySelectorAll('dl, h3')].map((el) => (el.tagName === 'DL' ? '지표' : el.textContent))
      unmount()
      return shape
    }
    const dataOf = (kind: string) => BLOCKS.find((block) => block.kind === kind)?.data ?? {}
    const sorted = (data: Record<string, unknown>) =>
      Object.fromEntries(Object.entries(data).toSorted(([a], [b]) => (a < b ? -1 : 1)))
    expect(shapeOf(sorted(dataOf('summary')))).toEqual(['지표', '자산 곡선'])
    // 표가 길어 잘리면 어느 블록에나 메모가 붙는다. 표끼리의 순서는 알 길이 없지만 지표는 맨 앞, 메모는 맨 뒤다.
    const cut = { ...dataOf('trades'), notes: ['orders: 전체 812행 가운데 500행만 실었습니다'] }
    expect(shapeOf(cut)).toEqual(['지표', '주문', '왕복 거래', '보유 포지션', '메모'])
    expect(shapeOf(sorted(cut))).toEqual(['지표', '보유 포지션', '주문', '왕복 거래', '메모'])
  })

  it('pnl_keys_are_signed_and_coloured', () => {
    const pnl = { realized_pnl_krw: 21_300, unrealized_pnl_krw: -2_900, day_pnl_krw: 0 }
    show({ ...pnl, trips: [pnl] })
    const names = within(card()).getAllByRole('img').map((x) => [x.getAttribute('aria-label'), x.className.split(' ')[0]])
    const once = [
      ['상승 21,300원', 'dir-up'],
      ['하락 2,900원', 'dir-down'],
      ['보합 0원', 'dir-flat'],
    ]
    expect(names).toEqual([...once, ...once])
  })

  it('block_view_never_throws', () => {
    const shapes: [data: unknown, text: string][] = [
      [null, '—'],
      ['글자뿐', '글자뿐'],
      [42, '42'],
      [[], '[]'],
      [[1, 'a', null], '"a"'],
      [{}, '없음'],
      [{ '': { '': [] } }, '""'],
      [{ rows: [{}, {}] }, 'rows'],
      [{ rows: [{ a: 1 }, [2], null, '끝'] }, '끝'],
      [{ rows: [{ a: { b: 1 } }] }, '"b"'],
      [{ a: { b: { c: { d: [[[]]] } } } }, '"d"'],
      // 객체가 물려받은 이름도 그냥 키다. 그 키가 없는 행에 물려받은 함수가 나오지도 않는다.
      [JSON.parse('{"__proto__": "p", "rows": [{"constructor": "c"}, {"a": 1}]}'), 'constructor'],
      [{ big_krw: 1e308, tiny_usd_micros: 0.5, part_pnl_krw: -0.4, odd_pct: 'NaN', blank_at: '' }, 'NaN'],
      [{ html_ko: '<img src="x" onerror="alert(1)">' }, '<img src="x" onerror="alert(1)">'],
    ]
    for (const [data, text] of shapes) {
      const { unmount } = show(data)
      expect(card(), JSON.stringify(data)).toHaveTextContent(text)
      expect(card()).not.toHaveTextContent('native code')
      expect(card().querySelector('img')).toBeNull()
      unmount()
    }
  })
})

import { onlineManager } from '@tanstack/react-query'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { ComponentType } from 'react'
import type { RouteObject } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LoginPage } from '../auth/LoginPage.tsx'
import { API_BASE, SSE_DOWN_BANNER_AFTER_MS, TOAST_INFO_MS, TOAST_MAX_VISIBLE, TOAST_WARN_MS } from '../config.ts'
import { getServerNow } from '../lib/clock.ts'
import { createQueryClient } from '../lib/query.ts'
import { runtime, setBootMeta, setLock, setStreamPhase, type StreamPhase } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'
import { pushToast } from '../lib/toast.ts'
import { NAV_ITEMS } from '../nav.ts'
import { FakeEventSource } from '../test/fakeEventSource.ts'
import { aCommandOut, aControlState, anApproval, aRiskStatus, aTickTrader } from '../test/fixtures/entities.ts'
import { helloOf, tickOf } from '../test/fixtures/frames.ts'
import { META, SESSION } from '../test/fixtures/meta.ts'
import { allowConsoleError } from '../test/guards.ts'
import { renderRoutes, renderWithProviders, setServerNow } from '../test/render.tsx'
import { apiError, reply, type StubReply, stubApi } from '../test/stubApi.ts'
import { AppShell } from './AppShell.tsx'
import { lazyScreen } from './lazyScreen.ts'
import { ModeBanner } from './ModeBanner.tsx'
import { Protected } from './Protected.tsx'
import { RouteError } from './RouteError.tsx'

function approvals(...items: Schemas['ApprovalOut'][]): Schemas['ApprovalPage'] {
  return { items, next_cursor: null }
}

/** 셸이 스스로 읽는 것 전부. 화면은 아래의 빈 본문이라 다른 조회가 나가면 실패한다. */
const SHELL_API: Record<string, StubReply> = {
  'GET /api/auth/session': SESSION,
  'GET /api/control/state': aControlState(),
  'GET /api/approvals': approvals(),
  'GET /api/risk/status': aRiskStatus(),
  // 끊긴 스트림이 다시 붙기 전에 서버가 살아 있는지 묻는다.
  'GET /readyz': { status: 'ok' },
}

/** 실제 셸에 빈 화면을 끼운다. 셸의 검사가 화면의 조회나 청크에 얽히지 않게 한다. */
const shellRoutes: RouteObject[] = [
  { path: '/login', Component: () => <p>로그인 화면</p> },
  {
    path: '/',
    Component: AppShell,
    ErrorBoundary: RouteError,
    children: [
      { index: true, Component: () => <h1>개요 본문</h1> },
      { path: 'orders/:intentId?', Component: () => <h1>주문 본문</h1> },
      { path: 'risk', Component: () => <h1>리스크 본문</h1> },
    ],
  },
]

function renderShell(over: Record<string, StubReply> = {}, path = '/') {
  const stub = stubApi({ ...SHELL_API, ...over })
  return { stub, ...renderRoutes(shellRoutes, [path]) }
}

/** 서버가 연결을 받아 준 것처럼 스트림을 `live`로 만든다. */
function goLive(): void {
  act(() => {
    FakeEventSource.last().emitOpen()
    FakeEventSource.last().emit('hello', helloOf())
  })
}

function setPhase(phase: StreamPhase): void {
  act(() => setStreamPhase(phase))
}

/** 진행 중인 응답과 그에 따른 렌더를 끝낸다. 가짜 타이머에서도 시간은 흐르지 않는다. */
const settle = () => act(() => vi.advanceTimersByTimeAsync(0))

beforeEach(() => {
  FakeEventSource.install()
})
afterEach(() => {
  onlineManager.setOnline(true)
})

// ── 모드 배너 ───────────────────────────────────────────────────────

function renderModeBanner(meta: Partial<Schemas['MetaOut']>, risk = aRiskStatus()) {
  stubApi({ 'GET /api/risk/status': risk })
  const { unmount, queryClient } = renderWithProviders(<ModeBanner />, { meta })
  const answered = () =>
    waitFor(() => expect(queryClient.getQueryState(['risk', 'status'])?.status).toBe('success'))
  return { banner: screen.getByTestId('mode-banner'), unmount, answered }
}

it('mode_banner_matrix', () => {
  const rows: [Schemas['KiwoomEnv'], Schemas['TradingMode'], string, string][] = [
    ['sim', 'live', '시뮬레이터 · 가상 시장 — 키움에 연결하지 않습니다', 'tone-neutral'],
    ['sim', 'paper', '시뮬레이터 · 가상 시장 — 키움에 연결하지 않습니다', 'tone-neutral'],
    ['mock', 'paper', '모의투자 시세 · 주문 미전송 — 의도만 기록합니다', 'tone-neutral'],
    ['mock', 'live', '모의투자 · 주문 전송 — 키움 모의투자 서버로 주문이 나갑니다', 'tone-info'],
    ['prod', 'paper', '실전 시세 · 주문 미전송 — 실제 주문은 나가지 않습니다', 'tone-warning'],
    ['prod', 'live', '실전투자 · 실제 주문 — 실제 자금이 거래됩니다', 'tone-critical'],
  ]
  for (const [env, trading_mode, text, tone] of rows) {
    const { banner, unmount } = renderModeBanner({ env, trading_mode, profile: `${env}-${trading_mode}` })
    expect(banner).toHaveTextContent(text)
    expect(banner).toHaveTextContent(`프로필 ${env}-${trading_mode}`)
    expect(banner).toHaveClass(tone)
    unmount()
  }
})

it('mode_banner_unknown_combo_is_critical', () => {
  // 서버가 화면이 모르는 모드를 내놓는 경우. 타입이 막지 못하는 실행 중의 값이다.
  const { banner } = renderModeBanner({ env: 'mars' as Schemas['KiwoomEnv'], trading_mode: 'live' })
  expect(banner).toHaveTextContent('mars / live')
  expect(banner).toHaveClass('tone-critical')
})

it('canary_chip_shapes', async () => {
  const rows: [Schemas['JsonPlain'], string | null][] = [
    [null, null],
    [{ active: false }, null],
    [{ active: true, stage: 1 }, '카나리 단계(소량 주문)'],
    [{ active: 'yes' }, '카나리: 확인 필요'],
    [{ stage: 1 }, '카나리: 확인 필요'],
    ['on', '카나리: 확인 필요'],
  ]
  for (const [canary, text] of rows) {
    const { banner, unmount, answered } = renderModeBanner({}, aRiskStatus({ canary }))
    // 답이 오기 전에는 어느 경우나 칩이 없다. 온 뒤를 본다.
    await answered()
    if (text === null) expect(banner, JSON.stringify(canary)).not.toHaveTextContent('카나리')
    else expect(banner, JSON.stringify(canary)).toHaveTextContent(text)
    if (text === '카나리: 확인 필요') expect(screen.getByRole('link', { name: text })).toHaveAttribute('href', '/risk')
    unmount()
  }
})

// ── 상태 줄 ─────────────────────────────────────────────────────────

function aReason(reason: Schemas['StateReason'], state: Schemas['TradingState']): Schemas['StateReasonOut'] {
  return { reason, state, blocks_exits: false, blocks_cancel: false, auto_release: null }
}

it('state_badge_and_first_reason', async () => {
  const reasons = [aReason('daily_loss', 'HALTED'), aReason('drawdown', 'HALTED'), aReason('operator', 'HALTED')]
  renderShell({ 'GET /api/control/state': aControlState({ state: 'HALTED', reasons }) })
  const badge = await screen.findByText('자동 중단')
  expect(badge).toHaveClass('tone-serious')
  const link = screen.getByRole('link', { name: /거래 상태/ })
  expect(link).toHaveTextContent('일일 손실 한도 외 2건')
  expect(link).toHaveAttribute('href', '/risk')
})

it('state_badge_fresh_ledger', async () => {
  renderShell({
    'GET /api/control/state': aControlState({ state: null, version: 0, allowed_actions: ['kill', 'pause'] }),
  })
  await waitFor(() => expect(screen.getByTestId('state-badge')).toHaveTextContent('상태 없음'))
  expect(screen.getByTestId('state-badge')).toHaveClass('tone-neutral')
})

it('state_badge_falls_back_to_tick', async () => {
  renderShell({ 'GET /api/control/state': apiError(503, 'ledger_unavailable') })
  expect(screen.getByTestId('state-badge')).toHaveTextContent('확인 중')
  setServerNow('2026-12-23T00:10:02Z', { trading_state: { state: 'PAUSED', version: 4 } })
  expect(await screen.findByText('일시정지', { selector: '[data-testid="state-badge"]' })).toHaveClass('tone-warning')
  // 틱에는 사유가 없고 조회로 확인하지 못했다는 것을 밝힌다.
  expect(screen.getByRole('link', { name: /거래 상태/ })).toHaveTextContent('확인 중')
})

it('state_badge_drops_the_old_answer_when_a_refetch_fails', async () => {
  const { stub } = renderShell()
  await screen.findByText('실행 중')
  goLive()
  stub.set('GET /api/control/state', apiError(503, 'ledger_unavailable'))
  act(() => FakeEventSource.last().emit('tick', tickOf({ trading_state: { state: 'HALTED', version: 4 } })))
  // 받아 둔 `실행 중`이 아니라 방금 온 틱을 믿는다.
  await waitFor(() => expect(screen.getByTestId('state-badge')).toHaveTextContent('자동 중단'))
  expect(screen.getByRole('link', { name: /거래 상태/ })).toHaveTextContent('확인 중')
})

it('shell_follows_the_server_while_the_browser_is_offline', async () => {
  const stub = stubApi(SHELL_API)
  renderRoutes(shellRoutes, ['/'], { queryClient: createQueryClient() })
  await screen.findByText('실행 중')
  goLive()
  // 끊긴 것은 랜카드뿐이다. 같은 노트북의 서버(시연용 시뮬레이터)는 그대로 답한다.
  act(() => {
    window.dispatchEvent(new Event('offline'))
  })
  stub.set('GET /api/control/state', aControlState({ state: 'KILLED', version: 4, allowed_actions: ['reset'] }))
  act(() => FakeEventSource.last().emit('tick', tickOf({ trading_state: { state: 'KILLED', version: 4 } })))
  await waitFor(() => expect(screen.getByTestId('state-badge')).toHaveTextContent('긴급 정지'))
  expect(screen.getByTestId('btn-kill')).toHaveTextContent('긴급 정지됨')
})

it('kill_enabled_when_state_unknown', async () => {
  const { stub, queryClient } = renderShell({
    'GET /api/control/state': aControlState({ state: 'KILLED', allowed_actions: ['reset'] }),
  })
  // 첫 답이 오기 전.
  expect(screen.getByTestId('btn-kill')).toBeEnabled()
  await waitFor(() => expect(screen.getByTestId('btn-kill')).toBeDisabled())
  // 그 뒤의 조회가 실패하면 앞의 답은 믿을 수 없다. 멈추는 버튼을 막은 채로 두지 않는다.
  stub.set('GET /api/control/state', apiError(503, 'ledger_unavailable'))
  await act(() => queryClient.invalidateQueries({ queryKey: ['control', 'state'] }))
  await waitFor(() => expect(screen.getByTestId('btn-kill')).toBeEnabled())
  expect(screen.getByTestId('btn-kill')).toHaveTextContent(/^긴급 정지$/)
  expect(screen.getByTestId('btn-pause')).toBeEnabled()
  // 트레이더가 죽어 있어도 멈추는 명령은 받는다.
  setServerNow('2026-12-23T00:10:02Z', { trader: aTickTrader({ status: 'down', age_s: 40, detail: 'stale' }) })
  expect(screen.getByTestId('btn-kill')).toBeEnabled()
  expect(screen.getByTestId('btn-pause')).toBeEnabled()
})

it('kill_disabled_when_killed', async () => {
  renderShell({
    'GET /api/control/state': aControlState({
      state: 'KILLED',
      reasons: [aReason('operator_kill', 'KILLED')],
      allowed_actions: ['reset'],
    }),
  })
  const kill = await screen.findByRole('button', { name: '긴급 정지됨' })
  expect(kill).toBe(screen.getByTestId('btn-kill'))
  expect(kill).toBeDisabled()
  expect(kill).toHaveAccessibleDescription('지금 상태: 긴급 정지')
  expect(screen.getByTestId('btn-pause')).toBeDisabled()
})

it('pause_one_click_posts', async () => {
  const { stub, user } = renderShell({ 'POST /api/control/pause': reply(202, aCommandOut()) })
  await screen.findByText('실행 중')
  await user.click(screen.getByTestId('btn-pause'))
  expect(await screen.findByTestId('toast')).toHaveTextContent('일시정지 완료')
  const [call, ...rest] = stub.callsTo('POST /api/control/pause')
  expect(rest).toEqual([])
  expect(call?.headers.get('X-CSRF-Token')).toBe(SESSION.csrf_token)
  expect(call?.headers.get('Idempotency-Key')).toBeTruthy()
  expect(call?.body).toMatchObject({ expect: { profile: META.profile } })
})

it('stop_buttons_work_outside_a_secure_context', async () => {
  // 127.0.0.1이 아닌 주소를 http로 열면 `crypto.randomUUID`가 없다.
  vi.stubGlobal('crypto', { getRandomValues: crypto.getRandomValues.bind(crypto) })
  const { stub, user } = renderShell({ 'POST /api/control/pause': reply(202, aCommandOut()) })
  await screen.findByText('실행 중')
  expect(screen.getByTestId('btn-kill')).toBeEnabled()
  await user.click(screen.getByTestId('btn-pause'))
  expect(await screen.findByTestId('toast')).toHaveTextContent('일시정지 완료')
  expect(stub.callsTo('POST /api/control/pause')[0]?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/)
})

it('kill_asks_first', async () => {
  const { stub, user } = renderShell({
    'POST /api/control/kill': reply(
      202,
      aCommandOut({
        type: 'trading.kill',
        result: { state: 'KILLED', cancel_requested: 2, cancel_confirmed: 2 },
      }),
    ),
  })
  await screen.findByText('실행 중')
  await user.click(screen.getByTestId('btn-kill'))
  const dialog = screen.getByTestId('confirm-dialog')
  expect(dialog).toHaveTextContent('미체결 주문을 전부 취소합니다')
  expect(dialog).toHaveTextContent('보유 종목은 팔지 않습니다')
  expect(screen.getByTestId('confirm-cancel')).toHaveFocus()
  expect(stub.callsTo('POST /api/control/kill')).toHaveLength(0)
  await user.click(screen.getByTestId('confirm-submit'))
  await waitFor(() => expect(stub.callsTo('POST /api/control/kill')).toHaveLength(1))
  expect(await screen.findByTestId('toast')).toHaveTextContent('취소 요청 2건')
})

it('clock_shows_tick_now_and_virtual_tag', () => {
  renderShell()
  goLive()
  setServerNow('2026-12-23T00:10:02Z', { clock_kind: 'system', clock_speed: null })
  const clock = screen.getByTestId('server-clock')
  expect(clock).toHaveTextContent(/^2026-12-23 \(수\)09:10:02$/)
  expect(within(clock).getByText('09:10:02')).toHaveAttribute('datetime', '2026-12-23T00:10:02.000Z')

  setServerNow('2026-12-23T00:10:03Z', { clock_kind: 'virtual', clock_speed: null })
  expect(clock).toHaveTextContent('09:10:03가상')
  setServerNow('2026-12-23T00:11:00Z', { clock_kind: 'scaled', clock_speed: '60' })
  expect(clock).toHaveTextContent('09:11:00배속 ×60')

  // 스트림이 끊기면 시계는 멈춘 값이다. 지금 시각처럼 보이면 안 된다.
  setPhase('backoff')
  expect(clock).toHaveTextContent('지연')
  // 매초 바뀌는 글자를 낭독시키지 않는다.
  expect(clock.closest('[aria-live], [role="status"], [role="alert"]')).toBeNull()
})

it('clock_placeholder_before_first_tick', () => {
  renderShell()
  expect(screen.getByTestId('server-clock')).toHaveTextContent('--:--:--')
  expect(getServerNow()).toBeNull()
  // 모르는 것을 고장으로 보이지 않는다.
  expect(screen.getByTestId('trader-chip')).toHaveTextContent('트레이더 확인 중')
  expect(screen.getByTestId('phase-chip')).toHaveTextContent('장 단계 확인 중')
})

it('trader_and_phase_chips', () => {
  renderShell()
  const at = '2026-12-23T00:10:02Z'
  const trader = screen.getByTestId.bind(null, 'trader-chip')
  const phase = screen.getByTestId.bind(null, 'phase-chip')
  setServerNow(at, { trader: aTickTrader(), phase: 'CONTINUOUS' })
  expect(trader()).toHaveTextContent('트레이더 정상')
  expect(trader()).toHaveClass('tone-good')
  expect(phase()).toHaveTextContent('정규장')
  setServerNow(at, { trader: aTickTrader({ status: 'down', age_s: 42, detail: 'stale' }), phase: null })
  expect(trader()).toHaveTextContent('트레이더 응답 없음 42초')
  expect(trader()).toHaveClass('tone-critical')
  expect(phase()).toHaveTextContent('캘린더 없음')
  expect(phase()).toHaveClass('tone-serious')
  // 신호는 오지만 온전하지 않은 것을 정상이라고 하지 않는다.
  setServerNow(at, { trader: aTickTrader({ status: 'degraded' }) })
  expect(trader()).toHaveTextContent('트레이더 저하')
  expect(trader()).toHaveClass('tone-warning')
  setServerNow(at, { trader: aTickTrader({ status: 'starting' }) })
  expect(trader()).toHaveTextContent('트레이더 시작 중')
  expect(trader()).toHaveClass('tone-info')
  setServerNow(at, { trader: aTickTrader({ status: 'down', age_s: 42, detail: 'sim_finished' }) })
  expect(trader()).toHaveTextContent('시뮬레이션 종료')
  expect(trader()).toHaveClass('tone-neutral')
})

it('stream_chip_phases', () => {
  renderShell()
  const rows: [StreamPhase, string, string][] = [
    ['connecting', '연결 중', 'tone-neutral'],
    ['live', '실시간', 'tone-good'],
    ['recovering', '재연결 중', 'tone-warning'],
    ['backoff', '재연결 중', 'tone-warning'],
    ['capped', '연결 한도', 'tone-serious'],
    ['expired', '끊김', 'tone-neutral'],
    ['stopped', '끊김', 'tone-neutral'],
    ['idle', '끊김', 'tone-neutral'],
  ]
  for (const [phase, label, tone] of rows) {
    setPhase(phase)
    const chip = screen.getByTestId('stream-chip')
    expect(chip, phase).toHaveTextContent(new RegExp(`^${label}$`))
    expect(chip, phase).toHaveClass(tone)
  }
})

it('approval_count_tones_and_opens_tray', async () => {
  const { stub, user, queryClient } = renderShell()
  const button = screen.getByTestId('approval-count')
  await waitFor(() => expect(button).toHaveTextContent('승인 0'))
  expect(button.className).not.toMatch(/tone-/)

  stub.set('GET /api/approvals', approvals(anApproval({ expires_at: '2026-12-23T00:15:00Z' })))
  await act(() => queryClient.invalidateQueries({ queryKey: ['approvals'] }))
  await waitFor(() => expect(button).toHaveTextContent('승인 1'))
  setServerNow('2026-12-23T00:14:29Z')
  expect(button).toHaveClass('tone-warning')
  // 다시 읽지 않아도 서버 시계가 흐르면 급해진다.
  setServerNow('2026-12-23T00:14:30Z')
  expect(button).toHaveClass('tone-critical')

  await user.click(button)
  expect(runtime.get().approvalTrayOpen).toBe(true)
})

// ── 배너 ────────────────────────────────────────────────────────────

it('banner_trader_down', () => {
  renderShell()
  // 첫 틱 전에는 생사를 모른다.
  expect(screen.queryByTestId('banner-trader-down')).not.toBeInTheDocument()
  setServerNow('2026-12-23T00:10:02Z', { trader: aTickTrader({ status: 'down', age_s: 40, detail: 'stale' }) })
  const banner = screen.getByTestId('banner-trader-down')
  expect(banner).toHaveTextContent('일시정지·긴급 정지는 대기열에 들어가고')
  expect(banner).toHaveAttribute('role', 'alert')
  // 다시 켜면 시작 중을 거쳐 돌아온다. 신호가 오는 동안에는 응답이 없다고 하지 않는다.
  for (const status of ['starting', 'degraded', 'ok'] as const) {
    setServerNow('2026-12-23T00:10:03Z', { trader: aTickTrader({ status: 'down', age_s: 41, detail: 'stale' }) })
    expect(screen.getByTestId('banner-trader-down')).toBeInTheDocument()
    setServerNow('2026-12-23T00:10:04Z', { trader: aTickTrader({ status }) })
    expect(screen.queryByTestId('banner-trader-down'), status).not.toBeInTheDocument()
  }
})

it('banner_sim_finished_replaces_trader_down', () => {
  renderShell()
  setServerNow('2026-12-23T06:40:00Z', { trader: aTickTrader({ status: 'down', age_s: 5, detail: 'sim_finished' }) })
  expect(screen.getByTestId('banner-sim-finished')).toHaveTextContent('시뮬레이션이 끝났습니다')
  expect(screen.getByTestId('banner-sim-finished')).toHaveAttribute('role', 'status')
  expect(screen.queryByTestId('banner-trader-down')).not.toBeInTheDocument()
})

it('banner_stream_down_after_delay', async () => {
  vi.useFakeTimers()
  // 서버가 준비되지 않아 스스로는 다시 붙지 못한다. 아래의 새 연결은 버튼이 연 것이다.
  const { user } = renderShell({ 'GET /readyz': apiError(503, 'shutting_down') })
  await settle()
  goLive()
  act(() => vi.advanceTimersByTime(1_000))
  // 재시도하며 단계가 오가도 처음 끊긴 때부터 잰다.
  for (const [phase, ms] of [['recovering', 4_000], ['backoff', 3_000], ['connecting', 2_999]] as const) {
    setPhase(phase)
    act(() => vi.advanceTimersByTime(ms))
    expect(screen.queryByTestId('banner-stream-down'), phase).not.toBeInTheDocument()
  }
  act(() => vi.advanceTimersByTime(SSE_DOWN_BANNER_AFTER_MS - 9_999))
  expect(screen.getByTestId('banner-stream-down')).toHaveTextContent('화면은 주기적으로 새로 고쳐집니다')

  await settle()
  const opened = FakeEventSource.instances.length
  await user.click(screen.getByRole('button', { name: '다시 연결' }))
  expect(FakeEventSource.instances).toHaveLength(opened + 1)
  goLive()
  expect(screen.queryByTestId('banner-stream-down')).not.toBeInTheDocument()
  // 다음에 끊기면 다시 처음부터 잰다.
  setPhase('recovering')
  expect(screen.queryByTestId('banner-stream-down')).not.toBeInTheDocument()
})

it('banner_capped_has_reconnect', async () => {
  vi.useFakeTimers()
  const { user } = renderShell()
  await settle()
  act(() => FakeEventSource.last().emit('bye', { reason: 'too_many_streams' }))
  const banner = screen.getByTestId('banner-stream-capped')
  expect(banner).toHaveTextContent('다른 탭을 닫고 다시 연결하세요')
  expect(banner).toHaveAttribute('role', 'alert')
  // 이유를 아는 끊김에 "끊겼습니다" 배너를 겹치지 않는다. 스스로 다시 붙지도 않으므로 버튼이 유일한 길이다.
  await act(() => vi.advanceTimersByTimeAsync(SSE_DOWN_BANNER_AFTER_MS * 6))
  expect(screen.queryByTestId('banner-stream-down')).not.toBeInTheDocument()
  expect(FakeEventSource.instances).toHaveLength(1)

  await user.click(within(banner).getByRole('button', { name: '다시 연결' }))
  expect(FakeEventSource.instances).toHaveLength(2)
  expect(screen.queryByTestId('banner-stream-capped')).not.toBeInTheDocument()
})

it('banner_session_expiry', async () => {
  vi.useFakeTimers({ now: new Date('2026-12-23T00:00:00Z') })
  renderShell({ 'GET /api/auth/session': { ...SESSION, expires_at: '2026-12-23T00:10:00Z' } })
  await settle()
  goLive()
  // 깨어날 때마다 다시 거는 타이머라 한 번씩 나눠 흘려보낸다.
  for (const ms of [60_000, 60_000, 60_000, 60_000, 59_999]) act(() => vi.advanceTimersByTime(ms))
  expect(screen.queryByTestId('banner-session-expiry')).not.toBeInTheDocument()
  act(() => vi.advanceTimersByTime(1))
  const banner = screen.getByTestId('banner-session-expiry')
  expect(banner).toHaveTextContent('세션이 5분 뒤 만료됩니다 — 만료되면 다시 로그인해야 합니다')
  expect(banner).toHaveAttribute('role', 'status')
  for (const minutes of [4, 3, 2, 1]) {
    act(() => vi.advanceTimersByTime(60_000))
    expect(banner).toHaveTextContent(`세션이 ${minutes}분 뒤 만료됩니다`)
  }
  act(() => vi.advanceTimersByTime(59_999))
  expect(banner).toHaveTextContent('1분 뒤')
  act(() => vi.advanceTimersByTime(1))
  expect(screen.queryByTestId('banner-session-expiry')).not.toBeInTheDocument()
})

it('session_expiry_is_noticed_after_sleep', async () => {
  // 노트북이 잠든 동안 벽시계는 가지만 타이머는 멈춰 있다.
  vi.useFakeTimers({ now: new Date('2026-12-23T00:00:00Z') })
  renderShell({ 'GET /api/auth/session': { ...SESSION, expires_at: '2026-12-23T12:00:00Z' } })
  await settle()
  goLive()
  vi.setSystemTime(new Date('2026-12-23T11:56:30Z'))
  act(() => vi.advanceTimersByTime(60_000))
  // 2분 30초가 남았다. 남은 분은 올려서 말한다.
  expect(screen.getByTestId('banner-session-expiry')).toHaveTextContent('세션이 3분 뒤 만료됩니다')
})

it('far_expiry_does_not_spin', async () => {
  // setTimeout은 약 24일을 넘으면 바로 울린다. 그대로 넘기면 끝없이 다시 건다.
  vi.useFakeTimers({ now: new Date('2026-12-23T00:00:00Z') })
  renderShell()
  await settle()
  const spy = vi.spyOn(globalThis, 'setTimeout')
  for (let i = 0; i < 20; i++) act(() => vi.advanceTimersByTime(5))
  expect(spy.mock.calls.length).toBeLessThan(5)
  expect(screen.queryByTestId('banner-session-expiry')).not.toBeInTheDocument()
})

it('lock_banner_disables_commands', async () => {
  const { user } = renderShell()
  await screen.findByText('실행 중')
  act(() => setLock('version_skew'))
  const banner = screen.getByTestId('banner-lock')
  expect(banner).toHaveTextContent('서버가 새 버전으로 바뀌었습니다')
  expect(banner).toHaveAttribute('role', 'alert')
  expect(screen.getByTestId('btn-pause')).toBeDisabled()
  expect(screen.getByTestId('btn-kill')).toBeDisabled()

  const reload = vi.fn()
  vi.stubGlobal('location', { ...window.location, reload })
  await user.click(within(banner).getByRole('button', { name: '새로 고침' }))
  expect(reload).toHaveBeenCalledOnce()
})

it('hello_from_another_build_locks', async () => {
  renderShell()
  await screen.findByText('실행 중')
  act(() => {
    FakeEventSource.last().emitOpen()
    FakeEventSource.last().emit('hello', helloOf({ build_id: 'other' }))
  })
  expect(screen.getByTestId('banner-lock')).toBeInTheDocument()
})

// ── 토스트 ──────────────────────────────────────────────────────────

it('toaster_max_visible_and_autoclose', async () => {
  vi.useFakeTimers()
  renderShell()
  await settle()
  act(() => {
    for (let i = 1; i <= TOAST_MAX_VISIBLE + 1; i++) pushToast({ tone: 'info', title: `알림 ${i}` })
  })
  const titles = () => screen.queryAllByTestId('toast').map((el) => el.querySelector('p')?.textContent)
  expect(titles()).toEqual(['알림 2', '알림 3', '알림 4', '알림 5'])

  act(() => {
    pushToast({ tone: 'warning', title: '주의' })
    pushToast({ tone: 'critical', title: '위험' })
  })
  act(() => vi.advanceTimersByTime(TOAST_INFO_MS))
  // 가려져 있던 `알림 1`도 함께 사라진다. 뒤늦게 나타나지 않는다.
  expect(titles()).toEqual(['주의', '위험'])
  act(() => vi.advanceTimersByTime(TOAST_WARN_MS - TOAST_INFO_MS))
  expect(titles()).toEqual(['위험'])
  act(() => vi.advanceTimersByTime(600_000))
  expect(titles()).toEqual(['위험'])
})

it('toast_roles_count_and_close', async () => {
  const { user } = renderShell()
  const region = screen.getByLabelText('알림')
  expect(region).toHaveAttribute('role', 'status')
  expect(region).toHaveAttribute('aria-live', 'polite')
  act(() => {
    pushToast({ tone: 'info', title: '알림', collapseKey: 'k', body: '본문', link: { label: '자세히', to: '/orders' } })
    pushToast({ tone: 'info', title: '알림', collapseKey: 'k' })
    pushToast({ tone: 'serious', title: '실패' })
  })
  const [first, second] = screen.getAllByTestId('toast')
  if (first === undefined || second === undefined) throw new Error('토스트가 둘 있어야 한다')
  expect(first).toHaveTextContent('알림×2본문자세히')
  expect(first).not.toHaveAttribute('role')
  expect(second).toHaveAttribute('role', 'alert')
  await user.click(within(second).getByRole('button', { name: '알림 닫기' }))
  expect(screen.getAllByTestId('toast')).toEqual([first])
  await user.click(within(first).getByRole('link', { name: '자세히' }))
  expect(await screen.findByText('주문 본문')).toBeInTheDocument()
  expect(screen.queryByTestId('toast')).not.toBeInTheDocument()
})

it('toast_stays_while_pointed_at', async () => {
  vi.useFakeTimers()
  const { user } = renderShell()
  await settle()
  act(() => {
    pushToast({ tone: 'info', title: '읽는 중' })
  })
  const toast = screen.getByTestId('toast')
  await user.hover(toast)
  act(() => vi.advanceTimersByTime(TOAST_INFO_MS * 3))
  expect(toast).toBeInTheDocument()
  await user.unhover(toast)
  act(() => vi.advanceTimersByTime(TOAST_INFO_MS))
  expect(toast).not.toBeInTheDocument()
})

// ── 셸 ──────────────────────────────────────────────────────────────

it('shell_starts_and_stops_stream', () => {
  const { unmount } = renderShell()
  expect(FakeEventSource.instances).toHaveLength(1)
  const es = FakeEventSource.last()
  expect(es.url).toMatch(new RegExp(`^${API_BASE}/api/stream`))
  goLive()
  act(() => es.emit('tick', tickOf({ now: '2026-12-23T00:10:02Z' })))
  expect(screen.getByTestId('stream-chip')).toHaveTextContent('실시간')
  expect(screen.getByTestId('server-clock')).toHaveTextContent('09:10:02')
  unmount()
  expect(es.readyState).toBe(2)
  expect(FakeEventSource.instances).toHaveLength(1)
})

it('session_expired_bye_signs_out', async () => {
  const { router, queryClient } = renderShell()
  await screen.findByText('실행 중')
  goLive()
  act(() => FakeEventSource.last().emit('bye', { reason: 'session_expired' }))
  await waitFor(() => expect(queryClient.getQueryData(['auth', 'session'])).toBeNull())
  // 앞사람의 데이터가 캐시에 남지 않는다.
  expect(queryClient.getQueryData(['control', 'state'])).toBeUndefined()
  expect(router.state.location.pathname).toBe('/')
})

it('logout_is_quiet_although_the_stream_ends_first', async () => {
  const stub = stubApi({
    ...SHELL_API,
    'POST /api/auth/logout': () => {
      // 서버는 세션을 폐기하고 그 스트림을 닫은 다음에 답한다(api.md 7.5절).
      act(() => FakeEventSource.last().emit('bye', { reason: 'session_expired' }))
      return { ok: true }
    },
  })
  const { user } = renderRoutes(
    [
      { path: '/login', Component: LoginPage },
      { path: '/', Component: Protected, children: [{ index: true, Component: () => <h1>개요 본문</h1> }] },
    ],
    ['/'],
  )
  await screen.findByText('실행 중')
  goLive()
  await user.click(screen.getByTestId('btn-logout'))
  expect(await screen.findByTestId('login-form')).toBeInTheDocument()
  expect(stub.callsTo('POST /api/auth/logout')).toHaveLength(1)
  // 스스로 나간 사람에게 세션이 만료됐다고 하지 않는다.
  expect(screen.queryByText(/다시 로그인하세요/)).not.toBeInTheDocument()
})

it('present_view_hides_chrome_and_sets_theme', async () => {
  const root = document.documentElement
  const { router } = renderShell({}, '/orders?view=present')
  expect(screen.getByText('주문 본문')).toBeInTheDocument()
  for (const id of ['mode-banner', 'state-badge', 'btn-kill', 'nav-overview']) {
    expect(screen.queryByTestId(id), id).not.toBeInTheDocument()
  }
  expect(screen.queryByLabelText('알림')).not.toBeInTheDocument()
  expect(root).toHaveClass('theme-light')
  // 화면이 낡지 않도록 스트림은 이어지고, 버전이 어긋나면 여기서도 알린다.
  expect(FakeEventSource.instances).toHaveLength(1)
  act(() => setLock('version_skew'))
  expect(screen.getByTestId('banner-lock')).toBeInTheDocument()

  await act(() => router.navigate('/orders'))
  expect(screen.getByTestId('mode-banner')).toBeInTheDocument()
  expect(root).not.toHaveClass('theme-light')
  expect(FakeEventSource.instances).toHaveLength(1)
  await screen.findByText('실행 중')
})

it('theme_toggle_repaints_page', async () => {
  const root = document.documentElement
  const mounted = vi.fn()
  const Page = () => {
    // 캔버스 차트처럼 만들어질 때의 토큰을 읽는다.
    mounted(root.classList.contains('theme-light'))
    return <h1>차트 화면</h1>
  }
  stubApi(SHELL_API)
  const { user, router } = renderRoutes(
    [{ path: '/', Component: AppShell, children: [{ index: true, Component: Page }] }],
    ['/'],
  )
  await screen.findByText('실행 중')
  const before = screen.getByText('차트 화면')
  expect(mounted).toHaveBeenLastCalledWith(false)
  await user.click(screen.getByRole('button', { name: '밝은 화면' }))
  expect(root).toHaveClass('theme-light')
  expect(screen.getByText('차트 화면')).not.toBe(before)
  expect(mounted).toHaveBeenLastCalledWith(true)
  // 발표용 보기에 다녀와도 고른 밝기로 돌아온다.
  await act(() => router.navigate('/?view=present'))
  await act(() => router.navigate('/'))
  expect(root).toHaveClass('theme-light')
  await user.click(screen.getByRole('button', { name: '어두운 화면' }))
  expect(root).not.toHaveClass('theme-light')
})

it('route_change_moves_focus_and_title', async () => {
  const { user, router } = renderShell()
  await screen.findByText('실행 중')
  const main = screen.getByRole('main')
  expect(document.title).toBe('개요 · 키움 에이전트 운영')
  // 처음 열었을 때는 건너뛰기 링크부터 시작하도록 포커스를 건드리지 않는다.
  expect(main).not.toHaveFocus()

  main.scrollTop = 300
  await user.click(screen.getByTestId('nav-orders'))
  expect(await screen.findByText('주문 본문')).toBeInTheDocument()
  expect(main).toHaveFocus()
  expect(main.scrollTop).toBe(0)
  expect(document.title).toBe('주문·체결 · 키움 에이전트 운영')

  // 목록에서 한 건을 열면 본문이 통째로 상세로 바뀐다. 목록을 내려 보던 자리에서 시작하면 안 된다.
  screen.getByTestId('nav-orders').focus()
  main.scrollTop = 120
  await act(() => router.navigate('/orders/int:1'))
  expect(main).toHaveFocus()
  expect(main.scrollTop).toBe(0)
  expect(document.title).toBe('주문·체결 · 키움 에이전트 운영')
})

it('back_returns_to_the_place_in_the_list', async () => {
  const { user, router } = renderShell({}, '/orders')
  await screen.findByText('실행 중')
  const main = screen.getByRole('main')
  fireEvent.scroll(main, { target: { scrollTop: 120 } })
  // 탭·필터만 바뀌는 것은 같은 화면이다. 자리도 포커스도 빼앗지 않는다.
  screen.getByTestId('btn-kill').focus()
  await act(() => router.navigate('/orders?tab=fills', { replace: true }))
  expect(main.scrollTop).toBe(120)
  expect(screen.getByTestId('btn-kill')).toHaveFocus()

  const openAndReturn = async () => {
    await act(() => router.navigate('/orders/int:1'))
    expect(main.scrollTop).toBe(0)
    await act(() => router.navigate(-1))
    await waitFor(() => expect(router.state.location.search).toBe('?tab=fills'))
  }
  // 탭을 바꾼 뒤 움직이지 않았어도 떠난 자리로 돌아온다.
  await openAndReturn()
  expect(main.scrollTop).toBe(120)
  expect(main).toHaveFocus()
  fireEvent.scroll(main, { target: { scrollTop: 240 } })
  await openAndReturn()
  expect(main.scrollTop).toBe(240)

  // 메뉴로 다시 들어가는 것은 되돌아가는 것이 아니다. 처음부터 본다.
  await user.click(screen.getByTestId('nav-risk'))
  await user.click(screen.getByTestId('nav-orders'))
  expect(await screen.findByText('주문 본문')).toBeInTheDocument()
  expect(main.scrollTop).toBe(0)
})

it('skip_link_is_first_and_focuses_main', async () => {
  const { user, router } = renderShell()
  await user.tab()
  expect(screen.getByRole('link', { name: '본문으로 건너뛰기' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('main')).toHaveFocus()
  expect(router.state.location.hash).toBe('')
  await screen.findByText('실행 중')
})

it('landmarks_and_build_id', () => {
  setBootMeta({ ...META, build_id: '0123456789abcdef' })
  renderShell()
  expect(screen.getByRole('banner')).toContainElement(screen.getByTestId('mode-banner'))
  const nav = screen.getByRole('navigation', { name: '주 메뉴' })
  expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual(NAV_ITEMS.map((i) => i.label))
  expect(within(nav).getByRole('link', { name: '개요' })).toHaveAttribute('aria-current', 'page')
  expect(within(nav).getByRole('link', { name: '주문·체결' })).not.toHaveAttribute('aria-current')
  expect(screen.getByText('0123456')).toBeInTheDocument()
})

it('busy_while_next_page_loads', async () => {
  let arrive: (page: ComponentType) => void = () => {}
  const slow = new Promise<ComponentType>((resolve) => {
    arrive = resolve
  })
  stubApi(SHELL_API)
  const { user } = renderRoutes(
    [
      {
        path: '/',
        Component: AppShell,
        children: [
          { index: true, Component: () => <h1>개요 본문</h1> },
          { path: 'risk', ...lazyScreen(() => slow) } as RouteObject,
        ],
      },
    ],
    ['/'],
  )
  await screen.findByText('실행 중')
  const main = screen.getByRole('main')
  expect(main).not.toHaveAttribute('aria-busy')
  await user.click(screen.getByTestId('nav-risk'))
  // 다음 화면이 올 때까지 앞 화면이 남는다.
  await waitFor(() => expect(main).toHaveAttribute('aria-busy', 'true'))
  expect(screen.getByText('개요 본문')).toBeInTheDocument()
  arrive(() => <h1>리스크 본문</h1>)
  expect(await screen.findByText('리스크 본문')).toBeInTheDocument()
  expect(main).not.toHaveAttribute('aria-busy')
})

it('route_error_chunk_failure_message', async () => {
  allowConsoleError()
  stubApi(SHELL_API)
  const messages = [
    'Failed to fetch dynamically imported module: https://x/assets/market-1.js',
    'error loading dynamically imported module: https://x/assets/market-1.js',
    'Importing a module script failed.',
    'Unable to preload CSS for /assets/market-1.css',
  ]
  for (const message of messages) {
    const { unmount } = renderRoutes(
      [
        {
          path: '/',
          Component: AppShell,
          children: [{ index: true, ...lazyScreen(() => Promise.reject(new TypeError(message))) } as RouteObject],
        },
      ],
      ['/'],
    )
    expect(await screen.findByTestId('route-error'), message).toHaveTextContent('새 버전이 배포됐을 수 있습니다')
    expect(screen.getByRole('button', { name: '새로 고침' })).toBeInTheDocument()
    expect(screen.getByTestId('btn-kill')).toBeInTheDocument()
    unmount()
  }
})

it('route_error_retry_draws_again', async () => {
  allowConsoleError()
  let broken = true
  const Page = () => {
    if (broken) throw new Error('값의 모양이 다르다')
    return <h1>되살아난 화면</h1>
  }
  stubApi(SHELL_API)
  const { user } = renderRoutes(
    [{ path: '/', Component: AppShell, children: [{ index: true, Component: Page, ErrorBoundary: RouteError }] }],
    ['/'],
  )
  const error = await screen.findByTestId('route-error')
  expect(error).toHaveTextContent('화면을 그리는 중 문제가 생겼습니다')
  expect(error).toHaveTextContent('값의 모양이 다르다')
  expect(error).not.toHaveTextContent('새 버전')
  broken = false
  await user.click(within(error).getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByText('되살아난 화면')).toBeInTheDocument()
})

it('halted_announced_once', async () => {
  const { stub, queryClient } = renderShell()
  await screen.findByText('실행 중')
  const heard = () =>
    screen
      .getAllByRole('alert')
      .map((el) => el.textContent)
      .filter((t) => t !== '')
  expect(heard()).toEqual([])

  const change = async (over: Partial<Schemas['ControlStateOut']>) => {
    stub.set('GET /api/control/state', aControlState(over))
    await act(() => queryClient.invalidateQueries({ queryKey: ['control', 'state'] }))
  }
  await change({ state: 'HALTED', version: 4, reasons: [aReason('daily_loss', 'HALTED')] })
  await waitFor(() => expect(heard()).toEqual(['거래 상태: 자동 중단']))
  const region = screen.getAllByRole('alert').find((el) => el.textContent !== '')
  if (region === undefined) throw new Error('알림 영역이 있어야 한다')

  // 같은 상태에서 사유나 버전만 바뀌거나 틱이 와도 다시 말하지 않는다.
  const changes: MutationRecord[] = []
  const observer = new MutationObserver((records) => changes.push(...records))
  observer.observe(region, { childList: true, characterData: true, subtree: true })
  await change({ state: 'HALTED', version: 5, reasons: [aReason('drawdown', 'HALTED')] })
  await screen.findByText('낙폭 한도')
  setServerNow('2026-12-23T00:10:02Z', { trading_state: { state: 'HALTED', version: 5 } })
  expect(changes).toEqual([])

  await change({ state: 'KILLED', version: 6, allowed_actions: ['reset'] })
  await waitFor(() => expect(heard()).toEqual(['거래 상태: 긴급 정지']))
  await change({ state: 'PAUSED', version: 7 })
  await waitFor(() => expect(heard()).toEqual([]))
  observer.disconnect()
})

it('halted_on_first_load_is_not_a_change', async () => {
  renderShell({ 'GET /api/control/state': aControlState({ state: 'HALTED' }) })
  await screen.findByText('자동 중단')
  expect(screen.getAllByRole('alert').map((el) => el.textContent)).toEqual([''])
})

it('logout_signs_out_or_says_why_not', async () => {
  const { stub, user, queryClient } = renderShell({ 'POST /api/auth/logout': apiError(503, 'ledger_unavailable') })
  await screen.findByText('실행 중')
  expect(screen.getByText(SESSION.username)).toBeInTheDocument()
  await user.click(screen.getByTestId('btn-logout'))
  expect(await screen.findByTestId('toast')).toHaveTextContent('로그아웃하지 못했습니다')
  expect(queryClient.getQueryData(['auth', 'session'])).toEqual(SESSION)

  stub.set('POST /api/auth/logout', { ok: true })
  await user.click(screen.getByTestId('btn-logout'))
  await waitFor(() => expect(queryClient.getQueryData(['auth', 'session'])).toBeNull())
})

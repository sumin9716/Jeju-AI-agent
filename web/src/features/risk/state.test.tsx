import { act, renderHook, screen, waitFor, within } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { qk } from '../../api/keys.ts'
import type { Schemas } from '../../lib/schema.ts'
import { useToasts } from '../../lib/toast.ts'
import { aCommandOut, aControlState, aPosition, aTickTrader } from '../../test/fixtures/entities.ts'
import { renderWithProviders, setServerNow } from '../../test/render.tsx'
import { apiError, reply, type StubReply, stubApi } from '../../test/stubApi.ts'
import { aReason } from './fixtures.ts'
import { TradingStateCard } from './TradingStateCard.tsx'

type Control = Schemas['ControlStateOut']

const STATE = 'GET /api/control/state'
const POSITIONS = 'GET /api/positions'
const post = (name: string) => `POST /api/control/${name}`
const TRACK = 'GET /api/commands/{id}'

const PAUSED = aControlState({
  state: 'PAUSED',
  prev_state: 'RUNNING',
  reasons: [aReason('operator', { state: 'PAUSED' })],
  permits_entries: false,
  allowed_actions: ['kill', 'resume', 'flatten'],
})
const HALTED = aControlState({
  state: 'HALTED',
  version: 8,
  prev_state: 'RUNNING',
  reasons: [
    aReason('drawdown'),
    aReason('order_path_fault', { blocks_exits: true, blocks_cancel: true }),
  ],
  permits_entries: false,
  permits_exits: false,
  permits_cancel: false,
  allowed_actions: ['kill', 'pause', 'reset'],
})

async function renderCard(control: Control, routes: Record<string, StubReply> = {}) {
  const stub = stubApi({ [STATE]: control, ...routes })
  const view = renderWithProviders(<TradingStateCard />)
  await screen.findByRole('list', { name: '지금 허용되는 주문' })
  /** 서버의 상태가 바뀐 뒤 화면이 다시 읽는다(실제로는 이벤트가 시킨다). */
  const change = async (next: Control) => {
    stub.set(STATE, next)
    void view.queryClient.invalidateQueries({ queryKey: qk.control.state })
    await waitFor(() => expect(view.queryClient.getQueryData(qk.control.state)).toEqual(next))
    await act(async () => {})
  }
  /** 스트림이 처음부터 다시 시작했다: 읽어 둔 것을 버리고 다시 읽는다. */
  const restart = async (next: StubReply) => {
    stub.set(STATE, next)
    await act(() => view.queryClient.resetQueries())
  }
  return { stub, change, restart, ...view }
}

const button = (name: string) => screen.getByRole('button', { name })
const dialog = () => screen.getByTestId('confirm-dialog')
const submit = () => screen.getByTestId('confirm-submit')
const nameInput = () => screen.getByTestId('confirm-input')
/** 한 번만 그려 두고 읽는다. `waitFor` 안에서 그리면 그것이 DOM을 바꿔 기다림이 끝나지 않는다. */
const watchToasts = () => renderHook(() => useToasts()).result

const succeeded = (type: Schemas['CommandOut']['type'], result: Schemas['CommandOut']['result']) =>
  aCommandOut({ type, result })

describe('거래 상태 카드', () => {
  it('state_card_reasons_flags_permits', async () => {
    await renderCard({
      ...HALTED,
      changed_by: 'system:risk',
      reasons: [
        aReason('daily_loss', { auto_release: 'next_trading_day' }),
        aReason('execution_fault', { blocks_exits: true }),
        aReason('order_path_fault', { blocks_exits: true, blocks_cancel: true }),
        aReason('operator', { state: 'PAUSED' }),
      ],
      permits_cancel: true,
    })
    // 상태 줄과 달리 이 화면의 머리글자다. 한 번만 크게 보인다.
    expect(screen.getByText('자동 중단', { selector: 'p' })).toHaveClass('text-hero')

    const permits = within(screen.getByRole('list', { name: '지금 허용되는 주문' })).getAllByRole('listitem')
    expect(permits.map((li) => li.textContent)).toEqual(['신규 진입막힘', '청산막힘', '취소허용'])
    // 청산이 막히면 손절도 나가지 않는다. 진입이 막힌 것과 같은 무게로 보이지 않는다.
    expect(permits[0]).toHaveClass('tone-warning')
    expect(permits[1]).toHaveClass('tone-critical')
    expect(permits[2]).toHaveClass('tone-good')

    const reasons = screen.getByRole('heading', { name: '멈춘 사유' }).nextElementSibling as HTMLElement
    expect(within(reasons).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      '일일 손실 한도자동 중단다음 거래일에 자동 해제',
      '실행 계층 장애자동 중단청산 차단수동 초기화 필요',
      '주문 경로 장애자동 중단청산 차단취소 차단수동 초기화 필요',
      '운영자 일시정지일시정지재개하면 풀림',
    ])

    const facts = screen.getByText('이전 상태').closest('dl')!
    expect(facts).toHaveTextContent('이전 상태실행 중')
    expect(facts).toHaveTextContent('바뀐 시각2026-12-23 09:01:00')
    expect(facts).toHaveTextContent('바꾼 주체system:risk')
  })

  it('auto_release_is_not_promised_when_it_will_not_happen', async () => {
    const auto = aReason('daily_loss', { auto_release: 'next_trading_day' })
    const { change } = await renderCard({ ...HALTED, reasons: [auto] })
    expect(screen.queryByText(/저절로 풀리지 않습니다/)).toBeNull()

    // 같은 조건의 사유끼리는 함께 풀린다.
    await change({ ...HALTED, version: 9, reasons: [auto, aReason('consecutive_losses', { auto_release: 'next_trading_day' })] })
    expect(screen.queryByText(/저절로 풀리지 않습니다/)).toBeNull()

    await change({ ...HALTED, version: 10, reasons: [auto, aReason('drawdown')] })
    expect(screen.getByText('사유가 섞여 있어 저절로 풀리지 않습니다 — 초기화해야 합니다')).toBeInTheDocument()

    await change({ ...HALTED, version: 11, state: 'KILLED', reasons: [auto, aReason('operator_kill', { state: 'KILLED' })] })
    expect(screen.getByText('긴급 정지는 저절로 풀리지 않습니다 — 초기화해야 합니다')).toBeInTheDocument()
  })

  it('fresh_ledger_has_no_state_row', async () => {
    await renderCard(
      aControlState({
        state: null,
        prev_state: null,
        version: 0,
        changed_at: null,
        changed_by: null,
        permits_entries: false,
        permits_exits: false,
        permits_cancel: false,
        allowed_actions: ['kill', 'pause'],
      }),
    )
    expect(screen.getByText('상태 없음')).toBeInTheDocument()
    // 아직 시작하지 않은 것이지 손절이 막힌 사고가 아니다.
    for (const li of within(screen.getByRole('list', { name: '지금 허용되는 주문' })).getAllByRole('listitem')) {
      expect(li).toHaveTextContent('막힘')
      expect(li).toHaveClass('tone-neutral')
    }
    expect(screen.queryByRole('heading', { name: '멈춘 사유' })).toBeNull()
    expect(screen.getByTestId('btn-resume')).toHaveAccessibleDescription('지금 상태: 상태 없음')
  })

  it('buttons_follow_allowed_actions', async () => {
    const { change } = await renderCard(aControlState())
    const NAMES = {
      pause: '일시정지',
      resume: '재개',
      reset: '초기화',
      flatten: '전량 청산',
      kill: '긴급 정지',
    } satisfies Record<Schemas['ControlAction'], string>
    const actions = Object.keys(NAMES) as Schemas['ControlAction'][]
    const rows: Schemas['ControlAction'][][] = [['kill', 'pause', 'flatten'], ['resume'], ['reset'], [], [...actions]]
    for (const [i, allowed_actions] of rows.entries()) {
      // 상태의 이름은 그대로 두고 허락만 바꾼다. 버튼이 상태에서 스스로 짐작하면 여기서 드러난다.
      await change(aControlState({ version: 10 + i, allowed_actions }))
      for (const action of actions) {
        const target = button(NAMES[action])
        if (allowed_actions.includes(action)) {
          expect(target, `${action} in ${allowed_actions}`).toBeEnabled()
        } else {
          expect(target, `${action} not in ${allowed_actions}`).toBeDisabled()
          expect(target).toHaveAccessibleDescription('지금 상태: 실행 중')
        }
      }
    }
    // 고정된 시험 식별자. 상태 줄이 쓰는 것과 겹치지 않는다.
    expect([button('재개'), button('초기화'), button('전량 청산')].map((b) => b.dataset.testid)).toEqual([
      'btn-resume',
      'btn-reset',
      'btn-flatten',
    ])
    expect(button('긴급 정지')).not.toHaveAttribute('data-testid')
    expect(button('일시정지')).not.toHaveAttribute('data-testid')
  })

  it('killed_button_says_so', async () => {
    await renderCard({ ...HALTED, state: 'KILLED', allowed_actions: ['reset'] })
    expect(button('긴급 정지됨')).toBeDisabled()
  })

  it('stopping_works_without_knowing_the_state', async () => {
    const stub = stubApi({ [STATE]: apiError(503, 'ledger_unavailable') })
    const { user, queryClient } = renderWithProviders(<TradingStateCard />)
    await screen.findByTestId('query-error')
    // 멈추는 쪽은 서버가 어느 상태에서든 받는다. 조회가 안 된다고 정지 버튼까지 잃으면 안 된다.
    expect(button('일시정지')).toBeEnabled()
    expect(button('긴급 정지')).toBeEnabled()
    for (const name of ['재개', '초기화', '전량 청산']) {
      expect(button(name)).toBeDisabled()
      expect(button(name)).toHaveAccessibleDescription('거래 상태를 아직 모릅니다')
    }

    // 한 번 읽은 뒤에 실패해도 마찬가지다. 화면의 허락은 이미 옛것이다.
    stub.set(STATE, aControlState({ allowed_actions: [] }))
    await user.click(screen.getByRole('button', { name: /다시/ }))
    await waitFor(() => expect(button('긴급 정지')).toBeDisabled())
    stub.set(STATE, apiError(503, 'ledger_unavailable'))
    void queryClient.invalidateQueries({ queryKey: qk.control.state })
    await screen.findByText('갱신 실패')
    expect(button('일시정지')).toBeEnabled()
    expect(button('긴급 정지')).toBeEnabled()
    expect(button('재개')).toBeDisabled()
  })

  it('opening_side_blocked_while_trader_is_down', async () => {
    await renderCard({ ...HALTED, allowed_actions: ['kill', 'pause', 'resume', 'reset', 'flatten'] })
    setServerNow('2026-12-23T00:10:00Z', { trader: aTickTrader({ status: 'down', age_s: 60 }) })
    for (const name of ['재개', '초기화']) {
      expect(button(name)).toBeDisabled()
      expect(button(name)).toHaveAccessibleDescription('트레이더 응답 없음')
    }
    for (const name of ['일시정지', '긴급 정지', '전량 청산']) expect(button(name)).toBeEnabled()
  })
})

describe('멈추기', () => {
  it('pause_goes_out_at_once', async () => {
    const { stub, user } = await renderCard(aControlState(), {
      [post('pause')]: succeeded('trading.pause', { state: 'PAUSED' }),
    })
    await user.click(button('일시정지'))
    expect(screen.queryByTestId('confirm-dialog')).toBeNull()
    expect(stub.callsTo(post('pause')).map((c) => c.body)).toEqual([{ expect: { profile: 'sim-live' } }])
  })

  it('kill_confirms_once_without_typing', async () => {
    const { stub, user } = await renderCard(aControlState(), {
      [post('kill')]: succeeded('trading.kill', { state: 'KILLED', cancel_requested: 1, cancel_confirmed: 1 }),
    })
    await user.click(button('긴급 정지'))
    expect(dialog()).toHaveTextContent('손절·익절도 멈춥니다')
    expect(dialog()).toHaveTextContent('보유 종목은 팔지 않습니다')
    expect(screen.queryByTestId('confirm-input')).toBeNull()
    expect(stub.callsTo(post('kill'))).toHaveLength(0)
    await user.click(submit())
    expect(stub.callsTo(post('kill')).map((c) => c.body)).toEqual([{ expect: { profile: 'sim-live' } }])
  })
})

describe('재개', () => {
  it('resume_needs_typed_profile_and_version', async () => {
    const { stub, user } = await renderCard(PAUSED, {
      [post('resume')]: succeeded('trading.resume', { state: 'RUNNING' }),
    })
    await user.click(screen.getByTestId('btn-resume'))
    expect(dialog()).toHaveTextContent('거래 상태를 실행 중으로 바꿉니다 — 에이전트가 신규 진입 주문을 낼 수 있습니다')
    // 지금 어떤 서버에 어떤 모드로 붙어 있는지 확인하고 연다.
    expect(dialog()).toHaveTextContent('시뮬레이터')
    expect(submit()).toBeDisabled()
    await user.type(nameInput(), 'sim-liv')
    expect(submit()).toBeDisabled()
    await user.type(nameInput(), 'e')
    expect(submit()).toBeEnabled()
    await user.click(submit())
    expect(stub.callsTo(post('resume')).map((c) => c.body)).toEqual([
      { expect: { profile: 'sim-live', version: 3 }, confirm_profile: 'sim-live' },
    ])
  })

  it('resume_reconfirms_on_version_change', async () => {
    const { stub, user, change } = await renderCard(PAUSED, {
      [post('resume')]: succeeded('trading.resume', { state: 'RUNNING' }),
    })
    await user.click(screen.getByTestId('btn-resume'))
    await user.type(nameInput(), 'sim-live')
    expect(submit()).toBeEnabled()

    // 확인하는 사이 상태가 바뀌었다. 옛 상태를 보고 친 이름으로 새 상태를 열지 않는다.
    await change({ ...PAUSED, version: 4 })
    expect(dialog()).toHaveTextContent('그 사이 내용이 바뀌었습니다. 다시 확인하세요')
    expect(nameInput()).toHaveValue('')
    expect(submit()).toBeDisabled()

    await user.type(nameInput(), 'sim-live')
    await user.click(submit())
    expect(stub.callsTo(post('resume')).map((c) => (c.body as { expect: unknown }).expect)).toEqual([
      { profile: 'sim-live', version: 4 },
    ])
  })

  it('resume_waits_while_the_state_is_unknown', async () => {
    const { stub, user, restart } = await renderCard(PAUSED, {
      [post('resume')]: succeeded('trading.resume', { state: 'RUNNING' }),
    })
    await user.click(screen.getByTestId('btn-resume'))
    // API가 다시 뜨는 중이라 상태를 읽지 못한다. 버전 없이 보내면 접수도, 다시 보내기도 되지 않는 요청이 남는다.
    await restart(apiError(503, 'ledger_unavailable'))
    await waitFor(() => expect(dialog()).toHaveTextContent('거래 상태를 아직 모릅니다'))
    await user.type(nameInput(), 'sim-live')
    expect(submit()).toBeDisabled()

    await restart(PAUSED)
    await waitFor(() => expect(dialog()).not.toHaveTextContent('거래 상태를 아직 모릅니다'))
    await user.type(nameInput(), 'sim-live')
    await user.click(submit())
    expect(stub.callsTo(post('resume')).map((c) => (c.body as { expect: unknown }).expect)).toEqual([
      { profile: 'sim-live', version: 3 },
    ])
  })

  it('halted_while_open_cannot_be_resumed', async () => {
    const { stub, user, change } = await renderCard(PAUSED)
    await user.click(screen.getByTestId('btn-resume'))
    await change(HALTED)
    // 이름만 다시 묻고 보내면 거절된다. 무엇을 먼저 해야 하는지 말한다.
    expect(dialog()).toHaveTextContent('지금 상태: 자동 중단 — 먼저 초기화해야 합니다')
    await user.type(nameInput(), 'sim-live')
    expect(submit()).toBeDisabled()
    expect(stub.callsTo(post('resume'))).toHaveLength(0)
  })

  it('resume_reads_true_after_its_own_success', async () => {
    const { stub, user, queryClient } = await renderCard(PAUSED, {
      [post('resume')]: succeeded('trading.resume', { state: 'RUNNING' }),
    })
    await user.click(screen.getByTestId('btn-resume'))
    await user.type(nameInput(), 'sim-live')
    stub.set(STATE, aControlState({ version: 4 }))
    await user.click(submit())
    await waitFor(() => expect(queryClient.getQueryData<Control>(qk.control.state)?.version).toBe(4))
    expect(await within(dialog()).findByText('지금 상태: 실행 중')).toBeInTheDocument()
    expect(screen.getByTestId('command-result')).toHaveTextContent('실행 중')
  })

  it('prod_resume_shows_real_money_mode', async () => {
    const stub = stubApi({ [STATE]: PAUSED })
    const { user } = renderWithProviders(<TradingStateCard />, {
      meta: { env: 'prod', trading_mode: 'live', profile: 'prod-live' },
    })
    await user.click(await screen.findByTestId('btn-resume'))
    expect(dialog()).toHaveTextContent('실전')
    expect(submit()).toHaveClass('btn-danger')
    // 이름도 그 서버의 것이라야 한다.
    await user.type(nameInput(), 'sim-live')
    expect(submit()).toBeDisabled()
    expect(stub.callsTo(post('resume'))).toHaveLength(0)
  })
})

describe('초기화', () => {
  const ack = (label: string) => screen.getByRole('checkbox', { name: `${label} — 확인했습니다` })
  const open = async (user: UserEvent) => {
    await user.click(screen.getByTestId('btn-reset'))
    await user.type(nameInput(), 'sim-live')
  }

  it('reset_needs_all_acks', async () => {
    const { stub, user } = await renderCard(HALTED)
    await open(user)
    expect(dialog()).toHaveTextContent(
      '초기화하면 일시정지(운영자) 상태가 됩니다. 거래를 다시 시작하려면 재개를 따로 해야 합니다',
    )
    expect(submit()).toBeDisabled()
    await user.click(ack('낙폭 한도'))
    expect(submit()).toBeDisabled()
    await user.click(ack('주문 경로 장애'))
    expect(submit()).toBeEnabled()
    // 확인을 거두면 다시 보낼 수 없다.
    await user.click(ack('낙폭 한도'))
    expect(submit()).toBeDisabled()
    expect(stub.callsTo(post('reset'))).toHaveLength(0)
  })

  it('reset_needs_typed_profile_too', async () => {
    const { user } = await renderCard(HALTED)
    await user.click(screen.getByTestId('btn-reset'))
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    expect(submit()).toBeDisabled()
    await user.type(nameInput(), 'sim-live')
    expect(submit()).toBeEnabled()
  })

  it('reset_sends_ack_reasons', async () => {
    const { stub, user } = await renderCard(HALTED, { [post('reset')]: succeeded('trading.reset', { state: 'PAUSED' }) })
    await open(user)
    // 누른 순서와 상관없이 서버가 준 사유 전부를 보낸다.
    await user.click(ack('주문 경로 장애'))
    await user.click(ack('낙폭 한도'))
    await user.click(submit())
    expect(stub.callsTo(post('reset')).map((c) => c.body)).toEqual([
      {
        expect: { profile: 'sim-live', version: 8 },
        ack_reasons: ['drawdown', 'order_path_fault'],
        confirm_profile: 'sim-live',
      },
    ])
  })

  it('new_reason_restarts_acknowledgement', async () => {
    const { stub, user, change } = await renderCard(HALTED, {
      [post('reset')]: succeeded('trading.reset', { state: 'PAUSED' }),
    })
    await open(user)
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    expect(submit()).toBeEnabled()

    await change({ ...HALTED, version: 9, reasons: [...HALTED.reasons, aReason('ledger_fault')] })
    expect(dialog()).toHaveTextContent('그 사이 내용이 바뀌었습니다. 다시 확인하세요')
    expect(screen.getAllByRole('checkbox').map((box) => (box as HTMLInputElement).checked)).toEqual([false, false, false])
    await user.type(nameInput(), 'sim-live')
    await user.click(ack('낙폭 한도'))
    await user.click(ack('주문 경로 장애'))
    expect(submit()).toBeDisabled()
    await user.click(ack('원장 장애'))
    await user.click(submit())
    expect(stub.callsTo(post('reset')).map((c) => c.body)).toEqual([
      expect.objectContaining({
        expect: { profile: 'sim-live', version: 9 },
        ack_reasons: ['drawdown', 'order_path_fault', 'ledger_fault'],
      }),
    ])
  })

  it('state_released_while_open_cannot_be_reset', async () => {
    const { user, change } = await renderCard(HALTED)
    await open(user)
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    // 사유가 없는 상태에서는 확인할 것도 없다. 빈 목록이 "전부 확인"이 되면 안 된다.
    await change({ ...PAUSED, version: 9, reasons: [] })
    expect(dialog()).toHaveTextContent('지금 상태: 일시정지 — 초기화할 것이 남아 있지 않습니다')
    await user.type(nameInput(), 'sim-live')
    expect(submit()).toBeDisabled()
  })

  it('reset_reads_true_after_its_own_success', async () => {
    const { stub, user, queryClient } = await renderCard(HALTED, {
      [post('reset')]: succeeded('trading.reset', { state: 'PAUSED' }),
    })
    await open(user)
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    stub.set(STATE, { ...PAUSED, version: 9 })
    await user.click(submit())
    await waitFor(() => expect(queryClient.getQueryData<Control>(qk.control.state)?.version).toBe(9))
    // 성공 문구 옆에서 초기화할 수 없다고 하지 않는다.
    expect(await within(dialog()).findByText(/^지금 상태: 일시정지/)).toBeInTheDocument()
    expect(screen.getByTestId('command-result')).toHaveTextContent('일시정지')
    expect(dialog()).not.toHaveTextContent('수 없습니다')
  })

  it('reset_in_flight_survives_a_stream_reset', async () => {
    const answers: ((value: unknown) => void)[] = []
    const { user, restart } = await renderCard(HALTED, {
      [post('reset')]: reply(202, aCommandOut({ type: 'trading.reset', status: 'pending', result: null })),
      [TRACK]: () => new Promise((resolve) => answers.push(resolve)),
    })
    await open(user)
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    await user.click(submit())
    await screen.findByTestId('command-progress')
    // 상태를 잠깐 모르게 됐다고 보낸 명령의 창까지 사라지거나 빈 양식으로 돌아오지 않는다.
    await restart(apiError(503, 'ledger_unavailable'))
    await waitFor(() => expect(dialog()).toHaveTextContent('거래 상태를 아직 모릅니다'))
    expect(screen.getByTestId('command-progress')).toBeInTheDocument()
    await act(async () => answers.shift()!(succeeded('trading.reset', { state: 'PAUSED' })))
    expect(await screen.findByTestId('command-result')).toHaveTextContent('일시정지')
  })
})

describe('전량 청산', () => {
  const two: Schemas['PositionList'] = {
    items: [aPosition(), aPosition({ position_id: 'pos:000660:1', symbol: '000660', name: '다라반도체', qty: 3, eval_krw: 540_000 })],
    next_cursor: null,
  }
  const done = succeeded('trading.flatten', { intent_ids: ['int:a', 'int:b'] })

  it('flatten_all_shows_targets_and_posts_scope', async () => {
    const { stub, user } = await renderCard(aControlState(), { [POSITIONS]: two, [post('flatten')]: done })
    await user.click(screen.getByTestId('btn-flatten'))
    expect(dialog()).toHaveTextContent('보유 수량 전부에 대해 청산 의도를 만듭니다 — 체결은 시장 상황에 달려 있습니다')
    const targets = await screen.findByRole('list', { name: '청산 대상' })
    expect(within(targets).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      expect.stringMatching(/^가나전자\s?00593010주715,000원$/),
      expect.stringMatching(/^다라반도체\s?0006603주540,000원$/),
    ])
    // 진입이 열려 있으면 판 것을 에이전트가 다시 살 수 있다.
    expect(dialog()).toHaveTextContent('신규 진입이 열려 있어 청산한 뒤에 다시 살 수 있습니다')
    await user.click(submit())
    expect(stub.callsTo(post('flatten')).map((c) => c.body)).toEqual([{ expect: { profile: 'sim-live' }, scope: 'all' }])
  })

  it('flatten_says_pending_orders_are_canceled_even_with_nothing_held', async () => {
    const { stub, user } = await renderCard(PAUSED, { [POSITIONS]: { items: [], next_cursor: null }, [post('flatten')]: done })
    await user.click(screen.getByTestId('btn-flatten'))
    await within(dialog()).findByText('보유 종목이 없습니다')
    // 팔 것이 없어도 하는 일이 있다. 그래서 막지 않고, 무엇을 하는지 적는다.
    expect(dialog()).toHaveTextContent('진입이나 판단 청산 주문이 나가 있으면 먼저 취소합니다')
    await user.click(submit())
    expect(stub.callsTo(post('flatten')).map((c) => c.body)).toEqual([{ expect: { profile: 'sim-live' }, scope: 'all' }])
  })

  it('flatten_symbol_scope_needs_symbol', async () => {
    const { stub, user } = await renderCard(PAUSED, { [POSITIONS]: two, [post('flatten')]: done })
    await user.click(screen.getByTestId('btn-flatten'))
    expect(dialog()).not.toHaveTextContent('신규 진입이 열려 있어')
    await screen.findByRole('list', { name: '청산 대상' })
    await user.click(screen.getByRole('radio', { name: '한 종목' }))
    expect(submit()).toBeDisabled()
    expect(screen.queryByRole('list', { name: '청산 대상' })).toBeNull()
    await user.selectOptions(screen.getByLabelText('종목'), '다라반도체 (000660)')
    expect(within(screen.getByRole('list', { name: '청산 대상' })).getAllByRole('listitem')).toHaveLength(1)
    await user.click(submit())
    expect(stub.callsTo(post('flatten')).map((c) => c.body)).toEqual([
      { expect: { profile: 'sim-live' }, scope: 'symbol', symbol: '000660' },
    ])
  })

  it('sold_symbol_must_be_chosen_again', async () => {
    const { stub, user, queryClient } = await renderCard(PAUSED, { [POSITIONS]: two })
    await user.click(screen.getByTestId('btn-flatten'))
    await screen.findByRole('list', { name: '청산 대상' })
    await user.click(screen.getByRole('radio', { name: '한 종목' }))
    await user.selectOptions(screen.getByLabelText('종목'), '000660')
    expect(submit()).toBeEnabled()
    stub.set(POSITIONS, { ...two, items: [two.items[0]!] })
    void queryClient.invalidateQueries({ queryKey: ['positions'] })
    await waitFor(() => expect(submit()).toBeDisabled())
    // 남은 종목이 대신 고른 것처럼 보이면 엉뚱한 것을 판다.
    expect(screen.getByLabelText('종목')).toHaveDisplayValue(/^000660 /)
    expect(screen.queryByRole('list', { name: '청산 대상' })).toBeNull()
    await user.selectOptions(screen.getByLabelText('종목'), '005930')
    expect(submit()).toBeEnabled()
  })

  it('flatten_all_works_without_the_list', async () => {
    const { stub, user } = await renderCard(aControlState(), {
      [POSITIONS]: apiError(503, 'ledger_unavailable'),
      [post('flatten')]: done,
    })
    await user.click(screen.getByTestId('btn-flatten'))
    await within(dialog()).findByTestId('query-error')
    await user.click(submit())
    expect(stub.callsTo(post('flatten'))).toHaveLength(1)
  })

  it('partial_flatten_is_not_reported_as_done', async () => {
    const { user } = await renderCard(aControlState(), {
      [POSITIONS]: two,
      [post('flatten')]: succeeded('trading.flatten', { intent_ids: ['int:a'], skipped: { '000660': 'symbol_blocked' } }),
    })
    const toasts = watchToasts()
    await user.click(screen.getByTestId('btn-flatten'))
    await screen.findByRole('list', { name: '청산 대상' })
    await user.click(submit())
    // 명령은 성공했지만 다 팔리는 것이 아니다. 알림은 하나이고, 사람이 닫을 때까지 남는다.
    await waitFor(() => expect(toasts.current).toHaveLength(1))
    const [toast] = toasts.current
    expect(toast).toMatchObject({ sticky: true, body: expect.stringContaining('000660') as string })
    expect(toast!.tone).not.toBe('good')
  })
})

import { act, fireEvent, renderHook, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { COMMAND_SUCCESS_CLOSE_MS } from '../config.ts'
import { setLock } from '../lib/runtime.ts'
import { createStore, useStore } from '../lib/store.ts'
import { useToasts } from '../lib/toast.ts'
import { aCommandOut, aTickTrader } from '../test/fixtures/entities.ts'
import { renderWithProviders, setServerNow } from '../test/render.tsx'
import { type ApiStub, apiError, reply, type StubReply, stubApi } from '../test/stubApi.ts'
import { CommandButton, type CommandButtonProps } from './CommandButton.tsx'
import { CommandDialog, type CommandDialogProps } from './CommandDialog.tsx'

const NOW = '2026-12-23T00:10:02Z'
const KILL = 'POST /api/control/kill'
const PAUSE = 'POST /api/control/pause'
const RESUME = 'POST /api/control/resume'
const SETTING = 'POST /api/settings/runtime/{key}'
const TRACK = 'GET /api/commands/{id}'
const NOTHING = { path: {}, body: {} }

const pending = aCommandOut({ status: 'pending', result: null, finished_at: null })
const paused = aCommandOut({ result: { state: 'PAUSED' } })
const killed = aCommandOut({
  type: 'trading.kill',
  result: { state: 'KILLED', cancel_requested: 3, cancel_confirmed: 3 },
})
const mismatch = apiError(422, 'validation_error', {
  fields: [{ loc: 'body.confirm_profile', type: 'confirm_mismatch' }],
})

/** 문서 밖에서 읽는다. 문서에 그리면 그 변화가 `waitFor`를 곧바로 다시 깨워, 실패해야 할 시험이 끝나지 않고 돈다. */
const toasts = () => renderHook(() => useToasts(), { container: document.createElement('div') }).result.current
const dialog = () => screen.queryByTestId('confirm-dialog')
const confirmButton = () => screen.getByTestId('confirm-submit')
const cancelButton = () => screen.getByTestId('confirm-cancel')
const nameInput = () => screen.getByTestId('confirm-input')

const keysOf = (stub: ApiStub, route: string) => stub.callsTo(route).map((c) => c.headers.get('Idempotency-Key'))

function heldReply() {
  let release!: (value: unknown) => void
  const promise = new Promise<unknown>((resolve) => {
    release = resolve
  })
  const answer: StubReply = () => promise
  return { answer, release: (value: unknown) => act(async () => release(value)) }
}

type Scope = 'ORDERS' | 'FULL'

function KillButton(props: Partial<CommandButtonProps<'trading.kill'>>) {
  return (
    <CommandButton
      type="trading.kill"
      input={NOTHING}
      variant="danger"
      danger
      lines={['미체결 주문을 모두 취소합니다', '신규 진입과 청산이 모두 멈춥니다']}
      {...props}
    />
  )
}

function ResumeButton(props: Partial<CommandButtonProps<'trading.resume'>>) {
  return <CommandButton type="trading.resume" input={{ ...NOTHING, expectVersion: 3 }} {...props} />
}

/** 양식이 있는 대화상자. 값과 버전은 화면이 갖고 있다. */
function SettingDialog(props: Partial<CommandDialogProps<'settings.set'>>) {
  const [value, setValue] = useState('5')
  return (
    <CommandDialog
      type="settings.set"
      open
      onClose={() => {}}
      input={{ path: { key: 'RISK_MAX_POSITIONS' }, body: { value: Number(value) }, expectVersion: 4 }}
      {...props}
    >
      <label>
        값 <input value={value} onChange={(e) => setValue(e.target.value)} />
      </label>
    </CommandDialog>
  )
}

afterEach(() => {
  vi.useRealTimers()
})

describe('확인 없이 보내는 버튼', () => {
  it('none_level_button_submits_on_click', async () => {
    const held = heldReply()
    const stub = stubApi({ [PAUSE]: held.answer })
    const onDone = vi.fn()
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} onDone={onDone} />)
    const button = screen.getByRole('button', { name: '일시정지' })
    await user.click(button)
    expect(dialog()).toBeNull()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(button).toBeDisabled()

    await held.release(paused)
    await waitFor(() => expect(button).toBeEnabled())
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ phase: 'succeeded', result: { state: 'PAUSED' } }))
    expect(toasts()).toMatchObject([{ tone: 'good', title: '일시정지 완료' }])

    // 다음 클릭은 새 명령이다.
    stub.set(PAUSE, paused)
    await user.click(button)
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(2))
    expect(new Set(keysOf(stub, PAUSE)).size).toBe(2)
  })

  it('input_function_is_read_on_click', async () => {
    const stub = stubApi({ [PAUSE]: paused })
    const input = vi.fn(() => ({ path: {}, body: { reason_text: '점검' } }))
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={input} />)
    expect(input).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button'))
    await waitFor(() => expect(stub.calls[0]?.body).toMatchObject({ reason_text: '점검' }))
  })

  it('none_level_refusal_toasts', async () => {
    const stub = stubApi({ [PAUSE]: apiError(422, 'validation_error') })
    const onDone = vi.fn()
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} onDone={onDone} />)
    const button = screen.getByRole('button', { name: '일시정지' })
    await user.click(button)
    await waitFor(() => expect(toasts()).toMatchObject([{ tone: 'serious', title: '일시정지: 입력값을 확인하세요' }]))
    // 거절된 명령은 이력에 없다.
    expect(toasts()[0]?.link).toBeUndefined()
    expect(onDone).not.toHaveBeenCalled()
    expect(button).toBeEnabled()
    await user.click(button)
    await waitFor(() => expect(keysOf(stub, PAUSE)).toHaveLength(2))
    expect(new Set(keysOf(stub, PAUSE)).size).toBe(2)
  })

  it('none_level_session_refusal_is_silent', async () => {
    const stub = stubApi({ [PAUSE]: apiError(401, 'unauthenticated') })
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} />)
    await user.click(screen.getByRole('button'))
    await waitFor(() => expect(stub.calls).toHaveLength(1))
    await waitFor(() => expect(screen.getByRole('button')).toBeEnabled())
    expect(toasts()).toEqual([])
  })

  it('none_level_unconfirmed_resends_same_request', async () => {
    const stub = stubApi({ [PAUSE]: () => Promise.reject(new TypeError('network')) })
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} ariaLabel="전체 정지" />)
    await user.click(screen.getByRole('button', { name: '전체 정지' }))
    const again = await screen.findByRole('button', { name: '같은 요청 다시 보내기' })
    expect(toasts()).toMatchObject([
      {
        title: '일시정지: 서버에 연결할 수 없습니다 — 요청이 접수됐는지 확인하지 못했습니다',
        link: { to: '/activity?tab=commands' },
      },
    ])
    stub.set(PAUSE, paused)
    await user.click(again)
    expect(await screen.findByRole('button', { name: '전체 정지' })).toBeEnabled()
    expect(new Set(keysOf(stub, PAUSE)).size).toBe(1)
    expect(stub.calls).toHaveLength(2)
  })

  it('unconfirmed_request_is_dropped_when_button_goes_off', async () => {
    const stub = stubApi({ [PAUSE]: () => Promise.reject(new TypeError('network')) })
    const off = createStore(false)
    function Host() {
      const disabled = useStore(off, (v) => v)
      return <CommandButton type="trading.pause" input={NOTHING} disabled={disabled} testId="btn" />
    }
    const { user } = renderWithProviders(<Host />)
    const button = screen.getByTestId('btn')
    await user.click(button)
    await waitFor(() => expect(button).toHaveAccessibleName('같은 요청 다시 보내기'))

    // 답은 못 받았지만 거래는 멈췄다. 누군가 재개한 뒤에 다시 누르는 것은 새 일시정지다.
    // 옛 키로 보내면 서버가 옛 결과를 돌려주어, 도는 거래를 멈췄다고 말하게 된다.
    act(() => off.set(true))
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleName('일시정지')
    act(() => off.set(false))
    expect(button).toHaveAccessibleName('일시정지')
    stub.set(PAUSE, paused)
    await user.click(button)
    await waitFor(() => expect(toasts().at(-1)).toMatchObject({ title: '일시정지 완료' }))
    expect(toasts().at(-1)?.body).toBe('거래 상태: 일시정지')
    expect(stub.calls).toHaveLength(2)
    expect(new Set(keysOf(stub, PAUSE)).size).toBe(2)
  })

  it('trader_outage_does_not_forget_unconfirmed_request', async () => {
    const RUN = 'POST /api/agent/run-now'
    const stub = stubApi({ [RUN]: apiError(500, 'internal_error') })
    const { user } = renderWithProviders(<CommandButton type="agent.run_now" input={NOTHING} testId="btn" />)
    const button = screen.getByTestId('btn')
    await user.click(button)
    await waitFor(() => expect(button).toHaveAccessibleName('같은 요청 다시 보내기'))

    // 트레이더가 잠깐 죽었다 살아났다고 앞 요청이 없던 일이 되지는 않는다. 새 키로 보내면 판단이 두 번 돈다.
    setServerNow(NOW, { trader: aTickTrader({ status: 'down' }) })
    expect(button).toBeDisabled()
    setServerNow(NOW, { trader: aTickTrader() })
    expect(button).toHaveAccessibleName('같은 요청 다시 보내기')
    await user.click(button)
    await waitFor(() => expect(stub.calls).toHaveLength(2))
    expect(new Set(keysOf(stub, RUN)).size).toBe(1)
  })

  it.each([
    ['값', (scope: Scope) => ({ path: {}, body: { scope } })],
    ['함수', (scope: Scope) => () => ({ path: {}, body: { scope } })],
  ])('changed_input_is_a_new_command: %s', async (_, inputOf) => {
    const RECONCILE = 'POST /api/system/reconcile/run'
    const stub = stubApi({ [RECONCILE]: apiError(500, 'internal_error') })
    const chosen = createStore<{ scope: Scope }>({ scope: 'ORDERS' })
    function Host() {
      const { scope } = useStore(chosen, (v) => v)
      return <CommandButton type="reconcile.run" input={inputOf(scope)} testId="btn" />
    }
    const { user } = renderWithProviders(<Host />)
    const button = screen.getByTestId('btn')
    await user.click(button)
    await waitFor(() => expect(button).toHaveAccessibleName('같은 요청 다시 보내기'))

    // 다시 그려져도 내용이 같으면 같은 요청이다. 다른 범위를 고르면 더는 아니다.
    act(() => chosen.set({ scope: 'ORDERS' }))
    expect(button).toHaveAccessibleName('같은 요청 다시 보내기')
    act(() => chosen.set({ scope: 'FULL' }))
    expect(button).toHaveAccessibleName('대사 실행')
    stub.set(RECONCILE, aCommandOut({ type: 'reconcile.run', result: { outcome: 'CLEAN', diffs: 0 } }))
    await user.click(button)
    await waitFor(() => expect(toasts().at(-1)).toMatchObject({ tone: 'good', title: '대사 실행 완료' }))
    expect(stub.calls.map((c) => c.body)).toMatchObject([{ scope: 'ORDERS' }, { scope: 'FULL' }])
    expect(new Set(keysOf(stub, RECONCILE)).size).toBe(2)
  })

  it('refusal_reaches_operator_who_left', async () => {
    const held = heldReply()
    stubApi({ [PAUSE]: held.answer })
    const { user, unmount } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} />)
    await user.click(screen.getByRole('button'))
    unmount()
    await held.release(apiError(500, 'internal_error'))
    await waitFor(() => expect(toasts()).toHaveLength(1))
    expect(toasts()[0]).toMatchObject({ tone: 'serious', link: { to: '/activity?tab=commands' } })
  })

  it('unconfirmed_button_warns_only_once', async () => {
    stubApi({ [PAUSE]: apiError(500, 'internal_error') })
    const { user, unmount } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} />)
    await user.click(screen.getByRole('button'))
    await waitFor(() => expect(toasts()).toHaveLength(1))
    unmount()
    expect(toasts()).toMatchObject([{ count: 1 }])
  })

  it('button_returns_when_result_is_lost', async () => {
    stubApi({ [PAUSE]: reply(202, pending), [TRACK]: apiError(404, 'not_found') })
    const onDone = vi.fn()
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} onDone={onDone} />)
    await user.click(screen.getByRole('button'))
    await waitFor(() => expect(toasts()).toMatchObject([{ tone: 'warning' }]))
    await waitFor(() => expect(screen.getByRole('button', { name: '일시정지' })).toBeEnabled())
    expect(onDone).not.toHaveBeenCalled()
  })
})

describe('확인 대화상자', () => {
  it('confirm_opens_dialog_focus_on_cancel', async () => {
    const stub = stubApi({ [KILL]: killed })
    const { user } = renderWithProviders(<KillButton testId="btn-kill" />)
    const opener = screen.getByTestId('btn-kill')
    await user.click(opener)
    const box = screen.getByRole('dialog', { name: '긴급 정지' })
    expect(within(box).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      '미체결 주문을 모두 취소합니다',
      '신규 진입과 청산이 모두 멈춥니다',
    ])
    expect(screen.queryByTestId('confirm-input')).toBeNull()
    expect(confirmButton()).toHaveClass('btn-danger')
    expect(cancelButton()).toHaveAccessibleName('취소')
    expect(cancelButton()).toHaveFocus()

    // 잘못 누른 엔터는 닫을 뿐이다.
    await user.keyboard('{Enter}')
    expect(dialog()).toBeNull()
    expect(opener).toHaveFocus()
    expect(stub.calls).toEqual([])

    await user.click(opener)
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-result')).toHaveTextContent(
      '긴급 정지됨 — 취소 요청 3건, 확인 3건',
    )
    expect(stub.calls).toHaveLength(1)
    expect(stub.calls[0]?.body).toEqual({ expect: { profile: 'sim-live' } })
  })

  it('type_profile_requires_exact_profile', async () => {
    const { user } = renderWithProviders(<ResumeButton />)
    await user.click(screen.getByRole('button', { name: '거래 재개' }))
    expect(screen.getByLabelText('프로필 이름 sim-live을(를) 입력하세요')).toBe(nameInput())
    expect(confirmButton()).toBeDisabled()
    for (const [typed, enabled] of [
      ['sim-liv', false],
      ['SIM-LIVE', false],
      ['sim-live!', false],
      ['mock-live', false],
      ['sim-live', true],
      ['  sim-live ', true],
    ] as const) {
      await user.clear(nameInput())
      await user.type(nameInput(), typed)
      expect(confirmButton().hasAttribute('disabled'), typed).toBe(!enabled)
    }
  })

  it('type_profile_sends_confirm_profile', async () => {
    const stub = stubApi({ [RESUME]: aCommandOut({ type: 'trading.resume', result: { state: 'RUNNING' } }) })
    const { user } = renderWithProviders(<ResumeButton />)
    await user.click(screen.getByRole('button', { name: '거래 재개' }))
    await user.type(nameInput(), ' sim-live ')
    await user.click(confirmButton())
    await screen.findByTestId('command-result')
    expect(stub.calls[0]?.body).toEqual({
      expect: { profile: 'sim-live', version: 3 },
      confirm_profile: 'sim-live',
    })
  })

  it('type_profile_mismatch_from_server_says_so', async () => {
    stubApi({ [RESUME]: mismatch })
    const { user } = renderWithProviders(<ResumeButton />)
    await user.click(screen.getByRole('button', { name: '거래 재개' }))
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-error')).toHaveTextContent('프로필 이름이 일치하지 않습니다')
  })

  it('level_prop_cannot_lower', async () => {
    const { user } = renderWithProviders(<ResumeButton level="confirm" />)
    await user.click(screen.getByRole('button', { name: '거래 재개' }))
    expect(nameInput()).toBeInTheDocument()
    expect(confirmButton()).toBeDisabled()
  })

  it.each([
    ['confirm', false],
    ['type_profile', true],
  ] as const)('level_prop_raises: %s', async (level, typed) => {
    const stub = stubApi({})
    const { user } = renderWithProviders(<CommandButton type="trading.pause" input={NOTHING} level={level} />)
    await user.click(screen.getByRole('button', { name: '일시정지' }))
    expect(dialog()).not.toBeNull()
    expect(screen.queryByTestId('confirm-input') !== null).toBe(typed)
    expect(stub.calls).toEqual([])
  })

  it('none_level_dialog_sends_without_name', async () => {
    const stub = stubApi({ 'POST /api/risk/blocks': aCommandOut({ type: 'symbol.block', result: { active: true } }) })
    const { user } = renderWithProviders(
      <CommandDialog
        type="symbol.block"
        open
        onClose={() => {}}
        input={{ path: {}, body: { symbol: '005930', scope: 'ENTRY' } }}
      />,
    )
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-result')).toHaveTextContent('차단 활성')
    expect(stub.calls[0]?.body).not.toHaveProperty('confirm_profile')
  })

  it('dialog_reads_input_function_only_while_open', async () => {
    const input = vi.fn(() => NOTHING)
    const { user } = renderWithProviders(<KillButton input={input} />)
    expect(input).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    expect(input).toHaveBeenCalled()
  })

  it('title_prop_names_dialog_but_not_button', () => {
    renderWithProviders(<SettingDialog title="최대 보유 종목 수 변경" />)
    expect(screen.getByRole('dialog', { name: '최대 보유 종목 수 변경' })).toBeInTheDocument()
    expect(confirmButton()).toHaveAccessibleName('설정 변경')
  })

  it('raised_command_can_be_sent', async () => {
    const CANCEL_ALL = 'POST /api/orders/cancel-all'
    const done = aCommandOut({ type: 'order.cancel_all', result: { requested: 1, confirmed: 1 } })
    const stub = stubApi({ [CANCEL_ALL]: done })
    const { user } = renderWithProviders(
      <CommandButton type="order.cancel_all" input={{ path: {}, body: { scope: 'all' } }} level="type_profile" />,
    )
    await user.click(screen.getByRole('button', { name: '미체결 일괄 취소' }))
    expect(confirmButton()).toBeDisabled()
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-result')).toHaveTextContent('취소 요청 1건, 확인 1건')
    // 이 명령의 본문에는 이름 칸이 없다. 실으면 서버가 언제나 거절한다.
    expect(stub.calls[0]?.body).toEqual({ expect: { profile: 'sim-live' }, scope: 'all' })
  })

  it('incomplete_form_cannot_be_sent', () => {
    renderWithProviders(<SettingDialog input={null} />)
    expect(confirmButton()).toBeDisabled()
    expect(cancelButton()).toBeEnabled()
  })

  it('escalates_on_422_confirm_mismatch', async () => {
    const stub = stubApi({ [SETTING]: mismatch })
    const { user } = renderWithProviders(<SettingDialog />)
    expect(screen.queryByTestId('confirm-input')).toBeNull()
    await user.click(confirmButton())
    await waitFor(() => expect(nameInput()).toHaveFocus())
    expect(screen.getByTestId('command-error').textContent).toBe(
      '프로필 이름을 입력해야 하는 변경입니다stub validation_error · request_id req-stub',
    )
    expect(confirmButton()).toBeDisabled()

    // 이미 이름을 물었는데도 다르다고 하면 그 사실을 말한다.
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    await waitFor(() =>
      expect(screen.getByTestId('command-error')).toHaveTextContent('프로필 이름이 일치하지 않습니다'),
    )
    stub.set(SETTING, aCommandOut({ type: 'settings.set', result: { key: 'RISK_MAX_POSITIONS', old: 3, new: 5 } }))
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-result')).toHaveTextContent('RISK_MAX_POSITIONS: 3 → 5')
    expect(stub.calls.map((c) => (c.body as { confirm_profile?: string }).confirm_profile)).toEqual([
      undefined,
      'sim-live',
      'sim-live',
    ])
    expect(new Set(keysOf(stub, SETTING)).size).toBe(3)
  })
})

describe('그 사이 바뀐 내용', () => {
  const CHANGED = '그 사이 내용이 바뀌었습니다. 다시 확인하세요'

  /** 거래 상태의 버전이 바깥에서 바뀌는 화면에서 대화상자를 연다. */
  async function openVersioned() {
    const store = createStore(3)
    function Host() {
      const version = useStore(store, (v) => v)
      return <ResumeButton input={{ ...NOTHING, expectVersion: version }} watch={version} />
    }
    const view = renderWithProviders(<Host />)
    await view.user.click(screen.getByRole('button', { name: '거래 재개' }))
    return { ...view, changeTo: (version: number) => act(() => store.set(version)) }
  }

  it('watch_change_requires_reconfirm', async () => {
    const stub = stubApi({ [RESUME]: aCommandOut({ type: 'trading.resume', result: { state: 'RUNNING' } }) })
    const { user, changeTo } = await openVersioned()
    await user.type(nameInput(), 'sim-live')
    expect(confirmButton()).toBeEnabled()
    expect(screen.queryByText(CHANGED)).toBeNull()

    // 칸을 떠난 뒤에 바꾼다. 친 글자가 남은 칸이 사라지면 user-event가 `change`를 보내며 `act`를 겹쳐 부른다.
    await user.tab()
    changeTo(4)
    expect(screen.getByText(CHANGED)).toBeInTheDocument()
    expect(nameInput()).toHaveValue('')
    expect(confirmButton()).toBeDisabled()
    expect(cancelButton()).toHaveFocus()

    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    await screen.findByTestId('command-result')
    expect(screen.queryByText(CHANGED)).toBeNull()
    expect(stub.calls[0]?.body).toMatchObject({ expect: { version: 4 } })
  })

  it('own_change_after_sending_is_not_a_surprise', async () => {
    const held = heldReply()
    stubApi({ [RESUME]: held.answer })
    const { user, changeTo } = await openVersioned()
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    const box = dialog()
    changeTo(4)
    // 다시 그리면 창이 깜박이고 포커스가 옮겨 간다.
    expect(dialog()).toBe(box)
    expect(screen.queryByText(CHANGED)).toBeNull()
    await held.release(aCommandOut({ type: 'trading.resume', result: { state: 'RUNNING' } }))
    expect(await screen.findByTestId('command-result')).toBeInTheDocument()
    expect(screen.queryByText(CHANGED)).toBeNull()
  })

  it('change_during_refused_send_is_noticed', async () => {
    const held = heldReply()
    stubApi({ [RESUME]: held.answer })
    const { user, changeTo } = await openVersioned()
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    changeTo(4)
    await held.release(apiError(503, 'trader_unavailable'))
    expect(await screen.findByText(CHANGED)).toBeInTheDocument()
    const alert = screen.getByTestId('command-error')
    expect(alert).toHaveTextContent('트레이더 응답 없음')
    // 짚어 줄 칸이 없으면 빈 목록도 없다.
    expect(within(alert).queryByRole('list')).toBeNull()
    expect(nameInput()).toHaveValue('')
  })

  // 서버는 느슨해지는 변경인지를 지금 값으로 판정한다. 그 사이 누가 값을 바꾸면 다시 보낸 요청에만 이름을 요구할 수 있다.
  it('change_before_escalated_retry_requires_reconfirm', async () => {
    const stub = stubApi({ [SETTING]: apiError(500, 'internal_error') })
    const store = createStore(4)
    function Host() {
      const expectVersion = useStore(store, (v) => v)
      const input = { path: { key: 'RISK_MAX_POSITIONS' }, body: { value: 5 }, expectVersion }
      return <SettingDialog input={input} watch={expectVersion} />
    }
    const { user } = renderWithProviders(<Host />)
    await user.click(confirmButton())
    await waitFor(() => expect(confirmButton()).toHaveAccessibleName('같은 요청 다시 보내기'))
    const box = dialog()
    act(() => store.set(5))
    // 같은 요청만 다시 보낼 수 있는 동안에는 바뀐 값이 상관없다. 창을 다시 그리지 않는다.
    expect(dialog()).toBe(box)
    expect(screen.queryByText(CHANGED)).toBeNull()

    stub.set(SETTING, mismatch)
    await user.click(confirmButton())
    expect(await screen.findByText(CHANGED)).toBeInTheDocument()
    expect(confirmButton()).toBeDisabled()

    stub.set(SETTING, aCommandOut({ type: 'settings.set', result: { key: 'RISK_MAX_POSITIONS', old: 3, new: 5 } }))
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    await screen.findByTestId('command-result')
    const sent = stub.calls.map((c) => c.body as { expect: { version: number }; confirm_profile?: string })
    expect(sent.map((b) => [b.expect.version, b.confirm_profile])).toEqual([
      [4, undefined],
      [4, undefined],
      [5, 'sim-live'],
    ])
    const [first, second, third] = keysOf(stub, SETTING)
    expect(second).toBe(first)
    expect(third).not.toBe(first)
  })
})

describe('보낸 뒤의 대화상자', () => {
  it('cannot_close_while_submitting', async () => {
    const held = heldReply()
    stubApi({ [KILL]: held.answer })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    expect(confirmButton()).toHaveAttribute('aria-busy', 'true')
    expect(confirmButton()).toBeDisabled()
    expect(cancelButton()).toBeDisabled()
    fireEvent.keyDown(dialog()!, { key: 'Escape' })
    fireEvent(dialog()!, new Event('cancel', { cancelable: true }))
    expect(dialog()).not.toBeNull()

    // 답이 오면 다시 닫을 수 있다.
    await held.release(apiError(422, 'validation_error'))
    await waitFor(() => expect(cancelButton()).toBeEnabled())
    fireEvent.keyDown(dialog()!, { key: 'Escape' })
    expect(dialog()).toBeNull()
  })

  it('queued_can_close_result_toasts', async () => {
    const held = heldReply()
    stubApi({ [KILL]: reply(202, pending), [TRACK]: held.answer })
    const onDone = vi.fn()
    const { user } = renderWithProviders(<KillButton onDone={onDone} />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-progress')).toHaveTextContent('대기열에 들어갔습니다')
    expect(screen.queryByTestId('confirm-submit')).toBeNull()
    await user.click(screen.getByRole('button', { name: '닫기(계속 진행됩니다)' }))
    expect(dialog()).toBeNull()

    await held.release(killed)
    await waitFor(() =>
      expect(toasts()).toMatchObject([
        { tone: 'good', title: '긴급 정지 완료', body: '긴급 정지됨 — 취소 요청 3건, 확인 3건' },
      ]),
    )
    // 닫은 대화상자의 화면은 이미 다른 일을 하고 있다.
    expect(onDone).not.toHaveBeenCalled()
  })

  it('running_is_shown', async () => {
    const held = heldReply()
    stubApi({ [KILL]: reply(202, { ...pending, status: 'running' }), [TRACK]: held.answer })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-progress')).toHaveTextContent('실행 중입니다')
    expect(cancelButton()).toHaveAccessibleName('닫기(계속 진행됩니다)')
    // 이미 접수된 명령이다. 그 뒤의 잠금은 이 대화상자가 할 말이 아니다.
    act(() => setLock('version_skew'))
    expect(within(dialog()!).queryByText('서버 구성이 화면과 다릅니다 — 새로 고침하세요')).toBeNull()
    await held.release(killed)
    expect(await screen.findByTestId('command-result')).toBeInTheDocument()
  })

  it('lost_result_is_a_warning_not_a_failure', async () => {
    stubApi({ [KILL]: reply(202, pending), [TRACK]: apiError(404, 'not_found') })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    const alert = await screen.findByTestId('command-error')
    expect(alert).toHaveTextContent('결과 확인이 늦어지고 있습니다')
    expect(alert).toHaveClass('tone-warning')
    expect(screen.queryByTestId('command-progress')).toBeNull()
    expect(screen.queryByTestId('confirm-submit')).toBeNull()
    expect(cancelButton()).toHaveAccessibleName('닫기')
  })

  it('success_autocloses_and_calls_on_done', async () => {
    vi.useFakeTimers()
    stubApi({ [KILL]: killed })
    const onDone = vi.fn()
    const { user } = renderWithProviders(<KillButton onDone={onDone} />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(screen.getByTestId('command-result')).toHaveTextContent('긴급 정지됨 — 취소 요청 3건, 확인 3건')
    expect(screen.queryByTestId('confirm-submit')).toBeNull()
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ phase: 'succeeded', command: killed }))

    act(() => vi.advanceTimersByTime(COMMAND_SUCCESS_CLOSE_MS - 1))
    expect(dialog()).not.toBeNull()
    act(() => vi.advanceTimersByTime(1))
    expect(dialog()).toBeNull()
    expect(onDone).toHaveBeenCalledTimes(1)
  })

  it('result_that_fell_short_is_not_good_news', async () => {
    stubApi({
      [KILL]: aCommandOut({
        type: 'trading.kill',
        result: { state: 'KILLED', cancel_requested: 3, cancel_confirmed: 2, orders_left: 1 },
      }),
    })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    const banner = await screen.findByTestId('command-result')
    expect(banner).toHaveTextContent('긴급 정지됨 — 취소 요청 3건, 확인 2건, 살아 있는 주문 1건')
    expect(banner).toHaveClass('tone-warning')
    expect(banner).toHaveAttribute('role', 'alert')
    expect(toasts()).toMatchObject([
      { tone: 'warning', sticky: true, title: '긴급 정지 — 결과를 확인하세요' },
    ])
  })

  it('unreadable_result_does_not_trap_the_dialog', async () => {
    stubApi({ 'POST /api/control/flatten': aCommandOut({ type: 'trading.flatten', result: {} }) })
    const { user } = renderWithProviders(
      <CommandButton type="trading.flatten" input={{ path: {}, body: { scope: 'all' } }} />,
    )
    await user.click(screen.getByRole('button', { name: '전량 청산' }))
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-result')).toHaveTextContent('결과를 읽지 못했습니다')
    expect(cancelButton()).toBeEnabled()
  })

  it('closing_success_early_leaves_next_dialog_open', async () => {
    vi.useFakeTimers()
    stubApi({ [KILL]: { ...killed, result: null } })
    const { user } = renderWithProviders(<KillButton />)
    const opener = screen.getByRole('button', { name: '긴급 정지' })
    await user.click(opener)
    await user.click(confirmButton())
    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(screen.getByTestId('command-result').textContent).toBe('완료')
    await user.click(cancelButton())
    await user.click(opener)
    act(() => vi.advanceTimersByTime(COMMAND_SUCCESS_CLOSE_MS))
    expect(dialog()).not.toBeNull()
  })

  it('failure_stays_until_closed', async () => {
    vi.useFakeTimers()
    const failed = aCommandOut({
      type: 'trading.kill',
      status: 'rejected',
      error_code: 'state_forbidden',
      error_message: '이미 긴급 정지 상태입니다',
      result: null,
    })
    stubApi({ [KILL]: failed })
    const onDone = vi.fn()
    const { user } = renderWithProviders(<KillButton onDone={onDone} />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    const alert = screen.getByTestId('command-error')
    expect(alert).toHaveAttribute('role', 'alert')
    expect(alert).toHaveTextContent('현재 거래 상태에서는 할 수 없습니다')
    expect(alert).toHaveTextContent('이미 긴급 정지 상태입니다')
    expect(screen.queryByTestId('confirm-submit')).toBeNull()
    expect(onDone).toHaveBeenCalledTimes(1)
    await user.click(screen.getByRole('button', { name: '닫기' }))
    expect(dialog()).toBeNull()
  })

  it('reopening_starts_over', async () => {
    const stub = stubApi({ [SETTING]: mismatch })
    const open = createStore(true)
    function Host() {
      return <SettingDialog open={useStore(open, (v) => v)} onClose={() => open.set(false)} />
    }
    const { user } = renderWithProviders(<Host />)
    await user.click(confirmButton())
    await waitFor(() => expect(nameInput()).toHaveFocus())
    await user.click(cancelButton())
    expect(dialog()).toBeNull()

    act(() => open.set(true))
    expect(screen.queryByTestId('confirm-input')).toBeNull()
    expect(screen.queryByTestId('command-error')).toBeNull()
    stub.set(SETTING, aCommandOut({ type: 'settings.set', result: { key: 'K', old: 1, new: 2 } }))
    await user.click(confirmButton())
    await screen.findByTestId('command-result')
    expect(new Set(keysOf(stub, SETTING)).size).toBe(2)
  })
})

describe('접수됐는지 모를 때', () => {
  it('unconfirmed_locks_form_offers_same_request', async () => {
    const stub = stubApi({ [SETTING]: apiError(503, 'ledger_unavailable') })
    const formGone = createStore(false)
    function Host() {
      const gone = useStore(formGone, (v) => v)
      return <SettingDialog level="type_profile" {...(gone ? { input: null } : {})} />
    }
    const { user } = renderWithProviders(<Host />)
    await user.type(nameInput(), 'sim-live')
    await user.click(confirmButton())
    const again = await screen.findByRole('button', { name: '같은 요청 다시 보내기' })
    expect(screen.getByRole('textbox', { name: '값' })).toBeDisabled()
    expect(screen.queryByTestId('confirm-input')).toBeNull()
    expect(cancelButton()).toHaveAccessibleName('닫기')
    expect(screen.getByTestId('command-error')).toHaveTextContent('요청이 접수됐는지 확인하지 못했습니다')

    // 보낸 내용은 고정되어 있다. 양식이 그 사이 비어도 같은 것을 다시 보낸다.
    act(() => formGone.set(true))
    stub.set(SETTING, aCommandOut({ type: 'settings.set', result: { key: 'RISK_MAX_POSITIONS', old: 3, new: 5 } }))
    await user.click(again)
    await screen.findByTestId('command-result')
    const [first, second] = stub.calls
    expect(second?.body).toEqual(first?.body)
    expect(new Set(keysOf(stub, SETTING)).size).toBe(1)
  })

  it('unconfirmed_close_warns_with_link', async () => {
    stubApi({ [KILL]: () => Promise.reject(new TypeError('network')) })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    await screen.findByTestId('command-error')
    expect(toasts()).toEqual([])
    await user.click(screen.getByRole('button', { name: '닫기' }))
    expect(dialog()).toBeNull()
    expect(toasts()).toMatchObject([
      {
        tone: 'serious',
        title: '요청이 접수됐는지 확인하지 못했습니다 — 명령 이력을 확인하세요',
        body: '긴급 정지',
        link: { to: '/activity?tab=commands' },
      },
    ])
  })

  it('leaving_without_closing_warns_too', async () => {
    stubApi({ [KILL]: () => Promise.reject(new TypeError('network')) })
    const { user, unmount } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    await screen.findByTestId('command-error')
    // 뒤로 가기를 누르거나, 실시간 갱신으로 그 행이 사라졌다.
    unmount()
    expect(toasts()).toMatchObject([
      { title: '요청이 접수됐는지 확인하지 못했습니다 — 명령 이력을 확인하세요', body: '긴급 정지', count: 1 },
    ])
  })

  it('refusal_after_leaving_is_not_lost', async () => {
    const held = heldReply()
    stubApi({ [KILL]: held.answer })
    const { user, unmount } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    unmount()
    await held.release(apiError(422, 'validation_error'))
    await waitFor(() => expect(toasts()).toMatchObject([{ tone: 'serious', title: '긴급 정지: 입력값을 확인하세요' }]))
  })

  it('refused_close_does_not_warn', async () => {
    stubApi({ [KILL]: apiError(422, 'validation_error') })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    await screen.findByTestId('command-error')
    await user.click(cancelButton())
    expect(toasts()).toEqual([])
  })
})

describe('꺼진 버튼과 거절의 이유', () => {
  it('blocked_disables_with_reason', async () => {
    const { user } = renderWithProviders(<ResumeButton />)
    const button = screen.getByRole('button', { name: '거래 재개' })
    expect(button).toBeEnabled()
    expect(button).not.toHaveAccessibleDescription()

    setServerNow(NOW, { trader: aTickTrader({ status: 'down', age_s: 60 }) })
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription('트레이더 응답 없음')
    setServerNow(NOW)
    expect(button).toBeEnabled()

    // 열려 있는 동안 끊겨도 보낼 수 없고, 이유가 대화상자에 보인다.
    await user.click(button)
    await user.type(nameInput(), 'sim-live')
    act(() => setLock('version_skew'))
    expect(confirmButton()).toBeDisabled()
    expect(within(dialog()!).getByText('서버 구성이 화면과 다릅니다 — 새로 고침하세요')).toBeInTheDocument()
    expect(cancelButton()).toBeEnabled()
  })

  it('disabled_reason_is_described', () => {
    renderWithProviders(<KillButton size="sm" disabled disabledReason="이미 긴급 정지 상태입니다" />)
    const button = screen.getByRole('button', { name: '긴급 정지' })
    expect(button).toBeDisabled()
    expect(button).toHaveClass('btn-danger', 'btn-sm')
    // 마우스를 올린 사람에게는 title, 화면 낭독기에는 설명으로 닿는다.
    expect(button).toHaveAttribute('title', '이미 긴급 정지 상태입니다')
    expect(document.getElementById(button.getAttribute('aria-describedby')!)).toHaveTextContent(
      '이미 긴급 정지 상태입니다',
    )
  })

  it('reason_is_silent_while_enabled', () => {
    renderWithProviders(<KillButton disabled={false} disabledReason="이미 긴급 정지 상태입니다" />)
    const button = screen.getByRole('button', { name: '긴급 정지' })
    expect(button).toBeEnabled()
    expect(button).not.toHaveAccessibleDescription()
  })

  it('locked_refusal_disables_and_explains_once', async () => {
    stubApi({ [KILL]: apiError(409, 'expectation_failed') })
    const { user } = renderWithProviders(<KillButton />)
    await user.click(screen.getByRole('button', { name: '긴급 정지' }))
    await user.click(confirmButton())
    expect(await screen.findByTestId('command-error')).toHaveTextContent('서버 프로필이 화면과 다릅니다')
    expect(confirmButton()).toBeDisabled()
    expect(within(dialog()!).queryByText('서버 구성이 화면과 다릅니다 — 새로 고침하세요')).toBeNull()
  })

  it('field_errors_shown', async () => {
    const stub = stubApi({
      [SETTING]: apiError(422, 'validation_error', {
        fields: [
          { loc: 'body.value', type: 'less_than_equal' },
          { loc: 'path.key', type: 'conflict' },
        ],
      }),
    })
    const { user } = renderWithProviders(<SettingDialog />)
    await user.click(confirmButton())
    const alert = await screen.findByTestId('command-error')
    expect(alert).toHaveAttribute('role', 'alert')
    expect(alert).toHaveTextContent('입력값을 확인하세요')
    expect(within(alert).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'value: 값이 올바르지 않습니다',
      'path.key: 함께 쓸 수 없는 조건입니다',
    ])
    expect(alert).toHaveTextContent('stub validation_error · request_id req-stub')

    // 고쳐서 다시 보낼 수 있다.
    const field = screen.getByRole('textbox', { name: '값' })
    await user.clear(field)
    await user.type(field, '3')
    stub.set(SETTING, aCommandOut({ type: 'settings.set', result: { key: 'K', old: 5, new: 3 } }))
    await user.click(confirmButton())
    await screen.findByTestId('command-result')
    expect(stub.calls[1]?.body).toMatchObject({ value: 3 })
    expect(new Set(keysOf(stub, SETTING)).size).toBe(2)
  })

  it('setting_problems_shown_without_repeating_title', async () => {
    const error = {
      code: 'validation_error',
      message: '입력값을 확인하세요.',
      request_id: 'req-1',
      details: { problems: ['RISK_MAX_POSITIONS: 1 이상 20 이하여야 합니다'] },
    }
    stubApi({ [SETTING]: reply(422, { error }) })
    const { user } = renderWithProviders(<SettingDialog />)
    await user.click(confirmButton())
    expect((await screen.findByTestId('command-error')).textContent).toBe(
      '입력값을 확인하세요RISK_MAX_POSITIONS: 1 이상 20 이하여야 합니다request_id req-1',
    )
  })
})

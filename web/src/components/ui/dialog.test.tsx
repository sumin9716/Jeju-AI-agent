/** 대화상자의 열고 닫기, 포커스, 확인의 문턱. */
import { fireEvent, render, screen } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { type ReactNode, useState } from 'react'
import { createPortal } from 'react-dom'
import { expect, it, vi } from 'vitest'
import { Button, ConfirmDialog, type ConfirmDialogProps, DataTable, Dialog, Drawer, TextField } from './index.ts'

/** 단추를 눌러 여는 화면. 닫으면 부모의 상태가 바뀐다. */
function Host({ children }: { children: (open: boolean, close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button onClick={() => setOpen(true)}>열기</Button>
      {children(open, () => setOpen(false))}
    </>
  )
}

/** 브라우저가 보내는 취소 신호(Esc, 뒤로 가기). 막혔는지를 돌려준다. */
function cancelSignal(el: Element): boolean {
  return !fireEvent(el, new Event('cancel', { cancelable: true }))
}

function clickBackdrop(dialog: Element): void {
  fireEvent.pointerDown(dialog)
  fireEvent.click(dialog)
}

it('dialog_show_modal_and_focus_return', async () => {
  const user = userEvent.setup()
  const showModal = vi.spyOn(HTMLDialogElement.prototype, 'showModal')
  render(
    <Host>
      {(open, close) => (
        <Dialog open={open} onClose={close} title="거래일 수정" footer={<Button onClick={close}>저장</Button>} testId="d">
          본문
        </Dialog>
      )}
    </Host>,
  )
  expect(screen.queryByRole('dialog')).toBeNull()
  await user.click(screen.getByRole('button', { name: '열기' }))
  const dialog = screen.getByRole('dialog', { name: '거래일 수정' })
  expect(dialog).toBe(screen.getByTestId('d'))
  // show()가 아니라 showModal()이어야 뒤의 화면이 눌리지 않는다.
  expect(showModal).toHaveBeenCalledOnce()
  expect(showModal.mock.contexts).toEqual([dialog])

  screen.getByRole('button', { name: '저장' }).focus()
  await user.click(screen.getByRole('button', { name: '저장' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('button', { name: '열기' })).toHaveFocus()
})

it('dialog_dismissable_closes_once_per_way', () => {
  const ways: [name: string, act: (el: HTMLElement) => void][] = [
    ['Esc', (el) => fireEvent.keyDown(el, { key: 'Escape' })],
    ['취소 신호', (el) => cancelSignal(el)],
    ['바깥 클릭', clickBackdrop],
    ['닫기 단추', () => fireEvent.click(screen.getByRole('button', { name: '창 닫기' }))],
  ]
  for (const [name, close] of ways) {
    const onClose = vi.fn()
    const { unmount } = render(<Dialog open onClose={onClose} title="창">본문</Dialog>)
    close(screen.getByRole('dialog'))
    expect(onClose, name).toHaveBeenCalledOnce()
    unmount()
  }
})

it('dialog_keeps_open_on_unrelated_input', () => {
  const onClose = vi.fn()
  render(<Dialog open onClose={onClose} title="창"><p>본문</p></Dialog>)
  const dialog = screen.getByRole('dialog')
  // 안쪽을 누른 것, 안에서 글자를 끌다가 바깥에서 놓은 것.
  fireEvent.pointerDown(screen.getByText('본문'))
  fireEvent.click(screen.getByText('본문'))
  fireEvent.pointerDown(screen.getByText('본문'))
  fireEvent.click(dialog)
  // 한글 조합을 취소하는 Esc.
  fireEvent.keyDown(dialog, { key: 'Escape', isComposing: true })
  fireEvent.keyDown(dialog, { key: 'Enter' })
  expect(onClose).not.toHaveBeenCalled()
})

it('dialog_not_dismissable_ignores_escape', () => {
  const onClose = vi.fn()
  render(<Dialog open onClose={onClose} title="보내는 중" dismissable={false}>본문</Dialog>)
  const dialog = screen.getByRole('dialog') as HTMLDialogElement
  expect(screen.queryByRole('button', { name: '창 닫기' })).toBeNull()
  fireEvent.keyDown(dialog, { key: 'Escape' })
  expect(cancelSignal(dialog)).toBe(true)
  clickBackdrop(dialog)
  // Esc를 거듭 누르면 막아도 스스로 닫는 브라우저가 있다.
  dialog.close()
  expect(dialog).toHaveAttribute('open')
  expect(onClose).not.toHaveBeenCalled()
})

it('dialog_does_not_take_the_text_style_of_a_table_cell', () => {
  // 네이티브 대화상자는 맨 위에 그려져도 DOM의 자리에서 물려받는다. 표의 칸은 오른쪽 정렬에 줄바꿈 금지, 작은 글자라
  // 확인할 문장이 창 밖으로 넘친다.
  for (const Frame of [Dialog, Drawer]) {
    const { unmount } = render(<Frame open onClose={() => {}} title="차단 해제">본문</Frame>)
    expect(screen.getByRole('dialog')).toHaveClass('text-left', 'whitespace-normal', 'text-body', 'wrap-anywhere', 'cursor-auto')
    unmount()
  }
})

it('click_inside_a_dialog_is_not_a_click_on_the_row_it_was_opened_from', async () => {
  const user = userEvent.setup()
  const ways: [name: string, place: (dialog: ReactNode) => ReactNode][] = [
    ['단추 옆', (dialog) => dialog],
    // React의 이벤트는 포털을 지나 행까지 올라간다.
    ['포털', (dialog) => createPortal(dialog, document.body)],
  ]
  for (const [name, place] of ways) {
    const onRowClick = vi.fn()
    const command = () => (
      <Host>
        {(open, close) => place(<Dialog open={open} onClose={close} title="차단 해제">까닭을 확인하세요</Dialog>)}
      </Host>
    )
    const columns = [
      { id: 'name', header: '종목', cell: () => '삼성전자' },
      { id: 'go', header: '명령', cell: command },
    ]
    const { unmount } = render(<DataTable caption="차단" columns={columns} rows={[1]} rowKey={(r) => r} onRowClick={onRowClick} />)
    await user.click(screen.getByRole('button', { name: '열기' }))
    await user.click(screen.getByText('까닭을 확인하세요'))
    expect(screen.getByRole('dialog'), name).toBeInTheDocument()
    clickBackdrop(screen.getByRole('dialog'))
    expect(screen.queryByRole('dialog'), name).toBeNull()
    expect(onRowClick, name).not.toHaveBeenCalled()
    unmount()
  }
})

it('drawer_opens_and_closes', async () => {
  const user = userEvent.setup()
  render(
    <Host>
      {(open, close) => (
        <Drawer open={open} onClose={close} title="승인함" testId="approval-tray">
          <p>승인 1번</p>
        </Drawer>
      )}
    </Host>,
  )
  expect(screen.queryByTestId('approval-tray')).toBeNull()
  await user.click(screen.getByRole('button', { name: '열기' }))
  expect(screen.getByRole('dialog', { name: '승인함' })).toHaveTextContent('승인 1번')
  await user.keyboard('{Escape}')
  await user.click(screen.getByRole('button', { name: '창 닫기' }))
  expect(screen.queryByTestId('approval-tray')).toBeNull()
  expect(screen.getByRole('button', { name: '열기' })).toHaveFocus()
})

function confirmProps(over: Partial<ConfirmDialogProps> = {}): ConfirmDialogProps {
  return {
    open: true,
    title: '긴급 정지',
    lines: ['모든 신규 주문을 막습니다', '보유 종목은 그대로 둡니다'],
    level: 'confirm',
    confirmLabel: '긴급 정지',
    onConfirm: vi.fn(),
    onCancel: vi.fn(),
    ...over,
  }
}

it('confirm_focus_on_cancel', async () => {
  for (const level of ['none', 'confirm', 'type_profile'] as const) {
    const props = confirmProps({ level, challenge: 'hack', danger: true })
    const { unmount } = render(<ConfirmDialog {...props} />)
    const cancel = screen.getByTestId('confirm-cancel')
    expect(cancel, level).toHaveFocus()
    expect(cancel).toHaveTextContent(/^취소$/)
    // 무심코 친 엔터는 취소다.
    await userEvent.keyboard('{Enter}')
    expect(props.onCancel).toHaveBeenCalledOnce()
    expect(props.onConfirm).not.toHaveBeenCalled()
    unmount()
  }
})

it('confirm_shows_lines_and_confirms', async () => {
  // 조건이 같은 주문 두 건이면 같은 문장이 두 번 온다.
  const lines = ['005930 매수 10주', '005930 매수 10주', '체결된 수량은 그대로 남습니다']
  const props = confirmProps({ lines, children: <p>양식</p>, notice: <p>알림</p>, footerExtra: <p>곁말</p> })
  const { rerender } = render(<ConfirmDialog {...props} />)
  expect(screen.getByRole('dialog', { name: '긴급 정지' })).toBe(screen.getByTestId('confirm-dialog'))
  expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(props.lines)
  for (const text of ['양식', '알림', '곁말']) expect(screen.getByText(text)).toBeInTheDocument()
  expect(screen.queryByTestId('confirm-input')).toBeNull()
  await userEvent.click(screen.getByTestId('confirm-submit'))
  expect(vi.mocked(props.onConfirm).mock.calls).toEqual([[null]])

  rerender(<ConfirmDialog {...props} canConfirm={false} />)
  expect(screen.getByTestId('confirm-submit')).toBeDisabled()
  expect(screen.getByTestId('confirm-cancel')).toBeEnabled()

  rerender(<ConfirmDialog {...props} open={false} />)
  expect(screen.queryByTestId('confirm-dialog')).toBeNull()
})

it('confirm_typed_challenge_enables', async () => {
  const user = userEvent.setup()
  const props = confirmProps({ title: '재개', confirmLabel: '재개', level: 'type_profile', challenge: 'hack' })
  render(<ConfirmDialog {...props} />)
  const input = screen.getByLabelText('프로필 이름 hack을(를) 입력하세요')
  const submit = screen.getByTestId('confirm-submit')
  expect(input).toBe(screen.getByTestId('confirm-input'))
  expect(input).toHaveAttribute('autocomplete', 'off')
  expect(input).toHaveAttribute('spellcheck', 'false')

  const cases: [typed: string, enabled: boolean][] = [
    ['hac', false],
    ['Hack', false],
    ['hack2', false],
    ['hack', true],
    ['  hack ', true],
  ]
  expect(submit).toBeDisabled()
  for (const [typed, enabled] of cases) {
    await user.clear(input)
    await user.type(input, typed)
    expect(!submit.hasAttribute('disabled'), typed).toBe(enabled)
  }
  // 입력 칸의 엔터로는 보내지 않는다. 단추를 눌러야 한다.
  await user.type(input, '{Enter}')
  expect(props.onConfirm).not.toHaveBeenCalled()
  await user.click(submit)
  expect(vi.mocked(props.onConfirm).mock.calls).toEqual([['hack']])
})

it('confirm_empty_challenge_never_enables', () => {
  // 부팅 메타를 못 읽어 프로필 이름이 비었다고 확인을 건너뛸 수는 없다.
  render(<ConfirmDialog {...confirmProps({ level: 'type_profile', challenge: '' })} />)
  expect(screen.getByTestId('confirm-submit')).toBeDisabled()
})

it('confirm_reopen_starts_empty', async () => {
  const props = confirmProps({ level: 'type_profile', challenge: 'hack' })
  const { rerender } = render(<ConfirmDialog {...props} />)
  await userEvent.type(screen.getByTestId('confirm-input'), 'hack')
  rerender(<ConfirmDialog {...props} open={false} />)
  rerender(<ConfirmDialog {...props} />)
  expect(screen.getByTestId('confirm-input')).toHaveValue('')
  expect(screen.getByTestId('confirm-submit')).toBeDisabled()
})

it('confirm_pending_disables_both', async () => {
  const props = confirmProps({ level: 'type_profile', challenge: 'hack' })
  const { rerender } = render(<ConfirmDialog {...props} />)
  await userEvent.type(screen.getByTestId('confirm-input'), 'hack')
  await userEvent.click(screen.getByTestId('confirm-submit'))
  rerender(<ConfirmDialog {...props} pending />)
  expect(screen.getByTestId('confirm-cancel')).toBeDisabled()
  expect(screen.getByTestId('confirm-submit')).toBeDisabled()
  expect(screen.getByTestId('confirm-submit')).toHaveAttribute('aria-busy', 'true')
  expect(screen.getByTestId('confirm-input')).toBeDisabled()
  const dialog = screen.getByTestId('confirm-dialog')
  fireEvent.keyDown(dialog, { key: 'Escape' })
  cancelSignal(dialog)
  clickBackdrop(dialog)
  expect(props.onCancel).not.toHaveBeenCalled()

  // 끝나면 꺼진 단추에서 사라진 포커스를 취소에 돌려준다. 입력한 이름은 남아 바로 다시 보낼 수 있다.
  rerender(<ConfirmDialog {...props} />)
  expect(screen.getByTestId('confirm-cancel')).toHaveFocus()
  expect(screen.getByTestId('confirm-submit')).toBeEnabled()
  fireEvent.keyDown(dialog, { key: 'Escape' })
  expect(props.onCancel).toHaveBeenCalledOnce()
})

it('confirm_escalation_focuses_input', () => {
  // 서버가 이름 확인을 요구하며 거절한 경우다. 보내기가 끝나는 것과 수준이 오르는 것이 한 번에 온다.
  const props = confirmProps({ challenge: 'hack' })
  const { rerender } = render(<ConfirmDialog {...props} pending />)
  rerender(<ConfirmDialog {...props} level="type_profile" />)
  expect(screen.getByTestId('confirm-input')).toHaveFocus()
  expect(screen.getByTestId('confirm-submit')).toBeDisabled()
})

it('confirm_level_rise_leaves_the_typing_alone', async () => {
  // 한도를 올리는 값을 치는 도중에 이름 확인이 붙는다. 포커스를 옮기면 100의 마지막 0이 이름 칸으로 들어가 10이 된다.
  function Limit() {
    const [text, setText] = useState('')
    return (
      <ConfirmDialog {...confirmProps({ level: Number(text) > 3 ? 'type_profile' : 'confirm', challenge: 'hack' })}>
        <TextField label="새 값" value={text} onChange={setText} />
      </ConfirmDialog>
    )
  }
  render(<Limit />)
  await userEvent.type(screen.getByLabelText('새 값'), '100')
  expect(screen.getByLabelText('새 값')).toHaveValue('100')
  expect(screen.getByTestId('confirm-input')).toHaveValue('')
})

it('confirm_button_carries_the_reason_it_is_off', () => {
  const notice = <p id="why">거래 상태를 알 수 없습니다</p>
  render(<ConfirmDialog {...confirmProps({ canConfirm: false, notice, confirmDescribedBy: 'why' })} />)
  expect(screen.getByTestId('confirm-submit')).toHaveAccessibleDescription('거래 상태를 알 수 없습니다')
})

it('confirm_result_phase_has_only_close', () => {
  const props = confirmProps({ confirmLabel: null, cancelLabel: '닫기' })
  render(<ConfirmDialog {...props} />)
  expect(screen.queryByTestId('confirm-submit')).toBeNull()
  expect(screen.getByTestId('confirm-cancel')).toHaveTextContent(/^닫기$/)
})

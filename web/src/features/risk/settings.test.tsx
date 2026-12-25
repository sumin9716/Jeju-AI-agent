import { act, screen, waitFor, within } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { qk } from '../../api/keys.ts'
import type { Schemas } from '../../lib/schema.ts'
import { aCommandOut } from '../../test/fixtures/entities.ts'
import { renderWithProviders } from '../../test/render.tsx'
import { type ApiStub, apiError, type StubReply, stubApi } from '../../test/stubApi.ts'
import { aSetting, SETTINGS, someSettings } from './fixtures.ts'
import { SettingsEditor } from './SettingsEditor.tsx'
import type { Setting, SettingValue } from './settingValue.ts'

const LIST = 'GET /api/settings/runtime'
const SET = 'POST /api/settings/runtime/{key}'
const done = aCommandOut({ type: 'settings.set', result: { key: 'X', old: null, new: null } })

async function renderSettings(
  settings: Schemas['RuntimeSettingsOut'] = someSettings(),
  opts: { answer?: StubReply; meta?: Partial<Schemas['MetaOut']> } = {},
) {
  const stub = stubApi({ [LIST]: settings, [SET]: opts.answer ?? done })
  const view = renderWithProviders(<SettingsEditor />, { meta: opts.meta })
  await screen.findByRole('table')
  const change = async (next: Schemas['RuntimeSettingsOut']) => {
    stub.set(LIST, next)
    void view.queryClient.invalidateQueries({ queryKey: qk.settings.runtime })
    await waitFor(() => expect(view.queryClient.getQueryData(qk.settings.runtime)).toEqual(next))
    await act(async () => {})
  }
  return { stub, change, ...view }
}

const row = (key: string) => screen.getByTestId(`settings-row-${key}`)
const dialog = () => screen.getByTestId('confirm-dialog')
const submit = () => screen.getByTestId('confirm-submit')
const nameInput = () => screen.queryByTestId('confirm-input')
const field = () => within(dialog()).getByLabelText(/^새 값/)
const bodies = (stub: ApiStub) => stub.callsTo(SET).map((c) => c.body)

async function openDialog(user: UserEvent, key: string) {
  await user.click(within(row(key)).getByRole('button', { name: `${aSetting(key).label_ko} 변경` }))
}

/** 종류에 맞는 칸에 새 값을 넣는다. */
async function enter(user: UserEvent, item: Setting, value: SettingValue) {
  if (value === null) return user.click(screen.getByRole('checkbox', { name: '한도 없음' }))
  if (item.kind === 'bool') return user.click(screen.getByRole('radio', { name: value === true ? '켬' : '끔' }))
  if (item.kind === 'enum') return user.selectOptions(field(), String(value))
  const box = screen.queryByRole('checkbox', { name: '한도 없음' })
  if (box !== null && (box as HTMLInputElement).checked) await user.click(box)
  await user.clear(field())
  await user.type(field(), String(value))
}

describe('설정 목록', () => {
  it('settings_enum_bool_first', async () => {
    await renderSettings()
    const keys = within(screen.getByRole('table')).getAllByRole('row').slice(1).map((r) => r.dataset.testid)
    expect(keys.slice(0, 4)).toEqual([
      'settings-row-APPROVAL_MODE',
      'settings-row-LLM_MODE',
      'settings-row-TELEGRAM_NOTIFY_ORDER_ACCEPTED',
      'settings-row-APPROVAL_MANUAL_ABOVE_KRW',
    ])
    expect(keys).toHaveLength(SETTINGS.length)
  })

  it('row_shows_value_range_source_and_author', async () => {
    await renderSettings()
    const text = (key: string) => [...row(key).children].map((cell) => cell.textContent)
    expect(text('APPROVAL_MODE')).toEqual([
      '진입 승인 방식APPROVAL_MODE',
      '문턱 금액 초과만 수동',
      '—',
      '런타임 변경',
      '2026-12-23 09:05:00dashboard:operator',
      '변경',
    ])
    expect(text('RISK_PER_TRADE_PCT').slice(1, 5)).toEqual(['0.5%', '0% 초과, 2.0% 이하', '기본값', '—'])
    expect(text('RISK_MAX_ORDER_KRW')[1]).toBe('한도 없음')
    expect(text('LLM_MODE')[3]).toBe('환경 변수')
  })

  it('values_unknown_until_trader_writes_them', async () => {
    const unknown = SETTINGS.map((s) => aSetting(s.key, { value: null, source: null, version: 0 }))
    const { stub, user } = await renderSettings({ config_written_at: null, items: unknown })
    expect(screen.getByText('트레이더가 아직 설정을 기록하지 않아 지금 값을 알 수 없습니다')).toBeInTheDocument()
    expect(row('RISK_MAX_ORDER_KRW')).toHaveTextContent('알 수 없음')
    expect(screen.queryByText('한도 없음')).toBeNull()

    // 첫 선택지가 지금 값처럼 골라져 있으면 안 된다.
    await openDialog(user, 'APPROVAL_MODE')
    expect(field()).toHaveValue('')
    expect(field()).not.toHaveDisplayValue('전부 수동 승인')
    expect(submit()).toBeDisabled()
    // 가장 조이는 값이라도 지금 값을 모르면 서버가 이름을 요구한다.
    await user.selectOptions(field(), 'manual')
    expect(dialog()).toHaveTextContent('진입 승인 방식: 알 수 없음 → 전부 수동 승인')
    await user.type(nameInput()!, 'sim-live')
    await user.click(submit())
    expect(bodies(stub)).toEqual([
      { expect: { profile: 'sim-live', version: 0 }, value: 'manual', confirm_profile: 'sim-live' },
    ])
  })

  it('unknown_kind_is_shown_but_not_edited', async () => {
    await renderSettings(someSettings([aSetting('RISK_MAX_POSITIONS', { kind: 'duration' })]))
    const button = within(row('RISK_MAX_POSITIONS')).getByRole('button')
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription('이 화면이 모르는 종류의 설정입니다')
  })
})

describe('설정 변경', () => {
  it.each<[string, SettingValue, SettingValue]>([
    ['APPROVAL_MODE', 'auto', 'manual'],
    ['LLM_MODE', 'off', 'llm'],
    ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', false, true],
    ['TELEGRAM_NOTIFY_ORDER_ACCEPTED', true, false],
    ['RISK_MAX_POSITIONS', 5, 3],
    ['RISK_MAX_ENTRIES_PER_DAY', 3, 0],
    ['RISK_PER_TRADE_PCT', '0.5', '0.25'],
    ['RISK_DAILY_LOSS_LIMIT_PCT', '2.0', '2.55'],
    ['RISK_MAX_ORDER_KRW', null, 9_000_000],
    ['RISK_MAX_ORDER_KRW', 9_000_000, null],
  ])('setting_value_types %s: %s → %s', async (key, now, next) => {
    const item = aSetting(key, { value: now, version: 6 })
    const { stub, user } = await renderSettings(someSettings([item]))
    await openDialog(user, key)
    await enter(user, item, next)
    if (nameInput() !== null) await user.type(nameInput()!, 'sim-live')
    await user.click(submit())
    expect(stub.callsTo(SET).map((c) => c.path)).toEqual([`/api/settings/runtime/${key}`])
    const body = bodies(stub)[0] as { value: unknown; expect: unknown }
    // 형까지 같아야 한다. 정수 자리에 "3"이 가면 서버가 거절한다.
    expect(body.value).toStrictEqual(next)
    expect(body.expect).toEqual({ profile: 'sim-live', version: 6 })
  })

  it('setting_unchanged_cannot_submit', async () => {
    const { stub, user } = await renderSettings()
    await openDialog(user, 'RISK_PER_TRADE_PCT')
    expect(field()).toHaveValue('0.5')
    expect(dialog()).toHaveTextContent('거래당 위험: 지금 0.5%')
    expect(submit()).toBeDisabled()
    // 글자는 달라도 같은 값이다.
    await user.type(field(), '0')
    expect(field()).toHaveValue('0.50')
    expect(submit()).toBeDisabled()
    await user.clear(field())
    expect(submit()).toBeDisabled()
    await user.type(field(), '0.4')
    expect(submit()).toBeEnabled()
    expect(stub.callsTo(SET)).toHaveLength(0)
  })

  it('invalid_value_says_why', async () => {
    const { user } = await renderSettings()
    await openDialog(user, 'RISK_MAX_POSITIONS')
    await user.clear(field())
    await user.type(field(), '21')
    expect(field()).toHaveAccessibleDescription(/범위를 벗어났습니다 — 1개 이상, 20개 이하/)
    expect(submit()).toBeDisabled()
    // 받지 못할 값에 이름까지 치게 하지 않는다.
    expect(nameInput()).toBeNull()
  })

  it('tightening_needs_confirm_only', async () => {
    const { stub, user } = await renderSettings()
    await openDialog(user, 'RISK_MAX_POSITIONS')
    await enter(user, aSetting('RISK_MAX_POSITIONS'), 4)
    expect(dialog()).toHaveTextContent('최대 보유 종목 수: 5개 → 4개')
    expect(dialog()).not.toHaveTextContent('느슨해지는')
    expect(nameInput()).toBeNull()
    await user.click(submit())
    expect(bodies(stub)).toEqual([{ expect: { profile: 'sim-live', version: 0 }, value: 4 }])
  })

  it('loosening_needs_typed_profile', async () => {
    const { stub, user } = await renderSettings()
    await openDialog(user, 'APPROVAL_MODE')
    await user.selectOptions(field(), 'auto')
    expect(dialog()).toHaveTextContent('진입 승인 방식: 문턱 금액 초과만 수동 → 자동 승인')
    expect(dialog()).toHaveTextContent('한도가 느슨해지는 변경입니다')
    expect(submit()).toBeDisabled()
    await user.type(nameInput()!, 'sim')
    expect(submit()).toBeDisabled()
    await user.type(nameInput()!, '-live')
    await user.click(submit())
    expect(bodies(stub)).toEqual([
      { expect: { profile: 'sim-live', version: 2 }, value: 'auto', confirm_profile: 'sim-live' },
    ])
  })

  it('back_to_tightening_drops_the_name', async () => {
    const { user } = await renderSettings()
    await openDialog(user, 'APPROVAL_MODE')
    await user.selectOptions(field(), 'auto')
    expect(nameInput()).not.toBeNull()
    await user.selectOptions(field(), 'manual')
    expect(nameInput()).toBeNull()
    expect(dialog()).not.toHaveTextContent('느슨해지는')
    expect(submit()).toBeEnabled()
  })

  it('typing_stays_in_the_value_field', async () => {
    const { user } = await renderSettings()
    await openDialog(user, 'RISK_DAILY_LOSS_LIMIT_PCT')
    await user.clear(field())
    // 2.5에서 느슨해지며 이름 칸이 생긴다. 포커스가 옮겨 가면 마지막 5가 이름 칸에 들어가고 2.5%로 나간다.
    await user.type(field(), '2.55')
    expect(field()).toHaveValue('2.55')
    expect(field()).toHaveFocus()
    expect(nameInput()).toHaveValue('')
  })

  it('server_422_escalates', async () => {
    let answer: unknown = apiError(422, 'validation_error', {
      fields: [{ loc: 'body.confirm_profile', type: 'confirm_mismatch' }],
    })
    const { stub, user } = await renderSettings(someSettings(), { answer: () => answer })
    // 화면은 조이는 변경이라고 봤지만 서버의 값은 그 사이 더 낮아졌다.
    await openDialog(user, 'RISK_MAX_POSITIONS')
    await enter(user, aSetting('RISK_MAX_POSITIONS'), 4)
    await user.click(submit())
    await waitFor(() => expect(nameInput()).not.toBeNull())
    expect(nameInput()).toHaveFocus()
    expect(submit()).toBeDisabled()
    expect(field()).toHaveValue(4)
    answer = done
    await user.type(nameInput()!, 'sim-live')
    await user.click(submit())
    expect(bodies(stub)).toEqual([
      { expect: { profile: 'sim-live', version: 0 }, value: 4 },
      { expect: { profile: 'sim-live', version: 0 }, value: 4, confirm_profile: 'sim-live' },
    ])
  })

  it('prod_loosening_warning', async () => {
    const text = '실전에서는 조이는 변경만 받습니다'
    const { user, unmount } = await renderSettings(someSettings(), { meta: { env: 'prod' } })
    await openDialog(user, 'RISK_MAX_POSITIONS')
    await enter(user, aSetting('RISK_MAX_POSITIONS'), 4)
    expect(dialog()).not.toHaveTextContent(text)
    await enter(user, aSetting('RISK_MAX_POSITIONS'), 6)
    expect(dialog()).toHaveTextContent(text)
    unmount()

    const mock = await renderSettings(someSettings(), { meta: { env: 'mock' } })
    await openDialog(mock.user, 'RISK_MAX_POSITIONS')
    await enter(mock.user, aSetting('RISK_MAX_POSITIONS'), 6)
    expect(dialog()).toHaveTextContent('한도가 느슨해지는 변경입니다')
    expect(dialog()).not.toHaveTextContent(text)
  })

  it('untouched_dialog_follows_the_server', async () => {
    const { user, change } = await renderSettings(someSettings([aSetting('RISK_DAILY_LOSS_LIMIT_PCT')]))
    await openDialog(user, 'RISK_DAILY_LOSS_LIMIT_PCT')
    expect(field()).toHaveValue('2.0')
    await change(someSettings([aSetting('RISK_DAILY_LOSS_LIMIT_PCT', { value: '3', version: 1, source: 'runtime' })]))
    // 아무것도 치지 않았다. 옛 값이 새 값인 척하며 남의 변경을 되돌리는 요청이 되지 않는다.
    expect(field()).toHaveValue('3')
    expect(dialog()).toHaveTextContent('일일 손실 한도: 지금 3%')
    expect(submit()).toBeDisabled()
  })

  it('changed_elsewhere_must_be_confirmed_again', async () => {
    const { stub, user, change } = await renderSettings(someSettings([aSetting('RISK_MAX_POSITIONS')]))
    await openDialog(user, 'RISK_MAX_POSITIONS')
    await enter(user, aSetting('RISK_MAX_POSITIONS'), 7)
    await user.type(nameInput()!, 'sim-live')
    expect(submit()).toBeEnabled()
    // 다른 사람이 6으로 바꿨다. 7은 여전히 느슨해지는 변경이고, 앞서 친 이름은 5를 보고 친 것이다.
    await change(someSettings([aSetting('RISK_MAX_POSITIONS', { value: 6, version: 1, source: 'runtime' })]))
    expect(dialog()).toHaveTextContent('그 사이 내용이 바뀌었습니다. 다시 확인하세요')
    expect(dialog()).toHaveTextContent('최대 보유 종목 수: 6개 → 7개')
    expect(nameInput()).toHaveValue('')
    expect(submit()).toBeDisabled()
    await user.type(nameInput()!, 'sim-live')
    await user.click(submit())
    expect(bodies(stub)).toEqual([
      { expect: { profile: 'sim-live', version: 1 }, value: 7, confirm_profile: 'sim-live' },
    ])
  })
})

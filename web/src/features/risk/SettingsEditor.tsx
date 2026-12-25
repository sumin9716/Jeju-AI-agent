/** 거래를 멈추지 않고 바꿀 수 있는 설정. 어떤 줄이 있고 무엇을 받는지는 서버의 명세가 정한다. */
import { useQuery } from '@tanstack/react-query'
import { Fragment, type ReactNode } from 'react'
import { q } from '../../api/keys.ts'
import { Banner, Card, EnumChip, QueryBoundary } from '../../components/ui/index.ts'
import { DASH } from '../../lib/format.ts'
import { SETTING_SOURCE_LABEL } from '../../lib/labels.ts'
import { DialogButton } from './DialogButton.tsx'
import { SettingDialog } from './SettingDialog.tsx'
import { choicesFirst, currentText, isEditable, rangeText, type Setting } from './settingValue.ts'
import { When } from './cells.tsx'

export function SettingsEditor() {
  const query = useQuery(q.settings.runtime())
  return (
    <Card title="런타임 설정">
      <QueryBoundary query={query} isEmpty={(data) => data.items.length === 0}>
        {({ config_written_at, items }) => (
          <div className="grid gap-3">
            {config_written_at === null && (
              <Banner tone="warning" title="트레이더가 아직 설정을 기록하지 않아 지금 값을 알 수 없습니다" />
            )}
            {/* `relative`가 없으면 머리글의 숨긴 글자를 이 상자가 자르지 못해, 표가 넓을 때 문서 전체가 옆으로 밀린다. */}
            <div className="relative overflow-x-auto wrap-break-word">
              <table className="w-full border-collapse text-table">
                <caption className="sr-only">런타임 설정</caption>
                <thead>
                  <tr className="text-left text-ink-2 shadow-[inset_0_-1px_0_var(--color-axis)]">
                    <Head text="설정" />
                    <Head text="지금 값" />
                    <Head text="범위" wideOnly />
                    <Head text="출처" wideOnly />
                    <Head text="바꾼 시각과 주체" wideOnly />
                    <th scope="col" className="px-2 py-1.5">
                      <span className="sr-only">변경</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {choicesFirst(items).map((item) => (
                    <SettingRow key={item.key} item={item} />
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </QueryBoundary>
    </Card>
  )
}

/** 긴 키가 버튼을 화면 밖으로 밀지 않게, 밑줄 뒤에서 줄을 바꿀 수 있게 한다. */
function breakable(key: string): ReactNode {
  return key.split('_').map((part, i) => (
    <Fragment key={part + i}>
      {i > 0 && (
        <>
          _<wbr />
        </>
      )}
      {part}
    </Fragment>
  ))
}

/** 좁은 화면에서는 이름, 값, 버튼만 남긴다. 옆으로 밀어야 버튼이 나오는 표는 쓸 수 없다. */
const WIDE_ONLY = 'hidden md:table-cell'

function Head({ text, wideOnly = false }: { text: string; wideOnly?: boolean }) {
  return (
    <th scope="col" className={`px-2 py-1.5 font-normal whitespace-nowrap ${wideOnly ? WIDE_ONLY : ''}`}>
      {text}
    </th>
  )
}

function SettingRow({ item }: { item: Setting }) {
  const { key, label_ko, source, updated_at, updated_by } = item
  return (
    <tr data-testid={`settings-row-${key}`} className="border-b border-hairline last:border-b-0">
      <th scope="row" className="px-2 py-2 text-left font-normal">
        <span className="block text-body">{label_ko}</span>
        <code className="block font-mono text-caption text-ink-2">{breakable(key)}</code>
      </th>
      <td className="px-2 py-2 text-body font-bold tabular-nums">{currentText(item)}</td>
      <td className={`px-2 py-2 text-ink-2 tabular-nums ${WIDE_ONLY}`}>{rangeText(item) ?? DASH}</td>
      <td className={`px-2 py-2 ${WIDE_ONLY}`}>
        <EnumChip value={source} labels={SETTING_SOURCE_LABEL} />
      </td>
      <td className={`px-2 py-2 ${WIDE_ONLY}`}>
        <When at={updated_at} />
        {updated_by !== null && <span className="block text-caption text-ink-2">{updated_by}</span>}
      </td>
      <td className="px-2 py-2 text-right">
        <DialogButton
          type="settings.set"
          label="변경"
          ariaLabel={`${label_ko} 변경`}
          size="sm"
          disabledReason={isEditable(item) ? null : '이 화면이 모르는 종류의 설정입니다'}
        >
          {(close) => <SettingDialog item={item} onClose={close} />}
        </DialogButton>
      </td>
    </tr>
  )
}

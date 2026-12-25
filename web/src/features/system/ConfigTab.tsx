/** `구성` 탭: 두 프로세스가 실제로 쓰는 설정과 그 출처. */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  Card,
  Checkbox,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  FilterBar,
  QueryBoundary,
  TextField,
} from '../../components/ui/index.ts'
import { fmtInt } from '../../lib/format.ts'
import { SETTING_SOURCE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import type { IsoInstant } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { Code, NameCell, RealClock, When } from './parts.tsx'
import { plainText } from './terms.ts'

type Item = Schemas['ConfigItemOut']

const COLUMNS: readonly Column<Item>[] = [
  {
    id: 'name',
    header: '설정',
    width: '50%',
    cell: (item) => (
      <NameCell item={item}>
        {item.runtime && (
          <Link
            to="/risk"
            aria-label={`${item.name} 바꾸러 가기`}
            className="justify-self-start text-caption underline decoration-axis underline-offset-4 hover:decoration-ink"
          >
            리스크 화면에서 바꿀 수 있습니다
          </Link>
        )}
      </NameCell>
    ),
  },
  { id: 'value', header: '값', cell: (item) => <Code>{item.value === null ? null : plainText(item.value)}</Code> },
  { id: 'default', header: '기본값', cell: (item) => <Code>{item.default_text}</Code> },
  { id: 'source', header: '출처', cell: (item) => <EnumChip value={item.source} labels={SETTING_SOURCE_LABEL} /> },
]

/** 받은 순서를 지키며 절마다 묶는다. */
function sectionsOf(items: readonly Item[]): [title: string, items: Item[]][] {
  const sections = new Map<string, Item[]>()
  for (const item of items) {
    const section = sections.get(item.section_title_ko)
    if (section === undefined) sections.set(item.section_title_ko, [item])
    else section.push(item)
  }
  return [...sections]
}

export function ConfigTab() {
  const config = useQuery(q.system.config())
  // 라우터는 주소를 늦게 바꾼다. 칸을 주소에 바로 묶으면 그 사이 옛 글자로 되돌아가 한글 조합이 깨지고 빨리 친 글자가 빠진다.
  const [param, setParam] = useQueryParam('q', '')
  const [text, setText] = useState(param)
  const search = (next: string) => {
    setText(next)
    setParam(next === '' ? null : next)
  }
  const [changed, setChanged] = useQueryParam('changed', '')
  const changedOnly = changed === '1'
  const needle = text.trim().toLowerCase()
  const shown = (item: Item) =>
    (!changedOnly || (item.source !== null && item.source !== 'default')) &&
    (needle === '' || `${item.name} ${item.description_ko}`.toLowerCase().includes(needle))
  const reset = () => {
    search('')
    setChanged(null)
  }
  return (
    <>
      <FilterBar onReset={text === '' && changed === '' ? undefined : reset}>
        <TextField
          label="설정 찾기"
          value={text}
          onChange={search}
          placeholder="이름이나 설명"
          size={24}
        />
        <Checkbox label="기본값이 아닌 것만" value={changedOnly} onChange={(on) => setChanged(on ? '1' : null)} />
      </FilterBar>
      <QueryBoundary query={config}>
        {({ api, trader, trader_written_at: writtenAt }) => (
          <div className="grid grid-cols-1 gap-4">
            <Card title="API">
              <Sections items={api.filter(shown)} process="API" />
            </Card>
            <Card title="트레이더" actions={writtenAt === null ? undefined : <WrittenAt at={writtenAt} />}>
              {trader.length === 0 || writtenAt === null ? (
                <EmptyState
                  title="트레이더가 아직 구성을 기록하지 않았습니다"
                  hint="트레이더가 시작 절차를 마치면 보입니다."
                />
              ) : (
                <Sections items={trader.filter(shown)} process="트레이더" />
              )}
            </Card>
          </div>
        )}
      </QueryBoundary>
    </>
  )
}

/** 시작할 때 한 번 적으므로 며칠 전일 수 있다. 날짜까지 보인다. */
function WrittenAt({ at }: { at: IsoInstant }) {
  return (
    <span className="text-caption text-ink-2">
      기록 <When at={at} /> <RealClock />
    </span>
  )
}

function Sections({ items, process }: { items: readonly Item[]; process: string }) {
  if (items.length === 0) return <EmptyState title="조건에 맞는 설정이 없습니다" />
  return (
    <div className="grid grid-cols-1 gap-6">
      {sectionsOf(items).map(([title, section]) => (
        <section key={title}>
          <h3 className="mb-1 font-bold">
            {title} <span className="font-normal text-ink-2">{fmtInt(section.length)}개</span>
          </h3>
          <DataTable caption={`${process} · ${title}`} columns={COLUMNS} rows={section} rowKey={(item) => item.name} />
        </section>
      ))}
    </div>
  )
}

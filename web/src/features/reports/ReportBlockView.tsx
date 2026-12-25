/**
 * 리포트 블록 하나. 블록의 종류를 모르고 값의 모양만 보고 그린다. 리포트에 새 지표나 표가 생겨도 화면을
 * 고치지 않기 위해서다. 그래서 약속(`notify_reporting.md` 5.4절)을 벗어난 JSON이 와도 던지지 않고 보인다.
 */
import { Fragment, type ReactNode } from 'react'
import { Card, type Column, DataTable, JsonView, KeyValueList, SignedNumber } from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtPct, fmtUsdMicros } from '../../lib/format.ts'
import { labelOf } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDateTime } from '../../lib/time.ts'
import { REPORT_KEY_LABEL } from './terms.ts'

type Scalar = string | number | boolean | null
type FlatRow = Record<string, Scalar>

/** 자산 곡선처럼 수백 행인 표가 다음 블록을 화면 밖으로 밀어내지 않게 한다. */
const TABLE_MAX_HEIGHT_PX = 360

/** `Date.parse`는 '5'도 날짜로 읽는다. ISO 시각처럼 생긴 글자만 시각으로 본다. */
const INSTANT_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/

export function ReportBlockView({ block }: { block: Schemas['ReportBlockOut'] }) {
  return (
    <Card title={block.title_ko}>
      <BlockData data={block.data} />
    </Card>
  )
}

/**
 * 지표 → 표 → 메모(`notes`)의 순서로 그린다. 약속대로 온 블록이면 받은 순서와 같다. 원장이 키를 이름순으로 바꿔
 * 저장해도(W2-26-03) 지표가 표의 앞뒤로 쪼개지지 않는다. 같은 모양끼리는 받은 순서를 지킨다.
 */
function BlockData({ data }: { data: unknown }) {
  if (!isObject(data)) return <JsonView value={data} />
  const entries = Object.entries(data)
  if (entries.length === 0) return <Nothing />
  const scalars = entries.flatMap(([key, value]) =>
    isScalar(value) ? [{ label: <KeyName name={key} />, value: scalarNode(key, value) }] : [],
  )
  const others = entries
    .filter(([, value]) => !isScalar(value))
    .toSorted(([a], [b]) => Number(a === 'notes') - Number(b === 'notes'))
  return (
    <div className="flex flex-col gap-4">
      {scalars.length > 0 && <KeyValueList columns={3} items={scalars} />}
      {others.map(([key, value]) => (
        <section key={key} className="min-w-0">
          <h3 className="mb-1 text-ink-2">
            <KeyName name={key} />
          </h3>
          <Collection name={key} value={value} />
        </section>
      ))}
    </div>
  )
}

/** 사전에 없는 키는 받은 이름 그대로다. 좁으면 단어의 가운데가 아니라 밑줄 뒤에서 꺾이게 한다. */
function KeyName({ name }: { name: string }) {
  if (Object.hasOwn(REPORT_KEY_LABEL, name)) return <>{REPORT_KEY_LABEL[name]}</>
  return (
    <code className="font-mono text-caption">
      {name.split(/(?<=_)/).map((word, i) => (
        <Fragment key={i}>
          {word}
          <wbr />
        </Fragment>
      ))}
    </code>
  )
}

function Collection({ name, value }: { name: string; value: unknown }) {
  if (!Array.isArray(value)) return <JsonView value={value} />
  if (value.length === 0) return <Nothing />
  if (value.every(isFlatRow)) return <RowTable name={name} rows={value} />
  if (value.every(isScalar)) {
    return (
      <ul className="list-disc pl-5 text-table">
        {value.map((entry, i) => (
          <li key={i}>{scalarNode(name, entry)}</li>
        ))}
      </ul>
    )
  }
  return <JsonView value={value} />
}

function Nothing() {
  return <p className="text-table text-ink-2">없음</p>
}

function RowTable({ name, rows }: { name: string; rows: readonly FlatRow[] }) {
  return (
    <DataTable
      caption={labelOf(REPORT_KEY_LABEL, name)}
      columns={columnsOf(rows)}
      rows={rows.map((cells, index) => ({ index, cells }))}
      rowKey={(row) => row.index}
      maxHeight={TABLE_MAX_HEIGHT_PX}
    />
  )
}

/** 열은 첫 행의 키다. 약속과 달리 뒤의 행에만 있는 키가 있으면 숨기지 않고 뒤에 붙인다. */
function columnsOf(rows: readonly FlatRow[]): Column<{ index: number; cells: FlatRow }>[] {
  const keys = [...new Set(rows.flatMap((row) => Object.keys(row)))]
  return keys.map((key) => ({
    id: key,
    header: <KeyName name={key} />,
    align: isNumeric(rows.map((row) => cellOf(row, key))) ? 'right' : 'left',
    cell: ({ cells }) => <span className={cellClass(key)}>{scalarNode(key, cellOf(cells, key))}</span>,
  }))
}

/** 숫자이거나 소수점이 있는 숫자 글자뿐인가. 종목 코드(`005930`)는 숫자처럼 생겼어도 글자다. */
function isNumeric(values: readonly Scalar[]): boolean {
  const known = values.filter((value) => value !== null)
  return known.length > 0 && known.every((value) => typeof value === 'number' || /^-?\d+\.\d+$/.test(String(value)))
}

/** 행에 없는 키는 null로 본다. `constructor`처럼 객체가 물려받은 이름을 값으로 읽지 않는다. */
function cellOf(row: FlatRow, key: string): Scalar {
  return Object.hasOwn(row, key) ? (row[key] ?? null) : null
}

/** 글은 읽을 만한 폭에서 줄을 바꾸고, 코드와 시각은 토막 내지 않는다. */
function cellClass(key: string): string {
  return key.endsWith('_ko') ? 'block min-w-72' : 'whitespace-nowrap'
}

/** 단위는 키의 접미사가 말한다. 접미사와 값의 타입이 어긋나면 받은 글자를 그대로 보인다. */
function scalarNode(key: string, value: Scalar): ReactNode {
  if (value === null) return DASH
  if (typeof value === 'number') {
    if (key.endsWith('_krw')) return key.includes('pnl') ? <SignedNumber value={value} kind="krw" /> : fmtKRW(value)
    if (key.endsWith('_usd_micros')) return fmtUsdMicros(value)
  }
  if (key.endsWith('_pct') && typeof value !== 'boolean') return fmtPct(String(value))
  if (key.endsWith('_at') && typeof value === 'string' && INSTANT_RE.test(value)) return <Instant at={value} />
  return String(value)
}

function Instant({ at }: { at: string }) {
  const text = fmtDateTime(at)
  // 모양은 시각인데 없는 날짜면 대시 대신 받은 글자를 보인다.
  if (text === DASH) return <>{at}</>
  return (
    <time dateTime={at} className="tabular-nums">
      {text}
    </time>
  )
}

function isScalar(value: unknown): value is Scalar {
  return value === null || ['string', 'number', 'boolean'].includes(typeof value)
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isFlatRow(value: unknown): value is FlatRow {
  return isObject(value) && Object.values(value).every(isScalar)
}

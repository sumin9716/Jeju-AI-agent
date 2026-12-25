/** 종목 차단. 운영자가 건 것만 여기서 풀 수 있고, 자동으로 걸린 것은 원인을 해결하는 화면에서 풀린다. */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import { CommandDialog } from '../../commands/index.ts'
import {
  Card,
  type Column,
  DataTable,
  EmptyState,
  EnumChip,
  QueryBoundary,
  SegmentedControl,
  SymbolCell,
  TextField,
} from '../../components/ui/index.ts'
import { DASH } from '../../lib/format.ts'
import { BLOCK_SCOPE_LABEL, SYMBOL_BLOCK_REASON_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { DialogButton } from './DialogButton.tsx'
import { Note, When } from './cells.tsx'

type Block = Schemas['SymbolBlockOut']
type Scope = Schemas['BlockScope']

const SYMBOL_RE = /^[0-9A-Z]{6}$/
const NOTE_MAX = 200
const LINK = 'underline decoration-axis underline-offset-4 hover:decoration-ink'

const COLUMNS: readonly Column<Block>[] = [
  {
    id: 'symbol',
    header: '종목',
    cell: (b) => <SymbolCell symbol={b.symbol} name={b.name} to={`/market/${b.symbol}`} />,
  },
  { id: 'reason', header: '사유', cell: (b) => <EnumChip value={b.reason} labels={SYMBOL_BLOCK_REASON_LABEL} /> },
  { id: 'scope', header: '범위', cell: (b) => <EnumChip value={b.scope} labels={BLOCK_SCOPE_LABEL} /> },
  { id: 'note', header: '메모', cell: (b) => <Note text={b.note} /> },
  { id: 'created', header: '생성', cell: (b) => <When at={b.created_at} /> },
  {
    id: 'expires',
    header: '만료',
    cell: (b) => (
      <span className="flex flex-wrap items-center gap-x-2">
        <When at={b.expires_at} />
        {!b.active && <span className="chip">만료됨</span>}
      </span>
    ),
  },
  {
    id: 'order',
    header: '관련 주문',
    cell: (b) =>
      b.ref_order_id === null ? (
        <span className="text-ink-2">{DASH}</span>
      ) : (
        <Link to={`/orders?order=${b.ref_order_id}`} className={LINK}>
          주문 {b.ref_order_id}
        </Link>
      ),
  },
  { id: 'release', header: '해제', align: 'right', cell: (b) => <Release block={b} /> },
]

export function BlocksTable() {
  const query = useQuery(q.risk.blocks())
  return (
    <Card
      title="종목 차단"
      actions={
        <DialogButton type="symbol.block" label="종목 차단" testId="btn-block">
          {(close) => <BlockDialog onClose={close} />}
        </DialogButton>
      }
    >
      <QueryBoundary
        query={query}
        isEmpty={(data) => data.items.length === 0}
        empty={<EmptyState title="차단된 종목이 없습니다" hint="차단하면 그 종목을 새로 사지 않습니다" />}
      >
        {({ items }) => <DataTable caption="종목 차단 목록" columns={COLUMNS} rows={items} rowKey={(b) => b.id} />}
      </QueryBoundary>
    </Card>
  )
}

/** 자동으로 걸린 차단이 풀리는 길. 사유가 늘면 타입 검사가 여기를 가리킨다. */
const RELEASED_BY = {
  UNKNOWN_ORDER: 'order',
  AMBIGUOUS_ADOPTION: 'order',
  TRIPWIRE: 'order',
  FOREIGN_ORDER: 'reconcile',
  POSITION_MISMATCH: 'reconcile',
  UNEXPECTED_POSITION: 'reconcile',
  SIDE_MISMATCH: 'reconcile',
  FILL_EXCESS: 'reconcile',
  SYMBOL_REJECTED: 'expiry',
  // 푸는 명령이 없다. 다음 날 0시에 만료된다(execution.md 6.3절).
  LATE_ADOPTION: 'expiry_only',
  OPERATOR: 'operator',
} satisfies Record<Schemas['SymbolBlockReason'], string>

/**
 * 서버의 차단 해제는 종목의 `OPERATOR` 차단만 푼다. 다른 사유의 줄에 같은 버튼을 두면 거절되거나,
 * 같은 종목에 운영자가 따로 건 차단이 대신 풀린다. 그래서 버튼 대신 푸는 길을 보인다.
 */
function Release({ block }: { block: Block }) {
  const { symbol, name, reason, ref_order_id, expires_at } = block
  switch (RELEASED_BY[reason]) {
    case 'operator':
      return (
        <DialogButton type="symbol.unblock" label="해제" ariaLabel={`${name ?? symbol} 차단 해제`} size="sm">
          {(close) => <UnblockDialog block={block} onClose={close} />}
        </DialogButton>
      )
    case 'order':
      return (
        <Link to={ref_order_id === null ? '/orders' : `/orders?order=${ref_order_id}`} className={LINK}>
          주문을 해소하면 풀림
        </Link>
      )
    case 'reconcile':
      return (
        <Link to="/system?tab=reconcile" className={LINK}>
          대사 차이를 해소하면 풀림
        </Link>
      )
    case 'expiry':
      return <span className="text-ink-2">만료되면 풀림</span>
    default:
      return <span className="text-ink-2">해제 명령 없음{expires_at !== null && ' — 만료되면 풀림'}</span>
  }
}

function UnblockDialog({ block, onClose }: { block: Block; onClose: () => void }) {
  const [note, setNote] = useState('')
  const { symbol, name, scope } = block
  return (
    <CommandDialog
      type="symbol.unblock"
      open
      onClose={onClose}
      input={{ path: { symbol }, body: { scope, note: note.trim() || null } }}
      lines={[`${name === null ? symbol : `${name}(${symbol})`}에 운영자가 건 차단(${BLOCK_SCOPE_LABEL[scope]})을 풉니다`]}
    >
      <NoteField value={note} onChange={setNote} />
    </CommandDialog>
  )
}

const SCOPES = (['ENTRY', 'ALL'] as const).map((value) => ({ value, label: BLOCK_SCOPE_LABEL[value] }))

/** `전체`가 손절까지 막는다는 것은 이름만으로 알 수 없다. */
const SCOPE_EFFECT: Record<Scope, string> = {
  ALL: '새로 사지 않고, 보유분의 손절·익절과 수동 청산도 나가지 않습니다',
  ENTRY: '새로 사지 않습니다. 보유분의 손절·익절과 청산은 계속합니다',
}

/** 처음 범위는 `신규 진입만`이다. `전체`는 이미 가진 종목의 손절까지 멈추므로 사람이 골라야 한다. */
function BlockDialog({ onClose }: { onClose: () => void }) {
  const [symbol, setSymbol] = useState('')
  const [scope, setScope] = useState<Scope>('ENTRY')
  const [note, setNote] = useState('')
  const wrong = symbol.length >= 6 && !SYMBOL_RE.test(symbol)
  return (
    <CommandDialog
      type="symbol.block"
      open
      onClose={onClose}
      input={SYMBOL_RE.test(symbol) ? { path: {}, body: { symbol, scope, note: note.trim() || null } } : null}
      danger={scope === 'ALL'}
      lines={[SCOPE_EFFECT[scope]]}
    >
      <TextField
        label="종목 코드"
        value={symbol}
        onChange={(v) => setSymbol(v.trim().toUpperCase())}
        hint="숫자·영문 대문자 6자리(예: 005930)"
        error={wrong ? '종목 코드는 숫자·영문 대문자 6자리입니다' : undefined}
        autoComplete="off"
        spellCheck={false}
      />
      <SegmentedControl label="범위" options={SCOPES} value={scope} onChange={setScope} />
      <NoteField value={note} onChange={setNote} />
    </CommandDialog>
  )
}

function NoteField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return <TextField label="메모(선택)" value={value} onChange={onChange} maxLength={NOTE_MAX} autoComplete="off" />
}

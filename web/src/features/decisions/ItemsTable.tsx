import { Fragment, type MouseEvent, type ReactNode, useId, useState } from 'react'
import { Link } from 'react-router'
import { Button, Card, EmptyState, EnumChip, Icon, SymbolCell } from '../../components/ui/index.ts'
import { DASH, fmtInt, fmtKRW, fmtPct } from '../../lib/format.ts'
import {
  CONVICTION_LABEL,
  DECISION_ACTION_LABEL,
  DECISION_ITEM_KIND_LABEL,
  ENTRY_STYLE_LABEL,
  labelOf,
  SIZE_BUCKET_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { EvidenceTags, ItemVerdict, Outcomes } from './parts.tsx'
import { DECISION_ACTION_TONE } from './terms.ts'

type Item = Schemas['DecisionItemOut']

const HEADERS: readonly { label: string; right?: boolean }[] = [
  { label: '구분' },
  { label: '종목' },
  { label: '행동' },
  { label: '검증 결과' },
  { label: '확신도' },
  { label: '크기' },
  { label: '손절', right: true },
  { label: '익절', right: true },
  { label: '기대 변동', right: true },
  { label: '근거 꼬리표' },
  { label: '의도' },
]

/** 모델이 낸 항목과 검증기의 처리. 근거는 길어서 행을 펼쳐 읽는다(그래서 `DataTable`을 쓰지 않는다). */
export function ItemsTable({ items }: { items: readonly Item[] }) {
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set())
  const allOpen = items.every((item) => opened.has(item.item_id))
  const toggle = (id: string) =>
    setOpened((prev) => {
      const next = new Set(prev)
      if (!next.delete(id)) next.add(id)
      return next
    })

  if (items.length === 0) {
    return (
      <Card title="판단 항목">
        <EmptyState title="판단한 항목이 없습니다" hint="보유 종목도, 진입하자는 후보도 없었습니다." />
      </Card>
    )
  }
  return (
    <Card
      title="판단 항목"
      actions={
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setOpened(new Set(allOpen ? [] : items.map((item) => item.item_id)))}
        >
          {allOpen ? '근거 모두 접기' : '근거 모두 펼치기'}
        </Button>
      }
    >
      {/* `relative`가 없으면 절대 위치인 숨긴 제목(`sr-only`)이 이 상자의 스크롤을 빠져나간다. */}
      <div className="@container relative overflow-x-auto wrap-break-word">
        <table className="w-full border-collapse text-table">
          <caption className="sr-only">판단 항목과 검증 결과</caption>
          <thead>
            <tr className="border-b border-axis text-left text-ink-2">
              <th scope="col" className="w-9 py-1.5">
                <span className="sr-only">펼치기</span>
              </th>
              {HEADERS.map((h) => (
                <th
                  key={h.label}
                  scope="col"
                  className={`px-2 py-1.5 font-normal whitespace-nowrap ${h.right === true ? 'text-right' : ''}`}
                >
                  {h.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <ItemRows
                key={item.item_id}
                item={item}
                open={opened.has(item.item_id)}
                onToggle={() => toggle(item.item_id)}
              />
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function ItemRows({ item, open, onToggle }: { item: Item; open: boolean; onToggle: () => void }) {
  const detailId = useId()
  const clickRow = (event: MouseEvent) => {
    // 행 안의 링크와 단추는 제 일만 하고, 사유를 복사하려고 글자를 끌어 고른 것은 누른 것이 아니다.
    if (event.target instanceof Element && event.target.closest('a, button') !== null) return
    if (getSelection()?.type === 'Range') return
    onToggle()
  }
  return (
    <Fragment>
      <tr
        className={`cursor-pointer hover:bg-raised ${open ? '' : 'border-b border-hairline last:border-b-0'}`}
        onClick={clickRow}
      >
        <td>
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? detailId : undefined}
            aria-label={`${item.name ?? item.symbol} 근거`}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded text-ink-2 hover:text-ink"
            onClick={onToggle}
          >
            <Icon name={open ? 'chevron-down' : 'chevron-right'} />
          </button>
        </td>
        <td className="px-2 py-2">
          <EnumChip value={item.kind} labels={DECISION_ITEM_KIND_LABEL} />
        </td>
        <td className="px-2 py-2">
          <SymbolCell symbol={item.symbol} name={item.name} to={`/market/${item.symbol}`} />
        </td>
        <td className="px-2 py-2">
          <EnumChip value={item.action} labels={DECISION_ACTION_LABEL} tones={DECISION_ACTION_TONE} />
        </td>
        <td className="px-2 py-2">
          <ItemVerdict item={item} />
        </td>
        <td className="px-2 py-2">
          <EnumChip value={item.conviction} labels={CONVICTION_LABEL} />
        </td>
        <td className="px-2 py-2">
          <EnumChip value={item.size_bucket} labels={SIZE_BUCKET_LABEL} />
        </td>
        <td className="num px-2 py-2">
          <StopCell item={item} />
        </td>
        <td className="num px-2 py-2">{fmtPct(item.take_profit_pct)}</td>
        <td className="num px-2 py-2">{fmtPct(item.expected_move_pct)}</td>
        <td className="px-2 py-2">
          <EvidenceTags tags={item.evidence} />
        </td>
        <td className="px-2 py-2 whitespace-nowrap">
          {item.intent_id === null ? (
            <span className="text-ink-2">{DASH}</span>
          ) : (
            <Link
              to={`/orders/${item.intent_id}`}
              aria-label={`${item.name ?? item.symbol} 의도 보기`}
              className="-my-1 py-1 underline decoration-axis underline-offset-4 hover:decoration-ink"
            >
              보기
            </Link>
          )}
        </td>
      </tr>
      {open && (
        <tr id={detailId} className="border-b border-hairline last:border-b-0">
          <td />
          <td colSpan={HEADERS.length} className="px-2 pt-0.5 pb-3">
            {/* 표가 옆으로 밀려도 근거는 보이는 폭 안에서 읽힌다. */}
            <div className="sticky left-2 max-w-[calc(100cqw-3.5rem)]">
              <Reasoning item={item} />
            </div>
          </td>
        </tr>
      )}
    </Fragment>
  )
}

/** 보유 종목의 손절 조임은 진입 손절과 기준이 다르다(현재가에서 잰다). 어느 쪽인지 적는다. */
function StopCell({ item }: { item: Item }) {
  if (item.new_stop_loss_pct === null) return <>{fmtPct(item.stop_loss_pct)}</>
  return (
    <>
      {fmtPct(item.new_stop_loss_pct)}
      <span className="block text-caption text-ink-2">현재가 아래</span>
    </>
  )
}

function Reasoning({ item }: { item: Item }) {
  const terms = [
    item.entry_style !== null && `진입 방식 ${labelOf(ENTRY_STYLE_LABEL, item.entry_style)}`,
    item.max_hold_days !== null && `최대 보유 ${fmtInt(item.max_hold_days)}거래일`,
    item.ref_price !== null && `기준가 ${fmtKRW(item.ref_price)}`,
  ].filter((term) => term !== false)
  return (
    <dl className="grid grid-cols-[6rem_minmax(0,1fr)] gap-x-3 gap-y-1.5">
      <Line label="근거">{item.text_ko ?? DASH}</Line>
      {item.invalidation_ko !== null && <Line label="무효 조건">{item.invalidation_ko}</Line>}
      {terms.length > 0 && <Line label="조건">{terms.join(' · ')}</Line>}
      {item.outcomes.length > 0 && (
        <Line label="비용 뺀 수익률">
          <Outcomes outcomes={item.outcomes} />
        </Line>
      )}
    </dl>
  )
}

function Line({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-ink-2">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </>
  )
}

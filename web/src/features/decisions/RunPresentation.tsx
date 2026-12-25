import { type UseQueryResult, useQuery } from '@tanstack/react-query'
import { type ReactNode, type Ref, type RefObject, useId, useLayoutEffect, useRef } from 'react'
import { q } from '../../api/keys.ts'
import { Button, EnumChip, QueryBoundary, SignedNumber, StatusBadge } from '../../components/ui/index.ts'
import { PRESENT_INPUT_CHARS } from '../../config.ts'
import { DASH, fmtInt, fmtKRW, fmtQty } from '../../lib/format.ts'
import {
  CONVICTION_LABEL,
  DECISION_ACTION_LABEL,
  INTENT_RESULT_LABEL,
  INTENT_STATE_LABEL,
  INTENT_STATE_TONE,
  labelOf,
  MARKET_VIEW_LABEL,
  modeOf,
  OUTCOME_HORIZON_LABEL,
  SKIP_REASON_LABEL,
} from '../../lib/labels.ts'
import { getBootMeta } from '../../lib/runtime.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtTime, fmtTimeShort } from '../../lib/time.ts'
import { useQueryParam } from '../../lib/url.ts'
import { ChipRow, EvidenceTags, FallbackChip, ItemVerdict, Mono, NoSnapshot, RunBoundary } from './parts.tsx'
import { DECISION_ACTION_TONE, INTENT_RESULT_TONE, intentReason } from './terms.ts'

type Detail = Schemas['RunDetailOut']
type Run = Schemas['RunOut']

/**
 * 이 화면은 1280×720에 맞춘 한 장이다. 창이 더 크면 여백을 늘리지 않고 통째로 키운다. 그래야 프로젝터에 띄워도
 * 뒷자리에서 글이 읽힌다.
 */
const FIT_TO_WINDOW =
  '[--fit:1] min-[90rem]:[@media(min-height:50.625rem)]:[--fit:1.125] min-[100rem]:[@media(min-height:56.25rem)]:[--fit:1.25] min-[120rem]:[@media(min-height:67.5rem)]:[--fit:1.5] min-[160rem]:[@media(min-height:90rem)]:[--fit:2] xl:[zoom:var(--fit)] xl:h-[calc((100dvh-2.5rem)/var(--fit))]'

/**
 * 칸 안에 더 있으면 아래 끝에 그늘을 드리운다. 스크롤 막대를 감추는 기기에서는 잘린 줄 모르고 지나간다. 앞의 배경은
 * 내용과 함께 움직여, 끝까지 보이면 뒤의 그늘을 덮는다. 그늘의 폭이 조금 좁은 것은 확대했을 때 반올림으로 옆이
 * 비어져 나오지 않게 하려는 것이다.
 */
const SHADE_IF_MORE =
  'xl:[background:linear-gradient(var(--color-surface),var(--color-surface))_bottom/100%_1rem_no-repeat_local,linear-gradient(transparent,var(--color-axis))_bottom/calc(100%_-_4px)_0.75rem_no-repeat]'

/** 가장 긴 근거(600자)도 이 줄 수 안에 든다. */
const MAX_LINES = 30

/**
 * 판단 한 건을 한 장으로 보이는 읽기 전용 화면(발표 자료의 갈무리와 인쇄용). 셸이 메뉴와 배너를 감추므로
 * 모드 문구와 돌아가는 단추를 여기서 그린다. 조회에 실패해도 둘은 남는다.
 */
export function RunPresentation({ runId }: { runId: string }) {
  const query = useQuery(q.runs.detail(runId))
  const [, setView] = useQueryParam('view', '')
  const mode = modeOf(getBootMeta())
  const run = query.data?.run
  return (
    <article
      data-testid="present-view"
      className={`grid gap-3 xl:grid-rows-[auto_minmax(0,1fr)] print:block print:h-auto print:space-y-3 print:[zoom:0.8] ${FIT_TO_WINDOW}`}
    >
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h1 className="text-title font-bold">
          판단 기록{run !== undefined && ` — ${fmtDate(run.trade_date)} ${fmtTimeShort(run.started_at)}`}
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={mode.tone} label={mode.text} />
          <Button className="no-print" onClick={() => window.print()}>
            인쇄
          </Button>
          <Button className="no-print" onClick={() => setView(null)}>
            일반 보기
          </Button>
        </div>
      </header>
      {/* 조회 틀의 상자를 세로로 나눠 쓴다. 위에 "갱신 실패"가 붙으면 그만큼 본문이 줄어 바닥 줄이 밀려나지 않는다. */}
      <div className="xl:min-h-0 xl:*:flex xl:*:h-full xl:*:flex-col print:*:block print:*:h-auto">
        {/* 스냅샷은 폴링하지 않는다. 도는 중에 "아직 없다"를 받았으면 상태가 바뀔 때 다시 묻는다. */}
        <RunBoundary query={query}>{(detail) => <Sheet key={detail.run.status} detail={detail} />}</RunBoundary>
      </div>
    </article>
  )
}

/**
 * 왼쪽에서 오른쪽으로 입력 → 판단 → 심사와 결과. 세 열이 다 들어가는 폭(`xl`, 1280)부터 한 화면에 가두고 그보다
 * 좁으면 쌓는다. 인쇄에서는 같은 세 열을 줄여 A4 한 장에 담는다. 인쇄할 때의 폭은 브라우저마다 달리 재므로 `xl`에
 * 기대지 않고 따로 적는다. 다 담기지 않으면 쪽을 넘기는데, 스크롤 상자나 flex 안에서는 글이 통째로 밀려나서
 * 인쇄에서는 모두 블록으로 푼다.
 */
function Sheet({ detail }: { detail: Detail }) {
  const { run, decision, items, llm_calls: calls } = detail
  const judged = useRef<HTMLDivElement>(null)
  useFittedLines(judged, items)
  // 건너뛴 실행만 스냅샷이 없다는 것을 미리 안다. 나머지는 서버가 답한다(`NoSnapshot`).
  const skipped = run.skip_reason !== null
  const snapshot = useQuery({ ...q.runs.snapshot(run.run_id), enabled: !skipped })
  return (
    <div className="flex flex-col gap-3 xl:min-h-0 xl:flex-1 print:block print:space-y-3">
      <div className="grid gap-3 xl:min-h-0 xl:flex-1 xl:grid-cols-[minmax(0,17fr)_minmax(0,22fr)_minmax(0,25fr)] xl:grid-rows-[minmax(0,1fr)] print:grid-cols-[minmax(0,17fr)_minmax(0,22fr)_minmax(0,25fr)] print:grid-rows-none">
        <Panel no={1} title="입력">
          {skipped ? <NoSnapshot run={run} /> : <Input run={run} query={snapshot} />}
        </Panel>
        <Panel no={2} title="모델 판단" bodyRef={judged}>
          <Judgement detail={detail} />
        </Panel>
        {/* 심사 칸은 내용만큼 갖고 결과 칸이 나머지를 받는다. 항목이 많아도 결과가 밀려나지는 않는다. */}
        <div className="grid gap-3 xl:min-h-0 xl:grid-rows-[minmax(0,auto)_minmax(11rem,1fr)] print:block print:space-y-3">
          <Panel no={3} title="검증 · 리스크">
            <Checks detail={detail} />
          </Panel>
          <Panel no={4} title="결과">
            <Results detail={detail} />
          </Panel>
        </div>
      </div>
      <footer className="flex flex-wrap gap-x-5 text-caption text-ink-2">
        <TraceId label="실행" id={run.run_id} />
        <TraceId label="판단" id={decision?.decision_id ?? null} />
        <TraceId label="스냅샷" id={snapshot.data?.snapshot_id ?? run.snapshot_id} />
        <TraceId label="요청 해시" id={calls[0]?.request_hash.slice(0, 12) ?? null} />
      </footer>
    </div>
  )
}

/**
 * 모든 항목이 한눈에 보이게, 근거를 칸에 들어가는 줄 수까지만 남긴다(`--lines`). 항목의 수도 글의 길이도 실행마다
 * 달라서 재 보고 정한다. 한 줄씩으로도 넘치면 칸 안에서 스크롤한다. 내용대로 늘어나는 좁은 화면과 인쇄에서는
 * 자르지 않는다.
 */
function useFittedLines(body: RefObject<HTMLElement | null>, items: Detail['items']) {
  useLayoutEffect(() => {
    const box = body.current
    if (box === null) return
    const fit = () => {
      for (let lines = MAX_LINES; lines > 0; lines--) {
        box.style.setProperty('--lines', String(lines))
        if (box.scrollHeight <= box.clientHeight) break
      }
    }
    // 관찰을 시작할 때 한 번, 그 뒤로는 창의 크기가 바뀔 때마다 불린다.
    const observer = new ResizeObserver(fit)
    observer.observe(box)
    return () => observer.disconnect()
  }, [body, items])
}

function Panel({
  no,
  title,
  bodyRef,
  children,
}: {
  no: number
  title: string
  bodyRef?: Ref<HTMLDivElement>
  children: ReactNode
}) {
  const titleId = useId()
  return (
    <section aria-labelledby={titleId} className="card flex min-h-0 flex-col p-3 print:block">
      <h2 id={titleId} className="mb-2 flex shrink-0 items-center gap-2 text-section font-bold">
        <span
          aria-hidden
          className="inline-flex size-6 items-center justify-center rounded-full bg-ink text-table text-plane tabular-nums"
        >
          {no}
        </span>
        {title}
      </h2>
      {/* 좁은 화면에서는 넓은 표만 칸 안에서 옆으로 민다. `relative`는 표의 숨긴 제목을 이 안에 가둔다. */}
      <div
        ref={bodyRef}
        className={`relative min-h-0 flex-1 overflow-x-auto text-table xl:overflow-y-auto print:overflow-visible ${SHADE_IF_MORE}`}
      >
        {children}
      </div>
    </section>
  )
}

function Nothing({ children }: { children: ReactNode }) {
  return <p className="text-ink-2">{children}</p>
}

function TraceId({ label, id }: { label: string; id: string | null }) {
  return (
    <span>
      {label} <Mono text={id} />
    </span>
  )
}

function Input({ run, query }: { run: Run; query: UseQueryResult<Schemas['SnapshotOut']> }) {
  return (
    <QueryBoundary query={query} missing={<NoSnapshot run={run} />}>
      {(snapshot) => (
        <>
          <p className="mb-2 text-ink-2">
            기준 <time dateTime={snapshot.as_of}>{fmtTime(snapshot.as_of)}</time> · 약 {fmtInt(snapshot.token_estimate)} 토큰
          </p>
          {/* 한 장에서 가장 작은 글이다. 읽히기보다 모델이 무엇을 받았는지를 보이는 자리라 결과 칸에 폭을 내준다. */}
          <pre className="font-mono text-[11px]/[14px] break-all whitespace-pre-wrap">{excerpt(snapshot.rendered_text)}</pre>
        </>
      )}
    </QueryBoundary>
  )
}

/** 앞부분만. 잘렸으면 말줄임표를 붙이고, 이모지 같은 대리 쌍의 가운데는 자르지 않는다. */
function excerpt(text: string): string {
  if (text.length <= PRESENT_INPUT_CHARS) return text
  return `${text.slice(0, PRESENT_INPUT_CHARS).replace(/[\uD800-\uDBFF]$/, '')}…`
}

function Judgement({ detail: { run, decision, items } }: { detail: Detail }) {
  if (decision === null) {
    if (run.status === 'RUNNING') return <Nothing>판단하는 중입니다.</Nothing>
    return (
      <Nothing>
        {run.skip_reason === null
          ? '판단에 이르지 못한 실행입니다.'
          : `판단하지 않고 넘어갔습니다. 사유: ${labelOf(SKIP_REASON_LABEL, run.skip_reason)}`}
      </Nothing>
    )
  }
  return (
    <>
      <p className="mb-1.5 flex flex-wrap items-center gap-2">
        <Mono text={decision.model_name} />
        <span className="text-ink-2">시장 관점</span>
        <EnumChip value={decision.market_view} labels={MARKET_VIEW_LABEL} />
        {decision.fallback_reason !== null && <FallbackChip reason={decision.fallback_reason} />}
      </p>
      <p className="mb-2 text-body font-bold">{decision.summary_ko}</p>
      {decision.no_entry_reason_ko !== null && <p className="mb-2 text-ink-2">{decision.no_entry_reason_ko}</p>}
      {items.length > 0 && (
        <Table caption="판단 항목" headers={['종목', '행동', '확신도', '근거']}>
          {items.map((item) => (
            <tr key={item.item_id} className="break-inside-avoid border-t border-hairline">
              <Name of={item} width="narrow" />
              <td>
                <EnumChip value={item.action} labels={DECISION_ACTION_LABEL} tones={DECISION_ACTION_TONE} />
              </td>
              <td>
                <EnumChip value={item.conviction} labels={CONVICTION_LABEL} />
              </td>
              <td>
                <span className="block xl:line-clamp-(--lines) print:line-clamp-none">{item.text_ko ?? DASH}</span>
                {item.evidence.length > 0 && <EvidenceTags tags={item.evidence} />}
              </td>
            </tr>
          ))}
        </Table>
      )}
    </>
  )
}

/** 아직 도는 실행에 "없었다"고 하지 않는다. */
function NothingYet({ run, children }: { run: Run; children: string }) {
  return <Nothing>{run.status === 'RUNNING' ? '실행이 끝나면 채워집니다.' : children}</Nothing>
}

/** 항목마다 검증기의 처리와, 거기서 나온 의도의 심사 결과를 한 줄로 잇는다. */
function Checks({ detail: { run, items, intents } }: { detail: Detail }) {
  if (items.length === 0 && intents.length === 0) return <NothingYet run={run}>심사할 항목이 없었습니다.</NothingYet>
  const unlinked = intents.filter((intent) => items.every((item) => item.item_id !== intent.decision_item_id))
  return (
    <Table dense caption="검증과 리스크 심사" headers={['종목', '검증기', '리스크 심사']}>
      {items.map((item) => (
        <tr key={item.item_id} className="border-t border-hairline">
          <Name of={item} width="medium" />
          <td>
            <ItemVerdict item={item} />
          </td>
          <td>
            {intents
              .filter((intent) => intent.decision_item_id === item.item_id)
              .map((intent) => (
                <IntentState key={intent.intent_id} intent={intent} />
              ))}
          </td>
        </tr>
      ))}
      {unlinked.map((intent) => (
        <tr key={intent.intent_id} className="border-t border-hairline">
          <Name of={intent} width="medium" />
          <td>{DASH}</td>
          <td>
            <IntentState intent={intent} />
          </td>
        </tr>
      ))}
    </Table>
  )
}

function IntentState({ intent }: { intent: Schemas['IntentOut'] }) {
  return (
    <ChipRow>
      <EnumChip value={intent.state} labels={INTENT_STATE_LABEL} tones={INTENT_STATE_TONE} />
      {intent.state_reason !== null && (
        <span className="min-w-20 text-caption text-ink-2">{intentReason(intent.state_reason)}</span>
      )}
    </ChipRow>
  )
}

function Results({ detail: { run, items, intents } }: { detail: Detail }) {
  const labelled = items.filter((item) => item.outcomes.length > 0)
  if (intents.length === 0 && labelled.length === 0) {
    return <NothingYet run={run}>주문 의도가 나오지 않았습니다.</NothingYet>
  }
  return (
    <div className="flex flex-col gap-2">
      {intents.length > 0 && (
        <Table dense caption="체결 결과" headers={['종목', '결과', '체결 수량', '체결 금액']} right={2}>
          {intents.map((intent) => (
            <tr key={intent.intent_id} className="border-t border-hairline">
              <Name of={intent} width="wide" />
              <td>
                <EnumChip value={intent.result} labels={INTENT_RESULT_LABEL} tones={INTENT_RESULT_TONE} />
              </td>
              <td className="num">{fmtQty(intent.filled_qty)}</td>
              <td className="num">{fmtKRW(intent.filled_amount_krw)}</td>
            </tr>
          ))}
        </Table>
      )}
      {labelled.length > 0 && <Returns items={labelled} />}
    </div>
  )
}

/**
 * 판단 뒤 구간마다의 수익률. 장이 끝나면 보류하거나 버린 항목에도 라벨이 붙으므로, 항목마다 한 줄로 모아야 한 칸에
 * 든다. 며칠 지난 판단은 다섯 구간이 다 찬다. 그때는 글자를 한 단계 줄인다.
 */
function Returns({ items }: { items: Detail['items'] }) {
  const horizons = Object.entries(OUTCOME_HORIZON_LABEL).filter(([horizon]) =>
    items.some((item) => item.outcomes.some((o) => o.horizon === horizon)),
  )
  const crowded = horizons.length > 3
  return (
    <div className={crowded ? 'text-caption' : undefined}>
      <Table
        dense
        caption="비용 뺀 수익률"
        headers={['비용 뺀 수익률', ...horizons.map(([, label]) => label)]}
        right={horizons.length}
      >
        {items.map((item) => (
          <tr key={item.item_id} className="border-t border-hairline">
            <Name of={item} width={crowded ? 'medium' : 'wide'} />
            {horizons.map(([horizon]) => {
              const label = item.outcomes.find((o) => o.horizon === horizon)
              return (
                <td key={horizon} className="num">
                  {label === undefined ? DASH : <SignedNumber value={label.net_ret_pct} kind="pct" />}
                </td>
              )
            })}
          </tr>
        ))}
      </Table>
    </div>
  )
}

/** 긴 종목명은 줄을 바꿔 옆 칸의 자리를 빼앗지 않게 한다. 옆에 긴 글이 설수록 일찍 꺾는다. */
const NAME_WIDTH = { narrow: 'max-w-[5.5em]', medium: 'max-w-[9.5em]', wide: 'max-w-[13em]' }

function Name({ of, width }: { of: { symbol: string; name: string | null }; width: keyof typeof NAME_WIDTH }) {
  return (
    <td>
      <span className={`block w-max wrap-anywhere ${NAME_WIDTH[width]}`}>{of.name ?? <Mono text={of.symbol} />}</span>
    </td>
  )
}

const DENSE = '[&_td]:py-0.5 [&_:is(td,th):not(:last-child)]:pr-2'
const ROOMY = '[&_td]:py-1 [&_:is(td,th):not(:last-child)]:pr-3'

/** 한 장에 맞춘 작은 표. `right`는 오른쪽으로 맞출 마지막 열의 수, `dense`는 칸 사이를 좁힌다. */
function Table({
  caption,
  headers,
  right = 0,
  dense = false,
  children,
}: {
  caption: string
  headers: readonly string[]
  right?: number
  dense?: boolean
  children: ReactNode
}) {
  return (
    <table className={`w-full border-collapse wrap-break-word [&_td]:align-top ${dense ? DENSE : ROOMY}`}>
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr className="text-left text-caption text-ink-2">
          {headers.map((header, i) => (
            <th
              key={header}
              scope="col"
              className={`pb-1 font-normal whitespace-nowrap ${i >= headers.length - right ? 'text-right' : ''}`}
            >
              {header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  )
}

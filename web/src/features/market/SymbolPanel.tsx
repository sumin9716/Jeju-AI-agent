import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { q } from '../../api/keys.ts'
import {
  AsOf,
  Banner,
  Card,
  EmptyState,
  EnumChip,
  type KeyValueItem,
  KeyValueList,
  PageHeader,
  QueryBoundary,
  SignedNumber,
  StatusBadge,
} from '../../components/ui/index.ts'
import { useServerClock } from '../../lib/clock.ts'
import { fmtInt, fmtKRW, fmtQty } from '../../lib/format.ts'
import {
  BLOCK_SCOPE_LABEL,
  INSTRUMENT_CLASS_LABEL,
  INSTRUMENT_FLAG_LABEL,
  MARKET_LABEL,
  SYMBOL_BLOCK_REASON_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtDateTime, type IsoInstant } from '../../lib/time.ts'
import type { Tone } from '../../lib/toast.ts'
import { CandleCard } from './CandleCard.tsx'
import { isOtherDay, useLiveQuote, usePriceFlash } from './liveQuote.ts'
import { Dimmed, StaleChip } from './parts.tsx'

type Detail = Schemas['InstrumentDetailOut']

/** 거래가 막히거나 상장 폐지로 이어질 수 있는 지정은 한 단계 무겁게 보인다. 나머지는 분류일 뿐이다. */
const FLAG_TONE: Partial<Record<Schemas['InstrumentFlag'], Tone>> = {
  administrative: 'serious',
  investment_risk: 'serious',
  trading_halt: 'serious',
  liquidation: 'serious',
  investment_caution: 'warning',
  investment_warning: 'warning',
  overheated: 'warning',
  unfaithful_disclosure: 'warning',
}

function TextLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="underline decoration-axis underline-offset-4 hover:decoration-ink">
      {children}
    </Link>
  )
}

/** 차단은 며칠씩 이어지기도 한다. 초까지는 필요 없고 날짜가 필요하다. */
const dayTime = (at: IsoInstant) => fmtDateTime(at).slice(5, 16)

function Blocks({ blocks }: { blocks: Detail['blocks'] }) {
  // 진입만 막은 차단에서는 보호 청산이 그대로 나간다. 모든 주문이 막힌 것처럼 읽히면 안 된다.
  const all = blocks.some((b) => b.scope === 'ALL')
  return (
    <Banner
      tone="warning"
      title={all ? '주문이 차단된 종목입니다' : '신규 진입이 차단된 종목입니다'}
      action={<TextLink to="/risk">종목 차단 보기</TextLink>}
    >
      <ul className="grid gap-1.5">
        {blocks.map((b) => (
          <li key={b.id}>
            {SYMBOL_BLOCK_REASON_LABEL[b.reason]} · 범위 {BLOCK_SCOPE_LABEL[b.scope]}
            {b.note !== null && ` · ${b.note}`}
            <span className="text-ink-2 tabular-nums">
              {' · '}
              <span className="whitespace-nowrap">{dayTime(b.created_at)}부터</span>{' '}
              {b.expires_at !== null && <span className="whitespace-nowrap">{dayTime(b.expires_at)}까지</span>}
            </span>
          </li>
        ))}
      </ul>
    </Banner>
  )
}

/** 시세의 기준 시각. 다른 날의 시세면 날짜를 앞세운다. 시각만 보면 어제의 종가가 방금 것으로 읽힌다. */
function QuoteAsOf({ at, stale }: { at: IsoInstant; stale: boolean }) {
  const { tradeDate } = useServerClock()
  if (!isOtherDay(at, tradeDate)) return <AsOf at={at} stale={stale} />
  return (
    <span className="inline-flex items-center gap-1.5 text-caption whitespace-nowrap text-ink-2">
      <span>
        기준 <time dateTime={at}>{fmtDateTime(at).slice(5)}</time>
      </span>
      {stale && <StaleChip />}
    </span>
  )
}

/** 화면에서 가장 먼저 읽을 한 줄. */
function PriceCard({ instrument: { symbol }, quote, in_watchlist: watched }: Detail) {
  const { last, changePct, volume, at, stale } = useLiveQuote(symbol, quote)
  const flash = usePriceFlash(last)
  return (
    <Card>
      {/* 숨긴 글자는 절대 위치다. 붙드는 상자가 없으면 본문의 스크롤을 빠져나가 문서가 늘어나고 긴급 정지가 화면 밖으로 밀린다. */}
      <div className="relative">
        <h2 className="sr-only">현재가</h2>
      </div>
      {at === null ? (
        <p className="text-ink-2">받은 시세가 없습니다.{!watched && ' 지금 감시하지 않는 종목입니다.'}</p>
      ) : (
        <div className="flex flex-wrap items-baseline justify-between gap-x-5 gap-y-1 tabular-nums">
          <Dimmed when={stale}>
            <span className="flex flex-wrap items-baseline gap-x-5 gap-y-1">
              <strong className={`-mx-1 rounded px-1 text-stat sm:text-hero ${flash ?? ''}`}>{fmtKRW(last)}</strong>
              <span className="text-title">
                <SignedNumber value={changePct} kind="pct" />
              </span>
              <span className="text-ink-2">거래량 {fmtInt(volume)}</span>
            </span>
          </Dimmed>
          <QuoteAsOf at={at} stale={stale} />
        </div>
      )}
    </Card>
  )
}

const factsOf = ({ instrument: i, in_watchlist: watched, position_qty: held }: Detail): KeyValueItem[] => [
  {
    label: '거래',
    value: i.tradable ? <StatusBadge tone="good" label="가능" /> : <StatusBadge tone="serious" label="불가" />,
  },
  {
    label: '종목 표시',
    value:
      i.flags.length === 0 ? (
        '없음'
      ) : (
        <span className="flex flex-wrap gap-1">
          {i.flags.map((flag) => (
            <EnumChip key={flag} value={flag} labels={INSTRUMENT_FLAG_LABEL} tones={FLAG_TONE} />
          ))}
        </span>
      ),
  },
  { label: '전일 종가', value: fmtKRW(i.prev_close) },
  { label: '상한가', value: fmtKRW(i.upper_limit) },
  { label: '하한가', value: fmtKRW(i.lower_limit) },
  { label: '감시 목록', value: watched ? '포함' : '미포함' },
  {
    label: '보유 수량',
    value: held > 0 ? <TextLink to={`/positions/${i.symbol}`}>{fmtQty(held)}</TextLink> : '없음',
  },
]

function Body({ detail }: { detail: Detail }) {
  // 만료된 차단도 치워질 때까지는 목록에 실려 온다. 주문을 막지 않으므로 여기서는 뺀다(리스크 화면에 남아 있다).
  const blocks = detail.blocks.filter((b) => b.active)
  return (
    <div data-testid="detail-symbol" className="grid grid-cols-1 gap-4">
      {blocks.length > 0 && <Blocks blocks={blocks} />}
      <PriceCard {...detail} />
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <CandleCard instrument={detail.instrument} quote={detail.quote} />
        {/* 상·하한가와 전일 종가는 그 거래일의 값이다. 순간이 아니라 날짜라서 `asOf`로 넘기지 않는다. */}
        <Card
          title="종목 정보"
          actions={
            <span className="text-table text-ink-2 tabular-nums">{fmtDate(detail.instrument.as_of)} 기준</span>
          }
        >
          <div className="tabular-nums">
            <KeyValueList items={factsOf(detail)} />
          </div>
        </Card>
      </div>
    </div>
  )
}

/** 한 종목의 시세와 거래 조건. */
export function SymbolPanel({ symbol }: { symbol: string }) {
  const query = useQuery(q.market.instrument(symbol))
  const instrument = query.data?.instrument
  return (
    <>
      <p className="mb-2 text-table">
        <TextLink to="/market">목록으로</TextLink>
      </p>
      <PageHeader
        title={instrument?.name ?? symbol}
        subtitle={
          instrument && (
            <>
              <span className="font-mono">{symbol}</span>
              {` · ${MARKET_LABEL[instrument.market]} ${INSTRUMENT_CLASS_LABEL[instrument.instrument_class]}`}
            </>
          )
        }
      />
      <QueryBoundary
        query={query}
        missing={<EmptyState title="찾을 수 없습니다" hint={<TextLink to="/market">감시 목록 보기</TextLink>} />}
      >
        {(detail) => <Body detail={detail} />}
      </QueryBoundary>
    </>
  )
}

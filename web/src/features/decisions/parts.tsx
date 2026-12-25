/** 목록, 상세, 발표용 보기가 함께 쓰는 작은 조각. */
import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { EmptyState, EnumChip, QueryBoundary, SignedNumber, TextBlock } from '../../components/ui/index.ts'
import { DASH } from '../../lib/format.ts'
import {
  DECISION_RECORD_STATUS_LABEL,
  DECISION_STATUS_LABEL,
  EVIDENCE_TAG_LABEL,
  ITEM_RESULT_LABEL,
  OUTCOME_HORIZON_LABEL,
  RUN_OUTCOME_LABEL,
  SKIP_REASON_LABEL,
} from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDateTime, type IsoInstant } from '../../lib/time.ts'
import { ITEM_RESULT_TONE, rejectLabel, RUN_OUTCOME_TONE } from './terms.ts'

export function Moment({ at }: { at: IsoInstant | null }) {
  if (at === null) return <span className="text-ink-2">{DASH}</span>
  return (
    <time dateTime={at} className="whitespace-nowrap tabular-nums">
      {fmtDateTime(at)}
    </time>
  )
}

/** 식별자, 버전, 모델 이름처럼 글자 그대로 옮겨 적는 값. */
export function Mono({ text }: { text: string | null }) {
  return text === null ? <span className="text-ink-2">{DASH}</span> : <code className="font-mono">{text}</code>
}

/** 모델 판단을 쓰지 못해 보류로 대신했다는 칩. 이유를 알면 이유를 보인다. */
export function FallbackChip({ reason }: { reason: string | null }) {
  return reason === null ? (
    <EnumChip value="HOLD_FALLBACK" labels={DECISION_RECORD_STATUS_LABEL} tones={{ HOLD_FALLBACK: 'warning' }} />
  ) : (
    <EnumChip value={reason} labels={DECISION_STATUS_LABEL} tones={{ [reason]: 'warning' }} />
  )
}

/** 실행의 결과. 건너뛴 실행은 "건너뜀"보다 그 이유가 궁금하다. */
export function RunResult({ run }: { run: Schemas['RunOut'] }) {
  // 시한이 지나 버린 판단은 결과와 대체 사유의 이름이 같다. 같은 칩을 둘 놓지 않는다.
  const repeated = run.outcome === 'STALE' && run.fallback_reason === 'STALE_DISCARDED'
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {run.skip_reason === null ? (
        <EnumChip value={run.outcome} labels={RUN_OUTCOME_LABEL} tones={RUN_OUTCOME_TONE} />
      ) : (
        <EnumChip value={run.skip_reason} labels={SKIP_REASON_LABEL} />
      )}
      {run.decision_status === 'HOLD_FALLBACK' && !repeated && <FallbackChip reason={run.fallback_reason} />}
    </span>
  )
}

/**
 * 칩 옆에 사유를 잇고, 폭이 모자란 만큼만 아랫줄로 내린다. 발표용 보기에서는 줄 수가 곧 한 장에 드는 항목의 수다.
 * 폭을 묶지 않으면 표가 사유의 길이만큼 이 열을 벌려 옆의 종목과 꼬리표가 꺾인다.
 */
export function ChipRow({ children }: { children: ReactNode }) {
  return <span className="flex max-w-56 flex-wrap items-center gap-x-1.5">{children}</span>
}

/** 검증기의 처리와, 버렸다면 그 사유. 원장과 맞춰 볼 수 있게 받은 글자도 함께 보인다. */
export function ItemVerdict({ item }: { item: Schemas['DecisionItemOut'] }) {
  const reason = item.reject_reason
  const label = reason === null ? null : rejectLabel(reason)
  return (
    <ChipRow>
      <EnumChip value={item.result} labels={ITEM_RESULT_LABEL} tones={ITEM_RESULT_TONE} />
      {label !== null && <span className="text-caption">{label} </span>}
      {reason !== null && <code className="font-mono text-caption whitespace-nowrap text-ink-2">{reason}</code>}
    </ChipRow>
  )
}

export function EvidenceTags({ tags }: { tags: readonly Schemas['EvidenceTag'][] }) {
  if (tags.length === 0) return <span className="text-ink-2">{DASH}</span>
  return (
    <span className="inline-flex flex-wrap gap-1">
      {tags.map((tag) => (
        <EnumChip key={tag} value={tag} labels={EVIDENCE_TAG_LABEL} />
      ))}
    </span>
  )
}

const HORIZONS = Object.keys(OUTCOME_HORIZON_LABEL)

/** 판단 뒤 구간마다의 수익률(왕복 비용을 뺀 값). 받은 순서와 무관하게 가까운 구간부터 보인다. */
export function Outcomes({ outcomes }: { outcomes: readonly Schemas['OutcomeLabelOut'][] }) {
  const ordered = outcomes.toSorted((a, b) => HORIZONS.indexOf(a.horizon) - HORIZONS.indexOf(b.horizon))
  return (
    <span className="inline-flex flex-wrap gap-x-4 gap-y-0.5">
      {ordered.map((o) => (
        <span key={o.horizon} className="whitespace-nowrap tabular-nums">
          <span className="mr-1.5 text-ink-2">{OUTCOME_HORIZON_LABEL[o.horizon]}</span>
          <SignedNumber value={o.net_ret_pct} kind="pct" />
        </span>
      ))}
    </span>
  )
}

/**
 * 입력 스냅샷이 없다는 말. 있는지는 서버만 안다. 실행의 `snapshot_id`는 승인 대기에 들어가거나 끝날 때에야 채워져서,
 * 도중에 끊긴 실행은 비어 있어도 스냅샷이 남아 있고 서버가 실행 번호로 찾아 준다. 그래서 물어본 뒤에만 이 말을 한다.
 */
export function NoSnapshot({ run }: { run: Schemas['RunOut'] }) {
  return (
    <p className="text-table text-ink-2">
      {run.status === 'RUNNING' ? '아직 입력을 만드는 중입니다.' : '입력을 만들기 전에 끝난 실행입니다.'}
    </p>
  )
}

/** 모델에 준 입력. 칸을 `|`로 나눈 표라 어절에서 꺾으면 한글 앞에서 줄이 끊긴다. 글자 단위로 채운다. */
export function SnapshotText({ text }: { text: string }) {
  return (
    <div className="break-all">
      <TextBlock text={text} />
    </div>
  )
}

/** 상세 조회의 네 상태에 "없는 실행"을 더한다. */
export function RunBoundary({
  query,
  children,
}: {
  query: UseQueryResult<Schemas['RunDetailOut']>
  children: (detail: Schemas['RunDetailOut']) => ReactNode
}) {
  return (
    <QueryBoundary
      query={query}
      missing={
        <EmptyState
          title="찾을 수 없습니다"
          hint={
            <Link to="/decisions" className="underline underline-offset-4">
              판단 기록 목록 보기
            </Link>
          }
        />
      }
    >
      {children}
    </QueryBoundary>
  )
}

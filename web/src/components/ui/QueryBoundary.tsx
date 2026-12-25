import type { UseQueryResult } from '@tanstack/react-query'
import { type ReactNode, useEffect, useState } from 'react'
import { SKELETON_DELAY_MS } from '../../config.ts'
import { Button } from './Button.tsx'
import { cx } from './cx.ts'
import { EmptyState } from './EmptyState.tsx'
import { ErrorPanel } from './ErrorPanel.tsx'
import { Skeleton } from './Skeleton.tsx'
import { StatusBadge } from './StatusBadge.tsx'

export interface QueryBoundaryProps<T> {
  query: UseQueryResult<T>
  isEmpty?: (data: T) => boolean
  empty?: ReactNode
  /** 서버에 그런 것이 없을 때(404·422) 오류 대신 보일 것. 상세 화면의 `찾을 수 없습니다`와 목록 링크다. */
  missing?: ReactNode
  children: (data: T) => ReactNode
}

/** 금방 끝나는 조회에서 뼈대가 번쩍이지 않게 잠깐 기다렸다가 그린다. */
function DelayedSkeleton() {
  const [due, setDue] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setDue(true), SKELETON_DELAY_MS)
    return () => clearTimeout(timer)
  }, [])
  return due ? <Skeleton /> : null
}

/** 서버가 그런 것은 없다고 답했는가. 주소에 적힌 번호의 모양이 틀린 것(422)도 사람에게는 같은 말이다. */
function isMissing(error: unknown): boolean {
  if (typeof error !== 'object' || error === null || !('status' in error)) return false
  return error.status === 404 || error.status === 422
}

/** 조회의 네 상태(로딩, 오류, 빔, 데이터)를 한 모양으로 그린다. */
export function QueryBoundary<T>({ query, isEmpty, empty, missing, children }: QueryBoundaryProps<T>) {
  const { data, errorUpdatedAt, isError, isPlaceholderData } = query

  // 데이터가 없는 조회는 다시 읽기 시작하는 순간 오류가 지워진다. 그대로 그리면 폴링마다 오류 화면이 뼈대로
  // 바뀌었다 돌아오고 누르려던 단추가 사라진다. 다음 결과가 나올 때까지 마지막 실패를 붙들어 둔다.
  const [failure, setFailure] = useState<{ at: number; error: unknown } | null>(null)
  if (isError && failure?.at !== errorUpdatedAt) setFailure({ at: errorUpdatedAt, error: query.error })

  // 폴링은 나타내지 않는다. 몇 초마다 모양이 바뀌면 누르기 어렵다.
  const [retrying, setRetrying] = useState(false)
  const retry = async () => {
    setRetrying(true)
    await query.refetch()
    setRetrying(false)
  }

  const unread = data === undefined || isPlaceholderData
  if (unread && (isError || (failure !== null && failure.at === errorUpdatedAt))) {
    const error = isError ? query.error : failure?.error
    if (missing !== undefined && isMissing(error)) return missing
    return (
      <div data-testid="query-error" className={cx(retrying && 'opacity-60')} aria-busy={retrying || undefined}>
        <ErrorPanel error={error} onRetry={() => void retry()} />
      </div>
    )
  }
  if (data === undefined) return <DelayedSkeleton />
  return (
    // 다시 읽기에 실패해도 마지막 내용을 지우지 않는다. 빈 화면보다 오래된 값이 낫고, 표시가 그 사실을 알린다.
    <div className={cx('min-w-0', isPlaceholderData && 'opacity-60')} aria-busy={isPlaceholderData || undefined}>
      {isError && (
        <div
          role="status"
          className={cx('mb-2 flex flex-wrap items-center justify-end gap-2', retrying && 'opacity-60')}
          aria-busy={retrying || undefined}
        >
          <StatusBadge tone="warning" label="갱신 실패" />
          <Button variant="ghost" icon="refresh" onClick={() => void retry()}>
            다시 시도
          </Button>
        </div>
      )}
      {isEmpty?.(data) === true ? (
        <div data-testid="query-empty">{empty ?? <EmptyState title="표시할 항목이 없습니다" />}</div>
      ) : (
        children(data)
      )}
    </div>
  )
}

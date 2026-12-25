/** 셸이 없는 화면(부팅, 세션 확인, 로그인)의 바탕과 두 가지 상태. */
import type { ReactNode } from 'react'
import { isApiError } from '../api/errors.ts'
import { API_ERROR_LABEL, labelOf } from '../lib/labels.ts'

export function FullScreen({ children }: { children: ReactNode }) {
  return <div className="flex min-h-dvh flex-col items-center justify-center bg-plane p-4 text-ink">{children}</div>
}

export function Connecting() {
  return (
    <FullScreen>
      <p role="status" className="text-body text-ink-2">
        연결 중…
      </p>
    </FullScreen>
  )
}

/** 시작에 필요한 값을 읽지 못했다. 다시 시도하는 길을 언제나 준다. */
export function StartupError(props: { title: string; error: unknown; pending: boolean; onRetry: () => void }) {
  const { title, error, pending, onRetry } = props
  const known = isApiError(error)
  return (
    <FullScreen>
      <div role="alert" className="card flex w-full max-w-md flex-col gap-3 p-6">
        <h1 className="text-title font-bold">{title}</h1>
        <p>{known ? labelOf(API_ERROR_LABEL, error.code) : API_ERROR_LABEL.invalid_response}</p>
        {known && (
          <p className="text-caption text-ink-2">
            {error.message}
            {error.requestId !== null && ` · 요청 ${error.requestId}`}
          </p>
        )}
        <button type="button" className="btn btn-primary" disabled={pending} onClick={onRetry}>
          {pending ? '연결 중…' : '다시 시도'}
        </button>
      </div>
    </FullScreen>
  )
}

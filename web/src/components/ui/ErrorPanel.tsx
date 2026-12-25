import { API_ERROR_LABEL } from '../../lib/labels.ts'
import { Banner } from './Banner.tsx'
import { Button } from './Button.tsx'

export interface ErrorPanelProps {
  error: unknown
  onRetry?: () => void
}

const LABELS: Record<string, string> = API_ERROR_LABEL

/** 문자열이고 비어 있지 않을 때만 돌려준다. */
function textOf(error: unknown, key: 'code' | 'message' | 'requestId'): string | null {
  if (typeof error !== 'object' || error === null || !(key in error)) return null
  const value: unknown = (error as Record<string, unknown>)[key]
  return typeof value === 'string' && value !== '' ? value : null
}

/** 조회 실패. `ApiError`를 import하지 않고 모양만 보므로 어떤 값이 던져져도 그린다. */
export function ErrorPanel({ error, onRetry }: ErrorPanelProps) {
  const code = textOf(error, 'code')
  const message = textOf(error, 'message')
  const requestId = textOf(error, 'requestId')
  const label = code !== null && Object.hasOwn(LABELS, code) ? LABELS[code] : undefined
  const title = label ?? '화면을 그리는 중 문제가 생겼습니다'
  return (
    <Banner
      tone="serious"
      title={title}
      action={
        onRetry !== undefined && (
          <Button icon="refresh" onClick={onRetry}>
            다시 시도
          </Button>
        )
      }
    >
      {message !== null && message !== title && <p>{message}</p>}
      {(code !== null || requestId !== null) && (
        <p className="font-mono text-caption text-ink-2">
          {code}
          {code !== null && requestId !== null && ' · '}
          {requestId !== null && `request_id ${requestId}`}
        </p>
      )}
    </Banner>
  )
}

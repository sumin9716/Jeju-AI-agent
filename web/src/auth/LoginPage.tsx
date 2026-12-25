/** 로그인. 비밀번호는 이 컴포넌트의 상태와 요청 본문 말고는 어디에도 두지 않는다. */
import { useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useEffect, useRef, useState } from 'react'
import { Navigate, useSearchParams } from 'react-router'
import { type ApiError, isApiError } from '../api/errors.ts'
import { ModeBanner } from '../app/ModeBanner.tsx'
import { APP_TITLE } from '../config.ts'
import { API_ERROR_LABEL, labelOf } from '../lib/labels.ts'
import { lastSignOutReason, login, type SignOutReason, useSession } from './session.ts'

const SIGN_OUT_NOTICE: Record<SignOutReason, string | null> = {
  logout: null,
  expired: '세션이 만료되었습니다. 다시 로그인하세요',
  unauthenticated: '세션이 끊겼습니다. 다시 로그인하세요',
}

/** 로그인한 뒤 갈 곳. 남이 만든 링크가 다른 사이트로 보내지 못하게 이 출처의 경로만 받는다. */
function safeNext(next: string | null): string {
  if (next === null || !next.startsWith('/') || next.startsWith('//')) return '/'
  // 브라우저는 `/\evil`이나 탭이 낀 주소도 `//evil`로 읽는다. 실제로 풀어 본 출처로 확인한다.
  const { origin } = window.location
  return URL.canParse(next, origin) && new URL(next, origin).origin === origin ? next : '/'
}

function messageFor(error: ApiError): string {
  switch (error.code) {
    case 'unauthenticated':
      return '아이디 또는 비밀번호가 올바르지 않습니다'
    case 'login_unavailable':
      return '대시보드 비밀번호가 설정되지 않았습니다(DASHBOARD_PASSWORD_HASH)'
    case 'origin_rejected':
      return '허용되지 않은 접속 주소입니다(API_ALLOWED_ORIGINS)'
    default:
      return labelOf(API_ERROR_LABEL, error.code)
  }
}

/** 다시 시도하기까지 기다릴 초. 서버가 말하지 않았으면 0이다. */
function waitOf(error: ApiError): number {
  return error.code === 'login_throttled' ? Math.ceil(error.retryAfterS ?? 0) : 0
}

const throttled = (s: number) => `로그인 시도가 너무 많습니다. ${s}초 뒤에 다시 시도하세요`

/** 화면에서는 초가 줄고, 낭독은 처음 한 번뿐이다. 알림 영역의 글자가 초마다 바뀌면 매초 읽는다. */
function ThrottledText({ totalS, leftS }: { totalS: number; leftS: number }) {
  if (leftS === 0) return '이제 다시 시도할 수 있습니다'
  return (
    <>
      <span className="sr-only">{throttled(totalS)}</span>
      <span aria-hidden="true">{throttled(leftS)}</span>
    </>
  )
}

export function LoginPage() {
  const queryClient = useQueryClient()
  const { status } = useSession()
  const [params] = useSearchParams()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  /** 시도 제한이 풀릴 때까지 남은 초. */
  const [waitS, setWaitS] = useState(0)
  const passwordRef = useRef<HTMLInputElement>(null)
  const waiting = waitS > 0

  useEffect(() => {
    document.title = `로그인 · ${APP_TITLE}`
  }, [])

  useEffect(() => {
    if (!waiting) return undefined
    const timer = setInterval(() => setWaitS((s) => Math.max(0, s - 1)), 1_000)
    return () => clearInterval(timer)
  }, [waiting])

  if (status === 'signed_in') return <Navigate replace to={safeNext(params.get('next'))} />

  const submit = async (event: SubmitEvent) => {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      // 성공하면 세션이 바뀌어 위의 Navigate가 화면을 옮긴다.
      await login(queryClient, username, password)
    } catch (e) {
      if (!isApiError(e)) throw e
      setError(e)
      setWaitS(waitOf(e))
      if (e.status === 401) {
        setPassword('')
        passwordRef.current?.focus()
      }
    } finally {
      setPending(false)
    }
  }

  const reason = lastSignOutReason()
  const notice = error === null && reason !== null ? SIGN_OUT_NOTICE[reason] : null
  return (
    <div className="flex min-h-dvh flex-col bg-plane text-ink">
      <header>
        <ModeBanner />
      </header>
      <main className="flex flex-1 items-center justify-center p-4">
        <form
          data-testid="login-form"
          className="card flex w-full max-w-sm flex-col gap-4 p-6"
          onSubmit={(event) => void submit(event)}
        >
          <div>
            <h1 className="text-title font-bold">{APP_TITLE}</h1>
            <p className="text-ink-2">운영자 계정으로 로그인하세요</p>
          </div>
          {notice !== null && (
            <p role="status" className="banner tone-warning">
              {notice}
            </p>
          )}
          <label className="flex flex-col gap-1">
            <span className="field-label">사용자 이름</span>
            <input
              className="field"
              name="username"
              autoComplete="username"
              autoFocus
              required
              maxLength={64}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="field-label">비밀번호</span>
            <input
              ref={passwordRef}
              className="field"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={256}
              aria-invalid={error?.status === 401}
              aria-describedby={error === null ? undefined : 'login-error'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error !== null && (
            <p id="login-error" role="alert" data-testid="login-error" className="field-error">
              {waitOf(error) > 0 ? <ThrottledText totalS={waitOf(error)} leftS={waitS} /> : messageFor(error)}
            </p>
          )}
          <button type="submit" className="btn btn-primary" disabled={pending || waiting}>
            {pending ? '확인 중…' : '로그인'}
          </button>
        </form>
      </main>
    </div>
  )
}

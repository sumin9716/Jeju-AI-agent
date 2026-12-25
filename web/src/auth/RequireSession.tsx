/** 로그인한 사람에게만 자식을 그린다. 로그인하고 나면 보던 화면으로 돌아온다. */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { q } from '../api/keys.ts'
import { Connecting, StartupError } from './FullScreen.tsx'

export function RequireSession({ children }: { children: ReactNode }) {
  const { pathname, search } = useLocation()
  const { data: session, error, isFetching, refetch } = useQuery(q.auth.session())
  if (session === null) return <Navigate replace to={`/login?next=${encodeURIComponent(pathname + search)}`} />
  if (session !== undefined) return children
  // 401이 아닌 실패다. 로그인하지 않은 것인지 알 수 없으므로 로그인 화면으로 보내지 않는다.
  if (error !== null) {
    return (
      <StartupError
        title="로그인 상태를 확인하지 못했습니다"
        error={error}
        pending={isFetching}
        onRetry={() => void refetch()}
      />
    )
  }
  return <Connecting />
}

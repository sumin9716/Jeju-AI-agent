/**
 * 부팅 관문. 어느 서버의 어떤 모드인지 알기 전에는 로그인 양식도 조작도 그리지 않는다.
 * 실전과 모의를 모르는 채로 누를 수 있는 버튼을 만들지 않기 위해서다.
 */
import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useEffect } from 'react'
import { q } from '../api/keys.ts'
import { setBootMeta, useRuntime } from '../lib/runtime.ts'
import { Connecting, StartupError } from './FullScreen.tsx'

export function BootGate({ children }: { children: ReactNode }) {
  const { data, error, isFetching, refetch } = useQuery(q.meta())
  const ready = useRuntime((s) => s.meta !== null)
  useEffect(() => {
    if (data !== undefined) setBootMeta(data)
  }, [data])
  if (ready) return children
  if (error !== null) {
    return (
      <StartupError
        title="대시보드를 시작하지 못했습니다"
        error={error}
        pending={isFetching}
        onRetry={() => void refetch()}
      />
    )
  }
  return <Connecting />
}

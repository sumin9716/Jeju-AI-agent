/** 세션. 조회 캐시의 `['auth','session']` 하나가 로그인 여부의 유일한 근거다(값은 이 파일만 바꾼다). */
import { type QueryClient, useQuery } from '@tanstack/react-query'
import { api, onUnauthenticated, setCsrfToken, unwrap } from '../api/client.ts'
import { isApiError } from '../api/errors.ts'
import { q, qk } from '../api/keys.ts'
import { getBootMeta, setLock } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'

export type SignOutReason = 'logout' | 'expired' | 'unauthenticated'

export interface SessionState {
  status: 'loading' | 'signed_in' | 'signed_out'
  session: Schemas['SessionOut'] | null
}

let lastReason: SignOutReason | null = null
/** 로그아웃을 보내고 답을 기다리는 중. */
let leaving = false

export function useSession(): SessionState {
  const { data } = useQuery(q.auth.session())
  if (data === undefined) return { status: 'loading', session: null }
  return { status: data === null ? 'signed_out' : 'signed_in', session: data }
}

/** 늦게 도착한 세션 조회가 방금 정한 값을 덮지 않게 먼저 끊고 쓴다. */
function writeSession(qc: QueryClient, session: Schemas['SessionOut'] | null): void {
  void qc.cancelQueries({ queryKey: qk.auth.session })
  setCsrfToken(session?.csrf_token ?? null)
  qc.setQueryData(qk.auth.session, session)
}

/** 실패는 `ApiError`로 던진다. 비밀번호는 요청 본문 말고는 어디에도 남기지 않는다. */
export async function login(qc: QueryClient, username: string, password: string): Promise<Schemas['SessionOut']> {
  const session = await unwrap(api.POST('/api/auth/login', { body: { username, password } }))
  lastReason = null
  writeSession(qc, session)
  // 화면이 아는 모드와 다른 서버에 로그인했다. 그 상태로 명령을 보내면 안 된다.
  if (session.profile !== getBootMeta().profile) setLock('profile_mismatch')
  return session
}

/**
 * 서버 세션을 끊지 못했으면 던진다. 서버에 살아 있는 세션을 두고 화면만 나가지 않는다.
 *
 * 서버는 답하기 전에 그 세션의 스트림부터 `bye {session_expired}`로 닫는다. 그래서 답보다 먼저 화면이 나가
 * 있는 것이 보통이고, 그때는 답을 받지 못했어도 로그아웃은 된 것이다.
 */
export async function logout(qc: QueryClient): Promise<void> {
  leaving = true
  try {
    await unwrap(api.POST('/api/auth/logout'))
  } catch (e) {
    // 다른 탭에서 다시 로그인하면 토큰이 바뀐다. 새 토큰을 받아 두어야 다시 눌렀을 때 나갈 수 있다.
    if (isApiError(e) && e.code === 'csrf_failed') await qc.refetchQueries({ queryKey: qk.auth.session })
    const ended = (isApiError(e) && e.status === 401) || qc.getQueryData(qk.auth.session) === null
    if (!ended) throw e
  } finally {
    leaving = false
  }
  signOutLocal(qc, 'logout')
}

/** 화면 쪽 로그아웃. 여러 요청의 401이 겹쳐 와도 처음 한 번만 일하고 처음 사유를 지킨다. */
export function signOutLocal(qc: QueryClient, reason: SignOutReason): void {
  if (qc.getQueryData(qk.auth.session) === null) return
  // 나가는 중에 온 만료나 401은 그 로그아웃이 일으킨 것이다.
  lastReason = leaving ? 'logout' : reason
  writeSession(qc, null)
  // 다음에 로그인한 사람이 앞사람의 데이터를 보지 않게 비운다. 메타는 세션과 무관하다.
  qc.removeQueries({ predicate: (query) => query.queryKey[0] !== 'auth' && query.queryKey[0] !== 'meta' })
}

/** `main.tsx`가 한 번 부른다. 어느 조회에서든 401이 오면 로그인 화면으로 보낸다. */
export function installAuthHooks(qc: QueryClient): void {
  onUnauthenticated(() => signOutLocal(qc, 'unauthenticated'))
}

export function lastSignOutReason(): SignOutReason | null {
  return lastReason
}

import { RequireSession } from '../auth/RequireSession.tsx'
import { AppShell } from './AppShell.tsx'

/** `/` 아래 전부. 세션이 없으면 셸도 화면도 만들지 않는다. */
export function Protected() {
  return (
    <RequireSession>
      <AppShell />
    </RequireSession>
  )
}

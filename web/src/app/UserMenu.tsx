import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { isApiError } from '../api/errors.ts'
import { logout, useSession } from '../auth/session.ts'
import { Button } from '../components/ui/index.ts'
import { API_ERROR_LABEL, labelOf } from '../lib/labels.ts'
import { pushToast } from '../lib/toast.ts'
import { setTheme, useTheme } from './theme.ts'

export function UserMenu() {
  const queryClient = useQueryClient()
  const { session } = useSession()
  const theme = useTheme()
  const [pending, setPending] = useState(false)

  const leave = async () => {
    setPending(true)
    try {
      await logout(queryClient)
    } catch (e) {
      pushToast({
        tone: 'serious',
        title: '로그아웃하지 못했습니다',
        body: isApiError(e) ? labelOf(API_ERROR_LABEL, e.code) : undefined,
      })
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="flex items-center gap-1">
      <span className="max-w-32 truncate px-1 text-table text-ink-2">{session?.username}</span>
      <Button variant="ghost" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>
        {theme === 'light' ? '어두운 화면' : '밝은 화면'}
      </Button>
      <Button variant="ghost" pending={pending} data-testid="btn-logout" onClick={() => void leave()}>
        로그아웃
      </Button>
    </div>
  )
}

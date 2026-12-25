import { useEffect, useState } from 'react'
import { Button } from './Button.tsx'

const LABEL = { idle: '복사', copied: '복사됨', failed: '복사 실패' } as const
/** 결과를 보이고 되돌아가기까지. */
const RESULT_MS = 2_000

/** 식별자나 해시를 옮겨 적지 않게 하는 단추. 클립보드는 HTTPS나 localhost에서만 쓸 수 있다. */
export function CopyButton({ text }: { text: string }) {
  const [state, setState] = useState<keyof typeof LABEL>('idle')

  useEffect(() => {
    if (state === 'idle') return
    const timer = setTimeout(() => setState('idle'), RESULT_MS)
    return () => clearTimeout(timer)
  }, [state])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setState('copied')
    } catch {
      setState('failed')
    }
  }

  return (
    // 줄의 높이는 그대로 두고 누르는 자리만 32px로 넓힌다.
    <Button
      size="sm"
      variant="ghost"
      className="-my-1.5 min-h-8"
      icon={state === 'copied' ? 'check' : 'copy'}
      onClick={() => void copy()}
    >
      <span aria-live="polite">{LABEL[state]}</span>
    </Button>
  )
}

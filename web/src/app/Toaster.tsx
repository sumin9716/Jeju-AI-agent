import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Banner, Button } from '../components/ui/index.ts'
import { TOAST_INFO_MS, TOAST_MAX_VISIBLE, TOAST_WARN_MS } from '../config.ts'
import { dismissToast, type Toast, useToasts } from '../lib/toast.ts'

/** 자리가 모자라 가려진 토스트도 시간은 흐른다. 그래야 지난 알림이 뒤늦게 튀어나오지 않는다. */
function ToastCard({ toast, visible }: { toast: Toast; visible: boolean }) {
  const { id, tone, title, body, sticky, count, link } = toast
  /** 읽거나 누르려는 중. 손끝에서 사라져 아래의 다른 버튼이 눌리지 않게 멈춘다. */
  const [held, setHeld] = useState(false)
  useEffect(() => {
    if (sticky || held) return undefined
    const timer = setTimeout(() => dismissToast(id), tone === 'warning' ? TOAST_WARN_MS : TOAST_INFO_MS)
    return () => clearTimeout(timer)
    // 같은 알림이 겹쳐 오면(`count`) 처음부터 다시 센다.
  }, [id, tone, sticky, held, count])

  if (!visible) return null
  const close = () => dismissToast(id)
  const detail = (body !== undefined || link !== undefined) && (
    <>
      {body}
      {link !== undefined && (
        <Link to={link.to} className="flex min-h-8 w-fit items-center underline underline-offset-2" onClick={close}>
          {link.label}
        </Link>
      )}
    </>
  )
  return (
    <div
      className="pointer-events-auto rounded-lg shadow-lg shadow-black/20"
      onPointerEnter={() => setHeld(true)}
      onPointerLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
    >
      <Banner
        tone={tone}
        role={tone === 'serious' || tone === 'critical' ? 'alert' : undefined}
        testId="toast"
        title={
          <>
            {title}
            {count > 1 && <span className="ml-1.5 text-ink-2">×{count}</span>}
          </>
        }
        action={<Button variant="ghost" icon="x" aria-label="알림 닫기" onClick={close} />}
      >
        {detail || undefined}
      </Banner>
    </div>
  )
}

/** 오른쪽 아래. 위쪽의 일시정지·긴급 정지 버튼을 가리지 않는다. */
export function Toaster() {
  const toasts = useToasts()
  const firstVisible = toasts.length - TOAST_MAX_VISIBLE
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="알림"
      className="pointer-events-none fixed right-4 bottom-4 z-20 flex w-96 max-w-[calc(100vw-32px)] flex-col gap-2 print:hidden"
    >
      {toasts.map((toast, i) => (
        <ToastCard key={toast.id} toast={toast} visible={i >= firstVisible} />
      ))}
    </div>
  )
}

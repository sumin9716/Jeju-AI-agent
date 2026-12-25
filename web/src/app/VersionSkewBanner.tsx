import { Banner, Button } from '../components/ui/index.ts'
import { type LockReason, useRuntime } from '../lib/runtime.ts'

const TITLE: Record<LockReason, string> = {
  version_skew: '서버가 새 버전으로 바뀌었습니다 — 새로 고침하세요',
  profile_mismatch: '서버 구성이 화면과 다릅니다 — 새로 고침하세요',
}

/** 화면과 서버가 어긋났다. 새로 고치기 전에는 풀리지 않으므로 닫는 단추가 없다. */
export function VersionSkewBanner() {
  const lock = useRuntime((s) => s.lock)
  if (lock === null) return null
  return (
    <div className="sticky top-0 z-30 bg-plane p-2 print:hidden">
      <Banner
        tone="critical"
        role="alert"
        testId="banner-lock"
        title={TITLE[lock]}
        action={
          <Button variant="primary" icon="refresh" onClick={() => window.location.reload()}>
            새로 고침
          </Button>
        }
      >
        옛 화면이 다른 서버를 조작하지 못하도록 모든 명령을 잠갔습니다.
      </Banner>
    </div>
  )
}

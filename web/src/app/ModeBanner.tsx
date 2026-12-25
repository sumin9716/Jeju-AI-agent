/** 맨 위의 모드 띠. 지금 보는 화면이 시뮬레이터인지 모의인지 실전인지를 언제나 말한다. */
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { q } from '../api/keys.ts'
import { useSession } from '../auth/session.ts'
import { Icon } from '../components/ui/index.ts'
import { modeOf } from '../lib/labels.ts'
import { getBootMeta } from '../lib/runtime.ts'
import type { Schemas } from '../lib/schema.ts'

/** `canary`는 모양이 정해지지 않은 JSON이다. 알아보지 못하는 모양은 숨기지 않고 확인을 청한다. */
function CanaryChip({ canary }: { canary: Schemas['JsonPlain'] | undefined }) {
  if (canary === undefined || canary === null) return null
  const active = typeof canary === 'object' && 'active' in canary ? canary.active : undefined
  if (active === false) return null
  if (active === true) return <span className="chip tone-warning">카나리 단계(소량 주문)</span>
  return (
    <Link to="/risk" className="flex min-h-8 items-center">
      <span className="chip tone-warning">카나리: 확인 필요</span>
    </Link>
  )
}

export function ModeBanner() {
  const meta = getBootMeta()
  const { status } = useSession()
  // 로그인 화면도 이 띠를 쓴다. 세션 없이 물으면 401만 돌아온다.
  const { data: risk } = useQuery({ ...q.risk.status(), enabled: status === 'signed_in' })
  const { text, tone } = modeOf(meta)
  return (
    <div
      data-testid="mode-banner"
      // 보통 톤에는 바탕이 없다. 다른 톤의 바탕을 덮지 않도록 그때만 준다.
      className={`tone-${tone} ${tone === 'neutral' ? 'bg-raised' : ''} flex flex-wrap items-center justify-center gap-x-4 gap-y-1 border-b border-hairline px-4 py-1 text-table`}
    >
      <span className="text-ink-2">
        프로필 <strong className="font-mono text-ink">{meta.profile}</strong>
      </span>
      <strong className="flex items-center gap-1.5">
        <span className="inline-flex text-(--tone-ink)">
          <Icon name={tone === 'warning' || tone === 'critical' ? 'alert' : 'info'} />
        </span>
        {text}
      </strong>
      <CanaryChip canary={risk?.canary} />
    </div>
  )
}

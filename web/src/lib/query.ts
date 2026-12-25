/** `QueryClient` 공장과 폴링 간격. 폴링은 스트림의 안전망이라 스트림이 끊기면 간격이 짧아진다. */
import { QueryClient } from '@tanstack/react-query'
import { isRetryable } from '../api/errors.ts'
import { pollClassOf } from '../api/keys.ts'
import { POLL_MS, QUERY_GC_MS, QUERY_RETRY, QUERY_RETRY_DELAY_MS, QUERY_STALE_MS } from '../config.ts'
import { isStreamLive } from './runtime.ts'

/** 등급이 `static`이면 폴링하지 않는다. */
export function intervalFor(key: readonly unknown[]): number | false {
  const poll = pollClassOf(key)
  return poll === 'static' ? false : POLL_MS[poll][isStreamLive() ? 0 : 1]
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // 브라우저의 `offline`은 랜카드가 끊겼다는 뜻일 뿐이다. 기본값(`online`)이면 그동안 조회가 실패하지도 않고
        // 멈춰서 옛 값이 지금 값처럼 남는다. 언제나 보내 보고, 정말 끊겼으면 실패로 드러낸다.
        networkMode: 'always',
        staleTime: QUERY_STALE_MS,
        gcTime: QUERY_GC_MS,
        retry: (failures, error) => failures < QUERY_RETRY && isRetryable(error),
        retryDelay: QUERY_RETRY_DELAY_MS,
        refetchOnWindowFocus: true,
        refetchOnReconnect: true,
        refetchInterval: (query) => intervalFor(query.queryKey),
        refetchIntervalInBackground: false,
      },
      // 변경 요청은 자동으로 다시 보내지 않고(같은 멱등 키로 사람이 다시 보낸다), 연결될 때까지 미루지도 않는다.
      mutations: { networkMode: 'always', retry: false },
    },
  })
}

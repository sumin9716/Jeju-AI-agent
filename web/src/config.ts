/** 화면이 쓰는 상수. 같은 뜻의 숫자를 이 파일 밖에 적지 않는다. */

/** `document.title`의 뒤쪽. `index.html`의 제목과 같다. */
export const APP_TITLE = '키움 에이전트 운영'

const envBase: unknown = import.meta.env.VITE_API_BASE
/** openapi-fetch와 `EventSource`가 쓰는 절대 주소. 운영에서는 화면과 API의 출처가 같다. */
export const API_BASE: string = typeof envBase === 'string' && envBase !== '' ? envBase : window.location.origin

/**
 * 요청 하나의 기한. 서버가 명령 결과를 기다리는 시간(장폴링 최대 10초)보다 길어야 한다.
 * 기한이 없으면 응답 없는 서버 앞에서 긴급 정지 대화상자가 몇 분씩 `전송 중`에 묶인다.
 */
export const REQUEST_TIMEOUT_MS = 20_000
export const PROBE_TIMEOUT_MS = 5_000
export const DOWNLOAD_TIMEOUT_MS = 120_000

// 조회(TanStack Query). 재시도 횟수는 아키텍처 5.10절의 "대시보드 GET 1회"다.
export const QUERY_STALE_MS = 5_000
export const QUERY_GC_MS = 300_000
export const QUERY_RETRY = 1
export const QUERY_RETRY_DELAY_MS = 1_000

/** 등급별 폴링 간격 `[스트림이 live일 때, 아닐 때]`. 스트림이 끊긴 동안의 안전망이다. */
export const POLL_MS = {
  fast: [15_000, 3_000],
  normal: [60_000, 10_000],
  slow: [300_000, 60_000],
} as const

// 스트림
export const SSE_WATCHDOG_MS = 5_000
export const SSE_BACKOFF_STEPS_MS = [1_000, 2_000, 4_000, 8_000, 15_000] as const
export const SSE_BACKOFF_JITTER = 0.2
export const SSE_TOO_SLOW_WINDOW_MS = 30_000
export const SSE_INVALIDATE_WINDOW_MS = 300
export const SSE_INVALIDATE_WINDOW_FAST_MS = 1_000
export const SSE_DOWN_BANNER_AFTER_MS = 10_000
export const ACTIVITY_BUFFER_SIZE = 500

// 명령
export const COMMAND_POLL_WAIT_MS = 10_000
export const COMMAND_POLL_RETRY_MS = 2_000
export const COMMAND_TRACK_MAX_MS = 900_000
export const COMMAND_SUCCESS_CLOSE_MS = 600

// 승인
export const APPROVAL_URGENT_S = 30
export const APPROVAL_ANNOUNCE_AT_S = [60, 30, 10] as const

// 토스트·세션·뼈대
export const TOAST_MAX_VISIBLE = 4
export const TOAST_INFO_MS = 5_000
export const TOAST_WARN_MS = 10_000
export const TOAST_COLLAPSE_MS = 10_000
export const SESSION_EXPIRY_WARN_S = 300
export const SKELETON_DELAY_MS = 150

// 목록·차트
export const PAGE_LIMIT = 50
export const CANDLE_LIMIT = 300
export const CHART_MIN_POINTS = 2
export const CHART_HEIGHT_PX = 420
export const CHART_CARD_HEIGHT_PX = 240
export const EQUITY_RANGE_DAYS = 30
export const PERFORMANCE_RANGE_DAYS = 90
export const PRICE_FLASH_MS = 400

// 긴 본문
export const TEXT_PREVIEW_CHARS = 4_000
export const PRESENT_INPUT_CHARS = 1_200

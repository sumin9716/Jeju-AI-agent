/** recharts 두 차트가 함께 쓰는 축의 모양과 눈금 자리. */
import { fmtCompactKRW, fmtKRW, fmtPrice } from '../lib/format.ts'

const TICK = { fill: 'var(--color-ink-2)', fontSize: 12 }

export const X_AXIS = {
  tick: TICK,
  tickLine: false,
  // 양 끝 눈금의 글자가 제 점의 바로 아래에 놓일 폭.
  padding: { left: 16, right: 16 },
  // 자리가 모자라면 첫 눈금부터 같은 간격으로 건너뛰며 적는다.
  interval: 'equidistantPreserveStart',
  minTickGap: 24,
} as const

export const Y_AXIS = {
  tick: TICK,
  tickLine: false,
  axisLine: false,
  width: 'auto',
} as const

/** 금액 축이 적어도 보이는 폭. 몇백 원의 차이가 화면을 꽉 채우지 않는다. */
export const MIN_SPAN_KRW = 10_000
/** 눈금 사이 칸 수의 위쪽 한계. */
const MAX_BANDS = 6
/** 억 단위 소수 둘째 자리. 이 간격부터는 억으로 줄여 적어도 금액이 깎이지 않는다. */
const COMPACT_STEP_KRW = 1_000_000

/** 억으로 줄이지 않고 만원 단위로 끝까지 적는다. */
function fmtManwon(krw: number): string {
  return Math.abs(krw) < 10_000 ? fmtKRW(krw) : `${fmtPrice(krw / 10_000)}만원`
}

/**
 * 금액 세로축의 범위, 눈금, 눈금의 글자. 라이브러리에 맡기면 1억 언저리의 하루가 `1억원, 1억원, 1.01억원`처럼
 * 같은 글자의 눈금이 된다. 여기서는 간격을 먼저 정하고 그 간격이 그대로 드러나는 단위로 적는다.
 * 폭은 `MIN_SPAN_KRW` 이상으로 부른다.
 */
export function krwAxis(from: number, to: number) {
  const least = (to - from) / MAX_BANDS
  const unit = 10 ** Math.floor(Math.log10(least))
  const step = unit * ([1, 2, 5].find((m) => m * unit >= least) ?? 10)
  const ticks: number[] = []
  for (let v = Math.ceil(from / step) * step; v <= to; v += step) ticks.push(v)
  return { domain: [from, to], ticks, tickFormatter: step >= COMPACT_STEP_KRW ? fmtCompactKRW : fmtManwon }
}

const MINUTE_MS = 60_000
const STEPS_MIN = [1, 2, 5, 10, 15, 30, 60, 120, 180] as const
/** 정규장(09:00~15:30)이 한 시간 간격이 되는 수. */
const MAX_STEPS = 7

/**
 * 시간축의 눈금. 라이브러리에 맡기면 09:13:20 같은 자리에 놓이므로 정각·30분 같은 자리를 고른다.
 * KST는 UTC보다 정확히 9시간 빨라, 3시간 이하의 간격은 UTC로 맞춰도 KST의 정시에 떨어진다.
 */
export function timeTicks(fromMs: number, toMs: number): number[] {
  const stepMin = STEPS_MIN.find((m) => (toMs - fromMs) / (m * MINUTE_MS) <= MAX_STEPS) ?? 180
  const step = stepMin * MINUTE_MS
  const ticks: number[] = []
  for (let t = Math.ceil(fromMs / step) * step; t <= toMs; t += step) ticks.push(t)
  return ticks
}

/** 날짜가 바뀌는 첫 자리들. 하루에 점이 여럿이어도 같은 날짜를 두 번 적지 않는다. */
export function dateTicks(dates: readonly string[]): number[] {
  return dates.flatMap((d, i) => (i === 0 || d !== dates[i - 1] ? [i] : []))
}

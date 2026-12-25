import { CHART_MIN_POINTS } from '../config.ts'
import { DASH } from '../lib/format.ts'

export interface SparklineProps {
  values: readonly number[]
  /** 무엇의 흐름인지. 축이 없으므로 이 글자가 유일한 설명이다. */
  label: string
  width?: number
  height?: number
}

const STROKE = 2

/** 표나 타일 안의 작은 꺾은선. 값을 읽는 차트가 아니라 모양을 보는 차트다. */
export function Sparkline({ values, label, width = 96, height = 24 }: SparklineProps) {
  if (values.length < CHART_MIN_POINTS) {
    return (
      <span role="img" aria-label={`${label}: 자료 부족`} className="text-ink-2">
        {DASH}
      </span>
    )
  }
  const min = Math.min(...values)
  const range = Math.max(...values) - min
  // 선 두께의 절반만큼 안쪽에 그려 위아래가 잘리지 않게 한다.
  const x = (i: number) => STROKE / 2 + (i / (values.length - 1)) * (width - STROKE)
  const y = (v: number) => (range === 0 ? height / 2 : height - STROKE / 2 - ((v - min) / range) * (height - STROKE))
  return (
    <svg role="img" aria-label={label} width={width} height={height} viewBox={`0 0 ${width} ${height}`} className="inline-block">
      <polyline
        points={values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')}
        fill="none"
        stroke="var(--color-series-1)"
        strokeWidth={STROKE}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

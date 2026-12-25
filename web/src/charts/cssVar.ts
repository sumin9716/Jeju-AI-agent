/**
 * 캔버스 차트가 쓰는 색. CSS 변수는 캔버스에 바로 넣을 수 없어 계산된 값을 읽는다.
 * 스타일시트가 없는 곳(테스트)에서는 아래 사본을 쓴다. 사본이 index.css와 어긋나면 테스트가 실패한다.
 */
export const TOKEN_FALLBACK: Record<string, string> = {
  '--color-plane': '#0b0b0b',
  '--color-surface': '#191919',
  '--color-raised': '#222222',
  '--color-ink': '#efefef',
  '--color-ink-2': '#9c9c9c',
  '--color-ink-3': '#7a7a7a',
  '--color-hairline': 'rgb(255 255 255 / 0.1)',
  '--color-grid': '#303030',
  '--color-axis': '#474747',
  '--color-control': '#6b6b6b',
  '--color-up': '#eb6263',
  '--color-down': '#338ced',
  '--color-up-ink': '#f28b8c',
  '--color-down-ink': '#6aabf1',
  '--color-series-1': '#00a888',
  '--color-series-2': '#9887ef',
  '--color-series-3': '#d28e05',
  '--color-context': '#6b6b6b',
  '--color-good': '#0aac23',
  '--color-good-ink': '#53c556',
  '--color-warning': '#fbb315',
  '--color-serious': '#f18a59',
  '--color-critical': '#dc3c3d',
  '--color-critical-ink': '#f07070',
  '--color-critical-fill': '#d33536',
}

/** 지금 테마의 토큰 값. 모르는 이름이면 빈 문자열. */
export function cssVar(name: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value === '' ? (TOKEN_FALLBACK[name] ?? '') : value
}

/**
 * 16진 색에 투명도를 준다. 빌드가 `#ffffff`를 `#fff`로 줄이므로 짧은 꼴도 받는다.
 * 16진 색이 아니면 그대로 돌려준다(색이 사라지는 것보다 불투명한 편이 낫다).
 */
export function withAlpha(color: string, alpha: number): string {
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(color)?.[1]
  if (hex === undefined) return color
  const full = hex.length === 3 ? [...hex].map((c) => c + c).join('') : hex
  const [r, g, b] = [0, 2, 4].map((i) => Number.parseInt(full.slice(i, i + 2), 16))
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

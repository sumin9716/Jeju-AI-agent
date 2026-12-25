/** 토큰 표와 공용 클래스는 다른 패키지가 이름으로 기대는 계약이다. 스타일 원문을 읽어 확인한다. */
import { expect, it } from 'vitest'
import { PRICE_FLASH_MS } from '../../config.ts'

const [raw = ''] = Object.values(
  import.meta.glob<string>('../../index.css', { query: '?raw', import: 'default', eager: true }),
)
const css = raw.replace(/\/\*[\s\S]*?\*\//g, '')

/** `머리 { … }`의 안쪽. 중괄호의 짝을 세어 찾는다. */
function block(head: string, within = css): string {
  const start = within.indexOf(`${head} {`)
  if (start < 0) return ''
  let depth = 0
  for (let i = within.indexOf('{', start); i < within.length; i++) {
    if (within[i] === '{') depth++
    if (within[i] === '}' && --depth === 0) return within.slice(within.indexOf('{', start) + 1, i)
  }
  return ''
}

/** 그 블록의 사용자 속성. 안에 든 다른 블록은 보지 않는다. */
function tokensIn(text: string): Record<string, string> {
  return Object.fromEntries([...text.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value]))
}

const DARK = {
  plane: '#0b0b0b', surface: '#191919', raised: '#222222',
  ink: '#efefef', 'ink-2': '#9c9c9c', 'ink-3': '#7a7a7a',
  hairline: 'rgb(255 255 255 / 0.1)', grid: '#303030', axis: '#474747', control: '#6b6b6b',
  up: '#eb6263', down: '#338ced', 'up-ink': '#f28b8c', 'down-ink': '#6aabf1',
  'series-1': '#00a888', 'series-2': '#9887ef', 'series-3': '#d28e05', context: '#6b6b6b',
  good: '#0aac23', 'good-ink': '#53c556', warning: '#fbb315', serious: '#f18a59',
  critical: '#dc3c3d', 'critical-ink': '#f07070', 'critical-fill': '#d33536',
}
const LIGHT = {
  plane: '#ffffff', surface: '#ffffff', raised: '#f5f5f5', ink: '#1a1a1a', 'ink-2': '#5f5f5f',
  hairline: 'rgb(0 0 0 / 0.15)', grid: '#e3e3e3', axis: '#b5b5b5',
  up: '#ec4647', down: '#257de0', 'up-ink': '#c9302f', 'down-ink': '#1a63c0',
  'series-1': '#00b894', 'good-ink': '#1a1a1a', 'critical-ink': '#1a1a1a',
}
const SIZES = { hero: [48, 56], stat: [28, 36], title: [20, 28], section: [16, 24], body: [14, 22], table: [13, 20], caption: [12, 18] }
const colors = (table: Record<string, string>) =>
  Object.fromEntries(Object.entries(table).map(([name, value]) => [`--color-${name}`, value]))

it('tokens_and_light_overrides_present', () => {
  const theme = tokensIn(block('@theme static'))
  const sizes = Object.entries(SIZES).flatMap(([name, [size, line]]) => [
    [`--text-${name}`, `${size}px`],
    [`--text-${name}--line-height`, `${line}px`],
  ])
  const { '--font-sans': sans, '--font-mono': mono, ...rest } = theme
  expect(rest).toEqual({ ...colors(DARK), ...Object.fromEntries(sizes) })
  expect(sans).toMatch(/^system-ui, .*"Malgun Gothic".*sans-serif$/)
  expect(mono).toMatch(/monospace$/)

  // 발표용 보기와 인쇄가 같은 표를 쓴다.
  const light = block('@variant light-theme', block(':root'))
  expect(tokensIn(light)).toEqual(colors(LIGHT))
  const variant = block('@custom-variant light-theme')
  expect(block('&:where(.theme-light)', variant)).toContain('@slot')
  expect(block('@media print', variant)).toContain('@slot')
})

it('component_classes_present', () => {
  const layer = block('@layer components')
  const tones = ['good', 'warning', 'serious', 'critical', 'neutral', 'info'].map((t) => `tone-${t}`)
  const names = [
    'card', 'num', 'dir-up', 'dir-down', 'dir-flat',
    'btn', 'btn-primary', 'btn-danger', 'btn-ghost', 'btn-sm',
    'field', 'field-label', 'field-error', 'badge', 'chip', 'banner', ...tones,
    'skip-link', 'flash-up', 'flash-down',
  ]
  for (const name of names) expect(layer, name).toMatch(new RegExp(`(^|\\n)\\s*\\.${name}\\s*[,{]`))
  expect(block('.num', layer)).toMatch(/tabular-nums[\s\S]*text-align: right/)
  expect(block('.dir-up', layer)).toContain('var(--color-up-ink)')
  expect(block('.dir-down', layer)).toContain('var(--color-down-ink)')
  expect(block(':focus-visible')).toMatch(/outline: 2px solid var\(--color-ink\);\s*outline-offset: 2px/)
})

it('flash_length_matches_config_and_respects_reduced_motion', () => {
  const layer = block('@layer components')
  for (const dir of ['up', 'down']) {
    expect(block(`.flash-${dir}`, layer)).toContain(`flash-${dir} ${PRICE_FLASH_MS}ms`)
    expect(block(`@keyframes flash-${dir}`)).toContain(`var(--color-${dir})`)
  }
  const still = block('@media (prefers-reduced-motion: reduce)', layer)
  expect(still).toMatch(/\.flash-up,\s*\.flash-down/)
  expect(still).toContain('animation: none')
})

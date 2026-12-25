import { afterEach, expect, it } from 'vitest'
import { cssVar, TOKEN_FALLBACK, withAlpha } from './cssVar.ts'

const [css = ''] = Object.values(
  import.meta.glob<string>('../index.css', { query: '?raw', import: 'default', eager: true }),
)

const root = document.documentElement.style
afterEach(() => root.removeProperty('--color-up'))

it('fallback_matches_index_css', () => {
  const theme = /@theme static \{([\s\S]*?)\n\}/.exec(css)?.[1] ?? ''
  const colors = Object.fromEntries([...theme.matchAll(/(--color-[\w-]+):\s*([^;]+);/g)].map(([, n, v]) => [n, v]))
  expect(Object.keys(colors).length).toBeGreaterThan(20)
  expect(TOKEN_FALLBACK).toEqual(colors)
})

it('up_is_red_and_down_is_blue', () => {
  const strongest = (hex: string | undefined) => {
    const rgb = [1, 3, 5].map((i) => Number.parseInt((hex ?? '').slice(i, i + 2), 16))
    return ['red', 'green', 'blue'][rgb.indexOf(Math.max(...rgb))]
  }
  for (const name of ['--color-up', '--color-up-ink']) expect(strongest(TOKEN_FALLBACK[name]), name).toBe('red')
  for (const name of ['--color-down', '--color-down-ink']) expect(strongest(TOKEN_FALLBACK[name]), name).toBe('blue')
})

it('css_var_prefers_the_current_theme', () => {
  expect(cssVar('--color-up')).toBe('#eb6263')
  root.setProperty('--color-up', ' #ec4647 ')
  expect(cssVar('--color-up')).toBe('#ec4647')
  expect(cssVar('--no-such-token')).toBe('')
})

it('with_alpha', () => {
  const cases: [color: string, alpha: number, out: string][] = [
    ['#eb6263', 0.5, 'rgba(235, 98, 99, 0.5)'],
    ['#EB6263', 0, 'rgba(235, 98, 99, 0)'],
    // 빌드가 줄여 쓴 색.
    ['#fff', 0.1, 'rgba(255, 255, 255, 0.1)'],
    // 모르는 표기는 색을 잃지 않고 그대로 둔다.
    ['rgb(1 2 3)', 0.5, 'rgb(1 2 3)'],
    ['', 0.5, ''],
  ]
  for (const [color, alpha, out] of cases) expect(withAlpha(color, alpha), color).toBe(out)
})

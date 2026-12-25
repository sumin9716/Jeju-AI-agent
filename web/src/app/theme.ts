/**
 * 화면 밝기. 어두운 화면이 기본이고, 프로젝터나 밝은 방에서는 밝은 화면으로 바꾼다.
 * 브라우저 저장소를 쓰지 않으므로 새로 고치면 기본으로 돌아온다.
 */
import { createStore, useStore } from '../lib/store.ts'

export type Theme = 'dark' | 'light'

const theme = createStore<Theme>('dark')

function paint(light: boolean): void {
  document.documentElement.classList.toggle('theme-light', light)
}

export function useTheme(): Theme {
  return useStore(theme, (t) => t)
}

export function setTheme(next: Theme): void {
  // 캔버스 차트는 만들어질 때 색 토큰을 읽는다. 화면이 다시 그려지기 전에 토큰부터 바꾼다.
  paint(next === 'light')
  theme.set(next)
}

/** 발표용 보기는 언제나 밝다. 돌려받은 함수를 부르면 고른 밝기로 돌아간다. */
export function forceLight(): () => void {
  paint(true)
  return () => paint(theme.get() === 'light')
}

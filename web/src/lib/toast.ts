/** 토스트 저장소. 그리는 것은 `app/Toaster.tsx`이고 여기는 무엇을 보일지만 안다. */
import { TOAST_COLLAPSE_MS } from '../config.ts'
import { wallNowMs } from './clock.ts'
import { createStore, useStore } from './store.ts'

export type Tone = 'good' | 'warning' | 'serious' | 'critical' | 'neutral' | 'info'

export interface Toast {
  id: number
  tone: Tone
  title: string
  body?: string
  /** 사람이 닫을 때까지 남는다. */
  sticky: boolean
  /** 같은 `collapseKey`로 겹쳐 온 횟수. */
  count: number
  collapseKey?: string
  link?: { label: string; to: string }
}

const toasts = createStore<readonly Toast[]>([])
let nextId = 1
/** 접기 창은 벽시계로 잰다. 배속 시계에서도 사람이 느끼는 10초가 기준이다. */
const lastPushedAt = new Map<number, number>()

export function pushToast(t: {
  tone: Tone
  title: string
  body?: string
  sticky?: boolean
  collapseKey?: string
  link?: Toast['link']
}): number {
  const now = wallNowMs()
  const sticky = t.sticky ?? (t.tone === 'serious' || t.tone === 'critical')
  const repeated = toasts.get().findLast(
    (x) =>
      t.collapseKey !== undefined &&
      x.collapseKey === t.collapseKey &&
      now - (lastPushedAt.get(x.id) ?? -Infinity) < TOAST_COLLAPSE_MS &&
      // 저절로 닫힐 토스트가 뒤에 온 심각한 알림을 삼키지 않게, 더 심해진 것은 새로 띄운다.
      (x.sticky || !sticky),
  )
  if (repeated !== undefined) {
    lastPushedAt.set(repeated.id, now)
    toasts.set((list) => list.map((x) => (x.id === repeated.id ? { ...x, count: x.count + 1 } : x)))
    return repeated.id
  }
  const id = nextId++
  lastPushedAt.set(id, now)
  toasts.set((list) => [
    ...list,
    { id, tone: t.tone, title: t.title, body: t.body, sticky, count: 1, collapseKey: t.collapseKey, link: t.link },
  ])
  return id
}

export function dismissToast(id: number): void {
  lastPushedAt.delete(id)
  toasts.set((list) => (list.some((x) => x.id === id) ? list.filter((x) => x.id !== id) : list))
}

/** 오래된 것부터. */
export function useToasts(): readonly Toast[] {
  return useStore(toasts, (s) => s)
}

export function clearToasts(): void {
  lastPushedAt.clear()
  toasts.set((list) => (list.length === 0 ? list : []))
}

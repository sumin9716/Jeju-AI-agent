/** 작은 외부 저장소. 스트림에서 온 휘발 상태처럼 조회 캐시에 넣지 않는 값을 담는다. */
import { useSyncExternalStore } from 'react'

export interface Store<T> {
  get(): T
  set(next: T | ((prev: T) => T)): void
  subscribe(fn: () => void): () => void
}

export function createStore<T>(initial: T): Store<T> {
  let state = initial
  const listeners = new Set<() => void>()
  return {
    get: () => state,
    set(next) {
      const value = typeof next === 'function' ? (next as (prev: T) => T)(state) : next
      if (Object.is(value, state)) return
      state = value
      // 통지 도중에 구독이 바뀌어도 이번 통지의 대상은 흔들리지 않게 사본을 돈다.
      for (const fn of [...listeners]) fn()
    },
    subscribe(fn) {
      listeners.add(fn)
      return () => {
        listeners.delete(fn)
      }
    },
  }
}

/** `selector`는 원시값이나 저장소 안의 같은 참조를 돌려줘야 한다(매번 새 객체면 무한히 다시 그린다). */
export function useStore<T, S>(store: Store<T>, selector: (s: T) => S): S {
  const read = () => selector(store.get())
  return useSyncExternalStore(store.subscribe, read, read)
}

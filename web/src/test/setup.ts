/**
 * 모든 테스트 파일에 앞서 도는 준비. jsdom에 없는 것을 채우고, 테스트가 끝날 때마다
 * 전역 상태를 되돌리고, 조용히 지나간 문제(`console.error`, 답 없는 요청)를 실패로 바꾼다.
 */
import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { setCsrfToken } from '../api/client.ts'
import { resetClock } from '../lib/clock.ts'
import { resetRuntime } from '../lib/runtime.ts'
import { clearToasts } from '../lib/toast.ts'
import { recordConsoleError, takeProblems } from './guards.ts'

export { allowConsoleError } from './guards.ts'

// 처음 여는 화면은 그 청크(차트, 표)를 변환해 들이는 시간까지 기다린다. 여러 검사가 함께 도는 기계에서는 기본값
// 1초를 넘겨, 고장이 없는데도 실패한다. 테스트 하나의 제한(`vite.config.ts`의 `testTimeout`)보다는 짧아야
// 무엇이 나타나지 않았는지가 오류에 남는다.
configure({ asyncUtilTimeout: 5_000 })

// 스텁을 끼우지 않은 요청이 실제 소켓으로 나가지 않게 한다. 연결 실패와 같은 모양으로 거절한다.
globalThis.fetch = () => Promise.reject(new TypeError('stubApi 없이 요청했습니다'))

const dialog = HTMLDialogElement.prototype
dialog.showModal ??= function showModal(this: HTMLDialogElement) {
  this.setAttribute('open', '')
}
dialog.close ??= function close(this: HTMLDialogElement, returnValue?: string) {
  if (!this.hasAttribute('open')) return
  this.removeAttribute('open')
  if (returnValue !== undefined) this.returnValue = returnValue
  this.dispatchEvent(new Event('close'))
}

globalThis.ResizeObserver ??= class implements ResizeObserver {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}

globalThis.matchMedia ??= (query: string): MediaQueryList =>
  Object.assign(new EventTarget(), {
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
  }) as MediaQueryList

Element.prototype.scrollIntoView ??= () => {}

URL.createObjectURL ??= () => 'blob:test'
URL.revokeObjectURL ??= () => {}

// Testing Library는 Jest의 가짜 타이머만 알아본다. 이 이름이 없으면 `vi.useFakeTimers()` 아래에서
// `findBy*`·`waitFor`·`user.*`가 끝나지 않는다. 쓰는 함수는 이것 하나다.
Object.assign(globalThis, { jest: { advanceTimersByTime: (ms: number) => vi.advanceTimersByTime(ms) } })

const originalError = console.error

beforeEach(() => {
  console.error = (...args: unknown[]) => recordConsoleError(args)
})

afterEach(() => {
  cleanup()
  // 가짜 타이머를 켠 채 끝나면 다음 테스트의 시간이 흐르지 않는다. 가짜 타이머에 건 스파이부터 걷어야
  // 진짜 `setTimeout`의 자리에 가짜가 되돌아오지 않는다.
  vi.restoreAllMocks()
  vi.useRealTimers()
  resetRuntime()
  resetClock()
  clearToasts()
  setCsrfToken(null)
  console.error = originalError
  const problems = takeProblems()
  if (problems.length > 0) throw new Error(problems.join('\n'))
})

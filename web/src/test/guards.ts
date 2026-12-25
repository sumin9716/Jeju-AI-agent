/** 테스트마다 켜지는 감시. `setup.ts`가 검사하고, 도우미와 테스트가 여기에 신고한다. */

/** 답이 정해지지 않은 요청이 남았는지 물어볼 수 있는 것(`stubApi`가 만든다). */
export interface UnhandledSource {
  unhandledRoutes(): string[]
}

const sources = new Set<UnhandledSource>()
const errors: string[] = []
let errorsAllowed = false

export function watchUnhandled(source: UnhandledSource): void {
  sources.add(source)
}

export function recordConsoleError(args: readonly unknown[]): void {
  errors.push(args.map((a) => (a instanceof Error ? (a.stack ?? a.message) : String(a))).join(' '))
}

/** 이 테스트에서만 `console.error`를 허용한다(오류 경계처럼 React가 스스로 기록하는 경우). */
export function allowConsoleError(): void {
  errorsAllowed = true
}

/** 이번 테스트의 문제를 모아 돌려주고 감시를 비운다. 다음 테스트로 새지 않게 언제나 함께 비운다. */
export function takeProblems(): string[] {
  const problems = [...sources].flatMap((s) => s.unhandledRoutes().map((r) => `답을 정하지 않은 요청: ${r}`))
  if (!errorsAllowed) problems.push(...errors.map((e) => `console.error: ${e}`))
  sources.clear()
  errors.length = 0
  errorsAllowed = false
  return problems
}

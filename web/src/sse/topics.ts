/**
 * 이벤트 토픽 → 다시 읽을 조회 키의 접두사. 화면은 이벤트 내용으로 값을 고치지 않고 서버에 다시 묻는다.
 * `['events']`는 어디에도 없다: 활동 로그는 실시간 버퍼를 목록 앞에 덧붙이므로 다시 읽을 까닭이 없다.
 */

/** 서버의 토픽 목록과 같은 순서, 같은 이름이다. */
export const TOPICS = [
  'system',
  'trading',
  'command',
  'scheduler',
  'market',
  'agent',
  'risk',
  'approval',
  'intent',
  'order',
  'fill',
  'position',
  'account',
  'reconcile',
  'broker',
  'security',
  'notify',
  'report',
  'conformance',
] as const

export type Topic = (typeof TOPICS)[number]

type KeyPrefix = readonly unknown[]

export const TOPIC_KEYS: Record<Topic, readonly KeyPrefix[]> = {
  system: [['system', 'status'], ['system', 'config'], ['system', 'backups'], ['control'], ['overview']],
  trading: [['control'], ['risk', 'status'], ['settings'], ['overview']],
  command: [['commands'], ['audit']],
  scheduler: [['system', 'jobs'], ['system', 'job-runs']],
  market: [['market'], ['overview'], ['system', 'status']],
  agent: [['runs'], ['llm'], ['overview'], ['market', 'markers']],
  risk: [['risk'], ['positions'], ['market', 'instrument']],
  approval: [['approvals'], ['intents'], ['runs'], ['overview'], ['risk', 'status']],
  intent: [['intents'], ['runs'], ['positions', 'detail']],
  order: [['orders'], ['intents'], ['positions'], ['overview'], ['risk', 'status']],
  fill: [
    ['fills'],
    ['orders'],
    ['intents'],
    ['positions'],
    ['overview'],
    ['risk', 'status'],
    ['market', 'markers'],
  ],
  position: [['positions'], ['overview'], ['risk', 'status']],
  account: [['overview'], ['equity'], ['risk', 'status']],
  reconcile: [['system', 'reconcile-runs'], ['system', 'reconcile-diffs'], ['overview'], ['risk', 'blocks']],
  broker: [['system', 'broker-calls'], ['system', 'status'], ['system', 'wire-assumptions']],
  security: [['audit']],
  notify: [['notifications']],
  report: [['reports'], ['artifacts'], ['performance']],
  conformance: [['system', 'conformance'], ['system', 'wire-assumptions'], ['artifacts']],
}

function isTopic(name: string): name is Topic {
  return Object.hasOwn(TOPIC_KEYS, name)
}

function covers(prefix: KeyPrefix, key: KeyPrefix): boolean {
  return prefix.every((part, i) => part === key[i])
}

/**
 * 토픽들의 접두사를 합친다. 모르는 토픽이 하나라도 있으면 `[[]]`(전부)이다 — 무엇이 낡았는지 모르기 때문이다.
 * 다른 접두사에 덮이는 것은 뺀다. 남기면 같은 조회가 겹쳐 무효화되어 요청이 두 번 나간다.
 */
export function keysForTopics(topics: Iterable<string>): KeyPrefix[] {
  const keys: KeyPrefix[] = []
  for (const topic of topics) {
    if (!isTopic(topic)) return [[]]
    for (const key of TOPIC_KEYS[topic]) {
      if (!keys.some((kept) => covers(kept, key))) keys.push(key)
    }
  }
  return keys.filter((key) => !keys.some((other) => other !== key && covers(other, key)))
}

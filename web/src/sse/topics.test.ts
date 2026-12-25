import { describe, expect, it } from 'vitest'
import { qk } from '../api/keys.ts'
import { TOPIC_LABEL } from '../lib/labels.ts'
import { keysForTopics, type Topic, TOPIC_KEYS, TOPICS } from './topics.ts'

type Key = readonly unknown[]

const covers = (prefix: Key, key: Key) => prefix.every((part, i) => part === key[i])
const touched = (topics: readonly Topic[], key: Key) => topics.some((t) => TOPIC_KEYS[t].some((p) => covers(p, key)))

const SYMBOL = '005930'
const RUN = 'run:2026-12-23:cycle:0910'
const RANGE = { from: '2026-12-01', to: '2026-12-23' }

/** 화면마다 읽는 조회와, 아키텍처 13.5절 표가 그 화면에 적은 무효화 토픽. */
const SCREENS: { name: string; topics: readonly Topic[]; keys: readonly Key[]; polled?: readonly Key[] }[] = [
  {
    name: '셸',
    topics: ['trading', 'approval', 'system'],
    keys: [qk.control.state, qk.risk.status, qk.approvals.list('pending', null)],
  },
  {
    name: '개요',
    topics: ['account', 'position', 'fill', 'agent', 'scheduler'],
    keys: [qk.overview, qk.equity(), qk.runs.list({}, null), qk.fills.list({}, null), qk.system.jobs, qk.llm.usage()],
    // 거래일 단위의 집계라 장중 이벤트로는 바뀌지 않는다. 리포트가 나올 때(`report`) 다시 읽는다.
    polled: [qk.performance(RANGE)],
  },
  {
    name: '포지션',
    topics: ['position', 'fill', 'risk'],
    keys: [qk.positions.list(false), qk.positions.detail(SYMBOL), qk.market.markers(SYMBOL)],
    // 봉은 시세가 만든다. 짧은 주기의 폴링이 따라간다.
    polled: [qk.market.candles(SYMBOL, '1m')],
  },
  {
    name: '주문·체결',
    topics: ['intent', 'order', 'fill'],
    keys: [
      qk.intents.list({}, null),
      qk.intents.detail('int:1'),
      qk.orders.list({}, null),
      qk.orders.detail(17),
      qk.fills.list({}, null),
    ],
  },
  {
    name: '판단 기록',
    topics: ['agent', 'intent'],
    keys: [qk.runs.list({}, null), qk.runs.detail(RUN), qk.runs.snapshot(RUN), qk.llm.call(1)],
  },
  {
    name: '시세',
    topics: ['market'],
    keys: [
      qk.market.session,
      qk.market.watchlist,
      qk.market.quotes([SYMBOL]),
      qk.market.candles(SYMBOL, '1d'),
      qk.market.instrument(SYMBOL),
    ],
  },
  {
    name: '리스크·제어',
    topics: ['trading', 'risk', 'approval'],
    keys: [
      qk.control.state,
      qk.risk.status,
      qk.risk.blocks(),
      qk.settings.runtime,
      qk.approvals.list('all', null),
      qk.approvals.detail('apr:01'),
    ],
  },
  {
    name: '리포트',
    topics: ['report'],
    keys: [qk.reports.list, qk.reports.detail('2026-12-23'), qk.artifacts.list({})],
  },
  {
    name: '시스템',
    topics: ['system', 'broker', 'scheduler', 'reconcile', 'conformance'],
    keys: [
      qk.system.status,
      qk.system.jobs,
      qk.system.jobRuns({}),
      qk.system.reconcileRuns({}, null),
      qk.system.reconcileDiffs({}, null),
      qk.system.brokerCalls({}, null),
      qk.system.config,
      qk.system.wireAssumptions,
      qk.system.conformance,
      qk.system.backups,
    ],
    // 요율은 배포 때만, 캘린더와 LLM 비용은 다른 화면의 토픽(`market`, `agent`)으로 바뀐다.
    polled: [qk.system.feeSchedule, qk.market.calendar(2026), qk.llm.usage()],
  },
]

/** 활동 화면의 네 목록. 이벤트 목록만은 무효화하지 않고 실시간 버퍼를 앞에 덧붙인다. */
const ACTIVITY = [qk.audit.list({}, null), qk.commands.list({}, null), qk.notifications.list({}, null)]

describe('토픽 표', () => {
  it('nineteen_topics', () => {
    expect(TOPICS).toHaveLength(19)
    expect([...TOPICS].sort()).toEqual([
      'account',
      'agent',
      'approval',
      'broker',
      'command',
      'conformance',
      'fill',
      'intent',
      'market',
      'notify',
      'order',
      'position',
      'reconcile',
      'report',
      'risk',
      'scheduler',
      'security',
      'system',
      'trading',
    ])
  })

  /** frontend.md 4.5절의 표에서 옮겨 적은 것이다. 빠진 키는 화면이 폴링 때까지 낡아 있는 것으로만 드러난다. */
  it('every_topic_has_keys', () => {
    const table = Object.fromEntries(
      Object.entries(TOPIC_KEYS).map(([topic, keys]) => [topic, keys.map((key) => key.join('/')).join(' ')]),
    )
    expect(table).toEqual({
      system: 'system/status system/config system/backups control overview',
      trading: 'control risk/status settings overview',
      command: 'commands audit',
      scheduler: 'system/jobs system/job-runs',
      market: 'market overview system/status',
      agent: 'runs llm overview market/markers',
      risk: 'risk positions market/instrument',
      approval: 'approvals intents runs overview risk/status',
      intent: 'intents runs positions/detail',
      order: 'orders intents positions overview risk/status',
      fill: 'fills orders intents positions overview risk/status market/markers',
      position: 'positions overview risk/status',
      account: 'overview equity risk/status',
      reconcile: 'system/reconcile-runs system/reconcile-diffs overview risk/blocks',
      broker: 'system/broker-calls system/status system/wire-assumptions',
      security: 'audit',
      notify: 'notifications',
      report: 'reports artifacts performance',
      conformance: 'system/conformance system/wire-assumptions artifacts',
    })
  })

  it('every_topic_has_label', () => {
    expect(Object.keys(TOPIC_LABEL).sort()).toEqual([...TOPICS].sort())
  })

  it.each(SCREENS)('topics_cover_architecture_table: $name', ({ topics, keys, polled = [] }) => {
    for (const key of keys) expect(touched(topics, key), `${JSON.stringify(key)}를 다시 읽게 하는 토픽`).toBe(true)
    // 폴링에 맡긴다고 적은 것이 표의 토픽에 걸리게 되면 이 목록에서 옮긴다.
    for (const key of polled) expect(touched(topics, key), JSON.stringify(key)).toBe(false)
    for (const topic of topics) {
      expect(
        keys.some((key) => touched([topic], key)),
        `${topic}이 이 화면의 조회를 하나라도 건드린다`,
      ).toBe(true)
    }
  })

  it('topics_cover_architecture_table: 활동 로그', () => {
    for (const key of ACTIVITY) expect(touched(TOPICS, key), JSON.stringify(key)).toBe(true)
    expect(touched(TOPICS, qk.events.list({}, null))).toBe(false)
  })

  it('prefixes_exist_in_qk', () => {
    const known = [...SCREENS.flatMap((s) => [...s.keys, ...(s.polled ?? [])]), ...ACTIVITY]
    for (const topic of TOPICS) {
      for (const prefix of TOPIC_KEYS[topic]) {
        expect(
          known.some((key) => covers(prefix, key)),
          `${topic} → ${JSON.stringify(prefix)}`,
        ).toBe(true)
      }
    }
  })
})

describe('keysForTopics', () => {
  it('merges_and_dedupes', () => {
    expect(keysForTopics(['command', 'security', 'command'])).toEqual([['commands'], ['audit']])
    expect(keysForTopics([])).toEqual([])
  })

  it.each([[['risk', 'order']], [['order', 'risk']]])('drops_keys_covered_by_shorter_prefix: %j', (topics) => {
    const keys = keysForTopics(topics).map((k) => k.join('/'))
    expect(keys.sort()).toEqual(['intents', 'market/instrument', 'orders', 'overview', 'positions', 'risk'])
  })

  it('unknown_topic_means_everything', () => {
    expect(keysForTopics(['order', 'brand_new'])).toEqual([[]])
    // 객체의 기본 속성 이름이 토픽으로 읽히면 안 된다.
    expect(keysForTopics(['constructor'])).toEqual([[]])
  })
})

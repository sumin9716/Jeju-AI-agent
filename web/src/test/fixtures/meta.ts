/** 부팅 메타와 세션의 기본 표본. 스트림 계약 픽스처의 `hello`와 같은 값이라 잠금이 걸리지 않는다. */
import type { Schemas } from '../../lib/schema.ts'

export const META = {
  profile: 'sim-live',
  env: 'sim',
  trading_mode: 'live',
  build_id: 'test',
  contract_version: '1.1.0',
} satisfies Schemas['MetaOut']

export const SESSION = {
  username: 'operator',
  profile: 'sim-live',
  csrf_token: 'csrf-test',
  created_at: '2026-12-22T23:00:00Z',
  // 세션 만료는 벽시계로 잰다. 기본 표본이 만료 배너를 띄우지 않게 아주 멀리 둔다.
  expires_at: '2099-12-31T00:00:00Z',
} satisfies Schemas['SessionOut']

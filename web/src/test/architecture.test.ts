/** 구조 검사. 층의 방향과 "이 일은 이 파일에서만"이라는 약속을 소스 글자로 확인한다. */
import { expect, it } from 'vitest'

const loaded = import.meta.glob<string>('../**/*.{ts,tsx,css,json}', { query: '?raw', import: 'default', eager: true })
const [indexHtml = ''] = Object.values(
  import.meta.glob<string>('../../index.html', { query: '?raw', import: 'default', eager: true }),
)
const [packageJson = ''] = Object.values(
  import.meta.glob<string>('../../package.json', { query: '?raw', import: 'default', eager: true }),
)

/** `..`을 풀어 `web/src` 기준 경로로 만든다. */
function resolve(from: string, relative: string): string {
  const out = from.split('/').slice(0, -1)
  for (const part of relative.split('/')) {
    if (part === '..') out.pop()
    else if (part !== '.') out.push(part)
  }
  return out.join('/')
}

const files = new Map(Object.entries(loaded).map(([key, text]) => [resolve('test/architecture.test.ts', key), text]))
const isTest = (path: string) => path.startsWith('test/') || /\.test\.tsx?$/.test(path)
const isCode = (path: string) => /\.tsx?$/.test(path) && path !== 'api/schema.d.ts'
const production = [...files].filter(([path]) => isCode(path) && !isTest(path))

/** 주석의 낱말이 검사에 걸리거나 검사를 피하는 데 쓰이지 않게 뺀다. 글자열 안의 `//`(주소)는 남긴다. */
function withoutComments(text: string): string {
  return text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|\s)\/\/.*$/gm, '$1')
}

interface Import {
  from: string
  to: string
  dynamic: boolean
  typeOnly: boolean
}

function importsOf(path: string, source: string): Import[] {
  const text = withoutComments(source)
  const found: Import[] = []
  const statics = /(?:^|\n)\s*(import|export)\s+(type\s+)?([^'";]*?\sfrom\s+)?['"]([^'"]+)['"]/g
  for (const [, , type, , target = ''] of text.matchAll(statics)) {
    if (target.startsWith('.')) found.push({ from: path, to: resolve(path, target), dynamic: false, typeOnly: !!type })
  }
  for (const [, target = ''] of text.matchAll(/\bimport\(\s*['"]([^'"]+)['"]\s*\)/g)) {
    if (target.startsWith('.')) found.push({ from: path, to: resolve(path, target), dynamic: true, typeOnly: false })
  }
  return found
}

const imports = production.flatMap(([path, text]) => importsOf(path, text))

type Layer = 'L0' | 'L1' | 'L2' | 'L3' | 'L4' | 'L5'

function layerOf(path: string): Layer | null {
  if (path === 'lib/query.ts') return 'L1'
  if (path === 'config.ts' || path.startsWith('lib/')) return 'L0'
  if (path.startsWith('api/')) return 'L1'
  if (path.startsWith('components/ui/') || path.startsWith('charts/') || path === 'index.css') return 'L2'
  if (path.startsWith('sse/') || path.startsWith('commands/')) return 'L3'
  if (/^(auth|app)\//.test(path) || ['nav.ts', 'router.tsx', 'main.tsx'].includes(path)) return 'L4'
  return path.startsWith('features/') ? 'L5' : null
}

const ALLOWED: Record<Layer, readonly Layer[]> = {
  L0: ['L0'],
  L1: ['L0', 'L1'],
  L2: ['L0', 'L2'],
  L3: ['L0', 'L1', 'L2', 'L3'],
  L4: ['L0', 'L1', 'L2', 'L3', 'L4'],
  L5: ['L0', 'L1', 'L2', 'L3'],
}

const featureOf = (path: string) => /^features\/([^/]+)\//.exec(path)?.[1] ?? null
const isFeatureEntry = (path: string) => /^features\/[^/]+\/index\.tsx$/.test(path)
const mayLoadFeatures = (path: string) => path === 'router.tsx' || path === 'app/AppShell.tsx'

function directionProblem({ from, to, dynamic, typeOnly }: Import): string | null {
  const source = layerOf(from)
  const target = layerOf(to)
  if (source === null) return `${from}: 층이 정해지지 않은 파일`
  if (target === null) return `${from} → ${to}: 층이 정해지지 않은 대상`
  if (to === 'api/schema.d.ts') return typeOnly ? null : `${from}: 생성된 타입은 import type으로만`
  if (source === 'L4' && target === 'L5') {
    return mayLoadFeatures(from) && isFeatureEntry(to) && dynamic ? null : `${from} → ${to}`
  }
  if (source === 'L5' && featureOf(from) === featureOf(to)) return null
  if (from.startsWith('sse/') && target === 'L2') return `${from} → ${to}`
  return ALLOWED[source].includes(target) ? null : `${from} → ${to}`
}

/** 허락된 파일 밖에서 `pattern`이 나오는 자리. */
function offenders(pattern: RegExp, allowed: readonly string[], within = production): string[] {
  return within.filter(([path, text]) => !allowed.includes(path) && pattern.test(withoutComments(text))).map(([p]) => p)
}

it('sources_are_really_loaded', () => {
  // 읽지 못한 소스를 검사하면 언제나 통과한다. 글자가 들어 있는지부터 본다.
  for (const path of ['api/client.ts', 'router.tsx', 'main.tsx', 'api/schema.d.ts', 'api/fixtures/sse_contract.json']) {
    expect(files.get(path)?.length ?? 0, path).toBeGreaterThan(100)
  }
  for (const [path, text] of files) if (path.endsWith('.css')) expect(text.length, path).toBeGreaterThan(100)
  // 방향 검사는 찾아낸 import만 본다. 놓친 것이 없는지 상대 경로가 적힌 수와 맞춰 본다.
  for (const [path, text] of production) {
    const written = withoutComments(text).match(/\b(?:from|import)\s*\(?\s*['"]\.\.?\//g) ?? []
    expect(imports.filter((i) => i.from === path).length, path).toBe(written.length)
  }
  expect(imports).toEqual(
    expect.arrayContaining([
      { from: 'main.tsx', to: 'router.tsx', dynamic: false, typeOnly: false },
      { from: 'router.tsx', to: 'features/risk/index.tsx', dynamic: true, typeOnly: false },
      { from: 'lib/schema.ts', to: 'api/schema.d.ts', dynamic: false, typeOnly: true },
    ]),
  )
  expect(indexHtml).toContain('<div id="root">')
  expect(withoutComments("const a = 'http://x' // 끝\n/* 가 */ b")).toBe("const a = 'http://x' \n b")
})

it('arch_A1', () => {
  expect(offenders(/(?<![\w$])fetch\s*\(/, ['api/client.ts'])).toEqual([])
  expect(files.get('api/client.ts')).toMatch(/fetch\(/)
})

it('arch_A2', () => {
  expect(imports.map(directionProblem).filter((p) => p !== null)).toEqual([])
  // 검사 자체가 어긋난 방향을 알아보는지 확인한다.
  const bad: [string, string][] = [
    ['lib/format.ts', 'api/errors.ts'],
    ['api/client.ts', 'auth/session.ts'],
    ['components/ui/Card.tsx', 'api/keys.ts'],
    ['charts/cssVar.ts', 'sse/index.ts'],
    ['sse/dispatch.ts', 'components/ui/index.ts'],
    ['commands/index.ts', 'app/Toaster.tsx'],
    ['features/risk/index.tsx', 'app/ModeBanner.tsx'],
    ['features/risk/index.tsx', 'auth/session.ts'],
    ['auth/LoginPage.tsx', 'features/risk/index.tsx'],
  ]
  for (const [from, to] of bad) {
    expect(directionProblem({ from, to, dynamic: false, typeOnly: false }), `${from} → ${to}`).not.toBeNull()
  }
})

it('arch_A3', () => {
  expect(offenders(/new\s+EventSource\b/, ['sse/controller.ts'])).toEqual([])
})

it('arch_A4', () => {
  expect(offenders(/\bDate\.now\s*\(|\bnew\s+Date\s*\(/, ['lib/clock.ts', 'lib/time.ts'])).toEqual([])
})

it('arch_A5', () => {
  const all = [...files].filter(([path]) => isCode(path)).flatMap(([path, text]) => importsOf(path, text))
  const crossing = all.filter((i) => {
    const [a, b] = [featureOf(i.from), featureOf(i.to)]
    return a !== null && b !== null && a !== b
  })
  expect(crossing.map((i) => `${i.from} → ${i.to}`)).toEqual([])

  const entries = all.filter((i) => isFeatureEntry(i.to))
  const outside = entries.filter((i) => {
    const ownTest = isTest(i.from) && featureOf(i.from) === featureOf(i.to)
    return !ownTest && !(mayLoadFeatures(i.from) && i.dynamic)
  })
  expect(outside.map((i) => `${i.from} → ${i.to}`)).toEqual([])
  // 아홉 화면이 모두 라우터에서 지연 로드된다.
  expect(new Set(entries.filter((i) => i.from === 'router.tsx').map((i) => i.to)).size).toBe(9)
})

const everywhere = [...files].filter(([path]) => path !== 'test/architecture.test.ts')

it('arch_A6', () => {
  const unsafe =
    /dangerouslySetInnerHTML|\binnerHTML\b|\binsertAdjacentHTML\b|\bdocument\.write\b|\beval\s*\(|\bnew\s+Function\s*\(/
  expect(offenders(unsafe, [], everywhere.filter(([path]) => isCode(path)))).toEqual([])
})

it('arch_A7', () => {
  // 키움의 전문 이름은 파이썬의 spec.py와 파서에만 있다. 주석·픽스처·생성물도 예외가 아니다.
  const wire = [/\bk[at]\d{5}\b/, /\bau1000\d\b/]
  const found = [...files].filter(([, text]) => wire.some((re) => re.test(text))).map(([path]) => path)
  expect(found).toEqual([])
})

it('arch_A8', () => {
  const hex = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b/i
  const styles = [...files].filter(([path]) => path.endsWith('.css'))
  expect(offenders(hex, ['charts/cssVar.ts', 'index.css'], [...production, ...styles])).toEqual([])
  expect(offenders(hex, [], [['features/x/x.css', '.a { color: #f00 }']])).toEqual(['features/x/x.css'])
  expect(hex.test("color: '#ff0000'")).toBe(true)
  // 앵커 주소는 색이 아니다.
  expect(hex.test("href='#main'")).toBe(false)
})

it('arch_A9', () => {
  expect(offenders(/\blocalStorage\b|\bsessionStorage\b|\bdocument\.cookie\b/, [])).toEqual([])
})

it('arch_A10', () => {
  // 이름만 본다. 괄호까지 보면 형식 인자를 적은 `setQueryData<T>(…)`를 놓친다.
  expect(offenders(/\bsetQuer(?:y|ies)Data\b/, ['auth/session.ts'])).toEqual([])
  expect(offenders(/\bonMutate\b/, [])).toEqual([])
})

it('arch_A11', () => {
  expect(indexHtml).not.toMatch(/<style/i)
  expect(indexHtml).not.toMatch(/\sstyle\s*=/i)
  // 스크립트는 전부 파일이어야 한다(CSP가 인라인을 막는다).
  for (const [tag, body = ''] of indexHtml.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) {
    expect(tag).toMatch(/\ssrc=/)
    expect(body.trim()).toBe('')
  }
  const code = everywhere.filter(([path]) => isCode(path))
  expect(offenders(/createElement\(\s*['"`]style['"`]/, [], code)).toEqual([])
  expect(offenders(/attributionLogo\s*:\s*true/, [], code)).toEqual([])
})

// 고정 폭(`width=1280`)이면 휴대폰은 데스크톱 배치를 축소해 보인다. 좁은 화면용 배치가 있어도 쓰이지 않는다.
it('phones_get_the_narrow_layout', () => {
  expect(indexHtml).toMatch(/<meta name="viewport" content="width=device-width/)
})

it('arch_A12', () => {
  const manifest = JSON.parse(packageJson) as Record<'dependencies' | 'devDependencies', Record<string, string>>
  expect(Object.keys(manifest.dependencies).sort()).toEqual([
    '@tanstack/react-query',
    'lightweight-charts',
    'openapi-fetch',
    'react',
    'react-dom',
    'react-router',
    'recharts',
  ])
  expect(Object.keys(manifest.devDependencies).sort()).toEqual([
    '@tailwindcss/vite',
    '@testing-library/dom',
    '@testing-library/jest-dom',
    '@testing-library/react',
    '@testing-library/user-event',
    '@types/node',
    '@types/react',
    '@types/react-dom',
    '@vitejs/plugin-react',
    'jsdom',
    'oxlint',
    'tailwindcss',
    'typescript',
    'vite',
    'vitest',
  ])
})

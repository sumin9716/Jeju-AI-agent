# L7 — Frontend toolchain for the ops dashboard (verified 2026-12-22)

Everything below was executed in this session inside
`docs/research/l7_frontend/` (Node v22.24.0, npm 10.9.9, Linux x64).
The probe app is `docs/research/l7_frontend/probe/`.
Final state of the probe: `npm ci` → `npm run gen:api` → `npm run lint` → `npm run build` → `npm test` all exit 0
(7 test files, 28 tests), and the built app was served by a fake FastAPI backend and driven by headless Chromium
with zero console errors/warnings. Anything not executed is marked **UNTESTED**.

## 0. Headline findings (things that differ from older habits)

| # | Finding | Evidence |
|---|---------|----------|
| 1 | **npm `latest` is Vite 8.4.5, not 7** (bundler is Rolldown 1.5, CSS via lightningcss). `build.rollupOptions` and `output.manualChunks` still work but are deprecated: use `build.rolldownOptions.output.codeSplitting.groups`. | `npm view vite dist-tags`; built with the config in §2 |
| 2 | **TypeScript `latest` is 7.1.2 — the native (Go) compiler.** `tsc -b` on the whole probe takes ~0.9 s. It ships **no JS compiler API** (`require('typescript')` resolves to `lib/version.cjs` only). | `node_modules/typescript/package.json` exports; §3 |
| 3 | Consequence of #2: **`openapi-typescript@7.13.0` cannot be installed or run next to `typescript@7`** (peer `typescript@^5.x`; `npm install` → `ERESOLVE`; with `--legacy-peer-deps` it crashes: `TypeError: Cannot read properties of undefined (reading 'createKeywordTypeNode')`). npm `overrides` cannot nest a peer either. Working fix: an isolated tool package pinned to `typescript@5.9.3` (§4). | executed all three failure modes |
| 4 | **`strict` is ON by default in TS 7** (the create-vite template no longer writes `"strict": true`). `erasableSyntaxOnly` (no `enum`, no constructor parameter properties) and `verbatimModuleSyntax` (`import type` required) are in the template. `lib: ["DOM"]` already includes the iterable DOM APIs (no `DOM.Iterable`). `noUncheckedIndexedAccess` is NOT on by default. | `ts-probe/neg.ts` → TS7006, TS1294, TS1484, TS18047 |
| 5 | **`react-router` `latest` is 8.5.5**; v7 lives on the `version-7` dist-tag (7.18.8). The probe is pinned to **7.18.8** as planned. The identical source also type-checks, passes all tests and builds on 8.5.5 (checked in a copy), so a later bump is cheap. There is no need for `react-router-dom`: import everything from `react-router` (`RouterProvider` from `react-router/dom`). | `probe-rr8/` run |
| 6 | **create-vite 9.4.2 `react-ts` template uses oxlint, not ESLint** (`"lint": "oxlint"`, `.oxlintrc.json`). No `eslint.config.js` is generated. | scaffold in `probe-scaffold/` |
| 7 | **Tailwind 4.3.5 needs no `tailwind.config.js` and no PostCSS config**: `@tailwindcss/vite` plugin + `@import "tailwindcss"` + `@theme { --color-*: … }` in CSS. | §6, built CSS inspected |
| 8 | **lightweight-charts 5.4**: `chart.addCandlestickSeries()` / `series.setMarkers()` do not exist any more. Use `chart.addSeries(CandlestickSeries, opts, paneIndex)` and `createSeriesMarkers(series, markers)`. Volume goes in its own **pane** (`paneIndex` 1). | §8, headless Chromium probe |
| 9 | **recharts 3.11**: charts take a `responsive` prop; `<ResponsiveContainer>` is no longer needed (and renders nothing in jsdom, while `responsive` charts do render). | §9 |
| 10 | **vitest 5.1.2 auto-selects the `minimal` reporter when it detects an AI-agent environment** (std-env `isAgent`): `console.log` output of *passing* tests is hidden. Use `--silent=false` to see it. Watch mode is also disabled there. | vitest `defaults` chunk + run |
| 11 | **jsdom 31.3**: no `EventSource`, no `ResizeObserver`, no `IntersectionObserver`, `canvas.getContext()` returns `null` (prints "Not implemented"). `fetch`/`Request`/`Response`/`WebSocket`/`matchMedia` exist. `window.location.origin` is `http://localhost:3000`. | `src/probe/jsdom-env.test.tsx` |
| 12 | Node floor: jsdom 31.3 needs `^22.22.2 || ^24.15.0 || >=26`; vitest 5 `^22.12 || ^24 || >=26`; Vite 8 `^20.19 || >=22.12`. Use **Node 22 (≥22.22.2) or 24** in Docker/CI. | `npm view … engines` |

## 1. Exact working versions (`npm ls --depth=0` after `npm ci`)

```
├── @tailwindcss/vite@4.3.5
├── @tanstack/react-query@5.108.9
├── @testing-library/dom@10.4.2
├── @testing-library/jest-dom@8.0.0
├── @testing-library/react@16.3.3
├── @testing-library/user-event@14.6.15
├── @types/node@26.6.12
├── @types/react-dom@19.3.0
├── @types/react@19.3.4
├── @vitejs/plugin-react@6.3.1
├── jsdom@31.3.0
├── lightweight-charts@5.4.0
├── openapi-fetch@0.17.0
├── oxlint@1.99.0
├── react-dom@19.3.1
├── react-router@7.18.8
├── react@19.3.1
├── recharts@3.11.3
├── tailwindcss@4.3.5
├── typescript@7.1.2
├── vite@8.4.5
└── vitest@5.1.2
```

Tooling outside the app package: `create-vite@9.4.2` (scaffold), `openapi-typescript@7.13.0` + `typescript@5.9.3`
(isolated in `tools/openapi-gen/`), Playwright 1.63.0 (pre-installed globally at `/opt/node-tools`, browsers in
`/opt/pw-browsers`; NOT in package.json).

Other registry facts seen today: `@vitejs/plugin-react@6.3.1` peers `vite ^8`; `@tailwindcss/vite@4.3.5` peers
`vite ^5.2 || ^6 || ^7 || ^8`; `@testing-library/jest-dom@8.0.0` peers `vitest >=5 <6`; `openapi-fetch@0.17.0`
(only dep: `openapi-typescript-helpers`); `openapi-typescript` has no v8 (`latest` 7.13.0).

## 2. Project files (verbatim from the probe)

### `package.json`
```json
{
  "name": "probe",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "typecheck": "tsc -b",
    "lint": "oxlint",
    "preview": "vite preview",
    "test": "vitest run",
    "test:watch": "vitest",
    "gen:api": "npm --prefix tools/openapi-gen ci --no-audit --no-fund && tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts",
    "gen:api:check": "tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts --check"
  },
  "dependencies": {
    "@tanstack/react-query": "^5.108.9",
    "lightweight-charts": "^5.4.0",
    "openapi-fetch": "^0.17.0",
    "react": "^19.3.1",
    "react-dom": "^19.3.1",
    "react-router": "^7.18.8",
    "recharts": "^3.11.3"
  },
  "devDependencies": {
    "@tailwindcss/vite": "^4.3.5",
    "@testing-library/dom": "^10.4.2",
    "@testing-library/jest-dom": "^8.0.0",
    "@testing-library/react": "^16.3.3",
    "@testing-library/user-event": "^14.6.15",
    "@types/node": "^26.6.12",
    "@types/react": "^19.3.4",
    "@types/react-dom": "^19.3.0",
    "@vitejs/plugin-react": "^6.3.1",
    "jsdom": "^31.3.0",
    "oxlint": "^1.98.0",
    "tailwindcss": "^4.3.5",
    "typescript": "~7.1.2",
    "vite": "^8.4.5",
    "vitest": "^5.1.2"
  },
  "engines": {
    "node": ">=22.22.2"
  }
}
```

### `tsconfig.json`
```json
{
  "files": [],
  "references": [
    { "path": "./tsconfig.app.json" },
    { "path": "./tsconfig.node.json" }
  ]
}
```

### `tsconfig.app.json` (unchanged from the create-vite 9.4.2 template)
```jsonc
{
  "compilerOptions": {
    "tsBuildInfoFile": "./node_modules/.tmp/tsconfig.app.tsbuildinfo",
    "target": "es2023",
    "lib": ["ES2023", "DOM"],
    "module": "esnext",
    "types": ["vite/client"],
    "allowArbitraryExtensions": true,
    "skipLibCheck": true,

    /* Bundler mode */
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "verbatimModuleSyntax": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",

    /* Linting */
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "erasableSyntaxOnly": true,
    "noFallthroughCasesInSwitch": true
  },
  "include": ["src"]
}
```

### `tsconfig.node.json` (unchanged from the template)
```jsonc
{
  "compilerOptions": {
    "tsBuildInfoFile": "./node_modules/.tmp/tsconfig.node.tsbuildinfo",
    "target": "es2023",
    "lib": ["ES2023"],
    "types": ["node"],
    "skipLibCheck": true,

    /* Bundler mode */
    "module": "nodenext",
    "allowImportingTsExtensions": true,
    "verbatimModuleSyntax": true,
    "moduleDetection": "force",
    "noEmit": true,

    /* Linting */
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "erasableSyntaxOnly": true,
    "noFallthroughCasesInSwitch": true
  },
  "include": ["vite.config.ts"]
}
```

Notes on tsconfig under TS 7.1:
- `tsc -b` (build mode, project references) is what `npm run build` runs before `vite build`; `noEmit` + `tsBuildInfoFile` under `node_modules/.tmp/`.
- No `"strict"` key and yet strict errors fire (default-on). No `baseUrl`/`paths` in the template; the probe uses relative imports only (path aliases: **UNTESTED**).
- `"types": ["vite/client"]` is explicit because TS 6+/7 no longer auto-includes every `@types/*`. Test files live under `src/` and get vitest + jest-dom types purely through imports (`import { … } from 'vitest'`, and `import '@testing-library/jest-dom/vitest'` in the setup file), so no extra `types` entry was needed.
- `vite.config.ts` is checked by `tsconfig.node.json` (`types: ["node"]`), which is why `process.env` is allowed there but not in `src/`.

### `vite.config.ts`
```ts
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// `defineConfig` from 'vitest/config' is Vite's defineConfig plus the typed `test` field.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Dev only: forward API + SSE to the FastAPI backend so the browser stays same-origin.
    proxy: { '/api': { target: process.env.VITE_DEV_API ?? 'http://127.0.0.1:8000', changeOrigin: true } },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    // Vite 8 bundles with Rolldown: `rolldownOptions` + `output.codeSplitting` replace
    // `rollupOptions` + `output.manualChunks` (both still accepted but deprecated).
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'charts', test: /node_modules[\\/](lightweight-charts|fancy-canvas)[\\/]/, priority: 30 },
            {
              name: 'recharts',
              test: /node_modules[\\/](recharts|victory-vendor|d3-[^\\/]+|@reduxjs|redux[^\\/]*|react-redux|immer|reselect|es-toolkit|decimal\.js-light|internmap|eventemitter3)[\\/]/,
              priority: 20,
            },
            { name: 'vendor', test: /node_modules[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
    restoreMocks: true,
    unstubGlobals: true,
  },
})
```

- `defineConfig` is imported from **`vitest/config`** so the `test` block is typed (no triple-slash reference needed).
- The `codeSplitting.groups` block was verified: output chunks `charts-*.js` 166 kB (54 kB gzip), `recharts-*.js` 416 kB (118 kB gzip), `vendor-*.js` 339 kB (107 kB gzip), app `index-*.js` 17 kB, lazy `ChartPage-*.js` 0.7 kB. Without it everything statically imported lands in one 940 kB chunk and Vite prints the ">500 kB" warning.
- With `build.sourcemap: true` the build prints one harmless warning `[plugin @tailwindcss/vite:generate:build] [SOURCEMAP_BROKEN]` (exit code still 0). It disappears with `--sourcemap false`. Decide per environment; do not treat it as a failure.
- Dev proxy verified (`run_dev_proxy_check.sh`): `GET /api/health` and the **SSE stream `/api/events` pass through the Vite proxy unbuffered**.

### `index.html`
```html
<!doctype html>
<html lang="ko" class="dark">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="color-scheme" content="dark" />
    <title>키움 자동투자 운영 (probe)</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

### `.oxlintrc.json` (template default)
```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```
oxlint flagged two real things during the probe, both fixed: `react(set-state-in-effect)` (calling `setState` synchronously in an effect body) and `react(only-export-components)` (a component defined in the routes file).

### `src/vite-env.d.ts`
```ts
// Typed env vars (only VITE_-prefixed vars are exposed to client code).
interface ImportMetaEnv {
  readonly VITE_API_BASE?: string
}
interface ImportMeta {
  readonly env: ImportMetaEnv
}
```

## 3. TypeScript 7 specifics (executed: `ts-probe/neg.ts`)

```
../ts-probe/neg.ts(2,29): error TS7006: Parameter 'x' implicitly has an 'any' type.
../ts-probe/neg.ts(3,13): error TS1294: This syntax is not allowed when 'erasableSyntaxOnly' is enabled.
../ts-probe/neg.ts(4,30): error TS1294: This syntax is not allowed when 'erasableSyntaxOnly' is enabled.
../ts-probe/neg.ts(4,47): error TS6138: Property 'a' is declared but its value is never read.
../ts-probe/neg.ts(6,10): error TS1484: 'Middleware' is a type and must be imported using a type-only import when 'verbatimModuleSyntax' is enabled.
../ts-probe/neg.ts(8,53): error TS18047: 's' is possibly 'null'.
```
- Line 2 → strict is default-on. Line 3/4 → `enum` and `constructor(private x)` are rejected by `erasableSyntaxOnly` (write string-literal unions and explicit fields; see `ApiError` in §4). Line 6 → types must use `import type` / `import { type X }`.
- `arr[0]` typed as `number` compiled cleanly → `noUncheckedIndexedAccess` is off unless you add it. (The probe's tests use `calls[0]?.…` anyway.)
- `for (const [k, v] of new Headers())` and `Array.prototype.at` compile with `lib: ["ES2023", "DOM"]`.
- `tsc --showConfig -p tsconfig.app.json` works; it lists `isolatedModules: true` and `preserveConstEnums: true` even though the file does not set them (implied by the other options).

## 4. OpenAPI → TypeScript types (`openapi-typescript` 7.13.0) and `openapi-fetch` 0.17.0

**Layout that works with `typescript@7` in the app:**

`tools/openapi-gen/package.json`
```json
{
  "name": "openapi-gen",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "description": "Isolated generator: openapi-typescript needs the TypeScript 5 JS compiler API, which typescript@7 no longer ships.",
  "dependencies": {
    "openapi-typescript": "7.13.0",
    "typescript": "5.9.3"
  }
}
```
(commit its `package-lock.json` too). Scripts in the app `package.json`:

```
npm run gen:api         # npm --prefix tools/openapi-gen ci && …/openapi-typescript openapi.json -o src/api/schema.d.ts
npm run gen:api:check   # same with --check: exit 0 when up to date, exit 1 + "Generated types are not up-to-date!" on drift
```
Both verified, including the drift case (appended a line to `schema.d.ts` → exit 1).

Equivalent one-liner without the tools folder (also executed, byte-identical output, ~2 s cold):
```
npx -y -p openapi-typescript@7.13.0 -p typescript@5.9.3 openapi-typescript openapi.json -o src/api/schema.d.ts
```

Input used: the OpenAPI **3.1.0** document dumped from a FastAPI 0.168.4 app (`backend/fake_backend.py dump`), i.e. the same
shape the real backend will produce. What the generator emits for FastAPI output:
- `export interface paths { "/api/candles/{symbol}": { get: operations["getCandles"]; … } }`, `components["schemas"]["Order"]`, `operations[...]`.
- `StrEnum` → string-literal union (`OrderStatus: "PENDING" | "FILLED" | "CANCELLED" | "REJECTED"`), which is exactly what `erasableSyntaxOnly` wants (do NOT pass `--enum`).
- Pydantic `x: int | None = None` → `price?: number | null` (optional AND nullable): handle both `undefined` and `null` in the UI (`o.price != null`).
- `int`/`float` → `number`; path param `order_id: int` → `path: { order_id: number }`; `Query(pattern=…)` string stays `string` (no literal union) unless the backend declares a `Literal[...]`/enum.
- The FastAPI-native SSE route (`response_class=EventSourceResponse`) appears as `"text/event-stream": unknown` (its 3.2-style `itemSchema` is ignored by the generator). **SSE payload types must be written by hand** (or exposed through a dummy JSON schema) — the generator will not give them to you.
- Set an explicit `operation_id=` on every FastAPI route: it becomes the key in `operations[...]`.

### Typed client (`src/api/client.ts`, verbatim)
```ts
import createClient, { type Middleware } from 'openapi-fetch'
import type { components, paths } from './schema'

export type Schemas = components['schemas']

export class ApiError extends Error {
  readonly status: number
  readonly body: unknown
  constructor(status: number, body: unknown) {
    super(`API ${status}: ${typeof body === 'string' ? body : JSON.stringify(body)}`)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

let authToken: string | null = null
export function setAuthToken(token: string | null): void {
  authToken = token
}

const authMiddleware: Middleware = {
  onRequest({ request }) {
    if (authToken) request.headers.set('Authorization', `Bearer ${authToken}`)
    return request
  },
}

export function makeClient(baseUrl: string = import.meta.env.VITE_API_BASE ?? window.location.origin) {
  const client = createClient<paths>({
    baseUrl,
    // Late-bind fetch: createClient() captures globalThis.fetch at creation time,
    // which would defeat vi.stubGlobal('fetch', ...) and MSW-style patching.
    fetch: (request) => globalThis.fetch(request),
  })
  client.use(authMiddleware)
  return client
}

export const api = makeClient()

/** Unwrap openapi-fetch's { data, error, response } into "data or throw" for TanStack Query. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiError(result.response.status, result.error)
  }
  return result.data as T
}
```

Verified behaviours of `openapi-fetch` 0.17.0 (`src/api/client.test.ts`, 7 tests):
- Call shape: `api.GET('/api/candles/{symbol}', { params: { path: { symbol }, query: { interval, limit } }, signal })`, `api.POST('/api/control/kill-switch', { body })`. Result is always `{ data, error, response }`.
- **HTTP 4xx/5xx do NOT throw**: `data` is `undefined`, `error` is the parsed JSON body, `response.status` is set. **Network failures DO throw** (the `fetch` rejection propagates). TanStack Query needs a throw, hence `unwrap()`.
- `undefined` query params are omitted (`?limit=100`), JSON body gets `Content-Type: application/json`, middleware `onRequest` can set `Authorization`.
- **PITFALL (tested): `createClient()` captures `globalThis.fetch` at creation time.** A client created at module import keeps the old fetch after `vi.stubGlobal('fetch', …)`. Fix used: `fetch: (request) => globalThis.fetch(request)`.
- **PITFALL (tested): a relative `baseUrl` (`''`) rejects under Node/vitest** because `new Request('/api/…')` needs an absolute URL there. Fix used: default `baseUrl` = `import.meta.env.VITE_API_BASE ?? window.location.origin` (absolute in the browser and `http://localhost:3000` in jsdom).
- openapi-fetch passes a single `Request` object to `fetch` (not `(url, init)`): test stubs must read `input instanceof Request` (see `stubApi` in §10).

### TanStack Query 5.108.9 wiring (`src/api/queries.ts`, verbatim)
```ts
import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, unwrap, type Schemas } from './client'

export const portfolioQuery = queryOptions({
  queryKey: ['portfolio'],
  queryFn: async ({ signal }) => unwrap(await api.GET('/api/portfolio', { signal })),
  refetchInterval: 5_000,
})

export const equityQuery = queryOptions({
  queryKey: ['equity'],
  queryFn: async ({ signal }) => unwrap(await api.GET('/api/equity', { signal })),
})

export const candlesQuery = (symbol: string, interval: '1m' | '5m' | '1d' = '1d', limit = 120) =>
  queryOptions({
    queryKey: ['candles', symbol, interval, limit],
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET('/api/candles/{symbol}', {
          params: { path: { symbol }, query: { interval, limit } },
          signal,
        }),
      ),
    staleTime: 30_000,
  })

export const ordersQuery = (status?: Schemas['OrderStatus']) =>
  queryOptions({
    queryKey: ['orders', status ?? 'ALL'],
    queryFn: async ({ signal }) =>
      unwrap(await api.GET('/api/orders', { params: { query: { status, limit: 100 } }, signal })),
  })

export function useCancelOrder() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (orderId: number) =>
      unwrap(await api.POST('/api/orders/{order_id}/cancel', { params: { path: { order_id: orderId } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['orders'] }),
  })
}

export function useKillSwitch() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: Schemas['KillSwitchIn']) =>
      unwrap(await api.POST('/api/control/kill-switch', { body })),
    onSuccess: () => qc.invalidateQueries(),
  })
}
```
- `queryOptions({...})` objects are passed straight to `useQuery(portfolioQuery)`; data is fully typed from the OpenAPI schema with no manual generics.
- `signal` from the query function context is forwarded to openapi-fetch (request cancellation on unmount/key change).
- `useQuery({ ...candlesQuery(symbol), placeholderData: keepPreviousData })` + `isPlaceholderData` → hold the previous chart at reduced opacity instead of a skeleton flash (used in `src/pages/ChartPage.tsx`).
- `openapi-react-query@0.5.4` exists on npm but was **not installed or tested**; the hand-written wrappers above are ~50 lines and verified.

## 5. EventSource hook (`src/hooks/useEventSource.ts`, verbatim)
```ts
import { useEffect, useRef, useState } from 'react'

export type SseStatus = 'connecting' | 'open' | 'closed'

export interface UseEventSourceOptions {
  /** Named SSE events to subscribe to (server `event:` field). 'message' = unnamed events. */
  events: readonly string[]
  onEvent: (event: string, data: unknown, raw: MessageEvent<string>) => void
  /** Set false to disconnect (e.g. logged out). */
  enabled?: boolean
  withCredentials?: boolean
}

/**
 * Subscribes to a Server-Sent-Events endpoint with the browser's native EventSource.
 * - The browser reconnects by itself (honours the server's `retry:` and re-sends Last-Event-ID).
 * - `onEvent` is kept in a ref, so passing a new closure every render does NOT reconnect.
 * - `events` is compared by value (joined), so an inline array literal does NOT reconnect.
 * - Cleanup closes the socket, which makes React 19 StrictMode's double-mount harmless.
 * - Native EventSource cannot send custom headers (no Authorization): use a cookie or a query token.
 */
export function useEventSource(url: string | null, opts: UseEventSourceOptions): SseStatus {
  const { events, onEvent, enabled = true, withCredentials = false } = opts
  // Status is only ever set from EventSource callbacks / cleanup, never synchronously in the effect body.
  const [live, setLive] = useState<SseStatus>('connecting')
  const handlerRef = useRef(onEvent)
  useEffect(() => {
    handlerRef.current = onEvent
  })
  const eventsKey = events.join('\n')
  const active = Boolean(url) && enabled

  useEffect(() => {
    if (!url || !enabled) return
    const es = new EventSource(url, { withCredentials })
    const names = eventsKey.split('\n').filter(Boolean)
    const listener = (ev: Event) => {
      const msg = ev as MessageEvent<string>
      let data: unknown = msg.data
      try {
        data = JSON.parse(msg.data)
      } catch {
        /* keep the raw string */
      }
      handlerRef.current(msg.type, data, msg)
    }
    es.onopen = () => setLive('open')
    // readyState CONNECTING(0) = browser is auto-reconnecting; CLOSED(2) = it gave up (HTTP error / 204).
    es.onerror = () => setLive(es.readyState === EventSource.CLOSED ? 'closed' : 'connecting')
    for (const n of names) es.addEventListener(n, listener)
    return () => {
      for (const n of names) es.removeEventListener(n, listener)
      es.close()
      setLive('connecting')
    }
  }, [url, enabled, withCredentials, eventsKey])

  return active ? live : 'closed'
}
```
Usage (from `src/pages/Layout.tsx`): 
```tsx
const status = useEventSource('/api/events', {
  events: ['tick', 'order'],
  onEvent: (event, data) => {
    if (event === 'tick') setTick(data as Tick)
    if (event === 'order') void qc.invalidateQueries({ queryKey: ['orders'] })   // push → invalidate, don't hand-patch
  },
})
```
Verified:
- Unit tests with a fake `EventSource` (4 tests): status transitions `connecting → open → connecting (auto-reconnect) → closed`, JSON parsing with raw-string fallback, unsubscribed event names ignored, no reconnect when the handler / inline `events` array changes identity, reconnect on URL change, `enabled: false` closes.
- Real browser (headless Chromium against FastAPI 0.168.4 native SSE): status dot turns "실시간", named `tick` events update the header, under React 19 `StrictMode`, zero console errors.
- Wire format produced by FastAPI's `ServerSentEvent(event="tick", id="1", data=<pydantic model>)` (captured with curl): `event: tick` / `data: {"symbol":"005930","price":73000,"seq":1}` / `id: 1`. `data` is always JSON-encoded by FastAPI, so `JSON.parse(ev.data)` is correct; **named events never reach `onmessage`**, they need `addEventListener(name, …)`.
- oxlint's `react(set-state-in-effect)` rejects `setStatus('connecting')` in the effect body; the version above only sets state from callbacks/cleanup and derives `'closed'` during render.
- **UNTESTED**: `Last-Event-ID` replay after a real network drop, behaviour behind nginx/Caddy buffering, and auth. Native `EventSource` cannot send an `Authorization` header: use a same-origin cookie session or a short-lived token in the query string (design decision for the backend contract).

## 6. Tailwind CSS 4.3.5 dark theme (`src/index.css`, verbatim)
```css
@import "tailwindcss";

/* Class-based dark variant: `dark:` utilities apply under <html class="dark">.
   (Tailwind 4 default is prefers-color-scheme; this line switches it to a class.) */
@custom-variant dark (&:where(.dark, .dark *));

/* Design tokens. Every --color-NAME here becomes bg-NAME, text-NAME, border-NAME, fill-NAME, stroke-NAME utilities
   AND a plain CSS variable on :root that canvas/SVG charts can read with getComputedStyle. */
@theme {
  --font-sans: system-ui, -apple-system, "Segoe UI", "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif;

  --color-plane: #0b0b0b;      /* page background */
  --color-surface: #191919;    /* card / chart surface */
  --color-ink: #efefef;        /* primary text */
  --color-ink-2: #9c9c9c;      /* secondary text, axis ticks */
  --color-grid: #303030;       /* hairline gridlines */
  --color-axis: #474747;       /* baseline / axis */
  --color-hairline: rgb(255 255 255 / 0.1);

  --color-series-1: #338ced;   /* categorical slot 1 (blue) */
  --color-up: #eb6263;         /* KRX convention: up = red */
  --color-down: #338ced;       /* KRX convention: down = blue */

  --color-good: #0aac23;
  --color-warning: #fbb315;
  --color-critical: #dc3c3d;
}

@layer base {
  html {
    color-scheme: dark;
  }
  body {
    @apply bg-plane text-ink font-sans antialiased;
  }
}

@layer components {
  .card {
    @apply min-w-0 rounded-lg border border-hairline bg-surface p-4;
  }
  .num {
    font-variant-numeric: tabular-nums;
  }
}
```
Verified in the built CSS and in the browser:
- `@theme { --color-surface: … }` generated `.bg-surface{background-color:var(--color-surface)}`, `.text-up{color:var(--color-up)}`, `.border-hairline{…}` and put `--color-up:#eb6263` on `:root` (read back with `getComputedStyle(document.documentElement).getPropertyValue('--color-up')`).
- `@custom-variant dark (&:where(.dark, .dark *));` → `.dark\:text-ink:where(.dark,.dark *){…}`; with `<html class="dark">` the body computed to `rgb(11, 11, 11)` / text `rgb(239, 239, 239)`, cards `rgb(25, 25, 25)`.
- `@apply` inside `@layer base` / `@layer components` works with the custom tokens; `size-2`, `min-w-0`, arbitrary variants (`[&_td]:px-2`) and arbitrary values (`h-[220px]`) work.
- Unused default palette colours are tree-shaken (no `--color-red-500` in output; whole CSS is 12.8 kB / 3.5 kB gzip).
- **PITFALL hit while writing this file:** a CSS comment containing `bg-*/text-*` closes the comment at `*/` and breaks the build input. Keep `*/` sequences out of comments.
- The dashboard is dark-only by design (ops console): `class="dark"` + `<meta name="color-scheme" content="dark">` + `html { color-scheme: dark }`. A light theme would be a second set of the same tokens under `:root:not(.dark)` (**UNTESTED**).

Colour decisions (validated with the dataviz palette validator on surface `#191919`, dark mode: all checks pass, CVD ΔE 20.7, normal-vision ΔE 30.7, both ≥ 3:1 contrast):
- **KRX convention: up = red `#eb6263`, down = blue `#338ced`** (the opposite of US charts). Always pair the colour with a sign/arrow (`▲ +86,500`, `▼ −17,500`) so it is never colour-alone.
- Status colours (`good #0aac23`, `warning #fbb315`, `critical #dc3c3d`) are reserved for state (SSE status dot, errors, kill switch) and are not reused as series colours.
- Text uses ink tokens (`#efefef` primary, `#9c9c9c` secondary); grid `#303030`, axis `#474747`, hairline borders `rgb(255 255 255 / 0.1)`.

Layout pitfalls found in the screenshots (fixed in the probe):
- A `display:grid` parent without `grid-cols-1` lets a `whitespace-nowrap` table widen the whole page on mobile (grid items default to `min-width:auto`). Use `grid grid-cols-1 …` (= `minmax(0,1fr)`) and `min-w-0` on cards, plus an `overflow-x-auto` wrapper around tables. Checked: no horizontal overflow at 420 px.
- Numeric table columns: `font-variant-numeric: tabular-nums` (`.num`), right-aligned; big stat-tile numbers keep proportional figures.

## 7. Routing — react-router 7.18.8, data router (`src/router.tsx`, verbatim)
```tsx
import type { RouteObject } from 'react-router'
import { Dashboard } from './pages/Dashboard'
import { Layout } from './pages/Layout'
import { Orders } from './pages/Orders'
import { RouteError } from './pages/RouteError'

/** Exported as plain route objects so tests can feed them to createMemoryRouter. */
export const routes: RouteObject[] = [
  {
    path: '/',
    Component: Layout,
    ErrorBoundary: RouteError,
    // Shown while a lazy route resolves on the very first load (deep link); silences the
    // "No `HydrateFallback` element provided" console warning.
    HydrateFallback: () => <p className="p-4 text-ink-2">불러오는 중…</p>,
    children: [
      { index: true, Component: Dashboard },
      { path: 'orders', Component: Orders },
      // Route-level code splitting: the page module is fetched on first navigation.
      { path: 'chart/:symbol', lazy: async () => ({ Component: (await import('./pages/ChartPage')).default }) },
      { path: '*', element: <p className="text-ink-2">페이지를 찾을 수 없습니다.</p> },
    ],
  },
]
```
`src/main.tsx`:
```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import './index.css'
import { routes } from './router'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 2_000, retry: 1, refetchOnWindowFocus: false } },
})
const router = createBrowserRouter(routes)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
```
Verified (4 router tests + browser run):
- Imports: `createBrowserRouter`, `createMemoryRouter`, `NavLink`, `Outlet`, `useParams`, `useRouteError`, `isRouteErrorResponse`, `type RouteObject` from **`react-router`**; `RouterProvider` from **`react-router/dom`** in the app (tests use the `RouterProvider` exported by `react-router`, which also works).
- Route objects use `Component` / `ErrorBoundary` / `HydrateFallback` / `lazy` keys. `NavLink` sets `aria-current="page"` and gives `className` an `{ isActive }` callback; `end` on the index link.
- `lazy: async () => ({ Component: (await import('./pages/ChartPage')).default })` produced a separate `ChartPage-*.js` chunk that the browser fetched on first navigation.
- **Without `HydrateFallback` on the root route, a deep link to the lazy route logs** `No \`HydrateFallback\` element provided to render during initial hydration`. Adding it removed the warning.
- Deep links (`/chart/000660`) need the server to fall back to `index.html` (done in the fake backend; see §11).
- Exporting `routes` (not the router instance) lets tests do `createMemoryRouter(routes, { initialEntries: ['/orders'] })`.

## 8. lightweight-charts 5.4.0 — candlestick + volume (`src/components/CandleChart.tsx`, verbatim)
```tsx
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  createChart,
  type CandlestickData,
  type HistogramData,
  type IChartApi,
  type ISeriesApi,
} from 'lightweight-charts'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Schemas } from '../api/client'
import { toChartTime } from '../lib/chartTime'
import { cssVar } from '../lib/cssVar'
import { fmtInt } from '../lib/format'

type Candle = Schemas['Candle']

export interface CandleChartProps {
  candles: readonly Candle[]
  interval?: '1m' | '5m' | '1d'
  height?: number
}

export function CandleChart({ candles, interval = '1d', height = 360 }: CandleChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const candleRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const volumeRef = useRef<ISeriesApi<'Histogram'> | null>(null)
  const [hover, setHover] = useState<Candle | null>(null)

  // 1) Create the chart once. chart.remove() in cleanup makes StrictMode's double-mount safe.
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const up = cssVar('--color-up')
    const down = cssVar('--color-down')
    const chart = createChart(el, {
      autoSize: true, // follows the container via ResizeObserver; container needs an explicit height
      layout: {
        background: { type: ColorType.Solid, color: cssVar('--color-surface') },
        textColor: cssVar('--color-ink-2'),
        fontFamily: cssVar('--font-sans'),
        attributionLogo: false,
        panes: { separatorColor: cssVar('--color-axis'), enableResize: false },
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: cssVar('--color-grid') },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: cssVar('--color-axis') },
      timeScale: { borderColor: cssVar('--color-axis'), timeVisible: interval !== '1d', secondsVisible: false },
      // dateFormat drives the crosshair label; the default "dd MMM 'yy" reads badly in Korean.
      localization: { locale: 'ko-KR', dateFormat: 'yyyy-MM-dd', priceFormatter: (p: number) => fmtInt(Math.round(p)) },
    })
    // v5 series API: chart.addSeries(SeriesDefinition, options, paneIndex)
    const candle = chart.addSeries(CandlestickSeries, {
      upColor: up,
      downColor: down,
      borderUpColor: up,
      borderDownColor: down,
      wickUpColor: up,
      wickDownColor: down,
      priceFormat: { type: 'price', precision: 0, minMove: 1 },
    })
    // Volume lives in its own pane (index 1) with its own scale: no dual axis on the price pane.
    const volume = chart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceLineVisible: false }, 1)
    const panes = chart.panes()
    panes[0]?.setStretchFactor(3)
    panes[1]?.setStretchFactor(1)

    chart.subscribeCrosshairMove((param) => {
      const bar = param.seriesData.get(candle) as CandlestickData | undefined
      const vol = param.seriesData.get(volume) as HistogramData | undefined
      if (!param.time || !bar) {
        setHover(null)
        return
      }
      setHover({ time: 0, open: bar.open, high: bar.high, low: bar.low, close: bar.close, volume: vol?.value ?? 0 })
    })

    chartRef.current = chart
    candleRef.current = candle
    volumeRef.current = volume
    return () => {
      chart.remove()
      chartRef.current = null
      candleRef.current = null
      volumeRef.current = null
    }
  }, [interval])

  // 2) Push data whenever it changes (setData replaces everything; use series.update(bar) for live ticks).
  const { bars, vols } = useMemo(() => {
    const up = 'up'
    const b: CandlestickData[] = []
    const v: (HistogramData & { dir: string })[] = []
    for (const c of candles) {
      const time = toChartTime(c.time, interval)
      b.push({ time, open: c.open, high: c.high, low: c.low, close: c.close })
      v.push({ time, value: c.volume, dir: c.close >= c.open ? up : 'down' })
    }
    return { bars: b, vols: v }
  }, [candles, interval])

  useEffect(() => {
    if (!candleRef.current || !volumeRef.current) return
    const up = cssVar('--color-up')
    const down = cssVar('--color-down')
    candleRef.current.setData(bars)
    volumeRef.current.setData(vols.map(({ dir, ...d }) => ({ ...d, color: dir === 'up' ? up : down })))
    chartRef.current?.timeScale().fitContent()
  }, [bars, vols])

  const shown = hover ?? candles.at(-1) ?? null
  return (
    <div>
      {/* Readout sits in normal flow above the canvas: an absolute overlay collides with bars on narrow screens. */}
      <div data-testid="candle-readout" className="num mb-1 flex min-h-4 flex-wrap gap-x-3 text-xs text-ink-2">
        {shown ? (
          <>
            <span>시 <b className="text-ink">{fmtInt(shown.open)}</b></span>
            <span>고 <b className="text-ink">{fmtInt(shown.high)}</b></span>
            <span>저 <b className="text-ink">{fmtInt(shown.low)}</b></span>
            <span>종 <b className="text-ink">{fmtInt(shown.close)}</b></span>
            <span>거래량 <b className="text-ink">{fmtInt(shown.volume)}</b></span>
          </>
        ) : null}
      </div>
      <div ref={containerRef} data-testid="candle-chart" style={{ height }} />
    </div>
  )
}
```
Helpers: `src/lib/chartTime.ts`
```ts
import type { Time, UTCTimestamp } from 'lightweight-charts'

const KST_OFFSET_SEC = 9 * 3600

/**
 * lightweight-charts has no timezone support: it renders every timestamp as UTC.
 * - Daily bars: pass a 'YYYY-MM-DD' business-day string computed in KST.
 * - Intraday bars: shift the epoch by +9h so the UTC rendering reads as KST wall-clock time.
 */
export function toChartTime(unixSec: number, interval: '1m' | '5m' | '1d'): Time {
  if (interval === '1d') {
    return new Date((unixSec + KST_OFFSET_SEC) * 1000).toISOString().slice(0, 10)
  }
  return (unixSec + KST_OFFSET_SEC) as UTCTimestamp
}
```
`src/lib/cssVar.ts`
```ts
/**
 * Design tokens for canvas charts. Canvas cannot take `var(--x)`, so resolve the computed value.
 * The fallbacks mirror @theme in index.css and are what tests see (jsdom + `css: false` has no stylesheet).
 */
const FALLBACK = {
  '--color-plane': '#0b0b0b',
  '--color-surface': '#191919',
  '--color-ink': '#efefef',
  '--color-ink-2': '#9c9c9c',
  '--color-grid': '#303030',
  '--color-axis': '#474747',
  '--color-series-1': '#338ced',
  '--color-up': '#eb6263',
  '--color-down': '#338ced',
  '--font-sans': 'system-ui, sans-serif',
} as const

export type TokenName = keyof typeof FALLBACK

export function cssVar(name: TokenName): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return v || FALLBACK[name]
}
```

Facts verified in headless Chromium (`lwc_browser_probe.cjs`, `lwc_dev_asserts.cjs`) and in the built app:
- Exports present: `createChart`, `CandlestickSeries`, `HistogramSeries`, `LineSeries`, `AreaSeries`, `BarSeries`, `BaselineSeries`, `ColorType`, `CrosshairMode`, `LineStyle`, `createSeriesMarkers`, `createTextWatermark`, `createUpDownMarkers`, `version` (= `"5.4.0"`). ESM-only package (`"type": "module"`), types bundled (`dist/typings.d.ts`).
- v4 methods are gone: `typeof chart.addCandlestickSeries === 'undefined'`, `typeof series.setMarkers === 'undefined'`.
- Signature: `chart.addSeries<T>(definition: SeriesDefinition<T>, options?, paneIndex?: number): ISeriesApi<T>`. `addSeries(HistogramSeries, { priceFormat: { type: 'volume' } }, 1)` creates pane 1 automatically (`chart.panes().length === 2`, `series.getPane().paneIndex() === 1`). Pane heights: `chart.panes()[i].setStretchFactor(n)`.
- Per-bar volume colour: put `color` on each histogram data point.
- Live updates: `series.update(bar)` with the **same** `time` replaces the last bar; a **newer** `time` appends; an **older** `time` throws `Cannot update oldest data…` unless you pass `series.update(bar, true)` (historical update).
- **Data must be ascending and unique by time. The production build does not check** (`setData` with unsorted/duplicate times: no error, silent mis-render), **the development build throws** `Assertion failed: data must be asc ordered by time`. Vite dev resolves the `development` export condition, `vite build` the production one, so a bug can show up in only one of them: sort + de-duplicate in the API/adapter layer.
- Fills on the chart: `createSeriesMarkers(candle, [{ time, position: 'belowBar', color, shape: 'arrowUp', text: '매수 10' }, …])`; average-price line: `candle.createPriceLine({ price, color, lineStyle: LineStyle.Dashed, title: '평단 …' })` (screenshot `shots/lwc-markers.png`).
- Time: `Time = UTCTimestamp | BusinessDay | string`. The library has **no timezone support** (everything renders as UTC). Daily bars → `'YYYY-MM-DD'` computed in KST; intraday → epoch seconds **+ 9 h** (unit-tested in `src/lib/format.test.ts`).
- `localization.dateFormat` defaults to `dd MMM 'yy` (crosshair label showed `09 7월 '26`); set `'yyyy-MM-dd'` and `locale: 'ko-KR'`.
- Canvas cannot use `var(--x)`: resolve tokens with `getComputedStyle` (`cssVar()`); any CSS colour string the browser understands is accepted (the library normalises via `getComputedStyle`). Default grid lines are light — set `grid.*.color` for the dark theme.
- `autoSize: true` follows the container through `ResizeObserver`; the container needs an explicit height (`style={{ height }}`). `layout.attributionLogo: false` hides the TradingView logo (check the licence/NOTICE requirement before shipping: attribution must then appear elsewhere — **needs a decision, not verified here**).
- React lifecycle: create in one effect, `chart.remove()` in its cleanup (StrictMode double-mount safe, verified: no errors and 1 `remove()` in the unit test), push data in a second effect.
- In vitest/jsdom the module must be mocked (canvas is not implemented): see §10.

## 9. recharts 3.11.3 (`src/components/EquityChart.tsx`, verbatim)
```tsx
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis, type TooltipContentProps } from 'recharts'
import type { Schemas } from '../api/client'
import { fmtCompactKRW, fmtKRW } from '../lib/format'

type EquityPoint = Schemas['EquityPoint']

function EquityTooltip({ active, payload, label }: TooltipContentProps) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border border-hairline bg-plane px-3 py-2 text-xs shadow-lg">
      <div className="num text-sm font-semibold text-ink">{fmtKRW(Number(payload[0]?.value ?? 0))}</div>
      <div className="text-ink-2">{String(label)}</div>
    </div>
  )
}

export function EquityChart({ data, height = 220 }: { data: readonly EquityPoint[]; height?: number }) {
  return (
    // recharts 3: `responsive` on the chart replaces the <ResponsiveContainer> wrapper.
    <LineChart
      responsive
      data={data as EquityPoint[]}
      style={{ width: '100%', height }}
      margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
      accessibilityLayer
    >
      <CartesianGrid vertical={false} stroke="var(--color-grid)" />
      <XAxis
        dataKey="date"
        tickFormatter={(d: string) => d.slice(5)}
        tick={{ fill: 'var(--color-ink-2)', fontSize: 11 }}
        axisLine={{ stroke: 'var(--color-axis)' }}
        tickLine={false}
        minTickGap={24}
      />
      <YAxis
        domain={['auto', 'auto']}
        tickFormatter={(v: number) => fmtCompactKRW(v)}
        tick={{ fill: 'var(--color-ink-2)', fontSize: 11 }}
        axisLine={false}
        tickLine={false}
        width={56}
      />
      <Tooltip content={EquityTooltip} cursor={{ stroke: 'var(--color-axis)', strokeWidth: 1 }} />
      {/* A line, not an area: the y-axis is truncated (domain auto), and an area would imply magnitude from 0. */}
      <Line
        type="monotone"
        dataKey="equity"
        name="평가금액"
        stroke="var(--color-series-1)"
        strokeWidth={2}
        dot={false}
        activeDot={{ r: 4, stroke: 'var(--color-surface)', strokeWidth: 2 }}
        isAnimationActive={false}
      />
    </LineChart>
  )
}
```
Verified:
- `<LineChart responsive style={{ width: '100%', height }} …>` measured itself in the browser (`<svg width="518" height="220">`), re-flowed at 420 px, and rendered the tooltip on hover (`10,125,604원 | 2026-12-13`).
- SVG presentation attributes accept CSS variables: `stroke="var(--color-series-1)"` computed to `rgb(51, 140, 237)`.
- Custom tooltip: `<Tooltip content={EquityTooltip} />` where the component takes **`TooltipContentProps` without narrowing the generics**. Writing `TooltipContentProps<number, string>` fails to type-check against `ContentType<ValueType, NameType>` (TS2322, seen and fixed).
- jsdom: a `responsive` chart renders an `<svg>` with curve paths without any `ResizeObserver` polyfill; a fixed `width`/`height` chart renders too; **`<ResponsiveContainer>` renders nothing in jsdom** (0 svg). Prefer the `responsive` prop.
- `isAnimationActive={false}` keeps screenshots/tests deterministic.
- recharts pulls in `@reduxjs/toolkit`, `react-redux`, `immer`, `victory-vendor` (d3): ~416 kB min / 118 kB gzip in its own chunk.
- Chart-form choices: single series → no legend; truncated y-axis → line (not a filled area); one y-axis only; gridlines solid hairlines; text in ink tokens, colour only on the mark.

## 10. Testing — vitest 5.1.2 + @testing-library/react 16.3.3 + jsdom 31.3.0

Config is the `test` block in `vite.config.ts` (§2): `environment: 'jsdom'`, `setupFiles`, `css: false`, `restoreMocks: true`, `unstubGlobals: true`, no `globals`.

`src/test/setup.ts`
```ts
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// With `globals: false` (our config) RTL cannot auto-register its cleanup, so do it here.
afterEach(() => {
  cleanup()
})
```
`src/test/helpers.tsx`
```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router'
import { vi } from 'vitest'

type Handler = (req: Request, url: URL) => unknown
export type Routes = Record<string, Handler>

/** Stub globalThis.fetch with a tiny "METHOD /path" router. Returns the recorded requests. */
export function stubApi(routes: Routes) {
  const calls: { method: string; url: URL; headers: Headers; body: unknown }[] = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const req = input instanceof Request ? input : new Request(input, init)
    const url = new URL(req.url)
    const text = await req.clone().text()
    calls.push({ method: req.method, url, headers: req.headers, body: text ? JSON.parse(text) : undefined })
    const handler = routes[`${req.method} ${url.pathname}`]
    if (!handler) return Response.json({ detail: `no stub for ${req.method} ${url.pathname}` }, { status: 404 })
    const out = await handler(req, url)
    return out instanceof Response ? out : Response.json(out)
  })
  vi.stubGlobal('fetch', fn)
  return { fn, calls }
}

export function makeTestQueryClient(): QueryClient {
  // retry:false -> errors surface immediately; gcTime:Infinity avoids "open handle" timers in tests.
  return new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } })
}

export function renderWithProviders(ui: ReactNode, client: QueryClient = makeTestQueryClient()) {
  return { client, ...render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>) }
}

export function renderRoutes(routes: RouteObject[], initialEntries: string[], client: QueryClient = makeTestQueryClient()) {
  const router = createMemoryRouter(routes, { initialEntries })
  return { router, ...renderWithProviders(<RouterProvider router={router} />, client) }
}

/** Minimal controllable EventSource double (jsdom has no EventSource). */
export class FakeEventSource extends EventTarget {
  static readonly CONNECTING = 0
  static readonly OPEN = 1
  static readonly CLOSED = 2
  static instances: FakeEventSource[] = []
  readonly url: string
  readonly withCredentials: boolean
  readyState = 0
  onopen: ((ev: Event) => void) | null = null
  onerror: ((ev: Event) => void) | null = null
  onmessage: ((ev: MessageEvent) => void) | null = null
  constructor(url: string | URL, init?: EventSourceInit) {
    super()
    this.url = String(url)
    this.withCredentials = init?.withCredentials ?? false
    FakeEventSource.instances.push(this)
  }
  close(): void {
    this.readyState = 2
  }
  // --- test controls ---
  emitOpen(): void {
    this.readyState = 1
    this.onopen?.(new Event('open'))
  }
  emit(event: string, data: unknown, lastEventId = ''): void {
    const payload = typeof data === 'string' ? data : JSON.stringify(data)
    this.dispatchEvent(new MessageEvent(event, { data: payload, lastEventId }))
  }
  emitError(readyState: 0 | 2): void {
    this.readyState = readyState
    this.onerror?.(new Event('error'))
  }
  static install(): typeof FakeEventSource {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    return FakeEventSource
  }
}
```

Patterns verified (files under `probe/src/**/*.test.ts(x)`):
- `@testing-library/jest-dom@8.0.0`: `import '@testing-library/jest-dom/vitest'` gives `toBeInTheDocument`, `toHaveClass`, `toHaveTextContent`, `toHaveAttribute` with types. Needs `@testing-library/dom@10` installed explicitly (peer).
- `userEvent.setup()` + `await user.click(...)` with real timers; `findBy*` / `waitFor` for async query results.
- API stubbing without MSW: `stubApi({ 'GET /api/orders': () => [...] })` replaces `globalThis.fetch`; `unstubGlobals: true` restores it after each test.
- Mutation → `invalidateQueries` → refetch asserted through the recorded call list (`GET`, `POST …/cancel`, `GET`).
- Mocking lightweight-charts while keeping its real exports:
  ```ts
  const lw = vi.hoisted(() => { /* fake chart/series objects */ return { chart, candle, volume, createChart: vi.fn((_el: HTMLElement, _opts?: unknown) => chart) } })
  vi.mock('lightweight-charts', async (importOriginal) => ({ ...(await importOriginal<typeof import('lightweight-charts')>()), createChart: lw.createChart }))
  const { CandlestickSeries, HistogramSeries } = await import('lightweight-charts')
  expect(lw.chart.addSeries).toHaveBeenNthCalledWith(2, HistogramSeries, expect.objectContaining({ priceFormat: { type: 'volume' } }), 1)
  ```
  (`vi.fn(() => chart)` with no parameters types `mock.calls[0]` as `[]` → TS2493; declare the parameters.)
- With `css: false` there is no stylesheet in jsdom, so `getPropertyValue('--color-up')` is `''` → `cssVar()` carries hard-coded fallbacks.
- `renderHook` + `act` for the SSE hook with `FakeEventSource.install()` (`vi.stubGlobal('EventSource', …)`).
- Speed: 28 tests in ~3.1–3.5 s, half of it creating 7 jsdom environments; `--pool=vmThreads` ran the same suite in 1.75 s (worked here; not adopted as default).
- Reporter: under an agent/CI-like env the `minimal` reporter hides passing tests' console output (`--silent=false` to show).

## 11. Build output, serving and the screenshot run

`npm run build` (= `tsc -b && vite build`) output of the final probe:
```
> probe@0.0.0 build
> tsc -b && vite build

vite v8.4.5 building client environment for production...
transforming...
✓ 687 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                             0.86 kB │ gzip:   0.44 kB
dist/assets/index-D-aI1dcs.css             12.83 kB │ gzip:   3.47 kB
dist/assets/ChartPage-CaNU78bm.js           0.73 kB │ gzip:   0.48 kB │ map:     1.98 kB
dist/assets/rolldown-runtime-BLXQ4ufn.js    0.77 kB │ gzip:   0.44 kB
dist/assets/index-Brj0K1jb.js              16.82 kB │ gzip:   6.25 kB │ map:    43.02 kB
dist/assets/charts-OgBQ3cTW.js            165.64 kB │ gzip:  53.66 kB │ map:   464.71 kB
dist/assets/vendor-B32S_FLR.js            339.29 kB │ gzip: 106.53 kB │ map: 1,845.43 kB
dist/assets/recharts-DV9ztCdA.js          416.36 kB │ gzip: 117.92 kB │ map: 2,372.66 kB

[plugin @tailwindcss/vite:generate:build] [SOURCEMAP_BROKEN] Sourcemap is likely to be incorrect: a plugin (@tailwindcss/vite:generate:build) was used to transform files, but didn't generate a sourcemap for the transformation. Consult the plugin documentation for help: https://rolldown.rs/guide/troubleshooting#warning-sourcemap-is-likely-to-be-incorrect

✓ built in 443ms
(exit code 0)
```
`npm test` (= `vitest run`):
```
> probe@0.0.0 test
> vitest run


 RUN  v5.1.2 docs/research/l7_frontend/probe

Not implemented: HTMLCanvasElement's getContext() method: without installing the @napi-rs/canvas npm package

 Test Files  7 passed (7)
      Tests  28 passed (28)
   Start at  08:52:38
   Duration  2.95s (environment 54%, tests 15%, import 15%, setup 12%, transform 2%)

Environment  jsdom was created 7 times · 3.82s total, 54% of tracked time
             create it once per worker with pool: 'vmThreads' (keeps per-file isolation) or isolate: false (shares it across files)
             learn more: https://vitest.dev/guide/improving-performance#test-environments
(exit code 0)
```

Serving (verified with `backend/fake_backend.py`, FastAPI 0.168.4 from the shared venv, port 0):
- `app.mount("/assets", StaticFiles(directory=dist/"assets"))` + a catch-all `GET /{full_path:path}` (declared last, `include_in_schema=False`) returning the file if it exists else `dist/index.html`, and 404 for unknown `api/…` paths. Same origin for API, SSE and SPA → no CORS, relative EventSource URL works.
- Hashed filenames under `/assets` are safe to cache forever; `index.html` must not be cached (**cache headers UNTESTED**).

Headless screenshot procedure (verified, `run_e2e.sh` → `screenshot.cjs`):
```js
const { chromium } = require('playwright')          // global install, resolves from any directory
const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'ko-KR', colorScheme: 'dark' })
const page = await ctx.newPage()
await page.goto(base + '/', { waitUntil: 'load' })
await page.getByText('10,186,500원').waitFor()                                   // data rendered
await page.locator('[data-testid="sse-status"]', { hasText: '실시간' }).waitFor() // SSE open
await page.locator('[data-testid="candle-chart"] canvas').first().waitFor()      // lightweight-charts mounted
await page.locator('svg.recharts-surface path.recharts-line-curve').waitFor()    // recharts drawn
await page.screenshot({ path: 'dashboard.png', fullPage: true })
```
Do not use `waitUntil: 'networkidle'`: the SSE connection never goes idle. Results of the final run:
```json
{
  "facts": {
    "htmlClass": "dark",
    "bodyBg": "rgb(11, 11, 11)",
    "bodyColor": "rgb(239, 239, 239)",
    "cardBg": "rgb(25, 25, 25)",
    "fontFamily": "system-ui, -apple-system, \"Segoe UI\", \"A",
    "cssVarUp": "#eb6263",
    "upTextColor": "rgb(235, 98, 99)",
    "downTextColor": "rgb(51, 140, 237)",
    "rechartsSvg": [
      "518",
      "220"
    ],
    "areaStroke": "rgb(51, 140, 237)",
    "candleCanvases": 11,
    "candleCanvasSize": [
      440,
      143
    ],
    "lastTick": "005930 73,200",
    "sse": "실시간",
    "scripts": [
      "index-Brj0K1jb.js",
      "rolldown-runtime-BLXQ4ufn.js",
      "recharts-DV9ztCdA.js",
      "vendor-B32S_FLR.js",
      "charts-OgBQ3cTW.js"
    ],
    "rechartsTooltip": "10,125,604원 | 2026-12-13",
    "candleReadoutChangesOnHover": true,
    "orderCancelledViaMutation": true,
    "lazyChunk": "ChartPage-CaNU78bm.js",
    "deepLinkHeading": "000660 · 일봉",
    "mobileHorizontalOverflow": false
  },
  "problems": []
}
```
Screenshots: `shots/dashboard.png`, `shots/dashboard-hover.png`, `shots/orders.png`, `shots/chart.png`, `shots/dashboard-mobile.png`, `shots/lwc-markers.png`
(all under `docs/research/l7_frontend/`).

## 12. DO / DO NOT

DO
- Scaffold from these exact files; keep `typescript ~7.1.2`, `vite ^8.4.5`, `vitest ^5.1.2`, `react-router ^7.18.8` and commit `package-lock.json` (and `tools/openapi-gen/package-lock.json`). Use `npm ci` in Docker/CI on Node 22 (≥ 22.22.2) or 24.
- Generate `src/api/schema.d.ts` from the backend's OpenAPI JSON with the isolated TS5 tool; commit the generated file and run `npm run gen:api:check` in CI.
- Build every API call through one `openapi-fetch` client with late-bound `fetch` and an absolute `baseUrl`; convert `{ error }` to a thrown `ApiError` for TanStack Query.
- Give every FastAPI route an `operation_id`; hand-write SSE payload types.
- Use `chart.addSeries(CandlestickSeries, …)`, volume in pane 1, `createSeriesMarkers`, `series.update()` for the live bar; sort/de-dup bars by time; convert times to KST yourself.
- Use recharts' `responsive` prop; `TooltipContentProps` (default generics) for custom tooltips.
- Define colours once in `@theme`; read them in canvas code through `cssVar()` with fallbacks; up = red, down = blue, always with a sign or arrow.
- Put `HydrateFallback` on the root route when any route is `lazy`; export `routes` for tests.
- In tests: `cleanup()` in the setup file, `vi.stubGlobal` for `fetch`/`EventSource`, mock `lightweight-charts`, `retry: false` on the test `QueryClient`.

DO NOT
- Do not add `openapi-typescript` to the app's `devDependencies` (ERESOLVE against TS 7), and do not downgrade the app to TS 5 just for it.
- Do not use `enum`, constructor parameter properties, or value-style imports of types (template options reject them).
- Do not use v4 lightweight-charts calls (`addCandlestickSeries`, `addHistogramSeries`, `series.setMarkers`), and do not pass `var(--x)` to it.
- Do not overlay volume on the price pane with a second scale, and do not use a dual-axis recharts chart; use panes / separate charts.
- Do not rely on `<ResponsiveContainer>` in tests, on `onmessage` for named SSE events, or on `Authorization` headers with native `EventSource`.
- Do not create the API client with a bare `createClient({ baseUrl: '' })` at module scope if tests stub `fetch`.
- Do not write `*/` inside CSS comments (e.g. `bg-*/text-*`).
- Do not wait for `networkidle` in Playwright when an SSE stream is open; do not run `playwright install` or add `playwright` to `package.json` in this environment.
- Do not treat the `[SOURCEMAP_BROKEN]` Tailwind warning or the chunk-size warning as build failures.

## 13. Probe scripts and artefacts (all under `docs/research/l7_frontend/`)

| Path | Purpose |
|------|---------|
| `probe/` | The verified app: configs in §2, `src/api`, `src/hooks`, `src/components`, `src/pages`, `src/lib`, `src/test`, `openapi.json`, `tools/openapi-gen/` |
| `probe/src/**/*.test.ts(x)` | 7 test files / 28 tests (client, SSE hook, formatters + chart time, Orders, Dashboard, router, jsdom facts) |
| `probe/src/probe/jsdom-env.test.tsx` | Environment facts (run with `npx vitest run src/probe --silent=false`) |
| `probe-scaffold/` | Untouched `npm create vite@latest -- --template react-ts` output (create-vite 9.4.2) for diffing |
| `probe-rr8/` | Copy of the probe sources used for the react-router 8.5.5 check (node_modules removed afterwards) |
| `ts-probe/neg.ts`, `ts-probe/tsconfig.json` | TS 7 negative cases (strict default, erasableSyntaxOnly, verbatimModuleSyntax) |
| `backend/fake_backend.py` | Fake FastAPI ops API: `dump <openapi.json>` and `serve <dist> <portfile>` (ephemeral port, SSE, SPA fallback) |
| `run_e2e.sh`, `screenshot.cjs` | Serve `probe/dist` + headless Chromium screenshots and DOM facts |
| `run_dev_proxy_check.sh` | `vite` dev server + `/api` proxy (incl. SSE) check |
| `lwc_browser_probe.cjs`, `lwc_dev_asserts.cjs` | lightweight-charts 5.4 behaviour in a real browser (prod vs dev build) |
| `shots/*.png` | Screenshots listed in §11 |
| `gen_notes.py` | Generates this file by inlining the probe's real files and command output |

## 14. UNTESTED / open questions

- Docker image build for the frontend stage (base image choice, Alpine/musl with the native `typescript`, `rolldown`, `lightningcss`, `@tailwindcss/oxide` binaries). npm installed both `-gnu` and `-musl` bindings for rolldown/lightningcss/oxide here, but `@typescript/typescript-linux-x64` has no separate musl package; a glibc image (`node:22-bookworm-slim`) is the safe assumption. Not built.
- SSE reconnection with `Last-Event-ID` after a real drop, SSE through a reverse proxy, and the dashboard auth scheme for `EventSource` (cookie vs query token).
- A light theme and OS-preference switching (the probe is dark-only).
- TS path aliases (`@/…`) under TS 7 + Vite 8 + vitest 5.
- `openapi-react-query`, MSW, `@vitest/coverage-v8`, Playwright component/E2E tests inside the repo's CI.
- HMR behaviour and React Compiler (`babel-plugin-react-compiler` is an optional peer of `@vitejs/plugin-react@6`), not enabled.
- lightweight-charts attribution requirement when `attributionLogo: false`.
- Large data volumes (thousands of intraday bars, many concurrent SSE events) were not load-tested.

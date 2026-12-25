# 대시보드 프런트엔드 상세 설계 (`frontend.md`)

대상: `web/` 아래의 SPA. 구속 문서는 `docs/ARCHITECTURE.md`(이하 "아키텍처")와 `docs/design/api.md`(경로·모델·스트림의 원본)다. 이 문서는 그 둘이 남겨 둔 것만 정한다. 표기: `Schemas['X']`는 `web/src/api/schema.d.ts`의 `components['schemas']['X']`, `[A-xx]`는 14절의 가정이다.

## 0. 읽기 안내

| 패키지 | 파일(부록 A와 같다) | 이 문서에서 읽을 절 | 아키텍처·계약에서 읽을 것 |
|---|---|---|---|
| W1-07 웹 기반 A | `web/`: `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig*.json`, `index.html`, `.oxlintrc.json` / `web/src/`: `main.tsx`, `router.tsx`, `nav.ts`, `config.ts`, `api/client.ts`·`errors.ts`·`keys.ts`, `auth/**`, `lib/**`, `app/**`, `test/**`, `features/<name>/index.tsx` 자리표시 10개 | 2, 3(전부), 7, 8, 9, 10, 11.1·11.2, 12. 형제 시그니처: 4.4, 4.9, 5.2, 5.3 | 아키텍처 4.5, 5.10, 13.2~13.5, 16절 F53~F57·F60, 부록 A 규칙. `api.md` 2.1, 2.5, 3.2, 3.8, 4, 7. core `enums.py`(8절 사전의 원본), `about.py` |
| W1-08 웹 기반 B | `web/src/sse/**`, `web/src/commands/**` | 2, 4(전부), 8.2(결과 문구가 쓰는 라벨과 `exitSkipReason`), 8.3, 10, 11.1·11.3, 12. 쓰는 기반 이름: 3.3~3.6, 3.9, 5.3(`ConfirmDialog`·`Button`) | 아키텍처 7.6, 13.2~13.4, 16절 F33·F49·F53~F57. `api.md` 2.5, 2.6, 3.2, 3.8, 6.4, 8.4, 10.4. `ops.md` 7.2(명령 결과의 뜻). core `commands.py`(`COMMAND_CATALOGUE`와 결과 모델), `events.py`(`TOPICS`, `EVENT_CATALOGUE`), `ids.py` |
| W1-09 웹 기반 C | `web/src/index.css`, `web/src/components/ui/**`, `web/src/charts/**` | 2, 5(전부), 7, 9, 11.1·11.4, 12. 쓰는 기반 이름: 3.6(`lib/format.ts`·`lib/time.ts`·`lib/toast.ts`), 3.9, 8.3 | 아키텍처 13.3(CSP), 13.5. `api.md` 3.3·3.5(`EquityPointOut`, `CandleOut`, `MarkerOut`) |
| W2-24 웹: 개요·시장 | `web/src/features/overview/**`, `features/market/**` | 2, 6.1~6.3, 8.1(라벨·톤 상수와 사유 함수의 이름은 8.2·8.3절 표의 첫 칸과 함수 목록), 9, 10, 11.1·11.5, 12. 공개 이름: 3.4~3.6, 3.9, 4.4~4.6, 4.9, 5.2~5.4 | 아키텍처 13.5. `api.md` 3.3, 3.5, 4(해당 경로), 9.2 |
| W2-25 웹: 포지션·주문 | `features/positions/**`, `features/orders/**` | 2, 6.1, 6.4, 6.5, 8.1(라벨·톤 상수와 사유 함수의 이름은 8.2·8.3절 표의 첫 칸과 함수 목록), 9, 10, 11.1·11.5, 12. 공개 이름: 위와 같다 + 4.7~4.9 | 아키텍처 7.1~7.6, 13.5, 16절 F33·F55. `api.md` 3.2, 3.3, 4, 6.4. core `commands.py` |
| W2-26 웹: 판단·리포트 | `features/decisions/**`, `features/reports/**` | 2, 6.1, 6.6, 6.7, 7, 8.1(라벨·톤 상수와 사유 함수의 이름은 8.2·8.3절 표의 첫 칸과 함수 목록), 9, 10, 11.1·11.5, 12. 공개 이름: W2-25와 같다 | 아키텍처 13.5. `api.md` 3.4, 3.7, 4. core `models_agent.py`(`CycleContext`와 그 블록), `models_ops.py`(`ReportBlock`) |
| W2-27 웹: 리스크·승인 | `features/risk/**`, `features/approvals/**` | 2, 6.1, 6.8, 6.9, 8.1(라벨·톤 상수와 사유 함수의 이름은 8.2·8.3절 표의 첫 칸과 함수 목록), 9, 10, 11.1·11.5, 12. 공개 이름: W2-25와 같다(4.7~4.9는 전부) + 3.10의 모드 문구 표 | 아키텍처 6.8, 13.5 규칙 3~5, 16절 F33·F54·F56. `api.md` 3.2, 3.6, 6.4, 9.3~9.5. core `settings.py`(`RuntimeSettingSpec`, `is_loosening`), `transitions.py`(`REASON_RULES`, `TRADING_PERMISSIONS`) |
| W2-28 웹: 시스템·활동 | `features/system/**`, `features/activity/**` | 2, 6.1, 6.10, 6.11, 8.1(라벨·톤 상수와 사유 함수의 이름은 8.2·8.3절 표의 첫 칸과 함수 목록), 9, 10, 11.1·11.5, 12. 공개 이름: W2-25와 같다 | 아키텍처 13.5. `api.md` 3.7, 4. `ops.md` 2.3(heartbeat 컴포넌트 이름) |
| W5-05 릴리스의 (a) 묶음(이 문서는 `web/e2e/**`만) | `web/e2e/fixture-server.mjs`, `record-fixtures.mjs`, `fixtures/*.json`, `smoke.cjs`, `run-smoke.sh` | 11.6, 2.3, 2.5, 4.3, 5.3의 `data-testid` 표, 12(W5-05 행) | 아키텍처 14.6, 15절, 부록 A의 W5 머리말((a) → (b) 순서). (a)의 `demo_day.toml`은 `simulator.md` 16.4절, (b)의 `scripts/verify_release.sh`는 `deploy.md` |

## 1. 범위

정하는 것: 웹 패키지 여덟 개의 파일·공개 시그니처·내부 알고리즘, 화면별 컴포넌트, 조회 키와 토픽 → 무효화 표, 명령 훅, 스트림 컨트롤러 상태 기계, 디자인 토큰, 차트 명세, 라벨 사전, 접근성, 발표용 보기, 테스트 계획(vitest와 `web/e2e` 스모크).

정하지 않는 것(주인 문서):

| 주제 | 문서 |
|---|---|
| 경로·응답 모델·오류 봉투·스트림 프레임·`sse_contract.json`·`schema.d.ts` 생성 | `api.md`(W0-05, W2-22·23, W3-19·20) |
| 명령의 전제 조건과 결과(trader 쪽), heartbeat 내용 | `ops.md` 7절·2.3절 |
| `ReportBlock.data`의 문법, `export` 묶음 | `notify_reporting.md` [A-NR-1] |
| kv `risk/canary`의 모양, 규칙 id | `risk.md` [A-RK-1] |
| Docker `web-build` 단계, CSP 헤더 값, `demo` 프로필, `scripts/verify_release.sh`, `demo_day.toml` | `deploy.md`, `simulator.md` |
| `scripts/check.sh web`, 파이썬 쪽 `tests/contract/api/test_sse_contract.py` | `testing.md` |

열린 질문(공식 스펙 필요): 없음. 프런트엔드는 키움 와이어 사실에 기대지 않는다 — 서버가 준 `api_id`·스위치 이름은 데이터로만 그린다(6.10절).

고정된 전제(다시 적지 않는다): 화면 목록과 화면별 엔드포인트·명령·토픽(아키텍처 13.5절 표), 대시보드 규칙 1~8, 스택과 버전(2.4절, 연구 노트 l7), SSE 프로토콜(13.4절), 와이어 규약 C14(`api.md` 2.1절). 삭감 순서는 아키텍처 18.3절이다: ① 숫자 런타임 한도 편집(6.8절 `SettingsEditor`의 숫자 행) ② `/market` 실시간 ⑤ 발표용 보기가 이 문서의 대상이며, 해당 절에 "삭감 n" 표시를 달았다.

## 2. 공통 규약

### 2.1 디렉터리와 import 방향

아래 표의 방향만 허용한다(`test/architecture.test.ts`의 A2가 강제, 3.9절). 같은 층 안에서는 자유다.

| 층 | 경로(`web/src/` 기준) | 주인 | import해도 되는 것 |
|---|---|---|---|
| L0 | `config.ts`, `lib/**`(단 `lib/query.ts` 제외) | W1-07 | L0, `api/schema.d.ts`(타입만) |
| L1 | `api/**`, `lib/query.ts` | W1-07(`schema.d.ts`·`fixtures/`는 W0-05, 읽기 전용) | L0, L1 |
| L2 | `components/ui/**`, `charts/**`, `index.css` | W1-09 | L0, L2, `api/schema.d.ts`(타입만) |
| L3 | `sse/**`, `commands/**` | W1-08 | L0~L2(`sse/**`는 L2도 쓰지 않는다) |
| L4 | `auth/**`, `app/**`, `nav.ts`, `router.tsx`, `main.tsx` | W1-07 | L0~L3, `features/<name>/index.tsx`(`router.tsx`와 `app/AppShell.tsx`의 지연 로드만) |
| L5 | `features/<name>/**` | W2-24~W2-28 | L0~L3과 자기 폴더. `app/`, `auth/`, 다른 기능 폴더는 금지 |

- 공개 진입점: `sse/index.ts`, `commands/index.ts`, `components/ui/index.ts`. 기능 폴더는 이 세 파일과 `api/client.ts`·`api/keys.ts`·`api/errors.ts`, `lib/*.ts`, `charts/<파일>`만 import한다. **`charts/`에는 배럴 파일을 두지 않는다**(`charts/CandleChart.tsx`와 `charts/EquityChart.tsx`가 서로 다른 청크에 남도록 파일을 직접 가리킨다).
- `api/queries/*`·`api/mutations/*`는 **만들지 않는다**(아키텍처 4.2절 트리에도 없다). 조회 옵션은 전부 `api/keys.ts`의 `q`(3.4절)에 있고, 변경 요청은 `commands/**`(명령)와 `auth/session.ts`(로그인·로그아웃)뿐이다.
- 기능 폴더 안의 파일 이름은 6절의 표를 따른다. 테스트는 `*.test.ts(x)`로 **자기 패키지가 소유한 경로 안에** 둔다(11.1절).

### 2.2 타입·코드 규약

1. TypeScript 7의 `erasableSyntaxOnly`·`verbatimModuleSyntax`를 켠다: `enum`·`namespace`·생성자 매개변수 프로퍼티 금지, 타입은 `import type`. 열거는 `as const` 객체 + 합집합 타입으로 쓴다.
2. API 타입은 `Schemas['…']`만 쓴다(손으로 다시 적지 않는다) [A-API-1]. 예외는 스키마에 없는 두 가지다: 명령 결과(`CommandOut.result`는 `JsonObject`라서 4.7절의 `CommandIO`가 손으로 적는다)와 토픽 이름(4.5절 `TOPICS`).
3. 와이어 값의 함정 두 가지(C14): `*_pct`는 **퍼센트 포인트**의 십진 문자열(`"2.5"` = 2.5%), `*_rate`는 분수의 십진 문자열이다. `*Out`의 필드는 빠지지 않고 `null`로 온다 — `undefined` 검사를 쓰지 않는다. 십진 문자열의 타입 별칭은 `Dec`(= `string`, `lib/format.ts`)이고 연산은 표시용 `Number()` 변환뿐이다(금액·수량은 정수 `number`).
4. 시각: 화면에 보이는 "지금"은 서버 시계(`lib/clock.ts`)뿐이다. `Date.now(`·`new Date(`는 `lib/clock.ts`·`lib/time.ts` 밖에 없다(규칙 1). 타이머(`setTimeout`·`setInterval`)는 써도 된다.
5. 서버 데이터의 문자열(`*_ko`, 종목명, 브로커 메시지, 프롬프트·응답, `text_html`)은 전부 React 텍스트 노드로 그린다. `dangerouslySetInnerHTML`, Markdown 변환, 데이터에서 온 URL의 링크화는 없다.
6. CSP(아키텍처 13.3절)에는 `style-src`가 없어 `default-src 'self'`가 적용된다: **`<style>` 요소 주입과 HTML의 `style=""` 속성은 막힌다**(React의 `style` prop은 CSSOM으로 들어가므로 된다). 이 때문에 `lightweight-charts`의 `attributionLogo`는 끈다(로고가 `<style>`을 주입한다 — 설치본 5.4.0에서 확인, 5.4절).
7. 낙관적 갱신은 없다(규칙 3). 캐시를 손으로 고치는 `setQueryData`는 `auth/session.ts`의 세션 키에만 쓴다.
8. 상태 보관: 서버 상태는 TanStack Query, 스트림에서 온 휘발 상태는 `lib/`·`sse/`의 외부 저장소(`lib/store.ts` + `useSyncExternalStore`), 화면을 정의하는 값(탭·필터·선택 항목)은 URL 질의(`lib/url.ts`). `localStorage`·`sessionStorage`는 쓰지 않는다.
9. `data-testid`는 5.3절 표의 이름만 쓴다(스모크의 계약).

### 2.3 상수 (`web/src/config.ts`)

전부 `export const`. 이 파일 밖에 같은 뜻의 숫자를 적지 않는다.

| 이름 | 값 | 쓰임 |
|---|---|---|
| `API_BASE` | `import.meta.env.VITE_API_BASE`가 비어 있지 않으면 그 값, 아니면 `window.location.origin` | `api/client.ts`의 `baseUrl`, 스트림 URL |
| `APP_TITLE` | `키움 에이전트 운영` | `document.title`의 뒤쪽(9절). `index.html`의 제목과 같다 |
| `REQUEST_TIMEOUT_MS` / `PROBE_TIMEOUT_MS` / `DOWNLOAD_TIMEOUT_MS` | 20 000 / 5 000 / 120 000 | 요청의 기한: 보통 / `/readyz` / 내려받기(3.3절 규칙 8) |
| `QUERY_STALE_MS` / `QUERY_GC_MS` / `QUERY_RETRY` / `QUERY_RETRY_DELAY_MS` | 5 000 / 300 000 / 1 / 1 000 | 조회 기본값(재시도 1회는 아키텍처 5.10절) |
| `POLL_MS` | `{ fast: [15_000, 3_000], normal: [60_000, 10_000], slow: [300_000, 60_000] }`(스트림 `live`일 때, 아닐 때) | 주기 폴링(3.5절) |
| `SSE_WATCHDOG_MS` | 5 000 | 프레임 없는 시간의 상한(아키텍처 13.4절 6) |
| `SSE_BACKOFF_STEPS_MS` / `SSE_BACKOFF_JITTER` | `[1000, 2000, 4000, 8000, 15000]` / 0.2 | 수동 재연결 간격(마지막 값 유지), ±20% |
| `SSE_TOO_SLOW_WINDOW_MS` | 30 000 | 이 안에 `too_slow`가 두 번이면 백오프로 간다 |
| `SSE_INVALIDATE_WINDOW_MS` / `SSE_INVALIDATE_WINDOW_FAST_MS` | 300 / 1 000 | 토픽 무효화 묶음 창(`tick.clock_kind != "system"`이면 뒤의 값) |
| `SSE_DOWN_BANNER_AFTER_MS` | 10 000 | `live`가 아닌 채 이만큼 지나면 끊김 배너 |
| `ACTIVITY_BUFFER_SIZE` | 500 | 실시간 이벤트 고리 버퍼 |
| `COMMAND_POLL_WAIT_MS` / `COMMAND_POLL_RETRY_MS` / `COMMAND_TRACK_MAX_MS` | 10 000 / 2 000 / 900 000 | 명령 장폴링(`wait_ms` 상한), 조회 실패 뒤 간격, 추적 포기 |
| `COMMAND_SUCCESS_CLOSE_MS` | 600 | 성공 표시 뒤 대화상자를 닫기까지 |
| `APPROVAL_URGENT_S` / `APPROVAL_ANNOUNCE_AT_S` / `APPROVAL_SETTLE_MS` | 30 / `[60, 30, 10]` / 600 | 승인 카드 강조, 낭독 시점, 카드의 자리가 바뀐 뒤 판정 버튼을 받지 않는 시간(6.9절 6) |
| `TOAST_MAX_VISIBLE` / `TOAST_INFO_MS` / `TOAST_WARN_MS` / `TOAST_COLLAPSE_MS` | 4 / 5 000 / 10 000 / 10 000 | 토스트 |
| `SESSION_EXPIRY_WARN_S` | 300 | 세션 만료 안내 시점 |
| `SKELETON_DELAY_MS` | 150 | 이보다 빨리 오면 뼈대를 보이지 않는다 |
| `PAGE_LIMIT` | 50 | 목록 `limit`(core `PAGE_LIMIT_DEFAULT`와 같다) |
| `CANDLE_LIMIT` / `CHART_MIN_POINTS` | 300 / 2 | 봉 수(`api.md` 기본), 선 차트 최소 점 수 |
| `CHART_HEIGHT_PX` / `CHART_CARD_HEIGHT_PX` | 420 / 240 | 봉 차트 / 카드 안 차트 |
| `EQUITY_RANGE_DAYS` / `PERFORMANCE_RANGE_DAYS` | 30 / 90 | `/api/equity`(≤ 31일), `/api/performance/daily` |
| `PRICE_FLASH_MS` | 400 | 시세 갱신 강조 |
| `TEXT_PREVIEW_CHARS` / `PRESENT_INPUT_CHARS` | 4 000 / 1 200 | 긴 본문(프롬프트·응답·JSON)의 접힌 길이 / 발표용 보기의 입력 발췌 |

### 2.4 빌드 순서와 동시 빌드 규약

웹 기반 세 패키지는 서로 물려 있다: 도구 설정·`lib`·`api`·`test`는 W1-07이 만들고, W1-07의 셸(`app/**`)은 W1-08·W1-09를 쓰며, `tsc -b`와 `vite build`는 `web/src` 전체를 한 번에 본다. 그래서 다음을 따른다.

1. **권장 순서**: ① W1-07 1단계(3.1절의 표에서 "1단계"로 표시한 파일 — 형제 패키지를 import하지 않으며, 이것만으로 빌드·린트·테스트·로그인 왕복·자리표시 화면이 된다) → ② W1-09 → ③ W1-08(②와 동시에 해도 된다. 그때 `commands/CommandDialog.tsx`·`CommandButton.tsx`의 테스트는 ④에서 함께 확인) → ④ W1-07 2단계(`app/**`의 완성과 `main.tsx`의 `import './index.css'` 한 줄. 부록 A가 W1-07의 분할 지점으로 적은 바로 그 경계다). ④는 기능 패키지가 `app/`을 import하지 않으므로 W2와 동시에 돌려도 된다.
2. **동시 실행일 때**(세 패키지를 한꺼번에 띄울 때): W1-07 담당은 1단계 파일을 먼저 끝낸다. W1-08·W1-09 담당은 `web/package.json`과 `web/node_modules`가 생기기 전에는 코드를 먼저 쓰고, 생기면 자기 범위의 검사를 돌린다. **남의 파일을 대신 만들지 않는다.**
3. **완료 판정**: 패키지별 완료는 12절의 "범위 한정 검사"다(`npx vitest run <자기 경로>` + `npx oxlint <자기 경로>` + `npx tsc -b` 출력에서 자기 경로의 오류 0건). `scripts/check.sh web`(= `npm --prefix web run check`) 전체 통과는 그 웨이브의 웹 패키지가 모두 끝난 뒤의 **공동 관문**이다. 전체 검사가 다른 패키지의 파일 때문에만 실패하면 고치지 않고 `docs/modules/<id>.md`에 실패한 파일과 메시지를 적는다. W2의 다섯 패키지에도 같은 규칙을 쓴다(동시에 쓰는 중인 남의 기능 폴더가 `tsc -b`를 깨뜨릴 수 있다).
4. 형제 패키지에서 쓰는 이름은 이 문서의 시그니처 그대로다(12절 "같은 웨이브" 열). 이름·인자를 바꾸려면 `docs/requests/`로 요청한다.

### 2.5 도구의 함정 (`docs/research/INDEX.md`의 "Frontend toolchain" 표)

연구 노트의 DO / DO NOT 아홉 줄을 원문 그대로 옮기고, 이 문서가 그것을 지키는 자리를 적는다. 어겨도 빌드나 테스트는 대개 통과하고 나중에 다른 곳에서 드러난다.

| | 원문 | 이 문서에서 |
|---|---|---|
| DO | Keep `typescript ~7.1.2` and generate API types with the isolated TypeScript 5 tool (`tools/openapi-gen/`); commit `schema.d.ts` and both lockfiles | 3.2절. 타입이 낡았는지는 `check:drift`가 본다 |
| DO | One `openapi-fetch` client with late-bound `fetch` and an absolute `baseUrl`; convert `{ error }` to a thrown `ApiError` | 3.3절 규칙 1·3, 구조 검사 A1 |
| DO | Subscribe to named SSE events with `addEventListener`; hand-write SSE payload types (the generator emits `unknown`) | 4.2·4.3절. 손으로 적을 타입은 없다: `openapi.json`이 프레임 모델을 따로 싣는다(`api.md` 10.1절) |
| DO | `chart.addSeries(CandlestickSeries, ...)`, volume in pane 1, `createSeriesMarkers`; sort and de-duplicate bars; shift times to KST yourself | 5.4절, 시각은 3.6절 `chartTime` |
| DO | recharts `responsive` prop; colours once in `@theme`, read by canvas code through `cssVar()`; up = red, down = blue, always with a sign | 5.1·5.2·5.4절 |
| DO NOT | Use `enum`, constructor parameter properties or value imports of types (`erasableSyntaxOnly`, `verbatimModuleSyntax`) | 2.2절 1항, 3.2절 `tsconfig.app.json` |
| DO NOT | Add `openapi-typescript` to the app's devDependencies (ERESOLVE against TypeScript 7) | 3.2절의 `package.json`에 없다, 구조 검사 A12 |
| DO NOT | Use `Authorization` headers with native `EventSource`, or wait for `networkidle` in Playwright while SSE is open | 인증은 세션 쿠키다(4.3절). 스모크는 눈에 보이는 요소만 기다린다(11.6절) |
| DO NOT | Trust the production chart build to report unsorted data: only the dev build asserts | 5.4절의 어댑터가 스스로 정렬하고 중복을 뺀다 |

## 3. W1-07 — 웹 기반 A

### 3.1 파일과 단계

"단계"는 2.4절의 순서다. 1단계 파일은 `sse/`·`commands/`·`components/ui/`·`charts/`·`index.css`를 import하지 않는다.

| 파일(`web/src/` 기준, 도구 파일은 `web/`) | 단계 | 내용 | 절 |
|---|---|---|---|
| `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json`, `index.html`, `.oxlintrc.json` | 1 | 도구 설정 | 3.2 |
| `config.ts` | 1 | 상수 | 2.3 |
| `api/client.ts`, `api/errors.ts` | 1 | HTTP 클라이언트, 오류 | 3.3 |
| `api/keys.ts` | 1 | 조회 키 `qk`, 조회 옵션 `q`, 폴링 등급 | 3.4 |
| `lib/query.ts` | 1 | `QueryClient` 공장 | 3.5 |
| `lib/schema.ts`, `store.ts`, `clock.ts`, `time.ts`, `format.ts`, `runtime.ts`, `toast.ts`, `ids.ts`, `pager.ts`, `url.ts`, `labels.ts` | 1 | 타입 별칭·저장소·시계·포맷·라벨 | 3.6, 8 |
| `auth/session.ts`, `auth/BootGate.tsx`, `auth/RequireSession.tsx`, `auth/LoginPage.tsx` | 1 | 부팅·세션·로그인 화면 | 3.7 |
| `nav.ts`, `router.tsx`, `main.tsx`, `features/<name>/index.tsx` × 10 | 1 | 경로, 자리표시 | 3.8 |
| `test/setup.ts`, `stubApi.ts`, `fakeEventSource.ts`, `render.tsx`, `architecture.test.ts`, `fixtures/*.ts` | 1 | 테스트 도구 | 3.9 |
| `app/AppShell.tsx`, `Protected.tsx`, `NotFound.tsx`, `RouteError.tsx`, `lazyScreen.ts` | 1(뼈대) → 2 | 1단계는 건너뛰기 링크 + `NAV_ITEMS` 링크 + `<Outlet/>`만 | 3.10 |
| `app/ModeBanner.tsx`, `StatusBar.tsx`, `NavRail.tsx`, `Toaster.tsx`, `VersionSkewBanner.tsx`, `Banners.tsx`, `UserMenu.tsx`, `TrayBoundary.tsx`, `theme.ts` | 2 | 셸 | 3.10 |

### 3.2 도구 설정

버전은 연구 노트 l7의 검증된 고정값이다. 의존성을 더하지 않는다. `package-lock.json`은 `npm install --no-audit --no-fund`로 한 번 만들어 커밋하고 이후는 `npm ci`.

```json
{
  "name": "kiwoom-agent-web", "private": true, "version": "0.0.0", "type": "module",
  "engines": { "node": ">=22.22.2" },
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "typecheck": "tsc -b",
    "lint": "oxlint",
    "test": "vitest run",
    "test:watch": "vitest",
    "gen:api": "npm --prefix tools/openapi-gen ci --no-audit --no-fund && tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts",
    "gen:api:check": "tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts --check",
    "check:drift": "if [ -x tools/openapi-gen/node_modules/.bin/openapi-typescript ]; then npm run gen:api:check; elif [ \"$CHECK_STRICT\" = 1 ]; then echo 'gen:api:check needs: npm --prefix web/tools/openapi-gen ci' >&2; exit 1; else echo 'skip gen:api:check (tools/openapi-gen not installed)'; fi",
    "check": "oxlint && tsc -b && vitest run && vite build && npm run check:drift",
    "e2e": "bash e2e/run-smoke.sh"
  },
  "dependencies": {
    "@tanstack/react-query": "^5.108.9", "lightweight-charts": "^5.4.0", "openapi-fetch": "^0.17.0",
    "react": "^19.3.1", "react-dom": "^19.3.1", "react-router": "^7.18.8", "recharts": "^3.11.3"
  },
  "devDependencies": {
    "@tailwindcss/vite": "^4.3.5", "@testing-library/dom": "^10.4.2", "@testing-library/jest-dom": "^8.0.0",
    "@testing-library/react": "^16.3.3", "@testing-library/user-event": "^14.6.15", "@types/node": "^26.6.12",
    "@types/react": "^19.3.4", "@types/react-dom": "^19.3.0", "@vitejs/plugin-react": "^6.3.1",
    "jsdom": "^31.3.0", "oxlint": "^1.98.0", "tailwindcss": "^4.3.5", "typescript": "~7.1.2",
    "vite": "^8.4.5", "vitest": "^5.1.2"
  }
}
```

`check`가 `scripts/check.sh web`의 진입점이다(`testing.md` F-1) [A-TS-1]. `gen:api`·`gen:api:check`는 `api.md` 10.2절의 줄 그대로다(A-FE-01). `check:drift`는 도구(`tools/openapi-gen/node_modules`)가 없으면 건너뛰지만 `CHECK_STRICT=1`이면 **실패한다**. `scripts/check.sh --strict`가 이 변수를 내보내므로 [A-TS-1] 웨이브 5와 릴리스의 검사가 `schema.d.ts`를 비교하지 않고 통과하는 일은 없다. 릴리스 절차는 `npm --prefix web/tools/openapi-gen ci`를 먼저 돌린다 [A-DP-2].

| 파일 | 반드시 들어갈 내용 |
|---|---|
| `vite.config.ts` | `defineConfig`는 `vitest/config`에서. `plugins: [react(), tailwindcss()]`. `server: { port: 5173, strictPort: true, proxy }` — `proxy`는 `/api`, `/healthz`, `/readyz` 셋을 `process.env.VITE_DEV_API ?? 'http://127.0.0.1:8000'`으로 보내고 **`changeOrigin: false`**(true면 로그인 POST가 403 `origin_rejected`). `build: { outDir: 'dist', sourcemap: true, rolldownOptions: { output: { codeSplitting: { groups } } } }` — `groups`는 `charts`(`/node_modules[\\/](lightweight-charts|fancy-canvas)[\\/]/`, priority 30), `recharts`(`/node_modules[\\/](recharts|victory-vendor|d3-[^\\/]+|@reduxjs|redux[^\\/]*|react-redux|immer|reselect|es-toolkit|decimal\.js-light|internmap|eventemitter3)[\\/]/`, 20), `vendor`(`/node_modules[\\/]/`, 10). `test: { environment: 'jsdom', setupFiles: ['./src/test/setup.ts'], include: ['src/**/*.test.{ts,tsx}'], css: { include: [/[?&]raw\b/] }, restoreMocks: true, unstubGlobals: true, testTimeout: 20_000 }`. `css: false`면 `?raw`로 읽는 CSS 원문까지 빈 글자가 되어 토큰 검사가 아무것도 보지 않고 통과한다. 화면 하나를 끝까지 눌러 보는 테스트는 바쁜 기계에서 기본값 5초를 넘긴다 |
| `tsconfig.json` | `files: []`, `references`: `tsconfig.app.json`, `tsconfig.node.json` |
| `tsconfig.app.json` | `target: es2023`, `lib: [ES2023, DOM, DOM.Iterable]`, `module: esnext`, `moduleResolution: bundler`, `types: [vite/client]`, `jsx: react-jsx`, `noEmit`, `skipLibCheck`, `allowImportingTsExtensions`, `allowArbitraryExtensions`, `verbatimModuleSyntax`, `moduleDetection: force`, `erasableSyntaxOnly`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`, `tsBuildInfoFile: ./node_modules/.tmp/tsconfig.app.tsbuildinfo`, `include: [src]`(strict는 TS 7 기본) |
| `tsconfig.node.json` | `types: [node]`, `module: nodenext`, `noEmit`, `include: [vite.config.ts]`, `tsBuildInfoFile: ./node_modules/.tmp/tsconfig.node.tsbuildinfo` |
| `index.html` | `<html lang="ko" class="dark">`, `<meta charset="utf-8">`, `<meta name="color-scheme" content="dark">`, `<meta name="viewport" content="width=device-width, initial-scale=1">`, `<title>키움 에이전트 운영</title>`, `<div id="root"></div>`, `<script type="module" src="/src/main.tsx"></script>`. 인라인 스크립트·스타일·외부 주소 없음(CSP) |
| `.oxlintrc.json` | `plugins: [react, typescript, oxc]`, `rules: { "react/rules-of-hooks": "error", "react/only-export-components": "warn" }`, `ignorePatterns: [node_modules, dist, tools, e2e/shots, src/api/schema.d.ts]` |

개발 실행: API를 `API_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`로 띄우고 `npm run dev`(같은 출처 프록시). 운영은 이미지 빌드가 만든 `web/dist`를 API가 같은 출처로 서빙한다(`api.md` 6.2절) [A-API-4][A-DP-1]. jsdom의 출처는 `http://localhost:3000`이다.

### 3.3 `api/client.ts`, `api/errors.ts`

```ts
// api/errors.ts
export type ApiErrorCode = Schemas['ErrorCode'] | 'network' | 'invalid_response'
export class ApiError extends Error {
  readonly status: number                       // HTTP 상태. 네트워크 실패는 0
  readonly code: ApiErrorCode
  readonly requestId: string | null
  readonly details: Record<string, unknown>
  readonly retryAfterS: number | null           // Retry-After 헤더(초) 또는 details.retry_after_s
}
export function toApiError(response: Response | null, body: unknown, cause?: unknown): ApiError
export function isApiError(e: unknown): e is ApiError
export function isRetryable(e: unknown): boolean          // network, 500 internal_error, 503 ledger_unavailable·shutting_down만 true
export function fieldProblems(e: ApiError): { loc: string; type: string }[]   // 422 details.fields (없으면 [])

// api/client.ts
export type { Schemas } from '../lib/schema.ts'           // 별칭의 정의는 lib/schema.ts(L0): Schemas = components['schemas'], paths·components 재수출
export const api: Client<paths>                           // openapi-fetch createClient<paths>({ baseUrl: API_BASE, fetch: 호출할 때의 globalThis.fetch에 기한을 건 함수(규칙 1·8) })
export function unwrap<T>(call: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T>
export function setCsrfToken(token: string | null): void
export function onUnauthenticated(handler: () => void): () => void      // 해제 함수를 돌려준다
export function probeReady(signal?: AbortSignal): Promise<boolean>      // GET /readyz가 200인가. 예외를 내지 않는다
export function downloadArtifact(id: number, filename: string): Promise<void>
```

규칙:

1. `fetch`는 호출 시점의 `globalThis.fetch`를 부른다(늦은 결합 — `stubApi`가 나중에 바꿔 끼워도 된다). `fetch(`라는 글자는 이 파일에만 있다(규칙 1).
2. 요청 미들웨어(`api.use`): 메서드가 `GET`·`HEAD`가 아니고 토큰이 있으면 `X-CSRF-Token`을 붙인다. `credentials: 'same-origin'`.
3. `unwrap`: `response.ok`면 `data`를 돌려준다(본문이 없으면 `invalid_response`). 아니면 `toApiError`로 만든 `ApiError`를 던진다. `call`이 reject되면(연결 실패·중단) `AbortError`는 그대로 다시 던지고 나머지는 `ApiError(code 'network', status 0)`로 던진다. 본문이 오류 봉투(`{"error": {code, message, request_id, details}}`)가 아니면 `code = 'invalid_response'`.
4. 응답 미들웨어: 상태가 401이고 경로가 `/api/auth/`로 시작하지 않으면 등록된 핸들러를 부른다. 여러 요청에서 401이 겹쳐 와도 되도록 핸들러(`signOutLocal`)는 멱등이다.
5. 질의 배열은 openapi-fetch 기본 직렬화(`states=A&states=B`), 경로 매개변수는 기본 인코딩을 쓴다(A-FE-01). `undefined`·`null` 질의 값은 보내지 않는다.
6. `downloadArtifact`: `GET /api/artifacts/{id}/download`를 받아 2xx면 `Blob` → `URL.createObjectURL` → 보이지 않는 `<a download>` 클릭 → `revokeObjectURL`. 2xx가 아니면 `ApiError`(오류 본문이 파일로 저장되지 않는다). `ArtifactOut.downloadable`이 참인 행에서만 부른다.
7. `ApiError.message`는 서버의 `message`다. 화면 문구는 8.3절의 `API_ERROR_LABEL[code]`를 쓰고 서버 문구와 `request_id`는 작은 글씨로 덧붙인다(`ErrorPanel`).
8. 요청마다 기한이 있다(아키텍처 5.7절의 "기한"과 같은 원칙): 보통은 `REQUEST_TIMEOUT_MS`, `/readyz`는 `PROBE_TIMEOUT_MS`, 내려받기는 `DOWNLOAD_TIMEOUT_MS`(2.3절). 부른 쪽의 `signal`과 먼저 온 것으로 끊고, 기한을 넘기면 `code = 'network'`다(명령이면 4.8절의 `unconfirmed`). 기한이 없으면 응답 없는 서버 앞에서 긴급 정지 대화상자가 몇 분씩 보내는 중에 묶인다. `REQUEST_TIMEOUT_MS`는 명령 장폴링(10초)보다 길어야 한다.

### 3.4 `api/keys.ts` — 조회 키와 조회 옵션

```ts
export type PollClass = 'fast' | 'normal' | 'slow' | 'static'
export const qk: { … }                                   // 아래 표의 "키". 무효화에는 접두사를 쓴다
export const q: { … }                                    // 아래 표의 "옵션". TanStack `queryOptions(...)`을 돌려주는 함수들
export function pollClassOf(key: readonly unknown[]): PollClass
export const Q_PATHS: readonly (keyof paths)[]             // q가 다루는 GET 경로 전부(드리프트 테스트용)
export type QueryOf<P extends keyof paths> = NonNullable<paths[P] extends { get: { parameters: { query?: infer Q } } } ? Q : never>
export type ListFilter<P extends keyof paths> = Omit<QueryOf<P>, 'cursor' | 'limit'>
```

`qk`의 잎은 인자가 없으면 상수 배열(`qk.control.state`), 있으면 함수(`qk.positions.detail(symbol)`)다. `q`의 잎은 언제나 함수다. 모든 `q.*`는 같은 꼴이다: `queryOptions({ queryKey, queryFn: ({ signal }) => unwrap(api.GET(path, { params, signal })) })`. 목록은 `limit: PAGE_LIMIT`과 `cursor`(없으면 생략)를 보낸다. 필터 객체는 키에 그대로 넣는다(TanStack이 키를 안정 정렬해 해시한다). 값이 `undefined`·빈 배열·빈 문자열인 필터 항목은 키와 질의에서 뺀다(`compact()` 도우미).

| 옵션 `q.…` | 키 `qk.…` | `GET` | 등급 |
|---|---|---|---|
| `auth.session()` | `['auth','session']` | `/api/auth/session`(401 → `null`, 3.7절) | static |
| `meta()` | `['meta']` | `/api/meta` | static |
| `overview()` | `['overview']` | `/api/overview` | fast |
| `equity(range?)` | `['equity', range ?? null]` | `/api/equity` | normal |
| `performance(range)` | `['performance', range]` | `/api/performance/daily` | slow |
| `positions.list(includeClosed)` / `.detail(symbol)` | `['positions','list',b]` / `['positions','detail',symbol]` | `/api/positions`, `/api/positions/{symbol}` | fast |
| `intents.list(filter, cursor)` / `.detail(id)` | `['intents','list',f,c]` / `['intents','detail',id]` | `/api/intents`, `/api/intents/{intent_id}` | normal |
| `orders.list(filter, cursor)` / `.detail(id)` | `['orders','list',f,c]` / `['orders','detail',id]` | `/api/orders`, `/api/orders/{order_id}` | normal |
| `fills.list(filter, cursor)` | `['fills','list',f,c]` | `/api/fills` | normal |
| `runs.list(filter, cursor)` / `.detail(id)` | `['runs','list',f,c]` / `['runs','detail',id]` | `/api/runs`, `/api/runs/{run_id}` | normal |
| `runs.snapshot(id)` | `['runs','snapshot',id]` | `/api/runs/{run_id}/snapshot` | static |
| `llm.call(id)` / `llm.usage(range?)` | `['llm','call',id]` / `['llm','usage',range ?? null]` | `/api/llm-calls/{id}`, `/api/llm/usage` | static / slow |
| `approvals.list(status, cursor)` / `.detail(id)` | `['approvals','list',status,c]` / `['approvals','detail',id]` | `/api/approvals`, `/api/approvals/{approval_id}` | fast / normal |
| `market.session()` | `['market','session']` | `/api/market/session` | fast |
| `market.calendar(year)` | `['market','calendar',year]` | `/api/market/calendar` | slow |
| `market.watchlist()` | `['market','watchlist']` | `/api/market/watchlist` | normal |
| `market.quotes(symbols)` | `['market','quotes',정렬해 쉼표로 이은 문자열]` | `/api/market/quotes?symbols=a,b` | fast |
| `market.instrument(symbol)` | `['market','instrument',symbol]` | `/api/market/instruments/{symbol}` | normal |
| `market.candles(symbol, interval)` | `['market','candles',symbol,interval]` | `/api/market/candles/{symbol}?interval=&limit=CANDLE_LIMIT` | fast |
| `market.markers(symbol)` | `['market','markers',symbol]` | `/api/market/markers/{symbol}`(기본 범위) | normal |
| `control.state()` | `['control','state']` | `/api/control/state` | fast |
| `risk.status()` / `risk.blocks(symbol?)` | `['risk','status']` / `['risk','blocks',symbol ?? null]` | `/api/risk/status`, `/api/risk/blocks` | fast / normal |
| `settings.runtime()` | `['settings','runtime']` | `/api/settings/runtime` | slow |
| `events.list(filter, cursor)` | `['events','list',f,c]` | `/api/events`(뒤로 가는 모드, 최신 먼저) | normal |
| `audit.list(f, c)` / `commands.list(f, c)` / `notifications.list(f, c)` | `['audit','list',f,c]` 등 | `/api/audit`, `/api/commands`, `/api/notifications` | normal |
| `reports.list()` / `.detail(date)` | `['reports','list']` / `['reports','detail',date]` | `/api/reports`, `/api/reports/{trade_date}` | slow |
| `artifacts.list(filter)` | `['artifacts','list',f]` | `/api/artifacts` | slow |
| `system.status()` | `['system','status']` | `/api/system/status` | fast |
| `system.jobs()` / `.jobRuns(f)` | `['system','jobs']` / `['system','job-runs',f]` | `/api/system/jobs`, `/api/system/job-runs` | normal |
| `system.reconcileRuns(f, c)` / `.reconcileDiffs(f, c)` / `.brokerCalls(f, c)` | `['system','reconcile-runs',f,c]` / `['system','reconcile-diffs',f,c]` / `['system','broker-calls',f,c]` | `/api/system/reconcile/runs`, `/api/system/reconcile/diffs`, `/api/system/broker-calls` | normal |
| `system.config()` / `.wireAssumptions()` / `.conformance()` / `.feeSchedule()` / `.backups()` | `['system','config']` / `['system','wire-assumptions']` / `['system','conformance']` / `['system','fee-schedule']` / `['system','backups']` | `/api/system/config`, `/api/system/wire-assumptions`, `/api/system/conformance`, `/api/system/fee-schedule`, `/api/system/backups` | slow |

- `range` = `{ from: IsoDate; to: IsoDate }`. `q.equity`는 인자가 없으면 질의 없이 보낸다(서버 기본 = 현재 거래일). `status`는 `pending | approved | denied | expired | canceled | all`.
- `pollClassOf`는 `key[0]`과 `key[0] + '/' + key[1]`로 위 표를 찾는다(둘째 것이 우선). 표에 없으면 `normal`.
- `q`에 없는 GET(제외 목록): `/healthz`, `/readyz`(`probeReady`), `/api/stream`, `/api/commands/{id}`(4.8절의 추적기가 직접 부르고 캐시에 넣지 않는다), `/api/artifacts/{id}/download`(`downloadArtifact`).
- 한 화면이 한 번에 보는 페이지는 하나다(무한 스크롤 없음). 다음 페이지는 `next_cursor`를 `lib/pager.ts`의 스택에 넣어 넘긴다. 그래야 토픽 무효화가 보이는 한 페이지만 다시 읽는다.

### 3.5 `lib/query.ts` — `QueryClient`와 폴링

```ts
export function createQueryClient(): QueryClient
export function intervalFor(key: readonly unknown[]): number | false
```

`createQueryClient`의 기본값: `staleTime: QUERY_STALE_MS`, `gcTime: QUERY_GC_MS`, `retry: (n, e) => n < QUERY_RETRY && isRetryable(e)`, `retryDelay: QUERY_RETRY_DELAY_MS`, `refetchOnWindowFocus: true`, `refetchOnReconnect: true`, `refetchInterval: (query) => intervalFor(query.queryKey)`, `refetchIntervalInBackground: false`, `networkMode: 'always'`, 변경(`mutations`)은 `retry: false`와 `networkMode: 'always'`. TanStack의 기본값(`online`)은 브라우저가 `offline`을 알리는 동안 조회를 실패시키지 않고 **멈춰** 옛 값이 지금 값처럼 남는다(긴급 정지를 보낸 뒤에도 그렇다). 언제나 보내 보고, 정말 끊겼으면 실패로 드러낸다. `intervalFor` = 등급이 `static`이면 `false`, 아니면 `POLL_MS[등급][isStreamLive() ? 0 : 1]`. 폴링은 스트림의 안전망이다(아키텍처 13.4절 6): 스트림이 `live`를 벗어나는 순간 4.4절의 배선이 fast 등급의 활성 조회를 한 번 무효화해 짧은 주기로 넘어가게 한다. 조회 결과는 저장소에 영속하지 않는다.

### 3.6 `lib/**`

```ts
// lib/store.ts — 작은 외부 저장소
export interface Store<T> { get(): T; set(next: T | ((prev: T) => T)): void; subscribe(fn: () => void): () => void }
export function createStore<T>(initial: T): Store<T>
export function useStore<T, S>(store: Store<T>, selector: (s: T) => S): S   // useSyncExternalStore. selector는 원시값이나 저장소 안의 같은 참조를 돌려준다

// lib/clock.ts — 서버 시계(tick.now). 틱과 틱 사이를 보간하지 않는다(1초 해상도)
export interface ServerClock { nowMs: number | null; clockKind: Schemas['ClockKind'] | null; clockSpeed: Dec | null; tradeDate: IsoDate | null; phase: Schemas['SessionPhase'] | null }
export function applyTick(t: Schemas['TickFrame']): void
export function resetClock(): void
export function useServerClock(): ServerClock
export function getServerClock(): ServerClock
export function useServerNow(): number | null             // epoch ms. 첫 tick 전에는 null
export function getServerNow(): number | null
export function wallNowMs(): number                       // Date.now(). 세션 만료 안내(벽시계 값)에만 쓴다

// lib/time.ts — 전부 KST(Asia/Seoul, h23)로 표시
export type IsoInstant = string; export type IsoDate = string
export function parseInstant(iso: IsoInstant): number     // epoch ms. 형식 오류 → NaN
export function fmtTime(v: IsoInstant | number | null): string        // 'HH:MM:SS'
export function fmtTimeShort(v: IsoInstant | number | null): string   // 'HH:MM'
export function fmtDateTime(v: IsoInstant | number | null): string    // 'YYYY-MM-DD HH:MM:SS'
export function fmtDate(d: IsoDate | null): string                    // '2026-12-23 (수)'
export function kstDateOf(ms: number): IsoDate
export function addDays(d: IsoDate, n: number): IsoDate
export function fmtAge(fromMs: number, nowMs: number | null): string  // '3초 전' '5분 전' '2시간 전' '3일 전'. now가 null이면 DASH
export function fmtCountdown(s: number): string                       // 'M:SS'(음수는 '0:00')
export function fmtDuration(ms: number | null): string                // '850ms' '2.4초' '1분 12초'
export function chartTime(tSec: number, interval: '1m' | '1d'): number | string   // 1m: tSec + 32400(차트는 시간대를 모른다) / 1d: KST 날짜 문자열

// lib/format.ts — null은 전부 DASH
export type Dec = string
export const DASH = '—'
export function fmtInt(n: number | null): string                      // '1,234,567'
export function fmtKRW(n: number | null): string                      // '712,000원'
export function fmtSignedKRW(n: number | null): string                // '+12,300원' '−4,500원'(U+2212) '0원'
export function fmtCompactKRW(n: number | null): string               // '1.2억원' '3,400만원' (1만 미만은 fmtKRW)
export function fmtQty(n: number | null): string                      // '10주'
export function fmtPrice(v: number | Dec | null): string              // 정수는 '71,200', 소수는 둘째 자리까지
export function fmtPct(p: Dec | null, digits?: number): string        // 퍼센트 포인트 입력. 기본 2자리 '2.50%'
export function fmtSignedPct(p: Dec | null, digits?: number): string  // '+2.50%' '−0.86%' '0.00%'
export function fmtRatePct(rate: Dec | null, digits?: number): string // 분수 입력(*_rate) → ×100. 기본 3자리 '0.015%'
export function fmtDec(v: Dec | null, digits?: number): string
export function fmtUsdMicros(n: number | null): string                // '$0.4213'
export function fmtTokens(n: number | null): string                   // '812' '12.3k' '1.2M'
export function fmtBytes(n: number | null): string
export type Direction = 'up' | 'down' | 'flat'
export function dirOf(v: number | Dec | null): Direction              // 부호만. null·0·'-0.00' → 'flat'
export const DIR: Record<Direction, { cls: string; arrow: string; spoken: string }>
//   up: 'dir-up','▲','상승' / down: 'dir-down','▼','하락' / flat: 'dir-flat','–','보합'

// lib/runtime.ts — 부팅 메타, 잠금, 스트림·trader 상태(쓰는 쪽은 sse/, 읽는 쪽은 전부)
export type LockReason = 'version_skew' | 'profile_mismatch'
export type StreamPhase = 'idle' | 'connecting' | 'live' | 'recovering' | 'backoff' | 'capped' | 'expired' | 'stopped'
export interface RuntimeState {
  meta: Schemas['MetaOut'] | null; lock: LockReason | null
  stream: { phase: StreamPhase; attempt: number }
  trader: Schemas['TickTraderOut'] | null; tradingState: Schemas['TickTradingStateOut'] | null
  simFinished: boolean; approvalTrayOpen: boolean
}
export const runtime: Store<RuntimeState>
export function useRuntime<S>(selector: (s: RuntimeState) => S): S
export function setBootMeta(m: Schemas['MetaOut']): void
export function getBootMeta(): Schemas['MetaOut']         // 없으면 Error('boot meta not loaded') — "모드를 모르면 동작하지 않는다"
export function setLock(r: LockReason): void              // 한 번 걸리면 새로 고침 전까지 풀리지 않는다(뒤의 호출은 무시)
export function setStreamPhase(p: StreamPhase, attempt?: number): void
export function isStreamLive(): boolean
export function applyTickStatus(t: Schemas['TickFrame']): void        // trader, tradingState, simFinished(detail === 'sim_finished')
export function markSimFinished(): void
export function setApprovalTrayOpen(open: boolean): void
export function resetRuntime(): void                      // 테스트용: 처음 상태로
export function isTraderAlive(t: Schemas['TickTraderOut'] | null): boolean   // status ∈ {ok, degraded}. starting은 아니다(아래)
export function isTraderResponding(t: Schemas['TickTraderOut']): boolean      // status ∈ {starting, ok, degraded}. 3.10절의 칩과 배너가 쓴다

// lib/toast.ts
export type Tone = 'good' | 'warning' | 'serious' | 'critical' | 'neutral' | 'info'
export interface Toast { id: number; tone: Tone; title: string; body?: string; sticky: boolean; count: number; collapseKey?: string; link?: { label: string; to: string } }
export function pushToast(t: { tone: Tone; title: string; body?: string; sticky?: boolean; collapseKey?: string; link?: Toast['link'] }): number
export function dismissToast(id: number): void
export function useToasts(): readonly Toast[]
export function clearToasts(): void
//   같은 collapseKey가 TOAST_COLLAPSE_MS 안에 다시 오면 새로 만들지 않고 count만 올린다. sticky 기본값: tone이 serious·critical이면 true.

// lib/ids.ts
export function newIdempotencyKey(): string               // UUID v4(36자, core ids.is_valid_idempotency_key를 만족). crypto.getRandomValues로 만든다: randomUUID는 보안 문맥(https, 127.0.0.1)에만 있다

// lib/pager.ts
export function useCursorStack(resetKey: string): { cursor: string | null; page: number; next(cursor: string): void; prev(): void; first(): void }
//   resetKey(직렬화한 필터)가 바뀌면 첫 페이지로 돌아간다. 지금 커서와 같은 next는 무시한다(다음 쪽이 오기 전의 두 번째 클릭)

// lib/url.ts
export function useQueryParam(name: string, fallback: string): [string, (v: string | null) => void]   // useSearchParams 위. null이면 지운다. replace 이동
export function useQueryList(name: string): [string[], (v: string[]) => void]                         // 쉼표 구분

// lib/labels.ts — 8절
export function labelOf(map: Record<string, string>, value: string | null | undefined): string         // 없으면 값 그대로, null은 DASH
```

- `fmtPct`·`fmtSignedPct`는 문자열 자릿수 연산으로 반올림한다(반올림 half-up, 부동소수 변환 없음). 결과가 0이면 부호를 붙이지 않는다.
- 포맷터는 순수 함수이고 `Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', hourCycle: 'h23', … })` 인스턴스를 모듈 수준에서 한 번 만든다.
- `lib/clock.ts`의 저장소는 틱마다 한 번 바뀐다. 초 단위로 다시 그려야 하는 컴포넌트(시계, 카운트다운, 나이)만 `useServerNow()`를 쓴다.
- `isTraderAlive`는 `starting`을 뺀다(결정). 시작이 끝나기 전의 명령 처리기는 제한 모드라 위험을 늘리는 네 명령(4.7절)을 실행하지 않는데 그 명령의 기한은 30~60초라 만료될 뿐이다. 서버의 `available()`(`api.md` 8.1절)은 `starting`도 받으므로 화면이 서버보다 엄하다. 시작이 `SYSTEM_STARTUP_TIMEOUT_S`를 넘기거나 안전 모드로 끝나면 `degraded`가 되므로 재개·초기화가 영영 막히지는 않는다.

### 3.7 `auth/**`

```ts
// auth/session.ts
export function useSession(): { status: 'loading' | 'signed_in' | 'signed_out'; session: Schemas['SessionOut'] | null }
export function login(qc: QueryClient, username: string, password: string): Promise<Schemas['SessionOut']>   // 실패는 ApiError
export function logout(qc: QueryClient): Promise<void>
export function signOutLocal(qc: QueryClient, reason: 'logout' | 'expired' | 'unauthenticated'): void
export function installAuthHooks(qc: QueryClient): void   // main.tsx가 한 번: onUnauthenticated(() => signOutLocal(qc, 'unauthenticated'))
export function lastSignOutReason(): 'logout' | 'expired' | 'unauthenticated' | null
// auth/BootGate.tsx · RequireSession.tsx · LoginPage.tsx
export function BootGate(props: { children: ReactNode }): JSX.Element
export function RequireSession(props: { children: ReactNode }): JSX.Element
export function LoginPage(): JSX.Element
```

부팅과 세션(순서 고정):

1. `BootGate`: `useQuery(q.meta())`(`staleTime: Infinity`). 로딩 → 빈 화면에 `연결 중…`. 실패 → 전체 화면 오류(`API_ERROR_LABEL` + `다시 시도`). 성공 → effect에서 `setBootMeta(data)` 뒤에만 자식을 그린다. **메타를 모르면 로그인 양식도 조작도 그리지 않는다.**
2. `q.auth.session()`: 200이면 `setCsrfToken(data.csrf_token)` 후 `SessionOut`, `ApiError` 401이면 `setCsrfToken(null)` 후 `null`, 그 밖의 오류는 던진다. 옵션은 `staleTime: Infinity`, `retry: false`, `refetchInterval: false`, `refetchOnWindowFocus: false`. `useSession`은 이 조회의 `data`로 상태를 만든다(`undefined` → `loading`, `null` → `signed_out`).
3. `RequireSession`: `loading` → `연결 중…`, `signed_out` → `<Navigate replace to={'/login?next=' + encodeURIComponent(pathname + search)} />`, `signed_in` → 자식.
4. `login`: `POST /api/auth/login`(`LoginIn`) → `setCsrfToken` → `qc.setQueryData(qk.auth.session, session)`. `session.profile != getBootMeta().profile`이면 `setLock('profile_mismatch')`.
5. `logout`: `POST /api/auth/logout`. 성공 또는 401이면 `signOutLocal(qc, 'logout')`. 그 밖의 실패는 `ApiError`를 던진다(호출자가 토스트 `로그아웃하지 못했습니다`) — 서버 세션이 살아 있는데 화면만 나가지 않는다. 서버는 답하기 전에 그 세션의 스트림을 `bye {session_expired}`로 닫는다(`api.md` 7.5절). 로그아웃의 답을 기다리는 동안의 사유는 무엇이 먼저 오든 `logout`이고, 그사이 이미 `signed_out`이 되었으면 답을 받지 못했어도 던지지 않는다.
6. `signOutLocal`: `setCsrfToken(null)` → `qc.setQueryData(qk.auth.session, null)` → `qc.removeQueries({ predicate: (query) => query.queryKey[0] !== 'auth' && query.queryKey[0] !== 'meta' })` → 사유 저장. 스트림은 `AppShell`이 언마운트되며 멈춘다(3.10절).

`LoginPage`(경로 `/login`, `data-testid="login-form"`):

- 위에 3.10절의 `ModeBanner`와 같은 문구를 `getBootMeta()`로 보여 준다(1단계에서는 평문 한 줄, 2단계에서 `ModeBanner`로 바꾼다).
- 필드: 사용자 이름(`autocomplete="username"`, 자동 포커스), 비밀번호(`type="password"`, `autocomplete="current-password"`). 요소는 평범한 `<input class="field">`·`<button class="btn btn-primary">`다(5.1절의 클래스. UI 키트를 import하지 않는다). 제출 중에는 버튼을 끈다.
- 이미 `signed_in`이면 `next`로 보낸다. `next`는 `/`로 시작하고 `//`로 시작하지 않을 때만 쓰고 아니면 `/`.
- `lastSignOutReason() === 'expired'`면 `세션이 만료되었습니다. 다시 로그인하세요`를 보인다.
- 오류(`data-testid="login-error"`, `role="alert"`): 401 `아이디 또는 비밀번호가 올바르지 않습니다`(비밀번호 칸을 비우고 포커스) / 429 `로그인 시도가 너무 많습니다. N초 뒤에 다시 시도하세요`(N = `retryAfterS`, 1초 간격 타이머로 줄이고 0이 될 때까지 버튼을 끈다. 낭독하는 문구는 한 번만 바뀌고 줄어드는 숫자는 `aria-hidden`이다. 기다릴 시간을 모르면 `API_ERROR_LABEL`을 보이고 버튼을 끄지 않는다) / 503 `login_unavailable` `대시보드 비밀번호가 설정되지 않았습니다(DASHBOARD_PASSWORD_HASH)` / 403 `origin_rejected` `허용되지 않은 접속 주소입니다(API_ALLOWED_ORIGINS)` / 그 밖은 `API_ERROR_LABEL`. 비밀번호는 상태 밖으로 내보내지 않는다(로그·토스트·URL 금지).

세션 만료 안내는 3.10절 `Banners`의 `banner-session-expiry` 행이 한다(연장은 없다 — 고정 수명).

### 3.8 `nav.ts`, `router.tsx`, `main.tsx`, 자리표시 파일

```ts
// nav.ts
export type FeatureName = 'overview' | 'positions' | 'orders' | 'decisions' | 'market' | 'risk' | 'activity' | 'reports' | 'system'
export interface NavItem { name: FeatureName; path: string; label: string }
export const NAV_ITEMS: readonly NavItem[]
// router.tsx
export const routes: RouteObject[]
```

| `name` | `path` | `label` | 경로 패턴(`router.tsx`) | 진입 컴포넌트(이름 동결) |
|---|---|---|---|---|
| `overview` | `/` | 개요 | index | `OverviewPage` |
| `positions` | `/positions` | 포지션 | `positions/:symbol?` | `PositionsPage` |
| `orders` | `/orders` | 주문·체결 | `orders/:intentId?` | `OrdersPage` |
| `decisions` | `/decisions` | 판단 기록 | `decisions/:runId?` | `DecisionsPage` |
| `market` | `/market` | 시세 | `market/:symbol?` | `MarketPage` |
| `risk` | `/risk` | 리스크·제어 | `risk` | `RiskPage` |
| `activity` | `/activity` | 활동 로그 | `activity` | `ActivityPage` |
| `reports` | `/reports` | 리포트 | `reports/:date?` | `ReportsPage` |
| `system` | `/system` | 시스템 | `system` | `SystemPage` |
| — | — | — | (셸이 끼움) | `ApprovalTray`(`features/approvals/index.tsx`) |

- `routes` = `[{ path: '/login', Component: LoginPage }, { path: '/', Component: Protected, ErrorBoundary: RouteError, children: [위 표의 아홉 경로, { path: '*', Component: NotFound }] }]`. `Protected` = `<RequireSession><AppShell /></RequireSession>`. 각 화면은 `lazyScreen(() => import('./features/<name>/index.tsx').then((m) => m.<진입 컴포넌트>))`(`app/lazyScreen.ts`)을 펼쳐 넣는다. 이 함수가 `lazy`와 **화면별 `ErrorBoundary: RouteError`**를 준다(화면이 던져도 셸과 kill 버튼이 남는다. 부모의 것은 셸 자체의 오류용이다). 라우터는 `lazy`가 거절된 경로를 그 경계째 빼 버려 본문이 말없이 비므로, `lazyScreen`은 거절하는 대신 그 오류를 던지는 컴포넌트를 준다. 목록과 상세는 **한 컴포넌트**가 선택 매개변수로 가른다.
- `main.tsx`: `createQueryClient()` → `installAuthHooks(qc)` → `createBrowserRouter(routes)`(`react-router`) → `createRoot(...).render(<StrictMode><QueryClientProvider client={qc}><BootGate><RouterProvider router={router} /></BootGate></QueryClientProvider></StrictMode>)`(`RouterProvider`는 `react-router/dom`). 2단계에서 맨 위에 `import './index.css'`를 더한다.
- 자리표시 파일(W1-07이 만들고 W2가 내용을 바꾼다. **파일 경로, 내보내는 이름, 인자 없음, 뿌리 요소의 `data-testid="page-<name>"`은 바꿀 수 없다**):

```tsx
// features/overview/index.tsx (나머지 여덟 화면도 같은 꼴)
export function OverviewPage() {
  return <section data-testid="page-overview"><h1>개요</h1><p>준비 중</p></section>
}
// features/approvals/index.tsx
export function ApprovalTray() { return null }
```

### 3.9 `test/**`

```ts
// test/stubApi.ts
export interface StubCall { method: string; path: string; query: URLSearchParams; headers: Headers; body: unknown }
export type StubReply = unknown | StubResponse | ((call: StubCall) => unknown | StubResponse | Promise<unknown | StubResponse>)
export function reply(status: number, body?: unknown, headers?: Record<string, string>): StubResponse
export function apiError(status: number, code: string, details?: Record<string, unknown>, headers?: Record<string, string>): StubResponse  // 오류 봉투
export interface ApiStub { calls: StubCall[]; unhandled: StubCall[]; callsTo(route: string): StubCall[]; set(route: string, r: StubReply): void }
export function stubApi(routes: Record<string, StubReply>, opts?: { allowUnhandled?: boolean }): ApiStub
// test/fakeEventSource.ts
export class FakeEventSource extends EventTarget {
  static instances: FakeEventSource[]
  static install(): void                    // vi.stubGlobal('EventSource', FakeEventSource), instances 비움
  static last(): FakeEventSource
  readonly url: string; readyState: 0 | 1 | 2
  emitOpen(): void
  emit(event: 'message' | 'hello' | 'tick' | 'quote' | 'reset' | 'bye', data: unknown, lastEventId?: string): void
  emitError(readyState: 0 | 2): void
  close(): void                             // readyState = 2
}
// test/render.tsx
export function makeTestQueryClient(): QueryClient          // retry false, gcTime Infinity, refetchInterval false
export function renderWithProviders(ui: ReactElement, opts?: { route?: string; queryClient?: QueryClient; meta?: Partial<Schemas['MetaOut']>; session?: Schemas['SessionOut'] | null }): RenderResult & { queryClient: QueryClient; user: UserEvent }
export function renderRoutes(routes: RouteObject[], initialEntries: string[], opts?: { queryClient?: QueryClient }): RenderResult & { queryClient: QueryClient; user: UserEvent; router: Router }
export function setServerNow(iso: string, over?: Partial<Schemas['TickFrame']>): void    // applyTick + applyTickStatus
```

- `stubApi`: 키는 `"METHOD /path"`(`{name}`은 경로 한 칸). 정확히 같은 키가 패턴보다 우선한다. 값이 `StubResponse`가 아니면 200 JSON. 맞는 키가 없으면 404 `not_found` 봉투를 돌려주고 `unhandled`에 넣는다 — `setup.ts`의 `afterEach`가 `unhandled`가 남은 스텁이 있으면 테스트를 실패시킨다(`allowUnhandled`로 끈다). `vi.stubGlobal('fetch', …)`로 끼운다(`unstubGlobals`가 원복).
- `renderWithProviders`: `setBootMeta({...META, ...meta})`, 세션 캐시 심기(`session` 기본 `SESSION`), `QueryClientProvider` + `MemoryRouter`. 끝나면 `runtime`·`clock`·토스트 저장소를 초기화한다(`setup.ts`의 `afterEach`).
- `setup.ts`: `import '@testing-library/jest-dom/vitest'`, `cleanup`, 폴리필(`HTMLDialogElement.prototype.showModal`·`close`(`open` 속성 토글 + `close` 이벤트), `ResizeObserver`, `matchMedia`, `URL.createObjectURL`), `console.error`가 불리면 실패(`allowConsoleError()`로 그 테스트만 허용). 지연 로드한 화면을 기다리도록 `configure({ asyncUtilTimeout: 5_000 })`을 두고, 테스트마다 끝에서 `vi.restoreAllMocks()` 다음에 `vi.useRealTimers()`를 부른다(가짜 타이머를 켠 채 끝나면 다음 테스트의 시간이 흐르지 않는다).
- `fixtures/`: `meta.ts`(`META`: `sim-live`·`sim`·`live`·`build_id: 'test'`. `contract_version`은 글자로 적지 않고 `sse_contract.json`의 최상위 값을 읽는다 — 계약이 오를 때마다 `hello`와 어긋나 잠금 배너가 뜨지 않게, `SESSION`), `frames.ts`(`contract` = `api/fixtures/sse_contract.json`을 `import.meta.glob(…, { eager: true, import: 'default' })`로 읽은 것 — JSON 모듈 import 옵션에 기대지 않는다, `frameData(name)`, `helloOf(over)`, `tickOf(over)`, `eventOf(n, over)`), `entities.ts`(`aControlState`, `aTickTrader`, `anApproval`, `aCommandOut`, `anEvent`, `aQuoteOut`, `anInstrument`, `aPosition`, `anIntent`, `anOrder`, `aFill`, `aRun`, `aRiskStatus`, `aRuntimeSetting` — 전부 `(over?: Partial<T>) => T`이고 기본값은 `satisfies Schemas['…']`로 스키마에 묶는다. `aRuntimeSetting`은 core `RUNTIME_SETTING_SPECS`의 `APPROVAL_MODE` 그대로다(`label_ko` `진입 승인 방식`, `kind` `enum`, `looser_is` `custom` — 스키마에서는 문자열이라 타입 검사가 잡지 못한다). 날짜는 2026-12-23, 종목 코드는 여섯 자리 숫자의 가짜 값). 기능 패키지는 자기 화면 전용 표본을 `features/<name>/fixtures.ts`에 둔다.

`architecture.test.ts`(소스는 `import.meta.glob('../**/*.{ts,tsx,css}', { query: '?raw', import: 'default', eager: true })`로, `index.html`과 `package.json`도 같은 방식의 glob으로 읽는다. "테스트 면제"는 `*.test.ts(x)`와 `test/**`):

| id | 검사 | 테스트 면제 |
|---|---|---|
| A1 | `fetch(`는 `api/client.ts`에만 | 예 |
| A2 | import 방향이 2.1절 표와 같다(상대 경로를 풀어 층을 판정) | 예 |
| A3 | `new EventSource`는 `sse/controller.ts`에만 | 예 |
| A4 | `Date.now(`·`new Date(`는 `lib/clock.ts`·`lib/time.ts`에만 | 예 |
| A5 | `features/<a>/**`가 `features/<b>/**`를 import하지 않는다. `features/*/index.tsx`를 import하는 파일은 `router.tsx`와 `app/AppShell.tsx`뿐이고 동적 `import()`다 | 자기 폴더의 테스트만 |
| A6 | `dangerouslySetInnerHTML`, `innerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function(` 0건 | 아니오 |
| A7 | 아키텍처 2.3절 W-1의 정규식 두 개가 `web/src` 전체(생성물·픽스처 포함)에서 0건 | 아니오 |
| A8 | 16진 색 리터럴은 `index.css`와 `charts/cssVar.ts`에만 | 예 |
| A9 | `localStorage`, `sessionStorage`, `document.cookie` 0건 | 예 |
| A10 | `setQueryData(`는 `auth/session.ts`에만, `onMutate` 0건(낙관적 갱신 금지) | 예 |
| A11 | `index.html`에 `<style`·`style=`·인라인 스크립트 없음, 소스에 `createElement('style')` 0건, `attributionLogo: true` 0건 | 아니오 |
| A12 | `package.json`의 `dependencies`·`devDependencies` 이름 집합이 3.2절과 같다 | — |

### 3.10 `app/**` — 셸 (2단계)

```ts
export function AppShell(): JSX.Element         // app/AppShell.tsx
export function ModeBanner(): JSX.Element       // 나머지는 파일 이름과 같은 컴포넌트, 인자 없음
```

배치(1280px 이상을 기준으로 하고, 1024px 미만에서는 `NavRail`이 상태 줄 아래의 가로 한 줄이 된다. 390px까지 가로로 넘치지 않는다): 맨 위 `ModeBanner`(전폭) → `StatusBar`(전폭) → 왼쪽 `NavRail`(200px) + 오른쪽 `<main id="main" tabIndex={-1}>`(`<Outlet/>`. 화면 청크를 받는 동안에는 라우터가 이전 화면을 유지하므로 `useNavigation().state === 'loading'`이면 `aria-busy`와 가는 진행 줄만 보인다). `Banners`와 `VersionSkewBanner`는 자리를 차지하고 **`<main>`만 스크롤한다**(긴급 정지 버튼이 화면 밖으로 밀리지 않는다). `<main>`에는 `relative`를 준다: 없으면 안쪽의 숨긴 글자(`sr-only`, `position: absolute`)가 `<main>`을 빠져나가 문서 전체가 따로 스크롤된다. 위에 겹치는 것은 `Toaster`와 지연 로드한 `ApprovalTray`(`React.lazy` + `<Suspense fallback={null}>`, 자기 오류 경계 `TrayBoundary`)다. 첫 요소는 건너뛰기 링크(`본문으로 건너뛰기` → `#main`). `?view=present`이면 7절대로 `<main>`만 그린다.

`AppShell`의 effect(마운트 1회, StrictMode 이중 실행에 안전): `startStream(queryClient, { onSessionExpired: () => signOutLocal(queryClient, 'expired') })`, 정리에서 `stopStream()`. 셸의 조회: `q.control.state()`, `q.approvals.list('pending', null)`, `q.risk.status()`(카나리 표시용).

| 컴포넌트 | 그리는 것 | 데이터 | `data-testid` |
|---|---|---|---|
| `ModeBanner` | `프로필 <profile>` · 환경 · 모드 문구(아래 표) · 카나리 칩 | `getBootMeta()`, `q.risk.status().canary` | `mode-banner` |
| `StatusBar` | ① 거래 상태 배지 + 첫 사유 라벨(+`외 n건`) → `/risk` 링크 ② trader 칩 ③ 장 단계 ④ 서버 시계 ⑤ 스트림 칩 ⑥ 승인 대기 버튼 ⑦ `일시정지` ⑧ `긴급 정지` ⑨ `UserMenu` | ①: `q.control.state()` ②~④: `lib/runtime`·`lib/clock` ⑤: `runtime.stream` ⑥: 대기 승인 수 | `state-badge`, `trader-chip`, `phase-chip`, `server-clock`, `stream-chip`, `approval-count`, `btn-pause`, `btn-kill` |
| `NavRail` | `NAV_ITEMS`의 `NavLink`(`aria-current="page"`), 아래에 `build_id` 앞 7자 | `nav.ts`, 메타 | `nav-<name>` |
| `Banners` | 아래 배너 표 | `lib/runtime`, 세션 | 표 참조 |
| `VersionSkewBanner` | `lock`이 있으면 전폭 고정 배너 + `새로 고침` 버튼(`location.reload()`) | `runtime.lock` | `banner-lock` |
| `Toaster` | `useToasts()`의 최근 `TOAST_MAX_VISIBLE`개. `sticky`가 아니면 `TOAST_INFO_MS`(tone이 `warning`이면 `TOAST_WARN_MS`) 뒤에 닫는다 | `lib/toast` | `toast` |
| `UserMenu` | 사용자 이름, `밝은 화면`·`어두운 화면` 전환(`app/theme.ts`. 메모리에만 둔다. 바꾸면 화면을 새로 마운트한다 — 캔버스 차트는 만들어질 때의 색으로 남는다), `로그아웃` | 세션 | `btn-logout` |
| `RouteError` | 경로 오류 경계. 청크 로드 실패(`Failed to fetch dynamically imported module` 등)면 `새 버전이 배포됐을 수 있습니다` + 새로 고침, 그 밖은 `ErrorPanel` | `useRouteError()` | `route-error` |
| `NotFound` | `없는 경로입니다` + 개요 링크 | — | `page-not-found` |

모드 문구(`lib/labels.ts`의 `modeOf(meta)`. 기능 폴더도 이것을 쓴다. 환경 × 모드. 색은 톤 — 5.1절. 메타가 표에 없는 조합이면 `critical` 톤으로 값 그대로 보인다):

| `env` / `trading_mode` | 문구 | 톤 |
|---|---|---|
| `sim` / 무엇이든 | `시뮬레이터 · 가상 시장 — 키움에 연결하지 않습니다` | neutral |
| `mock` / `paper` | `모의투자 시세 · 주문 미전송 — 의도만 기록합니다` | neutral |
| `mock` / `live` | `모의투자 · 주문 전송 — 키움 모의투자 서버로 주문이 나갑니다` | info |
| `prod` / `paper` | `실전 시세 · 주문 미전송 — 실제 주문은 나가지 않습니다` | warning |
| `prod` / `live` | `실전투자 · 실제 주문 — 실제 자금이 거래됩니다` | critical |

카나리 칩: `canary`가 객체이고 `active === true`면 `카나리 단계(소량 주문)`, `active === false`면 칩 없음, 그 밖의 모양(`null` 제외)이면 `카나리: 확인 필요`(→ `/risk`) [A-RK-1].

`StatusBar` 세부:

1. 거래 상태 배지: `control.state`가 `null`(새 원장)이면 `상태 없음`(neutral). 톤은 8.2절 `TRADING_STATE_TONE`. 조회가 실패했거나 아직 없으면 `runtime.tradingState`(틱)로 그리고 `확인 중` 표시를 붙인다. 상태가 `HALTED`·`KILLED`로 바뀌는 순간 `role="alert"` 영역에 `거래 상태: <라벨>`을 한 번 낭독시킨다.
2. trader 칩: `isTraderResponding`이면 `트레이더 <COMPONENT_STATUS_LABEL>`(`정상` good, `저하` warning, `시작 중` info), 아니고 `detail === 'sim_finished'`면 `시뮬레이션 종료`(neutral), 그 밖은 `트레이더 응답 없음`(critical, `age_s`가 있으면 `n초`). 첫 틱 전에는 `트레이더 확인 중`(neutral).
3. 장 단계: `SESSION_PHASE_LABEL[phase]`, `null`이면 `캘린더 없음`(serious).
4. 서버 시계: `fmtDate(tradeDate)` + `fmtTime(nowMs)`. `clockKind !== 'system'`이면 `가상`/`배속 ×n`(`clockSpeed`) 꼬리표. 스트림이 `live`가 아니면 흐리게 하고 `지연`을 붙인다. 첫 틱 전에는 `--:--:--`.
5. 스트림 칩: `live` → `실시간`(good) / `connecting` → `연결 중` / `recovering`·`backoff` → `재연결 중`(warning) / `capped` → `연결 한도`(serious) / 그 밖 → `끊김`.
6. 승인 대기 버튼: `승인 n`(n > 0이면 warning 톤, 가장 급한 건의 `remaining_s <= APPROVAL_URGENT_S`면 critical). 누르면 `setApprovalTrayOpen(true)`.
7. `일시정지` = `<CommandButton type="trading.pause" …>`(확인 없음, 한 번 클릭), `긴급 정지` = `<CommandButton type="trading.kill" variant="danger" …>`(확인 1회, 4.9절). 활성 규칙: 상태 조회가 **성공했고** `allowed_actions`에 없을 때만 끈다(이미 `KILLED`면 `긴급 정지됨`). 조회가 없거나 실패하면 켜 둔다 — trader가 죽어 있어도 kill·pause는 접수된다(F54). `lock`이 걸려 있으면 4.8절대로 꺼진다.

배너(위에서부터 이 순서, 전부 `<Banner>`):

| 조건 | 문구 | 톤·역할 | `data-testid` |
|---|---|---|---|
| `runtime.simFinished` | `시뮬레이션이 끝났습니다 — 화면은 마지막 상태를 보여 줍니다` | neutral, `status` | `banner-sim-finished` |
| `simFinished`가 아니고 `isTraderResponding`이 거짓이다(틱 기준. 첫 틱 전에는 띄우지 않는다) | `트레이더 응답 없음 — 일시정지·긴급 정지는 대기열에 들어가고, 재개·초기화·설정 변경·판단 실행은 받을 수 없습니다` | critical, `alert` | `banner-trader-down` |
| 스트림이 `SSE_DOWN_BANNER_AFTER_MS` 넘게 `live`가 아니다(`capped`·`expired` 제외) | `실시간 연결이 끊겼습니다 — 화면은 주기적으로 새로 고쳐집니다` + `다시 연결`(`reconnectStream()`) | warning, `alert` | `banner-stream-down` |
| `capped` | `실시간 연결 수가 한도를 넘었습니다 — 다른 탭을 닫고 다시 연결하세요` + `다시 연결` | serious, `alert` | `banner-stream-capped` |
| 세션 만료까지 `SESSION_EXPIRY_WARN_S` 이하(`expires_at − wallNowMs()`) | `세션이 n분 뒤 만료됩니다 — 만료되면 다시 로그인해야 합니다` | warning, `status` | `banner-session-expiry` |

경과 판단은 `setTimeout`으로 한다. 스트림은 처음 끊긴 때부터 잰다(재시도하는 동안 `backoff`와 `connecting`이 번갈아 와도 다시 걸지 않는다 — 다시 걸면 오래 끊겨 있어도 배너가 뜨지 않는다). 세션 만료는 길어도 1분마다 벽시계를 다시 본다(노트북이 잠들면 타이머도 멈춘다). 토스트·배너의 문구는 전부 이 절과 4·8절의 표에서 온다.

## 4. W1-08 — 웹 기반 B (`sse/**`, `commands/**`)

### 4.1 파일

| 파일 | 내용 | 절 |
|---|---|---|
| `sse/frames.ts` | 프레임 타입 별칭, 위치 파싱 | 4.2 |
| `sse/controller.ts` | 스트림 컨트롤러(프레임워크 없는 상태 기계). `new EventSource`가 있는 유일한 파일 | 4.3 |
| `sse/dispatch.ts`, `sse/index.ts` | 컨트롤러 → 저장소·캐시 배선, 탭당 하나의 인스턴스 | 4.4 |
| `sse/topics.ts` | 토픽 → 조회 키 표 | 4.5 |
| `sse/activity.ts`, `sse/quotes.ts` | 실시간 이벤트 버퍼, 시세 저장소 | 4.6 |
| `commands/catalogue.ts` | 명령 21종의 경로·확인 수준·타입·무효화 키 | 4.7 |
| `commands/submit.ts`, `commands/useCommand.ts` | 제출·추적·수명주기 훅 | 4.8 |
| `commands/CommandDialog.tsx`, `CommandButton.tsx`, `commands/index.ts` | 확인 대화상자와 버튼(기능 패키지가 쓰는 유일한 명령 UI) | 4.9 |

### 4.2 `sse/frames.ts`

```ts
export type EventOut = Schemas['EventOut'];   export type HelloFrame = Schemas['HelloFrame']
export type TickFrame = Schemas['TickFrame']; export type QuoteFrame = Schemas['QuoteFrame']; export type QuoteItem = Schemas['QuoteItem']
export type ResetFrame = Schemas['ResetFrame']; export type ByeFrame = Schemas['ByeFrame']
export interface StreamPosition { epoch: string; n: number }
export function parsePosition(id: string | null | undefined): StreamPosition | null   // ^([0-9a-f]{8})-([0-9]{1,18})$
export function formatPosition(p: StreamPosition): string                              // `${epoch}-${n}`
export function parseData<T>(raw: string): T | null                                    // JSON.parse 실패 → null
```

### 4.3 `sse/controller.ts` — 상태 기계

```ts
export interface EventSourceLike { readonly readyState: number; addEventListener(type: string, fn: (ev: MessageEvent) => void): void; close(): void }
export interface StreamHandlers {
  onPhase(phase: StreamPhase, attempt: number): void
  onHello(f: HelloFrame): void
  onTick(f: TickFrame): void
  onQuote(f: QuoteFrame): void
  onEvent(e: EventOut, ctx: { replay: boolean }): void
  resetCaches(reason: ResetFrame['reason'] | 'local'): void    // 캐시를 버리고 다시 읽는다
  invalidateAll(): void                                        // 캐시는 두고 전부 무효화(틈을 메운다)
  onSessionExpired(): void
}
export interface StreamDeps {
  url: string                                                  // `${API_BASE}/api/stream`
  createSource?(url: string): EventSourceLike                  // 기본 (u) => new EventSource(u)
  probeReady(): Promise<boolean>
  random?(): number                                            // 기본 Math.random (테스트는 () => 0.5)
  initialPosition?: StreamPosition | null                      // 테스트용
}
export interface StreamController { start(): void; stop(): void; reconnectNow(): void; phase(): StreamPhase; position(): StreamPosition | null }
export function createStreamController(handlers: StreamHandlers, deps: StreamDeps): StreamController
```

내부 상태: `phase`, `source`, `pos`(마지막으로 받아들인 위치), `attempt`(백오프 단계), `hello`(마지막 hello), `verdict: 'none' | 'gap' | 'reset'`(hello 뒤 첫 프레임에서 집행할 판정), `replayUntil: number | null`, `tooSlowRecently: boolean`, 타이머 둘(워치독, 재시도), `gen`(소스 세대 번호 — 닫힌 소스의 늦은 이벤트와 늦게 끝난 `probeReady`를 버리는 데 쓴다). 타이머는 `setTimeout`·`clearTimeout`을 직접 쓴다(테스트는 vitest 가짜 타이머).

절차:

- `open()`: `url = deps.url + (pos ? '?last_event_id=' + formatPosition(pos) : '')` → `source = createSource(url)` → `open`·`error`·`message`·`hello`·`tick`·`quote`·`reset`·`bye` 리스너 등록 → 워치독 시작(`SSE_WATCHDOG_MS`) → `phase = connecting`. **새 `EventSource`는 `Last-Event-ID` 헤더를 보내지 않으므로 수동 재연결은 언제나 질의로 위치를 싣는다**(브라우저 자동 재연결은 같은 URL에 헤더를 더하고, 서버는 헤더를 우선한다).
- `closeSource()`: `gen += 1`, `source.close()`, `source = null`, 워치독 해제.
- `scheduleReconnect()`: `delay = SSE_BACKOFF_STEPS_MS[min(attempt, 마지막)] × (1 + SSE_BACKOFF_JITTER × (2 × random() − 1))`, `attempt += 1`, `phase = backoff`, 재시도 타이머.
- 재시도 타이머가 울리면: `ok = await probeReady()`(그 사이 `gen`이나 `phase`가 바뀌었으면 버린다). `ok`면 `open()`, 아니면 `scheduleReconnect()`. `/readyz`를 먼저 보는 이유: 종료 중(503 `shutting_down`)이거나 죽은 서버에 스트림을 열어 봐야 소용이 없다(`bye {shutdown}` 뒤의 "간격을 두고 `/readyz` 확인 후 재연결").
- 프레임 공통: 세대가 다른 소스의 이벤트는 버린다 → 워치독을 다시 건다 → `hello`가 아니면 보류 판정을 집행한다(아래 3).

전이표(적히지 않은 조합은 무시한다):

| 상태 | 입력 | 동작 | 다음 |
|---|---|---|---|
| `idle`, `stopped`, `expired` | `start()` | `attempt = 0`, `open()` | `connecting` |
| 모두 | `stop()` | `closeSource()`, 타이머 해제(`pos`는 유지) | `stopped` |
| `connecting`, `recovering`, `live` | `hello` | hello 처리(아래 1), `attempt = 0` | `live` |
| `connecting`, `live` | `error`, `readyState === 0` | 없음(브라우저가 스스로 다시 붙는다. 워치독은 계속 돈다) | `recovering` |
| `connecting`, `recovering`, `live` | `error`, `readyState === 2` | `closeSource()`, `scheduleReconnect()` | `backoff` |
| `connecting`, `recovering`, `live` | 워치독 만료 | `closeSource()`, `scheduleReconnect()` | `backoff` |
| `live` | `tick` / `quote` | `onTick` / `onQuote` | `live` |
| `live` | `message`(영속 이벤트) | 이벤트 처리(아래 2) | `live` |
| `live` | `reset` | reset 처리(아래 4) | `live` |
| `connecting`, `recovering` | `open` | 없음(`hello`가 와야 `live`다. 워치독은 계속 돈다) | 그대로 |
| `connecting`, `recovering` | `tick`·`quote`·`message`·`reset` | 버린다(hello가 언제나 첫 프레임이다) | 그대로 |
| `connecting`, `recovering`, `live` | `bye {shutdown}` | `closeSource()`, `scheduleReconnect()` | `backoff` |
| 〃 | `bye {too_slow}`, `tooSlowRecently`가 거짓 | `closeSource()`, `tooSlowRecently = true`(`SSE_TOO_SLOW_WINDOW_MS` 뒤 해제), 즉시 `open()` | `connecting` |
| 〃 | `bye {too_slow}`, 참 | `closeSource()`, `scheduleReconnect()` | `backoff` |
| 〃 | `bye {session_expired}` | `closeSource()`, `onSessionExpired()` | `expired` |
| 〃 | `bye {too_many_streams}` | `closeSource()`(자동 재시도 없음) | `capped` |
| `backoff` | 재시도 타이머 | 위 절차 | `connecting` 또는 `backoff` |
| `backoff`, `capped` | `reconnectNow()` | 타이머 해제, `attempt = 0`, `open()` | `connecting` |

`bye` 핸들러는 **같은 호출 안에서** `source.close()`를 부른다(부르지 않으면 브라우저가 계속 다시 붙는다). 모든 상태 변경은 `handlers.onPhase(phase, attempt)`를 부른다.

1. **hello 처리**: `handlers.onHello(h)`. 판정: (가) `pos`가 없다 → `pos = {h.stream_epoch, h.last_event_id}`, `verdict = none`. (나) `h.stream_epoch != pos.epoch` 또는 `h.last_event_id < pos.n` → `verdict = reset`. (다) 같은 epoch이고 `h.replay_count == 0`이고 `h.last_event_id > pos.n` → `verdict = gap`(위치를 싣지 못한 자동 재연결 — 한 번도 id를 받지 못한 소스 — 에서 이벤트를 놓쳤다). (라) 그 밖 → `none`. `replayUntil = h.replay_count > 0 ? h.last_event_id : null`.
2. **영속 이벤트**: `p = parsePosition(ev.lastEventId)`, `e = parseData(ev.data)`. 둘 중 하나가 `null`이면 버린다(`console.warn` 1회). `p.epoch == pos.epoch`이고 `p.n <= pos.n`이면 중복이므로 버린다. `pos = p`. `replay = replayUntil != null && p.n <= replayUntil`. `handlers.onEvent(e, { replay })`. `p.n >= replayUntil`이면 `replayUntil = null`.
3. **보류 판정 집행**(hello 뒤 첫 프레임, 그 프레임이 `reset`이면 건너뛴다): `reset` → `pos = {hello.stream_epoch, hello.last_event_id}`, `resetCaches('local')`. `gap` → `pos = {…같은 값}`, `invalidateAll()`. 집행 뒤 `verdict = none`. (서버가 `reset`을 보내는 경우와 겹쳐 두 번 다시 읽지 않으려고 한 프레임 미룬다. 틱이 1초마다 오므로 지연은 1초 이하다.)
4. **reset 처리**: `verdict = none`, `pos = {f.stream_epoch, f.last_event_id}`, `replayUntil = null`, `resetCaches(f.reason)`. 연결은 그대로 이어 쓴다.

동시성: 전부 한 스레드의 이벤트 핸들러다. 재진입은 `gen` 비교로 막는다. `start()`·`stop()`은 멱등이고 StrictMode의 시작 → 정지 → 시작에 안전하다.

### 4.4 `sse/dispatch.ts`, `sse/index.ts` — 배선

```ts
// sse/dispatch.ts
export function createDispatcher(qc: QueryClient, opts: { onSessionExpired(): void }): StreamHandlers
// sse/index.ts — 공개 진입점
export function startStream(qc: QueryClient, opts: { onSessionExpired(): void }): void   // 처음 부를 때 컨트롤러를 만든다. 이미 돌고 있으면 무시
export function stopStream(): void
export function reconnectStream(): void
export { useLiveEvents } from './activity.ts'
export { useQuote, mergeQuote, type LiveQuote } from './quotes.ts'
export { TOPICS, type Topic } from './topics.ts'
```

`createDispatcher`의 핸들러(`P` = `(query) => query.queryKey[0] !== 'auth' && query.queryKey[0] !== 'meta'`):

| 핸들러 | 동작 |
|---|---|
| `onPhase` | `setStreamPhase(phase, attempt)`. 직전이 `live`이고 지금이 아니면 `qc.invalidateQueries({ predicate: fast 등급 })`(3.5절). `stopped`면 `clearQuotes()` |
| `onHello` | `m = getBootMeta()`. `build_id` 또는 `contract_version`이 다르면 `setLock('version_skew')`(규칙 7). 아니고 `profile`·`env`·`trading_mode` 중 하나가 다르면 `setLock('profile_mismatch')` |
| `onTick` | `applyTick(t)`, `applyTickStatus(t)`. `t.trading_state`가 있고 캐시의 `qk.control.state` 데이터의 `version`과 다르면 그 키를 무효화한다(이벤트를 기다리지 않고 상태 변화를 따라간다) |
| `onQuote` | `applyQuotes(f.quotes)` |
| `onEvent` | ① `pushLiveEvent(e)` ② 토픽을 묶음에 넣는다(아래) ③ `e.type === 'system.sim_finished'`면 `markSimFinished()` ④ `replay`가 아니고 `severity`가 `warning`·`error`·`critical`이면 `pushToast({ tone: warning→'warning' / error→'serious' / critical→'critical', title: e.summary_ko, collapseKey: e.type, link: TOAST_LINK[e.topic] })`. `approval.requested`는 `info` 토스트(`collapseKey: 'approval.requested'`) |
| `resetCaches` | `clearLiveEvents()`, `clearQuotes()`(가상 시계의 날을 다시 돌리면 옛 시세의 시각이 더 늦어 새 값을 이긴다), 묶음 비움, `qc.resetQueries({ predicate: P })`, 토스트 `서버와 다시 동기화했습니다`(info, `collapseKey: 'stream.reset'`) |
| `invalidateAll` | `qc.invalidateQueries({ predicate: P })` |
| `onSessionExpired` | `opts.onSessionExpired()` |

토픽 묶음(캐시는 이벤트 내용으로 고치지 않고 **무효화만** 한다 — 아키텍처 13.4절 7): 첫 토픽이 들어오면 타이머를 건다(`getServerClock().clockKind`가 `system`이 아니면 `SSE_INVALIDATE_WINDOW_FAST_MS`, 아니면 `SSE_INVALIDATE_WINDOW_MS`). 타이머가 울리면 모인 토픽으로 `keysForTopics`를 구해 접두사마다 `qc.invalidateQueries({ queryKey })`를 부르고 비운다(타이머는 이벤트가 더 와도 미루지 않는다 — 최대 지연이 창 하나다). 활성 조회만 다시 읽고 나머지는 stale 표시만 된다.

`TOAST_LINK`: `order`·`intent`·`fill` → `/orders`, `risk`·`trading`·`approval` → `/risk`, `reconcile` → `/system?tab=reconcile`, `broker`·`conformance` → `/system?tab=broker`, `market` → `/market`, 그 밖 → `/activity`(`label`은 `자세히`).

### 4.5 `sse/topics.ts` — 토픽 → 무효화 표

```ts
export const TOPICS = ['system','trading','command','scheduler','market','agent','risk','approval','intent','order','fill','position','account','reconcile','broker','security','notify','report','conformance'] as const   // core events.TOPICS와 같다(19개)
export type Topic = (typeof TOPICS)[number]
export const TOPIC_KEYS: Record<Topic, readonly (readonly unknown[])[]>
export function keysForTopics(topics: Iterable<string>): (readonly unknown[])[]   // 합집합, 중복 제거. 모르는 토픽이 하나라도 있으면 [[]](전부)
```

| 토픽 | 무효화하는 키 접두사 |
|---|---|
| `system` | `['system','status']`, `['system','config']`, `['system','backups']`, `['control']`, `['overview']` |
| `trading` | `['control']`, `['risk','status']`, `['settings']`, `['overview']` |
| `command` | `['commands']`, `['audit']` |
| `scheduler` | `['system','jobs']`, `['system','job-runs']` |
| `market` | `['market']`, `['overview']`, `['system','status']` |
| `agent` | `['runs']`, `['llm']`, `['overview']`, `['market','markers']` |
| `risk` | `['risk']`, `['positions']`, `['market','instrument']` |
| `approval` | `['approvals']`, `['intents']`, `['runs']`, `['overview']`, `['risk','status']` |
| `intent` | `['intents']`, `['runs']`, `['positions','detail']` |
| `order` | `['orders']`, `['intents']`, `['positions']`, `['overview']`, `['risk','status']` |
| `fill` | `['fills']`, `['orders']`, `['intents']`, `['positions']`, `['overview']`, `['risk','status']`, `['market','markers']` |
| `position` | `['positions']`, `['overview']`, `['risk','status']` |
| `account` | `['overview']`, `['equity']`, `['risk','status']` |
| `reconcile` | `['system','reconcile-runs']`, `['system','reconcile-diffs']`, `['overview']`, `['risk','blocks']` |
| `broker` | `['system','broker-calls']`, `['system','status']`, `['system','wire-assumptions']` |
| `security` | `['audit']` |
| `notify` | `['notifications']` |
| `report` | `['reports']`, `['artifacts']`, `['performance']` |
| `conformance` | `['system','conformance']`, `['system','wire-assumptions']`, `['artifacts']` |

아키텍처 13.5절 표의 화면별 토픽은 이 표의 부분집합이다(테스트 `topics_cover_architecture_table`이 화면 → 키 → 토픽 대응을 고정한다). `['events']`는 어떤 토픽으로도 무효화하지 않는다 — `/activity`는 실시간 버퍼를 목록 앞에 덧붙인다(6.11절). `['notifications']`는 `notify.dropped` 말고는 이벤트가 없어 폴링(normal)이 주 경로다.

### 4.6 `sse/activity.ts`, `sse/quotes.ts`

```ts
// sse/activity.ts
export function pushLiveEvent(e: EventOut): void          // 앞에 넣고 ACTIVITY_BUFFER_SIZE로 자른다(같은 id는 넣지 않는다)
export function clearLiveEvents(): void
export function useLiveEvents(): readonly EventOut[]      // 최신 먼저. 구독자 통지는 SSE_INVALIDATE_WINDOW_MS로 묶는다
// sse/quotes.ts
export function applyQuotes(items: readonly QuoteItem[]): void     // 종목별 최신값. 바뀐 종목의 구독자만 깨운다
export function clearQuotes(): void
export function useQuote(symbol: string | null): QuoteItem | undefined
export interface LiveQuote { last: number | null; changePct: Dec | null; volume: number | null; at: IsoInstant | null; stale: boolean; source: 'stream' | 'rest' | 'none' }
export function mergeQuote(rest: Schemas['QuoteOut'] | null, live: QuoteItem | undefined, streamLive: boolean): LiveQuote
```

`mergeQuote`: `live`가 있고 `rest`가 없거나 `live.at >= rest.at`이면 스트림 값, 아니면 조회 값(둘 다 없으면 `source: 'none'`, 값은 `null`, `stale: true`). `stale` = 고른 쪽의 `stale` 또는 (스트림 값인데 `streamLive`가 거짓) 또는 (`live.at`과 `rest.at`이 같은 순간인데 `rest.stale`). 마지막 조건의 까닭: 서버는 시세가 낡았다는 것을 한 번만 알리고, 재연결하는 사이의 `quote` 프레임은 다시 오지 않는다. `quote` 프레임은 손실 허용이라 조회 캐시에 넣지 않는다. `bid1`·`ask1`은 화면에 쓰지 않는다(지금은 언제나 `null`).

### 4.7 `commands/catalogue.ts`

```ts
export type CommandType = keyof CommandIO
export type ConfirmLevel = 'none' | 'confirm' | 'type_profile'
export interface CommandDef {
  type: CommandType; path: keyof paths; label: string
  confirm: ConfirmLevel; riskIncreasing: boolean; longRunning: boolean
  version: 'trading' | 'setting' | null          // expect.version에 넣을 버전의 출처
  invalidates: readonly (readonly unknown[])[]   // 종료 상태에서 무효화할 키 접두사(언제나 ['commands'] 포함)
}
export const COMMANDS: { readonly [T in CommandType]: CommandDef }
export interface CommandIO { /* 아래 표: 명령마다 { path; body; result } */ }
export interface CommandInput<T extends CommandType> { path: CommandIO[T]['path']; body: CommandIO[T]['body']; expectVersion?: number }
export interface ResultSummary { text: string; link?: { label: string; to: string }; attention?: boolean }   // attention: 처리됐지만 바란 일이 일어나지 않았거나 덜 됐다(아래 표)
export function summarizeResult<T extends CommandType>(type: T, result: CommandIO[T]['result']): ResultSummary
```

`confirm`·`riskIncreasing`·`longRunning`은 core `COMMAND_CATALOGUE`의 `confirm`·`risk_increasing`·`long_running`을 **그대로** 옮긴 값이다(화면이 규칙을 새로 만들지 않는다). `body`는 `api.md` 3.2절의 본문 모델에서 `expect`와 `confirm_profile`을 뺀 것(`Schemas['…In']`에서 `Omit`)이고, `result`는 core 결과 모델을 손으로 옮긴 타입이다(enum은 `Schemas['…']`).

| `type` | `POST` 경로(`path` 매개변수) | `body`(`expect` 외) | 버전 | 확인 | 라벨 | `result` | 무효화 |
|---|---|---|---|---|---|---|---|
| `trading.kill` | `/api/control/kill` | `reason_text?` | — | confirm | 긴급 정지 | `{ state; cancel_requested: number; cancel_confirmed: number; cancel_pending?: number; orders_left?: number; deferred?: boolean }` | `control`, `orders`, `intents`, `overview`, `risk` |
| `trading.pause` | `/api/control/pause` | `reason_text?` | — | none | 일시정지 | `{ state }` | `control`, `overview` |
| `trading.resume` | `/api/control/resume` | — | trading | type_profile | 거래 재개 | `{ state }` | `control`, `overview` |
| `trading.reset` | `/api/control/reset` | `ack_reasons` | trading | type_profile | 상태 초기화 | `{ state }` | `control`, `overview` |
| `trading.flatten` | `/api/control/flatten` | `scope`, `symbol?` | — | confirm | 전량 청산 | `{ intent_ids: string[]; skipped?: Record<string, string> }` | `intents`, `orders`, `positions`, `overview` |
| `order.cancel` | `/api/orders/{order_id}/cancel` | — | — | confirm | 주문 취소 | `{ action_state }` | `orders`, `intents` |
| `order.cancel_all` | `/api/orders/cancel-all` | `scope` | — | confirm | 미체결 일괄 취소 | `{ requested: number; confirmed: number }` | `orders`, `intents` |
| `order.manual_exit` | `/api/positions/{symbol}/exit` | `qty?`, `urgency` | — | confirm | 수동 청산 | `{ intent_id: string; state }` | `intents`, `orders`, `positions` |
| `order.resolve_unknown` | `/api/orders/{order_id}/resolve` | `action`, `broker_order_no?` | — | confirm | 미상 주문 해소 | `{ order_state }` | `orders`, `intents`, `positions`, `risk` |
| `approval.decide` | `/api/approvals/{approval_id}/decision` | `verdict`, `note?` | — | none | 승인 판정 | `{ status }` | `approvals`, `intents`, `runs`, `overview` |
| `agent.run_now` | `/api/agent/run-now` | — | — | none | 판단 즉시 실행 | `{ run_id: string }` | `runs`, `overview` |
| `settings.set` | `/api/settings/runtime/{key}` | `value` | setting | confirm(느슨해지면 type_profile) | 설정 변경 | `{ key: string; old: unknown; new: unknown }` | `settings`, `risk`, `control` |
| `calendar.set_day` | `/api/market/calendar/{date}` | `is_open`, `kind`, `open_time?`, `close_time?`, `note?` | — | confirm | 거래일 수정 | `{ date: string }` | `market`, `system` |
| `symbol.block` | `/api/risk/blocks` | `symbol`, `scope`, `note?` | — | none | 종목 차단 | `{ active: boolean }` | `risk`, `positions`, `market` |
| `symbol.unblock` | `/api/risk/blocks/{symbol}/clear` | `scope`, `note?` | — | none | 종목 차단 해제 | `{ active: boolean }` | `risk`, `positions`, `market` |
| `reconcile.run` | `/api/system/reconcile/run` | `scope` | — | none | 대사 실행 | `{ outcome; diffs: number }` | `system`, `positions`, `overview` |
| `reconcile.resolve_diff` | `/api/system/reconcile/diffs/{diff_id}/resolve` | `action`, `note?` | — | confirm | 대사 차이 해소 | `{ resolved: boolean }` | `system`, `positions`, `risk`, `overview` |
| `scheduler.run_job` | `/api/system/jobs/{job_id}/run` | — | — | none | 작업 수동 실행 | `{ run_key: string; status }` | `system` |
| `report.export` | `/api/reports/export` | `date_from`, `date_to` | — | none(장기 실행) | 리포트 내보내기 | `{ artifact_ids: number[] }` | `artifacts`, `reports` |
| `backup.run` | `/api/system/backups/run` | — | — | none(장기 실행) | 백업 실행 | `{ artifact_id: number }` | `system` |
| `notify.test` | `/api/system/notify-test` | — | — | none | 알림 시험 전송 | `{ notification_id: number }` | `notifications` |

`riskIncreasing`이 참인 명령: `trading.resume`, `trading.reset`, `agent.run_now`, `settings.set`. 확인 수준은 core `COMMAND_CATALOGUE.confirm`을 따르고 아키텍처 13.5절 규칙 4도 같다(`order.cancel = confirm`: 취소는 확인 1회, 입력은 없다). 비대칭의 뜻은 유지된다: 멈추는 쪽(일시정지·kill·취소·청산)은 입력 없이, 여는 쪽(재개·초기화·느슨해지는 설정)은 프로필 이름을 입력해야 나간다.

`cancel_pending`·`orders_left`·`deferred`·`skipped`(종목 → 사유 코드)는 계약 1.2.0에서 더해졌다. 그 전에 끝난 명령의 결과에는 없어 물음표이고, 없으면 0·0·`false`·빈 객체로 읽는다.

`summarizeResult`의 문구: kill `긴급 정지됨 — 취소 요청 n건, 확인 m건`(+ 아래 표) / pause·resume·reset `거래 상태: <라벨>` / flatten `청산 의도 n건 생성`(+ 아래 표) / cancel `취소 요청: <OrderActionState 라벨>` / cancel_all `취소 요청 n건, 확인 m건` / manual_exit `청산 의도 생성(<IntentState 라벨>)` + 링크 `/orders/<intent_id>` / resolve_unknown `주문 상태: <라벨>` / approval.decide `승인 상태: <라벨>` / run_now `실행을 시작했습니다` + 링크 `/decisions/<run_id>` / settings.set `<key>: <old> → <new>` / calendar `<date> 수정됨` / block·unblock `차단 활성`·`차단 해제됨` / reconcile.run `대사 결과: <라벨>, 차이 n건` / resolve_diff `해소됨`·`해소되지 않음` / run_job `작업 상태: <라벨>` / export `파일 n개 생성` + 링크 `/reports` / backup `백업 생성(#id)` / notify.test `알림을 큐에 넣었습니다(#id)`.

**`succeeded`는 "처리했다"는 뜻이지 "바란 대로 됐다"는 뜻이 아니다**(`ops.md` 7.2절은 아래의 모든 경우를 성공한 명령의 결과로 돌려준다). 그런 결과에는 `attention: true`를 주고, 토스트와 대화상자는 초록 대신 warning으로 그린다(4.8·4.9절).

| `type` | 뒤에 덧붙이는 글(맞는 것을 이 순서로) | `attention` |
|---|---|---|
| `trading.kill` | `cancel_pending > 0` → ` · 취소 대기 중 p건` / `deferred` → ` · 지금은 취소를 보낼 수 없어 미뤘습니다` / `orders_left > 0` → ` · 남은 주문 k건 — HTS에서 확인하고 취소하세요`(`deferred`인데 0이면 ` · 살아 있는 주문이 있는지 HTS에서 확인하세요` — 없는 것인지 원장을 읽지 못한 것인지 결과로는 구별되지 않는다) | `cancel_confirmed < cancel_requested`이거나 앞의 셋 가운데 하나라도 해당 |
| `trading.flatten` | `skipped`가 비어 있지 않으면 ` · m종목 건너뜀(<종목> <사유>, …)`. 사유는 `exitSkipReason(코드)`(8.2절) | `skipped`가 비어 있지 않다 |
| `order.cancel` | — | `action_state`가 `CONFIRMED`가 아니다 |
| `order.cancel_all` | — | `confirmed < requested` |
| `order.manual_exit` | — | `state`가 `APPROVED`·`SUBMITTING`·`SHADOWED`가 아니다(`DONE`도 그렇다: 체결인지 브로커의 거절인지 결과에 없다 — 13절 한계 1) |
| `symbol.unblock` | — | `active`가 참(다른 사유의 차단이 남았다) |
| `reconcile.run` | — | `outcome`이 `CLEAN`·`HEALED`가 아니다 |
| `reconcile.resolve_diff` | — | `resolved`가 거짓 |
| `scheduler.run_job` | — | `status`가 `ok`·`running`이 아니다 |
| 모든 명령 | 결과의 모양을 읽지 못하면 문구 전체가 `결과를 읽지 못했습니다`다. 예외를 내지 않는다(내면 대화상자가 보내는 중에 갇힌다) | 참 |

### 4.8 `commands/submit.ts`, `commands/useCommand.ts`

```ts
// submit.ts
export function submitCommand<T extends CommandType>(type: T, input: CommandInput<T>, opts: { idempotencyKey: string; confirmProfile?: string }): Promise<Schemas['CommandOut']>
export function trackCommand(commandId: number, onUpdate?: (c: Schemas['CommandOut']) => void): Promise<Schemas['CommandOut']>
export function isTerminal(status: Schemas['CommandStatus']): boolean      // succeeded | failed | rejected | expired
export type RefusalKind = 'locked' | 'session' | 'escalate' | 'refused' | 'unconfirmed'
export interface Refusal { kind: RefusalKind; message: string; fields: { loc: string; type: string }[]; error: ApiError | null }
export function classifyRefusal(e: unknown): Refusal
// useCommand.ts
export type CommandPhase = 'idle' | 'submitting' | 'queued' | 'running' | 'succeeded' | 'failed' | 'rejected' | 'expired'
export interface CommandState<T extends CommandType> {
  phase: CommandPhase; command: Schemas['CommandOut'] | null; result: CommandIO[T]['result'] | null
  refusal: Refusal | null            // HTTP 단계에서 거절됨(명령 행이 없다). phase는 idle
  unconfirmed: boolean               // 접수됐는지 모른다. retry()만 허용
}
export interface UseCommand<T extends CommandType> {
  state: CommandState<T>
  blocked: string | null             // 지금 보낼 수 없는 이유. null이면 보낼 수 있다
  submit(input: CommandInput<T>, confirmProfile?: string): Promise<CommandState<T>>
  retry(): Promise<CommandState<T>>  // 같은 키·같은 본문
  reset(): void                      // idle로, 새 키
}
export function useCommand<T extends CommandType>(type: T): UseCommand<T>
```

`submitCommand`:

1. `runtime.lock`이 있으면 `Error('locked')`를 던진다(호출 전에 `blocked`로 막히므로 방어용).
2. `expect = { profile: getBootMeta().profile }`. `COMMANDS[type].version`이 있으면 `expect.version = input.expectVersion`(없으면 프로그래밍 오류로 던진다).
3. 본문 = `{ expect, ...input.body }`. `confirmProfile`이 있고 그 명령의 본문 모델에 `confirm_profile` 칸이 있으면(`trading.resume`, `trading.reset`, `settings.set` 셋뿐) 그 칸을 더한다. 본문 모델은 모르는 칸을 422로 거절하므로 나머지 열여덟에는 싣지 않는다 — `level`로 수준만 올린 명령의 이름 대조는 대화상자가 한다.
4. `unwrap(api.POST(path, { params: { path: input.path, header: { 'Idempotency-Key': key } }, body }))`. 200(끝남)과 202(진행 중)는 같은 `CommandOut`이라 구분하지 않고 `status`만 본다 [A-API-3]. 경로가 명령마다 달라 이 한 줄의 인자만 `as never`로 넘긴다(공개 타입은 `CommandIO`가 지킨다).

`trackCommand`: `GET /api/commands/{id}?wait_ms=COMMAND_POLL_WAIT_MS`를 종료 상태가 올 때까지 되풀이한다(응답마다 `onUpdate`). `isRetryable` 오류면 `COMMAND_POLL_RETRY_MS` 뒤 다시, 그 밖의 오류는 던진다. 시작한 지 `COMMAND_TRACK_MAX_MS`가 지나면 `Error('track_timeout')`. 명령은 서버에서 반드시 끝난다(만료는 trader가 `expired`로 닫는다 — F55).

HTTP 거절의 분류(`classifyRefusal`. 문구의 뼈대는 8.3절 `API_ERROR_LABEL`):

| 응답 | 종류 | 훅의 처리 |
|---|---|---|
| 401 | `session` | 전역 핸들러가 로그인으로 보낸다 |
| 409 `expectation_failed` | `locked` | `setLock('profile_mismatch')`(다른 프로필의 탭 — F56) |
| 422, `fields`에 `loc = "body.confirm_profile"`·`type = "confirm_mismatch"` | `escalate` | 대화상자가 프로필 입력 수준으로 올라간다(이미 그 수준이면 `프로필 이름이 일치하지 않습니다`) |
| 그 밖의 422, 400, 404, 413, 415, 428 | `refused` | 문구 + `fields`. 새 키 |
| 409 `idempotency_key_reuse` | `refused` | `요청 키가 겹쳤습니다 — 다시 시도하세요`. 새 키(다시 보낸 요청이면 아래의 `retry` 규칙) |
| 403 `csrf_failed` | `refused` | `보안 토큰이 맞지 않습니다 — 다시 시도하세요` + `qc.refetchQueries({ queryKey: qk.auth.session })`(새 토큰) |
| 403 `origin_rejected` | `refused` | 문구 |
| 503 `trader_unavailable` | `refused` | `트레이더 응답 없음 — 위험을 늘리는 명령은 받을 수 없습니다`(F54) |
| 503 `ledger_unavailable`·`shutting_down`, 500, `network`, `invalid_response` | `unconfirmed` | **키와 본문을 그대로 둔다.** 자동 재시도는 없다(아키텍처 5.10절). 사용자가 `같은 요청 다시 보내기`를 누르면 같은 행으로 귀결된다(F49·F55) |

훅의 상태 기계:

| phase | 입력 | 다음 | 동작 |
|---|---|---|---|
| `idle` | `submit`(`blocked`가 null) | `submitting` | 본문을 고정하고 POST |
| `submitting` | `CommandOut.status`가 `pending` / `running` | `queued` / `running` | `trackCommand` 시작 |
| `submitting`, `queued`, `running` | 종료 상태 | `succeeded` · `failed` · `rejected` · `expired` | 마무리(아래) |
| `queued` | 추적 갱신 `running` | `running` | — |
| `submitting` | 거절 `refused`·`escalate`·`locked`·`session` | `idle` + `refusal` | `unconfirmed = false`, 새 키. `retry()`로 보낸 것이면 아래의 `retry` 규칙 |
| `submitting` | 거절 `unconfirmed` | `idle` + `refusal` | `unconfirmed = true`, 키·본문 유지 |
| `queued`, `running` | 추적 실패·시간 초과 | 그대로 + `refusal`(`결과 확인이 늦어지고 있습니다 — 활동 로그의 명령 이력에서 확인하세요`) | 추적 중단 |
| `idle`(unconfirmed) | `retry` | `submitting` | 같은 키·본문 |
| 종료 상태, `idle` | `reset` | `idle` | 새 키(`newIdempotencyKey()`) |

- `CommandStatus.pending`이 훅의 `queued`다. 그 밖의 이름은 같다.
- 마무리: `result = command.result`, `COMMANDS[type].invalidates`의 접두사를 무효화(상태는 서버가 확인한 값으로만 바뀐다), 토스트 — `succeeded`는 `<라벨> 완료` + `summarizeResult`(good. `attention`이면 `<라벨> — 결과를 확인하세요`이고 warning이며 사람이 닫을 때까지 남긴다. `retry()`로 보낸 것이 성공했으면 본문 끝에 ` — 앞서 보낸 요청의 결과일 수 있습니다`), `failed`·`rejected`·`expired`는 `<라벨> 실패: <COMMAND_ERROR_LABEL[error_code]>` + `error_message`(serious. `expired`는 `시간 안에 처리되지 않아 만료되었습니다`. `rejected`인데 `result.detail.why`가 글자면 ` (<exitSkipReason(why)>)`를 덧붙인다 — 이때의 `result`는 결과 모델이 아니라 `{"detail": …}` 또는 `null`이다(`api.md` 6.4절). 보호 청산이 이미 나가 있어 거절된 수동 청산(`이미 청산 중`)과 팔 수 없는 것을 운영자가 구별해야 한다). **마무리는 컴포넌트가 사라진 뒤에도 실행된다**(약속 사슬이 `QueryClient`와 토스트 저장소만 잡는다. `setState`는 마운트돼 있을 때만).
- `blocked`(위에서부터): `runtime.lock` → `서버 구성이 화면과 다릅니다 — 새로 고침하세요` / `riskIncreasing`이고 `runtime.trader`가 있는데 `isTraderAlive`가 거짓 → `starting`이면 `트레이더 시작 중`, `detail === 'sim_finished'`면 `시뮬레이션 종료`, 그 밖 `트레이더 응답 없음`(상태 줄과 같은 말) / 그 밖 `null`. 첫 틱 전(`trader === null`)에는 막지 않는다(서버가 판정한다).
- 키: 훅 인스턴스가 하나를 갖고 `reset()`과 위 표의 "새 키"에서만 바꾼다. 버튼은 첫 클릭부터 `phase != idle`이라 꺼지므로 같은 키로 두 번 나가지 않는다.
- **`retry`의 거절은 처음 요청의 결과가 아니다.** 서버는 세션, Origin, CSRF, `expect.profile`, 트레이더 가용을 검사한 뒤에야 그 키의 기록을 찾는다(`api.md` 6.4절). 다시 보낸 요청이 401, 403, 409 `expectation_failed`, 503 `trader_unavailable`로 거절되면 `refusal`만 바꾸고 `unconfirmed`와 키·본문은 그대로 둔다. 409 `idempotency_key_reuse`도 같다(그 키의 행이 이미 있다 = 처음 요청이 접수됐다). 그 밖의 거절(400, 404, 413, 415, 422, 428)은 본문이 같은 처음 요청도 거절했을 이유이므로 새 키로 시작한다. 앞의 것에 새 키를 주면 다음 클릭이 다른 명령이 되어 같은 청산이 두 번 나갈 수 있다. `blocked`면 `retry`도 보내지 않는다.
- 거절은 훅을 쓰는 화면이 그린다. 그 화면이 이미 사라졌거나 `reset()`으로 다음 시도를 보고 있으면 훅이 토스트 `<라벨>: <문구>`(serious. `unconfirmed`면 링크 `/activity?tab=commands`)로 알린다. `unconfirmed`가 아닌 `session` 거절은 알리지 않는다(이미 로그인 화면으로 가고 있다).
- 확인 수준이 `none`인 `CommandButton`은 거절을 그릴 자리가 없어 언제나 토스트로 알린다. `unconfirmed`인 동안 `input`의 내용이 보낸 것과 같을 때만 `같은 요청 다시 보내기`가 되고, 달라졌으면 다음 클릭은 새 키의 새 명령이다. `disabled`가 되면 그 요청을 잊는다 — 그래서 `disabled`는 "지금 상태에서는 할 수 없다"는 뜻으로만 쓰고 조회 중이라는 이유로 켜지 않는다. `blocked`로는 잊지 않는다.
- trader 쪽 거절(`rejected`)의 주요 사유: `expectation_failed`(버전이 바뀜 — 새 값을 읽어 다시), `state_forbidden`, `precondition_failed`(예: 이미 닫힌 승인 — F33), `market_closed`, `disabled`, `not_found`, `job_running`. 문구는 8.3절, 세부는 `error_message`.

### 4.9 `commands/CommandDialog.tsx`, `CommandButton.tsx`

```tsx
export interface CommandDialogProps<T extends CommandType> {
  type: T; open: boolean; onClose(): void
  input: CommandInput<T> | null          // null이면 제출 불가(양식 미완성)
  title?: string                         // 기본 COMMANDS[type].label
  lines?: readonly string[]              // 영향 설명
  level?: 'confirm' | 'type_profile'     // 올리는 쪽으로만(카탈로그보다 낮추지 못한다)
  danger?: boolean
  watch?: string | number | null         // 열린 뒤 이 값이 바뀌면 다시 확인시킨다(예: 상태 version)
  children?: ReactNode                   // 양식 필드
  onDone?(state: CommandState<T>): void  // 종료 상태에서 한 번
}
export function CommandDialog<T extends CommandType>(props: CommandDialogProps<T>): JSX.Element
export interface CommandButtonProps<T extends CommandType> {
  type: T; input: CommandInput<T> | (() => CommandInput<T>)
  label?: string; variant?: 'default' | 'primary' | 'danger' | 'ghost'; size?: 'sm' | 'md'
  lines?: readonly string[]; level?: 'confirm' | 'type_profile'; danger?: boolean; watch?: string | number | null
  disabled?: boolean; disabledReason?: string; ariaLabel?: string; testId?: string   // ariaLabel: 표의 행 버튼처럼 라벨만으로 대상을 알 수 없을 때(9절)
  onDone?(state: CommandState<T>): void
}
export function CommandButton<T extends CommandType>(props: CommandButtonProps<T>): JSX.Element
// commands/index.ts — 공개 진입점(기능 패키지는 이 파일만 import한다)
export { CommandButton, type CommandButtonProps } from './CommandButton.tsx'
export { CommandDialog, type CommandDialogProps } from './CommandDialog.tsx'
export { useCommand, type UseCommand, type CommandState, type CommandPhase } from './useCommand.ts'
export { COMMANDS, summarizeResult, type CommandType, type CommandInput, type CommandIO, type ConfirmLevel } from './catalogue.ts'
```

유효 수준 = `max(COMMANDS[type].confirm, level)`(`none < confirm < type_profile`).

| 유효 수준 | `CommandButton` | `CommandDialog` |
|---|---|---|
| `none` | 클릭 즉시 제출. 진행은 버튼의 `pending`, 결과는 토스트 | (양식이 있을 때만 쓴다) 주 버튼이 바로 제출 |
| `confirm` | 클릭 → 대화상자 | 제목, `lines`, 양식, `취소`(처음 포커스) / `<라벨>`(`danger`면 위험 버튼). 명령 자체가 취소인 `order.cancel`·`order.cancel_all`에서는 `취소` 대신 `닫기`다(`취소`와 `주문 취소`가 나란히 있으면 어느 쪽이 주문을 취소하는지 알 수 없다) |
| `type_profile` | 〃 | 위에 더해 입력 칸 `프로필 이름 <profile>을(를) 입력하세요`(`autocomplete="off"`, `spellCheck={false}`). `입력.trim() === getBootMeta().profile`일 때만 주 버튼이 켜지고, 그 값이 `confirm_profile`로 나간다 |

대화상자의 흐름:

1. 열릴 때 `reset()`(새 키), `watch`의 현재 값을 기억한다. 파괴적 버튼에 처음 포커스를 주지 않는다.
2. 열려 있는 동안 `watch`가 달라지면 `그 사이 내용이 바뀌었습니다. 다시 확인하세요`를 보이고 입력한 프로필 이름을 지운다. `input`은 제출 시점의 값을 쓴다(새 `expectVersion`).
3. 제출: `submit(input, 입력값)`. 주 버튼은 첫 클릭에서 꺼진다. `submitting` 동안은 닫을 수 없다(`Esc` 무시).
4. `queued`·`running`: 진행 표시(`command-progress`: `대기열에 들어갔습니다` / `실행 중입니다`) + `닫기(계속 진행됩니다)`. 닫아도 결과는 토스트로 온다. 결과 요약은 `command-result`(good에 `role="status"`, `attention`이면 warning에 `role="alert"`), 거절·실패 문구는 `command-error`(`role="alert"`)에 그린다.
5. `succeeded`: 결과 요약을 보이고 `COMMAND_SUCCESS_CLOSE_MS` 뒤 닫는다. `failed`·`rejected`·`expired`: 문구를 보이고 `닫기`만 남긴다. 둘 다 `onDone`.
6. 거절: `escalate` → 수준을 올리고 입력 칸에 포커스. `refused` → 문구와 필드 오류, 다시 제출 가능. `unconfirmed` → 양식을 잠그고(`<fieldset disabled>`) `같은 요청 다시 보내기`(`retry()`) / `닫기`. 이 상태로 화면이 사라지면(`닫기`, 뒤로 가기, 실시간 갱신으로 그 행이 없어짐) 토스트 `요청이 접수됐는지 확인하지 못했습니다 — 명령 이력을 확인하세요`(링크 `/activity?tab=commands`, serious).
7. `blocked`가 있으면 주 버튼(또는 `CommandButton` 자체)을 끄고 이유를 `aria-describedby`로 붙인다(대화상자는 이유 배너의 id를 `ConfirmDialog`의 `confirmDescribedBy`로 넘긴다). `disabled`·`disabledReason`도 같은 방식이다.

명령은 버튼 클릭으로만 나간다: 단축키, 페이지 진입, URL 매개변수로는 어떤 명령도 보내지 않는다. 기능 패키지는 `useCommand`를 직접 쓰지 않고 이 두 컴포넌트를 쓴다(예외: 6.9절 승인 카드의 승인·거부 한 쌍).

## 5. W1-09 — 웹 기반 C (`index.css`, `components/ui/**`, `charts/**`)

### 5.1 디자인 토큰 (`index.css`)

색·글꼴은 이 파일에 **한 번만** 적는다. Tailwind 4는 설정 파일 없이 `@theme static`으로 받는다(`static`이 없으면 쓰이지 않은 변수가 빠져 캔버스 차트가 읽지 못한다). 값은 어두운 바탕 `#191919` 위에서 대비와 색각 이상 구분을 측정해 고른 것이다(오른쪽 숫자가 대비).

```css
@import "tailwindcss";
@custom-variant dark (&:where(.dark, .dark *));
@theme static {
  --font-sans: system-ui, -apple-system, "Segoe UI", "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif;
  --font-mono: ui-monospace, "SF Mono", "Cascadia Mono", Consolas, "D2Coding", monospace;
  --color-plane: #0b0b0b;  --color-surface: #191919;  --color-raised: #222222;          /* 바탕 · 카드 · 떠 있는 면 */
  --color-ink: #efefef;    --color-ink-2: #9c9c9c;    --color-ink-3: #7a7a7a;           /* 15.29 · 6.40 · 4.10 */
  --color-hairline: rgb(255 255 255 / 0.1);  --color-grid: #303030;  --color-axis: #474747;  --color-control: #6b6b6b;
  --color-up: #eb6263;     --color-down: #338ced;                                       /* 도형용 5.41 · 5.12 */
  --color-up-ink: #f28b8c; --color-down-ink: #6aabf1;                                   /* 숫자용 7.41 · 7.29 */
  --color-series-1: #00a888;  --color-series-2: #9887ef;  --color-series-3: #d28e05;  --color-context: #6b6b6b;
  --color-good: #0aac23;   --color-good-ink: #53c556;  --color-warning: #fbb315;  --color-serious: #f18a59;
  --color-critical: #dc3c3d;  --color-critical-ink: #f07070;  --color-critical-fill: #d33536;   /* 흰 글자 4.85 */
  --text-hero: 48px;  --text-hero--line-height: 56px;   --text-stat: 28px;   --text-stat--line-height: 36px;
  --text-title: 20px; --text-title--line-height: 28px;  --text-section: 16px; --text-section--line-height: 24px;
  --text-body: 14px;  --text-body--line-height: 22px;   --text-table: 13px;  --text-table--line-height: 20px;
  --text-caption: 12px; --text-caption--line-height: 18px;
}
```

밝은 테마(발표용 보기와 인쇄): `.theme-light`와 `@media print`에서 다음만 덮어쓴다 — `plane`·`surface` `#ffffff`, `raised` `#f5f5f5`, `ink` `#1a1a1a`, `ink-2` `#5f5f5f`, `hairline` `rgb(0 0 0 / 0.15)`, `grid` `#e3e3e3`, `axis` `#b5b5b5`, `up` `#ec4647`, `down` `#257de0`, `up-ink` `#c9302f`, `down-ink` `#1a63c0`, `series-1` `#00b894`, `good-ink`·`critical-ink` `#1a1a1a`. CSS 주석 안에 주석 종료 문자열을 쓰지 않는다(파일 전체가 깨진다).

### 5.2 색·글자 규칙과 컴포넌트 클래스

1. **방향색**(상승 빨강 `up`, 하락 파랑 `down`)은 부호 있는 숫자와 봉·거래량·손익 막대·체결 표식에만 쓴다. 매수는 상승색, 매도는 하락색이다. 숫자에는 `*-ink` 변형을 쓰고 **언제나 부호와 화살표를 함께** 보인다(`SignedNumber`). 0과 값 없음은 `ink-2`의 `–`·`—`.
2. **상태색**(`good`·`warning`·`serious`·`critical`)은 배지·미터·배너·위험 버튼에만 쓰고 **아이콘 + 글자**와 함께 쓴다. `critical`과 `up`은 색만으로 구분되지 않으므로(측정 ΔE 7.8) 상태를 색만으로 전하지 않는다. 그 밖의 화면 요소는 무채색이다.
3. 한 차트에 방향색과 함께 올릴 수 있는 중립 계열은 `series-1` 하나다. 계열이 둘 이상이면 선 모양·라벨로도 구분한다.
4. `ink-3`은 대비가 4.5 미만이라 본문에 쓰지 않는다(비활성·장식만).
5. 글자: 굵기는 400과 700만, 기울임 없음, `word-break: keep-all; overflow-wrap: anywhere`(표 안은 `break-word` — `anywhere`면 좁은 표의 칸이 글자 하나 폭까지 줄어든다). 숫자 칸은 `.num`(tabular-nums, 오른쪽 정렬). 단위는 붙여 쓴다(`712,000원`, `10주`, `0.86%`).
6. 캔버스 차트는 `charts/cssVar.ts`의 `cssVar()`로 토큰을 읽는다. 16진 색은 `index.css`와 `cssVar.ts`의 대체 표에만 있다(A8).
7. 움직임: 시세 강조(`.flash-up`·`.flash-down`, `PRICE_FLASH_MS`), 뼈대의 깜박임, `Spinner`의 회전뿐이고 `prefers-reduced-motion: reduce`에서 끈다. `forced-colors`에서는 카드·배지·버튼에 테두리를 준다.

`@layer components`에 두는 클래스(이름은 계약 — W1-07의 로그인 화면이 UI 키트 없이 쓴다): `.card`, `.num`, `.dir-up`·`.dir-down`·`.dir-flat`, `.btn`·`.btn-primary`·`.btn-danger`·`.btn-ghost`·`.btn-sm`, `.field`·`.field-label`·`.field-error`, `.badge`, `.chip`, `.banner`, `.tone-good`·`.tone-warning`·`.tone-serious`·`.tone-critical`·`.tone-neutral`·`.tone-info`(배지·배너·토스트·미터가 함께 쓰는 톤. `info`는 새 색 없이 `raised` 바탕 + `control` 테두리. 톤 안의 아이콘은 상태색에 `ink`를 40% 섞은 `--tone-ink`로 그린다 — 원색 그대로면 밝은 테마에서 `warning`의 대비가 1.8뿐이다), `.skip-link`, `.flash-up`·`.flash-down`. 포커스 표시는 전역 `:focus-visible { outline: 2px solid var(--color-ink); outline-offset: 2px }`.

### 5.3 UI 키트 (`components/ui/`)

파일 하나에 컴포넌트 하나(`components/ui/<Name>.tsx`), `index.ts`가 전부 다시 내보낸다. `api`·`sse`·`commands`·`features`를 import하지 않고 조회 훅도 부르지 않는다(값은 props로). `Tone`은 `lib/toast.ts`의 타입이다.

| 컴포넌트 | props | 메모 |
|---|---|---|
| `Button` | `variant?: 'default' \| 'primary' \| 'danger' \| 'ghost'`, `size?: 'sm' \| 'md'`, `pending?: boolean`, `icon?: IconName` + `<button>` 속성 | `pending`이면 `aria-busy`·비활성·`Spinner`. `type="button"` 기본 |
| `Icon`, `Spinner` | `name: IconName`, `label?: string` | 인라인 SVG. `IconName` = `alert`, `check`, `x`, `info`, `pause`, `play`, `stop`, `refresh`, `download`, `chevron-right`, `chevron-down`, `clock`, `copy`, `link`. `label`이 없으면 `aria-hidden` |
| `StatusBadge` | `tone: Tone`, `label: string`, `icon?: IconName`, `testId?` | 색 + 아이콘 + 글자 |
| `EnumChip` | `value: string \| null`, `labels: Record<string, string>`, `tones?: Record<string, Tone>` | 라벨이 없으면 값을 고정폭 글꼴로 |
| `SignedNumber` | `value: number \| Dec \| null`, `kind: 'krw' \| 'pct' \| 'price'`, `digits?: number` | `dirOf` → 색·화살표·부호, `aria-label`에 `DIR[d].spoken` + 값 |
| `StatTile` | `label`, `value: ReactNode`, `sub?: ReactNode`, `tone?: Tone`, `testId?` | 큰 숫자 한 칸 |
| `Meter` | `label`, `used: number \| Dec \| null`, `limit: number \| Dec \| null`, `unit: string`, `breached?: boolean \| null`, `testId?` | `role="meter"` + `aria-valuenow/min/max`, 글자 `사용 1.2 / 한도 3.0%`. 십진 문자열(`RiskLimitOut.used`·`limit`)은 글자는 그대로, 막대 길이에만 `Number()`를 쓴다. `limit`이 `null`이면 `한도 없음`. 80% 이상 `warning`, `breached`면 `critical` |
| `Card` | `title?`, `actions?: ReactNode`, `asOf?: IsoInstant \| null`, `children` | `asOf`는 `fmtTime` 기준 시각 |
| `PageHeader` | `title`, `subtitle?`, `actions?` | `<h1>` 하나 |
| `Banner` | `tone: Tone`, `title`, `children?`, `action?: ReactNode`, `role?: 'alert' \| 'status'`, `testId?` | — |
| `QueryBoundary<T>` | `query: UseQueryResult<T>`, `isEmpty?: (d: T) => boolean`, `empty?: ReactNode`, `missing?: ReactNode`, `children: (data: T) => ReactNode` | 데이터가 없고 로딩이 `SKELETON_DELAY_MS`를 넘으면 `Skeleton`, 오류면 `ErrorPanel`(`data-testid="query-error"`), 비면 `EmptyState`(`query-empty`). 데이터가 있는 채로 다시 읽기에 실패하면 내용을 유지하고 `갱신 실패` 표시만 붙인다. `missing`이 있으면 404·422일 때 `ErrorPanel` 대신 그것을 그린다(상세 화면의 `찾을 수 없습니다`). 마지막 실패는 다음 결과가 올 때까지 붙들어 둔다 — 데이터가 없는 조회는 다시 읽기 시작하는 순간 오류가 지워져, 화면이 `query.error`를 바로 보고 그리면 폴링마다 깜박인다 |
| `Skeleton`, `EmptyState`, `ErrorPanel` | `lines?` / `title`, `hint?` / `error: unknown`, `onRetry?` | `ErrorPanel`은 `error`의 `code`·`message`·`requestId`를 구조로 읽어(`api/errors.ts`를 import하지 않는다) `API_ERROR_LABEL`, 서버 문구, `request_id`, `다시 시도`를 보인다 |
| `DataTable<Row>` | `caption`, `columns: Column<Row>[]`, `rows: readonly Row[]`, `rowKey: (r) => string \| number`, `onRowClick?`, `rowTone?: (r) => Tone \| undefined`, `empty?: ReactNode`, `maxHeight?: number`, `testId?` | 실제 `<table>`. `Column = { id; header; cell: (r) => ReactNode; align?: 'left' \| 'right'; sortValue?: (r) => number \| string \| null; width? }`. 받은 행 안에서만 정렬하고 `aria-sort`를 단다. 가상 스크롤 없음. `maxHeight`를 넘으면 표 안에서 스크롤하고 머리글을 붙박는다. 행 클릭이 있으면 첫 칸을 링크로도 주므로 그 칸에 다른 링크(`SymbolCell`의 `to`)를 넣지 않는다. 행 안의 버튼·링크·입력·`summary`를 누른 것과 글자를 끌어 고른 것은 행 클릭이 아니다. 스크롤 상자는 `relative`다(숨긴 글자가 상자를 빠져나가 문서를 늘리지 않게 — 3.10절) |
| `Pager` | `page`, `hasPrev`, `hasNext`, `onFirst()`, `onPrev()`, `onNext()` | `useCursorStack`과 짝(`pager-prev`, `pager-next`) |
| `Tabs` | `tabs: { id; label; badge?: number }[]`, `active`, `onChange(id)` | `role="tablist"`, 화살표 키 이동, `tab-<id>` |
| `FilterBar` | `children`, `onReset?()` | 배치만 |
| `TextField`, `NumberField`, `DateField`, `Select`, `Checkbox` | `label`, `value`, `onChange`, `error?: string`, `hint?: string` + 종류별(`min`·`max`·`step`·`unit`, `options: { value; label }[]`) | `<label>` 연결, 오류는 `aria-describedby`. `NumberField`의 값은 `number \| null`이고 `null`은 **정말로 빈 칸**일 때만이다(숫자가 되지 못하는 글자는 칸에 들어가지 않는다 — 비우면 전량인 칸에서 오타가 전량이 되지 않게). `Select`는 값이 선택지에 없으면 `선택하세요` 또는 `<값> (목록에 없음)`을 보인다(첫 선택지를 고른 것처럼 그리지 않는다). `DateField`는 치는 동안의 글자를 스스로 들고 있고 **비었거나 다 친 날(`20YY-MM-DD`)만** `onChange`로 알린다(브라우저는 연도를 치는 도중의 `0002-12-23`도 날짜로 준다). 치는 도중에 늦게 돌아온 `value`는 글자를 지우지 않고(라우터는 새 주소를 한발 늦게 돌려준다), 치다 만 날은 포커스가 떠날 때 `value`로 되돌린다 |
| `SegmentedControl`, `ChipToggleGroup` | `label`, `options: { value; label }[]`, `value` / `values`, `onChange` | 하나 고르기(`role="radiogroup"`) / 여럿 고르기(`aria-pressed`) |
| `Dialog` | `open`, `onClose()`, `title`, `children`, `footer?`, `size?: 'sm' \| 'md' \| 'lg'`, `dismissable?: boolean`, `testId?` | 네이티브 `<dialog>` + `showModal()`. `Esc`·바깥 클릭은 `dismissable`일 때만 닫는다. 닫히면 연 요소로 포커스를 돌린다. 틀이 왼쪽 정렬·본문 크기·줄바꿈을 스스로 정한다(`<dialog>`는 DOM의 자리에서 상속받으므로 표의 칸에서 열면 `.num`의 `nowrap`이 따라온다) |
| `Drawer` | `open`, `onClose()`, `title`, `children`, `testId?` | 오른쪽에 붙는 `<dialog>` |
| `ConfirmDialog` | `open`, `title`, `lines: readonly string[]`, `level: 'none' \| 'confirm' \| 'type_profile'`, `challenge?: string`, `danger?: boolean`, `confirmLabel: string \| null`(`null`이면 확인 버튼이 없다 — 결과만 보이는 단계), `cancelLabel?: string`(기본 `취소`), `pending?: boolean`, `canConfirm?: boolean`, `confirmDescribedBy?: string`(확인 버튼이 꺼진 이유를 적은 요소의 id), `notice?: ReactNode`, `children?: ReactNode`, `footerExtra?: ReactNode`, `onConfirm(typed: string \| null)`, `onCancel()` | 순수 표시용(명령을 모른다). `취소`에 처음 포커스. `type_profile`이면 `challenge`와 같은 글자를 쳐야 확인 버튼이 켜진다. 양식에 값을 치는 도중에 `level`이 오르면 포커스를 옮기지 않는다(남은 글자가 이름 칸으로 들어간다). `confirm-dialog`, `confirm-cancel`, `confirm-submit`, `confirm-input` |
| `Timeline` | `items: { id; title: ReactNode; at?: IsoInstant \| null; tone?: Tone; body?: ReactNode }[]` | 세로 사슬(`<ol>`) |
| `KeyValueList` | `items: { label; value: ReactNode }[]`, `columns?: 1 \| 2 \| 3` | `<dl>` |
| `JsonView`, `TextBlock` | `value: unknown`, `collapsed?` / `text: string \| null`, `maxChars?` | `<pre>`의 텍스트 노드. `TEXT_PREVIEW_CHARS`를 넘으면 `전체 보기` |
| `SymbolCell`, `AsOf`, `CopyButton` | `symbol`, `name?: string \| null`, `to?: string` / `at`, `stale?` / `text` | 종목명 + 코드(고정폭). `to`가 없으면 둘레의 밑줄을 물려받는다(표 첫 칸의 행 링크) |

`data-testid` 계약(스모크가 쓴다. 표에 없는 이름을 만들지 않는다):

| 영역 | 이름 |
|---|---|
| 셸 | `mode-banner`, `state-badge`, `trader-chip`, `phase-chip`, `server-clock`, `stream-chip`, `approval-count`, `btn-pause`, `btn-kill`, `btn-logout`, `nav-<name>`, `toast`, `banner-lock`, `banner-sim-finished`, `banner-trader-down`, `banner-stream-down`, `banner-stream-capped`, `banner-session-expiry`, `route-error`, `page-not-found` |
| 로그인 | `login-form`, `login-error` |
| 화면 | `page-<name>`(아홉 화면의 뿌리), `detail-position`, `detail-intent`, `detail-run`, `detail-symbol`, `detail-report`, `present-view` |
| 명령 | `confirm-dialog`, `confirm-cancel`, `confirm-submit`, `confirm-input`, `command-progress`, `command-result`, `command-error` |
| 키트 | `query-error`, `query-empty`, `pager-prev`, `pager-next`, `tab-<id>` |
| 차트 | `chart-<id>`, `chart-table-toggle`, `chart-table`, `candle-chart`, `candle-readout` |
| 기능 | `approval-tray`, `approval-card`, `approval-countdown`, `btn-approve`, `btn-deny`, `btn-resume`, `btn-reset`, `btn-flatten`, `settings-row-<KEY>`, `limit-<key>`, `attention-strip`, `btn-cancel-all`, `btn-cancel-order`, `btn-resolve-order`, `btn-exit`, `btn-block`, `btn-run-now`, `event-row`, `events-pause` |

### 5.4 차트 (`charts/`)

```ts
// charts/cssVar.ts
export const TOKEN_FALLBACK: Record<string, string>       // index.css의 색 토큰과 같은 표(테스트가 index.css 원문과 비교)
export function cssVar(name: string): string              // getComputedStyle(documentElement) → 비면 TOKEN_FALLBACK
export function withAlpha(color: string, alpha: number): string
// charts/ChartFrame.tsx
export function ChartFrame<Row>(props: { id: string; title: string; summary: string; asOf?: IsoInstant | null; height?: number;
  table: { caption: string; columns: Column<Row>[]; rows: readonly Row[]; rowKey: (r: Row) => string | number };
  points?: number; readout?: ReactNode;                    // 그릴 점의 수(표에 차트 밖의 행이 섞여 있을 때만) · 차트 위 한 줄(표를 볼 때는 숨는다)
  children: ReactNode; footer?: ReactNode }): JSX.Element
// charts/candleAdapter.ts (순수)
export function toCandleSeries(items: readonly Schemas['CandleOut'][], interval: '1m' | '1d', colors: { up: string; down: string }): { bars: CandlestickData[]; volumes: HistogramData[] }
export function toMarkers(markers: readonly Schemas['MarkerOut'][], bars: readonly CandlestickData[], interval: '1m' | '1d', colors: MarkerColors): { placed: SeriesMarker<Time>[]; unplaced: Schemas['MarkerOut'][] }
export interface PriceLine { price: number; title: string; style: 'dashed' | 'dotted' }
// charts/CandleChart.tsx · EquityChart.tsx · PnlBars.tsx · Sparkline.tsx
export function CandleChart(props: { symbol: string; interval: '1m' | '1d'; candles: readonly Schemas['CandleOut'][]; markers?: readonly Schemas['MarkerOut'][]; priceLines?: readonly PriceLine[]; livePrice?: number | null; height?: number }): JSX.Element
export function EquityChart(props: { id: string; title: string; points: readonly { x: number | string; equity_krw: number }[]; mode: 'intraday' | 'daily'; baseline?: number | null; height?: number }): JSX.Element
export function PnlBars(props: { id: string; title: string; days: readonly { trade_date: IsoDate; pnl_krw: number }[]; height?: number }): JSX.Element
export function Sparkline(props: { values: readonly number[]; label: string; width?: number; height?: number }): JSX.Element
```

공통(`ChartFrame`): 제목·기준 시각, 차트 영역(`role="img"`, `aria-label={summary}`, 고정 높이 — 기본값은 `CandleChart`가 `CHART_HEIGHT_PX`, 나머지가 `CHART_CARD_HEIGHT_PX` — , `data-testid="chart-<id>"`), `표로 보기` 토글(`chart-table-toggle`)이 같은 데이터를 `DataTable`(`chart-table`)로 바꿔 보여 준다. 점이 `CHART_MIN_POINTS` 미만이면 차트 대신 `EmptyState`.

`CandleChart`(lightweight-charts 5):

1. 효과 A(의존: `interval`)가 차트를 만든다: `createChart(el, { autoSize: true, layout: { background: { type: ColorType.Solid, color: cssVar('--color-surface') }, textColor: cssVar('--color-ink-2'), fontFamily: cssVar('--font-sans'), attributionLogo: false, panes: { separatorColor: cssVar('--color-axis'), enableResize: false } }, grid: { vertLines: { visible: false }, horzLines: { color: cssVar('--color-grid') } }, crosshair: { mode: CrosshairMode.Normal }, rightPriceScale: { borderColor }, timeScale: { borderColor, timeVisible: interval !== '1d', secondsVisible: false }, localization: { locale: 'ko-KR', dateFormat: 'yyyy-MM-dd', priceFormatter: (p) => fmtInt(Math.round(p)) } })`. 봉은 `chart.addSeries(CandlestickSeries, { upColor, downColor, borderUpColor, borderDownColor, wickUpColor, wickDownColor, priceFormat: { type: 'price', precision: 0, minMove: 1 } })`(색은 `up`·`down` 토큰), 거래량은 `chart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceLineVisible: false }, 1)`(**별도 창 1** — 가격 창에 축을 둘 두지 않는다), `chart.panes()`의 늘임 비율 3:1, 표식은 `createSeriesMarkers(candle, [])`. 정리에서 `chart.remove()`(StrictMode 이중 마운트에 안전).
2. 효과 B(의존: 데이터)가 `toCandleSeries`·`toMarkers` 결과를 `setData`·`setMarkers`로 넣고 가격선을 지웠다 다시 만든다(`createPriceLine`: 1px, `ink-2`, `dashed`는 `LineStyle.Dashed`, 제목 표시). **`series.update`는 쓰지 않는다**(지난 시각이 오면 던진다) — 다시 읽을 때마다 전체 `setData`(봉 300개). `fitContent()`는 종목·간격이 바뀔 때만 부른다(사용자의 확대·이동을 지키려고).
3. 어댑터 규칙: `t` 오름차순 정렬, 같은 `t`는 마지막 것만(프로덕션 빌드의 차트는 정렬 오류를 알려 주지 않는다). 시간은 `chartTime(t, interval)`(분봉은 KST로 옮긴 초, 일봉은 날짜 문자열). 거래량 색은 그 봉의 방향색 50%(`withAlpha`). 표식은 봉의 시간 칸에 맞추고(분봉은 분 내림, 일봉은 KST 날짜) 시간순으로 정렬하며, 맞는 봉이 없으면 `unplaced`로 돌려 차트 아래 목록과 표에만 보인다.
4. 표식 대응(`MarkerOut`): `kind = fill`·`side = BUY` → 봉 아래 `arrowUp`, 상승색, `매수 <qty>` / `fill`·`SELL` → 봉 위 `arrowDown`, 하락색, `매도 <qty>` / `kind = decision`·`result ∈ {ACCEPTED, CLAMPED}` → 봉 위 `circle`, `series-1`, `판단` / `decision`·`REJECTED` → 봉 위 `square`, `ink-2`, `미실행`. 모양이 색과 독립적으로 뜻을 전한다.
5. 읽기 줄(`candle-readout`, 차트 위 한 줄): 십자선이 가리키는 봉의 시·고·저·종·거래량, 가리키지 않을 때는 마지막 봉과 `livePrice`(`현재가`). `subscribeCrosshairMove`로 갱신한다. `livePrice`는 이 줄에만 쓴다(봉을 고치지 않는다).
6. 출처 표시: 로고가 `<style>`을 주입해 CSP에 막히므로 `attributionLogo: false`로 두고, 차트 아래에 글자 링크 `차트: TradingView Lightweight Charts`(`https://www.tradingview.com/`, `target="_blank" rel="noopener noreferrer"`)를 둔다. 라이선스가 요구하는 고지문은 설치된 패키지의 `LICENSE`·`README.md`에서 그대로 옮겨 `charts/NOTICE.md`에 둔다.
7. 차트는 만들 때의 토큰을 읽는다. 테마가 바뀌는 발표용 보기에는 봉 차트를 두지 않는다.

`EquityChart`·`PnlBars`(recharts 3): `responsive` prop + 고정 높이의 부모(`ResponsiveContainer`·`Cell`은 쓰지 않는다), `accessibilityLayer`, 모든 계열 `isAnimationActive={false}`, `<CartesianGrid vertical={false} stroke="var(--color-grid)">`, 축 글자 `ink-2`, 툴팁은 텍스트 노드만 그리는 자체 컴포넌트. `EquityChart`: `<Line type="linear" dot={false} strokeWidth={2} stroke="var(--color-series-1)">` 하나, y축의 범위·눈금·글자는 `charts/axis.ts`의 `krwAxis`가 함께 정한다(`PnlBars`도 같다. `['auto', 'auto']`와 `fmtCompactKRW`에 맡기면 자산 1억원 언저리에서 같은 글자의 눈금이 되풀이된다), `baseline`이 있으면 점선 `<ReferenceLine>`(라벨 `장 시작 자산`). x 눈금은 `intraday`면 `fmtTimeShort`, `daily`면 날짜. `PnlBars`: 이익(`max(pnl, 0)`, 상승색)과 손실(`min(pnl, 0)`, 하락색) 두 `<Bar>`를 같은 `stackId`로, `maxBarSize={24}`, 0에 기준선. 축을 둘 쓰지 않고 원형 차트를 쓰지 않는다. `Sparkline`은 축 없는 인라인 SVG 꺾은선(`role="img"`).

## 6. 화면별 컴포넌트 (W2-24 ~ W2-28)

### 6.1 공통 화면 규약

1. 폴더: `features/<name>/index.tsx`(진입 컴포넌트, 3.8절의 동결 이름) + 아래 표의 파일(파일 이름 = 컴포넌트 이름) + `fixtures.ts` + `*.test.tsx`. 표의 파일을 합치거나 더 쪼개도 되지만 폴더 밖 파일은 만들지 않는다.
2. 목록과 상세는 한 진입 컴포넌트가 경로 매개변수로 가른다. 매개변수가 있으면 상세만 그리고 위에 `목록으로` 링크를 둔다. 탭·필터·간격은 URL 질의에 둔다(`useQueryParam`). 필터가 바뀌면 `useCursorStack`이 첫 페이지로 돌아간다.
3. 데이터는 `useQuery(q.…)` 그대로 쓴다(`refetchInterval`·`staleTime`을 덮어쓰지 않는다). 그리기는 `QueryBoundary`로 감싼다. 상세는 `EmptyState`(`찾을 수 없습니다` + 목록 링크)를 `missing`으로 넘긴다: 404와 422에서 보인다(주소에 종목 코드가 아닌 글자를 적으면 서버는 422로 답한다). 화면이 `query.error`를 직접 보고 그리지 않는다(5.3절).
4. 서버가 준 파생값만 쓴다: 버튼의 표시·활성은 `cancelable`, `resolvable`, `allowed_actions`, `manual_allowed`, `downloadable`, `breached` 같은 필드로 정하고 상태값에서 추론하지 않는다. 합계·비율을 화면에서 새로 계산하지 않는다(명시한 곳 제외).
5. 명령은 `CommandButton`·`CommandDialog`로만 보낸다(4.9절). 표의 "명령" 칸에 적은 것 말고는 보내지 않는다.
6. enum은 `EnumChip` + 8절의 라벨, 금액·수량·시각은 `lib/format`·`lib/time`, 종목은 `SymbolCell`. 서버 문자열은 텍스트 노드로만 그린다. 불투명 JSON(`JsonPlain`, `detail`, `payload`)은 `JsonView`.
7. 화면 사이 이동은 링크뿐이다(다른 기능 폴더를 import하지 않는다): 종목 → `/market/<symbol>`, 포지션 → `/positions/<symbol>`, 의도 → `/orders/<intent_id>`, 주문 → `/orders?order=<id>`, 실행 → `/decisions/<run_id>`, 리포트 → `/reports/<date>`.
8. 오늘 날짜가 필요하면 `useServerClock().tradeDate`(없으면 그 필터를 생략. 개요는 `OverviewOut.trade_date`로 대신한다 — `최근 30일`과 `일별 손익`은 날짜 없이 조회할 수 없다)를 쓴다.
9. `DataTable`에는 행을 펼치는 자리가 없다. 아래 표의 `펼치면`은 기능 폴더가 직접 그린 표나 `Drawer`로 만든다. 직접 그린 표의 바깥 상자에도 `relative`를 둔다(5.3절).

### 6.2 `features/overview` — `/` (W2-24)

| 컴포넌트 | 데이터 | 내용 |
|---|---|---|
| `OverviewPage` | `q.overview()` | 아래 카드의 배치(2열). `as_of` 표시 |
| `KpiRow` | 〃 | `StatTile` 여덟: 총자산(`equity.equity_krw`, 없으면 `account.equity_krw`) / 당일 손익(`day_pnl_krw` + `day_pnl_pct`, `SignedNumber`) / 노출(`equity.exposure_krw`, 보조 `현금 cash_krw`) / 주문 가능 금액(`account.orderable_krw`) / 보유 종목(`counts.open_positions`) / 미체결 주문(`counts.live_orders`) / 조치 필요(`counts.needs_operator_orders + counts.blocking_diffs`, 0보다 크면 critical 톤 + `/orders` 링크, `blocking_diffs`가 0보다 크면 `/system?tab=reconcile` 링크도 — 차단 차이는 주문 화면에서 풀 수 없다) / 승인 대기(`counts.pending_approvals`). `account`가 `null`이면 `계좌 스냅샷 없음`, `complete`가 거짓이면 `계좌 스냅샷 불완전` 꼬리표(총자산과 주문 가능 금액 두 칸). `last_reconcile`의 결과 칩 |
| `EquityCard` | `q.equity()`, `q.equity(range)`, `q.performance(range)` | 구간 선택 `당일` · `최근 30일` · `일별 손익`(`?range=`). 당일: `EquityChart mode="intraday"`(`x = t × 1000`, `baseline = day_start_equity_krw`). 30일: 같은 차트 `mode="daily"`(`from = addDays(오늘, −EQUITY_RANGE_DAYS)`). 일별: `PnlBars`(`pnl_krw = end_equity_krw − start_equity_krw`, `PERFORMANCE_RANGE_DAYS`) |
| `RecentRunsCard` | `q.runs.list({}, null)` | 최근 5건: 시작 시각, 상태·결과 칩, `summary_ko`, 의도 수. 행 → 실행 상세 |
| `RecentFillsCard` | `q.fills.list({ trade_date: 오늘 }, null)` | 최근 8건: 시각, 종목, 매수·매도, 수량, 가격, 실현 손익 |
| `ScheduleCard` | `q.system.jobs()` | 작업마다 한 줄: 라벨, 첫 칸 ~ 끝 칸, 마지막 실행의 상태, `n/m회`, 다음 칸, 그 앞의 오류·놓침·중단 횟수(장중 판단만 하루 35칸이라 칸마다 그리지 않는다). 마지막으로 시작한 실행보다 앞선 칸에 `run`이 없으면 `예정`이 아니라 `기록 없음`이다. `plan_published`가 거짓이면 `오늘 일정이 아직 게시되지 않았습니다`. 읽기 전용 |
| `LlmCostCard` | `q.llm.usage()` | `Meter`(사용 `spend_today_usd_micros` ÷ 1,000,000, 한도 `daily_budget_usd`, 단위 USD. 한도가 `null`이면 한도가 없다는 뜻이 아니라 트레이더가 구성을 아직 기록하지 않은 것이므로 모른다는 문구를 덧붙인다), 오늘 행의 호출 수·실패 수·토큰, `breaker`는 `JsonView`(접힘) |

명령 없음.

### 6.3 `features/market` — `/market`, `/market/:symbol` (W2-24, 삭감 ②)

| 컴포넌트 | 데이터 | 내용 |
|---|---|---|
| `MarketPage` | — | 목록: `SessionCard` + `WatchlistTable`. 상세: `SymbolPanel` |
| `SessionCard` | `q.market.session()` | 장 단계, 거래일 종류(`day.kind`), 개장·마감·진입 마감(`session.open`·`close`·`entry_cutoff`·`last_order_at`), 다음·이전 거래일, 캘린더 잔여 일수(`coverage_days_left`), 개장 확인 여부(`open_confirmed` — 값은 `{trade_date, at, evidence}`이고(`ops.md` 4.2.5절) 다음 개장까지 남으므로 `trade_date`가 오늘일 때만 확인된 것이다. 모르는 모양이면 `JsonView`) |
| `WatchlistTable` | `q.market.watchlist()`, `useQuote(symbol)` | 순위·종목, 현재가, 등락률(`SignedNumber`), 거래량, 시각, 역할(이 순서면 390px에서 옆으로 밀지 않고 가격과 등락률이 보인다). 값은 `mergeQuote(row.quote, live, 스트림이 live인가)`. `stale`이면 흐리게 + `지연`. 가격이 바뀌면 `PRICE_FLASH_MS` 동안 `.flash-up`·`.flash-down`. 행 → 상세 |
| `SymbolPanel`(`detail-symbol`) | `q.market.instrument(symbol)` | 종목명·시장·종류, `flags` 칩, 거래 가능 여부, 전일 종가, 상·하한가, 차단 목록(`blocks`), 감시 목록 포함 여부, 보유 수량(→ 포지션 링크), 현재가 줄 |
| `CandleCard` | `q.market.candles(symbol, interval)` | 간격 선택 `1분` · `일`(`?interval=`), `CandleChart`(가격선: 상한가·하한가 `dotted`, `livePrice` = 합친 현재가) |

명령 없음. 삭감 ②가 결정되면 실시간 합치기(`useQuote`)와 상세를 빼고 `SessionCard` + 조회 값만의 표를 남긴다. 패키지 안의 구현 순서는 개요 → 시세다.

### 6.4 `features/positions` — `/positions`, `/positions/:symbol` (W2-25)

| 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `PositionsPage` | — | 목록(+ `청산된 포지션 포함` 토글 `?closed=1`) / 상세 |
| `PositionsTable` | `q.positions.list(includeClosed)` | 종목, 수량, 평단(`avg_cost`), 현재가(`quote_stale`이면 `지연`), 평가 금액, 평가 손익(금액 + `%`), 당일 실현 손익, 손절가(`plan.stop_price` + `stop_kind`), 익절가, 꼬리표: `origin = EXTERNAL` → `외부`, `blocks`가 있으면 `차단`, `live_order_id`가 있으면 `주문 중`(→ 주문), `broker_qty`가 `null`이 아니고 `qty`와 다르면 `브로커 수량 n`(warning) |
| `PositionDetail`(`detail-position`) | `q.positions.detail(symbol)` | 요약(`KeyValueList`), `PlanCard`, `CandleCard`, 미체결 주문(`live_orders`), 최근 의도(`recent_intents`). 버튼 `수동 청산`(`btn-exit`, `qty = 0`이면 끔), `종목 차단`(`btn-block`) |
| `PlanCard` | 〃(`position.plan`, `plan_events`) | 계획 상태, 손절가·종류, 익절가, 고점(`high_water`), 시간 손절일, 진입 논리(`thesis_ko`), 무효 조건(`invalidation_ko`), 이력 `Timeline`(종류 라벨, 손절가 `before → after`, `note_ko`). 계획이 없으면 `보호 계획 없음`(serious) |
| `CandleCard` | `q.market.candles(symbol, interval)`, `q.market.markers(symbol)` | `CandleChart` + 표식 + 가격선(`평단`·`손절`·`익절`, `dashed`). 배치되지 못한 표식은 아래 목록 |
| `ManualExitDialog` | — | `order.manual_exit`. 필드: 수량(비우면 전량, 1 ~ `qty`의 정수. **`TextField`로 받는다**: 정수가 아니면 `1부터 n까지의 정수를 입력하세요`를 보이고 `input = null` — 오타가 빈 칸, 곧 전량이 되지 않게), 긴급도(`보통`·`긴급`). `live_order_id`가 있으면 안내 `Banner`: 진입·판단 청산 주문이면 먼저 취소하고 청산하며, 보호·마감·수동 청산이 이미 나가 있으면 새로 내지 않는다(`ops.md` 7.2절 A). 문구: `<종목> n주를 청산하는 매도 의도를 만듭니다` / `거래 상태가 청산을 막고 있으면 거절됩니다` |
| `BlockSymbolDialog` | — | `symbol.block`. 필드: 범위(`신규 진입만`이 처음 값 · `전체`), 메모. 고른 범위의 효과를 한 줄로 보인다: `전체`는 보유분의 **손절·익절과 수동 청산도 막는다**(아키텍처 10.1절 S08. 6.8절의 차단 대화상자도 같다) |

### 6.5 `features/orders` — `/orders`, `/orders/:intentId` (W2-25)

`?tab=orders|intents|fills`(기본 `orders`). `?order=<id>`가 있으면 어느 경로에서든 `OrderPanel`을 `Drawer`로 연다.

| 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `AttentionStrip`(`attention-strip`) | `q.orders.list({ needs_operator: true }, null)` | 항목이 있으면 serious `Banner`: `운영자 조치가 필요한 주문 n건` + 주문별 링크. 탭과 무관하게 맨 위 |
| `OrdersTable` | `q.orders.list(filter, cursor)` | 보기 `미체결`(`live: true`) · `전체`(이때만 상태 칩 필터 — `live`와 `states`를 함께 보내지 않는다), 종목, 매매 방향, 거래일. 열: 시각, 종목, 매수·매도, 유형, 수량, 지정가, 체결(`filled_qty`/`qty`), 평균 체결가, 상태 칩(`UNKNOWN`은 critical + 아이콘), 사유(`state_reason`), 목적. 행 버튼: `cancelable`이면 `취소`(`btn-cancel-order`, `order.cancel`, 문구 `미체결 n주의 취소를 요청합니다` / `이미 체결된 수량은 되돌릴 수 없습니다`), `resolvable`이면 `해소`(`btn-resolve-order`). 머리 버튼 `미체결 일괄 취소`(`btn-cancel-all`) |
| `IntentsTable` | `q.intents.list(filter, cursor)` | 필터: 상태, 목적, 종목, 거래일. 열: 시각, 종목, 매수·매도, 목적, 상태, 결과, 사유(`intentReason`, 8.2절), 수량(`requested_qty`와 다르면 `요청 n → n`), 체결 수량, 주문 수, 조치 필요 표시, 근거(한 줄). 행 → 상세 |
| `FillsTable` | `q.fills.list(filter, cursor)` | 필터: 종목, 방향, 거래일. 열: 체결 시각, 종목, 매수·매도, 수량, 가격(`price_estimated`면 `추정`), 금액, 수수료, 세금(`fee_tax_source = estimated`면 `추정`), 실현 손익, 종류(`ADJ`는 `정정`), 출처 |
| `IntentDetail`(`detail-intent`) | `q.intents.detail(intentId)` | `ChainTimeline` + 요약. 실행 링크(`run_id`) |
| `ChainTimeline` | 〃 | 사슬을 순서대로: ① 의도(출처, 목적, 근거, 요청 수량, 가격 방식, 유효 시한) ② 판단 항목(`decision_item`: 행동, 확신도, `text_ko`) ③ 리스크 판정(`verdicts`마다 단계, 결정, 수량, 제약 `size_binding`, `reason_code`, 규칙 표 `rule_id`·결과·관측·한도·`note_ko`, `halt_reason`. 규칙 번호는 `ruleName`으로 이름을 붙인다, 8.2절) ④ 승인(`approval`: 상태, 요청·만료·처리 시각, 처리자, 메모. 없으면 `승인 불필요`) ⑤ 주문 사슬(`orders`: 순번, 상태, 수량·가격, 브로커 주문번호, 귀속 — 누르면 `?order=`) ⑥ 결과(상태·결과·사유, 체결 수량·금액) |
| `OrderPanel` | `q.orders.detail(orderId)` | 주문 요약, 취소 시도(`actions`: 사유, 상태, 결과 코드), 체결 목록, 브로커 호출(`broker_calls`: 시각, `api_id`(데이터 그대로, 고정폭), 전달 상태, HTTP 상태, 코드, 소요, 요청·응답 본문 `TextBlock`). `취소`·`해소` 버튼 |
| `CancelAllDialog` | — | `order.cancel_all`. 필드: 범위(`전체 미체결`·`진입 주문만`) |
| `ResolveUnknownDialog` | — | `order.resolve_unknown`. 선택: `브로커 주문으로 채택`(주문번호 필수, `hint_order_no`가 있으면 미리 채움) / `브로커에 없음으로 확정`. 문구: `채택: 입력한 번호의 브로커 주문을 이 주문에 이어 붙입니다` / `없음 확정: 접수되지 않은 것으로 닫습니다. 실제로 접수돼 있었다면 대사에서 외부 주문으로 잡힙니다`. 채택인데 번호가 비면 `input = null` |

### 6.6 `features/decisions` — `/decisions`, `/decisions/:runId` (W2-26)

| 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `DecisionsPage` | — | 목록 / 상세 / `?view=present`면 `RunPresentation`(7절) |
| `RunsTable` | `q.runs.list(filter, cursor)` | 필터: 거래일, 종류, 상태. 열: 시작, 종류, 슬롯, 상태, 결과(건너뛰었으면 `skip_reason` 라벨), 모델, 시장 관점, 요약, 항목 수(진입 n), 의도 수. `decision_status = HOLD_FALLBACK`이면 warning 칩(`fallback_reason` 라벨). 머리 버튼 `지금 판단 실행`(`btn-run-now`, `agent.run_now`) — 성공하면 `result.run_id` 상세로 이동 |
| `RunDetail`(`detail-run`) | `q.runs.detail(runId)` | ① 실행 요약(상태, 결과, 시작·종료, 단계별 소요 `timings`, `errors`) ② 판단 요약(`decision`: 상태, 대체 사유, 모델, 시장 관점, 데이터 품질, `summary_ko`, `no_entry_reason_ko`, 유효 시한) ③ `ItemsTable` ④ 의도 목록(`intents`: 상태·결과 → 의도 상세) ⑤ `approvals_pending > 0`이면 `Banner` + `승인함 열기`(`setApprovalTrayOpen(true)`) ⑥ 모델 호출 목록 ⑦ `SnapshotPanel`. 머리에 `발표용 보기` 링크 |
| `ItemsTable` | 〃(`items`) | 구분(`E`·`H`), 종목, 행동, 검증 결과(`result` 칩, `reject_reason` — `rejectLabel`의 이름과 받은 코드를 함께, 8.2절), 확신도, 크기, 손절·익절·기대 변동(`%`), 근거 꼬리표(`evidence`), 펼치면 `text_ko`·`invalidation_ko`, 결과 라벨(`outcomes`: 구간별 `net_ret_pct` — 있을 때만), 의도 링크 |
| `LlmCallPanel` | `q.llm.call(id)`(목록의 행을 눌렀을 때) | 목록 열: 시도, 상태, 모델(`model_served`), 토큰(입력·출력·캐시), 비용, 지연, 오류 코드. 패널: `prompt_text`, `user_text`, `response_text`(`TextBlock`), 프롬프트·스키마 버전, 해시 |
| `SnapshotPanel` | `q.runs.snapshot(runId)`(펼쳤을 때) | `rendered_text`(모델이 본 입력 그대로, `TextBlock`), `token_estimate`, `feature_version`, `context`(`JsonView`, 접힘) |

### 6.7 `features/reports` — `/reports`, `/reports/:date` (W2-26)

| 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `ReportsPage` | — | 목록: `ReportList` + `ExportCard` + `ArtifactsTable` / 상세 |
| `ReportList` | `q.reports.list()` | 거래일(→ 상세), 시작·종료 자산, 수익률(`return_pct`), 실현 손익, 왕복 거래 수, 승·패, 비용(`fees_krw + taxes_krw`), LLM 비용. `summary`가 `null`이면 `—` |
| `ExportCard` | — | 기간(`date_from`·`date_to`, 기본: 목록의 최근 5거래일) + `내보내기`(`report.export`, 장기 실행 — 대화상자 없이 버튼 진행 표시, 결과는 토스트) |
| `ArtifactsTable` | `q.artifacts.list({ kinds: ['export_md','export_csv','daily_report_md'] })` | 종류, 파일 이름(`rel_path`의 마지막 칸), 거래일, 크기, 생성 시각, 해시 앞 12자 + 복사, `downloadable`이면 `내려받기`(`downloadArtifact`. 실패는 토스트) |
| `ReportDetail`(`detail-report`) | `q.reports.detail(date)` | 요약 타일(`summary`), `blocks`를 순서대로 `ReportBlockView`, 그 날짜의 산출물 |
| `ReportBlockView` | — | `ReportBlock` 하나를 **모양만 보고** 그린다(아래) |

`ReportBlockView`의 규칙(`data`의 문법은 `notify_reporting.md`가 정하지만 화면은 어떤 JSON이 와도 그린다 [A-NR-1]): 제목은 `title_ko`. `data`의 키를 순서대로 — 값이 스칼라면 `KeyValueList` 한 줄, 평평한 객체의 배열이면 `DataTable`(열 = 첫 행의 키, 뒤의 행에만 있는 키는 그 뒤에 — 약속을 어긴 자료라도 값을 숨기지 않는다), 스칼라 배열이면 목록, 그 밖은 `JsonView`. 스칼라 포맷은 키의 접미사로 고른다: `_krw` → `fmtKRW`(키에 `pnl`이 들어 있으면 `SignedNumber`), `_pct` → `fmtPct`, `_at` → `fmtDateTime`, `_usd_micros` → `fmtUsdMicros`, `_ko`와 그 밖 → 글자 그대로(enum 값도 받은 그대로다). 키의 **이름**(값 목록의 이름, 표의 머리글, 목록과 표의 제목)은 `labelOf(REPORT_KEY_LABEL, 키)`로 보인다(8.2절). 사전에 없는 키는 받은 이름 그대로다. 사전은 이름만 바꾸고 그리는 방식에는 관여하지 않는다.

### 6.8 `features/risk` — `/risk` (W2-27)

| 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `RiskPage` | — | `TradingStateCard`, `LimitsCard`, `BlocksTable`, `SettingsEditor`, `ApprovalsHistory` |
| `TradingStateCard` | `q.control.state()` | 상태 배지(크게), 사유 목록(`reasons`: 라벨, 그 사유가 요구하는 상태, `청산 차단`·`취소 차단` 꼬리표, 자동 해제 조건 `auto_release` — 그 사유만 있을 때의 조건이다. `KILLED`이거나 `HALTED`에 조건이 다르거나 없는 사유가 섞였으면 저절로 풀리지 않는다는 줄을 덧붙인다), 이전 상태, 변경 시각·주체, 허용 여부 세 줄(`신규 진입`·`청산`·`취소` = `permits_*`). 버튼: `일시정지`(`trading.pause`), `재개`(`btn-resume`), `초기화`(`btn-reset`), `전량 청산`(`btn-flatten`), `긴급 정지`(`trading.kill`). `allowed_actions`에 있을 때만 켠다(kill·pause는 3.10절 규칙) |
| `ResumeDialog` | — | `trading.resume`, `expectVersion = version`, `watch = version`. 문구: `거래 상태를 실행 중으로 바꿉니다 — 에이전트가 신규 진입 주문을 낼 수 있습니다` + 현재 모드 문구(3.10절) |
| `ResetDialog` | — | `trading.reset`. 현재 사유마다 `확인했습니다` 체크박스 — **전부 체크해야** `input`이 생긴다(`ack_reasons` = 모든 `reasons[].reason`). 문구: `초기화하면 일시정지(운영자) 상태가 됩니다. 거래를 다시 시작하려면 재개를 따로 해야 합니다` |
| `FlattenDialog` | `q.positions.list(false)` | `trading.flatten`. 범위 `전 종목` / `한 종목`(보유 종목에서 선택). 문구: `보유 수량 전부에 대해 청산 의도를 만듭니다 — 체결은 시장 상황에 달려 있습니다`. `전 종목`은 보유 목록을 읽지 못해도 보낼 수 있다(대상은 트레이더가 자기 원장에서 정한다). 신규 진입이 열려 있으면(`permits_entries`) warning `신규 진입이 열려 있어 청산한 뒤에 다시 살 수 있습니다`. 팔지 못한 종목은 명령의 결과가 알린다(4.7절 `skipped`) |
| `LimitsCard` | `q.risk.status()` | `limits`마다 `Meter`(`limit-<key>`: `label_ko`, `used`·`limit`·`unit`, `breached`), 타일(자산, 당일 손익, 낙폭 `drawdown_pct`, 노출 `exposure_krw`·`exposure_pct`, 고점), 오늘 집계(`counts`), 카나리(`canary` — 객체면 `KeyValueList`, 아니면 `JsonView`. 카나리의 더 조인 한도는 `limits`에 섞이지 않고 이 칸에만 보인다 — 13절 한계 3) |
| `BlocksTable` | `q.risk.blocks()` | 종목, 사유, 범위, 메모, 생성·만료 시각, 관련 주문 링크. 사유가 `OPERATOR`인 행에만 버튼 `해제`(`symbol.unblock`, 범위는 그 행의 `scope`, 메모 선택). 서버는 그 종목의 `OPERATOR` 차단만 풀므로 다른 사유의 행에서는 거절되거나 **엉뚱한 차단이 풀린다**. 그 행에는 버튼 대신 풀리는 길을 보인다: `UNKNOWN_ORDER`·`AMBIGUOUS_ADOPTION`·`TRIPWIRE`는 관련 주문, 대사가 건 다섯(`FOREIGN_ORDER`·`POSITION_MISMATCH`·`UNEXPECTED_POSITION`·`SIDE_MISMATCH`·`FILL_EXCESS`)은 `/system?tab=reconcile`, `SYMBOL_REJECTED`는 `만료되면 풀림`, `LATE_ADOPTION`은 `해제 명령 없음 — 만료되면 풀림`(13절 한계 5). 머리 버튼 `종목 차단`(`symbol.block`: 종목 코드, 범위, 메모) |
| `SettingsEditor` | `q.settings.runtime()` | 행(`settings-row-<KEY>`): `label_ko`, 키, 현재 값(단위·선택지 라벨), 출처, 변경 시각·주체, `변경`. 순서: `enum`·`bool` 먼저, 숫자 뒤. **삭감 ①이 결정되면 숫자 행은 `변경` 없이 읽기 전용** |
| `SettingDialog` | — | `settings.set`, `expectVersion = item.version`, `watch = item.version`. 입력은 `kind`로 정한다(아래). 값이 무효이거나 그대로면 `input = null`. 문구 `<label_ko>: <현재> → <새 값>` |
| `ApprovalsHistory` | `q.approvals.list(status, cursor)`, 펼치면 `q.approvals.detail(id)` | 상태 필터(기본 `all`). 열: 번호, 종목, 매수·매도, 수량, 예상 금액, 상태, 요청·처리 시각, 처리자, 메모. 펼치면 리스크 판정과 알림 이력. 대기 행에는 `승인함 열기` |

`SettingDialog`의 입력과 값(서버의 `normalize_runtime_value`와 같은 형태로 보낸다):

| `kind` | 입력 | 보내는 `value` |
|---|---|---|
| `enum` | `Select`(`choices` 순서 그대로, 라벨은 8.2절 `SETTING_CHOICE_LABEL`) | 문자열 |
| `bool` | `SegmentedControl`(`켬`·`끔`) | `true`·`false` |
| `int` | `NumberField`(`minimum`·`maximum`, `min_exclusive`면 최솟값 제외) | 정수 |
| `decimal` | `TextField`(`^\d+(\.\d+)?$`, 범위 검사는 문자열 → 수 비교) | **10진 문자열** |
| `nullable` | 위에 더해 `한도 없음` 체크박스 | `null` |

수준: `features/risk/loosening.ts`의 `isLoosening(item: Schemas['RuntimeSettingOut'], next: unknown): boolean`이 참이면 `level="type_profile"`과 문구 `한도가 느슨해지는 변경입니다`를 준다. 규칙은 core `is_loosening`과 같다: `looser_is = neither` 또는 값이 같으면 거짓 / `custom`이면 `choices`에서 새 값의 위치가 더 뒤 / 둘 중 하나가 `null`이면 `(새 값이 null) == (looser_is == higher)` / 그 밖은 `(새 값 > 현재 값) == (looser_is == higher)`. **이것은 힌트다** — 서버가 422 `confirm_mismatch`를 주면 대화상자가 스스로 올라간다(4.8절). `env = prod`에서 느슨해지는 변경이면 `실전에서는 조이는 변경만 받습니다`를 미리 보인다(trader가 `precondition_failed`로 거절한다).

### 6.9 `features/approvals` — 셸의 승인함 (W2-27)

| 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `ApprovalTray`(`approval-tray`) | `q.approvals.list('pending', null)`, `useRuntime((s) => s.approvalTrayOpen)` | `Drawer`. 카드를 `expires_at` 오름차순으로. 비면 `대기 중인 승인이 없습니다`. `isTraderAlive`가 거짓이면 위에 `<사유> — 판정은 대기열에 들어가며 처리되지 않으면 만료됩니다`(사유는 4.8절 `blocked`의 말 그대로: `트레이더 시작 중`·`시뮬레이션 종료`·`트레이더 응답 없음`) |
| `ApprovalCard`(`approval-card`) | 카드의 `ApprovalOut` | 번호, `summary_ko`, 의도 요약(`intent`: 종목, 매수·매도, 목적, 수량, 기준가·지정가, 가격 방식, 손절·익절 `%`), 예상 금액(`est_cost_krw`), 근거(`rationale_ko`), 실행 링크, 남은 시간(`approval-countdown`), `승인`(`btn-approve`) · `거부`(`btn-deny`) |

1. 남은 시간 = `max(0, round((parseInstant(expires_at) − useServerNow()) / 1000))`, 첫 틱 전에는 `remaining_s`. `APPROVAL_URGENT_S` 이하면 critical 톤. `APPROVAL_ANNOUNCE_AT_S`의 각 시점에 `aria-live="polite"`로 `승인 n번, n초 남음`을 한 번씩 알린다(매초 낭독하지 않는다).
2. 승인·거부는 각각 **한 번 클릭**이다(core `approval.decide`의 확인 수준 `none`). 카드마다 `useCommand('approval.decide')` 하나를 쓰고 `submit({ path: { approval_id }, body: { verdict } })`. 진행 중에는 두 버튼을 모두 끈다. `전체 승인`은 없다.
3. 낙관적으로 지우지 않는다: 종료 상태의 무효화가 목록을 다시 읽어 카드가 사라질 때까지 `처리 중`으로 남는다.
4. 0초가 되면 버튼을 끄고 `만료됨`을 보이고 `['approvals']`를 무효화한다.
5. `rejected`(이미 처리됐거나 만료 — F33)면 `q.approvals.detail(id)`를 읽어 `이미 <상태 라벨> 처리되었습니다(<resolved_by>)`를 카드에 보인다. 이 카드는 목록에서 빠져도 `닫기`를 누를 때까지 남긴다(거절된 까닭을 읽기 전에 사라지지 않게). 읽어 보니 아직 대기 중이면 `다시 판정`을 준다.
6. 카드의 자리가 바뀐 직후 `APPROVAL_SETTLE_MS` 동안은 두 버튼을 받지 않는다. 앞 카드가 빠지거나 더 급한 카드가 끼어드는 순간의 클릭이 다른 의도를 승인하지 않게 하려는 것이다. 뒤에 붙은 카드는 앞의 자리를 바꾸지 않으므로 상관없다.

### 6.10 `features/system` — `/system` (W2-28)

`?tab=status|jobs|reconcile|broker|calendar|config`(기본 `status`).

| 탭 컴포넌트 | 데이터 | 내용·명령 |
|---|---|---|
| `StatusTab` | `q.system.status()`, `q.system.backups()` | 구성(프로필, 환경, 모드, 빌드, 계좌(마스킹), 시계 종류·배속), heartbeat 표(구성요소 [A-OP-2], 프로세스, 상태, 나이 `age_s`, `stale`, 시작 시각, `detail`), 스트림 통계(`connections`/`max_connections`, `published`, `dropped_lossy`, `closed_too_slow`), `broker_limits`·`llm_breaker`·`canary`·`open_confirmed`는 `JsonView`. 버튼 `알림 시험 전송`(`notify.test`), `백업 실행`(`backup.run`). 백업 표(종류, 경로, 크기, 시각, 해시 — 내려받기 없음) |
| `JobsTab` | `q.system.jobs()`, `q.system.jobRuns({ trade_date })` | 오늘 일정: 작업, 예정, 상태, 유발, 소요, 건너뜀·오류 사유. `manual_allowed`면 `수동 실행`(`scheduler.run_job`). 아래에 날짜별 실행 이력 |
| `ReconcileTab` | `q.system.reconcileRuns(f, c)`, `q.system.reconcileDiffs({ open_only }, c)` | 머리: 범위 선택(`ORDERS`·`POSITIONS`·`FULL`) + `대사 실행`(`reconcile.run`). 실행 표(시작, 범위, 유발, 결과, 호출 수, 차이 수, 오류). 차이 표(`미해소만` 토글): 코드, 심각도, 종목, 주문 링크, 조치, 확인 횟수, 생성·해소 시각, 원장 값과 브로커 값을 나란히(`JsonView`). 미해소 행에 `해소` → `ResolveDiffDialog` |
| `BrokerTab` | `q.system.brokerCalls(f, c)`, `q.system.wireAssumptions()`, `q.system.feeSchedule()` | 호출 표(필터: 오류만, `api_id`, 주문): 시각, `api_id`, 레인, 전달 상태, HTTP 상태, 코드, 오류 종류, 소요. 와이어 스위치 표(이름, 설명, 타입, 값, 출처, 탐침 제안값 — `suggested_value`가 있고 값과 다르면 warning `탐침 제안값과 다름`). 적합성(`WireAssumptionsOut.conformance`: 최근 실행의 통과·실패·건너뜀, 결과 표: 탐침, 통과 여부(`null`은 `건너뜀`), 세부, 제안). 수수료·세율 표(`fmtRatePct`, 반올림, 최소 수수료, 적용 기간, 출처, 신뢰도 — `recall`·`expired`는 warning) |
| `CalendarTab` | `q.market.calendar(year)` | 연도 선택(`years`: 상태 `확정`·`예상`, 출처, 검증일), 날짜 표(`특이일만` 토글 기본 켬 = `kind`가 `normal`·`weekend`가 아닌 날): 날짜, 개장 여부, 종류, 개장·마감 시각, 메모. 행 `수정` → `CalendarDayDialog` |
| `ConfigTab` | `q.system.config()` | `api`·`trader` 두 표를 `section_title_ko`로 묶어: 이름, 설명, 타입, 값(서버가 가린 그대로), 기본값, 출처, `runtime`이면 `/risk` 링크. `trader_written_at`이 `null`이면 `트레이더가 아직 구성을 기록하지 않았습니다`(그때도 `trader`는 비지 않는다: 이름만 있고 값이 `null`인 항목이 온다 — `api.md` 9.6절) |
| `ResolveDiffDialog` | — | `reconcile.resolve_diff`. 선택 `브로커 값 채택` / `차단 유지`, 메모. 문구 두 줄: `브로커 값 채택: 차이를 닫고 종목 차단을 풉니다` / `차단 유지: 차이만 닫고 종목은 계속 막아 둡니다. 나중에 리스크 화면에서 풉니다`(어느 쪽도 원장의 수량을 바꾸지 않는다. 뒤의 것은 자동 차단을 `OPERATOR` 차단으로 바꾸므로 그때부터 `해제`할 수 있다 — `ops.md` 7.2절 D) |
| `CalendarDayDialog` | — | `calendar.set_day`. 필드: 개장 여부, 종류(`DayKind`), 개장·마감 시각(`HH:MM`), 메모. 문구 `오늘 이후의 일정과 장 판단에 바로 반영됩니다` |

이 화면의 `api_id`·스위치 이름·탐침 세부는 **서버가 준 데이터**다. 코드에는 와이어 글자를 적지 않는다(A7).

### 6.11 `features/activity` — `/activity` (W2-28)

`?tab=events|audit|commands|notifications`(기본 `events`).

| 탭 컴포넌트 | 데이터 | 내용 |
|---|---|---|
| `EventsTab` | `q.events.list(filter, cursor)`, `useLiveEvents()` | 필터: 토픽(`ChipToggleGroup`), 최소 심각도, 종목, 거래일. 행(`event-row`): 시각, 심각도, 토픽, `type`(고정폭), `summary_ko`, 종목 링크, 대상 링크. 펼치면 `payload` |
| `AuditTab` | `q.audit.list(f, c)` | 필터: 주체, 행위 접두사, 결과. 열: 시각, 행위, 결과, 주체, 출처, 대상, IP, 명령 번호(이 순서면 390px에서 무엇을 했고 허용됐는지가 먼저 보인다). 펼치면 `detail` |
| `CommandsTab` | `q.commands.list(f, c)` | 필터: 상태, 종류, 출처. 열: 생성 시각, 명령(`COMMANDS[type].label`, 없으면 `type`), 상태, 출처, 주체, 오류(`COMMAND_ERROR_LABEL` + `error_message`), 종료 시각. 펼치면 `payload`·`result` |
| `NotificationsTab` | `q.notifications.list(f, c)` | 필터: 상태, 종류. 열: 생성 시각, 종류, 상태, 시도 횟수, 전송 시각, 오류·버림 사유, 승인 id(`approval_id`). 펼치면 `text_html`을 **글자 그대로**(`TextBlock`, HTML로 그리지 않는다) |

`EventsTab`의 실시간 합치기:

1. 첫 페이지(`cursor = null`)에서만 한다. 보이는 목록 = `useLiveEvents()` 가운데 필터에 맞고 `id`가 조회 목록의 최댓값보다 큰 것 + 조회 목록(`id`로 중복 제거, 최신 먼저). `['events']`는 토픽으로 무효화되지 않으므로(4.5절) 조회 목록은 폴링과 포커스 때만 새로 온다. 목록을 읽은 뒤 버퍼(`ACTIVITY_BUFFER_SIZE`)가 넘쳤으면 곧바로 다시 읽는다(배속 시계에서는 60초에 500건을 넘을 수 있고, 밀려난 이벤트는 목록에도 없어 표시 없이 빠진다).
2. `목록 일시정지` 토글(`events-pause`. 상태 줄의 거래 `일시정지`와 이름이 겹치지 않게): 켜면 그 시점의 목록을 고정하고 `새 이벤트 n건`을 보인다. 끄면 합친다.
3. 스트림이 `reset`되면 버퍼가 비고 조회가 다시 읽힌다(자동).
4. 대상 링크는 **payload의 id**로 건다. 앞의 것부터 하나만: `payload.order_id`가 있으면 `주문 <id>` → `/orders?order=<id>` / `payload.intent_id`가 있으면 `의도 <id>` → `/orders/<id>` / `payload.run_id`가 있으면 `실행 <id>` → `/decisions/<id>`. 셋 다 없으면 `subject`를 글자 그대로 보인다(그 행의 종목과 같으면 생략). `EventOut.subject`는 `17`, `005930`처럼 **접두사가 없는 맨 id**라서(아키텍처 6.7절, core `NewEvent.subject`) 종류를 거기서 읽을 수 없다. 테스트 표본에도 접두사를 붙이지 않는다.

명령 없음.

## 7. 발표용 보기 (삭감 ⑤)

`/decisions/:runId?view=present` — 판단 한 건을 한 장으로 보여 주는 읽기 전용 화면이다(설계서·발표 자료의 화면 갈무리용).

| 담당 | 하는 일 |
|---|---|
| W1-07 `app/AppShell.tsx` | `useQueryParam('view', '')`가 `present`면 배너·상태 줄·내비게이션·토스트·승인함을 그리지 않고 `<main>`만 그린다. effect로 `document.documentElement.classList`에 `theme-light`를 더하고 정리에서 뺀다. 스트림과 `VersionSkewBanner`는 유지한다 |
| W1-09 `index.css` | `.theme-light` 토큰(5.1절), `@media print { @page { size: A4 landscape; margin: 12mm } .no-print { display: none } }` |
| W2-26 `RunPresentation.tsx`(`present-view`) | 아래 배치. 데이터는 `q.runs.detail(runId)` + `q.runs.snapshot(runId)` |

배치(위에서 아래로, 한 화면 1280×720에 들어가게):

1. 제목 줄: `판단 기록 — <fmtDate(trade_date)> <fmtTimeShort(started_at)>`, 오른쪽에 환경·모드 문구(3.10절 표 — 모의투자 화면이 실전으로 오해되지 않게)와 `.no-print` 버튼 `인쇄`(`window.print()`)·`일반 보기`(질의를 지운다).
2. 네 칸: ① **입력** — 스냅샷 기준 시각 `as_of`, `token_estimate`, `rendered_text`의 앞 `PRESENT_INPUT_CHARS`자 ② **모델 판단** — 모델 이름, 시장 관점, `summary_ko`, 항목 표(종목, 행동, 확신도, 근거 `text_ko`, 근거 꼬리표) ③ **검증·리스크** — 항목의 `result`·`reject_reason`, 의도의 상태·사유 ④ **결과** — 의도의 결과·체결 수량·체결 금액, 결과 라벨(`outcomes`)이 있으면 구간별 `net_ret_pct`.
3. 바닥 줄: `run_id`, `decision_id`, `snapshot_id`, 첫 모델 호출의 `request_hash` 앞 12자 — 원장에서 추적할 수 있는 식별자다.

명령·봉 차트·실시간 강조는 없다. 실행 없이 연 `/decisions?view=present`는 질의를 지워 목록으로 돌린다(셸이 메뉴를 감춰 나갈 길이 없다). 삭감 ⑤가 결정되면 `RunPresentation`과 `AppShell`의 분기를 만들지 않고 `?view=present`는 무시한다(일반 상세).

## 8. 한국어 라벨 사전 (`lib/labels.ts`, W1-07)

### 8.1 규칙

- 사전은 W1-07이 `lib/labels.ts`에 구현한다(기능 패키지는 거기서 가져다 쓰고, 표에 없는 라벨이 필요하면 자기 폴더에 두지 않고 요청한다). 스키마에 있는 enum은 `export const X_LABEL = { … } satisfies Record<Schemas['X'], string>`로 적는다 — core에 값이 늘면 타입 검사가 실패한다. 생성된 스키마에 그 enum 이름이 없으면(인라인 합집합으로 나온 경우) 필드 타입에서 뽑아 쓴다(예: `Schemas['OrderOut']['state']`).
- 타입이 `string`인 필드(`state_reason`, `reason_code`, `auto_release`, 검증 오류 `type`, heartbeat `component`)는 `Record<string, string>` + `labelOf`(없으면 값 그대로).
- 톤 표(`*_TONE`)는 `Record<…, Tone>`이고 없는 값은 `neutral`.
- 라벨이 없는(값을 그대로 보이는) enum: `QuoteSource`, `BarInterval`, `Rounding`, `CallLane`, `NotificationOp`, `ProcessKind`, `OrderActionKind`, `SettingKind`.
- 용어: intent = `의도`, decision = `판단`, run = `실행`, reconcile = `대사`, position plan = `보호 계획`, kill = `긴급 정지`, pause = `일시정지`, resume = `재개`, reset = `초기화`, flatten = `전량 청산`, block = `차단`, ledger = `원장`, trader = `트레이더`. 매수·매도, 상승·하락, 손절·익절은 이 말만 쓴다.

### 8.2 enum 라벨

| 상수(`Schemas[…]`) | 값 = 라벨 |
|---|---|
| `TRADING_STATE_LABEL`(`TradingState`) | RUNNING=실행 중, PAUSED=일시정지, HALTED=자동 중단, KILLED=긴급 정지 |
| `TRADING_STATE_TONE` | RUNNING=good, PAUSED=warning, HALTED=serious, KILLED=critical |
| `STATE_REASON_LABEL`(`StateReason`) | operator=운영자 일시정지, startup=시작 직후 대기, fresh_ledger=새 원장, market_not_open=장 개시 미확인, daily_loss=일일 손실 한도, consecutive_losses=연속 손실, drawdown=낙폭 한도, reconcile_mismatch=대사 불일치, execution_fault=실행 계층 장애, order_path_fault=주문 경로 장애, broker_auth=브로커 인증 실패, ledger_fault=원장 장애, crash_loop=반복 비정상 종료, calendar_missing=거래일 캘린더 없음, operator_kill=운영자 긴급 정지, account_mismatch=계좌 불일치 |
| `AUTO_RELEASE_LABEL`(문자열) | next_trading_day=다음 거래일에 자동 해제, calendar_row=캘린더가 등록되면 자동 해제, open_confirmed=장 개시가 확인되면 자동 해제. `null`이면 그 사유의 `state`로 가른다: `PAUSED`=재개하면 풀림(`RESUME_RELEASE_LABEL`), 그 밖=수동 초기화 필요(`NO_AUTO_RELEASE_LABEL`) — 일시정지의 사유는 `trading.resume`이 지우고 `trading.reset`은 그 상태에서 거절된다 |
| `SESSION_PHASE_LABEL`(`SessionPhase`) | CLOSED_DAY=휴장일, PRE_OPEN=장 시작 전, OPENING_AUCTION=시가 동시호가, CONTINUOUS=정규장, CLOSING_AUCTION=종가 동시호가, POST_CLOSE=장 마감 후 |
| `DAY_KIND_LABEL`(`DayKind`) | normal=정상, late_open=지연 개장, early_close=조기 마감, special=특별 일정, weekend=주말, holiday=공휴일, year_end_closed=연말 휴장, manual_closed=수동 휴장 |
| `ENV_LABEL`(`KiwoomEnv`) / `TRADING_MODE_LABEL` / `CLOCK_KIND_LABEL` | sim=시뮬레이터, mock=모의투자, prod=실전투자 / live=주문 전송, paper=주문 미전송 / system=실시간, scaled=배속, virtual=가상 |
| `SIDE_LABEL` / `ORDER_TYPE_LABEL` / `MARKET_LABEL` / `INSTRUMENT_CLASS_LABEL` | BUY=매수, SELL=매도 / LIMIT=지정가, MARKET=시장가 / KOSPI=코스피, KOSDAQ=코스닥 / STOCK=주식, ETF=ETF, ETN=ETN |
| `INSTRUMENT_FLAG_LABEL`(`InstrumentFlag`) | administrative=관리종목, investment_caution=투자주의, investment_warning=투자경고, investment_risk=투자위험, overheated=단기과열, trading_halt=거래정지, liquidation=정리매매, unfaithful_disclosure=불성실공시, new_listing=신규상장, preferred=우선주, spac=스팩, credit_restricted=신용 제한, other=기타 |
| `WATCH_ROLE_LABEL` / `CALENDAR_STATUS_LABEL` | trade=매매 후보, regime=시장 지표, holding=보유 / final=확정, projected=예상 |
| `INTENT_SOURCE_LABEL`(`IntentSource`) | AGENT=에이전트, STOP=보호 청산, MANUAL=수동, EOD=장 마감 정리, RECOVERY=복구 |
| `INTENT_PURPOSE_LABEL`(`IntentPurpose`) | ENTRY=진입, EXIT_DISCRETIONARY=판단 청산, EXIT_PROTECTIVE=보호 청산, EXIT_MANUAL=수동 청산, EXIT_EOD=마감 청산 |
| `INTENT_STATE_LABEL`(`IntentState`) | RISK_REJECTED=리스크 거절, AWAITING_APPROVAL=승인 대기, APPROVED=승인됨, DENIED=거부됨, EXPIRED=만료, CANCELED=취소됨, SHADOWED=기록만(페이퍼), SUBMITTING=주문 진행 중, DONE=완료 |
| `INTENT_STATE_TONE` | AWAITING_APPROVAL=warning, APPROVED=info, SHADOWED=info, SUBMITTING=info |
| `INTENT_RESULT_LABEL`(`IntentResult`) | FILLED=전량 체결, PARTIALLY_FILLED=일부 체결, UNFILLED=미체결 종료, BROKER_REJECTED=브로커 거절, NOT_SENT=미전송 |
| `INTENT_REASON_LABEL`(문자열) | approval_denied=승인 거부, approval_expired=승인 만료, valid_until_passed=유효 시한 경과, run_abandoned=실행 중단, trading_killed=긴급 정지, trading_paused=일시정지, trading_halted=자동 중단, operator_cancel=운영자 취소, shutdown_drain=종료 정리, session_closed=장 종료, paper_mode=페이퍼 모드, chain_finished=주문 사슬 종료 |
| `ORDER_STATE_LABEL`(`OrderState`) | PENDING_SUBMIT=전송 대기, SUBMITTING=전송 중, SUBMITTED=접수, PARTIALLY_FILLED=부분 체결, CANCEL_PENDING=취소 중, UNKNOWN=상태 미상, FILLED=체결 완료, CANCELED=취소됨, REJECTED=거절, EXPIRED=만료, NOT_SENT=미전송 |
| `ORDER_STATE_TONE` | UNKNOWN=critical, REJECTED=serious, CANCEL_PENDING=warning, PARTIALLY_FILLED=info, SUBMITTED=info, FILLED=good |
| `ORDER_REASON_LABEL`(문자열) | limiter_timeout=호출 한도 대기 초과, resend_exhausted=재전송 소진, kill_before_send=전송 전 긴급 정지, shutdown_before_send=전송 전 종료, market_before_send=전송 전 시장 조건(장 마감·VI·거래정지), recovery_not_sent=복구: 미전송 확인, recovery_unknown=복구: 미상, shutdown_inflight=전송 중 종료, ambiguous=응답 모호, rate_limited_refusal=호출 한도 거절, tripwire=안전장치 발동, broker_rejected=브로커 거절, broker_side=브로커 측 처리, absent_proven=부재 확인, eod_expired=장 마감 만료, cancel_confirmed=취소 확인, operator_adopt=운영자 채택, operator_declared_absent=운영자 부재 확정 |
| `ORDER_ATTRIBUTION_LABEL` | certain=확정, adopted=채택, ambiguous=모호, late_adopted=늦은 채택 |
| `CANCEL_REASON_LABEL`(`CancelReason`) | STALE=오래된 주문, TTL=유효 시간 경과, REPRICE=가격 재조정, EOD=장 마감, PREEMPT=청산 우선, OPERATOR=운영자, KILL=긴급 정지, SHUTDOWN=종료, DUPLICATE=중복 |
| `ORDER_ACTION_STATE_LABEL` | PENDING=대기, SENDING=전송 중, ACKED=접수, REJECTED=거절, UNKNOWN=미상, NOT_SENT=미전송, CONFIRMED=확인됨, MOOT=불필요 |
| `FILL_KIND_LABEL` / `FILL_SOURCE_LABEL` | EXEC=체결, ADJ=정정 / ws=실시간, rest=조회, recovery=복구, rest_trueup=조회 보정, eod_audit=마감 점검 |
| `FEE_TAX_SOURCE_LABEL` / `DELIVERY_LABEL` | estimated=추정, broker=브로커 확정, missing=없음 / NOT_SENT=미전송, AMBIGUOUS=모호, RESPONDED=응답 받음 |
| `RISK_STAGE_LABEL` / `RISK_DECISION_LABEL` / `RULE_OUTCOME_LABEL` | GATE=사전 심사, PRESUBMIT=전송 직전 / APPROVE=통과, APPROVE_REDUCED=축소 통과, REJECT=거절 / PASS=통과, CLAMP=조정, REDUCE=축소, REJECT=거절, SKIP=해당 없음 |
| `PRICE_STYLE_LABEL`(`PriceStyle`) | MARKETABLE_LIMIT=즉시 체결 지정가, PASSIVE_LIMIT=대기 지정가, EXIT_NORMAL=일반 청산, EXIT_URGENT=긴급 청산 |
| `SIZE_CONSTRAINT_LABEL`(`SizeConstraint`) | requested=요청 수량, risk=거래당 위험, weight=종목 비중, exposure=총 노출, cash=현금, liquidity=유동성, turnover=거래대금, order=주문 금액 한도, canary=카나리, sellable=매도 가능 수량 |
| `APPROVAL_STATUS_LABEL`(`ApprovalStatus`) / `APPROVAL_VERDICT_LABEL` | pending=대기, approved=승인, denied=거부, expired=만료, canceled=취소 / approve=승인, deny=거부 |
| `RUN_KIND_LABEL` / `RUN_STATUS_LABEL` | cycle=정기, manual=수동 / RUNNING=실행 중, WAITING_APPROVAL=승인 대기, DONE=완료, FAILED=실패, SKIPPED=건너뜀, ABANDONED=중단됨 |
| `RUN_OUTCOME_LABEL`(`RunOutcome`) | ACTED=주문 의도 생성, NO_ACTION=조치 없음, LLM_HOLD=모델 보류, SKIPPED=건너뜀, STALE=시한 초과 폐기, ERROR=오류 |
| `SKIP_REASON_LABEL`(`SkipReason`) | llm_mode_off=판단 꺼짐, trading_killed=긴급 정지, not_in_session=장중 아님, account_stale=계좌 정보 오래됨, market_data_stale=시세 오래됨, llm_budget_exhausted=LLM 예산 소진, nothing_to_decide=판단 대상 없음, no_material_change=의미 있는 변화 없음 |
| `DECISION_STATUS_LABEL`(`DecisionStatus`) | OK=정상, TIMEOUT=시간 초과, REFUSED=모델 거부, TRUNCATED=응답 잘림, SCHEMA_FAILED=스키마 불일치, INVALID_OUTPUT=검증 실패, EMPTY_OUTPUT=빈 응답, UNEXPECTED_STOP=예상 밖 종료, RATE_LIMITED=호출 한도, REQUEST_REJECTED=요청 거절, API_ERROR=API 오류, CONNECTION_ERROR=연결 오류, CANCELLED=취소됨, DISABLED=비활성, BREAKER_OPEN=차단기 열림, STALE_DISCARDED=시한 초과 폐기, INTERNAL_ERROR=내부 오류 |
| `DECISION_RECORD_STATUS_LABEL` / `DECISION_ITEM_KIND_LABEL` | OK=모델 판단, HOLD_FALLBACK=보류 대체 / E=진입 후보, H=보유 종목 |
| `DECISION_ACTION_LABEL` / `ITEM_RESULT_LABEL` | ENTER=진입, HOLD=보류, TIGHTEN_STOP=손절 조임, REDUCE_HALF=절반 축소, EXIT=청산 / ACCEPTED=채택, CLAMPED=조정 채택, REJECTED=기각, IMPLICIT=암묵 보류 |
| `CONVICTION_LABEL` / `SIZE_BUCKET_LABEL` / `ENTRY_STYLE_LABEL` | low=낮음, medium=보통, high=높음 / quarter=1/4, half=1/2, full=전체 / marketable_limit=즉시 체결, passive_limit=대기 |
| `MARKET_VIEW_LABEL` / `DATA_QUALITY_LABEL` | risk_on=위험 선호, neutral=중립, risk_off=위험 회피 / ok=정상, stale_or_missing=오래됨·누락, inconsistent=불일치 |
| `EVIDENCE_TAG_LABEL`(`EvidenceTag`) | trend=추세, breakout=돌파, pullback=눌림, momentum=모멘텀, volume=거래량, vwap=VWAP, orderbook=호가, regime=시장 국면, stop_near=손절 근접, target_near=목표 근접, cost=비용, time_in_trade=보유 기간, data_quality=데이터 품질 |
| `OUTCOME_HORIZON_LABEL` | 15m=15분 뒤, 60m=60분 뒤, close=종가, 1d=1거래일 뒤, 3d=3거래일 뒤 |
| `PLAN_STATE_LABEL` / `STOP_KIND_LABEL` / `PLAN_ORIGIN_LABEL` | ACTIVE=감시 중, EXITING=청산 중, CLOSED=종료 / initial=초기, tightened=조임, breakeven=본전, trailing=추적 / decision=판단, default=기본값, manual=수동 |
| `PLAN_EVENT_LABEL`(`PlanEventKind`) / `POSITION_ORIGIN_LABEL` | open=계획 시작, tighten=손절 조임, breakeven=본전 이동, trail=추적 갱신, trigger=발동, rearm=재무장, close=종료, manual=수동 변경 / AGENT=에이전트, EXTERNAL=외부 |
| `RECONCILE_SCOPE_LABEL` / `RECONCILE_TRIGGER_LABEL` | ORDERS=주문, POSITIONS=잔고, FULL=전체, EOD=마감 / schedule=정기, event=이벤트, command=수동, startup=시작, ensure_fresh=신선도 확인, pre_market=장 전, close=장 마감 |
| `RECONCILE_OUTCOME_LABEL`(+`_TONE`) | CLEAN=일치(good), HEALED=자동 보정(info), BLOCKING=차단 차이(critical), FAILED=실패(serious) |
| `DIFF_CODE_LABEL`(`DiffCode`) | FOREIGN_ORDER=외부 주문, ORDER_MISMATCH=주문 불일치, FILL_GAP=체결 누락, FILL_EXCESS=체결 초과, SIDE_MISMATCH=매매 방향 불일치, POSITION_MISMATCH=잔고 불일치, UNEXPECTED_POSITION=예상 밖 보유, CASH_DIFF=예수금 차이 |
| `DIFF_SEVERITY_LABEL` / `DIFF_ACTION_LABEL` | info=정보, warning=주의, blocking=차단 / healed=보정됨, blocked=종목 차단, halted=거래 중단, recorded=기록만 |
| `SYMBOL_BLOCK_REASON_LABEL`(`SymbolBlockReason`) | UNKNOWN_ORDER=미상 주문, FOREIGN_ORDER=외부 주문, POSITION_MISMATCH=잔고 불일치, UNEXPECTED_POSITION=예상 밖 보유, SIDE_MISMATCH=방향 불일치, FILL_EXCESS=체결 초과, LATE_ADOPTION=늦은 채택, AMBIGUOUS_ADOPTION=모호한 채택, TRIPWIRE=안전장치, SYMBOL_REJECTED=종목 거절, OPERATOR=운영자 |
| `BLOCK_SCOPE_LABEL` / `FLATTEN_SCOPE_LABEL` / `CANCEL_SCOPE_LABEL` | ALL=전체, ENTRY=신규 진입만 / all=전 종목, symbol=한 종목 / all=전체 미체결, entries=진입 주문만 |
| `EXIT_URGENCY_LABEL` / `RESOLVE_ACTION_LABEL` / `DIFF_RESOLVE_LABEL` | normal=보통, urgent=긴급 / adopt=브로커 주문으로 채택, declare_absent=브로커에 없음으로 확정 / accept_broker=브로커 값 채택, keep_block=차단 유지 |
| `COMMAND_STATUS_LABEL`(+`_TONE`) | pending=대기열(info), running=실행 중(info), succeeded=성공(good), failed=실패(serious), rejected=거절(serious), expired=만료(warning) |
| `COMMAND_SOURCE_LABEL` / `AUDIT_OUTCOME_LABEL` | dashboard=대시보드, telegram=텔레그램, cli=CLI, system=시스템 / ok=성공, denied=거부, error=오류 |
| `SEVERITY_LABEL`(+`_TONE`) | debug=디버그(neutral), info=정보(neutral), notice=알림(info), warning=주의(warning), error=오류(serious), critical=치명(critical) |
| `COMPONENT_STATUS_LABEL`(+`_TONE`) | starting=시작 중(info), ok=정상(good), degraded=저하(warning), down=중단(critical), stopping=종료 중(info), stopped=종료됨(neutral), disabled=비활성(neutral) |
| `COMPONENT_LABEL`(문자열) | trader=트레이더, api=API, broker=브로커, stream=시세 스트림, scheduler=스케줄러, agent=에이전트, telegram=텔레그램 |
| `JOB_LABEL`(`JobId`) | plan_day=일정 수립, morning_notice=아침 알림, broker_warmup=브로커 예열, pre_market=장 전 점검, market_open_check=개장 확인, intraday_cycle=장중 판단, pre_close=마감 전 정리, close=장 마감 처리, eod_report=일일 리포트, maintenance_daily=일일 정비 |
| `JOB_TRIGGER_LABEL` / `JOB_RUN_STATUS_LABEL` | schedule=예약, catch_up=따라잡기, manual=수동, boot=시작, virtual=가상 시계 / running=실행 중, ok=완료, skipped=건너뜀, error=오류, missed=놓침, interrupted=중단됨 |
| `NOTIFICATION_STATUS_LABEL` | pending=대기, sending=전송 중, sent=전송됨, failed=실패, dropped=버림 |
| `ARTIFACT_KIND_LABEL`(`ArtifactKind`) | backup_ledger=원장 백업, backup_checkpoints=체크포인트 백업, export_md=내보내기(MD), export_csv=내보내기(CSV), daily_report_md=일일 리포트(MD), conformance_jsonl=적합성 기록, other=기타 |
| `SETTING_SOURCE_LABEL` / `RATE_SOURCE_LABEL` / `RATE_CONFIDENCE_LABEL` | default=기본값, env=환경 변수, runtime=런타임 변경 / seed=내장값, operator=운영자 입력, calibrated=보정값 / verified=검증됨, recall=미검증 기억값, measured=실측, expired=기한 지남 |
| `TOPIC_LABEL`(문자열. 4.5절의 19개 토픽) | system=시스템, trading=거래 상태, command=명령, scheduler=스케줄러, market=시장, agent=에이전트, risk=리스크, approval=승인, intent=의도, order=주문, fill=체결, position=포지션, account=계좌, reconcile=대사, broker=브로커, security=보안, notify=알림, report=리포트, conformance=적합성 |
| `SETTING_CHOICE_LABEL`(키 → 값 → 라벨) | `APPROVAL_MODE`: manual=전부 수동 승인, manual_above=문턱 금액 초과만 수동, auto=자동 승인 / `LLM_MODE`: off=판단 끔, rules=규칙 기반, llm=LLM |

**톤 표**(위에 톤이 함께 적힌 것 말고도 다음이 있다). 코드에서는 같은 이름의 `*_LABEL` 바로 뒤에 둔다. 기능 폴더에 같은 표를 따로 두지 않는다 — 한쪽만 고치면 같은 상태가 화면마다 다른 색이 된다.

| 상수 | 값 = 톤 |
|---|---|
| `INTENT_RESULT_TONE` / `PLAN_STATE_TONE` | FILLED=good, PARTIALLY_FILLED=info, UNFILLED=neutral, BROKER_REJECTED=serious, NOT_SENT=warning / ACTIVE=good, EXITING=warning, CLOSED=neutral |
| `ORDER_ACTION_STATE_TONE` / `DELIVERY_TONE` | PENDING=neutral, SENDING=info, ACKED=info, REJECTED=serious, UNKNOWN=critical, NOT_SENT=neutral, CONFIRMED=good, MOOT=neutral / NOT_SENT=neutral, AMBIGUOUS=warning, RESPONDED=neutral |
| `RISK_DECISION_TONE` / `RULE_OUTCOME_TONE` | APPROVE=good, APPROVE_REDUCED=warning, REJECT=serious / PASS=neutral, CLAMP=info(판정을 바꾸지 않는다), REDUCE=warning, REJECT=serious, SKIP=neutral |
| `APPROVAL_STATUS_TONE` | pending=warning, approved=good, denied=serious, expired=warning, canceled=neutral |
| `RUN_STATUS_TONE` / `RUN_OUTCOME_TONE` | RUNNING=info, WAITING_APPROVAL=warning, DONE=neutral, FAILED=serious, SKIPPED=neutral, ABANDONED=warning / ACTED=info, NO_ACTION=neutral, LLM_HOLD=neutral(옆의 대체 사유 칩이 경고한다), SKIPPED=neutral, STALE=warning, ERROR=serious |
| `DECISION_STATUS_TONE` / `DATA_QUALITY_TONE` | OK=good, 나머지 전부 warning / ok=neutral, stale_or_missing=warning, inconsistent=warning |
| `DECISION_ACTION_TONE` / `ITEM_RESULT_TONE` | HOLD=neutral, 나머지 전부 info / ACCEPTED=good, CLAMPED=info, REJECTED=warning, IMPLICIT=neutral |
| `DIFF_SEVERITY_TONE` / `JOB_RUN_STATUS_TONE` | info=neutral, warning=warning, blocking=critical / running=info, ok=good, skipped=neutral, error=serious, missed=warning, interrupted=warning |
| `AUDIT_OUTCOME_TONE` / `NOTIFICATION_STATUS_TONE` | ok=good, denied=warning, error=serious / pending=info, sending=info, sent=good, failed=serious, dropped=warning |
| `RATE_CONFIDENCE_TONE` / `CALENDAR_STATUS_TONE` | verified=good, measured=good, recall=warning, expired=warning / final=good, projected=warning |

**문자열 사전**(필드의 타입이 `string`이라 `Record<string, string>`이다. 모르는 값은 받은 그대로 보인다):

| 상수 | 값 = 라벨 |
|---|---|
| `RULE_LABEL`(아키텍처 10.1절의 규칙 번호) | B00=카나리 제한, B01=거래 상태, B02=진입 허용, B03=진입 시간대, B04=시스템 상태, B05=일일 손실, B06=낙폭, B07=연속 손실, B08=진입 횟수, B09=시장 국면, B10=종목 자격, B11=종목 상태, B12=시세 신선도, B13=가격 범위, B14=스프레드, B15=유동성, B16=보유 종목 수, B17=재진입 제한, B18=확신도, B19=가격 이탈, B20=손절 폭, B21=손익비, B22=비용 대비 기대, B23=보유 기간, B30=수량 산정, B40=가격 산정, B50=현금, B60=승인 여부, S01=거래 상태, S02=주문 시간대, S03=보유 확인, S04=매도 가능 수량, S05=종목 상태, S06=진행 중 주문, S07=최소 보유 시간, S08=종목 차단, S09=시세 신선도, S10=가격 산정, P1=거래 상태, P2=의도 유효 시한, P3=주문 시간대, P4=종목 상태, P5=시세 신선도, P6=가격 재확인, P7=자금과 수량, P8=진행 중 주문, P9=절대 한도 |
| `EXIT_SKIP_REASON_LABEL`(`ops.md` 7.2절 A의 사유와 거절의 `detail.why`) | already_exiting=이미 청산 중, preempt_unconfirmed=앞선 주문의 취소 미확인, blocked=전송 보류, rejected=브로커 거절, not_sent=미전송, error=처리 오류, safe_mode=안전 모드, account_mismatch=계좌 불일치 |
| `ITEM_REJECT_LABEL`(`agent.md` 6.1절의 규칙) | not_finite=숫자가 아닌 값, entries_not_allowed=신규 진입이 막힌 상태, data_quality=입력 데이터 품질 미달, missing_value=새 손절 값 없음, no_stop=비교할 손절가 없음, not_tighter=지금 손절보다 느슨함, over_cycle_limit=사이클당 진입 수 초과 |
| `RUN_STEP_LABEL`(`RunOut.timings`의 키) | pre=입력 준비, decide=모델 판단, total=전체 |
| `JOB_SKIP_REASON_LABEL`(`ops.md` 4.2.3절의 가드) | manual_not_allowed=수동 실행할 수 없는 작업, calendar_missing=캘린더 없음, closed_day=휴장일, not_continuous=정규장 아님, trading_killed=긴급 정지, safe_mode=안전 모드, account_mismatch=계좌 불일치, open_unconfirmed=개장 미확인, open_already_confirmed=개장 이미 확인됨, overlap=앞 실행이 아직 도는 중 |
| `NOTIFICATION_KIND_LABEL`(이벤트가 만든 알림은 이벤트 `type` 그대로라 여기에 없다) | reply=텔레그램 답장, test=시험 전송, morning_notice=아침 알림, command.confirm=명령 확인, command.result=명령 결과 |
| `NOTIFICATION_DROP_REASON_LABEL` | superseded=새 알림으로 대체, expired=시한 지남, max_attempts=재시도 한도 초과, rejected=텔레그램이 거절, overflow=대기열이 넘쳐 폐기 |
| `AUDIT_ACTION_LABEL`(core `AUDIT_ACTION_*`) | login=로그인, logout=로그아웃, login_lockout=로그인 잠금. 그 밖은 `command:<종류>`이고 뒤쪽을 `COMMANDS[<종류>].label`로 보인다 |

사유를 글자로 바꾸는 함수(사전과 함께 `lib/labels.ts`에 둔다. 번호와 코드는 로그·텔레그램과 맞춰 볼 수 있게 이름과 함께 남긴다):

```ts
export function ruleName(id: string): string                 // 'B14' → 'B14 스프레드'. 모르는 번호는 받은 그대로
export function intentReason(reason: string | null): string  // OrderIntent.state_reason: 규칙 번호면 ruleName, 아니면 labelOf(INTENT_REASON_LABEL, reason)
export function exitSkipReason(code: string): string         // 청산을 내지 못한 사유(IntentIdsResult.skipped의 값, 거절된 명령의 detail.why): 규칙 번호면 ruleName → EXIT_SKIP_REASON_LABEL → INTENT_STATE_LABEL[대문자로 바꾼 코드] → 받은 그대로
export function rejectLabel(reason: string): string | null   // DecisionItem.reject_reason 'V7 over_cycle_limit' → 번호를 떼고 ITEM_REJECT_LABEL에서 찾는다. 모르면 null
```

**`REPORT_KEY_LABEL`**(문자열 사전. 6.7절 `ReportBlockView`가 `labelOf`로 읽는다). `notify_reporting.md` 5.4.2절의 스칼라·표·열 이름 전부다. 같은 키는 어느 블록에서나 같은 이름이다. 거기에 키가 늘면 여기에 한 줄을 더한다(빠져도 키 이름이 그대로 보일 뿐 화면은 깨지지 않는다).

| 블록 | 키 = 라벨 |
|---|---|
| 요약 | start_equity_krw=시작 자산, end_equity_krw=종료 자산, return_pct=수익률, realized_pnl_krw=실현 손익, unrealized_pnl_krw=평가 손익, fees_krw=수수료, taxes_krw=세금, turnover_krw=거래대금, n_entries=진입 수, n_exits=청산 수, n_round_trips=왕복 거래 수, n_wins=이익 거래 수, n_losses=손실 거래 수, win_rate_pct=승률, max_drawdown_pct=최대 낙폭, n_cycles=판단 주기 수, n_llm_calls=모델 호출 수, llm_cost_usd_micros=모델 비용, equity_curve=자산 곡선, point_at=시각, equity_krw=총자산, cash_krw=현금, exposure_krw=노출 금액 |
| 거래 | n_orders=주문 수, n_filled_orders=체결된 주문 수, n_fills=체결 수, orders=주문, order_id=주문 번호, created_at=생성 시각, symbol=종목 코드, name=종목명, side=매매 방향, purpose=목적, order_type=주문 유형, qty=수량, limit_price=지정가, filled_qty=체결 수량, avg_fill_price=평균 체결가, state=상태, state_reason=사유, fee_krw=수수료, tax_krw=세금, round_trips=왕복 거래, position_id=포지션 번호, exit_qty=청산 수량, closed=청산 완료, open_positions=보유 포지션, avg_cost=평균 단가, stop_price=손절가, tp_price=익절가, opened_at=진입 시각 |
| 판단 | n_runs=실행 수, n_acted=의도를 만든 실행, n_no_action=조치 없음, n_llm_hold=모델 보류, n_skipped=건너뜀, n_stale=시한 초과 폐기, n_error=오류, n_fallback=보류로 대체된 판단, items=판단 항목, decided_at=판단 시각, slot=슬롯, action=조치, result=결과, conviction=확신도, reject_reason=기각 사유, intent_id=의도 번호, text_ko=근거, selection_value=선택의 가치, horizon=구간, n_selected=선택 표본 수, mean_selected_net_pct=선택 평균 순수익률, n_baseline=비교 표본 수, mean_baseline_pct=비교 평균 수익률, value_pct=선택 가치, note_ko=비고, skips=건너뛴 실행, skip_reason=건너뛴 사유 |
| 리스크 | n_intents=의도 수, n_gate_approved=사전 심사 통과, n_gate_reduced=사전 심사 축소, n_gate_rejected=사전 심사 거절, n_presubmit_rejected=전송 직전 거절, n_approvals_requested=승인 요청, n_approvals_approved=승인, n_approvals_denied=거부, n_approvals_expired=승인 만료, n_protective_exits=보호 청산 수, rejections=거절 사유, stage=단계, reason_code=사유 코드, n_verdicts=판정 수, state_changes=거래 상태 변화, changed_at=변경 시각, from_state=이전 상태, to_state=바뀐 상태, reasons_ko=사유, actor=주체, blocks=종목 차단, reason=사유, scope=범위 |
| 비용 | cost_of_turnover_pct=거래대금 대비 비용, fee_check=수수료 점검, instrument_class=종목 종류, amount_krw=체결 금액, effective_rate=실효 요율, schedule_rate=적용 요율, schedule_source=요율 출처, matches=일치, proposed_rate=제안 요율, tax_check=세금 점검, market=시장, llm_usage=모델 사용량, provider=제공자, model=모델, n_calls=호출 수, n_failed=실패 수, input_tokens=입력 토큰, output_tokens=출력 토큰, cost_usd_micros=비용 |
| 사건, 공통 | n_warnings=주의 수, n_errors=오류 수, n_unknown_orders=상태 미상 주문 수, n_blocking_diffs=차단 차이 수, n_job_errors=작업 오류 수, n_notifications_dropped=버려진 알림 수, events=사건, event_at=시각, severity=심각도, type=종류, summary_ko=내용, jobs=작업, job_id=작업, status=상태, started_at=시작 시각, duration_ms=소요(ms), error_type=오류 종류, diffs=대사 차이, code=코드, notes=메모 |

### 8.3 오류 문구

| 상수 | 값 = 문구 |
|---|---|
| `API_ERROR_LABEL`(`ApiErrorCode`) | bad_request=요청 형식이 올바르지 않습니다, unauthenticated=로그인이 필요합니다, origin_rejected=허용되지 않은 접속 주소입니다, csrf_failed=보안 토큰이 맞지 않습니다, not_found=대상을 찾을 수 없습니다, idempotency_key_reuse=요청 키가 다른 요청에 쓰였습니다, expectation_failed=서버 프로필이 화면과 다릅니다, payload_too_large=요청이 너무 큽니다, unsupported_media_type=지원하지 않는 형식입니다, validation_error=입력값을 확인하세요, idempotency_key_required=요청 키가 없습니다, login_throttled=로그인 시도가 너무 많습니다, internal_error=서버 오류가 발생했습니다, ledger_unavailable=원장이 잠시 응답하지 않습니다, shutting_down=서버가 종료 중입니다, trader_unavailable=트레이더가 응답하지 않습니다, login_unavailable=대시보드 로그인이 설정되지 않았습니다, network=서버에 연결할 수 없습니다, invalid_response=서버 응답을 해석할 수 없습니다 |
| `COMMAND_ERROR_LABEL`(`CommandErrorCode`) | invalid_payload=요청 내용이 올바르지 않습니다, unknown_type=알 수 없는 명령입니다, state_forbidden=현재 거래 상태에서는 할 수 없습니다, precondition_failed=전제 조건이 맞지 않습니다, expectation_failed=그 사이 상태가 바뀌었습니다 — 새 값을 확인하고 다시 시도하세요, not_found=대상을 찾을 수 없습니다, disabled=이 구성에서는 꺼져 있는 기능입니다, market_closed=장이 열려 있지 않습니다, job_running=같은 작업이 이미 실행 중입니다, broker_unavailable=브로커에 연결할 수 없습니다, timeout=처리 시간이 초과되었습니다, interrupted=처리 도중 중단되었습니다(재시작), handler_error=처리 중 오류가 발생했습니다 |
| `VALIDATION_TYPE_LABEL`(문자열) | range_too_wide=기간이 너무 깁니다, range_inverted=시작이 끝보다 늦습니다, conflict=함께 쓸 수 없는 조건입니다, too_many=항목이 너무 많습니다, confirm_mismatch=프로필 이름이 일치하지 않습니다, (그 밖)=값이 올바르지 않습니다 |

## 9. 접근성

| 영역 | 규칙 | 담당 |
|---|---|---|
| 구조 | `<html lang="ko">`. 랜드마크: `<header>`(모드 배너 + 상태 줄), `<nav aria-label="주 메뉴">`, `<main id="main">`. 화면마다 `<h1>` 하나(`PageHeader`), 카드는 `<h2>`. 첫 요소는 건너뛰기 링크 | W1-07, W1-09 |
| 키보드 | 모든 조작이 Tab으로 닿고 Enter·Space로 실행된다. 포커스 표시는 전역 `:focus-visible`. 전역 단축키는 만들지 않는다(명령이 실수로 나가지 않게). 탭은 화살표 키, 대화상자는 `Esc`(닫을 수 있을 때만) | W1-09 |
| 화면 전환 | 경로가 바뀌면 `<main>`으로 포커스를 옮기고 `document.title`을 `<화면 라벨> · 키움 에이전트 운영`으로 바꾼다 | W1-07 `AppShell` |
| 대화상자 | 네이티브 `<dialog>` 모달(브라우저가 포커스를 가둔다), `aria-labelledby` = 제목, 처음 포커스는 `취소`(파괴적 버튼에 두지 않는다), 닫히면 연 버튼으로 돌아간다. 프로필 입력 칸은 라벨이 있다 | W1-09, W1-08 |
| 실시간 영역 | 토스트 묶음은 `role="status" aria-live="polite"`, `serious`·`critical` 토스트와 표의 `alert` 배너만 `role="alert"`. **서버 시계와 카운트다운은 실시간 영역이 아니다**(매초 낭독 금지) — 승인 카운트다운은 6.9절의 세 시점에만, 거래 상태는 `HALTED`·`KILLED`로 바뀔 때 한 번만 알린다 | W1-07, W2-27 |
| 색 독립 | 방향 = 부호 + 화살표 + 색, 상태 = 아이콘 + 글자 + 색, 미터 = 글자 값, 차트 표식 = 모양 + 글자. `SignedNumber`는 `aria-label`로 `상승 2.50%`처럼 읽힌다 | W1-09 |
| 표 | 실제 `<table>`, `<caption>`, `<th scope="col">`, 정렬 열에 `aria-sort`. 행 버튼의 접근 이름에 대상을 넣는다(`aria-label="주문 17 취소"`) | W1-09, W2 |
| 차트 | `role="img"` + 요약 문장(`ChartFrame`의 `summary` — 기능이 데이터로 만든다. 예: `당일 자산: 시작 10,000,000원, 현재 10,123,000원`), 같은 데이터의 표(`표로 보기`), recharts `accessibilityLayer` | W1-09, W2 |
| 양식 | 입력마다 `<label>`, 오류는 `aria-invalid` + `aria-describedby`, 꺼진 버튼의 이유도 `aria-describedby` | W1-09, W1-08 |
| 시각·숫자 | 시각은 `<time dateTime={iso}>`. 숫자 칸은 `.num` | W1-09, W2 |
| 움직임·대비 | `prefers-reduced-motion`에서 강조·깜박임을 끈다. 본문 대비 4.5:1 이상(5.1절 측정값), `forced-colors`에서 테두리. 누르는 대상은 최소 32px(표 안의 `.btn-sm`은 28px + 간격 8px) | W1-09 |

## 10. 장애 처리

"16절"은 아키텍처 장애 모드 표의 행이다.

| 장애 | 감지 | 화면의 대응 | 16절 |
|---|---|---|---|
| api 다운, 네트워크 끊김 | `ApiError(network)`, 스트림 `error`·워치독 | 조회: 1회 재시도 뒤 실패 — 받아 둔 데이터는 유지하고 `갱신 실패` 표시, 데이터가 없으면 `ErrorPanel`. 폴링이 계속 시도한다. 스트림: 백오프 + `/readyz` 탐침, `banner-stream-down`. 명령: `unconfirmed`(같은 키로 수동 재전송) | F53 |
| api 종료·재시작 | 503 `shutting_down`, `bye {shutdown}` | 백오프 → `/readyz`가 200이 된 뒤 재연결. 새 `hello`의 빌드가 다르면 잠금 | F53, F57 |
| trader 다운 | `tick.trader`, 503 `trader_unavailable` | `banner-trader-down`. 위험을 늘리는 명령은 미리 끈다(`blocked`). kill·pause·취소·청산·승인 판정은 접수돼 대기열에 들어간다 — 대화상자는 `대기열에 들어갔습니다`를 보이고 계속 추적한다 | F54 |
| 원장 잠김 | 503 `ledger_unavailable` + `Retry-After` | 조회는 `isRetryable`로 1회 재시도. 명령은 `unconfirmed` | F49 |
| 명령 중복 제출·만료 | 같은 키 → 같은 `CommandOut` / 종료 상태 `expired` | 중복 실행 없음. `expired` 토스트 | F55 |
| 처리했지만 덜 된 명령(긴급 정지 뒤에 남은 주문, 팔지 못한 종목) | `succeeded`인 `CommandOut`의 결과를 읽은 `ResultSummary.attention` | 초록 대신 warning. 토스트는 닫을 때까지 남고 대화상자는 `role="alert"`. 남은 주문 수와 HTS에서 확인하라는 말, 건너뛴 종목과 사유를 적는다(4.7절의 표) | — (`ops.md` 7.2절) |
| 다른 프로필의 탭 | 409 `expectation_failed`, `hello`·로그인 응답의 `profile` 불일치 | `setLock('profile_mismatch')` — 모든 명령을 잠그고 새로 고침 배너 | F56 |
| 버전 불일치(배포 뒤에도 열려 있는 탭) | `hello.build_id`·`contract_version` ≠ 부팅 메타, 청크 로드 실패 | `hello`가 다르면 `setLock('version_skew')`. 청크 로드 실패면 `RouteError`의 새로 고침 안내만 — 잠그지 않는다(잠깐의 끊김으로도 실패하는데 잠그면 긴급 정지까지 꺼진다) | — (13.5절 규칙 7) |
| 스트림 지연·연결 상한·복원 | `bye`, `reset`, 워치독, hello 판정 | 4.3절 전이표. `capped`는 자동 재시도 없이 배너 | F57 |
| 스트림 틈 | 같은 epoch인데 `hello.last_event_id > pos.n`이고 `replay_count = 0` | `invalidateAll()` | F57 |
| 세션 만료, 다른 탭의 로그아웃 | 401, `bye {session_expired}` | `signOutLocal` → `/login?next=…` | — |
| 로그인 시도 제한 | 429 `login_throttled` | 남은 초 카운트다운, 버튼 끔 | F60 |
| CSRF 불일치 | 403 `csrf_failed` | 세션을 다시 읽어 토큰을 바꾸고 수동 재시도 | — |
| 승인 경합, 만료 뒤 승인 | 명령 `rejected`(`precondition_failed`) | 6.9절 5 | F33 |
| 상태·설정 버전 경합 | 명령 `rejected`(`expectation_failed`), `watch` 값 변화 | 대화상자가 다시 확인시키고, 종료 때 무효화로 새 값을 읽는다 | — (13.3절) |
| 응답 모양 불일치 | JSON 해석 실패 → `invalid_response`, 렌더 예외 | `ErrorPanel` 또는 화면 단위 `RouteError`. 빌드에서는 `gen:api:check`가 막는다 | — |
| 화면 렌더 예외 | 자식 경로의 오류 경계 | 그 화면만 `RouteError`로 바뀌고 **셸(kill·pause 버튼)은 남는다** | — |
| 시세 오래됨 | `stale`, `quote_stale`, 스트림이 `live`가 아님 | 값은 두고 흐리게 + `지연` | — |
| 시뮬레이션 종료 | `tick.trader.detail = "sim_finished"`, `system.sim_finished` | `banner-sim-finished`(trader 다운 배너 대신) | — (13.4절 9) |
| 차트 데이터 이상 | 어댑터(정렬·중복), 점 부족 | 정렬·중복 제거, `EmptyState` | — |
| 내려받기 실패 | `ApiError` | 토스트. 오류 본문을 파일로 저장하지 않는다 | — |

## 11. 테스트 계획

### 11.1 공통

- 단위·계약 테스트는 vitest + jsdom의 `*.test.ts(x)`다. **테스트 파일은 자기 패키지가 소유한 경로 안에만 둔다**(부록 A 규칙 1): 폴더째 소유한 곳(`lib/`, `auth/`, `app/`, `sse/`, `commands/`, `components/ui/`, `charts/`, `features/<name>/`)은 대상 옆에, 낱개로 소유한 파일(`api/client.ts`·`errors.ts`·`keys.ts`, `router.tsx`)의 테스트는 `test/`에, `index.css`의 테스트는 `components/ui/`에 둔다. 네트워크는 `stubApi`만(맞는 경로가 없으면 실패), 스트림은 `FakeEventSource`, 시간은 vitest 가짜 타이머와 `setServerNow`. 실제 브로커·LLM·Telegram·API 서버를 부르지 않는다. Python `testkit`에 요구하는 것은 없다.
- 화면 테스트의 꼴: `renderWithProviders(<Page />, { route })` + `stubApi({ 'GET /api/…': 표본 })` → 화면 글자·역할·`data-testid`를 확인하고, 명령은 `stub.callsTo('POST /api/…')`의 헤더(`X-CSRF-Token`, `Idempotency-Key`)와 본문(`expect.profile` 포함)을 확인한다. 큰 DOM 스냅숏은 쓰지 않는다.
- 표본은 `satisfies Schemas[…]`로 스키마에 묶는다(스키마가 바뀌면 타입 검사가 먼저 실패한다).
- 아래 이름은 `it(...)`의 이름이다. 한 줄이 한 가지를 단언한다.

### 11.2 W1-07

| 파일 | 테스트 |
|---|---|
| `test/api.client.test.ts` | `client_adds_csrf_on_post_only`, `unwrap_returns_data_on_2xx`, `unwrap_throws_api_error_with_code_request_id_details`, `unwrap_maps_network_failure`, `unwrap_invalid_envelope`, `retry_after_parsed`, `unauthenticated_handler_skips_auth_paths`, `probe_ready_never_throws`, `array_query_repeats_param`, `path_param_encoded`, `download_error_does_not_save`, `each_kind_of_request_has_its_own_deadline` |
| `test/api.errors.test.ts`, `test/api.keys.test.ts` | `is_retryable_matrix`, `field_problems_extracts` / `every_get_path_has_option`(`openapi.json`의 GET 경로에서 3.4절의 제외 목록을 뺀 것 = `Q_PATHS`), `poll_class_table`, `filter_compaction_same_key`, `quotes_key_sorted` |
| `lib/format.test.ts`, `lib/time.test.ts` | `fmt_pct_half_up_on_strings`, `fmt_signed_no_negative_zero`, `fmt_krw_grouping`, `fmt_compact_krw`, `fmt_rate_pct`, `dir_of_matrix`, `null_is_dash` / `fmt_time_is_kst`, `fmt_date_weekday`, `chart_time_minute_shift`, `chart_time_day_string`, `kst_date_midnight_boundary`, `fmt_countdown`, `fmt_age_steps`, `parse_instant_invalid_is_nan` |
| `lib/stores.test.ts`, `lib/query.test.ts`, `lib/hooks.test.tsx` | `apply_tick_updates_clock`, `no_interpolation_between_ticks`, `lock_is_sticky`, `is_trader_alive_matrix`, `sim_finished_from_tick_detail`, `toast_collapse_increments_count`, `serious_toast_is_sticky` / `interval_depends_on_stream_live`, `static_never_polls`, `retry_once_only_if_retryable`, `browser_offline_does_not_stop_queries` / `cursor_stack_resets_on_key`, `cursor_stack_ignores_a_repeated_next`, `query_param_roundtrip` |
| `lib/labels.test.ts` | `no_empty_labels`, `label_of_falls_back_to_raw`, `reason_maps_cover_listed_values`(8.2절의 문자열 표), `tones_cover_every_value`(8.2절의 톤 표), `reason_helpers`(`ruleName`·`intentReason`·`exitSkipReason`·`rejectLabel`의 아는 값과 모르는 값), `report_key_labels_complete`(8.2절에 적은 키가 전부 있고 빈 라벨이 없다) |
| `auth/session.test.tsx`, `auth/BootGate.test.tsx` | `session_401_is_signed_out`, `login_sets_csrf_and_cache`, `login_profile_mismatch_locks`, `logout_clears_queries_keeps_meta`, `logout_failure_keeps_session`, `logout_is_not_an_expiry`, `global_401_signs_out_once` / `meta_failure_blocks_everything`, `meta_set_before_children` |
| `auth/LoginPage.test.tsx` | `login_roundtrip_goes_to_next`, `next_rejects_external_url`, `error_401_clears_password_and_focuses`, `error_429_counts_down_and_disables`, `error_503_login_unavailable`, `error_403_origin`, `expired_reason_message` |
| `test/router.test.tsx` | `every_nav_route_opens_its_page`(아홉 경로 + 없는 경로), `protected_redirects_with_next`, `param_routes_open_same_page`, `child_error_keeps_shell` |
| `app/shell.test.tsx`(2단계) | `mode_banner_matrix`(다섯 행), `mode_banner_unknown_combo_is_critical`, `canary_chip_shapes`, `state_badge_and_first_reason`, `state_badge_fresh_ledger`, `kill_enabled_when_state_unknown`, `kill_disabled_when_killed`, `pause_one_click_posts`, `stop_buttons_work_outside_a_secure_context`, `clock_shows_tick_now_and_virtual_tag`, `clock_placeholder_before_first_tick`, `stream_chip_phases`, `banner_trader_down`, `banner_sim_finished_replaces_trader_down`, `banner_stream_down_after_delay`, `banner_capped_has_reconnect`, `banner_session_expiry`, `session_expiry_is_noticed_after_sleep`, `lock_banner_disables_commands`, `toaster_max_visible_and_autoclose`, `shell_starts_and_stops_stream`, `present_view_hides_chrome_and_sets_theme`, `route_change_moves_focus_and_title`, `route_error_chunk_failure_message`, `halted_announced_once` |
| `test/architecture.test.ts`, `test/helpers.test.ts` | `arch_A1` … `arch_A12`(3.9절 표의 행마다 하나) / `stub_unhandled_fails_test`, `stub_pattern_match`, `fake_es_emit_sets_last_event_id` |

### 11.3 W1-08

`sse/controller.test.ts`의 계약 검사 `contract_scenarios`: `sse_contract.json`의 `scenarios`를 하나씩 돈다 [A-API-2]. `given.header`·`given.query` 가운데 형식이 맞는 값을 `initialPosition`으로 주고(헤더 우선), `then`의 `frame` 항목을 순서대로 `FakeEventSource`에 넣는다(데이터 = `frames`의 같은 종류 기본값 위에 항목의 `data`를 덮은 것, 영속 이벤트의 id = 항목의 `id`. `action` 항목은 서버 쪽 서술이므로 건너뛴다). 그 뒤 `client`의 키마다 단언한다:

| `client` 키 | 단언 |
|---|---|
| `refetch: true` / `false` | `resetCaches`가 정확히 1번 / `resetCaches`와 `invalidateAll`이 0번 |
| `resume_from: n` | `position().n === n` |
| `reconnect: "immediate"` | 타이머를 돌리지 않아도 새 소스가 생기고 URL에 `last_event_id=<epoch>-<n>` |
| `reconnect: "backoff"` | 타이머를 돌리기 전에는 새 소스가 없고, 첫 간격 + `probeReady` 참 뒤에 생긴다 |
| `reconnect: "none"` | 60초를 돌려도 새 소스가 없다 |
| `to_login: true` | `onSessionExpired`가 1번 |

| 파일 | 테스트 |
|---|---|
| `sse/controller.test.ts` | `contract_scenarios`, `fixture_has_sixteen_known_scenarios`, `watchdog_reconnects_after_silence`, `watchdog_reset_by_any_frame`, `error_while_connecting_is_recovering`, `error_closed_is_backoff`, `backoff_steps_cap_and_jitter`, `backoff_probes_readyz_first`, `probe_false_extends_backoff`, `attempt_resets_on_hello`, `manual_reconnect_uses_query_token`, `first_connect_has_no_token`, `bye_closes_source_synchronously`, `too_slow_twice_backs_off`, `capped_no_auto_retry_manual_ok`, `expired_calls_handler_once`, `duplicate_event_dropped`, `frames_before_hello_ignored`, `epoch_change_without_reset_frame_resets_locally`, `reset_frame_resets_exactly_once`, `gap_invalidates_all`, `replayed_events_flagged`, `stale_source_events_ignored`, `late_probe_ignored_after_stop`, `start_stop_start_is_safe`, `malformed_data_dropped` |
| `sse/dispatch.test.ts` | `topics_coalesced_into_one_flush`, `fast_window_when_clock_not_system`, `unknown_topic_invalidates_everything`, `events_key_never_invalidated`, `hello_build_mismatch_locks`, `hello_profile_mismatch_locks`, `tick_updates_clock_and_runtime`, `tick_state_version_change_invalidates_control`, `warning_event_toasts_summary`, `replayed_events_do_not_toast`, `reset_clears_buffer_and_resets_queries_except_auth_meta`, `reset_forgets_quotes_of_old_ledger`, `leaving_live_invalidates_fast_queries`, `sim_finished_event_marks` |
| `sse/topics.test.ts`, `sse/stores.test.ts` | `nineteen_topics`, `every_topic_has_keys`, `every_topic_has_label`, `topics_cover_architecture_table`, `prefixes_exist_in_qk` / `ring_buffer_caps_and_dedupes`, `merge_quote_prefers_newer`, `merge_quote_stale_when_stream_down`, `merge_quote_heeds_staleness_it_missed`, `use_quote_rerenders_only_its_symbol` |
| `commands/catalogue.test.ts` | `twenty_one_types`, `paths_are_post_in_openapi`, `confirm_levels_match_table`, `risk_increasing_set`, `summarize_result_all_types`, `result_that_fell_short_needs_attention`(4.7절 표의 행마다), `kill_says_what_is_still_alive`, `flatten_names_what_it_could_not_sell`(kill과 flatten은 1.2.0의 필드가 없는 옛 결과도 한 줄씩), `unreadable_result_says_so`, `matches_command_catalogue_json_if_present`(픽스처는 W0-05가 언제나 내보낸다) |
| `commands/submit.test.ts` | `post_has_key_csrf_expect_profile`, `expect_version_sent_when_versioned`, `missing_expect_version_throws`, `confirm_profile_only_when_given`, `body_fits_contract_at_any_level`, `status_200_and_202_same`, `track_polls_until_terminal`, `track_retries_retryable`, `track_gives_up_after_max`, `classify_refusal_matrix`(4.8절 표의 행마다) |
| `commands/useCommand.test.tsx` | `lifecycle_to_succeeded`, `lifecycle_failed_rejected_expired`, `pending_is_queued`, `invalidates_only_on_terminal`, `no_cache_write_before_terminal`, `unconfirmed_keeps_key_and_body`, `refused_gets_new_key`, `key_reuse_gets_new_key`, `retry_refused_at_door_keeps_key`, `retry_key_reuse_keeps_key`, `resent_success_may_be_the_earlier_one`, `result_that_fell_short_is_not_done`, `rejection_says_why`(`detail.why`의 코드가 한국어로 붙고, 모르는 코드는 그대로다), `profile_409_sets_lock`, `blocked_when_locked`, `blocked_risk_increasing_when_trader_down`, `not_blocked_before_first_tick`, `kill_not_blocked_when_trader_down`, `finishes_after_unmount`, `double_click_sends_once` |
| `commands/CommandDialog.test.tsx` | `none_level_button_submits_on_click`, `confirm_opens_dialog_focus_on_cancel`, `type_profile_requires_exact_profile`, `type_profile_sends_confirm_profile`, `level_prop_cannot_lower`, `escalates_on_422_confirm_mismatch`, `watch_change_requires_reconfirm`, `cannot_close_while_submitting`, `queued_can_close_result_toasts`, `success_autocloses_and_calls_on_done`, `unconfirmed_locks_form_offers_same_request`, `unconfirmed_close_warns_with_link`, `unconfirmed_request_is_dropped_when_button_goes_off`, `result_that_fell_short_is_not_good_news`, `cancel_commands_dismiss_with_close_label`(`order.cancel`·`order.cancel_all`의 닫는 버튼은 `닫기`), `blocked_disables_with_reason`, `field_errors_shown` |

### 11.4 W1-09

| 파일 | 테스트 |
|---|---|
| `components/ui/kit.test.tsx` | `signed_number_sign_arrow_class_aria`(상승·하락·0·null), `status_badge_has_icon_and_label`, `meter_role_values_tone`, `meter_without_limit`, `query_boundary_states`(지연 뼈대·오류·빔·데이터·다시 읽기 실패 시 유지), `query_boundary_missing_stays_through_polls`, `data_table_caption_sort_aria`, `data_table_row_link`, `data_table_row_click_only_for_clicks_on_the_row`, `pager_buttons`, `tabs_arrow_keys`, `text_block_truncates_and_expands`, `json_view_is_text_only`, `error_panel_shows_code_and_request_id`, `fields_label_error_association`, `number_field_refuses_text_that_is_not_a_number`, `select_does_not_show_another_choice`, `date_field_reports_only_whole_days`, `date_field_late_value_leaves_the_typing_alone`, `hidden_text_stays_inside_a_positioned_box`, `enum_chip_falls_back_to_raw` |
| `components/ui/dialog.test.tsx` | `dialog_show_modal_and_focus_return`, `dialog_not_dismissable_ignores_escape`, `confirm_focus_on_cancel`, `confirm_typed_challenge_enables`, `confirm_pending_disables_both`, `confirm_level_rise_leaves_the_typing_alone`, `confirm_button_carries_the_reason_it_is_off`, `dialog_does_not_take_the_text_style_of_a_table_cell`, `drawer_opens_and_closes` |
| `charts/cssVar.test.ts`, `charts/candleAdapter.test.ts` | `fallback_matches_index_css`, `with_alpha` / `sorts_and_dedupes_keep_last`, `minute_time_shifted_to_kst`, `daily_time_is_date_string`, `volume_color_follows_candle`, `markers_snap_to_bar`, `unplaced_markers_returned`, `marker_mapping_matrix` |
| `charts/CandleChart.test.tsx`(`lightweight-charts`는 `vi.hoisted` + `vi.mock`) | `creates_chart_with_attribution_logo_off`, `volume_series_in_pane_one`, `uses_set_data_never_update`, `removes_chart_on_unmount`, `fit_content_only_on_symbol_or_interval`, `price_lines_recreated`, `readout_shows_last_bar_and_live_price`, `attribution_link_present` |
| `charts/recharts.test.tsx` | `empty_state_below_min_points`, `table_toggle_shows_same_rows`, `role_img_with_summary`, `pnl_split_positive_negative`, `equity_baseline_line` |
| `charts/axis.test.ts` | `krw_axis_labels_are_exact_and_distinct`(자산 1억원 언저리의 작은 움직임에서도 눈금의 글자가 서로 다르다) |
| `components/ui/tokens.test.ts` | `tokens_and_light_overrides_present`(원문 검사), `component_classes_present`(5.2절의 이름) |

### 11.5 W2-24 ~ W2-28

파일은 `features/<name>/<name>.test.tsx`(필요하면 컴포넌트별로 나눈다).

| 패키지·화면 | 테스트 |
|---|---|
| W2-24 overview | `tiles_from_overview_out`, `null_account_and_incomplete_marks`, `attention_tile_links_orders`, `equity_range_switch_queries`, `equity_baseline_is_day_start`, `recent_runs_and_fills_link`, `schedule_not_published`, `llm_meter_null_budget`, `sends_no_post` |
| W2-24 market | `session_card_phase_and_times`, `watchlist_merges_live_quote`, `watchlist_stale_when_stream_down`, `symbol_panel_flags_blocks_position_link`, `candle_interval_in_url`, `sends_no_post` |
| W2-25 positions | `table_columns_and_tags`, `broker_qty_mismatch_tag`, `detail_plan_and_timeline`, `detail_without_plan_is_serious`, `candle_card_price_lines`, `manual_exit_posts_qty_urgency_expect`, `manual_exit_empty_qty_omits_field`, `wrong_qty_cannot_be_sent`(`0`, 보유 초과, 소수, 음수, 글자가 섞인 값이 전량으로 바뀌지 않는다), `exit_disabled_when_qty_zero`, `block_symbol_posts`, `detail_404_empty_state` |
| W2-25 orders | `attention_strip_lists_needs_operator`, `live_and_states_never_sent_together`, `cancel_only_if_cancelable`, `cancel_confirms_then_posts`, `resolve_only_if_resolvable`, `resolve_adopt_requires_order_no`, `resolve_declare_absent_posts`, `cancel_all_posts_scope`, `unknown_state_is_critical_chip`, `filter_change_resets_cursor`, `fills_estimated_marks`, `intent_chain_order`, `intent_without_approval`, `order_panel_opens_from_query`, `broker_call_bodies_text_only` |
| W2-26 decisions | `runs_fallback_chip`, `run_now_posts_and_navigates`, `run_now_blocked_when_trader_down`, `detail_sections_render`, `items_expand_text_and_outcomes`, `llm_call_panel_lazy_query`, `snapshot_lazy_and_text_only`, `approvals_pending_opens_tray`, `present_view_four_panels`, `present_view_sends_no_post`, `detail_404` |
| W2-26 reports | `list_null_summary_dash`, `export_posts_range`, `download_only_if_downloadable`, `download_failure_toasts`, `block_view_scalars_tables_lists_fallback`, `block_view_suffix_formatting`, `block_view_never_throws`(이상한 모양 열 가지), `block_view_labels_keys_with_raw_fallback`(아는 키는 한국어, 모르는 키는 받은 이름), `detail_404` |
| W2-27 risk | `state_card_reasons_flags_permits`, `buttons_follow_allowed_actions`, `resume_needs_typed_profile_and_version`, `resume_reconfirms_on_version_change`, `reset_needs_all_acks`, `reset_sends_ack_reasons`, `flatten_symbol_scope_needs_symbol`, `limit_meters_and_breached`, `canary_shapes`, `unblock_posts_scope`, `automatic_blocks_point_to_their_release`(`OPERATOR`가 아닌 행에는 `해제` 버튼이 없다), `partial_flatten_is_not_reported_as_done`, `settings_enum_bool_first`, `setting_value_types`(enum 문자열·bool·정수·소수 문자열·null), `setting_unchanged_cannot_submit`, `loosening_matrix_matches_core`, `loosening_needs_typed_profile`, `tightening_needs_confirm_only`, `server_422_escalates`, `prod_loosening_warning`, `approvals_history_filter_and_expand` |
| W2-27 approvals | `tray_sorted_by_expiry`, `tray_empty`, `countdown_uses_server_clock`, `countdown_falls_back_to_remaining_s`, `urgent_tone_at_threshold`, `announces_only_at_thresholds`, `approve_one_click_posts_verdict`, `deny_one_click_posts_verdict`, `both_disabled_while_in_flight`, `no_optimistic_removal`, `expired_disables_and_invalidates`, `rejected_shows_actual_status`, `trader_down_note`, `moved_cards_ignore_clicks_for_a_moment`, `no_approve_all_control` |
| W2-28 system | `tabs_in_url`, `status_heartbeats_and_stream_stats`, `notify_test_and_backup_post`, `backups_have_no_download`, `manual_run_only_if_allowed`, `run_job_posts_job_id`, `reconcile_run_posts_scope`, `diffs_open_only_toggle`, `resolve_diff_confirms_then_posts`, `broker_call_filters`, `wire_switch_suggestion_warning`, `conformance_null_is_skipped`, `fee_rate_pct_and_confidence_warning`, `calendar_special_days_toggle`, `calendar_day_dialog_posts`, `config_groups_and_empty_trader` |
| W2-28 activity | `events_merge_live_over_first_page`, `events_no_merge_on_later_pages`, `events_filter_applies_to_live`, `events_pause_freezes_and_counts`, `events_subject_links`(표본은 맨 id의 `subject` + payload의 id다. 접두사를 붙인 표본을 만들지 않는다: `order_id`·`intent_id`·`run_id`마다 링크, 셋 다 없으면 글자), `audit_filters`, `commands_labels_and_error`, `notifications_text_html_is_plain`, `sends_no_post` |

### 11.6 스모크 (`web/e2e/**`, W5-05)

| 파일 | 내용 |
|---|---|
| `fixture-server.mjs` | 의존성 없는 Node 서버(`node:http`). `node e2e/fixture-server.mjs [--port 0]` → 첫 줄에 `LISTENING http://127.0.0.1:<port>`. ① `dist/` 정적 서빙 + SPA 대체 + 아키텍처 13.3절의 CSP 헤더 그대로 ② `GET /api/*`는 `e2e/fixtures/*.json`(아래 녹화본) ③ 로그인·세션·로그아웃(`SMOKE_USER`·`SMOKE_PASSWORD`, `Origin` 검사, 쿠키, CSRF) ④ `/api/stream`: `hello` → 1초마다 `tick` → 이벤트 두 건(`web/src/api/fixtures/sse_contract.json`의 프레임, `last_event_id` 질의를 따른다) ⑤ 명령 `POST`: `X-CSRF-Token`·`Idempotency-Key`·`expect.profile`을 검사하고 기록한 뒤 `succeeded`인 `CommandOut` ⑥ 시험용 조작 `POST /__test/drop-stream`, `/__test/bye?reason=`, `/__test/build-id?value=`, `GET /__test/posts` |
| `record-fixtures.mjs`, `fixtures/*.json` | `node e2e/record-fixtures.mjs <base-url>`이 실제 `sim day --serve` 실행에서 화면이 쓰는 GET 응답을 받아 적는다. 녹화본은 손으로 쓰지 않는다(W5-05가 한 번 돌려 커밋) |
| `smoke.cjs` | `node e2e/smoke.cjs <base-url>`. Playwright는 `require(process.env.PLAYWRIGHT_PATH ?? '/opt/node-tools/node_modules/playwright')`(의존성에 넣지 않고 `playwright install`도 하지 않는다 [A-ENV-1]). 컨텍스트 `{ viewport: { width: 1280, height: 900 }, locale: 'ko-KR', colorScheme: 'dark' }`. 단계마다 `ok S3 …`/`FAIL S3 …` 한 줄, 갈무리는 `e2e/shots/NN-<name>.png`, 종료 코드 0·1. **`networkidle`을 기다리지 않는다**(스트림이 열려 있는 동안 끝나지 않는다 — 2.5절의 표): `goto`는 `waitUntil: 'load'`로 부르고, 다음으로 넘어가는 조건은 언제나 **눈에 보이는 요소**(`data-testid`가 `visible`)다. `waitForLoadState('networkidle')`과 정해진 시간의 `waitForTimeout`도 쓰지 않는다(S8의 2초는 카운트다운의 글자가 바뀌기를 기다린다) |
| `run-smoke.sh` | `bash e2e/run-smoke.sh [대상]`(`fixture` 또는 `real`. 기본은 `SMOKE_TARGET`, 그것도 없으면 `fixture`). `npm run build` → 대상 기동 → `/readyz` 200 대기(60초) → `smoke.cjs` → 종료 때 **자기가 띄운 프로세스만** 끈다 |

`real` 대상: 빈 포트 P를 골라 `API_ALLOWED_ORIGINS=http://127.0.0.1:P`, `API_WEB_DIST_DIR=$PWD/dist`, `DASHBOARD_ADMIN_USERNAME=$SMOKE_USER`, `DASHBOARD_PASSWORD_HASH`(= `printf '%s' "$SMOKE_PASSWORD" | kiwoom-agent admin hash-password`의 출력에서 작은따옴표를 뗀 것)를 주고 `kiwoom-agent sim day --scenario "${SMOKE_SCENARIO:-demo_day}" --wall "${SMOKE_WALL:-120}" --serve --port P --hold --data-dir <임시 폴더>`를 띄운다 [A-OP-1]. 명령을 보내는 단계(S7·S8의 클릭)는 `fixture` 대상과 `SMOKE_MUTATE=1`일 때만 한다.

| 단계 | 검사 |
|---|---|
| S1 | `/` → `/login?next=%2F`로 이동, `login-form`과 모드 문구가 보인다. `01-login.png` |
| S2 | 틀린 비밀번호 → `login-error` |
| S3 | 로그인 → `page-overview`, `state-badge`, 5초 안에 `server-clock`이 시각을 보이고 `stream-chip`이 `실시간`. `02-overview.png` |
| S4 | `nav-<name>` 아홉 개를 차례로 눌러 `page-<name>`이 보이고 `route-error`·`query-error`가 없다. 화면마다 문서의 높이가 창의 높이와 같다(본문만 스크롤하고 긴급 정지 버튼이 밀리지 않는다 — 3.10절). `03` ~ `10` 갈무리 |
| S5 | 깊은 링크: `/positions?closed=1`의 첫 행 → `detail-position`과 `candle-chart`의 캔버스, `/orders?tab=intents`의 첫 의도 → `detail-intent`, 첫 실행 → `detail-run`, `?view=present` → `present-view`가 보이고 `mode-banner`가 없다. `11-present.png`. 데이터가 없으면 이유를 적고 건너뛴다 [A-SIM-1] |
| S6 | `btn-kill` → `confirm-dialog`가 뜨고 포커스가 `confirm-cancel`에 있다. `Esc`로 닫히고 `POST`가 나가지 않았다 |
| S7 | `btn-pause` → `POST /api/control/pause`에 `X-CSRF-Token`, `Idempotency-Key`, `expect.profile`. 토스트 |
| S8 | `approval-count`가 0보다 크면 승인함을 열어 `approval-countdown`이 2초 사이에 줄어든다. `btn-approve` → 본문 `verdict: "approve"` |
| S9 | (fixture) `/__test/drop-stream` → 워치독 + 첫 백오프 + 3초 안에 `stream-chip`이 `실시간`으로 돌아오고, 새 `/api/stream` 요청의 URL에 `last_event_id=`가 있다 |
| S10 | (fixture) `/__test/build-id?value=other` 뒤 스트림을 끊으면 `banner-lock`이 뜨고 `btn-pause`가 꺼진다 |
| S11 | 로그아웃 → `/login` |
| S12 | 콘솔 오류 0, `pageerror` 0, CSP 위반 메시지 0, 실패한 요청 0(로그인 전 `GET /api/auth/session`의 401과 S2의 401은 예상) |

## 12. 패키지 표

크기는 테스트를 뺀 코드 줄 수의 추정이다(부록 A의 규모·분할 열과 같다). "범위 한정 검사"는 `web/`에서 `npx vitest run <경로>` + `npx oxlint <경로>` + `npx tsc -b` 출력에 그 경로의 오류가 없는 것이다(2.4절). 모든 검사는 실제 브로커·LLM·Telegram 없이 돈다.

| id | 파일(부록 A와 같다) | 핵심 | 크기·분할 | 같은 웨이브에서 받는 것(정확한 이름) | 수용 검사 |
|---|---|---|---|---|---|
| W1-07 | `web/`: `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig*.json`, `index.html`, `.oxlintrc.json` / `web/src/`: `main.tsx`, `router.tsx`, `nav.ts`, `config.ts`, `api/client.ts`·`errors.ts`·`keys.ts`, `auth/**`, `lib/**`, `app/**`, `test/**`, 자리표시 `features/<name>/index.tsx` × 10 | 예(세션·CSRF·kill 버튼) | ≈ 2,600 → **1단계 ≈ 1,950 / 2단계(`app/**`) ≈ 650**. 1단계 안에서 `lib/labels.ts`(≈ 430)와 `api/keys.ts`(≈ 280)는 따로 맡길 수 있다 | 2단계만: W1-08 `sse/index.ts`의 `startStream`·`stopStream`·`reconnectStream`, `commands/index.ts`의 `CommandButton` / W1-09 `index.css`, `components/ui/index.ts`의 `Banner`·`StatusBadge`·`Button`·`Icon`·`ErrorPanel`·`Skeleton` | 1단계: `npm ci` 뒤 `npm run check`가 혼자 통과(빌드·린트·타입·테스트), 11.2절의 1단계 테스트, 로그인 왕복(`login_roundtrip_goes_to_next`), 구조 검사 A1~A12, 아홉 경로가 자리표시로 열림, `lib/labels.ts`가 8.2절의 톤·문자열 사전·`REPORT_KEY_LABEL`까지 싣는다(`report_key_labels_complete`), 도구가 없을 때 `CHECK_STRICT=1 npm run check:drift`가 실패한다(3.2절). 2단계: `app/shell.test.tsx`, 합동 `scripts/check.sh web` |
| W1-08 | `web/src/sse/**`, `web/src/commands/**` | 예(모든 명령의 전송·멱등 키·확인 수준, 화면의 신선도) | ≈ 1,350 → `sse/`(≈ 620) / `commands/`(≈ 730) | W1-07 1단계: `api/client.ts`(`api`, `unwrap`, `Schemas`, `probeReady`), `api/errors.ts`(`ApiError`, `isApiError`, `isRetryable`, `fieldProblems`), `api/keys.ts`(`qk`, `pollClassOf`), `lib/runtime.ts`, `lib/clock.ts`(`applyTick`, `getServerClock`), `lib/toast.ts`(`pushToast`), `lib/ids.ts`, `lib/labels.ts`(`API_ERROR_LABEL`, `COMMAND_ERROR_LABEL`, `exitSkipReason` 외), `config.ts`, `test/**` / W1-09: `ConfirmDialog`, `Button` | 범위 한정 검사(`src/sse src/commands`), `contract_scenarios`가 공유 픽스처의 16개 시나리오를 통과, 워치독·`reset`·`bye`·재개 테스트, 명령 수명주기 훅 테스트(11.3절), 덜 된 결과를 성공처럼 보이지 않는다(`result_that_fell_short_needs_attention`, `kill_says_what_is_still_alive`, `flatten_names_what_it_could_not_sell`) |
| W1-09 | `web/src/index.css`, `web/src/components/ui/**`, `web/src/charts/**` | 아니오 | ≈ 1,800 → `index.css` + `components/ui/`(≈ 1,270) / `charts/`(≈ 530) | W1-07 1단계: `lib/format.ts`, `lib/time.ts`, `lib/toast.ts`(`Tone`), `lib/labels.ts`(`API_ERROR_LABEL`, `labelOf`), `config.ts`, `test/**` | 범위 한정 검사(`src/components src/charts`), 11.4절, 상승 빨강·하락 파랑 토큰 검사(`fallback_matches_index_css`, `signed_number_sign_arrow_class_aria`), 봉·자산 차트 테스트, `query_boundary_missing_stays_through_polls`, `date_field_reports_only_whole_days` |
| W2-24 | `web/src/features/overview/**`, `web/src/features/market/**` | 아니오(읽기 전용) | ≈ 800 → 폴더별 | 없음. URL 계약: `/orders`, `/decisions/<run_id>`, `/positions/<symbol>` | 범위 한정 검사(두 폴더), 11.5절의 두 행, `sends_no_post` |
| W2-25 | `web/src/features/positions/**`, `web/src/features/orders/**` | 예(주문 취소, 수동 청산, 미상 주문 해소, 종목 차단) | ≈ 1,250 → `positions/`(≈ 480) / `orders/`(≈ 770) | 없음. **제공하는 URL 계약**: `/orders/<intent_id>`, `/orders?order=<id>`, `/orders?tab=`, `/positions/<symbol>` | 범위 한정 검사, 11.5절의 두 행. 명령 본문·헤더 단언(`manual_exit_posts_qty_urgency_expect`, `wrong_qty_cannot_be_sent`, `cancel_confirms_then_posts`, `resolve_*`) |
| W2-26 | `web/src/features/decisions/**`, `web/src/features/reports/**` | 아니오(명령은 본문 없는 `agent.run_now`와 `report.export`뿐이고 공용 버튼으로 나간다) | ≈ 1,100 → `decisions/`(≈ 700) / `reports/`(≈ 400) | 없음. 제공: `/decisions/<run_id>`, `?view=present`, `/reports/<date>` | 범위 한정 검사, 11.5절의 두 행, `block_view_never_throws`, `block_view_labels_keys_with_raw_fallback` |
| W2-27 | `web/src/features/risk/**`, `web/src/features/approvals/**` | 예(거래 상태, 리스크 한도·승인 방식 변경, 승인 판정) | ≈ 1,050 → `risk/`(≈ 800) / `approvals/`(≈ 250) | 없음. 제공: `/risk`, `ApprovalTray`(동결 이름) | 범위 한정 검사, 11.5절의 두 행. `loosening_matrix_matches_core`, `reset_needs_all_acks`, `automatic_blocks_point_to_their_release`, `no_optimistic_removal`, `moved_cards_ignore_clicks_for_a_moment` |
| W2-28 | `web/src/features/system/**`, `web/src/features/activity/**` | 예(대사 차이 해소, 거래일 수정, 백업) | ≈ 1,250 → `system/`(≈ 850) / `activity/`(≈ 400) | 없음. 제공: `/system?tab=reconcile`, `/system?tab=broker`, `/activity?tab=commands` | 범위 한정 검사, 11.5절의 두 행, `notifications_text_html_is_plain`, `events_subject_links`(접두사 없는 `subject` 표본), 구조 검사 A7(와이어 글자 0건) |
| W5-05 (a) | `web/e2e/**`((a)의 나머지 `sim/scenarios/demo_day.toml`은 `simulator.md` 16.4절, (b)는 `deploy.md`) | 아니오 | ≈ 600(`fixture-server.mjs` 300, `smoke.cjs` 220, 나머지 80) | 없음. 앞 웨이브에서: 웹 여덟 패키지, W2-22·W2-23·W3-03·W3-19·W3-20·W4-03·W4-04(부록 A의 W5 머리말) | `npm run e2e`(fixture)가 S1~S12 통과, `SMOKE_TARGET=real`이 S1~S6·S11·S12 통과 |

W2 패키지들이 끝나면 `scripts/check.sh web`이 다시 합동 관문이다. 자리표시 파일의 주인은 그때 W2 패키지로 넘어간다(부록 A 규칙 5).

## 13. 계약 변경 요청과 남은 한계

열린 계약 변경 요청은 없다. CR-FE-01~05는 계약 1.1.0과 아키텍처(4.2절, 13.5절, 부록 A)에 반영됐고 본문은 그 결과를 적는다. 웹을 구현하며 드러난 문서의 빈틈도 본문에 넣었다.

고치지 않기로 하고 남겨 둔 한계:

1. **수동 청산이 `DONE`으로 끝나면 체결인지 브로커의 거절인지 결과만으로는 모른다.** core `ManualExitResult`에는 `state`만 있고 `IntentResult`가 없다. 그래서 `DONE`이면 화면은 언제나 `결과를 확인하세요`로 알리고 `/orders/<intent_id>` 링크를 준다(4.7절). 의도 상세의 `result`가 체결인지 거절인지 보인다.
2. **호가를 보이지 않는다.** `QuoteOut`과 `quote` 프레임의 `bid1`·`ask1`은 계약 1.x에서 언제나 `null`이다(`api.md` 14절 한계 1). 화면은 두 칸을 읽지 않는다.
3. **카나리의 더 조인 한도는 한도 미터에 나오지 않는다.** `RiskStatusOut.limits`는 설정의 한도다(`api.md` 14절 한계 2). 미터에 여유가 보이는데 진입이 거절될 수 있고, 배너의 카나리 표시(3.10절)와 `LimitsCard`의 카나리 칸(6.8절)이 그 단계임을 알린다.
4. **`/system`은 LLM 사용량을 다시 보이지 않는다.** 아키텍처 13.5절의 표는 `/system` 행에도 `/api/llm/usage`를 적지만 같은 값이 개요의 `LlmCostCard`(6.2절)에 있다. 시스템 화면에는 차단기 상태(`llm_breaker`)만 있다(6.10절).
5. **`LATE_ADOPTION` 차단을 푸는 명령이 없다.** `symbol.unblock`은 `OPERATOR` 차단만, `reconcile.resolve_diff`는 대사의 다섯 사유만 푼다(`ops.md` 7.2절). 차단은 다음 날 0시에 만료되고(`execution.md` 6.3절), 화면은 `해제 명령 없음 — 만료되면 풀림`이라고 보인다(6.8절). `ops.md` 15절의 한계 L5와 같은 것이고, 받아들인 한계다: 아키텍처 6.8절이 해제를 `OPERATOR` 사유로 한정한다.
6. **개장 뒤 첫 봉 하나만 있는 동안은 봉 차트도 빈 상태다**(`CHART_MIN_POINTS` = 2). 현재가는 상세의 다른 칸에 보인다.

## 14. 다른 영역에 대한 가정

| id | 문서·패키지 | 기대하는 것 |
|---|---|---|
| A-API-1 | `api.md`, W0-05 | `web/src/api/schema.d.ts`의 `components['schemas']`에 `api.md` 3절의 모델 이름(`…Out`, `…In`, `…Page`, `…List`, 스트림 프레임 `HelloFrame`·`TickFrame`·`QuoteFrame`·`QuoteItem`·`ResetFrame`·`ByeFrame`, `EventOut`, `CommandOut`, `ErrorCode`, `ControlAction`)과 core enum 이름이 그대로 있다. `paths`는 `api.md` 4절의 경로·메서드와 같다 |
| A-API-2 | `api.md` 10.4절, W0-05 | `web/src/api/fixtures/sse_contract.json`이 `{version, contract_version, stream_epoch, frames, scenarios}` 구조이고 시나리오 16개의 이름과 `client` 키(`refetch`, `resume_from`, `reconnect`, `to_login`)가 그 절과 같다. `web/openapi.json`이 같은 커밋의 것이다 |
| A-API-3 | `api.md` 6.4절·7.5절·8절, W2-22, W2-23, W3-19, W3-20 | 명령 `POST`는 200·202 모두 `CommandOut`(`error_message` 포함)을 돌려주고 `GET /api/commands/{id}?wait_ms=`(≤ 10000)는 언제나 200이다. 스트림은 `hello`를 언제나 첫 프레임으로 보내고, 거절은 200 + `bye` 한 프레임이며, 위치는 헤더 `Last-Event-ID` 또는 질의 `last_event_id`로 받는다. `/readyz`는 준비됐을 때만 200이다. 로그아웃은 그 세션의 스트림을 `bye {session_expired}`로 닫는다 |
| A-API-4 | `api.md` 6.2절·7절, W2-22, W2-23 | API가 `API_WEB_DIST_DIR`의 빌드를 같은 출처로 서빙하고(SPA 대체, `/assets/*` 불변 캐시) 아키텍처 13.3절의 CSP를 붙인다. 로그인 429는 `details.retry_after_s`를, 해시가 없으면 503 `login_unavailable`을 준다 |
| A-TS-1 | `testing.md` 3.5절(F-1), W0-06(`scripts/check.sh`), W5-01(`test_sse_contract.py`) | `scripts/check.sh web` = `npm --prefix web run check`. **`--strict`를 주면 `CHECK_STRICT=1`을 내보낸다**(3.2절의 `check:drift`가 읽는다. 내보내지 않으면 도구가 없을 때 비교 없이 통과한다). `tests/contract/api/test_sse_contract.py`가 같은 픽스처로 서버 쪽을 검증한다 |
| A-OP-1 | `ops.md` 10.1절(W4-03), `simulator.md` | `kiwoom-agent sim day --serve --port P --hold`가 `127.0.0.1:P`에서 API와 `API_WEB_DIST_DIR`을 서빙하고, `API_ALLOWED_ORIGINS`·`DASHBOARD_ADMIN_USERNAME`·`DASHBOARD_PASSWORD_HASH` 환경 변수를 읽는다. `kiwoom-agent admin hash-password`는 표준 입력의 비밀번호를 받아 작은따옴표로 감싼 한 줄을 출력한다 |
| A-OP-2 | `ops.md` 2.3절, 6.2절, 7.2절 | heartbeat 구성요소 이름은 `trader`, `api`, `broker`, `stream`, `scheduler`, `agent`, `telegram` 일곱이다. 명령 결과는 core `COMMAND_CATALOGUE`의 결과 모델 필드, 거절은 `CommandErrorCode`다. `prod`에서 느슨해지는 `settings.set`은 `precondition_failed`로 거절된다 |
| A-NR-1 | `notify_reporting.md` | `ReportBlock.data`는 JSON 객체이고 표는 "평평한 객체의 배열", 단위는 키 접미사(`_krw`, `_pct`, `_at`, `_usd_micros`, `_ko`)로 드러난다(6.7절의 렌더러는 어긋난 모양도 깨지지 않고 그린다). `Notification.text_html`을 글자 그대로 보여도 된다. 블록의 키 이름은 그 문서 5.4.2절의 표가 전부이고 화면은 `REPORT_KEY_LABEL`(8.2절)로 한국어 이름을 보인다 — `data`의 키 자체는 바뀌지 않는다 |
| A-RK-1 | `risk.md` | kv `risk/canary`의 값은 불리언 `active`를 가진 JSON 객체다(다른 모양이면 화면은 `카나리: 확인 필요`를 보인다). `RuleResult.rule_id`와 `RiskVerdict.reason_code`는 그대로 보여도 되는 식별자이고 사람이 읽을 설명은 `note_ko`에 있다 |
| A-DP-1 | `deploy.md`, W4-05 | 이미지의 웹 빌드 단계가 `web/`에서 `npm ci` → `npm run build`를 돌리고 `web/dist`를 `API_WEB_DIST_DIR`(`/app/web/dist`)에 둔다. Node는 22.22.2 이상이다. `.gitignore`에 `web/dist/`, `web/node_modules/`, `web/e2e/shots/`가 있다 |
| A-DP-2 | `deploy.md` 12절 | 릴리스 절차(나중에 CI를 두면 거기도)가 `scripts/check.sh --strict all` 앞에서 `npm --prefix web/tools/openapi-gen ci`를 돌려 `check:drift`가 실제로 비교하게 한다. 빠뜨리면 조용히 지나가지 않고 그 검사가 실패한다(3.2절) |
| A-SIM-1 | `simulator.md` 16.4절, W5-05 | `demo_day.toml`의 하루가 왕복 거래(주문·체결이 있는 의도, 청산된 포지션)와 판단이 기록된 실행을 만든다(스모크 S5와 갈무리용). 보유 중인 포지션과 대기 중인 승인은 보장되지 않는다 — 그래서 S5는 청산된 포지션 목록을 쓰고 S8은 승인이 있을 때만 검사한다 |
| A-ENV-1 | 빌드 환경 | Playwright 1.63.0과 Chromium이 `/opt/node-tools`에 전역 설치돼 있다. Node 22, npm 10 |

# k7 - Kiwoom official tooling (2026), competition / starter kit, community wrappers

Research date: 2026-12-22 (KST). Author: web research agent (topic k7_tooling_competition).

## 0. How to read this file

Evidence labels used throughout:

- **VERIFIED** = stated in a WebSearch result gathered this session; the URL is cited.
  IMPORTANT CAVEAT: direct fetching is blocked in this sandbox, so every "VERIFIED" item was read
  through the WebSearch answer summary of the cited page, NOT from the page itself. Treat exact
  strings (command names, env var names, file paths) as "very likely right, re-check against the
  page before hard-coding".
- **RECALL** = from the model's own memory, not confirmed this session.
- **GUESS** = inference.

Search budget note: the shared WebSearch budget (200 calls per turn across all agents) ran out after
24 queries from this agent. Three planned follow-ups did NOT run (official AI guide page contents,
kiwoom-client details, kiwoom-restful details). Gaps caused by that are listed in section 7.

Nothing was cloned, downloaded, pip-installed or executed.

---

## 1. Executive summary (decision-relevant)

1. Kiwoom has an **official GitHub organisation `Kiwoom-Securities`** with at least two repositories:
   `Kiwoom-REST-API` (Python runtime + spec for 337 APIs + examples + two MCP servers + Postman
   collection, Apache-2.0) and `Kiwoom-Plugin` (Claude Code plugin: 8 skills, `/kw-ui`, order-guard
   hooks). The CLI is on PyPI as **`kwcli`** (installed command: **`kiwoomcli`**). Built with LiveData
   (라이브데이터).
2. Official toolchain requires **Python 3.13+ and `uv`** - same Python as our project.
3. There IS a matching competition: **키움증권 "제1회 AI 트레이딩 에이전트 해커톤"** (applications
   2026-12-17 to 2027-01-22, proposal only, no code; final = 24-hour hackathon 2027-02-13/14 for
   10 teams; awards 2027-02-26; total prize KRW 10M). All trading is in the **mock (모의투자)**
   environment. "Basic training and a **starter kit** are provided on the day" plus free LLM
   credits per team.
4. **The starter kit's contents are NOT public** (no repository, no file list, no tech stack found).
   The user's statement that the kit lays an "auth / quote / order skeleton" and an "agent template"
   could not be confirmed or refuted from public sources. Evaluation criteria (return vs MDD vs
   design document vs presentation weights) were also NOT found.
5. Consequence for our architecture: keep our own thin Kiwoom client behind a port/adapter
   interface (auth, quotes, orders, account, WebSocket) so the organiser kit - most plausibly built
   on the official `Kiwoom-REST-API` runtime / `kiwoomcli` (GUESS) - can be dropped in as an
   alternative adapter. Default everything to the mock domain.
6. Official tooling safety conventions worth mirroring: orders disabled by default, preview step
   that sends nothing, explicit `confirm=true` to transmit, default account = mock, account numbers
   masked, credentials never pass through the chat / LLM context.

---

## 2. Official Kiwoom developer tooling (2026)

### 2.1 Timeline

| Date | Event | Status | Source |
|---|---|---|---|
| 2025-03 (approx.) | Kiwoom REST API service launched | RECALL (one result title "코딩 없이 자동매매 가능…키움증권, 'REST API' 서비스 출시" seen, date not read) | https://www.biztribune.co.kr/news/articleView.html?idxno=331403 |
| 2025-05-16 | "AI 코딩 어시스턴트" launched on the REST API homepage | VERIFIED | https://www.sentv.co.kr/article/view/sentv202505160030?d=pc , https://www.viva100.com/article/20250516500375 |
| 2026-07-21 | CLI + 207 sample codes released (domestic stocks), with LiveData. MCP + plugin announced "for August" | VERIFIED | https://view.asiae.co.kr/article/2026072108591833704 , https://www.sedaily.com/article/20069903 , https://www.meconomynews.com/news/articleView.html?idxno=132949 |
| 2026-09-10 | MCP servers (2) + AI coding tool plugin released; CLI gains US stocks | VERIFIED | https://www.metroseoul.co.kr/article/20260910500325 , https://www.lcnews.co.kr/news/articleView.html?idxno=208096 , https://www.g-enews.com/article/Securities/2026/09/202609101024406912923c501012_1 |
| 2026-12-17 | Hackathon recruitment opens (see section 3) | VERIFIED | https://linkareer.com/activity/371394 |

Discrepancy recorded: July articles said MCP/plugin would ship in **August**; later articles report
the actual release as **2026-09-10**.

Press framing: sample code (1), CLI (2), MCP (3), plugin (4) = "AI 개발도구 라인업 완성";
the MCP/plugin release is described as the "4th development tool".

### 2.2 Distribution map

| Artifact | Where | Name | Status | Source |
|---|---|---|---|---|
| GitHub organisation | github.com | `Kiwoom-Securities` | VERIFIED | https://github.com/Kiwoom-Securities/Kiwoom-REST-API |
| Main repo | GitHub | `Kiwoom-Securities/Kiwoom-REST-API` - title "키움증권 공식 REST API 클라이언트 · 샘플코드 · CLI(kwcli)" | VERIFIED | same |
| Plugin repo | GitHub | `Kiwoom-Securities/Kiwoom-Plugin` (has `SETUP-PLUGIN.md`) | VERIFIED (one search confirmed the file URL; another search could not list it from the org page) | https://github.com/Kiwoom-Securities/Kiwoom-Plugin/blob/main/SETUP-PLUGIN.md |
| CLI package | PyPI | `kwcli` (version 1.0.3 mentioned; requires Python >= 3.13) | VERIFIED | https://github.com/Kiwoom-Securities/Kiwoom-REST-API/blob/main/README.md |
| CLI executable | - | `kiwoomcli` (README) vs `kwcli` (press releases) - see 2.4 | VERIFIED (conflict) | README above; https://www.sedaily.com/article/20069903 |
| MCP bundle | in repo `mcpb/` | `mcpb/kiwoom-spec-mcp-1.0.1.mcpb` (Claude Desktop, double-click install) | VERIFIED | README above |
| MCP directory listing | Glama | "Kiwoom Securities OpenAPI MCP" | VERIFIED | https://glama.ai/mcp/servers/Kiwoom-Securities/Kiwoom-REST-API |
| Docs index | Context7 | `kiwoom-securities/kiwoom-rest-api` | VERIFIED (listing exists; content not read) | https://context7.com/kiwoom-securities/kiwoom-rest-api |
| Official AI guide | Kiwoom portal | `openapi.kiwoom.com/m/guide/ai?guideNum=05` (mentions `SETUP-MCP.md`, `~/.claude.json`, `claude mcp list`) | VERIFIED (exists; content only glimpsed) | https://openapi.kiwoom.com/m/guide/ai?guideNum=05 |
| npm package | npm | none official found. `kiwoom-rest-api` on npm belongs to the unofficial `KKimj/Kiwoom-REST-API` | VERIFIED (for the unofficial one) | https://github.com/KKimj/Kiwoom-REST-API |
| Python SDK on PyPI | PyPI | No official importable SDK package name found; the runtime lives in the repo folder `kiwoom/` and is used via `uv sync` | VERIFIED that the folder exists; absence of a PyPI SDK is a GUESS | README above |

Language: Python (3.13+), tooling `uv`. Licence: **Apache License 2.0**; redistributions should
include `LICENSE.md` and `NOTICE`; the "Kiwoom" name and logo are trademarks; use of the OpenAPI
service itself follows Kiwoom's terms. VERIFIED via two search answers
(https://github.com/Kiwoom-Securities/Kiwoom-REST-API , https://glama.ai/mcp/servers/Kiwoom-Securities/Kiwoom-REST-API);
one other search answer said it "could not confirm the licence type from the badge" - re-check the
LICENSE file once.

Popularity signal (not important): stars reported as 84 on one page and 192 on a trend tracker
(https://trendshift.io/repositories/339594). Several forks exist with the same name
(`MasterK1994/Kiwoom-REST-API`, `samuel426/Kiwoom-REST-API`, `keycolor/Kiwoom-REST-API`) - these are
forks, not official.

Possible confusion: `KiwoomAX/kw-plugins` is described as "KiwoomAX 사내 클로드 코드 마켓플레이스"
(internal marketplace, plugins `kw-control-tower`, `kw-environment`). Relationship to the public
`Kiwoom-Plugin` is unknown. https://github.com/KiwoomAX/kw-plugins

### 2.3 Repository layout: `Kiwoom-Securities/Kiwoom-REST-API`

VERIFIED (README summaries): https://github.com/Kiwoom-Securities/Kiwoom-REST-API/blob/main/README.md

| Path | Contents |
|---|---|
| `kiwoom/` | OAuth + REST + WebSocket runtime and the full spec of 337 APIs |
| `examples/` | Function-named Python examples, **362** files: OAuth 2, 국내주식 226, 미국주식 134 |
| `mcp_spec/` | MCP server `kiwoom-spec-mcp` (no app key needed) |
| `mcp_exec/` | MCP server `kiwoom-exec-mcp` (app key needed) |
| `mcpb/` | Prebuilt Claude Desktop bundles (`.mcpb`) + install scripts for CLI clients; has `mcpb/README.md` |
| `postman/` | Postman collection: 306 HTTP APIs for PRD and MOCK environments (612 requests) |
| `SETUP-MCP.md` | MCP setup guide (referenced by the official portal AI guide) |
| `LICENSE.md`, `NOTICE` | Apache-2.0 |

API counts:

| Count | Meaning | Status / source |
|---|---|---|
| 337 | total APIs (domestic + US stocks) | VERIFIED, README |
| 306 | HTTP APIs (in Postman, x2 environments = 612 requests) | VERIFIED, README |
| 2 + 183 + 121 | OAuth 2, domestic HTTP 183, US HTTP 121 (= 306) | VERIFIED only via the fork `MasterK1994/Kiwoom-REST-API` https://github.com/MasterK1994/Kiwoom-REST-API |
| 31 | WebSocket APIs, provided as Python examples | VERIFIED only via the same fork |
| 207 | sample codes at the July 2026 launch (domestic only) | VERIFIED, press |
| 362 | examples in the current README (after US stocks were added) | VERIFIED, README |

Discrepancy recorded: "207 sample codes" (July press) vs "362 examples" (current README). Most
likely growth after US-stock support (GUESS); the task's "207" is the launch figure.

Example paths quoted by the README / guide (VERIFIED, same README URL):

```
examples/국내주식/종목정보/list_domestic_stocks.py
examples/국내주식/시세/get_domestic_stock_quote.py
examples/국내주식/차트/get_domestic_stock_daily_chart.py
examples/국내주식/계좌/list_domestic_accounts.py
examples/국내주식/주문/            # real order / amend / cancel can execute - caution
examples/국내주식/신용주문/        # same caution
```

Running the examples (VERIFIED, README):

```
uv sync
uv run python "examples/..."
```

WebSocket examples: one search answer said real-time examples come in two patterns, `async.py`
and `pubsub.py`, and "keep the connection open so they may run for a long time"; a later search
could not confirm those file names in the official repo. Status: single-source, unconfirmed.

Not found: the Python import surface of `kiwoom/` (class names, method signatures, how the
rate limiter / retry / token refresh is exposed, whether there is an asyncio client).

### 2.4 CLI: PyPI `kwcli` / command `kiwoomcli`

| Item | Value | Status | Source |
|---|---|---|---|
| Install (press) | `pip install kwcli` | VERIFIED | https://view.asiae.co.kr/article/2026072108591833704 |
| Install (README) | `uv tool install kwcli` | VERIFIED | README |
| Command name (README) | `kiwoomcli` ("PyPI 패키지 kwcli를 별도로 설치하며, 설치 후 명령은 kiwoomcli") | VERIFIED | README |
| Command name (press) | `kwcli setup`, `kwcli spec search` | VERIFIED | https://www.sedaily.com/article/20069903 |
| One-time setup | `kiwoomcli setup` - enter app key/secret, stored in the OS credential store | VERIFIED | README |
| Credential store | macOS Keychain / Windows Credential Manager / Linux Secret Service; never in the project folder or Git; shared by the CLI and the sample code | VERIFIED | README |
| Auth check | `kiwoomcli auth status` - shows whether credentials exist and token expiry time | VERIFIED | README |
| Example query | `kiwoomcli domestic stocks info --code 005930` | VERIFIED | README |
| Profiles | `--profile <alias>` for multiple accounts (e.g. a mock profile and a live profile) | VERIFIED | README |
| Spec search | `kiwoomcli spec search ...` (press: `kwcli spec search`) | VERIFIED | press + README |
| Markets | domestic + US stocks, same command style; real-time quote reception; import of 영웅문 HTS condition-search formulas | VERIFIED | https://www.kdfnews.com/news/articleView.html?idxno=187817 and sibling articles |
| Orders | confirmation step applied by default; "sent only after explicit confirmation" | VERIFIED | press + README |
| Keys | App Key / Secret are issued separately for production and mock ("운영/모의 각각") | VERIFIED | README |
| Exact order command syntax | not found (`kiwoomcli domestic stocks --help` to discover) | UNKNOWN | - |

Conflict to keep in mind: press says the executable is `kwcli`; the README says the PyPI package is
`kwcli` and the executable is `kiwoomcli`. Trust the README (GUESS: press simplified, or the name
changed between 1.0.0 and 1.0.3).

Engineering note for our Docker/VM deployment (GUESS based on the verified keychain design): the
official credential flow assumes an OS keychain; "Linux Secret Service" is normally absent in a
headless container. Our own client should read app key/secret from environment variables or a
mounted secret file instead of depending on `kiwoomcli setup`.

### 2.5 MCP servers (released 2026-09-10)

Two servers (press: "찾는 서버" and "실행 서버"), compatible with Claude Code, Cursor, etc.

| Server | Key needed | Purpose | Tools seen |
|---|---|---|---|
| `kiwoom-spec-mcp` ("찾는 서버") | no | search the 337 API specs, return runnable example code | `ping`, `spec_groups`, `spec_search`, `spec_show`, `get_example` (VERIFIED, Glama) |
| `kiwoom-exec-mcp` ("실행 서버") | yes | quote + account queries; order preview and submission only when enabled | tool names NOT found (an `order_preview` tool name was searched for and not found) |

Spec-server tool behaviour (VERIFIED, https://glama.ai/mcp/servers/Kiwoom-Securities/Kiwoom-REST-API
and its `/tools/spec_search`, `/tools/spec_show`, `/tools/get_example`, `/tools/spec_groups` pages):

- `spec_search`: search by API ID, Korean name, category, or request/response field; filter by
  market or CLI group. The spec index is in **Korean** - English terms return no hits.
- `spec_show`: full contract of one endpoint (HTTP method, path, request/response fields).
- `spec_groups`: spec counts per market and group = taxonomy for `spec_search` filters and for
  `kiwoomcli` command paths.
- `get_example`: runnable example code for an endpoint, fetched from the official GitHub repo.

Safety model (VERIFIED, press + README):

- Default account is **mock (모의투자)**; order capability is **off by default**.
- If ordering is not explicitly enabled at install time, the order tools are **not created at all**.
- Preview step sends no real order request; transmission needs a preview followed by
  `confirm=true`.
- Credentials do not pass through the chat window; account numbers are auto-masked; the AI cannot
  enter the App Key on the user's behalf.
- The exec server runs through the official `kiwoomcli`.

Installation:

- Claude Desktop: prebuilt `.mcpb` bundle (double-click), asks for App Key, App Secret, account
  type and whether to enable ordering (VERIFIED, press).
- Claude Code / Codex and other CLI clients: install script in `mcpb/`; "choose only one
  depending on your MCP client" (VERIFIED, README).
- Third-party blog (text partly garbled, LOW confidence): registration command of the form
  `<UV_PATH> run --frozen --directory <REPO_PATH>/mcp_exec kiwoom-exec-mcp`, with an environment
  variable `KIWOOM_MODE=demo` plus App Key/Secret; the spec server is registered as `kiwoom-spec`.
  https://the-underdogs.kr/news/kiwoom-mcp-claude-order-approval
- The exact env var that enables ordering was NOT found. Unofficial projects use other names
  (`KIWOOM_IS_MOCK`, `KIWOOM_ENV`) - do not mix them up.

### 2.6 Plugin: `Kiwoom-Securities/Kiwoom-Plugin`

VERIFIED: https://github.com/Kiwoom-Securities/Kiwoom-Plugin/blob/main/SETUP-PLUGIN.md and press
(https://www.newsfreezone.co.kr/news/articleView.html?idxno=708591 ,
https://www.kdfnews.com/news/articleView.html?idxno=187817).

Install (Claude Code):

```
/plugin marketplace add Kiwoom-Securities/Kiwoom-Plugin
/plugin install kiwoom-plugin@kiwoom-plugin
# verify in a new session:
claude plugin list        # expect: kiwoom-plugin
```

| Component | Detail |
|---|---|
| Nature | a trading skill bundle that calls an installed `kiwoomcli` as a subprocess |
| Skills | 8: environment check, stock research, market overview (시황), account / holdings, portfolio diagnosis (by investor profile; gives NO buy/sell recommendation), order (human confirmation mandatory), "make your own function", (8th not individually named in results) |
| Command | `/kw-ui` (workspace screen command) |
| Hooks | order-guard hooks incl. `prod_guard` (blocks live orders). Claude Code only - "Codex·Antigravity에서는 동작하지 않음" |
| MCP | read-only MCP `kw-state` (stated by one search answer from the guide's table; another search could not confirm it) |
| Verification step | runs one read-only skill smoke test; never places an order to verify |

### 2.7 AI coding assistant (AI 코딩 어시스턴트)

VERIFIED: https://www.sentv.co.kr/article/view/sentv202505160030?d=pc ,
https://www.thevaluenews.co.kr/news/190381 , FAQ https://openapi.kiwoom.com/assist/assist0202

- Launched **2025-05-16** (not a 2026 release). Generative-AI model + Kiwoom's RAG.
- A web chat on the Kiwoom REST API homepage; no installation; available after applying for API use.
- Natural-language question -> code example (order, quote, balance, ...), recommended API item,
  and the spec (request method, input fields). Languages: Python, Java, etc.
- Limits (FAQ): only answers REST-API questions; answers may be wrong; Kiwoom takes no
  responsibility.
- Not distributed as a package; not usable from our sandbox (portal host blocked).

### 2.8 What this means for our own client

- We may read the official repo as the authoritative spec source (337 APIs, Postman PRD/MOCK
  collections, examples) once network access allows; Apache-2.0 permits reuse with LICENSE/NOTICE.
  (This session's rule: do not download/execute it now.)
- Official runtime requires Python 3.13+ - compatible with our stack.
- Mirror its order-safety conventions in our agent: mock by default, order capability behind an
  explicit flag, preview/dry-run path, explicit confirmation or policy gate before transmission,
  masked account numbers in logs / LLM prompts / dashboard, secrets never in LLM context.

RECALL (not verified this session; another research topic owns the protocol details): production
base `https://api.kiwoom.com`, mock base `https://mockapi.kiwoom.com`; token via `POST /oauth2/token`
with JSON `{"grant_type":"client_credentials","appkey":"...","secretkey":"..."}`; TR selected by the
`api-id` header; continuation through `cont-yn` / `next-key` headers; WebSocket at
`wss://api.kiwoom.com:10000/api/dostk/websocket` (mock: `wss://mockapi.kiwoom.com:10000/...`).

---

## 3. Competition: 키움증권 "제1회 AI 트레이딩 에이전트 해커톤"

Primary sources (VERIFIED via search summaries): listing https://linkareer.com/activity/371394 ;
official page https://openapi.kiwoom.com/m/hackathon/hackathonIntro?dummyVal=0 (URL only, content
not readable here); news https://www.economytribune.co.kr/news/articleView.html?idxno=3904737 ,
https://www.ddaily.co.kr/page/view/2026122109402833079 ; tracker
https://github.com/mahomes2-afk/securities-activity-tracker/issues/12

| Item | Value | Status |
|---|---|---|
| Organiser | 키움증권 (Kiwoom Securities) | VERIFIED |
| Official page | `openapi.kiwoom.com/m/hackathon/hackathonIntro` (on the REST API portal) | VERIFIED (URL) |
| Contact | 운영사무국 `grmotu@kiwoom.com` | VERIFIED (linkareer) |
| Task | build an AI agent that uses the Kiwoom REST API for stock selection, investment decisions and orders | VERIFIED |
| Eligibility | students enrolled or on leave at Korean universities / graduate schools; any major, no coding experience required | VERIFIED |
| Team size | individual or team of up to 3 | VERIFIED |
| Application window | 2026-12-17 to 2027-01-22 | VERIFIED |
| How to apply | register on the recruitment site, then submit a **proposal (제안서); no code required** | VERIFIED |
| Finalists | 10 teams; finalists notified separately | VERIFIED |
| Final | 2027-02-13 (Sat) to 2027-02-14 (Sun), 24-hour hackathon | VERIFIED |
| Awards | 2027-02-26 (Fri) | VERIFIED |
| Prize | total KRW 10,000,000: 1st 5,000,000 / 2nd 3,000,000 / 3rd 2,000,000; plus Kiwoom experience-type internship opportunity for outstanding participants | VERIFIED |
| Trading environment | "본 대회의 모든 매매는 모의투자 환경에서 이루어지며 실제 투자 수익과는 무관" - mock only | VERIFIED |
| Account requirement | finalists need a Kiwoom Securities account to use the mock environment | VERIFIED |
| Support | free LLM credits per team; "당일 기본적인 교육과 스타터킷이 제공"; dev training, technical mentoring, dev environment for AI model use | VERIFIED |
| LLM provider for the credits | not stated | UNKNOWN |
| Starter kit contents / stack / repo | not published | UNKNOWN |
| Evaluation criteria (return, MDD, design document, presentation, weights) | not found | UNKNOWN |
| Proposal template, length, selection criteria | not found | UNKNOWN |
| Allowed markets / order types / universe / capital / API-call limits in the final | not found | UNKNOWN |
| Venue of the final | not found | UNKNOWN |
| Whether pre-written code may be brought to the 24h final | not found | UNKNOWN |

Date discrepancy resolved: one search answer attributed "21일부터 내년 1월 10일까지" to the
hackathon. That window belongs to a different programme announced on 2026-12-21, the
**키움증권 대학생 앰버서더 1기** (50 students, KRW 300k/month, activity Feb-Apr 2027). The
hackathon window is 12-17 to 01-22 (linkareer + tracker issue agree).

What "starter kit" can be said to be, honestly:

- VERIFIED: a starter kit and basic training are handed out "on the day" (of the final), aimed at
  participants with no development experience.
- GUESS: it is built on the official `Kiwoom-Securities/Kiwoom-REST-API` runtime / `kiwoomcli` /
  MCP servers (Python 3.13 + uv), because that is Kiwoom's own freshly released tooling and the
  hackathon page lives on the same REST API portal.
- GUESS: mock-domain keys and a mock account per team.
- The user's description ("organiser kit lays the auth / quote / order skeleton; agent template")
  is plausible but has no public source. No agent framework (LangGraph or otherwise) is named
  anywhere public.

Implications for our build:

1. The preliminary round is judged on a **proposal document**, not code - the SQLite decision
   log, architecture and risk controls we build now are raw material for the proposal and the
   final presentation.
2. The final is 24 hours with the kit provided on site; a pre-built, kit-agnostic agent core
   (decision graph, risk rules, ledger, dashboard, Telegram) with a swappable broker adapter is
   the safest shape.
3. Mock-only: develop and test against `mockapi` semantics. Third-party, low-reliability claims
   seen in a blog summary: mock environment supports **KRX only**, and rate limits are "mock 1
   call/s, live 5 calls/s" (https://bullstory.io/blog/... - unofficial; verify in the protocol
   research before relying on it).
4. Eligibility is restricted to Korean university / graduate students (solo or up to 3).

### 3.1 Other competitions found (not Kiwoom-REST-API agent contests)

| Event | Organiser / API | Notes | Source |
|---|---|---|---|
| 키움증권 대학생 투자대회 / "투자 챌린지" (2026, total prize KRW 60M) | Kiwoom; an investing contest, not an API/agent contest (API use not mentioned) | announced around June 2026 | https://www.sedaily.com/article/20058413 , https://www.kyungjeilbo.com/view/20260622101020039 |
| 제2회 전국 대학생 AI 시스템트레이딩 대회 (total KRW 5.9M, applications from 2026-09-28) | 숭실대; **LS증권** API + mock account, overseas futures | not Kiwoom | https://www.etnews.com/20260923000108 |
| 한국투자증권 대학생 모의투자대회 "AI리그" | 한국투자증권 Open API | not Kiwoom | https://www.pinpointnews.co.kr/news/articleView.html?idxno=489759 |
| "AI vs 인간 실전 투자 대결" | etnnews site | unrelated | https://etnnews-ai-trade.life/ |
| 국부펀드 KIC AI 에이전트 공모전 | KIC via daker.ai | unrelated to Kiwoom API | https://daker.ai/public/hackathons/kic-ai-agent-competition |

No other organiser-provided starter kit for a Kiwoom-REST-API agent contest in 2026 H2 / early
2027 was found.

---

## 4. Community wrappers and related projects (names and coverage only)

None of these were downloaded or installed. All rows are VERIFIED only as "exists and is described
this way in search results" unless marked.

### 4.1 Python wrappers

| Project | Package | Coverage / notes | Source |
|---|---|---|---|
| `younghwan91/kiwoom-client` (repo also reachable as `younghwan91/kiwoom-rest-api`) | PyPI `kiwoom-client` | 186 Korean-equity endpoints ("국내주식 엔드포인트 전수"), sync + async clients, auto token refresh, real-time WebSocket, bundled MCP server, Claude Code plugin listing; mock via `is_mock=True`. WARNING from its README: installing by the repo name `kiwoom-rest-api` pulls a different author's PyPI package. Has a PR comparing itself with the official repo (#62). | https://github.com/younghwan91/kiwoom-client , https://github.com/younghwan91/kiwoom-rest-api , https://github.com/younghwan91/kiwoom-client/pull/62 |
| `bamjun/kiwoom-rest-api` | PyPI `kiwoom-rest-api` (0.1.12) | "Python client for Kiwoom REST API to access stock market data"; author attribution of the PyPI name to bamjun is a GUESS (name match) | https://github.com/bamjun/kiwoom-rest-api , https://pypi.org/project/kiwoom-rest-api/ |
| `breadum/kiwoom-restful` | PyPI `kiwoom-restful` | "키움증권 REST API 파이썬 심플 라이브러리"; hides protocol detail; Python >= 3.10; last update about 462 days before the search (stale) | https://github.com/breadum/kiwoom-restful , https://pypi.org/project/kiwoom-restful/ |
| `pykiwoom-rest` (`min9lin9/pykiwoom-rest`, also seen under `unohee/pykiwoom-rest`) | PyPI `pykiwoom-rest` | unofficial wrapper usable from Python, CLI and MCP; has `docs/KIWOOM_API_REFERENCE.md` | https://github.com/min9lin9/pykiwoom-rest , https://github.com/unohee/pykiwoom-rest/blob/master/docs/KIWOOM_API_REFERENCE.md |
| `kiwoomRest` | PyPI `kiwoomRest` | exists; coverage not read | https://pypi.org/project/kiwoomRest/ |
| `kanggihoo/kiwoom-rest-api` | - | exists; coverage not read | https://github.com/kanggihoo/kiwoom-rest-api |
| `ady95/kr-daytrading-ai-tutorial` | - (book example code) | `src/kiwoom_api/` REST + WebSocket client with token cache, rate-limit retry, continuation queries; mock-trading auto-trade walkthrough | https://github.com/ady95/kr-daytrading-ai-tutorial |

### 4.2 Specs, other languages, MCP servers, apps

| Project | What | Source |
|---|---|---|
| `KKimj/Kiwoom-REST-API` | OpenAPI 3.1.0 spec of the Kiwoom REST API + MCP server; npm package `kiwoom-rest-api` (unofficial despite the same repo name as the official one) | https://github.com/KKimj/Kiwoom-REST-API |
| `ryanshim10/kiwoom-api-docs` | API docs mirror | https://github.com/ryanshim10/kiwoom-api-docs |
| `dongbin300/KiwoomRestApi.Net` | .NET wrapper, NuGet `KiwoomRestApi.Net` | https://github.com/dongbin300/KiwoomRestApi.Net |
| `smallfish06/krsec` (`pkg/kiwoom`), `suapapa/go_kioom` | Go clients | https://pkg.go.dev/github.com/smallfish06/krsec/pkg/kiwoom |
| `ChunSam/kiwoom-mcp-server` | read-only MCP (market data, account inquiry, ISA calculator) | https://github.com/ChunSam/kiwoom-mcp-server |
| `java-jaydev/kiwoom-mcp`, `kwonsw812/kiwoom-mcp`, `hongikjun11/kiwoom-mcp`, `ljy2855/agent-trader` | unofficial MCP servers | https://github.com/java-jaydev/kiwoom-mcp , https://github.com/kwonsw812/kiwoom-mcp , https://github.com/ljy2855/agent-trader |
| `twbeatles/kiwoom-automatic-trader` | PyQt6 GUI auto-trader on REST + WebSocket | https://github.com/twbeatles/kiwoom-automatic-trader |
| `pinehill99/Vibe-Trading-KR` | Korean fork of an agent trading project with KIS / LS / DB / Kiwoom connectors (source install only) | https://github.com/pinehill99/Vibe-Trading-KR/blob/main/README_ko.md |
| `MS-Song/ai-tradding` | KIS + Kiwoom + Gemini/Groq project | https://github.com/MS-Song/ai-tradding |

Naming hazard (important for `pip` / `npm`): the string "kiwoom-rest-api" refers to at least four
different things - the official GitHub repo `Kiwoom-Securities/Kiwoom-REST-API` (not on PyPI under
that name), the PyPI package `kiwoom-rest-api` (third party), the npm package `kiwoom-rest-api`
(KKimj, third party), and the alias repo of `kiwoom-client`. Our project uses its own thin client
and should depend on none of them.

---

## 5. Suggested interface boundary (derived, GUESS-level design input)

Because the kit is unknown, define the broker port by capability, matching what both the official
runtime and every wrapper expose:

```
BrokerPort
  authenticate() -> Token(expires_at)
  get_quote(code) / get_orderbook(code) / get_daily_chart(code, ...)
  list_accounts() / get_balance() / get_holdings() / get_open_orders() / get_fills(date)
  place_order(side, code, qty, price, order_type) -> order_no
  amend_order(order_no, ...) / cancel_order(order_no, ...)
  stream(subscriptions) -> async iterator of real-time events (quotes, order/fill notices)
Config
  env: "mock" (default) | "prod"
  orders_enabled: false by default; dry_run preview path
```

Adapters: `OwnKiwoomAdapter` (our httpx/websockets client + rate limiter + retry) now;
`StarterKitAdapter` (wrapping whatever the organiser hands out) later.

---

## 6. Source list

Official / primary:
- https://github.com/Kiwoom-Securities/Kiwoom-REST-API
- https://github.com/Kiwoom-Securities/Kiwoom-REST-API/blob/main/README.md
- https://github.com/Kiwoom-Securities/Kiwoom-Plugin/blob/main/SETUP-PLUGIN.md
- https://glama.ai/mcp/servers/Kiwoom-Securities/Kiwoom-REST-API (+ `/tools/spec_search`, `/tools/spec_show`, `/tools/get_example`, `/tools/spec_groups`)
- https://openapi.kiwoom.com/m/guide/ai?guideNum=05
- https://openapi.kiwoom.com/assist/assist0202
- https://openapi.kiwoom.com/m/hackathon/hackathonIntro?dummyVal=0
- https://linkareer.com/activity/371394

Press:
- CLI (2026-07-21): https://view.asiae.co.kr/article/2026072108591833704 , https://www.asiae.co.kr/en/article/2026072108591833704 , https://www.sedaily.com/article/20069903 , https://www.meconomynews.com/news/articleView.html?idxno=132949 , https://www.joongangenews.com/news/articleView.html?idxno=534079 , https://news.nate.com/view/20260721n18243 , https://v.daum.net/v/bPtjcAaeao
- MCP / plugin (2026-09-10): https://www.metroseoul.co.kr/article/20260910500325 , https://www.lcnews.co.kr/news/articleView.html?idxno=208096 , https://www.kdfnews.com/news/articleView.html?idxno=187817 , https://www.joongangenews.com/news/articleView.html?idxno=547148 , https://www.g-enews.com/article/Securities/2026/09/202609101024406912923c501012_1 , http://www.sisacast.kr/news/articleView.html?idxno=99921 , https://www.newsfreezone.co.kr/news/articleView.html?idxno=708591 , https://www.alphabiz.co.kr/news/articleView.html?idxno=184136 , https://news.nate.com/view/20260910n30113
- AI coding assistant (2025-05): https://www.sentv.co.kr/article/view/sentv202505160030?d=pc , https://www.viva100.com/article/20250516500375 , https://www.thevaluenews.co.kr/news/190381
- Hackathon / ambassador (2026-12): https://www.economytribune.co.kr/news/articleView.html?idxno=3904737 , https://www.ddaily.co.kr/page/view/2026122109402833079 , https://www.newspim.com/news/view/20261221000319 , https://news.nate.com/view/20261221n08027
- Tracker: https://github.com/mahomes2-afk/securities-activity-tracker/issues/12

Third-party / low confidence:
- https://the-underdogs.kr/news/kiwoom-mcp-claude-order-approval
- https://bullstory.io/blog/ (키움 모의 투자 신청법과 대학생 대회 총정리)
- https://github.com/MasterK1994/Kiwoom-REST-API (fork; used for the 2/183/121/31 breakdown)

---

## 7. Explicit unknowns / open questions

1. Starter kit: contents, language, framework, repo, whether it wraps `kiwoomcli` or the `kiwoom/`
   runtime, whether it ships an agent template - nothing public.
2. Hackathon evaluation criteria and weights (return, MDD, design document, presentation), proposal
   template, allowed markets / order types / capital, rules about pre-written code, venue.
3. Which LLM provider the free credits are for (affects our choice of the anthropic SDK).
4. Whether this user/team meets the eligibility (Korean university / graduate students, <= 3).
5. Official executable name: `kiwoomcli` (README) vs `kwcli` (press).
6. `kiwoom-exec-mcp` tool names and the exact flag / env var that enables ordering
   (`KIWOOM_MODE=demo` seen only in a garbled third-party blog).
7. Python API of the official `kiwoom/` runtime (sync vs asyncio, rate limiter, retry, token cache).
8. Names of the WebSocket example files (`async.py` / `pubsub.py` single-source).
9. Full repository list of the `Kiwoom-Securities` org; existence of `kw-state` MCP in the plugin.
10. Mock-environment constraints (KRX only, 1 call/s) come from an unofficial blog here.
11. Not searched because the search budget ran out: contents of the official portal AI guide
    (`guide/ai?guideNum=01..05`), details of `kiwoom-client` and `kiwoom-restful` (licence, version,
    rate-limit handling).

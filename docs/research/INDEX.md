# INDEX — research notes for the Kiwoom auto-invest agent

Librarian pass, 2026-12-22 (Tue, KST). All notes live in `docs/research/`
(called `R/` below). This file points into the notes; it does not replace them. Section numbers such as
"l4 §1.10" refer to headings inside the note.

## 0. Status of the collection

- **Assigned notes: 12 of 12 present, all read in full. None is missing.**
- **Not in the assigned list but present in `R/`:** `k1_auth_protocol.md`, `k2_quotes_charts.md`, `k3_orders.md`,
  `k4_account.md`, `k5_websocket.md`, `k6_limits_errors_gotchas.md`, `k7_tooling_competition.md`.
  The librarian did **not** open them and did **not** audit where their content came from. Everything the twelve
  assigned notes import from them (TR ids, field names, error codes, rate limits, WebSocket message shapes,
  hackathon rules) is carried here as **"needs the official spec"** (section 6). The orchestrator should state
  whether the K-notes may be used before anyone builds on them. Citing notes: m2 (k3, k4, k6, k7), l4 (k5),
  s1 (k3, k4, k6, k7), m1 (defers to "Kiwoom spec notes" without quoting them).
- **The operator starter kit named in the user request was not available to any assigned note.** Every note
  assumes our own thin Kiwoom client. That departs from "starter-kit template first" and must be surfaced.
- Sandbox limits that shaped the evidence: the Kiwoom, Anthropic and Telegram hosts are blocked (l8 §9, l9 §10) and
  no note made a live call to any of them; Docker Hub answered 429 all session (l8 §1); the shared WebSearch budget
  ran out while m1 (25 queries answered), s1 (4), m2 (3) and l9 (1) were being written.

### 0.1 Evidence labels used by the notes (they differ per note)

| Meaning | m1 | s1 | m2 | l9 | l2 | l4 | l1, l3, l5, l6, l7, l8 |
|---|---|---|---|---|---|---|---|
| Executed in this session | — (the §5.4 code carries no label; the librarian ran it) | — | [C] computed | RAN | [verified] | [RUN]; [SRC] = installed source read | the default; exceptions are marked |
| WebSearch answer summary (the page itself was not opened) | V; V3 = third-party blogs only | V | [V] | VERIFIED | — | — | — |
| Local file: bundled claude-api reference or a sibling note | — | V-local | [S:...] sibling | — | [doc] | "from k5" | — |
| Recall / guess | R / G | R / G | [R] / [G] | RECALL / GUESS | — | [G], UNTESTED | "(recall)", **UNTESTED** |

Confidence grades used in this index: **A** executed (and re-executed by the librarian where section 7 says so);
**B** stated by a search summary that cites news, broker or exchange pages (m1 "V", m2 "[V]", s1 "V");
**C** third-party blog only (m1 "V3"), a single low-reliability page, or imported from a sibling note;
**D** recall or guess; **X** needs the official spec. Grade B is still second-hand: nobody opened the pages.

## 1. Files: what each covers and who should read it

| Id | File (under `R/`) | Covers | Evidence base | Primary readers |
|---|---|---|---|---|
| m1 | `m1_krx_market_rules.md` | KRX and NXT sessions, KRX after-market (since 2026-09-14), call auctions, order types per session, tick tables, price limit, VI, circuit breakers, alert/halt statuses, lot, T+2, year-end and first-day schedule, 수능 day, 2026/2027 holidays (machine-readable JSON in §13.3) | 25 search summaries, rest recall; no scratch dir | execution, risk, scheduler, Kiwoom client |
| m2 | `m2_fees_taxes_mock.md` | 2026 sell tax, commission real vs mock, mock (모의투자) rules and hosts, 미수 avoidance in three layers, P&L data model with dated fee/tax schedules, calibration probe | 3 search summaries, mostly recall, sibling K facts | execution, risk, storage, Kiwoom client |
| s1 | `s1_llm_trading_agent_design.md` | Deterministic vs LLM split, fail-safe table, prompt inputs and cache layout, decision schema, decision cycle, memory, guards and cost hurdle, cost and latency, evaluation, human approval | 4 search summaries, bundled reference, rest design opinion (G) | agent graph, LLM, risk, storage (evaluation) |
| l1 | `l1_langgraph.md` (+ `l1_langgraph/`, p01–p15) | StateGraph + AsyncSqliteSaver, crash and resume, `@task`, interrupt and `Command`, RetryPolicy, timeouts, durability, serialization, checkpoint DB lifecycle, side-effect node skeleton | executed | agent graph, storage, execution |
| l2 | `l2_anthropic.md` (+ `l2_anthropic/`, 28 tests) | anthropic SDK 2.x structured outputs, schema transform, stop reasons, errors, retries, timeouts, `StructuredLLM` wrapper, `claude-opus-5-6` facts | executed against a mock transport; model facts from the bundled reference; no live call | LLM, agent graph |
| l3 | `l3_apscheduler.md` (+ `l3_apscheduler/`, p01–p12, 18 tests) | AsyncIOScheduler 3.11.4: cron with Asia/Seoul, misfire/coalesce, events, runtime control, shutdown drain, blocked loop, testing with a fake clock, reference schedule | executed | scheduler, deployment |
| l4 | `l4_http_ws.md` (+ `l4_http_ws/`, p01–p12) | httpx 0.29: timeouts, limits, transport retries, proxies/TLS, delivery classification for orders; websockets 17.4: reconnect iterator, heartbeat, TLS, client skeleton and mock server | executed; Kiwoom message shapes copied from k5, unverified | Kiwoom client, websocket, execution |
| l5 | `l5_fastapi.md` (+ `l5_fastapi/`, p01–p15) | FastAPI 0.168 lifespan, routers, single-admin auth (scrypt + signed cookie + CSRF), built-in SSE, SPA serving, embedded uvicorn, JSON/Decimal, testing, pydantic-settings | executed | API, frontend, deployment |
| l6 | `l6_sqlite.md` (+ `l6_sqlite/`, p01–p12) | aiosqlite recipe (WAL, `BEGIN IMMEDIATE`), two-process stress, datetime/money storage, STRICT/JSON, indexes, backup, migrations, repository pattern, saver interaction | executed (SQLite 3.55.0) | storage, execution, deployment |
| l7 | `l7_frontend.md` (+ `l7_frontend/`, 28 tests, screenshots) | Vite 8, TypeScript 7, React 19, react-router 7, openapi-typescript/openapi-fetch, TanStack Query, EventSource hook, Tailwind 4 dark theme, lightweight-charts 5, recharts 3, vitest 5 | executed incl. headless Chromium | frontend, API (contract) |
| l8 | `l8_docker.md` (+ `l8_docker/`) | Multi-stage Dockerfile (uv + Node), compose file, volumes and ownership, SQLite across two containers, healthchecks, SIGTERM matrix, sandbox build commands | executed with a toy app; real VM and real `node:22-slim` untested | deployment, storage, scheduler |
| l9 | `l9_telegram.md` (+ `l9_telegram/`, 41 tests) | Bot API over httpx: sendMessage, 429 handling, long polling, inline keyboards, approval flow, allow-list, token leak in logs, prototype client | client behaviour executed against a mock; Bot API facts are recall | notifier, API (approvals) |

### 1.1 Reading list per module owner

| Role | Read first | Then |
|---|---|---|
| Kiwoom client | l4 Part 1 (§1.3–§1.11, Appendix C, D) | m2 §3.3, §4 (hosts, mock/real separation); m1 §6, §8 (limit prices, status flags); G1, G5 and section 6 here |
| websocket | l4 Part 2 (§2.4–§2.9, Appendix A, B) | m1 §2.2, §7 (random end, VI); l5 §4 (fan-out to SSE); G2 here |
| execution | m1 §2–§6, §9–§11; l4 §1.10 | l1 §3, §10 (at-least-once, side-effect node); l6 §3, §11; m2 §5, §6; s1 §2, §7 |
| risk | s1 §2, §7; m2 §2, §3, §5 | m1 §6–§8; l3 §9 (loop-lag monitor) |
| agent graph | l1 (all), s1 §5, §10 | l2 §9; l6 §13 |
| LLM | l2 (all), s1 §3, §4, §8 | section 4 here, items C3–C7 |
| storage | l6 (all), l1 §6–§7 | m2 §6; l8 §5 |
| scheduler | l3 (all), m1 §2, §11–§13 | s1 §5; l8 §6 (SIGTERM matrix) |
| notifier | l9 (all) | s1 §10; l4 §1.6 (log redaction) |
| API | l5 (all) | l3 §7 (`job_rows`); l9 §5.5; l7 §4 (`operation_id`, generated types) |
| frontend | l7 (all), l5 §3–§5 | section 4 here, items C12–C15 |
| deployment | l8 (all), l5 §6, l3 §8 | l6 §9, §12; l7 §14; section 4 here, items C1, C2, C17, C18, G3 |

## 2. Version pins

### 2.1 Python (shared venv `/home/user/Jeju-AI-agent/.venv`) — every row re-checked by the librarian (`lib01_versions.py`, 0 mismatches)

| Package | Installed | Pin in `pyproject.toml` | Source note | Remark |
|---|---|---|---|---|
| CPython | 3.13.18 | `requires-python >=3.13` | all | same in `python:3.13-slim` |
| SQLite library (venv) | 3.55.0 | — | l6 | **image has 3.46.1**, see C17 |
| langgraph | 1.3.5 | `>=1.3.5,<1.4` | l1 | default `recursion_limit` 10007 |
| langgraph-checkpoint | 4.4.1 | transitive | l1 | |
| langgraph-checkpoint-sqlite | 3.2.0 | `>=3.2,<4` | l1, l6 | |
| langgraph-prebuilt | 1.2.0 | transitive | l1 | not used |
| langchain-core | 1.9.6 | transitive | l1 | no LangChain chat model is used (l1 §8) |
| ormsgpack | 1.13.1 | transitive | l1 | checkpoint serializer |
| aiosqlite | 0.22.1 | `>=0.22.1,<0.23` | l1, l6 | |
| pydantic / pydantic-core | 2.14.4 / 2.50.5 | `>=2.14,<3` | l1, l2, l5, l6 | |
| pydantic-settings | 2.16.4 | `>=2.16,<3` | l5 | |
| python-dotenv | 1.2.4 | transitive | l5 | |
| anthropic | 2.24.0 | `>=2.24,<3` | l2 | default header `anthropic-version: 2026-10-21`, `max_retries` 2, timeout 600 s |
| httpx2 / httpcore2 | 2.18.1 / 2.18.1 | transitive | l2, l5 | used by anthropic and by Starlette `TestClient`; unrelated to `httpx` |
| httpx | 0.29.0 | `>=0.29,<0.30` | l4, l9 | Kiwoom and Telegram clients |
| httpcore / h11 | 1.0.9 / 0.16.0 | transitive | l4 | HTTP/1.1 only (`h2` absent) |
| anyio | 4.16.0 | transitive | l4, l5 | |
| certifi | 2026.11.20 | transitive | l4 | imported directly by l4's TLS context; declare it if you import it |
| websockets | 17.4 | `>=17.4,<18` | l4 | |
| APScheduler | 3.11.4 | `>=3.11.4,<4` | l3 | uploaded 2026-12-21 (one day old); 4.x is alpha only |
| tzlocal / tzdata | 5.4.5 / 2026.6 | tzdata `>=2026.1` | l3 | |
| fastapi | 0.168.4 | `>=0.168.4,<0.169` | l5 | has `fastapi.sse` and `FastAPI.frontend()` |
| starlette | 1.11.2 | transitive | l5 | |
| uvicorn | 0.58.0 | `uvicorn[standard] >=0.58,<0.59` | l5, l3 | |
| uvloop / httptools / watchfiles | 0.24.0 / 0.9.0 / 1.3.0 | via `uvicorn[standard]` | l3, l4, l5 | |
| opentelemetry-api | 1.46.2 | transitive | l5 | not used |
| pytest / pytest-asyncio / pytest-timeout | 9.2.0 / 1.5.0 / 2.4.0 | dev extra | l2–l5 | |
| ruff / mypy | 0.17.8 / 2.5.0 | dev extra | — | installed, no note covers them |
| requests / tenacity | 2.34.2 / 9.2.1 | transitive | — | present only as dependencies; do not use in async code |

Not installed (do not import): h2, socksio, brotli, itsdangerous, python-multipart, jinja2, orjson, sse-starlette,
asgi-lifespan, pyjwt, bcrypt, argon2-cffi, aiofiles, langchain, langchain-anthropic, sqlalchemy, respx,
pytest-httpx, grandalf, pyppeteer, python-telegram-bot, aiogram, aiohttp, aiolimiter, pandas, numpy,
exchange-calendars, holidays. `uv.lock` does not exist in the repo yet; l8's Dockerfile needs it.

### 2.2 Tools and images (re-checked by the librarian)

| Tool | Version | Source note | Remark |
|---|---|---|---|
| uv | 0.11.32 | l8 | `uv sync --locked` in the image build |
| Node.js / npm | 22.24.0 / 10.9.9 | l7, l8 | floor is Node 22.22.2 (jsdom 31.3) |
| Docker Engine | 29.10.1 | l8 | cgroup v1 host |
| Docker Compose | 5.8.1 | l8 | |
| buildx | 0.39.1 | l8 | bundled frontend is enough; no `# syntax=` line |
| `python:3.13-slim` | Debian 13, Python 3.13.18, **SQLite 3.46.1**, image created 2026-12-19 | l8 | tzdata and ca-certificates included; no curl |
| `node:22-slim` | **never pulled** (Docker Hub 429) | l8 | frontend stage ran on a stand-in built from host Node |
| Playwright | 1.63.0, global at `/opt/node-tools` | l7 | do not add to `package.json`, do not run `playwright install` |

### 2.3 Frontend packages (`R/l7_frontend/probe/node_modules`, 22 of 22 match l7 §1)

| Package | Version | Range in l7 `package.json` | Remark |
|---|---|---|---|
| vite | 8.4.5 | `^8.4.5` | Rolldown 1.5.1, lightningcss 1.33.0 |
| typescript | 7.1.2 | `~7.1.2` | native compiler, no JS compiler API |
| react / react-dom | 19.3.1 / 19.3.1 | `^19.3.1` | |
| react-router | 7.18.8 | `^7.18.8` | npm `latest` is 8.5.5; same source also passes on 8 |
| @tanstack/react-query | 5.108.9 | `^5.108.9` | |
| openapi-fetch | 0.17.0 | `^0.17.0` | |
| openapi-typescript + typescript | 7.13.0 + 5.9.3 | exact, in `tools/openapi-gen/` only | cannot coexist with TypeScript 7 |
| lightweight-charts | 5.4.0 | `^5.4.0` | v4 calls are gone |
| recharts | 3.11.3 | `^3.11.3` | |
| tailwindcss / @tailwindcss/vite | 4.3.5 / 4.3.5 | `^4.3.5` | no config file |
| @vitejs/plugin-react | 6.3.1 | `^6.3.1` | peers vite 8 |
| vitest | 5.1.2 | `^5.1.2` | |
| jsdom | 31.3.0 | `^31.3.0` | |
| @testing-library/react / dom / jest-dom / user-event | 16.3.3 / 10.4.2 / 8.0.0 / 14.6.15 | caret | |
| oxlint | 1.99.0 | `^1.98.0` | replaces ESLint in the template |
| @types/react / @types/react-dom / @types/node | 19.3.4 / 19.3.0 / 26.6.12 | caret | |

## 3. Top pitfalls per library (DO / DO NOT)

### LangGraph 1.3.5 — l1 §11 is the full list

| | Rule | Pointer |
|---|---|---|
| DO | Treat every node as at-least-once: client order key + `orders` row committed before the broker call + reconcile on re-entry | l1 §0, §3.2, §10 |
| DO | Resume with the same `thread_id` and `ainvoke(None)`; pass `durability="sync"` (default is `"async"`) | l1 §3, §5.4 |
| DO | Set `recursion_limit` on every run; the default is **10007**, not 25 (librarian: confirmed) | l1 §5.3 |
| DO | Use a TypedDict state holding JSON-plain values; convert Pydantic objects at the edge | l1 §2, §6 |
| DO | Give the saver its own aiosqlite connection and its own file; close it, or the process hangs at exit | l1 §7.4, §7.5; l6 §13 |
| DO NOT | `Command(resume=None)` (crashes with `UnboundLocalError`) or `Command(resume={})` (re-interrupts). Resume with a non-empty dict (librarian: confirmed) | l1 §4 |
| DO NOT | Put side effects before `interrupt()` in the same node: the node re-runs from its first line on resume | l1 §4 |
| DO NOT | Attach a default `RetryPolicy` to an order, LLM or DB node. Librarian run: the default predicate retries `httpx.ReadTimeout` (ambiguous for orders), anthropic 400/401/429, `sqlite3.IntegrityError`; it does not retry builtin `TimeoutError` or `pydantic.ValidationError`. Write an explicit `retry_on` | l1 §5.1; section 7 |
| DO NOT | Rely on node `timeout=` for sync nodes, or catch it as `TimeoutError` (it is `NodeTimeoutError`) | l1 §5.2 |
| DO NOT | Expect pruning helpers: only `adelete_thread` works; the file grows with steps × state and needs `VACUUM` | l1 §7.2, §7.3 |
| DO NOT | Run two resumes of one thread at once; LangGraph does not lock threads | l1 §3.5 |

### anthropic SDK 2.24.0 and `claude-opus-5-6` — l2 §11

| | Rule | Pointer |
|---|---|---|
| DO | Call `messages.create(output_config={"format": {"type": "json_schema", "schema": anthropic.transform_schema(Model)}})`, check `stop_reason == "end_turn"` first, parse the **last** text block | l2 §1, §5, §9 |
| DO | Make every schema key required and express "missing" as a nullable type without a default; keep the schema byte-stable | l2 §6, §7; s1 §4.1 |
| DO | Validate ranges yourself: `Field(gt/le/ge)` bounds are sent only as description text (librarian: confirmed) | l2 §6 |
| DO | Wrap each call in `asyncio.timeout()`: the SDK retries 408/409/429/5xx twice and obeys any `retry-after` | l2 §8 |
| DO | Keep a switch for `fallbacks="default"` (needs beta `server-side-fallback-2026-07-01` on `client.beta.messages`); an account without the beta gets 400 on every request | l2 §3C, §13 |
| DO | Pass `api_key` and `base_url` explicitly in tests; the sandbox sets `ANTHROPIC_BASE_URL` | l2 §3A |
| DO NOT | Use `messages.parse()` as the production path: cut-off JSON raises `pydantic.ValidationError` before `stop_reason`, `usage` and request id can be read | l2 §5 |
| DO NOT | Send `temperature`, `top_p`, `top_k`, prefill, forced `tool_choice` or a thinking budget (400 on this model) | l2 §10; s1 §4.1 |
| DO NOT | Use `dict[...]` fields (returned as `{}`) or per-cycle enums of tickers | l2 §6; s1 §4.2 |
| DO NOT | Hand the SDK objects from `httpx`; it is built on `httpx2`. `except httpx.HTTPError` catches nothing from it | l2 §2, §8; l4 DO/DO NOT |
| DO NOT | Go above `max_tokens` 21,333 without streaming or an explicit timeout | l2 §8 |

### APScheduler 3.11.4 — l3 §13

| | Rule | Pointer |
|---|---|---|
| DO | Pass `timezone=KST` to the scheduler **and** to every trigger instance; an instance without it uses the host zone (librarian: 09:00 UTC instead of 09:00 KST) | l3 §0, §3 |
| DO | Set `job_defaults` explicitly; the default `misfire_grace_time` is 1 s and silently drops late runs | l3 §6 |
| DO | Use `day_of_week="mon-fri"`; `from_crontab("... 1-5")` means Tue–Sat (librarian: confirmed) | l3 §3 |
| DO | Guard every job with the market calendar; cron fires on holidays (librarian: 79 intraday fires on 2026-12-25, 12-31, 2027-01-01) | l3 §3; m1 §13 |
| DO | Drain with `pause()` → await in-flight tasks → `shutdown(wait=False)` → `await asyncio.sleep(0)` | l3 §8 |
| DO | Re-register jobs at boot and decide catch-up explicitly; the memory job store replays nothing | l3 §0, §12 |
| DO NOT | Write `hour="9-15", minute="*/5"` for the session: it runs to 15:55 | l3 §3 |
| DO NOT | Expect `shutdown(wait=True)` to wait: it cancels coroutine jobs | l3 §8 |
| DO NOT | Register `lambda: coro()` or an `async def` listener: neither ever runs | l3 §4, §5 |
| DO NOT | Block the loop: a stall longer than the grace time loses the run; use the loop-lag monitor | l3 §9 |

### httpx 0.29.0 — l4 DO / DO NOT (line 703)

| | Rule | Pointer |
|---|---|---|
| DO | Classify failures as NOT_SENT / AMBIGUOUS / RESPONDED; re-send an order only on NOT_SENT, otherwise reconcile first | l4 §1.10, Appendix C |
| DO | Set all four timeouts and add `asyncio.timeout()` for a total deadline (`read` is per chunk) | l4 §1.3 |
| DO | Put `verify`, `limits`, `retries` on `AsyncHTTPTransport` when passing `transport=`; client-level values are then ignored | l4 §1.4, §1.5 |
| DO | Use two clients (query with keep-alive, order without) created inside the running loop | l4 §1.11, §1.12 |
| DO | Set the `httpx` logger to WARNING; INFO lines contain full URLs | l4 §1.6; l9 §8 |
| DO NOT | Catch `TimeoutError` or `OSError` for httpx failures; catch `httpx.TransportError` subclasses | l4 §1.10 |
| DO NOT | Blind-retry `ReadTimeout`, `ReadError`, `RemoteProtocolError`, `WriteTimeout`, a cancelled call or a 5xx on an order | l4 §1.10 |
| DO NOT | Use `ASGITransport` to test timeouts, lifespan or streaming | l4 §1.8; l5 §8.2 |

### websockets 17.4 — l4 Part 2

| | Rule | Pointer |
|---|---|---|
| DO | Import from `websockets.asyncio.client`; pass `proxy=None` and an explicit `ssl=` context | l4 §2.1, §2.7 |
| DO | Add your own backoff after short sessions: the reconnect iterator has none once a connect succeeded (511 cycles in 0.5 s) | l4 §2.6 |
| DO | Re-LOGIN and re-REG from local state on every connection; one reader task; echo the JSON PING unchanged | l4 §2.9, Appendix A |
| DO | Run a "time since last frame" watchdog; keep `ping_interval=None` until the real server is known to answer Ping frames | l4 §2.4 |
| DO | Make TLS certificate errors and repeated LOGIN rejections fatal; wrap the iterator in `contextlib.aclosing` | l4 §2.6, §2.7 |
| DO NOT | Treat `ConnectionClosedOK` as finished, call `recv()` from two tasks, or block the reader with DB/LLM work | l4 §2.3, DO/DO NOT |
| DO NOT | Trust the mock's error codes 9001–9003, PING rule or kick sequence: they are inventions of the mock | l4 Appendix B |

### FastAPI 0.168.4 / Starlette 1.11.2 / uvicorn 0.58.0 — l5 §11

| | Rule | Pointer |
|---|---|---|
| DO | Use the built-in `fastapi.sse.EventSourceResponse`; close the bus before asking uvicorn to exit and set `timeout_graceful_shutdown` | l5 §4, §6 |
| DO | Run uvicorn through `EmbeddedServer` (no-op `capture_signals`), `lifespan="on"`, `log_config=None`, `proxy_headers=False`; convert `SystemExit(3)` | l5 §6 |
| DO | Install the safe 422 handler: the default body echoes the input, including a password | l5 §3 |
| DO | Protect writes with cookie + `X-CSRF-Token` + Origin check and configure the public origin explicitly | l5 §3 |
| DO | Declare return types so `Decimal` serialises as a string; give every route an `operation_id` | l5 §7; l7 §4 |
| DO NOT | Raise `HTTPException` inside an SSE generator, or return `JSONResponse` with a `Decimal` (500) | l5 §4, §7 |
| DO NOT | Combine `from __future__ import annotations` with a locally defined dependency alias (silent 422) | l5 §2 (p03b) |
| DO NOT | Call `hashlib.scrypt` without `maxmem=`, or compare secrets without `hmac.compare_digest` on bytes | l5 §3 |
| DO NOT | Expect `ASGITransport` to run the lifespan; `TestClient` is an `httpx2.Client` and Secure cookies need `base_url="https://testserver"` | l5 §8 |

### pydantic-settings 2.16.4 — l5 §9

| | Rule | Pointer |
|---|---|---|
| DO | `extra="ignore"`, `hide_input_in_errors=True`, `env_ignore_empty=True`, `Annotated[list[str], NoDecode]` for comma lists | l5 §9 |
| DO | **Single-quote** any value containing `$` in `.env` (the scrypt hash). Librarian run: Compose `env_file` truncates the unquoted and the double-quoted form to `scrypt$32768$8$1`; `$$` breaks pydantic-settings; single quotes are literal in both | section 7 (lib08); l5 §9, §13; l8 §4 |

### aiosqlite 0.22.1 / SQLite — l6 §14

| | Rule | Pointer |
|---|---|---|
| DO | WAL once in the migration step; on every connection `busy_timeout=5000` → `synchronous=NORMAL` → `foreign_keys=ON` | l6 §0, §2 |
| DO | `isolation_level=None` and `BEGIN IMMEDIATE` for every write; one write connection + `asyncio.Lock`, one read connection | l6 §3 |
| DO | Roll back under `asyncio.shield` in `except BaseException`; retry the whole transaction only on `SQLITE_BUSY` | l6 §3.3, §3.4 |
| DO | Store time as 27-character UTC text, KRW as INTEGER, rates as TEXT decimals; `STRICT` tables with CHECKs | l6 §6, §7 |
| DO | `UNIQUE` idempotency keys (`client_oid`, `exec_id`) and `ON CONFLICT DO NOTHING` + `rowcount` | l6 §11 |
| DO | Back up with `Connection.backup()` (default pages) or `VACUUM INTO` on a dedicated connection | l6 §9 |
| DO NOT | `await` Kiwoom, Anthropic or Telegram inside a transaction | l6 §0 |
| DO NOT | Share the ledger's write connection with the LangGraph saver: `saver.setup()` committed the open transaction (librarian: re-run, confirmed) | l6 §13 |
| DO NOT | Copy the DB with `cp`, close a backup target early (segfault), or rely on `journal_size_limit` | l6 §9, §12 |
| DO NOT | Let several processes open a fresh file at once: run one migrate step first | l6 §5 |
| DO NOT | Use SQL features newer than 3.46 without testing in the image (section 4, C17) | l8 header; section 7 (lib06) |

### Telegram Bot API over httpx — l9 §9.3

| | Rule | Pointer |
|---|---|---|
| DO | HTML parse mode with `escape_html`; JSON POST; split at 4096 | l9 §2 |
| DO | Long-poll with read timeout = `timeout + 10`; persist the offset before dispatch; `skip_backlog()` and `max_command_age` at start | l9 §4, §9.3 |
| DO | Gate approvals with one SQL `UPDATE ... WHERE status='pending' AND expires_at > now` and `rowcount == 1` | l9 §5.5 |
| DO | Answer the callback first, then work, then edit; treat `callback_data` (≤64 bytes) as untrusted; check chat id and user id | l9 §5, §6 |
| DO | Send through a bounded queue; on 429 sleep `retry_after + 0.5` | l9 §3, §9 |
| DO NOT | Call `raise_for_status()` or leave httpx at INFO: both print the bot token (it is in the URL) | l9 §8 |
| DO NOT | Run two pollers on one token (use a second bot for mock/paper) | l9 §4 |
| DO NOT | Hard-code Bot API facts: all of them are recall in this note | l9 §0, §10 |

### Frontend toolchain — l7 §12

| | Rule | Pointer |
|---|---|---|
| DO | Keep `typescript ~7.1.2` and generate API types with the isolated TypeScript 5 tool (`tools/openapi-gen/`); commit `schema.d.ts` and both lockfiles | l7 §0, §4 |
| DO | One `openapi-fetch` client with late-bound `fetch` and an absolute `baseUrl`; convert `{ error }` to a thrown `ApiError` | l7 §4 |
| DO | Subscribe to named SSE events with `addEventListener`; hand-write SSE payload types (the generator emits `unknown`) | l7 §4, §5 |
| DO | `chart.addSeries(CandlestickSeries, ...)`, volume in pane 1, `createSeriesMarkers`; sort and de-duplicate bars; shift times to KST yourself | l7 §8 |
| DO | recharts `responsive` prop; colours once in `@theme`, read by canvas code through `cssVar()`; up = red, down = blue, always with a sign | l7 §6, §9 |
| DO NOT | Use `enum`, constructor parameter properties or value imports of types (`erasableSyntaxOnly`, `verbatimModuleSyntax`) | l7 §3 |
| DO NOT | Add `openapi-typescript` to the app's devDependencies (ERESOLVE against TypeScript 7) | l7 §0, §4 |
| DO NOT | Use `Authorization` headers with native `EventSource`, or wait for `networkidle` in Playwright while SSE is open | l7 §5, §11 |
| DO NOT | Trust the production chart build to report unsorted data: only the dev build asserts | l7 §8 |

### Docker / Compose / uv — l8 §8

| | Rule | Pointer |
|---|---|---|
| DO | `init: true`, exec-form command, `loop.add_signal_handler(SIGTERM, ...)` in every asyncio entrypoint | l8 §6, §7 |
| DO | Size `stop_grace_period` to the worst-case shutdown path; SIGKILL arrives at the deadline | l8 §7 item 5 |
| DO | Fixed uid 10001, `/data` chowned in the image, named volume; first root-owned use makes it unwritable | l8 §5 |
| DO | Mount the data volume read-write even for a reader and open with `file:...?mode=ro` | l8 §5 |
| DO | Publish the dashboard as `127.0.0.1:PORT:8000`; a bare port binds 0.0.0.0 | l8 §6, §7 item 12 |
| DO | Python healthchecks; an in-process watchdog that exits non-zero, because Docker never restarts an unhealthy container | l8 §7 item 6; l3 §9 |
| DO | `uv sync --locked`, `npm ci`; base images as build args; CA bundle only as the optional BuildKit secret | l8 §2, §3 |
| DO NOT | Wrap the entrypoint in `sh -c "a; b"`: Python never sees SIGTERM | l8 §7 item 3 |
| DO NOT | Mount the SQLite volume `:ro`, use `immutable=1`, or put the DB on a shared or network filesystem | l8 §5 |
| DO NOT | Treat exit code 143 from `uvicorn.run` as a crash, or audit from container logs (rotation drops lines) | l8 §7 items 2, 11 |
| DO NOT | Add `apt-get` steps or `# syntax=docker/dockerfile:1` in this sandbox; do not prune or restart the shared daemon | l8 §1, §8 |

## 4. Contradictions and gaps the architect must resolve

Order is by how much design depends on the answer. The "Decide" column names the question and, where the evidence
points one way, says which; the decision itself is the architect's.

### 4.1 Contradictions and overlaps

| Id | Topic | Positions | Evidence / librarian check | Decide |
|---|---|---|---|---|
| C1 | **Process topology** | l5 §1, §6: one asyncio host program owns engine, DB, scheduler and runs uvicorn embedded. l3 §8: scheduler inside the FastAPI lifespan. l8 §4, §5: two containers, `agent` (only writer) and `web` (read-only `mode=ro`), sharing a volume. l6 §0, §4: several writer processes are safe with the recipe. l9 §5.5 and l7's kill-switch and cancel mutations need a write path | l5 p12 exercised auth + CSRF + SSE + SPA + embedded uvicorn + shutdown in **one** process (librarian re-run: passes). l8 exercised two containers only with a toy writer/reader: no SSE bus, no command channel, no scheduler control | One process, or two with a defined command channel and SSE source. Everything in C2, C10, C15 follows from this |
| C2 | **Shutdown order and time budget** | l3 §8 drain; l1 §3.4 `RunControl.request_drain()`; l5 §6 close the SSE bus first, `timeout_graceful_shutdown`; l6 §1 close connections or the process hangs; l8 `stop_grace_period` 30 s then SIGKILL; l2 wrapper deadline 120 s; l4 §1.10 a cancelled order POST is ambiguous | `uvicorn.run` in a container exits 143 after a clean shutdown (l8 §7 item 2); `EmbeddedServer` exits 0 (l5 §6); the stock `Server` re-raises the signal when `serve()` returns, so without a host handler the process dies with −15 and code placed after `serve()` never runs (l3 §8, l5 §6) | One sequence: stop submissions → finish or cancel in-flight work by type (cancel LLM, never cancel an order POST) → bus → uvicorn → sockets → DB; and a grace period that covers it |
| C3 | **Structured-output call path** | s1 §4.1, §11: `client.messages.parse(output_format=Model)`. l2 §1, §5: do not use `parse()`; use `create()` + `transform_schema()` | Bundled reference agrees with both halves: `parse()` is the documented helper, and it "raises `pydantic.ValidationError` on cut-off JSON"; "check `stop_reason` before parsing, read the last text block". l2's path has 28 passing tests (re-run) | Take l2's mechanics; keep s1's rule "anything unusable → HOLD" |
| C4 | **Decision schema** | s1 §4.3 models use defaults (`new_stop_loss_pct`, `no_trade_reason_ko`) and `Field` bounds. l2 §6, §7: every key required, no defaults. l2 §7's example lets the model output symbol, quantity and price; s1 §4.2 forbids that (slots, buckets, distances) | Librarian `lib04`: s1's `CycleDecision` fails `lint_schema` on exactly those two keys; removing the defaults makes it clean; bounds reach the API only as description text | Schema content from s1, mechanics from l2; drop the two defaults |
| C5 | **LLM budget numbers** | s1 §4.1, §8: `max_tokens` about 8000, timeout about 60 s, `max_retries=1`, decision TTL 60–120 s. l2 §9: `max_tokens=16_000`, `deadline_s=120`, SDK default `max_retries=2` | Bundled reference: non-streaming default about 16000; "timeouts are retried, wall clock can reach timeout × (retries + 1)". A 120 s deadline can exceed a 60 s decision TTL | One table: `max_tokens`, deadline, SDK retries, schema retries, decision TTL, with deadline < TTL |
| C6 | **Prompt cache settings** | s1 §8: minimum prefix "512–4096", read price "$0.20 or about 0.1x", TTL 1h. l2 §10: 512 tokens, 0.05x, write 1.25x / 2x; wrapper default `cache_ttl="5m"` | Bundled reference: 512 tokens and 0.05x ($0.20/MTok) for Opus 5.6 (with "check the docs" caveat); 5-minute TTL only when requests start under 5 minutes apart, 1-hour for 5–60 minute gaps | Use 512 / 0.05x; set `cache_ttl="1h"` for the gated 5–15 minute loop |
| C7 | **Server-side fallbacks** | l2 wrapper default `fallbacks="default"`. s1 §8: a refusal can simply map to HOLD | Bundled reference recommends fallbacks by default on this model; l2 §13: untested on the real account, and a missing beta turns every call into a 400 | Config switch plus a start-up self-test; confirm 30-day retention on the account (l2 §10) |
| C8 | **Cost hurdle vs mock fees** | s1 §7.2 builds limits on 0.3–0.5% per round trip. m2 §1, §2.5: mock about 0.90% (stocks) / 0.70% (ETF), real about 0.23%; the hackathon is mock-only | Librarian `lib05`: with s1's rule "expected move ≥ 3 × cost" the minimum expected move becomes about 2.7% in mock (3.1% with a one-tick spread) instead of 0.9–1.5%; 6 round trips a day at 10% of equity cost about 0.55% of equity per day | Cost model per `env` from the m2 §6.3 schedule tables; re-derive entry caps for mock; run the m2 §3.4 calibration probe first |
| C9 | **Schedule vs market rules** | l3 §12 times (08:30, every 5 min 09:00–15:30, 15:40) are placeholders. m1 §2: open can print until 09:00:30, continuous ends 15:20, closing auction 15:20–15:30. s1 §2, §11: no entries in the opening minutes or before the closing auction, forced flatten before the closing auction. m1 §11, §12: 2027-01-04 opens 10:00; 수능 day shifts by one hour | Librarian `lib03`: l3's reference trigger fires at 09:00, 15:20, 15:25, 15:30 (outside continuous trading), 79 times on each closed day, and 12 times before the delayed open on 2027-01-04 | Session-aware schedule driven by the calendar table, not by cron alone |
| C10 | **Approval flow** | s1 §10: LangGraph `interrupt` with TTL and modes. l9 §5.5: `approvals` table with an atomic UPDATE. l1 §4, §3.5: resume needs a non-empty dict, the node re-runs, threads are not locked. s1 §10 also wants dashboard actions on the same backend path as Telegram (the mutations are in l7 §4) | Callbacks carry no timestamp (l9 §5.2), so expiry must come from `expires_at` | One gate (the DB row) used by Telegram and dashboard, then one resumer calls `Command(resume={...})`; an expiry job |
| C11 | **Stacked retries** | LangGraph `RetryPolicy` (l1 §5.1), SDK retries (l2 §8), transport connect retries (l4 §1.5), our Kiwoom retry layer (l4 §1.10), APScheduler coalesce/misfire (l3 §6), Telegram 429 sleep (l9 §3), SQLite busy retry (l6 §3.4) | Librarian `lib02`: default LangGraph predicate retries ambiguous order errors and non-retryable API errors | One owner per call type; no layer above it retries |
| C12 | **Dashboard auth contract** | l5 §3: session cookie + `X-CSRF-Token` + Origin check. l7 §4: client sends `Authorization: Bearer` and no CSRF header; l7 §5: EventSource cannot send headers. Example routes already differ (`/api/kill-switch` in l5 §3, `/api/control/kill-switch` in l7 §4) | Librarian `lib07` (header simulation): with l7's Vite proxy setting `changeOrigin: true` the login POST gets **403 cross-origin request rejected**; `changeOrigin: false` or adding `http://localhost:5173` to `allowed_origins` gives 200 | Cookie + CSRF everywhere; replace the Bearer middleware with a CSRF middleware; fix the dev proxy |
| C13 | **Serving the SPA** | l5 §5: `app.frontend("/", directory=dist)`. l7 §11: `StaticFiles` mount + catch-all route in a fake backend | Only l5's variant ran together with auth and SSE; cache headers untested in both | Pick one; test unknown `/api/*` → 404 JSON and `index.html` not cached |
| C14 | **Number and time contract** | l6 §6: KRW INTEGER, rates TEXT, UTC text timestamps. l5 §7: `Decimal` → JSON string. l7 §4, §8: generated types and charts expect numbers and unix seconds. l1 §6: tuples become lists, `ZoneInfo` becomes a fixed offset in checkpoints | — | KRW and quantities as integers end to end; where strings are used say so in the schema; one timestamp form per use |
| C15 | **SSE contract** | l5 §4: ids `<boot>-<seq>`, replay, a `reset` event, 15 s ping; example events `halt`, `fill`. l7 §5: hook for `tick`, `order`; `Last-Event-ID` replay and `reset` handling untested | — | Event catalogue with payload models; client refetches on `reset` |
| C16 | **File names and saver settings** | l1 §7.5 `checkpoints.sqlite`; l6 §13 `checkpoints.db`; l8 §3 `DB_PATH=/data/app.db`; l8's `.dockerignore` covers `*.db`, `*.db-wal`, `*.db-shm` but not `*.sqlite`. The saver connection runs `synchronous=FULL` unless set (l1 §7.4); the ledger recipe uses NORMAL (l6 §2) | — | One naming scheme, ignore files that match it, and one explicit `synchronous` choice per file |
| C17 | **SQLite version skew** | l6 verified on 3.55.0 (venv). l8: image has 3.46.1 | Librarian `lib06`: STRICT, generated column, `RETURNING`, `->>`, `unixepoch(...,'subsec')`, JSONB, `VACUUM INTO`, `backup()`, `autocommit=True` all pass on 3.46.1 inside `python:3.13-slim` (18 of 18) | Run the storage tests inside the image in CI |
| C18 | **`.env` and `$`** | l5 §9: the scrypt hash can sit unquoted in `.env` (true for pydantic-settings). l8 §4: the same file is injected by Compose `env_file` | Librarian `lib08`: Compose 5.8.1 truncates it unless single-quoted | Single quotes; document it in `.env.example`; note l8 §7 item 10 (every variable reaches every service) |
| C19 | **Mock scope vs extended hours** | m1 documents KRX after-market and NXT. m2 §4: mock is KRX only, regular session only (assumed) | — | Capability flags per `env`; extended-hours code cannot be validated in mock |
| C20 | **2027 tax rate** | m2 §1, §2.2: not established; keep the 2026 row open-ended and warn at start-up | Librarian `lib05`: the m2 §2.4 reference code has no such check; a 2027-01-04 sell is taxed at the 2026 rate silently | Build the `verified_on` check; a person confirms before 2027-01-04 |
| C21 | **Checkpoint retention vs evaluation records** | l1 §7.2, §7.3: the checkpoint file grows with steps × state and only `adelete_thread` exists. s1 §6, §9: keep every prompt and response for evaluation | — | Large payloads go to the ledger keyed by `snapshot_id`; one thread per cycle; delete old threads and `VACUUM` after the close; back up both files (l6 §9) |

### 4.2 Gaps: each note assumes another one covered it

| Id | Topic | What the notes say | State | Decide |
|---|---|---|---|---|
| G1 | **Rate limits** | m2 §4.1, §4.3 (from k6): mock 1 call per second per TR; real 5 per second baseline with lower per-TR limits. l4 open question 4: how throttling is signalled is unknown | Needs the official spec | Limiter configured per `env` and per TR, values in config |
| G2 | **WebSocket protocol constants** | l4 Appendix A hard-codes LOGIN / REG / PING / REAL shapes taken from k5; the server behaviour in l4 Appendix B is invented for tests | Needs the official spec | Keep protocol constants behind one adapter module |
| G3 | **Frontend image build** | l7 §14: a glibc Node image is assumed, never built. l8 §9: `node:22-slim` never pulled; the stage built a toy Vite app, not the l7 app, whose build runs `tsc -b` with the native TypeScript binary | Untested on both sides | Build the real frontend in the image early; pin a Node tag at or above 22.22.2 |
| G4 | **OpenAPI file for type generation** | l5 §1 serves `/api/openapi.json` only when docs are enabled; l5 §7 dumps the schema offline with `app.openapi()`; l7 §4 generates types from an `openapi.json` file | Consistent, but no note owns the dump step | A script dumps the schema in CI and `gen:api:check` fails on drift |
| G5 | **Starter kit** | The user request says "starter-kit template first". No assigned note saw the kit; all assume our own client and our own graph | Needs the operator | Ask for the kit before the client and agent contracts are frozen |

## 5. Market-rule constants the code needs

Canonical machine-readable sources: m1 §1 (sessions, ticks, VI as JSON), m1 §13.3 (calendar JSON), m2 §2.4 (tax
rules), m2 §6.3 (schedule tables). Do not copy numbers from this index into code; load them from a dated,
runtime-editable table and fail closed for a year without an entry (m1 §13.3).

### 5.1 Sessions on a normal day (KST)

| Venue | Session | Orders accepted | Matching | Grade | Pointer |
|---|---|---|---|---|---|
| KRX | Pre-open close-price | 08:30–08:40 | 08:30–08:40, previous close only | B | m1 §2 |
| KRX | Opening call auction | 08:30–09:00 | one match at 09:00, random end up to 30 s; expected price shown from 08:50 | B | m1 §2, §2.2 |
| KRX | Continuous | 09:00–15:20 | continuous | B | m1 §2 |
| KRX | Closing call auction | 15:20–15:30 | one match at 15:30, random end up to 30 s | B | m1 §2 |
| KRX | Post-close close-price | from 15:30 | 15:40–16:00, today's close only | B (one source says 15:30–16:00) | m1 §2 |
| KRX | After-market (since 2026-09-14) | from 16:00 (earlier acceptance unknown) | 16:00–20:00 continuous; limit-type orders only; no ETF/ETN; ±30% | B | m1 §2.1 |
| KRX | 시간외단일가 16:00–18:00 | **abolished 2026-09-14** | — | B | m1 §2.1 |
| KRX | Pre-market | **does not exist** (postponed to end of 2027) | — | B | m1 §2 |
| NXT | Pre-market | 08:00–08:50 | continuous, no market orders | B | m1 §3 |
| NXT | Main market | 09:00:30–15:20 | continuous | B | m1 §3 |
| NXT | Close-price market | until 16:00; start is 15:00 or 15:30 depending on the source | 15:30–16:00 at the KRX close; limit orders only, price cannot be amended | B | m1 §3, §3.1 |
| NXT | After-market | from 15:30 | 15:40–20:00, no market orders | B | m1 §3 |

Rules that follow: plain limit orders only outside the main session (m1 §3.1, §4); carry-over of unfilled orders
between sessions is **unknown** on both venues, so re-query open orders at every session boundary (m1 §2.1, §3.1,
§14); NXT eligibility changes, read it daily from the broker symbol master (m1 §3.2). Mock supports KRX regular
session only (m2 §4, grade C/D).

### 5.2 Special days

| Day | Rule | Grade | Pointer |
|---|---|---|---|
| 2026-12-30 (Wed) | last trading day of 2026, normal hours assumed | B (hours: D) | m1 §11 |
| 2026-12-31 (Thu) | closed; not a settlement day | B | m1 §11 |
| 2027-01-04 (Mon) | KRX regular 10:00–15:30 (close not delayed); pre-open close-price 09:30–09:40; NXT pre-market off; NXT main 10:00:30–15:20; later sessions unchanged | B (opening-auction acceptance 09:30–10:00: D) | m1 §11 |
| 수능 day | open and close move +1 h: KRX regular 10:00–16:30; KRX after-market 17:00–20:00 (end not moved); NXT pre-market off; NXT main 10:00:30–16:20; NXT after-market 16:40–20:00. Next expected 2027-11-18, unconfirmed | B for the sessions listed; D for the shifted closing auction and close-price sessions and for the 2027 date | m1 §12 |
| Early close | never happens in Korea | B | m1 §11 |
| Ex-dividend, December record date | ex-date 2026-12-29, buy by 2026-12-28 | B | m1 §10 |

Remaining 2026 sessions (librarian: computed from the calendar): 12-22, 12-23, 12-24, 12-28, 12-29, 12-30.

### 5.3 Tick table, limits, lot, settlement

| Constant | Value | Grade | Pointer |
|---|---|---|---|
| Stock tick (KOSPI, KOSDAQ, KONEX; since 2023-01-25) | below 2,000: 1; below 5,000: 5; below 20,000: 10; below 50,000: 50; below 200,000: 100; below 500,000: 500; 500,000 and above: 1,000 | B | m1 §5.1 |
| ETF / ETN tick (since 2023-12-11) | below 2,000: 1; 2,000 and above: 5 | B | m1 §5.2 |
| ELW tick | 5 | C/D | m1 §5.3 |
| `tick_size()` / `round_to_tick()` (BUY down, SELL up) | reference code | A for the code (librarian: exhaustive check 1..1,200,000, 0 violations); B for the table | m1 §5.4 |
| Daily price limit | ±30% of the base price; first listing day 60–400% of the IPO price | B | m1 §6 |
| Limit-price rounding formula | recall only: read upper/lower limit from the quote API | D, field names X | m1 §6 |
| Dynamic VI | 3% (KOSPI200 members) / 6% (others) versus the last trade; 2-minute call auction + random end | C | m1 §7.1 |
| Static VI | 10% versus the last auction price | C | m1 §7.1 |
| Closing-auction VI thresholds | 2% / 4% | D | m1 §7.1 |
| Circuit breakers | −8% / −15% / −20%; stages 1 and 2 not after 14:50 | C | m1 §7.3 |
| Lot size | 1 share | D (standard knowledge, no source hit) | m1 §9 |
| Settlement | T+2 business days; 2026-12-31 is not a settlement day | T+2 itself D (standard knowledge; one source confirms it for the after-market); the 12-31 exclusion B; the year-end table A (librarian: 6 of 6 rows recomputed) | m1 §10, §14 item 11 |
| Status handling (투자경고, 투자위험, 관리, 정리매매, 단기과열, halt) | block BUY, allow SELL where tradable | B for the rules; flag fields X | m1 §8 |

### 5.4 Fees and taxes

| Constant | Value | Grade | Pointer |
|---|---|---|---|
| Sell tax 2026, KOSPI stock | 0.05% 거래세 + 0.15% 농특세 = 0.20% of the sell amount, keyed on execution date | B | m2 §2.1 |
| Sell tax 2026, KOSDAQ stock / K-OTC | 0.20% | B | m2 §2.1 |
| Sell tax, KONEX | 0.10% | D | m2 §2.1 |
| Sell tax, ETF / ETN / ELW | 0 | D (high prior) | m2 §2.1 |
| Sell tax 2027 | **not established**; confirm before 2027-01-04 | X | m2 §2.2 |
| Commission, real account, online/API | about 0.015% per side | D | m2 §3.1 |
| Commission, NXT | about 0.0145% | D (low) | m2 §3.1 |
| Commission, mock | about 0.35% per side | D (medium) | m2 §3.2 |
| Mock sell tax rate | charged; rate unknown | X | m2 §3.2 |
| Rounding | commission below 10 won truncated; tax below 1 won truncated; aggregation unit unknown | D | m2 §2.4 |
| Round trip, real, KOSPI stock | about 0.23% (librarian: worked examples recomputed, 6 of 6 match) | arithmetic A, inputs D | m2 §2.5 |
| Round trip, mock | about 0.90% stocks, 0.70% ETF | arithmetic A, inputs D | m2 §2.5 |
| Hosts | real `https://api.kiwoom.com`, mock `https://mockapi.kiwoom.com`; separate key, secret and token | C (third-party blog) | m2 §4.1 |
| 미수 avoidance | 100% margin account setting, cash-only pre-trade sizing, post-trade zero assertion | design D; field names X | m2 §5 |

Rule: broker-reported fee and tax overwrite local estimates; store the schedule version on every fill (m2 §1, §6).

### 5.5 Holidays (weekday closures; KRX and NXT close together)

| Year | Dates | Grade | Pointer |
|---|---|---|---|
| 2026 (17, final) | 01-01, 02-16, 02-17, 02-18, 03-02, 05-01, 05-05, 05-25, 06-03, 07-17, 08-17, 09-24, 09-25, 10-05, 10-09, 12-25, 12-31 | B | m1 §13.1 |
| 2027 (16, **projected**) | 01-01, 02-08, 02-09, 03-01, 05-03, 05-05, 05-13, 07-19, 08-16, 09-14, 09-15, 09-16, 10-04, 10-11, 12-27, 12-31 | C; 05-03 disputed | m1 §13.2 |

Librarian check (`lib05`): no listed date falls on a weekend, no duplicates; 244 trading days in 2026 and 245 in
2027, as m1 states; first 2027 session 01-04, last 12-30. The official KRX 2027 list was not confirmed (m1 §14
item 5). Temporary holidays and election days can be added with weeks of notice: keep the table editable and add
the morning "is the market really open" check from m1 §13.3.

## 6. Open questions

### 6.1 Needs the official spec (not obtainable inside this session's boundary)

1. Every Kiwoom TR id, request/response field name and enum value quoted in m1, m2, l4 and s1 (for example the
   order venue and order-type fields, limit-price fields, symbol-master status flags, fee and tax fields, deposit
   and orderable-amount fields, WebSocket item types). Sources: m1 §2.1, §6, §7.1, §8; m2 §3.3, §5.2, §6.
2. Token lifetime and refresh rules, and whether an open WebSocket survives token expiry (l4 open question 8).
3. Rate limits per environment and per TR, and how throttling is signalled: HTTP 429 or HTTP 200 with a return
   code (m2 §4.1, §4.3; l4 open question 4).
4. Whether an order can carry a client order id or idempotency key (l4 open question 5). Without it, an ambiguous
   order failure can only be resolved by querying open orders and fills.
5. WebSocket protocol: LOGIN / REG / PING / REAL shapes, protocol-level Ping support, JSON PING interval,
   duplicate-login behaviour, frame type and size (l4 open questions 1, 2, 6, 7).
6. Mock environment: supported TRs, order types, sessions, fee and tax rates, account lifetime and reset
   (m2 §4.2, §7).
7. How the REST order TR addresses the KRX after-market versus NXT versus SOR, and which legacy order types were
   retired on 2026-09-14 (m1 §14 item 2).
8. Hackathon rules: capital, universe, scoring, allowed order types (m2 §7 item 5; s1 §12 item 10).
9. Contents of the operator starter kit.

### 6.2 Needs a person or a live check

1. 2027 securities transaction tax rate, before 2027-01-04 (m2 §2.2).
2. Official KRX 2027 holiday list, especially 2027-05-03, and the 2027 수능 date (m1 §14 item 5).
3. Anthropic account: 30-day data retention, access to the `server-side-fallback-2026-07-01` beta, real latency
   and thinking-token use per effort level (l2 §13).
4. Telegram Bot API facts and limits (all recall; l9 §10), plus a second bot token for mock.
5. Production VM: registered source IP or egress proxy for Kiwoom (l4 open question 9), Docker Hub access for
   `node:22-slim`, reboot behaviour (l8 §9).
6. lightweight-charts attribution requirement when the logo is hidden (l7 §14).
7. Carry-over of unfilled orders between sessions on KRX and NXT (m1 §14 items 1, 3).

## 7. Librarian checks run today

Scripts and outputs: `docs/research/librarian/`. Interpreter:
`/home/user/Jeju-AI-agent/.venv/bin/python`.

| Script | Question | Result |
|---|---|---|
| `lib01_versions.py` | Do the 30 Python pins in l1–l6 match the venv? Are the "not installed" lists right? | 0 mismatches. `fastapi.sse`, `FastAPI.frontend`, `anthropic.transform_schema`, `websockets.asyncio.client` exist. `requests` and `tenacity` are present transitively |
| `lib02_langgraph.py` | l1: default recursion limit, `Command(resume=None / {})`; gap between l1 and l2: how does `default_retry_on` classify other libraries' errors? | 10007 confirmed. `resume=None` → `UnboundLocalError`; `{}` → re-interrupt; `False` and a non-empty dict work; the node ran twice. Retried by default: anthropic 400/401/429/500, connection and timeout errors, `httpx.ReadTimeout`, `httpx2` errors, `sqlite3.OperationalError`, `sqlite3.IntegrityError`. Not retried: `httpx.HTTPStatusError` 400/429, `pydantic.ValidationError`, builtin `TimeoutError` |
| `lib03_apscheduler.py` | l3 traps; l3 reference schedule against the m1 calendar | Trigger instance without `timezone` → 09:00 UTC; `from_crontab("30 8 * * 1-5")` → Tue–Sat; naive cron ends 15:55 (84 fires); default grace 1 s. Reference `OrTrigger`: 79 fires, 4 outside continuous trading, 79 on each holiday, 12 before the 10:00 open on 2027-01-04 |
| `lib04_schema_s1_vs_l2.py` | Does s1's schema pass l2's lint? | No: `no_trade_reason_ko` and `HoldingIntent.new_stop_loss_pct` are not required on the wire. Bounds appear only in `description`. Without the two defaults the schema is clean (2,620 bytes) |
| `lib05_market_constants.py` | Are m1's code, tables and calendar and m2's worked examples internally consistent? | Yes: 0 tick violations; 244 / 245 trading days; T+2 table 6 of 6; worked examples 6 of 6. Finding: the reference tax code applies the 2026 rate on 2027-01-04 without any warning |
| `lib06_sqlite_in_image.py` | Do l6's SQL features work on the image's SQLite 3.46.1? | 18 of 18 pass on the host (3.55.0) and inside `python:3.13-slim` (3.46.1) |
| `lib07_vite_proxy_vs_origin_check.py` | Does l7's dev proxy pass l5's Origin check? (header simulation with l5's `auth_kit.py`; no Vite process was started) | `changeOrigin: true` → login 403; `changeOrigin: false` → 200; `true` + `allowed_origins` → 200 |
| `compose_env/` (`lib08_compose_env.out`, `lib08_env_dollar.out`) | How do Compose `env_file` and pydantic-settings read a scrypt hash with `$`? | Compose: unquoted and double-quoted → truncated to `scrypt$32768$8$1`; single-quoted and `$$` → intact. pydantic-settings / python-dotenv: `$$` stays doubled. Only single quotes work in both |
| Re-runs in the notes' own folders | Do the notes' probes still pass? | l9 `test_tg.py` 41 passed; l2 `test_llm_structured.py` 28 passed; l3 `p08_testing` 18 passed; l4 `p08_ws_skeleton_run.py` "ALL SCENARIOS PASSED"; l5 `p12_integration.py` exit 0; l6 `p12_langgraph_saver_compat.py` exit 0 (saver commits a shared connection's open transaction) |
| Node check (inline) | Do l7's 22 npm pins and l8's tool versions match? | 22 of 22; Node 22.24.0, npm 10.9.9, uv 0.11.32, Docker 29.10.1, Compose 5.8.1, buildx 0.39.1, Playwright 1.63.0 |
| Bundled claude-api reference (read, not executed) | Which side of the s1/l2 differences does the reference support? | See C3, C5, C6, C7 |
| `lib09_index_selfcheck.py` | Does every "note §section" pointer in this index resolve to a heading, are the tables well formed, do the version rows match the venv? | All 396 pointers resolve and 37 version rows match, 0 problems at the last run; re-run it after editing this file |

Not re-verified by the librarian: anything behind a search summary (m1, m2, s1, l9 facts), l7's browser runs,
l8's image builds and compose matrix, l1's kill/resume matrix, l6's stress matrix. Every probe that was re-run
reproduced the note's result. The findings in section 4 come from putting two notes side by side, not from a
failed claim inside one note.

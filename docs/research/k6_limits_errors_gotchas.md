# k6 — Kiwoom REST API: operational limits, error codes, gotchas

Research date: 2026-12-22 (KST). Topic id: `k6_limits_errors_gotchas`.

## 0. How to read this file (evidence levels)

| Tag | Meaning |
|---|---|
| **V-OFF** | Stated by a Kiwoom-official page, as quoted in a WebSearch result snippet this session (page itself could not be opened: direct fetch is blocked). |
| **V-3P** | Stated by a third-party source (GitHub issue/PR/README, blog, Scribd copy of the Kiwoom doc) found via WebSearch this session. Several of these quote Kiwoom notices, but the notice text itself was not seen. |
| **RECALL** | From the model's own memory of the Kiwoom REST docs. Not confirmed this session. |
| **GUESS** | Engineering inference / recommendation. |

Important caveats:

- Nothing here was read from a fetched page. Every "V-*" item is a search-engine summary or snippet of the cited URL. Treat exact wording as "very likely", not byte-exact.
- The shared WebSearch budget ran out after about 26 queries. Topics that were queued but NOT searched are listed in section 9. Those sections are RECALL/GUESS only.
- No third-party Kiwoom package was cloned, installed or executed.

---

## 1. Rate limits

### 1.1 Official baseline (V-OFF)

Source: https://openapi.kiwoom.com/intro (and https://openapi.kiwoom.com/intro/serviceInfo)

| Scope | Limit | Note |
|---|---|---|
| Production, domestic stock, order TRs | 1 second / 5 calls, per account (per token) | "계좌별(토큰별) 주문 TR 1초 5회" |
| Production, domestic stock, query TRs | 1 second / 5 calls, per account (per token) | Page says to check each TR's own limit on the API guide detail screen ("TR 호출 한도") |
| Mock (모의투자), domestic stock | 1 second / 1 call **per TR**, per account (per token) | "모의 투자 계좌별(토큰별) TR 1개당 국내주식 1초 1회, 미국주식 1초 1회" |
| WebSocket sessions | 1 session per account (per token) | "계좌별(토큰별) 세션 1개" |
| Per-minute / per-day cap | none found in official text | A third-party doc claims "초당 20회, 일 40,000회" (see 1.4) — conflicts, treat as wrong/stale |

### 1.2 Per-TR reductions announced in late 2026 (V-3P, all cite Kiwoom portal notices)

These override the 5/s baseline. All three are still presumed in force on 2026-12-22.

| Notice date | Effective | Change | Scope | Sources |
|---|---|---|---|---|
| 2026-10-27 | 2026-10-29 18:00 | 5/s -> 3/s | `kt00018` (계좌평가잔고내역) only | https://github.com/ovowod/stock-bot/pull/20 , https://github.com/suapapa/go_kioom/pull/1 |
| 2026-11-09 ("국내주식 계좌TR 19개 유량제어 변경", notice seqid=68) | 2026-11-12 (Thu) 18:00 | 5/s -> **1/s**; exceeding it "조회가 제한됩니다" | 19 domestic account TRs. The list is an IMAGE in the notice, so nobody quoted it in full. Confirmed members: `kt00004`; listed as 1/s in the API guide: `kt00001`, `kt00007`, `kt00018` | https://github.com/teenfo/hosub-mcp/pull/315 , https://github.com/SISC-IT/sisc-web/issues/405 , https://github.com/SISC-IT/sisc-web/pull/428 , https://github.com/Soochol/vallythevally/issues/2094 |
| 2026-12-09 ("국내주식 시세/차트 TR 유량제어 일시 감축 안내") | after 2026-12-09 18:00-22:00 | 5/s -> **3/s**, "temporary", restore date "추후 공지" | about 50 domestic quote/chart TRs. Named members: `ka10081` (일봉). One project's list of the ones it uses at 3/s: `ka10004 ka10060 ka10066 ka10080 ka10081 ka10082 ka10083 ka10086 ka10094 ka11081 ka20005 ka20006 ka20007`. `kt00004` is explicitly NOT in this group | https://github.com/SISC-IT/sisc-web/issues/456 , https://github.com/SISC-IT/sisc-web/pull/457 , https://github.com/FoggyCaligo/StockAutoTradingBot/pull/48 , https://github.com/Soochol/vallythevally/issues/2094 , https://github.com/Erin-Wave/KiwoomRestApi.Net/releases/tag/v0.11.0 |

Still 5/s per the API guide detail screen as of mid-November 2026 (V-3P, SISC-IT PR #428): `ka10099`, `au10001`, and "그 외" TRs. (`ka10081` was 5/s then and is 3/s now.)

Conflict to be aware of: `kt00018` is "3/s" in the 10-29 notice and "1/s" in the later API-guide reading. The later one (1/s) is the safe value.

### 1.3 How a violation surfaces

| Signal | Value | Evidence |
|---|---|---|
| HTTP status | **429** | V-3P https://github.com/100-hours-a-week/KTB4-11th-AI/issues/77 , https://github.com/shinds-team7/flexable-web/pull/99 |
| Body `return_code` | **5** | V-3P same; also https://junai.ai/blog/broker-trading-api-comparison-2026/ ("HTTP 429 또는 return_code: 5") and https://pypi.org/project/kiwoom-client/0.6.0/ (retries on 429 and return_code 5) |
| Body `return_msg` | `허용된 요청 개수를 초과하였습니다[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080]` | V-3P KTB4-11th-AI issue #77 (literal text from a log line) |
| `유량=N` | the limit that was applied to that API ID. Seen: `유량=5` for `ka10080` (before Dec), `유량=1` for `ka10027` on mock | V-3P issue #77; https://github.com/wintrover/hongscanner/pull/31 |
| HTTP 200 + over-limit message | also happens (one project added a branch for "200 with an over-limit message") | V-3P https://github.com/teenfo/hosub-mcp/pull/315 |
| Code 1702 | `허용된 그룹 요청 개수를 초과하였습니다` — seen when WebSocket REG requests are sent in a burst | V-3P https://algolab.co.kr/blog/kiwoom-rest-api-realtime-websocket-0b-0d-2026 |
| Code 1687 | `재귀 호출이 발생하여 API 호출을 제한합니다` — one production repo treats it as rate limiting | V-3P https://github.com/SungmanHan/kiwoom-rest-api-java , https://www.scribd.com/document/985843361/ |
| Order path | `RC4025` named as the order rejection seen after exceeding the limit | V-3P https://github.com/a01030930368-pixel/us-quant-trader/pull/62 (meaning of RC4025 NOT confirmed) |
| `Retry-After` header | not reported by anyone | unknown |

Reconstructed 429 body (shape is GUESS built from the logged fields above; only `return_code` and `return_msg` are evidenced):

```json
{
  "return_code": 5,
  "return_msg": "허용된 요청 개수를 초과하였습니다[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080]"
}
```

The limiter is keyed per API ID (V-3P: the message names the API ID; https://github.com/younghwan91/kiwoom-client/blob/main/README.md says "키움 REST API는 TR(api_id)별로 독립적인 호출 제한을 둡니다"). Whether there is ALSO an aggregate per-token cap is not established; the official sentence ("주문 TR 1초 5회, 조회 TR 1초 5회") can be read either way.

### 1.4 Conflicting numbers seen (record, do not use)

| Claim | Source | Assessment |
|---|---|---|
| 초당 20회, 일 40,000회 | https://github.com/unohee/pykiwoom-rest/blob/master/docs/KIWOOM_API_REFERENCE.md , https://www.nuget.org/packages/KiwoomRestApi.Net/0.6.1 | Not in the official intro page. Likely stale/incorrect. |
| 주문성 5/s, 조회성 1/s | a KTB4 issue | Contradicts official page for production; matches mock. |
| Sustained ~1 req/s per TR, burst ~2 ("실측") | https://github.com/younghwan91/kiwoom-client/blob/main/README.md | Library default (`rate_limit=1.0`, `rate_burst=2`, `max_retries=3`, `retry_backoff=1.1`). Consistent with the mock limit, conservative for prod. |

### 1.5 Recommended throttling (GUESS, derived from the above)

Limiter design: one process-wide async limiter, keyed by `(environment, api_id)`, sliding 1-second window (not a naive token bucket with burst), plus a small global spacing. Limits must live in config (they changed three times in seven weeks).

| Class | Members | Limit | Spacing to use |
|---|---|---|---|
| mock, any TR | everything on `mockapi.kiwoom.com` | 1/s per TR | 1.1 s per api_id |
| prod account queries | everything on path `/api/dostk/acnt` (`kt00001`, `kt00004`, `kt00007`, `kt00018`, ... the 19 are unknown, so group by path like hosub-mcp did) | 1/s | 1.1 s per api_id |
| prod quote/chart | paths `/api/dostk/mrkcond`, `/api/dostk/chart` (+ the ids listed in 1.2) | 3/s (temporary) | 350 ms per api_id |
| prod other queries | `ka10099`, stock info, rankings ... | 5/s | 250 ms per api_id |
| prod orders | `kt10000`-`kt10003` | 5/s | 250 ms per api_id |
| token | `au10001` | 5/s nominal | self-impose >= 10 min between issuance REQUESTS (see 3.3) |
| global | all | unknown | >= 200 ms between any two sends is what SISC-IT uses on top of per-id spacing |

Spacing precedents (V-3P): 350 ms for 3/s (SISC-IT PR #457), 1.1 s for 1/s (hosub-mcp PR #315), global 200 ms + per-id (SISC-IT PR #428), "per-TR last-1-second window count, retry at the instant the window frees" (https://github.com/Soochol/vallythevally/pull/720).

On a 429/1700: wait at least until the 1 s window has cleared, then retry with backoff. Precedent backoff 200/500/1000 ms (SungmanHan repo), factor 1.1 x3 (kiwoom-client). A burst limiter in more than one process or thread defeats the limit (kiwoom-client README) — keep exactly one owner of the limiter; the dashboard backend must not call Kiwoom directly.

---

## 2. Error codes

### 2.1 Envelope and parsing (V-3P)

- Every TR response body carries `return_code` and `return_msg`. `return_code` 0 = OK, anything else = error ("정상:0 나머지:에러") — Scribd copy of the official doc, https://www.scribd.com/document/985843361/
- `return_code` is a small CATEGORY integer; the 4-digit code is embedded inside `return_msg` in square brackets. Observed pairs:

| `return_code` | Category text at start of `return_msg` | Embedded code | Evidence |
|---|---|---|---|
| 0 | (success) | - | Scribd copy |
| 2 | `입력 값 오류입니다` | `[1501:API ID가 Null이거나 값이 없습니다]` | https://github.com/twbeatles/kiwoom-automatic-trader/issues/1 |
| 3 | token/auth failure, delivered with **HTTP 200** | `8005` | https://github.com/younghwan91/kiwoom-client/pull/24 , PR #77 ("8005 무효 토큰(HTTP 200 + return_code 3 -> 자동 재발급)") |
| 5 | `허용된 요청 개수를 초과하였습니다`, HTTP 429 | `[1700:...유량=N, API ID=...]` | KTB4-11th-AI issue #77 |
| ? | order rejected by the trading system | `[2000](RC4058:모의투자 장종료)` | https://github.com/pensivetraveler/stock-intelligence/pull/69 (literal as quoted; exact punctuation unconfirmed) |

Literal examples:

```text
API 오류 (2): 입력 값 오류입니다[1501:API ID가 Null이거나 값이 없습니다]
HTTP 요청 실패 (429): 허용된 요청 개수를 초과하였습니다[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080] (return_code=5)
거절 [2000](RC4058:모의투자 장종료)
```

Parser recommendation (GUESS): keep all three of HTTP status, `return_code`, and the bracketed code. Extract with `\[(\d{4})[:\]]` first, then `\((RC\d{4}):` for order-system reasons. Classify on the 4-digit code when present, fall back to `return_code`, then to HTTP status. One project designed exactly this ("세부 [NNNN] 코드를 먼저 읽되 HTTP 상태와 return_code 를 보존", https://github.com/Soochol/vallythevally/issues/20).

- Errors can arrive with HTTP 200. Do not gate on status alone.
- Disagreement on expired tokens: HTTP 200 + `return_code` 3 (kiwoom-client) versus HTTP 401 (https://pluscoach.co.kr/blog/kiwoom-rest-api-python-guide-2026.html). Handle both.
- During maintenance the token endpoint can return an HTML page instead of JSON (section 5).

### 2.2 Code table

The official spec's `error_codes` has 37 entries (V-3P, https://github.com/younghwan91/kiwoom-client/issues/192). The 37 rows below match that count, but membership of 1701, 1903, 8104 and 8200 is inferred from third-party range groupings, so the match is suggestive, not proof.

Column "Msg evidence": S = Scribd copy of the official doc (https://www.scribd.com/document/985843361/), G = GitHub/blog, R = wording from RECALL only.

| Code | Message (Korean) | Msg evidence | Class | Retry? |
|---|---|---|---|---|
| 1501 | API ID가 Null이거나 값이 없습니다 | G (twbeatles issue #1) | request bug | no |
| 1504 | 해당 URI에서는 지원하는 API ID가 아닙니다 | S | request bug (api-id sent to wrong path) | no |
| 1505 | 해당 API ID는 존재하지 않습니다 | S | request bug | no |
| 1511 | 필수 입력 값에 값이 존재하지 않습니다. 필수입력 파라미터={?} | meaning S/G, wording R | request bug (names the missing param) | no |
| 1512 | Http header에 값이 설정되지 않았거나 읽을 수 없습니다 | S | request bug | no |
| 1513 | Http Header에 authorization 필드가 설정되어 있어야 합니다 | S | request bug | no |
| 1514 | 입력으로 들어온 Http Header의 authorization 필드 형식이 맞지 않습니다 | S | request bug | no |
| 1515 | Http Header의 authorization 필드 내 Grant Type이 미리 정의된 형식이 아닙니다 | meaning S, wording R | request bug (must be `Bearer`) | no |
| 1516 | Http Header의 authorization 필드 내 Token이 정의되어 있지 않습니다 | meaning S, wording R | request bug | no |
| 1517 | 입력 값 형식이 올바르지 않습니다 | meaning S/G, wording R | request bug | no |
| 1687 | 재귀 호출이 발생하여 API 호출을 제한합니다 | S | throttle-like | yes, with backoff (SungmanHan repo treats as rate limit) |
| 1700 | 허용된 요청 개수를 초과하였습니다 (detail: 허용된 API 요청 개수를 초과하였습니다. 유량=N, API ID=X) | G (literal log) | rate limit | yes, after >= 1 s |
| 1701 | unknown | - (grouped as rate limit "1700-1702" by kiwoom-client PR #24) | rate limit (assumed) | yes, after >= 1 s |
| 1702 | 허용된 그룹 요청 개수를 초과하였습니다 | G (algolab WS article) | rate limit on WS REG bursts | yes, spread REG requests |
| 1901 | 시장 코드값이 존재하지 않습니다. 종목코드={?} | S | bad symbol/market | no |
| 1902 | 종목 정보가 없습니다. 입력한 종목코드 값을 확인바랍니다. 종목코드={?} | S | bad symbol (check `_NX` / `_AL` suffix) | no |
| 1903 | unknown wording; grouped with 1902 ("종목 정보가 없습니다") | G | bad symbol | no |
| 1999 | 예기치 못한 에러가 발생했습니다. 실패사유={?} | S | server-side unexpected | queries: limited retry; orders: reconcile first |
| 8001 | App Key와 Secret Key 검증에 실패했습니다 | S | credentials | no, alert |
| 8002 | App Key와 Secret Key 검증에 실패했습니다 (실패사유 variant) | S | credentials | no, alert |
| 8003 | Access Token을 조회하는데 실패했습니다 | S | token | reissue once |
| 8005 | Token이 유효하지 않습니다 | G (algolab table) | token expired/revoked | reissue once, retry once |
| 8006 | Access Token을 생성하는데 실패했습니다 | S | token issuance, server side | retry issuance with long backoff |
| 8009 | Access Token을 발급하는데 실패했습니다 | S | token issuance | retry issuance with long backoff |
| 8010 | Token을 발급받은 IP와 서비스를 요청한 IP가 동일하지 않습니다 | G (algolab table) + S meaning | token bound to issuing IP | reissue FROM THIS HOST once; if it repeats, alert |
| 8011 | Access Token을 발급하는데 실패했습니다 (grant_type missing) | S | request bug | no |
| 8012 | Access Token을 발급하는데 실패했습니다 (grant_type의 값이 맞지 않습니다) | S | request bug | no |
| 8015 | Access Token을 폐기하는데 실패했습니다 | S | revoke failed | ignore/log |
| 8016 | Token 폐기 실패 — Token이 입력값에 없음 | meaning S, wording R | request bug | no |
| 8020 | 입력파라미터로 들어온 appkey 또는 secretkey가 없습니다 | meaning S (search summary says "없습니다"; RECALL is unsure between "없습니다" and "유효하지 않습니다") | request bug / credentials | no |
| 8030 | 투자구분(실전/모의)이 달라서 Appkey를 사용할 수가 없습니다 | meaning G (algolab), wording R | env mismatch (key vs host) | no, config error |
| 8031 | 투자구분(실전/모의)이 달라서 Token를 사용할 수가 없습니다 | meaning G (algolab), wording R | env mismatch (token vs host) | no (one project reissues once on 8031) |
| 8040 | 단말기 인증에 실패했습니다 | S | device/IP auth | no, alert |
| 8050 | 지정단말기 인증에 실패했습니다 (one project shows it as "[8050] 지정된 IP가 아닙니다"); arrives as **HTTP 403** on `au10001` | G (https://github.com/ahnchul0-hue/GBV/pull/1 , https://github.com/Soochol/vallythevally/pull/22); first wording R | caller IP not in the registered IP list | NO. Stop issuing immediately, alert operator |
| 8103 | 토큰 인증 또는 단말기인증에 실패했습니다. 실패사유={?} | S | token/device auth | reissue once, then alert |
| 8104 | 모의투자 미지원 (third-party label) | G (kiwoom-client PR #24, #77) | TR not available on mock | no; do not auto-switch to prod |
| 8200 | 법인 미지원 (third-party label) | G | account type unsupported | no |

Third-party groupings worth mirroring in an exception hierarchy (V-3P, https://github.com/younghwan91/kiwoom-client/pull/24): token = `return_code` 3 / 8003 / 8005 / 8010 / 8103; server mismatch = 8030 / 8031; rate limit = 429 / `return_code` 5 / 1700-1702; request = 15xx + 1687; stock not found = 1901-1903; unsupported = 8104 / 8200. Another grouping (V-3P): "8001/8002/8011/8012 = key error or real/mock mismatch", "8010/8040/8050/8103 = allowed-IP (지정단말기) auth".

Order-system reason codes (`RCxxxx`) are a separate namespace carried in `return_msg`; only two were seen: `RC4058` = 모의투자 장종료 (V-3P), `RC4025` = seen after rate-limit overrun (V-3P, meaning unknown). No table found.

### 2.3 Retry-safety matrix (GUESS, built on the evidence above)

| Condition | Query TR | Order TR (`kt1000x`) |
|---|---|---|
| HTTP 429 / `return_code` 5 / 1700-1702 | wait >= 1 s window, retry up to 3 | safe to resend: the request was refused before execution (precedent: us-quant-trader PR #62 resends only on 429 / "초과") |
| 1687 | backoff, retry | backoff, retry once |
| `return_code` 3 / 8005 / 8003 / 8103 / HTTP 401 | reissue token once, retry once | same (refused before execution) |
| 8010 | reissue on this host, retry once | same |
| 8001 / 8002 / 8020 / 8030 / 8031 / 8040 / 8050 | fatal config; stop, Telegram alert | same; halt trading |
| 15xx, 8011, 8012, 8016 | bug; never retry | never retry |
| 1901-1903 | never retry; drop symbol | never retry |
| 1999 | retry <= 2 with backoff | do NOT blind-retry; reconcile via open-order / fill query first |
| Network timeout, connection reset, 5xx | retry with backoff (precedent: https://github.com/younghwan91/sector-flow/issues/126 flags missing retry as P1) | NEVER blind-retry (order may have been accepted). Query 미체결/체결, match on our own client-side intent id, then decide |
| Non-JSON / HTML body | treat as maintenance: fast-fail, long backoff (minutes), pre-reject new orders | same |
| `RCxxxx` business rejection (market closed, insufficient cash ...) | n/a | never retry automatically |

---

## 3. Token and IP gotchas

### 3.1 Validity and renewal

- Official: "접근토큰의 유효기간은 24시간이며, 매 24시간마다 재발급이 필요합니다." (V-OFF, https://openapi.kiwoom.com/intro/serviceInfo)
- The token response carries `expires_dt` (absolute KST time), not `expires_in` seconds (V-3P, https://algolab.co.kr/blog/kiwoom-rest-api-token-expiry-revoke-2026 ; https://github.com/goodbyestarwars/tistory-ticker/pull/488). Response fields: `token`, `token_type`, `expires_dt` (V-3P). Format `YYYYMMDDHHMMSS` is RECALL.
- Do not hard-code 24 h. One developer assumed a duration, the token expired earlier than assumed, and every call after that failed with 8005 until the fix "read expiry from the response and reissue immediately on rejection" (V-3P, tistory-ticker PR #488). Algolab likewise says to trust `expires_dt`, not a blog number.
- Pre-emptive renewal precedents: 60 s before expiry (kiwoom-client), 5-10 min before (pluscoach blog). Recommendation (GUESS): renew when less than 10 min remain AND unconditionally in the pre-market job (e.g. 07:30 KST) so that expiry never falls inside the session; always keep the reactive path (8005 / `return_code` 3 / 401 -> reissue once).
- Whether issuing a new token invalidates the previous one: NOT established this session (see section 9).

### 3.2 IP binding

- 8010: a token is bound to the IP that requested it. "개발 PC에서 발급한 토큰을 그대로 서버에 복사해 쓰면 IP가 달라 막힙니다. 토큰은 봇이 도는 그 서버에서 발급하도록 만들어야 합니다." (V-3P, https://github.com/SungmanHan/kiwoom-rest-api-java ; algolab). Never share a token cache file between laptop and VM.
- 8050 / allowed IPs: the app key has a registered IP list in the Kiwoom portal; up to 10 IPs can be registered (V-3P, https://algolab.co.kr/kiwoom-rest-key-guide). "어제는 됐는데 오늘 인증 오류" is usually a changed public IP (V-3P). The VM needs a static public IP that is registered before first run.
- 8050 arrives as HTTP 403 on `au10001`; hammering it is pointless (V-3P, vallythevally PR #22). Latch a "blocked" state and alert.
- Docker note (GUESS): the outbound IP is the VM's public/NAT IP, not the container IP; a cloud NAT gateway or a second NIC changes it. Verify the egress IP at startup and show it in the dashboard next to the registered list.

### 3.3 Issuance hygiene

- Cache the token (outside the repo, mode 600) and reuse it across restarts; one project enforces >= 10 minutes between issuance REQUESTS, measured from request time not success time, because otherwise a crash-loop during 8050 issues `au10001` on every restart (V-3P, vallythevally PR #22). The 10 min is that project's own value, not a Kiwoom rule.
- Real and mock keys are separate; a real key on the mock host (or vice versa) gives 8030/8031 (V-3P, algolab; https://hyundonghwang.github.io/2026/03/11/ ...). Bind `(base_url, app_key, secret)` as one config object so they cannot be mixed.
- During maintenance `/oauth2/token` returns a maintenance HTML page; naive `response.json()` raises and a retry loop keeps knocking until maintenance ends (V-3P, surfaced by search across https://github.com/SungmanHan/kiwoom-rest-api-java and the algolab articles; exact page not pinned down). Check `Content-Type`/first byte before parsing.
- Official note (V-OFF, https://openapi.kiwoom.com/intro): logging in only to the mock server can lead to the service being auto-cancelled ("모의 서버로만 로그인하면 서비스가 자동 해지될 수 있음"); the exact condition was not captured.

---

## 4. WebSocket gotchas

| Item | Finding | Evidence |
|---|---|---|
| Endpoint | prod `wss://api.kiwoom.com:10000`; path `/api/dostk/websocket` and mock `wss://mockapi.kiwoom.com:10000` | host V-3P (algolab WS article); path and mock host RECALL |
| Handshake | after connect, send `LOGIN` with the access token, wait for its reply, then `REG` | V-3P algolab |
| REG shape | `{"trnm":"REG","grp_no":"1","refresh":"1",...}`; `grp_no` names a registration group | V-3P algolab |
| PING | the SERVER sends `PING`; the client must echo the received message back unchanged, otherwise the session can be dropped | V-3P https://algolab.co.kr/blog/kiwoom-rest-condition-search-websocket-2026 |
| Session count | 1 session per account/token | V-OFF intro page. Consequence (GUESS): a second connection with the same token displaces or is refused; run exactly one WS client |
| Reconnect | reconnect does NOT restore subscriptions. Redo `LOGIN` + `REG` as a set; client must keep the subscription list; reconcile state by REST right after return | V-3P algolab |
| Backoff | 1 s growing to 30 s is a used pattern | V-3P https://github.com/hdlee73/EveryCorp/pull/61 |
| Token expiry while down | if the token expired during the outage, every re-LOGIN fails forever; refresh the token before reconnecting, close the failed socket, put a timeout on LOGIN | V-3P https://github.com/younghwan91/kiwoom-client/issues/173 |
| REG bursts | sending many REG at once -> 1702 `허용된 그룹 요청 개수를 초과하였습니다`; pace them | V-3P algolab |
| Items per REG | "100 codes" appears in third-party package notes and one blog; the 100/registration number in the OCX (OpenAPI+) guide is a different product | V-3P https://pypi.org/project/kiwoom-restful/ , https://myip.co.kr/board/read.php?id=2466 ; official REST value NOT confirmed |
| Missed ticks | WS current price can be missing for a symbol; fall back to a REST quote | V-3P https://github.com/100-hours-a-week/KTB4-11th-BE/issues/72 |
| Network-level | repeated feed disconnects and DNS failures for `api.kiwoom.com` reported by one operator; a restart counter that never reset masked it | V-3P https://github.com/OHM1121/RESALE_ALPHA/issues/190 |
| Official sample | the official guide's WS sample auto-reconnects on close | V-OFF https://openapi.kiwoom.com/m/guide/index?guideNum=04 |
| Close codes, idle timeout, WS error codes | not found | unknown |

Design consequences (GUESS): treat WS as a hint channel and REST as truth. Fill/balance events (`00`, `04`) must be reconciled against REST every cycle (already in the project plan). Add a staleness watchdog (no frame for N seconds during market hours -> force reconnect), and never let a dead socket block order placement decisions silently.

---

## 5. Maintenance windows, market hours, data timing

- No official maintenance schedule was found this session (V: absence). Observed behaviour: maintenance HTML from `/oauth2/token` (section 3.3). One project implemented "fast-fail user keys during Kiwoom maintenance and pre-reject orders" (V-3P title only, https://github.com/Soochol/vallythevally/pull/1492).
- Kiwoom applies limit/config changes on weekday evenings: 18:00 on 10-29 and 11-12, 18:00-22:00 on 12-09 (V-3P, section 1.2). Expect evening maintenance work; do not schedule heavy batch collection 18:00-22:00 on announced dates.
- Mock orders outside the mock session are rejected with `[2000](RC4058:모의투자 장종료)` while queries at the same moment still succeed (V-3P, stock-intelligence PR #69, observed on mock US pre-market).
- Post-close collection load: a job doing ~2,616 calls between 15:41 and 16:00 lost responses from 2026-12-04 onward (V-3P, https://github.com/Nochiski/Quant_study/pull/746) — coincides with the December tightening; see section 7.
- Official generic troubleshooting advice (V-3P quoting the official repo https://github.com/Kiwoom-Securities/Kiwoom-REST-API): on errors check request parameters, account permission, prod/mock environment, and market operating hours.
- RECALL (not verified this session; another research topic owns market rules): KRX regular session 09:00-15:30 KST, closing auction 15:20-15:30, NXT 08:00-20:00, year-end: last trading day 2026-12-30, market closed 12-31. Verify against the market-rules notes before relying on it.
- Data delay, behaviour of quote TRs outside hours, and overnight token/WS behaviour: not researched (budget).

---

## 6. Mock-trading (모의투자) quirks

| Item | Finding | Evidence |
|---|---|---|
| Host | `https://mockapi.kiwoom.com` | V-3P (algolab, pluscoach) |
| Markets | KRX only. NXT / SOR are not supported on mock | V-3P citing the official guide: https://github.com/younghwan91/kiwoom-client , https://hyundonghwang.github.io/2026/03/11/ , kiwoom-client PR #77 |
| Rate limit | 1 call/s per TR (domestic and US) | V-OFF intro page; V-3P `유량=1` on `ka10027` |
| Keys | separate app key / secret for mock; mismatch -> 8030/8031 | V-3P |
| Unsupported TRs | answered with 8104; some projects find condition search on mock unverified | V-3P kiwoom-client PR #24/#77 |
| Session hours | orders outside the mock session -> `RC4058 모의투자 장종료` | V-3P |
| Service retention | mock-only logins may get the API service auto-cancelled | V-OFF (condition not captured) |
| Fill simulation, partial fills, latency | NOT FOUND | unknown. RECALL/GUESS: mock fills are simulated against the live order book and are not guaranteed to mirror real queue position |
| Order types allowed on mock | NOT FOUND | unknown. GUESS: restrict the agent to 지정가(보통) and 시장가 on mock; treat any other `trde_tp` as unverified |
| Fee / tax rates on mock | NOT FOUND | unknown. RECALL (low confidence): Kiwoom mock charges a higher flat commission (about 0.35% per side) than real accounts, plus sell-side transaction tax. Do not hard-code; compute realised P&L from the API's own fee/tax fields and reconcile |

Consequences (GUESS): every `dmst_stex_tp` should be `KRX` on mock; the exchange choice must be a config value that defaults to `KRX`. P&L shown on the dashboard in mock mode should be labelled as mock-fee based.

---

## 7. HTTP details

| Item | Finding | Evidence |
|---|---|---|
| Method / format | every TR is `POST` with a JSON body; TR is selected by the `api-id` header; path groups such as `/api/dostk/acnt`, `/api/dostk/chart`, `/api/dostk/ordr`; token at `/oauth2/token` (`grant_type`, `appkey`, `secretkey`) | token path/fields V-3P (algolab, kiwoom-client); rest RECALL |
| Request headers | `Content-Type: application/json;charset=UTF-8`, `authorization: Bearer <token>`, `api-id`, `cont-yn`, `next-key` | header names V-3P (Scribd/algolab for `cont-yn`, `next-key`, authorization errors 1513-1516); full set RECALL of the official sample |
| Pagination | `cont-yn` and `next-key` come back in RESPONSE HEADERS, not the body. Resend both unchanged with the same body to get the next page | V-3P https://algolab.co.kr/blog/kiwoom-rest-api-chart-daily-minute-tick-2026 , https://quantpage.kr/kiwoom-rest-api-minute-chart/ |
| First-page headers | CONFLICT: algolab says do not send `cont-yn` on the first request; the `kiwoomRest` wrapper defaults to `cont_yn="N"`, `next_key=""` (and RECALL of the official sample also sends `N` / empty). Both are reported to work | V-3P https://pypi.org/project/kiwoomRest/ |
| Pagination traps | duplicate rows at page boundaries (dedupe before insert); stop if the same `next-key` repeats (infinite loop guard); "no more data" differs from "reached my start date"; each page counts against the TR's rate limit | V-3P quantpage, algolab |
| Connection reuse | Kiwoom closes the connection every 100 calls. Opening a new connection per call (~2,616 calls in a job) led to dropped responses from 2026-12-04; fix was a keep-alive session, reopen on server close, one session per thread | V-3P https://github.com/Nochiski/Quant_study/pull/746 |
| Timeouts | no official value. kiwoom-client exposes `timeout=` | V-3P https://github.com/younghwan91/kiwoom-client/pull/57 . GUESS: connect 5 s, read 10 s, total 15 s; WS LOGIN reply timeout 10 s |
| Retry of transport errors | needed for queries; forbidden as a blind retry for orders | V-3P sector-flow issue #126, us-quant-trader PR #62 |
| TLS version, HTTP/2, compression | NOT FOUND | GUESS: HTTPS with standard public CA, HTTP/1.1 keep-alive; do not depend on gzip or HTTP/2. Use `httpx.AsyncClient(http2=False)` with a small pool |
| User-Agent | no source says one is required; official samples (RECALL) use plain `requests` with no custom UA | RECALL/GUESS: not required; send a fixed generic UA anyway |
| Response typing | numeric fields are strings, often zero-padded or sign-prefixed (e.g. `"-70000"`, `"000000001234"`) | RECALL; verify against the field-level research notes |
| Secrets in logs | kiwoom-client's debug trace deliberately omits key, token and body | V-3P PR #57; do the same |

httpx note (GUESS): because the server closes after 100 requests, an idle pooled connection may be dead when reused. For query TRs enable one transparent retry on `RemoteProtocolError` / `ReadError`; for order TRs do not — go to reconciliation.

---

## 8. Other 2025-2026 gotchas and pointers

- Kiwoom now has an official GitHub repo: https://github.com/Kiwoom-Securities/Kiwoom-REST-API — "키움증권 공식 REST API 클라이언트 · 샘플코드 · CLI(kwcli)". `kiwoom/` holds the OAuth/REST/WebSocket runtime plus a 337-API spec; `examples/` has 362 Python examples (2 OAuth, 226 domestic, 134 US); the CLI is the PyPI package `kwcli` (command `kiwoomcli`); the Postman collection has no WebSocket APIs (V-3P search snippet of the repo README). This is the most likely authoritative machine-readable source for the 37 error codes and per-TR limits. It was NOT cloned (not permitted in this session); a human or a permitted session should read `kiwoom/` there.
- Third-party machine-readable specs exist: https://github.com/KKimj/Kiwoom-REST-API (OpenAPI 3.1.0), https://github.com/SungmanHan/kiwoom-rest-api-java (338 TR specs + per-TR pitfalls README per folder). One project contract-tests its TR/field/error tables against the official spec (https://github.com/Soochol/vallythevally/pull/1519).
- Symbol suffixes: `_NX` (NXT) / `_AL` (integrated) on stock codes; a wrong suffix yields 1902/1903 (V-3P algolab, GBV PR #1). KRX-only symbols need separate handling in quote displays (V-3P title, vallythevally issue #1955).
- Limits are a moving target: three tightening notices between 2026-10-27 and 2026-12-09. Put a "check Kiwoom notices" item in the runbook and make limits hot-configurable; surface every 1700 on the dashboard with the reported `유량` value so that a silent server-side change is visible immediately.
- Learnable limiter idea (GUESS, inspired by vallythevally PR #2095 "학습 한도 유지"): parse `유량=N` out of a 1700 message and lower the stored limit for that API ID automatically.
- Multiple processes: any second process (a script, a notebook, the dashboard) using the same key shares the per-token quota and the single WS session.

---

## 9. Explicit unknowns (not established this session)

Queued searches that could not run because the WebSearch budget was exhausted:

1. Whether issuing a new token invalidates the previous token, and whether `au10002` (revoke) is needed at shutdown.
2. Mock-trading fill model (immediacy, partial fills), allowed order types, and exact mock fee/tax rates.
3. Order-rejection `RCxxxx` reason table and the response shape of `kt10000` when the market is closed.
4. WebSocket idle timeout, PING interval, close codes, error payloads on LOGIN failure, and the official per-group / per-session REG item cap.

Other gaps:

5. The image-only list of the 19 account TRs limited to 1/s (notice seqid=68) and the ~50 quote/chart TRs limited to 3/s; and whether the December reduction has been restored.
6. Whether an aggregate per-token cap exists on top of per-API-ID caps; whether order TRs share a bucket.
7. Exact wording for 1701, 1903, 8104, 8200 and the R-marked rows in 2.2; the full official 37-row table.
8. Official maintenance window schedule; HTTP status used during maintenance for non-token endpoints.
9. TLS minimum version, HTTP/2 support, gzip support, any User-Agent requirement, any `Retry-After` header.
10. Whether a penalty (temporary block) follows repeated 1700 violations — the 11-09 notice says "넘기면 조회가 제한됩니다" without a duration.
11. Exact condition under which mock-only use auto-cancels the API service.

Cheapest way to close most of these: a probe script run from the VM against `mockapi.kiwoom.com` once the host is allowed (burst one TR to read `유량`, issue two tokens and test the first, let a WS idle, send an order after hours), plus reading the official repo's `kiwoom/` runtime.

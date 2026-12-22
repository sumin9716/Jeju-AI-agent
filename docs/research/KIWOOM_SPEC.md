# KIWOOM_SPEC — Kiwoom Securities REST API + WebSocket: implementer specification

Consolidated 2026-12-22 (KST) from the research notes k1 to k7 and revised the same day after a skeptic
pass (section 10). Audience: whoever implements our thin async Kiwoom client (auth, quotes, orders,
account, WebSocket), its rate limiter and its retry layer.

---

## 0. Read this first

### 0.1 What this document is, and what it is not

- Inputs: seven research notes, all present and all read in full:
  `docs/research/k1_auth_protocol.md`, `k2_quotes_charts.md`,
  `k3_orders.md`, `k4_account.md`, `k5_websocket.md`, `k6_limits_errors_gotchas.md`,
  `k7_tooling_competition.md` (same directory). The researchers wrote without seeing the orchestrator's
  priors; section 8.4 compares the two.
- Extra evidence: about 45 WebSearch queries run by the consolidator. Only the search tool's answer
  summaries were read.
- Skeptic pass (same day): three skeptics re-checked 80 critical claims with 106 further WebSearch
  queries; 9 more were refused when the shared search budget ran out. Again only answer summaries
  were read: no page, repository or package was opened. The verdicts are folded into the text and
  section 10 lists what changed. Most confirmations are re-reads of the AlgoLab articles this file
  already cited, so a `[V]` gained in that pass is not independent corroboration (section 8.1).
- **The official specification was not read by anyone in this session.** Reasons:
  1. `openapi.kiwoom.com`, `api.kiwoom.com`, `mockapi.kiwoom.com` and `algolab.co.kr` are outside this
     session's allowed network domains. One direct fetch (algolab.co.kr) failed at name resolution and
     no further fetch was attempted. Reading the sources directly needs those hosts allowed in the
     session's network settings.
  2. Access to the official GitHub repository `Kiwoom-Securities/Kiwoom-REST-API` was requested and
     refused. No repository other than the project's own was read, cloned or fetched, and no Kiwoom
     client package was installed or downloaded. GitHub and PyPI URLs in section 8.2 are the provenance
     of search-summary text only. Do not fetch them from a session that has the same boundary.
- **No request was ever sent to a Kiwoom endpoint.** Nothing below has been observed on the wire.
- Consequence: this file is a best-effort reconstruction. It is good enough to write the client and a
  mock-server probe against; it is not good enough to trade real money on without section 9.

### 0.2 Confidence tags (used on every factual item)

| Tag | Meaning |
|---|---|
| `[V:key]` | A web source found this session says so. `key` points to section 8.2 (URL). **Search-summary level only**: the search tool read the page, nobody here opened it. Treat as "a current source says so", never as "checked against the official spec". |
| `[R]` | Recall only: a researcher's memory, the orchestrator's prior, or both. Two memories agreeing is still `[R]`. |
| `[C:n]` | Conflict. Section 8.3 row `n` gives both versions and the working assumption. Code to the working assumption and keep the value configurable. |
| `(design)` | Our own engineering decision, not a claim about Kiwoom. |
| `UNKNOWN` | Nobody knows. Listed in section 8.5 as "needs the official spec" or "needs a mock probe". |

Strength of a `[V]` by source-key prefix, strongest first: `O` official-domain page snippet; `D` copy of
the official document uploaded by a third party (date unknown, text partly garbled); `A` AlgoLab blog
(third party; several articles say they follow the official spec); `G` third-party GitHub project,
issue or pull request; `B` other blog / forum / package index page; `L` legacy OpenAPI+ (OCX) guide,
which is a different product with a related field-id numbering.

`X0` is a special key: a researcher's note says "found by search this session" but does not record
which URL. Treat `[V:X0]` like `[R]`.

Tag granularity: a tag covers the table row or sentence it sits in. Where name and value set differ in
confidence the cell says so (for example "name [V:A15]; values [R]").

### 0.3 The working assumptions that matter most

1. One process owns the token, the limiter and the single WebSocket session of an app key (design).
2. Orders in v1: `dmst_stex_tp = "KRX"`, `trde_tp` in {`"0"`, `"3"`} only, regular KRX session only.
   Never send `trde_tp = "62"` [V:A13]. Order TRs are never blind-retried (design, section 6.6).
   Every order body is built from scratch (section 4.12).
3. Success test for any TR: HTTP 2xx AND `int(return_code) == 0`. For order TRs additionally a
   non-empty `ord_no`. Never string-match `return_msg` for success (design).
4. Limiter defaults in production, per api-id: account TRs 1 call/s; quote, chart, ranking and any
   unlisted TR 3/s; `ka10099` and order TRs 5/s. On mock 1 call/s per api-id [C:5]. All values live in
   config (section 6.3). A community measurement puts the sustainable rate near 1 call/s per TR, so
   the limiter keeps learning from 1700 responses.
5. Every number goes through `kw_decimal` / `kw_price` (section 3.7). Prices are `abs()`; direction comes
   from change fields [C:8].
6. Truth for positions and cash is REST: holdings `kt00018`, cash `kt00001`, open orders `ka10075`,
   fills `ka10076`. WebSocket `00` / `04` events only trigger an earlier reconcile (design).
7. Token expiry comes from `expires_dt`, read as KST: an assumption until the first issue is logged
   (section 2.2). Never hardcode 24 hours [V:A1,G9].
8. `8050`, `8052`, `8030`, `8001`, `8002` stop the trading loop and alert a human. On `8010`, `8050`
   or `8052` the first check is the egress IP against the registered list [C:16]. `8005`, `8031`,
   `8103` allow one token re-issue and one retry (section 6.5).
9. Unknown keys, field ids, codes and enum values are logged raw and never raise (design).
10. `lst_pric` in `ka10001` is the daily LOWER LIMIT price (하한가), not "last price" [V:A6].
11. A quantity of `"0"` in `cncl_qty` / `mdfy_qty` is the instruction "whole remaining quantity". It
    is sent only on explicit intent; a computed zero is refused (section 4.14).
12. Any `1h` (VI) frame pauses new orders for its symbol. Field 9068 is the VI kind, never a release
    flag (section 5.8).
13. The first request of every TR sends `cont-yn: N` with an empty `next-key` [C:7]; the account-type
    REG uses `"item": []` [V:A20]. Both have a config fallback.
14. WebSocket fills: field 911 is never added up. Fill size comes from 915 or from the change of 902,
    and the booked position always comes from REST [C:13].

---

## 1. Hosts and environments

| Purpose | Production (실전) | Mock (모의투자) | Conf. |
|---|---|---|---|
| REST base URL | `https://api.kiwoom.com` | `https://mockapi.kiwoom.com` | [V:O3,A23,G24] |
| WebSocket URL | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `wss://mockapi.kiwoom.com:10000/api/dostk/websocket` | [V:A19,D1] |
| Developer portal (keys, IP registration, docs, notices) | `https://openapi.kiwoom.com` | same portal, separate tab | [V:O2] |
| Markets | KRX, NXT, SOR | **KRX only** | production values [V:A11,A25]; mock restriction [V:O3]: the official guide's au10001 table reads "모의투자 도메인 https://mockapi.kiwoom.com(KRX만 지원가능)" in two search summaries; also [V:G1,B1,G20]. "No NXT, no SOR" is our reading of "KRX만 지원가능", not a quote |
| App key pair | issued under "계좌 App Key 관리" | issued under "모의투자 App Key 관리" (a different pair) | [V:O2] in the first pass; the two menus were not re-read in the skeptic pass, which found only indirect support (the mode-mismatch codes 8030 / 8031, and a real token being blocked on the mock domain [V:A2]) |
| Wrong key or token on the wrong host | error 8030 (app key) / 8031 (token); the official client files both under real / mock mode mismatch, and the fix is to align domain and key | same | [V:A2] |

Notes

- The WebSocket uses port **10000**, not 443 [V:A19]. That the VM firewall and any egress proxy must
  allow outbound TCP 443 and TCP 10000 to both hosts is our inference from the URL (design); no source
  discusses firewalls.
- The same WebSocket path carries real-time data and condition search [V:A19,A22].
- Same REST paths on both hosts [R].
- Environment variable names used by the official samples: `KIWOOM_MODE=real|demo`, `APP_KEY`,
  `APP_SECRET`, `APP_KEY_MOCK`, `APP_SECRET_MOCK` [V:G27] (official README as reported by a search
  summary; repository not opened). Reuse them so a starter kit drops in without renaming (design).
- Environment guard (design): bind `(mode, rest_base, ws_url, app_key, app_secret)` into one immutable
  settings object; refuse to start when mode and key pair disagree; print the active mode and host at
  start-up, on the dashboard and in every order log line. The only server-side protection is 8030/8031,
  and it does not help when a real key is deliberately loaded.

Prerequisites (portal side)

| Step | Fact | Conf. |
|---|---|---|
| Kiwoom account | The REST API is offered to holders of a Kiwoom account | [V:O2] |
| Application | "API 사용신청" on the portal, terms and consent, then "신청하기" | [V:O2] |
| IP registration | Required before a key can be issued; only registered IPs can authenticate; at most 10 IPs | [V:O2,A24] |
| Account registration | SMS verification; up to 20 accounts each for real and mock | [V:O2] |
| App Key / App Secret | Download works once, then the button is disabled. Store the secret immediately | [V:O2] |
| Mock account | Comes from Kiwoom 상시 모의투자 participation, which is time-boxed and has to be renewed | [R] |
| App key to account | One app key (token) maps to one account; there is no account selector in requests | [V:A15] for "the token designates the account"; one-to-one mapping [R] |
| Inactivity | Logging in only to the mock server may let the service be cancelled automatically | [C:23] |

---

## 2. Authentication

### 2.1 au10001 — 접근토큰 발급 (issue)

| Item | Value | Conf. |
|---|---|---|
| Method and path | `POST /oauth2/token` on the REST base URL of the environment | [V:O3] |
| Grant | OAuth 2.0 client credentials | [V:O3] |
| `content-type` header | `application/json;charset=UTF-8`; the only header the official guide snippet shows for `/oauth2/token` | [V:O3,D1] |
| `authorization` header | not sent | [R] |
| `api-id: au10001` header | Whether it must be sent is UNKNOWN: no search result mentions it on the token call, and recalled official samples send only the content type. Working assumption (changed in the skeptic pass): **do not send it**. The switch `auth.send_api_id_header` (default false) adds it; when the first issue fails with 1501 or 1512, flip the switch once, never in a loop | UNKNOWN; default [R] |

Request body

| Field | Type | Req | Value | Conf. |
|---|---|---|---|---|
| `grant_type` | String | Y | literal `client_credentials` | [V:O3,A1] |
| `appkey` | String | Y | App Key. The name is `appkey`, not `client_id` | [V:O3,A1] |
| `secretkey` | String | Y | App Secret. The name is `secretkey`, not `client_secret` or `appsecret` | [V:O3,A1] |

A wikidocs example that surfaced in the same search sends the secret as `appsecret`. That is the name
used by Korea Investment & Securities (KIS), and general searches attribute both `appsecret` and
"24 hours" mostly to KIS pages (page not recorded, [V:X0]). Do not mix the two brokers' documents.

Response body

| Field | Type | Meaning | Conf. |
|---|---|---|---|
| `token` | String | The access token. The key is `token`, not `access_token` | [V:O3,A1] |
| `token_type` | String | `bearer` | name [V:O3,A1]; the lower-case value appears in a blog example [V:X0] |
| `expires_dt` | String(14) | Absolute expiry time `yyyyMMddHHmmss`, official example value `"20241107083713"`. There is no `expires_in` and no duration item. Read as KST wall-clock time: **an assumption** until the first issue is logged (section 2.2) | name and format [V:O3,A1]; KST [V:G9] only (one third-party project; the skeptic search for it was refused) |
| `return_code` | Number | `0` on success. The official field table (as summarised) and the blog list only the three fields above, yet the blog's own example code fails the call on a non-zero `return_code` and prints `return_msg`, so error bodies do carry the envelope | [C:6] |
| `return_msg` | String | for example `정상적으로 처리되었습니다` | [C:6]; the exact success text was not found by search [R] |

Example (field names per the tags above; `return_code`, `return_msg` and the casing of `bearer` are recall)

```json
{ "grant_type": "client_credentials", "appkey": "AxserEsdcredca.....", "secretkey": "SEefdcwcforehDre2fdvc...." }
```
```json
{
  "expires_dt": "20241107083713",
  "token_type": "bearer",
  "token": "WQJCwyqInphKnR3bSRtB9NE1lv...",
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Parsing rule (design, satisfies both sides of [C:6]): require `token` and `expires_dt`; treat
`token_type`, `return_code`, `return_msg` as optional; fail when `return_code` is present and not zero,
when `token` is missing or empty, when `expires_dt` does not parse, or when the body is not JSON.
Probe P1 settles the response shape and the header question.

### 2.2 Token lifetime

| Fact | Conf. |
|---|---|
| "접근토큰의 유효기간은 24시간이며, 매 24시간마다 재발급이 필요합니다." | [V:O2]; found only by a search restricted to the official domain |
| The au10001 spec page states no duration; only `expires_dt` is authoritative, so never hard-code 86400 or `24 * 3600`. A project that assumed a duration saw every call fail with 8005 until it read the expiry from the response | [V:A1,G9] |
| Whether expiry is exactly issue time + 24 h or a fixed daily cut-off | UNKNOWN. The official example value `"20241107083713"` is not a round time, which points to issue time + 24 h (inference). Log `expires_dt - now` at the first issue: about +24 h confirms this and the KST reading; a result 9 hours off reveals a UTC reading |
| Whether issuing a new token invalidates the previous one | UNKNOWN; no source found by three researchers, the consolidator and a targeted skeptic search. One blog describes 8005 as "token expired while the cache is still alive" and advises checking whether another place re-issued a token with the same app key [V:A2], which suggests it can |
| Repeated issuance can trigger an account-level 8050 lockout | [V:G3] single third-party source, no official basis; not re-found in the skeptic pass [C:16] |

Rules (design)

- Parse: `datetime.strptime(v, "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo("Asia/Seoul"))`.
- Refresh proactively when less than 10 minutes remain and unconditionally in the pre-market job, so
  expiry never falls inside the session. Keep the reactive path too (section 6.5).
- Exactly one token owner per app key: single process, `asyncio.Lock`, single-flight issue.
- Persist `{token, expires_dt, issued_at, mode}` in SQLite or a 0600 file outside the repository and
  reuse it across restarts. Do not issue a token on every container start.
- Reactive re-issue is compare-and-swap: re-issue only when the token used by the failed request is
  still the current one, then retry that request once.
- Throttle issuance requests (at least 10 minutes apart, measured from the request, not from success).
  On 8050 or 8052, or repeated 8001 / 8002, stop issuing, latch a "blocked" state and alert.
- Never copy a token between machines and never share one app key between a laptop and the VM.

### 2.3 au10002 — 접근토큰폐기 (revoke)

| Item | Value | Conf. |
|---|---|---|
| Method and path | `POST /oauth2/revoke` | [V:D1,A1] |
| Request body | `appkey` (Y), `secretkey` (Y), `token` (Y, the token to revoke) | [V:A1] |
| Response body | `return_code`, `return_msg` only | [V:A1]; success text [R] |

```json
{ "appkey": "AxserEsdcredca.....", "secretkey": "SEefdcwcforehDre2fdvc....", "token": "WQJCwyqInphKnR3bSRtB9NE1lv..." }
```
```json
{ "return_code": 0, "return_msg": "정상적으로 처리되었습니다" }
```

Revoke is not needed in normal operation; the blog's example comment says to call it only when a key
leak is suspected [V:A1]. It invalidates the token named in the body, so every process that uses that
same token string loses it. Whether other tokens issued for the same app key are killed too is UNKNOWN
(no source). Expose it as a manual operator command only; do not call it at shutdown (design).

### 2.4 IP rules

| Fact | Conf. |
|---|---|
| The IP to register is the caller's outbound public IP (VM static IP or NAT gateway IP); a VPS needs the server's public IP registered | [V:A24,B10] |
| Authentication works only from registered IPs (at most 10); an IP change, for example after a router reboot, breaks token issue ("토큰발급에러") until the new IP is added under 계좌 APP Key 관리 | [V:O2,B10] |
| Which code that failure carries | disputed [C:16]: 8050 `지정단말기 인증에 실패했습니다` in two projects [V:G3,G8]; a wikidocs page reads 8050 as designated-terminal authentication (fixed by registering the PC in the portal) and 8052 as `IP 제한` [V:B10]; a blog says 8010 appears when connecting from a place that is not registered [V:A2]. Treat 8010, 8050 and 8052 alike: compare the egress IP with the registered list first |
| HTTP 403 on au10001 for that failure | [V:G3,G8] in the first pass; no skeptic search result mentioned 403. Do not key the diagnosis on the HTTP status |
| 8010: IP mismatch. First-pass reading: the token was issued from a different IP than the one calling, so a token is bound to its issuing IP | meaning [V:A2,G2]; exact wording [R]; the code row above gives the second reading |
| "It worked yesterday, auth error today" is usually a changed public IP | [V:A24,B10] |
| Whether the mock host enforces the IP allow-list | UNKNOWN; assume yes |
| Whether WebSocket LOGIN is IP-checked | UNKNOWN; one project reports 8050 / 805004 on LOGIN [V:G12]; assume yes |

The VM therefore needs a static public egress IP registered in the portal before the first run. Show the
detected egress IP on the dashboard next to the registered list (design).

---

## 3. Calling convention, value formats and parsing rules

### 3.1 Request

| Item | Value | Conf. |
|---|---|---|
| Method | **POST for every TR**, including pure queries | [V:A23,D1]; the universal "every TR" was not restated in the skeptic pass (that search was refused) |
| TR selection | request header `api-id` (for example `ka10001`). The URL only names the category | [V:A23,A17] |
| Body | one flat JSON object; **every business value is a JSON string**, quantities and prices included | [V:B1,A11] |
| Account number | **never sent**. The access token designates the account | [V:A15]; a few third-party tools send `acc_no` anyway [C:31] |
| Idempotency key / client order id | none exists in any request schema | [R] (absence; a targeted skeptic search found no source either way, and the documented kt10000 body has no such field [V:A11]); consequence stated by [V:G2,G16,A27] |

Request headers

| Header | Req | Len | Value | Conf. |
|---|---|---|---|---|
| `content-type` | Y | | `application/json;charset=UTF-8` | [V:D1] |
| `authorization` | Y | 1000 | `Bearer <token>` (token type prefix included) | [V:D1]; length [R]. Not re-checked in the skeptic pass (the search was refused; only `token_type` `"bearer"` was seen) |
| `api-id` | Y | 10 | TR id | [V:D1] |
| `cont-yn` | N | 1 | continuation flag, see 3.4 | [V:D1,A5] |
| `next-key` | N | 50 | continuation key, see 3.4 | [V:D1,A5] |

Header names are lower-case with hyphens. Underscore variants (`cont_yn`, `next_key`) are not recognised
[V:A5].

Literal request (shape [V:D1,A6]; the two paging headers on a first call follow the default of section
3.4, see [C:7])

```http
POST /api/dostk/stkinfo HTTP/1.1
Host: api.kiwoom.com
content-type: application/json;charset=UTF-8
authorization: Bearer WQJCwyqInphKnR3bSRtB9NE1lv...
api-id: ka10001
cont-yn: N
next-key:

{"stk_cd": "005930"}
```

### 3.2 api-id to path map

Calling a TR on the wrong path returns 1504 `해당 URI에서는 지원하는 API ID가 아닙니다` [V:D1], so the
client carries a static map. A path / api-id mismatch can also answer HTTP 200, so `return_code` is
checked on every response [V:A10].

| Path | TRs | Conf. |
|---|---|---|
| `/oauth2/token` | au10001 | [V:O3] |
| `/oauth2/revoke` | au10002 | [V:D1,A1] |
| `/api/dostk/stkinfo` | ka10001, ka10099, ka10100 | [V:A6,A9] |
| `/api/dostk/stkinfo` | ka10095 (관심종목정보, multi-symbol snapshot) | [R] |
| `/api/dostk/mrkcond` | ka10004 | [V:A7] |
| `/api/dostk/mrkcond` | ka10005, ka10006, ka10007, ka10086 | [R] |
| `/api/dostk/chart` | ka10079 tick, ka10080 minute, ka10081 day, ka10082 week, ka10083 month, ka10094 year | [V:A8] |
| `/api/dostk/rkinfo` | ka10027, ka10030, ka10031, ka10032 (and the ka10020 to ka10032 band) | [V:A10] |
| `/api/dostk/rkinfo` | ka10023 | [R] |
| `/api/dostk/ordr` | kt10000 buy, kt10001 sell, kt10002 modify, kt10003 cancel | [V:A11,A12,D1,G24]; the dissent was downgraded in the skeptic pass [C:36] |
| `/api/dostk/crdordr` | kt10006 to kt10009 (credit orders: modify kt10008, cancel kt10009; never sent) | [V:D1,G1,A11] |
| `/api/dostk/acnt` | kt00001, kt00018, ka10075, ka10076, kt00007, kt00009, ka10074, ka10072, ka10073, ka10077 | [V:A14,A15,A16,A17,A18] |
| `/api/dostk/acnt` | kt00004, ka00001 | [V:B1,G4] |
| `/api/dostk/acnt` | ka10085 | [V:B9] (a third-party tool posts it there) |
| `/api/dostk/acnt` | kt00005, kt00010, kt00011, ka10170, kt00015, kt00016, kt00017 | [R] |
| `/api/dostk/sect` | ka20001, ka20003 | [R] |
| `/api/dostk/frgnistt` | ka10008, ka10131 | [R] |
| `/api/dostk/shsa`, `/thme`, `/etf`, `/elw`, `/slb` | short selling, theme, ETF, ELW, stock lending | [R] |
| `/api/dostk/websocket` (port 10000) | real-time and condition search | [V:A19,A22] |

Removed TRs: `ka10087` (시간외단일가요청) and `ka10098` were deleted on 2026-09-12 [V:A13]. Do not map them,
even though the official example material still ships examples for them [V:A13].

### 3.3 Response

| Item | Value | Conf. |
|---|---|---|
| Body shape | flat JSON object: TR fields at the top level next to the envelope. No `data` / `output` wrapper | [V:B2,A15] |
| `return_code` | `0` = success, anything else = error ("정상:0 나머지:에러") | [V:D1,A2] |
| `return_code` type | a JSON number, or the string `"0"` / `"0000"`: "정수 0 으로도, 문자열 "0" 이나 "0000" 으로도 내려보냅니다"; the official client normalises it (`normalize_return_code`) | [V:A2] ([C:27], resolved) |
| `return_msg` | human text; on errors it embeds the detailed code in brackets, for example `[8005:Token이 유효하지 않습니다]` | [V:A2,G1] |
| `return_code` as a detailed code | the top-level value is usually a lumped category (for example 3), but it can itself be a four-digit code such as 8005 | [V:A2] |
| HTTP status on business errors | usually **200**. Checking the status alone misses them | [V:A2,A11] |
| List TRs | exactly one named array of objects per TR (names in section 4); all values strings | [V:A8,A15,A16] |
| Response headers | `cont-yn`, `next-key` | [V:A5,A8] |
| Response header `api-id` | echo of the TR id | [R] |

### 3.4 Continuation (paging)

| Step | Rule | Conf. |
|---|---|---|
| First request | send `cont-yn: N` with an empty `next-key` (the default); the alternative is to send neither header. Never send `cont-yn: Y` with an empty key | [C:7] |
| Read the cursor | from the **response headers** `cont-yn` and `next-key`, never from the body | [V:A5,A8] |
| Next request | same URL, same `api-id`, **same body**, plus `cont-yn: Y` and `next-key: <value received>` | [V:A5,A8] |
| Stop | when response `cont-yn` is not `Y` | [V:A5] |
| Rate limit | every page counts against the limit of that api-id | [V:B7,A8] |
| Rows per page | UNKNOWN for every TR | UNKNOWN |

Traps and guards

- `return_code == 0` with fewer rows than expected does not mean "no more data"; look at the headers
  [V:A5].
- Duplicate rows can appear at page boundaries; dedupe on the row key before insert [V:B7].
- Stop when the same `next-key` repeats, when `next-key` is empty, when a page is empty, or at a page
  cap (design; the repeated-key guard is also recommended by [V:B7,A5]).
- Some TRs return `return_code` 0 with a full-length array whose rows are all empty strings (for example
  a same-day chart query before the close). Test the key field of each row for `""` [V:G2].
- Working assumption for [C:7] (design; changed in the skeptic pass): send `cont-yn: N` and an empty
  `next-key` on the first request of every TR, as the blog's paging article, a wrapper's defaults, the
  blog's order example and the recalled official samples do [V:A5,B5,A11]. The config switch
  `paging.first_request_headers = send_n | omit` flips it if the probe shows that `send_n` fails.
  Only the blog's migration article says to send no headers [V:A34]. Never send `cont-yn: Y` with an
  empty key: there is nothing to continue from [V:A5].

### 3.5 Value formats

General rule: every business value is a string; only `return_code` is numeric [V:B1,A17], and even it
can arrive as a string (section 3.3).

| Aspect | Format | Conf. |
|---|---|---|
| Sign prefix | `+` or `-` in front: `"+70000"`, `"-1.23"`, `"-16500"` | [V:A19,G1] |
| Which price fields carry a sign | signed: `ka10001`, minute bars, `ka10078`, real-time field 10 [V:A6,A8,A29,A19]; zero-padded: `kt00018` [V:A15]; daily bars are not guaranteed to be unsigned | [C:8] |
| Meaning of a sign on a price | direction against the previous close, never a negative price | [R] |
| Zero padding | account TRs `kt000xx` return fixed-width zero-padded strings, sign first: `"000000017598258"`, `"-00000000196888"`. For `kt00018` a blog describes "sign-included, 15 digits, zero-filled" | [V:A15]; widths of other TRs [R] |
| Unpadded account values | `ka10075`, `ka10076`, `ka10074`, `ka10085` return unpadded strings | [R] |
| Padding in `kt00007` / `kt00009` | recall shows zero-padded values (`"0000000001"`); a blog shows `"3"`, `"71500"` | [C:25]; the parser accepts both |
| Double sign | `ka10086` investor columns can arrive as `"--714"` | [R] |
| Thousands commas | reported by one source | [V:X0] |
| Empty string `""` | "no value", which is not zero | [V:X0] |
| Rates | decimal string with optional sign: `"-0.24"`, `"46.25"`; `kt00018` `prft_rt` / `tot_prft_rt` are two-decimal percentages, so `int()` fails | [V:A19,A15]; [R] |
| Date | `YYYYMMDD` | [V:A8] |
| Time | `HHMMSS`; `kt00007` / `kt00009` rows may use `HH:MM:SS` | `HHMMSS` [V:A19]; colon form [R] |
| Date-time | 14 digits `YYYYMMDDHHMMSS` (`expires_dt`, chart `cntr_tm`) | [V:A1,A8] |
| Time zone | KST, never marked | [V:G9] for `expires_dt` (one third-party project, not re-confirmed: an assumption until logged, section 2.2); assumed elsewhere [R] |
| Chart row order | newest first | [V:A8] |
| Sign code (`pred_pre_sig`, `pre_sig`, FID 25) | `1` 상한, `2` 상승, `3` 보합, `4` 하한, `5` 하락 | [R] |
| Amount units | `trde_prica` in daily chart rows is in 백만원 (million KRW) | [V:A8]; other amount fields [R] |
| Keys starting with a digit | `250hgst`, `100stk_ord_alow_amt` and similar exist | [V:A6,A14] |
| Scaled values | index and sector TRs (`ka20006`, `ka10051`) return values scaled by 100, positive values with `+`. Not used in v1 | [V:X0] (skeptic-pass summary, page not recorded) |

### 3.6 Stock code formats

| Form | Meaning | Conf. |
|---|---|---|
| `039490` | KRX, plain 6 characters | [V:O3] |
| `039490_NX` | NXT | [V:O3] |
| `039490_AL` | labelled `SOR` in the spec's `stk_cd` description ("KRX: 039490, NXT: 039490_NX, SOR: 039490_AL") and shown as 통합 elsewhere. In this file `_AL` means the consolidated KRX + NXT view of a quote or query; it is never an order-routing instruction | [V:O3,A11,A9] |
| `A005930` | one-character prefix + 6-character code in `kt00018` holdings rows; stocks get `A` | [V:A15] |
| `J...`, `Q...` | prefix `J` for ELW and `Q` for ETN in the same lists (`A` 주식 / `J` ELW / `Q` ETN); the field is declared String(12) | [V:A15]; length [R] |
| alphanumeric codes | letters can appear inside the 6-character code; stripping non-digits breaks lookups | [V:G17] |

Rules

- Quote TRs choose the venue through the `stk_cd` suffix [V:G1]; for `ka10004` a `stex_tp` parameter is
  reportedly ignored and only the suffix counts [V:X0].
- Order TRs choose the venue through the body field `dmst_stex_tp` (`KRX`, `NXT`, `SOR`) and take the
  plain code in every example found [V:A11,A12,A25]; that a prefixed or suffixed code is refused in
  an order body is [R].
- A response to an `_AL` / `_NX` request returns `stk_cd` with the suffix. Matching on the bare code
  then silently drops rows [V:G2,G21].
- Which account TRs prefix the code: `kt00018` [V:A15]; `kt00004`, `kt00007`, `kt00009`, `ka10077` [R];
  `ka10075`, `ka10076`, `ka10085` return the bare code [R].
- `ka10100` accepts only the plain 6-character code [V:A9]. Declared lengths per the blog's quotes of
  the spec: 20 on chart and order TRs, 6 on `ka10100` [V:A11,A9]. Spec examples reportedly return
  suffixed codes only for `ka10039` and `ka10051` [V:X0].
- v1 uses plain KRX codes everywhere and normalises every code read from a response (design).

### 3.7 Reference parsers (design; copy these, do not re-invent per TR)

```python
import re
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
_NUM = re.compile(r"^([+-]*)([0-9][0-9,]*(?:\.[0-9]+)?)$")
_CODE = re.compile(r"^([AJQ])?([0-9A-Z]{6})(?:_(NX|AL))?$")
_GW_CODE = re.compile(r"\[(\d{4})(?::|\])")                 # [8005:...]  [1700:...]  [2000](...)
_BIZ_CODE = re.compile(r"\(([A-Z]{0,2}\d{4,6}):([^)]*)\)")  # (RC4058:...)  (571489:...)
_WS_CODE = re.compile(r"CODE=(\d{4,6})")                    # WebSocket variant: 'CODE=8005' [V:A2]


def kw_decimal(raw: object) -> Decimal | None:
    """Signed number. None / '' / unparsable -> None (caller logs the raw value).
    Handles '+600', '-00000000196888', '--714', '+0', '00071800', '1,234', '-0.24'."""
    if raw is None:
        return None
    t = str(raw).strip()
    if t == "":
        return None
    m = _NUM.match(t)
    if not m:
        return None
    value = Decimal(m.group(2).replace(",", ""))
    return -value if "-" in m.group(1) else value


def kw_price(raw: object) -> Decimal | None:
    """Price. The sign is a direction marker, so take abs(). 0 -> None (no quote)."""
    v = kw_decimal(raw)
    if v is None:
        return None
    v = abs(v)
    return v if v != 0 else None


def kw_qty(raw: object) -> int | None:
    """Quantity. abs() because real-time FID 15 carries the trade side in its sign."""
    v = kw_decimal(raw)
    return None if v is None else int(abs(v))


def norm_code(raw: str) -> tuple[str, str | None]:
    """'A005930' -> ('005930', None); '005930_AL' -> ('005930', 'AL'). Raises on anything else."""
    m = _CODE.match(raw.strip().upper())
    if not m:
        raise ValueError(f"unrecognised stock code: {raw!r}")
    return m.group(2), m.group(3)


def kw_time(raw: str, trade_date: str | None = None) -> datetime | None:
    """14 digits -> datetime; 8 digits -> date at 00:00; 6 digits or HH:MM:SS -> time on trade_date."""
    t = (raw or "").strip().replace(":", "")
    if len(t) == 14:
        return datetime.strptime(t, "%Y%m%d%H%M%S").replace(tzinfo=KST)
    if len(t) == 8:
        return datetime.strptime(t, "%Y%m%d").replace(tzinfo=KST)
    if len(t) == 6 and trade_date:
        return datetime.strptime(trade_date + t, "%Y%m%d%H%M%S").replace(tzinfo=KST)
    return None


def kw_return_code(body: dict) -> int | None:
    """0, '0', '0000' -> 0. Missing or unparsable -> None (treat as failure except on au10001)."""
    rc = body.get("return_code")
    try:
        return int(str(rc).strip())
    except (TypeError, ValueError):
        return None


def kw_error_codes(return_msg: str) -> tuple[str | None, str | None]:
    """('8005', None) for '[8005:...]'; ('2000', 'RC4058') for '[2000](RC4058:...)'."""
    gw = _GW_CODE.search(return_msg or "") or _WS_CODE.search(return_msg or "")
    biz = _BIZ_CODE.search(return_msg or "")
    return (gw.group(1) if gw else None, biz.group(1) if biz else None)


def kw_detail_code(body: dict) -> str | None:
    """Detailed gateway code of a response body: the bracket code in return_msg first, otherwise a
    top-level return_code that is itself four digits (the official client also reads
    return_code == 8005 as the token signal [V:A2])."""
    gw, _ = kw_error_codes(str(body.get("return_msg") or ""))
    if gw:
        return gw
    rc = kw_return_code(body)
    return str(rc) if rc is not None and 1000 <= rc <= 9999 else None
```

### 3.8 Modelling rules (design)

- Wire models: every field `str | None`, `model_config = ConfigDict(extra="allow", populate_by_name=True)`.
  Convert to domain types in a second step so one bad field never rejects a whole response.
- Keys that start with a digit need aliases: `Field(alias="100stk_ord_alow_amt")`.
- List key fallback: look up the documented key first; if it is absent, use the first top-level array
  whose items contain the expected key field (`stk_cd`, `ord_no`, `dt`, ...), and log a warning.
- Accept alias pairs where the notes disagree, primary name first: `cntr_pric | cntr_uv` (`ka10076`;
  the order is reversed on `kt00009`), `orig_ord_no | ori_ord`, `base_orig_ord_no | orig_ord_no`
  (modify and cancel responses), `oso_qty | ord_remnq`, `pur_pric | avg_prc | buy_uv`,
  `ord_pric | ord_uv`.
- Enumerations (venue text, order state text, session codes) are parsed into "known value or raw
  string"; an unknown value is kept and logged, never an exception.
- Same-named request fields have different code sets per TR (`stex_tp`, `mrkt_tp`, `qry_tp`,
  `trde_tp`; section 7.2 item 8). Model one enum per TR: a shared enum would silently send the wrong
  venue or filter.
- Store raw request body, raw response body, HTTP status, `return_code`, `return_msg` for every order TR
  call and for every failed query in SQLite; classify at read time so the tables in section 6 can be
  corrected after probing.

---

## 4. TR catalogue

### 4.0 Conventions for this section

- Every TR is `POST` with the headers of section 3.1 and the envelope of section 3.3 (`return_code`,
  `return_msg`); the envelope is not repeated in the field tables.
- All request values are strings. "Req" (Y/N) and field lengths are [R] unless the row says otherwise.
- **Examples are illustrative.** Key names carry the confidence of the tables above them; the values
  are invented or recalled. Never use them as test fixtures; capture real responses with the probe
  (section 8.6) and pin those.
- "Rate (prod)" is the limiter class to configure (section 6.1). Mock is always 1 call/s per api-id
  [V:O1].
- TR names in Korean are [R] unless tagged; they do not affect the wire format.

Catalogue index

| api-id | Name | Path | List key | Section | Conf. (path; list key) |
|---|---|---|---|---|---|
| au10001 | 접근토큰 발급 | `/oauth2/token` | none | 4.1 | path [V:O3] |
| au10002 | 접근토큰폐기 | `/oauth2/revoke` | none | 4.2 | path [V:D1,A1] |
| ka10001 | 주식기본정보요청 | `/api/dostk/stkinfo` | none (flat) | 4.3 | path [V:A6]; flat shape [R] |
| ka10004 | 주식호가요청 | `/api/dostk/mrkcond` | none (flat) | 4.4 | path [V:A7]; flat shape [R] |
| ka10080 | 주식분봉차트조회요청 | `/api/dostk/chart` | `stk_min_pole_chart_qry` | 4.5 | path and key [V:A8] |
| ka10081 | 주식일봉차트조회요청 | `/api/dostk/chart` | `stk_dt_pole_chart_qry` | 4.6 | path and key [V:A8] |
| ka10099 | 종목정보 리스트 | `/api/dostk/stkinfo` | `list` | 4.7 | path [V:A9]; key [R] |
| ka10100 | 종목정보 조회 | `/api/dostk/stkinfo` | none (flat) | 4.8 | path [V:A9]; flat shape [R] |
| ka10027 | 전일대비등락률상위요청 | `/api/dostk/rkinfo` | `pred_pre_flu_rt_upper` | 4.9 | path [V:A10]; key [R] |
| ka10030 | 당일거래량상위요청 | `/api/dostk/rkinfo` | `tdy_trde_qty_upper` | 4.10 | path [V:A10]; key [R] |
| ka10032 | 거래대금상위요청 | `/api/dostk/rkinfo` | `trde_prica_upper` | 4.11 | path [V:A10]; key [R] |
| kt10000 | 주식 매수주문 | `/api/dostk/ordr` | none | 4.12 | path [V:A11,D1] |
| kt10001 | 주식 매도주문 | `/api/dostk/ordr` | none | 4.12 | path [V:A11,D1] |
| kt10002 | 주식 정정주문 | `/api/dostk/ordr` | none | 4.13 | path [V:A12,D1] |
| kt10003 | 주식 취소주문 | `/api/dostk/ordr` | none | 4.14 | path [V:A12,D1] |
| kt00001 | 예수금상세현황요청 | `/api/dostk/acnt` | `stk_entr_prst` (per currency) | 4.16 | path [V:A14]; key [R] |
| kt00004 | 계좌평가현황요청 | `/api/dostk/acnt` | `stk_acnt_evlt_prst` | 4.17 | path [V:B1,G4]; key [R] |
| kt00018 | 계좌평가잔고내역요청 | `/api/dostk/acnt` | `acnt_evlt_remn_indv_tot` | 4.18 | path and key [V:A15] |
| ka10075 | 미체결요청 | `/api/dostk/acnt` | `oso` | 4.19 | path [V:D1,A16]; key [V:A16] |
| ka10076 | 체결요청 | `/api/dostk/acnt` | `cntr` | 4.20 | path [V:A16,A17]; key [V:A16] |
| kt00007 | 계좌별주문체결내역상세요청 | `/api/dostk/acnt` | `acnt_ord_cntr_prps_dtl` | 4.21 | path [V:A17]; key [R] |
| kt00009 | 계좌별주문체결현황요청 | `/api/dostk/acnt` | `acnt_ord_cntr_prst_array` | 4.22 | path [V:A17]; key [R] |
| ka10074 | 일자별실현손익요청 | `/api/dostk/acnt` | `dt_rlzt_pl` | 4.23 | path and key [V:A18] |
| ka10085 | 계좌수익률요청 | `/api/dostk/acnt` | `acnt_prft_rt` | 4.24 | path [V:B9]; key [R] |

List-key confidence: `stk_min_pole_chart_qry`, `stk_dt_pole_chart_qry` [V:A8]; `acnt_evlt_remn_indv_tot`
[V:A15]; `oso`, `cntr` [V:A16]; `dt_rlzt_pl` [V:A18]; every other list key in the table is [R].
Searches for the three ranking keys and for the four account keys (`stk_acnt_evlt_prst`,
`acnt_ord_cntr_prps_dtl`, `acnt_ord_cntr_prst_array`, `acnt_prft_rt`) found no page that contains any
of them, in the consolidator's pass and again in the skeptic pass.

### 4.1 au10001 — 접근토큰 발급

Full description in section 2.1. Path `/oauth2/token` [V:O3]. Request `grant_type`, `appkey`,
`secretkey` [V:O3,A1]. Response `token`, `token_type`, `expires_dt` [V:O3,A1]; `return_code`,
`return_msg` [C:6]. No paging. Rate: 5/s nominal [V:G4]; self-imposed limit one issuance request per
10 minutes (design).

### 4.2 au10002 — 접근토큰폐기

Full description in section 2.3. Path `/oauth2/revoke` [V:D1,A1]. Request `appkey`, `secretkey`, `token`
[V:A1]. Response envelope only [V:A1]. Operator command only (design).

### 4.3 ka10001 — 주식기본정보요청 (basic info and current price)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/stkinfo` | [V:A6] |
| Response shape | flat object, no list; "47 fields" in total, which fits 45 business keys plus the envelope; all values are strings, with signs | count and strings [V:A6]; the 45-key list [R] |
| Paging | none | [R] |
| Rate (prod) | configure 3/s; membership of the reduced group is UNKNOWN | [C:5] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `stk_cd` 종목코드 | Y | `005930`, `005930_NX`, `005930_AL` (String 20) | field [R]; code forms [V:O3] |

Response fields

| Field(s) | Korean | Notes | Conf. |
|---|---|---|---|
| `stk_cd`, `stk_nm` | 종목코드, 종목명 | `stk_cd` echoes the request including a suffix | [R] |
| `cur_prc` | 현재가 | sign-prefixed | name [V:A6]; directional values carry `+` / `-` in this TR [V:A6]; [C:8] |
| `pre_sig` | 대비기호 | `1`..`5` (3.5). Note the name: `pre_sig` here, `pred_pre_sig` elsewhere | [R] |
| `pred_pre`, `flu_rt` | 전일대비, 등락율(%) | signed | key names [R]; "등락율 and 전일대비 carry a sign" [V:A6] |
| `trde_qty`, `trde_pre` | 거래량 (cumulative today), 거래대비(%) | | [R] for this TR; `trde_qty` is a confirmed key name in the chart TRs only [V:A8] |
| `open_pric`, `high_pric`, `low_pric` | 시가, 고가, 저가 | signed in recall | [R] for this TR (the same names are confirmed in `ka10081` [V:A8]); sign [C:8] |
| `upl_pric` | **상한가** (today's upper limit) | | [V:A6] |
| `lst_pric` | **하한가** (today's lower limit). Not "last price" | | [V:A6] |
| `base_pric` | 기준가 | unsigned | [V:A6] |
| `exp_cntr_pric`, `exp_cntr_qty` | 예상체결가, 예상체결수량 | auction phases | [R] |
| `250hgst`, `250lwst` | 250일 최고, 최저 | keys start with a digit | [V:A6] |
| `250hgst_pric_dt`, `250hgst_pric_pre_rt`, `250lwst_pric_dt`, `250lwst_pric_pre_rt` | 250최고가일, 대비율, 250최저가일, 대비율 | dates `YYYYMMDD` | names [V:A6]; formats [R] |
| `oyr_hgst`, `oyr_lwst` | 연중최고, 연중최저 | | [R] |
| `mac`, `mac_wght`, `for_exh_rt`, `repl_pric`, `crd_rt` | 시가총액, 시가총액비중, 외인소진률, 대용가, 신용비율 | `mac` unit 억원 is a weak recall | [R] |
| `setl_mm`, `fav`, `fav_unit`, `cap`, `flo_stk`, `dstr_stk`, `dstr_rt` | 결산월, 액면가, 액면가단위, 자본금, 상장주식, 유통주식, 유통비율 | units 억원 / 천주 are weak recall; do not size with them | [R] |
| `per`, `eps`, `roe`, `pbr`, `ev`, `bps`, `sale_amt`, `bus_pro`, `cup_nga` | PER, EPS, ROE, PBR, EV, BPS, 매출액, 영업이익, 당기순이익 | vendor data, may be `""` | [R] |

Not in this TR: bid/ask, trading value, tick size, halt or warning flags, market segment [R]. Take
halt and warning status from `ka10099` / `ka10100`, bid/ask from `ka10004` or WebSocket `0D`.

A targeted skeptic search found no page that gives the meaning or format of `pred_pre`, `flu_rt`,
`trde_qty`, `open_pric`, `high_pric`, `low_pric` for this TR. They stay [R] until probe P4 (checklist
item in section 9.2).

Example (illustrative values)

```json
{ "stk_cd": "005930" }
```
```json
{
  "stk_cd": "005930", "stk_nm": "삼성전자", "setl_mm": "12", "fav": "100", "fav_unit": "원",
  "cap": "7780", "flo_stk": "5919638", "dstr_stk": "4480000", "dstr_rt": "75.68",
  "mac": "4250299", "mac_wght": "", "for_exh_rt": "+50.12", "repl_pric": "50260", "crd_rt": "+0.08",
  "per": "14.21", "eps": "5053", "roe": "9.0", "pbr": "1.24", "ev": "5.32", "bps": "57930",
  "sale_amt": "3008709", "bus_pro": "327260", "cup_nga": "344514",
  "oyr_hgst": "+88800", "oyr_lwst": "-49900",
  "250hgst": "+88800", "250lwst": "-49900",
  "250hgst_pric_dt": "20260710", "250hgst_pric_pre_rt": "-19.14",
  "250lwst_pric_dt": "20260115", "250lwst_pric_pre_rt": "+43.89",
  "open_pric": "+71900", "high_pric": "+72300", "low_pric": "-71500",
  "upl_pric": "+93300", "lst_pric": "-50300", "base_pric": "71800",
  "exp_cntr_pric": "+71900", "exp_cntr_qty": "512345",
  "cur_prc": "+71800", "pre_sig": "3", "pred_pre": "0", "flu_rt": "0.00",
  "trde_qty": "9263135", "trde_pre": "-35.20",
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

Use (design): `upl_pric` / `lst_pric` after `kw_price` are the daily price band for order validation.
An unknown or delisted code is expected to fail with 1902 [V:D1].

### 4.4 ka10004 — 주식호가요청 (10-level order book snapshot)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/mrkcond` | [V:A7] |
| Request | `stk_cd` only | [V:A7] |
| Response shape | flat object of about 70 keys, no list | [R] |
| Rate (prod) | 3/s (named in a project's list of TRs reduced on 2026-12-09) | [V:G4] |

Response fields (`n` = 2..10)

| Field | Korean | Conf. |
|---|---|---|
| `bid_req_base_tm` | 호가잔량기준시간 `HHMMSS`; first field of the response | [V:A7] |
| `sel_fpr_bid`, `sel_fpr_req` | 매도최우선호가, 매도최우선잔량 (best ask price, size) | [V:A7] |
| `buy_fpr_bid`, `buy_fpr_req` | 매수최우선호가, 매수최우선잔량 (best bid price, size) | `buy_fpr_bid` [V:A7]; `buy_fpr_req` [R] (by symmetry) |
| `sel_1th_pre_req_pre`, `buy_1th_pre_req_pre` | level-1 size change (the ordinal is kept here although level-1 price and size use `fpr`) | `sel_1th_pre_req_pre` [V:A7]; buy side [R] |
| `sel_{n}th_pre_bid`, `sel_{n}th_pre_req`, `sel_{n}th_pre_req_pre` | 매도 n차선 호가, 잔량, 잔량대비 | `sel_2th_pre_bid` to `sel_10th_pre_bid` [V:A7] (`2th`, `3th`, not 2nd / 3rd); the `_req` and `_req_pre` suffixes [R] |
| `buy_{n}th_pre_bid`, `buy_{n}th_pre_req`, `buy_{n}th_pre_req_pre` | 매수 n차선 호가, 잔량, 잔량대비 | [R] (by symmetry with the sell side) |
| `tot_sel_req`, `tot_sel_req_jub_pre`, `tot_buy_req`, `tot_buy_req_jub_pre` | 총매도잔량, 직전대비, 총매수잔량, 직전대비 | [R] |
| `ovt_sel_req`, `ovt_sel_req_pre`, `ovt_buy_req`, `ovt_buy_req_pre` | 시간외 매도/매수 잔량과 대비 | [R] |

Sourced after the skeptic pass [V:A7]: level 1 uses `fpr` (`sel_fpr_bid`, `sel_fpr_req`,
`buy_fpr_bid`), levels 2 to 10 use the `sel_2th_pre_bid` style up to `sel_10th_pre_bid`, and the
level-1 size-change field keeps the ordinal (`sel_1th_pre_req_pre`). In the official example the ask
side is listed from level 10 down to 1 and the bid side from 1 to 10, so never read levels by
position. Still [R]: `buy_fpr_req`, the buy-side level keys (by symmetry), the `tot_*` and `ovt_*`
keys, and the signs on prices, which `kw_price` handles.

```json
{ "stk_cd": "005930" }
```
```json
{
  "bid_req_base_tm": "101530",
  "sel_10th_pre_req_pre": "0", "sel_10th_pre_req": "45120", "sel_10th_pre_bid": "+72700",
  "sel_2th_pre_req_pre": "-1200", "sel_2th_pre_req": "88340", "sel_2th_pre_bid": "+71900",
  "sel_1th_pre_req_pre": "+540", "sel_fpr_req": "120455", "sel_fpr_bid": "+71800",
  "buy_fpr_bid": "-71700", "buy_fpr_req": "98112", "buy_1th_pre_req_pre": "-210",
  "buy_2th_pre_bid": "-71600", "buy_2th_pre_req": "143020", "buy_2th_pre_req_pre": "0",
  "buy_10th_pre_bid": "-70800", "buy_10th_pre_req": "20310", "buy_10th_pre_req_pre": "0",
  "tot_sel_req_jub_pre": "-1560", "tot_sel_req": "845120",
  "tot_buy_req": "912340", "tot_buy_req_jub_pre": "+830",
  "ovt_sel_req_pre": "0", "ovt_sel_req": "0", "ovt_buy_req": "0", "ovt_buy_req_pre": "0",
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```
(levels 3 to 9 omitted from the example)

```python
def level_keys(side: str, n: int) -> tuple[str, str]:      # side in {"sel", "buy"}
    if n == 1:
        return f"{side}_fpr_bid", f"{side}_fpr_req"
    return f"{side}_{n}th_pre_bid", f"{side}_{n}th_pre_req"
```

Use (design): pre-order snapshot and fallback only; intraday monitoring uses WebSocket `0D`. Skip levels
whose price parses to none. Bursts return 429 [V:A7].

### 4.5 ka10080 — 주식분봉차트조회요청 (minute bars)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/chart` (shared by all chart TRs; the api-id selects the bar type) | [V:A8] |
| List key | `stk_min_pole_chart_qry`; top level also carries `stk_cd` | key [V:A8]; top-level `stk_cd` [R] |
| Order / paging | newest first; continuation walks into the past | [V:A8] |
| Rate (prod) | 3/s since the 2026-12-09 notice | [V:G4] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `stk_cd` 종목코드 | Y | plain or suffixed code | [R] |
| `tic_scope` 틱범위 | Y | `1`, `3`, `5`, `10`, `15`, `30`, `45`, `60` (minutes). Do not reuse this set for ticks: `ka10079` accepts only `1`, `3`, `5`, `10`, `30` and counts ticks | [V:A8] (the blog says it was checked against the official Postman collection) |
| `upd_stkpc_tp` 수정주가구분 | Y | `0`, `1` (`1` = adjusted) | [R] for this TR; values [V:A8] for the daily TR |
| `base_dt` 기준일자 | N? | weak memory that a later revision added it. **Do not send** until confirmed | [R] |

Row fields

| Field | Korean | Format | Conf. |
|---|---|---|---|
| `cntr_tm` | 체결시간 | `YYYYMMDDHHMMSS`, for example `"20250917132000"` | [V:A8] |
| `cur_prc` | 현재가 = bar close | signed against the previous close (`"-78800"`) | name [R]; "minute rows carry signs on price fields" [V:A8] |
| `open_pric`, `high_pric`, `low_pric` | 시가, 고가, 저가 | signed | [R]; sign [V:A8] |
| `trde_qty` | 거래량 of the bar | unsigned | [R] |
| `acc_trde_qty` | 누적거래량 of the day | | [R] |
| `pred_pre`, `pred_pre_sig` | 전일대비, 기호 | | [R] |
| `upd_stkpc_tp`, `upd_rt`, `bic_inds_tp`, `sm_inds_tp`, `stk_infr`, `upd_stkpc_event`, `pred_close_pric` | tail of older spec revisions, mostly empty | model as optional | [R] |

```json
{ "stk_cd": "005930", "tic_scope": "5", "upd_stkpc_tp": "1" }
```
```json
{
  "stk_cd": "005930",
  "stk_min_pole_chart_qry": [
    { "cur_prc": "-78800", "trde_qty": "7913", "cntr_tm": "20250917132000", "open_pric": "-78850",
      "high_pric": "-78900", "low_pric": "-78800", "acc_trde_qty": "14947571", "pred_pre": "-600", "pred_pre_sig": "5" },
    { "cur_prc": "-78900", "trde_qty": "17524", "cntr_tm": "20250917131900", "open_pric": "-78900",
      "high_pric": "-78900", "low_pric": "-78800", "acc_trde_qty": "14939658", "pred_pre": "-500", "pred_pre_sig": "5" }
  ],
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

UNKNOWN and therefore guarded in code (design): whether `cntr_tm` labels the start or the end of a bar,
and whether the newest row is the still-forming bar. Never act on the newest row until its minute has
fully elapsed by our own clock.

### 4.6 ka10081 — 주식일봉차트조회요청 (daily bars)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/chart` | [V:A8] |
| List key | `stk_dt_pole_chart_qry`; top-level `stk_cd` | key [V:A8]; `stk_cd` [R] |
| Rate (prod) | 3/s since the 2026-12-09 notice (this TR is named in it) | [V:G4] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `stk_cd` | Y | plain or suffixed code | [R] |
| `base_dt` 기준일자 | Y | `YYYYMMDD`; the newest bar returned is this date or the last trading day before it | required [V:A8]; semantics [R] |
| `upd_stkpc_tp` 수정주가구분 | Y | `0` raw, `1` adjusted | values [V:A8]; which is which [R] |

Row fields

| Field | Korean | Format | Conf. |
|---|---|---|---|
| `dt` | 일자 | `YYYYMMDD` | [V:A8] |
| `cur_prc` | 현재가 = close of the bar | unsigned in the examples seen, but one summary says the chart spec describes it as a signed number: always `kw_price` | name [V:A8]; sign [C:8] |
| `open_pric`, `high_pric`, `low_pric` | 시가, 고가, 저가 | unsigned in the examples seen; treat as possibly signed | names [V:A8]; sign [C:8] |
| `trde_qty` | 거래량 (shares) | | [V:A8] |
| `trde_prica` | 거래대금 | **백만원** (million KRW); present in daily rows only | [V:A8] |
| `trde_tern_rt` | 거래회전율(%) | signed decimal | name [V:A8]; signed [V:G2] |
| `pred_pre`, `pred_pre_sig` | 전일대비, 기호 | signed; `1`..`5` | [R]; `pred_pre` signed [V:G2] |
| older tail (`upd_rt`, `pred_close_pric`, ...) | as in 4.5 | optional | [R] |

```json
{ "stk_cd": "005930", "base_dt": "20261222", "upd_stkpc_tp": "1" }
```
```json
{
  "stk_cd": "005930",
  "stk_dt_pole_chart_qry": [
    { "cur_prc": "70100", "trde_qty": "9263135", "trde_prica": "648525", "dt": "20250908",
      "open_pric": "69800", "high_pric": "70500", "low_pric": "69600",
      "pred_pre": "+600", "pred_pre_sig": "2", "trde_tern_rt": "+0.16" },
    { "cur_prc": "69500", "trde_qty": "11526724", "trde_prica": "804642", "dt": "20250905",
      "open_pric": "70300", "high_pric": "70400", "low_pric": "69500",
      "pred_pre": "-600", "pred_pre_sig": "5", "trde_tern_rt": "-0.19" }
  ],
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

Rules

- Adjusted prices are only right when `base_dt` lies on or after the corporate-action date and older
  bars are reached by continuation [V:A8]. Always request `base_dt = today`, `upd_stkpc_tp = "1"`; on a
  detected split or rights event re-download the whole history instead of appending (design).
- During the session the first row is today's partial bar [R]. Drop rows with `dt == ""` [V:G2].
- Unit check for `trde_prica`: 9,263,135 shares x about 70,000 KRW is about 648 billion KRW = 648,525
  백만원, consistent with the unit [R example values].
- Weekly, monthly and yearly bars (`ka10082`, `ka10083`, `ka10094`) are not needed: resample daily bars
  locally (design).

### 4.7 ka10099 — 종목정보 리스트 (instrument master)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/stkinfo` | [V:A9] |
| List key | `list` | [R]; the skeptic search for it was refused (budget) |
| Key style | **camelCase**, unlike every other TR | [V:A9] |
| Paging | header-based; KOSPI and KOSDAQ span several pages | [R] |
| Rate (prod) | 5/s as of mid-November 2026 | [V:G4] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `mrkt_tp` 시장구분 | Y | `0` 코스피, `10` 코스닥, `8` ETF | [V:A9] |
| | | `30` K-OTC, `2` 인프라투융자, `3` ELW, `4` 뮤추얼펀드 | [V:A9] |
| | | `50` 코넥스, `5` 신주인수권, `6` 리츠, `9` 하이일드. The spec has 16 non-consecutive values, so this list is incomplete | [R]; count [V:A9]; [C:28] |

Row fields

| Field | Korean | Format | Conf. |
|---|---|---|---|
| `code` | 종목코드 | 6 characters, no prefix, no suffix | name [V:A9]; format [R] |
| `name` | 종목명 | | [V:A9] |
| `listCount` | 상장주식수 | zero-padded integer string, in shares | name [V:A9] (first pass; not restated in the skeptic pass); zero padding [R] |
| `lastPrice` | 전일종가 | a String that has to be converted before use; zero-padded in recall | name and "every item is a String" [V:A9,A6]; zero padding [R] |
| `regDay` | 상장일 | `YYYYMMDD` | [R] |
| `auditInfo` | 감리구분 | text: `정상`, `투자주의`, `투자경고`, `투자위험`, `투자주의환기종목` | [R] |
| `state` | 종목상태 | free text, several flags joined by a vertical bar (see the example below: 증거금20%, 담보대출, 신용가능); values such as `관리종목`, `거래정지`, `증거금100%` | [R] |
| `marketCode`, `marketName` | 시장구분코드, 시장명 | `"0"` / `"10"`; `거래소` / `코스닥` | [R] |
| `upName`, `upSizeName`, `companyClassName` | 업종명, 회사크기분류, 회사분류 | | [R] |
| `orderWarning` | 투자유의종목여부 | `0` 해당없음, `2` 정리매매, `3` 단기과열, `4` 투자위험, `5` 투자경고, `1` ETF투자주의요망 | the field marks 투자유의 instruments and a code table exists [V:A9]; the code meanings [R] |
| `nxtEnable` | NXT가능여부 | `Y` when tradable on NXT, else `N` or empty | name [V:A9]; values [R] |

```json
{ "mrkt_tp": "0" }
```
```json
{
  "return_msg": "정상적으로 처리되었습니다", "return_code": 0,
  "list": [
    { "code": "005930", "name": "삼성전자", "listCount": "0000005919637922", "auditInfo": "정상",
      "regDay": "19750611", "lastPrice": "00071800", "state": "증거금20%|담보대출|신용가능",
      "marketCode": "0", "marketName": "거래소", "upName": "전기전자", "upSizeName": "대형주",
      "companyClassName": "", "orderWarning": "0", "nxtEnable": "Y" }
  ]
}
```

Use (design): refresh once per day in the pre-market loop (`mrkt_tp` `0` and `10`, all pages) and cache
in SQLite. Universe exclusion uses substring tests, never equality: `auditInfo != "정상"`,
`orderWarning != "0"`, `state` containing `관리종목`, `거래정지`, `정리매매`, `투자유의`, `불성실` or
`증거금100%`. Because the flag texts are [R], an instrument whose flags cannot be parsed is excluded, not
included. `mrkt_tp = "0"` very likely includes ETFs, ETNs, preferred shares and SPACs [R]; subtract the
`mrkt_tp = "8"` list or filter by name.

### 4.8 ka10100 — 종목정보 조회 (single instrument)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/stkinfo` | [V:A9] |
| Request | `stk_cd` (Y), plain 6 characters, exactly one instrument; suffixed codes are not accepted | [V:A9] |
| Response | one flat object with the same camelCase keys as a `ka10099` row (`code`, `name`, `listCount`, `auditInfo`, `regDay`, `lastPrice`, `state`, `marketCode`, `marketName`, `upName`, `upSizeName`, `companyClassName`, `orderWarning`, `nxtEnable`) | camelCase [V:A9]; exact key set [R] |
| Rate (prod) | configure 3/s; UNKNOWN | [C:5] |

```json
{ "stk_cd": "005930" }
```
```json
{
  "code": "005930", "name": "삼성전자", "listCount": "0000005919637922", "auditInfo": "정상",
  "regDay": "19750611", "lastPrice": "00071800", "state": "증거금20%|담보대출|신용가능",
  "marketCode": "0", "marketName": "거래소", "upName": "전기전자", "upSizeName": "대형주",
  "companyClassName": "", "orderWarning": "0", "nxtEnable": "Y",
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

Use (design): pre-order safety check of one symbol (halt, warning, liquidation trading).

### 4.9 ka10027 — 전일대비등락률상위요청 (top movers)

Common to 4.9 to 4.11

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/rkinfo` | [V:A10] |
| TR names | ka10027 전일대비등락률상위, ka10030 당일거래량상위, ka10032 거래대금상위요청 | [V:A10] |
| Delivery | REST polling only; no WebSocket type exists for rankings. The server recomputes periodically, so fast polling returns identical data | [V:A10] |
| `mrkt_tp` | `000` 전체, `001` 코스피, `101` 코스닥. This code set differs from `ka10099` (`0`, `10`) | the full set is stated for the sibling TR `ka10034` [V:A30]; `000` seen in a sibling example [V:A10]; for these three TRs [R] |
| `stex_tp` | `1` KRX, `2` NXT, `3` 통합. This code set differs from `ka10075` / `ka10076` (`0`, `1`, `2`) | stated for the sibling TR `ka10034`, where every field is required [V:A30]; for these three TRs [R] |
| Returned `stk_cd` | with `stex_tp = "3"` it can carry `_AL`; normalise | [V:G2] |
| Value signs | `cur_prc`, `pred_pre`, `flu_rt` signed | [R]; "all values are strings, with signs" is reported for sibling rkinfo TRs in the same blog series [V:A10] |
| Mock | ka10027 is callable on mock (a mock call was throttled with `유량=1`) | [V:G14] |
| Rate (prod) | configure 3/s; membership UNKNOWN | [C:5] |

List key `pred_pre_flu_rt_upper` [R]. All nine request fields are required [R]. An exact-match skeptic
search for the three ranking list keys found no page; the parser's list-key fallback (section 3.8)
covers a wrong name.

| Request field | Values | Conf. |
|---|---|---|
| `mrkt_tp` 시장구분 | `000`, `001`, `101` | [R] |
| `sort_tp` 정렬구분 | `1` 상승률, `2` 상승폭, `3` 하락률, `4` 하락폭, `5` 보합 | [R] |
| `trde_qty_cnd` 거래량조건 | 4 characters: `0000` 전체, `0010` 만주이상, `0050`, `0100` 10만주이상, `0150`, `0200`, `0300`, `0500`, `1000` 백만주이상 | [R] |
| `stk_cnd` 종목조건 | `0` 전체, `1` 관리종목제외, `3` 우선주제외, `4` 우선주+관리주제외, `5` 증100제외, `6` 증100만, `7` 증40만, `8` 증30만, `9` 증20만, `11` 정리매매제외, `12` 증50만, `13` 증60만, `14` ETF제외, `15` 스팩제외, `16` ETF+ETN제외 | [R] |
| `crd_cnd` 신용조건 | `0` 전체, `1` A군, `2` B군, `3` C군, `4` D군, `7` E군, `9` 신용융자전체 | [R] |
| `updown_incls` 상하한포함 | `0` 불포함, `1` 포함 | [R] |
| `pric_cnd` 가격조건 | `0` 전체, `1` 1천원미만, `2` 1천~2천원, `3` 2천~5천원, `4` 5천~1만원, `5` 1만원이상, `8` 1천원이상, `10` 1만원미만 | [R] |
| `trde_prica_cnd` 거래대금조건 | `0` 전체, `3` 3천만원이상, `5`, `10` 1억원이상, `30`, `50`, `100` 10억원이상, `300`, `500`, `1000`, `3000`, `5000` 500억원이상 | [R] |
| `stex_tp` 거래소구분 | `1`, `2`, `3` | [R] |

Row fields [R]: `stk_cls` 종목분류, `stk_cd`, `stk_nm`, `cur_prc`, `pred_pre_sig`, `pred_pre`, `flu_rt`,
`sel_req` 매도잔량, `buy_req` 매수잔량, `now_trde_qty` 현재거래량, `cntr_str` 체결강도, `cnt` 횟수.

```json
{ "mrkt_tp": "000", "sort_tp": "1", "trde_qty_cnd": "0100", "stk_cnd": "16", "crd_cnd": "0",
  "updown_incls": "0", "pric_cnd": "8", "trde_prica_cnd": "100", "stex_tp": "1" }
```
```json
{
  "pred_pre_flu_rt_upper": [
    { "stk_cls": "0", "stk_cd": "005930", "stk_nm": "삼성전자", "cur_prc": "+74800", "pred_pre_sig": "1",
      "pred_pre": "+17200", "flu_rt": "+29.86", "sel_req": "207", "buy_req": "3820638",
      "now_trde_qty": "446203", "cntr_str": "346.54", "cnt": "4" }
  ],
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

### 4.10 ka10030 — 당일거래량상위요청 (top volume)

List key `tdy_trde_qty_upper` [R].

| Request field | Values | Conf. |
|---|---|---|
| `mrkt_tp` | `000`, `001`, `101` | [R] |
| `sort_tp` 정렬구분 | `1` 거래량, `2` 거래회전율, `3` 거래대금 | [R] |
| `mang_stk_incls` 관리종목포함 | `0` 관리종목 포함, `1` 관리종목 미포함, then the same list as `stk_cnd` in 4.9 from `3` upward | [C:29] |
| `crd_tp` 신용구분 | `0` 전체, `9` 신용융자전체, `1` A군, `2` B군, `3` C군, `4` D군, `8` 신용대주 | [R] |
| `trde_qty_tp` 거래량구분 | `0` 전체, `5` 5천주이상, `10`, `50`, `100`, `200`, `300`, `500`, `1000` 백만주이상 | [R] |
| `pric_tp` 가격구분 | `0` 전체, `1` 1천원미만, `2` 1천원이상, `3` 1천~2천원, `4` 2천~5천원, `5` 5천원이상, `6` 5천~1만원, `10` 1만원미만, `7` 1만원이상, `8` 5만원이상, `9` 10만원이상 | [R] |
| `trde_prica_tp` 거래대금구분 | `0` 전체, `1` 1천만원이상, `3`, `4` 5천만원이상, `10` 1억원이상, `30`, `50`, `100`, `300`, `500`, `1000`, `3000`, `5000` | [R] |
| `mrkt_open_tp` 장운영구분 | `0` 전체, `1` 장중, `2` 장전시간외, `3` 장후시간외 | [R] |
| `stex_tp` | `1`, `2`, `3` | [R] |

Row fields [R]: `stk_cd`, `stk_nm`, `cur_prc`, `pred_pre_sig`, `pred_pre`, `flu_rt`, `trde_qty`,
`pred_rt` 전일비, `trde_tern_rt` 거래회전율, `trde_amt` 거래금액 (this TR says `trde_amt`, not
`trde_prica`), then per-session blocks `opmr_trde_qty` / `opmr_pred_rt` / `opmr_trde_rt` /
`opmr_trde_amt` (장중), `af_mkrt_*` (장후), `bf_mkrt_*` (장전) with the same four suffixes.

```json
{ "mrkt_tp": "000", "sort_tp": "1", "mang_stk_incls": "0", "crd_tp": "0", "trde_qty_tp": "0",
  "pric_tp": "0", "trde_prica_tp": "0", "mrkt_open_tp": "0", "stex_tp": "1" }
```
```json
{
  "tdy_trde_qty_upper": [
    { "stk_cd": "005930", "stk_nm": "삼성전자", "cur_prc": "-71700", "pred_pre_sig": "5", "pred_pre": "-100",
      "flu_rt": "-0.14", "trde_qty": "9263135", "pred_rt": "-35.20", "trde_tern_rt": "0.16", "trde_amt": "664512",
      "opmr_trde_qty": "9100120", "opmr_pred_rt": "-35.80", "opmr_trde_rt": "+0.15", "opmr_trde_amt": "652800",
      "af_mkrt_trde_qty": "0", "af_mkrt_pred_rt": "0.00", "af_mkrt_trde_rt": "0.00", "af_mkrt_trde_amt": "0",
      "bf_mkrt_trde_qty": "163015", "bf_mkrt_pred_rt": "+12.10", "bf_mkrt_trde_rt": "0.00", "bf_mkrt_trde_amt": "11712" }
  ],
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

Because `mang_stk_incls` may be inverted between this TR and `ka10032` [C:29], send `"0"` in both and
filter managed stocks ourselves with `ka10099` data (design).

### 4.11 ka10032 — 거래대금상위요청 (top trading value)

List key `trde_prica_upper` [R]. The simplest liquidity screen: three request fields.

| Request field | Values | Conf. |
|---|---|---|
| `mrkt_tp` | `000`, `001`, `101` | [R] |
| `mang_stk_incls` 관리종목포함 | `0` 관리종목 미포함, `1` 관리종목 포함 | [C:29] |
| `stex_tp` | `1`, `2`, `3` | [R] |

Row fields [R]: `stk_cd`, `now_rank` 현재순위, `pred_rank` 전일순위, `stk_nm`, `cur_prc`, `pred_pre_sig`,
`pred_pre`, `flu_rt`, `sel_bid` 매도호가, `buy_bid` 매수호가, `now_trde_qty` 현재거래량, `pred_trde_qty`
전일거래량, `trde_prica` 거래대금 (unit 백만원 is [R]).

```json
{ "mrkt_tp": "000", "mang_stk_incls": "0", "stex_tp": "1" }
```
```json
{
  "trde_prica_upper": [
    { "stk_cd": "005930", "now_rank": "1", "pred_rank": "1", "stk_nm": "삼성전자", "cur_prc": "-71700",
      "pred_pre_sig": "5", "pred_pre": "-100", "flu_rt": "-0.14", "sel_bid": "-71700", "buy_bid": "-71600",
      "now_trde_qty": "9263135", "pred_trde_qty": "14295301", "trde_prica": "664512" }
  ],
  "return_code": 0, "return_msg": "정상적으로 처리되었습니다"
}
```

Because every ranking filter value is [R], the agent must not depend on server-side filtering for
safety. Fetch broadly, then filter locally with `ka10099` flags and our own price and liquidity rules
(design).

### 4.12 kt10000 — 주식 매수주문 / kt10001 — 주식 매도주문

Buy and sell share one request and response shape; only the `api-id` header differs [V:A11,G7].

Which api-id does what: `kt10000` buy, `kt10001` sell, `kt10002` modify, `kt10003` cancel. The mapping
is stated by the document copy, a personal blog, the AlgoLab order article (its table and its code),
the AlgoLab modify / cancel article (which says it was checked against the official example
repository), a credit-order table (modify `kt10008`, cancel `kt10009`), a wrapper and an independent
Go package page [V:D1,B1,A11,A12,G1,G24]. The dissent recorded in the first pass was downgraded in
the skeptic pass [C:36]: "kt10002 = sell" comes from a flattened table of the same AlgoLab order
article read as label-then-code pairs (a mis-read, not an independent source), and the README that
swaps `kt10002` / `kt10003` [V:G28] was not reproduced.

Guard (design): a tripwire checks that the `return_msg` of an order response does not name a
DIFFERENT action than the one requested (`매도` on a buy, `정정` on a cancel, and so on) and halts order
entry with an alert if it does. It never fires because an action word is missing: the success text is
unverified (the blog says its example values are arbitrary [V:A11], and recall of the official static
sample has the generic `정상적으로 처리되었습니다`). The tripwire is not the success test. The first
mock orders are one share each and are checked in `ka10075`.

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/ordr` for kt10000, kt10001, kt10002, kt10003 | [V:A11,A12,D1,G24] |
| Account | not in the body; the token's account is used | [V:A15,A11,D1]; a third-party tool sends `acc_no` on kt10003 [V:B9], [C:31] |
| Rate (prod) | order TRs 5 calls/s per account (token) | [V:O1] |
| Paging | none. The header rule of section 3.4 applies to every call: the blog's order example sends `cont-yn` and `next-key` next to `authorization` on kt10000 | [V:A11]; that the server ignores them on order TRs [R] |
| Meaning of `return_code == 0` | the order was **accepted for submission** and `ord_no` is the order number. It is not a fill: fills are confirmed by a query or by the real-time fill event | [V:A11]; "not yet an exchange acknowledgement" [R] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `dmst_stex_tp` 국내거래소구분 | Y | `KRX`, `NXT`, `SOR` | [V:A11,A25,G7] |
| `stk_cd` 종목코드 | Y | 6-character code such as `"005930"`; declared String 20 in the blog's quote of the spec (12 in recall) | example [V:A11,G7,B1]; "plain code only, no suffix, no `A`" [R]: no source says that a prefixed or suffixed code is refused |
| `ord_qty` 주문수량 | Y | integer as string, no padding: `"1"` | example [V:A11,G7]; [R] |
| `ord_uv` 주문단가 | N | integer KRW as string: `"75000"`. Market orders leave it blank: `""` ("시장가일 때는 ord_uv를 채우지 않습니다") | blank [V:A11,G7]; a tool omits the key [V:B9]; a third-party example sends `"0"` [V:B1]; [C:15] |
| `trde_tp` 매매구분 | Y | section 4.15; unpadded | `0` 보통, `3` 시장가, and `5` / `6` / `7` in the same table [V:A11]; full table [V:B3,G1] |
| `cond_uv` 조건단가 | N | stop price for `trde_tp = "28"`, otherwise `""` | the field exists and is optional [V:A11,G7]; meaning [R] |

Response

| Field | Meaning | Conf. |
|---|---|---|
| `ord_no` 주문번호 | broker order number, zero-padded digit string. Keep as string | field [V:A11,B2,D1]; 7 characters [V:A12]; [C:14] |
| `dmst_stex_tp` | echo of the venue (`KRX`) | [V:A11,B2,D1] |
| `return_msg` | human text, never keyed on. `KRX 매수주문이 완료되었습니다.` appears on one page (not re-found); the blog says its example values are arbitrary; recall of the official static sample has the generic `정상적으로 처리되었습니다` | buy text [V:B2]; arbitrary values [V:A11]; generic text [R] |

A limit price that is not a multiple of the KRX tick size is rejected or filled at an unintended price
[V:G1]. Round and validate on our side before sending (design; tick table lives in the market-rules
note `m1_krx_market_rules.md`).

Body construction (design): build every order body from scratch from the validated intent. Reusing a
limit-order body and switching `trde_tp` to `3` leaves the old price in `ord_uv`, which the blog calls
the most common accident [V:A11]. The builder sets `ord_uv` from `orders.market_price_value` for
market orders and requires a positive, tick-aligned integer string for limit orders.

Examples (shape per tags; `ord_no` value illustrative)

```http
POST /api/dostk/ordr HTTP/1.1
Host: mockapi.kiwoom.com
content-type: application/json;charset=UTF-8
authorization: Bearer <token>
api-id: kt10000
cont-yn: N
next-key:
```
```json
{ "dmst_stex_tp": "KRX", "stk_cd": "005930", "ord_qty": "1", "ord_uv": "", "trde_tp": "3", "cond_uv": "" }
```
```json
{ "dmst_stex_tp": "KRX", "stk_cd": "005930", "ord_qty": "10", "ord_uv": "75000", "trde_tp": "0", "cond_uv": "" }
```
```json
{ "ord_no": "0000139", "dmst_stex_tp": "KRX", "return_code": 0, "return_msg": "KRX 매수주문이 완료되었습니다." }
```

Sell (`api-id: kt10001`): identical bodies.

Success test (design): HTTP 2xx AND `kw_return_code(body) == 0` AND non-empty `ord_no`. A body with
`return_code` 0 and no `ord_no` is an ambiguous outcome, not a success and not a rejection.

### 4.13 kt10002 — 주식 정정주문 (modify)

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `dmst_stex_tp` | Y | `KRX`, `NXT`, `SOR`; expected to equal the venue of the original order | values [V:A12,G1]; "same venue" [R] |
| `orig_ord_no` 원주문번호 | Y | the `ord_no` to modify, verbatim, String(7) | [V:D1,A12] |
| `stk_cd` 종목코드 | Y | same code as the original order | field [V:A12]; [R] |
| `mdfy_qty` 정정수량 | Y | unit one share. `"0"` = the whole remaining quantity per one blog; whether a positive value means "shares to modify" or "new total" is UNKNOWN | field [V:A12,G7]; semantics [C:38] |
| `mdfy_uv` 정정단가 | Y | new limit price. Required ("mdfy_uv(단가)가 필수"; the blog's example code raises when it is empty). That it is required even for a quantity-only change is our reading: no source spells that case out | [V:A12,G7] |
| `mdfy_cond_uv` 정정조건단가 | N | new stop price, otherwise `""` | field, optional [V:A12,G7]; meaning [R] |

There is no `trde_tp` in a modify request, so the order type cannot be changed; cancel and re-enter
instead [V:G7].

Response

| Field | Meaning | Conf. |
|---|---|---|
| `ord_no` | **new** order number of the modify order | [V:A12,D1] |
| `base_orig_ord_no` 모주문번호 | the original order number. One summary paraphrased the key as `orig_ord_no`: accept both | [V:A12,D1] |
| `mdfy_qty` | zero-padded 12 digits | [R] |
| `dmst_stex_tp` | `KRX` | [V:D1] |
| `return_msg` | `매수정정 주문입력이 완료되었습니다` | [V:D1] |

```json
{ "dmst_stex_tp": "KRX", "orig_ord_no": "0000139", "stk_cd": "005930", "mdfy_qty": "1", "mdfy_uv": "74900", "mdfy_cond_uv": "" }
```
```json
{ "ord_no": "0000140", "base_orig_ord_no": "0000139", "mdfy_qty": "000000000001", "dmst_stex_tp": "KRX",
  "return_code": 0, "return_msg": "매수정정 주문입력이 완료되었습니다" }
```

v1 policy (design): do not use kt10002. Because the meaning of a positive `mdfy_qty` is unknown [C:38]
and a modify makes a new order number, v1 re-prices by cancel (kt10003), wait for the cancel
confirmation, then a new order. kt10002 stays implemented but disabled until probed on mock. When it
is enabled, its quantity goes through the guard of section 4.14: a computed `"0"` is refused.

### 4.14 kt10003 — 주식 취소주문 (cancel)

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `dmst_stex_tp` | Y | `KRX`, `NXT`, `SOR` | [V:A12,G1] |
| `orig_ord_no` 원주문번호 | Y | order to cancel, 7-character string, never converted to int | [V:A12,D1] |
| `stk_cd` 종목코드 | Y | | [V:A12] |
| `cncl_qty` 취소수량 | Y | unit one share; **`"0"` cancels the whole remaining quantity** (the official-example comment as quoted: "단위: 1주, '0' 입력시 잔량 전부 취소") | [V:A12,G7,G17] |

A cancel request has no price field [V:A12]. A third-party tool adds `acc_no` to its kt10003 call
[V:B9]; we do not [C:31].

Quantity guard (design): `"0"` is an instruction, not a number. The client API takes either an
explicit positive quantity or `whole_remainder=True`; a zero that comes out of arithmetic, rounding or
a failed parse is refused before any request is built. The blog recommends such a guard [V:A12].

```python
def order_qty_field(qty: int | None = None, *, whole_remainder: bool = False) -> str:
    """Value for cncl_qty / mdfy_qty. '0' is sent only on explicit whole-remainder intent."""
    if whole_remainder:
        if qty not in (None, 0):
            raise ValueError("whole_remainder excludes an explicit quantity")
        return "0"
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError(f"refusing cancel/modify quantity {qty!r}")
    return str(qty)
```

Response

| Field | Meaning | Conf. |
|---|---|---|
| `ord_no` | new order number of the cancel order | [R] |
| `base_orig_ord_no` | original order number, for example `"0000014"` | [V:D1] |
| `cncl_qty` | zero-padded, for example `"000000000001"` | [V:D1] |
| `return_msg` | `매수취소 주문입력이 완료되었습니다` | [R] |

Example: a whole-remainder cancel, built with `order_qty_field(whole_remainder=True)`.

```json
{ "dmst_stex_tp": "KRX", "orig_ord_no": "0000014", "stk_cd": "005930", "cncl_qty": "0" }
```
```json
{ "ord_no": "0000015", "base_orig_ord_no": "0000014", "cncl_qty": "000000000001",
  "return_code": 0, "return_msg": "매수취소 주문입력이 완료되었습니다" }
```

`return_code == 0` on a cancel means the cancel was accepted, not that the order is cancelled. The
order is closed only when `ka10075` no longer lists it or WebSocket `00` reports the confirmation
(design; underlying behaviour [R]).

### 4.15 Rules shared by the order TRs

#### (a) `trde_tp` 매매구분

Source of the code list: the comment line of a Kiwoom sample pasted in a forum post plus a wrapper
project that states "18 kinds" [V:B3,G1]. That list predates the 2026-09-12 change [V:A13], so the
current official list is UNKNOWN in its details. The official example material had not caught up
either (it still listed `62`, lacked `40` / `46` / `47` and still shipped `ka10087` / `ka10098`
examples) [V:A13], so a starter kit built from it may still offer `62`: the whitelist below applies
to every code path, the starter kit's included.

| Code | Korean | `ord_uv` | Conf. | v1 |
|---|---|---|---|---|
| `0` | 보통 (limit) | required | [V:A11,B3] | **allowed** |
| `3` | 시장가 (market) | `""` | [V:A11,B3] | **allowed** |
| `5` | 조건부지정가 | required | [V:A11,B3]; KRX only [R] | off |
| `6` | 최유리지정가 | `""` | [V:A11,B3,G3] | off (first candidate to enable after a probe) |
| `7` | 최우선지정가 | `""` | [V:A11,B3] | off |
| `10`, `13`, `16` | 보통(IOC), 시장가(IOC), 최유리(IOC) | `10` required, others `""` | [V:B3] | off |
| `20`, `23`, `26` | 보통(FOK), 시장가(FOK), 최유리(FOK) | `20` required, others `""` | [V:B3] | off |
| `28` | 스톱지정가 | required, plus `cond_uv` = stop price | code [V:B3,G1]; `cond_uv` use [R] | off |
| `29` | 중간가 | `""` [R] | [V:B3] | off |
| `30`, `31` | 중간가(IOC), 중간가(FOK) | `""` [R] | [V:B3]; absent from the orchestrator prior [C:2] | off |
| `61` | 장시작전시간외 | `""` [R] | [V:B3]; still valid after 2026-09-12 [V:A13] | off |
| `62` | 시간외단일가 | | **deleted on 2026-09-12 21:00** per the Kiwoom notice as reported [V:A13]; the KRX session itself was abolished [V:O6] ([C:1], resolved) | **never send** |
| `81` | 장마감후시간외 | `""` [R] | [V:B3]; still valid after 2026-09-12 [V:A13] | off |
| `40`, `46`, `47` | 보통, 최유리, 최우선 (GTP), NXT pre-market only; added 2026-09-12 | | [V:A13] | off |

- Codes are sent unpadded (`"0"`, `"3"`) and the venue as text (`"KRX"`) [V:A11,B3]. A wrapper README
  shows `dmst_stex_tp = "01"` and `trde_tp = "00"`, which the search summary flags as the wrapper's own
  usage rather than wire values [V:G1]; the `03` variant noted in the first pass has no source
  [C:37]. Two-digit padded codes (`00`, `03`, `05`, `30` LOC, `33` MOC) belong to US-stock order TRs
  and domestic reservation orders [V:G7]; code `30` therefore means something else there.
- The client enforces whitelists (design): any `trde_tp` outside `{"0", "3"}` and any `dmst_stex_tp`
  other than `"KRX"` is refused locally unless a config flag enables it. The order-entry api-ids are
  exactly kt10000, kt10001 and kt10003, plus kt10002 when it is enabled. Credit orders live on another
  path (`/api/dostk/crdordr`, kt10006 to kt10009) and are never sent [V:A11,D1].

#### (b) Venue and session rules

| Fact | Conf. |
|---|---|
| `SOR` is meaningful only while both venues are open in the regular session; extended hours are not covered | [V:A25] |
| NXT-tradable symbols are a separate list that changes over time; `ka10099.nxtEnable` flags them | [V:A25]; `nxtEnable` values [R] |
| NXT after-market rejects market orders (`trde_tp = 3`) with code `407022`; limit orders only | [V:G2] (attribution uncertain in k3; not re-found in the skeptic pass) |
| NXT restricts market IOC/FOK, mid-price and stop-limit to its main session | [V:O5] (vague wording) |
| NXT sessions: pre-market 08:00 to 08:50, main 09:00:30 to 15:20, after-market 15:30 to 20:00 (the market-rules note has order collection from 15:30 and continuous trading 15:40 to 20:00) | [R]; after-market start [C:33]. `m1_krx_market_rules.md` is the reference for market hours |
| A modify or cancel must carry the same `dmst_stex_tp` as the original order | [R] |
| KRX-only order types: `5`, `61`, `81` | [R] |
| How Kiwoom REST addresses the KRX after-market (16:00 to 20:00, opened when 시간외단일가 was abolished) in `trde_tp` / `dmst_stex_tp` | UNKNOWN [C:30]; needs the official spec. The notice only establishes the deletion of `62` [V:A13] |
| The KRX after-market is open for KOSPI and KOSDAQ stocks; ETF and ETN are not tradable in it yet | [V:O6] |

v1 (design): `KRX` only, new entries only inside the regular KRX session, and no order outside it. This
is also the only combination that can be validated on mock.

#### (c) Order numbers

| Fact | Conf. |
|---|---|
| `ord_no` is a 7-character zero-padded string and must never be converted to an integer | [V:A12,A16]; the recalled official static sample shows `"00024"` [C:14] |
| Modify and cancel create a new order number; the response returns the original as `base_orig_ord_no`, so the stored number must be updated | [V:A12] |
| In query responses an order without a parent has `orig_ord_no = "0000000"` | [V:A16] |
| Order numbers restart every trading day and are unique only per day and account | [R]; neither a consolidator search nor a targeted skeptic search found a source. The storage key below is safe under either behaviour |

Storage (design): primary key `(mode, account_no, trade_date_kst, ord_no)`, `ord_no` as TEXT, plus
`parent_ord_no` so that modify and cancel form a chain instead of in-place updates.

#### (d) No idempotency: the intent ledger

The request schema has no client order id or duplicate guard [R]: no source states it either way, but
the documented kt10000 body has no such field [V:A11]. Projects running in production state the
consequence: never re-send an order TR after a timeout, check open orders first [V:G2,G16]. One
report has an order that reached the server once while the client ended in a `ReadTimeout` after
2.02 s [V:A27].

Required behaviour (design)

1. Write an `order_intent` row (our UUID, decision id, symbol, side, quantity, price, type) with state
   `SENDING` **before** the HTTP call.
2. Definite success: store `ord_no`, state `ACCEPTED`.
3. Definite rejection (a parsed body with non-zero `return_code` and no `ord_no`): store `return_code`
   and `return_msg`, state `REJECTED`.
4. Anything else (timeout, connection reset after the request was written, HTTP 5xx, non-JSON body,
   `return_code` 0 without `ord_no`): state `UNKNOWN`. Block new orders for that symbol. Reconcile with
   `ka10075`, `ka10076` and WebSocket `00`, matching on symbol, side, quantity, price and time window,
   because there is no client id to match on. Then adopt the discovered `ord_no` or mark `NOT_SENT`.
5. Local duplicate guard: unique `(trade_date, decision_id, symbol, side)` so a resumed LangGraph
   checkpoint cannot emit the same intent twice.

#### (e) Rejections

| Fact | Conf. |
|---|---|
| Rejections arrive as HTTP 200 with a non-zero `return_code`; the reason is inside `return_msg` | [V:A11,A2] |
| Account-business rejections: `return_code = 20` and `return_msg` like `[2000](571489:...)`: a generic outer `[2000]` and the reason code in parentheses (observed on kt00010) | [V:G3] |
| Mock, outside the mock session: `[2000](RC4058:모의투자 장종료)` while queries still succeed | [V:G11] |
| Literal kt10000 rejection bodies for insufficient cash, insufficient sellable quantity, price outside the daily band, tick violation | UNKNOWN; none found by anyone |
| Recalled mock reason codes: `RC4025` 주문가능 금액, `RC4033` 매도가능수량 부족, `RC4058` 장종료, `RC4003` 상/하한가 오류, `RC4007` 매매제한 종목 | [R], low confidence; one project saw `RC4025` after a rate-limit overrun with unknown meaning [V:G19] |

Never retry a business rejection automatically (section 6.6). Show the raw `return_msg` to the operator.

### 4.16 kt00001 — 예수금상세현황요청 (cash and buying power; primary cash source)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` | [V:A14] |
| Paging | scalars only; one page | [R] |
| Rate (prod) | 1 call/s (listed at 1/s in the API guide after the 2026-11-12 change) | [V:G4] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `qry_tp` 조회구분 | Y | `3` 추정조회, `2` 일반조회 | [V:A14] |

Response scalars (about 70; the ones we use first)

| Field | Korean | Conf. |
|---|---|---|
| `entr` | 예수금 | [R] for which 예수금 it is and for the number format of this TR; the pairing `entr` = 예수금 appears only inside a warning of the blog [V:A14] |
| `ord_alow_amt` | 주문가능금액 (account level; the per-symbol quantity is the job of `kt00010`) | [V:A14] |
| `20stk_ord_alow_amt`, `30stk_ord_alow_amt`, `40stk_ord_alow_amt`, `50stk_ord_alow_amt`, `60stk_ord_alow_amt`, `100stk_ord_alow_amt` | 증거금율별 주문가능금액 (per margin rate: a symbol with a 100% margin rate needs the full amount in cash) | [V:A14]; that `100stk_ord_alow_amt` is the cash-only buying power is our reading (design) |
| `pymn_alow_amt` | 출금가능금액 (withdrawable cash; unrelated to ordering) | [V:A14] |
| `d1_entra`, `d2_entra` | D+1, D+2 추정예수금 | [V:A14] |
| `profa_ch`, `uncl_stk_amt`, `repl_amt`, `ch_uncla`, `ch_uncla_dlfe`, `ch_uncla_tot` | 주식증거금현금, 미수확보금, 대용금평가금액, 현금미수금, 연체료, 합계 | [R] |
| `d1_slby_exct_amt`, `d1_buy_exct_amt`, `d1_sel_exct_amt`, `d1_out_rep_mor`, `d1_pymn_alow_amt` and the same five with `d2_` | 정산금, 미수변제소요금, 출금가능금액 for D+1 / D+2 | [R] |
| credit and other blocks (`crd_grnta_ch`, `crd_grnt_ch`, `add_grnt_ch`, `etc_profa`, `shrts_prica`, `crd_set_grnta`, `chck_ina_amt`, `etc_chck_ina_amt`, `crd_grnt_ruse`, `knx_asset_evltv`, `elwdpst_evlta`, `crd_ls_rght_frcs_amt`, `lvlh_join_amt`, `lvlh_trns_alowa`, `remn_repl_evlta`, `trst_remn_repl_evlta`, `bncr_remn_repl_evlta`, `profa_repl`, `crd_grnta_repl`, `crd_grnt_repl`, `add_grnt_repl`, `rght_repl_amt`, `wrap_pymn_alow_amt`, `bncr_buy_alowa`, `bncr_profa_ch`, `nxdy_bncr_sell_exct`, `fc_stk_krw_repl_set_amt`, `crd_int_npay`, `int_npay_amt_dlfe`, `int_npay_amt_tot`, `etc_loana`, `etc_loana_dlfe`, `etc_loan_tot`, `nrpy_loan`, `loan_sum`, `ls_sum`, `crd_grnt_rt`, `mdstrm_usfe`, `min_ord_alow_yn`, `loan_remn_evlt_amt`, `dpst_grntl_remn`, `sell_grntl_remn`) | not used by v1; keep via `extra="allow"` | [R] |

List `stk_entr_prst` [R]: per-currency rows (`crnc_cd`, `fx_entr`, `pymn_alow_amt`, ...); usually empty for
a KRW-only account.

```json
{ "qry_tp": "3" }
```
```json
{
  "entr": "000000000017534", "profa_ch": "000000000032193", "uncl_stk_amt": "000000000000000",
  "repl_amt": "000000003915500", "pymn_alow_amt": "000000000085341", "ord_alow_amt": "000000000085341",
  "20stk_ord_alow_amt": "000000000012550", "30stk_ord_alow_amt": "000000000012550",
  "40stk_ord_alow_amt": "000000000012550", "50stk_ord_alow_amt": "000000000012550",
  "60stk_ord_alow_amt": "000000000012550", "100stk_ord_alow_amt": "000000000012550",
  "ch_uncla": "000000000000000", "d1_entra": "000000000012550", "d2_entra": "000000000012550",
  "d2_pymn_alow_amt": "000000000012550", "stk_entr_prst": [],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```
(abbreviated; zero-padded 15-digit values are [R])

Which number sizes a buy (design): `min(ord_alow_amt, 100stk_ord_alow_amt)`, so the agent never creates
미수. Sizing with `entr / price` gets rejected for high-margin symbols; an exact per-symbol quantity is
the job of `kt00010` [V:A14]. Whether these figures drop immediately after an accepted but unfilled buy
is UNKNOWN (probe).

### 4.17 kt00004 — 계좌평가현황요청 (account summary; dashboard header)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` | [V:B1,G4] |
| List key | `stk_acnt_evlt_prst` | [R]; not found by two searches |
| Paging | header-based; one project waits 1 s per page | [V:G4] |
| Rate (prod) | 1 call/s since 2026-11-12 (the one TR confirmed to be among the 19) | [V:G4,G5] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `qry_tp` 상장폐지조회구분 | Y | `0` 전체, `1` 상장폐지종목제외 | field name [V:G7]; values [R] |
| `dmst_stex_tp` 국내거래소구분 | Y | `KRX`, `NXT` | field name [V:G7]; values [R] |

Response scalars [R]: `acnt_nm` 계좌명, `brch_nm` 지점명, `entr` 예수금, `d2_entra` D+2추정예수금,
`tot_est_amt` 유가잔고평가액, `aset_evlt_amt` 예탁자산평가액, `tot_pur_amt` 총매입금액,
`prsm_dpst_aset_amt` 추정예탁자산, `tot_grnt_sella` 매도담보대출금, `tdy_lspft_amt` 당일투자원금,
`invt_bsamt` 당월투자원금, `lspft_amt` 누적투자원금, `tdy_lspft` 당일투자손익, `lspft2` 당월투자손익,
`lspft` 누적투자손익, `tdy_lspft_rt` 당일손익율, `lspft_ratio` 당월손익율, `lspft_rt` 누적손익율.

List items [R]: `stk_cd` (prefixed), `stk_nm`, `rmnd_qty` 보유수량, `avg_prc` 평균단가, `cur_prc` 현재가,
`evlt_amt` 평가금액, `pl_amt` 손익금액, `pl_rt` 손익율, `loan_dt` 대출일, `pur_amt` 매입금액, `setl_remn`
결제잔고, `pred_buyq`, `pred_sellq`, `tdy_buyq`, `tdy_sellq`.

```json
{ "qry_tp": "0", "dmst_stex_tp": "KRX" }
```
```json
{
  "acnt_nm": "홍길동", "brch_nm": "키움은행", "entr": "000000017534", "d2_entra": "000000017450",
  "tot_est_amt": "000000000342", "aset_evlt_amt": "000000761950", "tot_pur_amt": "000000002786",
  "prsm_dpst_aset_amt": "000000749792", "tot_grnt_sella": "000000000000",
  "tdy_lspft_amt": "000000000000", "invt_bsamt": "000000000000", "lspft_amt": "000000000000",
  "tdy_lspft": "000000000000", "lspft2": "000000000000", "lspft": "000000000000",
  "tdy_lspft_rt": "0.00", "lspft_ratio": "0.00", "lspft_rt": "0.00",
  "stk_acnt_evlt_prst": [
    { "stk_cd": "A005930", "stk_nm": "삼성전자", "rmnd_qty": "000000000003", "avg_prc": "000000124500",
      "cur_prc": "000000070000", "evlt_amt": "000000209542", "pl_amt": "-00000163958", "pl_rt": "-43.8977",
      "loan_dt": "", "pur_amt": "000000373500", "setl_remn": "000000000003",
      "pred_buyq": "000000000000", "pred_sellq": "000000000000", "tdy_buyq": "000000000000", "tdy_sellq": "000000000000" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

This TR has **no sellable-quantity field** [R], so it cannot size a sell. Because almost all of it is
[R], v1 treats it as optional dashboard data and never as an input to an order (design).

### 4.18 kt00018 — 계좌평가잔고내역요청 (holdings; primary position source)

| Item | Value | Conf. |
|---|---|---|
| Path, name | `/api/dostk/acnt`, 계좌평가잔고내역요청 | [V:A15] |
| List key | `acnt_evlt_remn_indv_tot` | [V:A15] |
| Paging | header-based; loop until response `cont-yn` is not `Y` | [V:A15] |
| Rate (prod) | 3/s per the 2026-10-29 notice, 1/s per a later reading of the API guide. Configure 1/s | [C:5] |

Request (no account-number field exists)

| Field | Req | Values | Conf. |
|---|---|---|---|
| `qry_tp` 조회구분 | Y | `1` 합산, `2` 개별 | [V:A15,G7] |
| `dmst_stex_tp` 국내거래소구분 | Y | `KRX`, `NXT`; a Go wrapper also lists `SOR` | [V:A15]; `SOR` [V:G7], [C:26] |

Response scalars

| Field | Korean | Conf. |
|---|---|---|
| `tot_pur_amt`, `tot_evlt_amt`, `tot_evlt_pl`, `tot_prft_rt` | 총매입금액, 총평가금액, 총평가손익금액, 총수익률(%) | [V:A15,B8] |
| `prsm_dpst_aset_amt` | 추정예탁자산 | [V:A15,B8] |
| `tot_loan_amt` | 총대출금 | [R] |
| `tot_crd_loan_amt`, `tot_crd_ls_amt` | 총융자금액, 총대주금액 | [V:D1] |

List item fields

| Field | Korean | Conf. |
|---|---|---|
| `stk_cd` | 종목번호 with a one-character prefix: `A005930` for stocks, `J` for ELW, `Q` for ETN | [V:A15] |
| `stk_nm` | 종목명 | [R] |
| `rmnd_qty` | 보유수량 | [V:A15] |
| `trde_able_qty` | 매매가능수량 (sellable); a different number from `rmnd_qty`. Whether it already excludes shares in open sell orders is UNKNOWN | [V:A15] |
| `pur_pric` | 매입가 (average purchase price) | name [V:A15]; "average" [R] |
| `prft_rt` | 수익률(%): a two-decimal percentage, parse as Decimal (`int()` fails) | [V:A15] |
| `evltv_prft` | 평가손익 | [V:G24] |
| `cur_prc` | 현재가 (zero-padded, for example `"000000073000"`) | [V:G24,A15] |
| `pur_amt`, `evlt_amt` | 매입금액, 평가금액 | [R] |
| `pred_close_pric` | 전일종가 | [R] |
| `pred_buyq`, `pred_sellq`, `tdy_buyq`, `tdy_sellq` | 전일/금일 매수·매도 수량 | [R] |
| `pur_cmsn`, `sell_cmsn`, `tax`, `sum_cmsn` | 매입수수료, 평가수수료, 세금, 수수료합 | [R] |
| `poss_rt` | 보유비중(%) | [R] |
| `crd_tp`, `crd_tp_nm`, `crd_loan_dt` | 신용구분, 신용구분명, 대출일 | [R] |

Number format: amounts and quantities are sign-included, 15-digit, zero-filled strings [V:A15]. The
blog's `cur_prc` example has 12 characters, so never rely on a width. `prft_rt` and `tot_prft_rt` are
two-decimal percentages [V:A15]. A wrapper guide shows `stk_nm`, `pl_amt`, `pl_rt`, but those are its
own attribute names and say nothing about the raw keys [V:B8].

```json
{ "qry_tp": "1", "dmst_stex_tp": "KRX" }
```
```json
{
  "tot_pur_amt": "000000017598258", "tot_evlt_amt": "000000025789890", "tot_evlt_pl": "000000008138825",
  "tot_prft_rt": "46.25", "prsm_dpst_aset_amt": "000000035789890", "tot_loan_amt": "000000000000000",
  "tot_crd_loan_amt": "000000000000000", "tot_crd_ls_amt": "000000000000000",
  "acnt_evlt_remn_indv_tot": [
    { "stk_cd": "A005930", "stk_nm": "삼성전자", "evltv_prft": "-00000000196888", "prft_rt": "-52.71",
      "pur_pric": "000000000124500", "pred_close_pric": "000000045400", "rmnd_qty": "000000000000003",
      "trde_able_qty": "000000000000003", "cur_prc": "000000059000", "pred_buyq": "000000000000000",
      "pred_sellq": "000000000000000", "tdy_buyq": "000000000000000", "tdy_sellq": "000000000000000",
      "pur_amt": "000000000373500", "pur_cmsn": "000000000000050", "evlt_amt": "000000000177000",
      "sell_cmsn": "000000000000020", "tax": "000000000000318", "sum_cmsn": "000000000000070",
      "poss_rt": "2.12", "crd_tp": "00", "crd_tp_nm": "", "crd_loan_dt": "" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

Rules

- Always send `qry_tp = "1"`, `dmst_stex_tp = "KRX"` (design). One developer reports that `KRX` and
  `NXT` return the same holdings and quantities and only change the valuation price [V:G12].
- Sell sizing uses `trde_able_qty`, never `rmnd_qty` (design).
- Defensive key lookup: one project warns the list key "may differ by account or version" and falls
  back to the first array whose items contain `stk_cd` [V:G25]. Do the same (section 3.8).
- UNKNOWN, to probe: whether `rmnd_qty` includes today's unsettled buys right after a fill; whether
  `trde_able_qty` drops as soon as a sell order is accepted; how NXT pre/after-market fills are dated.

### 4.19 ka10075 — 미체결요청 (open orders; primary open-order source)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` | [V:D1,A16] |
| List key | `oso` | [V:A16] |
| Paging | header-based | [R] |
| Rate (prod) | configure 1/s; membership of the 19 TRs is UNKNOWN | [C:5] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `all_stk_tp` 전체종목구분 | Y | `0` 전체, `1` 종목 | field [V:A16,G7,B9]; values [R]; the request shape as a whole [V:A16,B9,G7] ([C:9], resolved at blog level) |
| `trde_tp` 매매구분 | Y | `0` 전체, `1` 매도, `2` 매수. Same key name as the order type on kt10000, different meaning | field and values [V:A16] (the blog's code comment); field also [V:G7,B9] |
| `stk_cd` 종목코드 | N | 6 characters; needed when `all_stk_tp = "1"` | optional, 6 characters [V:A16] |
| `stex_tp` 거래소구분 | Y | `0` 통합, `1` KRX, `2` NXT. **Never send `3`**: that value belongs to the code set of market-data TRs | [V:A16,A17,G21]; a production note mentions `3` on this TR [C:10] |

Response `oso[]`

| Field | Korean | Conf. |
|---|---|---|
| `ord_no` | 주문번호 (7 characters, zero-padded) | [V:A16] |
| `orig_ord_no` | 원주문번호; `"0000000"` when there is none | [V:A16] |
| `stk_cd` | 종목코드, bare; with a suffix (`_AL`) when the venue filter is the integrated one | bare [R]; suffix [V:G2] |
| `oso_qty` | 미체결수량 (remaining) | [V:A16] |
| `ord_qty`, `ord_pric` | 주문수량, 주문가격 | [R] |
| `ord_stt` | 주문상태 text: `접수`, `확인`, `체결` ... | [R] |
| `io_tp_nm` | 주문구분 text with a sign: `+매수`, `-매도`, `매수정정`, `매도취소` | [R]; not confirmed by live call anywhere [V:G21] |
| `trde_tp` | 매매구분 text: `보통`, `시장가` | [R] |
| `tm` | 시간 `HHMMSS` | [R] |
| `cntr_no`, `cntr_pric`, `cntr_qty`, `cntr_tot_amt`, `unit_cntr_pric`, `unit_cntr_qty` | 체결번호, 체결가, 체결량, 체결누계금액, 단위체결가, 단위체결량 | [R] |
| `cur_prc`, `sel_bid`, `buy_bid` | 현재가, 매도호가, 매수호가 (signed) | [R] |
| `tdy_trde_cmsn`, `tdy_trde_tax` | 당일매매수수료, 당일매매세금 | [R] |
| `stex_tp`, `stex_tp_txt`, `sor_yn`, `stop_pric` | 거래소구분, 텍스트 (`KRX`, `NXT`, `SOR`), SOR 여부, 스톱가 | [R]; venue text can also be `통합` [V:G13] |
| `acnt_no`, `mang_empno`, `tsk_tp`, `stk_nm`, `ind_invsr` | 계좌번호, 관리사번, 업무구분, 종목명, 개인투자자 | [R] |

```json
{ "all_stk_tp": "0", "trde_tp": "0", "stk_cd": "", "stex_tp": "0" }
```
```json
{
  "oso": [
    { "acnt_no": "1234567890", "ord_no": "0000069", "mang_empno": "", "stk_cd": "005930", "tsk_tp": "",
      "ord_stt": "접수", "stk_nm": "삼성전자", "ord_qty": "1", "ord_pric": "70000", "oso_qty": "1",
      "cntr_tot_amt": "0", "orig_ord_no": "0000000", "io_tp_nm": "+매수", "trde_tp": "보통", "tm": "154113",
      "cntr_no": "", "cntr_pric": "0", "cntr_qty": "0", "cur_prc": "+74100", "sel_bid": "0", "buy_bid": "+74100",
      "unit_cntr_pric": "", "unit_cntr_qty": "", "tdy_trde_cmsn": "0", "tdy_trde_tax": "0", "ind_invsr": "",
      "stex_tp": "1", "stex_tp_txt": "KRX", "sor_yn": "N", "stop_pric": "" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

Rules (design)

- Side comes from our own ledger keyed by `ord_no`. `io_tp_nm` is a cross-check only, tested with
  `"매수" in io_tp_nm` / `"매도" in io_tp_nm`, never by equality.
- An order that is missing from `oso` is not assumed filled. Classify it through `ka10076`, `kt00007`
  or WebSocket `00`.
- Send `stex_tp = "0"` (never `"3"`), strip venue suffixes from `stk_cd` before matching.

### 4.20 ka10076 — 체결요청 (today's fills; primary fill source)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` | [V:A16,A17] |
| List key | `cntr` | [V:A16] |
| Scope | today only | [R] |
| Row meaning | order-based rows (주문번호, 체결가, 미체결수량). There is **no `cntr_no`** here, so several fills of one order cannot be told apart; per-execution rows need `kt00009`, the only TR with `cntr_no` | [V:A16,A17] |
| Rate (prod) | configure 1/s; membership UNKNOWN | [C:5] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `stk_cd` 종목코드 | N | blank for all | [V:A16] |
| `qry_tp` 조회구분 | Y | `0` 전체, `1` 종목 | [V:A16] (the blog's example code); the reading `1` = 체결 belongs to `kt00009` ([C:11], resolved at blog level) |
| `sell_tp` 매도수구분 | Y | `0` 전체, `1` 매도, `2` 매수 | [V:A16,D1] |
| `ord_no` 주문번호 | N | cursor: "입력한 주문번호보다 과거에 체결된 내역이 조회됩니다" | optional [V:A16]; quoted sentence [V:D1]; declared length 10 or 20 [C:12] |
| `stex_tp` 거래소구분 | Y | `0` 통합, `1` KRX, `2` NXT; never `3` | [V:A16,A17,G21]; [C:10] |

Response `cntr[]`

| Field | Korean | Conf. |
|---|---|---|
| `ord_no`, `orig_ord_no` | 주문번호, 원주문번호 | `ord_no` [V:A16]; `orig_ord_no` [R] |
| `stk_cd`, `stk_nm` | 종목코드 (bare), 종목명 | [R] |
| `io_tp_nm` | 주문구분 (`+매수`, `-매도`) | [R] |
| `ord_pric`, `ord_qty` | 주문가격, 주문수량 | `ord_qty` [V:A16]; `ord_pric` [R] |
| `cntr_pric` | 체결가: the executed-price key of this TR | [V:A16,D1,G7]; `cntr_uv` is `kt00009`'s key ([C:12], resolved at blog level) |
| `cntr_qty` | 체결량 | [V:A16,D1,G7] |
| `oso_qty` | 미체결수량 | [V:A16] |
| `tdy_trde_cmsn`, `tdy_trde_tax` | 당일매매수수료, 당일매매세금 | [R] |
| `ord_stt`, `trde_tp`, `ord_tm` | 주문상태, 매매구분 text, 주문시간 | [R] |
| `stex_tp`, `stex_tp_txt`, `sor_yn`, `stop_pric` | venue fields as in 4.19 | [R] |

```json
{ "stk_cd": "", "qry_tp": "0", "sell_tp": "0", "ord_no": "", "stex_tp": "0" }
```
```json
{
  "cntr": [
    { "ord_no": "0000037", "stk_nm": "삼성전자", "io_tp_nm": "-매도", "ord_pric": "0", "ord_qty": "1",
      "cntr_pric": "158200", "cntr_qty": "1", "oso_qty": "0", "tdy_trde_cmsn": "310", "tdy_trde_tax": "284",
      "ord_stt": "체결", "trde_tp": "시장가", "orig_ord_no": "0000000", "ord_tm": "153815",
      "stk_cd": "005930", "stex_tp": "1", "stex_tp_txt": "KRX", "sor_yn": "N", "stop_pric": "" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

Rules (design)

- Always send `qry_tp = "0"`, `stk_cd = ""`, `sell_tp = "0"`, `stex_tp = "0"` and filter locally; that
  request is valid under both readings of [C:11].
- Never build this request by copying the `ka10075` body and changing the api-id: the field names
  differ (`qry_tp` / `sell_tp` here, `all_stk_tp` / `trde_tp` there) [V:A16].
- Read the executed price from `cntr_pric`, with `cntr_uv` as the fallback alias.
- Reconcile on **cumulative filled quantity per order**: group rows by `ord_no`; when an order has more
  than one row, sum them; compare with the sum of our recorded fills. This is right whether a row is
  one order (the confirmed reading) or one execution.
- A partial fill has to be priced with quantity weights [V:A17]; the average comes from `kt00009` rows
  or from our own WebSocket `00` records, not from a single `cntr_pric`.

### 4.21 kt00007 — 계좌별주문체결내역상세요청 (order history for a date)

| Item | Value | Conf. |
|---|---|---|
| Path, name | `/api/dostk/acnt`, 계좌별주문체결내역상세요청 | [V:A17] |
| Purpose | follows one order through modify and cancel; centred on the remaining quantity `ord_remnq` | [V:A17] |
| List key | `acnt_ord_cntr_prps_dtl` | [R]; not found by two searches |
| Rate (prod) | 1 call/s (listed at 1/s in the API guide) | [V:G4] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `ord_dt` 주문일자 | N | `YYYYMMDD`; blank = today | field [V:D1]; blank rule [R] |
| `qry_tp` 조회구분 | Y | `1` 주문순, `2` 역순, `3` 미체결, `4` 체결내역만 | values [V:D1] (the copy printed them next to an adjacent TR); attribution to this TR [R] |
| `stk_bond_tp` 주식채권구분 | Y | `0` 전체, `1` 주식, `2` 채권 | [R] |
| `sell_tp` 매도수구분 | Y | `0` 전체, `1` 매도, `2` 매수 | [R] |
| `stk_cd` 종목코드 | N | blank = all | [R] |
| `fr_ord_no` 시작주문번호 | N | blank = all | field [V:D1,A17]; [R] |
| `dmst_stex_tp` 국내거래소구분 | Y | `%` 전체, `KRX`, `NXT`, `SOR` | the `%:(전체), KRX, NXT, SOR` value string [V:D1] |

List items [R]: `ord_no` 주문번호, `stk_cd` 종목번호 (prefixed), `trde_tp` 매매구분, `crd_tp` 신용구분,
`ord_qty` 주문수량, `ord_uv` 주문단가, `cnfm_qty` 확인수량, `acpt_tp` 접수구분, `rsrv_tp` 반대여부, `ord_tm`
주문시간, `ori_ord` 원주문, `stk_nm` 종목명, `io_tp_nm` 주문구분 (`현금매수`, `현금매도`), `loan_dt` 대출일,
`cntr_qty` 체결수량, `cntr_uv` 체결단가, `ord_remnq` 주문잔량 (name [V:A17]), `comm_ord_tp` 통신구분,
`mdfy_cncl` 정정취소, `cnfm_tm` 확인시간, `dmst_stex_tp` 국내거래소구분, `cond_uv` 스톱가.

```json
{ "ord_dt": "", "qry_tp": "1", "stk_bond_tp": "0", "sell_tp": "0", "stk_cd": "", "fr_ord_no": "", "dmst_stex_tp": "%" }
```
```json
{
  "acnt_ord_cntr_prps_dtl": [
    { "ord_no": "0000050", "stk_cd": "A069500", "trde_tp": "시장가", "crd_tp": "보통매매", "ord_qty": "0000000001",
      "ord_uv": "0000000000", "cnfm_qty": "0000000000", "acpt_tp": "접수", "rsrv_tp": "", "ord_tm": "13:05:43",
      "ori_ord": "0000000", "stk_nm": "KODEX 200", "io_tp_nm": "현금매수", "loan_dt": "", "cntr_qty": "0000000001",
      "cntr_uv": "0000004900", "ord_remnq": "0000000000", "comm_ord_tp": "영웅문4", "mdfy_cncl": "", "cnfm_tm": "",
      "dmst_stex_tp": "KRX", "cond_uv": "0000000000" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

Differences from the ka1007x family, all [R]: `ord_uv` / `cntr_uv` / `ord_remnq` / `ori_ord` instead of
`ord_pric` / `cntr_pric` / `oso_qty` / `orig_ord_no`; prefixed `stk_cd`; `io_tp_nm` like `현금매수`;
times possibly `HH:MM:SS`. Whether numbers are zero-padded is uncertain (section 3.5).

### 4.22 kt00009 — 계좌별주문체결현황요청 (order and execution status with totals)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` | [V:A17] |
| Purpose | per-execution source: the only one of these TRs that carries `cntr_no` 체결번호; plus daily 약정금액 totals | [V:A17] |
| List key | `acnt_ord_cntr_prst_array` | [R]; not found by two searches |
| Paging | header-based | [V:A17] |
| Rate (prod) | configure 1/s; membership UNKNOWN | [C:5] |

Request

| Field | Req | Values | Conf. |
|---|---|---|---|
| `ord_dt` 주문일자 | N | `YYYYMMDD` | [R] |
| `stk_bond_tp` 주식채권구분 | Y | `0` 전체, `1` 주식, `2` 채권 | [R] |
| `mrkt_tp` 시장구분 | Y | `0` 전체, `1` 코스피, `2` 코스닥, `3` OTCBB, `4` ECN (a third `mrkt_tp` code set) | [R] |
| `sell_tp` 매도수구분 | Y | `0` 전체, `1` 매도, `2` 매수 | [R] |
| `qry_tp` 조회구분 | Y | `0` 전체: also returns orders that have not filled (rows with `cntr_qty` 0); `1` 체결: fills only | [V:A17] |
| `stk_cd` 종목코드 | N | | [R] |
| `fr_ord_no` 시작주문번호 | N | when set, earlier orders drop out of the `engg_amt` totals | field and caveat [V:A17] |
| `dmst_stex_tp` 국내거래소구분 | Y | `%` 전체, `KRX`, `NXT`, `SOR` | [V:D1] value string; attribution [R] |

Response scalars: `sell_grntl_engg_amt` 매도약정금액, `buy_engg_amt` 매수약정금액, `engg_amt` 약정금액
(`engg_amt` [V:A17]; the other two [R]).

List items [R] unless noted: `stk_bond_tp`, `ord_no`, `stk_cd` (prefixed), `trde_tp`, `io_tp_nm`,
`ord_qty`, `ord_uv`, `cnfm_qty`, `rsrv_oppo` 예약/반대, `cntr_no` 체결번호 [V:A17], `acpt_tp` 접수구분,
`orig_ord_no`, `stk_nm`, `setl_tp` 결제구분, `crd_deal_tp` 신용거래구분, `cntr_qty` 체결수량 [V:A17],
`cntr_uv` 체결단가 [V:A17], `comm_ord_tp` 통신구분, `mdfy_cncl_tp` 정정/취소구분, `cntr_tm` 체결시간,
`dmst_stex_tp`, `cond_uv`.

```json
{ "ord_dt": "", "stk_bond_tp": "0", "mrkt_tp": "0", "sell_tp": "0", "qry_tp": "0", "stk_cd": "", "fr_ord_no": "", "dmst_stex_tp": "KRX" }
```
```json
{
  "sell_grntl_engg_amt": "000000000000", "buy_engg_amt": "000000004900", "engg_amt": "000000004900",
  "acnt_ord_cntr_prst_array": [
    { "stk_bond_tp": "1", "ord_no": "0000050", "stk_cd": "A069500", "trde_tp": "시장가", "io_tp_nm": "현금매수",
      "ord_qty": "0000000001", "ord_uv": "0000000000", "cnfm_qty": "0000000000", "rsrv_oppo": "", "cntr_no": "0000001",
      "acpt_tp": "접수", "orig_ord_no": "0000000", "stk_nm": "KODEX 200", "setl_tp": "삼일결제", "crd_deal_tp": "보통매매",
      "cntr_qty": "0000000001", "cntr_uv": "0000004900", "comm_ord_tp": "영웅문4", "mdfy_cncl_tp": "", "cntr_tm": "13:07:47",
      "dmst_stex_tp": "KRX", "cond_uv": "0000000000" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

Use (design): end-of-day audit. Leave `fr_ord_no` blank so the totals cover the whole day. With
`qry_tp = "0"` skip rows whose `cntr_qty` is 0 or empty before deduplicating executions on
`(ord_no, cntr_no)` [V:A17]; sending `"1"` (fills only) is the alternative. Compare `buy_engg_amt` /
`sell_grntl_engg_amt` with our ledger. The blog shows plain values here (`"3"`, `"71500"`) [V:A17],
recall shows zero-padded ones [C:25]; the parser accepts both.

### 4.23 ka10074 — 일자별실현손익요청 (daily realised profit and loss)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` (family: ka10072 by symbol and date, ka10073 by symbol and period, ka10074, ka10077 intraday detail) | [V:A18] |
| List key | `dt_rlzt_pl` (different from the keys of `ka10072` / `ka10073`) | [V:A18] |
| Rate (prod) | configure 1/s; membership UNKNOWN | [C:5] |

Request: `strt_dt` (Y), `end_dt` (Y), both `YYYYMMDD`; no other field [V:A18].

Response scalars [V:A18]: `tot_buy_amt` 총매수금액, `tot_sell_amt` 총매도금액, `rlzt_pl` 실현손익,
`trde_cmsn` 매매수수료, `trde_tax` 매매세금.

List items [R]: `dt` 일자, `buy_amt` 매수금액, `sell_amt` 매도금액, `tdy_sel_pl` 당일매도손익,
`tdy_trde_cmsn` 당일매매수수료, `tdy_trde_tax` 당일매매세금.

```json
{ "strt_dt": "20261201", "end_dt": "20261222" }
```
```json
{
  "tot_buy_amt": "0", "tot_sell_amt": "474600", "rlzt_pl": "179419", "trde_cmsn": "940", "trde_tax": "852",
  "dt_rlzt_pl": [
    { "dt": "20261222", "buy_amt": "0", "sell_amt": "474600", "tdy_sel_pl": "179419", "tdy_trde_cmsn": "940", "tdy_trde_tax": "852" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

Use (design): close-of-day P&L row and a cross-check of our own realised P&L including fees and tax.

### 4.24 ka10085 — 계좌수익률요청 (per-position return; secondary holdings cross-check)

| Item | Value | Conf. |
|---|---|---|
| Path | `/api/dostk/acnt` | [V:B9] |
| List key | `acnt_prft_rt` | [R]; not found by search |
| Rate (prod) | configure 1/s; membership UNKNOWN | [C:5] |

Request: `stex_tp` (Y): `0` 통합, `1` KRX, `2` NXT. The field name and the value `"0"` appear in a
third-party tool [V:B9]; the meanings are [R]. That tool also sends an account number, which the spec
as recalled does not have [C:31].

List items [R]: `dt` 일자, `stk_cd` (bare), `stk_nm`, `cur_prc` 현재가 (signed), `pur_pric` 매입가, `pur_amt`
매입금액, `rmnd_qty` 보유수량, `tdy_sel_pl` 당일매도손익, `tdy_trde_cmsn`, `tdy_trde_tax`, `crd_tp` 신용구분,
`loan_dt` 대출일, `setl_remn` 결제잔고, `clrn_alow_qty` 청산가능수량, `crd_amt` 신용금액, `crd_int` 신용이자,
`expr_dt` 만기일.

```json
{ "stex_tp": "0" }
```
```json
{
  "acnt_prft_rt": [
    { "dt": "", "stk_cd": "005930", "stk_nm": "삼성전자", "cur_prc": "-63000", "pur_pric": "124500",
      "pur_amt": "373500", "rmnd_qty": "3", "tdy_sel_pl": "0", "tdy_trde_cmsn": "0", "tdy_trde_tax": "0",
      "crd_tp": "00", "loan_dt": "00000000", "setl_remn": "3", "clrn_alow_qty": "3", "crd_amt": "0",
      "crd_int": "0", "expr_dt": "00000000" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```

This whole entry is the least certain in the catalogue: neither the consolidator's targeted search
nor a skeptic search confirmed anything beyond the path. Do not feed it into any decision before a
captured response exists (design).

### 4.25 TRs outside the required list that the design refers to

| api-id | Name | Why | Conf. |
|---|---|---|---|
| ka00001 | 계좌번호조회, `POST /api/dostk/acnt`, body `{}` | start-up guard: refuse to trade unless the returned account equals the configured one | request shape and purpose [V:B1,B8] (first pass; the skeptic search for it was refused); response key `acctNo` [R] |
| kt00010 | 주문인출가능금액요청 | exact per-symbol orderable quantity before a large order | purpose [V:A14]; fields [R] |
| kt00011 | 증거금율별주문가능수량조회요청 | `min_ord_alowq` (quantity without 미수) | [R] |
| kt00005 | 체결잔고요청 (list `stk_cntr_remn`) | cash and fill-basis holdings in one call | [R] |
| ka10095 | 관심종목정보요청 (list `atn_stk_infr`, codes joined with a vertical bar) | one call for a multi-symbol snapshot instead of N x ka10001 | [R] |
| ka10086 | 일별주가요청 (list `daly_stkpc`) | daily prices with investor columns; double-sign values | [R] |
| ka10170 | 당일매매일지요청 (list `tdy_trde_diary`) | day journal for the close report | [R] |

Details are in the notes `k2_quotes_charts.md` and `k4_account.md`. None of them is on the critical path
of v1 except the ka00001 guard.

### 4.26 Reconcile recipe (design)

Every cycle, and after every WebSocket reconnect, order submission or `00` / `04` event:

1. `kt00018` (all pages): holdings; quantity `rmnd_qty`, sellable `trde_able_qty`, average `pur_pric`.
2. `kt00001` (`qry_tp = "3"`): cash; `ord_alow_amt`, `100stk_ord_alow_amt`, `d2_entra`.
3. `ka10075`: open orders.
4. `ka10076`: today's fills.

The API is the source of truth. A difference against the SQLite ledger is written to a
`reconcile_diff` table, raises a Telegram alert, and blocks new orders for the affected symbol until it
is explained. Four calls on four different api-ids fit in about one second even at 1 call/s per api-id;
if an aggregate limit exists (UNKNOWN), serialise them (about 4 s). End of day: `kt00009` totals and
executions, `ka10074` realised P&L.

---

## 5. WebSocket protocol

### 5.1 Endpoint and transport

| Item | Value | Conf. |
|---|---|---|
| URL | production `wss://api.kiwoom.com:10000/api/dostk/websocket`, mock `wss://mockapi.kiwoom.com:10000/api/dostk/websocket` | [V:A19,D1] |
| Frames | UTF-8 JSON text frames | [R] |
| Auth | no header on the HTTP upgrade; the first JSON message is `LOGIN` | flow [V:A19]; "no header" [R] |
| Sessions | **one session per account (token)**: "계좌별(토큰별) 세션 1개" | [V:O1] |
| Per-session limits | 200 real-time symbols and 10 real-time condition searches per session, per summaries of the official intro page and of a blog citing official guidance | [V:O1,A19,A33]; the symbol cap is [C:21] |
| Same socket | real-time types and condition search (`CNSR*`) share the path | [V:A19,A22] |
| Official sample | reconnects automatically when the socket closes | [V:O4] |

The `:10000` in the URL is sourced. "Outbound TCP 10000 must be open" is our inference from it
(design); no source discusses firewalls.

### 5.2 Message catalogue (`trnm`)

| `trnm` | Direction | Purpose | Conf. |
|---|---|---|---|
| `LOGIN` | client to server, reply | authenticate the socket with the REST access token | [V:A19] |
| `PING` | server to client, echoed back | heartbeat | [V:A22,G1] |
| `REG` | client to server, reply | register items and types | [V:A19,O4] |
| `REMOVE` | client to server, reply | unregister | [V:A19,B5] |
| `REAL` | server to client | real-time push | [V:A19,G1] |
| `CNSRLST`, `CNSRREQ`, `CNSRCLR` | client to server, reply | condition search list / search / stop (ka10171 to ka10174); not used in v1 | [V:A22,B5,D1] |
| `SYSTEM` | server to client | server notice such as a duplicate-session kick (`code`, `message`) | [R] |

### 5.3 LOGIN

```json
{"trnm": "LOGIN", "token": "<access token from au10001>"}
```
```json
{"trnm": "LOGIN", "return_code": 0, "return_msg": ""}
```

| Fact | Conf. |
|---|---|
| Message shape `trnm` + `token`; the token is the REST access token, there is no separate WebSocket token | [V:A19,A22] |
| The token is sent bare, without the `Bearer ` prefix: the blog's literal packet is `{"trnm": "LOGIN", "token": "<발급받은 access_token>"}` and the word Bearer does not appear in it | [V:A19] |
| `return_code` 0 = success; non-zero = failure and the value is the reason class | [V:A19,A22] |
| Exact reply shape, and whether `return_code` is a JSON number or a string | [R]: no summary showed a complete reply; the example above is illustrative. Require only `trnm` and `return_code`, compare tolerant of `0` and `"0"`, tolerate missing or extra keys. A wrapper README says LOGIN and REG replies were checked on the live server [V:G1] |
| A failure is usually an expired token or a token that does not belong to this app key | [V:A19] |
| On the WebSocket the detailed code appears in the message as text of the form `CODE=8005` | [V:A2] |
| Community-reported LOGIN failure codes: `805004`, `8050` | [V:G12] |
| Wait for the LOGIN reply before sending REG | [V:A19] |
| If the token expired during an outage every re-LOGIN fails forever: refresh the token before reconnecting, close the failed socket, put a timeout on LOGIN | [V:G1] |

### 5.4 PING

| Fact | Conf. |
|---|---|
| The server sends a `PING` message periodically and the client must send **the received message back unchanged**: an echo, not a newly built packet (the official client re-sends what it received) | [V:A19,A22,G1] |
| A missing echo gets the session dropped silently "a few minutes later"; this is the usual cause of "real-time data just stopped" | [V:A22] |
| PING interval, tolerance, close code | UNKNOWN: a dedicated search found no number for Kiwoom. The 60 s / 180 s figures that surface in searches belong to Toss Securities and must not be reused |
| PING frames carry no `return_code`; whether they carry any key besides `trnm` was shown in no summary. Echoing the raw received text covers every shape | [R]; (design) |
| Whether protocol-level WebSocket pings are answered | UNKNOWN; start with the library keep-alive disabled (`ping_interval=None`) and rely on the application PING plus a watchdog (design) |

### 5.5 REG and REMOVE

| Field | Type | Meaning | Conf. |
|---|---|---|---|
| `trnm` | String | `REG` or `REMOVE` | [V:A19] |
| `grp_no` | String, at most 4 characters | group number: the name of a registration bundle | [V:A19] |
| `refresh` | String(1) | REG only. `"1"` keeps existing registrations (default); `"0"` unregisters the existing ones, then registers. Not needed on REMOVE ("해지 시에는 값 불필요") | [V:A19]; whether `"0"` clears only that `grp_no` or the whole session is UNKNOWN |
| `data[].item` | Array of String | codes: `"005930"`, `"005930_NX"`, `"005930_AL"`; account types take an empty array `[]`, and a value put there is ignored | array of codes [V:A19]; suffixes [R]; empty array [V:A20] |
| `data[].type` | Array of String | real-time type codes | [V:A19] |

```json
{"trnm":"REG","grp_no":"2","refresh":"1","data":[{"item":["005930","000660"],"type":["0B","0D"]}]}
```
```json
{"trnm":"REMOVE","grp_no":"2","data":[{"item":["005930"],"type":["0B"]}]}
```
```json
{"trnm":"REG","return_code":0,"return_msg":""}
```

| Fact | Conf. |
|---|---|
| Literal `{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":["005930"],"type":["0B"]}]}` | [V:O4,A19] |
| Several items and several types in one `data` element register the cross product | [R] |
| REMOVE has the same shape without `refresh` | [V:A19,B5] |
| `return_code` is present only on LOGIN / REG / REMOVE / CNSR replies, never on REAL pushes | [V:A19] |
| The reply does not echo `grp_no` or the items, so keep one control message in flight at a time | [R]; (design) |
| Many REG messages at once produce 1702 `허용된 그룹 요청 개수를 초과하였습니다`; pace them | [V:A19] |
| Using one `grp_no` for everything means that removing quote subscriptions can also drop the account subscriptions. Split groups by purpose | [V:A19] |
| Adding a type with `refresh: "0"` on a socket that already has `0B` / `0D` drops those registrations | [V:A21] |
| After a reconnect assume that nothing is restored: redo LOGIN and every REG and check `return_code` 0 each time; data is empty right after a connect, so fill initial values through REST | procedure [V:A19,A26]; that the server never restores registrations is implied, not stated |
| Registration limit: 100 codes per `grp_no`, 100 symbols in total, or 200 symbols per session | [C:21] |

Account-level types (`00`, `04`) and the market-phase type (`0s`)

```json
{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":[],"type":["00","04"]}]}
```
```json
{"trnm":"REG","grp_no":"4","refresh":"1","data":[{"item":[""],"type":["0s"]}]}
```

- "실시간 항목 00(주문체결)은 종목코드(item) 등록과 상관 없이 ACCESS TOKEN을 발급한 계좌에 주문 접수, 체결,
  정정, 취소 등 매매가 발생할 경우 데이터가 수신됩니다." The same sentence exists for `04` with "주문 체결이
  발생할 경우" [V:D1,A20]. The account is therefore identified by the token, not by `item`, and a
  value put in `item` is ignored [V:A20].
- Literal for `00` / `04`: the only sourced one is the empty array `"item": []`, reported from the
  official Python sample for order-fill subscription (the sample file itself was not read); the
  blog's own example registers `00` and `04` together that way [V:A20]. `"item": [""]` is the recalled
  spec form [R] and stays as the configurable fallback (`ws.account_item_literal`).
- Literal for `0s`: UNKNOWN. `[""]` is recall, and the spec's request example is reported broken
  [V:A21]. Register `0s` in its own REG message so that a refusal cannot take the account
  registration with it, and try the other literal once when the reply is not `return_code` 0 (design).
- The types still have to be registered to be pushed [R].

Suggested groups (design): `"1"` = `00`, `04`; `"4"` = `0s`; `"2"` = quotes of holdings; `"3"` =
watch-list quotes.

### 5.6 REAL push

```json
{
  "trnm": "REAL",
  "data": [
    { "type": "0B", "name": "주식체결", "item": "005930",
      "values": { "20": "165208", "10": "-20800", "11": "-50", "12": "-0.24", "27": "-20800", "28": "-20700",
                  "15": "+82", "13": "30379732", "14": "632640", "16": "20850", "17": "+21150", "18": "-20450",
                  "25": "5", "228": "98.92", "290": "2", "9081": "1" } }
  ]
}
```

| Fact | Conf. |
|---|---|
| `trnm == "REAL"`, `data[]`, each entry with `type`, `name`, `item` and `values` keyed by field-id strings such as `"20"` and `"10"` | [V:A19]. The wrapper README says of itself that these field names were not verified on the live server [V:G1] |
| "Every value is a string" is shown only through the blog's sample, not stated as a rule, and the literal above is recall. Keep the parser tolerant of a missing `name` and of non-string values | [R] |
| `data` is an array and may carry several entries: iterate | [R] |
| Prices carry a direction sign (`"+72000"`); use `kw_price` | [V:A19] |
| Empty string means "not applicable" | [R] |
| Inside `values`, 9001 may carry the `A` prefix | [R] |

### 5.7 Real-time types

Nineteen types are listed by one wrapper [V:G1]: `00`, `04`, `0A`, `0B`, `0C`, `0D`, `0E`, `0F`, `0G`,
`0H`, `0I`, `0J`, `0U`, `0g`, `0m`, `0s`, `0u`, `0w`, `1h`. Codes are case-sensitive [V:G1].

| Type | Name | `item` | Conf. | v1 |
|---|---|---|---|---|
| `00` | 주문체결 (accepted, filled, modified, cancelled, rejected) | empty array (account level) | [V:D1,A20] | yes |
| `04` | 잔고 (position after a fill) | empty array (account level) | [V:D1,A20] | yes |
| `0B` | 주식체결 (trade tick) | stock code | [V:A19] | yes |
| `0D` | 주식호가잔량 (10-level book) | stock code | [V:A19] | optional |
| `0s` | 장시작시간 (market phase) | empty; literal UNKNOWN (5.5) | [V:A21,D1] | yes |
| `1h` | VI발동/해제 | stock code; frames may also arrive for symbols that were not registered | [V:D1,A28] | optional; when registered, every frame is a pause signal (5.8) |
| `0C` | 주식우선호가 | stock code | [V:B5] | no |
| `0A` 주식기세, `0H` 주식예상체결, `0J` 업종지수, `0U` 업종등락, `0E` 주식시간외호가, `0F` 주식당일거래원, `0G` ETF NAV, `0g` 주식종목정보, `0m` ELW 이론가, `0u` ELW 지표, `0w` 종목프로그램매매, `0I` 국제금환산가격 | | | names [R]; `0F` 당일거래원 exists with 57 field ids [V:A26] (title of a search-result link, nothing more was read) | no |
| `02` | 조건검색 real-time push (not registered through REG) | | [R] | no |

There is no real-time type for rankings; `ka10027` and friends are polled [V:A10].

### 5.8 Field-id tables

General value conventions [R] unless tagged: every value is a string; times `HHMMSS`; prices signed;
rates like `"-0.24"`.

#### `00` 주문체결

| FID | Meaning | Values / notes | Conf. |
|---|---|---|---|
| 9201 | 계좌번호 | | [V:D1] |
| 9203 | 주문번호 | zero-padded string; with 909 it is the dedupe key | [V:A20,D1] |
| 9205 | 관리자사번 | | [R] |
| 9001 | 종목코드,업종코드 | may be `A005930` | id [V:D1] only (not restated for `00` in the skeptic pass); prefix [R] |
| 912 | 주문업무분류 | `JJ` = stock order | id [V:D1]; value [V:L1] (legacy product only) |
| 913 | 주문상태 | Korean text for the order's progress stage: `접수`, `확인`, `체결` in the blog; `취소`, `거부` from the document copy only. **For logs and alert text only**: the wording can change | meaning and the three examples [V:A20]; value set [C:13] |
| 302 | 종목명 | | [V:D1] |
| 900 | 주문수량 | | [V:D1] only (not reproduced) |
| 901 | 주문가격 | `0` for market orders [R] | [V:D1] only (not reproduced) |
| 902 | 미체결수량 | `902 == 0` means the order is complete | [V:A20] |
| 903 | 체결누계금액 | | [V:L1] (legacy product only; not seen in a REST source) |
| 904 | 원주문번호 | identifies the original order on modify / cancel events | [V:A20] |
| 905 | 주문구분 | text with sign: `+매수`, `-매도`, `매수정정`, `매도정정`, `매수취소`, `매도취소` | name [V:D1]; values [R] |
| 906 | 매매구분 | text: `보통`, `시장가`, ... | [R] |
| 907 | 매도수구분 | direction of the order; `1` 매도, `2` 매수 | field [V:A20]; the value mapping is document copy only [V:D1], not re-confirmed. The side comes from our own order row keyed by 9203; 907 is a cross-check |
| 908 | 주문/체결시간 | `HHMMSS` | [R] |
| 909 | 체결번호 | empty until a fill; several events per order, dedupe on (9203, 909) | [V:A20] |
| 910 | 체결가 | per the blog it belongs to this event | id [V:D1,A20]; semantics [C:13] |
| 911 | 체결량 | per the blog the quantity added by THIS event ("이번 이벤트에서 붙은 분량"); cumulative per order in recall. **Never add it up** | id [V:D1,A20]; semantics [C:13] |
| 914 / 915 | 단위체결가 / 단위체결량 | split-fill detail ("분할 체결 상세"): price and quantity of this fill | names [V:A20]; semantics [C:13] |
| 10 / 27 / 28 | 현재가 / 매도호가 / 매수호가 | signed | [R] |
| 938 / 939 | 당일매매수수료 / 당일매매세금 | | [R] |
| 919 | 거부사유 | a value here marks a rejection, not a fill | [V:A20]; the recalled example below shows `"0"` on a normal acceptance [R] |
| 920 / 921 | 화면번호 / 터미널번호 | | [R] |
| 922 / 923 | 신용구분 / 대출일 | | [R] |
| 2134 / 2135 / 2136 | 거래소구분 (`0` 통합, `1` KRX, `2` NXT) / 거래소구분명 / SOR여부 | | [R] |
| 10010 | 시간외단일가_현재가 | **deleted on 2026-09-12** | [C:4] |

Reconstructed example (recall; values illustrative)

```json
{"trnm":"REAL","data":[{"type":"00","name":"주문체결","item":"005930","values":{
 "9201":"1111111111","9203":"0000018","9205":"","9001":"A005930","912":"JJ","913":"접수","302":"삼성전자",
 "900":"1","901":"0","902":"1","903":"0","904":"0000000","905":"+매수","906":"시장가","907":"2","908":"094022",
 "909":"","910":"","911":"","10":"+60700","27":"+60700","28":"-60000","914":"","915":"","938":"0","939":"0",
 "919":"0","920":"","921":"0000000000","922":"00","923":"00000000"}}]}
```

Handling (design)

- Treat every `00` event as "something changed for order 9203": store the raw frame, update the order
  row from 902, and schedule an immediate REST reconcile (`ka10075`, `ka10076`, `kt00018`).
- State never comes from the 913 text [V:A20]. 913 is stored and shown; an unknown text (compared
  after `.strip()`) triggers a reconcile. Completion is `902 == 0`; a non-empty 919 other than `"0"`
  is a rejection signal that raises an alert and a reconcile. Everything is confirmed by REST.
- Record a fill row only when 909 is non-empty, keyed on (trade date, 9203, 909). The same event can
  be delivered again after a reconnect [V:A20]; the key is the guard against double counting.
- Fill size: 915 when present, otherwise the change of 902 against the previous event of that order.
  Never derive it from 911 and never add 911 up: its meaning is disputed [C:13]. Because 910 / 911 /
  914 / 915 are unconfirmed, the booked position always comes from REST.
- Side: from our own order row keyed by 9203. 907 and 905 are cross-checks; a mismatch blocks order
  entry for that symbol and raises an alert.
- A modify or cancel produces events for the NEW order number with 904 pointing at the original.

#### `04` 잔고

| FID | Meaning | Conf. |
|---|---|---|
| 9201 | 계좌번호 | [R] |
| 9001 | 종목코드,업종코드 (may be `A`-prefixed) | id [V:A20]; prefix [R] |
| 302 | 종목명 | [R] |
| 10 | 현재가 (signed) | [R] |
| 930 | 보유수량 (the quantity after the fill) | [V:A20,D1] |
| 931 | 매입단가 (average purchase price) | [V:A20,D1] |
| 932 | 총매입가 (당일누적) | [V:A20,D1] |
| 933 | 주문가능수량 (differs from 930; the ceiling for a sell) | [V:A20,D1] |
| 945 / 946 | 당일순매수량 / 매도매수구분 | [R] |
| 950 | 당일총매도손익 | [V:A20] |
| 951 | the orchestrator prior says 예수금; the researcher recalls "Extra Item"; the blog's table has no 951 | [C:3], both readings [R] |
| 27 / 28 / 307 | 매도호가 / 매수호가 / 기준가 | [R] |
| 8019 | 손익률 | [R] |
| 917 / 916 / 957 / 958 / 918 / 959 | 신용구분 / 대출일 / 신용금액 / 신용이자 / 만기일 / 담보대출수량 | [R] |
| 990 | 당일실현손익(유가) | [V:A20,D1] |
| 991 / 992 / 993 | 당일실현손익률(유가) / 당일실현손익(신용) / 손익률(신용) | [V:A20] |
| 924 | Extra Item | [R] |

- `04` arrives only when a fill changes a position: not on plain order acceptance and not on price
  movement [V:A20,D1].
- `04` carries no cash figure [R]. **Never read cash from `04`**; cash comes from `kt00001` (design, [C:3]).
- Use `04` only as a trigger for a `kt00018` reconcile and as a cross-check: 930 against `rmnd_qty`,
  and 933 (not 930) against `trde_able_qty` [V:A20] (design).

#### `0B` 주식체결

| FID | Meaning | Format / notes | Conf. |
|---|---|---|---|
| 20 | 체결시간 | `HHMMSS` | [V:A19] |
| 10 | 현재가 | KRW, signed (`"+72000"`) | [V:A19] |
| 11 | 전일대비 | signed | [R]: tagged from the blog in the first pass, not reproduced in the skeptic pass; matches the legacy numbering |
| 12 | 등락율 | signed percent | [R], as 11 |
| 27 / 28 | (최우선)매도호가 / 매수호가 | signed | [R], as 11: one summary said explicitly that 27 / 28 could not be confirmed |
| 15 | 거래량 of this tick | signed; `+` buy-initiated, `-` sell-initiated | [V:A19] |
| 13 | 누적거래량 | | [V:A19,G1] |
| 14 | 누적거래대금 | unit UNKNOWN; a blog warns that value-type fields use different units | [R]; warning [V:A19] |
| 16 / 17 / 18 | 시가 / 고가 / 저가 | signed | [R] |
| 25 | 전일대비기호 | `1` 상한, `2` 상승, `3` 보합, `4` 하한, `5` 하락 | [R] |
| 26 / 29 / 30 / 31 / 32 | 전일거래량대비 / 거래대금증감 / 전일거래량대비(비율) / 거래회전율 / 거래비용 | | [R] |
| 228 | 체결강도 | percent, two decimals | [V:A19] |
| 290 | 장구분 | `1` 장전시간외, `2` 장중, `3` 장후시간외 | [V:A19] |
| 311 | 시가총액(억) | | [R] |
| 567 / 568 | 상한가발생시간 / 하한가발생시간 | | [R] |
| 9081 | 거래소구분 | `1` KRX, `2` NXT | [R] |
| 620, 691, 851, 1030 to 1032, 1071, 1072, 1313 to 1316, 1890 to 1892 | 당일거래평균가 and other derived fields | ignore in v1 | [R] |

v1 reads 20, 10, 15, 13 and 290 from `0B`. Best bid and ask come from `0D` (41 / 51) or a `ka10004`
snapshot, not from 27 / 28, until a capture confirms those two ids (design).

#### `0D` 주식호가잔량

| FID | Meaning | Conf. |
|---|---|---|
| 21 | 호가시간 `HHMMSS` | [V:A19] |
| 41 to 50 | 매도호가 1 to 10 (41 = best ask) | [V:A19,G22]; 41 = 매도최우선호가 [V:G1] |
| 51 to 60 | 매수호가 1 to 10 (51 = best bid) | [V:A19,G22] |
| 61 to 70 | 매도호가수량 1 to 10 | [V:A19,G22] |
| 71 to 80 | 매수호가수량 1 to 10 | [V:A19,G22] |
| 81 to 90 / 91 to 100 | 매도 / 매수 호가 직전대비 1 to 10 | [R] |
| 121 / 122 | 매도호가총잔량 / 직전대비 | 121 [V:A19]; 122 [R] |
| 125 / 126 | 매수호가총잔량 / 직전대비 | 125 [V:A19]; 126 [R] |
| 23 / 24 | 예상체결가 / 예상체결수량 | [R] |
| 128 / 129 / 138 / 139 | 순매수잔량 / 매수비율 / 순매도잔량 / 매도비율 | [R] |
| 200 / 201 / 238 / 291 to 295 / 299 | expected-price derived fields | [R] |
| 13 / 215 / 216 | 누적거래량 / 장운영구분 / 투자자별 ticker | [R] |
| 6044 to 6063 | KRX-only sizes per level | [V:A19,G22] |
| 6066 to 6085 | NXT-only sizes per level | [V:A19,G22] |
| 6086 / 6087 | NXT total sizes | [V:A19,G22]; which is ask and which is bid [R] |

Prices and sizes live in different number bands, 20 apart [V:A19]. Build the book from 41 to 80, but
do not assume that 61 to 80 are the consolidated sizes: KRX-only and NXT-only sizes arrive in 6044 to
6087, and the blog calls reading the base band as whole-market size "an illusion" [V:A19]. What 61 to
80 cover depends on the venue of the registered item (plain code, `_NX`, `_AL`). v1 registers plain
KRX codes and treats the sizes as an indication only until a capture shows what they are (design).

#### `0s` 장시작시간

| FID | Meaning | Conf. |
|---|---|---|
| 215 | 장운영구분: one character, table below; **case-sensitive** (`s` and `S` are different events, so never apply `.upper()`) | [V:A21] |
| 20 | 체결시간 `HHMMSS` | [V:A21] |
| 214 | 장시작예상잔여시간 `HHMMSS` | [V:A21] |

| 215 | Meaning | Conf. |
|---|---|---|
| `0` | 장시작 전 알림 (from 08:40; repeated as a countdown) | code [V:A21,D1]; time and repetition [R] |
| `3` | 장시작 (09:00) | [V:A21,D1] |
| `2` | 장마감 알림 (from 15:20; repeated) | [V:A21,D1] |
| `4` | 장마감 (15:30) | [V:A21,D1] |
| `8` | 정규장 마감 (after 15:30 as received from the exchange) | [V:D1] |
| `9` | 전체장 마감 (after 18:00 as received from the exchange) | [V:D1] |
| `a` / `b` | 시간외 종가매매 시작 (15:40) / 종료 (16:00) | [V:D1] |
| `c` / `d` | 시간외 단일가 시작 (16:00) / 종료 (18:00) | [V:D1,A21]: still listed in the spec-derived table of 2026-11, so do not treat them as removed; whether they are still pushed after 2026-09-14 is unknown [C:22] |
| `e`, `f`, `o`, `s` | derivatives-market events | [V:D1] |
| `P` / `Q` | NXT 프리마켓 시작 / 종료 알림 | [V:D1] |
| `R` / `S` | NXT 메인마켓 시작 / 종료 알림 | [V:D1] |
| `T` / `U` | NXT 에프터마켓 단일가 시작 / 에프터마켓 시작 알림 | [V:D1,A21] |
| `V` | NXT 에프터마켓 종료 알림 | [V:D1,A21]; a second recollection says `W`, for which no source exists [C:22] |
| `G`, `H`, `I`, `J`, `X`, `Y` | 사이드카 발동 / 해제, reportedly added to the guide between October and December 2026; which letter means what is UNKNOWN | existence [V:G13] in the first pass; two skeptic searches found no source |

- The blog's table has exactly the 21 values above (0, 3, 2, 4, 8, 9, a, b, c, d, e, f, o, s, P, Q, R,
  S, T, U, V) [V:A21]. It is a transcription of the spec whose parser ran only against spec examples
  and fake messages, not a live capture; numeric order is not time order [V:A21]. `W` and the sidecar
  letters are unsourced reports: log them if they appear [C:22].
- Register `0s` with `refresh: "1"`, otherwise existing quote registrations are cut [V:A21]. The
  spec's own REG request example for `0s` is reported broken (`data` is null, stray `- item` /
  `- type` keys) and must not be copied [V:A21].
- The spec does not say that the current phase is pushed right after registration [V:A21]. Derive the
  phase at start-up and after every reconnect from the clock and the trading calendar, and accept "a
  `0B` tick with 290 = `2`" as proof of the regular session. One project gates order evaluation on
  "`0s` 215 = `3` seen OR `0B` 290 = `2` seen" [V:G23].
- `0s` is pushed only on trading days, and Kiwoom REST has no holiday API [V:G3]. Holidays come from our
  own calendar.
- Unknown code: log and ignore; never crash the session state machine (design).

#### `1h` VI발동/해제

| FID | Meaning | Values | Conf. |
|---|---|---|---|
| 9001 | 종목코드 | the filter key | [V:D1,A28] |
| 302 | 종목명 | | [V:D1] |
| 13 / 14 | 누적거래량 / 누적거래대금 | | [V:D1] |
| 9068 | VI발동구분 | **the VI kind, not a triggered / released flag**: `1` 정적 VI, `2` 동적 VI, `3` 동적+정적 VI, `4` VI 연장 (the `4` was added by the 2026-09 change notice) | id [V:D1,A28]; values [V:A28,A13] |
| 9008 | KOSPI, KOSDAQ, 전체 구분 | | id [V:D1]; values UNKNOWN |
| 9075 | 장전구분 | | [V:D1] |
| 1221 | VI발동가격 | | [V:D1] |
| 1223 | 매매체결처리시각 | `HHMMSS` | [V:D1] |
| 1224 | VI해제시각 | `HHMMSS`; the release time is read from the data, never computed as trigger + 120 s [V:A28] | id [V:D1] |
| 1225 | VI적용구분 | text `정적` / `동적` / `동적+정적` (the same information as `ka10054` `viaplc_tp`) | [V:D1,A28] |
| 1236 / 1237 | 기준가격 정적 / 동적 | | [R] |
| 1238 / 1239 | 괴리율 정적 / 동적 | | [R] |
| 1489 | VI발동가 등락율 | | [R] |
| 1490 | VI발동횟수 | | [V:D1] |
| 9069 | 발동방향구분 | sample value `"1"`; `1` 상승, `2` 하락 in recall | id [V:D1,A28]; values [R] |
| 1279 | Extra Item | | [V:D1] |

Ids tagged [V:D1] alone (302, 13, 14, 9008, 9075, 1221, 1223, 1224, 1490, 1279) come from the document
copy and were not reproduced in the skeptic pass.

Registration is per symbol in the spec example (`'type':'1h', 'item':'005930'`) [V:D1], but one source
says `1h` data can arrive for all symbols regardless of registration, so filter on 9001 and keep the
handler cheap [V:A28]. How a release frame is marked is UNKNOWN (needs the official spec).

v1 rule (design; corrected in the skeptic pass): **any** `1h` frame for a symbol pauses new orders for
that symbol. 9068 is never read as "released": `2` means a dynamic VI. Resume only when both hold:
(a) the release time has passed, taken from 1224 of the latest frame or from `ka10054`
`virelis_time`, or, when neither parses, a configurable pause (default 5 minutes) has elapsed; (b) a
normal `0B` tick with 290 = `2` has been seen for the symbol after that time. A later `1h` frame for
the symbol restarts the pause.

### 5.9 Limits and session rules

| Fact | Conf. |
|---|---|
| One WebSocket session per account (token) | [V:O1]; a third-party summary of official guidance as of 2026-11-24 says the same [V:A19,A33] |
| A second login with the same app key ends the older session, which first receives `{"trnm":"SYSTEM","code":"R10001","message":"동일한 App key로 접속이 되었습니다. 기존 세션은 종료 됩니다."}` | [R]; two searches found no source. Do not key behaviour on the exact code or text |
| Registration cap: 100 codes per `grp_no`, 100 symbols in total, or 200 symbols per session (the best-sourced value) | [C:21] |
| 10 real-time condition searches per session | [V:A19,A33] (same summary as the 200-symbol figure) |
| `grp_no` at most 4 characters | [V:A19] |
| Whether a live socket survives the expiry or the re-issue of its token | UNKNOWN |
| Missed `00` / `04` events are not replayed after a reconnect; the `0s` phase is not restored for a bot that reconnects mid-session | first part [R]; `0s` [V:A21] |
| A real-time price can be missing for a symbol; fall back to a REST quote | [V:X0] (reported by one project, k6) |
| Close codes, idle timeout, daily server-side disconnect | UNKNOWN |

### 5.10 Client lifecycle (design)

1. Obtain a valid token from the token manager (never issue one just for the socket).
2. Connect; send `LOGIN`; wait for the reply with a 10 s timeout. Non-zero `return_code`: close,
   classify with `kw_error_codes`, apply section 6.5 (8050, 8052 and environment mismatches stop everything).
3. REG group `"1"` (`00`, `04`) with `"item": []`, then `0s` in its own REG message, then the quote
   groups in chunks: always `refresh: "1"`, one control message in flight at a time, at least 300 ms
   apart, checking `return_code` of every reply (tolerant of `0` and `"0"`). If the account REG is
   refused, retry once with `"item": [""]`; if both fail, alert and fall back to REST polling of
   `ka10075` / `ka10076`.
4. Receive loop, branching at the top on control reply / `PING` / `REAL` [V:A19]: `PING` is echoed
   first, as the raw text received; `REAL` iterates `data[]` and dispatches on `type`; control replies
   resolve the pending future; `SYSTEM` and unknown `trnm` are logged, and a session-termination
   notice raises an alert.
5. Watchdog (a design guess: no PING interval is known). During the regular session with at least one
   quote registration, no frame of any kind for `ws.silence_timeout_s` (default 90) forces a
   reconnect. Outside those conditions only PING traffic is expected, so the threshold is 10 minutes.
   If two watchdog reconnects in a row received no frame at all, double the threshold and alert
   instead of looping. Fix the values after probe P10 has measured the PING cadence.
6. Reconnect: exponential backoff with jitter from 1 s to 60 s, reset after a connection that lasted
   more than 60 s; refresh the token first when it is near expiry; LOGIN; REG the full desired set from
   local state. After a `SYSTEM` frame, an unknown `trnm` or an unexpected close within a minute of
   LOGIN, assume a duplicate-session kick (the `R10001` frame is recall only): do not reconnect
   immediately, alert and back off for minutes, otherwise two processes kick each other forever.
7. After every (re)connect run the REST reconcile of section 4.26 before the agent may trade again.
8. Planned reconnect in the pre-market job with a fresh token, so the socket never outlives its token.
9. Subscribe to at most 100 distinct symbols in total (holdings first, then watch list). The cap is a
   config value; 100 is safe under every version of [C:21].
10. Persist raw `00` / `04` / `0s` / `1h` frames and a sample of `0B` / `0D` frames in a
    `ws_raw_events` table; every unknown field id, `trnm` or 215 code is logged and never raises.

---

## 6. Rate limits and errors

### 6.1 Limits

Official baseline, production and mock

| Scope | Limit | Conf. |
|---|---|---|
| Production, domestic stocks, order TRs | 5 calls per second per account (token) | [V:O1] |
| Production, domestic stocks, query TRs | 5 calls per second per account (token); "TR별 한도는 API 가이드 각 API 상세 화면에서 확인" | [V:O1] |
| Mock, domestic stocks | **1 call per second per TR** per account (token) | [V:O1] |
| WebSocket | 1 session per account (token); "세션 당 실시간 시세 200종목" as summarised from the same page | [V:O1]; the symbol cap is [C:21] |
| Granularity | limits apply per api-id (the 1700 message names the API ID; different TRs add up to more throughput); unlike KIS, which pools per app key | [V:A3,G6,G1] |
| Aggregate cap across TRs of one token | UNKNOWN | UNKNOWN |
| Per-minute or per-day cap | none in the official text; "20 per second, 40,000 per day" in third-party documents is treated as stale | [V:O1]; stale claim [V:G26] |
| Stability | limits can change without notice | [V:A4] |
| US stocks (not used in v1) | a separate table on the same page: order 10/s, query 5/s, currency exchange 1/s; peak time 09:00 to 10:00 KST 3/s; category caps 50/s and 20/s; symbol list 5 per minute. No time-of-day rule is shown for domestic stocks | [V:O1] |

Reductions announced in late 2026 (all reported by third parties that cite Kiwoom portal notices; the
notices themselves were not read: one consolidator search and three direct skeptic searches could not
find them)

| Notice | Effective | Change | Scope | Conf. |
|---|---|---|---|---|
| 2026-10-27 | 2026-10-29 (Thu) 18:00 KST | 5/s to 3/s | `kt00018` only | [V:G7,G18,G29] |
| 2026-11-09 ("국내주식 계좌TR 19개 유량제어 변경") | 2026-11-12 18:00 | 5/s to **1/s**; exceeding it "조회가 제한됩니다" | 19 domestic account TRs. The list is an image nobody quoted. Confirmed member: `kt00004`. Shown at 1/s on the API guide afterwards: `kt00001`, `kt00007`, `kt00018` | [V:G4,G5,G3] |
| 2026-12-09 ("국내주식 시세/차트 TR 유량제어 일시 감축 안내") | 2026-12-09 evening | 5/s to **3/s**, "temporary", restore date to be announced | about 50 quote and chart TRs. Named: `ka10081`. One project's list: `ka10004`, `ka10060`, `ka10066`, `ka10080`, `ka10081`, `ka10082`, `ka10083`, `ka10086`, `ka10094`, `ka11081`, `ka20005`, `ka20006`, `ka20007` | [V:G4,G3,G13] |
| still 5/s in mid-November 2026 | | | `ka10099`, `au10001`, "others" | [V:G4] |
| release note of a third-party client | as of 2026-12 | "account TR 1 per second" given as the policy | account TRs | [V:G13] |
| community measurement (not a notice) | | about 1 call/s per TR sustainable, burst of about 2 | environment not stated, possibly mock; one project serialises its whole account path at 1.1 s | [V:G1,A3,G5] |

The orchestrator prior ("about 5 requests per second") is therefore out of date for account and quote
TRs [C:5]. Still open after the skeptic pass: whether `kt00018` is one of the 19 (3/s or 1/s), the
member lists of both groups, and whether the measured 1 call/s also applies to production quote TRs.

### 6.2 What a violation looks like

| Signal | Value | Conf. |
|---|---|---|
| HTTP status | 429 | [V:G6,A3] |
| Body `return_code` | 5 | [V:G6,A3] |
| Body `return_msg` | `허용된 요청 개수를 초과하였습니다[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080]` (literal from a log; the same message with `유량=1, API ID=ka10027` on mock) | [V:G6,G14] |
| `유량=N` | the limit applied to that API ID: `유량=5` for `ka10080` before December, `유량=1` for `ka10027` on mock | [V:G6,G14] |
| HTTP 200 with an over-limit message | also happens | [V:G5] |
| `Retry-After` header | not reported by anyone | UNKNOWN |
| Penalty after repeated violations | the 11-09 notice says queries "are restricted", no duration | UNKNOWN |
| Related codes | 1700 API 요청 개수 초과, 1701 전체, 1702 그룹 | [V:A2] |
| Retrying | "1700 계열 한도 초과에 재시도를 걸면 스스로 한도를 더 태웁니다": a 1700 is solved by spacing the calls, not by retrying | [V:A2,A3] |

### 6.3 Limiter configuration (design)

One process-wide async limiter keyed by `(mode, api_id)` with a sliding one-second window, plus a small
global spacing. No bursts. Every page of a paged query and every retry passes through it. The dashboard
backend and scripts must not call Kiwoom themselves: a second process with the same key shares the
quota and breaks the limiter [V:G1].

```yaml
kiwoom_limiter:
  window_seconds: 1.0
  global_min_spacing_ms: 200          # precedent in one project [V:G4]
  learn_from_1700: true               # parse "유량=N, API ID=X" and lower the stored limit
  step_down_without_yuryang: 1        # a 1700 without a 유량 value: 1 call/s for that api-id for the day
  mock:
    default: { per_sec: 1, spacing_ms: 1100 }
  real:
    default: { per_sec: 3, spacing_ms: 350 }      # any api-id not listed below
    account: { per_sec: 1, spacing_ms: 1100,
               api_ids: [kt00001, kt00004, kt00018, ka10075, ka10076, kt00007, kt00009, ka10074, ka10085, ka00001] }
    quote:   { per_sec: 3, spacing_ms: 350,
               api_ids: [ka10001, ka10004, ka10080, ka10081, ka10100, ka10027, ka10030, ka10032] }
    master:  { per_sec: 5, spacing_ms: 250, api_ids: [ka10099] }
    order:   { per_sec: 5, spacing_ms: 250, api_ids: [kt10000, kt10001, kt10002, kt10003] }
  token:
    min_seconds_between_issue_requests: 600
```

Spacing precedents: 350 ms for 3/s and 1.1 s for 1/s [V:G4,G5]. Surface every 1700 on the dashboard
with the reported `유량` value so a silent server-side change is visible at once.
Caution (skeptic pass): the 3/s class for quote TRs follows third-party reports of the 2026-12-09
notice, while an unofficial wrapper README and the AlgoLab 429 article report a measured sustainable
rate of about 1 call/s per TR with a burst of about 2 (environment not stated, possibly mock)
[V:G1,A3]. Keep `learn_from_1700` on, never answer a 1700 with an immediate retry [V:A2], and prefer a
conservative profile (`real.quote.per_sec: 1`) for the first production days, until the per-TR pages
of the API guide have been read (design).

### 6.4 Error envelope and classification order

| Fact | Conf. |
|---|---|
| Errors frequently come back as HTTP 200 with a non-zero `return_code` | [V:A2,A11] |
| `return_code` is a coarse, lumped category (for example 3); the detailed 4-digit code sits in `return_msg` in square brackets, for example `인증에 실패했습니다[8001:app key와 secret key 인증에 실패했습니다]`; the official client extracts it by regex | [V:A2,G1] |
| The top-level `return_code` can itself be the four-digit code: the official client also treats `return_code == 8005` as the token signal | [V:A2] |
| On the WebSocket the code appears as text of the form `CODE=8005` | [V:A2] |
| A call on the wrong path for its api-id can still answer HTTP 200, so `return_code` is always checked | [V:A10] |
| `return_code` 2 with `입력 값 오류입니다[1501:API ID가 Null이거나 값이 없습니다]` | [V:G10] |
| `return_code` 3 with HTTP 200 for an invalid or expired token (8005) | [V:G1,A2] |
| `return_code` 5 with HTTP 429 for rate limiting | [V:G6,A3] |
| `return_code` 20 with `[2000](571489:...)` for an account-business rejection | [V:G3] |
| The categories are not reliable: one blog says `return_code` 3 lumps app-key errors, token expiry and limit excess together ("전부 같은 3 으로 보입니다"), while the same article gives 5 for limit excess | [C:24] |
| An expired token may also surface as HTTP 401 | [C:17] |
| 8050 on au10001 arrives with HTTP 403 | [V:G3]; not re-found, and no skeptic result mentions 403 |
| During maintenance `/oauth2/token` can return an HTML page instead of JSON | [V:X0] (k6; page not pinned down) |

Classification order (design): (1) body is not JSON: maintenance / transport class; (2) 4-digit code in
`return_msg` (`kw_error_codes`); (3) a top-level `return_code` that is itself four digits
(`kw_detail_code`, section 3.7); (4) business code in parentheses; (5) `return_code` category; (6) HTTP
status. Keep all of them in the log record.

### 6.5 Error-code table with retry class

Retry classes proposed for the client

- **RS** = retry safely: the gateway refused the request before executing it. Bounded retries after the
  stated wait or fix. For order TRs see section 6.6 before applying it.
- **RQ** = retry only idempotent queries; never an order TR.
- **NR** = never retry automatically: fix the cause, or a human decides.

The official table has 37 codes [V:G1]. The table below has 38 rows: 8052 was added in the skeptic
pass from a wikidocs page [V:B10], and membership of 1701, 1903, 8104 and 8200 is inferred from
third-party groupings. The count therefore says nothing about completeness.

| Code | Message | Conf. | Class | Action |
|---|---|---|---|---|
| 1501 | API ID가 Null이거나 값이 없습니다 | [V:G10] | NR | bug in our request |
| 1504 | 해당 URI에서는 지원하는 API ID가 아닙니다 | [V:D1] | NR | wrong path for the api-id |
| 1505 | 해당 API ID는 존재하지 않습니다 | [V:D1] | NR | bug, or a removed TR |
| 1511 | 필수 입력 값에 값이 존재하지 않습니다. 필수입력 파라미터={?} | meaning [V:D1]; wording [R] | NR | bug; the message names the field |
| 1512 | Http header에 값이 설정되지 않았거나 읽을 수 없습니다 | [V:D1] | NR | bug |
| 1513 | Http Header에 authorization 필드가 설정되어 있어야 합니다 | [V:D1] | NR | bug |
| 1514 | 입력으로 들어온 Http Header의 authorization 필드 형식이 맞지 않습니다 | [V:D1] | NR | bug |
| 1515 | Http Header의 authorization 필드 내 Grant Type이 미리 정의된 형식이 아닙니다 | meaning [V:D1]; wording [R] | NR | must be `Bearer` |
| 1516 | Http Header의 authorization 필드 내 Token이 정의되어 있지 않습니다 | meaning [V:D1]; wording [R] | NR | bug |
| 1517 | 입력 값 형식이 올바르지 않습니다 | meaning [V:D1]; wording [R] | NR | bug |
| 1687 | 재귀 호출이 발생하여 API 호출을 제한합니다 | [V:D1,G2] | RQ | back off at least 2 s, at most 2 retries [C:19] |
| 1700 | 허용된 요청 개수를 초과하였습니다 (detail: 유량=N, API ID=X) | [V:G6,G14,A3] | RS | never an immediate retry [V:A2]: lower the stored limit from `유량`, re-queue through the limiter after the window has cleared (at least 1.1 s), at most 3 tries in total |
| 1701 | whole-service request count exceeded ("전체" in the blog's family list: 1700 API, 1701 전체, 1702 그룹); exact wording unknown | [V:A2,G1] | RS | as 1700 |
| 1702 | 허용된 그룹 요청 개수를 초과하였습니다 (WebSocket REG bursts) | [V:A19] | RS | pace REG messages |
| 1901 | 시장 코드값이 존재하지 않습니다. 종목코드={?} | [V:D1] | NR | bad market or symbol |
| 1902 | 종목 정보가 없습니다. 입력한 종목코드 값을 확인바랍니다. 종목코드={?} | [V:D1] | NR | bad symbol or wrong suffix; drop the symbol |
| 1903 | wording unknown; grouped with 1902 | [V:G8] | NR | as 1902 |
| 1999 | 예기치 못한 에러가 발생했습니다. 실패사유={?} | [V:D1] | RQ | at most 2 retries with backoff; orders reconcile first |
| 8001 | App Key와 Secret Key 검증에 실패했습니다 (a blog quotes `인증에 실패했습니다[8001:app key와 secret key 인증에 실패했습니다]`) | [V:D1,A2] | NR | halt, alert |
| 8002 | App Key와 Secret Key 검증에 실패했습니다 (with 실패사유) | [V:D1] | NR | halt, alert |
| 8003 | Access Token을 조회하는데 실패했습니다 | [V:D1] | RS (queries only) | re-issue once, retry once. Our extension: the official client does not retry it automatically [V:A2] |
| 8005 | Token이 유효하지 않습니다 (bracket code, or the top-level `return_code` itself) | [V:A2] | RS | re-issue once, retry once; if it persists, suspect another process with the same app key |
| 8006 | Access Token을 생성하는데 실패했습니다 | [V:D1] | RQ | issuance only: retry after the issuance interval, at most 2, then alert |
| 8009 | Access Token을 발급하는데 실패했습니다 | [V:D1] | RQ | as 8006 |
| 8010 | Token을 발급받은 IP와 서비스를 요청한 IP가 동일하지 않습니다 | meaning [V:A2,D1]; wording [R]; a second summary reads it as "calling from a place that is not registered" [C:16] | RS once (queries only) | compare the egress IP with the registered list; re-issue from this host once; a repeat means the egress IP is unstable or unregistered: halt, alert. The official client files it under device authentication and does not retry [V:A2] |
| 8011 | Access Token을 발급하는데 실패했습니다 (grant_type missing) | [V:D1] | NR | bug |
| 8012 | Access Token을 발급하는데 실패했습니다 (grant_type의 값이 맞지 않습니다) | [V:D1] | NR | bug |
| 8015 | Access Token을 폐기하는데 실패했습니다 | [V:D1] | NR | log only |
| 8016 | Token 폐기 실패: Token이 입력값에 없음 | meaning [V:D1]; wording [R] | NR | bug |
| 8020 | appkey 또는 secretkey가 없습니다 | meaning [V:D1]; wording uncertain | NR | configuration |
| 8030 | 투자구분(실전/모의)이 달라서 Appkey를 사용할 수가 없습니다 | meaning [V:A2]; wording [R] | NR | halt: key and host disagree |
| 8031 | 투자구분(실전/모의)이 달라서 Token를 사용할 수가 없습니다 | meaning [V:A2]; wording [R] | RS once | discard the token, re-issue once, retry once, then halt: the official client's behaviour [V:A2]. A real mode mismatch is not fixed by a re-issue; align host and key ([C:18], resolved) |
| 8040 | 단말기 인증에 실패했습니다 | [V:D1] | NR | halt, alert |
| 8050 | 지정단말기 인증에 실패했습니다 (one project shows `[8050] 지정된 IP가 아닙니다`; a wikidocs page calls it a terminal-registration problem to fix in the portal) | [V:G3,G8,B10]; meaning [C:16] | NR | **halt immediately, stop issuing tokens**, alert; compare the egress IP with the registered list, then check the terminal registration in the portal |
| 8052 | IP 제한 (label from one wikidocs page; not in the document copy) | [V:B10] | NR | as 8050: halt, stop issuing tokens, alert; compare the egress IP with the registered list |
| 8103 | 토큰 인증 또는 단말기인증에 실패했습니다. 실패사유={?} | [V:D1] | RS once | re-issue once, retry once, then halt |
| 8104 | 모의투자 미지원 (third-party label) | [V:G1] | NR | TR not available on mock; never switch to production automatically |
| 8200 | 법인 미지원 (third-party label) | [V:G1] | NR | account type not supported |

Groupings reported for the official client (one blog quoting its `client.py`) [V:A2,G12]: token
errors 8003 / 8005 / 8006 / 8009 / 8015 / 8016; mode mismatch 8030 / 8031; device authentication
8010 / 8040 / 8050 / 8103 ("등록 단말·보안 설정 확인", retrying does not help). Automatic re-issue
plus one retry is allowed only for 8005, 8031 and 8103, and never a second time because the retry
option is off in the recursive call. A third-party hierarchy: token = `return_code` 3 / 8003 / 8005 /
8010 / 8103; environment mismatch = 8030 / 8031; rate limit = 429 / `return_code` 5 / 1700 to 1702;
request = 15xx + 1687; symbol = 1901 to 1903; unsupported = 8104 / 8200 [V:G1].

Order-system reason codes travel in parentheses inside `return_msg` and are a separate namespace
(`RC4058`, `571489`, `407022`, ...). No table of them was found; section 4.15 (e) lists the few seen.

### 6.6 Retry matrix by failure condition

Every cell of this matrix is our proposal (design). The facts it rests on are tagged in sections 6.2,
6.4 and 6.5; the two cells that depend on an unresolved conflict carry [C:20].

"Definite rejection" means: an HTTP response arrived and either its JSON body has a non-zero
`return_code` and no `ord_no`, or its status is 401, 403 or 429. "Ambiguous" means everything else that
is not a definite success.

| Condition | Query TR | Order TR (kt10000 to kt10003) |
|---|---|---|
| HTTP 429 / `return_code` 5 / 1700 to 1702 | RS, never immediately [V:A2]: lower the stored limit, re-queue through the limiter, at most 3 tries in total | definite rejection. One re-send after at least 1.1 s is allowed only when `orders.resend_on_rate_limit` is true; default **false** until the mock probe confirms that no order was created [C:20] |
| 8005 (bracket code or top-level `return_code`) / 8031 / 8103 | RS: single-flight re-issue, retry once | definite rejection. One re-send after the re-issue is allowed (`orders.resend_after_reauth`, default true): this is the official client's retry set [V:A2], [C:20] |
| 8003 / `return_code` 3 without a code / HTTP 401 | RS: single-flight re-issue, retry once (our extension) | definite rejection, **no automatic re-send**: outside the official client's retry set. The strategy may decide again in a later cycle |
| 8010 | RS: compare the egress IP, re-issue on this host, retry once; a repeat halts the loop | definite rejection, no automatic re-send (the official client does not retry it [V:A2]); a repeat halts trading |
| 8001 / 8002 / 8020 / 8030 / 8040 / 8050 / 8052 | NR: halt the loop, alert | NR: halt trading |
| 15xx / 8011 / 8012 / 8016 | NR: bug | NR |
| 1901 to 1903 | NR: drop the symbol | NR |
| 1687 | RQ: backoff, at most 2 | NR |
| 1999 | RQ: at most 2 with backoff | NR: treat as ambiguous, reconcile first |
| `[2000](...)` or any business rejection | not applicable | NR: definite rejection; the strategy may decide again in a later cycle |
| Timeout, connection reset or protocol error **before** any byte of the request was written | RQ | allowed to send (nothing left the process) |
| Timeout, connection reset, protocol error after the request was written; HTTP 5xx | RQ: exponential backoff with jitter, at most 3 | **NR: ambiguous.** State `UNKNOWN`, reconcile through `ka10075` / `ka10076` / WebSocket `00`, then decide |
| Body is not JSON (HTML maintenance page) | RQ with a long backoff (minutes); pre-reject new orders | NR: ambiguous if it answered an order; otherwise do not send |
| `return_code` 0 on an order without `ord_no` | not applicable | NR: ambiguous, reconcile |

Transport notes

- Kiwoom closes a connection after every 100 calls; a job that opened one connection per call lost
  responses from 2026-12-04 on, and a keep-alive session fixed it [V:G15]. Use one pooled
  `httpx.AsyncClient` with HTTP/1.1; a pooled connection may be dead when reused, so allow one
  transparent retry on `RemoteProtocolError` / `ReadError` for query TRs only (design).
- Timeouts (design; no official value): connect 5 s, read 10 s; WebSocket LOGIN reply 10 s.
- Never log the app key, secret, token or `authorization` header (design).
- An order can reach the server while the client gives up: one report has a `ReadTimeout` after
  2.02 s for an order that was accepted once [V:A27]. A read timeout on an order TR therefore always
  ends in state `UNKNOWN` and a query, never in a re-send. Do not configure method-based transport
  retries: every Kiwoom call is a POST, so such a setting re-sends orders [V:A27].

---

## 7. Mock versus production: differences and gotchas

### 7.1 Differences

| Aspect | Production (실전) | Mock (모의투자) | Conf. |
|---|---|---|---|
| REST host | `https://api.kiwoom.com` | `https://mockapi.kiwoom.com` | [V:O3,A23,G24] |
| WebSocket | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `wss://mockapi.kiwoom.com:10000/api/dostk/websocket` | [V:A19,D1] |
| App key and secret | pair from "계좌 App Key 관리" | a separate pair from "모의투자 App Key 관리" | [V:O2] |
| Key or token used on the other host | 8030 (app key) / 8031 (token) | same | [V:A2] |
| Venues | `KRX`, `NXT`, `SOR` | **`KRX` only**: `https://mockapi.kiwoom.com(KRX만 지원가능)` in the official guide's au10001 table | [V:O3]; also [V:G1,B1,G20]. "No NXT, no SOR" is our reading of "KRX만 지원가능", not a quote |
| Rate limit | per api-id, 1 to 5 calls/s (section 6.1) | 1 call/s per TR | [V:O1]; `유량=1` seen for ka10027 on mock [V:G14] |
| TR coverage | all | some TRs are unsupported and answer with 8104 (third-party label). Which ones: UNKNOWN | [V:G1] |
| Order acceptance hours | exchange sessions | outside the mock session orders fail with `[2000](RC4058:모의투자 장종료)` while queries keep working. The mock session hours are UNKNOWN | [V:G11] |
| Fills | real matching engine | simulated against live quotes; queue position, partial fills and latency are not representative | [R] |
| Commission | the account's real schedule (see `m2_fees_taxes_mock.md`) | about 0.35% per side on the legacy mock service (a page citing Kiwoom's mock notice, last edited 2023-11); nothing found for the REST mock in 2026 | [V:B11] dated; [C:35] |
| Sell-side transaction tax | statutory | the same dated page gives 제세금 0.23% for the legacy mock, which is not the statutory rate, so the mock may apply its own figure; UNKNOWN for the REST mock in 2026 | [V:B11] dated; UNKNOWN |
| Order types | section 4.15 | UNKNOWN beyond `0` and `3` | UNKNOWN |
| Condition search | supported | unverified by the projects that looked | [V:G1] |
| IP allow-list | enforced; a failure surfaces as 8010, 8050 or 8052 [C:16] | UNKNOWN; assume enforced | UNKNOWN |
| Account | real account | 상시 모의투자 account; participation is time-boxed and has to be renewed | [R] |
| Service retention | | logging in only to the mock server may get the service cancelled automatically | [C:23] |
| Real-time data | live | assumed to be the same live quotes; `00` / `04` events for mock orders are assumed to work the same way | [R] |

What the mock can and cannot validate (design)

| Mock can validate | Mock cannot validate |
|---|---|
| wire format, key names, list keys, paging, value formats | production rate limits (3/s and 1/s classes) and the penalty after violations |
| token issue, expiry format, error envelope | NXT / SOR routing, `_NX` / `_AL` behaviour of order and account TRs |
| order lifecycle: accept, modify, cancel, fill, reject; order-number chain | fill quality, slippage, partial-fill patterns |
| WebSocket LOGIN / PING / REG and the `00`, `04`, `0B`, `0D`, `0s` frames | real fees and taxes, settlement effects on `d2_entra` |
| our limiter at 1 call/s, our retry classes, our reconcile loop | TRs that answer 8104 on mock |

Consequences (design)

- `mode` is one configuration value that selects host, WebSocket URL and key pair together (section 1).
  In mock mode `dmst_stex_tp` is forced to `KRX` and `stex_tp` falls back from `"0"` to `"1"` if the
  server rejects it.
- Fees and tax are never hard-coded for accounting. Realised P&L comes from the API's own fields
  (`tdy_trde_cmsn`, `tdy_trde_tax`, `ka10074`), and the dashboard labels mock P&L as "mock fee schedule".
- A strategy that looks profitable on mock with 0.35% per side is conservative for production costs;
  one that depends on mock fill quality is not evidence of anything.
- Promotion to production is a separate, human-approved step: section 9 completed, production keys
  loaded on the VM only, first day read-only (token, `ka00001`, `kt00018`, `kt00001`, quotes), then
  one-share orders.

### 7.2 Gotchas

Protocol and parsing

1. Errors usually arrive as HTTP 200; test `return_code`, then the bracket code [V:A2,A11]. A call on
   the wrong path for its api-id can also answer HTTP 200 [V:A10].
2. `return_code` may be a number or a string such as `"0"` / `"0000"` [V:A2]; the top-level value is a
   lumped category (often 3) and can itself be a four-digit code such as 8005 [V:A2]; the categories
   alone do not identify the cause [C:24].
3. `lst_pric` is the lower limit price (하한가), `upl_pric` the upper limit [V:A6].
4. A price with a minus sign is not a negative price [R]; which fields carry signs differs per TR [C:8].
   Do not rely on daily bars being unsigned.
5. `kt00018` returns `A005930`, quote TRs return `005930`, integrated-venue queries return
   `005930_AL` [V:A15,O3,G2]. Normalise every code before comparing; a bare-code match silently drops
   rows [V:G2,G21].
6. Stock codes can contain letters; never strip non-digits [V:G17].
7. Keys can start with a digit (`250hgst`, `100stk_ord_alow_amt`) [V:A6,A14]; `ka10099` / `ka10100` use
   camelCase [V:A9].
8. Same name, different code sets: `mrkt_tp` is `0` / `10` / `8` on `ka10099` [V:A9], `000` / `001` /
   `101` on ranking TRs ([V:A30] for the sibling `ka10034`, [R] for ours), `0` to `4` on `kt00009` [R].
   `stex_tp` is `1` KRX / `2` NXT / `3` 통합 on market-data TRs [V:A30,A31,A32] and `0` 통합 / `1` KRX /
   `2` NXT on `ka10075` / `ka10076` [V:A16,A17]. `trde_tp` is an order-type code on `kt10000`, a side
   filter on `ka10075` requests [V:A16] and a Korean text in responses [R]. `qry_tp = "1"` means 종목 on
   `ka10076` and 체결 on `kt00009` [V:A16,A17]. Use one enum per TR, never a shared one.
9. `return_code` 0 with rows made only of empty strings happens (same-day chart before the close)
   [V:G2]; `return_code` 0 with a short page does not mean the end of data [V:A5].
10. Paging: duplicates at page boundaries, repeated `next-key` loops, and every page counts against
    the limit [V:B7,A5].
11. `trde_prica` in daily bars is in million KRW [V:A8]; units of other amount fields are [R].
12. Empty string means "no value", not zero [V:X0].

Change history that makes older material wrong

13. 2026-09-12 21:00: `ka10087`, `ka10098`, `trde_tp = 62` and real-time field 10010 were removed;
    `40` / `46` / `47` were added. The official example material had not caught up (it still listed
    `62`, lacked `40` / `46` / `47` and still shipped `ka10087` / `ka10098` examples) [V:A13], so even
    first-party material, and a starter kit built from it, can lag behind the portal.
14. Rate limits changed three times in the fourth quarter of 2026 (section 6.1); the changes took
    effect in the evening (18:00 on 2026-10-29 and 2026-11-12) [V:G4,G18].
15. Third-party documents still say "20 per second, 40,000 per day" [V:G26]; a wrapper README shows
    `dmst_stex_tp = "01"`, `trde_tp = "00"`, its own usage rather than wire values [V:G1]. Neither is
    used here.

Authentication and session

16. Do not hard-code a 24-hour token life; read `expires_dt` [V:A1,G9]. Do not mix in KIS
    (한국투자증권) material: general searches for "24 hours" and for the secret's field name mostly
    return KIS pages, where the name is `appsecret`.
17. Do not issue tokens in a loop: one project reports that repeated issuance ends in an account-level
    8050 lockout [V:G3] (single source, not re-found), and a crash-looping container would do exactly
    that. Persist and reuse the token.
18. The token is tied to the caller's IP (8010) [V:A2]; the VM needs a fixed egress IP that is
    registered in the portal [V:O2,A24,B10]. An IP problem can surface as 8010, 8050 or 8052 [C:16].
19. One WebSocket session per token [V:O1]. A second process (a laptop test, a second container, the
    dashboard) takes the session away from the trading process and shares its rate quota.
20. The WebSocket drops silently, a few minutes later, when a PING is not echoed [V:A22]; after a
    reconnect assume that nothing is registered until we send REG again [V:A19,A26]; `refresh: "0"`
    wipes earlier registrations [V:A19,A21].
21. `0s` does not replay the current market phase on registration [V:A21], and there is no holiday API
    [V:G3].

Transport

22. The server closes a connection after 100 calls; open-per-call clients lost responses from
    2026-12-04 [V:G15].
23. During maintenance `/oauth2/token` can answer with an HTML page [V:X0]. Treat a non-JSON body as
    "service unavailable", back off for minutes, and block new orders.

Orders and accounting

24. Order TRs are not idempotent and carry no client id [R]; a re-sent order is a second order
    [V:G2,G16]. An order can reach the server while the client times out [V:A27].
25. A limit price off the tick grid is rejected or fills at an unintended price [V:G1].
26. `ord_no` has leading zeros and changes on modify and cancel [V:A12].
27. Sizing a buy from `entr` gets rejected for high-margin symbols [V:A14]; a sell must be sized from
    `trde_able_qty`, which is not `rmnd_qty` [V:A15].
28. `04` balance events come only with fills, not with order acceptance [V:A20].
29. NXT after-market rejects market orders (`407022`) [V:G2] (not re-found); `SOR` is meaningful only
    in the regular session [V:A25]; ETF / ETN are not tradable in the KRX after-market yet [V:O6].
30. Rankings are recomputed periodically on the server; polling faster returns the same rows and only
    burns quota [V:A10].

Operations (design)

31. Never log the app key, secret, token or `authorization` header; redact them in stored raw requests.
32. All timestamps are KST without a zone marker; use `ZoneInfo("Asia/Seoul")` explicitly so the
    container's time zone does not matter.
33. Keep the mock and production SQLite files separate; a ledger that mixes them cannot be reconciled.

Added in the skeptic pass

34. A quantity of `"0"` is an instruction, not a number: `cncl_qty = "0"` cancels the whole remainder
    [V:A12,G7,G17] and, per one blog, `mdfy_qty = "0"` modifies it [C:38]. A zero produced by rounding
    or by a parsing bug would hit the entire order. Model "whole remainder" as an explicit flag and
    refuse a computed `"0"` (section 4.14).
35. Reusing a limit-order body for a market order leaves the old price in `ord_uv`; the blog calls it
    the most common accident [V:A11]. Build every order body from scratch.
36. `1h` field 9068 is the VI kind (static, dynamic, both, extension), not "triggered / released"
    [V:A28,A13]. Reading `2` as a release would resume orders on a dynamic VI trigger. `1h` frames can
    arrive for symbols that were never registered: filter on 9001 [V:A28].
37. `0D` sizes 61 to 80 are not necessarily the consolidated book: KRX-only and NXT-only sizes arrive
    in 6044 to 6087 [V:A19].
38. The account-type REG in the official Python sample uses `"item": []` [V:A20]; the spec's own REG
    example for `0s` is reported broken (`data` is null) and must not be copied [V:A21].
39. `kt00009` with `qry_tp = "0"` also returns orders that have not filled (`cntr_qty` 0) [V:A17].
    `ka10075` code cannot be reused for `ka10076` by changing only the api-id: the request field names
    differ [V:A16].
40. Credit orders live on another path (`/api/dostk/crdordr`, kt10006 to kt10009) [V:A11,D1]. The
    order-entry whitelist is exactly kt10000, kt10001, kt10003, plus kt10002 when it is enabled.
41. HTTP-client retry settings keyed on the method do not protect orders: every Kiwoom call is a POST,
    queries included, so a "retry POST" setting re-sends orders [V:A27].
42. A 1700 must not be answered with an immediate retry, which burns more of the limit [V:A2]. Space
    the calls; community measurements put the sustainable rate near 1 call/s per TR [V:G1,A3].

---

## 8. Confidence ledger

### 8.1 Where the evidence is strong and where it is not

Reminder: `[V]` means "a search summary of a current web page says so". Nothing was checked against the
official specification or the wire (section 0.1).

| Area | Supported by a source found this session | Still recall only | Conflicts |
|---|---|---|---|
| Hosts, token issue and revoke | hosts, `/oauth2/token`, request fields, `token` / `token_type` / `expires_dt` (official-guide snippet), 24-hour statement, IP list of at most 10, mock = KRX only (official-guide snippet), revoke path and body | `return_code` in the token success response, `api-id` header on the token call, `bearer` casing, the KST reading of `expires_dt`, what happens to an older token, the scope of a revoke | C6, C16, C17, C23 |
| Calling convention | POST for everything, `api-id` header, header names, paging through response headers, errors as HTTP 200 with the code in brackets, flat body, `return_code` as number or string | header lengths, response `api-id` echo, rows per page, the literal `Bearer` header form (not re-checked) | C7, C24, C31, C32 |
| Quotes and charts | paths, chart list keys, `tic_scope` values, `cntr_tm` / `dt` formats, `trde_prica` unit, `ka10001` limit-price fields, `ka10099` camelCase and seven `mrkt_tp` values, `ka10004` sell-side key spellings | most `ka10001` keys, `ka10004` buy-side and total keys, the `ka10099` list key and padding, every ranking list key and filter value, minute-bar labelling | C8, C28, C29 |
| Orders | path and api-id mapping, `dmst_stex_tp` values, `trde_tp` `0` / `3`, blank `ord_uv`, `ord_no` in the response, `base_orig_ord_no`, `mdfy_uv` required, `cncl_qty = "0"`, deletion of `62` | plain `stk_cd` as a rule, `cond_uv`, a positive `mdfy_qty`, daily reset of order numbers, absence of an idempotency key, every literal rejection body, the success texts | C2, C14, C15, C20, C30, C36, C37, C38 |
| Account | `kt00018` request, list key, core fields, code prefixes and zero-padded format; `kt00001` buying-power field names; `ka10075` / `ka10076` request shapes, list keys and a few row fields; `ka10074` scalars; `kt00009` `qry_tp` and `cntr_no` | `kt00004`, `kt00007`, `kt00009`, `ka10085` list keys and rows almost entirely; most `ka10075` / `ka10076` row fields; `entr` | C5, C10, C25, C26, C31, C35 |
| WebSocket | URL and port, LOGIN with the bare token, REG / REMOVE shapes and `refresh`, PING echo, `00` ids 9203 / 913 / 902 / 904 / 909, `04` ids 930 to 933, `0B` ids 20 / 10 / 15 / 13 / 228 / 290, `0D` bands, `0s` 215 / 20 / 214 and its 21 codes, `1h` ids 9001 / 9068 / 9069 / 1225 and the 9068 value set, one session per token | reply shapes, the `R10001` frame, PING frame and interval, the `0s` item literal, 907 values, `0B` ids 11 / 12 / 27 / 28, nine `1h` ids (document copy only), how a VI release is marked | C3, C4, C13, C21, C22 |
| Limits and errors | official baseline, the 1700 literal with `유량`, most error wordings from the document copy, three reduction notices (third-party reports), the official client's retry set and code groups (through one blog) | exact membership of the reduced groups, aggregate cap, penalty, wording of several codes, which code an unregistered IP gets | C5, C16, C17, C19, C20, C24 |

How to read the numbers (mechanical count after the skeptic pass): about 1,020 `[V]` tags, 390 `[R]`
tags, 150 `[C]` citations and 75 `UNKNOWN` markers. The `[V]` count must not be read as "mostly
verified". Only about 80 of those tags include an official-domain snippet (`O` keys); about 490 rest on
the AlgoLab blog alone, about 190 on third-party project, blog or tool pages alone (`G` / `B` keys),
about 70 on the third-party document copy alone, and the rest mix third-party sources. The skeptic
pass raised the `[V]` count mainly by re-reading AlgoLab articles, which is why the AlgoLab-only share
grew (it was about 330 of 790 before). None of the tags was checked against the official
specification.

The weakest parts of this file, in order: (1) `ka10085`, `kt00004`, `kt00007`, `kt00009` field lists;
(2) ranking TR requests; (3) WebSocket `00` fill fields and every reply shape; (4) mock behaviour
(fees, hours, supported order types); (5) the current `trde_tp` table and after-market addressing;
(6) production rate limits per api-id.

Limits of the skeptic pass (section 10): 106 further searches were answered and 9 were refused when
the shared budget ran out. Again only summaries were read. Most of its "confirmed" verdicts are
re-reads of the same AlgoLab articles this file already cited, so they are not independent
corroboration; the independent pages seen were a Go package index page, four tool-listing pages, a
wrapper guide, a wikidocs page, one kiwoom.com page and the official portal snippets. Two sources say
of themselves that they are not live captures: the wrapper README checked LOGIN and REG replies on
the live server but not the field names of REAL frames [V:G1], and the `0s` article's parser ran only
against spec examples and fake messages [V:A21].

### 8.2 Sources

Every URL below is the provenance of **search-summary text** (the researchers' and the consolidator's
WebSearch calls). No page was opened. GitHub, PyPI and pkg.go.dev entries were not opened, cloned,
fetched or installed; they stay outside this session's repository boundary and must not be fetched
from a session that has the same boundary.

Keys added in the skeptic pass: O6, A27 to A34, B10, B11, G29. Rows that gained evidence there say
"(skeptic pass)".

Official domain (page snippets as reported by search)

| Key | URL | Used for |
|---|---|---|
| O1 | https://openapi.kiwoom.com/intro | common notes: rate limits per account (token), mock 1 call/s per TR, one WebSocket session; (skeptic pass) "세션 당 실시간 시세 200종목" as summarised, and a separate US-stock limit table that v1 does not use |
| O2 | https://openapi.kiwoom.com/intro/serviceInfo | prerequisites, IP registration (at most 10), 24-hour token statement, key download once |
| O3 | https://openapi.kiwoom.com/guide/apiguide (also `/m/guide/apiguide?jobTpCode=03`, `05`, `15`) | hosts, `/oauth2/token`, request fields, stock-code suffix forms; (skeptic pass) the au10001 table with `https://mockapi.kiwoom.com(KRX만 지원가능)` and the response items `expires_dt`, `token_type`, `token` |
| O4 | https://openapi.kiwoom.com/m/guide/index?guideNum=04 | official WebSocket sample: REG literal, auto-reconnect |
| O5 | https://www.kiwoom.com/h/help/trade/VHelpStockMarketView | Kiwoom help page on NXT order types per session |
| O6 | https://www.kiwoom.com/e/m/home/event/VEvent20260093View | (skeptic pass) Kiwoom page: the KRX 시간외단일가 market was abolished and an after-market 16:00 to 20:00 opened for KOSPI / KOSDAQ stocks; ETF / ETN are not tradable in it yet |

Copy of the official document

| Key | URL | Used for |
|---|---|---|
| D1 | https://www.scribd.com/document/985843361/ | third-party upload titled "키움 REST API 문서"; upload date and spec version unknown; text partly garbled, and summaries cross-read adjacent pages at least twice (C9, C11). Error wordings, header table, field ids of `00` / `0s` / `1h`, several field names |

AlgoLab blog (third party; several articles state that they follow the official spec)

| Key | URL | Used for |
|---|---|---|
| A1 | https://algolab.co.kr/blog/kiwoom-rest-api-token-expiry-revoke-2026 | token fields, `expires_dt`, revoke |
| A2 | https://algolab.co.kr/blog/kiwoom-rest-api-return-code-error-2026 | `return_code` behaviour (number or string, lumped category, bracket code, top-level 8005, `CODE=8005` on the WebSocket), 8001 / 8005 / 8010 / 8030 / 8031, the official client's retry set and code groups, the 1700 / 1701 / 1702 family |
| A3 | https://algolab.co.kr/blog/kiwoom-rest-api-429-rate-limit-2026 | 429, `return_code` 5, limits per api-id |
| A4 | https://algolab.co.kr/blog/api-rate-limit-design-algotrading-2026 | limits per api-id, limits can change |
| A5 | https://algolab.co.kr/blog/kiwoom-rest-api-continuous-query-next-key-2026 | paging headers and traps; first request with `cont-yn: N` and an empty `next-key` |
| A6 | https://algolab.co.kr/blog/kiwoom-rest-api-stock-info-ka10001-2026 | `ka10001` fields, `lst_pric` |
| A7 | https://algolab.co.kr/blog/kiwoom-rest-api-orderbook-ka10004-2026 | `ka10004` path, shape and sell-side key spellings |
| A8 | https://algolab.co.kr/blog/kiwoom-rest-api-chart-daily-minute-tick-2026 | chart TRs |
| A9 | https://algolab.co.kr/blog/kiwoom-rest-api-stock-list-ka10099-2026 | `ka10099`, `ka10100` |
| A10 | https://algolab.co.kr/blog/kiwoom-rest-api-ranking-rkinfo-2026 | ranking path and TR names |
| A11 | https://algolab.co.kr/blog/kiwoom-rest-api-stock-order-kt10000-2026 | order request and response, the kt10000 to kt10003 table, example values, market orders with a blank `ord_uv`, the body-reuse hazard |
| A12 | https://algolab.co.kr/blog/kiwoom-rest-api-order-modify-cancel-kt10002-2026 | modify and cancel, the quantity `"0"` rule, seven-character order numbers |
| A13 | https://algolab.co.kr/blog/kiwoom-rest-api-aftermarket-ka10087-removed-2026 | removals of 2026-09-12, new `40` / `46` / `47` |
| A14 | https://algolab.co.kr/blog/kiwoom-rest-api-order-available-amount-kt00010-2026 | `kt00001` buying-power fields, sizing warning |
| A15 | https://algolab.co.kr/blog/kiwoom-rest-api-balance-kt00018-2026 | `kt00018` |
| A16 | https://algolab.co.kr/blog/kiwoom-rest-api-unfilled-order-ka10075-2026 | `ka10075`, `ka10076`: request shapes, list keys, `stex_tp` values |
| A17 | https://algolab.co.kr/blog/kiwoom-rest-api-order-fill-status-kt00009-2026 | `kt00007`, `kt00009`: `qry_tp`, `cntr_no`, plain-string values |
| A18 | https://algolab.co.kr/blog/kiwoom-rest-api-realized-pnl-ka10072-2026 | `ka10072` to `ka10074` |
| A19 | https://algolab.co.kr/blog/kiwoom-rest-api-realtime-websocket-0b-0d-2026 | WebSocket URL, LOGIN literal with the bare token, REG / `refresh`, REAL frame shape, `0B`, `0D` |
| A20 | https://algolab.co.kr/blog/kiwoom-realtime-order-fill-00-balance-04-2026 | `00` and `04` field ids, the account REG literal `"item": []` |
| A21 | https://algolab.co.kr/blog/kiwoom-rest-api-market-status-0s-215-2026 | `0s` |
| A22 | https://algolab.co.kr/blog/kiwoom-rest-condition-search-websocket-2026 | PING echo, condition search on the same socket |
| A23 | https://algolab.co.kr/blog/kiwoom-rest-api-algotrading-guide-2026 | hosts, POST for every TR, `api-id` |
| A24 | https://algolab.co.kr/kiwoom-rest-key-guide | key issue steps, IP registration |
| A25 | https://algolab.co.kr/blog/nxt-krx-order-routing-algotrading-2026 | `dmst_stex_tp` routing, SOR scope |
| A26 | https://algolab.co.kr/blog/kiwoom-rest-api-today-broker-0f-2026 | type `0F` has 57 field ids (title); (skeptic pass) redo LOGIN and REG on every reconnect; data is empty right after a connect |
| A27 | https://algolab.co.kr/blog/requests-readtimeout-order-retry-duplicate-2026 | (skeptic pass) an order that reached the server while the client timed out; query before re-sending; method-based retry settings re-send orders |
| A28 | https://algolab.co.kr/blog/vi-volatility-interruption-algotrading-bot-2026 | (skeptic pass) `1h`: the 9068 value set, 9069, 1225, filtering on 9001, release time from the response |
| A29 | https://algolab.co.kr/blog/kiwoom-rest-api-broker-stock-trend-ka10078-2026 | (skeptic pass) `ka10078` returns the current price as a negative string on down days |
| A30 | https://algolab.co.kr/blog/kiwoom-rest-api-foreign-period-top-ka10034-2026 | (skeptic pass) sibling ranking TR `ka10034`: `mrkt_tp` 000 / 001 / 101, `stex_tp` 1 / 2 / 3 |
| A31 | https://algolab.co.kr/blog/kiwoom-rest-api-intraday-investor-ka10063-2026 | (skeptic pass) `stex_tp = 3` (통합) on a market-data TR |
| A32 | https://algolab.co.kr/blog/kiwoom-rest-api-broker-trade-top-ka10039-2026 | (skeptic pass) `stex_tp` 3 and `_AL` codes in a `ka10039` example |
| A33 | https://algolab.co.kr/blog/market-open-hts-algotrading-lag-realtime-load-2026 | (skeptic pass) candidate page for "1 session, 200 real-time symbols per session, 10 real-time condition searches"; the summaries did not say whether this page or A19 carried it |
| A34 | https://algolab.co.kr/blog/kiwoom-openapi-plus-to-rest-migration-2026 | (skeptic pass) the "no paging headers on the first request" variant |

Third-party projects (issue, pull-request and README text as summarised by search; **not opened**)

| Key | URL | Used for |
|---|---|---|
| G1 | https://github.com/younghwan91/kiwoom-client (also `/kiwoom-rest-api`; README, PR 18, 24, 25, 57, 77; issues 172, 173, 192; https://pypi.org/project/kiwoom-client/) | Python wrapper: venue suffix, error grouping, 37 codes, 19 real-time types, PING, mock restrictions, tick rule, `trde_tp` list; (skeptic pass) by its README the live-server checks covered LOGIN and REG replies but not the field names of REAL frames; about 1 call/s per TR measured as sustainable; re-issue on HTTP 401; `"01"` / `"00"` are its own usage |
| G2 | https://github.com/SungmanHan/kiwoom-rest-api-java | production pitfalls: no order retry, `_AL` rows, empty rows, 1687, `407022` |
| G3 | https://github.com/Soochol/vallythevally (issues 19, 20, 100, 2094; PR 22, 679, 696, 720, 835, 1170) | 8050 and HTTP 403, issuance lockout, token reuse, `[2000](571489:...)`, no holiday API, limit notices |
| G4 | https://github.com/SISC-IT/sisc-web (issues 405, 456; PR 428, 457) | limit notices of 2026-11-12 and 2026-12-09, `kt00004` at 1/s, spacing values |
| G5 | https://github.com/teenfo/hosub-mcp/pull/315 | account TR limit, HTTP 200 with an over-limit message |
| G6 | https://github.com/100-hours-a-week/KTB4-11th-AI/issues/77 | literal 429 / 1700 log line |
| G7 | https://github.com/suapapa/go_kioom (also https://pkg.go.dev/github.com/suapapa/go_kioom, PR 1) | Go wrapper generated from a spec file: order and account field names, `cncl_qty` comment, 2026-10-27 notice |
| G8 | https://github.com/ahnchul0-hue/GBV/pull/1 | code parsing from `return_msg`, 8050 on an unregistered IP, 1903 |
| G9 | https://github.com/goodbyestarwars/tistory-ticker/pull/488 | `expires_dt` in KST, 8005 after assuming a token duration |
| G10 | https://github.com/twbeatles/kiwoom-automatic-trader/issues/1 | literal 1501 message with `return_code` 2 |
| G11 | https://github.com/pensivetraveler/stock-intelligence/pull/69 | `[2000](RC4058:모의투자 장종료)` |
| G12 | https://github.com/kims34/openpilot-opkr (PR 34, 330, 415) | KRX vs NXT holdings, 8050 classification, official client retry set, LOGIN failures |
| G13 | https://github.com/Erin-Wave/KiwoomRestApi.Net (issue 3, release v0.11.0) | `통합` venue label, sidecar codes, 2026-12-09 notice |
| G14 | https://github.com/wintrover/hongscanner/pull/31 | `유량=1` for `ka10027` on mock |
| G15 | https://github.com/Nochiski/Quant_study/pull/746 | connection closed every 100 calls |
| G16 | https://github.com/ljy2855/agent-trader | no order retry |
| G17 | https://github.com/whoisyourbias/Trade101 (issues 100, 101, 103, 145) | alphanumeric codes, `cncl_qty`, code prefixes |
| G18 | https://github.com/ovowod/stock-bot/pull/20 | `kt00018` at 3/s |
| G19 | https://github.com/a01030930368-pixel/us-quant-trader/pull/62 | resend only on 429, `RC4025` |
| G20 | https://github.com/EST-team-project/Qurious/issues/152 | mock is KRX only |
| G21 | https://github.com/younghwan91/krx-quant-core/issues/54 | `stex_tp = "0"`, suffix normalisation |
| G22 | https://github.com/hdlee73/EveryCorp/pull/61 | `0D` field-id bands |
| G23 | https://github.com/pjk8205088-hub/kiwoom-auto-trader | session gate on `0s` 215 or `0B` 290 |
| G24 | https://pkg.go.dev/github.com/smallfish06/krsec/pkg/kiwoom/specs (also `/internal/kiwoom`) | Go structs: `kt00018` fields `evltv_prft`, `cur_prc`; (skeptic pass) constants `BaseURLReal` / `BaseURLSandbox` with the two hosts, and "CancelStockOrder cancels order through kt10003" |
| G25 | https://github.com/haenamu3419-prog/kiwoom-note | list-key fallback for `kt00018` |
| G26 | https://github.com/unohee/pykiwoom-rest/blob/master/docs/KIWOOM_API_REFERENCE.md | stale "20/s, 40,000/day" |
| G28 | https://github.com/ryanshim10/kiwoom-api-docs | third-party documentation repository whose README swaps `kt10002` / `kt10003` in one table; not reproduced in the skeptic pass |
| G27 | https://github.com/Kiwoom-Securities/Kiwoom-REST-API | the official organisation's repository. Access was requested and refused; only README text reported by a search summary (environment variable names) was used |
| G29 | https://github.com/a01030930368-pixel/STOCK-assistant/pull/90 | (skeptic pass) a third report of the 2026-10-27 notice: `kt00018` from 5/s to 3/s |

Other pages

| Key | URL | Used for |
|---|---|---|
| B1 | https://hyundonghwang.github.io/2026/03/11/키움증권-rest-api-투자정보-가이드/ | values as strings, `ka00001`, `kt00004` path, mock restriction, `ord_uv = "0"` example |
| B2 | https://www.pabburi.co.kr/content/php/키움증권-rest-api-접근토큰-발급/ and `/키움증권-rest-api-주식주문하기/` | flat response, literal order response |
| B3 | https://m.ppomppu.co.kr/new/bbs_view.php?id=money&no=540571 | forum post with a pasted Kiwoom sample: `trde_tp` code comment |
| B4 | https://myip.co.kr/board/read.php?id=2466&table=tip | forum post on the 100-symbol real-time cap |
| B5 | https://pypi.org/project/kiwoomRest/ and https://pypi.org/project/kiwoom-restful/ | package index pages (nothing installed): REMOVE shape, `CNSR*`, `0C`, 100 codes per `grp_no`, first-page header defaults |
| B6 | https://pluscoach.co.kr/blog/kiwoom-rest-api-python-guide-2026.html | HTTP 401 on an expired token |
| B7 | https://quantpage.kr/kiwoom-rest-api-minute-chart/ | paging duplicates, repeated-key guard |
| B8 | https://meonji-gogo.github.io/kiwoompy/guides/account | purpose of `ka00001`; (skeptic pass) the five top-level `kt00018` fields including `prsm_dpst_aset_amt` (the row names on that page are wrapper attribute names) |
| B9 | https://glama.ai/mcp/servers/kwonsw812/kiwoom-mcp/tools/get_account_balance (also `/tools/get_unfilled_orders`, `/tools/cancel_order`, `/tools/place_buy_order`) | tool listing: `ka10085` on `/api/dostk/acnt` with `stex_tp = "0"`; `ka10075` with `all_stk_tp`, `trde_tp`, `stex_tp`; requests that carry `acc_no` (also on `kt10003`); `ord_uv` set only for limit orders |
| B10 | https://wikidocs.net/342465 | (skeptic pass) an IP change breaks token issue; register the server's public IP; 8050 read as designated-terminal authentication; 8052 `IP 제한` |
| B11 | https://wikidocs.net/172897 or https://wikidocs.net/7654 (the summary did not say which) | (skeptic pass) a page citing Kiwoom's mock-trading notice, last edited 2023-11: 주식 0.35%, 제세금 0.23% for the legacy mock service |
| L1 | https://download.kiwoom.com/web/openapi/kiwoom_openapi_plus_devguide_ver_1.5.pdf | legacy OpenAPI+ (OCX) guide, a different product with a related field-id numbering: name of field id 903, values of 912. Never a REST source |
| X0 | not recorded | a researcher's note says "found by search" without a URL. Treat as [R] |

### 8.3 Conflict register

Each row: both versions, the working assumption the client codes to, what breaks if the assumption is
wrong, and how to settle it. "Probe" refers to section 8.6. Rows C32 and C34 are recorded here only;
every other row is cited inline.
Rows marked "resolved" or "downgraded" were settled at blog level in the skeptic pass (section 10);
they stay in the table for traceability and their switches stay in the client. Row C38 was added there.

| # | Topic | Version A | Version B | Working assumption | If wrong | Settle by |
|---|---|---|---|---|---|---|
| C1 | `trde_tp = 62` 시간외단일가 | listed as valid: orchestrator prior [R]; forum-pasted sample and wrapper list [V:B3,G1], both older than the change | deleted on 2026-09-12 21:00 together with `ka10087` / `ka10098` and real-time field 10010; `40` / `46` / `47` added [V:A13]; a Kiwoom page confirms that the KRX 시간외단일가 market was abolished [V:O6]; the official example material still lists `62` [V:A13] | **resolved (skeptic pass): version B.** Never send `62`; `40` / `46` / `47` disabled | a rejected order | kt10000 page of the API guide |
| C2 | `trde_tp` `30` / `31` | not in the orchestrator prior [R] | `30` 중간가(IOC), `31` 중간가(FOK) in the pasted sample [V:B3] | listed, disabled in v1 | nothing in v1 | kt10000 page |
| C3 | WebSocket `04` field 951 | 예수금 (orchestrator prior) [R] | "Extra Item"; `04` has no cash field (researcher k5) [R]. The blog's table lists 9001, 930 to 933, 950 and 990 to 993 and has no 951 [V:A20]; two skeptic searches naming 951 found no description | never read cash from `04`; cash from `kt00001` | wrong cash balance | real-time `04` page; probe P7 |
| C4 | WebSocket `00` field 10010 | exists: 시간외단일가_현재가 (researcher k5) [R] | deleted on 2026-09-12 [V:A13] | optional and ignored | nothing | real-time `00` page |
| C5 | production rate limits | "about 5 requests per second" (orchestrator prior); the official common text still says 5/s for orders and queries with per-TR limits on each TR page [V:O1] | third-party reports of notices: `kt00018` 3/s from 2026-10-29 [V:G7,G18,G29]; 19 account TRs 1/s from 2026-11-12 [V:G4,G5,G3]; about 50 quote and chart TRs 3/s from 2026-12-09 [V:G4,G13]. Inside B: `kt00018` at 3/s (first notice) or 1/s (one of the 19?). Beside B: community measurements of about 1 call/s per TR with a burst of about 2, environment not stated [V:G1,A3] | account api-ids 1/s, quote and chart 3/s, master 5/s, orders 5/s, mock 1/s; learn `유량=N` from 1700 and step down | 429 storms, "조회가 제한됩니다", stale balances | each TR page; portal notice board (five searches for the notices themselves found nothing) |
| C6 | au10001 response fields | five fields including `return_code` / `return_msg`: orchestrator prior, researcher k1 and the skeptic's recall of the official response example [R]; the blog's own example code fails the call on a non-zero `return_code`, so error bodies carry the envelope [V:A1] | "응답 필드는 expires_dt·token_type·token 셋뿐" [V:A1]; the official guide's field table lists the same three [V:O3]; a search for a success example with `"return_code":0` next to the token found none | require `token` + `expires_dt`; the rest optional (section 2.1) | login fails although a token was issued | au10001 page; probe P1 |
| C7 | paging headers on the first request | send `cont-yn: N` and an empty `next-key`: the blog's paging article ("첫 요청은 cont-yn: N, next-key: ""로 둡니다") [V:A5]; a wrapper's defaults [V:B5]; the blog's order example [V:A11]; recalled official samples [R] | send no paging headers: the blog's migration article only [V:A34]. The earlier quote "2회차부터만 채웁니다" was not reproduced and most likely means "do not send `Y` first" | **changed in the skeptic pass:** send `cont-yn: N` + empty `next-key`; switch `paging.first_request_headers` = `send_n` or `omit` | every paged query fails or returns page 2 | probe P5 (both forms probably work) |
| C8 | signs on price fields | the prior only says values are "often sign-prefixed" | signed: `ka10001` (all values are strings with signs) [V:A6], minute-bar price fields [V:A8], the `ka10078` current price (a negative string on down days) [V:A29], real-time field 10 [V:A19]; zero-padded in `kt00018` (`"000000073000"`) [V:A15]. Daily bars: unsigned in the examples seen [V:G2], yet one summary says the chart spec describes `cur_prc` as a signed number [V:A8]. `ka10004`, rankings, `ka10085`: [R] | `abs()` on every price everywhere, daily bars included; amounts and P&L keep their sign | a negative price in an order or a valuation | probe P4 captures |
| C9 | `ka10075` request fields | `all_stk_tp`, `trde_tp`, `stk_cd`, `stex_tp`: the blog's table and its code comment (`trde_tp` 0 전체, 1 매도, 2 매수) [V:A16]; Go wrapper [V:G7]; a tool that sends exactly these plus `acc_no` [V:B9]; researchers k3, k4 [R] | `qry_tp` / `sell_tp`: these are ka10076's request names (the blog: copying ka10075 code and changing only the api-id fails) [V:A16]; a summary of the document copy listed `acnt_no`, `fr_ord_no`, `ord_dt`, `qry_tp`, probably `kt00007`'s page [V:D1] | **resolved at blog level (skeptic pass): version A.** The switch `ka10075.request_shape` on 1511 stays but has no sourced alternative behind it | open-order query fails, reconcile stops (fails safe) | ka10075 page; probe P4 |
| C10 | `stex_tp` on `ka10075` / `ka10076` | `0` 통합, `1` KRX, `2` NXT [V:A16,A17]; `0` used in a smoke test [V:G21] | a production note mentions `stex_tp = 3` returning `_AL` codes on `ka10075` [V:G2] (not re-checked). `3` = 통합 exists on market-data TRs such as `ka10039` and `ka10063` [V:A31,A32], the likely origin (inference) | send `"0"`; **never send `"3"`** to these two TRs; normalise suffixes; mock falls back to `"1"` | rows of one venue missing | ka10075 page; probe P4 |
| C11 | `ka10076` `qry_tp` | `0` 전체, `1` 종목: the blog's example code [V:A16]; researchers k3, k4 | `0` 전체, `1` 체결: that is `kt00009`'s `qry_tp` (`1` = fills only) [V:A17]; the document-copy summary cross-read adjacent pages [V:D1] | **resolved at blog level (skeptic pass): version A.** Still always send `"0"` | filtered or empty fill list | ka10076 page |
| C12 | `ka10076` executed-price key; `ord_no` length | `cntr_pric` ("ka10076 체결: 리스트 cntr, cntr_qty · cntr_pric") [V:A16,D1,G7]; length 10 | `cntr_uv` is `kt00009`'s key [V:A17] and appeared in the same document copy [V:D1]; length 20 | **key resolved at blog level (skeptic pass): `cntr_pric` is primary**; the alias pair stays; no length check | fill price read as empty | probe P7 |
| C13 | WebSocket `00` status and fill fields | recall (k3, k5): 911 is the cumulative filled quantity of the order, 914 / 915 are the price and quantity of this fill; 913 in {접수, 체결, 확인, 취소, 거부} (취소 only in k5, from the document copy) | the blog: "910 / 911: 체결가 / 체결량, 이번 이벤트에서 붙은 분량" (911 = quantity of THIS event), 914 / 915 "분할 체결 상세"; 913 examples 접수, 확인, 체결 only, to be used for logs because the wording can change [V:A20]. The search tool noted that the per-event reading is the blog's interpretation | never add up 911; fill size from 915 when present, else from the change of 902; state from 902 / 909 / 919 and REST, never from the 913 text; fills are booked from REST | double-counted or missed fills in the local ledger until the next reconcile | real-time `00` page; probe P7 |
| C14 | `ord_no` format | seven-character zero-padded string: "원주문번호는 7자리 문자열이라 int로 바꾸면 안 됩니다" [V:A12]; `"0000000"` for "no parent" [V:A16]; `"0000139"` [V:B2,D1] | `"00024"` in the recalled official static kt10000 sample (researchers k1, k3 and the skeptic) [R]; neither literal surfaced in a targeted search | opaque string, never an int, no length check | order lookups fail | probe P7 |
| C15 | `ord_uv` on market orders | `""`: the blog's text and example code [V:A11]; Go wrapper [V:G7] | key omitted: a third-party tool sets `ord_uv` only for limit orders [V:B9]. `"0"`: a third-party example [V:B1], not re-found in a targeted search | `""`; switch `orders.market_price_value` = `empty`, `omit` or `zero` | market orders rejected (1517) | kt10000 page; probe P8 |
| C16 | meaning of 8050, and the code for an unregistered IP | 8050 = caller IP is not registered: `지정단말기 인증에 실패했습니다`, "[8050] 지정된 IP가 아닙니다", HTTP 403 on au10001 [V:G3,G8] (code and status not re-found in the skeptic pass) | 8050 = designated-terminal authentication, "not a code problem but a PC registration problem", fixed in the portal; **8052 = `IP 제한`** [V:B10]. The official client files 8010 / 8040 / 8050 / 8103 under device authentication, where retrying does not help [V:A2]; one summary of that blog attaches the unregistered-place case to 8010. Lockout after repeated token issuance [V:G3]: single source, not re-found. LOGIN failures 805004 / 8050 [V:G12] | every reading leads to the same action: halt, stop issuing, alert. Diagnosis: on 8010, 8050 or 8052 compare the egress IP with the registered list first | hammering the token endpoint and extending a lockout | error-code page; Kiwoom support |
| C17 | signal for an expired token | HTTP 200 + lumped `return_code` 3 + `[8005:Token이 유효하지 않습니다]` [V:A2,G1]; a top-level `return_code` of 8005 (the official client checks both forms) [V:A2] | HTTP 401 [V:B6]; a wrapper README says it re-issues and retries on 401 [V:G1] | handle all three | reactive refresh never fires | observation at expiry (probe P11) |
| C18 | action on 8031 | re-issue once and retry once: the official client's retry set is exactly {8005, 8031, 8103}, never a second attempt [V:A2,G12] | fatal configuration error, stop (researcher k6); the same table files 8030 / 8031 under real / mock mode mismatch and advises aligning domain and key, so a re-issue often does not fix it [V:A2] | **resolved (skeptic pass):** one re-issue and one retry as the official client does, then halt | a retry loop on a real mismatch (bounded to one) | error-code page |
| C19 | class of 1687 | throttle-like; a production project treats it as rate limiting [V:G2] | grouped with request errors (15xx + 1687), not retryable [V:G1] | queries: wait 2 s, at most 2 retries; orders: never | wasted retries or a missed retry | error-code page |
| C20 | re-sending an order after a gateway refusal | safe, the request was refused before execution; a project re-sends only on 429 / "초과" [V:G19] (researcher k6) | "주문 TR은 절대 재시도하지 마세요" [V:G2]; `RC4025` appeared after an overrun with unknown meaning [V:G19]; the blog: only three codes are safe for automatic retry, and retrying on 1700 burns more of the limit [V:A2,A3]. Neither project statement was re-found in the skeptic pass, and no source says whether a rate-limited order was ever created | `orders.resend_on_rate_limit = false`; `orders.resend_after_reauth = true` for 8005 / 8031 / 8103 only (one re-send) | a duplicate order, or a lost order intent | probe P9 |
| C21 | WebSocket registration cap | 100 codes per `grp_no` [V:B5] (not re-found); 100 symbols in total, an undated forum post [V:B4]; "100 per screen" is a limit of the legacy OpenAPI+ product | **200 real-time symbols per session**: the official intro page as summarised [V:O1]; the blog citing Kiwoom notice seqid 49 as of 2026-07-02 and official guidance as of 2026-11-24 (1 session, 200 symbols, 10 real-time condition searches) [V:A19,A33] | at most 100 distinct symbols in total, which is safe under every version; configurable. Unknown: whether the cap counts symbols or symbol-type pairs | silent missing quotes for symbols past the cap | intro page; probe P10 |
| C22 | `0s` field 215 code list | 21 values (0, 3, 2, 4, 8, 9, a, b, c, d, e, f, o, s, P, Q, R, S, T, U, V) with `V` = NXT 애프터마켓 종료: the document copy and a blog table of 2026-11 transcribed from the spec [V:D1,A21] | second recollection: `V` = NXT 종가매매 종료, `W` = NXT 애프터마켓 종료 [R], no source; sidecar letters `G H I J X Y` added in late 2026 [V:G13], not found by two skeptic searches; `c` / `d` are still in the spec-derived table, so "obsolete" was an inference the table does not support | the 21 values with `V` = NXT after-market end; tolerant parser; `W` and unknown letters are logged | wrong session state | real-time `0s` page; probe P10 |
| C23 | cancellation for inactivity | official intro page: logging in only to the mock server can lead to automatic cancellation (researcher k6, condition not captured) | "3개월 단위 미접속 시 매월 첫영업일 자동 해지; 접속 기준은 실서버" attributed to REST by one result and to the legacy OpenAPI+ page by another (researcher k1) | assume it applies: once production keys exist, issue a production token at least monthly | the API service disappears, login fails | portal service terms |
| C24 | meaning of `return_code` categories | 2 input error, 3 token, 5 rate limit, 20 business [V:G10,G1,G6,G3] | `return_code` 3 lumps app-key errors, token expiry and limit excess together: "전부 같은 3 으로 보입니다" [V:A2] | classify by bracket code, then `return_code`, then HTTP status | wrong retry class | error-code page |
| C25 | padding in `kt00007` / `kt00009` | zero-padded fixed width (researchers) [R] | plain values such as `"3"`, `"71500"` [V:A17] | the parser accepts both | nothing | probe P7 |
| C26 | `kt00018` `dmst_stex_tp` values | `KRX`, `NXT` [V:A15] | `KRX`, `NXT`, `SOR` in a Go wrapper [V:G7] | send `KRX` | nothing in v1 | kt00018 page |
| C27 | type of `return_code` | JSON number [V:D1,B2] | the string `"0"` or `"0000"` also occurs: "정수 0 으로도, 문자열 "0" 이나 "0000" 으로도 내려보냅니다"; the official client has `normalize_return_code` [V:A2] | **resolved (skeptic pass): both forms occur.** `kw_return_code` accepts both | success treated as failure | probe P4 captures |
| C28 | `ka10099` `mrkt_tp` values | ten recalled values [R], which lacked `2` | 16 non-consecutive values; the blog's table shows `0` 코스피, `10` 코스닥, `8` ETF, `30` K-OTC, `2` 인프라투융자, `3` ELW, `4` 뮤추얼펀드 [V:A9] | use only `0`, `10`, `8` | nothing in v1 | ka10099 page |
| C29 | `mang_stk_incls` | `ka10030`: `0` includes managed stocks [R] | `ka10032`: `0` excludes them [R] (same researcher; a spec quirk or a memory slip) | send `"0"` on both, filter locally with `ka10099` | managed stocks in the candidate list (caught by the local filter) | ka10030 / ka10032 pages |
| C30 | orders in the KRX after-market (16:00 to 20:00) | the blog: continuous trading with the ordinary limit and market order families; the notice only establishes the deletion of `62`, the rest depends on per-order-type session rules [V:A25,A13] | market-rules note: limit, 최우선지정가 and 최유리지정가 only, no market orders; NXT after-market rejects market orders with 407022 [V:G2] (not re-found). No source says which `dmst_stex_tp` applies. Kiwoom: the session is open for KOSPI / KOSDAQ stocks, ETF / ETN not yet [V:O6] | v1 sends no order outside the regular KRX session | rejected orders | kt10000 page; Kiwoom notice of 2026-09 |
| C31 | account number in requests | never sent; the token designates the account: "계좌번호 항목은 없고, 접근토큰이 계좌를 이미 지정하는 구조" [V:A15,D1]; the documented order and query bodies have no account key [V:A11,A16] | a third-party tool sends `acc_no` with `ka10085`, `ka10075` and `kt10003` [V:B9]; the document copy shows `acnt_no` near `ka10075` (request or response unclear) [V:D1]. No source says whether the server ignores or requires the extra key | do not send; confirm the account with `ka00001` at start-up | 1511, or queries against an unintended account | account TR pages; probe P3 |
| C32 | HTTP status of errors | "errors come as HTTP 200" [V:A2]; a path / api-id mismatch can also answer 200 [V:A10] | 429 for rate limits [V:G6,A3]; 401 for an expired token [V:B6]; 403 for 8050 on au10001 [V:G3] (not re-found: no skeptic result mentions 403) | not exclusive; classify by body first, status last | misclassification | probe P6, P8 |
| C33 | NXT after-market start (cited in 4.15) | 15:30 (researcher k3) [R] | order collection from 15:30, continuous trading from 15:40 (market-rules note) | v1 does not trade on NXT; the market-rules note is the reference | nothing in v1 | NXT rules |
| C34 | name of the official CLI | `kwcli` (PyPI package name; press releases use it as the command) | `kiwoomcli` is the command according to the README as summarised (note k7) | irrelevant to this client; matters only if a starter kit shells out to it | a missing executable | the starter kit itself |
| C35 | mock commission (cited in 7.1) | about 0.35% per side: a page citing Kiwoom's mock-trading notice, last edited 2023-11, so it describes the legacy mock service; it also gives 제세금 0.23% [V:B11]; two researchers' recall [R] | nothing found for the REST mock in 2026; Kiwoom's FAQ figures (0.015% commission, 0.20% tax) concern real HTS trading and are older | never hard-code; read fees and tax from the API | mock P&L off by the fee difference | probe P7 |
| C36 | which api-id is sell, modify, cancel | `kt10000` buy, `kt10001` sell, `kt10002` modify, `kt10003` cancel: document copy, personal blog, the AlgoLab order and modify / cancel articles (the latter says it was checked against the official example repository), a credit-order table (modify `kt10008`, cancel `kt10009`), a wrapper, and an independent Go package ("CancelStockOrder cancels order through kt10003") [V:D1,B1,A11,A12,G1,G24] | "kt10002 = sell": a flattened table in the AlgoLab order article ("kt10000 · 매수 kt10001 · 매도 kt10002 · 정정 … kt10003 · 취소 …") read as label-then-code pairs; the article's body and code use `kt10001` for sell, so this is a mis-read, not an independent source (inference). A README that swaps `kt10002` / `kt10003` [V:G28] was not reproduced | **dissent downgraded (skeptic pass): version A.** The tripwire stays but fires only when a different action is named, never when the action word is missing; first mock orders are one share and are checked in `ka10075` | **an unintended sell, or a cancel that modifies**: the most expensive mistake in this file | kt10000 to kt10003 pages; probe P7 |
| C37 | padding of `trde_tp` and the form of `dmst_stex_tp` | unpadded `"0"` / `"3"` and `"KRX"` / `"NXT"` / `"SOR"`: blog order article, pasted sample, Go wrapper [V:A11,B3,G7] | `"01"` / `"00"` in a wrapper README, flagged by the search summary as the wrapper's own usage rather than official values [V:G1]; padded codes do exist on US-stock and reservation order TRs [V:G7]. The `03` variant has no source (a targeted search found none) | unpadded codes and `"KRX"` on kt10000 to kt10003 | orders rejected with a format error; a wrong order type only if the server reads the value differently | kt10000 page; probe P7, P8 |
| C38 | meaning of `mdfy_qty` on kt10002 | shares to modify, with `"0"` = the whole remaining quantity (unit one share): one blog, which attributes the rule to comments in the official example [V:A12] | new total quantity of the order (the other plausible reading; no source). The skeptic recalls the `'0' 입력시 잔량 전부` note on `cncl_qty` only, so the `mdfy_qty` half may be the blog's own generalisation [R]; one summary says the comment gives only the unit | kt10002 disabled in v1; re-price by cancel, confirm, new order; a computed `"0"` is refused in `mdfy_qty` and `cncl_qty` | a modify that changes the whole remainder, or the wrong number of shares | kt10002 page; probe P7 |

### 8.4 The orchestrator's priors against the researchers' findings

The researchers did not see the priors. "Supported" means a source found this session says the same
(search-summary level). "Agrees, recall only" means researcher memory matches the prior and no source
was found: that is still [R].

| # | Prior | Verdict | Notes |
|---|---|---|---|
| 1 | REST hosts `api.kiwoom.com` / `mockapi.kiwoom.com` | supported [V:O3,A23] | |
| 2 | mock is KRX only | supported by an official-guide snippet [V:O3]: `https://mockapi.kiwoom.com(KRX만 지원가능)`; also third parties [V:G1,B1,G20] | "no NXT, no SOR" is our reading of the snippet, not a quote |
| 3 | WebSocket URLs on port 10000 | supported [V:A19,D1] | |
| 4 | au10001 request body | supported [V:O3,A1] | |
| 5 | au10001 response with five fields | `token`, `token_type`, `expires_dt` supported [V:O3,A1]; `return_code` / `return_msg` in conflict [C:6] | error bodies of au10001 do carry the envelope [V:A1] |
| 6 | revoke: `POST /oauth2/revoke` with `appkey`, `secretkey`, `token` | supported [V:D1,A1] | |
| 7 | token bound to the issuing IP | supported in meaning through 8010 [V:A2] | wording of 8010 is [R] |
| 8 | token lives about 24 hours | supported [V:O2] | never hard-code it [V:A1,G9] |
| 9 | `expires_dt` is KST `yyyyMMddHHmmss` | format supported [V:O3,A1]; the KST reading rests on one third-party project [V:G9] and was not re-confirmed | treat KST as an assumption until the first issue is logged |
| 10 | POST + JSON; headers `authorization: Bearer`, `api-id`, `cont-yn`, `next-key` | supported [V:D1,A23,A5] | first-request paging headers [C:7]; the default is now `cont-yn: N` + empty `next-key` |
| 11 | response headers `cont-yn` / `next-key`; body `return_code` (0 = OK), `return_msg` | supported [V:A5,A8,D1,A2] | type of `return_code` [C:27]; errors arrive as HTTP 200 |
| 12 | numeric values are strings, zero-padded and / or sign-prefixed | supported [V:A15,A19,B1] | which fields: [C:8], [C:25] |
| 13 | path map | supported for `stkinfo` (ka10001, ka10099, ka10100) [V:A6,A9], `mrkcond` (ka10004) [V:A7], `chart` [V:A8], `ordr` [V:A11,A12,D1], `acnt` (kt00001, kt00018, ka10075, ka10076, kt00007, kt00009, ka10072 to ka10074, ka10077 [V:A14,A15,A16,A17,A18]; kt00004 [V:B1,G4]; ka10085 [V:B9]), `rkinfo` (ka10027, ka10030, ka10032) [V:A10] | agrees, recall only: ka10095, ka10005 to ka10007, ka10086, kt00005, kt00010, kt00011, ka10170, ka10023, and the `sect` and `frgnistt` paths |
| 14 | kt10000 buy / kt10001 sell / kt10002 modify / kt10003 cancel; kt10000 body; `dmst_stex_tp` KRX / NXT / SOR | supported [V:D1,G7,A11,A12,A25,G24] | the dissent on the api-id mapping was downgraded [C:36]; `ord_uv` on market orders [C:15] |
| 15 | `trde_tp` list | `0` and `3` supported [V:A11]; the other codes match a pasted sample [V:B3]. **`62` is contradicted** [V:A13,O6] ([C:1] resolved); `30` / `31` were missing [C:2]; `40` / `46` / `47` are new [V:A13] | a padded variant appears in one wrapper's own usage [C:37] |
| 16 | order response `ord_no`, `dmst_stex_tp`, `return_code`, `return_msg` | supported [V:B2,D1] | `ord_no` format [C:14] |
| 17 | kt10002 body | field names supported [V:G7] | new: `mdfy_uv` is required even for a quantity change, and the response returns a new `ord_no` plus `base_orig_ord_no` [V:A12]; meaning of `mdfy_qty` UNKNOWN |
| 18 | kt10003 body; `"0"` cancels everything left | supported [V:A12,G7,G17] | consequence: a computed `"0"` is refused locally (4.14) |
| 19 | kt00001 `{"qry_tp":"3"}` with `entr`, `ord_alow_amt`, `d2_entra` | `qry_tp` 3, `ord_alow_amt`, `d2_entra` supported [V:A14]; `entr` agrees, recall only | new: size buys with `100stk_ord_alow_amt` |
| 20 | kt00018 request and fields | request, list key, `tot_*`, `prft_rt`, `pur_pric`, `rmnd_qty`, `trde_able_qty` supported [V:A15]; `evltv_prft`, `cur_prc` [V:G24]; `prsm_dpst_aset_amt` [V:A15,B8]; `stk_nm`, `pur_amt`, `evlt_amt` agree, recall only | "may carry a leading A": it does [V:A15] |
| 21 | ka10075 with `oso[]` | list key, `ord_no`, `oso_qty`, `orig_ord_no` supported [V:A16]; other row fields agree, recall only | request shape [V:A16,B9,G7] ([C:9] resolved at blog level) |
| 22 | ka10076 with `cntr[]` | list key supported [V:A16]; `cntr_pric`, `cntr_qty` [V:A16,D1,G7]; other fields agree, recall only | [C:11] and [C:12] resolved at blog level |
| 23 | ka10001 fields | `cur_prc`, `upl_pric`, `lst_pric`, `base_pric` supported [V:A6]; the rest agree, recall only | `lst_pric` is the lower limit price |
| 24 | ka10080 request and rows | `tic_scope`, list key, `cntr_tm` supported [V:A8]; other row fields recall only | |
| 25 | ka10081 request and rows | supported [V:A8] | new: `trde_prica` is in million KRW |
| 26 | venue suffixes `_NX`, `_AL` | supported [V:O3] | |
| 27 | WebSocket LOGIN, PING echo, REG, REMOVE, REAL | supported [V:A19,O4,A22,G1,B5] | the bare token and the `name` key are [V:A19]; reply shapes are recall only |
| 28 | real-time type list | `00`, `04`, `0B`, `0C`, `0D`, `0s`, `1h` supported [V:D1,A19,A20,A21,B5]; `0A`, `0H`, `0J` agree, recall only | |
| 29 | account types registered with `item: [""]` | "empty item" supported [V:A20]; **the only sourced literal is `"item": []`** [V:A20] | `[""]` is kept as the fallback (5.5) |
| 30 | `00` field ids | 9203, 913, 902, 904, 909, 919 supported [V:A20]; 9001, 900, 901 and the 907 values [V:D1] only (not reproduced); 910, 911 ids [V:D1,A20] with semantics in [C:13]; 908, 938, 939 recall only | |
| 31 | `04` field ids | 9001, 930, 931, 932, 933 supported [V:A20,D1]. **951 = 예수금 has no source** [C:3] | |
| 32 | `0B` field ids 20, 10, 11, 12, 27, 28, 15, 13 | 20, 10, 15, 13 supported [V:A19]; 11, 12, 27, 28 were not reproduced in the skeptic pass [R] | |
| 33 | "about 5 requests/s on production, possibly 1/s on mock" | mock 1/s supported [V:O1]; production figure **out of date** for account and quote TRs [C:5] | |
| 34 | over quota: HTTP 429 and `[1700:...]` | supported [V:G6,A3] | the literal is `허용된 요청 개수를 초과하였습니다[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080]` |
| 35 | error codes 1501 to 1517, 1687, 1700, 1901, 1902, 1999, 8001 to 8012, 8010, 8030, 8031, 8040, 8050, 8103 | all appear in a source [V:D1,A2,G6,G10] | meaning of 8050 [C:16]; additions: 1702, 1903, 8003, 8005, 8015, 8016, 8020, 8052, 8104, 8200, the `return_code` categories, business codes in parentheses |

Important facts that were not in the priors at all

- Rate limits were cut three times in late 2026 (section 6.1).
- `ka10087`, `ka10098`, `trde_tp = 62` and field 10010 were removed on 2026-09-12 [V:A13].
- Errors arrive as HTTP 200 [V:A2]; `return_code` may be a string [C:27].
- Repeated token issuance may lock the account with 8050 [V:G3].
- One WebSocket session per token [V:O1]; no subscription restore after a reconnect [V:A19]; `0s` gives
  no initial state [V:A21]; `04` only on fills [V:A20].
- The server closes connections every 100 calls [V:G15].
- `ka10099` / `ka10100` use camelCase [V:A9]; `lst_pric` is the lower limit [V:A6].
- Modify and cancel create new order numbers [V:A12].
- `1h` field 9068 is the VI kind, not a triggered / released flag [V:A28,A13].
- A quantity of `"0"` on a cancel (and, per one blog, on a modify) means the whole remaining quantity
  [V:A12].
- The real-time registration cap may be 200 symbols per session rather than 100 [C:21].

### 8.5 Open questions

"Needs the official spec": cannot be learned inside this session's boundary. Someone with access to
the portal's API guide has to read it, or the boundary has to be changed by the user.

| # | Question | Why it matters |
|---|---|---|
| S1 | Exact au10001 response fields and success text; is the `api-id` header needed on `/oauth2/token`? Time zone of `expires_dt` | login |
| S2 | Does a new token invalidate the previous one? Is the lifetime "issue + 24 h" or a daily cut-off? Does au10002 revoke only the named token or every token of the app key? | 8005 storms |
| S3 | The current `trde_tp` table (after 2026-09-12), the meaning of `40` / `46` / `47`, and how the KRX after-market is addressed | order types |
| S4 | `mdfy_qty`: is a positive value "shares to modify" or "new total", and does `"0"` mean the whole remainder as it does on `cncl_qty`? Meaning of `cond_uv` / `mdfy_cond_uv` | modify, stop orders |
| S5 | Exact request and response fields of `kt00004`, `kt00007`, `kt00009`, `ka10085` (their four list keys were searched for twice and not found); row fields of `ka10075` / `ka10076` beyond the few sourced ones | reconcile |
| S6 | List keys, required fields and filter values of `ka10027`, `ka10030`, `ka10032` | screening |
| S7 | The 19 account TRs at 1/s (is `kt00018` one of them?), the quote and chart TRs at 3/s, any aggregate cap, the penalty for repeated 1700 | limiter |
| S8 | The full table of error codes with wording, and the order-system reason codes; which code and HTTP status an unregistered IP gets (8010 / 8050 / 8052) | retry classes, IP diagnosis |
| S9 | Real-time: full LOGIN / REG / REMOVE reply JSON; PING frame shape and interval; the `item` literal for `0s` (the spec's own request example is reported broken); the full 215 code list (`W`, the sidecar letters); how a `1h` frame marks a release and the 9069 values; `00` field 907 values and the meaning of 910 / 911 / 914 / 915; `04` field 951; whether the registration cap counts symbols or symbol-type pairs; the scope of `refresh: "0"`; the duplicate-session frame | event handling |
| S10 | `ka10099`: all `mrkt_tp` values; value sets of `orderWarning`, `auditInfo`, `state`, `nxtEnable` | universe filter |
| S11 | `ka10080`: is `base_dt` accepted; does `cntr_tm` mark the start or the end of a bar; rows per page | signals |
| S12 | Path names of the sector, investor and short-selling categories | optional TRs |
| S13 | Response key of `ka00001`; whether one app key always maps to one account | account guard |
| S14 | Do order numbers restart every day; declared length of `ord_no` | ledger key |
| S15 | Mock: fee and tax schedule (the only figures found come from a 2023 page about the legacy mock service), supported TRs and order types, session hours, IP enforcement; the inactivity rule | mock realism |
| S16 | Order TRs: is there any idempotency key or client order id; is a prefixed or suffixed `stk_cd` refused in an order body; which `trde_tp` values the KRX after-market accepts | duplicate and mis-routed orders |

"Needs a mock probe": observable once the hosts are reachable and mock keys exist (section 8.6).
Almost every S-item above can also be narrowed by a probe; the probe cannot prove production limits,
NXT / SOR behaviour or real fees.

### 8.6 Probe plan (design)

Preconditions: `api.kiwoom.com` and `mockapi.kiwoom.com` (TCP 443 and 10000) allowed in the session or
VM network settings; a fixed egress IP registered in the portal; mock app key and secret in the
environment. The probe is a script in our repository that writes every request and response (secrets
redacted, headers included) as JSON lines. It runs against **mock only**, spaced at 1.1 s per api-id,
and never loops on a failure.

| Step | Action | Settles |
|---|---|---|
| P1 | Issue one token without the `api-id` header (the default shape); 10 minutes later one with it. Record status, body keys, `token_type` casing and `expires_dt - now` (about +24 h if `expires_dt` is KST; a 9-hour shift means UTC) | C6, S1, S2 (lifetime), the KST assumption |
| P2 | After P1's second token: call `ka10001` with the first token | S2 (invalidation) |
| P3 | `ka00001` with body `{}` | S13, C31 |
| P4 | Each catalogue query TR once: `ka10001`, `ka10004`, `ka10080`, `ka10081`, `ka10099` (`0`, `10`, all pages), `ka10100`, `ka10027`, `ka10030`, `ka10032`, `kt00001`, `kt00004`, `kt00018`, `ka10075`, `ka10076`, `kt00007`, `kt00009` (once with `qry_tp = "0"`, once with `"1"`), `ka10074`, `ka10085`. Diff the key sets against section 4 | every [R] key name, list keys, C8, C9, C10, C11, C25, C28, which TRs answer 8104 |
| P5 | `ka10081` first page three ways: `cont-yn: N` + empty `next-key` (the default); no paging headers; then follow `next-key` for three pages | C7, rows per page, cursor format |
| P6 | Three calls to one TR inside one second; then two different api-ids inside one second | 429 body and headers, `유량`, `Retry-After`, aggregate cap, C32 |
| P7 | Order life cycle inside the mock session, one share each: resting limit buy far below the market; `kt10003` with `cncl_qty = "0"`; market buy; market sell; a two-share resting order modified with `mdfy_qty = "1"`; a second two-share resting order modified with `mdfy_qty = "0"` on purpose. After each step capture `ka10075`, `ka10076`, `kt00007`, `kt00009`, `kt00018`, `kt00001`, the `00` / `04` frames and the `return_msg` of every order response. The first order confirms that `kt10000` produces a buy row | C3, C12, C13, C14, C35, C36, C38, S4, order-number chain, `rmnd_qty` vs `trde_able_qty`, 907 and 911 semantics, fee and tax fields, timing of buying-power changes |
| P8 | Deliberate rejections: cash far above `ord_alow_amt`; sell above `trde_able_qty`; off-tick limit price; price outside the band; unknown symbol; `ord_uv = "0"` and a missing `ord_uv` key on a market order; an order after the mock close | literal rejection bodies, C15, reason codes |
| P9 | Two orders inside one second (the second is expected to be refused); then `ka10075` | C20: does a refused order ever exist |
| P10 | WebSocket: raw LOGIN reply; LOGIN with a bad token; PING frames and their timestamps for 10 minutes; REG reply; account REG with `"item": []` and with `"item": [""]`; `0s` in its own REG message with both literals; 101 and 201 codes in one group; 100 + 100 in two groups; `refresh: "0"` (which registrations survive); a second connection with the same token (capture what the first one receives); `0s` codes over a full day; `1h` frames with and without registration, including a release | reply shapes, PING shape and interval (watchdog threshold), C21, C22, the duplicate-session frame, the REG literals, how a VI release is marked |
| P11 | Leave the client running across a day boundary: token expiry behaviour, forced disconnects, order numbers on the next day | C17, S14 |
| P12 | Production, read-only, after everything above: token, `ka00001`, `kt00018`, `kt00001`, `ka10001`, `ka10075`. Never provoke 1700 on production; read the per-TR limits from the API guide instead | production parity of key names; C5 by reading |

Captured responses replace the illustrative examples of section 4 as test fixtures, and every tag in
this file that a capture confirms should be upgraded in a follow-up revision.

---

## 9. Verify against official docs before live trading

Every item below is currently [R], [C] or UNKNOWN (or [V] from third parties only, where marked) and
can cause a failed login, a wrong order or a wrong balance. Tick an item only after reading the
official page for that TR in the portal's API guide (`openapi.kiwoom.com`, 키움 REST API > API 가이드) or
after a mock capture (section 8.6) shows it. Two other first-party routes exist, the official client
repository and the spec search of the official CLI; both are outside this session's repository
boundary and need the user's own decision.

The skeptic pass (section 10) re-checked the critical items with fresh searches. It removed nothing
from this list: a "confirmed" there means "a second search summary of a third-party page says the
same", which is not a reading of the official page. Items whose text it changed cite the new evidence, and the larger changes say "(skeptic pass)".

### 9.1 Failed login or blocked access

- [ ] au10001 response: are `return_code` / `return_msg` present on success? [C:6]. Their type may be a number or a string [V:A2] (section 2.1). Wrong: a valid token is rejected by our parser. Verify: au10001 page, P1.
- [ ] Is the `api-id: au10001` header required, optional or rejected on `/oauth2/token`? [R] (2.1). The default is now the content-type-only shape (skeptic pass). Wrong: 1501 / 1512 at start-up and a second issuance attempt. Verify: P1.
- [ ] `token_type` is `bearer` and REST calls send `Bearer <token>` [R] casing, [V:D1] header; not re-checked in the skeptic pass (2.1, 3.1). Wrong: 1514 / 1515 on every call.
- [ ] `expires_dt` is KST wall-clock time: an assumption resting on one third-party project [V:G9], not re-confirmed (skeptic pass); the name and the 14-digit format are [V:O3,A1] (2.1, 2.2). Wrong: token used up to 9 hours past expiry, 8005 in the session. Verify: log `expires_dt - now` at the first issue (about +24 h if KST; a 9-hour shift means UTC).
- [ ] Does issuing a new token invalidate the previous one? UNKNOWN after four searches (2.2). Wrong: two processes knock each other out with 8005. Verify: P2.
- [ ] Does au10002 revoke only the token named in the body, or every token of the app key? UNKNOWN (2.3, skeptic pass). Wrong: an operator revoke takes the trading process down.
- [ ] Does repeated issuance cause an account-level 8050 lockout, and for how long? [V:G3] single source, not re-found (skeptic pass), [C:16] (2.2, 6.5). Wrong: a crash loop locks the account.
- [ ] Which code and HTTP status an unregistered IP gets at token issue: 8050 (with HTTP 403), 8052 `IP 제한` or 8010; meaning of 8050 and the remedy [C:16] (2.4, 6.5). Wrong: time lost on the wrong fix while trading is down. Our rule: on any of the three, compare the egress IP with the registered list.
- [ ] 8010 means "token used from another IP than the issuing one" [V:A2], wording [R]; a second summary reads it as "calling from a place that is not registered" (2.4). Wrong: an egress IP change is misdiagnosed.
- [ ] Is the IP allow-list enforced on the mock host and on WebSocket LOGIN? UNKNOWN (2.4). Wrong: mock works, production fails on day one.
- [ ] Signal for an expired token: HTTP 200 + `return_code` 3 + `[8005:...]`, a top-level `return_code` of 8005, or HTTP 401 [C:17] (6.4). Wrong: no automatic refresh.
- [ ] Action on 8031 and 8103: one re-issue and one retry, the official client's retry set as reported by one blog [V:A2]; 8003 is our own extension for queries (6.5). Wrong: a retry loop, or an unnecessary halt.
- [ ] `return_code` categories 2 / 3 / 5 / 20 [C:24] (6.4). Wrong: errors land in the wrong retry class.
- [ ] First-request paging headers [C:7]: the default is now `cont-yn: N` plus an empty `next-key` (skeptic pass) (3.4). Wrong: every paged query fails. Verify: P5.
- [ ] No account number in any request [C:31] (3.1). Wrong: 1511 on account TRs, or the wrong account. Verify: P3, P4.
- [ ] One app key maps to exactly one account; response key of `ka00001` [R] (1, 4.25). Wrong: the start-up account guard cannot work.
- [ ] WebSocket LOGIN sends the bare token [V:A19] (a blog example), and the reply is `{"trnm":"LOGIN","return_code":0,...}`, [R] beyond `trnm` + `return_code` (5.3). Wrong: no real-time data, no order events.
- [ ] One WebSocket session per token [V:O1]; shape of the duplicate-session notice [R], no source after two searches (5.9). Wrong: endless mutual reconnects.
- [ ] PING must be echoed unchanged [V:A22,A19,G1], third parties only; interval and frame shape UNKNOWN (5.4). Wrong: silent loss of the stream, or a reconnect loop when our watchdog is shorter than the PING interval. Verify: P10.
- [ ] Mock-only use may cancel the service [C:23]; validity period of the mock account [R] (1, 7.1). Wrong: keys stop working without warning.
- [ ] Real and mock key pairs are distinct and 8030 / 8031 are the only server-side guard [V:A2], wording [R] (1). Wrong: orders reach the other environment.

### 9.2 Wrong order

- [ ] api-id mapping: `kt10000` buy, `kt10001` sell, `kt10002` modify, `kt10003` cancel [V:A11,A12,D1,B1,G1,G24], third parties only. The two dissenting tables were downgraded in the skeptic pass (one is a mis-read flattened table, the other was not reproduced) [C:36] (4.12). Wrong: a sell where a modify was meant, or the reverse. Verify: the four TR pages; P7 with one share.
- [ ] `trde_tp` codes: `0` = 지정가(보통), `3` = 시장가 [V:A11], third party only; unpadded form [V:A11] against one wrapper's own `"00"` [C:37]; every other code [V:B3], from before the 2026-09 change (4.15). Wrong: a market order where a limit order was meant, or the reverse.
- [ ] `trde_tp = 62` is gone [V:A13,O6]; meaning of `40` / `46` / `47`; `61` / `81` still valid [V:A13] (4.15). Wrong: rejected orders. A starter kit built from the official examples may still offer `62` [V:A13]; the local whitelist applies to it too.
- [ ] `dmst_stex_tp` accepts `KRX` / `NXT` / `SOR`, and modify / cancel must repeat the original venue [V:A11,A25], [R] (4.12 to 4.15). Wrong: cancel fails and an order stays live.
- [ ] Order bodies take the plain 6-character `stk_cd` without `A` prefix or venue suffix [R]; every example found uses the plain code [V:A11,A12] (3.6, 4.12). Wrong: 1902, or an order in another instrument.
- [ ] `ord_qty` and `ord_uv` are unpadded integer strings [R] (4.12). Wrong: 1517, or a mis-scaled price.
- [ ] `ord_uv` for market orders: `""` [V:A11,G7], key omitted [V:B9] or `"0"` [V:B1] [C:15] (4.12). Wrong: rejection, or a limit order at price 0. Also: never reuse a limit-order body for a market order, the old price stays in `ord_uv` [V:A11].
- [ ] Limit prices must sit on the tick grid; what exactly happens otherwise [V:G1], single source (4.12). Wrong: a fill at an unintended price.
- [ ] `upl_pric` = upper limit and `lst_pric` = lower limit in `ka10001` [V:A6], third party only; signs on them [C:8] (4.3). Wrong: band validation inverted or negative.
- [ ] `return_code` 0 on an order means "accepted", not "filled" [V:A11]; `ord_no` is always present then [R]; the success text is unverified and never keyed on (4.12). Wrong: phantom or untracked orders.
- [ ] `ord_no` is an opaque zero-padded string [V:A12,A16], [C:14]; it restarts daily [R]; modify / cancel return a new number and `base_orig_ord_no` [V:A12] (4.15). Wrong: events attached to the wrong order.
- [ ] `mdfy_qty`: `"0"` = the whole remaining quantity per one blog; meaning of a positive value UNKNOWN [C:38]; `mdfy_uv` required [V:A12] (4.13). Wrong: a modify changes the wrong quantity. v1 keeps kt10002 disabled.
- [ ] `cncl_qty = "0"` cancels the whole remainder [V:A12,G7,G17], third parties only; cancel response fields [R] (4.14). Wrong: a partial or failed cancel, or a whole-order cancel caused by a zero that a rounding or parsing bug produced. Our guard refuses a computed `"0"`.
- [ ] There is no idempotency key or client order id [R]: no source after a targeted search; the documented kt10000 body has no such field [V:A11] (3.1, 4.15). A wrong assumption either way changes the retry design.
- [ ] A request refused with 429 / 1700 or a token error never creates an order [C:20]; neither side was re-found (skeptic pass) (6.6). Wrong: duplicate orders on re-send. Verify: P9.
- [ ] Class of 1687 and 1999 for order TRs [C:19], [V:D1] (6.5). Wrong: duplicate orders.
- [ ] Rejection format `[2000](code:text)` with `return_code` 20, and the reason codes [V:G3,G11], [R] (4.15). Wrong: a business rejection treated as transient and re-sent.
- [ ] Order rate limit of 5/s per account and the penalty [V:O1], UNKNOWN (6.1). Wrong: throttled exits.
- [ ] Session and venue rules: `SOR` only in the regular session [V:A25]; NXT after-market without market orders [V:G2], not re-found; KRX after-market order types and venue value [C:30]; ETF / ETN are not tradable in the KRX after-market yet [V:O6] (4.15). Wrong: rejected or mis-routed orders.
- [ ] `ka10099` / `ka10100` flag values for halted, managed, warning and liquidation instruments [R] (4.7). Wrong: an order in a restricted instrument.
- [ ] `trde_able_qty` is the sellable quantity [V:A15]; when it changes, and whether it already excludes shares in open sell orders, is UNKNOWN (4.18). Wrong: oversell rejections or a missed exit.
- [ ] `100stk_ord_alow_amt` is cash-only buying power; `ord_alow_amt` may include credit [V:A14] names, [R] meaning (4.16). Wrong: 미수 (unsettled credit) is created.
- [ ] `00`: the completion test `902 == 0` [V:A20]; status texts in field 913 [C:13] are used for logs only; 907 values (`1` 매도, `2` 매수) are document copy only [V:D1], so the side comes from our own ledger (5.8). Wrong: an order believed dead is still live and the agent re-orders, or a fill is booked on the wrong side.
- [ ] `0s` 215 codes for open and close [V:A21,D1] (a transcription of the spec, not a live capture), [C:22]; `0B` field 290 values [V:A19] (5.8). Wrong: orders outside the session.
- [ ] `1h`: field 9068 is the VI kind (`1` 정적, `2` 동적, `3` 동적+정적, `4` 연장) [V:A28,A13], not a triggered / released flag (corrected in the skeptic pass); how a release frame is marked and the 9069 values are UNKNOWN; nine of the thirteen field ids are document copy only [V:D1] (5.8). Wrong: orders during a volatility interruption.
- [ ] Minute bars: start or end label, forming bar included or not [R] / UNKNOWN (4.5); `upd_stkpc_tp = "1"` means adjusted [R] (4.6). Wrong: signals from incomplete or unadjusted data.
- [ ] `trde_prica` unit is million KRW in daily bars [V:A8]; units in ranking rows [R] (4.6, 4.11). Wrong: liquidity filters off by orders of magnitude.
- [ ] Ranking request fields and list keys [R]; `mang_stk_incls` direction [C:29] (4.9 to 4.11). Wrong: empty or unfiltered candidate lists.
- [ ] Code normalisation: `A` prefix, `_NX` / `_AL` suffix, letters inside codes [V:A15,O3,G17], [R] for other TRs (3.6). Wrong: an order or a position matched to the wrong symbol.
- [ ] `ka10001` keys other than the limit-price fields (`stk_nm`, `pred_pre`, `flu_rt`, `trde_qty`, `open_pric`, `high_pric`, `low_pric`) [R] (4.3). Wrong: signals computed from missing values. Verify: P4.
- [ ] `ka10004` key spellings: sell side [V:A7]; `buy_fpr_req` and the buy-side level keys by symmetry [R]; the ask side is listed from level 10 down to 1 (4.4). Wrong: a limit price taken from the wrong level.
- [ ] `0B` field ids 11, 12, 27, 28 [R] (not reproduced in the skeptic pass), and what the `0D` sizes 61 to 80 cover: KRX-only and NXT-only sizes arrive in 6044 to 6087 [V:A19] (5.8). Wrong: a limit price or a liquidity check from the wrong field.
- [ ] The environment guard: mode, host and key pair cannot be mixed (design, 1). Wrong: a test order on the real account.

### 9.3 Wrong balance, position or P&L

- [ ] `kt00018`: list key `acnt_evlt_remn_indv_tot` and core fields [V:A15], third party only; `prsm_dpst_aset_amt` [V:A15,B8]; `stk_nm`, `pur_amt`, `evlt_amt`, fee fields [R] (4.18). Wrong: holdings read as empty.
- [ ] `kt00018` paging: more than one page exists for larger portfolios [V:A15]; rows per page UNKNOWN; first-page headers [C:7] (3.4, 4.18). Wrong: truncated holdings and false "position missing" alarms.
- [ ] `kt00018` `qry_tp` `1` 합산 vs `2` 개별 [V:A15,G7]; `dmst_stex_tp` `KRX` returns positions bought on NXT too [V:G12], weak; [C:26] (4.18). Wrong: missing or duplicated positions.
- [ ] `rmnd_qty` vs `trde_able_qty` vs unsettled buys and sells [V:A15], timing UNKNOWN (4.18). Wrong: position size off during T+2.
- [ ] `pur_pric` is the average purchase price [V:A15] name, [R] meaning; whether fees are included UNKNOWN (4.18). Wrong: P&L off.
- [ ] 15-digit zero-padded, sign-first numbers in `kt000xx` [V:A15], widths elsewhere [R]; `prft_rt` / `tot_prft_rt` are two-decimal percentages, so `int()` fails [V:A15]; padding in `kt00007` / `kt00009` [C:25] (3.5). Wrong: parse failures or sign loss.
- [ ] `stk_cd` prefix in holdings rows: `A` 주식, `J` ELW, `Q` ETN [V:A15], one blog (3.6). Wrong: a holding not matched to its symbol.
- [ ] `kt00001`: `entr` [R] (which 예수금 it is, and the number format of this TR); `ord_alow_amt`, `100stk_ord_alow_amt`, `d2_entra`, `pymn_alow_amt` [V:A14] names; `qry_tp` `3` 추정 vs `2` 일반 [V:A14]; reaction to an accepted but unfilled buy UNKNOWN (4.16). Wrong: buying power overstated.
- [ ] `kt00004`: request values, list key and every field [R] (4.17). Wrong: dashboard totals wrong. Not used for decisions.
- [ ] `ka10075`: request `all_stk_tp`, `trde_tp`, `stk_cd`, `stex_tp` [V:A16,B9,G7] (the `qry_tp` / `sell_tp` variant was ka10076's; [C:9] resolved at blog level); `stex_tp` `0` / `1` / `2` [V:A16,A17], never `3` [C:10]; row fields except `ord_no` / `oso_qty` / `orig_ord_no` [R], `io_tp_nm` values [R] (4.19). Wrong: open orders invisible, duplicate orders follow.
- [ ] `ka10076`: `qry_tp` `1` = 종목 and executed-price key `cntr_pric` [V:A16] ([C:11] and [C:12] resolved at blog level), order-based rows without `cntr_no` [V:A16,A17], today only [R], fee and tax fields [R] (4.20). Wrong: fills missed or double-counted.
- [ ] `kt00007` / `kt00009`: list keys and field names [R] (two targeted searches found none), `cntr_no` only in `kt00009` [V:A17]; `kt00009` with `qry_tp = "0"` also returns orders without a fill (`cntr_qty` 0) [V:A17] (4.21, 4.22). Wrong: the end-of-day audit compares the wrong columns or counts unfilled rows as executions.
- [ ] `ka10074` list items [R]; `ka10085` request, list key and fields [R] (4.23, 4.24). Wrong: realised P&L report wrong.
- [ ] WebSocket `00`: 911 is the quantity of this event per one blog [V:A20], "cumulative" in recall; 914 / 915 per-fill detail; 910 price; 938 / 939 fee and tax [C:13], [R] (5.8). Wrong: fills double-counted in the local ledger. Our rule: never add up 911; book from REST.
- [ ] WebSocket `04`: 951 is not cash [C:3] (neither reading has a source); 930 / 931 / 932 / 933 [V:A20,D1]; 933, not 930, is the sellable quantity [V:A20]; events only on fills [V:A20] (5.8). Wrong: cash or position taken from the wrong field.
- [ ] `00` / `04` are delivered for the token's account without an item [V:D1,A20]; the REG literal is `"item": []` in the only sourced example [V:A20], `[""]` is the fallback; the literal for `0s` is UNKNOWN (5.5). Wrong: no order events at all. Verify: P10.
- [ ] Missed real-time events are not replayed after a reconnect [R] (5.9). Wrong: stale state until the next reconcile.
- [ ] Account TR limits: which api-ids are at 1/s, `kt00018` at 3/s or 1/s [C:5]; community measurements of about 1 call/s per TR, quote TRs included [V:G1,A3] (6.1). Wrong: throttled reconcile, stale balances, possible query restriction.
- [ ] Order numbers restart each day [R] (4.15). Wrong: ledger key collisions across days.
- [ ] Trade date of NXT pre-market and after-market fills in account TRs UNKNOWN (4.18). Not relevant while v1 trades KRX only.
- [ ] Mock commission and tax: 0.35% commission and 0.23% 제세금 on a dated page about the legacy mock service [V:B11]; nothing found for the REST mock in 2026 [C:35] (7.1). Wrong: mock P&L compared with production expectations.
- [ ] Registration cap for real-time symbols: 100 per group, 100 in total, or 200 per session [C:21]; whether it counts symbols or symbol-type pairs is UNKNOWN (5.5). Wrong: silently missing quotes for held symbols.

### 9.4 Go-live gate (design)

1. Sections 9.1 to 9.3 ticked, each with a note of the page read or the capture that proved it.
2. Probe steps P1 to P11 run on mock; captures stored; section 4 examples replaced by captured fixtures.
3. Every conflict row in section 8.3 resolved or explicitly accepted, with its configuration switch set.
4. Limiter values confirmed against the per-TR pages of the API guide on the day before go-live,
   because they changed three times in one quarter.
5. One full mock trading day without an unexplained `reconcile_diff`, an `UNKNOWN` order state left
   open, or an unhandled real-time code.
6. Production day one is read-only; day two trades one share per order with a human watching.

---

## 10. Change log (skeptic pass)

2026-12-22 (KST). Three skeptics re-checked 80 critical claims of this file (29 on authentication,
limits and quotes; 29 on orders and account; 22 on the WebSocket): 57 confirmed, 7 contradicted, 16
unverifiable. Evidence: 106 WebSearch answers (9 further searches were refused when the shared budget
ran out), answer summaries only. No page, repository or package was opened, nothing was sent to a
Kiwoom endpoint, and the official specification was still not read. Most confirmations are second
readings of the AlgoLab articles this file already cited, so they add little independence (8.1).

### 10.1 Corrected text (contradicted verdicts)

| Claim | Before | Now | Sections | Evidence (URLs in 8.2) |
|---|---|---|---|---|
| A13 first request of a paged query | no `cont-yn` / `next-key` headers by default | `cont-yn: N` with an empty `next-key` by default; `omit` is the fallback | 3.1, 3.4, 4.12 | mixed, [C:7]: https://algolab.co.kr/blog/kiwoom-rest-api-continuous-query-next-key-2026 [V:A5], a wrapper's defaults [V:B5] and the blog's order example [V:A11], against https://algolab.co.kr/blog/kiwoom-openapi-plus-to-rest-migration-2026 [V:A34] |
| O10 `mdfy_qty` | wholly unknown | `"0"` = the whole remaining quantity per one blog; a positive value is still unknown; a computed `"0"` is refused | 4.13, 4.14 | mixed, new row [C:38]: https://algolab.co.kr/blog/kiwoom-rest-api-order-modify-cancel-kt10002-2026 [V:A12] |
| AC06 `ka10075` request | two shapes in conflict | `all_stk_tp`, `trde_tp`, `stk_cd`, `stex_tp`; `qry_tp` / `sell_tp` are `ka10076`'s names | 4.19 | https://algolab.co.kr/blog/kiwoom-rest-api-unfilled-order-ka10075-2026 [V:A16] and a tool listing [V:B9]; [C:9] resolved at blog level |
| AC08 `ka10076` | `qry_tp` `1` and the price key in conflict | `1` = 종목 and the price key is `cntr_pric`; `1` = 체결 and `cntr_uv` belong to `kt00009` | 4.20, 4.22 | [V:A16] and https://algolab.co.kr/blog/kiwoom-rest-api-order-fill-status-kt00009-2026 [V:A17]; [C:11] and [C:12] resolved at blog level |
| W08 account REG literal | `"item": [""]` | `"item": []`, the only sourced literal; `[""]` is the fallback; `0s` goes in its own REG and its literal is unknown | 5.5, 5.10 | https://algolab.co.kr/blog/kiwoom-realtime-order-fill-00-balance-04-2026 [V:A20]; https://algolab.co.kr/blog/kiwoom-rest-api-market-status-0s-215-2026 [V:A21] |
| W18 `1h` field 9068 | `1` triggered, `2` released | the VI kind: `1` 정적, `2` 동적, `3` 동적+정적, `4` 연장. Any `1h` frame pauses its symbol; the old rule would have resumed orders on a dynamic VI | 5.7, 5.8 | https://algolab.co.kr/blog/vi-volatility-interruption-algotrading-bot-2026 [V:A28]; https://algolab.co.kr/blog/kiwoom-rest-api-aftermarket-ka10087-removed-2026 [V:A13] |
| W21 registration cap | 100 per group or 100 in total | three versions; 200 symbols per session is the best-sourced one; the client still keeps at most 100 | 5.1, 5.5, 5.9 | mixed, [C:21]: https://openapi.kiwoom.com/intro [V:O1] and [V:A19,A33], against [V:B4,B5] |

### 10.2 Confirmed verdicts (57)

Upgraded or re-sourced: the two REST hosts [V:O3,A23,G24]; mock = KRX only, now from an official-guide
snippet [V:O3]; the token response names `token`, `token_type`, `expires_dt` [V:O3,A1]; `return_code`
as number or string [V:A2] (C27 resolved); the action on 8031 (C18 resolved); deletion of `trde_tp` 62
[V:A13,O6] (C1 resolved); the api-id mapping of kt10000 to kt10003, whose dissent was downgraded
(C36); `ka10004` sell-side key spellings [V:A7]; `ka10099` `mrkt_tp` values `2`, `3`, `4`, `30`
[V:A9]; `kt00018` code prefixes and `prsm_dpst_aset_amt` [V:A15,B8]; `ka10075` / `ka10076` request
tags; the bare token in LOGIN and the `name` key of REAL frames [V:A19]; `00` names 914 / 915 and 919,
`04` ids 950 and 990 to 993 [V:A20]; `0D` ids 21, 121, 125 [V:A19]; the mock commission figure, now a
dated source [V:B11].

Confirmed with a caveat written into the text: the KST reading of `expires_dt` is an assumption
(2.1); the scope of a revoke is unknown (2.3); an unregistered IP may surface as 8010, 8050 or 8052
and HTTP 403 was not re-found (2.4); the lockout reading of 8050 is single-source; daily bars are not
guaranteed to be unsigned (3.5); the success text of an order response is unverified (4.12); `0B` ids
11, 12, 27, 28 went from [V] to [R]; the 907 value mapping and the `00` ids 9001, 900, 901 are
document copy only; `1h` has four ids with a second source and nine without; field 911 is "this
event" in the one source found, so it is never added up [C:13]; "nothing is restored after a
reconnect" is a sourced procedure, not a stated server behaviour.

### 10.3 Unverifiable verdicts (16): still [R] or UNKNOWN, each one in section 9

A05 `return_code` in the token success response; A06 `api-id` header on the token call; A09 whether a
new token invalidates the old one; Q02 the other `ka10001` keys; Q08 ranking list keys and filters;
O12 absence of an idempotency key; O13 re-sending an order after 429 / 1700; O14 daily restart of
order numbers; O15 prefixed or suffixed codes in order bodies; AC02 the other `kt00018` keys and what
`trde_able_qty` excludes; AC04 `entr`; AC10 `kt00004` / `kt00007` / `kt00009` / `ka10085` keys; W12
`04` field 951; W16 the full 215 code list; W17 nine `1h` ids; W20 the duplicate-session frame.

### 10.4 Design changes made while weighing the evidence

- Paging: `paging.first_request_headers` defaults to `send_n`, on order TRs too (3.4).
- Token call: the `api-id` header is no longer sent by default; `auth.send_api_id_header` adds it (2.1).
  This follows recall only (A06).
- Errors: 8052 added as halt; a four-digit top-level `return_code` is read as a detailed code
  (`kw_detail_code`, 3.7); a 1700 is never retried immediately; an order is re-sent after
  re-authentication only for 8005 / 8031 / 8103, and never automatically after 8003, a bare
  `return_code` 3, HTTP 401 or 8010 (6.5, 6.6).
- Orders: bodies are built from scratch; `orders.market_price_value` has three values; the quantity
  guard `order_qty_field` refuses a computed `"0"`; the api-id whitelist is kt10000, kt10001, kt10003
  (plus kt10002 when enabled) and applies to a starter kit as well; the `return_msg` tripwire fires
  only when a different action is named (4.12 to 4.15).
- Account: one enum per TR for `stex_tp`, `mrkt_tp`, `qry_tp`, `trde_tp`; never `stex_tp = "3"` on
  `ka10075` / `ka10076`; the `kt00009` audit skips rows without a fill (4.19 to 4.22).
- WebSocket: account REG with `"item": []`; `0s` in its own REG message; replies need only `trnm` and
  `return_code`; fill size from 915 or the change of 902, state never from the 913 text, side from our
  own ledger; 933 rather than 930 as the sellable cross-check; best bid and ask from `0D`, not from
  `0B` 27 / 28; `0D` sizes not assumed to be consolidated; the watchdog is configurable and has a loop
  breaker; a suspected duplicate-session kick no longer depends on the `R10001` text (5.3 to 5.10).

### 10.5 Bookkeeping

New source keys: O6, A27 to A34, B10, B11, G29. New conflict row: C38. New error-table row: 8052. New
gotchas: 34 to 42 (7.2). New open-question row: S16 (8.5). Working assumptions 11 to 14 added (0.3).
Questions that still need the official spec are listed in 8.5; nothing was removed from section 9.

# k1_auth_protocol — Kiwoom REST API: authentication and common protocol

Research date: 2026-12-22 (KST). Author: web-research subagent.

## 0. How to read this file (evidence levels)

| Tag | Meaning |
|---|---|
| **[V-OFF]** | VERIFIED this session, source is an official Kiwoom domain (openapi.kiwoom.com / github.com/Kiwoom-Securities). |
| **[V-3P]** | VERIFIED this session, but the source is third-party (blog, community wrapper README, issue/PR text). Treat as "someone else observed/claimed it". |
| **[RECALL]** | From the researcher's own memory of the Kiwoom REST guide. Not re-confirmed this session. |
| **[GUESS]** | Inference. Must be probed against the real API before relying on it. |

Important caveats on the "verified" label:

1. Direct fetching of every Kiwoom host is blocked in this sandbox, so **all verification is at the level of WebSearch answer summaries and quoted snippets**, not a full read of the source page. A snippet can be truncated or paraphrased. Exact field tables were NOT read from the official guide page directly.
2. The shared WebSearch budget for this turn ran out after 20 successful queries (4 more were refused). The topics that were queued but never searched are listed in section 11 and flagged in the relevant sections.
3. No third-party wrapper code was cloned, installed or executed.

---

## 1. Hosts

| Purpose | Production (실전) | Mock trading (모의투자) | Evidence |
|---|---|---|---|
| REST base URL | `https://api.kiwoom.com` | `https://mockapi.kiwoom.com` | [V-OFF] search summary of openapi.kiwoom.com guide ("운영 도메인 api.kiwoom.com, 모의투자 도메인: https://mockapi.kiwoom.com"); [V-3P] many wrappers agree |
| WebSocket base | `wss://api.kiwoom.com:10000` | `wss://mockapi.kiwoom.com:10000` | [V-3P] several independent projects; one blog states "공식 명세 기준" (algolab realtime post) |
| WebSocket path | `/api/dostk/websocket` | `/api/dostk/websocket` | [V-3P] same sources |
| Developer portal (key issue, IP registration, docs) | `https://openapi.kiwoom.com` | same portal, separate tab | [V-OFF] |

Full WebSocket URLs to configure:

```
wss://api.kiwoom.com:10000/api/dostk/websocket        # production
wss://mockapi.kiwoom.com:10000/api/dostk/websocket    # mock
```

Notes:

- WebSocket uses a **non-standard port 10000**. The VM's egress firewall / any HTTP proxy must allow TCP 10000 to both hosts. REST is plain 443. [V-3P for the port]
- Official sample repo names the four endpoints `PRD`, `MOCK`, `W_PRD`, `W_MOCK` and ships the defaults built in ("기본 키움 엔드포인트가 내장"). [V-OFF: github.com/Kiwoom-Securities/Kiwoom-REST-API README, via search summary]
- Mock and production keys are different and not interchangeable: using a key on the wrong host yields error **8030** (see section 7). [V-3P]

---

## 2. OAuth

### 2.1 Token issue — api-id `au10001` (접근토큰 발급)

| Item | Value | Evidence |
|---|---|---|
| Method | `POST` | [V-OFF] ("접근토큰발급 POST /oauth2/token") |
| Path | `/oauth2/token` | [V-OFF] |
| Full URL | `https://api.kiwoom.com/oauth2/token` (prod), `https://mockapi.kiwoom.com/oauth2/token` (mock) | [V-OFF]/[V-3P] |
| Grant | OAuth 2.0 client credentials | [V-OFF] ("OAuth 2.0 클라이언트 자격 증명 방식") |
| Content-Type | `application/json;charset=UTF-8` | [V-3P] |
| `authorization` header | not sent (no token yet) | [RECALL] |
| `api-id` header | `au10001` is the TR id of this call. Whether the header must be sent on the token call is **unconfirmed**; official samples as recalled send only Content-Type. | [RECALL] / unknown |

Request body (JSON):

| Field | Korean name | Type | Required | Value | Evidence |
|---|---|---|---|---|---|
| `grant_type` | grant_type | String | Y | literal `client_credentials` | [V-OFF]/[V-3P] |
| `appkey` | 앱키 | String | Y | App Key from the portal | [V-OFF]/[V-3P] |
| `secretkey` | 시크릿키 | String | Y | App Secret from the portal | [V-OFF]/[V-3P] |

Note the Kiwoom-specific names: `appkey` / `secretkey` (NOT `client_id`/`client_secret`, and NOT KIS's `appsecret`). [V-3P]

```json
{
  "grant_type": "client_credentials",
  "appkey": "AxserEsdcredca.....",
  "secretkey": "SEefdcwcforehDre2fdvc...."
}
```

Response body (JSON):

| Field | Korean name | Type | Notes | Evidence |
|---|---|---|---|---|
| `expires_dt` | 만료일 | String(14) | Absolute expiry timestamp `yyyyMMddHHmmss`, **KST wall clock**, no timezone marker. Official example value `"20241107083713"`. There is NO `expires_in`. | [V-3P] (algolab; PR goodbyestarwars/tistory-ticker#488 "expires_in이 아니라 expires_dt(KST 절대 시각)") |
| `token_type` | 토큰타입 | String | `bearer` (lower case in the response as recalled; send as `Bearer`) | field [V-3P]; casing [RECALL] |
| `token` | 접근토큰 | String | The access token. Field is `token`, NOT `access_token`. | [V-3P] |
| `return_code` | 결과코드 | Number | `0` on success | [RECALL] for the token response (see conflict below) |
| `return_msg` | 결과메시지 | String | e.g. `정상적으로 처리되었습니다` | [RECALL]; the exact success string was NOT found by search |

Literal success example (reconstructed: field names verified, `return_*` and `token_type` value from recall):

```json
{
  "expires_dt": "20241107083713",
  "token_type": "bearer",
  "token": "WQJCwyqInphKnR3bSRtB9NE1lv...",
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

CONFLICT to record: algolab's token post says "au10001 응답 필드는 expires_dt·token_type·token 셋뿐". My recall of the official example includes `return_code`/`return_msg` as well. Implementation rule: parse `token` and `expires_dt` as required; treat `return_code`/`return_msg`/`token_type` as optional; if `return_code` is present and non-zero, or `token` is missing, treat as failure.

### 2.2 Token lifetime

| Claim | Source | Evidence |
|---|---|---|
| "접근토큰의 유효기간은 24시간이며, 매 24시간마다 재발급이 필요합니다." | https://openapi.kiwoom.com/intro/serviceInfo (서비스 이용안내) | [V-OFF] via search summary restricted to kiwoom domains |
| The au10001 spec page itself does not state hours; only `expires_dt` is authoritative. | https://algolab.co.kr/blog/kiwoom-rest-api-token-expiry-revoke-2026 | [V-3P] |
| "토큰 유효기간 24시간" | younghwan91/kiwoom-client README | [V-3P] |
| Some guides cache conservatively for 23 h | search summary (unnamed blog) | [V-3P] |

These are compatible. Implementation rule: **never hardcode 24 h**. Parse `expires_dt` as `datetime.strptime(v, "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo("Asia/Seoul"))`, refresh proactively (third-party practice: 60 s to 10 min before expiry), and also refresh reactively on the invalid-token signal (section 7.2).

Not verified: whether the expiry is exactly issue-time + 24 h or a fixed daily cut-off. Log `expires_dt - now` on first issue to find out.

### 2.3 Token revoke — api-id `au10002` (접근토큰폐기)

| Item | Value | Evidence |
|---|---|---|
| Method / Path | `POST /oauth2/revoke` | [V-3P] (Scribd copy of the official doc: "au10002 ... URL /oauth2/revoke, Method POST, Format JSON") |
| Content-Type | `application/json;charset=UTF-8` | [V-3P] |

Request body:

| Field | Type | Required | Evidence |
|---|---|---|---|
| `appkey` | String | Y | [V-3P] (algolab: "appkey, secretkey, token을 담아 호출") |
| `secretkey` | String | Y | [V-3P] |
| `token` | String | Y | the token to revoke; [V-3P] |

```json
{ "appkey": "AxserEsdcredca.....", "secretkey": "SEefdcwcforehDre2fdvc....", "token": "WQJCwyqInphKnR3bSRtB9NE1lv..." }
```

Response body: only `return_code` and `return_msg`. [V-3P]

```json
{ "return_code": 0, "return_msg": "정상적으로 처리되었습니다" }
```
(success string is [RECALL])

Operational guidance found: revoke is not needed in normal operation; in a multi-process setup keep revoke as a manual operator command only, because it kills the token for every process sharing the app key. [V-3P: algolab]

### 2.4 IP binding / registered-IP requirement

| Fact | Evidence |
|---|---|
| "App Key 발급을 위해 IP 등록이 필요합니다 ... 허용된 IP에서만 API 인증이 가능합니다." IP registration is a precondition of key issue. | [V-OFF] openapi.kiwoom.com/intro/serviceInfo |
| Up to **10** IPs can be registered; unused ones should be deleted. | [V-OFF] same page |
| The IP to register is the **outbound public IP** of the caller (cloud VM: its static/elastic egress IP; behind NAT: the NAT gateway IP). | [V-3P] |
| Calling from an unregistered IP fails already at token issue with **8050 "지정단말기 인증에 실패했습니다"**. | [V-3P] (Soochol/vallythevally, ahnchul0-hue/GBV) |
| Error **8010** = token was issued from a different IP than the one now calling ("Token을 발급받은 IP와 서비스를 요청한 IP가 동일하지 않습니다"). I.e. a token is bound to the IP that issued it. | wording [RECALL]; "8010 ... IP 관련 문제로 언급된 사례" [V-3P] |
| Whether the IP allow-list is enforced identically on `mockapi.kiwoom.com` | **UNKNOWN** — not found. Assume yes. |
| Whether the WebSocket LOGIN is IP-checked | **UNKNOWN**; one project reports 8050 on WebSocket LOGIN (kims34/openpilot-opkr PR titles "8050 LOGIN"). Assume yes. [V-3P, weak] |

Consequences for our design: the VM needs a **static public egress IP** registered in the portal before the first run; a developer laptop is a different IP and needs its own registration; a token issued on the laptop must not be copied to the VM (8010).

### 2.5 Does issuing a new token invalidate the old one?

**NOT CONFIRMED by any source.** What was found:

- younghwan91/kiwoom-client issue #172 explicitly lists it as unverified: "키움이 새 발급 때 이전 토큰을 무효로 한다면(확인 필요)". [V-3P]
- kiwoom-client troubleshooting: if 8005 persists after automatic re-issue, "공유 앱키의 토큰 폐기 의심" — i.e. another process using the same app key revoked/replaced it. [V-3P]
- Another project hit `8005 Token이 유효하지 않습니다` caused by "서버 중복 실행 또는 캐싱된 만료 토큰 충돌" and fixed it by killing the duplicate process and clearing the cached token. [V-3P] Suggestive, not proof.
- Soochol/vallythevally (issue #19, PR #22, PR #835) claims **repeated token issuance triggers an account-level 8050 lockout** ("반복 발급은 계정 단위 8050 잠금을 부른다"), and therefore: persist the token outside the repo, reuse it across restarts while valid (more than 10 min before expiry), enforce a minimum of 10 minutes between issuances, and on 8050 stop all retries and issuance until an operator intervenes. The 10-minute figure is their own choice with no official basis. [V-3P, single source]
- A different PR (kims34/openpilot-opkr #330) cites a Kiwoom Q&A answer suggesting 8050 should be treated as a token/login-auth problem rather than purely an IP classification. [V-3P, single source]

Design rules that are safe under every hypothesis:

1. Exactly **one token owner** per app key (single process, `asyncio.Lock` around issue/refresh, single-flight).
2. **Persist** `{token, expires_dt, issued_at, env}` (SQLite or a 0600 file outside the repo) and reuse on restart; do not issue a token on every container start.
3. On invalid-token (section 7.2): re-issue only if the token used by the failed request is still the current one (compare-and-swap), then retry the request **once**.
4. Rate-limit issuance (e.g. not more than once per N minutes); on 8050 / repeated 8001/8002 **halt and alert** via Telegram, no retry loop.
5. Never share one app key between the dev laptop and the VM at the same time.

---

## 3. Common TR calling convention

### 3.1 Request

| Item | Value | Evidence |
|---|---|---|
| HTTP method | **POST for every TR**, including pure queries | [V-3P] ("모든 요청이 POST 이고, 호출할 API는 URL이 아니라 api-id 헤더로 지정") |
| TR selection | header `api-id` (e.g. `ka10001`, `kt00018`, `kt10000`), not the URL | [V-3P] |
| URL | one path per category (section 3.2); many TRs share a path | [V-3P] |
| Body | JSON object of TR-specific parameters; **all values are strings** (including quantities/prices) | [V-3P] + [RECALL] |
| Account number | Not part of the common header. As recalled, order/account TRs carry no account number: the token (app key) identifies the account. | [RECALL] — search for this was refused by the budget; confirm with kt10000/kt00018 spec |

Request headers:

| Header | Korean name | Type | Required | Len | Description | Evidence |
|---|---|---|---|---|---|---|
| `authorization` | 접근토큰 | String | Y | 1000 | `Bearer <token>` — "토큰 지정시 토큰타입("Bearer") 붙혀서 호출" | [V-3P] (Scribd copy of official doc; algolab code); length [RECALL] |
| `api-id` | TR명 | String | Y | 10 | TR id | [V-3P]; length 10 from Scribd copy |
| `cont-yn` | 연속조회여부 | String | N | 1 | On a continuation request set to the `cont-yn` value from the previous **response header** (`Y`) | [V-3P] (Scribd copy: "Header cont-yn 연속조회여부 String N 1") |
| `next-key` | 연속조회키 | String | N | 50 | On a continuation request set to the `next-key` value from the previous response header | [V-3P] (Scribd copy: "next-key 연속조회키 String N 50") |
| `content-type` | | | Y | | `application/json;charset=UTF-8` | [V-3P] |

Header names are written lower-case with hyphens in the docs and samples. HTTP headers are case-insensitive, but keep them lower-case to match.

Literal request example (current price, `ka10001`):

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

### 3.2 URL path per category

| Path | Category | Example TRs | Evidence |
|---|---|---|---|
| `/oauth2/token` | OAuth issue | au10001 | [V-OFF] |
| `/oauth2/revoke` | OAuth revoke | au10002 | [V-3P] |
| `/api/dostk/stkinfo` | 종목정보 | ka10001 (주식기본정보/현재가) | [V-3P] |
| `/api/dostk/mrkcond` | 시세 | ka10004 (호가) | [V-3P] |
| `/api/dostk/chart` | 차트 | ka10079 tick, ka10080 minute, ka10081 day, ka10082 week, ka10083 month, ka10094 year — same URL, distinguished only by api-id | [V-3P] |
| `/api/dostk/acnt` | 계좌 | ka00001 (계좌번호조회), kt00001 (예수금상세현황), kt00004 (계좌평가현황), kt00018 (계좌평가잔고내역) | [V-3P] |
| `/api/dostk/ordr` | 주문 | kt10000 buy, kt10001 sell (kt10002 modify, kt10003 cancel as recalled); reserved-order TRs also POST here | [V-3P]; kt10002/kt10003 [RECALL] |
| `/api/dostk/rkinfo` | 순위정보 | ka10032 (거래대금상위) etc. | path name [RECALL]; not confirmed by search |
| `/api/dostk/frgnistt` | 기관/외국인 | | [RECALL] |
| `/api/dostk/sect` | 업종 | | [RECALL] |
| `/api/dostk/shsa` | 공매도 | | [RECALL] |
| `/api/dostk/thme` | 테마 | | [RECALL] |
| `/api/dostk/etf`, `/api/dostk/elw` | ETF / ELW | | [RECALL] |
| `/api/dostk/slb` | 대차거래 | | [RECALL] |
| `/api/dostk/crdordr` | 신용주문 | | [RECALL] |
| `/api/dostk/websocket` | 실시간 + 조건검색 (WebSocket, port 10000) | | [V-3P] |

Calling a TR on the wrong path returns error 1504 "해당 URI에서는 지원하는 API ID가 아닙니다". [V-3P] So the client needs a static `api_id -> path` map; the per-TR research notes are the authority for each TR's path.

The official repo says the product now covers domestic + US stocks, 337 APIs (third parties quote "337"; the official README's Postman section lists 306 HTTP requests per environment and 362 Python examples). [V-OFF/V-3P]

### 3.3 Response

Response headers:

| Header | Meaning | Evidence |
|---|---|---|
| `cont-yn` | `Y` when more data exists, otherwise `N` | [V-3P] |
| `next-key` | opaque continuation key (max 50 chars) | [V-3P] |
| `api-id` | echoes the TR id | [RECALL] |

Response body envelope (present in every TR response next to the TR-specific fields, flat at the top level — there is no `data`/`output` wrapper):

| Field | Type | Meaning | Evidence |
|---|---|---|---|
| `return_code` | **JSON number** | `0` = success; non-zero = failure class | [V-3P] (literal `"return_code": 0` in an order response) |
| `return_msg` | String | Human message; on errors it embeds the 4-digit cause code, e.g. `[8005:Token이 유효하지 않습니다]` | [V-3P] |

Literal order response example ([V-3P] for `return_code`/`return_msg`; `ord_no`/`dmst_stex_tp` shape is [RECALL]):

```json
{
  "ord_no": "00024",
  "dmst_stex_tp": "KRX",
  "return_code": 0,
  "return_msg": "KRX 매수주문이 완료되었습니다."
}
```

List-type TRs return one named array (e.g. `stk_min_pole_chart_qry` for ka10080) of objects whose values are all strings. [V-3P]

### 3.4 Continuation / paging protocol

1. First request: `cont-yn: N`, `next-key:` (empty). [RECALL: official samples send these defaults.] CONFLICT: algolab advises NOT sending `cont-yn` at all on the first request ("cont-yn은 2회차부터만 채웁니다(첫 요청에 넣으면 안 됩니다)") [V-3P]. Both headers are documented as optional, so **omitting them on the first request is the safe choice that satisfies both sources**.
2. Read `cont-yn` and `next-key` from the **response headers** (not the body). [V-3P]
3. If `cont-yn == "Y"`: repeat the same request (same URL, same `api-id`, **same body**) with headers `cont-yn: Y` and `next-key: <value from response>`. [V-3P]
4. Stop when response `cont-yn != "Y"`. Additional safety stops (our own, no official basis): empty `next-key`, unchanged `next-key`, empty page, max-page cap.
5. Every continuation call counts against the per-TR rate limit (section 8).

Pitfall: `return_code == 0` with fewer rows than expected does not mean "no more data" — check the headers. [V-3P] Another pitfall: some TRs return `return_code=0` with a full-length array whose rows are all empty strings (e.g. same-day query before close); test the first row's key field for `""`. [V-3P: SungmanHan/kiwoom-rest-api-java]

---

## 4. Value formats

General rule: **every business value in request and response bodies is a string**; only `return_code` is a number. [V-3P]

| Aspect | Format | Evidence |
|---|---|---|
| Numbers | decimal digits in a string, optionally with sign prefix, leading zeros, and (reported by one source) thousands commas | [V-3P] |
| Sign prefix | `+` / `-` in front, e.g. `"+70000"`, `"-1.23"`, `"-16500"` | [V-3P] |
| Which fields carry the sign | CONFLICT. (a) SungmanHan/kiwoom-rest-api-java (production record): on a down day `cur_prc` came unsigned (`"201500"`) and only "대비" fields (`pred_pre`, `flu_rt`, `trde_tern_rt`) were signed. (b) Other repos/examples show `"cur_prc": "-222500"` where the sign on the price encodes direction vs previous close (the classic Kiwoom OpenAPI+ convention). | both [V-3P] |
| Zero padding | Account-type TRs (kt000xx) return fixed-width zero-padded strings, e.g. `"000000000017534"`, `"000000000000003"`. | [RECALL]; search only confirmed that clients strip leading zeros (`0012`) [V-3P] |
| Empty string `""` | means "no value", distinct from `0` | [V-3P] |
| Rates | decimal string with sign, e.g. `"-1.23"`; account TRs may zero-pad (`"-00000001.23"`-like) | first part [V-3P], second [GUESS] |
| Date | `YYYYMMDD`, e.g. `"20250122"` (`dt`, `base_dt`, `strt_dt`, `end_dt` ...) | [V-3P] |
| Time | `HHMMSS`, e.g. `"153000"` | [V-3P] |
| Date-time | 14 digits `YYYYMMDDHHMMSS`: `expires_dt` `"20241107083713"`, minute/tick chart `cntr_tm` `"20250917132000"` | [V-3P] |
| Timezone | KST, implicit | [V-3P] for `expires_dt`; assumed for market data |
| Ordering | chart arrays arrive newest first | [V-3P] |

Recommended parser (tolerant of every variant above):

```python
def kw_num(s: str | None) -> Decimal | None:
    if s is None: return None
    t = s.strip().replace(",", "")
    if t == "": return None            # "no value", not zero
    sign = -1 if t[0] == "-" else 1
    t = t.lstrip("+-")
    return sign * Decimal(t)           # Decimal handles leading zeros
```

Price rule: because of the sign conflict, store `abs(price)` as the price and take direction only from the explicit change fields (`pred_pre`, `flu_rt`, or the sign-code field such as `pred_pre_sig` if present); reject a price that is `0`/missing rather than silently using it. Capture one raw down-day response per TR we use in the mock-trading smoke test and pin it as a fixture.

### 4.1 Stock code formats

| Form | Meaning | Evidence |
|---|---|---|
| `039490` (plain 6 chars) | KRX | [V-OFF] (guide: "거래소별 종목코드 (KRX:039490, NXT:039490_NX, SOR:039490_AL)") |
| `039490_NX` | NXT (Nextrade ATS) | [V-OFF] |
| `039490_AL` | SOR / 통합 (KRX+NXT consolidated) | [V-OFF] |
| `A039490` | `A` prefix on `stk_cd` in account-balance responses (kt00018 etc.) — strip it before matching | [RECALL]; not confirmed by search |

Rules found:

- Single-stock quote TRs select the venue through the `stk_cd` suffix. [V-3P]
- Order / account TRs select the venue through a body field **`dmst_stex_tp`** with values `KRX`, `NXT`, `SOR`. [V-3P] One wrapper shows a `"01"`-style code for the same idea in another TR; values are per-TR, check each spec. [V-3P]
- Some query TRs take `stex_tp`; for ka10004 (호가) the parameter is reportedly ignored and the suffix must be used. [V-3P]
- A response to an `_AL`/`_NX` request returns `stk_cd` **with the suffix**; normalise before joining with 6-char codes. [V-3P]
- Normaliser: `code = raw.strip(); code = code[1:] if code[:1] == "A" and len(code.split("_")[0]) == 7 else code; base, _, venue = code.partition("_")`.
- 6 "digits" is not guaranteed: newer KRX short codes can contain letters (e.g. ETN/ELW and post-2024 alphanumeric codes). Validate as `[0-9A-Z]{6}`, not `\d{6}`. [RECALL/GUESS]
- **Mock trading supports KRX only** (no NXT/SOR). [V-3P, several sources, one says this is written in the official docs]

---

## 5. Prerequisites

Official flow (https://openapi.kiwoom.com/intro/serviceInfo) [V-OFF]:

1. **Kiwoom account**: "키움 REST API 서비스는 당사 계좌를 보유한 고객에게 제공" — a Kiwoom brokerage account is mandatory.
2. **API 사용신청**: portal top-right button "API 사용신청" -> login -> accept terms and personal-info consent -> "신청하기". A KakaoTalk 알림톡 confirms. Reported constraints: PC only, application hours 07:00-22:00. [V-3P for the hours/PC detail]
3. **IP registration**: required before key issue; max 10 IPs.
4. **Account registration**: choose accounts, SMS verification; up to **20 accounts each** for real and mock.
5. **Download App Key / App Secret**: "다운로드는 1회만 가능하며 이후 비활성화" — the secret can be downloaded once; store it immediately in the secret store. If steps 3-4 are skipped the download button does not appear ("인증된 계좌가 없습니다"). [V-3P for the last sentence]
6. Real and mock keys are managed in **separate tabs**: "계좌 App Key 관리" (real) and "모의투자 App Key 관리" (mock). [V-OFF]

| Question | Answer | Evidence |
|---|---|---|
| Is an HTS ID needed? | The portal login is the Kiwoom web/HTS ID. No HTS ID appears in REST calls: the API authenticates only with app key + secret ("아이디/비밀번호로 연결하는 게 아니라 App Key · App Secret으로 연결"). | second sentence [V-3P]; first [RECALL] |
| Is the key per account? | The tab is called "계좌 App Key 관리" and the rate limit is stated "계좌별(토큰별)", which implies one key/token <-> one account. | [V-OFF] wording, interpretation [GUESS] |
| How is 모의투자 enabled? | Join Kiwoom 상시 모의투자 (kiwoom.com 모의투자 참가신청) to obtain a mock account, then register it and download a key under "모의투자 App Key 관리". | tab [V-OFF]; the join step [RECALL] — no official step-by-step found |
| Does the mock account expire? | 상시모의투자 participation is time-boxed and must be re-applied periodically, which would also require a new mock key. | [RECALL/GUESS] — confirm in the portal |
| App Key expiry / re-issue procedure | Not found. | UNKNOWN |
| Auto-termination for inactivity | One search result attributes "3개월 단위 미접속 시 매월 첫영업일 자동 해지; 접속 기준은 실서버, 모의투자 서버로만 로그인하면 해지될 수 있음" to the REST service; another result says that text is on the OpenAPI+ (OCX) page, not REST. | CONFLICT, both [V-3P] |
| Fees | none for the API itself was implied; not researched | UNKNOWN |

Official tooling (context only — do not install in this session):

- https://github.com/Kiwoom-Securities/Kiwoom-REST-API — "키움증권 공식 REST API 클라이언트 · 샘플코드 · CLI(kwcli)". [V-OFF]
- CLI: `uv tool install kwcli`, command `kiwoomcli` (`kiwoomcli setup`, `kiwoomcli auth status`, `kiwoomcli domestic stocks info --code 005930`), Python 3.13+. Setup asks for an account alias, server `[1] demo(모의투자)` / `[2] real(실전투자)`, App Key and Secret; credentials go to the OS credential store. [V-OFF]
- `.env` alternative (README 부록 A): `KIWOOM_MODE=real` + `APP_KEY`, `APP_SECRET`; `KIWOOM_MODE=demo` + `APP_KEY_MOCK`, `APP_SECRET_MOCK`. [V-OFF] Reusing these variable names in our own settings keeps us compatible with the official samples.
- The Postman collection does not include WebSocket; realtime is demonstrated in `examples/`. [V-OFF]

---

## 6. Mock vs production differences

| Aspect | Production | Mock | Evidence |
|---|---|---|---|
| REST host | api.kiwoom.com | mockapi.kiwoom.com | [V-OFF] |
| WS host | wss://api.kiwoom.com:10000 | wss://mockapi.kiwoom.com:10000 | [V-3P] |
| Keys | "계좌 App Key 관리" | "모의투자 App Key 관리" (separate key pair) | [V-OFF] |
| Wrong key on wrong host | 8030 (Appkey) / 8031 (Token) | same | [V-3P] |
| Venues | KRX, NXT, SOR | **KRX only** | [V-3P] |
| Rate limit (domestic) | order TR 5/s, query TR 5/s per account(token); per-TR limits shown on each TR page | **1 call/s per TR** per account(token) | [V-OFF] openapi.kiwoom.com/intro |
| Unsupported TRs in mock | — | Some TRs are not available in mock; no list found. Each TR page states mock support. | [V-3P]; list UNKNOWN |
| Condition search over mock WS | supported | unverified ("공식 명세에 모의 WebSocket 도메인은 있으나 기능 지원을 확정하지 않습니다") | [V-3P] |
| Fill behaviour | real matching | simulated; fill quality differs; balance-reflection timing and after-hours (16:00-20:00) support are open questions raised in official repo issue #9 (no answer seen) | [V-3P] |
| Inactivity auto-termination counts | real-server access | mock-only access may not count (see section 5 conflict) | [V-3P], disputed |

Safety rule from the sources: log the active environment (host + key alias) on every start and on every order, since code alone does not show whether it is real or mock. [V-3P]

---

## 7. Errors

### 7.1 How errors are delivered

- Failures frequently come back as **HTTP 200** with a non-zero `return_code` and the 4-digit cause code inside `return_msg` (e.g. `[8005:...]`). Checking only the HTTP status misses them. [V-3P]
- Rate limit: **HTTP 429** with body `{"return_code": 5, "return_msg": "허용된 요청 개수를 초과하였습니다"}` (cause codes 1700-1702). [V-3P: kiwoom-client docs, GBV PR]
- Expired/invalid token: **HTTP 200 + `return_code` 3** (cause 8005), not HTTP 401. [V-3P: kiwoom-client FAQ]
- So `return_code` is a coarse class (0 ok, 3 auth/token, 5 rate limit, others seen: 2 with 1504 in one doc copy — unclear), and the precise code must be parsed from `return_msg` with a regex such as `\[?(\d{4})[:\]]`. [V-3P + GUESS for the regex]

### 7.2 Error code table

The official guide has an error-code table with 37 codes (count per kiwoom-client issue #192 [V-3P]). Codes below: meaning column is [V-3P] where marked, otherwise [RECALL] of the official wording.

| Code | Message / meaning | Evidence | Client action |
|---|---|---|---|
| 1501 | 잘못된 요청: API ID가 Null이거나 값이 없습니다 | [V-3P] | bug, no retry |
| 1504 | 해당 URI에서는 지원하는 API ID가 아닙니다 | [V-3P] | bug (wrong path), no retry |
| 1505 | 해당 API ID는 존재하지 않습니다 | [V-3P] | bug, no retry |
| 1511 | 필수 입력 값에 값이 존재하지 않습니다 | [RECALL] (search: "요청 필드 관련") | bug, no retry |
| 1512 | Http header에 값이 설정되지 않았거나 읽을 수 없습니다 | [RECALL] | bug |
| 1513-1516 | authorization header missing / malformed / wrong grant type / no token | [RECALL] | bug |
| 1517 | 입력 값 형식이 올바르지 않습니다 | [V-3P] | bug |
| 1687 | 재귀 호출이 발생하여 API 호출을 제한합니다 | [V-3P] | back off; some clients treat as rate limit |
| 1700 | 허용된 요청 개수를 초과하였습니다 (1701, 1702 same family) | [V-3P] | wait and retry with backoff |
| 1901 | 시장 코드값이 존재하지 않습니다 | [V-3P] | bug |
| 1902 | 종목 정보가 없습니다 (종목코드 확인) | [V-3P] | no retry |
| 1999 | 예기치 못한 에러가 발생했습니다 (+사유) | [V-3P] | limited retry for idempotent queries only |
| 8001 / 8002 | App Key와 Secret Key 검증에 실패했습니다 (8002 adds 사유) | [V-3P] | halt + alert |
| 8003 | Access Token을 조회하는데 실패했습니다 | [V-3P] ("토큰 관련") | re-issue once |
| 8005 | Token이 유효하지 않습니다 | [V-3P] | re-issue once, retry once |
| 8006 / 8009 | Access Token 생성/발급 실패 | [RECALL] | backoff, alert |
| 8010 | Token을 발급받은 IP와 서비스를 요청한 IP가 동일하지 않습니다 | [RECALL]; IP-related per [V-3P] | re-issue from this IP once; alert |
| 8011 / 8012 | grant_type missing / wrong | [RECALL] | bug |
| 8015 / 8016 | revoke failed / token missing on revoke | [RECALL] | — |
| 8020 | appkey 또는 secretkey가 들어오지 않았습니다 | [RECALL] | bug |
| 8030 | 투자구분(실전/모의)이 달라서 Appkey를 사용할수가 없습니다 | [V-3P] | halt (config error) |
| 8031 | 투자구분(실전/모의)이 달라서 Token를 사용할수가 없습니다 | [V-3P] ("모의/실전 키 불일치 계열") | discard token, re-issue once |
| 8040 | 단말기 인증에 실패했습니다 | [RECALL] | halt + alert |
| 8050 | 지정단말기 인증에 실패했습니다 (unregistered IP; possibly also repeated-issuance lockout) | [V-3P] | **halt immediately, no retry**, alert |
| 8103 | 토큰 인증 또는 단말기인증에 실패했습니다 | [V-3P] | re-issue once |

A third-party analysis says the official SDK's one-shot re-auth retry set is exactly **{8005, 8031, 8103}** and excludes 8050. [V-3P] That matches the action column above.

Retry policy for the client layer:

| Class | Retry? |
|---|---|
| Network error / timeout on a **query** TR | yes, exponential backoff with jitter |
| Network error / timeout on an **order** TR (kt10000-kt10003) | **no blind retry** — outcome unknown; reconcile via unfilled/filled-order query first |
| HTTP 429 / return_code 5 / 1700-1702 | yes after waiting (>= 1 s), through the limiter |
| return_code 3 / 8005 / 8031 / 8103 | re-issue token (single-flight), retry once |
| 8050 / 8040 / 8001 / 8002 / 8030 | no; halt trading, alert |
| 15xx / 19xx (except 1999) | no; programming or input error |

---

## 8. Rate limits (cross-reference; the limiter design depends on it)

Official statement on https://openapi.kiwoom.com/intro (공통 사항) [V-OFF via search summary]:

- 국내주식, 계좌별(토큰별): 주문 TR 1초당 5회, 조회 TR 1초당 5회; "TR별 한도는 API 가이드 각 API 상세 화면에서 확인".
- 모의투자, 계좌별(토큰별): **TR 1개당** 국내주식 1초 1회 (미국주식 1초 1회).
- (US stocks, not our scope: order 10/s, query 5/s, FX 1/s; peak 09:00-10:00 KST 3/3/1; total 50/s; chart 20/s; usa10099 5/min.)

Recent tightening reported by third parties (not seen on an official page this session) [V-3P]:

| Effective | Change | Source |
|---|---|---|
| 2026-10-29 18:00 KST | kt00018 5/s -> 3/s | suapapa/go_kioom README |
| 2026-11-12 18:00 KST | 19 domestic **account TRs** 5/s -> **1/s** (kt00004 confirmed among them; whether kt00018/kt00001 are included was not confirmed) | SISC-IT/sisc-web issue #405, PR #428 |
| notice dated 2026-12-09 | ~50 domestic **quote/chart TRs** 5/s -> **3/s** ("일시 감축") | SISC-IT/sisc-web issue #456, PR #457 (350 ms spacing) |

The first two rows disagree for kt00018 (3/s vs possibly 1/s). Also unresolved in the sources: whether "조회 TR 5/s" is per TR or summed over all query TRs.

Measured by one wrapper author: sustained ~1 req/s per TR with zero rejections, burst of about 2; limits are independent per api-id; concurrent processes/threads on the same TR break it. [V-3P]

Limiter design consequence: a **per-api-id** limiter with a per-TR configurable rate (table-driven, default conservative: 1/s for account TRs, 3/s for quote/chart TRs, 5/s for orders in production; 1/s for everything in mock), plus a global cap, with 429/return_code-5 feeding an adaptive cool-down. Keep the rates in config, not code, because Kiwoom changed them three times in two months.

---

## 9. WebSocket handshake (only the auth-related part; realtime types belong to another note)

All [V-3P] (algolab realtime post, wrapper READMEs, pabburi PHP post):

1. Connect to `wss://{host}:10000/api/dostk/websocket`.
2. Send login frame (JSON text): `{"trnm": "LOGIN", "token": "<access token>"}` — the bare token, no `Bearer` prefix.
3. Server replies `{"trnm": "LOGIN", "return_code": 0, "return_msg": "..."}`; non-zero means failure (close and do not hammer; see 8050 notes).
4. Server sends `{"trnm": "PING"}` periodically; the client must **echo the received message back unchanged**. Not answering is the most common cause of disconnects.
5. Register realtime items: `{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":["005930"],"type":["0B"]}]}`; data frames arrive with numeric FID keys.

Open: whether the WS connection survives REST token refresh/expiry, and whether a second LOGIN on the same socket is allowed. Plan: reconnect + LOGIN with the new token after each token refresh.

---

## 10. Implementation checklist derived from the above

- Settings: `KIWOOM_MODE` (`real`|`demo`), `APP_KEY`/`APP_SECRET`, `APP_KEY_MOCK`/`APP_SECRET_MOCK`; derive the four base URLs from the mode; refuse to start if the mode and the key pair disagree.
- Token manager: single-flight issue, persisted, `expires_dt` parsed as KST, proactive refresh margin, compare-and-swap reactive refresh, issuance throttle, hard stop on 8050.
- Transport: always POST, JSON, lower-case headers, `api-id` -> path map, read `cont-yn`/`next-key` from response headers.
- Envelope check on every response regardless of HTTP status: `return_code != 0` -> parse 4-digit code from `return_msg` -> typed exception.
- Parsers: tolerant numeric parser (sign, zeros, commas, empty), stock-code normaliser (`A` prefix, `_NX`/`_AL` suffix), date/time parsers for 8/6/14-digit strings in KST.
- Limiter: per-api-id token bucket from a config table + global cap; mock = 1/s per TR.
- Orders are never retried blindly.
- Infra: static egress IP registered in the portal (max 10); outbound TCP 443 and **10000** to api.kiwoom.com and mockapi.kiwoom.com.

---

## 11. Explicit unknowns / not verified this session

1. Whether issuing a new token invalidates the previous one (section 2.5).
2. Whether repeated token issuance really causes an account-level 8050 lockout, and its threshold/duration (single third-party source).
3. Exact au10001 response field list (`return_code`/`return_msg` present or not) and the exact success `return_msg` string.
4. Whether `api-id: au10001` must be sent as a header on the token call.
5. Exact token expiry rule (issue + 24 h vs fixed cut-off).
6. Whether mock (`mockapi`) enforces the IP allow-list and whether WS LOGIN is IP-checked.
7. Which price fields carry a sign, per TR (conflicting sources); zero-padding widths; `A` prefix on `stk_cd` in account TRs — all need a captured real response.
8. First-request `cont-yn`/`next-key` handling (send `N`/empty vs omit).
9. Full list of TRs unsupported in mock; mock WebSocket feature coverage.
10. Whether app key = exactly one account, and that order TRs carry no account number (search refused by budget).
11. Current per-TR rate limits after the Oct-Dec 2026 changes (official notice text not read).
12. REST inactivity auto-termination rule (conflicting attribution), App Key expiry and re-issue procedure, mock account validity period.
13. Meaning of `return_code` values other than 0, 3, 5.
14. Queued but never executed searches (budget exhausted): account-number binding of app key; kims34/openpilot-opkr 8050 analysis and the official SDK retry set; official repo issue #9 answer on mock behaviour; hyundonghwang guide details.

---

## 12. Sources (all reached through WebSearch summaries/snippets, 2026-12-22)

Official:
- https://openapi.kiwoom.com/intro/serviceInfo — 서비스 이용안내 (prerequisites, IP registration, 24 h token)
- https://openapi.kiwoom.com/intro?dummyVal=0 — intro / 공통 사항 (rate limits)
- https://openapi.kiwoom.com/guide/apiguide and https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=03 — API guide (hosts, /oauth2/token, stock-code suffix examples)
- https://github.com/Kiwoom-Securities/Kiwoom-REST-API and /blob/main/README.md — official client, samples, kwcli
- https://github.com/Kiwoom-Securities/Kiwoom-REST-API/issues/5 , /issues/9 — open user questions (time fields; mock behaviour)

Third-party:
- https://www.scribd.com/document/985843361/ — copy of the official REST document (header table, au10002)
- https://algolab.co.kr/blog/kiwoom-rest-api-token-expiry-revoke-2026 — token expiry / revoke
- https://algolab.co.kr/blog/kiwoom-rest-api-algotrading-guide-2026 , https://algolab.co.kr/kiwoom-rest-key-guide
- https://algolab.co.kr/blog/kiwoom-rest-api-chart-daily-minute-tick-2026 — chart TRs, paging, cntr_tm
- https://algolab.co.kr/blog/kiwoom-rest-api-realtime-websocket-0b-0d-2026 , https://algolab.co.kr/blog/kiwoom-rest-condition-search-websocket-2026 — WebSocket
- https://github.com/younghwan91/kiwoom-client (README, PR #24, PR #77, issue #172, issue #192) — error mapping, rate-limit measurements
- https://github.com/SungmanHan/kiwoom-rest-api-java — production pitfalls (sign, suffix, empty rows)
- https://github.com/Soochol/vallythevally/issues/19 , /pull/22 , /pull/835 — token reuse, issuance interval, 8050 halt
- https://github.com/kims34/openpilot-opkr/pull/330 — 8050 classification, official SDK retry set
- https://github.com/SISC-IT/sisc-web/issues/405 , /pull/428 , /issues/456 , /pull/457 — rate-limit changes Nov-Dec 2026
- https://github.com/suapapa/go_kioom — kt00018 limit note
- https://github.com/ahnchul0-hue/GBV/pull/1 , /pull/5 — return_msg code parsing, 8050 on unregistered IP
- https://github.com/goodbyestarwars/tistory-ticker/pull/488 — expires_dt is KST absolute time
- https://github.com/EST-team-project/Qurious/issues/152 — mock limits (KRX only, 1/s)
- https://github.com/unohee/pykiwoom-rest/blob/master/docs/KIWOOM_API_REFERENCE.md — TR list, date/time formats
- https://github.com/twbeatles/kiwoom-automatic-trader/issues/1 — 8030 in the field
- https://www.pabburi.co.kr/content/php/키움증권-rest-api-접근토큰-발급/ and the 주식주문하기 post — literal request/response examples
- https://hyundonghwang.github.io/2026/03/11/키움증권-rest-api-투자정보-가이드/ — process overview (IP max 10, separate keys)

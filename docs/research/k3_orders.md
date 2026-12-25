# k3_orders — Kiwoom REST API order TRs (kt10000–kt10003, kt10006–kt10009) and order-outcome confirmation

Research date: 2026-12-22 (KST). Author: web research subagent.

## 0. How to read this file (evidence levels — read first)

| Tag | Meaning |
|---|---|
| **[V]** VERIFIED | Stated by a source found via WebSearch this session. The URL is cited. IMPORTANT caveat: direct page fetching is blocked in this sandbox, so every [V] item was read through the WebSearch tool's answer summary / snippet of that page, not by opening the page itself. Treat [V] as "a named source says this", not "I read the official spec table". |
| **[R]** RECALL | From my own memory of the official Kiwoom REST guide (openapi.kiwoom.com) and of the older OpenAPI+ (OCX) docs. Not confirmed this session. Field names/lengths in [R] rows are probably right but must be checked against the official guide or a mock call before being relied on. |
| **[G]** GUESS | Inference. Do not build safety logic on it without a mock test. |

Search budget note: the session-wide WebSearch budget ran out after about 24 queries on this topic. The last three planned queries (literal official kt10000 response example, order-number daily reset, mock-trading restriction list) were NOT performed. Those areas are therefore [R]/[G] and listed under "Open questions".

No primary official page was reachable. The nearest things to the official spec that searches surfaced:
- A Scribd copy of the official guide: https://www.scribd.com/document/985843361/ ("키움 REST API 문서")
- Official guide URLs (blocked here, for a human to open): https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=13 (orders), `...?jobTpCode=15`, `...?jobTpCode=05`
- A repo whose title claims to be official: https://github.com/Kiwoom-Securities/Kiwoom-REST-API ("키움증권 공식 REST API 클라이언트 · 샘플코드 · CLI(kwcli)") — existence seen in search results only; officialness not confirmed.
- An OpenAPI 3.1.0 transcription: https://github.com/KKimj/Kiwoom-REST-API (third party).

---

## 1. Transport summary

| Item | Value | Evidence |
|---|---|---|
| Method / URL (cash orders) | `POST https://api.kiwoom.com/api/dostk/ordr` | [V] https://hyundonghwang.github.io/2026/03/11/키움증권-rest-api-투자정보-가이드/ ; Scribd copy shows `URL /api/dostk/ordr` for kt10000, kt10002, kt10003 |
| Method / URL (credit orders) | `POST https://api.kiwoom.com/api/dostk/crdordr` | [V] Scribd copy + kiwoom-client docs (https://pypi.org/project/kiwoom-client/0.4.0/) |
| Mock host | `https://mockapi.kiwoom.com` (same paths) | [R]; a blog states the official doc says mock supports KRX only ([V], see section 9) |
| TR selector | HTTP header `api-id: kt10000` (the path is shared by all four TRs; only the header differs) | [V] hyundonghwang blog, pabburi.co.kr PHP post |
| Content-Type | `application/json;charset=UTF-8` | [V] Scribd copy (kt10003 page) |
| Auth header | `authorization: Bearer <access_token>` | [R] |
| Paging headers | request `cont-yn`, `next-key`; response `cont-yn`, `next-key`, `api-id` | [V] for ka10076 usage (https://github.com/ljyljy1212A/kiwoom-autotrade , kiwoom-client README); not meaningful for order TRs [R] |
| Body encoding | JSON object, every business field is a JSON **string** (quantities and prices too) | [V] examples in all sources use strings; algolab says numbers come back as strings (https://algolab.co.kr/blog/kiwoom-rest-api-algotrading-guide-2026) |
| Account number | NOT in the order body. The account is the one bound to the app key / token | [V] real-time type 00 doc text says events are for "ACCESS TOKEN을 발급한 계좌" (Scribd copy); body field lists contain no account field. [R] one app key = one account |
| Rate limit | Order TRs 5 calls/sec ([V] GitHub doc quoted in search; official guide pages show "TR 호출 한도: 초당 5회"). One README claims mock = 1/sec, real = 5/sec ([V] https://github.com/ecipeterch-collab/ai_stock, conflicts with the official 5/sec figure). A PR cites a Kiwoom notice dated 2026-11-09 that **account TR** flow control changed from 5/sec to 1/sec ([V] https://github.com/teenfo/hosub-mcp/pull/315) — this hits the confirmation TRs in section 11 (`/api/dostk/acnt`), not necessarily `/api/dostk/ordr`. Confirm on Kiwoom's notice board. |

TR ids ([V], consistent across Scribd copy, hyundonghwang, algolab, kiwoom-client):

| api-id | Name | Path |
|---|---|---|
| kt10000 | 주식 매수주문 | /api/dostk/ordr |
| kt10001 | 주식 매도주문 | /api/dostk/ordr |
| kt10002 | 주식 정정주문 | /api/dostk/ordr |
| kt10003 | 주식 취소주문 | /api/dostk/ordr |
| kt10006 | 신용 매수주문 | /api/dostk/crdordr |
| kt10007 | 신용 매도주문 | /api/dostk/crdordr |
| kt10008 | 신용 정정주문 | /api/dostk/crdordr |
| kt10009 | 신용 취소주문 | /api/dostk/crdordr |

Warning ([V]): the README of https://github.com/ryanshim10/kiwoom-api-docs has kt10002/kt10003 swapped in one table. The mapping above (kt10002 = modify, kt10003 = cancel) is what every other source says.

---

## 2. kt10000 주식 매수주문 / kt10001 주식 매도주문

Buy and sell share one request/response shape ([V] go_kioom `OrderRequest` "used for both kt10000 and kt10001", https://pkg.go.dev/github.com/suapapa/go_kioom).

### 2.1 Request body

| Field | Korean name | Type | Req | Len | Allowed values / format | Evidence |
|---|---|---|---|---|---|---|
| `dmst_stex_tp` | 국내거래소구분 | String | Y | 3 | `KRX`, `NXT`, `SOR` | values [V] (hyundonghwang blog; go_kioom; https://github.com/younghwan91/kiwoom-client/pull/18). Req/Len [R] |
| `stk_cd` | 종목코드 | String | Y | 12 | 6-char code, e.g. `"005930"`. Plain code in order bodies; the `_NX` / `_AL` suffixes are a quote/query convention (section 8.3) | example [V]; Req/Len [R] |
| `ord_qty` | 주문수량 | String | Y | 12 | integer as string, e.g. `"1"`. No zero padding needed in requests | example [V]; Req/Len [R] |
| `ord_uv` | 주문단가 | String | N | 12 | integer KRW as string, e.g. `"75000"`. Empty string `""` for market-type orders | "empty for market price" [V] (go_kioom comment; search summary of official guide example). Some third-party examples send `"0"` instead ([V] hyundonghwang example `ord_uv: "0"` with `trde_tp: "3"`). Both appear to be accepted; `""` is the official-example form [R] |
| `trde_tp` | 매매구분 | String | Y | 2 | see code table in section 3 | [V] |
| `cond_uv` | 조건단가 | String | N | 12 | stop trigger price for 스톱지정가 (`28`); otherwise `""` | field existence + "optional" [V] (go_kioom); meaning = stop price [R]/[G] (no source this session spelled out its semantics) |

Price must be a multiple of the KRX tick size: "지정가 주문은 ord_uv가 KRX 호가단위의 배수가 아니면 거부되거나 의도와 다른 가격에 체결됩니다" — [V] https://github.com/younghwan91/kiwoom-client/pull/25. Validate/round client-side before sending.

### 2.2 Response body

| Field | Korean name | Type | Len | Notes | Evidence |
|---|---|---|---|---|---|
| `ord_no` | 주문번호 | String | 7 | Broker order number, zero-padded digits. Keep as string (leading zeros) | field [V] (pabburi, kiwoom-auto-trader, Scribd); len 7 [V] by analogy with `orig_ord_no ... String Y 7` on the Scribd kt10002 page |
| `dmst_stex_tp` | 국내거래소구분 | String | 6 | echo of venue, e.g. `KRX` | [V] present in example responses (Scribd, pabburi); len [R] |
| `return_code` | 결과코드 | Number (int) | — | `0` = accepted by the order gateway | [V] |
| `return_msg` | 결과메시지 | String | — | Human-readable Korean text | [V] |

`return_code == 0` means the order was **accepted for submission**, not filled, and not even necessarily accepted by the exchange. Fill/reject confirmation comes later (section 11).

### 2.3 Literal examples

Request — market buy, 1 share ([V] shape; values as in the hyundonghwang / go_kioom CLI examples, with the official-example `""` price):

```http
POST /api/dostk/ordr HTTP/1.1
Host: api.kiwoom.com
Content-Type: application/json;charset=UTF-8
authorization: Bearer <token>
api-id: kt10000
cont-yn: N
next-key:
```
```json
{
  "dmst_stex_tp": "KRX",
  "stk_cd": "005930",
  "ord_qty": "1",
  "ord_uv": "",
  "trde_tp": "3",
  "cond_uv": ""
}
```

Request — limit buy ([V] shape; third-party examples use `"75000"`):

```json
{
  "dmst_stex_tp": "KRX",
  "stk_cd": "005930",
  "ord_qty": "10",
  "ord_uv": "75000",
  "trde_tp": "0",
  "cond_uv": ""
}
```

Response — as shown in a real-call transcript on pabburi.co.kr and in the Scribd copy ([V] for the field set and the message text; the `ord_no` value below is illustrative):

```json
{
  "ord_no": "0000139",
  "dmst_stex_tp": "KRX",
  "return_code": 0,
  "return_msg": "KRX 매수주문이 완료되었습니다."
}
```

Response — the official guide's static sample, from memory ([R], not confirmed this session; note the 5-digit sample order number, which contradicts the 7-length spec and is just sample data):

```json
{
  "ord_no": "00024",
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Do not string-match `return_msg` for success. Use `return_code == 0` AND a non-empty `ord_no`.

Sell (`kt10001`) is identical except for the header `api-id: kt10001`; expected success text is "KRX 매도주문이 완료되었습니다." ([G] by symmetry).

---

## 3. `trde_tp` (매매구분) code table — all 18 codes

Source: the code comment in a Kiwoom API sample pasted on ppomppu ([V] https://m.ppomppu.co.kr/new/bbs_view.php?id=money&no=540571), which reproduces the official sample's comment line. The count matches "OrderType (trde_tp 18종: 0 보통, 3 시장가, 28 스톱지정가 …) — confirmed on kt10000, kt10001, kt10006, kt10007" in [V] https://github.com/younghwan91/kiwoom-client/pull/18. The Scribd copy of the kt10000 page lists the same names (보통(FOK), 시장가(FOK), 최유리(FOK), 스톱지정가, 중간가, 중간가(IOC), 중간가(FOK)) but the text is garbled so numbers could not be paired from it.

| Code | Korean | English | Price field (`ord_uv`) | Notes |
|---|---|---|---|---|
| `0` | 보통 | Limit | required | [V] |
| `3` | 시장가 | Market | `""` | [V] |
| `5` | 조건부지정가 | Limit-on-close-to-market (converts to market at the closing auction) | required | [V] code; KRX only [R] |
| `6` | 최유리지정가 | Best-opposite-quote limit | `""` | [V] code; another project maps best_limit to `"6"` with empty price ([V] https://github.com/Soochol/vallythevally/pull/1170) |
| `7` | 최우선지정가 | Best-same-side-quote limit | `""` | [V] code |
| `10` | 보통(IOC) | Limit IOC | required | [V] code |
| `13` | 시장가(IOC) | Market IOC | `""` | [V] code |
| `16` | 최유리(IOC) | Best limit IOC | `""` | [V] code |
| `20` | 보통(FOK) | Limit FOK | required | [V] code |
| `23` | 시장가(FOK) | Market FOK | `""` | [V] code |
| `26` | 최유리(FOK) | Best limit FOK | `""` | [V] code |
| `28` | 스톱지정가 | Stop-limit | required, plus `cond_uv` = stop price | [V] code (ppomppu + kiwoom-client PR #18); `cond_uv` usage [R]/[G] |
| `29` | 중간가 | Mid-price | `""` [G] | [V] code |
| `30` | 중간가(IOC) | Mid-price IOC | `""` [G] | [V] code |
| `31` | 중간가(FOK) | Mid-price FOK | `""` [G] | [V] code |
| `61` | 장시작전시간외 | Pre-open off-hours (prior close price) | `""` [R] | [V] code |
| `62` | 시간외단일가 | After-hours single-price auction | required [R] | [V] code |
| `81` | 장마감후시간외 | Post-close off-hours (closing price) | `""` [R] | [V] code |

Format: codes are sent **without zero padding** for domestic stock orders (`"0"`, `"3"`, `"6"`), 1–2 characters.

Conflicts recorded (do not copy these into the domestic order path):
- The kiwoom-client README example reportedly shows `dmst_stex_tp="01"  # 01: KRX` and `trde_tp="00"` ([V] as reported by the search summary of https://github.com/younghwan91/kiwoom-rest-api/blob/main/README.md). Every other source, including that same project's PR #18, uses `KRX` / `0`. Treat the README values as wrong or stale.
- Two-digit zero-padded codes (`00` limit, `03` market, `05` conditional limit, `30` LOC, `33` MOC) belong to **other** TR families: US-stock orders `ust20000…` ([V] go_kioom `USOrderBuyRequest`; https://algolab.co.kr/blog/infinite-buy-loc-order-broker-api-kis-kiwoom-toss-2026) and domestic reservation orders ([V] https://github.com/donghae0414/stock-cli/issues/1). Code `30` therefore means 중간가(IOC) on kt10000 but LOC on US orders.
- One Go package listing shows "00 limit, 03 market, 26 VWAP limit" — unclear which TR; ignore for kt1000x.

Recommended subset for the agent (lowest ambiguity): `0` limit and `3` market on KRX during regular hours; optionally `6`. Everything else needs a mock or small live test first.

---

## 4. kt10002 주식 정정주문 (modify)

### 4.1 Request body

| Field | Korean name | Type | Req | Len | Allowed values / format | Evidence |
|---|---|---|---|---|---|---|
| `dmst_stex_tp` | 국내거래소구분 | String | Y | 3 | `KRX`, `NXT`, `SOR` | [V] kiwoom-client PR #18 says kt10000–kt10003 take KRX/NXT/SOR |
| `orig_ord_no` | 원주문번호 | String | Y | 7 | the `ord_no` returned by the original order, verbatim | [V] Scribd snippet: "orig_ord_no 원주문번호 String Y 7" |
| `stk_cd` | 종목코드 | String | Y | 12 | same code as the original order | [R] |
| `mdfy_qty` | 정정수량 | String | Y | 12 | quantity to modify, e.g. `"1"` | field [V] (go_kioom); Req/Len [R] |
| `mdfy_uv` | 정정단가 | String | Y | 12 | new limit price, e.g. `"2590"` | field + example [V] (go_kioom); Req/Len [R] |
| `mdfy_cond_uv` | 정정조건단가 | String | N | 12 | new stop price for stop-limit; else `""` | field + `""` example [V] (go_kioom); semantics [R]/[G] |

There is no `trde_tp` in the modify request ([V] field list in go_kioom has only the fields above; [R] official table). The order type cannot be changed through kt10002; to change type, cancel and re-enter.

### 4.2 Response body

| Field | Korean name | Type | Len | Notes | Evidence |
|---|---|---|---|---|---|
| `ord_no` | 주문번호 | String | 7 | **new** order number of the modify order | [V] Scribd summary: response contains "신규 주문번호, 원주문번호, 정정 수량, 거래소 구분(KRX)"; JSON key name [R] |
| `base_orig_ord_no` | 모주문번호 | String | 7 | the original order number | key name [V] on the kt10003 page (Scribd); assumed identical on kt10002 [R] |
| `mdfy_qty` | 정정수량 | String | 12 | zero-padded 12 digits in responses | [R], by analogy with `cncl_qty` format [V] |
| `dmst_stex_tp` | 국내거래소구분 | String | 6 | `KRX` | [V] |
| `return_code` | — | int | — | `0` | [V] |
| `return_msg` | — | String | — | "매수정정 주문입력이 완료되었습니다" | [V] Scribd |

### 4.3 Literal examples

Request ([V] field names and the `mdfy_*` values from go_kioom's example; other values illustrative):

```json
{
  "dmst_stex_tp": "KRX",
  "orig_ord_no": "0000139",
  "stk_cd": "005930",
  "mdfy_qty": "1",
  "mdfy_uv": "2590",
  "mdfy_cond_uv": ""
}
```

Response (message text [V]; key names for the first three fields [R]; number values illustrative):

```json
{
  "ord_no": "0000140",
  "base_orig_ord_no": "0000139",
  "mdfy_qty": "000000000001",
  "dmst_stex_tp": "KRX",
  "return_code": 0,
  "return_msg": "매수정정 주문입력이 완료되었습니다"
}
```

Consequence for our DB: a modify creates a **new order number** that supersedes the original. Subsequent fills, cancels and open-order rows reference the new number, with `orig_ord_no` pointing back. Model orders as a chain (`parent_ord_no`), not as in-place updates.

---

## 5. kt10003 주식 취소주문 (cancel)

### 5.1 Request body

| Field | Korean name | Type | Req | Len | Allowed values / format | Evidence |
|---|---|---|---|---|---|---|
| `dmst_stex_tp` | 국내거래소구분 | String | Y | 3 | `KRX`, `NXT`, `SOR` | [V] PR #18 |
| `orig_ord_no` | 원주문번호 | String | Y | 7 | order to cancel | [V] |
| `stk_cd` | 종목코드 | String | Y | 12 | | [R] |
| `cncl_qty` | 취소수량 | String | Y | 12 | `"0"` = cancel the entire remaining quantity; otherwise partial quantity | [V] go_kioom comment "'0' for all"; [V] https://github.com/whoisyourbias/Trade101/issues/103 "quantity=0: 잔량 전부" |

### 5.2 Response body

| Field | Korean name | Type | Len | Notes | Evidence |
|---|---|---|---|---|---|
| `ord_no` | 주문번호 | String | 7 | new order number of the cancel order | [R] |
| `base_orig_ord_no` | 모주문번호 | String | 7 | e.g. `"0000014"` | [V] Scribd example value |
| `cncl_qty` | 취소수량 | String | 12 | zero-padded, e.g. `"000000000001"` | [V] Scribd example value |
| `return_code` | — | int | — | `0` | [V] |
| `return_msg` | — | String | — | "매수취소 주문입력이 완료되었습니다" | [R] (by analogy with the verified modify message) |

### 5.3 Literal examples

Request:

```json
{
  "dmst_stex_tp": "KRX",
  "orig_ord_no": "0000014",
  "stk_cd": "005930",
  "cncl_qty": "0"
}
```

Response (`base_orig_ord_no`, `cncl_qty`, `return_code` values [V] from the Scribd snippet; `ord_no` and message [R]):

```json
{
  "ord_no": "0000015",
  "base_orig_ord_no": "0000014",
  "cncl_qty": "000000000001",
  "return_code": 0,
  "return_msg": "매수취소 주문입력이 완료되었습니다"
}
```

Parsing rule: response quantities are zero-padded strings — parse with `int(s)`; never compare as strings.

---

## 6. Credit orders kt10006–kt10009 (brief)

- Path `/api/dostk/crdordr`, ids as in section 1 ([V]). Wrapper names in kiwoom-client: `margin_buy_order`, `margin_sell_order`, `margin_modify_order`, `margin_cancel_order` ([V] PyPI page).
- `trde_tp` uses the same 18-code table ([V] PR #18 names kt10006, kt10007).
- kt10006 신용 매수: same six fields as kt10000 ([R]).
- kt10007 신용 매도: the six fields plus
  - `crd_deal_tp` 신용거래구분: `33` = 융자, `99` = 융자합 ([V] https://github.com/Soochol/vallythevally/issues/1887)
  - `crd_loan_dt` 대출일 `YYYYMMDD`: required when `crd_deal_tp` = 33 ([V] same issue). That project sends `99991231` for 융자합 and notes the REST spec says nothing more about 융자합 ([V], third-party practice, not spec).
- kt10008 / kt10009: same as kt10002 / kt10003 ([R]).
- Routing rule ([V] issue #1887): an open order is a credit order if its `io_tp_nm` contains "신용" (example value `"+매수신용"`); such orders must be modified/cancelled with kt10008/kt10009, not kt10002/kt10003.
- Recommendation: out of scope for v1. The agent should refuse credit and still be able to recognise `신용` in `io_tp_nm` during reconciliation so it never sends kt10003 at a credit order.

---

## 7. Rejections and errors

### 7.1 What is verified

| Fact | Evidence |
|---|---|
| Business errors are returned with **HTTP 200**; the JSON `return_code` is non-zero and coarse (e.g. `3`); the real code is inside `return_msg` in square brackets, e.g. `[8001:...]` | [V] algolab blog (https://algolab.co.kr/blog/kiwoom-rest-api-token-expiry-revoke-2026) |
| Same pattern: "키움은 원인 코드를 return_msg의 [8005:…]에 넣는다" | [V] https://github.com/younghwan91/kiwoom-client/pull/77 and /pull/24 |
| Account-business rejections come wrapped: `return_code = 20` and `return_msg` like `[2000](571489:…)` — outer `[2000]` is a generic "account business system rejected" wrapper, the reason is the 6-character code in parentheses. Observed on kt00010; the inner code was not in that project's table | [V] https://github.com/Soochol/vallythevally/pull/679 |
| `8030` / `8031` = real/mock mismatch of app key / token | [V] same sources |
| NXT after-market + market order (`trde_tp=3`) is rejected with code `407022`; only limit orders work in that session | [V] reported by the search summary as a production log from a third-party usage record (most likely https://github.com/SungmanHan/kiwoom-rest-api-java docs/PITFALLS.md; exact page not opened) |
| Limit price off the tick grid: rejected, or executed at an unintended price | [V] kiwoom-client PR #25 |
| Official repo README troubleshooting: on `return_code`/`return_msg` errors check request parameters, account permissions, real/mock environment, market hours | [V] https://github.com/Kiwoom-Securities/Kiwoom-REST-API |
| One integration also tolerates `return_code` as the string `"0000"` and a `returnCode` key, and parses bracketed codes out of `return_msg` | [V] https://github.com/ahnchul0-hue/GBV/pull/1 — defensive coding by a third party, not evidence that Kiwoom really sends those shapes |

### 7.2 What is NOT verified (no literal sample found this session)

No source found this session shows the literal body of a kt10000 rejection for insufficient buying power, market closed, price outside the daily limit, or a tick-size violation. The following are [R]/[G] expectations to be confirmed by deliberately triggering each case in mock:

Expected shape ([G], extrapolated from the verified kt00010 pattern):

```json
{
  "return_code": 20,
  "return_msg": "[2000](RC4025:모의투자 주문가능 금액을 확인하세요)"
}
```

Reason texts I remember from the OpenAPI+ (OCX) era, which the REST gateway most likely passes through inside the parentheses ([R], low confidence on exact codes and wording):

| Situation | Mock server text (recall) | Live server text (recall) |
|---|---|---|
| Insufficient buying power | `RC4025` 모의투자 주문가능 금액을 확인하세요 | 매수증거금이 부족합니다 (code like `855056`) |
| Insufficient sellable quantity | `RC4033` 모의투자 매도가능수량이 부족합니다 | 매도가능수량이 부족합니다 |
| Market closed | `RC4058` 모의투자 장종료 상태입니다 | 장종료되었습니다 (code like `505217`); non-trading day "장이 열리지 않는 날입니다" (I associate this with `571489`, the same inner code seen in the verified kt00010 log, low confidence) |
| Price outside daily limit | `RC4003` 모의투자 상/하한가 오류입니다 | 상한가/하한가 초과 계열 문구 |
| Tick-size violation | 호가단위 오류 계열 | 주문가격 호가단위 오류 계열 |
| Nothing left to modify/cancel | 정정/취소할 수량이 없습니다 | 정정/취소 가능수량이 없습니다 |
| Trading-restricted symbol | `RC4007` 모의투자 매매제한 종목입니다 | 매매제한/거래정지 종목 |

Gateway-level 4-digit codes that appear in the `[NNNN:...]` form ([R] from the official error-code page; `8001`, `8005`, `8030`, `8031` are [V]):

| Code | Meaning |
|---|---|
| 1501 / 1504 / 1505 | api-id missing / not valid for this URI / does not exist |
| 1511 | required input value missing |
| 1512–1514 | header missing / authorization header missing / malformed |
| 1517 | input value format invalid |
| 1687 | recursive call detected, API call blocked |
| 1700 | allowed request count exceeded (rate limit) |
| 1901 / 1902 | market code not found / symbol not found |
| 1999 | unexpected error |
| 8001 / 8002 | app key + secret verification failed |
| 8003 / 8005 | token lookup failed / token invalid |
| 8010 | token issued from a different IP than the caller |
| 8030 / 8031 | real/mock mismatch for app key / token |
| 8040 / 8050 | device auth / designated-device auth failed |
| 8103 | token or device auth failed |

HTTP status for these: mostly 200 with non-zero `return_code` ([V] for the general pattern). Whether rate limiting (1700) arrives as HTTP 429 and auth failures as 401/403 is unconfirmed ([G]) — handle both a non-2xx status and a 200 with `return_code != 0`.

### 7.3 Parsing rule for the client

```
ok        = http_status == 200 and int(body["return_code"]) == 0 and body.get("ord_no")
outer     = regex r"^\[(\w+)(?::[^\]]*)?\]"       on return_msg   -> e.g. 2000, 8005, 1700
inner     = regex r"\((\w{4,8}):([^)]*)\)"         on return_msg   -> e.g. 571489 / RC4058 + text
category  = AUTH (80xx) | RATE_LIMIT (1700) | BAD_REQUEST (15xx/19xx) | BUSINESS_REJECT (2000 + inner) | UNKNOWN
```

Store raw `return_code` and raw `return_msg` in SQLite for every order attempt; classify at read time so the table can be corrected after mock observations.

---

## 8. Venue routing: KRX / NXT / SOR

### 8.1 Verified

- `dmst_stex_tp` values `KRX`, `NXT`, `SOR` on kt10000–kt10003 ([V]).
- Query-side description string seen in the official text: `%:(전체), KRX:한국거래소, NXT:넥스트트레이드, SOR:최선주문집행` ([V] search summary of the Scribd copy; this `%` form belongs to query TRs such as kt00007/kt00009, not to order TRs).
- NXT does not take market orders in the after-market session (rejection `407022`); limit only ([V], section 7.1).
- Kiwoom's own market help page says NXT order types such as 시장가 IOC/FOK, 중간가, 스톱지정가 are restricted to the main market session ([V] search summary of https://www.kiwoom.com/h/help/trade/VHelpStockMarketView — wording was vague; confirm).
- Query responses label the venue as `KRX`, `NXT`, or `통합` ([V] https://github.com/Erin-Wave/KiwoomRestApi.Net/issues/3); do not assume an enum of only two values when deserialising.

### 8.2 Recall / guess (confirm before relying on it)

- NXT sessions: pre-market 08:00–08:50, main market 09:00:30–15:20, after-market 15:30–20:00 KST ([R]). KRX regular 09:00–15:30 ([R]).
- `SOR` lets Kiwoom route to KRX or NXT for best execution; it is meaningful only while both venues are open, and only for symbols tradable on NXT ([R]/[G]).
- Order types that exist only on KRX: 조건부지정가 `5`, 시간외 `61` / `62` / `81` ([R]). Sending those with `NXT` or `SOR` should be rejected ([G]).
- A modify/cancel must be sent with the same `dmst_stex_tp` the original order ended up with ([G]); for SOR-routed orders the fill venue is reported in the confirmation data (`stex_tp`, `sor_yn`, real-time fields 2134–2136) ([R]).
- Not all listed symbols trade on NXT; the tradable list changes periodically ([R]).

### 8.3 Symbol-code suffix convention (affects reconciliation)

- Per venue codes: `005930` (KRX), `005930_NX` (NXT), `005930_AL` (integrated/SOR) ([V] kiwoom-client PR text).
- ka10075 called with integrated venue returns `stk_cd` as `"005930_AL"`; matching by the bare 6-digit code then silently drops rows ([V] third-party production note; the note says this happens with `stex_tp=3`, while my recall of the spec is `stex_tp` 0 = 통합, 1 = KRX, 2 = NXT — conflict recorded, see section 11.2).
- Always normalise: `code = stk_cd.split("_")[0]` and also strip a leading `A` if present ([R]: some account TRs return `A005930`).

### 8.4 Recommendation

v1 sends `dmst_stex_tp = "KRX"` only, regular session 09:00–15:20 for new entries, order types `0` / `3`. This is also the only configuration that works in mock (section 9). Keep the venue as a config enum so `SOR` can be enabled later after a live test.

---

## 9. Mock-trading (모의투자) restrictions

| Claim | Evidence |
|---|---|
| Mock supports **KRX only** (official guide wording next to the mock domain) | [V] via a blog that attributes it to the official doc (search summary; hyundonghwang blog / official guide index). Matches my recall of the guide header: "모의투자 도메인: https://mockapi.kiwoom.com (KRX만 지원가능)" [R] |
| Therefore `dmst_stex_tp` = `NXT` / `SOR` should fail or be unsupported in mock | [G] — literal rejection not seen; test it |
| Mock app key/token cannot be used against the live host and vice versa (`8030` / `8031`) | [V] |
| Mock rate limit may be stricter (1/sec claimed by one README vs 5/sec official) | [V] conflicting, section 1 |
| Mock fills are simulated from live quotes; market-closed messages carry the `모의투자` prefix; credit orders, 중간가, 스톱지정가, after-hours types are likely unsupported | [R]/[G] — no source found this session |
| The official per-TR mock-support list | NOT FOUND (planned query not run) |

Practical consequence: a mock pass proves the request format for `KRX` + `0`/`3` only. NXT/SOR, off-hours and stop/mid types cannot be validated in mock and must stay disabled until a deliberate small live test.

---

## 10. Idempotency and duplicate-order protection

- The API has **no idempotency key, client order id, or duplicate-order guard** in the request schema: the body has only the six fields in section 2.1 and the headers in section 1 ([V] field lists; absence itself is [R]/[G] — no source states "there is no idempotency key" in those words, but several state the consequence below).
- "주문 TR(kt10000/kt10001/kt10003)은 절대 재시도하지 마세요. 비멱등이라 이중 매수가 납니다." On timeout check ka10075 first ([V] https://github.com/SungmanHan/kiwoom-rest-api-java).
- Another project's design rule: order APIs kt10000–kt10003 are never re-sent on network error, timeout or 5xx; no response does not mean no order ([V] https://github.com/ljy2855/agent-trader).
- A further project reduces pre-order query traffic but keeps the same no-blind-retry stance ([V] https://github.com/Soochol/vallythevally/pull/696).

Design required on our side (this is the core safety rule for the retry layer):

1. The retry layer must exclude `api-id` in {kt10000, kt10001, kt10002, kt10003, kt10006–kt10009} from automatic retry for any ambiguous failure (timeout, connection reset, 5xx, unparsable body). Retry is allowed only when the request provably never left (DNS/connect failure before bytes sent) or when the response is a definite rejection that is safe to resend after a fix (e.g. token expired `8005` → refresh token → resend once; rate limit `1700` → resend after delay). [G] on 1700 being safe: the request was rejected before reaching the order system, which is the normal meaning of a gateway rate-limit code; confirm in mock.
2. Write an `order_intent` row (our own UUID, symbol, side, qty, price, type, decision id) to SQLite **before** the HTTP call, state `SENDING`.
3. On a definite response: store `ord_no` → state `ACCEPTED`, or store `return_code`/`return_msg` → state `REJECTED`.
4. On an ambiguous outcome: state `UNKNOWN`; block further orders for that symbol; reconcile via the real-time `00` stream plus ka10075 / ka10076 (match on symbol, side, quantity, price, time window, since there is no client id to match on); only then either adopt the discovered `ord_no` or mark `NOT_SENT` and allow a new attempt.
5. Local duplicate guard: unique constraint on (trading_date, decision_id, symbol, side) so a resumed LangGraph checkpoint cannot emit the same intent twice.

---

## 11. Confirming order outcomes

Order of preference: WebSocket real-time type `00` (push, fastest) → ka10075 (open orders) and ka10076 (fills) polling as the fallback and reconciliation source → kt00007 / kt00009 for history and end-of-day audit. All four query TRs are `POST /api/dostk/acnt` ([V] for ka10075, ka10076; [R] for kt00007, kt00009).

### 11.1 Real-time type `00` 주문체결 (WebSocket)

- Delivered for the account that issued the access token whenever an order is accepted, filled, modified or cancelled, **regardless of the `item` registered** ([V] Scribd copy).
- Registration message ([R]): `{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":[""],"type":["00"]}]}` on `wss://api.kiwoom.com:10000/api/dostk/websocket` (mock: `wss://mockapi.kiwoom.com:10000/api/dostk/websocket`), after a `LOGIN` message carrying the token. Type `04` (잔고) is the companion balance event.
- Payload: `values` is an object keyed by numeric FID strings; all values are strings ([V] sample fragment `'913':'접수'`).

| FID | Meaning | Evidence |
|---|---|---|
| 9201 | 계좌번호 | [V] |
| 9203 | 주문번호 | [V] |
| 9205 | 관리자사번 | [V] |
| 9001 | 종목코드 (may carry an `A` prefix and/or venue suffix) | [V] name; prefix note [R] |
| 912 | 주문업무분류 | [R] |
| 913 | 주문상태 — `접수`, `체결`, `확인` (modify/cancel confirmed), `거부` | `접수` [V]; other values [R] |
| 302 | 종목명 | [V] |
| 900 | 주문수량 | [V] |
| 901 | 주문가격 | [V] |
| 902 | 미체결수량 | [V] |
| 903 | 체결누계금액 | [V] |
| 904 | 원주문번호 | [V] |
| 905 | 주문구분 — e.g. `+매수`, `-매도`, `매수정정`, `매도정정`, `매수취소`, `매도취소` | name [V]; values [R] |
| 906 | 매매구분 — text such as `보통`, `시장가` | name [V]; values [R] |
| 907 | 매도수구분 — `1` 매도, `2` 매수 | name [V]; values [R] |
| 908 | 주문/체결시간 `HHMMSS` | [R] |
| 909 | 체결번호 | [R] |
| 910 | 체결가 | [R] |
| 911 | 체결량 (cumulative for the order) | [R] |
| 10 / 27 / 28 | 현재가 / 최우선매도호가 / 최우선매수호가 | [R] |
| 914 / 915 | 단위체결가 / 단위체결량 (this fill only) | [R] |
| 938 / 939 | 당일매매수수료 / 당일매매세금 | [R] |
| 919 | 거부사유 | [R] |
| 920 / 921 | 화면번호 / 터미널번호 | [R] |
| 922 / 923 | 신용구분 / 대출일 | [R] |
| 2134 / 2135 / 2136 | 거래소구분 (0 통합, 1 KRX, 2 NXT) / 거래소구분명 / SOR여부 (Y/N) | [R] |

The 900–907 names were confirmed against the legacy OpenAPI+ FID list, which the REST type 00 reuses ([V] search summary; https://download.kiwoom.com/web/openapi/kiwoom_openapi_plus_devguide_ver_1.5.pdf). FIDs 908–911, 914, 915, 919, 2134–2136 were explicitly NOT confirmed this session.

Fill accounting rule ([R]): use 915 (unit fill qty) × 914 (unit fill price) per event for the fills table, and 902 (remaining) as the authoritative open quantity; an order is done when 902 == 0 or a cancel `확인` arrives. Deduplicate on (order number 9203, fill number 909).

The WebSocket can drop silently, so type 00 alone is not sufficient; always back it with the polling below.

### 11.2 ka10075 미체결요청 (open orders)

Request ([V] field names from go_kioom `OpenOrdersRequest`; allowed values [R]):

| Field | Meaning | Values |
|---|---|---|
| `all_stk_tp` | 전체종목구분 | `0` 전체, `1` 종목 |
| `trde_tp` | 매매구분 | `0` 전체, `1` 매도, `2` 매수 |
| `stk_cd` | 종목코드 | optional; required when `all_stk_tp` = 1 |
| `stex_tp` | 거래소구분 | `0` 통합, `1` KRX, `2` NXT ([R]). A project's smoke-test plan uses `stex_tp="0"` ([V] https://github.com/younghwan91/krx-quant-core/issues/54). A third-party production note mentions `stex_tp=3` returning `_AL` codes ([V] as summarised) — conflict; test which values the server accepts |

Conflict recorded: one search summary of the Scribd copy listed `acnt_no`, `fr_ord_no`, `ord_dt`, `qry_tp` as the ka10075 request body. Those look like fields of a different account TR (kt00007/kt00009 family) picked up from an adjacent page; go_kioom's generated struct and my recall agree on the four fields above.

Response: list key `oso` ([V] algolab, go_kioom). Item fields — [V] for `oso_qty`, `ord_stt`, `stex_tp`, `io_tp_nm`, `stk_cd`, `trde_tp`; the rest [R]:

`acnt_no`, `ord_no`, `mang_empno`, `stk_cd`, `tsk_tp`, `ord_stt` (주문상태), `stk_nm`, `ord_qty`, `ord_pric`, `oso_qty` (미체결수량), `cntr_tot_amt`, `orig_ord_no`, `io_tp_nm` (주문구분, e.g. `+매수`, `-매도`, `+매수신용`), `trde_tp` (text such as 보통), `tm`, `cntr_no`, `cntr_pric`, `cntr_qty`, `cur_prc`, `sel_bid`, `buy_bid`, `unit_cntr_pric`, `unit_cntr_qty`, `tdy_trde_cmsn`, `tdy_trde_tax`, `ind_invsr`, `stex_tp`, `stex_tp_txt`, `sor_yn`, `stop_pric`.

Notes:
- Buy/sell indicator fields (`io_tp_nm`, `sell_tp_nm`, `sell_tp`) were reported as "not yet confirmed by a live call" by one implementer ([V] krx-quant-core #54). Parse side from `io_tp_nm` by substring (`매수` / `매도`), tolerate a leading `+` / `-`.
- Numeric strings may carry a sign prefix and zero padding; use a tolerant integer parser ([V] SungmanHan repo has a dedicated sign-aware parser).
- Empty result: expect `oso` to be an empty list or absent ([G]) — handle both.

### 11.3 ka10076 체결요청 (fills)

Request — [V] `sell_tp` `0` 전체 / `1` 매도 / `2` 매수 (Scribd); other fields [R]:

| Field | Meaning | Values |
|---|---|---|
| `stk_cd` | 종목코드 | optional |
| `qry_tp` | 조회구분 | [R] `0` 전체, `1` 종목. The Scribd summary says `0` 전체, `1` 체결 ([V] as summarised) — conflict; possibly cross-read from kt00009. Check the official page |
| `sell_tp` | 매도수구분 | `0` 전체, `1` 매도, `2` 매수 [V] |
| `ord_no` | 주문번호 | optional; acts as a cursor: returns fills older than the given order number [R] |
| `stex_tp` | 거래소구분 | `0` 통합, `1` KRX, `2` NXT [R] |

Response: list key `cntr` ([R]). Item fields ([R]; a third-party MCP describes the content as order number, side, status, order/fill quantity and price, fee + tax [V] https://github.com/ChunSam/kiwoom-mcp-server):

`ord_no`, `stk_nm`, `io_tp_nm`, `ord_pric`, `ord_qty`, `cntr_pric`, `cntr_qty`, `oso_qty`, `tdy_trde_cmsn`, `tdy_trde_tax`, `ord_stt`, `trde_tp`, `orig_ord_no`, `ord_tm`, `stk_cd`, `stex_tp`, `stex_tp_txt`, `sor_yn`, `stop_pric`.

Paging via `cont-yn` / `next-key` headers ([V]). Covers the **current day** only ([R]) — for other dates use kt00007.

### 11.4 kt00007 계좌별주문체결내역상세요청 (order/fill detail, any date)

- Purpose and usage: used when the date is not today; `qry_tp` `3` = 미체결, `4` = 체결 ([V] https://github.com/younghwan91/kiwoom-client/pull/127).
- Request fields ([R]): `ord_dt` (YYYYMMDD, optional), `qry_tp` (`1` 주문순, `2` 역순, `3` 미체결, `4` 체결내역만), `stk_bond_tp` (`0` 전체, `1` 주식, `2` 채권), `sell_tp` (`0` 전체, `1` 매도, `2` 매수), `stk_cd` (optional), `fr_ord_no` (optional start order number), `dmst_stex_tp` (`%` 전체, `KRX`, `NXT`, `SOR` — this value set is [V]).
- Response list key `acnt_ord_cntr_prps_dtl` ([R]); item fields ([R]): `ord_no`, `stk_cd`, `trde_tp`, `crd_tp`, `ord_qty`, `ord_uv`, `cnfm_qty`, `acpt_tp`, `rsrv_tp`, `ord_tm`, `ori_ord`, `stk_nm`, `io_tp_nm`, `loan_dt`, `cntr_qty`, `cntr_uv`, `ord_remnq`, `comm_ord_tp`, `mdfy_cncl`, `cnfm_tm`, `dmst_stex_tp`, `cond_uv`.

### 11.5 kt00009 계좌별주문체결현황요청 (order/fill status)

- Existence and name [V] (Scribd, go_kioom `AccountOrderExecutionStatusRequest`).
- Request fields ([R]): `ord_dt` (optional), `stk_bond_tp` (`0`/`1`/`2`), `mrkt_tp` (`0` 전체, `1` 코스피, `2` 코스닥, `3` OTCBB, `4` ECN), `sell_tp` (`0`/`1`/`2`), `qry_tp` (`0` 전체, `1` 체결), `stk_cd` (optional), `fr_ord_no` (optional), `dmst_stex_tp` (`%`, `KRX`, `NXT`, `SOR`).
- Response ([R]): totals `sell_grntl_engg_amt`, `buy_engg_amt`, `engg_amt`; list `acnt_ord_cntr_prst_array` with `stk_bond_tp`, `ord_no`, `stk_cd`, `trde_tp`, `io_tp_nm`, `ord_qty`, `ord_uv`, `cnfm_qty`, `rsrv_oppo`, `cntr_no`, `acpt_tp`, `orig_ord_no`, `stk_nm`, `setl_tp`, `crd_deal_tp`, `cntr_qty`, `cntr_uv`, `comm_ord_tp`, `mdfy_cncl_tp`, `cntr_tm`, `dmst_stex_tp`, `cond_uv`.

### 11.6 Suggested confirmation loop

1. After `return_code == 0`: state `ACCEPTED`, remember `ord_no`.
2. Type `00` events drive state: `접수` → `WORKING`; `체결` → append fill, update remaining; remaining 0 → `FILLED`; cancel `확인` → `CANCELLED`; `거부` → `REJECTED` (reason from 919).
3. Every intraday cycle, and on any WebSocket reconnect, poll ka10075 once (all symbols) and ka10076 once, and reconcile against SQLite. With the possible 1 call/sec account-TR limit (section 1) these two calls must go through the account-path limiter serially.
4. At close: kt00007 (`qry_tp` 4) or kt00009 for the day → audit that every local fill exists and every broker fill is local. Then reconcile holdings via the balance TR (other research topic).
5. Any broker order not known locally (manual HTS/MTS order by the human, or an `UNKNOWN` intent that did reach the broker) → adopt or alert; never ignore.

---

## 12. Order number format and reset

| Item | Finding | Evidence |
|---|---|---|
| Format | 7-character, zero-padded numeric string: `"0000014"`, spec length 7 | [V] Scribd: `orig_ord_no String Y 7`, example `base_orig_ord_no` = `"0000014"` |
| Type handling | Keep as string; never cast to int for storage or for sending back as `orig_ord_no` | [G] (leading zeros are part of the value in the examples) |
| New number on modify/cancel | Yes — the response carries a new `ord_no` plus `base_orig_ord_no` | [V] for modify (Scribd summary); [R] for cancel |
| Daily reset | Not confirmed this session. My understanding: order numbers are per-trading-day sequences (they restart each business day), so the same `ord_no` recurs on different days | [R]/[G] — supporting hints: sample values are tiny (`0000014`), a 7-digit space could not be globally unique, and kt00007 takes `ord_dt` alongside order numbers |
| Per-account or broker-wide sequence | Unknown. In live trading numbers are not expected to start at 1 for each account | [G] |
| Uniqueness key for SQLite | `(account, order_date_kst, ord_no)`; never `ord_no` alone | derived |
| Mock vs live | Mock and live numbers are unrelated sequences; add `env` to the key | [G] |

---

## 13. Implementation checklist derived from the above

- Build order bodies with string values only; `ord_uv = ""` for types that take no price.
- Whitelist in v1: venue `KRX`; `trde_tp` in {`0`, `3`} (optionally `6`); cash only.
- Client-side pre-validation before any send: tick-size multiple, price inside the day's upper/lower limit, quantity > 0, session open, buying power / sellable quantity from the latest reconciled state. This matters because rejection texts are not yet catalogued (section 7.2) and because an off-tick price may be executed at an unintended price rather than rejected.
- Never auto-retry order TRs on ambiguous failures (section 10). Persist intent before sending.
- Parse `return_code` as int tolerant of string form; parse bracket and parenthesis codes out of `return_msg`; store both raw.
- Model modify/cancel as new orders linked by `base_orig_ord_no` / `orig_ord_no`.
- Parse response quantities as zero-padded integer strings.
- Normalise symbol codes (`_NX`, `_AL`, leading `A`).
- Detect credit orders by "신용" in `io_tp_nm` and refuse to touch them with kt10002/kt10003.
- Serialise account-path queries (ka10075, ka10076, kt00007, kt00009) through a 1 call/sec limiter until the 2026-11-09 notice is confirmed or refuted.

---

## 14. Explicit unknowns (must be settled by the official guide or a mock run)

1. Exact Required/Length columns of the kt10000–kt10003 request and response tables (all [R] here).
2. Literal official sample request/response JSON for kt10000 and kt10001 (the `"00024"` / "정상적으로 처리되었습니다" sample is recall).
3. Literal rejection bodies (HTTP status, `return_code`, `return_msg`) for: insufficient buying power, insufficient sellable quantity, market closed / holiday, price outside daily limit, tick-size violation, unknown `orig_ord_no`, already-filled cancel.
4. Whether an off-tick limit price is rejected or silently repriced.
5. Whether a rate-limited or auth-failed order request returns HTTP 200 or 429/401, and whether a `1700` rejection guarantees the order was not placed.
6. Whether `ord_uv` must be `""` or may be `"0"` for market-type orders (both seen).
7. `cond_uv` / `mdfy_cond_uv` exact semantics for `trde_tp` 28, and whether mid-price types need `ord_uv`.
8. Which `trde_tp` codes and which venues are accepted in mock; literal mock response for `NXT` / `SOR`.
9. Which `trde_tp` codes NXT accepts per session, and SOR's time window and behaviour outside it.
10. Whether modify/cancel requires the same `dmst_stex_tp` as the original, especially for SOR-routed orders.
11. `stex_tp` allowed values on ka10075/ka10076 (0/1/2 by recall vs a report mentioning 3) and when `stk_cd` comes back with `_AL` / `_NX`.
12. ka10076 `qry_tp` meaning (0 전체 / 1 종목 by recall vs 0 전체 / 1 체결 per a Scribd summary).
13. Real-time type 00 FIDs 908–911, 914, 915, 919, 2134–2136 and the full value set of 913 and 905 in the REST WebSocket.
14. Whether order numbers reset daily and whether the sequence is per account.
15. Current rate limits for `/api/dostk/ordr` and `/api/dostk/acnt` in mock and live after the reported 2026-11-09 change.
16. Whether https://github.com/Kiwoom-Securities/Kiwoom-REST-API is genuinely an official Kiwoom repository (if so it is the best primary source for sample code).

---

## 15. Sources seen this session (via WebSearch summaries)

- Scribd copy of the official guide: https://www.scribd.com/document/985843361/
- Official guide entry points (not reachable from this sandbox): https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=13 , https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=15 , https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=05 , https://openapi.kiwoom.com/m/guide/index
- https://hyundonghwang.github.io/2026/03/11/키움증권-rest-api-투자정보-가이드/
- https://m.ppomppu.co.kr/new/bbs_view.php?id=money&no=540571 (sample code with the full `trde_tp` comment)
- https://www.pabburi.co.kr/content/php/키움증권-rest-api-주식주문하기/ (real response transcript)
- https://algolab.co.kr/blog/kiwoom-rest-api-algotrading-guide-2026 , https://algolab.co.kr/blog/kiwoom-rest-api-token-expiry-revoke-2026 , https://algolab.co.kr/blog/infinite-buy-loc-order-broker-api-kis-kiwoom-toss-2026
- https://github.com/SungmanHan/kiwoom-rest-api-java (production pitfalls; no-retry rule)
- https://github.com/younghwan91/kiwoom-client/pull/18 , /pull/24 , /pull/25 , /pull/50 , /pull/77 , /pull/127 ; https://pypi.org/project/kiwoom-client/0.4.0/
- https://github.com/younghwan91/krx-quant-core/issues/54
- https://pkg.go.dev/github.com/suapapa/go_kioom
- https://github.com/Soochol/vallythevally/pull/679 , /pull/696 , /pull/1170 , /issues/1887 , /issues/2210
- https://github.com/ljy2855/agent-trader
- https://github.com/whoisyourbias/Trade101/issues/101 , /issues/103
- https://github.com/Erin-Wave/KiwoomRestApi.Net/issues/3
- https://github.com/teenfo/hosub-mcp/pull/315
- https://github.com/ahnchul0-hue/GBV/pull/1
- https://github.com/ecipeterch-collab/ai_stock
- https://github.com/ChunSam/kiwoom-mcp-server
- https://github.com/Kiwoom-Securities/Kiwoom-REST-API , https://github.com/KKimj/Kiwoom-REST-API
- https://www.kiwoom.com/h/help/trade/VHelpStockMarketView
- https://download.kiwoom.com/web/openapi/kiwoom_openapi_plus_devguide_ver_1.5.pdf (legacy FID names)

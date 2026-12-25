# k2_quotes_charts — Kiwoom REST API: market-data TRs (quotes, charts, master, rankings, sectors, investor flow, short selling)

Research date: 2026-12-22 (KST). Author: web-research subagent (topic k2).

## 0. Read this first: how much of this file is evidence

**Almost everything below is RECALL.** The shared WebSearch budget was already exhausted when this
agent started: exactly **1** search succeeded (ka10081 daily chart) and **4** were refused
(ka10080/ka10079 chart details, ka10001 fields, ka10004 fields, ka10099 fields). No Kiwoom host,
no documentation site and no repository was fetched. No client package was installed.

| Tag | Meaning |
|---|---|
| **[V-3P]** | VERIFIED this session by this agent: stated in a WebSearch answer summary (not the page itself), third-party source. URL given. |
| **[V-SIB]** | Verified this session by a sibling research agent and recorded in its notes file (file named). Same caveat: search summaries only. |
| **[R-H]** | RECALL, high confidence: I remember the official spec table / example for this item specifically. Still not re-confirmed. |
| **[R-M]** | RECALL, medium confidence: name pattern or value set remembered, individual spellings may be off. |
| **[R-L]** | RECALL, low confidence: remembered loosely, or reconstructed from the older OpenAPI+ (OCX) TR of the same number. |
| **[G]** | GUESS / inference. Must be probed. |

Rules for the implementer that follow from this evidence level:

1. Treat every field table here as a **hypothesis to be confirmed by a recorded fixture**. The first
   mock-trading smoke test must dump one raw response per TR in section 14 and the Pydantic models
   must be reconciled against those dumps before any strategy code depends on a field.
2. Models must be tolerant: every response field `Optional[str]`, `model_config = ConfigDict(extra="allow")`,
   list key looked up by name with a fallback "the single top-level value that is a list".
3. Never hard-code an allowed-value set as an `Enum` that rejects unknown input from the server.
   Request-side enums are fine (we choose what we send).
4. Anything marked [R-L] or [G] is listed again in section 15 (open questions).

What the one successful search established ([V-3P], summary of results dominated by
https://algolab.co.kr/blog/kiwoom-rest-api-chart-daily-minute-tick-2026 ; the summary did not
attribute each sentence to one URL, and it said explicitly that the official spec text was not seen):

- Daily, minute and tick charts share `POST /api/dostk/chart`; only header `api-id` differs. Daily is `ka10081`.
- ka10081 response list key is `stk_dt_pole_chart_qry`; an "official example" maps the columns
  `dt`, `cur_prc`, `open_pric`, `high_pric`, `low_pric`, `trde_qty`, `trde_prica`, `trde_tern_rt`.
- `base_dt` is marked required for the daily TR.
- `upd_stkpc_tp` takes `0` or `1`. Setting `1` alone is "not enough": `base_dt` must be a date after the
  corporate-action date and older bars must be reached by continuation, otherwise the pre-split range
  is not adjusted. The official spec reportedly explains the flag together with the `base_dt` condition.
- `trde_prica` (거래대금) is in **백만원 (million KRW)**, not KRW.
- A blog has a comparison table of how price-field signs differ between daily and minute rows
  (the table itself was not in the summary).
- Result titles show dedicated posts for sector index TRs "ka20001–ka20006" and for the investor
  chart TR "ka10060" (existence of those api-ids only; no field detail seen):
  https://algolab.co.kr/blog/kiwoom-rest-api-sector-index-ka20001-ka20006-2026 ,
  https://algolab.co.kr/blog/kiwoom-rest-api-investor-chart-ka10060-2026

Facts reused from sibling notes ([V-SIB]):

- `docs/research/k1_auth_protocol.md`: all TRs are POST; TR chosen by `api-id` header; paging by
  `cont-yn` / `next-key` **response headers**; all body values are strings except `return_code`;
  path map `/api/dostk/stkinfo` (ka10001), `/api/dostk/mrkcond` (ka10004), `/api/dostk/chart`
  (ka10079/80/81/82/83/94); ka10080 list key `stk_min_pole_chart_qry`; minute/tick `cntr_tm` is 14 digits
  (`"20250917132000"`); chart arrays arrive newest first; venue suffixes `_NX` / `_AL` (official guide
  wording "KRX:039490, NXT:039490_NX, SOR:039490_AL"); a production record where a down-day daily row
  had unsigned `cur_prc` and signed `pred_pre` / `flu_rt` / `trde_tern_rt`; wrong path gives error 1504;
  mock supports KRX only; ka10004 ignores `stex_tp` and needs the code suffix.
- `docs/research/k6_limits_errors_gotchas.md`: rate limits (section 12 here); ka10027 answered with
  `유량=1` on mock, i.e. ka10027 is callable on mock.
- `docs/research/k3_orders.md`: a third-party production note that `stex_tp=3` returns `stk_cd` as
  `"005930_AL"`.
- `docs/research/m1_krx_market_rules.md`: ka10099 carries a free-text `state` field
  (e.g. "관리종목", "증거금100%", "거래정지").

---

## 1. Common conventions for every TR in this file

| Item | Value | Evidence |
|---|---|---|
| Method | `POST` | [V-SIB k1] |
| Host | `https://api.kiwoom.com` (prod), `https://mockapi.kiwoom.com` (mock) | [V-SIB k1] |
| Headers | `content-type: application/json;charset=UTF-8`, `authorization: Bearer <token>`, `api-id: <TR>`, optional `cont-yn`, `next-key` | [V-SIB k1] |
| Body | flat JSON object, all values strings | [V-SIB k1] |
| Response envelope | TR fields flat at top level + `return_code` (number, 0 = ok) + `return_msg` | [V-SIB k1] |
| Paging | response headers `cont-yn` (`Y` = more) and `next-key`; resend the **same body** with those two headers | [V-SIB k1] |
| No paging fields in bodies | none of the TRs below has a page/offset/count field in the body | [R-H] |
| Field naming | abbreviated snake_case (`cur_prc`, `pred_pre`, `flu_rt`, `trde_qty`, `trde_prica`); the exceptions are ka10099/ka10100/ka10101, which use **camelCase** (`listCount`, `regDay`, `marketCode`) | [R-H] |

### 1.1 api-id -> path map for this topic

| api-id | Korean name | Path | Evidence for the path |
|---|---|---|---|
| ka10001 | 주식기본정보요청 | `/api/dostk/stkinfo` | [V-SIB k1] |
| ka10099 | 종목정보 리스트 | `/api/dostk/stkinfo` | [R-H] |
| ka10100 | 종목정보 조회 | `/api/dostk/stkinfo` | [R-H] |
| ka10101 | 업종코드 리스트 | `/api/dostk/stkinfo` | [R-M] |
| ka10095 | 관심종목정보요청 | `/api/dostk/stkinfo` | [R-H] |
| ka10059 | 종목별투자자기관별요청 | `/api/dostk/stkinfo` | [R-H] |
| ka10004 | 주식호가요청 | `/api/dostk/mrkcond` | [V-SIB k1] |
| ka10005 | 주식일주월시분요청 | `/api/dostk/mrkcond` | [R-H] |
| ka10006 | 주식시분요청 | `/api/dostk/mrkcond` | [R-H] |
| ka10007 | 시세표성정보요청 | `/api/dostk/mrkcond` | [R-H] |
| ka10086 | 일별주가요청 | `/api/dostk/mrkcond` | [R-H] |
| ka10079 | 주식틱차트조회요청 | `/api/dostk/chart` | [V-SIB k1] |
| ka10080 | 주식분봉차트조회요청 | `/api/dostk/chart` | [V-SIB k1] |
| ka10081 | 주식일봉차트조회요청 | `/api/dostk/chart` | [V-3P] |
| ka10082 | 주식주봉차트조회요청 | `/api/dostk/chart` | [V-SIB k1] |
| ka10083 | 주식월봉차트조회요청 | `/api/dostk/chart` | [V-SIB k1] |
| ka10094 | 주식년봉차트조회요청 | `/api/dostk/chart` | [V-SIB k1] |
| ka10023 | 거래량급증요청 | `/api/dostk/rkinfo` | [R-H] |
| ka10027 | 전일대비등락률상위요청 | `/api/dostk/rkinfo` | [R-H] |
| ka10030 | 당일거래량상위요청 | `/api/dostk/rkinfo` | [R-H] |
| ka10032 | 거래대금상위요청 | `/api/dostk/rkinfo` | [R-H] |
| ka20001 | 업종현재가요청 | `/api/dostk/sect` | [R-H] |
| ka20002 | 업종별주가요청 | `/api/dostk/sect` | [R-M] |
| ka20003 | 전업종지수요청 | `/api/dostk/sect` | [R-H] |
| ka20009 | 업종현재가일별요청 | `/api/dostk/sect` | [R-M] |
| ka20004–ka20008, ka20019 | 업종 틱/분/일/주/월/년 차트 | `/api/dostk/chart` | [R-M] |
| ka10008 | 주식외국인종목별매매동향 | `/api/dostk/frgnistt` | [R-H] |
| ka10009 | 주식기관요청 | `/api/dostk/frgnistt` | [R-M] |
| ka10131 | 기관외국인연속매매현황요청 | `/api/dostk/frgnistt` | [R-H] |
| ka10014 | 공매도추이요청 | `/api/dostk/shsa` | [R-H] |

The `rkinfo`, `sect`, `frgnistt`, `shsa` path names were NOT confirmed by any search (k1 has them as
recall too). A wrong path returns `1504 해당 URI에서는 지원하는 API ID가 아닙니다` [V-SIB k1], which makes
this cheap to probe: one call per TR.

### 1.2 Shared request-field vocabulary

| Field | Meaning | Values | Evidence |
|---|---|---|---|
| `stk_cd` | 종목코드 | `"005930"` (KRX), `"005930_NX"` (NXT), `"005930_AL"` (SOR/통합). Spec length 20 for quote TRs, 6 for some others | suffixes [V-SIB k1]; lengths [R-M] |
| `mrkt_tp` (ranking / flow TRs) | 시장구분 | `000` 전체, `001` 코스피, `101` 코스닥 — three-character strings | [R-H] |
| `mrkt_tp` (ka10099) | 시장구분 | `0` 코스피, `10` 코스닥, ... (different code set, section 7) | [R-H] |
| `mrkt_tp` (sector TRs) | 시장구분 | `0` 코스피, `1` 코스닥, `2` 코스피200 (third code set) | [R-H] |
| `stex_tp` (ranking / flow / sector-member TRs) | 거래소구분 | `1` KRX, `2` NXT, `3` 통합 | [R-H]; `3` returning `_AL` codes [V-SIB k3] |
| `stex_tp` (ka10075/ka10076 only) | 거래소구분 | `0` 통합, `1` KRX, `2` NXT — a DIFFERENT code set from the ranking TRs | [V-SIB k3/k4] |
| `upd_stkpc_tp` | 수정주가구분 | `0` 미적용(원주가), `1` 수정주가 | values [V-3P]; which is which [R-H] |
| `base_dt`, `strt_dt`, `end_dt`, `qry_dt`, `dt` | dates | `YYYYMMDD` | [V-SIB k1] |

`mrkt_tp` has **three unrelated code sets** and `stex_tp` has **two**. Keep one request model per TR;
do not share an enum across TRs.

On mock (KRX only [V-SIB k1]) send `stex_tp = "1"` and plain 6-character codes.

### 1.3 Shared response-field vocabulary

| Field | Meaning | Format | Evidence |
|---|---|---|---|
| `cur_prc` | 현재가 (in chart rows: the bar's close) | integer string; sign prefix depends on TR (section 11) | [R-H] |
| `pred_pre` | 전일대비 | signed integer string (`"+600"`, `"-600"`, `"0"`) | [R-H] |
| `pred_pre_sig` / `pre_sig` / `smbol` | 대비기호 | `1` 상한, `2` 상승, `3` 보합, `4` 하한, `5` 하락 | [R-H] (classic Kiwoom code set) |
| `flu_rt` | 등락율 (%) | signed decimal string `"+0.86"`, `"-29.31"` | [R-H] |
| `trde_qty` | 거래량 (shares) | integer string | [R-H] |
| `trde_prica` | 거래대금 | integer string, unit **백만원** in ka10081 | unit [V-3P]; other TRs assumed same [R-M] |
| `open_pric`, `high_pric`, `low_pric`, `close_pric` | 시/고/저/종가 | integer strings, sign as `cur_prc` | [R-H] |
| `upl_pric`, `lst_pric`, `base_pric` | 상한가, 하한가, 기준가 | integer strings (signed in ka10001) | [R-H] |
| `sel_bid`, `buy_bid` | 매도호가, 매수호가 (best) | integer strings, usually signed | [R-M] |
| `cntr_str` | 체결강도 | decimal string | [R-M] |

Sign semantics: a `+` / `-` in front of a PRICE means "above / below the previous close" (display
colour), not a negative price [V-SIB k1/k4/k5 for the convention, R-H for these TRs]. Use `abs()` on
prices; keep the sign on change, rate and net-flow fields.

---

## 2. ka10001 주식기본정보요청 (stock basic info / current price)

| Item | Value |
|---|---|
| api-id | `ka10001` |
| Path | `/api/dostk/stkinfo` [V-SIB k1] |
| Paging | none in practice (single object). Headers still come back with `cont-yn: N`. [R-H] |
| Response shape | flat object, no list [R-H] |

Request body:

| Field | Korean | Req | Len | Values | Evidence |
|---|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | 20 | `005930`, `005930_NX`, `005930_AL` | [V-SIB k1] for the example `{"stk_cd":"005930"}`; len [R-M] |

Response fields (order as recalled from the official table; all strings):

| Field | Korean | Notes | Sign | Evidence |
|---|---|---|---|---|
| `stk_cd` | 종목코드 | echoes the request, including suffix | – | [R-H] |
| `stk_nm` | 종목명 | | – | [R-H] |
| `setl_mm` | 결산월 | `"12"` | – | [R-H] |
| `fav` | 액면가 | | – | [R-H] |
| `cap` | 자본금 | unit 억원 | – | name [R-H]; unit [R-L] |
| `flo_stk` | 상장주식 | unit 천주 (thousand shares) | – | name [R-H]; unit [R-L] |
| `crd_rt` | 신용비율 | % | signed | [R-H] |
| `oyr_hgst` | 연중최고 | price | signed | [R-H] |
| `oyr_lwst` | 연중최저 | price | signed | [R-H] |
| `mac` | 시가총액 | unit 억원 | – | name [R-H]; unit [R-M] |
| `mac_wght` | 시가총액비중 | often empty | – | [R-H] |
| `for_exh_rt` | 외인소진률 | % | signed | [R-H] |
| `repl_pric` | 대용가 | | – | [R-H] |
| `per` | PER | vendor data, updated weekly / at earnings; may be `""` | – | [R-H] |
| `eps` | EPS | | – | [R-H] |
| `roe` | ROE | vendor data | – | [R-H] |
| `pbr` | PBR | | – | [R-H] |
| `ev` | EV | | – | [R-H] |
| `bps` | BPS | | – | [R-H] |
| `sale_amt` | 매출액 | unit 억원 | – | name [R-H]; unit [R-L] |
| `bus_pro` | 영업이익 | unit 억원 | signed? | name [R-H] |
| `cup_nga` | 당기순이익 | unit 억원 | signed? | name [R-H] |
| `250hgst` | 250최고 | price. **Key starts with a digit** | signed | [R-H] |
| `250lwst` | 250최저 | price | signed | [R-H] |
| `high_pric` | 고가 | today | signed | [R-H] |
| `open_pric` | 시가 | today | signed | [R-H] |
| `low_pric` | 저가 | today | signed | [R-H] |
| `upl_pric` | 상한가 | today's upper limit price | signed | [R-H] |
| `lst_pric` | 하한가 | today's lower limit price | signed | [R-H] |
| `base_pric` | 기준가 | reference price (prev close adjusted) | – | [R-H] |
| `exp_cntr_pric` | 예상체결가 | pre-open / closing auction | signed | [R-H] |
| `exp_cntr_qty` | 예상체결수량 | | – | [R-H] |
| `250hgst_pric_dt` | 250최고가일 | `YYYYMMDD` | – | [R-H] |
| `250hgst_pric_pre_rt` | 250최고가대비율 | % | signed | [R-H] |
| `250lwst_pric_dt` | 250최저가일 | `YYYYMMDD` | – | [R-H] |
| `250lwst_pric_pre_rt` | 250최저가대비율 | % | signed | [R-H] |
| `cur_prc` | 현재가 | | **signed** | [R-H] |
| `pre_sig` | 대비기호 | `1`..`5` (section 1.3). Note: `pre_sig` here, `pred_pre_sig` in most other TRs | – | [R-H] |
| `pred_pre` | 전일대비 | | signed | [R-H] |
| `flu_rt` | 등락율 | % | signed | [R-H] |
| `trde_qty` | 거래량 | cumulative today, shares | – | [R-H] |
| `trde_pre` | 거래대비 | today's volume vs previous day, % | signed | [R-H] |
| `fav_unit` | 액면가단위 | `"원"` | – | [R-H] |
| `dstr_stk` | 유통주식 | unit 천주 | – | name [R-H]; unit [R-L] |
| `dstr_rt` | 유통비율 | % | – | [R-H] |

Not in ka10001 (as recalled): bid/ask, trading value (거래대금), tick size, market-warning / halt
flags, market (KOSPI/KOSDAQ). Take halt / warning status from ka10099/ka10100 (`state`, `auditInfo`,
`orderWarning`), bid/ask from ka10004 or WebSocket `0B`/`0D`.

Example. Shape and key names [R-H]; values are illustrative (invented to be self-consistent), NOT
copied from the spec. My recollection of the official sample is that its values are visibly
misaligned with the keys (dates and percentages under price keys), so the official sample is not a
reliable guide to formats either.

```json
{
  "stk_cd": "005930",
  "stk_nm": "삼성전자",
  "setl_mm": "12",
  "fav": "100",
  "cap": "7780",
  "flo_stk": "5919638",
  "crd_rt": "+0.08",
  "oyr_hgst": "+88800",
  "oyr_lwst": "-49900",
  "mac": "4250299",
  "mac_wght": "",
  "for_exh_rt": "+50.12",
  "repl_pric": "50260",
  "per": "14.21",
  "eps": "5053",
  "roe": "9.0",
  "pbr": "1.24",
  "ev": "5.32",
  "bps": "57930",
  "sale_amt": "3008709",
  "bus_pro": "327260",
  "cup_nga": "344514",
  "250hgst": "+88800",
  "250lwst": "-49900",
  "high_pric": "+72300",
  "open_pric": "+71900",
  "low_pric": "-71500",
  "upl_pric": "+93300",
  "lst_pric": "-50300",
  "base_pric": "71800",
  "exp_cntr_pric": "+71900",
  "exp_cntr_qty": "512345",
  "250hgst_pric_dt": "20260710",
  "250hgst_pric_pre_rt": "-19.14",
  "250lwst_pric_dt": "20260115",
  "250lwst_pric_pre_rt": "+43.89",
  "cur_prc": "+71800",
  "pre_sig": "3",
  "pred_pre": "0",
  "flu_rt": "0.00",
  "trde_qty": "9263135",
  "trde_pre": "-35.20",
  "fav_unit": "원",
  "dstr_stk": "4480000",
  "dstr_rt": "75.68",
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Implementation notes:

- Keys starting with a digit (`250hgst`, ...) cannot be Python identifiers: use
  `Field(alias="250hgst")` with `populate_by_name=True`.
- `upl_pric` / `lst_pric` are the authoritative daily price limits for order validation; prefer them
  over computing +-30% ourselves (m1 note asks for this). Take `abs()`.
- The scale of `mac`, `cap`, `flo_stk`, `dstr_stk` (억원 / 천주) is recalled from the OCX-era TR of the
  same number. Do not use them for sizing until confirmed; ka10099 `listCount` gives listed shares in
  single shares.
- Unknown / delisted code: expect error 1902 "종목 정보가 없습니다 ... 종목코드=" [V-SIB k6].

---

## 3. ka10004 주식호가요청 (10-level order book)

| Item | Value |
|---|---|
| api-id | `ka10004` |
| Path | `/api/dostk/mrkcond` [V-SIB k1] |
| Response shape | flat object (about 70 keys), no list [R-H] |
| Paging | none |
| Venue | chosen by the `stk_cd` suffix; a `stex_tp` parameter is reportedly ignored [V-SIB k1] |

Request body: `stk_cd` (Y, 20) only. [R-H]

Response fields. Level 1 uses the word `fpr` ("first priority" = 최우선); levels 2..10 use the
grammatically odd `2th` ... `10th`. [R-H for the pattern; individual spellings R-M]

| Field (n = 2..10) | Korean | Evidence |
|---|---|---|
| `bid_req_base_tm` | 호가잔량기준시간, `HHMMSS` (e.g. `"162000"`) | [R-H] |
| `sel_{n}th_pre_bid` | 매도 n차선 호가 (ask price, level n) | [R-H] |
| `sel_{n}th_pre_req` | 매도 n차선 잔량 (ask size, level n) | [R-H] |
| `sel_{n}th_pre_req_pre` | 매도 n차선 잔량대비 (size change vs previous snapshot) | [R-H] |
| `sel_fpr_bid` | 매도최우선호가 (best ask) | [R-H] |
| `sel_fpr_req` | 매도최우선잔량 (best ask size) | [R-H] |
| `sel_1th_pre_req_pre` | 매도1차선잔량대비 (best ask size change) | [R-M] |
| `buy_fpr_bid` | 매수최우선호가 (best bid) | [R-H] |
| `buy_fpr_req` | 매수최우선잔량 (best bid size) | [R-H] |
| `buy_1th_pre_req_pre` | 매수1차선잔량대비 | [R-M] |
| `buy_{n}th_pre_bid` | 매수 n차선 호가 | [R-H] |
| `buy_{n}th_pre_req` | 매수 n차선 잔량 | [R-H] |
| `buy_{n}th_pre_req_pre` | 매수 n차선 잔량대비 | [R-H] |
| `tot_sel_req_jub_pre` | 총매도잔량직전대비 | [R-H] |
| `tot_sel_req` | 총매도잔량 | [R-H] |
| `tot_buy_req` | 총매수잔량 | [R-H] |
| `tot_buy_req_jub_pre` | 총매수잔량직전대비 | [R-H] |
| `ovt_sel_req_pre` | 시간외매도잔량대비 | [R-H] |
| `ovt_sel_req` | 시간외매도잔량 | [R-H] |
| `ovt_buy_req` | 시간외매수잔량 | [R-H] |
| `ovt_buy_req_pre` | 시간외매수잔량대비 | [R-H] |

Order of keys in the response as recalled: ask levels from 10 down to 1, then bid levels from 1 down
to 10, then totals, then after-hours.

Sign: prices are expected to carry the `+`/`-` vs-previous-close prefix (as the OCX-era TR did) [R-L];
`*_pre` change fields are signed [R-M]; sizes are unsigned [R-M].

Example (shape [R-H]; values illustrative; levels 3..9 elided with a comment that must not be sent):

```json
{
  "bid_req_base_tm": "101530",
  "sel_10th_pre_req_pre": "0",
  "sel_10th_pre_req": "45120",
  "sel_10th_pre_bid": "+72700",
  "sel_9th_pre_req_pre": "+300",
  "sel_9th_pre_req": "51200",
  "sel_9th_pre_bid": "+72600",
  "sel_2th_pre_req_pre": "-1200",
  "sel_2th_pre_req": "88340",
  "sel_2th_pre_bid": "+71900",
  "sel_1th_pre_req_pre": "+540",
  "sel_fpr_req": "120455",
  "sel_fpr_bid": "+71800",
  "buy_fpr_bid": "-71700",
  "buy_fpr_req": "98112",
  "buy_1th_pre_req_pre": "-210",
  "buy_2th_pre_bid": "-71600",
  "buy_2th_pre_req": "143020",
  "buy_2th_pre_req_pre": "0",
  "buy_10th_pre_bid": "-70800",
  "buy_10th_pre_req": "20310",
  "buy_10th_pre_req_pre": "0",
  "tot_sel_req_jub_pre": "-1560",
  "tot_sel_req": "845120",
  "tot_buy_req": "912340",
  "tot_buy_req_jub_pre": "+830",
  "ovt_sel_req_pre": "0",
  "ovt_sel_req": "0",
  "ovt_buy_req": "0",
  "ovt_buy_req_pre": "0",
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Parser: build the book generically —

```python
def level_keys(side: str, n: int) -> tuple[str, str]:
    if n == 1:
        return f"{side}_fpr_bid", f"{side}_fpr_req"
    return f"{side}_{n}th_pre_bid", f"{side}_{n}th_pre_req"   # side in {"sel", "buy"}
```

and skip levels whose price parses to 0 / empty (outside trading hours the official sample is all `"0"`
[R-M]). The intraday loop should use WebSocket `0D` (주식호가잔량) for monitoring and ka10004 only as a
pre-order snapshot / fallback.

---

## 4. ka10005, ka10006, ka10007, ka10086 (시세 family, path `/api/dostk/mrkcond`)

### 4.1 ka10005 주식일주월시분요청

| Item | Value | Evidence |
|---|---|---|
| Request | `stk_cd` (Y, 20) only | [R-M] — I do not recall a period selector in the body; how day/week/month/intraday is chosen is unknown |
| List key | `stk_ddwkmm` | [R-H] |
| Paging | `cont-yn` / `next-key` headers | [R-M] |

Row fields [R-M]: `date` 날짜 (`YYYYMMDD`), `open_pric` 시가, `high_pric` 고가, `low_pric` 저가,
`close_pric` 종가, `pre` 대비, `flu_rt` 등락률, `trde_qty` 거래량, `trde_prica` 거래대금,
`for_poss` 외인보유, `for_wght` 외인비중, `for_netprps` 외인순매수, `orgn_netprps` 기관순매수,
`ind_netprps` 개인순매수, `frgn` 외국계, `crd_remn_rt` 신용잔고율, `prm` 프로그램.
Prices and net-flow values are signed [R-M].

Verdict: do not use. ka10081 (bars) + ka10086 (bars with investor columns) cover it with a known
request shape.

### 4.2 ka10006 주식시분요청

| Item | Value | Evidence |
|---|---|---|
| Request | `stk_cd` (Y, 20) | [R-M] |
| Response | flat single object (no list) | [R-M] |

Fields [R-M]: `date` 날짜, `open_pric`, `high_pric`, `low_pric`, `close_pric`, `pre` 대비,
`flu_rt` 등락률, `trde_qty`, `trde_prica`, `cntr_str` 체결강도. Signed prices [R-M].

Use: a cheap way to read today's OHLCV + execution strength in one call. Not required by our design.

### 4.3 ka10007 시세표성정보요청

| Item | Value | Evidence |
|---|---|---|
| Request | `stk_cd` (Y, 20) | [R-M] |
| Response | flat single object, ~130 keys | [R-M] |

Fields [R-M for the head block, R-L for the numbered blocks]:

- Head: `stk_nm`, `stk_cd`, `date` (`YYYYMMDD`), `tm` (`HHMMSS`), `pred_close_pric` 전일종가,
  `pred_trde_qty` 전일거래량, `upl_pric` 상한가, `lst_pric` 하한가, `pred_trde_prica` 전일거래대금,
  `flo_stkcnt` 상장주식수, `cur_prc` 현재가, `smbol` 부호, `flu_rt` 등락률, `pred_rt` 전일비,
  `open_pric`, `high_pric`, `low_pric`, `cntr_qty` 체결량, `trde_qty` 거래량, `trde_prica` 거래대금,
  `exp_cntr_pric` 예상체결가, `exp_cntr_qty` 예상체결량, `exp_sel_pri_bid` 예상매도우선호가,
  `exp_buy_pri_bid` 예상매수우선호가, `trde_strt_dt` 거래시작일, `exec_pric` 행사가격,
  `hgst_pric` 최고가, `lwst_pric` 최저가, `hgst_pric_dt` 최고가일, `lwst_pric_dt` 최저가일.
- Book, n = 1..10: `sel_{n}bid` 매도n호가, `buy_{n}bid` 매수n호가, `sel_{n}bid_req` 매도n호가잔량,
  `buy_{n}bid_req`, `sel_{n}bid_jub_pre` 직전대비, `buy_{n}bid_jub_pre`, `sel_{n}bid_cnt` 건수,
  `buy_{n}bid_cnt`.
- LP (ELW/ETF): `lpsel_{n}bid_req`, `lpbuy_{n}bid_req`.
- Totals: `sel_tot_req`, `buy_tot_req`, `sel_tot_cnt`, `buy_tot_cnt`.

Useful property: one call gives **previous close, previous volume, limit prices, last price and the
book with order counts**. It is an alternative to ka10001 + ka10004 when the per-TR limit is tight
(mock: 1 call/s per TR). Field spellings need a fixture before use.

### 4.4 ka10086 일별주가요청 (daily prices with investor columns)

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10086`, `/api/dostk/mrkcond` | [R-H]; listed among quote TRs under the 3/s cap [V-SIB k6] |
| List key | `daly_stkpc` | [R-H] |
| Paging | `cont-yn` / `next-key`; rows newest first, starting at `qry_dt` and going back | [R-M] |

Request body:

| Field | Korean | Req | Len | Values | Evidence |
|---|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | 20 | with venue suffix if needed | [R-H] |
| `qry_dt` | 조회일자 | Y | 8 | `YYYYMMDD` (most recent date wanted) | [R-H] |
| `indc_tp` | 표시구분 | Y | 1 | `0` 수량, `1` 금액(백만원) — applies to the investor columns | [R-H] |

Row fields:

| Field | Korean | Sign | Evidence |
|---|---|---|---|
| `date` | 날짜 `YYYYMMDD` (key is `date`, not `dt`) | – | [R-H] |
| `open_pric` / `high_pric` / `low_pric` / `close_pric` | 시가 / 고가 / 저가 / 종가 | **signed** vs previous close | [R-H] |
| `pred_rt` | 전일비 (absolute change, despite the `_rt` name) | signed | [R-H] |
| `flu_rt` | 등락률 % | signed | [R-H] |
| `trde_qty` | 거래량 | – | [R-H] |
| `amt_mn` | 금액(백만) — trading value, million KRW | – | [R-H] |
| `crd_rt` | 신용비 | – | [R-H] |
| `ind` | 개인 (net) | signed | [R-H] |
| `orgn` | 기관 (net) | signed | [R-H] |
| `for_qty` | 외인수량 (net) | signed | [R-H] |
| `frgn` | 외국계 | signed | [R-H] |
| `prm` | 프로그램 | signed | [R-H] |
| `for_rt` | 외인비 | signed | [R-H] |
| `for_poss` | 외인보유 | signed | [R-H] |
| `for_wght` | 외인비중 | signed | [R-H] |
| `for_netprps` | 외인순매수 | signed | [R-H] |
| `orgn_netprps` | 기관순매수 | signed | [R-H] |
| `ind_netprps` | 개인순매수 | signed | [R-H] |
| `crd_remn_rt` | 신용잔고율 | – | [R-H] |

**Double-sign gotcha [R-H]**: I recall the official ka10086 sample containing values such as
`"ind": "--714"`, `"for_qty": "--266783"`, `"for_netprps": "--266783"` — two minus signs (a display
sign plus the numeric sign). The number parser must collapse repeated signs: `--714` -> -714,
`+-5` / `-+5` -> treat as -5 and log. k1's `kw_num` (`t.lstrip("+-")` after reading only `t[0]`)
already tolerates this for negatives; add a test.

Example (key names and the `--` oddity [R-H]; values as recalled from the official sample, approximate):

```json
{
  "daly_stkpc": [
    {
      "date": "20241125",
      "open_pric": "+78800",
      "high_pric": "+101100",
      "low_pric": "-54500",
      "close_pric": "-55000",
      "pred_rt": "-22800",
      "flu_rt": "-29.31",
      "trde_qty": "20278",
      "amt_mn": "1179",
      "crd_rt": "0.00",
      "ind": "--714",
      "orgn": "+693",
      "for_qty": "--266783",
      "frgn": "0",
      "prm": "0",
      "for_rt": "+51.56",
      "for_poss": "+51.56",
      "for_wght": "+51.56",
      "for_netprps": "--266783",
      "orgn_netprps": "+693",
      "ind_netprps": "--714",
      "crd_remn_rt": "0.00"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Use in our design: one call gives ~20 trading days of OHLCV plus individual / institution / foreigner
net flow per day — the cheapest per-symbol "supply-demand" feature source for the pre-market loop.
ka10086 has no adjusted-price flag [R-M]: use ka10081 for price history and ka10086 only for flows.

---

## 5. Chart TRs (path `/api/dostk/chart`)

Shared facts:

| Fact | Evidence |
|---|---|
| One URL for all; `api-id` selects the bar type | [V-3P] |
| Response: top-level `stk_cd` + one list | list keys ka10080/ka10081 [V-3P]/[V-SIB k1]; others [R-H] |
| Rows are newest first | [V-SIB k1] |
| Continuation by `cont-yn` / `next-key` response headers walks further into the past; same body each time | [V-SIB k1/k6] |
| Duplicate rows can appear at page boundaries; dedupe on the timestamp key; stop on a repeated `next-key` | [V-SIB k6] |
| A response can be `return_code` 0 with a full-length array of all-empty-string rows (e.g. same-day query before the close) | [V-SIB k1] |
| Rows per page | UNKNOWN. OCX-era equivalents returned 600 daily / 900 minute / 900 tick rows per call | [R-L]/[G] |
| Rate limit | 3/s per TR since 2026-12-09 ("temporary"), 1/s on mock | [V-SIB k6] |

### 5.1 List keys

| api-id | Bars | List key | Timestamp key | Evidence |
|---|---|---|---|---|
| ka10079 | tick | `stk_tic_chart_qry` | `cntr_tm` (14 digits) | key [R-H]; `cntr_tm` format [V-SIB k1] |
| ka10080 | minute | `stk_min_pole_chart_qry` | `cntr_tm` (14 digits) | [V-SIB k1] |
| ka10081 | day | `stk_dt_pole_chart_qry` | `dt` (8 digits) | [V-3P] |
| ka10082 | week | `stk_stk_pole_chart_qry` | `dt` | [R-H] (yes, `stk_stk`: "주봉" was abbreviated `stk`) |
| ka10083 | month | `stk_mth_pole_chart_qry` | `dt` | [R-H] |
| ka10094 | year | `stk_yr_pole_chart_qry` | `dt` | [R-M] |

### 5.2 ka10081 주식일봉차트조회요청

Request body:

| Field | Korean | Req | Len | Values | Evidence |
|---|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | 20 | `005930`, `005930_NX`, `005930_AL` | [R-H] |
| `base_dt` | 기준일자 | Y | 8 | `YYYYMMDD`; newest bar returned is this date (or the last trading day before it) | required [V-3P]; semantics [R-H] |
| `upd_stkpc_tp` | 수정주가구분 | Y | 1 | `0` or `1` (`1` = adjusted) | values [V-3P]; meaning [R-H] |

Row fields:

| Field | Korean | Format / sign | Evidence |
|---|---|---|---|
| `dt` | 일자 | `YYYYMMDD` | [V-3P] |
| `cur_prc` | 현재가 = the bar's close | integer string, **unsigned** in daily rows | name [V-3P]; unsigned [V-SIB k1 production record] + [R-H] |
| `open_pric` | 시가 | unsigned | name [V-3P] |
| `high_pric` | 고가 | unsigned | name [V-3P] |
| `low_pric` | 저가 | unsigned | name [V-3P] |
| `trde_qty` | 거래량 (shares) | unsigned | name [V-3P] |
| `trde_prica` | 거래대금 | unit 백만원 | [V-3P] |
| `trde_tern_rt` | 거래회전율 % | signed decimal (`"+0.16"`) | name [V-3P]; signed [V-SIB k1] |
| `pred_pre` | 전일대비 | signed | [R-H]; signed [V-SIB k1] |
| `pred_pre_sig` | 전일대비기호 | `1`..`5` | [R-H] |

Older revisions of the spec (early 2025) listed a different tail instead of the last three fields:
`upd_stkpc_tp`, `upd_rt` 수정비율, `bic_inds_tp` 대업종구분, `sm_inds_tp` 소업종구분, `stk_infr` 종목정보,
`upd_stkpc_event` 수정주가이벤트, `pred_close_pric` 전일종가, mostly empty strings [R-M]. Model all of
them as optional; do not require either set.

Example (keys [V-3P] + [R-H]; values as recalled from the current official sample, approximate):

```json
{
  "stk_cd": "005930",
  "stk_dt_pole_chart_qry": [
    {
      "cur_prc": "70100",
      "trde_qty": "9263135",
      "trde_prica": "648525",
      "dt": "20250908",
      "open_pric": "69800",
      "high_pric": "70500",
      "low_pric": "69600",
      "pred_pre": "+600",
      "pred_pre_sig": "2",
      "trde_tern_rt": "+0.16"
    },
    {
      "cur_prc": "69500",
      "trde_qty": "11526724",
      "trde_prica": "804642",
      "dt": "20250905",
      "open_pric": "70300",
      "high_pric": "70400",
      "low_pric": "69500",
      "pred_pre": "-600",
      "pred_pre_sig": "5",
      "trde_tern_rt": "-0.19"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Sanity check of the unit: 9,263,135 shares x about 70,000 KRW = about 648 billion KRW = 648,525 백만원. Consistent.

Adjusted-price rule ([V-3P]): `upd_stkpc_tp = "1"` only adjusts correctly when `base_dt` is on/after
the corporate-action date and the older range is reached by continuation. For a rolling history
store: always request with `base_dt = today` and `upd_stkpc_tp = "1"`, and on any detected split /
rights event re-download the full history rather than appending.

Today's row: during the session the first row is today's partial bar (`cur_prc` = last price) [R-M].
Before the open / on some same-day queries rows can be all empty [V-SIB k1] — filter `dt == ""`.

### 5.3 ka10082 주봉 / ka10083 월봉 / ka10094 년봉

Request identical to ka10081 (`stk_cd`, `base_dt`, `upd_stkpc_tp`) [R-H]. ka10094 may also carry
`upd_stkpc_tp`; unverified [R-L].

Row fields identical to ka10081 (`cur_prc`, `trde_qty`, `trde_prica`, `dt`, `open_pric`, `high_pric`,
`low_pric`, `pred_pre`, `pred_pre_sig`, `trde_tern_rt`) [R-M].

`dt` of a weekly bar = first trading day of that week; of a monthly bar = first trading day of that
month (OCX-era behaviour) [R-L]. Never build week/month keys by assuming Monday / day 1.

Recommendation: fetch only ka10081 and resample weekly / monthly bars locally (one TR, one fixture,
one adjusted-price policy).

### 5.4 ka10080 주식분봉차트조회요청

Request body:

| Field | Korean | Req | Len | Values | Evidence |
|---|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | 20 | | [R-H] |
| `tic_scope` | 틱범위 (bar size in minutes) | Y | 2 | `1`, `3`, `5`, `10`, `15`, `30`, `45`, `60` | [R-H] |
| `upd_stkpc_tp` | 수정주가구분 | Y | 1 | `0`, `1` | [R-H] |
| `base_dt` | 기준일자 | N? | 8 | `YYYYMMDD` — I have a weak memory that a later spec revision added an optional `base_dt` to the minute TR. UNCONFIRMED; do not send it until checked | [R-L] |

Without a start-date parameter the only way to reach older intraday data is continuation from "now"
backwards [R-M]. Budget: one page of 1-minute bars covers roughly two sessions if the page is 900 rows
(381 one-minute bars per regular session) [G].

Row fields:

| Field | Korean | Format / sign | Evidence |
|---|---|---|---|
| `cntr_tm` | 체결시간 | `YYYYMMDDHHMMSS`, e.g. `"20250917132000"` | [V-SIB k1] |
| `cur_prc` | 현재가 = bar close | integer string, **signed** vs previous day's close (`"-78800"`) | [R-H] |
| `open_pric` | 시가 | signed | [R-H] |
| `high_pric` | 고가 | signed | [R-H] |
| `low_pric` | 저가 | signed | [R-H] |
| `trde_qty` | 거래량 of this bar | unsigned | [R-H] |
| `acc_trde_qty` | 누적거래량 (cumulative for the day) | unsigned | [R-M] (present in the current spec as recalled) |
| `pred_pre` | 전일대비 | signed | [R-M] |
| `pred_pre_sig` | 전일대비기호 | `1`..`5` | [R-M] |

Older revisions had the `upd_stkpc_tp` / `upd_rt` / `bic_inds_tp` / `sm_inds_tp` / `stk_infr` /
`upd_stkpc_event` / `pred_close_pric` tail instead of the last three [R-M]. Optional in the model.

Example (keys [R-H]/[R-M]; first row as recalled from the official sample, `cntr_tm` value [V-SIB k1]):

```json
{
  "stk_cd": "005930",
  "stk_min_pole_chart_qry": [
    {
      "cur_prc": "-78800",
      "trde_qty": "7913",
      "cntr_tm": "20250917132000",
      "open_pric": "-78850",
      "high_pric": "-78900",
      "low_pric": "-78800",
      "acc_trde_qty": "14947571",
      "pred_pre": "-600",
      "pred_pre_sig": "5"
    },
    {
      "cur_prc": "-78900",
      "trde_qty": "17524",
      "cntr_tm": "20250917131900",
      "open_pric": "-78900",
      "high_pric": "-78900",
      "low_pric": "-78800",
      "acc_trde_qty": "14939658",
      "pred_pre": "-500",
      "pred_pre_sig": "5"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```

Semantics still to confirm with a fixture:

- Whether `cntr_tm` labels the **start** or the **end** of the bar. OCX-era Kiwoom minute bars were
  labelled by start minute (first bar `090000`, closing-auction bar `153000`) [R-M]. This matters for
  look-ahead bias: never act on the newest row until its minute has fully elapsed.
- Whether the newest row is the still-forming bar (expected: yes) [G].
- Whether rows for the pre-market / after-hours NXT sessions appear for `_NX` / `_AL` codes
  (08:00–20:00) [G].

### 5.5 ka10079 주식틱차트조회요청

Request body:

| Field | Korean | Req | Values | Evidence |
|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | | [R-H] |
| `tic_scope` | 틱범위 (ticks per bar) | Y | `1`, `3`, `5`, `10`, `30` | [R-H] |
| `upd_stkpc_tp` | 수정주가구분 | Y | `0`, `1` | [R-H] |

Response: top-level `stk_cd`, `last_tic_cnt` 마지막틱갯수 (number of ticks in the newest, incomplete
bar) [R-H], list `stk_tic_chart_qry` [R-H] with row fields `cur_prc`, `trde_qty`, `cntr_tm`
(`YYYYMMDDHHMMSS`), `open_pric`, `high_pric`, `low_pric`, plus `pred_pre`, `pred_pre_sig` (current
spec) or the `upd_*` tail (older spec) [R-M]. Signs as in ka10080 [R-M].

```json
{
  "stk_cd": "005930",
  "last_tic_cnt": "",
  "stk_tic_chart_qry": [
    {
      "cur_prc": "-78800",
      "trde_qty": "12",
      "cntr_tm": "20250917132013",
      "open_pric": "-78800",
      "high_pric": "-78800",
      "low_pric": "-78800",
      "pred_pre": "-600",
      "pred_pre_sig": "5"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H], values illustrative)

Our design does not need tick charts: live ticks come from WebSocket `0B`.

### 5.6 Timestamp formats in chart and time-series rows

| TR | Key | Format | Example | Evidence |
|---|---|---|---|---|
| ka10079 | `cntr_tm` | `YYYYMMDDHHMMSS` | `20250917132013` | [V-SIB k1] (format), value illustrative |
| ka10080 | `cntr_tm` | `YYYYMMDDHHMMSS` | `20250917132000` | [V-SIB k1] |
| ka10081 / 82 / 83 / 94 | `dt` | `YYYYMMDD` | `20250908` | [V-3P] |
| ka10086, ka10005, ka10006 | `date` | `YYYYMMDD` | `20241125` | [R-H] |
| ka10007 | `date`, `tm` | `YYYYMMDD`, `HHMMSS` | | [R-M] |
| ka10004 | `bid_req_base_tm` | `HHMMSS` | `162000` | [R-H] |
| ka10095 | `cntr_tm`, `bid_tm`, `dt` | `HHMMSS`, `HHMMSS`, `YYYYMMDD` | | [R-M] |
| ka20001 | `tm_n` | `HHMMSS` | | [R-M] |
| ka10059, ka10008, ka10014 | `dt` | `YYYYMMDD` | | [R-H] |
| ka10099 / ka10100 | `regDay` | `YYYYMMDD` | `20091204` | [R-H] |

All times are KST with no zone marker [V-SIB k1 for the convention]. Parse with
`datetime.strptime(v, "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo("Asia/Seoul"))` and store UTC or
zone-aware values in SQLite. Note the same key name `cntr_tm` is 14 digits in chart rows and 6 digits
in ka10095 — parse by length, not by key name.

---

## 7. ka10099 종목정보 리스트 / ka10100 종목정보 조회 (instrument master)

### 7.1 ka10099

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10099`, `/api/dostk/stkinfo` | [R-H] |
| List key | `list` | [R-H] |
| Paging | `cont-yn` / `next-key`; KOSPI and KOSDAQ lists span several pages | [R-M]; page size UNKNOWN |
| Rate limit | 5/s on prod as of mid-November 2026 | [V-SIB k6] |
| Field style | **camelCase**, unlike every other TR | [R-H] |

Request body:

| Field | Korean | Req | Len | Values | Evidence |
|---|---|---|---|---|---|
| `mrkt_tp` | 시장구분 | Y | 2 | `0` 코스피, `10` 코스닥, `3` ELW, `8` ETF, `30` K-OTC, `50` 코넥스, `5` 신주인수권, `4` 뮤추얼펀드, `6` 리츠, `9` 하이일드 | [R-H] |

Row fields:

| Field | Korean | Format | Evidence |
|---|---|---|---|
| `code` | 종목코드 (단축코드) | 6 chars, no `A` prefix, no venue suffix | [R-H] |
| `name` | 종목명 | | [R-H] |
| `listCount` | 상장주식수 | zero-padded integer string, in shares (`"0000000123759593"`) | [R-H]; padding [R-M] |
| `auditInfo` | 감리구분 | text: `정상`, `투자주의`, `투자경고`, `투자위험`, `투자주의환기종목` | [R-M] |
| `regDay` | 상장일 | `YYYYMMDD` | [R-H] |
| `lastPrice` | 전일종가 | zero-padded integer string (`"00000197"`) | [R-H]; padding [R-M] |
| `state` | 종목상태 | free text, several flags joined (OCX-era format was `증거금20%|담보대출|신용가능`, with values such as `관리종목`, `거래정지`, `증거금100%`) | field + example values [V-SIB m1]; separator [R-L] |
| `marketCode` | 시장구분코드 | `"0"` / `"10"` ... | [R-M] |
| `marketName` | 시장명 | `거래소`, `코스닥`, ... | [R-M] |
| `upName` | 업종명 | | [R-M] |
| `upSizeName` | 회사크기분류 | `대형주` / `중형주` / `소형주` | [R-M] |
| `companyClassName` | 회사분류 | KOSDAQ only | [R-M] |
| `orderWarning` | 투자유의종목여부 | `0` 해당없음, `2` 정리매매, `3` 단기과열, `4` 투자위험, `5` 투자경고, `1` ETF투자주의요망 | [R-M] |
| `nxtEnable` | NXT가능여부 | `Y` = tradable on NXT, otherwise `N` or empty | [R-M] |

Example (shape [R-H]; values partly as recalled from the official sample, which pairs unrelated
values — do not read meaning into the combination):

```json
{
  "return_msg": "정상적으로 처리되었습니다",
  "return_code": 0,
  "list": [
    {
      "code": "005930",
      "name": "삼성전자",
      "listCount": "0000005919637922",
      "auditInfo": "정상",
      "regDay": "19750611",
      "lastPrice": "00071800",
      "state": "증거금20%|담보대출|신용가능",
      "marketCode": "0",
      "marketName": "거래소",
      "upName": "전기전자",
      "upSizeName": "대형주",
      "companyClassName": "",
      "orderWarning": "0",
      "nxtEnable": "Y"
    }
  ]
}
```

Implementation notes:

- `mrkt_tp = "0"` very likely includes ETFs, ETNs, preferred shares, REITs, SPACs etc. listed on
  KOSPI (the OCX-era market list did) [R-L]. Build the tradable universe as
  `(mrkt 0 + mrkt 10) minus (mrkt 8 ETF list) minus name/flag filters`, or keep ETFs deliberately.
- Universe exclusion filter for the agent (all from this one TR): `auditInfo != "정상"`,
  `orderWarning != "0"`, `state` contains any of `관리종목`, `거래정지`, `정리매매`, `투자유의`, `불성실`,
  or `증거금100%`. Use substring tests, never equality.
- `lastPrice` and `listCount` are zero-padded: parse with the tolerant numeric parser.
- Refresh once per day in the pre-market loop (`ka10099` x2 markets, paged) and cache in SQLite.

### 7.2 ka10100 종목정보 조회

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10100`, `/api/dostk/stkinfo` | [R-H] |
| Request | `stk_cd` (Y, 6) — plain code | [R-H] |
| Response | flat single object with the same 14 camelCase keys as one ka10099 row (`code`, `name`, `listCount`, `auditInfo`, `regDay`, `lastPrice`, `state`, `marketCode`, `marketName`, `upName`, `upSizeName`, `companyClassName`, `orderWarning`, `nxtEnable`) + `return_code`, `return_msg` | [R-H] |

Use: pre-order safety check for a single symbol (halted / warning / liquidation-trading) without
paging the whole list.

### 7.3 Related: ka10101 업종코드 리스트 (for `inds_cd` values)

Request `mrkt_tp`: `0` 코스피(거래소), `1` 코스닥, `2` KOSPI200, `4` KOSPI100, `7` KRX100(통합지수) [R-M].
Response list `list` with `marketCode`, `code`, `name`, `group` [R-M]. Use it once to populate the
sector-code table instead of hard-coding codes.

---

## 8. ka10095 관심종목정보요청 (multi-symbol snapshot)

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10095`, `/api/dostk/stkinfo` | [R-H] |
| List key | `atn_stk_infr` | [R-H] |
| Paging | none expected | [G] |

Request body:

| Field | Korean | Req | Values | Evidence |
|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | several codes joined with `|`, e.g. `"005930|000660|035420"` | [R-H] |

Maximum number of codes per call: UNKNOWN (the OCX-era equivalent allowed 100) [R-L]. Start with
chunks of <= 50 and probe.

Row fields [R-M unless noted]:

- Identity / price: `stk_cd`, `stk_nm`, `cur_prc` (signed) [R-H], `base_pric` 기준가, `pred_pre`
  (signed) [R-H], `pred_pre_sig` [R-H], `flu_rt` [R-H], `trde_qty` [R-H], `trde_prica` [R-H],
  `cntr_qty` 체결량, `cntr_str` 체결강도, `pred_trde_qty_pre` 전일거래량대비.
- Book: `sel_bid` 매도호가, `buy_bid` 매수호가, `sel_1th_bid` .. `sel_5th_bid`, `buy_1th_bid` ..
  `buy_5th_bid` (prices only, 5 levels).
- Day range: `upl_pric`, `lst_pric`, `open_pric`, `high_pric`, `low_pric`, `close_pric`.
- Time: `cntr_tm` 체결시간 (`HHMMSS`), `bid_tm` 호가시간, `dt` 일자.
- Auction: `exp_cntr_pric`, `exp_cntr_qty`.
- Size: `cap` 자본금, `fav` 액면가, `mac` 시가총액, `stkcnt` 주식수.
- Depth totals: `pri_sel_req` 우선매도잔량, `pri_buy_req` 우선매수잔량, `pri_sel_cnt`, `pri_buy_cnt`,
  `tot_sel_req`, `tot_buy_req`, `tot_sel_cnt`, `tot_buy_cnt`.
- ELW / derivatives leftovers (ignore): `prty`, `gear`, `pl_qutr`, `cap_support`, `elwexec_pric`,
  `cnvt_rt`, `elwexpr_dt`, `cntr_engg`, `cntr_pred_pre`, `theory_pric`, `innr_vltl`, `delta`, `gam`,
  `theta`, `vega`, `law`.

```json
{
  "atn_stk_infr": [
    {
      "stk_cd": "005930",
      "stk_nm": "삼성전자",
      "cur_prc": "+71800",
      "base_pric": "71200",
      "pred_pre": "+600",
      "pred_pre_sig": "2",
      "flu_rt": "+0.84",
      "trde_qty": "9263135",
      "trde_prica": "664512",
      "cntr_qty": "+12",
      "cntr_str": "104.21",
      "pred_trde_qty_pre": "-35.20",
      "sel_bid": "+71800",
      "buy_bid": "+71700",
      "upl_pric": "+92500",
      "lst_pric": "-49900",
      "open_pric": "+71400",
      "high_pric": "+72300",
      "low_pric": "+71300",
      "cntr_tm": "101530",
      "exp_cntr_pric": "0",
      "exp_cntr_qty": "0",
      "mac": "4250299",
      "tot_sel_req": "845120",
      "tot_buy_req": "912340"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H] for the list key and the price block, values illustrative, row abbreviated)

Use in our design: this is the efficient **batch quote** for the intraday loop — one call returns
last price, change, volume, best bid/ask and limit prices for the whole watch list + holdings,
instead of N calls to ka10001. It is also the REST fallback when the WebSocket is down.

---

## 9. Ranking TRs (path `/api/dostk/rkinfo`)

Common: `mrkt_tp` is `000` / `001` / `101`; `stex_tp` is `1` KRX / `2` NXT / `3` 통합 [R-H]; with `3`
the returned `stk_cd` can carry `_AL` [V-SIB k3] — normalise. Paging by headers; rows per page
UNKNOWN [G]. Rows are already sorted by the chosen criterion; rank = position (only ka10032 returns an
explicit rank). Prices `cur_prc` signed, `pred_pre` signed, `flu_rt` signed [R-H].
ka10027 is confirmed callable on mock (a mock call was throttled with `유량=1`) [V-SIB k6].

### 9.1 ka10027 전일대비등락률상위요청

List key: `pred_pre_flu_rt_upper` [R-H]

| Request field | Korean | Values | Evidence |
|---|---|---|---|
| `mrkt_tp` | 시장구분 | `000` 전체, `001` 코스피, `101` 코스닥 | [R-H] |
| `sort_tp` | 정렬구분 | `1` 상승률, `2` 상승폭, `3` 하락률, `4` 하락폭, `5` 보합 | [R-H] |
| `trde_qty_cnd` | 거래량조건 | `0000` 전체, `0010` 만주이상, `0050` 5만주이상, `0100` 10만주이상, `0150` 15만주이상, `0200` 20만주이상, `0300` 30만주이상, `0500` 50만주이상, `1000` 백만주이상 (4-char, zero-padded) | [R-H] |
| `stk_cnd` | 종목조건 | `0` 전체, `1` 관리종목제외, `3` 우선주제외, `4` 우선주+관리주제외, `5` 증100제외, `6` 증100만보기, `7` 증40만보기, `8` 증30만보기, `9` 증20만보기, `11` 정리매매종목제외, `12` 증50만보기, `13` 증60만보기, `14` ETF제외, `15` 스팩제외, `16` ETF+ETN제외 | [R-M] |
| `crd_cnd` | 신용조건 | `0` 전체, `1` 신용융자A군, `2` B군, `3` C군, `4` D군, `7` E군, `9` 신용융자전체 | [R-M] |
| `updown_incls` | 상하한포함 | `0` 불포함, `1` 포함 | [R-H] |
| `pric_cnd` | 가격조건 | `0` 전체, `1` 1천원미만, `2` 1천~2천원, `3` 2천~5천원, `4` 5천~1만원, `5` 1만원이상, `8` 1천원이상, `10` 1만원미만 | [R-M] |
| `trde_prica_cnd` | 거래대금조건 | `0` 전체, `3` 3천만원이상, `5` 5천만원이상, `10` 1억원이상, `30` 3억원이상, `50` 5억원이상, `100` 10억원이상, `300` 30억원이상, `500` 50억원이상, `1000` 100억원이상, `3000` 300억원이상, `5000` 500억원이상 | [R-M] |
| `stex_tp` | 거래소구분 | `1` KRX, `2` NXT, `3` 통합 | [R-H] |

All nine fields are required [R-M].

Row fields: `stk_cls` 종목분류, `stk_cd`, `stk_nm`, `cur_prc`, `pred_pre_sig`, `pred_pre`, `flu_rt`,
`sel_req` 매도잔량, `buy_req` 매수잔량, `now_trde_qty` 현재거래량, `cntr_str` 체결강도, `cnt` 횟수 [R-H for
the first eight, R-M for the rest].

```json
{
  "pred_pre_flu_rt_upper": [
    {
      "stk_cls": "0",
      "stk_cd": "005930",
      "stk_nm": "삼성전자",
      "cur_prc": "+74800",
      "pred_pre_sig": "1",
      "pred_pre": "+17200",
      "flu_rt": "+29.86",
      "sel_req": "207",
      "buy_req": "3820638",
      "now_trde_qty": "446203",
      "cntr_str": "346.54",
      "cnt": "4"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H]; values approximately as in the official sample, which uses 삼성전자 as a dummy name)

Request example for a sane momentum screen: `{"mrkt_tp":"000","sort_tp":"1","trde_qty_cnd":"0100","stk_cnd":"16","crd_cnd":"0","updown_incls":"0","pric_cnd":"8","trde_prica_cnd":"100","stex_tp":"1"}`
(values per the tables above, so [R-M]).

### 9.2 ka10030 당일거래량상위요청

List key: `tdy_trde_qty_upper` [R-H]

| Request field | Korean | Values | Evidence |
|---|---|---|---|
| `mrkt_tp` | 시장구분 | `000`, `001`, `101` | [R-H] |
| `sort_tp` | 정렬구분 | `1` 거래량, `2` 거래회전율, `3` 거래대금 | [R-H] |
| `mang_stk_incls` | 관리종목포함 | `0` 관리종목 포함, `1` 관리종목 미포함, `3` 우선주제외, `4` 관리종목+우선주제외, `5` 증100제외, `6` 증100만보기, `7` 증40만보기, `8` 증30만보기, `9` 증20만보기, `11` 정리매매종목제외, `12` 증50만보기, `13` 증60만보기, `14` ETF제외, `15` 스팩제외, `16` ETF+ETN제외 | [R-M] |
| `crd_tp` | 신용구분 | `0` 전체, `9` 신용융자전체, `1` A군, `2` B군, `3` C군, `4` D군, `8` 신용대주 | [R-M] |
| `trde_qty_tp` | 거래량구분 | `0` 전체, `5` 5천주이상, `10` 1만주이상, `50` 5만주이상, `100` 10만주이상, `200` 20만주이상, `300` 30만주이상, `500` 50만주이상, `1000` 백만주이상 | [R-M] |
| `pric_tp` | 가격구분 | `0` 전체, `1` 1천원미만, `2` 1천원이상, `3` 1천~2천원, `4` 2천~5천원, `5` 5천원이상, `6` 5천~1만원, `10` 1만원미만, `7` 1만원이상, `8` 5만원이상, `9` 10만원이상 | [R-M] |
| `trde_prica_tp` | 거래대금구분 | `0` 전체, `1` 1천만원이상, `3` 3천만원이상, `4` 5천만원이상, `10` 1억원이상, `30` 3억원이상, `50` 5억원이상, `100` 10억원이상, `300` 30억원이상, `500` 50억원이상, `1000` 100억원이상, `3000` 300억원이상, `5000` 500억원이상 | [R-M] |
| `mrkt_open_tp` | 장운영구분 | `0` 전체, `1` 장중, `2` 장전시간외, `3` 장후시간외 | [R-H] |
| `stex_tp` | 거래소구분 | `1`, `2`, `3` | [R-H] |

Note the inverted meaning of `mang_stk_incls` `0`/`1` between ka10030 (`0` = include) and ka10032
(`0` = exclude) as recalled [R-M] — probe before relying on it; safer to filter managed stocks
ourselves with ka10099 data.

Row fields: `stk_cd`, `stk_nm`, `cur_prc`, `pred_pre_sig`, `pred_pre`, `flu_rt`, `trde_qty`,
`pred_rt` 전일비, `trde_tern_rt` 거래회전율, `trde_amt` 거래금액 (note: `trde_amt`, not `trde_prica`, in
this TR), then per-session blocks `opmr_trde_qty` / `opmr_pred_rt` / `opmr_trde_rt` / `opmr_trde_amt`
(장중), `af_mkrt_trde_qty` / `af_mkrt_pred_rt` / `af_mkrt_trde_rt` / `af_mkrt_trde_amt` (장후),
`bf_mkrt_trde_qty` / `bf_mkrt_pred_rt` / `bf_mkrt_trde_rt` / `bf_mkrt_trde_amt` (장전)
[R-H for the head, R-M for the session blocks].

```json
{
  "tdy_trde_qty_upper": [
    {
      "stk_cd": "005930",
      "stk_nm": "삼성전자",
      "cur_prc": "-71700",
      "pred_pre_sig": "5",
      "pred_pre": "-100",
      "flu_rt": "-0.14",
      "trde_qty": "9263135",
      "pred_rt": "-35.20",
      "trde_tern_rt": "0.16",
      "trde_amt": "664512",
      "opmr_trde_qty": "9100120",
      "opmr_pred_rt": "-35.80",
      "opmr_trde_rt": "+0.15",
      "opmr_trde_amt": "652800",
      "af_mkrt_trde_qty": "0",
      "af_mkrt_pred_rt": "0.00",
      "af_mkrt_trde_rt": "0.00",
      "af_mkrt_trde_amt": "0",
      "bf_mkrt_trde_qty": "163015",
      "bf_mkrt_pred_rt": "+12.10",
      "bf_mkrt_trde_rt": "0.00",
      "bf_mkrt_trde_amt": "11712"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-M], values illustrative)

### 9.3 ka10032 거래대금상위요청

List key: `trde_prica_upper` [R-H]

| Request field | Korean | Values | Evidence |
|---|---|---|---|
| `mrkt_tp` | 시장구분 | `000`, `001`, `101` | [R-H] |
| `mang_stk_incls` | 관리종목포함 | `0` 관리종목 미포함, `1` 관리종목 포함 | [R-M] |
| `stex_tp` | 거래소구분 | `1`, `2`, `3` | [R-H] |

Row fields [R-H]: `stk_cd`, `now_rank` 현재순위, `pred_rank` 전일순위, `stk_nm`, `cur_prc`,
`pred_pre_sig`, `pred_pre`, `flu_rt`, `sel_bid` 매도호가, `buy_bid` 매수호가, `now_trde_qty` 현재거래량,
`pred_trde_qty` 전일거래량, `trde_prica` 거래대금 (백만원 [R-M]).

```json
{
  "trde_prica_upper": [
    {
      "stk_cd": "005930",
      "now_rank": "1",
      "pred_rank": "1",
      "stk_nm": "삼성전자",
      "cur_prc": "-71700",
      "pred_pre_sig": "5",
      "pred_pre": "-100",
      "flu_rt": "-0.14",
      "sel_bid": "-71700",
      "buy_bid": "-71600",
      "now_trde_qty": "9263135",
      "pred_trde_qty": "14295301",
      "trde_prica": "664512"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H], values illustrative)

This is the simplest liquidity screen (3 request fields) and the best first candidate for the
pre-market / intraday candidate list.

### 9.4 ka10023 거래량급증요청

List key: `trde_qty_sdnin` [R-H]

| Request field | Korean | Values | Evidence |
|---|---|---|---|
| `mrkt_tp` | 시장구분 | `000`, `001`, `101` | [R-H] |
| `sort_tp` | 정렬구분 | `1` 급증량, `2` 급증률, `3` 급감량, `4` 급감률 | [R-H] |
| `tm_tp` | 시간구분 | `1` 분, `2` 전일 | [R-H] |
| `trde_qty_tp` | 거래량구분 | `5` 5천주이상, `10` 만주이상, `50` 5만주이상, `100` 10만주이상, `200` 20만주이상, `300` 30만주이상, `500` 50만주이상, `1000` 백만주이상 | [R-M] |
| `tm` | 시간 | minutes, used when `tm_tp` = `1` (optional) | [R-M] |
| `stk_cnd` | 종목조건 | `0` 전체, `1` 관리종목제외, `3` 우선주제외, `4` 관리종목+우선주제외, `5` 증100제외, `6` 증100만보기, `7` 증40만보기, `8` 증30만보기, `9` 증20만보기, `11` 정리매매종목제외, `12` 증50만보기, `13` 증60만보기, `14` ETF제외, `15` 스팩제외, `17` ETN제외, `18` ETF+ETN제외, `20` ETF+ETN+스팩제외 | [R-M] |
| `pric_tp` | 가격구분 | `0` 전체, `2` 5만원이상, `5` 1만원이상, `6` 5천원이상, `8` 1천원이상, `9` 10만원이상 | [R-M] |
| `stex_tp` | 거래소구분 | `1`, `2`, `3` | [R-H] |

Row fields [R-H]: `stk_cd`, `stk_nm`, `cur_prc`, `pred_pre_sig`, `pred_pre`, `flu_rt`,
`prev_trde_qty` 이전거래량, `now_trde_qty` 현재거래량, `sdnin_qty` 급증량, `sdnin_rt` 급증률 (signed %).

```json
{
  "trde_qty_sdnin": [
    {
      "stk_cd": "005930",
      "stk_nm": "삼성전자",
      "cur_prc": "+71800",
      "pred_pre_sig": "2",
      "pred_pre": "+600",
      "flu_rt": "+0.84",
      "prev_trde_qty": "22532511",
      "now_trde_qty": "31103523",
      "sdnin_qty": "+8571012",
      "sdnin_rt": "+38.04"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H], values approximately as in the official sample)

### 9.5 Other ranking TRs on the same path (api-id and name only, [R-M])

ka10020 호가잔량상위, ka10021 호가잔량급증, ka10022 잔량율급증, ka10029 예상체결등락률상위,
ka10031 전일거래량상위, ka10033 신용비율상위, ka10034 외인기간별매매상위, ka10035 외인연속순매매상위,
ka10036 외인한도소진율증가상위, ka10037 외국계창구매매상위, ka10038 종목별증권사순위,
ka10039 증권사별매매상위, ka10040 당일주요거래원, ka10042 순매수거래원순위, ka10053 당일상위이탈원,
ka10062 동일순매매순위, ka10065 장중투자자별매매상위, ka10098 시간외단일가등락율순위,
ka90009 외국인기관매매상위. Field tables not recalled reliably: "needs the official spec".

---

## 10. Sector TRs (path `/api/dostk/sect`), investor flow, short selling

### 10.1 ka20001 업종현재가요청

Existence of ka20001..ka20006 as the sector-index family: [V-3P] (title of
https://algolab.co.kr/blog/kiwoom-rest-api-sector-index-ka20001-ka20006-2026 in the search results).
Everything else here is recall.

| Request field | Korean | Values | Evidence |
|---|---|---|---|
| `mrkt_tp` | 시장구분 | `0` 코스피, `1` 코스닥, `2` 코스피200 | [R-H] |
| `inds_cd` | 업종코드 | `001` 종합(KOSPI), `002` 대형주, `003` 중형주, `004` 소형주, `101` 종합(KOSDAQ), `201` KOSPI200, `302` KOSTAR, `701` KRX100; others from ka10101 | [R-H] |

Response (flat fields + one list):

| Field | Korean | Format | Evidence |
|---|---|---|---|
| `cur_prc` | 현재가 (index level) | signed **decimal** string, 2 places (`"-2394.49"`) | [R-H] |
| `pred_pre_sig` | 전일대비기호 | `1`..`5` | [R-H] |
| `pred_pre` | 전일대비 | signed decimal (`"-278.47"`) | [R-H] |
| `flu_rt` | 등락률 | signed % | [R-H] |
| `trde_qty` | 거래량 | unit 천주 | name [R-H]; unit [R-L] |
| `trde_prica` | 거래대금 | unit 백만원 | name [R-H]; unit [R-L] |
| `trde_frmatn_stk_num` | 거래형성종목수 | | [R-M] |
| `trde_frmatn_rt` | 거래형성비율 | | [R-M] |
| `open_pric`, `high_pric`, `low_pric` | 시가, 고가, 저가 | signed decimals | [R-H] |
| `upl` | 상한 (number of limit-up stocks) | | [R-H] |
| `rising` | 상승 (advancers) | | [R-H] |
| `stdns` | 보합 (unchanged) | | [R-H] |
| `fall` | 하락 (decliners) | | [R-H] |
| `lst` | 하한 (limit-down count) | | [R-H] |
| `52wk_hgst_pric`, `52wk_hgst_pric_dt`, `52wk_hgst_pric_pre_rt` | 52주 최고가 / 일 / 대비율 | digit-leading keys | [R-M] |
| `52wk_lwst_pric`, `52wk_lwst_pric_dt`, `52wk_lwst_pric_pre_rt` | 52주 최저가 / 일 / 대비율 | | [R-M] |
| `inds_cur_prc_tm` | LIST 업종현재가_시간별 | rows: `tm_n` (`HHMMSS`), `cur_prc_n`, `pred_pre_sig_n`, `pred_pre_n`, `flu_rt_n`, `trde_qty_n`, `acc_trde_qty_n` (yes, a literal `_n` suffix) | [R-M] |

```json
{
  "cur_prc": "-2394.49",
  "pred_pre_sig": "5",
  "pred_pre": "-278.47",
  "flu_rt": "-10.42",
  "trde_qty": "890",
  "trde_prica": "41867",
  "trde_frmatn_stk_num": "330",
  "trde_frmatn_rt": "+34.38",
  "open_pric": "-2669.53",
  "high_pric": "-2669.53",
  "low_pric": "-2375.21",
  "upl": "0",
  "rising": "17",
  "stdns": "183",
  "fall": "130",
  "lst": "3",
  "52wk_hgst_pric": "+3001.91",
  "52wk_hgst_pric_dt": "20241004",
  "52wk_hgst_pric_pre_rt": "-20.23",
  "52wk_lwst_pric": "-1608.07",
  "52wk_lwst_pric_dt": "20241031",
  "52wk_lwst_pric_pre_rt": "+48.90",
  "inds_cur_prc_tm": [
    {
      "tm_n": "143000",
      "cur_prc_n": "-2394.49",
      "pred_pre_sig_n": "5",
      "pred_pre_n": "-278.47",
      "flu_rt_n": "-10.42",
      "trde_qty_n": "14",
      "acc_trde_qty_n": "890"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-M]; values approximately as in the official sample, which is obviously mock-server data)

Use: market regime input (KOSPI `001`, KOSDAQ `101`: level, change %, advancers / decliners breadth
`rising` / `fall` / `upl` / `lst`) for the pre-market and intraday prompts. Two calls.

### 10.2 ka20003 전업종지수요청

| Request field | Values | Evidence |
|---|---|---|
| `inds_cd` | `001` 종합(KOSPI) -> all KOSPI sector indices; `101` 종합(KOSDAQ) -> all KOSDAQ sector indices | [R-H] |

List key `all_inds_idex` [R-H]. Row fields: `stk_cd` (here = sector code), `stk_nm` (sector name),
`cur_prc` (signed decimal), `pre_sig` (note: `pre_sig`, not `pred_pre_sig`), `pred_pre`, `flu_rt`,
`trde_qty`, `wght` 비중, `trde_prica`, `upl`, `rising`, `stdns`, `fall`, `lst`, `flo_stk_num` 상장종목수
[R-H for the head, R-M for the tail].

```json
{
  "all_inds_idex": [
    {
      "stk_cd": "001",
      "stk_nm": "종합(KOSPI)",
      "cur_prc": "-2393.33",
      "pre_sig": "5",
      "pred_pre": "-279.63",
      "flu_rt": "-10.46",
      "trde_qty": "993",
      "wght": "",
      "trde_prica": "46494",
      "upl": "0",
      "rising": "17",
      "stdns": "184",
      "fall": "129",
      "lst": "4",
      "flo_stk_num": "960"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H], values approximate)

Use: sector-rotation table in one call per market.

### 10.3 Other sector TRs (names and list keys, [R-M] unless noted)

| api-id | Name | Path | Request | List key |
|---|---|---|---|---|
| ka20002 | 업종별주가요청 (member stocks of a sector) | `/api/dostk/sect` | `mrkt_tp`, `inds_cd`, `stex_tp` (1/2/3) | `inds_stkpc`: `stk_cd`, `stk_nm`, `cur_prc`, `pred_pre_sig`, `pred_pre`, `flu_rt`, `now_trde_qty`, `sel_bid`, `buy_bid`, `open_pric`, `high_pric`, `low_pric` |
| ka20009 | 업종현재가일별요청 | `/api/dostk/sect` | `mrkt_tp`, `inds_cd` | `inds_cur_prc_daly_rept`: `dt_n`, `cur_prc_n`, `pred_pre_sig_n`, `pred_pre_n`, `flu_rt_n`, `acc_trde_qty_n` |
| ka10010 | 업종프로그램요청 | `/api/dostk/sect` | `stk_cd` | flat |
| ka10051 | 업종별투자자순매수요청 | `/api/dostk/sect` | `mrkt_tp`, `amt_qty_tp`, `base_dt`, `stex_tp` | `inds_netprps` |
| ka20004 | 업종틱차트 | `/api/dostk/chart` | `inds_cd`, `tic_scope` | `inds_tic_chart_qry` |
| ka20005 | 업종분봉차트 | `/api/dostk/chart` | `inds_cd`, `tic_scope` | `inds_min_pole_qry` |
| ka20006 | 업종일봉차트 | `/api/dostk/chart` | `inds_cd`, `base_dt` | `inds_dt_pole_qry` |
| ka20007 | 업종주봉차트 | `/api/dostk/chart` | `inds_cd`, `base_dt` | `inds_stk_pole_qry` |
| ka20008 | 업종월봉차트 | `/api/dostk/chart` | `inds_cd`, `base_dt` | `inds_mth_pole_qry` |
| ka20019 | 업종년봉차트 | `/api/dostk/chart` | `inds_cd`, `base_dt` | `inds_yr_pole_qry` |

ka20005/ka20006/ka20007 are confirmed to exist as quote/chart TRs under the 3/s cap [V-SIB k6].

**Index scaling trap [R-L]**: in sector CHART rows (ka20004..ka20008) I recall the index level coming
as an integer scaled by 100 (e.g. `"252127"` for 2521.27), while ka20001/ka20003 return a decimal
string. If the dashboard plots index charts, detect it: if no `.` in the value and value > 100000 for
KOSPI, divide by 100 — but confirm with a fixture first.

### 10.4 ka10059 종목별투자자기관별요청

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10059`, `/api/dostk/stkinfo` | [R-H] |
| List key | `stk_invsr_orgn` | [R-H] |
| Paging | headers; rows newest first from `dt` backwards | [R-M] |

Request body:

| Field | Korean | Req | Values | Evidence |
|---|---|---|---|---|
| `dt` | 일자 | Y | `YYYYMMDD` | [R-H] |
| `stk_cd` | 종목코드 | Y | | [R-H] |
| `amt_qty_tp` | 금액수량구분 | Y | `1` 금액, `2` 수량 | [R-H] |
| `trde_tp` | 매매구분 | Y | `0` 순매수, `1` 매수, `2` 매도 | [R-H] |
| `unit_tp` | 단위구분 | Y | `1000` 천주, `1` 단주 | [R-H] |

Row fields:

| Field | Korean | Evidence |
|---|---|---|
| `dt` | 일자 | [R-H] |
| `cur_prc` | 현재가 (that day's close), signed | [R-H] |
| `pre_sig` | 대비기호 | [R-H] |
| `pred_pre` | 전일대비, signed | [R-H] |
| `flu_rt` | 등락율 — **recalled as an integer with two implied decimals in this TR** (`"+698"` = +6.98 %) | [R-L] |
| `acc_trde_qty` | 누적거래량 | [R-H] |
| `acc_trde_prica` | 누적거래대금 (백만원) | [R-H]; unit [R-M] |
| `ind_invsr` | 개인투자자 | [R-H] |
| `frgnr_invsr` | 외국인투자자 | [R-H] |
| `orgn` | 기관계 | [R-H] |
| `fnnc_invt` | 금융투자 | [R-H] |
| `insrnc` | 보험 | [R-H] |
| `invtrt` | 투신 | [R-H] |
| `etc_fnnc` | 기타금융 | [R-H] |
| `bank` | 은행 | [R-H] |
| `penfnd_etc` | 연기금등 | [R-H] |
| `samo_fund` | 사모펀드 | [R-H] |
| `natn` | 국가 | [R-H] |
| `etc_corp` | 기타법인 | [R-H] |
| `natfor` | 내외국인 | [R-H] |

Investor columns are signed net values when `trde_tp = "0"`; unit follows `amt_qty_tp` and
`unit_tp` (금액 = 백만원 [R-M]).

```json
{
  "stk_invsr_orgn": [
    {
      "dt": "20241107",
      "cur_prc": "+61300",
      "pre_sig": "2",
      "pred_pre": "+4000",
      "flu_rt": "+698",
      "acc_trde_qty": "1105968",
      "acc_trde_prica": "64215",
      "ind_invsr": "1584",
      "frgnr_invsr": "-61779",
      "orgn": "60195",
      "fnnc_invt": "25514",
      "insrnc": "0",
      "invtrt": "0",
      "etc_fnnc": "34619",
      "bank": "4",
      "penfnd_etc": "-1",
      "samo_fund": "58",
      "natn": "0",
      "etc_corp": "0",
      "natfor": "1"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H]; values approximately as in the official sample)

Related: ka10060 종목별투자자기관별차트요청 (existence [V-3P] via result title
https://algolab.co.kr/blog/kiwoom-rest-api-investor-chart-ka10060-2026 ; on path `/api/dostk/chart`,
list `stk_invsr_orgn_chart`, same investor columns [R-M]); ka10061 종목별투자자기관별합계요청
(`strt_dt`, `end_dt`, list `stk_invsr_orgn_tot`) [R-M]; ka10058 투자자별일별매매종목요청;
ka10063 장중투자자별매매요청; ka10066 장마감후투자자별매매요청 (ka10060 and ka10066 are in the 3/s
quote-TR group [V-SIB k6]).

Data-timing caveat [R-M]: intraday investor breakdown is provisional (잠정) and published a few times
a day; confirmed per-investor data for day D is complete only after the close. Use D-1 and earlier
as features in the pre-market loop; treat same-day values as noisy.

### 10.5 ka10008 주식외국인종목별매매동향

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10008`, `/api/dostk/frgnistt` | [R-H] |
| Request | `stk_cd` (Y) | [R-H] |
| List key | `stk_frgnr` | [R-H] |

Row fields [R-H]: `dt` 일자, `close_pric` 종가 (signed), `pred_pre` 전일대비, `trde_qty` 거래량,
`chg_qty` 변동수량 (foreign net change in shares, signed), `poss_stkcnt` 보유주식수, `wght` 비중 (%),
`gain_pos_stkcnt` 취득가능주식수, `frgnr_limit` 외국인한도, `frgnr_limit_irds` 외국인한도증감,
`limit_exh_rt` 한도소진률 (%).

```json
{
  "stk_frgnr": [
    {
      "dt": "20241105",
      "close_pric": "135300",
      "pred_pre": "0",
      "trde_qty": "0",
      "chg_qty": "0",
      "poss_stkcnt": "6663509",
      "wght": "+26.10",
      "gain_pos_stkcnt": "18863197",
      "frgnr_limit": "25526706",
      "frgnr_limit_irds": "0",
      "limit_exh_rt": "+26.10"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H]; values approximately as in the official sample)

Related: ka10009 주식기관요청 (`/api/dostk/frgnistt`, request `stk_cd`, flat response `date`,
`close_pric`, `pre`, `orgn_dt_acc` 기관기간누적, `orgn_daly_nettrde` 기관일별순매매,
`frgnr_daly_nettrde` 외국인일별순매매, `frgnr_qota_rt` 외국인지분율) [R-M].

### 10.6 ka10131 기관외국인연속매매현황요청

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10131`, `/api/dostk/frgnistt` | [R-H] |
| List key | `orgn_frgnr_cont_trde_prst` | [R-H] |

Request body:

| Field | Korean | Req | Values | Evidence |
|---|---|---|---|---|
| `dt` | 기간 | Y | `1` 최근일, `3` 3일, `5` 5일, `10` 10일, `20` 20일, `120` 120일, `0` 시작일자/종료일자로 조회 (this `dt` is a PERIOD code, not a date) | [R-H] |
| `strt_dt` | 시작일자 | N | `YYYYMMDD`, used with `dt` = `0` | [R-H] |
| `end_dt` | 종료일자 | N | `YYYYMMDD` | [R-H] |
| `mrkt_tp` | 장구분 | Y | `001` 코스피, `101` 코스닥 | [R-H] |
| `netslmt_tp` | 순매도수구분 | Y | `2` 순매수 (fixed value) | [R-H] |
| `stk_inds_tp` | 종목업종구분 | Y | `0` 종목(주식), `1` 업종 | [R-H] |
| `amt_qty_tp` | 금액수량구분 | Y | `0` 금액, `1` 수량 (**different codes from ka10059**, where it is `1`/`2`) | [R-H] |
| `stex_tp` | 거래소구분 | Y | `1` KRX, `2` NXT, `3` 통합 | [R-H] |

Row fields [R-M]: `rank` 순위, `stk_cd`, `stk_nm`, `prid_stkpc_flu_rt` 기간중주가등락률,
`orgn_nettrde_amt` 기관순매매금액, `orgn_nettrde_qty` 기관순매매량, `orgn_cont_netprps_dys`
기관계연속순매수일수, `orgn_cont_netprps_qty`, `orgn_cont_netprps_amt`, `frgnr_nettrde_qty`,
`frgnr_nettrde_amt`, `frgnr_cont_netprps_dys` 외국인연속순매수일수, `frgnr_cont_netprps_qty`,
`frgnr_cont_netprps_amt`, `nettrde_qty` 순매매량, `nettrde_amt` 순매매액, `tot_cont_netprps_dys`
합계연속순매수일수, `tot_cont_nettrde_qty`, `tot_cont_netprps_amt`.

```json
{
  "orgn_frgnr_cont_trde_prst": [
    {
      "rank": "1",
      "stk_cd": "005930",
      "stk_nm": "삼성전자",
      "prid_stkpc_flu_rt": "-5.80",
      "orgn_nettrde_amt": "+48",
      "orgn_nettrde_qty": "+173",
      "orgn_cont_netprps_dys": "+1",
      "orgn_cont_netprps_qty": "+173",
      "orgn_cont_netprps_amt": "+48",
      "frgnr_nettrde_qty": "+0",
      "frgnr_nettrde_amt": "+0",
      "frgnr_cont_netprps_dys": "+1",
      "frgnr_cont_netprps_qty": "+1",
      "frgnr_cont_netprps_amt": "+0",
      "nettrde_qty": "+173",
      "nettrde_amt": "+48",
      "tot_cont_netprps_dys": "+2",
      "tot_cont_nettrde_qty": "+174",
      "tot_cont_netprps_amt": "+48"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-M]; values approximately as in the official sample — note `"+0"`)

Use: a ready-made "institutions and foreigners both buying N days in a row" screen for the
pre-market candidate list (2 calls: KOSPI + KOSDAQ).

### 10.7 ka10014 공매도추이요청

| Item | Value | Evidence |
|---|---|---|
| api-id / path | `ka10014`, `/api/dostk/shsa` | [R-H] |
| List key | `shrts_trnsn` | [R-H] |
| Paging | headers | [R-M] |

Request body:

| Field | Korean | Req | Values | Evidence |
|---|---|---|---|---|
| `stk_cd` | 종목코드 | Y | | [R-H] |
| `tm_tp` | 시간구분 | N | `0` 시작일, `1` 기간 | [R-H] |
| `strt_dt` | 시작일자 | Y | `YYYYMMDD` | [R-H] |
| `end_dt` | 종료일자 | Y | `YYYYMMDD` | [R-H] |

Row fields [R-H]:

| Field | Korean | Notes |
|---|---|---|
| `dt` | 일자 | `YYYYMMDD` |
| `close_pric` | 종가 | signed |
| `pred_pre_sig` | 전일대비기호 | `1`..`5` |
| `pred_pre` | 전일대비 | signed |
| `flu_rt` | 등락율 | signed % |
| `trde_qty` | 거래량 | |
| `shrts_qty` | 공매도량 | shares sold short that day |
| `ovr_shrts_qty` | 누적공매도량 | sum of `shrts_qty` over the requested period (not outstanding short interest) |
| `trde_wght` | 매매비중 | short volume / total volume, % |
| `shrts_trde_prica` | 공매도거래대금 | unit unconfirmed (천원 or 백만원) [R-L] |
| `shrts_avg_pric` | 공매도평균가 | |

```json
{
  "shrts_trnsn": [
    {
      "dt": "20250519",
      "close_pric": "-55800",
      "pred_pre_sig": "5",
      "pred_pre": "-1000",
      "flu_rt": "-1.76",
      "trde_qty": "9802105",
      "shrts_qty": "841407",
      "ovr_shrts_qty": "6424755",
      "trde_wght": "+8.58",
      "shrts_trde_prica": "46985302",
      "shrts_avg_pric": "55841"
    }
  ],
  "return_code": 0,
  "return_msg": "정상적으로 처리되었습니다"
}
```
(shape [R-H]; values approximately as in the official sample. Check: 841,407 x 55,841 = about 46.99
billion KRW, so `shrts_trde_prica` = 46,985,302 would be in **천원** in that sample. The sample values
themselves are approximate recall, so this is a weak hint, not proof; the unit stays an open question.)

Data-timing caveat [R-M]: KRX short-selling statistics for day D are published after the close;
same-day rows are absent or zero during the session.

---

## 11. Which fields are sign-prefixed (consolidated)

Legend: S = carries `+`/`-` prefix; U = unsigned; D = decimal string.

| TR | Price fields | Change / rate fields | Quantity / amount fields | Evidence |
|---|---|---|---|---|
| ka10001 | `cur_prc`, `open_pric`, `high_pric`, `low_pric`, `upl_pric`, `lst_pric`, `oyr_hgst`, `oyr_lwst`, `250hgst`, `250lwst`, `exp_cntr_pric`: **S**; `base_pric`, `repl_pric`: U | `pred_pre`, `flu_rt`, `trde_pre`, `crd_rt`, `250*_pre_rt`: S | `trde_qty`: U | [R-H] |
| ka10004 | all bid / ask prices: S (expected) | `*_req_pre`, `*_jub_pre`: S | `*_req`: U | [R-L] |
| ka10086 | `open_pric`, `high_pric`, `low_pric`, `close_pric`: **S** | `pred_rt`, `flu_rt`: S | `ind`, `orgn`, `for_qty`, `for_netprps`, `orgn_netprps`, `ind_netprps`: S, **can be double-signed (`--714`)**; `trde_qty`, `amt_mn`: U | [R-H] |
| ka10081 / 82 / 83 / 94 (day/week/month/year) | `cur_prc`, `open_pric`, `high_pric`, `low_pric`: **U** | `pred_pre`, `trde_tern_rt`: S | `trde_qty`, `trde_prica`: U | unsigned price + signed change [V-SIB k1 production record]; rest [R-H] |
| ka10080 (minute), ka10079 (tick) | `cur_prc`, `open_pric`, `high_pric`, `low_pric`: **S** (vs previous day's close) | `pred_pre`: S | `trde_qty`, `acc_trde_qty`: U | [R-H]; that daily and minute differ is consistent with the [V-3P] note that a blog tabulates the difference |
| ka10095 | `cur_prc`, bid / ask, OHLC, limits: S | `pred_pre`, `flu_rt`: S | `trde_qty`: U; `cntr_qty`: S (side of last trade) | [R-M] |
| ka10027 / ka10030 / ka10032 / ka10023 | `cur_prc`, `sel_bid`, `buy_bid`: S | `pred_pre`, `flu_rt`, `sdnin_rt`: S | `sdnin_qty`: S; other volumes U | [R-H] |
| ka20001 / ka20003 | index `cur_prc`, OHLC: S + D | `pred_pre` (D), `flu_rt`: S | U | [R-H] |
| ka10059 | `cur_prc`: S | `pred_pre`, `flu_rt`: S | investor columns: S when negative, often bare when positive | [R-H] |
| ka10008 | `close_pric`: S or U (sample shows unsigned) | `pred_pre`, `wght`, `limit_exh_rt`: S | `chg_qty`: S | [R-M] |
| ka10131 | – | all rates: S | all net columns: S, including `"+0"` | [R-M] |
| ka10014 | `close_pric`: S | `pred_pre`, `flu_rt`, `trde_wght`: S | U | [R-H] |
| ka10099 / ka10100 | `lastPrice`: U, zero-padded | – | `listCount`: U, zero-padded | [R-H] |

Parsing policy (one helper pair, used everywhere):

```python
import re
from decimal import Decimal

_NUM = re.compile(r"^([+-]*)([0-9][0-9,]*(?:\.[0-9]+)?)$")

def kw_decimal(raw: str | None) -> Decimal | None:
    """Signed numeric value. '' / None / unparsable -> None. Handles '+600', '--714', '+0', '00071800', '1,234'."""
    if raw is None:
        return None
    t = raw.strip()
    if t == "":
        return None
    m = _NUM.match(t)
    if not m:
        return None                      # caller logs the raw value
    negative = "-" in m.group(1)         # '--714' and '-714' are both negative
    v = Decimal(m.group(2).replace(",", ""))
    return -v if negative else v

def kw_price(raw: str | None) -> Decimal | None:
    """Price: the sign is a direction marker, never a negative price. 0 -> None (no quote)."""
    v = kw_decimal(raw)
    if v is None:
        return None
    v = abs(v)
    return v if v != 0 else None
```

Rule: `kw_price` for every field in the "Price fields" column, `kw_decimal` for everything else.
Direction always comes from `pred_pre_sig` / `pre_sig` or the sign of `pred_pre`, never from the sign
of a price. `"--714"` is treated as negative here on the assumption that it is "display minus +
numeric minus" [G] — the alternative reading (double negative = positive) is implausible but must be
checked against a day with known net selling.

---

## 12. Rate limits relevant to these TRs (all from sibling note k6, [V-SIB])

| Environment | TRs | Limit |
|---|---|---|
| mock (`mockapi.kiwoom.com`) | every TR | 1 call / s **per TR** |
| prod | about 50 quote / chart TRs incl. `ka10004`, `ka10080`, `ka10081`, `ka10082`, `ka10083`, `ka10086`, `ka10094`, `ka10060`, `ka10066`, `ka20005`, `ka20006`, `ka20007` | 3 / s per TR since 2026-12-09 ("temporary", no restore date) |
| prod | `ka10099` and "other" query TRs (stock info, rankings) | 5 / s per TR (as of mid-Nov 2026) |

Whether `ka10001`, `ka10095`, the ranking TRs, sector TRs (`ka20001`, `ka20003`), `ka10059`,
`ka10008`, `ka10131`, `ka10014` are inside the 3/s group is UNKNOWN (the notice's TR list was not
quoted in full). Configure them at 3/s until the 1700 message (`유량=N`) says otherwise; the limiter
should learn `N` from that message.

Call-budget consequence for the intraday loop on mock (1/s per TR): 20 watch-list symbols via
ka10001 = 20 s; via one ka10095 call = 1 s. Daily bars for a 200-symbol universe via ka10081 = 200 s
on mock, about 70 s on prod at 3/s. Do history refresh in the pre-market loop, not intraday.

---

## 13. Recommended TR set for the agent (derived, [G])

| Loop | Need | TR(s) | Calls |
|---|---|---|---|
| Pre-market (08:00–08:50) | instrument master + tradability flags | ka10099 (`mrkt_tp` 0, 10; paged) | ~2 x pages |
| Pre-market | market regime | ka20001 (`001`, `101`) or ka20003 | 2 |
| Pre-market | candidate screens (previous-day basis) | ka10032, ka10027, ka10131 | ~6 |
| Pre-market | daily history for candidates + holdings | ka10081 (`upd_stkpc_tp` 1) | 1 per symbol |
| Pre-market | flows | ka10086 (`indc_tp` 0) or ka10059; ka10014 for short selling | 1–2 per symbol |
| Intraday (5-min cycle) | batch snapshot of watch list + holdings | ka10095 | 1 per <= 50 codes |
| Intraday | intraday bars for decision context | ka10080 (`tic_scope` 5) | 1 per symbol under review |
| Intraday | live price / book monitoring | WebSocket `0B`, `0D` (see k5) | – |
| Intraday | pre-order check: limits, halt flags, book | ka10001 (`upl_pric`, `lst_pric`), ka10100, ka10004 | 3 per order |
| Intraday | movers | ka10023, ka10030 | 2 per cycle |
| Close (15:40+) | final daily bar, flows | ka10081, ka10086 | 1–2 per symbol |

Not needed: ka10005, ka10006, ka10007, ka10079, ka10082, ka10083 (resample locally).

---

## 14. Fixture / probe checklist (run once on mock, then once on prod read-only)

For each line: send the request, save status, response headers (`cont-yn`, `next-key`, `api-id`) and
the raw body to `fixtures/kiwoom/<api-id>__<case>.json`; then diff the key set against this file.

1. `ka10001 {"stk_cd":"005930"}` — confirm 45 keys, signs on `cur_prc` / `upl_pric` / `lst_pric`, units of `mac` / `flo_stk`.
2. `ka10004 {"stk_cd":"005930"}` — confirm `fpr` / `Nth` key spellings, price signs, off-hours zeros.
3. `ka10081 {"stk_cd":"005930","base_dt":"<today>","upd_stkpc_tp":"1"}` — rows per page, `cont-yn`, today's partial row, unsigned prices; second page via `next-key`.
4. `ka10080 {"stk_cd":"005930","tic_scope":"1","upd_stkpc_tp":"1"}` — rows per page, `cntr_tm` start-vs-end labelling (compare with wall clock), signs, presence of `acc_trde_qty`; then retry with an extra `"base_dt"` to see whether it is accepted or ignored.
5. `ka10086 {"stk_cd":"005930","qry_dt":"<today>","indc_tp":"0"}` — `--` double signs, list key `daly_stkpc`.
6. `ka10099 {"mrkt_tp":"0"}` and `{"mrkt_tp":"10"}` — page size, zero padding, `state` separator, whether ETFs are included, `nxtEnable` values.
7. `ka10100 {"stk_cd":"005930"}`.
8. `ka10095 {"stk_cd":"005930|000660"}`, then 50 and 100 codes — max codes, 6-digit `cntr_tm`.
9. `ka10032 {"mrkt_tp":"000","mang_stk_incls":"0","stex_tp":"1"}` — path `/api/dostk/rkinfo`, list key, rows per page, `trde_prica` unit; on prod repeat with `stex_tp":"3"` and look for `_AL`.
10. `ka10027`, `ka10030`, `ka10023` with the example bodies in section 9 — which request fields are truly required (error 1511/1517-style "필수 입력 값" messages name the missing field).
11. `ka20001 {"mrkt_tp":"0","inds_cd":"001"}`, `ka20003 {"inds_cd":"001"}` — path `/api/dostk/sect`, decimal index strings.
12. `ka10059 {"dt":"<prev trading day>","stk_cd":"005930","amt_qty_tp":"2","trde_tp":"0","unit_tp":"1"}` — `flu_rt` scaling.
13. `ka10008 {"stk_cd":"005930"}`, `ka10131 {"dt":"5","strt_dt":"","end_dt":"","mrkt_tp":"001","netslmt_tp":"2","stk_inds_tp":"0","amt_qty_tp":"0","stex_tp":"1"}` — path `/api/dostk/frgnistt`.
14. `ka10014 {"stk_cd":"005930","tm_tp":"1","strt_dt":"<D-30>","end_dt":"<D-1>"}` — path `/api/dostk/shsa`, unit of `shrts_trde_prica`.
15. For each TR, one deliberately wrong path to confirm the 1504 behaviour, and one unknown code to capture the 1902 shape.

---

## 15. Open questions (each needs the official spec or a live probe)

1. **Everything tagged [R-M], [R-L] or [G] above.** In particular the exact spelling of every field
   in ka10004, ka10007, ka10095, ka10030 session blocks, ka10131 rows — needs the official spec.
2. Path names `/api/dostk/rkinfo`, `/api/dostk/sect`, `/api/dostk/frgnistt`, `/api/dostk/shsa` — recall only.
3. Rows per page for ka10081 / ka10080 / ka10079 / ka10086 / ka10099 / ranking TRs; maximum history
   depth reachable by continuation for minute bars.
4. ka10080: does a `base_dt` request field exist in the current spec? Is `cntr_tm` the bar start or
   end? Is the newest row a forming bar? Are NXT pre/after-market bars included for `_NX` / `_AL`?
5. Current response tail of ka10079/ka10080/ka10081 (`pred_pre`, `pred_pre_sig`, `trde_tern_rt`,
   `acc_trde_qty`) vs the older tail (`upd_stkpc_tp`, `upd_rt`, `bic_inds_tp`, `sm_inds_tp`,
   `stk_infr`, `upd_stkpc_event`, `pred_close_pric`).
6. Exact sign behaviour per TR (section 11); the daily-vs-minute comparison table reported to exist
   on the algolab chart post was not seen.
7. Meaning of the double sign `--714` in ka10086 and whether it still occurs.
8. Units: ka10001 `mac` / `cap` / `flo_stk` / `dstr_stk` / `sale_amt`; `trde_prica` outside ka10081;
   ka20001 `trde_qty` / `trde_prica`; ka10014 `shrts_trde_prica`; ka10059 `flu_rt` scaling;
   sector CHART index scaling (x100?).
9. ka10005: how the period (day / week / month / hour / minute) is selected, if at all.
10. ka10095: maximum number of `|`-joined codes; behaviour when one code is invalid.
11. ka10099: does `mrkt_tp` `0` include ETF / ETN / preferred / REIT / SPAC rows; `state` separator
    and vocabulary; `orderWarning` and `auditInfo` vocabularies; `nxtEnable` values other than `Y`.
12. Ranking TRs: full allowed-value lists of `stk_cnd`, `crd_cnd`, `pric_cnd`, `trde_prica_cnd`,
    `mang_stk_incls`, `trde_qty_tp`, `pric_tp`; which request fields are optional; whether an
    explicit rank is returned; intraday update latency.
13. Which of these TRs are supported on mock (only ka10027 has indirect evidence), and whether mock
    data is realistic enough for strategy tests (official samples for sector TRs look synthetic).
14. Which of these TRs fall in the temporary 3/s group vs 5/s.
15. Whether a successful empty result is `[]`, a missing list key, all-empty rows, or a non-zero
    `return_code` ("조회할 자료가 없습니다"-style) per TR.
16. Availability / timing of same-day investor-flow (ka10059, ka10086) and short-selling (ka10014) data.

## 16. Sources

Searched this session by this agent (1 successful query, 4 refused by the shared budget):

- Query: "키움 REST API ka10081 주식일봉차트조회요청 stk_dt_pole_chart_qry base_dt upd_stkpc_tp cur_prc trde_qty".
  Answer summary read (not the pages). Result URLs returned:
  - https://algolab.co.kr/blog/kiwoom-rest-api-chart-daily-minute-tick-2026 (main basis of the summary)
  - https://algolab.co.kr/blog/kiwoom-rest-api-sector-index-ka20001-ka20006-2026 (title only)
  - https://algolab.co.kr/blog/kiwoom-rest-api-investor-chart-ka10060-2026 (title only)
  - https://algolab.co.kr/blog/kiwoom-openapi-plus-to-rest-migration-2026 (title only)
  - https://glama.ai/mcp/servers/kwonsw812/kiwoom-mcp/tools/get_stock_chart (title only)
  - https://www.hankyung.com/article/202607215879P , https://www.fnnews.com/news/202607210926083897 (news on the official CLI; title only)
  - other results concerned the old OpenAPI+ or a different broker and were not used.
  The summary itself stated that the official Kiwoom spec text was not found and recommended
  checking the portal or the official CLI's spec search.
- Sibling notes used as [V-SIB]: `docs/research/k1_auth_protocol.md`,
  `docs/research/k3_orders.md`,
  `docs/research/k4_account.md`,
  `docs/research/k6_limits_errors_gotchas.md`,
  `docs/research/m1_krx_market_rules.md`.

Not consulted (boundary / blocked): the official Kiwoom REST API guide pages, the official
Kiwoom-Securities repository, any wrapper package or repository. All field tables other than the
[V-3P] / [V-SIB] items are the researcher's memory of the official guide and its samples.

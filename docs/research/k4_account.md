# k4_account — Kiwoom REST API account TRs (국내주식 > 계좌)

Research date: 2026-12-22 (KST). Author: research sub-agent k4_account.

## 0. READ THIS FIRST — evidence quality

- Direct fetch of `openapi.kiwoom.com` / `api.kiwoom.com` is blocked in this sandbox, so the official field tables could NOT be read.
- WebSearch worked for 12 queries, then the shared per-turn search budget (200 calls across all agents) ran out. 4 further queries (rate-limit notice detail, kt00005 fields, official GitHub issue #6, Java "pitfalls" repo) were refused. No search-engine workaround was attempted (not permitted).
- Consequence: **most field-level tables below are RECALL** (my memory of the official guide as of roughly mid-2025 to early 2026), not verified this session. Every section is tagged:
  - **[V]** VERIFIED this session = stated in a search-result summary; URL cited. Note these are search summaries of third-party pages (GitHub repos/issues, a blog, a Scribd copy of the official guide), not the official page itself.
  - **[R]** RECALL = from memory. Field names are usually right, but individual names/spelling/allowed values may be off or may have changed.
  - **[G]** GUESS / inference.
- **Mandatory mitigation for implementers**: treat every schema below as provisional. Build a one-shot "contract probe" (section 9) that calls each TR once against `mockapi.kiwoom.com`, stores raw JSON, and diffs the keys against the Pydantic models before live trading. Parse tolerantly (`extra="allow"`, optional fields, string->Decimal helper).

Sources actually surfaced this session (all via WebSearch summaries):

| Tag | URL | What it is |
|---|---|---|
| S1 | https://www.scribd.com/document/985843361/%ED%82%A4%EC%9B%80-REST-API-%EB%AC%B8%EC%84%9C | Scribd copy of the official "키움 REST API 문서" (text partly garbled) |
| S2 | https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=15 | Official guide index (only TR list visible in snippet) |
| S3 | https://github.com/unohee/pykiwoom-rest/blob/master/docs/KIWOOM_API_REFERENCE.md | 3rd-party reference index of TRs |
| S4 | https://pkg.go.dev/github.com/smallfish06/krsec/pkg/kiwoom/specs | Go structs generated from Kiwoom doc snapshots |
| S5 | https://pkg.go.dev/github.com/suapapa/go_kioom and https://github.com/suapapa/go_kioom (+ PR https://github.com/suapapa/go_kioom/pull/1) | Go wrapper, based on `_ref/kiwoom-rest-api-spec.json` |
| S6 | https://hyundonghwang.github.io/2026/03/11/%ED%82%A4%EC%9B%80%EC%A6%9D%EA%B6%8C-rest-api-%ED%88%AC%EC%9E%90%EC%A0%95%EB%B3%B4-%EA%B0%80%EC%9D%B4%EB%93%9C/ | Blog guide (2026-03-11) |
| S7 | https://github.com/SISC-IT/sisc-web/issues/405 and https://github.com/SISC-IT/sisc-web/pull/428 | Rate-limit change report (account TRs 5 -> 1 req/s) |
| S8 | https://github.com/ovowod/stock-bot/pull/20 | kt00018 limited to 3 req/s |
| S9 | https://github.com/younghwan91/krx-quant-core/issues/54 | Live smoke notes for ka10076 / ka10075 / stock-code suffix |
| S10 | https://github.com/whoisyourbias/Trade101/issues/100 , /issues/101 , /issues/145 | Balance/deposit, open/filled orders, alphanumeric stock-code bug |
| S11 | https://github.com/Kiwoom-Securities/Kiwoom-REST-API/issues/6 | Issue in (apparently official) Kiwoom-Securities GitHub org: NXT pre/after fills, trade date, balance reconciliation |
| S12 | https://github.com/KKimj/Kiwoom-REST-API | 3rd-party OpenAPI 3.1.0 spec of the Kiwoom REST API + MCP server |
| S13 | https://github.com/younghwan91/kiwoom-rest-api (and https://github.com/younghwan91/kiwoom-client/pull/53, /pull/71, /pull/76) | Python wrapper, 186 endpoints, response TypedDicts |
| S14 | https://github.com/haenamu3419-prog/kiwoom-note | Notes: kt00018 list key lookup with fallback |
| S15 | https://github.com/kims34/openpilot-opkr/pull/34 | "DEMO holdings diagnostics with strict individual KRX scope" (KRX vs NXT holdings claim) |
| S16 | https://github.com/kycl0131/stock-lab , https://github.com/tachikoma/kr-quant-engine | Projects using kt00018 `trde_able_qty` / kt00001 `qry_tp=3` |
| S17 | https://github.com/SungmanHan/kiwoom-rest-api-java | "실전 사용 기록 + 문서에 없는 함정" (per-TR README with LIST keys; content not retrieved) |

---

## 1. Common conventions (all TRs in this file)

| Item | Value | Status |
|---|---|---|
| Method / path | `POST /api/dostk/acnt` for every TR in this file (kt000xx and ka1007x/ka10085/ka10170 account TRs) | [V] for kt00001, kt00018, ka10075, ka10076, ka00001 (S1, S6, S10, search summaries); [R] for the rest |
| Host (live) | `https://api.kiwoom.com` | [R] |
| Host (mock) | `https://mockapi.kiwoom.com` (KRX only; NXT/SOR not supported in mock) | [R] |
| TR selector | request header `api-id: <TR id>` (e.g. `kt00018`) | [V] S1/S6 |
| Auth | request header `authorization: Bearer <access token>` (token from `au10001`, `POST /oauth2/token`) | [R] |
| Content type | `Content-Type: application/json;charset=UTF-8` | [R] |
| Paging request headers | `cont-yn: Y` and `next-key: <value from previous response header>`; omit (or `N` / empty) on first call | [R] |
| Paging response headers | `cont-yn` (`Y` = more data), `next-key`, `api-id` | [R] |
| Envelope | every body ends with `"return_code": 0, "return_msg": "정상적으로 처리되었습니다"`; non-zero `return_code` = error even with HTTP 200 | [R] |
| Number encoding | ALL numeric values are JSON strings. Account TRs (kt000xx) typically zero-pad to fixed width (`"000000000017534"`), may carry a leading sign (`"-00000000196888"`), rates are decimal strings (`"-52.71"`). ka100xx TRs usually return unpadded strings, prices may carry `+`/`-` sign prefix meaning up/down vs previous close (`"+74100"`), NOT a negative price. | [V] "숫자가 전부 문자열" (S6), zero-padded strings in kt00018 (S1); sign semantics [R] |
| Empty values | empty string `""` is common for unused fields | [R] |
| Dates / times | `YYYYMMDD`, `HHMMSS` strings | [R] |
| Stock code in responses | kt00018 (and other kt000xx holdings lists) return a prefixed code such as `A005930` (A: 주식, J: ELW, Q: ETN); ka10075/ka10076 return bare `005930`. Field declared String(12). | [V] prefix scheme + length 12 (search summary; likely S1/S10); bare code in ka1007x is [R] |
| Alphanumeric codes | Holdings with letters inside the 6-char code exist; a naive "strip non-digits" normalizer breaks balance lookup. | [V] S10 issue #145 |
| Exchange suffix | Stock codes in some responses/requests can carry an exchange suffix (`_NX` NXT, `_AL` SOR/통합). Normalize before comparing with local records. | [V] that a suffix-normalization issue exists (S9); exact suffix strings [R] |

### 1.1 Rate limits (decision-relevant, changed in late 2026)

| Claim | Status / source |
|---|---|
| kt00018 tightened from 5 to 3 requests/second, effective 2026-10-29 18:00 KST; exceeding it returns a flow-control (유량제어) error | [V] S5 PR #1, S8, a blog record |
| Kiwoom cut the per-second limit for **19 domestic account TRs (kt00004 included) from 5 to 1 call/second, effective 2026-11-12 18:00**; a client implementation now waits 1 s per page when paging kt00004 | [V] S7 (issue #405, PR #428 "API ID별로 적용") |
| Which 19 TRs exactly, and whether kt00018 is now 3/s or 1/s | **UNKNOWN** — follow-up search was refused (budget). The two reports conflict in scope; record both. |
| Older general guidance: 5 req/s per API id for queries and orders | [R] |
| Rate-limit error shape: HTTP 429 and/or body `{"return_code": 5, "return_msg": "허용된 요청 개수를 초과하였습니다[1700:허용된 요청 개수를 초과하였습니다. API ID=kt00018]"}` | [R] — verify in probe |

**Implementation decision [G]**: per-`api-id` token-bucket limiter with a config table; default **1 req/s for every TR in this file**, 3 req/s at most for kt00018 only after confirming. Paging counts against the same bucket. A full reconcile cycle (kt00018 + kt00001 + ka10075 + ka10076, 1 page each) is 4 calls and is safe at 1 call/s per TR even if the limit turns out to be shared across account TRs (then serialise them: about 4 s).

---

## 2. Direct answers to the four "best single source" questions

| Need | Best TR | Key fields | Notes | Status |
|---|---|---|---|---|
| (a) Cash available to order | **kt00001** 예수금상세현황요청, `qry_tp="3"` (추정조회) | `ord_alow_amt` (주문가능금액), `100stk_ord_alow_amt` (증거금 100% 종목 주문가능금액 = buying power without 미수), `entr` (예수금), `d2_entra` (D+2 추정예수금), `pymn_alow_amt` (출금가능금액) | Use `100stk_ord_alow_amt` (or `min(ord_alow_amt, 100stk_ord_alow_amt)`) as the sizing cap so the agent never creates 미수. `ord_alow_amt` alone can include margin-leveraged capacity depending on account 증거금 settings. For an exact per-symbol/price check before a large order use kt00010 (`ord_alowa`, `profa_100ord_alowq`) or kt00011 (`min_ord_alowq` = 미수불가 주문가능수량). | TR purpose and `qry_tp=3` usage [V] (S10 #100, S16); field names [R] |
| (b) Holdings: qty / avg price / sellable qty | **kt00018** 계좌평가잔고내역요청, `qry_tp="1"`, `dmst_stex_tp="KRX"` | list `acnt_evlt_remn_indv_tot[]`: `stk_cd`, `stk_nm`, `rmnd_qty` (보유수량), `trde_able_qty` (매매가능수량 = sellable), `pur_pric` (매입가 = average purchase price), `cur_prc`, `pur_amt`, `evlt_amt`, `evltv_prft`, `prft_rt` | List name, `rmnd_qty`, `trde_able_qty`, `cur_prc`, `evltv_prft` [V] (S4, S1, S6, S14). `pur_pric` name [R] (search summary: "appears to be included" but not directly seen). kt00004 is the alternative (`avg_prc`, `rmnd_qty`) but has NO sellable-quantity field. | mixed |
| (c) Today's fills | **ka10076** 체결요청, `qry_tp="0"`, `sell_tp="0"`, `stex_tp="0"` | list `cntr[]`: `ord_no`, `stk_cd`, `stk_nm`, `io_tp_nm`, `ord_qty`, `ord_pric`, `cntr_pric`, `cntr_qty`, `oso_qty`, `tdy_trde_cmsn`, `tdy_trde_tax`, `ord_stt`, `orig_ord_no`, `ord_tm`, `stex_tp` | List name `cntr`, request fields and their values, `cntr_pric`/`cntr_qty` [V] (search summary of S1/S5/S9). Today only. For a specific past date or per-execution rows use kt00007 (`qry_tp="4"`) or kt00009 (`qry_tp="1"`, has `cntr_no`). Real-time fills should come from WebSocket type `00` (주문체결); ka10076 is the reconciliation/backfill source. | mixed |
| (d) Open orders | **ka10075** 미체결요청, `all_stk_tp="0"`, `trde_tp="0"`, `stex_tp="0"` | list `oso[]`: `ord_no`, `orig_ord_no`, `stk_cd`, `stk_nm`, `ord_qty`, `ord_pric`, `oso_qty` (미체결수량), `io_tp_nm`, `trde_tp`, `ord_stt`, `tm`, `stex_tp` | List name `oso` [V] (S6); path [V] (S1); item field names and request field names [R] (not seen in snippets). | mixed |

Caveat [V] (S9): a developer reported that the buy/sell discriminator fields of ka10075/ka10076 (`io_tp_nm`, `sell_tp_nm`, `sell_tp`) were not yet confirmed by live call, and one open-source project states it uses guessed field names for ka10076 because the doc example lacks them. Treat side detection as needing a probe; derive side from our own order ledger (keyed by `ord_no`) as the primary source and use `io_tp_nm` only as a cross-check.

---

## 3. Account number: sent or implied? Multiple accounts?

| Question | Answer | Status |
|---|---|---|
| Is the account number sent in account TR requests? | **No.** None of the TRs in this file take an account-number request field. The account is implied by the access token, i.e. by the app key / secret key used at `au10001`. | [R]; consistent with [V] below |
| How do we learn which account the token maps to? | `ka00001` 계좌번호조회: `POST /api/dostk/acnt`, header `api-id: ka00001`, body `{}`; described as "현재 토큰의 계좌번호 조회". Response field `acctNo` [R]. | [V] request shape and purpose (S6 blog); `acctNo` name [R] |
| Recommended start-up guard | Call ka00001 after token issuance and refuse to trade unless the returned account equals the configured `KIWOOM_ACCOUNT_NO`. One project does exactly this ("ka00001에서 받은 계좌번호와 현재 선택 계좌가 일치할 때만 후속 조회"). | [V] pattern (search summary; S13/"kiwoom-auto-trader") |
| Multiple accounts | App keys are issued per registered account in the Kiwoom REST API portal (실전 and 모의 have separate keys/hosts). To operate N accounts, hold N (appkey, secretkey) pairs -> N tokens -> N client instances (each with its own limiter and its own WebSocket login). | [R] — not verified |
| Does `acctNo` ever contain several accounts for one key? | UNKNOWN. Not found in search. Parse defensively: accept a string that may contain a delimiter (`;`, `,`) or a list. | open |
| Where does an account number appear in responses? | `ka10075` `oso[].acnt_no` (계좌번호) [R]; the Scribd excerpt also shows `acnt_no 계좌번호` near ka10075 [V] (S1, garbled so request-vs-response placement unclear). | mixed |

Note on S1 excerpt: the search summary attributed `acnt_no`, `fr_ord_no`, `ord_dt`, `qry_tp (1:주문순, 2:역순, 3:미체결, 4:체결내역만)` to the ka10075 request. That `qry_tp` enumeration matches my recall of **kt00007** (계좌별주문체결내역상세요청), not ka10075, so the excerpt is most likely a blend of adjacent TR tables. Both readings are recorded; verify in the probe.

---

## 4. Holdings / balance TRs

### 4.1 kt00018 계좌평가잔고내역요청 — PRIMARY holdings source

Path `POST /api/dostk/acnt`, `api-id: kt00018` ([V] S1: 메뉴 국내주식 > 계좌 > 계좌평가잔고내역요청(kt00018), POST).

Request body

| Field | 한글 | Req | Allowed values | Status |
|---|---|---|---|---|
| `qry_tp` | 조회구분 | Y | `1`: 합산, `2`: 개별 | [V] (S5 Go struct comment "1: Sum, 2: Individual") |
| `dmst_stex_tp` | 국내거래소구분 | Y | `KRX`: 한국거래소, `NXT`: 넥스트트레이드 ([R] official); `SOR` also listed by S5 | [V] KRX/NXT/SOR in S5; official doc lists KRX, NXT [R] |

Behaviour notes:
- [V] (S15, developer live-call claim, unofficial): querying with KRX vs NXT returns the same set of holdings and the same quantities; the exchange value only selects which venue's price is used for valuation. Recommendation: always `KRX` (also the only value valid in mock [R]).
- [G] `qry_tp=1` merges lots of the same symbol (cash + credit / different loan dates) into one row; `2` returns them separately with `crd_tp`, `crd_loan_dt`. For a cash-only account they are equivalent; use `1`.
- [V] (S14) one repo warns the holdings list key "may differ by account/version"; it looks up `acnt_evlt_remn_indv_tot` first and falls back to the first array whose items have `stk_cd`. Cheap to copy as a defensive fallback.

Response scalars [R] unless noted

| Field | 한글 | Note |
|---|---|---|
| `tot_pur_amt` | 총매입금액 | |
| `tot_evlt_amt` | 총평가금액 | |
| `tot_evlt_pl` | 총평가손익금액 | |
| `tot_prft_rt` | 총수익률(%) | |
| `prsm_dpst_aset_amt` | 추정예탁자산 | |
| `tot_loan_amt` | 총대출금 | |
| `tot_crd_loan_amt` | 총융자금액 | [V] S1 |
| `tot_crd_ls_amt` | 총대주금액 | [V] S1 |

Response list `acnt_evlt_remn_indv_tot` ([V] name: S4, S6, S14) — item fields

| Field | 한글 | Status |
|---|---|---|
| `stk_cd` | 종목번호 (prefixed, e.g. `A005930`) | [V] |
| `stk_nm` | 종목명 | [R] |
| `evltv_prft` | 평가손익 | [V] S4 |
| `prft_rt` | 수익률(%) | [R] |
| `pur_pric` | 매입가 (평균매입단가) | [R] |
| `pred_close_pric` | 전일종가 | [R] |
| `rmnd_qty` | 보유수량 | [V] S4/S1 |
| `trde_able_qty` | 매매가능수량 (sellable) | [V] S4/S1/S16 |
| `cur_prc` | 현재가 | [V] S4 |
| `pred_buyq` | 전일매수수량 | [R] |
| `pred_sellq` | 전일매도수량 | [R] |
| `tdy_buyq` | 금일매수수량 | [R] |
| `tdy_sellq` | 금일매도수량 | [R] |
| `pur_amt` | 매입금액 | [R] |
| `pur_cmsn` | 매입수수료 | [R] |
| `evlt_amt` | 평가금액 | [R] |
| `sell_cmsn` | 평가수수료 | [R] |
| `tax` | 세금 | [R] |
| `sum_cmsn` | 수수료합 | [R] |
| `poss_rt` | 보유비중(%) | [R] |
| `crd_tp` | 신용구분 | [R] |
| `crd_tp_nm` | 신용구분명 | [R] |
| `crd_loan_dt` | 대출일 | [R] |

Example (RECALL reconstruction of the official sample; values illustrative)

```json
// request
{ "qry_tp": "1", "dmst_stex_tp": "KRX" }

// response
{
  "tot_pur_amt": "000000017598258",
  "tot_evlt_amt": "000000025789890",
  "tot_evlt_pl": "000000008138825",
  "tot_prft_rt": "46.25",
  "prsm_dpst_aset_amt": "000000035789890",
  "tot_loan_amt": "000000000000000",
  "tot_crd_loan_amt": "000000000000000",
  "tot_crd_ls_amt": "000000000000000",
  "acnt_evlt_remn_indv_tot": [
    {
      "stk_cd": "A005930",
      "stk_nm": "삼성전자",
      "evltv_prft": "-00000000196888",
      "prft_rt": "-52.71",
      "pur_pric": "000000000124500",
      "pred_close_pric": "000000045400",
      "rmnd_qty": "000000000000003",
      "trde_able_qty": "000000000000003",
      "cur_prc": "000000059000",
      "pred_buyq": "000000000000000",
      "pred_sellq": "000000000000000",
      "tdy_buyq": "000000000000000",
      "tdy_sellq": "000000000000000",
      "pur_amt": "000000000373500",
      "pur_cmsn": "000000000000050",
      "evlt_amt": "000000000177000",
      "sell_cmsn": "000000000000020",
      "tax": "000000000000318",
      "sum_cmsn": "000000000000070",
      "poss_rt": "2.12",
      "crd_tp": "00",
      "crd_tp_nm": "",
      "crd_loan_dt": ""
    }
  ],
  "return_code": 0,
  "return_msg": "조회가 완료되었습니다"
}
```

Paging: `cont-yn` / `next-key` headers [R]. Loop until response header `cont-yn != "Y"`. Number of rows per page unknown; a small portfolio fits one page [G].

Reconciliation semantics to confirm (open): (1) does `rmnd_qty` include today's unsettled buys immediately after a fill (expected yes, 체결기준 [G]); (2) does `trde_able_qty` drop as soon as a sell order is accepted (expected yes [G]); (3) NXT pre/after-market fills and trade-date attribution — exactly the topic of the official-org issue S11, whose answer could not be retrieved.

### 4.2 kt00004 계좌평가현황요청 — account summary + holdings (no sellable qty)

Request ([V] that `qry_tp` and `dmst_stex_tp` are the request fields, S5; values [R])

| Field | 한글 | Req | Values |
|---|---|---|---|
| `qry_tp` | 상장폐지조회구분 | Y | `0`: 전체, `1`: 상장폐지종목제외 |
| `dmst_stex_tp` | 국내거래소구분 | Y | `KRX`, `NXT` |

Response scalars [R]: `acnt_nm` 계좌명, `brch_nm` 지점명, `entr` 예수금, `d2_entra` D+2추정예수금, `tot_est_amt` 유가잔고평가액, `aset_evlt_amt` 예탁자산평가액, `tot_pur_amt` 총매입금액, `prsm_dpst_aset_amt` 추정예탁자산, `tot_grnt_sella` 매도담보대출금, `tdy_lspft_amt` 당일투자원금, `invt_bsamt` 당월투자원금, `lspft_amt` 누적투자원금, `tdy_lspft` 당일투자손익, `lspft2` 당월투자손익, `lspft` 누적투자손익, `tdy_lspft_rt` 당일손익율, `lspft_ratio` 당월손익율, `lspft_rt` 누적손익율.

List `stk_acnt_evlt_prst` [R] items: `stk_cd`, `stk_nm`, `rmnd_qty` 보유수량, `avg_prc` 평균단가, `cur_prc` 현재가, `evlt_amt` 평가금액, `pl_amt` 손익금액, `pl_rt` 손익율, `loan_dt` 대출일, `pur_amt` 매입금액, `setl_remn` 결제잔고, `pred_buyq`, `pred_sellq`, `tdy_buyq`, `tdy_sellq`.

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
Paging: yes, header-based; [V] S7 PR #428 mentions paginated kt00004 responses (1 s wait per page). Rate limit: 1 req/s since 2026-11-12 [V] S7.

Use: good one-call source for the dashboard header (예수금 + D+2 + 추정예탁자산 + per-symbol `setl_remn` 결제잔고 vs `rmnd_qty`). Not sufficient for sell sizing (no `trde_able_qty`).

### 4.3 kt00005 체결잔고요청 — cash + fill-basis holdings in one call

All [R] (verification query refused).

Request: `dmst_stex_tp` (Y): `KRX`, `NXT`.

Response scalars: `entr` 예수금, `entr_d1` 예수금D+1, `entr_d2` 예수금D+2, `pymn_alow_amt` 출금가능금액, `uncl_stk_amt` 미수확보금, `repl_amt` 대용금, `rght_repl_amt` 권리대용금, `ord_alowa` 주문가능현금, `ch_uncla` 현금미수금, `crd_int_npay_gold` 신용이자미납금, `etc_loana` 기타대여금, `nrpy_loan` 미상환융자금, `profa_ch` 증거금현금, `repl_profa` 증거금대용, `stk_buy_tot_amt` 주식매수총액, `evlt_amt_tot` 평가금액합계, `tot_pl_tot` 총손익합계, `tot_pl_rt` 총손익률, `tot_re_buy_alowa` 총재매수가능금액, `20ord_alow_amt`, `30ord_alow_amt`, `40ord_alow_amt`, `50ord_alow_amt`, `60ord_alow_amt`, `100ord_alow_amt` (증거금율별 주문가능금액), `crd_loan_tot` 신용융자합계, `crd_loan_ls_tot` 신용융자대주합계, `crd_grnt_rt` 신용담보비율, `dpst_grnt_use_amt_amt` 예탁담보대출금액, `grnt_loan_amt` 매도담보대출금액.

List `stk_cntr_remn` (종목별체결잔고) items: `crd_tp` 신용구분, `loan_dt` 대출일, `expr_dt` 만기일, `stk_cd`, `stk_nm`, `setl_remn` 결제잔고, `cur_qty` 현재잔고, `cur_prc` 현재가, `buy_uv` 매입단가, `pur_amt` 매입금액, `evlt_amt` 평가금액, `evltv_prft` 평가손익, `pl_rt` 손익률.

```json
{ "dmst_stex_tp": "KRX" }
```
```json
{
  "entr": "000000017534", "entr_d1": "000000017450", "entr_d2": "000000012550",
  "pymn_alow_amt": "000000085341", "uncl_stk_amt": "000000000000", "repl_amt": "000003915500",
  "rght_repl_amt": "000000000000", "ord_alowa": "000000085341", "ch_uncla": "000000000000",
  "stk_buy_tot_amt": "000006122786", "evlt_amt_tot": "000006236342", "tot_pl_tot": "000000113556",
  "tot_pl_rt": "1.8546", "tot_re_buy_alowa": "000000135970",
  "20ord_alow_amt": "000000012550", "30ord_alow_amt": "000000012550", "40ord_alow_amt": "000000012550",
  "50ord_alow_amt": "000000012550", "60ord_alow_amt": "000000012550", "100ord_alow_amt": "000000012550",
  "stk_cntr_remn": [
    { "crd_tp": "00", "loan_dt": "", "expr_dt": "", "stk_cd": "A005930", "stk_nm": "삼성전자",
      "setl_remn": "000000000003", "cur_qty": "000000000003", "cur_prc": "000000070000",
      "buy_uv": "000000124500", "pur_amt": "000000373500", "evlt_amt": "000000209542",
      "evltv_prft": "-00000163958", "pl_rt": "-43.8977" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```
Use [G]: attractive as a single-call cross-check (cash `ord_alowa`/`100ord_alow_amt` + positions `cur_qty`/`buy_uv` + `setl_remn`), but lacks a sellable-quantity field, so kt00018 stays primary for holdings.

### 4.4 kt00003 추정자산조회요청

[R] Request: `qry_tp` (Y) `0`: 전체, `1`: 상장폐지종목제외. Response scalar: `prsm_dpst_aset_amt` 추정예탁자산. No list, no paging.
```json
{ "qry_tp": "0" }
{ "prsm_dpst_aset_amt": "00000530218", "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Use: cheapest NAV snapshot for the equity curve.

### 4.5 kt00002 일별추정예탁자산현황요청

[R] Request: `start_dt` (Y, YYYYMMDD), `end_dt` (Y). Response list `daly_prsm_dpst_aset_amt_prst` items: `dt` 일자, `entr` 예수금, `grnt_use_amt` 담보대출금, `crd_loan` 신용융자금, `ls_grnt` 대주담보금, `repl_amt` 대용금, `prsm_dpst_aset_amt` 추정예탁자산, `prsm_dpst_aset_amt_bncr_skip` 추정예탁자산(수익증권제외). Paging: header-based.
```json
{ "start_dt": "20261201", "end_dt": "20261222" }
{ "daly_prsm_dpst_aset_amt_prst": [
    { "dt": "20261222", "entr": "000000100000", "grnt_use_amt": "000000000000", "crd_loan": "000000000000",
      "ls_grnt": "000000000000", "repl_amt": "000000000000", "prsm_dpst_aset_amt": "000000100000",
      "prsm_dpst_aset_amt_bncr_skip": "000000100000" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Note the request date keys here are `start_dt`/`end_dt`, whereas ka1007x use `strt_dt`/`end_dt`, kt00016 uses `fr_dt`/`to_dt`, kt00015 uses `strt_dt`/`end_dt` [R]. Do not unify blindly.

---

## 5. Cash / buying-power TRs

### 5.1 kt00001 예수금상세현황요청 — PRIMARY cash source

Path [V] `/api/dostk/acnt` POST (S6, S10 #100: "예수금·주문가능·출금가능금액 조회"). `qry_tp=3` used for "주문 가능 추정예수금" by an open-source project [V] (S16). Fields [R].

Request

| Field | 한글 | Req | Values |
|---|---|---|---|
| `qry_tp` | 조회구분 | Y | `3`: 추정조회, `2`: 일반조회 ([R]; note legacy OpenAPI+ opw00001 used 1/2 — do not confuse, [V] wikidocs summary) |

Response scalars [R]

| Field | 한글 |
|---|---|
| `entr` | 예수금 |
| `profa_ch` | 주식증거금현금 |
| `bncr_profa_ch` | 수익증권증거금현금 |
| `nxdy_bncr_sell_exct` | 익일수익증권매도정산대금 |
| `fc_stk_krw_repl_set_amt` | 해외주식원화대용설정금 |
| `crd_grnta_ch` | 신용보증금현금 |
| `crd_grnt_ch` | 신용담보금현금 |
| `add_grnt_ch` | 추가담보금현금 |
| `etc_profa` | 기타증거금 |
| `uncl_stk_amt` | 미수확보금 |
| `shrts_prica` | 공매도대금 |
| `crd_set_grnta` | 신용설정평가금 |
| `chck_ina_amt` | 수표입금액 |
| `etc_chck_ina_amt` | 기타수표입금액 |
| `crd_grnt_ruse` | 신용담보재사용 |
| `knx_asset_evltv` | 코넥스기본예탁금 |
| `elwdpst_evlta` | ELW예탁평가금 |
| `crd_ls_rght_frcs_amt` | 신용대주권리예정금액 |
| `lvlh_join_amt` | 생계형가입금액 |
| `lvlh_trns_alowa` | 생계형입금가능금액 |
| `repl_amt` | 대용금평가금액(합계) |
| `remn_repl_evlta` | 잔고대용평가금액 |
| `trst_remn_repl_evlta` | 위탁대용잔고평가금액 |
| `bncr_remn_repl_evlta` | 수익증권대용평가금액 |
| `profa_repl` | 위탁증거금대용 |
| `crd_grnta_repl` | 신용보증금대용 |
| `crd_grnt_repl` | 신용담보금대용 |
| `add_grnt_repl` | 추가담보금대용 |
| `rght_repl_amt` | 권리대용금 |
| `pymn_alow_amt` | **출금가능금액** |
| `wrap_pymn_alow_amt` | 랩출금가능금액 |
| `ord_alow_amt` | **주문가능금액** |
| `bncr_buy_alowa` | 수익증권매수가능금액 |
| `20stk_ord_alow_amt` | 20%종목주문가능금액 |
| `30stk_ord_alow_amt` | 30%종목주문가능금액 |
| `40stk_ord_alow_amt` | 40%종목주문가능금액 |
| `50stk_ord_alow_amt` | 50%종목주문가능금액 |
| `60stk_ord_alow_amt` | 60%종목주문가능금액 |
| `100stk_ord_alow_amt` | **100%종목주문가능금액** |
| `ch_uncla` | 현금미수금 |
| `ch_uncla_dlfe` | 현금미수연체료 |
| `ch_uncla_tot` | 현금미수금합계 |
| `crd_int_npay` | 신용이자미납 |
| `int_npay_amt_dlfe` | 신용이자미납연체료 |
| `int_npay_amt_tot` | 신용이자미납합계 |
| `etc_loana` | 기타대여금 |
| `etc_loana_dlfe` | 기타대여금연체료 |
| `etc_loan_tot` | 기타대여금합계 |
| `nrpy_loan` | 미상환융자금 |
| `loan_sum` | 융자금합계 |
| `ls_sum` | 대주금합계 |
| `crd_grnt_rt` | 신용담보비율 |
| `mdstrm_usfe` | 중도이용료 |
| `min_ord_alow_yn` | 최소주문가능금액 |
| `loan_remn_evlt_amt` | 대출총평가금액 |
| `dpst_grntl_remn` | 예탁담보대출잔고 |
| `sell_grntl_remn` | 매도담보대출잔고 |
| `d1_entra` | D+1추정예수금 |
| `d1_slby_exct_amt` | D+1매도매수정산금 |
| `d1_buy_exct_amt` | D+1매수정산금 |
| `d1_out_rep_mor` | D+1미수변제소요금 |
| `d1_sel_exct_amt` | D+1매도정산금 |
| `d1_pymn_alow_amt` | D+1출금가능금액 |
| `d2_entra` | **D+2추정예수금** |
| `d2_slby_exct_amt` | D+2매도매수정산금 |
| `d2_buy_exct_amt` | D+2매수정산금 |
| `d2_out_rep_mor` | D+2미수변제소요금 |
| `d2_sel_exct_amt` | D+2매도정산금 |
| `d2_pymn_alow_amt` | D+2출금가능금액 |

List `stk_entr_prst` (종목별예수금 — actually per-currency) items [R]: `crnc_cd` 통화코드, `fx_entr` 외화예수금, `fc_krw_repl_evlta` 원화대용평가금, `fc_trst_profa` 해외주식증거금, `pymn_alow_amt` 출금가능금액, `pymn_alow_amt_entr` 출금가능금액(예수금), `ord_alow_amt_entr` 주문가능금액(예수금), `fc_uncla` 외화미수(합계), `fc_ch_uncla` 외화현금미수금, `dly_amt` 연체료, `d1_fx_entr`, `d2_fx_entr`, `d3_fx_entr`, `d4_fx_entr`. Usually empty for a KRW-only account.

```json
{ "qry_tp": "3" }
```
```json
{
  "entr": "000000000017534",
  "profa_ch": "000000000032193",
  "uncl_stk_amt": "000000000000000",
  "repl_amt": "000000003915500",
  "pymn_alow_amt": "000000000085341",
  "ord_alow_amt": "000000000085341",
  "20stk_ord_alow_amt": "000000000012550",
  "30stk_ord_alow_amt": "000000000012550",
  "40stk_ord_alow_amt": "000000000012550",
  "50stk_ord_alow_amt": "000000000012550",
  "60stk_ord_alow_amt": "000000000012550",
  "100stk_ord_alow_amt": "000000000012550",
  "ch_uncla": "000000000000000",
  "d1_entra": "000000000012550",
  "d2_entra": "000000000012550",
  "d2_pymn_alow_amt": "000000000012550",
  "stk_entr_prst": [],
  "return_code": 0,
  "return_msg": "조회가 완료되었습니다"
}
```
(Example abbreviated; the real response carries every scalar in the table.)

Paging: scalars only; effectively single page [G].

Python caveat: keys such as `100stk_ord_alow_amt` start with a digit, so Pydantic needs `Field(alias="100stk_ord_alow_amt")` with `populate_by_name=True`.

Which number to use [G]: for a cash-only, no-미수 agent the binding figure is `100stk_ord_alow_amt` (equals available cash net of pending buy orders and fees reserve). After a same-day sell, proceeds become re-usable for buying immediately (D+2 settlement cash), which `ord_alow_amt` / `100stk_ord_alow_amt` reflect but `pymn_alow_amt` does not. Confirm in the mock that the figure decreases immediately after an accepted (unfilled) buy order.

### 5.2 kt00010 주문인출가능금액요청 — per-symbol orderable amount/qty

All [R].

Request

| Field | 한글 | Req | Values |
|---|---|---|---|
| `io_amt` | 입출금액 | N | |
| `stk_cd` | 종목번호 | Y | 6-char code |
| `trde_tp` | 매매구분 | Y | `1`: 매도, `2`: 매수 |
| `trde_qty` | 매매수량 | N | |
| `uv` | 매수가격 | Y | |
| `exp_buy_unp` | 예상매수단가 | N | |

Response scalars: `profa_20ord_alow_amt` / `profa_20ord_alowq` (증거금20% 주문가능금액/수량), `profa_30ord_alow_amt` / `profa_30ord_alowq`, `profa_40ord_alow_amt` / `profa_40ord_alowq`, `profa_50ord_alow_amt` / `profa_50ord_alowq`, `profa_60ord_alow_amt` / `profa_60ord_alowq`, `profa_rdex_60ord_alow_amt` / `profa_rdex_60ord_alowq` (증거금감면60%), `profa_100ord_alow_amt` / `profa_100ord_alowq`, `pred_reu_alowa` 전일재사용가능금액, `tdy_reu_alowa` 금일재사용가능금액, `entr` 예수금, `repl_amt` 대용금, `uncla` 미수금, `ord_pos_repl` 주문가능대용, `ord_alowa` 주문가능현금, `wthd_alowa` 인출가능금액, `nxdy_wthd_alowa` 익일인출가능금액, `pur_amt` 매입금액, `cmsn` 수수료, `pur_exct_amt` 매입정산금, `d2entra` D2추정예수금, `profa_rdex_aplc_tp` 증거금감면적용구분 (`0`: 일반, `1`: 60%감면).

```json
{ "io_amt": "", "stk_cd": "005930", "trde_tp": "2", "trde_qty": "", "uv": "70000", "exp_buy_unp": "" }
```
```json
{
  "profa_20ord_alow_amt": "000000012550", "profa_20ord_alowq": "0000000000",
  "profa_100ord_alow_amt": "000000012550", "profa_100ord_alowq": "0000000000",
  "pred_reu_alowa": "000000000000", "tdy_reu_alowa": "000000000000",
  "entr": "000000017534", "repl_amt": "000003915500", "uncla": "000000000000",
  "ord_pos_repl": "000003915500", "ord_alowa": "000000085341",
  "wthd_alowa": "000000085341", "nxdy_wthd_alowa": "000000012550",
  "pur_amt": "000000000000", "cmsn": "000000000000", "pur_exct_amt": "000000000000",
  "d2entra": "000000012550", "profa_rdex_aplc_tp": "0",
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```
No list, no paging.

### 5.3 kt00011 증거금율별주문가능수량조회요청

All [R].

Request: `stk_cd` (Y), `uv` 매수가격 (N).

Response scalars: `stk_profa_rt` 종목증거금율, `profa_rt` 계좌증거금율, `aplc_rt` 적용증거금율; for each X in 20/30/40/50/60/100: `profa_{X}ord_alow_amt` 주문가능금액, `profa_{X}ord_alowq` 주문가능수량, `profa_{X}pred_reu_amt` 전일재사용금액, `profa_{X}tdy_reu_amt` 금일재사용금액; then `min_ord_alow_amt` 미수불가주문가능금액, `min_ord_alowq` 미수불가주문가능수량, `entr` 예수금, `repl_amt` 대용금, `uncla` 미수금, `ord_pos_repl` 주문가능대용, `ord_alowa` 주문가능현금.

```json
{ "stk_cd": "005930", "uv": "70000" }
```
```json
{
  "stk_profa_rt": "20%", "profa_rt": "100%", "aplc_rt": "100%",
  "profa_100ord_alow_amt": "", "profa_100ord_alowq": "", "profa_100pred_reu_amt": "", "profa_100tdy_reu_amt": "",
  "min_ord_alow_amt": "000000085341", "min_ord_alowq": "000000000001",
  "entr": "000000017534", "repl_amt": "000003915500", "uncla": "000000000000",
  "ord_pos_repl": "000003915500", "ord_alowa": "000000085341",
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```
Use [G]: `min_ord_alowq` is the cleanest "max shares I can buy at this price without 미수" pre-trade check. Optional; kt00001 + own arithmetic (price x qty x (1 + fee)) is sufficient and saves a rate-limited call.

---

## 6. Order / fill TRs

### 6.1 ka10075 미체결요청 — PRIMARY open-orders source

Path [V] `POST /api/dostk/acnt` (S1). List name `oso` [V] (S6). Official page id seen in an issue: `https://openapi.kiwoom.com/m/guide/apiguide/08/ka10075` [V] (URL quoted by search summary of S11/S10).

Request [R]

| Field | 한글 | Req | Values |
|---|---|---|---|
| `all_stk_tp` | 전체종목구분 | Y | `0`: 전체, `1`: 종목 |
| `trde_tp` | 매매구분 | Y | `0`: 전체, `1`: 매도, `2`: 매수 |
| `stk_cd` | 종목코드 | N | required when `all_stk_tp=1` |
| `stex_tp` | 거래소구분 | Y | `0`: 통합, `1`: KRX, `2`: NXT ([V] that `stex_tp="0"` is the integrated KRX+NXT value, S9) |

Response list `oso` items [R]

| Field | 한글 |
|---|---|
| `acnt_no` | 계좌번호 |
| `ord_no` | 주문번호 |
| `mang_empno` | 관리사번 |
| `stk_cd` | 종목코드 |
| `tsk_tp` | 업무구분 |
| `ord_stt` | 주문상태 (접수 / 확인 / 체결 ...) |
| `stk_nm` | 종목명 |
| `ord_qty` | 주문수량 |
| `ord_pric` | 주문가격 |
| `oso_qty` | 미체결수량 |
| `cntr_tot_amt` | 체결누계금액 |
| `orig_ord_no` | 원주문번호 |
| `io_tp_nm` | 주문구분 (e.g. `+매수`, `-매도`, `매수정정`, `매도취소`) |
| `trde_tp` | 매매구분 (e.g. `보통`, `시장가`) |
| `tm` | 시간 (HHMMSS) |
| `cntr_no` | 체결번호 |
| `cntr_pric` | 체결가 |
| `cntr_qty` | 체결량 |
| `cur_prc` | 현재가 (signed) |
| `sel_bid` | 매도호가 |
| `buy_bid` | 매수호가 |
| `unit_cntr_pric` | 단위체결가 |
| `unit_cntr_qty` | 단위체결량 |
| `tdy_trde_cmsn` | 당일매매수수료 |
| `tdy_trde_tax` | 당일매매세금 |
| `ind_invsr` | 개인투자자 |
| `stex_tp` | 거래소구분 (`0` 통합 / `1` KRX / `2` NXT) |
| `stex_tp_txt` | 거래소구분텍스트 (`KRX`, `NXT`, `SOR`) |
| `sor_yn` | SOR 여부 (`Y`/`N`) |
| `stop_pric` | 스톱가 |

```json
{ "all_stk_tp": "0", "trde_tp": "0", "stk_cd": "", "stex_tp": "0" }
```
```json
{
  "oso": [
    {
      "acnt_no": "1234567890", "ord_no": "0000069", "mang_empno": "", "stk_cd": "005930", "tsk_tp": "",
      "ord_stt": "접수", "stk_nm": "삼성전자", "ord_qty": "1", "ord_pric": "70000", "oso_qty": "1",
      "cntr_tot_amt": "0", "orig_ord_no": "0000000", "io_tp_nm": "+매수", "trde_tp": "보통", "tm": "154113",
      "cntr_no": "", "cntr_pric": "0", "cntr_qty": "0", "cur_prc": "+74100", "sel_bid": "0", "buy_bid": "+74100",
      "unit_cntr_pric": "", "unit_cntr_qty": "", "tdy_trde_cmsn": "0", "tdy_trde_tax": "0", "ind_invsr": "",
      "stex_tp": "1", "stex_tp_txt": "KRX", "sor_yn": "N", "stop_pric": ""
    }
  ],
  "return_code": 0,
  "return_msg": "조회가 완료되었습니다"
}
```
Paging: header-based [R].

Notes:
- [V] (S10 #101) a project maps 주문번호 · 원주문번호 · 종목 · 주문수량 · 체결수량 · 미체결수량 from this response (exact keys not shown).
- [V] (S9) side-discriminator fields not confirmed by live call there. [R] `io_tp_nm` is a display string with sign prefix; detect side with `"매수" in io_tp_nm` / `"매도" in io_tp_nm`, never by equality.
- [G] Fully filled and fully cancelled orders drop out of `oso`; an order missing from `oso` must be classified via ka10076 / kt00007 / WebSocket `00`, not assumed filled.
- [R] `ord_no` is a zero-padded 7-digit string (`"0000069"`); keep it as a string everywhere (SQLite TEXT), and remember order numbers are only unique per trading day -> key the ledger on (`trade_date`, `ord_no`).

### 6.2 ka10076 체결요청 — PRIMARY today's-fills source

Request — [V] (search summary of S1/S5): fields `stk_cd`, `qry_tp`, `sell_tp`, `ord_no`, `stex_tp`; URL `/api/dostk/acnt`.

| Field | 한글 | Req | Values | Status |
|---|---|---|---|---|
| `stk_cd` | 종목코드 | N | | [V] field; optionality [R] |
| `qry_tp` | 조회구분 | Y | `0`: 전체, `1`: 종목 | [V] |
| `sell_tp` | 매도수구분 | Y | `0`: 전체, `1`: 매도, `2`: 매수 | [V] |
| `ord_no` | 주문번호 | N | "입력한 주문번호보다 과거에 체결된 내역이 조회됩니다" (acts as a cursor / upper bound) | [V] optional + "내역이 조회됩니다"; declared length differs between sources: 10 vs 20 (both recorded) |
| `stex_tp` | 거래소구분 | Y | `0`: 통합 (KRX+NXT), `1`: KRX, `2`: NXT | [V] `0` = 통합 (S9); 1/2 [R] |

Response list `cntr` [V] (name; `cntr_pric` 체결가 and `cntr_qty` 체결수량 [V]). Remaining item fields [R]:

| Field | 한글 |
|---|---|
| `ord_no` | 주문번호 |
| `stk_nm` | 종목명 |
| `io_tp_nm` | 주문구분 (`+매수`, `-매도` ...) |
| `ord_pric` | 주문가격 |
| `ord_qty` | 주문수량 |
| `cntr_pric` | 체결가 |
| `cntr_qty` | 체결량 |
| `oso_qty` | 미체결수량 |
| `tdy_trde_cmsn` | 당일매매수수료 |
| `tdy_trde_tax` | 당일매매세금 |
| `ord_stt` | 주문상태 |
| `trde_tp` | 매매구분 (`보통`, `시장가` ...) |
| `orig_ord_no` | 원주문번호 |
| `ord_tm` | 주문시간 |
| `stk_cd` | 종목코드 |
| `stex_tp` | 거래소구분 |
| `stex_tp_txt` | 거래소구분텍스트 |
| `sor_yn` | SOR 여부 |
| `stop_pric` | 스톱가 |

Conflict recorded: the same document also contains `cntr_uv` 체결단가 [V]; in my recall `cntr_uv` belongs to kt00007/kt00009, and ka10076 uses `cntr_pric`. One open-source project says ka10076 field names are missing from the doc example and it uses guesses [V]. Parser should accept `cntr_pric` with fallback alias `cntr_uv`.

```json
{ "stk_cd": "", "qry_tp": "0", "sell_tp": "0", "ord_no": "", "stex_tp": "0" }
```
```json
{
  "cntr": [
    {
      "ord_no": "0000037", "stk_nm": "삼성전자", "io_tp_nm": "-매도", "ord_pric": "0", "ord_qty": "1",
      "cntr_pric": "158200", "cntr_qty": "1", "oso_qty": "0", "tdy_trde_cmsn": "310", "tdy_trde_tax": "284",
      "ord_stt": "체결", "trde_tp": "시장가", "orig_ord_no": "0000000", "ord_tm": "153815",
      "stk_cd": "005930", "stex_tp": "0", "stex_tp_txt": "SOR", "sor_yn": "Y", "stop_pric": ""
    }
  ],
  "return_code": 0,
  "return_msg": "조회가 완료되었습니다"
}
```
Paging: header-based [R] (plus the `ord_no` cursor semantics above).

Open semantics: is each `cntr` row one execution or one order with cumulative `cntr_qty` and average `cntr_pric`? [G] cumulative per order (legacy opt10076 behaviour). For per-execution rows use kt00009 (`cntr_no`) or the WebSocket `00` event stream. The reconciler should compare **per-order cumulative filled quantity** (sum of our recorded fills per `ord_no` vs `cntr_qty`) so it is correct under either interpretation... unless rows are per execution, in which case sum rows by `ord_no` first. Implement: group by `ord_no`, if more than one row per `ord_no` then sum, else take the row.

### 6.3 kt00007 계좌별주문체결내역상세요청 — order history with date filter

All [R] (the `qry_tp` enumeration and `ord_dt`, `fr_ord_no` are [V] present in S1, attributed there to an adjacent TR).

Request

| Field | 한글 | Req | Values |
|---|---|---|---|
| `ord_dt` | 주문일자 | N | YYYYMMDD (blank = today [G]) |
| `qry_tp` | 조회구분 | Y | `1`: 주문순, `2`: 역순, `3`: 미체결, `4`: 체결내역만 |
| `stk_bond_tp` | 주식채권구분 | Y | `0`: 전체, `1`: 주식, `2`: 채권 |
| `sell_tp` | 매도수구분 | Y | `0`: 전체, `1`: 매도, `2`: 매수 |
| `stk_cd` | 종목코드 | N | blank = 전체 |
| `fr_ord_no` | 시작주문번호 | N | blank = 전체 |
| `dmst_stex_tp` | 국내거래소구분 | Y | `%`: 전체, `KRX`, `NXT`, `SOR` |

Response list `acnt_ord_cntr_prps_dtl` items: `ord_no` 주문번호, `stk_cd` 종목번호, `trde_tp` 매매구분, `crd_tp` 신용구분, `ord_qty` 주문수량, `ord_uv` 주문단가, `cnfm_qty` 확인수량, `acpt_tp` 접수구분, `rsrv_tp` 반대여부, `ord_tm` 주문시간, `ori_ord` 원주문, `stk_nm` 종목명, `io_tp_nm` 주문구분, `loan_dt` 대출일, `cntr_qty` 체결수량, `cntr_uv` 체결단가, `ord_remnq` 주문잔량, `comm_ord_tp` 통신구분, `mdfy_cncl` 정정취소, `cnfm_tm` 확인시간, `dmst_stex_tp` 국내거래소구분, `cond_uv` 스톱가.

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
Paging: header-based. Note differences vs ka1007x: `ord_uv`/`cntr_uv`/`ord_remnq`/`ori_ord` instead of `ord_pric`/`cntr_pric`/`oso_qty`/`orig_ord_no`; `stk_cd` prefixed; `io_tp_nm` like `현금매수`/`현금매도`; time possibly `HH:MM:SS`.

### 6.4 kt00009 계좌별주문체결현황요청 — order/fill status with totals and 체결번호

All [R].

Request

| Field | 한글 | Req | Values |
|---|---|---|---|
| `ord_dt` | 주문일자 | N | YYYYMMDD |
| `stk_bond_tp` | 주식채권구분 | Y | `0`: 전체, `1`: 주식, `2`: 채권 |
| `mrkt_tp` | 시장구분 | Y | `0`: 전체, `1`: 코스피, `2`: 코스닥, `3`: OTCBB, `4`: ECN |
| `sell_tp` | 매도수구분 | Y | `0`: 전체, `1`: 매도, `2`: 매수 |
| `qry_tp` | 조회구분 | Y | `0`: 전체, `1`: 체결 |
| `stk_cd` | 종목코드 | N | |
| `fr_ord_no` | 시작주문번호 | N | |
| `dmst_stex_tp` | 국내거래소구분 | Y | `%`: 전체, `KRX`, `NXT`, `SOR` |

Response scalars: `sell_grntl_engg_amt` 매도약정금액, `buy_engg_amt` 매수약정금액, `engg_amt` 약정금액.

List `acnt_ord_cntr_prst_array` items: `stk_bond_tp` 주식채권구분, `ord_no` 주문번호, `stk_cd` 종목번호, `trde_tp` 매매구분, `io_tp_nm` 주문유형구분, `ord_qty` 주문수량, `ord_uv` 주문단가, `cnfm_qty` 확인수량, `rsrv_oppo` 예약/반대, `cntr_no` 체결번호, `acpt_tp` 접수구분, `orig_ord_no` 원주문번호, `stk_nm` 종목명, `setl_tp` 결제구분, `crd_deal_tp` 신용거래구분, `cntr_qty` 체결수량, `cntr_uv` 체결단가, `comm_ord_tp` 통신구분, `mdfy_cncl_tp` 정정/취소구분, `cntr_tm` 체결시간, `dmst_stex_tp` 국내거래소구분, `cond_uv` 스톱가.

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
Paging: header-based. Use: end-of-day audit (약정금액 totals for the day vs our ledger; `cntr_no` for per-execution dedup).

---

## 7. Realized P&L / performance / journal TRs

All [R] in this section.

### 7.1 ka10072 일자별종목별실현손익요청_일자
Request: `stk_cd` (Y), `strt_dt` (Y, YYYYMMDD).
List `dt_stk_div_rlzt_pl` items: `stk_nm`, `cntr_qty` 체결량, `buy_uv` 매입단가, `cntr_pric` 체결가, `tdy_sel_pl` 당일매도손익, `pl_rt` 손익율, `stk_cd`, `tdy_trde_cmsn` 당일매매수수료, `tdy_trde_tax` 당일매매세금, `wthd_alowa` 인출가능금액, `loan_dt` 대출일, `crd_tp` 신용구분, `stk_cd_1`, `tdy_sel_pl_1`.
```json
{ "stk_cd": "005930", "strt_dt": "20261222" }
{ "dt_stk_div_rlzt_pl": [ { "stk_nm": "삼성전자", "cntr_qty": "1", "buy_uv": "97602.96", "cntr_pric": "158200",
    "tdy_sel_pl": "59813.04", "pl_rt": "+61.28", "stk_cd": "A005930", "tdy_trde_cmsn": "500", "tdy_trde_tax": "284",
    "wthd_alowa": "0", "loan_dt": "", "crd_tp": "현금잔고", "stk_cd_1": "A005930", "tdy_sel_pl_1": "59813.04" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```

### 7.2 ka10073 일자별종목별실현손익요청_기간
Request: `stk_cd` (Y), `strt_dt` (Y), `end_dt` (Y).
List `dt_stk_rlzt_pl` items: `dt` 일자, `tdy_htssel_cmsn` 당일hts매도수수료, `stk_nm`, `cntr_qty`, `buy_uv`, `cntr_pric`, `tdy_sel_pl`, `pl_rt`, `stk_cd`, `tdy_trde_cmsn`, `tdy_trde_tax`, `wthd_alowa`, `loan_dt`, `crd_tp`.
```json
{ "stk_cd": "005930", "strt_dt": "20261201", "end_dt": "20261222" }
{ "dt_stk_rlzt_pl": [ { "dt": "20261222", "tdy_htssel_cmsn": "현금", "stk_nm": "삼성전자", "cntr_qty": "1",
    "buy_uv": "97602.96", "cntr_pric": "158200", "tdy_sel_pl": "59813.04", "pl_rt": "+61.28", "stk_cd": "A005930",
    "tdy_trde_cmsn": "500", "tdy_trde_tax": "284", "wthd_alowa": "0", "loan_dt": "", "crd_tp": "현금잔고" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```

### 7.3 ka10074 일자별실현손익요청 — daily realized P&L across all symbols
Request: `strt_dt` (Y), `end_dt` (Y).
Scalars: `tot_buy_amt` 총매수금액, `tot_sell_amt` 총매도금액, `rlzt_pl` 실현손익, `trde_cmsn` 매매수수료, `trde_tax` 매매세금.
List `dt_rlzt_pl` items: `dt` 일자, `buy_amt` 매수금액, `sell_amt` 매도금액, `tdy_sel_pl` 당일매도손익, `tdy_trde_cmsn`, `tdy_trde_tax`.
```json
{ "strt_dt": "20261201", "end_dt": "20261222" }
{ "tot_buy_amt": "0", "tot_sell_amt": "474600", "rlzt_pl": "179419", "trde_cmsn": "940", "trde_tax": "852",
  "dt_rlzt_pl": [ { "dt": "20261222", "buy_amt": "0", "sell_amt": "474600", "tdy_sel_pl": "179419",
    "tdy_trde_cmsn": "940", "tdy_trde_tax": "852" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Use: best single TR for the close-of-day P&L row and for cross-checking our own SQLite realized-P&L computation (fees and tax included).

### 7.4 ka10077 당일실현손익상세요청
Request: `stk_cd` (Y).
Scalar: `tdy_rlzt_pl` 당일실현손익.
List `tdy_rlzt_pl_dtl` items: `stk_nm`, `cntr_qty`, `buy_uv`, `cntr_pric`, `tdy_sel_pl`, `pl_rt`, `tdy_trde_cmsn`, `tdy_trde_tax`, `stk_cd`.
```json
{ "stk_cd": "005930" }
{ "tdy_rlzt_pl": "179439", "tdy_rlzt_pl_dtl": [ { "stk_nm": "삼성전자", "cntr_qty": "1", "buy_uv": "97603",
    "cntr_pric": "158200", "tdy_sel_pl": "59813.04", "pl_rt": "+61.28", "tdy_trde_cmsn": "500", "tdy_trde_tax": "284",
    "stk_cd": "A005930" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Per-symbol only (one call per symbol sold today) — at 1 req/s prefer ka10074 or ka10170 for the daily roll-up.

### 7.5 ka10085 계좌수익률요청
Request: `stex_tp` (Y): `0`: 통합, `1`: KRX, `2`: NXT.
List `acnt_prft_rt` items: `dt` 일자, `stk_cd`, `stk_nm`, `cur_prc` 현재가, `pur_pric` 매입가, `pur_amt` 매입금액, `rmnd_qty` 보유수량, `tdy_sel_pl` 당일매도손익, `tdy_trde_cmsn`, `tdy_trde_tax`, `crd_tp` 신용구분, `loan_dt` 대출일, `setl_remn` 결제잔고, `clrn_alow_qty` 청산가능수량, `crd_amt` 신용금액, `crd_int` 신용이자, `expr_dt` 만기일.
```json
{ "stex_tp": "0" }
{ "acnt_prft_rt": [ { "dt": "", "stk_cd": "005930", "stk_nm": "삼성전자", "cur_prc": "-63000", "pur_pric": "124500",
    "pur_amt": "373500", "rmnd_qty": "3", "tdy_sel_pl": "0", "tdy_trde_cmsn": "0", "tdy_trde_tax": "0",
    "crd_tp": "00", "loan_dt": "00000000", "setl_remn": "3", "clrn_alow_qty": "3", "crd_amt": "0", "crd_int": "0",
    "expr_dt": "00000000" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Note [G]: this is an alternative holdings source with unpadded numbers, bare stock code, `rmnd_qty`, `pur_pric`, `setl_remn` and `clrn_alow_qty` (청산가능수량 ~ sellable). It also includes symbols fully sold today (with `rmnd_qty` 0 and `tdy_sel_pl` set). Worth probing as a secondary cross-check of kt00018.

### 7.6 ka10170 당일매매일지요청 — day trading journal
Request

| Field | 한글 | Req | Values |
|---|---|---|---|
| `base_dt` | 기준일자 | N | YYYYMMDD (blank = today) |
| `ottks_tp` | 단주구분 | Y | `1`: 당일매수에 대한 당일매도, `2`: 당일매도 전체 |
| `ch_crd_tp` | 현금신용구분 | Y | `0`: 전체, `1`: 현금매매만, `2`: 신용매매만 |

Scalars: `tot_sell_amt` 총매도금액, `tot_buy_amt` 총매수금액, `tot_cmsn_tax` 총수수료_세금, `tot_exct_amt` 총정산금액, `tot_pl_amt` 총손익금액, `tot_prft_rt` 총수익률.
List `tdy_trde_diary` items: `stk_nm`, `buy_avg_pric` 매수평균가, `buy_qty` 매수수량, `sel_avg_pric` 매도평균가, `sell_qty` 매도수량, `cmsn_alm_tax` 수수료_제세금, `pl_amt` 손익금액, `sell_amt` 매도금액, `buy_amt` 매수금액, `prft_rt` 수익률, `stk_cd`.
```json
{ "base_dt": "", "ottks_tp": "2", "ch_crd_tp": "0" }
{ "tot_sell_amt": "474600", "tot_buy_amt": "0", "tot_cmsn_tax": "1792", "tot_exct_amt": "472808",
  "tot_pl_amt": "179439", "tot_prft_rt": "61.16",
  "tdy_trde_diary": [ { "stk_nm": "삼성전자", "buy_avg_pric": "0", "buy_qty": "0", "sel_avg_pric": "158200",
    "sell_qty": "3", "cmsn_alm_tax": "1792", "pl_amt": "179439", "sell_amt": "474600", "buy_amt": "0",
    "prft_rt": "+61.16", "stk_cd": "005930" } ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Use: one call gives per-symbol buy/sell averages and day P&L for the close report and the Telegram daily summary.

### 7.7 kt00016 일별계좌수익률상세현황요청
Request: `fr_dt` (Y), `to_dt` (Y).
Scalars only (no list): `mang_empno` 관리사원번호, `mngr_nm` 관리자명, `dept_nm` 관리자지점, `entr_fr`/`entr_to` 예수금 초/말, `scrt_evlt_amt_fr`/`scrt_evlt_amt_to` 유가증권평가금액, `ls_grnt_fr`/`ls_grnt_to` 대주담보금, `crd_loan_fr`/`crd_loan_to` 신용융자금, `ch_uncla_fr`/`ch_uncla_to` 현금미수금, `krw_asgna_fr`/`krw_asgna_to` 원화대용금, `ls_evlta_fr`/`ls_evlta_to` 대주평가금, `rght_evlta_fr`/`rght_evlta_to` 권리평가금, `loan_amt_fr`/`loan_amt_to` 대출금, `etc_loana_fr`/`etc_loana_to` 기타대여금, `crd_int_npay_gold_fr`/`crd_int_npay_gold_to` 신용이자미납금, `crd_int_fr`/`crd_int_to` 신용이자, `tot_amt_fr`/`tot_amt_to` 순자산액계 초/말, `invt_bsamt` 투자원금평잔, `evltv_prft` 평가손익, `prft_rt` 수익률, `tern_rt` 회전율, `termin_tot_trns` 기간내총입금, `termin_tot_pymn` 기간내총출금, `termin_tot_inq` 기간내총입고, `termin_tot_outq` 기간내총출고, `futr_repl_sella` 선물대용매도금액, `trst_repl_sella` 위탁대용매도금액.
```json
{ "fr_dt": "20261201", "to_dt": "20261222" }
{ "mang_empno": "", "mngr_nm": "", "dept_nm": "", "entr_fr": "0", "entr_to": "17534",
  "scrt_evlt_amt_fr": "0", "scrt_evlt_amt_to": "209542", "tot_amt_fr": "0", "tot_amt_to": "227076",
  "invt_bsamt": "0", "evltv_prft": "-163958", "prft_rt": "-43.90", "tern_rt": "0.00",
  "termin_tot_trns": "0", "termin_tot_pymn": "0", "termin_tot_inq": "0", "termin_tot_outq": "0",
  "futr_repl_sella": "0", "trst_repl_sella": "0", "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Despite the name it is a period summary, not a per-day list. Use for deposit/withdrawal-adjusted period return in the presentation report.

### 7.8 kt00017 계좌별당일현황요청
Request: no body fields (`{}`).
Scalars only: `d2_entra` D+2추정예수금, `crd_int_npay_gold` 신용이자미납금, `etc_loana` 기타대여금, `gnrl_stk_evlt_amt_d2` 일반주식평가금액D+2, `dpst_grnt_use_amt_d2` 예탁담보대출금D+2, `crd_stk_evlt_amt_d2` 예탁담보주식평가금액D+2, `crd_loan_d2` 신용융자금D+2, `crd_loan_evlta_d2` 신용융자평가금D+2, `crd_ls_grnt_d2` 신용대주담보금D+2, `crd_ls_evlta_d2` 신용대주평가금D+2, `ina_amt` 입금금액, `outa` 출금금액, `inq_amt` 입고금액, `outq_amt` 출고금액, `sell_amt` 매도금액, `buy_amt` 매수금액, `cmsn` 수수료, `tax` 세금, `stk_pur_cptal_loan_amt` 주식매입자금대출금, `rp_evlt_amt` RP평가금액, `bd_evlt_amt` 채권평가금액, `elsevlt_amt` ELS평가금액, `crd_int_amt` 신용이자금액, `sel_prica_grnt_loan_int_amt_amt` 매도대금담보대출이자금액, `dvida_amt` 배당금액.
```json
{}
{ "d2_entra": "000000012550", "gnrl_stk_evlt_amt_d2": "000005724100", "ina_amt": "000000000000", "outa": "000000000000",
  "inq_amt": "000000000000", "outq_amt": "000000000000", "sell_amt": "000000000000", "buy_amt": "000000000000",
  "cmsn": "000000000000", "tax": "000000000000", "dvida_amt": "000000000000",
  "return_code": 0, "return_msg": "조회가 완료되었습니다" }
```
Use: one-call daily totals (매수/매도 금액, 수수료, 세금, 입출금) for the close loop; detects external deposits/withdrawals (`ina_amt`, `outa`) that would otherwise look like reconciliation drift.

### 7.9 kt00015 위탁종합거래내역요청 — ledger of all account transactions
Request

| Field | 한글 | Req | Values |
|---|---|---|---|
| `strt_dt` | 시작일자 | Y | YYYYMMDD |
| `end_dt` | 종료일자 | Y | YYYYMMDD |
| `tp` | 구분 | Y | `0`: 전체, `1`: 입출금, `2`: 입출고, `3`: 매매, `4`: 매수, `5`: 매도, `6`: 입금, `7`: 출금, `A`: 예탁담보대출입금, `B`: 매도담보대출입금, `C`: 현금상환(융자,담보상환), `F`: 환전, `M`: 입출금+환전, `G`: 외화매수, `H`: 외화매도, `I`: 환전정산입금, `J`: 환전정산출금 |
| `stk_cd` | 종목코드 | N | |
| `crnc_cd` | 통화코드 | N | |
| `gds_tp` | 상품구분 | Y | `0`: 전체, `1`: 국내주식, `2`: 수익증권, `3`: 해외주식, `4`: 금융상품 |
| `frgn_stex_code` | 해외거래소코드 | N | |
| `dmst_stex_tp` | 국내거래소구분 | Y | `%`: 전체, `KRX`, `NXT` |

List `trst_ovrl_trde_prps_array` items: `trde_dt` 거래일자, `trde_no` 거래번호, `rmrk_nm` 적요명, `crd_deal_tp_nm` 신용거래구분명, `exct_amt` 정산금액, `loan_amt_rpya` 대출금상환, `fc_trde_amt` 거래금액(외), `fc_exct_amt` 정산금액(외), `entra_remn` 예수금잔고, `crnc_cd` 통화코드, `trde_ocr_tp` 거래종류구분, `trde_kind_nm` 거래종류명, `stk_nm` 종목명, `trde_amt` 거래금액, `trde_agri_tax` 거래및농특세, `rpy_diffa` 상환차금, `fc_trde_tax` 거래세(외), `dly_sum` 연체합, `fc_entra` 외화예수금잔고, `mdia_tp_nm` 매체구분명, `io_tp` 입출구분, `io_tp_nm` 입출구분명, `orig_deal_no` 원거래번호, `stk_cd` 종목코드, `trde_qty_jwa_cnt` 거래수량/좌수, `cmsn` 수수료, `int_ls_usfe` 이자/대주이용, `fc_cmsn` 수수료(외), `fc_dly_sum` 연체합(외), `vlbl_nowrm` 유가금잔, `proc_tm` 처리시간, `isin_cd` ISIN코드, `stex_cd` 거래소코드, `stex_nm` 거래소명, `trde_unit` 거래단가/환율, `incm_resi_tax` 소득/주민세, `loan_dt` 대출일, `uncl_base` 미수(원/주), `loan_base` 대출(원/주), `dbt_deal` ... (tail of list uncertain).

```json
{ "strt_dt": "20261201", "end_dt": "20261222", "tp": "0", "stk_cd": "", "crnc_cd": "", "gds_tp": "0", "frgn_stex_code": "", "dmst_stex_tp": "%" }
```
```json
{
  "trst_ovrl_trde_prps_array": [
    { "trde_dt": "20261222", "trde_no": "000000001", "rmrk_nm": "장내매수", "crd_deal_tp_nm": "보통매매",
      "exct_amt": "000000000070010", "entra_remn": "000000000017534", "crnc_cd": "KRW", "trde_kind_nm": "매수",
      "stk_nm": "삼성전자", "trde_amt": "000000000070000", "trde_agri_tax": "000000000000000",
      "io_tp": "", "io_tp_nm": "", "stk_cd": "A005930", "trde_qty_jwa_cnt": "000000000001", "cmsn": "000000000000010",
      "vlbl_nowrm": "000000000003", "proc_tm": "09:01:02", "stex_cd": "KRX", "stex_nm": "한국거래소",
      "trde_unit": "000000070000", "loan_dt": "" }
  ],
  "return_code": 0, "return_msg": "조회가 완료되었습니다"
}
```
Paging: header-based; long ranges produce many pages (1 s per page under the new limit). Use: monthly statement/audit and dividend/deposit detection; not needed in the intraday loop. Note [G]: trades appear here on settlement basis (D+2), so do not use it for same-day fill reconciliation.

---

## 8. Paging summary

| TR | List key | Paging expected | Typical loop usage |
|---|---|---|---|
| kt00001 | `stk_entr_prst` (per currency) | effectively no | every cycle |
| kt00002 | `daly_prsm_dpst_aset_amt_prst` | yes (date range) | daily |
| kt00003 | none | no | optional |
| kt00004 | `stk_acnt_evlt_prst` | yes ([V] S7) | dashboard |
| kt00005 | `stk_cntr_remn` | yes | optional cross-check |
| kt00007 | `acnt_ord_cntr_prps_dtl` | yes | backfill by date |
| kt00009 | `acnt_ord_cntr_prst_array` | yes | close audit |
| kt00010 | none | no | pre-trade (optional) |
| kt00011 | none | no | pre-trade (optional) |
| kt00015 | `trst_ovrl_trde_prps_array` | yes (heavy) | monthly |
| kt00016 | none | no | reports |
| kt00017 | none | no | close |
| kt00018 | `acnt_evlt_remn_indv_tot` | yes | every cycle |
| ka10072 | `dt_stk_div_rlzt_pl` | yes | rarely |
| ka10073 | `dt_stk_rlzt_pl` | yes | rarely |
| ka10074 | `dt_rlzt_pl` | yes | close |
| ka10075 | `oso` | yes | every cycle |
| ka10076 | `cntr` | yes (+ `ord_no` cursor) | every cycle |
| ka10077 | `tdy_rlzt_pl_dtl` | yes | rarely |
| ka10085 | `acnt_prft_rt` | yes | optional |
| ka10170 | `tdy_trde_diary` | yes | close |

List key names: `oso`, `cntr`, `acnt_evlt_remn_indv_tot` are [V] (S6); all others [R].

Generic pager (pseudo):
```python
async def call_all(api_id: str, body: dict, list_key: str | None, max_pages: int = 50) -> tuple[dict, list[dict]]:
    headers = {"api-id": api_id}
    first, rows = None, []
    for _ in range(max_pages):
        resp_headers, data = await client.post("/api/dostk/acnt", headers=headers, json=body)  # limiter + retry inside
        if data.get("return_code") != 0:
            raise KiwoomApiError(api_id, data.get("return_code"), data.get("return_msg"))
        first = first or data
        if list_key:
            rows.extend(data.get(list_key) or [])
        if resp_headers.get("cont-yn") != "Y" or not resp_headers.get("next-key"):
            break
        headers = {"api-id": api_id, "cont-yn": "Y", "next-key": resp_headers["next-key"]}
    return first, rows
```
Guard with `max_pages` and detect a repeated `next-key` to avoid infinite loops [G].

---

## 9. Implementation guidance derived from the uncertainty

1. **Contract probe before trusting any model** (run once against mock, again against live read-only): call ka00001, kt00001, kt00018, kt00004, kt00005, ka10075, ka10076, kt00007, kt00009, ka10074, ka10170, kt00017 with the request bodies in this file; store raw request/response JSON + response headers in SQLite (`api_probe` table); print the key set per TR and diff against the Pydantic models. Any missing/renamed key -> fail startup in live mode, warn in mock mode.
2. **Tolerant models**: `model_config = ConfigDict(extra="allow", populate_by_name=True)`; every field `Optional[str]` at the wire layer; convert in a separate domain mapper. Aliases for digit-leading keys (`100stk_ord_alow_amt`). Fallback aliases: `cntr_pric`|`cntr_uv`, `orig_ord_no`|`ori_ord`, `oso_qty`|`ord_remnq`, `pur_pric`|`avg_prc`|`buy_uv`.
3. **Number parsing helper**: strip whitespace; treat `""` as None; handle leading `+`/`-`; strip zero padding; use `Decimal`; for *price* fields from ka100xx take `abs()` (sign = direction vs previous close), for *P&L / amount* fields keep the sign.
4. **Stock code normalisation**: if length 7 and first char in `{A, J, Q}` -> drop first char; strip a trailing `_NX` / `_AL`; do NOT strip other letters (alphanumeric codes exist — [V] S10 #145).
5. **Holdings list fallback**: if `acnt_evlt_remn_indv_tot` is absent, pick the first list-valued key whose items contain `stk_cd` ([V] S14 pattern), and raise an alert.
6. **Cycle reconcile recipe** (each cycle; about 4 calls):
   - kt00018 (`qry_tp=1`, `KRX`) -> positions {code: rmnd_qty, trde_able_qty, pur_pric}
   - kt00001 (`qry_tp=3`) -> cash {entr, d2_entra, ord_alow_amt, 100stk_ord_alow_amt}
   - ka10075 (`0/0/0`) -> open orders
   - ka10076 (`0/0/0`) -> today's fills
   - invariants: `rmnd_qty - trde_able_qty == sum(open sell oso_qty)` per symbol [G, to confirm]; local position == `rmnd_qty`; every local "open" order is in `oso` or has fills covering it in `cntr`; unknown `ord_no` in `oso`/`cntr` (manual HTS/MTS orders) -> flag, never auto-cancel.
   - on mismatch: API is the source of truth for holdings/cash; write a `reconcile_event` row with both snapshots and notify Telegram; halt new buys until resolved or after N consecutive mismatches.
7. **Rate limiter config** default: `{"kt00018": 1/s, "kt00001": 1/s, "kt00004": 1/s, "ka10075": 1/s, "ka10076": 1/s, "*account*": 1/s}`; on rate-limit error (return_code 5 / HTTP 429) back off 1-2 s with jitter and retry (queries are idempotent; never blind-retry order TRs).
8. **Startup guard**: ka00001 account must equal configured account; log masked account (last 2-4 digits only) — never store the full number in decision logs or send it to Telegram/LLM.
9. **Mock vs live**: mock supports KRX only [R] -> keep `dmst_stex_tp="KRX"`; for ka10075/ka10076 `stex_tp="0"` should be probed in mock (fall back to `"1"` if rejected).

---

## 10. Open questions (unverified; resolve with the probe or the official guide)

1. Exact, current official field tables for every TR here (official pages unreachable; search budget exhausted). All [R] tables need a key-diff against live/mock responses.
2. Which 19 account TRs were cut to 1 req/s on 2026-11-12, whether kt00018 is 3/s or 1/s today, and whether the limit is per api-id, per app key, or per account/IP.
3. ka00001 response shape (`acctNo`?) and whether one app key can map to multiple accounts; how Kiwoom's portal binds accounts to app keys in late 2026.
4. ka10076 row granularity (per execution vs cumulative per order) and whether `cntr_pric` is the average or last fill price; whether the price key is `cntr_pric` or `cntr_uv`.
5. ka10075/ka10076 buy/sell discriminator: actual `io_tp_nm` strings (e.g. `+매수`, `-매도`, `매수정정`, `매도취소`) — not confirmed by a live caller in S9.
6. `ord_no` field length (10 vs 20 in different sources) and the actual format returned (7-digit zero-padded in my recall).
7. kt00018 `qry_tp` 1 vs 2 practical difference for a cash-only account; `dmst_stex_tp=SOR` validity (listed by one wrapper, not in my recall of the official doc).
8. Timing semantics: when `rmnd_qty`, `trde_able_qty`, `ord_alow_amt`, `100stk_ord_alow_amt` update relative to order acceptance / fill; behaviour during NXT pre-market (08:00-08:50) and after-market (15:30-20:00) and trade-date attribution (topic of Kiwoom-Securities/Kiwoom-REST-API issue #6; answer not retrieved).
9. Whether kt00001 `qry_tp=3` vs `2` changes `ord_alow_amt` intraday (추정 = includes today's unsettled trades [G]).
10. Whether mock (`mockapi.kiwoom.com`) implements all of these TRs (some ka100xx account TRs may be unsupported in mock) and whether mock numbers are padded identically.
11. Page size and `next-key` format for each list TR; whether an empty list returns `[]`, a missing key, or a non-zero `return_code` with a "조회할 자료가 없습니다" style message.
12. Rate-limit and auth error codes (`return_code` 5 / message code 1700; token errors 8005 etc.) — recall only.

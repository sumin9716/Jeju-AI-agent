# m1 — Korean equity market rules an order engine must encode (as of 2026-12-22)

Scope: KRX (KOSPI / KOSDAQ) and NXT (넥스트레이드) cash-equity rules: sessions, order types per
session, tick sizes, price limits, VI / single-price rules, market alerts and halts, lot size,
settlement, year-end schedule, 수능-day schedule, 2026 and 2027 holiday lists.

## 0. How to read this file

Evidence labels used on every fact:

| Label | Meaning |
|---|---|
| **V** | VERIFIED this session: stated by a source returned by WebSearch (URL cited). NOTE: only the search tool's answer summary + source links were available; the pages themselves could not be opened (direct fetch is blocked in this sandbox). Treat V as "a named source says so", not "I read the primary regulation". |
| **V3** | Verified only by third-party blogs / info sites (weaker than news or broker/exchange pages). |
| **R** | RECALL from model memory (training data up to mid-2026). Not confirmed this session. |
| **G** | GUESS / inference. |

Research limits: 25 WebSearch queries succeeded; the shared search budget was then exhausted, so five
follow-up queries did NOT run (KRX after-market carry-over of unfilled orders, NXT price-limit / halt
linkage, 투자경고 margin-rule change date, official KRX 2027 holiday notice, T+2 / T+1 status). Those
topics are marked R or listed in section 14 (open questions).

**Biggest change versus what older code/blogs assume (all V, see section 2):**
1. KRX opened its own **after-market 16:00-20:00 on 2026-09-14** (continuous matching). The old
   **시간외 단일가 (16:00-18:00, 10-minute auctions, ±10%) was abolished** the same day.
2. KRX **pre-market (07:00-) was postponed to end of 2027** — it does NOT exist in Dec 2026.
3. **노동절 (May 1) and 제헌절 (Jul 17) became statutory public holidays in 2026** (with substitute
   holidays), which changes 2027 dates (2027-05-03, 2027-07-19 closed).
4. NXT added **static VI (±10%)** and switched VI handling to a 2-minute call auction on 2026-09-14.

---

## 1. Quick-reference constants (copy into config; every value is sourced below)

```json
{
  "timezone": "Asia/Seoul",
  "krx": {
    "sessions_normal_day": [
      {"id": "KRX_PRE_CLOSE_PRICE",  "start": "08:30:00", "end": "08:40:00", "match": "prev_close_price_only", "evidence": "V"},
      {"id": "KRX_OPEN_AUCTION",     "start": "08:30:00", "end": "09:00:00", "match": "call_auction_at_end", "random_end_max_sec": 30, "evidence": "V"},
      {"id": "KRX_CONTINUOUS",       "start": "09:00:00", "end": "15:20:00", "match": "continuous", "evidence": "V"},
      {"id": "KRX_CLOSE_AUCTION",    "start": "15:20:00", "end": "15:30:00", "match": "call_auction_at_end", "random_end_max_sec": 30, "evidence": "V"},
      {"id": "KRX_POST_CLOSE_PRICE", "order_accept_from": "15:30:00", "start": "15:40:00", "end": "16:00:00", "match": "today_close_price_only", "evidence": "V (one conflicting source says 15:30-16:00)"},
      {"id": "KRX_AFTER_MARKET",     "start": "16:00:00", "end": "20:00:00", "match": "continuous", "since": "2026-09-14", "evidence": "V"}
    ],
    "removed_sessions": [
      {"id": "KRX_AFTER_HOURS_SINGLE_PRICE", "was": "16:00-18:00, 10-min call auctions, +-10% of close", "abolished": "2026-09-14", "evidence": "V"}
    ],
    "not_yet_existing": [
      {"id": "KRX_PRE_MARKET", "planned": "07:00-08:00 (some reports 07:00-07:50)", "status": "postponed to end of 2027", "evidence": "V"}
    ]
  },
  "nxt": {
    "sessions_normal_day": [
      {"id": "NXT_PRE_MARKET",   "start": "08:00:00", "end": "08:50:00", "match": "continuous", "evidence": "V"},
      {"id": "NXT_MAIN_MARKET",  "start": "09:00:30", "end": "15:20:00", "match": "continuous", "evidence": "V"},
      {"id": "NXT_CLOSE_PRICE",  "order_accept_from": "15:00:00 (per NXT page summary)", "start": "15:30:00", "end": "16:00:00", "match": "KRX_close_price_only", "evidence": "V"},
      {"id": "NXT_AFTER_MARKET", "order_accept_from": "15:30:00", "start": "15:40:00", "end": "20:00:00", "match": "continuous", "evidence": "V"}
    ]
  },
  "price_limit_pct": 30,
  "lot_size_shares": 1,
  "settlement": "T+2 business days (holidays and Dec 31 excluded)",
  "tick_table_stock": [[2000, 1], [5000, 5], [20000, 10], [50000, 50], [200000, 100], [500000, 500], [null, 1000]],
  "tick_table_etf_etn": [[2000, 1], [null, 5]],
  "vi": {"dynamic_pct_kospi200": 3, "dynamic_pct_other": 6, "static_pct": 10, "auction_sec": 120, "random_end_max_sec": 30}
}
```

`tick_table_*` rows are `[upper_bound_exclusive_krw, tick_krw]`; `null` = no upper bound.

---

## 2. KRX trading sessions (normal day, December 2026)

| # | Session (KR name) | Order acceptance | Matching time | Price rule | Evidence |
|---|---|---|---|---|---|
| 1 | 장개시전 시간외 종가매매 | 08:30-08:40 | 08:30-08:40 | previous day's close only | V — economybloc (citing KRX guide) |
| 2 | 시가 단일가 (opening call auction, "동시호가") | 08:30-09:00 | one match at 09:00 (+ random end ≤30 s) | single price; determines the open | V — Kiwoom FAQ, gaejang.com |
| 3 | 정규시장 접속매매 (continuous) | 09:00-15:20 | 09:00-15:20 | price-time priority, ±30% band | V |
| 4 | 종가 단일가 (closing call auction) | 15:20-15:30 | one match at 15:30 (+ random end ≤30 s) | single price; determines the close | V — Kiwoom FAQ |
| 5 | 장종료후 시간외 종가매매 | 15:30-16:00 | 15:40-16:00 | today's close only | V — economybloc table "15:40~16:00, 접수 15:30~16:00"; sedaily (Jan-4 article) "15:40~16:00" |
| 6 | **KRX 애프터마켓** (new 2026-09-14) | from 16:00 (earlier acceptance unknown) | 16:00-20:00 | continuous matching, ±30% of previous close (same band as the regular session) | V — hankyung, fnnews, seoulfn, mediapen, wowtv (2026-09-09) |
| 7 | 대량·바스켓매매 (block) | — | pre-open (R: 08:00-09:00) and post-close until 20:00 (inferred from the 수능-day notice "16:40-20:00" = normal 15:40-20:00) | negotiated | G/V-partial; not relevant to a retail agent |

Conflicts recorded:
- Session 5: insight.co.kr describes "30 minutes of close-price trading after the regular session, then
  after-market" and one blog says 15:30-16:00; economybloc (citing KRX), sedaily and another blog say
  15:40-16:00 with order acceptance from 15:30. Use: **accept from 15:30, fills 15:40-16:00**.
- Expected-match-price (예상체결가) display in the opening auction: Kiwoom FAQ says **from 08:50 since
  2025-03-04** ("KRX 제도 변경에 따라 3월 4일부터 예상체결가격은 08:50 이후 공표"); an older Mirae Asset page
  says 08:40. Use 08:50-09:00. Closing auction shows the expected price for the whole 15:20-15:30 (V3).
- Some blogs claim the KRX pre-market (07:00-07:50) started on 2026-09-14. News on 2026-06-19
  (businesspost, etoday, nate/Yonhap, newspim) says KRX **postponed the pre-market to end-2027** and
  kept only the after-market for 2026-09-14. The 2027-01-04 opening-day notices also mention no KRX
  pre-market. Treat KRX pre-market as non-existent in Dec 2026.

### 2.1 KRX after-market details (since 2026-09-14) — all V unless marked

| Item | Rule | Source |
|---|---|---|
| Hours | 16:00-20:00, 4 h | hankyung 2026090941896, fnnews 202609091808392985 |
| Matching | continuous (접속매매), immediate fill when prices cross | hankyung 202609043639i |
| Replaced | 시간외단일가 (16:00-18:00, 10-min auctions, ±10% of close) abolished | hankyung dictionary, mediapen |
| Eligible | KOSPI and KOSDAQ stocks + DR | hankyung, tradersunion |
| Excluded | **ETF, ETN**, KONEX, stocks with no trade in that day's regular session, 관리종목, 투자경고종목, 투자위험종목, 정리매매종목 ("market-management" names) | hankyung, mediapen |
| Order types | **지정가, 최우선지정가, 최유리지정가 only. No 시장가.** | mediapen / seoulfn summaries |
| Price band | ±30% of previous close (same as regular session) | hankyung 202609043639i |
| Safeguards | VI and short-sale rules same as regular session; dedicated after-market market making for illiquid names | mediapen |
| Official close | the official closing price / next-day base price is still the 15:30 regular-session close | V3 (korea-hotnews blog) |
| Settlement | T+2, same as regular session | mediapen |
| Routing | KRX and NXT after-markets run at the same time 16:00-20:00; if the investor names no venue the broker routes by its best-execution policy (SOR) | mediapen |
| Unfilled regular-session orders carried into the after-market? | **UNKNOWN** (search budget ran out) | — |
| IOC/FOK allowed? opening mechanism at 16:00? | **UNKNOWN** | — |

Implication: an engine that used the old 시간외단일가 (Kiwoom order type "81 시간외단일가" — R) must not
send it after 2026-09-14; how Kiwoom's REST order TR addresses the KRX after-market (which `trde_tp`
/ `dmst_stex_tp` value) must be taken from the Kiwoom spec notes, not from this file.

### 2.2 Call-auction mechanics (R unless marked)

- Random end (임의종료): the end of every call auction (open, close, VI auction, 정리매매, 단기과열) is
  extended by a random time **within 30 seconds**; it always applies (V — Kiwoom FAQ). So the open
  can print up to 09:00:30 and the close up to 15:30:30. During a closing random end, 시간외
  orders entered before the close is fixed can be rejected (V — Mirae Asset page).
- Market orders are accepted in the opening/closing auctions (R). 조건부지정가 = limit order that
  converts to a market order in the closing auction if unfilled (R).
- Orders entered 08:30-09:00 all have equal time priority only when the open hits the limit price
  (true "동시호가" case); otherwise price-time priority applies (R).

---

## 3. NXT (넥스트레이드, ATS) sessions and order types

NXT official page summary (V — nextrade.co.kr/marketOverview, nextrade.co.kr/transactionSys; broker
guides from Samsung, Shinhan, Daol, Kiwoom booklet):

| Session | Order acceptance | Matching | Method | Evidence |
|---|---|---|---|---|
| 프리마켓 | 08:00-08:50 | 08:00-08:50 | continuous (no opening call auction — R; consistent with the "1-share limit-up print" incidents reported in Aug 2026) | V |
| (pause) | 08:50-09:00:30 | none | NXT stops while KRX runs its opening auction (R) | R |
| 메인마켓 | 09:00:30-15:20 | 09:00:30-15:20 | continuous | V |
| (pause) | 15:20-15:30 | none | KRX closing auction | R |
| 종가매매시장 | 15:00-16:00 per NXT page summary (news: 15:30-16:00) | 15:30-16:00 | fills at **that day's KRX regular-session close**; no fill if KRX had no close | V |
| 애프터마켓 | from 15:30 | **15:40-20:00** | 15:30-15:40 order collection (single-price open — V3), then continuous | V |

### 3.1 Order types allowed per NXT session

| Order type | Pre 08:00-08:50 | Main 09:00:30-15:20 | 15:30-15:40 collection | After 15:40-20:00 | 종가매매 | Evidence |
|---|---|---|---|---|---|---|
| 지정가 (limit) | yes | yes | yes (only type) | yes | yes (only type) | V |
| 최유리지정가 | yes | yes | no | yes | no | V (broker/third-party table) |
| 최우선지정가 | yes | yes | no | yes | no | V (same) |
| 시장가 (market) | **no** | yes | no | **no** | no | V |
| 중간가 (mid-point) | no | yes | no | no | no | V |
| 스톱지정가 (stop-limit) | no | yes | no | no | no | V |
| IOC / FOK conditions | (unknown) | yes ("시장가 IOC/FOK") | no | (unknown) | **no** | V for main and 종가매매 |

- Conflict: one consumer guide says "pre/after-market accept 지정가 only". The broker-level table
  (지정가 + 최유리 + 최우선 in pre/after) is more specific. **Safe engine policy: send plain 지정가 only
  outside the main session** (satisfies both).
- 종가매매시장: price cannot be amended; only full/partial cancel before the fill (V — NXT page).
- Unfilled orders: one third-party source says pre-market and after-market orders are auto-cancelled
  at the end of their session and do not roll into the next session (V3). R (uncertain): brokers
  expose a per-order "participate in after-market" option. **Treat as unknown; the engine must
  re-query open orders at each session boundary instead of assuming carry-over or cancellation.**

### 3.2 Other NXT rules

| Item | Rule | Evidence |
|---|---|---|
| Tick size | same table as KRX | R |
| Price limit | ±30% of the KRX previous close (base price); pre-market base = previous close | R + V-partial (etoday 2620040: "프리마켓 개장 직후에는 전일 종가가 기준가격") |
| Dynamic VI | KOSPI200 constituents ±3%, others ±6% versus the last trade | V — ebn 1722382, etoday 2620040 |
| Static VI (new **2026-09-14**) | ±10% versus the last single-price auction price; if none, versus the base price | V — same |
| VI handling (from 2026-09-14) | both VI types: 2 minutes of order collection then a **single-price auction** (before: 2-minute full stop then continuous resumes) | V (announced 2026-08-31; post-launch confirmation not found) |
| Universe | started at 796 names (Mar 2025); 700 → **650 from 2026-02-12**; a later report says **603** after repeated volume-cap suspensions (11 suspension decisions) | V — hankyung 2026020938116, mt.co.kr, jkn |
| Volume caps | NXT 6-month average volume ≤ **15%** of the whole market; per-symbol ≤ **30%** of the KRX volume in that symbol; breach → symbol removed/suspended on NXT | V |
| ETF/ETN on NXT | not confirmed | unknown |
| Holidays | same closure days as KRX (both declared 2026-12-31) | V — mediapen 1145473 |
| Settlement | T+2, netted with KRX trades | R |
| KRX halt / 관리종목 / 투자경고·위험 | symbol also not tradable on NXT | R |

Engine consequence: a symbol can silently drop out of NXT (quarterly review or volume-cap
suspension). Never hard-code NXT eligibility; read it from the broker's symbol master each morning.

---

## 4. Order types on KRX (regular session)

V (hankyung 2025022739976, sedaily, ebn, KCMI summary of the 2025-02-05 rule amendment, effective 2025-03-04):
market order (시장가) plus four limit variants — 지정가(일반), 최우선지정가, 최유리지정가, 조건부지정가 — and two
types added on **2025-03-04**: **중간가호가** (pegged to the midpoint of best bid/ask) and **스톱지정가호가**
(becomes a limit order when the stop price is touched).

R: IOC / FOK conditions can be attached to 지정가, 시장가 and 최유리지정가 during continuous trading.

Recommended minimal set for the agent: 지정가 (default) and 시장가 only in KRX continuous session;
지정가 only everywhere else.

---

## 5. Tick size (호가가격단위)

### 5.1 Stocks — KOSPI, KOSDAQ and KONEX share one table since 2023-01-25

V — broker notices (Daishin, Hanwha, Yuanta, Samsung) and etoday 2213548, newdaily 2023-01-17.

| Price P (KRW) | Tick (KRW) |
|---|---|
| P < 2,000 | 1 |
| 2,000 ≤ P < 5,000 | 5 |
| 5,000 ≤ P < 20,000 | 10 |
| 20,000 ≤ P < 50,000 | 50 |
| 50,000 ≤ P < 200,000 | 100 |
| 200,000 ≤ P < 500,000 | 500 |
| 500,000 ≤ P | 1,000 |

(2023 change: 1,000-2,000 went 5→1; 10,000-20,000 went 50→10; 100,000-200,000 went 500→100.)
Still described as current in a 2026 guide (V3).

### 5.2 ETF / ETN

V — KB Securities notice 2023-12-08, edaily, KCMI: since **2023-12-11**

| Price P (KRW) | Tick (KRW) |
|---|---|
| P < 2,000 | 1 |
| 2,000 ≤ P | 5 |

### 5.3 ELW

5 KRW flat regardless of price — V3 (one blog) + R. Not needed if the agent never trades ELW.

### 5.4 Reference implementation

```python
STOCK_TICKS = [(2_000, 1), (5_000, 5), (20_000, 10), (50_000, 50),
               (200_000, 100), (500_000, 500), (None, 1_000)]
ETP_TICKS = [(2_000, 1), (None, 5)]

def tick_size(price: int, is_etp: bool) -> int:
    for upper, tick in (ETP_TICKS if is_etp else STOCK_TICKS):
        if upper is None or price < upper:
            return tick
    raise AssertionError

def round_to_tick(price: int, is_etp: bool, side: str) -> int:
    """BUY rounds down, SELL rounds up (never worse than the intended limit)."""
    t = tick_size(price, is_etp)
    lo = price - price % t
    if side == "BUY" or lo == price:
        return lo
    hi = lo + t
    return hi - hi % tick_size(hi, is_etp)  # crossing into a coarser band
```

A price that is not a multiple of its band's tick is rejected by the exchange. The tick is decided
by the **order price**, not by the last trade.

---

## 6. Daily price limit (가격제한폭)

| Rule | Value | Evidence |
|---|---|---|
| Normal stocks, ETF, ETN | ±30% of the base price (기준가격 = previous close, adjusted on ex-rights/ex-dividend days) | V — newsway 2026-08-14, 3o3campus |
| Since | 2015-06-15 (was ±15%) | R |
| New listing, first day | base = IPO price; allowed range **60% to 400% of the IPO price** (since 2023-06-26); normal ±30% from day 2 | V — khan 202304131206001, Samsung notice |
| 정리매매 (delisting liquidation) | no price limit | V3 + newsway (KRX official named it as an exception) |
| Leveraged / inverse ETF·ETN | band multiplied by the leverage factor (2x → ±60%) | R (sources only say "different standard applies") |
| KRX after-market 16:00-20:00 | same ±30% of previous close | V |
| NXT all sessions | ±30% of the KRX base price | R |

Computation of the limit prices (R — do not rely on it for exactness): width = base × 0.3 truncated
to the tick of the base price; upper = base + width rounded DOWN to the tick of its own band; lower =
base − width rounded UP to its tick. **Preferred: read the upper/lower limit prices from the broker
quote API** (Kiwoom basic-info TR returns them — R: fields `upl_pric`, `lst_pric`, `base_pric` on
ka10001; confirm in the Kiwoom spec notes) and validate every order price against them.

Pre-trade check: `lower_limit <= price <= upper_limit` and `price % tick_size(price) == 0`.

---

## 7. Volatility interruption (변동성완화장치, VI) and single-price rules

### 7.1 KRX VI

| Type | Trigger | Reference price | Effect | Evidence |
|---|---|---|---|---|
| 동적 VI (dynamic) | a single order would move the price ≥ **3%** (KOSPI200 constituents) or ≥ **6%** (other KOSPI stocks, all KOSDAQ) | the last trade price | continuous trading in that symbol switches to a **2-minute call auction**, then random end ≤30 s, then continuous resumes | V3 (several) + V for the 3%/6% numbers via NXT news (ebn, etoday) |
| 정적 VI (static) | price moves ≥ **10%** | the last single-price auction price (normally the opening price; resets after each call auction); base price if none | same 2-minute call auction | V3 + V (NXT news describes the same definition) |
| Dynamic VI in closing auction / (former) 시간외단일가 | lower thresholds (R: 2% KOSPI200 / 4% others in the closing auction) | — | auction extended | R |
| During opening auction | static VI can extend the opening auction by 2 minutes | base price | — | R |

Operational facts:
- Practical resume time is about 2 min 10 s to 2 min 30 s after the trigger (V3).
- The triggering order does not trade at the breaching price; orders rest in the auction book (R).
- Orders can be entered, amended and cancelled during a VI auction (R). Market orders entered during
  the auction participate at the auction price (R).
- VI applies in the KRX after-market the same way as in the regular session (V — mediapen).
- VI has no daily count limit per symbol (R).
- Real-time detection: Kiwoom WebSocket has a VI trigger/release real-time item (R: type `1h`
  "VI발동/해제"); confirm in the Kiwoom spec notes.

Engine policy suggestion: on VI for a symbol → pause new entries in that symbol, keep protective
exits as limit orders, re-evaluate after release; never send market orders into a VI auction.

### 7.2 Symbols that trade by periodic call auction all day

| Category | Matching | Evidence |
|---|---|---|
| 단기과열종목 | **30-minute** call auctions for **3 trading days** | V — fnnews / kwatch summaries |
| 정리매매종목 | 30-minute call auctions, **7 trading days**, no price limit | V — easylaw, broker pages |
| 초저유동성종목 | **10-minute** call auctions in the regular session; margin 100%, no credit | V — Samsung notice (2016-era; current status not re-confirmed) |
| 투자경고/위험 with further surge | 1-day trading halt (see section 8) | V / R |

Policy: exclude all of these from the tradable universe.

### 7.3 Market-wide circuit breakers and sidecar (V3 — KB Asset Mgmt, Toss Bank, several 2026 guides)

| Stage | Trigger (KOSPI or KOSDAQ index vs previous close, lasting 1 minute) | Effect |
|---|---|---|
| CB 1 | −8% | all trading halts 20 min, then a 10-min call auction, then continuous |
| CB 2 | −15% and ≥1% below the CB1 trigger level | same: 20 min halt + 10 min auction |
| CB 3 | −20% and ≥1% below the CB2 trigger level | market closes for the day immediately |

- CB 1 and 2 cannot trigger after 14:50 (40 minutes before the close); CB 3 can trigger until the
  close (most sources; one outlier says 14:20). Each stage once per day (R).
- Sidecar: KOSPI200 futures ±5% (KOSDAQ150 futures ±6%) for 1 minute → **program-trading** orders
  suspended 5 minutes; ordinary orders unaffected. Sources disagree on "once per day" vs "once per
  direction per day".
- 2026 was extremely volatile: a 2026-07-29 article counts the 9th KOSPI circuit breaker and 23rd
  sell-side sidecar of the year (V3). **Market-wide halts are a realistic case, not a corner case.**
- During a CB halt new orders are not accepted and existing orders can only be cancelled (R).
- NXT follows KRX market-wide halts (R).

---

## 8. Market alerts, 관리종목, halts — and what they do to orders

Three-step market-alert system (시장경보제도) — V: easylaw.go.kr (government), newsway 2026-07-24,
kwatch, Kiwoom HTS help 0154:

| Status | Trading restriction | Engine action |
|---|---|---|
| 투자주의종목 (stage 1) | none; 1-day flag only | allow, log a warning |
| 투자경고종목 (stage 2) | no credit/margin loans (금융투자업규정 4-30②1); not accepted as collateral (대용증권); buy needs **100% cash margin**; further surge after designation → **1-day halt** (R: +40% over 2 days) | block new BUY; allow SELL |
| 투자위험종목 (stage 3) | all stage-2 restrictions; **halted for 1 day on the designation day**; further surge → another 1-day halt | block BUY; allow SELL when not halted |
| 단기과열종목 (separate regime) | 3 trading days of 30-minute call auctions | block BUY |
| 관리종목 | no credit; 100% margin (no 미수); trading may be halted on designation (sources differ: "1 day" vs "may be halted"); matching method itself unchanged | block BUY; allow SELL |
| 투자주의환기종목 (KOSDAQ) | credit restricted | block BUY (R) |
| 정리매매 | 7 days, 30-min auctions, no price limit | block BUY; SELL by limit only, manual approval |
| 매매거래정지 (halt) | orders rejected for the whole halt | block everything; alert; keep holding flagged "untradable" |
| 초저유동성 | 10-min auctions | block BUY |

Conflict to track: fnnews 202605071527362634 (2026-05-07) reports KRX was amending rules to **remove
투자경고/투자위험 names from the mandatory 100% margin rule** (so 미수 buying becomes possible), while
newsway (2026-07-24) still describes the 100% cash-margin rule as current. Effective date of the
amendment not established. It does not matter for a cash-only agent: keep blocking buys.

Extended-hours consequences (V): 관리종목, 투자경고, 투자위험, 정리매매 names are **excluded from the KRX
after-market**; R: they are also not tradable on NXT.

Common halt reasons (R): disclosure pending (조회공시 미응답, 중요내용 공시 — typically 30 min to 1
day), 불성실공시, capital reduction / split / merger (multi-day), audit-opinion problems, 상장폐지
사유 발생, 투자위험 designation, unusual surge after 투자경고. A halt can start intraday.

Where the flags come from (R — confirm in the Kiwoom spec notes): the Kiwoom symbol-master TR
(ka10099 종목정보 리스트) carries `state` (free text containing e.g. "관리종목", "증거금100%", "거래정지")
and `orderWarning` (0 none, 2 정리매매, 3 단기과열, 4 투자위험, 5 투자경고, 1 ETF 투자주의), plus
`auditInfo` ("투자주의환기종목" etc.). Refresh every pre-market run and re-check before each order.

---

## 9. Lot size (매매수량단위)

| Instrument | Lot | Evidence |
|---|---|---|
| KOSPI / KOSDAQ / KONEX stocks, ETF, ETN | **1 share** in every session | R (unified to 1 share in 2014; no source hit this session) |
| ELW | 10 | R |
| Fractional (소수점) domestic shares | broker-internal service, not available through the normal order API | R |

Other quantity guards (R): KRX rejects single orders above a per-symbol size threshold (호가수량
한도, e.g. > 5% of listed shares); brokers add their own max order amount. Keep an engine-side cap far
below this.

---

## 10. Settlement (결제) — T+2

- Cash equities settle on **T+2 business days** (보통결제); KRX after-market and NXT trades also T+2
  (V — mediapen for after-market).
- Business day = not Saturday/Sunday, not a market holiday, and **not the year-end closure day**:
  2026-12-31 is "excluded from settlement days" (V — all Dec-17 notices).
- Sale proceeds are withdrawable on T+2; they can be reused for buying immediately on T (R). Shares
  bought on T can be sold on T (R). The Kiwoom deposit TR exposes D+1 / D+2 예수금 separately (R).
- T+1 migration: discussed by regulators, not in force as far as found (R; search for status did
  not run).

T+2 table around year-end 2026 (computed from the verified calendar):

| Trade date | Settlement date |
|---|---|
| Tue 2026-12-22 | Thu 2026-12-24 |
| Thu 2026-12-24 | Tue 2026-12-29 |
| Mon 2026-12-28 | Wed 2026-12-30 (last settlement day of 2026) |
| Tue 2026-12-29 | Mon 2027-01-04 |
| Wed 2026-12-30 | Tue 2027-01-05 |
| Mon 2027-01-04 | Wed 2027-01-06 |

Dividend consequence (V — fnnews 202612171525022540, alphabiz): for companies whose record date is
end of December, **ex-dividend date = 2026-12-29; buy by 2026-12-28** to be on the register. On
12-29 the base price of some stocks is adjusted; expect gap-downs in high-yield names. (Many
companies now set record dates after the March AGM instead — R.)

---

## 11. Year-end 2026 / New-year 2027 schedule (V — KRX and NXT notices of 2026-12-17)

Sources: fnnews 202612171525022540, hankyung 2026121757076, sedaily 20127818, mediapen 1145473,
etoday 2662324 / 2662103, metroseoul 20261217500187, digitaltoday 723374, pinpointnews 515104.

| Date | KRX | NXT |
|---|---|---|
| Wed **2026-12-30** | last trading day, normal hours (incl. after-market to 20:00 — no source reports a change) | last trading day |
| Thu **2026-12-31** | **closed** (year-end closure; also not a settlement day) | closed |
| Fri 2027-01-01 | closed (New Year) | closed |
| Sat-Sun 01-02/03 | weekend | weekend |
| Mon **2027-01-04** | first trading day, **delayed open** (opening ceremony) | first trading day, delayed |

2027-01-04 timetable:

| Venue / session | Normal | 2027-01-04 | Evidence |
|---|---|---|---|
| KRX 장개시전 시간외 종가 | 08:30-08:40 | **09:30-09:40** | V — fnnews |
| KRX opening auction order acceptance | 08:30-09:00 | **09:30-10:00** | G (shifted 1 h, consistent with the above) |
| KRX regular session | 09:00-15:30 | **10:00-15:30** (close NOT delayed) | V |
| KRX closing auction | 15:20-15:30 | 15:20-15:30 | V (close unchanged) |
| KRX 장종료후 시간외 종가 | 15:40-16:00 | 15:40-16:00 (unchanged) | V — sedaily |
| KRX after-market | 16:00-20:00 | 16:00-20:00 (unchanged) | V — sedaily; others say "post-close markets run as usual" |
| NXT pre-market | 08:00-08:50 | **not operated** | V — etoday 2662103, metroseoul |
| NXT main market | 09:00:30-15:20 | **10:00:30-15:20** | V |
| NXT 종가매매시장 | 15:30-16:00 | 15:30-16:00 (unchanged) | V |
| NXT after-market | accept 15:30, trade 15:40-20:00 | unchanged | V |
| Derivatives regular session | 08:45-15:45 | 09:45-15:45 | V (not used by this agent) |

Derivatives night session: the one starting 2026-12-30 18:00 runs; the one that would start
2026-12-31 18:00 is closed (V).

Scheduler implications:
- Pre-market job on 2027-01-04 must run for a 10:00 open (e.g. 09:10, not 08:10); intraday loop
  must not start at 09:00; NXT pre-market orders must not be sent.
- There is NO early close in Korea on any day; on delayed-open days only the open moves (Jan first
  session) or everything shifts by one hour (수능 day, section 12).
- General rule (R, KRX business regulation): closure days = Saturdays, Sundays, public holidays
  under the 관공서 공휴일 규정 (incl. substitute and temporary holidays and nationwide election
  days), 근로자의 날/노동절 (May 1), and Dec 31 (if Dec 31 is a holiday or weekend, the last
  preceding business day is the year-end closure). The first trading day of the year opens at 10:00.

---

## 12. 수능 (CSAT) day — everything shifts +1 hour

2026 instance: **Thu 2026-11-19** (already past). V — KRX/NXT notices of 2026-11-05: fnnews
202611051033061345, etoday 2650049, ddaily 2026111909151288345, bizwatch 2026/11/05/0014,
heraldcorp 10942032, digitaltoday 712821.

| Venue / session | Normal | 수능 day | Evidence |
|---|---|---|---|
| KRX regular session | 09:00-15:30 | **10:00-16:30** | V |
| KRX pre-open 시간외 종가 | 08:30-08:40 | 09:30-09:40 | G (stated generally: "pre-open and post-close off-hours markets also shift 1 hour") |
| KRX closing auction | 15:20-15:30 | 16:20-16:30 | G (shift) |
| KRX post-close 시간외 종가 | 15:40-16:00 | 16:40-17:00 | G (shift; block/basket confirmed 16:40-20:00) |
| KRX after-market | 16:00-20:00 | **17:00-20:00** (end NOT shifted → 3 h) | V |
| NXT pre-market | 08:00-08:50 | **not operated** | V |
| NXT main market | 09:00:30-15:20 | **10:00:30-16:20** | V |
| NXT after-market | accept 15:30, trade 15:40-20:00 | accept **16:30**, trade **16:40-20:00** | V — ddaily |
| Derivatives (equity/rates) | 08:45-15:45 | 09:45-16:45 | V |

Next instance: the 2028학년도 수능 falls in November 2027 — expected **Thu 2027-11-18** (R/G: third
Thursday of November; confirm when KRX publishes the notice about two weeks before). Difference
from 2027-01-04: on 수능 day the close is ALSO delayed (16:30); on the first trading day only the
open is delayed (close stays 15:30).

---

## 13. Market holidays

Closure rule: weekends + public holidays (incl. substitutes, temporary holidays, nationwide election
days) + May 1 + Dec 31. KRX and NXT close on the same days (V for 2026-12-31).

### 13.1 2026 — 17 weekday closures (all dates already fixed)

V — list from kospi24.com, todaystk.kr, glasswallet.com, traderda.com, ant.wiki (third-party, mutually
consistent); 06-03 and 07-17 confirmed by KRX announcement via hankyung 2026052094456 and dailian
1646567; 12-31 confirmed by the Dec-17 notices.

| Date | Day | Reason |
|---|---|---|
| 2026-01-01 | Thu | 신정 New Year |
| 2026-02-16 | Mon | 설날 연휴 |
| 2026-02-17 | Tue | 설날 |
| 2026-02-18 | Wed | 설날 연휴 |
| 2026-03-02 | Mon | 삼일절 substitute (3/1 is Sunday) |
| 2026-05-01 | Fri | 노동절 (근로자의 날) |
| 2026-05-05 | Tue | 어린이날 |
| 2026-05-25 | Mon | 부처님오신날 substitute (5/24 is Sunday) |
| 2026-06-03 | Wed | 전국동시지방선거 (local election day) |
| 2026-07-17 | Fri | 제헌절 (public holiday again from 2026) |
| 2026-08-17 | Mon | 광복절 substitute (8/15 is Saturday) |
| 2026-09-24 | Thu | 추석 연휴 |
| 2026-09-25 | Fri | 추석 |
| 2026-10-05 | Mon | 개천절 substitute (10/3 is Saturday) |
| 2026-10-09 | Fri | 한글날 |
| 2026-12-25 | Fri | 성탄절 |
| 2026-12-31 | Thu | 연말 휴장 (year-end closure; not a settlement day) |

Weekend holidays with no weekday effect: 현충일 06-06 (Sat, no substitute), 추석 연휴 09-26 (Sat).
Trading days in 2026: 244 (computed). Remaining 2026 sessions from today: 12-22, 12-23, 12-24,
12-28, 12-29, 12-30.
Special-hours days in 2026: 01-02 (first session, 10:00 open — R), 11-19 (수능, 10:00-16:30 — V).

### 13.2 2027 — 16 weekday closures (PROJECTED: official KRX list not confirmed found)

Basis: V — 2027 월력요항 press release (우주항공청, korea.kr newsId 156768474) as summarised by search:
substitute holidays in 2027 are exactly 02-09, 05-03, 07-19, 08-16, 10-04, 10-11, 12-27; 설날 연휴
02-06~02-08; 현충일 06-06 is a Sunday with no substitute; no holidays in November. Market lists at
economybloc.com/article/130891, ant.wiki, stockanatomy.com, tools.mayalibrarywiki.com agree on 16
days and label them "before the exchange's official announcement / scheduled".

| Date | Day | Reason |
|---|---|---|
| 2027-01-01 | Fri | 신정 |
| 2027-02-08 | Mon | 설날 연휴 (설날 is Sun 02-07; holiday 02-06~02-08) |
| 2027-02-09 | Tue | 설날 substitute |
| 2027-03-01 | Mon | 삼일절 |
| 2027-05-03 | Mon | 노동절 substitute (5/1 is Saturday) — see conflict note |
| 2027-05-05 | Wed | 어린이날 |
| 2027-05-13 | Thu | 부처님오신날 |
| 2027-07-19 | Mon | 제헌절 substitute (7/17 is Saturday) |
| 2027-08-16 | Mon | 광복절 substitute (8/15 is Sunday) |
| 2027-09-14 | Tue | 추석 연휴 |
| 2027-09-15 | Wed | 추석 |
| 2027-09-16 | Thu | 추석 연휴 |
| 2027-10-04 | Mon | 개천절 substitute (10/3 is Sunday) |
| 2027-10-11 | Mon | 한글날 substitute (10/9 is Saturday) |
| 2027-12-27 | Mon | 성탄절 substitute (12/25 is Saturday) |
| 2027-12-31 | Fri | 연말 휴장 → last trading day of 2027 is Thu 2027-12-30 |

Trading days in 2027: 245 (computed from this list).

Notes and risks for 2027:
- **Conflict on 2027-05-03**: one April-2026 report quotes the Ministry of Employment and Labor saying
  노동절 is not subject to substitute holidays, while other reports (segye 20260429502866, wowtv) say
  "노동절 and 제헌절 get substitute holidays when they fall on a weekend", and the 2027 월력요항 summary
  lists 05-03 as a substitute holiday. The 월력요항 is the later and more authoritative source →
  treat 2027-05-03 as closed, but re-confirm.
- **Elections**: no nationwide election is scheduled in 2027 (R: next general election April 2028;
  next presidential election March 2030). A search specifically for a 2027-03-03 presidential
  election found nothing. By-elections are not holidays. An unscheduled election or a government
  **임시공휴일** would add a closure with weeks of notice → the calendar must be editable at runtime.
- Special-hours days: **2027-01-04 open 10:00** (V); 수능 day expected 2027-11-18 (R/G).
- A GitHub issue title found in search ("2027년 공식 KRX 캘린더 스냅샷 갱신") suggests an official KRX
  2027 calendar is already published; it could not be opened.

### 13.3 Machine-readable calendar

```json
{
  "closed": {
    "2026": ["2026-01-01","2026-02-16","2026-02-17","2026-02-18","2026-03-02","2026-05-01",
             "2026-05-05","2026-05-25","2026-06-03","2026-07-17","2026-08-17","2026-09-24",
             "2026-09-25","2026-10-05","2026-10-09","2026-12-25","2026-12-31"],
    "2027": ["2027-01-01","2027-02-08","2027-02-09","2027-03-01","2027-05-03","2027-05-05",
             "2027-05-13","2027-07-19","2027-08-16","2027-09-14","2027-09-15","2027-09-16",
             "2027-10-04","2027-10-11","2027-12-27","2027-12-31"]
  },
  "non_settlement_extra": ["2026-12-31", "2027-12-31"],
  "special_hours": {
    "2026-11-19": {"reason": "CSAT", "krx_regular": ["10:00","16:30"], "krx_after": ["17:00","20:00"],
                   "nxt_pre": null, "nxt_main": ["10:00:30","16:20"], "nxt_after": ["16:40","20:00"]},
    "2027-01-04": {"reason": "first trading day", "krx_pre_close_price": ["09:30","09:40"],
                   "krx_regular": ["10:00","15:30"], "krx_after": ["16:00","20:00"],
                   "nxt_pre": null, "nxt_main": ["10:00:30","15:20"], "nxt_after": ["15:40","20:00"]},
    "2027-11-18": {"reason": "CSAT (EXPECTED, unconfirmed)", "krx_regular": ["10:00","16:30"]}
  },
  "status": {"2026": "final", "2027": "projected from public-holiday rules; confirm with KRX notice"}
}
```

Design advice: ship this as a data file (or DB table) editable from the dashboard / Telegram, fail
closed for any year with no entry, and add a live sanity check each morning — if the broker reports
the market as not open (no opening auction data, or a market-status real-time event says closed)
skip the day and alert.

---

## 14. Open questions / not verified

1. KRX after-market: are unfilled regular-session orders carried over, cancelled, or opt-in? When
   does order acceptance start (15:30? 15:40? 16:00)? Is there an opening auction at 16:00? IOC/FOK?
2. Which Kiwoom REST order parameters select KRX after-market vs NXT after-market vs SOR, and which
   legacy order-type codes (시간외단일가) were retired on 2026-09-14 — see Kiwoom spec notes.
3. NXT: carry-over of unfilled orders between pre → main → after sessions (sources conflict);
   IOC/FOK in pre/after sessions; whether ETFs are tradable on NXT; current universe size (650 in
   Feb 2026, later ~603).
4. NXT: exact price-limit base, tick table identity with KRX, and halt/circuit-breaker linkage
   (recall only).
5. Official KRX 2027 closure list (expected in a KRX notice in December 2026) — especially
   2027-05-03 (노동절 substitute) — and the 2027 수능 date/time notice.
6. Effective date of the rule change removing 투자경고/투자위험 names from the mandatory 100% margin.
7. Exact KRX formula for limit-up/limit-down rounding and the leveraged-ETF band (recall only) —
   mitigated by reading limit prices from the quote API.
8. Dynamic-VI thresholds in the closing auction and in the KRX after-market (recall 2%/4% for the
   closing auction; after-market said to be "same as regular session").
9. Current status of 초저유동성 10-minute auction regime (source is a 2016-era notice).
10. Whether the last trading day 2026-12-30 has any shortened extended-hours session (no source
    reports a change; assumed normal).
11. Lot size = 1 share and T+2 mechanics are standard knowledge but had no direct source hit.

---

## 15. Source list (all from WebSearch result links, 2026-12-22)

Year-end / new year:
- https://www.fnnews.com/news/202612171525022540
- https://www.hankyung.com/article/2026121757076
- https://m.sedaily.com/article/20127818
- https://www.mediapen.com/news/view/1145473
- https://www.etoday.co.kr/news/view/2662324
- https://www.etoday.co.kr/news/view/2662103
- https://www.metroseoul.co.kr/article/20261217500187
- https://www.digitaltoday.co.kr/news/articleView.html?idxno=723374
- https://www.pinpointnews.co.kr/news/articleView.html?idxno=515104
- https://kr.investing.com/news/stock-market-news/article-2212638

KRX extended hours (after-market launch, pre-market postponement):
- https://www.hankyung.com/article/2026090941896
- https://www.hankyung.com/article/202609043639i
- https://www.fnnews.com/news/202609091808392985
- https://www.seoulfn.com/news/articleView.html?idxno=637594
- https://www.mediapen.com/news/view/1122435
- https://www.wowtv.co.kr/NewsCenter/News/Read?articleId=A202609090523
- https://www.insight.co.kr/news/573089
- https://dic.hankyung.com/economy/view/?seq=8946
- https://www.businesspost.co.kr/BP?command=article_view&num=440453
- https://www.etoday.co.kr/news/view/2595443
- https://www.newspim.com/news/view/20260619000738
- https://www.kbmaeil.com/article/20260114500120
- https://economybloc.com/article/125530/

NXT:
- http://nextrade.co.kr/marketOverview/content.do
- https://nextrade.co.kr/transactionSys/content.do
- https://ocrw.kiwoom.com/pdf/guide/Kiwoom_Securities_Alternative_Exchange_Guide_Booklet_Single-Sided.pdf
- https://open.shinhansec.com/mobilealpha/html/CS/NXTPolicyGuide_v2.html
- https://www.daolsecurities.com/customer/task/BizNxtInfo.jsp
- https://www.samsungpop.com/common.do?cmd=down&saveKey=upload.file&contentType=text%2Fhtml&inlineYn=Y&fileName=sfn25_nxt_info.html
- https://www.ebn.co.kr/news/articleView.html?idxno=1722382
- https://www.etoday.co.kr/news/view/2620040
- https://www.hankyung.com/article/2026020938116
- https://www.mt.co.kr/stock/2026/02/09/2026020910542244909
- https://news.jkn.co.kr/post/1040069
- https://v.daum.net/v/20250223181936388

수능 day:
- https://www.fnnews.com/news/202611051033061345
- https://www.etoday.co.kr/news/view/2650049
- https://www.ddaily.co.kr/page/view/2026111909151288345
- https://news.bizwatch.co.kr/article/market/2026/11/05/0014
- https://mbiz.heraldcorp.com/article/10942032
- https://www.digitaltoday.co.kr/news/articleView.html?idxno=712821

Holidays:
- https://www.hankyung.com/article/2026052094456
- https://www.dailian.co.kr/news/view2/1646567/
- https://www.kospi24.com/guide/krx-holidays-2026
- https://todaystk.kr/market-holidays
- https://www.ant.wiki/schedule/market
- https://economybloc.com/article/130891/
- https://stockanatomy.com/calendar/market-holidays
- https://tools.mayalibrarywiki.com/2027-stock-market-calendar
- https://m.korea.kr/briefing/pressReleaseView.do?newsId=156768474
- https://www.segye.com/newsView/20260429502866
- https://www.wowtv.co.kr/NewsCenter/News/Read?articleId=A202604280391
- https://github.com/krdn/gon-stock03/issues/332 (title only)

Tick size / price limit / order types:
- https://www.etoday.co.kr/news/view/2213548
- https://money2.daishin.com/html/Notice/2023/n_07.html
- https://biz.newdaily.co.kr/site/data/html/2023/01/17/2023011700164.html
- https://m.kbsec.com/go.able?idt=20231208&linkcd=s060300010000&seq=10006349
- https://edaily.co.kr/News/Read?mediaCodeNo=257&newsId=03050406635769968
- https://www.khan.co.kr/article/202304131206001
- https://newsway.co.kr/news/view?ud=2026081414195680039
- https://www.hankyung.com/article/2025022739976
- https://www.kcmi.re.kr/kcmifile/webzine_content/weekly_jedo/6502/webzinepdf_6502.pdf

VI / auctions / circuit breakers / alerts:
- https://bbn.kiwoom.com/bbs/VBbsFaqGUIDSTCKFlexibleView
- https://securities.miraeasset.com/imf/200/imf501.do
- https://gaejang.com/learn/opening-closing-auction/
- https://www.3o3campus.co.kr/hub/volatility-interruption
- https://glasswallet.com/blog/vi-volatility-interruption-guide/
- https://www.kbam.co.kr/board/view/1113?boardCode=03&contentType=0&topYn=N
- https://www.tossbank.com/articles/circuit-breaker
- https://www.jongwow.kr/finance/2026-07-29-kospi-sidecar-volatility
- https://easylaw.go.kr/CSP/CnpClsMain.laf?popMenu=ov&csmSeq=1701&ccfNo=3&cciNo=1&cnpClsNo=1
- https://www.easylaw.go.kr/CSP/CnpClsMain.laf?csmSeq=1701&ccfNo=1&cciNo=2&cnpClsNo=2
- https://newsway.co.kr/news/view?ud=2026072414370446667
- https://www.fnnews.com/news/202605071527362634
- https://download.kiwoom.com/hero4_help_new/0154.htm
- https://www.samsungpop.com/ux/kor/customer/notice/notice/noticeViewContent.do?MenuSeqNo=15082

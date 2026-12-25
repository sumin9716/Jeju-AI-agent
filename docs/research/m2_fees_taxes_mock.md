# m2 — Fees, taxes, Kiwoom mock trading (상시 모의투자), margin / 미수, and net P&L data

Research date: 2026-12-22 (Tue, KST). Topic id: `m2_fees_taxes_mock`.

## 0. READ THIS FIRST — evidence quality

The shared WebSearch budget (200 calls per turn across all agents) ran out after **3 queries** from
this agent. Six further queries were refused (2027 rate, ETF exemption, Kiwoom real and mock
commission, 상시 모의투자 rules, margin / 미수). No workaround was attempted. Nothing was fetched
directly, no third-party Kiwoom package was installed, no other GitHub repository was read.

Consequence: **only the 2026 transaction-tax rates and a handful of mock facts are verified. Most of
this file is RECALL.** Each item carries a tag:

| Tag | Meaning |
|---|---|
| **[V]** | Stated in a WebSearch answer summary obtained this session. I read the summary, not the page. URL cited. |
| **[S]** | Taken from a sibling research note written in this same session (`k3_orders.md`, `k4_account.md`, `k6_limits_errors_gotchas.md`, `k7_tooling_competition.md`, `m1_krx_market_rules.md` in the same folder). The sibling's own tag is repeated, e.g. `[S:R]` = the sibling marked it recall. |
| **[R]** | RECALL: my own memory (knowledge cutoff about mid-2026). Not confirmed this session. |
| **[G]** | GUESS, inference or engineering recommendation. |
| **[C]** | Computed by me from the stated inputs (script run this session). |

Sources seen this session (summaries only):

| Id | URL | Used for |
|---|---|---|
| W1 | https://economist.co.kr/article/view/ecn202512220061 | 2026 tax rates, revenue estimate |
| W2 | https://investpension.miraeasset.com/contents/view.do?idx=25311 | 2026 tax law changes |
| W3 | https://www.taxtimes.co.kr/news/article.html?no=273069 and https://www.taxtimes.co.kr/news/article.html?no=272624 | 2026 tax rates |
| W4 | https://news.tf.co.kr/read/economy/2278747.htm | "증권거래세 부활" commentary |
| W5 | https://www.segye.com/newsView/20260105516769 | 2026 tax rates (January 2026 article) |
| W6 | https://studygov.kr/blog/0337-2026-stock-transaction-tax/ , https://glasswallet.com/blog/stock-transaction-tax-guide , https://www.yugacrew.com/crewletter/securities-transaction-tax-rate | blogs repeating the 2026 rates |
| W7 | https://www.pwc.com/kr/ko/insights/tax-news-flash/samilpwc_tax-news-flash_260805_kr.pdf | Title only ("samilpwc tax news flash 260805"). Appeared in the result list; the summary quoted nothing from it. Probably the 2026 tax-revision digest. **Content unknown.** |
| W8 | https://www.kiwoom.com/m/mock/ordinary/VFofuopMockInfoView | Kiwoom official mock page that surfaced; the summary says it describes 해외선물옵션 mock ("거래수수료 무료"), not domestic stocks |
| W9 | https://bullstory.io/blog/키움-모의-투자-신청법과-대학생-대회-총정리-2026-하반기-상금-6000만원 | Blog: 상시 모의투자 virtual capital 1억, instant approval. Low reliability |
| W10 | https://algolab.co.kr/blog/broker-api-fees-cost-guide-2026 , https://algolab.co.kr/blog/kiwoom-rest-api-algotrading-guide-2026 , https://algolab.co.kr/blog/kiwoom-rest-api-stock-order-kt10000-2026 , https://algolab.co.kr/blog/kiwoom-rest-api-balance-kt00018-2026 , https://algolab.co.kr/blog/kiwoom-rest-api-realized-pnl-ka10072-2026 | Hosts, token separation, no API usage fee, `dmst_stex_tp` values; existence of kt00018 / ka10072 articles |

---

## 1. Decision summary (what the engineer should do)

1. **Do not hard-code one fee or tax number.** Model fees and taxes as dated schedules keyed by
   `(env, venue, market, instrument_class, effective_from)` and store the schedule version on every
   fill. Section 6.3 gives the schema, section 2.4 a reference implementation.
2. **2026 sell-side tax** [V]: KOSPI stock 0.05% 증권거래세 + 0.15% 농어촌특별세 = 0.20%;
   KOSDAQ stock 0.20% 증권거래세, no 농특세. Applies to sells executed from 2026-01-01.
3. **2027 sell-side tax: NOT established.** Nothing found says it changes; nothing found says it
   stays. Ship the 2026 row open-ended and put "confirm 2027 rate before 2027-01-04 (first trading
   day)" in the runbook.
4. **Mock commission is probably about 0.35% per side** [R, medium confidence], versus about
   0.015% per side on a real Kiwoom online account [R]. If that holds, a mock round trip costs about
   0.90% of notional against about 0.23% live [C]. The hackathon is mock-only [S:V], so strategy
   turnover must be judged against the mock cost. **Measure it on day one** (section 3.4).
5. **Broker figures win.** Estimate fee and tax locally at fill time (flag `estimated`), then
   overwrite with the broker's figures from the daily TRs and record the difference.
6. **미수 avoidance** is three layers: account setting (100% margin), pre-trade sizing on the
   cash-only figures (`100stk_ord_alow_amt`, `min_ord_alowq`, `d2_entra`), post-trade assertion
   that every 미수 field is zero. Never call the credit order TRs. Section 5.

---

## 2. 증권거래세 and 농어촌특별세

### 2.1 Rates in force in 2026 (current)

| Market / instrument | 증권거래세 | 농어촌특별세 | Total on sell amount | Status |
|---|---|---|---|---|
| KOSPI (유가증권시장) stock | 0.05% | 0.15% | **0.20%** | [V] W1, W3, W5, W6 |
| KOSDAQ stock | 0.20% | none | **0.20%** | [V] same |
| K-OTC | 0.20% | none | 0.20% | [V] (summary: "코스닥과 K-OTC 시장은 단일 세율 0.20%") |
| KONEX stock | 0.10% | none | 0.10% | [R] (unchanged for years; not mentioned in the summary) |
| ETF | 0 | 0 | **0** | [R] high confidence. Search to verify was refused |
| ETN, ELW | 0 | 0 | 0 | [R] |
| Listed REIT, infrastructure fund shares (주권) | as a stock of that market | as a stock | 0.20% | [R] medium |
| Off-exchange / unlisted transfer | 0.35% | none | 0.35% | [R] (statutory base rate) |

Details:

- **Effective date** [V]: "기준은 매도 체결일. 2025년 12월 31일 장 마감 전까지 체결된 매도 주문은
  기존 세율, 2026년 1월 1일 이후 체결된 거래부터 새로운 세율." In practice the first affected
  session was 2026-01-02 [R: 2025-12-31 and 2026-01-01 were non-trading days].
- **Who pays** [R]: the seller only. Buys carry no transaction tax. The tax is withheld by the
  broker out of the sale proceeds; the retail investor files nothing.
- **Tax base** [R]: sell quantity x execution price (양도가액), before commission.
- **Why it rose** [V]: the 금융투자소득세 was abolished, so the planned cuts were reversed and "세율이
  2023년 수준으로 돌아갔습니다". The original plan (KOSPI 0%, KOSDAQ 0.15% from 2025 onward) was
  withdrawn [V].
- **Legal mechanics** [R]: statutory base rate 0.35% (증권거래세법 제8조); the market-specific
  reduced rates are set as 탄력세율 in 증권거래세법 시행령 제5조, so they can change by decree
  without a law passing the National Assembly. 농어촌특별세 on KOSPI transfers is 0.15% of the
  transfer amount (농어촌특별세법 제5조). This matters operationally: a rate change can arrive with
  short notice.
- **Loss makes no difference** [R]: the tax is on the sale amount, owed even on a losing trade.

### 2.2 History (for backtests) and 2027

| Sells executed in | KOSPI 거래세 + 농특세 | KOSDAQ 거래세 | Status |
|---|---|---|---|
| 2021 – 2022 | 0.08% + 0.15% = 0.23% | 0.23% | [R] |
| 2023 | 0.05% + 0.15% = 0.20% | 0.20% | [R]; consistent with [V] "returned to the 2023 level" |
| 2024 | 0.03% + 0.15% = 0.18% | 0.18% | [R] |
| 2025 | 0% + 0.15% = 0.15% | 0.15% | [R]; [V] implies a lower rate applied until 2025-12-31 |
| **2026** | **0.05% + 0.15% = 0.20%** | **0.20%** | **[V]** |
| **2027** | **unknown** | **unknown** | see below |

2027:

- No source found this session states a change for 2027. The query was refused by the budget.
- The government's five-year revenue estimate for the 2026 change covers 2026–2030 [V: "2026년부터
  2030년까지 향후 5년간 증권거래세가 11조5000억원 더 걷힐 것"; 국회예산정책처 estimate 12조7967억원].
  That estimate assumed the 2026 rates persist, which is weak evidence for "unchanged in 2027" [G].
- A PwC Korea tax flash dated 2026-08-05 (W7) surfaced by title only. If the 2026 tax-revision
  proposal touched the rate again, it would be there. **Needs a human check.**
- My recall has no 2027 change, but the 2026 tax-revision cycle (announced late July / August 2026,
  voted in December 2026) is after my knowledge cutoff, so recall cannot settle it.
- Implementation [G]: keep the 2026 row with `effective_to = NULL`; add a config check that logs a
  warning at start-up when `today >= 2027-01-01` and the tax schedule's `verified_on` date is older
  than 2026-12-25. First trading day of 2027 is Mon 2027-01-04; 2026-12-31 is the year-end closure
  [S:V m1 section 11].

### 2.3 Other taxes that touch P&L (all [R])

| Tax | Applies to this agent? | Note |
|---|---|---|
| 양도소득세 on listed shares | No for a small account | Only 대주주 (per-stock holding at or above the threshold, 50억원 as I recall) or off-exchange sales. 금융투자소득세 was abolished before taking effect |
| 배당소득세 15.4% (14% + 1.4% local) | Only if holding across a record date | Withheld on cash dividends; arrives as a cash movement, not as a trade cost. Shows in kt00015 `incm_resi_tax` [S:R] and kt00017 `dvida_amt` [S:R] |
| ETF 보유기간과세 15.4% | Only for "기타 ETF" | Domestic-equity ETFs: capital gain untaxed. Other ETFs (bond, overseas index, commodity, leveraged / inverse built on derivatives): 15.4% on min(매매차익, 과표기준가 increase), withheld at sale. Cannot be computed locally without the 과표기준가 series. Whether the mock simulates it is unknown [G: probably not] |
| 증권거래세 on ETF / ETN | No | Exempt |

Recommendation [G]: v1 universe = KOSPI and KOSDAQ common stocks plus domestic-equity ETFs. Tag
every instrument with `instrument_class`; treat "other ETF" tax as broker-reported only.

### 2.4 Reference implementation (run this session, outputs in 2.5)

```python
from dataclasses import dataclass
from datetime import date
from decimal import Decimal as D, ROUND_FLOOR

def floor_to(x: D, unit: int) -> int:
    return int((x / unit).to_integral_value(rounding=ROUND_FLOOR)) * unit

@dataclass(frozen=True)
class TaxRule:
    effective_from: date
    effective_to: date | None
    market: str          # KOSPI | KOSDAQ | KONEX | KOTC
    stt_rate: D          # 증권거래세
    rural_rate: D        # 농어촌특별세

TAX_RULES = [            # 2026 KOSPI/KOSDAQ/KOTC rows VERIFIED; all others RECALL
    TaxRule(date(2025, 1, 1), date(2025, 12, 31), "KOSPI",  D("0"),      D("0.0015")),
    TaxRule(date(2025, 1, 1), date(2025, 12, 31), "KOSDAQ", D("0.0015"), D("0")),
    TaxRule(date(2026, 1, 1), None,               "KOSPI",  D("0.0005"), D("0.0015")),
    TaxRule(date(2026, 1, 1), None,               "KOSDAQ", D("0.0020"), D("0")),
    TaxRule(date(2026, 1, 1), None,               "KOTC",   D("0.0020"), D("0")),
    TaxRule(date(2021, 1, 1), None,               "KONEX",  D("0.0010"), D("0")),
]
TAX_EXEMPT_CLASSES = {"ETF", "ETN", "ELW"}

def sell_tax(trade_date: date, market: str, instrument_class: str, amount: int) -> tuple[int, int]:
    """Returns (증권거래세, 농어촌특별세) in won. Key on TRADE (execution) date, not settlement date."""
    if instrument_class in TAX_EXEMPT_CLASSES:
        return 0, 0
    for r in TAX_RULES:
        if r.market == market and r.effective_from <= trade_date and (
            r.effective_to is None or trade_date <= r.effective_to):
            return floor_to(D(amount) * r.stt_rate, 1), floor_to(D(amount) * r.rural_rate, 1)
    raise LookupError((trade_date, market))

def commission(amount: int, rate: D, unit: int = 10) -> int:
    return floor_to(D(amount) * rate, unit)   # unit=10: "10원 미만 절사" (RECALL)
```

Rounding assumptions, all unverified:

| Item | Assumption | Status |
|---|---|---|
| Commission | truncated below 10 won (10원 미만 절사) | [R] medium, Kiwoom-specific |
| Tax | truncated below 1 won (원 미만 절사) | [R] medium |
| 거래세 and 농특세 | each truncated separately, then added | [G] |
| Aggregation unit | per fill row vs per order vs per symbol-day | **unknown**. Per-fill truncation and per-day truncation differ by a few won. Weak hint: in the sibling's recalled official sample one fill of 158,200 won shows tax 284 = floor(158,200 x 0.0018), and a 3-fill day shows 852 = 3 x 284, i.e. per-fill truncation [S:R k4 section 7; arithmetic C] |
| Decimal type | use `Decimal` or integer won. Never float | [G] |

### 2.5 Worked examples [C] (rates: tax [V], commission [R])

Buy 100 shares at 70,000, sell 100 at 71,000 on 2026-12-22 (gross +100,000):

| Case | Buy fee | Sell fee | 거래세 | 농특세 | Net P&L | Cost as % of buy amount |
|---|---|---|---|---|---|---|
| Real 0.015%, KOSPI stock | 1,050 | 1,060 | 3,550 | 10,650 | +83,690 | 0.233% |
| Real 0.015%, KOSDAQ stock | 1,050 | 1,060 | 14,200 | 0 | +83,690 | 0.233% |
| Real 0.015%, ETF | 1,050 | 1,060 | 0 | 0 | +97,890 | 0.030% |
| Mock 0.35%, KOSPI stock | 24,500 | 24,850 | 3,550 | 10,650 | +36,450 | 0.908% |
| Mock 0.35%, KOSDAQ stock | 24,500 | 24,850 | 14,200 | 0 | +36,450 | 0.908% |
| Mock 0.35%, ETF | 24,500 | 24,850 | 0 | 0 | +50,650 | 0.705% |

Flat round trip at 70,000 (KOSPI stock): real -16,100 (0.23%), mock -63,000 (0.90%).
Same 7,000,000 KOSPI sell: tax 10,500 on 2025-12-30 vs 14,000 on 2026-01-02.

Break-even price move for a round trip [C, approximate]: real about +0.23%; mock about +0.90% for
stocks, about +0.70% for ETFs — if the 0.35% mock rate is right and the mock applies the 2026 tax.

---

## 3. Kiwoom commission

### 3.1 Real trading

| Item | Value | Status |
|---|---|---|
| Domestic stock, online channels (HTS 영웅문, MTS, web, Open API) on KRX | **0.015% per side** of the traded amount | [R] high confidence for the standard account; not verified this session |
| REST API orders priced as the online channel | same 0.015% | [R]/[G]. I have no source stating a REST-specific rate. **Needs the official fee page** |
| NXT (넥스트레이드) executions | slightly lower, about 0.0145% | [R] low-to-medium confidence |
| ETF / ETN | same commission as stocks | [R] |
| 유관기관 제비용 | included in the 0.015% for a standard account | [R] medium. "Free commission" event accounts instead pay only the pass-through charge (a few thousandths of a percent) |
| Event / promotional accounts | rate differs per account | [R]. The rate is an account property, not a constant |
| Offline / ARS / 반대매매 orders | much higher (order of 0.15% – 0.5%) | [R] low. Irrelevant unless a forced liquidation happens |
| Minimum fee | none known for domestic online orders | [R] low |
| Rounding | below 10 won truncated | [R] medium |
| API usage fee | none: "키움 REST API 자체는 별도의 월 이용료를 청구하는 구조가 아닙니다" | [V] W10 (third-party blog) |

### 3.2 Mock trading (모의투자)

| Item | Value | Status |
|---|---|---|
| Mock commission, domestic stocks | **about 0.35% per side** (buy and sell) | [R] medium. Long-standing figure in the Kiwoom Open API+ community; sibling k6 recalled the same independently (low confidence). **The search to verify it was refused.** Whether the REST mock of late 2026 still uses 0.35% is unverified |
| Mock sell tax | charged on sells, at a "real-like" rate | [R] medium that a tax is charged; **rate unknown**. Historic community figure was 0.25%, which dates from when the real rate was 0.25% (2019–2020) [R] |
| Does the mock rate follow each real tax change? | unknown | [G]: do not assume. Weak hint that it lags: the sibling's recalled official sample values imply 0.18% (the 2024 rate) although the REST API launched in 2025 [S:R + C]. That sample is itself a recall reconstruction, so treat this only as a reason to measure |
| Mock KOSPI split into 거래세 + 농특세 | unknown | [G]: a single combined figure is likely; the account TRs expose one tax field (`tdy_trde_tax`, `tax`, `trde_agri_tax`) [S:R] |
| ETF tax-exempt in mock | unknown | [G] likely exempt; measure |
| Official statement on mock fees for 해외선물옵션 | "거래수수료 무료" | [V] W8. Different product; says nothing about domestic stocks |

### 3.3 Where the API reports fee and tax (field names from sibling k4, all [S:R] unless noted)

| Source | Fields | Granularity | Use |
|---|---|---|---|
| WebSocket type `00` 주문체결 | FID `938` 당일매매수수료, `939` 당일매매세금 | per order event | first observation; do not rely on it alone [S:R k3, k5] |
| `ka10076` 체결요청 | per-fill rows; fee / tax fields to be confirmed | per fill | see k4 section 6.2 |
| `ka10072` / `ka10073` 일자별종목별실현손익 | `cntr_qty`, `buy_uv`, `cntr_pric`, `tdy_sel_pl`, `pl_rt`, `tdy_trde_cmsn`, `tdy_trde_tax` | per sell fill, per symbol | best per-symbol reconciliation of net P&L (article on ka10072 exists [V] W10) |
| `ka10074` 일자별실현손익 | `tot_buy_amt`, `tot_sell_amt`, `rlzt_pl`, `trde_cmsn`, `trde_tax`; list `dt_rlzt_pl[]`: `dt`, `buy_amt`, `sell_amt`, `tdy_sel_pl`, `tdy_trde_cmsn`, `tdy_trde_tax` | per day, all symbols | close-of-day check with one call |
| `ka10170` 당일매매일지 | `tot_cmsn_tax`, `tot_pl_amt`; list `tdy_trde_diary[]`: `buy_avg_pric`, `buy_qty`, `sel_avg_pric`, `sell_qty`, `cmsn_alm_tax`, `pl_amt` | per symbol-day | daily report |
| `kt00017` 계좌별당일현황 | `sell_amt`, `buy_amt`, `cmsn`, `tax`, `ina_amt`, `outa`, `dvida_amt` | per day | one-call totals |
| `kt00018` 계좌평가잔고내역 | per holding: `pur_pric`, `pur_amt`, `pur_cmsn`, `sell_cmsn` (estimated exit fee), `tax` (estimated exit tax), `sum_cmsn` | per position | shows the broker's own fee and tax estimate for an open position: the cheapest way to back out the applied rates (article exists [V] W10) |
| `kt00015` 위탁종합거래내역 | `trde_amt`, `cmsn`, `trde_agri_tax` (거래및농특세), `exct_amt`, `incm_resi_tax` | per ledger entry, settlement basis | audit; shows tax as one combined number |
| `kt00010` 주문인출가능금액 | `cmsn`, `pur_amt`, `pur_exct_amt` for a hypothetical order | pre-trade | broker's fee estimate before ordering |

Identity to test (one row of the sibling's recalled sample satisfies it exactly [C]):

```
tdy_sel_pl = (cntr_pric - buy_uv) * cntr_qty - tdy_trde_cmsn - tdy_trde_tax
           = (158200 - 97602.96) * 1 - 500 - 284 = 59813.04
```

If it holds live, `tdy_trde_cmsn` carries both the buy-side and sell-side commission attributed to
the sold lot, and `buy_uv` is a moving-average unit cost excluding commission [G]. Confirm in the
probe.

### 3.4 Calibration probe (do this before trusting any rate) [G]

1. In mock, buy 1 share of a liquid KOSPI stock, 1 KOSDAQ stock and 1 domestic-equity ETF with
   limit orders; sell each the same day.
2. Capture raw JSON of WebSocket `00` events, `ka10076`, `kt00018` (while held), `ka10073`,
   `ka10074`, `ka10170`, `kt00017`.
3. Derive `fee_rate = cmsn / amount` per side and `tax_rate = tax / sell_amount` per market, plus
   the rounding unit, from at least two different trade sizes (one small, one above 1,000,000 won so
   truncation does not hide the rate).
4. Write the derived schedule into the `fee_schedule` / `tax_schedule` tables with
   `source = 'probe:<date>'`. Repeat once on the real account with one share before live trading.

---

## 4. Kiwoom 상시 모의투자 rules

### 4.1 What is established

| Item | Finding | Status |
|---|---|---|
| REST host | `https://mockapi.kiwoom.com` (real: `https://api.kiwoom.com`) | [V] W10 |
| Credentials | mock has its own app key / secret and its own token; "도메인만 바꾸고 토큰은 실전 것을 그대로 쓰면 인증에서 막힙니다" | [V] W10; error codes 8030 / 8031 per [S:V k6] |
| Venues | **KRX only**; NXT and SOR are not available in mock | [S:V k3, k6] (third-party pages attributing it to the official guide) + [R]: the official guide header reads "모의투자 도메인: https://mockapi.kiwoom.com (KRX만 지원가능)". My own query on this was answered "not confirmed" |
| Order body venue field | `dmst_stex_tp` accepts `KRX`, `NXT`, `SOR` | [V] W10. Send `KRX` always in mock |
| Rate limit | 1 call per second per TR in mock | [S:V-OFF k6] |
| Off-session orders | rejected with `RC4058 모의투자 장종료` | [S:V-3P k6] |
| Insufficient buying power | `RC4025 모의투자 주문가능 금액을 확인하세요` | [S k3 section 7; that row sits in the sibling's unverified list] |
| Unsupported TRs in mock | answered with code 8104 | [S:V-3P k6] |
| Service retention | accounts that only ever log in to mock may have the API service auto-cancelled; exact condition not captured | [S:V-OFF k6] |
| Virtual capital | a blog says 1억원 for the individual 상시 모의투자, credited automatically, approval instant | [V] W9, low reliability |
| Prize | none for 상시 모의투자 (contests are separate, fixed-period events) | [V] W9 |
| Hackathon trades | all in the mock environment; finalists need a Kiwoom account | [S:V k7] |

### 4.2 Recall, not verified

| Item | Recall | Confidence |
|---|---|---|
| How to join | kiwoom.com → 모의투자 → 상시모의투자 → 참가신청, with a Kiwoom ID (a real account is not strictly needed for the classic mock; the REST API portal registration does need a Kiwoom login) | medium |
| Initial capital | chosen by the participant at sign-up from a fixed list. I recall a range from about 100만원 or 1,000만원 up to 5억원, with 1억원 a common choice. The exact list is not reliable from memory | low for the list, medium that it is selectable |
| Participation period | chosen at sign-up, 1 to 3 months maximum | medium |
| Renewal | no in-place extension that I can recall: when the period ends the mock account expires and the user applies again, receiving fresh capital (and possibly a new mock account number). Positions and history do not carry over | medium-low |
| Mock account number | separate from the real account number; classic mock numbers start with `8`; classic default password `0000` (irrelevant for REST, which sends no account password [S k4 section 3]) | low-medium |
| Key registration | on openapi.kiwoom.com, the mock app key is issued in a separate 모의투자 tab and is bound to the mock account. Expect to re-register when the mock account is re-created | [G] |
| Fill model | simulated against the real market's quotes and trades; a limit order fills when the real market trades through it; own orders have no market impact | medium-low |
| Session | mock runs on KRX trading days during the regular session; after-hours and pre-open sessions are doubtful | low |
| Order types | 지정가 (`trde_tp` `0`) and 시장가 (`3`) are safe; conditional, IOC / FOK, 중간가, 스톱지정가 and 시간외 types are unconfirmed in mock | [S:R/G k3 section 9] |
| Credit / short | credit orders (kt10006–kt10009) and 대주 are not supported in mock | low-medium |
| Corporate actions, dividends | not reliably simulated | low |

### 4.3 Differences from real trading that affect the design

| Topic | Real | Mock | Status |
|---|---|---|---|
| Commission | about 0.015% per side | about 0.35% per side | [R] |
| Sell tax | 2026 legal rates (section 2.1) | charged; rate uncertain | [V] real / [R] mock |
| Venues | KRX, NXT, SOR | KRX only | [S:V] |
| Rate limit | 5 per second baseline, with lower per-TR limits announced in late 2026 | 1 per second | [S k6] |
| Liquidity, queue position, slippage | real | none: fills are optimistic | [R] |
| Hours | KRX regular plus extended sessions [S m1] | regular session only (assumed) | [G] |
| Account lifetime | permanent | expires with the participation period | [R] |
| 미수 / margin | real consequences (section 5) | unknown whether simulated | unknown |
| Money | real | virtual; resets on re-application | [R] |

Design consequences [G]:

- `env` (`mock` | `real`) must be a first-class column on orders, fills, positions and P&L. Never
  mix mock and real rows in one equity curve.
- Because a mock account can be re-created with fresh capital, add an `account_epoch` (or store the
  mock account number plus a start date) so a reset does not look like a reconciliation break.
- Store the initial capital as configuration confirmed against `kt00001` / `kt00018` at first run,
  not as a constant.
- The dashboard should label mock P&L "mock fee schedule" and may show a second, clearly labelled
  "re-priced at real fees" figure for the presentation.
- Scheduler: add a daily check that the mock account still answers; raise a Telegram alert when the
  configured participation end date is within 7 days.

---

## 5. 증거금율 and 미수

### 5.1 Mechanics (all [R] unless tagged; standard Korean brokerage rules, high confidence on the outline)

- Settlement is T+2 business days [S:V m1]. A buy on day T is paid on T+2.
- 위탁증거금: at order time the broker blocks only `증거금율 x order amount` (cash, and for part of it
  대용 = collateral value of holdings). Kiwoom classifies each stock into a 증거금율 group:
  **20%, 30%, 40%, 50%, 60%, 100%** (these groups appear in the API field names
  `20stk_ord_alow_amt` … `100stk_ord_alow_amt` and `profa_20ord_alowq` … `profa_100ord_alowq`
  [S:R k4]).
- Therefore `주문가능금액` for a 20% stock can be several times the cash balance. Buying more than
  the cash that will exist on T+2 creates **미수금** when T+2 passes unpaid.
- 100% names: 관리종목, 투자경고 / 투자위험 and similar are forced to 100% margin [S m1 section 8,
  with a noted recent exemption for some large caps]. `ka10099` `state` text carries "증거금100%"
  [S:R m1].
- Consequences of an unpaid 미수:
  1. 반대매매: the broker sells holdings at the open of the next business day after the due date
     (T+3 morning auction), quantity sized at the lower-limit price, at market.
  2. 미수 연체이자 at a high annual rate (exact Kiwoom rate not recalled).
  3. **미수동결계좌**: the account is flagged across all brokers for 30 days; during that time every
     buy needs 100% cash and sale proceeds cannot be reused before they settle. Small amounts (I
     recall under 100,000 won) are exempt.
- Reuse of sale proceeds: proceeds of a sell on day T can fund a buy on day T without 미수, because
  both settle on T+2 [S:R m1 section 10]. The classic trap is the reverse order: buy on margin on T,
  sell on T+1 — proceeds arrive T+3, payment is due T+2, so 미수 arises for a day.
- 시장가 매수: margin is computed at the **upper-limit price** (+30%), so the broker's orderable
  quantity for a market buy is smaller than `cash / last price`. A market buy sized on the last
  price can be rejected for insufficient margin on a 100% account, or (on a sub-100% account) fill
  for more money than planned.
- Account-level setting: Kiwoom lets the holder set the account to **100% margin for every stock
  (미수 차단)** in the HTS / MTS / website account settings. Screen name and number not recalled.
  This is a human action; I recall no REST TR that changes it [G].

### 5.2 Fields to read (names from sibling k4; every one is [S:R] — "needs the official spec")

| TR | Field | 한글 | Use |
|---|---|---|---|
| `kt00001` (`qry_tp` `3`) | `100stk_ord_alow_amt` | 100%종목주문가능금액 | **cash-only buying power**: the binding number for sizing |
| | `ord_alow_amt` | 주문가능금액 | may include margin capacity. Do not size on it |
| | `20stk_ord_alow_amt` … `60stk_ord_alow_amt` | 20–60%종목주문가능금액 | if these exceed the 100% figure, the account is not 100%-margin |
| | `d1_entra`, `d2_entra` | D+1 / D+2 추정예수금 | projected settled cash; must never go negative |
| | `ch_uncla`, `ch_uncla_dlfe`, `ch_uncla_tot` | 현금미수금, 연체료, 합계 | must be 0 |
| | `uncl_stk_amt` | 미수확보금 | must be 0 |
| | `d1_out_rep_mor`, `d2_out_rep_mor` | D+1 / D+2 미수변제소요금 | must be 0 |
| | `pymn_alow_amt` | 출금가능금액 | settled, withdrawable cash |
| `kt00010` (`stk_cd`, `trde_tp` `2`, `uv`) | `profa_100ord_alow_amt`, `profa_100ord_alowq` | 증거금100% 주문가능금액 / 수량 | per-symbol cash-only quantity at price `uv` |
| | `uncla`, `d2entra`, `cmsn` | 미수금, D2추정예수금, 수수료 | checks |
| `kt00011` (`stk_cd`, `uv`) | `stk_profa_rt`, `profa_rt`, `aplc_rt` | 종목 / 계좌 / 적용 증거금율 (strings such as `"100%"`) | **start-up assertion: `aplc_rt == "100%"`** |
| | `min_ord_alow_amt`, `min_ord_alowq` | 미수불가주문가능금액 / 수량 | cleanest "max shares without 미수" |
| `kt00016` | `ch_uncla_fr`, `ch_uncla_to` | 현금미수금 초 / 말 | period audit |
| `kt00015` | `uncl_base`, `dly_sum` | 미수(원/주), 연체합 | ledger audit |

### 5.3 How the automated system avoids unintended 미수 [G]

Layer 0 — account (human, once):

1. Set the account to 100% margin / 미수 차단 in Kiwoom's account settings. Record the date in the
   runbook. Do not apply for 신용거래 on this account.

Layer 1 — code can never ask for credit:

2. The broker port exposes only `kt10000` – `kt10003`. The credit TRs `kt10006` – `kt10009` (path
   `/api/dostk/crdordr` [R]) are absent from the client, not merely unused.
3. Buy orders are limit orders by default. A market buy (`trde_tp` `3`) is sized at the upper-limit
   price, or replaced with a marketable limit (for example best ask plus a few ticks).

Layer 2 — pre-trade check, in the risk node before every buy:

```
est_cost      = price * qty + commission(price * qty, fee_rate)        # price = limit price, or upper limit for market
broker_cash   = kt00001["100stk_ord_alow_amt"]                         # fetched this cycle
ledger_cash   = internal_cash - sum(reserved for open buy orders)      # own ledger
allow         = est_cost <= min(broker_cash, ledger_cash) * (1 - cash_buffer)   # cash_buffer default 0.5–1%
               and kt00001["d2_entra"] - est_cost >= 0
               and all_missu_fields_zero
```

4. If `broker_cash` and `ledger_cash` differ by more than a tolerance, block buys and reconcile
   first (sells stay allowed).
5. Reserve cash in the ledger when the order is submitted, not when it fills; release on cancel /
   reject confirmation. Because the API has no idempotency key [S k3 section 10], an order whose
   outcome is unknown keeps its reservation until reconciliation resolves it.
6. Optional second opinion for larger orders: `kt00011.min_ord_alowq >= qty`.

Layer 3 — post-trade and every cycle:

7. Assert `ch_uncla_tot == 0`, `uncl_stk_amt == 0`, `d1_out_rep_mor == 0`, `d2_out_rep_mor == 0`,
   `d2_entra >= 0`. Any violation → halt new buys, Telegram critical alert, dashboard banner.
8. At start-up (and daily pre-market) assert `kt00011.aplc_rt == "100%"` on a liquid 20%-group
   stock such as 005930. If the account is not 100%-margin, run in "buy blocked" mode until a human
   acknowledges.
9. Year-end: 2026-12-31 is not a settlement day, so trades on 12-29 and 12-30 settle on 2027-01-04
   and 01-05 [S:C m1 section 10]. The D+1 / D+2 fields already account for the calendar; do not
   re-derive settlement dates by adding two weekdays.

Unknown for mock: whether the mock account enforces a margin rate below 100%, and whether mock
simulates 미수 at all. The same checks cost nothing in mock, so run them identically.

---

## 6. Minimum data for realised P&L net of fees and taxes

### 6.1 Per fill (immutable, append-only)

| Column | Why | Source |
|---|---|---|
| `env` (`mock` / `real`), `account_id` (masked), `account_epoch` | never mix environments or mock resets | config |
| `broker_order_no` (`ord_no`), `broker_fill_no` (체결번호), `trade_date` (KST) | idempotent upsert key: `(env, account_epoch, trade_date, ord_no, fill_no)`. Order numbers restart daily [S k3 section 12] | WS `00`, `ka10076` |
| `filled_at` (KST timestamp) | ordering for cost-basis updates | same |
| `symbol` (6-char, prefix `A` and `_NX` / `_AL` suffix stripped) | join key | same |
| `venue` (`KRX` / `NXT`) | fee schedule may differ; mock is KRX only | order request |
| `side` (`BUY` / `SELL`), `qty`, `price` | core | fill |
| `gross_amount = qty * price` | fee and tax base | derived |
| `commission`, `commission_source` (`estimated` / `broker`) | net P&L | local estimate, then broker TRs |
| `stt_tax`, `rural_tax`, `tax_total`, `tax_source` | net P&L. Broker usually reports only the total | local estimate, then broker TRs |
| `fee_schedule_id`, `tax_schedule_id` | reproducibility after a rate change | schedules |
| `decision_id` | links the fill to the agent's rationale (design doc / presentation) | LangGraph run |

### 6.2 Per instrument (reference data, refreshed pre-market)

| Column | Why | Source |
|---|---|---|
| `market` (`KOSPI` / `KOSDAQ` / `KONEX`) | selects the tax row | `ka10099` 종목정보 리스트 by market code [R: `mrkt_tp` `0` 코스피, `10` 코스닥, `8` ETF, `50` 코넥스, `3` ELW; needs the official spec] |
| `instrument_class` (`STOCK`, `ETF`, `ETN`, `ELW`, `REIT`, …) | tax exemption | same |
| `etf_tax_type` (`domestic_equity` / `other`) | flags the 15.4% 보유기간과세 case | not available from recall; maintain a manual allow-list in v1 |
| `margin_group`, `state` flags | 미수 and tradability checks | `kt00011.stk_profa_rt`, `ka10099.state` [S:R] |

### 6.3 Schedules

```sql
CREATE TABLE fee_schedule (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('mock','real')),
  venue TEXT NOT NULL,                 -- KRX | NXT | *
  instrument_class TEXT NOT NULL,      -- STOCK | ETF | *
  side TEXT NOT NULL,                  -- BUY | SELL | *
  rate TEXT NOT NULL,                  -- decimal string, e.g. '0.00015'
  round_unit INTEGER NOT NULL,         -- 10 = truncate below 10 won
  min_fee INTEGER NOT NULL DEFAULT 0,
  effective_from TEXT NOT NULL, effective_to TEXT,
  source TEXT NOT NULL,                -- 'recall' | 'probe:2026-12-23' | 'official:<url>'
  verified_on TEXT
);
CREATE TABLE tax_schedule (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL,                   -- mock may differ from the legal rate
  market TEXT NOT NULL,                -- KOSPI | KOSDAQ | KONEX
  instrument_class TEXT NOT NULL,      -- STOCK | ETF ...
  stt_rate TEXT NOT NULL, rural_rate TEXT NOT NULL,
  round_unit INTEGER NOT NULL DEFAULT 1,
  effective_from TEXT NOT NULL, effective_to TEXT,
  source TEXT NOT NULL, verified_on TEXT
);
```

Seed rows:

| env | market / venue | class | rate | from | source |
|---|---|---|---|---|---|
| real | KOSPI | STOCK | stt 0.0005, rural 0.0015 | 2026-01-01 | [V] W1, W3, W5 |
| real | KOSDAQ | STOCK | stt 0.0020, rural 0 | 2026-01-01 | [V] |
| real | KONEX | STOCK | stt 0.0010, rural 0 | — | [R] |
| real | any | ETF, ETN, ELW | 0 | — | [R] |
| mock | KOSPI, KOSDAQ | STOCK | assume the real rows until the probe says otherwise | 2026-01-01 | [G] |
| real | KRX fee | any | 0.00015, unit 10 | — | [R] |
| real | NXT fee | any | 0.000145, unit 10 | 2025-03 | [R] low |
| mock | KRX fee | any | 0.0035, unit 10 | — | [R] medium |

### 6.4 Cost basis and the P&L formula

- Method: **moving average (이동평균법)** per `(env, account_epoch, symbol)`, which is what Korean
  brokers display as 매입단가 [R]. The sibling's sample `buy_uv` `"97602.96"` is fractional, which
  fits a moving average [S:R].
- On a BUY fill: `new_qty = qty_held + qty`; `avg_cost = (avg_cost * qty_held + price * qty) / new_qty`.
  Keep buy commission in a separate accumulator `buy_fee_pool` so the average stays comparable with
  the broker's `pur_pric`.
- On a SELL fill of `q` shares:

```
gross_pl        = (sell_price - avg_cost) * q
buy_fee_alloc   = buy_fee_pool * q / qty_held          # then subtract it from the pool
net_realised_pl = gross_pl - buy_fee_alloc - sell_commission - stt_tax - rural_tax
```

- The broker's `tdy_sel_pl` appears to be `gross - tdy_trde_cmsn - tdy_trde_tax` (section 3.3) [C on
  a recalled sample]. Whether the broker's commission figure includes the allocated buy commission
  is to be confirmed in the probe; store both `net_realised_pl_local` and
  `net_realised_pl_broker` and alert when they differ by more than a few won per fill.
- Unrealised P&L net of exit costs: `(last - avg_cost) * qty - est_sell_fee - est_tax - buy_fee_pool`.
  `kt00018` already gives the broker's version via `sell_cmsn`, `tax`, `evltv_prft` [S:R].

### 6.5 Daily reconciliation set (minimum calls, mindful of the 1-per-second limits)

| When | Call | Compare with |
|---|---|---|
| every intraday cycle | `kt00018` (holdings), `kt00001` (cash, 미수 fields) | local positions and cash ledger |
| after each order event | WS `00`; fallback `ka10076` / `ka10075` | local orders and fills |
| close loop | `ka10074` for today (fee, tax, realised P&L totals), `ka10170` (per symbol), `kt00017` (cash movements) | sum of local fills for the day; overwrite `estimated` fees and taxes |
| weekly / on demand | `kt00015` | full ledger audit incl. dividends, `trde_agri_tax` |

Non-trade cash movements to store separately so they do not distort trading P&L: deposits and
withdrawals, dividends net of 15.4% withholding, interest, mock capital resets.

---

## 7. Open questions

"Needs the official spec" = can only be settled from Kiwoom's own guide / fee pages or a live probe.

1. **2027 transaction-tax rate.** Not established. Check the 2026 tax-revision outcome (the PwC
   flash W7 is the pointer) before 2027-01-04.
2. **Mock commission and mock tax rates as of December 2026**, their rounding, and whether KOSPI
   tax is shown combined — needs the official mock guide or the probe in section 3.4.
3. **Real commission for REST API orders** (0.015% assumed), the NXT rate, and whether the account
   is on an event rate — needs the official fee table and one live one-share trade.
4. **상시 모의투자 terms**: exact capital options, maximum period, whether extension exists or only
   re-application, whether the mock account number and REST mock app key change on re-application —
   needs the official 모의투자 page.
5. **Hackathon environment**: starting capital, fee schedule, allowed universe and order types in
   the final are unpublished [S k7]. It may not be the standard 상시 모의투자 configuration.
6. **Mock order types and sessions** beyond 지정가 / 시장가 in the regular session — needs the
   official spec or a mock test.
7. **Mock margin behaviour**: is the mock account 100%-margin, and can 미수 occur in mock?
8. **Field names in section 5.2 and 3.3** are sibling recall. In particular `aplc_rt` format
   (`"100%"` vs `"100"`), `min_ord_alowq`, the 미수 fields of `kt00001`, and whether `ka10076` rows
   carry fee and tax — needs the official spec.
9. **Whether a REST TR exposes or changes the account-level 미수 차단 setting** — needs the
   official spec; assumed no.
10. **Tax aggregation unit** (per fill vs per order vs per day) and whether Kiwoom truncates 거래세
    and 농특세 separately.
11. **ETF exemption and 기타 ETF 15.4% withholding** were not verified this session (recall, high
    confidence for the exemption); whether `ka10099` or an ETF TR exposes the ETF tax type is
    unknown.
12. **KONEX 0.10%** and the REIT treatment are recall only.

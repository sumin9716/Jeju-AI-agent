# s1 — Evidence-based design guidance for the LLM trading agent (KRX intraday, 5-15 min cadence)

As of 2026-12-22. Audience: the engineers implementing the LangGraph agent, the risk engine, the
SQLite decision ledger and the evaluation jobs.

## 0. How to read this file

| Label | Meaning |
|---|---|
| **V** | VERIFIED this session: stated by a source returned by WebSearch (URL cited). Only the search tool's answer summary and result list were visible; the pages themselves were NOT opened (direct fetch is blocked). Treat V as "a named source is reported to say so". |
| **V-local** | Verified this session by reading a local file: the bundled `claude-api` skill reference (Anthropic SDK / API behaviour) or a sibling research note in this directory. |
| **R** | RECALL from model memory (training data up to about mid-2026). Not confirmed this session. Paper numbers recalled from memory may be off; do not quote them in the design doc or presentation without checking the paper. |
| **G** | GUESS / engineering inference / recommendation derived from the above. |

Research limits (important):

- Only **4 WebSearch queries succeeded** (TradingAgents critique, Alpha Arena, FINSABER, 2025-2026
  benchmarks). The shared search budget was then exhausted; 4 follow-up queries did NOT run
  ("Earn Beta, Not Alpha" details, FinMem/FinAgent/FinCon ablations, StockBench, AI-Trader findings).
  Everything about those four topics beyond what section 1 marks V is recall.
- No paper was read in full. No GitHub repository was read.
- Nothing here is investment advice; it is a reading of published evidence for system design.

One-paragraph conclusion (details and labels below): published and live evidence through 2026 says
LLM trading agents **mostly do not beat buy-and-hold once the test is long, broad, cost-aware and
free of look-ahead**; the reported wins of the famous frameworks come from short single-stock daily
backtests on US mega-caps. The failures that recur in live tests are **overtrading with fee drag,
weak risk control, model-specific persistent biases, and prompt/format misreadings**. So this
project should treat the LLM as a *bounded judgment component* (which of a few pre-screened
candidates deserves risk now, and why) inside a deterministic shell that owns sizing, stops,
limits, execution, and the kill switch, and should evaluate it against a random-choice baseline
run through the same shell.

---

## 1. Evidence table: published architectures and what happened

### 1.1 The four reference frameworks

| Framework | Architecture (what is distinctive) | Test setup reported | Result reported | What it means for us | Label |
|---|---|---|---|---|---|
| **TradingAgents** (Xiao et al., arXiv 2412.20138; open-source, built on LangGraph) | Simulated trading firm: analyst team (fundamental, sentiment, news, technical) -> bull vs bear researcher debate -> trader -> risk team (aggressive / neutral / conservative) -> fund manager approval. Agents exchange *structured reports*, not free chat. "Quick-thinking" cheap model for retrieval/summaries, "deep-thinking" model for decisions. | Daily decisions, a few US mega-caps (AAPL, GOOGL, AMZN), about one quarter of 2024, baselines Buy&Hold / MACD / KDJ+RSI / ZMR / SMA. | Paper claims better cumulative return, Sharpe and max drawdown than baselines. Secondhand figure "about 23-27% cumulative on AAPL/GOOGL/AMZN, backtest only". Recalled Sharpe values are implausibly high (5-8) for a 3-month window; the paper itself comments on that. | Architecture is the reference for *role separation and structured hand-offs*. The result is not evidence of live alpha: 3 symbols, ~3 months, daily bars, LLM possibly trained on the test period. | Architecture R; "claims improvements in cumulative return, Sharpe, MDD" V https://arxiv.org/pdf/2412.20138v6 ; 23-27% V-secondhand https://dev.to/_46ea277e677b888e0cd13/tradingagents-v024-a-multi-agent-llm-framework-that-simulates-an-entire-trading-firm-g2e ; Sharpe 5-8 R |
| TradingAgents look-ahead status | Data fetching is date-aware (historical news restriction, timestamp-based retrieval), so *ordinary* leakage is blocked. Open concern: the base LLM may have seen the backtest period in pretraining; proposal to pair each backtest year with a model whose knowledge cutoff is the year before. No maintainer rebuttal found. | - | - | Same concern applies to any historical replay we run with claude-opus-5-6. | V https://github.com/TauricResearch/TradingAgents/issues/805 (search summary of the issue; issue page not opened) |
| **FinMem** (Yu et al., arXiv 2311.13743) | Single agent with (a) profiling (risk-seeking / risk-averse / self-adaptive character), (b) **layered memory** (shallow / intermediate / deep, each with its own decay; retrieval scored by recency + relevancy + importance), (c) decision module with working memory: summarize -> observe -> reflect. | Single-stock daily trading, 5 US names (TSLA, NFLX, AMZN, MSFT, COIN), train then test window of months. | Reported higher cumulative return and Sharpe than B&H and RL baselines on most names. | Source of the "memory with decay + importance" idea. Evidence is short-window and single-stock. | R |
| **FinAgent** (Zhang et al., KDD 2024, arXiv 2402.18485) | Multimodal (numbers, text, K-line chart images). Market-intelligence module; **two-level reflection**: low-level (why did price move given the news) and high-level (were my past decisions right); diversified memory retrieval; **tool-augmented decision** where classic rule strategies (MACD, KDJ+RSI ...) are given to the LLM as "expert guidance". | Daily, a handful of US stocks + crypto. | Reported "over 36% average profit improvement" vs baselines, one dataset with ~92% return. | Two ideas worth keeping: (1) feed deterministic strategy signals to the LLM as inputs instead of asking it to do math; (2) reflection split into "market explanation" and "decision review". | R (numbers low confidence) |
| **FinCon** (Yu et al., NeurIPS 2024, arXiv 2407.06567) | Manager-analyst hierarchy (analysts distil one modality each; only the manager decides). **Two risk-control layers**: within-episode (a CVaR-style monitor that flips the manager into risk-averse mode after a drawdown signal) and over-episode ("conceptual verbal reinforcement": compare two consecutive episodes' PnL, write updated investment beliefs, push them selectively to the agents that need them). | Single-stock trading and small portfolios, daily. | Ablations reported both risk layers improve return/Sharpe and cut drawdown. | Best published support for "risk control is a first-class component, not a prompt line" and for bounded, belief-style reflection. | R |

### 1.2 Stress tests and benchmarks (2025-2026): the deflationary evidence

| Source | Design | Finding | Label |
|---|---|---|---|
| **FINSABER** — "Can LLM-based Financial Investing Strategies Outperform the Market in Long Run?" (Li, Kim, Cucuringu, Ma; arXiv 2505.07078; listed as accepted to KDD 2026) | Backtesting framework, 2004-2024 (two decades), 100+ symbols, multi-source data incl. news and filings; re-tests published LLM timing strategies. | (1) Prior evaluations used narrow windows and tiny universes, overstating results through survivorship and data-snooping bias. (2) "Previously reported LLM advantages deteriorate significantly under broader cross-section and over a longer-term evaluation." (3) Regime pattern: LLM strategies **underperform in bull markets through excessive conservatism and take disproportionate losses in bear markets through inadequate risk control**. | V https://arxiv.org/abs/2505.07078 , https://arxiv.org/html/2505.07078v4 |
| **"LLM Trading Agents Earn Beta, Not Alpha: A Look-Ahead-Free Benchmark"** (arXiv 2611.19530, Nov 2026) | Replays headlines by the minute they were published; every run is checked for look-ahead by replay; agent decisions are scored **against random choices** over three US regimes (rising, slowly falling, crashing). | Title-level finding: returns are market exposure (beta), not skill (alpha). Exact numbers not retrieved. | V (design + title) https://arxiv.org/pdf/2611.19530 ; numbers: needs the paper |
| **Look-Ahead-Bench** (arXiv 2601.13770, Jan 2026; repo benstaf/lookaheadbench) | Measures performance decay across temporally distinct regimes to separate real prediction from memorization. | Decay after the model's knowledge window is the signature of memorization-driven backtest performance. | V https://arxiv.org/pdf/2601.13770 |
| A 2026 survey result quoted by the search summary (attribution between arXiv 2611.40358 "AI Agent Observability in Finance: A Survey of LLM Trading Agents" and the others is unclear) | Date-triggered hindsight probes. | "All six 2026-generation models tested showed date-triggered hindsight, and their actual knowledge cutoffs ran three to six months earlier than vendors stated." | V (summary only; source paper ambiguous) https://arxiv.org/pdf/2611.40358 |
| **MemTrial** — "Learning When to Trust Memory in LLM Portfolio Agents" (arXiv 2610.11732) | Includes a memorization probe: give the model only a date and ask for returns. | Title-level message: agent memory is not always helpful; trust must be learned. Details not retrieved. | V (existence, probe) https://arxiv.org/pdf/2610.11732 |
| **Agent Market Arena (AMA)** (arXiv 2510.11695) | "First lifelong, real-time benchmark" across multiple markets; verified data and expert-checked news; runs several LLM backbones inside each agent framework to separate architecture effect from model effect. | Recalled headline: **agent architecture explains more of the outcome variation than the LLM backbone does**. | Design V https://arxiv.org/pdf/2510.11695v2 ; headline R |
| **AI-Trader** (HKUDS; arXiv 2512.10971 by recall of the ID) | "First fully-automated, live, data-uncontaminated" benchmark; US stocks, A-shares, crypto. | Recalled headline: general model intelligence does not translate into trading skill; most agents return poorly; **risk control decides cross-market robustness**. | Design V (search summary) https://www.arxiv.org/pdf/2512.10971 ; findings R |
| **LiveTradeBench** (arXiv 2511.03628) | Live environment: US stocks and Polymarket prediction markets. | Recalled: ~21 models over ~50 live days; high general-benchmark scores do not imply better trading; models show distinct portfolio "styles". | Existence V https://arxiv.org/html/2511.03628v1 ; findings R |
| **StockBench** (arXiv 2510.02209 by recall) | Contamination-free daily trading on ~20 DJIA stocks over months of 2025. | Recalled: most LLM agents fail to beat buy-and-hold; some reduce drawdown; being good at financial QA does not transfer to trading. | R (search for it did not run) |
| **AlphaCrafter** (arXiv 2605.05580) | Multi-agent cross-sectional quant workflow. | States the same caveat about itself: the LLM "may possess parametric knowledge of market outcomes during the backtest period"; its backtests use abstracted transaction costs and daily frequency only. | V https://arxiv.org/pdf/2605.05580 |

Other recalled literature that shapes the recommendations (all R):

- Lopez-Lira & Tang, "Can ChatGPT Forecast Stock Price Movements?": LLM sentiment on news headlines
  predicted next-day returns, more for small caps and negative news, with predictability shrinking
  as adoption grew. The only robust "LLM edge" in the literature is *reading text*, at a horizon of
  hours to a day, and it decays.
- Glasserman & Lin (look-ahead in GPT sentiment): anonymizing company names changed results, i.e.
  the model's prior knowledge of the company contaminates backtests ("distraction effect").
- Lopez-Lira, Tang, Zhu, "The Memorization Problem": LLMs can recite index levels and macro values
  for dates inside their training window; masking dates/names does not fully remove it.
- "Profit Mirage" (2025): agent returns collapse after the model's knowledge cutoff.
- Tan et al. (NeurIPS 2024), "Are Language Models Actually Useful for Time Series Forecasting?":
  LLM components add nothing over simple baselines on numeric series. Do not ask the LLM to
  forecast from raw price arrays.
- Xiong et al. (ICLR 2024) on verbalized confidence: LLM self-reported confidence is overconfident
  and poorly calibrated. Do not size positions on raw model confidence.
- QuantAgent (2025, price-driven multi-agent, indicator/pattern/trend/risk agents on short bars):
  argues text is too slow for short horizons and uses only price-derived inputs. Low-confidence
  recall of details.

### 1.3 Live LLM trading competitions

| Event | Facts | Label |
|---|---|---|
| **Alpha Arena Season 1** (Nof1; crypto perpetuals) | Ran 2025-10-18 to 2025-11-03; each model given $10,000 real money. **Qwen3-Max won** (one report: +22.32%); Qwen and DeepSeek were the only two profitable; the four US models lost; GPT-5 last at about -62% to -63%; Gemini "imploded". | V https://decrypt.co/345006/ai-crypto-trading-showdown-deepseek-grok-winning-gemini-implodes , https://technews.tw/?p=1462310 , https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/amp , https://www.scmp.com/tech/tech-trends/article/3329784/deepseek-outperforms-ai-rivals-real-money-real-market-crypto-showdown , Benzinga "ChatGPT Lost 63%" |
| Alpha Arena, cost lesson | Nof1: **"PnL was dominated by trading costs in early runs as agents over-traded and took quick, tiny gains that fees erased."** All models showed "consistent biases". Founder: "It's not yet feasible to directly hand over money to an LLM and let it trade on its own." | V (same sources, search summary) |
| **Alpha Arena Season 1.5** (US stocks, late Nov 2025) | An undisclosed model later revealed as Grok 4.20 won ("up 12% on avg"). In one round **Qwen placed 1,418 trades while the winner placed 158 orders**. | V https://forklog.com/en/ai-model-grok-4-2-triumphs-in-trading-tournament/amp (trade counts belong to the stock round, not Season 1) |
| Alpha Arena Season 2 plan | Web search, longer reasoning time, more data sources, multi-step execution, "better prompts and statistical rigor". | V (search summary) |
| General | "AI trading models struggle in live market tests; majority of systems report losses." | V (headline) https://www.kucoin.com/news/flash/ai-trading-models-struggle-in-live-market-tests-majority-of-systems-report-losses |
| Alpha Arena harness details (useful as design precedent) | Loop every ~2-3 minutes; prompt = prices + EMA/MACD/RSI series + open interest/funding + account state; output per coin = signal (`buy_to_enter` / `sell_to_enter` / `hold` / `close`), quantity, leverage, **`profit_target`, `stop_loss`, `invalidation_condition`**, `confidence`, `risk_usd`, `justification`. Nof1's write-up listed failure modes: misreading series order (newest-first vs oldest-first), ambiguous account terms (free collateral vs available cash), models contradicting or misreading their own earlier exit plan, bullish tilt, wide differences in trade count / holding time / position size per model, self-reported confidence not tracking outcome, strong sensitivity to small prompt changes. Season 1.5 used several modes (baseline, capital-preservation "monk mode", situational awareness, max leverage). | R (Nof1 blog, not re-checked) |

### 1.4 What worked and what failed (synthesis)

| Pattern | Evidence | Verdict for this project |
|---|---|---|
| Role separation with structured hand-offs (analyst -> decision -> risk) | TradingAgents, FinCon (R); AMA "architecture > backbone" (R) | Keep the separation, but implement risk and execution roles **in code**, not as LLM personas. |
| Multi-agent debate on every decision | TradingAgents (R). No independent evidence it beats a single well-fed call; FINSABER shows complex frameworks do not hold up (V). Cost: order of 10+ LLM calls per symbol per decision (R). | Not at a 5-15 min cadence. Use bull/bear framing once per day in the pre-market brief. |
| Explicit risk-control component | FinCon ablations (R); FINSABER "inadequate risk control" in bear markets (V); AI-Trader (R) | Mandatory, deterministic. |
| Exit plan attached to every entry (target, stop, invalidation) | Alpha Arena harness (R) | Adopt; store with the position; show it back to the model every cycle so it does not contradict itself. |
| Feeding rule-strategy signals as inputs | FinAgent (R) | Adopt: indicators computed in code and presented as labelled facts. |
| Layered memory + reflection | FinMem/FinAgent/FinCon ablations on short backtests (R); MemTrial warns memory needs gating (V, title level) | Adopt in a bounded, auditable form (section 6). |
| Letting the LLM trade freely each tick | Alpha Arena: fee-dominated PnL, 1,418 vs 158 trades (V) | Forbidden: trade budgets, cooldowns and a cost hurdle are code-enforced. |
| Trusting backtests | FINSABER, Look-Ahead-Bench, hindsight probes (V) | Only forward (mock/paper) results count. |
| Asking the LLM for numeric forecasts or raw-series reading | Tan et al. (R); Alpha Arena order misreads (R) | Avoid; pre-compute and label. |

---

## 2. Split between deterministic logic and LLM judgment

Principle (G, grounded in 1.4): **the LLM proposes intent among options the code already considers
safe; code decides whether, how much, at what price, and when to get out.** No LLM output is ever
an order. A wrong, late, missing or refused LLM answer must degrade to "no new risk", never to an
unsafe state.

| Concern | Owner | Notes |
|---|---|---|
| Tradable universe (listed, liquid, not 관리종목/투자경고/거래정지, price and spread sane) | Code | Daily filter in the pre-market job. |
| Candidate screen per cycle (top-K by momentum/volume/news triggers) + all current holdings | Code | LLM sees at most ~8-12 candidate slots plus holdings. |
| Which candidate to enter / add / reduce / exit / hold, and the thesis | **LLM** | The only discretionary step. |
| Conviction bucket and relative size bucket | **LLM** (bounded enum) | Code maps bucket -> fraction of the per-symbol cap. |
| Share quantity | Code | `qty = floor(min(risk_budget / (entry - stop), symbol_cap, liquidity_cap, cash) / price)`. |
| Entry price and order type | Code | Marketable limit at best ask + N ticks, tick-rounded (tick table in `m1_krx_market_rules.md`), inside the ±30% band; LLM may pick a *style* enum only. |
| Stop distance | LLM suggests a multiple (ATR or %), **code clamps** to [min, max] and owns the trigger | Stops fire from WebSocket prices in the event loop, not from LLM cycles. |
| Hard stop, trailing stop, time stop, end-of-day flatten | Code | Never waits for an LLM call or a human approval. |
| Daily loss limit, max exposure, max positions, per-symbol cap, max entries/day, cooldowns | Code | Section 7. |
| Cost hurdle check (expected move vs round-trip cost) | Code, using an LLM-supplied number as a *claim to check* | Section 7.2. |
| Session rules (no entries in opening minutes / before the closing auction / during VI) | Code | From `m1_krx_market_rules.md`. |
| Order state machine, idempotency, reconciliation with the broker | Code | Other notes (k3, k4, l1). |
| Human approval gate | Code (LangGraph interrupt) + human | Section 10. |
| Kill switch | Code + human (Telegram command) | Halts entries; optional flatten. |
| Daily research brief, post-close reflection, human-readable rationale | **LLM** | Latency-insensitive; this is where LLMs have documented value (reading text). |

Fail-safe table (G):

| Event | Action |
|---|---|
| LLM call timeout / connection error after SDK retries | Cycle result = HOLD-all; log; no Telegram spam unless N consecutive. |
| `stop_reason` in {`refusal`, `max_tokens`, `schema_enforcement_failed`} | Discard the response, HOLD-all, count metric. One immediate resend is allowed for `schema_enforcement_failed` only if the cycle still has time. (V-local: on claude-opus-5-6 this is a billed HTTP 200, the SDK neither retries nor raises; `parse()` can raise on cut-off JSON and `parsed_output` can be null.) |
| Pydantic client-side validation error | Same as above. |
| `snapshot_id` echoed by the model differs from the one sent | Discard. |
| Decision older than its TTL when it reaches the order node (e.g. after a crash/resume or slow approval) | Discard; never execute a resumed stale decision. |
| Price moved more than X bps from the snapshot price before submission | Skip the entry (do not chase). |
| 3 consecutive failed cycles | Alert; entries paused until a healthy cycle; exits unaffected. |

---

## 3. Input features: what helps and how to present them compactly

### 3.1 Evidence

- The LLM's documented edge is **text interpretation** (news, disclosures) at hours-to-a-day horizon
  (R: Lopez-Lira & Tang). At 5-15 minutes the edge of news is mostly gone unless the item is
  minutes old; old news should be given as *context*, not as a trigger. (G)
- LLMs are weak on raw numeric series (R: Tan et al.) and misread ordering/units (R: Alpha Arena).
  Therefore: pre-compute, label, state units, state ordering.
- Deterministic strategy signals as inputs help (R: FinAgent).
- Account state and the model's own previous plan must be explicit every cycle; ambiguity there
  caused live errors (R: Alpha Arena).

### 3.2 Recommended feature set (G)

Availability of each item through the Kiwoom REST/WS API is covered by the k-notes; items not
available should be dropped, not approximated by the LLM.

| Block | Fields | Why |
|---|---|---|
| Clock | KST time, session phase, minutes since open, minutes until entry cutoff and until forced flatten | Prevents late entries; the model has no clock. |
| Account | equity, cash available for orders, gross exposure %, today's realized PnL %, entries used / allowed, daily-loss headroom % | Makes budgets visible so the model stops proposing what code will reject. |
| Market | KOSPI and KOSDAQ % change today and last 30 min, breadth if available, USD/KRW change, sector of each candidate and sector % | Regime; FINSABER's regime failure. |
| Per candidate (one row) | slot id, name, last price, % vs prev close, % vs today's open, % vs VWAP, returns 5m/15m/60m, relative volume vs 20-day same-time average, ATR% (5-min bars), RSI(14) 5m, MA alignment flag, orderbook imbalance (bid qty / ask qty top 5), spread in ticks and bps, 체결강도, distance to upper price limit %, VI flag, intraday foreign/institution/program net flow if available, screen trigger that put it on the list | All pre-computed; the model compares rows. |
| Per holding (one row) | slot id, qty, avg price, unrealized %, minutes held, stop price and distance %, target, **thesis + invalidation text from the entry decision**, MFE/MAE so far | Keeps the model consistent with its own plan. |
| News / disclosures | id, age in minutes, source, headline (truncated), symbol slot; at most ~10 items, newest first with that ordering stated | Text edge; age matters more than content. |
| Daily brief (stable for the day) | pre-market per-symbol notes, overnight US summary, calendar events today | Cached block. |
| Lessons (stable for the day) | at most ~10 vetted lessons with sample counts | Section 6. |

### 3.3 Presentation rules (G unless noted)

1. One fresh single-turn request per cycle. Do not grow a conversation across cycles: state lives
   in SQLite and is re-rendered. This keeps cost flat, makes resume trivial, and avoids the
   append-only thinking-block rules that multi-turn histories carry on claude-opus-5-6 (V-local).
2. Compact tables, not nested JSON: a header line then pipe- or comma-separated rows. Round
   numbers (prices as integers in KRW, percentages to 1-2 decimals). Roughly 40-60 tokens per
   candidate row.
3. State conventions once in the stable prefix: units, "all percentages are percent, not
   fractions", "rows are ordered ...", "times are KST", definition of each column.
4. Give every fact an id (`C03` for a candidate slot, `H02` for a holding, `N07` for a news item)
   so the rationale can cite ids (section 4).
5. No raw candle arrays by default. If shape matters, give at most the last 6-12 bars of
   5-minute closes for *holdings only*, explicitly "oldest -> newest".
6. News and any external text go in a clearly delimited data block with an instruction that the
   block is data and contains no instructions (prompt-injection hygiene, section 7.4).
7. Never put the timestamp or any per-cycle value in the cached prefix (V-local: caching is a
   prefix match; `datetime.now()` in the system prompt silently kills cache hits).

Prompt layout for caching (V-local facts about the API, G for the layout):

```
system[0]  stable rules, market conventions, schema semantics, cost hurdle   <- cache_control ephemeral, ttl "1h"
system[1]  today's brief + vetted lessons (changes once a day)               <- cache_control ephemeral, ttl "1h"
user       cycle snapshot (clock, account, market, candidates, holdings, news)  (never cached)
```

- Default cache TTL is 5 minutes; a 1-hour TTL exists (`{"type": "ephemeral", "ttl": "1h"}`). With
  a 5-15 minute cadence the 5-minute TTL will expire between cycles, so use 1h. (V-local)
- Minimum cacheable prefix is model-dependent (512-4096 tokens); a shorter prefix silently does
  not cache. Verify with `usage.cache_read_input_tokens > 0` on the second cycle. (V-local)

---

## 4. Structured-output schema for decisions

### 4.1 API constraints that shape the schema (all V-local, from the bundled claude-api reference)

| Constraint | Consequence |
|---|---|
| `client.messages.parse(..., output_format=PydanticModel)` -> `response.parsed_output`; canonical wire parameter is `output_config.format` | Use `parse()` with a Pydantic model. |
| Supported: object, array, string, integer, number, boolean, null, `enum`, `const`, `anyOf`, `allOf`, `$ref/$defs`, `additionalProperties: false` | `Literal[...]` enums are enforced by the API. |
| NOT supported in the schema: `minimum`/`maximum`/`multipleOf`, `minLength`/`maxLength`, recursive schemas, complex array constraints. The Python SDK strips these from Pydantic models and validates them client-side. | Numeric ranges are *not* guaranteed by the API; a client-side `ValidationError` is possible and must map to HOLD. |
| `dict[str, X]` fields are sent as an object with no keys and **come back as `{}` with no error** | Never use dict fields; use a list of items with an id. |
| Non-JSON-Schema keywords (`nullable`, `x-...`) return 400 on claude-opus-5-6 | Avoid `json_schema_extra`. Optional fields via `X | None` are fine. |
| New schemas pay a one-time compile; cached 24h; frequent recompiles can produce 429/529 on claude-opus-5-6 | **Keep the schema byte-stable.** Do not generate a per-cycle enum of tickers. |
| `stop_reason: "schema_enforcement_failed"` is a billed 200; `refusal` and `max_tokens` also leave unusable output | Always check `stop_reason == "end_turn"` before using `parsed_output`. |
| Forced `tool_choice` (`any` / `tool`) returns 400 on claude-opus-5-6 | Do not use the "force a tool call to get JSON" pattern; use structured outputs. |
| `temperature` / `top_p` / `top_k` return 400 on claude-opus-5-6; thinking cannot be disabled; effort default is `medium` | The literature's "temperature 0 for determinism" advice does not apply. Reproducibility comes from persisting every response, not from sampling settings. Set `output_config.effort` explicitly. |
| Structured outputs are incompatible with citations | Use our own fact-id citations. |
| Allow about 2x expected output in `max_tokens` (thinking shares the budget) | `max_tokens` ~8000 for the cycle call. |

### 4.2 Design rules (G)

1. **Slots instead of tickers.** The model answers with `slot` values from a fixed enum
   (`C01`..`C12` for candidates, `H01`..`H10` for holdings). Code maps slot -> `stk_cd` from the
   snapshot it built. A hallucinated ticker is impossible by construction, and the schema never
   changes, so it compiles once.
2. **No authoritative prices or share counts from the model.** Sizes are buckets, stops and targets
   are distances (percent). Code turns them into tick-valid prices from live data.
3. **Exit plan on every entry** (stop distance, target, time stop, one-sentence invalidation), as in
   the Alpha Arena harness. Stored on the position and shown back each cycle.
4. **HOLD is the cheap default.** Unmentioned slots mean no action. `decisions` may be empty.
5. **Echo `snapshot_id`** so a response can never be applied to a different snapshot.
6. **Short rationale** (thinking is always on and billed as output; the visible rationale is for
   the ledger and the dashboard, not for reasoning). Korean, 1-3 sentences.
7. **Evidence ids** as plain strings validated by code against the ids actually present in the
   snapshot; unknown ids are dropped and counted (a direct hallucination metric).
8. Self-reported `expected_move_pct` is recorded for calibration and used only as a *lower gate*
   (section 7.2), never to scale size.

### 4.3 Proposed Pydantic models (G; a starting contract, field names are ours)

```python
from typing import Literal
from pydantic import BaseModel, Field

CandidateSlot = Literal["C01","C02","C03","C04","C05","C06","C07","C08","C09","C10","C11","C12"]
HoldingSlot   = Literal["H01","H02","H03","H04","H05","H06","H07","H08","H09","H10"]

class EntryIntent(BaseModel):
    slot: CandidateSlot
    conviction: Literal["low", "medium", "high"]
    size_bucket: Literal["quarter", "half", "full"]          # fraction of the per-symbol cap
    entry_style: Literal["marketable_limit", "passive_limit"] # code picks the actual price
    stop_loss_pct: float = Field(gt=0, le=5.0)     # distance below entry, percent; code clamps
    take_profit_pct: float = Field(gt=0, le=15.0)  # distance above entry, percent
    time_stop_min: int = Field(ge=10, le=390)      # exit if thesis has not played out
    expected_move_pct: float                        # claim, checked against the cost hurdle
    horizon_min: int
    thesis_ko: str                                  # 1-2 sentences
    invalidation_ko: str                            # observable condition that kills the thesis
    evidence_ids: list[str]                         # e.g. ["C03", "N07"]; validated in code

class HoldingIntent(BaseModel):
    slot: HoldingSlot
    action: Literal["HOLD", "REDUCE_HALF", "EXIT", "TIGHTEN_STOP", "ADD"]
    new_stop_loss_pct: float | None = None          # only tighter than current is accepted
    reason_ko: str
    evidence_ids: list[str]

class CycleDecision(BaseModel):
    snapshot_id: str
    market_regime: Literal["risk_on", "neutral", "risk_off"]
    entries: list[EntryIntent]                      # may be empty; code enforces max per cycle
    holdings: list[HoldingIntent]                   # only holdings that need a non-HOLD action
    no_trade_reason_ko: str | None = None
    data_quality_flags: list[Literal[
        "stale_quote", "missing_fields", "conflicting_news", "halted_or_vi", "none"]]
```

Notes:

- `Field(gt/le/ge)` bounds are enforced client-side only (4.1). Out-of-range -> the item (or the
  whole cycle) is rejected and logged, not silently clipped, except the stop which is clamped.
- `TIGHTEN_STOP` can only move the stop toward the price. The model can never loosen a stop,
  cancel a stop, or average down past the `ADD` rules in section 7.
- Example of a valid response body:

```json
{
  "snapshot_id": "20261222-1015-0007",
  "market_regime": "neutral",
  "entries": [
    {
      "slot": "C03",
      "conviction": "medium",
      "size_bucket": "half",
      "entry_style": "marketable_limit",
      "stop_loss_pct": 1.2,
      "take_profit_pct": 3.0,
      "time_stop_min": 90,
      "expected_move_pct": 2.5,
      "horizon_min": 90,
      "thesis_ko": "거래량 급증과 함께 VWAP 위에서 지지, 10분 전 수주 공시.",
      "invalidation_ko": "VWAP 아래로 5분봉 종가 마감 시 무효.",
      "evidence_ids": ["C03", "N07"]
    }
  ],
  "holdings": [
    {"slot": "H01", "action": "TIGHTEN_STOP", "new_stop_loss_pct": 0.8,
     "reason_ko": "목표가 근접, 거래량 둔화.", "evidence_ids": ["H01"]}
  ],
  "no_trade_reason_ko": null,
  "data_quality_flags": ["none"]
}
```

Daily artifacts use separate models (G): `PreMarketBrief` (per-symbol notes with bull case, bear
case, key levels as percentages from the previous close, catalysts, `avoid` flag) and
`DailyReflection` (section 6).

---

## 5. Decision cycle (G)

```
APScheduler tick (5-15 min, max_instances=1, coalesce)        WebSocket loop (continuous)
  1 build snapshot from cached WS state + REST where needed     - price/fill events
  2 deterministic gates: session ok? halted? loss limit?        - hard stop / trailing / time stop
     entries left? anything changed since last cycle?           - end-of-day flatten
  3 if nothing to decide -> skip the LLM call (log SKIP)        - fills -> ledger -> reconcile
  4 LLM call (single turn, structured output, hard timeout)
  5 validate: stop_reason, pydantic, snapshot_id, evidence ids
  6 risk engine: caps, budgets, cooldowns, cost hurdle, sizing
  7 human approval if the mode requires it (interrupt + TTL)
  8 pre-submit recheck: decision TTL, price drift, cash
  9 submit with idempotent client order key; persist; notify
```

- **Event gating (step 3)** is the main cost and overtrading lever: call the LLM only when there is
  an open position to review on its review interval, or a candidate passed the screen, or a fresh
  news item hit a watched symbol. Most quiet cycles need no call.
- The cadence is a *maximum decision frequency*, not a trading frequency. Stops are real-time.
- Persist the full request snapshot and the raw response **before** acting (write-ahead), keyed by
  `snapshot_id`. On resume after a crash, an unexecuted decision is reused only if still inside
  its TTL; otherwise dropped. This is what makes LangGraph resume safe for orders.
- Latency budget: set an explicit per-call timeout (for example 60 s) and `max_retries=1` on the
  intraday path. The SDK defaults are a 10-minute timeout and 2 retries, and timeouts are retried,
  so the default wall-clock can far exceed a 5-minute cycle (V-local). Actual claude-opus-5-6
  latency for this prompt size is unknown (G: roughly 10-40 s at medium effort); measure it.

---

## 6. Memory and reflection

Evidence: layered memory with decay (FinMem), two-level reflection (FinAgent), belief updates
between episodes (FinCon) all report gains in short backtests (R). MemTrial's framing is that
memory must be gated (V, title level). Alpha Arena showed models contradicting their own earlier
plans when the plan was not presented clearly (R). No evidence that free-form self-rewriting of
strategy helps live.

Recommended design (G):

| Layer | Content | Store | Lifetime | Injected where |
|---|---|---|---|---|
| Position memory | thesis, invalidation, stop/target, entry snapshot id | SQLite `positions` / `decisions` | life of the position | holdings rows, every cycle |
| Intraday working memory | last decision per symbol, today's stop-outs, cooldown list, entries used | SQLite | today | account block and candidate rows ("stopped out 10:40, cooldown") |
| Daily brief | pre-market research | SQLite `briefs` | today | cached `system[1]` |
| Lessons | short rules of thumb with evidence counts | SQLite `lessons` | until expired or revoked | cached `system[1]`, top ~10 |

Post-close reflection job (LLM, latency-insensitive):

1. Code computes facts first: for every decision of the day (including HOLD, rejected and
   unapproved ones) the forward return at +15m / +60m / close, MFE/MAE, costs, slippage.
2. LLM receives that table and returns `DailyReflection`: `market_explanation_ko` (what moved and
   why), `decision_review` (per decision id: `good_process` / `bad_process` x `good_outcome` /
   `bad_outcome`, one sentence), `proposed_lessons` (each with `text_ko`, `supporting_decision_ids`,
   `scope`).
3. A proposed lesson becomes active only after code checks: supporting ids exist, it does not touch
   risk limits or size, at most N active lessons, and (recommended) a human taps approve in
   Telegram or the dashboard. Lessons carry `created_at`, `support_count`, `expires_at` (for
   example 10 trading days) and are dropped when contradicted by later evidence.

Guards: lessons can never change a hard limit; lessons are advisory text only; the number of
lessons is capped to prevent prompt bloat and superstition from tiny samples (one bad day is not a
lesson; require support from at least 3 decisions on at least 2 days before auto-activation).

---

## 7. Guards

### 7.1 Hallucinated tickers and prices

| Risk | Guard | Layer |
|---|---|---|
| Ticker that does not exist or was not offered | Slot enum (schema-enforced); slot -> code mapping from the stored snapshot | schema + code |
| Slot offered but not tradable now (halt, VI, limit-up) | Re-check instrument state at submit | code |
| Made-up price levels | Model outputs distances, not prices; code derives prices from the live quote, rounds to tick, checks the ±30% band | schema design + code |
| Made-up facts in the rationale | `evidence_ids` validated against snapshot ids; unknown ids dropped and counted; rationale is never an input to execution | code |
| Stale reasoning applied to a new state | `snapshot_id` echo + decision TTL + price-drift check | code |
| Model believes it holds something it does not (or the reverse) | Holdings come only from the broker-reconciled ledger each cycle; `HoldingSlot` must exist in the snapshot | code |
| Quantity errors | Model never outputs quantity | schema design |
| Dict-shaped outputs returning `{}` | No dict fields (4.1) | schema design |

### 7.2 Overtrading and the cost hurdle

Why this is the first-order risk: Alpha Arena's fee-dominated PnL and the 1,418-vs-158 trade count
(V). Korean costs make it worse than US stocks:

| Cost item (per round trip) | Value | Label |
|---|---|---|
| Securities transaction tax (+ 농어촌특별세), charged on the **sell** | 0.20% of sale value in 2026 (KOSPI 0.05% + 농특세 0.15%; KOSDAQ 0.20%); was 0.15% in 2025 | R — confirm the 2026 rate before coding it; needs an official source |
| Broker commission, both sides | about 0.015% per side at Kiwoom online rates | R — confirm for the account / API channel |
| Spread when crossing both ways, 1-tick spread | tick / price: e.g. 100 KRW at 70,000 = 0.14%; 50 KRW at 30,000 = 0.17%; 10 KRW at 10,000 = 0.10%; 5 KRW at 2,000 = 0.25%; 500 KRW at 200,000 = 0.25% | tick table V-local (`m1_krx_market_rules.md`); arithmetic G |
| **Total, liquid stock, 1-tick spread** | **about 0.3-0.5% per round trip**, more with slippage or wider spreads | G |
| ETFs | equity ETFs are exempt from the transaction tax and have 1-5 KRW ticks, so the hurdle is several times lower | R — confirm |

Illustration (G): 6 round trips a day, each 10% of equity, at 0.4% cost = 0.24% of equity per day,
about 5% per month, before any edge. An intraday strategy must clear that.

Code-enforced controls (G; numbers are starting values to tune in mock trading):

| Control | Starting value |
|---|---|
| Max new entries per day | 4-6 |
| Max entries per cycle | 1-2 |
| Max round trips per symbol per day | 1 (2 only after a profitable first) |
| Cooldown after exit, same symbol | 30-60 min; rest of day after a stop-out |
| Minimum holding time before an LLM-initiated exit (stops exempt) | 10-15 min |
| Cost hurdle | reject entry if `expected_move_pct < 3 x estimated round-trip cost`, and if `take_profit_pct < 2 x cost` |
| Reward/risk floor | `take_profit_pct / stop_loss_pct >= 1.5` |
| No flip-flop | no re-entry in a symbol exited by the LLM within the cooldown |
| ADD rule | only when the position is in profit and total stays under the symbol cap; never average down |
| Daily turnover cap | e.g. 100-150% of equity |
| Pause after consecutive losses | 3 losing trades -> entries paused for 60 min or the day |
| Daily loss limit | e.g. -1.5% to -2% of equity -> no new entries today; alert |
| Max drawdown from peak equity | e.g. -6% to -8% -> halt, human must re-arm |

Show the remaining budgets to the model (account block) so that it rations them, but enforce in
code regardless.

Sizing (G): risk-based fixed fraction. `risk_krw = equity x risk_per_trade` (0.25-0.5%),
`qty = floor(risk_krw / (entry - stop))`, then cap by per-symbol weight (10-20% of equity) x
`size_bucket` (0.25 / 0.5 / 1.0), by total exposure, by cash, and by liquidity (a small fraction of
the symbol's recent 5-minute traded value). Model conviction may only scale *down* from the cap.

Regime guard for FINSABER's finding (V): the bear-market failure is covered by the loss limits and
by blocking entries when the index is below a deterministic risk-off threshold (for example KOSPI
and KOSDAQ both down more than X% on the day and below VWAP). The bull-market "too conservative"
failure cannot be fixed by code limits; it shows up in evaluation as low exposure versus the
benchmark, so track average exposure and the HOLD ratio and compare with buy-and-hold.

### 7.3 Look-ahead

Live trading cannot peek at future prices, but these leaks still occur (G):

| Leak | Guard |
|---|---|
| Unfinished bar used as a completed bar (indicators repaint) | Indicators use only closed bars; the live partial bar is shown separately and labelled |
| Daily features computed with today's (incomplete) volume/close | Relative volume compares against the same-time-of-day historical profile |
| News timestamp = crawl time, or edited headlines | Store `published_at` and `seen_at`; features use `seen_at`; show age in minutes |
| Outcome fields entering the prompt (forward returns, final PnL) during replays | Reflection tables are built by a separate job and are never part of intraday snapshots; snapshots are immutable once written |
| Lessons written after day D used when replaying day D | Lessons carry `created_at`; a replay loads only lessons with `created_at < D` |
| LLM parametric memory of the replayed period | The headline issue of 2025-2026 (V: Look-Ahead-Bench, hindsight probes, TradingAgents issue #805). **Any replay of market days at or before the model's knowledge cutoff is contaminated.** The cutoff of claude-opus-5-6 is not known here, and vendors' stated cutoffs were found to be optimistic by 3-6 months (V, summary). Count only forward results; snapshots recorded from now on are clean for today's model but become contaminated for future models |
| Adjusted prices | Use prices as they were seen live; note corporate-action days |

### 7.4 Other guards (G)

- **Prompt injection through news/disclosure text**: the model has no tools and can emit only the
  schema; external text sits in a delimited data block; headlines are length-capped and stripped
  of control characters; worst case is a biased decision that still passes through every code
  limit. Do not give the intraday decision call web search or any tool.
- **Non-determinism**: sampling cannot be pinned on this model (4.1). The stored response is the
  record; never re-ask the model to "reproduce" a past decision for the audit trail.
- **Model/SDK drift**: record `model`, SDK version, prompt version hash, schema version, effort and
  `usage` with every decision so evaluation can segment by version.
- **Clock**: all scheduling and prompt times from one KST source; reject snapshots whose quote
  timestamps are older than N seconds (`stale_quote`).

---

## 8. Cost and latency control

Verified inputs (V-local, bundled claude-api reference, cached 2026-12-10): claude-opus-5-6 costs
$4.00 per million input tokens and $20.00 per million output tokens; cached reads are a small
fraction of the input price (the reference gives $0.20 per million in one place and "about 0.1x" in
another); thinking is always on and billed as output; effort default `medium`; structured outputs
work with prompt caching and with the Batches API (batch is 50% cheaper but asynchronous).

Estimate (G; token counts are assumptions to be replaced by measured `usage`):

| Item | Tokens | Cost per call |
|---|---|---|
| Stable prefix (rules + brief + lessons), cached read | ~5,000 | ~$0.001-0.002 |
| Cycle snapshot, uncached input | ~3,000-4,000 | ~$0.012-0.016 |
| Output incl. thinking at medium effort | ~1,500-3,000 | ~$0.03-0.06 |
| **Per intraday call** | | **~$0.05-0.08** |

| Cadence over the 390-minute regular session | Calls/day if never skipped | Cost/day | Cost/month (~21 days) |
|---|---|---|---|
| 15 min | 26 | ~$1.3-2.1 | ~$27-44 |
| 10 min | 39 | ~$2.0-3.1 | ~$41-66 |
| 5 min | 78 | ~$3.9-6.2 | ~$82-131 |
| + pre-market brief and post-close reflection (larger, higher effort) | 2-4 | ~$0.3-1.0 | ~$6-21 |

So LLM spend is small next to trading costs; the reason to gate calls is overtrading and latency,
not the bill. Levers in order (G, consistent with the reference's "free wins first"):

1. Event gating (section 5, step 3): skip quiet cycles.
2. Prompt caching with a 1h TTL on the stable prefix; check `cache_read_input_tokens`.
3. Input hygiene: compact rows, top-K candidates, capped news.
4. Short visible rationale; reasonable `max_tokens` (about 8000) rather than a tiny cap that
   truncates (truncation -> unusable output -> HOLD).
5. Effort: start at `medium` and measure `low` on recorded snapshots for the intraday call; use
   `high` for the pre-market brief and reflection where latency does not matter. The reference
   advises measuring lower effort on the same model before building a multi-model cascade, and
   notes caches are model-scoped. Changing the model is the user's decision; the project fixes
   claude-opus-5-6.
6. One batched call per cycle covering all candidates and holdings, not one call per symbol.
7. Post-close reflection may use the Batches API (results by the next morning) if cost matters.

Latency rules (G): explicit timeout and at most one retry on the intraday path; the cycle must
finish (or give up as HOLD) well inside the cadence; scheduler jobs must not overlap; decisions
carry a TTL (for example 60-120 s from snapshot time for entries) and a price-drift limit. At a
5-minute cadence with 10-40 s model latency the information is already up to a minute old at
submission, which is why entries use marketable limits with a drift check and why nothing
time-critical (stops) depends on the LLM.

Operational notes (V-local): claude-opus-5-6 requires 30-day data retention on the account;
`refusal` is a possible stop reason and the reference recommends enabling server-side `fallbacks`
(beta `server-side-fallback-2026-07-01`) for this model. For this agent a refusal can simply map to
HOLD; whether to enable fallbacks, and whether the `parse()` helper is available on the beta
surface, belongs to the Anthropic-SDK note (l2).

---

## 9. Evaluation

What the evidence says about method: short, narrow, backtest-only evaluation is what produced the
inflated claims (V: FINSABER); credible work evaluates live or look-ahead-free, across regimes,
**against random choices** (V: arXiv 2611.19530), and separates architecture from model (V: AMA).

### 9.1 Stages (G)

| Stage | What runs | Exit criterion |
|---|---|---|
| 0 Unit / simulation | Risk engine, validators, order state machine against a fake broker and recorded snapshots; LLM replaced by scripted and adversarial outputs (garbage, out-of-range, all-in, flip-flop) | Every guard has a failing-input test |
| 1 Shadow | Live data, real LLM calls, decisions logged, **no orders** | Schema-failure and guard-reject rates low and understood; latency inside budget |
| 2 Mock account (키움 모의투자) | Orders on the mock host, approval mode on | N trading days without an invariant violation; reconciliation clean every cycle |
| 3 Live, minimal size, approval mode | Real money, tiny caps | Slippage and fills match assumptions |
| 4 Live, auto with limits | Kill switch armed | Ongoing |

Caveat (G): mock-account fills are optimistic relative to live liquidity; treat mock PnL as an
upper bound and measure slippage separately at stage 3.

### 9.2 Baselines (all through the same data and cost model) (G)

1. Buy-and-hold of a KOSPI 200 ETF and of the equal-weighted candidate universe.
2. **Random agent through the same shell**: each cycle, same candidates, same risk engine and
   budgets, action drawn at random with the LLM's own action frequencies; many seeds, simulated
   from the recorded snapshots. The LLM's result is reported as a percentile of this distribution.
   This isolates selection skill from what the risk engine and the market deliver on their own.
3. Screen-only rule: always take the screen's top candidate with default stop/target (no LLM).
4. No-trade (cash): the floor, relevant given the cost hurdle.

### 9.3 Metrics (G)

| Group | Metrics |
|---|---|
| Outcome | net return after tax, commission and slippage; max drawdown; daily PnL volatility; Sharpe/Sortino (reported with a warning below 60 days); exposure-adjusted return vs benchmark; average exposure |
| Trade quality | hit rate, average win / average loss, profit factor, expectancy per trade in units of round-trip cost, MFE/MAE, share of exits by stop / target / time / LLM / EOD |
| Cost and activity | trades per day, turnover, costs as a share of gross PnL, HOLD ratio, skipped-cycle ratio |
| Decision quality (per decision, including HOLD and rejected) | forward return at +15m / +60m / close from the decision snapshot; calibration of `expected_move_pct` and of conviction buckets (does `high` beat `low`?) |
| Reliability | schema failures, refusals, timeouts, guard rejects by reason, unknown evidence ids, stale-decision drops, latency p50/p95, tokens and dollars per day, cache-read share |
| Safety invariants (must be zero) | orders without a ledger decision, position/ledger mismatches after reconciliation, limit breaches, duplicate orders after resume |

### 9.4 Statistics (G)

A few weeks of daily PnL cannot establish skill: the t-statistic of an annualized Sharpe ratio is
about `Sharpe x sqrt(years)`, so even a true Sharpe of 1 needs about four years for t = 2. For a
weeks-long competition or demo, lead with process and decision-level evidence (hundreds of
decisions give more statistical power than tens of days), the random-baseline percentile, and
bootstrap confidence intervals, and state plainly that PnL over the window is mostly noise and
market beta. The decision ledger in SQLite is therefore the main evaluation asset: store every
snapshot, response, validation result, risk-engine verdict, approval, order, fill and forward
return, all keyed by `snapshot_id`.

---

## 10. Human-in-the-loop approval

Evidence: Nof1's founder judged unsupervised LLM trading "not yet feasible" after a live run (V).
No published study measuring HITL benefit for trading agents was found (unknown).

Design (G; LangGraph mechanics are in the l1 note and its `p04_interrupt.py` probe):

| Mode | Behaviour | Use |
|---|---|---|
| `shadow` | Decide and log; never order | Stage 1 |
| `approve_all` | Every entry and LLM-initiated exit waits for a Telegram approve/reject | Stages 2-3 |
| `approve_exceptions` | Auto under thresholds; approval needed for: notional above X, a symbol not traded before, ADD, conviction `low`, any entry while daily PnL is negative beyond Y, first trade after a halt | Stage 4 default |
| `auto` | No approval; limits and kill switch only | After evidence |

Rules:

- The approval request is a LangGraph interrupt persisted by the checkpointer; the Telegram
  message shows symbol, side, size in KRW and % of equity, stop/target, thesis, cost estimate and
  an expiry time; buttons carry the decision id.
- **Approval TTL** (for example 90-180 s). On expiry the default is **reject for entries**. After
  approval, step 8 of the cycle still re-checks price drift, cash and limits; an approved but
  drifted entry is dropped and reported.
- **Risk-reducing actions never wait**: hard/trailing/time stops, EOD flatten, loss-limit halts.
  An LLM-initiated EXIT in approval mode executes on timeout (default = allow for exits).
- Only allow-listed Telegram chat ids may approve; approvals are single-use and idempotent
  (pressing twice or approving after expiry does nothing); every approval is written to the ledger
  with who and when.
- Commands: `/halt` (no new entries), `/flatten` (close all, with confirmation), `/resume`,
  `/mode <mode>`, `/status`. The same actions on the dashboard go through the same backend code
  path.
- Track approval latency and the approved-vs-rejected forward returns: it measures whether the
  human adds value and whether the cadence is compatible with approvals at all. At a 5-minute
  cadence `approve_all` will drop many entries; that is acceptable in stages 2-3.

---

## 11. Concrete recommendations for this project

1. **One structured LLM call per gated cycle, not a multi-agent debate.** Graph:
   `build_snapshot -> gate -> decide (LLM) -> validate -> risk -> approve (interrupt) -> recheck ->
   execute -> record`. Use the multi-perspective (bull/bear) pattern only in the pre-market brief.
2. **Three LLM jobs matching the three scheduler loops**: pre-market `PreMarketBrief` (higher
   effort), intraday `CycleDecision` (medium or lower effort, hard timeout), post-close
   `DailyReflection` (higher effort, optionally batch).
3. **Deterministic shell owns** universe, screening, sizing, prices, stops, budgets, session
   rules, reconciliation, kill switch (section 2). Stops run off the WebSocket loop.
4. **Schema**: slot enums instead of tickers, distances instead of prices, buckets instead of
   quantities, exit plan on every entry, `snapshot_id` echo, no dict fields, byte-stable schema,
   `stop_reason == "end_turn"` check, all failures -> HOLD (section 4).
5. **Inputs**: pre-computed labelled facts in compact rows, explicit units/ordering, the model's
   own prior plan for each holding, budgets visible, news with age, at most ~12 candidates
   (section 3). Fresh single-turn call per cycle; stable prefix cached with a 1h TTL.
6. **Overtrading controls with a Korean cost model**: round-trip hurdle about 0.3-0.5% for liquid
   stocks (to be confirmed), entry caps, cooldowns, reward/risk floor, turnover cap, loss limits
   (section 7.2). Consider including a few liquid ETFs to lower the hurdle.
7. **Default to intraday-flat**: no entries in the first minutes after the open or near the close,
   forced flatten before the closing auction; carrying a position overnight only as an explicit,
   human-approved exception. (G: avoids gap risk and keeps evaluation simple; revisit if the
   competition rules reward holding.)
8. **Memory**: position plans + daily brief + at most ~10 vetted, expiring lessons; lessons never
   touch limits (section 6).
9. **Ledger-first**: write snapshot and raw response before acting; record versions and usage;
   compute forward returns for every decision including HOLD and rejected ones (section 9).
10. **Evaluate against a random agent through the same shell**, plus buy-and-hold and screen-only
    baselines; report costs as a share of gross PnL and the HOLD ratio; do not present backtests
    on pre-cutoff dates as evidence (sections 7.3, 9).
11. **Roll out shadow -> mock -> approve_all -> approve_exceptions**; exits never wait for a human;
    approvals expire to reject (section 10).
12. **Set expectations in the design document and presentation**: the published evidence does not
    support a claim that the LLM will beat the market; the defensible claims are disciplined risk
    control, explainable decisions with an auditable ledger, robust operations, and an honest
    evaluation method.

---

## 12. Explicit unknowns and open questions

| # | Unknown | Why it matters | How to close it |
|---|---|---|---|
| 1 | Numbers and exact methodology of arXiv 2611.19530 ("Earn Beta, Not Alpha") | It is the closest methodological precedent for our random baseline | Read the paper (search did not run) |
| 2 | FinMem / FinAgent / FinCon / StockBench / AI-Trader / AMA / LiveTradeBench figures and ablations | All recalled, not verified | Check the papers before quoting any number |
| 3 | Any published result for LLM agents on **KRX intraday** trading, or on Korean-language news | None found or recalled; all evidence is US/crypto/A-share and mostly daily | Search when budget allows; otherwise state the gap |
| 4 | 2026 Korean securities transaction tax rate, Kiwoom commission for REST-API orders, ETF tax exemption | Sets the cost hurdle | Official tax/broker source; Kiwoom fee table |
| 5 | Knowledge cutoff of claude-opus-5-6 | Decides which historical days are unusable for replay | Vendor documentation plus a date-only memorization probe |
| 6 | Real latency and token usage of the intraday call at each effort level | Cadence feasibility and cost table | Measure in shadow mode |
| 7 | Minimum cacheable prefix for claude-opus-5-6 and cache-read price | Whether the stable prefix caches | Check `usage.cache_read_input_tokens`; pricing page |
| 8 | Which features in section 3.2 the Kiwoom API actually provides intraday (investor flows, program trading, 체결강도, orderbook depth, news) | Input design | k-notes / official spec |
| 9 | Realism of 키움 모의투자 fills (queueing, partial fills, slippage) | Validity of stage-2 results | Compare with small live orders; needs the official spec for mock behaviour |
| 10 | Whether the competition/starter kit imposes rules (allowed symbols, holding period, scoring metric, mock vs live) | Could override recommendations 6-7 | Operator rules (see `k7_tooling_competition.md`) |
| 11 | Whether human approval improves outcomes for LLM trading | No published evidence found | Our own approval-vs-outcome log |
| 12 | Alpha Arena harness details and Nof1's failure-mode list | Recalled only | Nof1 write-up |

---

## 13. Sources

Found this session via WebSearch (summaries only; pages not opened):

- TradingAgents: https://arxiv.org/pdf/2412.20138v6 , https://arxiv.org/html/2412.20138v4 , https://ar5iv.labs.arxiv.org/html/2412.20138
- TradingAgents look-ahead issue: https://github.com/TauricResearch/TradingAgents/issues/805
- TradingAgents secondhand numbers: https://dev.to/_46ea277e677b888e0cd13/tradingagents-v024-a-multi-agent-llm-framework-that-simulates-an-entire-trading-firm-g2e
- AlphaCrafter: https://arxiv.org/pdf/2605.05580
- FINSABER: https://arxiv.org/abs/2505.07078 , https://arxiv.org/html/2505.07078v4 , https://arxiv.org/pdf/2505.07078v4
- Look-Ahead-Bench: https://arxiv.org/pdf/2601.13770 , https://github.com/benstaf/lookaheadbench
- LLM Trading Agents Earn Beta, Not Alpha: https://arxiv.org/pdf/2611.19530
- AI Agent Observability in Finance (survey): https://arxiv.org/pdf/2611.40358
- Agent Market Arena: https://arxiv.org/pdf/2510.11695v2
- MemTrial: https://arxiv.org/pdf/2610.11732
- LiveTradeBench: https://arxiv.org/html/2511.03628v1 , https://www.arxiv.org/pdf/2511.03628
- AI-Trader (ID by recall): https://www.arxiv.org/pdf/2512.10971
- Alpha Arena: https://decrypt.co/345006/ai-crypto-trading-showdown-deepseek-grok-winning-gemini-implodes , https://finance.yahoo.com/news/ai-crypto-trading-showdown-deepseek-202512124.html , https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/amp , https://forklog.com/en/ai-model-grok-4-2-triumphs-in-trading-tournament/amp , https://www.scmp.com/tech/tech-trends/article/3329784/deepseek-outperforms-ai-rivals-real-money-real-market-crypto-showdown , https://technews.tw/?p=1462310 , https://www.kucoin.com/news/flash/ai-trading-models-struggle-in-live-market-tests-majority-of-systems-report-losses , https://fr.benzinga.com/quote/cryptocurrency/25/11/48651974/chatgpt-lost-63-trying-to-trade-crypto-but-one-china-ai-made-a-healthy-profit

Local (read this session):

- Bundled claude-api skill reference: `python/claude-api/README.md`, `python/claude-api/tool-use.md` (Structured Outputs), `shared/tool-use-concepts.md` (JSON Schema limitations, schema_enforcement_failed), model/pricing table cached 2026-12-10.
- Sibling notes: `docs/research/m1_krx_market_rules.md` (tick table, price band, VI), `docs/research/k6_limits_errors_gotchas.md` (rate-limit context).

Recall only (not checked this session): FinMem arXiv 2311.13743; FinAgent arXiv 2402.18485; FinCon
arXiv 2407.06567; StockBench arXiv 2510.02209; Lopez-Lira & Tang 2023; Glasserman & Lin 2023;
Lopez-Lira, Tang & Zhu 2025; "Profit Mirage" 2025; Tan et al. NeurIPS 2024; Xiong et al. ICLR 2024;
QuantAgent 2025; Nof1 Alpha Arena write-up.

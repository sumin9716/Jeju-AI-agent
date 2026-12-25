# risk.md — 리스크 게이트, 수량·가격, 보호 청산

상태: 상세 설계(구현 기준). 상위 문서는 `docs/ARCHITECTURE.md`(이하 "아키텍처")와 `src/kiwoom_agent/core`(이하 "core")이고 둘이 이 문서보다 우선한다. 이 문서는 둘이 열어 둔 것만 적는다. 표기: `s`는 설정(`TraderSettings`) 한 벌, 식의 설정 이름은 필드 이름(소문자)이고 환경 변수 이름은 그 대문자다.

## 0. 읽기 안내

| 패키지 | 파일 | 이 문서에서 읽을 절 | 아키텍처 | core |
|---|---|---|---|---|
| W2-18 리스크 순수·매도 | `risk/sizing.py`, `risk/pricing.py`, `risk/rules_sell.py`, `risk/presubmit.py` | 1, 2, 3, 4, 5, 13(1~7행, 19행), 14.1, 15, 16(L4), 17 | 3.4, 4.3, 4.5, 5.1, 5.2, 7.1(4단계), 7.3(가용 현금의 식), 7.5(3단계), 10.1(청산 규칙·재검사·비용 모형), 10.3 | `models_trading`(`RiskView`, `SymbolView`, `RiskCounters`, `RiskVerdict`, `RuleResult`, `PricePolicy`, `IntentDraft`, `OrderIntent`), `models_market`(`Quote`, `BookTop`, `SymbolStatus`, `Instrument`, `CostEstimate`, `SessionInstants`), `models_account`(`Position`, `SymbolBlock`), `models_ops.TradingStateRecord`, `enums`, `ids`(의도 id의 식 — S06), `money`, `timeutil`, `transitions.permits`, `settings`(`TraderSettings`, `HARD_LIMITS`) |
| W3-06 리스크 게이트 | `risk/manager.py`, `risk/rules_buy.py`, `risk/counters.py` | 1, 2, 3(쓰는 함수), 6, 7, 8, 12, 13, 14.2, 15, 16, 17 | 3.3(I-7), 3.4, 4.3~4.5, 5.7, 5.8, 6.7(`risk.*`, `trading.canary_promoted`), 7.3(8단계, 가용 현금의 식), 7.4(8단계), 10.1, 10.3, 16(F11, F14, F24, F41) | W2-18의 것 + `ports_services`(`RiskPort`, `PortfolioPort`, `MarketDataPort`, `CostPort`, `MarketCalendarPort`, `TradingStatePort`, `EventPublisher`, `EventBus`), `ports_repos`(`DatabasePort`, `Tx`, `IntentRepo`, `OrderRepo`, `PositionRepo`, `AccountRepo`, `ReferenceRepo`, `AgentRunRepo`, `KvRepo`, `KV_RISK_CANARY`), `models_agent`(`ContextSnapshot`, `CycleContext`, `FeatureRow`), `events`(`LimitBreached`, `CanaryPromoted`, `NewEvent`), `ids.snapshot_id`, `clock.Clock` |
| W3-12 보호 청산 | `stops/service.py`, `stops/preclose.py`, `stops/watch.py` | 1, 2.1, 4(청산 초안이 받는 판정), 9, 10, 11, 13, 14.3, 15, 16, 17 | 4.3~4.5, 5.7, 5.8, 6.7(`stops`가 구독하는 행), 7.5, 7.7.1(12·13단계), 8.6(`PositionPlan`), 10.2, 12.2, 16(F02, F20, F21, F37, F40, F42) | `ports_services`(`ProtectiveStopsPort`, `IntentSink`, `OrderExecutionPort`, `MarketDataPort`, `CostPort`, `MarketCalendarPort`, `TradingStatePort`, `ReconcilerPort`, `NotifierPort`, `EventPublisher`, `EventBus`), `ports_repos`(`DatabasePort`, `Tx`, `PositionRepo`, `IntentRepo`, `AccountRepo`, `ReferenceRepo`, `AgentRunRepo`), `models_account`(`Position`, `PositionPlan`, `PositionPlanEvent`, `PositionPlanPatch`, `TightenResult`, `AccountSnapshot`, `Holding`), `models_trading`(`IntentDraft`, `IntentFilter`, `ProposeResult`, `Order`), `models_market`(`Quote`, `SessionInstants`, `SymbolStatus`, `Instrument`), `models_ops.NotificationDraft`, `events`(`ProtectiveExit`, `PlanUpdated`, `ComponentStatusChanged`, `NewEvent`, `EventRecord`), `enums`(`StopTrigger`, `StopKind`, `PlanEventKind`, `TightenReject`, `CancelReason`, `SubmitResult`, `QuoteSource`, `CallPriority`), `errors`(`MarketDataStale`, `CalendarMissing`, `StorageError`, `LedgerUnavailableError`, `ContractError`), `ids`(`stop_intent_id`, `eod_intent_id`), `timeutil.trade_date_of`, `transitions.PLAN_TRANSITIONS`, `clock.Clock`, `settings.TraderSettings` |
| (W2-17, `execution.md` 소유) | `stops/levels.py` | 9 — 식의 근거와 골든 값. 시그니처의 원본은 `execution.md` 3.3절 | 10.2 | `money` |
| (W3-07, `ops.md` 소유) | `control/trading_state.py` | 12 — 사유 목록, 누가 올리는가, 해제 조건 | 3.4, 8.3 | `transitions`(`REASON_RULES`, `auto_release_kind`) |

## 1. 범위

**이 문서가 정한다**: 진입·청산 규칙의 식과 입력과 사유 코드(4~6절), 판정의 조립과 JSON 모양(2.4절), 카운터(7절), `PriceStyle`별 가격 식과 `PricePolicy` 채움(3절), 전송 직전 재검사와 이탈 식(5절), 카나리의 조건과 승격(6.4·8.3절), `RiskView`를 만드는 법(8.2절), 보호 가격 식과 반올림(9절), 보호 청산 서비스(10절), 마감 전 점검(11절), 거래 상태 사유의 발생·해제 조건(12절).

**정하지 않는다**:

| 주제 | 문서 |
|---|---|
| 규칙의 순서·기본값·수량 식의 골격(10절), 허용 행렬(3.4절), 전이표(8.3·8.6절) | 아키텍처 |
| 의도의 저장·예약·승인·제출·재호가 사슬·취소, `funds.available_cash`·`funds.sellable_qty`의 식, 계좌 대사, 일일 손실·낙폭의 **발생 판정과 이벤트**, `stops/levels.py`의 시그니처 | `execution.md` |
| 호가 단위·제한폭 함수(`market/ticks.py`), 비용 일정과 `CostPort`, 시세 캐시·VI 보류·`ensure_quote` | `marketdata.md` |
| 거래 상태의 저장·전이·부수 효과·자동 해제 **실행**, 런타임 설정, `SystemGuard` | `ops.md` |
| 판단 초안(`IntentDraft`)의 내용, 스냅샷, 게이트 G1~G10 | `agent.md` |
| 테이블과 저장소 SQL(이 문서의 SQL은 **검증용 참조**다 — 7.4절), 이벤트 버스 | `storage.md` |
| testkit(빌더·가짜·`@virtual`), e2e 시나리오 | `testing.md` |
| 이벤트를 Telegram 문구로 바꾸는 일 | `notify_reporting.md` |

## 2. 공통 규약

### 2.1 기호와 입력

| 기호 | 뜻 |
|---|---|
| `s` | 호출 한 번에 한 번 읽은 `TraderSettings`(`settings()` 제공자의 반환값). 서비스는 설정 객체가 아니라 `Callable[[], TraderSettings]`를 받는다(런타임 설정 반영) |
| `view`, `sv`, `c` | `RiskView`, `view.symbol(symbol)`(준비 안 된 종목은 빈 `SymbolView`), `view.counters` |
| `now`, `d` | `view.as_of`, `view.trade_date`. 규칙은 시계를 읽지 않는다 |
| `m` | `timedelta(seconds=s.system_clock_skew_margin_s)`(기본 2초). 주문 창은 양 끝을, 진입 창은 **마감 쪽만** 안쪽으로 줄인다. 진입 창의 시작에는 두지 않는다 — 그날의 첫 슬롯이 창이 열리는 바로 그 시각이고(아키텍처 6.9절), 개장 10분 뒤라 시계 오차로 장이 닫혀 있을 일이 없다 |
| `floor_tick(x)`, `ceil_tick(x)`, `tick_size(p)` | 2.5절의 `TickFns` |
| `age(x)` | `timeutil.seconds_between(x.received_at, now)`. 시세·호가의 나이는 **수신 시각** 기준이다 |

리스크의 세 함수는 순수하다: `evaluate_entry`·`evaluate_exit`·`presubmit`은 `(입력, view, s)`만 보고 I/O·시계·난수·전역 상태를 쓰지 않는다. 같은 인자면 같은 판정이다.

### 2.2 숫자와 반올림

- 금액은 `int`(원), 비율은 `Decimal`(% 단위), bps는 `Decimal`. `float`는 나이(초)에만 쓴다.
- 비율 계산은 `money.pct_change`, `money.pct_of`, `money.spread_bps`, `money.quantize_pct`(소수 4자리, 사사오입)만 쓴다. 0으로 나누는 경우(`ValueError`)는 호출 전에 걸러 그 규칙의 `REJECT`·`SKIP`으로 만든다.
- 한도 금액은 `money.krw_from_pct`(버림). 수량은 항상 `floor`(음수는 0).
- 매수 지정가는 `floor_tick`, 매도 지정가와 보호 가격의 반올림은 9절 표. 가격 식의 중간값은 `Decimal`로 계산하고 마지막에 한 번만 틱에 맞춘다.
- 수수료 추정은 `money.charge_krw(notional, rate, rounding=Rounding.CEIL)`(예약이 모자라지 않게 올림).

### 2.3 `RuleResult` 문자열

`observed`·`limit`은 사람이 읽는 값, `note_ko`는 **원인 코드로 시작**한다.

| 종류 | 형식(함수, 2.7절) | 예 |
|---|---|---|
| 금액·가격 | `fmt_krw(n)` | `7,498,400원` |
| 수량 | `fmt_qty(n)` | `104주` |
| 비율 | `fmt_pct(x)` — 소수 4자리 고정 | `1.1392%` |
| bps | `fmt_bps(x)` — 소수 4자리 고정 | `13.9179bps` |
| 틱·초·건수 | `fmt_n(n, unit)` | `3틱`, `4초`, `2건` |
| 그 밖 | enum의 `.value`, 여러 값은 `", "`로 잇는다 | `HALTED: daily_loss` |

- `note_ko` = `"<cause>"` 또는 `"<cause>: <한국어 한 문장>"`. `<cause>`는 `[a-z0-9_]+`이고 이 문서의 규칙 표에 있는 것만 쓴다. 문장은 구현자가 정한다(테스트는 `cause_of(result)`만 본다). `PASS`·`SKIP`의 `note_ko`는 표에 원인이 적힌 경우에만 채운다.
- 세 문자열 모두 `ShortText`(200자)다. 넘으면 199자 + `…`로 자른다(`_short`).
- **사유 코드**: `RiskVerdict.reason_code`는 판정을 결정한 규칙의 `rule_id`(`"B14"`, `"S04"`, `"P6"`)다. 세부 원인은 그 규칙 행의 `cause_of(result)`다. 로그·알림에서 둘을 함께 적을 때는 `"B14/spread_ticks"` 꼴로 쓴다.

### 2.4 판정 조립과 JSON 모양

`assemble(...)`(2.7절)이 규칙 결과를 `RiskVerdict`로 만든다.

1. `rules`는 `rule_id`의 **표 순서**(B00 → B60, S01 → S10, P1 → P9)로 정렬한다. 계산 순서는 다를 수 있다(6.3절). 표의 모든 규칙이 정확히 한 줄씩 있다(단락 없음).
2. `decision`: `REJECT`인 줄이 하나라도 있으면 `REJECT`, 없고 `REDUCE`가 있으면 `APPROVE_REDUCED`, 아니면 `APPROVE`. `CLAMP`·`SKIP`은 판정을 바꾸지 않는다.
3. `reason_code`: `REJECT`면 표 순서상 첫 `REJECT`의 `rule_id`, `APPROVE_REDUCED`면 첫 `REDUCE`의 `rule_id`, `APPROVE`면 `None`.
4. `REJECT`면 `qty = 0`, `price_policy = None`, `size_binding = None`, `requires_approval = False`. 그 밖에는 `qty ≥ 1`과 `price_policy`가 반드시 있다(단계 `PRESUBMIT`도 같다).
5. `stop_loss_pct`·`take_profit_pct`·`cost_pct`·`est_cost_krw`는 진입의 `GATE`에서만 채운다(거절이어도 계산된 값은 남긴다). 청산과 `PRESUBMIT`에서는 `None`이다. `est_cost_krw = notional + 매수 수수료 추정`(3.1절 `buy_cost_krw`).
6. `halt_reason`: B05~B07(과 P9의 손실 한도)이 `REJECT`일 때만. 여럿이면 `DRAWDOWN` > `DAILY_LOSS` > `CONSECUTIVE_LOSSES` 순으로 하나.
7. `evaluated_at = view.as_of`, `stage`와 `intent_id`는 호출자가 준 것.
8. **규칙 안의 예외**: 규칙 함수가 예외를 내면 그 줄은 `RuleResult(rule_id, REJECT, note_ko="rule_error: <예외 클래스 이름>")`이고 다른 규칙은 계속 평가한다(`run_rule` 래퍼). `evaluate`·`presubmit`은 예외를 내지 않는다(`RiskPort` 계약).
9. **건너뜀**: 앞 규칙의 산출물이 없어 계산할 수 없는 규칙은 `SKIP`(원인 `no_input`)이다. 그 판정에는 이미 `REJECT`가 있다.

저장 모양은 `RiskVerdict.model_dump(mode="json")` 그대로다(`risk_verdicts`의 `rules_json` = `rules` 배열, `price_policy_json` = `price_policy` 객체; `storage.md`). 예(진입, 통과):

```json
{"intent_id": "int:…", "stage": "GATE", "decision": "APPROVE", "reason_code": null,
 "rules": [{"rule_id": "B00", "outcome": "PASS", "observed": null, "limit": null, "note_ko": null},
           {"rule_id": "B14", "outcome": "PASS", "observed": "13.9179bps, 1틱", "limit": "30.0000bps, 3틱", "note_ko": null},
           {"rule_id": "B30", "outcome": "PASS", "observed": "104주 (7,498,400원)", "limit": "weight", "note_ko": null}],
 "qty": 104,
 "price_policy": {"style": "MARKETABLE_LIMIT", "limit_price": 72100, "ttl_s": 20,
                  "reprice_after_s": null, "max_reprices": 0, "final_market": false},
 "size_binding": "weight", "requires_approval": false,
 "stop_loss_pct": "3.0000", "take_profit_pct": "6.5000", "cost_pct": "1.1392",
 "est_cost_krw": 7524645, "halt_reason": null, "evaluated_at": "2026-12-23T01:00:08Z"}
```

(예는 줄을 줄였다. 실제 `rules`에는 B00~B60 28줄이 모두 있다.)

### 2.5 호가 단위 어댑터 (`risk/pricing.py`)

```python
class TickFns(NamedTuple):
    floor: Callable[[int | Decimal], int]   # 값 이하의 가장 가까운 호가(가격대 경계를 넘어가면 그 가격대의 단위)
    ceil: Callable[[int | Decimal], int]    # 값 이상의 가장 가까운 호가
    size: Callable[[int], int]              # 그 가격의 호가 단위

def tick_fns(market: Market, instrument_class: InstrumentClass) -> TickFns: ...
def tick_fns_of(instrument: Instrument | None) -> TickFns: ...
```

- `tick_fns`는 `risk` 패키지에서 `market.ticks`를 import하는 **유일한 곳**이다. 가정 A-MD-1의 `tick_size`·`round_to_tick`을 감싼다(이름이 다르면 이 함수만 고친다).
- `tick_fns_of(None)`은 `tick_fns(Market.KOSPI, InstrumentClass.STOCK)`이다. 주식 호가표의 단위는 모든 가격대에서 ETF·ETN 단위의 배수이므로, 종목 정보가 없을 때 주식 표로 맞춘 가격은 어느 종목군에서도 유효한 호가다(청산이 종목 정보 부재로 막히지 않게 하는 선택이다. 진입은 B10이 거절한다).
- 경계 예(주식): `ceil(49_990) = 50_000`, `floor(50_040) = 50_000`, `ceil(199_901) = 200_000`.

### 2.6 기준 호가 `Touch` (`risk/pricing.py`)

가격 규칙(B40, S10, P5·P6)은 호가를 직접 읽지 않고 `touch()`가 고른 한 쌍을 쓴다.

```python
class Touch(NamedTuple):
    bid: int; ask: int
    age_s: float        # 고른 원천의 나이
    synthetic: bool     # True면 호가가 아니라 현재가로 만든 쌍(bid == ask == quote.price)
    stale: bool         # True면 max_age_s를 넘긴 값(가장 최근에 아는 값)

def touch(quote: Quote | None, book: BookTop | None, now: datetime, max_age_s: float) -> Touch | None: ...
```

위에서부터 처음 맞는 줄:

| 조건 | 결과 |
|---|---|
| `book`이 있고 `bid1 > 0`, `ask1 > 0`, `age(book) ≤ max_age_s` | `Touch(book.bid1, book.ask1, age(book), False, False)` |
| `quote`가 있고 `age(quote) ≤ max_age_s` | `Touch(quote.price, quote.price, age(quote), True, False)` |
| 유효한 `book`과 `quote`가 둘 다 있다(낡았다) | 더 새로운 쪽(나이가 같으면 `book`)으로 위와 같이 만들되 `stale=True` |
| 둘 중 하나만 있다(낡았다) | 그것으로 `stale=True` |
| 둘 다 없다 | `None` |

`ensure_quote`의 REST 갱신은 현재가만 새로 만들므로(호가는 낡은 채) 둘째 줄이 "REST 1회 뒤의 값"이다.

### 2.7 규칙 공용 기반 (`risk/rules_sell.py`가 소유한다)

부록 A의 파일 목록을 늘리지 않으려고 규칙 공용 이름을 `rules_sell.py`에 둔다. `presubmit.py`(같은 패키지)와 `rules_buy.py`(W3-06)가 여기서 import한다. import 방향은 `pricing` ← `sizing` ← `rules_sell` ← `presubmit`, `rules_buy` → 넷 모두(순환 없음).

```python
@dataclass(frozen=True, slots=True)
class Ctx:
    view: RiskView
    sv: SymbolView
    s: TraderSettings
    now: datetime
    ticks: TickFns            # tick_fns_of(sv.instrument)
    margin: timedelta         # m

def make_ctx(view: RiskView, symbol: str, s: TraderSettings) -> Ctx: ...

def ok(rule_id: str, *, observed: str | None = None, limit: str | None = None, cause: str | None = None) -> RuleResult: ...
def skip(rule_id: str, cause: str = "no_input") -> RuleResult: ...
def clamp(rule_id: str, cause: str, *, observed: str | None = None, limit: str | None = None) -> RuleResult: ...
def reduce(rule_id: str, cause: str, *, observed: str | None = None, limit: str | None = None) -> RuleResult: ...
def reject(rule_id: str, cause: str, *, observed: str | None = None, limit: str | None = None) -> RuleResult: ...
def cause_of(result: RuleResult) -> str | None: ...      # note_ko의 ':' 앞(없으면 None)
def run_rule(rule_id: str, fn: Callable[[], RuleResult]) -> RuleResult: ...   # 2.4절 8번

def fmt_krw(n: int) -> str: ...
def fmt_qty(n: int) -> str: ...
def fmt_pct(x: Decimal) -> str: ...
def fmt_bps(x: Decimal) -> str: ...
def fmt_n(n: int | float, unit: str) -> str: ...

def assemble(*, intent_id: str, stage: RiskStage, rules: Sequence[RuleResult], order: Sequence[str],
             evaluated_at: datetime, qty: int = 0, price_policy: PricePolicy | None = None,
             size_binding: SizeConstraint | None = None, requires_approval: bool = False,
             stop_loss_pct: Decimal | None = None, take_profit_pct: Decimal | None = None,
             cost_pct: Decimal | None = None, est_cost_krw: int | None = None,
             halt_reasons: Collection[StateReason] = ()) -> RiskVerdict: ...   # 2.4절. order에 없는 rule_id·빠진 rule_id는 ContractError

# 여러 규칙이 같이 쓰는 술어(순수)
def trading_permits(view: RiskView, purpose: IntentPurpose) -> bool: ...
    # transitions.permits(view.trading.state, frozenset(view.trading.reasons), purpose)
def order_window_cause(ctx: Ctx) -> str | None: ...
    # None이면 주문 창 안. 순서: session is None → "calendar_missing"; phase is not CONTINUOUS → "not_continuous";
    # now < session.open + m → "before_open"; now ≥ session.last_order_at − m → "after_last_order"
def system_health(ctx: Ctx) -> tuple[str, str, str] | None: ...
    # 진입에만 쓰는 시스템 건강. B04와 P1이 같이 쓴다. None이면 통과, 아니면 (원인 코드, observed, limit). 위에서부터 처음 맞는 것:
    #   view.account_age_s is None 또는 > s.risk_max_account_age_s → "account_stale"
    #   view.unknown_orders > 0 → "unknown_orders"            view.blocking_diffs > 0 → "blocking_diffs"
    #   not view.stream_live → "stream_not_live"              not view.system_ok → "system_not_ok"
    #   view.unsettled_debt_krw > 0 → "unsettled_debt"
def vi_holding(ctx: Ctx) -> bool: ...        # sv.status가 있고 vi_hold_until이 있고 now < vi_hold_until
def blocking(ctx: Ctx, purpose: IntentPurpose) -> tuple[SymbolBlock, ...]: ...
    # sv.blocks 중 b.active(now)이고 (scope is ALL 또는 (scope is ENTRY 그리고 purpose is ENTRY))
```

`assemble`이 내는 `ContractError`는 규칙 목록을 잘못 짠 **프로그램 오류**다(테스트가 잡는다). `evaluate_*`가 표의 순서대로 `run_rule`을 부르므로 실행 중에는 일어나지 않는다.

## 3. 수량과 가격 (W2-18: `risk/sizing.py`, `risk/pricing.py`)

두 모듈은 순수 함수뿐이다. 예외: 인자가 계약을 어기면(진입 스타일을 `exit_limit`에 주는 등) `ValueError`(프로그램 오류). 규칙 함수는 `run_rule` 안에서 부르므로 그 예외는 해당 규칙의 `REJECT(rule_error)`가 된다.

### 3.1 `risk/sizing.py` 공개면

```python
BUCKET_FACTOR: Final[Mapping[SizeBucket, Decimal]]   # QUARTER 0.25, HALF 0.5, FULL 1.0
BINDING_ORDER: Final[tuple[SizeConstraint, ...]]     # CANARY, REQUESTED, RISK, WEIGHT, EXPOSURE, CASH, LIQUIDITY, TURNOVER, ORDER
CANARY_QTY: Final = 1

@dataclass(frozen=True, slots=True)
class SizingInput:
    entry_ref: int                 # B40이 정한 지정가
    stop_loss_pct: Decimal         # B20이 조인 값
    cost_pct: Decimal              # sv.cost.round_trip_pct
    bucket: SizeBucket
    equity_krw: int
    exposure_krw: int
    reserved_cash_krw: int
    available_cash_krw: int
    buy_fee_rate: Decimal
    adv20_krw: int | None
    turnover_today_krw: int
    held_value_krw: int = 0        # 추가 매수일 때 그 종목의 현재 평가액(qty × entry_ref). 새 진입은 0
    requested_qty: int | None = None
    canary: bool = False

@dataclass(frozen=True, slots=True)
class Sizing:
    qty: int                                              # ≥ 0
    binding: SizeConstraint
    candidates: tuple[tuple[SizeConstraint, int], ...]    # BINDING_ORDER 순서, 계산한 후보만

def size_entry(inp: SizingInput, s: TraderSettings) -> Sizing: ...
def buy_cost_krw(price: int, qty: int, fee_rate: Decimal) -> int: ...
    # price × qty + money.charge_krw(price × qty, fee_rate, rounding=Rounding.CEIL)
def fit_cash(available_krw: int, price: int, fee_rate: Decimal) -> int: ...
    # buy_cost_krw(price, q, fee_rate) ≤ available_krw인 가장 큰 q(≥ 0)
def exit_qty(requested_qty: int | None, sellable_qty: int) -> tuple[int, SizeConstraint]: ...
    # want = requested_qty if requested_qty is not None else sellable_qty; qty = min(want, sellable_qty)
    # binding = REQUESTED if (requested_qty is not None and qty == requested_qty) else SELLABLE
```

### 3.2 수량 알고리즘 (`size_entry`)

아키텍처 10.3절의 식 그대로이고, 여기서는 가장자리를 정한다. `E = inp.equity_krw`, `P = inp.entry_ref`.

1. `loss_per_share = Decimal(P) × (stop_loss_pct + cost_pct) / 100`.
2. 후보(모두 `floor`, 음수는 0, 분모가 0 이하면 0):

| 제약 | 식 | 계산 조건 |
|---|---|---|
| `CANARY` | `CANARY_QTY` | `inp.canary` |
| `REQUESTED` | `inp.requested_qty` | `None`이 아닐 때(에이전트의 진입 초안은 항상 `None`이다) |
| `RISK` | `E × s.risk_per_trade_pct / 100 / loss_per_share` | 항상 |
| `WEIGHT` | `(E × s.risk_max_position_pct / 100 × BUCKET_FACTOR[bucket] − held_value_krw) / P` | 항상 |
| `EXPOSURE` | `(E × s.risk_max_gross_exposure_pct / 100 − exposure_krw − reserved_cash_krw) / P` | 항상 |
| `CASH` | `available_cash_krw / (P × (1 + buy_fee_rate))` | 항상 |
| `LIQUIDITY` | `adv20_krw × s.risk_max_adv_participation_pct / 100 / P` | 항상(`adv20_krw is None`이면 0) |
| `TURNOVER` | `(E × s.risk_max_daily_turnover_pct / 100 − turnover_today_krw) / P` | 항상 |
| `ORDER` | `s.effective_max_order_krw / P` | 항상(설정이 없으면 절대 한도) |

3. `qty = min(후보)`. `binding`은 최솟값을 가진 후보 가운데 `BINDING_ORDER`에서 가장 앞선 것(동률 규칙).
4. `fit_cash`: `q = floor(available / (price × (1 + fee_rate)))`에서 시작해 `buy_cost_krw > available`인 동안 1씩 줄인다(올림 때문에 많아야 한두 번). `price ≤ 0` 또는 `available ≤ 0`이면 0.

"모델이 말한 수량은 쓰지 않는다"(아키텍처 10.3절)는 `agent.md`가 진입 초안에 `requested_qty=None`을 넣는 것으로 지켜진다. `REQUESTED` 후보는 줄이는 방향으로만 작용한다.

### 3.3 `risk/pricing.py` 공개면 (2.5·2.6절의 것 외)

```python
def limits_of(instrument: Instrument | None, trade_date: date) -> tuple[int | None, int | None]: ...
    # (lower_limit, upper_limit). instrument가 없거나 instrument.as_of != trade_date면 (None, None) — 어제의 제한폭을 쓰지 않는다
def entry_limit(style: PriceStyle, t: Touch, ticks: TickFns, s: TraderSettings, *, upper_limit: int | None) -> int: ...
def exit_limit(style: PriceStyle, t: Touch, ticks: TickFns, s: TraderSettings, *, lower_limit: int | None) -> int: ...
def price_policy(style: PriceStyle, limit_price: int, s: TraderSettings) -> PricePolicy: ...
def band_cause(price: int, lower: int | None, upper: int | None, ticks: TickFns) -> str | None: ...
    # None = 통과. 순서: 둘 중 하나라도 None → "limit_unknown"; price < lower 또는 price > upper → "price_out_of_band";
    # ticks.floor(price) != price → "off_tick"
def drift_bps(new: int, base: int) -> Decimal: ...        # quantize_pct((new − base) / base × 10000). base ≤ 0이면 ValueError
def one_tick_bps(bid: int, ticks: TickFns) -> Decimal: ...   # money.spread_bps(bid, bid + ticks.size(bid))
def spread_ticks(bid: int, ask: int, ticks: TickFns) -> int: ...   # ceil((ask − bid) / ticks.size(bid)). 가격대 경계에서는 크게 잡힌다(보수적)
```

### 3.4 `PriceStyle`별 가격 식

`N`·`B`는 표의 설정, `bid`·`ask`는 `Touch`의 값, 중간값은 `Decimal`.

| 스타일 | 지정가 | 설정(기본값) |
|---|---|---|
| `MARKETABLE_LIMIT` | `min(floor_tick(ask + N × tick_size(ask)), floor_tick(ask × (1 + B / 10000)), upper_limit)` | `N = exec_entry_marketable_ticks`(2), `B = exec_entry_marketable_max_bps`(30) |
| `PASSIVE_LIMIT` | `min(floor_tick(bid), upper_limit)` | — |
| `EXIT_NORMAL` | `max(ceil_tick(bid − N × tick_size(bid)), lower_limit, tick_size(1))` | `N = exec_exit_normal_ticks_through`(3) |
| `EXIT_URGENT` | 위와 같고 `N`만 다르다 | `N = exec_exit_urgent_ticks_through`(5) |

- `upper_limit`·`lower_limit`이 `None`이면 그 항을 뺀다(진입은 B40·P6이 `limit_unknown`으로 거절하고, 청산은 그대로 진행한다).
- `ask`가 호가이므로 `floor_tick(ask × (1 + B / 10000)) ≥ ask`다. 즉 상한가에 묶이지 않는 한 `MARKETABLE_LIMIT ≥ ask`다.
- 청산 식은 아키텍처의 꼴(`ceil_tick(bid1 − N틱)`)을 글자 그대로 쓴다: `N`틱은 **`bid`의 가격대 단위로** 센다. 경계를 걸치면 한 틱씩 내려가는 것보다 조금 더 깊다(예: `bid = 50_100`, `N = 3` → `49_800`). 더 깊은 쪽이 체결에 유리하므로 허용한다.
- `synthetic` 쌍(`bid == ask == 현재가`)에도 같은 식을 쓴다.

### 3.5 `PricePolicy` 채움 (`price_policy`)

| 스타일 | `ttl_s` | `reprice_after_s` | `max_reprices` | `final_market` |
|---|---|---|---|---|
| `MARKETABLE_LIMIT` | `exec_entry_marketable_ttl_s`(20) | `None` | 0 | `False` |
| `PASSIVE_LIMIT` | `exec_entry_passive_ttl_s`(120) | `None` | 0 | `False` |
| `EXIT_NORMAL` | `max(exec_exit_reprice_after_s, exec_reprice_min_interval_s)`(5) | `exec_exit_reprice_after_s`(5) | `exec_exit_max_reprices`(2) | `False` |
| `EXIT_URGENT` | `max(exec_exit_urgent_reprice_after_s, exec_reprice_min_interval_s)`(5) | `exec_exit_urgent_reprice_after_s`(5) | `exec_exit_max_reprices`(2) | `exec_exit_final_market`(`True`) |

청산의 `ttl_s`는 사슬 **마지막 단계**의 수명이다(`execution.md` 4.5절 `deadline_of`). 시장가 전환을 실제로 할지(접속매매·VI 아님)는 실행이 정한다. `exec_exit_max_reprices = 0`이면 `reprice_after_s`는 그대로 두되 `final_market`이 참일 때만 뜻이 있다(`PricePolicy` 검증은 `max_reprices > 0`일 때만 `reprice_after_s`를 요구한다).

### 3.6 골든 값 (테스트가 그대로 쓴다)

G1 — 주식, 모의 요율(매수 0.0035, 매도 0.0035, 세금 0.0020), 호가 71,800 / 71,900, 슬리피지 5bps, 상한가 93,400:

| 항목 | 값 |
|---|---|
| `spread_bps` / `cost_pct` | 13.9179 / 1.1392 |
| `MARKETABLE_LIMIT`(2틱, 30bps) / `PASSIVE_LIMIT` | 72,100 (`min(72,100, 72,100, 93,400)`) / 71,800 |
| `EXIT_NORMAL`(3틱) / `EXIT_URGENT`(5틱) | 71,500 / 71,300 |
| `loss_per_share`(손절 3.0%) | 72,100 × 4.1392 / 100 = 2,984.3632 |
| 후보(`E` 1억, 노출 3천만, 예약 0, 가용 현금 6천만, ADV20 800억, 당일 거래대금 1천만) | `RISK` 167, `WEIGHT` 52 / 104 / 208(quarter / half / full), `EXPOSURE` 693, `CASH` 829, `LIQUIDITY` 5,547, `TURNOVER` 1,248, `ORDER` 693 |
| `half` 결과 | `qty = 104`, `binding = WEIGHT`, 금액 7,498,400, 수수료(올림) 26,245, `est_cost_krw = 7,524,645` |
| 비용 문턱(B22) | 익절 ≥ 2.2784%, 기대 변동 ≥ 3.4176% |
| 이탈(기준 71,900, `drift_bps`) | 72,200 → +41.7246(통과), 72,300 → +55.6328(거절), 71,200 → −97.3574(통과), 71,100 → −111.2656(거절) |

G2 — 경계: `ask = 49,950` → 50,000; `ask = 9,990` → 10,010; `ask = 1,200,000` → 1,202,000(2틱이 묶는다. bps 상한은 1,203,000).
G3 — ETF(수수료 0.35% × 2, 세금 0), 호가 35,120 / 35,125: `spread_bps = 1.4236`, `cost_pct = 0.8142`, `MARKETABLE_LIMIT = 35,135`, `EXIT_NORMAL = 35,105`.
G4 — 한 틱 스프레드 `one_tick_bps`(주식): 2,000 → 24.9688, 19,990 → 5.0013, 300 → 33.2779. 400원 이상에서는 25bps 이하이고, 그 아래에서도 B14는 한 틱 스프레드를 bps 한도로 거절하지 않는다.

## 4. 청산 규칙 S01~S10 (W2-18: `risk/rules_sell.py`)

```python
SELL_RULE_ORDER: Final = ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10")
MUST_GO: Final = frozenset({IntentPurpose.EXIT_PROTECTIVE, IntentPurpose.EXIT_EOD, IntentPurpose.EXIT_MANUAL})
MUST_GO_ID_PREFIXES: Final = ("int:stop:", "int:eod:", "int:man:")   # core/ids.py의 stop·eod·manual·flatten 의도 id

def exit_running(sv: SymbolView, except_id: str) -> bool: ...
    # 반드시 나가야 하는 청산이 이미 열려 있는가: sv.open_intent_ids 가운데 except_id가 아니면서 위의 앞부분으로 시작하는 것이 있다
    # (view에는 열린 의도의 id만 있고 목적이 없다. id의 식은 core/ids.py가 정한다)
def evaluate_exit(draft: IntentDraft, view: RiskView, s: TraderSettings) -> RiskVerdict: ...   # stage=GATE
```

`draft.purpose is ENTRY`면 `ValueError`(`RiskManager.evaluate`가 갈라 부르므로 일어나지 않는다). 표의 줄은 위에서부터 처음 맞는 것이 그 규칙의 결과다. "보류"(아키텍처 S02·S05)는 판정으로는 `REJECT`이고, 다시 시도하는 것은 호출자다(보호 청산은 10.5절의 사전 조건으로 애초에 제안하지 않고, 재량 청산은 다음 사이클이 다시 판단한다).

| # | 조건 → 결과(`cause`) | `observed` / `limit` |
|---|---|---|
| S01 `trading_state` | `not trading_permits(view, purpose)` → `REJECT(trading_not_permitted)` | 상태와 사유 / — |
| S02 `session` | `order_window_cause(ctx)`가 있으면 → `REJECT(<그 값>)` | `phase` / 주문 창 |
| S03 `position` | `sv.position is None` 또는 `qty == 0` → `REJECT(no_position)` · `draft.position_id`가 있고 `sv.position.position_id`와 다르면 → `REJECT(position_mismatch)` | 포지션 id / 초안의 id |
| S04 `sellable` | S03이 거절이면 `SKIP` · `sv.sellable_qty == 0` → `REJECT(nothing_sellable)` · `(qty, binding) = exit_qty(draft.requested_qty, sv.sellable_qty)`; `qty < want`이면 `REDUCE(sellable_reduced)` · 아니면 `PASS` | 원하는 수량 / 매도 가능 수량 |
| S05 `symbol_status` | `sv.status is None` → `PASS(status_unknown)` · `halted` → `REJECT(halted)` · `vi_holding(ctx)`이고 `s.exec_vi_exit_policy is DEFER` → `REJECT(vi_hold_defer)` · `vi_holding`이고 `LIMIT` → `PASS(vi_hold_limit)` | `vi_hold_until` / — |
| S06 `live_order` | **`EXIT_DISCRETIONARY`면**: `sv.live_order`가 있다 → `REJECT(live_order_exists)` · `sv.open_intent_ids`에 `draft.intent_id` 아닌 것이 있다 → `REJECT(open_intent_exists)` · 아니면 `PASS`. **`MUST_GO`면**: `sv.live_order`가 있고 그 `purpose`도 `MUST_GO`다 → `REJECT(live_order_exists)` · `EXIT_MANUAL`이고 `exit_running(sv, draft.intent_id)` → `REJECT(open_intent_exists)` · 그 밖의 살아 있는 주문이 있거나, `EXIT_MANUAL`이고 `draft.intent_id` 아닌 열린 의도가 있다 → `PASS(preempt_expected)` · 아니면 `PASS` | 주문 id·목적·상태 / — |
| S07 `min_hold` | `purpose is not EXIT_DISCRETIONARY` → `SKIP(not_applicable)` · `opened_at is None` → `PASS(opened_at_unknown)` · `floor(seconds_between(opened_at, now) / 60) < s.risk_min_hold_min_for_agent_exit` → `REJECT(min_hold)` | 보유 분 / 최소 분(15) |
| S08 `symbol_block` | `blocking(ctx, purpose)`가 비어 있지 않다(청산은 범위 `ALL`만) → `REJECT(symbol_blocked)` | 차단 사유들 / — |
| S09 `quote_freshness` | `t = touch(sv.quote, sv.book, now, s.risk_max_quote_age_sell_s)` · `None` → `REJECT(no_price)` · `t.stale` → `PASS(stale_quote_recheck)` · 아니면 `PASS` | 나이(초) / 한도(10) |
| S10 `pricing` | `t is None` → `SKIP` · `limit = exit_limit(draft.price_style, t, ticks, s, lower_limit=limits_of(sv.instrument, d)[0])` → `PASS`(제한폭을 모르면 `cause = limit_unknown`) | 지정가 / `bid` |

- S09는 게이트에서 **나이만으로 거절하지 않는다**. `build_view`는 브로커를 부르지 않으므로(REST 1회는 제출 경로의 `ensure_quote`다 — `execution.md` 4.3절 5단계) 낡은 값의 최종 처리는 P5가 한다. 값이 아예 없을 때만 거절한다(보호 청산은 그때 REST로 값을 구해 다시 낸다 — 10.4절의 가격 구하기).
- 판정: 거절이 없으면 `qty`·`size_binding`은 S04의 것, `price_policy = price_policy(draft.price_style, limit, s)`, `requires_approval = False`.
- **S06이 막는 것과 막지 않는 것**(아키텍처 7.5절 3단계): 보호·마감·수동 청산은 그 종목의 진입·재량 주문과 의도 때문에 거절되지 않는다. 비키게 하는 것은 그 청산을 **시작한 쪽**이다(보호·마감은 10.5절, 수동은 `ops.md` 7.2절의 A). 그래도 남아 있으면 실행의 사전 확인(`live_order_exists` → `BLOCKED`)과 P8이 막는다. 거절은 같은 급의 청산이 이미 나가는 중일 때뿐이다. 보호·마감 청산이 자기 밖의 열린 의도를 보지 않는 것은, 살아 있는 주문과 열린 보호·마감 의도를 10.5절의 2번이 목적까지 보고 먼저 가르기 때문이다. 아직 주문이 없는 수동 의도와 겹쳐도 두 번 팔리지 않는다: 종목당 살아 있는 주문은 하나이고, 늦은 쪽은 실행의 사전 확인이나 P7·P8에서 막힌다.
- `REDUCE_HALF`의 절반 계산은 `agent.md`가 `requested_qty`로 넣는다. 리스크는 "요청 수량과 매도 가능 수량 중 작은 쪽"만 안다.

## 5. 전송 직전 재검사 P1~P9 (W2-18: `risk/presubmit.py`)

```python
PRESUBMIT_RULE_ORDER: Final = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9")

def presubmit(intent: OrderIntent, view: RiskView, s: TraderSettings) -> RiskVerdict: ...   # stage=PRESUBMIT
```

호출 맥락(`execution.md` 4.3절 5단계, 4.5절 `continue_chain` 5번): 실행이 값을 확보하고(진입이면 계좌를 `ensure_fresh`로 먼저, 이어서 시세를 `ensure_quote`로, 매수면 호가를 `ensure_book`으로) view를 새로 만든 뒤 부른다. 확보에 실패해도 여기로 온다 — 낡은 계좌와 시세로 낼지 말지는 P1과 P5가 정한다. 첫 주문에서는 `intent.state is APPROVED`, 재호가 사슬의 후속 단계에서는 `SUBMITTING`이다. 실행의 사전 확인(`_gate`)이 거래 상태(P1의 앞 줄)·P3·P4·P8과 같은 조건을 먼저 보고 `BLOCKED`로 돌려보내므로, 이 줄들이 `REJECT`를 내는 것은 그 사이에 상태가 바뀐 경합뿐이다. **시스템 건강은 `_gate`가 보지 않는다**: 진입은 게이트에서 전송까지 최대 140초(`approval_ttl_s` + `approval_submit_grace_s`)가 걸리고, 그 사이에 생긴 `UNKNOWN` 주문(다른 종목의 것도)·차단성 차이·스트림 단절·시계나 디스크의 차단은 P1의 둘째 줄이 잡는다. 재검사의 거절은 **종결**이다(첫 주문: 의도 `RISK_REJECTED`, 후속 단계: 사슬 종료). 진입은 다음 사이클이 다시 판단한다.

`purpose = intent.purpose`, `entry = purpose is ENTRY`, `ap = intent.price_policy`(승인된 정책).

| # | 조건 → 결과(`cause`) |
|---|---|
| P1 거래 상태 | `not trading_permits(view, purpose)` → `REJECT(trading_not_permitted)` · `entry`이고 `system_health(ctx)`(2.7절)가 있다 → `REJECT(<그 원인>)`(B04와 같은 조건, 같은 코드. 청산에는 보지 않는다) |
| P2 의도 수명 | `state is SUBMITTING` → `SKIP(chain_step)`(후속 단계는 `valid_until`을 다시 보지 않는다. `valid_until`은 첫 주문을 낼 수 있는 시한이다) · `state is not APPROVED` → `REJECT(intent_not_open)` · `now ≥ intent.valid_until` → `REJECT(valid_until_passed)` |
| P3 단계·시각 | `order_window_cause(ctx)`가 있으면 → `REJECT(<그 값>)` · `entry`이고 `now ≥ session.entry_cutoff − m` → `REJECT(after_entry_cutoff)` |
| P4 종목 상태 | `status.halted` → `REJECT(halted)` · `vi_holding`: `entry` → `REJECT(vi_hold)`, 청산이고 `DEFER` → `REJECT(vi_hold_defer)`, 청산이고 `LIMIT` → `PASS(vi_hold_limit)` · `blocking(ctx, purpose)` → `REJECT(symbol_blocked)` · `entry`만: `sv.status is None` → `REJECT(status_unknown)`, `sv.plan`이 `EXITING` → `REJECT(protective_exit_active)`, `symbol in c.stopped_out_today` → `REJECT(stopped_out_today)` |
| P5 시세 신선도 | `t = touch(sv.quote, sv.book, now, max_age)`, `max_age = s.risk_max_quote_age_buy_s`(진입, 5) 또는 `s.risk_max_quote_age_sell_s`(청산, 10) · `None` → `REJECT(no_price)` · `t.stale`: `purpose`가 `ENTRY`·`EXIT_DISCRETIONARY` → `REJECT(quote_stale)`, `MUST_GO` → `PASS(stale_quote_used)` |
| P6 가격 | `ap is None` → `REJECT(no_policy)` · `t is None` → `SKIP` · `new = entry_limit(…)` 또는 `exit_limit(…)`(`ap.style`, 3.4절) · `entry`: `band_cause(new, *limits_of(sv.instrument, d), ticks)`가 있으면 `REJECT(<그 값>)`; `x = drift_bps(new, ap.limit_price)`; `x > s.risk_max_entry_drift_bps` → `REJECT(drift_up)`; `x < −s.risk_max_entry_drop_bps` → `REJECT(drift_down)` · 청산: 이탈로 거절하지 않는다(`observed`에만 적는다) |
| P7 자금·수량 | 매수: `sv.cost is None` → `REJECT(cost_schedule_missing)`; `avail = max(0, view.cash_headroom_krw + intent.reserved_cash_krw)`(아래 "P7의 현금"); `buy_cost_krw(new, intent.qty, fee) ≤ avail` → `PASS`; 아니면 `q = fit_cash(avail, new, fee)`, `q ≥ 1`이고 (`view.canary_active` 또는 `q × new ≥ s.risk_min_order_krw`) → `REDUCE(cash_reduced)`, 그 밖 → `REJECT(insufficient_cash)` · 매도: 포지션 없음 → `REJECT(no_position)`; `q = min(intent.qty, sv.sellable_qty)`; `q == 0` → `REJECT(nothing_sellable)`; `q < intent.qty` → `REDUCE(sellable_reduced)` |
| P8 살아 있는 주문 | `sv.live_order is not None` → `REJECT(live_order_exists)` |
| P9 절대 한도 | 청산 → `SKIP(not_applicable)` · 아래 표의 첫 위반 → `REJECT(<cause>)` |

P9(진입만). `q`는 P7의 수량, `n = q × new`, `E = view.equity_krw`, `H(k) = Decimal(HARD_LIMITS[k])`:

| 순서 | 위반 조건 | `cause` |
|---|---|---|
| 1 | `n > s.effective_max_order_krw` | `max_order_krw` |
| 2 | `E ≤ 0` | `equity_unknown` |
| 3 | `보유 수량 × new + n > krw_from_pct(E, H("RISK_MAX_POSITION_PCT"))` | `hard_position_pct` |
| 4 | `view.exposure_krw + n > krw_from_pct(E, H("RISK_MAX_GROSS_EXPOSURE_PCT"))` | `hard_gross_exposure_pct` |
| 5 | `view.open_positions + (0 if 보유 중 else 1) > H("RISK_MAX_POSITIONS")` | `hard_positions` |
| 6 | `c.entries_today > H("RISK_MAX_ENTRIES_PER_DAY")`(이 의도는 이미 세어져 있다) | `hard_entries_per_day` |
| 7 | `intent.stop_loss_pct`가 있고 `n × stop_loss_pct / 100 > krw_from_pct(E, H("RISK_PER_TRADE_PCT"))` | `hard_per_trade_pct` |
| 8 | `c.day_start_equity_krw`가 있고 `−c.day_pnl_krw ≥ krw_from_pct(c.day_start_equity_krw, H("RISK_DAILY_LOSS_LIMIT_PCT"))` | `hard_daily_loss`(+ `halt_reason = DAILY_LOSS`) |

**P7의 현금**: `view.available_cash_krw`를 쓰지 않는다. 0에서 자른 값이라 모자란 크기를 잃고, 거기에 자기 예약을 더하면 언제나 `avail ≥ 자기 예약`이 되어 현금이 사라져도 통과한다. 부호가 있는 `cash_headroom_krw`(모든 예약과 완충분을 뺀 값)에 자기 예약만 되돌려 더한다. 예(테스트가 그대로 쓴다):

| 상황 | `cash_headroom_krw` | `avail` | 결과 |
|---|---|---|---|
| 완충 50만, 이 의도의 예약 750만. 승인을 기다리는 동안 주문 가능 금액이 1,000만 → 500만 | −3,000,000 | 4,500,000 | `REDUCE(cash_reduced)`: 450만 안의 수량 |
| 완충 10만, 의도 A·B의 예약이 490만씩, 주문 가능 금액 500만. A의 재검사 | −4,900,000 | 0 | `REJECT(insufficient_cash)` |
| 위에서 A의 예약이 풀린 뒤 B의 재검사 | 0 | 4,900,000 | `PASS` |

**전송 직전 이탈 식**(P6): `drift_bps(new, ap.limit_price) = (new − 승인된 지정가) / 승인된 지정가 × 10000`. 진입만 거절하고, 문턱은 B19와 같은 두 설정이다(위로 50bps, 아래로 100bps). 승인 대기로 시간이 흐른 매수가 달아난 가격을 쫓지 않게 하고, 급락 중인 종목을 받지 않게 한다. 청산은 가격이 어디로 갔든 새 지정가로 나간다.

판정: 거절이 없으면 `qty = q`(P7. 항상 `1 ≤ q ≤ intent.qty`), `price_policy = ap.model_copy(update={"limit_price": new})`(스타일과 수명은 승인된 그대로), `size_binding`은 P7이 줄였으면 `CASH`·`SELLABLE`, 아니면 `None`, `requires_approval = False`.

## 6. 진입 규칙 B00~B60 (W3-06: `risk/rules_buy.py`)

### 6.1 공개면

```python
BUY_RULE_ORDER: Final = ("B00", "B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B09", "B10", "B11",
                         "B12", "B13", "B14", "B15", "B16", "B17", "B18", "B19", "B20", "B21", "B22", "B23",
                         "B30", "B40", "B50", "B60")                    # 28줄
CANARY_MAX_POSITIONS: Final = 1
CANARY_MAX_ENTRY_ORDERS: Final = 4
ENTRY_BLOCKING_FLAGS: Final = frozenset({InstrumentFlag.ADMINISTRATIVE, InstrumentFlag.INVESTMENT_WARNING,
    InstrumentFlag.INVESTMENT_RISK, InstrumentFlag.OVERHEATED, InstrumentFlag.TRADING_HALT, InstrumentFlag.LIQUIDATION,
    InstrumentFlag.UNFAITHFUL_DISCLOSURE, InstrumentFlag.NEW_LISTING, InstrumentFlag.OTHER})
    # 통과시키는 표시: INVESTMENT_CAUTION(원인 caution_flag를 남긴다), CREDIT_RESTRICTED, PREFERRED, SPAC
CONVICTION_RANK: Final = {Conviction.LOW: 0, Conviction.MEDIUM: 1, Conviction.HIGH: 2}

def canary_active(s: TraderSettings, record: JsonPlain) -> bool: ...       # 6.4절
def evaluate_entry(draft: IntentDraft, view: RiskView, s: TraderSettings) -> RiskVerdict: ...   # stage=GATE
```

### 6.2 규칙 표

순서·이름·기본값은 아키텍처 10.1절이다. 여기서는 조건의 정확한 식, 원인 코드, 값이 없을 때의 처리를 정한다. 한 규칙 안의 줄은 위에서부터 처음 맞는 것이 결과다. `canary = view.canary_active`, `q`는 호가(`sv.quote`), `b`는 `sv.book`, `inst = sv.instrument`, `(lo, hi) = limits_of(inst, d)`.

| # | 조건 → 결과(`cause`) | `observed` / `limit` |
|---|---|---|
| B00 `canary` | `canary` → `CLAMP(canary_on)` · 아니면 `PASS` | — / `1주, 1개, 4건` |
| B01 `trading_state` | `not trading_permits(view, ENTRY)` → `REJECT(trading_not_permitted)` | 상태와 사유 |
| B02 `entries_allowed` | `view.run_entries_allowed is False` → `REJECT(run_entries_blocked)` · `None`·`True` → `PASS` | — |
| B03 `session_window` | `view.session is None` → `REJECT(calendar_missing)` · `view.phase is not CONTINUOUS` → `REJECT(not_continuous)` · `not view.open_confirmed` → `REJECT(open_not_confirmed)` · `now < session.entry_window_start` → `REJECT(before_entry_window)`(여유 `m`을 두지 않는다 — 2.1절) · `now ≥ session.entry_cutoff − m` → `REJECT(after_entry_cutoff)` | `now`(KST 시:분:초) / 창 |
| B04 `system_health` | `system_health(ctx)`(2.7절)의 원인이 있다 → `REJECT(<그 원인>)`. 순서대로 `account_stale`, `unknown_orders`, `blocking_diffs`, `stream_not_live`, `system_not_ok`, `unsettled_debt` | 그 값 / 한도 |
| B05 `daily_loss` | `c.day_start_equity_krw is None` → `SKIP` · `L = krw_from_pct(c.day_start_equity_krw, s.risk_daily_loss_limit_pct)`; `L > 0`이고 `−c.day_pnl_krw ≥ L` → `REJECT(daily_loss_limit)` + `halt DAILY_LOSS` | 당일 손익 / `−L` |
| B06 `drawdown` | `c.peak_equity_krw`가 없거나 ≤ 0, 또는 `view.equity_krw ≤ 0` → `SKIP` · `pct_of(peak − view.equity_krw, peak) ≥ s.risk_max_drawdown_pct` → `REJECT(drawdown_limit)` + `halt DRAWDOWN` | 낙폭 % / 한도 |
| B07 `consecutive_losses` | `c.consecutive_losses ≥ s.risk_max_consec_losses` → `REJECT(consecutive_losses_limit)` + `halt CONSECUTIVE_LOSSES` | 건수 / 한도 |
| B08 `entry_counts` | `c.entries_today ≥ s.risk_max_entries_per_day` → `REJECT(entries_per_day)` · `view.run_id`가 있고 `c.entries_in_run ≥ s.risk_max_entries_per_cycle` → `REJECT(entries_per_cycle)` · `c.entry_orders_today ≥ (CANARY_MAX_ENTRY_ORDERS if canary else s.risk_max_entry_orders_per_day)` → `REJECT(entry_orders_per_day)` | 세 값 / 세 한도 |
| B09 `regime` | `s.risk_block_entries_in_risk_off`이고 `view.regime is RISK_OFF` → `REJECT(regime_risk_off)` · `view.regime is None` → `PASS(regime_unknown)` | 국면 |
| B10 `instrument` | `inst is None` → `REJECT(instrument_unknown)` · `not sv.in_universe` → `REJECT(not_in_universe)` · `not inst.tradable` → `REJECT(not_tradable)` · `inst.as_of != d` → `REJECT(instrument_outdated)` · `inst.flags`와 `ENTRY_BLOCKING_FLAGS`가 겹침 → `REJECT(flagged)` · `blocking(ctx, ENTRY)` → `REJECT(symbol_blocked)` · `INVESTMENT_CAUTION` → `PASS(caution_flag)` | 표시·차단 사유 |
| B11 `symbol_status` | `sv.status is None` → `REJECT(status_unknown)` · `halted` → `REJECT(halted)` · `vi_holding(ctx)` → `REJECT(vi_hold)` | `vi_hold_until` |
| B12 `quote_freshness` | `q is None` → `REJECT(no_quote)` · `b`가 없거나 `bid1 ≤ 0` 또는 `ask1 ≤ 0` → `REJECT(no_book)` · `age(q) > s.risk_max_quote_age_buy_s` → `REJECT(quote_stale)` · `age(b) > …` → `REJECT(book_stale)` | 두 나이 / 한도(5초) |
| B13 `price_sanity` | `q is None` → `SKIP` · `q.price < s.risk_min_price_krw` → `REJECT(price_below_min)` · `hi is None` → `REJECT(upper_limit_unknown)` · `pct_change(hi, q.price) < s.risk_min_upper_limit_dist_pct` → `REJECT(near_upper_limit)` · `prev = q.prev_close or inst.prev_close`가 없다 → `REJECT(prev_close_unknown)` · `pct_change(q.price, prev) > s.risk_max_chase_pct` → `REJECT(chasing)` | 가격, 상한 거리 %, 등락률 % / 세 한도 |
| B14 `spread` | 호가 없음 → `SKIP` · `ask1 < bid1` → `REJECT(book_crossed)` · `money.spread_bps(bid1, ask1) > max(Decimal(s.risk_max_spread_bps), one_tick_bps(bid1, ticks))` → `REJECT(spread_bps)` · `spread_ticks(bid1, ask1, ticks) > s.risk_max_spread_ticks` → `REJECT(spread_ticks)` | bps, 틱 / 두 한도 |
| B15 `liquidity` | `sv.adv20_krw is None` → `REJECT(adv_unknown)` · `< s.risk_min_adv_krw` → `REJECT(adv_below_min)` | ADV20 / 한도 |
| B16 `positions` | 보유 중(`sv.position.qty > 0`): `canary` 또는 `not s.risk_allow_add` → `REJECT(already_held)`; `sv.plan`이 `EXITING` → `REJECT(protective_exit_active)` · 미보유: `view.open_positions + view.open_entry_intents ≥ (CANARY_MAX_POSITIONS if canary else s.risk_max_positions)` → `REJECT(max_positions)` · `sv.live_order`가 있다 → `REJECT(live_order_exists)` · `sv.open_intent_ids`에 `draft.intent_id` 아닌 것이 있다 → `REJECT(open_intent_exists)` | 보유 + 열린 진입 / 한도 |
| B17 `reentry` | `symbol in c.stopped_out_today` → `REJECT(stopped_out_today)` · `c.roundtrips_today.get(symbol, 0) ≥ s.risk_max_roundtrips_per_symbol_day` → `REJECT(roundtrips_per_day)` · `c.last_exit_at`에 있고 `seconds_between(그 값, now) < s.risk_reentry_cooldown_min × 60` → `REJECT(reentry_cooldown)` | 경과 분 / 대기 분 |
| B18 `conviction` | `draft.conviction is None` → `REJECT(conviction_missing)` · `CONVICTION_RANK[draft.conviction] < CONVICTION_RANK[s.risk_min_conviction]` → `REJECT(conviction_below_min)` | 값 / 최소 |
| B19 `drift` | `draft.ref_price is None` → `REJECT(ref_price_missing)` · 호가 없음 → `SKIP` · `x = drift_bps(ask1, draft.ref_price)`; `x > s.risk_max_entry_drift_bps` → `REJECT(drift_up)`; `x < −s.risk_max_entry_drop_bps` → `REJECT(drift_down)` | `x` / `+50bps, −100bps` |
| B20 `stop_clamp` | `draft.stop_loss_pct is None` → `REJECT(stop_missing)` · `lo_s = max(s.risk_min_stop_pct, s.risk_min_stop_atr_mult × sv.atr_pct)`(`atr_pct`가 없으면 `s.risk_min_stop_pct`), `hi_s = s.risk_max_stop_pct`; `lo_s > hi_s` → `REJECT(stop_range_empty)` · `stop' = quantize_pct(min(max(stop, lo_s), hi_s))`; `stop' != stop` → `CLAMP(stop_clamped)` · 아니면 `PASS` | 원래 값 / `[lo_s, hi_s]` |
| B21 `reward_risk` | B20이 거절 → `SKIP` · `draft.take_profit_pct is None` → `REJECT(tp_missing)` · `take_profit_pct / stop' < s.risk_min_rr` → `REJECT(rr_below_min)` | 비율(소수 2자리) / 한도 |
| B22 `cost_hurdle` | `sv.cost is None` → `REJECT(cost_schedule_missing)` · `take_profit_pct`가 없다 → `SKIP` · `take_profit_pct < s.risk_tp_cost_mult × cost_pct` → `REJECT(tp_below_cost)` · `draft.expected_move_pct is None` → `REJECT(edge_missing)` · `expected_move_pct < s.risk_edge_cost_mult × cost_pct` → `REJECT(edge_below_cost)` | 익절·기대 % / 두 문턱 |
| B23 `hold_days` | `draft.max_hold_days is None` → `PASS`(보호 계획이 `s.risk_max_hold_days`를 쓴다) · `> s.risk_max_hold_days` → `REJECT(hold_days_above_max)` | 일수 / 한도 |
| B30 `sizing` | `draft.size_bucket is None` → `REJECT(bucket_missing)` · `view.equity_krw ≤ 0` → `REJECT(equity_unknown)` · 지정가·`stop'`·`sv.cost` 중 없는 것이 있다 → `SKIP` · `z = size_entry(…)`(3.2절); `z.qty < 1` → `REJECT(qty_zero)` · `not canary`이고 `z.qty × limit < s.risk_min_order_krw` → `REJECT(below_min_order)` · 아니면 `PASS` | `104주 (7,498,400원)` / `z.binding.value` |
| B40 `pricing` | `t = touch(q, b, now, s.risk_max_quote_age_buy_s)`; `t is None` 또는 `t.stale` 또는 `t.synthetic` → `REJECT(no_book)`(게이트의 진입가는 신선한 **실제 호가**로만 정한다) · `limit = entry_limit(draft.price_style, t, ticks, s, upper_limit=hi)`; `band_cause(limit, lo, hi, ticks)`가 있으면 `REJECT(<그 값>)` | 지정가 / `ask1`, 상한가 |
| B50 `cash` | B30이 통과가 아니다 → `SKIP` · `buy_cost_krw(limit, qty, fee) ≤ view.available_cash_krw` → `PASS` · `q2 = fit_cash(view.available_cash_krw, limit, fee)`; `q2 ≥ 1`이고 (`canary` 또는 `q2 × limit ≥ s.risk_min_order_krw`) → `REDUCE(cash_reduced)`(`qty = q2`, `binding = CASH`) · 그 밖 → `REJECT(insufficient_cash)` | 필요 금액 / 가용 현금 |
| B60 `approval` | 수량·가격이 없다 → `SKIP` · `s.approval_mode is MANUAL` → `PASS(approval_required)` · `MANUAL_ABOVE`이고 `qty × limit ≥ s.approval_manual_above_krw` → `PASS(approval_required)` · 그 밖 → `PASS` | 금액 / 문턱 |

- `cost_pct = sv.cost.round_trip_pct`, `fee = sv.cost.buy_fee_rate`. 비용 식은 `CostPort`의 것이다(가정 A-MD-2). 리스크가 다시 계산하지 않는다.
- B02·B09의 값은 그 실행의 스냅샷에서 온다(8.2절). `LLM_FALLBACK_ALLOW_ENTRIES`는 에이전트 게이트가 `entries_allowed`에 이미 반영한다.
- B12·B40은 게이트에서 엄격하다(실제 호가, 5초). 캐시가 뜸한 종목이 이 문턱에 걸리지 않도록 `propose`가 새 진입 초안의 시세와 호가를 게이트 바로 앞에서 한 번씩 확보한다(아키텍처 7.4절 8단계, `execution.md` 4.1절). `build_view`와 규칙은 브로커를 부르지 않는다. 전송 직전에는 REST로 갱신한 현재가도 받아들인다(P5·P6).
- B60은 실거래 자동 승인 금지를 다시 보지 않는다(`core/settings.py`의 교차 검증이 시작 시 막는다).

### 6.3 계산 순서와 판정

1. `ctx = make_ctx(view, draft.symbol, s)`.
2. B00~B19를 표 순서로(서로 독립이다).
3. B20(`stop'`) → B21 → B22 → B23.
4. B40(`limit`) → B30(`qty`, `binding`) → B50(`qty`, `binding`) → B60(`requires_approval`). 표 순서와 다르지만 `rules`는 `BUY_RULE_ORDER`로 정렬된다.
5. `assemble(stage=GATE, …, stop_loss_pct=stop', take_profit_pct=draft.take_profit_pct, cost_pct=cost_pct, est_cost_krw=buy_cost_krw(limit, qty, fee), halt_reasons=…)`. 값이 계산되지 않은 필드는 `None`이다.

`decision`은 2.4절. 진입에서 `APPROVE_REDUCED`는 B50이 줄였을 때뿐이다(B30의 산정은 "줄임"이 아니다. `size_binding`이 무엇이 묶었는지 말한다).

### 6.4 카나리 (I-7)

`canary_active(s, record)` — `record`는 kv `KV_RISK_CANARY`의 값(없으면 `None`):

| `s.risk_canary_mode` | `s.kiwoom_env` | 결과 |
|---|---|---|
| `ON` | — | `True` |
| `OFF` | — | `False` |
| `AUTO` | `SIM` | `False` |
| `AUTO` | `PROD` | `True`(끄려면 `RISK_CANARY_MODE=off`) |
| `AUTO` | `MOCK` | `record`가 dict이고 `record.get("promoted_at")`이 있으면 `False`, 아니면 `True` |

활성일 때의 효과는 다섯 가지뿐이다: 수량 후보 `CANARY`(1주, 3.2절), 포지션 한도 1(B16), 하루 진입 주문 한도 4(B08), 추가 매수 금지(B16), 최소 주문 금액 면제(B30·B50·P7). 승격 조건과 kv 모양은 8.3절.

## 7. 카운터 (W3-06: `risk/counters.py`)

카운터는 메모리에 두지 않는다. `build_view`마다 원장에서 다시 만든다. 이 모듈에는 SQL이 없다(저장소 포트만 부른다. 7.4절의 SQL은 참조용).

### 7.1 정의

`d` = 거래일. "오늘의 진입 의도" = `purpose is ENTRY`이고 `trade_date == d`인 의도.

| 필드 | 정의 |
|---|---|
| `entries_today` | 오늘의 진입 의도 가운데 `state ∈ {AWAITING_APPROVAL, APPROVED, SUBMITTING, SHADOWED}`이거나 (`state is DONE`이고 `result is not NOT_SENT`)인 수. 전송까지 간 것 + 아직 전송될 수 있는 것 + 종이 모드의 기록. `RISK_REJECTED`·`DENIED`·`EXPIRED`·`CANCELED`·`DONE(NOT_SENT)`는 세지 않는다 |
| `entries_in_run` | 위 집합에서 `run_id`가 이 실행인 것(`run_id is None`이면 0) |
| `entry_orders_today` | `Σ (1 + o.not_sent_resends + int(o.reauth_resend_used))`(오늘의 `purpose is ENTRY` 주문 행 전부) + 오늘의 진입 의도 중 `state ∈ UNCLAIMED_INTENT_STATES`인 수(곧 나갈 주문 1건씩) |
| `consecutive_losses` | 오늘 닫힌 왕복(7.2절)을 닫힌 순으로 놓았을 때 끝에서부터 `pnl_krw < 0`인 것이 이어지는 수 |
| `roundtrips_today` | 종목별 오늘 닫힌 왕복 수 |
| `last_exit_at` | 종목별 오늘의 마지막 매도 체결(`kind is EXEC`) 시각(부분 청산 포함) |
| `stopped_out_today` | 오늘 닫힌 왕복 중 `protective`이고 `pnl_krw < 0`인 종목(정렬) |
| `day_start_equity_krw` | `account.first_equity(d).equity_krw`(없으면 `None`). 그날의 첫 전체 대사가 개장 뒤에야 돌았으면 이 점은 전 거래일의 마지막 평가 자산이다(대사가 그렇게 적는다 — 아키텍처 7.3절 8단계). 여기서 따로 할 일은 없다 |
| `day_pnl_krw` | `latest.equity_krw − first.equity_krw`(둘 다 있고 `latest.trade_date == d`일 때, 아니면 0). 실현 + 평가 |
| `peak_equity_krw` | `account.peak_equity_krw()`(전 기간 최고값. 18절 Q1) |
| `turnover_today_krw` | 오늘의 **매수** 체결(`EXEC`) `amount_krw`의 합 |

### 7.2 왕복 접기 (`fold_round_trips`)

입력: 오늘의 주문 `orders`, 오늘의 체결 `fills`, 포지션 행 전부 `positions`(닫힌 행 포함).

1. 주문 id → 주문 사전. 체결을 종목별로 묶는다(주문의 `symbol`).
2. 종목마다: `cur` = 포지션 행의 `qty`(없으면 0), `bought`·`sold` = 오늘 `EXEC` 체결 수량의 매수·매도 합, `run = max(0, cur − bought + sold)`(장 시작 수량).
3. `EXEC` 체결을 `(executed_at, id)` 순으로: 매수면 `run += qty`. 매도면 `run = max(0, run − qty)`, `pnl += fill.realized_pnl_krw or 0`, `protective |= order.purpose is EXIT_PROTECTIVE`. 두 경우 모두 `order_ids`에 주문 id를 넣는다. 매도 뒤 `run == 0`이면 `RoundTrip(symbol, closed_at=fill.executed_at, pnl_krw=pnl, protective=protective, order_ids=…)`을 내고 누적값을 비운다.
4. `ADJ` 체결(`qty == 0`)의 `realized_pnl_krw`(매도 주문의 수수료·세금 보정)는 그 `order_id`가 속한 왕복의 `pnl_krw`에 더한다. 속한 왕복이 없으면(아직 열려 있다) 버린다 — 닫힐 때 3번이 다시 센다.
5. 결과는 `(closed_at, symbol)` 순.

전일부터 든 포지션을 오늘 다 팔면 오늘의 왕복이다(손익은 평균단가 기준 `realized_pnl_krw`이므로 맞다). 부분 청산은 왕복을 닫지 않는다. 손익 0은 손실이 아니고 연속을 끊는다.

### 7.3 공개면

```python
ENTRY_COUNT_STATES: Final = (IntentState.AWAITING_APPROVAL, IntentState.APPROVED, IntentState.SUBMITTING,
                             IntentState.SHADOWED, IntentState.DONE)

@dataclass(frozen=True, slots=True)
class RoundTrip:
    symbol: str; closed_at: datetime; pnl_krw: int; protective: bool; order_ids: tuple[int, ...]

def fold_round_trips(orders: Sequence[Order], fills: Sequence[Fill], positions: Sequence[Position]) -> tuple[RoundTrip, ...]: ...
def consecutive_losses(trips: Sequence[RoundTrip]) -> int: ...
def compute_counters(*, trade_date: date, run_id: str | None, entry_intents: Sequence[OrderIntent],
                     orders: Sequence[Order], fills: Sequence[Fill], positions: Sequence[Position],
                     first_equity: EquityPoint | None, latest_equity: EquityPoint | None,
                     peak_equity_krw: int | None) -> RiskCounters: ...                      # 순수
async def load_counters(*, trade_date: date, run_id: str | None, intents: IntentRepo, orders: OrderRepo,
                        positions: PositionRepo, account: AccountRepo) -> RiskCounters: ...
async def load_round_trips(trade_date: date, *, orders: OrderRepo, positions: PositionRepo) -> tuple[RoundTrip, ...]: ...
```

`load_counters`의 읽기(7회): `intents.open_intents(IntentFilter(purposes=(ENTRY,), trade_date=d, states=ENTRY_COUNT_STATES))`, `orders.day_orders(d)`, `orders.day_fills(d)`, `positions.all()`, `account.first_equity(d)`, `account.latest_equity()`, `account.peak_equity_krw()`. 읽기 사이에 원장이 바뀔 수 있다 — 카운터는 한도의 근사이고, 마지막 방어선은 주문 유일 제약과 P7~P9다.

### 7.4 참조 SQL (문서·검증용. 실행 코드에 넣지 않는다)

```sql
-- entries_today
SELECT COUNT(*) FROM order_intents
 WHERE purpose = 'ENTRY' AND trade_date = :d
   AND (state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING','SHADOWED')
        OR (state = 'DONE' AND result <> 'NOT_SENT'));
-- entry_orders_today
SELECT (SELECT COALESCE(SUM(1 + not_sent_resends + reauth_resend_used), 0) FROM orders
         WHERE purpose = 'ENTRY' AND trade_date = :d)
     + (SELECT COUNT(*) FROM order_intents
         WHERE purpose = 'ENTRY' AND trade_date = :d AND state IN ('AWAITING_APPROVAL','APPROVED'));
-- turnover_today_krw
SELECT COALESCE(SUM(f.amount_krw), 0) FROM fills f JOIN orders o ON o.id = f.order_id
 WHERE o.trade_date = :d AND o.side = 'BUY' AND f.kind = 'EXEC';
-- day_start_equity_krw / 최신 / 고점
SELECT equity_krw FROM equity_snapshots WHERE trade_date = :d ORDER BY id LIMIT 1;
SELECT equity_krw, trade_date FROM equity_snapshots ORDER BY id DESC LIMIT 1;
SELECT MAX(equity_krw) FROM equity_snapshots;
-- 왕복 접기의 입력(접기 자체는 7.2절의 코드)
SELECT o.symbol, o.side, o.purpose, f.order_id, f.kind, f.qty, f.realized_pnl_krw, f.executed_at, f.id
  FROM fills f JOIN orders o ON o.id = f.order_id WHERE o.trade_date = :d ORDER BY f.executed_at, f.id;
```

## 8. `RiskManager` (W3-06: `risk/manager.py`)

### 8.1 공개면

```python
class RiskManager:                                   # RiskPort 구현. 조립 루트만 이 이름을 import한다
    def __init__(self, *, db: DatabasePort, intents: IntentRepo, orders: OrderRepo, positions: PositionRepo,
                 account: AccountRepo, reference: ReferenceRepo, runs: AgentRunRepo, kv: KvRepo,
                 events: EventPublisher, market: MarketDataPort, costs: CostPort, calendar: MarketCalendarPort,
                 trading: TradingStatePort, clock: Clock, settings: Callable[[], TraderSettings],
                 system_blocks: Callable[[], tuple[str, ...]]) -> None: ...
    def bind(self, *, portfolio: PortfolioPort) -> None: ...     # 늦은 묶기(AccountPoller가 뒤에 만들어진다)
    def subscribe(self, bus: EventBus) -> None: ...              # bus.subscribe(("reconcile",), …, name="risk")
    async def build_view(self, symbols: Collection[str], *, run_id: str | None = None) -> RiskView: ...
    def evaluate(self, draft: IntentDraft, view: RiskView) -> RiskVerdict: ...
    def presubmit(self, intent: OrderIntent, view: RiskView) -> RiskVerdict: ...
    async def after_reconcile(self) -> None: ...                 # 8.3절. 멱등
```

- 생성자와 `bind`는 I/O를 하지 않고 태스크도 만들지 않는다(조립 때 부른다). `subscribe`도 I/O는 없지만 버스가 소비 태스크를 만들므로(`storage.md` 6.2절) **도는 루프 안에서, 시작 6단계에 한 번** 부른다(`ops.md` 8.2절 `AppOps.subscribe_bus`). `bind`·`subscribe`를 두 번 부르면 `ContractError`. `bind` 전의 `build_view`·`after_reconcile`은 `ContractError`.
- 장수 루프와 시작·정지 메서드는 **없다**(아키텍처 12.2절의 루프 표에 리스크 루프가 없다). 대사 뒤 평가는 버스 구독 처리기(`async def _on_reconcile(record: EventRecord) -> None` — `record.type == "reconcile.finished"`일 때만)가 `after_reconcile()`을 부르는 것이다. 처리기의 예외는 버스가 기록하고 삼킨다(`storage.md` 6.2절) — 다음 대사에서 다시 평가된다.
- `evaluate`: `s = settings()`; `draft.purpose is ENTRY`면 `rules_buy.evaluate_entry`, 아니면 `rules_sell.evaluate_exit`. `presubmit`: `presubmit.presubmit(intent, view, settings())`. 둘은 동기·순수이고 예외를 내지 않는다: 마지막 방어선으로 `except Exception`을 두고, 걸리면 `ERROR` 로그와 함께 한 줄짜리 `REJECT` 판정(`rules = (reject(첫 규칙 id, "rule_error"),)`, `reason_code` = 그 id)을 돌려준다.
- `system_blocks`는 `ops.md`의 `SystemGuard.entry_blocks`다(가정 A-OPS-3). `view.system_ok = not system_blocks()`.
- 동시성: 모든 메서드는 재진입 가능하다(인스턴스에 변하는 상태가 없다 — `bind`·`subscribe`의 표시뿐).

### 8.2 `build_view`

브로커를 부르지 않는다. 읽기는 트랜잭션 밖이다.

1. `s = settings()`, `now = clock.now()`, `d = timeutil.trade_date_of(now)`. `symbols`는 중복을 없애고 정렬한다.
2. 전역 읽기(각 한 번):

| 값 | 원천 |
|---|---|
| `trading` | `trading.current()` |
| `phase`, `session` | `calendar.phase(now)`, `calendar.session(d)`. `CalendarMissing`이면 `SessionPhase.CLOSED_DAY`, `None` |
| `open_confirmed` | `market.open_evidence(d) is not None` |
| `snap`, `eq` | `await portfolio.snapshot()`, `await portfolio.equity()` |
| `headroom` | `await portfolio.cash_headroom()`(음수일 수 있다). `AccountStale`이면 0. **한 번만 읽는다** — `available_cash()`를 따로 부르지 않는다(두 읽기 사이의 체결 때문에 두 값이 어긋난다) |
| `held` | `await portfolio.positions()`(열린 포지션) |
| `open_intents`, `reserved` | `await intents.open_intents()`, `await intents.reserved_totals()` |
| `live` | `await orders.live()` |
| `diffs`, `blocks` | `await account.open_diffs(DiffSeverity.BLOCKING)`, `await account.active_blocks()` 중 `b.active(now)` |
| `plans` | `await positions.live_plans()` |
| `watch` | `await reference.watchlist()` 중 `trade_date == d` |
| `health` | `market.feed_health()` |
| `record` | `await kv.get(*KV_RISK_CANARY)` |
| `counters` | `await counters.load_counters(trade_date=d, run_id=run_id, …)` |
| `ctxsnap` | `run_id`가 있으면 `await runs.snapshot(ids.snapshot_id(run_id))`(없으면 `None`) |

3. 뷰 필드:

| 필드 | 식 |
|---|---|
| `as_of`, `trade_date`, `run_id` | `now`, `d`, `run_id` |
| `account_age_s` | `snap`이 있으면 `max(0, int(seconds_between(snap.broker_as_of, now)))`, 없으면 `None` |
| `equity_krw` | `eq.equity_krw`(`eq`가 없으면 0) |
| `exposure_krw` | `held`의 종목마다 `qty × market.quote(symbol).price`, 캐시에 시세가 없으면 그 종목의 `cost_basis_krw`를 더한 합. **`eq.exposure_krw`를 쓰지 않는다** — 마지막 전체 대사의 값이라 그 뒤에 산 포지션이 빠진다(체결로 예약도 풀려 어디에도 세어지지 않는다). 시세의 날짜는 보지 않는다(어림에는 지난 종가가 매입가보다 낫다). 일부 체결된 진입은 체결분과 예약이 겹쳐 세어진다 — 큰 쪽으로 틀리므로 그대로 둔다 |
| `cash_headroom_krw`, `available_cash_krw` | `headroom`, `max(0, headroom)`. 앞의 것은 P7이, 뒤의 것은 수량 산정(3.2절)과 B50이 쓴다 |
| `reserved_cash_krw`, `unsettled_debt_krw` | `reserved.cash_krw`, `snap.unsettled_debt_krw`(없으면 0) |
| `open_positions` | `len(held)` |
| `open_entry_intents` | `open_intents` 중 `purpose is ENTRY`이고 그 종목이 `held`에 없는 것의 수 |
| `unknown_orders`, `blocking_diffs` | `live` 중 `state is OrderState.UNKNOWN`인 수, `len(diffs)` |
| `stream_live`, `system_ok` | `health.ws_state is WsState.LIVE`, `not system_blocks()` |
| `regime`, `run_entries_allowed` | `ctxsnap.context.market.regime`, `ctxsnap.context.entries_allowed`(`ctxsnap`이 없으면 둘 다 `None`) |
| `canary_active` | `rules_buy.canary_active(s, record)` |

4. 종목마다 `SymbolView`:

| 필드 | 식 |
|---|---|
| `in_universe` | `watch`에 그 종목의 `role is WatchRole.TRADE` 행이 있다 |
| `instrument` | `await reference.instrument(symbol)` |
| `quote`, `book`, `status` | `market.quote(symbol)`, `market.book(symbol)`, `market.status(symbol)`(캐시, 동기) |
| `adv20_krw` | `ctxsnap`의 그 종목 행(`candidates`·`holdings`)의 `features.adv20_krw` → 없으면 `watch` 행의 `adv_krw` → 없으면 `None` |
| `atr_pct` | `ctxsnap`의 그 종목 행의 `features.atr_pct`, 없으면 `None`(B20은 최소 폭만 쓴다) |
| `cost` | `await costs.round_trip_cost(symbol, spread, d)`. `spread` = 호가가 유효하면(`bid1 > 0`, `ask1 ≥ bid1`) `money.spread_bps(bid1, ask1)`, 아니면 `Decimal(0)` |
| `position`, `plan` | `held`의 그 종목 행, `plans` 중 `position_id`가 같은 것 |
| `sellable_qty` | 포지션이 있으면 `await portfolio.sellable_qty(symbol)`, 없으면 0 |
| `blocks`, `live_order`, `open_intent_ids` | 그 종목의 활성 차단, `live`의 그 종목 주문(없으면 `None`), 그 종목의 열린 의도 id(생성 순) |

읽기 수는 전역 약 20회 + 종목당 2~3회다. 종목 정보를 인스턴스에 캐시하지 않는다(장중 갱신을 놓치지 않게).

### 8.3 `after_reconcile` — 연속 손실과 카나리 승격

`reconcile.finished`마다(구독 처리기) 실행된다. 직접 불러도 된다(멱등).

1. `s = settings()`, `now = clock.now()`, `d = trade_date_of(now)`.
2. **연속 손실**: `n = consecutive_losses(await load_round_trips(d, …))`. `n ≥ s.risk_max_consec_losses`이고 `StateReason.CONSECUTIVE_LOSSES not in trading.current().reasons`이면:
   1. 한 트랜잭션: `events.append(tx, NewEvent(payload=LimitBreached(reason=CONSECUTIVE_LOSSES, observed=Decimal(n), limit=Decimal(s.risk_max_consec_losses)), summary_ko=f"연속 손실 {n}건: 진입 중단", trade_date=d))`.
   2. 커밋 뒤 `await trading.halt(StateReason.CONSECUTIVE_LOSSES, detail=f"{n}건")`.
3. **카나리 표시**: `record = await kv.get(*KV_RISK_CANARY)`. `want`를 아래 모양으로 만들고(`promoted_*`는 `record`의 값을 유지) `want != record`면 한 트랜잭션에서 `kv.put`.
4. **카나리 승격**: `s.risk_canary_mode is AUTO`이고 `s.kiwoom_env is MOCK`이고 `record`에 `promoted_at`이 없을 때만.
   1. `run = await account.latest_reconcile()`. `run is None` 또는 `run.scope not in (POSITIONS, FULL, EOD)` 또는 `run.outcome not in (CLEAN, HEALED)`면 끝.
   2. `await account.open_diffs(DiffSeverity.BLOCKING)`이 비어 있지 않으면 끝.
   3. 후보 = `await positions.all()` 중 `qty == 0`, `origin is PositionOrigin.AGENT`, `opened_at is not None`, `updated_at ≤ run.started_at`인 행. 없으면 끝. 여럿이면 `updated_at`이 가장 이른 것 `p`.
   4. `intent_ids` = `await intents.open_intents(IntentFilter(symbol=p.symbol, states=(IntentState.DONE,)))` 중 `result ∈ {FILLED, PARTIALLY_FILLED}`이고 `trade_date_of(p.opened_at) ≤ trade_date ≤ trade_date_of(p.updated_at)`인 것의 id(생성 순).
   5. 한 트랜잭션: `kv.get(*KV_RISK_CANARY, tx=tx)`에 이미 `promoted_at`이 있으면 아무것도 하지 않는다. 아니면 `kv.put(tx, *KV_RISK_CANARY, {…, "active": False, "promoted_at": timeutil.utc_text(tx.now), "position_id": p.position_id, "reconcile_id": run.id, "intent_ids": [...]})` + `events.append(tx, NewEvent(payload=CanaryPromoted(intent_ids=…), summary_ko="카나리 해제: 왕복 1회가 대사로 확인됐다", symbol=p.symbol, trade_date=d))`.

"대사로 확인된 왕복 1회"의 뜻: 에이전트가 연 포지션이 원장에서 0이 됐고(닫힌 행은 남는다 — `execution.md`), 그 **뒤에 시작한** 포지션 범위의 대사가 차단성 차이 없이 끝났다(브로커 잔고도 0이다).

kv `risk/canary`(JSON, 화면에 그대로 보인다 — `api.md` A-RK-01):

```json
{"v": 1, "active": true, "mode": "auto", "env": "mock",
 "promoted_at": null, "position_id": null, "reconcile_id": null, "intent_ids": []}
```

`active`는 `canary_active(s, record)`의 값, `mode`·`env`는 설정의 `.value`다. 표시가 낡는 것은 설정이 바뀐 뒤 다음 대사까지뿐이고, 판정은 `build_view`가 매번 설정과 `promoted_at`으로 다시 계산하므로 표시와 무관하다.

### 8.4 한도 이탈의 소유

| 한도 | 발생 판정 + `risk.limit_breached` | 진입 차단(게이트) | 비고 |
|---|---|---|---|
| 일일 손실 | 대사(`execution.md` 7.3절, 계좌를 찢어지지 않게 읽은 실행마다) | B05(+ P9의 절대 한도) | B05가 먼저 보면 `halt_reason`으로 멈춘다(이벤트는 대사가 낸다) |
| 낙폭 | 대사 | B06 | 위와 같다 |
| 연속 손실 | `RiskManager.after_reconcile`(8.3절) | B07 | B07의 `halt_reason`은 대사를 기다리지 않는 지름길이다 |

`halt_reason`이 있는 판정의 뒤처리(`trading.halt`)는 의도 서비스가 커밋 뒤에 한다(`execution.md` 4.1절 5번, 4.3절 5단계). `TradingStatePort.halt`는 이미 같은 사유가 있으면 아무것도 바꾸지 않는다고 가정한다(A-OPS-5).

## 9. 보호 가격 식 (`stops/levels.py`, W2-17)

시그니처와 식의 코드 모양은 `execution.md` 3.3절에 있다. 이 절은 그 식이 맞다는 확인, 반올림 방향의 근거, 골든 값, 그리고 3.3절이 말하지 않는 가장자리다. 어긋나면 식은 이 절이 이긴다(`execution.md` R-4).

| 수준 | 식 | 반올림과 근거 |
|---|---|---|
| 초기 손절 | `floor_tick(avg_cost × (1 − stop_loss_pct / 100))` | 내림: 손절 폭이 판정이 조인 값보다 **좁아지지 않게**(수량 산정의 손실 가정은 그 폭이다. 한 틱 넓어지는 쪽이 조기 청산보다 낫다) |
| 익절 | `ceil_tick(avg_cost × (1 + take_profit_pct / 100))` | 올림: 익절 폭이 B21·B22가 검사한 값보다 **작아지지 않게** |
| 본전 손절 | `ceil_tick(avg_cost × (1 + entry_cost_pct / 100))` | 올림: 그 가격에 팔면 왕복 비용을 덮는다("이상으로") |
| 추적 손절 | `floor_tick(high_water × (1 − trail_pct / 100))` | 내림: 추적 폭을 좁히지 않는다 |
| 모델의 조이기 | `floor_tick(avg_cost × (1 − new_stop_pct / 100))` | 초기 손절과 같은 방향. `new_stop_pct ≤ 0`(평균단가 이상의 손절)도 같은 식이다(`ProtectiveStopsPort.tighten`의 계약) |
| 기본 계획 | 초기 손절·익절 식에 `stops_default_stop_pct`·`stops_default_tp_pct` | — |
| 시간 손절일 | `add_open_days(진입 거래일, max_hold_days)` | 거래일 기준 |

가장자리:

- `ratchet`은 가격이 가장 높은 후보를 고르므로 본전과 추적이 함께 켜지면 더 높은 쪽이 된다. 결과는 `current.price` 이상이다(손절가는 내려가지 않는다).
- `entry_cost_pct is None`(비용 일정 없음)이면 본전 후보가 없다. 추적은 그대로 동작한다. 본전 후보가 현재가에 너무 가까울 때도 서비스가 `None`을 넘겨 그 후보만 뺀다(10.8절). `ratchet` 자신은 현재가를 모른다.
- `tightened_stop_price`가 `None`인 두 경우(더 느슨함 / 최소 변화폭 미만)의 구분과 두 상한(익절가 아래, 현재가 아래)은 식이 아니라 적용 규칙이다(10.8절).

골든(주식 호가표, `avg_cost = 72,100`, `entry_cost_pct = 1.1392`):

| 항목 | 값 |
|---|---|
| 초기 손절(3.0%) / 익절(6.5%) | 69,900 / 76,800 |
| 기본 계획(3.0%, 7.0%) | (69,900, 77,200) |
| 본전 손절가 / 무장 조건(2.0%) | 73,000 / 고점 ≥ 73,542 |
| 추적 활성 조건(3.0%) / 고점 75,000의 추적가(2.5%) | 고점 ≥ 74,263 / 73,100 |
| 고점 74,300 | 추적가 72,400 < 본전 73,000 → `ratchet` = `(73,000, BREAKEVEN)` |
| 조이기(`avg_cost = 72,000`, `new_stop_pct = −3.9722`) | 후보 74,800 |

## 10. 보호 청산 서비스 (W3-12: `stops/service.py`, `stops/watch.py`)

### 10.1 공개면

```python
# stops/service.py
EXIT_STUCK_ALERT_S: Final = 60        # F42의 "60초"
HOUSEKEEP_S: Final = 1.0              # 깨움 없이 도는 주기(예정 시각, 폴링, 알림)
RECHECK_S: Final = 60                 # 이벤트를 기다리는 동안의 안전망 재확인
EOD_MAX_ATTEMPTS: Final = 30

class ProtectiveStops:                               # ProtectiveStopsPort 구현. 조립 루트만 import한다
    def __init__(self, *, db: DatabasePort, positions: PositionRepo, intents: IntentRepo, account: AccountRepo,
                 reference: ReferenceRepo, runs: AgentRunRepo, events: EventPublisher, notifier: NotifierPort,
                 sink: IntentSink, orders: OrderExecutionPort, market: MarketDataPort, costs: CostPort,
                 calendar: MarketCalendarPort, trading: TradingStatePort, reconciler: ReconcilerPort,
                 clock: Clock, supervisor: Supervisor, settings: Callable[[], TraderSettings]) -> None: ...
    def subscribe(self, bus: EventBus) -> None: ...     # 버스 구독(name="stops") + market.add_tick_listener(self.on_tick)
    async def run(self) -> None: ...                    # 루프 stops.worker의 본체. 취소로 끝난다
    def on_tick(self, quote: Quote) -> None: ...        # 동기, O(1), 예외를 내지 않는다
    # ProtectiveStopsPort
    async def sync_position(self, symbol: str) -> PositionPlan | None: ...
    async def sync_all(self) -> int: ...
    async def tighten(self, position_id: str, new_stop_pct: Decimal, source_key: str) -> TightenResult: ...
    async def preclose_guard(self) -> tuple[str, ...]: ...
    async def plans(self) -> tuple[PositionPlan, ...]: ...     # positions.live_plans()
```

- **배선**: 생성자는 I/O를 하지 않고 태스크도 만들지 않는다(조립 때 부른다). `subscribe`도 I/O는 없지만 버스가 소비 태스크를 만들므로(`storage.md` 6.2절) **도는 루프 안에서, 시작 6단계에 한 번** 부른다(`ops.md` 8.2절 `AppOps.subscribe_bus`. 두 번째는 `ContractError`). 루프는 `LoopSpec("stops.worker", stops.run, stage=13, restart=True, essential=False, needs_broker=True)`이고, 그 앞의 12단계에서 `await stops.sync_all()`이 불린다(가정 A-OPS-1·2). 루프가 뜨기 전에도 포트 메서드는 동작한다.
- **태스크**: 장수 루프는 `stops.worker` 하나다. 일회성은 종목 작업 `stops.work:{symbol}`과 사각지대 폴링 `stops.poll:{symbol}`이고 `supervisor.launch(name, coro)`로 띄운다. 같은 이름이 살아 있으면(`supervisor.is_alive(name)`) 띄우지 않는다(종목당 단일 비행).
- **종목 락**: `dict[str, asyncio.Lock]`(지우지 않는다). 한 종목의 계획 쓰기와 청산 시도는 전부 그 락 안이다. 락은 재진입이 안 되므로 공개 메서드(`sync_position`, `tighten`, `preclose_guard`)와 종목 작업이 락을 잡고 `_…_locked` 사설 함수를 부르며, 사설 함수는 공개 메서드를 부르지 않는다. 락 안에서 브로커를 기다리는 곳은 선점 확인(≤ `exec_preempt_confirm_timeout_s`)과 `submit`(≤ `exec_submit_wait_s`)뿐이다. **워커 루프는 종목 락도 브로커도 기다리지 않는다**(한 종목의 청산이 다른 종목의 발동을 늦추지 않게).
- **예외**: 포트 메서드는 `LedgerUnavailableError`·`StorageError`를 그대로 올린다(`sync_all`과 `preclose_guard`는 남은 종목을 마저 한 뒤에). 그 밖의 실패는 값으로 말한다(`TightenResult`, 빈 튜플, `None`). 종목 작업 안의 예외는 `ERROR`로 기록하고 물러난다(`CancelledError` 제외). **물러남** `_back_off(symbol)`: 감시 항목이 있으면 `w.wake_at = now + s.stops_retry_s`, 없으면 `_unplanned`(10.2절)에 `need_price=False`, `retry_at = now + s.stops_retry_s`로 적는다.
- **import**: `stops.levels`·`stops.watch`·`stops.preclose`(같은 패키지), `market.ticks`(L1 — `watch.ticks_of`에서만), `runtime.tasks.Supervisor`. `risk`·`execution`·`portfolio`는 import하지 않는다(포트로만 만난다).
- 틱 청취자의 시그니처는 core의 것(`Callable[[Quote], None]`)이다. 아키텍처 7.5절의 `on_tick(symbol, price, at)`은 `watch.observe`에 해당한다.

### 10.2 감시 항목 `Watch`

`_watch: dict[str, Watch]` — 수량이 있는 포지션마다 하나. **원장에서 다시 만들 수 있는 것과 관측에서 온 것만** 둔다(재시작하면 `sync_all`이 채운다).

| 필드 | 뜻 | 원천 |
|---|---|---|
| `symbol`, `position_id`, `plan_version`, `state`, `stop_price`, `stop_kind`, `tp_price`, `time_stop_date`, `entry_cost_pct` | 계획의 사본 | 계획 행(커밋 뒤에만 고친다) |
| `qty`, `avg_cost` | 포지션의 사본 | 포지션 행 |
| `ticks` | `levels.Ticks` | `watch.ticks_of(await reference.instrument(symbol))` |
| `deep_price` | `stop_price − s.stops_hard_breach_ticks × ticks.size(stop_price)` | 계획을 읽을 때 |
| `high_water` | 진입 후 최고가 | 계획 행의 값과 관측가 중 큰 쪽 |
| `below`, `above` | 손절가 이하 / 익절가 이상 **연속** 관측 수 | 관측 |
| `watched_at`, `last_price`, `last_seen_at`, `last_ws_at`, `last_poll_at` | 감시 시작 시각, 마지막 관측가와 그 시각(원천 무관), 마지막 WS 틱 시각, 마지막 폴링 시각 | 관측 |
| `pending` | 확정됐지만 아직 에피소드가 아닌 발동의 종류(10.5절의 `kind`) 또는 `None` | `observe`(`stop_loss`·`take_profit`), 마감 전 점검(`time_stop`·`eod`, 11절) |
| `episode` | 열린 청산 에피소드(10.5절) 또는 `None` | 계획 이력 |
| `retry_at` | 다음 제안·제출을 할 수 있는 가장 이른 시각(실패 뒤의 지연) | 시도 |
| `wake_at` | 워커가 이 종목을 다시 볼 시각 | 시도, 그리고 에피소드가 열린 계획을 적재할 때(10.7절 4번) |
| `last_cause`, `blind_alerted`, `stuck_alerted`, `noted_version` | 마지막 실패 원인, 알림·로그를 한 번만 내기 위한 표시 | 메모리 |

그 밖의 인스턴스 상태: 깨움 `_wake: asyncio.Event`, 표시 집합 `_dirty: set[str]`(다시 볼 종목)·`_resync: set[str]`(포지션이 바뀐 종목), `_recheck_all: bool`(**처음 값은 `True`**), 보유인데 계획이 아직 없는 종목 `_unplanned: dict[str, Unplanned]`, `on_tick`이 읽는 사본 `_s`(설정)·`_session`(오늘의 `SessionInstants | None`)과 그 거래일 `_day`.

- `Unplanned`(사설 dataclass): `since`(처음 실패한 시각), `retry_at`(다시 만들 시각), `need_price`(오늘의 가격을 몰라서 미뤘는가. 거짓이면 예외 때문이다), `alerted`(10.12절). 항목이 이미 있는데 다시 실패하면 `retry_at`과 `need_price`만 고친다(`since`·`alerted`는 그대로 — 되풀이되는 실패가 알림의 시계를 되돌리지 않게).
- `_refresh()`: 워커의 매 패스와 공개 메서드가 들어올 때 부른다. `_s = settings()`, `d = trade_date_of(clock.now())`, `_session = calendar.session(d)`(메모리 조회다. `CalendarMissing`이면 `None` — 그날은 판정도 시도도 없다). `d`가 `_day`와 다르면 감시 항목 전부의 `pending`을 지우고 `below`·`above`를 0으로 되돌린 뒤 `_day = d`(전날의 판정을 이어 쓰지 않는다).

### 10.3 판정 — `on_tick`과 `observe`

`on_tick(quote)`: `_s`가 아직 없으면(첫 `_refresh()` 전) 곧바로 돌아온다. `w = _watch.get(quote.symbol)`이 있으면 `watch.observe(w, quote.price, quote.received_at, polled=quote.source is QuoteSource.REST, now=clock.now(), session=_session, s=_s)`. 참이면 `_dirty.add(symbol)`, `_wake.set()`. 전체를 `try/except Exception`으로 감싼다(`ERROR` 로그 — 시세 경로를 끊지 않는다).

`observe(...) -> bool`(`w`만 고친다. 원장·시계를 읽지 않는다. 반환값은 "발동이 새로 확정됐다"):

1. `w.last_price = price`, `w.last_seen_at = at`, `polled`가 아니면 `w.last_ws_at = at`. `price > (w.high_water or 0)`이면 `w.high_water = price`.
2. `w.state is not ACTIVE`이거나 `w.episode`·`w.pending`이 있으면 `False`(에피소드 중에는 가격을 보지 않는다 — 10.5절).
3. `session is None`이거나 `not (session.open + m ≤ now < session.last_order_at − m)`이면 `False`.
4. `guard = now < session.open + stops_open_guard_s`(개장 직후 보호 시간).
5. 손절: `price ≤ w.stop_price`면 `w.below += 1`, 아니면 `w.below = 0`. `price ≤ w.deep_price`(**깊은 이탈** — 확인 없이, 보호 시간에도)이거나 (`not guard`이고 (`polled` 또는 `w.below ≥ s.stops_confirm_ticks`))이면 `w.pending = STOP_LOSS`, `True`.
6. 익절(`w.tp_price`가 있고 `not guard`): `price ≥ w.tp_price`면 `w.above += 1`, 아니면 0. `polled` 또는 `w.above ≥ s.stops_confirm_ticks`면 `w.pending = TAKE_PROFIT`, `True`.
7. `False`.

폴링 관측은 한 번으로 확정한다(다음 관측이 `stops_poll_fallback_s` 뒤다). 보호 시간에는 폴링도 깊은 이탈만 본다.

### 10.4 워커와 종목 작업

`run()`: 들어오면 먼저 `_recheck_all = True`, `_wake.set()`(처음 뜰 때도, Supervisor가 되살렸을 때도 감시 종목 전부를 **이벤트 없이** 한 번 본다). 그다음 `await clock.wait_for(_wake.wait(), HOUSEKEEP_S)`(`TimeoutError`는 정상) → `_wake.clear()` → 한 패스 → 반복. 한 패스:

1. `_refresh()`(10.2절), `now = clock.now()`.
2. `_recheck_all`이면 감시 종목 전부를 `_dirty`에 넣고 표시를 지운다. `_unplanned`에서 `retry_at ≤ now`인 종목을 `_resync`에 넣고 그 `retry_at`을 `now + s.stops_retry_s`로 민다(작업이 끝나기 전에 겹쳐 넣지 않게).
3. 감시 종목과 `_resync`의 종목을 정렬 순으로 보며 **할 일이 있고** `stops.work:{symbol}`이 살아 있지 않으면 띄운다. 할 일:
   - 종목이 `_resync`나 `_dirty`에 있다, 또는
   - `w.wake_at`이 있고 `now ≥ w.wake_at`, 또는
   - `w.wake_at is None`이고 (`w.pending`이 있다, 또는 에피소드가 없고 시간 손절이 연체됐다(10.10절), 또는 `watch.ratchet_target(w, _s)`가 있다(10.8절)).
4. 사각지대 폴링을 띄우고(10.9절) 알림을 쓴다(10.12절).

발동에서 3번까지 대기가 없다(틱 → `_wake` → 패스 → 작업). 아키텍처 12.2절의 "≤ 250 ms"는 이것으로 지킨다: 틱 전달부터 `risk.protective_exit` 기록까지 업무 시계로 250 ms 이내(가상 시계에서는 0).

**종목 작업** `_work(symbol)`:

1. 종목 락을 잡는다 → `_resync`·`_dirty`에서 그 종목을 빼고 `w.wake_at = None` → `_resync`에 있었거나 감시 항목이 없으면 `_sync_locked(symbol)`(10.7절). 그러고도 감시 항목이 없으면(닫혔다, 계획을 아직 만들지 못했다) 락을 놓고 3번으로 간다.
2. `_attempt_locked(symbol, kind)`(10.5절. `kind`는 `w.pending`의 값, 시간 손절 연체면 `"time_stop"`, 아니면 `None`) → 감시 항목이 남아 있으면 `_ratchet_locked(symbol)`(10.8절) → 락을 놓는다.
3. **가격 구하기**(락 밖): 지금 주문 창 안이고, ① `_unplanned`의 그 종목이 `need_price`이거나 ② 에피소드가 열려 있는데 `market.quote(symbol)`이 `None`이면(재시작 뒤 한 번도 시세를 받지 못했다. 스트림까지 끊겨 있으면 S09가 시도마다 거절해 청산이 끝내 나가지 못한다) `await market.ensure_quote(symbol, max_age_s=s.stops_poll_fallback_s, priority=CallPriority.HIGH, deadline_at=now + timedelta(seconds=s.stops_poll_fallback_s))`. 성공하면 캐시에 오늘의 시세가 생긴다: ①은 `_resync`에 넣어 다음 작업이 계획을 만들게 하고, ②는 예정된 다음 시도가 그 값을 쓴다. `MarketDataStale`이면 다음 예정 시각(`retry_at`, `wake_at`)을 기다린다.
4. `finally: _wake.set()`(남은 일을 워커가 다시 본다).

**버스 처리기** `async def _on_event(record: EventRecord) -> None`(O(1). payload로 판단하지 않고 원장도 읽지 않는다): `position.plan_updated`는 무시(자기 이벤트). `risk.*`는 `risk.symbol_block_changed`만 본다(종목 차단이 풀리면 막혀 있던 청산이 곧바로 이어진다. 자기가 낸 `risk.protective_exit`와 나머지는 무시). `position.updated` → `_resync.add(record.symbol)`. 그 밖에는 `record.symbol`이 있으면 `_dirty`에 넣고, 없으면(`trading.state_changed`, `market.session_changed` 등) `_recheck_all = True`. 끝으로 `_wake.set()`. 구독 주제는 `("position", "order", "intent", "market", "trading", "risk")`.

### 10.5 청산 에피소드와 시도

**에피소드** = 발동(`TRIGGER` 이력)부터 계획이 `CLOSED`가 될 때까지. 원장에서 읽는다(`watch.episode_of`): 계획이 `EXITING`이거나, `ACTIVE`인데 이력의 마지막 줄이 `TRIGGER`·`REARM`이면 열려 있다. 종류는 가장 최근 `TRIGGER` 줄의 `source_key` 끝 토막, 시작 시각은 그 줄의 `at`, 실패 횟수는 그 뒤의 `REARM` 줄 수다. **한 번 발동한 청산은 가격이 돌아와도 물리지 않는다**(체결될 때까지 되풀이 — F42. 장이 끝나면 다음 거래일 보호 시간 뒤에 이어 간다). 에피소드 중에는 래칫과 조이기를 하지 않는다.

| 종류 | `source` / `purpose` | `intent_id` | `risk.protective_exit` |
|---|---|---|---|
| `stop_loss`, `take_profit`, `time_stop`(`StopTrigger`의 값) | `STOP` / `EXIT_PROTECTIVE` | `ids.stop_intent_id(position_id, StopTrigger(kind), plan_version)` | 에피소드 시작 때 한 번 |
| `eod`(마감 전 점검의 전량·노출 청산, 11절) | `EOD` / `EXIT_EOD` | `ids.eod_intent_id(d, symbol, n)` — `n`은 1부터 `await intents.get(…)`이 `None`인 첫 번호. `EOD_MAX_ATTEMPTS`를 넘으면 그날은 그만둔다(`last_cause = "eod_attempts"`, `wake_at = now + RECHECK_S`) | 없음 |

초안의 공통 필드: `side=SELL`, `requested_qty=None`(매도 가능 전량 — S04), `price_style=EXIT_URGENT`, `ref_price=w.last_price`, `valid_until=now + stops_intent_ttl_s`, `position_id`, `rationale_ko`(예: `"손절 69,900원 이탈(현재가 67,800원)"`). 재시작한 뒤 틱이 오기 전에는 `w.last_price`가 `None`일 수 있다. 그대로 넣고(`ref_price`와 `ProtectiveExit.last_price`는 `None`을 받는다) 문구에서는 괄호를 뺀다.

**시도** `_attempt_locked(symbol, kind) -> str | None`(이 호출이 제안한 의도 id). `kind`는 새 에피소드를 열 때만 뜻이 있다.

1. **적재**: `w.wake_at = None`(다시 볼 일이 있는 끝은 아래에서 전부 새로 정한다. 정하지 않고 끝나는 것은 할 일이 없는 경우 — 닫힘, 발동 없음, 가격 회복, 종이 모드 — 뿐이다). `pos`, `plan`, `ep = episode_of(plan, await positions.plan_events(position_id))`, `v = plan.plan_version`. 감시 항목을 그 값으로 고친다. `pos`가 없거나 `qty == 0`이면 닫기(10.6절)로 끝. `ep`가 있으면 `kind`를 버리고 `w.pending = None`. `ep`도 `kind`도 없으면 끝.
2. **진행 중이면 기다린다**: `live = await orders.live_orders(symbol)`, `mine = await intents.open_intents(IntentFilter(symbol=symbol, purposes=(EXIT_PROTECTIVE, EXIT_EOD)))`.
   - `live`에 `purpose ∈ {EXIT_PROTECTIVE, EXIT_EOD, EXIT_MANUAL}`인 주문이 있거나 `mine`에 `SUBMITTING`이 있다 → `wake_at = now + RECHECK_S`로 끝(주문·의도·포지션 이벤트가 먼저 깨운다).
   - `mine`에 `APPROVED`인 의도 `it`가 있다(`BLOCKED`였거나 제안과 제출 사이에 프로세스가 죽었다) → 3번을 확인한 뒤 6번(선점)과 9번의 `submit(it.intent_id)`만 한다(4·5·7·8번은 건너뛴다).
   - 계획이 `EXITING`인데 위의 어느 것도 없다(사슬이 미체결·부분 체결로 끝났다, 의도가 만료·거절됐다): `s.trading_mode is PAPER`면 끝(종이 모드는 에피소드당 `SHADOWED` 한 건). `retry_at is None`이면 `retry_at = now + retry_delay(ep.failures, s)`(재시작 직후에도 같다).
3. **사전 조건**(위에서부터. 걸리면 원장을 건드리지 않고 `wake_at`만 정하고 끝):

| 조건 | `wake_at` |
|---|---|
| `not trading.permits(purpose)` — 기록만: `noted_version != trading.current().version`일 때 `WARNING stops_exit_not_permitted` 한 번 | `now + RECHECK_S`(상태 변경 이벤트가 먼저 깨운다) |
| `_session is None`, `calendar.phase(now) is not CONTINUOUS`, 또는 주문 창 밖 | 개장 전이면 `session.open + m`, 아니면 `now + RECHECK_S` |
| `now < session.open + stops_open_guard_s`이고 (에피소드가 이미 열려 있다, 또는 `kind`가 `stop_loss`가 아니다, 또는 `w.last_price > w.deep_price`) | `session.open + stops_open_guard_s` |
| `market.status(symbol)`이 `halted` | `now + RECHECK_S`(`market.symbol_status`가 먼저 깨운다) |
| VI 보류 중(`now < status.vi_hold_until`)이고 `s.exec_vi_exit_policy is DEFER` | `status.vi_hold_until`(F21) |
| 범위 `ALL`의 활성 차단(`await account.active_blocks(symbol)` 중 `active(now)`) | `now + RECHECK_S`(`risk.symbol_block_changed`가 먼저 깨운다) |
| `retry_at`이 있고 `now < retry_at` | `retry_at` |

4. **새 에피소드**(`ep is None`일 때만):
   1. 재확인: `stop_loss`면 `w.last_price ≤ w.stop_price`, `take_profit`이면 `w.last_price ≥ w.tp_price`가 **지금도** 참이어야 한다. 아니면(보류가 풀린 사이 가격이 돌아왔다) `w.pending = None`, `below = above = 0`으로 끝. `time_stop`·`eod`는 재확인이 없다.
   2. **TRIGGER 트랜잭션**(10.11절): 이력 `TRIGGER`. 새로 들어갔고 `kind != "eod"`면 `ProtectiveExit(symbol, position_id, trigger=StopTrigger(kind), stop_price=plan.stop_price, last_price=w.last_price, intent_id=<위 표의 id>)` 이벤트를 같이 쓴다.
   3. 커밋 뒤 `w.pending = None`, `w.episode = Episode(kind, tx.now, 0)`.
5. **재무장**(계획이 `EXITING`일 때): **REARM 트랜잭션** → `v += 1`, `retry_at = None`.
6. **선점**: `live`의 주문 `o`가 `purpose ∈ {ENTRY, EXIT_DISCRETIONARY}`면 `await clock.wait_for(orders.cancel(o.id, CancelReason.PREEMPT), s.exec_preempt_confirm_timeout_s)`(`TimeoutError`는 삼킨다 — 취소는 실행 쪽에서 계속 간다). `live_orders(symbol)`를 다시 읽어 아직 있으면 `reconciler.request(ReconcileScope.ORDERS)`(미체결 조회), `retry_at = wake_at = now + stops_retry_s`, `last_cause = "preempt_unconfirmed"`로 끝(계획은 `ACTIVE`, 에피소드는 열린 채).
7. `pos`를 다시 읽는다(선점한 진입 주문이 일부 체결됐을 수 있다). `qty == 0`이면 닫기로 끝.
8. **EXITING 트랜잭션**: `cas_plan(ACTIVE → EXITING)`.
9. **제안·제출**: `[r] = await sink.propose([draft])`(2번의 `it`를 다시 내는 길이면 제안 없이 `submit`부터).

| 결과 | 처리 |
|---|---|
| `r.state is APPROVED` → `res = await orders.submit(r.intent_id)` | `SUBMITTED`·`PENDING`·`UNKNOWN`·`ALREADY_HANDLED` → 진행 중: `wake_at = now + RECHECK_S` · `BLOCKED` → `retry_at = wake_at = now + stops_retry_s`(2번이 같은 의도를 다시 낸다. 만료는 실행이 정리한다) · `REJECTED`·`NOT_SENT` → 실패 |
| `r.state is RISK_REJECTED` | 실패. `reconciler.request(ReconcileScope.POSITIONS)`(매도 가능 수량이 0이었을 수 있다) |
| `r.state is SHADOWED` | 종이 모드: 끝 |
| 그 밖(`created=False`로 온 종결 상태 등) | 실패 |

   실패: `retry_at = wake_at = now + retry_delay(ep.failures, s)`, `last_cause` = `"risk_rejected:<reason_code>"`·`"rejected"`·`"not_sent"`·`"closed:<state>"`. 다음 시도는 1 → 2 → 3 → 5(새 버전 = 새 의도 id) → 6 → 7 → 8 → 9다. `retry_delay(n, s)` = `stops_retry_s`(`n < RETRY_BACKOFF_AFTER`), 그 뒤 `min(RETRY_MAX_S, stops_retry_s × 2 ** (n − RETRY_BACKOFF_AFTER + 1))` — 기본값으로 5, 5, 5, 10, 20, 40, 60, 60초.

`risk.protective_exit`는 제출 뒤가 아니라 **발동이 확정된 때**(4번의 2)에 쓴다(아키텍처 7.5절 6단계) — 발동의 기록이 선점의 취소 왕복에 묶이지 않게(e2e S17: 발동 이벤트 → 진입 주문 취소 → 매도).

### 10.6 닫기와 잔량

포지션 수량이 0이 되면(보호 청산이든 재량·수동 청산이든) 계획을 닫는다. `_sync_locked`와 시도의 1·7번이 한다: 계획이 `ACTIVE`·`EXITING`이면 **CLOSE 트랜잭션**, 커밋 뒤 감시 항목을 지운다. 부분 체결로 수량이 남으면 닫지 않는다 — 시도의 2번이 "진행 중인 것이 없는 `EXITING`"을 발견해 지연 뒤 재무장하고, 새 의도는 `requested_qty=None`이므로 S04가 그때의 매도 가능 수량을 쓴다.

### 10.7 계획의 생성과 동기화

`sync_position(symbol)` = 종목 락 + `_sync_locked(symbol, *, price_required=True)`. 멱등이다. **원장만 읽고 고친다** — 브로커를 부르지 않고(`ensure_*`도) 주문을 내지 않는다(안전 모드의 시작에서도 불린다). 시작 12단계의 "재무장"(아키텍처 7.7.1절)은 아래 4번의 표시와 13단계의 워커가 함께 이룬다:

1. `pos = await positions.get(symbol)`. 그 종목의 살아 있는 계획 중 `position_id`가 `pos`의 것과 다른 것(닫혔다 다시 열린 사이를 놓쳤다. `pos`가 없으면 전부)은 닫는다.
2. 행이 없거나 `pos.qty == 0`: 계획이 살아 있으면 닫는다(10.6절). 감시 항목과 `_unplanned`의 항목을 지우고 `None`.
3. `plan = await positions.plan(pos.position_id)`. 없으면 **생성**(아래). 지금 만들 수 없으면(오늘의 가격을 모른다) 감시 항목 없이 `None`을 돌려주고 끝.
4. 감시 항목을 계획·포지션·이력으로 만들거나 갱신한다(`position_id`가 같으면 원장에 없는 칸 — `below`·`above`·`high_water`·`pending`·관측가와 관측 시각·`retry_at`·`wake_at`·`last_cause`·알림 표시 — 은 그대로 둔다. 다르면 새 항목이다). `_unplanned`의 항목을 지운다. **에피소드가 열려 있고(`episode_of`) `w.wake_at`이 `None`이면 `w.wake_at = now`로 둔다** — 재시작한 뒤에는 이 종목을 깨울 이벤트가 오지 않을 수 있고, 에피소드 중에는 틱도 깨우지 않는다. 다음 패스의 시도가 이어 간다(`EXITING`이면 10.5절 2번이 `retry_delay`를 적용한 뒤 재무장하고, `ACTIVE`면 3번의 사전 조건부터 간다). `ACTIVE`이고 에피소드가 없고 `time_stop_date is None`인데 캘린더가 이제 답하면 LEVELS 트랜잭션으로 채운다.
5. 현재 계획을 돌려준다.

`sync_all()`: `positions.open_positions()`와 `positions.live_plans()`의 종목 합집합(정렬)에 `sync_position`. 반환값은 새로 만든 계획 수. **한 종목의 실패가 나머지를 막지 않는다**: 예외는 `ERROR`로 기록하고 `_back_off(symbol)`(10.1절) 뒤 다음 종목으로 간다. 다 돈 뒤 `StorageError`가 있었으면 첫 것을 올린다(시작 12단계가 이 호출을 다시 한다 — `ops.md` 9.2절). 그 밖의 예외는 올리지 않는다: 이상한 보유 하나가 시작을 되풀이해 실패시키면 다른 보유도 지켜지지 않는다.

**생성 규칙**. `d0 = trade_date_of(pos.opened_at or now)`, `ticks = watch.ticks_of(instrument)`.

| | 판단 계획(`PlanOrigin.DECISION`) | 기본 계획(`PlanOrigin.DEFAULT`) |
|---|---|---|
| 조건 | `pos.origin is AGENT`이고 진입 의도 `it`가 있고 `it.stop_loss_pct`가 있다 | 그 밖(외부 입양, 늦은 채택, 의도를 못 찾음) |
| `it` | `intents.open_intents(IntentFilter(symbol=…, purposes=(ENTRY,), states=(SUBMITTING, DONE)))` 중 `trade_date == d0`이고 `created_at ≤ pos.opened_at`인 것의 마지막 | — |
| `stop_price`, `stop_kind` | `levels.initial_stop_price(pos.avg_cost, it.stop_loss_pct, ticks)`, `INITIAL` | `levels.default_levels(base, stop_pct=s.stops_default_stop_pct, tp_pct=s.stops_default_tp_pct, ticks=ticks)`의 첫째, `INITIAL` |
| `tp_price` | `it.take_profit_pct`가 있으면 `levels.take_profit_price(…)`, 없으면 `None` | 위의 둘째 |
| `time_stop_date` | `levels.time_stop_date(d0, n, calendar.add_open_days)`, `n = it.max_hold_days`(`None`이면 `s.risk_max_hold_days`. 0은 당일 마감 전 청산이다) | `levels.time_stop_date(d0, s.risk_max_hold_days, …)` |
| `entry_cost_pct` | `intents.verdicts(it.intent_id)`의 `GATE` 판정의 `cost_pct` → 없으면 오른쪽 식 | `(await costs.round_trip_cost(symbol, Decimal(0), d)).round_trip_pct`(없으면 `None`) |
| `thesis_ko`, `invalidation_ko` | `it.rationale_ko`, `(await runs.item(it.decision_item_id)).invalidation_ko`(없으면 `None`) | `None`, `None` |

- **오늘의 가격** `p = await _today_price(symbol)`(`int | None`): 아래 둘 가운데 시각이 더 새로운 것, 둘 다 없으면 `None`. 브로커를 부르지 않는다.
  - `q = market.quote(symbol)`이 있고 `trade_date_of(q.received_at) == d` → `(q.received_at, q.price)`. 날짜를 꼭 본다: 시작 직후의 캐시에는 지난 거래일의 시세가 들어 있다(`marketdata.md` 4.2절).
  - `snap = await account.latest_snapshot()`이 있고 `trade_date_of(snap.broker_as_of) == d`이고 `h = snap.holding(symbol)`의 `eval_price`가 있다 → `(snap.broker_as_of, h.eval_price)`. 입양과 시작·장전 점검은 대사 바로 뒤라 대개 이 값이 있다.
- **기본 계획의 `base`**. 목적은 입양한 보유를 그 자리에서 던지지 않고 **지금부터** 기본 폭으로 지키는 것이다. 그래서 오늘의 가격을 모르면 만들지 않는다(평균단가로 만들면 10% 물린 보유는 개장 보호 시간이 끝나자마자 손절되고, 10% 오른 보유는 익절된다).
  - `p is None` → 만들지 않는다(예외는 마감 전 점검뿐이다: `price_required=False`면 `pos.avg_cost > 0`일 때 `base = pos.avg_cost` — 11절). `_unplanned`에 `need_price=True`, `retry_at = now + s.stops_poll_fallback_s`(주문 창 밖이면 `now + RECHECK_S`)로 적고, 새로 적을 때 `WARNING stops_plan_deferred`를 한 번 남긴다. 주문 창 안이면 종목 작업이 가격을 구해 온다(10.4절). 오래가면 알린다(10.12절).
  - `pos.avg_cost > 0`이고 `levels.default_levels(pos.avg_cost, …)`의 두 값이 `stop < p < tp`다 → `base = pos.avg_cost`.
  - 그 밖(이미 뚫려 있다, 평균단가가 0이다) → `base = Decimal(p)`.
- 새 계획의 `entry_cost_pct`가 있고 `s.stops_breakeven_arm_pct ≤ entry_cost_pct`면 `WARNING stops_breakeven_arm_below_cost`를 남긴다(무장 폭이 왕복 비용보다 좁다. 본전 손절은 가격이 본전 위로 올라온 뒤에야 걸린다 — 10.8절).
- `CalendarMissing`이면 `time_stop_date = None`(4번이 나중에 채운다). `high_water = None`, `plan_version = 1`, `state = ACTIVE`, `opened_at = updated_at = tx.now`.
- **OPEN 트랜잭션**(10.11절). 기본 계획이면 같은 트랜잭션에서 `notifier.enqueue(tx, NotificationDraft(kind="position.plan_updated", priority=3, dedupe_key=f"plan-default:{position_id}", text_html=…, event_id=<PlanUpdated의 id>))`(아키텍처 10.2절 "자동 부여 + 알림". 문구는 `html.escape`를 거친 한 줄: 종목, 손절가, 익절가, "계획 없는 보유").
- **평균단가가 바뀌어도 수준을 다시 계산하지 않는다**(계획을 만든 때의 평균단가로 고정). 진입 주문이 나눠 체결되면 차이는 틱 안팎이고, 추가 매수(`RISK_ALLOW_ADD`, 기본 꺼짐)로 평균단가가 내려가도 손절가를 내릴 수는 없다(불변식). 래칫과 조이기는 그때의 `pos.avg_cost`를 쓴다.

### 10.8 래칫과 조이기

**래칫** `_ratchet_locked(symbol)`: `t = watch.ratchet_target(w, s)`가 있으면 **LEVELS 트랜잭션**(이력 종류는 `t.kind`가 `BREAKEVEN`이면 `BREAKEVEN`, `TRAILING`이면 `TRAIL`. 패치 `PositionPlanPatch(stop_price=t.price, stop_kind=t.kind, high_water=w.high_water)`). `ratchet_target`:

1. `w.state is ACTIVE`이고 에피소드·`pending`이 없고 `w.high_water`와 `w.last_price`가 있다. 아니면 `None`.
2. **본전 후보의 조건**: `cost = w.entry_cost_pct`. 있으면 `be = levels.breakeven_stop_price(w.avg_cost, cost, w.ticks)`; `be > w.last_price − s.stops_min_tighten_ticks × w.ticks.size(w.last_price)`이면 `cost = None`으로 바꾼다(이번에는 본전 후보가 없다. 가격이 더 오르면 다음 패스가 다시 본다). 본전가는 매입가보다 왕복 비용만큼(모의에서 약 0.9%) 위라, 무장 폭이 그보다 좁거나 가격이 되밀렸을 때 그대로 걸면 손절가가 현재가 위에 놓여 다음 틱에 손해로 팔린다. 추적 후보에는 이 조건을 두지 않는다 — 고점에서 추적 폭만큼 내려왔다면 파는 것이 맞다.
3. `new = levels.ratchet(StopLevel(w.stop_price, w.stop_kind), avg_cost=w.avg_cost, high_water=w.high_water, entry_cost_pct=cost, arm_pct=s.stops_breakeven_arm_pct, activate_pct=s.stops_trail_activate_pct, trail_pct=s.stops_trail_pct, ticks=w.ticks)`.
4. `w.tp_price`가 있으면 가격을 `ticks.floor(Decimal(w.tp_price − 1))` 이하로 묶는다(손절가 < 익절가).
5. 가격이 `w.stop_price + s.stops_min_tighten_ticks × ticks.size(w.stop_price)` 이상일 때만 돌려준다.

골든(9절의 계획: 평균단가 72,100, 비용 1.1392, 손절 69,900, 고점 73,600): 현재가 73,200 이상이면 `(73,000, BREAKEVEN)`, 73,100이나 72,200이면 `None`. `stops_breakeven_arm_pct`가 0이든 0.5든 같다.

최소 변화폭은 쓰기 빈도를 묶는 장치다(틱마다 쓰지 않는다). `high_water`는 수준이 바뀔 때만 저장한다(재시작으로 잃는 것은 아직 손절가를 움직이지 못한 고점뿐이다).

**조이기** `tighten(position_id, new_stop_pct, source_key)`. 거절은 `TightenResult(applied=False, reason=<TightenReject>, stop_price=<현재 손절가 또는 None>)`:

1. `plan = await positions.plan(position_id)`. 없거나 `CLOSED` → `NO_PLAN`. 종목 락을 잡고 `plan`·`pos`·이력을 다시 읽는다.
2. 이력에 같은 `source_key`가 있다 → `DUPLICATE`.
3. `plan.state is not ACTIVE`, 에피소드가 열려 있다, 또는 `pos.position_id != position_id`·`pos.qty == 0` → `NO_PLAN`(청산 중인 계획은 조이지 않는다).
4. `r = watch.tighten_target(plan.stop_price, plan.tp_price, pos.avg_cost, new_stop_pct, last_price, s, ticks)`. `last_price`는 감시 항목의 값, 없으면 오늘의 가격(10.7절), 그것도 없으면 `None`:
   1. `raw = ticks.floor(avg_cost × (1 − new_stop_pct / 100))`. `raw ≤ stop_price` → `NOT_TIGHTER`.
   2. `cand = levels.tightened_stop_price(stop_price, avg_cost, new_stop_pct, min_ticks=s.stops_min_tighten_ticks, ticks=ticks)`. `None` → `BELOW_MIN_CHANGE`.
   3. 상한: `tp_price`가 있으면 `ticks.floor(Decimal(tp_price − 1))`, `last_price`를 알면 `ticks.floor(Decimal(last_price) − s.stops_min_tighten_ticks × ticks.size(last_price))`. `cand = min(cand, 상한들)`. 모델이 조이기로 사실상의 즉시 청산을 만들지 못하게 한다(청산은 `EXIT` 항목으로 해야 S07 등을 거친다).
   4. `cand < stop_price + s.stops_min_tighten_ticks × ticks.size(stop_price)` → `BELOW_MIN_CHANGE`. 아니면 `cand`.
5. **TIGHTEN 트랜잭션**: 이력 줄이 이미 있으면 `DUPLICATE`. 패치 `PositionPlanPatch(stop_price=cand, stop_kind=StopKind.TIGHTENED)`.
6. 커밋 뒤 감시 항목을 고친다(`stop_price`, `stop_kind`, `deep_price`, `below = 0`). `TightenResult(applied=True, stop_price=cand)`.

### 10.9 사각지대 폴링 (F20)

패스의 4번에서, 주문 창 안이고 계획이 `ACTIVE`인 감시 종목마다:

1. `now − (w.last_ws_at or w.watched_at) ≥ s.stops_stale_tick_s`이고 `now − (w.last_poll_at or w.watched_at) ≥ s.stops_poll_fallback_s`이고 `stops.poll:{symbol}`이 살아 있지 않으면 띄운다: `w.last_poll_at = now`; `q = await market.ensure_quote(symbol, max_age_s=s.stops_poll_fallback_s, priority=CallPriority.HIGH, deadline_at=now + timedelta(seconds=s.stops_poll_fallback_s))`; `observe(w, q.price, q.received_at, polled=True, …)`(참이면 `_dirty`·`_wake`). `MarketDataStale`은 `WARNING`만 남긴다(다음 주기에 다시).
2. `now − (w.last_seen_at or w.watched_at) ≥ s.stops_blind_alert_s`(WS도 폴링도 값을 주지 못했다)이고 `not w.blind_alerted`면 사각지대 알림(10.12절)을 내고 표시한다. 관측이 다시 오면 표시를 지운다.

WS 틱이 없어도 폴링이 값을 주는 동안은 보호가 유지된다(지연이 늘 뿐이다). 스트림 자체의 장애는 `broker.stream_state`가 알린다.

### 10.10 시간 손절

- **당일**(`time_stop_date == d`): 마감 전 점검(11절)이 `time_stop` 에피소드를 연다. 워커는 스스로 열지 않는다(`preclose_guard()`의 반환값이 그 의도를 담게 하려는 것이다). 점검이 사전 조건에 걸려 미룬 것만 워커가 이어 연다(11절).
- **연체**(`time_stop_date < d` — 전날의 점검을 놓쳤다): 워커가 종목 작업을 `kind="time_stop"`으로 띄운다. 보호 시간과 주문 창은 시도의 사전 조건이 지킨다.

### 10.11 트랜잭션과 계획 전이

전부 `db.write(fn)` 한 번이고 `durable`·`critical`이 아니다. `fn` 안에서는 저장소 메서드와 `events.append`·`notifier.enqueue`만 부르고, 메모리는 커밋 뒤에 고친다(`fn`은 다시 실행될 수 있다). 순서는 **이력 줄 → `cas_plan` → 이벤트**다. `add_plan_event`가 `False`면(이미 적용됐다) 나머지를 건너뛴다. `cas_plan`이 `False`면 사설 예외 `_PlanMoved`를 던져 트랜잭션을 되돌리고(이력 줄이 남지 않는다) `WARNING` 뒤 종목을 `_resync`에 넣는다 — 종목 락 안에서는 일어나지 않아야 하는 일이다. 건너뛰었거나 되돌렸으면 `w.wake_at = now + stops_retry_s`로 둔다(같은 일을 곧바로 되풀이하지 않는다).

| 이름 | 계획 전이(`PLAN_TRANSITIONS`) | 쓰는 것 | 이력의 `source_key` |
|---|---|---|---|
| OPEN | (없음) → `ACTIVE` v1 | `insert_plan`(거짓이면 끝) → 이력 `OPEN` → `PlanUpdated` → (기본 계획) 알림 | `{position_id}:open` |
| LEVELS | `ACTIVE` → `ACTIVE` | 이력 `BREAKEVEN`·`TRAIL` → `cas_plan(…, patch)` → `PlanUpdated`. 시간 손절일 보정은 이력 없이 `cas_plan`부터 | `{position_id}:ratchet:{price}` |
| TIGHTEN | `ACTIVE` → `ACTIVE` | 이력 `TIGHTEN` → `cas_plan(…, patch)` → `PlanUpdated` | 호출자의 키(`ids.tighten_source_key(item_id)`) |
| TRIGGER | — | 이력 `TRIGGER` → (`eod`가 아니면) `ProtectiveExit` | `{position_id}:trigger:{plan_version}:{kind}` |
| EXITING | `ACTIVE` → `EXITING` | `cas_plan` → `PlanUpdated` | — |
| REARM | `EXITING` → `ACTIVE` v+1 | 이력 `REARM`(`plan_version = v + 1`) → `cas_plan(…, bump_version=True)` → `PlanUpdated` | `{position_id}:rearm:{v + 1}` |
| CLOSE | `ACTIVE`·`EXITING` → `CLOSED` | 이력 `CLOSE` → `cas_plan` → `PlanUpdated` | `{position_id}:close` |
| ALERT | — | `ComponentStatusChanged`(10.12절) | — |

이력 줄(`PositionPlanEvent`)의 `stop_price_before`·`stop_price_after`·`stop_kind`·`tp_price_after`에는 그 변경의 앞뒤 값을 넣고(수준이 안 바뀌면 같은 값) `at = tx.now`다. `NewEvent`는 `symbol`, `subject=position_id`, `trade_date`를 채운다.

### 10.12 알림

| 알림 | 수단 | 조건 |
|---|---|---|
| 보호 청산 발동 | `risk.protective_exit`(카탈로그 규칙이 알린다) | 에피소드 시작 때 한 번(`eod` 제외) |
| 기본 계획 부여 | `NotifierPort.enqueue`(OPEN 트랜잭션) | 기본 계획 생성 때 한 번 |
| 사각지대 | `system.component_status`: `ComponentStatusChanged(component="stops", status=DEGRADED, detail=f"blind_spot:{symbol}:{초}s")`, `NewEvent(severity=WARNING, notify=True, symbol=…)` | 10.9절 2번. 종목·사건당 한 번 |
| 계획 없는 보유 | 같은 이벤트, `detail=f"no_plan:{symbol}:{초}s"`, `severity=ERROR`, `notify=True` | `_unplanned`에 있고, 지금 주문 창 안이고, `now − max(since, session.open + m) ≥ s.stops_blind_alert_s`. 종목당 한 번(`alerted`) |
| 청산 정체(F42) | 같은 이벤트, `detail=f"exit_stuck:{symbol}:{초}s:{last_cause}"`, `severity=ERROR`, `notify=True` | 에피소드가 열린 지 `EXIT_STUCK_ALERT_S`를 넘겼고 수량이 남았고 지금 주문 창 안이다. 에피소드당 한 번 |
| 복구 | 같은 이벤트, `status=OK`, `detail="recovered"`, `notify=True` | 알린 사건이 모두 풀렸을 때 한 번: 직전 패스에는 `blind_alerted`·`stuck_alerted`(`_watch`)나 `alerted`(`_unplanned`)가 하나라도 참이었고 이번 패스에는 하나도 없다(항목이 지워진 것도 풀린 것이다) |

### 10.13 순수 부분의 공개면 (`stops/watch.py`)

```python
RETRY_BACKOFF_AFTER: Final = 3        # 이 횟수까지는 stops_retry_s, 그 뒤 두 배씩
RETRY_MAX_S: Final = 60

@dataclass(slots=True)
class Watch: ...                      # 10.2절의 필드. 서비스만 만들고 고친다

class Episode(NamedTuple):
    kind: str                         # "stop_loss" | "take_profit" | "time_stop" | "eod"
    started_at: datetime
    failures: int

def ticks_of(instrument: Instrument | None) -> Ticks: ...       # market.ticks로 levels.Ticks를 만든다. None이면 주식 호가표(2.5절과 같은 근거).
                                                                # floor는 1원 미만을 1로 본다(floor_tick은 그때 ValueError다. 원가가 거의 0인 보유가 동기화를 깨지 않게)
def observe(w: Watch, price: int, at: datetime, *, polled: bool, now: datetime,
            session: SessionInstants | None, s: TraderSettings) -> bool: ...                       # 10.3절
def episode_of(plan: PositionPlan, events: Sequence[PositionPlanEvent]) -> Episode | None: ...     # 10.5절
def retry_delay(failures: int, s: TraderSettings) -> float: ...                                    # 10.5절 9번
def ratchet_target(w: Watch, s: TraderSettings) -> StopLevel | None: ...                           # 10.8절
def tighten_target(stop_price: int, tp_price: int | None, avg_cost: Decimal, new_stop_pct: Decimal,
                   last_price: int | None, s: TraderSettings, ticks: Ticks) -> int | TightenReject: ...   # 10.8절 4번
```

이 모듈은 I/O·시계·태스크가 없다(`core`, `stops.levels`, `market.ticks`만 import).

## 11. 마감 전 점검 (W3-12: `stops/preclose.py`, `ProtectiveStops.preclose_guard`)

`pre_close` 작업이 진입 의도·주문을 취소한 **뒤에** `preclose_guard()`를 부른다(`ops.md` 5.1절). 고르는 일은 순수 함수가, 실행은 10.5절의 기계가 한다.

```python
class EodReason(StrEnum):            # 모듈 안에서만 쓴다(저장되지 않는다)
    TIME_STOP = "time_stop"; FLATTEN = "flatten"; OVERNIGHT_CAP = "overnight_cap"

class EodTarget(NamedTuple):
    symbol: str; position_id: str; reason: EodReason

def select_targets(*, trade_date: date, positions: Sequence[Position], plans: Mapping[str, PositionPlan],
                   last_prices: Mapping[str, int], equity_krw: int | None, hold_overnight: bool,
                   flatten_dates: Collection[date], max_overnight_exposure_pct: Decimal) -> tuple[EodTarget, ...]: ...
```

`select_targets`(순수. `plans`의 키는 `position_id`. 계획이 없는 보유도 3·4번의 대상이다):

1. 대상에서 뺀다: `qty == 0`인 포지션, 계획이 `EXITING`인 포지션(이미 나가는 중 — 노출 합계에서도 뺀다).
2. **시간 손절**: 계획이 `ACTIVE`이고 `time_stop_date`가 있고 `time_stop_date ≤ trade_date`인 포지션 → `TIME_STOP`(종목 순).
3. **전량 청산**: `not hold_overnight` 또는 `trade_date in flatten_dates`면 남은 포지션 전부 → `FLATTEN`(종목 순). 여기서 끝.
4. **익일 노출 한도**: `equity_krw`가 `None`이거나 ≤ 0이면 이 단계를 건너뛴다(서비스가 `WARNING`을 남긴다). `cap = money.krw_from_pct(equity_krw, max_overnight_exposure_pct)`. 남은 포지션의 평가액 `v = qty × last_prices[symbol]`(가격을 모르면 `cost_basis_krw`), 평가 수익률 `r = money.pct_change(가격, avg_cost)`(가격을 모르거나 `avg_cost ≤ 0`이면 0). `(r 오름차순, v 내림차순, symbol)`로 정렬해 `Σv > cap`인 동안 앞에서부터 **통째로** → `OVERNIGHT_CAP`.

`preclose_guard()`:

1. `s`, `now`, `d`, `session`. 주문 창 밖이면 `()`(로그 `INFO`).
2. `held = await positions.open_positions()`, `plans = {p.position_id: p for p in await positions.live_plans()}`, `last_prices`(오늘의 가격(10.7절)이 있는 종목만), `eq = await account.latest_equity()`.
3. `targets = select_targets(…, equity_krw=eq.equity_krw if eq else None, hold_overnight=s.risk_hold_overnight, flatten_dates=s.risk_flatten_on_dates, max_overnight_exposure_pct=s.risk_max_overnight_exposure_pct)`.
4. 대상마다 함수 안에서 끝나는 `asyncio.TaskGroup`으로 동시에: 종목 락을 잡는다 → 계획이나 감시 항목이 없으면 `_sync_locked(symbol, price_required=False)`(곧 파는 종목이라 오늘의 가격을 기다리지 않는다 — 10.7절. 그래도 만들 수 없으면 `ERROR`를 남기고 건너뛴다) → 에피소드가 이미 열려 있으면 건너뛴다 → `w.pending = kind`(`TIME_STOP`이면 `"time_stop"`, 그 밖은 `"eod"`) → `_attempt_locked(symbol, kind)`의 반환값을 모은다. 대상 하나의 예외는 `ERROR`로 기록하고 나머지는 계속한다. 다 끝난 뒤 `StorageError`가 있었으면 첫 것을 다시 올린다(작업 단계가 실패로 남는다).
5. 대상 순서대로 모은 id(`None` 제외)의 튜플.

그 뒤의 재시도(미체결·부분 체결)는 워커가 `session.last_order_at − m`까지 이어 간다(10.5절). 그때까지 못 나간 에피소드는 다음 거래일 보호 시간 뒤에 계속된다. 마감 전 점검의 청산도 사전 조건(거래 상태, VI, 차단)을 그대로 따른다.

**사전 조건에 걸려 에피소드를 열지 못한 대상**은 `w.pending`에 종류가 남아 있어 워커가 `wake_at`에 같은 `kind`로 다시 시도한다(VI 보류 2분 때문에 그날의 청산을 놓치지 않게. 이렇게 늦게 나간 의도는 반환값에 없다). 그날 끝내 열지 못하면 거래일이 바뀔 때 `_refresh()`가 지운다: 시간 손절은 다음 거래일의 연체(10.10절)로 이어지고, 전량 청산과 노출 한도는 그날의 조건이므로 다음 `pre_close`가 다시 고른다.

## 12. 거래 상태 사유 목록과 자동 해제 조건 (W3-07 `control/trading_state.py`가 구현한다)

상태·추가 차단·해제 종류는 `transitions.REASON_RULES`와 아키텍처 3.4절이 정한다. 여기서는 **누가 어떤 조건으로 올리는가**와 **해제의 업무 조건**을 정한다. 올리는 쪽은 전부 `TradingStatePort.halt(reason)` 또는 `apply(trigger, reason, actor)`를 쓴다. 다른 영역이 올리는 사유는 그 문서(`execution.md`, `ops.md`)가 원본이고 이 표는 요약이다.

| 사유 | 상태 | 올리는 곳 — 조건 | 해제 |
|---|---|---|---|
| `operator` | `PAUSED` | 운영자 `trading.pause` | `trading.resume` |
| `startup` | `PAUSED` | 시작 13단계 첫머리의 `finalize_startup`(`ops.md` 6.1.7절) — 저장된 상태가 `RUNNING`인데 `TRADING_RESUME_AFTER_RESTART`가 거짓 | `trading.resume` |
| `fresh_ledger` | `PAUSED` | 거래 상태 서비스의 `load()` — 새 원장(I-6) | `trading.resume`. 설정이 허락하는 처음 상태가 `RUNNING`이고 시작 복구가 깨끗하면 `finalize_startup`이 대신 한다 |
| `market_not_open` | `PAUSED` | `market_open_check` — 시한까지 개장 증거 없음 | 자동(`OPEN_CONFIRMED`): 개장 증거가 생기면 직전 상태로 |
| `daily_loss` | `HALTED` | 대사 — `L = krw_from_pct(first.equity_krw, risk_daily_loss_limit_pct)`, `L > 0`이고 `first.equity_krw − equity_krw ≥ L`(`first` = 그날의 첫 평가 자산 점). 보조: B05·P9의 `halt_reason` | 자동(`NEXT_TRADING_DAY`) |
| `consecutive_losses` | `HALTED` | `RiskManager.after_reconcile` — 오늘 연속 손실 왕복 수 ≥ `risk_max_consec_losses`(8.3절). 보조: B07 | 자동(`NEXT_TRADING_DAY`) |
| `drawdown` | `HALTED` | 대사 — `pct_of(peak − equity_krw, peak) ≥ risk_max_drawdown_pct`. 보조: B06 | 없음: `trading.reset`(재개 절차는 18절 Q1) |
| `reconcile_mismatch` | `HALTED` | 대사 — 확인된(`reconcile_mismatch_confirmations`회 연속) 포지션 불일치가 한 실행에서 2종목 이상(F39) · 주문 대조 — 조회가 우리 주문을 보여 준다고 확인되지 않은 채 목록에 없는 주문을 닫아야 할 때(상세 `orders_not_visible`, `execution.md` 5.4절) · `finalize_startup` — 시작 복구가 깨끗하지 않은데 상태가 `RUNNING` | 없음: 차이를 해소한 뒤(`orders_not_visible`이면 HTS에서 그 주문을 확인한 뒤) `trading.reset` |
| `execution_fault` | `HALTED`(청산 차단) | 체결 수집·대사 — 주문 수량을 넘는 체결(F06) | 없음: `trading.reset` |
| `order_path_fault` | `HALTED`(청산·취소 차단) | 제출·취소 — 응답이 다른 동작을 말함 · 체결 수집·주문 대조 — 반대 방향 체결(F05) · 시작 복구 — 그 까닭으로 `UNKNOWN`인 주문이 남아 있음 | 없음: `trading.reset` |
| `broker_auth` | `HALTED`(전송 차단) | 거래 상태 서비스 — 치명적이고 래치된 `broker.auth_failed` 이벤트 | 없음: 자격을 고치고 `trading.reset` |
| `ledger_fault` | `HALTED`(전송 차단) | 저장소의 실패 알림(`db.set_fault_listener` → `note_ledger_fault`, `ops.md` 6.1.4절) — 핵심 원장 쓰기 실패(F49). 보조: 실행(주문 결과의 기록 실패, 시작 복구)·명령 디스패처·시작 5단계의 `halt` | 없음: `trading.reset` |
| `crash_loop` | `HALTED` | 시작 9단계 — 안전 모드로 시작(I-10: 300초 안에 5번) | 없음: `trading.reset` |
| `calendar_missing` | `HALTED` | `plan_day`·작업 가드·시작 — 그날의 캘린더 없음 | 자동(`CALENDAR_ROW`): `plan_day`가 행을 확인하면 |
| `operator_kill` | `KILLED` | 운영자 `trading.kill` | `trading.reset` 뒤 `trading.resume` |
| `account_mismatch` | `KILLED` | `AccountGuard` — 계좌 지문 불일치 | `trading.reset`(지문이 맞아야 받는다) 뒤 `trading.resume` |

**`NEXT_TRADING_DAY` 자동 해제의 조건**(전부 참일 때만. 실행은 `pre_market` 작업의 `auto_release` 단계 — `ops.md` 5.1절):

1. `rec.state is HALTED`이고 `transitions.auto_release_kind(frozenset(rec.reasons)) is AutoRelease.NEXT_TRADING_DAY`(사유가 `daily_loss`·`consecutive_losses`뿐).
2. `timeutil.trade_date_of(rec.changed_at) < d`(멈춘 날이 오늘보다 앞선 거래일. `pre_market`은 개장일에만 돈다).
3. 오늘의 `pre_market` 대사가 `CLEAN` 또는 `HEALED`로 끝났다.
4. 그러면 `apply(AUTO_RELEASE, None, "system:scheduler")` — 돌아갈 곳은 직전 상태(`RUNNING` 또는 `PAUSED`)다.

근거: 두 한도의 기준이 거래일과 함께 바뀐다 — 일일 손실의 기준 자산은 그날의 첫 평가 자산 점(3번의 대사가 만든다)이고 연속 손실은 그날 닫힌 왕복만 센다. 그래서 풀린 직후의 B05·B07은 다시 걸리지 않는다. 다른 사유가 하나라도 섞여 있으면 풀지 않는다.

**같은 날의 재정지**: 한도 판정은 수준 기준이다. 운영자가 같은 날 `trading.reset`으로 풀어도 조건이 그대로면 다음 대사나 다음 진입 판정이 다시 멈춘다(의도된 동작). 일일 손실은 `RISK_DAILY_LOSS_LIMIT_PCT`(런타임 설정)를 올리면 재개할 수 있다.

## 13. 실패 처리

| # | 실패 | 감지 | 대응 | 아키텍처 16절 |
|---|---|---|---|---|
| 1 | 규칙 함수의 예외 | `run_rule` | 그 규칙만 `REJECT(rule_error)`, 나머지는 계속. `evaluate`·`presubmit`은 예외를 내지 않는다 | — |
| 2 | 시세·호가가 없거나 낡음 | B12, B40, S09, P5 | 진입 거절. 청산은 게이트 통과 뒤 P5가 목적별로(보호·마감·수동 청산은 최근 값으로 진행) | F20 |
| 3 | 계좌 스냅샷 없음·낡음 | `account_age_s`, `AccountStale` | B04·P1 `account_stale`(가용 현금은 0으로 본다). 청산은 계속 | F11 |
| 4 | 비용 일정 없음 | `sv.cost is None` | B22·P7 `cost_schedule_missing`. 청산은 진행, 새 계획에는 본전 손절이 없다 | F24 |
| 5 | 캘린더 행 없음 | `CalendarMissing` | 뷰의 `session = None` → B03·S02·P3 `calendar_missing`. 보호 청산은 그날 판정·시도 없음, `time_stop_date`는 나중에 채움 | (`calendar_missing` 정지) |
| 6 | 시계 오차·디스크 부족·안전 모드 | `system_blocks()` | B04·P1 `system_not_ok`(진입만 막는다) | F14, F50 |
| 7 | 한도 이탈 | 8.4절 | `HALTED(reason)`, 진입 중단, 청산 계속 | F41 |
| 8 | 원장 쓰기 실패 | `StorageError`, `LedgerUnavailableError` | 리스크: 처리기 예외로 끝나고 다음 대사에서 다시. 보호 청산: 포트 메서드는 올리고, 종목 작업은 기록 뒤 `stops_retry_s` 뒤에 다시(메모리는 커밋 뒤에만 고치므로 어긋나지 않는다) | — |
| 9 | 보호 청산이 거절·미전송·미체결·부분 체결 | `propose`·`submit` 결과, 10.5절 2번 | `retry_delay` 뒤 재무장(새 버전, 새 의도). `EXIT_STUCK_ALERT_S`를 넘기면 긴급 알림. 체결될 때까지 되풀이 | F02, F37, F42 |
| 10 | 선점 취소가 시한 안에 확인되지 않음 | 시한 뒤에도 살아 있는 주문 | `reconciler.request(ORDERS)`, `stops_retry_s` 뒤 다시. 계획은 `ACTIVE`, 에피소드는 열린 채 | — |
| 11 | 보유 종목에 틱 없음 | 10.9절 | REST 폴링 평가, 값이 전혀 없으면 알림 | F20 |
| 12 | VI 보류·거래정지 | `SymbolStatus` | 진입 거절(B11·P4). 보호 청산은 풀릴 때까지 미루고 풀린 뒤 가격을 다시 확인. 마감 전 점검의 대상은 가격과 무관하게 풀린 뒤 이어 낸다(11절) | F21 |
| 13 | 거래 상태가 청산을 막음(`execution_fault` 등, `KILLED`) | `permits(purpose)` 거짓 | 기록만. 상태가 바뀌면 워커가 이어 간다 | F05, F06 |
| 14 | 계획 없는 보유(입양, 늦은 채택) | `position.updated`, `sync_all` | 기본 계획 + 알림. 기준은 평균단가, 이미 뚫려 있으면 오늘의 가격. 오늘의 가격을 모르면 만들지 않고 REST로 구하며, `stops_blind_alert_s`를 넘기면 알린다(10.7절) | F40 |
| 15 | 재시작 | — | 카운터·카나리·에피소드는 원장에서 다시 읽는다. `sync_all`(시작 12단계)이 감시를 만들고 열린 에피소드에 `wake_at`을 둔다. 워커(13단계)가 이벤트를 기다리지 않고 이어 간다: `EXITING`은 지연 한 번(`retry_delay`) 뒤 재무장, `ACTIVE`는 사전 조건부터(10.7절 4번). 발동 전의 `pending`·연속 틱 수는 잃는다(다음 틱이 다시 만든다) | — |
| 16 | 워커 태스크가 죽음 | Supervisor | 백오프 재시작, 포기하면 `DOWN` 알림(`ops.md` 3.4.3절) | — |
| 17 | `on_tick` 안의 예외 | `try/except Exception` | `ERROR` 로그 후 삼킨다(시세 경로를 끊지 않는다) | — |
| 18 | 스냅샷 없는 `run_id` | `runs.snapshot(...) is None` | `regime`·`run_entries_allowed = None`(B02 통과, B09 `regime_unknown`), `atr_pct = None` | — |
| 19 | 승인 대기 중 나빠진 시스템 건강(다른 종목의 `UNKNOWN` 주문, 차단성 차이, 스트림 단절 등) | P1의 `system_health` | 진입만 `REJECT`, 의도 `RISK_REJECTED`. 청산은 그대로 나간다 | F11, F14 |
| 20 | 계획 동기화에서 한 종목의 뜻밖의 예외 | `sync_all`·종목 작업의 `except` | 그 종목만 `ERROR` 뒤 `stops_retry_s`마다 다시, 나머지는 계속 지킨다. 계획이 없는 채로 오래가면 14행의 알림 | — |

## 14. 테스트 계획

공통: 조리법과 도구는 `testing.md`(P 순수 / M·V 가상 시계). `tests/` 아래에는 도우미 모듈을 두지 못하므로 빌더가 없는 모델(`SymbolView`, `RiskCounters`, `CostEstimate` 등)은 테스트 파일 안의 지역 함수가 생성자로 만든다(가정 A-TS-2). 규칙 테스트는 "통과하는 기준 뷰"(G1의 값으로 만든 `a_risk_view(...)`)에서 **한 가지만** 바꿔 그 원인이 나오는지 본다.

### 14.1 W2-18 (`tests/unit/risk/`, 전부 조리법 P)

| 파일 | 테스트 — 단언 |
|---|---|
| `test_pricing.py` | `test_tick_fns_band_crossing` — 2.5절 경계 예 3개 · `test_unknown_instrument_uses_stock_ticks` · `test_touch_selection` — 2.6절 표의 다섯 줄 · `test_entry_limit_golden` — G1·G2·G3 · `test_exit_limit_golden` — G1·G3, `bid = 50,100` → 49,800, 하한가가 바닥 · `test_price_policy_fill` — 3.5절 네 줄 · `test_band_cause_order` · `test_drift_bps_golden` — G1의 네 값 · `test_limits_of_ignores_other_day` |
| `test_sizing.py` | `test_size_entry_golden` — G1의 후보 전부, `half` → 104·`WEIGHT` · `test_binding_tie_order` — G1에서 `EXPOSURE`와 `ORDER`가 693으로 같을 때 `EXPOSURE` · `test_canary_caps_to_one` · `test_unknown_adv_is_zero` · `test_negative_candidates_clamp` · `test_fit_cash_is_maximal` — 표의 입력마다 `buy_cost_krw(q) ≤ 가용 < buy_cost_krw(q + 1)` · `test_exit_qty` |
| `test_verdict.py` | `test_assemble_decision_and_reason_code` — 거절·축소·통과, 첫 줄 규칙 · `test_assemble_requires_every_rule` — 빠지거나 모르는 id는 `ContractError` · `test_reject_clears_qty_and_policy` · `test_halt_reason_priority` · `test_formatters` — 2.3절의 예 · `test_note_truncated_to_short_text` · `test_cause_of` · `test_verdict_json_roundtrip` — `model_dump(mode="json")` → `model_validate` |
| `test_rules_sell.py` | `test_ten_rules_always_present` · `test_each_cause` — 4절 표의 원인마다 한 경우(`decision`, `reason_code`, `cause_of`) · `test_stale_quote_passes_gate` · `test_s06_matrix` — 청산 목적 네 가지 × 살아 있는 주문(없음, 진입, 재량, 보호, 마감, 수동) × 다른 열린 의도(없음, 진입, 재량, 보호, 마감, 수동). 의도 id는 `core.ids`의 함수로 만든다(`MUST_GO_ID_PREFIXES`가 id의 식과 어긋나면 여기서 깨진다) · `test_reduce_sets_sellable_binding` · `test_requested_qty_binding` · `test_exit_verdict_has_no_entry_fields` · `test_rule_error_is_isolated` — 술어 하나를 예외로 바꿔도 나머지 9줄이 평가된다 |
| `test_presubmit.py` | `test_nine_rules_always_present` · `test_each_cause` — 5절 두 표의 원인마다 · `test_chain_step_skips_valid_until` · `test_entry_drift_golden` — G1의 통과 2개·거절 2개 · `test_exit_never_rejected_for_drift` · `test_must_go_uses_stale_quote`와 `test_discretionary_rejects_stale` · `test_entry_rechecks_system_health` — `system_health`의 여섯 원인마다 진입은 그 코드로 거절되고(다른 종목의 `UNKNOWN` 주문 하나 포함) 같은 뷰에서 청산은 통과한다 · `test_buy_uses_signed_headroom` — 5절 "P7의 현금" 표의 세 줄 · `test_cash_reduce_respects_min_order` · `test_qty_never_increases` · `test_policy_keeps_style_and_lifetimes` |

### 14.2 W3-06 (`tests/unit/risk/`)

| 파일 | 조리법 | 테스트 — 단언 |
|---|---|---|
| `test_rules_buy.py` | P | `test_28_rules_always_present_in_order` · `test_baseline_view_approves_golden` — G1: `qty 104`, `WEIGHT`, 지정가 72,100, `est_cost_krw 7,524,645`, `cost_pct 1.1392` · `test_each_cause` — 6.2절 표의 원인마다 · `test_b03_opens_exactly_at_window_start` — 창이 열리는 바로 그 시각에 통과, 1초 전은 `before_entry_window`, `entry_cutoff − m`은 `after_entry_cutoff` · `test_no_short_circuit` — 세 규칙을 동시에 어기면 세 줄 모두 `REJECT`, `reason_code`는 순서상 첫째 · `test_stop_clamp_feeds_sizing` — 조인 손절이 B21·B30에 쓰이고 판정의 `stop_loss_pct`가 조인 값 · `test_cash_reduce_gives_approve_reduced` · `test_approval_modes` · `test_halt_reasons` — B05·B06·B07 각각 · `test_canary_effects` — 1주, 포지션 1, 주문 4, 최소 금액 면제 · `test_canary_active_table` — 6.4절 표 |
| `test_counters.py` | P | `test_entries_today_states` — 상태·결과별 포함 여부 · `test_entry_orders_counts_resends_and_unclaimed` · `test_round_trip_closes_on_zero` · `test_partial_exit_keeps_trip_open` · `test_overnight_position_closed_today` · `test_adj_fill_added_to_trip` · `test_consecutive_losses_breaks_on_non_loss` · `test_stopped_out_requires_protective_and_loss` · `test_turnover_is_buy_side` · `test_day_pnl_needs_today_point` |
| `test_manager.py` | V(`open_db` + 실제 저장소) | `test_build_view_fields` — 원장에 넣은 값이 8.2절 표대로 · `test_build_view_does_not_call_broker` — `PortSpy(MarketDataPort)`의 `ensure_*` 호출 0건 · `test_cash_headroom_keeps_sign` — 음수가 그대로 실리고 `available_cash_krw`는 0, `cash_headroom()` 호출은 한 번 · `test_account_stale_gives_zero_cash` — 둘 다 0 · `test_exposure_counts_position_opened_after_equity_point` — 마지막 평가 자산 점 뒤에 연 포지션이 곧바로 노출에 든다(시세가 있으면 시세로, 없으면 `cost_basis_krw`로) · `test_run_snapshot_feeds_regime_and_atr` · `test_missing_calendar_gives_closed_day` · `test_bind_and_subscribe_contract` — 순서·중복의 `ContractError` · `test_evaluate_dispatches_by_purpose` · `test_evaluate_never_raises` · `test_consecutive_losses_halts_once` — 이벤트 1건, `halt` 1회, 사유가 이미 있으면 0건 · `test_canary_promotes_after_confirmed_round_trip` — kv·이벤트·`intent_ids` · `test_canary_not_promoted_by_orders_scope_or_blocking_diff` · `test_canary_promotion_idempotent` · `test_canary_record_follows_settings` · `test_reconcile_event_triggers_check` — `DirectBus`로 `reconcile.finished` 발행 |

### 14.3 W3-12 (`tests/unit/stops/`)

서비스 테스트는 실제 `Supervisor(clock, rng)`(W1-03)와 `DirectBus`를 쓰고 워커를 `supervisor.spawn("stops.worker", stops.run)`으로 띄운다. 틱은 `stops.on_tick(a_quote(...))`로 넣는다.

| 파일 | 조리법 | 테스트 — 단언 |
|---|---|---|
| `test_watch.py` | P | `test_confirm_ticks` — 연속 2틱에서만, 회복 틱이 수를 지운다 · `test_deep_breach_is_immediate` · `test_open_guard_allows_only_deep` · `test_take_profit_confirm` · `test_polled_observation_confirms_once` · `test_outside_order_window_ignored` · `test_no_trigger_during_episode` · `test_episode_of` — 이력별 열림·종류·실패 횟수 · `test_retry_delay` — 5, 5, 5, 10, 20, 40, 60, 60 · `test_ratchet_target_golden` — 9절의 값: 고점 74,300 → `(73,000, BREAKEVEN)`, 75,000 → `(73,100, TRAILING)`, 최소 변화폭 미만·에피소드 중은 `None`, 익절가 아래로 묶임(현재가는 고점과 같게 둔다) · `test_breakeven_not_above_market` — 10.8절 끝의 골든(무장 폭 0과 0.5에서도), 현재가가 되밀려도 추적 후보는 그대로 · `test_tighten_target` — `NOT_TIGHTER`·`BELOW_MIN_CHANGE`·74,800·현재가 상한 · `test_ticks_of_unknown_instrument` · `test_ticks_floor_below_one_won` |
| `test_preclose.py` | P | `test_time_stop_due_and_overdue` · `test_flatten_when_no_overnight_or_listed_date` · `test_overnight_cap_lowest_return_first` — 동률은 큰 금액, 종목 순 · `test_exiting_positions_excluded` · `test_unknown_equity_skips_cap` · `test_unknown_price_uses_cost_basis` |
| `test_service_plans.py` | V(`open_db`) | `test_decision_plan_from_entry_intent` — 골든 69,900 / 76,800, `entry_cost_pct`는 게이트 판정의 값 · `test_default_plan_and_notice` — `RecordingNotifier`에 1건, 재호출은 0건 · `test_default_plan_rebased_when_breached` — 10% 물린 보유와 10% 오른 보유 둘 다 기준이 오늘의 가격이고, 보호 시간이 지난 뒤 같은 가격의 틱으로는 발동하지 않는다 · `test_default_plan_waits_for_todays_price` — 가격이 없으면 계획도 감시 항목도 없고, 워커가 `ensure_quote`를 불러 값이 오면 계획이 생긴다 · `test_default_plan_ignores_stale_quote` — 지난 거래일의 캐시 시세와 스냅샷은 쓰지 않는다 · `test_no_plan_alert_once` — 주문 창에서 `stops_blind_alert_s` 뒤 `ERROR` 1건, 계획이 생기면 복구 1건 · `test_sync_reads_ledger_only` — `sync_position`·`sync_all`에서 `PortSpy`의 `ensure_*`·`propose`·`submit`·`cancel` 호출 0건 · `test_sync_all_isolates_symbol_failure` — 한 종목의 예외 뒤에도 나머지에 계획이 생기고, `StorageError`만 끝에 올라온다 · `test_sync_closes_plan_on_zero_qty` · `test_sync_closes_stale_plan_after_reopen` · `test_sync_all_counts_created` · `test_ratchet_writes_once_per_level` — 이력 `BREAKEVEN` → `TRAIL`, 같은 수준은 다시 쓰지 않는다 · `test_tighten_applies_then_duplicate` — 같은 키는 `DUPLICATE`, 에피소드 중에는 `NO_PLAN` · `test_stop_never_moves_down` — 모든 이력에서 `stop_price_after ≥ stop_price_before` |
| `test_service_exit.py` | V(`open_db`, `PortSpy`로 `IntentSink`·`OrderExecutionPort`·`MarketDataPort`·`ReconcilerPort`·`TradingStatePort`) | `test_trigger_emits_event_before_preempt` — 이벤트 시각 = 틱 시각, 호출 순서 `cancel` → `propose` → `submit` · `test_intent_id_and_draft_fields` · `test_work_does_not_block_other_symbols` — 한 종목이 선점 확인을 기다리는 동안 다른 종목의 발동 이벤트가 그 틱의 시각에 기록된다 · `test_not_permitted_records_only` · `test_vi_defers_until_release_and_rechecks_price` · `test_manual_exit_in_flight_waits` · `test_preempt_timeout_requests_orders_reconcile` · `test_blocked_resubmits_same_intent` · `test_rejected_rearms_with_new_version` — 새 `intent_id`, `risk.protective_exit`는 1건뿐 · `test_partial_fill_rearms_for_remainder` · `test_full_fill_closes_plan` · `test_backoff_after_three_failures` · `test_paper_mode_single_shadowed` · `test_restart_resumes_open_episode` — 서비스를 새로 만들어 `sync_all()`을 부르고 워커만 띄운다(**버스 이벤트도 틱도 넣지 않는다**). 계획이 `EXITING`이면 `stops_retry_s` 뒤에, `ACTIVE`이고 이력의 마지막 줄이 `REARM`이면 곧바로 의도가 제안된다 · `test_exit_without_cached_price_fetches_quote` — 캐시에 시세가 없는 채로 이어 가는 에피소드: `ensure_quote` 1건, 예정된 다음 시도가 나간다 · `test_symbol_unblock_resumes_at_once` — `ALL` 차단에 막힌 에피소드가 `risk.symbol_block_changed`의 시각에 이어진다 · `test_blind_spot_polls_and_alerts` — 30초 뒤 폴링, 값이 없으면 60초에 알림 1건, 복구 1건 · `test_stuck_alert_once` · `test_preclose_guard_returns_created_ids` — `time_stop`은 `int:stop:…`, 그 밖은 `int:eod:…` · `test_preclose_deferred_by_vi_retries` — VI 보류 중인 대상은 반환값에 없고, 풀리는 시각에 워커가 같은 종류로 낸다. 못 내고 날이 바뀌면 지워진다 · `test_overdue_time_stop_by_worker` · `test_work_error_backs_off` — 원장 실패 뒤 `stops_retry_s` 안에는 다시 띄우지 않는다 · `test_tick_listener_never_raises` |

## 15. 패키지 표

| 패키지 | 파일(부록 A와 같다) | 핵심 | 규모(생산 코드) · 분할 | 같은 웨이브에서 필요한 것 | 수용 확인(브로커·LLM·Telegram 없이) |
|---|---|---|---|---|---|
| W2-18 | `risk/sizing.py`, `risk/pricing.py`, `risk/rules_sell.py`, `risk/presubmit.py` | 예(주문 수량·가격, 리스크 한도) | 약 1,000줄: `sizing.py` 150, `pricing.py` 220, `rules_sell.py` 380(공용 기반 170 + 규칙 210), `presubmit.py` 250. 나누면 ① `sizing.py` + `pricing.py` ② `rules_sell.py` + `presubmit.py`(②는 ①의 3.1·3.3절 이름만 쓴다) | 없음(`market/ticks.py`는 W1-05) | `pytest tests/unit/risk/test_pricing.py tests/unit/risk/test_sizing.py tests/unit/risk/test_verdict.py tests/unit/risk/test_rules_sell.py tests/unit/risk/test_presubmit.py` 통과 · G1~G4 일치 · 어떤 입력에도 판정의 규칙 줄 수가 10 / 9 · 매수 재검사가 부호 있는 여유로 계산한다(5절 "P7의 현금" 표의 세 줄) · 승인을 기다리는 동안 다른 종목의 주문이 `UNKNOWN`이 되면 진입은 재검사에서 거절되고 청산은 통과한다 · 수동 청산이 진입·재량 주문과 의도 때문에 거절되지 않는다(`test_s06_matrix`) · `scripts/check.sh risk` 통과(`ruff`, `mypy --strict`, 가드. `market.ticks`를 import하는 것은 `pricing.py`뿐) |
| W3-06 | `risk/manager.py`, `risk/rules_buy.py`, `risk/counters.py` | 예(진입 한도, 거래 정지, 카나리) | 약 900줄: `rules_buy.py` 430, `counters.py` 200, `manager.py` 270. 나누면 `rules_buy.py` / 나머지 | 포트로만: `PortfolioPort`(W3-05), `MarketDataPort`(W3-04), `TradingStatePort`와 `SystemGuard.entry_blocks`(W3-07). 테스트는 `PortSpy`와 클로저로 대신한다 | `pytest tests/unit/risk/test_rules_buy.py tests/unit/risk/test_counters.py tests/unit/risk/test_manager.py` 통과 · 기준 뷰에서 G1 판정 · 규칙 줄 수 28 · 진입 창이 열리는 바로 그 시각의 초안이 B03을 통과 · `build_view`가 `ensure_quote`·`ensure_book`·브로커를 부르지 않고, 현금 여유의 부호를 지키며, 마지막 평가 자산 점 뒤에 연 포지션을 노출에 센다 · 카나리 승격이 한 번만 · `scripts/check.sh risk` 통과 |
| W3-12 | `stops/service.py`, `stops/preclose.py`, `stops/watch.py` | 예(포지션 보호, 매도 주문 생성) | 약 1,100줄: `service.py` 760, `watch.py` 240, `preclose.py` 100. 나누면 ① `watch.py` + `preclose.py`(순수) ② `service.py`(부록 A와 같다) | 포트로만: `IntentSink`·`OrderExecutionPort`(W3-09, 취소는 W3-10), `ReconcilerPort`(W3-05), `MarketDataPort`(W3-04), `TradingStatePort`(W3-07). 리스크(W3-06)는 `propose` 뒤에 있어 직접 만나지 않는다. 테스트는 `PortSpy` | `scripts/check.sh stops` 통과(W2-17의 `test_levels.py` 포함) · 발동 이벤트가 틱과 같은 가상 시각 · 한 종목의 선점 대기가 다른 종목의 발동을 늦추지 않음 · 계획 이력의 `source_key`가 유일하고 손절가가 내려가는 이력이 없음 · 재시작 뒤 열린 에피소드가 버스 이벤트와 틱 없이 이어짐 · 입양한 보유(10% 손실, 10% 이익)를 곧바로 팔지 않고, 오늘의 가격을 모르면 계획 없이 알림 · 본전 손절이 현재가 위에 놓이지 않음 · `ALL` 차단이 풀리면 곧바로 이어짐 · VI로 미룬 마감 전 대상이 그날 다시 나감 · `stops`가 `risk`·`execution`·`portfolio`를 import하지 않음 |

## 16. 알려진 한계

열린 계약 변경 요청은 없다. 수락된 것은 core와 아키텍처에 있고 본문이 그대로 쓴다. 거절된 하나(낙폭의 고점을 다시 잡는 기능)는 L1이다.

| # | 한계 | 까닭과 다루는 법 |
|---|---|---|
| L1 | 낙폭 정지(B06, 사유 `drawdown`)는 전 기간 최고 평가액에 대한 **수준 조건**이다. `trading.reset`으로 풀어도 평가액이 회복되지 않았으면 다음 대사나 진입 판정이 다시 멈춘다 | `AccountRepo.peak_equity_krw()`에는 기간 인자가 없고 고점을 다시 잡는 기능은 두지 않는다. 재개 절차는 18절 Q1 하나다 |
| L2 | 오늘의 가격을 모르는 입양 보유에는 보호 계획이 없다. 그동안 그 종목에는 손절도 익절도 없다 | 틀린 기준으로 곧바로 팔아 버리는 것보다 낫다(10.7절). 주문 창 안에서는 워커가 `STOPS_POLL_FALLBACK_S`마다 가격을 구하고, `STOPS_BLIND_ALERT_S`를 넘기면 `ERROR` 알림이 간다(10.12절) |
| L3 | 안전 모드나 계좌 불일치로 뜬 시작에는 보호 청산 워커가 없다 | 그런 시작은 브로커를 부르지 않는다(I-10). 계획과 에피소드는 원장에 남고 다음 정상 시작이 이어 간다. 그동안의 청산은 운영자가 HTS에서 한다 |
| L4 | S06은 다른 열린 의도의 목적을 `intent_id`의 앞부분으로 읽는다(4절 `MUST_GO_ID_PREFIXES`) | `SymbolView.open_intent_ids`에는 id만 있다. id의 식은 `core/ids.py`가 정하고, 바뀌면 `test_s06_matrix`가 깨진다 |

## 17. 다른 영역에 대한 가정

| id | 문서 · 패키지 | 가정 |
|---|---|---|
| A-EX-1 | `execution.md` · W3-09 | `propose`·`submit`이 판정을 4.1·4.3·4.5절대로 쓴다: `verdict.approved`, `qty`, `price_policy`, 매수 예약 = `est_cost_krw`, `requires_approval`, 커밋 뒤 `halt_reason` → `trading.halt`. 재검사 거절은 종결(`RISK_REJECTED` 또는 사슬 종료). 브로커에서 값을 받아 오는 것은 실행이다: `propose`는 새 진입 초안의 시세와 호가를 게이트 전에, `submit`은 재검사 전에 (진입이면) 계좌, 시세, (매수면) 호가를 확보한다. 확보에 실패해도 판정까지 오고, `build_view`는 그 뒤에 부른다 |
| A-EX-2 | `execution.md` · W3-09, W3-10 | `submit`의 `BLOCKED`는 의도를 `APPROVED`로 남기고 만료는 `expire_due`가 정리한다. `orders.cancel(order_id, CancelReason.PREEMPT)`는 확인까지 기다리며 호출자가 취소돼도 끝까지 간다. 돌아온 뒤의 `live_orders(symbol)`는 그 결과를 반영하고 종목당 최대 하나다 |
| A-EX-3 | `execution.md` · W2-17, W3-05, W3-10 | 닫힌 포지션 행이 `qty == 0`으로 남고 `position_id`·`origin`·`opened_at`을 유지한다. `updated_at`은 원장 변경에만 바뀐다. `position.updated`·`order.updated`·`intent.updated`의 `NewEvent.symbol`이 채워진다. `Fill.realized_pnl_krw`는 매도 체결과 매도 주문 `ADJ`의 순 실현손익이다 |
| A-EX-4 | `execution.md` · W3-05 | 대사가 계좌를 찢어지지 않게 읽은 실행마다(보유와 예수금이 같은 때의 값일 때만, `execution.md` 7.1·7.3절) 평가 자산의 점을 쓰고, 일일 손실·낙폭의 `risk.limit_breached`와 정지를 맡고, 대사마다 `reconcile.finished`를 낸다. `AccountPoller`가 7.1절의 `PortfolioPort`다: `cash_headroom()`은 모든 예약과 완충분을 뺀 **부호 있는** 값이고(0에서 자르지 않는다. 식은 3.2절) 스냅샷이 한 번도 없을 때만 `AccountStale`이다. `sellable_qty`는 살아 있는 매도 잔량을 뺀 값이다. 저장된 스냅샷의 `Holding.eval_price`는 그 조회 때의 현재가이고 `broker_as_of`가 그 시각이다 |
| A-EX-5 | `execution.md` · W2-17 | `stops/levels.py`가 3.3절의 시그니처와 9절의 식이다 |
| A-OPS-1 | `ops.md` 8.2·9.2절 · W4-01, W4-02 | 조립은 생성과 `risk.bind(portfolio=…)`(AccountPoller 생성 뒤)까지다. `risk.subscribe(bus)`와 `stops.subscribe(bus)`는 조립이 아니라 **시작 6단계**에 도는 루프 안에서 한 번씩 부른다(`AppOps.subscribe_bus`. 버스가 그때 소비 태스크를 만든다). 루프는 `LoopSpec("stops.worker", stops.run, stage=13, needs_broker=True)`이고, 거래 상태의 확정(`finalize_startup`) 뒤에 뜬다. 설정 제공자는 유효 설정을 돌려주는 호출체다 |
| A-OPS-2 | `ops.md` · W4-02, W3-18 | 시작 12단계(안전 모드에서도. 계좌 불일치면 건너뛴다)와 `pre_market`(대사와 자동 해제 뒤)에서 `stops.sync_all()`, `pre_close`에서 진입 의도·주문 취소 뒤 `stops.preclose_guard()`를 부른다. `sync_all()`이 예외를 내면 12단계가 그 호출을 다시 한다. 열린 에피소드를 이어 가는 것은 그 뒤에 뜨는 `stops.worker`다 |
| A-OPS-3 | `ops.md` · W3-07 | `SystemGuard.entry_blocks() -> tuple[str, ...]`(동기)를 `system_blocks`로 넘긴다 |
| A-OPS-4 | `ops.md` · W3-07 | 자동 해제가 12절의 네 조건으로 실행된다. `trading.state_changed`가 상태 변경마다 나온다 |
| A-OPS-5 | `ops.md` · W3-07, W1-03 | `TradingStatePort.halt(reason)`은 그 사유가 이미 있으면 아무것도 바꾸지 않는다. `Supervisor.launch(name, coro)`·`is_alive(name)`이 3.3절대로다. `stops.worker`가 포기하면 `DOWN` 알림이 나간다 |
| A-AG-1 | `agent.md` · W2-20 | 초안이 6.2절의 모양이다: 진입은 `requested_qty=None`과 `size_bucket`·`conviction`·`stop_loss_pct`·`take_profit_pct`·`expected_move_pct`·`ref_price`, 청산은 `position_id`와 (절반이면) `requested_qty` |
| A-AG-2 | `agent.md` · W3-14 | `propose` 전에 그 실행의 스냅샷(`ids.snapshot_id(run_id)`)이 저장돼 있고 `context.entries_allowed`, `context.market.regime`, 행의 `features.atr_pct`·`adv20_krw`를 담는다 |
| A-MD-1 | `marketdata.md` · W1-05 | `market/ticks.py`: `tick_size(price: int, market: Market, instrument_class: InstrumentClass) -> int`, `round_to_tick(value: int \| Decimal, market, instrument_class, *, mode: Rounding) -> int`(`FLOOR`·`CEIL`, 가격대 경계를 올바로 넘는다), 같은 일을 하는 `floor_tick`·`ceil_tick`. 1원 미만에 `floor_tick`은 `ValueError`, `ceil_tick`은 1원을 준다. 이 이름을 쓰는 곳은 `risk/pricing.py`의 `tick_fns`와 `stops/watch.py`의 `ticks_of`뿐이다 |
| A-MD-2 | `marketdata.md` · W1-05 | `CostPort.round_trip_cost`가 `CostEstimate` 주석의 식(`2 × risk_slippage_est_bps` 포함)으로 `round_trip_pct`를 주고, 그 환경·종목군의 행이 없으면 `None`을 준다 |
| A-MD-3 | `marketdata.md` · W3-04 | 유니버스 종목의 `Instrument`가 그날(`as_of == d`)의 `prev_close`·`upper_limit`·`lower_limit`을 담는다. 감시 종목에는 `status(symbol)`이 `None`이 아니다. `reference.watchlist()`의 행이 `trade_date`·`role`·`adv_krw`를 담는다 |
| A-MD-4 | `marketdata.md` · W3-04 | 틱 청취자가 감시 종목(보유 포함)의 체결 틱마다 동기로 불린다(`Quote.source`로 WS·REST를 구분). 포지션이 생기거나 없어지면 시세 서비스가 감시 계획을 스스로 다시 맞춘다. `ensure_quote`는 캐시가 신선하면 그대로, 아니면 REST 1회이고 실패는 `MarketDataStale` 하나다. 시작 직후의 캐시에는 지난 거래일의 시세가 원래의 `received_at`으로 들어 있다. VI·정지 변화마다 `market.symbol_status`가 나온다 |
| A-ST-1 | `storage.md` · W2-12, W2-13, W1-02 | `plan_events(position_id)`는 넣은 순서다. `positions.all()`은 닫힌 행(`qty == 0`)도 돌려준다. `open_intents(flt)`는 `flt`의 조건을 모두 건다(`symbol`·`purposes`·`states`·`trade_date`). 버스는 처리기 예외를 기록하고 삼킨다(6.2절) |
| A-TS-1 | `testing.md` · W1-04, W1-06, W1-10 | `@virtual`, `open_db`, `make_settings`, `kst`·`D0`·`SYM_A`, `PortSpy`, `DirectBus`, `RecordingEvents`, `RecordingNotifier`, `SpyDatabase`, `rng`(`SeqRng`), 빌더 `a_risk_view`·`an_intent_draft`·`an_intent`·`a_verdict`·`an_order`·`a_fill`·`a_position`·`a_plan`·`a_quote`·`a_book`·`an_instrument`·`a_session`·`a_symbol_status`·`a_symbol_block`·`a_trading_state`·`a_reconcile_run`·`a_reconcile_diff`·`an_account_snapshot`·`a_holding`·`a_cycle_context`·`a_decision_item`·`an_event_record`. `a_risk_view`의 두 현금은 한 값에서 나온다: 하나만 주면 다른 하나가 따라오고, 둘 다 주지 않으면 자산 − 노출 − 예약이다(완충분은 빼지 않는다. 음수는 `cash_headroom_krw`에만 남는다) |
| A-TS-2 | `testing.md` · W1-06 | `SymbolView`·`RiskCounters`·`CostEstimate`·`EquityPoint`·`ContextSnapshot`·`PositionPlanEvent`의 빌더는 없다(파일 안 지역 함수로 만든다). 생기면 그것을 쓴다 |
| A-TS-3 | `testing.md` · W5 | S17·S14·S03의 단언이 10.5·10.9절의 순서(발동 이벤트 → 선점 → 매도, VI 해제 뒤 발동, 폴링 경로의 청산)와 맞는다 |
| A-NT-1 | `notify_reporting.md` · W2-10, W2-11 | 카탈로그 규칙이 `risk.protective_exit`·`risk.limit_breached`·`trading.canary_promoted`를 알리고, `notify=True`인 `system.component_status`(`component="stops"`)를 `summary_ko`로 알린다. `kind="position.plan_updated"`인 직접 `enqueue`를 그대로 보낸다 |
| A-API-1 | `api.md` · W3-20 | kv `risk/canary`를 8.3절의 모양 그대로 보여 준다. 판정 화면은 `rules[].note_ko`의 `:` 앞을 원인 코드로 읽을 수 있다 |
| A-SIM-1 | `simulator.md` A-13 · W2-05, W3-03 | 등록된 종목의 시세와 호가는 연속 매매 동안 함께 `SIM_TICK_INTERVAL_S`(5초)마다 오고 나이가 5초를 넘지 않는다. B12는 `RISK_MAX_QUOTE_AGE_BUY_S`(5초)를 **넘을 때만** 거절하므로 기본값에서 통과한다. 간격을 늘리는 프로필은 한도도 함께 올린다(`testing.md` 2.3절) |

## 18. 열린 질문

| # | 질문 | 지금의 동작 |
|---|---|---|
| Q1 | 낙폭 정지의 재개: 고점이 전 기간 최고값이라 `trading.reset` 뒤에도 조건이 남는다 | 결정됨: 수준 조건이다(16절 L1). 재개하려면 `RISK_MAX_DRAWDOWN_PCT`를 환경 변수로 올리고 재시작한 뒤 `trading.reset`을 하거나, 평가액이 회복되기를 기다린다(`ops.md` 런북의 `drawdown` 행). 고점 재설정은 계약에 없다 |
| Q2 | 추가 매수·분할 체결로 평균단가가 바뀔 때 보호 수준을 다시 잡을 것인가 | 잡지 않는다(10.7절). `RISK_ALLOW_ADD`를 켜는 운영을 하려면 다시 논의 |
| Q3 | 익절·추적 손절로 이익을 내고 나온 종목의 당일 재진입 | `stopped_out_today`는 손실로 닫힌 보호 청산만 센다. 그 밖은 대기 시간과 하루 왕복 수(기본 1)가 막는다 |
| Q4 | **needs the official spec**: 종목군별 호가 단위표와 제한폭(신규 상장 특례 포함), 모의 환경의 수수료·세율, 모의 환경이 시장가 주문과 제한폭 끝 가격을 받는지 | 이 문서는 와이어 값을 쓰지 않는다. 호가·제한폭은 `market/ticks.py`, 요율은 비용 일정, 시장가 전환 여부는 실행이 정한다. 값이 바뀌면 3.6·9절의 골든만 다시 계산한다 |

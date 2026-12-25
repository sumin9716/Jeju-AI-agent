# 시장 규칙과 시세 서비스 상세 설계 (`marketdata.md`)

대상 패키지: **W1-05 시장 규칙**(`market/`, `storage/repos/reference.py`)과 **W3-04 시세 서비스**(`marketdata/`). 기준은 `docs/ARCHITECTURE.md`(이하 "아키텍처")와 `src/kiwoom_agent/core`(이하 `core`)다. 이 문서는 둘이 남겨 둔 것만 정한다. 어긋나면 둘이 이긴다. 경로는 `src/kiwoom_agent/` 기준이다.

## 0. 읽기 안내

| 패키지 | 파일 | 이 문서 | 다른 문서 | 아키텍처 | `core` |
|---|---|---|---|---|---|
| **W1-05** 시장 규칙 | `market/ticks.py`, `market/sessions.py`, `market/calendar.py`, `market/costs.py`, `storage/repos/reference.py` | 0, 1, 2, 3, 5.1, 6.1, 7, 8, 9(STO·TST 행), 10 | `testing.md` 3.5(`--own`). `reference.py`에 한해 `storage.md` 2, 3.2(14~19번), 4.5, 5.4~5.7, 7.1, 7.4, 10.2, 10.6 | 4.3~4.5, 5.1, 5.2, 5.6, 5.8, 5.9, 6.2(시장 모델 행), 6.4(`MarketCalendarPort`, `CostPort`), 16(F23, F24), 부록 A 규칙 | `models_market.py` 전부 · `ports_services.py`(`MarketCalendarPort`, `CostPort`, `EventPublisher`) · `ports_repos.py`(`ReferenceRepo`, `DatabasePort`, `Tx`) · `money.py` · `timeutil.py` · `enums.py`(`Market`, `InstrumentClass`, `Side`, `Rounding`, `DayKind`, `CalendarYearStatus`, `SessionPhase`, `KiwoomEnv`, `RateSource`, `RateConfidence`, `ConfigWarningCode`) · `errors.py`(`CalendarMissing`, `StorageError`) · `events.py`(`ConfigWarning`, `NewEvent`) · `settings.py`(3.2절 표의 필드 이름) · `clock.py`(`Clock.now`) |
| **W3-04** 시세 서비스 | `marketdata/service.py`, `marketdata/status.py`, `marketdata/bars.py`, `marketdata/universe.py` | 0, 1, 2, 3.1(함수 목록만), 4, 5.2, 6.2, 7, 8, 9, 10 | — | 4.3~4.5, 5.1, 5.7, 5.8, 5.10, 6.2, 6.3, 6.4(`MarketDataPort`), 6.7(`market.*`, `position.updated`), 8.4, 12.2, 16(F11, F12, F15, F16, F20~F23, F40), 부록 A 규칙 | `models_market.py` 전부 · `ports_services.py`(`MarketDataPort`, `MarketCalendarPort`, `EventPublisher`, `EventBus`) · `ports_broker.py`(`BrokerPort`의 `get_quote`·`get_book`·`get_minute_bars`·`get_daily_bars`·`list_instruments`, `RealtimePort`, `RealtimeSinks`) · `ports_repos.py`(`MarketDataRepo`, `ReferenceRepo`, `PositionRepo.open_positions`, `DatabasePort`, `Tx`) · `models_account.py`(`Position.symbol`만) · `events.py`(`SessionChanged`, `SymbolStatusChanged`, `WatchPlanApplied`, `NewEvent`, `EventRecord`, `PositionUpdated`) · `errors.py`(`MarketDataStale`, `BrokerError` 계열, `CalendarMissing`, `StorageError`, `ContractError`) · `enums.py`(`WsState`, `ViState`, `QuoteSource`, `CallPriority`, `BarInterval`, `WatchRole`, `InstrumentFlag`, `OpenEvidenceKind`, `SessionPhase`) · `timeutil.py` · `clock.py` · `settings.py`(2.2절 표의 필드 이름) |

표기: "수신자" = `RealtimeSinks`의 콜백을 받는 메서드, "스윕" = 내림 루프가 주기마다 도는 메모리 점검(4.15절), "선택 종목" = `WatchPlan.selected()`, "등록 종목" = 마지막 `WatchReport.registered`.

## 1. 범위

| 이 문서가 정한다 | 정하지 않는다 → 그 문서 |
|---|---|
| 호가 단위·가격제한폭 함수(3.1), 세션 시각·단계 계산(3.2), 캘린더 서비스(3.3), 비용 서비스(3.4) | `ReferenceRepo`·`MarketDataRepo`의 SQL, 시드 파일 내용, `import_reference` → `storage.md`(`reference.py`는 W1-05가 그 문서 7.4절대로 구현한다. 3.5절) |
| 시세 캐시 자료 구조(4.3), 수신 경로와 시세 수용(4.4), 신선도(4.5), `ensure_quote`·`ensure_book`(4.6) | 와이어 전부(TR, 실시간 프레임 해석, 등록 프레임·페이싱, 재연결, limiter, 조회 재시도) → `broker.md` |
| VI 보류(4.7), 거래정지 감지(4.8), 세션 단계 판정과 개장 근거(4.9) | 규칙 B10~B15·P4~P6이 이 값으로 무엇을 거절하는가, 보호 청산이 틱 수신기를 어떻게 쓰는가 → `risk.md` |
| 감시 계획(4.10), REST 보충 순환(4.11) | 주문 게이트, VI 보류 중 청산 정책(`EXEC_VI_EXIT_POLICY`) → `execution.md` |
| 1분봉 집계(4.12), 백필과 장 마감 뒤 일봉 확정(4.13), 유니버스 필터(4.14) | 피처·컨텍스트·stale 비율 게이트 → `agent.md` |
| 내림 루프·트랜잭션·이벤트(4.15), 거래일 전환(4.16) | `plan_day`의 설정 경고, `market_open_check`·`confirm_open`, `pre_market`의 단계 순서, `calendar.set_day`, 조립·`LoopSpec`·heartbeat → `ops.md` |
| | 시세 SSE·캔들 API·api 쪽 stale 표시 → `api.md` / 수수료 보정(행 추가)·결과 라벨 → `notify_reporting.md` / 시뮬레이터의 시장·VI·정지와 자체 호가 단위표 → `simulator.md` |

와이어 리터럴(api id, 경로, 필드 이름, 코드 값)은 이 문서에 없다. `marketdata/`와 `market/`의 코드에도 두지 않는다 — 브로커는 `BrokerPort`·`RealtimePort`와 `core` 모델로만 보인다.

## 2. 공통 규칙

### 2.1 import와 주입

| 패키지 | 계층 | import해도 되는 것 | 주입받는 것(생성자) |
|---|---|---|---|
| `market/` | L1 | `core`, 표준 라이브러리, `market` 안의 다른 모듈 | `ReferenceRepo`, `DatabasePort`, `EventPublisher`, `Clock` |
| `marketdata/` | L3 | `core`, `market.ticks`, 표준 라이브러리, `marketdata` 안의 다른 모듈 | `BrokerPort`, `RealtimePort`, `MarketCalendarPort`, `ReferenceRepo`, `MarketDataRepo`, `PositionRepo`, `DatabasePort`, `EventPublisher`, `Clock`, `TraderSettings`. `EventBus`는 생성자가 아니라 `subscribe(bus)`로 받는다(4.2절) |

`market/`은 같은 계층인 `obs`·`storage`·`runtime`을 import하지 않는다(로그는 표준 `logging`). `marketdata/`는 `broker`·`portfolio`·`risk`·`control`을 import하지 않는다. `market.ticks`는 순수 모듈이라 `sim`·`risk`·`stops`·`agent`·`execution`도 import한다(아키텍처 4.3절이 허용하는 아래 계층 import).

### 2.2 쓰는 설정 (전부 `TraderSettings`에 이미 있다. 런타임 변경 대상이 아니므로 생성 시점의 값을 쓴다)

| 설정(환경 변수 이름) | 기본 | 쓰는 곳 | 이 문서에서의 뜻 |
|---|---|---|---|
| `MARKET_CLOSING_AUCTION_MIN` 외 아홉 개 | 3.2절 표 | `market/sessions.py` | 세션 시각 |
| `KIWOOM_ENV` | `sim` | `market/costs.py` | 요율 일정의 환경 키 |
| `RISK_SLIPPAGE_EST_BPS` | 5 | `market/costs.py` | 왕복 비용의 편도 슬리피지 |
| `MARKETDATA_QUOTE_FLUSH_INTERVAL_S` | 1.0 | `service.py` | 내림 루프 주기 = 스윕 주기 |
| `MARKETDATA_STALE_AFTER_S` | 15 | `status.py` | 무틱 허용 시간(4.5절) |
| `MARKETDATA_VI_HOLD_S` / `MARKETDATA_VI_HOLD_TIMEOUT_S` | 150 / 180 | `status.py` | VI 최소 보류 / 틱 없이도 푸는 시한(4.7절) |
| `MARKETDATA_REST_FALLBACK_INTERVAL_S` | 10 | `service.py` | REST 보충 순환 주기 = 감시 계획의 P0을 원장의 보유와 비교하는 가장 긴 간격(4.11절) |
| `MARKETDATA_REST_FALLBACK_MAX_SYMBOLS` | 20 | `service.py` | 한 순환에서 보충하는 종목 수 상한(종목당 시세·호가 최대 2건. 0 = 보충 끔) |
| `MARKETDATA_STATUS_RECHECK_INTERVAL_S` | 300 | `universe.py`, `service.py` | 장중 종목 기준 정보 재조회 주기(거래정지 감지, 4.8절). 0이면 끈다 |
| `MARKETDATA_DAILY_BACKFILL_BARS` / `MARKETDATA_MINUTE_BACKFILL_BARS` | 80 / 120 | `bars.py` | 종목당 백필 봉 수 |
| `AGENT_UNIVERSE_SIZE` / `AGENT_UNIVERSE_ETF_QUOTA` / `AGENT_UNIVERSE_MIN_ADV_KRW` | 40 / 8 / 5,000,000,000 | `universe.py` | `TRADE` 행 수 상한 / 그중 ETF·ETN 상한 / 20일 평균 거래대금 하한 |
| `AGENT_REGIME_PROXIES` | `069500`, `229200` | `universe.py`, `service.py` | P1, `REGIME` 행 |
| `SYSTEM_CLOCK_SKEW_MARGIN_S` | 2 | `status.py` | 장운영 신호의 시각 여유 |

조립 루트가 넘기는 값(설정이 아니다): `watch_cap = parts.wire.ws_max_symbols`, `book_stream = parts.wire.ws_use_book_stream`(`broker.md`의 `BrokerParts.wire`), `seed_symbols = storage.migrate.read_universe_seed()`.

### 2.3 모듈 상수 (설정이 아니다. 구현 세부이며 여기 적힌 이름과 값으로 둔다)

| 상수 | 값 | 파일 | 뜻 |
|---|---|---|---|
| `OPENING_AUCTION_MIN` | 30 | `market/sessions.py` | 개장 전 시가 단일가 구간의 길이(분) |
| `SCAN_LIMIT_DAYS` | 400 | `market/calendar.py` | 다음·이전 거래일 탐색 상한(일) |
| `LIMIT_PCT` | 30 | `market/ticks.py` | 가격제한폭(%) |
| `LIMIT_SLACK_TICKS` | 5 | `marketdata/service.py` | 제한폭 검사의 여유(틱). 제한폭 식이 회상 등급이라 둔다: 폭을 기준가의 호가 단위로 절사하지 않는 식(시뮬레이터의 식)과는 하한가가 최대 4틱 다르다 |
| `STALE_OPEN_GRACE_S` | 30 | `marketdata/status.py` | 개장 직후 무틱을 stale로 보지 않는 시간(시가 단일가 임의 종료 최대 30초) |
| `VI_DECIDE_LEAD_S` | 2.0 | `status.py` | 보류 만료 전 연장 여부를 정하는 시점(실제 값은 `max(2.0, 2 × 내림 주기)`) |
| `VI_EXTEND_STEP_S` | 10 | `status.py` | 신선한 틱이 없을 때 한 번에 늘리는 보류 |
| `VI_FRESH_TICK_S` | 10 | `status.py` | "신선한 틱"의 나이 한도 |
| `VI_CONFIRM_LEAD_S` | 5.0 | `status.py` | 시한 전에 REST 확인을 보내는 시점. 그 호출의 기한이기도 하다 |
| `VI_RELEASE_AT_MAX_S` | 600 | `status.py` | `ViEvent.release_at`을 믿는 최대 거리 |
| `SESSION_MISMATCH_TOLERANCE_S` | 60 | `status.py` | 장운영 신호와 캘린더 단계의 불일치를 경고하지 않는 경계 폭 |
| `BAR_CLOSE_GRACE_S` | 2.0 | `marketdata/bars.py` | 분이 끝난 뒤 봉을 닫기까지 기다리는 시간 |
| `CLOSE_PRINT_GRACE_S` | 60 | `bars.py` | 종가 단일가 체결을 봉에 넣는 폐장 뒤 여유 |
| `MAX_PENDING_BARS` | 5,000 | `bars.py` | 내리지 못한 봉의 메모리 상한 |
| `REST_BAR_DEADLINE_S` | 30.0 | `bars.py` | 봉 조회 한 건의 기한(`broker.md` 가정 A-M3) |
| `BACKFILL_BUDGET_S` | 180.0 | `bars.py` | `backfill_bars` 한 번의 전체 예산 |
| `BACKFILL_MAX_CONSECUTIVE_FAILURES` | 3 | `bars.py` | 연속 전송 실패가 이만큼이면 중단 |
| `EOD_CAPTURE_WINDOW_S` | 1,800 | `bars.py` | 폐장 뒤 그날 일봉 확정을 시도하는 시간(4.13절) |
| `ADV_WINDOW` | 20 | `marketdata/universe.py` | 평균 거래대금을 내는 완결 일봉 수 |
| `ALLOWED_FLAGS` | `{PREFERRED, CREDIT_RESTRICTED}` | `universe.py` | 있어도 `TRADE` 후보가 되는 `InstrumentFlag` |
| `MASTER_DEADLINE_S` | 120.0 | `universe.py` | `list_instruments` 한 건의 기한 |
| `UNIVERSE_BUDGET_S` | 300.0 | `universe.py` | `refresh_universe` 한 번의 전체 예산 |
| `MAX_PENDING_EVENTS` | 500 | `service.py` | 내리지 못한 이벤트의 메모리 상한 |
| `LOG_EVERY_S` | 60.0 | `service.py` | 같은 종류의 반복 경고 로그 간격 |

`pre_market` 작업의 제한 시간은 600초다(`ops.md`). `UNIVERSE_BUDGET_S + BACKFILL_BUDGET_S = 480초`가 그 안에 든다.

### 2.4 결정성·동시성·로그

1. 이벤트 루프는 하나다. 메모리 상태는 `await`가 없는 구간에서만 고친다. `asyncio.Lock`을 쓰지 않는다. 태스크를 직접 만들지 않는다(루프 세 개는 조립 루트가 `LoopSpec`으로 띄운다. 4.2절).
2. **순서 결정성**: 집합을 순회한 결과가 바깥에 보이면(브로커 호출 순서, 이벤트 순서, 원장 행 순서) 반드시 정렬하거나 삽입 순서가 결정적인 `dict`·`tuple`을 쓴다. `PYTHONHASHSEED`가 달라도 같은 하루는 같은 일지를 낸다(`testing.md` S01의 다이제스트 비교).
3. 시간은 주입된 `Clock`만 쓴다(`now`, `sleep`, `wait_for`). 나이 계산은 `timeutil.seconds_between`.
4. 로그는 `logging.getLogger(__name__)`와 `extra={"event": …}`(`ops.md` 3.2절 6번). 예상된 실패(브로커 오류, 낡은 시세, 쓰기 실패 재시도)는 `WARNING`, `ERROR`는 버그에만 쓴다 — 결함 없는 시나리오에서 `ERROR`는 0건이어야 한다. 반복되는 경고는 종류별로 `LOG_EVERY_S`에 한 번만 남긴다.
5. `float`은 시간 간격(초)에만 쓴다. 가격·수량·금액은 `int`, 비율은 `Decimal`.

---

## 3. W1-05 — 시장 규칙

### 3.1 `market/ticks.py` (순수 함수, I/O 없음)

호가 단위표(KRX 규정. 2023-01-25 이후 유가증권·코스닥 공통. 연구 노트 등급 B):

| 종목군 | 가격 구간(원) → 호가 단위(원) |
|---|---|
| `STOCK` (`KOSPI`·`KOSDAQ` 공통) | `< 2,000` → 1 · `< 5,000` → 5 · `< 20,000` → 10 · `< 50,000` → 50 · `< 200,000` → 100 · `< 500,000` → 500 · 그 이상 → 1,000 |
| `ETF`, `ETN` | `< 2,000` → 1 · 그 이상 → 5 |

표는 `(Market, InstrumentClass)` → 구간 튜플의 모듈 상수 사전 하나로 둔다(여섯 조합 전부. 규정이 갈리면 표만 고친다). 모든 구간 경계는 양쪽 구간의 호가 단위로 나누어떨어진다 — 아래 알고리즘이 이 성질에 기댄다(테스트 `test_band_edges_divisible`가 지킨다).

```python
class PriceLimits(NamedTuple):
    lower: int      # 하한가
    upper: int      # 상한가

def tick_size(price: int, market: Market, instrument_class: InstrumentClass) -> int: ...
def is_on_tick(price: int, market: Market, instrument_class: InstrumentClass) -> bool: ...
def floor_tick(value: int | Decimal, market: Market, instrument_class: InstrumentClass) -> int: ...
def ceil_tick(value: int | Decimal, market: Market, instrument_class: InstrumentClass) -> int: ...
def round_to_tick(value: int | Decimal, market: Market, instrument_class: InstrumentClass, *, mode: Rounding) -> int: ...
def add_ticks(price: int, n: int, market: Market, instrument_class: InstrumentClass) -> int: ...
def ticks_between(low: int, high: int, market: Market, instrument_class: InstrumentClass) -> int: ...
def price_limits(prev_close: int, market: Market, instrument_class: InstrumentClass) -> PriceLimits: ...

@dataclass(frozen=True, slots=True)
class TickRule:                      # 한 종목군에 묶은 같은 함수들(인자 반복을 줄인다)
    market: Market
    instrument_class: InstrumentClass
    def size(self, price: int) -> int: ...
    def floor(self, value: int | Decimal) -> int: ...
    def ceil(self, value: int | Decimal) -> int: ...
    def add(self, price: int, n: int) -> int: ...
    def between(self, low: int, high: int) -> int: ...
    def limits(self, prev_close: int) -> PriceLimits: ...

def rule_for(market: Market, instrument_class: InstrumentClass) -> TickRule: ...
```

| 함수 | 뜻과 알고리즘 | 오류 |
|---|---|---|
| `tick_size` | `price`가 속한 구간의 호가 단위 | `price <= 0` → `ValueError` |
| `is_on_tick` | `price > 0`이고 `price % tick_size(price) == 0`. 예외 없음 | — |
| `floor_tick` | `value` 이하의 가장 높은 유효 가격. `v = ⌊value⌋`; `v - v % tick_size(v)` | `v < 1` → `ValueError`(그 아래 유효 가격이 없다) |
| `ceil_tick` | `value` 이상의 가장 낮은 유효 가격. `v = max(1, ⌈value⌉)`; `t = tick_size(v)`; `r = v % t`; `r == 0`이면 `v`, 아니면 `v + (t - r)`. 구간을 넘어가도 경계가 유효 가격이라 그대로 맞다 | 없음(1 미만은 1로 올린다 — 청산 가격 식이 예외로 죽지 않게) |
| `round_to_tick` | `mode`가 `FLOOR`면 `floor_tick`, `CEIL`이면 `ceil_tick`, `ROUND`면 둘 중 가까운 쪽(같으면 `floor_tick`). 매수는 내리고 매도는 올린다는 선택(아키텍처 5.2절)은 호출자의 몫이다 | 위와 같다 |
| `add_ticks` | `price`에서 `n`틱 이동(음수면 아래로). 위로 한 칸 = `p + tick_size(p)`, 아래로 한 칸 = `p - tick_size(p - 1)`을 `abs(n)`번 | `price`가 유효 가격이 아니거나 1 아래로 내려가면 `ValueError` |
| `ticks_between` | 유효 가격 `low <= high` 사이의 틱 수(구간마다 `(끝 - 시작) // 단위`의 합) | 유효 가격이 아니거나 `low > high`면 `ValueError` |
| `price_limits` | 아래 식 | `prev_close <= 0` → `ValueError` |

`value`에 `float`을 넘기지 않는다(타입으로 막는다. `Decimal`은 `to_integral_value(ROUND_FLOOR/ROUND_CEILING)`로 정수화한다).

가격제한폭 식(연구 노트 회상 등급. 10절 Q5):

1. `t0 = tick_size(prev_close)`; `width = prev_close * LIMIT_PCT // 100`; `width -= width % t0`(기준가의 호가 단위 미만 절사).
2. `upper = floor_tick(prev_close + width)`(상한가는 자기 구간의 단위로 **내림**).
3. `lower = ceil_tick(max(1, prev_close - width))`(하한가는 **올림**).

성질(테스트가 전 구간에서 확인): 둘 다 유효 가격, `lower <= prev_close <= upper`, `upper <= 1.3 × prev_close`, `lower >= 0.7 × prev_close`. 이 함수는 종목군과 무관하게 ±30%만 안다. 신규 상장일·정리매매(제한폭이 다르거나 없다)와 배수형 ETF·ETN(폭이 배수만큼 넓다)은 **호출자가 부르지 않는다**(4.14절 3번).

골든 값(테스트에 그대로 쓴다. `STOCK`은 `KOSPI`로 계산):

| 대상 | 입력 → 결과 |
|---|---|
| `tick_size` `STOCK` | 1→1, 1999→1, 2000→5, 4999→5, 5000→10, 19999→10, 20000→50, 49999→50, 50000→100, 199999→100, 200000→500, 499999→500, 500000→1000, 1000000→1000 |
| `tick_size` `ETF` | 1999→1, 2000→5, 50000→5 |
| `floor_tick` / `ceil_tick` `STOCK` | `floor(70123.4)`=70100, `ceil(70123.4)`=70200, `floor(49990)`=49950, `ceil(49990)`=50000, `ceil(49960)`=50000, `ceil(199950.01)`=200000, `floor(2003)`=2000, `ceil(1999)`=1999, `ceil(1999.5)`=2000, `ceil(0)`=1 |
| `add_ticks` `STOCK` | (50000, −1)→49950, (50000, +1)→50100, (49950, +2)→50100, (2000, −3)→1997, (70000, −3)→69700 |
| `ticks_between` `STOCK` | (49900, 50200)→4, (69900, 70000)→1, (1998, 2010)→4 |
| `price_limits` `STOCK` | 70000→(49000, 91000), 49900→(34950, 64800), 1995→(1397, 2590), 5000→(3500, 6500), 199900→(140000, 259500), 385000→(269500, 500000), 1000→(700, 1300), 3→(3, 3), 1→(1, 1) |
| `price_limits` `ETF` | 10000→(7000, 13000), 35125→(24590, 45660), 1990→(1393, 2585) |

다른 패키지가 쓰는 이름: `tick_size`(`agent.md` 가정 A-MD-3), `tick_size`·`round_to_tick`(`risk.md` 가정 A-MD-1: `risk/pricing.py`의 `tick_fns`가 감싼다), `floor_tick`·`ceil_tick`·`tick_size` 또는 `rule_for(...)`(`stops/service.py`가 `execution.md` 3.3절의 `Ticks`를 만든다. 가정 M-2). `add_ticks`·`ticks_between`·`price_limits`·`is_on_tick`은 `marketdata/`가 쓰고 다른 패키지도 써도 된다. 시뮬레이터는 일부러 이 모듈을 쓰지 않고 자체 표를 둔다(`simulator.md` 5.2절 — 클라이언트와 독립인 검증 상대). 두 구현은 호가 단위와 상한가가 같고, 하한가만 제한폭 식 1번의 절사 때문에 최대 4틱 다를 수 있다(이 모듈 쪽이 좁거나 같다 → 이 값 안의 주문 가격은 시뮬레이터에서도 유효하다).

### 3.2 `market/sessions.py` (순수, I/O 없음)

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class SessionParams:
    closing_auction_min: int = 10
    no_entry_after_open_min: int = 10
    first_cycle_after_open_min: int = 10
    cycle_interval_min: int = 10
    last_cycle_before_cont_end_min: int = 30
    entry_cutoff_before_cont_end_min: int = 20
    pre_close_before_cont_end_min: int = 12
    no_new_order_before_cont_end_min: int = 2
    close_after_close_min: int = 5
    eod_report_after_close_min: int = 20

    @classmethod
    def from_settings(cls, settings: TraderSettings) -> "SessionParams": ...
    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> "SessionParams": ...

class SessionPolicy:
    def __init__(self, params: SessionParams) -> None: ...
    @property
    def params(self) -> SessionParams: ...
    def for_day(self, day: MarketDay) -> SessionInstants: ...
    def phase_at(self, day: MarketDay, now: datetime) -> SessionPhase: ...
```

| `SessionParams` 필드 | 설정 필드 (`from_settings`) | `from_values`의 키 | 하한 |
|---|---|---|---|
| `closing_auction_min` | `market_closing_auction_min` | `MARKET_CLOSING_AUCTION_MIN` | 0 |
| `no_entry_after_open_min` | `risk_no_entry_after_open_min` | `RISK_NO_ENTRY_AFTER_OPEN_MIN` | 0 |
| `first_cycle_after_open_min` | `agent_first_cycle_after_open_min` | `AGENT_FIRST_CYCLE_AFTER_OPEN_MIN` | 0 |
| `cycle_interval_min` | `agent_cycle_interval_min` | `AGENT_CYCLE_INTERVAL_MIN` | 1 |
| `last_cycle_before_cont_end_min` | `agent_last_cycle_before_cont_end_min` | `AGENT_LAST_CYCLE_BEFORE_CONT_END_MIN` | 0 |
| `entry_cutoff_before_cont_end_min` | `risk_entry_cutoff_before_cont_end_min` | `RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN` | 0 |
| `pre_close_before_cont_end_min` | `sched_pre_close_before_cont_end_min` | `SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN` | 1 |
| `no_new_order_before_cont_end_min` | `exec_no_new_order_before_cont_end_min` | `EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN` | 0 |
| `close_after_close_min` | `sched_close_after_close_min` | `SCHED_CLOSE_AFTER_CLOSE_MIN` | 0 |
| `eod_report_after_close_min` | `sched_eod_report_after_close_min` | `SCHED_EOD_REPORT_AFTER_CLOSE_MIN` | 0 |

`from_values`는 api 프로세스용이다(`api.md` 가정 A-MD-01): kv `system/config`의 `EffectiveConfig.values`를 그대로 받는다. 키가 없거나 값이 `int`가 아니거나(`bool` 포함) 하한보다 작으면 그 필드는 기본값을 쓰고 `WARNING`(`event="session_param_default"`) 한 줄을 남긴다. 예외를 내지 않는다.

**`for_day(day)`** — `day.is_open`이 거짓이면 `ValueError`. `O = kst_instant(day.date, parse_hhmm(day.open_time))`, `C`도 같은 식. `M(n)` = `n`분. `MarketDay`가 `open_time < close_time`을 보장하므로 `O < C`다.

| 값 | 식 (기본은 아키텍처 5.1절, 뒤의 `min`/`max`는 짧은 세션에서도 `SessionInstants`의 검증을 통과시키는 조임) |
|---|---|
| `cont_end` (CE) | `C - M(closing_auction_min)`. 그 값이 `O` 이하면 `C` |
| `entry_window_start` | `min(O + M(no_entry_after_open_min), CE)` |
| `entry_cutoff` | `max(entry_window_start, CE - M(entry_cutoff_before_cont_end_min))` |
| `last_order_at` | `min(CE, max(O + M(1), CE - M(no_new_order_before_cont_end_min)))` |
| `pre_close_at` | `min(CE, max(O + M(1), CE - M(pre_close_before_cont_end_min)))` |
| `cycle_slots` | `t = O + M(first_cycle_after_open_min)`부터 `M(cycle_interval_min)` 간격으로 `t <= CE - M(last_cycle_before_cont_end_min)`인 동안. 그중 `O < t < CE`인 것만 |
| `close_job_at` | `C + M(close_after_close_min)` |
| `eod_report_at` | `C + M(max(close_after_close_min, eod_report_after_close_min))` |

**`phase_at(day, now)`** — 캘린더 행과 시각만으로 정한다(실제 개장 확인과 무관. 4.9절):

| 조건(위에서부터) | 단계 |
|---|---|
| `day.is_open`이 거짓 | `CLOSED_DAY` |
| `now < O - M(OPENING_AUCTION_MIN)` | `PRE_OPEN` |
| `now < O` | `OPENING_AUCTION` |
| `now < CE` | `CONTINUOUS` |
| `now < C` | `CLOSING_AUCTION` |
| 그 밖 | `POST_CLOSE` |

`now`의 KST 날짜가 `day.date`와 다르면 `ValueError`(호출자 버그). 자정에는 다음 날의 행으로 넘어가므로 `POST_CLOSE` 다음은 다음 날의 `PRE_OPEN` 또는 `CLOSED_DAY`다.

골든 시각표(기본값. KST):

| 캘린더 행 | O / CE / C | 진입 창 | 사이클 슬롯 | `pre_close_at` | `last_order_at` | `close_job_at` / `eod_report_at` |
|---|---|---|---|---|---|---|
| 정상일 09:00~15:30 (`D0`) | 09:00 / 15:20 / 15:30 | 09:10~15:00 | 35개, 09:10 … 14:50 | 15:08 | 15:18 | 15:35 / 15:50 |
| 10:00 개장 10:00~15:30 (`D_LATE_OPEN`) | 10:00 / 15:20 / 15:30 | 10:10~15:00 | 29개, 10:10 … 14:50 | 15:08 | 15:18 | 15:35 / 15:50 |
| 특수 10:00~16:30 | 10:00 / 16:20 / 16:30 | 10:10~16:00 | 35개, 10:10 … 15:50 | 16:08 | 16:18 | 16:35 / 16:50 |
| 짧은 세션 13:00~13:20 | 13:00 / 13:10 / 13:20 | 13:10~13:10 | 0개 | 13:01 | 13:08 | 13:25 / 13:40 |
| 1분 세션 09:00~09:01 | 09:00 / 09:01 / 09:01 | 09:01~09:01 | 0개 | 09:01 | 09:01 | 09:06 / 09:21 |

### 3.3 `market/calendar.py`

```python
class MarketCalendar:                       # MarketCalendarPort 구현
    def __init__(self, reference: ReferenceRepo, policy: SessionPolicy) -> None: ...   # I/O 없음
    @property
    def loaded(self) -> bool: ...           # reload()가 한 번이라도 성공했는가
    # 이하 MarketCalendarPort의 메서드 그대로: day, is_open_day, session, phase,
    # next_open_day, prev_open_day, add_open_days, coverage_days_left, year, reload
```

메모리 상태(셋을 한 번에 갈아 끼운다): `_years: dict[int, CalendarYear]`, `_days: dict[date, MarketDay]`, `_sessions: dict[date, SessionInstants | None]`(지연 계산 캐시).

**`reload()`**:
1. `years = await reference.calendar_years()`.
2. 연도마다 `rows = await reference.market_days(y.year)`. 새 사전 두 개를 채운다.
3. `await`가 끝난 뒤 한 구간에서 `_years`, `_days`를 새 것으로 바꾸고 `_sessions`를 비운다. `loaded = True`.
4. 2번까지의 어느 조회든 예외(`StorageError`)면 **이전 상태를 그대로 두고** 예외를 올린다. 동시에 두 번 불리면 나중에 끝난 쪽이 남는다.

| 메서드 | 동작 | `CalendarMissing(date_text(d))`를 내는 경우 |
|---|---|---|
| `day(d)` | `_days[d]` | `d.year`가 `_years`에 없다(한 번도 `reload`하지 않은 경우 포함) / 연도는 있는데 그 날짜 행이 없다 |
| `is_open_day(d)` | `day(d).is_open` | `day`와 같다 |
| `session(d)` | 휴장일이면 `None`, 아니면 `policy.for_day(day(d))`(날짜별 캐시) | `day`와 같다 |
| `phase(now)` | `d = trade_date_of(now)`; `policy.phase_at(day(d), now)` | `day`와 같다 |
| `next_open_day(d)` | `d + 1일`부터 하루씩 `is_open_day`가 참인 첫 날 | 가는 길에 캘린더가 없는 날을 만난다 / `SCAN_LIMIT_DAYS`를 넘긴다(시작 날짜로 낸다) |
| `prev_open_day(d)` | `d - 1일`부터 거꾸로 같은 식 | 같다 |
| `add_open_days(d, n)` | `n == 0`: `d`가 거래일이면 `d`, 아니면 `next_open_day(d)`. `n >= 1`: `next_open_day`를 `n`번 | 같다. `n < 0`이면 `ValueError` |
| `coverage_days_left(today)` | `y0 = today.year`. `y0`의 상태가 `FINAL`이면 `y0`부터 연속으로 `FINAL`인 마지막 연도 `y`에 대해 `(date(y, 12, 31) - today).days`. `PROJECTED`면 `(date(y0 - 1, 12, 31) - today).days`(음수) | `y0`가 `_years`에 없다 |
| `year(y)` | `_years.get(y)` | 내지 않는다(없으면 `None`) |

오늘(2026-12-22) 시드 기준으로 `coverage_days_left`는 9다(2026 `final`, 2027 `projected`) — `ops.md`의 `calendar_expiring` 경고가 뜨는 것이 맞다. 동기 메서드는 불변 스냅샷만 읽으므로 어느 태스크에서 불러도 된다. api 프로세스도 같은 클래스를 쓴다. 세션 정책 값이 원장(kv `system/config`)에 있으므로 `ApiCalendar`(`ops.md` 8.3절)가 `reload()`마다 `MarketCalendar`를 새로 만들어 바꿔 끼운다.

F23과의 관계: 이 클래스는 `CalendarMissing`을 낼 뿐이다. `HALTED(calendar_missing)`과 작업 건너뜀은 `ops.md`의 `plan_day`·캘린더 가드가 한다.

### 3.4 `market/costs.py`

```python
class CostService:                          # CostPort 구현
    def __init__(self, reference: ReferenceRepo, *, env: KiwoomEnv, slippage_est_bps: int,
                 db: DatabasePort, events: EventPublisher, clock: Clock) -> None: ...   # I/O 없음
    # CostPort의 메서드 그대로: rates, round_trip_cost, estimate_fill_costs, reload
```

메모리 상태: `_schedule`(수수료 행 튜플과 거래세 행 튜플을 묶은 값 하나. `None` = 아직 안 읽음), `_classes: dict[str, tuple[Market, InstrumentClass]]`(종목 → 종목군 캐시), `_warned: set[tuple[ConfigWarningCode, date]]`.

- **`reload()`**: `fee_rows(env)`, `tax_rows(env)`를 읽어 `_schedule`을 한 번에 바꾸고 `_classes`를 비운다. 실패하면 이전 상태 유지 + 예외. 첫 조회 때 `_schedule is None`이면 스스로 읽는다(지연 적재. 이때 `_classes`는 비우지 않는다).
- **종목군 조회**(`round_trip_cost`, `estimate_fill_costs`): `_classes`에 없으면 `await reference.instrument(symbol)`. 모르는 종목이면 결과는 `None`(캐시하지 않는다).

**요율 선택**(순수 함수 `select_fee`, `select_tax`로 두고 테스트한다):

```python
def select_fee(rows: Sequence[FeeRate], instrument_class: InstrumentClass, side: Side, day: date) -> FeeRate | None: ...
def select_tax(rows: Sequence[TaxRate], market: Market, instrument_class: InstrumentClass, day: date) -> TaxRate | None: ...
```

| 단계 | 수수료 (`select_fee`) | 거래세 (`select_tax`) |
|---|---|---|
| 1 후보 | `instrument_class`가 같고 `side`가 `None`이거나 같은 행 | `market`·`instrument_class`가 같은 행 |
| 2 유효 | `effective_from <= day`이고 (`effective_to is None` 또는 `day <= effective_to`) | `effective_from <= day <= effective_to` |
| 3 유효 행이 있으면 | 키 `(effective_from, side가 None이 아님, 출처 순위)`가 가장 큰 행. 출처 순위는 `SEED` 0 < `CALIBRATED` 1 < `OPERATOR` 2. 그래도 같으면 입력 순서상 뒤의 행 | `effective_from`이 가장 늦은 행 |
| 4 유효 행이 없고 후보가 있으면 | `rate`가 가장 높은 후보를 `model_copy(update={"confidence": RateConfidence.EXPIRED})`로 | 같다 |
| 5 후보가 없으면 | `None` | `None` |

수수료 행의 우선순위는 **이 표가 원본이다**(`notify_reporting.md`의 가정 M-1이 다르게 적으면 이 표를 따른다). 같은 날 시작한 행끼리는 방향 지정이 출처보다 먼저다. 보정 행은 방향이 있으므로, 운영자가 같은 날의 보정 행을 덮으려면 **방향을 지정한 행**을 넣어야 한다.

**`rates(market, instrument_class, trade_date)`**: `buy = select_fee(…, BUY, …)`, `sell = select_fee(…, SELL, …)`, `tax = select_tax(…)`. 셋 중 하나라도 `None`이면 `None`. 아니면 `ActiveRates(buy_fee, sell_fee, sell_tax, confidence=가장 약한 것)` — 약한 순서는 `EXPIRED < RECALL < MEASURED < VERIFIED`. 4단계나 5단계를 탄 성분이 있으면 아래 경고를 낸다.

**`round_trip_cost(symbol, spread_bps, trade_date)`**: `spread_bps < 0`이면 `ValueError`. 종목군 → `rates`. `None`이면 `None`. 아니면

`round_trip_pct = quantize_pct(rate_to_pct(buy.rate + sell.rate + tax.rate) + bps_to_pct(spread_bps) + 2 × bps_to_pct(slippage_est_bps))`

`CostEstimate(buy_fee_rate=buy.rate, sell_fee_rate=sell.rate, sell_tax_rate=tax.rate, spread_bps=spread_bps, slippage_bps=slippage_est_bps, round_trip_pct=…, confidence=rates.confidence)`.

**`estimate_fill_costs(symbol, side, amount_krw, trade_date)`**: `amount_krw < 0`이면 `ValueError`. 종목군 → `rates`. `None`이면 `None`. `fee = buy_fee`(매수) 또는 `sell_fee`(매도).

- `fee_krw = money.charge_krw(amount_krw, fee.rate, rounding=fee.rounding, round_unit=fee.round_unit, min_charge_krw=fee.min_fee_krw)`
- `tax_krw = 0`(매수) 또는 `money.charge_krw(amount_krw, tax.rate, rounding=Rounding.FLOOR, round_unit=tax.round_unit)`(매도)
- `FillCosts(fee_krw, tax_krw, estimated=True)`

골든 값(시드 기준): `mock`·`STOCK` 매수 7,000,000원 → 수수료 24,500 / 매도 7,100,000원 → 수수료 24,850, 세금 14,200. `prod`·`STOCK` 매수 7,000,000원 → 1,050 / 매도 7,100,000원 → 1,060. `mock`·`STOCK`, 호가 69,900/70,000(`spread_bps = 14.2959`) → `round_trip_pct = 1.1430`, 같은 조건의 `ETF` → `0.9430`, `prod`·`STOCK` → `0.4730`, 스프레드 0이면 `mock`·`STOCK` `1.0000`.

**경고(F24)** — 4·5단계를 탄 성분마다(유효한 행이라도 원장에 적힌 `confidence`가 `EXPIRED`면 같다): 거래세는 `ConfigWarningCode.TAX_SCHEDULE_MISSING`, 수수료는 `ConfigWarningCode.FEE_SCHEDULE_EXPIRING`("없음" 전용 코드는 없다. `detail`로 구분한다).

1. `today = trade_date_of(clock.now())`. `(code, today)`가 `_warned`에 있으면 끝. 없으면 **먼저 넣고**(동시 호출의 중복 방지) 다른 날짜의 항목을 지운다.
2. `await db.write(fn)` — `fn`은 `events.append(tx, NewEvent(payload=ConfigWarning(code=code, detail=detail), summary_ko="요율 일정에 유효한 행이 없다", trade_date=trade_date))` 한 줄. `detail = f"{env.value} {market.value}/{instrument_class.value} {date_text(trade_date)} {성분} {'expired' 또는 'none'}"`(성분은 `buy_fee`·`sell_fee`·`sell_tax`).
3. 쓰지 못했으면(`StorageError`, 쓰는 중의 취소) `_warned`에서 다시 뺀다 — 다음 조회가 다시 쓴다. `StorageError`는 `WARNING` 로그만 남기고 삼킨다. **조회 결과에는 영향이 없다.**

프로세스당 코드별 하루 한 번이다(Telegram 중복은 카탈로그의 하루 throttle이 한 번 더 막는다). `ops.md`의 `plan_day`도 같은 코드를 낸다 — 겹쳐도 된다.

동시성·호출 규칙: 네 메서드는 코루틴 안전하다(메모리는 통째로 교체). **쓰기 트랜잭션의 `fn` 안에서 부르지 않는다**(경고가 `db.write`를 쓴다. `execution.md`는 트랜잭션 전에 부른다). 오류: 저장소 조회 실패는 `StorageError`로 올라간다.

F24와의 관계: 2027년 세율 행은 `mock`·`prod` 시드에 없다 → 2027-01-04부터 `sell_tax`는 2026년 율의 `EXPIRED` 사본이고 경고가 매일 나간다. 진입 거절(`cost_schedule_missing`)은 `None`을 받은 호출자(리스크 규칙)가 한다.

### 3.5 `storage/repos/reference.py`

W1-05의 다섯째 파일이다. 내용은 `storage.md`가 원본이다: 클래스 `SqliteReferenceRepo(db: DatabasePort)`(7.1절), 메서드별 문장(7.4절), 테스트 `tests/unit/storage/test_repo_reference.py`(10.6절, 10.2절의 도우미 방식). 이 문서가 더하는 것은 없다. `market/`의 네 파일은 이 클래스를 import하지 않는다(포트 `ReferenceRepo`로 주입받는다).

---

## 4. W3-04 — 시세 서비스

### 4.1 파일 분담과 공개 이름

| 파일 | 이름 | 성격 | 책임 |
|---|---|---|---|
| `service.py` | `MarketDataService` | 상태·I/O | `MarketDataPort` 구현. 캐시, 수신자, 시세 수용, `ensure_*`, 감시 계획 적용, REST 보충, 루프 셋, 내림 |
| `status.py` | `SymbolStatusBook`, `StaleContext`, `is_stale` | 순수(시각은 인자) | 종목별 VI 보류·거래정지·낡음 판정 |
| | `SessionTracker` | 순수 + 캘린더 조회 | 단계 변화 감지, 개장 근거, 마지막 장운영 신호 |
| `bars.py` | `BarAggregator` | 순수 | 틱 → 1분봉 |
| | `BarBackfiller` | I/O | 일봉·분봉 REST 백필, 폐장 뒤 그날 일봉 확정 |
| `universe.py` | `exclusion_reason`, `adv_krw`, `with_limits`, `select_universe`, `build_watch_plan` | 순수 | 유니버스 필터, 감시 계획 구성 |
| | `UniverseBuilder` | I/O | 종목 기준 정보 수신 → 필터 → 저장, 장중 재조회 |

다른 패키지가 import하는 것은 `MarketDataService` 하나뿐이고 그것도 조립 루트(`app/trader.py`)만 한다. 나머지는 패키지 내부 이름이다(아래 시그니처는 고정, `_`로 시작하는 보조 함수는 자유).

```python
# status.py
@dataclass(frozen=True, slots=True)
class StaleContext:
    judge: bool                              # 지금 낡음을 판정하는가(단계가 CONTINUOUS)
    open_at: datetime | None                 # 오늘 세션의 open
    down_since: datetime | None              # 스트림이 LIVE를 떠난 시각. LIVE면 None
    watch_since: Mapping[str, datetime]      # 종목 → 이번 연결에서 등록된 시각

def is_stale(*, now: datetime, ctx: StaleContext, symbol: str, last_tick_at: datetime | None,
             bad_price: bool, stale_after_s: int) -> bool: ...

class SymbolStatusBook:
    def __init__(self, *, stale_after_s: int, vi_hold_s: int, vi_hold_timeout_s: int,
                 decide_lead_s: float) -> None: ...
    def ensure(self, symbols: Iterable[str]) -> None: ...            # 항목이 없으면 만든다
    def has(self, symbol: str) -> bool: ...
    def set_halted(self, symbol: str, halted: bool) -> bool: ...     # 값이 바뀌었으면 True
    def on_quote(self, quote: Quote) -> None: ...                    # last_tick_at 갱신, bad_price 해제
    def on_bad_price(self, symbol: str) -> None: ...
    def on_vi(self, event: ViEvent) -> bool: ...                     # 공개값(vi_hold_until)이 바뀌었으면 True
    def sweep_vi(self, now: datetime) -> tuple[tuple[str, ...], tuple[str, ...]]: ...
        # (공개값이 바뀐 종목, REST 확인을 보낼 종목). 둘 다 종목 코드순
    def view(self, symbol: str, *, now: datetime, ctx: StaleContext) -> SymbolStatus | None: ...
    def reset_day(self) -> None: ...                                 # VI 상태·bad_price를 지운다(halted는 둔다)

class SessionTracker:
    def __init__(self, calendar: MarketCalendarPort, *, skew_margin_s: int) -> None: ...
    def observe(self, now: datetime) -> SessionChanged | None: ...   # 단계가 바뀌었으면 payload(첫 관측은 None)
    def phase(self) -> SessionPhase | None: ...                      # 마지막 관측값. 캘린더가 없으면 None
    def session(self) -> SessionInstants | None: ...                 # 마지막 관측일의 세션
    def today(self) -> date | None: ...
    def on_session_event(self, event: SessionEvent) -> None: ...
    def on_tick(self, quote: Quote, instrument: Instrument | None) -> None: ...
    def evidence(self, trade_date: date) -> OpenEvidence | None: ...
    def last_event(self) -> SessionEvent | None: ...

# bars.py
class BarAggregator:
    def __init__(self) -> None: ...
    def on_tick(self, quote: Quote, session: SessionInstants, *, watched_since: datetime) -> None: ...
    def mark_gap(self) -> None: ...                                   # 스트림 단절: 형성 중인 봉 전부 partial, 누적 거래량 기준 초기화
    def drop(self, symbols: Iterable[str]) -> None: ...               # 감시에서 빠진 종목의 형성 중 봉을 partial로 마감
    def close_due(self, now: datetime) -> None: ...
    def forming(self, symbol: str) -> Bar | None: ...                 # complete=False
    def pending(self) -> tuple[Bar, ...]: ...                         # 마감됐고 아직 내리지 않은 봉, (start_at, symbol) 순
    def ack(self, bars: Sequence[Bar]) -> None: ...
    def reset_day(self) -> None: ...
    late_ticks: int; dropped_bars: int                                # 진단용 계수

class BarBackfiller:
    def __init__(self, *, settings: TraderSettings, clock: Clock, db: DatabasePort, broker: BrokerPort,
                 calendar: MarketCalendarPort, market_repo: MarketDataRepo) -> None: ...
    async def ensure_daily(self, symbol: str, *, today: date, deadline_at: datetime) -> tuple[Bar, ...]: ...
    async def ensure_minute(self, symbol: str, *, today: date, deadline_at: datetime) -> int: ...
    async def run(self, symbols: Sequence[str]) -> int: ...
    async def capture_today(self, symbols: Sequence[str], *, today: date, session: SessionInstants
                            ) -> tuple[str, ...]: ...                 # 폐장 뒤 그날 일봉 확정. 끝내지 못한 종목을 돌려준다
    def covered_until(self, symbol: str) -> datetime | None: ...      # REST로 채운 완결 분봉의 마지막 start_at
    def reset_day(self) -> None: ...

# universe.py
def exclusion_reason(instrument: Instrument | None, trade_date: date) -> str | None: ...
def adv_krw(daily: Sequence[Bar], trade_date: date) -> int | None: ...
def with_limits(instrument: Instrument, base: int | None, *, plain_band: bool) -> Instrument: ...
def select_universe(*, trade_date: date, seed_symbols: Sequence[str], master: Mapping[str, Instrument],
                    adv: Mapping[str, int | None], holdings: Sequence[str], proxies: Sequence[str],
                    size: int, etf_quota: int, min_adv_krw: int) -> tuple[WatchlistEntry, ...]: ...
def build_watch_plan(*, holdings: Sequence[str], proxies: Sequence[str], watchlist: Sequence[WatchlistEntry],
                     trade_date: date, max_symbols: int, holdings_only: bool) -> WatchPlan: ...

class UniverseBuilder:
    def __init__(self, *, settings: TraderSettings, clock: Clock, db: DatabasePort, broker: BrokerPort,
                 calendar: MarketCalendarPort, reference: ReferenceRepo, positions: PositionRepo,
                 backfill: BarBackfiller, seed_symbols: Sequence[str]) -> None: ...
    async def refresh(self, trade_date: date, *, previous: Mapping[str, Instrument]
                      ) -> tuple[tuple[WatchlistEntry, ...], dict[str, Instrument]]: ...
    async def recheck(self, current: Mapping[str, Instrument]) -> tuple[Instrument, ...]: ...   # 상태가 바뀐 행(저장 전)
```

### 4.2 `MarketDataService`의 조립: 생성자, 구독, 시작, 루프

```python
class MarketDataService:                     # MarketDataPort 구현
    def __init__(self, *, settings: TraderSettings, clock: Clock, db: DatabasePort, events: EventPublisher,
                 broker: BrokerPort, realtime: RealtimePort, calendar: MarketCalendarPort,
                 reference: ReferenceRepo, market_repo: MarketDataRepo, positions: PositionRepo,
                 seed_symbols: Sequence[str], watch_cap: int, book_stream: bool) -> None: ...
    # RealtimeSinks 합성체(ops.md 가정 A-MKT-1)가 넘겨주는 수신자. 동기, O(1), 예외를 내지 않는다
    def on_quote(self, quote: Quote) -> None: ...
    def on_book(self, book: BookTop) -> None: ...
    def on_session_code(self, event: SessionEvent) -> None: ...
    def on_vi(self, event: ViEvent) -> None: ...
    def on_state_change(self, previous: WsState, current: WsState, reason: str | None) -> None: ...
    # 수명주기
    def subscribe(self, bus: EventBus) -> None: ...   # 시작 6단계(AppOps.subscribe_bus). 정확히 한 번
    async def start(self) -> None: ...           # 시작 11단계(AppOps.start_marketdata). 멱등
    async def run_flush(self) -> None: ...
    async def run_fallback(self) -> None: ...
    async def run_recheck(self) -> None: ...
    # 루프의 한 바퀴(루프와 테스트만 부른다)
    async def flush_once(self) -> None: ...
    async def fallback_once(self) -> None: ...
    async def recheck_once(self) -> None: ...
    # 그리고 MarketDataPort의 메서드 전부(시그니처는 core 그대로)
```

생성자는 I/O를 하지 않는다. `watch_cap < 1`이면 `ValueError`. 내부 부품(`SymbolStatusBook`, `SessionTracker`, `BarAggregator`, `BarBackfiller`, `UniverseBuilder`)을 여기서 만든다.

**`subscribe(bus)`** — `bus.subscribe(("position",), self._on_event, name="marketdata")` 한 줄이다. I/O가 없고 태스크도 만들지 않는다(소비 태스크는 버스의 것이다). 두 번째 호출은 같은 이름이라 버스가 `ContractError`로 거절한다. 처리기 `async def _on_event(self, record: EventRecord) -> None`은 `record.type == PositionUpdated.EVENT_TYPE`(`position.updated`)이면 `wake.set()`만 하고, 나머지(`position.plan_updated`)는 무시한다. payload로 판단하지 않고 원장도 읽지 않는다: 보유가 정말 달라졌는지는 깨어난 `fallback_once`가 원장과 비교해 정한다(4.11절 1단계). 그래서 신호를 잃어도 늦어질 뿐이다(다음 바퀴까지, 최대 `MARKETDATA_REST_FALLBACK_INTERVAL_S`).

조립 루트가 등록하는 루프(`ops.md`의 `LoopSpec`. 전부 `stage=11`, `restart=True`, `essential=False`. 진입 코루틴은 인자가 없고 취소로 끝난다):

| 태스크 이름 | 진입 코루틴 | 주기·계기 | 하는 일 |
|---|---|---|---|
| `marketdata.flush` | `run_flush` | `MARKETDATA_QUOTE_FLUSH_INTERVAL_S` | 스윕 + 원장 내림(4.15절). 아키텍처 12.2절의 "시세 저장" |
| `marketdata.fallback` | `run_fallback` | `MARKETDATA_REST_FALLBACK_INTERVAL_S` 또는 깨움 | 계획 맞추기(보유 변화, 스트림 복귀), VI 확인 조회, REST 보충, 폐장 뒤 일봉 확정(4.11절) |
| `marketdata.recheck` | `run_recheck` | `settings.marketdata_status_recheck_interval_s` | 종목 기준 정보 재조회(4.8절) |

```
run_flush:    while True: await clock.sleep(flush_interval); try flush_once() except StorageError → WARNING(LOG_EVERY_S에 한 번)
run_fallback: while True: wait = _fallback_wait(clock.now())
                          wait > 0이면 try await clock.wait_for(wake.wait(), wait) except TimeoutError: pass, 아니면 await clock.sleep(0)
                          wake.clear(); await fallback_once()
run_recheck:  n = settings.marketdata_status_recheck_interval_s
              while True: await clock.sleep(n if n > 0 else 3600); n > 0이면 await recheck_once()
```

`_fallback_wait(now)`(다음 보충 순환까지 남은 시간): 4.11절 3단계의 앞 세 조건(단계·상한·계획)이 안 맞으면 `interval`; 맞고 `_force_round`이거나 `_last_round_at`이 없으면 0; 아니면 `min(interval, max(0, interval - seconds_between(_last_round_at, now)))`. 깨움(VI 확인, 계획 적용, 보유 변화)으로 일찍 돈 바퀴가 순환 주기를 늦추지 않고, 기한을 다 쓴 순환 뒤에는 곧바로 다음 순환이 돈다.

`fallback_once`·`recheck_once`는 `BrokerError`와 `StorageError`를 안에서 잡는다(로그만). 그 밖의 예외는 버그이므로 올려 보내 `Supervisor`가 다시 띄우게 한다. 세 루프는 `start()`보다 먼저 떠도 된다(`ops.md`의 11단계 순서: 스트림 시작 → 루프 → `start_marketdata`) — 빈 상태에서는 할 일이 없을 뿐이다.

**`start()`** (이미 성공했으면 즉시 반환):
1. `rows = await reference.instruments()` → `_instruments`를 채우고 종목마다 `status.set_halted(...)`(4.8절. 이벤트는 내지 않는다 — 기준선).
2. `batch = await market_repo.quotes_since(0)` → 메모리에 그 종목의 시세가 없으면 `_quotes`에 넣는다(수용 절차를 타지 않는다: 수신기·봉·dirty 없음). `_rev`가 `None`이면 `batch.rev`.
3. `await self.refresh_watch_plan()`(보유 종목이 P0이라 가장 먼저 등록된다).
4. `started = True`. 어느 단계든 예외면 `started`는 거짓으로 남고 예외가 올라간다(lifecycle이 기록하고 진행한다. 다시 부르면 처음부터 한다).

정지 메서드는 없다. 루프는 취소로 끝나고 내리지 못한 시세·봉은 버린다(원장의 최신 시세는 캐시일 뿐이다).

### 4.3 캐시 자료 구조

전부 `MarketDataService`의 인스턴스 필드다. 프로세스 메모리에만 있고 재시작하면 `start()`가 다시 채운다.

| 필드 | 타입 | 상한 | 쓰는 곳 | 읽는 곳 |
|---|---|---|---|---|
| `_quotes` | `dict[str, Quote]` | 본 적 있는 종목 수(마스터 크기 이하) | `_accept_quote`, `start()` | `quote`, `ensure_quote`, 내림, 보충 대상 계산 |
| `_books` | `dict[str, BookTop]` | 같다 | `_accept_book` | `book`, `ensure_book` |
| `_instruments` | `dict[str, Instrument]` | 마스터 전체(수천) | `start()`, `refresh_universe`, `recheck_once` | 제한폭 검사, 개장 근거, `status` |
| `_status` | `SymbolStatusBook` | 계획·VI·마스터에 나온 종목 | 수신자, 스윕 | `status`, `feed_health`, 이벤트 |
| `_session` | `SessionTracker` | 하루치 | 스윕, 수신자 | `open_evidence`, `last_session_event`, 판정 문맥 |
| `_dirty` | `set[str]` | 종목 수 | `_accept_quote` | 내림(정렬해서 읽는다) |
| `_plan` / `_report` | `WatchPlan \| None` / `WatchReport \| None` | — | `set_watch_plan` | 계획 맞추기(4.11절 1단계), 보충, `feed_health` |
| `_registered` | `frozenset[str]` | `watch_cap` | `set_watch_plan`, `on_state_change`(비움) | 봉 집계 대상, 보충 대상 |
| `_watch_since` | `dict[str, datetime]` | `watch_cap` | 같다 | 낡음 판정, 봉의 partial 판정 |
| `_plan_seq`, `_need_reapply`, `_last_emitted` | `int`, `bool`, `tuple[int, int, tuple[str, ...]] \| None` | — | 4.10절 | 4.10절 |
| `_ws_state`, `_last_frame_at`, `_down_since` | `WsState`, `datetime \| None` ×2 | — | 수신자 | `feed_health`, 낡음 판정 |
| `_listeners` | `list[Callable[[Quote], None]]` | 등록 수(해제 없음) | `add_tick_listener` | `_accept_quote` |
| `_events` | `dict[str, NewEvent]` | `MAX_PENDING_EVENTS` | 스윕, 수신자, 계획 적용 | 내림 |
| `_inflight` | `dict[tuple[str, str, CallPriority], asyncio.Future[bool]]` | 진행 중인 REST 수 | `_rest_call` | `_rest_call` |
| `_rev` | `int \| None` | — | `start()`, 내림 | 내림 |
| `_wake` | `asyncio.Event` | — | 수신자, `_on_event`, 스윕, 계획 적용 | `run_fallback` |
| `_vi_confirm` | `dict[str, datetime]` | VI 보류 종목 수 | 스윕 | `fallback_once` |
| `_rest_active`, `_cursor`, `_last_round_at`, `_force_round` | `bool`, `str \| None`, `datetime \| None`, `bool` | — | `fallback_once`, `on_state_change` | `feed_health`, `fallback_once` |
| `_eod_day`, `_eod_pending` | `date \| None`, `tuple[str, ...]` | 계획 크기 | `fallback_once` | `fallback_once`(4.13절) |
| `_universe_gen`, `_last_recheck_at` | `int`, `datetime \| None` | — | `refresh_universe`, `recheck_once` | `recheck_once` |

`_events`의 키: `"status:<symbol>"`(같은 종목은 마지막 것으로 덮는다), `"plan"`(마지막 것), `"session:<일련번호>"`(덮지 않는다). 상한을 넘으면 가장 오래된 `status:` 항목부터 버리고 `WARNING` 한 줄을 남긴다.

호가는 원장에 내리지 않는다(`quotes_latest`에 호가 열이 없다). `Quote`에도 호가 필드가 없고 계약 1.x에서 바꾸지 않는다: 스트림 `quote` 프레임의 `bid1`·`ask1`은 항상 `null`이고(아키텍처 13.4절), 호가는 `MarketDataPort.book()`으로만 읽는다.

### 4.4 수신 경로와 시세 수용

| 수신자 | 동작 (전부 동기. 본문 전체를 `try/except Exception`으로 감싸 `ERROR` 로그 `marketdata_sink_error`만 남긴다 — 브로커의 분배 루프로 예외가 새면 안 된다) |
|---|---|
| `on_quote(q)` | `_last_frame_at = q.received_at`; `_accept_quote(q)` |
| `on_book(b)` | `_last_frame_at = b.received_at`; `_accept_book(b)` |
| `on_vi(e)` | `_last_frame_at = e.received_at`; `status.ensure([e.symbol])`; `status.on_vi(e)`가 참이면 상태 이벤트를 큐에 넣는다(4.7절) |
| `on_session_code(e)` | `_last_frame_at = e.received_at`; `session.on_session_event(e)`(4.9절) |
| `on_state_change(prev, cur, reason)` | `_ws_state = cur`. `prev is LIVE and cur is not LIVE`: `_down_since = clock.now()`, `_registered = frozenset()`, `_watch_since.clear()`, `aggregator.mark_gap()`, `_force_round = True`, `wake.set()`. `cur is LIVE`: `_down_since = None`, `_need_reapply = True`, `wake.set()` |

버스에서 구독하는 토픽은 `position` 하나다(4.2절). `broker.stream_state`는 구독하지 않는다 — `on_state_change`가 같은 사실을 더 먼저 준다.

**`_accept_quote(q) -> bool`** (WS 수신과 REST 응답이 같은 길을 탄다):

1. `inst = _instruments.get(q.symbol)`. 제한폭 검사 대상이면(아래) `inst.lower_limit`에서 `LIMIT_SLACK_TICKS`틱 아래 ~ `inst.upper_limit`에서 그만큼 위(`market.ticks.add_ticks`. 1원 아래로는 내려가지 않는다) 밖의 가격은 **버린다**: `status.ensure`, `status.on_bad_price(q.symbol)`, `WARNING`(`event="quote_out_of_band"`, 종목당 하루 한 번), `False`.
2. 캐시에 더 늦게 받은 값이 있으면(`cached.received_at > q.received_at`) 버리고 `False`(늦게 도착한 REST 응답이 틱을 덮지 않는다).
3. `_quotes[q.symbol] = q`; `_dirty.add(q.symbol)`; `status.ensure`; `status.on_quote(q)`.
4. `q.source is QuoteSource.WS`이고 판정 문맥(스윕이 갱신한 오늘의 세션)이 있으면: `session.on_tick(q, inst가 오늘 것이면 inst 아니면 None)`; `q.symbol in _registered`이면 `aggregator.on_tick(q, session, watched_since=_watch_since[q.symbol])`.
5. `_listeners`를 등록 순서대로 부른다. 수신기의 예외는 `WARNING`(`event="tick_listener_error"`, `LOG_EVERY_S`에 한 번)으로 남기고 삼킨다. **수용된 시세는 WS든 REST든 전부 전달한다**(`Quote.source`로 구분된다).
6. `True`.

제한폭 검사 대상 = `inst`가 있고 `inst.as_of`가 오늘이고 `inst.instrument_class is STOCK`이고 `upper_limit`·`lower_limit`이 둘 다 있다. ETF·ETN(배수형은 폭이 다르고 가려낼 표시가 없다)과 기준 정보가 없거나 어제 것인 종목은 검사하지 않는다 — 가격 0은 `Quote` 모델이 이미 막는다. 이것이 아키텍처 6.2절 `Quote` 행의 "제한폭 밖이면 만들지 않고 stale로 표시"의 구현이다(브로커 어댑터는 제한폭을 모른다. `broker.md` 가정 A-M1).

**`_accept_book(b)`**: 캐시에 더 늦게 받은 값이 없으면 `_books[b.symbol] = b`. 그 밖의 처리는 없다(단일가·VI 구간의 뒤집힌 호가는 어댑터가 이미 버린다).

동기 조회 `quote`·`book`은 사전 조회 한 번이다. `add_tick_listener(cb)`는 목록에 덧붙인다(같은 콜백을 두 번 넣으면 두 번 불린다).

### 4.5 신선도

시각은 고치지 않는다: `Quote.received_at`은 어댑터가 받은 순간의 업무 시계 값 그대로다(api의 `quote_is_stale`도 이 값으로 계산한다. `api.md` 가정 A-MD-02). 나이 = `seconds_between(received_at, now)`.

**`is_stale`** — `SymbolStatus.stale`의 정의(위에서부터 첫 일치):

| # | 조건 | 결과 | 이유 |
|---|---|---|---|
| 1 | `bad_price` | 참 | 마지막으로 온 값이 제한폭 밖이었다(다음에 수용되는 시세가 푼다) |
| 2 | `ctx.judge`가 거짓(단계가 `CONTINUOUS`가 아니거나 캘린더 없음) | 거짓 | 접속매매 밖에서는 틱이 없는 것이 정상이다. 주문 게이트가 따로 막는다 |
| 3 | `last_tick_at`이 있고 `ctx.down_since`가 있고 `last_tick_at < ctx.down_since` | 참 | 스트림이 끊긴 뒤 갱신되지 않은 값(아키텍처 8.4절 "시세 stale 표시") |
| 4 | `last_tick_at`이 있다 | `seconds_between(max(last_tick_at, open_at + STALE_OPEN_GRACE_S), now) > stale_after_s` | 무틱 허용 시간. 개장 직후 45초까지는 어제 값이어도 낡았다고 하지 않는다 |
| 5 | `last_tick_at`이 없다 | `seconds_between(max(open_at + STALE_OPEN_GRACE_S, watch_since[symbol](있으면)), now) > stale_after_s` | 막 등록한 종목은 문턱만큼 기다린다 |

`last_tick_at`은 마지막으로 **수용된** 시세의 `received_at`이다(WS·REST 공통). 그래서 스트림이 끊긴 동안 REST 보충이 10초마다 닿는 종목은 신선하고, 닿지 못하는 종목은 낡는다.

- **`status(symbol)`**: `status.has(symbol)`도 아니고 `_instruments`에도 없으면 `None`. 아니면 `status.view(symbol, now=clock.now(), ctx=현재 문맥)` — `stale`을 **부르는 순간의 시각으로** 계산해 `SymbolStatus(symbol, vi_hold_until, halted, stale, last_tick_at)`를 돌려준다(스윕 주기만큼 늦지 않다. 문맥은 스윕이 갱신하고, 첫 스윕 전에는 `judge=False`다). 항목이 없고 마스터에만 있는 종목은 `halted`만 마스터에서 읽는다.
- **`feed_health()`**: `FeedHealth(ws_state=_ws_state, last_frame_at=_last_frame_at, watched=len(_registered), stale_symbols=선택 종목 가운데 지금 stale인 수, rest_fallback_active=_rest_active)`. 계획이 없으면 `watched = stale_symbols = 0`.
- 낡음의 변화만으로는 이벤트를 내지 않는다(4.15절). 소비자는 `status()`·`feed_health()`를 읽는다: 에이전트의 `fresh` 판정과 stale 비율 게이트(`agent.md`), heartbeat. 주문 직전의 나이 한도(`RISK_MAX_QUOTE_AGE_*`)는 호출자가 `ensure_quote`·`ensure_book`의 `max_age_s`로 건다.

### 4.6 `ensure_quote` / `ensure_book`

**`ensure_quote(symbol, max_age_s, *, priority, deadline_at)`**:
1. `now = clock.now()`. 캐시가 있고 나이 `<= max_age_s`면 그대로 반환(브로커 호출 0건).
2. `deadline_at`이 있고 `now >= deadline_at`이면 `MarketDataStale(symbol, age_s=나이 또는 None)`.
3. `await self._rest_call("quote", symbol, priority, deadline_at)`(아래). 실패해도 예외는 나지 않는다.
4. 캐시를 **다시** 본다(그 사이 WS 틱이 왔을 수 있다). 나이 `<= max_age_s`면 반환, 아니면 `MarketDataStale(symbol, age_s=…)`.

`ensure_book`은 `_books`·`"book"`으로 같은 절차다. 두 메서드가 내는 예외는 `MarketDataStale`과 `CancelledError`뿐이다(모르는 종목·브로커 오류·제한폭 밖 값 전부 `MarketDataStale`). 재시도하지 않는다 — 조회 재시도의 주인은 `CallRunner`다(아키텍처 5.10절).

**`_rest_call(kind, symbol, priority, deadline_at) -> bool`** (`kind`는 `"quote"` 또는 `"book"`. 반환값은 "수용됨". 보충·VI 확인도 이것을 쓴다):

1. `key = (kind, symbol, priority)`. `_inflight`에 있으면 **합류**: `await clock.wait_for(asyncio.shield(fut), 남은 시간)` — 남은 시간은 `deadline_at`까지, 없으면 `settings.kiwoom_query_total_timeout_s`. `TimeoutError`면 `False`.
2. 없으면 **주도**: `fut = loop.create_future()`를 `_inflight[key]`에 넣고 `broker.get_quote(symbol, priority=priority, deadline_at=deadline_at)`(또는 `get_book`)를 기다린다.
3. 성공: `_accept_quote`/`_accept_book`의 결과를 `fut.set_result(...)`하고 반환. `BrokerError`: `fut.set_result(False)`, `WARNING`(`event="rest_topup_failed"`, `LOG_EVERY_S`에 한 번), `False`. 오류 종류는 `self._last_rest_error`에 남긴다(보충 순환이 중단 여부를 본다).
4. `finally`: `_inflight.pop(key)`. 취소되면(`CancelledError`) `fut`가 미완이면 `set_result(False)`하고 다시 올린다 — 합류자는 `False`를 받는다.

우선순위가 다르면 따로 나간다(주문 경로의 `HIGH` 호출이 보충의 `NORMAL` 호출 뒤에 줄 서지 않는다). 같은 종목·같은 우선순위의 동시 호출은 한 번만 나간다. 락을 쥔 채 네트워크를 기다리는 곳은 없다.

### 4.7 VI 보류

고정된 정책(아키텍처 결정 D26, F21): VI 프레임은 종류와 무관하게 그 종목의 신규 주문을 멈추고, 프레임마다 보류가 늘어난다. `ViEvent.state`는 분기에 쓰지 않는다(어댑터는 언제나 `UNKNOWN`을 준다. `broker.md` 가정 A-M1).

공개값 `SymbolStatus.vi_hold_until`의 불변식: **한 번 공개한 시각이 지나기 전에는 보류를 풀지 않는다**(값을 `None`으로 되돌리거나 앞당기지 않는다). 그래서 "보류 뒤 재평가" 시각은 언제나 공개된 `vi_hold_until` 이상이다(`testing.md` S14).

종목별 상태: `until`(공개값), `deadline`(시한), `confirm_asked`, `last_ws_tick_at`(수용된 WS 틱의 `received_at`. `on_quote`가 `source is WS`일 때만 갱신). 기호: `r = event.received_at`, `H = MARKETDATA_VI_HOLD_S`, `T = MARKETDATA_VI_HOLD_TIMEOUT_S`, `lead = max(VI_DECIDE_LEAD_S, 2 × 내림 주기)`, "신선한 틱" = `last_ws_tick_at`이 있고 그 나이가 `VI_FRESH_TICK_S` 이하.

| 계기 | 조건 | 동작 | 공개값 변화 |
|---|---|---|---|
| `on_vi(event)` | 언제나 | `until = max(until, r + H, release_at*)`; `deadline = max(deadline, r + T, until)`; `confirm_asked = False` | 바뀌면 참 |
| `sweep_vi(now)` | `now >= until` | `until = deadline = None`(보류 끝) | 참 |
| `sweep_vi(now)` | `until - lead <= now < until`이고 `until < deadline`이고 신선한 틱이 없다 | `until = min(until + VI_EXTEND_STEP_S, deadline)` | 참 |
| `sweep_vi(now)` | `until == deadline`이고 `now >= deadline - VI_CONFIRM_LEAD_S`이고 신선한 틱이 없고 `confirm_asked`가 거짓 | `confirm_asked = True`; 그 종목을 "REST 확인" 목록에 넣는다 | — |

`release_at*`: `event.release_at`이 있고 `r < release_at <= r + VI_RELEASE_AT_MAX_S`일 때만 쓴다(그 밖의 값은 무시하고 `WARNING`). 표의 `max`에서 `None`은 가장 이른 시각으로 본다.

흐름 예(H=150, T=180, 프레임 시각 t0): 유동적인 종목은 단일가가 끝난 뒤 틱이 이어지므로 t0+148초의 판단에서 연장하지 않고 t0+150초 스윕에서 풀린다(이벤트 2건: 보류, 해제). 틱이 없는 종목은 160 → 170 → 180초로 늘고, t0+175초에 REST 확인 한 번, t0+180초에 **REST 성패와 무관하게** 풀린다(이벤트 최대 5건). 시한에서 무조건 푸는 이유: 보류된 청산이 끝없이 미뤄지면 안 되고, 풀린 뒤에도 주문은 시세 나이 한도(`ensure_quote`)를 통과해야 나간다.

REST 확인: 스윕이 받은 종목을 `_vi_confirm[symbol] = deadline`에 넣고 `wake.set()`. `fallback_once`가 종목 코드순으로 `_rest_call("quote", symbol, CallPriority.HIGH, deadline)`을 부르고 지운다. REST 시세는 캐시와 `last_tick_at`을 갱신하지만 `last_ws_tick_at`은 건드리지 않는다(단일가 중의 REST 값은 거래 재개의 증거가 아니다).

공개값이 바뀔 때마다 `market.symbol_status` 한 건을 큐에 넣는다(4.15절). 모르는 종목(계획 밖)의 VI 프레임도 항목을 만들어 같은 절차를 탄다. 거래일이 바뀌면 `reset_day()`가 VI 상태를 지운다(이벤트 없음).

### 4.8 거래정지

`halted = (not instrument.tradable) or (InstrumentFlag.TRADING_HALT in instrument.flags)`. 기준 정보가 없는 종목은 `False`(모른다). 값의 출처는 종목 기준 정보뿐이다 — 실시간 수신자에는 정지 신호가 없다.

| 언제 | 무엇으로 | 이벤트 |
|---|---|---|
| `start()` | 원장의 `instruments` | 없음(기준선) |
| `refresh_universe` 뒤 | 새로 받은 마스터 | 바뀐 종목마다 1건 |
| 장중 `recheck_once` | 다시 받은 마스터 | 바뀐 종목마다 1건 |

**`recheck_once()`**:
1. `SessionTracker.phase()`가 `CONTINUOUS`가 아니거나 `_plan`이 없으면 끝.
2. `gen = _universe_gen`. `changed = await universe.recheck(_instruments)` — `UniverseBuilder.recheck`는 `list_instruments(KOSPI)`, `list_instruments(KOSDAQ)`를 차례로(각각 `deadline_at = now + MASTER_DEADLINE_S`) 받아, 캐시의 같은 종목과 `tradable`·`flags`·`name`이 다른 행을 `cached.model_copy(update={"tradable": …, "flags": …, "name": …})`로 만들어 종목 코드순으로 돌려준다(`prev_close`·제한폭·`as_of`는 캐시 값 유지 — 장중 마스터의 기준가 의미가 미확인이다. 10절 Q5). 캐시에 없던 종목은 무시한다(다음 `refresh_universe`가 넣는다).
3. `BrokerError`면 `WARNING`(`event="status_recheck_failed"`) 후 끝(다음 주기에 다시).
4. `gen != _universe_gen`이면(그 사이 `refresh_universe`가 끝났다) 버리고 끝.
5. `changed`가 있으면 한 트랜잭션 `reference.upsert_instruments(tx, changed)` → 커밋 뒤 `_instruments` 갱신, 종목마다 `status.set_halted(...)`가 참이면 상태 이벤트를 큐에. `_last_recheck_at = now`.

정지가 풀리는 것도 같은 길로 감지된다(`halted=False` 이벤트). 감지 지연은 최대 `MARKETDATA_STATUS_RECHECK_INTERVAL_S` + 조회 시간이다. 그 사이의 방어선은 시세 나이 한도(틱이 끊긴다)와 브로커의 거부다. 실서버에서 전체 마스터 재조회가 너무 무거우면 운영자가 그 설정을 늘리거나 0으로 끈다.

### 4.9 세션 단계 판정과 개장 근거

**결정: 단계는 캘린더와 시계만으로 정한다. 장운영 신호는 단계를 바꾸지 않는다.** 신호의 코드 표가 확인되지 않았고(아키텍처 19.2절 17번), 주문 게이트·작업 일정·세션 시각이 전부 `MarketCalendarPort`에 묶여 있어 기준이 둘이면 서로 어긋난다.

| 질문 | 답의 근거 | 쓰는 곳 |
|---|---|---|
| 지금 어느 단계인가 | `calendar.phase(now)` | 모든 소비자가 캘린더 포트를 직접 부른다. 시세 서비스는 변화를 이벤트로 알릴 뿐이다 |
| 오늘 실제로 개장했는가 | 개장 근거(아래) | `ops.md`의 `market_open_check`·가드 G7 |
| 신호와 캘린더가 다르면 | 캘린더를 따르고 `WARNING`(`event="session_phase_mismatch"`, 코드·거래일당 한 번) | 진단 |

**`SessionTracker.observe(now)`** (스윕마다): `today = trade_date_of(now)`; `phase = calendar.phase(now)`, `session = calendar.session(today)`. `CalendarMissing`이면 둘 다 `None`으로 두고 `None`을 돌려준다(이벤트 없음. 캘린더 없음의 처리는 `ops.md`). 이전 관측값과 `phase`가 다르면 `SessionChanged(phase=phase, trade_date=today)`를 돌려준다 — 단, 프로세스의 첫 관측과 `None`에서 벗어나는 관측은 기준선이라 `None`. 세션 시각은 캐시하지 않는다(운영자가 캘린더를 고치면 다음 스윕에 반영된다).

**개장 근거** (`open_evidence(trade_date)`는 메모리만 읽는다. 거래일별로 종류마다 첫 것만 기록하고, `FIRST_TICK`이 있으면 그것을, 없으면 `SESSION_SIGNAL`을, 둘 다 없으면 `None`을 준다):

| 종류 | 기록 조건 (전부 만족) | `OpenEvidence.at` |
|---|---|---|
| `FIRST_TICK` | 수용된 **WS** 틱 · `session.open <= quote.at`이고 `session.open <= quote.received_at < session.close` · **가격이 움직였다**: `quote.change_pct`가 있고 0이 아니다, 또는 오늘 것인 `instrument.prev_close`가 있고 `quote.price`와 다르다, 또는 개장 뒤 그 종목에서 처음 본 가격과 다르다 | `quote.at` |
| `SESSION_SIGNAL` | `event.phase is SessionPhase.CONTINUOUS` · `session.open - skew_margin_s <= event.received_at < session.cont_end`(신호와 캘린더가 일치) | `event.exchange_time or event.received_at` |

"가격이 움직였다"를 요구하는 이유: 캘린더가 개장 시각을 틀리게 알고 있는 날(예: 실제는 10:00 개장인데 행은 09:00)에는 장 시작 전 종가 매매의 체결이 기준가 그대로 찍힌다. 그것을 개장으로 오인하지 않는다. 정상일에는 시가가 기준가와 다른 종목이 감시 종목 가운데 곧 나온다.

`on_session_event`는 신호를 `last_event`에 담고(→ `last_session_event()`), 위 조건이면 근거로 기록하고, `event.phase`가 있고 `calendar.phase(event.received_at)`와 다르며 가장 가까운 단계 경계에서 `SESSION_MISMATCH_TOLERANCE_S`보다 멀면 경고한다. 그 밖의 효과는 없다.

`market.session_changed`는 단계가 바뀐 스윕의 내림 트랜잭션에 실린다(지연 ≤ 내림 주기). 구독자(stops, `OrderManager`)에게는 깨움 신호일 뿐이다.

### 4.10 감시 계획

**`refresh_watch_plan(*, holdings_only=False)`**:
1. `today = trade_date_of(clock.now())`; `held = [p.symbol for p in await positions.open_positions()]`(종목 코드순).
2. `rows = ()`(`holdings_only`) 또는 `await reference.watchlist()`.
3. `plan = build_watch_plan(holdings=held, proxies=settings.agent_regime_proxies, watchlist=rows, trade_date=today, max_symbols=watch_cap, holdings_only=holdings_only)`.
4. `return await self.set_watch_plan(plan)`.

**`build_watch_plan`** (순수):

| 묶음 | 내용 | 순서 |
|---|---|---|
| `p0_holdings` | `holdings` | 받은 순서(종목 코드순) |
| `p1_regime` | `proxies` | 설정 순서 |
| `p2_candidates` | `watchlist` 가운데 `trade_date`가 같고 `role is WatchRole.TRADE`인 행 | `rank` 오름차순 |
| `p3_rest` | `watchlist` 가운데 `trade_date`가 같은 나머지 행(예: 오늘 청산해서 보유가 아니게 된 `HOLDING` 행 — 사후 평가가 분봉을 쓴다) | `rank` 오름차순 |

`holdings_only`면 P0만 채운다. 다른 거래일의 행은 무시한다(장전 작업이 실패한 날에는 P0·P1만 남는다 — 닫힌 쪽). 중복 제거와 상한 자르기는 `WatchPlan.ordered()`·`selected()`가 한다: **상한(`watch_cap`)을 넘으면 P3의 뒤부터, 그다음 P2의 뒤(순위가 낮은 후보)부터 떨어지고 P0은 마지막까지 남는다.** 기본값이면 `TRADE` 40 + 대용 2 + 보유 ≤ 5로 상한 100 안이다. 에이전트는 계획을 고치지 않는다(`agent.md` 가정 A-MD-2).

**`set_watch_plan(plan)`**:
1. `_plan = plan`; `seq = _plan_seq = _plan_seq + 1`; `status.ensure(plan.ordered())`.
2. `report = await realtime.set_subscriptions(plan)`(예외를 내지 않는다. `LIVE`가 아니면 `registered=()`가 온다. `broker.md` 7.5절).
3. `seq != _plan_seq`이면(더 새로운 호출이 있다) 메모리를 고치지 않고 `report`만 돌려준다.
4. 반영: `new = frozenset(report.registered)`. 새로 들어온 종목은 `_watch_since[s] = clock.now()`, 빠진 종목은 `_watch_since`에서 지우고 `aggregator.drop(...)`. `_registered = new`; `_report = report`.
5. 이벤트: `_ws_state is not LIVE`이면 내지 않는다(등록된 것이 없다. 복귀 뒤의 적용이 실제 결과를 낸다). `LIVE`면 `triple = (len(report.registered), len(report.dropped), report.rejected)`; `triple != _last_emitted`이거나 `_need_reapply`가 서 있으면(= `LIVE` 복귀 뒤 첫 적용) `WatchPlanApplied(registered=triple[0], dropped=triple[1], rejected=triple[2])`를 키 `"plan"`으로 큐에 넣고 `_last_emitted = triple`, `_need_reapply = False`.
6. `wake.set()`(탈락·거부된 P0·P1을 REST가 맡아야 한다). `report`를 돌려준다.

같은 계획을 다시 넣으면 프레임도 이벤트도 없다(멱등). **`LIVE` 복귀 뒤 재적용**: `on_state_change`가 `_need_reapply`를 세우고, `fallback_once`의 첫 단계가 `_ws_state is LIVE`이고 `_need_reapply`가 아직 서 있으면 `set_watch_plan(_plan)`을 한 번 부른다 — 어댑터는 재연결 때 로컬 상태로 스스로 재등록하므로 프레임은 나가지 않고, 이번 연결의 실제 등록·거부 결과만 돌아온다. 이때는 결과가 전과 같아도 이벤트를 낸다(`testing.md` S03: 복귀 뒤 `market.watch_plan_applied` 1건 이상).

**장중에 보유가 바뀌면**(매수 체결, 대사의 외부 보유 입양, 전량 청산) `fallback_once`의 첫 단계가 **P0만** 지금의 보유로 바꾼 계획을 적용한다(4.11절). P1~P3은 지금 계획의 것을 그대로 쓴다 — `close` 뒤의 보유 전용 계획에 후보가 되살아나지 않고, 작업이 부른 `refresh_watch_plan`과 겹쳐도 새 후보 목록을 옛것으로 덮지 않는다.

| 보유의 변화 | 계획 |
|---|---|
| 후보를 샀다 | P2에서 P0으로 올라간다(P2의 행은 남고 `ordered()`가 중복을 없앤다) |
| 대사가 계획에 없던 종목을 입양했다 | 유니버스 밖이라도 P0으로 등록된다: 틱·호가·분봉·REST 보충을 받는다. 과거의 일봉은 다음 거래일의 `refresh_universe`가 채운다(8절) |
| 전량 청산했다 | 오늘의 `watchlist` 행이 있으면 P2·P3에 남고, 없으면(유니버스 밖에서 입양했던 종목) 계획에서 빠진다 |
| 수량만 바뀌었다(부분 체결) | 그대로다. 적용하지 않는다 |

`LIVE`에서 P2 ↔ P0으로 옮긴 종목은 어댑터가 해제한 뒤 다시 등록하므로(`broker.md` 7.5절) 그 사이의 틱이 잠깐 빌 수 있다. `WatchReport.registered`에 계속 있으므로 감시가 이어진 것으로 치고 `_watch_since`와 형성 중인 봉을 그대로 둔다.

거부된 종목(`rejected`)은 그 연결에서 다시 시도하지 않는다(어댑터 규칙). P0·P1이면 REST 보충 대상이 되고, P2·P3이면 시세가 없어 낡은 종목으로 남는다(에이전트가 후보에서 뺀다).

### 4.11 REST 보충 순환 (`fallback_once`)

**`fallback_once()`** (순서대로. 단계마다 `BrokerError`·`StorageError`를 잡아 로그만 남기고 다음 단계로 간다):

1. **계획 맞추기**(`_plan`이 있을 때만. 4.10절):
   a. 보유: `held = tuple(p.symbol for p in await positions.open_positions())`. 이어서 `await` 없이 `_plan.p0_holdings`와 비교해 다르면 `await self.set_watch_plan(_plan.model_copy(update={"p0_holdings": held}))`. 버스 신호가 있었는지 묻지 않고 **바퀴마다** 한다.
   b. 복귀: a가 `StorageError`로 끝났더라도, `_need_reapply and _ws_state is LIVE`이면 `await self.set_watch_plan(_plan)`(a가 이미 적용했으면 `_need_reapply`가 내려가 있다).
2. **VI 확인**: `_vi_confirm`의 종목(코드순)마다 4.7절의 REST 확인.
3. **보충**: 다음을 전부 만족하면 한 순환을 돈다 — `SessionTracker.phase() is CONTINUOUS`, `MARKETDATA_REST_FALLBACK_MAX_SYMBOLS > 0`, `_plan`이 있다, (`_force_round`이거나 `_last_round_at`이 없거나 그로부터 `MARKETDATA_REST_FALLBACK_INTERVAL_S` 이상 지났다). 단계가 `CONTINUOUS`가 아니면 `_rest_active = False`.
4. **일봉 확정**: 4.13절의 조건이면 `capture_today`.

어떤 값이 REST 대상인가:

| 상황 | 시세가 REST 대상인 종목 | 호가가 REST 대상인 종목 |
|---|---|---|
| 스트림이 `LIVE`가 아니다 | 계획의 모든 종목 | 계획의 모든 종목 |
| `LIVE`, `book_stream` 참 | 등록되지 않은(탈락·거부) P0·P1 | 등록되지 않은 P0·P1 |
| `LIVE`, `book_stream` 거짓 | 등록되지 않은 P0·P1 | 계획의 모든 종목 |

"필요" = 캐시에 값이 없거나 `received_at`이 `interval`(보충 주기)보다 오래됐다.

한 순환:

1. `start = clock.now()`; `_force_round = False`; `_last_round_at = start`; `round_deadline = start + interval`.
2. 대상 종목 = REST 대상인 값 가운데 필요한 것이 하나라도 있는 종목. **P0 먼저**(계획 순서), 이어서 나머지를 계획 순서(P1 → P2 → P3)의 목록에서 `_cursor` 다음 종목부터 돌려 가며 채워 합계 `MARKETDATA_REST_FALLBACK_MAX_SYMBOLS`개까지. `_rest_active = bool(대상)`.
3. 1차(시세): 대상 순서대로, 시세가 REST 대상이고 아직 필요하면 `await _rest_call("quote", symbol, CallPriority.NORMAL, round_deadline)`.
4. 2차(호가): 같은 순서로, 호가가 REST 대상이고 아직 필요하면 `_rest_call("book", …)`.
5. 호출 전마다 `clock.now() >= round_deadline`이면 순환을 끝낸다. 실패한 호출의 오류가 `BrokerRateLimited`·`BrokerUnavailable`·`BrokerMaintenance`·`BrokerAuthExpired`·`BrokerAuthFatal`이면 순환을 끝낸다(유량·차단기·인증이 멈추라고 한 것이다). 그 밖의 오류(`BrokerRejected`, `WireContractError` 등)는 다음 호출로 간다.
6. `_cursor` = 이번 순환에서 한 번이라도 호출한 마지막 비-P0 종목(없으면 그대로). 닿지 못한 종목은 다음 순환이 이어받는다.

성질: 호출은 한 번에 하나다. 보유 종목의 시세는 매 순환(10초)의 맨 앞에서 갱신되어 `MARKETDATA_STALE_AFTER_S`(15초) 안에 머문다(F15의 "보유 종목 REST 보충"). 장중에 생긴 보유도 같다: 1단계가 순환보다 먼저 P0을 맞추므로 늦어도 다음 순환부터 맨 앞이다. 모의 서버의 조회 한도(약 초당 1건)에서는 한 순환이 9건 안팎에서 기한에 걸린다 — 스트림이 끊긴 동안에는 사실상 시세만 돌고, 주문에 쓸 호가는 호출자의 `ensure_book`(`HIGH`)이 그때 받는다. 호가 실시간을 끈 환경(`book_stream`이 거짓. 설정 `KIWOOM_WIRE_WS_USE_BOOK_STREAM`)에서는 2차가 캐시의 호가를 대는 유일한 길이다(에이전트의 `fresh`는 호가가 캐시에 있기를 요구한다). 접속매매 밖에서는 보충하지 않는다.

### 4.12 1분봉 집계 (`BarAggregator`)

입력은 **등록 종목의 수용된 WS 틱**뿐이다(REST 시세는 봉에 넣지 않는다). 종목별 상태: 형성 중인 봉 하나(`start_at`, `open`, `high`, `low`, `close`, `volume`, `partial`)와 마지막 누적 거래량 `last_cum`.

**`on_tick(q, session, *, watched_since)`**:
1. 대상 시각: `session.open <= q.at < session.close + CLOSE_PRINT_GRACE_S`가 아니면 무시(장 시작 전 체결 제외, 종가 단일가 체결은 포함).
2. `bucket = q.at`의 초·마이크로초를 0으로(분의 시작. `Bar.start_at`).
3. 거래량 증분: `q.volume`이 `None`이면 0. 아니면 `prev = last_cum`(없으면: `watched_since <= session.open`이면 0, 아니면 "모름"); `prev`가 모름이거나 `q.volume < prev`면 증분 0, 아니면 `q.volume - prev`. `last_cum = q.volume`.
4. 형성 중인 봉과 비교:

| 경우 | 동작 |
|---|---|
| 봉이 없다 | 새 봉(`open = high = low = close = q.price`, `volume = 증분`, `partial = watched_since > bucket`) |
| `bucket == start_at` | `high`/`low`/`close` 갱신, `volume += 증분` |
| `bucket > start_at` | 형성 중인 봉을 **마감**하고 새 봉 |
| `bucket < start_at` | 늦은 틱: `late_ticks += 1`, 가격은 버린다(3번의 `last_cum` 갱신은 유지) |

- **마감**: `Bar(symbol, interval=BarInterval.MIN_1, start_at, open, high, low, close, volume, turnover_krw=None, complete=not partial)`를 대기열에 넣는다. 대기열이 `MAX_PENDING_BARS`를 넘으면 가장 오래된 것을 버리고 `dropped_bars += 1`.
- **`close_due(now)`**(스윕마다): `now >= start_at + 60초 + BAR_CLOSE_GRACE_S`인 봉을 마감한다(다음 분에 틱이 없어도 닫힌다).
- **`mark_gap()`**(스트림 단절): 형성 중인 봉 전부 `partial = True`, 모든 `last_cum`을 지운다(단절 동안의 거래량을 다음 봉에 몰아 넣지 않는다). 재연결 뒤에는 `watched_since`가 새 시각이라 그 분의 봉도 partial이다.
- **`drop(symbols)`**: 그 종목의 형성 중인 봉을 partial로 마감하고 `last_cum`을 지운다.
- 틱이 없는 분에는 봉을 만들지 않는다(빈 봉으로 메우지 않는다). 소비자는 `start_at`으로 정렬된 듬성한 열을 받는다.
- `turnover_krw`는 틱으로 만든 봉에서 언제나 `None`이다(틱의 거래대금 단위가 미확인이다).
- partial 봉도 `complete=False`로 저장한다(차트에는 보이고 지표에는 쓰이지 않는다). 단 `backfill.covered_until(symbol)`이 그 `start_at` 이상이면 내리지 않고 버린다(REST로 채운 완결 봉을 덮지 않는다).

**`bars(symbol, interval, n)`** (포트): `n <= 0`이면 `()`. `DAY_1`은 `market_repo.bars(symbol, DAY_1, n)` 그대로. `MIN_1`은 `market_repo.bars(symbol, MIN_1, n)`에 메모리의 그 종목 봉(대기열 + 형성 중인 봉)을 `start_at` 기준으로 덮어 합치고(메모리가 이긴다) 마지막 `n`개를 오래된 것부터 준다. 브로커를 부르지 않는다.

메모리에는 "형성 중인 봉 + 아직 내리지 않은 봉"만 있다. 봉의 저장소는 원장이다(`bars` 표, 1분봉 보존 기간 `RETENTION_BARS_1M_DAYS`).

### 4.13 백필과 폐장 뒤 일봉 확정 (`BarBackfiller`, `backfill_bars`)

**`MarketDataService.backfill_bars(symbols=None)`**: 대상 = `symbols`가 있으면 `sorted(symbols)`, 없으면 `unique_in_order(보유 종목 + AGENT_REGIME_PROXIES + 오늘 날짜의 watchlist 행(rank 순))`. `return await backfill.run(대상)`.

**`run(symbols)`**:
1. 이미 도는 중이면 0을 돌려준다. `today = trade_date_of(clock.now())`; `budget_deadline = clock.now() + BACKFILL_BUDGET_S`; `consecutive = 0`; `count = 0`.
2. 종목마다 차례로: `clock.now() >= budget_deadline`이면 중단(`WARNING`: 남은 종목 수). `deadline = min(clock.now() + REST_BAR_DEADLINE_S, budget_deadline)`.
3. `ensure_daily` → `ensure_minute`. 두 호출은 **따로** 감싼다(한쪽의 실패가 다른 쪽을 막지 않는다). 둘 중 하나라도 원장에 행을 썼으면 `count += 1`; 브로커 호출이 성공하면 `consecutive = 0`.
4. `BrokerRejected`·`WireContractError` → 그 호출만 건너뛴다(`consecutive`는 그대로). 그 밖의 `BrokerError` → `consecutive += 1`; `BACKFILL_MAX_CONSECUTIVE_FAILURES`에 닿으면 중단.
5. `count`를 돌려준다. `StorageError`와 `CancelledError`는 올린다. 브로커 오류는 올리지 않는다(작업 단계는 성공으로 끝나고 부족분은 로그와 반환값에 남는다).

**`ensure_daily(symbol, *, today, deadline_at)`** → 오늘 이전의 완결 일봉(오래된 것부터, 최대 `MARKETDATA_DAILY_BACKFILL_BARS`개):
1. `rows = await market_repo.bars(symbol, DAY_1, want + 1)` 가운데 `complete`이고 `start_at`이 오늘 KST 0시 이전인 것 = `done`.
2. **충분**: 오늘 이미 이 종목을 받았다(메모리 표시), 또는 `done`의 마지막 봉의 날짜가 `calendar.prev_open_day(today)` 이상이고 `len(done) >= ADV_WINDOW`. 그러면 `done[-want:]`를 돌려준다(REST 0건). `CalendarMissing`이면 충분하지 않다고 본다.
3. 아니면 `bars = await broker.get_daily_bars(symbol, want, deadline_at=deadline_at)`. `complete=True`인 봉만 남긴다(오늘 봉은 어댑터가 언제나 미완결로 준다. `broker.md` 가정 A-M2). `turnover_krw`가 `None`인 봉은 `((high + low + close) // 3) * volume`으로 **추정해 채운다**(실행당 한 번 `WARNING`, `event="daily_turnover_estimated"`. 유동성 순위와 피처가 이 값을 쓴다. 10절 Q7).
4. 한 트랜잭션 `market_repo.upsert_bars(tx, bars)` → 오늘 받았다고 표시 → 오늘 이전의 완결 봉을 돌려준다.

**`ensure_minute(symbol, *, today, deadline_at)`** → 쓴 행 수:
1. 오늘 이미 받았으면 0.
2. 장 시작 전(`clock.now() < session.open`, 세션이 없으면 전으로 본다)이고 원장의 가장 최근 1분봉이 `calendar.prev_open_day(today)` 이후의 것이면 0(REST 0건).
3. `bars = await broker.get_minute_bars(symbol, MARKETDATA_MINUTE_BACKFILL_BARS, deadline_at=deadline_at)`. `complete=True`만 한 트랜잭션으로 저장. `covered_until[symbol]` = 저장한 마지막 `start_at`. 오늘 받았다고 표시.

`pre_market`의 `backfill` 단계는 장중이면 건너뛴다(`ops.md`). 그래서 **장중에 처음 뜬 날에는 그 시각 이전의 분봉이 없다**(일봉은 `refresh_universe`가 채운다) — v1의 한계이며(8절), 틱 집계가 그 뒤를 쌓는다. 분봉의 시각 표지가 시작인지 끝인지는 어댑터의 가정(A-M2)을 따른다(10절 Q1).

**폐장 뒤 일봉 확정** (`fallback_once` 4단계). 결과 라벨의 `CLOSE` 기준이 그날의 완결 일봉을 원장에서 찾는다(`notify_reporting.md` 가정 M-2: `close` 작업은 폐장 + 5분, 리포트는 + 20분).

- 조건: `SessionTracker.phase() is POST_CLOSE`이고 `session.close + CLOSE_PRINT_GRACE_S <= now < session.close + EOD_CAPTURE_WINDOW_S`. 그날 처음 조건이 맞을 때 `_eod_day = today`, `_eod_pending` = `backfill_bars(None)`과 같은 대상 목록. `_eod_pending`이 비면 할 일이 없다.
- `_eod_pending = await backfill.capture_today(_eod_pending, today=today, session=session)`. `capture_today`는 종목마다 차례로 `get_daily_bars(symbol, 2, deadline_at=min(now + REST_BAR_DEADLINE_S, 창의 끝))`을 부르고, `start_at == kst_instant(today, time(0, 0))`인 봉이 있으면 `model_copy(update={"complete": True})`(거래대금이 없으면 위의 추정)로 한 트랜잭션에 저장한다. 오늘 봉이 없으면(종일 거래 없음) 그 종목은 끝난 것으로 친다. 오류 규칙은 `run`과 같다: `BrokerRejected`·`WireContractError`는 그 종목을 끝난 것으로 치고, 그 밖의 `BrokerError`는 연속 3회나 창의 끝에서 멈춘다. 반환값은 **끝내지 못한 종목**(그런 오류로 실패한 종목 + 시도하지 못한 종목, 받은 순서)이고 다음 주기가 이어서 한다.
- 완결로 바꿔 적는 근거: 어댑터는 세션을 몰라 오늘 봉을 언제나 미완결로 주지만, 이 시점은 캘린더상 종가 단일가가 끝난 뒤다. 시간외 거래로 거래량·거래대금이 조금 늘 수 있으나 시·고·저·종가는 그대로다. 다음 날의 `ensure_daily`는 이 봉이 있으면 REST를 부르지 않는다.
- 창 안에 끝내지 못한 종목의 그날 일봉은 다음 거래일 아침의 `ensure_daily`가 채운다(라벨은 그때 붙는다).

### 4.14 유니버스 필터 (`UniverseBuilder.refresh`, `refresh_universe`)

**`MarketDataService.refresh_universe(trade_date)`**:
1. 이미 도는 중이면 원장의 `watchlist()` 가운데 그 날짜의 행을 돌려준다.
2. `entries, instruments = await universe.refresh(trade_date, previous=_instruments)`.
3. 커밋 뒤: `_universe_gen += 1`; `_instruments = instruments`; `_last_recheck_at = clock.now()`; 종목마다(코드순) `status.set_halted(...)`가 참이면 상태 이벤트를 큐에.
4. `entries`를 돌려준다. 감시 계획은 건드리지 않는다(작업의 다음 단계가 `refresh_watch_plan()`을 부른다).

**`UniverseBuilder.refresh`**:

1. **마스터**: `budget_deadline = now + UNIVERSE_BUDGET_S`. `list_instruments(Market.KOSPI)`, `list_instruments(Market.KOSDAQ)`를 차례로(각 `deadline_at = min(now + MASTER_DEADLINE_S, budget_deadline)`). **어느 쪽이든 실패하면 그 `BrokerError`를 그대로 올리고 아무것도 쓰지 않는다** — 오늘 날짜의 유니버스가 없으므로 진입은 에이전트 게이트(`universe_too_small`)에서 막힌다. 두 결과를 종목 → `Instrument` 사전으로 합친다(같은 종목이 둘에 있으면 `KOSPI` 쪽).
2. **후보의 정적 검사**: `seed_symbols`(파일 순서, 중복 제거)에서 `AGENT_REGIME_PROXIES`를 뺀 것이 `TRADE` 후보다. 후보마다 `exclusion_reason(master.get(symbol), trade_date)`:

| 순서 | 조건 | 사유 문자열 |
|---|---|---|
| 1 | 마스터에 없다 | `not_in_master` |
| 2 | `as_of != trade_date` | `stale_master` |
| 3 | `tradable`이 거짓 | `not_tradable` |
| 4 | `flags`에 `ALLOWED_FLAGS` 밖의 것이 있다 | `flag:<그중 enum 선언 순서로 첫 이름>` |
| — | 통과 | `None` |

   `ALLOWED_FLAGS` 밖 = `ADMINISTRATIVE`, `INVESTMENT_CAUTION`, `INVESTMENT_WARNING`, `INVESTMENT_RISK`, `OVERHEATED`, `TRADING_HALT`, `LIQUIDATION`, `UNFAITHFUL_DISCLOSURE`, `NEW_LISTING`, `SPAC`, `OTHER`(해석하지 못한 표시도 닫힌 쪽). 리스크 규칙 B10(`risk.md`의 `ENTRY_BLOCKING_FLAGS`)보다 엄격하다 — 그쪽은 `INVESTMENT_CAUTION`·`SPAC`을 통과시킨다. 유니버스는 고를 만한 종목을, B10은 막아야 할 종목을 정하므로 어긋나도 안전하고, B10의 그 통과 경로는 장전 이후에 표시가 붙은 종목에만 닿는다.
3. **일봉과 기준가**: 통과한 후보, 대용 종목, 보유 종목(`positions.open_positions()`)에 대해 `daily = await backfill.ensure_daily(symbol, today=trade_date, deadline_at=min(now + REST_BAR_DEADLINE_S, budget_deadline))`. 4.13절의 오류 규칙과 같다: 종목 단위 실패는 그 종목의 일봉이 "없음"이 되고, 연속 전송 실패 3회나 예산 초과 뒤에는 남은 종목을 원장의 일봉만으로 처리한다.
   **기준가**(제한폭의 근거)는 종목마다 다음 순서로 정한다: ① 이 조회가 그날의 `session.open` **이전**에 끝났으면 마스터의 `prev_close` ② `previous`의 같은 종목 행이 `as_of == trade_date`이고 `prev_close`가 있으면 그 값(같은 날 앞선 실행의 값) ③ `daily`의 마지막 봉의 날짜가 `calendar.prev_open_day(trade_date)` 이상이면 그 종가 ④ 없음. ①과 ③이 둘 다 있고 다르면 `WARNING`(`event="base_price_mismatch"`)을 남기고 ①을 쓴다. 장중에 받은 마스터의 `prev_close`는 쓰지 않는다(현재가일 수 있다. 10절 Q5).
   **`with_limits(instrument, base, plain_band=…)`**: `prev_close = base`로 바꾸고, 어댑터가 제한폭을 이미 줬으면 그대로 둔다. 아니면 `base`가 있고 `NEW_LISTING`·`LIQUIDATION` 표시가 없고 `plain_band`가 참일 때만 `market.ticks.price_limits(base, market, instrument_class)`로 채운다. 그 밖에는 둘 다 `None`. 호출자가 주는 `plain_band` = `STOCK`이거나 **시드 파일에 있는** ETF·ETN(시드에는 배수형 상품이 없다. 가정 A-STO-2). 시드 밖의 ETF·ETN은 배수형인지 알 길이 없어(기준 정보에 표시가 없다. 10절 Q8) 비운다. 일봉을 보지 않은 나머지 마스터 행은 ①②만 적용한다.
4. **유동성**: `adv_krw(daily, trade_date)` = `trade_date` 이전의 완결 일봉 가운데 마지막 `ADV_WINDOW`개의 `turnover_krw` 합 `// ADV_WINDOW`. 그런 봉이 `ADV_WINDOW`개 미만이면 `None`.
5. **선택**(`select_universe`, 순수): 2번을 통과한 후보에 이어서 검사한다 — 제한폭이 없으면 `no_limits`, `adv`가 `None`이면 `adv_unknown`, `adv < AGENT_UNIVERSE_MIN_ADV_KRW`면 `adv_low`. 남은 후보를 `adv` 내림차순(같으면 시드 파일 순서)으로 놓고 앞에서부터 고른다: ETF·ETN은 `AGENT_UNIVERSE_ETF_QUOTA`개까지, 전체는 `AGENT_UNIVERSE_SIZE`개까지(넘는 것은 `quota`). 행을 만든다:

| 역할 | 대상 | `rank` | `adv_krw` | `note` |
|---|---|---|---|---|
| `TRADE` | 고른 후보 | 1 … N(고른 순서) | 그 값 | `None` |
| `REGIME` | `AGENT_REGIME_PROXIES` 가운데 마스터에 있는 것(설정 순서). **대용 종목은 시드에 있어도 `TRADE`가 되지 않는다**(`WatchRole.REGIME` = 매매하지 않는다) | N+1 … | 계산됐으면 그 값 | `None` |
| `HOLDING` | 보유 종목 가운데 위 두 묶음에 없고 마스터에 있는 것(종목 코드순) | 이어서 | 계산됐으면 그 값 | 탈락 사유(후보였던 경우) 또는 `"held"` |

   마스터에 없는 대용·보유 종목은 행을 만들지 못한다(외래 키). `WARNING`만 남긴다 — 보유 종목은 감시 계획의 P0이 원장 포지션에서 직접 오므로 감시에서 빠지지 않는다. 탈락 사유별 종목 수는 `INFO` 한 줄(`event="universe_built"`)로 남긴다.
6. **저장** — 한 트랜잭션: `reference.upsert_instruments(tx, 마스터 전체 행(3번의 기준가·제한폭 적용, 종목 코드순))` → `reference.replace_watchlist(tx, entries)`(순서가 중요하다. `storage.md` 가정 M-1). 반환: `(entries, 저장한 Instrument 사전)`.

`AGENT_UNIVERSE_MIN_SIZE`는 여기서 보지 않는다(에이전트 게이트 G6이 본다). `trade_date`가 오늘이 아니면 2번에서 전부 `stale_master`로 떨어져 빈 `TRADE`가 나온다(닫힌 쪽).

### 4.15 내림 루프와 트랜잭션, 이벤트

**`flush_once()`**:

1. `now = clock.now()`. 거래일이 바뀌었으면 4.16절의 초기화.
2. **스윕**(메모리만, `await` 없음):
   a. `change = session.observe(now)` → 있으면 `_events["session:<n>"]`에 `market.session_changed`.
   b. 판정 문맥 갱신: `StaleContext(judge=session.phase() is CONTINUOUS, open_at=세션의 open, down_since=_down_since, watch_since=_watch_since)`.
   c. `aggregator.close_due(now)`.
   d. `changed, confirm = status.sweep_vi(now)` → `changed`의 종목마다 상태 이벤트, `confirm`은 `_vi_confirm`에 넣고 `wake.set()`.
3. **묶음 만들기**(`await` 없음): `quotes = [_quotes[s] for s in sorted(_dirty)]`; `bars = aggregator.pending()`에서 4.12절의 "덮지 않는다" 규칙에 걸린 것을 뺀 것; `events = list(_events.values())`. 셋 다 비면 끝.
4. `_rev`가 `None`이면 `_rev = (await market_repo.quotes_since(0)).rev`.
5. `rev = _rev + 1`; `await db.write(fn)`(기본 옵션: `durable=False`, `critical=False`) — `fn(tx)`는 순서대로 `market_repo.upsert_quotes(tx, quotes, rev)`(있을 때), `market_repo.upsert_bars(tx, bars)`(있을 때), 이벤트마다 `events.append(tx, e)`. `fn`은 메모리를 고치지 않는다(busy 재실행에 안전).
6. **성공 뒤**: `_rev = rev`; `_dirty`에서 "캐시의 값이 내린 객체와 같은(`is`) 종목"만 뺀다(쓰는 동안 새 틱이 온 종목은 남는다); `aggregator.ack(bars)`; `_events`에서 내린 객체와 같은 항목만 지운다.
7. **실패**: `StorageError`면 아무것도 지우지 않고 올린다(`run_flush`가 경고만 남기고 다음 주기에 같은 묶음 + 새 것을 다시 쓴다). `ContractError`(이벤트 payload 불일치 = 버그)면 `_events`를 비우고 `ERROR` 로그 후 올리지 않는다 — 시세·봉은 다음 주기에 나간다.

개정 번호는 내림 한 번에 1씩 오른다. 재시작하면 원장의 최댓값에서 이어진다. 저장소는 `at`이 더 이른 시세로 덮지 않으므로(`storage.md` 7.7절) 메모리(받은 순서)와 원장(거래소 시각 순서)이 드물게 다를 수 있다 — 대시보드용 캐시라 받아들인다.

**이 패키지가 내는 이벤트**(전부 내림 트랜잭션에 실린다. `notify=False`, `severity`는 카탈로그 기본):

| 이벤트 | 언제 | `NewEvent`의 나머지 필드 |
|---|---|---|
| `market.session_changed` (`SessionChanged`) | 스윕이 단계 변화를 봤다(첫 관측 제외) | `summary_ko=f"세션 단계 {phase.value}"`, `trade_date` |
| `market.symbol_status` (`SymbolStatusChanged`) | 그 종목의 `vi_hold_until` 또는 `halted`가 바뀌었다. **`stale`의 변화만으로는 내지 않는다** — payload의 `stale`은 내는 순간의 값이다 | `summary_ko=f"{symbol} 주문 가능 상태 변경"`, `symbol`, `subject=symbol`, `trade_date` |
| `market.watch_plan_applied` (`WatchPlanApplied`) | 4.10절 5번 | `summary_ko=f"감시 계획 적용: 등록 {r}, 탈락 {d}, 거부 {j}"`, `trade_date` |

상태 이벤트의 payload는 **큐에 넣는 순간** `status.view(...)`로 만든다. 같은 종목의 변화가 한 주기 안에 여러 번이면 마지막 것만 나간다. 종목이 여럿이면 종목 코드순으로 큐에 들어간다(2.4절 2번).

낡음 변화에 이벤트가 없는 이유: 유동성이 낮은 보유 종목은 분당 여러 번 낡았다 풀렸다 하고, 구독자(stops, `OrderManager`)는 그 변화로 하는 일이 없다(보호 청산은 자체 무틱 감시 `STOPS_STALE_TICK_S`를 가진다).

### 4.16 거래일 전환과 그 밖의 시각 규칙

`flush_once`가 `trade_date_of(now)`가 직전 스윕과 다른 것을 보면: `status.reset_day()`(VI 상태·`bad_price`), `session`의 그날 근거와 "개장 뒤 처음 본 가격" 초기화, `aggregator.reset_day()`(형성 중인 봉은 partial로 마감), `backfill.reset_day()`("오늘 받음" 표시), `_cursor = None`, `_eod_pending = ()`. 지우지 않는 것: `_quotes`·`_books`(조회는 신선도를 보장하지 않는다), `_instruments`와 `halted`(다음 `refresh_universe`까지 마지막으로 아는 값), 감시 계획.

어제의 기준 정보는 오늘의 시세에 적용하지 않는다: 제한폭 검사와 개장 근거의 기준가는 `instrument.as_of`가 오늘일 때만 쓴다(4.4절, 4.9절).

| 순서·시각 제약 | 근거 |
|---|---|
| 한 종목의 시세는 받은 순서로만 캐시를 바꾼다(`received_at`이 더 이른 값은 버린다) | 4.4절 2번 |
| 수신기 호출은 캐시 갱신 **뒤**다(수신기가 `quote()`를 읽으면 같은 값을 본다) | 4.4절 3·5번 |
| 스트림이 `LIVE`를 떠나면 다음 스윕(≤ 내림 주기) 안에 `status().stale`에 반영된다. `status()` 자체는 호출 순간의 시각으로 계산하므로 `_down_since`가 선 직후부터 참이다 | 4.5절 |
| 공개된 `vi_hold_until` 전에는 보류를 풀지 않는다 | 4.7절 |
| REST 보충 순환은 P0을 원장의 보유로 맞춘 **뒤**에 돈다(원장을 읽지 못한 바퀴만 이전 P0으로) | 4.11절 1·3단계 |
| `upsert_instruments`가 `replace_watchlist`보다 먼저, 같은 트랜잭션 | 4.14절 6번 |
| 쓰기 트랜잭션 안에서 브로커를 부르지 않는다. 브로커 대기 중에 트랜잭션을 열어 두지 않는다 | 아키텍처 5.8절 |

---

## 5. 실패 처리

### 5.1 W1-05

| 실패 | 감지 | 대응 | 아키텍처 16절 |
|---|---|---|---|
| 캘린더를 읽은 적이 없다 / 그 연도가 없다 / 연도는 있는데 날짜 행이 없다 | `MarketCalendar`의 모든 조회 | `CalendarMissing`(거래일로 가정하지 않는다). 정지·알림은 `ops.md` | F23 |
| `reload()` 도중 원장 조회 실패 | `StorageError` | 이전 스냅샷 유지, 예외 전파 | — |
| 세션이 설정된 여유보다 짧다(임시 단축 등) | `for_day`의 조임 식 | 검증을 통과하는 `SessionInstants`(사이클 슬롯 0개, 진입 창 길이 0일 수 있다) | — |
| api 쪽 설정 사본에 값이 없거나 이상하다 | `from_values`의 타입·하한 검사 | 그 필드만 기본값 + `WARNING` | — |
| 그 날짜에 유효한 요율 행이 없다(예: 2027년 세율) | `select_fee`·`select_tax` 4단계 | 가장 높은 율을 `EXPIRED`로 + `system.config_warning`(코드별 하루 한 번) | F24 |
| 그 환경·종목군의 행이 하나도 없다 / 모르는 종목 | 5단계 / `reference.instrument`가 `None` | `None`(호출자가 진입 거절 또는 `FeeTaxSource.MISSING`으로 기록) | F24 |
| 경고 이벤트를 쓰지 못했다 | `StorageError` | 로그만. 조회 결과는 그대로 돌려주고 다음 호출에서 다시 시도 | — |
| 틱 함수에 0 이하 가격·호가 단위에 안 맞는 가격 | 입력 검사 | `ValueError`(호출자 버그. 리스크 규칙 안에서는 그 규칙의 거절이 된다) | — |

### 5.2 W3-04

| 실패 | 감지 | 대응 | 아키텍처 16절 |
|---|---|---|---|
| 스트림 끊김·조용한 정지 | `on_state_change`(`LIVE` 이탈) | 끊기기 전 값은 즉시 stale, 형성 중인 봉 partial, REST 보충을 바로 한 번 돌리고 주기로 계속(보유 종목 먼저). 복귀하면 계획 재적용 + `market.watch_plan_applied` | F15 |
| 재연결 폭주(`SUSPENDED`) | 같은 수신자 | 위와 같다(보충은 계속 돈다) | F16 |
| 장중에 보유가 생겼거나 없어졌다(매수 체결, 외부 보유 입양, 전량 청산) | `position.updated` 깨움. 신호를 잃어도 바퀴마다 원장과 비교한다(4.11절 1단계) | P0을 지금의 보유로 맞춘다: 입양된 종목은 깨어난 바퀴에서 바로 등록되고, 스트림이 끊겨 있으면 다음 순환의 맨 앞에서 REST로 갱신된다 | F15, F40 |
| 원장의 보유를 읽지 못했다 | `open_positions`의 `StorageError` | 마지막으로 맞춘 P0을 그대로 쓴다. 복귀 재적용·VI 확인·보충은 계속하고 다음 바퀴가 다시 읽는다 | — |
| 조회 실패(5xx, 점검, 차단기 열림, 기한 초과) | `_rest_call`의 `BrokerError` | `ensure_*`는 `MarketDataStale`, 보충은 그 순환 중단, 백필은 연속 3회에 중단, 재조회는 다음 주기 | F11 |
| 응답 모양이 스펙과 다르다 | `WireContractError` | 그 호출만 실패. 보충·백필은 그 종목을 건너뛴다(`broker.wire_drift`는 브로커가 낸다) | F12 |
| 가격이 제한폭 밖 | `_accept_quote` 1번 | 값을 버리고 그 종목을 stale로(다음에 수용되는 값이 푼다) | 6.2절 `Quote` |
| 감시 종목에 틱이 없다 | `is_stale` 4·5번 | `status().stale`, `feed_health().stale_symbols`. 이벤트 없음. 보호 청산의 무틱 대응은 stops의 일 | F20 |
| VI 발동 | `on_vi` | 4.7절(최소 150초, 신선한 틱 또는 180초 시한) | F21 |
| 거래정지 | `recheck_once`·`refresh_universe` | `halted=True` + `market.symbol_status` | — (시나리오 S14) |
| 장이 열리지 않는다 | 개장 근거가 생기지 않는다 | `open_evidence`가 `None`을 유지. 정지·복귀는 `ops.md` | F22 |
| 캘린더 없음 | `SessionTracker.observe`의 `CalendarMissing` | 단계 `None`: 낡음을 판정하지 않고, 보충·재조회·봉 집계를 하지 않고, 이벤트를 내지 않는다 | F23 |
| 등록 상한 초과·등록 거부 | `WatchReport.dropped`·`rejected` | 뒤 순위부터 탈락. P0·P1은 REST 보충. 이벤트에 수와 거부 목록 | — |
| 내림 실패 | `db.write`의 `StorageError` | 묶음을 그대로 두고 다음 주기에 다시. 봉·이벤트는 상한을 넘으면 오래된 것부터 버린다(계수·경고) | — |
| 장전 마스터 조회 실패 | `list_instruments`의 `BrokerError` | 예외를 올린다(작업 단계 실패). 원장은 그대로 → 오늘의 유니버스가 없어 진입이 막힌다. 운영자가 `pre_market`을 다시 돌릴 수 있다 | — |
| 후보의 일봉을 받지 못했다 | `ensure_daily`의 `BrokerError` | 그 후보는 `adv_unknown`으로 제외 | — |
| 폐장 뒤 일봉 확정 실패 | `capture_today`의 `BrokerError`, 창의 끝 | 다음 주기에 남은 종목을 이어서 하고, 창이 끝나면 그만둔다. 다음 거래일 아침의 `ensure_daily`가 채운다 | — |
| 틱 수신기가 예외를 냈다 | `_accept_quote` 5번 | 로그 후 삼킨다. 다른 수신기는 계속 불린다 | — |
| 수신자 안의 예외(버그) | 수신자의 `try/except` | `ERROR` 로그, 다음 프레임은 계속 처리 | — |
| 루프 태스크가 죽었다 | `Supervisor` | 백오프 후 다시 뜬다. 상태는 서비스 객체에 있어 이어진다 | — |
| 프로세스 재시작 | `start()` | 원장에서 기준 정보·최신 시세·개정 번호를 되살린다. VI 보류·개장 근거·형성 중인 봉은 사라진다 — 보류가 사라져도 주문은 시세 나이 한도와 게이트를 통과해야 하고, 개장 근거는 다음 틱에 다시 생긴다 | — |

`MarketDataPort`의 메서드가 내는 예외를 다시 적으면: 동기 조회는 없음 · `ensure_*`는 `MarketDataStale` · `bars`·`set_watch_plan`·`refresh_watch_plan`·`backfill_bars`는 `StorageError`(원장) · `refresh_universe`는 `BrokerError`(마스터)와 `StorageError`.

---

## 6. 테스트 계획

테스트는 `tests/unit/<package>/`에 둔다. 조리법 P·M·V는 `testing.md` 2.2절. 테스트 파일끼리는 import하지 않는다(파일 안 도우미는 그 파일에만 둔다).

### 6.1 W1-05

같은 웨이브의 것 가운데 쓰는 것은 W1-04의 `testkit.virtual.virtual`·`vtime.clock.VirtualClock`과 W1-06의 `testkit.dates`(`D0`, `D_NEXT`, `D_HOLIDAY`, `D_SAT`, `D_LAST`, `D_LATE_OPEN`, `D_NO_CALENDAR`, `kst`)뿐이다. 포트의 가짜는 파일 안에 둔다: `MemReference`(`calendar_years`, `market_days`, `fee_rows`, `tax_rows`, `instrument`만 가진 클래스), `MemDb`(`write(fn)`이 `fn(object())`를 기다린다), `MemEvents`(`append`가 목록에 담는다). 모델은 생성자로 직접 만든다.

| 파일 (조리법) | 테스트 — 단언 |
|---|---|
| `tests/unit/market/test_ticks.py` (P) | `test_tick_table_golden` — 3.1절 표 · `test_band_edges_divisible` — 모든 경계가 양쪽 단위의 배수 · `test_floor_ceil_golden` · `test_floor_ceil_exhaustive` — 1~600,000 전부: 결과가 유효 가격, `floor <= v <= ceil`, 유효 가격이면 둘 다 자신, 아니면 `add_ticks(floor, 1) == ceil`(두 종목군) · `test_add_ticks_and_between_inverse` — `ticks_between(a, add_ticks(a, k)) == k`, 골든 · `test_price_limits_golden` · `test_price_limits_properties` — 1~1,500,000: 유효 가격, `lower <= base <= upper`, ±30% 안 · `test_round_to_tick_modes` — `FLOOR`·`CEIL`·`ROUND`(동률은 아래) · `test_rule_for_matches_functions` · `test_invalid_inputs` — `ValueError` 경우 전부, `ceil_tick(0) == 1` |
| `tests/unit/market/test_sessions.py` (P) | `test_normal_day_golden` · `test_late_open_golden` · `test_special_day_golden` — 3.2절 표 · `test_short_sessions_still_valid` — 13:00~13:20, 09:00~09:01 등이 `SessionInstants` 검증 통과 · `test_closed_day_value_error` · `test_phase_boundaries` — 다섯 경계의 직전·정각 · `test_phase_closed_day` · `test_phase_wrong_date_value_error` · `test_from_settings_maps_ten_fields` — 필드마다 값을 달리 준 `TraderSettings`(`model_construct`) · `test_from_values_defaults_on_missing_or_invalid` — 없는 키, 문자열, `True`, 하한 미만 |
| `tests/unit/market/test_calendar.py` (V) | `test_unloaded_raises_calendar_missing` · `test_day_session_phase` — `D0` 정상, `D_HOLIDAY`·`D_SAT`의 `session`은 `None` · `test_missing_year_and_missing_row` · `test_next_prev_open_day_skip_closed` — `D0`의 다음은 `D_NEXT`, `D_NEXT`의 다음은 휴일·주말을 건너뛴 날 · `test_scan_leaving_coverage_raises` · `test_add_open_days` — 0(거래일·휴일), 1, 3, 음수 · `test_coverage_days_left` — 2026 `final` + 2027 `projected`에서 2026-12-22 → 9, 2027-01-04 → 음수, 없는 연도 → 예외 · `test_reload_swaps_and_keeps_old_on_error` · `test_session_cache_cleared_on_reload` — 행을 10:00 개장으로 바꾸고 `reload` → 새 시각 · `test_year_lookup` |
| `tests/unit/market/test_costs.py` (P + V) | `test_select_fee_table` — 유효 행, 늦은 시작일 우선, 같은 시작일이면 `side` 전용 행, 그다음 출처 순위(`OPERATOR` > `CALIBRATED` > `SEED`) · `test_calibrated_wins_from_its_effective_date` — 그 전날은 시드, 그날부터 보정 행 · `test_select_tax_table` · `test_expired_uses_highest_rate` — 사본의 `confidence`가 `EXPIRED`, 원본 행은 그대로 · `test_none_when_no_rows` · `test_rates_confidence_is_weakest` · `test_round_trip_golden` — 3.4절 네 값 · `test_fill_costs_golden_rounding` — 10원 절사·1원 절사·`min_fee_krw` · `test_unknown_symbol_none` · `test_warning_once_per_day_per_code` — 같은 날 두 번째는 0건, 날짜가 바뀌면 다시 1건 · `test_warning_storage_error_keeps_result` · `test_lazy_load_and_reload` · `test_negative_inputs_value_error` |
| `tests/unit/storage/test_repo_reference.py` (V) | `storage.md` 10.6절의 여섯 테스트 그대로 |

### 6.2 W3-04

쓰는 testkit(전부 이전 웨이브): `@virtual`의 `clock`; 픽스처 `make_settings`, `open_db`, `log_records`; 빌더 `an_instrument`, `a_quote`, `a_book`, `a_bar`, `some_bars`, `a_position`, `an_event_record`; 가짜 `FakeBroker`(`quotes`, `books`, `minute_bars`, `daily_bars`, `instruments`, `calls`, `fail_next`, `delay`, `gate`), `FakeRealtime`(`plans`), `PortSpy`(`PositionRepo.open_positions` — 장중의 보유 변화는 `script`로 다시 정한다, 거부를 돌려주는 `RealtimePort.set_subscriptions`), `DirectBus`(`publish`, `drain`), `RecordingEvents`, `SpyDatabase`(`writes`, `fail_write`); 날짜 `D0`, `D_NEXT`, `D_LATE_OPEN`, `kst`. 빌더가 없는 `WatchlistEntry`, `ViEvent`, `SessionEvent`, `WatchPlan`, `WatchReport`는 생성자로 만든다. V 테스트는 실제 원장(`open_db`) 위에 `SqliteReferenceRepo`·`SqliteMarketDataRepo`와 실제 `MarketCalendar(…, SessionPolicy(SessionParams()))`를 쓴다(시드 캘린더). 수신자는 `service.on_quote(...)`처럼 직접 부른다(`FakeRealtime.emit_*`를 쓰려면 합성체가 필요한데 그것은 조립 루트의 것이다).

| 파일 (조리법) | 테스트 — 단언 |
|---|---|
| `test_status.py` (P) | `test_stale_rules_table` — 4.5절 다섯 규칙의 경계(개장 +45초 직전·직후, 나이 15초·15초 초과, 단절 전 값, 값 없는 종목의 `watch_since`) · `test_vi_frame_sets_and_extends_hold` — t0 → t0+150, t0+130의 둘째 프레임 → t0+280, `state` 세 값 모두 같은 결과 · `test_vi_released_at_min_hold_with_fresh_tick` — WS 틱 t0+145 → t0+148에 연장 없음, t0+150에 `None` · `test_vi_extends_without_fresh_tick_until_deadline` — 160, 170, 180, 확인 요청은 t0+175 이후 한 번, t0+180에 해제 · `test_vi_rest_quote_is_not_fresh_tick` · `test_vi_release_at_within_cap_only` · `test_vi_never_released_before_published_time` — 임의의 스윕 열에서 해제 시각 ≥ 직전 공개값 · `test_halted_change_reported_once` · `test_view_unknown_symbol_none` · `test_reset_day_clears_vi_and_bad_price` · `test_phase_change_emits_once_and_first_observation_is_baseline` · `test_calendar_missing_gives_no_phase` · `test_first_tick_evidence_requires_price_move` — 기준가 그대로의 틱은 근거가 아니다, 움직인 틱의 `quote.at`이 `at` · `test_preopen_and_rest_quotes_not_evidence` · `test_late_open_day_prints_before_open_ignored` — `D_LATE_OPEN` 09:35 틱 무시, 10:00:05 틱이 근거 · `test_session_signal_needs_calendar_agreement` — 개장 10분 전 신호 무시, 개장 1초 뒤 신호 기록, `phase=None` 무시, `FIRST_TICK`이 우선 · `test_session_mismatch_only_warns` |
| `test_bars.py` (P) | `test_minute_bucket_ohlcv` — 시·고·저·종, 거래량 = 누적 차, `turnover_krw is None` · `test_first_tick_baseline` — 개장 전부터 감시: 첫 틱의 누적량 전부가 첫 봉 / 장중 등록: 증분 0, 봉 partial · `test_bar_closes_on_next_minute_tick_and_on_sweep` — `start_at + 62초` · `test_late_tick_ignored_and_counted` · `test_ticks_outside_session_ignored` · `test_closing_auction_print_included` — 폐장 +10초 틱이 15:30 봉 · `test_gap_marks_partial_and_resets_baseline` · `test_cumulative_volume_decrease_resets` · `test_no_bar_for_empty_minute` · `test_pending_bound_drops_oldest` · `test_forming_bar_is_incomplete` · `test_pending_order_is_deterministic` |
| `test_bars_backfill.py` (V) | `test_daily_stores_complete_only_and_skips_when_fresh` — 둘째 호출은 브로커 0건 · `test_daily_turnover_estimated_when_missing` · `test_minute_once_per_day_and_skipped_before_open_when_fresh` · `test_rejected_symbol_skipped` · `test_three_transport_failures_abort_with_count` · `test_budget_stops_run` — `delay`로 예산 초과 · `test_explicit_deadline_passed` — 모든 호출의 `deadline_at`이 30초 뒤(예산에 묶임) · `test_concurrent_run_returns_zero` · `test_covered_until_tracks_rest_bars` · `test_capture_today_marks_complete_and_returns_unfinished` — 오늘 봉만 `complete=True`로 저장, 오늘 봉이 없는 종목은 끝난 것, 전송 실패 3회 뒤 실패·미시도 종목 반환 · `test_ensure_daily_skips_after_capture` — 다음 날 REST 0건 |
| `test_universe.py` (P + V) | P: `test_exclusion_reasons_table` · `test_adv_needs_window_of_complete_bars_before_today` · `test_select_ranks_by_adv_then_seed_order` · `test_etf_quota_and_size_cap` · `test_proxies_are_regime_never_trade` · `test_holdings_get_holding_rows_with_reason_note` · `test_with_limits_rules` — 신규 상장·정리매매·`plain_band=False`는 `None`, 어댑터가 준 값은 유지 · `test_build_watch_plan_groups_and_holdings_only` — 다른 날짜 행 무시. V: `test_refresh_writes_instruments_then_watchlist_in_one_tx` — `SpyDatabase.writes` 증가 1(일봉 저장 제외), 외래 키 위반 없음 · `test_master_failure_raises_and_writes_nothing` · `test_daily_failure_excludes_candidate` · `test_base_price_sources` — 장전: 마스터 / 장중: 같은 날 저장분 → 일봉 종가 → 없음 · `test_recheck_detects_halt_and_keeps_limits` · `test_recheck_result_dropped_if_universe_refreshed_meanwhile` |
| `test_service_cache.py` (V) | `test_quote_and_book_cache_roundtrip` · `test_out_of_band_quote_rejected_marks_stale_then_clears` · `test_band_check_skipped_for_etf_and_stale_master` · `test_older_quote_does_not_replace_newer` · `test_listener_gets_ws_and_rest_quotes_after_cache_update` · `test_listener_exception_swallowed` · `test_ensure_quote_fresh_cache_no_rest` · `test_ensure_quote_rest_once_then_stale_error` — 브로커 호출 정확히 1건, `MarketDataStale` · `test_ensure_quote_single_flight_per_priority` — 같은 우선순위 둘 → 1건, `HIGH`+`NORMAL` → 2건(`gate`) · `test_ensure_quote_passes_priority_and_deadline` · `test_ensure_quote_ws_tick_during_rest_wins` · `test_ensure_quote_past_deadline_no_call` · `test_ensure_book_same_rules` · `test_status_none_for_unknown_symbol_and_live_stale_value` — 스윕 없이도 `status().stale`이 시각을 따라 바뀐다 · `test_feed_health_counts` · `test_sinks_never_raise` |
| `test_service_watch.py` (V) | `test_refresh_watch_plan_priority_groups` — `FakeRealtime.plans[-1]`의 네 묶음과 `max_symbols` · `test_holdings_only` · `test_cap_drops_from_tail` — P0은 남는다 · `test_same_plan_single_event` · `test_no_event_while_stream_not_live` · `test_reapply_after_live_always_emits` · `test_stale_plan_seq_not_applied` · `test_rejected_holding_gets_rest_topup_while_live` · `test_adopted_holding_registered_within_one_turn` — `LIVE`에서 유니버스 밖 종목이 원장에 생기고 `position.updated`가 전달되면 `fallback_once` 한 번에 `plans[-1].p0_holdings`에 든다. P1~P3은 전과 같고, `feed_health().watched`가 1 늘고, 이어진 WS 틱이 시세와 1분봉이 된다 · `test_position_event_wakes_fallback_loop` — `run_fallback`이 주기를 기다리지 않고 돈다. `position.plan_updated`와 수량만 바뀐 체결에는 새 계획 0건 · `test_holding_change_found_without_event` — 신호 없이도 다음 주기에 맞춘다 · `test_holding_change_keeps_other_groups` — `holdings_only` 계획에 후보가 되살아나지 않는다 · `test_closed_holding_leaves_p0` — 오늘의 행이 있으면 P2·P3에 남고 없으면 계획에서 빠진다 · `test_bought_candidate_topped_up_first_while_stream_down` — P2이던 종목이 다음 순환의 첫 호출이다 · `test_position_read_error_keeps_plan_and_continues` — `StorageError`에도 복귀 재적용과 보충이 돈다 · `test_second_subscribe_rejected` — `ContractError` · `test_stream_down_p0_first_then_rotation_within_budget` — 호출 순서(P0 시세 → 회전 시세 → 호가), 종목 수 상한, 다음 순환이 `_cursor` 뒤에서 잇는다 · `test_round_deadline_defers_rest_to_next_round` · `test_round_cadence_not_delayed_by_wakes` — 깨움으로 일찍 돈 바퀴 뒤에도 순환 간격은 10초, 기한을 다 쓴 순환 뒤에는 바로 다음 순환 · `test_topup_only_in_continuous` · `test_round_stops_on_rate_limit` · `test_book_topup_when_book_stream_off` · `test_vi_confirm_sent_high_priority_before_deadline` · `test_eod_capture_once_after_close_within_window` — 폐장 + 60초 뒤 한 번, 창 밖·휴장일·캘린더 없음에는 0건 · `test_start_idempotent_primes_cache_and_registers_holdings_first` · `test_start_failure_can_be_retried` |
| `test_service_flush.py` (V) | `test_flush_one_tx_for_quotes_bars_events` · `test_rev_monotonic_and_resumes_after_restart` · `test_flush_failure_keeps_batch_and_retries` — `fail_write` 뒤 다음 주기에 같은 시세가 나간다 · `test_dirty_kept_when_newer_tick_arrives_during_write` · `test_session_changed_on_phase_boundary` — 09:00 정각을 지나며 1건 · `test_symbol_status_event_only_for_vi_or_halt` — 낡음 변화는 0건, payload의 `stale`은 그 순간 값 · `test_stream_loss_reflected_in_status_immediately` · `test_partial_bar_does_not_overwrite_rest_bar` · `test_day_rollover_resets` · `test_event_and_quote_order_sorted` · `test_run_loops_survive_storage_and_broker_errors` — 세 루프가 `StorageError`·`BrokerError` 뒤에도 계속 돈다, `ERROR` 로그 0건 |

---

## 7. 패키지 표

| | W1-05 시장 규칙 | W3-04 시세 서비스 |
|---|---|---|
| 파일(부록 A와 같다) | `market/calendar.py`, `market/sessions.py`, `market/ticks.py`, `market/costs.py`, `storage/repos/reference.py` | `marketdata/service.py`, `marketdata/status.py`, `marketdata/bars.py`, `marketdata/universe.py` |
| 테스트 파일 | `tests/unit/market/test_{ticks,sessions,calendar,costs}.py`, `tests/unit/storage/test_repo_reference.py` | `tests/unit/marketdata/test_{status,bars,bars_backfill,universe,service_cache,service_watch,service_flush}.py` |
| critical | **예** — 수수료·세금(금액), 주문 가격의 호가 단위·제한폭, 주문 가능 시간대 | **예** — 주문 게이트가 읽는 종목 상태(VI·정지)와 시세 신선도, 리스크 한도의 입력(제한폭, 유동성) |
| 규모(프로덕션 줄 수) | 약 980: `ticks` 170, `sessions` 150, `calendar` 170, `costs` 230, `reference` 260 | 약 1,120: `service` 440, `status` 220, `bars` 260, `universe` 200 |
| 900줄을 넘을 때의 분할 | `storage/repos/reference.py`를 따로 맡긴다(부록 A의 분할 지점. `market/` 네 파일과 결합이 포트뿐이다) | `bars.py`와 `universe.py`를 따로 맡긴다(부록 A). 4.1절의 시그니처가 경계다 |
| 이전 웨이브에서 받는 것 | `core`, W0-03(스키마·시드), W0-06(골격) | `core`, W0-03(스키마·시드), W1-01(원장), W1-04·W1-06·W1-10(testkit), W1-05(`market.ticks`, 테스트용 `MarketCalendar`·`SqliteReferenceRepo`), W2-13(테스트용 `SqliteMarketDataRepo`) |
| **같은 웨이브**에서 필요한 것(정확한 이름) | W1-01: `storage.db.RepoBase`, `storage.sqlreg.register`와 `storage.md` 5.4·5.6절의 도우미(`reference.py`와 그 테스트의 `Database`) · W1-04: `testkit.virtual.virtual`, `vtime.clock.VirtualClock`, `vtime.tracked_sqlite.tracked_connect` · W1-06: `testkit.dates`의 이름들. `market/` 네 파일의 **프로덕션 코드**는 같은 웨이브에 기대지 않는다. 수용 순서는 아키텍처 부록 A 웨이브 1 | 없음. `BrokerPort`·`RealtimePort`(W3-01이 조립)와 조립 루트(W4-01)는 포트와 4.2절의 시그니처로만 만난다 |
| 수용 검사(브로커·LLM·Telegram 없이) | ① `scripts/check.sh market` ② `scripts/check.sh --own src/kiwoom_agent/storage/repos/reference.py tests/unit/storage/test_repo_reference.py`(`testing.md` 3.5절. `storage` 영역은 W1-01·W1-02와 나눠 가지므로 `scripts/check.sh storage`는 웨이브 끝의 합동 관문이다) ③ 3.1절 골든 표·전수 검사, 3.2절 골든 시각표(정상일·10:00 개장일) ④ 2026 `final`·2027 `projected` 캘린더에서 `coverage_days_left(2026-12-22) == 9`, `D_NO_CALENDAR`의 모든 조회가 `CalendarMissing` ⑤ 2027-01-04의 `mock` 세율이 `EXPIRED`이고 경고 1건, 행이 없는 종목군은 `None` | ① `scripts/check.sh marketdata` ② `ensure_quote`: 신선한 캐시면 브로커 0건, 아니면 정확히 1건, 실패는 `MarketDataStale` ③ 감시 계획: 상한을 넘으면 P3·P2의 뒤부터 탈락, P0 유지, `LIVE` 복귀 뒤 이벤트 1건, 장중에 생긴 보유(입양 포함)는 `fallback_once` 한 번에 P0으로 등록 ④ VI: 공개된 `vi_hold_until` 전에 풀리지 않고 180초에 반드시 풀린다 ⑤ 1분봉: 골든 틱 열 → 봉, 단절 구간은 `complete=False` ⑥ 스트림 단절 시 보유 종목이 매 순환 REST로 갱신된다 ⑦ 유니버스: 마스터 실패 시 원장 무변경, 대용 종목은 `REGIME` ⑧ 폐장 뒤 그날 일봉이 `complete=True`로 저장된다 ⑨ 테스트 전체에서 `ERROR` 로그 0건 |

---

## 8. 계약 변경 요청과 남은 한계

**열린 요청은 없다.** CR-MD-01~CR-MD-04는 계약 1.1.0과 아키텍처 6.7·6.9·12.2절·부록 A에 들어갔고 본문은 그 결과를 적는다. 이 문서는 계약 1.2.0(`about.CONTRACT_VERSION`)과 맞는다.

이 설계가 받아들인 한계:

| 한계 | 영향 | 그래도 안전한 이유 |
|---|---|---|
| 장중에 유니버스 밖에서 입양한 보유에는 등록하기 전의 분봉과 과거 일봉이 없다. 일봉은 다음 거래일의 `refresh_universe`가 채운다 | 그날 그 종목의 봉 기반 피처가 `None`이다 | 보호 청산은 시세만 쓴다. 그 종목의 신규 진입은 대사가 막는다(F40) |
| 그런 종목을 전량 청산하면 감시에서 빠진다(4.10절) | 청산 뒤의 분봉이 없어 `MIN_15`·`MIN_60` 라벨을 붙이지 못할 수 있다 | 기록용 라벨이다. 그 라벨만 빠진다(`notify_reporting.md`) |
| 장중에 처음 뜬 날에는 그 시각 이전의 분봉이 없다(4.13절) | 그날 분봉 피처가 짧다 | 일봉은 `refresh_universe`가 채운다 |
| 재시작하면 VI 보류, 개장 근거, 형성 중인 봉이 사라진다(5.2절) | 보류가 일찍 풀린 것으로 보인다 | 주문은 시세 나이 한도와 게이트를 통과해야 한다. 개장 근거는 다음 틱에 다시 생긴다 |
| 장중 거래정지를 최대 `MARKETDATA_STATUS_RECHECK_INTERVAL_S` + 조회 시간만큼 늦게 안다(4.8절) | 그 사이 정지된 종목에 주문을 낼 수 있다 | 틱이 끊겨 시세 나이 한도에 걸리고, 브로커가 거부한다 |
| 아키텍처 6.7절 표의 `position.updated` 행은 내부 구독자로 stops만 적는다 | 없다(서술의 차이) | 시세 서비스의 구독은 4.2절과 `ops.md` 8.2절이 원본이다 |

---

## 9. 다른 영역에 대한 가정

괄호 안은 상대 문서가 같은 접점에 붙인 id다(양쪽을 대조할 수 있게). 이름이 다르면 상대 문서의 절이 원본이고, 이 문서의 구현자가 `docs/requests/`로 맞춘다.

| id | 상대 (문서 · 패키지) | 가정 |
|---|---|---|
| A-BRK-1 | `broker.md` 7.4·7.6절 · W2-04 | `RealtimeSinks`의 콜백은 이벤트 루프 안에서 동기로 불린다(시세·호가·VI·세션은 분배 태스크, `on_state_change`는 세션 태스크). 한 종목의 시세는 받은 순서로 오고, 넘치면 종목별 최신 값만 올 수 있다. `on_state_change(previous, current, reason)`는 모든 전이마다 불린다. 모든 `received_at`은 받은 순간의 `clock.now()`(업무 시계)다 |
| A-BRK-2 | `broker.md` 7.5절 · W2-04 | `RealtimePort.set_subscriptions(plan) -> WatchReport`는 예외를 내지 않는다. `LIVE`가 아니면 `registered=()`로 즉시 돌아오고 다음 등록 때 적용된다. `LIVE`에서 같은 계획을 다시 넣으면 프레임 없이 **이번 연결의 실제 결과**(등록·탈락·거부)를 돌려준다. 상한은 `min(plan.max_symbols, wire.ws_max_symbols)`, 보유 묶음이 먼저 등록된다. 묶음이 바뀐 종목은 해제한 뒤 다시 등록하고, 성공하면 `registered`에 계속 있다 |
| A-BRK-3 | `broker.md` 6.3·7.2·8.3절 · W2-03, W2-04, W3-01 (A-M1, A-M2, A-M3) | `Instrument`: 제한폭 `None`, `as_of = trade_date_of(clock.now())`, `tradable = TRADING_HALT not in flags`, **장중에 다시 부르면 그 시점의 정지 표시가 반영된다**. `ViEvent.state`는 `UNKNOWN`, `SessionEvent.phase`는 참고 값. 분봉 `start_at`은 표지를 시작으로 본 값, 일봉의 오늘 봉은 `complete=False`, 일봉 `turnover_krw`는 있으면 채운다. WS `Quote`의 `prev_close`·`turnover_krw`는 `None`, `volume`은 당일 누적, `change_pct`는 부호 유지. 어댑터는 장외 틱을 거르지 않는다 |
| A-BRK-4 | `broker.md` 8.1·8.7절 · W3-01 | `get_quote`·`get_book`은 `priority`와 `deadline_at`을 지키고 실패를 `BrokerError` 계열로 낸다(재시도는 `CallRunner`). 조립 결과 `BrokerParts`가 `broker`, `realtime`, `wire.ws_max_symbols`, `wire.ws_use_book_stream`을 내놓는다 |
| A-STO-1 | `storage.md` 7.1·7.4·7.7절 · W1-05, W2-13 (M-1) | `SqliteReferenceRepo(db)`, `SqliteMarketDataRepo(db)`, `SqlitePositionRepo(db)`가 포트대로 동작한다. `replace_watchlist`는 종목이 `instruments`에 있어야 한다. `quotes_since(0).rev`는 표의 최대 개정 번호(빈 표면 0). `upsert_quotes`는 `at`이 더 이른 값으로 덮지 않고, `upsert_bars`는 `(symbol, interval, start_at)`로 덮어쓴다 |
| A-STO-2 | `storage.md` 4.5절 · W0-03 (M-2) | 시드: 캘린더 2026 `final`·2027 `projected`(연도의 모든 날짜에 행), 수수료 9행(`side = null`, 10원 절사), 매도세 18행(`mock`·`prod`는 2026-12-31까지), `storage.migrate.read_universe_seed() -> tuple[str, ...]`(대용 종목 둘 포함, 배수형 상품 없음) |
| A-STO-3 | `storage.md` 5.4·5.6·10.2절 · W1-01 | `reference.py`와 그 테스트가 쓰는 `storage.db`(`Database`, `RepoBase`, `LedgerTx`)와 `storage.sqlreg.register`가 W1-05의 수용 전에 병합돼 있다(아키텍처 부록 A 웨이브 1의 수용 순서) |
| A-OPS-1 | `ops.md` 8.1·8.2절 · W4-01 (A-MKT-1, A-ALL-2) | 조립: `SessionPolicy(SessionParams.from_settings(settings))` → `MarketCalendar(reference, policy)` → `CostService(reference, env=settings.kiwoom_env, slippage_est_bps=settings.risk_slippage_est_bps, db=db, events=events, clock=clock)` → `MarketDataService(settings=…, clock=…, db=…, events=…, broker=parts.broker, realtime=parts.realtime, calendar=…, reference=…, market_repo=…, positions=…, seed_symbols=read_universe_seed(), watch_cap=parts.wire.ws_max_symbols, book_stream=parts.wire.ws_use_book_stream)`. `RealtimeSinks` 합성체가 `on_quote`·`on_book`·`on_session_code`·`on_vi`·`on_state_change`를 시세 서비스의 같은 이름 메서드로 넘긴다. `LoopSpec("marketdata.flush", market_data.run_flush, stage=11)`, `LoopSpec("marketdata.fallback", market_data.run_fallback, stage=11)`, `LoopSpec("marketdata.recheck", market_data.run_recheck, stage=11)`. `AppOps.subscribe_bus`(시작 6단계)가 `market_data.subscribe(bus)`(구독 이름 `marketdata`)를 정확히 한 번 부른다. `AppOps.start_marketdata = market_data.start` |
| A-OPS-2 | `ops.md` 5.1·7.2·9.2절 · W3-18, W3-08, W4-02 | `calendar.reload()`를 시작 4단계·`plan_day`·`calendar.set_day` 뒤에, `costs.reload()`를 보정 뒤에 부른다. `pre_market`은 `refresh_universe(d)` → `backfill_bars()`(장중이면 생략) → `refresh_watch_plan()` 순서이고 단계의 예외를 격리한다(제한 시간 600초). `market_open_check`와 가드 G7이 `open_evidence(d)`를 읽고 kv·이벤트를 쓴다. `close`가 `refresh_watch_plan(holdings_only=True)`를 부른다. 캘린더·요율의 만료 경고는 `collect_config_warnings`가 낸다. 11단계에서 루프가 `start()`보다 먼저 뜬다 |
| A-API-1 | `api.md` · W4-01(`app/api_main.py`), W3-20 (A-MD-01, A-MD-02) | api 프로세스는 `ApiCalendar`(`ops.md` 8.3절. 안에서 `SessionParams.from_values`로 만든 `MarketCalendar`를 쓴다)를 만들고, 허브가 그 `reload()`를 부른다(`api.md` 8.2·8.3절). 시세의 stale 표시는 api가 `Quote.received_at`으로 따로 계산한다 |
| A-EXE-1 | `execution.md` · W3-05, W3-09, W3-10 (M-1, M-2, M-3) | 주문 게이트는 `calendar.phase`·`session`과 `status(symbol)`의 `halted`·`vi_hold_until`을 읽고 `ensure_quote(…, priority=HIGH, deadline_at=…)`의 `MarketDataStale`을 스스로 처리한다. `propose`는 매수 초안의 종목마다 게이트 전에 `ensure_quote`·`ensure_book`을 `HIGH`로 한 번씩 부른다(아키텍처 7.4절 8단계). `CostPort`는 쓰기 트랜잭션 밖에서 부른다. 보유 수량을 바꾸는 쓰기(`FillIngestor`, `Reconciler`)는 같은 트랜잭션에서 `position.updated`를 낸다 — 빠져도 4.11절 1단계가 다음 바퀴에 맞춘다 |
| A-AGT-1 | `agent.md` · W2-19, W3-14 (A-MD-1, A-MD-2, A-MD-3) | 컨텍스트는 `quote`·`book`·`status`·`bars`만 읽는다(REST 0건). 후보는 오늘 날짜·`role == TRADE`인 행이다. 분봉 열에 빈 분과 `complete=False` 봉이 있을 수 있고 틱으로 만든 봉의 `turnover_krw`는 `None`이며, 일봉의 `turnover_krw`는 추정값일 수 있다(4.13절). `bars(…, DAY_1, n)`에는 오늘 봉이 없다(폐장 뒤 제외). 유니버스 최소 크기는 게이트 G6이 본다 |
| A-RSK-1 | `risk.md` · W2-18, W3-06 (A-MD-1, A-MD-2, A-MD-3) | `risk/pricing.py`의 `tick_fns`가 3.1절의 `tick_size`·`round_to_tick`(또는 `floor_tick`·`ceil_tick`)을 감싼다. B10은 `Instrument`의 `tradable`·`flags`·`as_of`와 오늘 날짜의 `TRADE` 행을 읽고, 제한폭은 `as_of`가 오늘일 때만 믿는다. B11·P4·S05는 `status(symbol)`을, B15는 `WatchlistEntry.adv_krw`를 쓴다. 비용이 `None`이면 진입을 거절한다 |
| A-RSK-2 | `risk.md` 10절 · W3-12 (A-MD-4) | `stops/service.py`는 틱 수신기에서 I/O 없이 dirty 표시만 한다. 수신기에는 WS와 REST 시세가 모두 온다. VI로 미룬 청산은 `status().vi_hold_until`까지 기다린 뒤 **다시 읽어** 판단한다(보류가 늘어 있을 수 있다). `market.symbol_status`·`market.session_changed`는 깨움 신호로만 쓴다. 무틱 대응(F20)은 stops가 `ensure_quote`로 한다 |
| A-SIM-1 | `simulator.md` 5.1·5.2·6.3·6.5·16.2절 · W2-05, W3-02, W3-03 (A-07, A-08) | 시뮬레이터의 종목은 유니버스 시드의 코드로 만들고(대용 종목 포함), 종목마다 거래일 이전의 완결 일봉이 20개 이상(기본 120개)이고 번들 시나리오의 시드 종목 10개가 전부 4.14절의 필터를 통과한다(= `AGENT_UNIVERSE_MIN_SIZE`). 개장 체결에서 가격이 기준가와 다른 감시 종목이 있다(역할 종목·대용 종목의 갭). **거래정지는 종목 기준 정보의 정지 표시로**(정지 창 동안, 재조회에 반영), VI는 VI 프레임으로 나타난다. 누적 거래량은 단조 증가한다. 폐장 뒤 일봉 조회가 그날의 봉을 준다. 제한폭은 시뮬레이터 자체 식이며 하한가가 3.1절의 값보다 최대 4틱 낮을 수 있다(`LIMIT_SLACK_TICKS`가 흡수) |
| A-NTF-1 | `notify_reporting.md` · W3-16, W3-18 (M-1, M-2) | 수수료 보정은 `ReferenceRepo.add_fee_row`로 방향별 `CALIBRATED` 행(`effective_from` = 측정일)을 더하고 `eod_report`가 `costs.reload()`를 부른다 → 3.4절의 선택 규칙이 그날부터 그 행을 고른다(같은 날 시작한 행끼리의 우선순위는 3.4절의 표가 원본이다). 결과 라벨은 원장의 분봉·일봉을 읽으며 빈 분과 `complete=False` 봉을 견디고, 그날 일봉이 늦으면 다음 기회에 다시 붙인다 |
| A-TST-1 | `testing.md` 2.2·2.4·4.1·5·6.1절 · W1-04, W1-06, W1-10 | 6절에 적은 이름이 그 시그니처로 있다: `testkit.virtual.virtual`, `vtime.clock.VirtualClock`, `vtime.tracked_sqlite.tracked_connect`, `testkit.dates`(`D0`, `D_NEXT`, `D_HOLIDAY`, `D_SAT`, `D_LAST`, `D_LATE_OPEN`, `D_NO_CALENDAR`, `kst`), 픽스처 `make_settings`·`open_db`·`log_records`, 빌더 `an_instrument`·`a_quote`·`a_book`·`a_bar`·`some_bars`·`a_position`·`an_event_record`, 가짜 `FakeBroker`·`FakeRealtime`·`PortSpy`·`DirectBus`·`RecordingEvents`·`SpyDatabase` |
| A-TST-2 | `testing.md` 9.3절 · W5-02~W5-04 | 시나리오의 기대와 이 문서의 대응: S01(결정성 — 2.4절 2번, `pre_market` 성공 — 4.13·4.14절이 브로커 오류를 삼킨다), S03(복귀 뒤 `market.watch_plan_applied` — 4.10절, 단절 중 조회 — 4.11절), S14(VI·정지 — 4.7·4.8절), S16(10:00 개장·캘린더 없음 — 3.2·3.3절), S20(보정 행 — 3.4절) |

---

## 10. 미해결 질문 (공식 스펙이 있어야 답할 수 있다 — "needs the official spec")

이 문서의 동작은 답이 어느 쪽이어도 안전한 쪽으로 잡혀 있다. "확인"은 아키텍처 19.2절의 순위이고, "—"는 그 표에 행이 없는 것이다(확인 목록에 더해야 한다).

| # | 질문 | 확인 | 지금의 처리 | 답이 나오면 |
|---|---|---|---|---|
| Q1 | 분봉의 시각 표지는 그 분의 시작인가 끝인가 | 21 | 어댑터의 가정(시작). 틱으로 만든 봉은 시작 기준 | 다르면 어댑터가 고친다 |
| Q2 | VI 프레임에 발동·해제 구분과 해제 예정 시각이 있는가 | 17 | 모든 프레임을 같은 보류 신호로 본다(`release_at`은 있으면 연장에만) | 해제 프레임을 믿을 수 있으면 최소 보류를 줄이는 결정을 따로 한다 |
| Q3 | 장운영 신호의 코드별 의미 | 17 | 단계 판정에 쓰지 않는다. 캘린더와 일치할 때만 개장 근거 | 표가 확정되면 불일치를 정지 사유로 올릴 수 있다 |
| Q4 | 실시간 틱의 누적 거래량·거래대금 단위, 단일가 중 예상 체결과 장 시작 전 체결이 체결 틱으로 오는가 | — | 거래대금은 쓰지 않고 누적 거래량은 차분만 쓴다. 개장 근거는 가격이 움직인 틱만 | 단위가 확정되면 분봉 `turnover_krw`를 채운다 |
| Q5 | 가격제한폭의 절사 규칙, 권리락일의 기준가, 장중 종목 기준 정보의 가격 필드 의미 | 19 | 3.1절의 회상 등급 식 + 검사 여유 5틱. 장중에 받은 마스터의 가격은 기준가로 쓰지 않는다 | 식을 고치고 여유를 줄인다 |
| Q6 | 장중 거래정지가 종목 기준 정보 재조회에 반영되는가, 다른 실시간 신호가 있는가, 전체 목록의 쪽 수 | 20 | 300초마다 전체 재조회. 못 잡는 동안은 시세 나이 한도와 브로커 거부가 막는다 | 종목 단위 신호가 있으면 `RealtimeSinks` 확장을 요청하고 재조회를 끈다 |
| Q7 | 일봉 응답의 거래대금 유무와 단위, 폐장 직후 오늘 봉이 확정값인가 | — | 없으면 `(고+저+종)/3 × 거래량`으로 추정. 폐장 + 60초 뒤의 오늘 봉을 완결로 적는다 | 추정 분기 삭제, 확정 시각 조정 |
| Q8 | 배수형 ETF·ETN의 제한폭 배수와 식별 방법 | 19 | 시드(배수형 없음) 밖의 ETF·ETN은 제한폭을 비운다 | 기준 정보의 필드를 쓴다 |
| Q9 | 실시간 등록 상한과 거부가 종목 단위로 통지되는가 | 12 | `WatchReport`를 그대로 믿는다 | — |

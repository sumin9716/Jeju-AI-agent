# 시뮬레이터 상세 설계 (`simulator.md`)

대상: `kiwoom_agent.sim` 패키지(모의 키움 서버). 구속 문서는 `docs/ARCHITECTURE.md`(이하 "아키텍처")와 `src/kiwoom_agent/core`(이하 "core")이고, 이 문서는 그 둘이 남긴 것만 정한다. 이 문서와 아키텍처·core가 어긋나면 아키텍처·core가 이긴다(발견하면 `docs/requests/`로 요청).

## 0. 읽기 안내

구현자는 자기 행만 읽으면 된다. "이 문서" 열의 절은 전부 읽고, core 열의 모듈은 적힌 심볼만 읽는다.

| 패키지 | 파일 | 이 문서 | 아키텍처 | core·기타 |
|---|---|---|---|---|
| W2-05 시뮬 시장 | `sim/config.py`, `sim/scenario.py`, `sim/universe.py`, `sim/market.py` | 1, 2, 3, 4, 5, 6, 16.2, 17, 18.1, 19, 21(A-01, A-03, A-07) | 4.3~4.5, 5.1, 5.2, 5.7, 6.9(`SIM_*`), 14.1, 14.2 | `settings.py`(`_SimSection`, `TraderSettings.from_mapping`, `agent_regime_proxies`), `enums.py`(`Market`, `InstrumentClass`, `InstrumentFlag`, `SessionPhase`, `CallLane`, `Side`, `DecisionStatus`, `Conviction`, `SizeBucket`, `EntryStyle`, `HoldingActionKind`, `MarketView`, `DataQuality`, `EvidenceTag`), `models_agent.py`(`CycleRequest`, `CycleContext`, `SlotMapRow`, `CycleDecision`, `EntryProposal`, `HoldingAction`, `DecisionOutcome`), `ports_services.py`(`DecisionModel`), `about.py`, `clock.py`, `timeutil.py`, `errors.py`(`ConfigError`); `broker/kiwoom/spec.py`(`QUERY_VENUE_ALT`만); `storage.md` 4.5절(시드 파일 형식) |
| W2-06 시뮬 거래소 | `sim/exchange.py`, `sim/quota.py`, `sim/wirefmt.py` | 1, 2, 7, 8, 9, 17, 18.2, 19 | 4.3~4.5, 5.2, 7.1~7.3, 14.1 | `enums.py`(`Side`, `OrderType`, `InstrumentClass`, `SessionPhase`), `errors.py`(`ContractError`), `timeutil.py` |
| W2-07 시뮬 지원 | `sim/faults.py`, `sim/journal.py`, `sim/front_inproc.py`, `sim/front_server.py` | 1, 2, 10, 11, 12, 17, 18.3, 19 | 4.3(규칙 7), 5.1(벽시계 허용 목록), 5.7, 8.4, 14.1 | `ports_broker.py`(`WsConnection`, `WsConnector`), `errors.py`(`WsClosed`), `clock.py`; `broker/kiwoom/spec.py`(`WS_URLS`만) |
| W3-02 시뮬 파사드 | `sim/core.py`, `sim/rest_handlers.py` | 1, 2, 3, 4.2, 4.4, 5.1, 6.6, 7~11, 13, 14, 15.1(이름만), 17, 18.4, 19, 21 | 5.1(`Date` 헤더), 7.1~7.3, 14.1, 14.2, 부록 B | `ports_broker.py`(`BrokerPort` 메서드 설명), `models_market.py`, `models_trading.py`, `models_account.py`(왕복 대상 필드), `settings.py`(`KIWOOM_WIRE_*` 타입); **`broker/kiwoom/spec.py` 소스 전체**(설계는 `broker.md` 3절) |
| W3-03 시뮬 WS·시나리오 | `sim/ws_hub.py`, `sim/scenarios/*.toml`(`demo_day.toml` 제외) | 1, 2, 3, 4.1, 4.3, 5.1, 5.3, 6.4, 6.6, 7.2(사건 타입), 10, 11.1, 13.1, 14.3(접두 문자, `reported_side`), 14.5, 15, 16, 17, 18.5, 19, 21 | 8.4, 14.1, 14.2, 14.5, 부록 B | `ports_broker.py`(`RealtimeSinks`), `models_trading.py`(`OrderEvent`), `models_account.py`(`BalanceEvent`), `models_market.py`(`Quote`, `BookTop`, `SessionEvent`, `ViEvent`); `broker/kiwoom/spec.py`의 WS 부분(설계는 `broker.md` 3.7절) |
| W5-05 릴리스(이 문서 몫은 (a) 묶음의 `sim/scenarios/demo_day.toml`뿐. `web/e2e/**`는 `frontend.md`, (b)는 `deploy.md`) | `sim/scenarios/demo_day.toml` | 4.1, 4.3, 16.1~16.4, 18.5(`test_demo_day_story`), 19, 21(A-09, A-12) | 7.8(10번), 15 | — |

이 문서를 쓰는 쪽: W4-04(`app/simday.py`, `testkit/harness.py`, `testkit/invariants.py`)는 4.1절의 재생 규칙, 4.2·4.4절, 7.2절의 뷰(`CashView`, `HoldingView`, `SimOrder`, `SimFill`), 11.3절(`AuditReport`), 13.1절, 21절 A-05·A-10을, W4-01·W4-03은 13.1절의 표면 표와 21절 A-06을 읽으면 된다.

## 1. 범위

이 문서가 정하는 것: 시뮬레이터 모형(가격 과정 매개변수, 호가, 세션, VI, 매칭 규칙, 계좌·수수료·세금, 유량 창, 토큰), 시나리오 TOML 스키마와 번들 시나리오 전부, 결함 주입, 요청 일지와 예절 감사, 값 포맷터(`wirefmt`)와 방언 스위치, 전면 2종(프로세스 내·실소켓), 파사드(`SimKiwoom`)와 TR 처리기·WS 허브의 구조.

정하지 않는 것과 그 주인:

| 주제 | 문서 |
|---|---|
| 와이어 이름(TR id, 경로, 헤더·필드 키, 코드 값, FID)과 `spec.py`의 상수 이름 | `broker.md`(W0-04). 이 문서는 와이어 리터럴을 하나도 쓰지 않는다(2.3절) |
| `testkit` API, 시나리오별 e2e 대본·단언, 불변식 I1~I14 구현, 가상 루프, `app/simday.py`·`DayReport` | `testing.md` |
| 클라이언트 쪽 동작(limiter, 재시도, WS 상태 기계, 해소기) | `broker.md`, `execution.md` |
| 시드 파일 형식(`storage/seeds/*.json`) | `storage.md` |
| 규칙 모델·피처 식 | `agent.md` |
| `demo` 프로필, 이미지에 데이터 파일 넣기 | `deploy.md` |

모사하지 않는 것은 아키텍처 14.1절 끝의 목록 그대로다(T+2 결제, 시간외·NXT, 신용·미수, 호가 대기열 순서, 종목별 증거금률). 추가로 이 문서가 뺀 것: 정정 주문, 다일 연속 실행(하루 = `SimKiwoom` 인스턴스 하나), 순위 TR, 조건검색, 독립 시뮬레이터 프로세스·관리 API(보류 결정 K-04).

## 2. 공통 규약

### 2.1 시간과 태스크

1. 시뮬레이터의 시간은 전부 주입된 `Clock`(`core/clock.py`)이다. `sim/` 안에서 벽시계를 읽는 곳은 `sim/front_server.py`뿐이다(아키텍처 5.1절 허용 목록). 대기는 `clock.sleep`, `clock.sleep_until`, `clock.wait_for`만 쓴다.
2. 상태를 바꾸는 코드는 전부 **동기 구간**이다(중간에 `await` 없음). `await`는 지연을 흉내 낼 때(`http_latency_ms`, 결함의 대기)와 큐 대기에만 있다. 따라서 락이 없다.
3. 시뮬레이터는 **스스로 태스크를 만들지 않는다.** 펌프(13.2절)는 `SimKiwoom.run()` 코루틴 그 자체이고, 그것을 태스크로 띄우는 것은 호출자다(조립 루트의 `Supervisor`, 테스트의 `running()` 안 `TaskGroup`). `asyncio.create_task`는 쓰지 않는다. 실소켓 전면의 연결별 코루틴은 라이브러리(asyncio 서버, `websockets`)가 소유한다. 지연된 동작(접수 프레임, 체결 반영, 취소 적용, PING)은 태스크가 아니라 펌프의 타임라인 항목이다.
4. 시각 표현: 메모리는 aware UTC `datetime`. KST 변환은 `core/timeutil.py`의 `KST`, `to_kst`, `kst_instant`, `kst_time_of`만 쓴다. 시나리오의 시각 문자열 `"HH:MM:SS"`는 그날(`SIM_TRADE_DATE`)의 KST 시각이다.
5. `SimKiwoom` 하나는 거래일 하나다. 전날 일봉 이력은 생성하지만(6.5절) 날짜를 넘기지 않는다.

### 2.2 결정성

같은 `(시나리오, SimConfig, 클라이언트 호출 순서와 가상 시각)` → 같은 테이프, 같은 주문번호, 같은 일지 해시. 규칙:

1. 난수는 이름 붙은 흐름만 쓴다: `rng_stream(seed, name) -> random.Random`(3.4절). 전역 함수 `random.random()` 등과 `hash()`는 금지. `random.Random` 인스턴스를 만드는 곳은 `sim/config.py`의 `rng_stream` 한 곳이다(가드는 씨앗을 준 `random.Random(seed)` 생성만 허용한다).
2. 흐름 이름: `factor`, `tape:<symbol>`, `hist:<symbol>`, `vi:<symbol>`, `fault:<rule id>`, `token`, `profile`. 흐름마다 틱당 뽑는 개수가 고정이라(6.2절) 대본이 바뀌어도 잡음 수열이 밀리지 않는다.
3. 상태 없는 무작위(호가 잔량 등)는 `stable_u64(seed, *parts)`(sha256 앞 8바이트)로 계산한다.
4. 순회는 항상 정렬된 순서(종목 코드순, 주문번호순, 규칙 선언순). `set`·`dict`의 순회 순서에 기대지 않는다.
5. 주문번호·체결번호는 계수기다(7.2절). 토큰 값은 `token` 흐름에서 만든다.
6. 실소켓 전면 + `ScaledClock`에서는 결정성을 보장하지 않는다(일지 해시를 비교하지 않는다).

### 2.3 와이어 이름: `spec.py`에 결속

오케스트레이터 지침에 따라 **이 문서와 `sim/`의 코드는 와이어 리터럴(TR id, 경로, 헤더·필드 키, 코드 값, FID, 메시지 종류 이름)을 직접 쓰지 않는다.** 전부 `kiwoom_agent.broker.kiwoom.spec`이 내보내는 이름으로 참조한다(아키텍처 4.3절이 허용한 유일한 동층 import. `codec`, `tr_*`, `errors_map`은 import 금지).

- 이 문서는 TR 응답과 WS 프레임을 `spec.py`의 **논리 이름**(`TrSpec`의 `F.name`·`Req.name`, FID 표의 키. `broker.md` 3절이 정한다)과 "왕복 대상"(클라이언트 파서가 만들어야 하는 core 모델 필드)으로 적는다. 논리 이름은 와이어 키가 아니다. 와이어 키는 실행 시점에 `spec`의 표에서 읽는다(14.2절, 15.4절). `spec.py`가 선언하지 않은 논리 이름은 보내지 않는다(21절 A-01이 `spec.py`에 기대하는 이름을 적는다). `spec`을 import하는 파일은 `rest_handlers.py`·`ws_hub.py`(표 전체), `config.py`(`QUERY_VENUE_ALT`), `front_server.py`(`WS_URLS`) 넷뿐이다.
- 값의 **형식**(부호, 0 채움, 시각 표기)은 `sim/wirefmt.py`가 독립적으로 구현한다(9절). 클라이언트 코덱을 import하지 않으므로 한쪽의 버그가 다른 쪽에서 드러난다.
- 시뮬레이터 내부의 TR 이름은 `SimApi`, 오류 분류는 `SimErr`다(3.1절). 와이어 값과의 대응은 `sim/rest_handlers.py`의 표 한 곳(14.2절), WS는 `sim/ws_hub.py`의 표 한 곳(15.4절)에만 있다.
- 기계 검사: `tests/unit/sim/test_spec_binding.py`(W3-02)가 `sim/*.py`의 문자열 상수 가운데 `spec.ALL_WIRE_NAMES`에 속하는 것이 없음을 AST로 확인한다(`spec`이 선언한 논리 이름과 글자가 같은 것은 제외. 18.4절).

### 2.4 같은 웨이브 사이의 결합

부록 A 규칙(같은 웨이브 의존은 고정된 내부 시그니처로만, 가짜로 시험) 때문에 **같은 웨이브의 다른 패키지 모듈을 실행 시점에 import하지 않는다.** 소비하는 쪽이 자기 파일에 `Protocol`을 선언하고, 만드는 쪽의 클래스가 구조적으로 만족한다. 이 문서가 그 `Protocol`의 멤버를 고정한다.

| 소비자(파일) | 선언하는 Protocol | 만족하는 실물(패키지) |
|---|---|---|
| `exchange.py`(W2-06) | `MarketLike`, `InstrumentView`, `BookView`, `PrintView`, `Timeline` (7.1절) | `Market`, `SimInstrument`, `BookSnap`, `Print`(W2-05) / `SimKiwoom`의 타임라인(W3-02) |
| `faults.py`(W2-07) | `FaultSpecLike` (10.1절) | `scenario.FaultSpec`(W2-05) |
| `journal.py`(W2-07) | `SimBackend`, `WsBackendSession` (11.1절) | `SimKiwoom`(W3-02), `ws_hub.WsSession`(W3-03) |
| `ws_hub.py`(W3-03) | `HubHost` (15.1절) | `SimKiwoom`(W3-02) |
| `core.py`(W3-02) | `HubPort` (13.1절) | `ws_hub.WsHub`(W3-03). 기본 팩토리가 조립할 때 `importlib.import_module`로 읽는다(13.1절 7번) |

문자열 집합이 두 패키지에 걸치는 경우(결함 종류, 거부 코드)는 양쪽에 같은 값을 두고 W3-02의 테스트가 일치를 확인한다(18.4절 `test_shared_names.py`). 이전 웨이브의 모듈은 평범하게 import한다.

같은 웨이브의 짝(W3-02와 W3-03)은 **상대의 파일이 없거나 반쯤 쓰인 상태에서도** 자기 검사가 끝나야 한다. 그래서 `HubHost`와 `HubPort`의 멤버는 양쪽 테스트가 이 문서에 적힌 이름 집합과 견주고(18.4절 `test_structural_protocols`, 18.5절 `test_hub_surface`), 실물끼리의 조립은 두 파일이 다 있을 때만 도는 18.5절의 `test_bundled_with_real_core`가 웨이브 끝의 합동 관문에서 확인한다.

### 2.5 라이브러리 사용 규칙 (연구 색인의 구속 문장)

`httpx`는 `sim/front_inproc.py`에서만, `websockets`는 `sim/front_server.py`에서만 import한다(아키텍처 4.3절 규칙 7). 아래는 색인의 문장 그대로이며, 전면은 **클라이언트가 이 규칙을 지키는지 시험할 수 있게** 만들어진다(12절).

httpx:

- DO | Classify failures as NOT_SENT / AMBIGUOUS / RESPONDED; re-send an order only on NOT_SENT, otherwise reconcile first
- DO | Set all four timeouts and add `asyncio.timeout()` for a total deadline (`read` is per chunk)
- DO | Put `verify`, `limits`, `retries` on `AsyncHTTPTransport` when passing `transport=`; client-level values are then ignored
- DO | Use two clients (query with keep-alive, order without) created inside the running loop
- DO | Set the `httpx` logger to WARNING; INFO lines contain full URLs
- DO NOT | Catch `TimeoutError` or `OSError` for httpx failures; catch `httpx.TransportError` subclasses
- DO NOT | Blind-retry `ReadTimeout`, `ReadError`, `RemoteProtocolError`, `WriteTimeout`, a cancelled call or a 5xx on an order
- DO NOT | Use `ASGITransport` to test timeouts, lifespan or streaming

websockets:

- DO | Import from `websockets.asyncio.client`; pass `proxy=None` and an explicit `ssl=` context
- DO | Add your own backoff after short sessions: the reconnect iterator has none once a connect succeeded (511 cycles in 0.5 s)
- DO | Re-LOGIN and re-REG from local state on every connection; one reader task; echo the JSON PING unchanged
- DO | Run a "time since last frame" watchdog; keep `ping_interval=None` until the real server is known to answer Ping frames
- DO | Make TLS certificate errors and repeated LOGIN rejections fatal; wrap the iterator in `contextlib.aclosing`
- DO NOT | Treat `ConnectionClosedOK` as finished, call `recv()` from two tasks, or block the reader with DB/LLM work
- DO NOT | Trust the mock's error codes 9001–9003, PING rule or kick sequence: they are inventions of the mock

시뮬레이터 쪽 적용: 서버는 `websockets.asyncio.server`에서 import하고 `ping_interval=None`으로 띄운다. 프레임은 항상 `str`(JSON 텍스트)로 보낸다(dict를 `send()`하지 않는다). 모의 전송은 타임아웃을 흉내 내지 않으므로 `SimTransport`가 `Clock`에서 직접 자고 예외를 던진다(12.1절). 마지막 문장 때문에 시뮬레이터의 PING 주기·끊는 순서·WS 오류 코드는 "시뮬레이터의 발명"으로 표시하고(15.2절), 클라이언트는 그 값에 기대면 안 된다.

### 2.6 숫자

- `float` 연산은 `sim/market.py` 내부에서만 한다(아키텍처 5.2절). `market.py` 밖으로 나가는 값은 정수(원, 주)다. 다른 `sim/` 파일의 설정값은 정수 단위(`*_ms`, `*_bps`, `*_ppm`, `*_pct`)나 `Decimal`이다.
- 율은 ppm 정수로 둔다(0.35% = 3500). 시나리오의 율 문자열(`"0.0035"`)은 `Decimal`로 읽어 ppm으로 바꾸며, ppm 정수가 아니면 `ScenarioError`.
- 틱·가격 제한폭은 시뮬레이터가 **자기 표**로 계산한다(5.2절). `market/` 패키지의 함수를 쓰지 않는다(클라이언트 사전 검사와 독립이어야 S15가 의미가 있다).


## 3. `sim/config.py` (W2-05)

### 3.1 내부 이름: `SimApi`, `SimErr`

```python
class SimApi(StrEnum):
    TOKEN_ISSUE = "token_issue";  TOKEN_REVOKE = "token_revoke"
    QUOTE = "quote";  BOOK = "book";  MINUTE_BARS = "minute_bars";  DAILY_BARS = "daily_bars"
    INSTRUMENTS = "instruments"
    BUY = "buy";  SELL = "sell";  CANCEL = "cancel"
    CASH = "cash";  HOLDINGS = "holdings";  OPEN_ORDERS = "open_orders";  FILLS = "fills"
    ORDER_HISTORY = "order_history";  ACCOUNT_IDENTITY = "account_identity"

API_LANE: Final[Mapping[SimApi, CallLane]]
```

부록 B.2의 16개 TR과 1:1이다. 대응은 포트 메서드로 읽는다: `TOKEN_ISSUE`·`TOKEN_REVOKE` = 토큰 발급·폐기(`AUTH`), `QUOTE` = `get_quote`, `BOOK` = `get_book`, `MINUTE_BARS`·`DAILY_BARS` = `get_minute_bars`·`get_daily_bars`, `INSTRUMENTS` = `list_instruments`(이상 `QUOTE` 차선), `BUY`·`SELL` = `place_order`의 매수·매도 TR, `CANCEL` = `cancel_order`(이상 `ORDER`), `CASH` = `get_cash`, `HOLDINGS` = `get_holdings`, `OPEN_ORDERS` = `list_open_orders`, `FILLS` = `list_fills_today`, `ORDER_HISTORY` = `list_order_history`, `ACCOUNT_IDENTITY` = `account_identity`(이상 `ACCOUNT`).

`quota.py`·`faults.py`·`journal.py`(같은 웨이브)는 `SimApi`를 import하지 않고 그 **문자열 값**(`str`)을 받는다.

```python
class SimErr(StrEnum):  # 값 = 소문자 이름
    TOKEN_EXPIRED, AUTH_FATAL, RATE_LIMITED, BUSY, BAD_REQUEST, UNKNOWN_API,
    UNKNOWN_SYMBOL, MARKET_CLOSED, HALTED, UNSUPPORTED, BAD_QTY, OFF_TICK, OUT_OF_BAND, NO_CASH, NO_QTY,
    CANCEL_NOT_FOUND, CANCEL_NOTHING_LEFT,
    WS_LOGIN_FAILED, WS_REG_PACING, WS_REG_LIMIT, WS_BAD_REQUEST, INTERNAL
```

| `SimErr` | 발생 | 표현(기본 방언. 코드·문구는 14.5절) |
|---|---|---|
| `TOKEN_EXPIRED` | 만료·폐기·모르는 토큰, 인증 헤더 없음 | 만료 신호 형태(3.3절 `expired_token_signal`) |
| `AUTH_FATAL` | 자격 증명 항목이 없거나 빈 값, 결함 `auth_fatal` | HTTP 200 + 본문 코드 |
| `RATE_LIMITED` | 유량 창 초과, 결함 `rate_limit` | **HTTP 429** + 본문(한도와 대상 TR이 든 문구) |
| `BUSY` | 결함 `sim_err(err="busy")` | HTTP 200 + 본문 코드 |
| `BAD_REQUEST`, `UNKNOWN_API` | 필수 키 누락·형식 오류·방언과 어긋난 요청 모양 / 모르는 TR id | HTTP 200 + 본문 코드(경로 자체가 없으면 HTTP 404) |
| `UNKNOWN_SYMBOL` … `CANCEL_NOTHING_LEFT` (11개) | 7.3절 거부 행렬 | HTTP 200 + 본문(업무 코드가 든 문구) |
| `WS_*` (4개) | 15절 | WS 응답 프레임의 0이 아닌 결과 코드 |
| `INTERNAL` | 시뮬레이터 내부 예외 | HTTP 500 + 평문 |

### 3.2 `SimConfig`

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class SimConfig:
    @classmethod
    def from_settings(cls, settings: TraderSettings) -> SimConfig: ...
    def with_overrides(self, overrides: Mapping[str, object]) -> SimConfig: ...   # ConfigError(problems=…)
```

`core/settings.py`는 동결이므로 `SIM_*` 9개 밖의 조절값은 환경 변수가 아니라 이 dataclass의 기본값(모듈 상수)이고, 시나리오의 `[sim]` 표로만 덮어쓴다. `with_overrides`는 모르는 이름·타입 불일치·범위 위반을 전부 모아 `ConfigError`로 올린다.

| 필드 | 타입 | 기본값 | 뜻 |
|---|---|---|---|
| `trade_date` / `seed` / `tick_interval_s` / `initial_cash_krw` / `dialect_name` / `llm_latency_s` | `date`/`int`/`int`/`int`/`str`/`int` | `SIM_TRADE_DATE` / `SIM_SEED` / `SIM_TICK_INTERVAL_S` / `SIM_INITIAL_CASH_KRW` / `SIM_DIALECT` / `SIM_LLM_LATENCY_S` | 설정에서 온다 |
| `regime_proxies` | `tuple[str, ...]` | `AGENT_REGIME_PROXIES` | 유니버스에 반드시 넣는 ETF |
| `universe_max` | int | 60 | 시드 파일의 앞에서부터 가져오는 종목 수 상한(국면 대용 ETF는 따로 언제나 넣는다) |
| `history_days` | int | 120 | 생성하는 과거 일봉 수 |
| `book_levels` | int | 5 | 호가 단계 수 |
| `noise_scale_pct` | int | 100 | 잡음·시장 요인·점프의 배율. 0이면 대본 경로만 남는다 |
| `http_latency_ms` | int | 20 | 요청 처리 뒤 응답까지 |
| `ack_push_delay_ms` / `fill_delay_ms` / `balance_push_delay_ms` | int | 30 / 50 / 10 | 접수 프레임 / 체결 반영(매칭 시각 기준) / 잔고 프레임(체결 기준) |
| `cancel_apply_ms` | int | 100 | 취소 접수에서 적용까지(취소·체결 경합 창) |
| `participation_cap_pct` | int | 25 | 대기 주문이 한 틱의 거래량에서 가져가는 상한(%) |
| `at_price_share_pct` | int | 50 | 같은 가격 체결 가운데 내 쪽 대기열에 닿는 몫(%) |
| `fee_rate_ppm` / `fee_round_unit_krw` | int | 3500 / 10 | 편도 수수료율 / 절사 단위 |
| `tax_rate_stock_ppm` / `tax_rate_etf_ppm` | int | 2000 / 0 | 매도 세율(주식 / ETF·ETN), 1원 미만 절사 |
| `quota_window_ms` | int | 1000 | 유량 창 |
| `quota_quote_per_window` / `quota_account_per_window` / `quota_order_per_window` | int | 3 / 1 / 5 | 차선별 TR당 창 안 허용 건수(부록 B의 실전 가정). 방언 `limits_strict`는 전부 1 |
| `quota_count_rejected` | bool | True | 거부된 호출도 창에 센다 |
| `token_ttl_s` / `token_min_issue_interval_s` | int | 86400 / 600 | 토큰 수명 / 예절 감사 E4의 문턱 |
| `page_size` / `chart_page_size` | int | 20 / 300 | 목록 TR / 차트 TR의 페이지 크기 |
| `ws_ping_interval_s` / `ws_ping_grace_s` | int | 25 / 120 | PING 주기(클라이언트 워치독 기본값의 절반보다 짧아야 한다) / 되돌림이 없으면 끊는 시간 |
| `ws_login_timeout_s` / `ws_reg_min_gap_ms` / `ws_max_symbols` | int | 10 / 250 / 100 | LOGIN 대기 / 제어 메시지 최소 간격 / 등록 종목 상한 |
| `ws_frame_batch_max` / `ws_out_queue_max` | int | 20 / 20000 | 실시간 프레임 하나의 항목 수 상한 / 세션 송신 큐 |
| `vi_dynamic_bps_kospi` / `vi_dynamic_bps_other` / `vi_static_bps` | int | 300 / 600 / 1000 | VI 문턱(6.3절) |
| `vi_duration_s` / `vi_random_end_max_s` | int | 120 / 30 | VI 단일가 시간 / 무작위 연장 상한 |
| `resend_window_s` | int | 120 | 예절 감사 E2의 창 |
| `check_invariants` | bool | True | 틱·요청마다 `Exchange.check_invariants()` |
| `journal_max_entries` | int | 400000 | 넘으면 `SimInternalError` |

### 3.3 `SimDialect`

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class SimDialect:
    name: str = "default"
    rc_as_string: bool = False                      # 결과 코드를 문자열로(REST 봉투와 WS 응답 모두)
    errors_as_http200: bool = False                 # RATE_LIMITED도 HTTP 200
    token_requires_api_id: bool = False             # 토큰 발급 요청에 TR id 헤더(spec.H_API_ID)가 없으면 BAD_REQUEST
    token_returns_code: bool = True                 # 발급 응답에 결과 코드 키를 넣는가(명명된 방언 없음)
    token_expires_tz: Literal["KST", "UTC"] = "KST"
    expired_token_signal: Literal["body_code", "top_code", "http_401"] = "body_code"
    paging_first_request: Literal["send_n", "omit"] = "send_n"
    market_price_value: Literal["empty", "omit", "zero"] = "empty"
    fills_price_key_index: int = 0                  # 체결가 키 후보 목록(spec)의 몇 번째 키로 보내는가
    open_orders_shape: Literal["all_symbols", "by_symbol"] = "all_symbols"
    query_venue: Literal["integrated_ok", "krx_only"] = "integrated_ok"
    ws_account_item: Literal["empty_list", "blank_string"] = "empty_list"
    ws_fill_qty_field: bool = True
    quota_profile: Literal["lanes", "strict"] = "lanes"

DIALECTS: Final[Mapping[str, SimDialect]]           # 아키텍처 14.2절의 13개 이름
def dialect_by_name(name: str) -> SimDialect        # 모르는 이름은 ConfigError
```

| 방언 이름 | 기본과 다른 필드 | 맞는 클라이언트 설정(아키텍처 14.2절·부록 B의 스위치) |
|---|---|---|
| `rc_string` | `rc_as_string=True` | 없음(둘 다 받아야 한다) |
| `err_http200` | `errors_as_http200=True` | 없음(본문 코드를 먼저 본다) |
| `token_with_api_id` | `token_requires_api_id=True` | `AUTH_SEND_API_ID_HEADER=true` |
| `token_utc` | `token_expires_tz="UTC"` | `TOKEN_EXPIRES_TZ=UTC` |
| `paging_omit` | `paging_first_request="omit"` | `PAGING_FIRST_REQUEST=omit` |
| `market_price_zero` | `market_price_value="zero"` | `ORDER_MARKET_PRICE_VALUE=zero` |
| `fill_price_alt` | `fills_price_key_index=1` | `FILLS_PRICE_KEYS`(두 번째 키를 읽을 수 있어야 한다) |
| `open_orders_alt` | `open_orders_shape="by_symbol"` | `OPEN_ORDERS_SHAPE=by_symbol` |
| `venue_krx_only` | `query_venue="krx_only"` | `QUERY_VENUE_CODE` = `spec.QUERY_VENUE_ALT` |
| `ws_account_item_blank` | `ws_account_item="blank_string"` | `WS_ACCOUNT_REG_ITEM=blank_string` |
| `ws_no_fill_qty` | `ws_fill_qty_field=False` | 없음(기본 `WS_FILL_QTY_SOURCE=crosscheck`가 누적 차이만으로 동작해야 한다) |
| `limits_strict` | `quota_profile="strict"` | 없음(거부에서 간격을 학습해야 한다) |

`SIM_DIALECT`는 이름 하나다(조합 없음). 방언은 설정에서만 오고 시나리오 TOML에는 없다. 테스트가 명명되지 않은 조합을 쓰려면 `dataclasses.replace`로 만들어 `SimKiwoom(dialect=…)`에 넘긴다. 필드별 처리 위치와 엄격함의 방향은 14.4절. 셋째 열을 기계가 읽는 형태가 `DIALECT_CLIENT_SETTINGS`다(3.4절. 계약 테스트의 정렬 실행이 쓴다).

### 3.4 그 밖의 공개 이름

```python
def rng_stream(seed: int, name: str) -> random.Random
    # random.Random(int.from_bytes(sha256(f"{seed}:{name}".encode()).digest()[:8], "big"))
def stable_u64(seed: int, *parts: object) -> int        # sha256(f"{seed}:" + ":".join(map(str, parts)))의 앞 8바이트
SIM_CLOSED_DAYS: Final[frozenset[date]]
    # 평일 휴장일: 2026-06-03, 07-17, 08-17, 09-24, 09-25, 10-05, 10-09, 12-25, 12-31, 2027-01-01.
    # 이 밖의 날짜는 평일이면 개장으로 본다. 그날의 휴장 여부(6.1절)와 일봉 이력의 날짜(6.5절)에 쓴다.
SIM_LATE_OPEN_DAYS: Final[Mapping[date, time]]          # {2027-01-04: 10:00}. 그날의 개장 시각(종료는 그대로)
DIALECT_CLIENT_SETTINGS: Final[Mapping[str, Mapping[str, str]]]
    # 방언 이름(13개 전부가 키) → 클라이언트를 그 방언에 맞추는 환경 설정. 맞출 것이 없으면 빈 dict.
    #   token_with_api_id     {"KIWOOM_WIRE_AUTH_SEND_API_ID_HEADER": "true"}
    #   token_utc             {"KIWOOM_WIRE_TOKEN_EXPIRES_TZ": "UTC"}
    #   paging_omit           {"KIWOOM_WIRE_PAGING_FIRST_REQUEST": "omit"}
    #   market_price_zero     {"KIWOOM_WIRE_ORDER_MARKET_PRICE_VALUE": "zero"}
    #   open_orders_alt       {"KIWOOM_WIRE_OPEN_ORDERS_SHAPE": "by_symbol"}
    #   venue_krx_only        {"KIWOOM_WIRE_QUERY_VENUE_CODE": spec.QUERY_VENUE_ALT}
    #   ws_account_item_blank {"KIWOOM_WIRE_WS_ACCOUNT_REG_ITEM": "blank_string"}
```

`sim/config.py`가 `spec`에서 읽는 이름은 `QUERY_VENUE_ALT` 하나다.

## 4. `sim/scenario.py` (W2-05)

### 4.1 TOML 스키마

파일은 `tomllib`으로 읽는다. **모르는 표·키는 오류다**(오타가 조용히 무시되지 않게). 시나리오는 **시뮬레이터 쪽 사실만** 담는다: trader 설정은 담지 않는다(e2e는 테스트가, `sim day`는 CLI·환경이 준다. `testing.md` 9.3절).

- 시각: `"HH:MM"` 또는 `"HH:MM:SS"` 문자열(KST, 그날).
- 종목 참조: 6자리 코드, 별칭(`@S01` 등, 5.3절), 역할(`$target` 등, `[roles]`에 선언된 이름). `SimKiwoom`이 조립할 때 코드로 푼다.
- 백분율·율: TOML 정수·실수·문자열 모두 받아 `Decimal(str(v))`로 저장한다.

| 표 | 키 | 타입(기본값) | 뜻·검증 |
|---|---|---|---|
| `[scenario]` | `name` | str(필수) | 번들 파일은 파일 이름(확장자 제외)과 같아야 한다 |
| | `title_ko` | str(`""`) | 리포트·대시보드 표시용 |
| | `extends` | str(없음) | 부모 시나리오 이름. 깊이 3까지, 순환은 오류. 병합 규칙은 4.3절 |
| `[roles]` | `<역할> = <종목 참조>` | `DEFAULT_ROLES` | 테스트가 종목을 가리키는 이름(`testing.md` 9.1절: `target`, `other`, `third`, `near_limit`). 기본값 `target = "@S01"`, `other = "@S02"`, `third = "@S03"`, `near_limit = "@S04"`. 역할 이름은 `^[a-z][a-z0-9_]*$`, 값에 `$역할`은 쓸 수 없다 |
| `[session]` | `closed` | bool(날짜로 정한다) | 휴장일(체결·호가·세션 프레임 없음, 주문은 `MARKET_CLOSED`). 기본: 주말이거나 `SIM_CLOSED_DAYS`에 있으면 참 |
| | `open` / `close` | 시각(`09:00` / `15:30`) | 시뮬레이터 거래소의 그날 시각. `open`의 기본은 `SIM_LATE_OPEN_DAYS`에 그 날짜가 있으면 그 값(2027-01-04는 10:00) |
| | `closing_auction_min` / `pre_open_min` | int(10 / 30) | 연속 매매 종료 = `close` − 앞의 값, 시가 단일가 접수 시작 = `open` − 뒤의 값 |
| `[account]` | `cash_krw` | int(`SIM_INITIAL_CASH_KRW`) | 시작 예수금. **번들 시나리오는 적지 않는다**(테스트가 `SIM_INITIAL_CASH_KRW`로 정한다) |
| | `holdings` | `[{symbol, qty, avg_cost}]`(빈 목록) | 시작 보유. **원장에는 없는 보유다** — trader는 이것을 예상 밖 보유로 본다(아키텍처 F40). 평범한 보유는 진입으로 만든다 |
| | `fee_rate` / `tax_rate_stock` / `tax_rate_etf` | 율 문자열(`SimConfig` 값) | 예: `"0.0035"`. `fee_calibration`이 시드와 다르게 준다 |
| | `account_no` | 숫자 문자열(`"5012345678"`) | 계좌 확인 TR이 돌려주는 가짜 계좌번호 |
| `[sim]` | `<SimConfig 필드>` | 필드 타입 | 3.2절 표의 설정 유래 7개를 뺀 필드만 |
| `[universe]` | `symbols` | 코드 배열(시드 파일) | 유니버스를 직접 지정 |
| `[[instrument]]` | `symbol`(필수), `name`, `market`, `instrument_class`, `prev_close`, `adv_krw`, `sigma_daily_bps`, `beta_pct`, `spread_ticks`(1~5), `flags`, `tradable`, `history`, `noise_pct`(0~100) | 5.1절 `SimInstrument`의 같은 이름 필드 | 종목 속성 덮어쓰기. `flags`는 `InstrumentFlag` 값 배열(`preferred`·`other` 제외. 5.1절 6번), `history`는 6.5절의 모양 이름 |
| `[[path]]` | `symbol`(필수), `kind`(필수), `id` | | 종목별 강제 경로. `kind`별 키는 아래. 시각은 정규 개장(09:00) 기준으로 적고 늦은 개장일에는 개장 지연만큼 밀린다(6.2절) |
| | `gap` | `pct` | 시가 갭(전일 종가 대비 %) |
| | `ramp` | `at`, `over_s`, `pct`, `volume_mult`(1) | `at`부터 `over_s`초에 걸쳐 기준선을 `pct`% 옮긴다 |
| | `jump` | `at`, `pct`, `volume_mult`(1) | `at` 이후 첫 틱 **하나에** `pct`%(대본의 "한 틱 갭"). 자동 VI를 일으키지 않는다(6.3절) |
| | `volume` | `at`, `over_s`, `volume_mult` | 거래량만 배수 |
| | `vi` | `at`, `duration_s`(`vi_duration_s`), `pct`(0), `release_frame`(true) | 그 시각에 VI를 강제(길이는 정확히 `duration_s`. 무작위 연장 없음). `pct`는 해제 가격의 이동, `release_frame=false`면 해제 프레임을 보내지 않는다 |
| | `halt` | `at`(개장 전부터), `until`(장 종료까지) | 거래정지 창(6.3절). 창 동안 종목 기준 정보 TR도 정지로 답한다(14.3절) |
| `[[fault]]` | `id`, `kind`(필수), `api`, `symbol`, `side`, `nth`, `at`, `until`, `times`(1), `probability_pct`(100) + 종류별 매개변수 | 10.2절 | 결함 규칙. `kind`는 `FAULT_KINDS`의 하나, `api`는 `SimApi` 값 배열 |
| `[[fill_script]]` | `id`, `symbol`, `side`, `nth`(1), `steps=[{after_s, qty 또는 pct}]`, `then`(`"stall"`\|`"model"`) | 7.5절 | 맞는 n번째 접수 주문의 체결을 대본대로. `pct`는 주문 수량 대비 % |
| `[[external]]` | `id`, `at`, `kind`(`order`\|`holding`\|`cash`), `symbol`, `side`, `qty`, `price`, `delta_qty` 또는 `delta_pct`, `delta_krw`, `push`(true) | 7.7절 | 계좌 밖에서 일어난 변화 |
| `[[operator]]` | `at`(필수), `action`(필수: `approve`\|`deny`\|`kill`\|`pause`\|`resume`\|`reset`), `symbol`, `within_s`(600), `reason` | | 운영자 행동(아키텍처 14.1절). `symbol`·`within_s`는 `approve`·`deny`에서만, `reason`(200자까지)은 `resume`·`reset`이 아닌 넷에서만 쓴다(다른 `action`에 적으면 오류). 시뮬레이터는 **실어 나르기만** 한다(`Scenario.operator`). 재생은 `app/simday.py`와 `testkit/harness.py`가 하고(W4-04) 한 행의 뜻은 아래 재생 규칙이 정한다 |
| `[[llm]]` | `call` 또는 `at`(둘 중 하나), `status`(`"OK"`), `latency_s`(`SIM_LLM_LATENCY_S`), `market_view`(`"neutral"`), `data_quality`(`"ok"`), `entries`, `holdings`, `summary_ko`, `error` | 4.4절 | LLM 대본의 한 단계(아키텍처 14.1절) |
| | `entries[]` | `symbol` 또는 `slot`, `conviction`(`"high"`), `size_bucket`(`"full"`), `entry_style`(`"marketable_limit"`), `stop_loss_pct`(3.0), `take_profit_pct`(7.0), `expected_move_pct`(5.0), `max_hold_days`(1), `thesis_ko`, `invalidation_ko`, `evidence`(`["momentum"]`) | `EntryProposal`의 같은 이름 필드 |
| | `holdings[]` | `symbol` 또는 `slot`, `action`(필수), `new_stop_loss_pct`, `reason_ko` | `HoldingAction` |

번들 시나리오(16절)는 `[[operator]]`·`[[llm]]`을 쓰지 않는다 — e2e의 판단 대본과 운영자 행동은 테스트가 쥔다(`testing.md` 9.3절). 두 표는 손으로 쓴 시나리오를 `sim day`나 `Harness`로 돌릴 때를 위한 것이다.

**재생 규칙**(두 표의 뜻은 여기에서만 정한다. 재생하는 코드(`app/simday.py`, `testkit/harness.py`)와 그 시험은 W4-04의 몫이고 부록 A에 그 수용 기준으로 적혀 있다):

1. `[[operator]]` 한 행은 명령 하나다. `at`에 원장의 `commands`에 넣고(HTTP를 거치지 않는다), 출처는 언제나 `CommandSource.DASHBOARD`다(여섯 동작을 모두 받는 출처는 이것뿐이다. core `COMMAND_CATALOGUE`). 행위자는 `dashboard:scenario`, `idempotency_key`는 `scenario-operator-<행 순번>`(1부터)이고, `new_command`의 `wall_now`는 그 실행이 trader에 준 `wall`의 시각이다(업무 시계와 다를 수 있고, 명령의 수명은 `wall`로 잰다). 같은 시각의 행은 적힌 순서대로 넣는다. `at`은 늦은 개장일에도 밀리지 않는다.

| `action` | 명령 종류(`core/commands.py`) | payload |
|---|---|---|
| `approve` / `deny` | `approval.decide` | `approval_id` = 대기 중인 승인 요청 가운데 그 의도의 종목이 `symbol`인(적지 않았으면 전부) 가장 오래된 것, `verdict` = `action`과 같은 값의 `ApprovalVerdict`, `note` = `reason`. `at`에 맞는 요청이 없으면 업무 시계로 1초마다 다시 보면서 `within_s`초까지 기다려 처음 나타난 것에 쓰고, 끝까지 없으면 넣지 않는다. 한 요청에는 한 행만 쓴다 |
| `kill` / `pause` | `trading.kill` / `trading.pause` | `reason_text` = `reason` |
| `resume` | `trading.resume` | `expect_version` = 넣는 순간의 `TradingStateRecord.version` |
| `reset` | `trading.reset` | `expect_version`은 위와 같고 `ack_reasons` = 넣는 순간의 `TradingStateRecord.reasons` |

2. `[[llm]]`이 한 줄이라도 있으면 판단 모델은 `SimKiwoom.decision_model()`(4.4절)이다. `fallback`은 주지 않는다(`app/simday.py`는 `llm` 패키지를 import할 수 없다. 아키텍처 4.3절 규칙 6): 맞는 단계가 없는 호출은 "진입 없음·전부 `HOLD`"가 되고(4.4절 2번), 대본이 실패 상태를 연달아 내면 실제 모델일 때처럼 trader의 차단기가 다음 사이클부터 규칙 모델로 넘긴다(`agent.md`의 `build_model_set(override=…)`). trader 설정은 `sim day --llm fake`와 같은 둘(`LLM_MODE=llm`, 가짜 `LLM_API_KEY`)이어야 하므로, 재생하는 쪽은 설정을 만들기 전에 `load_scenario`로 시나리오를 먼저 읽는다.
3. `[[operator]]`에 `approve`나 `deny`가 한 줄이라도 있으면 trader 설정은 `APPROVAL_MODE=manual`이다. 기본값 `auto`에서는 승인 요청이 생기지 않아 그 행을 쓸 곳이 없다. 실행에 직접 준 `APPROVAL_MODE`가 있으면 그것이 이긴다. 이 설정과 2번의 두 설정은 `testing.md` 7.1.1절의 `script_settings`가 만든다.

### 4.2 자료형과 적재 API

```python
class ScenarioError(ConfigError): ...          # problems = ("<표>[<n>].<키>: 이유", …) 전부 모아서

@dataclass(frozen=True, slots=True, kw_only=True)
class Scenario:
    name: str; title_ko: str
    roles: Mapping[str, str]                               # 역할 → 종목 참조(조립 뒤에는 코드)
    session: SessionSpec; account: AccountSpec
    sim_overrides: Mapping[str, object]
    universe_symbols: tuple[str, ...] | None
    instruments: tuple[InstrumentSpec, ...]; paths: tuple[PathSpec, ...]; faults: tuple[FaultSpec, ...]
    fill_scripts: tuple[FillScriptSpec, ...]; externals: tuple[ExternalSpec, ...]
    operator: tuple[OperatorAction, ...]; llm: tuple[LlmStep, ...]
    def evolve(self, **changes: object) -> Scenario        # dataclasses.replace 뒤 재검증

DEFAULT_ROLES: Final[Mapping[str, str]]
FAULT_KINDS: Final[frozenset[str]]    # 10.2절 표의 kind 전부(faults.FaultKind와 같은 값)
PATH_KINDS: Final[frozenset[str]]     # {"gap", "ramp", "jump", "volume", "vi", "halt"}
HISTORY_SHAPES: Final[frozenset[str]] # {"random", "flat", "uptrend", "downtrend", "breakout_base", "pullback_base"}

def bundled_scenarios() -> tuple[str, ...]                          # sim/scenarios/*.toml 이름(정렬)
def load_scenario(name_or_path: str | Path) -> Scenario
def parse_scenario(text: str, *, name: str = "inline") -> Scenario  # 테스트의 인라인 시나리오
def scenario_digest(scenario: Scenario) -> str                      # 정규화 JSON의 sha256(hex)
```

하위 자료형은 전부 `@dataclass(frozen=True, slots=True, kw_only=True)`이고 필드 이름은 TOML 키와 같다: `SessionSpec`(`closed: bool | None`, `open`·`close: time | None`, 분 둘), `AccountSpec`(율은 `*_ppm: int | None`), `HoldingSpec`, `InstrumentSpec`(`symbol` 외 전부 `| None`), `PathSpec`(`at`·`until`은 `time | None`, `pct`·`volume_mult`는 `Decimal`), `FaultSpec`(`id, kind, api: tuple[str, ...], symbol, side: Side | None, nth: int | None, at, until, times: int, probability_pct: int, params: Mapping[str, str | int | bool]`), `FillStep`(`after_s`, `qty: int | None`, `pct: int | None` — 정확히 하나), `FillScriptSpec`, `ExternalSpec`(`delta_qty`·`delta_pct`는 많아야 하나), `OperatorAction`, `LlmEntry`, `LlmHolding`, `LlmStep`(열거형 필드는 core 열거형으로 바꿔 둔다: `DecisionStatus`, `MarketView`, `DataQuality`, `Conviction`, `SizeBucket`, `EntryStyle`, `HoldingActionKind`, `EvidenceTag`). `id`가 없는 `[[path]]`·`[[fault]]`·`[[fill_script]]`·`[[external]]` 행은 `p<n>`·`f<n>`·`s<n>`·`x<n>`(병합 뒤 순번, 1부터)을 받는다. 종목 필드는 **참조 그대로** 보관하고 `universe.resolve_scenario`(5.1절)가 코드로 바꾼다.

`load_scenario` 해석 순서: (1) 경로 구분자가 있거나 `.toml`로 끝나면 파일 경로, (2) 번들 이름과 정확히 일치. 못 찾으면 `ScenarioError`(번들 이름 목록을 문구에 넣는다). 번들 파일은 `importlib.resources.files("kiwoom_agent.sim") / "scenarios"`에서 읽는다(`sim/scenarios/`에는 `__init__.py`를 두지 않는다).

### 4.3 `extends` 병합

1. 부모를 먼저 (재귀적으로) 읽어 원시 dict를 얻는다.
2. 단일 표(`[scenario]`, `[roles]`, `[session]`, `[account]`, `[sim]`, `[universe]`)는 키 단위로 자식이 덮어쓴다. `[scenario].name`·`title_ko`는 상속하지 않는다.
3. `[[instrument]]`는 `symbol` 참조 문자열이 같은 행끼리 키 단위로 합친다(자식 우선). 없으면 붙인다.
4. 그 밖의 표 배열은 부모 행 뒤에 자식 행을 붙인다. `id`가 같은 행은 자식 행이 부모 행을 **대체**하고, 자식 행이 `{id = "…", disabled = true}`면 그 `id`의 행을 지운다.
5. 병합 결과 전체를 4.1절 규칙으로 한 번 검증한다.

### 4.4 `ScenarioDecisionModel` (LLM 대본 재생기)

`app/simday.py`는 `testkit`의 가짜를 import할 수 없으므로(아키텍처 4.3절), 시나리오의 `[[llm]]`을 재생하는 `DecisionModel` 구현은 `sim`에 둔다. e2e는 이것을 쓰지 않는다(`testkit.fakes.ScriptedDecisionModel`). 소비자(W4-04)는 `LLM_MODE=llm`으로 두고 이 모델을 `TraderOverrides.decision_model`로 넘긴다(4.1절 재생 규칙 2번). 규칙 모델이 아니므로 사이클 게이트의 "변화 없음" 생략이 적용된다 — 그래서 단계는 호출 순번(`call`)보다 시각(`at`)으로 적는 쪽이 안전하다.

```python
class ScenarioDecisionModel:                       # core.ports_services.DecisionModel 구현
    def __init__(self, steps: Sequence[LlmStep], *, clock: Clock, resolve: Callable[[str], str],
                 default_latency_s: int, name: str = "script:scenario",
                 fallback: DecisionModel | None = None) -> None: ...
    name: str
    calls: int                                     # 지금까지의 decide_cycle 호출 수
    async def decide_cycle(self, request: CycleRequest) -> DecisionOutcome: ...
    async def aclose(self) -> None: ...
```

`decide_cycle` 알고리즘(예외를 내지 않는다. 내부 예외는 `DecisionOutcome(status=INTERNAL_ERROR)`):

1. `calls += 1`. 아직 쓰지 않은 단계 가운데 `call == calls`인 것, 없으면 `at ≤ kst_time_of(clock.now())`인 가장 이른 것을 고르고 "사용됨"으로 표시한다.
2. 단계가 없으면: `fallback`이 있으면 그 결과를 그대로 반환, 없으면 5번을 "진입 없음·전부 `HOLD`"로 수행한다(지연 0).
3. `latency = step.latency_s`(없으면 `default_latency_s`). `latency > request.deadline_s`면 `clock.sleep(request.deadline_s)` 뒤 `status=TIMEOUT`을 반환한다. 아니면 `clock.sleep(latency)`.
4. `step.status`가 `OK`가 아니면 `DecisionOutcome(status=step.status, calls=(call,), model_name=name, error=step.error or "scripted")`.
5. `OK`: `CycleDecision`을 만든다. `snapshot_id = request.snapshot_token`. `holdings`는 `request.context.holdings`의 **모든 행**에 하나씩(대본의 `symbol`(`resolve` 뒤)이나 `slot`이 맞으면 그 행동, 아니면 `HOLD`·사유 `"대본 기본값"`·증거 `[EvidenceTag.TIME_IN_TRADE]`). `entries`는 대본 항목 가운데 `request.context.candidates`에 그 종목(또는 슬롯)이 있는 것만 — 없는 항목은 빼고 `summary_ko`에 `"(후보 아님: <종목>)"`을 덧붙인다. 수치는 `float(Decimal)`로 넣는다. `entries`가 비면 `no_entry_reason_ko = "대본: 진입 없음"`, 아니면 `None`.
6. `DecisionOutcome(status=OK, value=decision, calls=(call,), model_name=name)`.

`call`은 단계마다 하나 만드는 `ModelCall`이다(판단 기록이 실제 LLM일 때와 같은 모양이 되고 불변식 I11의 "모델 호출"을 만족한다): `run_id=request.run_id`, `provider="script"`, `model=name`, `status`, `attempt=1`, 토큰·비용 0, `latency_ms`, `started_at`·`finished_at`(시계), `prompt_version=about.PROMPT_VERSION`, `schema_version=about.DECISION_SCHEMA_VERSION`, `user_text=f"scripted step {n}"`, `request_hash=sha256(user_text)`, `response_text`=결정의 JSON(실패면 `None`). 2번의 기본 응답(대본 없음)도 같은 방식으로 하나 만든다.

## 5. `sim/universe.py` (W2-05)

### 5.1 종목

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class SimInstrument:
    symbol: str; alias: str; name: str
    market: Market; instrument_class: InstrumentClass
    prev_close: int; upper_limit: int; lower_limit: int
    adv_krw: int; sigma_daily_bps: int; beta_pct: int; spread_ticks: int
    flags: frozenset[InstrumentFlag]; tradable: bool
    history: str; noise_pct: int
    @property
    def adv_shares(self) -> int: ...                # max(1, adv_krw // prev_close)

@dataclass(frozen=True, slots=True)
class SeedRow:
    symbol: str; name: str | None = None
    market: Market | None = None; instrument_class: InstrumentClass | None = None

class Universe:
    def __init__(self, instruments: Sequence[SimInstrument]) -> None: ...
    def get(self, symbol: str) -> SimInstrument | None: ...
    def resolve(self, symbol_or_alias: str) -> str: ...        # 못 풀면 KeyError
    def symbols(self, market: Market | None = None) -> tuple[str, ...]: ...   # 코드순
    def __iter__(self) -> Iterator[SimInstrument]: ...; def __len__(self) -> int: ...

def load_seed_rows() -> tuple[SeedRow, ...]
def build_universe(config: SimConfig, scenario: Scenario, *, seed_rows: Sequence[SeedRow] | None = None) -> Universe
def resolve_scenario(scenario: Scenario, universe: Universe) -> Scenario
    # 모든 종목 참조(코드·@별칭·$역할)를 코드로 바꾼 사본. roles의 값도 코드가 된다. 못 풀면 ScenarioError
```

trader의 유니버스는 `storage/seeds/universe_seed.json`의 후보를 브로커 종목 기준 정보로 걸러 만든다(아키텍처 11.2절). 그러므로 **시뮬레이터의 종목 집합은 같은 시드 파일의 코드에서 만든다**(가격·거래대금은 가짜다).

`load_seed_rows`: `importlib.resources.files("kiwoom_agent.storage") / "seeds" / "universe_seed.json"`(형식은 `storage.md` 4.5절: `candidates` 배열의 객체마다 `symbol`)을 읽는다. 형식 변화에 견디도록 JSON을 재귀로 훑어 `symbol` 키의 값이 `^[0-9A-Z]{6}$`인 객체를 한 행으로 삼는다(`name`, `market`, `instrument_class` 키가 있고 열거형 값이면 함께. 지금의 시드에는 없다). 처음 나온 순서를 지키고 중복은 버린다. 행이 0개면 `ScenarioError`(21절 A-03).

`build_universe` 순서:

1. 원천: `scenario.universe_symbols`가 있으면 그것, 없으면 `seed_rows`(인자) 또는 `load_seed_rows()`. 앞에서 `config.universe_max`개.
2. 분류: 시드 행의 `instrument_class`가 있으면 그것, 없으면 `config.regime_proxies`에 든 코드는 `ETF`, 나머지는 `STOCK`(시드의 다른 ETF 코드는 시뮬레이터 세계에서 주식이 된다. 가격·이름이 전부 가짜라 상관없다). 목록에 없는 국면 대용 종목은 `ETF`로 덧붙인다.
3. 시뮬 전용 종목 2개를 덧붙인다(trader의 시드에 없는 종목이 필요한 시험용): `9X0010`(`STOCK`, `KOSDAQ`), `9X0020`(`ETF`, `KOSPI`). 시드와 겹치면 생략.
4. 별칭: 코드가 `0`으로 끝나는 주식은 순서대로 `@S01`, `@S02`, …(클라이언트는 끝자리가 0이 아닌 주식 코드를 우선주로 표시하므로 이야기 종목이 될 수 없다. `broker.md` 6.3절), 그 밖의 주식은 `@R01`, …, ETF·ETN은 `@E01`, …, 국면 대용은 추가로 `@P1`, `@P2`(설정 순서), 시뮬 전용은 `@X01`, `@X02`.
5. 속성: 주식 i번째(0부터)는 `STOCK_PROFILES[i % 8]`, ETF j번째는 `ETF_PROFILES[j % 4]`. 가격은 `round_tick(가격 × (100 + 7 × (순번 // 표 길이)) // 100)`. 시드에 `market`이 있으면 그것이 이긴다. 이름은 시드 이름이 있으면 `"모의 " + 이름`, 없으면 `"모의종목 " + 별칭[1:]`(화면이 실제 시세로 오인되지 않게).
6. `scenario.instruments`의 덮어쓰기를 적용한다(참조를 먼저 푼다: `$역할` → `scenario.roles`의 값 → `@별칭` → 코드). `prev_close`는 호가 단위에 맞아야 하고 100원 이상이어야 한다. `flags`에 `preferred`·`other`는 쓸 수 없다(클라이언트가 코드 끝자리와 모르는 표기에서 만드는 값이라 시뮬레이터가 보낼 표기가 없다). 아니면 `ScenarioError`.
7. `lower_limit, upper_limit = price_limits(prev_close, instrument_class)`. 기본 `flags = frozenset()`, `tradable = True`, `history = "random"`, `noise_pct = 100`, `spread_ticks = 1`.

| `STOCK_PROFILES` | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| `prev_close` | 152,000 | 71,500 | 38,050 | 12,480 | 254,500 | 8,930 | 498,000 | 24,300 |
| `adv_krw`(억) | 600 | 3,000 | 250 | 120 | 800 | 90 | 400 | 180 |
| `sigma_daily_bps` | 150 | 130 | 190 | 210 | 140 | 230 | 160 | 200 |
| `beta_pct` | 110 | 100 | 120 | 130 | 90 | 140 | 100 | 120 |
| `market` | KOSPI | KOSPI | KOSDAQ | KOSDAQ | KOSPI | KOSDAQ | KOSPI | KOSDAQ |

| `ETF_PROFILES` | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| `prev_close` / `adv_krw`(억) / `sigma_daily_bps` / `beta_pct` | 36,450 / 2,000 / 90 / 100 | 14,265 / 500 / 110 / 110 | 9,870 / 200 / 100 / 90 | 51,230 / 300 / 80 / 100 |

(ETF의 `market`은 전부 `KOSPI`. 모든 기본 종목은 trader의 기본 필터 — 가격 1,000원 이상, 20일 평균 거래대금 50억 이상 — 를 통과한다.)

### 5.2 호가 단위와 가격 제한폭 (시뮬레이터 자체 표)

```python
def tick_size(price: int, instrument_class: InstrumentClass) -> int
def is_on_tick(price: int, instrument_class: InstrumentClass) -> bool
def floor_tick(price: int, cls: InstrumentClass) -> int;  def ceil_tick(price: int, cls: InstrumentClass) -> int
def round_tick(price: int, cls: InstrumentClass) -> int   # 가까운 쪽, 동률은 아래
def next_up(price: int, cls: InstrumentClass) -> int;     def next_down(price: int, cls: InstrumentClass) -> int
def price_limits(prev_close: int, cls: InstrumentClass) -> tuple[int, int]   # (lower, upper)
```

- 주식: 가격 `< 2,000` → 1원, `< 5,000` → 5, `< 20,000` → 10, `< 50,000` → 50, `< 200,000` → 100, `< 500,000` → 500, 그 이상 1,000. ETF·ETN: `< 2,000` → 1, 그 이상 5. 단위는 **그 가격 자체**로 정한다. `next_down`은 경계에서 아래 구간의 단위를 쓴다.
- 제한폭: `upper = floor_tick(prev_close × 13 // 10)`, `lower = ceil_tick(−(−prev_close × 7 // 10))`.

### 5.3 별칭과 역할

시나리오와 테스트는 종목을 코드가 아니라 별칭·역할로 가리킨다(시드 파일의 실제 코드와 무관해진다). 풀이 순서는 `$역할` → `[roles]`의 값 → `@별칭` → 코드다. 테스트는 `SimKiwoom.role("target")`(13.1절)이나 `SimKiwoom.universe.resolve("@S01")`로 코드를 얻는다. 모든 번들 시나리오에서 `target`(= `@S01`)이 이야기 종목이다(16절).

## 6. `sim/market.py` (W2-05)

`float`는 이 파일 안에서만 쓴다. 종목별 테이프는 **처음 필요할 때** 만들고(순수 함수: `(seed, 종목, 시나리오)` → 테이프) 보관한다. 종목마다 자기 난수 흐름을 쓰므로 만드는 순서는 결과에 영향이 없다.

### 6.1 세션과 격자

```python
@dataclass(frozen=True, slots=True)
class SimSession:
    trade_date: date; closed: bool
    pre_open_at: datetime; open_at: datetime; cont_end_at: datetime; close_at: datetime
    def phase(self, at: datetime) -> SessionPhase: ...
```

| 조건 | `SessionPhase` | 주문 접수(7.3절) |
|---|---|---|
| `closed` | `CLOSED_DAY` | 거부 |
| `at < pre_open_at` | `PRE_OPEN` | 거부 |
| `pre_open_at ≤ at < open_at` | `OPENING_AUCTION` | 접수(시가 단일가에서 체결) — 예절 감사 E5는 위반으로 센다 |
| `open_at ≤ at < cont_end_at` | `CONTINUOUS` | 접수 |
| `cont_end_at ≤ at < close_at` | `CLOSING_AUCTION` | 접수(종가 단일가에서 체결) — E5 위반 |
| `at ≥ close_at` | `POST_CLOSE` | 거부 |

`SimSession`은 `Market`이 만든다: `closed` = `[session].closed`(없으면 `trade_date`가 주말이거나 `SIM_CLOSED_DAYS`에 있다), `open_at` = `[session].open`(없으면 `SIM_LATE_OPEN_DAYS.get(trade_date, 09:00)`), `close_at` = `[session].close`(없으면 15:30), `cont_end_at = close_at − closing_auction_min`, `pre_open_at = open_at − pre_open_min`. 시뮬레이터는 trader의 캘린더를 읽지 않는다 — 두 쪽이 어긋나는 날(캘린더에 없는 해의 평일 등)은 그 자체가 시험 대상이다.

격자: `dt = tick_interval_s`, `N = (cont_end_at − open_at) // dt`. `k = 0`은 시가 단일가 체결(`open_at`), `k = 1..N`은 연속 매매 체결(`open_at + k·dt`), `k = N + 1`은 종가 단일가 체결(`close_at`). 그 사이(종가 단일가 접수 시간)에는 체결도 호가도 없다.

### 6.2 가격 과정 (테이프 생성)

모듈 상수: `GAP_VAR_SHARE = 0.15`, `FACTOR_SIGMA_DAILY = 0.008`, `JUMP_PER_DAY = 0.5`, `JUMP_SIGMA = 0.008`, `KAPPA = 0.02`, `VOLUME_LOG_SIGMA = 0.6`, `DEPTH_FRAC = 0.0008`.

일중 거래량(U자)은 누적 비율 곡선으로 정한다. `VOLUME_CURVE`(분, 그 시각까지의 하루 거래량 비율), 점 사이는 선형 보간: `(0, 0.02) (5, 0.06) (15, 0.12) (30, 0.19) (60, 0.29) (120, 0.43) (180, 0.54) (240, 0.64) (300, 0.74) (360, 0.86) (380, 0.92)`. 분 축은 연속 매매 380분 기준이고 그날의 연속 매매가 더 짧으면(10시 개장) `τ = 경과 분 × 380 / 연속 매매 분`으로 늘려 읽는다. 시가 단일가가 0.02, 종가 단일가가 나머지 0.08을 갖는다. 틱 `k`의 몫은 `u_k = C(τ_k) − C(τ_{k−1})`.

일중 변동성 배수 `m`. `mo` = 개장 뒤 분, `mc` = 연속 매매 종료까지 분. 위에서부터 처음 맞는 행: `mo < 10` → 1.8, `mo < 30` → 1.4, `mo < 90` → 1.1, `mc ≤ 30` → 1.3, `mc ≤ 110` → 1.0, 그 밖 → 0.8.

기호: `P` = `prev_close`, `σ = sigma_daily_bps / 10⁴ × noise_pct / 100 × noise_scale_pct / 100`, `β = beta_pct / 100`, `M = Σ_{k=1..N} m_k²`.

1. 시장 요인(종목 공통, `Market` 생성 때 한 번): 흐름 `factor`에서 `k = 1..N` 순서로 `f_k = gauss(0, 1) × FACTOR_SIGMA_DAILY × noise_scale_pct / 100 × m_k / √M`.
2. 종목 흐름 `tape:<symbol>`에서 먼저 `g0 = gauss(0, 1)`. 갭: `[[path]] gap`이 있으면 `g = ln(1 + pct / 100)`, 없으면 `g = g0 × σ × √GAP_VAR_SHARE`.
3. 대본 표류 `d_k`: `[[path]]`의 시각은 먼저 `open_at − (그날 09:00 KST)`만큼 민다(정규 개장일은 0). `ramp` 하나는 `at < t_k ≤ at + over_s`인 틱 `n`개(`n ≥ 1`. 창 안에 틱이 없으면 창 뒤 첫 틱 하나)에 `ln(1 + pct / 100) / n`씩 준다. `jump`는 `t_k ≥ at`인 첫 틱 하나에 `ln(1 + pct / 100)`을 준다. 거래량 배수 `vm_k`는 그 틱에 걸친 `ramp`·`jump`·`volume`의 `volume_mult`의 곱.
4. `a_0 = x_0 = ln(P) + g`. 시가 `p_0 = clamp(round_tick(exp(x_0)))`, 시가 거래량 `v_0 = round(adv_shares × C(0) × vm_0)`(최소 1).
5. `k = 1..N`에 대해 흐름에서 **항상 넷을 이 순서로** 뽑는다: `e = gauss(0,1)`, `uj = random()`, `ej = gauss(0,1)`, `z = gauss(0,1)`. 그리고
   - `s_k = σ × √(1 − GAP_VAR_SHARE) × m_k / √M`
   - `j_k = ej × JUMP_SIGMA × noise_pct / 100 × noise_scale_pct / 100` (단 `uj < JUMP_PER_DAY / N`일 때만, 아니면 0)
   - `a_k = a_{k−1} + β·f_k + d_k` (기준선: 요인과 대본만 따른다)
   - `x_k = x_{k−1} + β·f_k + d_k + s_k·e + j_k − KAPPA × (x_{k−1} − a_{k−1})` (잡음은 기준선으로 되돌아온다)
   - `p_k = clamp(round_tick(exp(x_k)), lower_limit, upper_limit)`. 잘렸으면 `x_k = ln(p_k)`.
   - `v_k = round(adv_shares × u_k × vm_k × exp(VOLUME_LOG_SIGMA × z' − VOLUME_LOG_SIGMA² / 2))`, `z' = z × noise_scale_pct / 100`. `v_k = 0`이면 그 틱에는 체결이 없다.
6. 종가 단일가(`k = N + 1`): 가격 `p_N`(마지막 잠재 가격), 거래량 `round(adv_shares × (1 − C(380)))`.
7. 5번을 돌면서 6.3절의 VI·정지 규칙으로 체결을 보류·합산한다.
8. 누적 거래량·누적 거래대금(`Σ p·v`)·고가·저가의 앞에서부터의 배열을 함께 만든다(조회가 O(1)이 되게).

`noise_scale_pct = 0`이면 가격은 기준선(갭 + 대본)만 따르고 거래량은 결정적이다 — 정확한 시각을 단언하는 테스트용. 종목의 `noise_pct = 0`이면 그 종목의 **가격만** 기준선을 그대로 따른다(거래량 잡음은 남는다. 번들 시나리오의 역할 종목이 이렇게 쓴다. 16.2절). 되돌림(`KAPPA`) 때문에 잡음은 기준선 둘레 약 `5 × s_k`(기본값에서 0.1%)에 머문다. 하루의 실현 변동은 갭·시장 요인·점프·대본이 정하고, `sigma_daily_bps`는 갭과 잡음의 크기를 정하는 척도다.

### 6.3 VI와 거래정지

테이프를 만들면서 순서대로 판정한다. `ref_dyn` = 직전 체결가, `ref_static` = 시가 단일가(VI 단일가 때마다 갱신).

1. 틱 `k`의 후보가 `p_k`(`v_k > 0`)이고 그 종목이 VI·정지 중이 아닐 때, 다음 가운데 하나면 VI: (동적) `|p_k − ref_dyn| × 10⁴ ≥ thr × ref_dyn`, `thr`는 KOSPI 주식 `vi_dynamic_bps_kospi`, 그 밖(KOSDAQ 주식, ETF·ETN) `vi_dynamic_bps_other`; (정적) `|p_k − ref_static| × 10⁴ ≥ vi_static_bps × ref_static`; (대본) `[[path]] vi`의 `at`이 `(t_{k−1}, t_k]`에 있다. `jump`가 걸린 틱은 (동적)·(정적) 판정을 하지 않고 그대로 체결되며 `ref_dyn = ref_static = p_k`로 둔다(대본의 한 틱 갭이 VI에 가려지지 않게 하는 단순화).
2. VI 창: 시작 `t_k`, 길이 `duration_s + r`(`r` = 흐름 `vi:<symbol>`의 `randint(0, vi_random_end_max_s)`, 창마다 한 번. **대본 VI는 `r = 0`**). 끝을 격자에 올림해 `k_end`. 대본 VI의 `pct`는 시작 시점에 기준선과 잠재 가격에 `ln(1 + pct / 100)`을 더한다.
3. 창 안의 틱 `k..k_end − 1`은 체결이 없다(거래량은 합산). `k_end`에서 가격 `p_{k_end}`, 거래량 = 합산분 + `v_{k_end}`인 **단일가 체결** 하나를 찍고 `ref_dyn = ref_static =` 그 가격. 같은 틱에서 다시 발동하지 않는다.
4. `halt` 창 안의 틱은 체결이 없고 거래량은 버린다. 창이 끝나면 다음 틱부터 평소대로(단일가 없음). `flags`에 `trading_halt`가 있거나 `tradable = False`인 종목은 하루 종일 정지다. 정지를 알리는 실시간 프레임은 없다 — 클라이언트가 볼 수 있는 것은 체결·호가 프레임의 끊김, 종목 기준 정보 TR의 정지 표기(14.3절), 주문의 `HALTED` 거부 셋이다(21절 A-08).
5. 창 목록은 `ViWindow(symbol, start_at, end_at, kind, release_frame, ref_price)`(`kind` ∈ `dynamic`, `static`, `scripted`)로 보관한다.

모형의 단순화: KOSPI 주식 전체를 동적 VI 3% 대상(KOSPI200 구성 종목처럼)으로 본다. VI 중 예상 체결가는 내보내지 않는다.

### 6.4 호가 (상태 없는 함수)

`book(symbol, at)`는 연속 매매 중이고 VI·정지가 아닐 때만 값을 준다. `k = grid_index(at)`, `p = last_price(symbol, at)`, `s = spread_ticks`.

1. 체결이 난 쪽 `b`(틱 테스트): 그 틱까지 **마지막으로 가격이 바뀐** 체결이 오름이었거나 아직 바뀐 적이 없으면 `b = 1`(매도 호가에서 체결: `ask1 = p`, `bid1`은 `p`에서 `next_down`을 `s`번), 내림이었으면 `b = 0`(매수 호가에서 체결: `bid1 = p`, `ask1`은 `p`에서 `next_up`을 `s`번). `bid1 < lower_limit`이면 `b = 0`으로, `ask1 > upper_limit`이면 `b = 1`로 다시 계산한다. 틱별 `b`는 테이프를 만들 때 함께 적어 둔다. 결과: 가격이 그대로이거나 오르는 동안 매수 호가(`p − s`틱)에 건 대기 주문은 체결되지 않는다(대기 주문을 쓰는 시나리오가 결정적이 된다).
2. 2~`book_levels`단계는 `next_up`·`next_down`으로 한 칸씩. 제한폭을 넘는 단계는 없다(단계 수가 줄어든다).
3. 잔량: `minute = k × dt // 60`, `w = stable_u64(seed, "depth", symbol, minute, side, i) / 2⁶⁴`, `qty_i = max(1, round(adv_shares × DEPTH_FRAC × (0.6 + 0.2·i) × (0.5 + w)))`. 잔량은 분 단위로만 바뀐다. 값이 그대로여도 호가 **프레임은 틱마다 나간다**(15.4절) — 클라이언트의 신선도 판정은 값의 변화가 아니라 받은 시각을 본다.
4. 비용: `Market`은 종목마다 마지막에 계산한 단계들을 `(p, b, minute)`와 함께 하나만 들고 있다가, 셋이 같으면 `at`만 바꿔 돌려준다. 해시와 호가 단위 계산은 가격이나 분이 바뀔 때만 든다.

`display_book(symbol, at)`는 같은 계산을 **언제나** 한다(개장 전이면 `p = prev_close`, `k = −1`; VI·정지·종가 단일가·장 종료 뒤에는 마지막 가격). REST 호가 TR 전용이다 — 클라이언트의 REST 호가 파서는 네 값이 비면 계약 오류로 보기 때문에(`broker.md` 6.3절) 조회에는 항상 값을 준다. 매칭과 WS 호가 프레임은 `book()`만 쓴다.

### 6.5 봉과 일봉 이력

- 분봉: `minute_bars(symbol, at)`는 `at` 이하의 체결을 KST 분(`start_at ≤ t < start_at + 60초`)으로 묶는다. 체결이 없는 분은 없다. 시가 단일가는 개장 분에, 종가 단일가는 종료 분에 들어간다. **당일 봉만** 준다(전일 분봉 없음. 가정 A-07).
- 일봉 이력(`history_days`개, 흐름 `hist:<symbol>`): 날짜는 `trade_date` 전날부터 거꾸로 평일이면서 `SIM_CLOSED_DAYS`에 없는 날. 로그 종가를 **뒤에서부터** 고정한다: `L_n = ln(P)`, `L_i = L_{i+1} − (μ + σ_h·e_i)`, `c_i = round_tick(exp(L_i))`, `c_n = P`. 시가 `o_i = round_tick(c_{i−1} × exp(0.3·σ_h·e'))`, 고가 `ceil_tick(max(o, c) × (1 + 0.5·σ_h·|e''|))`, 저가 `floor_tick(min(o, c) × (1 − 0.5·σ_h·|e'''|))`, 거래량 `round(adv_shares × exp(0.35·z − 0.06))`, 거래대금 `거래량 × (o + h + l + c) // 4`. 하루에 다섯 개(`e, e', e'', e''', z`)를 이 순서로 뽑는다. 전일 종가 ±30% 밖은 자른다.

| `history` | `μ`(일) | `σ_h` | 쓰임 |
|---|---|---|---|
| `random` | 흐름 `profile`의 첫 값으로 {−0.05%, 0, +0.05%, +0.10%} 중 하나(종목별) | `σ_d` = `sigma_daily_bps / 10⁴` | 기본 |
| `flat` | 0 | `0.5·σ_d` | 조용한 종목 |
| `uptrend` / `downtrend` | +0.20% / −0.20% | `0.6·σ_d` | 국면 대용 ETF, 추세 종목 |
| `breakout_base` | 아래 | 아래 | 이야기 종목(규칙 모델의 20일 돌파 조건) |
| `pullback_base` | 아래 | 아래 | 조용한 역할 종목(후보 자격의 `pull` 조건만 충족) |

`breakout_base`(잡음 없이 결정적, 난수를 뽑지 않는다): 마지막 20일의 종가는 `c_j = round_tick(P × (0.986 + 0.008 × (j % 2)))`(`j` = 20일 창 안 순번 0..19), 마지막 날만 `c = P`. 그 앞의 날들은 로그 종가가 `0.75·P`에서 `0.975·P`까지 직선으로 오른다. 전 구간에서 시가 = 전일 종가, 고가 `ceil_tick(max(o, c) × 1.005)`(마지막 날만 `ceil_tick(P × 1.004)`), 저가 `floor_tick(min(o, c) × 0.995)`, 거래량은 `round(adv_shares × 0.9)`로 일정. 검산(`P = 152,000`): 20일 고가 152,700(= 마지막 날 고가), 일봉 Wilder RSI(14) 60.8, ATR(14) 1.76%, 20일 평균 0.990·P > 60일 평균 0.948·P.

`pullback_base`(결정적): 마지막 40일의 종가는 `c_j = round_tick(P × (1.008 − 0.008 × (j % 2)))`(`j` = 0..39. 마지막 날은 `P`). 그 앞의 날들은 로그 종가가 `0.80·P`에서 `1.00·P`까지 직선으로 오른다. 시가·고가·저가·거래량은 `breakout_base`와 같은 규칙이고(마지막 날 고가의 예외는 없다), 끝에서 8번째 날의 고가만 `ceil_tick(P × 1.03)`이다(20일 고가를 위로 밀어 둔다). 검산(`P = 152,000`, 마지막 80개 봉): RSI(14) 49.1, ATR(14) 1.89%, 20일 평균 1.004·P > 60일 평균 0.994·P, 20일 고가 156,600.

- 당일 일봉: 첫 체결 뒤부터 `daily_bars`의 마지막 행으로 진행 중인 봉이 붙는다.

### 6.6 공개 API

```python
class PrintKind(StrEnum): CONT = "cont"; OPEN_AUCTION = "open_auction"; VI_AUCTION = "vi_auction"; CLOSE_AUCTION = "close_auction"
@dataclass(frozen=True, slots=True)
class Print:  k: int; at: datetime; price: int; volume: int; cum_volume: int; cum_turnover_krw: int; kind: PrintKind
@dataclass(frozen=True, slots=True)
class BookSnap:  at: datetime; bids: tuple[tuple[int, int], ...]; asks: tuple[tuple[int, int], ...]   # (가격, 잔량), 최우선부터
@dataclass(frozen=True, slots=True)
class DayStat:  prev_close: int; open: int | None; high: int | None; low: int | None; last: int; volume: int; turnover_krw: int; last_at: datetime | None
@dataclass(frozen=True, slots=True)
class SimBar:  start_at: datetime; open: int; high: int; low: int; close: int; volume: int; turnover_krw: int
class MarketEventKind(StrEnum): PHASE = "phase"; VI_START = "vi_start"; VI_END = "vi_end"; HALT_START = "halt_start"; HALT_END = "halt_end"
@dataclass(frozen=True, slots=True)
class MarketEvent:  at: datetime; kind: MarketEventKind; symbol: str | None; phase: SessionPhase | None; vi: ViWindow | None; price: int | None

class Market:
    def __init__(self, config: SimConfig, scenario: Scenario, universe: Universe) -> None: ...
    session: SimSession;  n_ticks: int
    def phase(self, at: datetime) -> SessionPhase: ...
    def grid_instant(self, k: int) -> datetime: ...
    def grid_index(self, at: datetime) -> int: ...                        # at 이하의 마지막 k, 개장 전이면 −1
    def instrument(self, symbol: str) -> SimInstrument | None: ...
    def on_tick(self, symbol: str, price: int) -> bool: ...
    def print_at(self, symbol: str, k: int) -> Print | None: ...
    def last_print(self, symbol: str, at: datetime) -> Print | None: ...
    def last_price(self, symbol: str, at: datetime) -> int: ...           # 체결 전이면 prev_close
    def day_stat(self, symbol: str, at: datetime) -> DayStat: ...
    def book(self, symbol: str, at: datetime) -> BookSnap | None: ...
    def display_book(self, symbol: str, at: datetime) -> BookSnap: ...
    def in_vi(self, symbol: str, at: datetime) -> bool: ...
    def is_halted(self, symbol: str, at: datetime) -> bool: ...
    def vi_windows(self, symbol: str | None = None) -> tuple[ViWindow, ...]: ...  # None: 테이프가 있는 전 종목, (start_at, symbol) 순
    def minute_bars(self, symbol: str, at: datetime) -> tuple[SimBar, ...]: ...   # 오래된 것부터
    def daily_bars(self, symbol: str, at: datetime) -> tuple[SimBar, ...]: ...    # 오래된 것부터
    def events_between(self, after: datetime, until: datetime, symbols: Iterable[str]) -> tuple[MarketEvent, ...]: ...
    def first_time(self, symbol: str, pred: Callable[[Print], bool], *, after: datetime | None = None) -> datetime | None: ...
```

- 모르는 종목은 `KeyError`(호출자가 먼저 `instrument()`로 확인한다). 모든 메서드는 동기이고 부작용이 없다(테이프와 마지막 호가 단계의 보관 제외).
- `events_between`은 `after < at ≤ until`의 사건을 `(at, 종류 순서, 종목 코드)` 순으로 준다. 단계 전환은 종목과 무관하게, VI·정지는 `symbols`에 든 종목만(테이프가 없으면 만든다).
- `first_time`은 테스트의 기대값 계산용(오라클)이다: 예 `first_time("@S01의 코드", lambda p: p.price <= stop)`.
- 비용: 종목 하나의 테이프는 틱 `N`개에 난수 4개씩. 기본값에서 4,560틱이고 감시 종목 40개면 한 번에 약 0.3초다(지연 생성이라 감시·조회된 종목만 든다).


## 7. `sim/exchange.py` (W2-06) — 매칭 엔진, 계좌, 수수료·세금

계좌는 하나다. 금액 계산은 전부 정수다. 모든 메서드는 동기이고, 시각은 인자(`at`)로 받는다.

### 7.1 의존(구조적 Protocol)과 매개변수

`exchange.py`가 선언한다. 멤버는 읽기 전용 `@property`로 적는다(frozen dataclass가 만족하도록).

```python
class InstrumentView(Protocol):   # symbol: str, instrument_class: InstrumentClass, prev_close: int,
                                  # upper_limit: int, lower_limit: int, tradable: bool
class BookView(Protocol):         # bids, asks: Sequence[tuple[int, int]]  (가격, 잔량), 최우선부터
class PrintView(Protocol):        # k: int, at: datetime, price: int, volume: int, kind: str
class MarketLike(Protocol):
    def instrument(self, symbol: str) -> InstrumentView | None: ...
    def phase(self, at: datetime) -> SessionPhase: ...
    def is_halted(self, symbol: str, at: datetime) -> bool: ...
    def in_vi(self, symbol: str, at: datetime) -> bool: ...
    def on_tick(self, symbol: str, price: int) -> bool: ...
    def book(self, symbol: str, at: datetime) -> BookView | None: ...
    def last_price(self, symbol: str, at: datetime) -> int: ...
class Timeline(Protocol):
    def now(self) -> datetime: ...
    def call_after(self, delay_ms: int, action: Callable[[], None], *, label: str) -> None: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class ExchangeParams:             # 기본값은 SimConfig의 같은 이름 필드와 같다. SimKiwoom이 SimConfig·시나리오에서 채운다
    fee_rate_ppm: int = 3500;  fee_round_unit_krw: int = 10
    tax_rate_stock_ppm: int = 2000;  tax_rate_etf_ppm: int = 0
    participation_cap_pct: int = 25;  at_price_share_pct: int = 50
    ack_push_delay_ms: int = 30;  fill_delay_ms: int = 50;  balance_push_delay_ms: int = 10;  cancel_apply_ms: int = 100
```

### 7.2 자료와 공개 API

```python
class RejectCode(StrEnum):        # 값은 같은 이름의 SimErr 값과 같다(18.4절이 일치를 확인)
    UNKNOWN_SYMBOL, MARKET_CLOSED, HALTED, UNSUPPORTED, BAD_QTY, OFF_TICK, OUT_OF_BAND, NO_CASH, NO_QTY,
    CANCEL_NOT_FOUND, CANCEL_NOTHING_LEFT
@dataclass(frozen=True, slots=True)
class Rejected:  code: RejectCode; detail: str
class SimOrderState(StrEnum):  OPEN = "open"; FILLED = "filled"; CANCELED = "canceled"; EXPIRED = "expired"

@dataclass(slots=True)
class SimOrder:
    order_no: str; symbol: str; side: Side; order_type: OrderType
    qty: int; limit_price: int                      # 시장가는 0
    accepted_at: datetime; state: SimOrderState
    filled_qty: int = 0; canceled_qty: int = 0; filled_amount_krw: int = 0; fee_krw: int = 0; tax_krw: int = 0
    orig_order_no: str | None = None; is_cancel: bool = False; external: bool = False
    last_fill_at: datetime | None = None
    @property
    def remaining_qty(self) -> int: ...             # qty − filled_qty − canceled_qty
    @property
    def shown_qty(self) -> int: ...                 # qty − canceled_qty. 부분 취소 뒤 밖으로 보이는 주문 수량
                                                    # (클라이언트는 "주문 수량 − 미체결"을 누적 체결로 읽는다)

@dataclass(frozen=True, slots=True)
class SimFill:  exec_no: str; order_no: str; symbol: str; side: Side; qty: int; price: int
                amount_krw: int; fee_krw: int; tax_krw: int; at: datetime
@dataclass(frozen=True, slots=True)
class CashView:  deposit_krw: int; reserved_krw: int; orderable_krw: int
@dataclass(frozen=True, slots=True)
class HoldingView:  symbol: str; qty: int; sellable_qty: int; purchase_amount_krw: int

# 사건(구독자에게 넘기는 값은 그 시점의 사본이다)
@dataclass(frozen=True, slots=True)
class OrderAccepted:  order: SimOrder; at: datetime
@dataclass(frozen=True, slots=True)
class OrderFilled:    order: SimOrder; fill: SimFill; at: datetime
@dataclass(frozen=True, slots=True)
class OrderCanceled:  cancel: SimOrder; orig: SimOrder; canceled_qty: int; at: datetime
@dataclass(frozen=True, slots=True)
class BalanceChanged: symbol: str; qty: int; sellable_qty: int; purchase_amount_krw: int; at: datetime
ExchangeEvent = OrderAccepted | OrderFilled | OrderCanceled | BalanceChanged

class SimInvariantError(ContractError): ...

class Exchange:
    def __init__(self, market: MarketLike, timeline: Timeline, params: ExchangeParams, *, cash_krw: int,
                 holdings: Iterable[tuple[str, int, int]],            # (종목, 수량, 평균 단가)
                 sink: Callable[[ExchangeEvent], None]) -> None: ...
    def place(self, *, symbol: str, side: Side, order_type: OrderType, qty: int, limit_price: int | None,
              at: datetime, external: bool = False) -> SimOrder | Rejected: ...
    def cancel(self, *, orig_order_no: str, symbol: str, qty: int | None, at: datetime) -> SimOrder | Rejected: ...
    def on_print(self, symbol: str, pr: PrintView) -> None: ...         # 연속 매매 체결 하나에 대한 매칭
    def on_auction(self, symbol: str, price: int, at: datetime) -> None: ...
    def expire_all(self, at: datetime) -> None: ...
    def add_fill_script(self, *, symbol: str, side: Side, nth: int,
                        steps: Sequence[tuple[int, int | None, int | None]],   # (after_s, qty, pct) — qty·pct 중 하나
                        then: Literal["stall", "model"]) -> None: ...
    def external_holding(self, *, symbol: str, delta_qty: int, price: int | None, at: datetime, push: bool) -> None: ...
    def external_cash(self, *, delta_krw: int, at: datetime) -> None: ...
    def cash(self) -> CashView: ...
    def holdings(self) -> tuple[HoldingView, ...]: ...                  # 수량 > 0, 종목 코드순
    def order(self, order_no: str) -> SimOrder | None: ...
    def orders(self) -> tuple[SimOrder, ...]: ...                       # 전부, 주문번호순(취소 기록 포함)
    def open_orders(self) -> tuple[SimOrder, ...]: ...                  # OPEN이고 취소 기록이 아닌 것
    def fills(self) -> tuple[SimFill, ...]: ...
    def symbols_with_open_orders(self) -> frozenset[str]: ...
    def check_invariants(self) -> None: ...                             # SimInvariantError
```

- 주문번호: 거래일 안에서 1부터 오르는 계수기, `f"{n:07d}"`. 주문·취소 기록·외부 주문이 같은 계수기를 쓴다. 체결번호는 별도 계수기(같은 형식).
- `sink`는 사건이 **프레임으로 나가야 하는 시각에** 호출된다(지연은 `Timeline`으로 건다). 구독자는 받은 즉시 내보내면 된다.

### 7.3 접수 거부 행렬 (`place`, 위에서부터 처음 걸리는 것)

| # | 조건 | `RejectCode` |
|---|---|---|
| 1 | `market.instrument(symbol)`이 없다 | `UNKNOWN_SYMBOL` |
| 2 | 단계가 `CLOSED_DAY`·`PRE_OPEN`·`POST_CLOSE` | `MARKET_CLOSED` |
| 3 | `tradable`이 거짓이거나 `is_halted(symbol, at)` | `HALTED` |
| 4 | `qty ≤ 0` | `BAD_QTY` |
| 5 | `LIMIT`인데 `limit_price`가 없거나 0 이하, `MARKET`인데 `limit_price`가 있다 | `UNSUPPORTED` |
| 6 | `LIMIT`이고 `on_tick(symbol, limit_price)`가 거짓 | `OFF_TICK` |
| 7 | `LIMIT`이고 가격이 `[lower_limit, upper_limit]` 밖 | `OUT_OF_BAND` |
| 8 | 매수이고 `need > orderable_krw`. `need = amt + fee(amt)`, `amt = qty × limit_price`(시장가는 `qty × upper_limit`) | `NO_CASH` |
| 9 | 매도이고 `qty > sellable_qty` | `NO_QTY` |

`external=True`는 같은 검사를 받는다. 와이어 수준의 검사(허용되지 않은 주문 유형·거래소 코드 → `UNSUPPORTED`, 숫자 형식 오류 → `BAD_REQUEST`)는 `place` 전에 처리기가 한다(14.3절).

예약: `reserved_krw = Σ(살아 있는 매수 주문의 need(잔량))`, `orderable_krw = deposit_krw − reserved_krw`, `sellable_qty = qty − Σ(살아 있는 매도 주문의 잔량)`. 저장하지 않고 매번 계산한다(어긋날 수 없다). 매도 대금은 체결 즉시 예수금이 된다(T+2 없음).

### 7.4 매칭 규칙

체결 "조각"(가격, 수량)은 매칭 시각 + `fill_delay_ms`에 7.6절 절차로 반영된다.

(a) 접수 시(연속 매매 중이고 VI가 아닐 때). `book = market.book(symbol, at)`.

1. 시장가 매도: 매수 호가를 1단계부터 내려가며 `min(잔량, 단계 잔량 − 이번 틱에 이미 쓴 양)`씩 조각을 만든다. 5단계를 다 쓰고도 남으면 나머지는 마지막 단계 가격의 조각 하나.
2. 시장가 매수: 매도 호가에 대해 같다.
3. 지정가 매수이고 `limit_price ≥ ask1`: 가격이 `limit_price` 이하인 매도 단계만 같은 방식으로. 남은 수량은 `limit_price`에 대기(`queue_ahead = 0`).
4. 지정가 매도이고 `limit_price ≤ bid1`: 대칭.
5. 그 밖의 지정가: 대기. `queue_ahead` = 같은 쪽 호가에 그 가격의 단계가 있으면 그 잔량, 없으면 0.
6. "이번 틱에 이미 쓴 양"은 `(종목, k, 쪽, 가격)`별 계수기이고 격자 틱이 바뀌면 지운다.

(b) 연속 매매 체결마다(`on_print`, `kind == "cont"`). 그 종목의 살아 있는 지정가 주문을 주문번호순으로 본다. `v = pr.volume`, `left = max(1, v × participation_cap_pct // 100)`(주문들이 나눠 쓰는 예산).

1. 매수 `L`: `pr.price < L`(뚫고 내려감) → 조각 `(L, min(잔량, left))`. `pr.price == L`(같은 가격) → `avail = v × at_price_share_pct // 100`, `q = min(queue_ahead, avail)`, `queue_ahead −= q`, 조각 수량 `min(잔량, (avail − q) × participation_cap_pct // 100, left)`(0이면 조각 없음).
2. 매도 `L`: `pr.price > L`가 "뚫음", 나머지는 대칭.
3. 체결가는 항상 주문 자신의 가격 `L`이다(가격 개선 없음). 뚫린 주문은 거래량이 1주라도 있으면 최소 1주가 체결된다(1주짜리 카나리 주문이 멈추지 않게).
4. `left`에서 조각 수량을 뺀다. 체결 대본이 붙은 주문(7.5절)은 건너뛴다. 취소 접수된 주문도 적용 전까지는 매칭된다.

(c) 단일가(`on_auction`: 시가, 종가, VI 해제). 그 종목의 살아 있는 주문 가운데 시장가 전부, 매수 지정가 `≥ price`, 매도 지정가 `≤ price`는 **잔량 전부**가 `price`에 조각 하나로 체결된다.

(d) 유동성 부족(S05)은 (b)에서 자연히 나온다(`adv_krw`가 작거나 `participation_cap_pct`가 작으면). 정확한 수량이 필요하면 체결 대본을 쓴다.

### 7.5 체결 대본 (`[[fill_script]]`)

`add_fill_script`로 등록한 뒤 `(symbol, side)`가 맞는 `nth`번째 접수 주문(외부 주문 제외)에 붙는다. 붙은 주문은 접수 시 매칭 (a)를 건너뛰고, 각 단계가 접수 시각 + `after_s`초에 조각 `(가격, 수량)`을 만든다(수량은 `qty`, 또는 `pct`면 `max(1, 주문 수량 × pct // 100)`; 가격은 지정가, 시장가 주문이면 그때의 `last_price`; `fill_delay_ms`는 더하지 않는다). 마지막 단계 뒤: `then = "stall"`이면 더 체결되지 않고(취소·장 종료까지), `"model"`이면 (b)·(c)로 돌아간다.

### 7.6 체결 반영, 수수료, 세금

조각 `(price, piece)`를 주문 `o`에 반영:

1. `q = min(piece, o.remaining_qty)`. `o.state != OPEN`이거나 `q == 0`이면 끝(취소가 먼저 닿았다).
2. `amount = q × price`. `fee = amount × fee_rate_ppm // 1_000_000 // fee_round_unit_krw × fee_round_unit_krw`. `tax = amount × tax_ppm // 1_000_000`(매도만. `tax_ppm`은 `STOCK`이면 `tax_rate_stock_ppm`, `ETF`·`ETN`이면 `tax_rate_etf_ppm`). 체결 건별 절사다.
3. 매수: `deposit −= amount + fee`, 보유 `qty += q`, `purchase_amount_krw += amount`. 매도: `deposit += amount − fee − tax`, `purchase_amount_krw −= purchase_amount_krw × q // 보유 수량(반영 전)`, 보유 `qty −= q`.
4. `o.filled_qty += q`, `o.filled_amount_krw += amount`, `o.fee_krw += fee`, `o.tax_krw += tax`, `o.last_fill_at = at`. 잔량이 0이면 `FILLED`.
5. 체결번호를 매기고 `SimFill`을 기록한다. `sink(OrderFilled)`를 지금, `sink(BalanceChanged)`를 `balance_push_delay_ms` 뒤에.

검산(기본 율): 매수 100주 × 70,000원 → 수수료 24,500원. 매도 100주 × 71,000원 → 수수료 24,850원, 세금 14,200원. 접수 사건 `OrderAccepted`는 접수 시각 + `ack_push_delay_ms`에 나간다(기본값에서는 HTTP 응답(20 ms) → 접수 프레임(30 ms) → 체결 프레임(50 ms) 순서. `[sim]`으로 `http_latency_ms`를 키우면 프레임이 응답보다 먼저 닿는 경우를 만들 수 있다).

### 7.7 취소, 외부 변화, 장 종료

취소(`cancel`):

1. 원주문이 없거나, 취소 기록이거나, `symbol`이 다르면 `CANCEL_NOT_FOUND`. 원주문이 `OPEN`이 아니거나 잔량 0이면 `CANCEL_NOTHING_LEFT`.
2. 새 주문번호로 취소 기록(`is_cancel=True`, `orig_order_no`, `qty` = 요청 수량, 전부면 0)을 만들어 반환한다. 응답은 즉시 나간다.
3. `cancel_apply_ms` 뒤 적용: `c = min(요청 수량 또는 잔량 전부, 그 순간의 잔량)`. `orig.canceled_qty += c`, 잔량이 0이 되고 `c > 0`이면 `orig.state = CANCELED`. 취소 기록은 `canceled_qty = c`, `state = CANCELED`. `sink(OrderCanceled)`는 `c = 0`이어도 낸다(체결이 이겼다는 사실을 알린다).

외부 변화:

- `[[external]] kind="order"`: `place(…, external=True)`. 쉬는 지정가 주문으로 남는다(미체결 조회에 보인다).
- `kind="holding"`: `external_holding`. **보유 수량만** 바꾼다(대체 입·출고처럼: 주문·체결 기록이 없고 예수금도 그대로다 — 원장과 브로커의 보유가 어긋나는 F39를 다른 신호 없이 만든다). 줄일 때는 `purchase_amount_krw`를 비례로 줄이고, 늘릴 때는 `delta_qty × price`(기본은 그때의 `last_price`)를 더한다. 줄이는 양은 그 순간의 `sellable_qty`까지로 자른다(잘랐으면 호출자가 일지에 `NOTE`를 남긴다). `push`가 참이면 `BalanceChanged`를 내고, 거짓이면 아무 사건도 내지 않는다(다음 대사가 발견해야 한다). 외부 **매매**(F19)가 필요하면 `kind="order"`를 쓴다. 시나리오의 `delta_pct`는 `SimKiwoom`이 그 시각의 보유 수량 `q`로 바꿔 넘긴다: `delta_qty = sign(pct) × max(1, q × |pct| // 100)`(`q = 0`이면 아무것도 하지 않고 일지 `NOTE`).
- `kind="cash"`: `external_cash`. 예수금을 `delta_krw`만큼 바꾼다(사건 없음).

장 종료: 종가 단일가 반영 뒤 `expire_all` — 남은 `OPEN` 주문은 `EXPIRED`가 된다(사건 없음. 미체결 조회에서 사라진다).

### 7.8 내부 불변식 (`check_invariants`)

모든 주문에서 `0 ≤ filled_qty`, `0 ≤ canceled_qty`, `filled_qty + canceled_qty ≤ qty`, `Σ(그 주문의 SimFill.qty) = filled_qty`; 보유 수량·`sellable_qty`·`orderable_krw` ≥ 0; 주문번호·체결번호는 단조 증가; 현금 보존 `deposit = 시작 예수금 + Σ external_cash + Σ 매도(amount − fee − tax) − Σ 매수(amount + fee)`. 어긋나면 `SimInvariantError`(17절).

## 8. `sim/quota.py` (W2-06) — 유량 창과 토큰 수명

```python
@dataclass(frozen=True, slots=True)
class QuotaVerdict:  allowed: bool; limit: int; count: int

class QuotaBook:
    def __init__(self, *, window_ms: int, limits: Mapping[str, int], count_rejected: bool = True) -> None: ...
    def check(self, token_key: str, api: str, mono: float) -> QuotaVerdict: ...   # 판정하고 기록한다
    def set_limit(self, api: str, limit: int | None) -> None: ...                 # None이면 기본으로
    def limit_of(self, api: str) -> int | None: ...                               # None = 무제한
    @property
    def rejected(self) -> int: ...
```

`check` 알고리즘(키 = `(token_key, api)`, 시각은 `clock.monotonic()`):

1. 그 키의 시각 목록에서 `mono − window_ms / 1000` 이하를 버린다.
2. `limit = limit_of(api)`. `None`이면 허용(기록 없음).
3. 목록 길이 `≥ limit`이면 거부. `count_rejected`면 `mono`를 목록에 넣는다. `QuotaVerdict(False, limit, 길이)`.
4. 아니면 `mono`를 넣고 허용.

`limits`는 `SimKiwoom`이 만든다: `quota_profile = "lanes"`면 차선별 값(`QUOTE` 3, `ACCOUNT` 1, `ORDER` 5), `"strict"`면 전부 1. 토큰 TR은 표에 없다(무제한. 발급 간격은 감사 E4가 본다). 거부 응답에는 재시도 시각 힌트가 없다(헤더 없음). 결함 `quota_limit`은 `set_limit`으로 창 동안 한도를 바꾼다.

```python
class TokenState(StrEnum):  VALID = "valid"; EXPIRED = "expired"; REVOKED = "revoked"; UNKNOWN = "unknown"
@dataclass(slots=True)
class SimToken:  key: str; value: str; issued_at: datetime; expires_at: datetime; state: TokenState

class TokenBook:
    def __init__(self, *, ttl_s: int, rng: random.Random) -> None: ...
    def issue(self, at: datetime) -> SimToken: ...                 # key = "T1", "T2", …; value = "simtok-" + 40자리 hex
    def revoke(self, value: str, at: datetime) -> bool: ...
    def expire_all(self, at: datetime) -> int: ...                 # 결함 token_expire: 살아 있는 토큰을 전부 만료
    def lookup(self, value: str, at: datetime) -> tuple[TokenState, SimToken | None]: ...
    def issued(self) -> tuple[SimToken, ...]: ...
```

`lookup`: 모르는 값은 `UNKNOWN`, 폐기는 `REVOKED`, `at ≥ expires_at`이거나 강제 만료면 `EXPIRED`, 아니면 `VALID`. 발급은 이전 토큰을 무효로 만들지 않는다(여러 토큰이 동시에 유효할 수 있다). 자격 증명의 내용은 검사하지 않는다(모양만 14.3절에서). 토큰 값은 일지에 남기지 않는다(키만).

## 9. `sim/wirefmt.py` (W2-06) — 값 포맷터

클라이언트 코덱과 독립인 순수 함수 모음이다. **필드 이름과 코드 값을 모른다** — 이름은 호출자가 `spec.py`에서 가져와 인자로 넘긴다. 형식의 근거는 연구 노트의 예시(부호 있는 시세, 계좌 TR의 0 채움)다.

| 함수 | 결과 | 쓰임 |
|---|---|---|
| `plain(n: int) -> str` | `"123"`, 음수는 `"-123"` | 미체결·체결 TR, 수량 |
| `signed(n: int, direction: int) -> str` | `direction > 0`이면 `"+123"`, `< 0`이면 `"-123"`, 0이면 `"123"`(`n`은 절댓값) | 시세 가격(부호 = 전일 대비 방향) |
| `direction(price: int, prev_close: int) -> int` | −1, 0, +1 | 위의 인자 |
| `padded(n: int, width: int = 15) -> str` | 부호 선행 0 채움: 양수는 `width`자리, 음수는 `"-"` + `width − 1`자리 | 예수금·잔고 TR의 금액·수량 |
| `rate2(numer: int, denom: int, *, sign: bool = True) -> str` | 소수 2자리 백분율(`"+1.23"`, `"-0.24"`, `denom == 0`이면 `"0.00"`), `Decimal` 계산, 0 방향 절사 | 등락률, 수익률 |
| `hhmmss(at: datetime) -> str` / `hh_mm_ss(at) -> str` | KST `"HHMMSS"` / `"HH:MM:SS"` | 시각 필드(뒤의 것은 주문 내역 TR의 주문 시각에만 쓴다. 14.3절) |
| `yyyymmdd(day: date) -> str` | `"YYYYMMDD"` | 일자 |
| `stamp14(at: datetime, tz: Literal["KST", "UTC"] = "KST") -> str` | `"YYYYMMDDHHMMSS"` | 분봉 시각, 토큰 만료 시각(방언 `token_utc`) |
| `http_date(at: datetime) -> str` | RFC 9110 IMF-fixdate(GMT) | 모든 HTTP 응답의 `Date` 헤더 |
| `million_krw(amount_krw: int) -> str` | 백만 원 단위(내림) | 일봉 거래대금 |
| `blank() -> str` | `""` | "값 없음"(0과 다르다) |
| `envelope(fields: Mapping[str, object], *, code_key: str, msg_key: str, code: int, message: str, as_string: bool) -> dict[str, object]` | `fields` 뒤에 결과 코드·문구를 붙인 평평한 객체. `as_string`이면 코드를 문자열로 | REST 응답 본문 |
| `dumps(body: Mapping[str, object]) -> str` | `json.dumps(ensure_ascii=False, separators=(",", ":"))`, 키 순서 유지 | REST 본문, WS 프레임 |

```python
class Style(StrEnum):  PLAIN = "plain"; SIGNED = "signed"; PADDED = "padded"
ORDER_NO_WIDTH: Final = 7
def fmt_value(kind: str, value: object, style: Style = Style.PLAIN, *, direction: int = 0,
              tz: Literal["KST", "UTC"] = "KST") -> str
```

`fmt_value`는 `spec.Kind`의 **값 문자열**(`kind.value`)로 분기한다(이 파일은 `spec`을 import하지 않는다). `value`가 `None`이면 언제나 `blank()`.

| `kind` | `value` 타입 | `PLAIN` | `SIGNED` | `PADDED` |
|---|---|---|---|---|
| `price` | int | `plain` | `signed(n, direction)` | `padded` |
| `qty` | int | `plain` | `direction`이 0이 아니면 `signed`, 0이면 `plain` | `padded` |
| `amount` | int | `plain` | `signed(abs(n), n의 부호)` | `padded` |
| `rate` | `Decimal`(백분율) 또는 int | `f"{d:.2f}"` / `plain` | `f"{d:+.2f}"` / `plain` | `f"{d:.2f}"` / `padded` |
| `code`, `text`, `order_no` | str | 그대로 | 그대로 | 그대로 |
| `parent_no` | str \| None | 그대로, `None`이면 `"0" × ORDER_NO_WIDTH`(원주문 없음) | 같음 | 같음 |
| `date` / `time` / `datetime` | `date` / `datetime` / `datetime` | `yyyymmdd` / `hhmmss` / `stamp14(at, tz)` | 같음 | 같음 |

모르는 `kind`는 `ValueError`. 규칙: 업무 값은 전부 문자열이다. 가격의 부호는 방향이지 음수가 아니다. 가격·수량에 쉼표를 넣지 않는다. 0인 가격은 "값 없음"과 다르므로 없는 가격은 `None`으로 넘긴다.


## 10. `sim/faults.py` (W2-07) — 결함 주입

### 10.1 자료형과 API

```python
class FaultKind(StrEnum): ...            # 값 = 10.2절 표의 kind 29개(scenario.FAULT_KINDS와 같은 집합)

class FaultSpecLike(Protocol):           # scenario.FaultSpec이 만족한다. 전부 읽기 전용 @property
    id: str; kind: str; api: Sequence[str]; symbol: str | None; side: Side | None
    nth: int | None; at: time | None; until: time | None; times: int; probability_pct: int
    params: Mapping[str, str | int | bool]

@dataclass(frozen=True, slots=True)
class TransportFault:  kind: FaultKind; processed: bool; rule_id: str        # 전면이 전송 실패로 실현한다
@dataclass(frozen=True, slots=True)
class HttpFault:       rule_id: str; kind: FaultKind; params: Mapping[str, str | int | bool]
@dataclass(frozen=True, slots=True)
class PushFault:       rule_id: str; kind: FaultKind; delay_ms: int = 0
@dataclass(frozen=True, slots=True)
class TimedFault:      rule_id: str; kind: FaultKind; at: datetime; until: datetime | None
                       api: tuple[str, ...]; params: Mapping[str, str | int | bool]

class FaultPlan:
    def __init__(self, specs: Iterable[FaultSpecLike], *, day: date,
                 rng_for: Callable[[str], random.Random]) -> None: ...     # 모르는 kind·매개변수는 ValueError
    def add(self, spec: FaultSpecLike) -> None: ...                         # 실행 중 추가(테스트)
    def http(self, when: Literal["before", "after"], *, api: str, symbol: str | None, side: Side | None,
             at: datetime) -> HttpFault | None: ...
    def ws_connect(self, at: datetime) -> bool: ...                         # 참이면 거부
    def ws_login(self, at: datetime) -> bool: ...                           # 참이면 LOGIN 실패
    def ws_reg(self, at: datetime) -> bool: ...                             # 참이면 등록 실패
    def ws_push(self, *, frame: str, symbol: str | None, at: datetime) -> PushFault | None: ...
    def ws_silent(self, at: datetime) -> bool: ...
    def ws_ping_suppressed(self, at: datetime) -> bool: ...
    def feed_frozen(self, symbol: str, at: datetime) -> bool: ...
    def orders_swapped(self, at: datetime) -> bool: ...
    def timed(self) -> tuple[TimedFault, ...]: ...                          # 시각형 결함(at 순). 코어가 타임라인에 건다
    def fired(self, rule_id: str) -> int: ...
    def unfired(self) -> tuple[str, ...]: ...                               # 한 번도 발동하지 않은 규칙(시나리오 오타 탐지)
```

`specs`의 `symbol`은 이미 코드로 풀린 값이어야 한다(`SimKiwoom`이 푼다). `rng_for(rule_id)`는 `rng_stream(seed, f"fault:{rule_id}")`를 돌려주는 함수다.

발동 판정(`http`, `ws_push`, `ws_login`, `ws_reg` 공통):

1. 후보 = 다음을 모두 통과한 규칙: 종류가 이 훅에 해당한다(10.2절의 "시점". `http`는 `when`도); 거르기 — `api`(비어 있으면 전부)·`symbol`·`side`가 주어졌으면 일치(`ws_push`는 `params["frame"]`도); 시간 창 — `at`(없으면 하루 시작) `≤ kst_time_of(시각) <` `until`(없으면 하루 끝).
2. **후보 전부**의 "맞은 횟수" `seen`을 1 올린다(다른 규칙이 발동해도 센다 — `nth`가 1, 2, 3…인 규칙들이 같은 요청 흐름을 차례로 맡을 수 있다).
3. 후보를 선언 순서대로 보아 다음을 모두 통과한 **첫 규칙 하나**만 발동한다: `nth`가 있으면 `seen == nth`; `times > 0`이면 지금까지의 발동 횟수 `< times`(`times = 0`은 창 안에서 무제한); `probability_pct < 100`이면 `rng.random() × 100 < probability_pct`(확률 규칙만 난수를 뽑는다).
4. 발동: 횟수를 올리고 결정을 돌려준다. 호출자가 일지에 `FAULT_FIRED`를 남긴다.

창형 질의(`ws_silent`, `ws_ping_suppressed`, `feed_frozen`, `orders_swapped`, `ws_connect`)는 시간 창만 본다(횟수 무관, 처음 참일 때 한 번 발동으로 센다).

### 10.2 결함 표

"처리"는 시뮬레이터가 그 요청을 실제로 수행했는가다(주문이면 접수 여부). 마지막 열은 클라이언트가 보여야 하는 분류와 아키텍처 장애 모드 행이다.

| kind | 시점 | 처리 | 효과와 매개변수 | 클라이언트 관점 |
|---|---|---|---|---|
| `connect_refused` | HTTP 전 | 안 함 | 연결 실패(`TransportFault`) | `NOT_SENT` (F02) |
| `reset_before` | HTTP 전 | 안 함 | 응답 없이 끊김 | `AMBIGUOUS` (F01) |
| `drop_response` | HTTP 후 | 함 | 응답 유실. `process_after_ms`(0)를 주면 그만큼 **뒤에** 처리한다(늦게 나타나는 주문) | `AMBIGUOUS`, 실제로는 접수 (F01, S04) |
| `reset_after` | HTTP 후 | 함 | 처리 뒤 끊김 | `AMBIGUOUS` (F01) |
| `delay` | HTTP 후 | 함 | 응답을 `ms` 늦춘다(처리는 도착 즉시) | 읽기 타임아웃보다 길면 `AMBIGUOUS` (S18) |
| `http_status` | `processed`(false) | 선택 | `status`(500·502·503 등)와 짧은 평문 본문 | 조회: 재시도·차단기(F11). 주문: `AMBIGUOUS`(F01) |
| `html_maintenance` | HTTP 전 | 안 함 | `status`(503) + HTML 본문 | 점검(F11) |
| `non_json` / `empty_body` | `processed`(true) | 선택 | HTTP 200 + JSON이 아닌 본문 / 빈 본문 | 점검으로 분류(F11). 주문이면 결과 미확정(F01) |
| `ok_without_order_no` | HTTP 후 | 함 | 주문 성공 응답에서 주문번호 항목을 뺀다 | 성공이 아니다 → `UNKNOWN` (F12) |
| `sim_err` | HTTP 전 | 안 함 | `err`(`SimErr` 값)의 오류 응답 | 오류 분류표대로 |
| `rate_limit` | HTTP 전 | 안 함 | `RATE_LIMITED` 응답. `http200`(false)이 참이면 HTTP 200으로 | 조회 F10, 주문 F03 |
| `reject` | HTTP 전 | 안 함 | 주문 TR에 업무 거부 `err` | F04 |
| `auth_fatal` | HTTP 전 | 안 함 | `AUTH_FATAL`. `code_index`(0) | F08 |
| `orders_swapped` | 창 | — | 창 동안 매수·매도 TR의 **보고를 뒤집는다**: 계좌 상태는 요청한 쪽으로 정상 처리하고, 성공 응답의 문구는 반대쪽 낱말로, 그 주문의 실시간 프레임(쪽 코드·구분 문구)도 반대쪽으로 낸다(14.3절, 15.4절) | 첫 주문의 응답에서 `order_path_fault` 정지(F05) |
| `token_expire` | `at` 한 번 | — | `TokenBook.expire_all`. `signal`(`body_code`\|`top_code`\|`http_401`, 기본은 방언 값)이 이후 만료 응답의 형태를 정한다. `repeat_after_issue_s`(없음)를 주면 그 뒤 **첫 토큰 발급**에서 그만큼 지난 시각에 한 번 더 전부 만료시킨다 | F07 |
| `quota_limit` | `at`~`until` | — | `api`들의 창 한도를 `limit`으로 바꾼다. 창 안의 거부는 감사에서 "주입됨"으로 표시 | F10 |
| `ws_refuse_connect` | `at`~`until` | — | WS 연결 거부 | F15, F16 |
| `ws_login_fail` / `ws_reg_fail` | `nth`·창 | — | LOGIN 응답을 실패로 하고 닫는다 / 등록 응답을 실패로(등록하지 않는다) | F15 |
| `ws_close` | `at` | — | 종료 프레임으로 닫는다. `code`(1001), `reason` | F15 |
| `ws_abort` | `at` | — | 종료 프레임 없이 끊는다 | F15 |
| `ws_silent` | `at`~`until` | — | 연결은 두고 모든 프레임(PING 포함)을 멈춘다. 멈춘 동안의 프레임은 버린다 | 워치독(F15) |
| `ws_no_ping` | 창 | — | PING만 멈춘다 | 영향이 없어야 한다 |
| `ws_kick` | `at` | — | 서버 공지 프레임을 보내고 닫는다 | F16 |
| `push_drop` | 조건 | — | 맞는 실시간 프레임을 버린다. `frame` ∈ `order`, `balance`, `tick`, `book`, `session`, `vi` | F17 |
| `push_duplicate` | 조건 | — | 같은 프레임을 두 번 보낸다 | F18 |
| `push_delay` | 조건 | — | `ms` 늦게 보낸다(뒤 프레임과 순서가 뒤바뀐다) | F18 |
| `feed_freeze` | `at`~`until` | — | 그 종목(없으면 전부)의 체결·호가 프레임을 멈춘다. REST는 정상 | F20 |

`TransportFault`가 되는 것은 `connect_refused`, `reset_before`, `drop_response`, `reset_after` 넷뿐이다. 나머지 HTTP 결함은 `SimKiwoom`이 응답을 고쳐 `SimResponse`로 돌려준다(13.3절).

`orders_swapped`에 대하여(아키텍처 14.2절도 아래와 같이 적는다): "매수 api-id를 매도로 처리한다"를 글자 그대로 하면 첫 매수는 팔 것이 없어 평범한 업무 거부로 끝난다(클라이언트의 방향 검사는 **성공 응답**에서만 돈다. `broker.md` 6.3절). 그래서 상태는 요청대로 두고 클라이언트가 **보는 것**만 뒤집는다. 통과 조건("첫 주문의 응답 문구·체결 방향에서 정지")은 그대로이고, 내부 계좌가 일관되므로 7.8절의 불변식도 유지된다.

## 11. `sim/journal.py` (W2-07) — 전면 계약, 요청 일지, 예절 감사

### 11.1 전면과 코어 사이의 계약

```python
@dataclass(frozen=True, slots=True)
class SimRequest:
    method: str; path: str; headers: Mapping[str, str]        # 헤더 키는 소문자
    body: bytes; read_timeout_s: float | None; conn_id: str
@dataclass(frozen=True, slots=True)
class SimResponse:
    status: int; headers: Mapping[str, str]; body: bytes; close_connection: bool = False

class WsBackendSession(Protocol):
    @property
    def closed(self) -> bool: ...
    def client_text(self, text: str) -> None: ...             # 클라이언트 → 서버 프레임 하나(동기 처리)
    async def next_frame(self) -> str: ...                    # 서버 → 클라이언트. 서버가 닫았으면 WsClosed
    def client_closed(self, code: int, reason: str) -> None: ...   # 클라이언트가 닫음(멱등)

class SimBackend(Protocol):
    @property
    def clock(self) -> Clock: ...                             # 프로세스 내 전면이 읽기 제한 시간을 흉내 낼 때 쓴다
    async def handle_http(self, request: SimRequest) -> SimResponse | TransportFault: ...
    def ws_connect(self, conn_id: str) -> WsBackendSession | TransportFault: ...
```

두 전면은 이 두 메서드만 부른다("전면 2종이 같은 처리기 호출"). `handle_http`는 취소에 안전하다(상태 변경은 첫 `await` 전에 끝난다).

### 11.2 일지

```python
class JournalKind(StrEnum):
    HTTP_REQUEST, HTTP_RESPONSE, HTTP_FAULT, HTTP_ABANDONED, QUOTA_REJECT,
    TOKEN_ISSUED, TOKEN_REVOKED, TOKEN_EXPIRED,
    ORDER_ACCEPTED, ORDER_REJECTED, ORDER_FILL, CANCEL_ACCEPTED, CANCEL_APPLIED, ORDER_EXPIRED, EXTERNAL,
    WS_OPEN, WS_REFUSED, WS_LOGIN, WS_REG, WS_REMOVE, WS_PING, WS_ECHO, WS_PUSH, WS_CLOSE,
    MARKET_EVENT, FAULT_FIRED, NOTE                            # 값 = 소문자 이름

@dataclass(frozen=True, slots=True)
class JournalEntry:
    seq: int; at: datetime; mono: float; kind: JournalKind
    conn_id: str | None; api: str | None; token_key: str | None
    data: Mapping[str, str | int | bool | None]

class Journal:
    def __init__(self, *, max_entries: int) -> None: ...
    def add(self, kind: JournalKind, *, at: datetime, mono: float, conn_id: str | None = None,
            api: str | None = None, token_key: str | None = None, **data: str | int | bool | None) -> JournalEntry: ...
    def entries(self, kind: JournalKind | None = None, *, api: str | None = None) -> tuple[JournalEntry, ...]: ...
    def count(self, kind: JournalKind, *, api: str | None = None) -> int: ...
    def bump(self, counter: str, n: int = 1) -> None: ...     # 행으로 남기지 않는 것(체결·호가 프레임 수)
    def counter(self, name: str) -> int: ...
    def digest(self) -> str: ...
    def audit(self, params: AuditParams, *, unfired_faults: Sequence[str] = ()) -> AuditReport: ...
```

메모리 안의 추가 전용 목록이다(파일로 쓰지 않는다). `max_entries`를 넘으면 `OverflowError`(코어가 `SimInternalError`로 바꾼다). **비밀은 들어가지 않는다**: 토큰은 `token_key`("T1")로만, 인증 헤더와 토큰 발급 요청의 본문 값은 기록하지 않는다.

`data`의 키(불변식 I1·I4·I5·I6·I9를 만드는 `testkit/invariants.py`가 기대는 계약):

| kind | `data` 키 |
|---|---|
| `HTTP_REQUEST` | `req`(요청 일련번호), `method`, `path`, `phase`(`SessionPhase` 값). 주문 TR이면 추가로 `symbol`, `side`, `qty`, `price`, `order_type`, `fingerprint`(`"<api>\|<symbol>\|<qty>\|<price>\|<order_type>"`); 취소면 `symbol`, `qty`(잔량 전부면 0), `orig_order_no`. 읽지 못한 값은 `None` |
| `HTTP_RESPONSE` | `req`, `status`, `err`(`SimErr` 값 또는 `None`), `order_no`(주문·취소 성공 시), `injected`(결함이 만든 응답인가) |
| `HTTP_FAULT` | `req`, `fault`, `rule`, `processed`, `delivery`(`"not_sent"`\|`"ambiguous"`) |
| `HTTP_ABANDONED` | `req`(응답을 기다리던 호출이 취소됨 — 클라이언트 타임아웃·종료) |
| `QUOTA_REJECT` | `req`, `limit`, `count`, `injected` |
| `TOKEN_ISSUED` / `TOKEN_REVOKED` / `TOKEN_EXPIRED` | (`token_key`) / — / `forced` |
| `ORDER_ACCEPTED` | `order_no`, `symbol`, `side`, `qty`, `price`, `order_type`, `external`, `req`(외부면 `None`) |
| `ORDER_REJECTED` | `req`, `err`, `symbol`, `side` |
| `ORDER_FILL` | `order_no`, `exec_no`, `symbol`, `side`, `qty`, `price`, `fee`, `tax`, `cum_qty` |
| `CANCEL_ACCEPTED` / `CANCEL_APPLIED` | `order_no`, `orig_order_no`, `req` / `order_no`, `orig_order_no`, `canceled_qty` |
| `ORDER_EXPIRED` / `EXTERNAL` | `order_no` / `id`, `what`, `symbol`, `delta_qty`, `delta_krw` |
| `WS_OPEN` / `WS_REFUSED` / `WS_LOGIN` | — / — / `ok` |
| `WS_REG` / `WS_REMOVE` | `ok`, `err`, `frames`(쉼표로 이은 프레임 종류), `n_items`, `gap_ms`(직전 제어 메시지와의 간격, 처음이면 `None`), `before_login` |
| `WS_PING` / `WS_ECHO` | `n` / `n`, `exact`(받은 그대로 되돌렸는가) |
| `WS_PUSH` | `frame`(`order`·`balance`·`session`·`vi`만 행으로 남긴다), `symbol`, `order_no`, `dropped`, `dup` |
| `WS_CLOSE` | `by`(`server`\|`client`\|`fault`), `code`, `clean` |
| `MARKET_EVENT` / `FAULT_FIRED` / `NOTE` | `what`, `symbol`, `phase` / `rule`, `fault` / `text` |

`digest()`: 행마다 `f"{seq}|{utc_text(at)}|{kind}|{api}|{token_key}|" + json.dumps(data, sort_keys=True, ensure_ascii=False)`를 이어 sha256(hex). `mono`와 `conn_id`는 넣지 않는다.

### 11.3 예절 감사

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class AuditParams:  token_min_issue_interval_s: int; resend_window_s: int; ws_reg_min_gap_ms: int
class AuditRule(StrEnum):
    RATE_EXCESS = "E1"; ORDER_RESEND = "E2"; WS_SESSIONS = "E3"; TOKEN_INTERVAL = "E4"
    ORDER_OUTSIDE_SESSION = "E5"; WS_REG_PACING = "E6"
@dataclass(frozen=True, slots=True)
class AuditViolation:  rule: AuditRule; at: datetime; seq: int; detail: str
@dataclass(frozen=True, slots=True)
class AuditReport:
    violations: tuple[AuditViolation, ...]      # 클라이언트의 예절 위반
    injected: tuple[AuditViolation, ...]        # 결함이 만든 유량 거부(quota_limit 창 안의 QUOTA_REJECT). 위반이 아니다
    counts: Mapping[str, int]; unfired_faults: tuple[str, ...]
    @property
    def clean(self) -> bool: ...          # violations가 비어 있다
```

| 규칙 | 위반 조건(일지만으로 판정) |
|---|---|
| E1 TR별 유량 초과 | `injected`가 거짓인 `QUOTA_REJECT`(유량 창 자체가 거부한 호출) |
| E2 애매한 결과 뒤 주문 재전송 | 매수·매도 요청 r1의 결과가 애매하고(`delivery == "ambiguous"`인 `HTTP_FAULT`, `HTTP_ABANDONED`, `status ≥ 500`, `err == "rate_limited"`, 또는 `non_json`·`empty_body`·`ok_without_order_no`가 만든 응답), 그 뒤 `resend_window_s` 안에 같은 `fingerprint`의 요청 r2가 있다. `not_sent`와 `token_expired` 응답 뒤의 재전송은 위반이 아니다(아키텍처 7.1절이 허용) |
| E3 토큰당 WS 세션 1개 | 같은 `token_key`로 LOGIN에 성공한 세션이 닫히기 전에 또 LOGIN 성공 |
| E4 토큰 발급 간격 | 연속한 두 `TOKEN_ISSUED`의 간격이 `token_min_issue_interval_s` 미만 |
| E5 세션 밖 주문 | 매수·매도 요청의 `phase`가 `continuous`가 아니다(취소는 제외) |
| E6 등록 간격 | `WS_REG`·`WS_REMOVE`의 `gap_ms < ws_reg_min_gap_ms`, 또는 `before_login`이 참 |

`counts`에는 종류별 행 수와 계수기(`push_tick`, `push_book`)가 들어간다. `unfired_faults`는 위반이 아니라 경고다(대본이 기대한 결함이 일어나지 않았다는 뜻이므로 e2e가 단언에 쓴다). 유량을 주입하는 시나리오(S02)에서는 주입된 거부가 E1에서 빠지므로 감사는 그대로 "깨끗함"이어야 한다. 의도적으로 예절을 깨는 시험은 `violations`의 규칙을 직접 단언한다.

## 12. 전면

### 12.1 `sim/front_inproc.py` (W2-07) — `SimTransport`, `MemWsConnector`

```python
class SimTransport(httpx.AsyncBaseTransport):
    def __init__(self, backend: SimBackend) -> None: ...      # 시계는 backend.clock
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response: ...
    async def aclose(self) -> None: ...                       # 할 일 없음. 멱등(조회·주문 클라이언트가 한 전송을 함께 쓴다)

class MemWsConnector:                                         # core.ports_broker.WsConnector 구현
    def __init__(self, backend: SimBackend) -> None: ...
    async def connect(self, url: str, *, open_timeout_s: float) -> WsConnection: ...
class MemWsConnection:                                        # core.ports_broker.WsConnection 구현
    async def send(self, text: str) -> None: ...
    async def recv(self) -> str: ...
    async def close(self, code: int = 1000, reason: str = "") -> None: ...
```

`handle_async_request`:

1. `body = await request.aread()`. `read_timeout_s = request.extensions.get("timeout", {}).get("read")`.
2. `SimRequest(method, path=request.url.path, headers=소문자 키, body, read_timeout_s, conn_id="inproc")`. 호스트와 포트는 보지 않는다.
3. `result = await backend.handle_http(req)`. `read_timeout_s`가 있으면 `clock.wait_for(…, read_timeout_s)`로 감싸고, `TimeoutError`면 `httpx.ReadTimeout`을 던진다(모의 전송은 타임아웃을 스스로 내지 않는다).
4. `SimResponse` → `httpx.Response(status_code, headers=…, content=body, request=request)`.
5. `TransportFault` → 아래 표(예외에는 항상 `request=request`를 넘긴다).

| 결함 | 실현 | 클라이언트의 전송 분류 |
|---|---|---|
| `connect_refused` | `httpx.ConnectError` | `NOT_SENT` |
| `reset_before` | `httpx.ReadError` | `AMBIGUOUS` |
| `drop_response` | `clock.sleep(read_timeout_s 또는 3600)` 뒤 `httpx.ReadTimeout` | `AMBIGUOUS` |
| `reset_after` | `httpx.RemoteProtocolError` | `AMBIGUOUS` |

`MemWsConnector.connect`: `backend.ws_connect(conn_id)`가 `TransportFault`면 `WsClosed(None, "sim: connect refused", clean=False)`, 아니면 `MemWsConnection(session)`. `url`과 `open_timeout_s`는 쓰지 않는다. `conn_id`는 `"mem-<n>"`(커넥터 안 계수기).

`MemWsConnection`: `send`는 닫혔으면 `WsClosed`, 아니면 `session.client_text(text)` 뒤 `await asyncio.sleep(0)`(한 번 양보). `recv`는 `await session.next_frame()`(서버가 닫으면 그 `WsClosed`가 그대로 올라간다). `close`는 `session.client_closed(code, reason)`이고 예외가 없으며 멱등이다. 닫은 뒤의 `recv`는 `WsClosed(code, reason, clean=True)`. 자동 PING·자동 재연결은 없다(포트 계약).

### 12.2 `sim/front_server.py` (W2-07) — `SimServer` (실소켓)

소켓에서만 보이는 동작(전송 분류, 닫힘, 침묵, keep-alive)을 시험하는 통합 테스트(`tests/integration/kiwoom_http`, `kiwoom_ws`)가 쓴다. 이 서버를 띄우는 명령은 없다: `kiwoom-agent dev`와 `sim day`는 프로세스 내 전면(12.1절)을 쓴다(아키텍처 14.1절, `ops.md` 8.1절 전송 선택 (c)). `ops.md` 8.1절의 (b) — `KIWOOM_ENV=sim`에 `KIWOOM_REST_BASE_URL`과 `KIWOOM_WS_URL`을 **둘 다** 준 경우 — 는 테스트나 개발자의 스크립트가 따로 띄운 이 서버의 `rest_base_url`·`ws_url`에 trader가 실제 소켓으로 붙는 길이다. `VirtualClock`과 함께 쓰지 않는다(실제 I/O가 가상 시간을 멈춘다). 벽시계 호출(`asyncio.timeout`)은 이 파일에서만 허용된다.

```python
class SimServer:
    def __init__(self, backend: SimBackend, *, host: str = "127.0.0.1", http_port: int = 0, ws_port: int = 0) -> None: ...
    async def start(self) -> None: ...
    async def stop(self) -> None: ...                         # 멱등, 실제 5초 안에 끝난다
    @property
    def rest_base_url(self) -> str: ...                       # "http://127.0.0.1:<포트>"
    @property
    def ws_url(self) -> str: ...                              # "ws://127.0.0.1:<포트>" + WS 경로
    # WS 경로 = 모듈 상수 WS_PATH
    async def __aenter__(self) -> SimServer: ...; async def __aexit__(self, *exc: object) -> None: ...

WS_PATH: Final[str]            # urlsplit(spec.WS_URLS[KiwoomEnv.SIM]).path — 이 파일이 spec에서 읽는 유일한 이름
class HttpFormatError(Exception): ...                         # status: int (400)
async def read_request(reader: asyncio.StreamReader, *, conn_id: str) -> SimRequest | None   # None = 깨끗한 EOF
def encode_response(response: SimResponse, *, keep_alive: bool) -> bytes
```

HTTP 쪽은 `asyncio.start_server` 위의 최소 HTTP/1.1 구현이다(구문 분석과 직렬화는 위의 두 모듈 함수가 하고, 단위 테스트는 소켓 없이 이 둘만 시험한다): 요청 줄 + 헤더(64 KiB까지) + `Content-Length` 본문(1 MiB까지), keep-alive 기본, `Connection: close` 존중, chunked 미지원(오면 400). 형식이 틀리면 400을 보내고 닫는다. 요청마다 `SimRequest(…, read_timeout_s=None, conn_id="http-<n>")`로 `backend.handle_http`를 부른다. 응답에는 `Content-Length`와 `Connection`을 더한다(`Date`는 코어가 넣는다).

| 결함 | 소켓 실현 |
|---|---|
| `reset_before` / `reset_after` | `writer.transport.abort()`(처리 전 / 처리 뒤) |
| `drop_response` | 응답하지 않고 상대가 닫을 때까지 읽기만 한다 |
| `connect_refused` | 지원하지 않는다: `reset_before`로 실현하고 일지에 `NOTE`를 남긴다(연결 거부는 닫힌 포트로 시험한다) |

WS 쪽: `websockets.asyncio.server.serve(handler, host, ws_port, process_request=gate, ping_interval=None, max_size=2**20)`.

1. `gate(connection, request)`: 경로가 위의 WS 경로가 아니면 `connection.respond(HTTPStatus.NOT_FOUND, …)`. `backend.ws_connect("ws-<n>")`가 `TransportFault`면 `connection.respond(HTTPStatus.SERVICE_UNAVAILABLE, …)`. 아니면 세션을 연결 id에 묶어 두고 `None`.
2. `handler(ws)`: 쓰기 루프(`frame = await session.next_frame()` → `await ws.send(frame)`)를 함수 안 `TaskGroup`의 자식으로 띄우고, 본문은 읽기 루프(`async for message in ws` → `str`이면 `session.client_text(message)`, 바이너리면 `session.client_closed(1003, "binary")`)다. 읽기 루프가 끝나면 `session.client_closed(ws.close_code or 1005, ws.close_reason or "")` 뒤 쓰기 루프를 취소한다.
3. 쓰기 루프가 `WsClosed`를 받으면: `clean`이면 `await ws.close(code, reason)`, 아니면 `ws.transport.abort()`(종료 프레임 없음).
4. 한 연결에서 `send`를 부르는 것은 쓰기 루프 하나뿐이다. 라이브러리의 자동 PING은 끈다(응용 수준 PING은 허브가 보낸다).

`stop()`: 리스너를 닫고, 살아 있는 연결을 abort하고, `wait_closed`를 기다린다.


## 13. `sim/core.py` (W3-02) — `SimKiwoom` 파사드

### 13.1 공개 API

```python
class SimInternalError(ContractError): ...

class HubPort(Protocol):                       # ws_hub.WsHub가 만족한다
    def connect(self, conn_id: str) -> WsBackendSession | TransportFault: ...
    def on_exchange_event(self, event: ExchangeEvent) -> None: ...
    def on_market_event(self, event: MarketEvent) -> None: ...          # 단계 전환, VI, 정지
    def push_market(self, at: datetime, prints: Sequence[tuple[str, Print]]) -> None: ...
    def on_timed_fault(self, fault: TimedFault) -> None: ...            # ws_close, ws_abort, ws_kick
    def registered_symbols(self) -> frozenset[str]: ...
    def close_all(self, code: int, reason: str, *, clean: bool) -> None: ...
HubFactory = Callable[["SimKiwoom"], HubPort]

@dataclass(frozen=True, slots=True)
class ReceivedOrder:                           # 시뮬레이터가 받은 주문·취소 요청 하나(testkit.invariants.sim_facts의 재료)
    at: datetime; symbol: str | None; side: Side | None; qty: int | None; price: int | None
    is_cancel: bool; accepted: bool; order_no: str | None; external: bool; req: int | None

class SimKiwoom:        # journal.SimBackend, exchange.Timeline, ws_hub.HubHost를 구조적으로 만족한다
    def __init__(self, scenario: Scenario, config: SimConfig, *, clock: Clock, dialect: SimDialect | None = None,
                 seed_rows: Sequence[SeedRow] | None = None, hub_factory: HubFactory | None = None) -> None: ...
    # 구성요소(읽기 전용 속성)
    scenario: Scenario; config: SimConfig; dialect: SimDialect; clock: Clock   # scenario는 참조를 푼 사본
    universe: Universe; market: Market; exchange: Exchange; quota: QuotaBook; tokens: TokenBook
    faults: FaultPlan; journal: Journal; hub: HubPort
    # 수명
    async def run(self) -> None: ...                      # stop()까지 돈다. 내부 예외는 여기서 올라온다
    async def wait_started(self) -> None: ...
    def stop(self) -> None: ...                           # 멱등. 어느 태스크에서 불러도 된다
    # SimBackend
    async def handle_http(self, request: SimRequest) -> SimResponse | TransportFault: ...
    def ws_connect(self, conn_id: str) -> WsBackendSession | TransportFault: ...
    # Timeline · HubHost
    def now(self) -> datetime: ...;  def monotonic(self) -> float: ...
    def call_after(self, delay_ms: int, action: Callable[[], None], *, label: str) -> None: ...
    def schedule_at(self, at: datetime, action: Callable[[], None], *, label: str) -> None: ...
        # call_after의 절대 시각판. 이벤트 루프의 타이머 메서드와 같은 이름은 가드 TIME이 어느 수신자에서든 막는다(testing.md 3.4.2절)
    def token_error(self, token: str) -> SimErr | None: ...          # None = 유효
    def token_key(self, token: str) -> str | None: ...
    def error_reply(self, err: SimErr) -> tuple[int, str]: ...       # WS 오류 응답의 (결과 코드, 문구). 14.5절
    # 하네스·불변식·테스트가 쓰는 표면
    def role(self, name: str) -> str: ...                 # 시나리오 역할 → 종목 코드. 없으면 KeyError
    def received_orders(self) -> tuple[ReceivedOrder, ...]: ...
    def audit(self) -> AuditReport: ...                   # journal.audit(AuditParams(config…), unfired_faults=faults.unfired())
    def digest(self) -> str: ...                          # journal.digest(). DayReport의 일지 해시
    def issued_token_values(self) -> tuple[str, ...]: ... # 비밀 누출 검사(I13)의 카나리
    def decision_model(self, *, fallback: DecisionModel | None = None) -> ScenarioDecisionModel: ...

def build_sim(settings: TraderSettings, *, clock: Clock, scenario: Scenario | None = None,
              seed_rows: Sequence[SeedRow] | None = None, hub_factory: HubFactory | None = None) -> SimKiwoom
    # scenario가 없으면 load_scenario(settings.sim_scenario). SimConfig.from_settings(settings)를 쓴다.
    # hub_factory는 SimKiwoom에 그대로 넘긴다(W3-02의 테스트가 가짜 허브를 넣는 자리. 조립 루트는 주지 않는다).
    # 동기 함수다: 네트워크·await·시계 읽기가 없고, 패키지 자원 파일 둘(시나리오 TOML, 시드 JSON)만 읽는다.
def inproc_fronts(sim: SimKiwoom) -> tuple[SimTransport, MemWsConnector]      # (SimTransport(sim), MemWsConnector(sim))
@contextlib.asynccontextmanager
async def running(sim: SimKiwoom) -> AsyncIterator[SimKiwoom]
    # 함수 안 TaskGroup에서 sim.run()을 띄우고 wait_started 뒤 yield, 나올 때 sim.stop()
```

다른 패키지가 쓰는 표면(이 표 밖의 이름은 `sim` 내부용이고 바뀔 수 있다):

| 쓰는 쪽 | 이름 |
|---|---|
| 조립 루트(`app/trader.py`, `KIWOOM_ENV=sim`의 기본 배선. `kiwoom-agent dev`의 trader와 `doctor`도 이 길이다) | `sim.core.build_sim`, `inproc_fronts`, `SimKiwoom.run`·`wait_started`·`stop` |
| `app/simday.py`, `testkit/harness.py` | 위 + `sim.core.running`, `SimKiwoom.role`, `sim.scenario.load_scenario`·`parse_scenario`·`Scenario`, 재생(4.1절)에는 `SimKiwoom.scenario`의 `operator`·`llm`과 `SimKiwoom.decision_model()` |
| `testkit/invariants.py`(`sim_facts`) | `SimKiwoom.received_orders()`·`audit()`·`digest()`·`issued_token_values()`, `exchange.holdings()`·`cash()`·`open_orders()`·`fills()`, `market.vi_windows()` |
| 계약·통합 테스트(W5-01) | `sim.config.DIALECTS`·`DIALECT_CLIENT_SETTINGS`, `sim.front_server.SimServer`, `sim.rest_handlers.reject_code_of`, `SimKiwoom.journal`, `SimKiwoom.faults.add` |

`run()`을 누가 띄우는가: 조립 루트(와 `KIWOOM_ENV=sim`으로 도는 `doctor`)는 `Supervisor.spawn`(재시작 없음, 필수)으로, 테스트·`simday`는 `running()`으로. 첫 브로커 호출 전에 `await sim.wait_started()`가 끝나 있어야 한다.

`received_orders()`는 일지에서 만든다(`seq` 순): 주문·취소 TR의 `HTTP_REQUEST` 행마다 하나(`accepted` = 같은 `req`의 `ORDER_ACCEPTED`·`CANCEL_ACCEPTED`가 있다, `order_no` = 그 번호. 응답이 유실·지연된 요청도 들어간다. `delivery == "not_sent"`인 결함으로 끝난 요청은 뺀다), 그리고 외부 주문의 `ORDER_ACCEPTED(external=True)`마다 하나(`external=True`, `req=None`). 취소 행의 `side`·`price`는 원주문(`exchange.order(orig_order_no)`)의 값이고, `qty`는 요청 수량(잔량 전부면 0)이다. 읽을 수 없었던 값은 `None`으로 남는다.

조립 순서(`__init__`. 시각을 읽거나 태스크를 만들지 않는다):

1. `rest_handlers.check_spec_bindings()`(14.2절). `dialect`가 없으면 `dialect_by_name(config.dialect_name)`. `config = config.with_overrides(scenario.sim_overrides)`. `[account]`의 율이 있으면 `config`의 율 대신 쓴다.
2. `universe = build_universe(config, scenario, seed_rows=seed_rows)`. 시나리오의 모든 종목 참조(코드·`@별칭`·`$역할`)를 풀어 사본을 만든다(`universe.resolve_scenario`. 못 풀면 `ScenarioError`). 이후에는 풀린 사본만 쓴다(`self.scenario`, `role()`).
3. `market = Market(config, 풀린 시나리오, universe)`. `journal = Journal(max_entries=config.journal_max_entries)`.
4. `faults = FaultPlan(풀린 시나리오.faults, day=config.trade_date, rng_for=…)`. `ValueError`는 `ScenarioError`로 바꾼다.
5. `quota = QuotaBook(window_ms=…, limits=…)`(8절의 `limits` 규칙), `tokens = TokenBook(ttl_s=config.token_ttl_s, rng=rng_stream(config.seed, "token"))`.
6. `exchange = Exchange(market, self, ExchangeParams(…), cash_krw=시나리오 값 또는 config.initial_cash_krw, holdings=…, sink=self._on_exchange_event)`. 체결 대본을 `add_fill_script`로 건다.
7. `hub = (hub_factory or _default_hub)(self)`. `_default_hub(sim) -> HubPort`는 이 모듈의 함수다: 불린 때에 `importlib.import_module("kiwoom_agent.sim.ws_hub")`로 모듈을 읽고 `WsHub(sim, config=…, dialect=…, market=…, faults=…, journal=…, account_no=…)`를 `HubPort`로 주석한 변수에 담아 돌려준다. `from … import` 문은 함수 안에도 두지 않는다 — 같은 웨이브의 `ws_hub.py`가 아직 없으면 `mypy --follow-imports=silent`도 그 줄에서 실패한다(실측). 모듈 이름은 리터럴로 적는다(가드가 평범한 import로 검사한다).

`_on_exchange_event`: 일지에 `ORDER_ACCEPTED`·`ORDER_FILL`·`CANCEL_APPLIED`를 남기고 `hub.on_exchange_event`로 넘긴다.

### 13.2 타임라인과 펌프

타임라인은 `(due: datetime, prio: int, seq: int, label, action)`의 최소 힙이다. `prio`: 단계 전환 0, 시각형 결함·외부 변화 1, 틱 2, 그 밖(`call_after`·`schedule_at`) 3. 같은 시각이면 이 순서, 그다음 등록 순서다. 항목을 넣을 때마다 `asyncio.Event`(wake)를 켠다.

`run()`:

1. 한 번만 부를 수 있다(두 번째는 `SimInternalError`). 초기 항목을 건다: 미래의 단계 전환 시각 넷(`pre_open_at`, `open_at`, `cont_end_at`, `close_at`), `faults.timed()`, `[[external]]` 행, 첫 틱(`k = max(0, market.grid_index(now) + 1)`. 휴장이면 없음). 과거 시각의 대본 항목은 버리고 일지에 `NOTE`를 남긴다.
2. started를 켠다. 아래의 펌프 루프를 **이 코루틴 안에서** 돈다(내부 태스크 없음). `stop()`은 정지 표시와 wake를 켤 뿐이고, 루프가 다음 패스에서 끝난다.
3. 나오면서(정상 종료든 `run()`의 취소든, `finally`) `hub.close_all(1001, "sim stopped", clean=True)`. 조립 루트가 `Supervisor`에 등록하는 루프 이름은 `sim.pump`, 진입 코루틴은 `sim.run`이다(`ops.md`의 루프 규약: 인자 없음, 취소로 끝나도 된다).

펌프:

1. `now = clock.now()`. `due ≤ now`인 항목을 `(due, prio, seq)` 순으로 꺼내 실행한다(실행 중 생긴 `due ≤ now` 항목도 같은 패스에서).
2. 실패 표시(13.3절 14번)가 있으면 `SimInternalError`를 올린다. 정지 표시가 있으면 루프를 끝낸다.
3. 힙이 비었으면 `await wake.wait()`, 아니면 `clock.wait_for(wake.wait(), (힙 머리.due − now)초)`(`TimeoutError`는 삼킨다). wake를 끄고 1번으로.

항목의 예외는 잡지 않는다 — `run()`이 실패하고, 그것을 띄운 쪽이 하루 실행을 실패시킨다(조용히 틀리는 것보다 낫다).

틱 `k`(`at = market.grid_instant(k)`):

1. 관심 종목 `S = sorted(hub.registered_symbols() | exchange.symbols_with_open_orders())`.
2. `market.events_between(직전 틱 시각, at, S)`의 사건마다: 일지 `MARKET_EVENT`, `hub.on_market_event(ev)`. `VI_END`면 `exchange.on_auction(ev.symbol, ev.price, at)`.
3. `S`의 종목마다 `pr = market.print_at(symbol, k)`. 있으면 종류에 따라 `exchange.on_print`(`CONT`) 또는 `exchange.on_auction`(`OPEN_AUCTION`, `CLOSE_AUCTION`; `VI_AUCTION`은 2번에서 이미 처리). `faults.feed_frozen(symbol, at)`이 아니면 내보낼 목록에 넣는다.
4. `hub.push_market(at, 목록)`.
5. `k == N + 1`(종가)이면 `exchange.expire_all(at)`, 아니면 다음 틱을 건다.
6. `config.check_invariants`면 `exchange.check_invariants()`.

단계 전환 항목은 `MarketEvent(kind=PHASE, phase=…)`를 만들어 일지에 남기고 `hub.on_market_event`로 넘긴다. 시각형 결함: `token_expire` → `tokens.expire_all` + 이후의 만료 신호 형태 기억(`repeat_after_issue_s`가 있으면 그 뒤 첫 `TOKEN_ISSUED` 때 `call_after`로 한 번 더 건다), `quota_limit` → `quota.set_limit`(창 끝에 복구), `ws_*` → `hub.on_timed_fault`. `[[external]]`: `order` → `exchange.place(…, external=True)`, `holding` → `exchange.external_holding`(`delta_pct`는 7.7절 규칙으로 수량이 된다), `cash` → `exchange.external_cash`. 각각 일지 `EXTERNAL`.

### 13.3 HTTP 처리 순서 (`handle_http`)

1~11번은 동기 구간이다.

1. `req` 일련번호, `at = clock.now()`, `mono = clock.monotonic()`.
2. 경로 판정: `rest_handlers.route(path, headers)`. 경로가 없으면 HTTP 404(평문), 경로는 있는데 TR id가 없거나 모르거나 그 경로의 TR이 아니면 `UNKNOWN_API`.
3. 본문을 JSON 객체로 읽는다(아니면 `BAD_REQUEST`). 주문 TR이면 요청 요약(종목, 쪽, 수량, 가격, 유형)을 뽑는다.
4. 일지 `HTTP_REQUEST`(`phase = market.phase(at)`).
5. `faults.http("before", …)`: `connect_refused`·`reset_before` → 일지 `HTTP_FAULT(processed=False)` 뒤 `TransportFault` 반환. `drop_response`에 `process_after_ms > 0` → 6~9번을 그 시각에 수행하도록 타임라인에 걸고 `TransportFault(processed=True)` 반환. 응답형 결함(`sim_err`, `rate_limit`, `reject`, `auth_fatal`, `html_maintenance`, 처리 안 하는 `http_status`) → 그 응답으로 11번.
6. 인증(토큰 TR 제외): 인증 헤더의 토큰을 `tokens.lookup`. `VALID`가 아니면 `TOKEN_EXPIRED` 응답으로 11번.
7. 유량: `quota.check(token.key, api.value, mono)`. 거부면 일지 `QUOTA_REJECT`(`injected` = `quota_limit` 창 안인가), `RATE_LIMITED` 응답으로 11번.
8. `result = rest_handlers.dispatch(ctx)` — 상태를 바꾸는 유일한 곳. 주문 거부면 일지 `ORDER_REJECTED`, 취소 접수면 `CANCEL_ACCEPTED`(주문 접수는 `_on_exchange_event`가 남긴다).
9. `status, headers, body = rest_handlers.render(ctx, result)`(페이지 헤더, 봉투, 방언).
10. `faults.http("after", …)`: `drop_response`·`reset_after` → 일지 `HTTP_FAULT(processed=True)` 뒤 `TransportFault` 반환. `non_json`·`empty_body`·`ok_without_order_no`·처리한 `http_status` → 본문·상태 교체. `delay` → 12번의 대기에 `ms`를 더한다.
11. 공통 헤더: 날짜 헤더 = `wirefmt.http_date(at)`, 내용 유형. `check_invariants`면 `exchange.check_invariants()`.
12. `await clock.sleep(http_latency_ms / 1000 [+ delay])`. 여기서 취소되면 일지 `HTTP_ABANDONED`를 남기고 `CancelledError`를 다시 올린다.
13. 일지 `HTTP_RESPONSE`. `SimResponse` 반환.
14. 2~11번에서 예상하지 못한 예외: 일지 `NOTE`, 실패 표시를 켜고(다음 펌프 패스가 `SimInternalError`를 올린다) HTTP 500을 돌려준다.

## 14. `sim/rest_handlers.py` (W3-02) — TR 처리기와 방언

### 14.1 구조

```python
@dataclass(frozen=True, slots=True)
class HandlerCtx:
    sim: SimKiwoom; api: SimApi; req: int; at: datetime
    token: SimToken | None; headers: Mapping[str, str]; body: Mapping[str, object]
    args: Mapping[str, object]               # 요청 항목: spec의 Req.name → 본문 값(키가 없으면 항목도 없다)
@dataclass(frozen=True, slots=True)
class HandlerResult:
    scalars: Mapping[str, object] = …        # 응답 논리 이름 → 값(str이면 그대로, 아니면 fmt_value로 형식화)
    rows: Sequence[Mapping[str, object]] = ()
    err: SimErr | None = None; err_detail: str = ""
    message: str = ""; order_no: str | None = None

def route(path: str, headers: Mapping[str, str]) -> SimApi | Literal["no_path", "no_api"]
def dispatch(ctx: HandlerCtx) -> HandlerResult                      # HANDLERS[ctx.api](ctx)
def render(ctx: HandlerCtx, result: HandlerResult) -> tuple[int, dict[str, str], bytes]
def error_response(err: SimErr, *, dialect: SimDialect, api: SimApi | None, signal: str | None = None,
                   detail: str = "", limit: int | None = None, http200: bool = False,
                   code_index: int = 0) -> tuple[int, dict[str, str], bytes]
def reject_code_of(err: SimErr) -> str   # 그 오류가 와이어에 싣는 코드(테스트가 리터럴 대신 이것과 비교한다)
def check_spec_bindings() -> None        # 14.2절. 어긋나면 SimInternalError
HANDLERS: Final[Mapping[SimApi, Callable[[HandlerCtx], HandlerResult]]]
```

처리기는 동기 함수이고 `ctx.sim`의 구성요소만 만진다.

### 14.2 `spec.py` 결속

**논리 이름으로 묶는다.** `spec.TR[api_id]`(`TrSpec`)가 요청 항목(`Req.key`, `Req.name`)과 응답 필드(`F.name`, `F.keys`, `F.kind`), 목록 키를 선언한다. 처리기는 **논리 이름 → 값**만 만들고 와이어 키는 `render`가 `spec`에서 읽는다. 아래에 나오는 논리 이름과 상수 이름은 `broker.md` 3.2~3.7절(W0-04)의 것이다. `spec.py`와 다르면 `spec.py`가 기준이다.

- `SimApi` → `spec` 상수: `TOKEN_ISSUE`→`API_TOKEN_ISSUE`, `TOKEN_REVOKE`→`API_TOKEN_REVOKE`, `QUOTE`→`API_QUOTE`, `BOOK`→`API_BOOK`, `MINUTE_BARS`→`API_MINUTE_BARS`, `DAILY_BARS`→`API_DAILY_BARS`, `INSTRUMENTS`→`API_INSTRUMENTS`, `BUY`→`API_ORDER_BUY`, `SELL`→`API_ORDER_SELL`, `CANCEL`→`API_ORDER_CANCEL`, `CASH`→`API_CASH`, `HOLDINGS`→`API_HOLDINGS`, `OPEN_ORDERS`→`API_OPEN_ORDERS`, `FILLS`→`API_FILLS_TODAY`, `ORDER_HISTORY`→`API_ORDER_HISTORY`, `ACCOUNT_IDENTITY`→`API_ACCOUNT_ID`.
- `route`: 경로가 `spec.PATH_TOKEN`·`PATH_REVOKE`면 토큰 TR(TR id 헤더를 보지 않는다). 그 밖에는 `headers[spec.H_API_ID]`로 `spec.TR`을 찾고 `TrSpec.path`가 요청 경로와 같아야 한다. 어느 `TrSpec.path`에도 없는 경로는 `"no_path"`.
- 서버 쪽 기준값: `_WIRE = spec.resolve_wire(KiwoomEnv.SIM, {})` — 스위치 **기본값**이 시뮬레이터가 받아들이는 값이다(거래소 구분 `order_venue`, 주문 유형 코드 `order_type_code_limit`·`order_type_code_market`, 잔량 전부 `cancel_all_qty_value`, 조회 거래소 `query_venue_code`, 체결가 키 `fills_price_keys`). 방언은 이 기준에서 벗어나는 지점만 정한다(14.4절).
- 요청 읽기: `ctx.args[Req.name] = body[Req.key]`. `Req.switch`가 없는 키가 본문에 없으면 `BAD_REQUEST`(누락). `Req.fixed`가 있으면 값이 같아야 한다(다르면 `BAD_REQUEST`). 선언되지 않은 키는 무시한다.
- `render`(성공): `TrSpec.scalars`의 `F`마다 `result.scalars`에 그 이름이 있으면 `body[F.keys[i]] = 값`(`i`는 0. 체결가 필드만 `dialect.fills_price_key_index`), `TrSpec.extra_top`의 키는 빈 문자열, 목록 TR이면 `body[TrSpec.list_key] = [행…]`(행도 같은 규칙, `TrSpec.rows`). 값이 `str`이 아니면 `wirefmt.fmt_value(F.kind.value, 값, 스타일)` — 스타일은 `CASH`·`HOLDINGS`가 `PADDED`, 나머지가 `PLAIN`이고, 부호 있는 시세 값은 처리기가 `wirefmt.signed`로 미리 문자열을 만든다. 끝에 봉투(`spec.K_RETURN_CODE` = 0, `spec.K_RETURN_MSG` = `result.message`)를 붙인다.
- 응답 헤더: `spec.H_API_ID`(요청 값 되돌림), `spec.H_CONT_YN`(`CONT_YES`·`CONT_NO`), `spec.H_NEXT_KEY`, `spec.H_DATE`, `spec.H_CONTENT_TYPE` = `spec.CONTENT_TYPE_JSON`. 인증 헤더는 `spec.H_AUTHORIZATION`의 값 `f"{spec.AUTH_SCHEME} {토큰}"`.
- `check_spec_bindings()`(`SimKiwoom` 생성 때 한 번): (1) 위 16개 상수와 이 파일·`ws_hub.py`가 쓰는 `spec` 이름이 전부 있다. (2) 모든 `TrSpec`의 `required` 필드에 14.3절의 생산자가 있다. (3) 14.5절의 모든 오류 문구에서 `spec`의 정규식이 넣은 코드·한도·TR id를 그대로 뽑아내고, 접두를 붙인 `spec.PROBE_SYMBOL`(14.3절)에서 `spec.RE_SYMBOL`이 원 코드를 돌려준다. (4) 시뮬레이터 전용 코드가 `spec`의 어떤 코드 집합과도 겹치지 않는다. 하나라도 어긋나면 `SimInternalError`(어느 이름인지 전부 나열). `spec.py`가 바뀌면 시뮬레이터가 조용히 어긋나지 않고 시작에서 멈춘다.

### 14.3 TR별 내용

"생산하는 논리 이름 = 값". `spec`이 선언하지 않은 이름은 보내지 않고, `spec`이 선언했는데 여기 없는 선택 필드는 빈 값으로 보낸다. "왕복 대상"은 클라이언트가 이 응답에서 만들어야 하는 core 모델 필드이며 계약 테스트(`tests/contract/kiwoom/`, W5-01)가 시뮬레이터 상태와 비교한다.

| `SimApi` | 요청 검사 | 응답 | 왕복 대상 |
|---|---|---|---|
| `TOKEN_ISSUE` | 앱 키·시크릿 항목이 있고 비어 있지 않다(아니면 `AUTH_FATAL`. **값은 검사하지 않는다** — `spec.SIM_CREDENTIALS`든 `.env`의 값이든 받는다. 치명적 인증 실패는 결함 `auth_fatal`로 만든다). `token_requires_api_id`면 `spec.H_API_ID` 헤더가 있다(없으면 `BAD_REQUEST`의 헤더-힌트 코드) | `token` = 토큰 값, `expires_at` = `stamp14(expires_at, token_expires_tz)`, `token_type` = `spec.AUTH_SCHEME`. `token_returns_code`가 거짓이면 봉투를 뺀다. 일지 `TOKEN_ISSUED` | `AccessToken.value`, `expires_at` |
| `TOKEN_REVOKE` | 토큰 항목 | 봉투만. `tokens.revoke`, 일지 `TOKEN_REVOKED` | — |
| `QUOTE` | 종목(모르면 `UNKNOWN_SYMBOL`) | `price` = `signed(last, 방향)`, `symbol`, `base_price` = `prev_close`, `change` = 부호 있는 차이, `change_pct` = `rate2`, `volume` = 누적 거래량, `upper_limit`, `lower_limit`. 첫 체결 전에는 `price` = `prev_close`, `volume` = 0 | `Quote.price`, `prev_close`, `change_pct`, `volume` |
| `BOOK` | 종목 | `market.display_book`(6.4절. 언제나 값이 있고 `bid1 < ask1`)의 `ask1`, `ask1_qty`, `bid1`, `bid1_qty`(가격은 `signed`), `book_time`(+ `spec`이 선언한 상위 단계가 있으면 `book_levels`까지) | `BookTop` 전 필드 |
| `MINUTE_BARS` | 종목, 분 단위 항목이 고정값 | 목록(**최신이 먼저**, 페이지 `chart_page_size`): `bar_time` = 봉의 시작 시각, `open`·`high`·`low`·`close` = `signed(값, prev_close 대비 방향)`, `volume` | `Bar(MIN_1)`의 `start_at`, OHLC, `volume` |
| `DAILY_BARS` | 종목, 기준 일자(그 날짜 이하의 봉. 비면 오늘) | 목록(최신이 먼저): `bar_date`, OHLC(부호 없음), `volume`, `turnover_mn` = `million_krw(거래대금)` | `Bar(DAY_1)`, `turnover_krw` |
| `INSTRUMENTS` | 시장 구분: `spec.MARKET_CODE[KOSPI]` → `market == KOSPI`인 전 종목, `MARKET_CODE[KOSDAQ]` → `KOSDAQ`, `spec.MARKET_CODE_ETF` → 종류가 `ETF`·`ETN`인 종목, 그 밖 → 빈 목록 | 목록(코드순, 페이지 `page_size`): `symbol`, `name`(`ETN`이면 `spec.NAME_ETN`을, `spac` 표시면 `NAME_SPAC`을 포함하게 한다), `prev_close`, `audit`·`state`·`warning` = 종목 표시를 `spec`의 어휘표에서 **거꾸로 찾은** 표기(표 아래 주), `listed_on` = 거래일 − 3650일(`new_listing` 표시면 거래일) | `Instrument.symbol`, `name`, `market`, `instrument_class`, `tradable`, `flags`, `prev_close` |
| `BUY` / `SELL` | 거래소 구분 = `_WIRE.order_venue`(아니면 `UNSUPPORTED`), 종목 = 6자리 원 코드, 수량 = 0으로 시작하지 않는 양의 정수 문자열(아니면 `BAD_REQUEST`), 유형 = 지정가·시장가 코드(아니면 `UNSUPPORTED`), 단가: 지정가는 양의 정수 문자열, 시장가는 `dialect.market_price_value`의 모양(14.4절) | `exchange.place`. 성공: `order_no`(+ 선언돼 있으면 거래소 구분 되돌림), 문구 = 그 쪽의 낱말(`spec.WORD_BUY`·`WORD_SELL`)**만** 든 성공 문장(반대쪽 낱말과 `WORD_CANCEL` 등 다른 동작 낱말이 들어가면 클라이언트의 동작 검사가 발화한다). 거부: `SimErr(reject.code.value)`. `faults.orders_swapped(at)`이면 `place`는 요청대로 하고 **문구만 반대쪽 낱말**을 쓴다(10.2절) | `OrderAck.broker_order_no`, `raw_action_text` |
| `CANCEL` | 거래소 구분, 원주문번호(빈 값이면 `BAD_REQUEST`), 종목, 수량 = `_WIRE.cancel_all_qty_value`(잔량 전부) 또는 양의 정수 | `exchange.cancel`. 성공: `order_no`(취소 접수 번호), `orig_order_no`, `canceled_qty`(요청 값 그대로), 문구에 `spec.WORD_CANCEL` | `CancelAck.broker_order_no`, `orig_order_no` |
| `CASH` | 고정 항목 | `deposit` = `deposit_krw`, `orderable` = `orderable_cash_only` = `orderable_krw`, `d2_estimated` = `deposit_krw`, `unsettled_debt` = 0 | `CashBalance` 전 필드 |
| `HOLDINGS` | 고정 항목 | 스칼라 `total_eval`, `total_purchase`. 목록(코드순, 페이지 `page_size`, 수량 > 0): `symbol`(접두 문자를 붙인다. 표 아래 주), `name`, `qty`, `sellable_qty`, `avg_cost` = `purchase_amount_krw // qty`, `eval_price` = `last_price` | `HoldingsSnapshot`, `Holding` 전 필드 |
| `OPEN_ORDERS` | 요청 모양 = `dialect.open_orders_shape`(`spec.OPEN_ALL` + 빈 종목 / `spec.OPEN_BY_SYMBOL` + 종목), 조회 거래소(14.4절) | 목록(주문번호 내림차순, 페이지 `page_size`): `exchange.open_orders()`(외부 주문 포함)의 `order_no`, `orig_order_no`(없음), `symbol`, `qty` = `shown_qty`, `remaining_qty`, `price`(시장가면 `None`), `side_text`(`WORD_BUY`·`WORD_SELL`), `order_time`, `filled_amount` | `BrokerOrder` 전 필드(`filled_qty` = `qty − remaining_qty`) |
| `FILLS` | 조회 거래소 | 목록(체결번호 내림차순, 페이지 `page_size`): `exchange.fills()`의 **체결 건마다 한 행**: `order_no`, `symbol`, `filled_qty` = 그 건의 수량, `fill_price` = 그 건의 가격, `order_qty` = 주문의 `shown_qty`, `remaining_qty` = **그 체결 직후의** 잔량(`shown_qty` − 그 건까지의 누적 체결량. 마지막 건의 값이 지금의 잔량이다. 같은 주문의 행들이 서로 달라져 클라이언트의 페이지 경계 중복 제거에 걸리지 않는다), `side_text`, `fee`·`tax` = 그 건의 값, `orig_order_no`(없음) | 주문번호로 합친 `BrokerFill.cum_filled_qty`, `filled_amount_krw`, `avg_price`, `fee_krw`, `tax_krw` = `SimOrder`의 누적 값 |
| `ORDER_HISTORY` | 일자(`trade_date`가 아니면 빈 목록) | 목록(주문번호순): 그날의 모든 주문 기록(취소 기록·외부 주문·만료 포함): `order_no`, `symbol`(접두 문자를 붙인다), `qty`, `remaining_qty`, `filled_qty`, `price`, `fill_price`, `orig_order_no`, `side_text`, `change_text`(취소 기록이면 `WORD_CANCEL`), `order_time`(`wirefmt.hh_mm_ss` — 클라이언트는 두 시각 표기를 모두 읽어야 한다) | `BrokerOrder`(`is_cancel_or_modify` 포함) |
| `ACCOUNT_IDENTITY` | — | `account_no` = `[account].account_no` | `AccountIdentity.fingerprint` |

종목 표시(`INSTRUMENTS`): 표시 집합은 `flags`에서 `new_listing`·`spac`(표의 `listed_on`·`name`으로 나간다)을 뺀 것이고, `tradable`이 거짓이거나 **조회 시각에** `market.is_halted`면 `TRADING_HALT`를 더한다. `state` = `STATE_FLAGS`에 있는 것 전부(표 순서, `STATE_SEPARATOR`로 잇는다. 없으면 빈 값). `audit` = `AUDIT_FLAGS` 순서로 처음 맞는 것(없으면 `AUDIT_NORMAL`). `warning` = `WARNING_FLAGS`에서 값이 집합에 든 첫 키, 없으면 값이 `None`인 키다(빈 값이 아니라 그 키를 보낸다. 클라이언트는 이 항목을 값 전체로 견준다).

종목 접두 문자: `HOLDINGS`와 `ORDER_HISTORY`의 행은 종목 코드 앞에 종류 한 글자가 붙는다(`broker.md` 3.3절의 표시와 같다). 종목이 `ETN`이면 `spec.SYMBOL_PREFIX_ETN`, 그 밖에는 `spec.SYMBOL_PREFIX_STOCK`이다(유니버스에 ELW는 없다). 15.4절 `ORDER` 프레임의 `symbol` 값도 같은 규칙이다(`ws_hub.py`가 자기 파일에서 한 줄로 만든다). `OPEN_ORDERS`·`FILLS`·시세 TR과 그 밖의 프레임에는 붙이지 않고, 거래소 접미(`SYMBOL_SUFFIX_*`)는 어디에도 붙이지 않는다. 클라이언트가 접두를 떼지 못하면 계약 오류나 첫 대사의 차이로 드러난다. 요청의 종목은 언제나 접두 없는 6자리다(접두가 붙어 오면 모르는 종목이다).

보고되는 쪽: `reported_side(order) = 반대쪽 if faults.orders_swapped(order.accepted_at) else order.side`. 미체결·체결·주문 내역의 `side_text`와 15.4절의 주문 프레임이 이 값을 쓴다(평소에는 `order.side`와 같다).

연속 조회(목록 TR 공통):

1. `paging_first_request = "send_n"`이면 첫 요청에 `H_CONT_YN = CONT_NO`와 빈 `H_NEXT_KEY`가 **있어야** 하고, `"omit"`이면 두 헤더가 **없어야** 한다. 어긋나면 `BAD_REQUEST`.
2. 다음 키는 불투명 문자열 `f"{api.value}-{offset:x}"`다. 풀리지 않거나 다른 TR의 키면 `BAD_REQUEST`.
3. 응답 헤더에 계속 여부와 다음 키(끝이면 빈 값)를 싣는다.
4. 목록은 페이지 요청 때마다 다시 계산한다(페이지 사이에 상태가 바뀌면 행이 밀릴 수 있다. 실제 서버도 같다).

### 14.4 방언 스위치의 처리 위치

통과 조건 (b)("어긋나면 닫힌 실패")를 만들기 위해 **요청 모양에 관한 방언은 양방향으로 엄격하다**(다른 모양은 `BAD_REQUEST`).

| `SimDialect` 필드 | 처리 위치 | 기본일 때 | 방언일 때 |
|---|---|---|---|
| `rc_as_string` | `render`, `error_response`, WS 응답(15절) | 결과 코드가 JSON 숫자 | 문자열 |
| `errors_as_http200` | `error_response` | `RATE_LIMITED`는 HTTP 429 | 모든 오류가 HTTP 200 |
| `token_requires_api_id` | `TOKEN_ISSUE` | 헤더를 보지 않는다(있어도 된다) | 없으면 `BAD_REQUEST` |
| `token_returns_code` | `TOKEN_ISSUE` | 봉투 있음 | 봉투 없음(명명된 방언 없음) |
| `token_expires_tz` | `TOKEN_ISSUE` | 만료 시각을 KST로 표기 | UTC로 표기(실제 만료 순간은 같다) |
| `expired_token_signal` | `error_response(TOKEN_EXPIRED)` | `body_code` | `top_code`·`http_401`(14.5절). 결함 `token_expire`의 `signal`이 방언 값보다 우선 |
| `paging_first_request` | 연속 조회 1번 | 첫 요청에 헤더 필수 | 첫 요청에 헤더 금지 |
| `market_price_value` | `BUY`·`SELL`의 시장가 단가 | 키가 있고 빈 문자열 | 값이 `spec.MARKET_PRICE_LITERALS[이 필드의 값]`과 같아야 한다(기본 `empty`도 같은 표다). 그 값이 `None`이면(`omit`) 키가 없어야 한다 |
| `fills_price_key_index` | `FILLS` | 체결가를 첫 번째 키로 | 두 번째 키로(첫 번째 키는 응답에 없다) |
| `open_orders_shape` | `OPEN_ORDERS` | 전 종목 모양만 | 종목별 모양만(그 종목 행만 돌려준다) |
| `query_venue` | `OPEN_ORDERS`·`FILLS`의 조회 거래소 | 비어 있지 않은 값은 다 받는다 | `_WIRE.query_venue_code`(통합 값)를 `BAD_REQUEST`로 거부 |
| `ws_account_item` | 15.3절 등록 | 계좌 실시간의 종목 항목 = `spec.WS_ACCOUNT_ITEMS["empty_list"]` | `…["blank_string"]` |
| `ws_fill_qty_field` | 15.4절 주문체결 프레임 | 이번-체결량 항목(`unit_exec_qty`) 있음 | 항목 자체가 없다. 누적 체결량 항목(`exec_qty`)은 그대로라 클라이언트의 체결량 힌트가 누적 값이 된다 — 기록은 "주문 수량 − 미체결"의 증가로만 해야 한다 |
| `quota_profile` | `SimKiwoom` 조립(8절) | 차선별 한도 | 모든 TR 1건 |

### 14.5 오류 응답 (`error_response`)

HTTP 상태: `RATE_LIMITED`는 `spec.HTTP_TOO_MANY`(`errors_as_http200`이나 결함의 `http200`이면 200), `TOKEN_EXPIRED`는 신호가 `http_401`일 때 `spec.HTTP_UNAUTHORIZED`, `INTERNAL`은 500, 나머지는 200. 본문은 봉투뿐이고(업무 필드 없음) 연속 조회 헤더가 없다. 재시도 시각 헤더도 없다.

| `SimErr` | 코드의 출처(집합이면 `sorted(…)[0]`) | 싣는 모양 |
|---|---|---|
| `TOKEN_EXPIRED` | `spec.REAUTH_CODES` | `body_code`: 결과 코드 `SIM_RC_ERROR` + 문구 안 게이트웨이 코드. `top_code`: 결과 코드가 그 네 자리 수, 문구에는 코드 없음. `http_401`: HTTP 401 + 결과 코드 `SIM_RC_ERROR`, 문구에 코드 없음 |
| `AUTH_FATAL` | `sorted(spec.FATAL_AUTH_CODES)[code_index]` | 게이트웨이 코드 |
| `RATE_LIMITED` | `spec.RATE_CODES − spec.RATE_GLOBAL_CODES` | 게이트웨이 코드 + 한도·TR id 문구 |
| `BUSY` | `spec.BUSY_CODES` | 게이트웨이 코드 |
| `BAD_REQUEST` | 키 누락: `spec.MISSING_INPUT_CODES`. 발급에 TR id 헤더 없음: `spec.AUTH_HEADER_HINT_CODES`. 그 밖: `spec.CLIENT_BUG_CODES`에서 앞의 둘과 `UNSUPPORTED_CODES`를 뺀 것 | 게이트웨이 코드 |
| `UNKNOWN_API` | `BAD_REQUEST`의 "그 밖"과 같다 | 게이트웨이 코드 |
| `UNSUPPORTED` | `spec.UNSUPPORTED_CODES − spec.CLIENT_BUG_CODES` | 게이트웨이 코드 |
| `UNKNOWN_SYMBOL`, `HALTED` | `spec.SYMBOL_REJECT_CODES` | 숫자 네 자리면 게이트웨이 코드, 아니면 업무 코드 |
| `MARKET_CLOSED`, `BAD_QTY`, `OFF_TICK`, `OUT_OF_BAND`, `NO_CASH`, `NO_QTY`, `CANCEL_NOT_FOUND`, `CANCEL_NOTHING_LEFT` | `SIM_REJECT_CODES[err]`(시뮬레이터 전용) | 업무 코드 |
| `WS_LOGIN_FAILED`, `WS_REG_PACING`, `WS_REG_LIMIT`, `WS_BAD_REQUEST` | `SIM_WS_CODES[err]`(시뮬레이터 전용) | WS 응답 문구 안 코드 |

- "게이트웨이 코드" = 문구에서 `spec.RE_GATEWAY_CODE`가 뽑는 모양, "업무 코드" = `spec.RE_BUSINESS_CODE`가 뽑는 모양, WS는 `spec.RE_WS_CODE`. 유량 문구는 `spec.RE_QUOTA_N`·`RE_QUOTA_API`가 한도(`QuotaVerdict.limit`)와 TR id를 뽑을 수 있어야 한다. 문구 틀은 이 파일의 모듈 상수 넷(`_FMT_GATEWAY`, `_FMT_BUSINESS`, `_FMT_QUOTA`, `_FMT_WS`)이고 `check_spec_bindings()`가 정규식과 맞는지 확인한다.
- `SIM_RC_ERROR`: 0이 아니고 1000 미만인 정수 상수(값에 뜻이 없다. 클라이언트는 0인지와 네 자리인지만 본다).
- `SIM_REJECT_CODES`·`SIM_WS_CODES`: **시뮬레이터의 발명**이다(실제 키움 코드가 아니다). `spec`의 정규식에 맞는 모양으로 구현자가 정하고 `docs/modules/W3-02.md`에 적는다. 클라이언트는 표에 없는 코드를 일반 거부로 다뤄야 하며 그것이 시험 대상이다. 다른 패키지와 테스트는 값을 리터럴로 쓰지 않고 `reject_code_of(err)`로 얻는다.

## 15. `sim/ws_hub.py` (W3-03) — WS 세션과 푸시

### 15.1 공개 API

```python
class HubHost(Protocol):                 # SimKiwoom이 만족한다
    def now(self) -> datetime: ...;  def monotonic(self) -> float: ...
    def call_after(self, delay_ms: int, action: Callable[[], None], *, label: str) -> None: ...
    def token_error(self, token: str) -> SimErr | None: ...
    def token_key(self, token: str) -> str | None: ...
    def error_reply(self, err: SimErr) -> tuple[int, str]: ...      # (0이 아닌 결과 코드, 문구)

class FrameType(StrEnum):   ORDER = "order"; BALANCE = "balance"; TICK = "tick"; BOOK = "book"; SESSION = "session"; VI = "vi"
class SimWsState(StrEnum):  CONNECTED = "connected"; LIVE = "live"; CLOSED = "closed"

class WsHub:                             # sim.core.HubPort 구현
    def __init__(self, host: HubHost, *, config: SimConfig, dialect: SimDialect, market: Market,
                 faults: FaultPlan, journal: Journal, account_no: str) -> None: ...
    # HubPort의 메서드 전부 +
    def live_sessions(self) -> int: ...
class WsSession: ...                     # journal.WsBackendSession 구현(허브가 만든다)
```

와이어 이름은 전부 `spec`에서 온다: 메시지 종류 `K_TRNM`과 `WS_LOGIN`·`WS_PING`·`WS_REG`·`WS_REMOVE`·`WS_REAL`·`WS_SYSTEM`, 키 `K_TOKEN`·`K_GRP_NO`·`K_REFRESH`·`REFRESH_KEEP`·`K_DATA`·`K_ITEM`·`K_TYPE`·`K_VALUES`·`K_CODE`·`K_MESSAGE`, 실시간 타입 `RT_ORDER`·`RT_BALANCE`·`RT_TICK`·`RT_BOOK`·`RT_SESSION`·`RT_VI`(순서대로 `FrameType`의 멤버), FID 표 `FID_ORDER`·`FID_BALANCE`·`FID_TICK`·`FID_BOOK`·`FID_SESSION`·`FID_VI`(논리 이름 → FID). 응답 프레임의 결과 코드·문구 키는 REST 봉투와 같다. 오류 응답의 결과 코드와 문구는 `host.error_reply(err)`로 얻는다(표는 14.5절이고 W3-02 소유다. 같은 웨이브이므로 `ws_hub.py`는 `rest_handlers`를 import하지 않는다).

### 15.2 세션 상태표

PING 주기, 끊는 순서, 등록 간격 문턱, WS 오류 코드는 **시뮬레이터의 발명**이다(실제 값은 미확정). 클라이언트는 이 숫자에 기대지 않고 아키텍처 8.4절의 자기 규칙(워치독, 제어 프레임 간격)을 따른다.

| 상태 | 입력 | 조건 | 동작 | 다음 |
|---|---|---|---|---|
| — | `connect(conn_id)` | `faults.ws_connect(now)` | 일지 `WS_REFUSED`, `TransportFault` 반환 | — |
| — | `connect(conn_id)` | 그 밖 | 세션 생성, 일지 `WS_OPEN`, `ws_login_timeout_s` 뒤 점검 예약 | `CONNECTED` |
| `CONNECTED` | LOGIN 메시지 | `token_error`가 `None`이고 `faults.ws_login`이 거짓 | 성공 응답. 같은 `token_key`의 `LIVE` 세션이 있으면 그 세션에 공지 프레임을 보내고 닫는다(감사 E3). PING 예약. 일지 `WS_LOGIN(ok=True)` | `LIVE` |
| `CONNECTED` | LOGIN 메시지 | 토큰 무효 또는 결함 | `WS_LOGIN_FAILED` 응답 뒤 정상 종료(1000). 일지 `WS_LOGIN(ok=False)` | `CLOSED` |
| `CONNECTED` | 등록·해지 메시지 | — | `WS_BAD_REQUEST` 응답, 일지 `WS_REG(before_login=True)`. 연결은 유지 | `CONNECTED` |
| `CONNECTED` | 시간 초과 | LOGIN 없음 | 정상 종료(1008) | `CLOSED` |
| `LIVE` | 등록 메시지 | 15.3절 통과 | 등록 적용, 성공 응답 | `LIVE` |
| `LIVE` | 등록 메시지 | 간격·상한·모양 위반 또는 `faults.ws_reg` | 오류 응답(`WS_REG_PACING`·`WS_REG_LIMIT`·`WS_BAD_REQUEST`), **적용하지 않는다** | `LIVE` |
| `LIVE` | 해지 메시지 | — | 해당 등록 제거(없는 것은 무시), 성공 응답 | `LIVE` |
| `LIVE` | PING과 글자 그대로 같은 텍스트 | — | 일지 `WS_ECHO(exact=True)`, 되돌림 시각 갱신 | `LIVE` |
| `LIVE` | PING 종류인데 텍스트가 다름 | — | 일지 `WS_ECHO(exact=False)`(되돌림으로 치지 않는다) | `LIVE` |
| `LIVE` | PING 시각 | `faults.ws_ping_suppressed`·`ws_silent`가 아님 | PING 프레임 송신(매번 같은 텍스트), 일지 `WS_PING`, 다음 PING 예약 | `LIVE` |
| `LIVE` | PING 시각 | 마지막 정확한 되돌림(없으면 LOGIN)에서 `ws_ping_grace_s` 초과 | 종료 프레임 없이 끊는다. 일지 `WS_CLOSE(by="server", clean=False)` | `CLOSED` |
| `LIVE`·`CONNECTED` | JSON이 아닌 텍스트, 모르는 메시지 종류 | — | 일지 `NOTE`, 무시(응답 없음) | 그대로 |
| 어느 상태든 | `client_closed` | — | 등록 삭제, 일지 `WS_CLOSE(by="client")` | `CLOSED` |
| `LIVE` | 시각형 결함 | `ws_close` / `ws_abort` / `ws_kick` | 종료 프레임으로 닫기 / 프레임 없이 끊기 / 공지 프레임 뒤 닫기. 일지 `WS_CLOSE(by="fault")` | `CLOSED` |
| `LIVE` | 송신 큐가 가득 참 | `ws_out_queue_max` | 프레임 없이 끊는다. 일지 `NOTE("ws_overflow")` | `CLOSED` |

세션이 닫히면 `next_frame()`은 큐에 남은 프레임을 다 준 뒤 `WsClosed(code, reason, clean=…)`을 올린다(프레임 없이 끊는 경우는 남은 프레임을 버리고 즉시). 끊긴 동안의 푸시는 어디에도 쌓이지 않는다 — 재연결한 클라이언트는 REST로 보충해야 한다(F15, F17). 프레임 모양: 응답 = 메시지 종류 + 결과 코드 + 문구(그룹·종목을 되돌려 주지 않는다), 공지 = `WS_SYSTEM` + `K_CODE` + `K_MESSAGE`, PING = `WS_PING` 종류만 든 객체.

### 15.3 등록 처리

1. 메시지에서 그룹 번호(`K_GRP_NO`), 유지 여부(`K_REFRESH`), 묶음 목록(`K_DATA`의 원소마다 `K_ITEM` 목록 × `K_TYPE` 목록)을 읽는다. 타입 코드를 `FrameType`으로 바꾼다. 모르는 타입이면 `WS_BAD_REQUEST`.
2. 종목 항목의 모양: `ORDER`·`BALANCE`는 `spec.WS_ACCOUNT_ITEMS[dialect.ws_account_item]`과 같아야 한다(다르면 `WS_BAD_REQUEST`). `SESSION`은 항목을 검사하지 않는다(계좌 묶음에 함께 오기도 하고 `spec.WS_SESSION_ITEMS`로 따로 오기도 한다). `TICK`·`BOOK`·`VI`는 유니버스에 있는 6자리 코드여야 한다(모르는 코드가 하나라도 있으면 `WS_BAD_REQUEST`).
3. 간격: 이 세션의 직전 제어 메시지(등록·해지)로부터 `gap_ms < ws_reg_min_gap_ms`면 `WS_REG_PACING`.
4. 상한: 적용 뒤 이 세션의 등록 종목 수(서로 다른 코드)가 `ws_max_symbols`를 넘으면 `WS_REG_LIMIT`.
5. 적용: 유지 값이 `spec.REFRESH_KEEP`이면 그룹에 더하고, 아니면(키가 없을 때 포함) **그 그룹의** 기존 등록을 지운 뒤 더한다.
6. 응답, 일지 `WS_REG`.

### 15.4 실시간 프레임

프레임 = `WS_REAL` 종류 + `K_DATA` 배열. 항목 = `K_TYPE`(타입 코드) + `K_ITEM`(종목. 계좌·장운영은 빈 값) + `K_VALUES`(FID → 문자열). 아래는 "FID 표의 논리 이름 = 값"이다. `spec`의 표에 없는 이름은 보내지 않고, 표에 있는데 아래에 없는 이름은 빈 값으로 보낸다.

| `FrameType` | 언제 | 값 | 왕복 대상 |
|---|---|---|---|
| `TICK` | `push_market`의 체결마다, 그 종목을 등록한 세션에 | `price` = `signed(가격, prev_close 대비 방향)`, `time` = 체결 시각, `change_pct` = `rate2`, `cum_volume` | `Quote.price`, `change_pct`, `volume`, `at` |
| `BOOK` | `TICK`과 같은 때, 그 바로 뒤에. **직전과 값이 같아도 보낸다**. `market.book(symbol, at)`이 `None`일 때(VI·정지·종가 단일가)만 없다 | `ask1`, `bid1`(`signed`), `ask1_qty`, `bid1_qty`, `time` = 그 틱의 시각(+ 선언된 상위 단계) | `BookTop` |
| `SESSION` | 단계 전환 넷(`OPENING_AUCTION`, `CONTINUOUS`, `CLOSING_AUCTION`, `POST_CLOSE` 진입) | `code` = `spec.SESSION_CODE_PHASE`에서 그 단계로 가는 첫 코드, `time` | `SessionEvent.phase`, `code`, `exchange_time` |
| `VI` | VI 시작, 해제(`release_frame`이 거짓이면 해제는 보내지 않는다) | `symbol`, `time` = 사건 시각, `release_time` = 시작 프레임은 해제 **예정** 시각(`start_at + duration_s`. 실제 해제는 무작위 연장과 격자 올림만큼 늦다), 해제 프레임은 그 시각 자신, `kind` = 빈 값(발동·해제를 구분하는 값은 `spec.py`에 이름이 없다. 21절) | `ViEvent.symbol`, `release_at`(클라이언트는 발동·해제를 구분하지 못한다: 두 프레임 모두 "`release_at`까지 보류"로 읽힌다) |
| `ORDER` | `OrderAccepted` / `OrderFilled` / `OrderCanceled` | 아래 표 | `OrderEvent` |
| `BALANCE` | `BalanceChanged` | `account`, `symbol`, `qty`, `sellable_qty`, `avg_cost` = `purchase_amount_krw // qty`(수량 0이면 0) | `BalanceEvent.qty`, `sellable_qty`, `avg_cost` |

주문 프레임(`FID_ORDER`):

| 논리 이름 | 접수 | 체결 | 취소 확인 |
|---|---|---|---|
| `order_no` / `orig_order_no` | 주문번호 / 없음 | 같음 | 취소 기록의 번호 / 원주문번호 |
| `account`, `symbol`, `time` | 계좌번호, 종목(접두 문자를 붙인다. 14.3절), 사건 시각 | 같음 | 같음 |
| `side_code` | `reported_side`(14.3절)의 `spec.WS_SIDE_BUY`·`WS_SIDE_SELL` | 같음 | 원주문의 것 |
| `kind_text` | 그 쪽의 낱말(`WORD_BUY`·`WORD_SELL`) | 같음 | 쪽 낱말 + `WORD_CANCEL` |
| `status_text` | "접수"를 뜻하는 문구(`spec.WS_STATUS_FILLED`를 포함하지 않는다) | `WS_STATUS_FILLED` | "확인"을 뜻하는 문구(포함하지 않는다) |
| `order_qty` / `order_price` | 주문 수량 / 지정가(시장가는 0) | `shown_qty`(7.2절) / 같음 | 실제 취소 수량 / 원주문 가격 |
| `remaining_qty` | 주문 수량 | 체결 뒤 잔량 | 0 |
| `exec_no`, `exec_price` | 빈 값 | 체결번호, 체결가 | 빈 값 |
| `exec_qty` / `unit_exec_qty` | 빈 값 | 주문 누적 체결량 / 이번 체결량(`ws_fill_qty_field`가 거짓이면 `unit_exec_qty` 항목을 뺀다) | 빈 값 |
| `fee`, `tax` | 빈 값 | 주문 누적 | 빈 값 |
| `reject_reason` | `spec.WS_REJECT_NONE`의 첫 값 | 같음 | 같음 |

보내는 순서와 묶기:

1. `push_market`은 세션마다 종목 코드순으로 `TICK` 항목, 이어서 그 종목의 `BOOK` 항목을 모은다(그 세션이 등록한 타입만). 항목마다 `faults.ws_push(frame=…, symbol=…)`를 먼저 적용한다(버림·중복·지연). 남은 항목을 `ws_frame_batch_max`개씩 한 프레임으로 묶는다(클라이언트는 배열을 순회해야 한다).
2. `ORDER`·`BALANCE`·`SESSION`·`VI`는 항목 하나짜리 프레임으로, 사건이 온 순서대로 보낸다. 계좌 프레임은 그 타입을 등록한 모든 `LIVE` 세션에 간다(계좌는 하나다).
3. `push_delay`된 프레임은 `host.call_after`로 나중에 큐에 넣는다. `ws_silent` 창에서는 큐에 넣지 않고 버린다.
4. 일지: `ORDER`·`BALANCE`·`SESSION`·`VI`는 `WS_PUSH` 행, `TICK`·`BOOK`은 계수기(`push_tick`, `push_book`)만.

외부 주문(`external=True`)의 사건도 같은 프레임으로 나간다(클라이언트가 모르는 주문번호의 프레임 — F19).

**시세·호가의 주기(보장)**: 연속 매매 구간에 등록된 종목은 `tick_interval_s`(기본 5초)마다 `TICK`과 `BOOK`을 한 번씩 함께 받는다. 그러므로 등록 뒤 첫 틱을 받고 나면 클라이언트가 가진 시세와 호가의 나이(받은 시각 기준)는 어느 순간에도 `tick_interval_s`를 넘지 않는다(등록할 때 현재 값을 따로 보내지는 않는다. 가속 시계에서는 이벤트 루프의 지연이 배속만큼 커져 조금 넘을 수 있다). 예외는 넷이다: VI·정지 창(체결도 호가도 없다), 거래량이 0인 틱(기본 유니버스에는 없다. 18.1절의 테스트가 지킨다), 결함 창(`feed_freeze`, `ws_silent`, `push_drop`, `push_delay`), 연결이 없는 동안. 누가 여기에 기대는지는 21절 A-13에 있다.

비용(실측, CPU 시간. 서버의 호가 계산·직렬화 + 클라이언트의 해석·모델 생성): 호가를 값이 바뀔 때만 보낼 때보다 하루에 감시 14종목(`quiet_day`)이 약 0.7초, 44종목(`demo_day`)이 약 3초 더 든다(호가 항목은 각각 약 1만 → 6만 4천, 4만 4천 → 20만 개). 가상 하루의 실제 시간 상한(`testing.md`의 `DAYRUN_MAX_WALL_S`) 안에서 감당한다.

## 16. 번들 시나리오 (`sim/scenarios/*.toml`)

W3-03이 17개, W5-05가 `demo_day.toml` 하나를 쓴다. 이름과 담을 내용은 `testing.md` 9.2절이 정했고, 이 절은 그것을 4.1절 스키마의 **행으로** 확정한다. 표의 한 행은 TOML의 `[[표]]` 블록 하나이고 열 이름이 키다(적지 않은 키는 기본값). 예:

```toml
[scenario]
name = "ws_outage"
title_ko = "실시간 끊김 90초"
extends = "quiet_day"

[[fault]]
id = "w_abort"
kind = "ws_abort"
at = "11:00:00"
```

### 16.1 목록

"조회 TR 전부"는 `api = ["quote", "book", "minute_bars", "daily_bars", "instruments", "cash", "holdings", "open_orders", "fills", "order_history", "account_identity"]`, "시세 TR"은 그 앞의 다섯이다. `id`는 표의 것을 그대로 쓴다(테스트가 `sim.faults.fired(id)`로 단언한다).

| 파일(= `name`) | `extends` | 더하는 행 | 쓰는 곳(`testing.md`) |
|---|---|---|---|
| `quiet_day` | — | 16.2절 | S07~S10, S12, S15(a), S19 |
| `normal_day` | `quiet_day` | 16.3절 | S01, S16, 이틀째, 완료 기준(`sim day`) |
| `rate_storm` | `quiet_day` | `[[fault]]` `id="storm"`, `kind="rate_limit"`, `api=`조회 TR 전부, `at="10:00:00"`, `until="10:05:00"`, `times=0`, `probability_pct=50` | S02 |
| `ws_outage` | `quiet_day` | `[[fault]]` `id="w_abort"`, `kind="ws_abort"`, `at="11:00:00"` · `[[fault]]` `id="w_refuse"`, `kind="ws_refuse_connect"`, `at="11:00:00"`, `until="11:01:30"` · `[[path]]` `id="t_jump"`, `symbol="$target"`, `kind="jump"`, `at="11:00:30"`, `pct=-6` | S03 |
| `order_timeout` | `quiet_day` | `[[fault]]` `id="o_drop"`, `kind="drop_response"`, `api=["buy"]`, `symbol="$target"`, `nth=1` | S04 |
| `partial_fill_cancel` | `quiet_day` | `[[fill_script]]` `id="pf"`, `symbol="$target"`, `side="BUY"`, `nth=1`, `steps=[{after_s=2, pct=40}]`, `then="stall"` | S05 |
| `reconcile_mismatch` | `quiet_day` | `[[external]]` `id="x_t"`, `at="10:07:30"`, `kind="holding"`, `symbol="$target"`, `delta_pct=-50`, `push=false` | S06(a) |
| `reconcile_mismatch_two` | `reconcile_mismatch` | `[[external]]` `id="x_o"`, 위와 같고 `symbol="$other"` | S06(b) |
| `daily_loss_halt` | `quiet_day` | `[[path]]` `id="t_jump"`, `symbol="$target"`, `kind="jump"`, `at="10:30:00"`, `pct=-6` | S11 |
| `token_expiry` | `quiet_day` | `[[fault]]` `id="tok"`, `kind="token_expire"`, `at="10:00:00"`, `repeat_after_issue_s=60` | S13(a) |
| `token_fatal` | `quiet_day` | `[[fault]]` `id="fatal"`, `kind="auth_fatal"`, `api=`조회 TR 전부, `at="10:00:00"`, `times=1` | S13(b) |
| `vi_and_halt` | `quiet_day` | `[[path]]` `id="t_vi"`, `symbol="$target"`, `kind="vi"`, `at="10:30:00"`, `duration_s=120`, `pct=-6` · `[[path]]` `id="o_vi"`, `symbol="$other"`, `kind="vi"`, `at="10:39:50"`, `duration_s=120` · `[[path]]` `id="x_halt"`, `symbol="$third"`, `kind="halt"`, `at="11:00:00"`, `until="11:30:00"` | S14 |
| `reject_matrix` | `quiet_day` | `[[fault]]` 다섯: `id="rj1"`~`"rj5"`, `kind="reject"`, `api=["buy"]`, `symbol="$target"`, `nth=1`~`5`, `err=` 차례로 `"off_tick"`, `"out_of_band"`, `"no_cash"`, `"bad_qty"`, `"market_closed"` | S15(b) |
| `stop_between_cycles` | `quiet_day` | `[[fill_script]]` `partial_fill_cancel`의 것과 같다(`id="pf"`) · `[[path]]` `id="t_jump"`, `symbol="$target"`, `kind="jump"`, `at="10:01:00"`, `pct=-6` | S17 |
| `shutdown_during_order` | `quiet_day` | `[[fault]]` `id="s_delay"`, `kind="delay"`, `api=["buy"]`, `symbol="$target"`, `nth=1`, `ms=20000` | S18 |
| `fee_calibration` | `quiet_day` | `[account]` `fee_rate = "0.0030"` | S20 |
| `orders_swapped` | `quiet_day` | `[[fault]]` `id="swap"`, `kind="orders_swapped"`(창 없음 = 하루 종일) | 계약 테스트(`testing.md` 8.1절) |
| `demo_day`(W5-05) | `normal_day` | 16.4절 | 시연(아키텍처 7.8절 10번, 15절 `demo` 프로필) |

행별 근거:

- `rate_storm`은 전면 거부가 아니라 **둘에 하나**다(`fault:storm` 흐름으로 결정적). 클라이언트의 조회는 유량 거부에서 3시도까지 재시도하므로(`broker.md`) 대부분의 조회가 늦게나마 성공해 사이클이 굴러가고, 그동안 주문 차선은 거부를 받지 않는다(S02의 "주문 차선 우선"). 전면 폭주가 필요한 테스트는 실행 중에 `sim.faults.add(…)`로 `probability_pct=100` 규칙을 더한다. 결함이 만든 거부는 유량 창의 거부가 아니므로 감사 E1에 잡히지 않는다(11.3절).
- `ws_outage`: 11:00:30의 `jump`는 연결이 끊긴 동안 일어난다 — 그 틱은 어느 세션에도 가지 않으므로 trader는 REST 시세로만 볼 수 있다(F15의 폴링 경로). 재연결 거부는 정확히 90초다.
- `token_expiry`: 10:00:00에 전부 만료 → 첫 재발급 → 그 60초 뒤 다시 전부 만료. 둘째 재발급은 감사 E4(`token_min_issue_interval_s` = 600) 때문에 첫 재발급 600초 뒤여야 "깨끗함"이다.
- `vi_and_halt`: 대본 VI는 정확히 120초다(6.3절). `$target`의 −6%는 VI 시작 때 기준선에 들어가고 해제 단일가(10:32:00)에서 처음 체결로 보인다. `$third`의 정지는 실시간 프레임이 없다(6.3절 4번, 21절 A-08).
- `reject_matrix`: 다섯 규칙이 모두 `$target`의 매수 요청마다 `seen`을 올리므로(10.1절) k번째 요청에서 k번째 규칙만 발동한다. 다섯 `SimErr`의 와이어 코드는 서로 다르다(14.5절, 18.4절 `test_sim_codes_distinct`).
- `partial_fill_cancel`·`stop_between_cycles`: 체결 대본이 붙은 주문은 모형 매칭을 건너뛰므로 40% 뒤에는 취소될 때까지 체결이 없다. `jump`는 격자 위의 시각(10:01:00)이라 그 순간의 틱에 정확히 실린다.
- `reconcile_mismatch`: 보유만 조용히 줄인다(7.7절: 주문·체결 기록 없음, 프레임 없음, 예수금 그대로). trader가 볼 수 있는 것은 다음 보유 조회뿐이다.
- `fee_calibration`: 시드의 `sim` 수수료율(0.0035, `storage.md` 4.5절)과 다르게 0.0030으로 매긴다. 세율은 그대로다.

### 16.2 공통 규칙과 기반 시나리오 `quiet_day`

규칙:

1. 모든 번들 파일은 `quiet_day`에서 파생한다(깊이 2 이하). 파생 파일은 16.1절의 행만 더하고 `[scenario]`의 `name`·`title_ko`·`extends`를 적는다.
2. 번들 파일에 **없는 것**: `[account].cash_krw`(테스트·환경이 `SIM_INITIAL_CASH_KRW`로 정한다), `[session]`(날짜가 정한다), `[universe]`, trader 설정, `[[llm]]`, `[[operator]]`.
3. 역할 종목(`$target`, `$other`, `$third`, `$near_limit`)과 국면 대용 ETF는 `noise_pct = 0`, `beta_pct = 0`이다. 가격이 seed와 무관하게 대본(갭 + `ramp`)만 따르므로 테스트가 시각과 가격을 정확히 기대할 수 있다. seed는 거래량 잡음과 나머지 종목에만 작용한다.
4. 역할 종목의 `prev_close`·`adv_krw`는 `[[instrument]]`로 **명시**한다(시드 순서나 프로파일 표가 바뀌어도 아래 검산이 유지된다).
5. `[sim] universe_max = 10`: 시드의 앞 10행(전부 끝자리 0인 주식. 21절 A-03) + 국면 대용 2 + 시뮬 전용 2. 후보 수가 `AGENT_SHORTLIST_SIZE`(12)를 넘지 않아 순위 컷이 역할 종목을 밀어내지 않는다.
6. 늦은 개장일(`D_LATE_OPEN`)에는 모든 경로 시각이 한 시간 밀린다(6.2절 3번). 결함·외부 변화·체결 대본·운영자 행동·LLM 대본의 시각은 밀리지 않는다. 휴장일에는 체결도 프레임도 없고 주문은 `MARKET_CLOSED`다.

`quiet_day`의 내용(`[scenario] name = "quiet_day"`, `title_ko = "조용한 날"`, `[sim] universe_max = 10`, `[roles]`는 기본값이라 적지 않는다):

| `[[instrument]]` `symbol` | `prev_close` | `adv_krw` | `history` | `noise_pct` | `beta_pct` |
|---|---|---|---|---|---|
| `$target` | 152000 | 60000000000 | `pullback_base` | 0 | 0 |
| `$other` | 71500 | 300000000000 | `pullback_base` | 0 | 0 |
| `$third` | 38050 | 25000000000 | `pullback_base` | 0 | 0 |
| `$near_limit` | 12480 | 12000000000 | `flat` | 0 | 0 |
| `@P1`, `@P2` (각각 한 행) | (프로파일 값) | (프로파일 값) | `uptrend` | 0 | 0 |

| `[[path]]` `id` | `symbol` | `kind` | `at` | `over_s` | `pct` |
|---|---|---|---|---|---|
| `t_gap` / `o_gap` / `x_gap` | `$target` / `$other` / `$third` | `gap` | | | 0.3 |
| `t_r1` / `o_r1` / `x_r1` | 같은 순서 | `ramp` | `09:00:00` | 600 | 0.6 |
| `t_r2` / `o_r2` / `x_r2` | 같은 순서 | `ramp` | `09:10:00` | 22200 | 0.6 |
| `n_gap` | `$near_limit` | `gap` | | | 22 |
| `p1_gap` / `p2_gap` | `@P1` / `@P2` | `gap` | | | 0.4 |
| `p1_r1` / `p2_r1` | `@P1` / `@P2` | `ramp` | `09:00:00` | 22800 | 0.3 |

이 내용이 보장하는 것(피처 식은 `agent.md` 5.2·5.4절. 거래량 seed 40개로 검산. 18.5절의 테스트가 기본 seed로 다시 확인한다):

| 성질 | 값 | 쓰임 |
|---|---|---|
| 역할 3종목의 일봉 지표 | RSI(14) 49.1(당일 봉을 넣어 읽으면 55~56), ATR(14) 1.9~2.1%, 20일 평균 1.004·P > 60일 평균 0.994·P, 20일 고가 1.030·P | 후보 자격의 `pull` 조건을 09:10부터 충족(`testing.md` 9.2절의 "후보에 들 만큼") |
| 09:10~15:20의 `vwap_pct` 최저 | +0.10% 이상(언제나 양수) | 같은 조건의 VWAP 항 |
| 09:10 가격 대비 최대 이탈 | 0.69% 이하 | "적지 않은 구간은 진입가의 ±1% 안" |
| 장중 최고가 | 1.016·P 미만 → `brk20_pct < 0` | 규칙 모델이 진입하지 않는다(S12의 진입 0건) |
| `rvol` 범위 | 1.01~1.28(< 1.5) | 위와 같다. 거래량 배수가 없는 종목은 규칙 모델의 거래량 조건에 닿지 않는다 |
| 가격이 줄지 않는다(단조) | — | 매수 호가에 건 대기 주문이 체결되지 않는다(6.4절. S10·S17의 대기 주문) |
| `$near_limit` | 시가 15,230원으로 종일 고정, 상한가 16,220원 → 상한가까지 6.50% | S15(a) |
| 국면 대용 ETF | +0.4%에서 +0.7%로 단조 상승, 일봉은 상승 추세 | 국면이 `risk_off`가 되지 않는다 |

나머지 여섯 주식은 기본값(`history = "random"`, 잡음 100%)이다. 화면에 움직임을 주기 위한 것이고 테스트는 역할 종목만 쓴다.

### 16.3 `normal_day`

`quiet_day`에 다음을 더한다(같은 `id`의 행은 대체된다. `t_gap`은 물려받는다).

| 표 | 내용 |
|---|---|
| `[scenario]` | `name = "normal_day"`, `title_ko = "평범한 날(돌파 1건)"`, `extends = "quiet_day"` |
| `[[instrument]]` | `symbol = "$target"`, `history = "breakout_base"` |
| `[[path]]` `t_r1` | `symbol = "$target"`, `kind = "ramp"`, `at = "09:20:00"`, `over_s = 1800`, `pct = 2.0`, `volume_mult = 4` |
| `[[path]]` `t_r2` | `symbol = "$target"`, `kind = "ramp"`, `at = "10:40:00"`, `over_s = 3000`, `pct = 6.5`, `volume_mult = 2` |
| `[[path]]` `t_r3` | `symbol = "$target"`, `kind = "ramp"`, `at = "11:40:00"`, `over_s = 3000`, `pct = -4.0` |

`$target`의 하루(P = 152,000, 20일 고가 152,700, 일봉 ATR 1.76% → 규칙 모델의 손절 2.64%·익절 5.28%. 가격 경로는 seed와 무관):

| 시각 | 가격 / P | `brk20_pct` | `rvol` | 뜻 |
|---|---|---|---|---|
| 09:00~09:20 | 1.0033 | −0.13 | 1.07 | 20일 고가 아래. 후보 아님 |
| 09:25 | 1.0066 | +0.20 | 1.57 | 조건 경계 |
| 09:30 | 1.0099 | +0.52 | 1.87 | 규칙 모델의 진입 조건(R1~R8)을 모두 충족 → **09:30 사이클에 진입** |
| 09:50~10:40 | 1.0230 | +1.83 | 2.47 → 2.03 | 횡보(15분 수익률 0, 손절가에 닿지 않는다) |
| 10:50 | 1.0362 | +3.14 | 2.03 | 돌파 폭이 상한(3.0)을 넘어 이후 새 진입은 없다 |
| 11:10:50 | 1.0632 | | | 익절가(진입가 153,500 × 1.0528 = 161,605원) 도달 → 보호 청산(`take_profit`) |
| 11:30 | 1.0895 | | | 고점(등락률 +8.95%) |
| 12:30~15:20 | 1.0461 | +4.13 | | 되돌림 뒤 고정 |

진입이 09:40~10:40 사이클로 밀려도 익절가는 11:21:05까지 닿는다(가장 늦은 경우: 155,500원 진입 → 163,710원). 그러므로 기본 설정의 규칙 모델에서 왕복 1건 이상, `risk.protective_exit` 1건 이상이다(S01, `DAY_MIN_ROUND_TRIPS`). 같은 종목 재진입은 trader의 기본 한도(종목당 하루 왕복 1회)가 막는다.

### 16.4 `demo_day` (W5-05)

`normal_day`의 돌파·익절 이야기에 **손절 이야기 하나와 스스로 복구되는 결함 넷**을 더한다. 화면에 보일 것: 왕복 2건(익절 1, 손절 1), 결과 미확정 주문의 해소, 유량 거부, VI, 실시간 재연결.

| 표 | 내용 |
|---|---|
| `[scenario]` | `name = "demo_day"`, `title_ko = "시연용 하루"`, `extends = "normal_day"` |
| `[sim]` | `universe_max = 40` |
| `[[instrument]]` | `symbol = "@S05"`, `prev_close = 254500`, `adv_krw = 80000000000`, `history = "breakout_base"`, `noise_pct = 0`, `beta_pct = 0` |
| `[[path]]` `d_gap` | `symbol = "@S05"`, `kind = "gap"`, `pct = 0.2` |
| `[[path]]` `d_vol` | `symbol = "@S05"`, `kind = "volume"`, `at = "09:00:00"`, `over_s = 22800`, `volume_mult = 1.8` |
| `[[path]]` `d_r1` | `symbol = "@S05"`, `kind = "ramp"`, `at = "13:00:00"`, `over_s = 1800`, `pct = 2.0` |
| `[[path]]` `d_r2` | `symbol = "@S05"`, `kind = "ramp"`, `at = "14:00:00"`, `over_s = 1200`, `pct = -6.0` |
| `[[path]]` `d_vi` | `symbol = "$third"`, `kind = "vi"`, `at = "10:15:00"`, `duration_s = 120` |
| `[[fault]]` `d_rate` | `kind = "rate_limit"`, `api =` 시세 TR, `at = "10:00:00"`, `until = "10:00:30"`, `times = 0`, `probability_pct = 50` |
| `[[fault]]` `d_ws` | `kind = "ws_abort"`, `at = "11:45:00"` |
| `[[fault]]` `d_drop` | `kind = "drop_response"`, `api = ["buy"]`, `symbol = "@S05"`, `nth = 1` |

`@S05`의 하루(P = 254,500, 20일 고가 256,000, ATR 1.89% → 손절 2.84%): 종일 거래량 1.8배(`rvol` 1.7~2.0)로 255,000원에 머물다가 13:00부터 오른다. 13:05에 20일 고가에 닿고 **13:10 사이클에 진입**(256,500원, `brk20_pct` +0.20, `rvol` 1.92). 13:30에 260,000원(+1.4%)까지 갔다가 14:00부터 20분 동안 −6% → 14:13:50에 손절가(249,228원)에 닿아 보호 청산. 그 매수 주문의 응답은 유실되고(`d_drop`), 주문은 실제로 접수·체결되어 있으므로 trader는 `UNKNOWN` → 조회로 해소해야 한다(F01). 11:45의 끊김은 첫 왕복(늦어도 11:22 익절)과 둘째 진입 사이라 보유가 없을 때 일어난다. 13:00 전의 `@S05`는 20일 고가 아래라 후보가 아니다.

`demo_day`도 `DAY_MIN_ROUND_TRIPS`(1건)와 I1~I14를 만족해야 한다. 결함 넷은 모두 "주입됨"으로 표시되어 예절 감사가 깨끗하다.

기본 설정(`APPROVAL_MODE=auto`)에서 이 시나리오가 화면에 보장하는 것: 보유 포지션(09:30~11:10 무렵, 13:10~14:13 무렵), 주문·체결이 있는 의도(진입 2, 보호 청산 2), 사이클마다의 판단 기록. **이 시나리오에는 대기 중인 승인이 없다**: 승인 방식을 `manual`로 바꾸는 것은 `[[operator]]`의 `approve`·`deny` 행인데(4.1절 재생 규칙 3번) `demo_day`에는 그런 행이 없고, `sim day`는 `APPROVAL_MODE`를 프로세스 환경에서 읽지 않는다(`testing.md` 7.1.2절). `Harness`의 `settings`처럼 설정을 직접 주는 실행이 `APPROVAL_MODE=manual_above`나 `manual`을 쓰면 두 이야기의 진입 제안이 승인 요청이 되고, 승인되지 않으면 `APPROVAL_TTL_S` 뒤 만료되어 그 제안의 진입은 없다(가격 경로는 승인과 무관하게 흐른다. 첫 이야기의 진입 조건은 09:30~10:40, 둘째는 13:10~14:00의 사이클에서 성립한다). 21절 A-12.

## 17. 실패 처리

F는 아키텍처 16절의 행이다. 시뮬레이터 자신의 실패는 "조용히 틀리느니 멈춘다"가 원칙이다.

| 실패 | 감지 | 대응 |
|---|---|---|
| 시나리오 오류(모르는 표·키, 타입·범위, `extends` 순환·깊이 초과, 모르는 결함 종류·매개변수, 풀리지 않는 종목 참조·역할) | `load_scenario`·`parse_scenario`·`resolve_scenario`·`FaultPlan` | `ScenarioError`(문제 전부 나열). `SimKiwoom`이 만들어지지 않는다 → 조립 루트는 설정 오류로 끝낸다(`ops.md`) |
| 모르는 `SIM_DIALECT`, `[sim]` 덮어쓰기 오류 | `dialect_by_name`, `SimConfig.with_overrides` | `ConfigError`(같은 경로) |
| 시드 파일이 없거나 행이 0개 | `load_seed_rows` | `ScenarioError` |
| `spec.py`와 결속 불일치(이름 없음, 정규식이 문구를 못 읽음, 코드 겹침) | `check_spec_bindings()`(조립 1번) | `SimInternalError`(어긋난 이름 전부). 고칠 곳은 `spec.py`(W0-04)나 14절의 표이며 요청 파일로 처리 |
| 처리기·타임라인 항목의 예상하지 못한 예외 | `handle_http` 14번, 펌프 | 그 요청은 HTTP 500(클라이언트에는 F11), 실패 표시 → `run()`이 `SimInternalError`로 끝난다 → 띄운 쪽이 하루 실행을 실패시킨다(`simday`는 `DayReport` 실패, trader는 필수 태스크 실패로 종료) |
| 거래소 불변식 위반(7.8절) | `check_invariants()`(틱·요청마다, `check_invariants` 설정) | `SimInvariantError` → 위와 같은 경로 |
| 일지 상한 초과 | `Journal.add`의 `OverflowError` | `SimInternalError`(`journal_max_entries`를 올리거나 실행이 폭주한 원인을 찾는다) |
| `run()` 시작 시각보다 과거의 대본 항목 | `run()` 1번 | 버리고 일지 `NOTE`. 발동하지 않은 결함은 `AuditReport.unfired_faults`로 드러난다 |
| 발동하지 않은 결함 규칙 | `FaultPlan.unfired()` | 경고(위반 아님). e2e가 단언에 쓴다 |
| 클라이언트가 응답 전에 떠남(읽기 타임아웃, 종료) | `handle_http` 12번의 `CancelledError` | 일지 `HTTP_ABANDONED`. 상태는 이미 반영됐다(클라이언트 쪽 F01·F36). 감사 E2의 "애매한 결과"로 센다 |
| `run()`을 두 번 부름, `wait_started` 없이 호출 | `run()` 1번 / — | `SimInternalError` / `run()` 전의 `handle_http`는 동작하지만 틱·지연 프레임이 없다(조립 루트의 순서 책임, 21절 A-06) |
| WS 세션의 송신 큐 넘침(소비자 지연) | 15.2절 | 프레임 없이 끊는다 + 일지 `NOTE("ws_overflow")`. 클라이언트는 재연결(F15) |
| PING 되돌림 없음, LOGIN 없음 | 15.2절 | 끊는다(F15). 시뮬레이터의 발명이므로 클라이언트는 이 규칙에 기대지 않는다 |
| 실소켓 전면: 잘못된 HTTP, 너무 큰 헤더·본문, chunked | `read_request` | 400 뒤 닫기(`HttpFormatError`). 코어에는 닿지 않는다 |
| 실소켓 전면: 포트 사용 중, `stop()` 지연 | `start()`의 `OSError` / `asyncio.timeout(5)` | 예외를 그대로 올린다 / 남은 연결을 abort |
| `VirtualClock`과 실소켓 전면을 함께 씀 | 가상 루프의 실제 I/O 금지 | 테스트 실패(`testing.md` 4절). `--serve`는 `real_io="sockets"`에서만 |
| 결함 `connect_refused`를 실소켓 전면에서 요청 | `SimServer` | `reset_before`로 실현하고 일지 `NOTE`(12.2절) |

클라이언트 쪽에서 보이는 실패(F01~F23, F36~F41)는 시뮬레이터가 **만드는** 것이고 대응은 클라이언트의 몫이다. 어떤 결함이 어느 행을 만드는지는 10.2절 표의 마지막 열에 있다.

## 18. 테스트 계획

전부 `tests/unit/sim/` 아래다(`testing.md` 2절: 디렉터리별 `conftest.py`·`__init__.py` 없음, 파일끼리 import 금지, 조리법 P = 순수, M = `@virtual(auto=False)` + `clock.advance`, V = `@virtual` + `clock.sleep`). 실제 소켓은 단위 테스트에서 쓸 수 없으므로 `SimServer`의 소켓 동작은 W5-01의 통합 테스트가 맡는다(21절 A-05). testkit에서 쓰는 것: `testkit.virtual.virtual`(주입되는 `clock`), `testkit.dates`의 `D0`·`D_NEXT`·`D_HOLIDAY`·`D_SAT`·`D_LATE_OPEN`·`kst`, `testkit.ids.SEED0`, 픽스처 `make_settings`·`tmp_path`, `testkit.builders`의 `a_cycle_request`·`a_cycle_context`(21절 A-04). 그 밖의 가짜는 각 테스트 파일 안에 둔다(같은 웨이브의 실물을 import하지 않기 위한 최소 구현).

### 18.1 W2-05

| 파일(조리법) | 사례: 단언 |
|---|---|
| `test_config.py` (P) | `test_from_settings_reads_sim_settings`: `SIM_*` 6개와 `AGENT_REGIME_PROXIES`가 필드로 온다 · `test_with_overrides_collects_problems`: 모르는 이름·타입·범위 오류 셋이 한 `ConfigError`에 · `test_dialect_names`: `DIALECTS`의 키 = 아키텍처 14.2절의 13개, 각 방언이 기본과 다른 필드 = 3.3절 표 · `test_dialect_client_settings_valid`: `DIALECT_CLIENT_SETTINGS`의 키 집합 = `DIALECTS`의 키, 값을 `make_settings(**값)`에 넣어 검증 통과 · `test_rng_stream_stable`: 같은 `(seed, name)` → 같은 수열, 이름이 다르면 다르다, 첫 값 골든 · `test_stable_u64_golden` · `test_api_lane_total`: `SimApi` 16개 전부에 차선 |
| `test_scenario.py` (P) | `test_unknown_table_or_key_rejected` · `test_all_problems_collected`(오류 3개 → `problems` 3개) · `test_time_pct_rate_parsing`: `"09:10"`·`"09:10:05"`, `"0.0035"` → 3500 ppm, `"0.00355"` → 오류 · `test_roles_default_and_override`, `test_role_value_cannot_be_role` · `test_extends_merge`(`tmp_path` 파일): 단일 표 키 단위, `[[instrument]]`는 `symbol`로 병합, 같은 `id` 대체, `disabled` 삭제, 깊이 4·순환 → 오류, `name`·`title_ko` 비상속 · `test_default_ids`(`p1`, `f1`, …) · `test_fault_kind_and_params_checked` · `test_fill_step_needs_exactly_one_of_qty_pct` · `test_external_delta_exclusive` · `test_operator_fields_by_action`(`symbol`·`within_s`는 `approve`·`deny`에서만, `reason`은 `resume`·`reset`에서 오류) · `test_digest_stable_and_sensitive` · `test_load_by_path_and_unknown_name`(문구에 번들 이름 목록) |
| `test_scenario_model.py` (V) | `test_step_by_call_then_time` · `test_non_candidate_entry_dropped_and_noted` · `test_every_holding_gets_action`(대본에 없는 보유 → `HOLD`) · `test_latency_uses_clock`(가상 시간이 `latency_s`만큼 흐른다) · `test_timeout_when_latency_exceeds_deadline` · `test_non_ok_status_returned` · `test_no_step_uses_fallback_or_default_hold` · `test_model_call_shape`(`provider="script"`, 버전은 `core.about`의 값) |
| `test_universe.py` (P) | `test_tick_table_boundaries`(표 기반: 1,999·2,000·4,995·5,000·19,990·20,000·49,950·50,000·199,900·200,000·499,500·500,000 / ETF 1,995·2,000) · `test_next_down_at_boundary`(2,000 → 1,999) · `test_price_limits`(152,000 → (106,400, 197,600); 12,480 → (8,740, 16,220)) · `test_aliases`: 끝자리 0 주식 `@S`, 그 밖 `@R`, 국면 대용 `@P1`·`@P2`(ETF), 시뮬 전용 `@X01`·`@X02` · `test_profiles_cycle_and_scale` · `test_instrument_override_validation`(틱에 안 맞는 `prev_close`, `flags`의 `preferred`·`other` → `ScenarioError`) · `test_resolve_scenario`(`$역할`·`@별칭`·코드, 못 풀면 오류) · `test_packaged_seed_supports_bundled_scenarios`: 실제 시드 파일의 앞 10행이 끝자리 0인 6자리 코드다(A-03의 감시) |
| `test_market_session.py` (P) | `test_phase_table`(6.1절 표의 경계마다) · `test_closed_on_weekend_and_closed_days`(`D_SAT`, `D_HOLIDAY`) · `test_late_open`(`D_LATE_OPEN`: 개장 10:00, `n_ticks` = 3,840) · `test_grid_roundtrip`(`grid_index(grid_instant(k)) == k`) |
| `test_market_tape.py` (P) | `test_same_seed_same_tape` · `test_generation_order_independent` · `test_all_prices_on_tick_within_limits`(기본 유니버스 전부. 같은 테이프에서 VI·정지 창 밖의 연속 매매 틱마다 거래량이 1 이상인 것도 단언한다 — 15.4절의 주기 보장이 여기에 기댄다) · `test_noise_zero_follows_script`(`noise_pct = 0`: 시가 152,500, `ramp` 끝 가격 정확) · `test_ramp_split_and_jump_single_tick` · `test_jump_exempt_from_vi_and_resets_refs` · `test_volume_curve_sums_to_one`, `test_noise_scale_zero_volume_exact` · `test_paths_shift_on_late_open` · `test_dynamic_vi`(5초에 +4% `ramp` → `dynamic` 창, 창 안 체결 없음, 끝에 합산 거래량의 단일가 1건) · `test_static_vi` · `test_scripted_vi_exact_duration_and_pct` · `test_halt_window`(체결 없음, `is_halted`, `HALT_START`·`HALT_END` 사건) · `test_limit_clamp`(+40% → 상한가) |
| `test_market_views.py` (P) | `test_book_tick_rule`(오른 뒤·변화 전: `ask1 == last`; 내린 뒤: `bid1 == last`) · `test_passive_bid_below_last_while_non_decreasing` · `test_book_none_in_vi_halt_auction` · `test_display_book_always_valid`(`bid1 < ask1`, 개장 전·VI·장 종료 뒤) · `test_depth_changes_per_minute_only`(가격이 그대로인 같은 분의 두 틱: 단계는 같고 `at`은 각자의 시각) · `test_minute_bars`(시작 시각 기준, 단일가가 개장·종료 분에, 당일만) · `test_day_stat_matches_bruteforce` · `test_history_dates_skip_closed_days`(`trade_date = D_LATE_OPEN`의 마지막 일봉이 2026-12-30) · `test_history_shapes_golden`: `breakout_base`(152,000 → 20일 고가 152,700, RSI 60.8 ± 0.2, ATR 1.76% ± 0.03), `pullback_base`(20일 고가 156,600, RSI 49.1 ± 0.2, ATR 1.89% ± 0.03) — 지표는 테스트 파일 안의 작은 Wilder 구현으로 계산 · `test_events_between_and_first_time` |

### 18.2 W2-06

`MarketLike`·`Timeline`의 가짜를 파일 안에 둔다(`FakeMarket`: 고정 호가·단계·정지 표, `FakeTimeline`: `call_after`를 목록에 쌓고 `run_due(ms)`로 실행).

| 파일(조리법) | 사례: 단언 |
|---|---|
| `test_exchange_accept.py` (P) | `test_reject_matrix_order`(7.3절의 9행을 표 기반으로, 위 행이 먼저 걸린다) · `test_market_buy_reserves_at_upper_limit` · `test_reservation_released_on_fill_and_cancel` · `test_order_numbers_monotonic_seven_digits` · `test_external_order_same_checks` |
| `test_exchange_match.py` (P) | `test_market_order_walks_levels_then_last_level` · `test_marketable_limit_fills_up_to_limit_then_rests` · `test_tick_usage_counter_resets_per_tick` · `test_resting_buy_filled_when_price_trades_through`(가격 = 지정가, 개선 없음) · `test_at_price_respects_queue_ahead_and_share` · `test_participation_cap_shared_across_orders` · `test_min_one_share_when_traded_through` · `test_auction_fills_all_crossing_at_single_price` · `test_fill_script_overrides_model_then_stall_or_model`(`pct`는 `max(1, qty × pct // 100)`) · `test_no_fill_in_vi_or_halt` |
| `test_exchange_account.py` (P) | `test_fee_and_tax_examples`(매수 100 × 70,000 → 수수료 24,500; 매도 100 × 71,000 → 24,850 / 14,200; ETF 매도 세금 0) · `test_per_fill_truncation`(1주 × 3회 ≠ 3주 × 1회) · `test_avg_cost_after_partial_sell` · `test_cancel_race_fill_wins`(`cancel_apply_ms` 안의 체결 → `canceled_qty` = 남은 양, 0이면 `OrderCanceled(canceled_qty=0)`) · `test_cancel_errors`(`CANCEL_NOT_FOUND`, `CANCEL_NOTHING_LEFT`) · `test_partial_cancel_shown_qty` · `test_event_order_and_delays`(접수 30 ms, 체결 50 ms, 잔고 +10 ms) · `test_external_holding_silent`(주문·체결 기록 없음, 예수금 불변, `push=false`면 사건 없음, `sellable_qty`까지만) · `test_external_cash` · `test_expire_all` · `test_invariants_detect_corruption`(필드를 직접 망가뜨리면 `SimInvariantError`) · `test_cash_conservation_random_walk`(seed 고정 무작위 주문 200건 뒤 불변식) |
| `test_quota.py` (P) | `test_window_allows_limit_then_rejects` · `test_rejected_calls_count_when_enabled` · `test_keys_are_per_token_and_api` · `test_window_slides`(1.0초 경계) · `test_set_limit_and_restore` · `test_unlisted_api_unlimited` |
| `test_tokens.py` (P) | `test_issue_keys_and_value_shape` · `test_lookup_states`(`VALID`·`EXPIRED`·`REVOKED`·`UNKNOWN`) · `test_expire_all_then_new_token_valid` · `test_multiple_valid_tokens` · `test_values_deterministic_per_seed` |
| `test_wirefmt.py` (P) | 함수마다 골든: `signed`(+/−/0), `padded`(양수 15자리, 음수), `rate2`(절사 방향, 분모 0), `hhmmss`·`hh_mm_ss`·`stamp14`(KST/UTC), `http_date`(IMF-fixdate), `million_krw`, `envelope`(코드가 숫자/문자열), `dumps`(키 순서·한글 그대로) · `test_fmt_value_matrix`(9절 표의 `kind` × `Style` 전부, `None` → `""`) · `test_no_spec_import`(AST) |

### 18.3 W2-07

| 파일(조리법) | 사례: 단언 |
|---|---|
| `test_faults.py` (P) | `test_kinds_match_table`(`FaultKind` 29개) · `test_unknown_kind_or_param_is_value_error` · `test_filters_api_symbol_side_window` · `test_all_candidates_count_seen`(`nth` = 1, 2, 3 규칙 셋이 같은 흐름을 차례로 맡는다 — `reject_matrix`의 근거) · `test_first_declared_wins` · `test_times_zero_unlimited_in_window` · `test_probability_deterministic_per_rule_stream` · `test_window_queries`(`ws_silent`, `feed_frozen`, `orders_swapped`, `ws_connect`) · `test_timed_sorted_and_params`(`token_expire`의 `repeat_after_issue_s`) · `test_unfired_lists_never_fired` · `test_add_at_runtime` |
| `test_journal.py` (P) | `test_seq_and_filters` · `test_overflow_raises` · `test_digest_ignores_mono_and_conn`, `test_digest_changes_with_data` · `test_no_secret_fields`(행 전체를 직렬화해 토큰 값·헤더 값이 없다) · `test_counters` |
| `test_audit.py` (P) | 규칙마다 통과 예 1 + 위반 예 1(일지를 손으로 만든다): E1(`injected=False`만 위반, 주입된 거부는 `AuditReport.injected`로), E2(애매한 결과 5종 뒤 같은 `fingerprint` 재요청 = 위반; `not_sent`·`token_expired` 뒤 = 통과; 창 밖 = 통과), E3, E4(599초 = 위반, 600초 = 통과), E5(취소는 제외), E6(`gap_ms`, `before_login`) · `test_unfired_is_warning_not_violation` |
| `test_front_inproc.py` (V) | 가짜 `SimBackend`(대본대로 `SimResponse`·`TransportFault`를 돌려주고 가상 시간을 잔다). `test_roundtrip_through_httpx_client`(실제 `httpx.AsyncClient(transport=SimTransport(fake))`) · `test_headers_lowercased_and_body_passed` · `test_fault_mapping`(표 기반: `connect_refused` → `httpx.ConnectError`, `reset_before` → `ReadError`, `drop_response` → 읽기 제한 시간 뒤 `ReadTimeout`, `reset_after` → `RemoteProtocolError`) · `test_read_timeout_from_extensions`(백엔드가 더 오래 자면 `ReadTimeout`, 가상 시간으로 정확히 그 시각) · `test_aclose_idempotent` · `test_ws_connect_refused_is_wsclosed` · `test_ws_send_recv_close`(닫은 뒤 `recv` → `WsClosed(clean=True)`), `test_ws_server_close_propagates` |
| `test_front_server_http.py` (V) | 소켓 없이 `asyncio.StreamReader`에 바이트를 먹여 `read_request`·`encode_response`만 시험: 정상 POST, keep-alive 두 요청, `Connection: close`, 헤더 64 KiB 초과·본문 1 MiB 초과·chunked·깨진 요청 줄 → `HttpFormatError(400)`, EOF → `None`, 응답에 `Content-Length`·`Connection` · `test_ws_path_from_spec`(`WS_PATH`가 `/`로 시작하고 `urlsplit(spec.WS_URLS[KiwoomEnv.SIM]).path`와 같다) |

### 18.4 W3-02

실물 `Market`·`Exchange`·`FaultPlan`·`Journal`(이전 웨이브)을 쓰고, 허브는 `hub_factory`로 가짜(`FakeHub`: 호출을 기록, `registered_symbols`를 테스트가 정한다)를 넣는다. 시나리오는 `parse_scenario`의 인라인 TOML, 종목은 `seed_rows=`로 준 고정 6행.

| 파일(조리법) | 사례: 단언 |
|---|---|
| `test_core_assembly.py` (P) | `test_build_sim_from_settings`(`hub_factory`는 `FakeHub`. `SIM_SCENARIO`는 `tmp_path`에 쓴 TOML의 **경로**, 방언, 현금 = `SIM_INITIAL_CASH_KRW`. 번들 이름은 W3-03의 파일이 있어야 하므로 18.5절이 본다) · `test_default_hub_is_loaded_lazily`(`sys.modules`에 `WsHub`만 가진 가짜 모듈을 `monkeypatch.setitem`으로 넣는다: `hub_factory` 없이 만들면 그 클래스가 15.1절 생성자의 인자 이름 그대로 불린다) · `test_scenario_overrides_and_account_rates` · `test_roles_resolved`(`role("target")` = 코드, 모르는 역할 `KeyError`) · `test_bad_scenario_is_scenario_error`(풀리지 않는 참조, 모르는 결함 매개변수) · `test_no_time_read_in_init`(시계 가짜의 `now` 호출 0회) · `test_structural_protocols`(`SimKiwoom`이 `SimBackend`·`Timeline`을, `Market`·`SimInstrument`·`BookSnap`·`Print`가 `exchange`의 뷰를, `scenario.FaultSpec`이 `FaultSpecLike`를 만족 — `runtime_checkable`이 아니므로 멤버 이름 집합으로 확인. `HubHost`는 `ws_hub`를 import하지 않고 15.1절의 이름 여섯 `now`, `monotonic`, `call_after`, `token_error`, `token_key`, `error_reply`를 테스트에 적어 견준다) |
| `test_core_pump.py` (V) | `test_run_twice_raises`, `test_stop_idempotent_and_closes_hub` · `test_phase_events_at_instants` · `test_ticks_only_for_interested_symbols` · `test_timeline_order_same_instant`(prio 0 < 1 < 2 < 3, 그다음 등록 순서) · `test_past_script_items_dropped_with_note` · `test_token_expire_and_repeat_after_issue` · `test_quota_limit_window_restores` · `test_external_holding_pct_and_note_when_zero` · `test_close_expires_orders` · `test_item_exception_fails_run`(`SimInternalError`) · `test_same_inputs_same_digest`(같은 호출 순서 두 번 → `digest()` 같음) |
| `test_core_http.py` (V) | 13.3절 순서: `test_unknown_path_404`, `test_unknown_api` · `test_before_faults_not_processed`(주문 0건) · `test_auth_before_quota_before_dispatch` · `test_quota_reject_journaled_with_injected_flag` · `test_after_faults_processed`(`drop_response`: 주문은 접수됨) · `test_drop_response_process_after_ms` · `test_delay_adds_to_latency` · `test_abandoned_when_cancelled`(상태는 반영, 일지 `HTTP_ABANDONED`) · `test_date_header_is_virtual_time` · `test_handler_exception_500_and_run_fails` · `test_received_orders_view`(수락·거부·유실·`not_sent` 제외·외부 주문) · `test_issued_token_values_not_in_journal` |
| `test_rest_handlers.py` (V) | TR마다(16개) "요청 → 응답의 논리 이름 → 값"을 `spec.TR`로 되읽어 시뮬레이터 상태와 비교(왕복 대상, 14.3절 표) · `test_book_always_four_values` · `test_minute_bars_newest_first_bar_start` · `test_instruments_market_filter_and_halt_state`(정지 창 안에서만 정지 표기) · `test_instrument_vocab_round_trip`(`STATE_FLAGS`의 표시 하나씩, 전부, 빈 집합 → 세 항목 → `spec`의 표로 되읽으면 같은 집합. 표시가 없을 때도 `warning`은 빈 값이 아니다) · `test_account_rows_prefix_symbol`(`HOLDINGS`·`ORDER_HISTORY` 행만 접두가 붙고 `ETN`은 다른 글자다. `spec.RE_SYMBOL`의 둘째 그룹 = 원 코드. `OPEN_ORDERS`·`FILLS`는 원 코드 그대로) · `test_order_request_validation`(거래소·유형·수량 형식·시장가 단가 모양) · `test_cancel_all_qty_value` · `test_fills_one_row_per_fill_and_sums` · `test_open_orders_shown_qty_after_partial_cancel` · `test_order_history_includes_cancel_external_expired` · `test_paging`(첫 요청 헤더 규칙, 다음 키 왕복, 다른 TR의 키 → `BAD_REQUEST`, 끝 표시) · `test_orders_swapped_reports_opposite`(상태는 요청대로, 문구·`side_text`만 반대) |
| `test_rest_dialects.py` (V) | 방언 12개 각각: 기본과 다른 지점이 14.4절 표대로다(표 기반) · 요청 모양 방언은 **양방향 엄격**(`paging_omit`에 헤더를 보내면 `BAD_REQUEST`, 기본에 안 보내면 `BAD_REQUEST`; `market_price_zero`, `open_orders_alt`, `venue_krx_only`, `token_with_api_id`도 같다) · `test_rc_string_everywhere` · `test_err_http200` · `test_token_utc_same_instant` · `test_limits_strict_all_one` |
| `test_rest_errors.py` (P) | `SimErr`마다 `error_response`의 HTTP 상태·본문을 `spec`의 정규식·코드 집합으로 되읽는다 · `test_expired_signal_three_shapes` · `test_quota_text_carries_limit_and_api` · `test_sim_codes_distinct`(`SIM_REJECT_CODES`·`SIM_WS_CODES`의 값이 서로 다르고 `spec`의 코드 집합과 겹치지 않는다) · `test_reject_code_of` · `test_check_spec_bindings_passes`, `test_check_spec_bindings_reports_all`(monkeypatch로 `spec`의 이름 하나를 지우면 그 이름이 문구에) |
| `test_shared_names.py` (P) | `{k.value for k in FaultKind} == scenario.FAULT_KINDS` · `SimDialect.market_price_value`의 선택지 = `spec.MARKET_PRICE_LITERALS`의 키 · `RejectCode` 값 ⊂ `SimErr` 값이고 이름이 같다 · `ExchangeParams`의 기본값 = `SimConfig`의 같은 이름 기본값 · `quota`·`faults`·`journal`이 받는 `api` 문자열 = `SimApi` 값 · `API_LANE[a]` = 그 TR의 `spec.TR[…].lane` · `API_LANE`의 차선별 TR 수(`AUTH` 2, `QUOTE` 5, `ORDER` 3, `ACCOUNT` 6) |
| `test_spec_binding.py` (P) | `sim/*.py`를 **파일마다 한 사례**로(매개변수 id = 파일 이름) 검사한다. 환경 변수 `CHECK_OWN`이 있으면(`scripts/check.sh --own`) 그 경로에 들지 않은 파일의 위반은 가드처럼 `note:` 줄로 찍기만 한다(`testing.md` 3.4절의 자기 범위 판정. 구문 오류도 그 파일의 위반이다): 같은 웨이브의 `ws_hub.py`는 없거나 반쯤 쓰였을 수 있고 그 사례는 W3-03의 수용이다(19절). AST에서 문자열 상수를 모아 `spec.ALL_WIRE_NAMES`와의 교집합에서 `spec`이 선언한 논리 이름(`F.name`, `Req.name`, FID 표의 키 — 와이어 키와 글자가 같을 수 있다)을 뺀 것이 비어 있다 · `sim/` 안에서 `broker.kiwoom`의 import는 `spec`뿐이고 `rest_handlers.py`·`ws_hub.py`·`config.py`·`front_server.py`에만 있다 · `float` 리터럴은 `market.py`에만 있다(2.6절) |

### 18.5 W3-03

허브 테스트는 가짜 `HubHost`(`FakeHost`: 수동 시계, `call_after` 목록, 토큰 표, `error_reply` 고정 값)와 실물 `Market`·`FaultPlan`·`Journal`을 쓴다. 프레임은 `spec`의 키·FID 표로 되읽는다. W3-02의 파일을 import하는 시험은 `test_bundled_with_real_core` 하나뿐이다.

| 파일(조리법) | 사례: 단언 |
|---|---|
| `test_ws_hub_session.py` (P) | `test_hub_surface`(`sim.core`를 import하지 않고 멤버 이름으로 확인: `WsHub`에 13.1절 `HubPort`의 일곱 `connect`, `on_exchange_event`, `on_market_event`, `push_market`, `on_timed_fault`, `registered_symbols`, `close_all`이 있다. `WsSession`이 `journal.WsBackendSession`을 만족한다. `HubHost`의 멤버는 15.1절의 여섯 그대로다) · 15.2절 상태표의 행마다 1건(표 기반): 연결 거부, LOGIN 성공·실패·시간 초과, 같은 토큰의 둘째 LOGIN이 첫 세션을 밀어냄, LOGIN 전 등록, PING 주기·정확한 되돌림·다른 텍스트·유예 초과로 끊김, `ws_no_ping`·`ws_silent`, 시각형 결함 셋, 큐 넘침, `client_closed` 멱등 · `test_next_frame_drains_then_raises` · `test_ping_interval_below_half_watchdog`(`ws_ping_interval_s × 2 < 60`) · `test_rc_string_dialect_in_replies` |
| `test_ws_hub_reg.py` (P) | 15.3절 1~6번: 모르는 타입, 계좌 항목 모양(방언 둘), 모르는 종목, 간격 위반(249 ms / 250 ms), 상한(100 / 101종목), 유지·교체(그룹 단위), 해지, 일지 `WS_REG`의 `gap_ms`·`frames`·`n_items` · `test_registered_symbols_union` |
| `test_ws_hub_frames.py` (P) | 프레임 종류마다 논리 이름 → 값(15.4절 표)과 왕복 대상 · `test_tick_batching`(`ws_frame_batch_max` 단위, 코드순) · `test_book_with_every_tick`(가격·잔량이 그대로인 틱에도 그 종목의 `TICK` 바로 뒤에 `BOOK`이 오고 `time`은 그 틱의 시각이다. `book()`이 `None`이면 `TICK`만 온다) · `test_session_frames_four_transitions` · `test_vi_start_and_release`(`release_frame=false`면 해제 없음) · `test_order_frames_accept_fill_cancel`(수량 항목들, 취소 0주도 프레임, 종목에 접두 문자) · `test_ws_no_fill_qty_dialect` · `test_orders_swapped_side` · `test_external_order_frames` · `test_push_faults_drop_duplicate_delay` · `test_account_frames_to_all_live_sessions` · `test_no_frames_while_silent_or_closed` |
| `test_scenarios_bundled.py` (P) | `test_bundled_names`: `bundled_scenarios()` ⊇ 16.1절의 17개(`demo_day`는 있으면 함께 검사) · `test_each_loads_resolves_and_builds`(매개변수화: `load_scenario` → `build_universe`(실제 시드) → `resolve_scenario` → `FaultPlan` 생성이 전부 성공, `name` = 파일 이름, 금지 표(`[session]`, `[universe]`, `[[llm]]`, `[[operator]]`, `cash_krw`) 없음, 역할 넷이 풀린다) · `test_rows_match_design`(16.1절의 `id`가 그 종류·시각·종목으로 있다) · `test_quiet_day_properties`(기본 seed, `D0`: 16.2절 표의 성질 — 파일 안의 작은 피처 계산기로 `vwap_pct > 0`, 이탈 ≤ 1%, `brk20_pct < 0`, 전 종목 `rvol < 1.4`, 단조, `$near_limit` 6.50%) · `test_normal_day_story`(09:30 진입 조건 충족, 익절가 11:10:50 도달, 09:50~10:40 최저가 = 1.0230·P) · `test_demo_day_story`(파일이 있을 때: 13:10 조건 충족, 14:13:50 손절가 도달, `@S01`·`@S05` 밖의 종목은 `rvol < 1.5`) · `test_late_open_and_holiday`(`D_LATE_OPEN`에서 `normal_day`의 첫 `ramp`가 10:20에 시작, `D_HOLIDAY`에서 체결 0건) · `test_bundled_with_real_core`(매개변수화: 번들 이름마다 `build_sim(make_settings(SIM_SCENARIO=이름), clock=<고정 시각 가짜>)`가 `hub_factory` 없이 실물 `WsHub`로 만들어진다. `sim/core.py`가 아직 없거나 `CHECK_OWN`이 있는데 그 파일을 담지 않으면 건너뛴다. 그 밖에는 반드시 돈다: 파일이 있는데 import가 깨졌으면 건너뛰지 않고 실패한다 — `pytest.importorskip`은 안쪽 import의 실패까지 건너뛰므로 쓰지 않는다) |

`test_quiet_day_properties`·`test_demo_day_story`의 `rvol` 단언이 기본 seed에서 깨지면(잡음 종목의 드문 꼬리) 그 종목에 `[[path]] kind="volume"`(`volume_mult = 0.8`, 하루 전체) 행을 더하고 `docs/modules/W3-03.md`에 적는다. `demo_day`의 검사는 W3-03 웨이브에서는 파일이 없어 건너뛰고 W5-05가 파일을 넣으면 같은 테스트가 돌아간다(W5-05는 테스트 파일을 고치지 않는다).

## 19. 패키지 표

크기는 생산 코드 줄 수의 추정이다. "중요" = 주문·돈·포지션·인증·비밀을 다룬다(모의일지라도 안전 불변식의 **심판**이면 예로 본다).

| 패키지 | 파일(부록 A와 같다) | 중요 | 크기(파일별) | 900줄을 넘으면 나눌 곳 | 같은 웨이브에서 필요한 것 |
|---|---|---|---|---|---|
| W2-05 | `sim/config.py`, `scenario.py`, `universe.py`, `market.py` | 아니오(주문·돈을 만지지 않는다. 테이프·설정·대본) | 약 1,550 (260 / 540 / 250 / 500) | **넘는다.** (a) `config.py` + `scenario.py`, (b) `universe.py` + `market.py`. (b)는 (a)의 `SimConfig`, `rng_stream`, `stable_u64`, `SIM_CLOSED_DAYS`, `SIM_LATE_OPEN_DAYS`, `Scenario`, `InstrumentSpec`, `PathSpec`, `ScenarioError`를 import하므로 (a) 다음에 만든다(부록 A의 분할 표시와 같다) | 없음 |
| W2-06 | `sim/exchange.py`, `quota.py`, `wirefmt.py` | 예(주문 매칭, 예수금·보유, 수수료·세금, 토큰) | 약 830 (530 / 130 / 170) | — | import는 없다. `exchange`의 뷰 Protocol을 W2-05의 `Market`·`SimInstrument`·`BookSnap`·`Print`가 만족해야 한다(멤버는 7.1절). `ExchangeParams` 기본값 = `SimConfig` 기본값(3.2절) |
| W2-07 | `sim/faults.py`, `journal.py`, `front_inproc.py`, `front_server.py` | 예(일지·감사가 "재전송 없음"의 심판, 비밀을 남기지 않는 규칙, 전송 결함) | 약 1,050 (300 / 330 / 130 / 290) | **넘는다.** (a) `faults.py` + `journal.py`, (b) 전면 2파일(부록 A의 분할 표시와 같다). (b)는 (a)의 `SimBackend`, `SimRequest`, `SimResponse`, `WsBackendSession`, `TransportFault`, `FaultKind`를 import한다 | import는 없다. `FaultSpecLike`를 W2-05의 `scenario.FaultSpec`이 만족, `FaultKind` 값 = `scenario.FAULT_KINDS`, `api` 문자열 = `SimApi` 값(18.4절이 확인) |
| W3-02 | `sim/core.py`, `rest_handlers.py` | 예(주문 TR, 인증, 계좌 조회) | 약 980 (430 / 550) | **넘는다.** 파일 경계: (a) `rest_handlers.py`, (b) `core.py`(부록 A와 같은 순서). `rest_handlers`는 `SimKiwoom`을 타입으로만 본다(`TYPE_CHECKING`) | W3-03의 `ws_hub.WsHub(host, *, config, dialect, market, faults, journal, account_no)`가 `HubPort`(13.1절)를 만족. 파일은 필요 없다: 기본 팩토리는 `importlib.import_module`이고(13.1절 7번) 테스트는 가짜 허브를 쓰므로, `ws_hub.py`가 없어도 이 패키지의 `ruff`·`mypy`·`pytest`가 끝난다 |
| W3-03 | `sim/ws_hub.py`, `sim/scenarios/*.toml`(`demo_day.toml` 제외. 16.1절의 17개) | 예(주문·잔고 프레임, LOGIN 인증) | 약 480 + TOML 17개(약 260줄) | — | W3-02의 `SimKiwoom`이 `HubHost`(15.1절)를 만족. 파일은 필요 없다: 테스트는 가짜 호스트를 쓰고, 실물과의 조립(`test_bundled_with_real_core`)은 합동 관문의 몫이다 |
| W5-05(일부) | `sim/scenarios/demo_day.toml`(부록 A의 (a) 묶음) | 아니오 | TOML 약 60줄 | — | 같은 웨이브에는 없음. 앞선 웨이브에서 W3-03(부모 시나리오, `test_scenarios_bundled.py`), W4-03·W4-04(`sim day`) |

수용 검사(전부 네트워크 없이 돈다). 웨이브 2와 3에서는 여러 패키지가 `sim` 영역을 나눠 가지므로 공통 검사는 부록 A 규칙 6의 **패키지 범위의 검사** `scripts/check.sh --own <자기 src 파일들> <자기 테스트 파일들>`이다(`testing.md` 3.5절: 준 파일만의 `ruff`·`mypy`·`pytest`와 자기 경로의 가드). 영역 전체(`scripts/check.sh sim`)는 웨이브 끝의 **합동 관문**에서만 본다(그 안의 가상 하루 단계는 `app/simday.py`가 생기는 W4-04 전에는 건너뛴다). 패키지별:

| 패키지 | 검사 |
|---|---|
| W2-05 | 18.1절의 7개 파일 통과 · `python -c "from kiwoom_agent.sim.config import DIALECTS, DIALECT_CLIENT_SETTINGS; assert len(DIALECTS) == 13 == len(DIALECT_CLIENT_SETTINGS)"` · 기본 유니버스 전 종목의 테이프 생성이 2초 안(60종목, 5초 격자) |
| W2-06 | 18.2절의 6개 파일 통과 · `test_cash_conservation_random_walk`가 1초 안 · `wirefmt.py`·`quota.py`·`exchange.py`에 `spec`·`httpx`·`websockets` import 없음(가드) |
| W2-07 | 18.3절의 5개 파일 통과 · `httpx`는 `front_inproc.py`에만, `websockets`와 벽시계는 `front_server.py`에만(가드 A7·TIME) · `python -c "import kiwoom_agent.sim.front_server"`가 소켓을 열지 않는다 |
| W3-02 | 18.4절의 8개 파일 통과(`sim/ws_hub.py`와 번들 TOML이 없거나 반쯤 쓰였어도 전부 통과한다) · `check_spec_bindings()`가 실제 `spec.py`로 통과 · 인라인 시나리오 하루(08:30~15:40, 등록 종목 5개, 주문 20건)를 `@virtual`로 돌려 실제 2초 안, `audit().clean`, 불변식 무위반, 같은 입력 두 번의 `digest()`가 같다(`test_same_inputs_same_digest`) |
| W3-03 | 18.5절의 4개 파일 통과(`sim/core.py`가 없거나 반쯤 쓰였어도 통과한다) · 17개 TOML이 `test_each_loads_resolves_and_builds`를 통과 · `test_quiet_day_properties`, `test_normal_day_story` 통과 · `pytest tests/unit/sim/test_spec_binding.py -k ws_hub` 통과(그 파일은 W3-02의 것이다. 아직 없으면 합동 관문이 본다) |
| W5-05(일부) | `demo_day.toml`을 넣은 뒤 `tests/unit/sim/test_scenarios_bundled.py` 통과 · `kiwoom-agent sim day --scenario demo_day --json`이 I1~I14 무위반, 왕복 1건 이상(`testing.md`의 하루 실행) |

웨이브 3의 합동 관문은 W3-02와 W3-03이 다 끝난 뒤 `CHECK_OWN` 없이 `tests/unit/sim` 전체를 돌린다. 각자의 검사에서 남의 몫으로 넘긴 두 가지, `test_spec_binding.py`의 `ws_hub.py` 사례와 `test_bundled_with_real_core`가 여기서 판정된다.

## 20. 계약 변경 요청

열린 요청은 없다. core(`CONTRACT_VERSION` 1.2.0)와 아키텍처만으로 구현할 수 있다. 요청으로 풀지 않고 **한계로 받아들인 것**은 다음과 같다.

| 한계 | 결과 | 메우는 길 |
|---|---|---|
| VI 프레임의 발동과 해제를 가르는 값이 `spec.py`에 이름으로 없다(needs the official spec) | `kind`를 빈 값으로 보낸다(15.4절). 클라이언트가 두 프레임을 구분하는 경로는 시뮬레이터로 시험되지 않는다 | 공식 스펙을 읽은 뒤 `spec.py`에 이름이 생기면 15.4절의 `VI` 행과 `ws_hub.py`를 고친다 |
| 거래정지를 알리는 실시간 프레임이 없다(있는지 모른다) | 정지는 종목 기준 정보의 재조회, 틱의 끊김, 주문 거부로만 보인다(21절 A-08) | 위와 같다 |
| 실소켓 전면은 연결 거부를 만들지 못한다 | `connect_refused`를 `reset_before`로 실현한다(12.2절) | 통합 테스트가 닫힌 포트로 시험한다 |
| `[[operator]]`는 원장에 명령을 직접 넣는다(4.1절) | 로그인·Origin·CSRF·`expect.profile` 검사는 지나지 않는다 | api의 계약 테스트와 웹 스모크의 몫이다 |
| 유량 창, 거부 코드, PING·LOGIN 시간, 등록 간격은 시뮬레이터의 발명이다 | 여기서 통과해도 실제 서버에서 다를 수 있다 | 21절 끝의 목록, 아키텍처 14.6절의 탐침 |

## 21. 다른 영역에 대한 가정

| id | 문서 · 패키지 | 기대하는 것 |
|---|---|---|
| A-01 | `broker.md` · W0-04 (`broker/kiwoom/spec.py`) | 14.2·14.5·15.1절이 이름으로 부르는 상수가 전부 있다: `TR`(16개 `API_*` 키, `TrSpec`의 `path`·`lane`·`request`·`scalars`·`rows`·`list_key`·`extra_top`), `Kind`, `Req`, `F`, `resolve_wire(env, overrides)`, `PATH_TOKEN`, `PATH_REVOKE`, `H_*`, `CONT_YES`·`CONT_NO`, `K_RETURN_CODE`·`K_RETURN_MSG`, `AUTH_SCHEME`, `SIM_CREDENTIALS`, `MARKET_CODE`, `MARKET_CODE_ETF`, `OPEN_ALL`·`OPEN_BY_SYMBOL`, `QUERY_VENUE_ALT`, `MARKET_PRICE_LITERALS`, 종목 표기(`SYMBOL_PREFIX_STOCK`, `SYMBOL_PREFIX_ETN`, `RE_SYMBOL`, `PROBE_SYMBOL`), 어휘표(`AUDIT_NORMAL`, `AUDIT_FLAGS`, `WARNING_FLAGS`, `STATE_FLAGS`, `STATE_SEPARATOR`, `NAME_SPAC`, `NAME_ETN`), 코드 집합(`REAUTH_CODES`, `FATAL_AUTH_CODES`, `RATE_CODES`, `RATE_GLOBAL_CODES`, `BUSY_CODES`, `CLIENT_BUG_CODES`, `AUTH_HEADER_HINT_CODES`, `MISSING_INPUT_CODES`, `SYMBOL_REJECT_CODES`, `UNSUPPORTED_CODES`, `HTTP_UNAUTHORIZED`, `HTTP_TOO_MANY`), 정규식(`RE_GATEWAY_CODE`, `RE_BUSINESS_CODE`, `RE_WS_CODE`, `RE_QUOTA_N`, `RE_QUOTA_API`), 낱말(`WORD_BUY`, `WORD_SELL`, `WORD_CANCEL`), WS 이름(15.1절의 목록, `WS_ACCOUNT_ITEMS`, `WS_SESSION_ITEMS`, `WS_SIDE_BUY`·`WS_SIDE_SELL`, `WS_REJECT_NONE`, `WS_STATUS_FILLED`, `SESSION_CODE_PHASE`, `WS_URLS`), `ALL_WIRE_NAMES`. 코드 집합의 차집합(14.5절)이 비지 않는다. 논리 이름(`F.name`, FID 표의 키)은 `broker.md` 3절의 것이며 다르면 W3-02·W3-03이 `spec.py`에 맞춘다. `spec.py`가 이름으로 내보내지 않아 시뮬레이터가 **재현하지 않는 것**은 하나다: VI 프레임의 발동·해제 구분 값(15.4절, 20절). 이 행의 이름은 지금의 `spec.py`에 전부 있다(W0-04가 고칠 것은 없다) |
| A-02 | `broker.md` · W2-01~W2-04, W3-01 | 조회·주문 클라이언트가 `SimTransport` 하나를 함께 쓴다(`aclose` 두 번). WS 클라이언트는 PING을 글자 그대로 되돌리고, 계좌 묶음을 먼저 등록하고, 제어 메시지 간격이 250 ms 이상이다(기본 300 ms). `KIWOOM_ENV=sim`에서 자격 증명이 없으면 `spec.SIM_CREDENTIALS`를 보낸다. `SIM`의 TR당 간격 기본값(1,100 ms)이 시뮬레이터의 `ACCOUNT` 창(1초 1건)을 넘지 않는다. (`broker.md`가 시뮬레이터에 건 가정 A-S1·A-S2에 대한 답: 토큰 TR은 자격 증명의 값이 아니라 모양만 본다(14.3절), `H_DATE`는 가상 시각의 IMF-fixdate(13.3절 11번), `SimTransport.aclose`는 멱등(12.1절), PING 주기 25초 < 워치독 60초의 절반) |
| A-03 | `storage.md` · W0-03 (`storage/seeds/universe_seed.json`, `fee_schedules`·`tax_schedules` 시드) | 시드는 4.5절 형식(`candidates[].symbol`)이고 **앞 10행이 끝자리 0인 주식 코드**다(16.2절 5번. 18.1절의 테스트가 감시). `AGENT_REGIME_PROXIES`의 두 코드가 trader 유니버스에 들어간다. `env = sim`의 수수료·세율 시드가 3.2절 기본값(0.0035, 10원 절사, 주식 매도 0.0020, ETF 0)과 같다(`storage.md`의 가정 S-1과 같은 약속) |
| A-04 | `testing.md` · W0-06(`scripts/check.sh`), W1-04, W1-06, W1-10 | 18절 첫머리의 testkit 이름이 그 시그니처로 있다. `@virtual` 아래에서 사용자 정의 `httpx.AsyncBaseTransport`와 `asyncio.StreamReader`(소켓 없음)를 쓸 수 있다. 가드 RANDOM이 `random.Random(seed)` 생성을 허용한다(`sim/config.py::rng_stream`). `scripts/check.sh sim`은 패키지 검사 뒤에 가상 하루를 돌리고, `app/simday.py`가 없으면 하루 단계만 건너뛴다(`testing.md` 3.5절). 웨이브 도중의 완료 판정은 `scripts/check.sh --own`이고(19절), 그것이 주는 `CHECK_OWN`을 18.4절의 `test_spec_binding.py`와 18.5절의 `test_bundled_with_real_core`가 읽는다 |
| A-05 | `testing.md` · W4-04, W5-01~W5-04 | `simday.build_sim`은 `sim.core.build_sim(settings, clock=clock)`을 부르고 전면은 `inproc_fronts(sim)`으로 만든다(SIM-1·SIM-2). `sim_facts`는 13.1절의 표면 표만 쓴다(SIM-3: `ReceivedOrder` → `SimOrderFact` — 값이 `None`인 행(형식이 깨진 요청)을 어떻게 셀지는 `testing.md`가 정한다 — , `AuditReport.violations`(주입 아님)·`injected`(주입) → `audit`). `Harness.role(name)` = `SimKiwoom.role(name)`(SIM-4). 계약 테스트의 정렬 실행은 `DIALECT_CLIENT_SETTINGS[d]`를 설정에 더한다(SIM-6). `SimServer`의 실소켓 동작(포트 0, 결함의 소켓 실현, `stop()` 5초)은 `tests/integration/kiwoom_http`·`kiwoom_ws`가 시험한다(SIM-5). e2e는 trader 설정과 판단 대본을 스스로 준다(시나리오에는 없다). **S15(a)의 `near_limit` 제안**은 판단 모델로는 만들 수 없다 — 상한가 8% 안의 종목은 등락률이 +20%를 넘어 에이전트의 후보 선별(E9·E10)에서 빠지고 검증기가 후보 밖 슬롯을 버린다(`agent.md` 5.4·6.1절). 그 테스트는 `IntentSink.propose`에 초안을 직접 넣어야 한다. S02는 16.1절의 "둘에 하나" 폭주를 전제로 한다 |
| A-06 | `ops.md` · W4-01, W4-03 | `KIWOOM_ENV=sim`이고 전송 덮어쓰기가 없을 때의 배선(`ops.md`의 가정 A-SIM-1에 대한 답): `sim = build_sim(settings, clock=clock)` → `http, ws = inproc_fronts(sim)` → 루프 `sim.pump`(진입 코루틴 `sim.run`, 인자 없음, 필수·재시작 없음. `ops.md` A-ALL-2의 꼴)를 `Supervisor`로 띄움 → `await sim.wait_started()` → 첫 브로커 호출. 이 순서는 `ops.md` 8.1절의 전송 선택 (c)에 해당하고, (b)(루프백 주소의 `SimServer`에 실제 소켓으로 붙는 경우)에는 trader 프로세스 안에 시뮬레이터가 없다. 종료 때 브로커 스택을 닫은 뒤 `sim.stop()`. 시뮬레이터는 주입된 `Rng`를 쓰지 않고 `SIM_SEED`의 이름 붙은 흐름만 쓴다. `ScenarioError`·`ConfigError`·`SimInternalError`는 시작 실패로 다룬다. `kiwoom-agent dev`도 이 배선 그대로다(프로세스 내 전면. 시계는 `SIM_CLOCK`이 정하고 `dev`는 `scaled`). `SimServer`를 띄우는 명령은 없다(12.2절). `sim day --serve`는 대시보드만 실소켓이고 브로커 전면은 프로세스 내 것이다 |
| A-07 | `agent.md` · W2-08(규칙 모델), W2-19(피처·선별), `marketdata.md` · W3-04 | 피처는 **완결된 일봉만**(오늘 봉 제외) 쓰고, 분봉은 당일 것만 와도 동작한다(6.5절). `rvol`의 일중 곡선이 6.2절의 `VOLUME_CURVE`와 같은 점들이다(`agent.md` 5.2절). 16.2~16.4절의 검산은 `agent.md` 3.4·5.2·5.4·5.5절의 식과 `core/settings.py`의 기본값을 전제로 한다 — 그 식이 바뀌면 `test_scenarios_bundled.py`의 계산기와 시나리오를 함께 고친다(요청 파일) |
| A-08 | `marketdata.md` · W3-04 | 거래정지는 실시간 프레임으로 오지 않는다. `SymbolStatus.halted`는 (1) 종목 기준 정보 TR의 정지 표기(정지 창 동안에만 나온다), (2) 주문의 `HALTED` 거부, (3) 체결·호가 프레임의 끊김 가운데에서 만들어야 한다. S14(11:00 정지 → 11:10 요청의 `excluded`에 `X`, 11:10:20 직접 제안은 B10으로 거절, 주문 0건)는 (1)의 장중 재조회로 통과한다: `marketdata.md` 4.8절의 `recheck_once`가 `MARKETDATA_STATUS_RECHECK_INTERVAL_S`(300초)마다 다시 읽으므로 늦어도 11:05 남짓에 정지를 안다. VI 프레임은 발동·해제 모두 "`release_at`까지 보류"로 읽힌다(15.4절). 실시간 프레임 하나에 항목이 여럿 온다. WS 시세에는 전일 종가·거래대금이 없다 |
| A-09 | `deploy.md` · W4-05, `testing.md` · W0-06(`pyproject.toml`) | 패키지 데이터에 `sim/scenarios/*.toml`과 `storage/seeds/*.json`이 들어간다(`importlib.resources`로 읽는다). `demo` 프로필은 `KIWOOM_ENV=sim`, `LLM_MODE=rules`, `--scenario ${DEMO_SCENARIO:-demo_day}`다 |
| A-10 | `testing.md` 7절 · W4-04, `ops.md` 8.1절 · W4-01, `agent.md` · W2-09 | 시나리오의 `[[operator]]`·`[[llm]]`은 `app/simday.py`와 `testkit/harness.py`가 4.1절의 재생 규칙대로 재생한다(아키텍처 14.1절, 부록 A의 W4-04 수용 기준). 시뮬레이터가 주는 것은 `SimKiwoom.scenario.operator`(종목이 코드로 풀린 행)와 `SimKiwoom.decision_model()`뿐이다. 번들 시나리오와 16절의 이야기는 이 재생에 기대지 않는다. 실제 LLM으로 `sim day`를 돌리는 명령은 v1에 없다: `--llm`이 받는 값은 `rules`와 `fake`뿐이고(아키텍처 14.6절) `TraderOverrides.hold`는 언제나 `None`이다. 그 자리는 나중을 위해 남긴다(`agent.md`의 가정 A-SIM-1과 같다). 대본의 지연은 `clock.sleep`이다(4.4절 3번) |
| A-11 | `risk.md` · W2-18(`risk/pricing.py`), `execution.md` · W3-09 | 대기 진입(`PASSIVE_LIMIT`)의 매수 가격은 매수 최우선 호가 이하다(가격이 줄지 않는 동안 체결되지 않는다는 16.2절의 성질이 여기에 기댄다). 시장성 지정가는 아키텍처 10절의 식(`ask1 + N틱`과 bps 상한 중 작은 쪽)이다. 주문 수량 형식은 0으로 시작하지 않는 정수 문자열이다 |
| A-12 | `frontend.md`(스모크), `deploy.md` · W4-05(`demo` 프로필), W5-05 | `demo_day`는 기본 설정에서 왕복 2건(주문·체결이 있는 의도, 청산된 포지션)과 판단이 기록된 실행을 보장한다(16.4절). 보유 포지션은 그 시간대에만 있고 **대기 중인 승인은 없다**(`[[operator]]`에 `approve`나 `deny`가 없는 시나리오는 모두 그렇다. 그런 행이 있으면 `APPROVAL_MODE=manual`로 돈다, 4.1절 재생 규칙 3번). 두 문서가 이 답에 맞춰져 있다: `frontend.md`의 가정 A-SIM-1(청산된 포지션으로 검사하고 승인은 있을 때만), `deploy.md` 7.5절(`demo`는 승인 대기를 만들지 않는다). 승인 화면이 필요한 실행은 설정(`APPROVAL_MODE`, `APPROVAL_TTL_S`)과 승인할 주체(사람 또는 `[[operator]]`)를 그 실행을 정의하는 문서가 정한다 |
| A-13 | `risk.md` · W3-06, `execution.md` · W3-09 | `risk.md`의 가정 A-SIM-1에 대한 답: 등록된 종목의 시세와 호가는 연속 매매 동안 **함께** `SIM_TICK_INTERVAL_S`(5초)마다 온다(15.4절의 보장과 예외 넷). 나이는 5초를 넘지 않고 B12는 5초를 **넘을 때만** 거절하므로, 경계값인 기본 간격에서도 푸시만으로 통과한다(간격을 줄이거나 한도를 올리지 않는다). 사이클 슬롯 + 8초에 끝나는 판단이면 나이는 3초다. `IntentSink.propose`는 한도의 절반(2.5초)보다 오래된 값을 게이트 전에 REST로 새로 받으므로(아키텍처 7.4절 8번) 진입 초안마다 현재가·호가 TR이 한 번씩 더 나갈 수 있고, 그 조회가 실패해도 B12는 통과한다. 거꾸로 실서버처럼 호가가 뜸한 종목이나 가속 시계에서 5초를 조금 넘긴 값은 그 확보가 지킨다 — 시뮬레이터의 주기를 실서버의 근거로 쓰지 않는다. `SIM_TICK_INTERVAL_S`를 `RISK_MAX_QUOTE_AGE_BUY_S`보다 크게 주면 이 보장이 없어지고 확보에만 기댄다. 그래서 틱을 늦출 때는 두 값을 함께 올린다(`testing.md` 2.3절) |

미확정(공식 스펙이 필요하다 — "needs the official spec"): 실제 서버의 유량 창 크기와 거부 뒤 벌칙, 거래정지·단일가 전환을 알리는 실시간 타입의 존재, VI 프레임의 발동·해제 구분 값, 주문 거부의 실제 코드 값, WS PING 주기와 LOGIN 제한 시간, 토큰 재발급 간격 제한, 모의투자의 수수료·세금 절사 규칙. 이 문서의 해당 값은 전부 `SimConfig`·방언·`SIM_*_CODES`의 한 곳에 모여 있어 스펙을 읽은 뒤 그 표만 고치면 된다.

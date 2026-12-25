# broker.md — 키움 브로커 어댑터 상세 설계

대상: `src/kiwoom_agent/broker/**` (W0-04, W2-01~W2-04, W3-01)와 `app/doctor.py`(W4-03)가 돌리는 탐침 P1~P12의 절차.
구속 문서: `docs/ARCHITECTURE.md`(이하 "아키텍처"), `src/kiwoom_agent/core`(이하 "core"). 이 문서는 둘이 남겨 둔 것만 정한다. 둘과 어긋나면 둘이 이긴다.
표기: `spec.X`는 `broker/kiwoom/spec.py`의 상수, `wire.x`는 `WireConfig`의 필드다. core는 `CONTRACT_VERSION` 1.2.0을 기준으로 하고, 남은 한계는 13절에 모았다.

---

## 0. 읽기 안내

| 패키지 | 파일(`src/kiwoom_agent/` 기준) | 이 문서에서 읽을 절 | 아키텍처 절 | core 모듈·심벌 |
|---|---|---|---|---|
| W0-04 와이어 | `broker/kiwoom/spec.py`, `codec.py` | 1, 2.1~2.3, **3**, 11.1, 12 | 2.3, 4.3~4.5, 5.4, 부록 B | `enums`(`KiwoomEnv`, `CallLane`, `Market`, `Side`, `InstrumentFlag`, `SessionPhase`), `errors`(`ConfigError`, `WireContractError`), `model.JsonPlain`, `models_account.AccountIdentity`, `timeutil`, `settings`(`_WireSection`, `wire_switch_overrides`) |
| W2-01 복원력 | `broker/resilience/limiter.py`, `breaker.py`, `runner.py` | 1, 2, **4**, 10, 11.2, 12 | 2.3(W-5), 4.3, 5.4, 5.7, 5.8, 5.10, 6.3, 6.7(broker 행), 16(F01~F03, F10, F11) | `ports_broker`(`CallRunnerPort`, `LearnedLimit`), `errors`(브로커 오류 전부, `NOT_SENT_GATE_CLOSED`), `clock.Clock`, `ports_services`(`Rng`, `EventPublisher`), `ports_repos`(`DatabasePort`, `KvRepo`, `BrokerLogRepo`, `KV_BROKER_LEARNED_LIMITS`), `events`(`BrokerRateLimitedEvent`, `BrokerCallFailed`, `NewEvent`), `models_ops`(`BrokerCallLog`, `WsFrameLog`) |
| W2-02 키움 전송 | `broker/kiwoom/http.py`, `auth.py`, `errors_map.py` | 1, 2, 3.2~3.6, 3.9, **5**, 10, 11.3, 12 | 2.3, 4.3, 5.4, 5.5, 5.7, 5.10, 6.3, 7.7.1(9단계), 16(F07, F08, F11, F12) | `ports_broker`(`AccessToken`, `TokenStore`), `errors`, `clock`, `events.BrokerAuthFailed`, `settings`(`kiwoom_http_*`, `kiwoom_*_total_timeout_s`, `kiwoom_token_*`), `models_ops.BrokerCallLog` |
| W2-03 TR 코덱 | `broker/kiwoom/tr_market.py`, `tr_orders.py`, `tr_account.py` | 1, 2.1~2.3, 3, **6**, 11.4, 12 | 2.3(W-3, W-5), 5.4, 6.3, 7.1(6·8·9단계), 부록 B | `models_market`(`Quote`, `BookTop`, `Bar`, `Instrument`), `models_trading`(`OrderRequest`, `CancelRequest`, `OrderAck`, `CancelAck`, `BrokerOrder`, `BrokerFill`), `models_account`, `errors`(`WireContractError`, `BrokerAmbiguous`, `BrokerActionMismatch`, `ContractError`), `money`, `timeutil` |
| W2-04 키움 WS | `broker/kiwoom/ws.py`, `ws_frames.py` | 1, 2, 3.6, 3.7, 3.9, **7**, 10, 11.5, 12 | 2.3, 4.3, 5.7, 5.10, 6.3, 8.4, 16(F15~F21), 부록 B(WS 행) | `ports_broker`(`RealtimePort`, `RealtimeSinks`, `WsConnector`, `WsConnection`, `AccessToken`), `transitions`(`WS_TRANSITIONS`, `apply`), `enums`(`WsState`, `WsTrigger`, `OrderEventKind`, `ViState`), `models_trading.OrderEvent`, `models_account.BalanceEvent`, `models_market`(`Quote`, `BookTop`, `SessionEvent`, `ViEvent`, `WatchPlan`, `WatchReport`), `errors.WsClosed`, `events.BrokerStreamState` |
| W3-01 브로커 조립·킷 | `broker/kiwoom/rest.py`, `broker/starterkit/facade.py`, `adapter.py` | 1, 2, 3.2~3.6, 3.9, 4.3~4.4, 5, 6, 7.3, **8**, 10, 11.6, 12, 13 | 2.3, 3.3(I-1, I-2), 4.3, 5.4, 5.10, 6.3, 6.6, 7.1, 7.2, 7.7, 16(F01~F13, F61, F65) | `ports_broker` 전부, `errors` 전부(`classify_order_failure`, `NOT_SENT_GATE_CLOSED` 포함), `models_*`(위 두 행), `ports_repos`(`KvRepo`, `OrderRepo.live`, `KV_BROKER_WIRE_SWITCHES`), `events`(`BrokerWireDrift`, `BrokerAuthFailed`), `settings`(`_KiwoomSection`, `_KitSection`, `kit_orders_route`) |
| W4-03 탐침(절차만. 실행 틀은 `ops.md`) | `app/doctor.py` | 2.1, 3.3~3.4, 3.9(`key_diff`), 5.3(`IssueReport`), 7.3(`WsStats`), 8.1(`raw_call`, 탭), 8.5, 8.6(서버 증명), 8.7(`BrokerParts`), **9**, 13 | 6.6(서버 증명, 첫 시간 절차), 14.6, 부록 B | `models_ops.ConformanceFinding`, `ports_broker`(`BrokerPort`, `RealtimePort`, `RealtimeSinks`), `models_market.WatchPlan` |

모든 패키지 공통: 아키텍처 4.3(import), 4.4(포트), 4.5(공유 파일), 5.7(asyncio 규칙), 부록 A(완료 기준).

---

## 1. 범위

**이 문서가 정하는 것**: `spec.py`의 상수·TR 표·스위치 등록부, 값 코덱, 응답 분류표, limiter·차단기·`CallRunner`, HTTP 전송과 토큰 관리자, TR별 요청 조립·응답 파싱, WebSocket 클라이언트, `KiwoomBroker`·`StarterKitBroker`, 탐침 P1~P12와 `--kit`의 절차·판정·발견 사항, 위 패키지의 테스트 계획.

**정하지 않는 것**

| 주제 | 정하는 문서 |
|---|---|
| 주문 선기록·재전송 횟수·`UNKNOWN` 해소(R1~R6)·체결 기록·취소 흐름 | `execution.md` (아키텍처 7.1, 7.2) |
| 시세 캐시·신선도·감시 계획 산출·VI 보류·세션 단계 판정·유니버스 필터·가격제한폭 계산 | `marketdata.md` |
| 계좌 스냅샷 저장·대사·차이 분류 (아키텍처 7.3) | W3-05(portfolio)를 다루는 문서 |
| `broker_calls`·`ws_raw_events`·`conformance_*`·`kv`의 스키마와 저장소 구현 | `storage.md` |
| `Supervisor`, 가림 등록부(`obs/redact.py`), 수명주기 9·11단계와 종료 T4~T10, 조립 루트, `doctor`의 실행 틀(`ProbeContext`, 락, 캡처 파일, 종료 코드, `conformance_*` 저장) | `ops.md` |
| 시뮬레이터의 TR 처리·방언·`SimTransport`·`MemWsConnector` | `simulator.md` |
| `testkit`의 가짜·가상 시계·가드 테스트, 계약·통합 테스트 | `testing.md` |
| `/api/system/wire-assumptions`, `/api/system/status` | `api.md` |

---

## 2. 공통 규칙

### 2.1 와이어 리터럴

1. 키움 와이어 이름(api-id, 경로, 헤더, JSON 키, FID, 코드 값, 응답 문구의 낱말)은 **이 문서의 3절과 `spec.py`에만** 리터럴로 있다. 3절 밖의 모든 절, `broker/kiwoom/`의 다른 파일, 테스트 코드는 `spec`의 상수 이름으로만 가리킨다(W-1).
2. `broker/resilience/**`는 `spec`을 import하지 않는다. `broker/starterkit/**`는 `spec`의 상수를 import해 쓴다(리터럴은 쓰지 않는다). 두 디렉터리는 W-1 가드의 검사 대상이다(주석·독스트링 포함).
3. `tests/unit/broker/**`는 가드의 검사 대상이 아니지만, 요청·응답 본문은 논리 이름을 `codec.to_wire_keys()`(3.9절)로 와이어 키로 바꿔 조립한다(리터럴은 `test_spec.py`·`test_codec.py`의 골든 값에만).

### 2.2 import (아키텍처 4.3의 broker 안쪽 세부)

| 방향 | 허용 |
|---|---|
| `broker.kiwoom.*` → `broker.resilience.*` | 예 (`rest.py`만 쓴다) |
| `broker.starterkit.*` → `broker.kiwoom.*`, `broker.resilience.*` | 예 |
| `broker.resilience.*` → `broker.kiwoom.*`·`broker.starterkit.*` | **아니오** |
| `broker.kiwoom.*` → `broker.starterkit.*` | **아니오** |
| `spec.py` → (표준 라이브러리, `core.enums`, `core.errors`, `core.model`) | 그것만. `codec.py` → `spec`, `core` |
| `httpx` / `websockets` | `http.py`만 / `ws.py`만 |
| `broker` → `obs`·`runtime`·`storage`·`market` | 하지 않는다. 로거는 `logging.getLogger(__name__)`, 가림(`Redactor`)·태스크(`Supervisor`)·DB는 프로토콜로 주입받는다(5.1절 `SecretRedactor`, 7.3절 `TaskRunner`) |

같은 웨이브(W2-01~W2-04)끼리는 서로의 모듈을 import하지 않는다. 필요한 모양은 각 파일이 자기 `Protocol`·타입 별칭으로 선언하고(예: `ws.WsTokenSource`, 각 파일의 `EmitFn`), 실제 결합은 W3-01이 한다. 두 패키지 이상이 쓰는 해석 규칙은 앞 웨이브의 `codec.py`에 둔다(예: `side_of` — `tr_orders.py`와 `ws_frames.py`가 함께 쓴다).

### 2.3 모든 파일의 공통 약속

- 시간: `Clock` 포트만(`now`, `monotonic`, `sleep`, `wait_for`). 라이브러리 타임아웃 인자는 `http.py`·`ws.py`에서만 넘긴다.
- 난수: `Rng` 포트만. 태스크: 주입받은 `ws.TaskRunner` 또는 함수 안에서 끝나는 `asyncio.TaskGroup`만(예외 하나: `auth.py`의 `asyncio.shield`, 5.3절).
- `CancelledError`는 언제나 다시 던진다. 어떤 `except Exception`도 그것을 삼키지 않는다.
- 이벤트 쓰기 실패(`emit`이 던지는 모든 예외)는 WARNING 로그로 끝낸다. **이벤트 기록 실패가 브로커 호출의 결과를 바꾸지 않는다.**
- 이벤트 발행 함수의 모양(파일마다 한 줄씩 선언): `EmitFn = Callable[[NewEvent], Awaitable[None]]`. 조립 루트가 `db.write(lambda tx: events.append(tx, ev))`로 만들어 준다.
- 로그에 넣지 않는 것: 토큰, 앱 키, 시크릿, `spec.H_AUTHORIZATION` 헤더, 계좌번호 원문. 예외 메시지에는 `type(e).__name__`만 쓴다(httpx 타임아웃 예외는 메시지가 비어 있다).

### 2.4 라이브러리 규칙 (INDEX.md 3절, 그대로 옮김)

**httpx 0.29.0**

- DO Classify failures as NOT_SENT / AMBIGUOUS / RESPONDED; re-send an order only on NOT_SENT, otherwise reconcile first (l4 §1.10, Appendix C)
- DO Set all four timeouts and add `asyncio.timeout()` for a total deadline (`read` is per chunk) (l4 §1.3)
- DO Put `verify`, `limits`, `retries` on `AsyncHTTPTransport` when passing `transport=`; client-level values are then ignored (l4 §1.4, §1.5)
- DO Use two clients (query with keep-alive, order without) created inside the running loop (l4 §1.11, §1.12)
- DO Set the `httpx` logger to WARNING; INFO lines contain full URLs (l4 §1.6; l9 §8)
- DO NOT Catch `TimeoutError` or `OSError` for httpx failures; catch `httpx.TransportError` subclasses (l4 §1.10)
- DO NOT Blind-retry `ReadTimeout`, `ReadError`, `RemoteProtocolError`, `WriteTimeout`, a cancelled call or a 5xx on an order (l4 §1.10)
- DO NOT Use `ASGITransport` to test timeouts, lifespan or streaming (l4 §1.8; l5 §8.2)

**websockets 17.4**

- DO Import from `websockets.asyncio.client`; pass `proxy=None` and an explicit `ssl=` context (l4 §2.1, §2.7)
- DO Add your own backoff after short sessions: the reconnect iterator has none once a connect succeeded (511 cycles in 0.5 s) (l4 §2.6)
- DO Re-LOGIN and re-REG from local state on every connection; one reader task; echo the JSON PING unchanged (l4 §2.9, Appendix A)
- DO Run a "time since last frame" watchdog; keep `ping_interval=None` until the real server is known to answer Ping frames (l4 §2.4)
- DO Make TLS certificate errors and repeated LOGIN rejections fatal; wrap the iterator in `contextlib.aclosing` (l4 §2.6, §2.7)
- DO NOT Treat `ConnectionClosedOK` as finished, call `recv()` from two tasks, or block the reader with DB/LLM work (l4 §2.3, DO/DO NOT)
- DO NOT Trust the mock's error codes 9001–9003, PING rule or kick sequence: they are inventions of the mock (l4 Appendix B)

이 저장소에서의 적용(아키텍처가 우선하는 두 곳): (1) 전체 기한은 `asyncio.timeout()`이 아니라 `clock.wait_for(..., 남은 시간)`으로 건다(아키텍처 5.7절의 금지 호출). (2) `websockets`의 재연결 반복자는 쓰지 않는다(아키텍처 5.10절). 연결은 `connect()` 한 번씩이고 재연결은 7.4절의 상태 기계가 한다. "fatal"은 `SUSPENDED` + 알림으로 실현한다(7.4절).

---

## 3. W0-04 — `spec.py`와 `codec.py`

**이 절만 와이어 리터럴을 싣는다.** 값은 전부 잠정이다(부록 B). `spec.py`는 순수 데이터다: 함수는 `resolve_wire`, `wire_switch_values`, `base_intervals_ms` 셋뿐이고 I/O·시간·Pydantic 모델이 없다. `codec.py`는 순수 함수다.

### 3.1 `spec.py`의 타입

```python
class Kind(StrEnum):            # 값 코덱 종류. codec.convert()가 해석한다
    TEXT = "text"; PRICE = "price"; QTY = "qty"; AMOUNT = "amount"; RATE = "rate"; CODE = "code"
    ORDER_NO = "order_no"; PARENT_NO = "parent_no"; DATE = "date"; TIME = "time"; DATETIME = "datetime"

@dataclass(frozen=True, slots=True)
class Req:                      # 요청 본문 필드 1개
    key: str                    # 와이어 키
    name: str                   # 논리 이름(빌더의 인자 이름)
    fixed: str | None = None    # 고정 값. None이면 빌더가 채운다
    switch: str | None = None   # 값이나 존재를 정하는 스위치 이름(부록 B)

@dataclass(frozen=True, slots=True)
class F:                        # 응답 필드 1개
    name: str                   # 논리 이름(파서가 쓰는 이름)
    keys: tuple[str, ...]       # 받아들이는 와이어 키(앞이 우선)
    kind: Kind
    required: bool = False      # True인데 없거나 해석 불가면 WireContractError

@dataclass(frozen=True, slots=True)
class TrSpec:
    api_id: str
    path: str
    lane: CallLane
    port_method: str                      # BrokerPort 메서드 이름(문서·doctor 표시용)
    request: tuple[Req, ...]
    scalars: tuple[F, ...] = ()           # 최상위 스칼라
    list_key: str | None = None           # 목록 키(목록 TR만)
    rows: tuple[F, ...] = ()              # 목록 행의 필드
    row_marker: str | None = None         # 목록 키를 못 찾을 때 "행"임을 판정하는 논리 이름(대체 탐색)
    row_identity: tuple[str, ...] = ()    # 페이지 경계 중복 제거 키(논리 이름). 비면 중복 제거 안 함
    extra_top: tuple[str, ...] = ()       # 알고 있지만 읽지 않는 최상위 키(드리프트 판정에서 제외)
    paged: bool = False
    max_pages: int = 1
    complete_required: bool = True        # 상한에 닿았는데 연속 조회가 남으면 닫힌 실패(차트만 False)
    log_response: bool = True             # False면 broker_calls.response_text를 남기지 않는다
    probe_request: Mapping[str, str] | None = None   # doctor P4가 보낼 본문(논리 이름 → 값)
    confidence: str = "R"                 # 조사 신뢰도 요약: V(출처 확인) / R(기억) / C(충돌) / U(모름)
    probe: str | None = None              # 이 TR을 확인하는 탐침 id

@dataclass(frozen=True, slots=True)
class SwitchSpec:
    name: str                             # 부록 B의 이름(접두사 없음)
    kind: Literal["bool", "int", "str", "choice", "list", "json"]
    default: object
    choices: tuple[str, ...] = ()         # choice·list의 허용 값(비면 제한 없음)
    probe: str | None = None

@dataclass(frozen=True, slots=True)
class WireConfig: ...                     # 스위치마다 필드 1개. 이름 = 스위치 이름의 소문자(3.4절 표)
```

### 3.2 호스트·경로·헤더·봉투

| 상수 | 값 |
|---|---|
| `REST_BASE_URLS: Mapping[KiwoomEnv, str]` | `PROD` `https://api.kiwoom.com` · `MOCK` `https://mockapi.kiwoom.com` · `SIM` `http://127.0.0.1`(프로세스 내 전송이 무시한다) |
| `WS_URLS: Mapping[KiwoomEnv, str]` | `PROD` `wss://api.kiwoom.com:10000/api/dostk/websocket` · `MOCK` `wss://mockapi.kiwoom.com:10000/api/dostk/websocket` · `SIM` `ws://127.0.0.1/api/dostk/websocket` |
| `PATH_TOKEN` / `PATH_REVOKE` | `/oauth2/token` / `/oauth2/revoke` |
| `PATH_STKINFO` / `PATH_MRKCOND` / `PATH_CHART` / `PATH_ORDER` / `PATH_ACCOUNT` | `/api/dostk/stkinfo` / `/api/dostk/mrkcond` / `/api/dostk/chart` / `/api/dostk/ordr` / `/api/dostk/acnt` |
| `H_CONTENT_TYPE` = `CONTENT_TYPE_JSON` | `content-type` = `application/json;charset=UTF-8` |
| `H_AUTHORIZATION`, `AUTH_SCHEME` | `authorization`, `Bearer` (값 = `Bearer <토큰>`) |
| `H_API_ID` / `H_CONT_YN` / `H_NEXT_KEY` / `H_DATE` | `api-id` / `cont-yn` / `next-key` / `date` |
| `CONT_YES` / `CONT_NO` | `Y` / `N` |
| `K_RETURN_CODE` / `K_RETURN_MSG` | `return_code` / `return_msg` (성공 = 정규화한 값이 0) |
| `K_ACCOUNT_NO_REQ` | `acc_no` (`SEND_ACCOUNT_NO`가 켜졌을 때만 요청에 넣는 키) |
| `ACCOUNT_KEYS` | `("acnt_no", "acctNo", "acc_no")` — 로그에서 끝 4자리만 남길 본문 키(실시간 프레임의 계좌 FID는 `mask_accounts`가 함께 가린다, 3.9절) |
| `SIM_CREDENTIALS` | `("sim-app-key", "sim-app-secret")` — `KiwoomEnv.SIM`의 자격 증명(와이어 이름이 아니다) |
| `PROBE_SYMBOL` | `005930` — 탐침·`probe_request`의 기본 종목 |
| `SENSITIVE_KEYS` | `("appkey", "secretkey", "token")` — 조립 루트가 `Redactor.add_sensitive_keys`에 넣을 수 있는 민감 키 |
| `QUERY_VENUE_ALT` | `1` — `[QUERY_VENUE_CODE]`의 대체 값(P7이 제안할 때만 쓴다) |

모든 TR은 POST, 본문은 평평한 JSON 객체, 업무 값은 전부 문자열이다. 헤더 이름은 소문자·하이픈이다.

### 3.3 TR 표 (`TR: Mapping[str, TrSpec]`, 16개)

| 상수 | api-id | 경로 | 차선 | 포트 메서드 | 페이지(`max_pages`) | 신뢰도·탐침 |
|---|---|---|---|---|---|---|
| `API_TOKEN_ISSUE` | `au10001` | `PATH_TOKEN` | `AUTH` | `ensure_session`(안쪽의 `TokenManager`) | 1 | C · P1 |
| `API_TOKEN_REVOKE` | `au10002` | `PATH_REVOKE` | `AUTH` | `ensure_session`(실제로 부르는 곳은 `doctor` P2뿐) | 1 | V · P2 |
| `API_QUOTE` | `ka10001` | `PATH_STKINFO` | `QUOTE` | `get_quote` | 1 | R · P4 |
| `API_BOOK` | `ka10004` | `PATH_MRKCOND` | `QUOTE` | `get_book` | 1 | V · P4 |
| `API_MINUTE_BARS` | `ka10080` | `PATH_CHART` | `QUOTE` | `get_minute_bars` | 연속(5), `complete_required=False` | V · P4 |
| `API_DAILY_BARS` | `ka10081` | `PATH_CHART` | `QUOTE` | `get_daily_bars` | 연속(5), `complete_required=False` | V · P4 |
| `API_INSTRUMENTS` | `ka10099` | `PATH_STKINFO` | `QUOTE` | `list_instruments` | 연속(60) | R · P4, P5 |
| `API_ORDER_BUY` | `kt10000` | `PATH_ORDER` | `ORDER` | `place_order`(매수) | 1 | V · P7 |
| `API_ORDER_SELL` | `kt10001` | `PATH_ORDER` | `ORDER` | `place_order`(매도) | 1 | V · P7 |
| `API_ORDER_CANCEL` | `kt10003` | `PATH_ORDER` | `ORDER` | `cancel_order` | 1 | V · P7 |
| `API_CASH` | `kt00001` | `PATH_ACCOUNT` | `ACCOUNT` | `get_cash` | 1 | V · P4 |
| `API_HOLDINGS` | `kt00018` | `PATH_ACCOUNT` | `ACCOUNT` | `get_holdings` | 연속(10) | V · P4 |
| `API_OPEN_ORDERS` | `ka10075` | `PATH_ACCOUNT` | `ACCOUNT` | `list_open_orders` | 연속(5) | C · P4 |
| `API_FILLS_TODAY` | `ka10076` | `PATH_ACCOUNT` | `ACCOUNT` | `list_fills_today` | 연속(10) | C · P7 |
| `API_ORDER_HISTORY` | `kt00007` | `PATH_ACCOUNT` | `ACCOUNT` | `list_order_history` | 연속(10) | R · P7 |
| `API_ACCOUNT_ID` | `ka00001` | `PATH_ACCOUNT` | `ACCOUNT` | `account_identity` | 1, `log_response=False` | R · P3 |

파생 상수: `ORDER_API_IDS = frozenset({API_ORDER_BUY, API_ORDER_SELL, API_ORDER_CANCEL})`(W-5 화이트리스트. 정정 TR은 상수조차 두지 않는다), `LANE_OF: Mapping[str, CallLane]`(위 표의 차선).

**요청 본문** (`[X]` = 스위치 X가 값을 정한다)

| TR | 키 = 값 |
|---|---|
| `API_TOKEN_ISSUE` | `grant_type`=`client_credentials` · `appkey`=앱 키 · `secretkey`=시크릿. `H_API_ID` 헤더는 `[AUTH_SEND_API_ID_HEADER]`일 때만. `H_AUTHORIZATION` 없음 |
| `API_TOKEN_REVOKE` | `appkey` · `secretkey` · `token`=폐기할 토큰 |
| `API_QUOTE`, `API_BOOK` | `stk_cd`=종목 6자 |
| `API_MINUTE_BARS` | `stk_cd` · `tic_scope`=`1` · `upd_stkpc_tp`=`1` (기준일 키는 보내지 않는다) |
| `API_DAILY_BARS` | `stk_cd` · `base_dt`=오늘(KST) `YYYYMMDD` · `upd_stkpc_tp`=`1` |
| `API_INSTRUMENTS` | `mrkt_tp`= `MARKET_CODE[KOSPI]`=`0` / `MARKET_CODE[KOSDAQ]`=`10` / `MARKET_CODE_ETF`=`8` |
| `API_ORDER_BUY`, `API_ORDER_SELL` | `dmst_stex_tp`=`[ORDER_VENUE]` · `stk_cd` · `ord_qty`=정수 문자열(0 채움 없음) · `ord_uv`= 지정가: 정수 문자열 / 시장가: `[ORDER_MARKET_PRICE_VALUE]`(`empty` → `""`, `omit` → 키 없음, `zero` → `"0"`. 상수 `MARKET_PRICE_LITERALS`이고 `None`이 "키 없음"이다) · `trde_tp`=`[ORDER_TYPE_CODE_LIMIT]` / `[ORDER_TYPE_CODE_MARKET]` · `cond_uv`=`""` |
| `API_ORDER_CANCEL` | `dmst_stex_tp`=`[ORDER_VENUE]` · `orig_ord_no`=원주문번호(문자열 그대로) · `stk_cd` · `cncl_qty`= 수량 문자열 / 잔량 전부: `[CANCEL_ALL_QTY_VALUE]` |
| `API_CASH` | `qry_tp`=`3` |
| `API_HOLDINGS` | `qry_tp`=`1` · `dmst_stex_tp`=`HOLDINGS_VENUE`=`KRX` |
| `API_OPEN_ORDERS` | `all_stk_tp`=`OPEN_ALL`=`0` / `OPEN_BY_SYMBOL`=`1` · `trde_tp`=`0`(매매 구분 전체. 주문 유형 코드와 이름만 같다) · `stk_cd`=`""` 또는 종목 · `stex_tp`=`[QUERY_VENUE_CODE]` |
| `API_FILLS_TODAY` | `stk_cd`=`""` · `qry_tp`=`0` · `sell_tp`=`0` · `ord_no`=`""` · `stex_tp`=`[QUERY_VENUE_CODE]` (언제나 전 종목. 미체결 조회의 본문을 복사해 만들지 않는다 — 키 이름이 다르다) |
| `API_ORDER_HISTORY` | `ord_dt`=`YYYYMMDD` · `qry_tp`=`1` · `stk_bond_tp`=`0` · `sell_tp`=`0` · `stk_cd`=`""` · `fr_ord_no`=`""` · `dmst_stex_tp`=`%` |
| `API_ACCOUNT_ID` | `{}` |
| (`[SEND_ACCOUNT_NO]`=true) | `ACCOUNT`·`ORDER` 차선의 모든 본문에 `K_ACCOUNT_NO_REQ`=계좌번호(`KIWOOM_ACCOUNT_NO`)를 더한다. 계좌번호 설정이 없으면 `ConfigError` |

**응답 필드** (●= 필수, ○ = 선택. 표에 없는 키는 읽지 않는다)

| TR | 구분 | 논리 이름 ← 와이어 키 (Kind) |
|---|---|---|
| `API_TOKEN_ISSUE` | 스칼라 | ● `token` ← `token` (TEXT) · ● `expires_at` ← `expires_dt` (DATETIME, `[TOKEN_EXPIRES_TZ]`) · ○ `token_type` ← `token_type`. 봉투는 `[AUTH_REQUIRE_RETURN_CODE]`가 꺼져 있으면 없어도 된다 |
| `API_QUOTE` | 스칼라 | ● `price` ← `cur_prc` (PRICE) · ○ `symbol` ← `stk_cd` (CODE) · ○ `base_price` ← `base_pric` (PRICE) · ○ `change` ← `pred_pre` (AMOUNT) · ○ `change_pct` ← `flu_rt` (RATE) · ○ `volume` ← `trde_qty` (QTY) · ○ `upper_limit` ← `upl_pric` (PRICE) · ○ `lower_limit` ← `lst_pric` (PRICE; 이름과 달리 하한가다) |
| `API_BOOK` | 스칼라 | ● `ask1` ← `sel_fpr_bid` (PRICE) · ● `ask1_qty` ← `sel_fpr_req` (QTY) · ● `bid1` ← `buy_fpr_bid` (PRICE) · ● `bid1_qty` ← `buy_fpr_req` (QTY) · ○ `book_time` ← `bid_req_base_tm` (TIME) |
| `API_MINUTE_BARS` | 목록 `stk_min_pole_chart_qry`, `extra_top=(stk_cd,)`, 식별 `bar_time`, 최신이 먼저 | ● `bar_time` ← `cntr_tm` (DATETIME) · ● `close` ← `cur_prc` · ● `open` ← `open_pric` · ● `high` ← `high_pric` · ● `low` ← `low_pric` (PRICE) · ● `volume` ← `trde_qty` (QTY) |
| `API_DAILY_BARS` | 목록 `stk_dt_pole_chart_qry`, `extra_top=(stk_cd,)`, 식별 `bar_date`, 최신이 먼저 | ● `bar_date` ← `dt` (DATE) · ● `close`/`open`/`high`/`low` ← 분봉과 같은 키 · ● `volume` ← `trde_qty` · ○ `turnover_mn` ← `trde_prica` (AMOUNT, **백만 원**) |
| `API_INSTRUMENTS` | 목록 `list`, 식별 `symbol` | ● `symbol` ← `code` (CODE) · ● `name` ← `name` (TEXT) · ○ `prev_close` ← `lastPrice` (PRICE) · ○ `audit` ← `auditInfo` · ○ `state` ← `state` · ○ `warning` ← `orderWarning` (TEXT) · ○ `listed_on` ← `regDay` (DATE) |
| `API_ORDER_BUY`, `API_ORDER_SELL` | 스칼라 | ● `order_no` ← `ord_no` (ORDER_NO; 없으면 `WireContractError`가 아니라 `BrokerAmbiguous`) · ○ `venue` ← `dmst_stex_tp` |
| `API_ORDER_CANCEL` | 스칼라 | ● `order_no` ← `ord_no` (취소 접수 번호) · ○ `orig_order_no` ← `base_orig_ord_no`, `orig_ord_no` (PARENT_NO) · ○ `canceled_qty` ← `cncl_qty` (QTY) |
| `API_CASH` | 스칼라 | ● `deposit` ← `entr` · ● `orderable` ← `ord_alow_amt` · ● `orderable_cash_only` ← `100stk_ord_alow_amt` · ○ `d2_estimated` ← `d2_entra` · ○ `unsettled_debt` ← `ch_uncla` (전부 AMOUNT) |
| `API_HOLDINGS` | 스칼라 + 목록 `acnt_evlt_remn_indv_tot`, `row_marker=symbol`, 식별 `symbol`, `extra_top=(tot_evlt_pl, tot_prft_rt, prsm_dpst_aset_amt, tot_loan_amt, tot_crd_loan_amt, tot_crd_ls_amt)` | 스칼라: ○ `total_eval` ← `tot_evlt_amt` · ○ `total_purchase` ← `tot_pur_amt` (AMOUNT). 행: ● `symbol` ← `stk_cd` (CODE, 접두 문자 있음) · ○ `name` ← `stk_nm` · ● `qty` ← `rmnd_qty` (QTY) · ● `sellable_qty` ← `trde_able_qty` (QTY) · ● `avg_cost` ← `pur_pric` (RATE) · ○ `eval_price` ← `cur_prc` (PRICE) |
| `API_OPEN_ORDERS` | 목록 `oso`, `row_marker=order_no`, 식별 `order_no` | ● `order_no` ← `ord_no` · ○ `orig_order_no` ← `orig_ord_no` (PARENT_NO) · ● `symbol` ← `stk_cd` (CODE) · ● `qty` ← `ord_qty` · ● `remaining_qty` ← `oso_qty` (QTY) · ○ `price` ← `ord_pric` (PRICE) · ○ `side_text` ← `io_tp_nm` · ○ `order_time` ← `tm` (TIME) · ○ `filled_amount` ← `cntr_tot_amt` (AMOUNT) |
| `API_FILLS_TODAY` | 목록 `cntr`, `row_marker=order_no`, 식별 없음(주문번호로 묶어 합산) | ● `order_no` ← `ord_no` · ● `symbol` ← `stk_cd` · ● `filled_qty` ← `cntr_qty` (QTY) · ◐ `fill_price` ← `[FILLS_PRICE_KEYS]` = `cntr_pric`, `cntr_uv` (PRICE; 체결량 > 0인 행에서 필수) · ○ `order_qty` ← `ord_qty` · ○ `remaining_qty` ← `oso_qty` · ○ `side_text` ← `io_tp_nm` · ○ `fee` ← `tdy_trde_cmsn` · ○ `tax` ← `tdy_trde_tax` (AMOUNT) · ○ `orig_order_no` ← `orig_ord_no` |
| `API_ORDER_HISTORY` | 목록 `acnt_ord_cntr_prps_dtl`, `row_marker=order_no`, 식별 `order_no` | ● `order_no` ← `ord_no` · ● `symbol` ← `stk_cd` (CODE, 접두 문자 있음) · ● `qty` ← `ord_qty` · ● `remaining_qty` ← `ord_remnq` · ● `filled_qty` ← `cntr_qty` (QTY) · ○ `price` ← `ord_uv` · ○ `fill_price` ← `cntr_uv` (PRICE) · ○ `orig_order_no` ← `ori_ord` (PARENT_NO) · ○ `side_text` ← `io_tp_nm` · ○ `change_text` ← `mdfy_cncl` · ○ `order_time` ← `ord_tm` (TIME) |
| `API_ACCOUNT_ID` | 스칼라 | ● `account_no` ← `acctNo` (TEXT) |

`probe_request`: 종목이 필요한 TR은 `{"symbol": PROBE_SYMBOL}`, `API_INSTRUMENTS`는 `MARKET_CODE[KOSPI]`, `API_DAILY_BARS`와 `API_ORDER_HISTORY`의 날짜 칸은 표지 `PROBE_TODAY`(보내는 쪽이 오늘 KST로 바꾼다), 주문 TR과 토큰 TR은 `None`(P1·P2·P7이 따로 다룬다).

**종목 표시 어휘** (`API_INSTRUMENTS`의 `audit`·`state`·`warning` → `InstrumentFlag`. `WARNING_FLAGS`만 값 전체로 견준다 — 한 자리 코드표라 부분 문자열로 보면 모르는 `10`이 `0`(표시 없음)에 맞는다. 나머지는 부분 문자열 검사이고 표의 순서대로 먼저 맞는 것을 쓴다)

| 상수 | 내용 |
|---|---|
| `AUDIT_NORMAL` | `정상` (표시 없음) |
| `AUDIT_FLAGS` | `투자주의` → `INVESTMENT_CAUTION` · `투자경고` → `INVESTMENT_WARNING` · `투자위험` → `INVESTMENT_RISK` |
| `WARNING_FLAGS` | `0` → 없음 · `1` → `INVESTMENT_CAUTION` · `2` → `LIQUIDATION` · `3` → `OVERHEATED` · `4` → `INVESTMENT_RISK` · `5` → `INVESTMENT_WARNING` |
| `STATE_SEPARATOR`, `STATE_FLAGS` | `\|`로 나눈 토큰마다: `관리종목` → `ADMINISTRATIVE` · `거래정지` → `TRADING_HALT` · `정리매매` → `LIQUIDATION` · `불성실` → `UNFAITHFUL_DISCLOSURE` · `단기과열` → `OVERHEATED` · `투자주의`/`투자경고`/`투자위험` → 위와 같음 · `증거금100` → `CREDIT_RESTRICTED` |
| `STATE_IGNORED` | `증거금`, `담보대출`, `신용가능` (표시가 아니다. `STATE_FLAGS` 다음에 검사) |
| `NAME_SPAC` / `NAME_ETN` | `스팩` → `SPAC` 표시 / `ETN` → `InstrumentClass.ETN` |

어느 표에도 맞지 않는 값·토큰은 `InstrumentFlag.OTHER`가 된다(닫힌 쪽).

### 3.4 스위치 등록부 (`WIRE_SWITCHES`, 33개)

기본값은 부록 B.1과 한 글자도 다르지 않아야 한다(테스트 `test_switch_defaults_match_appendix_b`가 이 표를 옮겨 적은 값과 비교한다).

| 스위치 = `WireConfig` 필드(소문자) | kind | 기본값 | 쓰는 곳 |
|---|---|---|---|
| `AUTH_SEND_API_ID_HEADER` | bool | `False` | 5.3 |
| `AUTH_REQUIRE_RETURN_CODE` | bool | `False` | 5.2 |
| `TOKEN_EXPIRES_TZ` | choice `KST`,`UTC` | `KST` | 5.3 |
| `TOKEN_MIN_ISSUE_INTERVAL_S` | int | `600` | 5.3 |
| `EXPIRED_TOKEN_SIGNALS` | list ⊆ `body_code`,`top_code`,`http_401` | 셋 다 | 5.2 |
| `PAGING_FIRST_REQUEST` | choice `send_n`,`omit` | `send_n` | 8.2 |
| `SEND_ACCOUNT_NO` | bool | `False` | 8.1 |
| `ACCOUNT_GUARD` | bool | `True` | 8.3 |
| `ORDER_VENUE` | str | `KRX` | 6.2 |
| `ORDER_TYPE_CODE_LIMIT` / `ORDER_TYPE_CODE_MARKET` | str | `0` / `3` | 6.2 |
| `ORDER_MARKET_PRICE_VALUE` | choice `empty`,`omit`,`zero` | `empty` | 6.2 |
| `CANCEL_ALL_QTY_VALUE` | str | `0` | 6.2 |
| `ORDERS_RESEND_AFTER_REAUTH` | bool | `True` | 5.2 |
| `ORDERS_RESEND_ON_RATE_LIMIT` | bool | `False` | 8.3 |
| `OPEN_ORDERS_SHAPE` | choice `all_symbols`,`by_symbol` | `all_symbols` | 8.3 |
| `QUERY_VENUE_CODE` | str | `0` | 6.2 |
| `FILLS_PRICE_KEYS` | list | `cntr_pric`,`cntr_uv` | 6.2 |
| `PRICE_ABS` | bool | `True` | 3.9 |
| `QUERY_BUSY_RETRY` | bool | `True` | 4.3, 5.2 |
| `WS_ACCOUNT_REG_ITEM` | choice `empty_list`,`blank_string` | `empty_list` | 7.1 |
| `WS_SESSION_INFO_SEPARATE_REG` | bool | `True` | 7.5 |
| `WS_MAX_SYMBOLS` | int | `100` | 7.5 |
| `WS_USE_BOOK_STREAM` | bool | `True` | 7.5 |
| `WS_FILL_QTY_SOURCE` | choice `crosscheck`,`cumulative_only` | `crosscheck` | 7.2 |
| `WS_WATCHDOG_S` | int | `60` | 7.4 |
| `WS_CONTROL_SPACING_MS` | int | `300` | 7.5 |
| `LIMIT_MOCK_PER_TR_MS` | int | `1100` | 3.5 |
| `LIMIT_PROD_ACCOUNT_MS` / `LIMIT_PROD_QUOTE_MS` / `LIMIT_PROD_ORDER_MS` | int | `1100` / `350` / `220` | 3.5 |
| `LIMIT_GLOBAL_MS` | int | `200` | 4.1 |
| `LIMIT_OVERRIDES` | json (`{api_id: ms}`) | `{}` | 3.5 |

```python
def resolve_wire(env: KiwoomEnv, overrides: Mapping[str, object]) -> WireConfig:
    """기본값 위에 운영자 값(TraderSettings.wire_switch_overrides())을 덮는다.
    Raises ConfigError: 모르는 이름, kind·choices 위반, int ≤ 0, ORDER_VENUE가 ORDER_VENUE_FORBIDDEN에 있음,
    두 주문 유형 코드가 같음(앞의 0을 떼고 견준다), LIMIT_OVERRIDES의 값이 양의 정수가 아니거나 그 api-id가
    TR 표에 없거나 AUTH 차선임."""
def wire_switch_values(wire: WireConfig) -> dict[str, JsonPlain]:
    """kv `broker/wire_switches`에 쓸 {스위치 이름: 값}. list는 JSON 배열, 33개 전부."""
```

`ORDER_VENUE_FORBIDDEN = frozenset({"NXT", "SOR"})` — W-5의 "거래소는 하나뿐"을 설정 단계에서 막는다.

### 3.5 한도 표

```python
def base_intervals_ms(env: KiwoomEnv, wire: WireConfig) -> dict[str, int]:
    """api_id → 기본 최소 간격(ms). AUTH 차선의 TR은 넣지 않는다(limiter 밖)."""
```

| 환경 | `QUOTE` 차선 | `ACCOUNT` 차선 | `ORDER` 차선 | 표에 없는 api-id(`default_interval_ms`) |
|---|---|---|---|---|
| `MOCK`, `SIM` | `wire.limit_mock_per_tr_ms` | 같음 | 같음 | 같음 |
| `PROD` | `wire.limit_prod_quote_ms` | `wire.limit_prod_account_ms` | `wire.limit_prod_order_ms` | `wire.limit_prod_account_ms`(가장 느린 값) |

그 위에 `wire.limit_overrides[api_id]`가 있으면 그 값으로 바꾼다. 조립 단계는 `settings.reprice_interval_problem(base_intervals_ms(...)[API_ORDER_CANCEL])`로 재호가 주기를 검사한다(문제가 있으면 `ConfigError`).

### 3.6 코드 표와 정규식

| 상수 | 값 | 뜻 |
|---|---|---|
| `REAUTH_CODES` | `8005`, `8031`, `8103` | 토큰 재발급 뒤 1회 다시 해 볼 수 있다 |
| `FATAL_AUTH_CODES` | `8001`, `8002`, `8010`, `8030`, `8050`, `8052` | 자격 증명·IP·환경 불일치. 발급 중단(래치) |
| `RATE_CODES` / `RATE_GLOBAL_CODES` | `1700`, `1701`, `1702` / `1701` | 유량 초과 / 그중 "전체 한도" |
| `BUSY_CODES` | `1687` | 일시적 과부하(잠정) |
| `UNEXPECTED_CODES` | `1999` | 서버의 예기치 못한 오류 → 애매 |
| `CLIENT_BUG_CODES` | `1501`, `1504`, `1505`, `1511`~`1517` | 우리 요청의 결함 |
| `AUTH_HEADER_HINT_CODES` | `1501`, `1512` | 발급에 `H_API_ID`가 필요하다는 신호(P1) |
| `MISSING_INPUT_CODES` | `1511` | 필수 입력 누락(P3·P4의 스위치 제안) |
| `SYMBOL_REJECT_CODES` | `1901`, `1902`, `1903`, `RC4007` | 종목 자체가 사유(`BrokerRejected.symbol_level`) |
| `UNSUPPORTED_CODES` | `8104`, `8200`, `1505` | 이 환경·계좌에서 TR 미지원 |
| `HTTP_UNAUTHORIZED` / `HTTP_TOO_MANY` | `401` / `429` | |
| `RE_GATEWAY_CODE` | `\[(\d{4})(?::\|\])` | 응답 문구의 대괄호 코드 |
| `RE_BUSINESS_CODE` | `\(([A-Z]{0,2}\d{4,6}):([^)]*)\)` | 괄호 안 업무 코드 |
| `RE_WS_CODE` | `CODE=(\d{4,6})` | WS 응답 문구의 코드 |
| `RE_QUOTA_N` / `RE_QUOTA_API` | `유량\s*=\s*(\d+)` / `API\s*ID\s*=\s*([A-Za-z0-9]+)` | 유량 거부 문구의 한도·대상 |
| `WORD_BUY` / `WORD_SELL` / `WORD_MODIFY` / `WORD_CANCEL` | `매수` / `매도` / `정정` / `취소` | 방향·동작 낱말(부분 문자열 검사만) |

### 3.7 WebSocket 상수

| 상수 | 값 |
|---|---|
| `K_TRNM`, `WS_LOGIN`, `WS_PING`, `WS_REG`, `WS_REMOVE`, `WS_REAL`, `WS_SYSTEM` | `trnm`; `LOGIN`, `PING`, `REG`, `REMOVE`, `REAL`, `SYSTEM` |
| `K_TOKEN`, `K_GRP_NO`, `K_REFRESH`, `REFRESH_KEEP`, `K_DATA`, `K_ITEM`, `K_TYPE`, `K_VALUES`, `K_CODE`, `K_MESSAGE` | `token`, `grp_no`, `refresh`, `1`, `data`, `item`, `type`, `values`, `code`, `message` |
| `RT_ORDER` / `RT_BALANCE` / `RT_TICK` / `RT_BOOK` / `RT_SESSION` / `RT_VI` | `00` / `04` / `0B` / `0D` / `0s` / `1h` (대소문자 구분) |
| `GRP_ACCOUNT` / `GRP_HOLDINGS` / `GRP_WATCH` / `GRP_SESSION` | `1` / `2` / `3` / `4` |
| `WS_ACCOUNT_ITEMS` | `{"empty_list": (), "blank_string": ("",)}` (`[WS_ACCOUNT_REG_ITEM]`) |
| `WS_SESSION_ITEMS` | `("",)` |
| `WS_SIDE_SELL` / `WS_SIDE_BUY` | `1` / `2` |
| `WS_REJECT_NONE` | `("", "0")` — 거부 사유 FID가 이 값이면 거부가 아니다 |
| `WS_STATUS_FILLED` | `체결` — 주문 프레임의 상태 글에 이 낱말이 있어야 체결로 본다(7.2절) |

프레임 모양: LOGIN `{trnm, token}`(토큰은 접두어 없이), 등록 `{trnm, grp_no, refresh: REFRESH_KEEP, data: [{item: [...], type: [...]}]}`, 해제는 `refresh` 없이 같은 모양, 응답 `{trnm, return_code, return_msg}`(묶음·종목을 되돌려 주지 않는다), 실시간 `{trnm: REAL, data: [{type, name, item, values: {FID: 값}}]}`, 공지 `{trnm: SYSTEM, code, message}`, PING은 `{trnm: PING, …}`(받은 글자 그대로 되돌린다).

**FID 표** (`FID_*: Mapping[str, str]` — 논리 이름 → FID. ● = 없으면 그 항목을 버린다)

| 표 | 논리 이름 = FID |
|---|---|
| `FID_ORDER` (`RT_ORDER`) | `account`=`9201` · ● `order_no`=`9203` · ● `symbol`=`9001` · `status_text`=`913` · `order_qty`=`900` · `order_price`=`901` · `remaining_qty`=`902` · `orig_order_no`=`904` · `kind_text`=`905` · `side_code`=`907` · `time`=`908` · `exec_no`=`909` · `exec_price`=`910` · `exec_qty`=`911` · `unit_exec_qty`=`915` · `fee`=`938` · `tax`=`939` · `reject_reason`=`919` |
| `FID_BALANCE` (`RT_BALANCE`) | `account`=`9201` · ● `symbol`=`9001` · `qty`=`930` · `avg_cost`=`931` · `sellable_qty`=`933` |
| `FID_TICK` (`RT_TICK`) | ● `price`=`10` · `time`=`20` · `change_pct`=`12` · `cum_volume`=`13` |
| `FID_BOOK` (`RT_BOOK`) | ● `ask1`=`41` · ● `bid1`=`51` · ● `ask1_qty`=`61` · ● `bid1_qty`=`71` · `time`=`21` |
| `FID_SESSION` (`RT_SESSION`) | ● `code`=`215` · `time`=`20` |
| `FID_VI` (`RT_VI`) | ● `symbol`=`9001` · `kind`=`9068` · `release_time`=`1224` · `time`=`1223` |

`SESSION_CODE_PHASE: Mapping[str, SessionPhase]` = `0` → `OPENING_AUCTION`, `3` → `CONTINUOUS`, `2` → `CLOSING_AUCTION`, `4`·`8`·`9` → `POST_CLOSE`. `SESSION_CODES_KNOWN` = `0 3 2 4 8 9 a b c d e f o s P Q R S T U V`(대소문자 구분). 표에 없는 코드는 `phase=None`으로 넘기고, `SESSION_CODES_KNOWN`에도 없으면 드리프트로 센다.

### 3.8 `ALL_WIRE_NAMES`

`ALL_WIRE_NAMES: frozenset[str]` = W-1 가드가 `broker/kiwoom/`·`sim/` 밖에서 0건임을 확인하는 **식별력 있는 이름**의 집합이다. 포함 규칙(모듈 끝의 조립 코드가 그대로 구현):

1. 16개 api-id, 모든 `PATH_*`, 하이픈이 든 헤더 이름(`H_API_ID`, `H_CONT_YN`, `H_NEXT_KEY`).
2. `TR`의 모든 `Req.key`, `F.keys`, `list_key`, `extra_top`과 `K_RETURN_CODE`, `K_RETURN_MSG`, `K_GRP_NO`, `K_TRNM` 가운데 **길이 6 이상이고 `_`를 포함하는** 이름.
3. 제외(`WIRE_NAMES_UNGUARDED`에 따로 모아 문서화): 숫자뿐인 이름(FID, 코드 값), 길이 5 이하, 낙타 표기 키(`API_INSTRUMENTS`의 행 키, `acctNo`), 한글 낱말, 일반 낱말(`token`, `appkey`, `secretkey`, `authorization`, `content-type`, `grant_type`, `token_type`, `client_credentials`, `KRX`, `data`, `item`, `type`, `values`, `refresh`, `code`, `message`, `name`, `list`, `state`).

`appkey`·`secretkey`·`token`은 `obs/redact.py`가 가림 패턴으로 정당하게 갖는 낱말이라 가드 대상이 아니다. 가드는 (a) 문자열 리터럴의 **전체 값**이 이 집합에 있거나 (b) api-id 모양의 낱말이 파일 글 어디든(주석 포함) 있으면 위반으로 본다(14절 A-T3).

### 3.9 `codec.py`

```python
def text(raw: object) -> str | None
def price(raw: object, *, abs_sign: bool = True) -> int | None
def qty(raw: object) -> int | None
def amount(raw: object) -> int | None
def rate(raw: object) -> Decimal | None
def symbol(raw: object) -> str | None
def order_no(raw: object) -> str | None
def parent_no(raw: object) -> str | None
def date_kst(raw: object) -> date | None
def time_kst(raw: object) -> time | None
def datetime_kst(raw: object, *, tz: tzinfo = KST) -> datetime | None      # aware UTC
def return_code(raw: object) -> int | None                                  # 0, "0", "0000" → 0
def convert(kind: Kind, raw: object, *, wire: WireConfig) -> object | None  # Kind별 분기(PRICE는 wire.price_abs)
def side_of(raw: object) -> Side | None    # 방향 글. WORD_BUY만 있으면 BUY, WORD_SELL만 있으면 SELL, 둘 다거나 둘 다 없으면 None

def extract(fields: Sequence[F], obj: Mapping[str, object], *, wire: WireConfig, api_id: str) -> dict[str, object | None]:
    """논리 이름 → 변환한 값(선택 필드는 없으면 None). 필수 필드는 한꺼번에 모아 WireContractError(api_id=…):
    키가 없으면 첫 와이어 키를 missing_keys에, 키는 있는데 빈 값·해석 불가면 "<논리 이름>:empty"를 unexpected_keys에.
    스위치에 달린 두 필드는 이미 적용돼 있다(다시 옮기지 않는다): 토큰의 expires_at은 TOKEN_EXPIRES_TZ를 반영한 UTC 순간,
    당일 체결의 fill_price는 FILLS_PRICE_KEYS의 키에서 읽은 값이다."""
def rows_of(tr: TrSpec, body: Mapping[str, object]) -> list[Mapping[str, object]]:
    """목록 행. tr.list_key가 배열이면 그것, 아니면 row_marker의 와이어 키를 가진 객체들의 첫 최상위 배열,
    그것도 없으면 WireContractError(missing_keys=(list_key,)). 원소는 있는데 객체가 하나도 없는 배열도 같은 오류다.
    객체가 아닌 원소와 '패딩 행'은 버린다. 패딩 행 = row_identity(없으면 row_marker) 필드의 키가 있고 값이 전부 빈 행.
    단 complete_required인 목록에서는 필수 수량(QTY)도 전부 비었거나 0이어야 패딩이다. 그 밖의 행(식별 키가 아예 없는 행,
    수량이 적힌 행)은 남겨 extract가 조회 전체를 실패시킨다 — 버리면 살아 있는 주문이 "목록에 없음"이 되어 대사가 취소로 닫는다."""
def unknown_top_keys(tr: TrSpec, body: Mapping[str, object]) -> tuple[str, ...]:
    """목록 TR에서만: 봉투·list_key·scalars·extra_top에 없는 최상위 키 이름(정렬). 그 밖의 TR은 ()."""

def enc_int(value: int) -> str            # 0 채움 없는 10진수. bool·음수는 ValueError
def enc_symbol(value: str) -> str         # ^[0-9A-Z]{6}$ 검사 후 그대로. 접두·접미를 붙이지 않는다
def enc_date(day: date) -> str            # YYYYMMDD. datetime은 ValueError(UTC 순간의 날짜가 나가는 실수)
def to_wire_keys(fields: Sequence[F | Req], values: Mapping[str, object]) -> dict[str, object]
    # 논리 이름 → 와이어 키(F는 첫 키). 테스트용. 모르는 논리 이름은 KeyError

@dataclass(frozen=True, slots=True)
class KeyDiff:                             # doctor P4·P12의 키 대조 결과(이름뿐, 값 없음)
    missing_required: tuple[str, ...]      # 없는 필수 필드의 첫 와이어 키(최상위 + 행)
    unknown_top: tuple[str, ...]           # 봉투·list_key·scalars·extra_top에 없는 최상위 키
    unknown_row: tuple[str, ...]           # 앞 sample_rows행의 키 합집합 − rows의 키
    row_count: int                         # 패딩 행을 뺀 수
    missing_optional: tuple[str, ...] = () # 오지 않은 선택 필드의 논리 이름(아래 규칙)
    unparseable: tuple[str, ...] = ()      # 값이 왔는데 그 Kind로 읽지 못한 필드의 논리 이름(필수·선택)
def key_diff(tr: TrSpec, body: Mapping[str, object], *, wire: WireConfig, sample_rows: int = 20) -> KeyDiff

def key_fingerprint(app_key: str) -> str                    # SHA-256 16진수의 앞 8자
def account_identity_of(account_no: str) -> AccountIdentity # 아래 규칙
def mask_accounts(text_: str) -> str                        # JSON 글에서 ACCOUNT_KEYS와 실시간 프레임의 계좌 FID(FID_ORDER·FID_BALANCE의
                                                            # account) 값을 끝 4자리만 남긴다. 배열·객체면 그 안의 글과 수 전부

class DriftThrottle:                                        # wire_drift 이벤트 억제(메모리)
    def __init__(self, interval_s: float = 3600.0) -> None
    def should_report(self, api_id: str, *, breaking: bool, now_monotonic: float) -> bool
        # (api_id, breaking)마다 interval_s에 한 번만 True
```

**`KeyDiff`의 마지막 두 칸**: 선택 필드의 키 이름이 틀리면 실행 중에는 조용히 `None`이 된다(상한가 모름, 비용 미보정). 그것을 `doctor`가 드러낸다. 둘 다 논리 이름만, `spec`의 선언 순서로(최상위, 이어서 행), 중복 없이 싣고 값은 싣지 않는다.

- `missing_optional`: 와이어 키가 하나도 오지 않은 선택 필드. 최상위 필드는 본문에서, 행의 필드는 앞 `sample_rows`행 **전부**에서 없을 때다. 행이 0개면 행의 필드는 넣지 않는다(모르는 것이지 없는 것이 아니다).
- `unparseable`: 값이 왔는데 `extract`와 같은 방법으로 읽어 `None`인 필드(앞 `sample_rows`행 가운데 하나라도). 값이 온 것이 아닌 경우 = 빈 값, `null`, 0과 부호·구분 기호(`+ - . , : /`)만으로 된 글 — 가격 0이나 0으로 채운 날짜는 "값 없음"의 표기다.

**해석 규칙(받는 방향)**

| Kind | 규칙 | 빈 값 |
|---|---|---|
| 수 공통 | 문자열은 `strip` 후 `^([+-]*)([0-9][0-9,]*(?:\.[0-9]+)?)$`. 콤마 제거. **부호열에 `-`가 하나라도 있으면 음수**(이중 부호 허용). 0 채움은 그대로 읽는다. `int`는 그대로, `float`는 정수값일 때만, `bool`과 그 밖의 타입은 `None` | `""`·공백·`None` → `None`. **빈 값은 0이 아니다** |
| `PRICE` | 소수부가 있으면 `None`. `abs_sign`이면 절댓값(부호는 등락 표시), 아니면 음수는 `None`. 결과가 0 이하면 `None` | `None` |
| `QTY` | 절댓값 정수(틱 거래량의 부호는 방향 표시) | `None` |
| `AMOUNT` | 부호를 지키는 정수(소수부가 있으면 `None`) | `None` |
| `RATE` | `Decimal`, 부호 유지 | `None` |
| `CODE` | `^([AJQ])?([0-9A-Z]{6})(?:_(NX\|AL))?$`의 가운데 6자. 숫자가 아닌 글자를 지우지 않는다 | `None` |
| `ORDER_NO` | `strip`만. 정수 변환·길이 검사·0 제거 금지 | `""` → `None` |
| `PARENT_NO` | `ORDER_NO`와 같되 전부 `0`이면 `None`(원주문 없음) | `None` |
| `DATE` / `TIME` / `DATETIME` | `YYYYMMDD` / `HHMMSS` 또는 `HH:MM:SS` / 14자리. 시간대 표기가 없으므로 KST로 읽고 UTC로 바꾼다 | `None` |
| `TEXT` | `str(raw).strip()` | `""` → `None` |

**보내는 방향**: 수량·가격은 `enc_int`(0 채움·부호·콤마 없음), 종목은 `enc_symbol`, 날짜는 `enc_date`. "잔량 전부"와 "시장가의 단가"는 수에서 만들지 않고 `wire`의 리터럴을 그대로 쓴다(6.2절).

**계좌 지문**: `account_identity_of(no)` = 숫자만 남긴 `n`에 대해 `fingerprint = sha256(("acct:" + n).encode()).hexdigest()`, `masked = "****" + n[-4:]`. `n`이 4자 미만이면 `WireContractError`. (`ops.md`의 `AccountGuard`가 `KIWOOM_ACCOUNT_NO`로 만드는 대체 지문과 같은 식이다. 원문은 어디에도 남기지 않는다.)

**골든 사례**(`tests/unit/broker/test_codec.py`가 그대로 표로 갖는다)

| 입력 | 함수 | 결과 |
|---|---|---|
| `"+70000"`, `"-16500"`, `"000000073000"`, `71800`(JSON 수) | `price` | 70000, 16500, 73000, 71800 |
| `"0"`, `""`, `"46.25"`, `True`, `"-16500"`(`abs_sign=False`) | `price` | 전부 `None` |
| `"000000000000003"`, `"+82"`, `"-17"`, `"0"` | `qty` | 3, 82, 17, 0 |
| `"-00000000196888"`, `"--714"`, `"1,234"`, `"000000017598258"` | `amount` | −196888, −714, 1234, 17598258 |
| `"-52.71"`, `"+0.16"`, `"46.25"` | `rate` | `Decimal("-52.71")`, `Decimal("0.16")`, `Decimal("46.25")` |
| `"A005930"`, `"005930_AL"`, `"Q500001"`, `"0015B0"`, `"5930"` | `symbol` | `005930`, `005930`, `500001`, `0015B0`, `None` |
| `"0000139"`, `" 0000139 "`, `""` | `order_no` | `0000139`, `0000139`, `None` |
| `"0000000"`, `"0000014"` | `parent_no` | `None`, `0000014` |
| `"154113"`, `"13:05:43"`, `"2561"` | `time_kst` | 15:41:13, 13:05:43, `None` |
| `"20241107083713"`(KST) / 같은 값(UTC) | `datetime_kst` | `2024-11-06T23:37:13Z` / `2024-11-07T08:37:13Z` |
| `0`, `"0"`, `"0000"`, `3`, `"8005"`, `None` | `return_code` | 0, 0, 0, 3, 8005, `None` |
| `"매수"`, `"현금매수"`, `"매도"`, `"매도취소"`, `"매수매도"`, `"정정"`, `""`, `None` | `side_of` | `BUY`, `BUY`, `SELL`, `SELL`, `None`, `None`, `None`, `None` |

---

## 4. W2-01 — `broker/resilience/` (와이어를 모른다)

이 패키지는 `spec`을 import하지 않는다. 와이어에서 온 것(차선 표, 간격, 주문 api-id 집합, 코드 집합)은 전부 `RunnerPolicy`의 평범한 값으로 주입받는다. 주석·독스트링에도 api-id 모양의 낱말을 쓰지 않는다(W-1 가드가 파일 글 전체를 본다).

### 4.1 `limiter.py` — `SpacingLimiter`

```python
RANK_ORDER: Final = 0        # 주문 차선
RANK_HIGH: Final = 1         # 조회, CallPriority.HIGH
RANK_NORMAL: Final = 2       # 조회, CallPriority.NORMAL
LEARN_UNIT_MS: Final = 1100        # 한도 N을 알 때의 목표 간격 = ceil(LEARN_UNIT_MS / N)
LEARN_SQUEEZE: Final = 1.25        # 목표 간격을 이미 지키는데도 거절당하면 곱한다
LEARN_MAX_MS: Final = 5000
PENALTY_MIN_MS: Final = 1000       # 거절 직후 그 api-id를 쉬게 하는 최소 시간
GLOBAL_PENALTY_MS: Final = 1000    # 전체 한도 거절 때 전역 슬롯을 한 번 쉬게 한다

class SpacingLimiter:
    def __init__(self, clock: Clock, *, base_interval_ms: Mapping[str, int], default_interval_ms: int,
                 global_interval_ms: int, lane_of: Mapping[str, CallLane]) -> None: ...
    async def acquire(self, api_id: str, *, rank: int, deadline_at: datetime) -> None:
        """내 차례가 올 때까지 기다린다. Raises BrokerNotSent(api_id=…, cause_kind=OrderReason.LIMITER_TIMEOUT.value):
        기한 안에 차례가 올 수 없다(판정되는 즉시. 기한까지 기다리지 않는다)."""
    def learn(self, api_id: str, *, limit_n: int | None, global_scope: bool = False) -> LearnedLimit: ...
    def restore(self, limits: Iterable[LearnedLimit]) -> None: ...     # interval_ms가 지금 값보다 클 때만 올린다
    def snapshot(self) -> tuple[LearnedLimit, ...]: ...                 # 아는 api-id 전부(학습하지 않은 것은 hits=0, learned_at=None), api_id 순
    def interval_ms(self, api_id: str) -> int: ...
```

**모형**: api-id마다 "시작과 시작 사이의 최소 간격" 하나, 모든 호출에 걸친 전역 간격 `G = global_interval_ms`(`wire.limit_global_ms`) 하나. 토큰 버킷이 아니다(몰아 쓰기 없음). 엄격한 우선순위이고 나이 보정(ageing)은 없다. 간격은 하루 안에서 늘기만 한다.

**상태**(전부 루프 스레드 전용, 락 없음): `_interval[api]`(ms), `_next_at[api]`·`_global_next_at`(`clock.monotonic()` 초), `_waiters: list[_Waiter(rank, seq, api_id, wake: asyncio.Event)]`, `_seq`, `_learned[api]`.

정의: `ready_at(w) = max(_next_at[w.api_id], _global_next_at)`. `blocks(v, w)`(v가 w를 막는다):

| v와 w | 조건 |
|---|---|
| 같은 api-id | `(v.rank, v.seq) < (w.rank, w.seq)` |
| 다른 api-id, v가 더 높은 순위(`v.rank < w.rank`) | `ready_at(v) <= now + G` (**주문 보류 규칙**: 곧 나갈 수 있는 상위 순위 호출 앞에서 전역 슬롯을 쓰지 않는다) |
| 다른 api-id, 같은 순위 | `v.seq < w.seq and ready_at(v) <= now` |

세 경우 모두 `(v.rank, v.seq) < (w.rank, w.seq)`이므로 순환 대기는 없다.

**`acquire` 알고리즘**

1. `w`를 만들어 `_waiters`에 넣는다(`seq`는 단조 증가).
2. 반복:
   1. `now = clock.monotonic()`, `remaining = seconds_between(clock.now(), deadline_at)`, `ready = ready_at(w)`.
   2. `remaining <= 0` 또는 `ready − now >= remaining`이면 `BrokerNotSent(cause_kind="limiter_timeout")`. (`_next_at`은 뒤로만 움직이고 막는 호출은 더 늦출 뿐이므로 이 판정은 안전하다.)
   3. `ready <= now`이고 `blocks(v, w)`인 v가 없으면 **통과**: `_next_at[api] = now + _interval[api]/1000`, `_global_next_at = now + G/1000`, 반복을 끝낸다.
   4. `w.wake.clear()`. 기다릴 시간 `t = remaining`(막혀 있고 준비됨) 또는 `min(ready − now, remaining)`(아직 준비 안 됨).
   5. `await clock.wait_for(w.wake.wait(), t)`; `TimeoutError`는 삼키고 2로 돌아간다.
3. `finally`: `w`를 `_waiters`에서 빼고 남은 대기자의 `wake`를 전부 `set()`한다(통과·기한·취소 어느 경우든).

간격은 호출 **시작** 기준이다. 응답 시간은 간격에 넣지 않는다.

**`learn` 알고리즘**(서버가 유량으로 거절했을 때 `CallRunner`가 부른다)

1. `cur = _interval[api]`, `target = ceil(LEARN_UNIT_MS / limit_n)`(`limit_n >= 1`일 때) 아니면 `LEARN_UNIT_MS`.
2. `new = max(cur, target)`. `new == cur`이면(이미 그 간격인데 거절) `new = min(ceil(cur × LEARN_SQUEEZE), LEARN_MAX_MS)`. 단 `cur >= LEARN_MAX_MS`면 그대로.
3. `_interval[api] = new`; `_next_at[api] = max(_next_at[api], now + max(new, PENALTY_MIN_MS)/1000)`.
4. `global_scope`면 `_global_next_at = max(_global_next_at, now + GLOBAL_PENALTY_MS/1000)`(한 번만. `G`는 바꾸지 않는다).
5. `_learned[api] = LearnedLimit(api_id, lane=lane_of.get(api, QUOTE), base_interval_ms, interval_ms=new, advertised_limit_n=limit_n, hits=이전+1, learned_at=clock.now())`를 돌려준다.

표에 없는 api-id는 `default_interval_ms`로 처음 볼 때 등록된다.

### 4.2 `breaker.py` — `LaneBreaker`

```python
class BreakerState(StrEnum):
    CLOSED = "closed"; OPEN = "open"; HALF_OPEN = "half_open"

class LaneBreaker:
    def __init__(self, clock: Clock, *, lane: CallLane, fail_threshold: int, open_s: float) -> None: ...
    def check(self) -> None: ...                       # Raises BrokerUnavailable(lane=…, retry_after_s=…)
    def record_success(self) -> None: ...
    def record_failure(self, *, open_for_s: float | None = None) -> bool: ...   # True = 이번에 CLOSED → OPEN이 됐다
    def release(self) -> None: ...                     # 판정 없이 끝난 시도(반열림 탐침 자리를 돌려준다)
    def state(self) -> BreakerState: ...
    def consecutive(self) -> int: ...
```

차선별로 하나씩(`QUOTE`, `ACCOUNT`, `ORDER`). `AUTH` 차선에는 없다(토큰 발급의 보호는 발급 간격과 래치다).

| 상태 | 사건 | 다음 | 동작 |
|---|---|---|---|
| `CLOSED` | `record_failure()` (누적 < `fail_threshold`) | `CLOSED` | 누적 +1 |
| `CLOSED` | `record_failure()` (누적 = `fail_threshold`) 또는 `open_for_s`가 주어짐 | `OPEN` | `open_until = monotonic + (open_for_s or open_s)`, `True` 반환 |
| `CLOSED` | `record_success()` | `CLOSED` | 누적 = 0 |
| `OPEN` | `check()` (`open_until` 전) | `OPEN` | `BrokerUnavailable(retry_after_s=남은 초)` |
| `OPEN` | `check()` (`open_until` 이후) | `HALF_OPEN` | 이 호출이 탐침이다(통과) |
| `HALF_OPEN` | `check()` (탐침 진행 중) | `HALF_OPEN` | `BrokerUnavailable(retry_after_s=1.0)` |
| `HALF_OPEN` | `record_success()` | `CLOSED` | 누적 = 0 |
| `HALF_OPEN` | `record_failure()` | `OPEN` | 다시 `open_s`(또는 `open_for_s`). `False` 반환(같은 장애의 연장) |
| `HALF_OPEN` | `release()` | `OPEN` | `open_until = 지금`(다음 `check()`가 새 탐침) |

기본값: `fail_threshold` = `KIWOOM_BREAKER_FAIL_THRESHOLD`(5), `open_s` = `KIWOOM_BREAKER_OPEN_S`(30).

**시도 결과 → 차단기** (`CallRunner`가 적용)

| 시도의 결과 | 처리 |
|---|---|
| 성공, `BrokerRejected`, `WireContractError`, `BrokerRateLimited`, `BrokerAuthExpired`, `BrokerAuthFatal(delivery=RESPONDED)` | `record_success()` — 서버가 답했다 |
| `BrokerNotSent`(아래 두 사유 제외), `BrokerAmbiguous`(5xx·기한 초과 포함) | `record_failure()` |
| `BrokerMaintenance` | `record_failure(open_for_s=error.retry_after_s)` — 한 번에 연다(120초) |
| `BrokerNotSent`(사유 `limiter_timeout`, `gate_closed` = `errors.NOT_SENT_GATE_CLOSED`), `BrokerUnavailable`, `BrokerAuthFatal(delivery=NOT_SENT)`(래치), `CancelledError`, `ContractError` | `release()` — 서버 건강과 무관(우리가 보내지 않기로 했다) |

### 4.3 `runner.py` — `CallRunner`

```python
SEND_GUARD_GRACE_S: Final = 0.5     # send 자신의 기한 처리가 먼저 끝나도록 러너의 보호 기한에 더하는 여유
SKEW_SAMPLES: Final = 5
JITTER: Final = (0.8, 1.2)

@dataclass(frozen=True, slots=True)
class RunnerPolicy:
    env: KiwoomEnv
    lane_of: Mapping[str, CallLane]
    order_api_ids: frozenset[str]
    base_interval_ms: Mapping[str, int]
    default_interval_ms: int
    global_interval_ms: int
    busy_codes: frozenset[str] = frozenset()          # 비면 "과부하" 재시도가 꺼진다
    global_rate_codes: frozenset[str] = frozenset()
    query_max_attempts: int = 3
    backoff_s: tuple[float, ...] = (0.5, 1.0, 2.0)
    busy_wait_s: float = 2.0
    breaker_fail_threshold: int = 5
    breaker_open_s: float = 30.0

class CallRunner:                                     # core.ports_broker.CallRunnerPort
    def __init__(self, policy: RunnerPolicy, *, clock: Clock, rng: Rng, db: DatabasePort, kv: KvRepo,
                 events: EventPublisher) -> None: ...
    async def start(self) -> None: ...                # 학습 표 복원 + 현재 표 기록. 멱등
    async def run_query[T](self, api_id, send, *, deadline_at, priority=CallPriority.NORMAL) -> T: ...
    async def run_order[T](self, api_id, send, *, deadline_at) -> T: ...
    def learned_limits(self) -> tuple[LearnedLimit, ...]: ...
    def clock_skew_s(self) -> float | None: ...
    # 포트 밖(조립 루트·어댑터·doctor가 쓴다)
    def observe_server_time(self, server_time: datetime, *, received_at: datetime) -> None: ...
    def breaker_state(self, lane: CallLane) -> BreakerState: ...   # AUTH 차선은 언제나 CLOSED
    @property
    def limiter(self) -> SpacingLimiter: ...
```

`SpacingLimiter`와 `LaneBreaker` 세 개는 `CallRunner`가 `policy`로 직접 만든다(주입하지 않는다).

**`run_query` 의사 코드**

1. `api_id in policy.order_api_ids` → `ContractError`(조회 차선으로 주문 TR을 보낼 수 없다. 전송 없음).
2. `lane = policy.lane_of.get(api_id, CallLane.QUOTE)`; `breaker = 그 차선`; `rank = RANK_HIGH if priority is HIGH else RANK_NORMAL`; `attempt = 0`; `reauth_used = False`.
3. 반복:
   1. `attempt += 1`; `breaker.check()`(열려 있으면 `BrokerUnavailable`이 그대로 나간다. 재시도 없음).
   2. `await limiter.acquire(api_id, rank=rank, deadline_at=deadline_at)`. 실패하면 `breaker.release()` 후 그대로 던진다.
   3. `remaining = seconds_between(clock.now(), deadline_at)`. `<= 0`이면 `breaker.release()`, `BrokerNotSent(cause_kind="limiter_timeout")`.
   4. `result = await clock.wait_for(send(), remaining + SEND_GUARD_GRACE_S)`.
      - 정상 → `breaker.record_success()`, `return result`.
      - `TimeoutError` → `err = BrokerAmbiguous(api_id=api_id)`.
      - `BrokerError` → `err = 그것`.
      - `CancelledError` → `breaker.release()`, 다시 던진다.
      - 그 밖의 `Exception` → `err = BrokerAmbiguous(api_id=api_id)`, WARNING 로그에 예외 타입 이름.
   5. 4.2절 표로 차단기를 갱신한다. `record_failure()`가 `True`면 `broker.call_failed`를 낸다(아래).
   6. 아래 재시도 표로 `(retry, wait_s)`를 정한다. `retry`가 아니면 `raise err`.
   7. `wait_s >= seconds_between(clock.now(), deadline_at)`이면 `raise err`(기한 밖으로 쉬지 않는다). `wait_s > 0`이면 `await clock.sleep(wait_s)`.

**조회 재시도 표** (아키텍처 5.10절의 구현. "시도"는 HTTP 한 번이고 페이지마다 따로 센다)

| `err` | 재시도 조건 | `wait_s` | 부수 효과 |
|---|---|---|---|
| `BrokerNotSent`(limiter 기한 제외), `BrokerAmbiguous` | `attempt < query_max_attempts` | `backoff_s[attempt − 1] × rng.uniform(*JITTER)` | — |
| `BrokerRateLimited`, `broker_code in busy_codes` | `attempt < query_max_attempts` | `busy_wait_s` | 학습하지 않는다. 이벤트 없음 |
| `BrokerRateLimited`, 그 밖 | `attempt < query_max_attempts` | 0 (대기는 `learn`이 민 `_next_at`이 만든다) | `_learn_and_record(err)` |
| `BrokerAuthExpired` | `not reauth_used`(쓰면 `True`) | 0 | 없음. 다음 `send()`가 새 토큰을 얻는다(8.1절) |
| `BrokerMaintenance`, `BrokerUnavailable`, `BrokerRejected`, `BrokerAuthFatal`, `WireContractError`, `BrokerNotSent(limiter_timeout)` | 없음 | — | — |

시도가 최대 3번이므로 실제로 쓰이는 백오프는 0.5초와 1.0초다(세 번째 값은 `query_max_attempts`를 올릴 때를 위한 것).

**`run_order` 의사 코드** (자동 재시도 0)

1. `api_id not in policy.order_api_ids` → `ContractError`(W-5. 전송 없음).
2. `breakers[ORDER].check()` → 열려 있으면 `BrokerUnavailable(lane=ORDER)`(전송 사실 `NOT_SENT`).
3. `await limiter.acquire(api_id, rank=RANK_ORDER, deadline_at=deadline_at)` → 실패는 `BrokerNotSent(cause_kind="limiter_timeout")`(`breaker.release()` 후 그대로).
4. `remaining <= 0`이면 같은 `BrokerNotSent`. 여기까지가 "`send` 전"이고 3과 5 사이에는 `await`가 없다.
5. `result = await clock.wait_for(send(), remaining + SEND_GUARD_GRACE_S)` — **정확히 한 번**.
   - `TimeoutError` → `err = BrokerAmbiguous(api_id=api_id)`(send가 시작된 뒤의 기한 초과는 언제나 애매).
   - `BrokerError` → `err = 그것`.
   - 그 밖의 `Exception` → `err = BrokerAmbiguous(api_id=api_id)`, WARNING 로그에 예외 타입 이름.
   - `CancelledError` → `breaker.release()` 후 그대로(호출자가 취소되지 않는 태스크에서 부른다: 아키텍처 7.1절 7단계).
6. `err`가 있으면: 4.2절 표로 차단기를 갱신하고(`True`면 `broker.call_failed`), `BrokerRateLimited`이고 `broker_code not in busy_codes`면 `_learn_and_record(err)`, 그리고 `raise err`. 다시 보내지 않는다. `send`가 `BrokerNotSent(gate_closed)`로 끝나면(전송 직전 관문이 닫혔다, 8.1절) 그 표대로 `release()`일 뿐 차단기 누적·학습·이벤트가 없다.
7. `record_success()`, `return result`.

본문 수준의 화이트리스트(주문 유형·거래소, W-5)는 `tr_orders.check_order_body()`(6.2절)가 맡고, 두 어댑터가 `run_order` **직전에** 부른다. 러너는 본문을 보지 않는다.

**`_learn_and_record(err: BrokerRateLimited)`**

1. `learned = limiter.learn(err.api_id, limit_n=err.limit_n, global_scope=err.broker_code in policy.global_rate_codes)`.
2. 한 트랜잭션(`db.write`에 넘기는 `async def fn(tx)` 하나)에서: `await kv.put(tx, *KV_BROKER_LEARNED_LIMITS, 문서)` → `await events.append(tx, NewEvent(payload=BrokerRateLimitedEvent(api_id=err.api_id, learned_n=err.limit_n, lane=learned.lane), summary_ko="유량 한도로 거절됨: <api_id> → 간격 <interval_ms>ms"))`.
3. 2가 실패하면 WARNING 로그만 남긴다(학습은 메모리에 이미 반영됐다).

**학습 표 문서** (`kv broker/learned_limits`)

```json
{"v": 1, "env": "mock", "trade_date": "2026-12-23",
 "limits": [{"api_id": "…", "lane": "account", "base_interval_ms": 1100, "interval_ms": 1375,
             "advertised_limit_n": 1, "hits": 2, "learned_at": "2026-12-23T00:31:07.120000Z"}]}
```

`limits`는 `limiter.snapshot()`의 `model_dump(mode="json")`(아는 api-id 전부)다. `start()`: 문서를 읽어 `v == 1`, `env == policy.env.value`, `trade_date == date_text(trade_date_of(clock.now()))`일 때만 `limiter.restore()`하고(아니면 버린다 — 학습은 하루짜리다), 현재 표를 다시 쓴다. 읽기·쓰기 실패는 WARNING 후 계속(기본 간격으로 시작).

**`broker.call_failed`**: 차단기가 `CLOSED → OPEN`이 될 때 한 번. `NewEvent(payload=BrokerCallFailed(api_id=<여는 계기가 된 api_id>, error_kind=err.code, consecutive=breaker.consecutive()), summary_ko="브로커 <lane> 차선 차단: <error_kind> 연속 <n>회", notify=True)`. 반열림 탐침이 다시 실패해 연장될 때는 내지 않는다(복구는 INFO 로그).

**시계 오차**: `observe_server_time`은 표본 `seconds_between(received_at, server_time) + 0.5`(응답의 `Date` 헤더는 초 단위로 잘려 있다)를 최근 `SKEW_SAMPLES`개만 보관하고, `clock_skew_s()`는 그 중앙값(표본이 없으면 `None`)이다. 표본은 어댑터가 응답마다 넣는다(8.1절).

### 4.4 `runner.py` — `BrokerLogBuffer`

아키텍처 6.5절의 "유한 큐에 쌓였다가 1초마다 한 트랜잭션"을 구현한다. 주문·취소에 연결된 호출 행은 여기로 오지 않는다(8.3절).

```python
class BrokerLogBuffer:
    def __init__(self, db: DatabasePort, repo: BrokerLogRepo, clock: Clock, *, max_calls: int = 2000,
                 max_frames: int = 5000, flush_interval_s: float = 1.0) -> None: ...
    def add_call(self, row: BrokerCallLog) -> None: ...      # 동기. 막지 않는다
    def add_frame(self, row: WsFrameLog) -> None: ...        # 동기. 막지 않는다
    async def run(self) -> None: ...                         # 무한 루프: clock.sleep(flush_interval_s) → flush()
    async def flush(self) -> None: ...                       # 쌓인 것을 한 트랜잭션으로 내린다
    def dropped(self) -> tuple[int, int]: ...                # (호출 행, 프레임 행) 누적 폐기 수
```

1. 버퍼가 가득 차면 **가장 오래된 행**을 버리고 폐기 수를 올린다. 첫 폐기와 그 뒤 60초마다 WARNING `broker_log_dropped`.
2. `flush()`: 두 버퍼를 통째로 꺼내(비어 있으면 아무것도 안 함) `db.write(fn)` 한 번 — `fn(tx)`는 `await repo.add_calls(tx, calls)`, `await repo.add_ws_frames(tx, frames)`만 한다(재실행돼도 같은 결과). 실패하면 꺼낸 행을 앞쪽에 되돌려 놓고(용량 초과분은 폐기) WARNING. 예외를 밖으로 내지 않는다(`CancelledError` 제외).
3. `run()`은 브로커의 시작 훅이 `tasks.spawn("broker.log_flush", buffer.run)`으로 띄우고, `BrokerPort.aclose()`가 `await buffer.flush()`를 한 번 부른다(8.7절). 조립 루트는 따로 할 일이 없다.

### 4.5 동시성과 실패

- `CallRunner`·`SpacingLimiter`·`LaneBreaker`·`BrokerLogBuffer`의 모든 메서드는 루프 스레드 전용이다. `asyncio.Lock`을 쓰지 않는다(limiter의 대기는 이벤트 + 시계다).
- limiter는 펌프 태스크를 띄우지 않는다. 대기자 각자가 `clock.wait_for`로 깨므로 가상 시계에서 결정적이다.
- 대기 중 취소: `acquire`의 `finally`가 대기자를 지우고 나머지를 깨운다. 취소된 호출이 간격을 소비하지 않는다.
- `send`가 브로커 오류가 아닌 예외를 던지는 것은 어댑터의 결함이다. 러너는 `BrokerAmbiguous`로 바꿔 닫힌 쪽으로 처리하고 WARNING을 남긴다.

---

## 5. W2-02 — `http.py`, `errors_map.py`, `auth.py`

### 5.1 `http.py` — 전송

```python
LOG_REQUEST_MAX: Final = 2_000;  LOG_RESPONSE_MAX_OK: Final = 2_000;  LOG_RESPONSE_MAX_FAIL: Final = 16_000

EmitFn = Callable[[NewEvent], Awaitable[None]]
type HttpTransport = httpx.AsyncBaseTransport        # rest.py·adapter.py가 httpx 없이 쓰는 별칭

class SecretRedactor(Protocol):                 # obs.redact.Redactor가 구조적으로 만족한다
    def register(self, *values: str | None) -> None: ...
    def redact_text(self, text: str) -> str: ...

@dataclass(frozen=True, slots=True)
class TrRequest:
    api_id: str;  path: str;  lane: CallLane;  body: Mapping[str, object]
    token: SecretStr | None = None      # None이면 인증 헤더를 붙이지 않는다(토큰 발급)
    cont_yn: str | None = None          # None이면 그 헤더를 보내지 않는다
    next_key: str | None = None
    send_api_id: bool = True

@dataclass(frozen=True, slots=True)
class TrReply:
    http_status: int
    headers: Mapping[str, str]          # 이름은 소문자
    body: Mapping[str, object] | None   # 본문이 JSON 객체가 아니면 None
    text: str                           # 받은 글 그대로
    elapsed_ms: int
    received_at: datetime               # clock.now()
    server_time: datetime | None        # spec.H_DATE 헤더(aware UTC). 없거나 못 읽으면 None

class TrExchange(Protocol):             # 킷 이음매. KiwoomHttp와 starterkit.adapter.KitExchange가 구현한다
    async def exchange(self, request: TrRequest, *, deadline_at: datetime,
                       before_send: Callable[[], None] | None = None) -> TrReply:
        """HTTP 한 번. 응답을 받았으면 상태가 무엇이든 TrReply를 돌려준다(분류는 errors_map).
        before_send는 전송을 시작하기 바로 전에 한 번 부른다(그 호출과 전송 사이에 await 없음). 예외를 내면
        아무것도 보내지 않고 그 예외가 그대로 나간다(주문 차선의 전송 관문, 8.1절).
        Raises BrokerNotSent, BrokerAmbiguous — 그 둘뿐."""

class KiwoomHttp:                       # TrExchange
    def __init__(self, *, base_url: str, clock: Clock, connect_timeout_s: float, read_timeout_s: float,
                 write_timeout_s: float, pool_timeout_s: float,
                 transport: HttpTransport | None = None,
                 ssl_context: ssl.SSLContext | None = None) -> None: ...
    async def start(self) -> None: ...  # 클라이언트 2개를 "돌고 있는 루프 안에서" 만든다. 멱등. exchange가 필요하면 스스로 부른다
    async def exchange(self, request: TrRequest, *, deadline_at: datetime,
                       before_send: Callable[[], None] | None = None) -> TrReply: ...
    async def aclose(self) -> None: ... # 멱등. 진행 중인 ORDER 차선 교환이 끝나기를 기다린 뒤 닫는다

def default_ssl_context() -> ssl.SSLContext: ...           # httpx.create_ssl_context(trust_env=False). WS도 같은 객체를 쓴다
def parse_http_date(value: str | None) -> datetime | None: ...
def call_log_row(request: TrRequest, *, at: datetime, attempt: int, elapsed_ms: int, reply: TrReply | None,
                 error: BrokerError | None, redactor: SecretRedactor, log_response: bool = True) -> BrokerCallLog: ...
```

**클라이언트 구성**

| | 조회 클라이언트 (`QUOTE`·`ACCOUNT`·`AUTH` 차선) | 주문 클라이언트 (`ORDER` 차선) |
|---|---|---|
| 전송(주입 없음) | `httpx.AsyncHTTPTransport(verify=ssl_context, retries=0, trust_env=False, limits=httpx.Limits(max_connections=8, max_keepalive_connections=4, keepalive_expiry=20.0))` | 같되 `limits=httpx.Limits(max_connections=4, max_keepalive_connections=0)` — 주문마다 새 연결(연결 실패 = 미전송이 증명된다) |
| 전송(주입 있음: `SimTransport`, `httpx.MockTransport`) | 주입된 객체를 두 클라이언트가 함께 쓴다 | 같음 |
| 타임아웃 | `httpx.Timeout(connect=KIWOOM_HTTP_CONNECT_TIMEOUT_S(3), read=…READ…(8), write=…WRITE…(5), pool=…POOL…(2))` | 같음 |
| 그 밖 | `base_url`, HTTP/1.1, 리다이렉트 따라가지 않음, 쿠키·기본 헤더 없음 | 같음 |

**`exchange` 알고리즘**

1. 클라이언트가 없으면 먼저 `start()`. `remaining = seconds_between(clock.now(), deadline_at)`; `<= 0` → `BrokerNotSent(cause_kind="deadline_before_send")`.
2. 헤더: `H_CONTENT_TYPE`; `send_api_id`면 `H_API_ID`; `token`이 있으면 `H_AUTHORIZATION = AUTH_SCHEME + " " + 토큰`; `cont_yn`·`next_key`가 `None`이 아니면 그 헤더.
3. 본문: `json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()`. 직렬화 실패는 `BrokerNotSent(cause_kind="encode_error")`. 이어서 `before_send`가 있으면 부른다(예외는 5의 표를 거치지 않고 그대로 나간다). 1의 `start()` 뒤로 여기까지 `await`가 없다.
4. `resp = await clock.wait_for(client.post(path, content=…, headers=…), remaining)`.
5. 예외 → 전송 사실:

| 예외 | 결과 |
|---|---|
| `httpx.ConnectError`, `ConnectTimeout`, `PoolTimeout`, `UnsupportedProtocol`, `ProxyError`, `LocalProtocolError` | `BrokerNotSent(api_id, cause_kind=type(e).__name__)` |
| `httpx.DecodingError`, `TooManyRedirects` | `BrokerAmbiguous(api_id, delivery=Delivery.RESPONDED)` |
| 내장 `TimeoutError`(4의 전체 기한), 그 밖의 `httpx.TransportError`·`httpx.HTTPError`(`ReadTimeout`, `WriteTimeout`, `ReadError`, `WriteError`, `CloseError`, `RemoteProtocolError` …), 모르는 `Exception` | `BrokerAmbiguous(api_id)` |
| `CancelledError` | 그대로 다시 던진다 |

6. 응답: `text = resp.text`; `body = json.loads(text)`가 `dict`일 때만 그것(아니면 `None`); `headers`는 소문자 이름의 사본; `server_time = parse_http_date(headers.get(H_DATE))`.

**`call_log_row` 규칙**(가림은 여기 한 곳)

| 필드 | 값 |
|---|---|
| `delivery` / `http_status` | `reply`가 있으면 `RESPONDED`와 그 상태, 없으면 `error.delivery`와 `None` |
| `broker_code` / `error_kind` | `error.broker_code` / `error.code`(성공이면 둘 다 `None`) |
| `request_json` | `AUTH` 차선이면 `None`. 아니면 본문을 직렬화 → `codec.mask_accounts` → `redactor.redact_text` → `LOG_REQUEST_MAX`자로 자른다 |
| `response_text` | `AUTH` 차선이거나 `log_response=False`(`TrSpec.log_response`)이거나 `reply`가 없으면 `None`. 아니면 같은 두 가림 뒤 `error`가 없으면 `LOG_RESPONSE_MAX_OK`자, 있으면 `LOG_RESPONSE_MAX_FAIL`자 |
| `order_id`, `action_id`, `id` | `None`, `None`, 0 (주문 행은 `OrderManager`가 채운다) |

헤더는 어떤 행에도 넣지 않는다. 토큰은 발급 직후 `redactor.register()`로 등록되므로 본문에 섞여 와도 가려진다.

### 5.2 `errors_map.py` — 응답 분류표

```python
@dataclass(frozen=True, slots=True)
class Envelope:
    has_return_code: bool
    return_code: int | None            # codec.return_code(). 키가 없거나 못 읽으면 None
    message: str                       # K_RETURN_MSG의 글(없으면 "")
    gateway_code: str | None           # 네 자리 상세 코드
    gateway_source: Literal["body_code", "top_code"] | None
    business_code: str | None          # RE_BUSINESS_CODE의 1번 그룹
    quota_n: int | None                # RE_QUOTA_N

def read_envelope(body: Mapping[str, object]) -> Envelope: ...
def classify_reply(reply: TrReply, *, api_id: str, lane: CallLane, wire: WireConfig) -> BrokerError | None: ...
def classify_token_reply(reply: TrReply, *, wire: WireConfig) -> BrokerError | None: ...
```

`gateway_code`: ① `RE_GATEWAY_CODE.search(message)`의 코드가 0이 아니면 그것(`body_code`), ② 아니면 `return_code`가 1000~9999면 그 값(`top_code`), ③ 아니면 없음. 돌려주는 오류에는 언제나 `api_id`, `http_status`를 채운다. **`message`의 문구로 성공을 판단하지 않는다.**

**`classify_reply` 판정표** (위에서부터 처음 맞는 행. 아키텍처 5.4절의 순서 = 본문 코드 → 최상위 코드 → HTTP 상태)

| # | 조건 | 결과 |
|---|---|---|
| 1 | 본문이 JSON 객체이고 `gateway_code`가 있다 | 아래 코드표 |
| 2 | JSON 객체, `return_code == 0`, HTTP 2xx | `None`(성공. 주문 TR의 주문번호 검사는 6.2절) |
| 3 | HTTP `HTTP_UNAUTHORIZED`이고 `"http_401" in wire.expired_token_signals` | `BrokerAuthExpired(not_accepted_proven=False)` |
| 4 | HTTP `HTTP_TOO_MANY` | `BrokerRateLimited(api_id=…, limit_n=quota_n)` |
| 5 | HTTP 5xx | `BrokerAmbiguous(delivery=RESPONDED)` |
| 6 | 본문이 JSON 객체가 아니다 | `BrokerMaintenance(retry_after_s=120.0)` |
| 7 | `return_code`가 없거나 못 읽는다 | `WireContractError(missing_keys=(K_RETURN_CODE,))` |
| 8 | `return_code != 0` | `BrokerRejected(reject_code=business_code or str(return_code), text=message, symbol_level=business_code in SYMBOL_REJECT_CODES)` |
| 9 | `return_code == 0`인데 HTTP가 2xx가 아니다 | `BrokerAmbiguous(delivery=RESPONDED)` |

**코드표** (`c = gateway_code`, `s = gateway_source`) — 분류와 재시도 등급

| `c`가 속한 집합 | 예외 | 조회(`CallRunner`) | 주문(`OrderManager`) |
|---|---|---|---|
| `REAUTH_CODES`, `s in wire.expired_token_signals` | `BrokerAuthExpired(broker_code=c, not_accepted_proven=P)` — `P` = 주문 차선이면 `wire.orders_resend_after_reauth`, 아니면 `True` | 토큰 무효화 후 1회 재시도 | `P`면 `REAUTH`(재인증 후 1회 재전송), 아니면 `UNKNOWN` |
| `REAUTH_CODES`, 신호가 꺼져 있음 | `BrokerRejected(reject_code=c, text=message)` | 재시도 없음 | `REJECTED` |
| `FATAL_AUTH_CODES` | `BrokerAuthFatal(broker_code=c)` | 재시도 없음, 래치(8.1절) | `UNKNOWN`, 래치 |
| `RATE_CODES` | `BrokerRateLimited(api_id=…, limit_n=quota_n, broker_code=c)` | 학습 후 재시도(최대 3시도) | `UNKNOWN(rate_limited_refusal)`, 학습 |
| `BUSY_CODES`, 주문 차선이거나 `wire.query_busy_retry` | `BrokerRateLimited(api_id=…, broker_code=c)` | 2초 뒤 재시도(학습 없음) | `UNKNOWN(rate_limited_refusal)` |
| `BUSY_CODES`, 조회이고 스위치 꺼짐 | `BrokerRejected(reject_code=c, text=message)` | 재시도 없음 | — |
| `UNEXPECTED_CODES` | `BrokerAmbiguous(delivery=RESPONDED)` | 백오프 재시도 | `UNKNOWN` |
| `SYMBOL_REJECT_CODES` | `BrokerRejected(reject_code=c, text=message, symbol_level=True)` | 재시도 없음 | `REJECTED` + 종목 차단 |
| `CLIENT_BUG_CODES` | `BrokerRejected(reject_code=c, text=message)` + WARNING `broker_client_bug` | 재시도 없음 | `REJECTED` |
| 그 밖(업무 거부 포함) | `BrokerRejected(reject_code=business_code or c, text=message, symbol_level=business_code in SYMBOL_REJECT_CODES)` | 재시도 없음 | `REJECTED` |

`text`는 200자로 자른다. 주문 쪽 열은 `core.errors.classify_order_failure`의 결과이며 이 모듈은 그 함수를 다시 구현하지 않는다.

**`classify_token_reply`**(발급 응답 전용): ① `gateway_code`가 있으면 — `FATAL_AUTH_CODES` → `BrokerAuthFatal`, `RATE_CODES` → `BrokerRateLimited(api_id=API_TOKEN_ISSUE)`, 그 밖 → `BrokerRejected(reject_code=c)`. ② HTTP 5xx → `BrokerAmbiguous(RESPONDED)`. ③ JSON 객체가 아님 → `BrokerMaintenance`. ④ `return_code`가 있고 0이 아님 → `BrokerRejected`. ⑤ `return_code`가 없는데 `wire.auth_require_return_code` → `WireContractError(missing_keys=(K_RETURN_CODE,))`. ⑥ HTTP가 2xx가 아님 → `BrokerRejected(reject_code="http_<상태>")`. ⑦ 그 밖 → `None`(토큰 필드 검사는 `TokenManager`).

### 5.3 `auth.py` — 토큰

```python
TOKEN_ISSUE_TIMEOUT_S: Final = 10.0
TTL_MIN_S: Final = 3_600;  TTL_MAX_S: Final = 172_800;  TTL_FALLBACK_S: Final = 3_600

class TokenSource(Protocol):                  # KiwoomBroker·KiwoomRealtime이 받는 모양
    async def token(self) -> AccessToken: ...
    async def report_rejected(self, token: AccessToken, *, code: str | None) -> None: ...

class FileTokenStore:                         # core.ports_broker.TokenStore
    def __init__(self, path: Path, *, env: KiwoomEnv, key_fp: str) -> None: ...

@dataclass(frozen=True, slots=True)
class IssueReport:                            # 발급 시도 한 번의 관찰(doctor P1·P2가 읽는다. 토큰 값은 없다)
    at: datetime
    sent_api_id_header: bool
    http_status: int | None                   # 응답이 없었으면 None
    has_return_code: bool | None
    gateway_code: str | None
    error_kind: str | None                    # 성공이면 None, 아니면 BrokerError.code
    ttl_kst_s: float | None;  ttl_utc_s: float | None    # 만료 값을 각 시간대로 읽었을 때의 남은 초

class TokenManager:                           # TokenSource
    def __init__(self, *, env: KiwoomEnv, credentials: tuple[SecretStr, SecretStr], wire: WireConfig,
                 exchange: TrExchange, store: TokenStore, clock: Clock, emit: EmitFn, redactor: SecretRedactor,
                 refresh_margin_s: float, call_sink: Callable[[BrokerCallLog], None] | None = None,
                 may_issue: bool = True) -> None: ...
    async def token(self) -> AccessToken: ...
    async def report_rejected(self, token: AccessToken, *, code: str | None) -> None: ...
    def latched(self) -> bool: ...
    async def next_issue_allowed_at(self) -> datetime: ...     # 지금 가능하면 clock.now()
    async def revoke(self, token: AccessToken) -> TrReply: ... # doctor P2 전용. trader는 부르지 않는다(종료 때도)
    def last_issue(self) -> IssueReport | None: ...
    async def issue_for_probe(self, *, send_api_id_header: bool | None = None) -> IssueReport: ...
        # doctor 전용: 캐시가 유효해도 한 번 발급한다(아래 _issue와 같은 길, 같은 락·도장). 간격이 허락하지 않거나
        # may_issue가 거짓이면 BrokerUnavailable(lane=AUTH). 전송한 뒤의 실패는 던지지 않고 보고서의 error_kind로 돌려준다
        # (치명 코드의 래치는 그대로 건다). 성공하면 현재 토큰을 새것으로 바꾸고 저장한다.
```

**캐시 파일**(`settings.token_cache_path`, 디렉터리 0700·파일 0600)

```json
{"v": 1, "env": "mock", "key_fp": "9f2c41aa", "token": "<토큰>",
 "issued_at": "2026-12-22T23:15:02.000000Z", "expires_at": "2026-12-23T23:15:01.000000Z"}
```

발급 도장은 **다른 파일** `<토큰 파일 경로>.stamp`이고 내용은 `utc_text()` 한 줄이다. `clear()`와 토큰 파일 손상은 도장을 건드리지 않는다.

| 메서드 | 동작 |
|---|---|
| `load()` | 파일 없음 → `None`. JSON 오류, `v != 1`, `env`·`key_fp` 불일치, 시각 해석 실패 → `None` + WARNING `token_cache_ignored`(사유만. 지우지 않는다). 권한이 0600보다 넓으면 0600으로 고친다 |
| `save(token)` | 같은 디렉터리에 임시 파일(`O_CREAT\|O_EXCL`, 0600) → 쓰기 → `fsync` → `os.replace` |
| `clear()` | 토큰 파일만 지운다(없어도 성공) |
| `last_issue_attempt()` | 도장 파일의 시각. 못 읽으면 파일의 mtime, 파일이 없으면 `None` |
| `record_issue_attempt(at)` | 도장 파일을 `save`와 같은 방법으로 쓴다. 실패는 `OSError` 그대로 |

파일 I/O는 동기 호출 그대로다(작은 파일, 아키텍처 5.7절이 허용). `key_fp = codec.key_fingerprint(앱 키)`.

**상태**

| 상태 | 조건 | `token()`의 동작 |
|---|---|---|
| `VALID` | `token.usable(now, refresh_margin_s)` | 그대로 돌려준다(락 없음) |
| `EXPIRING` | `usable(now, 0)`이지만 여유(`KIWOOM_TOKEN_REFRESH_MARGIN_S`=600) 안 | 다른 호출이 발급 중이면 기다리지 않고 옛 토큰을 준다. 아니면 발급을 시도하고, 간격·실패로 못 얻으면 옛 토큰을 준다 |
| `NONE` | 토큰이 없거나 만료 | 발급. 간격에 걸리면 `BrokerUnavailable(lane=AUTH, retry_after_s=남은 초)` |
| `LATCHED` | 치명 코드를 봤다(프로세스가 사는 동안 유지) | `BrokerAuthFatal(delivery=Delivery.NOT_SENT, broker_code=<코드>)` |

**`token()` 알고리즘**

1. `LATCHED`면 위 예외. 처음 호출이면 `store.load()`로 캐시를 읽고 값이 있으면 `redactor.register()`.
2. `VALID`면 반환. `EXPIRING`이고 단일 비행 락이 잡혀 있으면 옛 토큰 반환.
3. `outcome = await asyncio.shield(self._refresh())` — **호출자가 취소되거나 기한이 지나도 한 번 시작한 발급은 끝까지 가서 저장된다**(도장만 찍히고 토큰을 잃으면 `I`초 동안 인증이 막힌다). `_refresh()`는 예외를 내지 않고 `(token, None)` 또는 `(None, error)`를 돌려주며(`CancelledError` 제외), 호출자가 `error`를 던진다. 그 안에서 `async with self._lock`(단일 비행. 아키텍처 5.7절이 허용한 락):
   1. 1~2를 다시 본다(앞선 호출이 이미 발급했을 수 있다).
   2. `allowed_at`: `last = await store.last_issue_attempt()`; `None` → 지금; `last > now`(시계가 뒤로 갔다) → `now + I`; 아니면 `last + I` (`I = wire.token_min_issue_interval_s`).
   3. `now < allowed_at` 또는 `not may_issue` → 옛 토큰이 `usable(now, 0)`이면 그것, 아니면 `BrokerUnavailable(lane=AUTH, retry_after_s=…)`.
   4. `_issue()`. 실패했는데 옛 토큰이 아직 `usable(now, 0)`이면 옛 토큰을 준다(예외는 삼키되 이벤트는 이미 나갔다). 아니면 예외를 올린다.

**`_issue(*, send_api_id_header=wire.auth_send_api_id_header)`** — 간격당 정확히 한 번의 HTTP. 끝날 때마다(성공·실패) `IssueReport`를 남긴다(`last_issue()`)

1. `await store.record_issue_attempt(now)` — **전송 전에**. `OSError`면 `BrokerNotSent(api_id=API_TOKEN_ISSUE, cause_kind="token_stamp_failed")`로 끝낸다(간격을 보장할 수 없으면 보내지 않는다).
2. `exchange.exchange(TrRequest(API_TOKEN_ISSUE, PATH_TOKEN, AUTH, 본문, token=None, send_api_id=send_api_id_header), deadline_at=now + TOKEN_ISSUE_TIMEOUT_S)`. `CallRunner`·limiter를 거치지 않는다.
3. 결과 처리:

| 결과 | 처리 |
|---|---|
| `BrokerNotSent`, `BrokerAmbiguous` | `broker.auth_failed(code=None, fatal=False, latched=False)` 후 그대로 던진다 |
| `classify_token_reply` → `BrokerAuthFatal` | 래치, `broker.auth_failed(code, fatal=True, latched=True)`, 던진다 |
| `classify_token_reply` → 그 밖의 오류 | `broker.auth_failed(code=<broker_code 또는 reject_code>, fatal=False, latched=False)`, `BrokerUnavailable(lane=AUTH, retry_after_s=I)` |
| 성공인데 `codec.extract(TR[API_TOKEN_ISSUE].scalars, …)`가 `WireContractError` | `broker.wire_drift(API_TOKEN_ISSUE, missing_keys, unexpected_keys)` + `broker.auth_failed(None, False, False)`, 던진다 |
| 성공 | 4로 |

4. `extract`가 준 `expires_at`은 이미 `wire.token_expires_tz`를 반영한 UTC 순간이다(다시 옮기지 않는다). `IssueReport`의 `ttl_kst_s`·`ttl_utc_s`만 본문의 원문을 `datetime_kst(raw)`와 `datetime_kst(raw, tz=UTC)`로 따로 읽어 잰다. `ttl = seconds_between(now, expires_at)`가 `[TTL_MIN_S, TTL_MAX_S]` 밖이면 `expires_at = now + TTL_FALLBACK_S`, WARNING `token_expiry_implausible`, `broker.wire_drift(API_TOKEN_ISSUE, (), ("expires_at:implausible",))`.
5. `redactor.register(값)` → `AccessToken(value, env, issued_at=now, expires_at)` → `store.save()`(실패는 WARNING, 메모리의 토큰으로 계속) → `call_sink(call_log_row(…))`(본문 없음).

어떤 실패에도 도장을 되돌리지 않는다. 따라서 **발급 요청은 실패 종류와 무관하게 `I`초에 한 번**이다(재시작해도 같다 — 도장이 파일에 있다).

**`report_rejected(token, *, code)`**: `code in FATAL_AUTH_CODES` → 래치 + `broker.auth_failed(code, True, True)`. 아니면 현재 토큰의 값이 `token.value`와 같을 때만(비교 후 교체) 메모리의 토큰을 비우고 `store.clear()`, `broker.auth_failed(code, False, False)`. 이미 새 토큰으로 바뀌어 있으면 아무것도 하지 않는다.

`broker.auth_failed`의 `summary_ko`: 치명 `"키움 인증 거부(<code>): 발급 중단"`, 그 밖 `"키움 토큰 발급·사용 실패(<code 또는 전송 오류>)"`. 킷의 서버 증명이 내는 같은 이벤트는 8.6절의 문구를 쓴다(발급이 멈춘 것이 아니다). 이 이벤트를 받아 `HALTED(broker_auth)`로 가는 것은 `TradingStateService`다(아키텍처 6.7절).

### 5.4 동시성

`KiwoomHttp`는 여러 태스크가 동시에 `exchange`를 불러도 된다(순서와 간격은 limiter가 만든다). `TokenManager`의 락은 `_refresh()` 한 구간만 감싼다. 락을 쥔 채 기다리는 네트워크는 발급 요청 하나뿐이고 `TOKEN_ISSUE_TIMEOUT_S`로 끝난다. `asyncio.shield`가 만드는 안쪽 태스크는 그 시간 안에 끝나며 예외를 남기지 않는다(이 모듈이 직접 만드는 태스크는 없다).

---

## 6. W2-03 — TR 코덱 (`tr_market.py`, `tr_orders.py`, `tr_account.py`)

전부 **순수 함수**다(I/O·시계·상태 없음). 요청 빌더는 부를 때마다 새 `dict`를 만든다(아키텍처 7.1절 6단계). 파서는 `codec.extract`로 3.3절의 필드를 읽고 `core` 모델을 만든다.

### 6.1 공통 규칙

1. **필수 필드**: 키가 없으면 그 와이어 키를 `missing_keys`에, 키는 있는데 빈 값·해석 불가면 `"<논리 이름>:empty"`를 `unexpected_keys`에 모아 `WireContractError`를 던진다(둘 다 닫힌 실패. 알림은 `missing_keys`가 있을 때만 — 0원 호가 같은 시장 상태가 알림이 되지 않게).
2. 선택 필드는 없으면 `None`. 예외 없음.
3. `core` 모델 검증 실패(`pydantic.ValidationError`)는 `WireContractError(unexpected_keys=("<모델 이름>:invalid",))`로 바꾼다. 원래 예외를 밖으로 내지 않는다.
4. 목록 TR의 파서는 **이미 모은 행**(8.2절의 페이저가 `codec.rows_of`로 꺼내 중복을 지운 것)을 받는다. 한 행이라도 필수 필드가 빠지면 호출 전체가 실패한다.
5. 방향 글의 해석은 `codec.side_of`(3.9절) 하나뿐이다. 여기서 다시 만들지 않는다.
6. 모르는 어휘(방향 글, 종목 표시 등)는 예외가 아니다. 파서는 결과와 함께 `"<논리 이름>:unknown"` 이름들의 튜플을 돌려주고 어댑터가 드리프트로 보고한다(8.4절).
7. `account_no` 인자는 `wire.send_account_no`가 켜졌을 때만 `K_ACCOUNT_NO_REQ`로 들어간다(켜졌는데 `None`이면 `ConfigError`).

### 6.2 함수 목록

```python
# tr_market.py
def build_quote_request(symbol: str) -> dict[str, object]: ...
def parse_quote(body: Mapping[str, object], *, symbol: str, wire: WireConfig, received_at: datetime,
                server_time: datetime | None) -> Quote: ...
def build_book_request(symbol: str) -> dict[str, object]: ...
def parse_book(body: Mapping[str, object], *, symbol: str, wire: WireConfig, received_at: datetime,
               server_time: datetime | None) -> BookTop: ...
def build_minute_bars_request(symbol: str) -> dict[str, object]: ...
def parse_minute_bars(rows: Sequence[Mapping[str, object]], *, symbol: str, n: int, wire: WireConfig,
                      now: datetime) -> tuple[Bar, ...]: ...
def build_daily_bars_request(symbol: str, *, base_date: date) -> dict[str, object]: ...
def parse_daily_bars(rows: Sequence[Mapping[str, object]], *, symbol: str, n: int, wire: WireConfig,
                     now: datetime) -> tuple[Bar, ...]: ...
def build_instruments_request(market_code: str) -> dict[str, object]: ...
def parse_instruments(rows: Sequence[Mapping[str, object]], *, market: Market, etf_symbols: frozenset[str],
                      as_of: date, wire: WireConfig) -> tuple[tuple[Instrument, ...], tuple[str, ...]]: ...

# tr_orders.py
class OrderAction(StrEnum):
    BUY = "buy"; SELL = "sell"; CANCEL = "cancel"
def order_api_id(side: Side) -> str: ...
def build_order_request(request: OrderRequest, *, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def build_cancel_request(request: CancelRequest, *, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def check_order_body(api_id: str, body: Mapping[str, object], *, wire: WireConfig) -> None: ...   # Raises ContractError
def parse_order_ack(body: Mapping[str, object], *, api_id: str, wire: WireConfig, accepted_at: datetime) -> OrderAck: ...
def parse_cancel_ack(body: Mapping[str, object], *, wire: WireConfig) -> CancelAck: ...
def action_mismatch(action: OrderAction, message: str | None) -> bool: ...
def build_open_orders_request(symbol: str | None, *, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def parse_open_orders(rows: Sequence[Mapping[str, object]], *, wire: WireConfig,
                      trade_date: date) -> tuple[tuple[BrokerOrder, ...], tuple[str, ...]]: ...
def build_fills_request(*, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def parse_fills(rows: Sequence[Mapping[str, object]], *, wire: WireConfig) -> tuple[BrokerFill, ...]: ...

# tr_account.py
def build_cash_request(*, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def parse_cash(body: Mapping[str, object], *, wire: WireConfig, as_of: datetime) -> CashBalance: ...
def build_holdings_request(*, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def parse_holdings(first_body: Mapping[str, object], rows: Sequence[Mapping[str, object]], *, wire: WireConfig,
                   as_of: datetime) -> HoldingsSnapshot: ...
def build_order_history_request(trade_date: date, *, wire: WireConfig, account_no: str | None = None) -> dict[str, object]: ...
def parse_order_history(rows: Sequence[Mapping[str, object]], *, wire: WireConfig,
                        trade_date: date) -> tuple[tuple[BrokerOrder, ...], tuple[str, ...]]: ...
def build_account_identity_request() -> dict[str, object]: ...
def parse_account_identity(body: Mapping[str, object], *, wire: WireConfig) -> AccountIdentity: ...
```

### 6.3 TR별 변환 규칙

| 함수 | 규칙 |
|---|---|
| `parse_quote` | `price` 필수. 응답의 `symbol`이 있고 요청 종목과 다르면 `WireContractError(unexpected_keys=("symbol:mismatch",))`. `prev_close` = `base_price`, 없으면 `price − change`(양수일 때), 그것도 안 되면 `None`. `change_pct` = 같은 이름의 필드 값 그대로(퍼센트 단위, 부호 유지). `volume` = 당일 누적. `turnover_krw=None`. `at = server_time or received_at`. `source=QuoteSource.REST`. 상·하한가 필드는 읽되 `Quote`에 자리가 없어 버린다 |
| `parse_book` | 네 값 모두 필수. `bid1 >= ask1`이면 `WireContractError(unexpected_keys=("book:inverted",))`. `at` = `book_time`이 있으면 `kst_instant(trade_date_of(received_at), book_time)`, 없으면 `server_time or received_at` |
| `parse_minute_bars` | 행마다 `start_at = bar_time`(**봉의 시작 시각으로 가정**, 15절 Q4), `interval=BarInterval.MIN_1`, `complete = start_at + 60초 <= now`, `turnover_krw=None`. `start_at` 오름차순으로 정렬해 마지막 `n`개 |
| `parse_daily_bars` | `start_at = kst_instant(bar_date, time(0, 0))`, `interval=BarInterval.DAY_1`, `complete = bar_date < trade_date_of(now)`(오늘 봉은 언제나 미완성으로 낸다), `turnover_krw = turnover_mn × 1_000_000`(없으면 `None`). 오름차순 마지막 `n`개 |
| `parse_instruments` | `instrument_class`: 이름에 `NAME_ETN` → `ETN`, `symbol in etf_symbols` → `ETF`, 아니면 `STOCK`. `flags`: `audit`(≠ `AUDIT_NORMAL`이면 `AUDIT_FLAGS`), `warning`(`WARNING_FLAGS`), `state`(3.3절 어휘표)의 합집합 + 이름에 `NAME_SPAC` → `SPAC` + `STOCK`이고 코드 끝 자리가 `0`이 아니면 `PREFERRED` + `listed_on == as_of`면 `NEW_LISTING`. 못 읽은 값은 `OTHER`와 `"<필드>:unknown"`. `tradable = TRADING_HALT not in flags`. `upper_limit = lower_limit = None`(계산은 marketdata). `flags`는 enum 값 순으로 정렬·중복 제거 |
| `build_order_request` | 3.3절 표. `LIMIT`인데 `limit_price`가 없거나 `MARKET`인데 가격이 있으면 `ContractError`. 시장가의 단가 칸은 `wire.order_market_price_value`의 리터럴(수에서 만들지 않는다) |
| `build_cancel_request` | `request.qty is None`일 때만 `wire.cancel_all_qty_value` 리터럴. 아니면 `enc_int(qty)` — **계산 결과 0이 "전부"로 둔갑할 수 없다**(`enc_int(0)`을 쓰는 경로가 없다. `QtyPos`) |
| `check_order_body` | 본문을 **다시 읽어** 검사한다(빌더와 독립): `api_id in ORDER_API_IDS` · 거래소 값 == `wire.order_venue`이고 `ORDER_VENUE_FORBIDDEN` 밖 · 매수·매도면 유형 코드 ∈ {`wire.order_type_code_limit`, `wire.order_type_code_market`}, 수량 `^[1-9][0-9]*$`, 지정가면 단가 `^[1-9][0-9]*$`, 시장가면 단가 칸이 없거나 `""`·`"0"` · 취소면 원주문번호가 비어 있지 않고 수량이 양의 정수 문자열이거나 `wire.cancel_all_qty_value` · 그 TR의 요청 키(+ `K_ACCOUNT_NO_REQ`) 밖의 키가 없다. 하나라도 어기면 `ContractError`(전송 없음) |
| `parse_order_ack` | `order_no`가 없거나 비면 `BrokerAmbiguous(api_id=…, delivery=Delivery.RESPONDED)`(W-3: 성공 응답에 주문번호 없음). `raw_action_text` = 응답 문구(200자). `call=None`(어댑터가 붙인다) |
| `parse_cancel_ack` | `order_no` 없으면 같은 `BrokerAmbiguous`. `orig_order_no`, `canceled_qty`는 선택 |
| `action_mismatch` | 문구에 든 낱말 B(`WORD_BUY`)·S(`WORD_SELL`)·M(`WORD_MODIFY`)·C(`WORD_CANCEL`)로 판정. `BUY`: `(S and not B) or M or C`. `SELL`: `(B and not S) or M or C`. `CANCEL`: `(M and not C) or ((B or S) and not C)`. 낱말이 하나도 없으면 언제나 `False`(없는 말로는 발화하지 않는다) |
| `build_open_orders_request` | `symbol is None` → `OPEN_ALL` + 빈 종목, 아니면 `OPEN_BY_SYMBOL` + 종목. 거래소 칸 = `wire.query_venue_code` |
| `parse_open_orders` | `remaining_qty > qty`면 `WireContractError(unexpected_keys=("remaining_qty:exceeds",))`. `filled_qty = qty − remaining_qty`. `price`가 `None`이면 시장가. `side = codec.side_of(side_text)`. `is_cancel_or_modify` = 방향 글에 `WORD_CANCEL`·`WORD_MODIFY`가 있다. `order_time = kst_instant(trade_date, 시각)`. `filled_amount_krw` = 있으면 그 값 |
| `parse_fills` | 체결량 0인 행은 버린다. 체결량 > 0인데 `fill_price`(`extract`가 `wire.fills_price_keys`의 키들로 읽은 값)가 `None`이면 `WireContractError(missing_keys=(첫 키,))`. 주문번호로 묶어(처음 나온 순서) `cum_filled_qty = Σ 체결량`, `filled_amount_krw = Σ 단가 × 체결량`, `avg_price = Decimal(금액) / 수량`, `fee_krw`·`tax_krw` = 있는 값의 합(전부 없으면 `None`), `order_qty` = 첫 값, `side = codec.side_of(첫 방향 글)`, `exec_no=None`, `last_exec_at=None`. `cum_filled_qty > order_qty`(알 때) 또는 `> order_qty − min(remaining_qty)`(둘 다 알 때)면 `WireContractError(unexpected_keys=("filled_qty:exceeds",))` |
| `parse_cash` | `deposit_krw`, `orderable_krw`, `orderable_cash_only_krw` 필수. `unsettled_debt_krw` = 없으면 0, 음수면 `WireContractError`. `as_of` = 인자 |
| `parse_holdings` | 합계 두 값은 첫 페이지 본문에서(선택). 행: `qty == 0`은 버린다. `sellable_qty > qty` → `WireContractError(unexpected_keys=("sellable_qty:exceeds",))`. 남은 행에 같은 종목이 둘 이상이면 `WireContractError(unexpected_keys=("symbol:conflict",))` — 모든 칸이 같은 중복은 8.2절의 페이저가 이미 지웠으므로 여기 남은 것은 서로 다른 값이고, 어느 쪽이 맞는지 모른다. `avg_cost`는 `Decimal`. `as_of` = 조회를 시작한 시각 |
| `parse_order_history` | `side = codec.side_of(side_text)`. `is_cancel_or_modify` = `change_text`나 `side_text`에 `WORD_CANCEL`·`WORD_MODIFY`가 있거나 `orig_order_no`가 있다. `filled_amount_krw` = `fill_price × filled_qty`(둘 다 알 때). `remaining_qty > qty` → `WireContractError` |
| `parse_account_identity` | `codec.account_identity_of(account_no)` |

---

## 7. W2-04 — WebSocket (`ws_frames.py`, `ws.py`)

### 7.1 프레임 목록과 등록 묶음

| 방향 | 프레임 | 언제 | 처리 |
|---|---|---|---|
| → | `WS_LOGIN` | 연결 직후 첫 프레임 | 세션 태스크(페이서 경유) |
| ← | `WS_LOGIN` 응답 | | reader → `pacer.resolve` |
| ← | `WS_PING` | 아무 때나(주기 모름) | reader가 **받은 글 그대로 즉시** 되돌린다(큐·페이서를 거치지 않는다) |
| → | `WS_REG` / `WS_REMOVE` | `REGISTERING`, 감시 계획 변경 | 세션 태스크, 한 번에 하나, `wire.ws_control_spacing_ms` 간격 |
| ← | `WS_REG` / `WS_REMOVE` 응답 | | reader → `pacer.resolve`(응답에 묶음·종목이 없으므로 "기다리는 한 건"에 대응시킨다) |
| ← | `WS_REAL` | `LIVE` | reader가 `data` 배열을 돌며 항목별로 큐에 넣는다 |
| ← | `WS_SYSTEM` | 아무 때나 | 연결 실패로 취급(중복 세션 의심, 7.4절) |
| ← | 그 밖 | | 드리프트 이름 `"frame:unknown"`으로 세고 버린다 |

| 묶음 | `K_GRP_NO` | `K_ITEM` | `K_TYPE` | 시점 |
|---|---|---|---|---|
| 계좌 | `GRP_ACCOUNT` | `WS_ACCOUNT_ITEMS[wire.ws_account_reg_item]` | `RT_ORDER`, `RT_BALANCE` (+ `RT_SESSION`: `wire.ws_session_info_separate_reg`가 꺼졌을 때) | 연결마다 가장 먼저. 거절되면 연결 실패 |
| 장운영 | `GRP_SESSION` | `WS_SESSION_ITEMS` | `RT_SESSION` | 계좌 다음(스위치가 켜졌을 때). 거절은 WARNING 후 계속 |
| 보유 종목 | `GRP_HOLDINGS` | `plan.p0_holdings` 중 선택된 것, `REG_CHUNK`(20)개씩 | `RT_TICK`, `RT_BOOK`(`wire.ws_use_book_stream`), `RT_VI` | 그 다음 |
| 감시 종목 | `GRP_WATCH` | 나머지 선택 종목, 20개씩, 계획의 우선순위 순 | 같음 | 마지막 |

### 7.2 `ws_frames.py` (순수 함수)

```python
@dataclass(frozen=True, slots=True)
class PingFrame:     raw: str
@dataclass(frozen=True, slots=True)
class ControlReply:  trnm: str; return_code: int | None; message: str; code: str | None   # RE_WS_CODE 또는 RE_GATEWAY_CODE
@dataclass(frozen=True, slots=True)
class RealEntry:     rtype: str; item: str | None; values: Mapping[str, str]
@dataclass(frozen=True, slots=True)
class RealFrame:     entries: tuple[RealEntry, ...]
@dataclass(frozen=True, slots=True)
class SystemFrame:   code: str | None; message: str
@dataclass(frozen=True, slots=True)
class UnknownFrame:  reason: str                    # "not_json" | "not_object" | "unknown_trnm"
type Frame = PingFrame | ControlReply | RealFrame | SystemFrame | UnknownFrame

def parse_frame(text: str) -> Frame: ...            # 예외를 내지 않는다
def login_frame(token: str) -> str: ...
def reg_frame(group: str, items: Sequence[str], types: Sequence[str]) -> str: ...
def remove_frame(group: str, items: Sequence[str], types: Sequence[str]) -> str: ...
def account_reg_items(wire: WireConfig) -> tuple[str, ...]: ...
def symbol_types(wire: WireConfig) -> tuple[str, ...]: ...
def to_quote(entry: RealEntry, *, received_at: datetime, wire: WireConfig) -> Quote | None: ...
def to_book(entry: RealEntry, *, received_at: datetime, wire: WireConfig) -> BookTop | None: ...
def to_order_event(entry: RealEntry, *, received_at: datetime, wire: WireConfig) -> tuple[OrderEvent | None, tuple[str, ...]]: ...
def to_balance_event(entry: RealEntry, *, received_at: datetime, wire: WireConfig) -> BalanceEvent | None: ...
def to_session_event(entry: RealEntry, *, received_at: datetime) -> SessionEvent | None: ...
def to_vi_event(entry: RealEntry, *, received_at: datetime) -> ViEvent | None: ...
def raw_log_row(entry: RealEntry, *, conn_seq: int, received_at: datetime) -> WsFrameLog: ...
```

변환 규칙(●로 표시한 FID가 없거나 해석 불가면 `None`을 돌려준다 = 그 항목을 버린다. 시각은 `HHMMSS`를 `received_at`의 KST 날짜에 붙인 것이고 못 읽으면 `None` 또는 `received_at`):

| 함수 | 규칙 |
|---|---|
| `to_quote` | 종목 = `codec.symbol(entry.item)`. `price` = 절댓값. `change_pct` = 등락률(부호 유지). `volume` = 누적 거래량. `prev_close=None`, `turnover_krw=None`(단위 미확인). `at` = 체결 시각 또는 `received_at`. `source=QuoteSource.WS` |
| `to_book` | 네 값이 모두 있고 `bid1 < ask1`일 때만. 아니면 `None`(동시호가·VI의 빈 호가는 정상이라 조용히 버린다) |
| `to_order_event` | 아래 표. 두 번째 값은 드리프트 이름(`"order_no:missing"`, `"side:conflict"` 등) |
| `to_balance_event` | 종목 필수, 나머지 셋은 있으면. 계좌 FID는 읽지 않는다 |
| `to_session_event` | `code` = 원문 그대로(대소문자 유지). `phase = SESSION_CODE_PHASE.get(code)`. `exchange_time` = 시각 |
| `to_vi_event` | 종목 필수. **`state`는 언제나 `ViState.UNKNOWN`**(발동과 해제를 구분하는 표시를 모른다, 15절 Q6). `release_at` = 해제 시각 FID를 읽을 수 있을 때만 |
| `raw_log_row` | `frame_type = entry.rtype`, `item = entry.item`, `order_id=None`, `payload` = `{type, item, values}`의 간결한 JSON. `values`의 계좌 FID 값은 끝 4자리만 남긴다 |

**`to_order_event`의 필드**

| `OrderEvent` 필드 | 출처(`FID_ORDER`의 논리 이름) |
|---|---|
| `broker_order_no` ●, `symbol` ● | `order_no`(`codec.order_no`), `symbol`(`codec.symbol` — 접두 문자 제거) |
| `orig_order_no` | `orig_order_no`(`codec.parent_no`) |
| `order_qty`, `remaining_qty`, `order_price`, `exec_price` | 같은 이름(`order_price`가 0이면 `None` = 시장가) |
| `exec_no`, `status_text`, `event_at` | `exec_no`, `status_text`(200자), `time` |
| `reject_reason` | `reject_reason`이 `WS_REJECT_NONE`에 없을 때만 |
| `side` | `side_code`(`WS_SIDE_SELL`/`WS_SIDE_BUY`)와 `codec.side_of(kind_text)`가 둘 다 있고 다르면 `None` + `"side:conflict"`. 하나만 있으면 그것 |
| `exec_qty_hint` | `wire.ws_fill_qty_source == "cumulative_only"`면 `None`. 아니면 `unit_exec_qty`, 없으면 `exec_qty`. **이 값은 어디서도 더하지 않는다** |
| `fee_krw_hint`, `tax_krw_hint` | `fee`, `tax`(음수면 `None`) |
| `kind` | 처음 맞는 것: ① `reject_reason`이 있다 → `REJECT` ② `kind_text`에 `WORD_CANCEL`·`WORD_MODIFY`가 있다 → `CANCEL_OR_MODIFY` ③ `exec_no`가 비어 있지 않고, `status_text`가 없거나 `WS_STATUS_FILLED`를 포함하고, `unit_exec_qty`가 있다면 0보다 크다 → `FILL` ④ `order_qty == remaining_qty`(둘 다 앎) → `ACK` ⑤ `OTHER` |

③의 세 조건은 "취소 확인 프레임이 옛 체결번호를 달고 미체결 0으로 오는" 경우를 체결로 오인하지 않기 위한 것이다. 소비자는 `kind is FILL`인 이벤트에서만 누적 체결(`order_qty − remaining_qty`)의 증가를 체결로 기록한다(14절 A-E3).

### 7.3 `ws.py` — 공개 표면

```python
OPEN_TIMEOUT_S: Final = 10.0;  CLOSE_TIMEOUT_S: Final = 3.0;  MAX_FRAME_BYTES: Final = 4 * 1024 * 1024
CONTROL_REPLY_TIMEOUT_S: Final = 10.0;  REG_CHUNK: Final = 20;  EVENT_QUEUE_MAX: Final = 1024
BACKOFF_S: Final = (1.0, 2.0, 5.0, 10.0, 30.0);  BACKOFF_JITTER: Final = (0.8, 1.2);  STABLE_LIVE_S: Final = 60.0
FAIL_WINDOW_S: Final = 60.0;  FAIL_LIMIT: Final = 5;  SUSPEND_S: Final = 60.0
OUTAGE_NOTIFY_S: Final = 60.0;  WATCHDOG_MAX_S: Final = 600
TASK_SESSION: Final = "broker.ws_session";  TASK_DISPATCH: Final = "broker.ws_dispatch"

EmitFn = Callable[[NewEvent], Awaitable[None]]

class WsTokenSource(Protocol):                 # auth.TokenManager와 starterkit.adapter.KitTokenSource가 만족한다
    async def token(self) -> AccessToken: ...
    async def report_rejected(self, token: AccessToken, *, code: str | None) -> None: ...

class TaskRunner(Protocol):                    # runtime.tasks.Supervisor가 구조적으로 만족한다
    def spawn(self, name: str, factory: Callable[[], Coroutine[Any, Any, None]], *,
              restart: bool = True, essential: bool = False) -> None: ...
    async def stop(self, name: str, *, timeout_s: float) -> bool: ...

@dataclass(frozen=True, slots=True)
class WsStats:                                 # doctor P10이 읽는 관찰값(프로세스 누적)
    conn_seq: int
    frames: Mapping[str, int]                  # 받은 수: 제어·PING·SYSTEM은 K_TRNM 값, 실시간은 항목의 type별
    ping_interval_s: float | None              # 마지막 두 PING 사이의 간격(둘을 못 봤으면 None)
    session_reg_ok: bool | None                # 이 연결의 장운영 묶음 등록 결과(보내지 않았으면 None)
    watchdog_s: int                            # 지금 적용 중인 워치독

class WebsocketsConnector:                     # core.ports_broker.WsConnector — 실제 소켓
    def __init__(self, ssl_context: ssl.SSLContext | None = None, *, close_timeout_s: float = CLOSE_TIMEOUT_S,
                 max_size: int = MAX_FRAME_BYTES) -> None: ...
    async def connect(self, url: str, *, open_timeout_s: float) -> WsConnection: ...

class WsControlPacer:
    def __init__(self, clock: Clock, *, spacing_ms: int, reply_timeout_s: float = CONTROL_REPLY_TIMEOUT_S) -> None: ...
    async def request(self, conn: WsConnection, text: str, *, expect: str) -> ControlReply: ...
    def resolve(self, reply: ControlReply) -> bool: ...     # 기다리는 요청의 expect와 trnm이 같으면 깨우고 True
    def fail_all(self, error: WsClosed) -> None: ...
    def reset(self) -> None: ...                            # 새 연결마다

class KiwoomRealtime:                          # core.ports_broker.RealtimePort
    def __init__(self, *, wire: WireConfig, url: str, connector: WsConnector, tokens: WsTokenSource, clock: Clock,
                 rng: Rng, tasks: TaskRunner, emit: EmitFn,
                 frame_sink: Callable[[WsFrameLog], None] | None = None) -> None: ...
    async def start(self, sinks: RealtimeSinks) -> None: ...
    async def stop(self) -> None: ...
    async def set_subscriptions(self, plan: WatchPlan) -> WatchReport: ...
    def state(self) -> WsState: ...
    def conn_seq(self) -> int: ...                          # 연결 성공 횟수(1부터)
    def last_frame_at(self) -> datetime | None: ...
    # 포트 밖(doctor 전용)
    def stats(self) -> WsStats: ...
    def set_frame_tap(self, tap: Callable[[str, str], None] | None) -> None: ...   # ("in"|"out", 프레임 글). LOGIN은 토큰을 뺀 글로
    @property
    def sinks(self) -> RealtimeSinks | None: ...            # start()에 준 것
    @property
    def connector(self) -> WsConnector: ...
    @property
    def url(self) -> str: ...
```

`WebsocketsConnector.connect`: `websockets.asyncio.client.connect(url, ssl=<ssl_context 또는 default_ssl_context와 같은 객체; ws:// 이면 None>, proxy=None, open_timeout=open_timeout_s, ping_interval=None, close_timeout=…, max_size=…)`를 한 번 기다린다(재연결 반복자는 쓰지 않는다). 연결 실패(`OSError`, `ssl.SSLError`, 내장 `TimeoutError`, `websockets.exceptions.InvalidHandshake`·`InvalidURI`)는 `WsClosed(None, type(e).__name__, clean=False)`. 돌려주는 `WsConnection`은 `recv()`의 `ConnectionClosed`를 `WsClosed(code, reason, clean=<ConnectionClosedOK인가>)`로 바꾼다. **정상 종료(1000·1001)도 "끝"이 아니라 끊김이다.**

`WsControlPacer.request`: ① 진행 중인 요청이 있으면 `ContractError`(제어 프레임은 세션 태스크만 보낸다) ② 직전 제어 프레임 뒤 `spacing_ms`가 지날 때까지 `clock.sleep` ③ `conn.send(text)` ④ `clock.wait_for(응답 퓨처, reply_timeout_s)`. 기한이 지나면 `WsClosed(None, "control_timeout", clean=False)`. 락은 쓰지 않는다.

### 7.4 상태 기계의 실행

전이는 `apply(WS_TRANSITIONS, state, trigger)`로만 한다(표는 `core/transitions.py`, 아키텍처 8.4절). 전이할 때마다 `sinks.on_state_change(previous, current, reason)`을 부른다.

**세션 태스크**(`TASK_SESSION`, `tasks.spawn(…, restart=True)`): 무한 루프. `CancelledError`가 아닌 어떤 예외도 루프를 끝내지 못한다(ERROR 로그 `ws_session_bug` + `FAIL`). 재진입 시(감독자가 다시 띄웠을 때) 상태가 `CONNECTING`·`LOGGING_IN`·`REGISTERING`·`LIVE`면 `FAIL`을 적용하고 백오프부터 잇는다.

| 상태 | 하는 일 | 성공 | 실패(`FAIL`의 `reason`) |
|---|---|---|---|
| `DISCONNECTED` | `START` | → `CONNECTING` | — |
| `CONNECTING` | ① `token = await tokens.token()` ② `conn = await connector.connect(url, open_timeout_s=OPEN_TIMEOUT_S)` ③ `conn_seq += 1`, `pacer.reset()`, 연결별 등록 상태 초기화 | `CONNECTED` → `LOGGING_IN` | `"token:<예외 code>"`, `"connect:<WsClosed.reason>"` |
| `LOGGING_IN` | reader 태스크를 함수 안 `TaskGroup`에서 시작. `pacer.request(conn, login_frame(토큰), expect=WS_LOGIN)` | `return_code == 0` → `LOGGED_IN` → `REGISTERING` | `"login_rejected:<code>"`. `code`가 `REAUTH_CODES`·`FATAL_AUTH_CODES`에 있으면 먼저 `await tokens.report_rejected(token, code=code)` |
| `REGISTERING` | 7.1절의 묶음을 순서대로 등록(종목은 7.5절). 전부 로컬 상태에서 다시 만든다 | `REGISTERED` → `LIVE`. `broker.stream_state(REGISTERING → LIVE, reason="connected"\|"reconnected")` | `"account_reg_rejected:<code>"`, `"closed:<close_code>"`, `"control_timeout"` |
| `LIVE` | 우편함(아래)을 기다린다. 계획 변경 → 7.5절의 차이 적용 + `REFRESH` | (머문다) | `"closed:<close_code>"`, `"watchdog"`, `"system:<code>"`. `broker.stream_state(LIVE → BACKOFF, reason)` |
| `BACKOFF` | 연결을 닫고(`clock.wait_for(conn.close(), CLOSE_TIMEOUT_S)`, 실패 무시) `pacer.fail_all()`. 대기 후 `RETRY` | → `CONNECTING` | 최근 `FAIL_WINDOW_S` 안의 실패가 `FAIL_LIMIT` 이상이면 `SUSPEND` → `SUSPENDED` |
| `SUSPENDED` | `broker.stream_state(BACKOFF → SUSPENDED, reason="reconnect_storm")`(페이로드 규칙으로 알림). `clock.sleep(SUSPEND_S)`, 실패 기록을 비우고 `RETRY` | → `CONNECTING` | — |
| (어느 상태든) | `stop()` | `STOP` → `CLOSED`, `broker.stream_state(… → CLOSED, reason="stop")` | — |

- **백오프**: `BACKOFF_S[min(i, 4)] × rng.uniform(*BACKOFF_JITTER)`. 실패마다 `i += 1`. 직전 연결이 `LIVE`로 `STABLE_LIVE_S` 이상 버텼으면 `i = 0`. `reason`이 `"system:…"`(중복 세션 의심)이거나 `"connect:SSLCertVerificationError"`면 `i = 4`부터(빠르게 맞붙지 않는다).
- **우편함**: `asyncio.Queue(maxsize=16)`. reader가 `("closed", WsClosed)`·`("system", SystemFrame)`을, `set_subscriptions`가 `("refresh",)`를(이미 대기 중이면 넣지 않는다) 넣는다. `LIVE`의 대기는 `clock.wait_for(mailbox.get(), 워치독까지 남은 초)`이고 `TimeoutError`면 워치독을 검사한다.
- **워치독**: `clock.monotonic() − 마지막 프레임 시각 >= W`면 `FAIL("watchdog")`. 어떤 프레임이든(PING 포함) 시각을 갱신한다. `W`의 기본은 `wire.ws_watchdog_s`. `LIVE`가 된 뒤 프레임을 하나도 못 받고 워치독이 터지는 일이 **두 연결 연속**이면 `W = min(2W, WATCHDOG_MAX_S)` + WARNING `ws_watchdog_relaxed`(PING 주기를 모르는 서버에서 재연결 폭주를 막는다). `WS_REAL` 프레임을 받으면 기본값으로 되돌린다.
- **끊김 60초 알림**: `LIVE`가 아닌 시간이 `OUTAGE_NOTIFY_S`를 넘으면 끊김당 한 번 `NewEvent(payload=BrokerStreamState(from_state=<현재>, to_state=<현재>, reason="outage_60s"), summary_ko="실시간 연결이 60초 넘게 끊겨 있음", notify=True)`. 검사는 연결 시도 전과 대기 뒤에 한다. `start()` 직후의 첫 연결도 같은 시계로 센다.
- 중간 전이(`CONNECTING`, `LOGGING_IN`, `REGISTERING`, `BACKOFF` ↔ `CONNECTING`)는 `on_state_change`만 부르고 원장 이벤트를 만들지 않는다.
- `LIVE`가 된 뒤의 대사 요청은 `on_state_change(…, LIVE, …)`를 받은 쪽이 한다(14절 A-P1).

**reader**(연결당 하나. 파싱과 큐 넣기만 한다)

1. `text = await conn.recv()`. `WsClosed`면 우편함에 `("closed", e)`를 넣고 끝난다.
2. 마지막 프레임 시각을 갱신하고 `parse_frame(text)`:
   - `PingFrame` → `await conn.send(frame.raw)`.
   - `ControlReply` → `pacer.resolve(frame)`.
   - `SystemFrame` → 우편함.
   - `RealFrame` → 항목마다: `RT_TICK`·`RT_BOOK`은 `latest[(rtype, item)] = (entry, received_at)`(종목별 최신 값만 남는 합치기), `RT_ORDER`·`RT_BALANCE`·`RT_SESSION`·`RT_VI`는 `await events.put((entry, received_at))`(`EVENT_QUEUE_MAX`, **버리지 않는다** — 가득 차면 reader가 기다린다). 그 뒤 `wake.set()`.
   - `UnknownFrame`·모르는 `rtype` → 드리프트 이름을 센다.

**dispatcher**(`TASK_DISPATCH`, `restart=True`): `await wake.wait()` → `wake.clear()` → ① `events`를 전부 비우며 변환해 `on_order_event` / `on_balance_event` / `on_session_code` / `on_vi`를 부르고, `RT_ORDER`·`RT_BALANCE` 항목은 `frame_sink(raw_log_row(…))`에도 넣는다 ② `latest`를 통째로 바꿔 꺼내 `on_quote` / `on_book`을 부른다. 싱크의 예외는 잡아 ERROR 로그 `ws_sink_failed`(타입 이름)로 남기고 계속한다. 주문·잔고 이벤트는 받은 순서 그대로 전달된다.

**드리프트**: 세션 태스크가 60초마다(또는 `LIVE`를 떠날 때) 쌓인 이름을 모아 `DriftThrottle`을 거쳐 `broker.wire_drift(api_id=WS_DRIFT_ID, missing_keys=(), unexpected_keys=<이름들>)`을 낸다. `WS_DRIFT_ID = "websocket"`(`ws.py`의 상수. 와이어 이름이 아니다).

### 7.5 감시 계획의 적용

로컬 상태: `_plan: WatchPlan | None`, `_registered: dict[str, str]`(종목 → 묶음. 연결마다 비운다), `_rejected: set[str]`(이 연결에서 서버가 거절한 종목).

1. `cap = min(plan.max_symbols, wire.ws_max_symbols)`; `ordered = plan.ordered()`; `selected = ordered[:cap]`; `dropped = ordered[cap:]`; 종목의 묶음 = `p0_holdings`에 있으면 `GRP_HOLDINGS`, 아니면 `GRP_WATCH`.
2. `to_remove` = `_registered`에 있는데 `selected`에 없거나 묶음이 바뀐 종목. `to_add` = `selected` 중 (제거 후) 등록돼 있지 않고 `_rejected`에 없는 종목.
3. **해제 먼저**: 묶음별로 20개씩 `remove_frame(group, items, symbol_types(wire))`. 그다음 **등록**: `GRP_HOLDINGS` → `GRP_WATCH`, 계획 순서대로 20개씩 `reg_frame(…)`. 모두 `pacer.request`로 하나씩.
4. 등록 응답의 `return_code != 0`이면 그 묶음 조각의 종목을 `_rejected`에 넣는다(WARNING `ws_reg_rejected`, 이 연결에서는 다시 시도하지 않는다. 계획에서 빠지면 잊는다). 해제 실패는 WARNING 후 해제된 것으로 친다.
5. 결과: `WatchReport(registered=<등록된 종목, 계획 순>, dropped=dropped, rejected=<_rejected ∩ selected, 계획 순>)`.

`set_subscriptions(plan)`: `_plan`을 바꾼다 → `LIVE`가 아니면 `WatchReport(registered=(), dropped=<1의 dropped>, rejected=())`를 즉시 돌려준다(계획은 다음 `REGISTERING`에서 적용된다) → `LIVE`면 우편함에 `("refresh",)`를 넣고 세션 태스크가 적용을 끝낸 결과를 기다린다. 적용 중 연결이 끊기면 `registered=()`인 보고를 받는다. **예외를 내지 않는다**(`CancelledError` 제외). 여러 호출이 겹치면 마지막 계획이 이기고 모두 같은 결과를 받는다. 같은 계획을 다시 주면 보내는 프레임이 없다(멱등).

### 7.6 시작·정지·동시성

- `start(sinks)`: 싱크를 저장하고 두 태스크를 `tasks.spawn`으로 띄운 뒤 즉시 돌아온다. 두 번째 호출은 무시.
- `stop()`: ① `CLOSED`면 반환 ② `await tasks.stop(TASK_SESSION, timeout_s=CLOSE_TIMEOUT_S + 2.0)` — 세션 태스크는 취소를 받으면 `finally`에서 연결을 닫고(`clock.wait_for(conn.close(1000, ""), CLOSE_TIMEOUT_S)`) `CancelledError`를 다시 던진다(reader는 `TaskGroup`과 함께 끝난다) ③ 남은 큐를 한 번 비워 전달하고 `await tasks.stop(TASK_DISPATCH, timeout_s=2.0)` ④ `STOP` 전이, `on_state_change`, `broker.stream_state(→ CLOSED)`. 멱등.
- `recv()`를 부르는 태스크는 연결당 reader 하나뿐이다. `send()`는 reader(PING)와 세션 태스크(제어)가 함께 부를 수 있다(라이브러리가 허용).
- 싱크는 dispatcher 태스크에서만 불린다(`on_state_change`만 세션 태스크). DB·LLM·네트워크 대기는 reader·dispatcher 어디에도 없다.
- 토큰은 LOGIN 프레임 밖 어디에도 쓰지 않고 로그에 남기지 않는다. `ws_raw_events`에는 `RT_ORDER`·`RT_BALANCE` 항목만 간다.

---

## 8. W3-01 — `rest.py`, `starterkit/facade.py`, `starterkit/adapter.py`

### 8.1 `rest.py` — `KiwoomBroker`

```python
class KiwoomBroker:                                   # core.ports_broker.BrokerPort (메서드 시그니처는 포트 그대로)
    ORDER_TOKEN_FAILURE_NOT_SENT: ClassVar[bool] = True
    def __init__(self, *, env: KiwoomEnv, wire: WireConfig, query_exchange: TrExchange, order_exchange: TrExchange,
                 tokens: TokenSource, runner: CallRunnerPort, clock: Clock, emit: EmitFn, redactor: SecretRedactor,
                 orders: OrderRepo,                    # by_symbol의 펼치기가 live()만 읽는다(8.3절)
                 query_timeout_s: float, call_sink: Callable[[BrokerCallLog], None] | None = None,
                 on_server_time: Callable[..., None] | None = None,     # CallRunner.observe_server_time
                 account_no: str | None = None, limiter: SpacingLimiter | None = None,   # limiter는 raw_call만 쓴다
                 on_start: Callable[[], Awaitable[None]] | None = None,                  # 시작 훅(8.7절)
                 on_close: Callable[[], Awaitable[None]] | None = None) -> None: ...
    @property
    def session_status(self) -> str: ...              # "none" | "ok" | "failed" — health()가 읽는다
    def _blocked(self, tr: TrSpec) -> BrokerError | None: ...   # 세션 조건(아래). 이 클래스에서는 언제나 None
    # 포트 밖(doctor 전용. 프로덕션 코드는 부르지 않는다)
    @property
    def wire(self) -> WireConfig: ...
    @property
    def tokens(self) -> TokenSource: ...
    def set_tap(self, tap: CallTap | None) -> None: ...
    async def raw_call(self, api_id: str, body: Mapping[str, object], *, deadline_at: datetime, cont_yn: str | None = None,
                       next_key: str | None = None, token: AccessToken | None = None, paced: bool = True
                       ) -> tuple[TrReply | None, BrokerError | None]: ...

type CallTap = Callable[[str, Mapping[str, object], TrReply | None, BrokerError | None], None]   # api_id, 요청 본문, 응답, 분류 결과
```

**한 번의 시도** `_attempt(tr, body, *, exchange, deadline_at, cont_yn, next_key, attempt, may_send=None) -> tuple[TrReply, BrokerCallLog]` — `CallRunnerPort`에 넘기는 `send`의 몸통

1. `token = await clock.wait_for(tokens.token(), 남은 초)`.
   - `TimeoutError` → `BrokerNotSent(api_id, cause_kind="token_wait_timeout")`. 단 `ORDER_TOKEN_FAILURE_NOT_SENT`가 거짓이면(수준 B. 킷을 이미 불렀다) 차선과 상관없이 `BrokerAmbiguous(api_id)`.
   - `BrokerError`이고 `tr.lane is ORDER`이고 `ORDER_TOKEN_FAILURE_NOT_SENT` → `BrokerNotSent(api_id, cause_kind="token:" + e.code)`(주문 POST는 시작되지 않았다). 그 밖에는 그대로.
2. `reply = await exchange.exchange(TrRequest(tr.api_id, tr.path, tr.lane, body, token=token.value, cont_yn=…, next_key=…), deadline_at=deadline_at, before_send=<`ORDER` 차선이면 아래의 전송 관문, 아니면 `None`>)`.
3. `reply.server_time`이 있으면 `on_server_time(reply.server_time, received_at=reply.received_at)`.
4. `err = classify_reply(reply, api_id=tr.api_id, lane=tr.lane, wire=wire)`.
5. `row = call_log_row(…, reply=reply, error=err, redactor=redactor, log_response=tr.log_response)`. 2에서 예외가 났으면 `reply=None`으로 같은 행을 만든다.
6. `tr.lane is ORDER`면 `row`를 결과·예외(`error.call_log = row`)에 붙이고, 아니면 `call_sink(row)`.
7. `err`가 `BrokerAuthExpired`·`BrokerAuthFatal`이면 `await tokens.report_rejected(token, code=err.broker_code)`.
8. `err`가 있으면 던지고, 없으면 `(reply, row)`.

**전송 관문**(`ORDER` 차선만) — 차례와 토큰을 다 기다린 뒤, 교환이 전송을 시작하기 바로 전에 한 번 부르는 동기 함수다(5.1절 `before_send`. 그 호출과 POST 사이에 `await`가 없다). 기다리는 동안 온 kill·정지·종료가 여기서 걸린다.

1. `_blocked(tr)`가 오류를 주면 그것을 던진다(기다리는 동안 수준 B의 서버 증명이 취소된 경우, 8.6절).
2. `may_send`가 있고 `may_send()`가 거짓이면 `BrokerNotSent(api_id=tr.api_id, cause_kind=NOT_SENT_GATE_CLOSED)`를 던진다. `may_send()`가 예외를 내면(계약 위반) 거짓으로 보고 WARNING.

관문에서 끝난 시도도 5의 호출 행을 남긴다(`delivery=NOT_SENT`).

**세션 조건** `_blocked(tr)` — 지금 세션으로 보내면 안 되는 TR이면 그 이유인 오류, 아니면 `None`. `KiwoomBroker`는 언제나 `None`이고 `StarterKitBroker`가 바꾼다(8.6절). 모든 포트 메서드가 러너를 부르기 전에 확인해 던진다.

`session_status`: 처음에는 `"none"`. 1단계(와 `ensure_session`)에서 토큰을 얻으면 `"ok"`, `BrokerError`로 못 얻으면 `"failed"`로 바꾼다(기한 초과는 바꾸지 않는다). 수준 B에서는 토큰이 아니라 서버 증명(8.6절)이 `"ok"`를 정한다.

`attempt`는 `send`가 불린 횟수(클로저의 카운터)다. `send`는 부를 때마다 빌더를 다시 불러 본문을 새로 만든다. 탭이 있으면 6 뒤에 `tap(tr.api_id, body, reply 또는 None, err)`를 부른다(탭의 예외는 삼킨다).

**`raw_call`** — 러너(재시도·차단기·학습)와 파서를 거치지 않는 교환 한 번: ① `api_id`가 `TR`에 없거나 `AUTH` 차선이면 `ContractError` ② 주문 TR이면 `check_order_body`(W-5는 여기서도 지킨다). `_blocked(tr)`가 오류를 주면 보내지 않고 ⑤처럼 돌려준다 ③ `paced`면 `limiter.acquire(api_id, rank=RANK_ORDER(주문 TR) 또는 RANK_NORMAL, deadline_at=…)` ④ `_attempt` 한 번(`token`을 주면 `tokens.token()` 대신 그 토큰. 연속 헤더는 인자 그대로이고 `None`이면 보내지 않는다) ⑤ `BrokerError`는 던지지 않고 `(reply 또는 None, error 또는 None)`으로 돌려준다. 호출 행은 차선과 무관하게 `call_sink`로 간다.

### 8.2 페이저

`_fetch(tr, make_body, *, deadline_at, priority, want_rows=None) -> tuple[Mapping[str, object], list[Mapping[str, object]], TrReply]` (첫 본문, 모은 행, 마지막 응답)

1. 첫 요청의 연속 헤더: `wire.paging_first_request == "send_n"`이면 `(CONT_NO, "")`, `"omit"`이면 둘 다 보내지 않는다. 페이지 없는 TR과 주문 TR도 같은 규칙을 따른다.
2. 페이지마다 `runner.run_query(tr.api_id, send, deadline_at=deadline_at, priority=priority)`(재시도는 페이지 단위로 러너가 한다). 기한은 메서드 전체에 하나다.
3. `page_rows = codec.rows_of(tr, reply.body)`. 중복 제거: `API_HOLDINGS`는 **모든 키와 값이 같은** 행이 이미 나왔을 때만 버린다(종목은 같은데 값이 다른 행은 남겨 6.3절 `parse_holdings`가 조회 전체를 실패시키게 한다 — 여기서 버리면 먼저 온 수량만 남아 원장과 보호 청산이 틀린 수량을 쓴다). 그 밖의 TR은 `tr.row_identity`가 있으면 그 필드 값의 튜플이 이미 나온 행을 버리고, 없으면 "직전 페이지의 마지막 행과 완전히 같은 이 페이지의 첫 행" 하나만 버린다.
4. `codec.unknown_top_keys(tr, reply.body)`가 있으면 드리프트로 보고(8.4절).
5. `want_rows`가 있고 모은 행이 그 이상이면 끝낸다.
6. 응답 헤더 `c = headers.get(H_CONT_YN, "")`, `k = headers.get(H_NEXT_KEY, "")`:

| 조건 | 판정 |
|---|---|
| `c != CONT_YES` | 완결 |
| `k == ""` | 이상 `"paging:empty_key"` |
| `k`가 이미 쓴 키 | 이상 `"paging:repeated_key"` |
| 페이지 수 == `tr.max_pages` | 이상 `"paging:page_cap"` |
| 그 밖 | 다음 요청: **같은 본문** + `(CONT_YES, k)` |

7. 이상: `tr.complete_required`면 `WireContractError(api_id=…, unexpected_keys=(이름,))` — 모은 것을 전부 버린다(부분 결과를 돌려주지 않는다, F13). 아니면(차트) 모은 것으로 끝내고 드리프트만 남긴다.

어느 페이지에서든 예외가 나면 메서드 전체가 그 예외로 끝난다.

### 8.3 메서드별 조립

`deadline_at=None`이면 `clock.now() + query_timeout_s`(`KIWOOM_QUERY_TOTAL_TIMEOUT_S`, 20초)다.

| 메서드 | TR | 조립 |
|---|---|---|
| `ensure_session` | — | `await on_start()`(멱등 시작 훅) → `await tokens.token()`(결과는 버린다). 몇 번을 불러도 유효한 토큰이 있으면 HTTP 0건. `StarterKitBroker`는 이어서 서버 증명을 한다(8.6절) |
| `account_identity` | `API_ACCOUNT_ID` | `wire.account_guard`가 꺼져 있으면 `NotSupported`. `BrokerRejected`이고 코드가 `UNSUPPORTED_CODES`면 `NotSupported`. 응답 본문은 로그에 남기지 않는다 |
| `get_quote` / `get_book` | `API_QUOTE` / `API_BOOK` | 한 번 조회 → `parse_quote` / `parse_book` |
| `get_minute_bars` / `get_daily_bars` | `API_MINUTE_BARS` / `API_DAILY_BARS` | 페이저(`want_rows=n`) → 파서. 일봉의 기준일은 `trade_date_of(clock.now())` |
| `list_instruments(market)` | `API_INSTRUMENTS` | `KOSPI`: 먼저 `MARKET_CODE_ETF` 목록을 전부 읽어 `etf_symbols`를 만들고, `MARKET_CODE[KOSPI]` 목록을 읽어 파싱한 뒤, ETF 목록에만 있는 종목을 `ETF`로 덧붙인다. `KOSDAQ`: `MARKET_CODE[KOSDAQ]` 목록만(`etf_symbols` 비움). `as_of = trade_date_of(clock.now())` |
| `place_order` | `API_ORDER_BUY` / `API_ORDER_SELL` | 아래 |
| `cancel_order` | `API_ORDER_CANCEL` | 아래(동작 = `OrderActionKind.CANCEL`) |
| `list_open_orders(symbol)` | `API_OPEN_ORDERS` | `wire.open_orders_shape == "all_symbols"`: 전 종목 요청 하나 → 파싱 → `symbol`이 있으면 로컬에서 거른다. `"by_symbol"`: `symbol`이 있으면 그 종목 요청. `symbol is None`이면 **펼치기** — 아래의 종목마다 종목 요청을 보내 합치고 주문번호로 중복을 지운다. `fetch_started_at` = 메서드 시작 시각, `server_time` = 마지막 응답의 `server_time` |
| `list_fills_today(symbol)` | `API_FILLS_TODAY` | 언제나 전 종목 요청 → `parse_fills` → `symbol`이 있으면 로컬에서 거른다. 시각 두 개는 위와 같음 |
| `list_order_history(trade_date)` | `API_ORDER_HISTORY` | 페이저 → `parse_order_history`. `BrokerRejected`이고 코드가 `UNSUPPORTED_CODES`면 `NotSupported` |
| `get_cash` | `API_CASH` | `parse_cash(…, as_of=reply.received_at)` |
| `get_holdings` | `API_HOLDINGS` | 페이저 → `parse_holdings(…, as_of=메서드 시작 시각)` |
| `aclose` | — | `await on_close()`(종료 훅, 8.7절: 로그 내리기 → `KiwoomHttp.aclose` — 진행 중인 주문 전송은 끊지 않는다). 멱등 |

**펼칠 종목**(`by_symbol`에서 전 종목을 물을 때): `list_order_history(오늘)`의 종목(처음 나온 순서) + `await orders.live()`의 종목(원장의 살아 있는 주문). 내역만 믿으면 거기 안 보이는 우리 주문이 미체결 목록에서 빠지고, 대사는 그 주문을 취소된 것으로 닫는다.

- 둘 다 비면 `PROBE_SYMBOL` 하나를 묻는다. 미체결 요청을 한 번도 보내지 않은 조회가 "0건"으로 성공하는 일은 없다.
- 내역이 `NotSupported`면 원장의 종목만 쓰고 WARNING `open_orders_without_history`(밖에서 낸 주문은 안 보인다, 13절 L4). 내역의 다른 오류는 그대로 나간다.
- 원장을 못 읽으면(`StorageError`) `BrokerUnavailable(api_id=API_OPEN_ORDERS, lane=CallLane.ACCOUNT)`. 빈 목록으로 대신하지 않는다.

**`place_order(request, *, deadline_at, may_send=None)`** (`cancel_order`도 같은 틀이다. 다만 `may_send`가 없다 — kill과 종료 중에도 취소는 나가야 한다)

1. `api_id = order_api_id(request.side)`, `action = OrderAction.BUY | SELL`.
2. `body = build_order_request(request, wire=wire, account_no=…)` → `check_order_body(api_id, body, wire=wire)`. `ContractError`는 그대로 나간다(전송 전. 브로커 오류가 아니라 우리 결함이다). 이어서 `_blocked(TR[api_id])`가 오류를 주면 그것을 던진다(러너도 킷도 부르지 않는다).
3. `reply, row = await runner.run_order(api_id, send, deadline_at=deadline_at)` — `send`는 본문을 다시 만들어 `_attempt(…, exchange=order_exchange, may_send=may_send, …)`를 한 번 부른다. `may_send`를 여기서 미리 부르지 않는다: 차례를 기다리기 전의 답은 기다린 뒤에는 옛것이다.
4. `ack = parse_order_ack(reply.body, api_id=api_id, wire=wire, accepted_at=reply.received_at)`.
5. `action_mismatch(action, ack.raw_action_text)`면 `BrokerActionMismatch(api_id=api_id, http_status=reply.http_status, hint_order_no=ack.broker_order_no)`를 던진다. 실행 쪽은 이 예외를 아키텍처 7.1절 결과표의 트립와이어 행으로 처리한다.
6. `return ack.model_copy(update={"call": row})`.
7. 2~5에서 나가는 모든 `BrokerError`에는 `call_log`가 있어야 한다. 없으면(교환을 부르기 전에 끝났다: 세션 조건, limiter 기한, 차단기, 토큰 실패) 이 자리에서 만든다 — `BrokerCallLog(at=clock.now(), api_id, lane=ORDER, attempt=1, delivery=e.delivery, http_status=e.http_status, broker_code=e.broker_code, error_kind=e.code, elapsed_ms=<메서드 경과>, request_json=<가린 본문>, response_text=None)`.
8. `BrokerRateLimited`이고 `wire.orders_resend_on_rate_limit`이면 같은 `call_log`를 단 `BrokerNotSent(api_id=api_id, cause_kind="rate_limited")`로 바꿔 던진다(기본은 꺼짐 → 그대로 나가 `UNKNOWN`).

주문 메서드는 내부 재시도가 없다. `BrokerNotSent.cause_kind`의 값 가운데 둘은 **계약**이고 실행 쪽은 이 둘을 다시 보내지 않는다: `"limiter_timeout"`(= `OrderReason.LIMITER_TIMEOUT.value`), `"gate_closed"`(= `errors.NOT_SENT_GATE_CLOSED`). 나머지는 진단용이다: `"deadline_before_send"`, `"encode_error"`, `"token_wait_timeout"`, `"token:<code>"`, `"rate_limited"`, `"server_unproven"`(8.6절), httpx 예외의 타입 이름.

### 8.4 드리프트 보고 (`rest.py`)

`_drift(api_id, *, missing: tuple[str, ...] = (), unexpected: tuple[str, ...] = ())`: `DriftThrottle.should_report(api_id, breaking=bool(missing), now_monotonic=clock.monotonic())`가 참일 때만 `emit(NewEvent(payload=BrokerWireDrift(api_id, missing_keys, unexpected_keys), summary_ko="응답 모양이 가정과 다름: <api_id> (없는 키 <n>, 모르는 이름 <m>)"))`.

| 계기 | `missing_keys` | `unexpected_keys` |
|---|---|---|
| 파서·페이저의 `WireContractError`(예외는 그대로 다시 던진다) | 예외의 값(없는 **필수** 키만) | 예외의 값 |
| 목록 TR의 모르는 최상위 키 | `()` | 키 이름 |
| 모르는 어휘(방향 글, 종목 표시) | `()` | `"<논리 이름>:unknown"` |
| 차트 페이징 이상 | `()` | `"paging:…"` |

값은 절대 싣지 않는다(이름뿐). 행 안의 모르는 키와 스칼라 TR의 모르는 키는 실행 중에는 보고하지 않는다(P4가 캡처에서 본다).

### 8.5 `starterkit/facade.py`

```python
@dataclass(frozen=True, slots=True)
class KitJudgement:
    ok: bool                       # 수준 B로 쓸 수 있는가(아니면 수준 A로 운영한다)
    call_is_async: bool
    token_is_async: bool
    problems: tuple[str, ...]      # 한국어 한 줄씩

def load_object(target: str, *, kit_path: Path | None = None) -> object: ...  # 불러오기만 한다(부르지 않는다). Raises ConfigError
def load_kit(target: str, *, kit_path: Path | None = None) -> object: ...     # load_object + 아래의 객체 얻기. Raises ConfigError
def judge_kit(obj: object) -> KitJudgement: ...
def require_kit(target: str, *, kit_path: Path | None = None) -> KitFacade: ... # load + judge. ok가 아니면 ConfigError(problems=…)
```

- `load_object`: `target = "module:object"`. `kit_path`가 디렉터리이고 `sys.path`에 없으면 **끝에** 더한다(킷이 표준 라이브러리나 우리 패키지를 가리지 못하게). `importlib.import_module(module)` → `getattr`.
- `load_kit`: `load_object`로 얻은 것이 클래스이거나 필수 인자 없는 호출체이고 `call` 속성이 없으면 한 번 불러 객체를 얻는다. 두 함수의 모든 예외는 `ConfigError("킷을 불러오지 못했습니다", problems=(type(e).__name__,))`(예외 글은 싣지 않는다 — 비밀이 섞일 수 있다).
- `judge_kit`(정적 검사, 호출하지 않는다): ① `call`, `access_token`이 호출 가능 ② `inspect.signature(call)`이 위치 인자 둘과 키워드 `cont_yn`, `next_key`(또는 `**kwargs`)를 받는다 ③ `access_token`에 필수 인자가 없다 ④ `inspect.iscoroutinefunction`으로 두 `*_is_async`. 하나라도 어기면 `ok=False`와 사유. "내부 재시도 없음"·"주문 변형 없음"·"어느 서버와 키를 쓰는가"는 정적으로 알 수 없으므로 `problems`가 아니라 `doctor --kit` 출력의 확인 질문 셋으로 나간다(9.2절 `--kit` 행). 앞의 둘은 운영자의 `KIT_ORDER_RETRY_FREE_ACK`로만 남고, 서버는 실행 중에 8.6절의 서버 증명이 확인한다.

### 8.6 `starterkit/adapter.py` — 킷 어댑터 매핑

```python
KIT_TOKEN_CACHE_S: Final = 30.0

class KitExchange:                                   # http.TrExchange
    def __init__(self, kit: KitFacade, judgement: KitJudgement, *, clock: Clock, call_deadline_s: float) -> None: ...
    async def exchange(self, request: TrRequest, *, deadline_at: datetime,
                       before_send: Callable[[], None] | None = None) -> TrReply: ...
    async def run_sync[T](self, fn: Callable[[], T], *, timeout_s: float,
                          before: Callable[[], None] | None = None) -> T: ...   # 단일 작업 스레드에서 실행(아래 표의 순서)
    async def aclose(self) -> None: ...              # executor.shutdown(wait=False, cancel_futures=True). 멱등

class KitTokenSource:                                # auth.TokenSource, ws.WsTokenSource
    def __init__(self, kit: KitFacade, judgement: KitJudgement, exchange: KitExchange, *, env: KiwoomEnv, clock: Clock,
                 call_deadline_s: float, redactor: SecretRedactor) -> None: ...
    async def token(self) -> AccessToken: ...
    async def report_rejected(self, token: AccessToken, *, code: str | None) -> None: ...   # 캐시만 비운다

class StarterKitBroker(KiwoomBroker):                # BrokerPort
    ORDER_TOKEN_FAILURE_NOT_SENT: ClassVar[bool] = False
    def __init__(self, *, own_exchange: TrExchange, orders_via_kit: bool, …) -> None: ...   # 나머지 인자는 KiwoomBroker와 같다
    @property
    def server_proof(self) -> str: ...               # "none" | "token" | "account" — 아래의 서버 증명이 어디까지 됐는가
    async def ensure_session(self) -> None: ...      # 토큰 + 서버 증명
```

| 우리 쪽 | 킷 쪽 |
|---|---|
| `TrRequest.api_id`, `.body` | `kit.call(api_id, dict(body), cont_yn=request.cont_yn or CONT_NO, next_key=request.next_key or "")` |
| `TrRequest.path`, `.token`, `.lane`, `.send_api_id` | 쓰지 않는다(서버·경로·인증은 킷이 정한다. 그 서버가 `KIWOOM_ENV`의 것인지는 아래의 서버 증명이 확인한다) |
| `KitResponse.http_status` | `TrReply.http_status`(100~599의 `int`가 아니면 형식 오류) |
| `KitResponse.headers` | 이름을 소문자로 바꾼 사본 → `TrReply.headers`(페이저가 연속 헤더를, 러너가 `H_DATE`를 읽는다) |
| `KitResponse.body` | `Mapping`이면 `TrReply.body`, 아니면 `None`. `TrReply.text` = `json.dumps(body, ensure_ascii=False)`(로그용) |
| 동기 `call` | `ThreadPoolExecutor(max_workers=1)`에서 `loop.run_in_executor`(한 번에 하나). 순서: 차례(잠금)를 얻는다 → 작업 스레드가 앞 호출에 묶여 있으면 **제출하지 않는다**(줄에 세우면 관문을 지난 주문이 나중에 나간다) → `before_send`를 부른다 → `await` 없이 곧바로 제출한다 → `clock.wait_for(…, min(call_deadline_s, 남은 초))` |
| 비동기 `call` | `before_send`를 부른 뒤 곧바로 `clock.wait_for(kit.call(…), min(call_deadline_s, 남은 초))`(직렬화하지 않는다) |
| 킷의 예외, 기한 초과, 형식이 틀린 응답, 작업 스레드가 아직 앞 호출에 묶여 있음 | **전부 `BrokerAmbiguous(api_id=…)`**. `KitExchange`는 `BrokerNotSent`를 만들지 않는다(`before_send`가 던진 예외만 그대로 내보낸다 — 킷을 부르기 전이다) |
| `kit.access_token()` | `KitTokenSource.token()`: 동기면 같은 작업 스레드에서. 빈 문자열·예외·기한 초과 → `BrokerAmbiguous`. 성공하면 `redactor.register(값)`, `AccessToken(value, env, issued_at=now, expires_at=now + KIT_TOKEN_CACHE_S)`로 감싸 `KIT_TOKEN_CACHE_S` 동안 재사용. `env`에는 `KIWOOM_ENV`를 적지만 확인된 사실이 아니다(아래) |
| 그 뒤의 분류·로그·페이징·파싱·트립와이어·화이트리스트 | `KiwoomBroker`의 것 그대로(`classify_reply`, `call_log_row`, `check_order_body` …) |

수준 B의 배선(`build_kit_broker`): 조회 = `KitExchange`. 주문 = `settings.kit_orders_route`가 참일 때만 `KitExchange`, 아니면 우리 `KiwoomHttp`의 주문 클라이언트 + 킷의 토큰. WebSocket = `KiwoomRealtime(tokens=KitTokenSource)`. `TokenManager`는 만들지 않는다. 서버 증명의 우리 길(`own_exchange`)은 같은 `KiwoomHttp`다(주소를 `KIWOOM_ENV`가 정한다).

**서버 증명** (아키텍처 6.6절, I-1·I-2, F65) — 수준 B에서는 킷이 서버와 키를 고르므로 `KIWOOM_ENV`는 주장일 뿐이다. 킷이 실전 서버를 가리키면 `KIWOOM_ENV=mock`인 채로 실제 돈이 나간다. 그래서 `ensure_session()`은 시작 훅 뒤에 아래를 하고, 증명된 뒤에만 성공한다. 조회는 러너를 거치고(`CallPriority.HIGH`, 전체에 기한 하나 = `query_timeout_s`) 이 조회들만 `_blocked`를 보지 않는다. 겹쳐 부른 `ensure_session()`은 잠금 하나로 차례를 지킨다(뒤의 호출은 1에서 끝난다).

1. `token = await tokens.token()`. 마지막으로 증명한 토큰과 같으면(값의 SHA-256만 기억해 견준다) 끝낸다(HTTP 0건).
2. **우리 길**: `API_ACCOUNT_ID`를 `own_exchange`로 보낸다 — `KIWOOM_ENV`의 호스트에 킷의 토큰을 싣는다. 다른 서버의 토큰이면 여기서 거부된다(잠정, 15절 Q16).
3. **킷 길**: 같은 TR을 `KitExchange`(`kit.call`)로 보낸다.
4. 두 응답을 `parse_account_identity`로 읽어 `fingerprint`가 같으면 증명됐다: 우리 길에 실린 토큰의 해시를 기억하고 `server_proof = "account"`, `session_status = "ok"`.

| 2~4의 결과 | 처리 |
|---|---|
| 지문이 다르다. 또는 우리 길이 `BrokerAuthExpired`(러너가 토큰을 다시 얻어 한 번 더 해 본 뒤)나 `BrokerAuthFatal`로 끝났다 | 다른 서버나 다른 계좌다: `server_proof = "none"`, `session_status = "failed"`, 이벤트 `broker.auth_failed(code="kit_server_mismatch", fatal=True, latched=False)`(`summary_ko="킷이 KIWOOM_ENV와 다른 서버나 계좌를 본다: 시작 보류"`. 다음 성공까지 한 번만), `BrokerAuthFatal(api_id=API_ACCOUNT_ID)`를 던진다. `latched=False`라 거래 상태는 바뀌지 않는다: 시작이 9단계에 머물고, 킷 설정을 고치면 다음 `ensure_session()`이 통과한다 |
| 계좌 확인 TR을 쓸 수 없다: `wire.account_guard`가 꺼져 있거나, 어느 길에서든 `BrokerRejected`이고 코드가 `UNSUPPORTED_CODES` | `orders_via_kit`이면 증명할 수 없다: 그 오류를 올린다(주문을 킷으로 보내지 않는다). 아니면 `API_CASH` 한 건을 우리 길로 보낸다. 성공하면 증명됐다: `server_proof = "token"` + WARNING `kit_read_path_unproven`(킷의 조회가 같은 계좌를 보는지는 모른다, 13절 L1). 실패하면 이 표의 다른 두 행을 따른다 |
| 그 밖의 `BrokerError` | 확인하지 못했다: 그 오류를 그대로 올린다. 앞서 한 증명이 있으면 그대로 둔다 |

증명 전(`server_proof == "none"`)의 호출은 `_blocked(tr)`가 막는다: `ORDER` 차선 → `BrokerNotSent(api_id=…, cause_kind="server_unproven")`, `ACCOUNT` 차선 → `BrokerUnavailable(api_id=…, lane=CallLane.ACCOUNT)`, `QUOTE` 차선 → `None`(시세는 계좌와 무관하다). 그래서 증명 전에는 주문·취소가 킷에 닿지 않고 다른 계좌의 잔고가 원장에 섞이지 않는다. 토큰이 바뀌었는지는 `ensure_session()`을 부를 때만 본다(시작 9단계, `broker_warmup`, `trading.resume`, 주문의 재인증).

주문 경로에서 `BrokerNotSent`가 나올 수 있는 곳은 셋뿐이고, 어느 것도 `kit.call`을 부른 뒤가 아니다: ① 교환을 부르기 전에 끝난 경우(서버 증명 전, limiter 기한) ② 전송 관문(`may_send`, 8.1절 — 킷으로 보내는 주문에도 같다) ③ 기본 경로(우리 주문 클라이언트)에서 **우리 전송 계층이** 보내지 못했음을 증명한 경우. 킷을 부른 뒤의 실패(`kit.call`, `kit.access_token`)는 언제나 `BrokerAmbiguous`다(아키텍처 6.6절, F61).

### 8.7 조립 함수 (조립 루트와 `doctor`가 import하는 이름)

```python
@dataclass(slots=True)
class BrokerParts:
    wire: WireConfig
    broker: KiwoomBroker                 # BrokerPort
    realtime: KiwoomRealtime             # RealtimePort
    runner: CallRunner                   # CallRunnerPort
    log_buffer: BrokerLogBuffer
    http: KiwoomHttp
    token_manager: TokenManager | None   # 수준 B면 None
    token_store: TokenStore | None       # 수준 B면 None
    order_interval_ms: int               # settings.reprice_interval_problem()에 넣을 값
    visibility: OrderVisibility          # 조회가 우리 주문을 보여 주는가의 기록(아래)
    async def start(self) -> None: ...   # 시작 훅(멱등). broker.ensure_session()이 같은 것을 부르므로 따로 부르지 않아도 된다
    async def aclose(self) -> None: ...  # = broker.aclose(). realtime.stop()은 호출자가 먼저 한다(T7 → T9)
    def health(self) -> dict[str, JsonPlain]: ...   # heartbeat용: {"session", "auth_latched", "breaker"}

# rest.py
KV_ORDER_VISIBILITY: Final = ("broker", "order_visibility")
class OrderVisibility:                   # 그 kv 한 칸의 주인. 다른 코드는 직접 읽고 쓰지 않는다
    def __init__(self, wire: WireConfig, *, db: DatabasePort, kv: KvRepo, clock: Clock) -> None: ...
    async def get(self) -> bool | None: ...       # None = 모른다(기록이 없거나 지금과 다른 스위치로 잰 것)
    async def put(self, visible: bool) -> None: ...

def build_kiwoom_broker(settings: TraderSettings, *, clock: Clock, rng: Rng, db: DatabasePort, kv: KvRepo,
                        events: EventPublisher, broker_log: BrokerLogRepo, orders: OrderRepo, tasks: TaskRunner,
                        redactor: SecretRedactor, transport: HttpTransport | None = None,
                        ws_connector: WsConnector | None = None, may_issue_token: bool = True) -> BrokerParts: ...
# starterkit/adapter.py
def build_kit_broker(settings: TraderSettings, *, clock: Clock, rng: Rng, db: DatabasePort, kv: KvRepo,
                     events: EventPublisher, broker_log: BrokerLogRepo, orders: OrderRepo, tasks: TaskRunner,
                     redactor: SecretRedactor, kit: KitFacade | None = None,
                     transport: HttpTransport | None = None, ws_connector: WsConnector | None = None) -> BrokerParts: ...
```

`HttpTransport`(5.1절)·`SecretRedactor`는 `http.py`, `TaskRunner`는 `ws.py`의 것이다. `rest.py`와 `adapter.py`는 `httpx`를 import하지 않는다.

`build_kiwoom_broker`의 순서:

1. `wire = resolve_wire(settings.kiwoom_env, settings.wire_switch_overrides())`.
2. 자격 증명: `settings.kiwoom_credentials()`. `None`이면 `SIM`일 때 `SIM_CREDENTIALS`, 그 밖에는 `ConfigError`.
3. 주소: `settings.kiwoom_rest_base_url or REST_BASE_URLS[env]`, `settings.kiwoom_ws_url or WS_URLS[env]`.
4. `ssl_ctx = default_ssl_context()` → `KiwoomHttp(…, transport=transport, ssl_context=ssl_ctx)`.
5. `RunnerPolicy(env, lane_of=LANE_OF, order_api_ids=ORDER_API_IDS, base_interval_ms=base_intervals_ms(env, wire), default_interval_ms=<3.5절>, global_interval_ms=wire.limit_global_ms, busy_codes=BUSY_CODES if wire.query_busy_retry else frozenset(), global_rate_codes=RATE_GLOBAL_CODES, breaker_fail_threshold=settings.kiwoom_breaker_fail_threshold, breaker_open_s=settings.kiwoom_breaker_open_s)` → `CallRunner`.
6. `BrokerLogBuffer(db, broker_log, clock)`; `emit = lambda ev: db.write(lambda tx: events.append(tx, ev))`.
7. `FileTokenStore(settings.token_cache_path, env=env, key_fp=key_fingerprint(앱 키))` → `TokenManager(…, exchange=http, refresh_margin_s=settings.kiwoom_token_refresh_margin_s, call_sink=log_buffer.add_call, may_issue=may_issue_token)`.
8. `KiwoomBroker(query_exchange=http, order_exchange=http, tokens=token_manager, runner=runner, query_timeout_s=settings.kiwoom_query_total_timeout_s, call_sink=log_buffer.add_call, on_server_time=runner.observe_server_time, account_no=<KIWOOM_ACCOUNT_NO 값 또는 None>, limiter=runner.limiter, orders=orders, on_start=<시작 훅>, on_close=<종료 훅>, …)`.
9. `KiwoomRealtime(wire=wire, url=<3의 WS 주소>, connector=ws_connector or WebsocketsConnector(ssl_ctx), tokens=token_manager, tasks=tasks, emit=emit, frame_sink=log_buffer.add_frame, …)`.
10. `order_interval_ms = base_intervals_ms(env, wire)[API_ORDER_CANCEL]`, `visibility = OrderVisibility(wire, db=db, kv=kv, clock=clock)`.

이 함수는 I/O를 하지 않는다(파일도 소켓도 열지 않고 태스크도 띄우지 않는다). I/O는 시작 훅부터다.

`build_kit_broker`는 다음만 다르다:

- 2: 자격 증명을 읽지 않는다(킷이 쥔다). `kit`이 `None`이면 `require_kit(settings.kit_facade, kit_path=settings.kit_path)`, 주어졌으면 `judge_kit(kit)`이 `ok`여야 한다(아니면 `ConfigError`).
- `settings.kit_orders_route`인데 `wire.account_guard`가 꺼져 있으면 `ConfigError`(서버 증명의 계좌 대조를 할 수 없다, 8.6절).
- 7: 토큰 저장소와 `TokenManager` 대신 `KitExchange`(`call_deadline_s=settings.kit_call_deadline_s`)와 `KitTokenSource`를 만든다. `token_manager`와 `token_store`는 `None`.
- 8: `StarterKitBroker(query_exchange=kit_exchange, order_exchange=<kit_orders_route면 kit_exchange, 아니면 http>, own_exchange=http, orders_via_kit=settings.kit_orders_route, tokens=kit_tokens, …)`.
- 9: `tokens=kit_tokens`.

**`visibility`**: 빈 목록이 "주문이 없다"의 증거가 되려면 그 조회가 우리 주문을 보여 준다는 것이 먼저 확인돼야 한다(아키텍처 7.2절 끝 "부재의 증거력"). 무엇을 확인으로 치고 언제 바꾸는지는 `execution.md`가 정하고, 여기는 값의 자리와 시작값(`doctor`의 P7, 9.2절)을 준다. 값은 `{"v": 1, "query_venue_code", "open_orders_shape", "visible", "at"}`이고 앞의 둘은 잰 때의 `wire` 값이다. `get()`은 그 둘이 지금 `wire`와 같을 때만 `visible`을 돌려준다 — 조회 스위치를 바꾸면 다시 재야 한다.

| | 내용 |
|---|---|
| 시작 훅 (`on_start`) | 멱등(플래그를 첫 `await` 전에 세운다): ① `http.start()` ② `runner.start()` ③ `db.write`로 `kv.put(tx, *KV_BROKER_WIRE_SWITCHES, wire_switch_values(wire))`(실패는 WARNING) ④ `tasks.spawn("broker.log_flush", log_buffer.run)` |
| 종료 훅 (`on_close`) | 멱등: ① `await log_buffer.flush()` ② `await http.aclose()` ③ 킷이면 `await kit_exchange.aclose()` |
| `health()` | `{"session": broker.session_status, "auth_latched": <token_manager.latched(), 킷이면 False>, "breaker": {lane.value: runner.breaker_state(lane).value — QUOTE·ACCOUNT·ORDER}}`. 동기, I/O 없음. WS 상태는 싣지 않는다(`RealtimePort.state()`가 따로 있다) |

조립 루트(`ops.md`의 `build_broker_stack`)가 할 일은 `build_*_broker(…, orders=<OrderRepo>)`를 부르고 `parts.broker`·`parts.realtime`·`parts.runner`·`parts.token_store`를 포트로, `parts.visibility.get`과 `parts.visibility.put`을 실행 쪽에 함수로(`orders_visible`, `mark_orders_visible`) 넘기는 것뿐이다. `put`이 빠지면 장중에 확인한 조회 가시성이 남지 않아 다시 뜰 때마다 근거 없이 시작한다. 시작·종료는 포트 호출(`ensure_session`, `realtime.start/stop`, `aclose`)로 끝난다.

---

## 9. 탐침 절차 (`app/doctor.py`, W4-03)

실행 틀(`ProbeContext`, `ProbeFn`, `ProbeOutcome`, 프로필 락, 캡처 파일, `conformance_*` 저장, 종료 코드)은 `ops.md` 10.3절이 정한다. 여기는 탐침 함수마다 **무엇을 부르고 어떻게 판정하는가**다.

### 9.1 공통 규칙

1. 탐침은 `ctx.stack`(프로덕션과 같은 조립)의 객체만 쓴다: 포트 메서드와, `isinstance`로 확인한 `KiwoomBroker`·`StarterKitBroker`·`TokenManager`·`KiwoomRealtime`의 "포트 밖" 표면(5.3·7.3·8.1·8.6절), 그리고 `ctx.stack.visibility`(8.7절). 그 타입이 아니면(가짜 브로커, 킷의 토큰) 그 단계는 `None`("해당 없음")이다. 순수 함수와 상수(`spec`, `codec`, `tr_*`, `ws_frames`)는 직접 import한다.
2. **되풀이하지 않는다.** 포트 메서드는 러너가 조회를 최대 3번 시도하므로, 응답 모양을 보려는 단계는 `raw_call`(재시도·학습 없음)을 쓴다. 실패한 단계에 기대는 뒤 단계는 `None`("선행 실패")이다. 같은 api-id를 다시 부르기 전에 `clock.sleep(PROBE_MIN_SPACING_S)`(P6·P9 제외).
3. 발견 사항: `ConformanceFinding(probe_id="P<n>.<단계>", passed, detail, suggested_switch, suggested_value)`. `passed=None` = 건너뜀·판단 불가(사유는 `detail`). `suggested_switch`는 접두사 없는 스위치 이름. `detail`에는 이름·코드·개수만 쓴다(값·계좌·토큰 금지, 200자). `ProbeOutcome.status`: 하나라도 `False`면 `FAIL`, 전부 `None`이면 `SKIP`, 아니면 `PASS`. 그래서 `PASS`인 탐침에도 확인하지 못한 단계가 있을 수 있고, 화면은 `passed`가 True가 아닌 단계를 탐침 줄 아래에 한 줄씩 보인다(`ops.md` 10.3절의 출력).
4. 캡처: 탐침 함수가 시작할 때 `broker.set_tap(…)`·`realtime.set_frame_tap(…)`을 걸어 교환·프레임마다 `ctx.capture.write(probe_id, name, request, response_text)`를 부르고, 끝나면 `None`으로 되돌린다. HTTP: `name=api_id`, `request=요청 본문`, `response_text` = `{"status", "cont", "next_key", "error": <err.code>, "body": codec.mask_accounts(reply.text)}`의 JSON 글. WS: `name="ws:in"|"ws:out"`, `request=None`, `response_text=codec.mask_accounts(글)`. 발급·폐기(`AUTH` 차선)는 캡처하지 않는다. `key_diff`를 한 단계는 그 결과 한 줄을 더 쓴다: `name="key_diff"`, `request=None`, `response_text` = `{"api_id", …KeyDiff의 칸}`의 JSON 글(이름과 개수뿐이고 값은 없다).
5. 탐침 함수들이 나눠 쓰는 값(P4가 읽은 종목 목록, 스트림 수집 싱크, 탐침이 낸 주문번호, 가격제한폭)은 `doctor.py`의 실행 메모(가변 객체 하나, `run_doctor`가 실행마다 새로 만든다)에 둔다.
6. `PROBES`의 순서: P1, P3, P4, P5, P6, P7, P8, P9, P10, P2(P2는 발급 간격을 기다리므로 마지막). `prod`의 `--read-only`에서는 P12 하나.
7. `ensure_stream(ctx) -> ProbeSinks`(P7·P10이 함께 쓰는 도우미): `realtime.sinks`가 없으면 수집 싱크(`RealtimeSinks` 구현 — 받은 것을 종류별 목록에, 전이를 `(previous, current, reason)` 목록에 쌓는다)로 `realtime.start()`하고 `LIVE` 또는 `BACKOFF`를 30초까지 기다린다. `BACKOFF`를 보면 곧바로 `realtime.stop()`한다(같은 실패로 다시 붙지 않게).
8. 주문 탐침(P7~P9)은 1주씩이고, 미체결은 `list_open_orders(S)`로 보며(`by_symbol`에서도 그 종목을 바로 묻는다), 시장가 매수와 정정 주문을 보내지 않고, 함수가 끝날 때 메모에 남은 탐침 주문을 `cancel_order`로 정리한다. `client_key`는 `"doctor-<probe_id>"`.

### 9.2 절차

`b` = `ctx.stack.broker`, `rt` = `ctx.stack.realtime`, `tm` = `b.tokens`(`TokenManager`일 때), `S` = `PROBE_SYMBOL`.

| id | 하는 일 | 판정 | 제안 |
|---|---|---|---|
| `P1.issue` | `await tm.next_issue_allowed_at()`이 지났으면 `rep = await tm.issue_for_probe()`. 아니면: `await b.ensure_session()`이 성공(캐시 토큰)하면 건너뛰고, 실패하면 `clock.sleep_until(허용 시각)` 뒤 발급 | `rep.error_kind is None` → 통과. `rep.gateway_code in AUTH_HEADER_HINT_CODES` → 실패. `rep.has_return_code is False`인데 `wire.auth_require_return_code` → 실패. 그 밖의 실패 → 실패(상태·코드). 쓸 토큰이 끝내 없으면 뒤 탐침은 전부 `None` | `AUTH_SEND_API_ID_HEADER=<반대 값>` / `AUTH_REQUIRE_RETURN_CODE=false` |
| `P1.expires_tz` | (같은 보고서) | `ttl_kst_s`·`ttl_utc_s` 중 86,400에 더 가까운 쪽이 `wire.token_expires_tz`면 통과 | `TOKEN_EXPIRES_TZ=<다른 쪽>` |
| `P3.kit_server` | 수준 B(`b`가 `StarterKitBroker`)일 때만: `await b.ensure_session()` — 8.6절의 서버 증명. 아니면 `None` | 성공 → 통과(`detail`: `server_proof`가 `"account"`면 "서버와 계좌 확인", `"token"`이면 "경고: 토큰만 확인 — 킷의 조회 경로는 미확인"). `BrokerAuthFatal` → 실패("킷이 `KIWOOM_ENV`와 다른 서버나 계좌를 쓴다"). 그 밖의 오류 → 실패(코드). 실패하면 뒤 탐침은 전부 `None` | — (킷 설정이나 `KIWOOM_ENV`를 사람이 고친다) |
| `P3.account_identity` | `await b.account_identity()` | 성공 → 통과(`detail` = `masked`). `NotSupported` → 스위치가 꺼져 있으면 `None`, 켜져 있으면 실패. `BrokerRejected`의 코드가 `MISSING_INPUT_CODES` → 실패 | `ACCOUNT_GUARD=false` / `SEND_ACCOUNT_NO=true` |
| `P4.<port_method>`, `P4.list_instruments_kosdaq` (11개) | 조회 포트 메서드를 하나씩 한 번: `get_quote(S)`, `get_book(S)`, `get_minute_bars(S, 5)`, `get_daily_bars(S, 5)`, `list_instruments(KOSPI)`와 `list_instruments(KOSDAQ)`(여러 쪽이라 `deadline_at` = 지금 + 180초), `get_cash()`, `get_holdings()`, `list_open_orders()`, `list_fills_today()`, `list_order_history(오늘)`. 탭이 잡은 첫 응답에 `diff = codec.key_diff(…)` | 표 아래 **키 판정** | 계좌 TR이 `MISSING_INPUT_CODES`로 거절 → `SEND_ACCOUNT_NO=true` |
| `P4.open_orders_shape` | `list_open_orders()`가 `MISSING_INPUT_CODES`로 거절됐을 때만: `b.raw_call(API_OPEN_ORDERS, build_open_orders_request(S, …))` | 이것이 성공하면 실패로 적는다 | `OPEN_ORDERS_SHAPE=by_symbol` |
| `P5.first_request` | `b.raw_call(API_INSTRUMENTS, build_instruments_request(MARKET_CODE[KOSPI]), cont_yn=CONT_NO, next_key="")`와 헤더 없는 같은 호출 | 현재 스위치의 방식이 성공 → 통과. 다른 쪽만 성공 → 실패 | `PAGING_FIRST_REQUEST=<다른 쪽>` |
| `P5.next_page` | 성공한 응답의 헤더가 `(CONT_YES, k)`면 같은 본문 + `cont_yn=CONT_YES, next_key=k` | 성공이고 첫 행이 1쪽과 다르면 통과. 1쪽이 그대로 다시 오면 실패("연속 헤더가 무시됨"). 1쪽이 끝이었으면 `None` | — |
| `P6.rate_limit` | `b.raw_call(API_QUOTE, build_quote_request(S), paced=False)` 3번 연달아 → `clock.sleep(2.0)` | 거절이 `BrokerRateLimited`로 분류되면 통과(`detail`: HTTP 상태, 코드, 읽은 한도 N). 다른 분류의 거절 → 실패. 거절이 없으면 `None` | N이 기본 간격보다 빡빡하면 `LIMIT_MOCK_PER_TR_MS=ceil(1100/N)` |
| `P7.resting_buy` | `sinks = await ensure_stream(ctx)`. `get_quote(S)`의 탭 본문을 `codec.extract(TR[API_QUOTE].scalars, …)`로 읽어 `lower_limit`·`upper_limit`를 얻는다(못 읽으면 P7~P9 전부 `None`). `place_order(BUY, LIMIT, 1주, lower_limit)` → `list_open_orders(S)` | **그 주문번호의 행이 있고 `side is BUY`이고 `is_cancel_or_modify`가 거짓이면 통과.** 방향이 다르거나 정정·취소 행이거나 `BrokerActionMismatch`면 실패하고 남은 주문 탐침을 중단한다("주문 경로 사용 금지"). 행이 없으면 다음 줄로 | 유형 코드로 거절 → `ORDER_TYPE_CODE_LIMIT` 확인(값은 제안하지 않는다) |
| `P7.query_venue` | 위에서 행이 없을 때만: `b.raw_call(API_OPEN_ORDERS, build_open_orders_request(<by_symbol이면 S, 아니면 None>, wire=replace(wire, query_venue_code=QUERY_VENUE_ALT)))` | 여기서 보이면 실패로 적고 그 행으로 위 판정을 잇는다. 여기도 없으면 실패("접수된 주문이 조회되지 않음") + 중단 | `QUERY_VENUE_CODE=<QUERY_VENUE_ALT>` |
| `P7.cancel_all` | `cancel_order(qty=None)` → `list_open_orders(S)` | 접수되고 원주문이 사라지면 통과. 아니면 실패 — 수량 1로 한 번 더 취소(정리)하고 결과를 `detail`에 | `CANCEL_ALL_QTY_VALUE` 확인 |
| `P7.marketable_buy` | `q0` = `get_holdings()`의 `S` 수량(없으면 0) → `place_order(BUY, LIMIT, 1주, upper_limit)` → `clock.sleep(2.0)` → `list_fills_today()` | 그 주문의 `cum_filled_qty == 1`이고 `avg_price`가 있으면 통과. `WireContractError` → 실패(`detail`: 없는 단가 키) | `FILLS_PRICE_KEYS`(키 이름은 캡처에서 확인) |
| `P7.holding_row` | 위 주문이 접수됐으면 언제나: `get_holdings()` → `get_cash()`. `S`의 수량이 아직 `q0`면 `clock.sleep(3.0)` 뒤 한 번 더 본다(반영이 늦을 수 있다) | `qty == q0 + 1`이고 `sellable_qty >= 1`이고 `avg_cost > 0`이며 두 응답의 키 판정이 통과면 통과. 어긋나면 실패(`detail`: 어긋난 항목). 체결은 봤는데 수량이 그대로면 실패, 체결도 못 봤으면 `None`("체결되지 않음")이고 남은 주문을 취소한다 | — |
| `P7.market_sell` | 보유가 1주 늘었거나 체결을 봤으면 앞 단계의 판정과 상관없이 한다(1주를 남기지 않는다): `place_order(SELL, MARKET, 1주)` → `clock.sleep(2.0)` → `list_fills_today()` | 체결되면 통과. 입력 오류로 거절되면 실패("1주가 남아 있음 — 직접 정리") | `ORDER_MARKET_PRICE_VALUE=<다음 값: empty → zero → omit>` |
| `P7.order_history` | `list_order_history(오늘)` | 위 주문번호들이 있으면 통과 | — |
| `P7.ws_events` | 스트림이 `LIVE`였을 때: `sinks`의 주문 이벤트 | 매수 주문에 `ACK`와 `FILL`이 있고 마지막 이벤트의 `order_qty − remaining_qty == 1`이면 통과. `exec_qty_hint`가 누적 증가분과 다르면 실패. 취소된 주문에 `FILL`이 있으면 실패(15절 Q8). 스트림이 없었으면 `None` | `WS_FILL_QTY_SOURCE=cumulative_only` |
| `P8.reject` | `get_holdings()`에 `S`가 없을 때만: `place_order(SELL, LIMIT, 1주, upper_limit)` | `BrokerRejected`이고 `list_open_orders(S)`에 없으면 통과(`detail`: 거부 코드, HTTP 상태). 다른 분류 → 실패. 접수되면 즉시 취소하고 `None` | — |
| `P9.burst` | `b.raw_call(API_ORDER_BUY, build_order_request(<하한가 지정가 매수 1주>), paced=False)` 2번 연달아 → `list_open_orders(S)` → 남은 탐침 주문 취소 | 미체결의 탐침 주문 수가 접수 응답 수보다 많으면 실패("거부 응답인데 접수됨"). 둘째가 `BrokerRateLimited`이고 수가 맞으면 통과. 둘 다 접수 → 통과("주문 한도가 가정보다 느슨") | —(`ORDERS_RESEND_ON_RATE_LIMIT`는 운영자가 정한다) |
| `P10.login` | `sinks = await ensure_stream(ctx)`(이미 있으면 그대로). 전이 기록을 읽는다 | `REGISTERING`이나 `LIVE`에 닿았으면 통과. `CONNECTING`·`LOGGING_IN`에서 `BACKOFF`로 갔으면 실패(`detail` = `reason`) | — |
| `P10.account_reg` | (같은 기록) | `LIVE` → 통과. `reason`이 `account_reg_rejected:…` → 실패 | `WS_ACCOUNT_REG_ITEM=<다른 모양>` |
| `P10.session_reg` | `rt.stats().session_reg_ok` | `True` 통과 · `False` 실패 · `None` → `None` | `WS_SESSION_INFO_SEPARATE_REG=false` |
| `P10.symbol_reg` | `await rt.set_subscriptions(WatchPlan(p3_rest=(S,), max_symbols=1))` | `registered`에 있으면 통과, `rejected`면 실패 | — |
| `P10.ping` | `LIVE` 뒤 70초까지 기다린 다음 `rt.stats()` | `frames[WS_PING] >= 1` → 통과(`detail`: 주기). `ping_interval_s >= watchdog_s` → 실패. 0개 → `None`("PING 없음") | `WS_WATCHDOG_S=<2 × 주기>` |
| `P10.tick` / `P10.book` | (장중만) 그 70초 동안의 `sinks`의 시세·호가 | 틱이 있으면 `P10.tick` 통과(없으면 `None`). 틱은 있는데 호가가 없으면 `P10.book` 실패 | `WS_USE_BOOK_STREAM=false` |
| `P10.cap` | 메모의 종목 앞 `wire.ws_max_symbols`개로 `set_subscriptions` | `rejected`가 비면 통과(`detail`: 등록 수). 아니면 실패(`detail`: 등록된 수 N) | `WS_MAX_SYMBOLS=<N을 20의 배수로 내림>` |
| `P10.vi` | `sinks`의 VI 이벤트 | 있으면 통과(개수), 없으면 `None` | — |
| `P10.duplicate_session` | (마지막) `conn = await rt.connector.connect(rt.url, open_timeout_s=10.0)` → `login_frame(<b.tokens.token()의 값>)` 전송 → 10초 동안 `conn.recv()`(PING은 그대로 되돌린다)와 첫 세션의 전이를 본다 → `conn.close()` → `rt.stop()` | 관찰만(통과): 어느 쪽이 끊겼는지와 `SystemFrame`·종료 코드. 아무 일도 없으면 `None` | — |
| `P2.second_issue` | `prev = await tm.token()` → `clock.sleep_until(await tm.next_issue_allowed_at())`(길면 600초. 시작할 때 안내) → `rep = await tm.issue_for_probe(send_api_id_header=not wire.auth_send_api_id_header)` | 관찰(통과): 다른 헤더 모양이 되는지. P1이 실패했는데 이것이 성공하면 P1의 제안이 확정된다 | (P1과 같음) |
| `P2.previous_token` | 새 발급이 성공했고 `prev`가 만료 전일 때: 값이 같으면 "같은 토큰 재발급", 다르면 `b.raw_call(API_QUOTE, …, token=prev)` | 관찰(통과): "이전 토큰도 유효" / 인증 오류면 "새 발급이 이전 토큰을 무효화" | — |
| `P2.revoke` | 이전 토큰이 값이 다르고 유효했을 때만: `await tm.revoke(prev)` → 같은 `raw_call` | 폐기 응답이 성공이고 그 뒤 호출이 인증 오류면 통과 | — |

**키 판정**(P4의 11개와 `P7.holding_row`의 두 조회. P7의 미체결·체결·내역 조회도 행을 처음 본 응답에 같은 것을 하고, 실패면 그 단계의 실패다). 위에서부터 먼저 맞는 것이다. 이름이 길면 `detail`에는 앞의 몇 개와 개수만 쓰고 전체는 캡처의 `key_diff` 줄에 있다.

1. `NotSupported` → `None`("이 환경이 지원하지 않음"). `WireContractError`가 아닌 `BrokerError` → 실패(코드).
2. `diff.missing_required`가 있다 → 실패(없는 필드의 이름).
3. `diff.unparseable`이 있다 → 실패(값이 왔는데 읽지 못한 필드의 이름).
4. `WireContractError` → 실패(그 `missing_keys`·`unexpected_keys`).
5. 목록 TR인데 `diff.row_count == 0` → `None`, `detail="행 없음 — 행 키 미확인"`. 새 모의 계좌에서는 이것이 정상이고, 보유·미체결·체결·내역 행의 키는 P7이 확인한다.
6. 그 밖 → 통과(`detail`: 행 수, 모르는 키의 수와 앞 몇 개). `diff.missing_optional`이 있으면 `detail`을 "경고: 선택 키 없음 <이름>"으로 시작한다 — 그 값은 실행 중에 조용히 `None`이 된다(상·하한가, 전일 종가, D+2 예수금, 수수료·세금).

**조회 가시성**(8.7절 `visibility`): P7이 끝날 때 한 번 적는다. `P7.resting_buy`와 `P7.marketable_buy`가 둘 다 통과했으면 `await ctx.stack.visibility.put(True)`(낸 주문이 미체결에, 체결이 당일 체결에 보였다). 접수된 주문이 미체결 목록에 없었거나, 보유가 1주 늘었는데 그 체결이 당일 체결에 없었으면 `put(False)`. 그 밖에는(주문 거절, 체결되지 않음, 장 밖) 적지 않는다 — 앞서 적힌 값이 그대로 남는다.

| 변형 | 내용 |
|---|---|
| P11 | 자동화하지 않는다. 모의에서 trader를 하룻밤 돌린 뒤 `doctor --ledger`(원장 불변식, `ops.md`)와 `broker.auth_failed`·`broker.stream_state` 이벤트, 주문번호가 다시 시작하는지를 사람이 본다(→ `EXPIRED_TOKEN_SIGNALS`) |
| P12 (`--read-only`, `prod`) | 탐침 함수 하나. `P1.issue`(강제 발급 없이 `ensure_session()`만), `P3`, `P4`(11개), `P5`, `P10`(login·account_reg·session_reg·symbol_reg·ping)의 도우미를 그대로 부르고 `probe_id`를 `P12.<단계>`로 적는다. 이 함수에는 주문 빌더·`paced=False`·`issue_for_probe`·둘째 세션을 부르는 코드가 없다 |
| `--kit` | `load_kit(<명령의 인자 또는 settings.kit_facade>, kit_path=settings.kit_path)` → `judge_kit` → `kit_problems = judgement.problems`(적재 실패는 `ConfigError.problems`). `settings.kit_agent`가 있으면 `load_object(settings.kit_agent, kit_path=…)`로 불러와 trader가 쓸 수 있는 모양인지 시그니처로만 본다(만들지도 부르지도 않는다. 클래스와 그 밖의 호출체를 가르는 규칙은 `ops.md` 10.3절 1번의 `--kit`). 끝에 운영자 확인 질문 셋을 출력한다: ① "실패한 호출을 스스로 다시 보내지 않는가" ② "주문 본문을 바꾸지 않는가" ③ "어느 서버와 키를 쓰는가 — `KIWOOM_ENV`(지금 값을 함께 찍는다)와 같은 환경인가". ①과 ②가 둘 다 "예"일 때만 `KIT_ORDER_RETRY_FREE_ACK=true`. ③이 "아니오"거나 모르면 수준 B를 쓰지 않는다. 동적 확인은 `KIWOOM_BROKER_IMPL=kit`으로 보통의 `doctor`를 돌리는 것이다: `P3.kit_server`가 ③을 실제로 확인하고, 스택이 킷 경로로 조립되므로 P3~P5가 킷을 거친 응답을 `spec.py`와 키 수준으로 대조한다(P1·P2는 `None`) |

구현을 줄여야 하면(아키텍처의 축소 목록 ④) P6·P8·P9와 `P10.cap`·`P10.duplicate_session`은 `passed=None, detail="미구현"`으로 남길 수 있다. P1, P3~P5, P7, P10(login~symbol_reg)은 줄이지 않는다.

---

## 10. 실패 처리

| 실패 | 감지(어디서) | 대응 | 아키텍처 16절 |
|---|---|---|---|
| 주문 POST가 보냈는지 모름(전송 뒤 타임아웃, 응답 중 끊김, 5xx, 비 JSON, 주문번호 없는 성공, 킷 예외) | `http.exchange` 분류표, `classify_reply` 5·6·9행, `parse_order_ack`, `KitExchange` | `BrokerAmbiguous`·`BrokerMaintenance`(+ `call_log`). 재전송하지 않는다 | F01, F61 |
| 주문이 서버에 닿지 않음 | `http.exchange`의 미전송 예외, limiter 기한, 차단기, 토큰 실패(주문 차선), 전송 관문(`may_send`가 거짓) | `BrokerNotSent`·`BrokerUnavailable`. 재전송 여부는 `OrderManager`(사유가 `limiter_timeout`·`gate_closed`면 다시 보내지 않는다) | F02 |
| 주문 유량 거부 | 코드표 `RATE_CODES`·HTTP 429 | `BrokerRateLimited`. 러너가 학습 + `broker.rate_limited`. 재전송 없음(스위치가 켜졌을 때만 `BrokerNotSent`로 변환) | F03 |
| 업무 거부 | 코드표 "그 밖", 8행 | `BrokerRejected(reject_code, text, symbol_level)` | F04 |
| 응답 문구가 다른 동작을 명시 | `action_mismatch` | `BrokerActionMismatch(hint_order_no)` | F05 |
| 토큰 만료 | 코드표 `REAUTH_CODES`, HTTP 401 | `report_rejected` → 조회는 러너가 1회 재시도, 주문은 `not_accepted_proven`일 때만 `OrderManager`가 재전송. 재발급이 간격에 걸리면 `BrokerUnavailable(lane=AUTH)` | F07 |
| 치명 인증 코드 | 코드표 `FATAL_AUTH_CODES`(발급 응답·TR 응답·WS LOGIN) | 래치, `broker.auth_failed(fatal=True, latched=True)`, 이후 모든 호출이 `BrokerAuthFatal(NOT_SENT)` | F08 |
| 조회 유량 거부·과부하 코드 | 코드표 | 학습(과부하는 2초 대기) 후 기한 안에서 재시도, 최대 3시도 | F10 |
| 5xx·점검·연속 실패 | 4.2절 표 | 차단기: 5회 → 30초, 점검(비 JSON) → 120초. `broker.call_failed(notify=True)` | F11 |
| 필수 키 없음·빈 값, 앞뒤가 안 맞는 값(한 종목의 보유 행이 서로 다르게 둘) | `codec.rows_of`·`extract`, 파서 | `WireContractError` + `broker.wire_drift`(시간당 한 번). 부분 결과 없음 | F12 |
| 페이지 일부 실패·페이징 이상 | 페이저 | 메서드 전체 실패, 모은 행 폐기 | F13 |
| `by_symbol`에서 물을 종목이 없음, 또는 원장을 못 읽음 | 8.3절의 펼치기 | `PROBE_SYMBOL` 하나를 물어 조회가 되는지 본다 / `BrokerUnavailable`. 요청 없이 빈 목록을 돌려주지 않는다 | — |
| 킷의 토큰·조회가 `KIWOOM_ENV`의 서버나 계좌의 것이 아님 | 서버 증명(8.6절) | `BrokerAuthFatal`, `broker.auth_failed(fatal=True, latched=False)` 한 번. 증명 전의 주문·취소는 `BrokerNotSent`, 계좌 조회는 `BrokerUnavailable`(킷을 부르지 않는다) | F65 |
| 시계 오차 | `observe_server_time` → `clock_skew_s()` | 값만 제공(판단은 system_guard) | F14 |
| WS 끊김·조용한 정지 | reader의 `WsClosed`, 워치독 | `BACKOFF` → 재연결 → 재LOGIN → 로컬 상태로 재등록. `LIVE` 전이를 본 쪽이 대사 | F15 |
| 재연결 폭주·중복 세션 | 60초 안 5회 실패, `SystemFrame` | `SUSPENDED` 60초 + 알림. `SystemFrame`은 최대 백오프부터 | F16 |
| 체결 프레임 유실·중복 | (어댑터는 감지하지 않는다) | 이벤트는 누적 수량을 싣는다 → 소비자가 멱등 처리, REST 대사가 메운다 | F17, F18 |
| VI 프레임 | `to_vi_event` | `ViEvent(state=UNKNOWN)`을 그대로 전달 | F21 |
| 이벤트·로그 쓰기 실패(원장 불가) | `emit`·`BrokerLogBuffer.flush`의 예외 | WARNING 로그. 브로커 호출의 결과는 바뀌지 않는다. 로그 행은 용량까지 보관 후 폐기 | — |
| 토큰 캐시 파일 손상·권한 | `FileTokenStore.load` | 없는 것으로 취급(도장은 유지) → 간격이 허락하면 발급 | — |
| 도장 파일을 못 씀 | `record_issue_attempt`의 `OSError` | 발급을 보내지 않는다(`BrokerNotSent`) | — |
| 싱크·reader·세션 루프의 버그 | `except Exception` | ERROR 로그, 연결은 `FAIL`로 재시작. 태스크는 죽지 않는다 | — |

---

## 11. 테스트 계획

전부 `tests/unit/broker/`에 둔다(파일 이름이 패키지를 가른다). 조리법(testing.md 2.2절): 순수 함수는 P, 시계가 드는 것은 `@virtual`(M·V). 실제 소켓·실제 타이머는 없다. HTTP는 `httpx.MockTransport`, WS는 `testkit.fakes.FakeWsConnector`. testkit에서 쓰는 것: `virtual`, `VirtualClock`, `kst`, `D0`, `SeqRng`, `PortSpy`, `FakeWsConnector`/`FakeWsConnection`, `CANARY`, `log_records`, 빌더 `an_order_request`·`a_cancel_request`, 픽스처 `tmp_path`·`make_settings`.

### 11.1 W0-04

| 파일 | 케이스 → 단언 |
|---|---|
| `test_spec.py` | `test_tr_table_complete`: `TR`에 16개, 각 `port_method`가 부록 B.2와 같고 `LANE_OF`·`ORDER_API_IDS`가 표와 일치 · `test_switch_defaults_match_appendix_b`: 3.4절 표의 33행과 `WIRE_SWITCHES`의 이름·kind·기본값이 같다 · `test_wire_config_fields`: `WireConfig` 필드 집합 == 스위치 이름의 소문자 · `test_resolve_wire_overrides`: 덮어쓰기 반영, 모르는 이름·choices 위반·금지 거래소·같은 유형 코드 → `ConfigError` · `test_settings_fields_cover_switches`: `core.settings`의 `kiwoom_wire_*` 필드 이름 집합 == 스위치 집합 · `test_all_wire_names_rule`: 3.8절 규칙(api-id 16개 포함, 숫자뿐·5자 이하·제외 목록 불포함) · `test_base_intervals`: 환경·차선별 값과 `LIMIT_OVERRIDES` · `test_no_modify_api`: `ORDER_API_IDS`가 정확히 3개 · `test_required_fields_have_keys`: 모든 `F.keys`가 비어 있지 않고 `row_identity`·`row_marker`가 `rows`의 이름 |
| `test_codec.py` | `test_golden_table`: 3.9절 표 전부 · `test_empty_is_not_zero` · `test_extract_missing_vs_empty`: 없는 키 → `missing_keys`, 빈 값 → `unexpected_keys` · `test_rows_of_fallback_and_padding`: 목록 키가 다를 때 `row_marker`로 찾고 패딩 행을 버린다 · `test_enc_int_rejects_bool_negative` · `test_account_identity_stable`: 하이픈·공백 유무와 무관하게 같은 지문, `masked`는 끝 4자리 · `test_mask_accounts` · `test_drift_throttle_hourly` · `test_to_wire_keys_roundtrip` · `test_key_diff`: 없는 필수 키, 모르는 최상위·행 키를 이름으로만 돌려준다 · `test_key_diff_missing_optional`: 시세 본문에서 상한가의 키 이름만 바꾸면 `missing_optional == ("upper_limit",)`이고 새 이름은 `unknown_top`에, 행이 0개인 목록에서는 행의 선택 필드를 싣지 않는다 · `test_key_diff_unparseable`: 숫자가 아닌 가격 → `("price",)`, 빈 값·`null`·`"0"`·`"00000000"`은 아니다, 결과에 값이 없다 · `test_side_of`: 3.9절 표의 여덟 입력 · `test_account_row_with_a_quantity_is_never_padding`: 주문번호는 비고 잔량이 적힌 미체결 행은 남고 `extract`가 `WireContractError`를 낸다 |

### 11.2 W2-01

| 파일 | 케이스 → 단언 |
|---|---|
| `test_limiter.py` (M) | `test_same_api_spacing`: 연속 3회의 시작 간격 == 간격 · `test_global_spacing_across_apis` · `test_order_rank_first`: 같은 순간 대기 중이면 순위 0이 먼저 · `test_order_hold_rule`: 상위 순위가 `G` 안에 준비되면 하위가 전역 슬롯을 쓰지 않는다 · `test_fifo_within_rank` · `test_deadline_fast_fail`: 차례가 기한 뒤면 즉시 `BrokerNotSent(cause_kind="limiter_timeout")`, 시계가 가지 않는다 · `test_cancel_frees_slot` · `test_learn_target_and_squeeze`: N=1 → 1100, 같은 값 재거절 → 1375, 상한 5000 · `test_learn_never_decreases` · `test_global_scope_penalty` · `test_restore_only_raises` |
| `test_breaker.py` (M) | 4.2절 전이표의 행마다 한 케이스 · `test_maintenance_opens_at_once` · `test_half_open_single_probe` · `test_release_returns_probe` |
| `test_runner.py` (V) | `test_query_success_first_try` · `test_query_retries_not_sent_then_ok`: 대기 0.5×지터 · `test_query_max_three_attempts` · `test_query_no_retry_on_rejected_wirecontract_fatal_maintenance`(표 기반) · `test_query_rate_limited_learns_and_emits`: `kv` 문서와 `BrokerRateLimitedEvent`가 한 트랜잭션 · `test_query_busy_waits_2s_without_learning` · `test_query_auth_expired_single_retry` · `test_query_backoff_respects_deadline` · `test_order_api_on_query_lane_contract_error` · `test_order_exactly_one_send`: 모든 오류 종류에서 `send` 호출 수 == 1 · `test_order_non_whitelisted_contract_error`: `send` 호출 0 · `test_order_limiter_timeout_is_not_sent` · `test_order_gate_closed_releases_breaker`: `send`가 `BrokerNotSent(gate_closed)`로 끝나면 `send` 호출 1, 차단기의 누적 실패는 그대로, 학습·이벤트 없음 · `test_order_guard_timeout_is_ambiguous` · `test_order_rate_limited_learns_no_retry` · `test_non_broker_exception_becomes_ambiguous` · `test_breaker_opens_and_emits_once`: `BrokerCallFailed` 이벤트(`NewEvent.notify=True`) 1건 · `test_order_lane_independent_of_query_breaker` · `test_learned_limits_restored_same_day_only` · `test_clock_skew_median` · `test_event_failure_does_not_fail_call` |
| `test_log_buffer.py` (V) | `test_flush_one_transaction` · `test_overflow_drops_oldest_and_counts` · `test_flush_failure_requeues` · `test_run_flushes_every_second` |

가짜: `PortSpy(DatabasePort)`(`write`는 받은 함수를 `object()` 트랜잭션으로 부르는 호출체), `PortSpy(KvRepo)`, `PortSpy(EventPublisher)`, `PortSpy(BrokerLogRepo)`, `SeqRng`.

### 11.3 W2-02

| 파일 | 케이스 → 단언 |
|---|---|
| `test_http.py` (V, `httpx.MockTransport`) | `test_headers_and_compact_body`: 헤더 5종과 본문 바이트 · `test_no_auth_header_without_token` · `test_delivery_classification`(표 기반: httpx 예외 타입 → `BrokerNotSent`/`BrokerAmbiguous`) · `test_total_deadline_is_ambiguous` · `test_expired_deadline_not_sent` · `test_before_send_runs_last_and_can_abort`: 기한이 지났거나 본문을 만들지 못했으면 부르지 않는다, 부른 뒤 첫 대기가 전송이다, 예외를 내면 HTTP 0건이고 그 예외가 그대로 나온다 · `test_non_json_body_reply_has_no_body` · `test_server_time_parsed` · `test_order_lane_uses_order_client` · `test_aclose_waits_inflight_order` · `test_call_log_row_redacts`: `CANARY` 값·토큰·계좌번호가 행 어디에도 없다, `AUTH` 차선은 본문 없음, 길이 상한 |
| `test_errors_map.py` (P) | `test_decision_table`: 5.2절 판정표 9행 · `test_code_table`: 코드표의 행마다(주문·조회 차선 각각) · `test_body_code_beats_http_status` · `test_success_never_from_message` · `test_reauth_proven_only_with_switch` · `test_signals_gate`(`EXPIRED_TOKEN_SIGNALS`에서 뺀 신호는 만료가 아니다) · `test_quota_n_parsed` · `test_return_code_string_and_int` · `test_token_reply_table` |
| `test_auth.py` (V, `tmp_path`) | `test_cache_roundtrip_and_permissions`(0600) · `test_cache_ignored_on_env_or_key_mismatch` · `test_stamp_survives_clear_and_corrupt_cache` · `test_issue_stamps_before_send`: 전송 훅 안에서 도장이 이미 있다 · `test_one_issue_per_interval_any_failure`(표 기반: 거절·타임아웃·형식 오류 뒤 600초 안의 호출은 HTTP 0건) · `test_single_flight`: 동시 10호출에 HTTP 1건 · `test_caller_cancel_does_not_abort_issue`: 발급 중 호출자를 취소해도 토큰이 저장되고 다음 호출은 HTTP 0건 · `test_expiring_returns_old_token_while_refreshing` · `test_refresh_failure_keeps_valid_old_token` · `test_fatal_code_latches`: 이후 `BrokerAuthFatal(NOT_SENT)`, 이벤트 `latched=True` · `test_report_rejected_cas` · `test_ttl_fallback_and_tz_switch` · `test_may_issue_false_never_sends` · `test_clock_backwards_waits_full_interval` · `test_token_registered_with_redactor` · `test_issue_for_probe`: 캐시가 유효해도 한 번 발급, 간격 안이면 `BrokerUnavailable`, 전송 뒤 실패는 `IssueReport.error_kind`로 |

### 11.4 W2-03

| 파일 | 케이스 → 단언 |
|---|---|
| `test_tr_market.py` (P) | `test_quote_ok_and_prev_close_fallbacks` · `test_quote_zero_price_is_contract_error` · `test_quote_symbol_mismatch` · `test_book_empty_or_inverted` · `test_minute_bars_order_complete_and_n` · `test_daily_bars_today_incomplete_turnover_unit` · `test_instruments_flags`(어휘표 기반, 모르는 값 → `OTHER` + 이름) · `test_instruments_class_and_preferred` |
| `test_tr_orders.py` (P) | `test_order_body_limit_and_market_variants`(`ORDER_MARKET_PRICE_VALUE` 3종) · `test_body_is_fresh_each_call` · `test_cancel_all_uses_literal_only` · `test_check_order_body_rejects`(표 기반: 다른 api-id, 금지 거래소, 모르는 유형 코드, 수량 0, 남는 키) · `test_ack_without_order_no_is_ambiguous` · `test_action_mismatch_matrix`(동작 3 × 문구 조합. 낱말 없는 문구는 언제나 `False`) · `test_open_orders_filled_from_remaining` · `test_open_orders_remaining_exceeds` · `test_fills_grouped_sum_avg` · `test_fills_alt_price_key_and_missing` · `test_fills_exceeds_order_qty` |
| `test_tr_account.py` (P) | `test_cash_required_and_signed` · `test_cash_empty_string_is_error` · `test_holdings_prefix_code_zero_qty_dropped` · `test_holdings_sellable_exceeds_or_conflict` · `test_order_history_cancel_flag` · `test_account_identity_masked` · `test_send_account_no_switch` |

### 11.5 W2-04

| 파일 | 케이스 → 단언 |
|---|---|
| `test_ws_frames.py` (P) | `test_parse_each_frame_kind` · `test_parse_never_raises`(깨진 글 표) · `test_reg_remove_shapes`(계좌 항목 2종) · `test_order_event_kind_precedence`(7.2절 ①~⑤ 표) · `test_cancel_confirm_with_stale_exec_no_is_not_fill` · `test_exec_qty_hint_modes` · `test_side_conflict_is_none` · `test_book_inverted_dropped` · `test_vi_always_unknown` · `test_session_code_case_sensitive` · `test_raw_log_row_masks_account` |
| `test_ws.py` (V, `FakeWsConnector`) | `test_happy_path_to_live`: 프레임 순서 = LOGIN → 계좌 → 장운영 → 종목, 상태 열 == 전이표 · `test_ping_echoed_verbatim_immediately` · `test_control_spacing_300ms_and_single_flight` · `test_reconnect_reregisters_from_local_state` · `test_plan_diff_remove_before_reg_and_idempotent` · `test_cap_and_report`(dropped·rejected) · `test_set_subscriptions_when_not_live_returns_empty` · `test_watchdog_triggers_backoff` · `test_watchdog_relaxes_after_two_silent_connections` · `test_backoff_sequence_with_jitter_and_reset` · `test_five_failures_suspend_60s_event` · `test_system_frame_max_backoff` · `test_login_rejected_reports_token` · `test_order_events_lossless_under_backpressure`: 큐가 차도 순서·개수 보존 · `test_quotes_coalesced_per_symbol` · `test_sink_exception_does_not_kill` · `test_outage_60s_notify_once` · `test_stop_idempotent_and_closed_state` · `test_raw_frames_only_order_and_balance` · `test_token_never_logged`(`log_records`) · `test_stats_and_frame_tap`: PING 간격·장운영 등록 결과가 보이고 탭의 LOGIN 글에 토큰이 없다 |

`TaskRunner`의 테스트용 구현은 `test_ws.py` 안에 둔다(`asyncio.TaskGroup`으로 팩토리를 돌리는 20줄).

### 11.6 W3-01

| 파일 | 케이스 → 단언 |
|---|---|
| `test_rest.py` (V, `httpx.MockTransport` + 실제 `KiwoomHttp`·`CallRunner`·`TokenManager`) | `test_all_port_methods_present`: `KiwoomBroker`가 `BrokerPort`의 모든 메서드를 가진다 · `test_paging_collects_all_pages_same_body` · `test_paging_first_request_switch` · `test_paging_anomaly_fails_closed`(빈 키·반복 키·상한) · `test_page_failure_discards_everything` · `test_boundary_duplicate_rows_removed` · `test_holdings_conflicting_rows_fail`: 한 종목의 행이 값이 다르게 둘이면(한 쪽 안에서든 두 쪽에 걸쳐서든) `WireContractError`, 모든 칸이 같은 행은 한 번만 센다 · `test_chart_stops_at_n` · `test_query_call_rows_go_to_sink` · `test_auth_expired_reissues_and_retries_once` · `test_open_orders_by_symbol_fanout`: 내역의 종목 + 원장의 살아 있는 주문의 종목(내역에 없는 것 하나) · `test_open_orders_by_symbol_never_empty_without_a_request`: 내역과 원장이 비면 `PROBE_SYMBOL` 요청 1건 · `test_open_orders_by_symbol_ledger_failure_is_unavailable` · `test_order_visibility_roundtrip`: 기록 없음 → `None`, 적은 값이 그대로, 조회 스위치가 다르면 `None` · `test_snapshot_times` · `test_account_identity_not_supported` · `test_list_instruments_kospi_merges_etf` · `test_drift_event_once_per_hour_names_only` · `test_default_deadline_is_query_timeout` · `test_order_history_not_supported` · `test_ensure_session_start_hook_once`: kv 기록·로그 태스크 spawn이 한 번 · `test_aclose_flushes_then_closes` · `test_health_shape`: 키 셋, `session`이 `none` → `ok` → (발급 실패 뒤) `failed` · `test_raw_call_once_no_retry_no_learning` · `test_tap_sees_every_exchange` |
| `test_rest_orders.py` (V) | `test_place_order_single_http`: 어떤 실패에도 HTTP ≤ 1 · `test_ack_carries_call_log` · `test_every_error_has_call_log`(표 기반, limiter 기한·차단기 포함) · `test_whitelist_checked_before_send` · `test_gate_closed_while_waiting_limiter`: 차례를 기다리는 동안 `may_send`가 거짓이 되면 HTTP 0건, `BrokerNotSent(cause_kind="gate_closed")`와 `call_log`, 차단기 상태·누적은 그대로 · `test_gate_closed_while_waiting_token` · `test_gate_called_once_after_waits`: 토큰을 얻은 뒤 한 번, 그 뒤 첫 대기가 POST · `test_gate_exception_is_closed` · `test_cancel_has_no_gate` · `test_action_mismatch_raises` · `test_rate_limited_stays_unknown_by_default_and_not_sent_with_switch` · `test_token_failure_on_order_is_not_sent` · `test_cancel_all_literal` · `test_classify_order_failure_matrix`: 5.2절 코드표의 주문 열 |
| `test_starterkit_facade.py` (P) | `test_load_module_object` · `test_load_object_does_not_call` · `test_load_error_hides_message` · `test_judge_surface_and_async` · `test_judge_rejects_bad_signature` |
| `test_starterkit_adapter.py` (V) | 파일 안의 `HostileKit`(예외·지연·형식 오류·빈 토큰을 대본으로 내는 가짜 킷) · `test_kit_query_roundtrip_headers_paging` · `test_kit_exception_is_ambiguous_never_not_sent`(조회·주문) · `test_async_kit_deadline_is_ambiguous` · `test_sync_kit_runs_in_single_worker` · `test_default_route_orders_use_own_client_with_kit_token` · `test_via_kit_route_requires_both_flags` · `test_kit_token_failure_on_order_is_ambiguous`(예외, 빈 값, 기한 초과) · `test_whitelist_applies_to_kit_orders` · `test_kit_token_registered_with_redactor` · `test_server_proof_same_account_then_cached`: 요청 2건(우리 길 1, 킷 길 1), 같은 토큰의 둘째 `ensure_session()`은 0건(겹쳐 불러도 합이 2건), 토큰이 바뀌면 다시 2건 · `test_server_proof_other_account`: `BrokerAuthFatal`, `broker.auth_failed(latched=False)`는 되풀이해도 1건 · `test_server_proof_token_rejected_by_our_host` · `test_unproven_orders_and_cancels_never_touch_kit`: `kit.call` 0건, `cause_kind="server_unproven"` · `test_unproven_account_queries_unavailable` · `test_server_proof_without_account_tr`: 우리 주문 길이면 `server_proof == "token"`과 WARNING, 킷 주문 길이면 실패 · `test_server_proof_transient_error_keeps_earlier` · `test_kit_orders_need_account_guard`: `ConfigError` · `test_kit_gate_closed_before_call`: `kit.call` 0건 · `test_busy_worker_never_queues_an_order` |

---

## 12. 패키지 표

파일 목록은 부록 A와 같다. 여섯 패키지 모두 **critical**이다(주문·금액·포지션·인증·비밀 중 하나 이상을 다룬다).

| id | 파일(`src/kiwoom_agent/broker/`) | 예상 줄 수(프로덕션) | 나눌 자리 | 같은 웨이브에서 필요한 것 |
|---|---|---|---|---|
| W0-04 | `kiwoom/spec.py`, `kiwoom/codec.py` | 520 + 330 = 850 | `spec.py` → `codec.py` 순서로(파일별) | W0-06: 빈 `broker/__init__.py`·`broker/kiwoom/__init__.py`, 가드 `test_wire_names.py`가 `spec.ALL_WIRE_NAMES`를 읽는다. 그 밖에는 `core`만 |
| W2-01 | `resilience/limiter.py`, `breaker.py`, `runner.py` | 260 + 110 + 400 = 770 | — | W2-14의 `BrokerLogRepo` 구현은 쓰지 않는다(포트 `core.ports_repos.BrokerLogRepo` + `PortSpy`). W2-02~04에서 import하는 것 없음 |
| W2-02 | `kiwoom/http.py`, `auth.py`, `errors_map.py` | 300 + 360 + 220 = 880 | — | 없음(`spec`·`codec`은 W0-04, `Redactor`는 W1-03) |
| W2-03 | `kiwoom/tr_market.py`, `tr_orders.py`, `tr_account.py` | 350 + 400 + 300 = 1,050 | 파일별(부록 A): `tr_orders.py`를 먼저 | 없음(`side_of`는 W0-04의 `codec.py`) |
| W2-04 | `kiwoom/ws.py`, `ws_frames.py` | 630 + 300 = 930 | `ws_frames.py`(순수) → `ws.py` | 없음. 토큰은 자기 `WsTokenSource` 프로토콜로 받고(W2-02를 import하지 않는다) `side_of`는 W0-04의 `codec.py`에서 쓴다(W2-03을 기다리지 않는다) |
| W3-01 | `kiwoom/rest.py`, `starterkit/facade.py`, `starterkit/adapter.py` | 580 + 110 + 260 = 950(부록 A). 서버 증명과 `OrderVisibility`로 100줄쯤 더 될 수 있다 | `starterkit/`(부록 A): `rest.py`를 먼저 | 없음. W3-02(`sim/core.py`)를 쓰지 않는다 — 단위 테스트는 `httpx.MockTransport`와 대본 응답 |

**W0-04에 남은 일**: `spec.py`와 `codec.py`는 이미 구현돼 있다. 이 판에서 더해진 것은 덧붙이기 셋이고 이름을 바꾸거나 없앤 것은 없다 — `side_of`, `KeyDiff.missing_optional`·`unparseable`과 `key_diff`의 계산(3.9절), 테스트 `test_side_of`·`test_key_diff_missing_optional`·`test_key_diff_unparseable`(11.1절). W2-03·W2-04가 `side_of`에, W4-03이 `KeyDiff`에 기대므로 웨이브 2가 시작되기 전에 넣는다.

**수용 검사**(실제 브로커·LLM·Telegram 없이 돈다. 공통은 부록 A 규칙 6이다: 그 웨이브에서 `broker/`를 혼자 맡는 W0-04와 W3-01은 `scripts/check.sh broker`, 나눠 맡는 W2-01~W2-04는 `scripts/check.sh --own <자기 src와 테스트 파일들>` — `testing.md` 3.5절. 둘 다 ruff·mypy·가드·테스트를 돌린다)

| id | 검사 |
|---|---|
| W0-04 | `pytest tests/unit/broker/test_spec.py tests/unit/broker/test_codec.py` · `test_switch_defaults_match_appendix_b`와 `test_tr_table_complete` 통과 · `tests/unit/guards/test_wire_names.py` 통과 · `test_side_of`, `test_key_diff_missing_optional`, `test_key_diff_unparseable` 통과 · `python -c "from kiwoom_agent.broker.kiwoom import spec; assert len(spec.TR) == 16 and len(spec.WIRE_SWITCHES) == 33"` |
| W2-01 | `pytest tests/unit/broker/test_limiter.py test_breaker.py test_runner.py test_log_buffer.py` · `grep -rn "kiwoom_agent.broker.kiwoom\|kiwoom_agent.broker.starterkit" src/kiwoom_agent/broker/resilience`가 0건 · `test_order_exactly_one_send`, `test_order_gate_closed_releases_breaker` 통과 |
| W2-02 | `pytest tests/unit/broker/test_http.py test_errors_map.py test_auth.py` · `test_one_issue_per_interval_any_failure`, `test_issue_stamps_before_send`, `test_call_log_row_redacts`, `test_before_send_runs_last_and_can_abort` 통과 · `httpx` import가 `http.py`에만 있다(가드 A7) |
| W2-03 | `pytest tests/unit/broker/test_tr_market.py test_tr_orders.py test_tr_account.py` · `test_body_is_fresh_each_call`, `test_cancel_all_uses_literal_only`, `test_action_mismatch_matrix` 통과 · 세 파일에 `async def`가 없다 |
| W2-04 | `pytest tests/unit/broker/test_ws_frames.py test_ws.py` · `test_happy_path_to_live`의 상태 열이 `WS_TRANSITIONS`로만 설명된다 · `websockets` import가 `ws.py`에만 있다 |
| W3-01 | `pytest tests/unit/broker/test_rest.py test_rest_orders.py test_starterkit_facade.py test_starterkit_adapter.py` · `test_all_port_methods_present`, `test_place_order_single_http`, `test_kit_exception_is_ambiguous_never_not_sent` 통과 · 전송 관문: `test_gate_closed_while_waiting_limiter`, `test_gate_closed_while_waiting_token` · 보유의 중복 행: `test_holdings_conflicting_rows_fail` · `by_symbol`: `test_open_orders_by_symbol_never_empty_without_a_request` · 서버 증명: `test_server_proof_other_account`, `test_server_proof_token_rejected_by_our_host`, `test_unproven_orders_and_cancels_never_touch_kit` · `rest.py`·`adapter.py`에 `httpx` import 없음 |

---

## 13. 남은 한계

열린 계약 변경 요청은 없다. 이 문서가 기대는 것은 모두 core에 있다: `BrokerActionMismatch`(옛 요청 CR-BRK-1, 1.1.0), `place_order(may_send=)`와 `errors.NOT_SENT_GATE_CLOSED`(1.2.0). 새 설정도 없다(이 문서의 상수는 전부 모듈 상수다). 아래는 알고 남긴 것이다.

| id | 한계 | 지금 막는 것 |
|---|---|---|
| L1 | 수준 B에서 계좌 확인 TR을 쓸 수 없으면 킷의 **조회**가 같은 계좌를 보는지 증명하지 못한다(우리 길에서 토큰만 확인한다) | 견줄 다른 값이 있는지는 공식 명세를 봐야 안다. 킷의 토큰이 `KIWOOM_ENV`의 서버에서 통하므로 남는 경우는 서버마다 토큰을 따로 쥔 킷뿐이다. 주문은 우리 길로만 나간다(`KIT_ORDERS_VIA_KIT=true`면 증명이 실패한다). WARNING과 `P3.kit_server`가 알린다 |
| L2 | 다른 서버의 토큰이 거부된다는 것은 가정이다(15절 Q16) | 거부되지 않아도 두 길의 계좌 대조가 다른 계좌를 잡는다. 계좌 확인 TR까지 쓸 수 없을 때만 구멍이다 |
| L3 | 킷이 안에서 다시 보내거나 주문을 바꾸는지는 우리가 확인할 수 없다 | 주문은 기본으로 우리 길로 보낸다. 킷으로 보내려면 운영자가 `KIT_ORDER_RETRY_FREE_ACK=true`로 책임진다 |
| L4 | `OPEN_ORDERS_SHAPE=by_symbol`에서는 이름을 아는 종목만 묻는다. 밖에서(HTS 등) 낸 주문은 오늘 내역에 있을 때만 보인다 | 서버가 전 종목 조회를 받지 않을 때만 켜는 스위치다. 우리 주문은 원장에서 종목을 알므로 빠지지 않는다(8.3절) |
| L5 | 조회 가시성을 재는 탐침은 모의 환경에만 있다(P7) | `prod`의 시작값은 `None`(모름)이고, 그 뒤는 `execution.md`의 규칙이 정한다 |
| L6 | `kv broker/order_visibility`의 이름은 core의 `KV_*`가 아니라 `rest.py`의 상수다 | 읽고 쓰는 코드가 `OrderVisibility` 하나뿐이다. 다음 계약 개정 때 옮겨도 값은 그대로다 |

---

## 14. 다른 영역에 대한 가정

| id | 문서 · 패키지 | 기대하는 것 |
|---|---|---|
| A-O1 | ops.md · W1-03 | `obs.redact.Redactor`가 `register(*values: str \| None) -> None`, `redact_text(text: str) -> str`를 가진다(`http.SecretRedactor`를 만족). 조립 루트가 만든 한 인스턴스를 `build_*_broker(redactor=…)`에 넘긴다 |
| A-O2 | ops.md · W1-03 | `runtime.tasks.Supervisor`가 `spawn(name, factory, *, restart=True, essential=False) -> None`, `async stop(name, *, timeout_s) -> bool`을 가진다(`ws.TaskRunner`를 만족). `stop`은 태스크를 취소하고 끝나기를 기다린다 |
| A-O3 | ops.md · W4-01 | `build_broker_stack`이 `KIWOOM_BROKER_IMPL`로 `rest.build_kiwoom_broker` / `starterkit.adapter.build_kit_broker`를 골라 부르고(8.7절의 인자: `kv`·`events`·`broker_log`·`orders` 저장소, `tasks` = `Supervisor` 또는 같은 모양의 객체, `transport=overrides.http_transport`, `ws_connector=overrides.ws_connector`), 받은 `BrokerParts`를 **그대로** 돌려준다(옮겨 담지 않는다). `orders`(`OrderRepo`)는 기본값이 없는 인자라 `build_broker_stack`도 받아서 넘긴다(trader의 배선과 `doctor`의 배선 둘 다): `by_symbol`의 펼치기가 원장의 살아 있는 주문을 읽는다(8.3절). heartbeat는 `parts.health()`를, 재호가 주기 검사는 `settings.reprice_interval_problem(parts.order_interval_ms)`를 쓴다. `SIM`에서는 `SimTransport`·`MemWsConnector`를 넘긴다 |
| A-O4 | ops.md · W4-02, W3-07 | 시작 9단계와 `broker_warmup`이 `broker.ensure_session()`을 먼저 부른다(시작 훅이 여기서 돈다). 종료는 T7 `realtime.stop()` → T9 `broker.aclose()` 순서이고 T9 때 원장이 아직 열려 있다. `account_identity()`의 `NotSupported`와 대체 지문은 `AccountGuard`가 처리한다. 수준 B에서는 `ensure_session()`이 서버 증명까지 하므로(8.6절) 그 실패도 9단계의 실패다: 대사·주문 없이 `STARTUP_RETRY_S`마다 다시 해 본다 |
| A-O5 | ops.md · W3-07 | `TradingStateService`는 `broker.auth_failed`가 `fatal`이고 `latched`일 때만 `HALTED(broker_auth)`로 간다. `latched=False`(킷의 서버 불일치, 8.6절)는 알림뿐이다. system_guard가 `CallRunnerPort.clock_skew_s()`를 읽는다 |
| A-O6 | ops.md · W4-03 | `doctor`의 탐침은 프로필 락을 쥔 채(trader가 멈춘 상태) 돌고, `ProbeContext.stack`의 `broker`·`realtime`이 `build_*_broker`가 만든 객체 그대로다(`isinstance` 확인이 통한다). `PROBES`의 순서, `probe_id`, 제안 값, 캡처 호출은 9절을 따른다. `conformance_*` 저장과 `conformance.finished`는 실행 틀이 한다. `--kit`은 질문 **셋**을 출력하고 `KIT_AGENT`를 `load_object`로 본다(9.2절). `probe_never_run` 경고는 `latest_conformance(env)`가 없을 때와, 모의 환경에서 `await parts.visibility.get()`이 `None`일 때 낸다 — `--orders` 없이 돌린 `doctor`가 P7이 빠진 것을 가리지 않게 한다 |
| A-E1 | execution.md · W3-09 | `place_order`·`cancel_order`를 호출자 취소와 무관한 태스크에서 부른다. 결과·예외의 `call`/`call_log` 행에 `order_id`·`action_id`를 채워 주문 결과 트랜잭션에서 `BrokerLogRepo.add_call`로 쓴다 |
| A-E2 | execution.md · W3-09 | `place_order`에 `may_send`를 넘긴다: 동기, I/O 없음, 예외 없음. 답은 부른 순간의 거래 상태·종료 여부·시장 조건(세션 단계, 주문 창, 거래정지, VI 보류)이다(취소에는 없다). `BrokerNotSent.cause_kind`가 `"limiter_timeout"` → `OrderReason.LIMITER_TIMEOUT`, `NOT_SENT_GATE_CLOSED` → 막은 쪽에 따라 `KILL_BEFORE_SEND`·`SHUTDOWN_BEFORE_SEND`·`MARKET_BEFORE_SEND`이고, `cause_kind`가 이 두 값이면 다시 보내지 않는다. `isinstance(e, BrokerActionMismatch)` → 트립와이어 행. `isinstance(e, BrokerRateLimited)` → `UNKNOWN` + `OrderReason.RATE_LIMITED_REFUSAL`. 그 밖은 `classify_order_failure` |
| A-E3 | execution.md · W3-10 | 체결은 `OrderEvent.kind is FILL`인 이벤트의 누적 체결(`order_qty − remaining_qty`) 증가로만 기록한다(`OTHER`·`CANCEL_OR_MODIFY`에서 미체결이 0이 돼도 체결이 아니다). `exec_qty_hint`와 증가분의 비교(`crosscheck`), 불일치 시의 `wire_drift`·대사 요청은 소비자가 한다. `BrokerFill.exec_no`·`last_exec_at`은 `None`으로 온다 |
| A-E4 | execution.md · W3-10, W3-11 | "목록에 없음"을 부재의 증거로 칠지(아키텍처 7.2절 끝)는 실행 쪽이 정하고, 시작값은 `parts.visibility.get()`이다: `True` 보인다, `False` 안 보인다, `None` 모른다. 실행 쪽이 자기 관찰로 값을 바꾸면 `parts.visibility.put(…)`으로 같은 칸에 적는다(둘째 표시를 만들지 않는다) |
| A-P1 | W3-05(portfolio)를 다루는 문서 | `on_state_change(…, WsState.LIVE, …)`(또는 `broker.stream_state` → `LIVE`)를 받아 대사를 요청한다. `OpenOrdersSnapshot.server_time`은 마지막 응답의 `Date` 헤더이고 없으면 `None`이다. `OPEN_ORDERS_SHAPE=by_symbol`에서 `list_open_orders(None)`은 8.3절 "펼칠 종목"의 수만큼 호출한다(느리다) |
| A-M1 | marketdata.md · W3-04 | `Instrument.upper_limit`·`lower_limit`은 `None`으로 온다(marketdata가 `prev_close`와 `market/ticks.py`로 계산). `ViEvent.state`는 언제나 `UNKNOWN`이다(프레임 = 보류 신호). `SessionEvent.phase`는 참고 값이다 |
| A-M2 | marketdata.md · W3-04 | 분봉의 `start_at`은 응답의 시각 표지를 시작 시각으로 본 값이다. 일봉의 `start_at`은 KST 0시이고 오늘 봉은 언제나 `complete=False`다 |
| A-M3 | marketdata.md · W3-04 | `list_instruments`와 여러 종목의 봉 조회에는 기본 20초보다 긴 `deadline_at`을 직접 넘긴다(모의 환경은 페이지당 1.1초). WS `Quote`의 `prev_close`·`turnover_krw`는 `None`이다 |
| A-S1 | simulator.md · W2-06, W3-02 | 발급 엔드포인트가 `spec.SIM_CREDENTIALS`를 받아들인다. 응답의 `H_DATE` 헤더는 가상 시각(RFC 7231)이거나 없다. 응답 값은 `spec`의 이름과 `sim/wirefmt.py`의 형식으로 만든다 |
| A-S2 | simulator.md · W2-07, W3-03 | `SimTransport`는 `httpx.AsyncBaseTransport`이고 `aclose()`가 멱등이다(두 클라이언트가 함께 쓴다). `MemWsConnector`는 `WsConnector`다. WS 허브는 `WS_WATCHDOG_S`의 절반보다 자주 PING을 보낸다 |
| A-ST1 | storage.md · W1-02, W2-12, W2-14 | `BrokerLogRepo.add_calls`·`add_ws_frames`·`save_conformance`, `KvRepo.get`·`put`, `OrderRepo.live`(W2-12)가 `core.ports_repos`대로 동작한다. `kv`의 값은 `JsonPlain`(실수 없음)이다 |
| A-A1 | api.md | `kv broker/wire_switches` = `{스위치 이름: 값}`(33개), `kv broker/learned_limits` = 4.3절의 문서. api는 이 둘과 `BrokerLogRepo.latest_conformance`만 읽는다 |
| A-T1 | testing.md · W1-04, W1-06, W1-10 | `testkit.virtual.virtual`, `VirtualClock`(`advance`), `testkit.dates.kst`·`D0`, `testkit.ids.SeqRng`, `testkit.fakes.PortSpy`·`FakeWsConnector`(`connections`, `fail_next`)·`FakeWsConnection`(`sent`, `push`, `drop`), `testkit.guards.CANARY`, 픽스처 `log_records`·`make_settings`, 빌더 `an_order_request`·`a_cancel_request` |
| A-T2 | testing.md · W1-04 | 가상 루프에서 `httpx.AsyncClient(transport=httpx.MockTransport(…))`가 실제 타이머·소켓 없이 돈다. `loop.run_in_executor`는 추적되며 허용된다(동기 킷 경로) |
| A-T3 | testing.md · W0-06 | `test_wire_names.py`는 문자열 리터럴 **전체 값**이 `ALL_WIRE_NAMES`에 있을 때만 위반으로 보고, `tests/unit/broker/**`를 검사 대상에서 뺀다. `test_architecture.py`는 `broker` 안에서 `resilience → kiwoom·starterkit`만 금지한다. `scripts/check.sh broker`와 `scripts/check.sh --own <경로>…`가 있다 |

다른 문서가 이 문서에 건 가정이 채워지는 곳: `ops.md` A-BRK-1 → 8.7절 `health()` · A-BRK-2 → 5.1·5.3절(`redactor.register`, `call_log_row`) · A-BRK-3 → 3.2절 `SENSITIVE_KEYS` · A-BRK-4 → 8.3·8.5절 · A-BRK-5 → 9절. `execution.md` B-1~B-7 → 8.3절(B-2의 "판정을 끄는 스위치"는 두지 않는다 — 낱말이 없는 문구로는 발화하지 않는다), 6.3절 `parse_fills`·`parse_open_orders`, 7.2절. `agent.md` A-OPS-5 → 8.5절 `load_object`. `api.md` A-BR-01·02 → 3.4절 `wire_switch_values`, 5.1절. `testing.md` B-1 → 3.8절.

---

## 15. 열린 질문 (needs the official spec)

공식 명세를 읽지 못해 가정으로 둔 것들이다. 전부 닫힌 쪽 기본값과 탐침이 있다. 값이 확인되면 `spec.py`만 고친다.

| id | 질문 | 지금의 가정 | 확인 |
|---|---|---|---|
| Q1 | 발급 요청에 `H_API_ID`가 필요한가, 발급 응답에 봉투가 있는가 | 불필요 / 없어도 됨 | P1 |
| Q2 | 만료 시각의 시간대, 새 발급이 이전 토큰을 무효화하는가 | KST / 무관하게 동작 | P1, P2 |
| Q3 | 연속 조회 헤더의 정확한 동작(첫 요청, 마지막 쪽, 빈 쪽) | 3.2절·8.2절 | P5 |
| Q4 | 분봉의 시각 표지가 시작인가 끝인가 | 시작(틀리면 봉이 1분 밀린다. `complete` 판정은 보수적) | 캡처 대조 |
| Q5 | `API_FILLS_TODAY`의 행이 체결 건별인가 주문별 누적인가, 행에 미체결·주문 수량이 오는가 | 건별(주문번호로 합산). 합이 주문 수량을 넘으면 닫힌 실패 | P7 |
| Q6 | `RT_VI` 프레임에서 발동과 해제를 구분하는 표시 | 모름 → 언제나 `UNKNOWN` | P10.vi |
| Q7 | WS PING의 주기 | 60초보다 짧다(아니면 워치독이 스스로 늘어난다) | P10.ping |
| Q8 | 취소가 확인될 때 원주문 프레임의 체결번호·미체결·상태 문구 | 7.2절의 `kind` 규칙 ③으로 방어 | P7.ws_events |
| Q9 | `API_OPEN_ORDERS` 행의 체결량 필드가 누적인가 | 쓰지 않는다(주문 수량 − 미체결) | P7 |
| Q10 | 과부하 코드(`BUSY_CODES`)의 뜻과 주문에서의 처리 | 조회는 유량처럼 2초 대기, 주문은 `UNKNOWN` | P6 |
| Q11 | `API_ACCOUNT_ID`가 모의 환경에서 되는가, 응답 키 | 된다 / 3.3절 | P3 |
| Q12 | `API_ORDER_HISTORY`의 목록 키와 0 채움 | 3.3절(목록 키는 `row_marker`로 대체 탐색) | P7.order_history |
| Q13 | 체결 틱의 누적 거래대금 단위 | 모름 → `turnover_krw=None` | — |
| Q14 | 같은 토큰의 둘째 WS 세션이 어떻게 처리되는가 | 한 세션만(`SystemFrame` = 중복 의심) | P10.duplicate_session |
| Q15 | 결과가 0건일 때 어떻게 오는가(빈 배열, 목록 키 없음, 0이 아닌 `return_code`와 문구) | 빈 배열이 온다. 나머지 둘이면 조회 실패다(닫힌 실패 — 빈 계좌에서는 대사가 돌지 않는다). 스위치가 없으므로 캡처를 보고 `codec.rows_of`나 `errors_map.py`를 고친다 | P4(보유·미체결이 0건인 새 계좌에서 바로 드러난다) |
| Q16 | 다른 서버(모의·실전)의 토큰을 거부하는가, 어떤 코드로 | 거부하고 코드는 3.6절의 재인증·치명 집합 안이다 | P3.kit_server(수준 B) |

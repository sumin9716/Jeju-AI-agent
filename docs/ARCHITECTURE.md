# 키움 자동투자 에이전트 — 구속력 있는 아키텍처 (ARCHITECTURE)

- 문서 상태: **확정(binding)**. 구현자는 이 문서와 `docs/design/*.md` 상세 문서만 읽고 구현한다. 제안서 6종과 심사 3종은 읽지 않는다.
- 기준일: 2026-12-22 (KST). 대상 저장소: `/home/user/Jeju-AI-agent` (패키지 `kiwoom_agent`, src 레이아웃).
- 계약 버전: `CONTRACT_VERSION = "1.2.0"` (`src/kiwoom_agent/core/about.py`). 이 문서와 `core/` 코드가 어긋나면 **필드 목록·시그니처는 `core/` 코드가, 설계 결정은 이 문서가** 우선한다.
- 표기: 산문은 한국어, 식별자·경로·테이블/컬럼명·enum 값은 영어. 시각은 별도 표기가 없으면 KST. `O` = 그날 장 시작, `CE` = 접속매매 종료(continuous end), `C` = 장 종료.
- 사실 등급: 키움 관련 사실은 전부 **잠정**이다(공식 명세를 읽지 못했다, 2.3절). 이 문서에서 "잠정"이라고 쓴 값은 반드시 설정 스위치를 가진다(부록 B).

---

## 1. 목적, 범위, 용어

### 1.1 목적

키움증권 REST API와 WebSocket 위에서 동작하는 **자동투자 에이전트**를 한 대의 클라우드 VM에서 운영한다. 시스템은 다음 네 가지를 동시에 만족해야 한다.

1. **주문 안전**: 중복 주문, 의도하지 않은 방향의 주문, 추적되지 않는 주문이 구조적으로 불가능해야 한다. 애매한 결과는 재전송하지 않고 `UNKNOWN`으로 기록한 뒤 조회로 해소한다.
2. **스펙 불확실성 격리**: 키움 필드명·코드·한도는 한 모듈(`broker/kiwoom/spec.py`)에만 있고, 틀렸을 때 고치는 범위가 그 모듈과 설정값으로 한정된다.
3. **발표 가능한 기록**: 모든 판단의 입력·출력·근거·리스크 판정·주문·체결이 SQLite 원장에 남고, `kiwoom-agent export` 한 번으로 설계서·발표 자료용 Markdown과 CSV가 나온다.
4. **자격 증명 없이 끝까지 동작**: 내장 시뮬레이터(`KIWOOM_ENV=sim`)와 규칙 모델(`LLM_MODE=rules`)만으로 하루 거래일 전체가 약 1분 안에 처음부터 끝까지 돈다. 이것이 완료 정의이자 시연이다.

### 1.2 범위

| 구분 | v1에 포함 | v1에서 제외(18.3절에 사유) |
|---|---|---|
| 시장 | KRX 정규장 접속매매 구간(09:00~15:20, 특수일은 캘린더 기준)의 국내 주식·ETF 현금 매수/매도 | NXT, SOR, 시간외, 동시호가 주문, 신용·미수, 파생, 해외 |
| 주문 유형 | 지정가(`trde_tp="0"`), 매도에 한해 시장가(`"3"`) | 정정주문(kt10002), 조건부·IOC·FOK·중간가, 시장가 매수 |
| 에이전트 | 장중 `cycle` 그래프 1종(LLM 1회 호출), 규칙 모델, 수동 승인 | 장전 계획 그래프, 반성(reflection)·교훈(lessons), 다중 에이전트 |
| 브로커 | 자체 `KiwoomBroker`, 스타터킷 어댑터 이음매(`StarterKitBroker`), 시뮬레이터 | `PaperBroker`(체결 모사는 시뮬레이터가 담당) |
| 운영 | APScheduler 일정, Telegram 알림·명령·승인, 운영 대시보드 10개 화면, `doctor`, `export`, 백업 | 리버스 프록시 프로필, 메트릭 스택, 다중 사용자·권한, 원격 로그 수집 |
| 토폴로지 | VM 1대, Docker Compose, 프로세스 2개(`trader`, `api`) + 일회성 `migrate` | 다중 VM, 다중 계좌, 고가용성 |

### 1.3 용어

| 용어 | 뜻 |
|---|---|
| 프로필(profile) | `"<KIWOOM_ENV>-<TRADING_MODE>"` 문자열(예: `mock-live`). 원장 디렉터리·쿠키 이름·토큰 캐시를 가른다. |
| 원장(ledger) | `${DATA_DIR}/${PROFILE}/ledger.sqlite3`. 거래·판단·운영 기록의 유일한 진실. |
| 체크포인트 파일 | `${DATA_DIR}/${PROFILE}/checkpoints.sqlite3`. LangGraph 전용. 원장과 파일·연결·PRAGMA가 분리된다. |
| 의도(intent, `OrderIntent`) | "무엇을 왜 사고팔려는가". 리스크 판정·승인·예약의 단위. 주문보다 먼저 존재한다. |
| 주문(order) | 브로커로 보내는 한 번의 주문 시도. 한 의도가 재호가(re-price)로 여러 주문(`seq` 1, 2, …)을 가질 수 있다. |
| 선기록(write-ahead) | HTTP 전송 전에 원장에 내구성 있게 커밋하는 것. 주문은 두 번 선기록한다(7.1절). |
| `UNKNOWN` | 주문 POST 결과가 애매한 상태(전송 후 타임아웃 등). 재전송 금지, 조회로 해소. |
| 대사(reconcile) | 브로커 조회 결과(현금·보유·미체결·체결)와 원장을 비교해 치유·차단·기록하는 절차. |
| 사이클(cycle) | 장중 N분마다 도는 판단 한 회. `run_id` 하나, LangGraph 스레드 하나. |
| 슬롯(slot) | (a) 일정상의 실행 시각 키(`HHMM`), (b) LLM에 보여 주는 후보 식별자(`C01`…, `H01`…). 문맥으로 구분하며, (b)는 항상 "후보 슬롯"이라 쓴다. |
| 스냅샷(context snapshot) | 한 사이클에서 모델에 보여 준 입력 전체. 원장에 저장된다. |
| 보호 청산(protective exit) | 손절·익절·추적손절·시간손절에 의한, LLM 없이 코드가 내는 매도. |
| TR / api-id | 키움 REST의 호출 단위(`ka10001` 등). 한도·재시도·로그의 키. |
| 포트(port) | `core/`에 정의된 `Protocol`. 영역 간 호출은 포트로만 한다. |
| 조립 루트(composition root) | 구체 클래스를 여러 영역에서 가져와 엮는 유일한 두 곳: `app/trader.py`, `app/api_main.py`. |
| 카나리(canary) | 실제 왕복 거래 1회가 대사로 확인되기 전까지 주문을 1주로 제한하는 초기 보호 단계. |

---

## 2. 요구사항과 제약

### 2.1 소유자 요구사항 (고정)

| # | 요구사항 | 이 설계의 대응 |
|---|---|---|
| R1 | Python 3.13 asyncio + Docker, 클라우드 VM 1대 | 단일 이벤트 루프 프로세스 2개, Compose 한 파일(15절) |
| R2 | 키움 연동: 스타터킷의 인증·시세·주문 골격 위에 rate limiter와 retry 계층을 얹고 WebSocket으로 시장을 본다. 킷이 아직 없으므로 같은 포트 뒤에 자체 얇은 클라이언트를 두고 어댑터 이음매를 유지 | `BrokerPort` + `CallRunner`(limiter·retry·breaker)가 구현체와 무관하게 감싼다. `KiwoomBroker`(기본), `StarterKitBroker`(이음매), `KiwoomRealtime` (6.3, 6.6절) |
| R3 | 에이전트: 스타터킷 템플릿 우선, 직접 작성 시 LangGraph(체크포인트로 중단·재개) + Pydantic 구조화 출력 | `DecisionModel` 포트(킷 템플릿을 감싸는 `kit` 제공자 포함), LangGraph `cycle` 그래프, 승인 대기 `interrupt`와 재시작 후 재개(11절) |
| R4 | 기록: SQLite에 주문·체결·판단 근거 저장(설계서·발표 재사용), 매 사이클 보유·현금을 API와 대사 | 원장 50개 테이블(9절), 사이클마다 전체 대사 한 번(`ensure_fresh(0)`, 7.3·7.4절), `export` |
| R5 | 운영: APScheduler 장전/장중/마감 루프, Telegram 알림, 풀스택 운영 대시보드 | 일정표(12절), outbox 기반 Telegram(6.4절), FastAPI + React SPA(13절) |

### 2.2 해커톤 환경

- 첫 사용처는 키움 AI 트레이딩 에이전트 해커톤일 가능성이 높다: **모의투자 전용**, 제안서 마감 2027-01-22, 본선 24시간(2027-02-13~14, 토·일 — KRX 휴장일), 스타터킷과 LLM 크레딧은 당일 지급(내용·제공자 미상), 설계 문서가 심사 대상.
- 따라서: (1) 코어는 킷에 의존하지 않는다. (2) LLM 제공자는 설정으로 교체한다(`LLM_PROVIDER`). (3) 판단 기록은 발표 품질이어야 한다. (4) 본선 당일 시장이 닫혀 있으므로 **시연은 시뮬레이터의 가상 시계 하루**가 기본이고, 모의 서버는 가능한 범위에서만 쓴다(주말 모의 주문은 `[2000](RC4058:모의투자 장종료)`로 거부된다고 알려져 있다 — 잠정).
- 당일 첫 한 시간에 할 일은 6.6절의 킷 판정 절차(`kiwoom-agent doctor --kit`)로 고정한다.

### 2.3 키움 스펙의 불확실성과 "한 모듈 규칙"

- 이 세션은 공식 명세를 읽지 못했고(공식 저장소 접근 거부, 공식 호스트는 네트워크 밖), 키움 엔드포인트로 요청을 보낸 적도 없다. `docs/research/KIWOOM_SPEC.md`는 검색 요약과 기억으로 재구성한 것이다. **모든 필드명·코드·한도는 잠정**이다.
- 여기서 다음 규칙이 나오며, 아키텍처 테스트가 강제한다.

| 규칙 | 내용 | 강제 수단 |
|---|---|---|
| W-1 한 모듈 규칙 | 키움 와이어 이름(api-id, 경로, 헤더, JSON 키, FID, 코드 값)은 `broker/kiwoom/spec.py`에만 문자열 리터럴로 존재한다. `broker/kiwoom/` 안의 다른 파일은 `spec`의 상수를 참조한다. 그 밖의 모든 패키지(리스크·실행·에이전트·API·프런트엔드 포함)는 `core` 모델만 안다. | `tests/unit/guards/test_wire_names.py`: `spec.ALL_WIRE_NAMES`와 정규식 `\bk[at]\d{5}\b`, `\bau1000\d\b`를 `broker/kiwoom/`, `sim/` 밖에서 검색해 0건이어야 한다. 프런트엔드는 `web/src/test/architecture.test.ts`가 같은 검사를 한다. |
| W-2 스위치 규칙 | 충돌 기록(KIWOOM_SPEC 8.3)의 모든 행은 실제 설정(`KIWOOM_WIRE_*`)이 되고, **부록 B 한 표**에만 나열된다. | `doctor`가 스위치별 탐침 결과를 표로 출력 |
| W-3 닫힌 실패 | 계좌 TR의 필수 키 누락 → `WireContractError` → 그 대사는 통째로 버리고 신규 진입 차단. 주문 응답에서 `return_code == 0`인데 주문번호가 없으면 `BrokerAmbiguous`. 모르는 키·코드·enum 값은 원문을 기록하고 예외를 내지 않는다(`wire_drift` 이벤트, api-id당 시간당 1회, 이름만). | `broker/kiwoom/tr_*.py` 파서 계약 테스트 |
| W-4 시뮬레이터 독립 | `sim/`은 이름은 `spec.py`에서 읽되 **값 포맷은 자기 파일(`sim/wirefmt.py`)** 로 만든다. 클라이언트 코덱을 재사용하지 않는다(거울 테스트 방지). | import 규칙(4.3절) |
| W-5 화이트리스트 | 주문 api-id는 매수·매도·취소 3종만, `trde_tp ∈ {"0","3"}`, 거래소 `KRX`만. 스타터킷 경유 주문에도 같은 화이트리스트가 `CallRunner` 앞에서 적용된다. | `broker/resilience/runner.py`의 주문 차선(lane) 사전 검사 |

### 2.4 고정 라이브러리 버전

`pyproject.toml`의 범위는 아래 설치본에 맞춰져 있다. `uv.lock`은 아직 없으며 W0-06 패키지가 만든다(부록 A). 목록에 없는 패키지는 import하지 않는다.

| 영역 | 패키지 | 버전 | 반드시 지킬 점(연구 노트 INDEX의 구속 조항 요약) |
|---|---|---|---|
| 런타임 | Python | 3.13.18 | 런타임 이미지 `python:3.13-slim`의 SQLite는 **3.46.1** → SQL은 3.46 이하 문법만. 저장소 테스트는 런타임 이미지 안에서도 돈다. |
| HTTP | httpx | 0.29.0 | 타임아웃 4종 + 전체 기한, `AsyncHTTPTransport`에 설정, 조회·주문 클라이언트 분리(주문은 keep-alive 없음), `trust_env=False`, 로거 WARNING, `httpx.TransportError` 포착 |
| WebSocket | websockets | 17.4 | `websockets.asyncio.client`, `proxy=None`, `ping_interval=None`, 자체 백오프, reader 태스크 1개 |
| 모델 | pydantic / pydantic-settings | 2.14.4 / 2.16.4 | `extra="ignore"`(설정), `hide_input_in_errors=True`, `env_ignore_empty=True`, `Annotated[list[str], NoDecode]` |
| 저장 | aiosqlite | 0.22.1 | `isolation_level=None` + `BEGIN IMMEDIATE`, 쓰기 연결 1개 + `asyncio.Lock`, 읽기 연결 1개, 롤백은 `asyncio.shield` |
| 그래프 | langgraph / langgraph-checkpoint-sqlite | 1.3.5 / 3.2.0 | 노드는 at-least-once, `durability="sync"`, `recursion_limit` 명시, 상태는 JSON-plain `TypedDict`, 기본 `RetryPolicy` 금지, `interrupt()` 앞에 부작용 금지, `Command(resume=None)`·`Command(resume={})` 금지, 정리는 `adelete_thread`만 |
| LLM | anthropic | 2.24.0 | `messages.create()` + `output_config.format`(`anthropic.transform_schema`), `messages.parse()` 금지, `max_retries=0`, `asyncio.timeout` 대신 `clock.wait_for`, temperature/top_p/top_k/prefill/thinking budget 금지 |
| 일정 | apscheduler | 3.11.4 | 스케줄러와 **모든 트리거**에 `timezone=KST`, 명시적 `job_defaults`, 과거 `DateTrigger` 등록 금지, 종료는 `pause()` → 진행 중 작업 대기 → `shutdown(wait=False)` → `sleep(0)` |
| API | fastapi / starlette / uvicorn | 0.168.4 / 1.11.2 / 0.58.0 | 내장 `fastapi.sse.EventSourceResponse`, 모든 라우트에 `operation_id`, `log_config=None`, `lifespan="on"`, 신호 처리는 우리가 소유 |
| 개발 | pytest / pytest-asyncio / pytest-timeout / ruff / mypy | 9.2.0 / 1.5.0 / 2.4.0 / 0.17.8 / 2.5.0 | `asyncio_mode=auto`, `--import-mode=importlib`, mypy strict(src), `coverage`는 dev 의존성으로 추가 요청 |
| 프런트엔드 | vite / typescript / react / react-router / @tanstack/react-query / openapi-fetch / lightweight-charts / recharts / tailwindcss / vitest | 8.4.5 / ~7.1.2 / 19.3.1 / 7.18.8 / 5.108.9 / 0.17.0 / 5.4.0 / 3.11.3 / 4.3.5 / 5.1.2 | 타입 생성 도구(openapi-typescript 7.13.0 + typescript 5.9.3)는 `web/tools/openapi-gen/`에 격리, `enum`·parameter property 금지, 새 의존성 금지 |
| 도구 | Node / uv / Docker / Compose | 22.24.0 / 0.11.32 / 29.10.1 / 5.8.1 | `uv sync --locked`, `npm ci`, exec 형식 command, `init: true` |

설치되어 있지 않아 **쓰지 않는** 것: h2, itsdangerous, python-multipart, jinja2, orjson, sse-starlette, pyjwt, bcrypt, sqlalchemy, respx, pytest-httpx, python-telegram-bot, aiogram, aiohttp, aiolimiter, pandas, numpy, exchange-calendars, holidays, langchain, hypothesis.

### 2.5 그 밖의 제약

| 제약 | 내용 |
|---|---|
| 크기 | 작업 패키지 74개(계약 웨이브 6개 + 구현 웨이브 68개), 6개 웨이브(부록 A). 패키지 하나는 한 사람이 한 번에 만들고 테스트할 크기다: 로직 중심은 프로덕션 코드 700줄 안팎, 선언적·기계적 패키지는 1,000줄 안팎까지(추정치, 분할 지점은 부록 A). 구현 패키지 68개는 예산(50~70개) 안이고, 설계 단계가 쓰는 계약 웨이브 6개를 합치면 74개다. 예산에 맞추려고 범위를 잘랐고(18.3절), 68개 가운데 34개는 900줄 이상으로 추정되어 파일 경계의 분할 지점을 미리 정했으며, 그래도 넘치면 자를 순서(삭감 대기 목록)를 정해 두었다. |
| 네트워크 | 테스트·시뮬레이터는 루프백만 쓴다. 실제 브로커·LLM·Telegram을 부르는 테스트는 없다. |
| 비밀 | 앱 키·시크릿·토큰·Telegram 토큰·대시보드 비밀번호·LLM 키는 로그·이벤트·DB·API 응답·오류 메시지에 절대 나타나지 않는다. `.env`는 커밋하지 않는다. |
| 시간 | 벽시계를 직접 읽는 코드는 허용 목록(5.1절) 밖에 없다. |
| 날짜 의존 작업 | 2027년 캘린더·세율 행 확정(2027-01-04 전), 열린 장에서의 모의 탐침(2027-02-12 이전)은 소유자 작업이다(19.3절). |

---

## 3. 시스템 개요

### 3.1 프로세스 토폴로지

```mermaid
flowchart LR
  OP((운영자))
  subgraph VM["클라우드 VM 1대 · Docker Compose"]
    subgraph TR["trader 컨테이너 — 프로필당 정확히 1개, 수신 포트 없음"]
      SCH["Scheduler<br/>(APScheduler 또는 ClockJobRunner)"]
      AG["Agent cycle<br/>(LangGraph)"]
      STP["ProtectiveStops"]
      INT["IntentService<br/>(RiskManager 게이트·사이징)"]
      OM["OrderManager<br/>Resolver · Fills"]
      REC["Reconciler<br/>AccountPoller"]
      MD["MarketDataService"]
      RT["KiwoomRealtime<br/>(WS 1세션)"]
      BR["BrokerPort + CallRunner<br/>(limiter · retry · breaker)"]
      CTL["CommandDispatcher<br/>TradingStateService"]
      TG["Telegram poller · outbox"]
    end
    subgraph AP["api 컨테이너 — 127.0.0.1:8000, 외부 송신 없음"]
      API["FastAPI · SSE tailer · SPA 정적 파일"]
    end
    DB[("ledger.sqlite3<br/>(WAL)")]
    CK[("checkpoints.sqlite3")]
    STV[("state 볼륨<br/>토큰 캐시")]
  end
  KW[("Kiwoom REST")]
  KWS[("Kiwoom WebSocket")]
  LLM[("LLM 제공자")]
  TGS[("Telegram Bot API")]

  SCH --> AG
  AG --> INT
  STP --> INT
  INT --> OM
  OM --> BR
  REC --> BR
  MD --> STP
  MD --> AG
  RT --> MD
  RT --> OM
  BR -->|HTTPS| KW
  RT -->|WSS| KWS
  AG -->|HTTPS| LLM
  TG -->|HTTPS long-poll| TGS
  TR -->|"거래 상태 전부 쓰기"| DB
  AP -->|"commands · audit_log · auth_sessions · 자기 heartbeats 행만 쓰기, 나머지 읽기"| DB
  AG --- CK
  BR --- STV
  OP -->|"브라우저"| API
  OP -->|"Telegram"| TGS
```

- `trader`는 **거래 상태의 유일한 작성자**다. 토큰, limiter, WebSocket 세션(토큰당 1개)을 혼자 소유한다. 같은 프로필의 두 번째 `trader`는 `trader.lock`의 `flock` 실패로 종료 코드 75를 내고 끝난다.
- `api`는 브로커·LLM·Telegram 비밀을 갖지 않고 `state` 볼륨도 마운트하지 않는다. `kiwoom_agent.broker`, `langgraph`, `anthropic`, `apscheduler`를 import하지 않는다(아키텍처 테스트).
- 두 프로세스 사이의 통로는 **원장 하나**뿐이다: `api → trader`는 `commands` 테이블, `trader → api`는 `events`·`heartbeats`·`quotes_latest`와 읽기 조회.
- `kiwoom-agent dev`는 두 조립 루트를 한 이벤트 루프에 올리는 개발자 모드다. 각자 자기 `Database` 객체를 가지며 통로는 똑같이 원장이다(같은 코드 경로를 탄다).

### 3.2 데이터 흐름

1. **시세**: `KiwoomRealtime`이 WS 프레임을 파싱해 `MarketDataService`의 캐시(최신가·호가·1분봉·종목 상태)를 갱신한다. REST는 백필과 신선도 보충(`ensure_quote`)에만 쓴다. 최신가는 1초마다 `quotes_latest`에 한 트랜잭션으로 저장되어 대시보드로 간다.
2. **판단**: 일정이 사이클을 깨운다 → 대사(`ensure_fresh`) → 게이트 → 스냅샷 저장 → 그래프: `DecisionModel` 1회 호출 → 검증(`DecisionValidator`) → `IntentSink.propose`.
3. **의도 → 주문**: `IntentService`가 한 트랜잭션 안에서 의도 삽입·리스크 판정·사이징·현금 예약·승인 요청 행 생성을 끝낸다. `APPROVED` 의도만 `OrderManager.submit`이 가져간다(CAS). 주문은 두 번 선기록된 뒤 전송된다.
4. **체결**: WS 주문체결 프레임과 REST 체결 조회가 같은 누적 수량 식별자로 합쳐진다(중복 불가). 체결은 포지션 원장·현금 추정·보호 계획을 갱신한다.
5. **대사**: `Reconciler`가 브로커의 현금·보유·미체결·체결을 원장과 비교한다. 브로커가 진실이다. 차이는 기록·치유·차단된다.
6. **운영**: 모든 상태 변화는 같은 트랜잭션에서 `events`에 한 줄을 남긴다. `api`가 `events`를 따라가며 SSE로 내보내고, Telegram 알림은 같은 트랜잭션에서 outbox(`notifications`)에 들어간다.
7. **명령**: 대시보드·Telegram·CLI의 운영자 조작은 `commands` 행이 되고, `trader`의 `CommandDispatcher`만 실행한다.

### 3.3 모드와 안전 인터록

| 설정 | 값 | 의미 |
|---|---|---|
| `KIWOOM_ENV` | `sim` \| `mock` \| `prod` (별칭 `KIWOOM_MODE=demo→mock, real→prod`) | 어떤 브로커에 붙는가. `sim`은 내장 시뮬레이터(프로세스 내 전송). |
| `TRADING_MODE` | `live` \| `paper` | `paper`는 **아무것도 전송하지 않는다**: 리스크 판정까지 기록하고 의도를 `SHADOWED`로 끝낸다. |
| `LLM_MODE` | `llm` \| `rules` \| `off` (별칭 `claude→llm`) | `rules`는 결정적 규칙 모델. `off`는 사이클을 돌리지 않는다(보호 청산은 계속). 기본 `rules`. |
| `APPROVAL_MODE` | `auto` \| `manual` \| `manual_above` | 진입 주문의 사람 승인 여부. 위험을 줄이는 주문은 승인을 기다리지 않는다. |

인터록(모두 시작 시 또는 주문 경로에서 코드로 강제):

| # | 인터록 | 동작 |
|---|---|---|
| I-1 | 실거래 관문 | `prod` + `live`는 `LIVE_TRADING_ACK=I-UNDERSTAND-REAL-MONEY`가 없으면 시작 거부(종료 코드 78). 이 관문은 `KIWOOM_ENV`의 말을 믿으므로, 수준 B(6.6절)에서는 I-2의 서버 증명이 함께 있어야 성립한다. |
| I-2 | 환경·호스트·키 일치 | `KIWOOM_ENV`가 호스트 기본값과 키 쌍(`KIWOOM_MOCK_*` / `KIWOOM_PROD_*`)을 결정한다. `KIWOOM_REST_BASE_URL`·`KIWOOM_WS_URL`을 덮어쓸 때 호스트명이 환경과 맞지 않으면 시작 거부. `core/settings.py`는 와이어 값을 모르므로(W-1) 이름에 기대지 않는 규칙으로 판정한다: 평문 연결은 루프백만, `sim`은 루프백만, `mock`의 호스트명에는 `mock`이 있어야 하고 `prod`의 호스트명에는 없어야 한다. 수준 B(6.6절)에서는 서버와 키를 **킷이** 고르므로 이 규칙만으로는 부족하다: 킷 토큰의 계좌가 `KIWOOM_ENV` 서버의 것임을 증명하기 전에는 대사도 주문도 하지 않는다(서버 증명, 6.6절). 킷은 `sim`과 함께 쓸 수 없다(시작 거부). |
| I-3 | 프로필 격리 | 원장·체크포인트·토큰 캐시·쿠키 이름이 프로필별로 다르다. 원장의 `kv meta/profile`이 실행 프로필과 다르면 시작 거부. |
| I-4 | 계좌 지문 고정 | 첫 인증 때 계좌번호의 해시를 `kv meta/account`에 고정한다(`KIWOOM_ACCOUNT_NO`가 있으면 고정하기 전에 그것과 대조한다). 불일치 → `KILLED`(`account_mismatch`). 지문을 얻지 못해도 시작할 수는 있지만(7.7.1절 9단계), 수준 B에서는 그때도 I-2의 서버 증명이 먼저다. |
| I-5 | 단일 trader | `flock`. 토큰·WS 세션의 소유자는 하나. |
| I-6 | 초기 상태 | `mock`/`prod`의 새 원장은 `PAUSED`로 시작한다(`TRADING_INITIAL_STATE`). 운영자가 `trading.resume`을 해야 진입한다. `sim`은 `RUNNING`. |
| I-7 | 카나리 | `RISK_CANARY_MODE=auto`: `mock`은 대사로 확인된 왕복 1회 전까지 주문 1주·포지션 1개·하루 진입 주문 4건. `prod`는 명시적으로 끌 때까지 유지. `sim`은 꺼짐. |
| I-8 | 주문 화이트리스트 | W-5. 정정 주문은 코드 경로가 없다. 취소 수량의 "전량" 리터럴은 상수로만 보낸다(계산된 0 거부). |
| I-9 | 방향 트립와이어 | 주문 응답 문구가 **다른 동작**을 명시하면(매수 요청에 매도 접수 등) 즉시 `order_path_fault` → 진입·청산·취소 모두 차단. |
| I-10 | 충돌 루프 안전 모드 | 300초 안에 5번 시작하면 키움에 접속하지 않고 `HALTED`(`crash_loop`)로 뜬다. |
| I-11 | 모드 배너 | 프로필·거래 상태가 대시보드 헤더와 모든 Telegram 시작 메시지에 표시된다. 변경 요청은 `expect.profile`이 서버 프로필과 같아야 한다(13.3절). |

### 3.4 거래 상태 기계(개요)

상태는 `trading_state` 테이블 한 행에 내구성 있게 저장된다. 전이표는 8.3절, 여기서는 허용 행렬만 정한다. 이 행렬은 `core/transitions.py`의 데이터(`TRADING_PERMISSIONS`)이며 리스크 게이트·`OrderManager`·API(`allowed_actions`)가 같은 표를 읽는다.

```mermaid
stateDiagram-v2
  [*] --> PAUSED: 새 원장 (mock, prod)
  [*] --> RUNNING: 새 원장 (sim)
  RUNNING --> PAUSED: trading.pause / 개장 미확인
  PAUSED --> RUNNING: trading.resume / 개장 확인
  RUNNING --> HALTED: halt(reason)
  PAUSED --> HALTED: halt(reason)
  HALTED --> PAUSED: trading.reset
  HALTED --> RUNNING: 자동 해제 (직전 상태가 RUNNING)
  RUNNING --> KILLED: trading.kill / account_mismatch
  PAUSED --> KILLED: trading.kill / account_mismatch
  HALTED --> KILLED: trading.kill / account_mismatch
  KILLED --> PAUSED: trading.reset
```

| 상태 | 진입(ENTRY) | 재량 청산(EXIT_DISCRETIONARY) | 보호 청산(EXIT_PROTECTIVE) | 수동·마감 청산(EXIT_MANUAL, EXIT_EOD) | 취소 | 사이클 |
|---|---|---|---|---|---|---|
| `RUNNING` | 허용 | 허용 | 허용 | 허용 | 허용 | 실행 |
| `PAUSED` | 차단 | 허용 | 허용 | 허용 | 허용 | 보유 종목이 있을 때만 관리 전용(`entries_allowed=false`) |
| `HALTED` | 차단 | 허용 | 허용 | 허용 | 허용 | `PAUSED`와 같음 |
| `KILLED` | 차단 | 차단 | 차단 | 차단 | 허용 | 건너뜀 |

사유(reason)별 추가 차단(상태 위에 덧씌운다):

| 사유 | 걸리는 상태 | 추가로 막는 것 | 자동 해제 |
|---|---|---|---|
| `execution_fault` | `HALTED` | 모든 청산(취소는 허용) | 없음(`trading.reset`) |
| `order_path_fault` | `HALTED` | 모든 청산 + 취소 | 없음(`trading.reset`) |
| `broker_auth` | `HALTED` | 모든 전송(토큰 발급 중단 래치) | 없음 |
| `ledger_fault` | `HALTED` | 모든 전송(선기록 불가 → 주문 불가) | 없음 |
| `daily_loss`, `consecutive_losses` | `HALTED` | — | 사유 집합이 이 둘뿐이면 다음 거래일 `pre_market`에서 직전 상태로 복귀 |
| `drawdown`, `reconcile_mismatch`, `crash_loop` | `HALTED` | — | 없음 |
| `calendar_missing` | `HALTED` | — | 캘린더 행이 생기면 해제 |
| `market_not_open` | `PAUSED` | — | 개장이 확인되면 직전 상태로 복귀 |
| `operator`, `startup`, `fresh_ledger` | `PAUSED` | — | 없음(`trading.resume`) |
| `operator_kill`, `account_mismatch` | `KILLED` | — | 없음(`trading.reset` 후 `trading.resume`) |

### 3.5 어느 프로세스에서 무엇이 도는가

| 구성요소 | trader | api | migrate | CLI 도구 |
|---|---|---|---|---|
| 스키마 생성·마이그레이션·시드 | — | — | 유일 | `restore` 시 재실행 |
| 토큰 관리, REST 호출, WebSocket | 유일 | — | — | `doctor`(trader가 멈춰 있을 때만, 같은 `flock`) |
| 일정, 에이전트 그래프, LLM 호출 | 유일 | — | — | — |
| 리스크, 의도, 주문, 체결, 대사, 보호 청산 | 유일 | — | — | — |
| 명령 실행(`commands` 소비) | 유일 | — | — | — |
| 명령 생성(`commands` 삽입) | Telegram poller(`source=telegram`), 시스템 | 대시보드(`source=dashboard`) | — | `source=cli` |
| Telegram 송신·수신 | 유일 | — | — | — |
| HTTP API, SSE, SPA 서빙, 로그인 세션 | — | 유일 | — | — |
| 승인 판정(CAS) | 유일(명령 `approval.decide` 처리) | 요청 전달만 | — | — |
| 백업·보존 정리 | `maintenance_daily` 작업 | — | 마이그레이션 직전 백업 | `backup`, `restore` |
| 내보내기 | `eod_report` 작업 | 생성된 파일 다운로드 | — | `export` |

---

## 4. 모듈 지도

### 4.1 계층

| 계층 | 이름 | 패키지 | 성격 |
|---|---|---|---|
| L0 | 계약(contracts) | `core` | enum, 도메인 모델, 포트, 이벤트·명령 카탈로그, 오류, 설정, 상태 기계 표. 외부 I/O 없음. 웨이브 0 이후 동결. |
| L1 | 기반(foundation) | `obs`, `runtime`, `storage`, `vtime`, `market` | 로깅·태스크·원장 접근·가상 시간·시장 규칙(순수). 도메인 판단 없음. |
| L2 | 어댑터(adapters) | `broker`, `llm`, `notify`, `sim` | 바깥 세계와 말하는 코드. 포트를 구현한다. |
| L3 | 도메인 서비스 | `marketdata`, `portfolio`, `risk`, `control` | 시세 캐시, 계좌·대사, 리스크, 거래 상태·명령 실행. |
| L4 | 응용 서비스 | `execution`, `stops`, `approval`, `agent`, `reporting` | 의도·주문·체결, 보호 청산, 승인, 판단 사이클, 기록물. |
| L5 | 인터페이스 | `scheduler`, `api` | 시간(일정)과 사람(HTTP)이 시스템을 여는 입구. |
| L6 | 조립 | `app` | 조립 루트 2개, 수명주기, CLI, `doctor`, 가상 하루 실행기. |
| X | 테스트 도구 | `testkit` | 계층 밖. 프로덕션 코드는 import하지 않는다(유일한 예외는 `app/simday.py`가 쓰는 `testkit.invariants`, 4.3절). |

### 4.2 디렉터리 트리 (모든 Python 모듈, 책임, 계층)

```
src/kiwoom_agent/
  __init__.py                      (빈 파일. 모든 패키지의 __init__.py는 빈 파일이며 아래에서는 생략한다)
  core/                                                                                   L0
    about.py                       CONTRACT_VERSION, SCHEMA_VERSION, PROMPT/FEATURE 버전 상수
    enums.py                       모든 enum (6.1절)
    ids.py                         IdFactory 포트, 결정적 id 조립 함수(run/intent/approval/client_key …)
    money.py                       KRW·수량·비율 타입, Decimal 문자열 코덱, 반올림 규칙
    timeutil.py                    KST, UTC 27자 텍스트 코덱, trade_date 계산 (순수 함수)
    clock.py                       Clock·WallClock 프로토콜, SystemClock
    errors.py                      오류 분류(5.4절)
    model.py                       모델 공통 기반(Value, WireModel), JsonPlain, 공용 필드 타입(Symbol 등)
    models_market.py               Instrument, Quote, BookTop, Bar, SymbolStatus, MarketDay, SessionInstants, FeeRate, TaxRate, CostEstimate, WatchPlan, WatchReport
    models_trading.py              IntentDraft, OrderIntent, PricePolicy, RuleResult, RiskVerdict, ProposeResult, Order, OrderAction, Fill, OrderAck, CancelAck, BrokerOrder, BrokerFill
    models_account.py              AccountSnapshot, Holding, Position, PositionPlan, ReconcileRun, ReconcileDiff, SymbolBlock, EquityPoint
    models_agent.py                AgentRun, CycleContext, CycleRequest, CycleDecision, EntryProposal, HoldingAction, DecisionOutcome, ModelCall, DecisionRecord, DecisionItem, ApprovalRequest
    models_ops.py                  TradingStateRecord, CommandRecord, Heartbeat, Notification, JobSpec, JobSlot, JobRun, AuditEntry, Artifact
    transitions.py                 상태 기계 전이표(*_TRANSITIONS), TRADING_PERMISSIONS, apply(), plan_trading_change() (IllegalTransition은 errors.py)
    events.py                      EventRecord, NewEvent, EventSpec, EVENT_CATALOGUE와 payload 모델
    commands.py                    CommandSpec, COMMAND_CATALOGUE와 payload/result 모델
    ports_broker.py                BrokerPort, RealtimePort, RealtimeSinks, WsConnector, WsConnection, TokenStore, CallRunnerPort, KitFacade, KitResponse
    ports_services.py              MarketDataPort, PortfolioPort, ReconcilerPort, RiskPort, IntentSink, OrderExecutionPort, ProtectiveStopsPort, DecisionModel, PromptPort, ApprovalPort, RunControlPort, TradingStatePort, NotifierPort, EventPublisher, EventBus, MarketCalendarPort, CostPort, Rng, CyclePort, SchedulerPort, ReportingPort, MaintenancePort
    ports_repos.py                 DatabasePort, Tx, 집계별 저장소 포트(6.5절), kv 키 상수(KV_*)
    settings.py                    CommonSettings(★ 항목), TraderSettings, ApiSettings, RUNTIME_SETTING_SPECS, HARD_LIMITS, 교차 검증, 가림 요약, env 예시 렌더러
  obs/                                                                                    L1
    logging.py                     JSON 로그 설정, contextvars(run_id·intent_id·order_id·command_id), 서드파티 로거 수준
    redact.py                      비밀 등록부, 패턴 기반 가림 필터
  runtime/                                                                                L1
    tasks.py                       Supervisor: 이름 있는 장수 태스크, 재시작·백오프, 구조적 종료
    bus.py                         InProcessEventBus: 커밋 후 전달, 구독자별 유한 큐
    heartbeat.py                   HeartbeatWriter: 컴포넌트 상태 행 갱신
    watchdog.py                    루프 정지 감시 스레드(종료 코드 70), 종료 하드스톱(124)
    lock.py                        trader.lock flock 획득·해제
  storage/                                                                                L1
    db.py                          Database, Tx: PRAGMA, 쓰기 락, BEGIN IMMEDIATE, busy 재시도, durable 쓰기, after_commit
    migrate.py                     마이그레이션 실행기, 스키마 검증(assert_schema), 시드 적재
    migrations/0001_initial.sql    전체 DDL (단일 파일, 웨이브 0 동결)
    schema_snapshot.sql            스키마 골든 파일
    seeds/krx_calendar.json        2026 확정 + 2027 예상 휴장·특수일
    seeds/fee_tax.json             환경별 수수료·세율 일정
    seeds/universe_seed.json       기본 유니버스 후보 목록(v1은 순위 TR을 쓰지 않는다)
    sqlreg.py                      SQL 문 등록부 + EXPLAIN 자기 검사
    guard.py                       api 쓰기 연결용 authorizer(허용 테이블 화이트리스트)
    eventlog.py                    EventWriter(이벤트 추가 + outbox 적재 + after_commit 발행), EventReader
    backup.py                      Connection.backup 백업, 복원, 보존 정리(배치 삭제)
    checkpoints.py                 AsyncSqliteSaver 팩토리(전용 파일·연결), 스레드 정리
    repos/kv.py                    kv, runtime_settings, trading_state
    repos/commands.py              commands, audit_log, auth_sessions
    repos/ops.py                   heartbeats, scheduler_runs, process_starts, artifacts
    repos/notifications.py         notifications(outbox)
    repos/intents.py               order_intents, risk_verdicts
    repos/approvals.py             approvals
    repos/orders.py                orders, order_actions, fills
    repos/positions.py             positions, position_plans, position_plan_events
    repos/account.py               account_snapshots, equity_snapshots, reconcile_runs, reconcile_diffs, ledger_adjustments, symbol_blocks, foreign_orders, daily_summaries
    repos/agent.py                 agent_runs, context_snapshots, decisions, decision_items, decision_outcomes
    repos/llm_calls.py             llm_calls, prompt_versions
    repos/reference.py             instruments, market_days, market_calendar_years, fee_schedules, tax_schedules, watchlist_entries
    repos/marketdata.py            quotes_latest, bars
    repos/brokerlog.py             broker_calls, ws_raw_events, conformance_runs, conformance_findings
    repos/reports.py               daily_reports
    repos/readmodels.py            대시보드 전용 읽기 모델(개요·성과·타임라인 조인)
  vtime/                                                                                  L1
    clock.py                       VirtualClock, ScaledClock, Pace, hold()
    loop.py                        VirtualTimeSelector, VirtualEventLoop, run_virtual, 정체 감지
    quiescence.py                  진행 중 스레드 작업 계수
    tracked_sqlite.py              tracked_connect: 가상 시간이 SQLite 스레드 작업을 앞지르지 않게 추적
  market/                                                                                 L1
    calendar.py                    MarketCalendar: 거래일·특수일, 범위 밖 연도는 닫힌 실패, 만료 경고
    sessions.py                    SessionPolicy: 그날의 모든 시각(O, CE, C, 사이클 슬롯, 컷오프)을 한 객체로 계산
    ticks.py                       tick_size, round_to_tick(floor/ceil), price_limits (순수)
    costs.py                       CostService: 활성 수수료·세율 조회, 왕복 비용 추정, 만료 처리
  broker/                                                                                 L2
    kiwoom/spec.py                 모든 와이어 이름·TR 표·한도 표·코드 표·스위치 기본값·ALL_WIRE_NAMES
    kiwoom/codec.py                값 코덱(부호·영패딩 숫자, 가격 abs, 날짜, 종목코드 정규화), 양방향
    kiwoom/errors_map.py           응답 분류: 대괄호 코드 → return_code → HTTP 상태 순, 재시도 등급
    kiwoom/http.py                 httpx 클라이언트 2개(조회·주문), 전달 분류 NOT_SENT/AMBIGUOUS/RESPONDED
    kiwoom/auth.py                 TokenManager: 단일 비행, 발급 간격 600초, 캐시 파일, 치명 래치
    kiwoom/tr_market.py            현재가·호가·차트·종목 목록 TR의 요청 조립과 응답 파싱
    kiwoom/tr_orders.py            주문·취소·미체결·체결 TR의 요청 조립(매번 새로)과 응답 파싱
    kiwoom/tr_account.py           예수금·잔고·주문내역·계좌확인 TR의 요청 조립과 응답 파싱
    kiwoom/rest.py                 KiwoomBroker: BrokerPort 구현(페이지 반복, CallRunner 경유)
    kiwoom/ws.py                   KiwoomRealtime: 연결 상태 기계, LOGIN, REG 페이싱, PING 에코, 워치독
    kiwoom/ws_frames.py            REAL 프레임 파싱(체결·호가·주문체결·잔고·장운영·VI) → core 이벤트
    resilience/limiter.py          api-id별 최소 간격 limiter + 전역 간격 + 유량 학습
    resilience/breaker.py          회로 차단기(차선별)
    resilience/runner.py           CallRunner: 호출 유형별 유일한 재시도 소유자, 주문 화이트리스트
    starterkit/facade.py           KitFacade 로더, 킷 객체 판정
    starterkit/adapter.py          StarterKitBroker: 킷 호출을 스레드에서 기한 내 실행, BrokerPort 구현
  llm/                                                                                    L2
    schema_lint.py                 와이어 스키마가 제공자 제약을 지키는지 검사(필수 키, dict 금지 등)
    prompts.py                     프롬프트 조립(본문은 이 파일의 상수), PROMPT_VERSION 해시
    pricing.py                     토큰 단가 표, 비용 계산(micro-USD)
    rules_model.py                 RulesDecisionModel: 결정적 기준선·대체 모델
    anthropic_model.py             Claude 어댑터(messages.create + 구조화 출력)
    openai_compat.py               OpenAI 호환 HTTP JSON 어댑터(httpx)
    kit_model.py                   스타터킷 에이전트 템플릿을 DecisionModel로 감싸기
    factory.py                     설정에서 DecisionModel 만들기, 차단기 래퍼
  notify/                                                                                 L2
    telegram_client.py             Bot API 클라이언트(상태 코드 직접 분류, URL 토큰 노출 금지)
    texts.py                       한국어 HTML 메시지 템플릿
    outbox_worker.py               notifications 송신 루프(간격·429·재시도·만료)
    poller.py                      getUpdates 장폴링, offset 선저장, 명령·콜백 → commands 삽입
  sim/                                                                                    L2
    config.py  scenario.py         시뮬레이터 설정, 시나리오 TOML 적재
    universe.py  market.py         종목 집합, 가격 과정·테이프·호가·세션·VI·봉
    exchange.py                    매칭 엔진, 계좌, 수수료·세금
    quota.py  faults.py            TR별 유량 모사, 결함 주입
    journal.py                     요청 일지와 예절 감사(etiquette audit)
    wirefmt.py                     값 포맷터(클라이언트 코덱과 독립)
    core.py                        SimKiwoom 파사드(와이어 무관 코어)
    rest_handlers.py  ws_hub.py    TR 처리기, WS 세션·푸시
    front_inproc.py                SimTransport(httpx), MemWsConnector — 소켓 없는 전면
    front_server.py                실소켓 전면(HTTP + WS, 포트 0)
    scenarios/*.toml               normal_day, 결함 시나리오(W3-03), demo_day(W5-05)
  marketdata/                                                                             L3
    service.py                     MarketDataService: 캐시, 신선도, ensure_quote, 감시 계획 적용
    bars.py                        1분봉 집계, 일·분봉 REST 백필
    status.py                      종목 상태(VI 보류, 거래정지, 세션)
    universe.py                    유니버스 갱신, 감시 우선순위 계획
  portfolio/                                                                              L3
    ledger.py                      체결 적용: 평균단가, 실현손익, 수수료·세금 (순수)
    funds.py                       가용 현금·매도 가능 수량의 유일한 계산식
    poller.py                      AccountPoller: ensure_fresh, 전부-아니면-전무 스냅샷
    reconciler.py                  대사 알고리즘, 차이 분류, 치유·차단, 주기 루프
  risk/                                                                                   L3
    manager.py                     RiskManager: 게이트·사전 제출 검사 진입점
    rules_buy.py  rules_sell.py    규칙 목록(평가 순서 고정)
    sizing.py  pricing.py          수량 산정, 주문 가격 산정
    presubmit.py                   전송 직전 재검사
    counters.py                    원장에서 계산하는 일일 카운터
  control/                                                                                L3
    trading_state.py               TradingStateService: 전이, 허용 행렬, 사유 집합
    dispatcher.py                  CommandDispatcher: 청구(claim)·실행·완료
    handlers.py                    명령 처리기(포트 호출만)
    runtime_settings.py            런타임 설정 적용·검증
    system_guard.py                시계 오차·디스크·충돌 루프 감시
  execution/                                                                              L4
    intents.py                     IntentService(IntentSink 구현): 삽입·게이트·예약·승인 행을 한 트랜잭션에
    order_manager.py               submit: 청구 CAS, 2단 선기록, 전송, 응답 처리, 재호가
    cancels.py                     취소 흐름, TTL·정체·선점·일괄 취소
    fills.py                       체결 수집(WS·REST), 누적 수량 식별
    resolver.py                    UNKNOWN 해소(R1~R6)
    recovery.py                    시작 시 주문 복구
  stops/                                                                                  L4
    levels.py                      보호 가격 계산(초기·본전·추적·익절·시간)
    watch.py                       순수 판정: 틱 관찰·에피소드·재시도 지연·조이기 목표(I/O 없음)
    service.py                     ProtectiveStops: on_tick, dirty 집합 워커, 사각지대 폴링
    preclose.py                    마감 전 점검(시간 손절, 익일 노출 한도, 전량 청산)
  approval/                                                                               L4
    service.py                     ApprovalService: 요청, CAS 판정, 만료, 스위퍼
  agent/                                                                                  L4
    features.py                    지표·피처 계산(순수, 골든 벡터)
    screen.py                      후보 선정·시장 국면
    snapshot.py                    ContextBuilder → context_snapshots
    gate.py                        사이클 게이트(호출/건너뜀)
    validator.py                   DecisionValidator V1~V12
    drafts.py                      검증된 항목 → IntentDraft
    graph.py                       LangGraph cycle 그래프(노드 6개)
    runtime.py                     RunRegistry: launch/resume/abandon, 체크포인트 스레드 관리
    cycle.py                       run_cycle: 그래프 앞의 평범한 함수들(대사·게이트·스냅샷)
  reporting/                                                                              L4
    outcomes.py  metrics.py        판단 결과 라벨링, 지표
    report.py                      일일 리포트(구조화 블록)
    export.py                      Markdown + CSV 내보내기
    invariants.py                  원장만으로 검사하는 불변식(close 작업, doctor --ledger, testkit이 호출)
    calibration.py                 실제 체결로 수수료·세금 보정
  scheduler/                                                                              L5
    plan.py                        JobPlan, plan_day (순수)
    jobs.py                        작업 함수(평범한 async 함수, 포트만 호출)
    runner.py                      JobRunner: 가드, scheduler_runs, 단일 비행, 제한 시간
    aps_driver.py                  APScheduler 구동기(프로덕션)
    clock_driver.py                ClockJobRunner(가상·배속 시계)
  api/                                                                                    L5
    app.py  server.py              create_app(settings, deps), 미들웨어, SPA 마운트 / EmbeddedServer
    auth.py  deps.py  errors.py    로그인·세션·CSRF·Origin / 의존성 / 오류 봉투
    schemas.py                     요청·응답 모델(C14 와이어 계약)
    commands.py                    명령 삽입 + 장폴링 대기
    sse.py                         EventTailer, StreamHub, /api/stream
    routes_auth.py  routes_trading.py  routes_agent.py  routes_market.py  routes_control.py  routes_system.py
    openapi.py                     openapi.json 내보내기·드리프트 검사
  app/                                                                                    L6
    trader.py                      build_trader_app(settings, overrides) → TraderApp (조립 루트)
    api_main.py                    build_api_app(settings, overrides) → ApiApp (조립 루트)
    lifecycle.py                   시작 단계, ShutdownCoordinator, 신호 처리
    cli.py                         kiwoom-agent 명령(migrate, trader, api, dev, sim, doctor, export, backup, restore, admin, calendar)
    doctor.py                      적합성 탐침 P1~P12, --capture, --ledger, --kit
    simday.py                      run_day: 가상 시계 하루, 시연 페이싱
    healthcheck.py                 python -m kiwoom_agent.app.healthcheck trader|api
  testkit/                                                                                X
    dates.py  ids.py  builders.py  고정 날짜, SeqIdFactory, 모델 빌더
    fakes.py                       포트별 가짜 구현(broker, realtime, decision, notifier, clock)
    db.py  ledger_views.py         임시 원장 픽스처 / 테스트가 테이블·컬럼명을 아는 유일한 곳
    events.py  invariants.py       EventLog 도우미 / 불변식 I1~I14 실행기(원장만 보는 검사는 reporting.invariants에 위임, 시뮬레이터·로그와 대조하는 검사는 여기)
    crash.py  harness.py           충돌 주입 / sim_trader Harness
    asgi.py  guards.py  virtual.py ASGI 클라이언트 / 네트워크·환경 가드 / @virtual 데코레이터
    pytest_plugin.py               픽스처 등록(유일한 conftest 진입점)

tests/
  conftest.py                      한 줄: pytest_plugins = ["kiwoom_agent.testkit.pytest_plugin"] (동결)
  unit/<package>/test_*.py         모듈 소유 패키지가 소유
  unit/guards/                     test_architecture.py, test_time_sources.py, test_wire_names.py, test_shared_files.py
  contract/kiwoom/                 방언 행렬: 클라이언트 ↔ 시뮬레이터
  contract/storage/                스키마 스냅샷, SQL 등록부 EXPLAIN, 쓰기 가드
  contract/api/                    openapi 드리프트, sse_contract.json
  contract/graph/                  체크포인트 직렬화, 노드 재실행 멱등
  integration/                     kiwoom_http, kiwoom_ws(실소켓), scheduler(APScheduler 패리티), two_process, crash
  e2e/                             test_s01_normal_day.py … test_s20_fee_calibration.py

web/                               (13.5절, 상세는 docs/design/frontend.md)
  package.json  package-lock.json  vite.config.ts  tsconfig*.json  index.html  .oxlintrc.json
  openapi.json                     API 영역 소유, 커밋, 결정적
  tools/openapi-gen/               격리된 타입 생성 도구
  e2e/                             fixture-server.mjs, smoke.cjs, run-smoke.sh
  src/
    main.tsx  router.tsx  nav.ts  config.ts  index.css
    api/                           schema.d.ts(생성물), fixtures/sse_contract.json·command_catalogue.json(생성물), client.ts, errors.ts, keys.ts
    auth/  sse/  commands/  lib/   세션 / 스트림 컨트롤러와 topics.ts(토픽 → 조회 키) / 명령 수명주기 / 포맷·시계·라벨
    app/                           AppShell, ModeBanner, StatusBar, NavRail, Toaster, VersionSkewBanner
    components/ui/  charts/        UI 키트 / CandleChart, EquityChart 등
    features/                      overview, positions, orders, decisions, market, risk, activity, reports, system, approvals
    test/                          setup, stubApi, fakeEventSource, architecture.test.ts, fixtures/*

deploy/
  Dockerfile                       다단계: web-build → py-build → runtime(+ test 타깃)
  env.example  env.api.example     서비스별 예시(생성물: deploy/compose_check.py examples --write, 5.6절)
  compose.ca.yaml                  덮어쓰기: 사설 CA 묶음을 얹을 때
  compose.verify.yaml              덮어쓰기: 릴리스 검증(scripts/verify_release.sh)용
  compose_check.py                 compose 구성의 정적 검사기 + 서비스별 예시 생성(표준 라이브러리만)
  build.sh  check.sh  preflight.sh 이미지 빌드 / 정적 검사 실행 / 배포 전 점검(해석된 구성에서 두 env 파일 대조)
  tests/                           compose_check.py와 스크립트의 테스트
.env.example                       같은 렌더러가 만든 전체 카탈로그 예시(로컬 개발용, 저장소 루트)
pyproject.toml  uv.lock            의존성, ruff·mypy·pytest 설정 / 잠금 파일(W0-06)
compose.yaml                       저장소 루트(15절)
.dockerignore  .gitignore          *.sqlite3*, .env*(.gitignore는 !.env.example 예외), kit/* 포함
kit/                               당일 받은 스타터킷을 넣는 자리(.gitkeep만 커밋)
scripts/check.sh                   scripts/check.sh <area>: ruff + mypy + 해당 테스트. --own <경로>…: 자기 파일만(부록 A 규칙 6)
scripts/verify_release.sh          이미지 빌드, demo 프로필 기동, SIGTERM 종료 코드 검증(W5-05)

docs/
  ARCHITECTURE.md                  이 문서
  design/                          broker.md, marketdata.md, execution.md, risk.md, agent.md, storage.md, ops.md, notify_reporting.md, api.md, frontend.md, testing.md, simulator.md, deploy.md (17절)
  modules/<package-id>.md          작업 패키지별 구현 노트(결정·편차·열린 질문)
  requests/<package-id>-<nn>.md    동결 파일 변경 요청
  research/                        연구 노트(기존)
```

### 4.3 import 규칙

1. **아래로만**: 모듈은 자기보다 **엄격히 낮은 계층**과 자기 패키지에서만 import한다. 같은 계층의 다른 패키지는 import하지 않는다.
2. **허용된 예외 (전부)**:
   - `sim` → `broker.kiwoom.spec` (이름만. `codec`, `tr_*`, `errors_map`은 금지 — W-4).
   - `broker.kiwoom` ↔ `broker.resilience`는 같은 최상위 패키지로 본다. 단 `resilience`는 `kiwoom`을 import하지 않는다(킷에도 똑같이 쓰이므로).
   - `testkit`은 무엇이든 import할 수 있고, `testkit`을 import할 수 있는 것은 `tests/`와 `app/simday.py`뿐이다(`simday`는 `testkit.invariants`만). `testkit/invariants.py`와 그것이 import하는 `testkit/ledger_views.py`는 `pytest`를 import하지 않는다(런타임 이미지에는 `pytest`가 없다).
3. **서비스는 어댑터를 모른다**: L3·L4는 L2를 import하지 않는다. 브로커·LLM·Telegram은 포트로 주입받는다.
4. **L4 동료 간 직접 호출 금지**: `agent`, `stops`, `approval`은 `execution`을 import하지 않고 `IntentSink`, `OrderExecutionPort`로만 닿는다. `approval`의 스위퍼는 `RunControlPort`로 그래프를 깨운다.
5. **`api`와 `scheduler`는 `core`와 L1만 import한다.** `api`는 추가로 `kiwoom_agent.broker`, `langgraph`, `anthropic`, `apscheduler`, `websockets`를 import하지 않는다. `scheduler/jobs.py`는 `JobContext`의 포트만 부른다.
6. **조립 루트만 여러 영역의 구체 클래스를 import한다**: `app/trader.py`, `app/api_main.py`. (`app/doctor.py`는 `broker`·`storage`·`reporting.invariants`만, `app/simday.py`는 `app/trader.py`·`sim`·`vtime`·`testkit.invariants`·`storage.migrate`만.)
7. **서드파티 격리**: `httpx`는 `broker/kiwoom/http.py`, `notify/telegram_client.py`, `llm/openai_compat.py`, `sim/front_inproc.py`에서만; `websockets`는 `broker/kiwoom/ws.py`, `sim/front_server.py`에서만; `anthropic`은 `llm/anthropic_model.py`에서만; `langgraph`는 `agent/graph.py`, `agent/runtime.py`, `storage/checkpoints.py`에서만; `apscheduler`는 `scheduler/aps_driver.py`에서만; `aiosqlite`는 `storage/db.py`, `storage/checkpoints.py`, `storage/backup.py`, `vtime/tracked_sqlite.py`에서만; `fastapi`·`starlette`·`uvicorn`은 `api/`에서만. `testkit/**`와 `tests/**`는 이 규칙의 대상이 아니다(규칙 2).
8. **강제**: `tests/unit/guards/test_architecture.py`가 `ast`로 모든 import를 읽어 위 표와 대조한다. ruff `TID251`로 금지 API를 한 번 더 막는다.

### 4.4 포트 규칙

- 영역 간 호출은 `core/ports_*.py`의 `Protocol`로만 한다. 구현 클래스의 이름은 조립 루트 밖에 나타나지 않는다.
- 포트 메서드는 `core` 모델과 기본 타입만 주고받는다. 저장소 포트의 쓰기 메서드는 첫 인자로 `tx`를 받는다(트랜잭션 경계는 호출하는 서비스가 정한다).
- 같은 웨이브 안에서 다른 패키지에 의존해야 하면 포트에만 의존하고 `testkit.fakes`로 단위 테스트한다. 실제 결합은 다음 웨이브의 통합 테스트가 검증한다.
- 포트에 없는 기능이 필요하면 `docs/requests/`에 요청한다. 임시로 구체 클래스를 import하는 것은 금지다.
- 구현하지 않는 선택 기능은 조용한 빈 구현 대신 `NotSupported`를 던진다.

### 4.5 공유 파일 규칙 (병렬 작업자가 같은 파일을 고치지 않게)

| 파일 | 소유 | 규칙 |
|---|---|---|
| `pyproject.toml`, `uv.lock`, `tests/conftest.py`, `.gitignore`, `.dockerignore`, `scripts/check.sh` | W0-06 | 웨이브 0 이후 동결. 변경은 요청 파일로만, 계약 관리자(steward)가 웨이브 사이에 반영. |
| 모든 `__init__.py` | W0-06 | 웨이브 0에서 전부 빈 파일로 생성하고 **끝까지 0바이트**(`test_shared_files.py`). 재수출 금지: 항상 모듈 전체 경로로 import. |
| `core/**` | W0-01, W0-02 | 웨이브 0 이후 동결. 변경은 요청 → steward가 `CONTRACT_VERSION`을 올리며 반영. |
| `storage/migrations/0001_initial.sql`, `storage/schema_snapshot.sql`, `storage/seeds/*` | W0-03 | 동결. v1 구현 중 스키마 변경은 steward만 `0002_*.sql`로 추가. 예외는 한 번뿐이다: 남겨 둘 원장이 생기기 전에 `storage.md` 4.3절이 적은 두 줄(`order_actions.attempt`, `position_plan_events.stop_kind`)은 `0001`에서 바로 고친다. |
| `broker/kiwoom/spec.py` | W0-04 | 동결. 와이어 가정이 바뀌면 이 파일과 부록 B만 바뀐다. |
| `api/schemas.py`, `api/openapi.py`, `web/openapi.json`, `web/src/api/schema.d.ts`, `web/src/api/fixtures/sse_contract.json`, `web/src/api/fixtures/command_catalogue.json`, `web/tools/openapi-gen/**` | W0-05 | 동결. 프런트엔드 패키지에는 읽기 전용. `core` 계약이 바뀌면 생성물을 다시 만든다(방법은 `docs/modules/W0-05.md`). |
| `core/settings.py`(설정), 저장소 루트의 `.env.example` | W0-02 | 6.9절 카탈로그 전부가 웨이브 0에 정의된다. `.env.example`은 `render_env_example()`의 출력이고 손으로 고치지 않는다. 새 설정이 필요하면 코드에 `# CONFIG-REQUEST(NAME, type, default, 의미)` 주석 + 요청 파일을 남기고 모듈 상수로 임시 대체. |
| 각 `storage/repos/*.py`(SQL) | 그 파일을 가진 패키지 | 파일 소유자만 수정. 모든 문장은 `sqlreg.register()`로 등록(EXPLAIN 자기 검사 대상). 다른 파일의 테이블에 쓰는 문장 금지. |
| `tests/unit/<package>/` | 그 모듈을 가진 패키지 | 디렉터리별 `conftest.py` 금지. `tests/contract/**`·`tests/integration/**`는 W5-01, `tests/e2e/**`는 W5-02~W5-04가 소유. 공용 도우미는 `testkit`에만(소유 W1-06·W1-10·W4-04, 확장은 요청). |
| `compose.yaml`, `deploy/**` | W4-05 | 그 전에는 존재하지 않는다. |
| 스텁: `api/app.py`, `api/routes_*.py`, `api/sse.py`, `testkit/db.py`, `testkit/guards.py`, `testkit/pytest_plugin.py`, `web/src/features/<name>/index.tsx` | W0-05·W0-06·W1-07 → 부록 A의 후속 패키지 | 소유는 순차로 넘어간다(동시에 두 주인이 없다). 스텁이 정한 경로·`operation_id`·응답 모델·픽스처 이름은 넘겨받은 쪽도 바꾸지 못한다. |
| 프런트엔드 기반 파일 | W1-07, W1-08, W1-09 | `router.tsx`, `nav.ts`, `api/keys.ts`, `lib/labels.ts`, `config.ts`, `index.css`, `sse/**`, `commands/**`는 기반 파일. 기능 패키지는 `features/<name>/**`만 쓴다. |
| `docs/modules/<package-id>.md` | 각 패키지 | 자기 노트만 쓴다. 이 문서와 `docs/design/*`은 steward만 수정. |

공통 작업 규칙: 식별자는 영어, docstring·주석은 한국어로 "왜"를 쓴다. 패키지의 완료는 부록 A의 규칙 6이 정한다(수용 테스트 + 검사 + 모듈 노트. 같은 웨이브에 검사 영역을 나눠 가진 패키지는 자기 파일 범위의 검사로 판정한다).

---

## 5. 공통 규약

### 5.1 시간과 시장 캘린더

**규칙: 아무도 벽시계를 직접 읽지 않는다. 업무 시간은 전부 `Clock` 포트에서 온다.**

| 항목 | 규약 |
|---|---|
| `Clock` | 메서드 5개: `now() -> datetime`(aware UTC), `monotonic() -> float`, `sleep(seconds)`, `sleep_until(instant)`, `wait_for(awaitable, timeout_s)`(만료 시 대상을 취소하고 취소 완료를 기다린 뒤 `TimeoutError`; 동시 완료면 결과가 이긴다). 구현: `SystemClock`, `ScaledClock`, `VirtualClock`. `SystemClock`이 아닌 시계는 `KIWOOM_ENV=sim`에서만 허용. |
| `WallClock` | 프로세스 간 도장에만 쓰는 별도 포트(`wall_now()`, `wall_monotonic()`): heartbeat의 `wall_at`, `commands.created_at/expires_at`, 로그인 세션 만료, 로그인 제한, 종료 하드스톱. 가상 시계에서도 실제 시간으로 흐른다. |
| 벽시계 허용 목록 | `core/clock.py`, `runtime/watchdog.py`, `runtime/heartbeat.py`, `app/lifecycle.py`, `app/healthcheck.py`, `api/**`, `vtime/**`, `sim/front_server.py`, 그리고 라이브러리 타임아웃 인자를 넘기는 전송 계층(`broker/kiwoom/http.py`, `broker/kiwoom/ws.py`, `notify/telegram_client.py`, `llm/anthropic_model.py`, `llm/openai_compat.py`). |
| 금지 호출(목록 밖) | `datetime.now`, `datetime.utcnow`, `time.time`, `time.monotonic`, `asyncio.sleep(x>0)`, `asyncio.wait_for`, `asyncio.timeout`, `loop.call_later`, `loop.call_at`, `asyncio.to_thread`, `run_in_executor`(`storage/`, `broker/starterkit/adapter.py`, `llm/kit_model.py`, `api/auth.py` 제외), 모듈 수준 `random.*`, `uuid.uuid4`, `os.urandom`, `secrets.*`(`core/ids.py`, `api/auth.py` 제외). `tests/unit/guards/test_time_sources.py`(AST)와 ruff `TID251`이 강제. |
| 순간(instant) | 메모리: aware UTC `datetime`. DB: 27자 UTC 텍스트 `YYYY-MM-DDTHH:MM:SS.ffffffZ`(문자열 정렬 = 시간 정렬). JSON: 오프셋이 명시된 ISO-8601 UTC. 차트 엔드포인트는 추가로 unix 초(`t`). |
| 거래일 | `trade_date` = 그 세션의 KST 달력 날짜, `YYYY-MM-DD`. 키움 주문번호는 매일 다시 시작한다고 가정하므로(잠정) 브로커 주문번호의 유일 키는 `(trade_date, broker_order_no)`. |
| KST | `core/timeutil.py`의 `KST` 하나만 쓴다. KST `datetime`은 계산용 지역 변수로만 존재하고 저장·전송·체크포인트에 들어가지 않는다. |
| 캘린더 | `MarketCalendar`는 `market_days`(시드 + 운영자 수정 `calendar.set_day`)에서 읽는다. **모든 작업은 캘린더 가드를 통과해야 실행**된다. `market_calendar_years`에 행이 없는 연도는 닫힌 실패(`calendar_missing` → `HALTED`). 시작 시와 매일 `plan_day`에서 캘린더·수수료·세율 일정의 잔여 기간이 `SCHED_CALENDAR_WARN_DAYS`(30) 미만이거나 연도 상태가 `projected`면 경고 이벤트를 낸다. |
| 세션 시각 | `market/sessions.py`의 `SessionPolicy.for_day(day) -> SessionInstants` **한 객체**가 그날의 모든 시각을 계산한다: `open`(O), `cont_end`(CE = C − `MARKET_CLOSING_AUCTION_MIN`), `close`(C), `entry_window_start`(O + `RISK_NO_ENTRY_AFTER_OPEN_MIN`), `cycle_slots`(O + `AGENT_FIRST_CYCLE_AFTER_OPEN_MIN`부터 `AGENT_CYCLE_INTERVAL_MIN` 간격으로 CE − `AGENT_LAST_CYCLE_BEFORE_CONT_END_MIN`까지), `entry_cutoff`(CE − `RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN`), `pre_close_at`(CE − `SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN`), `last_order_at`(CE − `EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN`), `close_job_at`(C + `SCHED_CLOSE_AFTER_CLOSE_MIN`), `eod_report_at`(C + `SCHED_EOD_REPORT_AFTER_CLOSE_MIN`). 다른 모듈은 시각을 직접 더하거나 빼지 않는다. 단계(phase): `CLOSED_DAY, PRE_OPEN, OPENING_AUCTION, CONTINUOUS, CLOSING_AUCTION, POST_CLOSE`. |
| 시계 오차 | `CallRunner`가 키움 응답의 HTTP `Date` 헤더로 `clock_skew_s`를 잰다. 주문 가능 창은 양 끝에서 `SYSTEM_CLOCK_SKEW_MARGIN_S`(2)만큼 줄인다. 오차 ≥ `SYSTEM_CLOCK_SKEW_WARN_S`(2)면 경고, ≥ `SYSTEM_CLOCK_SKEW_BLOCK_S`(30)면 진입 차단. |

기본값으로 본 정상일(09:00 개장, 15:30 종료): 진입 창 09:10~15:00, 사이클 09:10부터 10분 간격으로 14:50까지(35회), `pre_close` 15:08, 마지막 신규 주문 15:18, `close` 15:35, `eod_report` 15:50.

### 5.2 금액, 수량, 비율

| 종류 | 메모리 | DB | JSON | 이름 규칙 |
|---|---|---|---|---|
| 원화 금액·가격 | `int` (원) | `INTEGER` | 정수 | `*_krw`, 가격은 `price`, `limit_price` |
| 수량 | `int` | `INTEGER` | 정수 | `qty`, `*_qty` |
| 비율·율 | `Decimal` | `TEXT` | 소수 문자열 | `*_pct`(2.5 = 2.5%), `*_rate`(0.0015 = 0.15%) |
| bp·틱 수 | `int` | `INTEGER` | 정수 | `*_bps`, `*_ticks` |
| LLM 비용 | `int` | `INTEGER` | 정수 | `cost_usd_micros` (100만분의 1달러) |

- 도메인 모델·DB·이벤트·체크포인트에는 `float`가 없다. `float` 연산은 `agent/features.py`와 `sim/market.py` 내부에서만 허용되고, 밖으로 나갈 때 소수 4자리 `Decimal`로 양자화한다. 예외는 둘뿐이다: LLM 와이어 스키마의 수치 넷(`EntryProposal.stop_loss_pct`·`take_profit_pct`·`expected_move_pct`, `HoldingAction.new_stop_loss_pct` — JSON number여야 한다. `core/models_agent.wire_pct()`가 받은 즉시 `Decimal`로 바꾼다)과 저장되지 않는 초 단위 기한(`CycleRequest.deadline_s`, 포트 인자 `*_s`).
- 틱 반올림: 매수 지정가는 `floor_tick`, 매도 지정가는 `ceil_tick`(`market/ticks.py`). 가격 제한폭 밖의 가격은 리스크 단계에서 거부한다.
- 수수료는 일정표의 `rounding`·`round_unit`대로, 세금은 언제나 `FLOOR`로(단위만 세율표의 `round_unit`. `tax_schedules`에는 `rounding`이 없다) 계산하고, 브로커가 준 값이 있으면 **브로커 값이 추정값을 덮어쓴다**(`fee_tax_source`: `estimated → broker`).
- LangGraph 체크포인트를 통과하는 값은 JSON-plain(`str`, `int`, `bool`, `None`, `list`, `dict`)뿐이다. tuple, set, `Decimal`, `datetime`, Pydantic 객체는 금지(`tests/contract/graph/`).

### 5.3 식별자

| 식별자 | 형식 | 만드는 곳 | 성격 |
|---|---|---|---|
| `ledger_id` | 32자 hex, 원장 생성 시 1회 | `migrate` | `ledger_id8` = 앞 8자 |
| `stream_epoch` | 8자 hex, 원장 생성·복원 때마다 새로 | `migrate`, `restore` | SSE 재개 토큰의 앞부분 |
| `run_id` (= LangGraph `thread_id`) | `run:{trade_date}:{kind}:{slot}` 예 `run:2026-12-23:cycle:0910` | `agent/cycle.py` | 결정적. `kind ∈ {cycle, manual}` |
| `snapshot_id` / 토큰 | `snap:{run_id}` / `S-{HHMMSS}-{hex4}` | `agent/snapshot.py` | 토큰은 모델이 되돌려 보내는 에코 값 |
| `decision_id` | `dec:{run_id}` | 그래프 `decide` 노드 | 실행당 판단 1개 |
| 판단 항목 | `{decision_id}:E:{후보 슬롯}`, `{decision_id}:H:{후보 슬롯}` | `agent/validator.py` | |
| `intent_id` | 에이전트 `int:{run_id}:E:{slot}` / `:H:{slot}`; 보호 청산 `int:stop:{position_id}:{trigger}:{plan_version}`; 수동 `int:man:{command_id}`(종목 하나), 전량 청산 `int:man:{command_id}:{symbol}`(`ids.flatten_intent_id`. 명령 하나가 종목마다 하나씩 낸다); 마감 `int:eod:{trade_date}:{symbol}:{n}`; 복구 `int:rec:{trade_date}:{broker_order_no}` | 의도를 내는 쪽 | **결정적 TEXT 기본 키 = 멱등 키** |
| `approval_id` / `approval_no` | `ap:{intent_id}` / 정수 | `execution/intents.py` | 정수는 Telegram 콜백(64바이트 제한)용 |
| `client_key` | `{intent_id}:{seq}` | `execution/order_manager.py` | 주문의 유일 키. 재호가는 `seq + 1` |
| `position_id` | `pos:{symbol}:{trade_date}:{n}` | `portfolio/ledger.py` | 수량이 0에서 양수로 바뀔 때 발급 |
| 정수 키 | `orders.id`, `fills.id`, `events.id`, `commands.id` 등 | SQLite | 추가 전용·대량 행의 정렬·페이지네이션용 |
| 무작위 값 | `IdFactory`(프로덕션: `uuid4`/`secrets`, 테스트: `SeqIdFactory`) | 주입 | 코드가 직접 난수를 만들지 않는다 |

원칙: **재실행될 수 있는 쪽(그래프 노드, 보호 청산 워커, 명령 처리기)이 만드는 행은 결정적 TEXT 키**를 쓰고 `INSERT … ON CONFLICT DO NOTHING` + `rowcount`로 멱등을 얻는다. 순서가 의미인 추가 전용 행은 정수 키를 쓴다.

### 5.4 오류 분류

원칙: **예상되는 업무 결과는 예외가 아니라 값**이다(리스크 판정, 판단 실패, 제출 결과). 예외는 안정적인 `code`(snake_case)와 `safe_message_ko`를 가지며, 비밀·원문 응답 본문을 담지 않는다.

| 분류 | 클래스 | 의미 | 처리하는 곳 |
|---|---|---|---|
| 설정 | `ConfigError` | 잘못된·모순된·모르는 설정 | 시작 거부, 종료 코드 78 |
| 계약 | `IllegalTransition`, `ContractError` | 전이표에 없는 전이, 포트 계약 위반 | 버그로 취급: 해당 작업 실패 + `error` 이벤트 |
| 브로커: 미도달 | `BrokerNotSent` | 요청이 서버에 닿지 않았음이 증명됨(연결 실패, 풀 타임아웃, limiter 거부, 로컬 검증) | 조회: 재시도. 주문: 1회 재전송 허용 |
| 브로커: 애매 | `BrokerAmbiguous` | 닿았을 수도 있음(전송 후 타임아웃, 응답 중 끊김, 5xx, 주문번호 없는 성공) | 조회: 재시도. 주문: `UNKNOWN`, 재전송 금지 |
| 브로커: 다른 동작 | `BrokerActionMismatch`(`BrokerAmbiguous`의 하위 클래스, `delivery=RESPONDED`) | 주문·취소 응답 문구가 요청과 다른 동작을 명시(방향 트립와이어, I-9). 동작 낱말은 와이어 어휘라 어댑터만 판정한다 | 주문: `UNKNOWN`(재전송 금지) + 종목 차단 `TRIPWIRE` + `HALTED(order_path_fault)`. 실행 서비스가 `isinstance`로 알아본다(`classify_order_failure`는 `UNKNOWN`) |
| 브로커: 거부 | `BrokerRejected(code, text)` | 업무상 확정 거부 | 재시도 없음. 주문 `REJECTED` |
| 브로커: 유량 | `BrokerRateLimited(api_id, limit_n)` | 429 또는 본문의 유량 초과(HTTP 200일 수도 있음) | limiter 학습. 조회: 대기 후 재시도. 주문: 재전송 없음 |
| 브로커: 재인증 가능 | `BrokerAuthExpired(not_accepted_proven)` | 토큰 무효(8005·8031·8103) | 토큰 1회 재발급 + 1회 재시도. 주문은 본문의 재인증 코드로 미접수가 증명된 경우(`not_accepted_proven=True`, 어댑터가 표시)에만 재전송하고, 아니면 `UNKNOWN` |
| 브로커: 치명 | `BrokerAuthFatal` | 8001·8002·8010·8030·8050·8052 | 발급 중단 래치, `HALTED(broker_auth)`, 경보 |
| 브로커: 점검 | `BrokerMaintenance` | JSON이 아닌 본문, 점검 페이지 | 120초 후퇴, 회로 차단 |
| 브로커: 와이어 | `WireContractError` | 필수 키 누락·파싱 불가 | 그 응답 폐기(닫힌 실패), `wire_drift` |
| 브로커: 차단 | `BrokerUnavailable` | 회로 열림 | 호출하지 않고 즉시 실패 |
| 저장 | `DuplicateKeyError`, `StaleStateError`(CAS 패배), `WriteNotAllowedError`, `LedgerUnavailableError`, `SchemaMismatchError` | | 멱등 처리 / 호출자 분기 / 버그 / `ledger_fault` / 시작 거부 |
| 기한 | `TimeoutError` | `clock.wait_for` 만료 | 호출 유형별(5.10절) |
| 명령 | `CommandRejected(error_code)` | 전제 불충족 | `commands.status=rejected` |
| 미지원 | `NotSupported` | 구현체가 그 기능을 제공하지 않음 | 호출자가 대체 경로 |
| 대상 없음 | `NotFound` | 운영자 조작이 가리킨 행(주문, 승인 요청)이 없음. 저장소 조회의 "없음"은 여전히 `None`이다 | 명령 `rejected(not_found)` |
| 신선도 | `MarketDataStale`, `AccountStale` | 기한 안에 신선한 시세·계좌 스냅샷을 얻지 못함 | 진입은 건너뜀(`SKIPPED` 또는 규칙 `REJECT`). 보호 청산은 7.5절 8단계의 사각지대 규칙 |
| 캘린더 | `CalendarMissing` | 그 연도의 캘린더 행이 없음 | 닫힌 실패: `HALTED(calendar_missing)`, 작업 건너뜀 |
| 소켓 | `WsClosed(code, reason, clean)` | WebSocket 끊김(`WsConnector` 안쪽에서만 쓰인다) | `KiwoomRealtime`이 받아 8.4절의 전이로 처리. 밖으로 나가지 않는다 |

주문·취소 전송이 실패했을 때의 다음 행동은 `core/errors.classify_order_failure(error) -> OrderFailureKind` 하나가 정한다(주문 경로가 예외 클래스를 제각각 해석하지 않게): `REJECTED`(업무 거부), `NOT_SENT`(`delivery=NOT_SENT`: 1회 재전송 가능), `REAUTH`(미접수가 증명된 토큰 만료: 재발급 뒤 1회 재전송 가능), `UNKNOWN`(그 밖의 전부와 앞으로 생길 모르는 브로커 오류: 다시 보내지 않는다). 재전송 횟수와 기한은 주문 행의 카운터(`not_sent_resends`, `reauth_resend_used`)로 호출자가 본다.

브로커 응답 분류 순서는 고정이다: (1) 본문의 대괄호 코드 `[NNNN:…]`, (2) 최상위 `return_code`(네 자리면 상세 코드로 읽는다), (3) HTTP 상태. `return_msg` 문자열로 성공을 판정하지 않는다. 성공은 `HTTP 2xx AND int(return_code) == 0`, 주문은 여기에 "비어 있지 않은 주문번호"가 더해진다.

### 5.5 로깅과 비밀 가림

- 형식: 표준 출력에 한 줄 JSON. 키: `ts, level, logger, event, msg, profile, process, component, run_id, intent_id, order_id, command_id, api_id, elapsed_ms`. 문맥 값은 `contextvars`로 전파한다.
- 수준: `httpx`, `httpcore`, `websockets`, `apscheduler`, `uvicorn.access`, `aiosqlite`는 WARNING. `uvicorn`은 `log_config=None`으로 우리 설정을 쓴다.
- 가림(redaction): 모든 `SecretStr` 설정값은 로드 시 등록부에 들어가고, 로그 필터가 등록된 값과 패턴(`Bearer …`, `appkey`, `secretkey`, `token`, Telegram URL의 `/bot<token>/`, `Cookie`, `Set-Cookie`, `X-CSRF-Token`)을 `***`로 바꾼다. 같은 가림 함수가 `broker_calls.request_json/response_text`, `--capture` 파일, 오류 메시지에 적용된다.
- 넣지 않는 것: 프롬프트·모델 응답 전문(원장의 `llm_calls`에만), 브로커 원문 본문(`broker_calls`에만, 가림 후), 계좌번호(마스킹된 뒤 4자리만).
- 검증: 테스트 실행 전체에 카나리 비밀 값을 주입하고, 로그·원장·API 응답·내보내기 파일을 통틀어 검색해 0건이어야 한다(불변식 I13).
- `ERROR` 로그는 결함을 주입하지 않은 시나리오에서 0건이어야 한다(e2e 하네스가 시나리오마다 확인). 예상된 실패는 `WARNING` + 이벤트로 남긴다.

### 5.6 설정

- 출처와 우선순위: 환경 변수 > env 파일(`APP_DOTENV=true`일 때만, 이미지에서는 false) > 코드 기본값. `APP_DOTENV` 자체는 프로세스 환경에서만 판정한다(파일 안의 값으로는 그 파일을 끌 수 없다). 화이트리스트(`RUNTIME_SETTING_SPECS`)에 있는 키만 `runtime_settings` 테이블이 덮어쓴다.
- 이름: 평평한 `PREFIX_NAME`. 중첩 구분자(`__`) 없음. 접두사는 `KIWOOM_`, `KIWOOM_WIRE_`, `TRADING_`, `LLM_`, `AGENT_`, `APPROVAL_`, `RISK_`, `STOPS_`, `EXEC_`, `RECONCILE_`, `MARKETDATA_`, `MARKET_`, `SCHED_`, `CONTROL_`, `SQLITE_`, `RETENTION_`, `BACKUP_`, `TELEGRAM_`, `DASHBOARD_`, `API_`, `SHUTDOWN_`, `SYSTEM_`, `SIM_`, `KIT_`, `LOG_`, `APP_`.
- **모르는 변수는 프로세스를 멈춘다**: 위 접두사로 시작하는데 카탈로그에 없는 환경 변수가 있으면 `ConfigError`(오타가 조용히 기본값이 되는 일을 막는다). 스타터킷 별칭(`KIWOOM_MODE`, `APP_KEY`, `APP_SECRET`, `APP_KEY_MOCK`, `APP_SECRET_MOCK`, `ANTHROPIC_API_KEY`)은 카탈로그에 등록된 별칭이다. 정식 이름과 그 별칭이 **둘 다 값을 가지면** `ConfigError`다(어느 쪽이 이길지가 출처마다 달라지는 일을 막는다).
- 모델: `TraderSettings`와 `ApiSettings` 두 개(`core/settings.py`)와, 둘이 물려받는 `CommonSettings`(★ 항목만. 원장 위치만 필요한 `migrate`·`cli`·healthcheck가 쓴다). 모두 `frozen`, `extra="ignore"`, `hide_input_in_errors=True`, `env_ignore_empty=True`. dict에서도 만들 수 있어야 한다(테스트·시뮬레이터: `from_mapping(values)`는 프로세스 환경과 env 파일을 읽지 않는다). import 시점 부작용 없음.
- 교차 검증(시작 시, 위반하면 78): `LLM_DEADLINE_S + 15 ≤ AGENT_DECISION_TTL_S ≤ AGENT_CYCLE_DEADLINE_S ≤ AGENT_CYCLE_INTERVAL_MIN × 60 − 30`; 모든 리스크 한도 ≤ `HARD_LIMITS`; `SHUTDOWN_BUDGET_S + 10 ≤ STOP_GRACE_PERIOD_S`; `prod`+`live` 관문; `EXEC_REPRICE_MIN_INTERVAL_S ≥ 2 × (해당 환경의 주문 TR 간격) + 2`; `LLM_DEADLINE_S + 15 ≤ RISK_MAX_ACCOUNT_AGE_S`(사이클 앞의 대사가 모델 호출 뒤 B04에서 낡지 않게); `EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN < SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN ≤ RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN`(마감 전 점검 뒤에 진입이 나가지 않게); `EXEC_UNKNOWN_ABSENCE_WINDOW_S ≥ KIWOOM_ORDER_TOTAL_TIMEOUT_S + EXEC_UNKNOWN_PROBE_INTERVAL_S`; `KIWOOM_BROKER_IMPL=kit`이면 `KIWOOM_ENV`는 `mock` 또는 `prod`. 이 밖에 설정끼리의 자명한 모순(모드가 요구하는 값의 누락, 앞뒤가 뒤집힌 범위 쌍, 받을 곳이 없는 Telegram 토큰 등)도 같은 방식으로 거부하며, 모든 위반을 한 번에 **이름과 이유로만** 보고한다(값은 싣지 않는다). 목록의 권위는 `core/settings.py`다. 재호가 규칙의 주문 TR 간격은 와이어 스위치로 덮어쓴 경우에만 설정 모델이 검사할 수 있다(기본값은 어댑터가 가진다, W-1). 덮어쓰지 않은 경우는 조립 루트가 어댑터의 값을 넣어 `TraderSettings.reprice_interval_problem(order_interval_ms)`로 검사한다.
- 비밀은 서비스별로 나뉜다: `trader`는 키움 키·LLM 키·Telegram 토큰, `api`는 대시보드 비밀번호 해시와 세션 비밀만 받는다(15.3절). `$`가 든 값은 env 파일에서 작은따옴표로 감싼다.
- 예시 파일은 `core/settings.render_env_example()`이 카탈로그에서 만든다(손으로 쓰지 않는다): 저장소 루트의 `.env.example`(전체 카탈로그, 로컬 개발용. `kiwoom-agent admin env-example`이 같은 내용을 표준 출력으로 낸다)과 서비스별 두 개(`deploy/env.example`, `deploy/env.api.example`). 서비스별 두 파일은 `deploy/compose_check.py examples --write`가 `render_env_example(모델)`의 출력에서 컨테이너가 정하는 이름 9개(`CONTAINER_OWNED`, `deploy.md` 5절)를 주석으로 바꿔 만든다. 루트 파일이 렌더러 출력과 한 글자라도 다르면 `tests/unit/core/test_settings.py`가 실패한다.

### 5.7 asyncio

| 주제 | 규칙 |
|---|---|
| 태스크 소유 | 장수 태스크는 전부 `Supervisor.spawn(name, factory, restart=…)`로 만든다. 이름은 `<component>.<role>`. `asyncio.create_task`는 `runtime/tasks.py`와 함수 안에서 끝나는 `TaskGroup` 외에는 금지. 태스크가 예기치 않게 죽으면 Supervisor가 백오프 재시작하고 `system.component_status`를 낸다. dispatcher·heartbeat가 10분에 5번 죽으면 종료 코드 70. |
| 취소 | `CancelledError`는 항상 다시 던진다. `finally`의 정리는 기한이 있어야 한다. |
| **주문 전송은 취소되지 않는다** | 주문 POST는 자기 태스크에서 돌고, 호출자가 취소되어도 그 태스크는 계속되어 결과를 원장에 기록한다(호출자는 분리될 뿐이다). 종료 시에도 자체 기한(`KIWOOM_ORDER_TOTAL_TIMEOUT_S`)까지 기다린다. |
| 기한 | 외부 대기는 전부 `clock.wait_for`. 여러 단계에 걸친 기한은 절대 시각 `deadline_at`으로 넘긴다. 전송 계층 라이브러리 타임아웃은 그보다 짧거나 같다. |
| 블로킹 금지 | 루프에서 동기 I/O·CPU 작업 금지. 스레드로 보내는 것은 SQLite(`storage/`), 킷의 동기 호출(`starterkit/adapter.py`, 동기 킷 에이전트는 `llm/kit_model.py`가 기본 executor로 한 번에 하나씩), scrypt(`api/auth.py`)뿐. 토큰 캐시 파일의 원자적 쓰기(수백 바이트)는 예외로 동기 허용. 또 하나의 예외: `reporting/invariants.py`의 읽기 전용 원장 검사(표준 `sqlite3`, `mode=ro`)와 `reporting/export.py`의 내보내기 파일 쓰기는 폐장 뒤 작업(`close`, `eod_report`)과 `report.export` 명령에서만 돌므로 루프에서 동기로 실행해도 된다 — 불변식 하나, 파일 하나마다 `await asyncio.sleep(0)`으로 양보한다. |
| 락 | `asyncio.Lock`을 쥔 채 네트워크를 기다리지 않는다. 예외 두 가지: 종목별 주문 락(`OrderManager`, 한 종목의 제출·취소 순서 보장), 토큰 단일 비행. |
| 큐 | 모든 큐는 유한하고 넘칠 때의 정책이 정해져 있다. WS 프레임은 두 큐로 나눈다: 주문·잔고 프레임 큐는 버리지 않고(가득 차면 reader가 기다린다), 시세 프레임 큐는 종목별 최신값으로 합친다(coalesce). |
| WebSocket | 연결당 reader 태스크 1개. reader는 파싱·큐 적재만 한다. |
| 이벤트 버스 | **깨우는 신호일 뿐이다.** 구독자는 버스 payload로 판단하지 않고 원장을 다시 읽는다(level-triggered). 커밋 후, 커밋 순서대로, 구독자별 유한 큐(1000)와 전용 태스크로 전달. 한 구독자의 예외·지연은 다른 구독자를 막지 않는다. 넘치면 가장 오래된 것을 버리고 경고 — 원장이 진실이므로 잃는 것은 지연뿐이다. |
| 종료 | 하나의 순서, 하나의 예산(7.7.3절). |

### 5.8 데이터베이스 접근

| 주제 | 규칙 |
|---|---|
| 연결 | 프로세스마다 원장 쓰기 연결 1개(+`asyncio.Lock`)와 읽기 연결 1개(`mode=ro`, `query_only=ON`). `api`는 SSE 꼬리 전용 읽기 연결 1개를 더 가진다. 체크포인트 파일은 전용 연결(원장 연결과 절대 공유하지 않는다). 연결은 주입된 `connect` 호출체로 만든다(기본 `aiosqlite.connect`, 가상 시계에서는 `tracked_connect`). |
| PRAGMA | 연결마다 순서대로: `busy_timeout=5000` → `journal_mode` 확인(`wal`이 아니면 거부; WAL 전환은 `migrate`가 1회) → `synchronous=NORMAL` → `foreign_keys=ON` → `temp_store=MEMORY` → (읽기 전용이면 `query_only=ON`) → (`api` 쓰기 연결이면 authorizer). |
| 트랜잭션 | `isolation_level=None` + `BEGIN IMMEDIATE`. `Database.write(fn, *, durable=False, critical=False)`가 유일한 쓰기 입구. 롤백은 `asyncio.shield`. `SQLITE_BUSY`일 때만 클로저 전체를 재시도(일반 2회, `critical` 8회; 0.05/0.2/0.8초). |
| 내구성 쓰기 | `durable=True`는 그 트랜잭션만 `synchronous=FULL`로 커밋한다. 쓰는 곳은 정확히 네 종류이고 전부 trader의 쓰기다: 주문 선기록(2회), 취소 선기록, 거래 상태 변경, 종료 동결과 그 기록(7.7.3절 T6). `TRADER` 역할이 아닌 연결에서 주면 `ContractError`다. `api`와 CLI의 명령 삽입은 보통 커밋이다: 프로세스가 죽어도 남고, 호스트의 전원이 나갔을 때만 마지막 커밋을 잃을 수 있다. |
| 트랜잭션 안에서 금지 | 네트워크 대기, 다른 락 획득, 원장 문장 이외의 모든 await. 목표 20 ms 미만. 100 ms 초과는 `db_tx_slow` 경고, 테스트에서는 1000 ms 초과가 실패. |
| 작성자 | 테이블마다 쓰는 프로세스는 하나(9절). `api`는 `commands`(삽입), `audit_log`(삽입), `auth_sessions`, 자기 `heartbeats` 행만 쓴다. `storage/guard.py`의 authorizer가 그 밖의 쓰기를 `WriteNotAllowedError`로 막는다. |
| 이벤트 | 상태를 바꾸는 트랜잭션은 **같은 트랜잭션에서** `EventWriter.append(tx, NewEvent)`를 부른다. Telegram 알림 규칙이 있는 이벤트는 같은 트랜잭션에서 outbox에 들어간다. 버스 발행은 `tx.after_commit`. |
| 멱등·경쟁 | 삽입은 `ON CONFLICT DO NOTHING` + `rowcount`. 상태 전이는 CAS(`UPDATE … WHERE id=? AND state=?` + `rowcount == 1`), 실패는 `StaleStateError`. 전이의 정당성은 `core/transitions.apply()`로 먼저 검사한다. |
| 스키마 | `STRICT` 테이블, CHECK 제약, 명시적 컬럼 목록(`SELECT *` 금지), 시간은 27자 UTC 텍스트, 원화는 INTEGER, 비율은 TEXT. SQL은 SQLite 3.46 문법까지. |
| 페이지네이션 | keyset(정수 키 내림차순) + 불투명 base64url 커서. 기본 50, 최대 200. |
| 백업 | `Connection.backup()` → `integrity_check` → sha256 → 원자적 교체. 온라인 `VACUUM` 금지. 볼륨은 읽는 쪽도 읽기-쓰기로 마운트(WAL), 로컬 디스크만. |

### 5.9 테스트

1. 계층: L0 정적 가드 → L1 단위(`tests/unit/<package>/`) → L2 계약(`tests/contract/`) → L3 통합(`tests/integration/`, 실소켓·실 APScheduler·두 OS 프로세스·SIGKILL) → L4 E2E(`tests/e2e/`, 시나리오 S01~S20) → L5 Docker(이미지 빌드, 런타임 이미지 안의 저장소 테스트, compose 스모크).
2. 금지: 실제 네트워크(루프백만, `testkit/guards.py`가 소켓 연결을 감시), 벽시계 대기(`@virtual` 또는 수동 `VirtualClock`), 고정 포트(항상 포트 0), `tmp_path` 밖의 SQLite, property-based 라이브러리, ORM, 디렉터리별 `conftest.py`.
3. 고정 날짜: `D0 = 2026-12-23`(정상일), `D_LATE_OPEN = 2027-01-04`(10시 개장), `D_HOLIDAY = 2026-12-25`, `D_LAST = 2026-12-30`, `D_SAT = 2026-12-26`. 단위 테스트 CI는 `TZ=Pacific/Kiritimati`로 돌려 지역 시간 의존을 잡는다.
4. 환경: 테스트는 프로젝트 접두사의 환경 변수를 지우고 시작한다. `filterwarnings = error`. 태스크·스레드·연결 누수는 `testkit/pytest_plugin.py`의 자동 픽스처가 테스트마다 검사한다.
5. 테스트는 테이블·컬럼 이름을 직접 쓰지 않는다. `testkit/ledger_views.py`만 안다(스키마가 바뀌어도 한 곳만 고친다).
6. 상태 기계는 전이표 전수 테스트(표의 모든 행 + 표에 없는 모든 조합이 `IllegalTransition`).
7. 완료 정의: `kiwoom-agent sim day`(2026-12-23, seed 20261223, `normal_day`, `LLM_MODE=rules`)가 60초 안에 불변식 I1~I14 위반 0건으로 끝나고, 같은 seed로 두 번 돌렸을 때 원장 요약 해시가 같다(14.4절).

### 5.10 재시도 소유권 (호출 유형마다 소유자는 하나)

| 호출 유형 | 유일한 소유자 | 시도 횟수 | 대기 | 다른 계층의 설정 |
|---|---|---|---|---|
| 키움 조회 TR(페이지 단위) | `CallRunner` | 최대 3 (미도달·애매·5xx·유량·1687) | 0.5 → 1 → 2초 + 지터(주입 RNG), 유량은 학습된 간격만큼, 1687은 2초; 호출자 기한 안에서만 | httpx 전송 `retries=0`; 작업(job) 재시도 없음(다음 슬롯이 재시도); 킷 내부 재시도는 꺼야 함 |
| 키움 주문 POST(매수·매도) | `OrderManager`(전송은 `CallRunner` 주문 차선, 자동 재시도 0) | 1회 전송. 추가는 두 경우뿐: `BrokerNotSent`면 1회 재전송(`not_sent_resends ≤ 1`. 사유가 `limiter_timeout`·`gate_closed`면 재전송하지 않는다); 8005·8031·8103 본문 코드면 재인증 후 1회 재전송(`reauth_resend_used`) | limiter 간격 | 유량 거부(429·1700)는 재전송하지 않는다(`KIWOOM_WIRE_ORDERS_RESEND_ON_RATE_LIMIT=false`). 애매하면 `UNKNOWN`. LangGraph·작업·명령 계층은 재시도하지 않는다 |
| 키움 취소 POST | `execution/cancels.py` | **전송된 시도** 최대 3(요청이 나갔을 수 있는 시도만 센다: 접수·거부·애매). 미전송이 증명된 시도는 세지 않고 간격을 두고 다시 보낸다. 애매한 결과 뒤에는 **미체결을 먼저 다시 조회**하고, 아직 살아 있을 때만 재전송. kill·선점·운영자·마감 취소는 자기가 보낸 시도만 세므로, 앞선 자동 취소가 상한을 다 쓴 주문에도 새로 나간다(앞선 시도의 결과를 모르면 이때도 조회가 먼저다) | limiter 간격 | `CallRunner` 자동 재시도 0 |
| 토큰 발급 | `TokenManager` | 발급 간격(`KIWOOM_WIRE_TOKEN_MIN_ISSUE_INTERVAL_S`=600)당 1회. 치명 코드면 래치 | 간격 도장은 **전송 전에** 찍는다 | `CallRunner`·limiter 밖 |
| WebSocket 연결·LOGIN | `KiwoomRealtime` | 무한. 1, 2, 5, 10, 30초 상한 + 지터. 60초 안에 5번 실패하면 60초 쉰다 | | `websockets` 자체 재연결 미사용 |
| LLM 호출 | `DecisionModel` 어댑터 | 1 + 최대 1회 동일 재전송(스키마 실패·429·5xx·연결 오류, 남은 예산 ≥ `LLM_RETRY_MIN_BUDGET_S`) | 즉시 | SDK `max_retries=0`; 노드 `RetryPolicy` 없음; 사이클 재시도 없음 |
| LangGraph 노드 | 없음 | 0 | | 실패는 `finalize`로 라우팅(`FAILED`) |
| 일정 작업 | 없음 | 0 | | 작업별 misfire 정책, 다음 슬롯 |
| 명령 실행 | 없음 | 0 | | `trading.kill`, `trading.pause`만 재시작 후 재실행(`rerun_on_restart`) |
| Telegram 송신 | `OutboxWorker` | 최대 `TELEGRAM_MAX_ATTEMPTS`(8). 긴급(`critical`) 알림은 횟수로 버리지 않고 만료될 때까지 다시 보낸다 | 429는 `retry_after + 0.5`초, 그 외 지수 백오프(상한 300초) | httpx 재시도 0 |
| Telegram 수신(getUpdates) | `Poller` | 무한 | 1 → 30초 백오프 | |
| SQLite 쓰기 | `Database.write` | `SQLITE_BUSY`에서만 2회(critical 8회) | 0.05/0.2/0.8초 | `busy_timeout=5000` |
| 대시보드 GET | TanStack Query | 1회 재시도 | | 변경 요청은 자동 재시도 없음(`Idempotency-Key`로 수동 재시도가 안전) |
| SSE 연결 | 스트림 컨트롤러 | 무한 | 브라우저 재연결 + 수동 재연결(1 → 15초) | 5초 무프레임 워치독 |

---

## 6. 도메인 계약 개요

정확한 필드 목록과 시그니처는 `src/kiwoom_agent/core/`가 최종 권위다. 아래 표는 설계 결정을 남김없이 고정한다. 표기 규칙: **도메인 상태 기계의 값은 대문자**, 제어 평면 행의 상태(명령·알림·heartbeat 등)는 소문자.

### 6.1 Enum

| Enum | 멤버 |
|---|---|
| `KiwoomEnv` | `sim`, `mock`, `prod` |
| `TradingMode` | `live`, `paper` |
| `LlmMode` | `llm`, `rules`, `off` |
| `LlmProvider` | `anthropic`, `openai_compat`, `kit` |
| `ApprovalMode` | `auto`, `manual`, `manual_above` |
| `BrokerImpl` | `kiwoom`, `kit` |
| `CanaryMode` | `auto`, `on`, `off` |
| `ViExitPolicy` | `defer`, `limit` |
| `ClockKind` | `system`, `scaled`, `virtual` |
| `Side` | `BUY`, `SELL` |
| `OrderType` | `LIMIT`, `MARKET` |
| `Market` | `KOSPI`, `KOSDAQ` |
| `InstrumentClass` | `STOCK`, `ETF`, `ETN` |
| `SessionPhase` | `CLOSED_DAY`, `PRE_OPEN`, `OPENING_AUCTION`, `CONTINUOUS`, `CLOSING_AUCTION`, `POST_CLOSE` |
| `DayKind` | `normal`, `late_open`, `early_close`, `special`, `weekend`, `holiday`, `year_end_closed`, `manual_closed` |
| `TradingState` | `RUNNING`, `PAUSED`, `HALTED`, `KILLED` |
| `StateReason` | `operator`, `startup`, `fresh_ledger`, `market_not_open`, `daily_loss`, `consecutive_losses`, `drawdown`, `reconcile_mismatch`, `execution_fault`, `order_path_fault`, `broker_auth`, `ledger_fault`, `crash_loop`, `calendar_missing`, `operator_kill`, `account_mismatch` |
| `IntentSource` | `AGENT`, `STOP`, `MANUAL`, `EOD`, `RECOVERY` |
| `IntentPurpose` | `ENTRY`, `EXIT_DISCRETIONARY`, `EXIT_PROTECTIVE`, `EXIT_MANUAL`, `EXIT_EOD` |
| `IntentState` | `RISK_REJECTED`, `AWAITING_APPROVAL`, `APPROVED`, `DENIED`, `EXPIRED`, `CANCELED`, `SHADOWED`, `SUBMITTING`, `DONE` |
| `IntentResult` (`DONE`일 때) | `FILLED`, `PARTIALLY_FILLED`, `UNFILLED`, `BROKER_REJECTED`, `NOT_SENT` |
| `OrderState` | `PENDING_SUBMIT`, `SUBMITTING`, `SUBMITTED`, `PARTIALLY_FILLED`, `CANCEL_PENDING`, `UNKNOWN`, `FILLED`, `CANCELED`, `REJECTED`, `EXPIRED`, `NOT_SENT` |
| `OrderAttribution` | `certain`, `adopted`, `ambiguous`, `late_adopted` |
| `CancelReason` | `STALE`, `TTL`, `REPRICE`, `EOD`, `PREEMPT`, `OPERATOR`, `KILL`, `SHUTDOWN`, `DUPLICATE` |
| `OrderActionState` | `PENDING`, `SENDING`, `ACKED`, `REJECTED`, `UNKNOWN`, `NOT_SENT`, `CONFIRMED`, `MOOT` |
| `FillKind` / `FillSource` | `EXEC`, `ADJ` / `ws`, `rest`, `recovery`, `rest_trueup`, `eod_audit` |
| `FeeTaxSource` | `estimated`, `broker`, `missing` |
| `Delivery` / `OrderFailureKind` | `NOT_SENT`, `AMBIGUOUS`, `RESPONDED` / `REJECTED`, `NOT_SENT`, `REAUTH`, `UNKNOWN` |
| `SubmitResult` | `SUBMITTED`, `ALREADY_HANDLED`, `BLOCKED`, `REJECTED`, `NOT_SENT`, `UNKNOWN`, `PENDING` |
| `RiskStage` / `RiskDecision` / `RuleOutcome` | `GATE`, `PRESUBMIT` / `APPROVE`, `APPROVE_REDUCED`, `REJECT` / `PASS`, `CLAMP`, `REDUCE`, `REJECT`, `SKIP` |
| `PriceStyle` | `MARKETABLE_LIMIT`, `PASSIVE_LIMIT`, `EXIT_NORMAL`, `EXIT_URGENT` |
| `ApprovalStatus` | `pending`, `approved`, `denied`, `expired`, `canceled` |
| `RunKind` / `RunStatus` | `cycle`, `manual` / `RUNNING`, `WAITING_APPROVAL`, `DONE`, `FAILED`, `SKIPPED`, `ABANDONED` |
| `SkipReason` | `llm_mode_off`, `trading_killed`, `not_in_session`, `account_stale`, `market_data_stale`, `llm_budget_exhausted`, `nothing_to_decide`, `no_material_change` |
| `DecisionStatus` | `OK`, `TIMEOUT`, `REFUSED`, `TRUNCATED`, `SCHEMA_FAILED`, `INVALID_OUTPUT`, `EMPTY_OUTPUT`, `UNEXPECTED_STOP`, `RATE_LIMITED`, `REQUEST_REJECTED`, `API_ERROR`, `CONNECTION_ERROR`, `CANCELLED`, `DISABLED`, `BREAKER_OPEN`, `STALE_DISCARDED`, `INTERNAL_ERROR` |
| `DecisionRecordStatus` / `ItemResult` | `OK`, `HOLD_FALLBACK` / `ACCEPTED`, `CLAMPED`, `REJECTED`, `IMPLICIT` |
| 모델 출력 닫힌 집합 | `Conviction`: `low`, `medium`, `high` · `SizeBucket`: `quarter`, `half`, `full` · `EntryStyle`: `marketable_limit`, `passive_limit` · `HoldingActionKind`: `HOLD`, `TIGHTEN_STOP`, `REDUCE_HALF`, `EXIT` · `MarketView`: `risk_on`, `neutral`, `risk_off` · `DataQuality`: `ok`, `stale_or_missing`, `inconsistent` · `EvidenceTag`: `trend`, `breakout`, `pullback`, `momentum`, `volume`, `vwap`, `orderbook`, `regime`, `stop_near`, `target_near`, `cost`, `time_in_trade`, `data_quality` |
| `PlanState` / `StopKind` / `StopTrigger` / `PlanOrigin` | `ACTIVE`, `EXITING`, `CLOSED` / `initial`, `tightened`, `breakeven`, `trailing` / `stop_loss`, `take_profit`, `time_stop` / `decision`, `default`, `manual` |
| `PositionOrigin` | `AGENT`, `EXTERNAL` |
| `ReconcileScope` / `ReconcileOutcome` / `DiffSeverity` | `ORDERS`, `POSITIONS`, `FULL`, `EOD` / `CLEAN`, `HEALED`, `BLOCKING`, `FAILED` / `info`, `warning`, `blocking` |
| `SymbolBlockReason` / `BlockScope` | `UNKNOWN_ORDER`, `FOREIGN_ORDER`, `POSITION_MISMATCH`, `UNEXPECTED_POSITION`, `SIDE_MISMATCH`, `FILL_EXCESS`, `LATE_ADOPTION`, `AMBIGUOUS_ADOPTION`, `TRIPWIRE`, `SYMBOL_REJECTED`, `OPERATOR` / `ALL`, `ENTRY` |
| `WsState` | `DISCONNECTED`, `CONNECTING`, `LOGGING_IN`, `REGISTERING`, `LIVE`, `BACKOFF`, `SUSPENDED`, `CLOSED` |
| `CommandStatus` / `CommandSource` | `pending`, `running`, `succeeded`, `failed`, `rejected`, `expired` / `dashboard`, `telegram`, `cli`, `system` |
| `Severity` | `debug`, `info`, `notice`, `warning`, `error`, `critical` |
| `ComponentStatus` | `starting`, `ok`, `degraded`, `down`, `stopping`, `stopped`, `disabled` |
| `JobTrigger` / `JobRunStatus` | `schedule`, `catch_up`, `manual`, `boot`, `virtual` / `running`, `ok`, `skipped`, `error`, `missed`, `interrupted` |
| `NotificationStatus` | `pending`, `sending`, `sent`, `failed`, `dropped` |
| `CallPriority` | `HIGH`(주문·취소·해소·보호 청산용 시세), `NORMAL` |

표는 핵심 enum만 싣는다. 전체 목록과 값의 권위는 `core/enums.py`이고, 값은 `tests/unit/core/test_enums.py`의 스냅숏이 고정한다(값은 SQLite와 브라우저에 그대로 나간다). 표에 없는 닫힌 집합도 거기에 있다: 전이 계기(`IntentTrigger`, `OrderTrigger`, `OrderActionTrigger`, `ApprovalTrigger`, `RunTrigger`, `PlanTrigger`, `WsTrigger`, `TradingTrigger`) · 사유(`IntentReason`, `OrderReason`) · 대사(`ReconcileTrigger`, `DiffCode`, `DiffAction`, `DiffResolveAction`, `ForeignOrderStatus`, `AdjustmentKind`) · 명령(`CommandErrorCode`, `ConfirmLevel`, `ResolveAction`, `CancelScope`, `FlattenScope`, `ApprovalVerdict`) · 운영(`JobId`, `ProcessKind`, `ArtifactKind`, `ResourceKind`, `ConfigWarningCode`, `AuditOutcome`, `NotificationOp`, `TelegramRule`, `CallLane`) · 시장(`BarInterval`, `QuoteSource`, `ViState`, `InstrumentFlag`, `CalendarYearStatus`, `OpenEvidenceKind`, `WatchRole`, `RateSource`, `RateConfidence`, `Rounding`, `OrderEventKind`, `OrderActionKind`) · 판단·보호(`CycleMode`, `RunOutcome`, `DecisionAction`, `DecisionItemKind`, `OutcomeHorizon`, `ExitUrgency`, `Trend`, `SizeConstraint`, `TightenReject`, `PlanEventKind`, `ReportBlockKind`) · 설정(`InitialState`, `LogFormat`, `CookieSecure`, `LlmEffort`, `LlmCacheTtl`, `LlmJsonMode`, `LlmFallbacks`, `SettingKind`, `SettingSource`, `LooserIs`).

### 6.2 도메인 모델

모든 모델은 `frozen` Pydantic 모델이며 5.2절의 타입 규칙을 따른다. 키움 필드명은 어디에도 없다.

| 모델 | 목적 | 핵심 필드 | 불변식 |
|---|---|---|---|
| `Instrument` | 종목 기준 정보 | `symbol`(6자), `name`, `market`, `instrument_class`, `tradable`, `flags`(관리·경고·정지 등 정규화된 집합), `prev_close`, `upper_limit`, `lower_limit`, `as_of` | `symbol`은 접두·접미가 제거된 6자 코드 |
| `Quote` | 최신 체결가 | `symbol`, `price`, `prev_close`, `change_pct`, `volume`, `turnover_krw`, `at`, `received_at`, `source`(`ws`\|`rest`) | `price > 0`; 0이거나 제한폭 밖이면 만들지 않고 종목을 stale로 표시 |
| `BookTop` | 최우선 호가 | `symbol`, `bid1`, `ask1`, `bid1_qty`, `ask1_qty`, `at`, `received_at` | `0 < bid1 < ask1` |
| `Bar` | 봉 | `symbol`, `interval`(`1m`\|`1d`), `start_at`, OHLC, `volume`, `turnover_krw`, `complete` | 형성 중인 봉은 `complete=false` |
| `SymbolStatus` | 주문 가능 상태 | `symbol`, `vi_hold_until`, `halted`, `stale`, `last_tick_at` | `orderable = not halted and now ≥ vi_hold_until` |
| `MarketDay` / `SessionInstants` | 캘린더 행 / 그날의 시각 | `date`, `is_open`, `kind`, `open_time`, `close_time` / 5.1절의 시각들 | 닫힌 날은 시각이 없다 |
| `FeeRate` / `TaxRate` / `CostEstimate` | 비용 일정과 추정 | `env`, `instrument_class`, `side`, `rate`, `rounding`, `effective_from/to`, `confidence` / `market`, `rate`, `effective_from`, `effective_to` / `round_trip_pct`, 구성 요소 | 세율은 `effective_to`를 넘겨 조용히 연장하지 않는다. 그 날짜에 유효한 행이 없으면 알려진 행 중 가장 보수적인(가장 높은) 값 + 매일 경고, 행이 하나도 없으면 진입 거부(`cost_schedule_missing`) |
| `WatchPlan` / `WatchReport` | 실시간 등록 계획 | 우선순위별 종목(P0 보유, P1 국면 대용, P2 후보, P3 나머지) / 등록·탈락·거부 목록 | 총 종목 수 ≤ `KIWOOM_WIRE_WS_MAX_SYMBOLS` |
| `AccountSnapshot` | 한 번의 완전한 계좌 조회 | `snapshot_id`, `broker_as_of`, `deposit_krw`, `orderable_krw`, `orderable_cash_only_krw`, `d2_estimated_krw`, `unsettled_debt_krw`, `holdings[]`, `equity_krw`, `complete` | **전부-아니면-전무**: 모든 TR의 모든 페이지가 성공해야 생성 |
| `Holding` | 브로커가 본 보유 | `symbol`, `qty`, `sellable_qty`, `avg_cost`, `eval_price` | |
| `Position` | 원장의 포지션 | `symbol`(PK), `position_id`, `qty`, `cost_basis_krw`, `avg_cost`, `buy_fee_pool_krw`, `realized_pnl_today_krw`, `origin`, `broker_qty`, `broker_sellable_qty`, `broker_seen_at` | 행은 지우지 않는다. `qty ≥ 0`. `qty`가 0→양수일 때 새 `position_id` |
| `PositionPlan` | 보호 계획 | `position_id`(PK), `symbol`, `state`, `plan_version`, `origin`, `stop_price`, `stop_kind`, `tp_price`, `high_water`, `time_stop_date`, `entry_cost_pct` | 보유 수량 > 0이면 `ACTIVE` 또는 `EXITING` 계획이 정확히 1개(오늘의 가격을 몰라 기본 계획을 미룬 동안만 0개) |
| `IntentDraft` | 의도 초안 | `intent_id`, `source`, `purpose`, `symbol`, `side`, `requested_qty`(없으면 사이징), `size_bucket`, `stop_loss_pct`, `take_profit_pct`, `price_style`, `ref_price`, `valid_until`, `run_id`, `decision_item_id`, `rationale_ko` | `ENTRY`는 `BUY`만, `EXIT_*`는 `SELL`만 |
| `PricePolicy` | 가격·재호가 정책(의도에 실려 간다) | `style`, `limit_price`, `ttl_s`, `reprice_after_s`, `max_reprices`, `final_market` | 매수는 `final_market=false` |
| `OrderIntent` | 저장된 의도 | `intent_id`(PK), 초안 필드, `state`, `result`, `qty`, `price_policy`, `reserved_cash_krw`, `reserved_qty`, `requires_approval`, `valid_until`, `state_reason`, `trade_date` | `APPROVED`이고 `valid_until > now`일 때만 청구 가능 |
| `RuleResult` / `RiskVerdict` | 규칙 한 줄 / 판정 | `rule_id`, `outcome`, `observed`, `limit`, `note_ko` / `intent_id`, `stage`, `decision`, `reason_code`, `rules[]`, `qty`, `price_policy`, `requires_approval`, `cost_pct` | 모든 규칙을 평가한다(단락 없음). 판정은 저장된다 |
| `ProposeResult` | `propose` 결과 | `intent_id`, `state`, `created`(bool), `reason_code` | 같은 `intent_id` 재호출은 `created=false`로 현재 상태 반환 |
| `Order` | 주문 한 건 | `id`, `client_key`, `intent_id`, `seq`, `trade_date`, `symbol`, `side`, `order_type`, `qty`, `limit_price`, `purpose`, `state`, `state_reason`, `attribution`, `needs_operator`, `broker_order_no`, `filled_qty`, `filled_amount_krw`, `canceled_qty`, `fee_krw`, `tax_krw`, `fee_tax_source`, `not_sent_resends`, `reauth_resend_used`, `reprice_count`, `sent_at` | `filled_qty + canceled_qty ≤ qty`. 종목당 살아 있는 주문은 1개(부분 유일 인덱스) |
| `OrderAction` | 취소 시도 | `id`, `order_id`, `action`(`CANCEL`), `attempt`, `reason`, `state` | 주문당 진행 중 취소는 1개 |
| `Fill` | 체결 | `id`, `order_id`, `kind`, `cum_qty_after`, `qty`, `price`, `amount_krw`, `broker_exec_no`, `source`, `price_estimated`, `fee_krw`, `tax_krw`, `realized_pnl_krw`, `executed_at` | `UNIQUE(order_id, cum_qty_after)`(EXEC), `UNIQUE(order_id, broker_exec_no)`, 주문당 `ADJ` 1개 |
| `OrderAck` / `CancelAck` | 브로커 접수 응답 | `broker_order_no`, `accepted_at`, `raw_action_text` / `broker_order_no`, `orig_order_no`, `canceled_qty` | 주문번호는 불투명 문자열(정수 변환·길이 검사 금지) |
| `BrokerOrder` / `BrokerFill` | 브로커 조회 행 | `broker_order_no`, `orig_order_no`, `symbol`, `side`, `qty`, `price`, `remaining_qty`, `filled_qty`, `order_time` / `broker_order_no`, `exec_no`, `cum_filled_qty`, `avg_price`, `fee_krw`, `tax_krw` | |
| `ReconcileRun` / `ReconcileDiff` | 대사 실행과 차이 | `scope`, `trigger`, `outcome`, `started_at`, `finished_at` / `code`, `severity`, `symbol`, `order_id`, `ledger_json`, `broker_json`, `action`, `resolved_at` | `blocking` 차이가 열려 있으면 해당 범위 진입 차단 |
| `SymbolBlock` | 종목 차단 | `symbol`, `reason`, `scope`, `created_at`, `cleared_at` | |
| `EquityPoint` | 평가 자산 한 점 | `at`, `equity_krw`, `cash_krw`, `exposure_krw`, `realized_today_krw`, `unrealized_krw` | |
| `AgentRun` | 사이클 한 회 | `run_id`, `kind`, `trade_date`, `slot`, `status`, `skip_reason`, `snapshot_id`, `decision_id`, `outcome`, `started_at`, `finished_at`, `timings` | `(trade_date, kind, slot)` 유일 |
| `CycleContext` | 모델에 보여 준 입력 | `snapshot_token`, 계좌 요약, 시장 국면, 보유 표(`H01`…), 후보 표(`C01`…), 피처, 비용, 제약(`entries_allowed`, 남은 진입 수) | 종목 코드는 표에 있지만 **모델 출력에는 후보 슬롯만** 허용 |
| `CycleRequest` | 판단 요청 | `run_id`, `snapshot_id`, `snapshot_token`, `context`, `day_block`, `deadline_s` | |
| `CycleDecision` / `EntryProposal` / `HoldingAction` | 모델 출력(와이어 스키마) | `snapshot_id`, `market_view`, `data_quality`, `holdings[]`, `entries[]`, `no_entry_reason_ko`, `summary_ko` / `slot`, `conviction`, `size_bucket`, `entry_style`, `stop_loss_pct`, `take_profit_pct`, `expected_move_pct`, `max_hold_days`, `thesis_ko`, `invalidation_ko`, `evidence[]` / `slot`, `action`, `new_stop_loss_pct`, `reason_ko`, `evidence[]` | 모든 키 필수, 선택은 `X \| None`, dict·tuple·set·Any·재귀 없음, 수치 범위 제약은 스키마가 아니라 검증기에서 |
| `ModelCall` / `DecisionOutcome` | 제공자 요청 1건 / 판단 결과 | `provider`, `model`, `status`, 토큰 수, `cost_usd_micros`, `latency_ms`, `prompt_version`, `request_hash`, `user_text`, `response_text` / `status`, `value`, `calls[]`, `model_name`, `error` | 요청 1건 = `llm_calls` 1행 |
| `DecisionRecord` / `DecisionItem` | 저장된 판단 | `decision_id`, `run_id`, `status`, `fallback_reason`, `summary_ko`, `valid_until` / `item_id`, `kind`(E\|H), `slot`, `symbol`, `result`, `reject_reason`, 원본·정규화 값, `intent_id` | 모든 AGENT 의도는 근거가 있는 항목 1개에 연결 |
| `ApprovalRequest` | 승인 요청 | `approval_id`, `approval_no`, `intent_id`, `run_id`, `status`, `nonce`, `summary_ko`, `est_cost_krw`, `requested_at`, `expires_at`, `resolved_at`, `resolved_by` | 의도당 1개. 상태 변경은 CAS 한 문장뿐 |
| `TradingStateRecord` | 거래 상태 | `state`, `reasons[]`, `prev_state`, `changed_at`, `changed_by`, `version` | `version`은 변경마다 +1 |
| `CommandRecord` | 명령 | `id`, `type`, `payload`, `priority`, `status`, `source`, `actor`, `idempotency_key`, `created_at`, `expires_at`, `result`, `error_code` | `(source, idempotency_key)` 유일 |
| `Heartbeat` | 컴포넌트 생존 | `component`, `process`, `status`, `seq`, `wall_at`, `clock_now`, `clock_kind`, `clock_speed`, `detail` | `wall_at`은 벽시계, `clock_now`는 업무 시계 |
| `Notification` | outbox 행 | `kind`, `priority`, `dedupe_key`, `text_html`, `reply_markup`, `status`, `attempts`, `next_attempt_at`, `expires_at`, `approval_id` | `(chat_id, dedupe_key)` 유일 |
| `JobSpec` / `JobSlot` / `JobRun` | 일정 정의·슬롯·실행 기록 | `job_id`, 가드, `misfire_grace_s`, `timeout_s` / `due`, `job_id` / `run_key`, `status`, `skip_reason` | `run_key` 유일 → 슬롯당 최대 1회 |
| `AuditEntry` / `Artifact` | 감사 행 / 생성 파일 | `actor`, `action`, `target`, `ip`, `at` / `kind`, `rel_path`, `sha256`, `size_bytes` | |

표는 핵심 모델만 싣는다. 필드 목록의 권위는 `core/models_*.py`다. 표에 없는 것: 포트가 주고받는 묶음(`OrderRequest`, `CancelRequest`, `OpenOrdersSnapshot`, `FillsSnapshot`, `CashBalance`, `HoldingsSnapshot`, `AccountIdentity`, `RiskView`, `CancelAllOutcome`, `RecoveryReport`, `TightenResult`, `StoredDecision`, `QuoteBatch`, `OpenEvidence`, `EffectiveConfig`), 집계 행(`LlmUsage`: 거래일·제공자·모델별 호출 수·토큰·비용), 저장 행(`BrokerCallLog`, `WsFrameLog`, `ProcessStart`, `PromptVersion`, `DailySummary`, `DailyReport`, `LedgerAdjustment`, `ForeignOrder`, `ContextSnapshot`, `OutcomeLabel`, `PositionPlanEvent`, `AuthSession`), 부분 갱신 값(`*Patch`: CAS와 함께 바꿀 필드만 담는다), 조회 조건(`*Filter`), 목록 한 쪽(`Page`). `OrderAck`·`CancelAck`는 그 시도의 호출 기록 `call`(`BrokerCallLog`)을 싣고 브로커 예외는 `call_log`로 싣는다(주문 결과 트랜잭션이 `broker_calls` 행을 함께 쓰게, 6.5절). `RiskVerdict.halt_reason`은 계좌 수준 한도 위반이라 호출자가 거래를 멈춰야 할 때의 사유다.

### 6.3 브로커 쪽 포트 (`core/ports_broker.py`)

| 포트 | 목적 | 메서드(의도) | 오류 동작 |
|---|---|---|---|
| `BrokerPort` | 브로커 REST 전체. 구현: `KiwoomBroker`, `StarterKitBroker`, 테스트용 가짜 | 세션: `ensure_session()`(토큰 유효. 수준 B는 6.6절의 서버 증명까지), `account_identity()`(계좌 지문) · 시세: `get_quote(symbol)`, `get_book(symbol)`, `get_minute_bars(symbol, n)`, `get_daily_bars(symbol, n)`, `list_instruments(market)` · 주문: `place_order(request, *, may_send=None)`, `cancel_order(request)`, `list_open_orders(symbol=None)`, `list_fills_today(symbol=None)`, `list_order_history(trade_date)` · 계좌: `get_cash()`, `get_holdings()` · `aclose()` | 5.4절의 브로커 오류만 던진다. 조회는 **전 페이지 완결 아니면 예외**. 주문 메서드는 내부 재시도 없이 HTTP 1회. 시도마다 `broker_calls` 1행. `account_identity`는 `KIWOOM_WIRE_ACCOUNT_GUARD=false`이거나 구현체가 계좌 확인 TR을 못 부르면 `NotSupported`(그때의 지문은 7.7.1절의 대체 규칙) |
| `CallRunnerPort` | 구현체와 무관한 유량·재시도·차단 | `run_query(api_id, send, *, deadline_at, priority)`, `run_order(api_id, send, *, deadline_at)`, `learned_limits()`, `clock_skew_s()`(서버 시각 − 우리 시각, 못 쟀으면 `None`) | `run_query`는 5.10절 정책으로 재시도. `run_order`는 화이트리스트 검사 후 정확히 1회 전송하고 `Delivery` 분류가 붙은 결과 또는 예외를 돌려준다 |
| `RealtimePort` | WebSocket 세션 1개 | `start(sinks)`, `stop()`, `set_subscriptions(plan) -> WatchReport`, `state()` | 예외를 밖으로 내지 않는다. 상태 변화는 `sinks.on_state_change`. 끊기면 자체 백오프로 재연결하고 로컬 상태에서 다시 LOGIN·REG |
| `RealtimeSinks` | 실시간 수신처 묶음 | `on_quote`, `on_book`, `on_order_event`, `on_balance_event`, `on_session_code`, `on_vi`, `on_state_change` | 동기 콜백. 블로킹 금지(큐 적재만) |
| `WsConnector` | 소켓 추상화(실소켓 / 메모리) | `connect(url, *, open_timeout_s) -> WsConnection`(`send`, `recv`, `close`) | 끊김은 `WsClosed(code, reason, clean)` |
| `TokenStore` | 토큰 캐시(trader 전용 `state` 볼륨) | `load()`, `save(token)`, `clear()`(토큰만 지운다), `last_issue_attempt()`, `record_issue_attempt(at)` | 파일이 없거나 깨졌으면 `None`(발급 간격 도장은 보존) |
| `KitFacade` | 스타터킷이 제공해야 하는 최소 표면(6.6절) | `call(api_id, body, *, cont_yn, next_key) -> KitResponse`, `access_token() -> str` | 킷 예외는 어댑터가 `BrokerAmbiguous`로 바꾼다(주문이면 절대 `BrokerNotSent`가 아니다) |

조회 메서드는 `deadline_at`(시세·주문 조회는 `priority`도)을 키워드로 받고, 주문·취소는 `deadline_at`이 필수다. `place_order`의 `may_send`(선택, 동기 함수)는 limiter·토큰 대기가 끝나고 POST를 시작하기 바로 전에 한 번 불린다(그 확인과 POST 사이에 await 없음). 거짓이면 보내지 않고 `BrokerNotSent`(사유 `gate_closed`)다 — 차례를 기다리는 동안 온 kill·정지·종료, 그 사이 끝난 주문 창, 그 사이 시작된 VI·거래정지가 주문을 막는 마지막 자리다. 구현 셋(`KiwoomBroker`, `StarterKitBroker`, 테스트용 `FakeBroker`)이 모두 지킨다. 여러 행은 튜플이나 스냅숏 값(`OpenOrdersSnapshot`, `FillsSnapshot`, `HoldingsSnapshot`)으로 돌려준다.

### 6.4 서비스 포트 (`core/ports_services.py`)

| 포트 | 구현 | 메서드(의도) | 오류 동작 |
|---|---|---|---|
| `Clock` / `WallClock` (`core/clock.py`) | `SystemClock`, `ScaledClock`, `VirtualClock` | 5.1절 | `wait_for`만 `TimeoutError` |
| `IdFactory` (`core/ids.py`) / `Rng` | 프로덕션·테스트 구현 | `token_hex(n)`, `uuid()` / `random()`, `uniform(a, b)` | 없음 |
| `MarketCalendarPort` | `market.calendar.MarketCalendar` | `day(date)`, `is_open_day(date)`, `session(date)`, `phase(now)`, `next_open_day(date)`, `prev_open_day(date)`, `add_open_days(date, n)`, `coverage_days_left(today)`, `year(year)`, `reload()` | 범위 밖 연도는 `CalendarMissing`(닫힌 실패) |
| `CostPort` | `market.costs.CostService` | `rates(market, instrument_class, trade_date)`, `round_trip_cost(symbol, spread_bps, trade_date) -> CostEstimate`, `estimate_fill_costs(symbol, side, amount_krw, trade_date) -> FillCosts`, `reload()` | 유효한 일정 행이 없으면 알려진 행 중 가장 보수적인 값을 `confidence=expired`로 돌려주고 `system.config_warning`. 그 환경·종목군의 행이 하나도 없으면 `None`(규칙 B22가 `cost_schedule_missing`으로 거부) |
| `MarketDataPort` | `marketdata.service.MarketDataService` | `quote(symbol)`, `book(symbol)`, `bars(symbol, interval, n)`, `status(symbol)`, `ensure_quote(symbol, max_age_s, *, priority)`(캐시가 신선하면 그대로, 아니면 REST 1회), `ensure_book(symbol, max_age_s, *, priority)`, `set_watch_plan(plan)`, `refresh_watch_plan(*, holdings_only)`, `refresh_universe(trade_date)`, `backfill_bars(symbols=None)`, `feed_health()`, `open_evidence(trade_date)`, `last_session_event()`, `add_tick_listener(callback)` | 캐시 조회는 없으면 `None`. `ensure_quote`는 기한 내 실패 시 `MarketDataStale` |
| `PortfolioPort` | `portfolio.poller.AccountPoller` + `funds` | `ensure_fresh(max_age_s, *, scope)`, `snapshot()`, `available_cash()`, `cash_headroom()`(같은 식에서 0으로 자르기 전의 값. 음수일 수 있다), `sellable_qty(symbol)`, `positions()`, `equity()` | `ensure_fresh`는 갱신 불가 시 `AccountStale`. `max_age_s=0`은 "대사를 한 번 돌린다"는 뜻이다(이미 도는 대사가 범위를 덮으면 그 결과를 함께 쓴다. 새 스냅샷의 나이는 다시 재지 않는다). 계산 함수는 순수 |
| `ReconcilerPort` | `portfolio.reconciler.Reconciler` | `run(scope, trigger) -> ReconcileRun`, `request(scope, trigger)`(디바운스된 깨움) | 조회 실패는 `outcome=FAILED`로 돌아오고 예외는 내지 않는다 |
| `RiskPort` | `risk.manager.RiskManager` | `build_view(symbols, *, run_id=None)`, `evaluate(draft, view) -> RiskVerdict`, `presubmit(intent, view) -> RiskVerdict` | `evaluate`·`presubmit`은 순수·동기, 예외 없음(규칙 내부 오류는 그 규칙 `REJECT`) |
| `IntentSink` | `execution.intents.IntentService` | `propose(drafts) -> list[ProposeResult]`, `cancel_open(flt, reason) -> int`, `expire_due() -> int` | 멱등. 초안 하나의 실패가 다른 초안을 무효화하지 않는다. 원장 쓰기 불가면 `LedgerUnavailableError` |
| `OrderExecutionPort` | `execution.order_manager.OrderManager` 외 | `submit(intent_id, *, wait_s) -> SubmitResult`, `cancel(order_id, reason)`, `cancel_all(flt, reason, *, deadline_at)`, `resolve_unknown(order_id, action, broker_order_no=None)`, `recover()`, `expire_day_orders(trade_date)`, `live_orders(symbol=None)` | `submit`은 예외 대신 `SubmitResult`. 주문 전송은 취소되지 않는다 |
| `ProtectiveStopsPort` | `stops.service.ProtectiveStops` | `sync_position(symbol)`(계획 생성·갱신·종료), `sync_all()`, `tighten(position_id, new_stop_pct, source_key)`, `preclose_guard()`, `plans()` | `tighten`은 더 느슨해지는 값을 거부(값으로 반환). `new_stop_pct`는 손절가가 평균단가 아래로 떨어진 거리(%)이고 0 이하일 수 있다(손절가가 평균단가 이상): 새 손절가 = 호가 단위 내림(`avg_cost × (1 − new_stop_pct / 100)`) |
| `DecisionModel` | `llm.*`, 테스트용 스크립트 모델 | `decide_cycle(request) -> DecisionOutcome`, `aclose()`, 속성 `name` | **절대 예외를 내지 않는다**(`CancelledError` 제외). `deadline_s + 1`초 안에 반환. 자기 제공자 외에는 아무것도 건드리지 않는다(예외 하나: `llm/factory.py`의 차단기 래퍼는 kv `KV_LLM_BREAKER`와 이벤트 `agent.model_fallback`만 쓴다) |
| `PromptPort` | `llm.prompts.PromptKit` | `render_day_block(trade_date, session, settings, rates, watchlist, instruments) -> str`, `render_user(context) -> str`, `system_version(day_block, created_at) -> PromptVersion` | 순수·동기(I/O 없음, 같은 입력이면 같은 바이트). 스냅샷의 user 메시지 원문·일일 블록·프롬프트 버전 행은 모델을 부르기 전에 `agent`가 만드는데 렌더러는 `llm`에 있다(규칙 3) — 이 포트로 잇는다 |
| `ApprovalPort` | `approval.service.ApprovalService` | `count_pending(run_id)`, `pending()`, `decide(approval_id, verdict, actor, note)`, `kick()` | `decide`는 이미 닫힌 요청에 `StaleStateError`(현재 행 포함), 없는 요청에 `NotFound` |
| `RunControlPort` | `agent.runtime.RunRegistry` | `launch(run_id, initial_state)`, `resume(run_id)`, `abandon(run_id, reason)`, `request_drain(reason)`, `inflight()` | 존재하는 스레드에 새 입력을 주지 않는다. 재개는 깨움 값만. `launch`가 돌려주는 상태는 `DONE`·`FAILED`·`WAITING_APPROVAL`·`ABANDONED`(드레인 중이거나 체크포인터가 없어 시작하지 못함) |
| `TradingStatePort` | `control.trading_state.TradingStateService` | `current()`, `permits(purpose)`, `permits_cancel()`, `apply(trigger, reason, actor, *, expect_version=None, detail=None)`, `halt(reason, detail)` | 전이표 위반은 `IllegalTransition`, `expect_version` 불일치는 `StaleStateError`. 변경은 내구성 쓰기. 상태·사유·`prev_state`가 모두 그대로면 쓰지 않는다(멱등) |
| `NotifierPort` | `notify` outbox | `enqueue(tx, draft)`, `flush(deadline_at)` | outbox가 `TELEGRAM_OUTBOX_MAX_PENDING`을 넘으면 낮은 우선순위를 `dropped` 처리하고 `notify.dropped` |
| `EventPublisher` | `storage.eventlog.EventWriter` | `append(tx, new_event) -> event_id` | payload가 카탈로그 모델과 맞지 않으면 `ContractError`(트랜잭션 전체 롤백) |
| `EventBus` | `runtime.bus.InProcessEventBus` | `subscribe(topics, handler, *, name) -> Subscription`, `publish(record)`, `aclose()` | 5.7절. `publish`는 `EventWriter`의 after-commit 훅만 호출 |
| `CyclePort` | `agent.cycle` | `run_cycle(kind, slot) -> AgentRun` | 예외 대신 실행 행의 상태로 말한다. 같은 `(trade_date, kind, slot)`은 다시 돌지 않는다(멱등). 일정 작업과 `agent.run_now` 명령이 부른다 |
| `SchedulerPort` | `scheduler.runner.JobRunner` + 구동기 | `run_job(job_id, trigger=manual, *, slot=None) -> JobRun`, `replan(trade_date)` | 가드·단일 비행은 그대로 적용(불통이면 `skipped` 기록). `slot`은 실행 키의 슬롯 이름이고 수동 실행은 `ids.manual_slot(command_id)`를 넘긴다(None이면 구현이 정한다). `scheduler.run_job` 명령과 `calendar.set_day` 처리기가 부른다 |
| `ReportingPort` | `reporting.*` | `summarize_day(trade_date)`, `build_daily(trade_date)`, `label_outcomes(trade_date, horizons=None)`, `calibrate_costs(trade_date)`, `check_invariants(trade_date)`, `export(date_from, date_to, actor)` | 원장만 읽고 자기 표에만 쓴다. 집계·리포트·라벨링은 멱등. `close`·`eod_report` 작업과 `report.export` 명령이 부른다 |
| `MaintenancePort` | `storage.backup` + `storage.checkpoints` | `backup(actor) -> Artifact`, `prune()`, `cleanup_checkpoints()`, `wal_checkpoint()` | `maintenance_daily` 작업과 `backup.run` 명령이 부른다 |

### 6.5 저장소 포트 (`core/ports_repos.py`, 구현은 `storage/repos/`)

공통 계약: 쓰기 메서드는 첫 인자로 `tx`를 받는다. 삽입은 `created: bool`을, CAS는 `bool`을 돌려준다. "없음"은 예외가 아니라 `None`. 같은 트랜잭션 안에서 방금 쓴 값을 읽을 때는 `tx`를 넘긴다. 저장소는 판단하지 않는다(전이의 정당성은 서비스가 `core/transitions`로 검사).

- **원자성**: 쓰기의 유일한 입구는 `DatabasePort.write(fn, *, durable=False, critical=False)`다. `fn(tx)` 안에서 부른 저장소 메서드와 `EventPublisher.append(tx, …)`·`NotifierPort.enqueue(tx, …)`가 한 트랜잭션으로 커밋된다(선기록 주문 행 + `order.created` 이벤트가 그 예다). 한 집계 안에서 쪼갤 수 없는 단위는 메서드 하나다: `IntentRepo.claim_for_submit`, `AgentRunRepo.save_decision`, `AccountRepo.save_snapshot`, `BrokerLogRepo.save_conformance`. `Tx`는 `now`(업무 시계), `wall`(벽시계), `after_commit(hook)`만 내놓는다.
- **부분 갱신**: CAS와 함께 바꿀 필드는 `**fields`가 아니라 타입이 있는 `*Patch` 값으로 넘긴다(`IntentPatch`, `OrderPatch`, `OrderActionPatch`, `PositionPlanPatch`, `AgentRunPatch`, `NotificationPatch`). **설정한 필드만**(`model_fields_set`) 갱신하며, 명시적으로 `None`을 주면 그 열을 비운다.
- **목록**: 여러 행은 튜플이나 `Page`로 돌려준다(리스트·딕셔너리를 돌려주지 않는다). `page(flt, cursor, limit)`는 정수 키 내림차순 keyset 페이지네이션이고, `limit`은 1..`PAGE_LIMIT_MAX`(200), 기본 `PAGE_LIMIT_DEFAULT`(50)다. `Page.next_cursor`가 `None`이면 끝이다. 커서는 불투명한 base64url 문자열이며, 범위 밖 `limit`과 해석할 수 없는 커서는 `ContractError`(api가 422로 바꾼다). 조회 조건 인자의 이름은 `flt`다(표의 `filter`는 뜻이다). 한 집계만 읽는 목록·단건은 이 포트들이 내놓고(`AccountRepo.reconcile_page`·`diff_page`, `MarketDataRepo.bars_between`, `LlmCallRepo.usage` 포함), 여러 집계를 잇는 대시보드 읽기(개요·성과·타임라인)는 `storage/repos/readmodels.py`가 맡는다(api만 쓰는 구체 모듈이라 `core`에 포트가 없다).
- 표는 핵심 메서드와 인자 이름만 싣는다. 타입과 반환값의 권위는 `core/ports_repos.py`다.

| 포트 | 테이블 | 핵심 메서드 |
|---|---|---|
| `KvRepo` | `kv`, `runtime_settings` | `get(namespace, key)`, `put(tx, namespace, key, value)`, `runtime_settings()`, `set_runtime_setting(tx, key, value, actor, *, expected_version=None, command_id=None)`, `delete(tx, namespace, key)`, `items(namespace)` |
| `TradingStateRepo` | `trading_state` | `load()`, `cas_update(tx, expected_version, record)`, `insert_initial(tx, record)` |
| `CommandRepo` | `commands` | `insert(tx, new) -> (record, created)`, `claim_next(tx, allowed_types, instance_id)`, `finish(tx, id, status, *, result, error_code, error_message) -> bool`, `expire_due(tx, wall_now)`, `requeue_or_fail_running(tx, rerun_types)`, `get(id)`, `page(filter, cursor)`, `get_by_key(source, idempotency_key, tx=None)` |
| `AuditRepo` | `audit_log`, `auth_sessions` | `append(tx, entry)`, `page(filter, cursor)`, `create_session(tx, session)`, `get_session(sid)`, `revoke_session(tx, sid, at)`, `after(after_id, limit=200)`, `max_id()` |
| `HeartbeatRepo` | `heartbeats` | `beat(tx, heartbeat)`, `all()`, `get(component)` |
| `OpsRepo` | `scheduler_runs`, `process_starts`, `artifacts` | `begin_job_run(tx, run) -> created`, `finish_job_run(tx, run_key, status, …)`, `interrupt_running(tx, at)`, `record_start(tx, start)`, `recent_starts(since)`, `add_artifact(tx, artifact)`, `artifacts(filter)`, `job_run(run_key, tx=None)`, `job_runs(trade_date, job_id=None)`, `artifact(artifact_id)`, `mark_artifact_deleted(tx, artifact_id, at)` |
| `EventRepo` | `events` | `insert(tx, event) -> id`(`EventWriter`만 호출), `after(after_id, limit, *, topics=None)`, `bounds() -> (min_id, max_id)`, `page(filter, cursor)`, `get(event_id)` |
| `NotificationRepo` | `notifications` | `enqueue(tx, draft, chat_id) -> created`, `claim_due(tx, now, limit)`, `mark(tx, id, status, patch) -> bool`(`sending`에서만 나가는 CAS), `reset_sending(tx)`, `pending_count()`, `drop_overflow(tx, max_pending, at)`, `drop_expired(tx, now)`, `get(notification_id)`, `by_dedupe_key(chat_id, dedupe_key, tx=None)`, `by_approval(approval_id)`, `page(flt=None, cursor=None, limit=50)` |
| `IntentRepo` | `order_intents`, `risk_verdicts` | `insert(tx, intent) -> created`, `get(intent_id, tx=None)`, `cas_state(tx, intent_id, from_states, to_state, patch)`, `claim_for_submit(tx, intent_id, now) -> bool`, `open_intents(filter)`, `expire_due(tx, now)`, `add_verdict(tx, verdict)`, `reserved_totals(tx=None, *, not_reflected_as_of=None)`, `by_run(run_id, tx=None)`, `verdicts(intent_id)`, `page(flt=None, cursor=None, limit=50)` |
| `ApprovalRepo` | `approvals` | `insert(tx, approval) -> (row, created)`, `decide_cas(tx, approval_id, status, actor, now, note=None) -> bool`, `expire_due(tx, now) -> tuple`, `cancel_for_intents(tx, intent_ids, now)`, `count_pending(run_id)`, `get(approval_id)`, `get_by_no(approval_no)`, `page(statuses, cursor)`, `pending(tx=None)`, `get_by_intent(intent_id, tx=None)` |
| `OrderRepo` | `orders`, `order_actions`, `fills` | `insert_pending(tx, order) -> id`, `cas_state(tx, order_id, from_states, to_state, patch)`, `get(order_id, tx=None)`, `by_client_key(key)`, `by_broker_no(trade_date, no)`, `live(symbol=None)`, `in_states(states)`, `insert_action(tx, action)`, `cas_action(tx, action_id, from_states, to_state, patch)`, `insert_fill(tx, fill) -> created`, `fills(order_id)`, `page(filter, cursor)`, `insert_adopted(tx, order)`, `by_intent(intent_id, tx=None)`, `day_orders(trade_date)`, `actions(order_id, tx=None)`, `actions_in_states(states)`, `day_fills(trade_date)` |
| `PositionRepo` | `positions`, `position_plans`, `position_plan_events` | `get(symbol, tx=None)`, `upsert(tx, position)`, `open_positions()`, `plan(position_id)`, `insert_plan(tx, plan) -> created`, `cas_plan(tx, position_id, expected_version, from_state, to_state, patch, *, bump_version=False)`, `add_plan_event(tx, event) -> created`, `all(tx=None)`, `live_plans(tx=None)`, `plan_events(position_id)` |
| `AccountRepo` | `account_snapshots`, `equity_snapshots`, `reconcile_runs`, `reconcile_diffs`, `ledger_adjustments`, `symbol_blocks`, `foreign_orders`, `daily_summaries` | `save_snapshot(tx, snapshot)`, `latest_snapshot()`, `add_equity(tx, point)`, `begin_reconcile(tx, run)`, `finish_reconcile(tx, …)`, `add_diff(tx, diff)`, `open_diffs(severity=None)`, `resolve_diff(tx, id, by, at)`, `add_adjustment(tx, adj)`, `set_block(tx, block) -> created`, `clear_block(tx, symbol, reason, by, at)`, `active_blocks()`, `upsert_foreign_order(tx, row)`, `upsert_daily_summary(tx, row)`, `equity_points(since, until=None)`, `first_equity(trade_date)`, `peak_equity_krw()`, `fail_running_reconciles(tx, at)`, `latest_reconcile(scope=None, tx=None)`, `diff(diff_id, tx=None)`, `update_diff(tx, diff_id, *, confirmed=None, severity=None, action=None)`, `foreign_orders(trade_date, status=None)`, `daily_summary(trade_date)`, `daily_summaries(date_from, date_to)`, `latest_equity(tx=None)`, `reconcile_page(scope=None, cursor=None, limit=50)`, `diff_page(open_only=False, cursor=None, limit=50, *, reconcile_id=None)`, `adjustments(since=None, until=None, *, symbol=None)` |
| `AgentRunRepo` | `agent_runs`, `context_snapshots`, `decisions`, `decision_items`, `decision_outcomes` | `begin_run(tx, run) -> created`, `cas_status(tx, run_id, from_statuses, to_status, patch)`, `runs_in(statuses)`, `save_snapshot(tx, snapshot)`, `save_decision(tx, decision, items) -> created`, `decision(run_id)`, `link_item_intent(tx, item_id, intent_id)`, `add_outcome(tx, outcome) -> created`, `page(filter, cursor)`, `get(run_id, tx=None)`, `day_runs(trade_date)`, `snapshot(snapshot_id)`, `day_decisions(trade_date)`, `item(item_id, tx=None)`, `outcomes(item_id)`, `unlabelled_items(horizon, since)` |
| `LlmCallRepo` | `llm_calls`, `prompt_versions` | `add_call(tx, call)`, `spend_usd_micros(trade_date)`, `ensure_prompt_version(tx, version)`(`PromptVersion` 값 하나), `get(call_id)`, `prompt_version(version)`, `calls(run_id)`, `usage(date_from, date_to)` |
| `ReferenceRepo` | `instruments`, `market_days`, `market_calendar_years`, `fee_schedules`, `tax_schedules`, `watchlist_entries` | `upsert_instruments(tx, rows)`, `instrument(symbol)`, `market_day(date)`, `calendar_years()`, `set_market_day(tx, day, actor)`, `fee_rows(env)`, `tax_rows(env)`, `add_fee_row(tx, row)`, `replace_watchlist(tx, rows)`, `instruments(market=None)`, `market_days(year)`, `watchlist()` |
| `MarketDataRepo` | `quotes_latest`, `bars` | `upsert_quotes(tx, quotes, rev)`, `quotes_since(rev)`, `upsert_bars(tx, bars)`, `bars(symbol, interval, n)`, `latest_quotes(symbols=None)`, `bars_between(symbol, interval, since, until, limit)` |
| `BrokerLogRepo` | `broker_calls`, `ws_raw_events`, `conformance_runs`, `conformance_findings` | `add_call(tx, row)`, `add_ws_frames(tx, rows)`, `save_conformance(tx, run, findings)`, `page(filter, cursor)`, `add_calls(tx, rows)`, `calls_for_order(order_id)`, `latest_conformance(env)`, `conformance_findings(conformance_id)` |
| `ReportRepo` | `daily_reports` | `upsert(tx, report)`, `get(trade_date)`, `dates()` |

`broker_calls`와 `ws_raw_events`는 유한 큐에 쌓였다가 1초마다 한 트랜잭션으로 내려간다. 주문·취소에 연결된 호출 행만 그 주문의 결과 트랜잭션에 함께 쓴다(주문 기록이 로그 지연에 기대지 않게).

### 6.6 스타터킷 계약 (한 쪽)

**원칙**: 킷이 오기 전에 완성하고, 킷이 오면 두 이음매에만 꽂는다. 주문 경로(`IntentSink → RiskManager → OrderManager → CallRunner`)는 어떤 수준에서도 바뀌지 않는다.

| 수준 | 설정 | 토큰 소유자 | 조회 | 주문 | WebSocket | 판단 |
|---|---|---|---|---|---|---|
| A (기본) | `KIWOOM_BROKER_IMPL=kiwoom` | 우리 `TokenManager` | 우리 클라이언트 | 우리 클라이언트 | 우리 `KiwoomRealtime` | `LLM_PROVIDER`에 따름(킷 템플릿이면 `kit`) |
| B | `KIWOOM_BROKER_IMPL=kit` | **킷** (`TokenManager`는 꺼진다) | `kit.call` (우리 `CallRunner` 아래) | 기본: 우리 주문 클라이언트가 `kit.access_token()`을 빌려 전송. `KIT_ORDERS_VIA_KIT=true` + `KIT_ORDER_RETRY_FREE_ACK=true`일 때만 `kit.call` | 우리 `KiwoomRealtime` + `kit.access_token()` | 위와 같음 |
| C (킷이 전부 실행) | — | — | — | — | — | **지원하지 않는다**(선기록·UNKNOWN 해소·대사가 무력화된다) |

**수준 B의 서버 증명**: 수준 B에서는 킷이 서버와 키를 고르므로 `KIWOOM_ENV`는 사실이 아니라 주장이다. 그래서 `StarterKitBroker.ensure_session()`은 토큰을 얻는 데서 끝나지 않고 두 가지를 확인한 뒤에만 성공한다.

1. 우리 HTTP 클라이언트가 `KIWOOM_ENV`의 호스트로 `kit.access_token()`을 실어 보낸 계좌 조회 한 건(계좌 확인 TR, 쓸 수 없으면 예수금 조회)이 성공한다. 다른 서버의 토큰은 여기서 거부된다(잠정).
2. 같은 계좌 확인 TR을 `kit.call`로 보내 얻은 계좌가 1의 계좌와 같다. 계좌 확인 TR을 쓸 수 없으면 이 대조를 할 수 없으므로, 킷으로 주문을 보내는 설정(`KIT_ORDERS_VIA_KIT=true`)에서는 실패한다.

다른 서버나 다른 계좌로 드러나면 `BrokerAuthFatal`, 확인하지 못했으면 그 조회의 오류다. 증명은 프로세스마다 한 번이고, `ensure_session()`을 부를 때 토큰이 바뀌어 있으면 다시 한다. 증명 전에는 시작이 9단계에 머물러 대사도 주문도 없고(I-2, 7.7.1절), 그래도 불린 주문·취소는 어댑터가 킷을 부르지 않고 `BrokerNotSent`로 끝낸다. 수준 B의 `KIWOOM_ENV`는 `mock` 또는 `prod`뿐이다(`sim`이면 종료 78).

킷 객체가 제공해야 하는 것(`KIT_FACADE="module:object"`로 지정, `core/ports_broker.KitFacade`):

| 요구 | 내용 | 없으면 |
|---|---|---|
| `call(api_id, body, *, cont_yn="N", next_key="") -> KitResponse(http_status, headers, body)` | TR 한 번을 보내고 **가공하지 않은** 상태·헤더(연속조회 헤더 포함)·본문을 돌려준다. 동기·비동기 모두 허용(동기는 스레드에서 `KIT_CALL_DEADLINE_S`=12초 기한으로 실행, 한 번에 하나) | 수준 A |
| `access_token() -> str` | 현재 유효한 토큰. 갱신은 킷이 한다 | 수준 A |
| 내부 재시도 없음(또는 끌 수 있음) | 재시도 소유자는 `CallRunner` 하나다(5.10절) | 조회에는 사용 가능(중복 조회는 무해), **주문에는 사용 금지** |
| 내부 주문 변형 없음 | 킷이 주문 본문을 고치거나 다른 TR로 바꾸지 않는다. 화이트리스트(W-5)는 킷 경유에도 적용 | 주문에 사용 금지 |
| 예외 → 분류 | 킷 예외는 어댑터가 받아 조회면 `BrokerAmbiguous`(재시도 가능), 주문이면 `BrokerAmbiguous`(→ `UNKNOWN`). `kit.call`로 보낸 주문은 **절대 `BrokerNotSent`가 되지 않는다**(`kit.call`을 부르기 전에 끝난 주문만 미전송이다: limiter 기한, `may_send` 거짓, 서버 증명 전) | — |

킷 에이전트 템플릿(`LLM_PROVIDER=kit`, `KIT_AGENT="module:callable"`): `decide(context: dict) -> dict | str | 객체`를 `DecisionModel`로 감싼다. 변환 규칙은 고정이다.

| 킷 출력 | 우리 쪽 변환 |
|---|---|
| 종목 코드 | 그 사이클의 후보·보유 표에 있으면 후보 슬롯으로 치환, 없으면 그 항목 거부(V2) |
| 매수 | `EntryProposal(conviction="medium", size_bucket="half", entry_style="marketable_limit")`, 손절·익절은 규칙 모델 공식 |
| 매도 / 보유 | `HoldingAction(EXIT)` / `HoldingAction(HOLD)` |
| 수량·가격 | **무시한다**(수량과 가격은 항상 우리 코드가 정한다) |
| 설명 문장 | `thesis_ko` / `reason_ko`(600자로 자름) |
| 형식 불명·예외·기한 초과 | `DecisionOutcome(status=INVALID_OUTPUT \| INTERNAL_ERROR \| TIMEOUT)` → HOLD |

당일 첫 한 시간 절차: (1) 킷을 `kit/`에 넣고 `WITH_KIT=1`로 이미지 빌드 → (2) `kiwoom-agent doctor --kit module:object`(정적 검사만: 표면·시그니처. 네트워크도 프로필 락도 쓰지 않는다) → (3) 위 표로 수준 결정 → (4) `.env` 작성(별칭 `KIWOOM_MODE`, `APP_KEY_MOCK`, `APP_SECRET_MOCK` 사용 가능) → (5) `kiwoom-agent doctor`(수준 A: 기본 탐침 P1~P6, P10. 수준 B: `KIWOOM_BROKER_IMPL=kit`으로 둔 채 같은 명령 — 서버 증명과 P3~P5로 킷 경로의 응답을 `spec.py`와 키 단위로 대조한다. P1·P2는 건너뛴다) → (6) 카나리 1주 주문으로 매수 TR이 매수 행을 만드는지 확인.

### 6.7 이벤트 카탈로그 (`core/events.py`)

봉투(`EventRecord`): `id`(정수, 커밋 순서), `ts`, `type`(`<topic>.<verb>`), `topic`, `v`, `severity`, `subject`(주 대상 id), `symbol`, `correlation`(`run_id`·`intent_id`·`command:<id>` 중 하나), `trade_date`, `summary_ko`(사람이 읽는 한 줄), `payload`. payload 모델은 `extra="forbid"`, JSON-plain, 4 KB 미만, 비밀 필드명 금지. **엔티티 전체 스냅샷을 싣지 않는다** — 대시보드는 토픽 단위로 조회를 무효화하고 다시 읽는다.

명세와 등록부(`core/events.py`): `EventSpec`은 `type`, `topic`, `v`, `severity`(기본값. `NewEvent.severity`가 덮어쓴다), `payload_model`, `telegram`(`TelegramRule`: `never`·`always`·`payload`·`emitter`), `notify_when`, `throttle_s`, `throttle_fields`, `description_ko`를 갖는다 — 아래 표의 Telegram 열이 이 값들이다. 저장과 API는 등록부 함수만 쓴다: `EVENT_CATALOGUE`, `event_spec(type)`, `spec_of(payload)`, `dump_payload`, `parse_payload(type, data)`, `to_record`, `should_notify(event)`(Telegram 규칙의 유일한 해석), `notification_dedupe_key(record)`, `describe_events()`.

| type | payload 필드 | 생산자 | Telegram | 내부 구독자(깨움) |
|---|---|---|---|---|
| `system.trader_starting` | `profile`, `version`, `git_sha`, `instance_id` | lifecycle | — | — |
| `system.trader_started` | `profile`, `trading_state`, `startup_s`, `orders_resolved`, `unknown_left`, `runs_abandoned` | lifecycle | 예(모드 배너) | — |
| `system.trader_stopping` / `system.trader_stopped` | `reason` / `reason`, `clean`, `budget_used_s`, `orders_marked_unknown`, `entries_canceled`, `entries_left` | lifecycle | 정지만 예 | — |
| `system.unclean_shutdown_detected` | `previous_instance_id`, `last_beat_at` | lifecycle | 예 | — |
| `system.component_status` | `component`, `status`, `detail` | Supervisor, heartbeat, ProtectiveStops(`component="stops"`: 사각지대·청산 정체) | `down`·복구 시 | — |
| `system.resource_warning` | `kind`(`disk`\|`wal`\|`clock_skew`\|`loop_lag`\|`tx_slow`), `observed`, `limit` | system_guard | 예 | 리스크 뷰 |
| `system.config_warning` | `code`(`calendar_expiring`\|`calendar_projected`\|`fee_schedule_expiring`\|`tax_schedule_missing`\|`probe_never_run`\|`account_guard_off`), `detail` | plan_day, 시작 단계, CostService(요율 일정) | 예(하루 1회) | — |
| `system.maintenance_finished` | `backup_artifact_id`, `pruned_rows`, `checkpoints_deleted` | maintenance_daily | — | — |
| `system.sim_finished` | `trade_date`, `ok`, `wall_s` | simday | — | — |
| `trading.state_changed` | `from`, `to`, `reasons`, `trigger`, `actor`, `version` | TradingStateService | 예(항상) | OrderManager, RunRegistry, ApprovalService, stops |
| `trading.settings_changed` | `key`, `old`, `new`, `actor` | runtime_settings | 예 | 설정 소비자 |
| `trading.canary_promoted` | `intent_ids` | risk | 예 | — |
| `command.started` / `command.finished` | `command_id`, `type`, `source`, `actor` / + `status`, `error_code` | CommandDispatcher | — | — |
| `scheduler.plan_published` | `trade_date`, `is_open`, `session`, `slot_count` | plan_day | — | — |
| `scheduler.job_finished` | `job_id`, `run_key`, `status`, `skip_reason`, `elapsed_ms` | JobRunner | `error`·`missed`만 | — |
| `market.session_changed` | `phase`, `trade_date` | MarketDataService | — | stops, OrderManager |
| `market.open_confirmed` / `market.open_unconfirmed` | `at`, `evidence` / `waited_s` | market_open_check | 미확인만 | TradingStateService |
| `market.calendar_changed` | `date`, `is_open`, `kind`, `actor` | 명령 처리기 | 예 | 일정 재계획 |
| `market.symbol_status` | `symbol`, `vi_hold_until`, `halted`, `stale`(`vi_hold_until`이나 `halted`가 바뀔 때 낸다. `stale`은 낼 때의 값이고 그 변화만으로는 내지 않는다) | marketdata/status | — | stops, OrderManager |
| `market.watch_plan_applied` | `registered`, `dropped`, `rejected` | MarketDataService | — | — |
| `agent.run_started` / `agent.run_finished` | `run_id`, `kind`, `slot` / + `status`, `skip_reason`, `outcome`, `n_entries`, `n_exits`, `elapsed_ms` | cycle, RunRegistry | — | — |
| `agent.decision_recorded` | `run_id`, `decision_id`, `status`, `fallback_reason`, `model_name`, `n_items` | 그래프 `decide` | — | — |
| `agent.model_fallback` | `run_id`, `status`, `streak`, `breaker_open` | llm/factory | 차단기 열림·닫힘 | — |
| `risk.verdict_recorded` | `intent_id`, `stage`, `decision`, `reason_code`, `symbol` | IntentService, presubmit | — | — |
| `risk.limit_breached` | `reason`, `observed`, `limit` | RiskManager, Reconciler | 예 | TradingStateService |
| `risk.symbol_block_changed` | `symbol`, `reason`, `scope`, `active` | Reconciler, Resolver, 명령 | 예 | stops |
| `risk.protective_exit` | `symbol`, `position_id`, `trigger`, `stop_price`, `last_price`, `intent_id` | ProtectiveStops | 예 | — |
| `approval.requested` | `approval_id`, `approval_no`, `intent_id`, `symbol`, `side`, `qty`, `est_cost_krw`, `expires_at` | IntentService | 예(버튼) | — |
| `approval.decided` / `approval.expired` | `approval_id`, `status`, `actor` / `approval_id` | ApprovalService, IntentService(승인을 기다리던 의도를 취소할 때 `canceled`) | 예(원 메시지 수정) | 승인 스위퍼 |
| `intent.created` / `intent.updated` | `intent_id`, `source`, `purpose`, `symbol`, `side`, `qty`, `state` / `intent_id`, `state`, `result`, `state_reason` | IntentService, OrderManager, ApprovalService(판정·만료), RunRegistry(실행 포기) | — | — |
| `order.created` | `order_id`, `intent_id`, `seq`, `symbol`, `side`, `order_type`, `qty`, `limit_price` | OrderManager | — | — |
| `order.updated` | `order_id`, `state`, `state_reason`, `filled_qty`, `canceled_qty`, `needs_operator` | OrderManager, cancels, fills | 거부·`needs_operator`만(접수 알림은 `TELEGRAM_NOTIFY_ORDER_ACCEPTED`). 같은 주문·상태는 10분에 한 번 | Reconciler |
| `order.unknown` / `order.resolved` | `order_id`, `symbol`, `delivery` / `order_id`, `attribution`, `state` | OrderManager / Resolver | 예 | Resolver / stops |
| `fill.recorded` | `fill_id`, `order_id`, `symbol`, `side`, `qty`, `price`, `cum_qty_after`, `source` | fills | `qty > 0`만(금액·비용 보정 행 `ADJ`는 알리지 않는다) | stops, Reconciler |
| `position.updated` | `symbol`, `position_id`, `qty`, `avg_cost` | portfolio/ledger | — | stops |
| `position.plan_updated` | `position_id`, `symbol`, `state`, `stop_price`, `stop_kind`, `tp_price`, `plan_version` | ProtectiveStops | — | — |
| `account.updated` | `snapshot_id`, `equity_krw`, `orderable_krw`, `broker_as_of` | AccountPoller | — | — |
| `reconcile.finished` | `reconcile_id`, `scope`, `trigger`, `outcome`, `diffs` | Reconciler | `BLOCKING`·`FAILED`만 | — |
| `reconcile.diff_found` | `diff_id`, `code`, `severity`, `symbol`, `action` | Reconciler | `blocking`만 | — |
| `broker.auth_failed` | `code`, `fatal`, `latched` | TokenManager, StarterKitBroker(서버 증명) | 예 | TradingStateService |
| `broker.rate_limited` | `api_id`, `learned_n`, `lane` | CallRunner | 10분에 1회 | — |
| `broker.call_failed` | `api_id`, `error_kind`, `consecutive` | CallRunner(차단기) | 차단기 열림 시 | — |
| `broker.account_mismatch` | `expected_fp`, `observed_fp` | 시작 단계 | 예 | TradingStateService |
| `broker.wire_drift` | `api_id`, `missing_keys`, `unexpected_keys` | 파서, FillIngestor(체결 프레임의 이번 체결량이 누적 증가분과 다를 때) | 필수 키 누락만 | — |
| `broker.stream_state` | `from`, `to`, `reason` | KiwoomRealtime | `SUSPENDED`·60초 이상 단절 | Reconciler(시세 서비스는 `RealtimeSinks.on_state_change`로 직접 받는다) |
| `security.dashboard_login` / `security.dashboard_lockout` | `username`, `ok`, `ip` / `ip`, `until` | AuditWatcher(trader가 `audit_log`를 따라가며 발행) | 실패·잠금만 | — |
| `notify.dropped` | `kind`, `count`, `reason` | OutboxNotifier | — | — |
| `report.daily_published` / `report.export_finished` | `trade_date` / `artifact_ids`, `out_dir` | eod_report, export | 일일 요약 예 | — |
| `conformance.finished` | `conformance_id`, `passed`, `failed` | doctor | — | — |

`api` 프로세스는 `events`를 쓰지 않는다. 로그인 성공·실패는 `api`가 `audit_log`에 쓰고, `trader`의 AuditWatcher가 이를 읽어 `security.*` 이벤트로 만든다.

### 6.8 명령 카탈로그 (`core/commands.py`)

`CommandSpec`: `type`, `payload_model`, `result_model`, `priority`(0이 가장 급함), `ttl_s`, `timeout_s`, `sources`, `confirm`(대시보드 확인 수준), `long_running`, `rerun_on_restart`, `restricted_ok`(제한 모드에서도 청구), `risk_increasing`(trader가 stale이면 api가 503), `description_ko`. 등록부 함수: `COMMAND_CATALOGUE`, `command_spec(type)`, `parse_command_payload`, `parse_command_result`, `dump_command_payload`, `dump_command_result`, `new_command(...)`, `describe_commands()`. 원칙: **위험을 줄이는 명령은 오래 살고, 위험을 늘리는 명령은 빨리 죽는다.** 오류 코드: `invalid_payload`, `unknown_type`, `state_forbidden`, `precondition_failed`, `expectation_failed`, `not_found`, `disabled`, `market_closed`, `job_running`, `broker_unavailable`, `timeout`, `interrupted`, `handler_error`.

| type | payload | 결과 | 우선 | TTL(초) | 출처 | 처리 내용 |
|---|---|---|---|---|---|---|
| `trading.kill` | `reason_text` | `state`, `cancel_requested`, `cancel_confirmed`, `cancel_pending`, `orders_left`, `deferred` | 0 | 86400 | 전부 | 즉시 `KILLED`(내구성), 열린 의도 취소·승인 거부, 전 주문 취소 절차. 결과는 확인하지 못한 취소 수(`cancel_pending`), 아직 살아 있는 주문 수(`orders_left`), 지금 취소를 보낼 수 없어 미뤘는지(`deferred`)까지 답한다. 재시작 후 재실행 |
| `trading.pause` | `reason_text` | `state` | 0 | 86400 | 전부 | `PAUSED(operator)`. 대기 중 진입 의도 취소. 재시작 후 재실행 |
| `trading.resume` | `expect_version` | `state` | 1 | 30 | dashboard, telegram, cli | 전제: `PAUSED`, 브로커 세션 정상, 계좌 지문 일치, 이 명령이 새로 한 번 돌린 `FULL` 대사가 `CLEAN`/`HEALED`(앞선 대사의 결과는 쓰지 않는다). 확인: 프로필 이름 입력 |
| `trading.reset` | `expect_version`, `ack_reasons[]` | `state` | 1 | 30 | dashboard, cli | `HALTED`/`KILLED` → `PAUSED`. 사유를 운영자가 하나씩 확인. 확인: 프로필 이름 입력 |
| `trading.flatten` | `scope`(`all`\|`symbol`), `symbol` | `intent_ids`, `skipped`(종목 → 사유) | 1 | 60 | dashboard, telegram, cli | 보유 전부(또는 한 종목)에 `EXIT_MANUAL` 의도 생성. 살아 있는 진입·재량 주문은 먼저 취소한다(선점, 7.5절 3단계). 의도를 내지 못한 종목은 사유와 함께 `skipped`에 남긴다. `KILLED`에서는 거부 |
| `order.cancel` | `order_id` | `action_state` | 2 | 120 | dashboard, cli | 한 주문 취소(`OPERATOR`) |
| `order.cancel_all` | `scope`(`all`\|`entries`) | `requested`, `confirmed` | 1 | 120 | 전부 | 일괄 취소 |
| `order.manual_exit` | `symbol`, `qty`(null=전량), `urgency`(`normal`\|`urgent`) | `intent_id`, `state` | 2 | 60 | dashboard, cli | `EXIT_MANUAL` 의도. `TRADING_MANUAL_ORDERS_ENABLED` 필요. 수동 매수는 없다 |
| `order.resolve_unknown` | `order_id`, `action`(`adopt`\|`declare_absent`), `broker_order_no` | `order_state` | 2 | 300 | dashboard, cli | `needs_operator` 주문의 수동 해소 |
| `approval.decide` | `approval_id` 또는 (`approval_no`, `nonce`), `verdict`(`approve`\|`deny`), `note` | `status` | 1 | 120 | dashboard, telegram | 승인 CAS(8.5절). 이미 닫혔으면 `precondition_failed` + 현재 상태 |
| `agent.run_now` | — | `run_id` | 3 | 60 | dashboard, cli | 수동 사이클 1회(`kind=manual`). 접속매매 구간에서만 |
| `settings.set` | `key`, `value`, `expect_version` | `key`, `old`, `new` | 3 | 60 | dashboard, cli | `RUNTIME_SETTING_SPECS` 화이트리스트만. `prod`는 조이는 방향만 |
| `calendar.set_day` | `date`, `is_open`, `kind`, `open_time`, `close_time`, `note` | `date` | 3 | 300 | dashboard, cli | 캘린더 행 수정 후 그날 일정 재계획 |
| `symbol.block` / `symbol.unblock` | `symbol`, `scope`, `note` | `active` | 2 | 300 | dashboard, telegram, cli | 운영자 종목 차단·해제(`OPERATOR` 사유만 해제 가능) |
| `reconcile.run` | `scope` | `outcome`, `diffs` | 2 | 120 | 전부 | 즉시 대사 |
| `reconcile.resolve_diff` | `diff_id`, `action`(`accept_broker`\|`keep_block`), `note` | `resolved` | 3 | 300 | dashboard, cli | 차단성 차이를 운영자가 정리 |
| `scheduler.run_job` | `job_id` | `run_key`, `status` | 3 | 60 | dashboard, cli | `plan_day`, `pre_market`, `eod_report`, `maintenance_daily`만 수동 실행 가능 |
| `report.export` | `date_from`, `date_to` | `artifact_ids` | 5 | 600 | dashboard, cli | 내보내기(장시간) |
| `backup.run` | — | `artifact_id` | 5 | 600 | dashboard, cli | 즉시 백업(장시간) |
| `notify.test` | — | `notification_id` | 5 | 60 | dashboard, cli | Telegram 시험 메시지 |

Telegram 대응: `/status`, `/positions`, `/orders`는 poller가 읽기 연결로, `/help`는 고정 문구로 직접 답한다(명령 아님). `/pause`, `/resume`, `/kill`, `/flatten`, `/cancel_all`, `/reconcile`, `/block`, `/unblock`은 확인 버튼(`TELEGRAM_CONFIRM_TTL_S`=30초)을 거쳐 명령이 된다. 승인 버튼의 콜백 데이터는 `apv:<approval_no>:<nonce8>:ok|no`.

### 6.9 설정 카탈로그 (`core/settings.py`)

열: 환경 변수 이름 · 타입 · 기본값 · 의미. ★ = `ApiSettings`에도 있는 값(두 서비스에 같은 값을 준다). `RISK_*`·`STOPS_*`는 10절의 표가, `KIWOOM_WIRE_*`는 부록 B의 표가 이 카탈로그의 일부다(이름·타입·기본값·의미를 그 표가 담는다. 중복 기재하지 않는다). 접두사 없는 이름은 `DATA_DIR`, `STATE_DIR`, `LIVE_TRADING_ACK`, `STOP_GRACE_PERIOD_S` 넷뿐이다.

**모드·앱**

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `KIWOOM_ENV` ★ | enum | `sim` | 브로커 환경. 별칭 `KIWOOM_MODE`(`demo`→`mock`, `real`→`prod`) |
| `TRADING_MODE` ★ | enum | `live` | `paper`는 전송 없이 `SHADOWED` 기록 |
| `LIVE_TRADING_ACK` | str | 빈 값 | `prod`+`live`에 필요한 문구 `I-UNDERSTAND-REAL-MONEY` |
| `TRADING_INITIAL_STATE` | `auto`\|`PAUSED`\|`RUNNING` | `auto` | **새 원장**의 첫 상태. `auto` = `sim`은 `RUNNING`, 그 외 `PAUSED` |
| `TRADING_RESUME_AFTER_RESTART` | bool | `true` | 저장된 상태가 `RUNNING`이고 복구가 깨끗하면 재시작 후에도 `RUNNING` 유지. `false`면 `PAUSED(startup)` |
| `TRADING_MANUAL_ORDERS_ENABLED` | bool | `true` | 수동 청산 명령 허용 |
| `DATA_DIR` ★ / `STATE_DIR` | path | `./data` / `./state` | 원장 루트 / trader 전용 상태(토큰 캐시). 이미지에서는 `/data`, `/state` |
| `APP_DOTENV` ★ | bool | `true` | `.env` 파일 읽기(이미지에서는 `false`) |
| `APP_GIT_SHA` ★ | str | `unknown` | 빌드 식별자 |
| `LOG_LEVEL` ★ / `LOG_FORMAT` ★ | str / `json`\|`console` | `INFO` / `json` | 로그 수준 / 형식 |

**키움 연결** (와이어 스위치는 부록 B)

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `KIWOOM_BROKER_IMPL` | enum | `kiwoom` | `kit`이면 스타터킷 수준 B(6.6절) |
| `KIWOOM_MOCK_APP_KEY`, `KIWOOM_MOCK_APP_SECRET` | secret | 없음 | 모의 키 쌍. 별칭 `APP_KEY_MOCK`, `APP_SECRET_MOCK` |
| `KIWOOM_PROD_APP_KEY`, `KIWOOM_PROD_APP_SECRET` | secret | 없음 | 실전 키 쌍. 별칭 `APP_KEY`, `APP_SECRET` |
| `KIWOOM_ACCOUNT_NO` | secret | 없음 | 있으면 계좌 확인 TR의 결과와 대조하고, 다르면 원장에 고정하지 않고 `KILLED(account_mismatch)`로 뜬다(7.7.1절 9단계). TR을 쓸 수 없으면 이 값의 해시가 지문이다. `sim`에서는 대조하지 않는다 |
| `KIWOOM_REST_BASE_URL`, `KIWOOM_WS_URL` | str | 환경별 기본(부록 B) | 호스트 덮어쓰기(환경과 맞지 않으면 시작 거부) |
| `KIWOOM_HTTP_CONNECT_TIMEOUT_S` / `_READ_` / `_WRITE_` / `_POOL_` | float | 3 / 8 / 5 / 2 | httpx 타임아웃 4종 |
| `KIWOOM_QUERY_TOTAL_TIMEOUT_S` | float | 20 | 조회 포트 메서드 하나(페이지·재시도 포함)의 전체 기한 |
| `KIWOOM_ORDER_TOTAL_TIMEOUT_S` | float | 12 | 주문·취소 POST 하나의 전체 기한(limiter 대기 포함) |
| `KIWOOM_TOKEN_CACHE_PATH` | path | `${STATE_DIR}/${PROFILE}/kiwoom_token.json` | 토큰 캐시(권한 0600) |
| `KIWOOM_TOKEN_REFRESH_MARGIN_S` | int | 600 | 만료까지 이만큼 남으면 미리 재발급 |
| `KIWOOM_BREAKER_FAIL_THRESHOLD` / `KIWOOM_BREAKER_OPEN_S` | int | 5 / 30 | 연속 실패 수 / 차단 유지 시간 |
| `KIT_FACADE`, `KIT_AGENT` | str | 없음 | `module:object` / `module:callable` |
| `KIT_ORDERS_VIA_KIT`, `KIT_ORDER_RETRY_FREE_ACK` | bool | `false`, `false` | 킷 경유 주문 허용 / "킷은 주문을 재시도하지 않는다"는 운영자 확인 |
| `KIT_CALL_DEADLINE_S` / `KIT_PATH` | float / path | 12 / `/app/kit` | 킷 동기 호출 기한 / 킷 코드 위치 |

**LLM**

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `LLM_MODE` | enum | `rules` | `llm`\|`rules`\|`off`. 별칭 값 `claude`→`llm` |
| `LLM_PROVIDER` | enum | `anthropic` | `anthropic`\|`openai_compat`\|`kit` |
| `LLM_MODEL` | str | `claude-opus-5-6` | 모델 id(제공자별) |
| `LLM_API_KEY` | secret | 없음 | 별칭 `ANTHROPIC_API_KEY` |
| `LLM_BASE_URL` | str | 없음 | 제공자 엔드포인트 덮어쓰기 |
| `LLM_DEADLINE_S` | int | 45 | 호출 1회(재전송 포함)의 기한. 판단 TTL보다 15초 이상 짧아야 한다 |
| `LLM_MAX_TOKENS` | int | 16000 | 출력 상한(스트리밍 없이 21,333 이하) |
| `LLM_EFFORT` | `low`\|`medium`\|`high` | `medium` | 추론 강도 |
| `LLM_CACHE_TTL` | `1h`\|`5m`\|`off` | `1h` | 프롬프트 캐시 수명 |
| `LLM_FALLBACKS` | `default`\|`off` | `default` | 거절 시 서버 측 대체 모델(베타 헤더; 400이면 1회 내려서 재시도 후 `off`로 고정) |
| `LLM_JSON_MODE` | `json_schema`\|`json_object`\|`none` | `json_schema` | `openai_compat` 전용 출력 강제 방식 |
| `LLM_RETRY_MIN_BUDGET_S` | int | 20 | 재전송에 필요한 최소 잔여 예산 |
| `LLM_DAILY_BUDGET_USD` | decimal | `5.00` | 일일 비용 상한. 넘으면 게이트가 `llm_budget_exhausted` |
| `LLM_FAIL_STREAK` / `LLM_BREAKER_COOLDOWN_S` | int | 3 / 900 | 연속 실패 수 → 차단기 열림 / 유지 시간 |
| `LLM_FALLBACK_ALLOW_ENTRIES` | bool | `false` | 차단기가 열린 동안 규칙 모델의 **진입**을 허용할지(기본은 보유 관리만) |
| `LLM_PRICE_INPUT_USD_PER_MTOK` / `_OUTPUT_` / `_CACHE_READ_` / `_CACHE_WRITE_` | decimal | 없음(`llm/pricing.py` 표) | 단가 덮어쓰기 |

**에이전트·승인**

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `AGENT_CYCLE_INTERVAL_MIN` | int | 10 | 사이클 간격 |
| `AGENT_FIRST_CYCLE_AFTER_OPEN_MIN` | int | 10 | 첫 사이클 = O + 이 값(진입 창 시작과 같게 둔다) |
| `AGENT_LAST_CYCLE_BEFORE_CONT_END_MIN` | int | 30 | 마지막 사이클 = CE − 이 값 |
| `AGENT_CYCLE_DEADLINE_S` | int | 240 | 사이클 전체 기한(승인 대기 제외) |
| `AGENT_DECISION_TTL_S` | int | 120 | 스냅샷 시각부터 판단이 유효한 시간 |
| `AGENT_RECURSION_LIMIT` | int | 25 | LangGraph `recursion_limit` |
| `AGENT_UNIVERSE_SIZE` / `_ETF_QUOTA` / `_MIN_SIZE` | int | 40 / 8 / 10 | 유니버스 크기 / ETF 몫 / 이보다 작으면 진입 차단 |
| `AGENT_UNIVERSE_MIN_ADV_KRW` | int | 5,000,000,000 | 유니버스 편입 최소 일평균 거래대금 |
| `AGENT_SHORTLIST_SIZE` / `AGENT_MAX_HOLDINGS_SHOWN` | int | 12 / 10 | 후보 슬롯 수(`C01`~) / 보유 슬롯 수(`H01`~) |
| `AGENT_REGIME_PROXIES` | list[str] | `069500,229200` | 국면 대용 ETF |
| `AGENT_GATE_MAX_SKIP_MIN` | int | 45 | 변화가 없어도 이 시간마다 한 번은 호출 |
| `AGENT_GATE_HOLDING_MOVE_PCT` / `AGENT_GATE_STOP_NEAR_PCT` | decimal | 1.0 / 1.0 | "의미 있는 변화" 문턱 |
| `AGENT_CONTEXT_MAX_STALE_FRAC` | decimal | 0.3 | 후보 중 stale 비율이 이보다 크면 `market_data_stale` |
| `APPROVAL_MODE` | enum | `auto` | 6.1절. `prod`+`live`에서 `auto`는 `APPROVAL_ALLOW_AUTO_LIVE=true` 필요 |
| `APPROVAL_MANUAL_ABOVE_KRW` | int | 1,000,000 | `manual_above` 문턱(예상 주문 금액) |
| `APPROVAL_TTL_S` / `APPROVAL_SUBMIT_GRACE_S` / `APPROVAL_SWEEP_INTERVAL_S` | int | 120 / 20 / 2 | 요청 수명 / 승인 후 제출 여유 / 스위퍼 주기 |
| `APPROVAL_ALLOW_AUTO_LIVE` | bool | `false` | 실거래 자동 승인 허용 |

**실행·대사·시세**

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `EXEC_SUBMIT_WAIT_S` | float | 3 | `submit`이 접수를 기다리는 기본 시간(넘으면 `PENDING` 반환)이자, `propose`와 `submit`이 시세를 확보하는 기한 |
| `EXEC_ENTRY_MARKETABLE_TTL_S` / `EXEC_ENTRY_PASSIVE_TTL_S` | int | 20 / 120 | 진입 주문의 수명(지나면 취소, 재호가 없음) |
| `EXEC_ENTRY_MARKETABLE_TICKS` / `EXEC_ENTRY_MARKETABLE_MAX_BPS` | int | 2 / 30 | 체결 가능한 매수 지정가 = `min(ask1 + N틱, ask1 × (1 + bps))` |
| `EXEC_EXIT_NORMAL_TICKS_THROUGH` / `EXEC_EXIT_URGENT_TICKS_THROUGH` | int | 3 / 5 | 매도 지정가 = `bid1 − N틱` |
| `EXEC_EXIT_REPRICE_AFTER_S` / `EXEC_EXIT_URGENT_REPRICE_AFTER_S` | int | 5 / 5 | 미체결 시 재호가까지의 시간(아래 최소 간격 이상) |
| `EXEC_EXIT_MAX_REPRICES` / `EXEC_EXIT_FINAL_MARKET` | int / bool | 2 / `true` | 재호가 횟수 / 마지막에 시장가로 전환(접속매매·VI 아님일 때만) |
| `EXEC_REPRICE_MIN_INTERVAL_S` | int | 5 | 재호가 최소 주기. `≥ 2 × 주문 TR 간격 + 2` |
| `EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN` | int | 2 | CE 직전 신규 주문 금지 구간(취소는 허용) |
| `EXEC_PREEMPT_CONFIRM_TIMEOUT_S` / `EXEC_CANCEL_CONFIRM_TIMEOUT_S` | int | 5 / 5 | 선점 취소 / 일반 취소 확인 대기(지나면 조회로 확인) |
| `EXEC_UNKNOWN_FIRST_PROBE_DELAY_S` / `_PROBE_INTERVAL_S` | int | 2 / 5 | `UNKNOWN` 첫 조회 지연 / 조회 주기 |
| `EXEC_UNKNOWN_MATCH_WINDOW_S` / `_ABSENCE_WINDOW_S` / `_MAX_AGE_S` | int | 30 / 20 / 120 | 후보 일치 시간 창 / 부재 증명에 필요한 관찰 시간 / 운영자에게 넘기는 시한 |
| `EXEC_ORDER_POLL_INTERVAL_S` | int | 10 | 살아 있는 주문의 폴링 보조 주기(WS 이벤트가 없을 때) |
| `EXEC_CANCEL_ALL_DEADLINE_S` | int | 60 | 일괄 취소 전체 기한 |
| `EXEC_VI_EXIT_POLICY` | enum | `defer` | VI 보류 중 청산: `defer`(보류) \| `limit`(지정가만 허용) |
| `RECONCILE_LIGHT_INTERVAL_S` / `RECONCILE_FULL_INTERVAL_S` | int | 60 / 300 | 주문·체결 범위 대사(살아 있는 주문이 있을 때) / 전체 대사 |
| `RECONCILE_EVENT_DEBOUNCE_S` | int | 2 | WS 주문·잔고 이벤트 뒤 대사 요청 묶음 시간 |
| `RECONCILE_MISMATCH_CONFIRMATIONS` | int | 2 | 포지션 불일치를 차단으로 올리기 전 연속 확인 횟수 |
| `RECONCILE_CASH_TOLERANCE_KRW` | int | 10,000 | 현금 추정 오차 경고 문턱 |
| `RECONCILE_ADOPT_EXTERNAL` | bool | `true` | 예상 밖 보유를 `EXTERNAL`로 입양(기본 보호 계획 + 그 종목 진입 차단) |
| `MARKETDATA_QUOTE_FLUSH_INTERVAL_S` | float | 1.0 | `quotes_latest` 저장 주기 |
| `MARKETDATA_STALE_AFTER_S` | int | 15 | 감시 종목의 무틱 허용 시간(게이트의 stale 비율 계산용) |
| `MARKETDATA_VI_HOLD_S` / `MARKETDATA_VI_HOLD_TIMEOUT_S` | int | 150 / 180 | VI 프레임 뒤 최소 보류 / 신선한 틱이 없어도 REST로 확인하고 푸는 시한 |
| `MARKETDATA_REST_FALLBACK_INTERVAL_S` / `_MAX_SYMBOLS` | int | 10 / 20 | 스트림 단절 시 REST 보충 주기 / 대상 종목 수 상한 |
| `MARKETDATA_STATUS_RECHECK_INTERVAL_S` | int | 300 | 장중 종목 기준 정보 재조회 주기(거래정지 감지). 0이면 끈다 |
| `MARKETDATA_DAILY_BACKFILL_BARS` / `MARKETDATA_MINUTE_BACKFILL_BARS` | int | 80 / 120 | 장전 백필 봉 수 |
| `MARKET_CLOSING_AUCTION_MIN` | int | 10 | 종가 동시호가 길이(CE = C − 이 값) |

**일정·제어·시스템**

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `SCHED_PLAN_TIME` / `SCHED_MORNING_NOTICE_TIME` / `SCHED_MAINTENANCE_TIME` | `HH:MM` | `00:05` / `08:00` / `20:30` | 고정 시각 작업 |
| `SCHED_WARMUP_BEFORE_OPEN_MIN` / `SCHED_PRE_MARKET_BEFORE_OPEN_MIN` | int | 45 / 30 | O 기준 장전 작업 |
| `SCHED_OPEN_CHECK_AFTER_OPEN_MIN` / `SCHED_OPEN_CHECK_UNTIL_MIN` | int | 1 / 15 | 개장 확인 시작 / 포기 시점 |
| `SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN` | int | 12 | `pre_close` = CE − 이 값 |
| `SCHED_CLOSE_AFTER_CLOSE_MIN` / `SCHED_EOD_REPORT_AFTER_CLOSE_MIN` | int | 5 / 20 | C 기준 마감 작업 |
| `SCHED_DEFAULT_MISFIRE_GRACE_S` / `SCHED_CALENDAR_WARN_DAYS` | int | 60 / 30 | 기본 지각 허용 / 캘린더·세율 만료 경고 |
| `CONTROL_COMMAND_POLL_INTERVAL_S` | float | 0.25 | 명령 폴링 주기(같은 프로세스 생산자는 깨움 이벤트도 쓴다) |
| `CONTROL_COMMAND_TIMEOUT_S` / `CONTROL_LONG_COMMAND_TIMEOUT_S` | int | 30 / 600 | 명령 실행 기한 |
| `CONTROL_HEARTBEAT_INTERVAL_S` ★ / `CONTROL_HEARTBEAT_STALE_S` ★ | int | 5 / 20 | heartbeat 주기 / 이보다 오래되면 "trader 다운" |
| `CONTROL_EVENT_TAIL_INTERVAL_S` ★ / `CONTROL_QUOTE_TAIL_INTERVAL_S` ★ | float | 0.25 / 1.0 | `api`의 이벤트·시세 꼬리 주기 |
| `SYSTEM_CLOCK_SKEW_MARGIN_S` / `_WARN_S` / `_BLOCK_S` | int | 2 / 2 / 30 | 5.1절 |
| `SYSTEM_MIN_FREE_DISK_MB` | int | 500 | 미만이면 진입 차단 + 경고 |
| `SYSTEM_CRASH_LOOP_STARTS` / `SYSTEM_CRASH_LOOP_WINDOW_S` | int | 5 / 300 | 충돌 루프 판정 |
| `SYSTEM_WATCHDOG_LOOP_STALL_S` / `SYSTEM_STARTUP_TIMEOUT_S` / `SYSTEM_GUARD_INTERVAL_S` | int | 30 / 180 / 30 | 루프 정지 판정 / 브로커 단계 시작 기한 / 감시 주기 |
| `SQLITE_BUSY_TIMEOUT_MS` ★ / `SQLITE_BUSY_RETRIES` ★ / `SQLITE_BUSY_RETRIES_CRITICAL` ★ | int | 5000 / 2 / 8 | 5.8절 |
| `SQLITE_TX_SLOW_MS` ★ / `SQLITE_WAL_WARN_BYTES` | int | 100 / 268435456 | 느린 트랜잭션 / WAL 크기 경고 |
| `RETENTION_EVENTS_DAYS` / `_NOTIFICATIONS_DAYS` / `_SCHEDULER_RUNS_DAYS` | int | 90 / 30 / 90 | 보존 기간 |
| `RETENTION_BARS_1M_DAYS` / `_WS_RAW_DAYS` / `_BROKER_CALLS_DAYS` / `_CHECKPOINT_DAYS` / `_EQUITY_INTRADAY_DAYS` / `_SESSIONS_DAYS` | int | 30 / 14 / 30 / 7 / 30 / 30 | 보존 기간 |
| `BACKUP_KEEP_DAILY` | int | 14 | 일일 백업 보관 개수 |
| `SHUTDOWN_BUDGET_S` / `STOP_GRACE_PERIOD_S` | int | 35 / 45 | 종료 예산 / compose `stop_grace_period`와의 교차 확인용 |
| `SHUTDOWN_GRAPH_DRAIN_S` / `SHUTDOWN_CANCEL_ENTRIES_S` / `SHUTDOWN_NOTIFY_DRAIN_S` | int | 5 / 6 / 5 | 종료 단계별 시간(7.7.3절) |

**Telegram** (trader 전용)

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | secret | 없음 | 없으면 Telegram 전체 비활성(`disabled`) |
| `TELEGRAM_ALLOWED_CHAT_IDS` / `TELEGRAM_ALLOWED_USER_IDS` | list[int] | 빈 목록 | 명령·승인을 받아들이는 채팅 / 사용자 |
| `TELEGRAM_NOTIFY_CHAT_IDS` | list[int] | 허용 채팅과 같음 | 알림 수신처 |
| `TELEGRAM_COMMANDS_ENABLED` | bool | `true` | 명령 수신(끄면 알림 전용, poller 없음) |
| `TELEGRAM_API_BASE_URL` | str | `https://api.telegram.org` | 테스트용 덮어쓰기 |
| `TELEGRAM_POLL_TIMEOUT_S` / `TELEGRAM_MIN_INTERVAL_S` | float | 25 / 1.05 | 장폴링 시간(읽기 타임아웃 = +10) / 송신 최소 간격 |
| `TELEGRAM_MAX_ATTEMPTS` / `TELEGRAM_OUTBOX_MAX_PENDING` | int | 8 / 500 | 송신 시도 상한(긴급 알림은 만료까지, 5.10절) / outbox 상한 |
| `TELEGRAM_MAX_COMMAND_AGE_S` / `TELEGRAM_CONFIRM_TTL_S` | int | 120 / 30 | 오래된 명령 무시 / 확인 버튼 수명 |
| `TELEGRAM_NOTIFY_ORDER_ACCEPTED` | bool | `false` | 주문 접수 알림 |

**대시보드·API** (`api` 전용)

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `DASHBOARD_ADMIN_USERNAME` | str | `admin` | 단일 관리자 |
| `DASHBOARD_PASSWORD_HASH` | secret | 없음 | `scrypt$32768$8$1$<salt>$<hash>`. 없으면 로그인 불가(503) |
| `DASHBOARD_SESSION_SECRET` | secret | 없음(필수) | 세션 쿠키·CSRF HMAC 키 |
| `DASHBOARD_SESSION_TTL_S` | int | 43200 | 세션 고정 수명(최대 86400, 연장 없음) |
| `DASHBOARD_COOKIE_SECURE` | `auto`\|`true`\|`false` | `auto` | https면 `Secure` + `__Host-` 접두 |
| `DASHBOARD_LOGIN_MAX_FAILURES` / `DASHBOARD_LOGIN_WINDOW_S` | int | 5 / 300 | 로그인 제한 |
| `API_HOST` / `API_PORT` | str / int | `0.0.0.0` / 8000 | 컨테이너 안 바인드(호스트에는 `127.0.0.1`로만 게시) |
| `API_ALLOWED_ORIGINS` | list[str] | `http://127.0.0.1:8000,http://localhost:8000` | Origin 검사 허용 목록 |
| `API_DOCS_ENABLED` / `API_WEB_DIST_DIR` | bool / path | `false` / `/app/web/dist` | OpenAPI UI / SPA 빌드 위치 |
| `API_COMMAND_WAIT_MS` | int | 3000 | 명령 결과 장폴링 시간(넘으면 202) |
| `API_PAGE_LIMIT_DEFAULT` / `API_PAGE_LIMIT_MAX` | int | 50 / 200 | 페이지 크기 |
| `API_SSE_MAX_CONNECTIONS` / `API_SSE_MAX_PER_SESSION` | int | 16 / 4 | 스트림 상한 |
| `API_SSE_QUEUE_SIZE` / `API_SSE_REPLAY_MAX` / `API_SSE_TICK_INTERVAL_S` | int / int / float | 1000 / 2000 / 1.0 | 스트림별 큐 / 재생 상한 / `tick` 주기(실시간 초) |
| `API_SHUTDOWN_GRACE_S` | int | 5 | uvicorn 정상 종료 대기 |

**시뮬레이터** (`KIWOOM_ENV=sim`에서만 읽는다)

| 이름 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `SIM_CLOCK` | `virtual`\|`scaled`\|`system` | `virtual` | `sim day`는 `virtual`, `dev`는 `scaled` |
| `SIM_SPEED` | float | 60 | `scaled` 배속(최대 60) 또는 `virtual` 페이싱 |
| `SIM_TRADE_DATE` / `SIM_SEED` / `SIM_SCENARIO` | date / int / str | `2026-12-23` / 20261223 / `normal_day` | 가상 하루의 날짜·난수 씨앗·시나리오 |
| `SIM_INITIAL_CASH_KRW` | int | 100,000,000 | 시작 현금 |
| `SIM_TICK_INTERVAL_S` | int | 5 | 종목당 합성 틱 주기 |
| `SIM_LLM_LATENCY_S` | int | 8 | 실제 LLM을 가상 시계에서 부를 때 가상 시간에 청구하는 지연 |
| `SIM_DIALECT` | str | `default` | 와이어 방언 프리셋(14.2절) |

**런타임 변경 가능 키** (`RUNTIME_SETTING_SPECS`, 명령 `settings.set`): `APPROVAL_MODE`, `APPROVAL_MANUAL_ABOVE_KRW`, `LLM_MODE`, `RISK_MAX_POSITIONS`, `RISK_MAX_ENTRIES_PER_DAY`, `RISK_PER_TRADE_PCT`, `RISK_MAX_POSITION_PCT`, `RISK_MAX_GROSS_EXPOSURE_PCT`, `RISK_DAILY_LOSS_LIMIT_PCT`, `RISK_MAX_ORDER_KRW`, `TELEGRAM_NOTIFY_ORDER_ACCEPTED`. 각 항목은 타입·범위·단위·`looser_is`(느슨해지는 방향)·한국어 라벨을 가진다. `prod`에서는 조이는 방향만 허용한다. `sim`·`mock`에서는 느슨하게도 바꿀 수 있지만 프로필 이름 입력 확인이 필요하다. 어떤 경우에도 `HARD_LIMITS`(코드 상수: `RISK_PER_TRADE_PCT ≤ 2.0`, `RISK_MAX_POSITION_PCT ≤ 30`, `RISK_MAX_GROSS_EXPOSURE_PCT ≤ 100`, `RISK_MAX_POSITIONS ≤ 20`, `RISK_MAX_ENTRIES_PER_DAY ≤ 20`, `RISK_DAILY_LOSS_LIMIT_PCT ≤ 10`, `RISK_MAX_ORDER_KRW ≤ 50,000,000`)를 넘을 수 없다.

---

## 7. 핵심 흐름

### 7.1 주문 제출에서 체결까지

전제: 의도는 이미 `APPROVED`다(7.4절 또는 7.5절에서 만들어졌다). `TRADING_MODE=paper`의 의도는 `SHADOWED`로 끝났으므로 여기 오지 않는다.

1. 호출자(그래프 노드, 보호 청산 워커, 명령 처리기)가 `OrderExecutionPort.submit(intent_id, wait_s=…)`을 부른다.
2. `OrderManager`가 **종목별 락**을 잡는다.
3. 사전 확인(트랜잭션 없음): 의도가 `APPROVED`가 아니면 `ALREADY_HANDLED`. `TradingStatePort.permits(purpose)`가 거짓이거나, 종목 차단이 있거나, `SymbolStatus`가 주문 불가(VI 보류·정지)이거나, 단계가 `CONTINUOUS`가 아니거나 `last_order_at`을 지났으면 `BLOCKED`(의도는 `APPROVED`로 남고 `valid_until`까지 다시 시도될 수 있다).
4. 전송 직전 재검사: 진입이면 먼저 계좌를 `ensure_fresh(RISK_MAX_ACCOUNT_AGE_S − 15)`로 확보하고(대개 호출 없음. 승인을 오래 기다린 의도에 걸린다), 그다음 목적에 맞는 신선도로 시세를 확보한다: 규칙의 한도(매수 5초, 재량 매도 10초)의 절반보다 오래됐으면 REST 1회, 보호 청산은 가장 최근 값 + 10초보다 오래됐으면 REST 1회. 확보하지 못해도 여기서 끝내지 않고 재검사가 판정한다. `RiskPort.presubmit`이 거래 상태(진입이면 시스템 건강 조건까지, 10.1절 P1)·틱·제한폭·가격 이탈·현금·매도 가능 수량·한도를 다시 본다. 거부되면 의도 `RISK_REJECTED`(단계 `PRESUBMIT`, 판정 행 저장), 반환값 `REJECTED`.
5. **선기록 1 (내구성 커밋)** — 한 트랜잭션: 의도 청구 CAS(`APPROVED → SUBMITTING`, 조건 `valid_until > now`) + `orders` 행 삽입(`PENDING_SUBMIT`, `client_key = intent_id:seq`, 최종 수량·가격) + `order.created`, `intent.updated`. 종목당 살아 있는 주문 1개 인덱스에 걸리면 롤백하고 `BLOCKED`(사유 `live_order_exists`).
6. 주문 본문을 **매번 새로** 만들고(`tr_orders`) `deadline_at = now + KIWOOM_ORDER_TOTAL_TIMEOUT_S`를 정한다.
7. **선기록 2 (내구성 커밋)**: `PENDING_SUBMIT → SUBMITTING`, `sent_at = now`. 이 커밋 직후에만 `BrokerPort.place_order(request, deadline_at=…, may_send=…)`를 부른다(POST는 그 안에서 나간다). limiter의 주문 차선(우선순위 `HIGH`) 대기는 이 호출 안에 있고, 기한 안에 차례가 오지 않으면 `BrokerNotSent`(사유 `limiter_timeout`) → `NOT_SENT`(사유 `limiter_timeout`, 재전송하지 않는다)로 끝낸다. `may_send`는 차례가 온 뒤 POST 바로 전에 `permits(purpose)`가 참이고 종료 중이 아닌지, 접속매매 중이고 `last_order_at` 전이며 그 종목이 VI 보류·거래정지가 아닌지를 메모리에서 다시 본다: 기다리는 동안 kill·정지·종료가 오거나 시장 조건이 닫힌 주문은 나가지 않는다(`BrokerNotSent`, 사유 `gate_closed`). 그래서 I5가 전송 시각 기준으로 성립한다. 전송은 취소되지 않는 전용 태스크에서 돈다(5.7절).
8. 결과 분류와 처리(예외의 분류는 `core/errors.classify_order_failure()` 하나가 한다):

| 결과 | 주문 상태 | 후속 |
|---|---|---|
| 응답 성공 + 주문번호 | `SUBMITTED`(`attribution=certain`) | 접수 전에 도착해 버퍼에 있던 WS 주문체결 프레임을 적용. 반환 `SUBMITTED` |
| 응답: 업무 거부 | `REJECTED` | 의도 `DONE(BROKER_REJECTED)`, 예약 해제. 종목 사유 거부면 그날 그 종목 진입 차단(`SYMBOL_REJECTED`) |
| 응답: 재인증 코드(8005·8031·8103), 아직 재전송 안 함 | `PENDING_SUBMIT`으로 되돌림(`reauth_resend_used=1`) | 토큰 1회 재발급 후 6단계부터 다시. 발급 간격 때문에 재발급이 불가하면 `NOT_SENT` |
| 응답: 유량 거부(429·1700) | `UNKNOWN`(사유 `rate_limited_refusal`) | 재전송하지 않는다. 거부된 주문이 생성되지 않는다는 보장이 없으므로(잠정) 7.2절의 부재 증명으로 끝낸다. limiter는 간격을 학습 |
| 전송 전에 끝남(`BrokerNotSent`, 사유 `limiter_timeout`·`gate_closed`) | `NOT_SENT`(사유 `limiter_timeout`. `gate_closed`면 막은 쪽에 따라 거래 상태는 `kill_before_send`, 종료는 `shutdown_before_send`, 시장 조건은 `market_before_send`) | 의도 `DONE(NOT_SENT)`, 예약 해제. 재전송하지 않는다 |
| 미도달(`BrokerNotSent`, 그 밖의 사유), 아직 재전송 안 함 | `PENDING_SUBMIT`으로 되돌림(`not_sent_resends=1`) | 기한이 남았으면 6단계부터 다시, 아니면 `NOT_SENT` |
| 미도달, 이미 1회 재전송 | `NOT_SENT` | 의도 `DONE(NOT_SENT)` |
| 애매(`BrokerAmbiguous`): 전송 후 타임아웃, 응답 중 끊김, 5xx, 비JSON, 주문번호 없는 성공, 킷 예외 | `UNKNOWN` | 종목 차단 `UNKNOWN_ORDER`, `order.unknown` → 7.2절. 반환 `UNKNOWN` |
| 응답 문구가 다른 동작을 명시(트립와이어, `BrokerActionMismatch`) | `UNKNOWN` | `HALTED(order_path_fault)`, 종목 차단 `TRIPWIRE`, 긴급 알림 |

9. **체결 수집**: WS 주문체결 프레임 → `(trade_date, broker_order_no)`로 주문을 찾는다. 누적 체결 수량 `cum_qty_after = qty − 미체결 수량`이 원장의 `filled_qty`보다 크면 한 트랜잭션에서: `fills` 삽입(`EXEC`, 증가분), 주문 `filled_qty`·상태 갱신(`PARTIALLY_FILLED`/`FILLED`), 포지션 원장 적용(평균단가·실현손익·비용 추정), `fill.recorded`·`order.updated`·`position.updated`. 커밋 후 버스가 보호 청산(`sync_position`)과 대사 요청을 깨운다. 모르는 주문번호의 프레임은 `SUBMITTING`·`UNKNOWN` 주문의 힌트로 버퍼에 두거나 `foreign_orders`에 기록한다. **WS의 이번-체결량 필드는 절대 더하지 않는다.**
10. **REST 보정**: 주문·체결 범위 대사가 같은 누적 식별자로 빠진 체결을 채우고(`ON CONFLICT DO NOTHING`), 주문당 `ADJ` 1행으로 금액·수수료·세금을 브로커 값에 맞춘다(`fee_tax_source=broker`).
11. **수명·재호가·취소**: 살아 있는 주문은 `price_policy`의 기한을 가진다. 기한이 되면 취소 흐름으로 간다: `order_actions` 선기록(내구성) → `CANCEL_PENDING` → 취소 POST("잔량 전부"는 상수 리터럴로만) → 접수 + 확인(WS 프레임 또는 미체결 조회에서 사라짐) → `CANCELED`(`canceled_qty = qty − filled_qty`). 재호가는 **청산 주문에만** 있다: 취소가 확인되고 잔량이 남고 횟수가 남았으면 새 시세로 `seq + 1` 주문을 4~8단계로 낸다. 단, 그 재호가 취소에 kill·선점·운영자 취소가 합류했거나 그 사이 프로세스가 다시 시작했으면 잇지 않고 사슬을 닫는다. 마지막 단계는 조건이 맞을 때 시장가다. 진입 주문은 재호가하지 않는다.
12. **의도 종료**: 사슬의 마지막 주문이 종결되면 같은 트랜잭션에서 의도 `DONE(result)` + 예약 해제.

### 7.2 애매한 결과 → `UNKNOWN` → 해소

원칙: **`UNKNOWN` 주문은 절대 다시 보내지 않는다.** 그 종목은 해소될 때까지 모든 신규 주문이 막히고, `UNKNOWN`이 하나라도 있으면 전체 신규 진입이 막힌다(규칙 B04).

| 단계 | 동작 |
|---|---|
| R1 격리 | `UNKNOWN` 전이와 같은 트랜잭션에서 종목 차단(`UNKNOWN_ORDER`, 범위 `ALL`)과 `order.unknown` 이벤트. |
| R2 조회 | `EXEC_UNKNOWN_FIRST_PROBE_DELAY_S` 뒤부터 `EXEC_UNKNOWN_PROBE_INTERVAL_S` 간격으로 그 종목의 미체결과 당일 체결을 조회한다(우선순위 `HIGH`). 두 조회가 **모두 전 페이지 성공**해야 한 번의 유효한 관찰이다. |
| R3 일치 | 후보 = 원장이 모르는 브로커 주문 중 종목·방향·수량·가격(지정가)·주문 시각(`sent_at − 오차 여유` ~ `sent_at + EXEC_UNKNOWN_MATCH_WINDOW_S`)이 맞는 것. WS 힌트의 주문번호가 있으면 그것을 우선한다. |
| R4 입양 | 후보가 정확히 1개 → `broker_order_no` 기록, `attribution=adopted`, 브로커 상태대로 `SUBMITTED`/`PARTIALLY_FILLED`/`FILLED`/`CANCELED`로 전이하고 체결을 채운 뒤 차단 해제, `order.resolved`. |
| R5 부재 증명 | 후보가 0개인 유효한 관찰이 연속으로 쌓여 `sent_at`부터 `EXEC_UNKNOWN_ABSENCE_WINDOW_S` 이상을 덮고, 마지막 관찰의 서버 시각(HTTP `Date`)이 `sent_at + 창`을 넘었으면 → `NOT_SENT`(사유 `absent_proven`), 의도 `DONE(NOT_SENT)`, 차단 해제. 보호 청산이었다면 계획이 재무장되어 **새 의도**를 낸다(같은 주문의 재전송이 아니다). |
| R6 사람에게 | 후보가 2개 이상이거나(`attribution=ambiguous`), 조회가 계속 실패해 `EXEC_UNKNOWN_MAX_AGE_S`를 넘으면 → `needs_operator=1`, 차단 유지, 긴급 알림. 운영자가 `order.resolve_unknown`(`adopt` + 주문번호, 또는 `declare_absent`)으로 닫는다. |

뒤늦은 발견: 부재로 닫은 주문과 일치하는 브로커 주문이 나중 대사에서 나타나면 `attribution=late_adopted`로 입양한다. 아직 살아 있는 진입 주문이면 즉시 취소하고, 이미 체결됐으면 포지션을 입양해 기본 보호 계획을 붙이고 그 종목 진입을 차단한다(`LATE_ADOPTION`) — 어느 쪽이든 알림.

부재의 증거력(R5와 7.3절 3단계 공통): 빈 목록은 그 조회가 **우리 주문을 보여 준다는 것이 확인된 환경에서만** 부재의 증거다. 무엇을 확인으로 치는지는 `execution.md`가 정한다. 확인되지 않았으면 주문을 닫지 않고 운영자에게 넘긴다(`needs_operator`, 알림).

### 7.3 대사 사이클

기동 계기: 사이클마다 한 번(`ensure_fresh(0)`, 7.4절 3단계), 주기(주문·체결 범위 60초 — 살아 있는 주문이 있을 때 / 전체 300초 — 장중), WS 주문·잔고 이벤트(2초 디바운스), 시작 복구, `pre_market`, `close`(범위 `EOD`), 운영자 명령. 계좌 TR은 촘촘한 루프에서 부르지 않는다.

1. `reconcile_runs` 행 시작(단일 비행: 진행 중이면 그 결과를 함께 기다린다). 단, 체결·주문 이벤트가 낸 요청은 그보다 먼저 조회를 시작한 실행으로 채워지지 않는다: 그 실행이 끝난 뒤 한 번 더 돈다.
2. **조회**(트랜잭션 밖): `ORDERS` = 미체결 + 당일 체결. `FULL` = 여기에 보유(전 페이지) + 예수금. `fetch_started_at`을 기록한다. 예수금은 보유의 **앞뒤로 두 번** 읽는다(보유와 현금은 다른 순간의 값이라 그 사이의 체결이 없는 손실이나 부푼 자산으로 보인다): 두 값이 다르거나, 읽기 5초 전부터 그 사이에 체결이 기록됐으면 **찢어진 조회**이고 계좌만 한 번 더 읽는다(판정의 세부는 `execution.md` 7.3절 2단계). **전부-아니면-전무**: 하나라도 실패·파싱 불가면 `outcome=FAILED`, 아무것도 반영하지 않고 이전 스냅샷이 그대로 나이를 먹는다.
3. **주문 대조**: 원장의 살아 있는 주문마다 — 빠진 체결 삽입(누적 식별자) → 미체결 목록에 없고 체결이 수량을 채웠으면 `FILLED` → 목록에 없고 `CANCEL_PENDING`이며 접수된(`ACKED`) 취소가 있으면 `CANCELED` 확정 → 그 밖에 목록에 없는 주문(`SUBMITTED`·`PARTIALLY_FILLED`, 접수 증거가 없는 `CANCEL_PENDING`)은 시작이 5초 이상 떨어진 **완전한 조회 두 번에 연속으로** 없을 때만 `CANCELED`로 닫는다(사유 `broker_side`, `CANCEL_PENDING`이었으면 `cancel_confirmed`). 첫 번째 부재에서는 주문을 건드리지 않고 5초 뒤의 주문 범위 대사를 예약한다. 접수가 `fetch_started_at − 5초`보다 늦은 주문의 부재는 세지 않고(경합 회피), 주문이 다시 보이거나 프로세스가 다시 시작하면 처음부터 센다. 세션이 끝난 뒤의 `EOD` 대사는 한 번의 부재로 닫는다(`CANCEL_PENDING`이었으면 `CANCELED`, 아니면 `EXPIRED`).

   **닫힌 주문도 그날은 계속 본다**(WS 프레임과 REST 대사 공통, 보유 대조보다 먼저. REST에서는 `fetch_started_at − 5초` 이후에 닫힌 주문을 이번에 보지 않는다). 브로커 주문번호가 있는 닫힌 주문에 대해: (a) 브로커의 누적 체결이 원장의 `filled_qty`보다 크면 증가분을 `EXEC` 체결로 기장한다. 상태는 그대로 두고 그 주문의 `filled_qty`(`CANCELED`면 `canceled_qty`를 같은 만큼 줄인다)와 포지션을 한 트랜잭션에서 고치며, 이벤트는 7.1절 9단계와 같다. 주문 수량을 넘으면 `FILL_EXCESS`다. (b) 미체결 목록에 있으면 5초 뒤의 주문 범위 대사를 예약하고, 시작이 5초 이상 떨어진 완전한 조회 두 번에 연속으로 있으면 원장이 놓친 살아 있는 주문으로 본다. 외부 주문과 똑같이 막고(아래 표) 자동으로 취소하지 않는다.
4. **모르는 브로커 주문**: `SUBMITTING`·`UNKNOWN` 주문의 후보로 넘기거나, 일치가 없으면 `foreign_orders` 기록 + 종목 차단(`FOREIGN_ORDER`, `ALL`) + 차단성 차이 + 알림. **외부 주문은 자동으로 취소하지 않는다**(운영자의 HTS 주문일 수 있다).
5. **보유 대조**(`FULL`): 살아 있는 주문이 있거나, `fetch_started_at − 5초` 이후에 체결이 기록됐거나 주문이 닫힌 종목은 건너뛴다(그 조회의 매도 가능 수량은 그 주문이 묶고 있던 값일 수 있다). 수량이 같으면 `broker_qty`·`broker_sellable_qty`·`broker_seen_at` 갱신. 다르면 연속 `RECONCILE_MISMATCH_CONFIRMATIONS`회 확인 뒤:

| 차이 | 처리 | 결과 |
|---|---|---|
| 원장 0, 브로커 > 0 | `EXTERNAL` 포지션으로 입양(브로커 평균단가), 기본 보호 계획, 종목 진입 차단(`UNEXPECTED_POSITION`), 경고 | `HEALED` |
| 수량 불일치 | **브로커가 진실**: `ledger_adjustments`로 원장을 맞추고, 차단성 차이 + 종목 진입 차단(`POSITION_MISMATCH`). 한 번에 2종목 이상이면 `HALTED(reconcile_mismatch)` | `BLOCKING` |
| 반대 방향 체결 | `SIDE_MISMATCH` → `HALTED(order_path_fault)` | `BLOCKING` |
| 주문 수량 초과 체결 | `FILL_EXCESS` → `HALTED(execution_fault)` | `BLOCKING` |
| 닫힌 우리 주문이 미체결 목록에 있음(3단계 (b)) | 차이 `FOREIGN_ORDER`(`order_id`를 채운다) + 종목 차단(`FOREIGN_ORDER`, `ALL`) + 알림. 운영자가 그 주문을 정리한 뒤 `reconcile.resolve_diff`로 푼다 | `BLOCKING` |
| 닫힌 주문의 누적 체결이 늘었음(3단계 (a)) | 증가분을 그 주문과 포지션에 기장(차이 `FILL_GAP`). 알림은 `fill.recorded` | `HEALED` |

6. **현금**: 브로커 값을 스냅샷에 저장. 원장 추정과의 오차가 `RECONCILE_CASH_TOLERANCE_KRW`를 넘으면 정보성 차이(브로커 값이 이긴다).
7. **저장**(한 트랜잭션): `account_snapshots`, `equity_snapshots`, `reconcile_runs` 종료, `account.updated`, `reconcile.finished`. 다시 읽어도 찢어졌으면 `account_snapshots`만 쓰고 `equity_snapshots`의 점을 넣지 않으며, 6단계의 현금 대조와 8단계의 한도 평가를 건너뛰고, 전체 대사를 한 번 더 요청한다(평가 자산의 점은 지우거나 고치지 않으므로 의심스러운 값은 넣지 않는다).
8. **사후**: 새 평가 자산의 점을 넣었을 때 그 값으로 일일 손실·낙폭을 평가(`HALTED(daily_loss)` 등), 바뀐 종목의 보호 계획 동기화. 일일 손실의 기준(B05의 시작 자산)은 그날의 첫 점(`AccountRepo.first_equity`)이다. 그날의 첫 전체 대사가 개장 뒤에야 돌면 7단계가 전 거래일의 마지막 평가 자산을 그날의 첫 점으로 먼저 기록한다(늦게 시작한 날에도 전날 종가부터의 손실을 센다. 전 거래일의 점이 없으면 이번 값이 첫 점이다).

가용 현금과 매도 가능 수량은 `portfolio/funds.py`의 함수가 유일한 계산식이다.

- `cash_headroom = orderable_cash_only_krw − Σ(스냅샷에 아직 반영되지 않은 매수 의도의 reserved_cash_krw) − Σ(스냅샷의 broker_as_of 뒤에 접수되어 이미 종결된 매수 주문의 체결 금액과 수수료) − equity_krw × RISK_CASH_BUFFER_PCT / 100`. 음수일 수 있다. `available_cash = max(0, cash_headroom)`. 둘째 합이 없으면 스냅샷 뒤에 접수되어 다 체결된 매수의 돈이 예약이 풀리는 순간 다시 가용으로 보인다. 두 합은 `IntentRepo.reserved_totals(not_reflected_as_of=broker_as_of)` 한 번의 읽기에서 온다(`cash_krw`, `spent_cash_krw`). 수량 산정과 B50은 `available_cash`를, 전송 직전 재검사 P7은 `cash_headroom`을 쓴다. "반영되지 않은" = 상태가 `AWAITING_APPROVAL`·`APPROVED`·`SUBMITTING`이고 그 주문의 접수 시각이 스냅샷의 `broker_as_of`보다 늦거나 아직 접수 전인 것.
- `sellable_qty(symbol) = min(원장 qty, 신선한 broker_sellable_qty) − Σ(스냅샷에 반영되지 않은 살아 있는 매도 주문의 잔량)`.

### 7.4 에이전트 판단 사이클 (승인 대기와 충돌 후 재개 포함)

1. `intraday_cycle` 작업이 슬롯 시각에 깨어난다. `JobRunner` 가드: 거래일, 단계 `CONTINUOUS`, 개장 확인됨, `KILLED` 아님, 단일 비행.
2. `run_cycle(slot)`: `run_id`를 만들고 `agent_runs`에 `RUNNING`으로 삽입(`ON CONFLICT DO NOTHING`). 이미 있으면 그 슬롯은 처리된 것이므로 끝.
3. **대사**: 사이클은 언제나 전체 대사를 한 번 돌린다(R4): `PortfolioPort.ensure_fresh(0)`(이미 도는 전체 대사가 있으면 그 결과를 함께 쓴다). 실패하면 `SKIPPED(account_stale)`. `RISK_MAX_ACCOUNT_AGE_S`는 모델 호출 뒤에 B04가 보는 한도로만 쓴다.
4. **게이트**(11.2절): 호출할 가치가 없으면 `SKIPPED(reason)`. 호출하면 `entries_allowed`를 정한다(거래 상태, 진입 창, 유니버스 크기, 남은 진입 수, LLM 차단기).
5. **스냅샷**: 시세 캐시와 원장만으로 `CycleContext`를 만든다(**이 단계부터 `decide` 노드가 끝날 때까지 REST 호출 0건**. 진입 초안의 시세 확보는 그 뒤, 8단계의 일이다). `context_snapshots`에 저장하고 `decision_valid_until = snapshot_at + AGENT_DECISION_TTL_S`.
6. **그래프 시작**: `RunControlPort.launch(run_id, state)` — 여기서 처음 LangGraph 스레드가 생긴다(`thread_id = run_id`, `durability="sync"`, `recursion_limit` 명시).
7. `decide` 노드: `dec:{run_id}` 판단 행이 이미 있으면 재사용. 없으면 `DecisionModel.decide_cycle`을 `LLM_DEADLINE_S` 기한으로 1회 호출하고, `llm_calls`와 `decisions`(+검증된 `decision_items`)를 한 트랜잭션에 저장. `OK`가 아니거나 `decision_valid_until`을 지났으면 `HOLD_FALLBACK`(사유 기록)이고 의도는 만들지 않는다.
8. `make_intents` 노드: 검증기 V1~V12를 통과한 항목을 `IntentDraft`로 바꾼다(후보 슬롯 → 종목은 **스냅샷에서**, 수량·가격은 코드가). 손절 조이기는 `ProtectiveStopsPort.tighten`으로, 나머지는 `IntentSink.propose`로. `propose`는 매도 먼저, 매수 나중 순서로 초안마다 한 트랜잭션에서 삽입·리스크 판정·사이징·예약·(필요하면) 승인 요청 행까지 끝낸다. 새 진입 초안은 게이트 전에, 그 트랜잭션 밖에서 `MarketDataPort.ensure_quote`·`ensure_book`을 한 번씩 부른다: 기준 나이는 `RISK_MAX_QUOTE_AGE_BUY_S`의 절반(확보와 판정 사이에 흐르는 시간 때문에 다시 낡지 않게), 기한은 초안들이 나눠 쓰는 `EXEC_SUBMIT_WAIT_S`. 판단이 오래 걸려도 B12가 신선한 호가를 보게 하려는 것이고, 확보하지 못하면 B12가 거절한다.
9. `release_ungated` 노드: `APPROVED` 의도를 매도 → 매수 순으로 `submit`. 위험을 줄이는 주문은 승인 대기 전에 이미 나간다.
10. `await_approval` 노드: 이 실행의 `pending` 승인이 남아 있는 동안 `interrupt()`. 인터럽트 앞에는 읽기만 있다.
11. 인터럽트가 돌아오면 `RunRegistry`가 `agent_runs`를 CAS로 `RUNNING → WAITING_APPROVAL`로 바꾸고 반환한다. 작업 슬롯은 여기서 끝난다.
12. 운영자가 대시보드나 Telegram으로 판정한다(7.6절, 8.5절). 답이 없으면 만료 = 거부.
13. **승인 스위퍼**(`APPROVAL_SWEEP_INTERVAL_S`, 판정·만료 이벤트로도 깨어남): `WAITING_APPROVAL`이고 `pending` 승인이 0인 실행을 찾아 CAS `WAITING_APPROVAL → RUNNING`(`rowcount == 1`인 쪽만 진행) 후 `Command(resume={"wake": run_id})`로 재개. 재개하는 것은 trader 하나, 한 번뿐이다.
14. `release_approved` 노드: 승인된 의도를 `submit`(`valid_until = 승인 만료 + APPROVAL_SUBMIT_GRACE_S` 안에서, 전송 직전 재검사가 가격 이탈을 다시 본다).
15. `finalize` 노드: 결과·소요 시간을 기록하고 `DONE`. 노드 예외는 재시도 없이 `finalize`로 가서 `FAILED`가 된다.

충돌·재시작 시의 규칙(시작 5단계에서 한 트랜잭션으로 적용):

| 충돌 시점 | 재시작 후 |
|---|---|
| 그래프 시작 전, LLM 호출 중, 의도 생성 후 제출 전 등 **`RUNNING`이던 모든 실행** | `ABANDONED`. 그 실행의 미청구 의도(`AWAITING_APPROVAL`·`APPROVED`)는 `CANCELED`, 승인 요청은 `canceled`. 오래된 판단으로 주문하지 않는다. 다음 슬롯이 새로 판단한다. |
| 이미 청구된 의도(`SUBMITTING`) | 실행과 무관하게 주문 복구(7.7.2절)가 끝까지 책임진다. |
| `WAITING_APPROVAL` 실행 | **살아남는다.** 체크포인트에서 재개되어 스위퍼가 13단계부터 이어 간다(승인됐고 아직 유효하면 제출, 아니면 그대로 종료). |
| 체크포인트가 없는 `WAITING_APPROVAL`(복원된 원장 등) | `ABANDONED`. |

### 7.5 보호 청산

1. 틱 도착 → `ProtectiveStops.on_tick(symbol, price, at)`: 동기·O(1)로 캐시된 보호 가격과 비교한다. 이탈이 `STOPS_CONFIRM_TICKS`회 연속이거나 `STOPS_HARD_BREACH_TICKS`틱 이상 깊으면 종목을 dirty 집합에 넣는다. 개장 직후 `STOPS_OPEN_GUARD_S` 동안은 깊은 이탈만 본다.
2. 워커가 250 ms 안에 깨어나 dirty 종목마다: 계획 적재 → `permits(EXIT_PROTECTIVE)` 확인(`KILLED`·`execution_fault` 등이면 기록만) → VI 보류면 보류 해제 뒤 재평가로 미룸(`EXEC_VI_EXIT_POLICY=defer`).
3. **선점**: 그 종목에 살아 있는 진입 주문이나 재량 청산 주문이 있으면 먼저 취소(`PREEMPT`)하고 `EXEC_PREEMPT_CONFIRM_TIMEOUT_S`까지 확인을 기다린다(지나면 미체결 조회). 그 사이 부분 체결은 포지션 수량에 반영된다. 마감 청산(`EXIT_EOD`)과 수동 청산(`EXIT_MANUAL`, `trading.flatten` 포함)도 같은 규칙으로 진입·재량 주문을 선점한다(그 청산을 시작한 쪽이 `PREEMPT` 취소를 부른다). 재량 청산은 선점하지 않고 S06이 거부한다. 그 종목에 보호·마감·수동 청산 주문이 이미 살아 있으면 새로 내지 않는다.
4. 계획 CAS `ACTIVE → EXITING`(조건 `plan_version`). 패배하면 다른 워커 반복이 처리 중이다.
5. `IntentSink.propose`로 의도 생성: `intent_id = int:stop:{position_id}:{trigger}:{plan_version}`, 목적 `EXIT_PROTECTIVE`, 수량 = `sellable_qty`, 가격 정책 `EXIT_URGENT`(`bid1 − EXEC_EXIT_URGENT_TICKS_THROUGH`틱, 하한가 이상, 재호가 후 조건이 맞으면 시장가). **승인을 기다리지 않는다.**
6. `submit(intent_id)`. `risk.protective_exit` 이벤트(+ 알림)는 제출 뒤가 아니라 **발동이 확정되면(3단계의 선점 전에) 에피소드당 한 번** 기록한다 — 발동 기록이 취소 왕복을 기다리지 않는다.
7. 결과: 전량 체결 → 포지션 0 → 계획 `CLOSED`. 거부·미전송·부재 증명·부분 청산 뒤 잔량 → `STOPS_RETRY_S` 뒤 계획을 `EXITING → ACTIVE`로 되돌리며 `plan_version + 1`(**재무장**) → 다음 평가가 새 `intent_id`로 다시 시도.
8. **사각지대**: 보유 종목에 `STOPS_STALE_TICK_S` 동안 틱이 없으면 `STOPS_POLL_FALLBACK_S`마다 REST 시세로 평가하고, `STOPS_BLIND_ALERT_S`가 지나면 알림.
9. 보호 청산을 만들 수 있는 것은 `ProtectiveStops`(출처 `STOP`)와 마감 전 점검(출처 `EOD`)뿐이다. 모델의 청산 항목은 `EXIT_DISCRETIONARY`, 운영자의 청산은 `EXIT_MANUAL`이다.

### 7.6 운영자 명령: 대시보드·Telegram → trader → 결과

대시보드 경로:

1. 브라우저가 `POST /api/control/pause`(예)를 보낸다: 세션 쿠키, `X-CSRF-Token`, `Idempotency-Key`(8~128자), 본문 `{"expect": {"profile": "mock-live"}, …}`.
2. `api`: 세션 → Origin → CSRF → 본문 검증 → `expect.profile`이 서버 프로필과 다르면 409 `expectation_failed`. 위험을 **늘리는** 명령(`trading.resume`, `trading.reset`, `settings.set`, `agent.run_now`)은 trader heartbeat가 stale이면 503 `trader_unavailable`. 위험을 **줄이는** 명령은 trader가 죽어 있어도 받아서 쌓는다.
3. 한 트랜잭션: `commands` 삽입(`ON CONFLICT (source, idempotency_key) DO NOTHING`; 같은 키·같은 본문이면 기존 행 반환, 다른 본문이면 409 `idempotency_key_reuse`) + `audit_log`.
4. `api`가 그 명령 행을 `API_COMMAND_WAIT_MS` 동안 지켜본다 → 끝났으면 200, 아직이면 202. 어느 쪽이든 본문은 같은 `CommandOut`.
5. trader `CommandDispatcher`: `CONTROL_COMMAND_POLL_INTERVAL_S`마다(같은 프로세스 생산자는 즉시 깨움) `(priority, id)` 순으로 CAS 청구 `pending → running`. `expires_at ≤ wall_now`인 것은 `expired`. `command.started`.
6. 처리기가 포트만 불러 실행한다(`clock.wait_for(timeout_s)`). 한 트랜잭션에서 `finish(status, result)` + `command.finished`. 동작 자체의 도메인 이벤트(`trading.state_changed` 등)는 그 동작의 트랜잭션에서 이미 기록됐다.
7. `api`의 SSE 꼬리가 이벤트를 내보내고, 브라우저는 해당 토픽 조회를 무효화해 다시 읽는다. 화면은 성공을 가정하지 않는다: `submitting → queued → running → succeeded | failed | rejected | expired`.

Telegram 경로: poller가 업데이트를 받는다 → 허용 채팅·사용자, 메시지 나이(`TELEGRAM_MAX_COMMAND_AGE_S`) 확인 → **`update_offset`을 `kv`에 먼저 저장** → 위험한 명령은 확인 버튼을 보낸다 → 콜백이 오면 `answerCallbackQuery`를 먼저 하고 → trader 자신의 쓰기 연결로 `commands` 삽입(`source=telegram`, `idempotency_key=tg:<update_id>`(`ids.telegram_idempotency_key`: 8자 이상이 되도록 번호를 5자리까지 0으로 채운다), `actor=telegram:<user_id>`) → 5~6단계 → 결과는 outbox를 통해 원래 메시지를 수정해 알린다. `api`에는 Telegram 토큰이 없다.

### 7.7 trader 시작, 복구, 정상 종료

#### 7.7.1 시작 단계

| # | 단계 | 실패 시 |
|---|---|---|
| 0 | 설정 적재·교차 검증·실거래 관문·모르는 변수 검사, 로깅·가림 설정 | 종료 78 |
| 1 | `trader.lock` `flock` | 종료 75 |
| 2 | 원장 열기(`migrate`가 만든 것만), 스키마 검증, `kv meta/profile` 대조 | 종료 78 |
| 3 | 워치독 스레드, heartbeat `starting`, `process_starts` 기록, `system.trader_starting`, 비정상 종료 감지, 충돌 루프 판정(안전 모드 플래그) | — |
| 4 | 거래 상태·런타임 설정·캘린더 적재. **이 단계부터 프로세스는 죽지 않고, 문제는 거래 상태가 지닌다** | `HALTED(calendar_missing)` 등 |
| 5 | 제어 평면 정리(한 트랜잭션): `running` 명령 → `failed(interrupted)` 또는 재대기(`rerun_on_restart`), 만료 처리, `scheduler_runs` → `interrupted`, `notifications.sending` → `pending`, 만료된 승인 → `expired`, **`RUNNING` 실행 → `ABANDONED` + 미청구 의도 `CANCELED`** | `HALTED(ledger_fault)` |
| 6 | 명령 디스패처 **제한 모드**: `trading.kill`, `trading.pause`, `notify.test`만 청구. 대기 중이던 kill의 1단계(상태 `KILLED`, 내구성)는 여기서 즉시 실행 | — |
| 7 | Telegram outbox 워커, `getMe` | 비치명(`disabled`/`degraded`) |
| 8 | 체크포인트 saver(전용 파일), 고아 스레드 삭제 | 에이전트 `disabled` |
| 9 | 브로커 세션: 캐시 토큰 또는 **발급 1회**(간격 준수), 계좌 지문 대조(`KIWOOM_ACCOUNT_NO`가 있으면 그것과 먼저, 이어서 고정된 지문과. 첫 실행이면 고정). 계좌 확인 TR을 쓸 수 없으면(`KIWOOM_WIRE_ACCOUNT_GUARD=false` 또는 `NotSupported`) 지문은 `KIWOOM_ACCOUNT_NO`의 해시, 그것도 없으면 앱 키의 해시로 대체하고, 둘 다 없으면(킷이 키를 쥔 수준 B) 지문 없이 진행한다(수준 B는 그 앞의 `ensure_session()`이 6.6절의 서버 증명을 통과해야 하고, 통과하지 못하면 이 단계의 실패다) — 어느 경우든 `system.config_warning(account_guard_off)`. 안전 모드면 9~11을 건너뛰고 `HALTED(crash_loop)` | 지문 불일치 → `KILLED(account_mismatch)`, 10~12를 건너뛴다. 그 외 실패(뜻밖의 예외 포함) → 60초마다 9단계부터 재시도(시작 단계에 머문다) |
| 10 | 주문 복구(7.7.2절) + 전체 대사 + kill의 2단계(취소 절차) | 9와 같음(대사 결과가 `FAILED`인 것도 실패다) |
| 11 | 스트림: WS 연결·LOGIN·계좌 등록, 시세 서비스, 감시 계획(보유 종목 먼저) | 스트림 없이 진행(REST 보충, 진입은 건강 게이트가 막음) |
| 12 | 모든 보유 포지션에 보호 계획 보장(없으면 기본 계획 + 알림. 오늘의 가격을 모르는 보유의 기본 계획은 가격을 알게 될 때까지 미루고, 오래가면 알린다). 살아 있는 청산 주문·의도가 없는 `EXITING` 계획은 재무장한다(7.5절 7단계) | — |
| 13 | **거래 상태 확정이 먼저다**(새 원장 → `TRADING_INITIAL_STATE`; 저장값 `RUNNING` + 깨끗한 복구 + `TRADING_RESUME_AFTER_RESTART` → `RUNNING`; 복구가 깨끗하지 않으면 해당 `HALTED`). 주문을 낼 수 있는 루프(보호 청산 워커 포함)는 그 뒤에만 시작한다: 일정 구동기 시작(`plan_day` 부팅 실행: **미래 시각만** 등록, 아직 유효한 놓친 작업은 계획 순서로 따라잡기), Telegram poller(`skip_backlog`), AuditWatcher, 승인 스위퍼, 해소 루프, 대사 루프, 시스템 감시. 브로커 단계를 건너뛴 시작(안전 모드, 계좌 불일치)에서는 브로커를 부르는 루프(해소·대사·주문 수명·시세·보호 청산)를 시작하지 않는다 | — |
| 14 | 디스패처 전체 모드, heartbeat `ok`, `system.trader_started`(모드 배너 알림) | — |

9~11단계는 `SYSTEM_STARTUP_TIMEOUT_S`로 묶인다. 넘으면 heartbeat `degraded` + 알림, 재시도는 계속된다.

#### 7.7.2 주문 복구

| 발견된 상태 | 처리 |
|---|---|
| `PENDING_SUBMIT` | 선기록 2가 없었으므로 **전송되지 않았음이 증명된다** → `NOT_SENT`, 의도 `DONE(NOT_SENT)`. |
| `SUBMITTING` | 전송됐을 수 있다 → `UNKNOWN` → 7.2절. |
| `UNKNOWN` | 해소 루프 재개(관찰 창은 재시작 시각부터 다시 센다). |
| `SUBMITTED`, `PARTIALLY_FILLED` | 주문·체결 대사로 현재 상태에 맞춘다. 전날 주문이면 그날의 주문 내역으로 빠진 체결을 먼저 채우고 `EXPIRED`로 닫는다(내역을 얻지 못했을 때의 처리는 `execution.md` 5.9절). |
| `CANCEL_PENDING`, `order_actions`의 `SENDING` | 미체결 조회로 확인(부재의 판정은 7.3절 3단계): 사라졌으면 `CANCELED`·`CONFIRMED`, 남아 있으면 취소 재시도. |
| 브로커에만 있는 주문 | 7.3절 4단계. |

#### 7.7.3 종료 순서 (하나의 순서, 하나의 예산)

T0 = 첫 SIGTERM/SIGINT(`loop.add_signal_handler`). 예산 `SHUTDOWN_BUDGET_S` = 35초. compose `stop_grace_period` = 45초(예산 + 10). 종료 중의 두 번째 신호는 기록만 한다. 깨끗하면 종료 코드 0.

| # | 프로세스 | 시한(T0+초) | 동작 |
|---|---|---|---|
| A1 | api | 1 | uvicorn 수신 중단, 새 요청 503 `shutting_down` |
| A2 | api | 3 | `StreamHub.close()`: 모든 스트림에 `bye {reason: "shutdown"}` 후 닫기 |
| A3 | api | 8 | uvicorn 정상 종료(`API_SHUTDOWN_GRACE_S`), 진행 중 요청 완료 |
| A4 | api | 10 | heartbeat `stopped`, 원장 연결 닫기, 종료 0 (api 단독 예산 10초, compose 15초) |
| T1 | trader | 1 | 접수 중단: `stopping` 플래그, 일정 `pause()`, 디스패처 청구 중단, Telegram poller 정지, heartbeat `stopping`, `system.trader_stopping` |
| T2 | trader | 6 | 에이전트 배수: 진행 중 LLM 호출 취소(`CANCELLED` → HOLD), 그래프 실행이 체크포인트 경계에 닿도록 `SHUTDOWN_GRAPH_DRAIN_S` 대기, `WAITING_APPROVAL`이 아닌 실행은 `ABANDONED` + 미청구 의도 `CANCELED` |
| T3 | trader | 8 (T2와 병행) | 대기 중인 **진입** 주문 취소(최선 노력, `SHUTDOWN_CANCEL_ENTRIES_S`). 청산 주문은 그대로 둔다. 포지션은 절대 정리하지 않는다 |
| T4 | trader | 14 | 진행 중 주문·취소 POST는 **취소하지 않고** 각자의 기한(`KIWOOM_ORDER_TOTAL_TIMEOUT_S`)까지 기다린다 |
| T5 | trader | 16 | 일정: 진행 중 작업 대기 → `shutdown(wait=False)` → `sleep(0)` |
| T6 | trader | 18 | 동결·기록(내구성): 아직 `SUBMITTING`인 주문 → `UNKNOWN`(버리지 않는다), `scheduler_runs` → `interrupted`, `running` 명령 → `failed(interrupted)`, `system.trader_stopped`(보고서 포함) |
| T7 | trader | 20 | WebSocket 닫기, reader 태스크 합류 |
| T8 | trader | 25 | outbox 비우기(`SHUTDOWN_NOTIFY_DRAIN_S`): 정지 알림 송신 |
| T9 | trader | 27 | HTTP 클라이언트 닫기(키움 조회·주문, Telegram), `DecisionModel.aclose()` |
| T10 | trader | 28 | 이벤트 버스 닫기, Supervisor의 남은 태스크 취소·대기 |
| T11 | trader | 30 | 마지막 heartbeat `stopped`, 체크포인트 saver 연결 닫기, 원장 연결 닫기, `flock` 해제 |
| T12 | trader | — | 종료 코드 0 |
| 하드스톱 | 둘 다 | 35 (api 10) | 워치독 스레드가 `os._exit(124)` |

`kiwoom-agent dev`와 `sim day --serve`(한 프로세스)는 A1~A4를 먼저, 이어서 T1~T12를 실행한다(합계 예산 45초). `TraderApp.shutdown()`은 프로세스 안에서도 부를 수 있고 `ShutdownReport`를 돌려준다(테스트·가상 하루).

### 7.8 가상 시계 하루 (테스트와 시연)

1. `kiwoom-agent sim day --date 2026-12-23 --seed 20261223 --scenario normal_day` → `run_virtual(main)`이 `VirtualEventLoop`를 만들고 `VirtualClock`을 08:20 KST에 맞춘다.
2. 시나리오와 seed로 `SimKiwoom`을 만든다. 전면은 프로세스 내(`SimTransport`, `MemWsConnector`)다. 시뮬레이터의 시장도 같은 가상 시계로 틱을 예약한다.
3. 설정은 dict에서 만든다(sim 프리셋: heartbeat 30초, 명령 폴링 1초, 시세 저장 5초 — 가상 시계에서는 타이머 하나가 루프 한 바퀴이기 때문). 실행 디렉터리는 매번 새로 만든다: `${DATA_DIR}/sim-live/run-<trade_date>-<seed>-<k>/`(k는 비어 있는 가장 작은 수). `--data-dir`로 지정하면 비어 있어야 한다. `migrate`를 프로세스 안에서 실행.
4. `build_trader_app(settings, overrides)`: 시계, 벽시계(순수 가상 실행에서는 가상 시계에 묶인 구현, `--serve`에서는 실제 벽시계), `IdFactory`, `Rng`, HTTP 전송, WS 커넥터, Telegram 전송(가짜), `DecisionModel`, `connect=tracked_connect`를 덮어쓴다. 그 밖의 코드는 프로덕션과 같다.
5. `app.start()` — 7.7.1절과 같은 단계.
6. `ClockJobRunner.run(08:20, 16:05)`: `JobPlan.slots()`를 차례로 `sleep_until`하고, 작업을 **기다리지 않고** 이름 있는 태스크로 띄운다(겹치면 `skipped`, 허용 지각을 넘으면 `missed`). APScheduler 구동기와 같은 `JobRunner`·같은 작업 함수를 쓴다.
7. 가상 시간은 **루프가 한가할 때만** 흐른다: 준비된 콜백 없음, 실제 I/O 없음, 추적 중인 스레드 작업(SQLite) 없음 → 가장 이른 타이머 묶음으로 건너뛴다. 보호 청산 워커·해소 루프·스위퍼·대사 루프·디스패처가 같은 시계에서 자므로 프로덕션과 같은 순서로 끼어든다.
8. 장 종료 후 배수 → `app.shutdown()`(7.7.3절, 가상 시간) → 불변식 I1~I14, 시뮬레이터 예절 감사, 원장·일지 해시 → `DayReport`. 통과면 종료 0.
9. 정체 감지: 실제 5초 동안 타이머 없이 태스크만 남으면 `VirtualTimeStall`(태스크 덤프). 실제 60초를 넘으면 실패(`DAYRUN_MAX_WALL_S`).
10. 시연: `kiwoom-agent sim day --scenario demo_day --wall 60 --serve --hold` — `--wall`은 가상 하루를 실제 60초에 맞춰 늦추고, `--serve`는 같은 프로세스에서 API를 실제 루프백 소켓에 띄우며(정체 감지 끔, 대시보드 읽기 연결은 추적 안 함), `--hold`는 하루가 끝난 뒤에도 서빙을 유지한다(`system.sim_finished` + 대시보드 "시뮬레이션 종료" 배너). 이어서 `kiwoom-agent export --data-dir <실행 디렉터리>`.
11. 실제 LLM을 가상 시계에서 부를 때는 `clock.hold()`가 네트워크 호출 동안 가상 시간을 멈추고, 끝나면 `SIM_LLM_LATENCY_S`만큼만 청구한다.

---

## 8. 상태 기계 (전이표)

전이표는 `core/transitions.py`의 데이터다. 서비스는 `apply(table, state, trigger)`로 정당성을 확인한 뒤 CAS로 쓴다. 표에 없는 조합은 전부 `IllegalTransition`이다. 모든 전이는 같은 트랜잭션에서 이벤트를 남긴다.

### 8.1 `OrderIntent`

| 상태 | 계기 | 다음 상태 | 부작용 |
|---|---|---|---|
| (없음) | `propose`: 게이트 거부 | `RISK_REJECTED` | 판정 행 저장, `intent.created`, `risk.verdict_recorded` |
| (없음) | `propose`: 통과, `TRADING_MODE=paper` | `SHADOWED` | 판정 행 저장. 예약·승인·전송 없음 |
| (없음) | `propose`: 통과, 사람 승인 필요 | `AWAITING_APPROVAL` | 현금·수량 예약, `approvals` 행(`pending`), `approval.requested`, 알림 outbox — 모두 한 트랜잭션 |
| (없음) | `propose`: 통과, 승인 불필요 | `APPROVED` | 현금·수량 예약 |
| `AWAITING_APPROVAL` | 승인 CAS(`approve`) | `APPROVED` | `valid_until = expires_at + APPROVAL_SUBMIT_GRACE_S` |
| `AWAITING_APPROVAL` | 승인 CAS(`deny`) | `DENIED` | 예약 해제 |
| `AWAITING_APPROVAL` | 승인 만료 | `EXPIRED` | 예약 해제 |
| `AWAITING_APPROVAL` | 실행 `ABANDONED`, kill, pause·halt(진입 의도), 운영자 취소 | `CANCELED` | 예약 해제, 승인 `canceled` |
| `APPROVED` | `submit` 청구 CAS(`valid_until > now`) | `SUBMITTING` | 같은 트랜잭션에서 주문 행 `PENDING_SUBMIT`(선기록 1) |
| `APPROVED` | 전송 직전 재검사 거부 | `RISK_REJECTED` | 판정 행(`PRESUBMIT`), 예약 해제 |
| `APPROVED` | `valid_until` 경과(스위퍼 패스) | `EXPIRED` | 예약 해제 |
| `APPROVED` | 실행 `ABANDONED`, kill, pause·halt(진입 의도), 종료 배수 | `CANCELED` | 예약 해제 |
| `SUBMITTING` | 사슬의 마지막 주문 종결 | `DONE` | 예약 해제. `result`: 체결 합 = 수량 → `FILLED`; 0 < 체결 합 < 수량 → `PARTIALLY_FILLED`; 체결 0이고 마지막 주문이 `CANCELED`·`EXPIRED` → `UNFILLED`; `REJECTED` → `BROKER_REJECTED`; `NOT_SENT` → `NOT_SENT` |
| `RISK_REJECTED`, `DENIED`, `EXPIRED`, `CANCELED`, `SHADOWED`, `DONE` | 무엇이든 | — | 종결 |

주문이 `UNKNOWN`인 동안 의도는 `SUBMITTING`에 머문다. pause·halt는 **진입 의도만** 취소한다(청산 의도는 허용 행렬에 따라 계속 간다). kill은 전부 취소한다.

### 8.2 `Order`

살아 있는 상태(종목당 1개 유일 인덱스의 대상): `PENDING_SUBMIT`, `SUBMITTING`, `SUBMITTED`, `PARTIALLY_FILLED`, `CANCEL_PENDING`, `UNKNOWN`.

| 상태 | 계기 | 다음 상태 | 부작용 |
|---|---|---|---|
| (없음) | 의도 청구 | `PENDING_SUBMIT` | 선기록 1(내구성), `order.created` |
| `PENDING_SUBMIT` | 선기록 2 커밋 | `SUBMITTING` | `sent_at` 기록, 직후 POST |
| `PENDING_SUBMIT` | 재전송 불가, kill·종료(전송 전), 복구 시 발견 | `NOT_SENT` | 의도 종결 평가 |
| `SUBMITTING` | 접수 성공(주문번호 있음) | `SUBMITTED` | `broker_order_no`, 버퍼된 WS 프레임 적용 |
| `SUBMITTING` | 업무 거부 | `REJECTED` | `reject_code`, 의도 종결 |
| `SUBMITTING` | 미도달 + 재전송 가능 | `PENDING_SUBMIT` | `not_sent_resends = 1` |
| `SUBMITTING` | 재인증 코드 + 재전송 가능 | `PENDING_SUBMIT` | `reauth_resend_used = 1`, 토큰 재발급 |
| `SUBMITTING` | limiter 기한 초과, 전송 직전 확인이 거짓(`gate_closed`), 미도달 + 재전송 소진 | `NOT_SENT` | 의도 종결 |
| `SUBMITTING` | 애매한 결과, 유량 거부, 트립와이어, 복구 시 발견, 종료 T6 | `UNKNOWN` | 종목 차단, `order.unknown`, 해소 시작 |
| `SUBMITTED` | 누적 체결 증가(< 수량) | `PARTIALLY_FILLED` | `fills` 삽입, 포지션 적용 |
| `SUBMITTED`, `PARTIALLY_FILLED` | 누적 체결 = 수량 | `FILLED` | `fills` 삽입, 포지션 적용, 의도 종결 평가 |
| `SUBMITTED`, `PARTIALLY_FILLED` | 취소 요청(선기록, 내구성) | `CANCEL_PENDING` | `order_actions` `PENDING → SENDING`, 취소 POST |
| `SUBMITTED`, `PARTIALLY_FILLED` | 브로커 쪽 소멸(대사: 완전한 조회 두 번에 연속으로 없음, 7.3절 3단계) | `CANCELED` | `canceled_qty`, 사유 `broker_side` |
| `SUBMITTED`, `PARTIALLY_FILLED` | 장 종료 뒤 미체결 소멸(EOD 감사) | `EXPIRED` | 의도 종결 평가 |
| `CANCEL_PENDING` | 누적 체결 증가(< 수량) | `CANCEL_PENDING` | `fills` 삽입(상태 유지) |
| `CANCEL_PENDING` | 취소 확인(WS 확인, 접수된 취소 뒤 목록에 없음, 접수 증거가 없으면 두 번 연속 없음) | `CANCELED` | `canceled_qty = qty − filled_qty`, 액션 `CONFIRMED`, 재호가 평가 |
| `CANCEL_PENDING` | 취소 전에 전량 체결 | `FILLED` | 액션 `MOOT` |
| `CANCEL_PENDING` | 취소 거부·실패 후 조회에서 여전히 살아 있음 | `SUBMITTED` 또는 `PARTIALLY_FILLED` | 액션 `REJECTED`/`NOT_SENT`, 재시도 정책(5.10절: 전송된 시도 최대 3) |
| `UNKNOWN` | 입양(R4), 운영자 `adopt` | 브로커 상태대로 `SUBMITTED`·`PARTIALLY_FILLED`·`FILLED`·`CANCELED` | `attribution = adopted`, 차단 해제, `order.resolved` |
| `UNKNOWN` | 부재 증명(R5), 운영자 `declare_absent` | `NOT_SENT` | 사유 `absent_proven`, 차단 해제 |
| `NOT_SENT`(사유 `absent_proven`) | 뒤늦은 발견 | 브로커 상태대로 | `attribution = late_adopted`. **종결 상태에서 나가는 유일한 전이** |
| `FILLED`, `CANCELED`, `REJECTED`, `EXPIRED`, `NOT_SENT`(그 외) | 무엇이든 | — | 종결. 상태는 더 바뀌지 않는다. 뒤늦게 확인된 체결은 같은 상태에서 수량을 고치며 `EXEC` 행으로(7.3절 3단계), 금액 보정은 `ADJ` 행으로만 |

취소 시도(`OrderAction`)의 기계는 `core/transitions.ORDER_ACTION_TRANSITIONS`다(위 표의 부작용 열에서 끌어냈다): `PENDING →(send) SENDING →(ack) ACKED →(confirm) CONFIRMED`. `SENDING`의 다른 결과는 `REJECTED`(업무 거부), `NOT_SENT`(미도달), `UNKNOWN`(애매). `ACKED`·`UNKNOWN`은 주문이 먼저 전량 체결되면 `MOOT`, `UNKNOWN`은 조회 결과에 따라 `CONFIRMED`·`REJECTED`·`NOT_SENT`로 닫힌다. `PENDING`은 전송 전에 `NOT_SENT`·`MOOT`로 닫힐 수 있다. 종결은 `CONFIRMED`, `MOOT`, `NOT_SENT`, `REJECTED`.

### 8.3 `TradingState`

모든 변경은 내구성 커밋, `version + 1`, `trading.state_changed`, Telegram 알림. 허용 행렬은 3.4절.

| 상태 | 계기 | 다음 상태 | 부작용 |
|---|---|---|---|
| `RUNNING` | `trading.pause` | `PAUSED(operator)` | 대기 중 진입 의도 취소 |
| `RUNNING` | 개장 미확인(O + 15분) | `PAUSED(market_not_open)` | `prev_state` 저장 |
| `PAUSED(market_not_open)` | 개장 확인 | `prev_state` | — |
| `RUNNING`, `PAUSED` | `halt(reason)`: 리스크 위반·결함 | `HALTED(+reason)` | `prev_state` 저장, 대기 중 진입 의도 취소, 대기 중 진입 주문 취소 |
| `HALTED` | `halt(다른 reason)` | `HALTED` | 사유 집합에 추가 |
| `PAUSED` | `trading.resume`(전제 충족) | `RUNNING` | — |
| `HALTED` | `trading.reset` | `PAUSED(operator)` | 사유 비움, 운영자 확인 기록(`audit_log`) |
| `HALTED` | 자동 해제: 사유 ⊆ {`daily_loss`, `consecutive_losses`}이고 다음 거래일 `pre_market` / `calendar_missing`뿐이고 캘린더 행 생김 | `prev_state` | — |
| 모든 상태 | `trading.kill`, `account_mismatch` | `KILLED` | 즉시: 열린 의도 전부 취소, 승인 `canceled`. 이어서 전 주문 취소 절차(브로커 세션이 없으면 세션 복구 뒤) |
| `KILLED` | `trading.reset` | `PAUSED(operator)` | — |
| `KILLED` | `trading.resume`, `halt(reason)` | `KILLED` | resume은 `state_forbidden`으로 거부. halt는 사유만 기록 |
| `RUNNING` / `PAUSED(operator)` | 각각 `trading.resume` / `trading.pause`(이미 그 상태) | 같은 상태 | 변화 없음. 명령은 멱등 성공으로 응답 |
| `PAUSED` | `trading.pause`(다른 사유로 멈춰 있음) / 개장 미확인 | `PAUSED` | 사유 집합에 `operator` / `market_not_open`을 더한다. 개장 확인은 `market_not_open`만 지우고, 다른 사유가 남으면 `PAUSED`에 머문다 |
| `HALTED` | `trading.pause` | `HALTED` | 상태는 그대로, `prev_state := PAUSED`(자동 해제가 `RUNNING`이 아니라 `PAUSED(operator)`로 떨어지게) |
| `HALTED`, `KILLED` | 개장 미확인, 개장 확인 / `KILLED`의 `trading.pause` | 같은 상태 | 변화 없음(쓰지 않는다) |
| `HALTED` / `RUNNING`, `PAUSED` | `trading.resume` / `trading.reset` | — | 금지(`IllegalTransition` → 명령 `rejected(state_forbidden)`) |

사유 집합의 규칙(계산은 `core/transitions.plan_trading_change()`, 표의 데이터는 `TRADING_TRANSITIONS`): `HALTED`로 들어갈 때 사유 집합은 그 정지 사유 하나로 새로 시작한다(직전의 멈춤은 `prev_state`로만 남는다). kill은 `HALTED`·`KILLED`에서는 기존 사유를 유지한 채 kill 사유를 더하고, `RUNNING`·`PAUSED`에서는 kill 사유만 남긴다. 자동 해제와 `trading.reset`으로 `PAUSED`에 돌아오면 사유는 `operator` 하나다. 상태·사유·`prev_state`가 모두 그대로면 쓰지 않고 `version`도 올리지 않는다.

### 8.4 WebSocket 연결 (`WsState`)

| 상태 | 계기 | 다음 상태 | 부작용 |
|---|---|---|---|
| `DISCONNECTED` | `start()` | `CONNECTING` | 소켓 연결(명시적 TLS, 프록시 없음) |
| `CONNECTING` | 소켓 열림 | `LOGGING_IN` | LOGIN 프레임(토큰) 전송 |
| `CONNECTING` | 실패·기한 초과 | `BACKOFF` | 대기 시간 증가(1, 2, 5, 10, 30초 + 지터) |
| `LOGGING_IN` | LOGIN 성공 응답 | `REGISTERING` | 계좌 실시간(주문체결·잔고) 등록, 장운영 정보는 별도 등록, 감시 계획을 `WsControlPacer`(제어 프레임 간격 300 ms)로 순차 등록 — 전부 **로컬 상태에서** 재구성 |
| `LOGGING_IN` | 실패 응답·기한 초과 | `BACKOFF` | 인증 코드면 `TokenManager`에 통지(재발급은 간격 준수) |
| `REGISTERING` | 등록 응답 수신 완료 | `LIVE` | `broker.stream_state`, 대사 요청(끊긴 동안의 이벤트는 재전송되지 않는다고 가정) |
| `REGISTERING` | 일부 등록 거부 | `LIVE` | 거부 목록을 `WatchReport`로, 경고 |
| `REGISTERING` | 소켓 끊김·기한 초과 | `BACKOFF` | `CONNECTING`·`LOGGING_IN`의 실패와 같다 |
| `LIVE` | PING 프레임 | `LIVE` | **받은 그대로** 되돌려 보낸다 |
| `LIVE` | 감시 계획 변경 | `LIVE` | 차이만 등록·해제(페이싱) |
| `LIVE` | 프레임 워치독 만료, 소켓 끊김 | `BACKOFF` | 시세 stale 표시, REST 보충 시작, `broker.stream_state` |
| `BACKOFF` | 대기 만료 | `CONNECTING` | — |
| `BACKOFF` | 60초 안에 5회 실패 | `SUSPENDED` | 60초 휴지, 알림(같은 토큰의 중복 세션 의심) |
| `SUSPENDED` | 휴지 만료 | `CONNECTING` | — |
| 모든 상태 | `stop()` | `CLOSED` | 정상 닫기, reader 합류 |

### 8.5 승인 요청

권위는 `approvals` 행 하나다. 상태를 바꾸는 문장은 trader 안의 CAS 하나뿐이고, Telegram 버튼과 대시보드는 둘 다 명령 `approval.decide`를 만든다.

| 상태 | 계기 | 다음 상태 | 부작용 |
|---|---|---|---|
| (없음) | `propose`에서 승인 필요 | `pending` | 행 생성(`nonce`, `expires_at = now + APPROVAL_TTL_S`), `approval.requested`, 버튼 달린 알림 |
| `pending` | `approval.decide(approve)`: `UPDATE … SET status='approved' WHERE approval_id=? AND status='pending' AND expires_at > ?`가 1행 | `approved` | 같은 트랜잭션: 의도 `APPROVED`, `approval.decided`, 원 메시지 수정 알림. 커밋 후 스위퍼 깨움 |
| `pending` | `approval.decide(deny)` 같은 CAS | `denied` | 의도 `DENIED`, 예약 해제, 스위퍼 깨움 |
| `pending` | 스위퍼: `expires_at ≤ now` | `expired` | 의도 `EXPIRED`, `approval.expired`. **만료는 언제나 거부다** |
| `pending` | 실행 `ABANDONED`, kill, pause·halt, 의도 취소 | `canceled` | 원 메시지 수정 알림 |
| `approved`, `denied`, `expired`, `canceled` | `approval.decide` | 변화 없음 | CAS 0행 → 명령 `rejected(precondition_failed)` + 현재 행. 같은 판정의 반복은 멱등 성공 |

Telegram 콜백은 `approval_no`와 `nonce`가 행과 모두 일치해야 한다(오래된 버튼·복원된 원장의 버튼 차단).

### 8.6 보조 기계: `AgentRun`, `PositionPlan`

| 기계 | 상태 | 계기 | 다음 상태 |
|---|---|---|---|
| `AgentRun` | (없음) | 슬롯 시작 | `RUNNING` |
| | `RUNNING` | 대사 실패·게이트 건너뜀 | `SKIPPED` |
| | `RUNNING` | `interrupt` 반환 | `WAITING_APPROVAL` |
| | `WAITING_APPROVAL` | 스위퍼 CAS(대기 승인 0) | `RUNNING` |
| | `RUNNING` | `finalize` | `DONE` 또는 `FAILED` |
| | `RUNNING` | 재시작·종료 배수 | `ABANDONED` |
| | `WAITING_APPROVAL` | 체크포인트 없음 | `ABANDONED` |
| `PositionPlan` | (없음) | 포지션 수량 0 → 양수, 또는 계획 없는 보유 발견 | `ACTIVE` |
| | `ACTIVE` | 보호 가격 이탈 확정(CAS, `plan_version`) | `EXITING` |
| | `ACTIVE` | 수준 갱신(본전·추적·조이기) | `ACTIVE`(손절가는 **올라가기만** 한다) |
| | `EXITING` | 포지션 수량 0 | `CLOSED` |
| | `EXITING` | 청산 실패·잔량 남음(`STOPS_RETRY_S` 뒤) | `ACTIVE`(`plan_version + 1`) |
| | `ACTIVE` | 다른 경로로 포지션 0 | `CLOSED` |

---

## 9. 저장소

### 9.1 파일 배치

```
${DATA_DIR}/${PROFILE}/
  ledger.sqlite3          원장 (WAL). 생성은 migrate만 한다
  checkpoints.sqlite3     LangGraph 체크포인트 (전용 연결, synchronous=NORMAL)
  trader.lock             flock
  reports/<trade_date>/   내보내기 결과
  backups/                ledger-<YYYYMMDD>.sqlite3 (+ sha256)
  conformance/            doctor --capture 결과(가림 처리된 JSON lines)
${STATE_DIR}/${PROFILE}/kiwoom_token.json     trader 전용 볼륨
```

프로필마다 디렉터리가 다르므로 테이블에는 `env`·`account` 컬럼이 없다. 한 원장에는 한 프로필·한 계좌의 기록만 있다(`kv meta/profile`, `kv meta/account`가 보증).

### 9.2 테이블 목록 (50개)

"작성자"는 그 테이블에 쓰는 유일한 프로세스다. trader = 프로필 락을 쥔 프로세스(평소 `trader`, 멈춰 있을 때의 `doctor`·`export`·`restore`도 같은 락을 쥔다). 전체 DDL은 `docs/design/storage.md`와 `storage/migrations/0001_initial.sql`이 확정하되, 아래의 테이블·키·관계·작성자는 여기서 고정한다. 모든 테이블은 `STRICT`.

| # | 테이블 | 목적 | 기본 키 / 유일 키 | 관계 | 작성자 |
|---|---|---|---|---|---|
| 1 | `schema_migrations` | 적용된 마이그레이션 | `version` | — | migrate |
| 2 | `kv` | 런타임 키-값(`meta/*`, `telegram/update_offset`, `scheduler/plan`, `broker/learned_limits`, `risk/canary`, `market/open_confirmed`, `llm/breaker`, `system/config`, `broker/wire_switches`. 키 이름은 `core/ports_repos.KV_*` 상수) | `(namespace, key)` | — | migrate(`meta/*`), trader |
| 3 | `runtime_settings` | 런타임 설정 덮어쓰기 | `key` | — | trader |
| 4 | `trading_state` | 거래 상태 한 행(`state`, `reasons_json`, `prev_state`, `version`) | `id = 1` | — | trader |
| 5 | `commands` | 명령 큐 | `id`; `UNIQUE(source, idempotency_key)` | — | 삽입: api·trader·CLI / 갱신: trader |
| 6 | `events` | 이벤트 로그(추가 전용) | `id AUTOINCREMENT` | `correlation`으로 느슨히 연결 | trader |
| 7 | `heartbeats` | 컴포넌트 생존 | `component` | — | 각 프로세스가 자기 행만 |
| 8 | `audit_log` | 운영자 행위 기록(추가 전용) | `id` | `command_id`(선택) | api(대시보드), trader(Telegram·시스템), CLI(명령을 넣으며 남기는 감사 행, 역할 `CLIENT`) |
| 9 | `auth_sessions` | 대시보드 세션 | `sid` | — | api. 예외 둘: trader의 `maintenance_daily`가 오래된 행을 지우고(9.3절), `restore`가 모든 세션을 폐기한다 |
| 10 | `scheduler_runs` | 작업 실행 기록 | `id`; `UNIQUE(run_key)` | — | trader |
| 11 | `process_starts` | 시작 기록(충돌 루프 판정) | `id` | — | trader |
| 12 | `notifications` | Telegram outbox | `id`; `UNIQUE(chat_id, dedupe_key)` | `approval_id`, `event_id`(선택) | trader |
| 13 | `artifacts` | 생성 파일 목록 | `id`; `UNIQUE(rel_path)` | — | trader |
| 14 | `instruments` | 종목 기준 정보 | `symbol` | — | trader |
| 15 | `market_calendar_years` | 연도별 캘린더 상태(`final`\|`projected`) | `year` | — | migrate(시드), trader |
| 16 | `market_days` | 날짜별 개장 여부·시각 | `date` | → `market_calendar_years` | migrate(시드), trader(`source=operator`) |
| 17 | `fee_schedules` | 수수료 일정 | `id`; `UNIQUE(env, instrument_class, side, effective_from, source)` | — | migrate(시드), trader(`calibrated`) |
| 18 | `tax_schedules` | 세율 일정(`effective_to NOT NULL`) | `id`; `UNIQUE(env, market, instrument_class, effective_from)` | — | migrate(시드), trader |
| 19 | `watchlist_entries` | 유니버스·감시 우선순위 | `symbol` | → `instruments` | trader |
| 20 | `symbol_blocks` | 종목 차단 | `id`; 활성 행 `UNIQUE(symbol, reason) WHERE cleared_at IS NULL` | — | trader |
| 21 | `prompt_versions` | 프롬프트 본문과 해시 | `version` | — | trader |
| 22 | `agent_runs` | 사이클 실행 | `run_id`; `UNIQUE(trade_date, kind, slot)` | — | trader |
| 23 | `context_snapshots` | 모델 입력 전체(JSON) | `snapshot_id` | → `agent_runs` (1:1) | trader |
| 24 | `decisions` | 판단 한 건 | `decision_id`; `UNIQUE(run_id)` | → `agent_runs` | trader |
| 25 | `decision_items` | 항목(진입·보유)과 검증 결과 | `item_id` | → `decisions`; `intent_id`(선택) | trader |
| 26 | `llm_calls` | 제공자 요청 1건(요청·응답 본문, 토큰, 비용) | `id` | → `agent_runs`, → `prompt_versions` | trader |
| 27 | `decision_outcomes` | 판단 뒤의 실제 움직임 | `id`; `UNIQUE(item_id, horizon)` | → `decision_items` | trader |
| 28 | `daily_reports` | 일일 리포트(구조화 블록 JSON) | `trade_date` | — | trader |
| 29 | `order_intents` | 의도(예약 컬럼 포함) | `intent_id` | `run_id`, `decision_item_id`(선택) | trader |
| 30 | `risk_verdicts` | 리스크 판정(규칙별 결과 JSON) | `id`; `UNIQUE(intent_id, stage, seq)` | → `order_intents` | trader |
| 31 | `approvals` | 승인 요청 | `approval_no`; `UNIQUE(approval_id)`, `UNIQUE(intent_id)` | → `order_intents` | trader |
| 32 | `orders` | 주문 | `id`; `UNIQUE(client_key)`; `ux_orders_broker_no (trade_date, broker_order_no)`; `ux_orders_one_live_per_symbol (symbol) WHERE state IN (살아 있는 6개)` | → `order_intents`; `replaces_order_id` → `orders` | trader |
| 33 | `order_actions` | 취소 시도 | `id`; `UNIQUE(order_id, attempt)` | → `orders` | trader |
| 34 | `fills` | 체결 | `id`; `ux_fills_cum (order_id, cum_qty_after) WHERE kind='EXEC'`; `ux_fills_exec_no (order_id, broker_exec_no) WHERE broker_exec_no IS NOT NULL`; `ux_fills_adj (order_id) WHERE kind='ADJ'` | → `orders` | trader |
| 35 | `foreign_orders` | 원장이 모르는 브로커 주문 | `id`; `UNIQUE(trade_date, broker_order_no)` | — | trader |
| 36 | `positions` | 포지션(행은 지우지 않는다) | `symbol` | — | trader |
| 37 | `position_plans` | 보호 계획 | `position_id` | `symbol` → `positions` | trader |
| 38 | `position_plan_events` | 계획 변경 이력 | `id`; `UNIQUE(source_key)` | → `position_plans` | trader |
| 39 | `account_snapshots` | 완전한 계좌 조회 1회(보유 JSON 포함) | `id` | → `reconcile_runs` | trader |
| 40 | `equity_snapshots` | 평가 자산 시계열 | `id` | — | trader |
| 41 | `reconcile_runs` | 대사 실행 | `id` | — | trader |
| 42 | `reconcile_diffs` | 대사 차이 | `id` | → `reconcile_runs` | trader |
| 43 | `ledger_adjustments` | 브로커에 맞춘 원장 보정 | `id` | → `reconcile_runs` | trader |
| 44 | `daily_summaries` | 일일 집계(손익·회전·비용) | `trade_date` | — | trader |
| 45 | `quotes_latest` | 종목별 최신 시세(+`rev`) | `symbol` | — | trader |
| 46 | `bars` | 봉 | `(symbol, interval, start_at)` | — | trader |
| 47 | `broker_calls` | REST 시도 1건(가림 처리) | `id` | `order_id`, `action_id`(선택) | trader |
| 48 | `ws_raw_events` | WS 프레임 원문(가림 처리) | `id` | — | trader |
| 49 | `conformance_runs` | `doctor` 실행 | `id` | — | trader |
| 50 | `conformance_findings` | 탐침별 결과·키 단위 차이 | `id` | → `conformance_runs` | trader |

핵심 제약(스키마가 직접 지키는 불변식):

- `orders`: `CHECK (filled_qty + canceled_qty <= qty)`, `CHECK (state IN (...11개))`, 종목당 살아 있는 주문 1개(방향 무관).
- `fills`: 누적 수량 식별로 WS·REST·복구가 같은 체결을 두 번 넣을 수 없다.
- `order_intents`: `CHECK (reserved_cash_krw >= 0 AND reserved_qty >= 0)`. 예약은 별도 테이블이 아니라 이 행의 컬럼이다(의도당 예약 1개가 기본 키로 보장된다).
- `approvals`: 상태 변경은 `WHERE status='pending' AND expires_at > ?` CAS로만.
- `agent_runs`: 슬롯당 실행 1개. `scheduler_runs`: 슬롯당 작업 실행 1개.
- `tax_schedules.effective_to`는 NULL일 수 없다(조용한 연장 금지).

### 9.3 보존

| 대상 | 보존 | 방법 |
|---|---|---|
| 거래·판단·감사(`order_intents`, `risk_verdicts`, `approvals`, `orders`, `order_actions`, `fills`, `positions*`, `agent_runs`, `context_snapshots`, `decisions*`, `llm_calls`, `audit_log`, `commands`, `reconcile_*`, `ledger_adjustments`, `daily_*`, `account_snapshots`의 일 마지막 행) | 영구 | — |
| `events` | `RETENTION_EVENTS_DAYS`(90), `warning` 이상은 365일 | `maintenance_daily`, 5000행씩 배치 삭제 |
| `notifications`, `scheduler_runs`, `auth_sessions` | 30 / 90 / 30일 | 같음 |
| `equity_snapshots`·`account_snapshots`의 장중 행 | 30일(일 마지막 행은 영구) | 같음 |
| `bars`(1분) / `ws_raw_events` / `broker_calls` | 30 / 14 / 30일(주문에 연결된 `broker_calls`는 영구) | 같음 |
| 체크포인트 스레드 | 종결된 실행 + `RETENTION_CHECKPOINT_DAYS`(7) | `adelete_thread(run_id)`만 사용 |
| 백업 | `BACKUP_KEEP_DAILY`(14)개 | `Connection.backup()` → 무결성 검사 → sha256 → 원자적 교체 |

복원(`kiwoom-agent restore`): trader가 멈춘 상태에서만, 복원 뒤 `stream_epoch`를 새로 만들고 체크포인트 파일을 버린다(남은 `WAITING_APPROVAL` 실행은 시작 시 `ABANDONED`).

---

## 10. 리스크

### 10.1 규칙 목록 (평가 순서 고정)

`RiskManager.evaluate`는 **모든 규칙을 평가**하고(단락 없음) 규칙별 결과를 판정에 남긴다. 하나라도 `REJECT`면 판정은 `REJECT`이고 `reason_code`는 순서상 첫 `REJECT`다. 카운터는 메모리가 아니라 원장에서 계산한다(`risk/counters.py`). 아래 표의 설정 열은 6.9절 카탈로그의 일부다.

**진입(매수) 규칙**

| # | 규칙 | 내용 | 설정(기본값) |
|---|---|---|---|
| B00 | `canary` | 카나리 활성 시 수량 1주, 포지션 1개, 하루 진입 주문 4건으로 조임(`CLAMP`) | `RISK_CANARY_MODE`(`auto`) |
| B01 | `trading_state` | `permits(ENTRY)` | — |
| B02 | `entries_allowed` | 이 실행에 진입이 허용됐는가(게이트 결과, LLM 차단기 정책) | `LLM_FALLBACK_ALLOW_ENTRIES` |
| B03 | `session_window` | 단계 `CONTINUOUS`, `entry_window_start ≤ now ≤ entry_cutoff`(시계 오차 여유는 마감 쪽에만 둔다 — 그날의 첫 슬롯이 창이 열리는 바로 그 시각이다) | `RISK_NO_ENTRY_AFTER_OPEN_MIN`(10), `RISK_ENTRY_CUTOFF_BEFORE_CONT_END_MIN`(20) |
| B04 | `system_health` | 계좌 스냅샷 나이 ≤ 한도, `UNKNOWN` 주문 0건, 열린 차단성 차이 0건, 스트림 `LIVE`, 시계 오차·디스크 정상, 미수 0원 | `RISK_MAX_ACCOUNT_AGE_S`(90) |
| B05 | `daily_loss` | 당일 손익(실현 + 평가) ≤ −한도 × 시작 자산 → 거부 + `halt(daily_loss)` | `RISK_DAILY_LOSS_LIMIT_PCT`(2.0) |
| B06 | `drawdown` | 고점 대비 낙폭 ≥ 한도 → 거부 + `halt(drawdown)` | `RISK_MAX_DRAWDOWN_PCT`(8.0) |
| B07 | `consecutive_losses` | 당일 연속 손실 왕복 수 ≥ 한도 → 거부 + `halt(consecutive_losses)` | `RISK_MAX_CONSEC_LOSSES`(3) |
| B08 | `entry_counts` | 하루 진입 수, 사이클당 진입 수, 하루 진입 주문 수 | `RISK_MAX_ENTRIES_PER_DAY`(3), `RISK_MAX_ENTRIES_PER_CYCLE`(1), `RISK_MAX_ENTRY_ORDERS_PER_DAY`(12) |
| B09 | `regime` | 코드가 계산한 국면이 `risk_off`면 거부 | `RISK_BLOCK_ENTRIES_IN_RISK_OFF`(`true`) |
| B10 | `instrument` | 유니버스 안, 거래 가능, 경고·관리·정지·정리매매 표시 없음, 종목 차단 없음 | — |
| B11 | `symbol_status` | VI 보류·거래정지 아님 | `MARKETDATA_VI_HOLD_S` |
| B12 | `quote_freshness` | 시세·호가 나이 ≤ 한도 | `RISK_MAX_QUOTE_AGE_BUY_S`(5) |
| B13 | `price_sanity` | 가격 ≥ 최소가, 상한가까지 거리 ≥ 한도, 당일 상승률 ≤ 한도 | `RISK_MIN_PRICE_KRW`(1000), `RISK_MIN_UPPER_LIMIT_DIST_PCT`(8.0), `RISK_MAX_CHASE_PCT`(12.0) |
| B14 | `spread` | 스프레드가 `max(한도 bps, 1틱)`을 넘거나 한도 틱 수를 넘으면 거부 | `RISK_MAX_SPREAD_BPS`(30), `RISK_MAX_SPREAD_TICKS`(3) |
| B15 | `liquidity` | 20일 평균 거래대금 ≥ 한도 | `RISK_MIN_ADV_KRW`(5,000,000,000) |
| B16 | `positions` | 보유 + 열린 진입 의도 < 한도, 기존 보유 종목 추가 매수 금지, 그 종목에 살아 있는 주문·열린 의도 없음 | `RISK_MAX_POSITIONS`(5), `RISK_ALLOW_ADD`(`false`) |
| B17 | `reentry` | 청산 뒤 재진입 대기, 손절 당일 재진입 금지, 종목당 하루 왕복 수 | `RISK_REENTRY_COOLDOWN_MIN`(60), `RISK_MAX_ROUNDTRIPS_PER_SYMBOL_DAY`(1) |
| B18 | `conviction` | 모델 확신도 ≥ 최소 | `RISK_MIN_CONVICTION`(`medium`) |
| B19 | `drift` | 스냅샷 기준가 대비 현재 매도호가의 이탈 | `RISK_MAX_ENTRY_DRIFT_BPS`(50), `RISK_MAX_ENTRY_DROP_BPS`(100) |
| B20 | `stop_clamp` | 손절 폭을 `[max(최소, ATR 배수 × atr_pct), 최대]`로 조임(`CLAMP`) | `RISK_MIN_STOP_PCT`(1.5), `RISK_MIN_STOP_ATR_MULT`(0.5), `RISK_MAX_STOP_PCT`(6.0) |
| B21 | `reward_risk` | 익절 폭 / 손절 폭 ≥ 한도 | `RISK_MIN_RR`(1.5) |
| B22 | `cost_hurdle` | 익절 폭 ≥ 배수 × `cost_pct`, 기대 변동 ≥ 배수 × `cost_pct` (**활성 수수료·세율 일정**에서 계산) | `RISK_TP_COST_MULT`(2.0), `RISK_EDGE_COST_MULT`(3.0), `RISK_SLIPPAGE_EST_BPS`(5) |
| B23 | `hold_days` | 최대 보유일 ≤ 한도 | `RISK_MAX_HOLD_DAYS`(5) |
| B30 | `sizing` | 10.3절. 최소 주문 금액 미만이면 거부(카나리 중에는 면제) | `RISK_MIN_ORDER_KRW`(100,000) 외 |
| B40 | `pricing` | 스타일별 지정가 산정, 틱 정렬, 제한폭 안 | `EXEC_ENTRY_*` |
| B50 | `cash` | `수량 × 가격 + 예상 수수료 ≤ available_cash`(맞게 줄임 `REDUCE`, 최소 미만이면 거부) | `RISK_CASH_BUFFER_PCT`(1.0) |
| B60 | `approval` | 사람 승인 필요 여부 결정(`manual`: 모든 진입, `manual_above`: 금액 ≥ 문턱) | `APPROVAL_MODE`, `APPROVAL_MANUAL_ABOVE_KRW` |

**청산(매도) 규칙**

| # | 규칙 | 내용 | 설정(기본값) |
|---|---|---|---|
| S01 | `trading_state` | `permits(purpose)` | — |
| S02 | `session` | `CONTINUOUS`이고 `last_order_at` 전(아니면 보류) | `EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN`(2) |
| S03 | `position` | 포지션 존재, 수량 > 0 | — |
| S04 | `sellable` | 수량 ≤ `sellable_qty`(줄임), 0이면 거부 | — |
| S05 | `symbol_status` | VI 보류면 정책대로 보류, 거래정지면 거부 | `EXEC_VI_EXIT_POLICY`(`defer`) |
| S06 | `live_order` | 그 종목에 살아 있는 주문: 보호·마감·수동 청산은 진입·재량 주문을 선점하고(7.5절 3단계), 재량 청산은 거부 | — |
| S07 | `min_hold` | 재량 청산만: 최소 보유 시간 미만이면 거부 | `RISK_MIN_HOLD_MIN_FOR_AGENT_EXIT`(15) |
| S08 | `symbol_block` | 범위 `ALL` 차단이면 거부(`ENTRY` 범위는 청산을 막지 않는다) | — |
| S09 | `quote_freshness` | 시세 나이 ≤ 한도(넘으면 REST 1회). 보호 청산은 가장 최근 값으로 진행 | `RISK_MAX_QUOTE_AGE_SELL_S`(10) |
| S10 | `pricing` | `EXIT_NORMAL`: `max(ceil_tick(bid1 − N틱), 하한가)`; `EXIT_URGENT`: 더 깊게, 재호가 후 시장가 | `EXEC_EXIT_*` |

**전송 직전 재검사(`presubmit`)**: P1 거래 상태(진입이면 B04의 시스템 건강 조건도 다시 본다) · P2 의도 `valid_until` · P3 단계와 `last_order_at` · P4 종목 상태 · P5 시세 신선도 · P6 가격(틱·제한폭·승인된 지정가 대비 이탈) · P7 자금(매수는 `cash_headroom` + 자기 예약이 필요 금액 이상 / 매도는 `sellable_qty` 재계산) · P8 그 종목의 다른 살아 있는 주문 없음 · P9 `HARD_LIMITS`와 `RISK_MAX_ORDER_KRW`.

**비용 모형**: `cost_pct = 100 × (매수 수수료율 + 매도 수수료율 + 매도 세율) + spread_bps / 100 + 2 × RISK_SLIPPAGE_EST_BPS / 100`. 모의 환경의 주식 왕복 비용은 약 0.90%(수수료 0.35% × 2 + 세금 0.20%, 잠정)이므로 기본값에서는 익절 폭 약 2.2% 이상, 기대 변동 약 3.3% 이상인 진입만 통과한다 — **저회전 전략이 기본**이다. 규칙 모델도 같은 문턱을 넘어야 한다. 첫 체결들에서 `reporting/calibration.py`가 실제 수수료·세금을 측정해 `fee_schedules`에 `calibrated` 행을 추가한다.

### 10.2 보호 청산 수준

| 수준 | 규칙 | 설정(기본값) |
|---|---|---|
| 초기 손절 | `floor_tick(평균단가 × (1 − stop_loss_pct))`. 판단에서 온 값을 B20이 조인 것 | — |
| 익절 | `ceil_tick(평균단가 × (1 + take_profit_pct))`, 도달 시 전량 청산 | — |
| 본전 손절 | 고점이 `평균단가 × (1 + 무장 폭)`에 닿으면 손절가를 `평균단가 × (1 + entry_cost_pct)` 이상으로. 현재가 위로는 올리지 않는다(조건은 `risk.md` 10.8절) | `STOPS_BREAKEVEN_ARM_PCT`(2.0) |
| 추적 손절 | 고점이 `평균단가 × (1 + 활성 폭)`에 닿으면 손절가 = `max(현재, 고점 × (1 − 추적 폭))` | `STOPS_TRAIL_ACTIVATE_PCT`(3.0), `STOPS_TRAIL_PCT`(2.5) |
| 모델의 조이기 | `tighten`은 위로만, 최소 변화폭 이상일 때만 | `STOPS_MIN_TIGHTEN_TICKS`(2) |
| 시간 손절 | `진입일 + max_hold_days`(거래일) 당일 `pre_close`에서 청산 | `RISK_MAX_HOLD_DAYS`(5) |
| 기본 계획 | 계획 없는 보유(입양·복구)에 자동 부여 + 알림 | `STOPS_DEFAULT_STOP_PCT`(3.0), `STOPS_DEFAULT_TP_PCT`(7.0) |
| 판정 | 연속 확인 틱 수, 깊은 이탈 틱 수, 개장 직후 보호 시간, 재시도 간격 | `STOPS_CONFIRM_TICKS`(2), `STOPS_HARD_BREACH_TICKS`(3), `STOPS_OPEN_GUARD_S`(30), `STOPS_RETRY_S`(5) |
| 사각지대 | 무틱 판정, REST 폴링 주기, 알림 시한 | `STOPS_STALE_TICK_S`(30), `STOPS_POLL_FALLBACK_S`(10), `STOPS_BLIND_ALERT_S`(60) |
| 의도 수명 | 보호 청산 의도의 `valid_until` | `STOPS_INTENT_TTL_S`(30) |
| 마감 전 점검(`pre_close`) | 시간 손절 대상 청산 → 익일 노출 한도 초과분 청산(평가 수익률이 낮은 순) → 익일 보유 금지 또는 지정일이면 전량 청산 | `RISK_HOLD_OVERNIGHT`(`true`), `RISK_MAX_OVERNIGHT_EXPOSURE_PCT`(50), `RISK_FLATTEN_ON_DATES`(빈 목록) |

### 10.3 수량 산정 (진입)

`entry_ref` = B40이 정한 지정가, `loss_per_share = entry_ref × (stop_loss_pct + cost_pct) / 100`, `bucket` = `quarter` 0.25 / `half` 0.5 / `full` 1.0.

| 후보 | 식 | 설정(기본값) |
|---|---|---|
| `q_risk` | `floor(equity × RISK_PER_TRADE_PCT / 100 / loss_per_share)` | `RISK_PER_TRADE_PCT`(0.5) |
| `q_weight` | `floor(equity × RISK_MAX_POSITION_PCT / 100 × bucket / entry_ref)` | `RISK_MAX_POSITION_PCT`(15) |
| `q_exposure` | `floor((equity × RISK_MAX_GROSS_EXPOSURE_PCT / 100 − 현재 노출 − 예약) / entry_ref)` | `RISK_MAX_GROSS_EXPOSURE_PCT`(80) |
| `q_cash` | `floor(available_cash / (entry_ref × (1 + 매수 수수료율)))` | `RISK_CASH_BUFFER_PCT`(1.0) |
| `q_liq` | `floor(ADV20 × RISK_MAX_ADV_PARTICIPATION_PCT / 100 / entry_ref)` | `RISK_MAX_ADV_PARTICIPATION_PCT`(0.5) |
| `q_turnover` | `floor((equity × RISK_MAX_DAILY_TURNOVER_PCT / 100 − 당일 거래대금) / entry_ref)` | `RISK_MAX_DAILY_TURNOVER_PCT`(100) |
| `q_order` | `floor(RISK_MAX_ORDER_KRW / entry_ref)` (설정됐을 때만) | `RISK_MAX_ORDER_KRW`(없음) |
| `q_canary` | 1 (카나리 중일 때만) | `RISK_CANARY_MODE` |

`qty = min(후보 전부)`. 어느 후보가 묶었는지(binding constraint)를 판정에 기록한다. 모델이 말한 수량·가격은 어디에도 쓰이지 않는다. 청산 수량: `EXIT`는 `sellable_qty` 전부, `REDUCE_HALF`는 `max(1, floor(qty / 2))`.

---

## 11. 에이전트

### 11.1 원칙

1. **게이트를 통과한 사이클당 LLM 호출 1회.** 다단계 추론·도구 호출·다중 에이전트는 없다.
2. **모델은 제시된 후보 중에서 고를 뿐이다.** 출력에는 후보 슬롯(`C01`…, `H01`…)만 있고 종목 코드·수량·가격이 없다. 슬롯 → 종목은 저장된 스냅샷에서, 수량·가격은 코드가 시세에서 정한다.
3. **그래프는 브로커를 부르지 않는다.** 그래프가 하는 외부 효과는 `IntentSink.propose`, `ProtectiveStopsPort.tighten`, `OrderExecutionPort.submit(intent_id)` 셋뿐이다.
4. **위험을 줄이는 주문은 기다리지 않는다.** 승인 대기는 진입에만 걸리고, 청산 의도는 승인 대기 전에 나간다.
5. **실패는 HOLD다.** 거절·잘림·스키마 실패·기한 초과·오류·늦은 응답은 모두 "이번 사이클은 아무것도 하지 않음"으로 끝나고 사유가 기록된다. 보호 청산은 그래프와 무관하게 계속 돈다.
6. **기록이 산출물이다.** 스냅샷·프롬프트·응답·검증 결과·리스크 판정·주문·체결·사후 결과가 한 `run_id`로 이어진다.

### 11.2 그래프 앞 단계 (평범한 함수, `agent/cycle.py`)

대사 → 게이트 → 스냅샷은 스레드가 생기기 전에 끝난다(체크포인트 대상이 아니다. 여기서 죽으면 재개할 것이 없다). 게이트 규칙은 순서대로 평가한다.

| # | 조건 | 결과 |
|---|---|---|
| G1 | `LLM_MODE=off` | `SKIP(llm_mode_off)` |
| G2 | 거래 상태 `KILLED` | `SKIP(trading_killed)` |
| G3 | 단계가 `CONTINUOUS`가 아님 | `SKIP(not_in_session)` |
| G4 | `ensure_fresh(0)`(사이클의 전체 대사) 실패 | `SKIP(account_stale)` |
| G5 | 모델 가용성: LLM 차단기가 열렸거나 당일 비용이 `LLM_DAILY_BUDGET_USD` 이상 | 이번 사이클의 모델 = 규칙 모델, `entries_allowed &= LLM_FALLBACK_ALLOW_ENTRIES` |
| G6 | `entries_allowed` 계산: `permits(ENTRY)` ∧ 진입 창 안 ∧ 유니버스 ≥ `AGENT_UNIVERSE_MIN_SIZE` ∧ 남은 진입 수 > 0 ∧ 보유 수 < 한도 ∧ 건강 게이트(B04) 통과 ∧ G5 | 값 확정 |
| G7 | stale 비율 > `AGENT_CONTEXT_MAX_STALE_FRAC` | 보유가 없으면 `SKIP(market_data_stale)`, 있으면 `entries_allowed = false`로 계속 |
| G8 | 보유 없음 ∧ (`entries_allowed`가 거짓 ∨ 후보 0개) | `SKIP(nothing_to_decide)`. 원인이 예산 소진이면 `SKIP(llm_budget_exhausted)` |
| G9 | (`LLM_MODE=llm`에서만) 직전 호출 뒤 `AGENT_GATE_MAX_SKIP_MIN`이 지나지 않았고, 보유 종목 변동 < `AGENT_GATE_HOLDING_MOVE_PCT`, 보호 가격 근접 없음(`AGENT_GATE_STOP_NEAR_PCT`), 새 후보·포지션 변화·국면 변화 없음 | `SKIP(no_material_change)` |
| G10 | 그 외 | `CALL` |

컨텍스트(상세는 `docs/design/agent.md`): 유니버스는 `pre_market`에서 `seeds/universe_seed.json`의 후보 목록을 종목 기준 정보(거래 가능·경고 표시)와 일봉(유동성)으로 걸러 만든다(v1은 순위 TR을 쓰지 않는다). 감시 우선순위는 P0 보유 → P1 국면 대용 → P2 후보 → P3 나머지. 피처(`FEATURE_VERSION="f1"`: 등락·갭·단기 수익률·VWAP 괴리·상대 거래량·RSI·ATR·이동평균·20일 돌파·호가 불균형·스프레드·상한가 거리·`cost_pct`)는 `agent/features.py`의 순수 함수이며 골든 벡터로 고정한다. 후보는 `AGENT_SHORTLIST_SIZE`개.

### 11.3 그래프 (`agent/graph.py`)

```mermaid
flowchart LR
  S([launch]) --> D[decide]
  D -->|OK이고 항목 있음| M[make_intents]
  D -->|HOLD_FALLBACK 또는 항목 없음| F[finalize]
  M -->|의도 없음| F
  M --> U[release_ungated]
  U -->|승인 대기 의도 없음| F
  U --> W[await_approval]
  W -->|interrupt: 대기 승인이 남아 있는 동안| W
  W --> R[release_approved]
  R --> F
  F --> E([end])
```

| 노드 | 하는 일 | 외부 효과 | 기한 |
|---|---|---|---|
| `decide` | 저장된 판단이 있으면 재사용, 없으면 모델 1회 호출·검증·저장 | LLM 호출, `llm_calls`, `decisions`, `decision_items` | `LLM_DEADLINE_S` + 5 |
| `make_intents` | 검증된 항목 → 초안 → `propose`; 조이기 → `tighten` | `order_intents`, `risk_verdicts`, `approvals`, outbox | 10초 |
| `release_ungated` | `APPROVED` 의도를 매도 → 매수 순으로 `submit(wait_s=EXEC_SUBMIT_WAIT_S)` | 주문 | 의도당 `wait_s` |
| `await_approval` | `while count_pending(run_id) > 0: interrupt(...)` | 없음(읽기만) | — |
| `release_approved` | 대기 뒤 `APPROVED`가 된 의도를 `submit` | 주문 | 의도당 `wait_s` |
| `finalize` | 결과·소요 시간·오류 기록, 실행 `DONE`/`FAILED` | `agent_runs` | 5초 |

- 노드에는 `RetryPolicy`를 주지 않는다. 각 노드는 예외를 스스로 잡아 `errors`에 적고 `finalize`로 보낸다.
- 의존성(`AgentDeps`: 포트 묶음)은 `context=`로 넘기고 상태에 넣지 않는다. `ainvoke`를 부르는 곳은 `agent/runtime.py` 하나다.
- 노드는 at-least-once로 실행된다고 가정하고 쓴다(11.5절).

### 11.4 체크포인트 상태 대 원장 상태

| 체크포인트(`CycleState`, JSON-plain `TypedDict`, 2 KB 미만) | 원장(진실) |
|---|---|
| `run_id`, `trade_date`, `slot`, `snapshot_id`, `decision_valid_until`(ISO 문자열), `entries_allowed`, `model_name`, `decision_id`, `decision_status`, `intent_ids_ungated`, `intent_ids_gated`, `submit_results`(문자열 dict), `outcome`, `errors` | 스냅샷 본문, 프롬프트·응답, 판단 항목, 리스크 판정, 의도·승인·주문·체결, 실행 상태 |

체크포인트에는 **id와 플래그만** 있다. 노드는 필요한 내용을 id로 원장에서 다시 읽는다. 체크포인트 파일이 사라져도 잃는 것은 "어디까지 진행했는가"뿐이고, 그 경우 실행은 `ABANDONED`가 된다. 실행이 종결된 뒤 7일이 지나면 스레드를 지운다.

### 11.5 스레드 id와 멱등 지점

`thread_id = run_id = run:{trade_date}:{kind}:{slot}`. 체크포인트 파일이 프로필 디렉터리에 있으므로 환경 접두사는 필요 없다. 존재하는 스레드에 새 입력을 주지 않는다(재개는 `Command(resume={"wake": run_id})`만, 빈 값 금지).

| 지점 | 멱등 키 | 다시 실행되면 |
|---|---|---|
| 실행 시작 | `agent_runs.run_id`, `UNIQUE(trade_date, kind, slot)` | 삽입 0행 → 그 슬롯은 끝난 것 |
| 스냅샷 | `snap:{run_id}` | 기존 행 재사용 |
| 판단 | `dec:{run_id}` | 저장된 판단 재사용 — **모델을 다시 부르지 않는다** |
| 판단 항목 | `{decision_id}:E:{slot}` / `{decision_id}:H:{slot}` | `ON CONFLICT DO NOTHING` |
| 의도 | `intent_id` | `created=false`, 현재 상태 반환 |
| 승인 요청 / 알림 | `ap:{intent_id}` / `dedupe_key = ntf:{approval_id}:request` | 한 번만 생성·전송 |
| 손절 조이기 | `position_plan_events.source_key = {item_id}:tighten` | 한 번만 적용 |
| 제출 | 의도 청구 CAS, `orders.client_key` | `ALREADY_HANDLED` |
| 재개 | `agent_runs` CAS `WAITING_APPROVAL → RUNNING` | 패배한 쪽은 아무것도 하지 않는다 |
| 종료 | `agent_runs` CAS `RUNNING → DONE` 또는 `RUNNING → FAILED` | 한 번만 |

중복 주문을 막는 세 겹: (1) 의도 청구 CAS, (2) 선기록된 주문 행과 `client_key` 유일성, (3) `UNKNOWN`은 재전송하지 않음 + 종목당 살아 있는 주문 1개 인덱스.

### 11.6 LLM 호출 구조와 `DecisionModel`

| 항목 | 결정 |
|---|---|
| 포트 | `decide_cycle(CycleRequest) -> DecisionOutcome`, `aclose()`, `name`. 예외 없음, `deadline_s + 1`초 안에 반환 |
| 구현 | `AnthropicDecisionModel`, `OpenAICompatDecisionModel`, `KitDecisionModel`, `RulesDecisionModel`; 테스트용 `ScriptedDecisionModel`. `llm/factory.py`가 설정으로 고르고 차단기 래퍼를 씌운다 |
| 요청 구성 | system 블록 2개: (1) 고정 규칙(역할, 금지 사항, 출력 규칙), (2) 일일 블록(날짜, 세션 시각, 비용, 한도, 유니버스 요약) — 둘 다 캐시(`LLM_CACHE_TTL`). user 메시지: 그 사이클의 표(계좌 요약, 국면, 보유 `H01…`, 후보 `C01…`와 피처, 제약, 스냅샷 토큰). 프롬프트 본문은 `prompt_versions`에 해시와 함께 저장 |
| 출력 강제 | Anthropic: `messages.create()` + `output_config.format = {"type": "json_schema", "schema": anthropic.transform_schema(CycleDecision)}`. `messages.parse()`·temperature·top_p·top_k·prefill·thinking budget은 쓰지 않는다. OpenAI 호환: `LLM_JSON_MODE` |
| 스키마 규칙 | 모든 키 필수, 선택 값은 `X \| None`, 닫힌 집합은 `Literal`(반드시 `HOLD`·`NONE`에 해당하는 멤버 포함), dict·tuple·set·Any·재귀 금지, 수치 범위 제약은 스키마에 넣지 않고 검증기에서. `llm/schema_lint.py`가 시작 시 검사 |
| 응답 판정 | `stop_reason == "end_turn"`일 때만 파싱. `refusal` → `REFUSED`, `max_tokens` → `TRUNCATED`, 그 외 → `UNEXPECTED_STOP`. 마지막 텍스트 블록을 JSON으로 읽어 Pydantic 검증(`extra="ignore"`) → 실패 `INVALID_OUTPUT`, 빈 응답 `EMPTY_OUTPUT`. 제공자 스키마 강제 실패 → `SCHEMA_FAILED` |
| 기한 | `clock.wait_for(call, LLM_DEADLINE_S)` → `TIMEOUT`. SDK 타임아웃 = 같은 값, `max_retries=0`. 판단 TTL(`AGENT_DECISION_TTL_S`)보다 15초 이상 짧다. 늦게 온 응답·TTL이 지난 판단은 `STALE_DISCARDED`로 기록하고 버린다 |
| 재전송 | 5.10절: 스키마 실패·429·5xx·연결 오류에 한해 남은 예산이 20초 이상이면 같은 요청 1회 |
| 비용 | 요청마다 `ModelCall` → `llm_calls` 1행(입력·출력·캐시 토큰, `cost_usd_micros`, 지연, 버전, 본문). 당일 합계가 예산을 넘으면 G5 |
| 차단기 | 연속 `LLM_FAIL_STREAK`회 실패(취소·비활성 제외) → `LLM_BREAKER_COOLDOWN_S` 동안 열림(`BREAKER_OPEN`, 호출하지 않음) → 반열림에서 1회 시도. `agent.model_fallback` 이벤트 |

검증기(`agent/validator.py`) — 항목별 결과는 `ACCEPTED`·`CLAMPED`·`REJECTED(reason)`·`IMPLICIT`:

| # | 검사 | 위반 시 |
|---|---|---|
| V1 | `snapshot_id` 에코가 요청과 같은가 | 판단 전체 `INVALID_OUTPUT` |
| V2 | 후보 슬롯이 스냅샷에 있는가 | 항목 거부 |
| V3 | 같은 슬롯 중복 | 첫 항목만 |
| V4 | 숫자가 유한한가 | 항목 거부 |
| V5 | 범위 봉투: 손절 1.0~8.0%, 익절 1.0~30%, 기대 변동 0~30%, 최대 보유 0~10일 | 조임(`CLAMPED`) |
| V6 | 조이기 값(0.7~8.0%)이 현재보다 타이트한가 | 항목 거부 |
| V7 | 진입 항목 수 ≤ 사이클당 한도 | 확신도 순으로 초과분 거부 |
| V8 | `entries_allowed`가 거짓이거나 `data_quality ≠ ok`인데 진입이 있음 | 진입 항목 거부 |
| V9 | 문장 길이 | 600자로 자름 |
| V10 | 근거 태그 중복 | 제거 |
| V11 | 보유 종목이 출력에 빠짐 | 암묵적 `HOLD`(`IMPLICIT`) |
| V12 | 진입이 없는데 사유가 없음 | 기본 문구로 채움 |

### 11.7 규칙 모델과 실패 시 동작

- `RulesDecisionModel`은 같은 `CycleContext`를 받아 같은 `CycleDecision`을 낸다. 진입 조건(전부 충족): 추세 상승, 20일 돌파 0~3% 구간, 상대 거래량 ≥ 1.5, VWAP 위, RSI ≤ 75·당일 상승 ≤ 8%·상한가 거리 ≥ 10%, ATR 1~6%, 국면이 `risk_off` 아님. 손절 = `clamp(1.5 × atr_pct, 2.0, 5.0)`, 익절 = `max(2 × 손절, RISK_EDGE_COST_MULT × cost_pct)`(상한 15%). 보유: 손절 근접·추세 이탈이면 `EXIT`, 수익 구간이면 `TIGHTEN_STOP`, 그 외 `HOLD`. 한국어 근거 문장은 템플릿.
- 규칙 모델의 출력도 **같은 검증기와 같은 리스크 게이트(비용 문턱 포함)** 를 지난다.
- 역할: (1) `LLM_MODE=rules`의 주 모델(자격 증명 없는 시연·테스트), (2) 차단기가 열렸거나 예산이 소진된 동안의 대체 모델 — 기본은 **보유 관리만**(`LLM_FALLBACK_ALLOW_ENTRIES=false`).
- 한 사이클의 LLM 실패는 대체 모델로 다시 판단하지 않는다. 그 사이클은 HOLD이고, 대체는 차단기가 열린 **다음 사이클부터** 적용된다.

### 11.8 승인

- 승인이 필요한지는 리스크 규칙 B60이 정한다(진입만). `prod`+`live`에서 `APPROVAL_MODE=auto`는 별도 설정 없이는 시작이 거부된다.
- 흐름은 7.4절 10~14단계, 상태 기계는 8.5절. 만료는 언제나 거부다.
- 승인된 의도의 유효 기간은 `expires_at + APPROVAL_SUBMIT_GRACE_S`이고, 그 사이 가격이 움직였으면 전송 직전 재검사(P6)가 막는다. 판단 TTL은 승인 대기 중인 의도에는 적용하지 않는다(그 대신 승인 TTL과 P6이 지킨다).
- 승인 화면·메시지에는 종목·방향·수량·예상 금액·근거 요약·만료까지 남은 시간이 표시된다(남은 시간은 서버 시계 기준).

---

## 12. 일정

### 12.1 작업표

모든 작업은 평범한 async 함수(`scheduler/jobs.py`)이고 `JobRunner.run(job_id, trigger)`를 거친다. 프로덕션은 APScheduler(`AsyncIOScheduler(timezone=KST, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 60})`, 모든 트리거에 `timezone=KST`, 등록은 `functools.partial`), 테스트·시연은 `ClockJobRunner`가 깨운다. 시각은 그날 캘린더 행에서 `SessionPolicy`가 계산한다(정상일 기준 시각을 괄호로 표기).

| id | KST 트리거 | 가드 | 지각 정책 | 동작 |
|---|---|---|---|---|
| `plan_day` | 매일 00:05 + 부팅 | 없음(닫힌 날도 실행) | 허용 3600초, 합침 | 그날 계획 계산·게시(`scheduler.plan_published`), **미래 시각만** 등록, 캘린더·수수료·세율 만료 경고 |
| `morning_notice` | 08:00 | 거래일 | 1800초 | Telegram: 모드 배너, 거래 상태, 오늘 세션 시각, 경고 |
| `broker_warmup` | O − 45분 (08:15) | 거래일, `KILLED` 아님 | 900초 | 토큰 확보, 계좌 지문 확인, WS 연결·LOGIN·계좌 등록 |
| `pre_market` | O − 30분 (08:30) | 거래일 | 900초 | 전체 대사, 유니버스 갱신, 봉 백필, 감시 계획 등록, 자동 해제 가능한 `HALTED` 해제, 계획 없는 보유에 기본 보호 계획 |
| `market_open_check` | O + 1분부터 60초마다 O + 15분까지 | 거래일 | 30초 | 첫 체결 틱 또는 장운영 코드로 개장 확인. 확인되면 이후 실행은 무동작. O + 15분까지 미확인이면 `PAUSED(market_not_open)` + 알림 |
| `intraday_cycle` | O + 10분부터 10분마다 CE − 30분까지 (09:10~14:50) | 거래일, `CONTINUOUS`, 개장 확인, `KILLED` 아님 | 60초. 넘으면 `missed`(오래된 슬롯은 실행하지 않는다) | `run_cycle(slot)` (7.4절) |
| `pre_close` | CE − 12분 (15:08) | 거래일, `KILLED` 아님 | 마지막 신규 주문 시각까지(600초) | 대기 중 진입 주문 취소 → 마감 전 점검(시간 손절, 익일 노출 한도, 전량 청산 조건) |
| `close` | C + 5분 (15:35) | 거래일 | 1800초 | 남은 주문 확인(빠진 체결을 먼저 채운 뒤, 소멸한 당일 주문을 `EXPIRED`로), 범위 `EOD` 대사(주문 내역 감사 포함), 미종결 의도 `EXPIRED`, 최종 평가 자산·일일 집계, 원장 불변식 검사, 당일 판단 결과 라벨링, 감시 계획을 보유 종목만으로 축소 |
| `eod_report` | C + 20분 (15:50) | 거래일 | 3600초 | 일일 리포트, 수수료 보정, 내보내기 묶음, Telegram 요약 |
| `maintenance_daily` | 매일 20:30 | 없음 | 3600초 | 백업, 보존 정리, 체크포인트 정리, WAL 체크포인트, 다일 결과 라벨링 |

`JobRunner.run` 순서: (1) 종료 중이면 반환 → (2) 슬롯과 `run_key` 계산 → (3) 가드(캘린더 없음 → 닫힌 실패, 닫힌 날, 단계, 거래 상태, 작업별 조건) — 불통이면 `skipped(reason)` 기록 → (4) 단일 비행(같은 작업이 돌고 있으면 `skipped(overlap)`) → (5) `scheduler_runs` 삽입(`run_key` 유일 → 슬롯당 최대 1회) → (6) `clock.wait_for(job(ctx), timeout_s)` → (7) 종료 기록 + `scheduler.job_finished`. 작업은 재시도하지 않는다.

부팅 따라잡기: 시작 13단계에서 아직 의미가 있는 놓친 작업만 계획 순서로 실행한다 — 개장 전이면 `broker_warmup`·`pre_market`, 장중이면 `pre_market`(대사·유니버스·감시 계획 부분)과 허용 지각 안의 사이클 슬롯·`pre_close`, 장 종료 뒤면 `close`·`eod_report`(그날 아직 안 돌았을 때).

### 12.2 일정 작업이 **아닌** 것 (서비스가 소유하는 루프)

| 루프 | 소유자 | 주기·계기 |
|---|---|---|
| 명령 디스패처 | `control/dispatcher.py` | 0.25초 폴링 + 깨움 |
| 승인 스위퍼(만료, 의도 `valid_until` 정리, 실행 재개) | `approval/service.py` | 2초 + 판정 이벤트 |
| 보호 청산 평가 | `stops/service.py` | 틱마다 dirty 표시, 워커 ≤ 250 ms, 사각지대 폴링 |
| `UNKNOWN` 해소 | `execution/resolver.py` | `order.unknown` 이벤트, 5초 조회 |
| 주문 수명·재호가·폴링 보조 | `execution/cancels.py` | 주문별 기한, 10초 폴링 |
| 대사 주기·`ensure_fresh` | `portfolio/reconciler.py`, `portfolio/poller.py` | 60초 / 300초 / 이벤트 디바운스 |
| heartbeat, 시스템 감시 | `runtime/heartbeat.py`, `control/system_guard.py` | 5초 / 30초 |
| Telegram outbox·poller | `notify/` | 송신 간격 1.05초 / 장폴링 25초 |
| 스트림 워치독·재연결 | `broker/kiwoom/ws.py` | 프레임 워치독 |
| 시세 저장(태스크 `marketdata.flush`) | `marketdata/service.py` | 1초(`MARKETDATA_QUOTE_FLUSH_INTERVAL_S`) |
| REST 보충·VI 확인·계획 재적용·폐장 뒤 일봉 확정(태스크 `marketdata.fallback`) | `marketdata/service.py` | 10초(`MARKETDATA_REST_FALLBACK_INTERVAL_S`) + 깨움 |
| 종목 기준 정보 재조회(태스크 `marketdata.recheck`) | `marketdata/service.py` | 300초(`MARKETDATA_STATUS_RECHECK_INTERVAL_S`, 0이면 끔) |
| AuditWatcher | `control/dispatcher.py` | 2초(`audit_log` 꼬리) |

---

## 13. API와 대시보드

### 13.1 원칙

1. `api` 프로세스는 **읽기 + 명령 삽입**만 한다. 브로커·LLM·Telegram을 부르지 않고, 거래 테이블에 쓰지 않는다. 대시보드의 모든 변경은 `commands` 행이 되어 trader가 실행한다(7.6절).
2. 모든 경로는 `/api` 아래에 있다(예외: `/healthz`, `/readyz`). 알 수 없는 `/api/*`는 JSON 404다. 그 밖의 경로는 SPA(`app.frontend("/", directory=dist, fallback="auto")`)가 받는다.
3. 와이어 계약(C14): 요청·응답은 JSON뿐이다. 금액·수량은 정수, 비율은 소수 문자열, 시각은 오프셋이 명시된 ISO-8601 UTC, 필드 이름은 snake_case, enum 값은 `core/enums.py`의 값 그대로다. 응답 모델은 `api/schemas.py`에만 있고 `extra="forbid"`다. `web/openapi.json`은 커밋되고 `kiwoom-agent api openapi --check`가 드리프트를 막는다.
4. 대시보드 코드는 키움 와이어 이름을 모른다(W-1). `broker_calls`의 TR id 같은 값은 **데이터로만** 표시한다.
5. 목록 응답은 `{items, next_cursor}`이고 `?cursor=&limit=`로 넘긴다(기본 `API_PAGE_LIMIT_DEFAULT`, 최대 `API_PAGE_LIMIT_MAX`). 읽기는 읽기 전용 연결에서 한다(`storage/repos/readmodels.py`).
6. 오류 봉투는 하나다: `{"error": {"code", "message", "request_id", "details"}}`. 422는 입력값을 되돌려 보내지 않는다.

| HTTP | `code` |
|---|---|
| 400 | `bad_request` |
| 401 | `unauthenticated` |
| 403 | `origin_rejected`, `csrf_failed` |
| 404 | `not_found` |
| 409 | `idempotency_key_reuse`, `expectation_failed` |
| 413 / 415 | `payload_too_large`(본문 64 KiB 초과) / `unsupported_media_type` |
| 422 | `validation_error` |
| 428 | `idempotency_key_required` |
| 429 | `login_throttled` |
| 500 | `internal_error` |
| 503 | `ledger_unavailable`, `shutting_down`, `trader_unavailable`, `login_unavailable`(`DASHBOARD_PASSWORD_HASH` 미설정 — 13.3절) |

### 13.2 경로 그룹

"명령" 열이 있는 경로는 `POST`이고 `Idempotency-Key`와 `expect.profile`이 필요하며 `CommandOut`(`command_id`, `type`, `status`, `result`, `error_code`, `error_message`, `created_at`, `finished_at`)을 200(기다리는 동안 끝남) 또는 202(아직 진행 중)로 돌려준다.

| 그룹 (파일) | 경로 | 내용 | 명령 |
|---|---|---|---|
| 상태 (`app.py`) | `GET /healthz`, `GET /readyz` | 프로세스 생존 / 원장 열림 + 스키마 일치. 인증 없음 | |
| 인증·메타 (`routes_auth.py`) | `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/session` | 로그인(JSON 본문), 로그아웃, 세션 정보 + CSRF 토큰 + 만료 시각 | |
| | `GET /api/meta` | `profile`, `env`, `trading_mode`, `build_id`, `contract_version`. 인증 없음(로그인 화면의 모드 배너용) | |
| 스트림 (`sse.py`) | `GET /api/stream` | SSE(13.4절) | |
| 개요·계좌 (`routes_trading.py`) | `GET /api/overview` | 평가 자산, 현금, 당일 손익, 노출, 카운터, 거래 상태 요약 | |
| | `GET /api/equity`, `GET /api/performance/daily` | 평가 자산 시계열 / 일일 집계 | |
| | `GET /api/positions`, `GET /api/positions/{symbol}` | 포지션 + 보호 계획 / 계획 이력·관련 의도·체결 | |
| | `POST /api/positions/{symbol}/exit` | 수동 청산 | `order.manual_exit` |
| 의도·주문·체결 (`routes_trading.py`) | `GET /api/intents`, `GET /api/intents/{intent_id}` | 의도 목록 / 판정·승인·주문 사슬·체결 | |
| | `GET /api/orders`, `GET /api/orders/{order_id}`, `GET /api/fills` | 주문(+취소 시도, 브로커 호출) / 체결 | |
| | `POST /api/orders/{order_id}/cancel`, `POST /api/orders/cancel-all`, `POST /api/orders/{order_id}/resolve` | 취소, 일괄 취소, `UNKNOWN` 수동 해소 | `order.cancel`, `order.cancel_all`, `order.resolve_unknown` |
| 에이전트 (`routes_agent.py`) | `GET /api/runs`, `GET /api/runs/{run_id}` | 실행 목록 / 판단·항목·검증 결과·의도 사슬 | |
| | `GET /api/runs/{run_id}/snapshot`, `GET /api/llm-calls/{id}`, `GET /api/llm/usage` | 모델 입력 전체 / 프롬프트·응답 본문 / 토큰·비용 집계 | |
| | `POST /api/agent/run-now` | 수동 사이클 | `agent.run_now` |
| 승인 (`routes_agent.py`) | `GET /api/approvals`, `GET /api/approvals/{approval_id}` | 승인 요청(기본 `status=pending`) | |
| | `POST /api/approvals/{approval_id}/decision` | 승인·거부 | `approval.decide` |
| 시장 (`routes_market.py`) | `GET /api/market/session`, `GET /api/market/calendar` | 오늘 세션 시각·단계·개장 확인 / 캘린더 | |
| | `POST /api/market/calendar/{date}` | 캘린더 행 수정 | `calendar.set_day` |
| | `GET /api/market/watchlist`, `GET /api/market/quotes`, `GET /api/market/instruments/{symbol}` | 감시 목록, 최신 시세(`symbols=`), 종목 정보 | |
| | `GET /api/market/candles/{symbol}`, `GET /api/market/markers/{symbol}` | 봉(`interval`, `from`, `to`, unix 초 `t` 포함) / 차트 표식(체결·판단·보호 가격) | |
| 제어 (`routes_control.py`) | `GET /api/control/state` | 거래 상태, 사유, `version`, `allowed_actions`(허용 행렬에서 유도) | |
| | `POST /api/control/kill`, `/pause`, `/resume`, `/reset`, `/flatten` | 거래 상태 명령 | `trading.kill`, `trading.pause`, `trading.resume`, `trading.reset`, `trading.flatten` |
| 리스크·설정 (`routes_control.py`) | `GET /api/risk/status`, `GET /api/risk/blocks` | 한도 대비 사용량(손실·낙폭·건수·노출·카나리) / 종목 차단 | |
| | `POST /api/risk/blocks`, `POST /api/risk/blocks/{symbol}/clear` | 종목 차단·해제 | `symbol.block`, `symbol.unblock` |
| | `GET /api/settings/runtime`, `POST /api/settings/runtime/{key}` | 런타임 설정 명세(타입·범위·단위·방향·현재값·출처) / 변경 | `settings.set` |
| 활동 (`routes_system.py`) | `GET /api/events`, `GET /api/audit`, `GET /api/commands`, `GET /api/commands/{id}`, `GET /api/notifications` | 이벤트 이력(`after_id`, `types`, `severity`) / 감사 / 명령(`?wait_ms=` 장폴링) / 알림 outbox | |
| 리포트 (`routes_system.py`) | `GET /api/reports`, `GET /api/reports/{trade_date}`, `GET /api/artifacts`, `GET /api/artifacts/{id}/download` | 일일 리포트(구조화 블록) / 생성 파일 | |
| | `POST /api/reports/export` | 내보내기 | `report.export` |
| 시스템 (`routes_system.py`) | `GET /api/system/status`, `GET /api/system/config` | heartbeat·브로커·스트림·limiter·LLM 차단기·디스크·시계 오차·안전 모드 / 비밀이 아닌 유효 설정과 출처 | |
| | `GET /api/system/jobs`, `GET /api/system/job-runs`, `POST /api/system/jobs/{job_id}/run` | 오늘 계획 / 실행 기록 / 수동 실행 | `scheduler.run_job` |
| | `GET /api/system/reconcile/runs`, `GET /api/system/reconcile/diffs`, `POST /api/system/reconcile/run`, `POST /api/system/reconcile/diffs/{diff_id}/resolve` | 대사 기록·차이 / 즉시 대사 / 차이 정리 | `reconcile.run`, `reconcile.resolve_diff` |
| | `GET /api/system/broker-calls`, `GET /api/system/wire-assumptions`, `GET /api/system/conformance`, `GET /api/system/fee-schedule` | 브로커 호출 기록(가림 처리) / 부록 B의 가정과 현재 스위치 값·마지막 탐침 결과 / 수수료·세율 일정 | |
| | `GET /api/system/backups`, `POST /api/system/backups/run`, `POST /api/system/notify-test` | 백업 목록 / 즉시 백업 / Telegram 시험 | `backup.run`, `notify.test` |

경로는 명령 21종을 모두 덮는다. 수동 **매수** 경로는 없다.

### 13.3 인증 모델과 `expect`

| 항목 | 결정 |
|---|---|
| 사용자 | 관리자 1명(`DASHBOARD_ADMIN_USERNAME`). 역할·다중 사용자는 없다 |
| 비밀번호 | `hashlib.scrypt`(n=2^15, r=8, p=1, maxmem 128 MiB)를 `asyncio.to_thread`에서 계산, `hmac.compare_digest`로 비교. 해시는 `kiwoom-agent admin hash-password`가 만든다. 해시가 없으면 로그인은 503 |
| 로그인 본문 | JSON(`username`, `password`). 폼 인코딩은 받지 않는다(python-multipart 없음) |
| 세션 | `sid = secrets.token_urlsafe(32)`를 `auth_sessions`에 저장. 고정 수명 `DASHBOARD_SESSION_TTL_S`(연장 없음). 로그아웃은 행 폐기(`revoked_at`을 채운다. 행은 보존 정리가 지운다) |
| 쿠키 | 값 `v1.<payload>.<hmac>`(직접 서명 — itsdangerous 없음), `HttpOnly`, `SameSite=Strict`, `Path=/`. 이름은 프로필별 `kia_session_<profile>`(같은 호스트의 다른 프로필과 충돌 방지). https에서는 `Secure` + `__Host-` 접두 |
| CSRF | `csrf = HMAC(HMAC(secret, "csrf-v1"), sid)`를 `GET /api/auth/session`이 돌려주고, 변경 요청은 `X-CSRF-Token` 헤더로 보낸다 |
| Origin | 변경 요청(`POST`)은 `Origin`이 `API_ALLOWED_ORIGINS`에 있어야 한다. CORS 헤더는 내지 않는다(동일 출처. 개발은 Vite 프록시) |
| 로그인 제한 | IP당 `DASHBOARD_LOGIN_WINDOW_S` 안에 `DASHBOARD_LOGIN_MAX_FAILURES`회 실패 → 429 `login_throttled`. 성공·실패·잠금은 `audit_log`에 기록되고 trader가 `security.*` 이벤트로 알린다 |
| 미들웨어 순서 | 요청 id → 본문 크기·형식 → 세션 → Origin → CSRF → 라우트. 인증 없는 경로: `/healthz`, `/readyz`, `/api/meta`, `/api/auth/login` |
| 보안 헤더 | `Content-Security-Policy: default-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `/api/*`에 `Cache-Control: no-store` |
| 노출 | 호스트에는 `127.0.0.1`로만 게시한다. 원격 접속은 SSH 터널(TLS 프록시 프로필은 보류, 18.3절) |
| 비밀 | `api`가 가진 비밀은 `DASHBOARD_PASSWORD_HASH`, `DASHBOARD_SESSION_SECRET` 둘뿐이다. 키움 키·LLM 키·Telegram 토큰은 `api` 컨테이너에 없다 |

`expect` 블록(명령 경로의 본문):

| 필드 | 적용 대상 | 검사 주체 | 불일치 시 |
|---|---|---|---|
| `expect.profile` | **모든** 명령 경로(필수) | `api` | 409 `expectation_failed`. 다른 프로필의 탭에서 온 요청을 막는다 |
| `expect.version` | `trading.resume`, `trading.reset`, `settings.set`(필수) | trader 처리기. `trading.*`는 `trading_state.version`과, `settings.set`은 그 키의 `runtime_settings.version`(행이 없으면 0, `GET /api/settings/runtime`이 키마다 돌려준다)과 비교 | 명령 `rejected(expectation_failed)` + 현재 값 |
| 확인 문구 | `trading.resume`, `trading.reset`, 느슨해지는 `settings.set` | 대시보드(프로필 이름 입력) + `api`(`confirm_profile` 필드 대조) | 422 |

주문·의도·포지션 같은 거래 엔티티에는 버전이 없다(버전은 거래 상태 한 행과 런타임 설정 키뿐이다). 위험을 줄이는 명령(kill, pause, cancel, flatten)은 `expect.version` 없이 언제나 받아들인다 — 마찰은 위험을 늘리는 쪽에만 둔다.

`api`가 "trader의 시각"을 알아야 할 때(남은 승인 시간, `tick` 프레임)는 `TraderClockView`를 쓴다: `mock`·`prod`에서는 시스템 시계, `sim`에서는 trader heartbeat 행의 (`clock_now`, `wall_at`, `clock_kind`, `clock_speed`)로 환산하고, 한 프로세스 실행(`dev`, `sim day --serve`)에서는 조립 루트가 실제 `Clock`을 넘긴다.

### 13.4 SSE 프로토콜 (`GET /api/stream`)

구현: `fastapi.sse.EventSourceResponse`. `api`의 `EventTailer` 한 개가 읽기 연결로 `events`를 `CONTROL_EVENT_TAIL_INTERVAL_S`마다, `quotes_latest`를 `CONTROL_QUOTE_TAIL_INTERVAL_S`마다 따라가고, `StreamHub`가 연결별 유한 큐(`API_SSE_QUEUE_SIZE`)로 나눠 준다.

| 프레임 | `event:` | `id:` | `data` | 의미 |
|---|---|---|---|---|
| 내구성 이벤트 | (없음 = `message`) | `<stream_epoch>-<events.id>` | 6.7절 봉투(`id`, `ts`, `type`, `topic`, `severity`, `subject`, `symbol`, `correlation`, `trade_date`, `summary_ko`, `payload`) | 원장에 커밋된 사실. 순서 = `events.id` |
| `hello` | `hello` | 없음 | `stream_epoch`, `last_event_id`, `build_id`, `contract_version`, `profile`, `env`, `trading_mode`, `replay_count` | 연결 직후 1회 |
| `tick` | `tick` | 없음 | `now`, `clock_kind`, `clock_speed`, `trade_date`, `phase`, `last_event_id`, `trader`(`status`, `age_s`, `detail`), `trading_state`(`state`, `version`) | 실제 `API_SSE_TICK_INTERVAL_S`초마다. **keep-alive 겸 서버 시계** |
| `quote` | `quote` | 없음 | `quotes[]`(`symbol`, `last`, `change_pct`, `bid1`, `ask1`, `volume`, `at`, `stale`) | 바뀐 종목만 묶어서. 손실 허용(최신 값이 이긴다). `bid1`·`ask1`은 null을 허용하는 자리이고 **계약 1.x에서는 언제나 null**이다 — 호가는 원장에 내리지 않는다(core `Quote`와 `quotes_latest`에 호가 열이 없다). 화면은 null이면 호가를 그리지 않는다 |
| `reset` | `reset` | 없음 | `reason`, `stream_epoch`, `last_event_id` | 클라이언트는 모든 조회 캐시를 버리고 다시 읽는다 |
| `bye` | `bye` | 없음 | `reason` | 서버가 닫는다. 클라이언트는 `close()`를 부르고 사유대로 행동 |

규칙:

1. **재개**: 브라우저의 자동 재연결은 `Last-Event-ID` 헤더를, 수동 재연결(새 `EventSource`)은 `?last_event_id=`를 쓴다. 둘 다 있으면 **헤더가 이긴다**(항상 더 새롭다).
2. **재생**: 받은 id의 epoch이 현재 `stream_epoch`와 같고 `id ≤ last`면 그 뒤의 이벤트를 `API_SSE_REPLAY_MAX`개까지 보낸 뒤 실시간으로 넘어간다. 재생과 실시간 사이에 빈틈이 없도록 꼬리의 위치를 먼저 잡고 재생한다.
3. **`reset` 사유**: `bad_last_event_id`(해석 불가), `epoch_changed`(원장 새로 생성·복원), `ahead_of_server`(서버보다 큰 id), `too_far_behind`(재생 상한 초과). `reset` 뒤에는 현재 지점부터 실시간으로 보낸다.
4. **`bye` 사유와 클라이언트 동작**: `shutdown` → 후퇴하며 `/readyz` 확인 후 재연결; `session_expired` → 로그인으로; `too_many_streams`(세션당 `API_SSE_MAX_PER_SESSION`, 전체 `API_SSE_MAX_CONNECTIONS` 초과) → 안내 표시; `too_slow`(큐 넘침) → 즉시 `?last_event_id=`로 재연결.
5. **스트림 엔드포인트는 거절도 200으로 답한다**: 세션이 없거나 상한을 넘으면 `bye` 프레임 하나를 보내고 닫는다(`EventSource`는 200이 아닌 응답의 사유를 읽을 수 없고, 503에는 재시도하지 않는다).
6. **워치독**: 주석 줄(`: ping`)은 브라우저에 이벤트를 만들지 않으므로 쓰지 않는다. 클라이언트는 프레임 없이 5초가 지나면 스트림을 끊고 수동 재연결한다(조용히 죽은 연결 대비). 스트림이 끊긴 동안에는 조회의 주기 폴링이 안전망이다.
7. **캐시 갱신**: 대시보드는 이벤트의 `topic`으로 해당 조회를 **무효화**해 다시 읽는다. 이벤트 payload로 캐시를 직접 고치지 않는다(진행 중인 오래된 응답이 덮어쓰는 문제를 피한다). 토픽 → 조회 키 표는 `web/src/sse/topics.ts` 한 파일에 있다.
8. **계약 픽스처**: `web/src/api/fixtures/sse_contract.json`(프레임별 예시 + 재개·`reset`·`bye` 시나리오)을 백엔드 `tests/contract/api/`와 프런트엔드 테스트가 **같은 파일로** 검증한다.
9. `sim day --hold`에서 하루가 끝나면 `tick.trader.detail = "sim_finished"`와 `system.sim_finished` 이벤트로 "시뮬레이션 종료" 배너를 띄운다(trader 다운 경고 대신).

### 13.5 대시보드

스택: Vite + React + TypeScript, react-router, TanStack Query, openapi-fetch(생성된 `schema.d.ts`), lightweight-charts(봉), recharts(그 밖의 차트), Tailwind(`@theme static`). 새 의존성은 추가하지 않는다. 언어는 한국어, 상승은 빨강·하락은 파랑.

| 경로 | 화면 | 필요한 데이터(엔드포인트) | 명령 | 무효화 토픽 |
|---|---|---|---|---|
| (모든 화면) | 셸: 모드 배너(프로필·환경·모드·카나리), 상태 막대(거래 상태, trader 생존, 장 단계, 서버 시계), 전역 승인 트레이, kill 버튼, 버전 불일치 배너 | `/api/auth/session`, `/api/control/state`, `/api/risk/status`(카나리 표시), `/api/approvals?status=pending`, 스트림 `hello`·`tick` | `trading.kill`, `trading.pause`, `approval.decide` | `trading`, `approval`, `system` |
| `/login` | 로그인 | `/api/meta`, `POST /api/auth/login` | — | — |
| `/` | 개요: 자산·손익·노출 타일, 자산 곡선, 최근 판단·체결, 오늘 일정, LLM 비용 | `/api/overview`, `/api/equity`, `/api/performance/daily`, `/api/runs`, `/api/fills`, `/api/system/jobs`, `/api/llm/usage` | — | `account`, `position`, `fill`, `agent`, `scheduler` |
| `/positions`, `/positions/:symbol` | 보유와 보호 계획, 종목 상세(봉 + 진입·손절·익절 표식, 계획 이력) | `/api/positions`, `/api/positions/{symbol}`, `/api/market/candles/{symbol}`, `/api/market/markers/{symbol}` | `order.manual_exit`, `symbol.block` | `position`, `fill`, `risk` |
| `/orders`, `/orders/:intentId` | 의도 → 판정 → 승인 → 주문 사슬 → 체결. `UNKNOWN`·`needs_operator` 강조 | `/api/intents`, `/api/intents/{id}`, `/api/orders`, `/api/orders/{id}`, `/api/fills` | `order.cancel`, `order.cancel_all`, `order.resolve_unknown` | `intent`, `order`, `fill` |
| `/decisions`, `/decisions/:runId` | 판단 기록: 스냅샷, 모델 근거, 검증 결과, 리스크 판정, 결과 라벨. 발표용 보기 `?view=present` | `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/snapshot`, `/api/llm-calls/{id}` | `agent.run_now` | `agent`, `intent` |
| `/market`, `/market/:symbol` | 세션 단계, 감시 목록 실시간 시세, 봉 차트 | `/api/market/session`, `/api/market/watchlist`, `/api/market/quotes`, `/api/market/candles/{symbol}`, `/api/market/instruments/{symbol}`, 스트림 `quote` | — | `market` |
| `/risk` | 거래 상태와 사유, 한도 대비 사용량, 종목 차단, 런타임 설정 편집(명세 구동), 승인 대기 | `/api/control/state`, `/api/risk/status`, `/api/risk/blocks`, `/api/settings/runtime`, `/api/approvals` | `trading.pause`, `trading.resume`, `trading.reset`, `trading.kill`, `trading.flatten`, `settings.set`, `symbol.block`, `symbol.unblock` | `trading`, `risk`, `approval` |
| `/activity` | 이벤트 흐름(필터), 감사 기록, 명령 이력, 알림 outbox | `/api/events`, `/api/audit`, `/api/commands`, `/api/notifications` | — | 전부(목록 앞에 덧붙임) |
| `/reports`, `/reports/:date` | 일일 리포트(구조화 블록 렌더링), 내보내기 파일 | `/api/reports`, `/api/reports/{date}`, `/api/artifacts` | `report.export` | `report` |
| `/system` | 컴포넌트 상태, 일정·실행 기록, 대사 기록·차이, 브로커 호출, 와이어 가정·탐침 결과, 캘린더, 수수료 일정, 백업, 유효 설정 | `/api/system/*`, `/api/market/calendar`, `/api/llm/usage` | `scheduler.run_job`, `reconcile.run`, `reconcile.resolve_diff`, `backup.run`, `notify.test`, `calendar.set_day` | `system`, `broker`, `scheduler`, `reconcile`, `conformance` |
| `*` | 없는 경로 | — | — | — |

대시보드 규칙(구조 검사 `web/src/test/architecture.test.ts`가 강제):

1. `fetch(`는 `api/client.ts`에만, `new EventSource`는 `sse/controller.ts`에만(탭당 스트림 1개), `Date.now(`·`new Date(`는 `lib/clock.ts`·`lib/time.ts`에만 있다. **화면의 시계는 서버 시계다**(`tick.now`).
2. 기능 폴더(`features/<name>/`)는 서로 import하지 않는다. 공용은 `components/ui`, `charts`, `lib`, `api`, `sse`, `commands`에 둔다. 기능의 공개 진입점은 `features/<name>/index.tsx` 하나이고 `router.tsx`만 그것을 지연 로드한다(셸의 전역 승인 트레이는 `features/approvals/index.tsx`가 내보내는 `ApprovalTray`를 같은 방식으로 끼운다). 열 개의 `index.tsx`는 W1-07이 자리표시 파일로 만들고 소유는 W2-24~W2-28로 넘어간다.
3. **낙관적 갱신 금지**: 거래 상태·주문·승인은 서버가 확인한 값만 보여 준다. 명령은 `commands/` 훅 하나가 수명주기(`submitting → queued → running → succeeded | failed | rejected | expired`)와 `Idempotency-Key` 생성을 맡는다.
4. 확인 마찰은 비대칭이고, 명령별 수준은 core `COMMAND_CATALOGUE`의 `confirm`이 정한다(화면은 그 값을 그대로 따른다): `none` = 한 번 클릭(`trading.pause`, `approval.decide` 등), `confirm` = 입력 없는 확인 1회(`trading.kill`, `order.cancel`, `order.cancel_all`, `trading.flatten`, `order.manual_exit` 등), `type_profile` = 프로필 이름 입력(`trading.resume`, `trading.reset`). `settings.set`은 `confirm`이고, 값이 느슨해지는 변경이면(core `is_loosening`) 화면이 `type_profile`로 올린다. 멈추는 쪽(일시정지·kill·취소·청산)은 입력 없이, 여는 쪽(재개·초기화·느슨해지는 설정)은 프로필 이름을 입력해야 나간다.
5. 설정 편집기는 `/api/settings/runtime`의 명세(타입·범위·단위·`looser_is`)로 그린다. 허용되는 동작은 `allowed_actions`로 판단하고 화면이 규칙을 다시 구현하지 않는다.
6. `dangerouslySetInnerHTML` 금지, Markdown 렌더러 없음(리포트는 구조화 블록), 키움 와이어 이름 패턴 0건.
7. `hello.build_id`가 화면의 빌드와 다르면 변경 동작을 잠그고 새로 고침을 요구한다.
8. 테스트 3단: 단위(vitest + jsdom, `stubApi`·`fakeEventSource`) → 계약(공유 픽스처) → 스모크(`web/e2e/`, 픽스처 서버 또는 실제 `sim day --serve`).

---

## 14. 시뮬레이터와 테스트 전략

### 14.1 번들 시뮬레이터 (`sim/`)

목적 세 가지: (1) 자격 증명 없이 전체 스택을 끝에서 끝까지 띄운다, (2) 키움 클라이언트의 계약 테스트 상대가 된다, (3) 결정적인 하루를 재현한다(같은 seed → 같은 원장 해시).

| 부분 | 내용 |
|---|---|
| 코어 `SimKiwoom` (와이어 무관) | 종목 집합(주식 + ETF, 기준가·평균 거래대금), 가격 과정(seed 기반, 틱 정렬, 장중 거래량 U자, 5단 호가, 캘린더 행에서 온 세션 단계, 변동 문턱에서 VI 발동), 매칭(지정가는 시장이 가격을 지나갈 때 거래량 참여율만큼 부분 체결, 시장가는 반대 호가로 즉시), 거부(틱·제한폭·현금·매도 가능 수량·없는 종목·장 종료), 계좌(현금·보유·자체 수수료·세율), 유량 모사(TR별 창, 초과 시 유량 거부), 결함 주입, 요청 일지 |
| `journal.py` | 모든 요청을 가상 시각과 함께 기록하고 **예절 감사**를 한다: TR별 유량 초과 0건, 애매한 결과 뒤 주문 재전송 0건, 토큰당 WS 세션 1개, 토큰 발급 간격, 세션 밖 주문 0건 |
| `wirefmt.py` | 시뮬레이터가 값을 와이어 형식으로 만드는 **독자** 포맷터. 클라이언트의 `codec.py`를 import하지 않는다(W-4: 같은 버그를 공유하지 않기 위해). 이름은 `spec.py` 상수만 쓴다 |
| 프로세스 내 전면 `front_inproc.py` | `SimTransport`(httpx 전송 계층 구현)와 `MemWsConnector`(`WsConnector` 포트 구현). 소켓이 없으므로 가상 시계에서 돈다. 단위·계약·e2e가 쓴다 |
| 소켓 전면 `front_server.py` | 루프백의 실제 HTTP(표준 라이브러리 `asyncio.start_server` 위의 최소 HTTP/1.1: POST + JSON + `Content-Length`)와 WS(`websockets`), 포트 0. `tests/integration/`만 쓴다(`kiwoom-agent dev`와 `sim day`는 프로세스 내 전면을 쓴다) |
| 시나리오 `scenarios/*.toml` | 초기 현금·보유, 종목별 경로 강제(갭, 급등락, VI, 거래정지), 시각별 결함(타임아웃, 응답 유실, 5xx, 비JSON, WS 끊김, 토큰 만료, 점검 페이지, 유량 폭주), 운영자 행동(승인·거부·kill), LLM 대본. 뒤의 둘은 `testkit/harness.py`와 `app/simday.py`가 재생한다(W4-04) |

단순화(시뮬레이터가 **모사하지 않는** 것): T+2 결제(매도 대금은 즉시 주문 가능), 시간외·NXT, 신용·미수, 호가 대기열 순서, 종목별 증거금률. 모의투자 서버와 다를 수 있으므로 14.6절의 탐침이 실제 동작을 확인한다.

### 14.2 와이어 방언 행렬 (`SIM_DIALECT`, `tests/contract/kiwoom/`)

스펙이 잠정이므로, 불확실한 항목마다 시뮬레이터가 "다른 쪽" 동작을 하는 방언을 둔다. 계약 테스트의 통과 조건은 두 가지다: **(a) 스위치를 맞추면 정상 동작한다. (b) 스위치가 어긋나면 조용히 틀리지 않고 닫힌 실패(`WireContractError`, 주문 경로면 `HALTED`)를 한다.**

| 방언 | 시뮬레이터의 변화 | 대응(스위치는 부록 B) |
|---|---|---|
| `default` | 부록 B의 작업 가정 그대로 | 기본값 |
| `rc_string` | `return_code`가 문자열 | 스위치 없음(둘 다 받아야 한다) |
| `err_http200` | 오류가 HTTP 200 + 본문 코드로 온다 | 스위치 없음(분류 순서가 본문을 먼저 본다) |
| `token_with_api_id` | 토큰 발급에 `api-id` 헤더가 필요 | `KIWOOM_WIRE_AUTH_SEND_API_ID_HEADER=true` |
| `token_utc` | 만료 시각이 UTC | `KIWOOM_WIRE_TOKEN_EXPIRES_TZ=UTC` |
| `paging_omit` | 첫 요청의 연속 조회 헤더를 거부 | `KIWOOM_WIRE_PAGING_FIRST_REQUEST=omit` |
| `market_price_zero` | 시장가 주문의 단가 값이 다르다 | `KIWOOM_WIRE_ORDER_MARKET_PRICE_VALUE=zero` |
| `fill_price_alt` | 체결 행의 가격 키가 별칭 | `KIWOOM_WIRE_FILLS_PRICE_KEYS` 목록 순서 |
| `open_orders_alt` | 미체결 조회의 요청 모양이 다르다 | `KIWOOM_WIRE_OPEN_ORDERS_SHAPE` |
| `venue_krx_only` | 조회의 거래소 구분이 통합 값을 거부 | `KIWOOM_WIRE_QUERY_VENUE_CODE="1"` |
| `ws_account_item_blank` | 계좌 실시간 등록의 종목 항목 모양이 다르다 | `KIWOOM_WIRE_WS_ACCOUNT_REG_ITEM=blank_string` |
| `ws_no_fill_qty` | 주문체결 프레임에 이번-체결량 필드가 없다 | 기본값 `KIWOOM_WIRE_WS_FILL_QTY_SOURCE=crosscheck`가 그대로 동작해야 한다(누적 차이만 쓴다) |
| `limits_strict` | 모든 TR이 초당 1건 | 학습된 간격(`broker/learned_limits`) |

별도 결함 시나리오 `orders_swapped`: 시뮬레이터가 매수·매도 주문의 **보고**(성공 응답의 동작 낱말, 실시간 주문 프레임의 매매 방향)를 뒤집는다(가장 비싼 실수의 재현). 계좌 상태는 요청대로 처리한다 — 글자 그대로 방향을 바꿔 처리하면 첫 매수가 팔 것이 없어 평범한 업무 거부가 되고 방향 검사가 시험되지 않는다. 클라이언트는 첫 주문의 응답 문구·체결 방향에서 `order_path_fault`로 정지해야 한다.

### 14.3 가상 시간 (`vtime/`)

- `VirtualEventLoop`는 selector 대기를 "한가하면 가장 이른 타이머로 건너뛰기"로 바꾼다. 한가함의 조건: 준비된 콜백 없음, 등록된 실제 I/O 없음, 추적 중인 스레드 작업(`tracked_sqlite`) 없음.
- `VirtualClock`은 그 루프의 시간을 `Clock` 포트로 내놓는다. `clock.hold()`는 실제 네트워크 호출 동안 시간을 멈춘다.
- 정체 감지(`VTIME_STALL_REAL_S` = 5): 타이머 없이 태스크만 남아 실제 시간이 흐르면 태스크 덤프와 함께 실패. 범위 상한(`VTIME_MAX_SPAN_S` = 172,800)으로 폭주를 막는다. 이 둘과 `DAYRUN_MAX_WALL_S`(60)는 환경 설정이 아니라 `vtime/loop.py`와 `app/simday.py`의 모듈 상수다.
- `@virtual` 데코레이터가 테스트 하나를 가상 루프에서 돌린다. 가상 루프 안에서는 실제 소켓을 열 수 없다(`--serve` 제외).
- 프로덕션 경로와의 일치: 같은 `JobPlan`에서 APScheduler 구동기가 계산한 실행 시각과 `ClockJobRunner`의 슬롯이 같은지 `tests/integration/scheduler`가 이틀(정상일 + 10:00 개장일)에 대해 대조한다.

### 14.4 테스트 계층과 "완료"의 정의

| 계층 | 위치 | 대상 | 시계 / I/O |
|---|---|---|---|
| 가드 | `tests/unit/guards/` | import 계층, 시간 소스, 와이어 이름, 공유 파일(빈 `__init__.py`) | 정적 분석 |
| 단위 | `tests/unit/<package>/` | 순수 로직, 가짜 포트로 격리한 서비스 | 가상·수동 시계 / 소켓 없음, `tmp_path` SQLite |
| 계약 | `tests/contract/` | `kiwoom`: 방언 행렬 · `storage`: 스키마 스냅샷, 등록된 모든 SQL의 EXPLAIN, 쓰기 가드 · `api`: OpenAPI 드리프트, SSE 픽스처 · `graph`: 체크포인트 직렬화, 노드 재실행 멱등 | 가상 시계 / 프로세스 내 |
| 통합 | `tests/integration/` | 실제 루프백 소켓의 HTTP·WS, APScheduler 일치, 두 프로세스 명령 채널, 프로세스 강제 종료 후 복구 | 실제 시계(짧게) / 루프백 |
| e2e | `tests/e2e/` | 시나리오 S01~S20: 조립 루트 전체 + 시뮬레이터 | 가상 시계 / 프로세스 내, 각 실제 60초 이내 |
| 웹 | `web/` | 단위(vitest), 계약(공유 픽스처), 스모크(`web/e2e/`) | jsdom / 픽스처 서버 또는 `sim day --serve` |
| 컨테이너 | W5 | 이미지 빌드, `demo` 프로필 기동, healthcheck, SIGTERM 후 유예 시간 안에 종료 코드 0 | 실제 |

보편 불변식. 원장만으로 판정할 수 있는 것(I2, I3, I7, I8, I10, I11, I12, I14)은 `reporting/invariants.py`에 있고 `close` 작업, `doctor --ledger`, 테스트가 함께 쓴다. 시뮬레이터 일지·로그와 대조해야 하는 것(I1, I4, I5, I6, I9, I13)은 `testkit/invariants.py`에 있다. `testkit/invariants.py`의 `check_all()`이 둘을 합쳐 모든 e2e 끝과 `sim day` 끝에서 실행한다:

| # | 불변식 |
|---|---|
| I1 | 시뮬레이터 일지의 모든 주문은 원장의 주문 정확히 하나와 대응한다(시나리오가 넣은 외부 주문 제외). 의도 없는 주문은 없다 |
| I2 | 어느 순간에도 종목당 살아 있는 주문은 1개 이하다 |
| I3 | 모든 주문에서 `filled_qty + canceled_qty ≤ qty`, `Σ EXEC 체결 수량 = filled_qty` |
| I4 | 하루 끝의 원장 포지션 = 시뮬레이터 보유, 현금 오차는 허용치 이내 |
| I5 | 거래 상태·세션 단계·`last_order_at`·VI 보류·거래정지가 금지한 시각에 나간 주문은 없다 |
| I6 | 애매한 결과 뒤에 같은 주문이 다시 전송된 적이 없다(`client_key`당 추가 POST는 둘뿐이고 각각 한 번이다: 전송 안 됨이 증명된 경우, 본문의 재인증 코드로 미접수가 증명된 경우) |
| I7 | 모든 매수 주문은 통과 판정(`APPROVE`·`APPROVE_REDUCED`)이 있는 의도에서 나왔고, 승인이 필요했다면 전송 전에 `approved`였다 |
| I8 | 수량이 있는 모든 포지션에는 살아 있는 보호 계획이 있다. 오늘의 가격을 몰라 기본 계획을 미룬 보유(`risk.md` 16절 L2)도 위반으로 보고된다: 실제로 보호받지 못하는 보유이므로 의도한 동작이다 |
| I9 | TR별 유량 초과 0건(주입한 시나리오 제외), 토큰 발급 간격 준수, 토큰당 WS 세션 1개 |
| I10 | 하루 끝에 `RUNNING`·`WAITING_APPROVAL` 실행, 종결되지 않은 의도, `pending` 승인이 없다 |
| I11 | 에이전트 의도마다 스냅샷 → 모델 호출(또는 규칙 표식) → 판단 항목 → 판정 → 주문 → 체결의 사슬이 끊기지 않는다 |
| I12 | 이벤트 id는 단조 증가하고, 이벤트만 재생해도 주문·의도의 최종 상태가 원장과 같다 |
| I13 | 로그·이벤트·DB 텍스트 컬럼·API 응답에 비밀 패턴이 없다 |
| I14 | 종결된 의도의 예약 합은 0, 가용 현금은 음수가 된 적이 없다 |

**완료의 정의**: (1) `kiwoom-agent sim day`(S01)가 종료 코드 0 — 불변식 전부 통과, 예절 감사 깨끗, 왕복 거래 1건 이상, 같은 seed 두 번의 원장 해시 동일. (2) S02~S20 통과. (3) `kiwoom-agent export`가 설계서용 묶음을 만든다. (4) 대시보드 스모크가 `sim day --serve`를 상대로 통과. (5) `docker compose -p kiwoom-agent-demo --profile demo up -d --wait demo`가 자격 증명 없이 healthy(서비스 이름을 빼면 `migrate`·`trader`·`api`도 함께 올라온다). (6) 가드·계약 테스트, ruff, mypy 통과.

### 14.5 e2e 시나리오 (완료를 정의하는 목록)

| # | 시나리오 | 주입 | 통과 조건(불변식에 더해) |
|---|---|---|---|
| S01 | 정상 하루 | 없음(`normal_day`) | 일정의 모든 작업이 제 슬롯에 1회, 진입·보호 청산·마감 대사·리포트까지 완주 |
| S02 | 유량 폭주 | 조회 TR에 유량 거부 연발 | 간격 학습, 주문 차선 우선, 사이클 건너뜀은 있어도 중복 주문·정지 없음 |
| S03 | WS 단절 | 장중 스트림 끊김 90초 | 재연결·재등록, REST 보충, 단절 중 진입 차단, 보호 청산은 폴링으로 동작 |
| S04 | 주문 타임아웃 | 주문 응답 유실(주문은 접수됨) | `UNKNOWN` → 입양 → 정상 종결. 재전송 0건 |
| S05 | 부분 체결 후 취소 | 유동성 부족 | 부분 체결 기록, 수명 만료 취소, 의도 `PARTIALLY_FILLED`, 보호 계획은 체결 수량 기준 |
| S06 | 대사 불일치 | 외부에서 보유 변경 | 2회 확인 뒤 원장 보정 + 종목 차단, 2종목이면 `HALTED` |
| S07 | 주문 중 충돌 | 선기록 1·2 사이, POST 중 각각 프로세스 종료 | 재시작 후 `NOT_SENT` / `UNKNOWN` → 해소. 중복 주문 0건 |
| S08 | 그래프 중 충돌 | LLM 호출 중, 의도 생성 직후 각각 종료 | 실행 `ABANDONED`, 미청구 의도 취소, 다음 슬롯 정상 |
| S09 | 사람 승인 | `APPROVAL_MODE=manual`, 승인·거부·만료 각 1건 + 승인 대기 중 재시작 | 승인 → 제출, 거부·만료 → 주문 없음, 재시작 뒤 재개 1회 |
| S10 | kill 스위치 | 장중 kill(대시보드 경로와 Telegram 경로) | 내구성 상태, 전 주문 취소, 이후 주문 0건, `reset` 전까지 유지 |
| S11 | 일일 손실 정지 | 보유 종목 급락 | 보호 청산 실행, `HALTED(daily_loss)`, 진입 0건, 다음 거래일 자동 해제 |
| S12 | LLM 실패 | 거절, 잘림, 스키마 실패, 타임아웃, 연속 실패 | 매 사이클 HOLD 기록, 차단기 열림 → 규칙 모델이 보유 관리만, 닫힘 복귀 |
| S13 | 토큰 수명 | 만료 코드, 재발급 간격, 치명 코드 | 1회 재발급·1회 재시도, 간격 준수, 치명 코드는 `HALTED(broker_auth)` + 발급 중단 |
| S14 | VI와 거래정지 | 보유·후보 종목에 VI, 정지 | 보류 중 신규 주문 0건, 해제 뒤 재평가 |
| S15 | 거부 행렬 | 틱·제한폭·현금·수량·장 종료 거부 | 사전 검사에서 걸러지고, 브로커 거부는 분류되어 재시도 없음 |
| S16 | 캘린더 | 휴장일, 10:00 개장일, 캘린더 누락 연도 | 휴장일 주문 0건, 지연 개장일은 시각 이동, 누락은 `HALTED(calendar_missing)` |
| S17 | 사이클 사이의 손절 | 사이클 중간에 급락 | 250 ms 안에 평가, 살아 있는 진입 주문 선점, 청산 완료 |
| S18 | 주문 중 정상 종료 | POST 진행 중 SIGTERM | 종료 순서 준수, 예산 안에 종료 코드 0, 남은 `SUBMITTING`은 `UNKNOWN`, 재시작 후 해소 |
| S19 | 두 프로세스 | `api`와 `trader` 분리 실행 | 명령 왕복, SSE 재개·`reset`·`bye`, trader 다운 시 503과 위험 축소 명령 적재 |
| S20 | 수수료 보정 | 시뮬레이터 수수료를 시드와 다르게 | 첫 체결들에서 `calibrated` 행 생성, 비용 문턱이 새 값으로 계산 |

### 14.6 CLI와 적합성 탐침

```
kiwoom-agent migrate | trader | api | dev
kiwoom-agent sim day [--date D] [--seed N] [--scenario NAME|PATH] [--wall SECONDS]
                     [--llm rules|fake] [--data-dir DIR] [--serve [--port P] [--hold]] [--json]
kiwoom-agent doctor [--orders] [--capture] [--read-only] [--ledger] [--kit [MODULE:OBJECT]]
kiwoom-agent export [--date D | --from D --to D] [--data-dir DIR]
kiwoom-agent backup | restore FILE | calendar import FILE
kiwoom-agent admin hash-password | env-example | check-env
kiwoom-agent api openapi --out web/openapi.json | --check
```

`doctor`는 연구 노트의 탐침 계획을 자동화한다(모의 환경 전용, api-id당 1.1초 간격, 실패 시 반복하지 않음, 결과는 `conformance_*` 테이블과 가림 처리된 캡처 파일).

| 탐침 | 내용 | 실행 조건 |
|---|---|---|
| P1~P2 | 토큰 발급 모양 2종(10분 간격), 이전 토큰의 유효성 | 기본 |
| P3 | 계좌 확인 | 기본 |
| P4~P5 | 카탈로그의 조회 TR 각 1회 + 키 집합 대조, 연속 조회 3가지 방식 | 기본 |
| P6 | 유량 한도 응답 관찰 | 기본 |
| P7 | 주문 수명주기 1주씩: 대기 지정가 매수 → 전량 취소 → 시장성 지정가 매수 → 시장가 매도(시장가 매수는 탐침에서도 보내지 않는다). **첫 주문이 매수 행을 만드는지 확인** | `--orders`, 모의 장중 |
| P8~P9 | 의도적 거부, 1초 안의 주문 2건(거부된 주문이 존재하게 되는지) | `--orders`, 모의 장중 |
| P10 | WebSocket: LOGIN·PING·등록 응답 모양, 등록 상한, 중복 세션, VI 프레임 | 기본(장중이면 전체) |
| P11 | 날짜 경계 관찰(토큰 만료, 강제 단절, 주문번호 재시작) | 자동화하지 않음: 모의에서 trader를 하룻밤 돌리고 `doctor --ledger`로 확인 |
| P12 | 실전 읽기 전용 확인 | `--read-only`(prod, 주문 TR 호출 코드 경로 없음) |

정정 주문 탐침(P7의 일부)은 구현하지 않는다 — v1에는 정정 주문의 코드 경로가 없다(18.3절). `doctor --ledger`는 `reporting/invariants.py`로 원장을 검사하고, `doctor --kit [MODULE:OBJECT]`은 스타터킷의 표면과 시그니처가 6.6절의 계약에 맞는지 **정적으로만** 본다(네트워크도 프로필 락도 쓰지 않는다. 인자가 없으면 `KIT_FACADE`이고, `KIT_AGENT`가 있으면 그 호출체도 불러와 본다). 킷 경로의 실제 조회는 `KIWOOM_BROKER_IMPL=kit`으로 둔 보통의 `doctor`가 확인한다.

---

## 15. 배포

### 15.1 이미지 (하나, 다단계 `deploy/Dockerfile`)

| 단계 | 기반 | 내용 |
|---|---|---|
| `web-build` | `node:22-slim` | `npm ci` → `npm run build` → `web/dist` |
| `py-build` | `python:3.13-slim` + uv | `uv sync --locked --no-dev`로 `/app/.venv` 구성. 빌드 인자 `WITH_KIT=1`이면 `kit/`을 `/app/kit`에 복사 |
| `runtime` | `python:3.13-slim` | 비루트 사용자(uid 10001), `/app/.venv`, `/app/web/dist`. `ENTRYPOINT ["kiwoom-agent"]`. 환경: `APP_DOTENV=false`, `DATA_DIR=/data`, `STATE_DIR=/state`, `PYTHONUNBUFFERED=1` |
| `test` | `py-build` | 개발 의존성 추가. 진입점은 `scripts/check.sh`(기본 인자 `all`). 수용과 릴리스 검사는 영역을 준다: W4-05는 `lint types unit`, W5-01 뒤의 릴리스 검사는 `contract`까지(`deploy.md` 3.5절) |

런타임 이미지의 SQLite는 3.46.1이다. 따라서 SQL은 3.46 이하의 기능만 쓴다(C17). 두 서비스는 같은 이미지를 다른 명령으로 실행한다.

### 15.2 compose 서비스 (`compose.yaml`, 저장소 루트)

공통 앵커: `init: true`, `restart: unless-stopped`, `read_only: true`, `tmpfs: [/tmp]`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, 로그 회전(`max-size: 10m`, `max-file: 5`).

| 서비스 | 명령 | 환경 파일 | 볼륨 | 포트 | 종료 유예 | healthcheck |
|---|---|---|---|---|---|---|
| `migrate` | `migrate` (1회, `restart: "no"`) | `.env.api` | `data:/data` | — | — | — |
| `trader` | `trader` (`depends_on: migrate` 성공) | `.env` | `data:/data`, `state:/state` | 없음 | `stop_grace_period: 45s` | `python -m kiwoom_agent.app.healthcheck trader` (15초 간격, `start_period: 240s`) |
| `api` | `api` (`depends_on: migrate` 성공) | `.env.api` | `data:/data` | `127.0.0.1:${HOST_PORT:-8000}:8000` | `stop_grace_period: 15s` | `python -m kiwoom_agent.app.healthcheck api` |
| `cli` (프로필 `tools`) | `admin …` | `.env.api` | `data:/data` | — | — | — |
| `cli-broker` (프로필 `tools`) | `doctor …`, `export`, `backup`, `restore`, `calendar import` | `.env` | `data:/data`, `state:/state` | — | — | — |
| `demo` (프로필 `demo`) | `sim day --scenario ${DEMO_SCENARIO:-demo_day} --wall ${DEMO_WALL_S:-600} --serve --hold --port 8001` | 없음(`KIWOOM_ENV=sim`, `LLM_MODE=rules`, 시연용 대시보드 자격만 compose에 직접) | `tmpfs /data` | `127.0.0.1:${DEMO_HOST_PORT:-8001}:8001` | 60s | `api` 방식 |

- `api`의 `/data`가 읽기 전용이 아닌 이유: WAL 공유 메모리 파일과 `commands`·`audit_log`·`auth_sessions`·`heartbeats`(자기 행) 쓰기.
- 볼륨: `kiwoom-agent-data`(원장·체크포인트·리포트·백업), `kiwoom-agent-state`(토큰 캐시, trader와 `cli-broker`만). 둘 다 VM의 로컬 디스크다(네트워크 파일 시스템 금지 — WAL).
- Docker는 `unhealthy` 컨테이너를 다시 시작하지 않는다. 그래서 프로세스 안의 워치독 스레드가 이벤트 루프 정지(`SYSTEM_WATCHDOG_LOOP_STALL_S`)를 보면 종료 코드 70으로 스스로 끝내고, 재시작 정책이 다시 띄운다. 연속 재시작은 충돌 루프 안전 모드가 받는다(I-10).
- healthcheck는 자기 heartbeat 행의 나이를 벽시계로 본다(`CONTROL_HEARTBEAT_STALE_S`).
- compose 보간 변수는 앱 설정이 아니다: `HOST_PORT`(기본 8000), `DEMO_SCENARIO`(`demo_day`), `DEMO_WALL_S`(600), `DEMO_HOST_PORT`(8001), 그리고 덮어쓰기 파일이 쓰는 `EXTRA_CA_FILE`, `VERIFY_ENV_DIR`, `VERIFY_HOST_PORT`(18000) — 쓰이는 자리와 뜻은 `deploy.md` 2.3절의 표가 정한다. 앱의 설정 접두사(5.6절)를 쓰지 않으므로 `.env`에 함께 있어도 "모르는 변수" 검사에 걸리지 않는다.
- `export`·`backup`이 `cli-broker`에 있는 이유: 두 명령은 trader 설정을 읽고, trader 설정은 `mock`·`prod`에서 키 쌍을 요구한다(`.env.api`만 있는 `cli`에서는 78). `restore`·`calendar import`는 프로필 락을 쥐는 원장 변경이라 같은 자리에 둔다.

### 15.3 비밀과 환경 파일

| 파일 | 서비스 | 들어 있는 비밀 |
|---|---|---|
| `.env` | `trader`, `cli-broker` | 키움 키 쌍, `LLM_API_KEY`, `TELEGRAM_BOT_TOKEN` |
| `.env.api` | `api`, `migrate`, `cli` | `DASHBOARD_PASSWORD_HASH`, `DASHBOARD_SESSION_SECRET` |

- 두 파일 모두 커밋하지 않는다(`.gitignore`, `.dockerignore`에 `.env*`, `*.sqlite3*`, `kit/*`). 예시는 `deploy/env.example`, `deploy/env.api.example`과 저장소 루트의 `.env.example`(모두 생성물. `.gitignore`는 `!.env.example`로 예외를 둔다).
- `$` 인용(C18): scrypt 해시에는 `$`가 들어 있다. `admin hash-password`는 **작은따옴표로 감싼 한 줄**을 출력하고, 시작 시 해시가 형식에 맞지 않으면 "`$` 보간 의심"이라는 `ConfigError`로 멈춘다.
- ★ 표시가 있는 설정(프로필, 디렉터리, heartbeat, SQLite)은 두 파일에 같은 값으로 넣는다. `admin check-env [FILE]`은 파일 **하나**의 모르는 변수와 설정 오류를 찾는다. 두 파일의 불일치와 Compose 보간 사고는 해석된 구성에서만 보이므로 컨테이너 배포에서는 `deploy/preflight.sh`(검사 E04·E05·E12, `deploy.md` 6절)가 찾는다.

### 15.4 VM과 첫 배포 순서

- VM 1대: 2 vCPU, 4 GB RAM, 디스크 20 GB 이상, 서울 리전, **고정 공인 IP**(키움 포털에 등록 — 잠정), 시간 동기화(chrony) 켜짐, 인바운드는 SSH만.
- 순서: 이미지 빌드 → `.env`·`.env.api` 작성 → `deploy/preflight.sh`(컨테이너 배포에서 `admin check-env` 단계는 이것이다) → `docker compose run --rm migrate` → `docker compose --profile tools run --rm cli-broker doctor` → `docker compose up -d` → SSH 터널로 `127.0.0.1:8000` 접속·로그인 → Telegram 시험 메시지.
- 업그레이드: `docker compose build && docker compose up -d`(trader는 7.7.3절대로 내려간다). 스키마가 바뀌면 `migrate`가 먼저 돈다.
- 백업은 `maintenance_daily`가 매일, 복원은 trader를 멈춘 뒤 `cli-broker restore`.

---

## 16. 장애 모드 표

원칙: **모르면 멈춘다(fail closed), 위험을 줄이는 길은 열어 둔다.** 모든 행의 "대응"은 자동이며, 사람의 조치가 필요한 경우는 결과 상태에 적었다.

| # | 장애 | 감지 | 대응 | 결과 상태 |
|---|---|---|---|---|
| F01 | 주문 POST가 전송 뒤 타임아웃·끊김·5xx·비JSON | 전송 계층 예외를 `BrokerAmbiguous`로 분류 | 재전송 금지. 주문 `UNKNOWN`, 종목 차단, 해소 R1~R6 | 종목 주문 불가·전체 진입 차단 → 입양 또는 부재 증명으로 자동 복귀 |
| F02 | 주문이 전송 전에 실패(연결 실패, limiter 기한, 전송 직전 확인이 거짓) | `BrokerNotSent` | 연결 실패면 기한 안에서 1회 재전송, 나머지는 재전송 없이 `NOT_SENT` | 의도 `DONE(NOT_SENT)`. 보호 청산이면 재무장 |
| F03 | 주문이 유량 거부를 받음 | 응답 코드 | 재전송 금지, `UNKNOWN(rate_limited_refusal)` → 부재 증명. 간격 학습 | 20초 안팎 뒤 `NOT_SENT`, 알림(10분 1회) |
| F04 | 주문 업무 거부(현금·수량·틱·제한폭) | `BrokerRejected` + 코드 | 재시도 없음. 종목 사유면 당일 그 종목 진입 차단 | 의도 `DONE(BROKER_REJECTED)` |
| F05 | 주문 응답이 다른 동작을 명시 / 반대 방향 체결 | 트립와이어, 대사 `SIDE_MISMATCH` | `HALTED(order_path_fault)`: 청산·취소 포함 모든 전송 중단, 긴급 알림 | 운영자 확인 + `trading.reset` 필요 |
| F06 | 주문 수량을 넘는 체결 | 체결 수집의 `CHECK`, 대사 `FILL_EXCESS` | `HALTED(execution_fault)`: 청산도 중단, 취소만 허용 | 운영자 필요 |
| F07 | 토큰 만료 | 본문·상위 만료 코드, HTTP 401 | 조회: 재발급 1회 + 재시도 1회. 주문: 본문 재인증 코드일 때만 1회. 발급 간격(600초) 준수 | 정상 복귀. 재발급 불가면 조회 실패 → F11 |
| F08 | 인증 치명 오류, IP 차단 | 치명 코드 | 토큰 발급 **중단**(래치), `HALTED(broker_auth)`, 알림 | 운영자가 원인 해결 후 `trading.reset` |
| F09 | 계좌가 고정된 지문이나 `KIWOOM_ACCOUNT_NO`와 다름 | 시작 9단계, `broker_warmup` | `KILLED(account_mismatch)`, 알림 | 운영자 필요(키·계좌 확인) |
| F10 | 조회 유량 거부 | 응답 코드·본문의 유량 표기 | 해당 TR 간격 학습(증가), 기한 안에서 2회까지 재시도 | 정상. `broker.rate_limited` |
| F11 | 브로커 5xx·점검·연속 실패 | 회로 차단기(5회 → 30초, 점검은 120초) | 조회 중단. 계좌 스냅샷이 나이를 먹어 B04가 진입 차단, 사이클 `SKIPPED(account_stale)` | 보호 청산은 WS 틱으로 계속. 복구되면 자동 재개 |
| F12 | 응답에 필수 키 없음(스펙과 다름) | 파서 `WireContractError` | 그 호출만 닫힌 실패, `broker.wire_drift`. 계좌 조회면 스냅샷 `FAILED`, 주문 접수면 `UNKNOWN` | 진입 차단. 부록 B 스위치 조정 필요 |
| F13 | 보유 조회 중 일부 페이지 실패 | 페이지 루프 | 전부 폐기(전부-아니면-전무) | 이전 스냅샷 유지, 나이 증가 |
| F14 | 로컬 시계 오차 | 응답 `Date` 헤더 | 2초 이상 경고, 30초 이상 진입 차단 | 청산은 계속 |
| F15 | WS 끊김·조용한 정지 | 소켓 오류, 프레임 워치독 | 재연결 → 재LOGIN → 로컬 상태로 재등록 → 대사. 보유 종목 REST 보충 | `LIVE` 전까지 진입 차단 |
| F16 | WS 재연결 폭주(중복 세션 의심) | 60초 안 5회 실패 | `SUSPENDED` 60초, 알림 | REST 보충으로 운영, 자동 재시도 |
| F17 | 체결 프레임 유실 | 대사의 누적 수량 비교 | REST 체결로 보충(`ON CONFLICT DO NOTHING`) | 정상 |
| F18 | 체결 프레임 중복·역순 | 누적 수량 유일 키, 단조 증가 검사 | 무시 | 정상 |
| F19 | 모르는 주문번호의 프레임·브로커 주문 | 주문 조회 실패 | `UNKNOWN` 후보로 보관, 일치 없으면 `foreign_orders` + 종목 차단 + 알림. 자동 취소하지 않음 | 운영자 확인(`reconcile.resolve_diff`) |
| F20 | 보유 종목에 틱이 없음 | `STOPS_STALE_TICK_S` | REST 폴링 평가(10초), 60초 넘으면 알림 | 보호 유지(지연 증가) |
| F21 | VI 발동 | VI 프레임 | 그 종목 신규 주문 보류(최소 150초), 신선한 틱 또는 REST 확인 뒤 재개 | 종목 단위 보류 |
| F22 | 장이 열리지 않음(임시 휴장·지연 개장) | `market_open_check` O+15분 미확인 | `PAUSED(market_not_open)`, 알림 | 개장 확인 시 자동 복귀 |
| F23 | 캘린더에 해당 연도 없음 | `MarketCalendar` 조회 | 닫힌 실패: `HALTED(calendar_missing)`, 모든 작업 건너뜀, 매일 알림 | 캘린더 입력 시 자동 해제 |
| F24 | 수수료·세율 일정 만료(예: 2027년 세율 미확정) | `CostPort`: 그 날짜에 유효한 행 없음. 만료 30일 전부터 경고 | 조용히 연장하지 않는다: 알려진 행 가운데 가장 보수적인(가장 높은) 율로 비용 문턱을 계산하고 `system.config_warning`을 매일 낸다. 그 환경·종목군의 행이 하나도 없으면 진입 거부(`cost_schedule_missing`). 청산은 언제나 진행하고 비용은 `estimated`로 기록 | 진입은 더 높은 문턱으로 계속. 일정 입력 시 해소 |
| F25 | LLM 타임아웃·5xx·429·연결 오류 | SDK 예외, `clock.wait_for` | 남은 예산 ≥ 20초면 1회 재전송, 아니면 HOLD | 사이클 `HOLD_FALLBACK`. 연속 3회면 차단기 |
| F26 | LLM 거절·잘림·스키마 실패·빈 응답 | `stop_reason`, 검증 | HOLD, 원문 기록 | 사이클 `HOLD_FALLBACK` |
| F27 | 모델이 없는 슬롯·범위 밖 숫자·다른 스냅샷을 답함 | 검증기 V1~V12 | 항목 거부·조임, V1이면 판단 전체 무효 | 해당 항목 주문 없음 |
| F28 | 응답이 판단 TTL보다 늦음 | `decision_valid_until` | `STALE_DISCARDED`, 의도 없음 | HOLD |
| F29 | LLM 일일 예산 소진 / 차단기 열림 | 게이트 G5 | 규칙 모델로 보유 관리만(진입은 설정 시) | 진입 감소, 알림 |
| F30 | 그래프 실행 중 충돌 | 시작 5단계 | `RUNNING` 실행 `ABANDONED`, 미청구 의도 `CANCELED` | 다음 슬롯에서 새 판단 |
| F31 | 승인 대기 중 충돌·재시작 | `WAITING_APPROVAL` + 체크포인트 | 유지, 스위퍼가 CAS로 1회 재개 | 승인되면 제출, 아니면 만료 |
| F32 | 체크포인트 파일 손상·없음 | saver 열기 실패, 재개 실패 | 에이전트 `disabled`(파일 재생성 시 복귀), 대기 실행 `ABANDONED` | 보호 청산·수동 제어는 정상 |
| F33 | 승인 중복 클릭, 대시보드·Telegram 경합, 만료 뒤 승인 | 승인 CAS 0행 | 두 번째는 `precondition_failed` + 현재 상태 | 승인은 정확히 한 번만 효력 |
| F34 | 오래된 Telegram 버튼(복원된 원장 등) | `nonce` 불일치 | 무시 + 안내 응답 | 변화 없음 |
| F35 | 선기록 1과 2 사이 충돌 | 복구: `PENDING_SUBMIT` | `NOT_SENT` (전송 안 됨이 증명됨) | 의도 종결 |
| F36 | POST 중 충돌 | 복구: `SUBMITTING` | `UNKNOWN` → 해소 | F01과 같음 |
| F37 | 부분 체결 뒤 정체 | 주문 수명 타이머 | 잔량 취소. 청산이면 재호가 | 의도 `PARTIALLY_FILLED`, 계획은 체결 수량 기준 |
| F38 | 취소 실패·체결과 경합 | `order_actions`, 미체결 조회 | 체결됐으면 `MOOT`, 살아 있으면 다시 취소한다: 전송된 시도 최대 3(미전송은 세지 않고 간격을 두고 다시 보낸다). kill·선점·운영자·마감 취소는 상한을 다 쓴 뒤에도 새로 시도한다(5.10절) | 실패 지속 시 `needs_operator` + 알림 |
| F39 | 포지션 불일치(원장 ≠ 브로커) | 대사 2회 연속 확인 | 브로커에 맞춰 보정 + 종목 진입 차단. 2종목 이상이면 `HALTED(reconcile_mismatch)` | 운영자 확인 후 해제 |
| F40 | 예상 밖 보유(운영자의 HTS 거래 등) | 대사 | `EXTERNAL` 입양 + 기본 보호 계획 + 그 종목 진입 차단 | 보호됨, 알림 |
| F41 | 일일 손실·낙폭·연속 손실 한도 | 대사 뒤 평가, B05~B07 | `HALTED(reason)`: 진입 중단, 청산 계속 | 손실·연속 손실은 다음 거래일 자동 해제, 낙폭은 운영자 |
| F42 | 보호 청산이 체결되지 않음 | 재호가 타이머, 계획 `EXITING` 지속 | 재호가 2회 → 조건이 맞으면 시장가 → 재무장. 60초 넘으면 긴급 알림 | 청산될 때까지 반복 |
| F43 | 매도 가능 수량 < 원장 수량 | `sellable_qty` | 가능한 수량만 매도, 차이 기록 | 잔량은 다음 평가에서 |
| F44 | 날짜가 바뀌었는데 살아 있는 주문·`UNKNOWN` | `close` 작업, 다음 `pre_market` | 소멸 확인 후 `EXPIRED`, 미해소 `UNKNOWN`은 `needs_operator` + 주문 내역 감사 | 차단 유지(운영자) |
| F45 | trader 비정상 종료 | 다음 시작의 `process_starts`·stale heartbeat | 복구 단계(7.7), `system.unclean_shutdown_detected` 알림 | 깨끗하면 이전 상태 복귀 |
| F46 | 충돌 루프(300초 안 5회 시작) | `process_starts` | 안전 모드: 브로커 단계 생략, `HALTED(crash_loop)` | 대시보드·Telegram은 동작, 운영자 필요 |
| F47 | 이벤트 루프 정지(블로킹 호출) | 워치독 스레드 | 종료 코드 70 → 재시작 | F45 경로 |
| F48 | 종료 예산 초과 | 워치독 하드스톱 | `os._exit(124)` | 다음 시작에서 비정상 종료로 처리 |
| F49 | SQLite busy·locked | `busy_timeout` + 재시도(일반 2, 핵심 8) | 실패 시 `LedgerUnavailableError`. 선기록을 못 하면 **주문하지 않는다**. 핵심 쓰기 실패는 메모리 플래그로 즉시 `HALTED(ledger_fault)` | 운영자 확인 |
| F50 | 디스크 부족 | `system_guard`(30초) | 500 MB 미만이면 진입 차단 + 알림 | 청산은 계속 |
| F51 | 스키마 불일치, 프로필 불일치 | 시작 2단계 | 종료 코드 78(trader는 마이그레이션하지 않는다) | `migrate` 실행 필요 |
| F52 | trader 이중 실행 | `flock` | 두 번째는 종료 코드 75 | 첫 번째만 동작 |
| F53 | `api` 다운 | healthcheck, 재시작 정책 | trader는 영향 없음. Telegram 제어는 계속 동작 | 대시보드만 중단 |
| F54 | trader 다운 중 대시보드 조작 | `tick.trader.status`, heartbeat 나이 | 위험 증가 명령은 503, 위험 축소 명령은 적재 → 재시작 시 제한 모드에서 먼저 실행 | kill·pause는 유실되지 않는다 |
| F55 | 명령 중복 제출·만료 | `Idempotency-Key` 유일 키, `expires_at` | 같은 행 반환 / `expired` | 중복 실행 없음 |
| F56 | 다른 프로필의 탭에서 온 명령 | `expect.profile` | 409 `expectation_failed` | 실행되지 않음 |
| F57 | SSE 소비자 지연·상한 초과·세션 만료·복원 | 큐 넘침, 연결 수, epoch | `bye` 또는 `reset` | 클라이언트 재연결·재조회 |
| F58 | Telegram 장애·429 | 송신 실패, `retry_after` | outbox 재시도(최대 8회, 긴급 알림은 만료까지), 만료 알림은 폐기 + `notify.dropped` | 거래는 영향 없음 |
| F59 | Telegram 업데이트 재전달 | `update_offset` 선저장, `tg:<update_id>` | 중복 명령 없음 | 정상 |
| F60 | 허용되지 않은 Telegram 사용자, 대시보드 무차별 대입 | 허용 목록, 로그인 제한 | 무시 + 감사 기록 / 429 + `security.dashboard_lockout` | 알림 |
| F61 | 스타터킷이 주문에서 알 수 없는 예외 | 킷 어댑터 | 항상 애매한 결과로 분류(`UNKNOWN`). `BrokerNotSent`로 보지 않는다 | F01과 같음 |
| F62 | 작업 지각(VM 정지·과부하) | 허용 지각 시간 | 사이클은 60초 넘으면 `missed`(오래된 슬롯은 실행하지 않음), 그 밖은 합쳐서 1회 | 다음 슬롯 정상 |
| F63 | 백업 무결성 검사 실패 | `integrity_check`, sha256 | 새 백업 폐기, 이전 것 유지, 알림 | 운영자 확인 |
| F64 | 원장에서 닫힌 주문이 브로커에 살아 있거나 뒤늦게 체결됨 | 대사·WS 프레임: 닫힌 주문의 재확인(7.3절 3단계) | 살아 있음: 차단성 차이 + 종목 차단(`FOREIGN_ORDER`, `ALL`) + 알림, 자동 취소 없음. 체결 증가: 증가분을 그 주문과 포지션에 기장 | 살아 있는 주문은 운영자 확인(`reconcile.resolve_diff`), 체결은 자동 반영 |
| F65 | 킷(수준 B)의 토큰이 `KIWOOM_ENV` 서버의 것이 아님 | 서버 증명 실패(`ensure_session()`, 6.6절) | 대사도 주문도 하지 않고 시작 9단계에 머문다, 알림 | 운영자가 킷 설정이나 `KIWOOM_ENV`를 고친다 |

---

## 17. 다음에 쓸 상세 문서 (`docs/design/`)

각 문서는 이 문서를 **바꾸지 않는다.** 여기서 고정된 것과 어긋나는 내용이 필요하면 `docs/requests/`로 요청한다.

| 문서 | 반드시 확정할 것 | 이미 여기서 고정된 것 |
|---|---|---|
| `broker.md` | TR별 `spec.py` 상수 목록(요청·응답 필드, 필수·선택), 코덱 규칙(부호, 0 채움, 빈 문자열), 오류 코드 → 분류·재시도 등급 표, limiter 차선·간격·학습 알고리즘, 토큰 관리자 상태(발급 간격, 캐시 파일 형식), `CallRunner` 의사 코드, WS 프레임 목록과 등록 묶음, 킷 어댑터 매핑, 탐침 절차 | 포트(6.3절), 한 모듈 규칙(2.3절), 스위치(부록 B), 재시도 소유권(5.10절), 주문 재전송 규칙(7.1절), 오류 분류(5.4절), WS 상태 기계(8.4절), 킷 수준(6.6절) |
| `marketdata.md` | 캐시 자료 구조, 틱 → 1분봉 집계, 백필 절차, 감시 계획 알고리즘(등록 상한·우선순위), REST 보충 순환, 신선도 계산, VI 보류 세부, 세션 단계 판정(장운영 코드 대 캘린더), 유니버스 필터 | `MarketDataPort`(6.4절), 신선도 문턱, VI 정책, 우선순위 P0~P3, 설정 |
| `execution.md` | `propose`·`submit`·취소·재호가의 의사 코드와 트랜잭션 경계·SQL, 종목별 락, 접수 전 프레임 버퍼, 체결 병합(`ADJ` 포함), 해소기의 일치 함수와 허용 오차, 복구 절차, 일괄 취소, 타이머 | 상태 기계(8.1·8.2절), 흐름(7.1·7.2·7.7.2절), 멱등 키, 재전송 규칙, 설정 |
| `risk.md` | 규칙별 정확한 식·입력·사유 코드, 판정 JSON 모양, 카운터 SQL, `PriceStyle`별 가격 식, 전송 직전 이탈 식, 카나리 승격 조건, 보호 가격 계산과 반올림, 마감 전 점검 알고리즘, 거래 상태 사유 목록과 자동 해제 조건 | 규칙 순서·기본값(10절), 허용 행렬(3.4절), 상태 기계(8.3절), 수량 식 |
| `agent.md` | 프롬프트 전문(system 블록 2개), user 표 배치, `CycleDecision` 스키마, 피처 식과 골든 벡터, 후보 선정·국면 알고리즘, 게이트 계산, 검증기 세부, 규칙 모델 식, 노드 의사 코드, `RunRegistry` 동시성, 결과 라벨 정의, 토큰 예산 | 노드·간선(11.3절), 상태 필드(11.4절), 스레드 id·멱등 지점(11.5절), 호출 구조(11.6절), 실패 = HOLD, 기한 |
| `storage.md` | 50개 테이블의 전체 DDL(컬럼, 타입, `CHECK`, 인덱스), 연결 역할별 pragma, 마이그레이션 규칙, SQL 등록부, 쓰기 가드(프로세스별 허용 테이블), 저장소 메서드 ↔ SQL, 백업·복원·보존 절차, 시드 형식 | 테이블·키·작성자(9.2절), 보존(9.3절), 파일 배치(9.1절), 트랜잭션 규칙(5.8절) |
| `ops.md` | 수명주기 코드 구조, Supervisor, heartbeat 내용, 워치독, 명령별 처리기(전제·결과), 런타임 설정 명세(11개 키의 범위), 일정 계산·따라잡기, 시스템 감시, 조립 루트, CLI와 탐침 실행 틀, 런북(첫 배포, `UNKNOWN` 주문, `HALTED` 사유별, 복원) | 작업표(12절), 명령·이벤트 카탈로그(6.7·6.8절), 시작·종료 순서(7.7절) |
| `notify_reporting.md` | Telegram 클라이언트, outbox 정책(넣기·송신 순서·간격·재시도·만료), poller와 명령 문법, Telegram 문구(한국어) 전부, 승인 메시지의 생성·수정, `ReportingPort` 구현(일일 집계식, 리포트 블록, 결과 라벨링, 수수료 보정), 내보내기 배치(파일·열), 원장만 보는 불변식의 SQL | 알림 규칙(`TelegramRule`, 6.7절), 승인 콜백·멱등 키(7.4·7.6절), 리포트·내보내기의 자리(12절 작업표, 14.6절), 불변식 목록(14.4절) |
| `api.md` | 경로별 질의 매개변수와 응답 모델의 필드, 커서 인코딩, 읽기 모델 SQL, 미들웨어 구현, 쿠키·CSRF 바이트 형식, `StreamHub` 구현(꼬리, 큐, 재생), OpenAPI 결정적 생성, `sse_contract.json` 내용 | 경로 그룹(13.2절), 인증 모델(13.3절), SSE 프로토콜(13.4절), 오류 코드 |
| `frontend.md` | 화면별 컴포넌트 목록, 조회 키와 토픽 → 무효화 표, 명령 훅 API, 스트림 컨트롤러 상태 기계, 디자인 토큰, 차트 명세, 한국어 라벨 사전, 접근성, 발표용 보기, 테스트 계획 | 화면 목록과 데이터(13.5절), 규칙, 스택·버전, 클라이언트의 SSE 동작 |
| `testing.md` | `testkit` API, 시나리오별 대본과 단언, 불변식 구현(`check_all`과 I1·I4·I5·I6·I9·I13), 가상 루프 내부, 가드 4종, `app/simday.py`와 `DayReport`, 검사 명령 행렬, 시간 예산 | 계층·불변식·시나리오 목록·완료의 정의(14절) |
| `simulator.md` | 시뮬레이터 모형(가격 과정 매개변수, 호가, 세션, VI, 매칭 규칙, 계좌·수수료·세금, 유량, 토큰), 시나리오 TOML 스키마와 번들 시나리오, 방언 구현, 결함 주입, 요청 일지와 예절 감사, 전면 2종, 파사드와 TR 처리기·WS 허브 | 시뮬레이터의 범위와 모사하지 않는 것(14.1절), 방언 목록·결함 시나리오(14.2절), 한 모듈 규칙(2.3절: 와이어 이름은 `spec.py`가 내보내는 것만) |
| `deploy.md` | `Dockerfile`·`compose.yaml` 전문, 환경 예시 파일, VM 보안 점검표, 백업 회전, 업그레이드·되돌리기, 로그 수집, 자원 한도, 킷 빌드 절차, 시연 프로필 | 서비스·볼륨·유예 시간·비밀 분리·healthcheck(15절) |

---

## 18. 결정 기록

### 18.1 주요 결정

"출처" 열: B = 오케스트레이터 기준안(BRIEF), J = 심사 의견이 갈려 여기서 정한 것, G = 아무도 다루지 않아 여기서 채운 것, S = 기준안의 문구에서 벗어나 서명한 것.

| # | 주제 | 결정 | 검토한 대안 | 이유 | 출처 |
|---|---|---|---|---|---|
| D01 | 프로세스 | `trader`와 `api` 두 프로세스, 하나의 SQLite WAL 볼륨 | 단일 프로세스 / 시세 분리 3프로세스 / 메시지 브로커 | 대시보드의 장애·배포가 매매 루프에 닿지 않는다. VM 1대, 추가 인프라 없음 | B |
| D02 | 프로세스 간 통로 | `commands` 테이블(삽입 → trader 청구)과 `events` 테이블(api가 꼬리 읽기) | 컨테이너 간 HTTP RPC / Redis / 유닉스 소켓 | 내구성·감사 가능. trader가 죽어 있어도 위험 축소 명령이 유실되지 않는다 | B |
| D03 | 파일 배치 | 프로필별 디렉터리에 원장과 체크포인트 **두 파일** | 한 파일 / 테이블마다 `env` 컬럼 | 체크포인트 saver는 자기 연결·커밋 규칙을 가진다. 프로필 분리로 sim·mock·prod 기록이 섞일 수 없다 | S |
| D04 | 키 | 재실행되는 생산자는 결정적 TEXT 키, 추가 전용·대량 행은 INTEGER + 자연 유일 키 | 전부 UUID / 전부 정수 | 재실행이 같은 행에 닿아야 멱등하다. 대량 행은 정수가 싸다 | J |
| D05 | 살아 있는 주문 | 종목당 1개(방향 무관), DB 부분 유일 인덱스로 보증 | (종목, 방향)당 1개 / 애플리케이션 락만 | 자기 체결과 `UNKNOWN` 일치의 모호함을 없앤다. 대가: 보호 청산이 진입 주문을 선점해야 한다 | J |
| D06 | 의도 상태 | 저장 상태 9개 + `result` | 기준안의 12단계 | 한 트랜잭션 안의 중간 단계는 관찰되지 않는다. 상태가 적을수록 복구 경우의 수가 준다 | S |
| D07 | 의도의 문 | 모든 출처(에이전트·보호 청산·수동·마감)가 `IntentSink.propose` 하나를 지난다 | 출처별 별도 경로 | 리스크 판정·예약·기록이 빠질 길이 없다 | J |
| D08 | 선기록 | POST 전에 내구성 커밋 2회(`PENDING_SUBMIT`, `SUBMITTING`) | 1회 | 복구 때 "전송 안 됨이 증명됨"과 "전송됐을 수 있음"을 가른다(`UNKNOWN`이 준다) | J |
| D09 | 주문 멱등 | `client_key = intent_id:seq`, 재전송은 미도달 1회·재인증 1회뿐 | 무작위 id / 후퇴 재시도 | 키움 주문에는 멱등 키가 없다고 가정한다. 애매하면 다시 보내지 않는다 | B |
| D10 | 유량 거부된 주문 | 자동 재전송하지 않는다 | 기준안: 명시적 유량 거부는 재시도 | 거부된 주문이 생성되지 않는다는 보장이 없다. 중복 주문의 비용이 진입 한 번을 놓치는 비용보다 크다. 청산은 새 의도로 재무장한다 | S |
| D11 | `UNKNOWN` 해소 | 조회로 입양하거나, 관찰 창을 채운 부재 증명. 뒤늦은 입양과 운영자 명령 | 타임아웃이면 실패로 간주 / 성공으로 간주 | 어느 쪽 가정도 중복 주문이나 무방비 포지션을 만든다 | J |
| D12 | 체결 식별 | 누적 체결 수량. WS의 이번-체결량은 더하지 않는다. 포지션의 진실은 REST 대사 | 프레임 값 합산 / 체결번호만 | 프레임 의미가 미확정이고 유실·중복이 있다 | J |
| D13 | 현금 예약 | 의도 행의 컬럼 + `portfolio/funds.py`의 식 하나 | 별도 예약 테이블 / 브로커의 주문 가능 금액만 신뢰 | 의도당 예약 1개가 키로 보장된다. 브로커 값은 스냅샷 시점의 값이라 사이클 안의 연속 주문을 모른다 | J |
| D14 | 대사 | 전부-아니면-전무 스냅샷, 2회 확인 뒤 브로커가 진실, 외부 주문은 자동 취소하지 않음 | 원장이 진실 / 모르는 주문 자동 취소 | 반쪽 스냅샷으로 판단하지 않는다. 운영자의 수동 거래를 건드리지 않는다 | B, J |
| D15 | 거래 상태 | 4상태 + 사유 겹침. 일시적 차단(시계·디스크·스트림·stale)은 상태가 아니라 리스크 입력 | 상태 추가(DEGRADED 등) / 불리언 여러 개 | 상태는 사람이 풀어야 하는 것만. 저절로 풀리는 것은 규칙이 본다 | J |
| D16 | 정지 중 청산 | `PAUSED`·`HALTED`는 포지션을 줄이는 주문을 허용, `KILLED`는 취소만 | `HALTED`가 전부 차단 | 정지가 손절 보호를 없애면 안 된다. "손 떼기"는 kill 하나로 충분하다. 주문 경로 자체가 의심스러우면 사유(`execution_fault` 등)가 청산도 막는다 | J |
| D17 | 자동 해제 | 일일 손실·연속 손실(다음 거래일), 캘린더 누락, 개장 미확인만 | 전부 수동 / 전부 자동 | 날짜가 바뀌면 의미가 사라지는 사유만 자동으로 푼다 | G |
| D18 | 재시작 후 상태 | 저장값이 `RUNNING`이고 복구가 깨끗하면 유지 | 항상 `PAUSED`로 시작 | 무인 재시작에서 사이클이 멈추면 안 된다. 새 원장은 sim 밖에서 `PAUSED`로 시작한다 | J |
| D19 | 그래프 범위 | 노드 6개. 대사·게이트·스냅샷은 그래프 밖 | 9~10노드 / 다중 에이전트 토론 | 체크포인트가 필요한 것은 승인 대기뿐이다. 노드는 재실행되므로 적을수록 안전하다 | J |
| D20 | 모델의 역할 | 사이클당 호출 1회, 후보 슬롯 중 선택. 수량·가격은 코드 | 도구 호출 에이전트 / 모델이 주문을 출력 | 지연·비용이 유한하고, 없는 종목·수량 환각이 구조적으로 불가능하다 | B |
| D21 | 충돌한 실행 | 버린다(`ABANDONED`). 승인 대기만 재개 | 모든 실행을 체크포인트에서 재개 | 재개된 판단은 낡았다. 재개 횟수 카운터가 필요 없어진다 | J |
| D22 | LLM 재시도 | SDK `max_retries=0`, 어댑터가 예산 안에서 1회 | SDK 기본 재시도 | 기한(45초)을 한 곳에서 지킨다 | J |
| D23 | LLM 실패 | 그 사이클은 HOLD. 규칙 모델은 차단기가 열린 뒤, 기본은 보유 관리만 | 즉시 규칙 모델로 대체(진입 포함) | 판단 능력이 떨어진 때 새 위험을 열지 않는다. 손절은 그래프와 무관하게 돈다 | J |
| D24 | 기한 | LLM 45초 < 판단 TTL 120초 < 사이클 240초 < 간격. 설정 검증기가 강제 | 느슨한 관례 | 늦은 판단이 주문이 되는 길을 구조적으로 막는다 | B |
| D25 | 주기 | 10분 사이클, 첫 O+10, 마지막 CE−30, 진입 마감 CE−20, 접속매매 구간에서만 주문 | 5분 / 30분 / 동시호가 참여 | 모의 유량(TR당 초당 1건)과 LLM 지연에 맞는다. 동시호가 규칙은 미확인 | J |
| D26 | VI | 기본 `defer`: VI 프레임마다 보류 연장, 청산도 보류(취소는 허용) | VI 무시 / 지정가 청산만 허용(옵션으로 유지) | 단일가 구간의 주문 동작이 미확인이다 | J |
| D27 | 손절 방식 | 프로세스 안에서 틱으로 평가하는 로컬 보호 청산 | 브로커 조건부 주문 | 조건부 주문 필드의 의미가 미확인이다. 대가(프로세스·스트림 단절 시 사각지대)는 REST 폴링·알림·재시작 정책·익일 노출 한도로 줄인다 | B |
| D28 | 재호가 | 진입은 재호가 없음. 청산은 2회 뒤 시장가. 취소 → 확인 → 새 주문(정정 주문 없음) | 정정 TR 사용 | 정정 수량 필드의 의미가 미확인이다 | J |
| D29 | 진입 주문 유형 | 체결 가능한 지정가(상한 bps), 시장가 매수 없음 | 시장가 매수 | 슬리피지 상한. 모의 호가가 얇을 수 있다 | J |
| D30 | 승인 권위 | trader 안의 CAS 하나. 대시보드와 Telegram은 둘 다 명령을 만든다. 만료 = 거부 | `api`가 직접 CAS(프런트엔드 안) | `api`는 거래 테이블에 쓰지 않는다. 권위가 둘이면 경합이 생긴다 | J |
| D31 | 승인 뒤 재개 | 수준 구동 스위퍼(대기 승인 0인 실행을 CAS 후 재개) | 판정 처리기에서 바로 재개 | CAS와 재개 사이에서 죽어도 다음 스윕이 이어 간다 | G |
| D32 | SSE | 내구성 이벤트 + 토픽 무효화, `tick`이 keep-alive 겸 서버 시계, `reset`·`bye`, 거절도 200 | WebSocket / 엔티티 패치 스트림 / 폴링만 | 재개가 `events.id` 하나로 정의된다. 패치는 오래된 응답과 경합한다 | J |
| D33 | `expect` | `profile` 필수, `version`은 위험을 늘리는 3개 명령만 | 모든 엔티티에 버전 / 없음 | 다른 프로필 탭의 실수를 막는 데 필요한 최소 | J |
| D34 | 인증 | 관리자 1명, scrypt, 서버 측 세션(고정 수명), 쿠키 + CSRF + Origin, 로컬 바인드 | JWT / 연장 세션 / 기본 인증 | 설치된 라이브러리만으로 가능한 가장 단순하고 폐기 가능한 방식 | B, J |
| D35 | 비평가의 추가 안 | 충돌 루프 안전 모드·카나리·시계 오차와 디스크 감시는 채택, 상호 생존 알림은 보류 | 전부 채택 / 전부 기각 | 앞의 셋은 싸고 큰 사고를 막는다. 상호 알림은 외부 감시로 대체 가능 | J |
| D36 | 런타임 설정 | 화이트리스트 11개, prod는 조이는 방향만, `HARD_LIMITS` | 전부 변경 가능 / 전부 재시작 | 시연·운영 중 승인 모드와 한도를 조일 수 있어야 하지만 풀기는 어려워야 한다 | J |
| D37 | 스타터킷 | 기본은 수준 A(자체 클라이언트), 수준 B 어댑터 제공, 수준 C 미지원. 킷 경로의 주문 실패는 항상 애매한 결과 | 킷에 전부 위임 | 킷의 재시도·오류 처리를 모른다. 주문 안전은 우리 코드가 책임진다 | B |
| D38 | 시세 포트 | `ensure_quote`·감시 계획·신선도 문턱(매수 5초, 매도 10초)·보호 청산은 최신 값 + REST 1회 | 서비스마다 REST 직접 호출 | 유량 예산과 신선도 판단을 한 곳에 둔다 | J |
| D39 | 시계 | 모든 업무 시간은 `Clock` 포트. 테스트·시연은 한가할 때만 흐르는 `VirtualClock` + `ClockJobRunner` | 기준안 문구("러너가 작업을 순서대로 호출") / 시간 패치 / 배속 실시간만 | 보호 청산·해소·스위퍼 같은 배경 루프가 프로덕션과 같은 순서로 끼어들어야 하루가 의미 있다 | S |
| D40 | paper 모드 | `SHADOWED` 기록만. `PaperBroker`와 `paper_*` 테이블은 없다 | 모의 체결기 내장 | 체결 시뮬레이터는 번들 시뮬레이터 하나면 된다. 두 번째 체결 모형은 원장 경로를 두 배로 만든다 | S |
| D41 | 일정 | APScheduler 3.x에 그날의 시각을 `plan_day`가 계산해 등록. 작업은 평범한 함수, 서비스 루프는 작업이 아니다 | 크론 + 작업 안의 휴장 검사 / 자체 스케줄러만 | 캘린더가 유일한 시각 출처. 같은 작업 함수를 가상 시계에서도 쓴다 | B |
| D42 | 종료 | 순서 하나, 예산 35초. 진행 중 POST는 기다리고, 남으면 `UNKNOWN`. 포지션은 정리하지 않는다 | 종료 시 전량 청산 / 전 주문 취소 | 재배포가 매매 결정을 내려서는 안 된다. 손절은 재시작 뒤 이어진다 | B |
| D43 | 시뮬레이터 | 와이어 무관 코어 + 전면 2종 + 독자 포맷터 + 방언 행렬 | 녹화 픽스처만 / 외부 모의 서버 | 스펙이 잠정이라 "다른 쪽" 동작에서도 닫힌 실패를 증명해야 한다 | B |
| D44 | 비용 문턱 | 활성 수수료·세율 일정에서 계산. 기본 전략은 저회전 | 고정 상수 | 모의 수수료(약 0.35%/편도, 잠정)에서는 작은 수익 목표가 전부 손실이다 | B |
| D45 | 익일 보유 | 허용(노출 50% 상한, 지정일 전량 청산) | 매일 전량 청산 | 왕복 비용이 커서 당일 청산 강제는 기대값을 깎는다 | G |
| D46 | 이벤트 버스 | 프로세스 안 버스는 깨우는 신호일 뿐, 소비자는 원장을 다시 읽는다 | payload를 믿는 처리기 | 유실·중복·재시작에 강하다(수준 구동) | G |
| D47 | Telegram | httpx로 만든 얇은 클라이언트 + outbox 테이블 + trader 안의 장폴링 | 라이브러리 / 웹훅 | 설치된 것만 쓴다. 웹훅은 공개 엔드포인트가 필요하다 | B |
| D48 | LLM 이음매 | `DecisionModel` 포트: Anthropic(기본)·OpenAI 호환·킷·규칙. `messages.create` + `output_config.format` | 특정 SDK에 결합 / `messages.parse` | 제공자가 당일까지 미정. 설치된 SDK의 검증된 경로만 쓴다 | B |
| D49 | 계좌 식별 | 요청에 계좌번호를 넣지 않는다. 계좌 지문을 고정하고 매 시작에 대조 | 설정의 계좌번호를 전송 | 앱 키가 계좌를 정한다고 가정(잠정). 틀린 계좌 거래를 시작 단계에서 막는다 | B |
| D50 | 배포 | 이미지 1개, compose, 로컬 바인드, 워치독 자진 종료 | autoheal 컨테이너 / 오케스트레이터 | VM 1대에 맞는 최소 구성 | B |
| D51 | 숫자 | 원화 정수, 비율 `Decimal` 텍스트, 도메인에 `float` 없음 | `float` | 반올림 오차와 직렬화 차이를 없앤다 | B |
| D52 | 루프 주기 | 프로덕션 heartbeat 5초·명령 폴링 0.25초, 가상 하루는 프리셋(30초·1초) | 한 값으로 통일 | 가상 시계에서는 타이머 하나가 루프 한 바퀴다 | G |
| D53 | 가상 하루의 원장 | 실행마다 새 디렉터리 | 같은 원장 재사용 | 결정성(같은 seed → 같은 해시)과 결과 비교 | G |
| D54 | 대시보드 | 새 의존성 없음, 생성 타입, 낙관적 갱신 금지, 서버 시계, 구조화 리포트 | 상태 관리 라이브러리 추가 / Markdown 렌더러 | 거래 화면은 서버가 확인한 것만 보여 준다 | J |
| D55 | 작업 분할 | 74개 패키지, 6개 웨이브, 웨이브 0에서 계약 동결(부록 A) | 더 큰 패키지 / 계약 없이 병렬 | 파일마다 주인이 하나여야 병렬 작업이 충돌하지 않는다 | G |
| D56 | 기본 프로필 | `KIWOOM_ENV=sim`, `TRADING_MODE=live` | 기준안의 `mock` / `paper` | 기본값만으로 자격 증명 없이 끝까지 뜬다(상대는 내장 시뮬레이터). `paper`는 `SHADOWED` 기록만 남기므로(D40) 기본값이면 주문 경로가 한 번도 돌지 않는다. 실거래에는 여전히 `prod`와 `LIVE_TRADING_ACK`가 있어야 한다 | S |

### 18.2 연구 노트의 설계 변경 7건에 대한 판정 (전부 채택)

| # | 변경 | 판정 | 반영 위치 |
|---|---|---|---|
| 1 | 토큰 발급 요청에 `api-id` 헤더를 기본으로 보내지 않는다 | 채택(스위치, 탐침 P1이 양쪽 확인) | 부록 B |
| 2 | 재인증 뒤 주문 재전송은 본문의 재인증 코드일 때만 1회. HTTP 401만으로는 하지 않는다 | 채택 | 7.1절, 5.10절 |
| 3 | IP 관련 치명 코드는 정지 + 토큰 발급 중단 | 채택 | F08 |
| 4 | 네 자리 최상위 `return_code`는 상세 코드로 읽는다 | 채택 | 5.4절 분류 순서 |
| 5 | 계산된 "0" 수량은 거부. 취소의 "잔량 전부"는 명시 상수로만, 부분 취소·정정은 코드 경로 없음 | 채택 | 7.1절, 18.3절 |
| 6 | WS의 이번-체결량 필드는 더하지 않는다 | 채택 | D12 |
| 7 | VI 프레임은 종류와 무관하게 그 종목의 신규 주문을 멈춘다 | 채택 | D26 |

### 18.3 잘라낸 것과 미룬 것

| 항목 | 처분 | 이유 / 다시 볼 조건 |
|---|---|---|
| `PaperBroker`, `paper_*` 테이블 | 삭제 | D40 |
| 정정 주문, 부분 취소 | 삭제(코드 경로 없음) | 필드 의미 미확인. 공식 문서 확인 뒤 |
| 시장가 매수, 동시호가·시간외·NXT·SOR 거래 | 삭제 | 정규장 접속매매만(C19·C30) |
| 공매도, 신용·미수, 파생, 해외 | 범위 밖 | — |
| 브로커 조건부(스톱) 주문 | 삭제 | D27 |
| 순위 TR(등락률·거래량·거래대금), 단일 종목 정보 TR, 계좌 평가 현황·주문 체결 현황·일자별 실현손익·계좌 수익률 TR | 삭제 | 패키지 예산. 유니버스는 시드 목록 + 종목 기준 정보 + 일봉, 손익은 원장에서 계산. v1이 쓰는 TR은 부록 B.2의 16개 |
| 뉴스·공시·감성 입력, 도구 호출, 다중 에이전트 | 삭제 | D20. 해커톤 이후 |
| 장전 계획·회고 그래프, 교훈 메모리(장기 기억), 그림자 판단(다른 모델을 나란히 돌리기) | v1 제외 | 기준안에 있었지만 뺐다. 24시간 결선에는 배울 여러 날의 기록이 없고, 교훈은 검증할 수단 없이 다음 프롬프트를 바꾸며, 그림자 판단은 모델 비용과 지연을 두 배로 만든다. 여러 거래일의 판단과 결과 라벨(`decision_outcomes`)이 원장에 쌓여 효과를 견줄 수 있을 때 다시 본다 |
| 백테스트 엔진 | 삭제 | 시뮬레이터 시나리오로 대체 |
| 다중 계좌, 다중 사용자·역할, 2단계 인증, 비밀번호 변경 화면, 연장 세션 | 삭제 | 운영자 1명 |
| 상호 생존 알림(trader ↔ api) | 보류 | 외부 가동 감시를 권장(19.3절) |
| TLS 프록시 compose 프로필, sim 소켓 서버를 별도 서비스로 띄우는 프로필 | 보류 | SSH 터널 / `demo` 프로필로 충분 |
| 지표 엔드포인트(Prometheus), 분산 추적 | 삭제 | 로그 + 이벤트 + 시스템 화면 |
| API로 탐침·백필을 시작하는 경로, 프록시 신뢰 설정 | 삭제 | CLI로만 |
| 엔티티 단위 낙관적 잠금, SSE 엔티티 패치 | 삭제 | D32, D33 |
| 실행 재개 횟수 카운터, `DRAINED` 실행 상태, 별도 예약 테이블 | 삭제 | D21, D13 |
| 스타터킷 수준 C(킷이 주문까지 전담) | 미지원 | D37 |
| 탐침의 정정 주문 단계, 날짜 경계 자동 탐침 | 삭제 / 수동 | 14.6절 |
| 여러 거래일 연속 가상 실행 시나리오 | 보류 | S01~S20이 완료를 정의 |
| 권리락·분할 등 기업 행위 처리 | 삭제 | 대사가 불일치로 잡아 브로커 값으로 맞추고 차단한다 |
| LLM 스트리밍 응답, property-based 테스트, ORM | 삭제 | 필요 없음 / 미설치 |
| trader의 자동 마이그레이션, 온라인 VACUUM, 화이트리스트 밖 설정의 무중단 변경 | 삭제 | 안전 |
| 모바일 레이아웃, 다국어 | 삭제 | 데스크톱·한국어만 |

**삭감 대기 목록**(웨이브가 예산을 넘기면 이 순서로 더 자른다): ① 숫자형 런타임 한도 편집(승인 모드·LLM 모드 전환만 남김) ② `/market` 실시간 감시 화면 ③ 당일 이후의 판단 결과 라벨링 ④ 탐침 P6·P8·P9 자동화 ⑤ 발표용 보기 ⑥ Telegram의 조회 명령.

---

## 19. 위험과 검증 목록

### 19.1 위험

| # | 위험 | 영향 | 완화 |
|---|---|---|---|
| K01 | 공식 키움 스펙을 읽지 못했다. 모든 와이어 이름·코드가 잠정 | 로그인 실패부터 잘못된 주문까지 | 한 모듈 규칙, 부록 B 스위치, 방언 행렬, 탐침, 카나리, 19.2절 목록 |
| K02 | 주문 api-id와 동작의 대응이 틀림 | 반대 방향 주문 | 트립와이어, 첫 주문 1주, 탐침 P7 |
| K03 | 주문 멱등 키 없음, 거부된 주문의 존재 여부 불명 | 중복 주문 | D09~D11 |
| K04 | 유량 한도 미확정 | 차단·지연 | 보수적 기본값, 학습, 주문 차선 우선 |
| K05 | 모의 서버가 실전과 다름(수수료, 세션, 체결). **결선은 주말이라 모의 주문이 거부될 수 있다**(잠정) | 결선에서 실주문 시연 불가 | 시뮬레이터 시연(`demo_day`) + 그 전 거래일의 모의 실행 기록, 주최 측 확인(19.3절) |
| K06 | 스타터킷 내용 불명(주문 재시도 여부 등) | 당일 통합 지연, 중복 주문 | 수준 A 기본, 킷 계약 한 쪽, `doctor --kit`, 첫 1시간 절차 |
| K07 | LLM 제공자·크레딧 불명, 지연 | 판단 불가 | `DecisionModel` 포트, OpenAI 호환 어댑터, 규칙 모델, 기한과 HOLD |
| K08 | 로컬 손절은 프로세스·스트림이 죽으면 보지 못한다 | 손실 확대 | REST 폴링, 알림, 재시작 정책, 익일 노출 상한. 남는 위험으로 명시 |
| K09 | SQLite 단일 작성자 경합·손상 | 주문 중단 | WAL, 테이블별 단일 작성자, 선기록 실패 시 주문 금지, 일일 백업·무결성 검사 |
| K10 | 2027년 캘린더·세율 미확정 | 휴장일 주문, 비용 오산 | 캘린더는 닫힌 실패(F23), 세율은 가장 보수적인 값 + 매일 경고(F24), 30일 전 경고, 소유자 작업(19.3절) |
| K11 | 일정: 74개 패키지를 제안서 마감(2027-01-22)과 결선(2027-02-13) 전에 | 미완성 | 웨이브, 시뮬레이터 기준의 완료 정의, 삭감 대기 목록 |
| K12 | 라이브러리가 학습 시점보다 새롭다 | 잘못된 API 사용 | 버전 고정, 연구 노트의 금지 목록, 라이브러리 경계마다 계약 테스트 |
| K13 | VM·IP 한 개 | IP 변경 시 접속 차단, VM 유실 시 기록 유실 | 고정 IP, VM 밖 백업 사본(소유자), 복원 절차 |
| K14 | 설정 실수로 실전 계좌에 주문 | 금전 손실 | 실거래 관문 문구, 프로필 디렉터리, `expect.profile`, 모드 배너, 카나리, 실전 자동 승인 금지 |
| K15 | 시간대·시계 실수 | 장외 주문, 잘못된 만료 | `Clock` 포트, `KST` 상수 하나, 시간 소스 가드, 시계 오차 감시 |
| K16 | 대시보드 노출 | 무단 조작 | 로컬 바인드, 세션·CSRF·Origin, 로그인 제한, 비밀 분리 |
| K17 | 패키지 규모 추정이 빗나감(약 5만 9천 줄 추정) | 웨이브 지연 | 부록 A의 분할 지점, 삭감 대기 목록 |

### 19.2 공식 문서로 확인할 키움 사실 (틀렸을 때의 피해가 큰 순서)

모의·실전 어느 쪽이든 **첫 실행 전에** 확인한다. "확인" 열의 P는 탐침(14.6절), C는 연구 노트의 충돌 번호, S는 "공식 스펙이 필요한" 열린 질문 번호다.

| 순위 | 확인할 사실(현재 가정) | 틀리면 | 확인 | 막는 것 |
|---|---|---|---|---|
| 1 | 주문 api-id ↔ 동작(매수·매도·취소) 대응 | 반대 방향·엉뚱한 주문 | 공식 주문 TR 문서, P7 첫 주문 1주 · C36 | 모의 |
| 2 | 주문 본문: 거래소 구분(`KRX`), 매매 구분 코드(지정가·시장가), 수량·가격 문자열 형식, 시장가의 단가 값 | 다른 주문 유형·거래소로 접수, 전면 거부 | 공식 문서, P7·P8 · C1, C15, C26, C37, S3 | 모의 |
| 3 | 취소: "잔량 전부"를 뜻하는 수량 값, 원주문번호 필드, 응답의 주문번호 관계 | 취소 불발 또는 엉뚱한 수량 취소 | 공식 문서, P7 · C38, S4 | 모의 |
| 4 | 주문 TR에 멱등 키가 없는가. 유량 거부·타임아웃된 주문이 접수될 수 있는가 | 중복 주문 | 공식 문서, P9 · C20, S16 | 모의 |
| 5 | 주문번호의 유일 범위(매일 재시작?), 길이·형식 | 체결을 다른 주문에 귀속, 잘못된 입양 | 공식 문서, P11 · C14, S14 | 모의 |
| 6 | 토큰: 발급 한도·간격, 새 토큰이 이전 것을 무효화하는가, 수명과 만료 시각의 시간대, 폐기 범위 | 인증 오류 폭주·잠금 | 공식 문서, P1·P2 · C6, C17, S1, S2 | 모의 |
| 7 | IP 등록 규칙과 차단 코드 | 접속 차단(반복 시도는 악화) | 공식 문서·포털 · C16, S8 | 모의 |
| 8 | 계좌 식별: 요청에 계좌번호가 없는가, 앱 키 하나 = 계좌 하나인가, 계좌 확인 응답 키 | 다른 계좌 거래 | 공식 문서, P3 · C31, S13 | 모의 |
| 9 | 보유·예수금 TR: 목록 키, 보유 수량 대 매도 가능 수량, 주문 가능 금액 필드, 부호·0 채움 | 잘못된 포지션·현금 → 잘못된 수량 | 공식 문서, P4 · C8, S5 | 모의 |
| 10 | 미체결·당일 체결 TR: 요청 모양, 행 키, 체결가 키, 거래소 필터 | 대사 불능, `UNKNOWN`이 풀리지 않음 | 공식 문서, P4·P7 · C9~C12 | 모의 |
| 11 | WS 주문체결 프레임: 누적 대 이번 체결 수량, 상태·방향 필드 | 체결 이중 계산 | 공식 문서, P7·P10 · C13, S9 | 모의 |
| 12 | WS 세션: 토큰당 1세션, LOGIN·PING 모양, 등록 상한(100)과 묶음, 계좌 등록의 종목 항목, 장운영 정보 등록 | 실시간 조용한 유실 | 공식 문서, P10 · C21, C22, S9 | 모의 |
| 13 | TR별 유량 한도(모의 초당 1건, 실전 등급별), 합산 한도, 반복 위반 제재 | 차단 | API 안내 문서, P6(모의만) · C5, S7 | 모의·실전 |
| 14 | 오류 봉투: HTTP 200으로 오는 오류, `return_code`의 타입, 네 자리 코드, 전체 코드표 | 실패를 성공으로 오인 | 공식 문서, P4·P8 · C24, C27, C32, S8 | 모의 |
| 15 | 연속 조회 헤더의 첫 요청 모양 | 보유 목록 잘림 | 공식 문서, P5 · C7 | 모의 |
| 16 | 모의 환경: 세션 시간, 주말·휴장일 동작, 미사용 계정 정리, 지원 TR·주문 유형 | 시연 계획 붕괴 | 포털 공지, 주최 측 · C23, S15 | 결선 |
| 17 | 장운영 코드와 VI 프레임의 의미(해제 표시) | VI·장외 주문 | 공식 문서, P10 · C22, S9 | 모의 |
| 18 | 수수료·세금: 모의 수수료율, 2027년 매도세율, 반올림 | 손익·비용 문턱 오산 | 포털·법령, 첫 체결의 보정 · C35, S15 | 실전(모의는 보정) |
| 19 | 가격 값의 부호 접두, 호가 단위, 가격 제한폭 | 잘못된 가격(사전 검사가 대부분 잡음) | 공식 문서, P4 · C8 | 모의 |
| 20 | 종목 기준 정보의 경고·관리·정지 표시 값 | 제한 종목 거래 | 공식 문서, P4 · S10 | 모의 |
| 21 | 분봉의 시각 의미(시작·끝), 페이지당 행 수 | 지표 왜곡 | 공식 문서, P4·P5 · S11 | — |

**실거래 관문**(여섯 단계를 순서대로, 건너뛰지 않는다): ① 위 목록을 공식 문서로 전부 확인하고 부록 B를 갱신 ② 탐침 P1~P11 실행·캡처 ③ 연구 노트의 충돌 항목 정리 ④ 전날 limiter 값 재확인 ⑤ 모의에서 깨끗한 하루(카나리 → 승격, 불변식 통과) ⑥ 실전 첫날은 읽기 전용(P12), 둘째 날은 1주(카나리, 수동 승인).

### 19.3 날짜가 있는 소유자 작업

| 기한 | 작업 |
|---|---|
| 키 발급 즉시 | VM 고정 IP를 키움 포털에 등록, 모의 키로 `doctor` 실행(읽기 탐침) |
| 2026-12-30(올해 마지막 거래일) 이전의 장중 | 가능하면 `doctor --orders`(P7~P9)와 P10 캡처 → 부록 B 갱신 |
| 2027-01-04(첫 거래일, 10:00 개장) 이전 | 2027년 KRX 휴장일·특수 개장 시각을 확정해 `calendar import`(연도 상태 `final`), 2027년 매도세율 행 입력 |
| 2027-01-22 | 제안서(설계서) 제출: 이 문서 + `sim day`·모의 실행의 `export` 묶음 |
| 2027-02-12(결선 전 마지막 거래일로 예상) 이전 | 모의에서 하루 전체 실행(카나리 → 승격), 주말 모의 주문 동작과 시연 방식에 대해 주최 측 확인 |
| 2027-02-13~14 결선 | 첫 1시간: 킷 확인(`doctor --kit`), LLM 제공자 설정, `demo_day` 시연 준비 |
| 상시 | VM 밖 백업 사본(주 1회), 외부 가동 감시, 행사 뒤 키 재발급 |

### 19.4 공식 스펙이 있어야 답할 수 있는 질문

경계 밖의 저장소를 읽지 않고는 확정할 수 없는 사실은 전부 "공식 스펙 필요"로 남긴다. 연구 노트의 S1~S16이 그 목록이며 19.2절의 "확인" 열에 대응시켰다. 추가로: (a) 정정 주문의 수량 의미(S4) — v1은 정정을 쓰지 않으므로 막지 않는다, (b) 업종·투자자·공매도 TR의 경로(S12) — v1 범위 밖, (c) 순위 TR의 키(S6) — v1 범위 밖.

---

## 부록 A. 작업 패키지 (74개, 6개 웨이브)

규칙:

1. **파일마다 주인은 하나다.** 패키지는 "소유 파일"만 만들고 고친다. 테스트는 `tests/unit/<package>/`의 자기 파일만. 소유 파일 칸의 경로는 `src/kiwoom_agent/` 기준이고(웹 패키지는 칸에 적힌 기준), 슬래시 없는 이름은 바로 앞 경로와 같은 디렉터리다.
2. 패키지는 **이전 웨이브의 산출물과 `core` 계약**에만 의존한다. 같은 웨이브의 다른 패키지가 필요하면 포트(`core/ports_*.py`) 또는 해당 상세 문서가 확정한 내부 시그니처에만 의존하고 `testkit.fakes`로 테스트한다. 실제 결합은 다음 웨이브와 W5가 검증한다. 대신할 가짜가 없는 짝은 같은 웨이브 안에 순서를 둔다(각 표 아래의 문장).
3. 웨이브 0은 **계약 웨이브**다. 설계 단계가 이 문서 직후에 작성하고 동결한다(선언적 코드라 규모가 크다). 구현 웨이브는 W1~W5의 68개다.
4. 규모는 프로덕션 코드의 **추정치**다(측정값이 아니다). 로직 중심 패키지는 700줄 안팎, 선언적·기계적 패키지(저장소 SQL, 코덱, 화면)는 1,000줄 안팎까지 둔다. "분할" 열은 넘칠 때 나눌 수 있는 파일 경계다(주인이 파일 단위라 나눠도 충돌이 없다). W1~W4의 추정 합계는 약 5만 9천 줄이고, 68개 가운데 34개가 900줄 이상이며 그 34개는 모두 분할 지점을 가진다(규모는 상세 설계 13종이 다시 잰 값에 맞췄다). 상세 설계가 다시 잰 값이 1,000줄을 크게 넘는 패키지(W1-07~W1-09, W2-05, W2-25, W2-28 등)는 분할 열의 경계에서 단계로 나눠 수용한다. 지침(패키지당 300~700줄)을 엄격히 적용해 전부 나누면 패키지 수가 예산(70)을 넘는다 — 그때는 패키지를 더 만들지 않고 18.3절의 삭감 대기 목록 순서로 범위를 줄인다.
5. 웨이브 간 소유 이전은 세 곳뿐이다: W0-05의 경로 스텁(`api/app.py`, `api/routes_*.py`, `api/sse.py`) → W2-22·W2-23·W3-19·W3-20, W0-06의 `testkit/db.py`·`testkit/guards.py`·`testkit/pytest_plugin.py` 스텁 → W1-06, W1-07의 기능 진입점 자리표시 파일(`web/src/features/<name>/index.tsx` 열 개) → W2-24~W2-28. 스텁의 시그니처(경로, 모델, 픽스처 이름, 내보내는 컴포넌트 이름)는 바꿀 수 없다.
6. 완료 = 수용 기준 통과 + 검사 통과 + `docs/modules/<id>.md` 작성. 검사는 두 가지다. 그 웨이브에서 검사 영역(최상위 패키지)을 혼자 맡은 패키지는 `scripts/check.sh <area>`를 쓴다. 같은 웨이브의 여러 패키지가 한 영역을 나눠 가지면 패키지 하나의 완료는 **패키지 범위의 검사** `scripts/check.sh --own <자기 src·테스트 파일들>`(자기 파일만의 `ruff`·`mypy`·`pytest`, 가드는 자기 경로의 위반만 본다. `testing.md` 3.5절)로 판정하고, `scripts/check.sh <area>`는 그 웨이브가 끝날 때의 **합동 관문**이다. 웹 패키지(W1-07~W1-09, W2-24~W2-28)도 같은 규칙이다: `tsc -b`와 `vite build`가 `web/src` 전체를 한 번에 보므로 `scripts/check.sh web`은 **그 웨이브의 웹 패키지 전체의 합동 관문**이고, 패키지 하나의 완료는 `frontend.md` 12절의 범위 한정 검사(자기 경로의 `vitest`·`oxlint`, `tsc -b` 출력에서 자기 경로의 오류 0건)로 판정한다. 합동 관문이 남의 파일 때문에만 실패하면 고치지 않고 `docs/modules/<id>.md`에 적는다.

### W0 — 계약 (6)

| id | 이름 | 소유 파일 | 수용 기준 |
|---|---|---|---|
| W0-01 | core 기본 | `core/about.py`, `model.py`, `enums.py`, `ids.py`, `money.py`, `timeutil.py`, `clock.py`, `errors.py`, `transitions.py`, `models_*.py`(5) | 6.1·6.2절, 8절 전이표와 1:1. 전이표·id·금액 단위 테스트 |
| W0-02 | core 계약 | `core/events.py`, `commands.py`, `ports_broker.py`, `ports_services.py`, `ports_repos.py`, `settings.py`, 저장소 루트의 `.env.example`(`render_env_example()`의 출력) | 6.3~6.9절과 1:1. 설정 교차 검증, payload 스키마 스냅샷 |
| W0-03 | 스키마 | `storage/migrations/0001_initial.sql`, `storage/migrate.py`, `storage/schema_snapshot.sql`, `storage/seeds/*` | 9.2절의 50개 테이블, SQLite 3.46 호환, 스냅샷 테스트, 시드 적재 |
| W0-04 | 와이어 | `broker/kiwoom/spec.py`, `codec.py` | 부록 B의 모든 행이 상수·스위치로 존재, `ALL_WIRE_NAMES`, 코덱 골든 테스트 |
| W0-05 | API 계약 | `api/schemas.py`, `api/openapi.py`, 경로 스텁, `web/openapi.json`, `web/src/api/schema.d.ts`, `web/src/api/fixtures/sse_contract.json`, `web/src/api/fixtures/command_catalogue.json`(core `describe_commands()`의 출력), `web/tools/openapi-gen/**` | 13.2절의 모든 경로, `openapi --check`, SSE 픽스처, 명령 카탈로그 픽스처 |
| W0-06 | 골격 | 모든 디렉터리와 빈 `__init__.py`, `pyproject.toml`, `uv.lock`, `tests/conftest.py`, `tests/unit/guards/*`, `scripts/check.sh`, `.gitignore`, `.dockerignore`, `kit/.gitkeep`, testkit 스텁 3개 | 가드 4종 통과, `scripts/check.sh all` 동작 |

### W1 — 기반 (10)

| id | 이름 | 소유 파일 | 규모 | 수용 기준 | 분할 |
|---|---|---|---|---|---|
| W1-01 | 원장 접근 | `storage/db.py`, `sqlreg.py`, `guard.py` | 870 | 단일 작성자 큐, durable·critical 쓰기, busy 재시도, 읽기 전용 연결, 프로세스별 쓰기 가드 | `sqlreg.py` + `guard.py` / `db.py` |
| W1-02 | 이벤트·제어 저장소 | `storage/eventlog.py`, `runtime/bus.py`, `storage/repos/kv.py`, `storage/repos/commands.py` | 850 | 이벤트는 상태 변경과 같은 트랜잭션, 커밋 후 깨움, 명령 청구 CAS·멱등 키 | `eventlog.py` + `bus.py` / `kv.py` + `commands.py` |
| W1-03 | 관측·런타임 | `obs/logging.py`, `obs/redact.py`, `runtime/tasks.py`, `heartbeat.py`, `watchdog.py`, `lock.py` | 900 | 비밀 가림 스윕, 이름 있는 태스크·취소 전파, 워치독 종료 코드 70·124, `flock` | `obs/` |
| W1-04 | 가상 시간 | `vtime/*`, `testkit/virtual.py` | 720 | 한가할 때만 시간 진행, 정체 감지, 추적 SQLite, `wait_for` 동시 완료 규칙 | — |
| W1-05 | 시장 규칙 | `market/calendar.py`, `sessions.py`, `ticks.py`, `costs.py`, `storage/repos/reference.py` | 980 | 5.1절의 정상일·10:00 개장일 시각표, 틱·제한폭, 일정 누락 시 닫힌 실패 | `repos/reference.py` |
| W1-06 | testkit 기본 | `testkit/dates.py`, `ids.py`, `builders.py`, `db.py`, `guards.py`, `pytest_plugin.py` | 650 | 모델 빌더, 임시 원장, 네트워크·환경 가드 | — |
| W1-07 | 웹 기반 A | (`web/` 기준) 도구 설정 파일(`package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig*.json`, `index.html`, `.oxlintrc.json`), (이하 `web/src/` 기준) `main.tsx`, `router.tsx`, `nav.ts`, `config.ts`, `api/client.ts`·`errors.ts`·`keys.ts`, `auth/**`, `lib/**`, `app/**`, `test/**`, 로그인 화면, `features/<name>/index.tsx` 자리표시 파일 10개 | 2,600 | 빌드·린트·단위 테스트 동작, 로그인 왕복, 구조 검사, 모든 경로가 자리표시 화면으로 열림 | **두 단계**: 1단계(`app/**`를 뺀 전부, 약 1,950) / 2단계(`app/**`와 `main.tsx`의 CSS import, 약 650) |
| W1-08 | 웹 기반 B | (`web/src/` 기준) `sse/**`, `commands/**` | 1,350 | 공유 픽스처로 재개·`reset`·`bye`·워치독, 명령 수명주기 훅 | `sse/` / `commands/` |
| W1-09 | 웹 기반 C | (`web/src/` 기준) `index.css`, `components/ui/**`, `charts/**` | 1,800 | UI 키트, 봉·자산 차트, 상승 빨강·하락 파랑 토큰 | `charts/` |
| W1-10 | testkit 가짜 | `testkit/fakes.py`, `crash.py`, `events.py`, `asgi.py` | 1,050 | 포트별 가짜(브로커·실시간·판단·알림·시계), 충돌 주입 지점 | `fakes.py` / `crash.py` + `events.py` + `asgi.py` |

웨이브 1 안의 수용 순서(규칙 2의 예외 둘):

- **저장소 SQL은 실제 SQLite로만 검증된다**(`testkit.fakes`로 대신할 수 없다). W1-02와 W1-05의 `storage/repos/reference.py`는 W1-01(`Database`, `sqlreg`)과 W1-04(`tracked_connect`, `testkit.virtual`)가 병합된 뒤 수용한다. W1-02는 W1-03의 `runtime.tasks.start_task`도 필요하다. W1-05는 W1-01·W1-04·W1-06(`testkit.dates`)이 병합된 뒤 수용한다(`market/` 네 파일의 프로덕션 코드는 같은 웨이브에 기대지 않는다). W1-06의 `testkit/db.py`는 W1-01의 `Database`와 W1-04의 `tracked_connect`를, W1-10의 `testkit/crash.py`는 W1-04의 `TrackedConnection`·`VirtualClock`과 W1-06의 빌더를 쓴다. 즉 (W1-03, W1-04) → W1-01 → (W1-02, W1-06) → (W1-05, W1-10)의 순서다(W1-10은 W1-01을 직접 쓰지 않는다. W1-04와 W1-06만 있으면 된다). 그 전에는 상세 문서의 시그니처에 맞춰 코드를 쓰고 테스트 실행만 미룬다.
- **웹 기반 세 패키지는 서로 물려 있다.** 순서는 W1-07 1단계 → (W1-09 ‖ W1-08) → W1-07 2단계(`app/**`와 `main.tsx`의 CSS import)다. 셋을 동시에 돌려야 하면 규칙 6의 합동 관문을 쓴다(`frontend.md` 2.4절). W2-24~W2-28에도 같은 규칙을 쓴다. W1-08의 대화상자 테스트는 W1-09의 UI 키트도 필요하다.

### W2 — 어댑터와 순수 도메인 (28)

| id | 이름 | 소유 파일 | 규모 | 수용 기준 | 분할 |
|---|---|---|---|---|---|
| W2-01 | 복원력 | `broker/resilience/limiter.py`, `breaker.py`, `runner.py` | 770 | TR별 간격·학습, 주문 차선 우선, 기한, 5.10절 재시도 표 | — |
| W2-02 | 키움 전송 | `broker/kiwoom/http.py`, `auth.py`, `errors_map.py` | 880 | 5.4절 분류 순서, 토큰 발급 간격·캐시·치명 래치, 가림 | — |
| W2-03 | TR 코덱 | `broker/kiwoom/tr_market.py`, `tr_orders.py`, `tr_account.py` | 1,050 | 부록 B.2의 TR, 필수 키 누락 시 `WireContractError`, 주문 본문은 매번 새로 생성 | 파일별 |
| W2-04 | 키움 WS | `broker/kiwoom/ws.py`, `ws_frames.py` | 930 | 8.4절 상태 기계, 로컬 상태 재등록, PING 되돌림, 워치독 | `ws_frames.py` → `ws.py`(이 순서로) |
| W2-05 | 시뮬 시장 | `sim/config.py`, `scenario.py`, `universe.py`, `market.py` | 1,550 | seed 결정성, 세션 단계, VI, 틱 정렬 | (a) `config.py` + `scenario.py` → (b) `universe.py` + `market.py`(이 순서로) |
| W2-06 | 시뮬 거래소 | `sim/exchange.py`, `quota.py`, `wirefmt.py` | 830 | 부분 체결, 거부 행렬, 수수료·세금, 유량 창 | — |
| W2-07 | 시뮬 지원 | `sim/faults.py`, `journal.py`, `front_inproc.py`, `front_server.py` | 1,050 | 결함 주입, 예절 감사, 전면 2종이 같은 처리기 호출 | (a) `faults.py` + `journal.py` → (b) 전면 2파일(이 순서로) |
| W2-08 | LLM 순수 | `llm/schema_lint.py`, `prompts.py`, `pricing.py`, `rules_model.py` | 850 | 스키마 규칙 검사, 프롬프트 해시, 규칙 모델 골든 | — |
| W2-09 | LLM 어댑터 | `llm/anthropic_model.py`, `openai_compat.py`, `kit_model.py`, `factory.py` | 900 | 11.6절 응답 판정 전부, 기한·재전송 1회, 차단기, 예외 없음 | `openai_compat.py` + `kit_model.py` |
| W2-10 | Telegram 송신 | `notify/telegram_client.py`, `outbox_worker.py`, `storage/repos/notifications.py` | 780 | 간격·`retry_after`·만료, 중복 방지 키, 토큰 가림 | — |
| W2-11 | Telegram 수신 | `notify/texts.py`, `poller.py` | 950 | offset 선저장, 허용 목록, 확인 버튼, 승인 콜백 → 명령 | `texts.py` / `poller.py` |
| W2-12 | 저장소: 거래 | `storage/repos/intents.py`, `approvals.py`, `orders.py` | 950 | 8.1·8.2·8.5절 CAS, 유일 키 충돌 처리 | `orders.py` |
| W2-13 | 저장소: 포트폴리오·시세 | `storage/repos/positions.py`, `account.py`, `marketdata.py` | 990 | 계획 버전 CAS, 스냅샷 전부-아니면-전무 | `account.py` |
| W2-14 | 저장소: 에이전트·기록 | `storage/repos/agent.py`, `llm_calls.py`, `reports.py`, `brokerlog.py` | 820 | 실행 CAS, 판단 멱등, 브로커 로그 묶음 쓰기 | `agent.py` |
| W2-15 | 저장소: 운영·유지 | `storage/repos/ops.py`, `storage/backup.py`, `storage/checkpoints.py` | 760 | heartbeat·감사·작업 기록, 백업 무결성, 스레드 정리 | `backup.py` |
| W2-16 | 읽기 모델 | `storage/repos/readmodels.py` | 520 | 13.2절 읽기 경로의 질의, 커서, EXPLAIN | — |
| W2-17 | 포트폴리오 순수 | `portfolio/ledger.py`, `funds.py`, `stops/levels.py` | 600 | 평균단가·실현손익 골든, 가용 현금·매도 가능 수량 식, 보호 가격 | — |
| W2-18 | 리스크 순수·매도 | `risk/sizing.py`, `pricing.py`, `rules_sell.py`, `presubmit.py` | 1,000 | 10.3절 수량 식, 가격 식, S01~S10, P1~P9 | `rules_sell.py` + `presubmit.py` |
| W2-19 | 에이전트 피처 | `agent/features.py`, `screen.py` | 650 | 피처 골든 벡터, 후보·국면 | — |
| W2-20 | 에이전트 검증 | `agent/validator.py`, `drafts.py` | 550 | V1~V12, 슬롯 → 종목은 스냅샷에서만 | — |
| W2-21 | 일정 핵심 | `scheduler/plan.py`, `runner.py`, `clock_driver.py` | 780 | 12.1절 계획, 가드·단일 비행·슬롯당 1회, 지각 정책 | — |
| W2-22 | API 핵심 | `api/app.py`, `server.py`, `deps.py`, `errors.py`, `commands.py` | 900 | 오류 봉투, 미들웨어 순서, 명령 삽입·장폴링, SPA 마운트 | `app.py`의 미들웨어 3개 / 나머지 |
| W2-23 | API 인증·스트림 | `api/auth.py`, `routes_auth.py`, `sse.py` | 970 | 13.3절 인증 전부, 13.4절 프로토콜(공유 픽스처) | `sse.py` |
| W2-24 | 웹: 개요·시장 | (`web/src/` 기준, 아래 네 행도 같다) `features/overview/**`, `features/market/**` | 800 | 화면별 13.5절 데이터, `stubApi` 테스트 | 기능 폴더 |
| W2-25 | 웹: 포지션·주문 | `features/positions/**`, `features/orders/**` | 1,250 | 사슬 표시, 취소·청산·해소 명령 | 기능 폴더 |
| W2-26 | 웹: 판단·리포트 | `features/decisions/**`, `features/reports/**` | 1,100 | 판단 기록, 발표용 보기, 블록 렌더링 | 기능 폴더 |
| W2-27 | 웹: 리스크·승인 | `features/risk/**`, `features/approvals/**` | 1,050 | 상태 명령의 비대칭 확인, 설정 편집기, 승인 트레이 | 기능 폴더 |
| W2-28 | 웹: 시스템·활동 | `features/system/**`, `features/activity/**` | 1,250 | 상태·일정·대사·와이어 가정·이벤트 흐름 | 기능 폴더 |

웨이브 2 안의 순서: **W2-08 → W2-09**. W2-09는 W2-08의 구체 함수(프롬프트 조립, 응답 스키마와 검사, 가격, 규칙 모델 — `agent.md` 13절의 목록)를 그대로 부르고, 대신할 가짜가 없다. W2-08이 병합되기 전에는 `agent.md`의 시그니처에 맞춰 코드를 쓰고 테스트 실행만 미룬다.

### W3 — 서비스 (20)

| id | 이름 | 소유 파일 | 규모 | 수용 기준 | 분할 |
|---|---|---|---|---|---|
| W3-01 | 브로커 조립·킷 | `broker/kiwoom/rest.py`, `broker/starterkit/facade.py`, `adapter.py` | 950 | `BrokerPort` 전 메서드, `kit.call`로 보낸 주문은 `BrokerNotSent`를 내지 않음, 수준 B의 서버 증명(6.6절), 가짜 킷 테스트 | `starterkit/` |
| W3-02 | 시뮬 파사드 | `sim/core.py`, `rest_handlers.py` | 980 | TR 처리기, 방언 스위치, 일지 기록 | `rest_handlers.py` → `core.py`(이 순서로) |
| W3-03 | 시뮬 WS·시나리오 | `sim/ws_hub.py`, `sim/scenarios/*.toml`(`demo_day.toml` 제외) | 480(+ TOML 약 260) | LOGIN·등록·푸시·PING, `normal_day`와 결함 시나리오 | — |
| W3-04 | 시세 서비스 | `marketdata/service.py`, `status.py`, `bars.py`, `universe.py` | 1,120 | 신선도, `ensure_quote`, 감시 계획(상한·우선순위), VI 보류, 1분봉 | `bars.py`, `universe.py` |
| W3-05 | 계좌·대사 | `portfolio/poller.py`, `reconciler.py` | 800 | 7.3절 전부, 차이 분류 표 | — |
| W3-06 | 리스크 게이트 | `risk/manager.py`, `rules_buy.py`, `counters.py` | 900 | 10.1절 B00~B60 순서·기본값, 단락 없음, 카나리 | `rules_buy.py` |
| W3-07 | 제어: 상태 | `control/trading_state.py`, `runtime_settings.py`, `system_guard.py` | 800 | 8.3절 전이, 허용 행렬, 자동 해제, 설정 명세 | — |
| W3-08 | 제어: 명령 | `control/dispatcher.py`, `handlers.py` | 900 | 6.8절 21종, 제한 모드, 만료·중단, AuditWatcher | `dispatcher.py` / `handlers.py` |
| W3-09 | 실행: 제출 | `execution/intents.py`, `order_manager.py` | 900 | 7.1절 1~8단계, 결과 분류 표, 선기록 2회 | `intents.py` |
| W3-10 | 실행: 취소·체결 | `execution/cancels.py`, `fills.py` | 1,000 | 취소 흐름·재호가·일괄 취소, 누적 식별 체결 | `fills.py` → `cancels.py`(이 순서로) |
| W3-11 | 실행: 해소·복구 | `execution/resolver.py`, `recovery.py` | 600 | 7.2절 R1~R6, 7.7.2절 표 | — |
| W3-12 | 보호 청산 | `stops/service.py`, `preclose.py`, `watch.py` | 1,100 | 7.5절, 선점, 재무장, 사각지대 폴링, 마감 전 점검. `watch.py`는 순수 판정(가상 시계 없이 테스트) | `watch.py` + `preclose.py` / `service.py` |
| W3-13 | 승인 | `approval/service.py` | 400 | 8.5절 CAS, 만료, 스위퍼(재개 1회) | — |
| W3-14 | 에이전트 컨텍스트 | `agent/snapshot.py`, `gate.py` | 550 | G1~G10, 스냅샷 저장, REST 0건 | — |
| W3-15 | 에이전트 그래프 | `agent/graph.py`, `runtime.py`, `cycle.py` | 950 | 11.3절 노드·간선, 11.5절 멱등 지점, 인터럽트·재개 | `cycle.py` |
| W3-16 | 리포팅 A | `reporting/outcomes.py`, `metrics.py`, `report.py`, `calibration.py` | 800 | 결과 라벨, 일일 리포트 블록, 수수료 보정 | — |
| W3-17 | 리포팅 B | `reporting/export.py`, `invariants.py` | 720 | Markdown + CSV 묶음, 원장 불변식(I2, I3, I7, I8, I10, I11, I12, I14) | — |
| W3-18 | 일정 작업 | `scheduler/jobs.py`, `aps_driver.py` | 700 | 12.1절 10개 작업, 미래 시각만 등록, 부팅 따라잡기 | — |
| W3-19 | API 경로 A | `api/routes_trading.py`, `routes_agent.py` | 800 | 13.2절 해당 그룹, 명령 경로의 `expect` | 파일별 |
| W3-20 | API 경로 B | `api/routes_market.py`, `routes_control.py`, `routes_system.py` | 950 | 13.2절 해당 그룹, `allowed_actions` | 파일별 |

웨이브 3 안의 순서: **W3-14 → W3-15**. W3-15는 W3-14의 `ContextBuilder`와 `pre_gate`·`evaluate_gate`를 그대로 부르고(`agent.md` 13절), 대신할 가짜가 없다. W3-14가 병합되기 전에는 `agent.md`의 시그니처에 맞춰 코드를 쓰고 테스트 실행만 미룬다.

### W4 — 조립 (5)

조립 웨이브의 순서: **W4-01 → W4-02 → (W4-03, W4-04 코드 병행) → W4-03 수용 → W4-04 수용 → W4-05**. `app/lifecycle.py`와 `app/simday.py`가 `build_trader_app`의 실제 구현을 필요로 하고, W4-04의 수용은 W4-03의 `app/cli.py`로 `sim day`와 `export`를 돌리기 때문이다. W4-04의 `testkit/ledger_views.py`와 `testkit/invariants.py`는 W4-01을 기다리지 않고 끝낼 수 있다.

| id | 이름 | 소유 파일 | 규모 | 수용 기준 |
|---|---|---|---|---|
| W4-01 | 조립 루트 | `app/trader.py`, `api_main.py`, `healthcheck.py` | 880 | 포트 배선, 덮어쓰기(시계·전송·모델), 실거래 관문 |
| W4-02 | 수명주기 | `app/lifecycle.py` | 700 | 7.7.1절 단계, 7.7.3절 순서·예산·종료 코드 |
| W4-03 | CLI·탐침 | `app/cli.py`, `doctor.py` | 1,000(분할: `doctor.py`) | 14.6절 명령, 탐침 P1~P12(P11은 자동화하지 않고 안내만 한다), 캡처 가림 |
| W4-04 | 가상 하루 | `app/simday.py`, `testkit/harness.py`, `ledger_views.py`, `invariants.py` | 1,200(분할: `ledger_views.py` + `invariants.py` / `simday.py` + `harness.py`) | `sim day`가 `normal_day`를 완주, `DayReport`, I1~I14, 시나리오의 `[[operator]]`·`[[llm]]` 재생 |
| W4-05 | 배포 | `compose.yaml`, `deploy/**` | 1,150(분할: `compose.yaml` + `Dockerfile` + 덮어쓰기 파일 + `build.sh` → 검사 도구와 환경 예시, 이 순서로) | 15절 서비스, `docker compose config` 통과, `demo` 프로필 healthy(`DEMO_SCENARIO=normal_day`로 확인. `demo_day`는 W5-05) |

### W5 — 검증 (5)

W5-01~W5-04는 병행하고 W5-05가 마지막이다. W5-05의 안은 (a) → (b) 순서다: (a)는 W2-22·W2-23·W3-03·W3-19·W3-20·W4-03·W4-04가, (b)는 (a)와 W4-05가 있어야 한다. 노트도 따로 쓴다(`docs/modules/W5-05a.md`, `docs/modules/W5-05b.md`). 검증 패키지가 찾은 결함은 그 파일의 주인 패키지가 고친다(검증 패키지는 `src/`를 고치지 않는다).

| id | 이름 | 소유 파일 | 수용 기준 |
|---|---|---|---|
| W5-01 | 계약·통합 테스트 | `tests/contract/**`, `tests/integration/**` | 방언 행렬, 등록된 SQL 전부 EXPLAIN, 실소켓 HTTP·WS, APScheduler 일치 |
| W5-02 | e2e A | `tests/e2e/test_s01…s07*.py` | S01~S07 |
| W5-03 | e2e B | `tests/e2e/test_s08…s14*.py` | S08~S14 |
| W5-04 | e2e C | `tests/e2e/test_s15…s20*.py` | S15~S20 |
| W5-05 | 릴리스 | (a) `sim/scenarios/demo_day.toml`, `web/e2e/**` → (b) 컨테이너 검증 스크립트(`scripts/verify_release.sh`) | 실제 스택 웹 스모크, 이미지·`demo` 프로필, SIGTERM 종료 코드 0, `export` 묶음 |

---

## 부록 B. 잠정 와이어 가정 (하나뿐인 표)

공식 스펙을 읽지 못했으므로 아래는 전부 **잠정**이다. 값은 `broker/kiwoom/spec.py`의 상수이고, 스위치는 환경 변수 `KIWOOM_WIRE_<이름>`이다(6.9절 카탈로그의 일부). 스위치 이름과 선택지는 와이어 이름을 담지 않는다(W-1 가드가 `core/settings.py`도 검사한다). `core/settings.py`는 스위치의 타입만 선언하고 기본값은 `None`(= `spec.py`의 기본값)이다 — 아래 "기본값" 열의 실제 리터럴은 `spec.py`에만 있다. 가정이 틀린 것으로 확인되면 **이 표와 `spec.py`만** 바뀐다. `GET /api/system/wire-assumptions`가 현재 값과 마지막 탐침 결과를 보여 준다.

### B.1 스위치

| 이름(`KIWOOM_WIRE_…`) | 타입 | 기본값 | 가정 | 틀렸을 때의 증상 | 확인 |
|---|---|---|---|---|---|
| (스위치 아님 — 상수. 덮어쓰기는 `KIWOOM_REST_BASE_URL`) | str | `https://api.kiwoom.com`(prod) / `https://mockapi.kiwoom.com`(mock) | 환경별 REST 호스트 | 연결 실패 | P1 |
| (스위치 아님 — 상수. 덮어쓰기는 `KIWOOM_WS_URL`) | str | `wss://api.kiwoom.com:10000/api/dostk/websocket`(prod) / `wss://mockapi.kiwoom.com:10000/api/dostk/websocket`(mock) | WS 엔드포인트 | 연결 실패 | P10 |
| `AUTH_SEND_API_ID_HEADER` | bool | `false` | 토큰 발급에 `api-id` 헤더 불필요 | 발급 거부 | P1 |
| `AUTH_REQUIRE_RETURN_CODE` | bool | `false` | 발급 응답에 `return_code`가 없을 수 있다 | 정상 응답을 실패로 오인 | P1 |
| `TOKEN_EXPIRES_TZ` | `KST`\|`UTC` | `KST` | 만료 시각은 KST | 9시간 이른·늦은 재발급 | P1 |
| `TOKEN_MIN_ISSUE_INTERVAL_S` | int | 600 | 발급은 드물게(10분 간격) | 발급 제한·잠금 | 공식 문서 |
| `EXPIRED_TOKEN_SIGNALS` | list | `body_code,top_code,http_401` | 만료 신호 3종(본문의 만료 코드, 최상위 만료 코드, HTTP 401). 코드 값은 `spec.py` | 만료를 못 알아봄 | P11 |
| `PAGING_FIRST_REQUEST` | `send_n`\|`omit` | `send_n` | 첫 요청에 `cont-yn: N`과 빈 `next-key` | 첫 페이지 거부 | P5 |
| `SEND_ACCOUNT_NO` | bool | `false` | 요청에 계좌번호 없음 | 계좌 조회 거부 | P3, P4 |
| `ACCOUNT_GUARD` | bool | `true` | 계좌 확인 TR로 지문 고정 | 시작 거부(TR 미지원 시 끔) | P3 |
| `ORDER_VENUE` | str | `KRX` | 주문의 거래소 구분 | 거부 또는 다른 거래소 | P7 |
| `ORDER_TYPE_CODE_LIMIT` / `ORDER_TYPE_CODE_MARKET` | str | `0` / `3` | 지정가·시장가 코드(0 채움 없음) | 다른 주문 유형 | P7 |
| `ORDER_MARKET_PRICE_VALUE` | `empty`\|`omit`\|`zero` | `empty` | 시장가의 단가는 빈 문자열 | 거부 | P8 |
| `CANCEL_ALL_QTY_VALUE` | str | `0` | 취소 수량 `0` = 잔량 전부 | 취소 불발 | P7 |
| `ORDERS_RESEND_AFTER_REAUTH` | bool | `true` | 본문의 재인증 코드는 미접수를 뜻한다 | 중복 주문(끄면 재전송 없음) | 공식 문서 |
| `ORDERS_RESEND_ON_RATE_LIMIT` | bool | `false` | 유량 거부된 주문의 미접수는 보장되지 않는다 | (켜면) 중복 주문 가능 | P9 |
| `OPEN_ORDERS_SHAPE` | `all_symbols`\|`by_symbol` | `all_symbols` | 미체결 조회의 요청 모양(전 종목 한 번에 / 종목별) | 조회 거부 | P4 |
| `QUERY_VENUE_CODE` | str | `0` | 조회의 거래소 구분은 통합 | 빈 목록(모의는 `1` 시도) | P4 |
| `FILLS_PRICE_KEYS` | list | `cntr_pric,cntr_uv` | 체결가 키(앞에서부터 시도) | 체결가 누락 → 닫힌 실패 | P7 |
| `PRICE_ABS` | bool | `true` | 가격 값의 부호는 등락 표시 → 절댓값 | 음수 가격 | P4 |
| `QUERY_BUSY_RETRY` | bool | `true` | "일시적 과부하" 코드(1687, 잠정)는 조회에서 유량성으로 본다(2초 대기, 2회까지). 주문에는 적용하지 않는다 | 불필요한 실패 | P6 |
| `WS_ACCOUNT_REG_ITEM` | `empty_list`\|`blank_string` | `empty_list` | 계좌 실시간 등록의 종목 항목 | 주문체결 프레임 없음 | P10 |
| `WS_SESSION_INFO_SEPARATE_REG` | bool | `true` | 장운영 정보는 별도 등록 메시지 | 장운영 프레임 없음 | P10 |
| `WS_MAX_SYMBOLS` | int | 100 | 등록 상한(종목 수) | 등록 거부 | P10 |
| `WS_USE_BOOK_STREAM` | bool | `true` | 호가 잔량 실시간 사용(끄면 REST 호가) | 호가 없음 | P10 |
| `WS_FILL_QTY_SOURCE` | `crosscheck`\|`cumulative_only` | `crosscheck` | 체결의 식별과 수량은 **언제나** 누적값(주문 수량 − 미체결 수량)의 증가분이다. 이 스위치는 보조 검증만 정한다: `crosscheck`는 프레임의 이번-체결량 필드가 있으면 증가분과 대조하고(다르면 `wire_drift` + 대사 요청), 없으면 증가분만 쓴다. `cumulative_only`는 그 필드를 읽지 않는다 | 체결 수량 오류 → 대사가 보정 | P7 |
| `WS_WATCHDOG_S` | int | 60 | 이 시간 프레임이 없으면 죽은 연결 | 잦은 재연결 / 늦은 감지 | P10 |
| `WS_CONTROL_SPACING_MS` | int | 300 | 등록·해제 프레임 간격 | 등록 거부 | P10 |
| `LIMIT_MOCK_PER_TR_MS` | int | 1100 | 모의: TR당 초당 1건 | 유량 거부 | P6 |
| `LIMIT_PROD_ACCOUNT_MS` / `LIMIT_PROD_QUOTE_MS` / `LIMIT_PROD_ORDER_MS` | int | 1100 / 350 / 220 | 실전: 계좌 초당 1, 시세·차트 3, 주문 5 | 유량 거부 | API 안내 문서 |
| `LIMIT_GLOBAL_MS` | int | 200 | 서로 다른 TR 사이의 최소 간격 | 합산 한도 위반 | P6 |
| `LIMIT_OVERRIDES` | JSON | `{}` | TR별 간격 덮어쓰기 | — | — |

스위치가 없는 고정 가정(바뀌면 코드 수정): `return_code`는 숫자와 문자열을 모두 받는다. 주문번호는 불투명 문자열이고 유일 범위는 거래일이다. 토큰당 WS 세션은 하나다. WS PING은 받은 그대로 되돌린다. 오류는 HTTP 200으로도 온다(본문을 먼저 본다). 네 자리 최상위 코드는 상세 코드다. 주문 응답에 주문번호가 없으면 성공으로 보지 않는다(애매한 결과). 매수·매도·취소는 서로 다른 api-id다(K02).

### B.2 v1이 쓰는 TR (16개)

| api-id | 경로 | 용도 | 포트 메서드 | 유량 차선 |
|---|---|---|---|---|
| `au10001` / `au10002` | `/oauth2/token` / `/oauth2/revoke` | 토큰 발급 / 폐기(종료 시에는 폐기하지 않는다 — 캐시 재사용. 폐기는 `doctor`의 P2에서만) | `ensure_session`(내부의 `TokenManager`) | 별도(발급 간격) |
| `ka10001` | `/api/dostk/stkinfo` | 현재가·기본 정보 | `get_quote` | 시세 |
| `ka10004` | `/api/dostk/mrkcond` | 호가 | `get_book` | 시세 |
| `ka10080` / `ka10081` | `/api/dostk/chart` | 분봉 / 일봉 | `get_minute_bars` / `get_daily_bars` | 시세 |
| `ka10099` | `/api/dostk/stkinfo` | 종목 기준 정보 목록 | `list_instruments` | 시세 |
| `kt10000` / `kt10001` / `kt10003` | `/api/dostk/ordr` | 매수 / 매도 / 취소 | `place_order`, `cancel_order` | 주문 |
| `kt00001` | `/api/dostk/acnt` | 예수금·주문 가능 금액 | `get_cash` | 계좌 |
| `kt00018` | `/api/dostk/acnt` | 보유 잔고 | `get_holdings` | 계좌 |
| `ka10075` / `ka10076` | `/api/dostk/acnt` | 미체결 / 당일 체결 | `list_open_orders` / `list_fills_today` | 계좌 |
| `kt00007` | `/api/dostk/acnt` | 주문 체결 내역(마감 감사) | `list_order_history` | 계좌 |
| `ka00001` | `/api/dostk/acnt` | 계좌 확인(지문) | `account_identity` | 계좌 |

WebSocket 실시간 타입: `00`(주문체결), `04`(잔고 — 대사를 깨우는 신호로만), `0B`(체결 틱), `0D`(호가 잔량), `0s`(장운영 정보), `1h`(VI). `kt10002`(정정)는 호출하는 코드가 없다.


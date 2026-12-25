# storage.md — 원장 저장 계층 상세 설계

대상: `src/kiwoom_agent/storage/**`와 `runtime/bus.py`. 구속 문서는 `docs/ARCHITECTURE.md`(이하 "아키텍처")와 `core/`이고, 이 문서는 그 둘이 남긴 것만 정한다. 경로는 `src/kiwoom_agent/` 기준이다. 여기의 DDL과 표로 적은 SQL은 SQLite 3.55에서 실행해 검증했고(50개 테이블, 모델 필드 ↔ 컬럼·타입·NULL 허용·범위 일치, 핵심 문장의 실행 결과와 질의 계획), 3.46 이하의 구문만 쓴다.

## 0. 읽기 안내

| 패키지 | 소유 파일 | 이 문서 | 아키텍처 | core |
|---|---|---|---|---|
| W0-03 스키마 | `storage/migrations/0001_initial.sql`, `storage/migrate.py`, `storage/schema_snapshot.sql`, `storage/seeds/*` | 2, 3, 4, 5.1(DO / DO NOT 표), 9, 10.1, 11 | 4.3, 4.5, 5.8, 9.1~9.3, F23·F24·F51 | `about.py`, `errors.py`(저장 오류), `enums.py`, `settings.py`(`CommonSettings`), `timeutil.py`, `ids.py`(`new_ledger_id`, `new_stream_epoch`), `clock.py`(`WallClock`), `models_market.py`(`MarketDay`, `CalendarYear`, `FeeRate`, `TaxRate`) |
| W1-01 원장 접근 | `storage/db.py`, `sqlreg.py`, `guard.py` | 2, 5, 9, 10.2, 11 (3은 참고) | 4.3, 5.1, 5.7, 5.8, 7.7.1(2단계), F49·F51 | `ports_repos.py`(머리말, `Tx`, `DatabasePort`), `errors.py`, `clock.py`, `settings.py`, `about.py` |
| W1-02 이벤트·제어 저장소 | `storage/eventlog.py`, `runtime/bus.py`, `storage/repos/kv.py`, `storage/repos/commands.py` | 2, 3.2(2~6·8·9번 표), 5.4~5.7, 6, 7.1~7.3, 10.3, 11 | 5.7, 5.8, 6.3, 6.4(`EventPublisher`, `EventBus`), 6.8, F55·F57 | `ports_repos.py`(`KvRepo`, `TradingStateRepo`, `CommandRepo`, `AuditRepo`, `EventRepo`), `ports_services.py`(`EventPublisher`, `EventBus`, `Subscription`, `NotifierPort`), `events.py`, `models_ops.py` |
| W2-12 저장소: 거래 | `storage/repos/intents.py`, `approvals.py`, `orders.py` | 2, 3.2(29~34번), 5.4~5.7, 7.1, 7.6, 10.4, 11 | 5.8, 5.10(취소의 재시도), 7.3(3단계와 끝의 `cash_headroom` 식), 8.1, 8.2, 8.5, 9.2, F06·F17·F18·F64 | `ports_repos.py`(`IntentRepo`, `ApprovalRepo`, `OrderRepo`), `models_trading.py`, `models_agent.py`(`ApprovalRequest`), `transitions.py`(상태 집합), `errors.py`(`CONSTRAINT_*`) |
| W2-13 저장소: 포트폴리오·시세 | `storage/repos/positions.py`, `account.py`, `marketdata.py` | 2, 3.2(20, 35~46번), 5.4~5.7, 7.1, 7.7, 10.4, 11 | 5.8, 7.3, 9.2, 9.3 | `ports_repos.py`(`PositionRepo`, `AccountRepo`, `MarketDataRepo`), `models_account.py`, `models_market.py`(`Quote`, `Bar`, `QuoteBatch`) |
| W2-14 저장소: 에이전트·기록 | `storage/repos/agent.py`, `llm_calls.py`, `reports.py`, `brokerlog.py` | 2, 3.2(21~28, 47~50번), 5.4~5.7, 7.1, 7.8, 10.4, 11 | 5.8, 9.2, 11.1 | `ports_repos.py`(`AgentRunRepo`, `LlmCallRepo`, `ReportRepo`, `BrokerLogRepo`), `models_agent.py`, `models_ops.py` |
| W2-15 저장소: 운영·유지 | `storage/repos/ops.py`, `storage/backup.py`, `storage/checkpoints.py` | 2, 3.2(7, 10, 11, 13번), 5, 7.1, 7.9, 8, 9, 10.5, 11 | 5.8, 6.4(`MaintenancePort`), 7.7.1(3·5·8단계), 9.1, 9.3, F32·F46·F63 | `ports_repos.py`(`HeartbeatRepo`, `OpsRepo`), `ports_services.py`(`MaintenancePort`), `models_ops.py`, `settings.py`(`RETENTION_*`, `BACKUP_KEEP_DAILY`) |
| W1-05의 `storage/repos/reference.py` | (그 파일만) | 2, 3.2(14~19번), 4.5, 5.4~5.7, 7.1, 7.4, 10.6 | 5.8, 9.2 | `ports_repos.py`(`ReferenceRepo`), `models_market.py` |
| W2-10의 `storage/repos/notifications.py` | (그 파일만) | 2, 3.2(12번), 5.4~5.7, 7.1, 7.5, 10.6 | 5.8, 6.4(`NotifierPort`) | `ports_repos.py`(`NotificationRepo`), `models_ops.py`(`Notification*`) |

다른 패키지가 이 문서에서 볼 곳: W2-16(`readmodels.py`)은 2절과 5.4~5.7절, W4-01(조립 루트)은 5.2·6.1·6.2·8.1·8.5절, W4-03(CLI)은 4.2·4.6·8.4절, W4-04(`app/simday.py`의 `prepare_run_dir`)는 4.1·4.2절, W1-04(`tracked_connect`)는 5.3절의 "연결 계약", W5-01(계약 테스트)은 5.6·5.7절.

## 1. 범위

| 이 문서가 정한다 | 정하지 않는다(정하는 문서) |
|---|---|
| 50개 테이블의 DDL·인덱스(3절), 마이그레이션 규칙·스키마 검증·시드 형식과 내용(4절) | 각 테이블에 무엇을 언제 쓰는가(execution.md, risk.md, agent.md, marketdata.md, ops.md, notify_reporting.md) |
| 연결 역할별 PRAGMA, `Database`·`LedgerTx`, 오류 매핑, SQL 등록부, 쓰기 가드(5절) | `tracked_connect`와 가상 시간(testing.md, W1-04), Supervisor(ops.md, W1-03) |
| `EventWriter`·`EventReader`·`InProcessEventBus`(6절) | 이벤트 카탈로그(아키텍처 6.3절), Telegram 문구·outbox 워커(notify_reporting.md) |
| 저장소 포트의 모든 메서드 ↔ SQL(7절). `reference.py`·`notifications.py` 포함 | `readmodels.py`의 질의(api.md, W2-16), 테이블명을 아는 테스트 도우미 `testkit/ledger_views.py`(testing.md) |
| 백업·복원·보존·체크포인트 파일(8절) | `maintenance_daily`의 순서·예산·이벤트(ops.md), 체크포인트 직렬화와 그래프(agent.md), 운영 절차서(ops.md, deploy.md) |

용어: "원장" = `ledger.sqlite3`, "락 보유자" = 프로필 락(`trader.lock`)을 쥔 프로세스(아키텍처 9.2절의 "trader").

## 2. 공통 규약

### 2.1 값 표현 (모델 필드 ↔ 컬럼)

| core 타입 | 컬럼 | 쓰기 → 읽기 |
|---|---|---|
| `datetime`(aware) | `TEXT` 27자 | `utc_text()` → `parse_utc_text()`. 고정 폭이라 문자열 비교가 시간 순서다 |
| `date` | `TEXT` 10자 | `date_text()` → `parse_date_text()` |
| `HhMm` | `TEXT` 5자 | 그대로 |
| `Krw`, 수량, 횟수, id | `INTEGER` | 그대로 |
| `Decimal`(비율·퍼센트·평균단가) | `TEXT` | `decimal_to_text()` → `decimal_from_text()` |
| `bool` | `INTEGER` 0/1 | 그대로 |
| `StrEnum` | `TEXT` | `.value` → 열거형 생성자 |
| `tuple`·`dict`·중첩 모델·`JsonObject`·`JsonPlain` | `TEXT` JSON, 컬럼 이름은 `<필드>_json`(필드 이름이 이미 `_json`으로 끝나면 그대로) | `to_json()` → `from_json()`. `None`은 JSON `null`이 아니라 SQL `NULL` |

`model.model_dump(mode="json")`은 날짜, `Decimal`, 열거형을 위 표현 그대로 만든다. **시각만 다르다**: 마이크로초가 0이면 소수부가 빠진 20자가 나와 `CHECK (length(c) = 27)`에 걸린다. 그래서 변환은 두 함수로만 한다(5.6절): `encode_row(model, …)`는 dump한 뒤 `datetime` 필드를 `utc_text()`로, JSON 필드를 `to_json`으로 바꾸고, `decode_row(Model, row, …)`는 `*_json` 컬럼만 풀어 `Model.model_validate`에 넘긴다. `encode_row`를 거치지 않고 묶는 시각(CAS의 `:now`, 필터의 경계)은 `utc_text()`를 직접 부른다. 읽은 행이 모델 검증에 실패하면 `ContractError`(원장이 계약과 다르다. 메시지에는 모델 이름, 행의 첫 컬럼, 어긋난 필드 이름만 싣는다).

`to_json(value) = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)` — 같은 값은 같은 바이트가 된다(같은 seed의 원장 해시가 같아야 한다, 아키텍처 5.9절 7).

모델에 없는 부기 컬럼은 저장소가 채운다: `updated_at`·`created_at` = `tx.now`, `market_days.year` = 날짜의 연도, `market_days.source`·`updated_by`, `account_snapshots.trade_date` = `trade_date_of(snapshot.broker_as_of)`, `risk_verdicts.seq`. 모델이 `updated_at`을 가진 표(`order_intents`, `orders`, `positions`, `position_plans`)는 삽입·통째 교체 때 모델 값을, CAS 때 `tx.now`를 쓴다.

### 2.2 SQL 규약

| # | 규약 |
|---|---|
| Q1 | 모든 문장은 모듈 수준 상수이고 `sqlreg.register()`로 등록한다(5.6절). 문자열을 이어 붙여 SQL을 만들지 않는다. 필터 조합에 따라 인덱스가 달라져야 하면 **변형마다 등록**하고 Python이 고른다 |
| Q2 | 자리표시자는 이름 있는 것(`:name`)만. 값은 `str`·`int`·`bool`·`None`만 넘긴다(`datetime`·`Decimal`·`float`·`dict`·`list`는 실행기가 `ContractError`로 거부한다 — sqlite3의 기본 어댑터는 `datetime`을 다른 형식으로 조용히 바꾼다) |
| Q3 | 컬럼 목록을 항상 적는다(`SELECT *` 금지. `INSERT`는 SQLite가 매기는 대리 키 `id`·`approval_no`만 빼고 모든 컬럼 — 모델의 `id = 0`은 묶지 않는다). DDL에 `DEFAULT`가 없다 |
| Q4 | 선택 필터는 `(:x IS NULL OR col = :x)`, 집합 필터는 `col IN (SELECT value FROM json_each(:xs))`(`:xs`는 JSON 배열 문자열, "필터 없음"을 허용하면 `(:xs IS NULL OR …)`) |
| Q5 | Patch 모델은 필드마다 `col = CASE WHEN :col__set THEN :col ELSE col END`. `:col__set`은 `field in patch.model_fields_set`(0/1). patch가 `None`이면 모든 `__set`이 0 |
| Q6 | 삽입은 `INSERT … ON CONFLICT DO NOTHING` + `rowcount == 1`(충돌 대상을 적지 않는다: 부분·표현식 유일 인덱스까지 한 번에 잡는다). `DuplicateKeyError`를 내야 하는 곳(7절에 `dup`로 표시)만 `ON CONFLICT` 없이 넣는다 |
| Q7 | CAS는 `UPDATE … WHERE <키> AND <기대 상태> RETURNING <cols>`. 돌아온 행을 모델로 검증한 뒤 `True`(행 없음 = `False`). 검증 실패는 `ContractError`이고 그 예외가 트랜잭션을 롤백시킨다 — patch가 모델 불변식을 깨는 것을 SQL 쪽에서도 막는다 |
| Q8 | 부분 인덱스를 타야 하는 문장은 DDL과 **같은 리터럴 목록**을 쓰고 `INDEXED BY <인덱스>`를 붙인다(안 맞으면 prepare가 실패해 자기 검사에 걸린다). 리터럴 목록이 `core/transitions`의 집합과 같은지는 10절의 테스트가 본다 |
| Q9 | SQL의 시간·난수 함수 금지(`'now'`, `CURRENT_TIMESTAMP`, `datetime()`, `strftime()`, `random()`). 시각은 전부 매개변수다 |
| Q10 | `tx` 없는 읽기 메서드는 문장 하나다. 둘 이상이면 뒤 문장이 앞 문장과 모순될 수 없는 것(추가 전용 자식 행)만 허용한다 — 읽기 연결은 문장마다 최신 스냅샷을 본다 |
| Q11 | 쓰는 구문은 3.46 이하: `STRICT`, `WITHOUT ROWID`, 부분·표현식 인덱스, UPSERT, `RETURNING`, `json_each`·`json_valid`·`json_extract`, 행 값 `IN`, `INDEXED BY`. 쓰지 않는 것: 트리거, 뷰, 생성 컬럼, `REPLACE`, `UPDATE … FROM`, 윈도 함수, `ATTACH` |
| Q12 | 저장소 파일은 자기 테이블에만 쓴다(5.6절의 `TABLE_OWNER`). 다른 테이블은 읽기만 한다(조인 허용) |

연구 색인의 aiosqlite·SQLite DO / DO NOT 줄도 위의 규약과 똑같이 구속한다. 원문은 5.1절 끝의 표에 있다.

### 2.3 페이지·커서

`page`·`*_page`는 정수 키(`id`, 문자열 기본 키의 표는 `rowid`) 내림차순 keyset이다. 문장은 `… WHERE <k> < :before AND <필터> ORDER BY <k> DESC LIMIT :limit_plus_one`이고 `limit + 1`행을 읽어 넘치면 마지막으로 돌려준 행의 키를 커서로 준다.

- 커서의 바이트 형식은 `api.md` 2.4절과 같다(읽기 모델과 저장소가 한 형식을 쓴다): 마지막으로 돌려준 행의 정렬 키를 담은 JSON 배열 `json.dumps([k], separators=(",", ":"), ensure_ascii=True)`의 base64url, 패딩 `=` 없음(키 1234 → `WzEyMzRd`). 첫 쪽은 `:before = 2**63 − 1`. 길이가 256을 넘거나, 복원이 안 되거나, 원소 수·타입이 다르면 `ContractError`. 구현은 `sqlreg.encode_cursor`·`decode_cursor` 하나다(5.6절).
- `limit`이 `1..PAGE_LIMIT_MAX` 밖이면 `ContractError`. 필터는 커서에 넣지 않는다(호출자가 같은 필터를 다시 준다, `ports_repos.py` 머리말).
- `rowid`를 쓰는 표(`order_intents`, `agent_runs`)는 행을 지우지 않고 온라인 `VACUUM`도 없으므로 `rowid`가 삽입 순서다. 백업 API는 `rowid`를 보존한다.

## 3. 스키마 (`storage/migrations/0001_initial.sql`, W0-03)

### 3.1 DDL 규약

| 항목 | 규약 |
|---|---|
| 테이블 | 전부 `STRICT`. `WITHOUT ROWID`는 `heartbeats`, `market_days`, `quotes_latest`, `bars`(키로만 찾고 자주 덮어쓰는 표)뿐 |
| `DEFAULT` | 없다. 기본값은 core 모델이 갖고 `INSERT`는 모든 컬럼을 적는다 |
| 시각·날짜·시:분 | `CHECK (length(c) = 27)` / `= 10` / `= 5`(형식은 `timeutil`이 보장하고 `CHECK`는 다른 표현이 섞이는 것을 막는다). `NULL` 값은 `CHECK`를 통과하므로 NULL 허용 컬럼도 같은 식을 쓴다 |
| 불리언 | `INTEGER NOT NULL CHECK (c IN (0,1))` |
| JSON | `TEXT … CHECK (json_valid(c))`, 이름은 `<필드>_json`. 예외 셋은 JSON이 아닌 원문 텍스트다: `broker_calls.request_json`·`response_text`(가린 뒤의 문자열), `ws_raw_events.payload` |
| 열거형 | 닫힌 열거형만 `CHECK (c IN (…))`(값은 `core/enums.py`와 같다 — 10.1절의 테스트가 대조한다). 카탈로그성 열거형(`StateReason`, `SkipReason`, `RunOutcome`, `DiffCode`, `SymbolBlockReason`, `CancelReason`, `PlanEventKind`, `ReconcileTrigger`, `JobTrigger`, `JobId`, `ArtifactKind`, `WatchRole`, `DecisionStatus`, 이벤트·명령 type 등)은 `CHECK` 없는 `TEXT` — 값이 늘 때 마이그레이션이 필요 없게 |
| 유일 키 | 전부 이름 있는 `CREATE UNIQUE INDEX ux_*`(인덱스 이름이 `DuplicateKeyError.constraint`가 된다, 5.5절). 보조 인덱스는 `ix_*` |
| 외래 키 | 아키텍처 9.2절이 "→"로 적은 관계 20개만 건다(43번 `ledger_adjustments`는 `reconcile_runs`를 가리킨다). 그 밖의 `*_id` 컬럼은 검사하지 않는 약한 참조다(대상이 보존 정리로 사라지거나, 쓰는 순서를 묶지 않으려는 것) |
| 표 수준 `CHECK` | core 모델의 검증기를 그대로 옮긴 것뿐이다(모델보다 엄격한 제약은 없다). 저장소가 Python에서 먼저 막고, `CHECK`는 CAS patch가 불변식을 깨는 경우의 마지막 방어선이다(위반 = `ContractError`, 5.5절) |
| `AUTOINCREMENT` | 행을 지우는 표 가운데 id를 밖에서 커서로 쓰는 것(`events`, `notifications`, `scheduler_runs`, `account_snapshots`, `equity_snapshots`, `broker_calls`, `ws_raw_events`)만. 지운 id가 다시 쓰이지 않는다 |

### 3.2 `0001_initial.sql` 전문

파일은 아래 블록 그대로다(주석의 번호는 아키텍처 9.2절의 표 번호). 파일 안에 `BEGIN`·`COMMIT`·`PRAGMA`를 쓰지 않는다(4.3절).

```sql
-- 1
CREATE TABLE schema_migrations (
  version INTEGER PRIMARY KEY CHECK (version >= 1),
  name TEXT NOT NULL,
  checksum TEXT NOT NULL CHECK (length(checksum) = 64),
  applied_at TEXT NOT NULL CHECK (length(applied_at) = 27)
) STRICT;
-- 2
CREATE TABLE kv (
  namespace TEXT NOT NULL CHECK (length(namespace) BETWEEN 1 AND 64),
  key TEXT NOT NULL CHECK (length(key) BETWEEN 1 AND 128),
  value_json TEXT NOT NULL CHECK (json_valid(value_json) AND value_json <> 'null'),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  PRIMARY KEY (namespace, key)
) STRICT;
-- 3
CREATE TABLE runtime_settings (
  key TEXT PRIMARY KEY CHECK (length(key) BETWEEN 1 AND 128),
  value_json TEXT NOT NULL CHECK (json_valid(value_json)),
  version INTEGER NOT NULL CHECK (version >= 1),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  updated_by TEXT NOT NULL,
  command_id INTEGER
) STRICT;
-- 4
CREATE TABLE trading_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  state TEXT NOT NULL CHECK (state IN ('RUNNING','PAUSED','HALTED','KILLED')),
  reasons_json TEXT NOT NULL CHECK (json_valid(reasons_json)),
  prev_state TEXT CHECK (prev_state IN ('RUNNING','PAUSED')),
  changed_at TEXT NOT NULL CHECK (length(changed_at) = 27),
  changed_by TEXT NOT NULL,
  version INTEGER NOT NULL CHECK (version >= 1)
) STRICT;
-- 5
CREATE TABLE commands (
  id INTEGER PRIMARY KEY,
  type TEXT NOT NULL,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 9),
  status TEXT NOT NULL CHECK (status IN ('pending','running','succeeded','failed','rejected','expired')),
  source TEXT NOT NULL CHECK (source IN ('dashboard','telegram','cli','system')),
  actor TEXT NOT NULL,
  idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 8 AND 128),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT NOT NULL CHECK (length(expires_at) = 27),
  claimed_at TEXT CHECK (length(claimed_at) = 27),
  claimed_by TEXT,
  finished_at TEXT CHECK (length(finished_at) = 27),
  result_json TEXT CHECK (json_valid(result_json)),
  error_code TEXT,
  error_message TEXT,
  CHECK (expires_at > created_at)
) STRICT;
CREATE UNIQUE INDEX ux_commands_idem ON commands (source, idempotency_key);
CREATE INDEX ix_commands_pending ON commands (priority, id) WHERE status = 'pending';
CREATE INDEX ix_commands_running ON commands (id) WHERE status = 'running';
-- 6
CREATE TABLE events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL CHECK (length(ts) = 27),
  type TEXT NOT NULL,
  topic TEXT NOT NULL,
  v INTEGER NOT NULL CHECK (v >= 1),
  severity TEXT NOT NULL CHECK (severity IN ('debug','info','notice','warning','error','critical')),
  subject TEXT,
  symbol TEXT,
  correlation TEXT,
  trade_date TEXT CHECK (length(trade_date) = 10),
  summary_ko TEXT NOT NULL,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json))
) STRICT;
CREATE INDEX ix_events_ts ON events (ts);
CREATE INDEX ix_events_correlation ON events (correlation, id) WHERE correlation IS NOT NULL;
CREATE INDEX ix_events_symbol ON events (symbol, id) WHERE symbol IS NOT NULL;
CREATE INDEX ix_events_day ON events (trade_date, id) WHERE trade_date IS NOT NULL;
-- 7
CREATE TABLE heartbeats (
  component TEXT PRIMARY KEY CHECK (length(component) BETWEEN 1 AND 64),
  process TEXT NOT NULL CHECK (process IN ('trader','api')),
  instance_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('starting','ok','degraded','down','stopping','stopped','disabled')),
  seq INTEGER NOT NULL CHECK (seq >= 0),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  wall_at TEXT NOT NULL CHECK (length(wall_at) = 27),
  clock_now TEXT NOT NULL CHECK (length(clock_now) = 27),
  clock_kind TEXT NOT NULL CHECK (clock_kind IN ('system','scaled','virtual')),
  clock_speed TEXT,
  detail_json TEXT NOT NULL CHECK (json_valid(detail_json))
) STRICT, WITHOUT ROWID;
-- 8
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL CHECK (length(at) = 27),
  actor TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('dashboard','telegram','cli','system')),
  action TEXT NOT NULL,
  target TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('ok','denied','error')),
  ip TEXT,
  user_agent TEXT,
  command_id INTEGER,
  detail_json TEXT NOT NULL CHECK (json_valid(detail_json))
) STRICT;
-- 9
CREATE TABLE auth_sessions (
  sid TEXT PRIMARY KEY CHECK (length(sid) >= 22),
  username TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT NOT NULL CHECK (length(expires_at) = 27),
  revoked_at TEXT CHECK (length(revoked_at) = 27),
  ip TEXT,
  user_agent TEXT
) STRICT;
CREATE INDEX ix_auth_sessions_expires ON auth_sessions (expires_at);
-- 10
CREATE TABLE scheduler_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_key TEXT NOT NULL,
  job_id TEXT NOT NULL,
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  scheduled_for TEXT NOT NULL CHECK (length(scheduled_for) = 27),
  trigger TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('running','ok','skipped','error','missed','interrupted')),
  skip_reason TEXT,
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT CHECK (length(finished_at) = 27),
  duration_ms INTEGER CHECK (duration_ms >= 0),
  error_type TEXT,
  error_message TEXT,
  detail_json TEXT NOT NULL CHECK (json_valid(detail_json)),
  CHECK ((status = 'running') = (finished_at IS NULL))
) STRICT;
CREATE UNIQUE INDEX ux_scheduler_runs_key ON scheduler_runs (run_key);
CREATE INDEX ix_scheduler_runs_day ON scheduler_runs (trade_date, scheduled_for);
CREATE INDEX ix_scheduler_runs_started ON scheduler_runs (started_at);
-- 11
CREATE TABLE process_starts (
  id INTEGER PRIMARY KEY,
  instance_id TEXT NOT NULL,
  wall_at TEXT NOT NULL CHECK (length(wall_at) = 27)
) STRICT;
CREATE INDEX ix_process_starts_wall ON process_starts (wall_at);
-- 12
CREATE TABLE notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 9),
  dedupe_key TEXT NOT NULL,
  text_html TEXT NOT NULL CHECK (length(text_html) BETWEEN 1 AND 4096),
  reply_markup_json TEXT CHECK (json_valid(reply_markup_json)),
  op TEXT NOT NULL CHECK (op IN ('send','edit')),
  edit_of_id INTEGER,
  status TEXT NOT NULL CHECK (status IN ('pending','sending','sent','failed','dropped')),
  attempts INTEGER NOT NULL CHECK (attempts >= 0),
  next_attempt_at TEXT CHECK (length(next_attempt_at) = 27),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT CHECK (length(expires_at) = 27),
  sent_at TEXT CHECK (length(sent_at) = 27),
  telegram_message_id INTEGER,
  approval_id TEXT,
  event_id INTEGER,
  last_error TEXT,
  drop_reason TEXT,
  CHECK ((op = 'edit') = (edit_of_id IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_notifications_dedupe ON notifications (chat_id, dedupe_key);
CREATE INDEX ix_notifications_pending ON notifications (priority, id) WHERE status = 'pending';
CREATE INDEX ix_notifications_approval ON notifications (approval_id) WHERE approval_id IS NOT NULL;
CREATE INDEX ix_notifications_created ON notifications (created_at);
-- 13
CREATE TABLE artifacts (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,
  rel_path TEXT NOT NULL,
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
  trade_date TEXT CHECK (length(trade_date) = 10),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  created_by TEXT NOT NULL,
  meta_json TEXT NOT NULL CHECK (json_valid(meta_json)),
  deleted_at TEXT CHECK (length(deleted_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_artifacts_rel_path ON artifacts (rel_path);
-- 14
CREATE TABLE instruments (
  symbol TEXT PRIMARY KEY CHECK (length(symbol) = 6),
  name TEXT NOT NULL,
  market TEXT NOT NULL CHECK (market IN ('KOSPI','KOSDAQ')),
  instrument_class TEXT NOT NULL CHECK (instrument_class IN ('STOCK','ETF','ETN')),
  tradable INTEGER NOT NULL CHECK (tradable IN (0,1)),
  flags_json TEXT NOT NULL CHECK (json_valid(flags_json)),
  prev_close INTEGER CHECK (prev_close > 0),
  upper_limit INTEGER CHECK (upper_limit > 0),
  lower_limit INTEGER CHECK (lower_limit > 0),
  as_of TEXT NOT NULL CHECK (length(as_of) = 10),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (lower_limit IS NULL OR upper_limit IS NULL OR lower_limit <= upper_limit)
) STRICT;
-- 15
CREATE TABLE market_calendar_years (
  year INTEGER PRIMARY KEY CHECK (year BETWEEN 2000 AND 2100),
  status TEXT NOT NULL CHECK (status IN ('final','projected')),
  source TEXT NOT NULL,
  verified_on TEXT CHECK (length(verified_on) = 10),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27)
) STRICT;
-- 16
CREATE TABLE market_days (
  date TEXT PRIMARY KEY CHECK (length(date) = 10),
  year INTEGER NOT NULL REFERENCES market_calendar_years (year),
  is_open INTEGER NOT NULL CHECK (is_open IN (0,1)),
  kind TEXT NOT NULL CHECK (kind IN ('normal','late_open','early_close','special','weekend','holiday','year_end_closed','manual_closed')),
  open_time TEXT CHECK (length(open_time) = 5),
  close_time TEXT CHECK (length(close_time) = 5),
  note TEXT,
  source TEXT NOT NULL CHECK (source IN ('seed','operator')),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  updated_by TEXT NOT NULL,
  CHECK (year = CAST(substr(date, 1, 4) AS INTEGER)),
  CHECK (is_open = (kind IN ('normal','late_open','early_close','special'))),
  CHECK ((is_open = 1 AND open_time IS NOT NULL AND close_time IS NOT NULL AND open_time < close_time)
      OR (is_open = 0 AND open_time IS NULL AND close_time IS NULL))
) STRICT, WITHOUT ROWID;
CREATE INDEX ix_market_days_year ON market_days (year, date);
-- 17
CREATE TABLE fee_schedules (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('sim','mock','prod')),
  instrument_class TEXT NOT NULL CHECK (instrument_class IN ('STOCK','ETF','ETN')),
  side TEXT CHECK (side IN ('BUY','SELL')),
  rate TEXT NOT NULL,
  rounding TEXT NOT NULL CHECK (rounding IN ('floor','round','ceil')),
  round_unit INTEGER NOT NULL CHECK (round_unit >= 1),
  min_fee_krw INTEGER NOT NULL CHECK (min_fee_krw >= 0),
  effective_from TEXT NOT NULL CHECK (length(effective_from) = 10),
  effective_to TEXT CHECK (length(effective_to) = 10),
  source TEXT NOT NULL CHECK (source IN ('seed','operator','calibrated')),
  confidence TEXT NOT NULL CHECK (confidence IN ('verified','recall','measured','expired')),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  CHECK (effective_to >= effective_from)
) STRICT;
CREATE UNIQUE INDEX ux_fee_schedules_key ON fee_schedules (env, instrument_class, coalesce(side, '*'), effective_from, source);
-- 18
CREATE TABLE tax_schedules (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('sim','mock','prod')),
  market TEXT NOT NULL CHECK (market IN ('KOSPI','KOSDAQ')),
  instrument_class TEXT NOT NULL CHECK (instrument_class IN ('STOCK','ETF','ETN')),
  rate TEXT NOT NULL,
  round_unit INTEGER NOT NULL CHECK (round_unit >= 1),
  effective_from TEXT NOT NULL CHECK (length(effective_from) = 10),
  effective_to TEXT NOT NULL CHECK (length(effective_to) = 10),
  source TEXT NOT NULL CHECK (source IN ('seed','operator','calibrated')),
  confidence TEXT NOT NULL CHECK (confidence IN ('verified','recall','measured','expired')),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  CHECK (effective_to >= effective_from)
) STRICT;
CREATE UNIQUE INDEX ux_tax_schedules_key ON tax_schedules (env, market, instrument_class, effective_from);
-- 19
CREATE TABLE watchlist_entries (
  symbol TEXT PRIMARY KEY REFERENCES instruments (symbol),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  rank INTEGER NOT NULL CHECK (rank >= 1),
  role TEXT NOT NULL,
  adv_krw INTEGER,
  note TEXT
) STRICT;
-- 20
CREATE TABLE symbol_blocks (
  id INTEGER PRIMARY KEY,
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  reason TEXT NOT NULL,
  scope TEXT NOT NULL CHECK (scope IN ('ALL','ENTRY')),
  ref_order_id INTEGER,
  note TEXT,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT CHECK (length(expires_at) = 27),
  cleared_at TEXT CHECK (length(cleared_at) = 27),
  cleared_by TEXT
) STRICT;
CREATE UNIQUE INDEX ux_symbol_blocks_active ON symbol_blocks (symbol, reason) WHERE cleared_at IS NULL;
-- 21
CREATE TABLE prompt_versions (
  version TEXT PRIMARY KEY,
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  text TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
-- 22
CREATE TABLE agent_runs (
  run_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('cycle','manual')),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  slot TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('RUNNING','WAITING_APPROVAL','DONE','FAILED','SKIPPED','ABANDONED')),
  skip_reason TEXT,
  snapshot_id TEXT,
  decision_id TEXT,
  outcome TEXT,
  model_name TEXT,
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT CHECK (length(finished_at) = 27),
  timings_json TEXT NOT NULL CHECK (json_valid(timings_json)),
  errors_json TEXT NOT NULL CHECK (json_valid(errors_json)),
  CHECK ((status = 'SKIPPED') = (skip_reason IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_agent_runs_slot ON agent_runs (trade_date, kind, slot);
CREATE INDEX ix_agent_runs_open ON agent_runs (run_id) WHERE status IN ('RUNNING','WAITING_APPROVAL');
-- 23
CREATE TABLE context_snapshots (
  snapshot_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES agent_runs (run_id),
  token TEXT NOT NULL,
  as_of TEXT NOT NULL CHECK (length(as_of) = 27),
  feature_version TEXT NOT NULL,
  context_json TEXT NOT NULL CHECK (json_valid(context_json)),
  rendered_text TEXT NOT NULL,
  token_estimate INTEGER NOT NULL CHECK (token_estimate >= 0),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_context_snapshots_run ON context_snapshots (run_id);
-- 24
CREATE TABLE decisions (
  decision_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES agent_runs (run_id),
  snapshot_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('OK','HOLD_FALLBACK')),
  fallback_reason TEXT,
  model_name TEXT NOT NULL,
  market_view TEXT,
  data_quality TEXT,
  summary_ko TEXT NOT NULL,
  no_entry_reason_ko TEXT,
  valid_until TEXT NOT NULL CHECK (length(valid_until) = 27),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  CHECK ((status = 'HOLD_FALLBACK') = (fallback_reason IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_decisions_run ON decisions (run_id);
-- 25
CREATE TABLE decision_items (
  item_id TEXT PRIMARY KEY,
  decision_id TEXT NOT NULL REFERENCES decisions (decision_id),
  kind TEXT NOT NULL CHECK (kind IN ('E','H')),
  slot TEXT NOT NULL,
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  name TEXT,
  action TEXT NOT NULL CHECK (action IN ('ENTER','HOLD','TIGHTEN_STOP','REDUCE_HALF','EXIT')),
  result TEXT NOT NULL CHECK (result IN ('ACCEPTED','CLAMPED','REJECTED','IMPLICIT')),
  reject_reason TEXT,
  conviction TEXT,
  size_bucket TEXT,
  entry_style TEXT,
  stop_loss_pct TEXT,
  take_profit_pct TEXT,
  expected_move_pct TEXT,
  new_stop_loss_pct TEXT,
  max_hold_days INTEGER,
  text_ko TEXT,
  invalidation_ko TEXT,
  evidence_json TEXT NOT NULL CHECK (json_valid(evidence_json)),
  ref_price INTEGER CHECK (ref_price > 0),
  raw_json TEXT CHECK (json_valid(raw_json)),
  intent_id TEXT,
  CHECK ((kind = 'E') = (action = 'ENTER')),
  CHECK ((result = 'REJECTED') = (reject_reason IS NOT NULL))
) STRICT;
CREATE INDEX ix_decision_items_decision ON decision_items (decision_id);
CREATE INDEX ix_decision_items_symbol ON decision_items (symbol);
-- 26
CREATE TABLE llm_calls (
  id INTEGER PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES agent_runs (run_id),
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  model_served TEXT,
  status TEXT NOT NULL,
  stop_reason TEXT,
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  input_tokens INTEGER NOT NULL CHECK (input_tokens >= 0),
  output_tokens INTEGER NOT NULL CHECK (output_tokens >= 0),
  cache_read_tokens INTEGER NOT NULL CHECK (cache_read_tokens >= 0),
  cache_write_tokens INTEGER NOT NULL CHECK (cache_write_tokens >= 0),
  cost_usd_micros INTEGER NOT NULL CHECK (cost_usd_micros >= 0),
  latency_ms INTEGER NOT NULL CHECK (latency_ms >= 0),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT NOT NULL CHECK (length(finished_at) = 27),
  http_status INTEGER,
  request_id TEXT,
  error_code TEXT,
  error_text TEXT,
  prompt_version TEXT NOT NULL REFERENCES prompt_versions (version),
  schema_version TEXT NOT NULL,
  request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
  user_text TEXT NOT NULL,
  response_text TEXT
) STRICT;
CREATE INDEX ix_llm_calls_run ON llm_calls (run_id, id);
-- 27
CREATE TABLE decision_outcomes (
  id INTEGER PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES decision_items (item_id),
  horizon TEXT NOT NULL CHECK (horizon IN ('15m','60m','close','1d','3d')),
  ref_price INTEGER NOT NULL CHECK (ref_price > 0),
  price INTEGER NOT NULL CHECK (price > 0),
  ret_pct TEXT NOT NULL,
  net_ret_pct TEXT NOT NULL,
  labelled_at TEXT NOT NULL CHECK (length(labelled_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_decision_outcomes_key ON decision_outcomes (item_id, horizon);
-- 28
CREATE TABLE daily_reports (
  trade_date TEXT PRIMARY KEY CHECK (length(trade_date) = 10),
  blocks_json TEXT NOT NULL CHECK (json_valid(blocks_json)),
  generated_at TEXT NOT NULL CHECK (length(generated_at) = 27)
) STRICT;
-- 29
CREATE TABLE order_intents (
  intent_id TEXT PRIMARY KEY,
  source TEXT NOT NULL CHECK (source IN ('AGENT','STOP','MANUAL','EOD','RECOVERY')),
  purpose TEXT NOT NULL CHECK (purpose IN ('ENTRY','EXIT_DISCRETIONARY','EXIT_PROTECTIVE','EXIT_MANUAL','EXIT_EOD')),
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  state TEXT NOT NULL CHECK (state IN ('RISK_REJECTED','AWAITING_APPROVAL','APPROVED','DENIED','EXPIRED','CANCELED','SHADOWED','SUBMITTING','DONE')),
  result TEXT CHECK (result IN ('FILLED','PARTIALLY_FILLED','UNFILLED','BROKER_REJECTED','NOT_SENT')),
  state_reason TEXT,
  requested_qty INTEGER CHECK (requested_qty > 0),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  size_bucket TEXT,
  conviction TEXT,
  stop_loss_pct TEXT,
  take_profit_pct TEXT,
  expected_move_pct TEXT,
  max_hold_days INTEGER CHECK (max_hold_days >= 0),
  price_style TEXT NOT NULL CHECK (price_style IN ('MARKETABLE_LIMIT','PASSIVE_LIMIT','EXIT_NORMAL','EXIT_URGENT')),
  price_policy_json TEXT CHECK (json_valid(price_policy_json)),
  ref_price INTEGER CHECK (ref_price > 0),
  reserved_cash_krw INTEGER NOT NULL,
  reserved_qty INTEGER NOT NULL,
  requires_approval INTEGER NOT NULL CHECK (requires_approval IN (0,1)),
  valid_until TEXT NOT NULL CHECK (length(valid_until) = 27),
  run_id TEXT,
  decision_item_id TEXT,
  position_id TEXT,
  rationale_ko TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (reserved_cash_krw >= 0 AND reserved_qty >= 0),
  CHECK ((purpose = 'ENTRY') = (side = 'BUY')),
  CHECK ((state = 'DONE') = (result IS NOT NULL)),
  CHECK (side = 'SELL' OR reserved_qty = 0),
  CHECK (side = 'BUY' OR reserved_cash_krw = 0),
  CHECK (state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING') OR (reserved_cash_krw = 0 AND reserved_qty = 0))
) STRICT;
CREATE INDEX ix_order_intents_open ON order_intents (valid_until) WHERE state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING');
CREATE INDEX ix_order_intents_run ON order_intents (run_id) WHERE run_id IS NOT NULL;
-- 30
CREATE TABLE risk_verdicts (
  id INTEGER PRIMARY KEY,
  intent_id TEXT NOT NULL REFERENCES order_intents (intent_id),
  stage TEXT NOT NULL CHECK (stage IN ('GATE','PRESUBMIT')),
  seq INTEGER NOT NULL CHECK (seq >= 1),
  decision TEXT NOT NULL CHECK (decision IN ('APPROVE','APPROVE_REDUCED','REJECT')),
  reason_code TEXT,
  rules_json TEXT NOT NULL CHECK (json_valid(rules_json)),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  price_policy_json TEXT CHECK (json_valid(price_policy_json)),
  size_binding TEXT,
  requires_approval INTEGER NOT NULL CHECK (requires_approval IN (0,1)),
  stop_loss_pct TEXT,
  take_profit_pct TEXT,
  cost_pct TEXT,
  est_cost_krw INTEGER CHECK (est_cost_krw >= 0),
  halt_reason TEXT,
  evaluated_at TEXT NOT NULL CHECK (length(evaluated_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_risk_verdicts_key ON risk_verdicts (intent_id, stage, seq);
-- 31
CREATE TABLE approvals (
  approval_no INTEGER PRIMARY KEY,
  approval_id TEXT NOT NULL,
  intent_id TEXT NOT NULL REFERENCES order_intents (intent_id),
  run_id TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending','approved','denied','expired','canceled')),
  nonce TEXT NOT NULL,
  summary_ko TEXT NOT NULL,
  est_cost_krw INTEGER NOT NULL CHECK (est_cost_krw >= 0),
  requested_at TEXT NOT NULL CHECK (length(requested_at) = 27),
  expires_at TEXT NOT NULL CHECK (length(expires_at) = 27),
  resolved_at TEXT CHECK (length(resolved_at) = 27),
  resolved_by TEXT,
  note TEXT,
  CHECK (expires_at > requested_at),
  CHECK ((status = 'pending') = (resolved_at IS NULL))
) STRICT;
CREATE UNIQUE INDEX ux_approvals_id ON approvals (approval_id);
CREATE UNIQUE INDEX ux_approvals_intent ON approvals (intent_id);
CREATE INDEX ix_approvals_pending ON approvals (approval_no) WHERE status = 'pending';
-- 32
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  client_key TEXT NOT NULL,
  intent_id TEXT NOT NULL REFERENCES order_intents (intent_id),
  seq INTEGER NOT NULL CHECK (seq >= 1),
  replaces_order_id INTEGER REFERENCES orders (id),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  order_type TEXT NOT NULL CHECK (order_type IN ('LIMIT','MARKET')),
  qty INTEGER NOT NULL CHECK (qty > 0),
  limit_price INTEGER CHECK (limit_price > 0),
  purpose TEXT NOT NULL CHECK (purpose IN ('ENTRY','EXIT_DISCRETIONARY','EXIT_PROTECTIVE','EXIT_MANUAL','EXIT_EOD')),
  state TEXT NOT NULL CHECK (state IN ('PENDING_SUBMIT','SUBMITTING','SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING','UNKNOWN','FILLED','CANCELED','REJECTED','EXPIRED','NOT_SENT')),
  state_reason TEXT,
  reject_code TEXT,
  attribution TEXT CHECK (attribution IN ('certain','adopted','ambiguous','late_adopted')),
  needs_operator INTEGER NOT NULL CHECK (needs_operator IN (0,1)),
  broker_order_no TEXT,
  hint_order_no TEXT,
  filled_qty INTEGER NOT NULL CHECK (filled_qty >= 0),
  filled_amount_krw INTEGER NOT NULL CHECK (filled_amount_krw >= 0),
  canceled_qty INTEGER NOT NULL CHECK (canceled_qty >= 0),
  fee_krw INTEGER NOT NULL CHECK (fee_krw >= 0),
  tax_krw INTEGER NOT NULL CHECK (tax_krw >= 0),
  fee_tax_source TEXT NOT NULL CHECK (fee_tax_source IN ('estimated','broker','missing')),
  not_sent_resends INTEGER NOT NULL CHECK (not_sent_resends IN (0,1)),
  reauth_resend_used INTEGER NOT NULL CHECK (reauth_resend_used IN (0,1)),
  reprice_count INTEGER NOT NULL CHECK (reprice_count >= 0),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  sent_at TEXT CHECK (length(sent_at) = 27),
  acked_at TEXT CHECK (length(acked_at) = 27),
  closed_at TEXT CHECK (length(closed_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (filled_qty + canceled_qty <= qty),
  CHECK ((purpose = 'ENTRY') = (side = 'BUY')),
  CHECK ((order_type = 'LIMIT') = (limit_price IS NOT NULL)),
  CHECK (NOT (side = 'BUY' AND order_type = 'MARKET')),
  CHECK (state <> 'FILLED' OR filled_qty = qty),
  CHECK (state <> 'CANCELED' OR filled_qty + canceled_qty = qty),
  CHECK (state <> 'PENDING_SUBMIT' OR (broker_order_no IS NULL AND filled_qty = 0)),
  CHECK (filled_qty > 0 OR filled_amount_krw = 0)
) STRICT;
CREATE UNIQUE INDEX ux_orders_client_key ON orders (client_key);
CREATE UNIQUE INDEX ux_orders_broker_no ON orders (trade_date, broker_order_no) WHERE broker_order_no IS NOT NULL;
CREATE UNIQUE INDEX ux_orders_one_live_per_symbol ON orders (symbol)
  WHERE state IN ('PENDING_SUBMIT','SUBMITTING','SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING','UNKNOWN');
CREATE INDEX ix_orders_intent ON orders (intent_id, seq);
CREATE INDEX ix_orders_symbol ON orders (symbol, id);
CREATE INDEX ix_orders_day ON orders (trade_date, id);
-- 33
CREATE TABLE order_actions (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders (id),
  action TEXT NOT NULL CHECK (action IN ('CANCEL')),
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  reason TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('PENDING','SENDING','ACKED','REJECTED','UNKNOWN','NOT_SENT','CONFIRMED','MOOT')),
  broker_order_no TEXT,
  result_code TEXT,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  sent_at TEXT CHECK (length(sent_at) = 27),
  closed_at TEXT CHECK (length(closed_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_order_actions_attempt ON order_actions (order_id, attempt);
-- 34
CREATE TABLE fills (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders (id),
  kind TEXT NOT NULL CHECK (kind IN ('EXEC','ADJ')),
  cum_qty_after INTEGER NOT NULL CHECK (cum_qty_after >= 0),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  price INTEGER CHECK (price > 0),
  amount_krw INTEGER NOT NULL,
  broker_exec_no TEXT,
  source TEXT NOT NULL CHECK (source IN ('ws','rest','recovery','rest_trueup','eod_audit')),
  price_estimated INTEGER NOT NULL CHECK (price_estimated IN (0,1)),
  fee_krw INTEGER NOT NULL,
  tax_krw INTEGER NOT NULL,
  fee_tax_source TEXT NOT NULL CHECK (fee_tax_source IN ('estimated','broker','missing')),
  realized_pnl_krw INTEGER,
  executed_at TEXT NOT NULL CHECK (length(executed_at) = 27),
  recorded_at TEXT NOT NULL CHECK (length(recorded_at) = 27),
  CHECK ((kind = 'EXEC' AND qty > 0 AND price IS NOT NULL AND cum_qty_after >= qty
          AND amount_krw >= 0 AND fee_krw >= 0 AND tax_krw >= 0)
      OR (kind = 'ADJ' AND qty = 0))
) STRICT;
CREATE UNIQUE INDEX ux_fills_cum ON fills (order_id, cum_qty_after) WHERE kind = 'EXEC';
CREATE UNIQUE INDEX ux_fills_exec_no ON fills (order_id, broker_exec_no) WHERE broker_exec_no IS NOT NULL;
CREATE UNIQUE INDEX ux_fills_adj ON fills (order_id) WHERE kind = 'ADJ';
CREATE INDEX ix_fills_order ON fills (order_id, id);
-- 35
CREATE TABLE foreign_orders (
  id INTEGER PRIMARY KEY,
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  broker_order_no TEXT NOT NULL,
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  side TEXT CHECK (side IN ('BUY','SELL')),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  price INTEGER CHECK (price > 0),
  filled_qty INTEGER NOT NULL CHECK (filled_qty >= 0),
  remaining_qty INTEGER NOT NULL CHECK (remaining_qty >= 0),
  status TEXT NOT NULL CHECK (status IN ('OPEN','CLOSED','ADOPTED')),
  suspected_duplicate INTEGER NOT NULL CHECK (suspected_duplicate IN (0,1)),
  adopted_order_id INTEGER,
  first_seen_at TEXT NOT NULL CHECK (length(first_seen_at) = 27),
  last_seen_at TEXT NOT NULL CHECK (length(last_seen_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_foreign_orders_no ON foreign_orders (trade_date, broker_order_no);
-- 36
CREATE TABLE positions (
  symbol TEXT PRIMARY KEY CHECK (length(symbol) = 6),
  position_id TEXT NOT NULL,
  qty INTEGER NOT NULL CHECK (qty >= 0),
  cost_basis_krw INTEGER NOT NULL CHECK (cost_basis_krw >= 0),
  avg_cost TEXT NOT NULL,
  buy_fee_pool_krw INTEGER NOT NULL CHECK (buy_fee_pool_krw >= 0),
  realized_pnl_today_krw INTEGER NOT NULL,
  realized_trade_date TEXT CHECK (length(realized_trade_date) = 10),
  origin TEXT NOT NULL CHECK (origin IN ('AGENT','EXTERNAL')),
  broker_qty INTEGER CHECK (broker_qty >= 0),
  broker_sellable_qty INTEGER CHECK (broker_sellable_qty >= 0),
  broker_seen_at TEXT CHECK (length(broker_seen_at) = 27),
  opened_at TEXT CHECK (length(opened_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (qty > 0 OR (cost_basis_krw = 0 AND buy_fee_pool_krw = 0))
) STRICT;
-- 37
CREATE TABLE position_plans (
  position_id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL REFERENCES positions (symbol),
  state TEXT NOT NULL CHECK (state IN ('ACTIVE','EXITING','CLOSED')),
  plan_version INTEGER NOT NULL CHECK (plan_version >= 1),
  origin TEXT NOT NULL CHECK (origin IN ('decision','default','manual')),
  stop_price INTEGER NOT NULL CHECK (stop_price > 0),
  stop_kind TEXT NOT NULL CHECK (stop_kind IN ('initial','tightened','breakeven','trailing')),
  tp_price INTEGER CHECK (tp_price > 0),
  high_water INTEGER CHECK (high_water > 0),
  time_stop_date TEXT CHECK (length(time_stop_date) = 10),
  entry_cost_pct TEXT,
  thesis_ko TEXT,
  invalidation_ko TEXT,
  opened_at TEXT NOT NULL CHECK (length(opened_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (tp_price IS NULL OR tp_price > stop_price)
) STRICT;
CREATE INDEX ix_position_plans_live ON position_plans (symbol) WHERE state IN ('ACTIVE','EXITING');
-- 38
CREATE TABLE position_plan_events (
  id INTEGER PRIMARY KEY,
  source_key TEXT NOT NULL,
  position_id TEXT NOT NULL REFERENCES position_plans (position_id),
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  plan_version INTEGER NOT NULL CHECK (plan_version >= 1),
  kind TEXT NOT NULL,
  stop_price_before INTEGER CHECK (stop_price_before > 0),
  stop_price_after INTEGER CHECK (stop_price_after > 0),
  stop_kind TEXT CHECK (stop_kind IN ('initial','tightened','breakeven','trailing')),
  tp_price_after INTEGER CHECK (tp_price_after > 0),
  note_ko TEXT,
  at TEXT NOT NULL CHECK (length(at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_position_plan_events_key ON position_plan_events (source_key);
CREATE INDEX ix_position_plan_events_plan ON position_plan_events (position_id, id);
-- 39
CREATE TABLE account_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reconcile_id INTEGER REFERENCES reconcile_runs (id),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  broker_as_of TEXT NOT NULL CHECK (length(broker_as_of) = 27),
  deposit_krw INTEGER NOT NULL,
  orderable_krw INTEGER NOT NULL,
  orderable_cash_only_krw INTEGER NOT NULL,
  d2_estimated_krw INTEGER,
  unsettled_debt_krw INTEGER NOT NULL CHECK (unsettled_debt_krw >= 0),
  holdings_json TEXT NOT NULL CHECK (json_valid(holdings_json)),
  equity_krw INTEGER NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
CREATE INDEX ix_account_snapshots_day ON account_snapshots (trade_date, id);
-- 40
CREATE TABLE equity_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL CHECK (length(at) = 27),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  equity_krw INTEGER NOT NULL,
  cash_krw INTEGER NOT NULL,
  exposure_krw INTEGER NOT NULL CHECK (exposure_krw >= 0),
  realized_today_krw INTEGER NOT NULL,
  unrealized_krw INTEGER NOT NULL
) STRICT;
CREATE INDEX ix_equity_snapshots_at ON equity_snapshots (at);
CREATE INDEX ix_equity_snapshots_day ON equity_snapshots (trade_date, id);
CREATE INDEX ix_equity_snapshots_equity ON equity_snapshots (equity_krw);
-- 41
CREATE TABLE reconcile_runs (
  id INTEGER PRIMARY KEY,
  scope TEXT NOT NULL CHECK (scope IN ('ORDERS','POSITIONS','FULL','EOD')),
  trigger TEXT NOT NULL,
  outcome TEXT CHECK (outcome IN ('CLEAN','HEALED','BLOCKING','FAILED')),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT CHECK (length(finished_at) = 27),
  calls INTEGER NOT NULL CHECK (calls >= 0),
  diffs INTEGER NOT NULL CHECK (diffs >= 0),
  error TEXT,
  CHECK ((outcome IS NULL) = (finished_at IS NULL))
) STRICT;
CREATE INDEX ix_reconcile_runs_running ON reconcile_runs (id) WHERE outcome IS NULL;
-- 42
CREATE TABLE reconcile_diffs (
  id INTEGER PRIMARY KEY,
  reconcile_id INTEGER NOT NULL REFERENCES reconcile_runs (id),
  code TEXT NOT NULL,
  severity TEXT NOT NULL CHECK (severity IN ('info','warning','blocking')),
  symbol TEXT CHECK (length(symbol) = 6),
  order_id INTEGER,
  ledger_json TEXT CHECK (json_valid(ledger_json)),
  broker_json TEXT CHECK (json_valid(broker_json)),
  action TEXT CHECK (action IN ('healed','blocked','halted','recorded')),
  confirmed INTEGER NOT NULL CHECK (confirmed >= 1),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  resolved_at TEXT CHECK (length(resolved_at) = 27),
  resolved_by TEXT
) STRICT;
CREATE INDEX ix_reconcile_diffs_open ON reconcile_diffs (id) WHERE resolved_at IS NULL;
CREATE INDEX ix_reconcile_diffs_run ON reconcile_diffs (reconcile_id, id);
-- 43
CREATE TABLE ledger_adjustments (
  id INTEGER PRIMARY KEY,
  reconcile_id INTEGER REFERENCES reconcile_runs (id),
  kind TEXT NOT NULL CHECK (kind IN ('POSITION_QTY','AVG_COST','CASH','EXTERNAL_POSITION')),
  symbol TEXT CHECK (length(symbol) = 6),
  delta_qty INTEGER NOT NULL,
  delta_krw INTEGER NOT NULL,
  before_json TEXT CHECK (json_valid(before_json)),
  after_json TEXT CHECK (json_valid(after_json)),
  reason TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
-- 44
CREATE TABLE daily_summaries (
  trade_date TEXT PRIMARY KEY CHECK (length(trade_date) = 10),
  start_equity_krw INTEGER NOT NULL,
  end_equity_krw INTEGER NOT NULL,
  realized_pnl_krw INTEGER NOT NULL,
  unrealized_pnl_krw INTEGER NOT NULL,
  fees_krw INTEGER NOT NULL CHECK (fees_krw >= 0),
  taxes_krw INTEGER NOT NULL CHECK (taxes_krw >= 0),
  turnover_krw INTEGER NOT NULL CHECK (turnover_krw >= 0),
  n_entries INTEGER NOT NULL CHECK (n_entries >= 0),
  n_exits INTEGER NOT NULL CHECK (n_exits >= 0),
  n_round_trips INTEGER NOT NULL CHECK (n_round_trips >= 0),
  n_wins INTEGER NOT NULL CHECK (n_wins >= 0),
  n_losses INTEGER NOT NULL CHECK (n_losses >= 0),
  max_drawdown_pct TEXT,
  llm_cost_usd_micros INTEGER NOT NULL CHECK (llm_cost_usd_micros >= 0),
  n_cycles INTEGER NOT NULL CHECK (n_cycles >= 0),
  n_llm_calls INTEGER NOT NULL CHECK (n_llm_calls >= 0),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27)
) STRICT;
-- 45
CREATE TABLE quotes_latest (
  symbol TEXT PRIMARY KEY CHECK (length(symbol) = 6),
  price INTEGER NOT NULL CHECK (price > 0),
  prev_close INTEGER CHECK (prev_close > 0),
  change_pct TEXT,
  volume INTEGER CHECK (volume >= 0),
  turnover_krw INTEGER CHECK (turnover_krw >= 0),
  at TEXT NOT NULL CHECK (length(at) = 27),
  received_at TEXT NOT NULL CHECK (length(received_at) = 27),
  source TEXT NOT NULL CHECK (source IN ('ws','rest')),
  rev INTEGER NOT NULL CHECK (rev >= 0)
) STRICT, WITHOUT ROWID;
CREATE INDEX ix_quotes_latest_rev ON quotes_latest (rev);
-- 46
CREATE TABLE bars (
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  interval TEXT NOT NULL CHECK (interval IN ('1m','1d')),
  start_at TEXT NOT NULL CHECK (length(start_at) = 27),
  open INTEGER NOT NULL CHECK (open > 0),
  high INTEGER NOT NULL CHECK (high > 0),
  low INTEGER NOT NULL CHECK (low > 0),
  close INTEGER NOT NULL CHECK (close > 0),
  volume INTEGER NOT NULL CHECK (volume >= 0),
  turnover_krw INTEGER CHECK (turnover_krw >= 0),
  complete INTEGER NOT NULL CHECK (complete IN (0,1)),
  PRIMARY KEY (symbol, interval, start_at),
  CHECK (low <= open AND open <= high AND low <= close AND close <= high)
) STRICT, WITHOUT ROWID;
CREATE INDEX ix_bars_prune ON bars (interval, start_at);
-- 47
CREATE TABLE broker_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL CHECK (length(at) = 27),
  api_id TEXT NOT NULL,
  lane TEXT NOT NULL CHECK (lane IN ('quote','account','order','auth')),
  order_id INTEGER,
  action_id INTEGER,
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  delivery TEXT NOT NULL CHECK (delivery IN ('NOT_SENT','AMBIGUOUS','RESPONDED')),
  http_status INTEGER,
  broker_code TEXT,
  error_kind TEXT,
  elapsed_ms INTEGER NOT NULL CHECK (elapsed_ms >= 0),
  request_json TEXT,
  response_text TEXT
) STRICT;
CREATE INDEX ix_broker_calls_order ON broker_calls (order_id, id) WHERE order_id IS NOT NULL;
CREATE INDEX ix_broker_calls_at ON broker_calls (at);
-- 48
CREATE TABLE ws_raw_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  received_at TEXT NOT NULL CHECK (length(received_at) = 27),
  conn_seq INTEGER NOT NULL CHECK (conn_seq >= 0),
  frame_type TEXT NOT NULL,
  item TEXT,
  order_id INTEGER,
  payload TEXT NOT NULL
) STRICT;
CREATE INDEX ix_ws_raw_events_at ON ws_raw_events (received_at);
-- 49
CREATE TABLE conformance_runs (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('sim','mock','prod')),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT NOT NULL CHECK (length(finished_at) = 27),
  passed INTEGER NOT NULL CHECK (passed >= 0),
  failed INTEGER NOT NULL CHECK (failed >= 0),
  skipped INTEGER NOT NULL CHECK (skipped >= 0),
  artifact_id INTEGER
) STRICT;
-- 50
CREATE TABLE conformance_findings (
  id INTEGER PRIMARY KEY,
  conformance_id INTEGER NOT NULL REFERENCES conformance_runs (id),
  probe_id TEXT NOT NULL,
  passed INTEGER CHECK (passed IN (0,1)),
  detail TEXT,
  suggested_switch TEXT,
  suggested_value TEXT
) STRICT;
CREATE INDEX ix_conformance_findings_run ON conformance_findings (conformance_id, probe_id);
```

### 3.3 읽는 법

- 모델에 없는 컬럼: `instruments.updated_at`, `market_calendar_years.updated_at`, `market_days.{year, source, updated_at, updated_by}`, `fee_schedules.{id, created_at}`, `tax_schedules.{id, created_at}`, `context_snapshots.created_at`, `account_snapshots.{reconcile_id, trade_date, created_at}`, `daily_summaries.updated_at`, `quotes_latest.rev`, `risk_verdicts.{id, seq}`, `conformance_findings.{id, conformance_id}`, 그리고 대리 키 `id`(`scheduler_runs`, `process_starts`, `decision_outcomes`, `foreign_orders`, `position_plan_events`, `equity_snapshots`, `trading_state`). 모델에 있고 컬럼이 없는 것은 `AccountSnapshot.complete` 하나다(7.7절).
- `ux_fee_schedules_key`는 표현식 인덱스다(`side`가 `NULL`인 "양쪽" 행도 유일해야 한다). `ix_orders_intent`는 일부러 유일 인덱스가 아니다 — `(intent_id, seq)`의 유일성은 `client_key`(`{intent_id}:{seq}`)의 `ux_orders_client_key`가 보장하고, 충돌 이름이 하나로 정해져야 `DuplicateKeyError.constraint`가 모호하지 않다.
- 부분 인덱스 `ux_orders_one_live_per_symbol`, `ix_order_intents_open`, `ix_agent_runs_open`, `ix_position_plans_live`의 리터럴 목록은 각각 `LIVE_ORDER_STATES`, `OPEN_INTENT_STATES`, 종결이 아닌 `RunStatus`, `PlanState`의 `ACTIVE`·`EXITING`이다. 이 집합이 core에서 바뀌면 `0002_*.sql`이 인덱스를 다시 만들어야 한다(10.1절 `test_partial_index_literals_match_transitions`가 어긋남을 잡는다).
- `ix_orders_symbol`, `ix_decision_items_symbol`은 `api.md` 5절의 읽기 모델(R6·R7)과 `OrderFilter.symbol` 쪽 읽기를 위한 것이다. `ix_events_ts`, `ix_notifications_created`, `ix_scheduler_runs_started`, `ix_auth_sessions_expires`, `ix_equity_snapshots_at`, `ix_bars_prune`, `ix_ws_raw_events_at`, `ix_broker_calls_at`은 보존 정리(8.3절)용이다. `ix_equity_snapshots_equity`는 `peak_equity_krw()`(리스크의 낙폭 판정이 매번 부른다)의 `max()`를 인덱스 끝에서 읽게 한다.
- `order_actions.attempt`는 그 주문 안의 일련번호이고 보내지 못한 시도도 번호를 쓴다. **DDL에 상한을 두지 않는다**: 재시도 상한은 실행 서비스가 전송된 시도만 세어 지키고, kill·선점·운영자·마감 취소는 그 상한을 다 쓴 주문에도 새로 나간다(아키텍처 5.10절). 여기서 막으면 취소의 선기록이 실패해 취소가 나가지 못한다. 번호의 유일성은 `ux_order_actions_attempt`가 지킨다.
- 스키마에 트리거·뷰가 없다. `sqlite_sequence`는 `AUTOINCREMENT`가 만드는 내부 표이고 50개에 들지 않는다.

## 4. W0-03 — 마이그레이션과 시드 (`storage/migrate.py`, `storage/seeds/*`, `storage/schema_snapshot.sql`)

`migrate.py`는 **동기** 모듈이다. 표준 `sqlite3`만 쓰고 `aiosqlite`·`sqlreg`를 import하지 않는다(import 규칙 4.3절). `migrate()`를 부르는 곳은 CLI의 `migrate`, `storage/backup.py`의 복원(CLI `restore`), `app/simday.py`의 `prepare_run_dir`(가상 하루의 실행 디렉터리), `app/trader.py`의 `migrate_ledger`(`ops.md` 8.1절), `testkit/db.py`뿐이고, `import_reference()`는 CLI의 `calendar import`만 부른다. CLI의 세 명령은 프로필 락을 쥐고 부른다(가정 O-1). 가상 하루와 테스트는 자기만 쓰는 디렉터리에 새 원장을 만들므로 락을 쥐지 않는다. 데이터 파일(`migrations/*.sql`, `seeds/*.json`, `schema_snapshot.sql`)은 `importlib.resources.files("kiwoom_agent.storage")`로 읽는다(휠에 들어간다, 가정 T-6).

### 4.1 공개 이름

```python
EXPECTED_TABLES: Final[tuple[str, ...]]      # 3.2절 순서의 50개 이름
WAL_RETRIES: Final = 50

@dataclass(frozen=True, slots=True)
class MigrationFile:   version: int; name: str; sql: str; checksum: str    # checksum = 본문(CRLF→LF)의 sha256
@dataclass(frozen=True, slots=True)
class MigrateReport:
    profile: str; ledger_path: Path; created: bool; version_before: int; version_after: int
    applied: tuple[int, ...]; pre_backup: Path | None; seeded: Mapping[str, int]   # 테이블 → 쓴 행 수
@dataclass(frozen=True, slots=True)
class ImportReport:    kind: str; years: tuple[int, ...]; days: int; fees: int; taxes: int

def load_migrations() -> tuple[MigrationFile, ...]                       # ContractError: 이름·번호·금지 토큰(4.3절)
def migrate(settings: CommonSettings, *, wall: WallClock, ids: IdFactory) -> MigrateReport
def verify_schema(*, user_version: int, applied: Sequence[tuple[int, str]], tables: Collection[str]) -> None
def assert_schema(conn: sqlite3.Connection) -> None                      # 읽어서 verify_schema
def dump_schema(conn: sqlite3.Connection) -> str
def load_seeds(conn: sqlite3.Connection, *, now_text: str) -> Mapping[str, int]
def import_reference(settings: CommonSettings, path: Path, *, wall: WallClock, actor: str) -> ImportReport
def read_universe_seed() -> tuple[str, ...]
```

오류: `SchemaMismatchError`(버전·체크섬·테이블 불일치, 더 새 원장), `ConfigError`(다른 프로필의 원장, 가져오기 파일의 내용 오류 — `problems`에 전부 나열), `LedgerUnavailableError`(파일·잠금), `StorageError`(마이그레이션 문장 실패, 사전 백업 실패), `ContractError`(패키지에 든 파일이 규칙을 어김). 전부 동기 함수이고 스레드 안전하지 않다.

### 4.2 `migrate()` 절차

1. `settings.profile_dir`, `backups_dir`, `reports_dir`, `conformance_dir`를 만든다(`parents=True, exist_ok=True`). `conformance_dir`는 0700이다(증권사와 주고받은 원문이 담긴다 — `ops.md` 10.3절의 캡처. 이미 있는 디렉터리의 권한은 나중의 `mkdir`가 좁히지 않는다).
2. `files = load_migrations()`. 마지막 버전이 `about.SCHEMA_VERSION`과 다르면 `ContractError`.
3. `sqlite3.connect(str(settings.ledger_path), isolation_level=None)`(없으면 만든다. 원장을 만드는 유일한 자리) → `PRAGMA busy_timeout = <SQLITE_BUSY_TIMEOUT_MS>`. 강제 종료가 남긴 `-wal`이 있으면 `SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE`를 켠다(SQLite는 마지막 연결이 닫힐 때 그것을 주 파일에 합치고 지운다. 읽기만 하고 거부해도 그렇다).
4. **읽기만으로 판정한 다음에 바꾸기 시작한다. 거부하는 원장은 한 바이트도 바꾸지 않는다.**
   - 판정: `current = PRAGMA user_version`. `current > SCHEMA_VERSION` → `SchemaMismatchError(expected=SCHEMA_VERSION, found=current)`(내리지 않는다). `current > 0`이면 `schema_migrations`의 `(version, checksum)`이 파일과 같은지 본다(다르면 `SchemaMismatchError`). `current == SCHEMA_VERSION`이면 테이블 목록까지 `verify_schema`로 본다. `current == 0`인데 사용자 테이블이 있으면 `SchemaMismatchError(found=None)`. `current > 0`이고 `kv`의 `meta/profile`이 있는데 `settings.profile`과 다르면 `ConfigError`.
   - 받아들인 뒤: 3단계에서 켠 설정을 끈다 → `PRAGMA journal_mode=WAL`을 `SQLITE_BUSY`인 동안 최대 `WAL_RETRIES`번 되풀이한다(첫 시도부터 `busy_timeout`이 지나면 그만둔다. 이 PRAGMA는 쓰는 상대를 기다리지 않고 바로 실패하므로 시도 사이에 `BEGIN IMMEDIATE`·`ROLLBACK`으로 기다린다). 답이 `wal`이 아니면 `LedgerUnavailableError` → `PRAGMA synchronous=FULL` → `PRAGMA foreign_keys=OFF`(트랜잭션 밖에서).
5. `0 < current < SCHEMA_VERSION`이면 **사전 백업**: `Connection.backup()`으로 `backups/pre-migrate-v<current>-<YYYYMMDDTHHMMSSZ>.sqlite3.tmp` → 그 파일에서 `PRAGMA integrity_check`가 `ok` → `PRAGMA journal_mode=DELETE` → `os.replace`. 실패하면 `StorageError`로 멈춘다(마이그레이션하지 않는다).
6. 밀린 파일마다: `BEGIN IMMEDIATE` → 파일을 `sqlite3.complete_statement`로 문장 단위로 잘라 차례로 `execute`(`executescript`는 열린 트랜잭션을 먼저 커밋하므로 쓰지 않는다) → `INSERT INTO schema_migrations (version, name, checksum, applied_at)` → `PRAGMA user_version = <n>`(리터럴. 트랜잭션에 포함된다) → `PRAGMA foreign_key_check`가 빈 결과 → `COMMIT`. 예외면 `ROLLBACK` 후 `StorageError`(원장은 이전 버전 그대로).
7. `PRAGMA foreign_keys=ON`으로 되돌린 뒤(이후의 kv·시드 쓰기는 FK 검사를 받는다), 한 트랜잭션으로 `kv` 메타: `meta/profile`(`settings.profile`), `meta/ledger_id`(`new_ledger_id(ids)`), `meta/stream_epoch`(`new_stream_epoch(ids)`)를 없을 때만 넣는다(다른 프로필은 4단계가 이미 거부했다). 값은 JSON 문자열이다. `meta/account`는 넣지 않는다(trader의 계좌 확인이 쓴다).
8. 한 트랜잭션으로 `load_seeds(conn, now_text=utc_text(wall.wall_now()))`(4.5절).
9. `assert_schema(conn)` → `PRAGMA wal_checkpoint(TRUNCATE)` → 닫는다. 돌아올 때 연결은 없고 `-wal`은 비었거나 없다(testkit이 주 파일만 복사한다).

다시 실행해도 안전하다: 밀린 것이 없으면 6을 건너뛰고 7~9만 한다(시드는 멱등). trader·api는 마이그레이션하지 않고 검증만 한다(F51, 5.2절).

### 4.3 마이그레이션 규칙

| # | 규칙 |
|---|---|
| M1 | 파일 이름 `NNNN_<snake_case>.sql`, 번호는 `0001`부터 빈틈없이. `SCHEMA_VERSION` = 가장 큰 번호 |
| M2 | 적용된 파일은 고치지 않는다. 체크섬 불일치는 `migrate`와 `Database.open`이 모두 `SchemaMismatchError`로 거부한다 |
| M3 | 파일 하나 = 트랜잭션 하나. 파일 안에 `BEGIN`·`COMMIT`·`ROLLBACK`·`VACUUM`·`PRAGMA`·`ATTACH`·`DETACH`가 있으면 `ContractError`(주석을 뺀 본문에서 낱말 단위로 검사). M5가 허용하는 종류가 아닌 문장도 `ContractError`다(낱말만 보면 `COMMIT`과 같은 `END`, `SAVEPOINT`, 트리거, 뷰가 지나간다) |
| M4 | 앞으로만 간다. 되돌리기는 사전 백업으로의 복원(8.4절)이다 |
| M5 | `0002` 이후에 허용되는 것: `CREATE TABLE`·`CREATE INDEX`·`DROP INDEX`, `ALTER TABLE … ADD COLUMN`(NULL 허용 또는 상수 기본값), 표 다시 만들기(새 표 → 복사 → `DROP` → `RENAME`), 리터럴 값으로 채우기. 3.1절의 규약(`STRICT`, 이름 있는 인덱스, 시각 함수 금지)을 따른다 |
| M6 | 스키마를 바꾸는 변경은 한 묶음이다: `0002_*.sql` + `EXPECTED_TABLES` + `schema_snapshot.sql` + `sqlreg.TABLE_OWNER` + `about.SCHEMA_VERSION`. W0-03의 파일은 웨이브 0 뒤 동결이므로 요청 파일(`docs/requests/`)로 steward가 한다(아키텍처 4.5절) |

**남겨 둘 원장이 생기기 전의 예외(한 번뿐이다. 아키텍처 4.5절)**: `order_actions.attempt`의 상한 제거와 `position_plan_events.stop_kind`의 `CHECK`는 `0002`를 만들지 않고 `0001_initial.sql`의 그 두 줄을 3.2절대로 고친다. steward가 두 줄을 한 번에 바꾸고(체크섬이 한 번만 바뀐다), W2-12(주문 저장소)와 W3-10(취소)이 시작되기 전에 끝낸다. 함께 바꾸는 것: `schema_snapshot.sql`(다시 만든다. 방법은 `docs/modules/W0-03.md`), `test_schema.py`(예외 목록 `UNLISTED`를 비우고 10.1절의 `test_cancel_attempts_have_no_ceiling`을 더한다). `SCHEMA_VERSION`은 1 그대로다. `0001`의 체크섬이 바뀌므로 그 전에 만든 개발용 원장은 `SchemaMismatchError`로 거부된다 — 파일을 지우고 `migrate`를 다시 돌린다. 남겨 둘 원장이 하나라도 생긴 뒤에는 M2와 M6에 예외가 없다.

### 4.4 스키마 검증과 스냅샷

`verify_schema`(순수 함수. `Database.open`도 같은 것을 부른다)는 ① `user_version == SCHEMA_VERSION` ② `applied`가 `1..SCHEMA_VERSION`이고 체크섬이 `load_migrations()`와 같다 ③ `sqlite_%`를 뺀 테이블 집합이 `EXPECTED_TABLES`와 같다 — 를 보고, 어긋나면 `SchemaMismatchError(expected=SCHEMA_VERSION, found=<user_version, schema_migrations가 없으면 None>)`.

`dump_schema`: `SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY (type <> 'table'), name`의 각 `sql`을 공백 정규화(`" ".join(sql.split())`)하고 문장마다(마지막 문장도) `;`와 줄바꿈으로 끝내며, 첫 줄에 `-- schema_version: <n>`을 둔다. `schema_snapshot.sql`은 새 원장에 대한 이 출력 그대로이며, 테스트(10.1절)와 계약 테스트(런타임 이미지의 SQLite 3.46)가 바이트 단위로 비교한다.

### 4.5 시드

모든 시드 파일은 UTF-8 JSON이고 최상위에 `"format": 1`과 `"kind"`를 둔다. 비율은 **문자열**(부동소수점 금지), 날짜는 `YYYY-MM-DD`, 시각은 `HH:MM`(KST). 적재는 멱등이고 **운영자가 넣은 것을 덮어쓰지 않는다**.

**(1) `krx_calendar.json`** — `market_calendar_years`, `market_days`

```json
{"format": 1, "kind": "krx_calendar", "defaults": {"open_time": "09:00", "close_time": "15:30"},
 "years": [{"year": 2026, "status": "final", "source": "seed:krx_calendar.json", "verified_on": "2026-12-22",
            "closed":  [{"date": "2026-01-01", "kind": "holiday", "note": "신정"}],
            "special": [{"date": "2026-01-02", "kind": "late_open", "open_time": "10:00", "close_time": "15:30", "note": "증시 개장식"}]}]}
```

- **전개 규칙**: 연도마다 그 해의 **모든 날짜에 한 행**을 만든다(365·366행). 우선순위는 `special`(개장, 적힌 시각) → `closed`(휴장, `kind`는 `holiday`·`year_end_closed`, 시각 없음) → 토·일(`weekend`, 휴장) → 그 밖(`normal`, `defaults`의 시각). `market_day(day)`가 `None`인 것은 그 연도 행이 없을 때뿐이다(F23).
- 검증: 날짜가 그 연도, 목록 안·목록 사이 중복 없음, `closed`는 평일, `special.kind`는 `late_open`·`early_close`·`special`, 각 행이 `MarketDay` 검증을 통과. 어긋나면 `ContractError`(시드) / `ConfigError`(가져오기).
- 적재: 연도 행이 없으면 연도 + 날짜 행을 넣는다(`market_days.source = 'seed'`, `updated_by = 'migrate'`). 있으면 연도 행의 `source`가 `seed`로 시작할 때만 값이 다른 것을 고치고(`projected` → `final` 포함), 날짜 행은 **`source = 'seed'`인 행 가운데 값이 다른 것만** 고친다. `source = 'operator'`인 날짜 행과 `operator`가 가져온 연도는 건드리지 않는다.

| 연도 | `status` | `closed`(평일 휴장) | `special` | 개장일 수 |
|---|---|---|---|---|
| 2026 | `final` | 01-01 신정 · 02-16 설날 연휴 · 02-17 설날 · 02-18 설날 연휴 · 03-02 삼일절 대체 · 05-01 노동절 · 05-05 어린이날 · 05-25 부처님오신날 대체 · 06-03 지방선거 · 07-17 제헌절 · 08-17 광복절 대체 · 09-24 추석 연휴 · 09-25 추석 · 10-05 개천절 대체 · 10-09 한글날 · 12-25 성탄절 · 12-31 연말 휴장(`year_end_closed`) — 17일 | 01-02 `late_open` 10:00~15:30 · 11-19 `special` 10:00~16:30(수능) | 244 |
| 2027 | `projected` | 01-01 신정 · 02-08 설날 연휴 · 02-09 설날 대체 · 03-01 삼일절 · 05-03 노동절 대체(미확정) · 05-05 어린이날 · 05-13 부처님오신날 · 07-19 제헌절 대체 · 08-16 광복절 대체 · 09-14 추석 연휴 · 09-15 추석 · 09-16 추석 연휴 · 10-04 개천절 대체 · 10-11 한글날 대체 · 12-27 성탄절 대체 · 12-31 연말 휴장(`year_end_closed`) — 16일 | 01-04 `late_open` 10:00~15:30 · 11-18 `special` 10:00~16:30(수능 예상) | 245 |

출처는 `docs/research/m1_krx_market_rules.md` 11~13절이다. 2027년은 운영자가 확정본을 `calendar import`로 넣어 `final`로 바꾼다(아키텍처 19.3절). `verified_on`은 2026년 `2026-12-22`, 2027년 `null`.

**(2) `fee_tax.json`** — `fee_schedules`, `tax_schedules`

```json
{"format": 1, "kind": "fee_tax",
 "fees":  [{"env": "mock", "instrument_class": "STOCK", "side": null, "rate": "0.0035", "rounding": "floor",
            "round_unit": 10, "min_fee_krw": 0, "effective_from": "2026-01-01", "effective_to": null,
            "source": "seed", "confidence": "recall"}],
 "taxes": [{"env": "mock", "market": "KOSPI", "instrument_class": "STOCK", "rate": "0.0020", "round_unit": 1,
            "effective_from": "2026-01-01", "effective_to": "2026-12-31", "source": "seed", "confidence": "verified"}]}
```

| 표 | 행(env × …) | 값 |
|---|---|---|
| 수수료 9행 | `sim`·`mock`·`prod` × `STOCK`·`ETF`·`ETN`, `side = null` | `rate`: `prod` `0.00015`(`recall`), `mock` `0.0035`(`recall`), `sim` `0.0035`(`verified` — 시뮬레이터가 이 값으로 매긴다). 공통: `floor`, `round_unit 10`, `min_fee_krw 0`, `2026-01-01`~`null` |
| 매도세 18행 | `sim`·`mock`·`prod` × `KOSPI`·`KOSDAQ` × `STOCK`·`ETF`·`ETN` | `STOCK` `0.0020`(`verified`), `ETF`·`ETN` `0`(`recall`), `round_unit 1`. 기간: `mock`·`prod`는 `2026-01-01`~`2026-12-31`, `sim`은 `2026-01-01`~`2027-12-31` |

- 2027년의 `mock`·`prod` 매도세율은 **일부러 없다**(확정 전이다). 그 구간은 F24가 다루고(가장 보수적인 알려진 세율 + 매일 `system.config_warning`), 운영자가 `calendar import`로 넣는다(19.3절). `sim`은 가상 세계라 2027년 말까지 둔다(`D_LATE_OPEN` 시나리오).
- 각 행은 `FeeRate`·`TaxRate` 검증을 통과해야 한다. 비율이 `0.01` 이상인 행도 거부한다(퍼센트를 적은 것이다. `"0.35"`는 35%로 읽힌다). 적재는 `INSERT … ON CONFLICT DO NOTHING`(유일 키가 같으면 기존 행 유지 — 시드의 값은 고치지 않고, 바꿀 때는 새 `effective_from` 행을 더한다). `created_at = now_text`.
- 출처: `docs/research/m2_fees_taxes_mock.md`. 모의투자의 실제 매도세 부과 방식은 "needs the official spec"이며 대사의 수수료·세금 보정(ADJ)이 차이를 흡수한다.

**(3) `universe_seed.json`** — 테이블에 싣지 않는다

```json
{"format": 1, "kind": "universe_seed", "as_of": "2026-12-22", "candidates": [{"symbol": "005930", "hint": "삼성전자"}]}
```

`read_universe_seed()`는 형식(`^[0-9A-Z]{6}$`, 중복 없음)을 검사하고 파일 순서의 코드 튜플을 돌려준다. 조립 루트가 읽어 유니버스 구성기에 넘긴다(가정 M-2). `hint`는 사람이 읽는 메모일 뿐 코드가 쓰지 않는다 — 이름·시장·거래 가능 여부는 언제나 종목 마스터에서 오고, 마스터에 없거나 플래그가 붙은 코드는 버려진다. **목록은 기억으로 적은 것**(검증되지 않음)이고 레버리지·인버스 상품은 넣지 않았다:

- KOSPI 40: `005930 000660 373220 207940 005380 000270 068270 105560 055550 035420 035720 051910 006400 005490 012330 028260 066570 003550 096770 034730 015760 032830 086790 316140 033780 017670 030200 009150 010130 011200 012450 329180 042660 034020 010140 003670 018260 259960 036570 090430`
- KOSDAQ 9: `247540 086520 196170 028300 263750 293490 041510 035900 145020`
- ETF 8: `069500 229200 102110 091160 305720 091170 133690 360750`(`AGENT_REGIME_PROXIES` 기본값 두 개 포함)

### 4.6 `import_reference` (`kiwoom-agent calendar import FILE`)

trader가 멈춘 상태에서 CLI가 부른다(프로필 락 보유, 가정 O-1). 원장이 없거나 스키마가 다르면 `SchemaMismatchError`, 다른 프로필의 원장이면 `ConfigError`. 파일의 `kind`로 갈린다. 전부 한 트랜잭션이고, 검증 오류가 하나라도 있으면 아무것도 쓰지 않는다.

| `kind` | 동작 |
|---|---|
| `krx_calendar` | 파일의 연도마다: 연도 행 UPSERT(`status`·`verified_on`은 파일 값, `source = 'operator:' + 파일 이름`) → 그 연도의 `market_days`를 **전부 지우고** 4.5절의 전개 규칙으로 다시 넣는다(`source = 'operator'`, `updated_by = actor`). 이전의 `calendar.set_day` 수정도 대체된다(가져오기는 그 연도 전체의 선언이다) |
| `fee_tax` | `fees`: `source = 'operator'`로 유일 키 UPSERT(유일 키에 `source`가 들어 있어 시드 행은 그대로 남는다. 같은 날짜에 유효한 행 가운데 고르는 것은 `CostPort` 구현이다). `taxes`: 유일 키 `(env, market, instrument_class, effective_from)` UPSERT(`source = 'operator'`) — 시드 행도 대체된다 |

감사 행(`audit_log`)과 운영자 안내는 CLI가 쓴다(가정 O-1). 실행 중인 trader에 대한 하루 단위 수정은 `calendar.set_day` 명령 → `ReferenceRepo.set_market_day`다(7.4절).

## 5. W1-01 — 원장 접근 (`storage/db.py`, `sqlreg.py`, `guard.py`)

### 5.1 연결 역할과 PRAGMA

| `LedgerRole` | 누가 | 쓰기 연결 | 읽기 연결 | tail 연결 | authorizer |
|---|---|---|---|---|---|
| `TRADER` | 락 보유자: `trader`, 멈춘 상태의 `doctor`(브로커 탐침. `--read-only` 탐침도 락을 쥐고 이 역할로 연다 — `ops.md` 10.1절)·`export`·`backup`·`restore` 뒤처리 | O | O | — | 없음 |
| `API` | `api` 프로세스 | O | O | `tail=True`면 O | `WRITE_POLICY[API]` |
| `CLIENT` | 락 없이 명령만 넣는 CLI(trader가 도는 동안의 `backup`·`export` 요청) | O | O | — | `WRITE_POLICY[CLIENT]` |
| `READER` | 읽기만(헬스체크 `app/healthcheck.py`. `doctor --ledger`는 `Database`를 열지 않고 `reporting.invariants`의 표준 `sqlite3` 읽기 전용 연결을 쓴다) | — | O | — | — |

연결은 `await connect("file:<path>?mode=rw", uri=True, isolation_level=None, cached_statements=512)`(읽기·tail은 `mode=ro`)로 열고 `row_factory = sqlite3.Row`를 준다. `mode=rw`는 파일을 만들지 않는다. 연 직후 아래 순서로 한 번씩 실행한다(아키텍처 5.8절의 순서).

| 순서 | 문장 | 쓰기 | 읽기·tail | 확인 |
|---|---|---|---|---|
| 1 | `PRAGMA busy_timeout = <SQLITE_BUSY_TIMEOUT_MS>`(5000) | O | O | — |
| 2 | `PRAGMA journal_mode`(조회만) | O | O | `wal`이 아니면 `SchemaMismatchError`. 바꾸지 않는다 |
| 3 | `PRAGMA synchronous = NORMAL` | O | O | — |
| 4 | `PRAGMA foreign_keys = ON` | O | O | 다시 읽어 1 |
| 5 | `PRAGMA temp_store = MEMORY` | O | O | — |
| 6 | `PRAGMA query_only = ON` | — | O | 다시 읽어 1 |
| 7 | `set_authorizer(make_authorizer(role))` | `API`·`CLIENT`만 | — | 마지막(그 뒤로 PRAGMA는 거부된다) |

내구성 쓰기만 `synchronous`를 잠깐 `FULL`로 올린다(5.3절). 체크포인트 파일의 연결은 이 표와 무관하다(8.5절).

**구속되는 DO / DO NOT** — 연구 색인(`docs/research/INDEX.md` 3장)의 문장 그대로다. 앞의 열하나는 "aiosqlite 0.22.1 / SQLite" 표의 전부이고, 뒤의 넷은 LangGraph·Docker 표에서 원장과 체크포인트 파일에 걸리는 줄이다. 근거 열의 `l6 §3`은 그 색인이 가리키는 연구 노트의 절이다.

| | 원문 | 근거 | 이 문서에서 지키는 자리 |
|---|---|---|---|
| DO | WAL once in the migration step; on every connection `busy_timeout=5000` → `synchronous=NORMAL` → `foreign_keys=ON` | l6 §0, §2 | WAL 전환은 4.2절 4단계 한 곳. 나머지는 위 PRAGMA 표의 순서 |
| DO | `isolation_level=None` and `BEGIN IMMEDIATE` for every write; one write connection + `asyncio.Lock`, one read connection | l6 §3 | 5.1·5.3절. `api`만 꼬리 읽기 연결이 하나 더 있다 |
| DO | Roll back under `asyncio.shield` in `except BaseException`; retry the whole transaction only on `SQLITE_BUSY` | l6 §3.3, §3.4 | 5.3절. `shield`는 태스크를 만들므로 쓰지 않는다. "정착" 규칙이 같은 보장을 낸다(12절 ①) |
| DO | Store time as 27-character UTC text, KRW as INTEGER, rates as TEXT decimals; `STRICT` tables with CHECKs | l6 §6, §7 | 2.1·3.1절 |
| DO | `UNIQUE` idempotency keys (`client_oid`, `exec_id`) and `ON CONFLICT DO NOTHING` + `rowcount` | l6 §11 | Q6. 이 원장에서의 이름은 `ux_orders_client_key`와 `ux_fills_cum`·`ux_fills_exec_no`·`ux_fills_adj`다 |
| DO | Back up with `Connection.backup()` (default pages) or `VACUUM INTO` on a dedicated connection | l6 §9 | 4.2절 5단계, 8.2·8.4절. `VACUUM INTO`는 쓰지 않는다 |
| DO NOT | `await` Kiwoom, Anthropic or Telegram inside a transaction | l6 §0 | 5.3절 "`fn`의 규칙" |
| DO NOT | Share the ledger's write connection with the LangGraph saver: `saver.setup()` committed the open transaction (librarian: re-run, confirmed) | l6 §13 | 8.5절 |
| DO NOT | Copy the DB with `cp`, close a backup target early (segfault), or rely on `journal_size_limit` | l6 §9, §12 | 8.2절. 예외는 현재 원장을 열 수조차 없을 때 보관하는 `.raw*` 사본뿐(8.4절 3단계) |
| DO NOT | Let several processes open a fresh file at once: run one migrate step first | l6 §5 | 4.2절. `Database`는 `mode=rw`라 파일을 만들지 않는다 |
| DO NOT | Use SQL features newer than 3.46 without testing in the image (section 4, C17) | l8 header; section 7 (lib06) | Q11, 가정 T-5 |
| DO | Give the saver its own aiosqlite connection and its own file; close it, or the process hangs at exit | l1 §7.4, §7.5; l6 §13 | 8.5절 |
| DO NOT | Expect pruning helpers: only `adelete_thread` works; the file grows with steps × state and needs `VACUUM` | l1 §7.2, §7.3 | 8.5절. 온라인 `VACUUM`은 하지 않는다(12절의 한계) |
| DO | Mount the data volume read-write even for a reader and open with `file:...?mode=ro` | l8 §5 | 위의 연결 규칙, 가정 D-1 |
| DO NOT | Mount the SQLite volume `:ro`, use `immutable=1`, or put the DB on a shared or network filesystem | l8 §5 | 가정 D-1 |

### 5.2 `Database`

```python
type ConnectFn = Callable[..., Awaitable[aiosqlite.Connection]]     # aiosqlite.connect와 같은 호출 모양

@dataclass(frozen=True, slots=True)
class DbStats:        writes: int; busy_retries: int; failures: int; last_tx_ms: int; max_tx_ms: int
@dataclass(frozen=True, slots=True)
class WalCheckpoint:  busy: bool; log_frames: int; checkpointed_frames: int

BUSY_BACKOFF_S: Final = (0.05, 0.2, 0.8)       # 재시도 k번째 전의 대기(마지막 값 반복)
WAL_CHECKPOINT_BUSY_MS: Final = 250

class Database:                                 # DatabasePort 구현. 조립 루트와 testkit.db만 만든다
    def __init__(self, settings: CommonSettings, *, role: LedgerRole, clock: Clock, wall: WallClock,
                 connect: ConnectFn = aiosqlite.connect, tail: bool = False,
                 self_check: bool = True) -> None: ...          # I/O 없음(조립 루트가 열기 전에 저장소를 엮는다)
    async def open(self) -> None: ...           # 시작 2단계. 두 번 부르면 ContractError
    async def close(self) -> None: ...          # 멱등. 쓰기 락을 얻은 뒤 모든 연결을 닫는다
    @property
    def role(self) -> LedgerRole: ...
    @property
    def path(self) -> Path: ...
    async def write[T](self, fn: Callable[[Tx], Awaitable[T]], *, durable: bool = False,
                       critical: bool = False) -> T: ...
    def reader(self, tx: Tx | None = None, *, tail: bool = False) -> Reader: ...
    def set_fault_listener(self, listener: Callable[[LedgerUnavailableError], None] | None) -> None: ...
    def tx_slow_ms(self) -> int | None: ...     # 지난 호출 뒤 쓰기 트랜잭션의 최대 소요(ms). 없었으면 None. 읽으면 비운다
    def stats(self) -> DbStats: ...
    async def wal_checkpoint(self) -> WalCheckpoint: ...
    async def self_check(self) -> None: ...     # 등록된 문장 전부 EXPLAIN. 문제 있으면 ContractError

def as_database(db: DatabasePort) -> Database: ...   # Database가 아니면 ContractError(테스트·조립용)
```

`open` 절차(오류: `SchemaMismatchError`, `ConfigError`, `LedgerUnavailableError`):

1. `settings.ledger_path`가 파일이 아니면 `SchemaMismatchError(expected=SCHEMA_VERSION, found=None)`.
2. 읽기 연결을 열고 5.1절의 PRAGMA. `PRAGMA user_version`, `schema_migrations`의 `(version, checksum)`(표가 없으면 `found=None`), 테이블 이름을 읽어 `migrate.verify_schema(…)`. `kv`의 `meta/profile`이 `settings.profile`과 다르면 `ConfigError`(F51: 둘 다 종료 코드 78).
3. 제약 이름 지도(5.5절)를 만든다: `pragma_index_list`·`pragma_index_info`로 유일 인덱스마다 `"<table>.<c1>, <table>.<c2>"` → 인덱스 이름.
4. 역할에 따라 쓰기 연결(+ authorizer), `tail=True`면 tail 연결을 연다. `tail=True`인데 역할이 `API`가 아니면 `ContractError`.
5. `self_check=True`면 `self_check()`(읽기 연결에서 `sqlreg.explain_jobs()`를 실행한다. `mode=ro`에서도 쓰기 문장의 EXPLAIN이 된다). 검사 대상은 그때까지 import된 저장소 모듈이 등록한 문장이다(조립 루트는 전부 import한 상태다).
6. 어느 단계든 실패하면 연 연결을 모두 닫고 예외를 올린다.

그 밖의 의미:

- `reader(tx)`: `tx`가 있으면 그 트랜잭션(자기 쓰기를 본다), 없으면 읽기 연결. `tail=True`는 tail 연결(없으면 `ContractError`). 읽기는 문장마다 한 번의 왕복(`execute_fetchall`)이고 명시적 읽기 트랜잭션을 열지 않는다 — 긴 스냅샷이 WAL을 붙잡지 않는다. 한 연결의 동시 읽기는 작업 스레드의 FIFO로 직렬화된다.
- `set_fault_listener`: `critical=True` 쓰기가 `LedgerUnavailableError`로 끝날 때 예외를 올리기 **직전에 동기 호출**된다. 조립 루트가 거래 상태 서비스의 `halt(LEDGER_FAULT, …)` 경로에 잇는다(F49, 가정 O-3). 리스너의 예외는 기록하고 삼킨다.
- `tx_slow_ms`: `ops.md` 6.3절 `SystemGuard(tx_slow_ms=db.tx_slow_ms)`가 읽는다(그쪽 가정 A-STO-2).
- `wal_checkpoint`: `TRADER`만(`WriteNotAllowedError`). 쓰기 락 아래에서 `busy_timeout`을 `WAL_CHECKPOINT_BUSY_MS`로 낮추고 `PRAGMA wal_checkpoint(TRUNCATE)` → `busy_timeout` 복원(`finally`). `busy = 1`은 오류가 아니다(읽는 쪽이 있으면 일부만 내려간다).
- 열기 전과 닫힌 뒤의 `write`·읽기는 `LedgerUnavailableError`. `LedgerRole`의 `TRADER`·`API` 값은 `ProcessKind`의 값과 같다(`LedgerRole(process.value)`).

### 5.3 쓰기 알고리즘과 연결 계약

`write(fn, *, durable, critical)`:

1. 열려 있지 않으면 `LedgerUnavailableError`. `READER`면 `WriteNotAllowedError`. `durable`인데 `TRADER`가 아니면 `ContractError`. 쓰기 락을 쥔 태스크가 다시 부르면 `ContractError`(교착 방지).
2. `attempts = 1 + (SQLITE_BUSY_RETRIES_CRITICAL(8) if critical else SQLITE_BUSY_RETRIES(2))`. 쓰기 락(`asyncio.Lock`)을 얻는다. 락은 재시도 대기 중에도 놓지 않는다(쓰는 순서 = 이벤트 순서).
3. 시도마다: `t0 = wall.wall_monotonic()` → `durable`이면 `PRAGMA synchronous=FULL`(트랜잭션 **밖**에서만 바꿀 수 있다) → `BEGIN IMMEDIATE` → `tx = LedgerTx(now=clock.now(), wall=wall.wall_now())` → `result = await fn(tx)` → `tx`를 닫힘 표시 → `COMMIT` → `durable`이면 `PRAGMA synchronous=NORMAL`.
4. 성공하면 경과 시간(ms)을 재서 통계를 갱신하고, `SQLITE_TX_SLOW_MS`(100) 이상이면 `log.warning(…, extra={"event": "db_tx_slow", "elapsed_ms": n})` → **커밋 후 훅**을 등록 순서대로, 락을 쥔 채, 동기로 실행(예외는 `event="db_after_commit_failed"`로 기록하고 삼킨다) → 결과 반환.
5. 3이 예외로 끝나면 **중단 절차**: ① 연결을 정착시킨다(아래) ② `conn.in_transaction`이면 `ROLLBACK` ③ `durable`이면 `synchronous=NORMAL` 복원. 그다음 분류한다(5.5절):
   - busy이고 시도가 남았다 → `await clock.sleep(BUSY_BACKOFF_S[min(k, 2)])` 후 3부터 다시(`fn`을 **다시 부른다**).
   - busy 소진, 또는 그 밖의 원장 장애 → `LedgerUnavailableError`(`critical`이면 먼저 리스너 호출).
   - 그 밖(`fn`이 올린 도메인 오류, `ContractError`, `DuplicateKeyError`, `StaleStateError`, `CancelledError`) → 그대로 다시 올린다.

`fn`의 규칙(호출자 전부에게 적용): 다시 불려도 되게 쓴다. 트랜잭션 밖의 부수 효과는 `tx.after_commit`으로만 낸다. 안에서 네트워크·다른 락·`clock.sleep`을 기다리지 않는다(5.8절). 문장 하나가 실패해도(예: `DuplicateKeyError`) 트랜잭션은 살아 있다(SQLite의 문장 단위 중단) — `fn`이 잡고 계속할 수 있고, 예외가 `fn` 밖으로 나가면 전체가 롤백된다.

**취소와 정착**(아키텍처 5.8절의 "shield 아래 롤백"을 태스크를 만들지 않고 구현한다 — `asyncio.create_task`는 이 패키지에서 금지다). aiosqlite 0.22의 작업 스레드는 큐에 든 문장을, 기다리던 쪽이 취소됐어도 **순서대로 끝까지** 실행한다. 그래서:

- 제어 문장(`BEGIN IMMEDIATE`, `COMMIT`, `ROLLBACK`, `PRAGMA synchronous`)을 기다리다 `CancelledError`를 받으면 **기억만 하고**, `SELECT 1`을 한 번 왕복시켜(다시 취소되면 다시) 앞선 문장이 끝났음을 확인한다 = "정착".
- 정착 뒤 `conn.in_transaction`으로 판정한다: 취소된 `COMMIT` 뒤 거짓이면 **커밋된 것**이다(훅을 실행하고 나서 `CancelledError`를 올린다). 취소된 `BEGIN`·`fn` 뒤 참이면 `ROLLBACK`한다.
- 락은 연결이 깨끗해질 때까지(열린 트랜잭션 없음, `synchronous=NORMAL`) 놓지 않는다. 기억한 취소는 마지막에 한 번 올린다.

**연결 계약**(`connect`가 돌려주는 객체. `aiosqlite.connect`와 W1-04 `vtime.tracked_sqlite.tracked_connect`가 만족해야 한다, 가정 T-2): ① `await`하면 연결. `execute(sql, params)` → `rowcount`·`lastrowid`가 있는 커서, `execute_fetchall(sql, params)` → 행 목록, `executemany`, `set_authorizer(cb)`, `backup(target)`, `close()`, 동기 `in_transaction`, `row_factory` 설정 ② 작업은 제출 순서대로 끝난다 ③ 기다리던 쪽이 취소돼도 그 작업은 끝까지 실행된다(취소가 작업 완료 뒤에 전달되는 구현도 된다) ④ `uri`, `isolation_level`, `cached_statements` 인자를 `sqlite3.connect`에 넘긴다. 이 파일은 연결의 비공개 속성을 쓰지 않는다.

### 5.4 `LedgerTx`, `Reader`, `RepoBase` (`storage/db.py`)

```python
type Param = str | int | None                   # bool은 0/1로 받는다
type Row = Mapping[str, Any]

class Reader(Protocol):
    async def one(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Row | None: ...
    async def all(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> list[Row]: ...
    async def scalar(self, stmt: Stmt, params: Mapping[str, Param] | None = None) -> Any: ...

class LedgerTx:                                 # core Tx 구현 + Reader + 쓰기 실행기
    now: datetime; wall: datetime               # 프로퍼티(BEGIN 시점)
    def after_commit(self, hook: Callable[[], None]) -> None: ...
    async def run(self, stmt: Stmt, params: Mapping[str, Param] | None = None, *, dup: bool = False) -> int: ...          # rowcount
    async def insert(self, stmt: Stmt, params: Mapping[str, Param] | None = None, *, dup: bool = False) -> int | None: ...  # 새 행의 rowid, 무시됐으면 None
    async def returning(self, stmt: Stmt, params: Mapping[str, Param] | None = None, *, dup: bool = False) -> list[Row]: ...
    async def run_many(self, stmt: Stmt, rows: Sequence[Mapping[str, Param]]) -> int: ...   # executemany, 합계 rowcount
    # one / all / scalar: 쓰기 연결에서 읽는다

def as_ledger_tx(tx: Tx) -> LedgerTx: ...       # 이 Database의 열린 LedgerTx가 아니면 ContractError

class RepoBase:                                 # 모든 Sqlite*Repo의 바탕
    def __init__(self, db: DatabasePort, *, use_tail: bool = False) -> None: ...   # as_database(db)
    def _r(self, tx: Tx | None) -> Reader: ...  # tx가 있으면 그것, 없으면 읽기(use_tail이면 tail) 연결
    def _w(self, tx: Tx) -> LedgerTx: ...
```

실행기의 검사(모두 SQLite에 닿기 전): 등록된 `Stmt`만 받는다 · `set(params) == stmt.params`가 아니면 `ContractError`(문장 이름과 빠진·남는 이름) · 값의 타입이 `str`·`int`·`bool`·`None`이 아니면 `ContractError` · `stmt.writes`가 있는데 `guard.may_write(role, stmt)`가 거짓이면 `WriteNotAllowedError` · `Reader`(읽기 연결)에 쓰기 문장을 주면 `ContractError` · 닫힌 `tx`면 `ContractError`. `dup=True`는 7절에 `dup`로 표시한 메서드만 쓴다.

문장의 종류와 메서드도 맞아야 한다(아니면 `ContractError`): `insert()`는 `DO UPDATE`가 없는 `INSERT`만 받고, `RETURNING`이 있는 문장은 `returning()`으로만, 없는 문장은 나머지로만 실행한다(돌려줄 행을 다 읽지 않은 문장이 남으면 `COMMIT`이 실패한다). 실행기가 잡아 주지 못해 쓰는 쪽이 지킬 것은 둘이다: `WITHOUT ROWID` 표에는 `insert()`를 쓰지 않는다(rowid가 없어 반환값에 뜻이 없다. `run()`을 쓴다) · `run_many()`에는 `dup`이 없어 유일 키 충돌은 `ContractError`이고, 도중에 실패하면 앞의 행이 이미 들어가 있으므로 그 예외를 잡고 이어 가지 않는다.

### 5.5 오류 매핑

| SQLite 오류(`sqlite_errorcode`) | core 오류 |
|---|---|
| `SQLITE_BUSY`·`SQLITE_LOCKED`(`code & 0xFF`가 5·6) | `write`가 재시도. 소진되면 `LedgerUnavailableError`. 읽기 연결에서는 바로 `LedgerUnavailableError` |
| `SQLITE_AUTH`(23) | `WriteNotAllowedError` |
| `SQLITE_CONSTRAINT_UNIQUE`(2067), `_PRIMARYKEY`(1555) | `dup=True`면 `DuplicateKeyError(constraint=<이름>)`, 아니면 `ContractError` |
| 그 밖의 `SQLITE_CONSTRAINT_*`(`CHECK` 275, `NOTNULL` 1299, `FOREIGNKEY` 787, `DATATYPE` 3091) | `ContractError` |
| `sqlite3.ProgrammingError`·`InterfaceError`(잘못된 바인딩 등) | `ContractError` |
| 나머지(`READONLY`, `FULL`, `IOERR`, `CORRUPT`, `NOTADB`, `CANTOPEN`, …) | `LedgerUnavailableError` |

`constraint` 이름: 메시지 `UNIQUE constraint failed: orders.symbol`의 뒷부분을 5.2절의 지도로 찾는다(`ux_orders_one_live_per_symbol`). 표현식 인덱스는 메시지가 `index 'ux_fee_schedules_key'` 꼴이라 그대로 뽑는다. 기본 키는 `pk_<table>`. 지도에 없으면 `None`. `orders`의 세 이름은 `errors.CONSTRAINT_*`와 같다. 원래 예외는 `from e`로 잇고, `safe_message_ko`에 행의 값을 넣지 않는다.

### 5.6 `storage/sqlreg.py` — SQL 등록부와 변환 도우미

```python
@dataclass(frozen=True, slots=True)
class Stmt:
    name: str; sql: str; kind: Literal["select", "insert", "update", "delete"]
    params: frozenset[str]; writes: frozenset[str]; upsert: bool; index: str | None; scan_ok: bool; owner: str
    returning: bool                             # SQL에 RETURNING이 있는가(5.4절)

TABLE_OWNER: Final[Mapping[str, str]]            # 테이블 → 소유 모듈(아래 표)
RETENTION_TABLES: Final[frozenset[str]]          # events, notifications, scheduler_runs, auth_sessions,
                                                 # equity_snapshots, account_snapshots, bars, ws_raw_events, broker_calls
def register(name: str, sql: str, *, index: str | None = None, scan_ok: bool = False) -> Stmt: ...
def all_statements() -> tuple[Stmt, ...]: ...                        # 이름순
def explain_jobs() -> tuple[tuple[Stmt, str, Mapping[str, None]], ...]: ...   # (문장, "EXPLAIN QUERY PLAN …", None 바인딩)
def check_plan(stmt: Stmt, plan: Sequence[str]) -> str | None: ...   # 아래 6·7번 규칙을 어기면 문제 문자열
def explain_all(conn: sqlite3.Connection) -> tuple[str, ...]: ...    # 동기. 문제 목록(빈 튜플 = 통과). 계약 테스트·doctor용

def to_json(value: object) -> str: ...
def from_json(text: str) -> Any: ...
def encode_row(model: BaseModel, *, json_fields: Collection[str] = (), rename: Mapping[str, str] | None = None,
               extra: Mapping[str, Param] | None = None) -> dict[str, Param]: ...
def decode_row[M: BaseModel](model: type[M], row: Row, *, json_fields: Collection[str] = (),
               rename: Mapping[str, str] | None = None, drop: Collection[str] = (),
               extra: Mapping[str, object] | None = None) -> M: ...  # 검증 실패 → ContractError
def encode_cursor(keys: Sequence[int | str]) -> str: ...
def decode_cursor(cursor: str, kinds: Sequence[type[int] | type[str]]) -> tuple[int | str, ...]: ...   # ContractError
def check_limit(limit: int) -> int: ...                              # 1..PAGE_LIMIT_MAX 밖이면 ContractError
```

`json_fields`는 `<필드>` → `<필드>_json` 컬럼으로 바뀌는 필드, `rename`은 그 밖의 이름 바꿈, `extra`는 부기 컬럼, `drop`은 모델에 없는 컬럼이다. `encode_cursor`·`decode_cursor`는 2.3절의 형식이고 `readmodels.py`(W2-16)도 이것을 쓴다(가정 P-1).

`register`는 import 시점에 다음을 검사하고 어기면 `ContractError`를 낸다(= 그 모듈이 import되지 않는다):

1. `name`은 `<owner>.<snake_case>`이고 유일하다. `owner`는 모듈 파일 이름(`kv`, `commands`, …, `eventlog`, `backup`, `readmodels`).
2. 문장 하나, 첫 낱말이 `SELECT`·`WITH`(읽기)·`INSERT`·`UPDATE`·`DELETE`.
3. 금지(문자열 리터럴·주석을 지운 뒤 검사): `:name`이 아닌 자리표시자(`?`, `@x`, `$x`), 따옴표로 싼 식별자(그런 컬럼이 없으면 말없이 문자열이 된다), `SELECT *`·`.*`·`RETURNING *`, `'now'`, `CURRENT_TIMESTAMP`·`CURRENT_DATE`·`CURRENT_TIME`, `date(`·`time(`·`datetime(`·`strftime(`·`julianday(`·`unixepoch(`·`timediff(`·`random(`·`randomblob(`, `REPLACE INTO`·`INSERT OR …`·`UPDATE OR …`(`OR IGNORE`는 `NOT NULL`·`CHECK` 위반까지 말없이 버린다. 충돌은 `ON CONFLICT` 절로만 다룬다), `PRAGMA`와 `pragma_*` 표 함수, `ATTACH`·`DETACH`·`VACUUM`·`CREATE`·`DROP`·`ALTER`.
4. `params` = SQL에 나온 `:name`의 집합. `upsert` = `DO UPDATE` 포함 여부. `returning` = `RETURNING` 포함 여부.
5. `writes` = `INSERT INTO`·`UPDATE`·`DELETE FROM`의 대상 테이블. `TABLE_OWNER[table] == owner`여야 한다. 예외 둘: `owner == "backup"`은 `RETENTION_TABLES`에 대한 `DELETE`만, `owner == "readmodels"`는 읽기만.
6. `index`를 주면 EXPLAIN 때 계획의 어느 줄에 그 이름이 있어야 한다(`check_plan`).
7. 계획에 **표 전체 훑기**(`SCAN `으로 시작하고 `USING`·`VIRTUAL TABLE`·`CONSTANT ROW`·`SUBQUERY`·`CO-ROUTINE`이 없는 줄)가 있으면 `scan_ok=True`여야 한다(`testing.md` 8.1절의 계약 테스트가 같은 것을 본다). `scan_ok`는 다섯 경우에만 쓴다: 작은 표의 전체 목록과 전체 교체(`runtime_settings`, `heartbeats`, `market_calendar_years`, `instruments`, `watchlist_entries`, `quotes_latest`, `artifacts`, `ledger_adjustments`), 시작 때 한 번 도는 정리(`ops.interrupt_running`, `notifications.reset_sending`), 임의 상태 집합을 받는 일반형(`orders.in_states`, `orders.actions_in_states`, `agent.runs_in`, `intents.open_intents_states`), 끝에서부터 읽다 첫 행에서 멈추는 `ORDER BY id DESC LIMIT 1`(`account.latest_reconcile`, `brokerlog.latest_conformance`), 여러 표의 행 수를 한 문장으로 세는 대시보드의 읽기(`readmodels.day_counters` 하나. 맞는 인덱스를 일부러 두지 않은 하위 질의가 셋이고, 훑는 곳이 그 셋뿐인지는 등록부가 보지 않으므로 W2-16의 단위 테스트가 본다). `scan_ok`를 쓰는 문장은 그 SQL이 적힌 곳에 표시돼 있다: 저장소 파일은 7장의 표, `readmodels.py`는 `api.md` 5.3절(까닭과 측정값도 그곳). 두 곳에 표시되지 않은 문장에는 쓰지 않는다.

| 소유 모듈 | 테이블 |
|---|---|
| `kv` | `kv`, `runtime_settings`, `trading_state` |
| `commands` | `commands`, `audit_log`, `auth_sessions` |
| `ops` | `heartbeats`, `scheduler_runs`, `process_starts`, `artifacts` |
| `eventlog` | `events` |
| `notifications` | `notifications` |
| `reference` | `instruments`, `market_calendar_years`, `market_days`, `fee_schedules`, `tax_schedules`, `watchlist_entries` |
| `intents` / `approvals` / `orders` | `order_intents`, `risk_verdicts` / `approvals` / `orders`, `order_actions`, `fills` |
| `positions` | `positions`, `position_plans`, `position_plan_events` |
| `account` | `account_snapshots`, `equity_snapshots`, `reconcile_runs`, `reconcile_diffs`, `ledger_adjustments`, `symbol_blocks`, `foreign_orders`, `daily_summaries` |
| `agent` / `llm_calls` / `reports` | `agent_runs`, `context_snapshots`, `decisions`, `decision_items`, `decision_outcomes` / `llm_calls`, `prompt_versions` / `daily_reports` |
| `marketdata` / `brokerlog` | `quotes_latest`, `bars` / `broker_calls`, `ws_raw_events`, `conformance_runs`, `conformance_findings` |

`schema_migrations`는 주인이 없다(`migrate.py`만 쓴다). import 시 `set(TABLE_OWNER) | {"schema_migrations"} == set(migrate.EXPECTED_TABLES)`를 단언한다.

### 5.7 `storage/guard.py` — 쓰기 가드

```python
class LedgerRole(StrEnum):  TRADER = "trader"; API = "api"; CLIENT = "client"; READER = "reader"
@dataclass(frozen=True, slots=True)
class WritePolicy:  insert: frozenset[str]; update: frozenset[str]; delete: frozenset[str]
WRITE_POLICY: Final[Mapping[LedgerRole, WritePolicy | None]]      # None = 제한 없음(TRADER)
def may_write(role: LedgerRole, stmt: Stmt) -> bool: ...
def make_authorizer(role: LedgerRole) -> Callable[[int, str | None, str | None, str | None, str | None], int] | None: ...
```

프로세스별 허용 테이블(I = `INSERT`, U = `UPDATE`, D = `DELETE`):

| 테이블 | `TRADER`(락 보유자) | `API` | `CLIENT` | `READER` |
|---|---|---|---|---|
| `commands` | I·U | I | I | — |
| `audit_log` | I | I | I | — |
| `auth_sessions` | D(보존 정리만) | I·U | — | — |
| `heartbeats` | I·U(`process = 'trader'`인 행) | I·U(`process = 'api'`인 행) | — | — |
| 나머지 46개 | 소유 모듈의 문장(5.6절)으로 | — | — | — |

- `may_write`: `TRADER`는 참, `READER`는 거짓. `API`·`CLIENT`는 `stmt.writes`가 `kind`에 맞는 집합에 들어야 하고 `stmt.upsert`면 `update`에도 들어야 한다. 이것이 **1차 방어**(문장 실행 전 `WriteNotAllowedError`)다.
- `make_authorizer`: **2차 방어**. `SQLITE_INSERT`·`SQLITE_UPDATE`·`SQLITE_DELETE`는 표에 따라, `SQLITE_SELECT`·`SQLITE_READ`·`SQLITE_FUNCTION`·`SQLITE_RECURSIVE`·`SQLITE_TRANSACTION`·`SQLITE_SAVEPOINT`는 `SQLITE_OK`, 그 밖(`PRAGMA`, DDL, `ATTACH` 등)은 전부 `SQLITE_DENY`. 거부는 prepare 때 `SQLITE_AUTH`로 나타나 `WriteNotAllowedError`가 된다. 콜백은 작업 스레드에서 불리므로 상태 없는 순수 함수다. `TRADER`·`READER`는 `None`.
- 행 단위 규칙(`heartbeats`의 자기 행)은 authorizer가 못 본다 → `SqliteHeartbeatRepo.beat`의 문장이 막는다(7.9절).
- api의 로그아웃은 `revoke_session`(UPDATE)이고 세션 행 삭제는 trader의 보존 정리만 한다.

## 6. W1-02 — 이벤트 기록과 버스 (`storage/eventlog.py`, `runtime/bus.py`)

### 6.1 `storage/eventlog.py`

```python
type EventRenderer = Callable[[EventRecord], NotificationDraft | None]
NOTIFY_PRIORITY: Final[Mapping[Severity, int]]   # critical 0, error 1, warning 3, notice 5, info 6, debug 9

class EventReader(RepoBase):                     # EventRepo 구현(SQL은 7.3절). api의 꼬리 읽기는 use_tail=True
    def __init__(self, db: DatabasePort, *, use_tail: bool = False) -> None: ...

class EventWriter:                               # EventPublisher 구현
    def __init__(self, events: EventRepo, bus: EventBus) -> None: ...
    def bind_notifier(self, notifier: NotifierPort, render: EventRenderer | None = None) -> None: ...
    async def append(self, tx: Tx, event: NewEvent) -> int: ...
```

`append`(호출자의 트랜잭션 안. 동시성: 쓰기 락 아래에서만 불리므로 직렬):

1. `record = to_record(event, event_id=0, ts=tx.now)` — payload가 카탈로그와 다르거나 4096바이트 이상이면 `ContractError`(호출자가 잡지 않으면 트랜잭션 전체가 롤백된다).
2. `event_id = await events.insert(tx, record)`; `record = record.model_copy(update={"id": event_id})`.
3. `tx.after_commit(lambda: bus.publish(record))`. 4단계의 `enqueue`가 이 트랜잭션에 이벤트(`notify.dropped`)를 더할 수 있으므로 그보다 먼저 건다(발행 순서 = id 순서).
4. notifier가 묶여 있고 `should_notify(event)`이면: `draft = render(record)`(렌더러가 없거나, `None`을 주거나, 예외를 내면 기본 초안. 예외는 `event="text_render_failed"`의 `ERROR`로 남긴다 — 문구의 버그가 이벤트를 일으킨 변경을 되돌리면 안 된다) → `await notifier.enqueue(tx, draft)`(이 예외는 원장 쓰기의 실패이므로 그대로 올린다). 기본 초안은 `NotificationDraft(kind=record.type, priority=NOTIFY_PRIORITY[record.severity], dedupe_key=notification_dedupe_key(record), text_html="<b>" + html.escape(record.type) + "</b>\n" + html.escape(record.summary_ko), event_id=record.id)`. 렌더러가 준 초안의 `dedupe_key`·`event_id`가 비어 있지 않아도 이 둘은 위 값으로 **덮어쓴다**(간격 제한의 유일한 해석은 core다).
5. `event_id`를 돌려준다.

`bind_notifier`가 늦은 결합인 까닭: notifier(L2)의 구현이 `EventPublisher`를 받으므로 생성자 주입은 순환이 된다. 렌더러는 `notify/texts.py`가 제공하고 조립 루트가 넘긴다(가정 N-1). 묶기 전(초기 시작 단계, 테스트)에는 4단계를 건너뛴다. `notify.dropped`는 카탈로그가 알리지 않는 이벤트라 재귀가 없다.

### 6.2 `runtime/bus.py`

```python
BUS_QUEUE_SIZE: Final = 1000;  DROP_LOG_EVERY: Final = 100

@dataclass(frozen=True, slots=True)
class BusStats:  name: str; queued: int; delivered: int; dropped: int; errors: int

class InProcessEventBus:                         # EventBus 구현
    def __init__(self, *, queue_size: int = BUS_QUEUE_SIZE) -> None: ...
    def subscribe(self, topics: Collection[str], handler: Callable[[EventRecord], Awaitable[None]],
                  *, name: str) -> Subscription: ...
    def publish(self, record: EventRecord) -> None: ...
    async def aclose(self) -> None: ...
    def stats(self) -> tuple[BusStats, ...]: ...
```

- 구독자마다 `collections.deque`, `asyncio.Event`, 소비 태스크 하나. 태스크는 `runtime.tasks.start_task(coro, name="bus." + name)`으로 만든다(같은 웨이브의 W1-03이 만드는 함수. 시그니처는 `ops.md`가 고정, 가정 O-2). 이 파일은 `asyncio.create_task`를 부르지 않는다.
- `subscribe`: 루프가 돌기 전에도 부를 수 있다(지금의 조립 루트는 시작 6단계에 도는 루프 안에서 부른다, `ops.md` 8.2절. 루프 밖 호출은 실수해도 죽지 않게 받아 줄 뿐이다). 그때 소비 태스크는 그 구독에 맞는 첫 발행에서 뜬다. 살아 있는 구독과 `name`이 겹치거나, 버스가 닫혔거나, `events.TOPICS`에 없는 토픽이면 `ContractError`(오타 하나로 영영 깨어나지 않는 구독이 된다). `topics`가 비면 전부.
- `publish`(동기, 막지 않음, 예외 없음): 닫혔으면 버린다. 토픽이 맞는 구독자마다 — 큐 길이가 `queue_size`면 **가장 오래된 것**을 버리고(`dropped += 1`, 첫 번째와 그 뒤 `DROP_LOG_EVERY`건마다 `log.warning(…, extra={"event": "bus_overflow"})`) 새 것을 넣고 깨운다. 이벤트를 만들지 않는다(버스는 깨움 신호일 뿐이고 구독자는 원장에서 다시 읽는다).
- 소비 루프: 깨어나면 큐가 빌 때까지 하나씩 `await handler(record)`. 처리기의 예외는 `event="bus_handler_failed"`로 기록하고 삼킨다(`CancelledError`는 다시 던진다). 한 구독자의 지연·오류는 다른 구독자에 닿지 않는다.
- 순서: 발행은 커밋 후 훅(쓰기 락 아래)에서만 오므로 구독자별 전달 순서 = 커밋 순서 = `events.id` 순서다.
- `Subscription.aclose()`: 멱등. 구독을 빼고 소비 태스크를 취소한 뒤 끝날 때까지 기다린다. 남은 항목은 버린다. `InProcessEventBus.aclose()`: 닫힘 표시 후 모든 구독을 닫는다(멱등).

## 7. 저장소 메서드 ↔ SQL

### 7.1 표기와 공통 규칙

메서드의 시그니처·반환·오류는 `core/ports_repos.py`가 기준이다. 아래 표는 문장의 모양과 포트가 말하지 않은 것만 적는다. 표에 없는 `get`·`get_by_*`·`by_*` 류는 전부 그 키의 **GET**이다(`tx`를 받으면 그 트랜잭션에서 읽는다).

| 약어 | 뜻 |
|---|---|
| **INS** | `INSERT INTO t (<컬럼>) VALUES (…) ON CONFLICT DO NOTHING` → `rowcount == 1`(Q6) |
| **INS-dup** | `ON CONFLICT` 절 없이 넣고 `dup=True` — 유일 키 충돌이 `DuplicateKeyError(constraint=…)` |
| **INS-id** | 대리 키 표에 넣고 새 `id`(`lastrowid`)를 돌려준다. 모델의 `id` 필드(0)는 묶지 않는다 |
| **UPS(k)** | `INSERT … ON CONFLICT (k) DO UPDATE SET <k 밖의 모든 컬럼> = excluded.<컬럼>` |
| **GET(조건)** / **LIST(조건; 정렬)** | 한 행 → 모델 또는 `None` / 여러 행 → 튜플 |
| **CAS(조건 → 대입)** | Q7. patch가 있으면 Q5 |
| **PAGE(키; 필터)** | 2.3절 |

- 컬럼 목록은 그 표의 전 컬럼이다(3.2절 순서. INS는 SQLite가 매기는 `id`만 뺀다). 매개변수 이름은 메서드의 인자 이름과 같다(`:now`, `:at`, `:wall_now` …). 인자에 없는 `:now`·`:wall`은 `tx.now`·`tx.wall`이다.
- 집합 필터(`statuses`, `states`, `topics` …)에서 "조건 없음"은 `None`뿐이다. 빈 튜플은 `'[]'`로 묶여 아무 행도 맞지 않는다. 비어 있으면 전부라는 뜻인 것은 버스의 `subscribe`뿐이다(6.2절).
- 문장 이름은 `<owner>.<메서드>`(한 메서드에 문장이 여럿이면 `_<접미사>`). 구현 클래스는 `Sqlite<포트 이름>`이고 생성자는 `(db: DatabasePort)`다(`RepoBase`). 조립 루트만 import한다.

| 파일 | 클래스 |
|---|---|
| `repos/kv.py` / `repos/commands.py` | `SqliteKvRepo`, `SqliteTradingStateRepo` / `SqliteCommandRepo`, `SqliteAuditRepo` |
| `eventlog.py` / `repos/ops.py` | `EventReader`(= `EventRepo`) / `SqliteHeartbeatRepo`, `SqliteOpsRepo` |
| `repos/reference.py` / `repos/notifications.py` | `SqliteReferenceRepo` / `SqliteNotificationRepo` |
| `repos/intents.py` / `approvals.py` / `orders.py` | `SqliteIntentRepo` / `SqliteApprovalRepo` / `SqliteOrderRepo` |
| `repos/positions.py` / `account.py` / `marketdata.py` | `SqlitePositionRepo` / `SqliteAccountRepo` / `SqliteMarketDataRepo(db, *, use_tail=False)` |
| `repos/agent.py` / `llm_calls.py` / `reports.py` / `brokerlog.py` | `SqliteAgentRunRepo` / `SqliteLlmCallRepo` / `SqliteReportRepo` / `SqliteBrokerLogRepo` |

모든 저장소는 상태가 없고(캐시 없음) 코루틴 안전하다. 판단하지 않는다 — 상태 전이의 합법성(`core/transitions.apply()`)과 초과 체결 같은 업무 검사는 호출자가 문장 전에 끝낸다.

### 7.2 `repos/kv.py` (`kv`, `runtime_settings`, `trading_state`)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `get` | GET `(namespace, key)` → `from_json(value_json)` | 없으면 `None` |
| `put` | UPS `(namespace, key)`, `updated_at = :now` | `value`가 `None`이거나(없음과 구별되지 않는다. 지우려면 `delete`) `JsonPlain`이 아니면(소수, 문자열이 아닌 키) `ContractError` |
| `delete` | `DELETE … WHERE namespace = :namespace AND key = :key` → `rowcount == 1` | |
| `items` | LIST `namespace = :namespace`; `key` | |
| `runtime_settings` | LIST 전체; `key` | `scan_ok` |
| `set_runtime_setting` | ① `SELECT version … WHERE key = :key`(같은 tx) → `cur`(없으면 0). `expected_version`을 줬는데 `cur`과 다르면 `StaleStateError(current=<현재 행 또는 None>)` ② UPS `(key)` … `RETURNING`, `version = cur + 1`, `updated_at = :now`, `updated_by = actor` | 쓰기 락 아래라 ①과 ② 사이에 끼어들 작성자가 없다. `JsonPlain`이 아닌 값은 `ContractError`(`null`은 된다) |
| `TradingStateRepo.load` | GET `id = 1` | 새 원장이면 `None`(마이그레이션은 이 행을 만들지 않는다) |
| `insert_initial` | INS(`id = 1`) | `record.version != 1`이면 `ContractError` |
| `cas_update` | CAS(`id = 1 AND version = :expected_version` → 전 컬럼) → `rowcount == 1` | `record.version != expected_version + 1`이면 `ContractError` |

### 7.3 `repos/commands.py` (`commands`, `audit_log`, `auth_sessions`)와 `EventReader` (`events`)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `CommandRepo.insert` | INS(`status = 'pending'`, 청구·종료 컬럼 `NULL`) → 새 행이면 `(그 행, True)`, 충돌이면 `get_by_key`의 행과 `False` | 같은 키의 내용 비교(F55)는 호출자 |
| `claim_next` | 아래 `commands.claim_next` | `allowed_types=None` → `:types = NULL`, 빈 컬렉션 → `'[]'`(아무것도 청구 안 함) |
| `finish` | CAS(`id = :id AND status = 'running'` → `status`, `finished_at = :wall`, `result_json`, `error_code`, `error_message`) | `status`가 `succeeded`·`failed`·`rejected`가 아니면 `ContractError`. `error_message`는 200자(`ShortText`)에서 자르고 담을 수 없는 글자를 `?`로 바꾼다 — 설명 때문에 종료 기록이 실패하면 명령이 `running`에 남는다 |
| `expire_due` | `UPDATE … SET status = 'expired', finished_at = :wall_now WHERE status = 'pending' AND expires_at <= :wall_now RETURNING …` | id순으로 돌려준다 |
| `requeue_or_fail_running` | ① `UPDATE … SET status = 'pending', claimed_at = NULL, claimed_by = NULL WHERE status = 'running' AND type IN (json_each(:types)) RETURNING id` ② `UPDATE … SET status = 'failed', finished_at = :wall, error_code = :error_code, error_message = :error_message WHERE status = 'running' RETURNING id` | ① 다음 ②. `:error_code = CommandErrorCode.INTERRUPTED`. 둘 다 `ix_commands_running` |
| `page` | PAGE(`id`; `statuses`·`types`는 Q4, `source`) | |
| `AuditRepo.append` | INS-id | api·CLIENT도 쓴다(5.7절). `AuditRepo`의 문장 이름은 `commands.audit_<메서드>`다 |
| `after` / `max_id` | LIST `id > :after_id`; `id` `LIMIT :limit` / `SELECT coalesce(max(id), 0)` | |
| `AuditRepo.page` | PAGE(`id`; `actor`, `action LIKE :prefix ESCAPE '\'`, `outcome`) | `action_prefix`의 `%`·`_`·`\`를 이스케이프하고 `%`를 붙인다 |
| `create_session` | INS-dup | 같은 `sid` → `DuplicateKeyError(constraint="pk_auth_sessions")` |
| `get_session` / `revoke_session` | GET `sid` / CAS(`sid = :sid AND revoked_at IS NULL` → `revoked_at = :at`) | 만료 판정은 호출자 |
| `EventRepo.insert` | INS-id | `EventWriter`만 부른다. `record.id`는 무시 |
| `after` | `SELECT … WHERE id > :after_id AND (:topics IS NULL OR topic IN (json_each(:topics))) ORDER BY id LIMIT :limit` | id 오름차순 = 커밋 순서 |
| `bounds` / `get` | `SELECT coalesce((SELECT min(id) FROM events), 0), coalesce((SELECT max(id) FROM events), 0)` / GET `id` | `min`과 `max`를 한 SELECT에 나란히 쓰면 모든 행을 훑는다. 따로 물으면 양 끝만 본다 |
| `EventRepo.page` | PAGE(`id`) — 변형 4개를 등록하고 Python이 고른다: `correlation`이 있으면 `eventlog.page_by_correlation`(`index="ix_events_correlation"`), 아니면 `symbol` → `_by_symbol`(`ix_events_symbol`), 아니면 `trade_date` → `_by_day`(`ix_events_day`), 아니면 `eventlog.page`(기본 키) | 네 변형의 WHERE는 같다(모든 필터 AND). `min_severity`는 Python이 그 이상인 값의 목록으로 바꿔 Q4로 넘긴다(순서 = `Severity` 정의 순서) |

```sql
-- commands.claim_next  (index="ix_commands_pending")
UPDATE commands SET status = 'running', claimed_at = :wall, claimed_by = :instance_id
 WHERE id = (SELECT id FROM commands
              WHERE status = 'pending' AND expires_at > :wall
                AND (:types IS NULL OR type IN (SELECT value FROM json_each(:types)))
              ORDER BY priority, id LIMIT 1)
   AND status = 'pending'
RETURNING <전 컬럼>
```

### 7.4 `repos/reference.py` (W1-05의 파일)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `upsert_instruments` | UPS `(symbol)` `run_many`, `updated_at = :now` → 행 수 | `flags` → `flags_json` |
| `instrument` / `instruments` | GET `symbol` / LIST `(:market IS NULL OR market = :market)`; `symbol` | `scan_ok` |
| `market_day` / `market_days` | GET `date` / LIST `year = :year`; `date`(`ix_market_days_year`) | 부기 컬럼 4개는 모델에 싣지 않는다 |
| `calendar_years` | LIST 전체; `year` | `scan_ok` |
| `set_market_day` | UPS `(date)`, `year` = 날짜의 연도, `source = 'operator'`, `updated_at = :now`, `updated_by = actor` | 그 연도 행이 없으면 FK 위반 → `ContractError`(명령 처리기가 `calendar_years()`로 먼저 본다, 가정 O-5). 연도 상태는 바꾸지 않는다(4.6절) |
| `fee_rows` / `tax_rows` | LIST `env = :env`; `effective_from, id` | 어느 행을 쓸지는 `CostPort` 구현이 고른다 |
| `add_fee_row` | INS(`created_at = :now`) | 유일 키 `ux_fee_schedules_key` |
| `replace_watchlist` | `DELETE FROM watchlist_entries`(`scan_ok`) → `INSERT` `run_many`(`ON CONFLICT` 없음) | 한 tx. 종목이 `instruments`에 없거나(FK) 같은 종목이 두 번이면 `ContractError`(먼저 `upsert_instruments`, 가정 M-1) |
| `watchlist` | LIST 전체; `rank` | `scan_ok` |

`market_calendar_years`와 `tax_schedules`에 쓰는 포트 메서드는 없다 — 시드와 `import_reference`(4.5·4.6절)만 쓴다.

### 7.5 `repos/notifications.py` (W2-10의 파일)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `enqueue` | INS: `chat_id` = 인자, `status = 'pending'`, `attempts = 0`, `created_at = :now`, 송신 결과 컬럼 `NULL` | `draft.chat_id`는 보지 않는다. 충돌 = `ux_notifications_dedupe` |
| `claim_due` | 아래 `notifications.claim_due` | 돌아온 행을 `(priority, id)`로 정렬한다(`RETURNING`은 순서를 보장하지 않는다) |
| `mark` | CAS(`id = :id AND status = 'sending'` → `status` + `NotificationPatch`) | |
| `reset_sending` | `UPDATE … SET status = 'pending' WHERE status = 'sending'` → 행 수 | `scan_ok` |
| `drop_overflow` | 아래 `notifications.drop_overflow`, `:reason = "overflow"` | `at`은 둘 컬럼이 없어 쓰지 않는다(시각은 호출자가 내는 `notify.dropped` 이벤트의 `ts`) |
| `drop_expired` | `UPDATE … SET status = 'dropped', drop_reason = 'expired' WHERE status = 'pending' AND expires_at IS NOT NULL AND expires_at <= :now` → 행 수 | |
| `pending_count` | `SELECT count(*) … WHERE status = 'pending'` | `ix_notifications_pending` |
| `by_dedupe_key` / `by_approval` | GET `(chat_id, dedupe_key)` / LIST `approval_id = :approval_id`; `id` | |
| `page` | PAGE(`id`; `statuses` Q4, `kind`, `approval_id`) | |

```sql
-- notifications.claim_due  (index="ix_notifications_pending")
UPDATE notifications SET status = 'sending'
 WHERE id IN (SELECT id FROM notifications
               WHERE status = 'pending' AND (next_attempt_at IS NULL OR next_attempt_at <= :now)
                 AND (expires_at IS NULL OR expires_at > :now)
               ORDER BY priority, id LIMIT :limit)
RETURNING <전 컬럼>
-- notifications.drop_overflow: 우선순위 숫자가 큰(덜 급한) 것부터, 같으면 오래된 것부터
UPDATE notifications SET status = 'dropped', drop_reason = :reason
 WHERE id IN (SELECT id FROM notifications WHERE status = 'pending'
               ORDER BY priority DESC, id ASC
               LIMIT max(0, (SELECT count(*) FROM notifications WHERE status = 'pending') - :max_pending))
RETURNING <전 컬럼>
```

### 7.6 거래 (W2-12: `intents.py`, `approvals.py`, `orders.py`)

`execution.md` 2.8절이 이 문장들에 기대는 술어를 적어 두었다. 아래는 그것을 만족한다.

| 메서드 | 문장 | 비고 |
|---|---|---|
| `IntentRepo.insert` | INS | `price_policy` → `price_policy_json` |
| `cas_state` | CAS(`intent_id = :intent_id AND state IN (json_each(:from_states))` → `state = :to_state`, `updated_at = :now` + `IntentPatch`) | 돌아온 행이 `OrderIntent` 검증에 실패하면(예: 종결인데 예약이 남음) `ContractError` → 롤백 |
| `claim_for_submit` | `UPDATE order_intents SET state = 'SUBMITTING', updated_at = :now WHERE intent_id = :intent_id AND state = 'APPROVED' AND valid_until > :now` → `rowcount == 1` | 예약은 그대로 |
| `open_intents` | `flt.states`가 없으면 `intents.open_intents`: `… FROM order_intents INDEXED BY ix_order_intents_open WHERE state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING') AND <나머지 필터> ORDER BY rowid`. 있으면 `intents.open_intents_states`: `state IN (json_each(:states))`(`scan_ok`) | 나머지 필터는 `IntentFilter`의 `purposes`·`sources`(Q4), `symbol`, `run_id`, `trade_date` |
| `by_run` | LIST `run_id = :run_id`; `rowid`(`ix_order_intents_run`) | |
| `expire_due` | 아래 `intents.expire_due` | `:reason = IntentReason.VALID_UNTIL_PASSED.value`. 생성 순으로 정렬해 돌려준다 |
| `add_verdict` | 아래 `intents.add_verdict` → `lastrowid` | 순번을 같은 문장이 매긴다 |
| `verdicts` | LIST `intent_id = :intent_id`; `id` | |
| `reserved_totals` | 아래 `intents.reserved_totals`. `symbol`이 있는 행에서 `cash_krw` = 합, `qty_by_symbol` = `qty > 0`인 종목. `symbol`이 `NULL`인 한 행에서 `spent_cash_krw`(행의 순서에 기대지 않는다) | `:as_of = utc_text(not_reflected_as_of)`, `:as_of_date = date_text(trade_date_of(not_reflected_as_of))`. 기준 시각을 안 주면 둘 다 `NULL`이고 `spent_cash_krw`는 0이다 |
| `IntentRepo.page` | PAGE(`rowid`; `IntentFilter` 전부, `states`는 Q4) | |
| `ApprovalRepo.insert` | INS(`approval_no`는 SQLite가 매긴다) → 새 행이면 `(읽어 온 행, True)`, 충돌이면 `(get_by_intent의 행, False)` | 충돌 = `ux_approvals_intent` 또는 `ux_approvals_id` |
| `decide_cas` | `UPDATE approvals SET status = :status, resolved_at = :now, resolved_by = :actor, note = :note WHERE approval_id = :approval_id AND status = 'pending' AND expires_at > :now` → `rowcount == 1` | `status`가 `approved`·`denied`가 아니면 `ContractError` |
| `expire_due` | `UPDATE … SET status = 'expired', resolved_at = :now WHERE status = 'pending' AND expires_at <= :now RETURNING …` | `ix_approvals_pending` |
| `cancel_for_intents` | `UPDATE … SET status = 'canceled', resolved_at = :now WHERE status = 'pending' AND intent_id IN (json_each(:intent_ids))` → 행 수 | |
| `count_pending` / `pending` | `SELECT count(*) … WHERE status = 'pending' AND run_id = :run_id` / LIST `status = 'pending'`; `approval_no` | |
| `ApprovalRepo.page` | PAGE(`approval_no`; `statuses` Q4) | |
| `OrderRepo.insert_pending` | INS-dup → `id` | `order.state`가 `PENDING_SUBMIT`이 아니면 `ContractError`. 충돌 이름은 `ux_orders_one_live_per_symbol` 또는 `ux_orders_client_key`. 의도 행이 없으면 FK → `ContractError` |
| `insert_adopted` | INS-dup → `id` | 충돌에 `ux_orders_broker_no`가 더해진다. `RECOVERY` 의도를 먼저 넣는다(FK) |
| `cas_state` | CAS(`id = :order_id AND state IN (json_each(:from_states))` → `state = :to_state`, `updated_at = :now` + `OrderPatch`), `dup=True` | `to_state ∈ from_states` 허용. `broker_order_no` 충돌 → `DuplicateKeyError(ux_orders_broker_no)`. `CHECK`(초과 체결 등) 위반 → `ContractError`(F06의 마지막 방어선). 닫힌 주문의 늦은 체결(F64, 아키텍처 7.3절 3단계)도 같은 상태로의 patch다: `CANCELED`면 `filled_qty`를 올리고 `canceled_qty`를 그만큼 내리는 것을 **한 patch에** 담는다(`CHECK`: 둘의 합 = `qty`) |
| `by_broker_no` | GET `trade_date = :trade_date AND broker_order_no = :broker_order_no` | 부분 인덱스 `ux_orders_broker_no`를 탄다 |
| `by_intent` / `day_orders` | LIST `intent_id`; `seq` / LIST `trade_date`; `id` | |
| `live` | `… FROM orders INDEXED BY ux_orders_one_live_per_symbol WHERE state IN (<LIVE 6개 리터럴>) AND (:symbol IS NULL OR symbol = :symbol) ORDER BY id` | |
| `in_states` | `set(states) ⊆ LIVE_ORDER_STATES`면 위 `live` 꼴에 `AND state IN (json_each(:states))`를 더한 `orders.in_states_live`, 아니면 `orders.in_states`(`scan_ok`); `id` | |
| `OrderRepo.page` | PAGE(`id`; `symbol`, `side`, `purposes`·`states` Q4, `intent_id`, `trade_date`, `needs_operator`) | |
| `insert_action` | INS-dup → `id` | 충돌 = `ux_order_actions_attempt`. `attempt`에 상한은 없다(3.3절) |
| `cas_action` | CAS(`id = :action_id AND state IN (json_each(:from_states))` → `state` + `OrderActionPatch`) | |
| `actions` / `actions_in_states` | LIST `order_id`; `attempt` / LIST `state IN (json_each(:states))`; `id`(`scan_ok`: 주문당 몇 행뿐인 작은 표) | |
| `insert_fill` | INS | 세 유일 키(`ux_fills_cum`, `ux_fills_exec_no`, `ux_fills_adj`) 어느 것과 부딪혀도 `False`(F17·F18) |
| `fills` | LIST `order_id = :order_id`; `(kind = 'ADJ'), cum_qty_after, id` | `ADJ`가 마지막 |
| `day_fills` | `SELECT f.… FROM fills f JOIN orders o ON o.id = f.order_id WHERE o.trade_date = :trade_date ORDER BY f.executed_at, f.id` | `ix_orders_day` → `ix_fills_order` |

```sql
-- intents.expire_due  (index="ix_order_intents_open". 미청구 = 열린 상태에서 SUBMITTING을 뺀 것)
UPDATE order_intents INDEXED BY ix_order_intents_open
   SET state = 'EXPIRED', state_reason = :reason, reserved_cash_krw = 0, reserved_qty = 0, updated_at = :now
 WHERE state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING') AND state <> 'SUBMITTING' AND valid_until <= :now
RETURNING <전 컬럼>
-- intents.add_verdict  (seq = 그 의도·단계의 다음 번호)
INSERT INTO risk_verdicts (intent_id, stage, seq, <나머지 컬럼>)
SELECT :intent_id, :stage, coalesce(max(seq), 0) + 1, <나머지 매개변수>
  FROM risk_verdicts WHERE intent_id = :intent_id AND stage = :stage
-- intents.reserved_totals  (index="ix_order_intents_open". 예약과 지출을 한 문장으로 읽는다)
SELECT i.symbol AS symbol, sum(i.reserved_cash_krw) AS cash_krw, sum(i.reserved_qty) AS qty, 0 AS spent_cash_krw
  FROM order_intents i INDEXED BY ix_order_intents_open
 WHERE i.state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING')
   AND (:as_of IS NULL OR NOT EXISTS (
         SELECT 1 FROM orders o
          WHERE o.intent_id = i.intent_id AND o.acked_at IS NOT NULL AND o.acked_at <= :as_of
            AND o.state IN ('SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING')))
 GROUP BY i.symbol
UNION ALL
SELECT NULL, 0, 0, coalesce(sum(o.filled_amount_krw + o.fee_krw), 0)
  FROM orders o INDEXED BY ix_orders_day
  JOIN order_intents i ON i.intent_id = o.intent_id
 WHERE o.trade_date >= :as_of_date AND o.side = 'BUY'
   AND (o.acked_at IS NULL OR o.acked_at > :as_of)
   AND o.state IN ('FILLED','CANCELED','REJECTED','EXPIRED','NOT_SENT')
   AND i.state NOT IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING')
```

`reserved_totals`의 두 합(아키텍처 7.3절의 `cash_headroom`이 함께 뺀다):

- **예약**(`cash_krw`, `qty_by_symbol`): 열린 의도 가운데 스냅샷에 반영되지 않은 것. 그 의도의 주문이 `as_of` 이전에 접수됐고 **지금도 브로커에 살아 있으면** 스냅샷이 그 보류를 이미 담았다고 보고 뺀다(`execution.md` 2.8절과 같은 술어, 가정 E-2). 접수됐다가 이미 종결된 주문(재호가 사슬의 앞 주문)은 근거가 되지 않으므로 그 의도를 센다. `UNKNOWN` 주문의 의도도 센다. 틀리면 가용 현금이 **줄어드는** 쪽이다.
- **지출**(`spent_cash_krw`): `as_of` 뒤에 접수되어 이미 종결된 매수 주문의 체결 금액 + 수수료. 의도가 끝나는 순간 예약은 0이 되는데 스냅샷은 그 매수를 모른다. 이 합이 없으면 방금 쓴 돈이 다음 스냅샷까지 다시 가용으로 보인다. 접수 시각이 없는 종결 주문도 조건에 들지만 체결이 없으므로 더하는 값은 0이다.
- **겹치지도 새지도 않는다**: 의도가 열려 있는 동안은 예약(의도가 끝날 때까지 줄지 않는다)만, 끝난 뒤에는 지출만 센다. 재호가 사슬의 앞 주문이 체결된 몫도 의도가 열려 있으면 예약이 덮는다. 두 합을 문장 하나로 읽으므로(Q10) 그 사이에 커밋이 끼어들어 의도 하나가 양쪽에서 빠지는 일이 없다. **두 문장으로 나누지 않는다.**
- `o.trade_date >= :as_of_date`는 결과를 바꾸지 않는다(장은 자정을 넘기지 않으므로 `as_of` 뒤에 접수된 주문의 거래일은 그날이거나 그 뒤다). `ix_orders_day`로 그날의 주문만 읽게 하는 조건이다. 종결 상태의 목록은 `TERMINAL_ORDER_STATES`와 같다(10.4절의 테스트가 본다).

### 7.7 포트폴리오·시세 (W2-13: `positions.py`, `account.py`, `marketdata.py`)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `PositionRepo.upsert` | UPS `(symbol)` | 행 전체 교체. 행을 지우는 문장은 없다 |
| `open_positions` / `all` | LIST `qty > 0`; `symbol` / LIST 전체; `symbol` | 기본 키 순으로 읽는다. `all`은 닫힌 행 포함(`execution.md` S-7) |
| `plan` / `live_plans` | GET `position_id` / `… INDEXED BY ix_position_plans_live WHERE state IN ('ACTIVE','EXITING') ORDER BY symbol` | |
| `insert_plan` | INS | 포지션 행이 먼저 있어야 한다(FK) |
| `cas_plan` | CAS(`position_id = :position_id AND plan_version = :expected_version AND state = :from_state` → `state = :to_state`, `plan_version = plan_version + :bump`, `updated_at = :now` + `PositionPlanPatch`) | `:bump` = `1 if bump_version else 0` |
| `add_plan_event` | INS | 충돌 = `ux_position_plan_events_key`(`source_key`) |
| `plan_events` | LIST `position_id`; `id` | |
| `AccountRepo.save_snapshot` | INS-id: `reconcile_id`, `trade_date = trade_date_of(broker_as_of)`, `holdings` → `holdings_json`, `created_at = :now` | `snapshot.complete`가 거짓이면 `ContractError`(일부만 읽은 것은 넣지 않는다). 읽을 때 `complete=True` |
| `latest_snapshot` | GET `id = (SELECT max(id) FROM account_snapshots)` | |
| `add_equity` / `latest_equity` | INS-id / GET `id = (SELECT max(id) FROM equity_snapshots)` | |
| `equity_points` | LIST `at >= :since AND (:until IS NULL OR at < :until)`; `at, id` | `ix_equity_snapshots_at` |
| `first_equity` | GET `trade_date = :trade_date ORDER BY id LIMIT 1` | `ix_equity_snapshots_day` |
| `peak_equity_krw` | `SELECT max(equity_krw) FROM equity_snapshots` | `ix_equity_snapshots_equity`의 끝 한 칸. 보존 정리가 최고값 행을 남긴다(8.3절) |
| `begin_reconcile` | INS-id(`outcome`·`finished_at` `NULL`) | |
| `finish_reconcile` | CAS(`id = :id AND outcome IS NULL` → `outcome`, `finished_at`, `calls`, `diffs`, `error`) | |
| `fail_running_reconciles` | `UPDATE … SET outcome = 'FAILED', finished_at = :at, error = 'interrupted' WHERE outcome IS NULL` → 행 수 | `ix_reconcile_runs_running` |
| `latest_reconcile` | GET `outcome IS NOT NULL AND (:scope IS NULL OR scope = :scope) ORDER BY id DESC LIMIT 1` | `scan_ok`(끝에서 읽다 멈춘다) |
| `reconcile_page` | PAGE(`id`; `scope`) | |
| `add_diff` / `diff` | INS-id / GET `id` | `ledger`·`broker` → `ledger_json`·`broker_json` |
| `open_diffs` | LIST `resolved_at IS NULL` + `severity`·`code`·`symbol` 선택 필터; `id` | `ix_reconcile_diffs_open` |
| `diff_page` | PAGE(`id`; `(:open_only = 0 OR resolved_at IS NULL)`, `reconcile_id`) | |
| `update_diff` | `UPDATE … SET confirmed = coalesce(:confirmed, confirmed), severity = coalesce(:severity, severity), action = coalesce(:action, action) WHERE id = :id AND resolved_at IS NULL` → `rowcount == 1` | 준 값만 바뀐다 |
| `resolve_diff` | CAS(`id = :id AND resolved_at IS NULL` → `resolved_at = :at`, `resolved_by = :by`) | |
| `add_adjustment` / `adjustments` | INS-id / LIST `(:since IS NULL OR created_at >= :since) AND (:until IS NULL OR created_at < :until) AND (:symbol IS NULL OR symbol = :symbol)`; `id` | `scan_ok` |
| `set_block` | INS | 충돌 = `ux_symbol_blocks_active`. 만료됐지만 풀지 않은 차단도 자리를 차지한다 — 다시 걸려면 호출자가 먼저 `clear_block`(가정 E-3) |
| `clear_block` | CAS(`symbol = :symbol AND reason = :reason AND cleared_at IS NULL` → `cleared_at = :at`, `cleared_by = :by`) | |
| `active_blocks` | `… FROM symbol_blocks INDEXED BY ux_symbol_blocks_active WHERE cleared_at IS NULL AND (:symbol IS NULL OR symbol = :symbol) ORDER BY id` | 만료 판정은 호출자(`SymbolBlock.active(now)`) |
| `upsert_foreign_order` | ① INS → 1행이면 `True` ② 아니면 아래 `account.upsert_foreign_order_update` → `False` | `first_seen_at` 보존, `ADOPTED`는 되돌리지 않음, `suspected_duplicate`는 OR(`execution.md` S-6) |
| `foreign_orders` | LIST `trade_date = :trade_date AND (:status IS NULL OR status = :status)`; `id` | |
| `upsert_daily_summary` | UPS `(trade_date)`, `updated_at = :now` | |
| `daily_summary` / `daily_summaries` | GET / LIST `trade_date BETWEEN :date_from AND :date_to`; `trade_date` | |
| `MarketDataRepo.upsert_quotes` | `run_many`: UPS `(symbol)` + `WHERE excluded.at >= quotes_latest.at`, `rev = :rev` | 더 오래된 시세는 덮어쓰지 않는다. `Quote` 필드 + `rev`뿐(호가 컬럼 없음, 12절) |
| `quotes_since` | LIST `rev > :rev`; `symbol` → `QuoteBatch(rev = 받은 행의 max(rev), 없으면 인자 rev, quotes)` | `ix_quotes_latest_rev` |
| `latest_quotes` | LIST `(:symbols IS NULL OR symbol IN (json_each(:symbols)))`; `symbol` | `scan_ok` |
| `upsert_bars` | `run_many`: UPS `(symbol, interval, start_at)` | |
| `bars` | `SELECT … WHERE symbol = :symbol AND interval = :interval ORDER BY start_at DESC LIMIT :n` → 뒤집어 오래된 것부터 | |
| `bars_between` | 같은 꼴 + `start_at >= :since AND start_at < :until`, `LIMIT :limit` → 뒤집는다 | |

```sql
-- account.upsert_foreign_order_update
UPDATE foreign_orders SET qty = :qty, price = :price, filled_qty = :filled_qty, remaining_qty = :remaining_qty,
  last_seen_at = :last_seen_at,
  status = CASE WHEN status = 'ADOPTED' THEN status ELSE :status END,
  suspected_duplicate = max(suspected_duplicate, :suspected_duplicate),
  adopted_order_id = coalesce(:adopted_order_id, adopted_order_id)
 WHERE trade_date = :trade_date AND broker_order_no = :broker_order_no
```

### 7.8 에이전트·기록 (W2-14: `agent.py`, `llm_calls.py`, `reports.py`, `brokerlog.py`)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `AgentRunRepo.begin_run` | INS | 충돌 = `ux_agent_runs_slot` 또는 기본 키. `timings`·`errors` → `*_json` |
| `cas_status` | CAS(`run_id = :run_id AND status IN (json_each(:from_statuses))` → `status = :to_status` + `AgentRunPatch`) | |
| `runs_in` | `statuses ⊆ {RUNNING, WAITING_APPROVAL}`이면 `agent.runs_in_open`(`INDEXED BY ix_agent_runs_open`, 리터럴 목록 + Q4), 아니면 `agent.runs_in`(`scan_ok`); `started_at, rowid` | |
| `day_runs` | LIST `trade_date`; `started_at, rowid` | |
| `save_snapshot` / `snapshot` | INS(`created_at = :now`, `context` → `context_json`) / GET `snapshot_id` | 충돌 = 기본 키 또는 `ux_context_snapshots_run` |
| `save_decision` | ① 판단 INS → 0행이면 `False`(항목을 넣지 않는다) ② 항목 `INSERT` `run_many`(`ON CONFLICT` 없음) → `True` | `evidence`·`raw` → `*_json`. ②의 충돌은 버그라 `ContractError` |
| `decision` | 판단 GET `run_id` → 항목 LIST `decision_id`; `rowid` → `StoredDecision` | 문장 둘(Q10: 항목은 판단과 같은 tx에서만 생긴다) |
| `day_decisions` | `agent_runs`와 조인해 그 날의 판단 LIST → 판단마다 항목 | |
| `item` / `outcomes` | GET `item_id` / LIST `item_id`; `id` | |
| `link_item_intent` | `UPDATE decision_items SET intent_id = :intent_id WHERE item_id = :item_id AND (intent_id IS NULL OR intent_id = :intent_id)` → `rowcount == 1` | 같은 의도면 `True`, 다른 의도가 이미 있으면 `False` |
| `add_outcome` | INS | 충돌 = `ux_decision_outcomes_key` |
| `unlabelled_items` | 아래 `agent.unlabelled_items` | |
| `AgentRunRepo.page` | PAGE(`rowid`; `trade_date`, `kind`, `statuses` Q4) | |
| `LlmCallRepo.add_call` | INS-id | `prompt_version` FK: 같은 tx에서 `ensure_prompt_version`이 먼저(`agent.md` A-STO-1) |
| `spend_usd_micros` | `SELECT coalesce(sum(c.cost_usd_micros), 0) FROM llm_calls c JOIN agent_runs r ON r.run_id = c.run_id WHERE r.trade_date = :trade_date` | 호출의 날짜가 아니라 실행의 거래일 |
| `ensure_prompt_version` | INS → 0행이면 기존 행의 `sha256` 비교, 다르면 `ContractError` → 새로 넣었으면 `True` | |
| `calls` / `usage` | LIST `run_id`; `id` / 아래 `llm_calls.usage` | |
| `ReportRepo.upsert` / `get` / `dates` | UPS `(trade_date)` / GET / `SELECT trade_date … ORDER BY trade_date DESC` | `blocks` → `blocks_json` |
| `BrokerLogRepo.add_call` / `add_calls` / `add_ws_frames` | INS-id / `run_many` / `run_many` | 가려진 문자열을 그대로 넣는다(가리기는 broker 쪽) |
| `calls_for_order` | LIST `order_id = :order_id`; `at, id` | 취소 호출도 `order_id`를 달아야 보인다(가정 B-1) |
| `save_conformance` | 실행 INS-id → 결과 `run_many`(`conformance_id` = 새 id) | 한 tx |
| `latest_conformance` / `conformance_findings` | GET `env = :env ORDER BY id DESC LIMIT 1`(`scan_ok`) / LIST `conformance_id`; `probe_id` | |
| `BrokerLogRepo.page` | PAGE(`id`; `api_id`, `order_id`, `(:errors_only = 0 OR error_kind IS NOT NULL)`) | |

```sql
-- agent.unlabelled_items
SELECT i.<전 컬럼> FROM decision_items i
  JOIN decisions d ON d.decision_id = i.decision_id
  JOIN agent_runs r ON r.run_id = d.run_id
 WHERE r.trade_date >= :since
   AND NOT EXISTS (SELECT 1 FROM decision_outcomes x WHERE x.item_id = i.item_id AND x.horizon = :horizon)
 ORDER BY r.trade_date, i.rowid
-- llm_calls.usage  (:ok = DecisionStatus.OK.value)
SELECT r.trade_date, c.provider, c.model, count(*) AS n_calls, sum(c.status <> :ok) AS n_failed,
       sum(c.input_tokens) AS input_tokens, sum(c.output_tokens) AS output_tokens,
       sum(c.cache_read_tokens) AS cache_read_tokens, sum(c.cache_write_tokens) AS cache_write_tokens,
       sum(c.cost_usd_micros) AS cost_usd_micros
  FROM llm_calls c JOIN agent_runs r ON r.run_id = c.run_id
 WHERE r.trade_date >= :date_from AND r.trade_date <= :date_to
 GROUP BY r.trade_date, c.provider, c.model ORDER BY r.trade_date, c.provider, c.model
```

### 7.9 `repos/ops.py` (W2-15: `heartbeats`, `scheduler_runs`, `process_starts`, `artifacts`)

| 메서드 | 문장 | 비고 |
|---|---|---|
| `HeartbeatRepo.beat` | 아래 `ops.beat` | 먼저 Python에서 `heartbeat.process.value == db.role.value`가 아니면 `WriteNotAllowedError`. 문장의 `rowcount == 0`(다른 프로세스의 컴포넌트 행)도 `WriteNotAllowedError` |
| `all` / `get` | LIST 전체; `component`(`scan_ok`) / GET `component` | |
| `begin_job_run` | INS | 충돌 = `ux_scheduler_runs_key`. `skipped`·`missed`는 끝난 행으로 바로 넣는다 |
| `finish_job_run` | CAS(`run_key = :run_key AND status = 'running'` → `status`, `finished_at`, `duration_ms`, `skip_reason`, `error_type`, `error_message`, `detail_json = coalesce(:detail_json, detail_json)`) | `status = running`이면 `ContractError`. `error_message`·`error_type`·`skip_reason`은 `CommandRepo.finish`의 `error_message`처럼 200자에서 자르고 담을 수 없는 글자를 `?`로 바꾼다(`JobRun`의 한도가 `ShortText`다. 긴 예외 문구 때문에 종료 기록이 실패하면 작업이 `running`에 남는다) |
| `interrupt_running` | `UPDATE scheduler_runs SET status = 'interrupted', finished_at = :at WHERE status = 'running'` → 행 수 | `scan_ok`(시작 때 한 번) |
| `job_run` / `job_runs` | GET `run_key` / LIST `trade_date = :trade_date AND (:job_id IS NULL OR job_id = :job_id)`; `scheduled_for, id` | |
| `record_start` / `recent_starts` | INS-id / LIST `wall_at >= :since`; `wall_at, id` | |
| `add_artifact` | UPS `(rel_path)` … `deleted_at = NULL` `RETURNING id` | 같은 경로를 다시 만들면 그 행을 고치고 되살린다 |
| `artifact` / `artifacts` | GET `id` / LIST `(:kinds IS NULL OR kind IN (json_each(:kinds))) AND (:trade_date IS NULL OR trade_date = :trade_date) AND (:include_deleted = 1 OR deleted_at IS NULL)`; `id DESC` | `scan_ok` |
| `mark_artifact_deleted` | CAS(`id = :id AND deleted_at IS NULL` → `deleted_at = :at`) | |

```sql
-- ops.beat
INSERT INTO heartbeats (<전 컬럼>) VALUES (…)
ON CONFLICT (component) DO UPDATE SET <component·process 밖의 전 컬럼> = excluded.<컬럼>
WHERE heartbeats.process = excluded.process
```

## 8. W2-15 — 백업·보존·복원·체크포인트 (`storage/backup.py`, `storage/checkpoints.py`)

`repos/ops.py`의 SQL은 7.9절이다. 이 장의 두 파일은 `aiosqlite`를 직접 쓸 수 있고(`checkpoints.py`는 `langgraph`도), 스레드(`asyncio.to_thread`)는 쓰지 않는다 — 모든 SQLite 작업은 주입받은 `connect`가 연 연결의 작업 스레드에서 돈다(가상 시계가 추적할 수 있게).

### 8.1 공개 이름

```python
# storage/backup.py
PRUNE_BATCH_ROWS: Final = 5000;  EVENTS_WARN_RETENTION_DAYS: Final = 365
KEEP_SAFETY_COPIES: Final = 5;   HASH_CHUNK_BYTES: Final = 1 << 20

@dataclass(frozen=True, slots=True)
class RestoreReport:
    profile: str; source: Path; source_sha256: str; source_version: int
    pre_restore: Path | None; migrate: MigrateReport; stream_epoch: str; sessions_revoked: int

class LedgerMaintenance:                          # MaintenancePort 구현
    def __init__(self, db: DatabasePort, settings: TraderSettings, *, clock: Clock, ops: OpsRepo,
                 runs: AgentRunRepo, connect: ConnectFn = aiosqlite.connect) -> None: ...
    def attach_checkpoints(self, store: CheckpointStore | None) -> None: ...   # 시작 8단계에서(8.5절)
    async def backup(self, actor: str) -> Artifact: ...                        # Raises: StorageError
    async def prune(self) -> int: ...
    async def cleanup_checkpoints(self) -> int: ...
    async def wal_checkpoint(self) -> None: ...

def restore_ledger(settings: CommonSettings, source: Path, *, wall: WallClock, ids: IdFactory) -> RestoreReport: ...

# storage/checkpoints.py
class CheckpointStore:
    @classmethod
    async def open(cls, path: Path, *, connect: ConnectFn = aiosqlite.connect, busy_timeout_ms: int = 5000,
                   serde: SerializerProtocol | None = None) -> CheckpointStore: ...   # Raises: StorageError
    @property
    def saver(self) -> AsyncSqliteSaver: ...      # agent의 RunRegistry.attach_checkpointer에 넘긴다
    async def thread_ids(self) -> tuple[str, ...]: ...
    async def delete_thread(self, thread_id: str) -> None: ...
    async def close(self) -> None: ...            # 멱등
    @staticmethod
    def discard_files(path: Path) -> None: ...    # 파일과 -wal·-shm을 지운다(없어도 된다). 연결이 없을 때만
```

`LedgerMaintenance`의 네 메서드는 내부 `asyncio.Lock` 하나로 직렬화된다(`maintenance_daily`와 `backup.run` 명령이 겹쳐도 한 번에 하나). 그 락을 쥔 채 원장 쓰기 락을 오래 쥐지 않는다 — 쓰기는 묶음마다 짧은 트랜잭션이다. `wal_checkpoint()`는 `db.wal_checkpoint()`(5.2절)를 부르고 결과를 `event="wal_checkpoint"`로 기록한다. 일부만 내려가도 오류가 아니다.

### 8.2 온라인 백업 `backup(actor)`

1. `day = trade_date_of(clock.now())`, `final = settings.backups_dir / f"ledger-{day:%Y%m%d}.sqlite3"`, `tmp = final` + `.tmp`. 디렉터리를 만들고 남은 `tmp`를 지운다.
2. 전용 연결 둘을 연다: 원본 `connect("file:<ledger>?mode=ro", uri=True)`(+ `busy_timeout`, `query_only=ON`), 대상 `connect(str(tmp))`.
3. `await src.backup(dst)`(한 번에 전부. 원본의 읽기 스냅샷 하나를 복사하므로 그동안의 쓰기는 막히지 않고 사본에 섞이지도 않는다) → 원본을 닫는다.
4. 대상에서 검사: `PRAGMA integrity_check`가 `ok` 한 행, `PRAGMA foreign_key_check`가 빈 결과, `PRAGMA user_version == SCHEMA_VERSION`. 이어서 `PRAGMA journal_mode=DELETE`(사본이 `-wal` 없이 파일 하나가 되게) → 닫는다.
5. `tmp`의 sha256을 `HASH_CHUNK_BYTES`씩 읽어 계산한다(덩어리 사이에 `await asyncio.sleep(0)`).
6. `os.replace(tmp, final)` → 곁 파일 `ledger-<YYYYMMDD>.sqlite3.sha256`(`"<hex>  <파일 이름>\n"`, `sha256sum -c` 형식)도 임시 파일 + `os.replace`로 쓴다.
7. 한 트랜잭션에서 `ops.add_artifact(tx, Artifact(kind=ArtifactKind.BACKUP_LEDGER, rel_path=final.relative_to(settings.data_dir).as_posix(), sha256=…, size_bytes=…, trade_date=day, created_at=tx.now, created_by=actor, meta={"schema_version": SCHEMA_VERSION, "elapsed_ms": …}))` → 그 id를 넣은 `Artifact`를 돌려준다.

- 같은 날 다시 부르면 같은 이름을 교체하고 산출물 행도 같은 행이 갱신된다(7.9절 `add_artifact`).
- 4의 검사 실패, 2~6의 `OSError`·`sqlite3.Error`: 연결을 닫고 `tmp`를 지운 뒤 `StorageError`. **이전 백업과 그 곁 파일은 건드리지 않고 산출물 행도 쓰지 않는다**(F63). 알림은 호출자의 실패 경로가 낸다(`ops.md` 11절). 거래 상태는 건드리지 않는다.
- trader가 멈춰 있을 때의 CLI `backup`은 락을 쥐고 `Database(role=TRADER)` + `LedgerMaintenance`로 같은 메서드를 부른다. 돌고 있을 때는 `CLIENT` 역할로 `backup.run` 명령을 넣는다(5.7절).
- 체크포인트 파일은 백업하지 않는다(복원이 어차피 버린다 — 아키텍처 9.3절. `ArtifactKind.BACKUP_CHECKPOINTS`는 v1에서 쓰지 않는다).

### 8.3 보존 정리 `prune()`

`now = clock.now()`를 한 번 읽어 기준 시각을 정하고, 아래 순서로 문장마다 "`db.write`로 한 묶음(`:batch = PRUNE_BATCH_ROWS`) 삭제 → `rowcount`가 `:batch`보다 작으면 다음 표로, 아니면 `await asyncio.sleep(0)` 뒤 반복"한다. 묶음마다 별도의 짧은 트랜잭션(`durable`·`critical` 아님)이라 주문 경로의 쓰기가 사이에 끼어든다. 반환값은 지운 행의 합이다. 도중의 `StorageError`는 그대로 올린다(이미 커밋된 묶음은 남는다. 다음 날 이어서 지운다).

| # | 테이블 | 지우는 조건 (설정, 기본) | 남기는 것 |
|---|---|---|---|
| 1 | `events` | `ts < now − RETENTION_EVENTS_DAYS`(90)이고, `severity`가 `warning` 이상이면 `ts < now − EVENTS_WARN_RETENTION_DAYS`(365)까지 | — |
| 2 | `notifications` | `created_at < now − RETENTION_NOTIFICATIONS_DAYS`(30), `status IN ('sent','failed','dropped')` | `pending`·`sending` |
| 3 | `scheduler_runs` | `started_at < now − RETENTION_SCHEDULER_RUNS_DAYS`(90), `status <> 'running'` | |
| 4 | `auth_sessions` | `expires_at < now − RETENTION_SESSIONS_DAYS`(30) | |
| 5 | `equity_snapshots` | `at < now − RETENTION_EQUITY_INTRADAY_DAYS`(30) | 거래일마다 마지막 행, **역대 최고 `equity_krw` 행** |
| 6 | `account_snapshots` | `trade_date < trade_date_of(now) − RETENTION_EQUITY_INTRADAY_DAYS` | 거래일마다 마지막 행 |
| 7 | `bars` | `interval = '1m'`, `start_at < now − RETENTION_BARS_1M_DAYS`(30) | 일봉 |
| 8 | `ws_raw_events` | `received_at < now − RETENTION_WS_RAW_DAYS`(14) | |
| 9 | `broker_calls` | `at < now − RETENTION_BROKER_CALLS_DAYS`(30), `order_id IS NULL AND action_id IS NULL` | 주문·취소에 묶인 행 |

그 밖의 테이블은 지우지 않는다(거래·판단·감사 기록은 영구 — 아키텍처 9.3절). 문장은 전부 `backup.prune_<table>`로 등록하고 같은 꼴이다(인덱스로 대상을 고르고 기본 키로 지운다):

```sql
-- backup.prune_events
DELETE FROM events WHERE id IN (
  SELECT id FROM events
   WHERE ts < :cutoff AND (severity IN ('debug','info','notice') OR ts < :cutoff_warn)
   ORDER BY ts LIMIT :batch)
-- backup.prune_equity_snapshots: 5행의 "최고값 행을 남긴다"는 peak_equity_krw()(낙폭 한도의 입력)가
-- 정리 뒤에도 같은 값을 내게 하려는 것이다. 9.3절보다 더 남기는 쪽의 결정이다
DELETE FROM equity_snapshots WHERE id IN (
  SELECT id FROM equity_snapshots
   WHERE at < :cutoff
     AND id NOT IN (SELECT max(id) FROM equity_snapshots GROUP BY trade_date)
     AND equity_krw < (SELECT max(equity_krw) FROM equity_snapshots)
   ORDER BY at LIMIT :batch)
-- backup.prune_account_snapshots
DELETE FROM account_snapshots WHERE id IN (
  SELECT id FROM account_snapshots INDEXED BY ix_account_snapshots_day
   WHERE trade_date < :cutoff_date
     AND id NOT IN (SELECT max(id) FROM account_snapshots GROUP BY trade_date)
   ORDER BY trade_date, id LIMIT :batch)
-- backup.prune_bars_1m  (기본 키가 복합이라 행 값으로 고른다. 바깥에도 같은 조건을 둔다: 없으면 묶음마다 모든 봉을 대조한다)
DELETE FROM bars
 WHERE interval = '1m' AND start_at < :cutoff AND (symbol, interval, start_at) IN (
  SELECT symbol, interval, start_at FROM bars WHERE interval = '1m' AND start_at < :cutoff
   ORDER BY start_at LIMIT :batch)
```

나머지 다섯(`notifications`, `scheduler_runs`, `auth_sessions`, `ws_raw_events`, `broker_calls`)은 `prune_events`와 같은 꼴에 표의 조건을 넣은 것이고 각각 `ix_notifications_created`, `ix_scheduler_runs_started`, `ix_auth_sessions_expires`, `ix_ws_raw_events_at`, `ix_broker_calls_at`을 탄다.

**파일 회전**(행 정리 뒤, 반환값에 넣지 않는다): `backups_dir`에서 ① `ledger-????????.sqlite3`를 이름 내림차순으로 `BACKUP_KEEP_DAILY`(14)개만 남기고 곁 파일과 함께 지운다 ② `pre-migrate-*`·`pre-restore-*`는 종류별로 최신 `KEEP_SAFETY_COPIES`개만 남긴다 ③ 남은 `*.tmp`를 지운다 ④ 한 트랜잭션에서, 지워지지 않았다고 적힌 `BACKUP_LEDGER` 산출물 가운데 파일이 없는 행에 `ops.mark_artifact_deleted(tx, id, tx.now)`. 파일 기준으로 도는 까닭: 복원 뒤에는 원장의 산출물 행과 디스크가 어긋날 수 있다. 리포트·내보내기·적합성 파일은 지우지 않는다.

### 8.4 복원 `restore_ledger()`

동기 함수다(표준 `sqlite3`). CLI `restore FILE`만 부르고, **trader와 api가 모두 멈춘 상태에서 프로필 락을 쥐고** 부른다(가정 O-1). 5단계 전까지는 현재 원장을 바꾸지 않는다.

1. `source`가 파일이 아니거나 현재 원장 자신이면 `ConfigError`.
2. 원본 검증(`file:<source>?mode=ro`): `integrity_check`가 `ok`, `foreign_key_check`가 빈 결과(아니면 `StorageError`) · `user_version`이 `1..SCHEMA_VERSION`이고 `schema_migrations`의 `(version, checksum)`이 `load_migrations()`의 그 버전까지와 같음(아니면 `SchemaMismatchError(expected=SCHEMA_VERSION, found=…)`. 여기서 보지 않으면 원장을 바꾼 뒤 6단계에서야 거부된다) · `kv`의 `meta/profile == settings.profile`(아니면 `ConfigError`) · 곁 파일 `<source>.sha256`이 있으면 해시 일치(아니면 `StorageError`).
3. 현재 원장이 있으면 보관한다: `PRAGMA wal_checkpoint(TRUNCATE)` 뒤 `Connection.backup()`으로 `backups/pre-restore-<YYYYMMDDTHHMMSSZ>.sqlite3`(4.2절 5단계와 같은 절차). 현재 원장을 열 수 없으면(`sqlite3.DatabaseError`) 주 파일·`-wal`·`-shm`을 `pre-restore-<stamp>.raw*`로 그대로 복사한다.
4. `Connection.backup()`으로 `source` → `<ledger>.restore-tmp`(같은 디렉터리) → `PRAGMA journal_mode=DELETE` → 닫는다.
5. 현재 원장의 `-wal`·`-shm`을 지운 **다음** `os.replace(tmp, settings.ledger_path)`(옛 WAL이 새 파일에 적용되는 일을 막는다).
6. `migrate(settings, wall=wall, ids=ids)`: WAL로 되돌리고, 백업이 옛 버전이면 밀린 마이그레이션을 적용하고, 시드와 검증을 한다.
7. 한 트랜잭션: `kv`의 `meta/stream_epoch`를 `new_stream_epoch(ids)`로 **항상** 바꾼다(`meta/ledger_id`는 그대로) + `UPDATE auth_sessions SET revoked_at = :now WHERE revoked_at IS NULL`(백업 뒤에 폐기된 세션이 되살아나지 않게. 전원 재로그인). 이 두 문장은 `migrate.py`의 것처럼 등록부·가드 밖의 동기 문장이다.
8. `CheckpointStore.discard_files(settings.checkpoint_path)`.

6~8에서 실패하면 예외를 올린다. 원장은 복원본이지만 검증되지 않은 상태라 trader·api가 열기를 거부하고(F51), `restore`나 `migrate`를 다시 돌리면 된다. 복원 뒤 첫 시작에서 원장과 브로커의 차이(백업 뒤의 주문·체결)는 평소의 시작 복구와 대사가 메우고, 스레드가 사라진 대기 실행은 `ABANDONED`가 된다(F32) — 그 절차는 `ops.md`·`execution.md`·`agent.md`의 것이다. 감사 행은 CLI가 쓴다.

### 8.5 체크포인트 저장소

`CheckpointStore.open` 절차: ① 부모 디렉터리를 만든다 ② `conn = await connect(str(path))` — **`isolation_level`을 주지 않는다**(`AsyncSqliteSaver`는 기본 격리 수준의 암묵 트랜잭션과 `commit()`에 기댄다. 원장 연결(5.1절)과 다르다) ③ `PRAGMA busy_timeout` ④ `saver = AsyncSqliteSaver(conn, serde=serde)` → `await saver.setup()`(표 생성과 WAL 전환을 saver가 한다) ⑤ `PRAGMA synchronous=NORMAL`. 파일이 없으면 만들어진다. 어느 단계든 `sqlite3.Error`면 연결을 닫고 `StorageError`를 낸다 — 파일을 스스로 지우지 않는다(F32: 에이전트만 `disabled`, 운영자가 파일을 지우거나 복원하면 복귀).

- `thread_ids()`: `SELECT thread_id FROM checkpoints UNION SELECT thread_id FROM writes`를 `saver.lock` 아래에서 읽는다. 이 두 표 이름만 langgraph-checkpoint-sqlite 3.2.0의 내부에 기대며, 단위 테스트가 그 가정을 고정한다(10절).
- `delete_thread`: `saver.adelete_thread(thread_id)`뿐이다. 이 파일에 다른 문장으로 쓰지 않는다. 온라인 `VACUUM`은 없다(파일은 줄지 않고 빈 쪽이 재사용된다).
- `LedgerMaintenance.cleanup_checkpoints()`: 저장소가 붙어 있지 않으면 0. `thread_ids()`의 각 id(= `run_id`)에 `runs.get(id)`를 읽어 ① 행이 없거나(고아) ② `status ∈ TERMINAL_RUN_STATUSES`이고 `(finished_at or started_at) <= clock.now() − RETENTION_CHECKPOINT_DAYS`(7)이면 `delete_thread` → 지운 수. `RUNNING`·`WAITING_APPROVAL`은 건드리지 않는다. 한 스레드의 실패는 기록하고 다음으로 간다.

조립 루트의 `open_checkpoints`(시작 8단계)와 `close_checkpoints`(T11)는 이렇게 쓴다:

```python
store = await CheckpointStore.open(settings.checkpoint_path, connect=connect,
                                   busy_timeout_ms=settings.sqlite_busy_timeout_ms)
maintenance.attach_checkpoints(store)
await maintenance.cleanup_checkpoints()        # 고아 스레드 삭제(아키텍처 7.7.1절 8단계)
registry.attach_checkpointer(store.saver)      # 실패하면 attach_checkpointer(None) — ops.md·agent.md
# 종료: maintenance.attach_checkpoints(None); await store.close()
```

`RunRegistry.recover()`도 자기가 버린 실행의 스레드를 `adelete_thread`로 지운다(`agent.md` A-STO-2). 둘 다 멱등이고 여기의 정리는 `RUNNING`·`WAITING_APPROVAL` 실행을 건드리지 않으므로 겹쳐도 된다.

## 9. 실패 처리

코드 수준의 매핑은 5.5절이다. 아래는 실패마다의 감지·대응과 아키텍처 16절의 행이다.

| 실패 | 감지 | 대응 | 16절 |
|---|---|---|---|
| 쓰기 잠금 경합 | `SQLITE_BUSY`·`LOCKED` | 5.3절: 클로저 통째 재시도(일반 2·핵심 8회, 0.05/0.2/0.8초). 소진 → `LedgerUnavailableError`, `critical`이면 리스너 → `HALTED(ledger_fault)`(ops.md). 선기록이 실패한 호출자는 주문하지 않는다 | F49 |
| 디스크 가득·I/O 오류·손상 | 5.5절의 "나머지" 코드 | 재시도 없이 롤백 → `LedgerUnavailableError`(+ 리스너). 여유 공간 감시는 `SystemGuard` | F49, F50 |
| 유일 키 충돌 | 2067·1555 | 멱등 삽입은 `False`(또는 기존 행), `dup` 메서드는 `DuplicateKeyError(constraint)` | F17, F18, F55 |
| `CHECK`·`NOT NULL`·FK 위반 | 275·1299·787 | `ContractError` → 호출자의 트랜잭션 롤백. 초과 체결의 `CHECK`는 마지막 방어선이고 `HALTED(execution_fault)`로 올리는 것은 execution이다 | F06 |
| 허용 밖 쓰기 | `may_write`, `SQLITE_AUTH` | `WriteNotAllowedError`. 버그이므로 재시도하지 않는다 | — |
| 읽은 행이 모델과 다름 | `decode_row`의 검증 실패 | `ContractError`(메시지에는 모델 이름, 행의 첫 컬럼, 어긋난 필드 이름만) | — |
| 호출자 취소 | `CancelledError` | 5.3절 정착: 커밋됐으면 훅까지 실행하고, 아니면 롤백한 뒤 취소를 올린다 | — |
| 커밋 후 훅·구독 처리기의 예외 | — | 기록하고 삼킨다(`db_after_commit_failed`, `bus_handler_failed`). 원장은 이미 커밋됐다 | — |
| 버스 큐 넘침 | 큐 길이 | 가장 오래된 신호를 버리고 `bus_overflow` 경고. 구독자는 원장을 다시 읽는다 | F57(SSE 쪽은 api.md) |
| 스키마·프로필 불일치, WAL이 아님 | `Database.open` 2단계, `migrate` 4단계 | `SchemaMismatchError`·`ConfigError` → 종료 78. trader·api는 마이그레이션하지 않는다 | F51 |
| 마이그레이션 문장 실패 | 4.2절 6단계 | 그 파일의 트랜잭션 롤백, `StorageError`. 사전 백업이 남아 있다 | — |
| 문장 등록 규칙 위반 | import 시, `self_check` | `ContractError`(프로세스가 뜨지 않는다). 단위·계약 테스트가 먼저 잡는다 | — |
| 캘린더 연도·세율 행 없음 | (`MarketCalendar`·`CostPort`가 감지) | 저장소는 "없음"을 그대로 돌려준다(`market_day → None`, 빈 목록). 채우는 길은 `import_reference`(4.6절) | F23, F24 |
| 느린 트랜잭션, WAL 비대 | 경과 시간, `-wal` 크기(ops.md) | `db_tx_slow` 경고와 `tx_slow_ms()`, `wal_checkpoint()` | — |
| trader 비정상 종료 | 다음 시작 | WAL 복구는 SQLite가 한다. `durable` 쓰기는 반환 전에 디스크에 있고, 일반 쓰기는 프로세스 종료에는 안전하나 전원 장애에는 마지막 몇 건이 사라질 수 있다(`synchronous=NORMAL`). 정리용 메서드: `requeue_or_fail_running`, `interrupt_running`, `reset_sending`, `fail_running_reconciles`, `recent_starts` | F45, F46 |
| trader 이중 실행 | (`flock`, ops.md) | 저장소는 락을 모른다. `TRADER` 역할은 락 보유자만 연다(5.1절) | F52 |
| 백업 검사 실패·백업 I/O 오류 | 8.2절 4단계 | 새 파일 폐기, 이전 것 유지, `StorageError` | F63 |
| 체크포인트 파일 손상 | `CheckpointStore.open`의 `StorageError` | 에이전트만 `disabled`(조립 루트). 파일을 스스로 지우지 않는다 | F32 |
| 복원 원본 불량 | 8.4절 1~2단계 | 현재 원장을 건드리기 전에 거부 | — |

## 10. 테스트 계획

전부 `tests/unit/storage/`에 둔다(버스만 `tests/unit/runtime/`). 레시피는 `testing.md` 2장의 것이다: 동기 코드는 **P**, 실제 SQLite를 쓰는 비동기 코드는 **V**(`@virtual`, 연결은 `tracked_connect`). 실제 파일은 `tmp_path` 아래에만 만든다. 저장소 테스트는 포트 메서드로 쓰고 읽으며, 표를 직접 봐야 하면 `testkit.db.ledger_rows`를 쓴다. 잠금 경합 테스트는 `SQLITE_BUSY_TIMEOUT_MS=0`으로 연다(SQLite가 벽시계로 기다리지 않게).

### 10.1 W0-03 (P)

testkit보다 먼저 만들어지므로 픽스처 없이 쓴다: 설정은 `TraderSettings.from_mapping({"KIWOOM_ENV": "sim", "DATA_DIR": tmp_path / "data", …})`, `wall`은 파일 안의 고정 `WallClock` 스텁, `ids`는 `SystemIdFactory()`. 표준 `sqlite3`로 원장을 직접 읽는다(가정 T-4).

| 파일 | 테스트 — 단언 |
|---|---|
| `test_migrate.py` | `test_fresh_migrate_creates_wal_ledger` — `created`, `version_after == SCHEMA_VERSION`, `journal_mode = wal`, kv `meta/*` 셋, 반환 뒤 `-wal`이 비었거나 없음 · `test_migrate_twice_is_noop` — 두 번째 `applied == ()`, `dump_schema`·시드 행 수·`meta/*` 불변 · `test_other_profile_refused` — `ConfigError`, 파일 해시 불변 · `test_newer_or_tampered_ledger_refused` — `user_version + 1`과 체크섬 변조 모두 `SchemaMismatchError`, 파일 해시 불변 · `test_refusal_keeps_what_a_crash_left` — 강제 종료가 남긴 `-wal`이 있어도 두 파일 모두 그대로다 · `test_failed_file_rolls_back_and_keeps_pre_backup` — 둘째 문장이 실패하는 가짜 `0002`(`load_migrations` 대체) → `StorageError`, `user_version` 그대로, `pre-migrate-v1-*`가 `integrity_check` 통과 · `test_load_migrations_rules` — 번호 빈틈·금지 낱말(M1·M3) → `ContractError` · `test_statements_outside_the_rules_are_refused` — M5가 허용하지 않는 문장(`END`, `SAVEPOINT`, 트리거, 뷰) |
| `test_schema.py` | `test_snapshot_matches_migrations` — `dump_schema()` == `schema_snapshot.sql`(바이트) · `test_fifty_strict_tables` — 이름 == `EXPECTED_TABLES`, 전부 `STRICT`, `WITHOUT ROWID`는 3.1절의 넷 · `test_columns_match_core_models` — 테스트 안의 표 ↔ 모델 대응표로 컬럼 == 필드(JSON은 `_json`) + 3.3절의 부기 컬럼, `NOT NULL` ⇔ 필드가 `None` 불가 · `test_check_lists_match_core_enums` — 같은 대응표의 열거형 필드마다 `IN (…)` 목록 == 열거형 값 집합 · `test_cancel_attempts_have_no_ceiling` — `attempt = 4`인 `order_actions` 행이 들어가고 0은 거부된다(3.3절) · `test_partial_index_literals_match_transitions` — 부분 인덱스 넷의 목록 == `LIVE_ORDER_STATES`, `OPEN_INTENT_STATES`, 종결 아닌 실행 상태, 살아 있는 계획 상태 · `test_core_constraint_names_exist` — `errors.CONSTRAINT_*` 셋이 `orders`의 유일 인덱스 · `test_unique_column_lists_unambiguous` — 한 표에 컬럼 목록이 같은 유일 인덱스가 둘 없다(5.5절 지도의 전제) · `test_foreign_keys` — 20개, 시드 뒤 `foreign_key_check`가 빈 결과 |
| `test_seeds.py` | `test_calendar_counts_and_fixed_dates` — 개장일 2026년 244·2027년 245, 두 해 모두 날짜마다 한 행, `2026-12-23` `normal`, `2026-12-25` `holiday`, `2026-12-26` `weekend`, `2026-12-30` 그 해 마지막 개장일, `2026-12-31` `year_end_closed`, `2027-01-04` `late_open` 10:00 · `test_year_rows` — 2026 `final`, 2027 `projected` · `test_fee_and_tax_rows` — 9 + 18행, 전부 `FeeRate`·`TaxRate` 검증 통과, `2027-01-04`에 유효한 매도세 행이 `sim`에는 있고 `mock`·`prod`에는 없다 · `test_seed_does_not_overwrite_operator` — 운영자 가져오기 뒤 `migrate` 재실행에도 그 연도 행 불변 · `test_import_calendar_replaces_year_and_validates` — 주말을 `closed`에 넣은 파일 등은 `ConfigError`(`problems` 전부)이고 아무것도 안 바뀜 · `test_import_fee_tax_upserts` · `test_universe_seed` — 서로 다른 6자 코드 57개 |

### 10.2 W1-01 (V, `sqlreg`·`may_write`는 P)

같은 웨이브의 W1-06(testkit)이 `Database`를 쓰므로 순환을 피해 **testkit 픽스처에 기대지 않는다**: 파일 안의 도우미가 10.1절처럼 원장을 만들고 `Database(settings, role=…, clock=clock, wall=clock, connect=tracked_connect)`를 직접 연다. 같은 웨이브에서 쓰는 것은 W1-04의 `testkit.virtual.virtual`, `vtime.clock.VirtualClock`, `vtime.tracked_sqlite.tracked_connect`뿐이다. 시험용 문장은 테스트가 `sqlreg.register("kv.test_…", …)`로 등록한다(`kv` 표 대상).

| 파일 | 테스트 — 단언 |
|---|---|
| `test_db_write.py` | `test_commit_returns_value_and_is_visible_after` — 읽기 연결은 커밋 뒤에만 본다, `reader(tx)`는 자기 쓰기를 본다 · `test_exception_rolls_back_and_connection_reusable` · `test_after_commit_hooks_order_and_isolation` — 등록 순서, 롤백이면 안 불림, 훅 예외는 `db_after_commit_failed` 기록 후 나머지 진행 · `test_busy_retries_whole_closure` — `COMMIT`이 잠금 오류를 내면 `fn`이 매번 깨끗한 원장에서 3번(`critical`은 9번) 불리고 `LedgerUnavailableError`, 가상 시간 0.25초(0.05 + 0.2) 경과 · `test_rival_holding_the_lock_exhausts_attempts` — 경쟁 `sqlite3` 연결이 `BEGIN IMMEDIATE`를 쥐면 시도 횟수와 대기는 같고 `fn`은 한 번도 불리지 않는다 · `test_busy_ends_while_waiting` — 첫 대기 중에 풀리면 성공하고 `stats().busy_retries == 1` · `test_durable_sets_full_then_restores` — `fn` 안에서 `PRAGMA synchronous` 2, 끝난 뒤 1 · `test_cancel_during_commit_keeps_commit` / `test_cancel_inside_fn_rolls_back` — 취소 뒤 `in_transaction` 거짓, 다음 `write` 정상, 결과는 각각 커밋됨/없음 · `test_slow_tx_logged_and_reported` — `db_tx_slow`(`elapsed_ms`)와 `tx_slow_ms()`(읽으면 `None`) · `test_critical_failure_calls_listener_once` · `test_writes_do_not_interleave` · `test_reentrant_write_is_contract_error` · `test_open_refuses_mismatch_and_leaves_no_connection` — 미마이그레이션·체크섬 변조 `SchemaMismatchError`, 다른 프로필 `ConfigError` · `test_closed_or_reader_role` — 닫힌 뒤 `LedgerUnavailableError`, `READER`의 `write`는 `WriteNotAllowedError`, `close()` 두 번 무해 · `test_wal_checkpoint_reports_frames` |
| `test_db_errors.py` | `test_param_names_and_types_checked` — 빠진·남는 이름, `datetime`·`Decimal`·`float`·`dict` 값 → `ContractError`(SQLite에 닿기 전) · `test_unique_violation_names_constraint` — 일반·부분·표현식 유일 인덱스와 기본 키(`pk_<table>`), `dup` 없으면 `ContractError` · `test_check_notnull_fk_are_contract_errors` · `test_statement_error_keeps_tx_usable` — `DuplicateKeyError`를 잡고 같은 `tx`로 계속 쓸 수 있다 · `test_write_statement_on_reader_rejected` · `test_write_methods_refuse_statements_they_cannot_report` — 5.4절의 문장 종류 ↔ 메서드 |
| `test_sqlreg.py` | `test_register_rules` — 5.6절 1~5번 위반마다 `ContractError`(이름 중복, `?`, `SELECT *`, 시간 함수, `OR IGNORE`, 따옴표로 싼 식별자, 남의 테이블 쓰기) · `test_stmt_metadata` — `params`·`writes`·`upsert`·`returning`·`kind` · `test_check_plan` — `index` 약속 누락, `scan_ok` 없는 전체 훑기 · `test_codec_roundtrip` — 시각(마이크로초가 0인 값도 27자로 저장된다)·날짜·`Decimal`·bool·enum·JSON 필드를 가진 모델의 `encode_row` → `decode_row` 동일, 깨진 행은 `ContractError` · `test_to_json_is_canonical` · `test_cursor_roundtrip_and_rejects` — `encode_cursor([1234]) == "WzEyMzRd"`, 길이 초과·타입 불일치·쓰레기 → `ContractError` · `test_check_limit` · `test_table_owner_covers_schema` |
| `test_guard.py` | `test_policy_matrix` — 50개 표 × I·U·D가 5.7절 표와 같다 · `test_api_connection_denies_other_tables` — `API` 역할의 실제 연결에서 남의 표 쓰기·`PRAGMA`·DDL → `WriteNotAllowedError`, 허용된 삽입은 통과 · `test_api_cannot_update_or_delete_commands` · `test_client_role_inserts_commands_only` |

### 10.3 W1-02 (V)

10.2절과 같은 도우미 방식이다(빌더 없이 `NewCommand`·`NewEvent`·`AuditEntry`를 직접 만든다). 같은 웨이브에서 쓰는 것: W1-01 전부(11절), W1-03 `runtime.tasks.start_task`, W1-04의 세 이름.

| 파일 | 테스트 — 단언 |
|---|---|
| `test_eventlog.py` | `test_append_same_tx_and_rollback` — 롤백하면 이벤트도 발행도 없다 · `test_publish_after_commit_in_id_order` — `fn` 안에서는 버스가 안 불리고, 구독자는 id 오름차순으로 받는다 · `test_event_added_by_the_outbox_is_published_after_its_cause` — `enqueue`가 같은 트랜잭션에 이벤트를 더해도 id 순서로 발행된다 · `test_notify_enqueued_in_same_tx` — 기록용 `NotifierPort` 스텁에 같은 `tx`, `dedupe_key = notification_dedupe_key(record)`, `event_id = record.id`; 렌더러가 `None`이면 기본 초안; `should_notify`가 거짓이면 안 불림; 묶기 전에는 건너뜀 · `test_failing_renderer_does_not_undo_the_cause` — 렌더러의 예외는 기본 초안으로 대신하고 변경은 커밋된다(`text_render_failed`) · `test_bad_payload_is_contract_error` · `test_reader_after_bounds_page` — `after` 오름차순·토픽 필터, 빈 표의 `bounds() == (0, 0)`, `page`의 네 변형이 파이썬 필터와 같은 결과, 커서로 끝까지 중복·누락 없음 |
| `tests/unit/runtime/test_bus.py` | `test_delivery_order_and_topic_filter` · `test_overflow_drops_oldest_and_logs` — `queue_size=2`에 4건 → 마지막 2건만, `dropped == 2`, `bus_overflow` · `test_handler_error_isolated` — 한 구독자의 예외가 다른 구독자·다음 항목을 막지 않는다 · `test_duplicate_name_and_closed_bus` — `ContractError`, 닫힌 뒤 `publish`는 버림 · `test_unknown_topic_is_refused` · `test_subscribing_before_the_loop_runs` — 루프 밖에서 구독해도 첫 발행부터 받는다 · `test_aclose_cancels_consumers_idempotent` — 남은 태스크 없음 |
| `test_repo_kv.py` | `test_put_get_delete_items` — `put(None)`은 `ContractError` · `test_value_that_would_not_come_back_is_refused` — 소수, 문자열이 아닌 키 → `ContractError` · `test_runtime_setting_versions` — 첫 쓰기 `version == 1`, `expected_version` 불일치 `StaleStateError(current=…)` · `test_trading_state_insert_and_cas` — 새 원장 `load() is None`, `insert_initial` 한 번만, `cas_update`는 버전이 맞을 때만 `True`, `record.version != expected + 1`은 `ContractError` |
| `test_repo_commands.py` | `test_insert_idempotent_by_key` — 같은 `(source, idempotency_key)`는 `(기존 행, False)` · `test_claim_next_priority_order_once` — `(priority, id)` 순, 두 번 청구되지 않음, 만료된 것과 허용 밖 타입은 건너뜀, 빈 `allowed_types`는 `None` · `test_finish_only_running_and_final_status` · `test_finish_records_the_reason` — 200자를 넘는 `error_message`로도 닫힌다 · `test_expire_due` · `test_requeue_or_fail_running` — `rerun_types`는 `pending`으로, 나머지는 `failed(interrupted)` · `test_audit_append_after_page` — `action_prefix`의 `%`·`_`가 글자 그대로 취급된다 · `test_sessions_create_revoke` — 같은 `sid`는 `DuplicateKeyError`, 폐기는 한 번만 `True` |

### 10.4 W2-12 · W2-13 · W2-14 (V)

픽스처 `make_settings`, `ledger_path`, `open_db`, `ids`와 빌더 `an_intent`, `a_verdict`, `an_order`, `an_order_action`, `a_fill`, `an_approval`, `a_position`, `a_plan`, `an_account_snapshot`, `a_symbol_block`, `an_agent_run`, `a_model_call`, `a_decision_outcome`, 날짜 도우미 `kst(D0, "09:00")`를 쓴다(`testing.md`, 가정 T-1). 모든 파일에 공통인 `test_page_cursor_walk`(끝까지 중복·누락 없음, 잘못된 커서 `ContractError`)는 `page`가 있는 저장소마다 둔다.

| 파일 | 테스트 — 단언 |
|---|---|
| `test_repo_intents.py` | `test_insert_idempotent` · `test_cas_state_patch_and_miss` — from 불일치 `False`·행 불변, patch 필드만 바뀜, 종결로 가며 예약을 0으로 안 주면 `ContractError` · `test_claim_for_submit_once` — `APPROVED`·미만료만, 두 번째 `False` · `test_expire_due_skips_submitting` — 반환은 바뀐 뒤의 행(`EXPIRED`, `valid_until_passed`, 예약 0) · `test_add_verdict_seq_per_stage` · `test_reserved_totals` — 열린 의도만; `as_of` 이전 접수된 살아 있는 주문의 의도는 빠지고, 그 주문이 `CANCELED`가 되면 다시 들어오고, 접수가 `as_of` 뒤면 들어온다; 매도는 `qty_by_symbol` · `test_reserved_totals_spent_cash` — `as_of` 뒤에 접수된 매수의 의도가 끝나는 커밋에서 그 돈이 `cash_krw`에서 `spent_cash_krw`(체결 금액 + 수수료)로 옮겨 간다(열린 의도가 하나도 없어도 나온다); `TERMINAL_ORDER_STATES`의 상태마다 한 번; 사슬의 앞 주문이 체결됐어도 의도가 열려 있으면 0; 접수가 `as_of` 이전(같은 시각 포함), 매도, 기준 시각 없음은 0 · `test_open_intents_filters` |
| `test_repo_approvals.py` | `test_insert_assigns_no_and_is_idempotent` · `test_decide_cas_single_winner` — 만료 시각 이후와 두 번째는 `False`, `approved`·`denied` 밖은 `ContractError` · `test_expire_due_and_cancel_for_intents` · `test_count_pending_by_run` |
| `test_repo_orders.py` | `test_insert_pending_requires_state_and_intent` — 상태·FK 위반 `ContractError` · `test_one_live_order_per_symbol` — 두 번째는 `DuplicateKeyError(CONSTRAINT_LIVE_ORDER_PER_SYMBOL)`, 첫 주문 종결 뒤에는 가능 · `test_client_key_and_broker_no_unique` — `CONSTRAINT_ORDER_CLIENT_KEY`; `cas_state`로 같은 날 같은 주문번호는 `CONSTRAINT_ORDER_BROKER_NO`, 다른 날은 허용 · `test_cas_state_same_state_patch` — `to_state ∈ from_states`. `CANCELED` 주문의 늦은 체결(F64)은 `filled_qty`와 `canceled_qty`를 함께 옮길 때만 되고, 한쪽만 바꾸면 `ContractError`에 행 불변 · `test_overfill_is_contract_error` — 행 불변(F06) · `test_insert_fill_dedupes_three_keys` — 누적 수량·체결번호·ADJ 키 각각 `False`, `fills()`는 누적 순이고 `ADJ`가 마지막 · `test_actions_attempt_unique_and_cas` — 같은 번호는 `DuplicateKeyError`, 네 번째 시도도 들어간다 · `test_live_in_states_day_queries` |
| `test_repo_positions.py` | `test_upsert_replaces_and_all_keeps_closed` · `test_cas_plan_version_and_state` — 버전·상태 불일치 `False`, `bump_version`이면 +1 · `test_plan_event_source_key_dedupe` · `test_plan_requires_position` · `test_live_plans` |
| `test_repo_account.py` | `test_save_snapshot_rejects_incomplete` · `test_snapshot_roundtrip` · `test_equity_first_latest_peak` · `test_reconcile_finish_once_and_fail_running` — `latest_reconcile`은 끝난 것만 · `test_diff_update_and_resolve_once` — `update_diff`는 준 값만 · `test_block_slot` — 같은 `(symbol, reason)` 두 번째 `False`, 풀면 다시 가능, 만료만 되고 안 풀린 행은 자리를 차지 · `test_foreign_order_upsert_rules` — `first_seen_at` 보존, `ADOPTED` 유지, 중복 의심은 OR · `test_daily_summary_upsert_and_range` |
| `test_repo_marketdata.py` | `test_upsert_quotes_keeps_newer` · `test_quotes_since_rev` — 반환 `rev`는 받은 행의 최댓값, 없으면 인자 그대로 · `test_bars_upsert_order_and_range` — `bars(n)`은 마지막 n개를 오래된 것부터, `bars_between`은 반열린 구간 |
| `test_repo_agent.py` | `test_begin_run_slot_unique` · `test_cas_status_patch` · `test_snapshot_once_per_run` · `test_save_decision_idempotent_with_items` — 두 번째 `False`·항목 불변, `decision()`의 항목 순서 = 넣은 순서 · `test_link_item_intent_once` — 같은 의도 `True`, 다른 의도 `False` · `test_outcomes_and_unlabelled` · `test_runs_in_open_and_generic` |
| `test_repo_llm_calls.py` | `test_prompt_version_conflict` — 같은 해시 `False`, 다른 해시 `ContractError` · `test_add_call_needs_run_and_prompt_version` · `test_spend_uses_run_trade_date` · `test_usage_groups_and_counts_failed` |
| `test_repo_reports.py` · `test_repo_brokerlog.py` | `test_upsert_get_dates_desc` · `test_add_calls_batch_and_page_filters` — `errors_only` · `test_calls_for_order_in_time_order` · `test_conformance_latest_and_findings` · `test_ws_frames_batch` |

### 10.5 W2-15 (V, `restore_ledger`는 P)

픽스처는 10.4절과 같고 빌더 `a_heartbeat`, `a_job_slot`, `an_agent_run`을 쓴다. `test_retention.py`는 다른 저장소(같은 웨이브)에 기대지 않으려고 대상 행을 표준 `sqlite3`로 직접 넣는다(가정 T-4). `AgentRunRepo`는 `get`만 가진 파일 안 스텁이다.

| 파일 | 테스트 — 단언 |
|---|---|
| `test_repo_ops.py` | `test_beat_own_process_rows_only` — 남의 `process` 행, 이미 있는 남의 컴포넌트 → `WriteNotAllowedError` · `test_job_run_key_idempotent_finish_once` — 200자를 넘는 `error_message`로도 닫힌다 · `test_interrupt_running` · `test_recent_starts` · `test_artifact_upsert_revives_and_delete_once` · `test_artifacts_filter_newest_first` |
| `test_backup.py` | `test_backup_creates_verified_copy` — 이름 `ledger-<YYYYMMDD>.sqlite3`, 곁 파일의 해시 == 파일 sha256, 사본이 `integrity_check` 통과·`journal_mode = delete`·`-wal` 없음, 산출물 행의 `rel_path`는 `data_dir` 기준·`created_by == actor` · `test_same_day_backup_replaces` — 산출물 id 동일 · `test_integrity_failure_keeps_previous` — 검사를 실패시키면 `StorageError`, 이전 파일·곁 파일 바이트 불변, `.tmp` 없음, 산출물 행 불변(F63) · `test_restore_roundtrip` — 백업 뒤의 쓰기가 사라지고 `stream_epoch`는 바뀌고 `ledger_id`는 같고 세션은 전부 폐기, 체크포인트 파일 없음, `pre-restore-*` 존재 · `test_restore_rejects_bad_source` — 다른 프로필 `ConfigError`, 잘린 파일 `StorageError`, 더 새 버전과 체크섬이 다른 적용 기록 `SchemaMismatchError`, 곁 파일 불일치 `StorageError`; 모두 원장 해시 불변 · `test_restore_discards_stale_wal` |
| `test_retention.py` | `test_events_by_severity_and_age` — 90일 넘은 `info` 삭제, 100일 된 `warning` 유지, 400일 된 `warning` 삭제 · `test_equity_keeps_day_last_and_peak` — 표준 `sqlite3`로 읽은 `SELECT max(equity_krw) FROM equity_snapshots`가 `prune()` 전후로 같다(`AccountRepo.peak_equity_krw()`는 같은 웨이브의 W2-13이라 부르지 않는다) · `test_account_snapshots_keep_day_last` · `test_broker_calls_keep_order_linked` · `test_only_terminal_notifications_and_finished_runs` · `test_bars_1m_only` · `test_batches_are_separate_transactions` — `PRUNE_BATCH_ROWS`를 2로 바꾸면 `stats().writes`가 묶음 수만큼 늘고 합계가 맞다 · `test_rotation_keeps_newest_and_marks_artifacts` |
| `test_checkpoints.py` | `test_open_creates_tables` — `checkpoints`·`writes` 표가 있다(langgraph-checkpoint-sqlite 3.2.0 고정), `synchronous == 1` · `test_saver_roundtrip` — `saver.aput` → `aget_tuple` · `test_thread_ids_and_delete` · `test_cleanup_orphans_and_old_terminal_only` — 실행 행 없음·8일 전 `DONE`은 삭제, 1일 전 `DONE`과 30일 된 `WAITING_APPROVAL`은 유지, 반환 == 지운 수 · `test_corrupt_file_raises_and_is_kept` · `test_discard_files` |

### 10.6 `reference.py`(W1-05) · `notifications.py`(W2-10) (V)

| 파일 | 테스트 — 단언 |
|---|---|
| `test_repo_reference.py` | `test_market_day_and_years_from_seed` — `market_day(D0)`, 시드에 없는 연도의 날은 `None`, `calendar_years()` · `test_set_market_day_upsert_and_missing_year` — 연도 행이 없으면 `ContractError` · `test_instruments_upsert_and_filter` · `test_replace_watchlist_atomic_and_fk` — 마스터에 없는 종목이면 `ContractError`이고 이전 목록 유지 · `test_fee_tax_rows_by_env` · `test_add_fee_row_dedupe` |
| `test_repo_notifications.py` | `test_enqueue_dedupe_per_chat` · `test_claim_due_order_and_filters` — `(priority, id)` 순, 미래의 `next_attempt_at`·만료분 제외, 상태 `sending` · `test_mark_only_from_sending` · `test_reset_sending` · `test_drop_overflow_low_priority_oldest_first` · `test_drop_expired` · `test_pending_count_by_approval_page` |

`reference.py`의 테스트는 W1-05가 W1-01과 같은 웨이브이므로 10.2절의 도우미 방식을 쓴다. `notifications.py`는 10.4절의 픽스처와 빌더 `a_notification_draft`를 쓴다.

## 11. 패키지 표

파일은 모두 부록 A와 같다(변경 요청 없음). "줄"은 프로덕션 코드 추정이다.

**패키지 범위의 검사** = `scripts/check.sh --own <자기 src 파일들> <자기 테스트 파일들>`: 준 파일만의 `ruff check`·`ruff format --check`·`mypy`·`pytest`이고 가드는 그 경로의 위반만 센다(`testing.md` 3.5절, 아키텍처 부록 A 규칙 6). 웨이브 1과 2에서는 여러 패키지가 `storage` 영역을 나눠 가지므로 패키지의 완료를 이것으로 판정하고, `scripts/check.sh storage`(웨이브 1은 `storage runtime`)는 그 웨이브가 끝날 때의 합동 관문이다. 웨이브 0의 W0-03은 영역을 혼자 맡으므로 `scripts/check.sh storage`를 쓴다.

| 패키지 | critical | 줄(넘치면 나눌 곳) | 같은 웨이브에서 필요한 것 | 수용 검사(브로커·LLM·Telegram 없이) |
|---|---|---|---|---|
| W0-03 | 예(주문·금액 표의 제약, 수수료·세율 시드) | Python 450 + SQL 850(3.2절을 그대로 옮긴다) + JSON 150. 나누면 ① DDL·스냅샷·`migrate`·검증 ② 시드·`import_reference` | W0-06: 빈 `storage/__init__.py`, 휠에 `.sql`·`.json` 포함(가정 T-6) | `scripts/check.sh storage` · 10.1절 전부 · 빈 디렉터리에 `migrate()` 두 번(두 번째 `applied == ()`) · `schema_snapshot.sql` 바이트 일치 · 시드 뒤 `integrity_check`·`foreign_key_check` 통과 · 거부한 원장(더 새 버전, 체크섬 변조, 다른 프로필)은 바이트 불변 |
| W1-01 | 예(모든 쓰기의 통로, 내구성, api 쓰기 가드) | 870: `db.py` 480, `sqlreg.py` 300, `guard.py` 90. 나누면 ① `sqlreg.py` + `guard.py` ② `db.py` | 테스트만: W1-04 `testkit.virtual.virtual`, `vtime.clock.VirtualClock`, `vtime.tracked_sqlite.tracked_connect` | 패키지 범위의 검사 · 10.2절 전부 · 이 패키지의 파일 가운데 `aiosqlite`를 import하는 것은 `db.py`뿐(가드) |
| W1-02 | 예(거래 상태, 운영자 명령, 로그인 세션) | 850: `eventlog.py` 200, `runtime/bus.py` 150, `kv.py` 170, `commands.py` 330. 나누면 ① `eventlog.py` + `bus.py` ② `kv.py` + `commands.py` | W1-01: `storage.db`의 `Database`, `RepoBase`, `LedgerTx`, `as_ledger_tx`, `storage.sqlreg`의 `register`, `encode_row`, `decode_row`, `to_json`, `from_json`, `encode_cursor`, `decode_cursor`, `check_limit` · W1-03: `runtime.tasks.start_task` · 테스트: W1-04의 세 이름 | 패키지 범위의 검사 · 10.3절 전부 · 등록된 문장의 `explain_all()`이 빈 결과 |
| W2-12 | 예(의도·주문·체결·승인) | 950: `intents.py` 300, `approvals.py` 190, `orders.py` 460. 나누면 `orders.py` | 없음 | 패키지 범위의 검사 · 10.4절의 세 파일(네 번째 취소 시도, `reserved_totals`의 예약과 지출 포함) · `explain_all()` 빈 결과 |
| W2-13 | 예(포지션·현금 스냅샷·종목 차단) | 990: `positions.py` 230, `account.py` 560, `marketdata.py` 200. 나누면 `account.py` | 없음 | 위와 같음(10.4절의 세 파일) |
| W2-14 | 아니오(판단 기록·LLM 사용량·브로커 로그. 주문 경로가 아니다) | 820: `agent.py` 380, `llm_calls.py` 170, `reports.py` 70, `brokerlog.py` 200. 나누면 ① `agent.py` ② 나머지 | 없음 | 위와 같음(10.4절의 네 파일) |
| W2-15 | 예(원장 전체의 백업·복원, 세션 보존·폐기, heartbeat) | 760: `ops.py` 230, `backup.py` 420, `checkpoints.py` 110. 나누면 `backup.py` | 없음(`AgentRunRepo`는 포트로 받고 테스트는 스텁) | 패키지 범위의 검사 · 10.5절 전부 · 백업 → 복원 왕복이 실제 파일로 통과 |

`reference.py`(약 220줄)와 `notifications.py`(약 200줄)는 각각 W1-05·W2-10의 규모에 들어 있다. `reference.py`는 W1-02와 같은 것을 W1-01에서 쓴다.

웨이브 1의 순서: W1-02와 `reference.py`의 테스트는 실제 SQLite가 필요해 `testkit.fakes`로 대신할 수 없다. 그래서 웨이브 1 안에서 (W1-03, W1-04) → W1-01 → (W1-02, W1-06) → (W1-05, W1-10)의 순서로 수용한다(아키텍처 부록 A 웨이브 1의 수용 순서). W1-02는 W1-03의 `runtime.tasks.start_task`도, W1-05는 W1-06의 `testkit.dates`도 쓴다. 앞선 패키지가 병합되기 전에는 5절의 시그니처에 맞춰 코드를 쓰고 테스트 실행만 미룬다.

## 12. 계약 변경 요청

**열린 요청은 없다.** CR-STO-01, CR-STO-02(= `api.md`의 CR-API-01), CR-STO-03(= `marketdata.md`의 CR-MD-02)은 결정되어 아키텍처와 이 문서에 들어갔다. 이 문서는 계약 1.2.0(`about.CONTRACT_VERSION`)과 맞는다.

**남아 있는 한계**(고치지 않고 알고 쓰는 것):

- `quotes_latest`에는 매수·매도 1호가가 없다. SSE `quote` 프레임의 `bid1`·`ask1`은 계약 1.x에서 항상 null이다(아키텍처 13.4절).
- 마이그레이션은 `0001` 하나이고 `SCHEMA_VERSION`은 1이다. 버전을 올리는 길(사전 백업 → `0002` 적용)은 테스트의 가짜 `0002`로만 돌려 보았다(10.1절).
- 이 문서의 SQL은 SQLite 3.55.0에서 돌려 보았다. 런타임 이미지의 3.46.1에서 처음 도는 것은 계약 테스트(W5-01, 가정 T-5)다.
- 모의투자가 매도세를 매기는 방식은 "needs the official spec"이다. 추정과 실제의 차이는 대사의 보정(ADJ) 행이 흡수한다. `prod`·`mock`의 수수료율과 유니버스 후보 목록은 기억으로 적은 값이고, 운영자가 확정할 때까지 `confidence = recall`로 남는다(4.5절).
- 온라인 `VACUUM`을 하지 않는다. 지운 행의 자리는 다시 쓰이지만 원장과 체크포인트의 파일 크기는 줄지 않는다.

결정으로 남기는 것: ① 5.3절의 "정착" 규칙은 아키텍처 5.8절의 "`asyncio.shield` 아래 롤백"과 같은 보장을 태스크 없이 낸다 ② 8.3절은 9.3절보다 한 행(역대 최고 평가액)을 더 남긴다 ③ 7.6절 `reserved_totals`는 `execution.md` 2.8절의 술어로 예약을 세고, 지출(`spent_cash_krw`)을 같은 문장에서 함께 읽는다 ④ 복원은 모든 세션을 폐기한다(8.4절).

## 13. 다른 영역에 대한 가정

| id | 문서 · 패키지 | 가정 |
|---|---|---|
| T-1 | `testing.md` · W1-04, W1-06, W1-10 | 픽스처 `make_settings`, `ledger_path`, `open_db: Callable[[Clock], AbstractAsyncContextManager[DatabasePort]]`, `ids`, `log_records`; `testkit.virtual.virtual`; `testkit.db.ledger_rows(ledger_path, sql, params)`; 10.4~10.6절에 적은 빌더; 날짜 상수 `D0` 등과 `kst(day, "HH:MM")` |
| T-2 | `testing.md` · W1-04 | `vtime.tracked_sqlite.tracked_connect(database, *, iter_chunk_size=64, **kwargs)`가 5.3절의 연결 계약을 지킨다. 특히 추적 연결 둘 사이의 `backup(target)`, `set_authorizer`, 취소된 대기자의 문장이 끝까지 실행되는 것 |
| T-3 | `testing.md` · W1-06, W4-04 | `testkit.db.migrate_ledger`는 `storage.migrate.migrate(settings, wall=<고정 WallClock>, ids=ids)`를, `app/simday.py`의 `prepare_run_dir(settings, ids, wall)`은 가상 시계를 `wall`로 넘겨 같은 함수를 부른다(그쪽 S-1). `open_database`는 `Database(settings, role=LedgerRole(process.value), clock=clock, wall=wall, connect=connect)`를 만들고 `open()`·`close()`를 부른다(생성과 열기가 나뉜다 — 그쪽 S-2) |
| T-4 | `testing.md` 2.2절 규칙 5 | 저장 영역 자신의 단위 테스트는 `Database`·`migrate()`를 직접 부르고(`open_database`·`migrate_ledger`가 "유일한 자리"라는 말의 예외), `test_schema.py`·`test_seeds.py`·`test_retention.py`·`test_backup.py`는 표준 `sqlite3`로 표를 직접 읽고 쓴다 |
| T-5 | `testing.md` · W5-01 | `tests/contract/storage/*`는 `sqlreg.all_statements()`·`explain_all(conn)`, `guard.WRITE_POLICY`·`may_write`, `migrate.dump_schema`를 쓰고 런타임 이미지(SQLite 3.46.1)에서 돈다. `explain_all`은 모든 저장소 모듈을 import한 뒤 부른다 |
| T-6 | `testing.md` · W0-06 | `pyproject.toml`의 휠 설정이 `storage/migrations/*.sql`, `storage/seeds/*.json`, `storage/schema_snapshot.sql`을 싣는다. 두 데이터 디렉터리에는 `__init__.py`가 없다 |
| O-1 | `ops.md` · W4-03 | CLI가 프로필 락을 쥐고 `storage.migrate.migrate`, `storage.migrate.import_reference(settings, path, wall=…, actor=…)`, `storage.backup.restore_ledger(settings, source, wall=…, ids=…)`를 부르고 감사 행을 쓴다. **`calendar import`는 `ReferenceRepo.set_market_day` 반복이 아니라 `import_reference`다**(연도 행과 세율 행은 포트로 만들 수 없다). `restore`는 api도 멈춘 뒤에 한다 |
| O-2 | `ops.md` · W1-03 | `runtime.tasks.start_task(coro, *, name) -> asyncio.Task[T]` |
| O-3 | `ops.md` · W4-01 | `db.set_fault_listener(…)`를 거래 상태 서비스의 동기 정지 경로(메모리 플래그 → `HALTED(ledger_fault)`)에 잇는다 |
| O-4 | `ops.md` · W4-01 | 배선: 4단계에서 `Database(…)`와 저장소를 만들고(모든 저장소 모듈 import), `open_ledger`가 `db.open()`, `close_ledger`가 `db.close()`. `EventWriter.bind_notifier(notifier, render)`, `SystemGuard(tx_slow_ms=db.tx_slow_ms)`, `LedgerMaintenance`를 `MaintenancePort`로, `open_checkpoints`·`close_checkpoints`는 8.5절의 코드대로 |
| O-5 | `ops.md` · W3-08 | `calendar.set_day` 처리기는 `ReferenceRepo.calendar_years()`에 그 연도가 있는지 먼저 본다. `backup.run` 처리기와 `maintenance_daily`는 `MaintenancePort`만 부르고 실패 알림(F63)을 낸다. heartbeat 작성기는 자기 프로세스의 `Heartbeat.process`만 쓴다 |
| N-1 | `notify_reporting.md` · W2-11 | `notify/texts.py`가 `EventRenderer`(6.1절: `EventRecord`를 받아 `NotificationDraft` 또는 `None`) 모양의 렌더러를 내놓는다 |
| N-2 | `notify_reporting.md` · W2-10 | `NotifierPort.enqueue` 구현이 채팅별로 `NotificationRepo.enqueue(tx, draft, chat_id)`를 부르고, 넘침 처리(`drop_overflow`)와 `notify.dropped` 이벤트를 맡는다. `storage/repos/notifications.py`를 7.5절대로 구현하고 10.6절의 테스트를 쓴다 |
| E-1 | `execution.md`, `risk.md` | 전이의 합법성과 초과 체결은 호출자가 문장 전에 검사한다(`CHECK` 위반은 `ContractError`로만 보인다). 어떤 쓰기가 `durable`·`critical`인지는 호출자가 정한다. FK 순서: 의도 → 주문·판정·승인(`RECOVERY` 의도 → `insert_adopted`), 포지션 → 계획 |
| E-2 | `execution.md` 2.8절 · S-3 | `reserved_totals(not_reflected_as_of=…)`의 예약은 2.8절과 같은 술어로 센다("그 주문이 지금도 브로커에 살아 있다"까지). `portfolio/funds.py`의 `cash_headroom`은 이 호출 한 번이 준 `cash_krw`와 `spent_cash_krw`를 **둘 다** 뺀다(아키텍처 7.3절). 의도의 예약은 의도가 끝날 때까지 줄이지 않고 끝나는 문장에서 0으로 만든다 |
| E-3 | `execution.md` | 만료됐지만 풀지 않은 차단이 있으면 `set_block`은 `False`다. 다시 걸려면 먼저 `clear_block` |
| R-1 | `risk.md` | 낙폭의 기준은 `AccountRepo.peak_equity_krw()`이고 보존 정리가 그 값을 바꾸지 않는다 |
| G-1 | `agent.md` · W3-15 | 실행 행(`begin_run`)의 커밋이 그래프의 첫 체크포인트보다 먼저이고 스레드 id는 `run_id`다(`cleanup_checkpoints`가 살아 있는 실행을 고아로 보지 않는다). `ensure_prompt_version`은 `add_call`보다, `begin_run`은 스냅샷·판단·호출 기록보다 먼저다. `RunRegistry`는 `CheckpointStore.saver`를 받기만 하고 그쪽 테스트는 `CheckpointStore.open(tmp_path / …)`를 쓴다 |
| M-1 | `marketdata.md` · W1-05 | `upsert_instruments`가 `replace_watchlist`보다 먼저다. `storage/repos/reference.py`를 7.4절대로 구현하고 10.6절의 테스트를 쓴다. 유효한 수수료·세율 행을 고르는 것(F24)과 연도 없음의 처리(F23)는 `market/`의 일이다 |
| M-2 | `marketdata.md`, `ops.md` · W4-01 | 조립 루트가 `storage.migrate.read_universe_seed()`를 유니버스 구성기에 넘긴다 |
| P-1 | `api.md` · W2-16, W4-01 | `readmodels.py`는 `sqlreg.register`·`encode_cursor`·`decode_cursor`와 `RepoBase`를 쓰는 읽기 전용 소유자다. api는 `Database(settings, role=LedgerRole.API, tail=True)`를 열고 꼬리 읽기용으로 `EventReader(db, use_tail=True)`, `SqliteMarketDataRepo(db, use_tail=True)`를 만든다. `quotes_latest`에 호가 컬럼은 없다(12절). `readmodels`의 문장 가운데 `scan_ok=True`는 `day_counters` 하나다(5.6절 7번) |
| B-1 | `broker.md` | 취소 호출의 기록 행에 `action_id`와 함께 `order_id`도 단다(`calls_for_order`와 보존 정리의 "주문에 묶인 행"). 본문은 넣기 전에 가린다 |
| S-1 | `simulator.md` | 시뮬레이터는 `env = sim` 시드의 수수료·세율(4.5절)로 매긴다 |
| D-1 | `deploy.md` | 데이터 볼륨은 로컬 파일 시스템이고 trader·api·migrate 컨테이너 모두 읽기·쓰기로 붙인다(WAL은 읽는 쪽도 `-shm`에 쓴다). 런타임 이미지의 SQLite는 3.46.1 이상이다. `migrate` 서비스가 trader·api보다 먼저 끝난다 |

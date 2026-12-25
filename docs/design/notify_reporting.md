# notify_reporting.md — Telegram 알림·명령과 리포팅

상태: 상세 설계(구현 전). 구속 문서는 `docs/ARCHITECTURE.md`와 `src/kiwoom_agent/core/`이고, 이 문서는 그 둘이 남겨 둔 것만 정한다. 이 문서는 아키텍처 17절에 등록된 상세 문서 13개 가운데 하나다(`ops.md` 행의 "Telegram 문구(한국어)·명령 문법, outbox 정책, 리포트·내보내기 배치(파일·열)"와 `testing.md` 행의 "원장만으로 판정하는 불변식"을 넘겨받았다).

## 0. 읽기 안내

구현자는 자기 패키지의 행만 읽는다. "이 문서" 열의 절, "아키텍처" 열의 절, "core" 열의 심볼이 전부다.

| 패키지 | 파일 (`src/kiwoom_agent/` 기준) | 이 문서 | 아키텍처 | core 모듈·심볼, 다른 상세 문서 |
|---|---|---|---|---|
| W2-10 Telegram 송신 | `notify/telegram_client.py`, `notify/outbox_worker.py`, `storage/repos/notifications.py` | 1, 2, 3, 7, 8, 9, 10(S-·O-·T-·R- 행) | 4.3~4.5, 5.5, 5.7, 5.8, 5.10, 7.7(5·7단계, T8·T9), 11.5, 12.2, 16절 F58 | `models_ops`: `NotificationDraft`, `Notification`, `NotificationPatch`, `NotificationFilter` · `ports_services`: `NotifierPort`, `EventPublisher` · `ports_repos`: `DatabasePort`, `Tx`, `NotificationRepo`, `ApprovalRepo.get`, `IntentRepo.get` · `events`: `NewEvent`, `NotifyDropped` · `ids.approval_notification_key` · `enums`: `NotificationStatus`, `NotificationOp`, `ComponentStatus`, `ApprovalStatus` · `clock.Clock` · `models_agent.ApprovalRequest`, `models_trading.OrderIntent`, `model.JsonObject` · `errors.LedgerUnavailableError` · `settings.TraderSettings`의 `telegram_*`, `shutdown_notify_drain_s` · `storage.md` 2, 3.2(12번), 5.4~5.7, 7.1, 7.5, 10.6 |
| W2-11 Telegram 수신·문구 | `notify/texts.py`, `notify/poller.py` | 1, 2, 3.1.2(중립 버튼 배치), 3.3.1(`ApprovalTexts`), 4, 7, 8, 9, 10 | 3.3(I-10·I-11), 3.4(상태와 사유가 막는 것), 5.5, 5.7, 5.10, 6.7, 6.8, 7.6, 11.5, 11.8, 12.2, 16절 F23·F33·F34·F53·F59·F60 | `events`: `EventRecord`, `event_spec`, 4.3절 표의 payload 모델 · `commands`: `CommandPayload`, `new_command`, `TradingKill`, `TradingPause`, `TradingResume`, `TradingFlatten`, `OrderCancelAll`, `ReconcileRunCmd`, `SymbolBlockCmd`, `SymbolUnblockCmd`, `ApprovalDecide`, `KillResult`, `IntentIdsResult`, `parse_command_payload`, `parse_command_result` · `ids`: `telegram_idempotency_key`, `telegram_actor`, `approval_callback_data`, `parse_approval_callback`, `IdFactory` · `models_ops`: `NotificationDraft`, `CommandRecord`, `AuditEntry`, `TradingStateRecord`, `CommandFilter` · `ports_repos`: `DatabasePort`, `KvRepo`, `KV_TELEGRAM_UPDATE_OFFSET`, `CommandRepo`, `AuditRepo`, `NotificationRepo.by_dedupe_key`, `ApprovalRepo`, `PositionRepo`, `OrderRepo`, `AccountRepo`, `MarketDataRepo.latest_quotes`, `ReferenceRepo.instruments` · `ports_services`: `NotifierPort`, `TradingStatePort`, `MarketCalendarPort`, `EventBus`, `Subscription` · `models_agent.ApprovalRequest`, `models_trading.OrderIntent` · `models_account`: `EquityPoint`, `PositionPlan` · `model`: `JsonObject`, `JsonPlain` · `clock`: `Clock`, `WallClock` · `settings.TraderSettings` · `enums` 전체(라벨 표) · `transitions.permits` · `errors`: `CalendarMissing`, `CommandRejected`, `LedgerUnavailableError` · `timeutil`, `money` · `ops.md` 7.1.2절(거절·실패한 명령의 `result`), 7.2절(kill·flatten 결과 값의 뜻) |
| W3-16 리포팅 A | `reporting/outcomes.py`, `reporting/metrics.py`, `reporting/report.py`, `reporting/calibration.py` | 1, 2.2~2.5, 5, 7, 8, 9, 10 | 4.3, 5.2, 5.7, 5.8, 6.4(`ReportingPort`), 7.3(대사), 10.1(비용 모델), 12.1(`close`, `eod_report`, `maintenance_daily`), 14.5(S20) | `ports_services`: `ReportingPort`, `MarketCalendarPort`, `CostPort`, `EventPublisher` · `ports_repos`: `DatabasePort`, `OrderRepo`, `IntentRepo`, `PositionRepo`, `AccountRepo`, `AgentRunRepo`, `LlmCallRepo`, `ReferenceRepo`, `MarketDataRepo`, `ReportRepo`, `OpsRepo`, `EventRepo` · `models_account`: `DailySummary`, `EquityPoint`, `ReconcileRun`, `ReconcileDiff`, `LedgerAdjustment` · `models_agent`: `OutcomeLabel`, `StoredDecision`, `DecisionItem`, `ContextSnapshot`, `CandidateRow`, `LlmUsage` · `models_ops`: `ReportBlock`, `DailyReport`, `Artifact`, `EventFilter` · `models_market`: `FeeRate`, `ActiveRates`, `Bar`, `Instrument` · `models_trading`: `Order`, `Fill`, `OrderIntent`, `RiskVerdict`, `IntentFilter` · `money`: `pct_change`, `charge_krw`, `quantize_pct` · `events`: `NewEvent`, `DailyPublished` · `enums`: `ReportBlockKind`, `Severity`, `Side`, `RunKind`, `BarInterval`, `OutcomeHorizon`, `InstrumentClass`, `RateSource`, `RateConfidence`, `FeeTaxSource`, `Rounding` · `errors`: `CalendarMissing`, `LedgerUnavailableError` · `clock.Clock` · `settings.CommonSettings` · `agent.md` 10절(라벨의 정의) |
| W3-17 리포팅 B | `reporting/export.py`, `reporting/invariants.py` | 1, 2.2~2.5, 5.4.1(블록 골격), 6, 7, 8, 9, 10 | 4.3(`doctor`·`testkit`의 import 예외), 5.5, 5.7, 8.1, 8.2, 8.5, 8.6, 9.1, 9.2, 14.4(I2·I3·I7·I8·I10·I11·I12·I14) | `models_ops`: `Artifact`, `ArtifactFilter`, `DailyReport`, `ReportBlock`, `EventFilter` · `models_account`: `DailySummary`, `EquityPoint`, `ReconcileRun` · `models_trading`: `Order`, `Fill`, `OrderIntent`, `RiskVerdict`, `IntentFilter` · `models_agent.DecisionRecord` · `ports_repos`: `DatabasePort`, `OpsRepo.add_artifact`, `ReportRepo`, `OrderRepo`, `IntentRepo`, `AgentRunRepo`, `AccountRepo`, `LlmCallRepo`, `EventRepo`, `ReferenceRepo` · `ports_services.EventPublisher` · `events`: `NewEvent`, `ExportFinished` · `enums`: `ArtifactKind`, `ReportBlockKind`, `OrderState`, `IntentState`, `RunStatus`, `PlanState` · `transitions`: `LIVE_ORDER_STATES`, `OPEN_INTENT_STATES`, `TERMINAL_RUN_STATUSES` · `errors.LedgerUnavailableError` · `clock.Clock` · `settings.CommonSettings` · `storage.md` 3.2절 DDL(불변식 SQL이 읽는 표) |

## 1. 범위

| 이 문서가 정하는 것 | 정하지 않는 것 → 주인 문서 |
|---|---|
| Bot API 클라이언트(`TelegramClient`)의 메서드·오류 분류·기한 | 로그 가림 규칙 `Redactor`(R2: `/bot…/`) → `ops.md` 3.1절 |
| outbox 정책: 넣기 알고리즘, 송신 순서·간격·재시도·만료·넘침, 승인 메시지의 생성과 수정 | `notifications` 표의 DDL과 저장소 SQL → `storage.md` 3.2·7.5절(구현 파일은 W2-10 소유) |
| poller: 장폴링, offset 선저장, 허용 목록, 명령 문법, 확인 버튼, 승인 콜백, 결과 알림 | 명령 처리기의 전제·결과, 감사 행(`command:<type>`), 디스패처 → `ops.md` 7절 |
| 모든 한국어 Telegram 문구(이벤트 알림, 승인, 확인, 결과, 조회 응답, 아침 안내) | 어떤 이벤트가 알림이 되는가(`TelegramRule`, `should_notify`, 묶음 키) → `core/events.py`, 이벤트를 outbox로 넘기는 자리 → `storage.md` 6.1절(`EventWriter.bind_notifier`) |
| `ReportingPort` 구현: 일일 집계식, 리포트 블록의 모양, 결과 라벨링의 구현, 수수료 보정 알고리즘 | 결과 라벨의 **정의**(대상·기준 시각·식) → `agent.md` 10절. 비용 요율의 선택 규칙(`CostPort.rates`) → `marketdata.md` |
| 내보내기 묶음: 디렉터리, 파일 이름, CSV 열, Markdown 구성, `artifacts` 행 | 리포트 화면 렌더링 → `frontend.md`(W2-26). 다운로드 경로 → `api.md` |
| 원장만 보는 불변식 I2·I3·I7·I8·I10·I11·I12·I14의 SQL과 위반 문자열 | I1·I4·I5·I6·I9·I13과 `check_all` → `testing.md` 7.4절. `doctor --ledger` 출력 → `ops.md` 10.3절 |
| 조립 루트가 import할 구현 클래스·생성자·루프 이름 | 조립 순서, `LoopSpec` 등록, heartbeat 탐침, 작업(`morning_notice`, `close`, `eod_report`)의 단계 → `ops.md` 5·8절 |

## 2. 공통 규칙

### 2.1 구속되는 DO / DO NOT (연구 색인 원문)

`BRIEF` 3.9절에 따라 이 문서가 다루는 라이브러리의 해당 줄을 원문 그대로 옮긴다. 구현은 줄마다 대응하는 자리가 있어야 한다(괄호가 그 자리다).

| | 줄 | 근거 |
|---|---|---|
| DO | HTML parse mode with `escape_html`; JSON POST; split at 4096 (3.1.3절, 4.2절) | l9 §2 |
| DO | Long-poll with read timeout = `timeout + 10`; persist the offset before dispatch; `skip_backlog()` and `max_command_age` at start (4.5.2절) | l9 §4, §9.3 |
| DO | Gate approvals with one SQL `UPDATE ... WHERE status='pending' AND expires_at > now` and `rowcount == 1` (권위는 `approval.decide` 처리기의 CAS다. poller는 판정하지 않는다 — 4.5.5절) | l9 §5.5 |
| DO | Answer the callback first, then work, then edit; treat `callback_data` (≤64 bytes) as untrusted; check chat id and user id (4.5.3~4.5.5절) | l9 §5, §6 |
| DO | Send through a bounded queue; on 429 sleep `retry_after + 0.5` (3.3.4절) | l9 §3, §9 |
| DO NOT | Call `raise_for_status()` or leave httpx at INFO: both print the bot token (it is in the URL) (3.1.3절) | l9 §8 |
| DO NOT | Run two pollers on one token (use a second bot for mock/paper) (프로필마다 봇 토큰이 다르다 — 11절 Q-5) | l9 §4 |
| DO NOT | Hard-code Bot API facts: all of them are recall in this note (Bot API 이름은 `notify/telegram_client.py` 한 파일의 상수에만 둔다 — 3.1.1절) | l9 §0, §10 |
| DO | Set all four timeouts and add `asyncio.timeout()` for a total deadline (`read` is per chunk) (총 기한은 주입된 시계의 `wait_for`로 건다 — 3.1.3절) | l4 §1.3 |
| DO | Put `verify`, `limits`, `retries` on `AsyncHTTPTransport` when passing `transport=`; client-level values are then ignored (3.1.3절) | l4 §1.4, §1.5 |
| DO | Set the `httpx` logger to WARNING; INFO lines contain full URLs (3.1.3절) | l4 §1.6; l9 §8 |
| DO NOT | Catch `TimeoutError` or `OSError` for httpx failures; catch `httpx.TransportError` subclasses (3.1.4절. 내장 `TimeoutError`는 `Clock.wait_for`의 총 기한에만 잡는다) | l4 §1.10 |
| DO NOT | `await` Kiwoom, Anthropic or Telegram inside a transaction (3.3.3절: 청구 → 커밋 → 전송 → 기록) | l6 §0 |

비밀(`BRIEF` 3.8절): 봇 토큰은 URL 경로에만 들어가고 로그·이벤트·원장·오류 메시지·내보내기 파일에 나타나지 않는다. `TelegramError`의 문자열과 `notifications.last_error`는 주입받은 `redact`를 거친 200자 이하 문자열이다.

### 2.2 시계

| 쓰임 | 시계 | 비고 |
|---|---|---|
| 원장 도장(`sent_at`, `next_attempt_at`, `expires_at` 비교, `generated_at`, `labelled_at`, `created_at`) | `tx.now` | 업무 시계. 트랜잭션 밖에서 필요하면 `clock.now()` |
| 전송 간격, 429·백오프 대기, 유휴 대기, 장폴링·호출 총 기한, 확인 버튼 TTL | `pacer`(`Clock`) | `ops.md` 2.4절의 페이서: 가상 하루에서는 업무 시계, 그 밖에는 `SystemClock` |
| Telegram 메시지 나이 | `wall.wall_now()` | Telegram의 작성 시각은 실제 시각이다. 가상 하루에서는 `VirtualClock`이 `WallClock`도 구현한다 |
| 명령의 `created_at`·`expires_at`, 감사 행의 `at` | `tx.wall` | `core.commands.new_command(wall_now=tx.wall)` |
| `flush`의 기한 | `clock` | 종료 단계의 기한은 업무 시계다(`ops.md` 6절) |

`notify/outbox_worker.py`, `notify/poller.py`, `notify/texts.py`, `reporting/**`는 가드 `test_time_sources.py`의 TIME·THREAD 허용 목록에 없다. `datetime.now`, `time.*`, `asyncio.sleep(x≠0)`, `asyncio.wait_for`, `asyncio.timeout`, `asyncio.to_thread`, `asyncio.create_task`를 쓰지 않는다(`asyncio.sleep(0)`은 허용). `notify/telegram_client.py`는 TIME 허용 목록에 있지만 주입된 시계만 쓴다(가상 루프는 실제 타이머를 거부한다).

### 2.3 계층과 import

| 모듈 | 계층 | import해도 되는 것 | 금지 |
|---|---|---|---|
| `notify/telegram_client.py` | L2 | 표준 라이브러리, `httpx`, `pydantic.SecretStr`, `core` | 다른 `notify` 모듈, `storage` |
| `notify/outbox_worker.py` | L2 | 표준 라이브러리, `core`, `notify.telegram_client` | `notify.texts`, `notify.poller`(같은 웨이브: `ApprovalTexts` 프로토콜로 받는다) |
| `notify/texts.py` | L2 | 표준 라이브러리, `core` | `httpx`, 다른 `notify` 모듈 |
| `notify/poller.py` | L2 | 표준 라이브러리, `core`, `notify.texts` | `httpx`, `notify.telegram_client`, `notify.outbox_worker`(같은 웨이브: 4.5.1절의 프로토콜로 받는다) |
| `storage/repos/notifications.py` | L1 | `storage.md` 7.1절대로 | — |
| `reporting/{outcomes,metrics,report,calibration}.py` | L4 | 표준 라이브러리, `core`, 서로(W3-16 안) | `reporting.export`, `reporting.invariants`(같은 웨이브: 5.1절의 프로토콜·콜러블로 받는다), `notify`, 구현 클래스 |
| `reporting/export.py` | L4 | 표준 라이브러리(`csv`, `hashlib`, `os`, `pathlib`), `core` | W3-16의 모듈, `pandas`, `jinja2` |
| `reporting/invariants.py` | L4 | 표준 라이브러리(`asyncio`, `sqlite3`, `json`, `urllib.parse`), `core.enums`, `core.transitions`, `core.timeutil`, `core.errors` | 그 밖의 전부(`app/doctor.py`와 `testkit/invariants.py`가 import한다) |

다른 영역과의 호출은 전부 `core/ports_*.py`의 포트다. 구현 클래스 이름(`TelegramClient`, `OutboxNotifier`, `Poller`, `Texts`, `InstrumentNames`, `ReportingService`, `Exporter`, `check_ledger`, `check_ledger_async`)은 조립 루트(`ops.md` 8절)에만 나타난다.

### 2.4 모듈 상수

설정 카탈로그는 동결됐으므로 아래 값은 모듈 상수다(`Final`). 설정으로 올릴 필요가 생기면 `# CONFIG-REQUEST` 주석을 달고 `docs/requests/`로 요청한다.

| 상수 | 값 | 파일 | 뜻 |
|---|---|---|---|
| `CALL_TOTAL_S` | 20.0 | `telegram_client.py` | 장폴링이 아닌 호출 한 번의 총 기한 |
| `POLL_TOTAL_SLACK_S` / `POLL_READ_SLACK_S` | 15.0 / 10.0 | `telegram_client.py` | 장폴링의 총 기한 = `timeout_s + 15`, read 타임아웃 = `timeout_s + 10` |
| `RETRY_AFTER_DEFAULT_S` | 5.0 | `telegram_client.py` | 429인데 `retry_after`를 못 읽었을 때 |
| `OUTBOX_BATCH` | 1 | `outbox_worker.py` | 한 번에 청구하는 행 수(충돌 시 `sending`으로 남는 행을 1개로 묶는다) |
| `OUTBOX_IDLE_MAX_S` / `OUTBOX_RETRY_POLL_S` | 30.0 / 1.0 | `outbox_worker.py` | 대기 행이 없을 때 / 재시도 시각을 기다리는 행만 있을 때의 깨어나는 간격 |
| `OUTBOX_BACKOFF_BASE_S` / `OUTBOX_BACKOFF_CAP_S` | 2.0 / 300.0 | `outbox_worker.py` | 지수 백오프(아키텍처 5.10절의 상한 300초) |
| `RATE_LIMIT_PAD_S` | 0.5 | `outbox_worker.py` | 429 뒤 `retry_after`에 더하는 여유 |
| `AUTH_PAUSE_S` | 300.0 | `outbox_worker.py` | 401 뒤 전체 송신을 쉬는 시간 |
| `URGENT_MAX_PRIORITY` / `URGENT_TTL_S` | 1 / 86400 | `outbox_worker.py` | 긴급 알림의 우선순위 상한(0·1은 횟수로 버리지 않는다, 3.3.4절) / 긴급 초안에 `expires_at`이 없을 때 채우는 만료 |
| `TEXT_SOFT_MAX` | 3800 | `texts.py` | 한 메시지의 글자 수 상한(4096의 단위가 미확인이라 여유를 둔다 — 11절 Q-1) |
| `EXITS_DOWN_REASONS` | `frozenset({StateReason.CALENDAR_MISSING, StateReason.CRASH_LOOP})` | `texts.py` | 상태 표가 허용해도 청산이 나가지 않는 사유(4.2절 8번) |
| `POLL_BACKOFF_MIN_S` / `POLL_BACKOFF_MAX_S` | 1.0 / 30.0 | `poller.py` | 수신 실패 백오프(아키텍처 5.10절) |
| `UNAUTH_AUDIT_INTERVAL_S` | 600.0 | `poller.py` | 같은 (사용자, 채팅)의 거부 감사 행 최소 간격 |
| `CONFIRM_MAX_PENDING` | 20 | `poller.py` | 메모리에 두는 확인 대기의 최대 수(넘으면 가장 오래된 것을 버린다) |
| `RESULT_SWEEP_WINDOW_S` | 900 | `poller.py` | 시작 때 결과 알림을 다시 맞출 명령의 나이 한도 |
| `REPLY_TTL_S` | 120 | `poller.py` | 조회 응답·안내 문구의 만료 |
| `REPORT_TABLE_MAX_ROWS` | 200 | `report.py` | 리포트 블록의 표 한 개의 최대 행 수 |
| `DAY_SCAN_MAX_ROWS` | 5000 | `report.py`, `export.py` | 2.5절의 하루 읽기가 모으는 그날 행의 최대 수 |
| `SELECTION_MIN_SAMPLES` | 20 | `outcomes.py` | 선택 가치의 "표본 부족" 문턱(`agent.md` 10절) |
| `CALIBRATION_MIN_OBS` | 1 | `calibration.py` | 보정에 필요한 관측 주문 수 |
| `CALIBRATION_DECIMALS` | `(3, 4, 5, 6)` | `calibration.py` | 후보 요율의 소수 자릿수(작은 쪽부터) |
| `EXPORT_EVENT_MIN_SEVERITY` | `Severity.NOTICE` | `export.py` | `events.csv`에 넣는 최소 심각도 |
| `LEDGER_BUSY_TIMEOUT_MS` | 2000 | `invariants.py` | 읽기 전용 연결의 `busy_timeout` |

### 2.5 그날의 이벤트·대사 읽기 (W3-16·W3-17 공통)

이벤트의 `trade_date` 열은 낸 쪽이 채운 것만 있으므로(`system.*`, `broker.*`, `notify.dropped` 등은 비어 있다) `EventFilter.trade_date`로 하루를 고르지 않는다. 리포트 블록과 `events.csv`는 같은 규칙으로 읽는다(두 패키지가 서로 import하지 않으므로 각자 비공개 함수 `_day_events(event_repo, d, flt) -> tuple[list[EventRecord], bool]`로 구현한다):

1. `cursor = None`에서 시작해 `page = await event_repo.page(flt, cursor, 200)`을 되풀이한다(`id` 내림차순 — 최신부터).
2. 항목마다 `day = timeutil.trade_date_of(record.ts)`: `day > d`면 건너뛰고, `day == d`면 모으고, `day < d`면 끝낸다.
3. `page.next_cursor`가 없으면 끝낸다. 모은 행이 `DAY_SCAN_MAX_ROWS`에 이르렀는데 그날 행이 더 있으면 끝내고 `capped = True`. 건너뛴 행(더 새로운 날)은 세지 않는다 — 세면 지난 날의 내보내기가 비어 버린다.
4. 모은 것을 `id` 오름차순으로 뒤집어 `(records, capped)`를 돌려준다. 쪽마다 `await asyncio.sleep(0)`.

대사 실행과 차이 목록에도 날짜 조건이 없다. 같은 절차로 읽는 비공개 함수를 둔다: `_day_reconciles(account, d)`는 `account.reconcile_page(None, cursor, 200)`을 `started_at`의 날짜로, `_day_diffs(account, d)`(W3-16만)는 `account.diff_page(False, cursor, 200)`을 `created_at`의 날짜로 가른다. 돌려주는 모양은 `_day_events`와 같다(`id` 오름차순, `capped`).

## 3. W2-10 — Telegram 송신

### 3.1 `notify/telegram_client.py`

#### 3.1.1 Bot API 이름 (잠정)

Bot API의 메서드·필드 이름은 연구 노트 l9의 기억(recall) 등급 사실이다. 전부 이 파일의 `Final` 상수로만 존재하고 다른 모듈은 아래 3.1.2절의 타입만 본다(키움 와이어 이름과는 무관하다 — 키움 이름은 `broker/kiwoom/spec.py`에만 있다).

| 상수 묶음 | 내용 |
|---|---|
| 메서드 | `getMe`, `sendMessage`, `editMessageText`, `answerCallbackQuery`, `getUpdates` |
| 요청 필드 | `chat_id`, `text`, `parse_mode`(값 `HTML`), `link_preview_options`(값 `{"is_disabled": true}`), `reply_markup`, `inline_keyboard`, `callback_data`, `message_id`, `callback_query_id`, `show_alert`, `offset`, `limit`, `timeout`, `allowed_updates`(값 `["message", "callback_query"]`) |
| 응답 필드 | `ok`, `result`, `error_code`, `description`, `parameters.retry_after`, `update_id`, `message`, `callback_query`, `from.id`, `chat.id`, `chat.type`, `date`, `data`, `id`, `username` |
| 설명 문구(소문자 부분 일치) | `can't parse entities`, `message is not modified`, `message to edit not found`, `message can't be edited`, `retry after` |

URL은 `f"{base_url}/bot{token.get_secret_value()}/{method}"`이고 본문은 JSON POST다(`testing.md` 가정 N-2).

#### 3.1.2 공개 이름

```python
class TgErrorKind(StrEnum):
    RATE_LIMITED = "rate_limited"; UNAUTHORIZED = "unauthorized"; CONFLICT = "conflict"
    BAD_ENTITIES = "bad_entities"; NOT_MODIFIED = "not_modified"; EDIT_GONE = "edit_gone"
    REJECTED = "rejected"; SERVER = "server"; TRANSPORT = "transport"; TIMEOUT = "timeout"

class TelegramError(Exception):
    kind: TgErrorKind
    method: str
    status: int | None          # HTTP 상태
    error_code: int | None      # 본문의 error_code
    retry_after_s: float | None # RATE_LIMITED일 때만
    description: str            # redact를 거친 200자 이하. URL·토큰·요청 본문을 담지 않는다
    # str(e) == f"telegram {method} {kind} status={status}: {description}"

class TgUser(NamedTuple):
    id: int
    username: str               # 없으면 ""

@dataclass(frozen=True, slots=True)
class TgUpdate:
    update_id: int
    kind: str                   # "message" | "callback" | "other"
    chat_id: int | None = None
    chat_type: str | None = None    # "private" 등
    user_id: int | None = None      # 보낸 사람(메시지) 또는 누른 사람(콜백)
    message_id: int | None = None   # 메시지 자신, 콜백이면 버튼이 달린 메시지
    sent_at: datetime | None = None # 메시지 작성 시각(UTC). 콜백이면 None
    text: str | None = None
    callback_id: str | None = None
    data: str | None = None

class TelegramClient:
    def __init__(self, *, token: SecretStr, base_url: str, clock: Clock,
                 redact: Callable[[str], str],
                 transport: httpx.AsyncBaseTransport | None = None) -> None: ...
    async def get_me(self) -> TgUser: ...
    async def send_message(self, chat_id: int, text: str, *, buttons: JsonObject | None = None,
                           plain: bool = False) -> int: ...          # 새 메시지의 message_id
    async def edit_message_text(self, chat_id: int, message_id: int, text: str, *,
                                buttons: JsonObject | None = None, plain: bool = False) -> None: ...
    async def answer_callback(self, callback_id: str, text: str | None = None, *,
                              alert: bool = False) -> None: ...      # text는 200자로 자른다
    async def get_updates(self, offset: int | None, *, timeout_s: float,
                          limit: int = 50) -> tuple[TgUpdate, ...]: ...  # update_id 오름차순
    async def aclose(self) -> None: ...                               # 멱등
```

- 생성자는 I/O를 하지 않는다. `clock`은 페이서다(2.2절). `redact`는 `ops.md` 3.1절 `Redactor.redact_text`(조립 루트가 넘긴다). `transport`가 `None`이면 실제 전송 계층을 만든다(3.1.3절). 테스트·가상 하루는 `FakeTelegram`을 넘긴다(`TraderOverrides.telegram_transport`).
- **중립 버튼 배치**(이 문서가 정하는 저장 형식. `NotificationDraft.reply_markup`과 `notifications.reply_markup_json`에 이 모양으로 들어간다): `{"rows": [[{"label": "<1~32자>", "data": "<1~64바이트 ASCII>"}, ...], ...]}`, 행 3개 이하, 행마다 버튼 4개 이하. `TelegramClient`만 이것을 Bot API의 `reply_markup`으로 바꾼다(`rows` → `inline_keyboard`, `label` → `text`, `data` → `callback_data`). 모양이 틀리면 `ValueError`(호출자 버그).
- `edit_message_text`에서 `buttons=None`이면 `reply_markup`을 보내지 않는다 — 기존 키보드가 사라진다(l9 §5.4, 잠정).
- `plain=True`면 `parse_mode`를 보내지 않는다.
- `get_updates`: `offset=None`이면 필드를 생략한다. 항목마다 `update_id`가 정수가 아니면 응답 전체를 `SERVER` 오류로 본다(offset을 전진시킬 수 없다). `message`에 `from.id`·`chat.id`가 있으면 `kind="message"`, `callback_query`에 `id`·`from.id`가 있으면 `kind="callback"`(`chat_id`·`message_id`는 딸린 `message`에서), 그 밖은 `kind="other"`(offset 전진을 위해 버리지 않고 돌려준다). `sent_at = datetime.fromtimestamp(date, tz=UTC)`.

#### 3.1.3 호출 절차 (모든 메서드 공통, `_call(method, body, *, read_s, total_s)`)

1. `httpx.AsyncClient`는 생성자에서 한 번 만든다: `transport=transport or httpx.AsyncHTTPTransport(retries=0, limits=httpx.Limits(max_connections=4, max_keepalive_connections=2))`, `timeout=httpx.Timeout(connect=5.0, read=15.0, write=10.0, pool=5.0)`, `trust_env=False`, `follow_redirects=False`. `verify`·`limits`·`retries`는 전송 계층에만 둔다(2.1절). 생성자는 `httpx`·`httpcore` 로거의 유효 수준이 `WARNING`보다 낮으면 `WARNING`으로 올린다.
2. 요청별 타임아웃: 보통 호출은 클라이언트 기본값, `getUpdates`는 `read = timeout_s + POLL_READ_SLACK_S`.
3. `response = await clock.wait_for(http.post(url, json=body, timeout=...), total_s)` — `total_s`는 `CALL_TOTAL_S`, `getUpdates`는 `timeout_s + POLL_TOTAL_SLACK_S`.
4. `raise_for_status()`를 부르지 않는다. 상태 코드와 본문을 3.1.4절 표로 직접 분류한다.
5. 본문을 JSON으로 읽어 객체가 아니면 `SERVER`. `ok`가 참이면 `result`를 돌려준다.
6. 로그는 `DEBUG telegram_call`(`method`, `status`, `kind`)뿐이다. URL·본문·`str(httpx 예외)`를 로그·오류에 넣지 않는다(예외는 클래스 이름만: `description = redact(type(exc).__name__)`). `description` 필드는 `redact(본문의 description)[:200]`.

#### 3.1.4 오류 분류

위에서 아래로 처음 맞는 행. "코드"는 본문의 `error_code`, 없으면 HTTP 상태.

| 조건 | `kind` | 비고 |
|---|---|---|
| `httpx.TimeoutException` 또는 `clock.wait_for`의 내장 `TimeoutError` | `TIMEOUT` | 전송됐는지 알 수 없다 |
| 그 밖의 `httpx.TransportError`, `httpx.HTTPError` | `TRANSPORT` | |
| 본문이 JSON 객체가 아님 | `SERVER` | 프록시 오류 쪽 등 |
| 코드 429 | `RATE_LIMITED` | `retry_after_s` = `parameters.retry_after` → 없으면 설명의 `retry after N` → 없으면 `RETRY_AFTER_DEFAULT_S` |
| 코드 401, 404 | `UNAUTHORIZED` | 토큰이 틀리면 경로 자체가 없다 |
| 코드 409 | `CONFLICT` | 같은 토큰의 다른 poller |
| 코드 400 + 설명에 `can't parse entities` | `BAD_ENTITIES` | |
| 코드 400 + 설명에 `message is not modified` | `NOT_MODIFIED` | 호출자가 성공으로 취급 |
| 코드 400 + 설명에 `message to edit not found` 또는 `message can't be edited` | `EDIT_GONE` | |
| 그 밖의 400, 403 | `REJECTED` | 채팅 없음, 봇 차단 등. 재시도해도 같다 |
| 코드 500 이상, `ok`가 거짓인데 코드 없음, 그 밖 | `SERVER` | |

#### 3.1.5 동시성

한 인스턴스를 outbox 워커(송신·수정)와 poller(`get_updates`, `answer_callback`, `get_me`)가 같은 루프에서 함께 쓴다. 메서드는 재진입 가능하고 내부 상태는 `httpx.AsyncClient`뿐이다. 재시도는 하지 않는다(소유자는 호출자 — 아키텍처 5.10절). `aclose()` 뒤의 호출은 `TelegramError(TRANSPORT)`.

### 3.2 `storage/repos/notifications.py`

`SqliteNotificationRepo(db)` — `core.ports_repos.NotificationRepo`의 구현. 메서드별 SQL, 문장 이름(`notifications.<method>`), 반환 규칙, 테스트 7건은 `storage.md` 7.5·10.6절이 전부 정했다. 이 문서가 더하는 것은 없다. 워커가 기대는 성질 셋만 다시 적는다: (1) `claim_due`는 `(priority, id)` 순서이고 `next_attempt_at`·`expires_at`를 `now`와 비교한다, (2) `mark`는 `sending`에서만 움직이는 CAS다, (3) `drop_overflow`는 `priority`가 큰 것(덜 급한 것)부터, 같으면 오래된 것부터 버리고 버린 행을 돌려준다.

### 3.3 `notify/outbox_worker.py`

#### 3.3.1 공개 이름

```python
class ApprovalTexts(Protocol):          # notify.texts.Texts가 구조적으로 만족한다(W2-11)
    def approval_request(self, approval: ApprovalRequest, intent: OrderIntent,
                         now: datetime) -> tuple[str, JsonObject]: ...   # (text_html, 중립 버튼 배치)
    def approval_closed(self, approval: ApprovalRequest, intent: OrderIntent | None) -> str: ...

@dataclass(frozen=True, slots=True)
class NotifyHealth:
    enabled: bool
    status: ComponentStatus     # DISABLED | STARTING | OK | DEGRADED | DOWN
    pending: int | None         # 워커가 마지막으로 본 대기 행 수
    last_ok_at: datetime | None # 마지막 성공 호출(업무 시계)
    last_error: str | None      # 가린 뒤 200자

class OutboxNotifier:                    # NotifierPort 구현
    LOOP_NAME: Final = "notify.outbox"   # LoopSpec 이름(단계 7)
    def __init__(self, *, settings: Callable[[], TraderSettings], client: TelegramClient | None,
                 db: DatabasePort, repo: NotificationRepo, events: EventPublisher,
                 approvals: ApprovalRepo, intents: IntentRepo, clock: Clock, pacer: Clock,
                 redact: Callable[[str], str], texts: ApprovalTexts | None = None,
                 before_cycle: Callable[[], Awaitable[None]] | None = None) -> None: ...
    @property
    def enabled(self) -> bool: ...                       # client is not None
    async def enqueue(self, tx: Tx, draft: NotificationDraft) -> int: ...   # NotifierPort
    async def flush(self, deadline_at: datetime) -> int: ...                # NotifierPort
    async def run(self) -> None: ...                     # 루프 진입점. 취소로만 끝난다
    async def check(self) -> bool: ...                   # AppOps.telegram_check. 예외를 올리지 않는다
    def health(self) -> NotifyHealth: ...                # heartbeat `telegram` 탐침이 읽는다(동기)
    async def aclose(self) -> None: ...                  # client.aclose(). 멱등
```

`client`가 `None`이면(= `settings.telegram_enabled`가 거짓) Telegram 전체가 꺼진 것이다: `enqueue`는 0, `flush`는 0, `check`는 `False`, `run`은 끝나지 않는 대기(`await asyncio.Event().wait()`), `health().status`는 `DISABLED`. `before_cycle`은 워커가 매 바퀴 처음에 부르는 불투명한 훅이다(조립 루트가 `InstrumentNames.refresh_if_needed`를 건다 — 4.1절). 훅의 예외는 로그만 남기고 삼킨다.

메모리 상태(전부 이 인스턴스의 것, 재시작하면 사라져도 된다): `_wake: asyncio.Event`, `_idle: asyncio.Event`, `_next_send_at: dict[int, float]`(채팅 → 페이서 단조 시각), `_cooldown_until: float`, `_health` 필드들.

#### 3.3.2 `enqueue(tx, draft)` — 호출자의 트랜잭션 안

`fn`은 다시 실행될 수 있으므로 메모리를 바꾸지 않는다(깨움은 `tx.after_commit`).

1. `client is None` → `return 0`.
2. `chats = (draft.chat_id,)` — `draft.chat_id`가 `None`이면 `settings().telegram_notify_targets`. 비면 `return 0`.
3. **승인 요청** (`draft.kind == "approval.requested"`, `draft.approval_id`와 `texts`가 있음): `ap = await approvals.get(draft.approval_id, tx)`, `it = await intents.get(ap.intent_id, tx)`. 둘 다 있으면 `text, buttons = texts.approval_request(ap, it, tx.now)`로 초안을 바꾼다: `dedupe_key = ids.approval_notification_key(ap.approval_id)`, `text_html = text`, `reply_markup = buttons`, `expires_at = ap.expires_at`. 하나라도 없으면 초안 그대로 넣고 `WARNING approval_row_missing`(버튼 없는 기본 문구가 간다). `EventWriter`가 덮어쓴 `evt:{id}` 키를 여기서 다시 바꾸는 것이 아키텍처 11.5절의 "`ntf:{approval_id}:request` 한 번만 생성·전송"을 지키는 자리다.
4. **승인 종료** (`draft.kind in ("approval.decided", "approval.expired")`, `draft.approval_id`와 `texts`가 있음): 3번처럼 `ap`, `it`를 읽고(`ap`가 없으면 초안 그대로) `text = texts.approval_closed(ap, it)`. 채팅마다 `orig = await repo.by_dedupe_key(chat, ids.approval_notification_key(ap.approval_id), tx)` — 있으면 그 채팅의 행은 `op=EDIT`, `edit_of_id=orig.id`, `reply_markup=None`, `priority=orig.priority`, 없으면 `op=SEND`(버튼 없는 종료 문구).
   3·4번에서 `texts`의 함수가 예외를 내거나 그 결과로 만든 초안이 검증에 걸리면 `ERROR text_render_failed`(`kind`와 예외 클래스만)를 남기고 **받은 초안을 그대로** 넣는다. 이 코드는 승인을 결정·만료·취소하는 트랜잭션 안에서 돈다 — 문구의 버그가 그 변경을 되돌리면 안 된다. 저장소의 예외는 삼키지 않는다(원장의 실패는 트랜잭션 전체의 실패다).
5. 채팅마다 `created += await repo.enqueue(tx, row_draft, chat)`. 바꾼 초안은 `NotificationDraft.model_validate({...})`로 다시 검증해서 만든다(검증 없는 복사 금지). `priority <= URGENT_MAX_PRIORITY`인데 `expires_at`이 없으면 `tx.now + URGENT_TTL_S`를 채운다 — 긴급 행은 횟수가 아니라 만료로 끝난다(3.3.4절). `EventWriter`의 기본 문구와 `command.result`가 그런 초안이다.
6. `created > 0`이고 `await repo.pending_count(tx) > settings().telegram_outbox_max_pending`이면 `dropped = await repo.drop_overflow(tx, max_pending, tx.now)`. `dropped`를 `kind`별로 묶어 묶음마다 `await events.append(tx, NewEvent(payload=NotifyDropped(kind=k, count=n, reason="overflow"), summary_ko=f"알림 {n}건을 버렸습니다(overflow)"))`. `notify.dropped`는 알림이 되지 않는 이벤트라 되돌이가 없다.
7. `created > 0` → `tx.after_commit(self._wake.set)`.
8. `return created`.

그 밖의 모든 `kind`(이벤트 type, `morning_notice`, `test`, `command.confirm`, `command.result`, `reply`, 그리고 다른 영역이 직접 넣는 초안 — 예: `risk.md`의 `position.plan_updated`)는 2·5·6·7번만 거치는 보통 송신이다. `EDIT` 초안을 직접 넣는 호출자(poller)는 `priority`를 원본과 같게 준다 — 같은 우선순위 안에서는 id 순서라 원본이 먼저 나간다.

#### 3.3.3 `run()` — 워커 루프

한 바퀴에 한 행. 네트워크 호출은 항상 트랜잭션 밖이다.

1. `self._wake.clear()`. `before_cycle` 훅.
2. 쿨다운: `wait = self._cooldown_until - pacer.monotonic()`; 양수면 `await pacer.sleep(wait)`.
3. `pending = await repo.pending_count()`. 0이면 `self._idle.set()` → `await self._wait_wake(OUTBOX_IDLE_MAX_S)` → 1번으로. (`_wait_wake(t)`는 `pacer.wait_for(self._wake.wait(), t)`이고 `TimeoutError`를 삼킨다.)
4. **쓰기 1 (청구)** `await db.write(claim)`: `n = await repo.drop_expired(tx, tx.now)`; `n > 0`이면 `events.append(tx, NewEvent(payload=NotifyDropped(kind="*", count=n, reason="expired"), summary_ko=f"만료된 알림 {n}건을 버렸습니다"))`. 이어서 `rows = await repo.claim_due(tx, tx.now, OUTBOX_BATCH)`. 첫 행 또는 `None`을 돌려준다.
5. 행이 없으면(재시도 시각을 기다리는 행만 남음) `self._idle.set()` → `await self._wait_wake(OUTBOX_RETRY_POLL_S)` → 1번으로. 있으면 `self._idle.clear()`.
6. **계획**(읽기):

   | 행 | 조건 | 계획 |
   |---|---|---|
   | `kind == "approval.requested"`, `approval_id` 있음 | `approvals.get(approval_id)`가 없거나 `status != pending` | `DROP("superseded")` |
   | `op == SEND` | — | `SEND` |
   | `op == EDIT` | `orig = repo.get(edit_of_id)`가 `sent`이고 `telegram_message_id`가 있음 | `EDIT(orig.telegram_message_id)` |
   | `op == EDIT` | 원본이 `pending`·`sending`·`failed`·`dropped`이거나 없음 | `SEND`(새 메시지로 보낸다) |

7. `DROP`이면 **쓰기 2**에서 `repo.mark(tx, id, DROPPED, NotificationPatch(drop_reason="superseded"))` → 1번으로.
8. 채팅 간격: `wait = self._next_send_at.get(chat, 0.0) - pacer.monotonic()`; 양수면 `await pacer.sleep(wait)`.
9. **전송**: `SEND` → `client.send_message(chat, text_html, buttons=reply_markup)`, `EDIT` → `client.edit_message_text(chat, message_id, text_html, buttons=reply_markup)`. 호출이 끝나면(성공·실패 모두) `self._next_send_at[chat] = pacer.monotonic() + settings().telegram_min_interval_s`. 한 번만 하는 즉시 대체(같은 행의 같은 "시도"로 센다. 대체 호출 앞에서도 8번의 간격을 지킨다):
   - `BAD_ENTITIES` → `plain=True`, 태그를 벗긴 본문(`<[^>]+>` 제거 후 `&lt; &gt; &amp;` 복원)으로 같은 호출을 다시.
   - `EDIT_GONE` → `send_message`로 새로 보낸다.
   - `NOT_MODIFIED` → 성공.
10. **쓰기 2 (기록)** `await db.write(record)`: 3.3.4절 표대로 `repo.mark`. `mark`가 거짓이면(행이 `sending`이 아님) `WARNING outbox_mark_lost`만 남긴다.
11. 1번으로.

루프 안의 예외: `asyncio.CancelledError`는 그대로 올린다(청구한 행이 `sending`으로 남으면 다음 시작의 `reset_sending`이 되돌린다). `LedgerUnavailableError`와 그 밖의 예외는 `ERROR outbox_cycle_failed` 로그 뒤 `await pacer.sleep(OUTBOX_RETRY_POLL_S)` 하고 계속한다 — 워커는 알림 때문에 죽지 않는다.

전달 보장은 **적어도 한 번**이다. 전송과 기록 사이에 죽거나 `TIMEOUT`이면 같은 알림이 두 번 갈 수 있다. 승인 요청이 두 번 가도 두 메시지의 버튼은 같은 콜백 데이터를 가지므로 안전하고, 종료 수정은 기록된 `telegram_message_id` 하나에만 간다.

#### 3.3.4 결과 → 기록

`n = row.attempts + 1`(HTTP 시도마다 1, 429도 센다). `backoff(n) = min(OUTBOX_BACKOFF_CAP_S, OUTBOX_BACKOFF_BASE_S × 2^min(n−1, 8))` → 2, 4, 8, 16, 32, 64, 128, 256, 300, 300…초(지수를 묶는 까닭: 긴급 행의 `n`에는 상한이 없다). `max = settings().telegram_max_attempts`(8).

**긴급 행**은 `row.priority <= URGENT_MAX_PRIORITY`(0·1)인 행이다. 횟수로 버리지 않고 `expires_at`까지 다시 보낸다. 아키텍처 5.10절과 F58이 이것을 요구하는 대상은 심각도 `critical`이고, 그런 이벤트는 4.3절의 규칙으로 언제나 P 0이다. P 1까지 넓힌 까닭: 명령 결과, 승인 종료(버튼 제거), 차단성 대사 불일치도 장애가 끝난 뒤에 가야 쓸모가 있고, 만료가 있어 쌓이지 않는다. 만료되면 3.3.3절 4번이 `dropped(expired)`와 `notify.dropped`로 끝낸다. 표의 **포기**는 "긴급 행이 아니고 `n >= max`"다.

| 결과 | `mark` 상태 | `NotificationPatch` | 그 밖 |
|---|---|---|---|
| 성공, `NOT_MODIFIED` | `SENT` | `attempts=n`, `sent_at=tx.now`, `telegram_message_id`(수정이면 원본의 id), `last_error=None` | health `OK`, `last_ok_at` |
| `RATE_LIMITED`, 포기 아님 | `PENDING` | `attempts=n`, `next_attempt_at = tx.now + retry_after_s + RATE_LIMIT_PAD_S`, `last_error` | `_cooldown_until = pacer.monotonic() + retry_after_s + RATE_LIMIT_PAD_S`(모든 채팅) |
| `SERVER`·`TRANSPORT`·`TIMEOUT`·`CONFLICT`, 포기 아님 | `PENDING` | `attempts=n`, `next_attempt_at = tx.now + backoff(n)`, `last_error` | health `DEGRADED` |
| `UNAUTHORIZED`, 포기 아님 | `PENDING` | `attempts=n`, `next_attempt_at = tx.now + AUTH_PAUSE_S`, `last_error` | health `DOWN`, `_cooldown_until = pacer.monotonic() + AUTH_PAUSE_S`, `ERROR telegram_auth_failed` |
| 위 세 행인데 포기 | `FAILED` | `attempts=n`, `last_error`, `drop_reason="max_attempts"` | `events.append(tx, NewEvent(payload=NotifyDropped(kind=row.kind, count=1, reason="max_attempts"), summary_ko=아래))` |
| `REJECTED`, 대체 뒤에도 `BAD_ENTITIES`·`EDIT_GONE`, 클라이언트의 `ValueError` | `FAILED` | `attempts=n`, `last_error`, `drop_reason="rejected"` | `events.append(tx, NewEvent(payload=NotifyDropped(kind=row.kind, count=1, reason="rejected"), summary_ko=아래))` |

`last_error`는 `redact(str(error))[:200]`. `notify.dropped`의 `summary_ko`는 `f"알림을 보내지 못했습니다: {kind}({reason})"`.

#### 3.3.5 `flush`, `check`, `health`

- `flush(deadline_at)`: (1) `client is None` → 0. (2) `self._idle.clear()`; `self._wake.set()`. (3) `budget = min(settings().shutdown_notify_drain_s, timeutil.seconds_between(clock.now(), deadline_at))`; 양수면 `await clock.wait_for(self._idle.wait(), budget)`(`TimeoutError`는 삼킨다). (4) `return await repo.pending_count()`. 워커 루프가 돌고 있어야 줄어든다(가정 O-4). `flush`는 재시도 대기를 건너뛰지 않는다 — 기한 안에 못 간 행은 `pending`으로 남아 다음 시작 때 간다(만료되면 버려진다).
- `check()`: `client is None` → `False`. `await client.get_me()` 성공 → health `OK`, `INFO telegram_ready`(`username`) → `True`. `TelegramError` → `UNAUTHORIZED`면 `DOWN`, 아니면 `DEGRADED` → `False`. 다른 예외도 삼키고 `False`.
- `health()`: 꺼져 있으면 `DISABLED`, `check()`나 첫 전송 전이면 `STARTING`, 그 뒤는 마지막 결과(위 표). `pending`은 3번 단계에서 읽은 마지막 값.

#### 3.3.6 알림 행의 상태 기계

| 현재 | 계기 | 다음 | 자리 |
|---|---|---|---|
| (없음) | `enqueue` 삽입(같은 `(chat_id, dedupe_key)`면 무시) | `pending` | 호출자의 트랜잭션 |
| `pending` | 넘침(`drop_overflow`) | `dropped`(`overflow`) | 호출자의 트랜잭션 |
| `pending` | `expires_at <= now`(`drop_expired`) | `dropped`(`expired`) | 워커 쓰기 1 |
| `pending` | 차례가 옴(`claim_due`) | `sending` | 워커 쓰기 1 |
| `sending` | 성공 | `sent` | 워커 쓰기 2 |
| `sending` | 재시도할 실패, 긴급 행이거나 시도 < 최대 | `pending`(+`next_attempt_at`) | 워커 쓰기 2 |
| `sending` | 재시도 못 할 실패, 또는 긴급 행이 아닌데 시도 = 최대 | `failed` | 워커 쓰기 2 |
| `sending` | 계획이 `DROP` | `dropped`(`superseded`) | 워커 쓰기 2 |
| `sending` | 프로세스 시작 | `pending` | 수명주기 5단계 `reset_sending` |

`sent`·`failed`·`dropped`는 종결이다. `drop_reason`의 값은 다섯뿐이다: `dropped`면 `overflow`·`expired`·`superseded`, `failed`면 `max_attempts`·`rejected`. 보존 기간은 `retention_notifications_days`(유지보수 작업이 지운다).

### 3.4 실패 처리 (W2-10)

전송 결과별 처리는 3.3.4절 표가 전부다(Telegram 장애·429·401: 보통 알림은 최대 8회 뒤 `failed` + `notify.dropped`, 긴급 알림은 만료까지 — 아키텍처 F58). 어느 경우에도 거래 경로는 `enqueue`(원장 쓰기)만 하므로 영향을 받지 않는다. 여기는 그 밖의 경우다.

| 실패 | 감지 | 대응 |
|---|---|---|
| 알림 폭주 | `pending_count > TELEGRAM_OUTBOX_MAX_PENDING` | 덜 급한 것부터 폐기 + `notify.dropped(overflow)` (F58) |
| 오래 못 보낸 알림 | `expires_at <= now` | 폐기 + `notify.dropped(expired)` (F58) |
| 전송 뒤 기록 전에 죽음 | 시작 때 `sending` 행 | 수명주기 5단계의 `reset_sending` → 다시 보낸다(중복 가능) |
| 원장 쓰기 실패 | `LedgerUnavailableError` | 로그 후 다음 바퀴. 청구가 실패하면 보낸 것이 없고, 기록이 실패하면 위 행과 같다 |
| 승인 행·의도 행을 못 읽음 | `enqueue` 3·4번의 `None` | 버튼 없는 기본 문구 + 경고 로그. 승인은 대시보드로 할 수 있다 |
| 승인 문구를 만들지 못함 | `enqueue` 3·4번의 예외 | 받은 초안 그대로 + `ERROR text_render_failed`. 승인의 결정·만료·취소는 그대로 커밋된다 |
| 닫힌 승인의 요청 메시지가 아직 대기 중 | 계획 단계의 상태 확인 | `dropped(superseded)`. 종료 문구만 새 메시지로 간다(F33·F34와 짝) |

### 3.5 테스트 (W2-10)

공통: 조리법은 `testing.md` 2절(`@virtual`의 `clock` 키워드. 표의 (V)). 원장은 `open_db` 위의 실제 `SqliteNotificationRepo`, 전송 상대는 `FakeTelegram(clock, token=카나리 토큰)`을 `transport`로 받은 실제 `TelegramClient`, 이벤트는 `RecordingEvents`, `ApprovalRepo`·`IntentRepo`는 `PortSpy`, `ApprovalTexts`는 테스트 파일 안의 지역 스텁. 루프는 `runtime.tasks.start_task(notifier.run(), name="notify.outbox")`로 띄우고 끝에 취소한다. 설명 문구에 따른 분류처럼 `FakeTelegram.fail_next`로 만들 수 없는 응답은 테스트 파일 안의 `httpx.MockTransport`로 만든다.

`tests/unit/notify/test_telegram_client.py`

| 테스트 | 확인하는 것 |
|---|---|
| `test_send_message_posts_json_and_returns_id` | 경로 `/bot<token>/sendMessage`, 본문의 `chat_id`·`text`·`parse_mode="HTML"`·`link_preview_options`, 반환값 = `FakeTelegram.sent[-1].message_id` |
| `test_buttons_from_neutral_layout` | `TgMessage.buttons`가 `(label, data)` 쌍의 튜플. 틀린 배치는 `ValueError` |
| `test_edit_without_buttons_omits_markup`, `test_plain_omits_parse_mode` | 요청 본문에 그 키가 없다 |
| `test_error_classification_table`, `test_retry_after_sources` | 3.1.4절 표의 행마다 `kind`·`status`·`error_code`. `retry_after`의 세 원천 |
| `test_total_deadline_is_timeout` (V), `test_get_updates_empty_after_timeout` (V) | 응답 없는 전송 계층 → 가상 20초 뒤 `TIMEOUT`, 떠도는 태스크 없음 / `timeout_s` 뒤 `()` |
| `test_errors_hide_url_and_token` | `httpx.ConnectError`(전체 URL 포함) → `str(error)`·`description`·로그에 토큰과 `/bot` 경로가 없다 |
| `test_get_updates_parses_three_kinds`, `test_bad_update_id_is_server_error` | `say`·`press`·모르는 종류 → `TgUpdate`의 필드 / `SERVER` |
| `test_answer_callback_clips_text`, `test_aclose_idempotent_then_transport_error` | 200자 / 두 번 닫기, 닫은 뒤 `TRANSPORT` |

`tests/unit/notify/test_outbox_worker.py`

| 테스트 | 확인하는 것 |
|---|---|
| `test_enqueue_disabled_returns_zero` | `client=None` → 0, 행 없음, `run()`은 끝나지 않음, `health().status == DISABLED` |
| `test_enqueue_rows_per_target_and_dedupe`, `test_enqueue_explicit_chat_only` | 대상 2개 → 2행, 같은 키는 0 / `draft.chat_id`가 있으면 1행 |
| `test_enqueue_approval_request_rekeyed`, `test_enqueue_approval_missing_row_falls_back` | 키 `ids.approval_notification_key(id)`, 스텁의 문구·버튼, `expires_at == approval.expires_at`, 두 번째 요청은 0행 / 승인 행이 없으면 초안 그대로 + 경고 |
| `test_enqueue_approval_closed_is_edit_of_request` | `op == EDIT`, `edit_of_id` = 요청 행, `reply_markup is None`. 요청 행이 없는 채팅은 `SEND` |
| `test_enqueue_text_failure_keeps_received_draft`, `test_enqueue_fills_urgent_expiry` | 문구 함수가 예외를 내거나 4,096자를 넘겨도 트랜잭션이 커밋되고 받은 초안이 들어간다 / 만료 없는 초안이 P 1이면 `expires_at` = 24시간 뒤, P 2면 `None` 그대로 |
| `test_enqueue_overflow_drops_and_emits`, `test_enqueue_wakes_only_after_commit` | 한도 3에서 4번째 → 덜 급한 행 `dropped(overflow)` + `notify.dropped` 1건 / 롤백은 깨우지 않는다 |
| `test_sends_by_priority_then_id`, `test_min_interval_per_chat` (V) | 우선순위 5·1·1 → 1, 1, 5 / 같은 채팅 간격 ≥ `telegram_min_interval_s` |
| `test_rate_limited_waits_retry_after_plus_pad` (V) | 429(`retry_after=3`) → 다음 요청이 3.5초 뒤, `attempts == 2`로 `sent` |
| `test_backoff_then_failed_at_max_attempts` (V), `test_urgent_row_retries_until_expiry` (V), `test_rejected_fails_without_retry` | P 3에 500 연속 → 2·4·8…초, 8번째 뒤 `failed(max_attempts)` + `notify.dropped` / P 0에 500 연속 → 8번을 넘겨 300초 간격으로 계속 보내고, 복구되면 `sent`, 만료가 먼저면 `dropped(expired)` + `notify.dropped` / 403 → P 0이어도 요청 1번, `failed(rejected)` |
| `test_unauthorized_pauses_all_and_health_down` (V) | 401 → 300초 동안 요청 없음, `DOWN` |
| `test_bad_entities_retried_once_as_plain`, `test_edit_gone_falls_back_to_send`, `test_not_modified_is_success` | 3.3.3절 9번의 세 대체(`attempts == 1`) |
| `test_edit_uses_original_message_id`, `test_edit_of_unsent_original_sends_new_message`, `test_superseded_approval_request_dropped` | 3.3.3절 6번 표의 행마다 |
| `test_expired_rows_dropped_with_event` (V) | `dropped(expired)`, `notify.dropped(kind="*")` |
| `test_no_network_inside_write` | `SpyDatabase`의 쓰기 구간 안에서 `FakeTelegram.requests`가 늘지 않는다 |
| `test_crash_after_send_resends_after_reset` | 전송 직후 취소 → `sending` → `reset_sending` → 다시 전송(메시지 2개), 최종 `sent` |
| `test_flush_returns_remaining_within_deadline` (V) | 3행 중 기한 안에 2행 → 반환 1, 5초를 넘기지 않는다 |
| `test_check_true_false_never_raises`, `test_last_error_is_redacted_and_clipped` | `True`·`OK` / 401 `False`·`DOWN` / 전송 계층 예외 `False`·`DEGRADED`. `last_error`에 토큰 없음, 200자 이하 |

`tests/unit/storage/test_repo_notifications.py` — `storage.md` 10.6절의 7건 그대로.

testkit에서 필요한 것: `FakeTelegram`(+ `TgMessage`, `fail_next`, `requests`, `sent`), `RecordingEvents`, `PortSpy`, `SpyDatabase`, `virtual`, 픽스처 `open_db`·`make_settings`·`canary`·`log_records`, 빌더 `a_notification_draft`·`a_notification`·`an_approval`·`an_intent`.

## 4. W2-11 — Telegram 수신과 문구

### 4.1 `notify/texts.py` — 공개 이름

순수 모듈이다(I/O 없음, `InstrumentNames.refresh_if_needed`만 저장소를 읽는다). 모든 한국어 문구는 이 파일에만 있다.

```python
def escape_html(text: str) -> str: ...        # & → &amp;  < → &lt;  > → &gt; (이 순서)
def strip_html(text_html: str) -> str: ...    # 태그 제거 후 세 엔티티 복원
def clip(text: str, limit: int) -> str: ...   # 넘치면 limit-1자 + "…"
def buttons(*rows: Sequence[tuple[str, str]]) -> JsonObject: ...   # (label, data) → 중립 버튼 배치(3.1.2절)
def profile_tag(kiwoom_env: KiwoomEnv, trading_mode: TradingMode) -> str: ...
def morning_notice(facts: Mapping[str, JsonPlain]) -> str: ...     # ops.md 가정 A-NTF-1

class InstrumentNames:                         # 종목 이름 캐시(메모리)
    def __init__(self, reference: ReferenceRepo) -> None: ...
    def get(self, symbol: str) -> str | None: ...        # 동기. 없으면 None이고 "새 누락"을 표시한다
    async def refresh_if_needed(self) -> None: ...       # 첫 호출 또는 새 누락이 있을 때만 reference.instruments()

@dataclass(frozen=True, slots=True)
class StatusView:
    state: TradingStateRecord; phase: SessionPhase | None; now: datetime; equity: EquityPoint | None  # phase None = 캘린더 없음
    n_positions: int; n_live_orders: int; n_pending_approvals: int; n_blocking_diffs: int; n_blocks: int

@dataclass(frozen=True, slots=True)
class PositionLine:
    position: Position; plan: PositionPlan | None; last_price: int | None

class Texts:
    def __init__(self, settings: Callable[[], TraderSettings], *,
                 names: Callable[[str], str | None] | None = None) -> None: ...
    def render_event(self, record: EventRecord) -> NotificationDraft | None: ...  # storage.eventlog.EventRenderer
    def morning_notice(self, facts: Mapping[str, JsonPlain]) -> str: ...          # ops.md NoticeTexts
    def approval_request(self, approval: ApprovalRequest, intent: OrderIntent,
                         now: datetime) -> tuple[str, JsonObject]: ...            # outbox의 ApprovalTexts
    def approval_closed(self, approval: ApprovalRequest, intent: OrderIntent | None) -> str: ...
    def help(self) -> str: ...
    def status(self, view: StatusView) -> str: ...
    def positions(self, lines: Sequence[PositionLine]) -> tuple[str, ...]: ...    # 메시지 여러 개일 수 있다
    def orders(self, live: Sequence[Order], n_today: int) -> tuple[str, ...]: ...
    def confirm_prompt(self, payload: CommandPayload, nonce: str, ttl_s: int) -> tuple[str, JsonObject]: ...
    def confirm_ack(self, command: CommandRecord) -> str: ...
    def confirm_closed(self, payload: CommandPayload, why: str) -> str: ...       # why: "canceled" | "expired" | "rejected"
    def command_result(self, command: CommandRecord) -> str: ...
    def notice(self, code: str, **params: object) -> str: ...                     # 4.4.5절의 한 줄 문구
```

- `render_event`는 쓰기 트랜잭션 안에서 불리는 동기 함수다. 예외를 올리지 않는다: 문구 생성이 실패하면 `ERROR text_render_failed`(type과 예외 클래스만) 뒤 `None`을 돌려주어 `EventWriter`의 기본 문구(`<b>type</b>` + `summary_ko`)가 가게 한다.
- 돌려주는 초안: `kind = record.type`, `priority`·`expires_at = record.ts + TTL`은 4.3절 표, `dedupe_key = f"evt:{record.id}"`(`EventWriter`가 `notification_dedupe_key(record)`로 덮어쓴다), `event_id = record.id`, 승인 세 이벤트는 `approval_id = payload.approval_id`.
- `InstrumentNames`는 한 번 못 찾은 종목을 `refresh` 뒤에도 못 찾으면 "없는 종목"으로 기억해 다시 새 누락으로 치지 않는다(읽기 폭주 방지). 조립 루트가 `Texts(settings, names=names.get)`과 `OutboxNotifier(before_cycle=names.refresh_if_needed)`로 잇는다.

### 4.2 문구 규약

1. **형식**: HTML 파스 모드. 쓰는 태그는 `<b>`와 `<code>`뿐. 줄바꿈은 `\n`. 원장·사용자·브로커에서 온 문자열(`summary_ko`, `detail`, `reason`, `rationale_ko`, 종목 이름, 설정 값, 오류 메시지)은 전부 `escape_html`을 거친다.
2. **제목 줄**: 모든 메시지의 첫 줄은 `<b>{tag} 제목</b>`. `{tag}`는 `profile_tag(settings().kiwoom_env, settings().trading_mode)`:

   | 프로필 | `{tag}` | | 프로필 | `{tag}` |
   |---|---|---|---|---|
   | `sim-live` | `[시뮬]` | | `sim-paper` | `[시뮬·페이퍼]` |
   | `mock-live` | `[모의·실주문]` | | `mock-paper` | `[모의·페이퍼]` |
   | `prod-live` | `[실전·실주문]` | | `prod-paper` | `[실전·페이퍼]` |

   `{banner}` = `{tag} {profile}`. 시작 메시지, 아침 안내, `/status`, `/help`는 `{banner}`와 거래 상태를 함께 보여 준다(I-11).
3. **값**: 금액 `1,234,567원`, 수량 `12주`, 비율 `+1.23%`(부호 항상, `money.quantize_pct(x, 2)`), 시각은 KST `HH:MM:SS`(날짜가 오늘이 아니면 `MM-DD HH:MM`), 날짜 `YYYY-MM-DD`, 없는 값은 `—`.
4. **종목** `{sym}`: 이름을 알면 `이름(코드)`, 모르면 코드. 이벤트 알림은 `record.symbol`(없으면 payload의 `symbol`)을 쓴다.
5. **행위자** `{actor_ko}`: `dashboard:<u>` → `대시보드 <u>`, `telegram:<id>` → `Telegram <id>`, `cli:<u>` → `CLI <u>`, `system:<n>` → `시스템(<n>)`, `system` → `시스템`(`execution.md`와 `agent.md`의 정리 작업이 쓴다), 그 밖은 그대로.
6. **길이**: 한 메시지는 `TEXT_SOFT_MAX`(3,800자) 이하. 목록 응답(`positions`, `orders`)은 줄 경계에서 나누어 여러 메시지로 만들고 둘째부터 제목에 `(2/3)`을 붙인다. 한 줄 필드는 `clip`으로 자른다(근거 300자, 오류 150자, `detail` 200자).
7. **라벨 표**: enum 값 → 한국어. 표에 없는 값은 값 문자열을 그대로 보여 준다(새 멤버가 생겨도 깨지지 않는다). `TradingState`·`StateReason`은 대시보드(`frontend.md` 8.2절)와 같은 말을 쓴다 — 운영자가 두 화면을 나란히 본다. `test_labels_cover_enums`가 아래 enum의 모든 멤버를 덮는지 검사한다.
8. **청산이 멈췄는가**: 비공개 함수 `_exits_stopped(state, reasons)`는 `not transitions.permits(state, frozenset(reasons), IntentPurpose.EXIT_PROTECTIVE)`이거나 `reasons`에 `EXITS_DOWN_REASONS`(`CALENDAR_MISSING`, `CRASH_LOOP`)가 하나라도 있으면 참이다. 뒤의 둘은 상태 표가 청산을 허용해도 실제로는 아무 주문도 나가지 않는 사유다: 캘린더가 없으면 장 시간을 몰라 청산 규칙이 전부 거절하고, 충돌 루프의 안전 모드(I-10)는 증권사에 접속하지 않는다. 상태 변경 알림(4.3절)과 `/status`(4.4.3절)가 이 함수 하나를 쓴다.

| enum | 라벨 |
|---|---|
| `TradingState` | RUNNING 실행 중 · PAUSED 일시정지 · HALTED 자동 중단 · KILLED 긴급 정지 |
| `StateReason` | operator 운영자 일시정지 · startup 시작 직후 대기 · fresh_ledger 새 원장 · market_not_open 장 개시 미확인 · daily_loss 일일 손실 한도 · consecutive_losses 연속 손실 · drawdown 낙폭 한도 · reconcile_mismatch 대사 불일치 · execution_fault 실행 계층 장애 · order_path_fault 주문 경로 장애 · broker_auth 브로커 인증 실패 · ledger_fault 원장 장애 · crash_loop 반복 비정상 종료 · calendar_missing 거래일 캘린더 없음 · operator_kill 운영자 긴급 정지 · account_mismatch 계좌 불일치 |
| `Side` / `StopTrigger` | BUY 매수 · SELL 매도 / stop_loss 손절 · take_profit 익절 · time_stop 보유 기한 |
| `ApprovalStatus` | pending 대기 · approved 승인됨 · denied 거부됨 · expired 만료됨 · canceled 취소됨 |
| `OrderState` | PENDING_SUBMIT 전송 대기 · SUBMITTING 전송 중 · SUBMITTED 접수 · PARTIALLY_FILLED 부분 체결 · CANCEL_PENDING 취소 요청 · UNKNOWN 미확정 · FILLED 체결 완료 · CANCELED 취소됨 · REJECTED 거부됨 · EXPIRED 만료 · NOT_SENT 미전송 |
| `CommandStatus` | pending 대기 · running 실행 중 · succeeded 완료 · failed 실패 · rejected 거절 · expired 만료 |
| `CommandErrorCode` | invalid_payload 입력이 잘못되었습니다 · unknown_type 알 수 없는 명령입니다 · state_forbidden 지금 거래 상태에서는 할 수 없습니다 · precondition_failed 전제 조건이 맞지 않습니다 · expectation_failed 그 사이 상태가 바뀌었습니다 · not_found 대상을 찾을 수 없습니다 · disabled 꺼져 있는 기능입니다 · market_closed 장이 열려 있지 않습니다 · job_running 같은 작업이 실행 중입니다 · broker_unavailable 증권사에 연결할 수 없습니다 · timeout 시간이 초과되었습니다 · interrupted 재시작으로 중단되었습니다 · handler_error 내부 오류가 났습니다 |
| `ReconcileOutcome` / `DiffAction` | CLEAN 일치 · HEALED 자동 보정 · BLOCKING 불일치 · FAILED 실패 / healed 자동 보정 · blocked 종목 차단 · halted 거래 중단 · recorded 기록만 |
| `DiffCode` | FOREIGN_ORDER 외부 주문 · ORDER_MISMATCH 주문 불일치 · FILL_GAP 체결 누락 · FILL_EXCESS 초과 체결 · SIDE_MISMATCH 방향 불일치 · POSITION_MISMATCH 수량 불일치 · UNEXPECTED_POSITION 예상 밖 보유 · CASH_DIFF 현금 차이 |
| `SymbolBlockReason` | UNKNOWN_ORDER 미확정 주문 · FOREIGN_ORDER 외부 주문 · POSITION_MISMATCH 수량 불일치 · UNEXPECTED_POSITION 예상 밖 보유 · SIDE_MISMATCH 방향 불일치 · FILL_EXCESS 초과 체결 · LATE_ADOPTION 뒤늦은 주문 확인 · AMBIGUOUS_ADOPTION 불확실한 주문 확인 · TRIPWIRE 안전 차단 · SYMBOL_REJECTED 종목 거부 · OPERATOR 운영자 |
| `BlockScope` / `Delivery` | ALL 모든 주문 · ENTRY 신규 진입 / NOT_SENT 미전송 · AMBIGUOUS 불확실 · RESPONDED 응답 받음 |
| `ResourceKind` | disk 디스크 · wal WAL 파일 · clock_skew 시계 오차 · loop_lag 루프 지연 · tx_slow 느린 쓰기 |
| `ConfigWarningCode` | calendar_expiring 캘린더 만료 임박 · calendar_projected 추정 캘린더 사용 중 · fee_schedule_expiring 수수료표 없음·만료 임박 · tax_schedule_missing 세율표 없음·만료 임박 · probe_never_run 사전 점검 미실행 · account_guard_off 계좌 확인 꺼짐 |
| `DayKind` | normal 정규 · late_open 지연 개장 · early_close 조기 폐장 · special 특수 · weekend 주말 · holiday 휴일 · year_end_closed 연말 휴장 · manual_closed 수동 휴장 |
| `SessionPhase` | CLOSED_DAY 휴장일 · PRE_OPEN 개장 전 · OPENING_AUCTION 시가 단일가 · CONTINUOUS 정규장 · CLOSING_AUCTION 종가 단일가 · POST_CLOSE 장 마감 후 |
| `ComponentStatus` / `JobRunStatus` | starting 시작 중 · ok 정상 · degraded 저하 · down 중단 · stopping 종료 중 · stopped 종료 · disabled 꺼짐 / running 실행 중 · ok 완료 · skipped 건너뜀 · error 오류 · missed 놓침 · interrupted 중단됨 |
| 청산을 내지 못한 사유(`IntentIdsResult.skipped`의 값과 거절된 명령의 `detail.why`. enum이 아니라 `ops.md` 7.2절의 글자이고, 말은 `frontend.md` 8.2절과 같다) | already_exiting 이미 청산 중 · preempt_unconfirmed 앞선 주문의 취소 미확인 · blocked 전송 보류 · rejected 브로커 거절 · not_sent 미전송 · risk_rejected 리스크 거절 · error 처리 오류 · safe_mode 안전 모드 · account_mismatch 계좌 불일치. 청산 규칙이 거절했으면 값이 규칙 번호(`S08` 꼴)이고 `S08 종목 차단`처럼 번호와 이름으로 적는다: S01 거래 상태 · S02 주문 시간대 · S03 보유 확인 · S04 매도 가능 수량 · S05 종목 상태 · S08 종목 차단 · S09 시세 신선도. 표에 없는 값은 그대로 보인다 |

### 4.3 이벤트 알림 문구

`render_event`의 표. 제목은 `<b>{tag} …</b>` 안의 글, "본문"의 `/`는 줄바꿈, `[…]`는 값이 있을 때만 넣는 조각이다. P는 우선순위(0이 가장 급함), TTL은 `expires_at = record.ts + TTL`. 표에 없는 type은 제목 `{type}`, 본문 `summary_ko`, TTL 6시간, P는 심각도에서(critical 0, error 1, warning 3, notice 5, 그 밖 6). `record.severity`가 `critical`이면 표의 값과 무관하게 P 0, TTL 24h다(긴급 알림, 3.3.4절).

| type | P | TTL | 제목 | 본문 |
|---|---|---|---|---|
| `system.trader_started` | 3 | 6h | `{profile} 에이전트 시작` | `거래 상태: {trading_state_ko}` / `시작 {startup_s}초 · 주문 확인 {orders_resolved}건 · 미확정 {unknown_left}건 · 중단된 판단 {runs_abandoned}건` |
| `system.trader_stopped` | 2 | 6h | `{profile} 에이전트 종료` | `사유 {reason} · {정상 종료\|비정상 종료} · {budget_used_s}초` / `미확정 처리 {orders_marked_unknown}건 · 진입 주문 취소 {entries_canceled}건 · 남은 진입 주문 {entries_left}건` / `종료 중에는 손절·익절 감시가 동작하지 않습니다.` |
| `system.unclean_shutdown_detected` | 2 | 6h | `이전 실행이 비정상 종료되었습니다` | `마지막 생존 신호: {last_beat_at}` / `주문과 보유를 증권사와 다시 맞춘 뒤 시작합니다.` |
| `system.resource_warning` | 4 | 1h | `자원 경고: {kind_ko}` | `현재 {observed} · 한도 {limit}` |
| `system.config_warning` | 4 | 12h | `설정 경고: {code_ko}` | `[{detail}]`. 요율의 두 코드는 만료 전의 예고(`ops.md` 5.1절: `none`, `expires <날짜>`)와 만료 뒤의 조회(`marketdata.md` 3.4절)가 함께 쓰므로 이름이 둘을 다 말하고, 어느 쪽인지는 `detail`이 말한다(글을 풀어 읽지 않는다) |
| `system.component_status` | `record.severity`가 `error` 이상이면 0, 아니고 `down`이면 2, 그 밖 3 | P 0이면 24h, 아니면 1h | `{component} 상태: {status_ko}` | `{summary_ko}` / `[{detail}]` |
| `trading.state_changed` | `to_state`가 `KILLED`·`HALTED`면 0, 아니면 1 | 24h | `거래 상태: {from_state_ko} → {to_state_ko}` | `[사유: {reasons_ko, 쉼표}]` / `변경: {actor_ko} · v{version}` / 상태별 안내 한 줄(아래) |
| `trading.settings_changed` | 4 | 6h | `설정 변경: {key}` | `{old} → {new} · {actor_ko}` |
| `trading.canary_promoted` | 3 | 6h | `초기 보호 단계 해제` | `왕복 거래가 대사로 확인되어 1주 제한을 풉니다.` |
| `market.open_unconfirmed` | 1 | 2h | `개장이 확인되지 않습니다` | `{waited_s}초를 기다렸습니다. 확인될 때까지 신규 진입을 보류합니다.` |
| `market.calendar_changed` | 4 | 6h | `캘린더 변경: {date}` | `{개장\|휴장} · {kind_ko} · {actor_ko}` |
| `risk.limit_breached` | 0 | 24h | `리스크 한도 도달: {reason_ko}` | `현재 {observed} · 한도 {limit}` / `신규 진입을 멈춥니다.` |
| `risk.symbol_block_changed` | 3 | 6h | `종목 차단: {sym}` (`active`가 거짓이면 `종목 차단 해제: {sym}`) | `사유 {reason_ko} · 범위 {scope_ko}` |
| `risk.protective_exit` | 2 | 2h | `{trigger_ko} 발동: {sym}` | `기준가 {stop_price}원 · 현재가 {last_price}원` / `매도 주문을 냅니다.` |
| `approval.requested` | 1 | `payload.expires_at`까지 | `승인 요청 #{approval_no}` | `{sym} {side_ko} {qty}주 · 예상 {est_cost_krw}원` / `만료 {expires_at}` / `대시보드에서 승인하거나 거부하세요.` (outbox가 4.4.1절 문구로 바꾼다. 이 줄은 바꾸지 못했을 때의 대비다) |
| `approval.decided` | 1 | 6h | `승인 요청 종료: {status_ko}` | `{actor_ko}` (outbox가 4.4.1절로 바꾼다) |
| `approval.expired` | 1 | 6h | `승인 요청 만료` | `시간 안에 응답이 없어 자동으로 거부했습니다.` (위와 같음) |
| `order.unknown` | 0 | 24h | `주문 결과 미확정: {sym}` | `주문 #{order_id} · 전달 {delivery_ko}` / `확인될 때까지 이 종목의 신규 주문을 막습니다.` |
| `order.resolved` | 3 | 6h | `미확정 주문 확인: #{order_id}` | `결과 {state_ko}[ · 판정 {attribution}]` |
| `order.updated` | `needs_operator`면 0, 아니고 `REJECTED`면 2, 그 밖 6 | P 0이면 24h, 아니면 2h | `주문 거부: {sym}` / `운영자 확인 필요: {sym}` / 그 밖 `주문 {state_ko}: {sym}` | `주문 #{order_id}[ · 사유 {state_reason}]` / `체결 {filled_qty}주 · 취소 {canceled_qty}주`. 같은 주문·상태의 알림은 10분에 한 번이다(core의 간격 제한) |
| `fill.recorded` | 3 | 2h | `체결: {sym} {side_ko} {qty}주` | `{price}원 · 누적 {cum_qty_after}주` (`price`가 없으면 `가격 확인 중`). 수량 0인 보정 행은 core가 알리지 않는다 |
| `broker.auth_failed` | 0 | 24h | `증권사 인증 실패` | `코드 {code}` / `[키를 확인하세요. 토큰을 받을 수 없습니다.]`(`fatal`) / `[재발급을 멈췄습니다. 운영자 확인이 필요합니다.]`(`latched`). `code`가 `kit_server_mismatch`면(`broker.md` 8.6절. 토큰은 되는데 킷이 다른 곳을 본다) 뒤의 두 줄 대신 `킷이 KIWOOM_ENV와 다른 서버나 계좌를 봅니다. 킷 설정이나 KIWOOM_ENV를 고치세요.` |
| `broker.rate_limited` | 5 | 1h | `API 호출 제한` | `{api_id} · {lane}[ · 조정된 한도 초당 {learned_n}회]` |
| `broker.account_mismatch` | 0 | 24h | `계좌 불일치 — 긴급 정지` | `기대 {expected_fp} · 관측 {observed_fp}` / `설정한 계좌와 다릅니다. 모든 주문을 막았습니다.` |
| `broker.wire_drift` | 2 | 6h | `응답 형식 변화: {api_id}` | `없는 필드: {missing_keys 앞 5개}[ 외 {n}개]` |
| `broker.stream_state` | 2 | 2h | `실시간 연결 중단` | `[{reason}]` / `조회 방식으로 계속 감시합니다.` |
| `broker.call_failed` | 3 | 1h | `증권사 호출 실패: {api_id}` | `{error_kind} · 연속 {consecutive}회` |
| `security.dashboard_lockout` | 2 | 2h | `대시보드 로그인 잠금` | `IP {ip} · {until}까지` |
| `security.dashboard_login` | 5 | 1h | `대시보드 로그인 실패` | `사용자 {username} · IP {ip}` |
| `report.daily_published` | 4 | 12h | `{trade_date} 마감 요약` | `{summary_ko}` (5.1.3절이 만든다) / `자세한 내용은 대시보드의 리포트 화면에 있습니다.` |
| `scheduler.job_finished` | 2 | 6h | `작업 {status_ko}: {job_id}` | `{run_key} · {elapsed_ms}ms` |
| `reconcile.finished` | 1 | 6h | `대사 {outcome_ko}` | `범위 {scope} · 계기 {trigger} · 차이 {diffs}건` |
| `reconcile.diff_found` | 1 | 6h | `장부 불일치: {code_ko}[ {sym}]` | `조치 {action_ko}` / `대시보드의 대사 화면에서 확인하세요.` |
| `agent.model_fallback` | 3 | 1h | `판단 모델 실패` | `상태 {status} · 연속 {streak}회` / `이번 판단은 보류로 처리했습니다.[ 차단기가 열려 당분간 모델을 부르지 않습니다.]` |

`trading.state_changed`의 상태별 안내: `KILLED` → `모든 신규 주문을 막았습니다(취소만 허용). 보호 청산도 멈춰 보유 종목은 손절 없이 남습니다. 해제는 대시보드에서 합니다.` · `HALTED` → `_exits_stopped(to_state, reasons)`(4.2절 8번)가 참이면 `신규 진입과 청산이 모두 멈췄습니다. 보유 종목은 손절 없이 남습니다. 해제 조건은 대시보드의 거래 상태 화면에 있습니다.`, 거짓이면 `신규 진입을 막았습니다. 보호 청산은 막지 않습니다. 해제 조건은 대시보드의 거래 상태 화면에 있습니다.` · `PAUSED` → `신규 진입을 막았습니다. 청산과 보호 청산은 막지 않습니다.` · `RUNNING` → 없음. ("계속됩니다"라고 쓰지 않는다 — 안전 모드에서 `trading.reset`을 하면 상태는 `PAUSED`여도 재시작 전까지 청산이 나가지 않는다.)

### 4.4 그 밖의 문구

#### 4.4.1 승인

`approval_request(approval, intent, now)`:

```
<b>{tag} 승인 요청 #{approval_no}</b>
{sym} {side_ko} {intent.qty}주 · 예상 {approval.est_cost_krw}원
근거: {clip(intent.rationale_ko, 300)}
만료: {expires_at HH:MM:SS} (약 {m}분 {s}초 남음)
```

버튼 한 행: `buttons([("승인", ids.approval_callback_data(approval_no, nonce, ApprovalVerdict.APPROVE)), ("거부", ids.approval_callback_data(approval_no, nonce, ApprovalVerdict.DENY))])`. 남은 시간은 `approval.expires_at − now`(서버 시계, 0 미만이면 0초)다.

`approval_closed(approval, intent)`: 제목 `<b>{tag} 승인 요청 #{approval_no} — {status_ko}</b>`, 둘째 줄은 요청과 같은 종목 줄(`intent`가 없으면 `approval.summary_ko`), 셋째 줄은 상태별(`{actor_ko}`는 `approval.resolved_by`에서): `approved` → `승인: {actor_ko} · {resolved_at}` · `denied` → `거부: {actor_ko} · {resolved_at}` · `expired` → `시간 안에 응답이 없어 자동으로 거부했습니다.` · `canceled` → `주문 의도가 먼저 끝나 요청을 닫았습니다.`

#### 4.4.2 확인과 결과

`confirm_prompt(payload, nonce, ttl_s)` → 문구 `<b>{tag} 확인: {제목}</b>` / `{효과}` / `{ttl_s}초 안에 [확인]을 누르세요.` 와 버튼 `buttons([("확인", f"cfm:{nonce}:ok"), ("취소", f"cfm:{nonce}:no")])`. **첫 버튼은 항상 "확인"이다**(`testing.md` 가정 N-3).

| 명령 type (payload) | 제목 | 효과 | 성공 결과 줄(`command_result`) |
|---|---|---|---|
| `trading.kill` | 긴급 정지 | 모든 신규 주문을 막고 살아 있는 주문을 취소합니다. 보호 청산도 멈춥니다(보유 종목은 손절 없이 남습니다). 해제는 대시보드에서만 할 수 있습니다. | `상태 {state_ko} · 취소 요청 {cancel_requested}건 · 확인 {cancel_confirmed}건 · 미확인 {cancel_pending}건 · 살아 있는 주문 {orders_left}건` + 아래의 남은 일 |
| `trading.pause` | 일시정지 | 신규 진입을 멈춥니다. 청산과 보호 청산은 막지 않습니다. | `상태 {state_ko}` |
| `trading.resume` | 거래 재개 | 신규 진입을 다시 허용합니다(지금 상태 v{expect_version}). | `상태 {state_ko}` |
| `trading.flatten` (`ALL`) | 전량 청산 | 살아 있는 매수 주문을 취소하고 보유 종목 전부에 매도 주문을 냅니다. | `청산 진행 {n}종목` + 아래의 제외 목록 |
| `trading.flatten` (`SYMBOL`) | 종목 청산: {sym} | 이 종목의 살아 있는 매수 주문을 취소하고 보유 수량 전부에 매도 주문을 냅니다. | 위와 같음 |
| `order.cancel_all` (`ALL`) | 전체 주문 취소 | 살아 있는 주문을 모두 취소합니다. | `취소 요청 {requested}건 · 확인 {confirmed}건` |
| `order.cancel_all` (`ENTRIES`) | 진입 주문 취소 | 살아 있는 진입(매수) 주문만 취소합니다. | 위와 같음 |
| `reconcile.run` | 대사 실행 | 주문·보유·현금을 증권사와 지금 맞춥니다. | `결과 {outcome_ko} · 차이 {diffs}건` |
| `symbol.block` | 종목 차단: {sym} | 이 종목의 모든 신규 주문을 막습니다. | `{sym}: 차단 중` |
| `symbol.unblock` | 종목 차단 해제: {sym} | 운영자가 건 차단을 풉니다. | `{sym}: {차단 중\|차단 없음}`(`active`) |
| `approval.decide` | 승인 응답 | (확인 단계 없음) | `승인 요청: {status_ko}` |

- `confirm_ack(command)`: `<b>{tag} {제목} — 접수</b>` / `명령 #{id}를 접수했습니다. 결과를 이 메시지에 알려 드립니다.`
- `confirm_closed(payload, why)`: `<b>{tag} {제목} — {취소\|만료\|거절}</b>` / `명령을 보내지 않았습니다.`
- `command_result(command)`: `<b>{tag} {제목} — {status_ko}</b>` / 결과 줄 / `#{id} · {actor_ko}`. 결과 줄은 `SUCCEEDED`면 위 표(`commands.parse_command_result(type, result)`로 읽는다), `EXPIRED`면 `시간 안에 처리되지 않아 만료되었습니다. 실행되지 않았습니다.`(만료된 행에는 `error_code`가 없다), `FAILED`·`REJECTED`면 `{error_code_ko}[: {clip(error_message, 150)}][ ({why_ko})]`다. 실패·거절의 `result`는 결과 모델이 아니라 `{"detail": …}` 또는 `None`이라(`ops.md` 7.1.2절) `parse_command_result`로 읽지 않는다. `why_ko`는 `result["detail"]["why"]`가 글자일 때 4.2절의 "청산을 내지 못한 사유" 줄에서 찾은 말이다 — 안전 모드에서 거절된 `/flatten`이 까닭 없이 "전제 조건이 맞지 않습니다"로만 보이지 않게 한다. 제목은 `commands.parse_command_payload(type, payload)`에서 다시 만든다.
- **남은 일을 숨기지 않는다**(`KillResult`, `IntentIdsResult`). kill: `deferred`면 `지금은 취소를 보낼 수 없어 미뤘습니다. 보낼 수 있게 되면 다시 시도합니다.`를, `orders_left > 0`이거나 `deferred`면 `HTS에서 주문을 확인하고 남아 있으면 직접 취소하세요.`를 결과 줄 뒤에 한 줄씩 붙인다(원장을 읽지 못한 kill은 `orders_left = 0`, `deferred = True`다 — `ops.md` 6.1.6절). flatten: `n = len(intent_ids)`는 진행 중인 청산만 센다. `skipped`가 있으면 `제외 {m}종목: {sym}({사유_ko}), …`를 종목 코드순으로 10개까지 적고 넘으면 `외 {k}종목`을 붙인다. `n = 0`이고 제외만 있으면 첫 줄은 `청산 주문을 내지 못했습니다.`, 둘 다 비었으면 `청산할 보유 종목이 없습니다.` 한 줄이다. 페이퍼 모드면 첫 줄은 `청산 의도 {n}종목을 기록했습니다(페이퍼 모드라 주문은 내지 않습니다).`다. 남은 일이 있는 성공(`orders_left > 0`, `deferred`, `skipped`)은 제목의 `{status_ko}`를 `완료(확인 필요)`로 적는다.

#### 4.4.3 조회 응답

`status(view)`:

```
<b>{banner} 상태</b>
거래 상태: {state_ko} (v{version})[ · 사유: {reasons_ko}]
장: {phase_ko} · {now HH:MM:SS}
평가자산 {equity_krw}원 · 현금 {cash_krw}원 ({equity.at HH:MM} 기준)
오늘 실현손익 {realized_today_krw}원 · 평가손익 {unrealized_krw}원
보유 {n_positions}종목 · 살아 있는 주문 {n_live_orders}건 · 승인 대기 {n_pending_approvals}건
막는 불일치 {n_blocking_diffs}건 · 차단 종목 {n_blocks}개
```

`equity`가 없으면 넷째·다섯째 줄 대신 `계좌 스냅샷이 아직 없습니다.` `phase`가 `None`이면 `{phase_ko}`는 `캘린더 없음`이다. `n_positions > 0`인데 `_exits_stopped(state.state, state.reasons)`가 참이거나 `phase`가 `None`이면 거래 상태 줄 다음에 `보호 청산이 멈춰 있습니다. 보유 종목은 손절 없이 남아 있습니다.`를 넣는다.

`positions(lines)`: 제목 `<b>{tag} 보유 {n}종목</b>`, 줄마다 `{sym} {qty}주 · 평단 {avg_cost}원 · 현재 {last_price}원 ({pnl_pct})[ · 손절 {stop_price}원][ · 익절 {tp_price}원]`(`pnl_pct = money.pct_change(last_price, avg_cost)`, 가격이 없으면 `—`). 없으면 `보유 종목이 없습니다.`

`orders(live, n_today)`: 제목 `<b>{tag} 살아 있는 주문 {n}건 · 오늘 전체 {n_today}건</b>`, 줄마다 `#{id} {sym} {side_ko} {qty}주 · {limit_price}원(없으면 시장가) · {state_ko} · 체결 {filled_qty}주`. 없으면 `살아 있는 주문이 없습니다.`

`help()`:

```
<b>{banner} 명령</b>
/status 상태 요약 · /positions 보유 종목 · /orders 살아 있는 주문
/pause [사유] 신규 진입 멈춤
/resume {profile} 거래 재개
/kill [사유] 긴급 정지
/flatten [종목코드] 전량 또는 한 종목 청산
/cancel_all [entries] 주문 취소
/reconcile 대사 실행
/block 종목코드 [사유] · /unblock 종목코드
변경 명령은 [확인] 버튼을 눌러야 실행됩니다. 승인은 승인 요청 메시지의 버튼으로 합니다.
```

#### 4.4.4 아침 안내

`morning_notice(facts)`(모듈 함수와 `Texts.morning_notice`는 같은 결과). `facts`의 키는 `ops.md` 5.1절: `trade_date`, `profile`, `kiwoom_env`, `trading_mode`, `trading_state`, `trading_reasons`, `day_kind`, `open`, `cont_end`, `close`(UTC 문자열 또는 null), `safe_mode`, `warnings`(`ConfigWarningCode` 값 목록).

```
<b>{tag} {profile} {trade_date} 아침 안내</b>
거래 상태: {state_ko}[ · 사유: {reasons_ko}]
오늘 장: {day_kind_ko} · 개장 {open HH:MM} · 정규장 종료 {cont_end HH:MM} · 마감 {close HH:MM}
[안전 모드: 반복 재시작으로 증권사에 접속하지 않았습니다.]
[경고: {code_ko, 쉼표}]
```

`open`이 null이면 셋째 줄은 `오늘은 휴장일입니다({day_kind_ko}).` 모르는 키는 무시하고 없는 키는 `—`로 둔다(예외를 올리지 않는다).

#### 4.4.5 한 줄 문구 (`notice(code, **params)`)

| code | 문구 | 쓰는 자리 |
|---|---|---|
| `unknown_command` | `알 수 없는 명령입니다. /help 를 보세요.` | 응답 메시지 |
| `bad_args` | `사용법: {usage}` | 응답 메시지 |
| `resume_needs_profile` | `재개하려면 프로필 이름을 함께 보내세요: /resume {profile}` | 응답 메시지 |
| `too_old` | `{age}초 전에 보낸 명령이라 실행하지 않았습니다. 다시 보내 주세요.` | 응답 메시지 |
| `rejected` | `명령을 받을 수 없습니다: {error_ko}` | 응답 메시지 |
| `failed` | `명령을 처리하지 못했습니다. 대시보드에서 확인하세요.` | 응답 메시지(4.5.3절 6번) |
| `confirm_ok` / `confirm_no` | `확인했습니다. 접수되면 이 메시지가 바뀝니다.` / `취소했습니다.` | 콜백 응답(원장 쓰기보다 앞이라 접수했다고 말하지 않는다) |
| `confirm_expired` | `확인 시간이 지났습니다. 명령을 다시 보내 주세요.` | 콜백 응답 |
| `confirm_other_user` | `명령을 보낸 사람만 확인할 수 있습니다.` | 콜백 응답 |
| `approval_working` | `처리 중입니다. 결과는 이 메시지에 표시됩니다.` | 콜백 응답 |
| `approval_stale` | `오래된 버튼입니다. 최신 승인 요청을 확인하세요.` | 콜백 응답(F34) |
| `approval_closed` | `이미 {status_ko} 요청입니다.` | 콜백 응답(F33) |
| `not_allowed` | `권한이 없습니다.` | 콜백 응답(허용 채팅 안의 허용되지 않은 사용자) |

응답 메시지는 제목 줄 없이 한 줄로 보낸다. 콜백 응답은 태그 없는 평문이다(200자 이하).

### 4.5 `notify/poller.py`

#### 4.5.1 공개 이름

```python
class IncomingUpdate(Protocol):   # 읽기 전용 속성 10개. 이름·타입은 3.1.2절 TgUpdate와 같다
    @property
    def update_id(self) -> int: ...
    # kind, chat_id, chat_type, user_id, message_id, sent_at, text, callback_id, data

class TelegramApi(Protocol):      # notify.telegram_client.TelegramClient가 구조적으로 만족한다
    async def get_me(self) -> tuple[int, str]: ...                 # (id, username)
    async def get_updates(self, offset: int | None, *, timeout_s: float,
                          limit: int = 50) -> Sequence[IncomingUpdate]: ...
    async def answer_callback(self, callback_id: str, text: str | None = None, *,
                              alert: bool = False) -> None: ...

@dataclass(frozen=True, slots=True)
class PollerDeps:
    settings: Callable[[], TraderSettings]
    api: TelegramApi | None            # None = Telegram 꺼짐
    db: DatabasePort; kv: KvRepo; commands: CommandRepo; audit: AuditRepo
    notifier: NotifierPort; notifications: NotificationRepo
    approvals: ApprovalRepo; positions: PositionRepo; orders: OrderRepo
    account: AccountRepo; marketdata: MarketDataRepo
    trading_state: TradingStatePort; calendar: MarketCalendarPort
    texts: Texts; clock: Clock; pacer: Clock; wall: WallClock; ids: IdFactory
    on_command_inserted: Callable[[], None] | None = None   # 조립 루트가 dispatcher.wake를 건다

class Poller:
    LOOP_NAME: Final = "notify.poller"                      # LoopSpec 이름(단계 13)
    def __init__(self, deps: PollerDeps) -> None: ...
    def subscribe(self, bus: EventBus) -> Subscription: ...  # topics=("command",), name="notify.poller.results"
    async def run(self) -> None: ...                         # 취소로만 끝난다
    async def stop(self) -> None: ...                        # AppOps.stop_poller(T1). 멱등, 즉시 반환
```

Telegram 메서드 가운데 poller가 직접 부르는 것은 `get_me`, `get_updates`, `answer_callback`뿐이다. 메시지 송신·수정은 전부 `NotifierPort.enqueue`를 거친다(간격·재시도·기록을 outbox 한 곳이 맡는다). 예외는 종류를 가리지 않고 같은 백오프로 받는다(`getattr(exc, "kind", None)`은 로그에만 쓴다).

메모리 상태: `_offset: int | None`, `_bot: str`, `_confirms: dict[str, _Pending]`(4.7절), `_origins: dict[int, int]`(명령 id → 채팅, 최대 100개), `_denied_at: dict[tuple[int, int], float]`(최대 100개), `_backoff: float`, `_stopping: bool`. 전부 잃어도 안전하다.

#### 4.5.2 `run()` — 장폴링 루프

1. `deps.api is None`이거나 `settings().telegram_commands_enabled`가 거짓이면 끝나지 않는 대기(조회·명령·승인 버튼 전부 꺼짐. 알림 송신은 그대로 동작한다).
2. 봇 이름: `me = await api.get_me()`; `self._bot = me[1].lower()`. 실패하면 7번 백오프 뒤 다시.
3. offset: `await kv.get(*KV_TELEGRAM_UPDATE_OFFSET)`. **저장된 값이 없을 때만** 밀린 것을 건너뛴다: `ups = await api.get_updates(-1, timeout_s=0, limit=1)`; 있으면 `ups[-1].update_id + 1`을 저장한다(없으면 `None`인 채로 둔다). 저장된 값이 있으면 건너뛰지 않는다 — 재시작 사이에 온 승인 응답을 잃지 않으려는 것이고, 오래된 명령은 4.5.3절 5번의 나이 검사가 걸러 낸다.
4. 결과 맞춤: `await self._sweep_results()`(4.5.6절).
5. 반복: `self._stopping`이면 끝나지 않는 대기. `ups = await api.get_updates(self._offset, timeout_s=settings().telegram_poll_timeout_s)`(총 기한 `timeout + 15`초와 read 타임아웃 `timeout + 10`초는 클라이언트가 건다). 성공하면 `_backoff`를 `POLL_BACKOFF_MIN_S`로 되돌린다.
6. 업데이트마다(오름차순): `self._stopping`이면 남은 것을 버려 두고 5번으로(offset을 넘기지 않았으므로 다음 시작 때 다시 온다). `update_id < self._offset`이면 건너뛴다(재전달). 그 밖에는 **먼저** `self._offset = update_id + 1`을 자기 트랜잭션으로 저장하고(`await db.write(lambda tx: kv.put(tx, *KV_TELEGRAM_UPDATE_OFFSET, offset))`), 그 다음 `await self._handle(update)`. `_handle`의 예외는 `ERROR poller_update_failed`(`update_id`, 예외 클래스 이름)로 남기고 다음 업데이트로 간다. offset 저장이 실패하면 그 업데이트를 처리하지 않고 7번으로 간다.
7. 실패: `WARNING poller_poll_failed`(예외 클래스, `kind`) → `await pacer.sleep(self._backoff)` → `_backoff = min(POLL_BACKOFF_MAX_S, _backoff × 2)` → 5번으로. 무한 재시도다(아키텍처 5.10절).

`stop()`은 `_stopping = True`만 한다. 진행 중인 장폴링 요청은 T9의 클라이언트 닫기나 Supervisor의 취소로 끝난다.

#### 4.5.3 `_handle(update)` — 권한, 나이, 분기

1. `kind == "other"`이거나 `user_id`·`chat_id`가 없으면 무시.
2. 권한(메시지와 콜백 모두):

   | 조건(위에서부터) | 판정 |
   |---|---|
   | `chat_id`가 `settings().telegram_allowed_chat_ids`에 없음 | 거부(`chat`) |
   | `telegram_allowed_user_ids`가 비어 있지 않고 `user_id`가 거기 없음 | 거부(`user`) |
   | 사용자 목록이 비어 있고 (`chat_type != "private"` 또는 `user_id != chat_id`) | 거부(`user`) — 그룹 채팅은 사용자 목록이 필수다 |
   | 그 밖 | 허용 |

3. 거부: 메시지에는 **응답하지 않는다**. 콜백이면 `answer_callback(callback_id, notice("not_allowed"))`(실패 무시). 같은 `(user_id, chat_id)`에 대해 `UNAUTH_AUDIT_INTERVAL_S` 안에 남긴 적이 없으면 `audit.append(tx, AuditEntry(at=tx.wall, actor=ids.telegram_actor(user_id), source=CommandSource.TELEGRAM, action="telegram:denied", target=str(chat_id), outcome=AuditOutcome.DENIED, detail={"reason": "chat"|"user", "kind": update.kind}))`. 메시지 본문은 어디에도 남기지 않는다. 끝.
4. 콜백이면 4.5.5절로. 메시지인데 `text`가 없거나 `/`로 시작하지 않으면 무시.
5. 나이: `sent_at`이 없으면 무시. `age = timeutil.seconds_between(update.sent_at, wall.wall_now())`; `age > settings().telegram_max_command_age_s`면 `notice("too_old", age=int(age))`로 응답하고 끝.
6. 4.6절 문법으로 해석해 조회는 4.5.4절 1번, 변경은 2번으로. 여기서 나온 예외(`CancelledError` 제외)는 `ERROR poller_update_failed` 뒤 `notice("failed")`로 답한다 — 조회가 실패해도 운영자에게 침묵하지 않는다(그 답까지 실패하면 로그만 남는다).

응답 메시지(`_reply(update, text, n=0)`): `db.write`에서 `notifier.enqueue(tx, NotificationDraft(kind="reply", priority=1, dedupe_key=f"reply:{update_id}:{n}", text_html=text, chat_id=update.chat_id, expires_at=tx.now + REPLY_TTL_S))`.

#### 4.5.4 조회와 확인 요청

1. **조회**(명령 행을 만들지 않는다 — 아키텍처 6.8절):
   - `/status`: `StatusView(state=trading_state.current(), phase=phase, now=clock.now(), equity=await account.latest_equity(), n_positions=len(await positions.open_positions()), n_live_orders=len(await orders.live()), n_pending_approvals=len(await approvals.pending()), n_blocking_diffs=len(await account.open_diffs(DiffSeverity.BLOCKING)), n_blocks=len(await account.active_blocks()))`. `phase`는 `calendar.phase(clock.now())`이고 `CalendarMissing`이면 `None`이다(F23 — 캘린더가 없어 거래가 멈춘 바로 그때 상태를 물어볼 수 있어야 한다).
   - `/positions`: `open_positions()` + `live_plans()`(`position_id`로 짝짓는다) + `marketdata.latest_quotes(symbols)`의 현재가 → `PositionLine`.
   - `/orders`: `orders.live()`와 `len(await orders.day_orders(timeutil.trade_date_of(clock.now())))`.
   - 결과 문구마다 `_reply(update, text, n)`.
2. **확인 요청**: payload를 만든다(4.6절. `pydantic.ValidationError`면 `bad_args`). `nonce = deps.ids.token_hex(4)`(8자 16진수). `self._confirms[nonce] = _Pending(payload, user_id, chat_id, deadline=pacer.monotonic() + ttl)`(`ttl = settings().telegram_confirm_ttl_s`; 수가 `CONFIRM_MAX_PENDING`을 넘으면 가장 오래된 것을 지운다). `text, btns = texts.confirm_prompt(payload, nonce, ttl)`을 `NotificationDraft(kind="command.confirm", priority=1, dedupe_key=f"cfm:{nonce}", text_html=text, reply_markup=btns, chat_id=chat_id, expires_at=tx.now + ttl)`로 넣는다.

#### 4.5.5 콜백

콜백 데이터는 신뢰하지 않는다: 정규식 두 개(`ids.parse_approval_callback`, `^cfm:([0-9a-f]{8}):(ok|no)$`)에 맞지 않으면 `answer_callback(callback_id)`만 하고 끝. 순서는 항상 **콜백 응답 → 원장 쓰기**이고, 응답보다 앞서는 것은 문구를 고르는 로컬 읽기 한 번뿐이다. `answer_callback`의 실패는 로그만 남기고 계속한다.

**확인 콜백** (`p = self._confirms.get(nonce)`):

| 조건(위에서부터) | 콜백 응답 | 그 다음 |
|---|---|---|
| `p`가 없거나 `pacer.monotonic() > p.deadline` | `confirm_expired` | 대기 삭제. 프롬프트를 `confirm_closed(payload, "expired")`로 수정(`p`가 없으면 수정하지 않는다) |
| `update.user_id != p.user_id` | `confirm_other_user` | 없음(대기 유지) |
| `no` | `confirm_no` | 대기 삭제. 프롬프트를 `confirm_closed(payload, "canceled")`로 수정 |
| `ok` | `confirm_ok` | 대기 삭제. 아래 트랜잭션 |

`ok`의 트랜잭션(한 번의 `db.write`):

1. `new = core.commands.new_command(p.payload, source=CommandSource.TELEGRAM, actor=ids.telegram_actor(update.user_id), idempotency_key=ids.telegram_idempotency_key(update.update_id), wall_now=tx.wall)` — 키는 **콜백 업데이트**의 id다. `CommandRejected`면 트랜잭션 없이 프롬프트를 `confirm_closed(payload, "rejected")`로 수정하고 끝.
2. `record, created = await deps.commands.insert(tx, new)`.
3. `prompt = await notifications.by_dedupe_key(chat_id, f"cfm:{nonce}", tx)`; 접수 문구를 `NotificationDraft(kind="command.result", dedupe_key=f"cmdack:{record.id}", text_html=texts.confirm_ack(record), chat_id=chat_id, priority=1, op=EDIT, edit_of_id=prompt.id)`로 넣는다(`prompt`가 없으면 `op=SEND`).
4. `created`이고 훅이 있으면 `tx.after_commit(on_command_inserted)`.

프롬프트 수정(`expired`·`canceled`·`rejected`)도 같은 방식의 `EDIT` 초안이다(`dedupe_key=f"cfmend:{nonce}"`).

**승인 콜백** (`cb = ids.parse_approval_callback(data)`; `row = await approvals.get_by_no(cb.approval_no)`):

| 조건(위에서부터) | 콜백 응답 | 그 다음 |
|---|---|---|
| `row`가 없거나 `row.nonce != cb.nonce` | `approval_stale` | 없음(F34: 복원된 원장의 옛 버튼) |
| `row.status`가 `pending`이 아님 | `approval_closed` | 없음(F33. 불필요한 명령을 줄일 뿐이고 권위는 처리기의 CAS다) |
| 그 밖 | `approval_working` | `ApprovalDecide(approval_no=cb.approval_no, nonce=cb.nonce, verdict=cb.verdict)`를 위 1·2·4번과 같은 방식으로 넣고 `self._origins[record.id] = chat_id` |

승인의 결과는 `approval.decided` 이벤트가 만든 수정(3.3.2절 4번)이 원래 메시지에 보여 준다. poller는 승인 표를 쓰지 않는다.

#### 4.5.6 명령 결과 알림

버스 구독(`subscribe`)의 처리기: `record.type != "command.finished"`이거나 `payload.source`가 `TELEGRAM`이 아니면 무시, 아니면 `await self._report(payload.command_id)`. 버스는 깨움 신호이므로 판단은 원장을 다시 읽어서 한다.

`_report(command_id)`:

1. `cmd = await deps.commands.get(command_id)`; 없거나 `cmd.finished`가 거짓이면 끝.
2. 원점: `settings().telegram_allowed_chat_ids`의 채팅마다 `ack = await notifications.by_dedupe_key(chat, f"cmdack:{command_id}")`. 찾으면 `NotificationDraft(kind="command.result", dedupe_key=f"cmdres:{command_id}", text_html=texts.command_result(cmd), chat_id=chat, priority=ack.priority, op=EDIT, edit_of_id=(ack.edit_of_id if ack.op is NotificationOp.EDIT else ack.id))`를 넣는다 — 확인 메시지가 결과로 바뀐다(아키텍처 7.6절).
3. 못 찾았고 `cmd.type == "approval.decide"`이며 `SUCCEEDED`면 아무것도 하지 않는다.
4. 그 밖에는 새 메시지: 같은 초안을 `op=SEND`, `priority=1`, `chat_id=self._origins.get(command_id)`(없으면 `None` = 알림 대상 전부)로 넣는다. 승인 명령이 실패했을 때(그 사이 만료·중복) 사용자가 이 메시지로 안다.

`dedupe_key`가 `cmdres:{id}`이므로 버스와 맞춤이 겹쳐도 한 번만 간다. `_sweep_results()`(시작 때 한 번): `deps.commands.page(CommandFilter(source=CommandSource.TELEGRAM, statuses=(SUCCEEDED, FAILED, REJECTED, EXPIRED)), None, 50)`의 항목 가운데 `created_at`이 `wall.wall_now()`에서 `RESULT_SWEEP_WINDOW_S` 안인 것마다 `_report`.

### 4.6 명령 문법

해석: `text.split()`의 첫 토큰이 `/이름[@봇]`. `@봇`이 있고 `self._bot`과 다르면 무시한다(다른 봇에게 한 말). 이름은 소문자로, 나머지 토큰이 인자다. 종목코드는 대문자로 바꾼 뒤 `^[0-9A-Z]{6}$`로 검사한다. 사유는 나머지 토큰을 공백으로 이어 200자로 자른다. 표에 없는 이름은 `unknown_command`, 인자가 틀리면 `bad_args`(사용법은 "입력" 열 그대로).

| 입력 | 종류 | 만들어지는 것 |
|---|---|---|
| `/help`, `/start` | 조회 | `texts.help()` |
| `/status` · `/positions` · `/orders` | 조회 | 4.5.4절 1번 |
| `/pause [사유]` | 확인 | `TradingPause(reason_text=사유 또는 None)` |
| `/resume <프로필>` | 확인 | 인자가 `settings().profile`과 같아야 한다(다르거나 없으면 `resume_needs_profile` — 카탈로그의 `ConfirmLevel.TYPE_PROFILE`에 해당). `TradingResume(expect_version=trading_state.current().version)` — 버전은 **요청 시점**에 잡는다 |
| `/kill [사유]` | 확인 | `TradingKill(reason_text=사유 또는 None)` |
| `/flatten [종목코드]` | 확인 | `TradingFlatten(scope=FlattenScope.ALL)` 또는 `TradingFlatten(scope=FlattenScope.SYMBOL, symbol=코드)` |
| `/cancel_all [entries]` (별칭 `/cancelall`) | 확인 | `OrderCancelAll(scope=CancelScope.ALL)` 또는 `(scope=CancelScope.ENTRIES)` |
| `/reconcile` | 확인 | `ReconcileRunCmd()` |
| `/block <종목코드> [사유]` | 확인 | `SymbolBlockCmd(symbol=코드, scope=BlockScope.ALL, note=사유 또는 None)` |
| `/unblock <종목코드>` | 확인 | `SymbolUnblockCmd(symbol=코드)` |

Telegram으로 보낼 수 없는 명령(`trading.reset`, `order.cancel`, `order.manual_exit`, `order.resolve_unknown`, `settings.set` 등)은 문법에 없다. 승인은 글자 명령이 없고 버튼뿐이다. 삭감 순서: 범위를 줄여야 하면 조회 세 개(`/status`, `/positions`, `/orders`)를 먼저 뺀다(아키텍처 18.3절 삭감 대기 목록) — 그때 `/help`에서도 뺀다.

### 4.7 확인 대기의 상태 기계

| 현재 | 계기 | 다음 | 효과 |
|---|---|---|---|
| (없음) | 변경 명령 메시지 | 대기 | 확인 프롬프트 송신 |
| 대기 | 요청한 사용자의 `ok`, 기한 안 | 끝 | 명령 삽입, 접수 문구로 수정 |
| 대기 | 요청한 사용자의 `no` | 끝 | 취소 문구로 수정 |
| 대기 | 다른 사용자의 누름 | 대기 | 콜백 응답만 |
| 대기 | 기한 뒤의 누름 | 끝 | 만료 문구로 수정 |
| 대기 | 재시작, 대기 수 초과 | 끝(잊음) | 그 뒤의 누름은 `confirm_expired` 응답. 명령은 만들어지지 않는다 |

기한은 `pacer.monotonic()`으로 잰다. 타이머 태스크는 없다 — 만료는 다음 누름 때 판정하고, 프롬프트 행 자체는 `expires_at`으로 outbox에서 만료된다.

### 4.8 실패 처리 (W2-11)

| 실패 | 감지 | 대응 | 아키텍처 |
|---|---|---|---|
| Telegram이 업데이트를 다시 보냄 | `update_id < offset` | 건너뜀. 그래도 들어오면 `tg:<update_id>` 키가 명령 중복을 막는다 | F59 |
| 처리 중 죽음 | offset이 이미 저장됨 | 그 업데이트는 잃는다(명령은 다시 보내면 된다). 두 번 실행되지 않는 쪽을 고른 것이다 | F59 |
| 허용되지 않은 채팅·사용자 | 4.5.3절 2번 | 무시 + 감사 행(간격 제한) | F60 |
| 오래된 메시지(재시작 뒤 밀린 것) | 나이 > `TELEGRAM_MAX_COMMAND_AGE_S` | 실행하지 않고 안내 | 7.6절 |
| 옛 승인 버튼 | `nonce` 불일치 | 안내 응답, 명령 없음. 사전 확인을 지나 처리기까지 갔다면 `not_found` 결과 메시지 | F34 |
| 승인 중복 클릭·만료 뒤 클릭 | 사전 확인 또는 처리기 CAS | 안내 응답 또는 `precondition_failed` 결과 메시지 | F33 |
| 확인 버튼을 다른 사람이 누름 | `user_id` 비교 | 응답만 | — |
| 장폴링 실패, 409, 401 | 예외 | 1 → 30초 백오프로 무한 재시도. 거래와 알림 송신은 영향 없음 | F58 |
| `api` 프로세스 다운 | — | poller는 trader 안에서 돌고 자기 쓰기 연결로 명령을 넣으므로 그대로 동작 | F53 |
| 원장 쓰기 실패(offset·명령) | `LedgerUnavailableError` | offset 저장 실패면 처리하지 않고 백오프. 명령 삽입 실패면 로그(사용자는 접수 문구를 받지 못한다 — 확인 메시지가 바뀌지 않으면 접수되지 않은 것이다) | F49 |
| 문구 생성 오류 | `render_event`의 예외 | 기본 문구로 대체(승인 문구는 3.3.2절: 받은 초안 그대로) | — |
| 캘린더에 올해가 없음 | `/status`의 `CalendarMissing` | `장: 캘린더 없음`으로 답한다. 거래 상태와 사유는 그대로 보인다 | F23 |
| 조회·해석 중의 예외 | 4.5.3절 6번 | `failed` 문구로 답한다 | — |

### 4.9 테스트 (W2-11)

`tests/unit/notify/test_texts.py`

| 테스트 | 확인하는 것 |
|---|---|
| `test_escape_and_strip`, `test_dynamic_text_is_escaped` | 치환 순서, `strip_html(escape_html(x)) == x`, `detail="<b>&"` → `&lt;b&gt;&amp;` |
| `test_every_notifying_event_has_template` | `telegram`이 `NEVER`가 아닌 모든 `event_spec`에 대해(테스트 안의 최소 payload 표) `kind == type`, 첫 줄이 `<b>{tag}`, 길이 ≤ `TEXT_SOFT_MAX`, `expires_at > record.ts`, P가 4.3절 표와 같다 |
| `test_priority_rules` | `state_changed` → `KILLED` 0 / `PAUSED` 1, `component_status` 심각도 `error` 0 / `down` 2 / 그 밖 3, `order.updated` `needs_operator` 0 / 거부 2 / 접수 6, 심각도 `critical`이면 어느 type이든 0. P 0은 TTL 24시간 |
| `test_unknown_event_type_uses_summary`, `test_render_failure_returns_none` | 표에 없는 type / 깨진 payload → `None` + ERROR 로그 |
| `test_labels_cover_enums`, `test_actor_labels`, `test_profile_tag_six_profiles`, `test_start_message_shows_profile_and_state` | 4.2절 2·5·7번(`system`과 `system:<n>` 둘 다), I-11 |
| `test_approval_request_text_and_buttons`, `test_approval_closed_four_statuses` | 종목·방향·수량·예상 금액·근거·남은 시간, 버튼 데이터 == `ids.approval_callback_data(...)`(64바이트 이하) / 상태별 셋째 줄 |
| `test_confirm_prompt_first_button_is_confirm`, `test_command_result_per_type_and_error` | 라벨 순서 `("확인", "취소")` / 4.4.2절 표의 줄마다. 실패는 오류 코드 라벨, 거절의 `detail.why`(`safe_mode`와 모르는 글자)는 끝의 괄호, `result`가 `None`인 거절은 괄호 없이, `EXPIRED`는 실행되지 않았다는 문구 |
| `test_kill_and_flatten_results_show_what_is_left`, `test_guidance_says_when_exits_stop` | kill: `orders_left`·`deferred`의 네 조합. flatten: 진행만, 제외만, 둘 다, 둘 다 없음, 제외 12종목, 페이퍼 모드. 남은 일이 있으면 제목이 `완료(확인 필요)` / 알림과 `/status`(보유 있음)가 `KILLED`, `HALTED`의 `execution_fault`·`calendar_missing`·`crash_loop`에서는 손절이 멈췄다고 말하고 `HALTED(daily_loss)`에서는 말하지 않는다. kill의 확인 문구도 말한다 |
| `test_morning_notice_open_closed_and_missing_keys` | 세 변형, 모듈 함수와 메서드가 같다 |
| `test_list_replies_split_under_limit`, `test_instrument_names_refresh_only_on_new_miss` | 보유 200종목 → 각 ≤ 3,800자, `(2/n)` / `instruments` 호출 수 |

`tests/unit/notify/test_poller.py` — Telegram 쪽은 테스트 파일 안의 `_StubApi`(`TelegramApi` 구현: `push_message(text, *, user_id, chat_id, age_s)`, `push_callback(data, *, user_id, chat_id)`, `fail_next(n)`, 기록 `answers`·`polls`), 알림은 `RecordingNotifier`, `NotificationRepo`는 `RecordingNotifier.drafts`에서 `(chat_id, dedupe_key)`로 찾아 주는 지역 스텁, `kv`·`commands`·`audit`은 `open_db` 위의 실제 저장소(W1-02), 나머지 저장소·서비스 포트는 `PortSpy`.

| 테스트 | 확인하는 것 |
|---|---|
| `test_offset_saved_before_handling`, `test_redelivered_update_skipped` | 처리기가 예외를 내도 offset = `update_id + 1`, `SpyDatabase.writes`에서 offset 쓰기가 명령 삽입보다 앞 / 같은 id 두 번 → 처리 한 번 |
| `test_skip_backlog_only_without_stored_offset` | 저장 값이 없으면 `get_updates(-1, timeout_s=0, limit=1)`, 있으면 그 호출이 없다 |
| `test_unauthorized_ignored_and_audited_once`, `test_group_chat_requires_user_allowlist` | 응답 0, 감사 행 1(`DENIED`), 600초 안의 재시도는 행을 늘리지 않는다 / 4.5.3절 2번 셋째 행 |
| `test_old_message_not_executed`, `test_other_bot_and_plain_text_ignored`, `test_unknown_command_hint` | `too_old` 응답, 명령 없음 / 4.6절 해석 |
| `test_read_commands_reply_without_command_row`, `test_status_without_calendar`, `test_failed_query_is_answered` | `/status`·`/positions`·`/orders` → `kind="reply"` 초안, `commands` 0행 / `calendar.phase`가 `CalendarMissing` → `장: 캘린더 없음`으로 답한다 / 저장소가 예외를 내면 `failed` 문구 |
| `test_grammar_table`, `test_bad_args_usage` | 4.6절의 변경 명령마다 대기 payload와 버튼 2개짜리 프롬프트 / `/flatten 12`, `/resume`, `/resume 틀린이름`, `/cancel_all x`, `/block` |
| `test_confirm_ok_inserts_one_command` | `source`, `actor`, `idempotency_key == ids.telegram_idempotency_key(콜백 update_id)`, 접수 `EDIT` 초안, 훅 1회(커밋 뒤). `answers`가 쓰기보다 먼저 |
| `test_confirm_by_other_user`, `test_confirm_no`, `test_confirm_after_ttl` (M), `test_confirm_forgotten_after_restart` | 4.7절 표의 행마다. 명령 0행 |
| `test_resume_captures_expect_version` | payload의 버전은 요청 시점 값 |
| `test_approval_callback_inserts_decide`, `test_approval_stale_nonce_no_command`, `test_approval_already_closed_no_command`, `test_garbage_callback_answered_only` | `ApprovalDecide(approval_no, nonce, verdict)` / F34 / F33 / 응답만 |
| `test_result_edits_prompt`, `test_failed_approval_result_is_new_message`, `test_result_not_duplicated_by_sweep` | `DirectBus`로 `command.finished` → `cmdres:{id}` `EDIT`(`edit_of_id` = 프롬프트 행) / 4.5.6절 4번 / 같은 키 |
| `test_poll_backoff_doubles_to_30` (V), `test_handler_error_does_not_stop_loop` | 대기 1, 2, 4, 8, 16, 30, 30초, 성공 뒤 1초 / 예외 뒤 다음 업데이트 처리 |
| `test_stop_leaves_rest_unprocessed`, `test_parks_when_disabled` | `stop()` 뒤 남은 업데이트는 처리도 offset 전진도 없다 / `api=None` 또는 명령 꺼짐 → 폴링 0회 |

testkit에서 필요한 것: `RecordingNotifier`, `DirectBus`, `PortSpy`, `SpyDatabase`, `FakeWallClock`, `SeqIdFactory`, `virtual`, 픽스처 `open_db`·`make_settings`·`log_records`, 빌더 `an_event_record`, `an_approval`, `an_intent`, `a_command_record`, `a_position`, `a_plan`, `an_order`, `a_quote`, `a_trading_state`.

## 5. W3-16 — 리포팅 A (집계, 라벨, 리포트, 보정)

### 5.1 `reporting/report.py`

#### 5.1.1 공개 이름

```python
class ExporterLike(Protocol):            # reporting.export.Exporter가 구조적으로 만족한다(W3-17)
    async def export(self, date_from: date, date_to: date, actor: str) -> tuple[Artifact, ...]: ...

@dataclass(frozen=True, slots=True)
class ReportingDeps:
    settings: Callable[[], CommonSettings]    # profile, kiwoom_env, ledger_path만 읽는다
    clock: Clock
    db: DatabasePort
    events: EventPublisher
    calendar: MarketCalendarPort
    costs: CostPort
    orders: OrderRepo; intents: IntentRepo; positions: PositionRepo; account: AccountRepo
    runs: AgentRunRepo; llm_calls: LlmCallRepo; reference: ReferenceRepo
    marketdata: MarketDataRepo; reports: ReportRepo; ops: OpsRepo; event_repo: EventRepo

class ReportingService:                   # ReportingPort 구현
    def __init__(self, deps: ReportingDeps, *, exporter: ExporterLike,
                 ledger_check: Callable[[Path, date], Awaitable[tuple[str, ...]]]) -> None: ...
    async def summarize_day(self, trade_date: date) -> DailySummary: ...
    async def build_daily(self, trade_date: date) -> DailyReport: ...
    async def label_outcomes(self, trade_date: date,
                             horizons: Collection[OutcomeHorizon] | None = None) -> int: ...
    async def calibrate_costs(self, trade_date: date) -> int: ...
    async def check_invariants(self, trade_date: date) -> tuple[str, ...]: ...
    async def export(self, date_from: date, date_to: date, actor: str) -> tuple[Artifact, ...]: ...
```

생성자는 I/O를 하지 않는다. trader 안(`build_trader_app`)과 trader가 멈춘 CLI(`OfflineTools`)에서 같은 방식으로 만든다. `build_daily`·`export`는 인스턴스의 `asyncio.Lock` 하나로 차례를 세운다(작업과 `report.export` 명령이 겹칠 수 있다. 락은 두 공개 메서드가 잡고 내부의 `_build`는 잡지 않는다). 쓰는 표는 `daily_summaries`, `daily_reports`, `decision_outcomes`, `fee_schedules`(`calibrated` 행), `artifacts`, `events`뿐이다. 긴 읽기 묶음 사이에는 `await asyncio.sleep(0)`으로 양보한다.

#### 5.1.2 메서드별 절차

| 메서드 | 절차 | 멱등성 |
|---|---|---|
| `summarize_day(d)` | 5.2절의 입력을 읽어 `metrics.summarize` → 한 트랜잭션으로 `account.upsert_daily_summary(tx, row)` → 그 행을 돌려준다 | 같은 원장이면 같은 행 |
| `build_daily(d)` | 5.1.3절 | 다시 만들면 행을 덮어쓴다. 이벤트는 첫 발행 때만 |
| `label_outcomes(d, hs)` | `outcomes.label_outcomes(deps, d, hs or 전체 다섯)` | `add_outcome`이 거짓인 것은 세지 않는다 |
| `calibrate_costs(d)` | `result = await calibration.analyze(deps, d)` → 한 트랜잭션으로 `result.proposed`마다 `reference.add_fee_row(tx, row)` → 참의 수 | 같은 `(env, instrument_class, side, effective_from, source)`는 한 번 |
| `check_invariants(d)` | `return await self._ledger_check(settings().ledger_path, d)` — 조립 루트가 `reporting.invariants.check_ledger_async`를 넘긴다(불변식마다 루프에 양보한다, 6.1.1절). 예외는 올린다(작업 단계가 실패로 기록한다) | 읽기 전용 |
| `export(a, b, actor)` | `a > b`면 `ValueError`. `a..b`의 날짜마다 `reports.get(day)`가 없고 그날 원장 활동(`runs.day_runs`, `orders.day_orders`, `account.first_equity` 가운데 하나라도)이 있으면 `_build(day, publish=False)` → `return await self._exporter.export(a, b, actor)` | 파일·`artifacts` 행을 덮어쓴다 |

#### 5.1.3 `build_daily(d)` = `_build(d, publish=True)`

1. `await self.label_outcomes(d, (MIN_15, MIN_60, CLOSE))` — `close` 작업 때 일봉이 아직 없어 못 붙인 라벨의 두 번째 기회(멱등).
2. `summary = await self.summarize_day(d)` — 마감 뒤 들어온 보정 체결을 반영하려고 항상 다시 계산한다.
3. 읽기: 5.4.2절 표의 원천. `analysis = await calibration.analyze(deps, d)`(쓰지 않는다), `selection = await outcomes.selection_value(deps, d)`.
4. 블록 7개를 `ReportBlockKind` 선언 순서(`SUMMARY, TRADES, DECISIONS, RISK, COSTS, INCIDENTS, NOTES`)로 만든다.
5. `existed = (await reports.get(d)) is not None`.
6. 한 트랜잭션: `reports.upsert(tx, DailyReport(trade_date=d, blocks=blocks, generated_at=tx.now))`. `publish and not existed`면 `events.append(tx, NewEvent(payload=DailyPublished(trade_date=d), summary_ko=요약, trade_date=d))` — 이 이벤트가 Telegram 마감 요약이 된다(4.3절).
7. 리포트를 돌려준다.

`summary_ko`(200자 이하): `수익률 {ret_pct} · 실현 {realized_pnl_krw}원 · 평가자산 {end_equity_krw}원 · 진입 {n_entries}건 · 청산 {n_exits}건 · 왕복 {n_round_trips}건({n_wins}승 {n_losses}패) · 비용 {fees_krw + taxes_krw}원`. `ret_pct = money.pct_change(end_equity_krw, start_equity_krw)`(시작 자산이 0이면 `—`).

### 5.2 `reporting/metrics.py` — 일일 집계식

순수 함수 모듈이다. `ReportingService`가 입력을 읽어 넘긴다.

```python
@dataclass(frozen=True, slots=True)
class DayInputs:
    trade_date: date
    orders: tuple[Order, ...]                 # orders.day_orders(d)
    fills: tuple[Fill, ...]                   # orders.day_fills(d)
    intents: Mapping[str, OrderIntent]        # 위 주문들의 intent_id → 의도
    positions: Mapping[str, Position]         # positions.all()을 symbol로
    equity: tuple[EquityPoint, ...]           # 그날의 점, 시각순
    first_equity: EquityPoint | None          # account.first_equity(d)
    prev_summary: DailySummary | None         # 직전 개장일(calendar.prev_open_day)의 집계. CalendarMissing이면 None
    runs: tuple[AgentRun, ...]                # runs.day_runs(d)
    llm_usage: tuple[LlmUsage, ...]           # llm_calls.usage(d, d)
    llm_cost_usd_micros: int                  # llm_calls.spend_usd_micros(d)

@dataclass(frozen=True, slots=True)
class RoundTrip:
    symbol: str; position_id: str | None; exit_qty: int; realized_pnl_krw: int; closed: bool

def summarize(inputs: DayInputs) -> DailySummary: ...
def round_trips(inputs: DayInputs) -> tuple[RoundTrip, ...]: ...
def max_drawdown_pct(points: Sequence[EquityPoint]) -> Decimal | None: ...
```

그날의 자산 점: `account.equity_points(since=kst_instant(d, 00:00), until=kst_instant(d + 1일, 00:00))` 가운데 `trade_date == d`인 것.

| `DailySummary` 필드 | 식 |
|---|---|
| `start_equity_krw` | `first_equity.equity_krw` → 없으면 `prev_summary.end_equity_krw` → 없으면 0 |
| `end_equity_krw` | 그날 마지막 점의 `equity_krw` → 없으면 `start_equity_krw` |
| `realized_pnl_krw` | `Σ fill.realized_pnl_krw`(`None`은 0. `EXEC`·`ADJ` 모두) |
| `unrealized_pnl_krw` | 마지막 점의 `unrealized_krw` → 없으면 0 |
| `fees_krw` / `taxes_krw` / `turnover_krw` | `Σ order.fee_krw` / `Σ order.tax_krw` / `Σ order.filled_amount_krw`(그날 주문) |
| `n_entries` / `n_exits` | `filled_qty > 0`인 주문 가운데 `purpose == ENTRY` / 그 밖의 `purpose`의 수 |
| `n_round_trips` | `round_trips()` 가운데 `closed`인 것의 수 |
| `n_wins` / `n_losses` | `closed`이고 `realized_pnl_krw > 0` / `< 0`인 것의 수(0은 어느 쪽도 아니다) |
| `max_drawdown_pct` | `max_drawdown_pct(equity)` |
| `llm_cost_usd_micros` / `n_llm_calls` | 입력값 / `Σ usage.n_calls` |
| `n_cycles` | `kind == RunKind.CYCLE`이고 `status != SKIPPED`인 실행 수 |

- `round_trips`: 그날의 **매도 주문 체결**을 `(symbol, intents[order.intent_id].position_id)`로 묶는다. 묶음마다 `exit_qty = Σ qty`, `realized_pnl_krw = Σ realized_pnl_krw`, `closed = positions[symbol]`이 없거나 `qty == 0`이거나 `position_id`가 다름. 며칠 보유한 포지션은 닫힌 날의 왕복으로 센다(`testkit`의 S01 판정 "같은 날 매수·매도 체결이 있고 수량 0"보다 넓다).
- `max_drawdown_pct`: 시각순으로 지나가며 `peak = max(peak, equity_krw)`, `dd = (peak − equity_krw) / peak × 100`의 최댓값을 `money.quantize_pct`로. 점이 2개 미만이거나 `peak <= 0`이면 `None`. 양수(크기)로 적는다.

### 5.3 `reporting/outcomes.py` — 결과 라벨과 선택 가치

정의는 `agent.md` 10절이다. 여기는 구현 절차만 정한다.

```python
@dataclass(frozen=True, slots=True)
class SelectionRow:
    horizon: OutcomeHorizon; n_selected: int; mean_selected_net_pct: Decimal | None
    n_baseline: int; mean_baseline_pct: Decimal | None; value_pct: Decimal | None; insufficient: bool

async def label_outcomes(deps: ReportingDeps, trade_date: date, horizons: Collection[OutcomeHorizon]) -> int: ...
async def price_at(deps: ReportingDeps, symbol: str, decided_at: datetime, trade_date: date,
                   horizon: OutcomeHorizon, cache: dict[tuple[str, str], int | None]) -> int | None: ...
async def selection_value(deps: ReportingDeps, trade_date: date) -> tuple[SelectionRow, ...]: ...
```

`label_outcomes`:

1. `decisions = await runs.day_decisions(trade_date)`. 대상 항목은 `ref_price`가 있는 모든 `DecisionItem`.
2. 구간 `h`마다 `todo = {i.item_id for i in await runs.unlabelled_items(h, since=trade_date)}`(질의 한 번). 대상이면서 `todo`에 있는 항목만 본다.
3. `price = await price_at(deps, item.symbol, record.created_at, trade_date, h, cache)`. `None`이면 건너뛴다(다음 호출이 다시 시도한다).
4. `ret = money.pct_change(price, item.ref_price)`(방향을 뒤집지 않는다). `net = money.quantize_pct(ret − cost)`. `cost`는 그 판단의 스냅샷(`runs.snapshot(record.snapshot_id)`, 판단당 한 번 읽는다)에서 같은 종목 후보 행의 `features.cost_pct` → 없으면 `context.cost.typical_round_trip_pct` → 없으면 0.
5. 판단 하나의 라벨을 한 트랜잭션으로: `runs.add_outcome(tx, OutcomeLabel(item_id=..., horizon=h, ref_price=item.ref_price, price=price, ret_pct=ret, net_ret_pct=net, labelled_at=tx.now))`. 참의 수를 더한다. 판단마다 `await asyncio.sleep(0)`.

`price_at`(캐시 키 `(symbol, 구간별 기준 시각의 문자열)`):

| 구간 | 가격 | `None`인 경우 |
|---|---|---|
| `MIN_15`, `MIN_60` | `t = decided_at + 15분 또는 60분`. `m = t`를 분 단위로 내림. `marketdata.bars_between(symbol, BarInterval.MIN_1, since=m, until=m + 60초, limit=1)`의 `complete`인 봉의 `close` | `t`가 `calendar.session(trade_date).cont_end`를 넘음(영구히 라벨 없음), 세션이 없음, 봉이 없거나 미완성 |
| `CLOSE` | 그날 일봉: `bars_between(symbol, BarInterval.DAY_1, since=kst_instant(trade_date, 00:00), until=+1일, limit=1)`의 `complete`인 봉의 `close` | 봉 없음 |
| `DAY_1`, `DAY_3` | `d2 = calendar.add_open_days(trade_date, 1 또는 3)`의 일봉 `close`(위와 같은 질의) | 그날이 아직 오지 않았거나 봉 없음, `CalendarMissing` |

`selection_value`(구간마다 한 행): 선택 = 그날 항목 가운데 `kind == ENTRY`, `action == ENTER`, `result in (ACCEPTED, CLAMPED)`이고 그 구간 라벨이 있는 것 → `mean(net_ret_pct)`. 기준 = 선택 항목이 하나라도 있는 판단마다 그 스냅샷의 `context.candidates` 전부에 대해 `money.pct_change(price_at(row.symbol, record.created_at, trade_date, h), row.last_price)`(가격이 없는 후보는 뺀다) → 평균. `value_pct = mean_selected − mean_baseline`(둘 중 하나가 비면 `None`). `insufficient = n_selected < SELECTION_MIN_SAMPLES`.

### 5.4 리포트 블록

#### 5.4.1 블록 골격 (`ReportBlock.data`)

화면(`frontend.md` 6.7절 `ReportBlockView`, 가정 A-NR-1)과 Markdown 내보내기(6.2.4절)는 `kind`를 보지 않고 **값의 모양만으로** 그린다. 그래서 `data`의 값은 아래 세 모양뿐이고 키 순서가 그리는 순서다(스칼라 → 표 → `notes`). 키의 이름은 화면이 `frontend.md` 8.2절의 `REPORT_KEY_LABEL`로 바꿔 보이고(사전에 없는 키는 그대로), Markdown은 키를 그대로 쓴다. 그래서 같은 이름의 키는 어느 블록에서나 같은 뜻이어야 한다.

| 값의 모양 | 뜻 | 규칙 |
|---|---|---|
| 스칼라(정수·문자열·불리언·`null`) | 지표 한 줄 | 단위는 키 접미사로 드러낸다: `_krw` 원(정수), `_pct` 백분율 문자열(`"1.2300"`), `_at` 시각(`timeutil.utc_text`의 27자 문자열), `_usd_micros` 정수, `_ko` 글. `n_`으로 시작하면 건수. 실수(float)는 쓰지 않는다(요율은 문자열) |
| 평평한 객체의 배열 | 표 | 모든 행이 같은 키를 같은 순서로 가진다(열 = 첫 행의 키, 없는 값은 `null`). 셀도 같은 접미사 규칙. `REPORT_TABLE_MAX_ROWS`행까지 싣고, 잘랐으면 `notes`에 `"{표 키}: 전체 {n}행 가운데 {m}행만 실었습니다"`를 더한다. 행이 없으면 `[]` |
| 문자열의 배열 | 메모 | 키는 `notes` 하나이고 블록의 마지막 키다(빈 배열 허용) |

```json
{"realized_pnl_krw": 12300, "return_pct": "0.1230", "n_entries": 2,
 "orders": [{"order_id": 41, "created_at": "2026-12-23T00:20:03.000000Z", "symbol": "990001", "side": "BUY", "qty": 10}],
 "notes": ["15m: 표본 부족(3건)"]}
```

#### 5.4.2 블록별 내용

| `kind` / `title_ko` | 스칼라 키(이 순서) | 표(키: 열) | 원천 |
|---|---|---|---|
| `SUMMARY` / 요약 | `start_equity_krw`, `end_equity_krw`, `return_pct`, `realized_pnl_krw`, `unrealized_pnl_krw`, `fees_krw`, `taxes_krw`, `turnover_krw`, `n_entries`, `n_exits`, `n_round_trips`, `n_wins`, `n_losses`, `win_rate_pct`(`n_wins / (n_wins + n_losses) × 100`, 분모 0이면 `null`), `max_drawdown_pct`, `n_cycles`, `n_llm_calls`, `llm_cost_usd_micros` | `equity_curve`: `point_at`, `equity_krw`, `cash_krw`, `exposure_krw`(점이 200개를 넘으면 균등 간격 199점 + 마지막 점) | `DailySummary`, 그날의 자산 점 |
| `TRADES` / 거래 | `n_orders`, `n_filled_orders`, `n_fills` | `orders`: `order_id`, `created_at`, `symbol`, `name`, `side`, `purpose`, `order_type`, `qty`, `limit_price`, `filled_qty`, `avg_fill_price`, `state`, `state_reason`, `fee_krw`, `tax_krw` · `round_trips`: `symbol`, `name`, `position_id`, `exit_qty`, `realized_pnl_krw`, `closed` · `open_positions`: `symbol`, `name`, `qty`, `avg_cost`, `stop_price`, `tp_price`, `opened_at` | `day_orders`, `day_fills`, `metrics.round_trips`, `positions.open_positions` + `live_plans` |
| `DECISIONS` / 판단 | `n_runs`, `n_acted`, `n_no_action`, `n_llm_hold`, `n_skipped`, `n_stale`, `n_error`(`AgentRun.outcome`별), `n_fallback`(`status == HOLD_FALLBACK`인 판단) | `items`(`result != IMPLICIT`): `decided_at`, `slot`, `symbol`, `name`, `action`, `result`, `conviction`, `reject_reason`, `intent_id`, `text_ko`(200자) · `selection_value`: `horizon`, `n_selected`, `mean_selected_net_pct`, `n_baseline`, `mean_baseline_pct`, `value_pct`, `note_ko`(`표본 부족` 또는 `null`) · `skips`: `skip_reason`, `n_runs` | `runs.day_runs`, `runs.day_decisions`, `outcomes.selection_value` |
| `RISK` / 리스크 | `n_intents`, `n_gate_approved`, `n_gate_reduced`, `n_gate_rejected`(의도의 마지막 `GATE` 판정별), `n_presubmit_rejected`(`PRESUBMIT`의 `REJECT`가 있는 의도), `n_approvals_requested`, `n_approvals_approved`, `n_approvals_denied`, `n_approvals_expired`, `n_protective_exits` | `rejections`: `stage`, `reason_code`, `n_verdicts` · `state_changes`: `changed_at`, `from_state`, `to_state`, `reasons_ko`(라벨 없이 값을 쉼표로 이은 글), `actor` · `blocks`: `symbol`, `reason`, `scope`, `created_at` | `intents.page(IntentFilter(trade_date=d))`를 끝까지 + 의도마다 `intents.verdicts`, 2.5절로 읽은 `approval.*`·`trading.state_changed`·`risk.protective_exit`, `account.active_blocks()` |
| `COSTS` / 비용 | `fees_krw`, `taxes_krw`, `cost_of_turnover_pct`(`(fees + taxes) / turnover × 100`), `llm_cost_usd_micros`, `n_llm_calls` | `fee_check`: `instrument_class`, `side`, `n_orders`, `amount_krw`, `fee_krw`, `effective_rate`, `schedule_rate`, `schedule_source`, `matches`, `proposed_rate` · `tax_check`: `market`, `instrument_class`, `n_orders`, `amount_krw`, `tax_krw`, `effective_rate`, `schedule_rate`, `matches` · `llm_usage`: `provider`, `model`, `n_calls`, `n_failed`, `input_tokens`, `output_tokens`, `cost_usd_micros` | `calibration.analyze`, `llm_calls.usage(d, d)` |
| `INCIDENTS` / 사건 | `n_warnings`, `n_errors`(심각도 `error` 이상), `n_unknown_orders`(`order.unknown` 수), `n_reconciles`, `n_cycles_reconciled`, `n_reconcile_healed`, `n_reconcile_blocking`, `n_reconcile_failed`, `n_blocking_diffs`(지금 열린 `BLOCKING` 차이), `n_job_errors`, `n_notifications_dropped`(`notify.dropped`의 `count` 합) | `events`(심각도 `warning` 이상): `event_at`, `severity`, `type`, `symbol`, `summary_ko` · `jobs`(`status in (error, missed, interrupted)`): `job_id`, `status`, `started_at`, `duration_ms`, `error_type` · `diffs`: `created_at`, `code`, `severity`, `symbol`, `action`, `resolved_at` · `adjustments`: `created_at`, `kind`, `symbol`, `delta_qty`, `delta_krw`, `reason` | 2.5절(`EventFilter(min_severity=Severity.WARNING)`, `_day_reconciles`, `_day_diffs`), `ops.job_runs(d)`, `runs.day_runs(d)`, `account.open_diffs()`, `account.adjustments(since, until)` |
| `NOTES` / 메모 | — | — | `notes`만: 프로필·거래일·생성 시각 한 줄, 선택 가치의 표본 부족 구간, `analysis.notes`(보정 제안·실패·세금 불일치), 라벨을 못 붙인 항목 수, 2.5절의 `capped` 안내 |

표의 `name`은 `reference.instrument(symbol)`의 이름이다(빌드 한 번 동안 캐시, 없으면 `null`). enum 값은 값 문자열 그대로 싣는다.

`INCIDENTS`의 대사 지표는 "사이클마다 보유와 현금을 맞췄고 무엇을 고쳤는가"를 설계서와 발표에서 보이려는 것이다. `n_reconciles`는 그날 끝난 대사 실행(`outcome`이 있다)의 수, `n_reconcile_healed`·`n_reconcile_blocking`·`n_reconcile_failed`는 그 가운데 `HEALED`·`BLOCKING`·`FAILED`의 수다. `n_cycles_reconciled`는 `n_cycles`가 세는 실행(5.2절) 가운데 자기 `started_at`~`finished_at` 안에 끝난 `scope == FULL`, `outcome != FAILED` 대사가 있는 실행의 수다. 정상인 날은 `SUMMARY`의 `n_cycles`와 같고, 적으면 이 블록의 `notes`에 `대사 없이 돈 사이클 {n}건`을 적는다. `diffs`는 그날 생긴 차이와 그 전에 생겨 지금도 열린 차이 가운데 `action`이 있는 것이다(첫 관측만 된 확인 대기 행은 빼고, 스스로 고쳐 곧바로 닫힌 것은 넣는다). `adjustments`는 그 KST 날짜에 대사가 원장을 고친 기록이다.

### 5.5 `reporting/calibration.py` — 수수료 보정

아키텍처 10.1절 비용 모델의 "첫 체결들에서 실제 수수료·세금을 측정해 `fee_schedules`에 `calibrated` 행을 추가한다"의 구현이다. 수수료만 쓴다. 세금은 측정해 리포트에만 적는다(`ReferenceRepo`에 세율 쓰기가 없다 — 세율은 운영자가 정한다).

```python
@dataclass(frozen=True, slots=True)
class FeeObservation:
    order_id: int
    pieces: tuple[int, ...]     # 체결 건별 금액(원). 합 = 주문의 filled_amount_krw
    fee_krw: int                # 브로커가 준 주문 누계

@dataclass(frozen=True, slots=True)
class FeeCheck:      # COSTS 블록의 fee_check 한 줄
    instrument_class: InstrumentClass; side: Side; n_orders: int; amount_krw: int; fee_krw: int
    effective_rate: Decimal; schedule: FeeRate | None; matches: bool; proposed_rate: Decimal | None

@dataclass(frozen=True, slots=True)
class TaxCheck:
    market: Market; instrument_class: InstrumentClass; n_orders: int; amount_krw: int; tax_krw: int
    effective_rate: Decimal; schedule_rate: Decimal | None; matches: bool

@dataclass(frozen=True, slots=True)
class CalibrationAnalysis:
    fee_checks: tuple[FeeCheck, ...]; tax_checks: tuple[TaxCheck, ...]
    proposed: tuple[FeeRate, ...]; notes: tuple[str, ...]

async def analyze(deps: ReportingDeps, trade_date: date) -> CalibrationAnalysis: ...   # 읽기 전용
def reproduces(rate: Decimal, obs: FeeObservation, active: FeeRate) -> bool: ...       # 순수
def infer_rate(observations: Sequence[FeeObservation], active: FeeRate) -> Decimal | None: ...  # 순수
```

`reproduces`: `sum(money.charge_krw(p, rate, rounding=active.rounding, round_unit=active.round_unit, min_charge_krw=active.min_fee_krw) for p in obs.pieces) == obs.fee_krw`. 비용 추정(`marketdata.md` 3.4절 `estimate_fill_costs`)과 시뮬레이터(`simulator.md` 7.6절)가 모두 **체결 건별**로 절사하므로 관측도 건별 조각으로 재현한다. `effective_rate = Σ fee / Σ amount`(표시용, `quantize_pct(x, 6)` 자릿수의 `Decimal`).

`analyze`:

1. 관측: `orders.day_orders(d)` 가운데 `fee_tax_source == FeeTaxSource.BROKER`, `filled_qty > 0`, `filled_amount_krw > 0`인 주문(`ESTIMATED`·`MISSING`은 관측이 아니다). `pieces` = `orders.day_fills(d)`에서 그 주문의 `EXEC` 체결 `amount_krw`들 — 그 합이 `order.filled_amount_krw`와 다르면(금액 보정이 있었다) `(order.filled_amount_krw,)`.
2. 주문마다 `inst = await reference.instrument(symbol)`(없으면 그 주문을 빼고 `notes`). `(inst.instrument_class, order.side)`로 묶는다. 묶음의 관측이 `CALIBRATION_MIN_OBS` 미만이면 건너뛴다.
3. 묶음마다 `rates = await costs.rates(inst.market, inst.instrument_class, d)`; `active = rates.buy_fee`(매수) 또는 `rates.sell_fee`(매도). `rates`가 `None`이면 `notes`에 적고 건너뛴다.
4. **일치 검사**: 모든 관측이 `reproduces(active.rate, obs, active)`면 `matches=True`, 제안 없음.
5. 아니면 `rate = infer_rate(observations, active)`. 있으면 제안 행: `FeeRate(env=settings().kiwoom_env, instrument_class=..., side=<그 방향>, rate=rate, rounding=active.rounding, round_unit=active.round_unit, min_fee_krw=active.min_fee_krw, effective_from=trade_date, effective_to=None, source=RateSource.CALIBRATED, confidence=RateConfidence.MEASURED)`. 없으면 `notes`에 `수수료 보정 실패: {instrument_class} {side} — 관측 {n}건을 모두 재현하는 요율이 없습니다`.
6. 세금: 매도 관측을 `(inst.market, inst.instrument_class)`로 묶어(세율은 시장마다 다를 수 있다) `effective_rate = Σ tax / Σ amount`, `sell_tax = (await costs.rates(market, instrument_class, d)).sell_tax`, `schedule_rate = sell_tax.rate`. 관측마다 `sum(money.charge_krw(p, sell_tax.rate, rounding=Rounding.FLOOR, round_unit=sell_tax.round_unit) for p in pieces) != order.tax_krw`면 `matches=False`와 `notes` 한 줄.

`infer_rate`(관측을 **전부** 재현하는 가장 단순한 요율):

1. 관측마다 가능한 구간(양 끝 제외): `n = len(pieces)`, `unit = active.round_unit`, `amount = sum(pieces)`; `lo_i = max(0, (fee − n × unit) / amount)`, `hi_i = (fee + n × unit) / amount`. 최소 수수료가 걸린 관측(`active.min_fee_krw > 0`이고 `fee == n × min_fee_krw`)은 `lo_i = 0`. 전체 구간 `(lo, hi) = (max lo_i, min hi_i)`. `lo >= hi`면 3번으로.
2. `CALIBRATION_DECIMALS`의 자릿수 `k`를 작은 것부터: 구간 안의 소수 `k`자리 값들을 **큰 값부터** 보며(자릿수당 2,000개까지) 모든 관측에 `reproduces`인 첫 값을 돌려준다. 같은 자릿수에서 여럿이 맞으면 큰 값이 이긴다(비용을 낮게 잡지 않는다).
3. 못 찾았으면 관측을 한 조각(`pieces = (amount,)` — 주문 단위로 절사하는 브로커 가설)으로 바꿔 1·2번을 한 번 더 한다. 그래도 없으면 `None`.

방향별 행을 쓰는 이유: 첫 체결은 매수뿐일 수 있고 매도 요율은 그때 알 수 없다. 시드 행은 `side = NULL`(양방향)이고, `effective_from`이 더 늦은 방향 행이 그 방향에서만 시드를 대신한다(`marketdata.md` 3.4절 `select_fee` — 가정 M-1). 같은 날 다시 돌리면 유일 키 때문에 0행이다. 뒤의 날 관측이 `calibrated` 행과 어긋나면 그날을 `effective_from`으로 하는 새 행이 생긴다. `eod_report` 작업이 이어서 `costs.reload()`를 부른다(`ops.md` 5.1절).

### 5.6 실패 처리 (W3-16)

| 실패 | 감지 | 대응 |
|---|---|---|
| 자산 점·체결이 없는 날(휴장, 미가동) | 빈 입력 | 0으로 채운 집계와 빈 표의 리포트. 예외 없음 |
| 분봉·일봉이 없음 | `price_at`이 `None` | 그 라벨만 건너뛴다. `build_daily`(C+20)와 `maintenance_daily`가 다시 시도. 리포트 `NOTES`에 건수 |
| 캘린더에 없는 날(`add_open_days`, `session`, `prev_open_day`) | `CalendarMissing` | 그 구간의 라벨을 건너뛴다. 직전 집계는 없는 것으로 본다(5.2절) |
| 요율 행이 없음 | `costs.rates`가 `None` | 보정·검사를 건너뛰고 `notes` |
| 관측이 서로 모순 | `infer_rate`가 `None` | 행을 쓰지 않는다. `notes` + `WARNING calibration_failed` |
| 블록 하나를 만드는 중의 예외 | `try`/`except`(블록 단위) | 그 블록의 `data`를 `{"notes": ["이 블록을 만들지 못했습니다: <예외 클래스>"]}`로 두고 나머지를 만든다. `ERROR report_block_failed` |
| 원장 쓰기 실패 | `LedgerUnavailableError` | 올린다 — 작업 단계 실패(`scheduler.job_finished(error)`가 알림이 된다) |
| 불변식 검사기의 예외 | `ledger_check`가 올림 | 그대로 올린다(작업 단계 실패) |

### 5.7 테스트 (W3-16)

`tests/unit/reporting/`. 원장은 `open_db` 위의 실제 저장소(W2-12~W2-15)와 빌더, `MarketCalendarPort`·`CostPort`는 `PortSpy`, 이벤트는 `RecordingEvents`, `ExporterLike`와 `ledger_check`는 지역 스텁.

| 파일 | 테스트 | 확인하는 것 |
|---|---|---|
| `test_metrics.py` | `test_summary_fields_from_orders_and_fills`, `test_start_equity_fallback_chain`, `test_empty_day_is_all_zero` | 5.2절 표의 줄마다(매수 2, 매도 1, `ADJ` 1) / 첫 점 → 전일 집계 → 0 |
| | `test_round_trip_counts_only_closed`, `test_partial_exit_is_not_round_trip`, `test_multi_day_position_counted_on_close_day` | `closed` 판정과 승패 |
| | `test_max_drawdown_running_peak`, `test_max_drawdown_none_below_two_points`, `test_n_cycles_excludes_skipped` | 100 → 120 → 90 → 110이면 `25.0000` |
| `test_outcomes.py` | `test_min15_uses_bar_containing_target_minute`, `test_no_intraday_label_beyond_cont_end` | `t0 = 10:03:20` → 10:18 봉의 종가 / 15:10 판단의 `MIN_60`은 없음 |
| | `test_close_and_day_n_use_daily_bars`, `test_net_subtracts_candidate_cost_then_typical` | `add_open_days` 인자, 일봉 종가 / 비용 원천의 우선순위 |
| | `test_missing_bar_skipped_then_labelled`, `test_second_run_adds_zero`, `test_only_requested_day_and_horizons` | 멱등·재시도 |
| | `test_selection_value_and_insufficient_flag` | 평균 차이, 19건이면 `insufficient` |
| `test_report.py` | `test_seven_blocks_in_enum_order`, `test_block_data_follows_skeleton_without_floats`, `test_tables_truncated_at_limit`, `test_day_events_ignore_trade_date_column` | 골격 검사기(테스트 안: 세 모양뿐, 행의 키가 같다)로 블록 7개 검증 / 잘림 안내 / `trade_date`가 빈 경고 이벤트도 그날 `INCIDENTS`에 있다 |
| | `test_first_build_publishes_once`, `test_rebuild_is_silent`, `test_export_builds_missing_report_without_event`, `test_summary_ko_fits_200` | `report.daily_published` 수와 `summary_ko` |
| | `test_failed_block_is_replaced_not_fatal`, `test_check_invariants_passes_ledger_path_and_date`, `test_calibrate_writes_proposed_rows_once` | 5.6절 / 위임과 반환값 |
| | `test_incidents_show_reconciles_and_what_was_healed`, `test_cycles_reconciled_needs_full_and_not_failed` | 그날의 실행 수와 결과별 수, 닫힌 `HEALED` 차이와 보정 행이 표에 있고 확인 대기 행은 없다 / `ORDERS` 범위나 `FAILED`만 있는 사이클은 세지 않고 `notes`에 적는다 |
| `test_calibration.py` | `test_schedule_reproduces_fees_no_proposal`, `test_infer_prefers_fewest_decimals_then_highest` | 시드 요율 그대로면 0행 / 금액 1,000,000·수수료 3,000(단위 10) → `0.003`, 같은 자릿수에서는 큰 값 |
| | `test_multi_fill_order_reproduced_per_fill`, `test_falls_back_to_per_order_rounding`, `test_contradicting_observations_give_none` | 조각 3개(건별 절사)의 합 / 조각 가설이 실패하면 주문 단위 / `None` |
| | `test_rows_are_per_side_and_inherit_rounding`, `test_same_day_rerun_adds_zero` | `side`, `rounding`, `round_unit`, `source=CALIBRATED`, `confidence=MEASURED`, `effective_from=d` |
| | `test_ignores_estimated_missing_and_unfilled`, `test_tax_is_checked_not_written` | 세금은 `tax_checks`와 `notes`뿐 |

testkit에서 필요한 것: `PortSpy`, `RecordingEvents`, 픽스처 `open_db`·`make_settings`·`ledger_path`, 상수 `D0`·`D_NEXT`·`SYM_A`·`SYM_ETF`, 빌더 `an_order`, `a_fill`, `an_intent`, `a_verdict`, `a_position`, `a_plan`, `an_agent_run`, `a_decision_record`, `a_decision_item`, `a_cycle_context`, `a_decision_outcome`, `a_bar`, `some_bars`, `a_session`, `an_instrument`, `a_fee_rate`, `a_tax_rate`, `an_event`, `a_job_run`, `a_symbol_block`, `a_reconcile_run`, `a_reconcile_diff`, `a_ledger_adjustment`.

## 6. W3-17 — 리포팅 B (불변식, 내보내기)

### 6.1 `reporting/invariants.py`

#### 6.1.1 공개 이름

```python
LEDGER_INVARIANTS: Final = ("I2", "I3", "I7", "I8", "I10", "I11", "I12", "I14")
MAX_VIOLATIONS_PER_INVARIANT: Final = 20

def check_ledger(ledger_path: Path, trade_date: date, *,
                 only: Collection[str] | None = None) -> tuple[str, ...]: ...
async def check_ledger_async(ledger_path: Path, trade_date: date) -> tuple[str, ...]: ...
```

- `check_ledger`는 **동기 함수**이고 원장 파일만 읽는다. 부르는 쪽은 `app/doctor.py --ledger`, `testkit/invariants.py`(`testing.md` 7.4절), 아래의 `check_ledger_async`다. `only`에 모르는 id가 있으면 `ValueError`.
- `check_ledger_async`는 이벤트 루프 안의 호출자(`close` 작업의 `ReportingService.check_invariants`)가 쓴다: `LEDGER_INVARIANTS`의 이름마다 `check_ledger(ledger_path, trade_date, only=(name,))`을 부르고 `await asyncio.sleep(0)`으로 양보한 뒤 결과를 순서대로 잇는다(아키텍처 5.7절 "블로킹 금지"의 예외가 요구하는 양보다). 스냅샷은 불변식마다 하나다 — 표끼리 대조하는 검사는 한 불변식 안에서 끝나므로 사이에 낀 쓰기가 거짓 위반을 만들지 않는다.
- 연결: `sqlite3.connect(f"file:{urllib.parse.quote(str(ledger_path))}?mode=ro", uri=True, isolation_level=None)` → `PRAGMA busy_timeout = LEDGER_BUSY_TIMEOUT_MS` → `PRAGMA query_only = ON` → `BEGIN`(호출 한 번의 검사 전부가 **한 읽기 스냅샷**을 본다 — WAL이라 trader의 쓰기를 막지 않는다) → 검사 → `ROLLBACK` → `close()`(`finally`).
- 반환: 위반 문자열의 튜플(없으면 `()`). 형식은 `"I<n> <대상>: <내용>"`, 예: `"I3 order 42: filled_qty 7 + canceled_qty 5 > qty 10"`. 불변식 하나에 `MAX_VIOLATIONS_PER_INVARIANT`건까지 적고 넘으면 `"I<n> ... and <k> more"` 한 줄을 더한다. 순서는 `LEDGER_INVARIANTS` 순서, 그 안에서는 질의 순서(결정적).
- 오류: 원장을 열 수 없으면 `core.errors.LedgerUnavailableError`. 검사 하나의 SQL이 실패하면(표가 없는 옛 원장 등) 그 불변식은 `"I<n> checker failed: <예외 클래스>"` 한 줄이 되고 나머지는 계속한다.
- SQL 안의 상태 목록은 `core.transitions`·`core.enums`의 값으로 모듈 적재 때 만든다(값은 코드 상수다). 날짜는 바인딩 변수 `:d`(`timeutil.date_text(trade_date)`), `:since`·`:until`은 그 KST 날짜의 시작·끝을 `timeutil.utc_text`로 바꾼 27자 문자열이다.

#### 6.1.2 불변식별 검사

`{LIVE}` = `transitions.LIVE_ORDER_STATES`, `{OPEN}` = `transitions.OPEN_INTENT_STATES`의 값 목록.

```sql
-- I2: 종목당 살아 있는 주문은 하나 (날짜 무관)
SELECT symbol, COUNT(*) AS n, GROUP_CONCAT(id) AS ids FROM orders
WHERE state IN ({LIVE}) GROUP BY symbol HAVING COUNT(*) > 1 ORDER BY symbol;

-- I3: 수량 보존 (그날 주문)
SELECT o.id, o.qty, o.filled_qty, o.canceled_qty,
       COALESCE((SELECT SUM(f.qty) FROM fills f WHERE f.order_id = o.id AND f.kind = 'EXEC'), 0) AS exec_qty
FROM orders o WHERE o.trade_date = :d ORDER BY o.id;
-- 위반: filled_qty + canceled_qty > qty, 또는 exec_qty <> filled_qty

-- I7: 매수 주문의 출처 (그날 매수 주문, RECOVERY 의도 제외)
SELECT o.id, o.intent_id, o.sent_at, i.requires_approval,
       (SELECT COUNT(*) FROM risk_verdicts v WHERE v.intent_id = o.intent_id AND v.stage = 'GATE'
          AND v.decision IN ('APPROVE','APPROVE_REDUCED')) AS gate_ok,
       (SELECT a.status FROM approvals a WHERE a.intent_id = o.intent_id) AS ap_status,
       (SELECT a.resolved_at FROM approvals a WHERE a.intent_id = o.intent_id) AS ap_resolved_at
FROM orders o JOIN order_intents i ON i.intent_id = o.intent_id
WHERE o.trade_date = :d AND o.side = 'BUY' AND i.source <> 'RECOVERY' ORDER BY o.id;
-- 위반: gate_ok = 0, 또는 requires_approval = 1이고 sent_at이 있는데
--       (ap_status <> 'approved' 또는 ap_resolved_at이 없거나 ap_resolved_at > sent_at)

-- I8: 수량이 있는 포지션마다 살아 있는 보호 계획 (날짜 무관)
SELECT p.symbol, p.position_id, p.qty FROM positions p
WHERE p.qty > 0 AND NOT EXISTS (SELECT 1 FROM position_plans pl
      WHERE pl.position_id = p.position_id AND pl.state IN ('ACTIVE','EXITING')) ORDER BY p.symbol;

-- I10: 하루 끝에 열린 것이 없다 (그날까지)
SELECT 'run' AS what, run_id AS id, status AS st FROM agent_runs
 WHERE trade_date <= :d AND status IN ('RUNNING','WAITING_APPROVAL')
UNION ALL SELECT 'intent', intent_id, state FROM order_intents
 WHERE trade_date <= :d AND state IN ({OPEN})
UNION ALL SELECT 'approval', a.approval_id, a.status FROM approvals a
 JOIN order_intents i ON i.intent_id = a.intent_id WHERE i.trade_date <= :d AND a.status = 'pending'
ORDER BY 1, 2;

-- I11: 에이전트 의도의 사슬 (그날의 AGENT 의도)
SELECT i.intent_id, i.state, i.result,
       di.item_id IS NOT NULL                                   AS has_item,
       COALESCE(di.intent_id = i.intent_id, 0)                  AS item_links_back,
       COALESCE(d.run_id = i.run_id, 0)                         AS has_decision,
       cs.snapshot_id IS NOT NULL                               AS has_snapshot,
       COALESCE(d.model_name LIKE 'rules:%', 0)
         OR EXISTS (SELECT 1 FROM llm_calls c WHERE c.run_id = d.run_id) AS has_call,
       EXISTS (SELECT 1 FROM risk_verdicts v WHERE v.intent_id = i.intent_id AND v.stage = 'GATE') AS has_verdict,
       (SELECT COUNT(*) FROM orders o WHERE o.intent_id = i.intent_id) AS n_orders,
       (SELECT COALESCE(SUM(f.qty), 0) FROM fills f JOIN orders o ON o.id = f.order_id
         WHERE o.intent_id = i.intent_id AND f.kind = 'EXEC')   AS exec_qty
FROM order_intents i
LEFT JOIN decision_items di ON di.item_id = i.decision_item_id
LEFT JOIN decisions d ON d.decision_id = di.decision_id
LEFT JOIN context_snapshots cs ON cs.snapshot_id = d.snapshot_id
WHERE i.source = 'AGENT' AND i.trade_date = :d ORDER BY i.intent_id;
-- 위반: 다섯 고리(has_item, item_links_back, has_decision, has_snapshot, has_call)와 has_verdict 가운데 거짓,
--       state = 'SUBMITTING' 또는 result IN ('FILLED','PARTIALLY_FILLED','UNFILLED','BROKER_REJECTED')인데 n_orders = 0,
--       result IN ('FILLED','PARTIALLY_FILLED')인데 exec_qty = 0

-- I12a: 이벤트 순서 (그날)
SELECT id, ts, prev_ts FROM (SELECT id, ts, LAG(ts) OVER (ORDER BY id) AS prev_ts
  FROM events WHERE ts >= :since AND ts < :until) WHERE prev_ts > ts ORDER BY id;

-- I12b: 이벤트만 재생한 주문 상태 = 주문 표 (그날 주문)
WITH last AS (SELECT CAST(json_extract(payload_json, '$.order_id') AS INTEGER) AS order_id, MAX(id) AS event_id
  FROM events WHERE type IN ('order.created','order.updated','order.unknown','order.resolved') AND ts >= :since
  GROUP BY 1)
SELECT o.id, o.state, e.type, json_extract(e.payload_json, '$.state') AS ev_state
FROM orders o LEFT JOIN last l ON l.order_id = o.id LEFT JOIN events e ON e.id = l.event_id
WHERE o.trade_date = :d ORDER BY o.id;
-- 재생 상태: order.created → 'PENDING_SUBMIT', order.unknown → 'UNKNOWN', 나머지 둘 → ev_state. 위반: 이벤트 없음, 또는 재생 상태 <> o.state

-- I12c: 같은 방식으로 의도 (intent.created, intent.updated의 $.intent_id, $.state, $.result)
--       위반: 이벤트 없음, 재생 state <> order_intents.state, intent.updated인데 재생 result가 표와 다름

-- I14a: 종결된 의도의 예약은 0 (날짜 무관)
SELECT intent_id, state, reserved_cash_krw, reserved_qty FROM order_intents
WHERE state NOT IN ({OPEN}) AND (reserved_cash_krw <> 0 OR reserved_qty <> 0) ORDER BY intent_id;

-- I14b: 주문 가능 현금이 음수였던 적이 없다 (그날 스냅샷)
SELECT id, broker_as_of, orderable_cash_only_krw FROM account_snapshots
WHERE trade_date = :d AND orderable_cash_only_krw < 0 ORDER BY id;
```

해석의 근거: I2와 I14a는 DDL의 부분 유일 인덱스·`CHECK`가 이미 막는 것을 한 번 더 확인하는 방어 검사다(옛 원장·수동 수정 대비). I7의 "승인이 필요하면 전송 전에 승인"은 `approvals.resolved_at <= orders.sent_at`으로 판정한다. I11의 "규칙 표식"은 `decisions.model_name`이 `rules:`로 시작하는 것이다(`agent.md` 3.4절). I12b·c는 상태만 비교한다(체결 수량은 I3이 본다). I14b의 "가용 현금"은 계산식이 0 미만을 0으로 자르므로(`execution.md` 3.2절) 원장에서는 브로커가 준 주문 가능 현금으로 본다. I10은 하루 끝의 성질이다 — `close` 작업은 마감 정리 단계 뒤에 이 검사를 부르고(가정 O-6), 장중에 `doctor --ledger`를 돌리면 열린 실행·의도가 위반으로 나오는 것이 정상이다(`only`로 뺄 수 있다).

### 6.2 `reporting/export.py`

#### 6.2.1 공개 이름

```python
class Exporter:                      # 5.1.1절 ExporterLike를 구조적으로 만족한다
    def __init__(self, *, settings: Callable[[], CommonSettings], clock: Clock, db: DatabasePort,
                 events: EventPublisher, ops: OpsRepo, reports: ReportRepo, orders: OrderRepo,
                 intents: IntentRepo, runs: AgentRunRepo, account: AccountRepo,
                 llm_calls: LlmCallRepo, event_repo: EventRepo, reference: ReferenceRepo) -> None: ...
    async def export(self, date_from: date, date_to: date, actor: str) -> tuple[Artifact, ...]: ...

def render_report_markdown(report: DailyReport, *, title: str) -> str: ...   # 순수(블록 골격만 본다)
def csv_bytes(header: Sequence[str], rows: Iterable[Sequence[object]]) -> bytes: ...  # 순수
```

#### 6.2.2 묶음 배치

거래일마다 디렉터리 하나: `settings().reports_dir / timeutil.date_text(d)` (= `<data_dir>/<profile>/reports/<trade_date>/`, 아키텍처 9.1절). `artifacts.rel_path`는 `settings().data_dir` 기준 상대 경로(POSIX 구분자)다.

| 파일 | `ArtifactKind` | 내용 |
|---|---|---|
| `report.md` | `DAILY_REPORT_MD` | 일일 리포트. 블록을 6.2.4절 규칙으로 그린 것 |
| `rationale.md` | `EXPORT_MD` | 판단 근거 모음(6.2.4절) — 설계서·발표에 그대로 옮겨 쓰는 파일 |
| `summary.csv` | `EXPORT_CSV` | 그날의 `DailySummary` 한 행 |
| `orders.csv`, `fills.csv`, `intents.csv`, `decisions.csv`, `runs.csv`, `reconciles.csv`, `equity.csv`, `events.csv`, `llm_usage.csv` | `EXPORT_CSV` | 6.2.3절 |

기간 내보내기(`date_from != date_to`)는 날짜별 묶음에 더해 `settings().reports_dir / f"{from}_{to}" / "summaries.csv"`(`account.daily_summaries(from, to)`, 날마다 한 행, `trade_date=None`인 `EXPORT_CSV`)를 만든다. 넣지 않는 것: `llm_calls`의 프롬프트·응답 원문, `broker_log`, 설정 값, 알림 본문 — 비밀이 섞일 수 있는 표는 묶음에 없다(불변식 I13이 묶음을 검사한다).

#### 6.2.3 CSV 열

형식: UTF-8(BOM 있음 — 한글 Excel), 구분자 `,`, 줄 끝 `\n`, 첫 줄은 열 이름, `csv.QUOTE_MINIMAL`. 시각은 KST ISO 문자열(`2026-12-23T09:03:20+09:00`, 열 이름 끝이 `_kst`), 날짜 `YYYY-MM-DD`, `Decimal`은 문자열 그대로, enum은 값, 불리언은 `0`/`1`, `None`은 빈칸. **글자 열**의 값이 `=`, `+`, `-`, `@`로 시작하면 앞에 `'`를 붙인다(스프레드시트 수식 주입 방지. 숫자 열은 그대로). 행 순서는 각 표의 첫 열 오름차순(시각이 첫 열이면 시각순).

| 파일 | 열(이 순서) | 원천 |
|---|---|---|
| `summary.csv` | `trade_date, start_equity_krw, end_equity_krw, realized_pnl_krw, unrealized_pnl_krw, fees_krw, taxes_krw, turnover_krw, n_entries, n_exits, n_round_trips, n_wins, n_losses, max_drawdown_pct, llm_cost_usd_micros, n_cycles, n_llm_calls` | `account.daily_summary(d)` |
| `orders.csv` | `order_id, trade_date, created_at_kst, symbol, name, side, purpose, order_type, qty, limit_price, state, state_reason, filled_qty, avg_fill_price, filled_amount_krw, canceled_qty, fee_krw, tax_krw, fee_tax_source, intent_id, seq, attribution, sent_at_kst, closed_at_kst` | `orders.day_orders(d)`. `avg_fill_price = money.avg_price(filled_amount_krw, filled_qty)`(체결이 없으면 빈칸) |
| `fills.csv` | `fill_id, order_id, symbol, side, kind, executed_at_kst, qty, price, amount_krw, cum_qty_after, fee_krw, tax_krw, fee_tax_source, realized_pnl_krw, source, price_estimated` | `orders.day_fills(d)`(`symbol`·`side`는 주문에서) |
| `intents.csv` | `intent_id, created_at_kst, source, purpose, symbol, side, requested_qty, qty, state, result, state_reason, requires_approval, run_id, decision_item_id, position_id, gate_decision, gate_reason_code, presubmit_decision, presubmit_reason_code, est_cost_krw, rationale_ko` | `intents.page(IntentFilter(trade_date=d))`를 끝까지 + `intents.verdicts`(단계별 마지막 판정) |
| `decisions.csv` (판단 항목마다 한 행) | `run_id, slot, decided_at_kst, decision_status, model_name, market_view, item_id, item_kind, item_slot, symbol, name, action, result, reject_reason, conviction, size_bucket, stop_loss_pct, take_profit_pct, expected_move_pct, max_hold_days, ref_price, intent_id, text_ko, invalidation_ko, ret_15m_pct, net_15m_pct, ret_60m_pct, net_60m_pct, ret_close_pct, net_close_pct, ret_1d_pct, net_1d_pct, ret_3d_pct, net_3d_pct` | `runs.day_decisions(d)` + `runs.day_runs(d)`(`slot`) + 항목마다 `runs.outcomes(item_id)` |
| `runs.csv` | `run_id, kind, slot, status, outcome, skip_reason, model_name, started_at_kst, finished_at_kst, duration_ms, n_items, n_intents, summary_ko, no_entry_reason_ko, fallback_reason` | `runs.day_runs(d)` + 그 판단(`n_intents` = `intent_id`가 있는 항목 수) |
| `reconciles.csv` | `reconcile_id, started_at_kst, finished_at_kst, scope, trigger, outcome, calls, diffs, error` | 2.5절의 `_day_reconciles`. 끝나지 않은 실행은 `finished_at_kst`와 `outcome`이 빈칸 |
| `equity.csv` | `at_kst, equity_krw, cash_krw, exposure_krw, realized_today_krw, unrealized_krw` | 그날의 자산 점(5.2절과 같은 질의) |
| `events.csv` | `event_id, ts_kst, severity, type, symbol, subject, correlation, summary_ko` | 2.5절(`EventFilter(min_severity=EXPORT_EVENT_MIN_SEVERITY)`). payload는 넣지 않는다 |
| `llm_usage.csv` | `trade_date, provider, model, n_calls, n_failed, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd_micros` | `llm_calls.usage(d, d)` |

#### 6.2.4 Markdown

`report.md` — `render_report_markdown(report, title=f"{profile} 일일 리포트 — {trade_date}")`. 화면(`frontend.md` 6.7절)과 함께 지키는 것은 **모양만 본다**는 규칙(5.4.1절)이고, 값의 표기는 아래 3번이 정한다(화면의 표기와 달라도 된다):

1. `# {title}` / `생성: {generated_at KST}`.
2. 블록마다 `## {title_ko}`, 그 다음 `data`의 키를 순서대로: 이어진 스칼라들은 `| 항목 | 값 |` 표 하나, 평평한 객체의 배열은 `### {키}` + 표(열 = 첫 행의 키. 빈 배열이면 `(없음)` 한 줄), 문자열 배열은 `- ` 목록. 그 밖의 모양은 건너뛴다(예외 없음).
3. 값은 키 접미사로 그린다: `_krw` → `1,234원`, `_pct` → 부호 붙인 `%`(소수 2자리), `_at` → KST `HH:MM:SS`(리포트의 거래일이 아니면 `MM-DD HH:MM`), `_usd_micros` → `$0.1234`, 그 밖의 정수 → 천 단위 구분, 불리언 → `예`/`아니오`, `null` → `—`. 글자 값의 `|`는 `\|`로, 줄바꿈은 공백으로 바꾼다.

`rationale.md`:

```
# {profile} 판단 근거 — {trade_date}
## {HH:MM} · {slot} · {model_name} · {outcome}
> {summary_ko}
[진입 없음: {no_entry_reason_ko}]
| 종목 | 행동 | 결과 | 확신 | 근거 | 무효 조건 | 리스크 판정 | 주문·체결 |
```

판단(`DecisionRecord`)마다 한 절, 항목(`result != IMPLICIT`)마다 한 줄: 종목 `이름(코드)`, `action`, `result`(+ `reject_reason`), `conviction`, `text_ko`, `invalidation_ko`, 리스크 판정(그 항목의 의도의 마지막 `GATE` 판정 `decision`·`reason_code`, 의도가 없으면 `—`), 주문·체결(의도의 주문마다 `state` · `filled_qty`주 @ 평균가). 판단이 없는 날은 제목과 `판단 기록이 없습니다.` 한 줄.

#### 6.2.5 `export(date_from, date_to, actor)` 절차

인스턴스의 `asyncio.Lock`으로 한 번에 하나만 돈다.

1. `date_from > date_to`면 `ValueError`. 날짜를 오름차순으로 돈다.
2. `report = await reports.get(d)`. 없으면 그 날을 건너뛴다(리포트가 없는 날은 묶음도 없다. 5.1.2절의 `ReportingService.export`가 활동이 있는 날의 리포트를 먼저 만든다).
3. 6.2.3절의 원천을 읽고 파일 12개의 내용을 메모리에서 만든다(바이트).
4. 파일마다: 디렉터리를 만들고(`os.makedirs(..., exist_ok=True)`), `<이름>.tmp`에 쓰고 `os.replace`로 바꾼다(원자적). 실패하면 `.tmp`를 지우고 올린다. `sha256`과 크기는 메모리의 바이트에서 구한다. 파일 하나를 쓴 뒤 `await asyncio.sleep(0)`.
5. 그 날의 파일을 다 쓴 뒤 한 트랜잭션: 파일마다 `ops.add_artifact(tx, Artifact(kind=..., rel_path=..., sha256=..., size_bytes=..., trade_date=d, created_at=tx.now, created_by=actor, meta={"rows": n}))`. 2.5절의 읽기가 `capped`였으면 그 파일의 `meta`에 `"capped": true`를 더하고 `WARNING export_rows_capped`를 남긴다. 같은 `rel_path`는 갱신이라 다시 내보내도 id가 유지된다. 돌려받은 id를 넣은 `Artifact`를 모은다.
6. 기간이면 `summaries.csv`도 같은 방식으로.
7. 산출물이 하나라도 있으면 한 트랜잭션으로 `events.append(tx, NewEvent(payload=ExportFinished(artifact_ids=ids, out_dir=<data_dir 기준 상대 경로: 하루면 그 날 디렉터리, 기간이면 reports 디렉터리>), summary_ko=f"내보내기 완료: 파일 {n}개"))`.
8. 모은 `Artifact` 튜플을 돌려준다(날짜순, 6.2.2절 표 순서).

`actor`는 `ops.md`의 규약대로다(`system:scheduler`, `dashboard:<사용자>`, `cli:<os 사용자>`).

### 6.3 실패 처리 (W3-17)

| 실패 | 감지 | 대응 |
|---|---|---|
| 원장 파일 없음·손상 | `sqlite3.Error`(연결) | `LedgerUnavailableError`. `doctor`는 종료 코드로, `testkit`은 `Violation("LEDGER", …)`로 바꾼다 |
| 옛 스키마(표·열 없음) | 검사 SQL의 `sqlite3.OperationalError` | 그 불변식만 `checker failed`, 나머지 계속 |
| trader가 쓰는 중 | WAL | 읽기 스냅샷은 막히지 않는다. `busy_timeout` 2초 |
| 위반이 아주 많음 | 건수 | 불변식당 20건 + `and <k> more` |
| 디스크 가득·권한 없음 | `OSError` | `.tmp` 삭제 후 올린다. 그 날의 `artifacts` 행은 쓰지 않는다(앞선 날의 묶음은 유효). 명령이면 `handler_error`, 작업이면 단계 실패 |
| 리포트 없는 날 | `reports.get`이 `None` | 건너뜀(오류 아님) |
| 내보내기 겹침 | 락 | 차례로 실행. 같은 파일은 덮어쓴다 |
| 묶음에 비밀 | 원천을 표로 한정(6.2.2절) | I13(`testing.md`)이 묶음 전체를 검색 |

### 6.4 테스트 (W3-17)

`tests/unit/reporting/test_invariants.py` — `ledger_path`의 사본에 `open_db` 위의 실제 저장소와 빌더로 "깨끗한 하루"(의도 → 판정 → 주문 → 체결 → 포지션·계획, 실행·스냅샷·판단·항목, 이벤트)를 넣는 도우미 `_clean_day`를 쓴다. DDL이 막는 위반(I2, I14a)은 표준 `sqlite3`로 인덱스를 지우거나 `PRAGMA ignore_check_constraints = ON`으로 넣는다.

| 테스트 | 확인하는 것 |
|---|---|
| `test_clean_day_has_no_violations` | `()` |
| `test_i2_two_live_orders_one_symbol`, `test_i3_overfill`, `test_i3_fill_sum_mismatch` | 위반 한 줄씩(`I2 symbol 990001: …`) |
| `test_i7_buy_without_gate_approval`, `test_i7_sent_before_approved`, `test_i7_ignores_recovery_intent` | 6.1.2절 I7의 세 조건 |
| `test_i8_position_without_live_plan`, `test_i10_open_run_intent_approval` | `CLOSED` 계획만 있으면 위반 / 세 종류가 한 줄씩 |
| `test_i11_missing_link` (매개변수화) | 항목·되돌이 링크·판단·스냅샷·모델 호출(`rules:v1`이면 통과)·판정·주문·체결 가운데 하나가 없을 때마다 |
| `test_i12_ts_backwards`, `test_i12_replayed_order_state_differs`, `test_i12_replayed_intent_state_differs`, `test_i12_entity_without_events` | I12a·b·c |
| `test_i14_reservation_on_closed_intent`, `test_i14_negative_orderable_cash` | I14a·b |
| `test_strings_start_with_id_and_cap_at_20`, `test_only_selects_invariants`, `test_async_variant_yields_between_invariants` | 25건 → 20줄 + `and 5 more` / 고른 것만, 모르는 id는 `ValueError` / `check_ledger_async`의 답이 `check_ledger`와 같고 도는 동안 다른 태스크가 불변식 수만큼 차례를 얻는다 |
| `test_checker_failure_is_reported_per_invariant`, `test_missing_ledger_raises` | 표를 지운 사본 → `I3 checker failed: OperationalError`, 나머지는 계속 / `LedgerUnavailableError` |
| `test_connection_is_read_only`, `test_module_imports_only_stdlib_and_core` | 검사 뒤 `PRAGMA data_version` 불변 / `sys.modules` 차이로 import 범위 확인 |

`tests/unit/reporting/test_export.py`

| 테스트 | 확인하는 것 |
|---|---|
| `test_bundle_file_list_and_headers`, `test_csv_dialect` | 파일 12개, CSV 첫 줄 = 6.2.3절 열 목록 / BOM, `_kst` 열의 `+09:00`, `None` → 빈칸, 불리언 `0`/`1` |
| `test_csv_formula_cells_neutralised` | `rationale_ko="=cmd()"` → `'=cmd()`. 음수 금액 열은 그대로 |
| `test_report_markdown_renders_by_shape`, `test_rationale_lists_items_with_verdict_and_fills` | 블록 제목 7개, 스칼라 표·객체 배열 표·목록, 접미사별 값 표기, 모르는 모양은 건너뜀, `\|` 처리 / 항목 줄의 판정·주문 칸 |
| `test_artifact_rows_match_files`, `test_reexport_keeps_artifact_ids` | `rel_path`가 `data_dir` 기준, `sha256`·`size_bytes`·`kind`·`created_by` / 다시 내보내도 행 수·id 불변 |
| `test_range_writes_summaries_csv`, `test_day_without_report_skipped`, `test_export_finished_event_once_with_ids` | 6.2.5절 2·6·7번 |
| `test_failed_write_leaves_no_tmp_and_no_rows` | `os.replace`가 `OSError` → `.tmp` 없음, `artifacts` 0행, 예외 전파 |
| `test_concurrent_exports_are_serialised`, `test_no_canary_in_bundle` | 락 / 카나리 0건 |

testkit에서 필요한 것: `RecordingEvents`, 픽스처 `open_db`·`make_settings`·`ledger_path`·`canary`, `testkit.db.ledger_rows`, 5.7절과 같은 빌더 + `an_event_record`, `an_approval`, `a_model_call`.

## 7. 아키텍처 장애 모드와의 대응

| 아키텍처 16절 | 이 문서의 자리 |
|---|---|
| F23 캘린더 없음 | 4.5.4절 1번(`/status`가 `캘린더 없음`으로 답한다), 5.6절(라벨과 직전 집계를 건너뛴다) |
| F33 승인 중복 클릭·경합·만료 뒤 승인 | 4.5.5절 승인 콜백 표(사전 확인), 4.5.6절 4번(실패 결과 메시지), 3.3.3절 6번(`superseded`) |
| F34 오래된 Telegram 버튼 | 4.5.5절 승인 콜백 표 첫 행 |
| F53 `api` 다운 | 4.8절(poller는 trader 안에서 자기 쓰기 연결을 쓴다) |
| F58 Telegram 장애·429 | 3.3.4절, 3.4절 |
| F59 Telegram 업데이트 재전달 | 4.5.2절 6번(offset 선저장), 4.5.5절 1번(`tg:<update_id>`) |
| F60 허용되지 않은 Telegram 사용자 | 4.5.3절 2·3번 |

## 8. 패키지 표

| 패키지 | 파일(부록 A와 같다) | critical | 추정 줄(나눌 자리) | 같은 웨이브에서 필요한 것 | 수용 검사(브로커·LLM·Telegram 없이) |
|---|---|---|---|---|---|
| W2-10 | `notify/telegram_client.py`, `notify/outbox_worker.py`, `storage/repos/notifications.py` | 예(봇 토큰, 승인 버튼 메시지) | 780 (260 + 380 + 140) | import 없음. `notify.texts.Texts`(W2-11)가 `ApprovalTexts`를 구조적으로 만족해야 한다: `approval_request(approval, intent, now) -> tuple[str, JsonObject]`, `approval_closed(approval, intent) -> str`. `ApprovalRepo`·`IntentRepo` 구현(W2-12)은 테스트에서 `PortSpy` | `pytest tests/unit/notify/test_telegram_client.py tests/unit/notify/test_outbox_worker.py tests/unit/storage/test_repo_notifications.py` · 가드(`tests/unit/guards`) · 로그·오류·`last_error`에 카나리 토큰 0건 · 긴급 행(P 0·1)은 만료까지, 그 밖은 8회까지 다시 보낸다 · 승인 문구의 예외가 트랜잭션을 되돌리지 않는다 · `ruff`, `mypy` |
| W2-11 | `notify/texts.py`, `notify/poller.py` | 예(허용 목록 인증, kill·승인 명령 삽입) | 950 (`texts.py` 520 + `poller.py` 430 — 넘치면 파일 경계가 나눌 자리다) | import 없음. `notify.telegram_client.TelegramClient`(W2-10)가 `TelegramApi`를, `TgUpdate`가 `IncomingUpdate`를 구조적으로 만족해야 한다(4.5.1절). `SqliteNotificationRepo`(W2-10)와 W2-12·W2-13 저장소는 테스트에서 지역 스텁·`PortSpy` | `pytest tests/unit/notify/test_texts.py tests/unit/notify/test_poller.py` · 알림이 되는 모든 이벤트에 문구가 있다 · 재전달에도 명령 1행 · 캘린더가 없어도 `/status`가 답한다 · kill·flatten 결과에 남은 주문과 제외 종목이, 거절된 명령에 그 사유가 보인다 · 가드 · `ruff`, `mypy` |
| W3-16 | `reporting/outcomes.py`, `metrics.py`, `report.py`, `calibration.py` | 예(수수료 일정표에 쓴다 — 비용 문턱과 수량 산정의 입력) | 800 (170 + 130 + 330 + 170) | import 없음. `reporting.export.Exporter`(W3-17)가 `ExporterLike`를, `reporting.invariants.check_ledger_async`가 `Callable[[Path, date], Awaitable[tuple[str, ...]]]`를 만족해야 한다 | `pytest tests/unit/reporting/test_metrics.py test_outcomes.py test_report.py test_calibration.py` · 블록 골격 검증 · 같은 원장에 두 번 실행해도 같은 결과 · 대사 실행 수, 고친 차이, 대사한 사이클 수가 리포트에 있다 · 가드 · `ruff`, `mypy` |
| W3-17 | `reporting/export.py`, `reporting/invariants.py` | 예(안전 불변식의 심판) | 720 (420 + 300) | import 없음. 블록 골격은 5.4.1절(W3-16이 만든다) | `pytest tests/unit/reporting/test_export.py test_invariants.py` · `python -c "import kiwoom_agent.reporting.invariants"`가 `core` 밖의 `kiwoom_agent` 모듈을 적재하지 않는다 · 하루 묶음은 파일 12개, 카나리 0건 · `check_ledger_async`가 `check_ledger`와 같은 답을 준다 · 가드 · `ruff`, `mypy` |

**완료 판정**(부록 A 규칙 6, `testing.md` 3.5절): W2-10과 W2-11은 `notify`를, W3-16과 W3-17은 `reporting`을 같은 웨이브에서 나눠 가진다(W2-10은 `storage`도 다른 저장소 패키지들과 나눈다). 그래서 네 패키지 모두 `scripts/check.sh --own <자기 src 파일들과 테스트 파일들>`의 종료 코드 0으로 판정한다 — 표의 `pytest`·가드·`ruff`·`mypy`를 자기 파일에 대해 한 번에 한다. `scripts/check.sh notify`와 `scripts/check.sh reporting`은 그 웨이브가 끝날 때의 합동 관문이다.

## 9. 계약 변경 요청과 한계

열린 계약 변경 요청은 없다. 남은 한계는 아래와 같고 v1은 이대로 간다.

| 한계 | 결과 | 왜 그대로 두는가 |
|---|---|---|
| 전달은 "적어도 한 번"이다(3.3.3절) | 전송과 기록 사이에 죽거나 `TIMEOUT`이면 같은 알림이 두 번 갈 수 있다 | Bot API에 멱등 키가 없다. 잃는 것보다 낫고, 승인 버튼이 두 번 가도 결정은 한 번뿐이다 |
| 긴급 알림의 수명은 24시간이다(2.4절의 `URGENT_TTL_S`, 4.3절) | Telegram이 하루 넘게 끊겨 있으면 그 사이의 긴급 알림은 `dropped(expired)`가 된다 | 하루 지난 경보가 무더기로 오면 지금 일로 오해한다. 지금 상태는 대시보드와 `/status`가 보여 준다 |
| 처리 중에 죽은 업데이트는 잃는다(4.8절) | 명령을 다시 보내야 한다 | offset을 먼저 저장해야 두 번 실행되지 않는다(F59) |
| 400·403으로 거부된 알림은 긴급이어도 다시 보내지 않는다(3.3.4절의 `REJECTED`) | 봇이 차단됐거나 채팅이 없으면 그 채팅은 알림을 받지 못한다 | 같은 요청은 같은 답을 받는다. `notify.dropped(rejected)`가 대시보드에 남고, 배포 때의 `notify.test`가 먼저 잡는다 |
| 거부 감사 행의 `action`(`telegram:denied`)은 `poller.py`의 글자다 | core에 상수가 없어 화면은 값 그대로 보인다 | 이 값을 읽어 판단하는 코드가 없다. 로그인과 명령의 `AUDIT_ACTION_*`는 core 것이다 |
| 청산 제외 사유를 core가 열거하지 않는다(`IntentIdsResult.skipped`는 `dict[str, str]`) | 4.2절 표에 없는 사유는 코드 그대로 보인다 | 리스크 게이트의 사유 코드가 섞여 목록이 닫히지 않는다 |
| 내보낸 `report.md`의 지표 이름은 번역하지 않은 키다(5.4.1절) | 발표 자료에 옮길 때 이름을 붙여야 한다. 화면은 한글 이름을 보인다 | 이름 사전은 대시보드에 하나 있다(`frontend.md` 8.2절). 파이썬 쪽에 하나 더 두면 지표가 늘 때마다 두 곳을 고쳐야 한다 |

## 10. 다른 영역에 대한 가정

| id | 문서 · 패키지 | 가정 |
|---|---|---|
| S-1 | `storage.md` 6.1절(가정 N-1) · W1-02 | `EventWriter.bind_notifier(notifier, render)`(`render`는 `EventRenderer` 또는 `None`). `append`는 `should_notify`가 참이면 `render(record)`의 초안에서 `dedupe_key`·`event_id`**만** 덮어쓰고 같은 트랜잭션에서 `notifier.enqueue(tx, draft)`를 부른다. `render`가 `None`이나 쓸 수 없는 초안을 주거나 예외를 내면 기본 문구를 쓴다(P는 심각도에서, `expires_at`은 없다). `notifier.enqueue`의 예외는 올린다 |
| S-2 | `storage.md` 3.2절 · W0-03 | 6.1.2절 SQL이 쓰는 표·열 이름과 enum 저장 값(대문자 상태, `'GATE'`, `'EXEC'`, `'pending'`·`'approved'`, `events.payload_json`). 원장은 WAL이라 읽기 전용 두 번째 연결이 쓰기 중에도 읽는다 |
| S-3 | `storage.md` 2.3·7절 · W2-13·W2-14·W2-15 | `MarketDataRepo.bars_between(symbol, interval, since, until, limit)`은 `since <= start_at < until`을 오름차순으로. `AgentRunRepo.unlabelled_items(horizon, since)`는 `ref_price`가 있고 그 구간 라벨이 없는 항목(판단 날짜 ≥ `since`). `OpsRepo.add_artifact`는 같은 `rel_path`면 갱신하고 기존 id를 돌려준다. `EventRepo.page`는 `id` 내림차순 keyset이고 `types`·`min_severity` 필터가 동작한다 |
| O-1 | `ops.md` 8절 · W4-01 | 조립: `settings.telegram_enabled`일 때만 `TelegramClient(token=settings.telegram_bot_token, base_url=settings.telegram_api_base_url, clock=app.pacer, redact=redactor.redact_text, transport=overrides.telegram_transport)`. `names = InstrumentNames(reference_repo)`; `texts = Texts(provider, names=names.get)`; `OutboxNotifier(..., pacer=app.pacer, texts=texts, before_cycle=names.refresh_if_needed)`; `event_writer.bind_notifier(notifier, texts.render_event)`; `Poller(PollerDeps(api=client, wall=app.wall, pacer=app.pacer, on_command_inserted=lambda: dispatcher.wake(), ...))`(디스패처는 poller보다 뒤에 생긴다); `JobContext.notice_texts = texts`. `poller.subscribe(bus)`는 조립이 아니라 시작 6단계의 `AppOps.subscribe_bus`가 한 번 부른다(`ops.md` 8.2절). 꺼져 있으면 `client=None`·`api=None`으로 같은 객체를 만든다 |
| O-2 | `ops.md` 6·8절(가정 A-NTF-3) · W4-01·W4-02 | `LoopSpec(OutboxNotifier.LOOP_NAME, notifier.run, stage=7)`, `LoopSpec(Poller.LOOP_NAME, poller.run, stage=13)`. `AppOps.telegram_check = notifier.check`, `stop_poller = poller.stop`, `close_clients`에 `notifier.aclose`. `cleanup_tx["notifications"] = notification_repo.reset_sending`. heartbeat `telegram` 탐침은 `notifier.health()`를 읽어도 된다 |
| O-3 | `ops.md` 2.4절(A-ALL-1) | 설정 공급자는 `Callable[[], TraderSettings]`. 페이서(`app.pacer`)와 `app.wall`을 넘긴다. 가상 하루에서는 둘 다 `VirtualClock`이다 |
| O-4 | `ops.md` 6절(종료) | T8의 `notifier.flush(deadline_at)` 동안 `notify.outbox` 루프는 아직 돌고 있다(루프 취소는 그 뒤). `deadline_at`은 업무 시계 기준 |
| O-5 | `ops.md` 7절 · 명령 처리(W3) | 끝난 명령마다(`EXPIRED` 포함) `command.finished`가 버스 토픽 `command`로 온다. `approval.decide` 처리기는 `approval_no` + `nonce`를 받아 CAS로 판정한다: 행이 없거나 nonce가 다르면 `not_found`, 이미 닫힌 승인이면 `precondition_failed`. 거절의 `result`는 `{"detail": …}` 또는 null이고 사유 코드는 `detail.why`에 있다. `EXPIRED` 행에는 `error_code`가 없다. Telegram 출처 명령의 감사 행(`command:<type>`)은 디스패처가 쓴다. `notify.test`의 문구는 처리기가 만든다 |
| O-6 | `ops.md` 5.1·8·10.3절(A-NTF-1·2·4) | `ReportingService(ReportingDeps(...), exporter=Exporter(...), ledger_check=check_ledger_async)`를 `build_trader_app`과 `OfflineTools` 양쪽에서 만든다. `close` 작업은 마감 정리(주문 만료·의도 종결) **뒤에** `summarize_day` → `check_invariants`를 부른다. `eod_report`는 `build_daily` → `calibrate_costs` → `costs.reload()` → `export(d, d, "system:scheduler")`. `doctor --ledger`는 `check_ledger(settings.ledger_path, trade_date)`를 부른다. `morning_notice`의 `facts` 키는 5.1절 그대로 |
| T-1 | `testing.md` 6.1절(N-2) · W1-10 | `FakeTelegram`: JSON POST 본문을 읽고 모르는 요청 필드(`link_preview_options`)를 무시한다. `reply_markup.inline_keyboard`에서 `TgMessage.buttons`를 만든다. `reply_markup` 없는 `editMessageText`는 버튼을 지운다. `getMe`는 `id`·`username`을 준다. 메시지의 `date`는 자기 시계. `getUpdates(offset=-1)`은 가장 새 업데이트만 준다. `fail_next`의 응답은 `{"ok": false, "error_code": <status>, "description": ..., "parameters": {"retry_after": n}}`. `update_id`는 10000 이상에서 시작한다. `parse_mode`가 `HTML`인 글의 깨진 태그와 빠뜨린 이스케이프는 400 `can't parse entities`, 푼 길이가 4,096자를 넘으면 400 `message is too long`(3.1.4절의 `REJECTED`), 바뀐 것이 없는 수정은 `message is not modified`, 없는 메시지의 수정은 `message to edit not found`다. `chat_id`와 `user_id`가 같으면 `private`, 다르면 `group`이고 기본값은 다르다 — 명령을 시험하려면 사용자 허용 목록도 채운다 |
| T-2 | `testing.md` 5·6절 · W1-06·W1-10 | 이 문서의 테스트 절이 적은 이름 그대로: `FakeTelegram`, `TgMessage`, `RecordingNotifier`, `RecordingEvents`, `DirectBus`, `PortSpy`, `SpyDatabase`, `FakeWallClock`, `SeqIdFactory`, `virtual`, 픽스처 `open_db`·`make_settings`·`ledger_path`·`canary`·`log_records`, `testkit.db.ledger_rows`, 날짜·종목 상수, 3.5·4.9·5.7·6.4절의 빌더 |
| T-3 | `testing.md` 7.4절(N-1·N-3) · W4-04 | `testkit/invariants.py`는 `reporting.invariants.check_ledger(ledger_path, trade_date)`를 부르고 문자열 앞의 `I<n>`으로 분류한다. `testing.md` 가정 N-3("확인 메시지의 첫 버튼은 확인, 승인 버튼 데이터는 `ids.approval_callback_data`")의 상대 패키지는 **W2-11**이다 |
| T-4 | `testing.md` 9절 S20 · `simulator.md` 7.6절 · `execution.md`(`ADJ` 규칙) | 시뮬레이터는 체결 건별로 시드와 같은 절사(`floor`, 10원 단위)로 수수료를 매기고, 당일 체결 조회의 주문별 누계가 `ADJ` 규칙을 거쳐 `orders.fee_krw`와 `fee_tax_source = BROKER`가 된다. 보정 행은 방향별(`side = BUY`·`SELL`)이고 S20의 "같은 `(env, instrument_class, side)`의 시드 행"은 `side = NULL` 시드를 그 방향의 시드로 본다 |
| E-1 | `execution.md`(N-1)·`agent.md`(A-NTF-1) · 승인 서비스 W3-13 | `approvals` 행과 의도 행을 넣은 **뒤** 같은 트랜잭션에서 `approval.requested`를 추가한다. 상태를 바꾼 트랜잭션에서 `approval.decided`(`CANCELED` 포함)·`approval.expired`를 추가한다. 승인 서비스와 `IntentService`는 `NotifierPort`를 직접 부르지 않는다 |
| E-2 | `execution.md` · W3-09·W3-10 | 주문 행을 넣을 때 `order.created`, 주문 상태가 바뀔 때마다 `order.updated`(또는 `order.unknown`·`order.resolved`), 의도를 넣을 때 `intent.created`, 의도 상태가 바뀔 때마다 `intent.updated`를 **같은 트랜잭션**에서 낸다(I12). 매도 체결에 `Fill.realized_pnl_krw`가 있다. 청산 의도에 `position_id`, 에이전트 의도에 `run_id`·`decision_item_id`가 있다. 수량이 있는 포지션은 출처와 무관하게 살아 있는 계획을 가진다(I8). 오늘의 가격을 몰라 기본 계획을 미룬 보유(`risk.md` 16절 L2)는 위반으로 보고된다. 의도한 동작이고 I8의 SQL에 예외를 두지 않는다 |
| E-3 | `execution.md` 7.3·7.4절 · W3-05 | 사이클의 `ensure_fresh(0)`마다 `scope = FULL`인 `reconcile_runs` 행이 남는다(이미 도는 전체 대사를 함께 썼으면 그 행이다). 처리한 차이에는 `action`이 있고 첫 관측만 된 확인 대기 행은 비어 있다. 대사가 보유를 고치면 같은 트랜잭션에 `ledger_adjustments` 행이 있다(5.4.2절의 대사 지표, `reconciles.csv`) |
| A-1 | `agent.md` 3.4·10절 · 에이전트(W3) | 의도를 만든 판단 항목의 `decision_items.intent_id`가 그 의도를 가리킨다. 규칙이 아닌 모델은 실행마다 `llm_calls` 행을 1건 이상 남긴다(`ScriptedDecisionModel` 포함), 규칙 모델은 `model_name`이 `rules:`로 시작한다. 스냅샷의 `context.candidates[*].last_price`·`features.cost_pct`, `context.cost.typical_round_trip_pct`가 채워진다 |
| R-1 | `risk.md`(A-NT-1) · W3-12 | 직접 넣는 초안(`kind="position.plan_updated"`)은 `text_html`을 스스로 이스케이프하며 보통 송신으로 나간다. `notify=True`인 `system.component_status(component="stops")`는 4.3절 문구(`summary_ko` 포함)로 나간다. 우선순위는 심각도가 정한다: 청산 정체(`ERROR`)는 P 0, 사각지대(`WARNING`)와 복구는 P 3 |
| M-1 | `marketdata.md` 3.4절(A-NTF-1) | 수수료 행의 후보·유효·우선순위는 `marketdata.md` 3.4절의 표 그대로다(여기서 다시 적지 않는다). 이 문서가 기대는 성질은 둘이다: 측정일에 시작하는 보정 행은 그날부터 시드를 이긴다. 같은 날 시작한 운영자 행은 **방향을 지정했을 때만** 보정 행을 이긴다. `CostPort.reload()`는 표를 다시 읽는다. `estimate_fill_costs`는 체결 건별로 절사한다 |
| M-2 | `marketdata.md` · 봉 수집 | 판단 항목과 후보 종목의 완성된 1분봉, 그리고 그날의 일봉(`complete`)이 `eod_report`(C+20) 전에 저장된다. 늦으면 그 라벨은 다음 `build_daily`·`maintenance_daily` 때 붙는다. 전량 청산해 감시에서 빠진 종목은 그 뒤의 분봉이 없어 `MIN_15`·`MIN_60` 라벨이 끝내 없을 수 있다(그 문서의 한계) |
| P-1 | `api.md`(A-NR-01) · `frontend.md` 6.7절(A-NR-1) W2-26 | `Artifact.rel_path`는 `data_dir` 기준. 화면은 5.4.1절의 세 모양(스칼라, 평평한 객체의 배열, 문자열 배열)을 키 접미사 규칙으로 그리고, 키의 이름은 `REPORT_KEY_LABEL`(`frontend.md` 8.2절, W1-07)에서 찾는다. 5.4.2절의 대사 지표가 더한 키의 이름(사전에 없으면 키가 그대로 보인다): `n_reconciles` 대사 실행 수 · `n_cycles_reconciled` 대사한 판단 주기 수 · `n_reconcile_healed` 자동 보정한 대사 수 · `n_reconcile_blocking` 불일치가 남은 대사 수 · `n_reconcile_failed` 실패한 대사 수 · `resolved_at` 해소 시각 · `adjustments` 원장 보정 · `kind` 종류 · `delta_qty` 수량 변화 · `delta_krw` 금액 변화. `NotificationOut`은 `reply_markup`(중립 버튼 배치)을 내보내지 않는다 |

## 11. 열린 질문

| id | 질문 | 지금의 처리 | 확인 방법 |
|---|---|---|---|
| Q-1 | Bot API의 4,096자 한도가 UTF-16 단위인가 코드 포인트인가 | `TEXT_SOFT_MAX = 3800`으로 여유 | `notify.test` + 긴 `/positions`로 실제 확인 |
| Q-2 | `getUpdates(offset=-1)`이 "가장 새 것 하나"를 주는가 | 틀려도 밀린 명령은 나이 검사가 막는다 | 첫 배포 때 로그 |
| Q-3 | 400 오류의 설명 문구(`can't parse entities` 등)가 기억과 같은가 | 다르면 `REJECTED`로 분류되어 평문 재시도·수정 대체가 동작하지 않고 `failed`가 된다 | 깨진 HTML·같은 본문 수정으로 실제 확인 뒤 3.1.1절 상수 수정 |
| Q-4 | 메시지 수정의 시간 제한 | `EDIT_GONE`이면 새 메시지로 대체 | 운영 중 관찰 |
| Q-5 | 프로필마다 다른 봇 토큰을 쓰는가 | 같은 토큰으로 trader 둘이 돌면 409가 반복된다(백오프만 한다) | `deploy.md`의 환경 파일 점검 항목 |
| Q-6 | VM에서 Bot API 호스트로 나가는 길이 열려 있는가 | 막혀 있으면 heartbeat `telegram`이 `DEGRADED`, 거래는 영향 없음 | 시작 7단계의 `getMe` |
| Q-7 | 모의투자의 실제 수수료·세금 요율과 반올림 | 시드는 잠정값이고 보정이 측정한다 | 공식 스펙 필요(needs the official spec) |
| Q-8 | 키움 조회 응답이 주문 단위 수수료·세금을 주는가(`fee_tax_source = BROKER`가 생기는가) | 주지 않으면 실계정에서는 관측이 없어 보정이 일어나지 않는다(S20은 시뮬레이터에서만 성립) | 공식 스펙 필요(needs the official spec) |

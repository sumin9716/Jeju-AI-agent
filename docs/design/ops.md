# ops.md — 운영 평면 상세 설계 (관측·런타임, 일정, 제어, 조립·수명주기, CLI)

기준 문서: `docs/ARCHITECTURE.md`(이하 "아키텍처", 절 번호는 그 문서의 것), 계약: `src/kiwoom_agent/core`.
이 문서는 둘을 **다시 쓰지 않는다.** 둘이 열어 둔 것만 확정한다. 어긋나 보이면 아키텍처와 `core`가 이긴다.
이 문서 안의 절은 "§3.2"처럼, 아키텍처의 절은 "아키텍처 7.7.1절"처럼 적는다.

## 0. 읽기 안내 (패키지별)

| 패키지 | 소유 파일 (`src/kiwoom_agent/` 기준) | 이 문서에서 읽을 절 | 아키텍처 절 | `core` 모듈·심벌 |
|---|---|---|---|---|
| W1-03 관측·런타임 | `obs/logging.py`, `obs/redact.py`, `runtime/tasks.py`, `runtime/heartbeat.py`, `runtime/watchdog.py`, `runtime/lock.py` | §2, §3, §11(W1-03 행), §13.1, §14 | 4.3, 4.5, 5.1, 5.5, 5.7, 7.7.3(하드스톱), 9.2(`heartbeats`) | `about.py`(종료 코드), `clock.py`, `errors.py`(`AgentError`), `settings.py`(`secret_values`, `REDACTED`, `LogFormat`), `models_ops.Heartbeat`, `ports_repos`(`DatabasePort`, `Tx`, `HeartbeatRepo`), `ports_services`(`EventPublisher`, `Rng`), `events`(`ComponentStatusChanged`, `NewEvent`), `enums`(`ComponentStatus`, `ProcessKind`, `ClockKind`) |
| W2-21 일정 핵심 | `scheduler/plan.py`, `scheduler/runner.py`, `scheduler/clock_driver.py` | §2, §4, §5.3(따라잡기 규칙), §11(W2-21 행), §13.2, §14 | 4.3(규칙 5), 5.1, 5.7, 7.8, 12.1, 12.2, 9.2(`scheduler_runs`, `kv`) | `models_ops`(`JobSpec`, `JobSlot`, `JobRun`), `models_market`(`SessionInstants`, `OpenEvidence`), `enums`(`JobId`, `JobTrigger`, `JobRunStatus`, `SessionPhase`, `StateReason`, `TradingState`, `TradingTrigger`), `errors`(`CalendarMissing`, `IllegalTransition`, `StorageError`), `ids`(`job_run_key`, `manual_slot`, `cycle_slot`), `timeutil`(`trade_date_of`, `kst_instant`, `slot_text`, `utc_text`, `KST_NAME`), `ports_services`(전 포트의 이름, `SchedulerPort`, `MarketCalendarPort`), `ports_broker`(`BrokerPort`, `RealtimePort`, `RealtimeSinks`의 이름), `ports_repos`(`OpsRepo`, `KvRepo`, `ReferenceRepo`, `BrokerLogRepo`, `KV_SCHEDULER_PLAN`, `KV_MARKET_OPEN_CONFIRMED`), `events`(`JobFinished`, `PlanPublished`, `OpenConfirmed`), `commands.MANUAL_JOB_IDS`, `settings`(`SCHED_*`, `AGENT_CYCLE_*`) |
| W3-18 일정 작업 | `scheduler/jobs.py`, `scheduler/aps_driver.py` | §2, §4.2~§4.3, §5, §11(W3-18 행), §13.5, §14 | 4.3(규칙 5·7), 7.3, 7.7.1(13단계), 7.7.3(T1·T5), 12.1 | W2-21의 것 + `ports_services`(`ReconcilerPort`, `MarketDataPort`, `OrderExecutionPort`, `IntentSink`, `ProtectiveStopsPort`, `CyclePort`, `ReportingPort`, `MaintenancePort`, `CostPort`, `TradingStatePort`), `transitions`(`auto_release_kind`, `AutoRelease`), `models_trading`(`IntentFilter`, `OrderFilter`), `models_ops.NotificationDraft`, `enums`(`CancelReason`, `IntentPurpose`, `IntentReason`, `ReconcileScope`, `ReconcileTrigger`, `RunKind`, `ConfigWarningCode`, `CalendarYearStatus`), `events`(`ConfigWarning`, `OpenUnconfirmed`, `MaintenanceFinished`) |
| W3-07 제어: 상태 | `control/trading_state.py`, `control/runtime_settings.py`, `control/system_guard.py` | §2, §6, §11(W3-07 행), §13.3, §14 | 3.3, 3.4, 5.7, 5.8, 6.7(구독자 열), 6.9, 7.7.1(3·4·9·13단계), 8.3, 13.3(`expect`) | `transitions`(거래 상태 부분 전부), `models_ops`(`TradingStateRecord`, `RuntimeSettingRow`, `EffectiveConfig`, `ProcessStart`, `Heartbeat`), `models_trading`(`Order`, `IntentFilter`, `OrderFilter`, `CancelAllOutcome`), `models_account.AccountIdentity`, `commands`(`KillResult`의 칸의 뜻, `SettingsSetResult`), `enums`(`TradingState`, `StateReason`, `TradingTrigger`, `CancelReason`, `IntentPurpose`, `IntentReason`, `ResourceKind`, `ConfigWarningCode`, `ComponentStatus`), `errors`(`StorageError`, `LedgerUnavailableError`, `StaleStateError`, `IllegalTransition`, `CommandRejected`, `BrokerError`, `NotSupported`), `ports_services`(`TradingStatePort`, `IntentSink`, `OrderExecutionPort`, `MaintenancePort`, `EventBus`), `ports_repos`(`TradingStateRepo`, `KvRepo`, `OpsRepo`, `EventRepo`, `HeartbeatRepo`, `KV_META_ACCOUNT`, `KV_SYSTEM_CONFIG`), `settings`(`RUNTIME_SETTING_SPECS`, `normalize_runtime_value`, `is_loosening`, `with_runtime_overrides`, `runtime_value_of`, `redacted_summary`, `setting_sources`, `SYSTEM_*`), `events`(`TradingStateChanged`, `TradingSettingsChanged`, `ResourceWarning_`, `ConfigWarning`, `ComponentStatusChanged`, `LimitBreached`, `BrokerAuthFailed`, `BrokerAccountMismatch`), `ports_broker`(`BrokerPort.account_identity`, `CallRunnerPort.clock_skew_s`) |
| W3-08 제어: 명령 | `control/dispatcher.py`, `control/handlers.py` | §2, §6.1(공개 표면), §6.2(`set`), §7, §11(W3-08 행), §13.4, §14 | 5.7, 5.8, 6.8, 7.1(1·3단계), 7.2(R6), 7.5(3단계의 선점), 7.7.1(5·6·9·14단계), 7.7.3(T1·T6), 8.3, 8.5, 10.1(S06), 13.3 | `commands.py` 전부, `models_ops`(`CommandRecord`, `CommandFilter`, `CommandRecovery`, `AuditEntry`, `NotificationDraft`, `AUDIT_ACTION_*` 상수 넷), `models_trading`(`IntentDraft`, `IntentFilter`, `OrderFilter`, `ProposeResult`, `CancelAllOutcome`), `ids`(`manual_intent_id`, `flatten_intent_id`, `manual_slot`, `command_correlation`), `models_account.SymbolBlock`, `models_market.MarketDay`, `transitions.auto_release_kind`, `enums`(`SubmitResult`, `IntentState`, `IntentPurpose`, `CancelReason`, `IntentReason`, `PriceStyle`, `ReconcileScope`, `ReconcileTrigger`, `RunKind`, `SessionPhase`, `SymbolBlockReason`, `TradingState`), `ports_repos`(`CommandRepo`, `AuditRepo`, `AccountRepo`, `ApprovalRepo`, `IntentRepo`, `ReferenceRepo`, `NotificationRepo`), `ports_broker.BrokerPort`, `ports_services`(전 서비스 포트), `errors`(`CommandRejected`, `IllegalTransition`, `StaleStateError`, `NotFound`, `BrokerError`, `CalendarMissing`, `LedgerUnavailableError`), `events`(`CommandStarted`, `CommandFinished`, `SymbolBlockChanged`, `CalendarChanged`, 보안 이벤트 2종) |
| W4-01 조립 루트 | `app/trader.py`, `app/api_main.py`, `app/healthcheck.py` | §2, §3(공개 표면), §4.2, §4.3, §5.2, §6, §7.1, §7.2(`HandlerDeps`), §8, §13.6, §14, §16. 그리고 §8.2 표의 "원본" 열이 가리키는 각 영역 문서의 조립 절 | 3.3, 4.2, 4.3(규칙 6), 5.1, 5.7, 7.7, 7.8, 12.2, 13.1, 15 | `settings.py` 전부, `clock.py`, `ids.IdFactory`, 모든 `ports_*.py`의 포트 이름, `about.py` |
| W4-02 수명주기 | `app/lifecycle.py` | §2, §3.3~§3.6, §4.2.2, §4.2.6, §5.3, §6.1.6, §6.1.7, §6.3, §7.1, §8, §9, §11(W4-02 행), §13.7, §14 | 3.3(I-1~I-11), 5.7, 7.7 전부, 7.8, 15(유예 시간) | `about.py`, `settings`(`SHUTDOWN_*`, `SYSTEM_STARTUP_TIMEOUT_S`, `API_SHUTDOWN_GRACE_S`, `TRADING_*`), `ports_repos`(`OpsRepo`, `HeartbeatRepo`), `ports_services`(`OrderExecutionPort.recover`·`cancel_all`·`live_orders`, `IntentSink.cancel_open`, `ReconcilerPort`, `RunControlPort`, `NotifierPort.flush`), `models_trading`(`RecoveryReport`, `IntentFilter`, `OrderFilter`), `models_ops.ProcessStart`, `errors`(`ConfigError`, `SchemaMismatchError`, `StorageError`, `BrokerError`, `CalendarMissing`), `enums`(`ReconcileOutcome`, `ReconcileScope`, `ReconcileTrigger`, `StateReason`, `ComponentStatus`, `CancelReason`, `IntentPurpose`, `IntentReason`, `IntentState`), `events`(`system.*` 5종) |
| W4-03 CLI·탐침 | `app/cli.py`, `app/doctor.py` | §2, §3.1, §3.5(`NullWatchdog`), §3.6, §8.1, §8.3, §8.4, §9.1, §9.4, §10, §12, §13.8, §14. 탐침의 절차는 `broker.md` 9절, `sim day`의 진입점과 `new_run_dir`은 `testing.md` 7.1절, 프로세스 안 시뮬레이터의 펌프는 `simulator.md` 13절, `migrate`·`calendar import`·`restore`가 부르는 함수는 `storage.md` 4.1·4.6·8.4절 | 3.3, 4.3(규칙 6), 5.5, 9.1, 14.6, 15 | `settings`(적재 함수 3종, `CommonSettings`, `render_env_example`, `scan_env_file`, `unknown_setting_names`, `render_redacted_summary`), `about.py`, `clock.SystemClock`, `ids.SystemIdFactory`, `commands`(`new_command`, `ReportExport`, `BackupRun`), `enums`(`CommandSource`, `AuditOutcome`, `ArtifactKind`, `ProcessKind`), `errors`(`AgentError`, `ConfigError`), `ports_repos`(`CommandRepo`, `BrokerLogRepo`, `OpsRepo`, `ReferenceRepo`, `KvRepo`), `models_ops`(`ConformanceRun`, `ConformanceFinding`, `Artifact`, `AuditEntry`), `events.ConformanceFinished` |

모든 패키지 공통: 아키텍처 4.5절(파일 주인, `__init__.py`는 0바이트, 설정 추가는 `CONFIG-REQUEST`)과 부록 A의 규칙 1·2·6. `core`에서는 `clock`(`Clock`, `WallClock`), `ports_repos`(`DatabasePort`, `Tx`), `ports_services.EventPublisher`, `events.NewEvent`, `settings.TraderSettings`를 모두가 쓴다(표에 되풀이하지 않는다).

## 1. 범위

**이 문서가 확정하는 것**: 로깅·가림, Supervisor, heartbeat 내용, 워치독, 프로세스 락(§3) / 일정 계산·실행기·구동기 2종·작업 10개·따라잡기(§4, §5) / 거래 상태 서비스·런타임 설정(11개 키)·시스템 감시·계좌 지문(§6) / 명령 디스패처·AuditWatcher·명령 21종의 전제와 결과(§7) / 조립 루트(§8) / 시작 단계와 종료 순서의 코드 구조(§9) / CLI와 탐침 실행 틀(§10) / 실패 처리(§11) / 런북(§12).

**이 문서가 확정하지 않는 것**:

| 주제 | 담당 문서 |
|---|---|
| Telegram 클라이언트·outbox 정책·poller·명령 문법·한국어 문구 전부, 일일 리포트·지표·보정, 내보내기 묶음(파일·열), 원장 불변식 | `notify_reporting.md` (W2-10, W2-11, W3-16, W3-17) |
| 거래 상태 사유의 **발생 조건**(손실 한도 식 등)과 자동 해제의 업무 조건 | `risk.md` (이 문서는 발생한 사유를 받아 전이·부수 효과·자동 해제의 **실행**만 정한다) |
| 탐침 P1~P12의 절차·판정·`conformance_findings` 내용 | `broker.md` (이 문서는 `doctor`의 실행 틀·락·캡처·종료 코드만 정한다) |
| 테이블 DDL, 저장소 SQL, 백업·복원·보존의 내부 절차 | `storage.md` |
| 주문 복구(아키텍처 7.7.2절), 취소·일괄 취소 내부, `UNKNOWN` 해소 알고리즘 | `execution.md` |
| `Dockerfile`·`compose.yaml`·환경 예시·VM 점검표 | `deploy.md` |
| 가상 하루(`app/simday.py`), harness, testkit, 가드 테스트 | `testing.md` |
| 시뮬레이터(`sim/**`), 시나리오, 방언 | `simulator.md` |
| HTTP 경로·SSE·`EmbeddedServer` | `api.md` |

와이어 리터럴(api id, 경로, 필드 이름, 코드 값)은 이 문서에 없다. 필요한 곳은 `broker/kiwoom/spec.py`가 내보내는 이름으로만 가리킨다.

## 2. 공통 규약

### 2.1 행위자(actor) 문자열

| 값 | 쓰는 곳 |
|---|---|
| `CommandRecord.actor` 그대로(`dashboard:<user>`, `telegram:<id>`, `cli:<os 사용자>`) | 명령 처리기가 부르는 모든 포트의 `actor` |
| `system:lifecycle` | 시작·종료 단계가 한 거래 상태 변경, 13단계의 확정(§6.1.7) |
| `system:scheduler` | 일정 작업이 한 변경(자동 해제, 개장 확인), `ReportingPort.export`·`MaintenancePort.backup`의 `actor` |
| `system:control` | `TradingStateService`의 이벤트 흡수(§6.1.5), AuditWatcher |
| `system:<component>` | `TradingStatePort.halt()`의 `changed_by`. `<component>`는 `obs.logging.current_log_context()`의 `component`(없으면 `control`) |

CLI의 행위자는 `cli:` + `getpass.getuser()`(실패하면 `cli:unknown`).

### 2.2 태스크 이름 (`Supervisor`, 이 문서 소유분)

| 이름 | 만드는 곳 | 종류 | restart | essential |
|---|---|---|---|---|
| `runtime.heartbeat` | lifecycle 3단계 | `spawn` | 예 | **예** |
| `runtime.watchdog_stamp` | lifecycle 3단계 | `spawn` | 예 | 아니오 |
| `control.dispatcher` | lifecycle 6단계 | `spawn` | 예 | **예** |
| `sim.pump` | lifecycle 7단계(`KIWOOM_ENV=sim`이고 전송을 덮어쓰지 않았을 때, §8.1), `doctor`(§10.1) | `spawn` | **아니오** | **예** |
| `control.state_effects`, `control.state_intake` | lifecycle 6단계 | `spawn` | 예 | 아니오 |
| `control.audit_watcher`, `control.system_guard` | lifecycle 13단계 | `spawn` | 예 | 아니오 |
| `scheduler.driver` | `ClockJobRunner.start()`(배속 시계) | `spawn` | 예 | 아니오 |
| `scheduler.aps_events` | `ApsDriver.start()` | `spawn` | 예 | 아니오 |
| `scheduler.catch_up` | 구동기 `start()` | `launch` | — | — |
| `scheduler.job:<run_key>` | `JobRunner.dispatch` | `launch` | — | — |
| `control.cmd:<command_id>` | `CommandDispatcher` | `launch` | — | — |
| `control.run_job:<command_id>`, `control.run_now:<command_id>` | `scheduler.run_job`·`agent.run_now` 처리기 | `launch` | — | — |
| `lifecycle.startup` | `TraderLifecycle.start()` (9~14단계 재시도 루프) | `launch` | — | — |
| `lifecycle.startup_watch` | 같은 곳 (`SYSTEM_STARTUP_TIMEOUT_S` 감시) | `launch` | — | — |
| `lifecycle.T2`, `lifecycle.T3` | `ShutdownCoordinator`(병렬 묶음 `drain`) | `launch` | — | — |
| `api.server` | `ApiLifecycle.start()` (`EmbeddedServer.serve_forever`) | `launch` | — | — |

다른 영역의 루프(아키텍처 12.2절)는 그 문서가 이름을 정하고(예: `api.stream_hub`, `broker.log_flush`, `approval.sweeper`, `stops.worker`), 조립 루트가 `LoopSpec`(§8.1)으로 받아 lifecycle이 띄운다. 이름 규칙은 `<component>.<role>`이고 로그의 `component`는 첫 마디다.

### 2.3 heartbeat `component` 이름

`trader`, `api`(프로세스 행) / `broker`, `stream`, `scheduler`, `agent`, `telegram`(trader가 쓰는 컴포넌트 행). 이 일곱 개가 전부다(내용은 §3.4.2). 이름을 늘리려면 `api.md`·`frontend.md`와 함께 요청한다.

### 2.4 시간 사용 규칙의 적용

| 모듈 | 쓰는 시계 |
|---|---|
| `runtime/watchdog.py` | 벽시계 허용(아키텍처 5.1절 허용 목록). 스레드는 `threading.Event.wait`, 도장 루프는 `asyncio.sleep`으로 **실제** 시간을 잰다. 가상 시계에서는 쓰이지 않는다(`NullWatchdog`, §3.5) |
| `runtime/heartbeat.py`, `app/lifecycle.py`, `runtime/tasks.py`의 `stop`·`stop_all` | 허용 목록에 있어도 **대기는 주입된 진행 시계 `pacer: Clock`으로만** 한다(`pacer.sleep`, `pacer.wait_for`). `asyncio.sleep(x>0)`·`asyncio.timeout`·`asyncio.wait_for`·`loop.call_later`를 직접 쓰지 않는다 — 가상 루프는 실제 타이머를 `RealIoForbidden`으로 거부하고(`testing.md` 4.4절, 가정 A-TST-2), 이 코드는 가상 하루에서도 돈다 |
| `app/healthcheck.py` | `SystemClock()`의 벽시계(자기 프로세스에서 한 번 읽고 끝난다) |
| `obs/*`, `runtime/tasks.py`(백오프), `runtime/lock.py`, `scheduler/*`, `control/*`, `app/trader.py`, `app/api_main.py`, `app/cli.py`, `app/doctor.py` | 주입받은 업무 시계 `Clock`만(`clock.sleep`, `clock.sleep_until`, `clock.wait_for`). 다른 프로세스가 읽는 시각은 주입받은 `WallClock`. CLI의 폴링 대기는 `SystemClock().sleep` |

**진행 시계(`pacer`)**: heartbeat 주기, 종료 단계의 기한, `Supervisor.stop`의 제한 시간처럼 "실제 시간으로 재야 하지만 가상 하루에서도 돌아야 하는" 대기에 쓰는 `Clock`이다. 조립 루트가 한 번 정한다(§8.2의 2번): `settings.clock_kind is ClockKind.VIRTUAL`이면 업무 시계 그대로(가상 초), 아니면 `SystemClock()`(배속 시계에서도 실제 초 — 그래야 60배속에서 heartbeat가 초당 12번 쓰이지 않고 종료 기한이 1/60로 줄지 않는다). 시작 9~14단계의 재시도 간격과 `SYSTEM_STARTUP_TIMEOUT_S` 감시는 브로커를 상대하는 업무 흐름이므로 업무 시계로 잰다.

`obs/logging.py`의 `ts`는 `LogRecord.created`에서 만든다(표준 라이브러리가 채운 값이라 금지 호출이 아니다).

## 3. W1-03 관측·런타임

L1 패키지라 서로 import하지 않는다(`obs` ↔ `runtime` ↔ `storage`). `runtime/*`은 `logging.getLogger(__name__)`만 쓰고, 가림·문맥은 조립 루트가 설치한 핸들러가 붙인다.

### 3.1 `obs/redact.py`

```python
MIN_SECRET_LEN: Final = 6            # 이보다 짧은 값은 등록하지 않는다(오탐 방지)
REDACTED: Final = "***"              # core.settings.REDACTED와 같은 값을 다시 내보낸다

class Redactor:
    def __init__(self, secrets: Iterable[str] = ()) -> None: ...
    def register(self, *values: str | None) -> None: ...
    def add_sensitive_keys(self, *names: str) -> None: ...
    def redact_text(self, text: str) -> str: ...
    def redact_json(self, value: JsonPlain) -> JsonPlain: ...
    def redact_headers(self, headers: Mapping[str, str]) -> dict[str, str]: ...
    def redact_exception(self, exc: BaseException, *, limit: int = 500) -> str: ...
    def contains_secret(self, text: str) -> bool: ...

def mask_tail(value: str, keep: int = 4) -> str: ...        # "****1234". 계좌번호 표시용
def redactor_from_settings(settings: SettingsBase) -> Redactor: ...   # secret_values(settings)를 등록
```

의미:

1. `register`: `None`·빈 문자열·`MIN_SECRET_LEN` 미만은 무시한다. 값마다 네 가지 꼴을 등록한다 — 원문, `urllib.parse.quote(value, safe="")`, `json.dumps(value)[1:-1]`, `json.dumps(value, ensure_ascii=False)[1:-1]`. 등록부는 길이 내림차순 튜플이고 **복사 후 교체**한다(읽는 쪽은 락 없이 어느 스레드에서나 안전).
2. `redact_text`(순서 고정): (a) 등록된 리터럴을 전부 `***`로 치환 → (b) 패턴 치환. 패턴은 아키텍처 5.5절의 목록 그대로다. 줄 가운데의 `authorization`·`cookie` 뒤는 줄 끝까지 가린다. R4의 따옴표는 앞에 역슬래시가 붙은 것(JSON 안의 JSON)과 닫히지 않은 것도 포함한다.

| # | 정규식(요지) | 결과 |
|---|---|---|
| R1 | `(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}` | `Bearer ***` |
| R2 | `/bot[^/\s]+/` | `/bot***/` |
| R3 | `(?im)^(authorization\|cookie\|set-cookie\|x-csrf-token)\s*:.*$` | `<이름>: ***` |
| R4 | `(?i)(["']?(?:<민감 키>)["']?\s*[:=]\s*)("[^"]*"\|'[^']*'\|[^\s,&;}\]]+)` | 값 자리만 `***` (따옴표는 유지) |

`<민감 키>`의 기본 집합: `app_?key`, `app_?secret`, `secret_?key`, `secret`, `(access_\|refresh_\|bot_)?token`, `password`, `passwd`, `authorization`, `cookie`, `csrf[a-z_-]*`, `session_secret`. 키 전체가 일치할 때만 가린다(앞뒤가 `[A-Za-z0-9_]`이면 불일치) — 그래서 `idempotency_key`, `run_key`, `dedupe_key`, `client_key`, 연속 조회 키는 가려지지 않는다(§13.1의 `test_keys_not_overmatched`). 브로커 쪽 민감 필드 이름이 더 있으면 조립 루트가 `add_sensitive_keys`로 추가한다(가정 A-BRK-3).

3. `redact_json`: dict는 키가 `<민감 키>`에 일치하면 값을 통째로 `***`로, 아니면 재귀. 문자열은 `redact_text`. 정수는 등록된 비밀이 들어 있으면 `***`로 바꾼다. 그 밖의 스칼라는 그대로. 입력을 바꾸지 않는다(새 객체).
4. `redact_headers`: 이름이 R3·`<민감 키>`에 일치하면 `***`, 나머지는 `redact_text`.
5. `redact_exception`: `f"{type(exc).__name__}: {redact_text(str(exc))}"`를 `limit`자로 자른다. `scheduler_runs.error_message`, `commands.error_message`, 로그의 `exc`가 이 함수의 결과다. 앞의 둘에는 `limit=200`으로 부른다(모델의 한도가 `ShortText`다).
6. `contains_secret`: 등록된 리터럴이 하나라도 들어 있는가(I13 스윕과 테스트용).

오류: 없다(어떤 입력에도 예외를 내지 않는다. 문자열이 아닌 값은 `str()` 후 처리). 동시성: 모든 메서드는 동기·재진입 가능. `register`·`add_sensitive_keys`는 루프 스레드에서만 부른다.

쓰는 쪽: 조립 루트가 **한 인스턴스**를 만들어 (a) 로깅 핸들러, (b) 외부 텍스트를 저장하는 패키지(`broker`의 호출 로그, `notify`의 오류 메시지, `doctor --capture`, `scheduler`·`control`의 `error_message`)에 주입한다. 발급받은 토큰처럼 실행 중에 생기는 비밀은 그 주인이 `register`한다(가정 A-BRK-2).

### 3.2 `obs/logging.py`

```python
LOG_KEYS: Final[tuple[str, ...]] = (
    "ts", "level", "logger", "event", "msg", "profile", "process", "component",
    "run_id", "intent_id", "order_id", "command_id", "api_id", "elapsed_ms")
CONTEXT_KEYS: Final = ("component", "run_id", "intent_id", "order_id", "command_id", "api_id")
QUIET_LOGGERS: Final = ("httpx", "httpcore", "httpx2", "httpcore2", "anthropic", "websockets", "apscheduler",
                        "uvicorn.access", "aiosqlite")   # httpx2는 anthropic SDK의 HTTP 클라이언트(요청마다 INFO 한 줄)

def configure_logging(*, level: str, fmt: LogFormat, profile: str, process: ProcessKind,
                      redactor: Redactor, stream: TextIO | None = None) -> None: ...
@contextmanager
def log_context(**fields: str | int | None) -> Iterator[None]: ...
def bind_log_context(**fields: str | int | None) -> None: ...
def current_log_context() -> Mapping[str, str | int]: ...
```

1. `configure_logging`은 멱등이다(다시 부르면 이전 핸들러를 떼고 새로 단다. `logging.basicConfig`가 단 `StreamHandler`도 뗀다). 루트 로거에 `StreamHandler(stream or sys.stdout)` 하나, 루트 수준 = `LOG_LEVEL`, `QUIET_LOGGERS`는 `WARNING`, `logging.captureWarnings(True)`. uvicorn은 `log_config=None`으로 뜨므로(아키텍처 5.5절) 그 로그도 이 핸들러를 탄다.
2. 한 줄의 조립: `ts` = `LogRecord.created`의 UTC ISO-8601(밀리초, `Z`) / `level` / `logger` / `event` = `extra["event"]`(없으면 `"log"`) / `msg` = `record.getMessage()` / `profile`·`process` = 설정값 / 문맥 키 = `extra`에 있으면 그것, 없으면 `contextvars`, `component`만은 마지막에 현재 asyncio 태스크 이름의 첫 마디로 보충 / `elapsed_ms` = `extra["elapsed_ms"]`. 값이 없는 키는 **생략**한다. 예외가 붙은 기록에만 `exc_type`, `exc`(= `Redactor.redact_exception`, 스택은 `LOG_LEVEL=DEBUG`일 때만 덧붙인다) 두 키가 더 붙는다. 이 16개 밖의 `extra`는 버린다.
3. 가림은 두 번이다: 필드 값마다 `redact_text` → 완성된 줄에 리터럴 스윕(`contains_secret`이면 줄 전체를 `{"event":"log_redaction_failed"}`로 바꾼다. 일어나면 안 되는 일이라 테스트가 잡는다).
4. `LogFormat.CONSOLE`: `HH:MM:SS.mmm LEVEL component event msg key=value…` 한 줄(개발용. 시각은 KST). 가림 규칙은 같다.
5. `log_context`는 `contextvars`를 임시로 덮고 빠져나오며 되돌린다. `bind_log_context`는 현재 문맥에 영구 결합한다(태스크 진입 지점용). 태스크는 생성 시점의 문맥을 복사하므로 자식 태스크에 자동 전파된다.
6. 호출 규칙(모든 패키지): `log.info("주문 접수", extra={"event": "order_submitted", "elapsed_ms": 12})`. 예상된 실패는 `WARNING` + 이벤트, `ERROR`는 버그·예상 밖(결함 없는 시나리오에서 `ERROR` 0건). 프롬프트·모델 응답·브로커 원문·계좌번호 전체는 `msg`에 넣지 않는다.

오류: `level`이 표준 수준 이름이 아니면 `ConfigError`(0단계, 종료 78).

### 3.3 `runtime/tasks.py`

```python
BACKOFF_BASE_S: Final = 1.0;  BACKOFF_MAX_S: Final = 60.0;  BACKOFF_JITTER: Final = (0.8, 1.2)
STABLE_AFTER_S: Final = 60.0          # 이만큼 살아 있었으면 백오프 단계를 0으로
ESSENTIAL_MAX_DEATHS: Final = 5;  ESSENTIAL_WINDOW_S: Final = 600.0   # 아키텍처 5.7절: 10분에 5번

def start_task[T](coro: Coroutine[Any, Any, T], *, name: str) -> asyncio.Task[T]: ...

class TaskState(StrEnum):
    RUNNING = "running"; BACKOFF = "backoff"; DONE = "done"; STOPPED = "stopped"; FAILED = "failed"

@dataclass(frozen=True, slots=True)
class TaskInfo:
    name: str; state: TaskState; restarts: int; essential: bool
    last_error: str | None            # 예외 클래스 이름만
    since_mono: float                 # 이 상태가 된 clock.monotonic()

class Supervisor:
    def __init__(self, clock: Clock, rng: Rng, *, pacer: Clock | None = None,
                 on_fatal: Callable[[str], None] | None = None) -> None: ...   # pacer 기본 = clock (§2.4)
    def spawn(self, name: str, factory: Callable[[], Coroutine[Any, Any, None]], *,
              restart: bool = True, essential: bool = False) -> None: ...
    def launch[T](self, name: str, coro: Coroutine[Any, Any, T], *,
                  on_error: Literal["log", "ignore"] = "log") -> asyncio.Task[T]: ...
    async def stop(self, name: str, *, timeout_s: float) -> bool: ...
    async def stop_all(self, *, timeout_s: float, first: Sequence[str] = ()) -> tuple[str, ...]: ...
    def snapshot(self) -> tuple[TaskInfo, ...]: ...
    def drain_changes(self) -> tuple[TaskInfo, ...]: ...
    def is_alive(self, name: str) -> bool: ...
```

`start_task`는 이 저장소에서 `asyncio.create_task`를 부르는 **유일한** 자리다(같은 웨이브의 W1-02 `runtime/bus.py`도 이것을 쓴다). 이름은 필수이고, 끝난 태스크의 예외는 done 콜백이 꺼내 `WARNING task_exception_unretrieved`로 남긴다(호출자가 `await`하면 그쪽이 먼저 받는다).

`spawn`의 감독 루프(태스크 이름 = `name`):

1. `state=RUNNING`, `started = clock.monotonic()`, `await factory()`.
2. 멈추라는 요청으로 온 `CancelledError`(`task.cancelling() > 0`) → `state=STOPPED`, 다시 던진다(삼키지 않는다). 요청 없이 온 것은 4의 예외로 다룬다.
3. 정상 반환: `restart=False`면 `state=DONE`으로 끝. `restart=True`면 "예기치 않은 종료"로 4로 간다(`ERROR task_exited`, `last_error` = `TaskExited`).
4. 예외: `ERROR task_died`(`last_error` = 클래스 이름). `restart=False`면 `state=FAILED`로 끝. `essential`이면 `on_fatal(name)`을 부른다(`sim.pump`의 죽음이 이 길이다).
5. `clock.monotonic() − started >= STABLE_AFTER_S`면 `attempt = 0`, 아니면 `attempt += 1`. `restarts += 1`.
6. `essential`이면 죽은 시각을 덱에 넣고 `ESSENTIAL_WINDOW_S` 밖의 것을 버린다. 남은 수가 `ESSENTIAL_MAX_DEATHS` 이상이면 `state=FAILED`, `on_fatal(name)`을 부르고 끝낸다(조립 루트가 `watchdog.exit_now(EXIT_WATCHDOG, …)`을 연결한다 → 종료 코드 70).
7. `state=BACKOFF`, `delay = min(BACKOFF_MAX_S, BACKOFF_BASE_S * 2**min(16, max(0, attempt − 1))) * rng.uniform(*BACKOFF_JITTER)`, `await clock.sleep(delay)`, 1로.

상태가 바뀔 때마다 `TaskInfo`를 유한 덱(128개, 넘치면 가장 오래된 것을 버린다)에 넣고, `drain_changes()`가 비우며 돌려준다 — `HeartbeatWriter`가 이것을 `system.component_status` 이벤트로 바꾼다(§3.4.3). Supervisor 자신은 원장을 모른다.

`launch`: 한 번 돌고 끝나는 이름 있는 태스크(주문 POST, 작업 실행, 에이전트 실행, 명령 실행). 끝날 때까지 집합에 보관하고, `on_error="log"`면 예외를 `ERROR task_failed`로 남긴다(예외는 호출자의 `await`에도 그대로 전달된다). 같은 이름이 살아 있으면 `ValueError`. `spawn(restart=False)`와 `launch`로 만든 태스크는 **만든 쪽이 취소돼도 함께 취소되지 않는다**(별도 태스크다). 멈추는 길은 `stop`·`stop_all`(T10)뿐이다 — 주문 POST가 호출자의 취소와 무관하게 끝까지 가는 근거다(`execution.md` 가정 O-1).

`stop(name)`: 태스크를 취소하고 `pacer.wait_for`로 `timeout_s`까지 기다린다. 제때 끝났으면 True, 모르는 이름·이미 끝난 이름도 True. `stop_all`: `first`에 적힌 이름을 그 순서로, 나머지는 생성 역순으로 취소한 뒤 한 번에 기다리고, 제때 끝나지 않은 이름들을 돌려준다(lifecycle이 기록한다. 최후 수단은 하드스톱). 멈추는 동안 새로 생긴 태스크도 취소한다. 자기를 부른 태스크 하나만 빼고 **전부** 취소하므로 Supervisor의 태스크 안에서 부르지 않는다(§9.3). `spawn`을 같은 이름으로 다시 부르면 `ValueError`(살아 있을 때) 또는 새로 시작(끝났을 때).

`Supervisor`는 다른 영역이 선언한 주입용 프로토콜을 **구조적으로** 만족한다(이름을 바꾸지 않는다): `broker.md`의 `TaskRunner`(`spawn(name, factory, *, restart=True, essential=False) -> None`, `async stop(name, *, timeout_s) -> bool`), `api.md` A-OP-01, `execution.md` O-1.

동시성: 모든 메서드는 루프 스레드 전용. `spawn`·`launch`는 동기이고 즉시 반환한다. 감독 루프의 백오프는 업무 시계를 쓴다(가상 시간에서는 가상 초).

### 3.4 `runtime/heartbeat.py`

```python
@dataclass(frozen=True, slots=True)
class ComponentReport:
    status: ComponentStatus
    detail: Mapping[str, JsonPlain] = field(default_factory=dict)

ComponentProbe = Callable[[], ComponentReport]      # 동기, 블로킹 금지, 예외 금지(내면 DEGRADED로 기록)

class HeartbeatWriter:
    def __init__(self, *, db: DatabasePort, repo: HeartbeatRepo, clock: Clock, wall: WallClock,
                 process: ProcessKind, instance_id: str, clock_kind: ClockKind,
                 clock_speed: float | None, interval_s: float, pacer: Clock | None = None,
                 events: EventPublisher | None = None, supervisor: Supervisor | None = None,
                 static_detail: Mapping[str, JsonPlain] | None = None) -> None: ...   # pacer 기본 = clock
    def register(self, component: str, probe: ComponentProbe) -> None: ...
    def set_process_status(self, status: ComponentStatus, *, notify: bool = False,
                           reason: str | None = None) -> None: ...
    def update_detail(self, **detail: JsonPlain) -> None: ...
    def wake(self) -> None: ...
    async def beat_once(self) -> None: ...
    async def run(self) -> None: ...
```

#### 3.4.1 주기와 기록

1. `run()`: `beat_once()` → `pacer.wait_for(self._wake.wait(), interval_s)`(`interval_s` = `CONTROL_HEARTBEAT_INTERVAL_S`, 5초. `TimeoutError`가 정상 경로다. 진행 시계는 §2.4 — 실제 초, 가상 하루에서는 가상 초) → `_wake.clear()` → 반복. `set_process_status`와 `wake()`는 다음 기록을 즉시 앞당긴다(단계 전환이 5초 늦게 보이지 않게).
2. `beat_once()`는 **한 트랜잭션**(`db.write(fn)`, 내구성·critical 아님)에서 프로세스 행과 등록된 컴포넌트 행 전부를 `HeartbeatRepo.beat`로 upsert하고, 같은 트랜잭션에서 §3.4.3의 이벤트를 `events.append`한다. `fn`은 재실행될 수 있으므로 메모리(직전 상태, `seq`)는 `tx.after_commit`에서만 고친다.
3. 모든 행 공통: `process`, `instance_id`, `seq`(행별로 1씩 증가), `started_at`(프로세스 시작 벽시각), `wall_at = wall.wall_now()`, `clock_now = clock.now()`, `clock_kind`, `clock_speed`. stale 판단은 읽는 쪽이 `wall_at`과 `CONTROL_HEARTBEAT_STALE_S`(20)로 한다.
4. `beat_once`가 실패하면(`StorageError`) `WARNING heartbeat_write_failed`를 남기고 다음 주기에 다시 한다. 예외를 밖으로 내지 않는다(`CancelledError` 제외). 탐침이 예외를 내면 그 행은 `DEGRADED` + `detail={"probe_error": <클래스 이름>}`.
5. `api` 프로세스는 `events=None`, `supervisor=None`으로 만들고 `api` 행 하나만 쓴다(api는 `events`를 쓰지 않는다).

#### 3.4.2 행별 내용 (`Heartbeat.detail`)

| component | status 규칙 | `detail` 키 (값의 출처) |
|---|---|---|
| `trader` | lifecycle이 `set_process_status`로 정한다: 0~13단계 `STARTING`, 14단계 뒤 `OK`, `SYSTEM_STARTUP_TIMEOUT_S` 초과·시작 단계의 뜻밖의 실패(§9.2)·안전 모드·계좌 불일치·`tasks_restarting` 비어 있지 않음 → `DEGRADED`, T1부터 `STOPPING`, T11에 `STOPPED` | 고정(`static_detail`): `version`(`importlib.metadata.version("kiwoom-auto-invest-agent")`), `git_sha`(`APP_GIT_SHA`), `contract_version`, `schema_version`, `profile`, `pid`. 갱신(`update_detail`): `stage`(0~14), `safe_mode`, `stopping`, `startup_retries`. 탐침(`register("trader", …)`로 달고 새 행이 아니라 이 행의 `detail`에 합쳐진다): `trading_state`, `trading_version`, `trading_reasons`(`TradingStatePort.current()`), `loop_lag_ms`(`Watchdog.loop_lag_ms()`), `disk_free_mb`, `wal_bytes`, `clock_skew_ms`(정수, 없으면 `null`), `entry_blocks`(`SystemGuard.health()`), `dispatcher_mode`, `commands_inflight`. `HeartbeatWriter`가 채운다: `tasks`(수), `tasks_restarting`(죽은 뒤 `STABLE_AFTER_S`를 아직 버티지 못한 이름, 최대 10개) |
| `broker` | 9단계 전 `STARTING`, 세션 정상 `OK`, 차단기 열림·유량 제한 중 `DEGRADED`, 인증 래치·세션 실패 `DOWN`, 안전 모드 `DISABLED` | `impl`(`KIWOOM_BROKER_IMPL`), `env`, `learned_limits`(`CallRunnerPort.learned_limits()`의 수), `clock_skew_ms`(`CallRunnerPort.clock_skew_s()`를 정수 ms로, 없으면 `null`. 행의 값에는 소수를 넣지 못한다), `account_guard`(`tr`\|`account_no`\|`app_key`\|`off`), `account_masked`(`AccountGuard.last()`), 그리고 브로커 조립체의 `health()`가 주는 키(가정 A-BRK-1: `session`, `auth_latched`, `breaker`) |
| `stream` | `RealtimePort.state()`: `LIVE` → `OK`; `CONNECTING`·`LOGGING_IN`·`REGISTERING`·`BACKOFF` → `DEGRADED`; `DISCONNECTED`·`SUSPENDED` → `DOWN`; `CLOSED` → `STOPPED`; 11단계 전 `STARTING` | `ws_state`, `feed`(`MarketDataPort.feed_health()`를 `model_dump(mode="json")`한 것) |
| `scheduler` | 13단계 전 `STARTING`, 구동 중 `OK`, 일시 정지(T1 뒤) `STOPPING`, 종료 `STOPPED` | `JobRunner.status()`(§4.2.6)의 필드: `driver`, `running`, `paused`, `plan_date`, `slots_total`, `slots_left`, `next_job`, `next_due`, `inflight` |
| `agent` | 8단계 실패 → `DISABLED`, 그 밖에는 `OK`(모델 차단기 상태는 kv `llm/breaker`가 따로 알린다) | `llm_mode`(유효 설정), `model`(`LLM_MODEL`), `inflight`(`RunControlPort.inflight()`의 수) |
| `telegram` | `OutboxNotifier.health().status` 그대로다(`notify_reporting.md` 3.3.5절: 꺼져 있으면 `DISABLED`, 첫 `getMe`·전송 전 `STARTING`, 토큰이 거부되면 `DOWN`, 그 밖의 실패 `DEGRADED`). 탐침이 따로 판정하지 않는다 | `NotifyHealth`의 `enabled`, `pending`, `last_ok_at`(UTC 텍스트 또는 `null`), `last_error`, 그리고 `targets`(수), `commands_enabled` |
| `api` | api 프로세스: 시작 중 `STARTING`, 수신 중 `OK`, A1부터 `STOPPING`, A4에 `STOPPED` | `version`, `git_sha`, `contract_version`, `profile`, `pid`, `sse_connections`(가정 A-API-2) |

탐침은 전부 조립 루트(`app/trader.py`)가 포트의 동기 메서드를 감싼 클로저로 만든다. 탐침 안에서 `await`·파일·네트워크를 쓰지 않는다.

#### 3.4.3 상태 전이 → `system.component_status`

`beat_once`의 트랜잭션 안에서, `events`가 있을 때만:

| 관측 | 이벤트 payload (`ComponentStatusChanged`) | `NewEvent.notify` |
|---|---|---|
| 컴포넌트 행의 `status`가 직전 기록과 다르다(첫 기록은 제외) | `component`, `status`, `detail` = `<이전>→<현재>` | `status is DOWN` 또는 (`DOWN`이 된 뒤 처음으로 `OK`가 됐다) |
| `Supervisor.drain_changes()`의 `BACKOFF` | `component` = 태스크 이름, `status=DEGRADED`, `detail` = `restarting: <last_error>` | False |
| 같은 태스크가 `BACKOFF` 뒤 `RUNNING`으로 `STABLE_AFTER_S` 이상 유지 | `status=OK`, `detail="recovered"` | 직전에 `DOWN`을 알렸을 때만 True |
| `FAILED` | `status=DOWN`, `detail` = `gave_up: <last_error>` | True |

`notify=True`이고 `status`가 `OK`가 아니면 `severity=WARNING`, 그 밖은 카탈로그 기본값이다.

프로세스 행(`trader`)의 `STARTING`/`STOPPING`/`STOPPED` 전환은 이벤트로 내지 않는다(lifecycle이 `system.trader_*`를 낸다). 프로세스 행의 그 밖의 전환(`DEGRADED`, `OK`)은 첫 행의 규칙을 따르되, `set_process_status(…, notify=True, reason=…)`로 온 전환은 `notify=True`, `detail=reason`으로 낸다(시작 제한 시간 초과의 알림이 이 길이다). `summary_ko`는 `"<component> 상태: <status>"` 형식의 한 줄이다(문구의 꾸밈은 `notify/texts.py` 소관).

### 3.5 `runtime/watchdog.py`

```python
STAMP_INTERVAL_S: Final = 1.0;  CHECK_INTERVAL_S: Final = 5.0;  LAG_WINDOW_S: Final = 30.0

class WatchdogLike(Protocol):
    def start(self, loop: asyncio.AbstractEventLoop) -> None: ...
    async def run_stamp_loop(self) -> None: ...
    def loop_lag_ms(self) -> int: ...
    def arm_hard_stop(self, budget_s: float) -> None: ...
    def disarm(self) -> None: ...
    def exit_now(self, code: int, reason: str) -> NoReturn: ...
    def stop(self) -> None: ...

class Watchdog:        # WatchdogLike 구현
    def __init__(self, wall: WallClock, *, stall_s: float, check_interval_s: float = CHECK_INTERVAL_S,
                 exit_fn: Callable[[int], NoReturn] = os._exit, stderr_fd: int = 2) -> None: ...
    def check_once(self, now_mono: float) -> int | None: ...   # 순수 판정: 124, 70 또는 None

class NullWatchdog: ...    # WatchdogLike 구현. 스레드도 타이머도 만들지 않는다
```

1. `start(loop)`: 데몬 스레드 `watchdog`을 띄운다. 스레드는 `threading.Event.wait(check_interval_s)`로 쉬며 `check_once(wall.wall_monotonic())`을 부르고, 코드가 나오면 `exit_now`. `stop()`은 그 `Event`를 세우고 스레드를 `join(1.0)`한다(멱등).
2. `run_stamp_loop()`(태스크 `runtime.watchdog_stamp`): `asyncio.sleep(STAMP_INTERVAL_S)`마다(이 파일만의 실제 타이머 — §2.4) `last_stamp = wall.wall_monotonic()`을 적고, 깨어난 시각이 예정보다 늦은 만큼을 지연으로 기록한다. `loop_lag_ms()`는 최근 `LAG_WINDOW_S`의 최댓값. `NullWatchdog.run_stamp_loop()`은 타이머 없이 취소될 때까지 기다리기만 하고(`await asyncio.Event().wait()`), `loop_lag_ms()`는 0, `arm_hard_stop`·`disarm`·`start`·`stop`은 무동작, `exit_now(code, reason)`은 `SystemExit(code)`를 낸다.
3. `check_once` 판정 순서: (a) 하드스톱이 걸려 있고 기한이 지났다 → `EXIT_HARD_STOP`(124). (b) `now − last_stamp > stall_s`(`SYSTEM_WATCHDOG_LOOP_STALL_S`, 30) → `EXIT_WATCHDOG`(70). (c) None. `start` 전·`stop` 후에는 항상 None. 첫 도장이 찍히기 전에는 `start` 시각을 도장으로 본다.
4. `arm_hard_stop(budget_s)`: `deadline = wall_monotonic() + budget_s`. `disarm()`은 정상 종료 직전(T12·A4)에 부른다. 두 번 걸면 더 이른 기한이 남는다.
5. `exit_now(code, reason)`: `stderr_fd`를 비차단으로 바꾸고(읽는 쪽이 멈춰 파이프가 가득 차도 끝낼 수 있게) `os.write(stderr_fd, …)`로 JSON 한 줄(`{"event":"watchdog_exit","code":…,"reason":…,"stalled_s":…}`), `faulthandler.dump_traceback(all_threads=True)`, 그리고 `exit_fn(code)`. 원장을 건드리지 않는다(스레드에서 쓰기 연결을 쓸 수 없다). 다음 시작이 heartbeat 행으로 비정상 종료를 알아낸다(§6.3.2).
6. 선택: `ClockKind.VIRTUAL`이면 조립 루트가 `NullWatchdog`을 쓴다(가상 루프는 실제 타이머를 받지 않고, 가상 시간은 실제 시간과 무관하게 흘러 스레드 판정이 무의미하다). `SYSTEM`·`SCALED`는 `Watchdog`. `TraderOverrides.watchdog`으로 덮을 수 있다.

Docker는 unhealthy 컨테이너를 재시작하지 않으므로(아키텍처 15절), 프로세스가 스스로 0이 아닌 코드로 끝나는 이 경로가 유일한 자가 복구다.

### 3.6 `runtime/lock.py`

```python
class LockHeldError(AgentError):
    code = "lock_held";  exit_code: ClassVar[int] = EXIT_LOCKED       # 75
    holder_pid: int | None

class ProcessLock:
    def __init__(self, path: Path) -> None: ...
    def acquire(self) -> None: ...          # Raises: LockHeldError
    def release(self) -> None: ...          # 멱등
    @property
    def held(self) -> bool: ...
    def __enter__(self) -> Self: ...        # acquire
    def __exit__(self, *exc: object) -> None: ...   # release

def lock_holder(path: Path) -> int | None: ...   # 잠겨 있으면 파일에 적힌 pid(읽지 못하면 0), 아니면 None
```

1. `acquire`: 부모 디렉터리를 만들고 `os.open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0o600)` → `fcntl.flock(fd, LOCK_EX | LOCK_NB)`. `BlockingIOError`면 fd를 닫고 `LockHeldError`(파일의 pid를 읽어 담는다). 성공하면 `ftruncate` 후 `"<pid>\n"`을 쓴다. 경로는 `settings.lock_path`(프로필 디렉터리의 `trader.lock`). `flock`은 열린 파일 기술자 단위라서 **같은 프로세스 안의 두 번째 `ProcessLock(path).acquire()`도 실패한다** — 한 프로세스에서 trader 앱을 두 번 띄우는 실수를 막고, 단위 테스트가 자식 프로세스 없이 충돌을 만든다. 이미 쥔 인스턴스의 `acquire()` 재호출은 무동작이다.
2. `release`: `flock(LOCK_UN)` → `close`. 파일은 지우지 않는다(지우면 경합이 생긴다). 프로세스가 죽으면 커널이 락을 푼다.
3. `lock_holder`: 비차단으로 잡아 보고 즉시 놓는다. CLI가 "trader가 돌고 있는가"를 판단하는 유일한 방법이다(§10.2).
4. 동기 함수이고 메타데이터 시스템 호출뿐이라 루프에서 직접 부른다. NFS는 지원하지 않는다(데이터 디렉터리는 로컬 볼륨, 아키텍처 15절).

같은 락을 쥐는 주체: `trader`, 그리고 trader가 멈춰 있을 때의 `migrate`, `restore`, `doctor`, `calendar import`, 직접 실행하는 `export`·`backup`(아키텍처 9.2절의 "trader = 프로필 락을 쥔 프로세스").

## 4. W2-21 일정 핵심

`scheduler`는 L5라 `core`와 L1(`obs`, `runtime`, `market` 등)만 import한다(아키텍처 4.3절 규칙 5). `control`·`notify`·`reporting`의 구현은 전부 `JobContext`의 포트로만 닿는다.

### 4.1 `scheduler/plan.py` (순수)

```python
JOB_ORDER: Final[tuple[JobId, ...]]      # 아키텍처 12.1절 표의 행 순서. 같은 시각이면 이 순서
BROKER_JOBS: Final[frozenset[JobId]]     # broker_warmup, pre_market, market_open_check, intraday_cycle, pre_close, close
RETRYABLE_JOBS: Final[frozenset[JobId]]  # broker_warmup, pre_market, pre_close, close, eod_report (§5.3 규칙 R)
RETRY_SKIP_REASONS: Final[frozenset[str]]  # "safe_mode", "account_mismatch" (§5.3 규칙 R)
OPEN_CHECK_INTERVAL_S: Final = 60

@dataclass(frozen=True, slots=True)
class PlanSettings:
    plan_time: time; morning_notice_time: time; maintenance_time: time
    warmup_before_open_min: int; pre_market_before_open_min: int
    open_check_after_open_min: int; open_check_until_min: int
    @classmethod
    def from_settings(cls, settings: TraderSettings) -> PlanSettings: ...

@dataclass(frozen=True, slots=True)
class JobPlan:
    trade_date: date
    is_open: bool
    calendar_ok: bool                    # False = 그 연도의 캘린더가 없다(CalendarMissing)
    session: SessionInstants | None      # 휴장일·캘린더 없음이면 None
    entries: tuple[JobSlot, ...]         # (due, JOB_ORDER) 오름차순
    def slots(self, start: datetime | None = None, end: datetime | None = None) -> tuple[JobSlot, ...]: ...
    def slots_for(self, job_id: JobId) -> tuple[JobSlot, ...]: ...
    def slot(self, run_key: str) -> JobSlot | None: ...
    def to_json(self, published_at: datetime) -> JsonObject: ...

def job_specs(settings: TraderSettings) -> Mapping[JobId, JobSpec]: ...
def plan_day(trade_date: date, calendar: MarketCalendarPort, ps: PlanSettings) -> JobPlan: ...
def make_slot(job_id: JobId, trade_date: date, due: datetime, slot: str | None = None) -> JobSlot: ...
def next_plan_slot(after: datetime, ps: PlanSettings) -> JobSlot: ...
def catch_up_slots(plan: JobPlan, now: datetime, runs: Mapping[str, JobRun],         # run_key → 그날의 기록
                   specs: Mapping[JobId, JobSpec]) -> tuple[JobSlot, ...]: ...      # §5.3
```

#### 4.1.1 작업 명세 (`job_specs`)

가드와 지각 허용은 아키텍처 12.1절 표 그대로이고, **제한 시간**은 이 문서가 정한다.

| `JobId` | `requires_open_day` | `requires_continuous` | `requires_open_confirmed` | `skip_when_killed` | `misfire_grace_s` | `timeout_s` | `manual_allowed` |
|---|---|---|---|---|---|---|---|
| `plan_day` | F | F | F | F | 3600 | 60 | T |
| `morning_notice` | T | F | F | F | 1800 | 30 | F |
| `broker_warmup` | T | F | F | T | 900 | 300 | F |
| `pre_market` | T | F | F | F | 900 | 600 | T |
| `market_open_check` | T | F | F | F | 30 | 20 | F |
| `intraday_cycle` | T | T | T | T | `SCHED_DEFAULT_MISFIRE_GRACE_S`(60) | `min(AGENT_CYCLE_DEADLINE_S + 30, AGENT_CYCLE_INTERVAL_MIN × 60 − 5)` (기본 270) | F |
| `pre_close` | T | F | F | T | `(SCHED_PRE_CLOSE_BEFORE_CONT_END_MIN − EXEC_NO_NEW_ORDER_BEFORE_CONT_END_MIN) × 60`(기본 600 = `last_order_at`까지) | 300 | F |
| `close` | T | F | F | F | 1800 | 600 | F |
| `eod_report` | T | F | F | F | 3600 | 900 | T |
| `maintenance_daily` | F | F | F | F | 3600 | 1800 | T |

`manual_allowed`는 `core.commands.MANUAL_JOB_IDS`와 같아야 한다(테스트가 대조한다).

#### 4.1.2 `plan_day` 알고리즘

1. `calendar.day(trade_date)`·`calendar.session(trade_date)`를 부른다. `CalendarMissing`이면 `JobPlan(calendar_ok=False, is_open=False, session=None)` + 아래 4의 두 슬롯.
2. 휴장일(`session is None`)이면 `is_open=False` + 아래 4의 두 슬롯.
3. 거래일이면 `O = session.open`으로 슬롯을 만든다.

| 작업 | `due` |
|---|---|
| `morning_notice` | `kst_instant(trade_date, SCHED_MORNING_NOTICE_TIME)` |
| `broker_warmup` | `O − SCHED_WARMUP_BEFORE_OPEN_MIN분` |
| `pre_market` | `O − SCHED_PRE_MARKET_BEFORE_OPEN_MIN분` |
| `market_open_check` | `O + k분`, `k = SCHED_OPEN_CHECK_AFTER_OPEN_MIN … SCHED_OPEN_CHECK_UNTIL_MIN`(양 끝 포함, 기본 15개) |
| `intraday_cycle` | `session.cycle_slots`의 각 시각 |
| `pre_close` | `session.pre_close_at` |
| `close` | `session.close_job_at` |
| `eod_report` | `session.eod_report_at` |

4. 날마다: `plan_day` = `kst_instant(trade_date, SCHED_PLAN_TIME)`, `maintenance_daily` = `kst_instant(trade_date, SCHED_MAINTENANCE_TIME)`.
5. 모든 슬롯은 `make_slot`으로 만든다: `run_key = ids.job_run_key(job_id.value, trade_date, slot or timeutil.slot_text(due))`(`core.timeutil.slot_text` = KST `HHMM`, `ids.cycle_slot`과 같은 꼴). 정렬은 `(due, JOB_ORDER.index(job_id))`.

`JobPlan.slots(start, end)`는 `start <= due < end`인 슬롯(둘 다 None이면 전부). `next_plan_slot(after, ps)`는 `after`보다 **뒤**인 첫 `plan_day` 슬롯(오늘 `SCHED_PLAN_TIME`이 아직 안 왔으면 오늘, 아니면 내일)이며 `trade_date`는 그 슬롯의 KST 날짜다 — 두 구동기가 날마다의 사슬을 이것으로 잇는다(`CronTrigger`를 쓰지 않는다).

#### 4.1.3 kv `scheduler/plan` (`KV_SCHEDULER_PLAN`)의 모양

`JobPlan.to_json(published_at)`의 결과이고 api가 그대로 읽는다(가정 A-API-1).

```json
{"trade_date": "2026-12-23", "is_open": true, "calendar_ok": true,
 "session": {"open": "<UTC>", "cont_end": "<UTC>", "close": "<UTC>"},
 "slots": [{"job_id": "pre_market", "due": "<UTC>", "run_key": "job:pre_market:2026-12-23:0830"}],
 "published_at": "<UTC>"}
```

시각은 `core.timeutil`의 UTC 27자 텍스트. 휴장일·캘린더 없음이면 `session`은 `null`.

### 4.2 `scheduler/runner.py`

#### 4.2.1 타입

```python
class SchedulerDriver(Protocol):
    name: str                                            # "aps" | "clock"
    async def start(self) -> None: ...                   # 부팅 실행(§5.3)까지. 실패하면 예외이고 다시 불러도 된다(이미 한 것은 건너뛴다)
    def pause(self) -> None: ...                         # T1. 이후 새 슬롯을 깨우지 않는다
    def apply_plan(self, plan: JobPlan, now: datetime) -> None: ...
    async def shutdown(self) -> None: ...                # T5의 뒷부분
    def pending(self) -> int: ...                        # 등록돼 있는 미래 슬롯 수

class AccountCheckLike(Protocol):
    @property
    def ok(self) -> bool: ...
class AccountGuardLike(Protocol):
    async def verify(self) -> AccountCheckLike: ...      # control.system_guard.AccountGuard (§6.3.3)
class NoticeTexts(Protocol):
    def morning_notice(self, facts: Mapping[str, JsonPlain]) -> str: ...   # notify.texts (가정 A-NTF-1)

@dataclass(frozen=True, slots=True, kw_only=True)
class JobContext:
    settings: Callable[[], TraderSettings]               # 유효 설정(런타임 덮어쓰기 반영)
    clock: Clock;  db: DatabasePort;  instance_id: str
    kv: KvRepo;  ops: OpsRepo;  reference: ReferenceRepo;  broker_log: BrokerLogRepo
    events: EventPublisher;  notifier: NotifierPort
    calendar: MarketCalendarPort;  costs: CostPort
    broker: BrokerPort;  realtime: RealtimePort;  sinks: RealtimeSinks
    market_data: MarketDataPort;  portfolio: PortfolioPort;  reconciler: ReconcilerPort
    intents: IntentSink;  orders: OrderExecutionPort;  stops: ProtectiveStopsPort
    cycle: CyclePort;  trading_state: TradingStatePort
    reporting: ReportingPort;  maintenance: MaintenancePort
    scheduler: SchedulerPort                             # JobRunner 자신
    account_guard: AccountGuardLike
    orders_visible: Callable[[], Awaitable[bool | None]]  # BrokerParts.visibility.get(broker.md 8.7절). None = 재어 본 적이 없다
    notice_texts: NoticeTexts | None
    safe_mode: Callable[[], bool]
    broker_allowed: Callable[[], bool]                   # 이 시작에서 브로커를 불러도 되는가(TraderApp.broker_allowed, §8.1)
    redact: Callable[[BaseException], str]               # Redactor.redact_exception(limit=200)

JobFn = Callable[[JobContext, JobSlot], Awaitable[Mapping[str, JsonPlain] | None]]

class StepFailed(Exception): ...                         # 단계가 스스로 실패를 알린다. 인자 = 사유 코드
class JobStepError(Exception):                           # 단계 하나 이상이 실패한 작업
    steps: Mapping[str, JsonPlain]

class Steps:
    def __init__(self, ctx: JobContext, log: logging.Logger) -> None: ...
    async def run(self, name: str, fn: Callable[[], Awaitable[JsonPlain | None]], *,
                  abort_on_fail: bool = False) -> bool: ...
    def skip(self, name: str, why: str) -> None: ...
    def finish(self) -> Mapping[str, JsonPlain]: ...     # Raises: JobStepError

@dataclass(frozen=True, slots=True)
class SchedulerStatus:
    driver: str; running: bool; paused: bool
    plan_date: date | None; slots_total: int; slots_left: int
    next_job: JobId | None; next_due: datetime | None; inflight: tuple[str, ...]

async def confirm_open(ctx: JobContext, trade_date: date, evidence: OpenEvidence) -> bool: ...
```

`Steps.run`은 `Exception`(취소 제외)을 잡아 `{"ok": false, "error": "<클래스 이름>"}`(`StepFailed`면 그 사유 코드)로 적고 `WARNING job_step_failed`를 남긴다. `abort_on_fail=True`인 단계가 실패하면 남은 단계는 `{"skipped": "aborted"}`가 된다. `finish()`는 단계별 결과를 돌려주되 실패가 하나라도 있으면 `JobStepError`를 낸다 — 한 단계의 실패가 뒤 단계를 막지 않게 하면서 작업은 `error`로 남긴다.

#### 4.2.2 `JobRunner` (`SchedulerPort` 구현)

```python
class JobRunner:
    def __init__(self, *, ctx_builder: Callable[[SchedulerPort], JobContext],
                 jobs: Mapping[JobId, JobFn], supervisor: Supervisor) -> None: ...
    def attach_driver(self, driver: SchedulerDriver) -> None: ...
    # 구동기가 부르는 것
    def dispatch(self, slot: JobSlot, trigger: JobTrigger) -> asyncio.Task[JobRun | None]: ...
    async def run(self, job_id: JobId, trigger: JobTrigger, *,
                  slot: JobSlot | None = None) -> JobRun | None: ...
    async def boot(self) -> None: ...                    # §5.3
    def current_plan(self) -> JobPlan | None: ...
    # 수명주기가 부르는 것
    def begin_stop(self) -> None: ...                    # T1
    async def drain(self, deadline_at: datetime) -> int: ...   # T5. 취소한 실행 수
    def inflight(self) -> tuple[str, ...]: ...
    def status(self) -> SchedulerStatus: ...
    # SchedulerPort
    async def run_job(self, job_id: JobId, trigger: JobTrigger = JobTrigger.MANUAL, *,
                      slot: str | None = None) -> JobRun: ...
    async def replan(self, trade_date: date) -> None: ...
```

`jobs`는 조립 루트가 `scheduler.jobs.JOBS`(W3-18)를 넘긴다. `dispatch`는 `supervisor.launch(f"scheduler.job:{slot.run_key}", self.run(slot.job_id, trigger, slot=slot))`만 하고 기다리지 않는다(구동기는 작업을 기다리지 않는다).

#### 4.2.3 `run` 알고리즘 (아키텍처 12.1절의 7단계를 구체화)

1. **종료 중**(`begin_stop` 이후)이면 아무것도 기록하지 않고 None.
2. **슬롯**: `slot`이 왔으면 그대로. 없으면 `now = clock.now()`, `trade_date = timeutil.trade_date_of(now)`, `make_slot(job_id, trade_date, now, slot=<이름>)` — 이름은 부팅이면 `boot-<instance_id>`, 수동이면 호출자가 준 것. `spec = job_specs(ctx.settings())[job_id]`.
3. **지각**: `trigger`가 `SCHEDULE`·`VIRTUAL`이고 `now − slot.due > spec.misfire_grace_s`이면 `missed` 행(끝난 상태로 삽입) + `scheduler.job_finished(status=MISSED)`를 한 트랜잭션에 쓰고 끝낸다. 오래된 슬롯은 실행하지 않는다. `CATCH_UP`·`MANUAL`·`BOOT`는 이 검사를 하지 않는다(따라잡기의 선택 규칙이 이미 걸렀다). **지각 판정은 여기 한 곳뿐**이고 구동기는 판정하지 않는다(§5.2).
4. **가드**: 아래 표를 위에서부터. 처음 걸린 것으로 `skipped(reason)` 행(끝난 상태로 삽입) + `scheduler.job_finished(status=SKIPPED, skip_reason)`을 쓰고 끝낸다.

| # | 조건 | `skip_reason` | 부수 효과 |
|---|---|---|---|
| G1 | `trigger is MANUAL`이고 `not spec.manual_allowed` | `manual_not_allowed` | — |
| G2 | `spec.requires_open_day`인데 `calendar.is_open_day(trade_date)`가 `CalendarMissing` | `calendar_missing` | `trading_state.halt(StateReason.CALENDAR_MISSING, str(trade_date))` |
| G3 | `spec.requires_open_day`인데 휴장일 | `closed_day` | — |
| G4 | `spec.requires_continuous`인데 `calendar.phase(now) is not SessionPhase.CONTINUOUS` | `not_continuous` | — |
| G5 | `spec.skip_when_killed`인데 `trading_state.current().state is KILLED` | `trading_killed` | — |
| G6 | `job_id in BROKER_JOBS`이고 `not ctx.broker_allowed()` | `ctx.safe_mode()`면 `safe_mode`, 아니면 `account_mismatch` | — (안전 모드와 계좌 불일치의 시작에서는 어떤 작업도 브로커를 부르지 않는다. I-10) |
| G7 | `spec.requires_open_confirmed`인데 그날 개장이 확인되지 않았다 | `open_unconfirmed` | 먼저 `market_data.open_evidence(trade_date)`를 보고, 근거가 있으면 `confirm_open`(늦은 확인) 후 **통과** |
| G8 | `job_id is MARKET_OPEN_CHECK`이고 이미 확인됐다 | `open_already_confirmed` | 이 사유만은 행만 쓰고 이벤트를 내지 않는다(하루 14번의 소음 방지) |

"개장이 확인됐다" = 메모리 표지(거래일별) 또는 kv `market/open_confirmed`의 `trade_date`가 그날(부팅 뒤 첫 판정에서 한 번 읽어 표지에 싣는다).

5. **단일 비행**: 같은 `job_id`가 이 프로세스에서 돌고 있으면 `skipped(overlap)`.
6. **삽입**: `ops.begin_job_run(tx, JobRun(status=RUNNING, scheduled_for=slot.due, started_at=tx.now, …))`. False면 그 슬롯은 이미 처리됐다 — `ops.job_run(run_key)`의 기존 행을 돌려주고 끝낸다(이벤트 없음). 3~5의 끝난 행 삽입에서도 같다.
7. **실행**: `log_context(component="scheduler")` 안에서 `await clock.wait_for(jobs[job_id](ctx, slot), spec.timeout_s)`.
8. **종료 기록**(한 트랜잭션: `ops.finish_job_run` + `scheduler.job_finished`):

| 결과 | `status` | `error_type` / `error_message` | 로그 |
|---|---|---|---|
| 매핑 또는 None 반환 | `OK` | — (`detail` = 반환값, 직렬화 2 KB 초과분은 자른다) | INFO |
| `JobStepError` | `ERROR` | `step_failed` / 실패한 단계 이름들, `detail.steps` | WARNING |
| `TimeoutError` | `ERROR` | `timeout` / `timeout after <n>s` | WARNING |
| 그 밖의 `Exception` | `ERROR` | 클래스 이름 / `ctx.redact(exc)` | ERROR `job_failed` |
| `CancelledError` | (기록하지 않고 다시 던진다) | 행은 `RUNNING`으로 남아 T6 또는 다음 시작의 5단계가 `interrupted`로 닫는다 | — |

`duration_ms`는 `clock.monotonic()` 차이. `finish_job_run`이 False(이미 `interrupted`)이면 이벤트도 내지 않는다. 종료 기록의 `StorageError`는 `WARNING`으로 남기고 삼킨다(행은 다음 시작이 닫는다). `finally`에서 단일 비행 표지를 지운다. 작업은 재시도하지 않는다.

이벤트: `NewEvent(payload=JobFinished(job_id, run_key, status, skip_reason, elapsed_ms), summary_ko="<job_id> <status>", subject=run_key, trade_date=slot.trade_date)`. 알림 여부는 카탈로그의 payload 규칙(`ERROR`·`MISSED`)이 정한다.

#### 4.2.4 `run_job`과 `replan` (`SchedulerPort`)

`run_job(job_id, trigger, *, slot)`: `run(job_id, trigger, slot=None)`을 부르되 2단계의 이름으로 `slot`을 쓴다(명령 처리기는 `ids.manual_slot(command_id)`를 넘긴다). `slot`이 None이면 `obs.logging.current_log_context()`의 `command_id`로 `manual_slot`을 만들고, 그것도 없으면 `"m" + KST HHMMSS`. 종료 중이라 `run`이 None을 주면 `skipped("stopping")`인 `JobRun`을 **기록 없이** 만들어 돌려준다. 가드와 단일 비행은 그대로 적용된다.

`replan(trade_date)`:

1. `trade_date`가 오늘(`timeutil.trade_date_of(clock.now())`)이 아니면 아무것도 하지 않는다(그날의 계획은 그날의 `plan_day`가 만든다).
2. `plan = plan_day(trade_date, ctx.calendar, PlanSettings.from_settings(ctx.settings()))`.
3. 한 트랜잭션: `kv.put(tx, *KV_SCHEDULER_PLAN, plan.to_json(tx.now))` + `events.append(tx, scheduler.plan_published(PlanPublished(trade_date, is_open, session, slot_count)))`. `tx.after_commit`에서 메모리의 현재 계획을 바꾼다.
4. `driver.apply_plan(plan, clock.now())` — 구동기는 그 날짜의 아직 안 깨운 등록을 지우고 **미래 시각만** 다시 등록한다. 이미 기록된 `run_key`는 유일 키가 다시 실행되는 것을 막는다.

`replan`은 `asyncio.Lock`으로 직렬화한다(락 안에서 네트워크를 기다리지 않는다 — 원장 쓰기뿐).

#### 4.2.5 `confirm_open`

1. 한 트랜잭션: `kv.put(tx, *KV_MARKET_OPEN_CONFIRMED, {"trade_date", "at", "evidence"})` + `events.append(tx, market.open_confirmed(OpenConfirmed(at=evidence.at, evidence=evidence.kind)))`. 이미 그날로 적혀 있으면 쓰지 않고 False.
2. 커밋 뒤 메모리 표지를 세운다.
3. 현재 상태가 `PAUSED`이고 사유에 `MARKET_NOT_OPEN`이 있으면 `trading_state.apply(TradingTrigger.OPEN_CONFIRMED, None, "system:scheduler")`. `IllegalTransition`은 무시한다(다른 경로가 먼저 풀었다). `TradingStateService`도 같은 이벤트를 구독해 같은 일을 한다(§6.1.5) — 어느 쪽이 먼저든 멱등이다.

#### 4.2.6 `drain`, `status`

`drain(deadline_at)`: 돌고 있는 `scheduler.job:*` 태스크를 `deadline_at`까지 기다리고(`clock.wait_for`), 남은 것은 취소해 그 수를 돌려준다. `status()`는 현재 계획·구동기의 `pending()`·단일 비행 집합으로 `SchedulerStatus`를 만든다(동기, heartbeat 탐침용).

### 4.3 `scheduler/clock_driver.py`

```python
class ClockJobRunner:                                    # SchedulerDriver 구현, name = "clock"
    def __init__(self, *, runner: JobRunner, clock: Clock, supervisor: Supervisor,
                 autorun: bool, trigger: JobTrigger = JobTrigger.SCHEDULE) -> None: ...
    async def start(self) -> None: ...
    def pause(self) -> None: ...
    def apply_plan(self, plan: JobPlan, now: datetime) -> None: ...
    async def shutdown(self) -> None: ...
    def pending(self) -> int: ...
    async def run(self, start: datetime, end: datetime) -> int: ...   # 아키텍처 7.8절 6단계. 깨운 슬롯 수
```

1. 상태: `due` 순 힙(미래 슬롯), 변경 알림 `asyncio.Event`, `paused` 표지.
2. `apply_plan(plan, now)`: 힙에서 `plan.trade_date`의 슬롯을 지우고 `plan.slots(start=now)` 중 `due > now`인 것과 `next_plan_slot(now, ps)`를 넣는다(같은 `run_key`는 한 번만). 알림을 켠다.
3. 깨우기 한 걸음(`limit` = 이 걸음이 넘지 않을 시각. 자동 구동이면 없음): 기다릴 시각 = `min(힙 머리의 due, limit)`. 둘 다 없으면 알림만 기다린다. 있으면 `clock.wait_for(알림.wait(), 남은 초)`로 기다리고, 제한 시간이 먼저 왔고 머리의 `due <= clock.now()`이면 머리를 꺼내 `runner.dispatch(slot, trigger)`. 알림이 먼저 오면 다시 계산한다. `paused`면 멈춘다.
4. `start()`: `await runner.boot()`. `autorun=True`면 `supervisor.spawn("scheduler.driver", self._loop)`(이미 살아 있으면 건너뛴다).
5. `run(start, end)`(`autorun=False`. 가상 하루와 harness가 부른다 — `testing.md` 7절의 `drive_schedule`): `clock.sleep_until(start)`(지났으면 즉시) 뒤, 3을 `limit=end`로 `clock.now() >= end`가 되거나 `paused`가 될 때까지 되풀이하고 깨운 슬롯 수를 돌려준다. **힙이 비어 있어도 된다**(시작 13단계 전에 불렸거나 휴장일): 그때도 `end`까지의 타이머 하나를 걸고 알림을 기다리므로 가상 루프가 정체로 보지 않고, `start()`의 부팅 계획이 `apply_plan`으로 들어오면 알림으로 깨어난다. 작업 완료를 기다리지 않는다(가상 시계는 한가할 때만 흐르므로 작업이 끝나야 다음 시각이 온다). 이어서 여러 번 불러도 된다. 동시에 두 번 부르면 `RuntimeError`.
6. `pause()`: 표지를 세우고 알림을 켠다(진행 중인 `run`은 곧 반환한다). `shutdown()`: `scheduler.driver`를 `supervisor.stop`으로 멈춘다.

구동기 선택은 조립 루트가 한다: `ClockKind.SYSTEM` → `ApsDriver`, `SCALED` → `ClockJobRunner(autorun=True, trigger=SCHEDULE)`, `VIRTUAL` → `ClockJobRunner(autorun=False, trigger=VIRTUAL)`(`TraderOverrides.scheduler_autorun`으로 덮을 수 있다).

## 5. W3-18 일정 작업

### 5.1 `scheduler/jobs.py`

```python
JOBS: Final[Mapping[JobId, JobFn]]                       # 10개 전부
async def collect_config_warnings(ctx: JobContext, today: date) -> Mapping[ConfigWarningCode, str | None]: ...   # 코드 → detail
async def job_plan_day(ctx: JobContext, slot: JobSlot) -> Mapping[str, JsonPlain]: ...
# 이하 같은 시그니처: job_morning_notice, job_broker_warmup, job_pre_market, job_market_open_check,
# job_intraday_cycle, job_pre_close, job_close, job_eod_report, job_maintenance_daily
```

작업은 포트만 부른다. 여러 단계인 작업은 `Steps`(§4.2.1)로 단계를 격리한다. 표의 "단계"는 실행 순서이고 이름이 `detail.steps`의 키다. `d = slot.trade_date`, `now = ctx.clock.now()`.

| 작업 | 단계 (순서대로) | 반환 `detail` |
|---|---|---|
| `plan_day` | (1) `calendar.reload()` (2) `scheduler.replan(d)` (3) 캘린더 없음 → `trading_state.halt(CALENDAR_MISSING, str(d))`; 있고 현재가 `HALTED`이며 `auto_release_kind(reasons) is AutoRelease.CALENDAR_ROW` → `apply(AUTO_RELEASE, None, "system:scheduler")` (4) `collect_config_warnings` → 코드마다 `system.config_warning(code, detail)`(한 트랜잭션) (5) 캘린더가 없었으면 `CalendarMissing(str(d))`을 올린다 — 작업이 `error`로 끝나 풀릴 때까지 날마다 알림이 간다(F23) | `is_open`, `slots`, `registered`(미래 슬롯 수), `past`, `warnings` |
| `morning_notice` | 사실 모음(아래) → `notice_texts.morning_notice(facts)`(없으면 내장 한 줄) → 한 트랜잭션에서 `notifier.enqueue(tx, NotificationDraft(kind="morning_notice", priority=5, dedupe_key=f"morning:{d}", text_html=…, expires_at=session.open))` | `rows` |
| `broker_warmup` | `session`: `broker.ensure_session()`(실패 시 중단) → `account`: `(await account_guard.verify()).ok`가 거짓이면 `StepFailed("account_mismatch")`(중단 — `stream`을 열지 않는다) → `stream`: `realtime.start(ctx.sinks)`(두 번째 호출은 무시된다) | `steps` |
| `pre_market` | `expire_prev`: `orders.expire_day_orders(calendar.prev_open_day(d))` → `reconcile`: `reconciler.run(FULL, PRE_MARKET)`(`FAILED`·`BLOCKING`이면 `StepFailed`) → `universe`: `market_data.refresh_universe(d)` → `backfill`: `market_data.backfill_bars()`(`now >= session.open`이면 건너뜀 = 장중 변형) → `watch_plan`: `market_data.refresh_watch_plan()` → `auto_release`(아래) → `stops`: `stops.sync_all()` | `steps`, `released` |
| `market_open_check` | `ev = market_data.open_evidence(d)`. 있으면 `confirm_open(ctx, d, ev)`. 없고 **마지막 슬롯**(`slot.due >= session.open + SCHED_OPEN_CHECK_UNTIL_MIN분`)이면 `market.open_unconfirmed(waited_s)` 이벤트 후 `trading_state.halt(MARKET_NOT_OPEN, "open unconfirmed")` | `confirmed`, `evidence` |
| `intraday_cycle` | `run = cycle.run_cycle(RunKind.CYCLE, ids.cycle_slot(slot.due))` | `run_id`, `status` |
| `pre_close` | `cancel_intents`: `intents.cancel_open(IntentFilter(purposes=(ENTRY,)), IntentReason.SESSION_CLOSED)` → `cancel_orders`: `orders.cancel_all(OrderFilter(purposes=(ENTRY,)), CancelReason.EOD, deadline_at=now + EXEC_CANCEL_ALL_DEADLINE_S)`(`permits_cancel()`이 거짓이면 건너뜀) → `preclose_guard`: `stops.preclose_guard()` | `steps`, `exit_intents` |
| `close` | `expire_orders`: `orders.expire_day_orders(d)` → `reconcile_eod`: `reconciler.run(EOD, CLOSE)` → `expire_intents`: `intents.expire_due()` + `intents.cancel_open(IntentFilter(), IntentReason.SESSION_CLOSED)`(남은 미청구 의도 전부 — 승인 대기도 장 마감과 함께 닫힌다. `execution.md` 가정 O-7) → `summarize`: `reporting.summarize_day(d)` → `invariants`: `reporting.check_invariants(d)`(위반이 있으면 `StepFailed`, 위반 id를 `detail`에) → `label`: `reporting.label_outcomes(d, (MIN_15, MIN_60, CLOSE))` → `watch_plan`: `market_data.refresh_watch_plan(holdings_only=True)` | `steps`, `violations` |
| `eod_report` | `report`: `reporting.build_daily(d)` → `calibrate`: `reporting.calibrate_costs(d)` 후 `costs.reload()` → `export`: `reporting.export(d, d, "system:scheduler")` | `steps`, `artifact_ids` |
| `maintenance_daily` | `backup`: `maintenance.backup("system:scheduler")` → `prune`: `maintenance.prune()` → `checkpoints`: `maintenance.cleanup_checkpoints()` → `wal`: `maintenance.wal_checkpoint()` → `label_multi`: 최근 거래일 5개(`calendar.prev_open_day` 반복, 캘린더 없으면 건너뜀)에 `reporting.label_outcomes(day, (DAY_1, DAY_3))` → `system.maintenance_finished(backup_artifact_id, pruned_rows, checkpoints_deleted)` 이벤트 | `steps` |

세부:

1. **자동 해제**(`pre_market`의 `auto_release`): `rec = trading_state.current()`. `rec.state is HALTED` 그리고 `auto_release_kind(frozenset(rec.reasons)) is AutoRelease.NEXT_TRADING_DAY` 그리고 `timeutil.trade_date_of(rec.changed_at) < d` 그리고 이번 `reconcile` 단계의 결과가 `CLEAN`·`HEALED`일 때만 `apply(AUTO_RELEASE, None, "system:scheduler")`. 돌아갈 상태(`RUNNING` 또는 `PAUSED(operator)`)는 `plan_trading_change`가 `prev_state`로 정한다. 조건의 업무적 의미는 `risk.md` 소관이고 여기서는 이 네 가지만 본다(가정 A-RSK-1).
2. **설정 경고**(`collect_config_warnings`, `plan_day`와 `morning_notice`가 공유). `W` = `SCHED_CALENDAR_WARN_DAYS`:

| 코드 | 조건 | `detail` |
|---|---|---|
| `calendar_expiring` | `calendar.coverage_days_left(today) < W` | `<n> days left` |
| `calendar_projected` | `calendar.year(today.year)`의 `status`가 `CalendarYearStatus.PROJECTED` | 없음 |
| `fee_schedule_expiring` | `reference.fee_rows(env)`를 `instrument_class`로 묶어 어느 한 묶음이라도: 오늘을 덮는 행이 있고, 그 행들 가운데 가장 늦은 `effective_to`가 `(effective_to − today).days < W`이며, 그 다음 날을 덮는 행이 없다(`effective_to`가 None인 행이 있으면 해당 없음) | 가장 이른 `expires <날짜>` |
| `tax_schedule_missing` | `reference.tax_rows(env)`를 (`market`, `instrument_class`)로 묶어 **어느 한 묶음이라도** 오늘을 덮는 행이 없거나, 오늘을 덮는 행의 `(effective_to − today).days < W`이고 그 다음 날(`effective_to + 1일`)을 덮는 행이 없다. 행이 하나도 없어도 이 코드다 | 덮는 행이 없는 묶음이 있으면 `none`, 아니면 가장 이른 `expires <날짜>` |
| `probe_never_run` | `KIWOOM_ENV`가 `mock`·`prod`인데 `broker_log.latest_conformance(env)`가 None. 또는 `mock`인데 `await ctx.orders_visible()`이 None(`--orders` 없이 돌린 `doctor`는 P7을 건너뛰어, 조회가 우리 주문을 보여 주는지를 재지 않았다) | 앞의 것은 없음, 뒤의 것은 `orders` |

세율은 만료 **전에** 알린다(아키텍처 5.1절·F24): 모의·실전 시드의 세율은 2026-12-31에 끝나므로 2026-12-02부터 매일 이 경고가 나온다. 만료 뒤에 쓰는 율(알려진 행 가운데 가장 높은 값)은 `CostService`가 정한다(`marketdata.md` 3.4절). `account_guard_off`는 여기서 내지 않는다(§6.3.3이 낸다). 이벤트는 카탈로그가 코드별 하루 1회로 중복을 막는다.

3. **아침 알림의 사실**(`facts` 키): `trade_date`, `profile`, `kiwoom_env`, `trading_mode`, `trading_state`, `trading_reasons`, `day_kind`, `open`, `cont_end`, `close`(UTC 텍스트), `safe_mode`, `warnings`(코드 목록). 문구는 `notify/texts.py` 소관이다. `notice_texts`가 None일 때의 내장 문구는 `"[<profile>] <trade_date> 개장 <HH:MM> · 거래 상태 <state>"` 한 줄.
4. `eod_report`의 "Telegram 요약"은 `ReportingPort.build_daily`가 내는 `report.daily_published`(항상 알림)가 맡는다(가정 A-NTF-2). 작업이 따로 보내지 않는다.
5. 작업 함수는 `scheduler_runs`·`scheduler.job_finished`를 직접 쓰지 않는다(실행기 몫).

### 5.2 `scheduler/aps_driver.py`

```python
class ApsDriver:                                         # SchedulerDriver 구현, name = "aps"
    def __init__(self, *, runner: JobRunner, clock: Clock, supervisor: Supervisor,
                 plan_settings: Callable[[], PlanSettings], default_grace_s: int) -> None: ...
    async def start(self) -> None: ...
    def pause(self) -> None: ...
    def apply_plan(self, plan: JobPlan, now: datetime) -> None: ...
    async def shutdown(self) -> None: ...
    def pending(self) -> int: ...
```

`apscheduler`를 import하는 유일한 파일이다(아키텍처 4.3절 규칙 7). 구속되는 DO / DO NOT(연구 색인 원문. 괄호는 지키는 자리다):

| | 줄 | 근거 |
|---|---|---|
| DO | Pass `timezone=KST` to the scheduler **and** to every trigger instance; an instance without it uses the host zone (librarian: 09:00 UTC instead of 09:00 KST) (규칙 1·2) | l3 §0, §3 |
| DO | Set `job_defaults` explicitly; the default `misfire_grace_time` is 1 s and silently drops late runs (규칙 1) | l3 §6 |
| DO | Use `day_of_week="mon-fri"`; `from_crontab("... 1-5")` means Tue–Sat (librarian: confirmed) (cron 트리거를 쓰지 않는다 — 규칙 2) | l3 §3 |
| DO | Guard every job with the market calendar; cron fires on holidays (librarian: 79 intraday fires on 2026-12-25, 12-31, 2027-01-01) (§4.2.3의 G2·G3) | l3 §3; m1 §13 |
| DO | Drain with `pause()` → await in-flight tasks → `shutdown(wait=False)` → `await asyncio.sleep(0)` (규칙 7, §9.3의 T1·T5) | l3 §8 |
| DO | Re-register jobs at boot and decide catch-up explicitly; the memory job store replays nothing (§5.3) | l3 §0, §12 |
| DO NOT | Write `hour="9-15", minute="*/5"` for the session: it runs to 15:55 (시각은 전부 §4.1.2의 계획에서 온다) | l3 §3 |
| DO NOT | Expect `shutdown(wait=True)` to wait: it cancels coroutine jobs (규칙 7) | l3 §8 |
| DO NOT | Register `lambda: coro()` or an `async def` listener: neither ever runs (규칙 2·3·6) | l3 §4, §5 |
| DO NOT | Block the loop: a stall longer than the grace time loses the run; use the loop-lag monitor (§3.5, §6.3.1의 `LOOP_LAG`) | l3 §9 |

설치된 3.11 계열의 동작에 맞춘 규칙:

1. 생성: `AsyncIOScheduler(timezone=KST_NAME, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": default_grace_s})`. 작업 저장소는 메모리(재시작하면 아무것도 재생되지 않는다 — 그래서 §5.3이 있다).
2. 등록은 **일회성 `DateTrigger`뿐**이다: `add_job(functools.partial(self._fire, slot), DateTrigger(run_date=slot.due, timezone=KST_NAME), id=slot.run_key, replace_existing=True, misfire_grace_time=None)`. `misfire_grace_time=None`은 APScheduler의 지각 판정을 끈다 — 늦게 깨어나도 `_fire`는 불리고, 지각은 `JobRunner.run`의 3단계가 판정해 `missed`를 **기록**한다(APScheduler가 조용히 버리면 기록이 남지 않는다).
3. `_fire(slot)`은 진짜 `async def`이고 `runner.dispatch(slot, JobTrigger.SCHEDULE)`만 한다(즉시 반환). 그래서 APScheduler의 실행기에는 작업이 머무르지 않고, 단일 비행·제한 시간은 `JobRunner`가 맡는다.
4. **미래 시각만 등록한다**: `apply_plan(plan, now)`은 (a) id가 `job:`로 시작하고 그 `trade_date`에 속하는 등록을 전부 지우고 (b) `plan.slots(start=now)` 중 `due > now`인 것과 (c) `next_plan_slot(now, ps)`를 등록한다. 과거 시각은 절대 등록하지 않는다(등록 즉시 발화하거나 버려진다).
5. `start()`: `scheduler.start()` → 리스너 등록 → `supervisor.spawn("scheduler.aps_events", self._consume)` → `await runner.boot()`(부팅 작업은 `start()` **뒤에** 더한다). 다시 불리면(시작 단계의 재시도, §9.2) `scheduler.running`일 때 앞의 셋을 건너뛰고 `boot()`만 부른다.
6. 리스너(동기 콜백)는 `EVENT_JOB_MISSED | EVENT_JOB_MAX_INSTANCES | EVENT_JOB_ERROR`를 받아 유한 큐(256, 넘치면 버리고 수를 센다)에 `put_nowait`만 한다. `_consume`이 꺼내 `WARNING aps_event`로 남긴다 — 규칙 2·3 덕에 정상 동작에서는 한 건도 나오지 않아야 하고, 나오면 버그의 신호다(통합 테스트가 0건을 단언).
7. `pause()`(T1): `scheduler.pause()`. `shutdown()`(T5 뒷부분, `runner.drain` 뒤에 불린다): `scheduler.shutdown(wait=False)` → `await clock.sleep(0)`(실행기의 취소가 정리되게 한 번 양보) → `scheduler.aps_events` 정지.
8. `pending()`: `len(scheduler.get_jobs())`.

APScheduler가 만드는 이름 없는 내부 태스크는 `_fire` 한 줄을 도는 동안만 존재한다(장수 태스크가 아니므로 아키텍처 5.7절의 이름 규칙 밖이다. `tests/unit/guards`의 허용 목록에 이 파일이 `apscheduler` import로 올라 있다).

### 5.3 부팅 실행과 따라잡기 (`JobRunner.boot`, `catch_up_slots`)

`boot()`(구동기의 `start()`가 부른다, 시작 13단계):

1. `run(PLAN_DAY, JobTrigger.BOOT, slot=make_slot(PLAN_DAY, 오늘, now, slot=f"boot-{instance_id}"))` — 계획 게시와 미래 슬롯 등록이 여기서 일어난다. 끝난 뒤 `current_plan()`이 None이면(계획을 원장에 쓰지 못했다) `RuntimeError("boot plan failed")`를 올린다 — 계획 없이 조용히 하루를 보내지 않는다. 다시 불린 `boot()`의 슬롯 이름은 `boot-<instance_id>-<n>`(n = 2, 3, …)이다.
2. `supervisor.launch("scheduler.catch_up", self._catch_up())` — 기다리지 않는다(13단계가 따라잡기 때문에 막히지 않게).

`_catch_up()`: `runs = {r.run_key: r for r in await ops.job_runs(오늘)}` → `catch_up_slots(plan, now, runs, specs)`의 슬롯을 **순서대로 하나씩** `await run(slot.job_id, JobTrigger.CATCH_UP, slot=slot)`. 중간에 종료가 시작되면 멈춘다. `ctx.broker_allowed()`가 거짓이면 `BROKER_JOBS`의 슬롯을 **부르지 않고 뺀다**(기록하지 않으므로 원인을 고치고 다시 시작했을 때 따라잡을 수 있다).

`catch_up_slots` 규칙(순수 함수, `past` = `due <= now`이고 `plan_day`가 아닌 슬롯):

| 규칙 | 대상 | 조건 |
|---|---|---|
| G(허용 지각 안) | 작업별 **가장 최근** `past` 슬롯 | 기록이 없고 `now − due <= misfire_grace_s` |
| E1(개장 전, `now < session.open`) | `broker_warmup`, `pre_market`의 가장 최근 `past` 슬롯 | 기록이 없다(지각 허용을 넘어도 실행) |
| E2(장중, `session.open <= now < session.cont_end`) | `pre_market` | 기록이 없다. 작업이 장중 변형으로 돈다(§5.1의 `backfill` 건너뜀) |
| E3(장 종료 뒤, `now >= session.close_job_at`) | `close`, `eod_report` | 기록이 없다 |
| E4(마감 직전, `session.pre_close_at <= now < session.last_order_at`) | `pre_close` | 기록이 없다 |
| R(끝내지 못한 실행의 재시도) | `RETRYABLE_JOBS` 중 E1~E4의 대상인데 그 슬롯의 기록이 `INTERRUPTED`이거나, `SKIPPED`이고 `skip_reason in RETRY_SKIP_REASONS`(브로커에 닿지 못한 시작에서 건너뛰었다). `pre_close`는 `OK`가 아닌 **모든** 기록 | 재시도 슬롯 `make_slot(job_id, d, due, slot=timeutil.slot_text(due) + "r")`의 기록이 없을 때 그 슬롯으로 **한 번만** |

결과는 계획 순서(`due`, `JOB_ORDER`)로 정렬하되, **E4(와 그 재시도)의 `pre_close`는 맨 앞에 둔다**: 이 작업의 시한은 `last_order_at`(기본 15:18)이고, 앞에 선 `pre_market`이 그 몇 분을 다 쓰면 같은 날 시간 손절, 익일 노출 한도, 전량 청산 조건이 그날 통째로 빠져 포지션이 설정과 달리 밤을 넘긴다. 휴장일·캘린더 없음이면 G만 적용된다(`maintenance_daily`). `intraday_cycle`과 `market_open_check`는 G로만 실행된다(오래된 사이클 슬롯은 실행하지 않는다). 내려가 있던 동안의 슬롯은 **하나씩 `missed`로 기록하지 않는다** — 부팅 `plan_day` 실행의 `detail.past`에 수만 남긴다.

규칙 R은 이 문서의 결정이다: `run_key`가 유일해 중단된 슬롯은 같은 키로 다시 돌 수 없는데, 배포 재시작이 `close` 도중에 걸리면 그날의 마감 처리가 영영 빠진다. 작업의 단계가 전부 멱등 포트라 한 번의 재실행은 안전하다.

## 6. W3-07 제어: 상태

`control`은 L3이라 `risk`·`marketdata`·`portfolio`(같은 층)와 L2(`broker`, `notify`)를 import하지 않는다. 닿는 길은 `core` 포트와 조립 루트의 주입뿐이다.

### 6.1 `control/trading_state.py`

#### 6.1.1 공개 표면

```python
EFFECTS_RETRY_S: Final = 10.0;  EFFECTS_MAX_RETRIES: Final = 6;  EFFECTS_SLOW_RETRY_S: Final = 60.0
EFFECTS_ALERT_AFTER_S: Final = 60.0;  PERSIST_RETRY_S: Final = 5.0

@dataclass(frozen=True, slots=True)
class EnforceOutcome:
    version: int; state: TradingState
    intents_canceled: int; cancel_requested: int; cancel_confirmed: int; cancel_pending: int
    orders_left: int                  # 돌려주는 시점에 원장에 살아 있는 주문 전부(목적 불문)
    deferred: bool                    # 필요한 브로커 취소를 지금 보낼 수 없어 미뤘다(§6.1.6의 cancel_ready)

class TradingStateService:            # TradingStatePort 구현
    def __init__(self, *, db: DatabasePort, repo: TradingStateRepo, events: EventPublisher,
                 event_repo: EventRepo, clock: Clock, settings: Callable[[], TraderSettings]) -> None: ...
    async def load(self) -> TradingStateRecord: ...                        # 시작 4단계
    @property
    def fresh_ledger(self) -> bool: ...                                    # load()가 첫 행을 만들었는가
    def bind_effects(self, *, intents: IntentSink, orders: OrderExecutionPort,
                     broker_allowed: Callable[[], bool]) -> None: ...       # TraderApp.broker_allowed (§8.1)
    def set_order_path_ready(self, ready: bool) -> None: ...               # 10단계 뒤 True, T1에 False
    @property
    def order_path_ready(self) -> bool: ...
    def subscribe(self, bus: EventBus) -> None: ...
    async def enforce(self, *, deadline_at: datetime | None = None) -> EnforceOutcome: ...
    async def run_effects(self) -> None: ...                               # 태스크 control.state_effects
    async def run_intake(self) -> None: ...                                # 태스크 control.state_intake
    async def finalize_startup(self, *, recovery_clean: bool, safe_mode: bool) -> TradingStateRecord: ...
    def note_ledger_fault(self, error: LedgerUnavailableError | None = None) -> None: ...   # 동기(§6.1.4의 4번)
    # TradingStatePort: current(), permits(), permits_cancel(), apply(), halt()
```

`current`·`permits`·`permits_cancel`은 **메모리 거울**만 읽는다(동기, 원장 접근 없음). 거울은 `load()`와 커밋 후 훅에서만 바뀐다. `bind_effects`가 늦은 결합인 까닭: L4 서비스가 이 포트를 생성자에서 받으므로 순환이 생긴다.

#### 6.1.2 `load`

1. `repo.load()`에 행이 있으면 거울에 싣고 끝.
2. 없으면(새 원장) 내구성 트랜잭션 하나로 `repo.insert_initial(tx, TradingStateRecord(state=PAUSED, reasons=(FRESH_LEDGER,), prev_state=None, changed_at=tx.now, changed_by="system:lifecycle", version=1))` + `trading.state_changed(from=None, to=PAUSED, trigger=None, version=1)`. `fresh_ledger = True`.

#### 6.1.3 `apply`

쓰기는 `asyncio.Lock` 하나로 직렬화한다(락 안에서는 원장 쓰기만 기다린다).

1. `expect_version`이 있고 거울의 `version`과 다르면 `StaleStateError(current=거울)`.
2. `(state, trigger)`가 `TRADING_TRANSITIONS`에 없으면 `IllegalTransition("Trading", state, trigger)`.
3. `change = plan_trading_change(state, frozenset(reasons), prev_state, trigger, reason)`. `changed`가 거짓이면 거울을 그대로 돌려준다(원장·버전·이벤트 없음 = 멱등 성공).
4. `db.write(fn, durable=True, critical=True)`: `repo.cas_update(tx, 거울.version, new)`(`new.version = 거울.version + 1`, `changed_at = tx.now`, `changed_by = actor`) → False면 `StaleStateError(current=repo.load(tx))`(이 프로세스가 유일한 작성자이므로 버그의 신호다) → `events.append(tx, trading.state_changed(from, to, reasons, trigger, actor, version))`(`summary_ko`에 `detail`을 덧붙인다) → `tx.after_commit`: 거울 교체, 효과 루프 깨움.
5. 새 행을 돌려준다. Telegram 알림은 이벤트 카탈로그가 정한다(항상).

#### 6.1.4 `halt` — 사유 → 트리거, 그리고 예외 없음

| `reason` | 쓰는 트리거 | 계획 |
|---|---|---|
| `HALT_REASONS`의 원소 | `HALT` | `plan_trading_change` |
| `KILL_REASONS`의 원소 | `KILL` | `plan_trading_change` |
| `MARKET_NOT_OPEN` | `MARKET_NOT_OPEN` | `plan_trading_change` |
| `OPERATOR` | `PAUSE` | `plan_trading_change` |
| `STARTUP`, `FRESH_LEDGER` | (코어에 트리거가 없다) 이벤트에는 `PAUSE` | **이 파일의 규칙**: `RUNNING` → `PAUSED{reason}`, `prev_state=None` / `PAUSED` → 사유 추가 / `HALTED` → `prev_state := PAUSED` / `KILLED` → 변화 없음 |

1. 이미 그 사유가 있으면 아무것도 쓰지 않고 거울을 돌려준다.
2. `changed_by = "system:<component>"`(§2.1)로 §6.1.3의 4단계를 한다.
3. **예외를 내지 않고, 멈추는 변경을 잃지 않는다.** 쓰기가 어떤 이유로 실패하든(`StorageError`, 또는 같은 트랜잭션 안의 뜻밖의 예외) 거울만 바꾸고(`version`은 그대로, `unpersisted` 표지) `ERROR trading_state_persist_failed`(클래스 이름 포함)를 남긴다. 효과 루프가 `PERSIST_RETRY_S`마다 원장의 현재 행 위에 같은 사유를 다시 계산해 쓴다. `permits`가 거울을 읽으므로 안전 쪽 효과는 즉시 난다.
4. `note_ledger_fault()`는 F49의 "메모리 플래그"다(**동기**, `await`도 예외도 없다): 거울에 `LEDGER_FAULT`가 없으면 `plan_trading_change(…, HALT, LEDGER_FAULT)`의 결과로 거울만 바꾸고 `unpersisted` 표지를 세운 뒤 효과 루프를 깨운다(3번의 `StorageError` 경로와 같은 상태). 조립 루트가 `db.set_fault_listener(trading_state.note_ledger_fault)`로 건다 — 원장 접근 계층은 `critical=True` 쓰기가 `LedgerUnavailableError`로 끝날 때 예외를 올리기 직전에 이것을 부른다(`storage.md` 5.2절).
5. **메모리에만 있는 정지는 재시작을 넘지 못한다**: 3·4번의 정지가 아직 기록되지 않았을 때 프로세스가 죽으면 다음 시작은 **저장된 상태**(예: `RUNNING`)로 돌아온다. 원장에 여전히 쓸 수 없으면 시작 3단계의 기록이 실패해 뜨지 못하지만, 원장이 살아난 뒤의 재시작은 이 정지를 모른다. 별도의 표지 파일은 두지 않는다 — 운영자가 재시작 뒤 상태를 확인하고 필요하면 먼저 정지한다(§12.3의 `ledger_fault` 행).

#### 6.1.5 이벤트 흡수 (`subscribe`, `run_intake`)

구독 토픽 `risk`, `broker`, `market`. 버스는 깨움 신호일 뿐이므로 처리기는 깨우기만 하고, 루프가 `event_repo.after(cursor, topics=…)`로 **원장에서** 읽는다(커서는 메모리, 부팅 시 `event_repo.bounds()`의 최댓값 — 그 전의 사유는 이미 원장의 거래 상태에 있다).

| 이벤트 | 조건 | 동작 |
|---|---|---|
| `risk.limit_breached` | `payload.reason in HALT_REASONS` | `halt(payload.reason, "limit_breached")` |
| `broker.auth_failed` | `fatal and latched` | `halt(BROKER_AUTH)` |
| `broker.account_mismatch` | — | `halt(ACCOUNT_MISMATCH)` |
| `market.open_unconfirmed` | — | `halt(MARKET_NOT_OPEN)` |
| `market.open_confirmed` | `PAUSED`이고 사유에 `MARKET_NOT_OPEN` | `apply(OPEN_CONFIRMED, None, "system:control")` |

이것은 이중 안전장치다. 사유의 주인(리스크, 대사, 토큰 관리자, 실행)은 `TradingStatePort.halt`를 직접 부르고(아키텍처 7.3·7.1절), 여기서는 놓친 것을 줍는다. `halt`가 멱등이라 중복은 무해하다.

#### 6.1.6 부수 효과의 실행 (`enforce`, `run_effects`)

아키텍처 8.3절 표의 "부수 효과" 열은 **이 서비스가 포트로 실행한다.** 아키텍처 6.7절이 적은 L4 구독자(OrderManager, RunRegistry, ApprovalService)가 따로 반응해도 포트가 멱등이라 겹쳐도 된다(가정 A-EXE-1).

| 현재 상태 | 의도 | 주문 (보내는 조건: 아래의 `cancel_ready()`) |
|---|---|---|
| `RUNNING` | — | — |
| `PAUSED` | `intents.cancel_open(IntentFilter(purposes=(ENTRY,)), IntentReason.TRADING_PAUSED)` | — |
| `HALTED` | `intents.cancel_open(IntentFilter(purposes=(ENTRY,)), IntentReason.TRADING_HALTED)` | `orders.cancel_all(OrderFilter(purposes=(ENTRY,)), CancelReason.STALE, deadline_at=…)` |
| `KILLED` | `intents.cancel_open(IntentFilter(), IntentReason.TRADING_KILLED)`(승인은 같은 트랜잭션에서 `canceled`) | `orders.cancel_all(OrderFilter(), CancelReason.KILL, deadline_at=…)` |

- `deadline_at`의 기본값은 `clock.now() + EXEC_CANCEL_ALL_DEADLINE_S`(60초).
- **보낼 수 있는가**: `cancel_ready() = order_path_ready and permits_cancel() and broker_allowed()`. 거짓이면 의도만 정리하고 주문 쪽은 `deferred=True`로 미룬다. 거짓인 때는 넷이다: 시작 10단계 전, 사유에 `order_path_fault`·`broker_auth`·`ledger_fault`가 있음, 안전 모드, 계좌 불일치(다른 계좌에는 취소도 보내지 않는다). kill의 1단계(상태 + 의도)는 제한 모드에서도 즉시 되고, 2단계(브로커 취소)는 lifecycle 10단계가 `set_order_path_ready(True)` 뒤 `enforce()`를 불러 실행한다.
- **남은 것을 말한다**: `orders_left` = 돌려주기 직전의 `len(await orders.live_orders())`. 원장을 읽지 못하면 0이고 `deferred=True`다. "요청 0건, 확인 0건"인 kill이 다 끝난 것으로 읽히지 않게 하는 값이고, 처리기가 `KillResult`에 그대로 싣는다(§7.2).
- **미룬 취소를 잊지 않는다**: *대상 주문* = 살아 있는 주문 가운데 그 상태의 `OrderFilter`에 맞는 것. 대상 주문이 하나도 없어야 그 `version`의 집행이 끝난다. 끝나지 않은 채 `RESET`·`AUTO_RELEASE`로 `HALTED`·`KILLED`를 떠나면 `(OrderFilter, CancelReason, until = 새 행의 changed_at)`을 **미결 취소**로 넘겨 두고, `cancel_ready()`가 참이면 살아 있는 주문 가운데 그 필터에 맞고 **`created_at < until`인 것만** `orders.cancel(order.id, reason)`으로 동시에 취소한다(기한은 `deadline_at`). 까닭: `broker_auth` 같은 사유는 reset이 지워야 취소가 다시 허용되므로, 넘겨 두지 않으면 kill의 취소는 영영 나가지 않는다. reset 뒤에 새로 낸 주문은 건드리지 않는다. 대상이 없어지면 미결을 지우고, `KILL`의 미결은 `STALE`의 미결이 덮지 못한다. 미결은 메모리에만 있다 — 재시작하면 저장된 상태가 요구하는 취소만 남는다(§15의 한계).
- 단일 비행: 같은 `version`의 `enforce`가 돌고 있으면 그 태스크(`runtime.tasks.start_task`, 이름 `control.enforce:<version>`)를 `asyncio.shield`로 함께 기다린다. **기다리는 시간은 부른 쪽마다 자기 `deadline_at`까지다**: 그때 끝나지 않았으면 태스크는 계속 돌고, 그 호출은 원장에서 만든 결과를 받는다(`intents_canceled`·`cancel_requested`·`cancel_confirmed` = 0, `cancel_pending` = 살아 있는 대상 주문의 수(미결 취소의 대상 포함), `orders_left`·`deferred`는 위의 뜻 그대로). `asyncio.Lock`을 쥔 채 네트워크를 기다리지 않는다.
- `run_effects`: 깨움(전이 커밋, `set_order_path_ready`, `note_ledger_fault`)마다, 그리고 아래 시각마다 한 바퀴 돈다. `unpersisted` 표지가 있으면 `PERSIST_RETRY_S`마다 재기록을 시도한다.

| 직전 집행의 결과 | 다음 `enforce()` |
|---|---|
| 현재 `version`을 아직 집행하지 않았다 | 바로 |
| 대상 주문도 미결 취소도 없다 | 없다(타이머도 걸지 않는다) |
| `deferred` | 깨움만 기다린다(`cancel_ready()`는 전이와 시작 10단계로만 바뀐다). 아래 경보의 시각에는 깨어나 경보만 낸다 |
| 대상 주문이 남았다 | `EFFECTS_RETRY_S`마다 `EFFECTS_MAX_RETRIES`번, 그 뒤에는 없어질 때까지 `EFFECTS_SLOW_RETRY_S`마다. 포트가 멱등이라 도는 취소에는 합류하고, 집행 한 번은 주문마다 취소를 많아야 세 번 보낸다(아키텍처 5.10절: `STALE`은 앞선 시도까지 세므로 상한에 닿으면 더 보내지 않고, `KILL`은 집행마다 새로 센다). 거부가 이어질 때 되풀이되는 `needs_operator` 알림은 core가 같은 주문·상태마다 10분에 한 번으로 줄인다(`order.updated`의 간격 제한) |

- **경보**: 대상 주문이나 미결 취소가 남은 채 `EFFECTS_ALERT_AFTER_S`가 지나면 그 `version`에 **한 번** `NewEvent(payload=ComponentStatusChanged(component="control.cancel_orders", status=DOWN, detail=f"left:{n} deferred:{deferred}"), severity=ERROR, notify=True, summary_ko="<긴급 정지|거래 정지> 뒤에도 주문 n건이 살아 있습니다. HTS에서 직접 취소하세요")`를 낸다. `n`은 대상 주문의 수(원장을 읽지 못했으면 문구가 "주문 상태를 확인할 수 없습니다. HTS에서 확인하세요")다. 정상 시작에서는 10단계가 그 전에 취소하므로 울리지 않는다. 이벤트를 쓰지 못하면 `ERROR state_effects_incomplete`로 남긴다.

`CancelReason`에 "정지" 전용 값은 없다 — 정지로 인한 진입 주문 취소는 `STALE`(`execution.md`의 고아 방지 규칙과 같은 값, 그 문서의 가정 O-6), kill은 `KILL`, 마감 전은 `EOD`, 운영자 명령은 `OPERATOR`, 종료는 `SHUTDOWN`으로 적는다. `PREEMPT`는 청산이 그 종목의 진입·재량 주문을 비키게 할 때 쓴다(아키텍처 7.5절 3단계): 보호·마감 청산은 보호 청산 서비스가, 수동 청산은 명령 처리기(§7.2의 A)가 부른다.

#### 6.1.7 시작 13단계 첫머리의 확정 (`finalize_startup`)

주문을 낼 수 있는 루프(따라잡기 작업, 승인 스위퍼, 보호 청산 워커)가 하나라도 뜨기 **전에** 부른다(§9.2의 13단계). 그 뒤에 하면 저장된 `RUNNING`이 아직 유효한 몇 트랜잭션 동안, 곧 멈추거나 정지될 거래 상태에서 재시작 전에 승인된 진입이 나갈 수 있다. 멱등이다(시작 단계의 재시도가 다시 불러도 된다). 위에서부터 첫 일치만 적용한다. `initial = settings().initial_trading_state()`.

| # | 조건 | 동작 |
|---|---|---|
| 1 | `safe_mode` | `halt(CRASH_LOOP)`(9단계를 건너뛸 때 이미 했다 — 여기서는 안전망) |
| 2 | 상태가 `RUNNING`이고 `not recovery_clean`(복구가 깨끗하지 않거나 대사가 `BLOCKING`. 대사의 `FAILED`는 여기까지 오지 않는다 — 10단계가 다시 한다) | `halt(RECONCILE_MISMATCH, "recovery_not_clean")` — 안전망. 정확한 사유는 복구·대사가 이미 지웠어야 한다(가정 A-EXE-2) |
| 3 | 저장값이 `RUNNING`이고 `TRADING_RESUME_AFTER_RESTART`가 거짓 | `halt(STARTUP)` |
| 4 | `fresh_ledger`이고 상태가 정확히 `PAUSED{fresh_ledger}`이고 `recovery_clean`이고 `initial is RUNNING` | `apply(RESUME, None, "system:lifecycle")` |
| 5 | 그 밖(저장값 `PAUSED`·`HALTED`·`KILLED`, 또는 저장값 `RUNNING` + 깨끗한 복구 + 재개 허용) | 그대로 둔다 |

### 6.2 `control/runtime_settings.py`

```python
class RuntimeSettingsService:
    def __init__(self, *, base: TraderSettings, db: DatabasePort, kv: KvRepo,
                 events: EventPublisher, instance_id: str) -> None: ...
    async def load(self) -> TraderSettings: ...                # 시작 4단계
    def effective(self) -> TraderSettings: ...                 # 설정 공급자로 주입되는 메서드
    def value(self, key: str) -> JsonPlain: ...
    def version(self, key: str) -> int: ...                    # 행이 없으면 0
    def add_listener(self, callback: Callable[[TraderSettings, str], None]) -> None: ...
    async def set(self, key: str, value: JsonPlain, *, expect_version: int, actor: str,
                  command_id: int | None = None) -> SettingsSetResult: ...   # Raises: CommandRejected
```

#### 6.2.1 명세 (11개 키) — `core.settings.RUNTIME_SETTING_SPECS`가 원본이고 아래는 그 값의 확인이다

| 키 | 형 | 범위·선택지 | 기본값 | 느슨한 쪽 | 표시 이름 |
|---|---|---|---|---|---|
| `APPROVAL_MODE` | enum | `manual` < `manual_above` < `auto`(뒤가 느슨) | `auto` | 목록의 뒤 | 진입 승인 방식 |
| `APPROVAL_MANUAL_ABOVE_KRW` | int(원) | ≥ 0 | 1,000,000 | 큰 값 | 수동 승인 문턱 금액 |
| `LLM_MODE` | enum | `off` < `rules` < `llm` | `rules` | 목록의 뒤 | 판단 모델 모드 |
| `RISK_MAX_POSITIONS` | int(개) | 1~20 | 5 | 큰 값 | 최대 보유 종목 수 |
| `RISK_MAX_ENTRIES_PER_DAY` | int(회) | 0~20 | 3 | 큰 값 | 하루 진입 수 한도 |
| `RISK_PER_TRADE_PCT` | decimal(%) | > 0, ≤ 2.0 | 0.5 | 큰 값 | 거래당 위험 |
| `RISK_MAX_POSITION_PCT` | decimal(%) | > 0, ≤ 30 | 15 | 큰 값 | 종목당 비중 한도 |
| `RISK_MAX_GROSS_EXPOSURE_PCT` | decimal(%) | > 0, ≤ 100 | 80 | 큰 값 | 총 노출 한도 |
| `RISK_DAILY_LOSS_LIMIT_PCT` | decimal(%) | > 0, ≤ 10 | 2.0 | 큰 값 | 일일 손실 한도 |
| `RISK_MAX_ORDER_KRW` | int(원), nullable | 1~50,000,000, `null` = 한도 없음 | `null` | 큰 값, `null`이 가장 느슨 | 주문 한 건의 금액 한도 |
| `TELEGRAM_NOTIFY_ORDER_ACCEPTED` | bool | — | false | (방향 없음) | 주문 접수 알림 |

범위 검사는 `normalize_runtime_value`, 방향 판정은 `is_loosening`, 교차 검증은 `TraderSettings.with_runtime_overrides`가 한다. 이 서비스는 그 셋을 부르는 순서와 저장만 정한다.

#### 6.2.2 `load`

1. `rows = kv.runtime_settings()`. 키 순서로 하나씩 적용을 시도한다.
2. 버리는 행(`WARNING runtime_setting_ignored`, 행은 지우지 않는다): 화이트리스트에 없는 키 / `normalize_runtime_value` 실패 / `KIWOOM_ENV=prod`인데 환경 변수 값보다 느슨함(`is_loosening(key, base 값, 행 값)`) / 지금까지 받은 것에 더했을 때 `base.with_runtime_overrides`가 `ConfigError`.
3. `effective = base.with_runtime_overrides(받은 것)`. `version(key)`는 버린 행도 그 행의 `version`을 쓴다(`expect_version` 대조용).
4. 한 트랜잭션으로 kv `system/config`(`KV_SYSTEM_CONFIG`)에 `EffectiveConfig(profile, instance_id, written_at=tx.wall, values=redacted_summary(effective), sources=setting_sources(effective, runtime_keys=받은 키))`를 쓴다.

#### 6.2.3 `set`

| # | 검사 | 실패 시 `CommandRejected` |
|---|---|---|
| 1 | 키가 `RUNTIME_SETTING_SPECS`에 있다 | `INVALID_PAYLOAD`, `detail={"key"}` |
| 2 | `new = normalize_runtime_value(key, value)` | `ConfigError` → `INVALID_PAYLOAD`, `detail={"problems"}` |
| 3 | `expect_version == version(key)` | `EXPECTATION_FAILED`, `detail={"version", "value"}` (현재 값) |
| 4 | `new == runtime_value_of(effective, key)` | (실패 아님) 쓰지 않고 `SettingsSetResult(key, old, old)` |
| 5 | `KIWOOM_ENV=prod`면 `not is_loosening(key, old, new)` | `PRECONDITION_FAILED`, `detail={"rule": "prod_tighten_only"}` |
| 6 | `candidate = base.with_runtime_overrides({…받은 것, key: new})` | `ConfigError` → `PRECONDITION_FAILED`, `detail={"problems"}` |

7. 한 트랜잭션: `kv.set_runtime_setting(tx, key, new, actor, expected_version=expect_version, command_id=command_id)`(`StaleStateError` → `EXPECTATION_FAILED`) + `events.append(tx, trading.settings_changed(key, old, new, actor))` + kv `system/config` 재기록. `tx.after_commit`: `effective`·버전 교체 → 리스너를 등록 순서로 호출(동기, 예외는 기록하고 삼킨다).
8. `SettingsSetResult(key, old, new)`.

`null`(한도 없음)은 `with_runtime_overrides`가 "기본값으로 되돌림"으로 다룬다(코어의 규칙). 소비자가 새 값을 보는 길은 둘이다: 생성자에 `effective`를 공급자(`Callable[[], TraderSettings]`)로 받거나, 조립 루트가 `add_listener`로 그 서비스의 갱신 메서드를 연결한다(가정 A-ALL-1). 확인 문구(프로필 이름)와 `expect.profile`은 api가 검사한다(아키텍처 13.3절).

### 6.3 `control/system_guard.py`

```python
LOOP_LAG_WARN_MS: Final = 250;  TX_SLOW_WARN_MS: Final = 1000;  REPEAT_S: Final = 600

@dataclass(frozen=True, slots=True)
class SystemHealth:
    checked_at: datetime
    disk_free_mb: int | None; wal_bytes: int | None
    clock_skew_s: float | None; loop_lag_ms: int | None; safe_mode: bool
    entry_blocks: tuple[str, ...]          # "disk_low" | "clock_skew" | "safe_mode"
    warnings: tuple[ResourceKind, ...]

class SystemGuard:
    def __init__(self, *, settings: Callable[[], TraderSettings], clock: Clock, db: DatabasePort,
                 events: EventPublisher, maintenance: MaintenancePort,
                 skew: Callable[[], float | None], loop_lag_ms: Callable[[], int],
                 safe_mode: Callable[[], bool],
                 tx_slow_ms: Callable[[], int | None] | None = None) -> None: ...
    def health(self) -> SystemHealth: ...              # 마지막 측정(동기)
    def entry_blocks(self) -> tuple[str, ...]: ...     # 리스크 B04가 읽는다(조립 루트가 호출체로 넘긴다. 가정 A-RSK-2)
    async def check_once(self) -> SystemHealth: ...
    async def run(self) -> None: ...                   # 태스크 control.system_guard

def is_crash_loop(starts: Sequence[ProcessStart], *, now: datetime, max_starts: int, window_s: int) -> bool: ...
@dataclass(frozen=True, slots=True)
class StartupCheck:
    safe_mode: bool; unclean_shutdown: bool; recent_starts: int; previous_instance_id: str | None
async def startup_check(*, ops: OpsRepo, heartbeats: HeartbeatRepo, wall: WallClock,
                        settings: TraderSettings, previous: Heartbeat | None) -> StartupCheck: ...

@dataclass(frozen=True, slots=True)
class AccountCheck:
    ok: bool; method: Literal["tr", "account_no", "app_key", "off"]; masked: str | None; pinned: bool
class AccountGuard:
    def __init__(self, *, settings: TraderSettings, broker: BrokerPort, db: DatabasePort, kv: KvRepo,
                 events: EventPublisher, trading_state: TradingStatePort,
                 identity_of_account: Callable[[str], AccountIdentity],
                 key_fingerprint: Callable[[str], str],
                 on_mismatch: Callable[[], None] | None = None) -> None: ...   # §6.3.3의 끝
    async def verify(self) -> AccountCheck: ...        # Raises: BrokerError(NotSupported 제외)
    def last(self) -> AccountCheck | None: ...
```

`identity_of_account`·`key_fingerprint`는 조립 루트가 `broker.kiwoom.codec.account_identity_of`·`key_fingerprint`를 넘긴다(`control`은 `broker`를 import하지 못한다. 지문의 식은 `broker.md` 3절(`codec.py`)의 것 하나뿐이어야 TR로 얻은 지문과 설정에서 만든 지문이 같은 값이 된다 — 가정 A-BRK-4).

#### 6.3.1 감시 항목 (`check_once`, 주기 `SYSTEM_GUARD_INTERVAL_S` = 30초)

| `ResourceKind` | 측정 | 경고 문턱 | 진입 차단 | 그 밖의 동작 |
|---|---|---|---|---|
| `DISK` | `shutil.disk_usage(settings.profile_dir).free`(MB) | `< SYSTEM_MIN_FREE_DISK_MB`(500) | `disk_low` | 실패 표 F50 |
| `WAL` | 원장 파일의 `-wal` 크기(없으면 0) | `>= SQLITE_WAL_WARN_BYTES`(256 MiB) | — | `maintenance.wal_checkpoint()`를 한 번 시도 |
| `CLOCK_SKEW` | `abs(skew())`(`CallRunnerPort.clock_skew_s`, None이면 측정 없음) | `>= SYSTEM_CLOCK_SKEW_WARN_S`(2) | `>= SYSTEM_CLOCK_SKEW_BLOCK_S`(30) → `clock_skew` | 실패 표 F14 |
| `LOOP_LAG` | `loop_lag_ms()`(`Watchdog.loop_lag_ms`) | `>= LOOP_LAG_WARN_MS` | — | — |
| `TX_SLOW` | `tx_slow_ms()`(원장 접근 계층이 주면, 가정 A-STO-2) | `>= TX_SLOW_WARN_MS` | — | — |

- `safe_mode()`가 참이면 `entry_blocks`에 `safe_mode`가 더해진다.
- 이벤트 `system.resource_warning(kind, observed, limit)`: 경고 상태에 **들어설 때** 한 번, 지속되면 `REPEAT_S`마다. 벗어나면 `INFO` 로그만(이벤트 없음). Telegram 중복은 카탈로그의 600초 throttle이 막는다.
- 진입 차단은 거래 상태를 바꾸지 않는다(청산·취소는 계속돼야 한다). 리스크 게이트가 `entry_blocks()`로 진입만 막는다.
- 파일 메타데이터 호출(`disk_usage`, `stat`)은 루프에서 동기로 한다(마이크로초 단위, 30초에 한 번).

#### 6.3.2 충돌 루프와 비정상 종료 (`startup_check`, 시작 3단계)

lifecycle이 이번 시작의 `process_starts` 행을 **쓴 뒤** 부른다. `previous`는 그 쓰기 전에 읽어 둔 `trader` heartbeat 행이다.

1. `unclean_shutdown = previous is not None and previous.status is not ComponentStatus.STOPPED`.
2. `starts = ops.recent_starts(wall.wall_now() − SYSTEM_CRASH_LOOP_WINDOW_S초)`. `safe_mode = is_crash_loop(...)` = 창 안의 시작이 `SYSTEM_CRASH_LOOP_STARTS`(5)회 이상(이번 것 포함).
3. 이벤트는 lifecycle이 낸다(§9.2의 3단계).

안전 모드는 프로세스 수명 동안 고정이다(다음 시작이 다시 판정한다). 해제 절차는 §12.3.

#### 6.3.3 계좌 지문 (`AccountGuard.verify`, 시작 9단계와 `broker_warmup`)

1. 지문과 방법을 정한다(위에서부터 첫 성공).

| 방법 | 조건 | 지문 |
|---|---|---|
| `tr` | `KIWOOM_WIRE_ACCOUNT_GUARD`가 `false`가 아니고 `broker.account_identity()`가 성공 | 받은 `AccountIdentity`(`fingerprint`, `masked`) |
| `account_no` | 위가 꺼져 있거나 `NotSupported`이고 `KIWOOM_ACCOUNT_NO`가 있다 | `identity_of_account(KIWOOM_ACCOUNT_NO)` — `tr`과 **같은 계열**(같은 식)이라 서로 비교할 수 있다 |
| `app_key` | 위가 안 되고 앱 키가 설정에 있다(`settings.kiwoom_credentials()`) | `fingerprint = "key:" + key_fingerprint(앱 키)`, `masked = None` — **키 계열** |
| `off` | 전부 안 된다(킷이 키를 쥔 수준 B) | 없음 |

`tr`이 아니면 `system.config_warning(ACCOUNT_GUARD_OFF, detail=<방법>)`을 낸다. `account_identity()`의 다른 `BrokerError`는 그대로 올린다(9단계의 60초 재시도가 받는다).

**설정한 계좌와의 대조**: 방법이 `tr`이고 `KIWOOM_ACCOUNT_NO`가 있고 `KIWOOM_ENV`가 `sim`이 아니면(시뮬레이터의 계좌번호는 시나리오의 것이다), 2번으로 가기 전에 받은 지문을 `identity_of_account(KIWOOM_ACCOUNT_NO).fingerprint`와 비교한다. 다르면 저장값이 무엇이든(없어도, 받은 계좌로 이미 고정돼 있어도) **고정하지 않고** 2번 표의 "계열이 같고 지문이 다르다" 행을 그대로 한다(`expected_fp` = 설정의 지문, `observed_fp` = 받은 지문). 새 원장이 엉뚱한 계좌에 조용히 묶이는 것을 막는 검사는 이것뿐이다. 같으면 2번으로.

2. `stored = kv.get(*KV_META_ACCOUNT)`(모양 `{"fingerprint", "method", "masked", "pinned_at"}`. `masked`는 문자열 또는 `null` — api가 `/api/system/status`의 `account_masked`로 그대로 내보낸다). "계열" = 지문이 `key:`로 시작하면 키 계열, 아니면 계좌 계열.

| 저장값 | 처리 |
|---|---|
| 없음, 지문 있음 | 한 트랜잭션으로 고정(`pinned=True`) |
| 계열이 같고 지문이 같다 | `ok=True`(`method`가 달라졌으면 그 칸만 고쳐 쓴다) |
| 계열이 같고 지문이 **다르다** | `last()`를 먼저 `ok=False`로 바꾼다(이 순간부터 `TraderApp.broker_allowed()`가 거짓이라 작업·명령·취소가 브로커에 닿지 않는다) → `broker.account_mismatch(expected_fp, observed_fp)`(각 앞 8자) 이벤트 → `trading_state.halt(ACCOUNT_MISMATCH)` → `on_mismatch()` → `ok=False` |
| 저장은 키 계열, 지금은 계좌 계열(더 강하다) | 다시 고정 + `WARNING account_guard_repinned` |
| 저장은 계좌 계열, 지금은 키 계열(더 약하다), 또는 `off` | 비교하지 않는다. `ok=True` + 위의 경고 이벤트 |

지문 원문·계좌번호·앱 키는 로그와 이벤트에 넣지 않는다(`masked`와 지문의 앞 8자만).

3. **불일치 뒤**: 키와 계좌 설정은 재시작해야 바뀌므로 한 프로세스 안에서는 풀리지 않는다. 9단계에서 어긋나면 10~12단계와 브로커를 부르는 루프 없이 뜬다(§9.2). **이미 10단계를 지난 프로세스**에서 어긋나면(`broker_warmup`, `trading.resume`의 재확인) 대사·해소 루프가 다른 계좌로 원장을 고칠 수 있으므로, `on_mismatch`(조립 루트의 클로저, §8.2의 11행)가 `watchdog.exit_now(EXIT_WATCHDOG, "account_mismatch")`로 프로세스를 끝낸다. 다시 뜬 프로세스는 9단계에서 같은 불일치를 만나 제한된 모습으로 남는다. 상태(`KILLED{account_mismatch}`)는 종료 전에 원장에 있다.
4. 같은 계좌의 앱 키만 다시 발급했는데 저장된 방법이 `app_key`면 2번의 표에서 "다르다"가 된다(키 계열끼리의 비교). `KIWOOM_ACCOUNT_NO`를 넣고 재시작하면 계좌 계열로 다시 고정된다 — 절차는 §12.3의 `account_mismatch` 행.

## 7. W3-08 제어: 명령

### 7.1 `control/dispatcher.py`

```python
AUDIT_POLL_S: Final = 2.0;  LEDGER_BACKOFF_S: Final = 5.0

class DispatcherMode(StrEnum):
    STOPPED = "stopped"; RESTRICTED = "restricted"; FULL = "full"

class CommandDispatcher:
    def __init__(self, *, db: DatabasePort, commands: CommandRepo, audit: AuditRepo,
                 events: EventPublisher, clock: Clock, supervisor: Supervisor,
                 handlers: Mapping[str, CommandHandler], settings: Callable[[], TraderSettings],
                 trading_state: TradingStatePort, instance_id: str,
                 redact: Callable[[BaseException], str]) -> None: ...
    def set_mode(self, mode: DispatcherMode) -> None: ...
    def mode(self) -> DispatcherMode: ...
    def wake(self) -> None: ...                                   # 같은 프로세스의 삽입자가 부른다
    async def run(self) -> None: ...                              # 태스크 control.dispatcher (essential)
    async def recover(self, tx: Tx) -> CommandRecovery: ...       # 시작 5단계의 트랜잭션 안에서
    def stop_claiming(self) -> None: ...                          # T1
    async def drain(self, deadline_at: datetime) -> int: ...      # T6 직전. 취소한 처리 수
    async def interrupt_running(self, tx: Tx) -> CommandRecovery: ...   # T6의 트랜잭션 안에서
    def inflight(self) -> tuple[int, ...]: ...

class AuditWatcher:
    def __init__(self, *, db: DatabasePort, audit: AuditRepo, events: EventPublisher,
                 clock: Clock, interval_s: float = AUDIT_POLL_S) -> None: ...
    async def run(self) -> None: ...                              # 태스크 control.audit_watcher
```

#### 7.1.1 차선과 청구

| 차선 | 속하는 타입 | 동시 실행 |
|---|---|---|
| urgent | 우선순위 0(`trading.kill`, `trading.pause`) | 1 |
| long | `spec.long_running`(`report.export`, `backup.run`) | 1 |
| normal | 나머지 18종 | 1 |

kill·pause가 30초짜리 대사나 10분짜리 내보내기 뒤에 줄 서지 않게 하는 구조다. 한 바퀴:

1. `STOPPED`이거나 `stop_claiming()` 뒤면 5로.
2. 싼 읽기: `commands.page(CommandFilter(statuses=(PENDING,)), limit=1)`이 비면 5로(쓰기 트랜잭션을 0.25초마다 열지 않는다).
3. 한 트랜잭션(이 파일이 내는 `command.started`·`command.finished`는 전부 `NewEvent(subject=str(command.id), correlation=ids.command_correlation(command.id))`로 쓴다 — `GET /api/events?correlation=command:<id>`가 이 값으로 찾는다, 아키텍처 6.7절): `commands.expire_due(tx, tx.wall)`의 행마다 `command.finished(status=EXPIRED)` → `allowed` = (차선이 비어 있는 타입) ∩ (`RESTRICTED`면 `RESTRICTED_COMMAND_TYPES`) → 비어 있지 않으면 `commands.claim_next(tx, allowed, instance_id)` → 청구했으면 `command.started`.
4. 청구했으면 차선을 채우고 `supervisor.launch(f"control.cmd:{id}", self._execute(cmd))`, 곧바로 2로(다른 차선).
5. `clock.wait_for(깨움.wait(), CONTROL_COMMAND_POLL_INTERVAL_S)`(0.25초). 제한 시간은 정상 경로다.

만료 처리(3의 앞부분)는 제한 모드에서도 한다 — 시작 중에 들어온 TTL 30초짜리 `trading.resume`이 14단계에서 뒤늦게 실행되지 않게.

#### 7.1.2 실행과 결과 매핑 (`_execute`)

1. `spec = command_spec(type)`, 출처가 `spec.sources`에 없으면 `rejected(invalid_payload)`, `payload = parse_command_payload(type, cmd.payload)`.
2. `timeout = spec.timeout_s` 또는 (`long_running`이면 `CONTROL_LONG_COMMAND_TIMEOUT_S`(600), 아니면 `CONTROL_COMMAND_TIMEOUT_S`(30)). `deadline_at = clock.now() + timeout`.
3. `log_context(command_id=id, component="control")` 안에서 `result = await clock.wait_for(handlers[type](HandlerCall(cmd, payload, deadline_at)), timeout)`.
4. 매핑:

| 처리기의 결말 | `status` | `error_code` | `result` 열 | 로그 |
|---|---|---|---|---|
| `CommandResult` 반환 | `succeeded` | — | `dump_command_result(type, result)` | INFO |
| `CommandRejected(code, detail)` | `rejected` | `code` | `{"detail": detail}` 또는 null | INFO |
| `IllegalTransition` | `rejected` | `state_forbidden` | `{"detail": {"state", "reasons", "version"}}` | INFO |
| `StaleStateError` | `rejected` | `expectation_failed` | `{"detail": {"current": …}}`(현재 값) | INFO |
| `NotFound` | `rejected` | `not_found` | null | INFO |
| `BrokerError` | `failed` | `broker_unavailable` | null | WARNING |
| `TimeoutError` | `failed` | `timeout` | null | WARNING |
| 그 밖의 `Exception` | `failed` | `handler_error` | null | ERROR `command_failed` |
| `CancelledError` | (기록하지 않고 다시 던진다 — T6·다음 시작의 5단계가 `failed(interrupted)` 또는 재대기로 닫는다) | | | |

`error_message`는 `safe_message_ko`(우리 예외) 또는 `redact(exc)`이고 200자로 자른다(`ShortText`). `redact`는 `Redactor.redact_exception(limit=200)`이다. 실패·거부의 `result`는 결과 모델이 아니다(가정 A-API-3).

5. 한 트랜잭션: `commands.finish(...)` → True일 때만 `command.finished` + (출처가 `telegram`·`cli`·`system`이면) `audit.append(AuditEntry(at=tx.wall, actor, source, action=AUDIT_ACTION_COMMAND_PREFIX + type, outcome, command_id))`(상수는 `core.models_ops`). `outcome`: `succeeded` → `OK`, `rejected` → `DENIED`, 그 밖 → `ERROR`. 대시보드 명령의 감사 행은 api가 삽입 때 쓴다(가정 A-API-4).
6. `finally`: 차선을 비우고 깨운다.

디스패처 자신의 쓰기가 `LedgerUnavailableError`면 `trading_state.halt(LEDGER_FAULT, "dispatcher")` 후 `LEDGER_BACKOFF_S`를 쉰다(루프는 죽지 않는다). 루프가 예기치 않게 죽으면 Supervisor가 되살리고, 10분에 5번이면 종료 코드 70이다(§3.3).

#### 7.1.3 복구·종료

- `recover(tx)`(5단계): `commands.requeue_or_fail_running(tx, RERUN_ON_RESTART_TYPES)` → `failed`가 된 id마다 `command.finished(status=FAILED, error_code=INTERRUPTED)` → `commands.expire_due(tx, tx.wall)`의 행마다 `command.finished(EXPIRED)`. 재대기된 kill·pause는 6단계의 제한 모드가 곧바로 다시 청구한다.
- `stop_claiming()`(T1): 새 청구를 멈춘다. 돌고 있는 처리는 계속된다.
- `drain(deadline_at)`(T6 직전): 돌고 있는 `control.cmd:*`를 기한까지 기다리고 남은 것은 취소한다. 주문 POST는 처리기가 취소돼도 끝까지 간다(포트의 계약).
- `interrupt_running(tx)`(T6): `recover`와 같은 저장소 호출·같은 이벤트(만료 처리 제외). kill·pause는 다음 시작에서 다시 실행되도록 재대기된다.

#### 7.1.4 AuditWatcher

1. 부팅 시 커서 = `audit.max_id()`(내려가 있던 동안의 로그인은 알리지 않는다. kv 키를 늘리지 않는다).
2. `interval_s`마다 `audit.after(cursor, 200)`. 출처가 `dashboard`인 행만 본다.

| `AuditEntry.action` | 이벤트 |
|---|---|
| `login` | `security.dashboard_login(username = actor에서 "dashboard:" 뒤(이름이 틀린 시도는 `unknown`), ok = outcome is OK, ip)` |
| `login_lockout` | `security.dashboard_lockout(ip, until = detail["until"])` |

3. 한 묶음의 이벤트를 한 트랜잭션에 쓰고, 커밋 뒤 커서를 올린다. `action`·`outcome`·`actor`·`detail`의 글자는 `api.md` 7.5절의 표가 정한다(가정 A-API-5). 코드에서는 글자 대신 `core.models_ops`의 상수 `AUDIT_ACTION_LOGIN`·`AUDIT_ACTION_LOGIN_LOCKOUT`·`AUDIT_ACTION_LOGOUT`·`AUDIT_ACTION_COMMAND_PREFIX`를 쓴다(§7.1.2의 5번도 같다). 모르는 `action`의 행과 `detail`이 기대한 모양이 아닌 행은 건너뛴다(이벤트 없음, `DEBUG` 로그).

### 7.2 `control/handlers.py`

```python
EXPORT_MAX_DAYS: Final = 92;  MANUAL_INTENT_TTL_S: Final = 120;  RUN_JOB_WAIT_S: Final = 20.0
PAUSE_ENFORCE_WAIT_S: Final = 5.0                   # trading.pause가 집행을 기다리는 상한
MANUAL_EXIT_RETRY_S: Final = 2.0;  REPLY_MARGIN_S: Final = 5.0      # 아래 A. 명령 기한보다 먼저 답하려고 남기는 시간

# 같은 웨이브의 W3-07이 구현하지만 이 파일은 그 구체 클래스를 import하지 않는다(아키텍처 4.4절, 부록 A 규칙 2)
class EnforceResult(Protocol):                      # 읽기 전용 @property 여섯: EnforceOutcome(§6.1.1)이 만족한다
    state: TradingState; cancel_requested: int; cancel_confirmed: int
    cancel_pending: int; orders_left: int; deferred: bool
class TradingStateOps(TradingStatePort, Protocol):
    async def enforce(self, *, deadline_at: datetime | None = None) -> EnforceResult: ...
class RuntimeSettingsOps(Protocol):
    async def set(self, key: str, value: JsonPlain, *, expect_version: int, actor: str,
                  command_id: int | None = None) -> SettingsSetResult: ...
class AccountCheckLike(Protocol):                   # 읽기 전용 @property
    ok: bool
class AccountGuardLike(Protocol):
    async def verify(self) -> AccountCheckLike: ...
    def last(self) -> AccountCheckLike | None: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class HandlerDeps:
    settings: Callable[[], TraderSettings]; clock: Clock; db: DatabasePort; events: EventPublisher
    supervisor: Supervisor; safe_mode: Callable[[], bool]; broker_allowed: Callable[[], bool]   # §8.1
    trading_state: TradingStateOps; runtime_settings: RuntimeSettingsOps; account_guard: AccountGuardLike
    calendar: MarketCalendarPort; broker: BrokerPort; reconciler: ReconcilerPort; portfolio: PortfolioPort
    intents: IntentSink; orders: OrderExecutionPort; approvals: ApprovalPort; cycle: CyclePort
    scheduler: SchedulerPort; reporting: ReportingPort; maintenance: MaintenancePort; notifier: NotifierPort
    account_repo: AccountRepo; approval_repo: ApprovalRepo; intent_repo: IntentRepo
    reference: ReferenceRepo; audit: AuditRepo; notification_repo: NotificationRepo

@dataclass(frozen=True, slots=True)
class HandlerCall:
    command: CommandRecord; payload: CommandPayload; deadline_at: datetime

CommandHandler = Callable[[HandlerCall], Awaitable[CommandResult]]
def build_handlers(deps: HandlerDeps) -> Mapping[str, CommandHandler]: ...   # 키 = COMMAND_CATALOGUE의 21종 전부
```

처리기는 포트와 위의 Protocol만 부른다. 거절은 `CommandRejected(code, detail=…)`로 던지고 나머지 예외는 디스패처의 매핑(§7.1.2)에 맡긴다. 아래에서 `a = command.actor`, `id = command.id`, `st = trading_state.current()`, `now = clock.now()`, `sess = calendar.session(timeutil.trade_date_of(now))`. "주문 가능 시각" = `sess is not None and sess.orders_allowed(now)`.

- **캘린더가 없을 때**: `calendar.session`·`calendar.phase`의 `CalendarMissing`은 처리기가 잡아 `sess = None`, 단계는 `CONTINUOUS`가 아닌 것으로 본다. 둘 다 `market_closed`가 된다(`handler_error`가 아니다).
- **[B]** = 브로커에 닿는 명령의 전제: `broker_allowed()`가 거짓이면(안전 모드, 계좌 불일치) `precondition_failed`, `detail = {"why": "safe_mode" | "account_mismatch"}`(`safe_mode()`가 참이면 앞의 것). 그런 시작에서는 어떤 명령도 브로커를 부르지 않는다(I-10).

| 타입 → 결과 모델 | 전제 (위에서부터, 실패 시 오류 코드) | 동작 |
|---|---|---|
| `trading.kill` → `KillResult` | 없음(모든 상태, 제한 모드) | `apply(KILL, OPERATOR_KILL, a, detail=reason_text)` → `out = await enforce(deadline_at=deadline_at − REPLY_MARGIN_S)` → `KillResult(state=out.state, cancel_requested=…, cancel_confirmed=…, cancel_pending=…, orders_left=…, deferred=…)`(여섯 값을 `out`에서 그대로 옮긴다). 취소를 보낼 수 없던 kill도 **성공한 명령**이고 `deferred`·`orders_left`가 남은 일을 말한다(§6.1.6이 되는 대로 다시 한다). 재실행돼도 멱등 |
| `trading.pause` → `StateResult` | 없음 | `apply(PAUSE, OPERATOR, a, detail=reason_text)` → `enforce(deadline_at=min(deadline_at − REPLY_MARGIN_S, now + PAUSE_ENFORCE_WAIT_S))` → 현재 상태(`HALTED`·`KILLED`에서는 그 상태 그대로). 기한이 짧은 까닭: `HALTED`의 취소나 reset이 넘긴 미결 취소가 확인되지 않은 동안에도 pause는 곧 끝나야 한다 — urgent 차선은 하나씩 돌므로 뒤이은 kill이 그만큼 늦어진다. 남은 취소는 효과 루프가 잇는다 |
| `trading.resume` → `StateResult` | (1) `expect_version != st.version` → `expectation_failed` (2) `HALTED`·`KILLED` → `state_forbidden`; `RUNNING` → 멱등 성공 (3) **[B]** (4) `broker.ensure_session()` 실패 → `failed(broker_unavailable)` (5) `account_guard.verify().ok`가 거짓 → `precondition_failed` (6) `reconciler.run(FULL, COMMAND)`를 **언제나 한 번** 새로 실행하고 그 결과가 `CLEAN`·`HEALED`가 아니면 `precondition_failed`(`detail.reconcile`). 앞선 대사의 결과는 쓰지 않는다: 주기·이벤트 대사는 확인을 기다리는 보유 차이가 남아도 `CLEAN`으로 끝나고, 명령이 부른 대사만 판정까지 간다(`execution.md` 7.3절 8단계) | `apply(RESUME, None, a, expect_version=…)` |
| `trading.reset` → `StateResult` | (1) 버전 → `expectation_failed` (2) `HALTED`·`KILLED`가 아니면 `state_forbidden` (3) `set(ack_reasons) != set(st.reasons)` → `precondition_failed`(`detail.reasons` = 현재 사유) (4) 사유에 `account_mismatch`가 있는데 `account_guard.last()`가 None이거나 `ok`가 거짓 → `precondition_failed`(`detail.why = "account_mismatch"`) — 키를 고치고 재시작해 지문이 맞은 뒤에만 지울 수 있다 | `apply(RESET, None, a, expect_version=…)` → 감사 행 `action="ack:trading.reset"`, `detail={"from", "reasons"}`(별도 트랜잭션, 실패는 `WARNING`) → `PAUSED`. kill이 미뤄 둔 취소가 있으면 이 커밋 뒤 효과 루프가 실행한다(§6.1.6) |
| `trading.flatten` → `IntentIdsResult` | (1) `not permits(EXIT_MANUAL)`(`KILLED` 포함) → `state_forbidden` (2) **[B]** (3) 주문 가능 시각이 아니면 `market_closed` (4) `scope=symbol`인데 그 종목의 열린 포지션도 살아 있는 `ENTRY` 주문도 없으면 `not_found` | 대상 종목 = 열린 포지션(`portfolio.positions()`)의 종목 ∪ 살아 있는 `ENTRY` 주문의 종목(`scope=symbol`이면 그 종목 하나). `scope=all`이면 먼저 `intents.cancel_open(IntentFilter(purposes=(ENTRY,)), OPERATOR_CANCEL)`. 종목마다 아래 A를 `asyncio.TaskGroup` 하나에서 동시에 → `IntentIdsResult(intent_ids=(진행 중인 의도 id들), skipped={종목: 사유})`. **거절된 의도는 `intent_ids`에 넣지 않는다**(운영자가 "전부 팔리는 중"으로 읽는다). 대상이 없으면 둘 다 빈 값으로 성공 |
| `order.cancel` → `CancelResult` | **[B]**, `not permits_cancel()` → `state_forbidden` | `orders.cancel(order_id, CancelReason.OPERATOR)` |
| `order.cancel_all` → `CancelAllResult` | (의도 취소 뒤) **[B]**, `not permits_cancel()` → `state_forbidden`. 둘 다 `detail.intents_canceled`를 더한다 | `intents.cancel_open(F, OPERATOR_CANCEL)` → `orders.cancel_all(G, CancelReason.OPERATOR, deadline_at=min(deadline_at − REPLY_MARGIN_S, now + EXEC_CANCEL_ALL_DEADLINE_S))`. `scope=entries`면 `F = IntentFilter(purposes=(ENTRY,))`, `G = OrderFilter(purposes=(ENTRY,))`; `all`이면 둘 다 빈 필터(보호 청산 주문도 취소되고 보호 청산 서비스가 다시 무장한다) |
| `order.manual_exit` → `ManualExitResult` | (1) `TRADING_MANUAL_ORDERS_ENABLED`가 거짓 → `disabled` (2) `not permits(EXIT_MANUAL)` → `state_forbidden` (3) **[B]** (4) 주문 가능 시각이 아니면 `market_closed` (5) 열린 포지션이 없으면 `not_found` | 아래 A를 한 번(초안은 C). 사유가 `already_exiting`·`preempt_unconfirmed`·`blocked`면 `precondition_failed`(`detail.why` = 사유), `no_position`이면 `not_found`, 그 밖에는 `ManualExitResult(intent_id, state=(await intent_repo.get(intent_id)).state)` — 수량 초과 같은 게이트의 거절(`RISK_REJECTED`)과 브로커의 거절은 결과에 상태로 실린다 |
| `order.resolve_unknown` → `ResolveUnknownResult` | **[B]** | `orders.resolve_unknown(order_id, action, broker_order_no)`. `StaleStateError` → `precondition_failed`(`detail.order_state`), `NotFound`·`BrokerError`는 매핑 표대로 |
| `approval.decide` → `ApprovalDecideResult` | payload는 둘 중 하나다(core가 검사한다). **`approval_id`**(대시보드): `approval_repo.get(approval_id)` — nonce는 보지 않는다(API가 nonce를 내보내지 않으므로 요구하면 모든 대시보드 승인이 거절된다). **(`approval_no`, `nonce`)**(Telegram): `approval_repo.get_by_no(approval_no)`의 `nonce`가 받은 값과 **같아야** 한다(8자 16진수 전체. 앞부분 비교가 아니다). 행이 없거나 nonce가 다르면 `not_found` | `approvals.decide(row.approval_id, verdict, a, note)`. `StaleStateError` → `precondition_failed`(`detail.status` = 현재 상태) |
| `agent.run_now` → `RunNowResult` | (1) `KILLED` → `state_forbidden` (2) `calendar.phase(now) is not CONTINUOUS` → `market_closed` (3) **[B]** | `supervisor.launch(f"control.run_now:{id}", cycle.run_cycle(RunKind.MANUAL, ids.manual_slot(id)))` — 사이클(최대 `AGENT_CYCLE_DEADLINE_S`)을 기다리지 않고 `RunNowResult(ids.run_id(trade_date, RunKind.MANUAL, ids.manual_slot(id)))` |
| `settings.set` → `SettingsSetResult` | §6.2.3 | `runtime_settings.set(key, value, expect_version=…, actor=a, command_id=id)` |
| `calendar.set_day` → `CalendarSetDayResult` | `date < 오늘` → `precondition_failed`(지난 날은 고치지 않는다). `date.year`가 `reference.calendar_years()`에 없어도 `precondition_failed`(연도 행은 `calendar import`만 만든다 — `storage.md` 7.4절) | 한 트랜잭션: `reference.set_market_day(tx, MarketDay(…), a)` + `market.calendar_changed` → `calendar.reload()` → `scheduler.replan(date)` → 현재가 `HALTED`이고 `auto_release_kind(reasons) is CALENDAR_ROW`이며 오늘의 캘린더가 이제 있으면 `apply(AUTO_RELEASE, None, a)` |
| `symbol.block` → `SymbolBlockResult` | 없음 | 한 트랜잭션: `account_repo.set_block(tx, SymbolBlock(symbol, reason=OPERATOR, scope, note, created_at=tx.now))`. True면 `risk.symbol_block_changed(active=True)`. 이미 있고 `scope`가 다르면 `clear_block` + `set_block` + 이벤트 2건. `active=True` |
| `symbol.unblock` → `SymbolBlockResult` | `OPERATOR` 차단이 없는데 다른 사유의 활성 차단이 있으면 `precondition_failed`(`detail.reasons`) | 한 트랜잭션: `account_repo.clear_block(tx, symbol, OPERATOR, a, tx.now)` + 이벤트(`active=False`). `active` = 그 종목에 다른 활성 차단이 남았는가. payload의 `scope`는 쓰지 않는다 |
| `reconcile.run` → `ReconcileRunResult` | **[B]** | `run = reconciler.run(scope, ReconcileTrigger.COMMAND)` → `(run.outcome, run.diffs)`. `FAILED`도 **성공한 명령의 결과**다(가정 A-PRT-1) |
| `reconcile.resolve_diff` → `ResolveDiffResult` | `account_repo.diff(diff_id)`가 없으면 `not_found`. 이미 닫혔으면 `resolved=False`로 성공 | 아래 D |
| `scheduler.run_job` → `RunJobResult` | `job_id not in MANUAL_JOB_IDS` → `invalid_payload` | `t = supervisor.launch(f"control.run_job:{id}", scheduler.run_job(job_id, MANUAL, slot=ids.manual_slot(id)))` → `clock.wait_for(asyncio.shield(t), min(RUN_JOB_WAIT_S, 남은 시간 − REPLY_MARGIN_S))`. 끝났고 `skipped(overlap)`이면 `rejected(job_running)`, 그 밖에는 `(run_key, status)`. 안 끝났으면 `(run_key, RUNNING)`으로 성공(작업은 계속 돌고 끝은 `scheduler.job_finished`가 알린다) |
| `report.export` → `ExportResult` | `date_from > date_to` 또는 기간이 `EXPORT_MAX_DAYS` 초과 → `invalid_payload` | `reporting.export(date_from, date_to, a)` → 산출물 id들 |
| `backup.run` → `BackupResult` | 없음 | `maintenance.backup(a)` → `artifact.id` |
| `notify.test` → `NotifyTestResult` | 없음(제한 모드 가능) | 한 트랜잭션: `n = notifier.enqueue(tx, NotificationDraft(kind="test", dedupe_key=f"test:{id}", text_html=f"[{profile}] 알림 시험 #{id}", expires_at=now + 60초))`. `n == 0` → `disabled`. id는 `notification_repo.by_dedupe_key(첫 대상 chat_id, dedupe_key)` |

A. **수동 청산의 절차**(한 종목. `trading.flatten`과 `order.manual_exit`이 함께 쓴다). 진입·재량 주문을 비키게 하는 것은 청산을 시작한 쪽이다(아키텍처 7.5절 3단계, `risk.md` 4절 S06): 게이트는 그것 때문에 거절하지 않지만, 남아 있으면 실행의 사전 확인이 `BLOCKED`로 돌려보내고, 같은 `intent_id`는 한 번만 판정받는다 — 그래서 **길을 비운 뒤에만** 제안한다. `limit = deadline_at − REPLY_MARGIN_S`.

1. **이미 청산 중인가**: `live = await orders.live_orders(symbol)`, `opened = await intent_repo.open_intents(IntentFilter(symbol=symbol))`. 목적이 `EXIT_PROTECTIVE`·`EXIT_EOD`·`EXIT_MANUAL`인 것이 하나라도 있으면 사유 `already_exiting`으로 끝(새로 내지 않는다 — 아키텍처 7.5절 3단계).
2. **선점**: `intents.cancel_open(IntentFilter(symbol=symbol, purposes=(ENTRY, EXIT_DISCRETIONARY)), IntentReason.OPERATOR_CANCEL)` → `live`의 주문마다 `clock.wait_for(orders.cancel(o.id, CancelReason.PREEMPT), EXEC_PREEMPT_CONFIRM_TIMEOUT_S)`(`TimeoutError`는 삼킨다. 취소는 실행 쪽에서 계속 간다).
3. 1의 두 조회를 다시 한다. 남은 것이 있으면 `reconciler.request(ReconcileScope.ORDERS)` 뒤 `MANUAL_EXIT_RETRY_S`를 쉬고 1부터 다시. `limit`이 지났으면 사유 `preempt_unconfirmed`로 끝.
4. **포지션을 다시 읽는다**: 선점한 진입이 일부 체결됐으면 그 수량도 판다. 보유가 없으면 사유 `no_position`으로 끝(`flatten`은 이 사유를 `skipped`에 싣지 않는다 — 팔 것이 없다).
5. `[p] = await intents.propose([초안])`: `RISK_REJECTED` → 사유 = `p.reason_code`(거절을 정한 규칙의 id. 예: `S08`. None이면 `risk_rejected`). 단, `S06`은 1과 5 사이에 보호·마감 청산이 먼저 나갔다는 뜻이므로 `already_exiting`으로 적는다 / `SHADOWED`(종이 모드) → 의도 id로 끝 / `APPROVED` → 6 / 그 밖 → 사유 = 상태 값의 소문자.
6. `await orders.submit(p.intent_id)`(기본 대기 `EXEC_SUBMIT_WAIT_S`): `SUBMITTED`·`PENDING`·`UNKNOWN`·`ALREADY_HANDLED` → 의도 id로 끝(진행 중) / `REJECTED`·`NOT_SENT` → 사유 `rejected`·`not_sent` / `BLOCKED` → `MANUAL_EXIT_RETRY_S` 뒤 **같은 의도**를 다시 제출한다. `limit`이 지나면 `intents.cancel_open(IntentFilter(symbol=symbol, purposes=(EXIT_MANUAL,)), IntentReason.OPERATOR_CANCEL)`로 그 의도를 닫고(아무도 다시 내지 않는 의도가 남으면 보호 청산과 다음 명령을 막는다) 사유 `blocked`.

`flatten`에서는 종목 하나의 예외(`CancelledError` 제외)를 그 코루틴 안에서 잡아 사유 `error`로 바꾸고 `ERROR flatten_symbol_failed`를 남긴다 — 한 종목의 실패가 다른 종목의 청산을 막지 않는다. `order.manual_exit`은 예외를 그대로 올린다.

B. **flatten 초안**: `IntentDraft(intent_id=ids.flatten_intent_id(id, symbol), source=MANUAL, purpose=EXIT_MANUAL, symbol, side=SELL, requested_qty=None, price_style=EXIT_URGENT, valid_until=min(now + MANUAL_INTENT_TTL_S, sess.last_order_at), position_id=…, rationale_ko=f"운영자 전량 청산 명령 #{id}")`.

C. **manual_exit 초안**: B와 같되 `intent_id=ids.manual_intent_id(id)`, `requested_qty=payload.qty`(null = 전량), `price_style` = `urgency`가 `normal`이면 `EXIT_NORMAL`, `urgent`면 `EXIT_URGENT`, `rationale_ko=f"운영자 수동 청산 명령 #{id}"`. 수동 **매수**의 코드 경로는 없다.

D. **resolve_diff**(한 트랜잭션, `diff = account_repo.diff(diff_id, tx)`):

1. `account_repo.resolve_diff(tx, diff_id, by=a, at=tx.now)`.
2. 차이 코드에 대응하는 자동 차단 사유 `R`: `FOREIGN_ORDER`, `POSITION_MISMATCH`, `UNEXPECTED_POSITION`, `SIDE_MISMATCH`, `FILL_EXCESS`는 같은 이름의 `SymbolBlockReason`. 그 밖의 코드(`ORDER_MISMATCH`, `FILL_GAP`, `CASH_DIFF`)와 `symbol`이 없는 차이는 여기서 끝.
3. 같은 `(code, symbol)`의 열린 차이가 더 있으면(`account_repo.open_diffs(code=…, symbol=…, tx=tx)`) 차단을 건드리지 않는다.
4. `action=accept_broker`: `clear_block(tx, symbol, R, a, tx.now)` → 풀렸으면 `risk.symbol_block_changed(reason=R, active=False)`.
5. `action=keep_block`: 자동 차단 `R`을 풀고 **같은 범위의 `OPERATOR` 차단으로 바꾼다**(`set_block(SymbolBlock(reason=OPERATOR, scope=기존 범위, note=f"diff {diff_id}: {note}"))`, 이벤트 2건). 차이는 닫히고 종목은 계속 막히며, 나중에 `symbol.unblock`으로 풀 수 있다(자동 사유의 차단은 운영자가 직접 풀 수 없으므로 이 변환이 없으면 막다른 길이 된다).

이 명령은 거래 상태의 사유(`reconcile_mismatch` 등)를 바꾸지 않는다. 사유는 `trading.reset`으로만 지운다.

## 8. W4-01 조립 루트

여러 영역의 구체 클래스를 import하는 곳은 `app/trader.py`와 `app/api_main.py`뿐이다(아키텍처 4.3절 규칙 6). W4에서 만들므로 각 구체 클래스의 생성자와 영역 안의 조립 순서는 **그 영역 문서의 조립 절과 병합된 코드가 기준**이고(§8.2의 "원본" 열), 이 절은 영역 사이의 배선 순서·늦은 결합·덮어쓰기·lifecycle에 내놓는 표면을 정한다.

### 8.1 `app/trader.py`의 공개 표면

```python
SIM_DAY_START: Final = time(8, 20)              # 배속 시계(dev, trader)의 시작 시각(KST). sim day의 시작과 같다

@dataclass(frozen=True, slots=True, kw_only=True)
class TraderOverrides:
    clock: Clock | None = None;  wall: WallClock | None = None
    ids: IdFactory | None = None;  rng: Rng | None = None
    http_transport: object | None = None        # broker.md의 HttpTransport(시뮬레이터·가짜 전면)
    ws_connector: WsConnector | None = None
    telegram_transport: object | None = None
    decision_model: DecisionModel | None = None # 공급자 모델만 대체한다(차단기·규칙 모델은 그대로 감싼다)
    hold: Callable[[], AbstractAsyncContextManager[None]] | None = None   # agent.md의 HoldFn. 프로덕션은 None
    connect: Callable[..., object] | None = None    # vtime.tracked_sqlite.tracked_connect
    watchdog: WatchdogLike | None = None
    scheduler_autorun: bool | None = None
    lifecycle: AppLifecycle | None = None

@dataclass(frozen=True, slots=True)
class LoopSpec:
    name: str; factory: Callable[[], Coroutine[Any, Any, None]]
    stage: int                                  # 이 시작 단계에서 띄운다(6, 7, 11, 13)
    restart: bool = True; essential: bool = False
    needs_broker: bool = False                  # True면 broker_allowed()가 거짓인 시작에서는 띄우지 않는다(§9.2)

@dataclass(frozen=True, slots=True)
class StepReport:
    name: str; ok: bool; elapsed_ms: int; error: str | None = None
@dataclass(frozen=True, slots=True)
class ShutdownReport:
    reason: str; clean: bool; elapsed_ms: int; steps: tuple[StepReport, ...]   # clean = 모든 단계가 ok

class AppLifecycle(Protocol):
    async def start(self) -> None: ...
    async def wait_started(self, timeout_s: float | None = None) -> bool: ...
    async def shutdown(self, reason: str = "requested") -> ShutdownReport: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class AppOps:                                   # 포트에 없는 수명주기 동작. 조립 루트가 클로저로 채운다.
                                                # open_ledger·subscribe_bus는 한 번만, 나머지는 다시 불러도 된다
    open_ledger: Callable[[], Awaitable[None]]            # 2단계. Raises: SchemaMismatchError, ConfigError
    close_ledger: Callable[[], Awaitable[None]]           # T11
    cleanup_tx: Mapping[str, Callable[[Tx], Awaitable[int | None]]]   # 5단계의 영역별 정리(§8.2 끝)
    subscribe_bus: Callable[[], None]                     # 6단계. 서비스들의 버스 구독 전부(§8.2 끝)
    telegram_check: Callable[[], Awaitable[bool]]         # 7단계 getMe
    open_checkpoints: Callable[[], Awaitable[bool]]       # 8단계. False = 에이전트 disabled
    close_checkpoints: Callable[[], Awaitable[None]]      # T11
    before_stream: Callable[[], Awaitable[None]]          # 11단계, realtime.start 앞(체결 수신 준비)
    start_marketdata: Callable[[], Awaitable[None]]       # 11단계, realtime.start 뒤(감시 계획: 보유 종목 먼저)
    start_services: Callable[[], Awaitable[None]]         # 13단계(취소·해소·대사 서비스의 start)
    stop_poller: Callable[[], Awaitable[None]]            # T1
    stop_accepting_orders: Callable[[], None]             # T1
    drain_order_posts: Callable[[datetime], Awaitable[int]]   # T4. 반환 = 기한에 남은 수
    freeze_orders: Callable[[], Awaitable[int]]           # T6. 반환 = UNKNOWN으로 돌린 수(자기 내구성 트랜잭션)
    close_clients: Callable[[], Awaitable[None]]          # T9 중 포트에 없는 것(ModelSet, Telegram 송신기)

@dataclass(kw_only=True)
class TraderApp:
    settings: TraderSettings; overrides: TraderOverrides; instance_id: str
    clock: Clock; wall: WallClock; pacer: Clock; ids: IdFactory; redactor: Redactor
    supervisor: Supervisor; watchdog: WatchdogLike; lock: ProcessLock; heartbeat: HeartbeatWriter
    db: DatabasePort; bus: EventBus; events: EventPublisher
    commands: CommandRepo; ops_repo: OpsRepo; heartbeats: HeartbeatRepo
    notification_repo: NotificationRepo; approval_repo: ApprovalRepo
    trading_state: TradingStateService; runtime_settings: RuntimeSettingsService
    system_guard: SystemGuard; account_guard: AccountGuard
    dispatcher: CommandDispatcher; runner: JobRunner; driver: SchedulerDriver
    calendar: MarketCalendarPort; parts: BrokerParts; broker: BrokerPort; realtime: RealtimePort
    sinks: RealtimeSinks
    sim: SimKiwoom | None                        # 아래 전송 선택 (c)일 때만. 수명주기가 펌프를 띄우고 멈춘다
    market_data: MarketDataPort; reconciler: ReconcilerPort; intents: IntentSink
    orders: OrderExecutionPort; stops: ProtectiveStopsPort; run_control: RunControlPort
    notifier: NotifierPort; models: ModelSet
    loops: tuple[LoopSpec, ...]; ops: AppOps
    safe_mode: bool                              # lifecycle 3단계가 정한다(가변 필드는 이것과 agent_enabled뿐)
    agent_enabled: bool                          # 8단계가 False로 바꿀 수 있다
    def broker_allowed(self) -> bool: ...        # 이 프로세스가 브로커를 불러도 되는가(아래)
    async def start(self) -> None: ...           # lifecycle.start()로 위임
    async def wait_started(self, timeout_s: float | None = None) -> bool: ...
    async def shutdown(self, reason: str = "requested") -> ShutdownReport: ...

def build_trader_app(settings: TraderSettings, overrides: TraderOverrides | None = None) -> TraderApp: ...
def build_inproc_sim(settings: TraderSettings, *, clock: Clock,
                     overrides: TraderOverrides | None = None) -> SimKiwoom | None: ...   # (c)가 아니면 None
def build_broker_stack(settings: TraderSettings, *, clock: Clock, rng: Rng, redactor: Redactor,
                       db: DatabasePort, kv: KvRepo, events: EventPublisher, broker_log: BrokerLogRepo,
                       orders: OrderRepo, tasks: Supervisor, sim: SimKiwoom | None = None,
                       overrides: TraderOverrides | None = None) -> BrokerParts: ...
def build_offline_tools(settings: TraderSettings, overrides: TraderOverrides | None = None, *,
                        lock_held: bool = True) -> OfflineTools: ...
```

- `build_trader_app`은 **동기이고 I/O를 하지 않는다**: 소켓·원장·실행 디렉터리를 열지 않고(읽는 것은 패키지에 든 시드 JSON과 시나리오 TOML뿐이다), 태스크를 띄우지 않고, **버스를 구독하지 않는다**. `kiwoom-agent trader`는 이벤트 루프가 생기기 전에 이 함수를 부르고(§10.1) `sim day`와 harness는 루프 안에서 부르는데, 구독이 여기 있으면 한쪽에서는 소비 태스크가 바로 뜨고 다른 쪽에서는 첫 발행까지 미뤄지며(`storage.md` 6.2절), 어느 쪽이든 2~5단계의 이벤트가 아직 복구되지 않은 서비스를 깨운다. 구독은 전부 `AppOps.subscribe_bus`(6단계)에 모은다. 여는 일은 전부 lifecycle 단계다(가정 A-STO-1: 저장소·클라이언트 생성자는 I/O 없음). `ConfigError`만 낸다(시나리오 오류 `ScenarioError`도 그 하위 클래스다).
- **`broker_allowed()`** = `not self.safe_mode and (chk := self.account_guard.last()) is not None and chk.ok`. 9단계의 계좌 확인이 끝나기 전, 안전 모드(I-10), 계좌 불일치에서 거짓이다. 브로커에 닿는 길은 전부 이 **한** 술어를 본다: 9~11단계의 건너뛰기와 `needs_broker` 루프(§9.2), 작업 게이트 G6과 따라잡기(§4.2.3, §5.3), 명령의 전제 **[B]**(§7.2), kill의 취소(§6.1.6), 종료 T3(§9.3). 조립 중의 클로저는 부를 때 찾는다(`lambda: app.broker_allowed()`).
- `TraderApp.start/wait_started/shutdown`은 `overrides.lifecycle`이 있으면 그것으로, 없으면 `importlib.import_module("kiwoom_agent.app.lifecycle").TraderLifecycle(self)`(처음 쓸 때 한 번 만든다)로 위임한다. W4-01이 W4-02보다 먼저 만들어지므로 정적 import를 두지 않는다(`lifecycle.py`는 `trader.py`를 정적으로 import한다).
- `wait_started(timeout_s)`: 14단계에 닿으면 True. `timeout_s`(기본 `SYSTEM_STARTUP_TIMEOUT_S`, 업무 시계)가 먼저 지나거나 종료가 시작되면 False — 그때도 9단계의 재시도는 계속된다(가상 하루와 harness가 "시작 실패"를 판정하는 값이다. `testing.md` 가정 O-3).
- `build_broker_stack`: `KIWOOM_BROKER_IMPL`이 `kiwoom`이면 `broker.kiwoom.rest.build_kiwoom_broker`, `kit`이면 `broker.starterkit.adapter.build_kit_broker`를 `broker.md` 8.7절의 인자로 부르고 그 `BrokerParts`를 **그대로** 돌려준다(`tasks=tasks`, `redactor=redactor`, `orders=orders`(원장의 주문 저장소 — 조회 모양이 종목별인 환경에서 쓴다), `transport`·`ws_connector`는 아래 규칙). 다른 문서가 `BrokerStack`이라고 부르는 것이 이 `BrokerParts`다(`broker`, `realtime`, `runner`, `token_store`, `visibility`, `aclose`, `health()`, `order_interval_ms`를 같은 이름으로 갖는다. 옮겨 담지 않는다). 전송의 선택: (a) `overrides.http_transport`·`ws_connector`가 있으면 그것 (b) 없고 `KIWOOM_ENV=sim`이며 `KIWOOM_REST_BASE_URL`과 `KIWOOM_WS_URL`이 **둘 다** 설정돼 있으면 `None`(그 루프백 주소의 시뮬레이터 서버에 실제 소켓으로 붙는다) (c) 없고 `KIWOOM_ENV=sim`이면(`dev`와 `sim`의 `trader`·`doctor`) **프로세스 안 시뮬레이터**: 부른 쪽이 `sim = build_inproc_sim(settings, clock=clock, overrides=overrides)`(= `sim.core.build_sim(settings, clock=clock)`)로 만든 것을 `sim=`으로 넘기고, 이 함수는 `sim.core.inproc_fronts(sim)`의 `(transport, ws_connector)`를 쓴다 (d) `mock`·`prod`는 `None`(실제 전송). `build_inproc_sim`은 (c)가 아니면 `None`이고, (c)인데 `sim`이 `None`이면 `build_broker_stack`이 `ContractError`를 낸다. `sim`의 import는 이 두 함수 안에서 한다(타입은 `TYPE_CHECKING`). `doctor`의 스택도 `cli.py`가 이 함수로 만든다 — 탐침이 프로덕션과 같은 조립을 탄다.
- **시뮬레이터의 펌프**(`simulator.md` 13.1절, 21절 A-06. 가정 A-SIM-1): (c)로 만든 `SimKiwoom`은 누가 `sim.run()`을 돌려야 시장이 움직인다. 돌리지 않으면 REST 응답만 나오고 틱·체결·WebSocket 프레임이 하나도 없다. trader에서는 `LoopSpec("sim.pump", sim.run, stage=7, restart=False, essential=True)`이고, 첫 브로커 호출(9단계) 전에 `await sim.wait_started()`, 종료에서는 브로커 스택을 닫은 뒤 `sim.stop()`이다(§9.2, §9.3). `sim.run()`은 한 번만 부를 수 있어 다시 띄우지 않고, 죽으면 `on_fatal`로 프로세스가 끝난다. `doctor`는 같은 일을 `tools.supervisor`로 한다(§10.1). (a)의 전송 덮어쓰기(가상 하루·harness)에서는 `TraderApp.sim`이 `None`이고 펌프는 그 호출자가 돌린다(`sim.core.running`).
- `OfflineTools`(frozen dataclass, 전부 I/O 없이 생성): `settings`, `clock`, `wall`, `ids`, `rng`, `redactor`, `supervisor: Supervisor`, `db: DatabasePort`, `kv: KvRepo`, `events: EventPublisher`, `commands: CommandRepo`, `orders: OrderRepo`, `reference: ReferenceRepo`, `ops_repo: OpsRepo`, `audit: AuditRepo`, `broker_log: BrokerLogRepo`, `calendar: MarketCalendarPort`, `reporting: ReportingPort`, `maintenance: MaintenancePort`, `open: Callable[[], Awaitable[None]]`(원장 열기·스키마 검증 + `calendar.reload()`), `close: Callable[[], Awaitable[None]]`. CLI의 `export`·`backup`·`doctor`와 감사 행 쓰기(§10.1)가 쓴다(`cli.py`는 `storage`·`reporting`의 구체 클래스를 만들지 않는다). 원장 역할(`storage.md` 5.1절): `lock_held=True`(락을 쥔 CLI) → `LedgerRole.TRADER`, `False`(trader가 도는 동안 명령만 넣는 CLI, §10.2) → `LedgerRole.CLIENT`. `build_trader_app`의 2~7번 배선과 같은 코드를 쓰되(§8.2) 시계는 다르다: `clock` = `overrides.clock` 또는 `SystemClock()`이고 `SIM_CLOCK`을 보지 않는다 — 내보내기와 백업은 하루를 재생하지 않으므로, `SIM_CLOCK`의 기본값 `virtual`이 `KIWOOM_ENV=sim`의 `export`를 막으면 안 된다. `Supervisor`의 `on_fatal`은 `NullWatchdog().exit_now(EXIT_WATCHDOG, …)`(= `SystemExit(70)`)이다.

### 8.2 배선 순서 (`build_trader_app`)

| # | 만드는 것 | 결정 사항 | 원본 |
|---|---|---|---|
| 1 | 실거래 관문 재확인 | `settings.is_real_money`인데 `overrides`에 `clock`·`wall`·`ids`·`rng`·전송·`decision_model`·`hold`·`connect` 중 하나라도 있으면 `ConfigError`. `overrides.clock`이 있는데 `KIWOOM_ENV`가 `sim`이 아니어도 `ConfigError`(업무 시계를 바꾸는 것은 시뮬레이션뿐이다). `LIVE_TRADING_ACK` 자체는 설정 적재가 검사한다 | I-1 |
| 2 | 시계·id·난수 | `ids` = `overrides.ids` 또는 `SystemIdFactory()`. `clock` = `overrides.clock` > `settings.clock_kind`가 `SYSTEM` → `SystemClock()` / `SCALED` → `vtime.clock.ScaledClock(kst_instant(settings.sim_trade_date, SIM_DAY_START), settings.sim_speed)` / `VIRTUAL`인데 덮어쓰기 없음 → `ConfigError`(가상 시계는 `sim day`와 테스트만 만든다). `wall` = `overrides.wall` 또는 `SystemClock()`. `pacer` = `clock`(`VIRTUAL`) 또는 `SystemClock()`(그 밖 — §2.4). `rng` = `overrides.rng` 또는 `random.Random(int(ids.token_hex(8), 16))`(인자 없는 `random.Random()`과 모듈 수준 `random.*`는 가드가 막는다) | §2.4, `testing.md` 4절 |
| 3 | `instance_id = new_instance_id(ids)`, `Redactor`(`redactor_from_settings`), 워치독, `Supervisor(clock, rng, pacer=pacer, on_fatal=…)`, `ProcessLock(settings.lock_path)` | 워치독 = `overrides.watchdog` > `VIRTUAL`이면 `NullWatchdog()` > `Watchdog(wall, stall_s=SYSTEM_WATCHDOG_LOOP_STALL_S)`. `on_fatal = lambda name: watchdog.exit_now(EXIT_WATCHDOG, f"essential_task:{name}")`(치명 경로는 주입된 워치독만 부른다) | §3.3, §3.5 |
| 4 | `storage`: `Database(settings, role=LedgerRole.TRADER, clock=clock, wall=wall)`, 저장소 전부(모든 저장소 모듈을 import한다 — `open()`의 문장 자가 검사 대상), `EventWriter`, `runtime.bus.InProcessEventBus`, `LedgerMaintenance`(= `MaintenancePort`) | 이벤트 기록·outbox 적재·커밋 후 발행은 `EventWriter` 하나. `connect=` 인자는 `overrides.connect`가 있을 때만 넘긴다(`Database`, `LedgerMaintenance`, `CheckpointStore.open` 공통 — 이 파일은 `aiosqlite`를 import하지 않는다) | `storage.md` 5.2·6·8.1절 (가정 A-STO-1) |
| 5 | `HeartbeatWriter`(`interval_s=CONTROL_HEARTBEAT_INTERVAL_S`, `pacer=pacer`, `events`, `supervisor`, `static_detail`) | 탐침 등록은 17에서 | §3.4 |
| 6 | `RuntimeSettingsService(base=settings)`, `TradingStateService`, `SystemGuard(…, tx_slow_ms=db.tx_slow_ms)` | `effective = runtime_settings.effective`를 이후 모든 서비스의 설정 공급자(`SettingsFn`)로 넘긴다. `SystemGuard`의 `skew`는 뒤에 만들 객체를 가리키는 클로저. `db.set_fault_listener(trading_state.note_ledger_fault)`(F49) | §6, `storage.md` 5.2절 |
| 7 | `market`: `SessionPolicy(SessionParams.from_settings(settings))` → `MarketCalendar(reference, policy)` → `CostService` | 생성자와 인자는 원본 그대로 | `marketdata.md` 3.3·3.4절과 9절 A-OPS-1 (가정 A-MKT-1) |
| 8 | `sim = build_inproc_sim(settings, clock=clock, overrides=overrides)` → `parts = build_broker_stack(…, orders=order_repo, tasks=supervisor, sim=sim, overrides=overrides)` | `settings.reprice_interval_problem(parts.order_interval_ms)`가 문제를 돌려주면 `ConfigError`. `broker`·`realtime`·`CallRunnerPort`는 `parts`의 것을 포트로 넘긴다. `parts.visibility`(조회가 우리 주문을 보여 주는가)의 두 메서드는 12번의 `FillIngestor`(`orders_visible=parts.visibility.get`, `mark_orders_visible=parts.visibility.put`)와 16번의 `JobContext`에 함수로 넘긴다(`broker.md` 가정 A-E4) | `broker.md` 8.7절 (가정 A-BRK-1) |
| 9 | `models = llm.factory.build_model_set(settings, clock, db=…, kv=…, events=…, override=overrides.decision_model, hold=overrides.hold)` | `DecisionModel`은 `models`가 준다 | `agent.md` 2.1·4절 |
| 10 | `notify`: `telegram_enabled`일 때만 `TelegramClient(…, clock=pacer, redact=redactor.redact_text, transport=overrides.telegram_transport)`, 꺼져 있으면 `None` → `InstrumentNames` → `Texts` → `OutboxNotifier`(= `NotifierPort`) → `Poller(PollerDeps(…))` | 인자는 원본 그대로. 삽입 훅은 `on_command_inserted=lambda: dispatcher.wake()`(디스패처는 15번에서 생긴다) | `notify_reporting.md` 10절 O-1 (가정 A-NTF-3) |
| 11 | `MarketDataService`, `RiskManager`, `AccountGuard(…, identity_of_account=codec.account_identity_of, key_fingerprint=codec.key_fingerprint, on_mismatch=…)` | 시세 서비스의 상한과 호가 스트림은 `parts.wire`의 값(`watch_cap=parts.wire.ws_max_symbols`, `book_stream=parts.wire.ws_use_book_stream`), 유니버스는 `seed_symbols=storage.migrate.read_universe_seed()`. 리스크의 시스템 건강 입력: `RiskManager(…, system_blocks=system_guard.entry_blocks)`(가정 A-RSK-2. core 포트는 없다). `on_mismatch` = "`trading_state.order_path_ready`가 참일 때만 `watchdog.exit_now(EXIT_WATCHDOG, "account_mismatch")`"(9단계의 불일치와 종료 중에는 아무 일도 하지 않는다, §6.3.3) | `marketdata.md` 9절 A-OPS-1, `risk.md` 8.1절, §6.3 |
| 12 | 계좌·실행: `IntentService` → `OrderManager` → `AccountPoller` → `Reconciler` → `FillIngestor` → `CancelService` → `UnknownResolver` → `OrderRecovery` → `order_manager.bind(…)` → `reconciler.bind(…)` → **`risk.bind(portfolio=account_poller)`** | 순서와 생성자·`bind`의 인자는 원본 그대로(`IntentService(…, market=market_data)`, `order_manager.bind(…, portfolio=account_poller)`를 포함한다). 브로커를 부르는 다섯(`OrderManager`, `FillIngestor`, `CancelService`, `UnknownResolver`, `Reconciler`)의 생성자에 `broker_allowed=lambda: app.broker_allowed()`(14번과 같은 클로저)를 넘긴다. `risk.bind`가 여기 있는 까닭: 리스크(11번)가 `AccountPoller`보다 먼저 생긴다. 빠지면 모든 `build_view`가 `ContractError`다. 런타임 값 공급자 둘을 넘긴다: `OrderManager(notify_accepted=lambda: effective().telegram_notify_order_accepted)`, `Reconciler(daily_loss_limit_pct=lambda: effective().risk_daily_loss_limit_pct)` | `execution.md` 2.2절 (가정 A-EXE-3, A-EXE-4), `risk.md` 8.1절 (가정 A-RSK-1) |
| 13 | `ProtectiveStops`, 승인·에이전트(`PromptKit` → `ApprovalService` → `ContextBuilder` → `AgentDeps` → `RunRegistry` → `approval.attach(registry)` → `CycleRunner(agent_enabled=lambda: app.agent_enabled, …)`), 리포팅(`ReportingService`, `Exporter`) | 전부 `TradingStatePort`로 `trading_state`를 받는다. 이들의 `subscribe(bus)`는 여기서 부르지 않는다(`AppOps.subscribe_bus`) | `risk.md` 10.1절(보호 청산), `agent.md` 2.1절, `notify_reporting.md` 10절 O-6 (가정 A-RSK-1, A-AGT-1) |
| 14 | 늦은 결합 | `trading_state.bind_effects(intents=…, orders=…, broker_allowed=lambda: app.broker_allowed())`; `RealtimeSinks` 합성체 — `on_order_event` → `FillIngestor.on_order_event`, `on_balance_event` → `Reconciler.on_balance_event`, 시세·호가·VI·세션·연결 상태는 시세 서비스와 대사 요청으로(가정 A-MKT-1); `runtime_settings.add_listener`(갱신 메서드를 가진 서비스); `EventWriter.bind_notifier(notifier, texts.render_event)` | `execution.md` 2.2절, `storage.md` 6.1절, `notify_reporting.md` 10절 O-1 |
| 15 | `build_handlers(HandlerDeps(…))`, `CommandDispatcher`, `AuditWatcher` | `HandlerDeps.broker_allowed` = 14번과 같은 클로저. 디스패처와 처리기의 `redact` = `lambda e: redactor.redact_exception(e, limit=200)` | §7 |
| 16 | `JobRunner(ctx_builder=…, jobs=scheduler.jobs.JOBS, supervisor=…)`, 구동기(§4.3의 선택), `runner.attach_driver(driver)` | `JobContext`: `notice_texts` = 10번의 `Texts`, `account_guard`, `orders_visible=parts.visibility.get`, `safe_mode=lambda: app.safe_mode`, `broker_allowed`(14번과 같은 클로저), `redact`(15번과 같은 것) | §4, §5 |
| 17 | heartbeat 탐침 7종 등록(§3.4.2. 프로세스 행은 `register("trader", …)`, `broker` 행은 `parts.health()`를 싣는다), `LoopSpec` 수집(아래 표), `AppOps` 채우기 | 루프마다 주인 문서가 정한 이름·진입 코루틴을 쓴다(가정 A-ALL-2) | 각 문서 |

`LoopSpec` 전부(아키텍처 12.2절의 루프 + 이 문서의 것. 여기에 없는 장수 루프는 주인의 `start()`가 띄운다):

| 단계 | 이름 | 진입 코루틴 | 표시 |
|---|---|---|---|
| 6 | `control.dispatcher` / `control.state_effects` / `control.state_intake` | `dispatcher.run` / `trading_state.run_effects` / `trading_state.run_intake` | 디스패처만 `essential=True` |
| 7 | `notify.outbox` | `notifier.run` | — |
| 7 | `sim.pump` | `app.sim.run` | `app.sim`이 있을 때만. `restart=False`, `essential=True` |
| 11 | `marketdata.flush` / `marketdata.fallback` / `marketdata.recheck` | `market_data.run_flush` / `run_fallback` / `run_recheck` | 11단계를 통째로 건너뛰면 뜨지 않는다 |
| 13 | `stops.worker` | `stops.run` | **`needs_broker=True`** |
| 13 | `approval.sweeper` | `approval.run_sweeper` | 브로커 없이도 필요하다(승인·의도의 만료). 재개된 실행의 제출은 거래 상태가 막는다 |
| 13 | `notify.poller` / `control.audit_watcher` / `control.system_guard` | `poller.run` / `audit_watcher.run` / `system_guard.run` | — |

`LoopSpec`이 아닌 것: `execution.fills`(`before_stream`이 띄운다), `execution.lifetimes`·`execution.resolver`·`portfolio.reconcile`(`start_services`), `broker.log_flush`(브로커의 시작 훅), `runtime.heartbeat`·`runtime.watchdog_stamp`(lifecycle 3단계).

`AppOps`를 채우는 법(다른 영역의 구체 메서드를 부르는 곳은 여기뿐이다):

| 필드 | 내용 | 원본 |
|---|---|---|
| `open_ledger` / `close_ledger` | `await db.open()` → 스키마 검증(`SchemaMismatchError`) → kv `meta/profile` 대조(`ConfigError`) / `await db.close()` | `storage.md` (가정 A-STO-1) |
| `cleanup_tx` (등록 순서 = 실행 순서) | `commands`: `dispatcher.recover`(값 = 재대기 + 실패 수) → `job_runs`: `ops_repo.interrupt_running(tx, tx.now)`(시작 시각 `started_at`과 같은 업무 시계 — 배속·가상 시계에서 끝난 시각이 다른 축에 놓이지 않게) → `notifications`: `notification_repo.reset_sending` → `reconciles`: `account_repo.fail_running_reconciles(tx, tx.now)` → `approvals`: `approval.expire_due_tx`(값 없음) → `agent_runs`: `n = len(await agent_runs.runs_in((RunStatus.RUNNING,), tx))` 뒤 `registry.abandon_running_tx(tx)`, 값 `n`(→ `TraderStarted.runs_abandoned`) | §7.1.3, `execution.md` 2.2절, `agent.md` 15절 (가정 A-EXE-3, A-AGT-1) |
| `subscribe_bus` | `risk.subscribe(bus)`(대사 뒤의 평가: 연속 손실 정지, 카나리 승격), `stops.subscribe(bus)`(버스 + `market.add_tick_listener` — 빠지면 틱이 손절에 닿지 않고 장중에 생긴 포지션에 보호 계획이 없다), `approval.subscribe(bus)`, `registry.subscribe(bus)`, `poller.subscribe(bus)`(Telegram 명령의 결과 회신), `market_data.subscribe(bus)`(포지션이 바뀌면 감시 계획을 원장의 보유와 다시 맞춘다), 그리고 그 밖에 `subscribe(bus)`를 내놓는 서비스(그 문서의 조립 절에 있으면). 서비스마다 정확히 한 번(두 번째는 `ContractError`). `trading_state.subscribe(bus)`는 lifecycle이 직접 부른다 | `risk.md` 8.1·10.1절, `agent.md` A-OPS-3, `notify_reporting.md` O-1, `marketdata.md` 4.2절 (가정 A-RSK-1, A-AGT-1, A-NTF-3, A-MKT-1) |
| `telegram_check` / `stop_poller` | `notifier.check`(`getMe`. 꺼져 있거나 실패하면 False, 예외를 올리지 않는다) / `poller.stop` | `notify_reporting.md` O-2 (가정 A-NTF-3) |
| `open_checkpoints` / `close_checkpoints` | `store = await CheckpointStore.open(settings.checkpoint_path, connect=…, busy_timeout_ms=settings.sqlite_busy_timeout_ms)` → `maintenance.attach_checkpoints(store)` → `await maintenance.cleanup_checkpoints()`(고아 스레드) → `registry.attach_checkpointer(store.saver)`. `StorageError`면 기록하고 `registry.attach_checkpointer(None)`. 어느 쪽이든 `await registry.recover()`. 성공 여부를 돌려준다 / `maintenance.attach_checkpoints(None)` → `await store.close()`(없으면 무동작) | `storage.md` 8.5절, `agent.md` 15절 (가정 A-STO-1, A-AGT-1) |
| `before_stream` / `start_services` | `fill_ingestor.start()` / `cancel_service.start()`, `unknown_resolver.start()`, `reconciler.start()`와 다른 영역이 13단계 시작으로 적은 것. 셋 다 브로커를 부르므로 lifecycle은 `broker_allowed()`일 때만 부른다 | `execution.md` 2.2절 (가정 A-EXE-3) |
| `start_marketdata` | `market_data.start()`(감시 계획 구독: 보유 종목 먼저) | `marketdata.md` 9절 A-OPS-1 (가정 A-MKT-1) |
| `stop_accepting_orders` / `drain_order_posts` / `freeze_orders` | `order_manager.stop_accepting()` / `order_manager.drain(deadline_at)` / `order_manager.freeze_inflight()` | `execution.md` 4.6절 (가정 A-EXE-3) |
| `close_clients` | `models.aclose()`, `notifier.aclose()`(Telegram 클라이언트를 닫는다). (`broker.aclose()`와 `sim.stop()`은 lifecycle이 직접 부른다) | `agent.md`, `notify_reporting.md` |

### 8.3 `app/api_main.py`

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class ApiOverrides:
    wall: WallClock | None = None;  ids: IdFactory | None = None
    connect: Callable[..., object] | None = None
    watchdog: WatchdogLike | None = None;  lifecycle: AppLifecycle | None = None
    port: int | None = None                     # 테스트·--serve용(0 = 빈 포트)
    trader_clock: Clock | None = None           # 한 프로세스 실행(dev, sim day --serve): trader의 업무 시계

@dataclass(frozen=True, slots=True, kw_only=True)
class ApiOps:
    open_ledger: Callable[[], Awaitable[None]];  close_ledger: Callable[[], Awaitable[None]]
    begin_shutdown: Callable[[], None]                                      # A1
    close_streams: Callable[[], Awaitable[None]]                            # A2
    stop_server: Callable[[asyncio.Future[None], float], Awaitable[None]]   # A3 (serving, grace_s)

@dataclass(kw_only=True)
class ApiApp:
    settings: ApiSettings; instance_id: str; redactor: Redactor
    supervisor: Supervisor; watchdog: WatchdogLike; heartbeat: HeartbeatWriter
    asgi: object                                # api.app.create_app(settings, deps)의 결과(ASGI 앱)
    server: EmbeddedServer                      # api.server. bound_port로 실제 포트를 읽는다
    hub_run: Callable[[], Coroutine[Any, Any, None]]   # StreamHub.run
    ops: ApiOps
    async def start(self) -> None: ...          # ApiLifecycle.start()로 위임(§9.2 끝)
    async def shutdown(self, reason: str = "requested") -> ShutdownReport: ...   # A1~A4
def build_api_app(settings: ApiSettings, overrides: ApiOverrides | None = None) -> ApiApp: ...

class ApiCalendar:                              # MarketCalendarPort 구현. api 전용(trader는 MarketCalendar를 바로 쓴다)
    def __init__(self, reference: ReferenceRepo, kv: KvRepo) -> None: ...   # 기본 SessionParams로 시작
    async def reload(self) -> None: ...         # Raises: StorageError(그때는 이전 캘린더가 남는다)
    # 나머지 메서드는 지금의 MarketCalendar로 넘긴다
```

- `build_api_app`도 동기·I/O 없음이다. `api.md` 가정 A-OP-05의 객체(`SessionService`, `EventTailer`, `StreamHub`, `TraderClockView`, `ReadModels`, `ApiDeps`)를 그 문서 6.1절의 생성자로 만들어 `create_app(settings, deps)`와 `EmbeddedServer(asgi, settings, port=overrides.port)`에 넘긴다. `Database(settings, role=LedgerRole.API, tail=True, …)`(쓰기 허용 테이블은 `storage/guard.py`), 꼬리 읽기용 `EventReader(db, use_tail=True)`·`SqliteMarketDataRepo(db, use_tail=True)`(`storage.md` 가정 P-1). `TraderClockView(…, local_clock=overrides.trader_clock)`(아키텍처 13.3절 끝 — 한 프로세스 실행에서는 heartbeat 환산 대신 trader의 시계를 직접 읽는다). `ApiDeps.calendar`와 `StreamHub`에는 **같은** `ApiCalendar` 객체를 준다.
- **세션 정책**(`ApiCalendar`): api는 세션 시각을 정하는 설정(`SessionParams`의 필드들)을 받지 않는다(`ApiSettings`에 없다). trader가 kv `system/config`의 `values`에 적은 값을 써야 화면의 장 단계·진입 마감·주문 마감이 trader의 판정과 같은데, 조립에는 I/O가 없고 `MarketCalendar`는 정책을 생성자로만 받는다. 그래서 `reload()`가 셋을 한다: ① `cfg = await kv.get(*KV_SYSTEM_CONFIG)` → `SessionPolicy(SessionParams.from_values(cfg["values"]))`(행이 없으면 — trader가 아직 뜬 적이 없는 원장 — 기본값 `SessionParams()`. 쓸 수 없는 값은 `from_values`가 기본값으로 두고 경고한다) ② `new = MarketCalendar(reference, policy)` → `await new.reload()` ③ 성공하면 안쪽 객체를 `new`로 바꾼다. 부르는 곳은 허브다: `prime()`(lifespan 시작), `market.calendar_changed`, 60틱마다(`api.md` 8.2·8.3절, 가정 A-MD-01) — trader가 설정을 바꿔 다시 뜨면 늦어도 다음 60틱 안에 따라간다. `open_ledger()`나 `start()`에 따로 단계를 두지 않으므로 harness(`asgi`만 구동)와 실제 api가 같은 길을 탄다.
- `ApiOps`는 `api.server`의 함수를 감싼다: `begin_shutdown(asgi, server)`, `close_streams(asgi)`, `stop_server(server, serving, grace_s)`(`api.md` 6.5절, 가정 A-API-6).
- `fastapi`·`uvicorn`을 import하지 않는다(`api/` 안에서만). api의 `Clock`·`pacer`는 `SystemClock()`(업무 시각은 trader heartbeat 행의 `clock_now`로 본다 — `api.md`), heartbeat는 `events=None`, 행은 `api` 하나이고 탐침이 `sse_connections = hub.stats().connections`를 싣는다(`api.md` 가정 A-OP-02). 워치독은 `overrides.watchdog` 또는 `Watchdog`.
- `asgi`는 서버 없이도 쓸 수 있다: harness는 `await api.ops.open_ledger()` 뒤 `api.asgi`를 직접 구동하고 `start()`를 부르지 않는다(`testing.md` 가정 O-6. 허브의 루프는 `hub_run`을 자기 태스크로 돌린다). 그래서 `build_api_app`은 `asgi`가 요청을 처리하는 데 필요한 것을 전부 `deps`에 넣어 두고, `start()`에만 있는 준비 단계를 만들지 않는다.

### 8.4 `app/healthcheck.py`

```python
def main(argv: Sequence[str] | None = None) -> int: ...        # python -m kiwoom_agent.app.healthcheck trader|api
async def check(process: ProcessKind, settings: CommonSettings, wall: WallClock) -> tuple[bool, str]: ...
```

`load_common_settings()` → 원장을 읽기 전용으로 열어(`Database(settings, role=LedgerRole.READER, clock=…, wall=…, self_check=False)`) `HeartbeatRepo.get(process.value)` → 건강 = 행이 있고, `wall_now − wall_at <= CONTROL_HEARTBEAT_STALE_S`이며, `status`가 `STOPPED`·`DOWN`이 아니다. 건강하면 종료 0, 아니면 한 줄 사유를 stderr에 쓰고 1. 설정 오류·원장 없음도 1(재시작 판단은 Docker가 아니라 워치독이 한다 — §3.5). 시작 중(`STARTING`)은 건강으로 본다(`start_period`와 무관하게 재시도 루프에 머무는 9단계를 죽이지 않는다). 이 파일은 `storage`의 원장 접근 계층과 heartbeat 저장소만 import한다(조립 루트를 끌어오지 않아 15초마다의 실행이 가볍다. 가드 허용 목록은 가정 A-TST-3).

## 9. W4-02 수명주기 (`app/lifecycle.py`)

### 9.1 공개 표면

```python
API_SHUTDOWN_BUDGET_S: Final = 10.0;  API_STARTUP_TIMEOUT_S: Final = 10.0
STARTUP_RETRY_S: Final = 60.0;  MIN_STEP_S: Final = 0.5     # 9·10단계의 재시도 간격 / 종료 단계의 최소 시간
STAGE_RETRY_S: Final = 5.0;  STAGE_MAX_FAILURES: Final = 5   # 12~14단계의 한 호출(§9.2 끝)

class ShutdownCoordinator:
    def __init__(self, *, budget_s: float, pacer: Clock, watchdog: WatchdogLike,
                 supervisor: Supervisor) -> None: ...
    def add_step(self, name: str, deadline_s: float, fn: Callable[[], Awaitable[None]], *,
                 group: str | None = None) -> None: ...        # 이웃한 같은 group은 병렬
    async def run(self, reason: str) -> ShutdownReport: ...

class TraderLifecycle:                                         # AppLifecycle 구현
    def __init__(self, app: TraderApp) -> None: ...
    stage: int                                    # 마지막으로 마친 시작 단계(0~14)
    async def start(self) -> None: ...            # 1~8단계를 마치고 반환. 9~14는 태스크 lifecycle.startup
    async def wait_started(self, timeout_s: float | None = None) -> bool: ...
    async def shutdown(self, reason: str = "requested") -> ShutdownReport: ...
class ApiLifecycle:                                            # AppLifecycle 구현(A1~A4)
    def __init__(self, app: ApiApp) -> None: ...

async def run_trader(app: TraderApp) -> int: ...               # 신호 대기 포함. 종료 코드
async def run_api(app: ApiApp) -> int: ...
async def run_both(trader: TraderApp, api: ApiApp) -> int: ... # dev
```

`run_*`의 순서: `configure_logging(level=LOG_LEVEL, fmt=LOG_FORMAT, profile=settings.profile, process=…, redactor=app.redactor)` → 신호 등록(`loop.add_signal_handler(SIGTERM | SIGINT, stop.set)`, `stop`은 `asyncio.Event`) → `start()` → `await stop.wait()` → `shutdown("signal")` → 종료 코드(§9.4. `start()`의 `LockHeldError` → 75, `ConfigError`·`SchemaMismatchError` → 78, 그 밖의 예외 → 1). 종료 중의 두 번째 신호는 기록만 한다(하드스톱이 상한이다). `run_both`는 로깅을 한 번만 설정하고(`process=TRADER`, api 설정의 비밀을 `trader.redactor.register`로 더한다) trader → api 순서로 시작한다. lifecycle 클래스는 로깅도 신호도 건드리지 않는다(가상 하루·테스트는 호출자가 정한다).

이 파일의 대기는 전부 §2.4를 따른다: 종료 단계의 기한과 경과는 `app.pacer`, 시작 재시도와 시작 제한 시간은 `app.clock`, 신호 대기는 `asyncio.Event`. 벽시계 허용 목록에 있어도 `asyncio.sleep(x>0)`·`asyncio.timeout`·`asyncio.wait_for`·`asyncio.gather`를 쓰지 않는다(가상 하루의 시작·종료가 이 코드를 그대로 탄다).

### 9.2 시작 단계의 코드 구조 (의미는 아키텍처 7.7.1절, 여기서는 호출만)

| # | 호출 | 실패 처리 |
|---|---|---|
| 0 | (CLI와 `run_*`가 이미 함) 설정 적재(교차 검증·실거래 관문·모르는 변수 검사는 적재 함수가 한다) → `build_trader_app` → `configure_logging` | `ConfigError` → 78 |
| 1 | `app.lock.acquire()` | `LockHeldError` → 75 |
| 2 | `await app.ops.open_ledger()`(스키마 검증, kv `meta/profile` 대조) | `SchemaMismatchError`·`ConfigError` → 락 해제 후 78 |
| 3 | `watchdog.start(loop)` + `runtime.watchdog_stamp` → `previous = heartbeats.get("trader")` → 한 트랜잭션(`ops_repo.record_start(tx, ProcessStart(instance_id=…, wall_at=tx.wall))` + `system.trader_starting(TraderStarting(profile, version, git_sha, instance_id))`) → `chk = startup_check(…, previous=previous)`(§6.3.2) → `app.safe_mode = chk.safe_mode` → `chk.unclean_shutdown`이면 `system.unclean_shutdown_detected(UncleanShutdownDetected(previous_instance_id=previous.instance_id, last_beat_at=previous.wall_at))` → heartbeat `STARTING` + `runtime.heartbeat` | 이 단계까지의 예상 밖 예외 → `ERROR`, 연 것을 닫고 락 해제 후 종료 1 |
| 4 | `runtime_settings.load()` → `trading_state.load()` → `calendar.reload()`, 오늘의 캘린더 확인 | `CalendarMissing` → `halt(CALENDAR_MISSING)`. **이후 프로세스는 죽지 않는다** |
| 5 | `db.write(fn, critical=True)`: `app.ops.cleanup_tx`의 함수를 등록 순서로 부른다. 값(`None`은 0)은 `tx.after_commit`에서 보관한다(`agent_runs` → `runs_abandoned`) | `StorageError` → `halt(LEDGER_FAULT)` 후 계속 |
| 6 | `dispatcher.set_mode(RESTRICTED)` → `trading_state.subscribe(bus)` → `app.ops.subscribe_bus()`(서비스들의 구독 전부, §8.2 끝) → 6단계 `LoopSpec`. 구독은 조립이 아니라 여기서 한 번만 한다 | 예외 → `ERROR`, 종료 1(구독 없이 거래하지 않는다) |
| 7 | 7단계 `LoopSpec`(outbox, `KIWOOM_ENV=sim`의 `sim.pump`), `telegram_check()` → heartbeat `telegram` 상태 | 비치명 |
| 8 | `ok = await app.ops.open_checkpoints()` | `ok`가 거짓 → `app.agent_enabled = False`(heartbeat `agent` = `DISABLED`) |

`start()`는 여기서 `supervisor.launch("lifecycle.startup", self._bring_up())`을 하고 반환한다. 이 태스크가 예외로 끝나면 손절 워커도 일정도 없이 프로세스만 살아 있게 되므로, **어떤 실패도 `_bring_up`을 끝내지 못한다**(아래의 실패 규칙. `CancelledError`와 `SystemExit`만 그대로 올린다). `_bring_up`:

1. `supervisor.launch("lifecycle.startup_watch", …)`: `await clock.sleep(SYSTEM_STARTUP_TIMEOUT_S)`(180초, 업무 시계) 뒤에도 `stage < 14`이면 `heartbeat.set_process_status(DEGRADED, notify=True, reason="startup_timeout")`을 한 번 부른다. **재시도는 계속한다.** 14단계에 닿거나 종료가 시작되면 `supervisor.stop`으로 치운다.
2. **9~11**(브로커). `app.sim`이 있으면 먼저 `await app.sim.wait_started()`(펌프가 돌아야 첫 브로커 호출 뒤의 틱·체결이 온다). 안전 모드면 `await trading_state.halt(StateReason.CRASH_LOOP)`만 하고 셋을 건너뛴다 — 브로커를 부르지 않는다(I-10).
   - **9**: `await broker.ensure_session()`(브로커의 시작 훅이 여기서 돈다 — `broker.md` 가정 A-O4) → `chk = await account_guard.verify()`. `chk.ok`가 거짓이면(`KILLED(account_mismatch)`) **10~12**를 건너뛴다 — 다른 계좌를 상대로 복구·대사를 하지 않고 원장을 고치지 않는다.
   - **10**: `report = await orders.recover()` → `rec = await reconciler.run(ReconcileScope.FULL, ReconcileTrigger.STARTUP)` → **`rec.outcome is ReconcileOutcome.FAILED`면 실패로 친다**(`run`은 예외를 내지 않는다. 넘어가면 조회 하나의 실패가 자동 해제가 없는 `HALTED(reconcile_mismatch)`가 되어, 사람 없는 재시작이 사이클을 멈춘다) → `trading_state.set_order_path_ready(True)` → `await trading_state.enforce()`(대기 중이던 kill·정지의 2단계).
   - **9·10의 실패**(`BrokerError`, `TimeoutError`, 대사의 `FAILED`, 그리고 뜻밖의 예외 전부): `startup_retries += 1`, `await clock.sleep(STARTUP_RETRY_S)` 후 9부터 다시. 상한은 없다. 앞의 셋은 `WARNING startup_retry`(알림은 1의 제한 시간이 맡는다), 뜻밖의 예외는 아래의 알림까지 한다. 디스패처는 제한 모드로 kill·pause를 계속 받는다.
   - **11**: `await app.ops.before_stream()` → `await realtime.start(sinks)` → 11단계 `LoopSpec` → `await app.ops.start_marketdata()`. **넷을 따로 감싼다**: 하나가 실패해도 `ERROR`로 기록하고 다음 것을 한다(스트림 없이 진행한다 — REST 보충 루프는 떠야 하고, 진입은 건강 게이트가 막는다).
3. **12**: `await stops.sync_all()`. 안전 모드에서도 돈다(원장만 고치고 브로커를 부르지 않는다 — 아키텍처 7.7.1절이 건너뛰라고 한 것은 9~11이다). 계좌 불일치면 건너뛴다.
4. **13**: ① **`await trading_state.finalize_startup(recovery_clean=…, safe_mode=app.safe_mode)`가 먼저다**(§6.1.7. 주문을 낼 수 있는 루프는 거래 상태가 확정된 뒤에만 뜬다). `recovery_clean`은 10단계를 돌았으면 마지막 시도의 `report.clean and rec.outcome in (CLEAN, HEALED)`, 건너뛰었으면 False ② `app.broker_allowed()`면 `await app.ops.start_services()` ③ 13단계 `LoopSpec`(`broker_allowed()`가 거짓이면 `needs_broker`인 것은 띄우지 않는다) ④ 마지막에 `await driver.start()`(부팅 `plan_day` + 따라잡기, §5.3) — 따라잡기 작업이 포지션을 만들거나 바꾸기 전에 보호 청산 워커가 떠 있다.
5. **14**: `dispatcher.set_mode(FULL)` → heartbeat `OK`(안전 모드·계좌 불일치면 `DEGRADED`) → `system.trader_started(TraderStarted(profile, trading_state, startup_s = 3단계부터의 벽시계 경과, orders_resolved = report.not_sent + report.expired, unknown_left = report.unknown_left, runs_abandoned))`(10단계를 되풀이했으면 `not_sent`와 `expired`는 시도마다 더하고 `unknown_left`는 마지막 값. 건너뛰었으면 주문 수는 0; 모드 배너 알림은 카탈로그가 정한다) → `wait_started`를 푼다.

**12~14의 실패**: 호출 하나하나를 감싸는 `_step(stage, fn)`이 받는다. 예외가 나면 알리고, `await clock.sleep(STAGE_RETRY_S)` 뒤 **실패한 그 호출만** 다시 한다(앞의 것은 되풀이하지 않는다. 전부 다시 불러도 되는 호출이고, `LoopSpec`은 `supervisor.is_alive(name)`이면 건너뛴다). 한 호출이 연달아 `STAGE_MAX_FAILURES`번 실패하면 `watchdog.exit_now(EXIT_WATCHDOG, f"startup_stage:{stage}")`다 — 보호 청산 없이 떠 있는 것보다 컨테이너가 다시 뜨는 편이 낫고, 되풀이되면 충돌 루프 판정(§6.3.2)이 안전 모드로 보낸다. **안전 모드에서는 끝내지 않는다**: 그 호출을 포기하고 다음으로 가서 14단계에 닿는다(안전 모드는 떠서 원인을 보여 주는 것이 목적이다).

**뜻밖의 예외의 알림**(9~14 공통): 매번 `ERROR startup_stage_failed`(단계 번호, 스택 포함), 그리고 `(단계, 예외 클래스)`가 이번 시작에서 처음이면 `heartbeat.set_process_status(DEGRADED, notify=True, reason=f"startup stage {stage}: {type(e).__name__}")`.

`LoopSpec`은 `supervisor.spawn(spec.name, spec.factory, restart=spec.restart, essential=spec.essential)`로 띄운다. `wait_started(timeout_s)`는 "14단계 도달" 이벤트를 `clock.wait_for(…, timeout_s or SYSTEM_STARTUP_TIMEOUT_S)`로 기다리고 `TimeoutError`면 False다(이벤트 자체는 건드리지 않는다 — 다시 불러도 된다).

**`ApiLifecycle.start()`**: (1) `watchdog.start(loop)` + `runtime.watchdog_stamp` (2) `await ops.open_ledger()`(`SchemaMismatchError`·`ConfigError` → 78) (3) heartbeat `STARTING` + `runtime.heartbeat` (4) `supervisor.spawn("api.stream_hub", app.hub_run)`, `serving = supervisor.launch("api.server", app.server.serve_forever())` (5) `app.server.bound_port`가 생기거나 `serving`이 끝날 때까지 `pacer.sleep(0.05)`로 본다(상한 `API_STARTUP_TIMEOUT_S`). `serving`이 `ApiStartupError`로 끝났거나 상한을 넘으면 heartbeat `DOWN` + `beat_once()` → `close_ledger()` → 예외를 올린다(종료 1. F53 — trader는 영향 없음) (6) heartbeat `OK`.

### 9.3 종료 순서의 코드 구조 (의미·예산은 아키텍처 7.7.3절)

`ShutdownCoordinator.run`:

1. `watchdog.arm_hard_stop(budget_s)`, `t0 = pacer.monotonic()`.
2. 단계를 등록 순서로 실행한다. 단계의 제한 시간 = `max(MIN_STEP_S, t0 + deadline_s − pacer.monotonic())` — **T0부터의 절대 기한**이되, 앞 단계가 늦어도 뒤 단계(특히 T6·T11)가 최소한의 시간은 받는다. 기다림은 `pacer.wait_for(fn(), 제한 시간)`.
3. 이웃한 같은 `group`의 단계들은 `supervisor.launch(f"lifecycle.{name}", fn())`으로 함께 띄운 뒤 각자의 제한 시간으로 `pacer.wait_for(task, …)`한다.
4. 기한 초과(`TimeoutError`)·예외는 `StepReport(ok=False, error=<클래스 이름>)`로 적고 **다음 단계로 간다**(순서를 끊지 않는다). `CancelledError`는 올린다.
5. 끝나면 `watchdog.disarm()`. 예산을 넘기면 워치독 스레드가 `os._exit(124)`.

단계 함수에 넘기는 `deadline_at`은 `clock.now() + (그 단계의 남은 초)`다(포트는 업무 시계로 기다린다. 배속 시계에서는 실제로 1/배속만큼 짧아진다 — 개발 전용이라 그대로 둔다). `shutdown()`을 두 번 부르면 첫 실행의 보고서를 함께 받는다. 시작 도중이면 먼저 `lifecycle.startup`·`lifecycle.startup_watch`를 `supervisor.stop`으로 치운다(아직 뜨지 않은 구성 요소의 단계는 무동작이어야 한다 — `AppOps`와 각 영역의 `stop` 계열은 멱등이다). 락을 못 잡았거나 원장을 못 연 채 끝난 `start()` 뒤의 `shutdown()`은 연 것만 닫는다. `shutdown()`은 **Supervisor의 태스크 밖에서** 부른다(`run_*`의 본 코루틴, `sim day`, harness의 본 태스크): T10의 `stop_all`은 자기를 부른 태스크 하나만 빼고 전부 취소하므로, 안에서 부르면 그 태스크를 기다리던 쪽이 함께 끊긴다(§3.3).

| 단계 | 기한(초) | 호출 |
|---|---|---|
| T1 | 1 | `driver.pause()`, `runner.begin_stop()`, `dispatcher.stop_claiming()`, `app.ops.stop_accepting_orders()`, `trading_state.set_order_path_ready(False)`, `await app.ops.stop_poller()`, heartbeat `STOPPING`(`update_detail(stopping=True)`), `system.trader_stopping(TraderStopping(reason))` |
| T2 | 6 (group `drain`) | `await run_control.request_drain("shutdown")` — T2 전체를 이 메서드가 한다(모델 호출 취소, 경계까지 `SHUTDOWN_GRAPH_DRAIN_S` 대기, `RUNNING` 실행 `ABANDONED` + 그 실행의 미청구 의도 `CANCELED`. `WAITING_APPROVAL` 실행과 그 승인 대기는 남긴다 — `agent.md`) |
| T3 | 8 (group `drain`) | `await intents.cancel_open(IntentFilter(states=(IntentState.APPROVED,)), IntentReason.SHUTDOWN_DRAIN)` → `app.broker_allowed()`면 `out = await orders.cancel_all(OrderFilter(purposes=(IntentPurpose.ENTRY,)), CancelReason.SHUTDOWN, deadline_at=clock.now() + SHUTDOWN_CANCEL_ENTRIES_S)`(안전 모드·계좌 불일치·9단계 전에는 부르지 않는다). 청산 주문과 포지션은 건드리지 않는다 |
| T4 | 14 | `await app.ops.drain_order_posts(deadline_at)` — 진행 중인 주문·취소 POST를 기다린다(취소하지 않는다) |
| T5 | 16 | `await runner.drain(deadline_at)` → `await driver.shutdown()` |
| T6 | 18 | `await dispatcher.drain(deadline_at)` → `unknown = await app.ops.freeze_orders()` → `db.write(fn, durable=True, critical=True)`: `ops_repo.interrupt_running(tx, tx.now)` + `dispatcher.interrupt_running(tx)` + `system.trader_stopped(TraderStopped(reason, clean = 여기까지의 단계가 전부 ok, budget_used_s, orders_marked_unknown = unknown, entries_canceled = out.confirmed, entries_left = out.pending))`(T3이 취소를 부르지 않았으면 0과 원장에 살아 있는 진입 주문의 수) |
| T7 | 20 | `await realtime.stop()` |
| T8 | 25 | `await notifier.flush(deadline_at)`(상한 `SHUTDOWN_NOTIFY_DRAIN_S`) |
| T9 | 27 | `await broker.aclose()`(호출 로그 비우기 포함 — 원장은 아직 열려 있다) → `app.sim`이 있으면 `app.sim.stop()`(펌프가 스스로 끝난다) → `await app.ops.close_clients()` |
| T10 | 28 | `await bus.aclose()` → `await supervisor.stop_all(timeout_s=1.0, first=("control.dispatcher", "scheduler.driver"))` |
| T11 | 30 | heartbeat `STOPPED` + `await heartbeat.beat_once()` → `close_checkpoints()` → `close_ledger()` → `lock.release()` |
| T12 | — | `watchdog.disarm()` → `watchdog.stop()`(같은 프로세스가 더 살 수 있다: `run_both`, 테스트), 보고서 반환(종료 코드 0) |

T3의 의도 취소가 `APPROVED`만 고르는 이유: 승인됐지만 아직 청구되지 않은 의도는 재시작 뒤 아무도 제출하지 않으면서 예약(현금·수량)만 쥐고 있게 된다 — 목적을 가리지 않고 닫는다(보호 청산은 12단계의 `sync_all`이 새 의도로 다시 건다). `AWAITING_APPROVAL`은 T2가 남긴 `WAITING_APPROVAL` 실행의 것이라 닫지 않는다(체크포인트에서 재개된다). 이 선택은 가정 A-EXE-3에 적었다. T6의 동결은 두 트랜잭션이다: 주문 동결(`freeze_orders`, 실행 영역의 내구성 트랜잭션)이 먼저 커밋되고, 그 수를 실은 `system.trader_stopped`가 둘째 내구성 트랜잭션으로 간다. 둘 사이에 죽으면 다음 시작의 5단계와 주문 복구가 같은 결과로 수렴한다.

api(`ApiLifecycle`, 예산 `API_SHUTDOWN_BUDGET_S`): A1(1) `ops.begin_shutdown()` / A2(3) `await ops.close_streams()` / A3(8) `await ops.stop_server(serving, API_SHUTDOWN_GRACE_S)` / A4(10) `supervisor.stop_all(timeout_s=1.0)`, heartbeat `STOPPED` + `beat_once()`, `close_ledger()`, 워치독 `disarm()`·`stop()`. `run_both`: `ApiLifecycle.shutdown()`(하드스톱 10초) → `TraderLifecycle.shutdown()`(하드스톱 `SHUTDOWN_BUDGET_S`). 합이 45초 = `STOP_GRACE_PERIOD_S`.

### 9.4 종료 코드

| 코드 | 상수 | 언제 |
|---|---|---|
| 0 | `EXIT_OK` | 정상 종료(T12·A4). 단계 일부가 실패했어도 순서를 마쳤으면 0(`WARNING`으로 남는다) |
| 1 | — | `start()`(1~8단계)의 예상 밖 예외, CLI 하위 명령의 실패 |
| 70 | `EXIT_WATCHDOG` | 루프 정지, essential 태스크의 반복 사망(재시작 없는 것은 한 번), 시작 12~14단계의 반복 실패(§9.2), 도는 중에 드러난 계좌 불일치(§6.3.3) |
| 75 | `EXIT_LOCKED` | 락을 못 잡음 |
| 78 | `EXIT_CONFIG` | 설정 오류, 스키마·프로필 불일치, 실거래 관문 |
| 124 | `EXIT_HARD_STOP` | 종료 예산 초과 |

## 10. W4-03 CLI·탐침

### 10.1 `app/cli.py`

```python
DOCTOR_SIM_START: Final = time(10, 0)                         # KIWOOM_ENV=sim의 doctor가 쓰는 배속 시계의 시작(KST, 연속 거래 중)
def main(argv: Sequence[str] | None = None) -> int: ...       # 엔트리 포인트 kiwoom-agent
def build_parser() -> argparse.ArgumentParser: ...            # 아키텍처 14.6절의 문법 그대로
def with_changes[S: SettingsBase](settings: S, **changes: object) -> S: ...   # 필드 이름으로 덮어쓴 새 설정(아래)
```

`argparse`만 쓴다. 모든 하위 명령은 종료 코드를 정수로 돌려주고, `AgentError`에 `exit_code`가 있으면 그것을, 없으면 1을 쓴다. 오류 출력은 `safe_message_ko`와 `problems`(이름만)뿐이다. 무거운 import는 하위 명령 함수 안에서 한다(`admin env-example`이 브로커 스택을 끌어오지 않게). 통합 테스트는 자식 프로세스에서 `main(sys.argv[1:])`만 부른다.

| 명령 | 설정 | 락 | 동작 |
|---|---|---|---|
| `migrate` | common | 쥔다 | `storage.migrate.migrate(settings, wall=SystemClock(), ids=SystemIdFactory())`(동기. 스키마 + 시드 + kv `meta/*`) → `MigrateReport`의 요약(`created`, `applied`, `seeded`)을 출력. 멱등 |
| `trader` | trader | 1단계 | `asyncio.run(run_trader(build_trader_app(settings)))`(조립은 루프가 생기기 전에 돈다, §8.1). `clock_kind`가 `VIRTUAL`이면 78. `KIWOOM_ENV=sim`이면 원장을 새로 만들지 않으므로 다시 띄울 때는 새 `DATA_DIR`이 필요하다(까닭은 아래 `dev`의 2번) — 개발은 `dev`, 시연은 `sim day`를 쓴다 |
| `api` | api | — | `asyncio.run(run_api(build_api_app(settings)))` |
| `dev` | 둘 다 | trader 것 | `KIWOOM_ENV=sim`(기본값)이면 아래 **`dev`의 준비**를 먼저 한다. `t = build_trader_app(…)`, `a = build_api_app(…, ApiOverrides(trader_clock=t.clock))` → `asyncio.run(run_both(t, a))` |
| `sim day …` | — | — | `simday = importlib.import_module("kiwoom_agent.app.simday")` → `return simday.cli(<"sim day" 뒤의 인자 그대로>, serve=_serve_hook)`. 인자 해석·설정·실행은 전부 `simday`의 것이다(`testing.md` 7.1절, 가정 A-SIM-2). 같은 웨이브(W4-04) 산출물이라 정적 import를 두지 않는다 |
| `doctor …` | trader | 아래 | §10.3 |
| `export [--date D \| --from D --to D] [--data-dir DIR]` | trader | §10.2 | `ReportingPort.export`. 날짜가 없으면 `KIWOOM_ENV=sim`일 때 `settings.sim_trade_date`, 그 밖에는 오늘(KST) — `doctor --ledger`(§10.3)와 같은 규칙이다. `--data-dir DIR`: `with_changes(settings, data_dir=DIR, state_dir=DIR / "state")`로 바꾼 설정으로 돈다. 프로필은 환경이 정하고(아무것도 주지 않으면 `sim-live`) 원장은 `DIR/<프로필>/ledger.sqlite3`(없으면 78), 락은 그 프로필의 `trader.lock`, 산출물은 `DIR/<프로필>/reports/<D>/`다. `sim day`의 실행 디렉터리를 그대로 준다. 그날이 `SIM_TRADE_DATE`와 다르면 `--date`를 함께 준다 |
| `backup` | trader | §10.2 | `MaintenancePort.backup` |
| `restore FILE` | common | 쥔다(못 쥐면 75) | api가 살아 있으면(`healthcheck.check(ProcessKind.API, …)`가 건강 — 원장을 읽을 수 있을 때만 판정된다) 거부(75). `storage.backup.restore_ledger(settings, Path(FILE), wall=SystemClock(), ids=SystemIdFactory())`(동기. 보관·검증·교체·마이그레이션·세션 폐기까지 — `storage.md` 8.4절, 가정 A-STO-4) → 감사 행(아래) → `RestoreReport` 요약. 런북 §12.4 |
| `calendar import FILE` | common | 쥔다(못 쥐면 75) | `storage.migrate.import_reference(settings, Path(FILE), wall=SystemClock(), actor=<CLI 행위자>)`(동기. 연도 행·`market_days`·수수료·세율을 한 트랜잭션으로 — `storage.md` 4.6절) → 감사 행(아래) → `ImportReport` 요약 |
| `admin hash-password` | — | — | 비밀번호를 받아 `api.auth.hash_password(password)`의 결과를 **작은따옴표로 감싼 한 줄**로 표준 출력에 낸다(해시의 `$`를 Compose가 보간하지 못하게 — 아키텍처 15.3절. 그 밖의 것은 표준 출력에 쓰지 않는다). 표준 입력이 터미널이면(`sys.stdin.isatty()`) `getpass.getpass()`(에코 없음), **아니면 표준 입력의 첫 줄**을 줄바꿈만 떼고 쓴다 — 파이프에서 `getpass`를 부르면 터미널을 찾아 멈춘다. 빈 비밀번호는 2 |
| `admin env-example` | — | — | `render_env_example()`을 표준 출력으로 |
| `admin check-env [FILE]` | — | — | `scan_env_file` → `unknown_setting_names` → `load_trader_settings(env_file=FILE, use_process_env=False)`와 `load_api_settings(...)`. 문제를 이름으로만 나열, 있으면 78 |
| `api openapi --out F \| --check [F]` | — | — | `api.openapi.write_openapi(Path(F))` → 0 / `check_openapi(Path(F))`(기본 `web/openapi.json`)가 거짓이면 1 |

**`doctor`의 조립**(`doctor.py`는 `app.trader`·`runtime`을 import하지 못하므로 — 규칙 6 — 락과 조립은 여기서 한다): `opts = DoctorOptions(…)` → `needs_network(opts)`가 거짓이면 `asyncio.run(run_doctor(settings, opts, out=sys.stdout))`. 참이면 (1) `ProcessLock(settings.lock_path).acquire()`(trader가 돌고 있으면 75 — 토큰·WS 세션의 주인은 하나, I-5) (2) `tools = build_offline_tools(settings, overrides)`, `await tools.open()`. `overrides`는 `KIWOOM_ENV=sim`(자가 시험)일 때만 `TraderOverrides(clock=ScaledClock(kst_instant(settings.sim_trade_date, DOCTOR_SIM_START), settings.sim_speed))`이고 그 밖에는 `None`이다 — 장중 단계까지 돌고, `SIM_CLOCK`은 보지 않는다 (3) `sim = build_inproc_sim(settings, clock=tools.clock)` → `stack = build_broker_stack(settings, clock=tools.clock, rng=tools.rng, redactor=tools.redactor, db=tools.db, kv=tools.kv, events=tools.events, broker_log=tools.broker_log, orders=tools.orders, tasks=tools.supervisor, sim=sim)`. `sim`이 있으면 `tools.supervisor.spawn("sim.pump", sim.run, restart=False, essential=True)` → `await sim.wait_started()`(돌리지 않으면 틱도 체결도 오지 않는다, §8.1) (4) `report = await run_doctor(settings, opts, out=sys.stdout, deps=DoctorDeps(…, stack=stack))` (5) `finally`: `await stack.realtime.stop()` → `await stack.aclose()` → `sim`이 있으면 `sim.stop()` → `await tools.supervisor.stop_all(timeout_s=5.0)` → `await tools.close()` → 락 해제. 종료 코드는 `report.exit_code`.

**`with_changes`**: `type(settings).from_mapping({이름: getattr(settings, 이름) for 이름 in settings.model_fields_set} | changes)`(core `with_runtime_overrides`와 같은 식). 직접 준 값과 바꾼 값만 넘기고 나머지는 기본값에서 다시 나온다 — `model_fields` 전부를 넘기면 모든 설정의 출처가 `env`가 되어 kv `system/config`와 `/api/system/config`가 틀린 출처를 보인다. 교차 검증을 다시 거친 새 설정이고(`ConfigError`는 78), 환경은 다시 읽지 않는다. `export --data-dir`, `dev`, `_serve_hook`이 쓴다.

**`dev`의 준비**(`KIWOOM_ENV=sim`일 때만. `mock`·`prod`의 `dev`는 `trader`·`api`와 똑같이 운영자가 `migrate`한 `DATA_DIR`을 쓴다):

1. `settings.sim_clock`이 `virtual`이면 `scaled`로 한다(주지 않았을 때뿐 아니라 `.env.example`을 복사한 `.env`에 `SIM_CLOCK=virtual`이 적혀 있을 때도 — 주었는지가 아니라 값으로 정한다). `scaled`와 `system`은 그대로 둔다. `virtual`은 `sim day`의 것이라 그대로 두면 조립이 거부한다(§8.2의 2행).
2. **실행 디렉터리를 매번 새로 만든다**: `run = simday.new_run_dir(settings.profile_dir, settings.sim_trade_date, settings.sim_seed)`(`sim day`와 같은 함수와 같은 이름 모양, 같은 지연 import. `testing.md` 7.1절) → `settings = with_changes(settings, sim_clock=…, data_dir=run, state_dir=run / "state")`. 까닭: 시뮬레이터의 계좌는 메모리에만 있고 배속 시계는 매번 `SIM_TRADE_DATE` 08:20에서 다시 시작한다. 지난 실행의 원장을 이어 쓰면 브로커에 없는 보유가 대사의 차단성 차이가 되어 `HALTED`로 뜬다.
3. `migrate(settings, wall=SystemClock(), ids=SystemIdFactory())` → api 설정은 `_serve_hook`의 2번과 같은 방법으로 그 디렉터리를 보게 한다 → 실행 디렉터리와 `http://<host>:<API_PORT>`를 한 줄씩 출력한다.

전송은 프로세스 안 시뮬레이터다(§8.1의 (c)).

**감사 행**: `restore`와 `calendar import`는 성공한 뒤 `tools = build_offline_tools(trader 설정)` → `await tools.open()` → 한 트랜잭션 `tools.audit.append(tx, AuditEntry(at=tx.wall, actor=<CLI 행위자>, source=CommandSource.CLI, action="cli:restore" | "cli:calendar_import", target=<파일 이름>, outcome=AuditOutcome.OK, detail=<보고서의 수치>))` → `await tools.close()`로 남긴다(trader 설정을 못 읽으면 `WARNING`만 남기고 0으로 끝난다 — 본 작업은 이미 끝났다).

**`_serve_hook(settings: TraderSettings, clock: Clock, port: int | None) -> AbstractAsyncContextManager[str]`**(`simday.ServeHook` 모양. `sim day --serve`가 같은 프로세스에서 api를 띄우는 길이다 — `simday`는 `app.api_main`을 import하지 못한다):

1. `base = load_api_settings()`(대시보드 계정·세션 비밀은 프로세스 환경과 `.env.api`에서. `ConfigError`는 그대로 올린다 → 78).
2. 그날의 원장을 보게 한다: `with_changes(base, **{이름: getattr(settings, 이름) for 이름 in CommonSettings.model_fields if getattr(settings, 이름) != getattr(base, 이름)})`(★ 공통 설정은 그날의 trader 것, api 전용 설정은 환경의 것. 값이 같은 것은 넘기지 않아 출처가 그대로 남는다).
3. `api = build_api_app(api_settings, ApiOverrides(port=port, watchdog=NullWatchdog(), trader_clock=clock))` → `await api.start()` → `yield f"http://{host}:{api.server.bound_port}"`(`host` = `api_settings.api_host`, 그것이 `0.0.0.0`이면 `127.0.0.1`) → 나갈 때 `await api.shutdown("sim_finished")`.

### 10.2 trader가 돌고 있을 때의 `export`·`backup`

1. `ProcessLock.acquire()`가 되면(= trader가 멈춰 있다) `tools = build_offline_tools(settings)` → `await tools.open()` → 포트를 직접 부르고 → `await tools.close()`, 락을 놓는다.
2. `LockHeldError`면 원장에 **명령으로 넣는다**: `new_command(ReportExport(...) 또는 BackupRun(), source=CommandSource.CLI, actor="cli:<user>", idempotency_key="cli-" + SystemIdFactory().uuid(), wall_now=…)` → `tools = build_offline_tools(settings, lock_held=False)`(`LedgerRole.CLIENT` — `commands`·`audit_log` 삽입만 되는 쓰기 연결, 가정 A-STO-3) → `await tools.open()` → `tools.db.write`로 `tools.commands.insert(tx, cmd)` → `SystemClock().sleep(1.0)`마다 `tools.commands.get(id)`를 읽어 끝나기를 기다린다(상한 = 명령 TTL + `CONTROL_LONG_COMMAND_TIMEOUT_S`) → `await tools.close()`. `succeeded`면 산출물 경로를 출력하고 0, 아니면 `error_code`를 출력하고 1.
3. `restore`와 `calendar import`는 trader가 돌고 있으면 거부한다(75). 캘린더의 실시간 수정은 `calendar.set_day` 명령의 일이다.

### 10.3 `app/doctor.py`

import는 `core`, `obs`, `broker`, `storage`, `reporting.invariants`뿐이다(아키텍처 4.3절 규칙 6, 가드 A6). 그 밖의 것은 `DoctorDeps`로 받는다.

```python
PROBE_MIN_SPACING_S: Final = 1.1

@dataclass(frozen=True, slots=True)
class DoctorOptions:
    orders: bool = False; capture: bool = False; read_only: bool = False; ledger: bool = False
    kit: bool = False; kit_target: str | None = None    # --kit [MODULE:OBJECT]. 값이 없으면 settings.kit_facade
def needs_network(opts: DoctorOptions) -> bool: ...     # --ledger·--kit이 하나도 없을 때 True

class ProbeStatus(StrEnum):
    PASS = "pass"; FAIL = "fail"; SKIP = "skip"; ERROR = "error"
@dataclass(frozen=True, slots=True)
class ProbeOutcome:
    probe: str; status: ProbeStatus; findings: tuple[ConformanceFinding, ...]; note: str = ""
@dataclass(frozen=True, slots=True)
class DoctorReport:
    conformance_id: int | None; probes: tuple[ProbeOutcome, ...]; switches: tuple[SwitchResult, ...]
    ledger_violations: tuple[str, ...]; kit_problems: tuple[str, ...]; capture_path: Path | None; exit_code: int

class SwitchVerdict(StrEnum):
    CONFIRMED = "confirmed"; CONTRADICTED = "contradicted"; UNVERIFIED = "unverified"
@dataclass(frozen=True, slots=True)
class SwitchResult:
    name: str; value: JsonPlain; verdict: SwitchVerdict; suggested: str | None; probes: tuple[str, ...]
SWITCH_PROBES: Final[Mapping[str, tuple[str, ...]]]       # 스위치(접두사 없는 이름) → 그 값을 확인하는 단계(아래 7)
def switch_results(values: Mapping[str, JsonPlain],
                   findings: Sequence[ConformanceFinding]) -> tuple[SwitchResult, ...]: ...   # 순수

@dataclass(frozen=True, slots=True, kw_only=True)
class DoctorDeps:                                    # cli.py가 채운다(§10.1). 네트워크 탐침에만 필요하다
    clock: Clock; wall: WallClock; redactor: Redactor
    db: DatabasePort; events: EventPublisher; broker_log: BrokerLogRepo; ops_repo: OpsRepo
    calendar: MarketCalendarPort
    stack: BrokerParts                               # build_broker_stack의 결과 그대로

class ProbeMemo: ...                                 # 탐침끼리 나눠 쓰는 가변 값(내용은 broker.md 9.1절 5번). 실행마다 새로
@dataclass(frozen=True, slots=True, kw_only=True)
class ProbeContext:
    settings: TraderSettings; clock: Clock; wall: WallClock; stack: BrokerParts
    calendar: MarketCalendarPort; capture: CaptureSink; redactor: Redactor; opts: DoctorOptions
    memo: ProbeMemo
ProbeFn = Callable[[ProbeContext], Awaitable[ProbeOutcome]]
PROBES: Final[tuple[tuple[str, ProbeFn], ...]]            # P1, P3~P10, P2 — 순서·절차·판정은 broker.md 9절
READ_ONLY_PROBES: Final[tuple[tuple[str, ProbeFn], ...]]  # P12 하나(주문 빌더를 부르는 코드가 없다)

class CaptureSink:
    def __init__(self, path: Path | None, redactor: Redactor, wall: WallClock) -> None: ...   # None = 버린다
    def write(self, probe: str, name: str, request: JsonPlain, response_text: str) -> None: ...
    def close(self) -> tuple[str, int] | None: ...   # (sha256, size). 캡처가 없거나 지웠으면 None
    leaked: bool                                     # close()가 비밀을 발견해 파일을 지웠다

async def run_doctor(settings: TraderSettings, opts: DoctorOptions, *, out: TextIO,
                     deps: DoctorDeps | None = None,
                     probes: Sequence[tuple[str, ProbeFn]] | None = None) -> DoctorReport: ...
```

실행 틀(탐침 하나하나가 무엇을 부르고 어떻게 판정하는지는 `broker.md` 9절이고 — 가정 A-BRK-5 — `ProbeFn`들도 이 파일에 둔다):

1. **모드**: `--ledger`·`--kit`은 탐침과 함께 쓰지 않는다(`--orders`·`--capture`·`--read-only`와 같이 오면 종료 2).
   - `--ledger`: `reporting.invariants`의 동기 진입점(가정 A-NTF-4)에 `settings.ledger_path`와 거래일(`KIWOOM_ENV=sim`이면 `settings.sim_trade_date`, 아니면 오늘 KST)을 넘겨 위반을 `ledger_violations`에 담는다. 락·브로커·`deps` 없음.
   - `--kit`: 정적 검사만. `load_kit(opts.kit_target or settings.kit_facade, kit_path=settings.kit_path)` → `judge_kit` → `kit_problems`(대상이 없으면 종료 2 — 단, `settings.kit_agent`가 있으면 그것만 본다. 적재 실패는 `ConfigError.problems`). **`settings.kit_agent`가 있으면** `load_object(settings.kit_agent, kit_path=settings.kit_path)`로 불러와 trader가 쓰는 모양(`agent.md` 4.4절: 클래스면 인자 없이 한 번 만들고, 그 객체나 함수를 위치 인자 하나로 부른다)이 되는지 **시그니처로만** 본다(만들지도 부르지도 않는다). 클래스면(`inspect.isclass(obj)`): `inspect.signature(obj).bind()`가 되고, `__call__`이 정의돼 있고(`any("__call__" in k.__dict__ for k in obj.__mro__)`. `callable(obj)`은 클래스면 언제나 참이라 쓰지 않는다), `inspect.signature(obj.__call__).bind(None, None)`이 된다(앞의 것이 `self`). 그 밖: `callable(obj)`이고 `inspect.signature(obj).bind(None)`이 된다. 시그니처를 읽을 수 없으면(`ValueError`) 그 검사 하나만 건너뛴다. 어긋나면 `kit_problems`에 `KIT_AGENT: <사유>`를 더한다 — 여기서 놓치면 행사 당일 trader가 78로 끝날 때 처음 안다. 세 함수는 `broker.starterkit.facade`의 것이다(`app/doctor.py`는 `llm`을 import하지 못한다). 끝에 운영자 확인 질문을 출력한다(문항은 `broker.md` 9.2절 `--kit` 행, 가정 A-BRK-4). 동적 확인은 `KIWOOM_BROKER_IMPL=kit`으로 보통의 `doctor`를 돌리는 것이다.
2. **환경**: 탐침은 `KIWOOM_ENV=mock`(과 자가 시험용 `sim`)에서만 `PROBES`로 돈다. `prod`에서는 `--read-only`가 있어야 하고 그때는 `READ_ONLY_PROBES`만 돈다. `--read-only`는 `prod` 전용이고 `--orders`와 함께 쓸 수 없다. 조건이 안 맞으면 종료 2(네트워크 호출 0건). `deps`가 없으면 `ValueError`(호출자의 버그).
3. **실행**: 목록(`probes` 인자가 있으면 그것 — 테스트용)을 순서대로. 탐침마다 실행 조건을 본다 — `--orders`가 없으면 P7~P9는 `SKIP`; `--orders`인데 `calendar.phase(clock.now())`가 `CONTINUOUS`가 아니면 `SKIP`(사유 기록); P10의 장중 전용 단계는 탐침 함수가 스스로 건너뛴다. 탐침 사이에 `clock.sleep(PROBE_MIN_SPACING_S)`를 둔다(같은 TR의 호출 사이 간격은 탐침 함수가 같은 상수로 지킨다 — 프로덕션 limiter 위에 한 겹 더). **실패한 호출을 되풀이하지 않는다.** 탐침의 예외는 `ERROR`로 적고 다음으로 간다(`CancelledError` 제외). `ProbeOutcome.status`는 발견 사항에서 나온다: 하나라도 `passed=False`면 `FAIL`, 전부 `None`이면 `SKIP`, 아니면 `PASS`. P2는 발급 간격 때문에 10분쯤 걸린다는 안내를 시작할 때 출력한다. P11은 자동화하지 않는다.
4. **캡처**(`--capture`): `settings.conformance_dir / "<UTC yyyymmddTHHMMSSZ>-<profile>.jsonl"`(디렉터리 0700, 파일 0600)에 한 줄씩 `{"at", "probe", "name", "request", "response"}`. `request`는 `Redactor.redact_json` 뒤 직렬화한 글에 `codec.mask_accounts`를 적용한 값, `response`는 `redact_text(response_text)`다(탐침이 넘기는 `response_text`는 이미 계좌가 가려져 있다 — `broker.md` 9.1절 4번). 닫을 때 파일 전체를 `contains_secret`으로 다시 훑고, 걸리면 파일을 지우고 `leaked = True`(종료 1).
5. **기록**: 한 트랜잭션으로 `conformance_id = broker_log.save_conformance(tx, ConformanceRun(env, started_at, finished_at, passed, failed, skipped, artifact_id), findings)`(셋은 발견 사항의 `passed`가 True·False·None인 수), 캡처가 남았으면 그 앞에 `ops_repo.add_artifact(tx, Artifact(kind=ArtifactKind.CONFORMANCE_JSONL, rel_path, sha256, size_bytes, created_at, created_by=<CLI 행위자, §2.1>))`, 그리고 `conformance.finished(ConformanceFinished(conformance_id, passed, failed))`. 기록 실패는 `ERROR`로 출력하고 종료 1(탐침 결과는 화면에 이미 나갔다).
6. **종료 코드**: 전부 `PASS`·`SKIP`이면 0 / `FAIL`·`ERROR`·불변식 위반·킷 문제·캡처 누출·기록 실패가 있으면 1 / 실행 조건 불충족 2 / 75 / 78.
7. **스위치 표**(아키텍처 2.3절 W-2): 탐침을 돌린 실행은 끝에 와이어 스위치마다 한 줄을 출력한다 — 이름, 현재 값, 판정, 근거 단계. 목록과 값은 `broker.kiwoom.spec.wire_switch_values(deps.stack.wire)`다(전부 나온다 — 안 본 것이 보여야 한다). `SWITCH_PROBES`는 `broker.md` 9.2절 표에서 그 스위치를 "제안"에 적은 단계들이고, `P12.<단계>`는 단계 이름이 같은 것으로 본다. 판정은 위에서부터 첫 일치다.

| 판정 | 조건 |
|---|---|
| `contradicted`(틀림) | 발견 사항 가운데 `suggested_switch`(접두사 없는 이름)가 이 스위치인 것이 있다. 제안 값이 있으면 함께 찍는다 |
| `confirmed`(확인) | `SWITCH_PROBES`의 단계 가운데 하나라도 이번에 `passed=True`다 |
| `unverified`(미확인) | 그 밖(건너뜀, 탐침이 없는 스위치) |

출력은 탐침마다 한 줄(`P3 PASS 계좌 확인`), 그 아래에 `passed`가 True가 아닌 발견 사항마다 한 줄(`  <probe_id> FAIL|SKIP <detail>` — False가 `FAIL`, None이 `SKIP`이다. 탐침이 `PASS`여도 확인하지 못한 단계가 있으면 여기에 보인다), 발견 사항의 제안(`suggested_switch=suggested_value`), 스위치 표, 끝의 요약(탐침 수, 확인하지 못한 단계(`passed=None`)의 수, 확인·틀림·미확인 스위치의 수)이다. 표는 종료 코드를 바꾸지 않는다(틀림은 이미 그 단계의 `FAIL`이다). 계좌번호·토큰은 `mask_tail`·`***`로만 나온다.

## 11. 실패 처리

"아키텍처" 열은 16절 실패 모드 표의 행이다. 없는 것은 이 문서가 정한다.

| 실패 | 탐지 | 대응 | 패키지 | 아키텍처 |
|---|---|---|---|---|
| 로그 줄에 비밀이 남음 | 완성된 줄의 리터럴 스윕(§3.2) | 줄을 `log_redaction_failed`로 교체 | W1-03 | I13 |
| 장수 태스크가 죽음 | Supervisor 감독 루프 | 백오프 재시작 + `system.component_status` | W1-03 | 5.7절 |
| essential 태스크가 10분에 5번 죽음 | 사망 시각 덱 | `on_fatal` → 종료 70 → 재시작 정책 | W1-03 | F47 경로 |
| 이벤트 루프 정지 | 워치독 스레드(도장 30초 없음) | 종료 70 | W1-03 | F47 |
| 종료 예산 초과 | 하드스톱 기한 | `os._exit(124)` | W1-03, W4-02 | F48 |
| heartbeat 쓰기 실패 | `StorageError` | `WARNING`, 다음 주기에 재시도. 읽는 쪽은 stale로 본다 | W1-03 | F49 |
| trader 이중 실행 | `flock` | 종료 75 | W1-03 | F52 |
| 작업 지각 | `run` 3단계 | `missed` 기록 + 알림, 오래된 슬롯은 실행하지 않는다 | W2-21 | F62 |
| 작업 예외·제한 시간 | `run` 8단계 | `error` 기록 + 알림, 재시도 없음 | W2-21 | — |
| 작업 도중 프로세스 종료 | T6, 다음 시작 5단계 | `interrupted`. `RETRYABLE_JOBS`는 규칙 R로 한 번 재실행 | W2-21, W3-18 | F45 |
| 캘린더에 해당 연도 없음 | `plan_day`, 가드 G2 | `HALTED(calendar_missing)`, 거래일 작업 없음, `plan_day`가 날마다 `error`로 끝나 알림 | W2-21, W3-18 | F23 |
| 개장 미확인 | `market_open_check` 마지막 슬롯 | `market.open_unconfirmed` + `PAUSED(market_not_open)`. 근거가 생기면 `confirm_open`이 푼다 | W3-18 | F22 |
| 날짜를 넘긴 주문 | `close`의 `expire_orders`, 다음 `pre_market`의 `expire_prev` | `OrderExecutionPort.expire_day_orders` | W3-18 | F44 |
| 백업 무결성 실패 | `MaintenancePort.backup`의 예외 | `maintenance_daily`의 `backup` 단계 실패 → 작업 `error` 알림, 나머지 단계는 진행 | W3-18 | F63 |
| APScheduler 내부 이벤트 | 리스너 → 유한 큐 | `WARNING aps_event`(정상에서는 0건) | W3-18 | — |
| 거래 상태를 원장에 못 씀 | `halt`의 쓰기 실패(`StorageError`, 뜻밖의 예외) | 거울만 바꾸고 5초마다 재기록 | W3-07 | F49 |
| 핵심 쓰기 실패(`critical=True`) | `Database`의 fault 리스너 | `note_ledger_fault()` → 거울이 즉시 `HALTED(ledger_fault)`, 효과 루프가 재기록 | W3-07, W4-01 | F49 |
| 정지·kill의 취소가 남음 | 대상 주문·미결 취소가 있다(§6.1.6) | 10초마다 6번, 그 뒤 없어질 때까지 60초마다 다시. 60초가 지나면 `control.cancel_orders` 경보 — HTS에서 직접 취소 | W3-07 | — |
| 취소를 지금 보낼 수 없음(인증·주문 경로·원장 고장, 시작 10단계 전, 안전 모드, 계좌 불일치) | `cancel_ready()`가 거짓 | `deferred`로 답하고 미뤄 둔다. 다시 허용되면 보낸다. `KillResult`에 남은 주문 수 | W3-07, W3-08 | F08, F49 |
| 디스크 부족 / 시계 오차 | `SystemGuard.check_once` | 진입 차단(`entry_blocks`) + `system.resource_warning`. 청산은 계속 | W3-07 | F50 / F14 |
| 충돌 루프 | `startup_check` | 안전 모드: 9~11단계와 브로커를 부르는 루프·작업·명령 없음, `HALTED(crash_loop)` | W3-07, W4-02 | F46 |
| 계좌 지문 불일치 | `AccountGuard.verify` | `broker.account_mismatch` + `KILLED(account_mismatch)`, `broker_allowed()` 거짓: 10~12단계와 브로커를 부르는 루프·작업·명령 없음. 도는 중에 드러나면 종료 70, 다음 시작이 이 모습으로 남는다 | W3-07, W4-01, W4-02 | F09 |
| 인증 치명 오류 | `broker.auth_failed(fatal, latched)` 흡수 | `HALTED(broker_auth)` | W3-07 | F08 |
| 저장된 런타임 설정 행이 무효 | `RuntimeSettingsService.load` | 그 행만 무시 + `WARNING` | W3-07 | — |
| 명령 처리기 예외·제한 시간 | 디스패처 매핑(§7.1.2) | `failed(handler_error \| timeout)`, 루프는 계속 | W3-08 | — |
| 명령 실행 중 종료·충돌 | T6, 다음 시작 5단계 | `failed(interrupted)`; kill·pause는 재대기 후 제한 모드에서 재실행 | W3-08 | F54 |
| 명령 만료·중복 | `expire_due`, 유일 키 | `expired` / 같은 행 반환 | W3-08 | F55 |
| 디스패처의 원장 쓰기 실패 | `LedgerUnavailableError` | `halt(LEDGER_FAULT)` + 5초 쉼 | W3-08 | F49 |
| 스키마·프로필 불일치 | 2단계 `open_ledger` | 종료 78(trader는 마이그레이션하지 않는다) | W4-02 | F51 |
| 시작 시 브로커 불통 | 9·10단계의 `BrokerError`·`TimeoutError`, 대사의 `FAILED`, 뜻밖의 예외 | 60초마다 9단계부터 재시도(상한 없음), 180초 넘으면 `degraded` + 알림. `HALTED`로 만들지 않는다 | W4-02 | 7.7.1절 |
| 시작 12~14단계의 예외 | `_step`(§9.2) | 알림, 5초 뒤 그 호출만 다시. 5번이면 종료 70(안전 모드에서는 포기하고 다음으로) | W4-02 | — |
| 장 마감 직전의 재시작으로 `pre_close`가 빠짐 | 부팅 따라잡기의 규칙 E4·R(§5.3) | `last_order_at` 전이면 맨 먼저 한 번 실행 | W2-21, W3-18 | 12.1절 |
| 시뮬레이터 펌프의 죽음(`KIWOOM_ENV=sim`) | `Supervisor`(재시작 없는 essential) | 종료 70 | W4-01 | — |
| 그래프 실행 중 충돌 | 5단계 `cleanup_tx` | `ABANDONED` + 미청구 의도 `CANCELED` | W4-02 | F30 |
| 비정상 종료 | 3단계: 이전 heartbeat가 `STOPPED`가 아님 | `system.unclean_shutdown_detected` + 복구 단계 | W4-02 | F45 |
| 종료 단계의 예외·기한 초과 | `StepReport(ok=False)` | 다음 단계로 진행, 보고서에 남김 | W4-02 | 7.7.3절 |
| api 서버가 뜨지 못함(포트 사용 중, lifespan 실패) | `serve_forever`의 `ApiStartupError`, `API_STARTUP_TIMEOUT_S` | heartbeat `DOWN`, 원장 닫기, 종료 1(재시작 정책). trader는 영향 없음 | W4-02 | F53 |
| 체크포인트 파일을 못 엶 | 8단계 `open_checkpoints()`가 False | 에이전트 `disabled`, 나머지 단계 진행 | W4-01, W4-02 | F32 |
| 탐침 호출 실패·탐침 함수의 예외 | 발견 사항의 `passed=False` / 실행 틀의 `except` | 반복하지 않고 `FAIL`·`ERROR` 기록 후 다음 탐침, 종료 1 | W4-03 | 14.6절 |
| 캡처 파일에 비밀 | 닫을 때 스윕 | 파일 삭제, 종료 1 | W4-03 | I13 |

## 12. 런북

### 12.1 첫 배포 (`mock`)

1. `.env`(trader)와 `.env.api`를 만든다(`kiwoom-agent admin env-example` 참고) → `kiwoom-agent admin check-env .env`가 0으로 끝나야 한다.
2. `kiwoom-agent admin hash-password`가 낸 한 줄을 **작은따옴표까지 그대로** `DASHBOARD_PASSWORD_HASH=` 뒤에 붙인다(`.env.api`).
3. `kiwoom-agent migrate`(compose의 `migrate` 서비스). 원장·시드·kv `meta/*`가 생긴다.
4. `kiwoom-agent doctor`(장중이면 `--orders --capture`)로 와이어 가정을 확인한다. 한 번도 안 돌리면 `probe_never_run` 경고가 매일 온다. 모의에서는 장중에 `--orders`까지 돌려야 없어진다. 끝에 나오는 스위치 표(§10.3의 7)에서 `contradicted`인 것은 제안 값을 설정에 넣고 다시 돌린다.
5. `trader`, `api`를 띄운다. `healthcheck`가 healthy, 대시보드 헤더의 프로필이 `mock-live`인지 본다(I-11).
6. 새 원장은 `PAUSED(fresh_ledger)`로 뜬다(I-6). `/system`에서 `broker`·`stream`이 `ok`, 직전 전체 대사가 `CLEAN`인지 확인한 뒤 `trading.resume`(프로필 이름 입력).
7. `notify.test`로 Telegram을 확인한다. 첫 왕복 전까지는 카나리 한도가 적용된다(I-7).

### 12.2 `UNKNOWN` 주문

1. `order.unknown` 알림 뒤에는 먼저 기다린다 — 해소기가 조회로 닫는다(아키텍처 7.2절).
2. `needs_operator`가 되면(그 종목은 `UNKNOWN_ORDER`로 차단돼 있다) 대시보드의 주문 상세에서 후보를 보고, HTS에서 실제 주문·체결을 확인한다.
3. 브로커에 있으면 `order.resolve_unknown`(`adopt`, 후보가 여럿이면 `broker_order_no` 지정), 없으면 `declare_absent`.
4. `reconcile.run`으로 전체 대사가 `CLEAN`·`HEALED`인지 본다. 차단성 차이가 남으면 `reconcile.resolve_diff`.
5. 거래 상태가 `HALTED`면 §12.3.

### 12.3 정지 사유별 조치

풀기의 기본형: 원인 해소 → `trading.reset`(사유를 하나씩 확인, `HALTED`·`KILLED` → `PAUSED`) → `trading.resume`(전제: 브로커 세션, 계좌 지문, 깨끗한 전체 대사).

**남은 주문부터 본다**: `trading.kill`의 결과가 `orders_left > 0`이거나 `deferred`이면, 또는 `control.cancel_orders` 경보가 왔으면 아직 체결될 수 있는 주문이 있다. 시스템은 계속 취소를 시도하지만 기다리지 말고 **HTS에서 직접 취소한다**(대사가 그 결과를 원장에 맞춘다).

| 사유 (상태) | 확인할 것 | 조치 |
|---|---|---|
| `fresh_ledger`, `startup`, `operator` (`PAUSED`) | 컴포넌트 상태, 대사 | `trading.resume` |
| `market_not_open` (`PAUSED`) | 임시 휴장·지연 개장 공지 | 개장이 확인되면 자동 복귀. 휴장이면 `calendar.set_day` |
| `daily_loss`, `consecutive_losses` (`HALTED`) | 당일 손익, 판단 기록 | 다음 거래일 `pre_market`에서 자동 해제(사유가 이 둘뿐이고 대사가 깨끗할 때). 당일 재개는 기본형 |
| `drawdown` | 낙폭의 원인 | 기본형. 한도를 바꾸려면 환경 변수(재시작) |
| `reconcile_mismatch` | `/system`의 대사 차이 | 차이마다 `reconcile.resolve_diff` → `reconcile.run`이 깨끗 → 기본형 |
| `execution_fault` (청산도 막힘) | 초과 체결·주문 내역 | HTS에서 직접 정리 → `reconcile.run` → 기본형 |
| `order_path_fault` (취소까지 막힘) | 주문 응답과 방향(I-9) | HTS에서 미체결을 직접 취소 → 정지 상태에서 `doctor --orders`로 와이어 가정 재확인 → 기본형 |
| `broker_auth` (취소까지 막힘) | 앱 키, 허용 IP, 키움 공지 | 살아 있는 주문은 HTS에서 직접 취소 → 원인 해결 → trader 재시작(래치 해제) → 기본형 |
| `ledger_fault` (취소까지 막힘) | 디스크, 원장 파일, `doctor --ledger` | 살아 있는 주문은 HTS에서 직접 취소 → 원인 해결 → 재시작 → 기본형. 이 정지는 원장에 적히지 못했을 수 있다: **재시작하면 저장된 상태로 돌아온다**(`RUNNING`이었으면 거래가 이어진다). 뜬 뒤 상태를 확인하고 필요하면 먼저 정지한다(`trading.pause`). 확신이 없으면 재시작 전에 `TRADING_RESUME_AFTER_RESTART=false`를 넣는다. 손상이면 §12.4 |
| `crash_loop` | 직전 로그의 종료 코드·스택(워치독은 stderr에 남긴다) | 컨테이너를 멈추고 `SYSTEM_CRASH_LOOP_WINDOW_S`(300초)가 지난 뒤 다시 띄운다 → 기본형 |
| `calendar_missing` | 해당 연도의 캘린더(연도 행이 없다) | trader를 멈추고 `calendar import FILE` → 다시 띄운다(부팅 `plan_day`가 자동 해제). 연도는 있는데 하루가 틀린 것이면 운영 중에 `calendar.set_day` |
| `operator_kill` (`KILLED`) | 명령 결과의 `orders_left`, `deferred`, `cancel_pending` | 0이 아니거나 미뤄졌으면 살아 있는 주문은 HTS에서 직접 취소 → 기본형 |
| `account_mismatch` (`KILLED`) | 키와 계좌가 이 프로필의 것인가. 이 상태에서는 브로커를 부르는 명령이 전부 `precondition_failed`이고 `trading.reset`도 지문이 맞을 때까지 거부된다 | **키가 틀렸다**: 바로잡고 재시작 → 기본형. **`KIWOOM_ACCOUNT_NO`가 틀렸다**(옛 번호가 남았다): 고치거나 비우고 재시작 → 기본형. **같은 계좌의 키만 재발급했다**(저장된 방법이 `app_key`일 때만 생긴다): `KIWOOM_ACCOUNT_NO`를 넣고 재시작한다(계좌 계열로 다시 고정, 로그 `account_guard_repinned`) → 기본형. **계좌를 정말 바꾼다**: 이 원장을 이어 쓰지 않는다 — `deploy.md` 10절의 계좌 교체 절차를 따른다(kv `meta/account`를 손으로 고치지 않는다) |

### 12.4 복원

1. `trader`, `api`를 **둘 다** 멈춘다(api가 살아 있으면 `restore`가 75로 거부한다).
2. `.env`에 `TRADING_RESUME_AFTER_RESTART=false`를 넣는다(복원 직후 자동 재개 금지).
3. `kiwoom-agent restore <백업 파일>` — 락을 쥐고, 현재 원장을 `backups/pre-restore-*`로 보관한 뒤 무결성 검사·교체·마이그레이션을 하고, 대시보드 세션을 전부 폐기하고 체크포인트 파일을 지운다(`storage.md` 8.4절) → `kiwoom-agent doctor --ledger`.
4. 띄운다. 시작 복구와 전체 대사가 백업 이후의 체결·보유를 **브로커 기준으로** 맞춘다(`ledger_adjustments`). 차이가 차단성이면 `HALTED(reconcile_mismatch)`로 뜬다 → §12.3. 승인을 기다리던 실행은 `ABANDONED`가 되고(F32), 대시보드는 다시 로그인해야 한다.
5. 상태가 `PAUSED(startup)`이면 대사·포지션·보호 계획을 눈으로 확인하고 `trading.resume`. 2의 설정을 되돌린다.

### 12.5 해마다 넣는 자료: 캘린더와 세율 (2027년 것은 2027-01-04 전에)

시드의 2027년 캘린더는 추정(`projected`)이고 세율은 2026-12-31에 끝난다. 넣기 전에는 만료 30일 전부터 `tax_schedule_missing`, 해가 바뀐 뒤에는 `calendar_projected` 경고가 날마다 온다(§5.1).

1. 파일 둘을 만든다(모양은 `storage.md` 4.5절): `"kind": "krx_calendar"`(그 해 전체의 휴장일과 특수 개장 — 1월 첫 거래일의 10:00 개장 포함, 연도 `"status": "final"`)와 `"kind": "fee_tax"`(`taxes`에 2027-01-01부터의 매도세율. 수수료가 바뀌었으면 `fees`도). 근거는 거래소와 국세청의 공지이고, 확인한 날을 `verified_on`에 적는다.
2. 장이 닫힌 뒤 `trader`를 멈춘다 → `kiwoom-agent calendar import <캘린더 파일>` → `kiwoom-agent calendar import <세율 파일>`(명령은 같고 파일의 `kind`로 갈린다. 둘 다 0. 75면 trader가 아직 돈다. 검증 오류가 있으면 아무것도 쓰지 않는다).
3. 띄운다. 기대 결과: 다음 `plan_day`부터 두 경고가 없고, 대시보드의 캘린더가 그 해를 "확정"으로 보여 주며, 2027-01-04의 일정이 10:00 개장 기준이다.

캘린더 파일은 그 연도 전체를 대신한다(그 해에 `calendar.set_day`로 고친 날도 지워진다). 하루만 고칠 때는 운영 중에 `calendar.set_day`를 쓴다.

### 12.6 `close`나 `eod_report`가 돌지 않은 날 D

같은 날 다시 떴으면 부팅 따라잡기가 스스로 돌린다(§5.3의 E3·R). 날이 바뀌었으면:

1. D의 살아 있던 주문은 다음 거래일 `pre_market`이 닫고(`expire_prev`), 보유와 현금은 그 대사가 맞춘다. 따로 할 일은 없다 — 상태가 `CLEAN`·`HEALED`인지만 본다.
2. `kiwoom-agent export --date D`(trader가 돌고 있어도 된다, §10.2). D의 일일 리포트가 없으면 이 명령이 원장에서 만들어 저장한다(`notify_reporting.md` 5.1.2절. 알림은 다시 보내지 않는다).
3. 기대 결과: 종료 0, `<DATA_DIR>/<프로필>/reports/D/`에 리포트와 CSV가 있고 대시보드의 리포트 목록에 D가 있다.

### 12.7 멈췄다 이어 가기의 시연 (승인 대기 중 재시작)

그래프가 체크포인트에서 이어지는 것을 보여 주는 절차다. 자동 시험은 S09(`tests/e2e/test_s09*`)다.

1. 준비(`mock`, 장중): `.env`에 `APPROVAL_MODE=manual`, `APPROVAL_TTL_S=900`(재시작보다 넉넉히), `TRADING_RESUME_AFTER_RESTART=true`(거짓이면 재시작이 `PAUSED`가 되어 대기 중인 진입을 취소한다) → 재시작 → 상태 `RUNNING`.
2. `agent.run_now`. 진입 제안이 나오면 승인 요청이 온다. 실행 상세가 `WAITING_APPROVAL`이다. `run_id`와 모델 호출 수를 적어 둔다.
3. 결정하지 않은 채 `trader`를 멈춘다(`docker compose stop trader`). 종료 코드 0. 다시 띄운다.
4. 기대 결과: 같은 `run_id`가 `WAITING_APPROVAL`로 남아 있고 같은 승인이 대기 목록에 있다. 승인하면 그 실행이 이어져 주문을 내고 `DONE`이 된다. 모델 호출 수는 그대로다(다시 판단하지 않는다).
5. 유효 시간 안에 결정하지 않으면 승인은 만료되고 실행은 주문 없이 끝난다 — 이것도 정상이다. 끝나면 1의 설정을 되돌린다.

## 13. 테스트 계획

공통(`testing.md` 2절의 규약): 파일은 `tests/unit/<package>/test_<module>[_<topic>].py`, 디렉터리별 `conftest.py`·`__init__.py` 없음. 시간이 흐르는 테스트는 `@virtual`(자동) 또는 `@virtual(auto=False)` + `await clock.advance(s)`(수동)로 쓰고 `clock`은 키워드 인자로 받는다. 벽시계는 `FakeWallClock`. 실제 시간을 기다리는 단위 테스트는 없다(호출 단계 2초 상한). 원장 확인은 저장소 포트나 `testkit.db.ledger_rows`로 한다(`LedgerViews`는 W4-04 산출물이라 웨이브 1~3에서 쓰지 못한다). 같은 웨이브나 뒤 웨이브의 구현이 필요한 포트는 `testkit.fakes`의 가짜(`PortSpy`, `FakeBroker`, `RecordingEvents`, `RecordingNotifier`, `SpyDatabase`)나 **테스트 파일 안의 지역 스텁**으로 대신한다. 날짜는 `testkit.dates`(`D0`, `D_LATE_OPEN`, `D_HOLIDAY`, `D_SAT`). 아래 "필요한 것"은 §16의 A-TST-1에 모았다.

### 13.1 W1-03 — `tests/unit/obs/`, `tests/unit/runtime/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `obs/test_redact.py` | `test_literal_and_encoded_forms` | 등록한 비밀의 원문·URL 인코딩·JSON 이스케이프 꼴이 전부 `***` |
| | `test_patterns_r1_to_r4` | Bearer, `/bot…/`, 헤더 줄, `키=값`·JSON 키가 가려진다 |
| | `test_keys_not_overmatched` | `idempotency_key`, `run_key`, `dedupe_key`, `client_key`의 값은 그대로 |
| | `test_short_secret_ignored`, `test_redact_json_is_pure` | 6자 미만 미등록 / 입력 객체 불변 |
| `obs/test_logging.py` | `test_json_line_keys` | 키가 `LOG_KEYS` ∪ {`exc_type`, `exc`}의 부분집합, 없는 값은 생략 |
| | `test_context_propagates_to_child_task` | `log_context(run_id=…)` 안에서 만든 태스크의 로그에 `run_id` |
| | `test_canary_secret_sweep` | 카나리 비밀을 `msg`·`extra`·예외 문구에 넣어도 출력에 없다 |
| | `test_quiet_loggers`, `test_configure_idempotent` | `httpx`·`httpx2` INFO 미출력 / 두 번 불러도 핸들러 1개 |
| `runtime/test_tasks.py` | `test_spawn_restarts_with_backoff` | 예외 뒤 1초·2초·4초(지터 고정 rng) 재시작, `drain_changes`에 `BACKOFF` |
| | `test_stable_run_resets_backoff` | 60초 이상 산 뒤의 사망은 1초부터 |
| | `test_essential_five_deaths_calls_on_fatal` | 600초 안 5번 → `on_fatal(name)` 1회, 이후 재시작 없음 |
| | `test_cancel_propagates`, `test_stop_all_order_and_stragglers` | `stop` → 내부 코루틴이 `CancelledError`를 봄 / 끝나지 않은 이름 반환 |
| | `test_launch_named_and_duplicate` | 태스크 이름 = `name`, 살아 있는 같은 이름은 `ValueError` |
| `runtime/test_heartbeat.py` | `test_rows_and_seq` | 한 번의 기록에 프로세스 행 + 등록 행, `seq` 증가, `wall_at`은 벽시계 |
| | `test_status_transition_emits_event` | `OK → DOWN`에 `system.component_status`(notify), 첫 기록은 무이벤트 |
| | `test_probe_exception_is_degraded`, `test_write_failure_does_not_raise` | 탐침 예외 → `DEGRADED` / 쓰기 실패에도 루프 생존 |
| | `test_api_mode_writes_no_events` | `events=None`이면 이벤트 0건 |
| | `test_waits_on_pacer_and_wake` | 주기 대기가 주입한 `pacer`의 `wait_for`로만 일어난다(업무 시계를 60배로 돌려도 기록 수 불변). `wake()`는 즉시 한 번 더 쓴다 |
| `runtime/test_watchdog.py` | `test_check_once_stall_70`, `test_hard_stop_124`, `test_disarm` | 순수 판정값 70 / 124 / None(스레드를 띄우지 않고 `check_once`만 부른다) |
| | `test_null_watchdog_has_no_timers` | `NullWatchdog.run_stamp_loop()`이 타이머 없이 대기하다 취소로 끝난다. `exit_now` → `SystemExit(code)` |
| | `test_exit_writes_stderr_json` | `exit_fn` 대역에 코드 전달, stderr에 JSON 한 줄 |
| `runtime/test_lock.py` | `test_second_acquire_fails_75` | 같은 경로의 두 번째 `ProcessLock`(같은 프로세스 — `flock`은 열린 파일 단위다) → `LockHeldError.exit_code == 75`, `holder_pid == os.getpid()` |
| | `test_release_idempotent`, `test_lock_holder_pid` | 두 번 해제 무해 / 쥔 쪽 pid 반환 |

필요한 것: **testkit 없음**. W1-03은 `testkit.virtual`(W1-04)·`testkit.ids`(W1-06)·`testkit.fakes`(W1-10)와 같은 웨이브라 그것들을 쓰지 못한다(부록 A 규칙 2). 테스트 파일마다 지역 스텁을 둔다: `_ManualClock`(`Clock` + `WallClock` 구현. `advance(s)`가 대기 중인 `sleep`·`wait_for`를 시각 순으로 깨운다 — 30줄 안쪽), 고정 값을 돌려주는 `_Rng`, 기록만 하는 `DatabasePort`·`HeartbeatRepo`·`EventPublisher`. 테스트는 보통의 `asyncio.run`으로 돌고 실제 타이머를 쓰지 않는다. 임시 파일은 pytest의 `tmp_path`.

### 13.2 W2-21 — `tests/unit/scheduler/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_plan.py` | `test_normal_day_slots` | `D0`: 아키텍처 12.1절의 괄호 시각(08:00, 08:15, 08:30, 09:01~09:15 ×15, 09:10~14:50, 15:08, 15:35, 15:50, 20:30, 00:05) |
| | `test_late_open_day_shifts` | `D_LATE_OPEN`: 개장 기준 슬롯이 1시간 뒤로, 고정 시각 작업은 그대로 |
| | `test_closed_day_and_missing_calendar` | `D_HOLIDAY`·`D_SAT`: `plan_day`·`maintenance_daily`만 / 연도 없음: `calendar_ok=False` |
| | `test_specs_match_catalogue` | `manual_allowed` 집합 = `MANUAL_JOB_IDS`, 10개 전부 존재, 사이클 제한 시간 식 |
| | `test_run_keys_unique`, `test_next_plan_slot`, `test_to_json_shape` | 유일 / 00:05 전·후 / §4.1.3의 키 |
| | `test_catch_up_rules` | G·E1·E2·E3·E4·R 각각의 표 사례(개장 전, 장중, 15:13, 15:18 뒤, 장 종료 뒤, `INTERRUPTED`, `SKIPPED`의 두 사유). E4의 `pre_close`는 놓친 `pre_market`보다 앞, 재시도 슬롯이 이미 있으면 없음 |
| `test_runner.py` | `test_guard_order_and_reasons` | G1~G8이 순서대로 `skipped(reason)`, G2는 `halt(CALENDAR_MISSING)` 호출. G6은 `BROKER_JOBS` 전부에서 `safe_mode`·`account_mismatch`로 갈린다(작업 미호출) |
| | `test_single_flight_overlap`, `test_slot_runs_once` | 겹침 `skipped(overlap)` / 같은 `run_key` 두 번째는 기존 행 반환·이벤트 없음 |
| | `test_late_beyond_grace_is_missed` | 61초 늦은 사이클 → `missed` 행 + `scheduler.job_finished(MISSED)`, 작업 미호출. `CATCH_UP`·`MANUAL`·`BOOT`는 판정 없음 |
| | `test_timeout_and_exception_recorded` | `error_type` `timeout` / 클래스 이름, 메시지는 가림 통과 |
| | `test_cancel_leaves_running_row` | 취소 시 행은 `RUNNING`, `CancelledError` 재전파 |
| | `test_late_open_confirmation_passes_guard` | 근거가 있으면 G7에서 `confirm_open` 후 실행 |
| | `test_replan_today_only`, `test_run_job_manual_slot` | 다른 날은 무동작 / `slot="c7"` → `run_key`가 `…:c7` |
| | `test_catch_up_leaves_out_broker_jobs` | `broker_allowed()`가 거짓이면 `BROKER_JOBS`의 슬롯을 부르지도 기록하지도 않고 나머지는 돈다 |
| | `test_boot_fails_without_plan` | 계획을 게시하지 못한 부팅 → `RuntimeError`, 다시 부르면 슬롯 이름이 `boot-<instance_id>-2` |
| | `test_stopping_returns_none`, `test_drain_cancels_after_deadline` | 기록 없음 / 취소 수 |
| `test_clock_driver.py` | `test_future_only_registration` | `apply_plan` 뒤 힙에 `due > now`만 + 다음 `plan_day` |
| | `test_virtual_day_order` (`@virtual`) | `run(start, end)`가 계획 순서대로 `dispatch`, 트리거 `VIRTUAL` |
| | `test_pause_stops_waking`, `test_replan_replaces_date` | 일시 정지 뒤 무발화 / 같은 날짜 슬롯 교체 |

필요한 것: `MarketCalendar`(W1-05) + 임시 원장·시드(`testkit.db`의 `ledger_template`·`open_db` 픽스처), `@virtual`, `FakeWallClock`, `SeqIdFactory`, `RecordingEvents`. `KvRepo`는 실제 구현(W1-02), `OpsRepo`(W2-15, 같은 웨이브)와 서비스 포트는 `PortSpy`나 지역 스텁.

### 13.3 W3-07 — `tests/unit/control/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_trading_state.py` | `test_transition_table_matches_core` | 모든 `(상태, 트리거)`를 돌려 표에 있으면 `plan_trading_change`의 결과, 없으면 `IllegalTransition` |
| | `test_change_is_durable_versioned_event` | `durable=True, critical=True`, `version + 1`, 같은 트랜잭션의 `trading.state_changed` |
| | `test_idempotent_no_write`, `test_expect_version_stale` | 변화 없으면 쓰기 0 / `StaleStateError.current` |
| | `test_halt_reason_mapping` | §6.1.4 표의 16개 사유 전부 |
| | `test_halt_never_raises_mirror_only` | 원장 실패(`StorageError`와 뜻밖의 예외 둘 다) → 거울만 바뀜, `permits(ENTRY)` 거짓, 재기록 성공 |
| | `test_note_ledger_fault_is_sync_mirror_only` | 원장 쓰기 없이 거울이 `HALTED(ledger_fault)`, `permits`가 즉시 거짓, 효과 루프가 재기록. 두 번 불러도 한 번 |
| | `test_permission_matrix` | `permits`·`permits_cancel`이 `core.transitions`와 일치(상태 × 사유 × 목적) |
| | `test_enforce_per_state` | §6.1.6 표의 포트 호출·필터·사유, `EnforceOutcome`의 여덟 값 |
| | `test_joined_enforce_returns_at_its_own_deadline` (`@virtual`) | 기본 기한(60초)의 집행이 확인을 기다리는 동안 5초 기한으로 합류한 호출은 5초에 `cancel_pending`·`orders_left`가 채워진 결과를 받고, 앞의 태스크는 끝까지 간다 |
| | `test_kill_that_cannot_cancel_is_deferred` | `cancel_ready()`가 거짓인 네 경우마다 취소 0건, `deferred=True`, `orders_left` = 살아 있는 주문 수. 허용되면(`set_order_path_ready(True)`) 효과 루프가 취소한다 |
| | `test_pending_cancel_survives_reset` | `KILLED{broker_auth}` → reset → 그 전에 낸 주문만 `CancelReason.KILL`로 취소, 뒤에 낸 주문은 그대로. 뒤이은 `HALTED`가 KILL의 미결을 덮지 않는다 |
| | `test_effects_retry_and_alert_once` | 주문이 남으면 10초마다 6번, 그 뒤 60초마다. 60초에 `control.cancel_orders` 이벤트 1건, 없어지면 더 부르지 않는다 |
| | `test_event_intake` | 5가지 이벤트 → 대응 호출, 부팅 전 이벤트는 무시 |
| | `test_finalize_startup_table` | §6.1.7의 5행. 두 번 불러도 결과가 같다 |
| | `test_fresh_ledger_initial_row` | 첫 행 `PAUSED{fresh_ledger}` version 1, 이벤트 `from=None` |
| `test_runtime_settings.py` | `test_spec_table` | 11개 키의 형·범위·기본값·방향이 §6.2.1과 같다(코어와 문서의 동기화 검사) |
| | `test_set_rejections` | §6.2.3의 1~6 각각의 오류 코드와 `detail` |
| | `test_prod_tighten_only`, `test_equal_value_no_write` | prod에서 느슨한 쪽 거부·조이는 쪽 허용 / 버전 불변 |
| | `test_set_writes_row_event_config` | 한 트랜잭션에 행 + `trading.settings_changed` + kv `system/config`, 리스너 호출 |
| | `test_load_ignores_bad_rows` | 무효·prod에서 느슨한 행 무시, 나머지 적용 |
| `test_system_guard.py` | `test_disk_and_skew_blocks` | 문턱 양쪽에서 `entry_blocks`·경고 |
| | `test_warning_edge_and_repeat` | 진입 시 1건, 600초 뒤 1건, 그 사이 0건 |
| | `test_is_crash_loop_boundary` | 창 안 4회 거짓, 5회 참, 창 밖 제외 |
| | `test_unclean_shutdown_detection` | 이전 heartbeat 상태별 |
| | `test_account_guard_table` | §6.3.3의 방법 4종 × 저장값 5종(계열 규칙: `tr`로 고정한 뒤 `account_no`로 봐도 같은 지문), 불일치 시 `halt(ACCOUNT_MISMATCH)`, 로그·이벤트에 지문 원문·계좌번호 없음. `KIWOOM_ACCOUNT_NO`가 `tr`이 준 계좌와 다르면: 새 원장 → 고정하지 않고 `ok=False` / 그 계좌로 이미 고정된 원장 → `ok=False`. `sim`이면 대조하지 않는다 |

필요한 것: `open_db` 픽스처 + 실제 저장소(W1-02, W2의 것), `EventLog`(`testkit.events`), `SpyDatabase`(쓰기 실패 주입), `FakeBroker`(`account_identity`의 결과·`NotSupported` 주입), `@virtual`, `FakeWallClock`. `IntentSink`·`OrderExecutionPort`는 `PortSpy`. `AccountGuard`의 두 함수 인자는 테스트 안의 순수 함수로 준다.

### 13.4 W3-08 — `tests/unit/control/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_dispatcher.py` | `test_all_21_types_have_handlers` | `build_handlers`의 키 = `COMMAND_CATALOGUE`의 키 |
| | `test_restricted_mode_claims_only_allowed` | 제한 모드에서 `RESTRICTED_COMMAND_TYPES`만 실행, 나머지는 `pending` 유지 |
| | `test_lanes` | 긴 명령 실행 중에도 kill이 즉시 청구된다. 같은 차선은 1개 |
| | `test_priority_then_id_order`, `test_expired_never_runs` | 순서 / 만료 → `expired` + 이벤트, 처리기 미호출 |
| | `test_result_mapping` | §7.1.2 표의 8행(상태·오류 코드·`result`) |
| | `test_started_finished_events_same_tx` | 청구와 `command.started`, 종료와 `command.finished`가 각각 한 트랜잭션. 두 이벤트의 `subject` = id, `correlation` = `ids.command_correlation(id)` |
| | `test_recover_requeues_kill_fails_others` | `RERUN_ON_RESTART_TYPES`는 `pending`, 나머지 `failed(interrupted)` |
| | `test_interrupt_on_shutdown`, `test_audit_row_for_non_dashboard` | T6 동작 / telegram·cli 명령만 감사 행 |
| | `test_audit_watcher` | `login` 성공·실패, `login_lockout` → 보안 이벤트, 커서는 부팅 시 최댓값 |
| `test_handlers_state.py` | `test_kill_pause_preconditions` | kill·pause 각 전제의 오류 코드, `KillResult`의 여섯 값 = `enforce`의 결과(취소를 미룬 경우 포함) |
| | `test_pause_does_not_hold_up_a_kill` (`@virtual`) | `HALTED`에서 진입 주문의 취소가 확인되지 않는 동안 `trading.pause`가 `PAUSE_ENFORCE_WAIT_S` 안에 `succeeded`이고, 바로 뒤에 넣은 `trading.kill`이 그 직후 청구된다 |
| | `test_broker_commands_refused_without_broker` | `broker_allowed()`가 거짓이면 [B]의 명령 전부가 `precondition_failed`(`detail.why`)이고 포트 호출 0건. kill·pause는 된다 |
| | `test_resume_reconciles_once_and_checks_account` | resume이 계좌 확인과 자기가 돌린 대사 1회를 거친 뒤에만 전이한다. 직전 대사가 방금 끝난 `SCHEDULE`·`CLEAN`이어도 `run(FULL, COMMAND)` 1회. 확인을 기다리던 차이가 그 대사에서 `BLOCKING`이 되면 `precondition_failed`이고 상태는 `PAUSED` 그대로 |
| | `test_reset_preconditions_and_audit` | reset 전제의 오류 코드, 감사 행. 사유에 `account_mismatch`가 있고 지문이 아직 맞지 않으면 거부 |
| `test_handlers_orders.py` | `test_flatten_preconditions_and_draft` | 상태·시각·보유 없음의 오류 코드, 초안 필드, `APPROVED`만 `submit` |
| | `test_flatten_partly_filled_entry` | 진입 주문이 일부 체결된 종목: 의도·주문의 선점 취소 → 다시 읽은 포지션(그 사이의 체결 포함) 전량의 의도 하나 |
| | `test_flatten_reports_only_running_exits` | 이미 청산 중 / 게이트 거절(규칙 id. `S06`이면 `already_exiting`) / 선점 미확인 / 한 종목의 예외가 각각 `skipped`의 사유로 나오고 `intent_ids`에는 진행 중인 것만 있다. 한 종목의 실패가 다른 종목을 막지 않는다 |
| | `test_blocked_exit_is_resubmitted` | `BLOCKED` 두 번 뒤 `SUBMITTED` → 같은 `intent_id`. 기한까지 `BLOCKED` → 그 의도를 닫고 사유 `blocked` |
| | `test_calendar_missing_is_market_closed` | `CalendarMissing` → flatten·manual_exit·run_now가 `market_closed`(`handler_error`가 아니다) |
| | `test_cancel_and_cancel_all_filters` | cancel의 전제, cancel_all의 범위별 `OrderFilter` |
| | `test_manual_exit_draft` | `disabled`, 초안 필드(수량 null = 전량, `urgency` → 가격 방식) |
| | `test_resolve_unknown_stale` | `StaleStateError` → `precondition_failed` |
| | `test_approval_decide_by_id`, `test_approval_decide_by_number` | `approval_id`만 오면 nonce 없이 결정된다(대시보드) / 번호와 nonce가 오면 전체가 같을 때만(Telegram), 다르거나 없으면 `not_found`. 닫힌 승인 → 현재 상태 |
| `test_handlers_ops.py` | `test_run_now_does_not_wait`, `test_run_job_running` | 결정적 `run_id`로 바로 반환 / `job_running` 오류, `RUNNING` 반환 |
| | `test_settings_set_delegates`, `test_calendar_set_day_replans` | `RuntimeSettingsService.set` 위임 / 재계획·자동 해제, 지난 날·연도 행 없음 → `precondition_failed` |
| | `test_block_unblock_reason_rules` | 차단 사유 규칙(`OPERATOR`만 손으로 푼다) |
| | `test_reconcile_run_failed_is_success`, `test_resolve_diff_modes` | `FAILED`도 성공한 명령 / `accept_broker`·`keep_block`·남은 차이 |
| | `test_export_range_cap`, `test_backup`, `test_notify_test_disabled` | 기간 상한(`EXPORT_MAX_DAYS`) / 산출물 경로 / `disabled` |

필요한 것: `open_db` + 실제 명령·감사·계좌·승인·알림 저장소(W1-02, W2), `FakeBroker`, `RecordingNotifier`, `@virtual`, `testkit.builders`(포지션·주문·차이·승인 빌더), `EventLog`. 서비스 포트(`IntentSink`, `OrderExecutionPort`, `ReconcilerPort`, `ApprovalPort`, `CyclePort`, `SchedulerPort`, `ReportingPort`, `MaintenancePort`, `PortfolioPort`)는 `PortSpy`. `TradingStateService`·`RuntimeSettingsService`·`AccountGuard`는 같은 웨이브(W3-07)라서 `handlers.py`의 Protocol 셋(`TradingStateOps`, `RuntimeSettingsOps`, `AccountGuardLike`)을 구현한 지역 스텁으로 대신한다. 테스트도 `control.trading_state` 등을 import하지 않는다. 실제 결합은 W4-01의 `test_ports_wired`가 본다.

### 13.5 W3-18 — `tests/unit/scheduler/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_jobs.py` | `test_ten_jobs_registered` | `JOBS`의 키 = `JobId` 전부 |
| | `test_step_order_<job>`(작업별) | §5.1 표의 포트 호출 순서·인자(필터, 사유, 범위, 트리거) |
| | `test_step_failure_isolated` | 한 단계가 예외여도 뒤 단계가 실행되고 `JobStepError` |
| | `test_pre_market_auto_release_conditions` | 네 조건 각각을 깨면 해제 없음, 전부 참이면 `apply(AUTO_RELEASE)` |
| | `test_pre_market_intraday_variant` | 개장 뒤에는 `backfill` 건너뜀 |
| | `test_open_check_confirm_and_last_slot` | 근거 → `confirm_open`; 마지막 슬롯 무근거 → 이벤트 + `halt(MARKET_NOT_OPEN)` |
| | `test_plan_day_calendar_missing_and_release` | 없음 → `halt` + 작업 `error` / 생김 → `AUTO_RELEASE` |
| | `test_config_warnings` | 5개 코드 각각의 조건. 세율: 한 묶음만 오늘 덮는 행이 없음 → `none`, 30일 안에 끝나고 뒤를 잇는 행이 없음 → `expires <날짜>`, 뒤를 잇는 행이 있음 → 경고 없음. 모의에서 `orders_visible()`이 None이면 `probe_never_run`(`orders`) |
| | `test_warmup_stops_on_mismatch` | `verify()`가 맞지 않으면 `stream` 단계를 하지 않고 `JobStepError` |
| | `test_morning_notice_enqueue` | `dedupe_key`, 사실 키, `notice_texts=None`의 내장 문구 |
| `test_aps_driver.py` | `test_future_only_and_ids` | 과거 슬롯 미등록, id = `run_key`, `misfire_grace_time is None` |
| | `test_apply_plan_replaces_date` | 같은 날짜 등록 교체 + 다음 `plan_day` |
| | `test_fire_dispatches_once` | `await driver._fire(slot)`을 직접 부른다 → `runner.dispatch(slot, JobTrigger.SCHEDULE)` 1회(실제 발화를 기다리지 않는다) |
| | `test_shutdown_recipe` | `pause` → `drain` → `shutdown(wait=False)` 뒤 남은 태스크·경고 없음 |
| `test_boot.py` | `test_boot_runs_plan_then_catch_up_in_order` | 부팅 `plan_day`(슬롯 `boot-<id>`) 뒤 따라잡기가 계획 순서·순차 |
| | `test_start_before_last_order_runs_pre_close` | 15:13 시작: 기록 없음 / `INTERRUPTED` / `ERROR` 기록 각각 `pre_close`가 맨 먼저 한 번. `OK` 기록이면 없음. 15:19 시작이면 없음 |

`test_aps_driver.py`는 보통의 이벤트 루프에서 돈다(`@virtual`이 아니다 — APScheduler는 실제 타이머를 걸고 가상 루프는 그것을 거부한다). 그래도 실제 시간을 기다리지 않는다: 등록 검사는 먼 미래의 날짜(`date(2099, 1, 5)` 같은 값)로 계획을 만들어 `scheduler.get_jobs()`를 읽고(시작하지 않은 스케줄러는 대기 중인 작업을 돌려준다), 발화는 `_fire`를 직접 부른다. 실제 발화와 `ClockJobRunner`와의 일치는 W5-01의 `tests/integration/scheduler/test_aps_parity.py`가 본다(`testing.md` 8절). 필요한 것: W2-21의 것 + `RecordingNotifier`, `FakeBroker`, 서비스 포트의 `PortSpy`. `scheduler/jobs.py`가 부르는 다른 영역(W3)의 포트는 전부 `PortSpy`다.

### 13.6 W4-01 — `tests/unit/app/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_build_trader.py` | `test_build_is_pure` | **보통의 동기 테스트**(`async`도 `@virtual`도 아니다): 이벤트 루프가 없는 곳에서 `build_trader_app`이 끝난다. 파일·소켓·원장을 열지 않고(네트워크 가드 + 임시 디렉터리 비어 있음), 버스의 구독이 0건(`bus.stats() == ()`)이고, Supervisor가 띄운 태스크가 없다 |
| | `test_ports_wired` | `TraderApp`의 포트 속성이 전부 채워지고 프로토콜을 만족(`isinstance` 대신 속성 검사), 원장의 fault 리스너가 `note_ledger_fault`. 늦은 결합(`trading_state.bind_effects`, `risk.bind`, `order_manager.bind`, `reconciler.bind`, `EventWriter.bind_notifier`)이 각각 한 번(메서드를 기록형으로 바꿔 센다) |
| | `test_every_subscription_once` | `ops.subscribe_bus()` 뒤 `bus.stats()`의 이름이 겹치지 않고 `risk`, `stops`, `approval.sweeper`, `agent.runs`, `notify.poller.results`, `marketdata`를 포함한다. `market.add_tick_listener`가 `stops.on_tick`으로 정확히 한 번 불린다 |
| | `test_broker_allowed` | 계좌 확인 전 / 불일치 / 안전 모드 → 거짓, 확인이 맞으면 참 |
| | `test_inproc_sim_ticks` (`@virtual`) | `KIWOOM_ENV=sim`, 덮어쓰기는 시계뿐: `app.sim`이 있고 `sim.pump`가 7단계·재시작 없음·essential. 그 루프를 돌리고 종목을 등록하면 틱이 `sinks`에 닿는다. 전송을 덮어쓰면 `app.sim is None`이고 루프도 없다 |
| | `test_overrides_take_effect` | 시계·전송·모델·`connect` 덮어쓰기가 해당 구성 요소에 닿는다 |
| | `test_live_gate` | 실거래 설정 + 덮어쓰기 → `ConfigError`; `mock` + `overrides.clock` → `ConfigError`; `VIRTUAL` + 시계 없음 → `ConfigError` |
| | `test_transport_choice` | §8.1의 (a)~(d): 덮어쓰기 우선 / `sim` + 두 주소 → 내장 시뮬레이터 없음 / `sim` 기본 → 내장 / `mock` → `None` |
| | `test_reprice_interval_gate`, `test_rng_is_seeded` | 재호가 주기가 짧으면 `ConfigError` / 같은 `ids`면 같은 난수열 |
| | `test_offline_tools` | `build_offline_tools`는 I/O 없이 만들어지고(`SIM_CLOCK=virtual`이어도 된다) `open()` 뒤 캘린더가 읽힌다. `lock_held=False`면 명령 삽입만 되고 다른 쓰기는 `WriteNotAllowedError` |
| | `test_driver_and_watchdog_choice` | 시계 종류별 구동기·워치독 |
| | `test_loop_specs_cover_12_2` | §8.2의 표와 같다: 이름 유일, 단계 값 유효, `needs_broker`는 `stops.worker`뿐. 아키텍처 12.2절의 나머지 루프는 `AppOps`의 시작 함수가 띄운다 |
| | `test_heartbeat_probes_registered` | 7개 component |
| `test_build_api.py` | `test_api_has_no_event_writer`, `test_asgi_usable_without_start` | heartbeat `events is None` / `ops.open_ledger()`만 하고 `asgi`에 `/healthz`를 보내면 응답한다(`AsgiClient`) |
| | `test_trader_clock_override` | `ApiOverrides.trader_clock`을 주면 `deps.trader_clock.now()`가 그 시계의 값 |
| | `test_calendar_follows_system_config` | kv `system/config`의 세션 설정이 기본값과 다르면 `open_ledger()`와 `ApiCalendar.reload()`(실제로는 허브의 `prime()`이 부른다) 뒤 `last_order_at`·`entry_cutoff`가 trader의 것과 같다. 값이 없으면 기본값, trader가 바꾸면 다음 `reload()`부터 따른다 |
| `test_healthcheck.py` | `test_fresh_ok_stale_fail_stopped_fail` | 종료 코드 0 / 1 / 1, `STARTING`은 0 |

필요한 것: `make_settings`·`make_api_settings`(`sim` 프로필), 프로세스 안 시뮬레이터(W3-02·W2-07), `VirtualClock`, `ScriptedDecisionModel`, `FakeTelegram`, `block_network`(`testkit.guards`), `asgi_client`.

### 13.7 W4-02 — `tests/unit/app/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_lifecycle_start.py` | `test_stage_order` (`@virtual`) | heartbeat `stage`가 0→14로 단조 증가, 6단계에서 제한 모드, 14단계 뒤 전체 모드·`system.trader_started`. 11단계는 `before_stream` → `realtime.start` → `start_marketdata` 순서 |
| | `test_wait_started_semantics` | 14단계 도달 → True / 브로커 불통으로 `SYSTEM_STARTUP_TIMEOUT_S`가 지나면 False이고 재시도는 계속 / 다시 불러도 된다 |
| | `test_exit_codes_75_78` | 락 충돌 75, 스키마 불일치 78(락 해제됨) |
| | `test_kill_pending_at_boot` | 대기 중 kill이 6단계에서 `KILLED`, 10단계 뒤 취소 절차 |
| | `test_broker_down_retries_and_degrades` | 60초 간격 재시도, 180초 뒤 `degraded` 1회, 복구되면 14단계 도달 |
| | `test_failed_reconcile_is_retried` | 첫 전체 대사가 `FAILED`, 다음이 `CLEAN` → 60초 뒤 9단계부터 다시, 저장된 상태(`RUNNING`) 그대로 14단계. `HALTED`를 거치지 않는다 |
| | `test_unexpected_exception_is_not_the_end` | 9·10단계의 뜻밖의 예외 → 알림 1건(같은 예외는 한 번) 후 재시도. `stops.sync_all()`이 한 번 던지면 5초 뒤 그 호출만 다시 해서 14단계, 계속 던지면 5번째에 `exit_now(70, "startup_stage:12")`, 안전 모드면 끝내지 않고 14단계 |
| | `test_state_is_settled_before_any_service` | `finalize_startup`이 첫 13단계 루프와 `driver.start()`보다 먼저다. (a) 저장된 `RUNNING` + 깨끗하지 않은 복구 + 승인된 진입 (b) 저장된 `RUNNING` + `TRADING_RESUME_AFTER_RESTART=false` + 이미 결정된 승인 → 둘 다 낸 주문 0건 |
| | `test_safe_mode_skips_broker` | 5번째 시작: `HALTED(crash_loop)`가 9단계에서 적히고 14단계에 닿은 뒤 한 거래일을 더 돌려도(`pre_market`·`pre_close`·`close` 포함) 브로커 호출 0건. `stops.worker` 없음. 디스패처 전체 모드, `trading.flatten`은 `precondition_failed` |
| | `test_account_mismatch_leaves_the_ledger_alone` | `KILLED(account_mismatch)`, `orders.recover` 미호출. 한 거래일을 돌려도 9단계 뒤의 브로커 호출 0건, `orders`·`positions`·`equity_snapshots`가 시작 전과 같다 |
| | `test_sim_pump_before_first_call` | `app.sim.wait_started()`가 `ensure_session`보다 먼저, 종료에서는 `sim.stop()`이 `broker.aclose()` 뒤 |
| | `test_cleanup_tx_single_transaction` | 5단계의 정리가 등록 순서대로 한 트랜잭션, `None`을 돌려주는 함수 허용, 실패 시 `halt(LEDGER_FAULT)` 후 진행 |
| | `test_checkpoint_failure_disables_agent` | `open_checkpoints()`가 False → `agent_enabled is False`, 나머지 단계 진행 |
| `test_lifecycle_stop.py` | `test_step_order_and_deadlines` (`@virtual`) | T1~T12 호출 순서, T2·T3 병렬, 단계별 절대 기한, 늦은 뒤 단계도 `MIN_STEP_S`는 받는다 |
| | `test_virtual_start_and_stop_use_no_real_timers` (`@virtual`) | 시작 → 14단계 → `shutdown()`이 `real_io="none"`에서 `RealIoForbidden` 없이 끝나고 `clean is True` |
| | `test_t3_cancels_approved_intents_and_entry_orders` | `cancel_open`의 필터가 `states=(APPROVED,)`, `cancel_all`이 `ENTRY`·`SHUTDOWN`. `AWAITING_APPROVAL` 의도는 남는다. `broker_allowed()`가 거짓이면 `cancel_all`을 부르지 않는다 |
| | `test_step_failure_continues` | 한 단계 예외·시간 초과에도 뒤 단계 실행, `clean=False` |
| | `test_freeze_then_stopped_event` | T6: `freeze_orders()`가 먼저, 그 수가 `system.trader_stopped.orders_marked_unknown`에 실리고 둘째 쓰기가 `durable=True, critical=True` |
| | `test_shutdown_twice_same_report`, `test_shutdown_during_startup` | 같은 보고서 / `lifecycle.startup` 취소 뒤 정상 종료 |
| | `test_hard_stop_armed_and_disarmed` | `arm_hard_stop(35)` → 끝에 `disarm` |
| | `test_run_both_order` | A1~A4가 T1보다 먼저, 하드스톱 10초 뒤 35초 |
| `test_lifecycle_api.py` | `test_api_start_failure_marks_down` | `serve_forever`가 `ApiStartupError` → heartbeat `DOWN`, 원장 닫힘, 예외 전파 |
| | `test_api_shutdown_order` | A1 → A2 → A3(`grace_s = API_SHUTDOWN_GRACE_S`) → A4 |

필요한 것: `testkit.harness`가 W4-04(같은 웨이브)라서 쓰지 않는다. 두 가지 방식으로 만든다: (a) 단계 순서·기한 테스트는 `overrides.lifecycle` 없이 `TraderApp`의 속성을 `PortSpy`와 기록형 `AppOps`로 채운 지역 조립(`TraderLifecycle(app)`은 속성만 읽는다), (b) 통짜 시작·종료 테스트는 `build_trader_app` + `TraderOverrides`(`VirtualClock`, 프로세스 안 시뮬레이터, `ScriptedDecisionModel`, `connect=tracked_connect`, 기록형 `WatchdogLike`). `EventLog`, `SpyDatabase`, `ledger_template`.

### 13.8 W4-03 — `tests/unit/app/`

| 파일 | 테스트 | 단언 |
|---|---|---|
| `test_cli.py` | `test_parser_matches_14_6` | 아키텍처 14.6절의 모든 명령·옵션이 파싱된다 |
| | `test_check_env_reports_names_only` | 오타 변수 → 78, 출력에 값 없음 |
| | `test_env_example_roundtrip` | 출력이 `scan_env_file`로 읽히고 모르는 이름 0 |
| | `test_export_via_command_when_locked` | 락이 잡혀 있으면 `commands`에 `report.export`(`source=cli`) 삽입 후 대기, 성공 0·실패 1 |
| | `test_export_dates_and_data_dir` | 날짜가 없으면 `sim`은 `SIM_TRADE_DATE`, `mock`은 오늘(KST). `--data-dir DIR`이면 `DIR/sim-live/ledger.sqlite3`를 읽고 `DIR/sim-live/reports/<D>/`에 쓴다(환경의 `DATA_DIR`은 그대로 비어 있다). 원장이 없으면 78 |
| | `test_hash_password_from_pipe_and_terminal` | 파이프: 첫 줄만(끝의 줄바꿈이 없어도) 읽고 `getpass`를 부르지 않는다 / 터미널(대역): `getpass`. 표준 출력은 작은따옴표로 감싼 한 줄이고 벗긴 값이 `api.auth`의 검증을 통과한다. 빈 비밀번호 → 2 |
| | `test_dev_prepares_a_fresh_run` | `KIWOOM_ENV=sim`: `SIM_CLOCK`이 없거나 `virtual`이면 `scaled`, `system`은 그대로. `setting_sources`가 `env`라고 하는 것은 준 설정과 바꾼 셋(`SIM_CLOCK`, `DATA_DIR`, `STATE_DIR`)뿐이다. 부를 때마다 새 실행 디렉터리에 마이그레이션된 원장이 있고 trader와 api가 같은 원장을 본다. `mock`이면 디렉터리를 만들지 않는다 |
| | `test_restore_refused_when_locked`, `test_restore_refused_when_api_alive` | 75(복원 함수 미호출) / api heartbeat가 신선하면 75 |
| | `test_calendar_import_and_audit` | `import_reference`가 CLI 행위자로 불리고 `audit_log`에 `cli:calendar_import` 1행 |
| | `test_migrate_prints_report`, `test_exit_code_from_agent_error` | 빈 디렉터리에서 0과 요약 한 줄, 두 번째도 0 / `exit_code` 전달 |
| | `test_sim_day_delegates` | `sys.modules`에 넣은 대역 `kiwoom_agent.app.simday`의 `cli`가 `sim day` 뒤의 인자 그대로와 `serve=` 호출체를 받는다 |
| | `test_serve_hook_merges_settings` | 만든 `ApiSettings`의 ★ 공통 필드가 그날의 trader 설정과 같고 api 전용 필드는 환경의 것. 바꾸지 않은 설정의 출처(`setting_sources`)는 `default` 그대로다. `trader_clock`은 넘겨받은 시계. 포트 0으로 떴다가 내려간다 |
| | `test_doctor_holds_lock_and_cleans_up` | 탐침 실행 동안 락 보유(두 번째 `acquire` 실패), 끝나면 해제·스택 닫힘. `sim`이면 `sim.pump`가 첫 탐침 전에 떠 있고 끝에 멈춘다. `--ledger`는 락 없이 |
| `test_doctor.py` | `test_env_gates` | `prod`에서 `--read-only` 없이 2(호출 0건); `--read-only`면 `READ_ONLY_PROBES`만; `--ledger` + `--orders` → 2 |
| | `test_import_surface` | `app/doctor.py`의 import가 `core`·`obs`·`broker`·`storage`·`reporting.invariants`뿐(AST) |
| | `test_orders_probes_skipped_outside_session` | 장외 `--orders` → P7~P9 `SKIP` |
| | `test_no_retry_and_spacing` (`@virtual`) | 예외를 낸 탐침은 `ERROR` 한 번(재호출 0), 탐침 사이 가상 시각 차 ≥ `PROBE_MIN_SPACING_S`. `probes=` 인자로 대역 탐침을 넣는다 |
| | `test_status_from_findings` | `passed`가 False 하나 → `FAIL`, 전부 `None` → `SKIP`, 그 밖 `PASS`. 종료 코드 0/1 |
| | `test_unverified_steps_are_printed` | `get_holdings`가 빈 목록인 P4: 탐침 줄은 `P4 PASS …`이고 그 아래에 `  P4.get_holdings SKIP 행 없음 — 행 키 미확인`, 요약에 확인하지 못한 단계의 수. 제안이 없는 실패도 `  <probe_id> FAIL <detail>`로 나온다 |
| | `test_probes_against_simulator` (`@virtual`) | `sim` 프로필에서 `PROBES` 전체가 예외 없이 끝나고 P1·P3·P4·P5가 `PASS`(시뮬레이터 기본 방언) |
| | `test_kit_static_only` | `--kit`: 대역 킷 객체의 문제 목록이 `kit_problems`에, 네트워크 0건. 대상 없음 → 2. `KIT_AGENT`: 없는 이름·호출할 수 없는 값·인자를 받지 않는 함수·`__call__`이 없는 클래스·생성자가 인자를 요구하는 클래스 → `KIT_AGENT: …`와 종료 1. 맞는 함수와 `__call__(self, context)`를 가진 인자 없는 클래스는 만들지도 부르지도 않고 통과. `KIT_AGENT`만 있어도 돈다 |
| | `test_switch_table` | `switch_results`: 제안이 있으면 `contradicted`, 관련 단계가 통과하면 `confirmed`, 건너뛰었거나 단계가 없으면 `unverified`. 출력에 `wire_switch_values`의 이름이 전부 한 번씩. `SWITCH_PROBES`의 키가 모두 실제 스위치다 |
| | `test_capture_redacted` | 캡처 줄에 카나리 비밀·계좌번호 없음, 강제 주입 시 파일 삭제 + 종료 1 |
| | `test_results_saved_and_event` | `conformance_runs` 1행 + 발견 사항 + `conformance.finished`, 캡처 산출물 등록 |
| | `test_ledger_only_needs_no_deps` | `--ledger`는 `deps=None`으로 동작하고 위반이 있으면 1 |

필요한 것: `make_settings`(`sim` 프로필), 프로세스 안 시뮬레이터, `ledger_template`·`open_db`, `@virtual`, `canary`(캡처 가림), `block_network`, `capsys`. `app.simday`는 같은 웨이브(W4-04)라서 `sim day`와 `dev`의 테스트는 `sys.modules`에 넣은 대역(`cli`, `new_run_dir`)을 쓴다.

## 14. 패키지 표

| 패키지 | 파일 (부록 A와 같음) | critical | 추정 줄 수 (분할 지점) | 같은 웨이브에서 필요한 것 | 브로커·LLM·Telegram 없이 도는 수용 검사 |
|---|---|---|---|---|---|
| W1-03 | `obs/logging.py`, `obs/redact.py`, `runtime/tasks.py`, `runtime/heartbeat.py`, `runtime/watchdog.py`, `runtime/lock.py` | 예(비밀 가림) | 900 (`obs/` 430 + `runtime/` 470. 분할 지점 = `obs/`) | 받는 것 없음(테스트도 testkit 없이 — §13.1). 주는 것: W1-02의 `runtime/bus.py`가 `runtime.tasks.start_task(coro, *, name)`을 쓴다 | §13.1 전부. 카나리 비밀 스윕, 이름 있는 태스크·취소 전파, 70·124 판정, `flock` |
| W2-21 | `scheduler/plan.py`, `scheduler/runner.py`, `scheduler/clock_driver.py` | 예(거래 상태의 자동 정지·해제, 마감 작업의 실행 여부) | 780 (`plan.py` 260, `runner.py` 400, `clock_driver.py` 120) | 없음(포트만). `JobRunner`의 `jobs` 인자는 테스트에서 지역 함수 | §13.2 전부. 12.1절 시각표, 가드 순서(G6의 두 사유), 단일 비행, 슬롯당 1회, 지각, 따라잡기 규칙(E4의 `pre_close`) |
| W3-07 | `control/trading_state.py`, `control/runtime_settings.py`, `control/system_guard.py` | 예(거래 상태, 리스크 한도, 계좌 지문) | 800 (330 + 200 + 270) | 없음(포트만). 주는 것: `TradingStateService`·`RuntimeSettingsService`·`AccountGuard`가 W3-08의 Protocol 셋(§7.2)과 W3-18의 `AccountGuardLike`(§4.2.1)를 만족한다 | §13.3 전부. 8.3절 전이 전수, 허용 행렬, 미룬 취소와 남은 주문의 보고, 자동 해제 조건, 11개 키 명세 |
| W3-08 | `control/dispatcher.py`, `control/handlers.py` | 예(주문·취소·청산 명령) | 900 (`dispatcher.py` 340, `handlers.py` 560; 분할 지점 = 파일 경계) | 없음: W3-07은 `handlers.py`가 스스로 선언하는 Protocol 셋(§7.2)으로만 만난다. 구체 클래스는 import하지 않는다(부록 A 규칙 2). 그 밖은 포트 | §13.4 전부. 21종, 제한 모드, 만료·중단, 브로커 전제 [B], 선점 뒤의 수동 청산, AuditWatcher |
| W3-18 | `scheduler/jobs.py`, `scheduler/aps_driver.py` | 예(주문 취소·소멸, 자동 해제) | 700 (`jobs.py` 520, `aps_driver.py` 180) | 없음: 계좌 확인은 `AccountGuardLike`(W2-21이 선언)로만 | §13.5 전부. 10개 작업의 호출 순서, 만료 전의 요율·세율 경고, 미래 시각만 등록, 부팅 따라잡기 |
| W4-01 | `app/trader.py`, `app/api_main.py`, `app/healthcheck.py` | 예(실거래 관문, 비밀 배선) | 880 (`trader.py` 640, `api_main.py` 160, `healthcheck.py` 80; 900을 넘으면 `build_offline_tools`·`build_broker_stack`·`build_inproc_sim`을 새 파일 `app/offline.py`로 떼는 요청을 `docs/requests/`에 낸다) | W4-02: `app.lifecycle.TraderLifecycle(app)`, `ApiLifecycle(app)`(지연 import, 이름만 고정) | §13.6 전부. 루프 없이 되는 조립, 포트·늦은 결합·구독 각각 한 번, 덮어쓰기, 실거래 관문, 시뮬레이터 펌프 |
| W4-02 | `app/lifecycle.py` | 예(복구 순서, 종료 시 진입 주문 취소·동결) | 700 | W4-01(먼저 끝난다): `TraderApp`, `ApiApp`, `AppOps`, `ApiOps`, `LoopSpec`, `ShutdownReport`, `StepReport`, `AppLifecycle` | §13.7 전부. 7.7.1절 단계(대사 실패의 재시도, 서비스보다 먼저 확정되는 거래 상태, 브로커를 부르지 않는 안전 모드·계좌 불일치), 7.7.3절 순서·예산·종료 코드 |
| W4-03 | `app/cli.py`, `app/doctor.py` | 예(모의 주문 탐침, 토큰, 캡처) | 1,000 (`cli.py` 380, `doctor.py` 620 — 부록 A의 분할 그대로) | W4-01·W4-02(먼저 끝난다): `build_trader_app`, `build_api_app`, `ApiOverrides`, `build_broker_stack`, `build_inproc_sim`, `build_offline_tools`, `healthcheck.check`, `run_trader`, `run_api`, `run_both` / W4-04(병행): `app.simday`의 `cli(argv, *, serve)`, `new_run_dir`, `ServeHook`의 모양(지연 import, 가정 A-SIM-2) | §13.8 전부. 14.6절 명령, `export --data-dir`, 해시 출력의 따옴표, `dev`의 준비, 탐침 틀, 스위치 표, 캡처 가림 |

모든 패키지의 완료 조건에는 `docs/modules/<id>.md` 작성과 부록 A 규칙 6의 검사가 더해진다(`testing.md` 3.5절). W2-21과 W3-18은 자기 웨이브에서 `scheduler`를 혼자 맡으므로 `scripts/check.sh scheduler`다. W3-07·W3-08은 `control`을, W4-01~W4-04는 `app`을 나눠 가지므로 `scripts/check.sh --own <자기 src·테스트 파일들>`이고, `scripts/check.sh control`·`app`은 웨이브 끝의 합동 관문이다. W1-03은 `scripts/check.sh obs`와, W1-02와 나눠 가진 `runtime`의 자기 파일에 대한 `--own`이다.

웨이브 4 안의 순서(부록 A): W4-01 → W4-02 → (W4-03, W4-04 코드 병행) → W4-03 수용 → W4-04 수용 → W4-05.

## 15. 계약 변경 요청의 결과와 남은 한계

열린 계약 변경 요청은 없다. 수락된 것은 core에 있고(`SchedulerPort.run_job(…, *, slot=None)`, `NotificationDraft.kind`의 `morning_notice`), 이 문서의 본문이 그것을 그대로 쓴다. `SystemHealthPort`는 두지 않는다: 리스크 B04의 입력은 조립 루트가 `system_guard.entry_blocks`를 함수로 넘기는 한 가지 길이다(가정 A-RSK-2).

남은 한계(알고 받아들인 것):

| # | 한계 | 영향과 대신하는 것 |
|---|---|---|
| L1 | 미결 취소(§6.1.6)는 메모리에만 있다 | kill이 취소를 미룬 채 `trading.reset`을 하고, 그 취소가 끝나기 전에 재시작하면 남은 주문은 저장된 상태(`PAUSED`)대로 살아 있다. 진입 주문은 자기 수명으로, 나머지는 장 마감의 소멸로 닫힌다. `KillResult.orders_left`·`deferred`, `control.cancel_orders` 경보, §12.3의 HTS 취소가 그 틈을 메운다 |
| L2 | 원장에 적지 못한 정지(§6.1.4의 5)는 재시작을 넘지 못한다 | 런북(§12.3의 `ledger_fault`)이 재시작 뒤의 확인을 요구한다. 표지 파일은 두지 않는다 — 원장과 어긋날 수 있는 두 번째 상태가 된다 |
| L3 | `control.cancel_orders` 경보는 새 이벤트 타입이 아니라 `system.component_status`로 낸다 | 아키텍처 6.7절에서 이 타입을 내는 쪽은 heartbeat 작성기다. 여기서는 거래 상태 서비스가 `notify=True`를 스스로 세워 한 번 낸다. 대시보드의 구성 요소 목록(heartbeat 행)에는 나타나지 않고 이벤트 목록과 Telegram에만 나타난다 |
| L4 | `KIWOOM_ENV=sim`의 `trader`는 같은 원장으로 다시 시작할 수 없다 | 시뮬레이터의 계좌가 메모리에만 있다. `dev`는 매번 새 디렉터리를 만들고(§10.1), 컨테이너로 돌릴 때는 새 `DATA_DIR`을 준다. 모의·실전에는 해당하지 않는다 |
| L5 | `LATE_ADOPTION` 차단(뒤늦게 찾은 주문이 이미 체결돼 있던 종목의 진입 차단)을 푸는 명령이 없다 | 아키텍처 6.8절이 `symbol.unblock`을 `OPERATOR` 사유로 한정한다. 그 종목은 그날 새로 살 수 없지만(다음 날 0시에 만료된다. `execution.md` 6.3절) 청산과 보호는 된다. 하루짜리 차단이라 명령을 넓히지 않는다 |
| L6 | 와이어 스위치 가운데 탐침이 없는 것은 `doctor`가 확인할 수 없다 | 스위치 표가 `unverified`로 보여 준다(§10.3의 7). 확인에는 공식 스펙이 필요하다 |

## 16. 다른 영역에 대한 가정

절 번호를 적은 것은 그 문서의 그 절이 원본이다(이름이 다르면 그쪽을 따른다). 절 번호가 없는 것은 이 문서가 기대하는 모양이고, 그 문서의 조립 절이 있으면 그 절이 이긴다.

| id | 문서 (패키지) | 기대하는 것 |
|---|---|---|
| A-ALL-1 | 설정을 런타임에 바꿔 쓰는 모든 서비스(`risk.md`, `execution.md`, `agent.md`, `notify_reporting.md`) | 생성자가 설정을 **공급자** `Callable[[], TraderSettings]`로 받거나, 동기 갱신 메서드(예: `apply_settings(settings: TraderSettings) -> None`)를 내놓는다. 11개 런타임 키를 생성 시점에 복사해 두지 않는다 |
| A-ALL-2 | 장수 루프나 단계에 묶인 시작·정지를 가진 모든 영역(아키텍처 12.2절) | 루프마다 이름(`<component>.<role>`)과 인자 없는 진입 코루틴(`async def run(self) -> None`, 취소로 끝난다)을 문서에 적는다. `asyncio.create_task`를 직접 부르지 않고 `Supervisor`(§3.3 — `spawn`, `launch`, `stop`)를 주입받는다. 시작 단계에 묶인 `start()`·정지 메서드는 멱등이고, 아직 시작하지 않은 상태에서 정지를 불러도 무동작이다. 루프의 대기는 주입된 `Clock`으로만 한다(가상 하루 — `testing.md` 가정 X-1) |
| A-STO-1 | `storage.md` 4.1·5.1·5.2·6.1·8.1·8.5절 (W0-03, W1-01, W1-02, W2-15) | `Database(settings, *, role: LedgerRole, clock, wall, connect=…, tail=False, self_check=True)`(생성자 I/O 없음), `async open()`(`SchemaMismatchError`·`ConfigError`·`LedgerUnavailableError`)·`close()`, `set_fault_listener(listener)`, 역할 `TRADER`·`API`·`CLIENT`·`READER`. `storage.migrate.migrate(settings, *, wall, ids) -> MigrateReport`(동기, 멱등), `read_universe_seed()`. `EventWriter(events, bus)`·`bind_notifier(notifier, render)`, `runtime.bus.InProcessEventBus`. `CheckpointStore.open(path, *, connect, busy_timeout_ms)`·`saver`·`close()`, `LedgerMaintenance.attach_checkpoints(store \| None)`. `doctor`는 `--read-only`(P12)도 토큰 캐시·호출 로그·`conformance_*`를 쓰므로 락을 쥐고 `TRADER` 역할로 연다(그 문서 5.1절의 표와 같다). `READER`는 healthcheck만 쓴다 |
| A-STO-2 | `storage.md` 5.2절 (W1-01) | `Database.tx_slow_ms() -> int \| None`(지난 호출 뒤 쓰기 트랜잭션의 최대 소요, 읽으면 비운다)을 `SystemGuard(tx_slow_ms=…)`에 넘긴다 |
| A-STO-3 | `storage.md` 5.1·5.7절 (W1-01) | `LedgerRole.CLIENT`: 락 없이 `commands`·`audit_log` 삽입만 허용되는 쓰기 연결(그 밖의 쓰기는 `WriteNotAllowedError`) |
| A-STO-4 | `storage.md` 4.5·4.6·8.4절 (W0-03, W2-15) | `LedgerMaintenance(db, settings, *, clock, ops, runs, connect=…)`가 `MaintenancePort`를 구현한다(백업 실패는 `StorageError`). `storage.backup.restore_ledger(settings, source, *, wall, ids) -> RestoreReport`와 `storage.migrate.import_reference(settings, path, *, wall, actor) -> ImportReport`는 동기이고 호출자가 프로필 락을 쥔다. `import_reference`의 파일은 `kind`가 `krx_calendar`(연도 전체를 바꾼다) 또는 `fee_tax`(수수료·세율 행을 더한다)다. 두 명령의 감사 행은 CLI가 쓴다(§10.1) |
| A-BRK-1 | `broker.md` 8.7절 (W3-01) | `rest.build_kiwoom_broker(settings, *, clock, rng, db, kv, events, broker_log, orders, tasks, redactor, transport=None, ws_connector=None, may_issue_token=True)`와 `starterkit.adapter.build_kit_broker(…)`가 I/O 없이 `BrokerParts`(`wire`, `broker`, `realtime`, `runner`, `token_store`, `order_interval_ms`, `visibility`, `health()`, `aclose()`)를 돌려준다. 시작 훅은 `ensure_session()` 안에서 돌고 `broker.log_flush` 루프를 `tasks.spawn`으로 스스로 띄운다. `aclose()`가 호출 로그 버퍼를 비운다(T9, 원장이 열려 있을 때). `health()`의 키는 `session`, `auth_latched`, `breaker`. `await visibility.get()`은 `True`(보인다)·`False`(안 보인다)·`None`(재지 않았다)이다 |
| A-BRK-2 | `broker.md` (W2-02) | 토큰 관리자가 발급받은 토큰을 주입된 `Redactor.register`로 등록한다. `broker_calls`의 요청·응답은 같은 `Redactor`를 거친다 |
| A-BRK-3 | `broker.md` (W0-04) | 민감한 와이어 필드 이름의 목록(`spec.SENSITIVE_KEYS`)을 조립 루트가 `Redactor.add_sensitive_keys`에 넣는다(없어도 §3.1의 기본 집합이 5.5절 목록을 덮는다) |
| A-BRK-4 | `broker.md` 3절·8.5절·8.6절 (W0-04, W3-01) | `BrokerPort.ensure_session()`이 멱등이고(킷이 토큰을 쥐는 수준에서는 서버 증명까지 한다. 실패는 9단계의 실패다), `account_identity()`가 계좌 확인을 못 쓰면 `NotSupported`를 낸다(코어 계약). `codec.account_identity_of(account_no: str) -> AccountIdentity`, `codec.key_fingerprint(app_key: str) -> str`, `codec.mask_accounts(text: str) -> str`이 있고 `account_identity()`의 지문이 `account_identity_of`와 같은 식이다. `facade.load_object(target: str, *, kit_path: Path \| None = None) -> object`(불러오기만), `load_kit(target, *, kit_path=None) -> object`(둘 다 `ConfigError`), `judge_kit(obj)`(`.problems`) |
| A-BRK-5 | `broker.md` 9절 | 탐침 P1~P10·P12의 절차·판정·`probe_id`·제안 값·`PROBES`의 순서와 `--kit`의 운영자 질문. 탐침 함수는 `ProbeFn` 꼴(§10.3)이고 `ctx.stack`(`BrokerParts`)의 객체, `ctx.capture.write(probe_id, name, request, response_text)`, `ctx.memo`, `ctx.clock`만 쓴다. `suggested_switch`는 접두사 없는 스위치 이름이고 `spec.wire_switch_values`의 키와 같다. 조회 가시성(`visibility.put`)은 P7의 탐침 함수가 적는다 |
| A-EXE-1 | `execution.md` (W3-09~W3-11) | `IntentSink.cancel_open`과 `OrderExecutionPort.cancel_all`은 멱등이고 겹쳐 불러도 안전하다. `cancel_all`은 `permits_cancel()`이 거짓이면 보내지 않는다. `trading.state_changed` 구독자의 반응과 §6.1.6의 호출이 겹쳐도 된다 |
| A-EXE-2 | `execution.md` (W3-11) | `recover()`가 깨끗하지 않으면 **스스로** 해당 사유로 `TradingStatePort.halt`를 부른다(`RecoveryReport.clean`의 계약) |
| A-EXE-3 | `execution.md` 2.2·4.6절 (W3-05, W3-09, W3-10) | `OrderManager.stop_accepting() -> None`, `async drain(deadline_at: datetime) -> int`, `async freeze_inflight() -> int`(자기 내구성 트랜잭션). `FillIngestor.start()`, `CancelService.start()`, `UnknownResolver.start()`, `Reconciler.start()`. 조립 순서와 `bind`는 2.2절. 브로커 스위치 `broker_allowed: Callable[[], bool]`(다섯 생성자, 기본값 없음)가 거짓이면 이 영역은 브로커를 부르지 않고 브로커에서 읽은 것을 원장에 쓰지 않는다(2.3절. §8.1의 술어를 서비스 안에서 한 번 더 보는 둘째 방어선이다). 종료 T3의 의도 취소는 `IntentFilter(states=(IntentState.APPROVED,))`다(그 문서의 O-5와 같다. `AWAITING_APPROVAL`은 아키텍처 7.7.3절 T2가 남기는 `WAITING_APPROVAL` 실행의 것이라 닫지 않는다). `cancel_open`은 코어 `IntentFilter`의 `states` 조건을 AND로 적용한다 |
| A-EXE-4 | `execution.md` (W3-09) | `OrderExecutionPort.submit(wait_s=0)`은 접수를 기다리지 않고 `PENDING`을 돌려준다(코어 계약). 런타임 값 공급자 둘: `OrderManager(notify_accepted: Callable[[], bool])`, `Reconciler(daily_loss_limit_pct: Callable[[], Decimal])` |
| A-AGT-1 | `agent.md` 2.1절·15절 (W2-09, W3-13, W3-15) | `llm.factory.build_model_set(settings, clock, *, db, kv, events, override, hold) -> ModelSet`(`llm`, `rules`, `aclose()`). `ApprovalService.expire_due_tx(tx) -> None`, `run_sweeper()`, `attach(registry)`, `subscribe(bus)`. `RunRegistry.abandon_running_tx(tx) -> None`, `attach_checkpointer(saver \| None)`, `async recover()`, `subscribe(bus)`. `RunControlPort.request_drain("shutdown")`이 T2 전체를 한다. `CyclePort.run_cycle`은 단일 비행이다(겹치면 건너뜀 기록) |
| A-RSK-1 | `risk.md` 8.1·10.1·12절, 그 문서의 A-OPS-1 (W3-06, W3-12) | `RiskManager.bind(*, portfolio)`와 `subscribe(bus)`(이름 `risk`), `ProtectiveStops.subscribe(bus)`(이름 `stops`. 시세 서비스의 틱 수신 등록까지 한다)와 `run()`. `bind`와 `subscribe`는 한 번만 부른다(두 번째는 `ContractError`). `bind` 전의 `build_view`·`after_reconcile`은 `ContractError`다. `stops.sync_all()`은 원장만 고친다. 자동 해제의 조건은 아키텍처 3.4절의 것(사유 집합, 다음 거래일)뿐이다. 조건을 더하려면 `pre_market`의 `auto_release` 단계(§5.1)에 요청한다 |
| A-RSK-2 | `risk.md` (W3-06) | `RiskManager`가 시스템 건강 입력을 생성자 인자 `system_blocks: Callable[[], tuple[str, ...]]`로 받아 B04에 쓴다(`view.system_ok = not system_blocks()`) |
| A-PRT-1 | `execution.md` 7절 (W3-05) | `ReconcilerPort.run`은 예외 대신 `outcome=FAILED`를 주고, 닫힌 차이에 대해 차단을 다시 걸지 않는다(같은 불일치가 다시 관측되면 새 차이 행). `keep_block`이 만든 `OPERATOR` 차단을 건드리지 않는다 |
| A-MKT-1 | `marketdata.md` 3.3·3.4절, 그 문서의 A-OPS-1·A-OPS-2·A-API-1 (W1-05, W3-04), `execution.md` 2.2절 | `RealtimeSinks` 합성체는 조립 루트가 만든다: `on_quote`·`on_book`·`on_session_code`·`on_vi`·`on_state_change` → 시세 서비스의 같은 이름, `on_order_event` → `FillIngestor`, `on_balance_event` → `Reconciler`. 시세 서비스의 11단계 시작은 `start()`(멱등. 감시 계획: 보유 종목 먼저), 루프는 `run_flush`·`run_fallback`·`run_recheck`이고 `start()`보다 먼저 떠도 된다. `subscribe(bus)`(이름 `marketdata`)는 6단계에 한 번. 캘린더 정책은 `SessionPolicy(SessionParams.from_settings(settings))`(trader), `SessionParams.from_values(values)`(api — kv `system/config`의 값, §8.3)로 만든다 |
| A-NTF-1 | `notify_reporting.md` 4절 (W2-11) | `notify/texts.py`의 `Texts.morning_notice(facts: Mapping[str, JsonPlain]) -> str`(§5.1의 키)와 `Texts.render_event`. outbox 워커는 `kind="morning_notice"`·`"test"`를 일반 송신으로 다룬다 |
| A-NTF-2 | `notify_reporting.md` (W3-16) | `ReportingPort.build_daily`가 `report.daily_published`를 내고(Telegram 요약), `summarize_day`가 안 돼 있으면 스스로 만든다. `export`가 `report.export_finished`를 낸다 |
| A-NTF-3 | `notify_reporting.md` 10절 O-1·O-2 (W2-10, W2-11) | `NotifierPort.enqueue`는 Telegram이 꺼져 있으면 0을 돌려준다. 꺼져 있어도 같은 객체를 만든다(`client=None`, `api=None`). `PollerDeps.on_command_inserted`에 `dispatcher.wake`를 건다. `notifier.check()`(7단계)는 예외를 올리지 않고, `notifier.health()`(heartbeat 탐침)는 동기이며, `poller.stop()`(T1)과 `notifier.aclose()`(T9)는 멱등이다. `poller.subscribe(bus)`(이름 `notify.poller.results`)가 Telegram 명령의 결과를 회신한다 |
| A-NTF-4 | `notify_reporting.md` 6절 (W3-17) | `reporting.invariants.check_ledger(ledger_path: Path, trade_date: date, …)`가 **동기** 진입점이고(표준 `sqlite3`, 읽기 전용) 위반마다 불변식 id(`I<n>`)를 알 수 있는 값을 돌려준다 |
| A-API-1 | `api.md` | kv `scheduler/plan`을 §4.1.3의 모양으로, heartbeat `detail`을 §3.4.2의 키로 읽는다 |
| A-API-2 | `api.md` 6.1절 | `StreamHub.stats().connections`(동기)로 SSE 연결 수를 읽는다 |
| A-API-3 | `api.md` | `commands.result`를 결과 모델로 해석하는 것은 `status == succeeded`일 때뿐이다. 그 밖에는 `{"detail": …}` 또는 null |
| A-API-4 | `api.md` | 대시보드 명령의 감사 행(`action = AUDIT_ACTION_COMMAND_PREFIX + <type>`, 곧 `"command:<type>"`)은 api가 삽입 때 쓴다 |
| A-API-5 | `api.md` 7.5절 (W2-23) | 로그인 시도는 `audit_log`에 `action="login"`(성공·실패는 `outcome`, `actor`는 `dashboard:<관리자>` 또는 `dashboard:unknown`), 잠금은 `action="login_lockout"` + `detail={"until": <27자 UTC>}`으로 남는다. 두 쪽 모두 `core.models_ops`의 `AUDIT_ACTION_LOGIN`·`AUDIT_ACTION_LOGIN_LOCKOUT` 상수를 쓴다 |
| A-API-6 | `api.md` 6.1·6.2·6.5·8.1·10.1절 (W0-05, W2-22, W2-23) | `create_app(settings, deps)`, `ApiDeps`의 필드, `EmbeddedServer(app, settings, *, host=None, port=None)`(`bound_port`, `serve_forever()` → `ApiStartupError`), `begin_shutdown(app, server)`, `close_streams(app)`, `stop_server(server, serving, grace_s)`, `StreamHub.run`(반환하지 않는 루프), `TraderClockView(*, wall, env, stale_s, local_clock=None)`. `api.auth.hash_password(password: str) -> str`, `api.openapi.write_openapi(path) -> bool`·`check_openapi(path) -> bool` |
| A-SIM-1 | `simulator.md` 12.1·13.1절, 21절 A-06 (W3-02) | `sim.core.build_sim(settings, *, clock) -> SimKiwoom`(동기, I/O 없음. `ScenarioError`는 `ConfigError`), `sim.core.inproc_fronts(sim) -> (transport, ws_connector)`, 루프 본체 `sim.run()`(한 번만, 취소로 끝난다), `await sim.wait_started()`, `sim.stop()`. `KIWOOM_ENV=sim`의 기본 배선이 이것이다(§8.1 (c)). `dev`도 같다: `SimServer`를 띄우는 명령은 없다 |
| A-SIM-2 | `testing.md` 7.1절 (W4-04) | `app.simday.cli(argv: Sequence[str], *, serve: ServeHook \| None = None) -> int`, `new_run_dir(base: Path, trade_date: date, seed: int) -> Path`(없던 디렉터리를 만들어 돌려준다), `ServeHook.__call__(settings: TraderSettings, clock: Clock, port: int \| None) -> AbstractAsyncContextManager[str]`(`clock` = trader의 가상 시계). 가상 하루는 `app.start()` → `app.wait_started()` → `app.driver.run(start, end)`(§4.3) → `app.shutdown()`의 `ShutdownReport.clean` 순서로 돌고, 마이그레이션은 `storage.migrate`를 직접 부른다 |
| A-TST-1 | `testing.md` 4~6절 (W1-04, W1-06, W1-10) | `testkit.virtual.virtual`(`auto`, `real_io`), `VirtualClock`(`advance`), `FakeWallClock`, `SeqIdFactory`, `SeqRng`, `PortSpy`, `FakeBroker`(`account_identity`·실패 주입), `ScriptedDecisionModel`, `RecordingNotifier`, `RecordingEvents`, `SpyDatabase`, `FakeTelegram`, `EventLog`, `AsgiClient`, `testkit.builders`의 포지션·주문·차이·승인 빌더, 픽스처 `ledger_template`·`make_settings`·`make_api_settings`·`open_db`·`canary`·`log_records`, `testkit.db.ledger_rows`, `testkit.guards.block_network`, `testkit.dates`의 `D0`·`D_LATE_OPEN`·`D_HOLIDAY`·`D_SAT` |
| A-TST-2 | `testing.md` 4절 (W1-04) | `vtime.clock.ScaledClock(start: datetime, speed: float, *, wall: WallClock \| None = None)`, `vtime.tracked_sqlite.tracked_connect`. `VirtualClock`이 `Clock`과 `WallClock`을 함께 구현한다. `real_io="none"`의 가상 루프는 실제 타이머를 `RealIoForbidden`으로 거부한다(§2.4의 근거) |
| A-TST-3 | `testing.md` 3.4절·8절 (W0-06, W5-01) | 가드의 허용 목록: TIME = `runtime/watchdog.py`, `runtime/heartbeat.py`, `app/lifecycle.py`, `app/healthcheck.py` / THREAD = `runtime/watchdog.py` / TASK = `runtime/tasks.py` / `apscheduler` → `scheduler/aps_driver.py` / A6(`app/doctor.py`) / 비리터럴 동적 import는 `app/cli.py`·`app/doctor.py`. 리터럴 `importlib.import_module("kiwoom_agent.app.lifecycle")`(`app/trader.py`)과 `"kiwoom_agent.app.simday"`(`app/cli.py`)는 같은 패키지 import로 센다. 통합 테스트 `tests/integration/scheduler/test_aps_parity.py`, `two_process/`, `crash/`가 실제 발화·신호·종료 코드를 본다 |

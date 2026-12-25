"""저장소 포트(6.5절). 구현은 `storage/repos/`에만 있고, 다른 패키지는 이 프로토콜만 부른다.

공통 계약
- **쓰기 메서드의 첫 인자는 `tx`다.** 트랜잭션 경계는 호출하는 서비스가 정한다:
  `await db.write(fn)` 안의 `fn(tx)`가 필요한 저장소 메서드와 `EventPublisher.append(tx, …)`를
  차례로 부르면, 그 전부가 한 트랜잭션으로 커밋되거나 전부 사라진다. 여러 집계를 함께 바꾸는
  단계(주문 선기록 + 이벤트, 체결 + 주문 + 포지션 등)의 원자성은 이렇게 보장한다.
  한 집계 안에서 떼어 놓으면 안 되는 조합은 메서드 하나다(`claim_for_submit`, `save_decision`,
  `save_snapshot`, `save_conformance`).
- 삽입은 `ON CONFLICT DO NOTHING`이고 `created: bool`을 돌려준다(자동 키가 필요한 곳은 id).
  같은 키로 다시 불러도 안전하다.
- 상태 전이는 CAS다: 기대한 상태에서만 바뀌고 `bool`을 돌려준다. `False`는 다른 쪽이 먼저
  바꿨다는 뜻이며 호출자가 다시 읽고 판단한다. 낙관적 버전을 받는 메서드만 `StaleStateError`.
- **저장소는 판단하지 않는다.** 전이가 정당한지는 호출자가 `core/transitions`로 먼저 검사한다.
- "없음"은 예외가 아니라 `None`(목록은 빈 튜플).
- 같은 트랜잭션에서 방금 쓴 값을 읽을 때는 읽기 메서드에 `tx`를 넘긴다. 넘기지 않으면 읽기
  전용 연결에서 읽으므로 아직 커밋되지 않은 값은 보이지 않는다.
- Patch 모델은 **설정한 필드만**(`model_fields_set`) 갱신한다. `None`으로 설정하면 NULL이 된다.
- 목록(`page`, `*_page`)은 keyset 페이지네이션이다: 정수 키 내림차순(최신부터), 한 쪽에 `limit`개
  (1..`PAGE_LIMIT_MAX`, 기본 `PAGE_LIMIT_DEFAULT`). `Page.next_cursor`가 None이면 끝이고,
  아니면 **같은 메서드에 같은 필터와 함께** 다시 넘긴다. 커서는 불투명한 base64url 문자열이다.
  범위를 벗어난 `limit`과 해석할 수 없는 커서는 `ContractError`(api는 422로 바꾼다).
- 여러 행은 튜플이나 `Page`로 돌려준다(리스트를 돌려주지 않는다).
- 여기 있는 읽기는 한 집계의 것이다. 여러 집계를 잇는 대시보드 읽기는 포트가 없는
  `storage/repos/readmodels.py`가 맡는다(api만 쓴다).
- 공통 오류: 원장에 쓸 수 없으면 `LedgerUnavailableError`, 허용되지 않은 테이블에 쓰면
  `WriteNotAllowedError`(api 프로세스), 유일 제약 충돌은 문서에 적힌 곳에서만 `DuplicateKeyError`.
"""

from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from datetime import date, datetime
from typing import Final, Protocol

from kiwoom_agent.core.about import PAGE_LIMIT_DEFAULT
from kiwoom_agent.core.enums import (
    ApprovalStatus,
    BarInterval,
    CommandErrorCode,
    CommandSource,
    CommandStatus,
    DiffAction,
    DiffCode,
    DiffSeverity,
    ForeignOrderStatus,
    IntentState,
    JobId,
    JobRunStatus,
    KiwoomEnv,
    Market,
    NotificationStatus,
    OrderActionState,
    OrderState,
    OutcomeHorizon,
    PlanState,
    ReconcileOutcome,
    ReconcileScope,
    RunStatus,
    SymbolBlockReason,
)
from kiwoom_agent.core.events import EventRecord
from kiwoom_agent.core.model import JsonObject, JsonPlain
from kiwoom_agent.core.models_account import (
    AccountSnapshot,
    DailySummary,
    EquityPoint,
    ForeignOrder,
    LedgerAdjustment,
    Position,
    PositionPlan,
    PositionPlanEvent,
    PositionPlanPatch,
    ReconcileDiff,
    ReconcileRun,
    SymbolBlock,
)
from kiwoom_agent.core.models_agent import (
    AgentRun,
    AgentRunPatch,
    ApprovalRequest,
    ContextSnapshot,
    DecisionItem,
    DecisionRecord,
    LlmUsage,
    ModelCall,
    OutcomeLabel,
    PromptVersion,
    StoredDecision,
)
from kiwoom_agent.core.models_market import (
    Bar,
    CalendarYear,
    FeeRate,
    Instrument,
    MarketDay,
    Quote,
    QuoteBatch,
    TaxRate,
    WatchlistEntry,
)
from kiwoom_agent.core.models_ops import (
    Artifact,
    ArtifactFilter,
    AuditEntry,
    AuditFilter,
    AuthSession,
    BrokerCallLog,
    BrokerLogFilter,
    CommandFilter,
    CommandRecord,
    CommandRecovery,
    ConformanceFinding,
    ConformanceRun,
    DailyReport,
    EventFilter,
    Heartbeat,
    JobRun,
    NewCommand,
    Notification,
    NotificationDraft,
    NotificationFilter,
    NotificationPatch,
    Page,
    ProcessStart,
    RunFilter,
    RuntimeSettingRow,
    TradingStateRecord,
    WsFrameLog,
)
from kiwoom_agent.core.models_trading import (
    Fill,
    IntentFilter,
    IntentPatch,
    Order,
    OrderAction,
    OrderActionPatch,
    OrderFilter,
    OrderIntent,
    OrderPatch,
    ReservedTotals,
    RiskVerdict,
)

# --------------------------------------------------------------------------- kv 키
# (namespace, key). 여러 패키지가 같은 키를 읽으므로 이름을 한 곳에서 정한다.

KV_META_PROFILE: Final = ("meta", "profile")  # 이 원장의 프로필 이름(시작 때 대조)
KV_META_LEDGER_ID: Final = ("meta", "ledger_id")
KV_META_STREAM_EPOCH: Final = ("meta", "stream_epoch")  # 원장 생성·복원 때마다 새로
KV_META_ACCOUNT: Final = ("meta", "account")  # 계좌번호의 해시(지문). 첫 인증에서 고정
KV_TELEGRAM_UPDATE_OFFSET: Final = ("telegram", "update_offset")
KV_SCHEDULER_PLAN: Final = ("scheduler", "plan")  # 오늘의 일정 계획
KV_BROKER_LEARNED_LIMITS: Final = ("broker", "learned_limits")
KV_RISK_CANARY: Final = ("risk", "canary")  # 카나리 단계 진행 상태
KV_MARKET_OPEN_CONFIRMED: Final = ("market", "open_confirmed")  # 개장을 확인한 거래일과 근거
KV_LLM_BREAKER: Final = ("llm", "breaker")  # 모델 차단기 상태
# trader가 시작할 때와 런타임 설정이 바뀔 때 쓰는 유효 설정(`EffectiveConfig`). api는 trader의
# 환경 변수를 볼 수 없으므로 `GET /api/system/config`와 `/api/settings/runtime`이 이 행을 읽는다.
KV_SYSTEM_CONFIG: Final = ("system", "config")
# 브로커 어댑터가 시작할 때 쓰는 와이어 스위치의 유효 값(스위치 이름 → 값). 진단 화면용.
KV_BROKER_WIRE_SWITCHES: Final = ("broker", "wire_switches")


# --------------------------------------------------------------------------- 트랜잭션


class Tx(Protocol):
    """열려 있는 쓰기 트랜잭션. `DatabasePort.write`만 만든다."""

    @property
    def now(self) -> datetime:
        """BEGIN 시점의 업무 시각(`Clock.now()`). 한 트랜잭션의 모든 행이 같은 시각을 쓴다."""
        ...

    @property
    def wall(self) -> datetime:
        """BEGIN 시점의 실제 벽시계. 명령 만료·heartbeat처럼 프로세스 사이의 도장에만 쓴다."""
        ...

    def after_commit(self, hook: Callable[[], None]) -> None:
        """커밋이 성공한 **뒤에** 등록 순서대로 실행할 동기 훅. 롤백되면 실행되지 않는다.

        훅은 깨우는 신호만 보낸다(버스 발행, 이벤트 set). 훅의 예외는 기록되고 삼켜진다.
        """
        ...


class DatabasePort(Protocol):
    """원장의 유일한 쓰기 입구."""

    async def write[T](
        self,
        fn: Callable[[Tx], Awaitable[T]],
        *,
        durable: bool = False,
        critical: bool = False,
    ) -> T:
        """`BEGIN IMMEDIATE` → `fn(tx)` → `COMMIT`. `fn`이 예외를 내면 롤백하고 그대로 올린다.

        - `fn` 안에서는 저장소 메서드와 `EventPublisher.append`·`NotifierPort.enqueue`만 await한다.
          네트워크 대기·다른 락 획득·sleep은 금지다.
        - 쓰기 잠금 경합이면 `fn` **전체를 다시 실행**한다(기본 2회, `critical`이면 8회). 그래서
          `fn`은 메모리 상태를 바꾸지 않아야 하고, 부수 효과는 `tx.after_commit`에 건다.
        - `durable=True`는 이 커밋만 디스크까지 동기화한다. 쓰는 곳은 주문 선기록(2회),
          취소 선기록, 거래 상태 변경, 종료 동결과 그 기록(7.7.3절 T6) 네 종류뿐이고 전부
          trader의 쓰기다. `TRADER` 역할로 연 연결에서만 줄 수 있다(다른 역할이면 `ContractError`).
        - 호출자가 취소돼도 커밋·롤백은 끝까지 간다(반쯤 열린 트랜잭션을 남기지 않는다).

        Raises:
            LedgerUnavailableError: 재시도를 다 쓰고도 쓰지 못함, 디스크·파일 오류.
            WriteNotAllowedError: 이 프로세스가 쓸 수 없는 테이블.
        """
        ...


# --------------------------------------------------------------------------- 제어 평면


class KvRepo(Protocol):
    """`kv`, `runtime_settings`. 작은 상태 값과 런타임 설정(값은 JSON-plain)."""

    async def get(self, namespace: str, key: str, tx: Tx | None = None) -> JsonPlain:
        """값(JSON-plain). 없으면 None — 그래서 null을 값으로 저장하지 않는다."""
        ...

    async def put(self, tx: Tx, namespace: str, key: str, value: JsonPlain) -> None:
        """upsert. 멱등."""
        ...

    async def delete(self, tx: Tx, namespace: str, key: str) -> bool:
        """그 키를 지운다. 지웠으면 True, 없었으면 False(멱등)."""
        ...

    async def items(self, namespace: str) -> Mapping[str, JsonPlain]:
        """그 namespace의 모든 키와 값(읽기 전용 매핑). 없으면 빈 매핑."""
        ...

    async def runtime_settings(self, tx: Tx | None = None) -> tuple[RuntimeSettingRow, ...]:
        """런타임 설정 행 전부, 키 오름차순. 없으면 빈 튜플."""
        ...

    async def set_runtime_setting(
        self,
        tx: Tx,
        key: str,
        value: JsonPlain,
        actor: str,
        *,
        expected_version: int | None = None,
        command_id: int | None = None,
    ) -> RuntimeSettingRow:
        """런타임 설정을 쓰고 새 행을 돌려준다(`version`은 +1, 첫 값은 1).

        키와 값의 정당성(화이트리스트·범위·방향)은 호출자가 `core/settings`로 먼저 검사한다.

        Raises:
            StaleStateError: `expected_version`이 현재 버전과 다르다(행이 없을 때의 버전은 0).
        """
        ...


class TradingStateRepo(Protocol):
    """`trading_state` (한 행)."""

    async def load(self, tx: Tx | None = None) -> TradingStateRecord | None:
        """새 원장이면 None."""
        ...

    async def insert_initial(self, tx: Tx, record: TradingStateRecord) -> bool:
        """첫 상태를 넣는다(`version=1`). 이미 행이 있으면 False."""
        ...

    async def cas_update(self, tx: Tx, expected_version: int, record: TradingStateRecord) -> bool:
        """`version == expected_version`일 때만 `record`로 바꾼다.

        `record.version`은 `expected_version + 1`이어야 한다(아니면 `ContractError`).
        """
        ...


class CommandRepo(Protocol):
    """`commands`. 삽입은 api·trader·CLI, 갱신은 trader만 한다."""

    async def insert(self, tx: Tx, new: NewCommand) -> tuple[CommandRecord, bool]:
        """명령을 넣는다. `(source, idempotency_key)`가 이미 있으면 `(기존 행, False)`.

        같은 키에 다른 내용이 왔는지는 호출자가 기존 행의 `type`·`payload`와 비교해 판단한다.
        """
        ...

    async def claim_next(
        self, tx: Tx, allowed_types: Collection[str] | None, instance_id: str
    ) -> CommandRecord | None:
        """`(priority, id)` 순으로 가장 앞선 `pending` 명령 하나를 `running`으로 청구한다.

        `expires_at <= tx.wall`인 명령은 건너뛴다(만료 처리는 `expire_due`).
        `allowed_types`가 None이면 전부, 아니면 그 타입만(제한 모드).
        """
        ...

    async def finish(
        self,
        tx: Tx,
        command_id: int,
        status: CommandStatus,
        *,
        result: JsonObject | None = None,
        error_code: CommandErrorCode | None = None,
        error_message: str | None = None,
    ) -> bool:
        """`running`인 명령을 `status`(succeeded·failed·rejected)로 닫는다. `finished_at = tx.wall`.

        CAS: `running`이 아니면 False(이미 닫혔다). `result`는 그 명령의 결과 모델을 JSON으로
        내린 것이고, 실패·거부에는 `error_code`와 사람이 읽을 `error_message`(비밀 없음)를 준다.
        """
        ...

    async def expire_due(self, tx: Tx, wall_now: datetime) -> tuple[CommandRecord, ...]:
        """만료 시각이 지난 `pending` 명령을 `expired`로 바꾸고 그 행들을 돌려준다."""
        ...

    async def requeue_or_fail_running(
        self, tx: Tx, rerun_types: Collection[str]
    ) -> CommandRecovery:
        """시작 복구: `running`이던 명령 중 `rerun_types`는 `pending`으로 되돌리고,
        나머지는 `failed(interrupted)`로 닫는다.
        """
        ...

    async def get(self, command_id: int, tx: Tx | None = None) -> CommandRecord | None:
        """id로 한 건. 없으면 None."""
        ...

    async def get_by_key(
        self, source: CommandSource, idempotency_key: str, tx: Tx | None = None
    ) -> CommandRecord | None:
        """멱등 키 `(source, idempotency_key)`로 한 건. 없으면 None."""
        ...

    async def page(
        self,
        flt: CommandFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[CommandRecord]:
        """명령 목록, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...


class AuditRepo(Protocol):
    """`audit_log`(추가 전용), `auth_sessions`."""

    async def append(self, tx: Tx, entry: AuditEntry) -> int:
        """감사 행을 추가하고 id를 돌려준다. 비밀·payload 원문을 넣지 않는다."""
        ...

    async def after(self, after_id: int, limit: int = 200) -> tuple[AuditEntry, ...]:
        """`id > after_id`인 행을 id 오름차순으로(AuditWatcher의 꼬리 읽기)."""
        ...

    async def max_id(self) -> int:
        """가장 큰 id. 비어 있으면 0."""
        ...

    async def page(
        self,
        flt: AuditFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[AuditEntry]:
        """감사 로그 목록, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...

    async def create_session(self, tx: Tx, session: AuthSession) -> None:
        """로그인 세션 행을 넣는다.

        Raises:
            DuplicateKeyError: 같은 `sid`가 이미 있다(호출자는 새 세션 값을 다시 만든다).
        """
        ...

    async def get_session(self, sid: str) -> AuthSession | None:
        """`sid`는 쿠키 값의 해시다. 만료·폐기 여부는 호출자가 벽시계로 판단한다."""
        ...

    async def revoke_session(self, tx: Tx, sid: str, at: datetime) -> bool:
        """세션을 폐기한다(`revoked_at = at`). 이미 폐기됐거나 없으면 False(멱등)."""
        ...


class HeartbeatRepo(Protocol):
    """`heartbeats`. 각 프로세스는 자기 컴포넌트 행만 쓴다."""

    async def beat(self, tx: Tx, heartbeat: Heartbeat) -> None:
        """upsert(`component` 기준)."""
        ...

    async def all(self) -> tuple[Heartbeat, ...]:
        """모든 컴포넌트의 최신 heartbeat, 컴포넌트 이름순."""
        ...

    async def get(self, component: str) -> Heartbeat | None:
        """그 컴포넌트의 최신 heartbeat. 한 번도 쓰지 않았으면 None."""
        ...


class OpsRepo(Protocol):
    """`scheduler_runs`, `process_starts`, `artifacts`. 일정 실행·프로세스 시작·산출물 기록."""

    async def begin_job_run(self, tx: Tx, run: JobRun) -> bool:
        """실행 기록을 넣는다. `run_key`가 이미 있으면 False — 그 슬롯은 이미 처리됐다.

        건너뜀·놓침(`skipped`, `missed`)은 끝난 상태의 행을 바로 넣는다.
        """
        ...

    async def finish_job_run(
        self,
        tx: Tx,
        run_key: str,
        status: JobRunStatus,
        *,
        finished_at: datetime,
        duration_ms: int | None = None,
        skip_reason: str | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
        detail: JsonObject | None = None,
    ) -> bool:
        """`running`인 실행을 `status`로 닫는다(CAS). `running`이 아니거나 없으면 False.

        `duration_ms`는 업무 시계 기준 경과 시간이다. 오류 문구에 비밀을 넣지 않는다.
        """
        ...

    async def interrupt_running(self, tx: Tx, at: datetime) -> int:
        """`running`인 실행을 모두 `interrupted`로 닫는다(시작 복구·종료). 바뀐 행 수."""
        ...

    async def job_run(self, run_key: str, tx: Tx | None = None) -> JobRun | None:
        """`run_key`로 한 건. 없으면 None(그 슬롯은 아직 처리되지 않았다)."""
        ...

    async def job_runs(self, trade_date: date, job_id: JobId | None = None) -> tuple[JobRun, ...]:
        """그 거래일의 실행 기록, 예정 시각 오름차순."""
        ...

    async def record_start(self, tx: Tx, start: ProcessStart) -> None:
        """프로세스 시작을 기록한다(추가 전용). 충돌 루프 판정의 근거다."""
        ...

    async def recent_starts(self, since: datetime) -> tuple[ProcessStart, ...]:
        """`wall_at >= since`인 시작 기록(충돌 루프 판정)."""
        ...

    async def add_artifact(self, tx: Tx, artifact: Artifact) -> int:
        """산출물 행을 넣고 id를 돌려준다. 같은 `rel_path`가 있으면 그 행을 갱신한다."""
        ...

    async def artifact(self, artifact_id: int) -> Artifact | None:
        """id로 한 건(지워진 것 포함). 없으면 None."""
        ...

    async def artifacts(self, flt: ArtifactFilter | None = None) -> tuple[Artifact, ...]:
        """최신부터."""
        ...

    async def mark_artifact_deleted(self, tx: Tx, artifact_id: int, at: datetime) -> bool:
        """파일을 지운 뒤 행에 `deleted_at = at`을 찍는다. 이미 찍혔거나 없으면 False."""
        ...


class EventRepo(Protocol):
    """`events`(추가 전용). trader만 쓴다."""

    async def insert(self, tx: Tx, record: EventRecord) -> int:
        """이벤트 행을 넣고 id를 돌려준다(`record.id`는 0). **`EventPublisher` 구현만 부른다.**"""
        ...

    async def after(
        self,
        after_id: int,
        limit: int = 500,
        *,
        topics: Collection[str] | None = None,
    ) -> tuple[EventRecord, ...]:
        """`id > after_id`인 이벤트를 id(= 커밋 순서) 오름차순으로. SSE 꼬리와 재생에 쓴다."""
        ...

    async def bounds(self) -> tuple[int, int]:
        """`(min_id, max_id)`. 비어 있으면 `(0, 0)`. 재생 가능 범위 판단에 쓴다."""
        ...

    async def get(self, event_id: int) -> EventRecord | None:
        """id로 한 건. 없으면 None(보존 기간이 지나 지워졌을 수 있다)."""
        ...

    async def page(
        self,
        flt: EventFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[EventRecord]:
        """이벤트 목록, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...


class NotificationRepo(Protocol):
    """`notifications`. Telegram으로 나갈 알림의 outbox(보내기 전에 남기는 기록)."""

    async def enqueue(self, tx: Tx, draft: NotificationDraft, chat_id: int) -> bool:
        """한 채팅의 알림 행을 넣는다. `(chat_id, dedupe_key)`가 이미 있으면 False.

        `draft.chat_id`는 보지 않는다(어느 채팅들로 펼칠지는 `NotifierPort`가 정한다).
        """
        ...

    async def claim_due(self, tx: Tx, now: datetime, limit: int) -> tuple[Notification, ...]:
        """보낼 때가 된 `pending` 행을 `(priority, id)` 순으로 `sending`으로 바꿔 돌려준다."""
        ...

    async def mark(
        self,
        tx: Tx,
        notification_id: int,
        status: NotificationStatus,
        patch: NotificationPatch | None = None,
    ) -> bool:
        """`sending`인 행을 `status`로 바꾸고 `patch`를 적용한다(CAS). `sending`이 아니면 False.

        보냈으면 `sent`, 포기하면 `failed`, 버리면 `dropped`, 다시 시도할 것은 `pending`으로
        되돌리면서 `attempts`·`next_attempt_at`을 patch로 준다.
        """
        ...

    async def reset_sending(self, tx: Tx) -> int:
        """`sending`을 `pending`으로 되돌린다(시작 복구). 바뀐 행 수."""
        ...

    async def drop_overflow(
        self, tx: Tx, max_pending: int, at: datetime
    ) -> tuple[Notification, ...]:
        """`pending`이 `max_pending`을 넘으면 우선순위가 낮고 오래된 것부터 `dropped`로 바꾼다."""
        ...

    async def drop_expired(self, tx: Tx, now: datetime) -> int:
        """만료 시각이 지난 `pending` 행을 `dropped`로 바꾼다."""
        ...

    async def pending_count(self, tx: Tx | None = None) -> int:
        """`pending` 행의 수(outbox 넘침 판단)."""
        ...

    async def get(self, notification_id: int) -> Notification | None:
        """id로 한 건. 없으면 None."""
        ...

    async def by_dedupe_key(
        self, chat_id: int, dedupe_key: str, tx: Tx | None = None
    ) -> Notification | None:
        """`(chat_id, dedupe_key)`의 행. 없으면 None(중복 억제와 수정 대상 찾기)."""
        ...

    async def by_approval(self, approval_id: str) -> tuple[Notification, ...]:
        """그 승인 요청으로 보낸 알림들(판정 뒤 원래 메시지를 고치는 데 쓴다)."""
        ...

    async def page(
        self,
        flt: NotificationFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[Notification]:
        """알림 목록, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...


# --------------------------------------------------------------------------- 의도·승인


class IntentRepo(Protocol):
    """`order_intents`(예약 컬럼 포함), `risk_verdicts`."""

    async def insert(self, tx: Tx, intent: OrderIntent) -> bool:
        """의도를 넣는다. `intent_id`가 이미 있으면 False(멱등 키)."""
        ...

    async def get(self, intent_id: str, tx: Tx | None = None) -> OrderIntent | None:
        """id로 한 건. 없으면 None."""
        ...

    async def cas_state(
        self,
        tx: Tx,
        intent_id: str,
        from_states: Collection[IntentState],
        to_state: IntentState,
        patch: IntentPatch | None = None,
    ) -> bool:
        """현재 상태가 `from_states` 중 하나일 때만 `to_state`로 바꾸고 `patch`를 적용한다.

        종결 상태로 보낼 때는 같은 patch에서 예약을 0으로 만든다(종결과 예약 해제는 한 문장).
        """
        ...

    async def claim_for_submit(self, tx: Tx, intent_id: str, now: datetime) -> bool:
        """전송을 위한 청구: `APPROVED → SUBMITTING`, 조건 `valid_until > now`. CAS.

        False면 이미 청구됐거나 만료·취소된 것이다(호출자는 주문을 만들지 않는다).
        """
        ...

    async def open_intents(
        self, flt: IntentFilter | None = None, tx: Tx | None = None
    ) -> tuple[OrderIntent, ...]:
        """열린 의도(AWAITING_APPROVAL, APPROVED, SUBMITTING)를 생성 순으로.

        `flt.states`를 주면 그 상태만 본다(열린 상태가 아닌 것도 가능).
        """
        ...

    async def by_run(self, run_id: str, tx: Tx | None = None) -> tuple[OrderIntent, ...]:
        """그 사이클 실행이 만든 의도 전부, 생성 순(재개 때 만든 것을 다시 만들지 않는다)."""
        ...

    async def expire_due(self, tx: Tx, now: datetime) -> tuple[OrderIntent, ...]:
        """`valid_until <= now`인 미청구 의도(AWAITING_APPROVAL, APPROVED)를 `EXPIRED`로 바꾸고
        예약을 푼다. 바뀐 뒤의 행들을 돌려준다(이벤트·승인 정리는 호출자가 같은 tx에서).
        """
        ...

    async def add_verdict(self, tx: Tx, verdict: RiskVerdict) -> int:
        """판정 행을 추가하고 id를 돌려준다(같은 의도·단계의 순번은 저장소가 매긴다)."""
        ...

    async def verdicts(self, intent_id: str) -> tuple[RiskVerdict, ...]:
        """그 의도의 판정들, 기록 순."""
        ...

    async def reserved_totals(
        self, tx: Tx | None = None, *, not_reflected_as_of: datetime | None = None
    ) -> ReservedTotals:
        """열린 의도가 쥔 예약의 합(현금 합계, 종목별 매도 수량).

        `not_reflected_as_of`(스냅샷의 `broker_as_of`)를 주면 그 스냅샷에 **아직 반영되지 않은**
        의도만 센다: 주문이 아직 접수 전이거나 접수 시각이 그 시각보다 늦은 것. 가용 현금 계산이
        같은 돈을 두 번 빼지 않게 한다. 이때 `spent_cash_krw`도 채운다: 그 시각보다 늦게 접수돼
        이미 종결된 매수 주문의 체결 금액 + 수수료(예약은 풀렸는데 스냅샷은 아직 모르는 지출).
        두 합은 같은 읽기 시점의 값이다.
        """
        ...

    async def page(
        self,
        flt: IntentFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[OrderIntent]:
        """의도 목록(닫힌 것 포함), 최신부터. 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...


class ApprovalRepo(Protocol):
    """`approvals`. 승인의 유일한 권위는 이 표의 CAS다."""

    async def insert(self, tx: Tx, approval: ApprovalRequest) -> tuple[ApprovalRequest, bool]:
        """승인 요청을 넣는다(`approval_no`는 저장소가 매긴다). 의도당 하나다.

        이미 있으면 `(기존 행, False)`.
        """
        ...

    async def decide_cas(
        self,
        tx: Tx,
        approval_id: str,
        status: ApprovalStatus,
        actor: str,
        now: datetime,
        note: str | None = None,
    ) -> bool:
        """`pending`이고 `expires_at > now`일 때만 `status`(approved·denied)로 바꾼다."""
        ...

    async def expire_due(self, tx: Tx, now: datetime) -> tuple[ApprovalRequest, ...]:
        """만료 시각이 지난 `pending` 요청을 `expired`로 바꾸고 그 행들을 돌려준다."""
        ...

    async def cancel_for_intents(self, tx: Tx, intent_ids: Collection[str], now: datetime) -> int:
        """그 의도들의 `pending` 요청을 `canceled`로 바꾼다. 바뀐 행 수."""
        ...

    async def count_pending(self, run_id: str, tx: Tx | None = None) -> int:
        """그 실행의 `pending` 승인 요청 수(0이 되면 기다리던 실행을 깨운다)."""
        ...

    async def pending(self, tx: Tx | None = None) -> tuple[ApprovalRequest, ...]:
        """`pending` 요청 전부, 요청 순."""
        ...

    async def get(self, approval_id: str, tx: Tx | None = None) -> ApprovalRequest | None:
        """id로 한 건. 없으면 None."""
        ...

    async def get_by_no(self, approval_no: int) -> ApprovalRequest | None:
        """사람이 읽는 순번 `approval_no`로 한 건(Telegram 버튼·명령). 없으면 None."""
        ...

    async def get_by_intent(self, intent_id: str, tx: Tx | None = None) -> ApprovalRequest | None:
        """그 의도의 승인 요청(의도당 하나). 없으면 None."""
        ...

    async def page(
        self,
        statuses: Collection[ApprovalStatus] | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[ApprovalRequest]:
        """승인 요청 목록, 최신부터. `statuses`가 None이면 전부. 페이지 규칙은 모듈 머리말."""
        ...


# --------------------------------------------------------------------------- 주문·체결


class OrderRepo(Protocol):
    """`orders`, `order_actions`, `fills`. 주문·취소 시도·체결."""

    async def insert_pending(self, tx: Tx, order: Order) -> int:
        """선기록 1: `PENDING_SUBMIT` 주문을 넣고 id를 돌려준다.

        Raises:
            DuplicateKeyError: `constraint`가 `CONSTRAINT_LIVE_ORDER_PER_SYMBOL`이면 그 종목에
                살아 있는 주문이 이미 있다(호출자는 트랜잭션을 버리고 `BLOCKED`).
                `CONSTRAINT_ORDER_CLIENT_KEY`면 같은 `client_key`의 주문이 이미 있다.
            ContractError: 상태가 `PENDING_SUBMIT`이 아니다.
        """
        ...

    async def insert_adopted(self, tx: Tx, order: Order) -> int:
        """브로커에 이미 있는 주문을 원장에 받아들인다(전송 전 상태가 아닌 행). 오류는 위와 같다.

        `broker_order_no`가 그 거래일에 이미 있으면 `CONSTRAINT_ORDER_BROKER_NO`.
        """
        ...

    async def cas_state(
        self,
        tx: Tx,
        order_id: int,
        from_states: Collection[OrderState],
        to_state: OrderState,
        patch: OrderPatch | None = None,
    ) -> bool:
        """현재 상태가 `from_states` 중 하나일 때만 `to_state`로 바꾸고 `patch`를 적용한다.

        `to_state`가 `from_states`에 들어 있어도 된다(상태는 그대로 두고 수량·금액만 갱신).

        Raises:
            DuplicateKeyError: `patch.broker_order_no`가 그 거래일의 다른 주문과 겹친다.
        """
        ...

    async def get(self, order_id: int, tx: Tx | None = None) -> Order | None:
        """id로 한 건. 없으면 None."""
        ...

    async def by_client_key(self, client_key: str, tx: Tx | None = None) -> Order | None:
        """우리가 만든 멱등 키 `client_key`로 한 건. 없으면 None."""
        ...

    async def by_broker_no(
        self, trade_date: date, broker_order_no: str, tx: Tx | None = None
    ) -> Order | None:
        """브로커 주문번호의 유일 범위는 거래일이다."""
        ...

    async def by_intent(self, intent_id: str, tx: Tx | None = None) -> tuple[Order, ...]:
        """그 의도의 주문 사슬, `seq` 오름차순."""
        ...

    async def live(self, symbol: str | None = None, tx: Tx | None = None) -> tuple[Order, ...]:
        """살아 있는 주문(`LIVE_ORDER_STATES`). 종목을 주면 최대 하나다."""
        ...

    async def in_states(
        self, states: Collection[OrderState], tx: Tx | None = None
    ) -> tuple[Order, ...]:
        """그 상태들의 주문 전부, id 오름차순(시작 복구와 UNKNOWN 해소가 훑는다)."""
        ...

    async def day_orders(self, trade_date: date) -> tuple[Order, ...]:
        """그 거래일의 모든 주문, id 오름차순."""
        ...

    async def page(
        self,
        flt: OrderFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[Order]:
        """주문 목록, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...

    async def insert_action(self, tx: Tx, action: OrderAction) -> int:
        """취소 선기록: 취소 시도 행을 넣고 id를 돌려준다.

        Raises:
            DuplicateKeyError: 같은 `(order_id, attempt)`가 이미 있다.
        """
        ...

    async def cas_action(
        self,
        tx: Tx,
        action_id: int,
        from_states: Collection[OrderActionState],
        to_state: OrderActionState,
        patch: OrderActionPatch | None = None,
    ) -> bool:
        """취소 시도의 현재 상태가 `from_states` 중 하나일 때만 `to_state`로 바꾸고 `patch`를
        적용한다. 아니면 False.
        """
        ...

    async def actions(self, order_id: int, tx: Tx | None = None) -> tuple[OrderAction, ...]:
        """그 주문의 취소 시도들, `attempt` 오름차순."""
        ...

    async def actions_in_states(
        self, states: Collection[OrderActionState]
    ) -> tuple[OrderAction, ...]:
        """그 상태들의 취소 시도 전부, id 오름차순(시작 복구가 끝나지 않은 취소를 찾는다)."""
        ...

    async def insert_fill(self, tx: Tx, fill: Fill) -> bool:
        """체결을 넣는다. 이미 있으면 False(같은 체결을 WS·REST·복구가 두 번 넣지 못한다).

        유일 키: EXEC는 `(order_id, cum_qty_after)`, 체결번호가 있으면 `(order_id, broker_exec_no)`,
        ADJ는 주문당 하나.
        """
        ...

    async def fills(self, order_id: int, tx: Tx | None = None) -> tuple[Fill, ...]:
        """그 주문의 체결, 누적 수량 오름차순(ADJ는 마지막)."""
        ...

    async def day_fills(self, trade_date: date) -> tuple[Fill, ...]:
        """그 거래일 주문들의 체결 전부, 체결 시각 오름차순."""
        ...


class PositionRepo(Protocol):
    """`positions`, `position_plans`, `position_plan_events`. 포지션과 보호 계획."""

    async def get(self, symbol: str, tx: Tx | None = None) -> Position | None:
        """그 종목의 포지션 행(수량 0인 닫힌 행 포함). 한 번도 없었으면 None."""
        ...

    async def upsert(self, tx: Tx, position: Position) -> None:
        """포지션 행을 넣거나 통째로 바꾼다(종목당 한 행, 지우지 않는다)."""
        ...

    async def open_positions(self, tx: Tx | None = None) -> tuple[Position, ...]:
        """수량이 0보다 큰 포지션, 종목 코드순."""
        ...

    async def all(self, tx: Tx | None = None) -> tuple[Position, ...]:
        """닫힌 포지션까지 전부(당일 실현 손익 집계용)."""
        ...

    async def plan(self, position_id: str, tx: Tx | None = None) -> PositionPlan | None:
        """`position_id`의 보호 계획. 없으면 None."""
        ...

    async def live_plans(self, tx: Tx | None = None) -> tuple[PositionPlan, ...]:
        """`ACTIVE`·`EXITING` 계획 전부."""
        ...

    async def insert_plan(self, tx: Tx, plan: PositionPlan) -> bool:
        """계획을 넣는다. `position_id`가 이미 있으면 False."""
        ...

    async def cas_plan(
        self,
        tx: Tx,
        position_id: str,
        expected_version: int,
        from_state: PlanState,
        to_state: PlanState,
        patch: PositionPlanPatch | None = None,
        *,
        bump_version: bool = False,
    ) -> bool:
        """`plan_version`과 상태가 기대와 같을 때만 바꾼다. `bump_version`이면 버전을 +1(재무장).

        `to_state == from_state`도 된다(수준만 갱신).
        """
        ...

    async def add_plan_event(self, tx: Tx, event: PositionPlanEvent) -> bool:
        """변경 이력을 넣는다. `source_key`가 이미 있으면 False — 같은 변경을 두 번 적용하지 않게
        호출자는 False면 계획 갱신도 건너뛴다.
        """
        ...

    async def plan_events(self, position_id: str) -> tuple[PositionPlanEvent, ...]:
        """그 계획의 변경 이력, 기록 순."""
        ...


class AccountRepo(Protocol):
    """`account_snapshots`, `equity_snapshots`, `reconcile_runs`, `reconcile_diffs`,
    `ledger_adjustments`, `symbol_blocks`, `foreign_orders`, `daily_summaries`.

    계좌 스냅샷과 평가 자산 시계열, 대사 실행과 그 결과(차이·원장 보정·종목 차단·외부 주문).
    """

    async def save_snapshot(
        self, tx: Tx, snapshot: AccountSnapshot, *, reconcile_id: int | None = None
    ) -> int:
        """완전한 스냅샷(보유 포함)을 한 행으로 넣고 id를 돌려준다. 일부만 읽은 것은 넣지 않는다."""
        ...

    async def latest_snapshot(self, tx: Tx | None = None) -> AccountSnapshot | None:
        """가장 최근에 저장한 스냅샷(보유 포함). 없으면 None."""
        ...

    async def add_equity(self, tx: Tx, point: EquityPoint) -> None:
        """평가 자산 시계열에 한 점을 추가한다(추가 전용)."""
        ...

    async def equity_points(
        self, since: datetime, until: datetime | None = None
    ) -> tuple[EquityPoint, ...]:
        """`since <= at`(`until`을 주면 `at < until`)인 점들, 시각 오름차순."""
        ...

    async def latest_equity(self, tx: Tx | None = None) -> EquityPoint | None:
        """가장 최근의 평가 자산 점. 없으면 None."""
        ...

    async def first_equity(self, trade_date: date) -> EquityPoint | None:
        """그 거래일의 첫 점(일일 손익의 기준 자산)."""
        ...

    async def peak_equity_krw(self) -> int | None:
        """기록된 평가 자산의 최고값(낙폭 계산). 점이 없으면 None."""
        ...

    async def begin_reconcile(self, tx: Tx, run: ReconcileRun) -> int:
        """진행 중(`outcome=None`)인 대사 행을 넣고 id를 돌려준다."""
        ...

    async def finish_reconcile(
        self,
        tx: Tx,
        reconcile_id: int,
        outcome: ReconcileOutcome,
        *,
        finished_at: datetime,
        calls: int = 0,
        diffs: int = 0,
        error: str | None = None,
    ) -> bool:
        """진행 중인 대사를 `outcome`으로 닫는다(CAS). 이미 닫혔거나 없으면 False.

        `calls`는 브로커 호출 수, `diffs`는 찾은 차이 수, `error`는 FAILED일 때의 짧은 설명이다.
        """
        ...

    async def fail_running_reconciles(self, tx: Tx, at: datetime) -> int:
        """끝나지 않은 대사 행을 `FAILED`로 닫는다(시작 복구)."""
        ...

    async def latest_reconcile(
        self, scope: ReconcileScope | None = None, tx: Tx | None = None
    ) -> ReconcileRun | None:
        """가장 최근에 **끝난** 대사. `scope`를 주면 그 범위만."""
        ...

    async def reconcile_page(
        self,
        scope: ReconcileScope | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[ReconcileRun]:
        """대사 실행 기록(진행 중인 것 포함), 최신부터. `scope`를 주면 그 범위만.

        페이지 규칙은 모듈 머리말을 본다.
        """
        ...

    async def add_diff(self, tx: Tx, diff: ReconcileDiff) -> int:
        """차이 한 건을 열린 상태로 넣고 id를 돌려준다."""
        ...

    async def diff(self, diff_id: int, tx: Tx | None = None) -> ReconcileDiff | None:
        """id로 한 건. 없으면 None."""
        ...

    async def open_diffs(
        self,
        severity: DiffSeverity | None = None,
        tx: Tx | None = None,
        *,
        code: DiffCode | None = None,
        symbol: str | None = None,
    ) -> tuple[ReconcileDiff, ...]:
        """해결되지 않은 차이."""
        ...

    async def diff_page(
        self,
        open_only: bool = False,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
        *,
        reconcile_id: int | None = None,
    ) -> Page[ReconcileDiff]:
        """차이 기록(해결된 것 포함), 최신부터. `open_only`면 열린 것만, `reconcile_id`를 주면
        그 실행이 찾은 것만. 페이지 규칙은 모듈 머리말을 본다.
        """
        ...

    async def update_diff(
        self,
        tx: Tx,
        diff_id: int,
        *,
        confirmed: int | None = None,
        severity: DiffSeverity | None = None,
        action: DiffAction | None = None,
    ) -> bool:
        """열려 있는 차이의 연속 확인 횟수·심각도·처리 내용을 고친다(준 값만)."""
        ...

    async def resolve_diff(self, tx: Tx, diff_id: int, by: str, at: datetime) -> bool:
        """차이를 해결됨으로 닫는다. 이미 닫혔으면 False."""
        ...

    async def add_adjustment(self, tx: Tx, adjustment: LedgerAdjustment) -> int:
        """원장 보정 기록을 추가하고 id를 돌려준다(추가 전용).

        수량·원가·현금을 실제로 바꾸는 쓰기는 호출자가 같은 트랜잭션에서 한다.
        """
        ...

    async def adjustments(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
        *,
        symbol: str | None = None,
    ) -> tuple[LedgerAdjustment, ...]:
        """원장 보정 기록, 기록 순. 시각(`since <= created_at < until`)과 종목으로 좁힌다.

        불변식 검사(체결의 합 + 보정 = 포지션)와 일일 리포트가 읽는다.
        """
        ...

    async def set_block(self, tx: Tx, block: SymbolBlock) -> bool:
        """종목 차단을 건다. 같은 `(symbol, reason)`의 활성 행이 있으면 False."""
        ...

    async def clear_block(
        self, tx: Tx, symbol: str, reason: SymbolBlockReason, by: str, at: datetime
    ) -> bool:
        """그 `(symbol, reason)`의 활성 차단을 푼다. 없으면 False."""
        ...

    async def active_blocks(
        self, symbol: str | None = None, tx: Tx | None = None
    ) -> tuple[SymbolBlock, ...]:
        """풀리지 않은 차단. 만료(`expires_at`) 여부는 호출자가 `SymbolBlock.active(now)`로 본다."""
        ...

    async def upsert_foreign_order(self, tx: Tx, row: ForeignOrder) -> bool:
        """`(trade_date, broker_order_no)` 기준 upsert. 새로 넣었으면 True."""
        ...

    async def foreign_orders(
        self, trade_date: date, status: ForeignOrderStatus | None = None
    ) -> tuple[ForeignOrder, ...]:
        """그 거래일의 외부 주문, 처음 본 순. `status`를 주면 그 상태만."""
        ...

    async def upsert_daily_summary(self, tx: Tx, row: DailySummary) -> None:
        """그 거래일의 집계를 넣거나 통째로 바꾼다(다시 계산해도 안전)."""
        ...

    async def daily_summary(self, trade_date: date) -> DailySummary | None:
        """그 거래일의 집계. 아직 없으면 None."""
        ...

    async def daily_summaries(self, date_from: date, date_to: date) -> tuple[DailySummary, ...]:
        """양 끝 포함, 날짜 오름차순."""
        ...


# --------------------------------------------------------------------------- 에이전트


class AgentRunRepo(Protocol):
    """`agent_runs`, `context_snapshots`, `decisions`, `decision_items`, `decision_outcomes`.

    사이클 실행과 판단 기록. 설계서와 발표 자료가 인용하는 원천이다.
    """

    async def begin_run(self, tx: Tx, run: AgentRun) -> bool:
        """실행 행을 넣는다. `(trade_date, kind, slot)`이 이미 있으면 False — 그 슬롯은 끝났다."""
        ...

    async def cas_status(
        self,
        tx: Tx,
        run_id: str,
        from_statuses: Collection[RunStatus],
        to_status: RunStatus,
        patch: AgentRunPatch | None = None,
    ) -> bool:
        """상태 CAS. 재개(`WAITING_APPROVAL → RUNNING`)는 True를 받은 쪽만 진행한다."""
        ...

    async def get(self, run_id: str, tx: Tx | None = None) -> AgentRun | None:
        """id로 한 건. 없으면 None."""
        ...

    async def runs_in(
        self, statuses: Collection[RunStatus], tx: Tx | None = None
    ) -> tuple[AgentRun, ...]:
        """그 상태들의 실행 전부, 시작 순(시작 복구가 끝나지 않은 실행을 찾는다)."""
        ...

    async def day_runs(self, trade_date: date) -> tuple[AgentRun, ...]:
        """그 거래일의 실행, 시작 순."""
        ...

    async def save_snapshot(self, tx: Tx, snapshot: ContextSnapshot) -> bool:
        """컨텍스트를 넣는다. `snapshot_id`가 이미 있으면 False(기존 것을 다시 쓴다)."""
        ...

    async def snapshot(self, snapshot_id: str) -> ContextSnapshot | None:
        """id로 컨텍스트 스냅샷 한 건. 없으면 None."""
        ...

    async def save_decision(
        self, tx: Tx, decision: DecisionRecord, items: Sequence[DecisionItem]
    ) -> bool:
        """판단과 그 항목들을 함께 넣는다. 그 실행의 판단이 이미 있으면 아무것도 넣지 않고 False.

        False면 호출자는 저장된 판단을 읽어 쓴다 — 모델을 다시 부르지 않는다.
        """
        ...

    async def decision(self, run_id: str, tx: Tx | None = None) -> StoredDecision | None:
        """그 실행의 판단과 항목들. 아직 없으면 None."""
        ...

    async def day_decisions(self, trade_date: date) -> tuple[StoredDecision, ...]:
        """그 거래일의 판단, 생성 순."""
        ...

    async def item(self, item_id: str, tx: Tx | None = None) -> DecisionItem | None:
        """id로 판단 항목 한 건. 없으면 None."""
        ...

    async def link_item_intent(self, tx: Tx, item_id: str, intent_id: str) -> bool:
        """항목에 의도를 잇는다. 이미 같은 의도가 이어져 있으면 True, 다른 의도면 False."""
        ...

    async def add_outcome(self, tx: Tx, outcome: OutcomeLabel) -> bool:
        """사후 결과 라벨을 넣는다. `(item_id, horizon)`이 이미 있으면 False."""
        ...

    async def outcomes(self, item_id: str) -> tuple[OutcomeLabel, ...]:
        """그 항목에 붙은 사후 결과 라벨들, 기록 순."""
        ...

    async def unlabelled_items(
        self, horizon: OutcomeHorizon, since: date
    ) -> tuple[DecisionItem, ...]:
        """`since` 거래일 이후의 판단 항목 중 그 구간의 라벨이 아직 없는 것."""
        ...

    async def page(
        self,
        flt: RunFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[AgentRun]:
        """실행 목록, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...


class LlmCallRepo(Protocol):
    """`llm_calls`, `prompt_versions`. 모델 호출 기록(토큰·비용)과 프롬프트 본문."""

    async def add_call(self, tx: Tx, call: ModelCall) -> int:
        """제공자 요청 한 건 = 한 행. id를 돌려준다."""
        ...

    async def spend_usd_micros(self, trade_date: date, tx: Tx | None = None) -> int:
        """그 거래일의 비용 합계(micro-USD). 거래일은 호출이 속한 실행의 거래일이다."""
        ...

    async def ensure_prompt_version(self, tx: Tx, version: PromptVersion) -> bool:
        """프롬프트 본문을 넣는다. 그 버전이 이미 있으면 False.

        Raises:
            ContractError: 같은 버전인데 해시가 다르다(본문을 바꿨으면 버전도 바꿔야 한다).
        """
        ...

    async def prompt_version(self, version: str) -> PromptVersion | None:
        """그 버전의 프롬프트 본문. 없으면 None."""
        ...

    async def get(self, call_id: int) -> ModelCall | None:
        """id로 호출 한 건. 없으면 None."""
        ...

    async def calls(self, run_id: str) -> tuple[ModelCall, ...]:
        """그 실행의 호출들, 기록 순(재시도와 폴백 포함)."""
        ...

    async def usage(self, date_from: date, date_to: date) -> tuple[LlmUsage, ...]:
        """기간(양 끝 포함)의 호출 집계. 거래일·제공자·모델별 한 행, 거래일 오름차순.

        거래일은 그 호출이 속한 실행(`agent_runs`)의 거래일이다. 본문 열을 읽지 않으므로
        사용량 화면과 일일 집계가 가볍게 부를 수 있다.
        """
        ...


# --------------------------------------------------------------------------- 기준 데이터·시세


class ReferenceRepo(Protocol):
    """`instruments`, `market_days`, `market_calendar_years`, `fee_schedules`, `tax_schedules`,
    `watchlist_entries`. 기준 데이터: 종목, 거래일 캘린더, 수수료·세금 일정, 유니버스.
    """

    async def upsert_instruments(self, tx: Tx, rows: Sequence[Instrument]) -> int:
        """종목 기준 정보를 넣거나 바꾼다. 처리한 행 수."""
        ...

    async def instrument(self, symbol: str) -> Instrument | None:
        """종목 기준 정보 한 건. 모르는 종목이면 None."""
        ...

    async def instruments(self, market: Market | None = None) -> tuple[Instrument, ...]:
        """종목 전부, 종목 코드순. `market`을 주면 그 시장만."""
        ...

    async def market_day(self, day: date) -> MarketDay | None:
        """그 날짜의 캘린더 행. 없으면 None(그 연도가 없다는 판단은 캘린더 서비스가 한다)."""
        ...

    async def market_days(self, year: int) -> tuple[MarketDay, ...]:
        """그 연도의 모든 행, 날짜 오름차순."""
        ...

    async def calendar_years(self) -> tuple[CalendarYear, ...]:
        """캘린더가 들어 있는 연도들과 그 상태, 연도 오름차순."""
        ...

    async def set_market_day(self, tx: Tx, day: MarketDay, actor: str) -> None:
        """운영자의 캘린더 수정(upsert, 출처는 operator)."""
        ...

    async def fee_rows(self, env: KiwoomEnv) -> tuple[FeeRate, ...]:
        """그 환경의 수수료 일정 행 전부, 적용 시작일 오름차순.

        어느 행이 그날 유효한지는 `CostPort`가 고른다(저장소는 고르지 않는다).
        """
        ...

    async def tax_rows(self, env: KiwoomEnv) -> tuple[TaxRate, ...]:
        """그 환경의 거래세 일정 행 전부, 적용 시작일 오름차순. 고르는 쪽은 `CostPort`다."""
        ...

    async def add_fee_row(self, tx: Tx, row: FeeRate) -> bool:
        """수수료 일정 행을 추가한다(보정 결과). 같은 유일 키가 있으면 False."""
        ...

    async def replace_watchlist(self, tx: Tx, rows: Sequence[WatchlistEntry]) -> None:
        """유니버스를 통째로 바꾼다(기존 행 삭제 후 삽입, 한 트랜잭션)."""
        ...

    async def watchlist(self) -> tuple[WatchlistEntry, ...]:
        """`rank` 오름차순."""
        ...


class MarketDataRepo(Protocol):
    """`quotes_latest`, `bars`. 대시보드가 읽는 최신 시세와 봉."""

    async def upsert_quotes(self, tx: Tx, quotes: Sequence[Quote], rev: int) -> None:
        """종목별 최신 시세를 덮어쓰고 그 행들에 개정 번호 `rev`를 찍는다(단조 증가)."""
        ...

    async def quotes_since(self, rev: int) -> QuoteBatch:
        """개정 번호가 `rev`보다 큰 시세와 현재 최대 개정 번호."""
        ...

    async def latest_quotes(self, symbols: Collection[str] | None = None) -> tuple[Quote, ...]:
        """저장된 최신 시세, 종목 코드순. `symbols`를 주면 그 종목만(없는 종목은 빠진다)."""
        ...

    async def upsert_bars(self, tx: Tx, bars: Sequence[Bar]) -> None:
        """`(symbol, interval, start_at)` 기준 upsert."""
        ...

    async def bars(self, symbol: str, interval: BarInterval, n: int) -> tuple[Bar, ...]:
        """가장 최근 `n`개를 **오래된 것부터**."""
        ...

    async def bars_between(
        self, symbol: str, interval: BarInterval, since: datetime, until: datetime, limit: int
    ) -> tuple[Bar, ...]:
        """`since <= start_at < until`인 봉 가운데 가장 최근 `limit`개를 **오래된 것부터**.

        차트의 구간 조회용이다. 호출자가 `limit`으로 응답 크기를 반드시 묶는다.
        """
        ...


class BrokerLogRepo(Protocol):
    """`broker_calls`, `ws_raw_events`, `conformance_runs`, `conformance_findings`.

    본문은 호출자가 비밀을 지운 뒤에 넘긴다(저장소는 받은 대로 쓴다).
    """

    async def add_call(self, tx: Tx, row: BrokerCallLog) -> int:
        """호출 시도 한 행을 넣고 id를 돌려준다.

        주문·취소에 얽힌 호출은 그 주문의 결과를 쓰는 트랜잭션에서 이 메서드로 함께 넣는다.
        """
        ...

    async def add_calls(self, tx: Tx, rows: Sequence[BrokerCallLog]) -> None:
        """로그 큐를 한 번에 내린다."""
        ...

    async def add_ws_frames(self, tx: Tx, rows: Sequence[WsFrameLog]) -> None:
        """받은 실시간 프레임 원문을 한 번에 넣는다(추가 전용)."""
        ...

    async def calls_for_order(self, order_id: int) -> tuple[BrokerCallLog, ...]:
        """그 주문에 얽힌 호출들(전송·취소), 시각 오름차순."""
        ...

    async def save_conformance(
        self, tx: Tx, run: ConformanceRun, findings: Sequence[ConformanceFinding]
    ) -> int:
        """탐침 실행과 항목별 결과를 함께 넣고 실행 id를 돌려준다."""
        ...

    async def latest_conformance(self, env: KiwoomEnv) -> ConformanceRun | None:
        """그 환경에서 가장 최근에 끝난 탐침 실행. 없으면 None."""
        ...

    async def conformance_findings(self, conformance_id: int) -> tuple[ConformanceFinding, ...]:
        """그 실행의 항목별 결과, 탐침 id 순."""
        ...

    async def page(
        self,
        flt: BrokerLogFilter | None = None,
        cursor: str | None = None,
        limit: int = PAGE_LIMIT_DEFAULT,
    ) -> Page[BrokerCallLog]:
        """브로커 호출 로그, 최신부터. `flt`의 조건은 AND. 페이지 규칙은 모듈 머리말을 본다."""
        ...


class ReportRepo(Protocol):
    """`daily_reports`. 거래일별 리포트(구조화 블록)."""

    async def upsert(self, tx: Tx, report: DailyReport) -> None:
        """그 거래일의 리포트를 넣거나 통째로 바꾼다."""
        ...

    async def get(self, trade_date: date) -> DailyReport | None:
        """그 거래일의 리포트. 없으면 None."""
        ...

    async def dates(self) -> tuple[date, ...]:
        """리포트가 있는 거래일, 최신부터."""
        ...

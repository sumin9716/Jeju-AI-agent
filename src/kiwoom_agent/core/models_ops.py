"""운영(제어 평면) 영역의 값: 거래 상태, 명령, heartbeat, 알림, 일정, 감사, 산출물, 브로커 로그.

두 프로세스(trader, api)가 원장을 통해서만 말하므로, 이 모델들이 곧 프로세스 간 프로토콜이다.
"""

from datetime import date
from typing import Final, Self

from pydantic import Field, field_validator, model_validator

from kiwoom_agent.core.enums import (
    ArtifactKind,
    AuditOutcome,
    CallLane,
    ClockKind,
    CommandErrorCode,
    CommandSource,
    CommandStatus,
    ComponentStatus,
    Delivery,
    IntentPurpose,
    JobId,
    JobRunStatus,
    JobTrigger,
    KiwoomEnv,
    NotificationOp,
    NotificationStatus,
    ProcessKind,
    ReportBlockKind,
    RunKind,
    RunStatus,
    SettingSource,
    Severity,
    StateReason,
    TradingState,
)
from kiwoom_agent.core.model import (
    JsonObject,
    JsonPlain,
    NonEmptyStr,
    Sha256Hex,
    ShortText,
    Symbol,
    Value,
    sorted_unique,
)
from kiwoom_agent.core.money import Ratio
from kiwoom_agent.core.timeutil import UtcDateTime
from kiwoom_agent.core.transitions import (
    HALT_REASONS,
    KILL_REASONS,
    PAUSE_REASONS,
    permits,
    permits_cancel,
)

# --------------------------------------------------------------------------- 페이지


class Page[T](Value):
    """목록 응답 한 쪽. `next_cursor`가 None이면 끝이다(불투명 base64url 커서)."""

    items: tuple[T, ...]
    next_cursor: str | None = None


# --------------------------------------------------------------------------- 거래 상태


class TradingStateRecord(Value):
    """거래 상태(원장에 한 행). 바뀔 때마다 `version`이 1씩 오른다(CAS와 명령의 expect_version)."""

    state: TradingState
    reasons: tuple[StateReason, ...] = ()
    prev_state: TradingState | None = None  # 자동 복귀할 상태(RUNNING 또는 PAUSED)
    changed_at: UtcDateTime
    changed_by: NonEmptyStr  # 행위자: `dashboard:<user>`, `telegram:<id>`, `system:<component>`
    version: int = Field(ge=1)

    @field_validator("reasons")
    @classmethod
    def _normalize_reasons(cls, value: tuple[StateReason, ...]) -> tuple[StateReason, ...]:
        return sorted_unique(value)

    @model_validator(mode="after")
    def _check(self) -> Self:
        reasons = frozenset(self.reasons)
        if self.state is TradingState.RUNNING:
            if reasons:
                raise ValueError("RUNNING에는 사유가 없다")
        elif self.state is TradingState.PAUSED:
            if not reasons or not reasons <= PAUSE_REASONS:
                raise ValueError("PAUSED에는 PAUSED 사유가 하나 이상 있어야 한다")
        elif self.state is TradingState.HALTED:
            if not reasons or not reasons <= HALT_REASONS:
                raise ValueError("HALTED에는 HALTED 사유가 하나 이상 있어야 한다")
        elif not reasons & KILL_REASONS or not reasons <= (KILL_REASONS | HALT_REASONS):
            raise ValueError("KILLED에는 KILLED 사유가 하나 이상 있어야 한다")
        if self.prev_state not in (None, TradingState.RUNNING, TradingState.PAUSED):
            raise ValueError("prev_state는 RUNNING 또는 PAUSED만 될 수 있다")
        return self

    def permits(self, purpose: IntentPurpose) -> bool:
        return permits(self.state, frozenset(self.reasons), purpose)

    def permits_cancel(self) -> bool:
        return permits_cancel(self.state, frozenset(self.reasons))


# --------------------------------------------------------------------------- 명령


class NewCommand(Value):
    """삽입할 명령. `core/commands.new_command`로 만든다(payload 검증·우선순위·TTL 적용)."""

    type: NonEmptyStr
    payload: JsonObject
    priority: int = Field(ge=0, le=9)
    source: CommandSource
    actor: NonEmptyStr
    idempotency_key: str = Field(min_length=8, max_length=128)
    created_at: UtcDateTime  # 벽시계 기준(명령 TTL은 가상 시간과 무관하다)
    expires_at: UtcDateTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.expires_at <= self.created_at:
            raise ValueError("만료 시각은 생성 시각보다 뒤여야 한다")
        return self


class CommandRecord(Value):
    """원장의 명령 행. `(source, idempotency_key)`가 유일하다."""

    id: int = Field(gt=0)
    type: NonEmptyStr
    payload: JsonObject
    priority: int = Field(ge=0, le=9)
    status: CommandStatus
    source: CommandSource
    actor: NonEmptyStr
    idempotency_key: str
    created_at: UtcDateTime
    expires_at: UtcDateTime
    claimed_at: UtcDateTime | None = None
    claimed_by: str | None = None  # 청구한 trader 인스턴스 id
    finished_at: UtcDateTime | None = None
    result: JsonObject | None = None
    error_code: CommandErrorCode | None = None
    error_message: ShortText | None = None

    @property
    def finished(self) -> bool:
        return self.status not in (CommandStatus.PENDING, CommandStatus.RUNNING)


class CommandFilter(Value):
    statuses: tuple[CommandStatus, ...] | None = None
    types: tuple[str, ...] | None = None
    source: CommandSource | None = None


class CommandRecovery(Value):
    """시작 복구에서 `running`이던 명령을 어떻게 정리했는가."""

    requeued: tuple[int, ...] = ()
    failed: tuple[int, ...] = ()


class RuntimeSettingRow(Value):
    """런타임에 바꾼 설정 한 행. 환경 변수 값을 덮어쓴다(화이트리스트 키만)."""

    key: NonEmptyStr
    value: JsonPlain
    version: int = Field(ge=1)
    updated_at: UtcDateTime
    updated_by: NonEmptyStr
    command_id: int | None = None


class EffectiveConfig(Value):
    """trader의 유효 설정(kv `system/config`). api가 설정 화면을 그릴 때 읽는다.

    trader가 시작할 때와 런타임 설정이 바뀔 때 다시 쓴다. `values`는
    `settings.redacted_summary()`의 결과라 비밀이 가려져 있고, `sources`는
    `settings.setting_sources()`의 결과다.
    """

    profile: NonEmptyStr
    instance_id: NonEmptyStr
    written_at: UtcDateTime
    values: JsonObject  # 환경 변수 이름 → 값
    sources: dict[str, SettingSource]  # 환경 변수 이름 → 출처


# --------------------------------------------------------------------------- heartbeat


class Heartbeat(Value):
    """구성 요소의 생존 신호. api는 이것으로 trader가 살아 있는지 판단한다."""

    component: NonEmptyStr
    process: ProcessKind
    instance_id: NonEmptyStr
    status: ComponentStatus
    seq: int = Field(ge=0)
    started_at: UtcDateTime
    wall_at: UtcDateTime  # 실제 벽시계. stale 판단은 이 값으로만 한다
    clock_now: UtcDateTime  # 업무 시계(가상일 수 있다)
    clock_kind: ClockKind
    clock_speed: Ratio | None = None  # 배속 시계의 배율
    detail: JsonObject = Field(default_factory=dict)


class ProcessStart(Value):
    """프로세스 시작 기록(충돌 루프 감지용)."""

    instance_id: NonEmptyStr
    wall_at: UtcDateTime


# --------------------------------------------------------------------------- 알림


class NotificationDraft(Value):
    """보낼 알림. `chat_id=None`이면 알림 대상 채팅 전부에 한 행씩 만든다.

    `dedupe_key`는 채팅 안에서 유일하다 — 같은 키를 두 번 넣어도 한 번만 간다.
    """

    # 이벤트 type 또는 `morning_notice`, `test`, `reply`, `command.confirm`, `command.result`.
    # 승인 알림과 일일 요약은 이벤트 type(`approval.*`, `report.daily_published`)을 그대로 쓴다.
    kind: NonEmptyStr
    priority: int = Field(default=5, ge=0, le=9)  # 0이 가장 급함
    dedupe_key: NonEmptyStr
    text_html: str = Field(min_length=1, max_length=4096)
    reply_markup: JsonObject | None = None
    op: NotificationOp = NotificationOp.SEND
    edit_of_id: int | None = None  # op=edit일 때 고칠 알림 행
    chat_id: int | None = None
    approval_id: str | None = None
    event_id: int | None = None
    expires_at: UtcDateTime | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.op is NotificationOp.EDIT) != (self.edit_of_id is not None):
            raise ValueError("edit_of_id는 op=edit일 때만, 그리고 반드시 있어야 한다")
        return self


class Notification(Value):
    """outbox의 알림 행."""

    id: int = Field(gt=0)
    chat_id: int
    kind: NonEmptyStr
    priority: int = Field(ge=0, le=9)
    dedupe_key: NonEmptyStr
    text_html: str
    reply_markup: JsonObject | None = None
    op: NotificationOp = NotificationOp.SEND
    edit_of_id: int | None = None
    status: NotificationStatus
    attempts: int = Field(default=0, ge=0)
    next_attempt_at: UtcDateTime | None = None
    created_at: UtcDateTime
    expires_at: UtcDateTime | None = None
    sent_at: UtcDateTime | None = None
    telegram_message_id: int | None = None
    approval_id: str | None = None
    event_id: int | None = None
    last_error: ShortText | None = None
    drop_reason: ShortText | None = None


class NotificationPatch(Value):
    """알림 상태 변경과 함께 바꿀 필드. 설정한 필드만 갱신한다."""

    attempts: int | None = Field(default=None, ge=0)
    next_attempt_at: UtcDateTime | None = None
    sent_at: UtcDateTime | None = None
    telegram_message_id: int | None = None
    last_error: ShortText | None = None
    drop_reason: ShortText | None = None


class NotificationFilter(Value):
    statuses: tuple[NotificationStatus, ...] | None = None
    kind: str | None = None
    approval_id: str | None = None


# --------------------------------------------------------------------------- 일정


class JobSpec(Value):
    """일정 작업의 정의(12.1절의 가드와 지각 정책)."""

    job_id: JobId
    requires_open_day: bool  # 거래일에만
    requires_continuous: bool = False  # 접속매매 구간에만
    requires_open_confirmed: bool = False  # 개장이 확인된 뒤에만
    skip_when_killed: bool = False
    misfire_grace_s: int = Field(ge=0)  # 이만큼 늦으면 missed
    timeout_s: int = Field(gt=0)
    manual_allowed: bool = False  # `scheduler.run_job`으로 실행할 수 있는가


class JobSlot(Value):
    """하루 계획의 한 칸: 언제 무엇을."""

    job_id: JobId
    due: UtcDateTime
    trade_date: date
    run_key: NonEmptyStr  # `core/ids.job_run_key`. 슬롯당 최대 한 번 실행을 보장하는 유일 키


class JobRun(Value):
    """작업 실행 기록(`scheduler_runs`)."""

    run_key: NonEmptyStr
    job_id: JobId
    trade_date: date
    scheduled_for: UtcDateTime
    trigger: JobTrigger
    status: JobRunStatus
    skip_reason: ShortText | None = None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    error_type: ShortText | None = None
    error_message: ShortText | None = None
    detail: JsonObject = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.status is JobRunStatus.RUNNING) != (self.finished_at is None):
            raise ValueError("finished_at은 running이 아닐 때만, 그리고 반드시 있어야 한다")
        return self


# --------------------------------------------------------------------------- 감사·세션·산출물

# `AuditEntry.action`의 값. api가 쓰고(로그인·로그아웃), trader의 감사 기록기가 쓰고(명령),
# trader의 감사 감시기(로그인 알림)와 대시보드의 감사 화면이 같은 글자로 걸러 읽는다.
AUDIT_ACTION_LOGIN: Final = "login"
AUDIT_ACTION_LOGIN_LOCKOUT: Final = "login_lockout"  # 연속 실패로 잠김
AUDIT_ACTION_LOGOUT: Final = "logout"
AUDIT_ACTION_COMMAND_PREFIX: Final = "command:"  # 뒤에 명령 type이 붙는다(`command:trading.kill`)


class AuditEntry(Value):
    """감사 로그 한 줄. 누가 무엇을 시도했고 어떻게 됐는가."""

    id: int = Field(default=0, ge=0)
    at: UtcDateTime
    actor: NonEmptyStr
    source: CommandSource
    action: NonEmptyStr  # `AUDIT_ACTION_*`. 예: `login`, `command:trading.kill`
    target: ShortText | None = None
    outcome: AuditOutcome
    ip: ShortText | None = None
    user_agent: ShortText | None = None
    command_id: int | None = None
    detail: JsonObject = Field(default_factory=dict)  # 비밀·payload 원문을 넣지 않는다


class AuditFilter(Value):
    actor: str | None = None
    action_prefix: str | None = None
    outcome: AuditOutcome | None = None


class AuthSession(Value):
    """대시보드 로그인 세션. `sid`는 쿠키 값의 해시다(원문을 저장하지 않는다)."""

    sid: str = Field(min_length=22)
    username: NonEmptyStr
    created_at: UtcDateTime
    expires_at: UtcDateTime
    revoked_at: UtcDateTime | None = None
    ip: ShortText | None = None
    user_agent: ShortText | None = None


class Artifact(Value):
    """파일 산출물(백업·내보내기·리포트). 경로는 데이터 디렉터리 기준 상대 경로다."""

    id: int = Field(default=0, ge=0)
    kind: ArtifactKind
    rel_path: NonEmptyStr
    sha256: Sha256Hex
    size_bytes: int = Field(ge=0)
    trade_date: date | None = None
    created_at: UtcDateTime
    created_by: NonEmptyStr
    meta: JsonObject = Field(default_factory=dict)
    deleted_at: UtcDateTime | None = None

    @field_validator("rel_path")
    @classmethod
    def _relative(cls, value: str) -> str:
        if value.startswith("/") or ".." in value.split("/"):
            raise ValueError("상대 경로여야 하고 상위 디렉터리를 가리킬 수 없다")
        return value


class ArtifactFilter(Value):
    kinds: tuple[ArtifactKind, ...] | None = None
    trade_date: date | None = None
    include_deleted: bool = False


# --------------------------------------------------------------------------- 에이전트 실행 목록


class RunFilter(Value):
    trade_date: date | None = None
    kind: RunKind | None = None
    statuses: tuple[RunStatus, ...] | None = None


# --------------------------------------------------------------------------- 브로커 로그


class BrokerCallLog(Value):
    """브로커 호출 시도 한 번(`broker_calls`). 본문은 비밀을 지운 뒤에만 넣는다."""

    id: int = Field(default=0, ge=0)
    at: UtcDateTime
    api_id: NonEmptyStr
    lane: CallLane
    order_id: int | None = None
    action_id: int | None = None
    attempt: int = Field(default=1, ge=1)
    delivery: Delivery
    http_status: int | None = None
    broker_code: str | None = None
    error_kind: ShortText | None = None  # 오류의 `code`
    elapsed_ms: int = Field(ge=0)
    request_json: str | None = None
    response_text: str | None = None


class WsFrameLog(Value):
    """받은 실시간 프레임 원문(`ws_raw_events`). 주문 관련 프레임만 남긴다."""

    id: int = Field(default=0, ge=0)
    received_at: UtcDateTime
    conn_seq: int = Field(ge=0)  # 몇 번째 연결에서 받았는가
    frame_type: ShortText
    item: ShortText | None = None
    order_id: int | None = None
    payload: str


class BrokerLogFilter(Value):
    api_id: str | None = None
    order_id: int | None = None
    errors_only: bool = False


class ConformanceFinding(Value):
    """적합성 탐침 한 항목의 결과. 가정이 틀렸으면 어떤 스위치를 바꿀지 제안한다."""

    probe_id: NonEmptyStr
    passed: bool | None  # None = 건너뜀
    detail: ShortText | None = None
    suggested_switch: ShortText | None = None
    suggested_value: ShortText | None = None


class ConformanceRun(Value):
    """적합성 탐침 실행 한 번(`kiwoom-agent doctor`)."""

    id: int = Field(default=0, ge=0)
    env: KiwoomEnv
    started_at: UtcDateTime
    finished_at: UtcDateTime
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    artifact_id: int | None = None


# --------------------------------------------------------------------------- 리포트


class ReportBlock(Value):
    """일일 리포트의 구조화 블록 하나. 화면과 Markdown 내보내기가 같은 블록을 그린다."""

    kind: ReportBlockKind
    title_ko: ShortText
    data: JsonObject


class DailyReport(Value):
    trade_date: date
    blocks: tuple[ReportBlock, ...]
    generated_at: UtcDateTime


# --------------------------------------------------------------------------- 이벤트 목록 필터


class EventFilter(Value):
    """이벤트 목록 조건. 조건들은 AND로 묶인다."""

    topics: tuple[str, ...] | None = None
    types: tuple[str, ...] | None = None
    min_severity: Severity | None = None
    symbol: Symbol | None = None
    subject: str | None = None
    correlation: str | None = None
    trade_date: date | None = None

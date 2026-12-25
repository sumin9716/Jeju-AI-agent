"""활동 기록, 리포트, 시스템 상태, 운영 작업 경로(api.md 4.6절).

본문은 W3-20이 채운다. 경로, 함수 이름, 와이어에 보이는 매개변수, 응답 모델, docstring은 OpenAPI의
일부라 바꾸지 않는다.
"""

from datetime import date
from typing import Annotated, Any, Final

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from kiwoom_agent.api.schemas import (
    COMMAND_RESPONSES,
    ArtifactList,
    AuditPage,
    BackupList,
    BrokerCallPage,
    CommandIn,
    CommandOut,
    CommandPage,
    ConformanceOut,
    CursorParam,
    DailyReportOut,
    EventIdQuery,
    EventPage,
    ExportIn,
    FeeScheduleOut,
    IdempotencyKeyHeader,
    JobRunList,
    JobsOut,
    LimitParam,
    NotificationPage,
    ReconcileDiffPage,
    ReconcileRunIn,
    ReconcileRunPage,
    ReportList,
    ResolveDiffIn,
    RowIdAliasPath,
    RowIdPath,
    RowIdQuery,
    SymbolQuery,
    SystemConfigOut,
    SystemStatusOut,
    WireAssumptionsOut,
)
from kiwoom_agent.core.enums import (
    ArtifactKind,
    AuditOutcome,
    CommandSource,
    CommandStatus,
    JobId,
    NotificationStatus,
    ReconcileScope,
    Severity,
)

router = APIRouter(prefix="/api")

# 유일한 비-JSON 응답. 파일 종류에 따라 셋 가운데 하나다.
_DOWNLOAD_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    200: {
        "description": "첨부 파일",
        "content": {
            media_type: {"schema": {"type": "string"}}
            for media_type in ("text/markdown", "text/csv", "application/x-ndjson")
        },
    }
}

# --------------------------------------------------------------------------- 활동


@router.get("/events", response_model=EventPage)
async def list_events(
    request: Request,
    after_id: EventIdQuery = None,
    types: Annotated[list[str] | None, Query()] = None,
    topics: Annotated[list[str] | None, Query()] = None,
    severity: Severity | None = None,
    symbol: SymbolQuery = None,
    subject: str | None = None,
    correlation: str | None = None,
    trade_date: date | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> EventPage:
    """이벤트 목록(최신부터). `after_id`를 주면 그 뒤를 오래된 것부터 따라잡는다.

    `severity`는 최소 심각도다. `after_id`와 `cursor`는 함께 쓸 수 없다.
    """
    raise NotImplementedError


@router.get("/audit", response_model=AuditPage)
async def list_audit(
    request: Request,
    actor: str | None = None,
    action_prefix: str | None = None,
    outcome: AuditOutcome | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> AuditPage:
    """감사 기록(최신부터)."""
    raise NotImplementedError


@router.get("/commands", response_model=CommandPage)
async def list_commands(
    request: Request,
    statuses: Annotated[list[CommandStatus] | None, Query()] = None,
    types: Annotated[list[str] | None, Query()] = None,
    source: CommandSource | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> CommandPage:
    """명령 이력(최신부터)."""
    raise NotImplementedError


@router.get("/commands/{id}", response_model=CommandOut)
async def get_command(
    request: Request,
    command_id: RowIdAliasPath,
    wait_ms: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> CommandOut:
    """명령의 상태. `wait_ms`를 주면 끝나거나 그 시간이 지날 때까지 기다린다. 언제나 200이다."""
    raise NotImplementedError


@router.get("/notifications", response_model=NotificationPage)
async def list_notifications(
    request: Request,
    statuses: Annotated[list[NotificationStatus] | None, Query()] = None,
    kind: str | None = None,
    approval_id: str | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> NotificationPage:
    """Telegram 알림 이력(최신부터)."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 리포트·산출물


@router.get("/reports", response_model=ReportList)
async def list_reports(request: Request) -> ReportList:
    """리포트가 있는 거래일(최신부터)."""
    raise NotImplementedError


@router.post("/reports/export", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def export_reports(
    request: Request,
    body: ExportIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `report.export`: 기간 리포트를 파일로 만든다."""
    raise NotImplementedError


@router.get("/reports/{trade_date}", response_model=DailyReportOut)
async def get_report(request: Request, trade_date: date) -> DailyReportOut:
    """하루의 리포트와 산출물."""
    raise NotImplementedError


@router.get("/artifacts", response_model=ArtifactList)
async def list_artifacts(
    request: Request,
    kinds: Annotated[list[ArtifactKind] | None, Query()] = None,
    trade_date: date | None = None,
) -> ArtifactList:
    """리포트, 내보내기, 백업 파일의 목록."""
    raise NotImplementedError


@router.get(
    "/artifacts/{id}/download",
    response_class=FileResponse,
    responses=_DOWNLOAD_RESPONSES,
)
async def download_artifact(request: Request, artifact_id: RowIdAliasPath) -> FileResponse:
    """산출물 파일을 내려받는다. 백업과 지워진 파일은 404다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 시스템 상태·작업


@router.get("/system/status", response_model=SystemStatusOut)
async def get_system_status(request: Request) -> SystemStatusOut:
    """두 프로세스의 상태, 시계, 스트림, 브로커 제한."""
    raise NotImplementedError


@router.get("/system/config", response_model=SystemConfigOut)
async def get_system_config(request: Request) -> SystemConfigOut:
    """유효 설정과 출처. 비밀은 가려져 있다."""
    raise NotImplementedError


@router.get("/system/jobs", response_model=JobsOut)
async def list_jobs(request: Request) -> JobsOut:
    """오늘의 작업 일정과 실행 결과."""
    raise NotImplementedError


@router.get("/system/job-runs", response_model=JobRunList)
async def list_job_runs(
    request: Request,
    trade_date: date | None = None,
    job_id: JobId | None = None,
) -> JobRunList:
    """작업 실행 이력. 기본은 오늘이다."""
    raise NotImplementedError


@router.post(
    "/system/jobs/{job_id}/run",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def run_job(
    request: Request,
    job_id: JobId,
    body: CommandIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `scheduler.run_job`: 작업을 지금 실행한다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 대사


@router.get("/system/reconcile/runs", response_model=ReconcileRunPage)
async def list_reconcile_runs(
    request: Request,
    scope: ReconcileScope | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> ReconcileRunPage:
    """대사 실행 이력(최신부터)."""
    raise NotImplementedError


@router.get("/system/reconcile/diffs", response_model=ReconcileDiffPage)
async def list_reconcile_diffs(
    request: Request,
    open_only: bool = False,
    reconcile_id: RowIdQuery = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> ReconcileDiffPage:
    """원장과 브로커의 차이(최신부터). `open_only=true`면 해소되지 않은 것만이다."""
    raise NotImplementedError


@router.post("/system/reconcile/run", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def run_reconcile(
    request: Request,
    body: ReconcileRunIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `reconcile.run`: 지금 대사한다."""
    raise NotImplementedError


@router.post(
    "/system/reconcile/diffs/{diff_id}/resolve",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def resolve_reconcile_diff(
    request: Request,
    diff_id: RowIdPath,
    body: ResolveDiffIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `reconcile.resolve_diff`: 차이 하나를 사람이 확정한다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 브로커


@router.get("/system/broker-calls", response_model=BrokerCallPage)
async def list_broker_calls(
    request: Request,
    api_id: str | None = None,
    order_id: RowIdQuery = None,
    errors_only: bool = False,
    bodies: bool = False,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> BrokerCallPage:
    """브로커 호출 기록(최신부터). 본문은 `bodies=true`일 때만 채운다."""
    raise NotImplementedError


@router.get("/system/wire-assumptions", response_model=WireAssumptionsOut)
async def get_wire_assumptions(request: Request) -> WireAssumptionsOut:
    """브로커 와이어 가정의 현재 값과 적합성 검사 결과."""
    raise NotImplementedError


@router.get("/system/conformance", response_model=ConformanceOut)
async def get_conformance(request: Request) -> ConformanceOut:
    """이 환경의 최신 적합성 검사."""
    raise NotImplementedError


@router.get("/system/fee-schedule", response_model=FeeScheduleOut)
async def get_fee_schedule(request: Request) -> FeeScheduleOut:
    """이 환경의 수수료와 세율."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 백업·알림 시험


@router.get("/system/backups", response_model=BackupList)
async def list_backups(request: Request) -> BackupList:
    """원장 백업 목록. 내려받을 수는 없다."""
    raise NotImplementedError


@router.post("/system/backups/run", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def run_backup(
    request: Request,
    body: CommandIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `backup.run`: 지금 백업한다."""
    raise NotImplementedError


@router.post("/system/notify-test", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def send_notify_test(
    request: Request,
    body: CommandIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `notify.test`: 시험 알림을 보낸다."""
    raise NotImplementedError

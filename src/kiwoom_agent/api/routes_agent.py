"""에이전트 실행, 판단, 모델 호출, 승인 경로(api.md 4.3절).

본문은 W3-19가 채운다. 경로, 함수 이름, 와이어에 보이는 매개변수, 응답 모델, docstring은 OpenAPI의
일부라 바꾸지 않는다.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from kiwoom_agent.api.schemas import (
    COMMAND_RESPONSES,
    ApprovalDecisionIn,
    ApprovalDetailOut,
    ApprovalPage,
    ApprovalStatusQuery,
    CommandIn,
    CommandOut,
    CursorParam,
    FromDateQuery,
    IdempotencyKeyHeader,
    IdPath,
    LimitParam,
    LlmCallOut,
    LlmUsageOut,
    RowIdAliasPath,
    RunDetailOut,
    RunPage,
    SnapshotOut,
    ToDateQuery,
)
from kiwoom_agent.core.enums import RunKind, RunStatus

router = APIRouter(prefix="/api")

# --------------------------------------------------------------------------- 실행


@router.get("/runs", response_model=RunPage)
async def list_runs(
    request: Request,
    trade_date: date | None = None,
    kind: RunKind | None = None,
    statuses: Annotated[list[RunStatus] | None, Query()] = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> RunPage:
    """에이전트 실행 목록(최신부터)과 판단 요약."""
    raise NotImplementedError


@router.get("/runs/{run_id}", response_model=RunDetailOut)
async def get_run(request: Request, run_id: IdPath) -> RunDetailOut:
    """실행 상세: 판단, 항목, 의도, 모델 호출."""
    raise NotImplementedError


@router.get("/runs/{run_id}/snapshot", response_model=SnapshotOut)
async def get_run_snapshot(request: Request, run_id: IdPath) -> SnapshotOut:
    """이 실행에서 모델에 준 입력 전체."""
    raise NotImplementedError


@router.get("/llm-calls/{id}", response_model=LlmCallOut)
async def get_llm_call(request: Request, call_id: RowIdAliasPath) -> LlmCallOut:
    """모델 호출 한 번의 전체 기록(프롬프트와 응답 본문 포함)."""
    raise NotImplementedError


@router.get("/llm/usage", response_model=LlmUsageOut)
async def get_llm_usage(
    request: Request,
    date_from: FromDateQuery = None,
    date_to: ToDateQuery = None,
) -> LlmUsageOut:
    """모델 비용과 호출 집계. 기본은 최근 30일이고 400일까지 묻는다."""
    raise NotImplementedError


@router.post("/agent/run-now", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def run_agent_now(
    request: Request,
    body: CommandIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `agent.run_now`: 지금 에이전트를 한 번 실행한다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 승인


@router.get("/approvals", response_model=ApprovalPage)
async def list_approvals(
    request: Request,
    status: ApprovalStatusQuery = ApprovalStatusQuery.PENDING,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> ApprovalPage:
    """승인 요청 목록(최신부터). 기본은 대기 중인 것만이다."""
    raise NotImplementedError


@router.get("/approvals/{approval_id}", response_model=ApprovalDetailOut)
async def get_approval(request: Request, approval_id: IdPath) -> ApprovalDetailOut:
    """승인 상세: 의도, 리스크 판정, 보낸 알림."""
    raise NotImplementedError


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def decide_approval(
    request: Request,
    approval_id: IdPath,
    body: ApprovalDecisionIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `approval.decide`: 진입을 승인하거나 거부한다."""
    raise NotImplementedError

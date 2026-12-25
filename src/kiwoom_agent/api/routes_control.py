"""거래 상태 제어, 리스크, 종목 차단, 런타임 설정 경로(api.md 4.5절).

본문은 W3-20이 채운다. 경로, 함수 이름, 와이어에 보이는 매개변수, 응답 모델, docstring은 OpenAPI의
일부라 바꾸지 않는다.
"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from kiwoom_agent.api.schemas import (
    COMMAND_RESPONSES,
    BlockIn,
    BlockList,
    CommandOut,
    ControlStateOut,
    FlattenIn,
    IdempotencyKeyHeader,
    IdPath,
    ReasonIn,
    ResetIn,
    ResumeIn,
    RiskStatusOut,
    RuntimeSettingsOut,
    SettingSetIn,
    SymbolPath,
    SymbolQuery,
    UnblockIn,
)

router = APIRouter(prefix="/api")

# --------------------------------------------------------------------------- 거래 상태


@router.get("/control/state", response_model=ControlStateOut)
async def get_control_state(request: Request) -> ControlStateOut:
    """거래 상태, 멈춘 사유, 지금 할 수 있는 제어."""
    raise NotImplementedError


@router.post("/control/kill", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def kill_trading(
    request: Request,
    body: ReasonIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `trading.kill`: 모든 주문 활동을 멈춘다."""
    raise NotImplementedError


@router.post("/control/pause", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def pause_trading(
    request: Request,
    body: ReasonIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `trading.pause`: 새 진입을 멈춘다. 보호 청산은 계속한다."""
    raise NotImplementedError


@router.post("/control/resume", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def resume_trading(
    request: Request,
    body: ResumeIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `trading.resume`: 일시정지를 풀고 거래를 재개한다."""
    raise NotImplementedError


@router.post("/control/reset", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def reset_trading(
    request: Request,
    body: ResetIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `trading.reset`: 자동 중단·긴급 정지를 사유를 확인하고 일시정지로 되돌린다."""
    raise NotImplementedError


@router.post("/control/flatten", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def flatten_positions(
    request: Request,
    body: FlattenIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `trading.flatten`: 보유를 전부(또는 한 종목) 청산한다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 리스크·종목 차단


@router.get("/risk/status", response_model=RiskStatusOut)
async def get_risk_status(request: Request) -> RiskStatusOut:
    """손익, 낙폭, 노출과 한도 사용량(표시용)."""
    raise NotImplementedError


@router.get("/risk/blocks", response_model=BlockList)
async def list_blocks(request: Request, symbol: SymbolQuery = None) -> BlockList:
    """지금 걸려 있는 종목 차단."""
    raise NotImplementedError


@router.post("/risk/blocks", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def block_symbol(
    request: Request,
    body: BlockIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `symbol.block`: 종목을 차단한다."""
    raise NotImplementedError


@router.post(
    "/risk/blocks/{symbol}/clear",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def unblock_symbol(
    request: Request,
    symbol: SymbolPath,
    body: UnblockIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `symbol.unblock`: 종목 차단을 푼다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 런타임 설정


@router.get("/settings/runtime", response_model=RuntimeSettingsOut)
async def get_runtime_settings(request: Request) -> RuntimeSettingsOut:
    """런타임에 바꿀 수 있는 설정과 지금 값."""
    raise NotImplementedError


@router.post(
    "/settings/runtime/{key}",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def set_runtime_setting(
    request: Request,
    key: IdPath,
    body: SettingSetIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `settings.set`: 런타임 설정 하나를 바꾼다."""
    raise NotImplementedError

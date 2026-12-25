"""개요, 계좌, 포지션, 의도, 주문, 체결 경로(api.md 4.2절).

본문은 W3-19가 채운다. 경로, 함수 이름, 와이어에 보이는 매개변수, 응답 모델, docstring은 OpenAPI의
일부라 바꾸지 않는다.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from kiwoom_agent.api.schemas import (
    COMMAND_RESPONSES,
    CancelAllIn,
    CommandIn,
    CommandOut,
    CursorParam,
    DailySummaryList,
    EquityPointList,
    FillPage,
    FromDateQuery,
    IdempotencyKeyHeader,
    IdPath,
    IntentDetailOut,
    IntentPage,
    LimitParam,
    ManualExitIn,
    OrderDetailOut,
    OrderPage,
    OverviewOut,
    PositionDetailOut,
    PositionList,
    ResolveOrderIn,
    RowIdPath,
    RowIdQuery,
    SymbolPath,
    SymbolQuery,
    ToDateQuery,
)
from kiwoom_agent.core.enums import IntentPurpose, IntentSource, IntentState, OrderState, Side

router = APIRouter(prefix="/api")

# --------------------------------------------------------------------------- 개요·계좌


@router.get("/overview", response_model=OverviewOut)
async def get_overview(request: Request) -> OverviewOut:
    """첫 화면의 요약."""
    raise NotImplementedError


@router.get("/equity", response_model=EquityPointList)
async def get_equity(
    request: Request,
    date_from: FromDateQuery = None,
    date_to: ToDateQuery = None,
) -> EquityPointList:
    """평가 자산 시계열(오래된 것부터). 기본은 오늘이고 31일까지 묻는다. 점이 많으면 솎는다."""
    raise NotImplementedError


@router.get("/performance/daily", response_model=DailySummaryList)
async def list_daily_performance(
    request: Request,
    date_from: FromDateQuery = None,
    date_to: ToDateQuery = None,
) -> DailySummaryList:
    """일별 성과. 기본은 최근 90일이고 400일까지 묻는다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 포지션


@router.get("/positions", response_model=PositionList)
async def list_positions(request: Request, include_closed: bool = False) -> PositionList:
    """포지션 목록과 표시용 평가값. 기본은 보유 중인 것만이다."""
    raise NotImplementedError


@router.get("/positions/{symbol}", response_model=PositionDetailOut)
async def get_position(request: Request, symbol: SymbolPath) -> PositionDetailOut:
    """포지션 상세: 보호 계획 이력, 미체결 주문, 최근 의도."""
    raise NotImplementedError


@router.post(
    "/positions/{symbol}/exit",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def exit_position(
    request: Request,
    symbol: SymbolPath,
    body: ManualExitIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `order.manual_exit`: 한 종목을 수동으로 청산한다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 의도


@router.get("/intents", response_model=IntentPage)
async def list_intents(
    request: Request,
    states: Annotated[list[IntentState] | None, Query()] = None,
    purposes: Annotated[list[IntentPurpose] | None, Query()] = None,
    sources: Annotated[list[IntentSource] | None, Query()] = None,
    symbol: SymbolQuery = None,
    run_id: str | None = None,
    trade_date: date | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> IntentPage:
    """주문 의도 목록(최신부터)과 주문 사슬 집계."""
    raise NotImplementedError


@router.get("/intents/{intent_id}", response_model=IntentDetailOut)
async def get_intent(request: Request, intent_id: IdPath) -> IntentDetailOut:
    """의도 상세: 판단 항목, 리스크 판정, 승인, 주문 사슬."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 주문
# 고정 경로(`/orders/cancel-all`)를 매개변수 경로보다 먼저 선언한다.


@router.get("/orders", response_model=OrderPage)
async def list_orders(
    request: Request,
    states: Annotated[list[OrderState] | None, Query()] = None,
    live: bool = False,
    purposes: Annotated[list[IntentPurpose] | None, Query()] = None,
    symbol: SymbolQuery = None,
    side: Side | None = None,
    intent_id: str | None = None,
    trade_date: date | None = None,
    needs_operator: bool | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> OrderPage:
    """주문 목록(최신부터). `live=true`면 살아 있는 주문만이며 `states`와 함께 쓸 수 없다."""
    raise NotImplementedError


@router.post("/orders/cancel-all", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def cancel_all_orders(
    request: Request,
    body: CancelAllIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `order.cancel_all`: 미체결 주문을 한꺼번에 취소한다."""
    raise NotImplementedError


@router.get("/orders/{order_id}", response_model=OrderDetailOut)
async def get_order(request: Request, order_id: RowIdPath) -> OrderDetailOut:
    """주문 상세: 재호가 사슬, 취소 시도, 체결, 브로커 호출 기록."""
    raise NotImplementedError


@router.post(
    "/orders/{order_id}/cancel",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def cancel_order(
    request: Request,
    order_id: RowIdPath,
    body: CommandIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `order.cancel`: 주문 하나를 취소한다."""
    raise NotImplementedError


@router.post(
    "/orders/{order_id}/resolve",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def resolve_order(
    request: Request,
    order_id: RowIdPath,
    body: ResolveOrderIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `order.resolve_unknown`: 결과를 알 수 없는 주문을 사람이 확정한다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 체결


@router.get("/fills", response_model=FillPage)
async def list_fills(
    request: Request,
    symbol: SymbolQuery = None,
    side: Side | None = None,
    trade_date: date | None = None,
    order_id: RowIdQuery = None,
    intent_id: str | None = None,
    cursor: CursorParam = None,
    limit: LimitParam = None,
) -> FillPage:
    """체결 목록(최신부터)."""
    raise NotImplementedError

"""장 상태, 캘린더, 유니버스, 시세, 차트 경로(api.md 4.4절).

본문은 W3-20이 채운다. 경로, 함수 이름, 와이어에 보이는 매개변수, 응답 모델, docstring은 OpenAPI의
일부라 바꾸지 않는다.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import JSONResponse

from kiwoom_agent.api.schemas import (
    COMMAND_RESPONSES,
    CalendarDayIn,
    CalendarOut,
    CandleList,
    CommandOut,
    FromInstantQuery,
    IdempotencyKeyHeader,
    InstrumentDetailOut,
    MarkerList,
    MarketSessionOut,
    QuoteList,
    SymbolPath,
    ToInstantQuery,
    WatchlistOut,
)
from kiwoom_agent.core.enums import BarInterval

router = APIRouter(prefix="/api")

# --------------------------------------------------------------------------- 장 상태·캘린더


@router.get("/market/session", response_model=MarketSessionOut)
async def get_market_session(request: Request) -> MarketSessionOut:
    """지금의 장 단계와 오늘의 기준 시각."""
    raise NotImplementedError


@router.get("/market/calendar", response_model=CalendarOut)
async def get_market_calendar(
    request: Request,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
) -> CalendarOut:
    """한 해의 거래일 캘린더. 기본은 올해다."""
    raise NotImplementedError


@router.post(
    "/market/calendar/{date}",
    response_model=CommandOut,
    responses=COMMAND_RESPONSES,
)
async def set_market_day(
    request: Request,
    day: Annotated[date, Path(alias="date")],
    body: CalendarDayIn,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """명령 `calendar.set_day`: 캘린더의 하루를 고친다."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 유니버스·시세·종목


@router.get("/market/watchlist", response_model=WatchlistOut)
async def get_watchlist(request: Request) -> WatchlistOut:
    """오늘의 유니버스와 시세."""
    raise NotImplementedError


@router.get("/market/quotes", response_model=QuoteList)
async def list_quotes(request: Request, symbols: str | None = None) -> QuoteList:
    """최신 시세. `symbols`는 쉼표로 구분한 종목 코드(최대 100개)이고 없으면 저장된 전부다."""
    raise NotImplementedError


@router.get("/market/instruments/{symbol}", response_model=InstrumentDetailOut)
async def get_instrument(request: Request, symbol: SymbolPath) -> InstrumentDetailOut:
    """종목 기준 정보, 시세, 차단, 보유 수량."""
    raise NotImplementedError


# --------------------------------------------------------------------------- 차트


@router.get("/market/candles/{symbol}", response_model=CandleList)
async def list_candles(
    request: Request,
    symbol: SymbolPath,
    interval: BarInterval,
    at_from: FromInstantQuery = None,
    at_to: ToInstantQuery = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 300,
) -> CandleList:
    """봉(오래된 것부터). 범위를 주지 않으면 최신 `limit`개다."""
    raise NotImplementedError


@router.get("/market/markers/{symbol}", response_model=MarkerList)
async def list_markers(
    request: Request,
    symbol: SymbolPath,
    at_from: FromInstantQuery = None,
    at_to: ToInstantQuery = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
) -> MarkerList:
    """차트에 겹칠 체결과 판단(오래된 것부터). 기본은 최근 5일이다."""
    raise NotImplementedError

"""이벤트 스트림 경로(api.md 8절).

본문과 `TraderClockView`, `EventTailer`, `StreamHub`는 W2-23이 채운다. 경로, 함수 이름, 질의
매개변수, docstring은 OpenAPI의 일부라 바꾸지 않는다. `Last-Event-ID` 헤더는 매개변수로 선언하지
않고 요청에서 읽는다 — 브라우저가 스스로 붙이는 헤더라 클라이언트 타입에 드러나면 혼란을 준다.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

router = APIRouter(prefix="/api")


@router.get("/stream", response_class=EventSourceResponse)
async def stream(
    request: Request,
    last_event_id: Annotated[str | None, Query(max_length=64)] = None,
) -> AsyncIterator[ServerSentEvent]:
    """원장 이벤트와 틱·시세의 스트림. 거절도 200이며 `bye` 프레임으로 이유를 알린다."""
    raise NotImplementedError
    # FastAPI는 비동기 생성기인 처리 함수만 스트림 경로로 본다. 이 줄이 함수를 생성기로 만든다.
    yield ServerSentEvent()

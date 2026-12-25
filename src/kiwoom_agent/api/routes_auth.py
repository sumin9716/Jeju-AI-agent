"""로그인, 로그아웃, 세션, 서버 정보 경로(api.md 4.1절, 7절).

본문은 W2-23이 채운다. 경로, 함수 이름, 요청·응답 모델, docstring은 OpenAPI의 일부라 바꾸지 않는다.
"""

from fastapi import APIRouter, Request, Response

from kiwoom_agent.api.schemas import ErrorOut, LoginIn, MetaOut, OkOut, SessionOut

router = APIRouter(prefix="/api")


@router.post("/auth/login", response_model=SessionOut, responses={429: {"model": ErrorOut}})
async def login(request: Request, response: Response, body: LoginIn) -> SessionOut:
    """로그인하고 세션 쿠키를 받는다. 실패는 사유와 무관하게 같은 401이다."""
    raise NotImplementedError


@router.post("/auth/logout", response_model=OkOut)
async def logout(request: Request, response: Response) -> OkOut:
    """이 세션을 폐기하고 쿠키를 지운다. 이 세션의 스트림도 끝난다."""
    raise NotImplementedError


@router.get("/auth/session", response_model=SessionOut)
async def get_session(request: Request) -> SessionOut:
    """지금 세션. 로그인하지 않았으면 401이다."""
    raise NotImplementedError


@router.get("/meta", response_model=MetaOut)
async def get_meta(request: Request) -> MetaOut:
    """로그인 전에도 읽을 수 있는 서버 정보."""
    raise NotImplementedError

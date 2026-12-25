"""FastAPI 앱 조립과 상태 확인 경로(api.md 6.2절).

지금은 상태 확인 경로 두 개의 계약만 있다. `create_app`과 미들웨어는 W2-22가 이 파일에 더한다.
경로, 함수 이름, 응답 모델, docstring은 OpenAPI의 일부라 바꾸지 않는다.
"""

from fastapi import APIRouter, Request

from kiwoom_agent.api.schemas import HealthOut, ReadyOut

health_router = APIRouter()


@health_router.get("/healthz", response_model=HealthOut)
async def healthz(request: Request) -> HealthOut:
    """프로세스가 살아 있는지 답한다. 원장을 읽지 않으며 종료 중에도 200이다."""
    raise NotImplementedError


@health_router.get("/readyz", response_model=ReadyOut)
async def readyz(request: Request) -> ReadyOut:
    """원장이 열려 있고 그 프로필이 설정과 같으면 200, 아니면 503이다."""
    raise NotImplementedError

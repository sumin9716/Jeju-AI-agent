"""OpenAPI 문서와 명령 카탈로그를 파일로 고정한다(api.md 10.1절, 10.6절).

`web/openapi.json`과 `web/src/api/fixtures/command_catalogue.json`은 이 모듈의 출력 그대로다. 같은
코드는 언제나 같은 바이트를 내야 어긋남 검사가 뜻이 있으므로, 여기와 스키마 생성 경로에서는 설정,
환경 변수, 시각을 읽지 않는다.
"""

import json
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any, Final

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from pydantic.json_schema import models_json_schema

from kiwoom_agent.api.schemas import ERROR_RESPONSES, STREAM_FRAME_MODELS
from kiwoom_agent.core.about import CONTRACT_VERSION
from kiwoom_agent.core.commands import describe_commands
from kiwoom_agent.core.errors import ContractError

OPENAPI_TITLE: Final = "kiwoom-agent API"

_REF_PREFIX: Final = "#/components/schemas/"
_SPLIT_SUFFIXES: Final = ("-Input", "-Output")

# --------------------------------------------------------------------------- 계약 앱


def new_fastapi(
    *,
    docs_enabled: bool = False,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    """계약에 영향을 주는 앱 설정(제목, 버전, `operation_id` 규칙, 오류 응답)을 한 곳에 둔다."""
    return FastAPI(
        title=OPENAPI_TITLE,
        version=CONTRACT_VERSION,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
        generate_unique_id_function=lambda route: route.name,
        responses=ERROR_RESPONSES,
        lifespan=lifespan,
    )


def include_contract_routes(app: FastAPI) -> None:
    """라우터를 고정된 순서로 붙인다. 앱 조립과 계약 앱이 같은 함수를 쓴다."""
    # app.py가 이 모듈을 import하므로 순환을 피하려고 함수 안에서 import한다.
    from kiwoom_agent.api.app import health_router
    from kiwoom_agent.api.routes_agent import router as agent_router
    from kiwoom_agent.api.routes_auth import router as auth_router
    from kiwoom_agent.api.routes_control import router as control_router
    from kiwoom_agent.api.routes_market import router as market_router
    from kiwoom_agent.api.routes_system import router as system_router
    from kiwoom_agent.api.routes_trading import router as trading_router
    from kiwoom_agent.api.sse import router as stream_router

    for router in (
        health_router,
        auth_router,
        stream_router,
        trading_router,
        agent_router,
        market_router,
        control_router,
        system_router,
    ):
        app.include_router(router)


def contract_app() -> FastAPI:
    """설정도 원장도 없이 경로 계약만 가진 앱. 문서 생성과 검사에만 쓴다."""
    app = new_fastapi()
    include_contract_routes(app)
    return app


# --------------------------------------------------------------------------- OpenAPI


def build_openapi(app: FastAPI | None = None) -> dict[str, Any]:
    """앱의 OpenAPI 문서에 스트림 프레임 모델을 더한 것.

    스트림 경로의 응답은 일반 스키마라 프레임 모델이 스스로 나오지 않는다.
    """
    app = app if app is not None else contract_app()
    # app.openapi()는 결과를 캐시하므로 쓰지 않는다.
    schema = _join_split_schemas(
        get_openapi(title=app.title, version=app.version, routes=app.routes)
    )
    _, frames = models_json_schema(
        [(model, "serialization") for model in STREAM_FRAME_MODELS],
        ref_template=_REF_PREFIX + "{model}",
    )
    schemas = schema["components"]["schemas"]
    _merge_schemas(schemas, frames["$defs"])
    _open_self_referencing_arrays(schemas)
    return schema


def render_openapi(schema: Mapping[str, Any] | None = None) -> str:
    return _render(dict(schema) if schema is not None else build_openapi())


def write_openapi(path: Path) -> bool:
    """문서를 파일에 쓴다. 내용이 바뀌었으면 True."""
    return _write_if_changed(path, render_openapi())


def check_openapi(path: Path) -> bool:
    """파일이 지금 코드의 문서와 바이트 단위로 같으면 True. 파일이 없으면 False."""
    return _is_current(path, render_openapi())


def _join_split_schemas(schema: dict[str, Any]) -> dict[str, Any]:
    """입력용·출력용으로 나뉜 스키마(`X-Input`, `X-Output`)를 원래 이름 `X` 하나로 되돌린다.

    `JsonPlain`처럼 스스로를 가리키는 별칭이 요청과 응답 양쪽에 쓰이면 생성기가 내용이 같은데도
    둘로 나눈다. 계약은 `JsonPlain` 하나이고(api.md 2.1절) 프레임 모델도 그 이름을 가리킨다.
    내용이 정말로 다르면 이름 하나로 둘을 말하게 되므로 거부한다.
    """
    renames = {
        name: name.removesuffix(suffix)
        for name in schema["components"]["schemas"]
        for suffix in _SPLIT_SUFFIXES
        if name.endswith(suffix)
    }
    joined: dict[str, Any] = _rename_refs(schema, renames)
    schemas: dict[str, Any] = {}
    for name, body in joined["components"]["schemas"].items():
        _merge_schemas(schemas, {renames.get(name, name): body})
    joined["components"]["schemas"] = schemas
    return joined


def _rename_refs(node: Any, renames: Mapping[str, str]) -> Any:
    """`$ref`가 가리키는 이름만 바꾼 사본."""
    if isinstance(node, dict):
        out = {key: _rename_refs(value, renames) for key, value in node.items()}
        ref = out.get("$ref")
        if isinstance(ref, str) and ref.startswith(_REF_PREFIX):
            name = ref.removeprefix(_REF_PREFIX)
            out["$ref"] = _REF_PREFIX + renames.get(name, name)
        return out
    if isinstance(node, list):
        return [_rename_refs(item, renames) for item in node]
    return node


def _merge_schemas(target: dict[str, Any], extra: Mapping[str, Any]) -> None:
    for name, body in extra.items():
        if target.setdefault(name, body) != body:
            raise ContractError(f"같은 이름의 스키마가 서로 다르다: {name}")


def _open_self_referencing_arrays(schemas: Mapping[str, Any]) -> None:
    """배열의 원소가 자기 자신을 가리키는 스키마(`JsonPlain`)의 원소 타입을 비운다.

    생성된 타입은 `JsonPlain: … | components["schemas"]["JsonPlain"][] | …`가 되는데, TypeScript는
    인터페이스 속성의 이런 배열을 순환 참조(TS2502)로 본다. `skipLibCheck`에서는 알리지도 않고
    타입 전체를 any로 만들어 payload를 읽는 코드의 검사가 꺼진다. 원소만 `unknown`으로 두면 나머지
    합집합과 객체 쪽 재귀가 살아난다.
    """
    for name, body in schemas.items():
        itself = {"$ref": _REF_PREFIX + name}
        for option in (body, *body.get("anyOf", ())):
            if option.get("type") == "array" and option.get("items") == itself:
                option["items"] = {}


# --------------------------------------------------------------------------- 명령 카탈로그


def render_command_catalogue() -> str:
    """core의 명령 카탈로그. 화면의 확인 수준과 위험 방향이 이것과 같은지 웹 테스트가 비교한다."""
    return _render(describe_commands())


def write_command_catalogue(path: Path) -> bool:
    """카탈로그를 파일에 쓴다. 내용이 바뀌었으면 True."""
    return _write_if_changed(path, render_command_catalogue())


def check_command_catalogue(path: Path) -> bool:
    """파일이 지금 core의 카탈로그와 바이트 단위로 같으면 True. 파일이 없으면 False."""
    return _is_current(path, render_command_catalogue())


# --------------------------------------------------------------------------- 파일


def _render(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def _is_current(path: Path, text: str) -> bool:
    try:
        return path.read_bytes() == text.encode("utf-8")
    except FileNotFoundError:
        return False


def _write_if_changed(path: Path, text: str) -> bool:
    if _is_current(path, text):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return True

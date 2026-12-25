# API 상세 설계 (`docs/design/api.md`)

대상 패키지: W0-05, W2-16, W2-22, W2-23, W3-19, W3-20. 기준은 `docs/ARCHITECTURE.md`(이하 "아키텍처")의 13절·7.6절·7.7.3절과 `src/kiwoom_agent/core`(이하 core)다. 이 문서는 그 둘이 남겨 둔 것만 정한다. 어긋나면 아키텍처와 core가 이긴다.

표기: `[A-xx-nn]`은 15절의 가정(다른 문서가 제공해야 하는 것), `⟦X⟧`는 "core 모델 `X`의 모든 필드를 같은 이름·같은 타입으로"(3.1절)이다.

## 0. 읽기 안내

| 패키지 | 소유 파일 | 이 문서에서 읽을 절 | 아키텍처 | core |
|---|---|---|---|---|
| W0-05 API 계약 | `api/schemas.py`, `api/openapi.py`, 스텁(`api/app.py`, `api/routes_auth.py`, `api/routes_trading.py`, `api/routes_agent.py`, `api/routes_market.py`, `api/routes_control.py`, `api/routes_system.py`, `api/sse.py`), `web/openapi.json`, `web/src/api/schema.d.ts`, `web/src/api/fixtures/sse_contract.json`, `web/src/api/fixtures/command_catalogue.json`, `web/tools/openapi-gen/**` | 2, 3, 4, 8.2(경로 블록), 10, 12.1, 13 | 4.5, 13.1~13.4, 6.7, 6.8, 부록 A 규칙 5 | `model`, `money`, `timeutil`, `enums`, `about`, `models_*`(투영 원본), `commands`(payload 모델), `events.EventRecord`, `settings.RuntimeSettingSpec`, `ids.IDEMPOTENCY_KEY_*` |
| W2-16 읽기 모델 | `storage/repos/readmodels.py` | 2.4, 5, 12.2, 13, 15(A-ST). 함께 읽을 것: `storage.md` 2·3·5.4~5.7절, `risk.md` 7.1·7.4절 | 5.8, 9.2, 13.1-5 | `ports_repos`(머리말), `enums`(5.3절의 매개변수), `models_ops.Page`, `models_trading.Fill`·`Order`, `models_agent.DecisionRecord`·`DecisionItem`, `transitions`(`LIVE_ORDER_STATES`, `OPEN_INTENT_STATES`, `UNCLAIMED_INTENT_STATES`), `errors.ContractError`, `about.PAGE_LIMIT_*`, `timeutil.utc_text` |
| W2-22 API 핵심 | `api/app.py`, `api/server.py`, `api/deps.py`, `api/errors.py`, `api/commands.py` | 2, 3.2, 6, 10.1, 11, 12.3, 13 | 4.3, 5.4, 5.7, 7.6, 7.7.3(A1~A4), 13.1, 13.3(미들웨어·헤더), 16(F49, F51, F53~F56) | `errors`, `commands`(`parse_command_payload`, `new_command`, `command_spec`), `ports_repos`(`DatabasePort`, `Tx`, `CommandRepo`, `AuditRepo`, `HeartbeatRepo`, `KvRepo`, `KV_*`), `models_ops`(`CommandRecord`, `AuditEntry`, `Heartbeat`, `AuthSession`, `EffectiveConfig`, `AUDIT_ACTION_COMMAND_PREFIX`), `clock.WallClock`, `ids`(`IdFactory`, `is_valid_idempotency_key`), `settings.ApiSettings` |
| W2-23 API 인증·스트림 | `api/auth.py`, `api/routes_auth.py`, `api/sse.py` | 2.3, 2.5, 3.2, 3.8, 6.1, 6.6, 7, 8, 10.4, 10.5, 11, 12.4, 13 | 13.3, 13.4, 5.1(벽시계 허용 목록), 5.7, 7.7.3(A2), 16(F57, F60) | `settings`(`ApiSettings`), `models_ops`(`AuthSession`, `AuditEntry`, `Heartbeat`, `TradingStateRecord`, `AUDIT_ACTION_LOGIN`, `AUDIT_ACTION_LOGIN_LOCKOUT`, `AUDIT_ACTION_LOGOUT`), `ports_repos`(`AuditRepo`, `EventRepo`, `MarketDataRepo`, `HeartbeatRepo`, `TradingStateRepo`, `KvRepo`, `KV_META_STREAM_EPOCH`, `KV_SYSTEM_CONFIG`), `events.EventRecord`, `models_market`(`Quote`, `QuoteBatch`), `ports_services.MarketCalendarPort`, `clock`, `timeutil.trade_date_of`, `errors`(`CalendarMissing`, `StorageError`, `LedgerUnavailableError`, `DuplicateKeyError`) |
| W3-19 API 경로 A | `api/routes_trading.py`, `api/routes_agent.py` | 2, 3.1~3.4, 4.2, 4.3, 5.2, 6.1, 6.4, 8.1, 9.1~9.3, 12.5, 13 | 13.2, 13.3(`expect`), 6.8 | `ports_repos`(쓰는 저장소), `models_trading`, `models_account`, `models_agent`, `commands`, `money`(`pct_change`, `quantize_pct`), `timeutil`, `ids.snapshot_id` |
| W3-20 API 경로 B | `api/routes_market.py`, `api/routes_control.py`, `api/routes_system.py` | 2, 3.1, 3.3, 3.5~3.8, 4.4~4.6, 5.2, 6.1, 6.4, 8.1, 9.1, 9.2, 9.4~9.6, 12.6, 13 | 13.2, 13.3, 3.4, 8.3, 6.8, 6.9, 부록 B(표시용) | `transitions`(`allowed_triggers`, `plan_trading_change`, `REASON_RULES`, `TRADING_PERMISSIONS`), `settings`(`RUNTIME_SETTING_SPECS`, `normalize_runtime_value`, `is_loosening`, `setting_catalogue`, `redacted_summary`, `setting_sources`), `ports_repos`, `models_market`, `models_ops`, `commands` |

모든 패키지는 2.7절(라이브러리와 로그의 규칙)과 12절 머리의 공통 테스트 규칙을 지킨다.

## 1. 범위

| 이 문서가 정하는 것 | 정하지 않는 것 → 정하는 문서 |
|---|---|
| 76개 경로의 질의 매개변수·요청 본문·응답 모델 필드(3·4절) | 화면·조회 키·클라이언트 스트림 상태 기계 → `frontend.md` |
| 커서 형식(2.4절), 읽기 모델 SQL(5절) | 50개 테이블의 DDL, 저장소 구현, `Database`·`sqlreg` API → `storage.md` |
| 미들웨어, 오류 봉투, 명령 삽입·장폴링, `EmbeddedServer`, api 종료 A1~A3(6절) | 명령 처리기(전제·결과), AuditWatcher, heartbeat 내용, `Supervisor`, A4와 신호 처리 → `ops.md`; 조립 루트 `app/api_main.py`(W4-01) |
| 쿠키·CSRF 바이트 형식, 로그인·제한·세션(7절) | `kiwoom-agent admin hash-password`, `api openapi` CLI 배선 → W4-03(7.2·10.1절의 함수를 부른다) |
| `TraderClockView`, `EventTailer`·`StreamHub`(8절) | `MarketCalendar`·`SessionPolicy` 구현 → `marketdata.md`(W1-05) |
| OpenAPI 결정적 생성, 타입 생성 도구, `sse_contract.json`(10절) | `tests/contract/api/**`의 코드(W5-01, 내용은 10.5절이 정한다), testkit → `testing.md`; compose·healthcheck → `deploy.md` |

## 2. 공통 규약

### 2.1 와이어 타입 (C14의 적용)

| core 타입 | JSON | 비고 |
|---|---|---|
| `Krw`, `KrwNonNeg`, `Price`, `Qty`, `QtyPos`, `int` | 정수 | `*_usd_micros`도 정수 |
| `Ratio` | 문자열 | `decimal_to_text`. `*_pct`는 퍼센트 값(`"1.25"` = 1.25 %) |
| `UtcDateTime` | `YYYY-MM-DDTHH:MM:SS[.ffffff]Z` | pydantic 기본 직렬화. 요청 값이 naive면 422 |
| `date` / `HhMm` | `YYYY-MM-DD`(KST 거래일) / `HH:MM`(KST) | |
| `StrEnum` | 값 문자열 | `core/enums.py` 그대로 |
| `JsonObject`, `JsonPlain` | 그대로 | 불투명 데이터(float 없음). 요청 본문의 float는 `1.0`이라도 422다 — 소수는 문자열로 보낸다(`SettingSetIn.value`). OpenAPI에 `JsonObject`, `JsonPlain` 스키마로 나온다 |
| `tuple[X, ...]` | 배열 | |
| `t` | 정수(unix 초) | 차트 계열 응답에만 추가 |
| 모름·없음 | `null` | **필드를 생략하지 않는다** |

api가 내보내는 시각 가운데 `now`·`as_of`·`remaining_s`의 기준은 trader의 업무 시계(`TraderClock`, 8.1절)이고, 세션 만료·heartbeat 나이·명령 `created_at`은 벽시계다.

### 2.2 모델 규칙 (`api/schemas.py`)

1. 기반: `class ApiModel(Value)`(`core.model.Value` = frozen + `extra="forbid"`). 모든 와이어 모델은 `ApiModel`의 하위 클래스이고 이 파일에만 있다.
2. 접미사: 응답 `*Out`, 요청 본문 `*In`, keyset 목록 `*Page`, 전체 목록 `*List`, 스트림 `*Frame`. `*Page`와 `*List`는 둘 다 `items: tuple[T, ...]`, `next_cursor: str | None`을 갖는다(`*List`는 언제나 `null`, 경로에 `cursor`·`limit`가 없다). 제네릭 `Page[T]`를 응답 모델로 쓰지 않는다(TS 타입 이름을 고정하기 위해 모델마다 클래스를 선언한다).
3. `*Out`의 필드에는 **기본값이 없다**(전부 OpenAPI `required`, 없으면 `null`). `*In`의 선택 필드만 기본값을 갖는다.
4. 투영형 `*Out`(3.1절의 `⟦X⟧`)은 필드를 **명시적으로 다시 선언**하고(core 모델을 상속하지 않는다), 순수 함수 `of(...)` classmethod 하나로 만든다. 공용 도우미: `_project(cls, src, /, **extra)` = `cls(**{n: getattr(src, n) for n in cls.model_fields if n not in extra}, **extra)`. core의 중첩 모델은 대응하는 `*Out`으로 바꾼다.
5. 투영 표를 코드로도 둔다: `PROJECTIONS: Final[Mapping[type[ApiModel], Projection]]`, `Projection(source: type[Value], drop: frozenset[str], add: frozenset[str])`. 단위 테스트가 `set(Out.model_fields) == set(source.model_fields) - drop | add`를 모델마다 단언한다(core가 바뀌면 여기서 깨진다).
6. 이 파일에는 와이어 계약과 함께 **웨이브 0에 있어야 하는 API 내부 공용 이름**도 둔다: `ErrorCode`, `ERROR_STATUS`, `ERROR_MESSAGES_KO`, `ApiError`(2.5절), 매개변수 별칭(`CursorParam`, `LimitParam`, `IdPath`, `SymbolPath`, `SymbolQuery`, `RowIdPath`, `RowIdAliasPath`, `RowIdQuery`, `EventIdQuery`, `FromDateQuery`, `ToDateQuery`, `FromInstantQuery`, `ToInstantQuery`, `IdempotencyKeyHeader`), `COMMAND_RESPONSES`, `ERROR_RESPONSES`. W2-23이 같은 웨이브의 `api/errors.py`·`api/deps.py`를 import하지 않게 하기 위해서다(6.1절).
7. `from __future__ import annotations`를 `api/` 어디에도 쓰지 않는다(2.7절).

### 2.3 스텁과 `operation_id`

- `operation_id` = 처리 함수 이름(4절 표). `FastAPI(generate_unique_id_function=lambda route: route.name)`. 함수 이름은 앱 전체에서 유일하다(테스트로 단언).
- 스텁(W0-05)은 경로마다 **최종 시그니처**를 갖는다: 데코레이터(메서드, 경로, `response_model`, 명령이면 `responses=COMMAND_RESPONSES`), 첫 인자 `request: Request`, 경로·질의 매개변수, 본문 모델, 명령이면 `idempotency_key: IdempotencyKeyHeader = None`. 본문은 `raise NotImplementedError`. `Depends`는 쓰지 않는다(의존성은 `request.app.state`에서 꺼낸다 — OpenAPI가 구현과 무관하게 고정된다). `GET /api/stream`의 스텁은 8.2절의 시그니처 그대로이고 `raise NotImplementedError` 뒤에 닿지 않는 `yield ServerSentEvent()`를 둔다(비동기 생성기가 아니면 등록에서 `FastAPIError`가 난다. OpenAPI는 달라지지 않는다).
- 넘겨받은 패키지(W2-22·W2-23·W3-19·W3-20)는 함수 본문만 채운다. 경로, 함수 이름, 와이어에 보이는 매개변수, 응답 모델, docstring은 바꾸지 못한다(아키텍처 4.5절). docstring은 OpenAPI의 `description`이 되므로 고치면 `check_openapi`가 실패한다 — 구현 메모는 주석으로 쓴다.
- 각 `routes_*.py`와 `sse.py`는 `router = APIRouter(prefix="/api")` 하나를 내보낸다. `app.py`는 `/healthz`, `/readyz`를 직접 갖는다.

```python
# 스텁의 모양 (routes_trading.py)
@router.post("/orders/{order_id}/cancel", response_model=CommandOut, responses=COMMAND_RESPONSES)
async def cancel_order(request: Request, order_id: RowIdPath, body: CommandIn,
                       idempotency_key: IdempotencyKeyHeader = None) -> JSONResponse:
    raise NotImplementedError
```

### 2.4 목록과 커서

- 질의: `cursor: CursorParam = None`(`Annotated[str | None, Query(max_length=256, pattern=r"^[A-Za-z0-9_-]+$")]`), `limit: LimitParam = None`(`Annotated[int | None, Query(ge=1, le=PAGE_LIMIT_MAX)]`). 처리 함수는 `deps.resolve_limit(settings, limit)`으로 확정한다: `None` → `API_PAGE_LIMIT_DEFAULT`, `API_PAGE_LIMIT_MAX` 초과 → 422.
- api 계층은 커서를 **해석하지 않는다**. 받은 문자열을 같은 저장소 메서드에 같은 필터와 함께 그대로 넘긴다. 해석 실패는 저장소가 `ContractError`로 알리고 api는 422로 바꾼다.
- **커서 바이트 형식**(읽기 모델과 저장소 포트의 `page`가 함께 쓴다 [A-ST-03]. 구현은 `storage/sqlreg.py`의 `encode_cursor`·`decode_cursor` 하나뿐이다, W1-01): `base64url(JSON 배열)`에서 패딩 `=`을 뗀 ASCII 문자열. JSON 배열은 그 쪽 **마지막 행의 정렬 키**를 정렬 순서대로 담은 것으로 `json.dumps(keys, separators=(",", ":"), ensure_ascii=True)`로 만든다. 원소는 정수 또는 문자열뿐이다(예: 정수 키 하나면 `[1234]` → `WzEyMzRd`). 해석: 길이 ≤ 256, base64url 복원, JSON 배열, 원소 수와 타입이 그 질의의 키와 일치 — 하나라도 어긋나면 `ContractError`.
- 쪽 알고리즘: `WHERE key < :before ORDER BY key DESC LIMIT :limit + 1`로 읽어 `limit`개를 넘으면 `next_cursor = encode(items[limit-1]의 키)`, 아니면 `None`. 커서가 없으면 `:before = 2**63 - 1`.
- 정렬은 언제나 "최신부터"(정수 키 내림차순). 쪽 사이에 새 행이 끼어들어도 중복·누락이 없다(키가 단조 증가).

### 2.5 오류 봉투와 예외 매핑

봉투는 아키텍처 13.1-6의 것 하나다. `ErrorBody.code: ErrorCode`, `message`는 한국어 고정 문구(`ERROR_MESSAGES_KO[code]`. core 오류가 `safe_message_ko`를 주면 그것), `details: JsonObject`.

```python
class ErrorCode(StrEnum): ...          # 아래 표의 17개
ERROR_STATUS: Final[Mapping[ErrorCode, int]]
ERROR_MESSAGES_KO: Final[Mapping[ErrorCode, str]]
class ApiError(Exception):
    def __init__(self, code: ErrorCode, message: str | None = None, *,
                 details: JsonObject | None = None, headers: Mapping[str, str] | None = None) -> None
    status: int                         # ERROR_STATUS[code]
    def envelope(self, request_id: str) -> ErrorOut
```

| HTTP | `code` | 내는 곳 | `details` |
|---|---|---|---|
| 400 | `bad_request` | 본문 JSON 문법 오류, `CommandRejected(unknown_type·disabled)` | `{}` |
| 401 | `unauthenticated` | 세션 없음·만료·폐기·서명 불일치, 로그인 실패 | `{}` |
| 403 | `origin_rejected` / `csrf_failed` | `POST`의 `Origin` 누락·불일치 / `X-CSRF-Token` 누락·불일치 | `{}` |
| 404 | `not_found` | 알 수 없는 `/api/*`(메서드 불일치 포함), 없는 엔티티, `NotFound` | `{"kind", "key"}`(있을 때) |
| 409 | `idempotency_key_reuse` | 같은 키·다른 내용 | `{"command_id", "type"}` |
| 409 | `expectation_failed` | `expect.profile` 불일치 | `{"field": "profile", "expected", "current"}` |
| 413 | `payload_too_large` | 본문 65,536바이트 초과 | `{"limit_bytes": 65536}` |
| 415 | `unsupported_media_type` | 본문이 있는데 `Content-Type`이 `application/json`이 아님 | `{}` |
| 422 | `validation_error` | 매개변수·본문 검증 실패, `ContractError`, `ConfigError`(런타임 설정 값), 확인 문구 불일치, 멱등 키 형식 오류 | `{"fields": [{"loc": "body.expect.profile", "type": "missing"}]}` 또는 `{"problems": [...]}`. **입력값·pydantic `msg`·`ctx`를 싣지 않는다** |
| 428 | `idempotency_key_required` | 명령 경로에 `Idempotency-Key` 없음 | `{}` |
| 429 | `login_throttled` | 로그인 잠금 중 | `{"retry_after_s": n}` + 헤더 `Retry-After` |
| 500 | `internal_error` | 그 밖의 모든 예외, `WriteNotAllowedError`(버그) | `{}` |
| 503 | `ledger_unavailable` | `LedgerUnavailableError`, `SchemaMismatchError`, `/readyz` 실패 | `{}` + `Retry-After: 1` |
| 503 | `shutting_down` | 종료 중(A1 이후)의 새 요청 | `{}` |
| 503 | `trader_unavailable` | 위험 증가 명령인데 trader가 가용하지 않음 | `{"trader_status", "age_s"}` |
| 503 | `login_unavailable` | `DASHBOARD_PASSWORD_HASH` 미설정 | `{}` |

`loc`은 pydantic 위치를 `.`으로 이은 문자열(`body.…`, `query.…`, `path.…`, `header.…`)이다. 스트림 경로는 이 표를 쓰지 않는다(거절도 200 + `bye`, 8절).

### 2.6 명령 요청 공통

- 헤더: `Idempotency-Key`(8~128자, `core.ids.is_valid_idempotency_key`), `X-CSRF-Token`, `Origin`, `Content-Type: application/json`.
- 본문 기반: `CommandIn { expect: ExpectIn }`, `ExpectIn { profile: str, version: int | None = None }`. 버전이 필수인 세 명령의 본문은 `expect: ExpectVersionIn { profile: str, version: int }`(`ge=0`)를 쓴다. `expect.version`은 core payload의 `expect_version`으로 옮겨진다(검사는 trader 처리기).
- `confirm_profile`: `trading.resume`·`trading.reset`은 필수, `settings.set`은 느슨해지는 변경일 때 필수. api가 `settings.profile`과 비교한다(불일치 422).
- 응답: `CommandOut`을 200(대기 중 종결) 또는 202(진행 중)로. 종결 상태가 `failed`·`rejected`·`expired`여도 HTTP는 200이다(명령의 결과는 `status`·`error_code`·`error_message`로 읽는다).
- 처리 순서와 알고리즘은 6.4절이 고정한다. 경로 함수는 `submit_command(...)` 한 줄을 부른다.

### 2.7 라이브러리 규칙 (연구 색인 INDEX의 해당 줄 그대로)

FastAPI 0.168.4 / Starlette 1.11.2 / uvicorn 0.58.0:

- DO: Use the built-in `fastapi.sse.EventSourceResponse`; close the bus before asking uvicorn to exit and set `timeout_graceful_shutdown`
- DO: Run uvicorn through `EmbeddedServer` (no-op `capture_signals`), `lifespan="on"`, `log_config=None`, `proxy_headers=False`; convert `SystemExit(3)`
- DO: Install the safe 422 handler: the default body echoes the input, including a password
- DO: Protect writes with cookie + `X-CSRF-Token` + Origin check and configure the public origin explicitly
- DO: Declare return types so `Decimal` serialises as a string; give every route an `operation_id`
- DO NOT: Raise `HTTPException` inside an SSE generator, or return `JSONResponse` with a `Decimal` (500)
- DO NOT: Combine `from __future__ import annotations` with a locally defined dependency alias (silent 422)
- DO NOT: Call `hashlib.scrypt` without `maxmem=`, or compare secrets without `hmac.compare_digest` on bytes
- DO NOT: Expect `ASGITransport` to run the lifespan; `TestClient` is an `httpx2.Client` and Secure cookies need `base_url="https://testserver"`

SQLite(W2-16): DO NOT: Use SQL features newer than 3.46 without testing in the image. 프런트엔드 도구(W0-05): DO: Keep `typescript ~7.1.2` and generate API types with the isolated TypeScript 5 tool (`tools/openapi-gen/`); commit `schema.d.ts` and both lockfiles. DO NOT: Add `openapi-typescript` to the app's devDependencies (ERESOLVE against TypeScript 7).

`FastAPI(max_body_size=…)`는 쓰지 않는다 — 그 413은 사용자 미들웨어 **바깥**에서 평문으로 나간다(6.2절의 자체 가드가 대신한다).

로그는 `logging.getLogger(__name__)`으로 남긴다. 한 줄에 실리는 키는 정해져 있고(아키텍처 5.5절) 그 밖의 `extra`는 말없이 버려진다(`ops.md` 3.2절). 그래서 `extra`에는 `event`·`elapsed_ms`·`command_id`만 주고, `request_id`·상태 코드·경로처럼 목록에 없는 값은 `msg`에 적는다: `log.info("%s %s %d request_id=%s user=%s", method, path, status, request_id, user, extra={"event": "http_request", "elapsed_ms": n})`. `exc_info`를 붙이면 예외의 종류와 문구가 남고, 스택은 `LOG_LEVEL=DEBUG`일 때만 나온다.

## 3. 스키마 목록 (`api/schemas.py`, W0-05)

### 3.1 표기

- `⟦X⟧` = core 모델 `X`의 모든 필드(같은 이름, 같은 타입, 기본값 없이 필수). `−{a, b}`는 뺀 필드, `+{…}`는 더한 필드. core의 중첩 모델은 같은 표의 `*Out`으로 바꾼다(`PricePolicy → PricePolicyOut`, `RuleResult → RuleResultOut`).
- `name: str | None`은 종목명이다(`SymbolNames`, 6.1절). 모르면 `null`.
- 그대로 투영(더하고 빼는 것 없음): `PricePolicyOut⟦PricePolicy⟧`, `RuleResultOut⟦RuleResult⟧`, `RiskVerdictOut⟦RiskVerdict⟧`, `OrderActionOut⟦OrderAction⟧`, `PositionPlanOut⟦PositionPlan⟧`, `PlanEventOut⟦PositionPlanEvent⟧`, `ReconcileRunOut⟦ReconcileRun⟧`, `DecisionOut⟦DecisionRecord⟧`, `OutcomeLabelOut⟦OutcomeLabel⟧`, `LlmUsageRowOut⟦LlmUsage⟧`, `InstrumentOut⟦Instrument⟧`, `MarketDayOut⟦MarketDay⟧`, `CalendarYearOut⟦CalendarYear⟧`, `SessionInstantsOut⟦SessionInstants⟧`, `FeeRateOut⟦FeeRate⟧`, `TaxRateOut⟦TaxRate⟧`, `AuditOut⟦AuditEntry⟧`, `JobRunOut⟦JobRun⟧`, `ConformanceRunOut⟦ConformanceRun⟧`, `ConformanceFindingOut⟦ConformanceFinding⟧`, `ReportBlockOut⟦ReportBlock⟧`.
- 이 파일이 정의하는 열거형(와이어 전용): `ErrorCode`, `ControlAction`(`kill`, `pause`, `resume`, `reset`, `flatten`), `ResetReason`(`bad_last_event_id`, `epoch_changed`, `ahead_of_server`, `too_far_behind`), `ByeReason`(`shutdown`, `session_expired`, `too_many_streams`, `too_slow`), `MarkerKind`(`fill`, `decision`), `RiskLimitKey`(`daily_loss`, `drawdown`, `entries`, `entry_orders`, `positions`, `gross_exposure`), `ApprovalStatusQuery`(`pending`, `approved`, `denied`, `expired`, `canceled`, `all`).

### 3.2 공통·명령·인증

| 모델 | 정의 |
|---|---|
| `ErrorBody` / `ErrorOut` | `code: ErrorCode`, `message: str`, `request_id: str`, `details: JsonObject` / `error: ErrorBody` |
| `OkOut`, `HealthOut`, `ReadyOut` | `ok: bool` / `status: Literal["ok"]` / `status: Literal["ready"]`, `profile: str` |
| `ExpectIn` / `ExpectVersionIn` | `profile: str`(1~64자), `version: int \| None = None`(`ge=0`) / `profile: str`, `version: int`(`ge=0`) |
| `CommandIn` | `expect: ExpectIn`. 본문이 더 없는 명령은 이것을 그대로 쓴다 |
| `CommandOut` | `command_id: int`, `type: str`, `status: CommandStatus`, `result: JsonObject \| None`, `error_code: CommandErrorCode \| None`, `error_message: str \| None`, `created_at: UtcDateTime`, `finished_at: UtcDateTime \| None`. `of(rec: CommandRecord)` |
| `CommandRowOut` / `CommandPage` | `CommandOut`의 필드 + `payload: JsonObject`, `source: CommandSource`, `actor: str`, `priority: int`, `expires_at: UtcDateTime`, `claimed_at: UtcDateTime \| None` / `items: tuple[CommandRowOut, ...]` |
| `LoginIn` | `username: str`(1~64자), `password: str`(1~256자) |
| `SessionOut` | `username: str`, `csrf_token: str`, `created_at: UtcDateTime`, `expires_at: UtcDateTime`, `profile: str` |
| `MetaOut` | `profile: str`, `env: KiwoomEnv`, `trading_mode: TradingMode`, `build_id: str`(`APP_GIT_SHA`), `contract_version: str`(`core.about.CONTRACT_VERSION`) |

명령 본문(전부 `CommandIn` 하위, `expect` 포함)과 core payload의 대응:

| 본문 모델 | 추가 필드 | core payload |
|---|---|---|
| `ReasonIn` | `reason_text: str \| None = None`(≤200) | `TradingKill` / `TradingPause` |
| `ResumeIn` | `expect: ExpectVersionIn`, `confirm_profile: str` | `TradingResume(expect_version=expect.version)` |
| `ResetIn` | `expect: ExpectVersionIn`, `confirm_profile: str`, `ack_reasons: tuple[StateReason, ...]` | `TradingReset(expect_version, ack_reasons)` |
| `FlattenIn` | `scope: FlattenScope`, `symbol: str \| None = None` | `TradingFlatten` |
| `ManualExitIn` | `qty: int \| None = None`(`gt=0`), `urgency: ExitUrgency = ExitUrgency.NORMAL` | `OrderManualExit(symbol=경로)` |
| `CancelAllIn` | `scope: CancelScope` | `OrderCancelAll` |
| `ResolveOrderIn` | `action: ResolveAction`, `broker_order_no: str \| None = None` | `OrderResolveUnknown(order_id=경로)` |
| `ApprovalDecisionIn` | `verdict: ApprovalVerdict`, `note: str \| None = None`(≤200) | `ApprovalDecide(approval_id=경로)` |
| `SettingSetIn` | `expect: ExpectVersionIn`, `value: JsonPlain`, `confirm_profile: str \| None = None` | `SettingsSet(key=경로, value=정규화 값, expect_version)` |
| `CalendarDayIn` | `is_open: bool`, `kind: DayKind`, `open_time: HhMm \| None = None`, `close_time: HhMm \| None = None`, `note: str \| None = None` | `CalendarSetDay(date=경로)` |
| `BlockIn` / `UnblockIn` | `symbol: str`, `scope: BlockScope = BlockScope.ALL`, `note: str \| None = None` / `scope`, `note` | `SymbolBlockCmd` / `SymbolUnblockCmd(symbol=경로)` |
| `ReconcileRunIn` | `scope: ReconcileScope = ReconcileScope.FULL` | `ReconcileRunCmd` |
| `ResolveDiffIn` | `action: DiffResolveAction`, `note: str \| None = None` | `ReconcileResolveDiff(diff_id=경로)` |
| `ExportIn` | `date_from: date`, `date_to: date` | `ReportExport` |
| `CommandIn` 그대로 | — | `OrderCancel(order_id=경로)`, `AgentRunNow`, `SchedulerRunJob(job_id=경로)`, `BackupRun`, `NotifyTest` |

### 3.3 개요·계좌·의도·주문·체결 (W3-19가 채운다)

| 모델 | 정의 |
|---|---|
| `EquityPointOut` / `EquityPointList` | `⟦EquityPoint⟧ + {t: int}` / `items` |
| `DailySummaryOut` / `DailySummaryList` | `⟦DailySummary⟧ + {return_pct: Ratio \| None}` / `items` |
| `AccountBriefOut` | `⟦AccountSnapshot⟧ − {holdings} + {n_holdings: int}`. 브로커가 알려 준 보유 목록은 어느 경로도 내보내지 않는다(종목별 수량은 원장의 `PositionOut`) |
| `TradingBriefOut` | `state: TradingState`, `reasons: tuple[StateReason, ...]`, `version: int`, `changed_at: UtcDateTime` |
| `DayCountersOut` | 5.2절 `DayCounters`의 11개 필드(전부 `int`). 뜻은 5.3절 |
| `OverviewOut` | `as_of: UtcDateTime`, `trade_date: date`, `phase: SessionPhase \| None`, `trading: TradingBriefOut \| None`, `trader: TickTraderOut`, `equity: EquityPointOut \| None`, `day_start_equity_krw: int \| None`, `day_pnl_krw: int \| None`, `day_pnl_pct: Ratio \| None`, `account: AccountBriefOut \| None`, `counts: DayCountersOut`, `last_run: RunOut \| None`, `last_reconcile: ReconcileRunOut \| None`, `llm_spend_usd_micros: int` |
| `SymbolBlockOut` | `⟦SymbolBlock⟧ + {name, active: bool}` |
| `PositionOut` / `PositionList` | `⟦Position⟧ + {name, last_price: int \| None, last_price_at: UtcDateTime \| None, quote_stale: bool \| None, eval_krw: int \| None, unrealized_pnl_krw: int \| None, unrealized_pnl_pct: Ratio \| None, plan: PositionPlanOut \| None, blocks: tuple[SymbolBlockOut, ...], live_order_id: int \| None}` / `items` |
| `PositionDetailOut` | `position: PositionOut`, `instrument: InstrumentOut \| None`, `plan_events: tuple[PlanEventOut, ...]`, `live_orders: tuple[OrderOut, ...]`, `recent_intents: tuple[IntentOut, ...]` |
| `IntentOut` / `IntentPage` | `⟦OrderIntent⟧ + {name, n_orders: int, filled_qty: int, filled_amount_krw: int, last_order_id: int \| None, last_order_state: OrderState \| None, needs_operator: bool}` / `items` |
| `IntentDetailOut` | `intent: IntentOut`, `verdicts: tuple[RiskVerdictOut, ...]`, `approval: ApprovalOut \| None`, `orders: tuple[OrderOut, ...]`, `decision_item: DecisionItemOut \| None` |
| `OrderOut` / `OrderPage` | `⟦Order⟧ + {name, remaining_qty: int, avg_fill_price: Ratio \| None, cancelable: bool, resolvable: bool}` / `items` |
| `FillOut` / `FillPage` | `⟦Fill⟧ + {symbol: str, side: Side, intent_id: str, purpose: IntentPurpose, name}` / `items` |
| `BrokerCallOut` / `BrokerCallPage` | `⟦BrokerCallLog⟧`(목록에서는 `request_json`·`response_text`가 `null`, `?bodies=true`일 때만 채운다) / `items` |
| `OrderDetailOut` | `order: OrderOut`, `chain: tuple[OrderOut, ...]`, `actions: tuple[OrderActionOut, ...]`, `fills: tuple[FillOut, ...]`, `broker_calls: tuple[BrokerCallOut, ...]`(본문 포함) |

### 3.4 에이전트·승인 (W3-19)

| 모델 | 정의 |
|---|---|
| `RunOut` / `RunPage` | `⟦AgentRun⟧ + {decision_status: DecisionRecordStatus \| None, fallback_reason: DecisionStatus \| None, market_view: MarketView \| None, summary_ko: str \| None, n_items: int, n_entry_items: int, n_intents: int}`(5.2절 `DecisionBrief`) / `items` |
| `DecisionItemOut` | `⟦DecisionItem⟧ + {outcomes: tuple[OutcomeLabelOut, ...]}` |
| `LlmCallBriefOut` / `LlmCallOut` | `⟦ModelCall⟧ − {user_text, response_text}` / `⟦ModelCall⟧ + {prompt_sha256: str \| None, prompt_text: str \| None}` |
| `RunDetailOut` | `run: RunOut`, `decision: DecisionOut \| None`, `items: tuple[DecisionItemOut, ...]`, `intents: tuple[IntentOut, ...]`, `llm_calls: tuple[LlmCallBriefOut, ...]`, `approvals_pending: int` |
| `SnapshotOut` | `⟦ContextSnapshot⟧`. 단 `context: JsonObject`(= `CycleContext.model_dump(mode="json")`. 표시용 불투명 데이터이며 모양은 core `CycleContext`가 정한다) |
| `LlmUsageOut` | `trade_date: date`, `spend_today_usd_micros: int`, `daily_budget_usd: str \| None`, `breaker: JsonPlain`, `items: tuple[LlmUsageRowOut, ...]` |
| `IntentBriefOut` | `intent_id`, `symbol`, `name`, `side: Side`, `purpose: IntentPurpose`, `state: IntentState`, `qty: int`, `requested_qty: int \| None`, `ref_price: int \| None`, `limit_price: int \| None`, `price_style: PriceStyle`, `stop_loss_pct: Ratio \| None`, `take_profit_pct: Ratio \| None`, `rationale_ko: str`, `run_id: str \| None` |
| `ApprovalOut` / `ApprovalPage` | `⟦ApprovalRequest⟧ − {nonce} + {remaining_s: int \| None, intent: IntentBriefOut \| None}` / `items` |
| `NotificationOut` / `NotificationPage` | `⟦Notification⟧ − {chat_id, reply_markup}` / `items` |
| `ApprovalDetailOut` | `approval: ApprovalOut`, `intent: IntentOut \| None`, `verdicts: tuple[RiskVerdictOut, ...]`, `notifications: tuple[NotificationOut, ...]` |

### 3.5 시장 (W3-20)

| 모델 | 정의 |
|---|---|
| `MarketSessionOut` | `now: UtcDateTime`, `clock_kind: ClockKind`, `clock_speed: Ratio \| None`, `trade_date: date`, `phase: SessionPhase \| None`, `day: MarketDayOut \| None`, `session: SessionInstantsOut \| None`, `next_open_day: date \| None`, `prev_open_day: date \| None`, `coverage_days_left: int \| None`, `open_confirmed: JsonPlain` |
| `CalendarOut` | `year: int`, `status: CalendarYearOut \| None`, `years: tuple[CalendarYearOut, ...]`, `items: tuple[MarketDayOut, ...]` |
| `QuoteOut` / `QuoteList` | `symbol`, `name`, `last: int`, `prev_close: int \| None`, `change_pct: Ratio \| None`, `bid1: int \| None`, `ask1: int \| None`, `volume: int \| None`, `turnover_krw: int \| None`, `at: UtcDateTime`, `received_at: UtcDateTime`, `source: QuoteSource`, `stale: bool` / `items` |
| `WatchlistRowOut` / `WatchlistOut` | `⟦WatchlistEntry⟧ + {name, quote: QuoteOut \| None}` / `trade_date: date \| None`, `items` |
| `InstrumentDetailOut` | `instrument: InstrumentOut`, `quote: QuoteOut \| None`, `blocks: tuple[SymbolBlockOut, ...]`, `in_watchlist: bool`, `position_qty: int` |
| `CandleOut` / `CandleList` | `t: int`, `start_at: UtcDateTime`, `open: int`, `high: int`, `low: int`, `close: int`, `volume: int`, `turnover_krw: int \| None`, `complete: bool` / `symbol: str`, `interval: BarInterval`, `items` |
| `MarkerOut` / `MarkerList` | `t: int`, `at: UtcDateTime`, `kind: MarkerKind`, `ref_id: str`, `side: Side \| None`, `qty: int \| None`, `price: int \| None`, `action: DecisionAction \| None`, `result: ItemResult \| None`, `order_id: int \| None`, `run_id: str \| None`, `text_ko: str \| None` / `symbol: str`, `items` |

`QuoteOut.last` = `Quote.price`. `bid1`·`ask1`은 core `Quote`에 필드가 없어 계약 1.x에서 **항상 `null`**이다(아키텍처 13.4절, 14절의 한계 1). 화면은 두 값이 `null`인 경우를 정상으로 그린다.

### 3.6 제어·리스크·설정 (W3-20)

| 모델 | 정의 |
|---|---|
| `StateReasonOut` | `reason: StateReason`, `state: TradingState`, `blocks_exits: bool`, `blocks_cancel: bool`, `auto_release: str \| None`(`REASON_RULES[reason]`) |
| `ControlStateOut` | `profile: str`, `state: TradingState \| None`, `reasons: tuple[StateReasonOut, ...]`, `prev_state: TradingState \| None`, `version: int`(행이 없으면 0), `changed_at: UtcDateTime \| None`, `changed_by: str \| None`, `allowed_actions: tuple[ControlAction, ...]`, `permits_entries: bool`, `permits_exits: bool`, `permits_cancel: bool`, `trader: TickTraderOut` |
| `RiskLimitOut` | `key: RiskLimitKey`, `label_ko: str`, `setting: str`, `unit: str`, `used: str \| None`, `limit: str \| None`, `breached: bool \| None` |
| `RiskStatusOut` | `as_of: UtcDateTime`, `trade_date: date`, `equity_krw: int \| None`, `day_start_equity_krw: int \| None`, `peak_equity_krw: int \| None`, `day_pnl_krw: int \| None`, `day_pnl_pct: Ratio \| None`, `drawdown_pct: Ratio \| None`, `exposure_krw: int \| None`, `exposure_pct: Ratio \| None`, `limits: tuple[RiskLimitOut, ...]`, `counts: DayCountersOut`, `canary: JsonPlain` |
| `BlockList` | `items: tuple[SymbolBlockOut, ...]` |
| `RuntimeSettingOut` | `key: str`, `kind: str`, `label_ko: str`, `unit: str \| None`, `looser_is: str`, `minimum: str \| None`, `min_exclusive: bool`, `maximum: str \| None`, `choices: tuple[str, ...]`, `nullable: bool`(이상 `RuntimeSettingSpec`), `value: JsonPlain`, `source: SettingSource \| None`, `version: int`(행이 없으면 0), `updated_at: UtcDateTime \| None`, `updated_by: str \| None` |
| `RuntimeSettingsOut` | `config_written_at: UtcDateTime \| None`, `items: tuple[RuntimeSettingOut, ...]`(키 11개, `RUNTIME_SETTING_SPECS` 순서) |

### 3.7 활동·리포트·시스템 (W3-20)

| 모델 | 정의 |
|---|---|
| `EventOut` / `EventPage` | `⟦EventRecord⟧ − {v}` / `items`, `next_cursor`, `last_id: int` |
| `AuditPage` | `items: tuple[AuditOut, ...]` |
| `ReportBriefOut` / `ReportList` | `trade_date: date`, `summary: DailySummaryOut \| None` / `items` |
| `ArtifactOut` / `ArtifactList` | `⟦Artifact⟧ + {downloadable: bool}` / `items` |
| `DailyReportOut` | `⟦DailyReport⟧ + {summary: DailySummaryOut \| None, artifacts: tuple[ArtifactOut, ...]}` |
| `HeartbeatOut` | `⟦Heartbeat⟧ + {age_s: int, stale: bool}` |
| `ClockOut` / `StreamStatsOut` | `now: UtcDateTime`, `kind: ClockKind`, `speed: Ratio \| None` / `stream_epoch: str`, `last_event_id: int`, `connections: int`, `max_connections: int`, `published: int`, `dropped_lossy: int`, `closed_too_slow: int` |
| `SystemStatusOut` | `as_of: UtcDateTime`(벽시계), `profile`, `env: KiwoomEnv`, `trading_mode: TradingMode`, `build_id: str`, `trader: TickTraderOut`, `clock: ClockOut`, `heartbeats: tuple[HeartbeatOut, ...]`, `stream: StreamStatsOut`, `account_masked: str \| None`, `broker_limits: JsonPlain`, `llm_breaker: JsonPlain`, `canary: JsonPlain`, `open_confirmed: JsonPlain` |
| `ConfigItemOut` | `name`, `section`, `section_title_ko`, `description_ko`, `type_text`, `default_text`(이상 `SettingInfo`), `value: JsonPlain`, `source: SettingSource \| None`, `secret: bool`, `runtime: bool` |
| `SystemConfigOut` | `api: tuple[ConfigItemOut, ...]`, `trader: tuple[ConfigItemOut, ...]`, `trader_written_at: UtcDateTime \| None`, `trader_instance_id: str \| None` |
| `JobOut` / `JobsOut` | `job_id: JobId`, `due: UtcDateTime \| None`, `run_key: str \| None`, `manual_allowed: bool`, `run: JobRunOut \| None` / `trade_date: date`, `plan_published: bool`, `items` |
| `JobRunList`, `ReconcileRunPage` | `items: tuple[JobRunOut, ...]` / `items: tuple[ReconcileRunOut, ...]` |
| `ReconcileDiffOut` / `ReconcileDiffPage` | `⟦ReconcileDiff⟧ + {name}` / `items` |
| `WireSwitchOut` | `name: str`, `description_ko: str`, `type_text: str`, `value: JsonPlain`, `source: SettingSource \| None`, `suggested_value: str \| None` |
| `ConformanceOut` | `env: KiwoomEnv`, `run: ConformanceRunOut \| None`, `findings: tuple[ConformanceFindingOut, ...]` |
| `WireAssumptionsOut` | `env: KiwoomEnv`, `switches: tuple[WireSwitchOut, ...]`, `conformance: ConformanceOut` |
| `FeeScheduleOut` / `BackupList` | `env: KiwoomEnv`, `fees: tuple[FeeRateOut, ...]`, `taxes: tuple[TaxRateOut, ...]` / `items: tuple[ArtifactOut, ...]` |

### 3.8 스트림 프레임 (아키텍처 13.4절의 필드 그대로)

| 모델 | SSE `event:` | 필드 |
|---|---|---|
| `EventOut` | (없음) | 3.7절. `id:` 줄은 `<stream_epoch>-<events.id>` |
| `HelloFrame` | `hello` | `stream_epoch: str`, `last_event_id: int`, `build_id: str`, `contract_version: str`, `profile: str`, `env: KiwoomEnv`, `trading_mode: TradingMode`, `replay_count: int` |
| `TickFrame` | `tick` | `now: UtcDateTime`, `clock_kind: ClockKind`, `clock_speed: Ratio \| None`, `trade_date: date`, `phase: SessionPhase \| None`, `last_event_id: int`, `trader: TickTraderOut`, `trading_state: TickTradingStateOut \| None` |
| `TickTraderOut` | — | `status: ComponentStatus`, `age_s: int \| None`, `detail: str \| None` |
| `TickTradingStateOut` | — | `state: TradingState`, `version: int` |
| `QuoteItem` / `QuoteFrame` | `quote` | `symbol`, `last: int`, `change_pct: Ratio \| None`, `bid1: int \| None`, `ask1: int \| None`, `volume: int \| None`, `at: UtcDateTime`, `stale: bool` / `quotes: tuple[QuoteItem, ...]` |
| `ResetFrame` | `reset` | `reason: ResetReason`, `stream_epoch: str`, `last_event_id: int` |
| `ByeFrame` | `bye` | `reason: ByeReason` |

`STREAM_FRAME_MODELS: Final = (EventOut, HelloFrame, TickFrame, QuoteFrame, ResetFrame, ByeFrame)`를 내보낸다(10.1절의 OpenAPI 병합과 10.4절의 픽스처 검증이 쓴다). `phase`가 `null`인 것은 그 연도의 캘린더가 없을 때뿐이다. `trader.detail`의 값: `"sim_finished"`, `"no_heartbeat"`, `"stale"`, `null`(8.1절).

## 4. 경로 표 (스텁의 계약)

읽는 법: 질의의 `[]`는 반복 매개변수(`states=A&states=B`), `P`는 `cursor`+`limit`(2.4절), 본문은 3.2절의 모델, "출처"의 `rm.`은 읽기 모델(5절), 그 밖은 `ApiDeps`의 저장소 포트(6.1절)다. 응답이 `CommandOut`인 행은 명령 경로다(2.6절). 경로 매개변수: `{symbol}`은 `SymbolPath`(`^[0-9A-Z]{6}$`), 문자열 id는 `IdPath`(1~200자), 정수 id는 `RowIdPath`(1~2^53−1, JavaScript가 정확히 다루는 범위). 아키텍처가 `{id}`로 적은 경로는 템플릿을 그대로 두고 인자 이름만 `Path(alias="id")`로 바꾼다(`RowIdAliasPath`). 날짜·시각 범위의 질의 이름은 `from`·`to`(`Query(alias=…)`)이고 2000~2100년 밖이면 422다.

### 4.1 상태·인증·스트림 (`app.py`, `routes_auth.py`, `sse.py`)

| 경로 | `operation_id` | 질의·본문 | 응답 | 출처·규칙 |
|---|---|---|---|---|
| `GET /healthz` | `healthz` | — | `HealthOut` | 원장을 읽지 않는다. 종료 중에도 200 |
| `GET /readyz` | `readyz` | — | `ReadyOut` | `kv.get(*KV_META_PROFILE)`를 읽어 `settings.profile`과 같으면 200. 아니면 503 `ledger_unavailable`. 종료 중이면 503 `shutting_down` |
| `POST /api/auth/login` | `login` | `LoginIn` | `SessionOut` + `Set-Cookie` | 7.4절 |
| `POST /api/auth/logout` | `logout` | — | `OkOut` + 쿠키 삭제 | 7.5절 |
| `GET /api/auth/session` | `get_session` | — | `SessionOut` | 7.5절 |
| `GET /api/meta` | `get_meta` | — | `MetaOut` | 설정과 상수만. 원장을 읽지 않는다 |
| `GET /api/stream` | `stream` | `last_event_id: str \| None`(≤64자) | `text/event-stream` | 8절. 헤더 `Last-Event-ID`는 매개변수로 선언하지 않고 `request.headers`에서 읽는다 |

### 4.2 개요·계좌·의도·주문·체결 (`routes_trading.py`)

| 경로 | `operation_id` | 질의·본문 | 응답 | 출처·규칙 |
|---|---|---|---|---|
| `GET /api/overview` | `get_overview` | — | `OverviewOut` | 9.2절 |
| `GET /api/equity` | `get_equity` | `from: date \| None`, `to: date \| None` | `EquityPointList` | 기본은 둘 다 현재 거래일. 범위 ≤ 31일(아니면 422). `account.equity_points(kst_instant(from, 00:00), kst_instant(to + 1일, 00:00))`. 점이 `EQUITY_MAX_POINTS`(2,000)를 넘으면 `k = ceil(n / 2000)`번째마다 하나와 마지막 점만 남긴다 |
| `GET /api/performance/daily` | `list_daily_performance` | `from`, `to`: `date \| None` | `DailySummaryList` | 기본 `to` = 현재 거래일, `from` = `to` − 90일. 범위 ≤ 400일. `account.daily_summaries`. `return_pct = pct_change(end, start)`(`start_equity_krw > 0`일 때) |
| `GET /api/positions` | `list_positions` | `include_closed: bool = False` | `PositionList` | 9.2절 |
| `GET /api/positions/{symbol}` | `get_position` | — | `PositionDetailOut` | `positions.get`이 없으면 404. `position`의 파생 필드는 9.2절 `list_positions`의 식이고 재료는 그 종목의 `marketdata.latest_quotes((symbol,))`, `positions.plan(position_id)`(닫힌 계획도 그대로), `account.active_blocks(symbol)`, `orders.live(symbol)`(`live_orders`도 이것이다)이다. `instrument = reference.instrument(symbol)`(없으면 `null`), `positions.plan_events(position_id)`, `recent_intents` = `intents.page(IntentFilter(symbol=…), None, 20)` + `rm.intent_order_aggs(ids)` |
| `POST /api/positions/{symbol}/exit` | `exit_position` | `ManualExitIn` | `CommandOut` | `order.manual_exit` |
| `GET /api/intents` | `list_intents` | `states[]: IntentState`, `purposes[]: IntentPurpose`, `sources[]: IntentSource`, `symbol`, `run_id`, `trade_date: date`, `P` | `IntentPage` | `intents.page(IntentFilter(…))` + `rm.intent_order_aggs(ids)` |
| `GET /api/intents/{intent_id}` | `get_intent` | — | `IntentDetailOut` | `intents.get`(없으면 404) + `rm.intent_order_aggs([intent_id])`, `intents.verdicts`, `approvals.get_by_intent`(있으면 + `rm.intent_briefs([intent_id])`. `remaining_s`는 9.3절), `orders.by_intent`, `runs.item(decision_item_id)`(`decision_item_id`가 있을 때. + `runs.outcomes(item_id)`) |
| `GET /api/orders` | `list_orders` | `states[]: OrderState`, `live: bool = False`, `purposes[]`, `symbol`, `side: Side`, `intent_id`, `trade_date`, `needs_operator: bool \| None`, `P` | `OrderPage` | `live=true`면 `states = LIVE_ORDER_STATES`(둘 다 주면 422). `orders.page(OrderFilter(…))` |
| `GET /api/orders/{order_id}` | `get_order` | — | `OrderDetailOut` | `orders.get`(없으면 404), `by_intent`, `actions`, `fills`, `brokerlog.calls_for_order` |
| `GET /api/fills` | `list_fills` | `symbol`, `side`, `trade_date`, `order_id: int`, `intent_id`, `P` | `FillPage` | `rm.fills_page` |
| `POST /api/orders/{order_id}/cancel` | `cancel_order` | `CommandIn` | `CommandOut` | `order.cancel` |
| `POST /api/orders/cancel-all` | `cancel_all_orders` | `CancelAllIn` | `CommandOut` | `order.cancel_all` |
| `POST /api/orders/{order_id}/resolve` | `resolve_order` | `ResolveOrderIn` | `CommandOut` | `order.resolve_unknown` |

`OrderOut`의 파생 필드: `remaining_qty = max(0, qty − filled_qty − canceled_qty)`, `avg_fill_price = avg_price(filled_amount_krw, filled_qty)`(`filled_qty > 0`일 때), `cancelable = state in CANCELABLE_ORDER_STATES`, `resolvable = state is OrderState.UNKNOWN`.

### 4.3 에이전트·승인 (`routes_agent.py`)

| 경로 | `operation_id` | 질의·본문 | 응답 | 출처·규칙 |
|---|---|---|---|---|
| `GET /api/runs` | `list_runs` | `trade_date`, `kind: RunKind`, `statuses[]: RunStatus`, `P` | `RunPage` | `runs.page(RunFilter(…))` + `rm.decision_briefs(run_ids)` |
| `GET /api/runs/{run_id}` | `get_run` | — | `RunDetailOut` | `runs.get`(없으면 404) + `rm.decision_briefs([run_id])`, `runs.decision`, 항목별 `runs.outcomes`, `intents.by_run` + `rm.intent_order_aggs(ids)`, `llm_calls.calls`, `approvals.count_pending` |
| `GET /api/runs/{run_id}/snapshot` | `get_run_snapshot` | — | `SnapshotOut` | `runs.snapshot(run.snapshot_id or snapshot_id(run_id))`. 없으면 404 |
| `GET /api/llm-calls/{id}` | `get_llm_call` | — | `LlmCallOut` | `llm_calls.get`(없으면 404) + `llm_calls.prompt_version(call.prompt_version)` |
| `GET /api/llm/usage` | `get_llm_usage` | `from`, `to`: `date \| None` | `LlmUsageOut` | 기본 `to` = 현재 거래일, `from` = `to` − 30일. 범위 ≤ 400일. `llm_calls.usage`, `spend_usd_micros(현재 거래일)`, `daily_budget_usd` = 9.1절 `config_text("LLM_DAILY_BUDGET_USD")`, `breaker = kv.get(*KV_LLM_BREAKER)` |
| `POST /api/agent/run-now` | `run_agent_now` | `CommandIn` | `CommandOut` | `agent.run_now` |
| `GET /api/approvals` | `list_approvals` | `status: ApprovalStatusQuery = pending`, `P` | `ApprovalPage` | `approvals.page(None if all else (ApprovalStatus(status),))` + `rm.intent_briefs(intent_ids)`. `remaining_s`는 9.3절 |
| `GET /api/approvals/{approval_id}` | `get_approval` | — | `ApprovalDetailOut` | `approvals.get`(없으면 404) + `rm.intent_briefs([intent_id])`(`remaining_s`는 9.3절), `intents.get(intent_id)` + `rm.intent_order_aggs([intent_id])`, `intents.verdicts`, `notifications.by_approval`. `intent_id`는 승인 행의 것이다 |
| `POST /api/approvals/{approval_id}/decision` | `decide_approval` | `ApprovalDecisionIn` | `CommandOut` | `approval.decide`. api는 승인 행을 고치지 않는다(판정은 trader의 CAS) |

### 4.4 시장 (`routes_market.py`)

| 경로 | `operation_id` | 질의·본문 | 응답 | 출처·규칙 |
|---|---|---|---|---|
| `GET /api/market/session` | `get_market_session` | — | `MarketSessionOut` | 9.4절 |
| `GET /api/market/calendar` | `get_market_calendar` | `year: int \| None`(2000~2100) | `CalendarOut` | 기본은 현재 거래일의 연도. `reference.market_days(year)`, `reference.calendar_years()` |
| `POST /api/market/calendar/{date}` | `set_market_day` | `CalendarDayIn` | `CommandOut` | `calendar.set_day`. `{date}`는 `date` 타입 |
| `GET /api/market/watchlist` | `get_watchlist` | — | `WatchlistOut` | `reference.watchlist()` + `marketdata.latest_quotes(symbols)`. `trade_date`는 첫 행의 값 |
| `GET /api/market/quotes` | `list_quotes` | `symbols: str \| None`(쉼표로 구분, 최대 100개) | `QuoteList` | 형식이 틀린 종목이 있으면 422. 생략하면 저장된 전부. `stale`은 `quote_is_stale`(8.1절) |
| `GET /api/market/instruments/{symbol}` | `get_instrument` | — | `InstrumentDetailOut` | `reference.instrument`(없으면 404), 시세 1건, `account.active_blocks(symbol)`, 워치리스트 포함 여부, `positions.get(symbol)`의 `qty` |
| `GET /api/market/candles/{symbol}` | `list_candles` | `interval: BarInterval`(필수), `from`, `to`: `UtcDateTime \| None`, `limit: int = 300`(1~1000) | `CandleList` | `from`·`to`가 둘 다 없으면 `marketdata.bars(symbol, interval, limit)`. 하나라도 있으면 `bars_between(symbol, interval, from or 최소 시각, to or now, limit)`. 오래된 것부터. `t = int(start_at.timestamp())` |
| `GET /api/market/markers/{symbol}` | `list_markers` | `from`, `to`: `UtcDateTime \| None`, `limit: int = 500`(1~2000) | `MarkerList` | 기본 `to` = now, `from` = `to` − 5일. `rm.fill_markers` + `rm.decision_markers`를 `at` 오름차순으로 합친다 |

### 4.5 제어·리스크·설정 (`routes_control.py`)

| 경로 | `operation_id` | 질의·본문 | 응답 | 출처·규칙 |
|---|---|---|---|---|
| `GET /api/control/state` | `get_control_state` | — | `ControlStateOut` | 9.5절 |
| `POST /api/control/kill` · `pause` | `kill_trading` · `pause_trading` | `ReasonIn` | `CommandOut` | `trading.kill` · `trading.pause` |
| `POST /api/control/resume` | `resume_trading` | `ResumeIn` | `CommandOut` | `trading.resume`. `confirm_profile` 검사 |
| `POST /api/control/reset` | `reset_trading` | `ResetIn` | `CommandOut` | `trading.reset`. `confirm_profile` 검사 |
| `POST /api/control/flatten` | `flatten_positions` | `FlattenIn` | `CommandOut` | `trading.flatten` |
| `GET /api/risk/status` | `get_risk_status` | — | `RiskStatusOut` | 9.5절 |
| `GET /api/risk/blocks` | `list_blocks` | `symbol: str \| None` | `BlockList` | `account.active_blocks(symbol)`. `active = block.active(now)` |
| `POST /api/risk/blocks` | `block_symbol` | `BlockIn` | `CommandOut` | `symbol.block` |
| `POST /api/risk/blocks/{symbol}/clear` | `unblock_symbol` | `UnblockIn` | `CommandOut` | `symbol.unblock` |
| `GET /api/settings/runtime` | `get_runtime_settings` | — | `RuntimeSettingsOut` | 9.5절 |
| `POST /api/settings/runtime/{key}` | `set_runtime_setting` | `SettingSetIn` | `CommandOut` | `settings.set`. 9.5절 |

### 4.6 활동·리포트·시스템 (`routes_system.py`)

| 경로 | `operation_id` | 질의·본문 | 응답 | 출처·규칙 |
|---|---|---|---|---|
| `GET /api/events` | `list_events` | `after_id: int \| None`(`ge=0`), `types[]: str`, `topics[]: str`, `severity: Severity \| None`(최소 심각도), `symbol`, `subject`, `correlation`, `trade_date`, `P` | `EventPage` | 9.6절(두 가지 방식) |
| `GET /api/audit` | `list_audit` | `actor`, `action_prefix`, `outcome: AuditOutcome`, `P` | `AuditPage` | `audit.page(AuditFilter(…))` |
| `GET /api/commands` | `list_commands` | `statuses[]: CommandStatus`, `types[]: str`, `source: CommandSource`, `P` | `CommandPage` | `commands.page(CommandFilter(…))` |
| `GET /api/commands/{id}` | `get_command` | `wait_ms: int = 0`(0~10000) | `CommandOut` | 없으면 404. `wait_command(…)`(6.4절). 언제나 200 |
| `GET /api/notifications` | `list_notifications` | `statuses[]: NotificationStatus`, `kind`, `approval_id`, `P` | `NotificationPage` | `notifications.page(NotificationFilter(…))` |
| `GET /api/reports` | `list_reports` | — | `ReportList` | `reports.dates()` + `account.daily_summaries(min, max)` |
| `GET /api/reports/{trade_date}` | `get_report` | — | `DailyReportOut` | `reports.get`(없으면 404), `account.daily_summary`, `ops.artifacts(ArtifactFilter(trade_date=…))` |
| `GET /api/artifacts` | `list_artifacts` | `kinds[]: ArtifactKind`, `trade_date` | `ArtifactList` | `ops.artifacts(ArtifactFilter(…))` |
| `GET /api/artifacts/{id}/download` | `download_artifact` | — | 파일(JSON 아님) | 9.6절 |
| `POST /api/reports/export` | `export_reports` | `ExportIn` | `CommandOut` | `report.export` |
| `GET /api/system/status` | `get_system_status` | — | `SystemStatusOut` | 9.6절 |
| `GET /api/system/config` | `get_system_config` | — | `SystemConfigOut` | 9.6절 |
| `GET /api/system/jobs` | `list_jobs` | — | `JobsOut` | 9.6절 |
| `GET /api/system/job-runs` | `list_job_runs` | `trade_date: date \| None`, `job_id: JobId \| None` | `JobRunList` | `ops.job_runs`(기본은 현재 거래일) |
| `POST /api/system/jobs/{job_id}/run` | `run_job` | `CommandIn` | `CommandOut` | `scheduler.run_job`. `{job_id}`는 `JobId` |
| `GET /api/system/reconcile/runs` | `list_reconcile_runs` | `scope: ReconcileScope \| None`, `P` | `ReconcileRunPage` | `account.reconcile_page` |
| `GET /api/system/reconcile/diffs` | `list_reconcile_diffs` | `open_only: bool = False`, `reconcile_id: int \| None`, `P` | `ReconcileDiffPage` | `account.diff_page` |
| `POST /api/system/reconcile/run` | `run_reconcile` | `ReconcileRunIn` | `CommandOut` | `reconcile.run` |
| `POST /api/system/reconcile/diffs/{diff_id}/resolve` | `resolve_reconcile_diff` | `ResolveDiffIn` | `CommandOut` | `reconcile.resolve_diff` |
| `GET /api/system/broker-calls` | `list_broker_calls` | `api_id: str \| None`, `order_id: int \| None`, `errors_only: bool = False`, `bodies: bool = False`, `P` | `BrokerCallPage` | `brokerlog.page(BrokerLogFilter(…))` |
| `GET /api/system/wire-assumptions` | `get_wire_assumptions` | — | `WireAssumptionsOut` | 9.6절 |
| `GET /api/system/conformance` | `get_conformance` | — | `ConformanceOut` | `brokerlog.latest_conformance(settings.kiwoom_env)` + `conformance_findings(run.id)` |
| `GET /api/system/fee-schedule` | `get_fee_schedule` | — | `FeeScheduleOut` | `reference.fee_rows(env)`, `reference.tax_rows(env)` |
| `GET /api/system/backups` | `list_backups` | — | `BackupList` | `ops.artifacts(ArtifactFilter(kinds=(BACKUP_LEDGER, BACKUP_CHECKPOINTS)))`. 백업은 내려받을 수 없다(`downloadable = false`) |
| `POST /api/system/backups/run` | `run_backup` | `CommandIn` | `CommandOut` | `backup.run` |
| `POST /api/system/notify-test` | `send_notify_test` | `CommandIn` | `CommandOut` | `notify.test` |

합계 76개 경로(4.1절 7, 4.2절 14, 4.3절 9, 4.4절 8, 4.5절 12, 4.6절 26), 명령 경로 21개가 `COMMAND_CATALOGUE`의 21개 타입과 일대일이다(테스트로 단언). 같은 접두사의 고정 경로(`/orders/cancel-all`, `/reports/export`)는 매개변수 경로보다 먼저 선언한다.

## 5. 읽기 모델 (`storage/repos/readmodels.py`, W2-16)

### 5.1 범위와 규칙

- 저장소 포트로 답할 수 없는 **여러 테이블을 잇는 읽기 7개**만 둔다(R1~R7). 한 집계 안의 읽기는 경로가 포트를 직접 쓴다(4절). 이 파일은 포트가 없고 `api`만 쓴다(core `ports_repos` 머리말).
- 읽기 전용 연결만 쓴다. 쓰기 문장은 없다. 모든 문장은 `sqlreg.register(name, sql)`로 등록한다(이름은 아래 `-- readmodels.<name>`). 표 전체를 훑는 R5만 `scan_ok=True`를 준다 — 빠뜨리면 `Database.open()`의 자기 검사가 `ContractError`를 내고 api가 뜨지 않는다 [A-ST-01].
- 열 이름은 "core 모델의 필드 이름 그대로, JSON 열은 `<필드>_json`, 열거형은 값 문자열, 시각은 27자 UTC 텍스트, bool은 0/1"이라고 가정한다 [A-ST-02]. `storage.md`의 DDL이 다르면 **문장의 열 이름만** 맞추고(`docs/modules/W2-16.md`에 기록) 아래 결과 타입과 메서드 시그니처는 바꾸지 않는다.
- 문장 안에 열거형 값을 글자로 쓰지 않는다. `:entry`, `:done` 같은 매개변수에 core 열거형의 `.value`를 묶는다. 예외는 부분 인덱스를 태우는 조건 하나다(R5): 매개변수로는 SQLite가 부분 인덱스를 쓰지 못하므로 DDL과 같은 리터럴 목록을 적고 `INDEXED BY`를 붙인다(`storage.md` 2.2절 Q8). 그 목록이 core의 집합과 같은지는 12.2절의 테스트가 본다.
- 행 → 모델 변환은 이 파일 안에 둔다(다른 저장소 파일의 비공개 도우미를 import하지 않는다). 시각은 `timeutil.parse_utc_text`, 비율은 `money.decimal_from_text`.
- id 목록은 `json.dumps(list(ids))`를 `:ids_json`에 묶어 `json_each`로 푼다. 500개를 넘으면 `ContractError`. 빈 목록이면 질의하지 않고 빈 매핑을 돌려준다.

### 5.2 공개 이름

```python
from kiwoom_agent.storage.db import RepoBase                              # W1-01
from kiwoom_agent.storage.sqlreg import check_limit, decode_cursor, encode_cursor, register   # W1-01. 커서 부호화를 여기서 다시 만들지 않는다

@dataclass(frozen=True, slots=True)
class FillFilter:      symbol: str | None = None; side: Side | None = None; trade_date: date | None = None
                       order_id: int | None = None; intent_id: str | None = None
class FillRow:         fill: Fill; symbol: str; side: Side; intent_id: str; purpose: IntentPurpose
class IntentBrief:     intent_id: str; symbol: str; side: Side; purpose: IntentPurpose; state: IntentState; qty: int
                       requested_qty: int | None; ref_price: int | None; limit_price: int | None; price_style: PriceStyle
                       stop_loss_pct: Decimal | None; take_profit_pct: Decimal | None; rationale_ko: str; run_id: str | None
class IntentOrderAgg:  intent_id: str; n_orders: int; filled_qty: int; filled_amount_krw: int
                       last_order_id: int | None; last_order_state: OrderState | None; needs_operator: bool
class DecisionBrief:   run_id: str; decision_status: DecisionRecordStatus; fallback_reason: DecisionStatus | None
                       market_view: MarketView | None; summary_ko: str; n_items: int; n_entry_items: int; n_intents: int
class DayCounters:     entries_today: int; entry_orders_today: int; live_orders: int; needs_operator_orders: int
                       open_intents: int; pending_approvals: int; open_positions: int; blocking_diffs: int
                       active_blocks: int; fills_today: int; runs_today: int
class FillMarker:      fill_id: int; order_id: int; at: datetime; side: Side; qty: int; price: int | None
class DecisionMarker:  item_id: str; run_id: str; at: datetime; action: DecisionAction; result: ItemResult
                       ref_price: int | None; text_ko: str | None

class ReadModels(RepoBase):                                  # 생성자는 RepoBase의 것이다: ReadModels(db)
    async def fills_page(self, flt: FillFilter | None = None, cursor: str | None = None,
                         limit: int = PAGE_LIMIT_DEFAULT) -> Page[FillRow]                    # R1
    async def intent_briefs(self, intent_ids: Collection[str]) -> Mapping[str, IntentBrief]   # R2
    async def intent_order_aggs(self, intent_ids: Collection[str]) -> Mapping[str, IntentOrderAgg]  # R3
    async def decision_briefs(self, run_ids: Collection[str]) -> Mapping[str, DecisionBrief]  # R4
    async def day_counters(self, trade_date: date, now: datetime) -> DayCounters              # R5
    async def fill_markers(self, symbol: str, since: datetime, until: datetime, limit: int) -> tuple[FillMarker, ...]          # R6
    async def decision_markers(self, symbol: str, since: datetime, until: datetime, limit: int) -> tuple[DecisionMarker, ...]  # R7
```

(위 dataclass는 전부 `frozen=True, slots=True`다.) 결과 타입의 필드 이름은 3절 `*Out`의 추가 필드 이름과 같다. 경로는 행의 키(`intent_id`, `run_id`)를 **뺀** 필드를 키워드로 넘긴다(`IntentOut.of(intent, name=…, n_orders=agg.n_orders, …)`. 키까지 펼치면 `TypeError`다). 매핑에 없는 id는 주문이나 판단이 없는 것이므로 0·`None`·`False`를 적어 넘긴다. `of`에는 기본값이 없다 — 집계 읽기를 빠뜨린 경로가 '주문 0건, 개입 필요 없음'을 보이는 대신 mypy와 실행에서 실패하게 하려는 것이다. 오류: 원장 장애는 `LedgerUnavailableError`, 잘못된 `limit`(1~`PAGE_LIMIT_MAX` 밖)·커서·id 개수는 `ContractError`. 없는 id는 매핑에서 빠진다. 동시성: 메서드는 재진입 가능하고 상태가 없다.

### 5.3 SQL

```sql
-- readmodels.fills_page            (R1. 키: fills.id 내림차순. :before 기본값 2^63-1)
SELECT f.id, f.order_id, f.kind, f.cum_qty_after, f.qty, f.price, f.amount_krw, f.broker_exec_no, f.source,
       f.price_estimated, f.fee_krw, f.tax_krw, f.fee_tax_source, f.realized_pnl_krw, f.executed_at, f.recorded_at,
       o.symbol, o.side, o.intent_id, o.purpose
FROM fills AS f JOIN orders AS o ON o.id = f.order_id
WHERE f.id < :before
  AND (:symbol IS NULL OR o.symbol = :symbol)         AND (:side IS NULL OR o.side = :side)
  AND (:trade_date IS NULL OR o.trade_date = :trade_date)
  AND (:order_id IS NULL OR f.order_id = :order_id)   AND (:intent_id IS NULL OR o.intent_id = :intent_id)
ORDER BY f.id DESC LIMIT :limit_plus_one;

-- readmodels.intent_briefs         (R2)
SELECT i.intent_id, i.symbol, i.side, i.purpose, i.state, i.qty, i.requested_qty, i.ref_price,
       json_extract(i.price_policy_json, '$.limit_price') AS limit_price,
       i.price_style, i.stop_loss_pct, i.take_profit_pct, i.rationale_ko, i.run_id
FROM order_intents AS i WHERE i.intent_id IN (SELECT value FROM json_each(:ids_json));

-- readmodels.intent_order_aggs     (R3)
SELECT o.intent_id, COUNT(*) AS n_orders, SUM(o.filled_qty) AS filled_qty,
       SUM(o.filled_amount_krw) AS filled_amount_krw, MAX(o.id) AS last_order_id,
       (SELECT o2.state FROM orders AS o2 WHERE o2.intent_id = o.intent_id ORDER BY o2.seq DESC LIMIT 1) AS last_order_state,
       SUM(o.needs_operator) AS needs_operator_n
FROM orders AS o WHERE o.intent_id IN (SELECT value FROM json_each(:ids_json)) GROUP BY o.intent_id;

-- readmodels.decision_briefs       (R4)
SELECT d.run_id, d.status AS decision_status, d.fallback_reason, d.market_view, d.summary_ko,
       (SELECT COUNT(*) FROM decision_items AS di WHERE di.decision_id = d.decision_id) AS n_items,
       (SELECT COUNT(*) FROM decision_items AS di WHERE di.decision_id = d.decision_id AND di.kind = :entry_kind) AS n_entry_items,
       (SELECT COUNT(*) FROM order_intents AS i WHERE i.run_id = d.run_id) AS n_intents
FROM decisions AS d WHERE d.run_id IN (SELECT value FROM json_each(:ids_json));

-- readmodels.day_counters          (R5. 한 행. scan_ok=True)
SELECT
 (SELECT COUNT(*) FROM order_intents WHERE trade_date = :d AND purpose = :entry
     AND (state IN (SELECT value FROM json_each(:counted_states_json)) OR (state = :done AND result <> :not_sent))) AS entries_today,
 (SELECT COALESCE(SUM(1 + not_sent_resends + reauth_resend_used), 0) FROM orders WHERE trade_date = :d AND purpose = :entry)
   + (SELECT COUNT(*) FROM order_intents INDEXED BY ix_order_intents_open
       WHERE state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING')
         AND state IN (SELECT value FROM json_each(:unclaimed_states_json)) AND trade_date = :d AND purpose = :entry) AS entry_orders_today,
 (SELECT COUNT(*) FROM orders INDEXED BY ux_orders_one_live_per_symbol
   WHERE state IN ('PENDING_SUBMIT','SUBMITTING','SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING','UNKNOWN')) AS live_orders,
 (SELECT COUNT(*) FROM orders WHERE needs_operator = 1) AS needs_operator_orders,
 (SELECT COUNT(*) FROM order_intents INDEXED BY ix_order_intents_open
   WHERE state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING')) AS open_intents,
 (SELECT COUNT(*) FROM approvals INDEXED BY ix_approvals_pending WHERE status = 'pending') AS pending_approvals,
 (SELECT COUNT(*) FROM positions WHERE qty > 0) AS open_positions,
 (SELECT COUNT(*) FROM reconcile_diffs INDEXED BY ix_reconcile_diffs_open
   WHERE resolved_at IS NULL AND severity = :blocking) AS blocking_diffs,
 (SELECT COUNT(*) FROM symbol_blocks INDEXED BY ux_symbol_blocks_active
   WHERE cleared_at IS NULL AND (expires_at IS NULL OR expires_at > :now)) AS active_blocks,
 (SELECT COUNT(*) FROM fills AS f JOIN orders AS o ON o.id = f.order_id WHERE o.trade_date = :d AND f.kind = :exec) AS fills_today,
 (SELECT COUNT(*) FROM agent_runs WHERE trade_date = :d) AS runs_today;

-- readmodels.fill_markers          (R6. 가장 최근 :limit개를 읽어 파이썬에서 오름차순으로 뒤집는다)
SELECT f.id AS fill_id, f.order_id, f.executed_at AS at, o.side, f.qty, f.price
FROM fills AS f JOIN orders AS o ON o.id = f.order_id
WHERE o.symbol = :symbol AND f.kind = :exec AND f.executed_at >= :since AND f.executed_at < :until
ORDER BY f.executed_at DESC, f.id DESC LIMIT :limit;

-- readmodels.decision_markers      (R7. HOLD와 암묵 항목은 뺀다. 뒤집는 것은 R6과 같다)
SELECT di.item_id, d.run_id, d.created_at AS at, di.action, di.result, di.ref_price, di.text_ko
FROM decision_items AS di JOIN decisions AS d ON d.decision_id = di.decision_id
WHERE di.symbol = :symbol AND d.created_at >= :since AND d.created_at < :until
  AND di.action <> :hold AND di.result <> :implicit
ORDER BY d.created_at DESC, di.item_id DESC LIMIT :limit;
```

매개변수의 출처: `:entry` = `IntentPurpose.ENTRY`, `:entry_kind` = `DecisionItemKind.ENTRY`, `:counted_states_json` = `OPEN_INTENT_STATES | {IntentState.SHADOWED}`, `:unclaimed_states_json` = `UNCLAIMED_INTENT_STATES`, `:done` = `IntentState.DONE`, `:not_sent` = `IntentResult.NOT_SENT`, `:blocking` = `DiffSeverity.BLOCKING`, `:exec` = `FillKind.EXEC`, `:hold` = `DecisionAction.HOLD`, `:implicit` = `ItemResult.IMPLICIT`, `:d` = `date_text(trade_date)`, 시각 = `utc_text(…)`. R3의 `needs_operator = needs_operator_n > 0`, `SUM`이 `NULL`일 수 없다(그룹에 행이 하나 이상).

`entries_today`·`entry_orders_today`의 뜻은 core `RiskCounters`의 같은 이름과 같다(`risk.md` 7.1절. 식은 7.4절의 참조 SQL을 옮긴 것이다). 앞의 것은 오늘의 진입 의도 가운데 승인 대기·승인·전송 중·`SHADOWED`와 `NOT_SENT`가 아닌 `DONE`의 수이고, 뒤의 것은 진입 주문마다 1 + 재전송 횟수에 아직 청구되지 않은 진입 의도를 더한 수다. 전송된 것만 세면 규칙 B08이 이미 거절하는 때에 화면이 `2/3`을(종이 모드에서는 `0/3`을) 보여 준다. 뜻이 같아도 화면의 값은 **표시용**이다: 판정은 trader의 리스크 엔진이 자기가 읽은 값으로만 한다.

EXPLAIN 기대(단위 테스트가 `EXPLAIN QUERY PLAN`으로 단언): R1은 `fills`를 기본 키 역순으로 훑고 정렬용 임시 B-트리가 없다. R2·R3·R4는 `json_each`가 바깥이고 `order_intents`·`orders`·`decisions`를 인덱스로 찾는다(`SCAN orders`가 없다). R6·R7은 `orders(symbol)`·`decision_items(symbol)` 인덱스를 쓴다. R5가 표 전체를 훑는 곳은 정확히 셋이다: `order_intents`(`entries_today`), `orders`(`needs_operator_orders`), `positions`(`open_positions`). 나머지는 `INDEXED BY`로 적은 부분 인덱스와 거래일 인덱스를 탄다. `scan_ok=True`인 문장은 등록부가 더 검사하지 않으므로 넷째 훑기를 막는 것은 이 단언뿐이다. 셋을 위한 인덱스는 만들지 않는다 — 개요와 리스크 화면이 요청할 때만 읽고, 주문과 의도가 2만 행씩이어도 약 30 ms다(측정값). 필요한 인덱스는 15절 [A-ST-04].

## 6. API 핵심 (W2-22)

### 6.1 `api/deps.py`

```python
class Authenticator(Protocol):                    # 구현: api.auth.SessionService (W2-23)
    @property
    def cookie_name(self) -> str: ...
    async def authenticate(self, cookie_header: str | None) -> AuthSession | None: ...
    def csrf_valid(self, cookie_header: str | None, presented: str | None) -> bool: ...
    def origin_allowed(self, origin: str | None) -> bool: ...

class TraderClock(Protocol):                      # 구현: api.sse.TraderClockView (W2-23)
    def now(self) -> datetime: ...
    def kind(self) -> ClockKind: ...
    def speed(self) -> Decimal | None: ...
    def observe(self, heartbeats: Sequence[Heartbeat]) -> None: ...
    def liveness(self) -> TickTraderOut: ...
    def available(self) -> bool: ...

class StreamHubPort(Protocol):                    # 구현: api.sse.StreamHub (W2-23)
    async def prime(self) -> None: ...
    def stream(self, *, session: AuthSession | None, last_event_id: str | None) -> AsyncIterator[ServerSentEvent]: ...
    def close_session(self, sid: str) -> int: ...
    async def close(self) -> None: ...
    def stats(self) -> StreamStatsOut: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class ApiDeps:
    settings: ApiSettings
    db: DatabasePort
    kv: KvRepo;  trading_state: TradingStateRepo;  commands: CommandRepo;  audit: AuditRepo
    heartbeats: HeartbeatRepo;  ops: OpsRepo;  events: EventRepo;  notifications: NotificationRepo
    intents: IntentRepo;  approvals: ApprovalRepo;  orders: OrderRepo;  positions: PositionRepo
    account: AccountRepo;  runs: AgentRunRepo;  llm_calls: LlmCallRepo;  reference: ReferenceRepo
    marketdata: MarketDataRepo;  brokerlog: BrokerLogRepo;  reports: ReportRepo
    readmodels: "ReadModels"                      # TYPE_CHECKING에서만 import, 따옴표 표기(5.2절의 시그니처)
    calendar: MarketCalendarPort
    wall: WallClock
    ids: IdFactory
    auth: Authenticator
    hub: StreamHubPort
    trader_clock: TraderClock

class RuntimeFlags:        shutting_down: bool = False            # app.state.runtime
class SymbolNames:                                                # app.state.names
    def __init__(self, reference: ReferenceRepo, wall: WallClock, *, reload_after_s: float = 60.0) -> None
    async def get(self, symbol: str) -> str | None
    async def many(self, symbols: Iterable[str]) -> Mapping[str, str | None]

def get_deps(request: Request) -> ApiDeps                         # request.app.state.deps
def get_names(request: Request) -> SymbolNames
def require_session(request: Request) -> AuthSession              # 없으면 ApiError(UNAUTHENTICATED)
def actor_of(session: AuthSession) -> str                         # f"dashboard:{session.username}"
def client_ip(request: Request) -> str | None                     # request.client.host. 프록시 헤더는 믿지 않는다
def resolve_limit(settings: ApiSettings, limit: int | None) -> int
async def refresh_trader(deps: ApiDeps) -> TickTraderOut          # heartbeats.all() → trader_clock.observe() → liveness()
async def effective_config(deps: ApiDeps) -> EffectiveConfig | None    # kv.get(*KV_SYSTEM_CONFIG). 없거나 모양이 틀리면 None
def config_text(cfg: EffectiveConfig | None, name: str) -> str | None  # values[name]을 문자열로(없으면 None)
def config_int(cfg: EffectiveConfig | None, name: str) -> int | None
def config_decimal(cfg: EffectiveConfig | None, name: str) -> Decimal | None
```

- `ApiDeps`의 필드 타입은 전부 core 포트이거나 이 파일의 Protocol이다(구현 클래스 이름은 조립 루트 W4-01에만 나온다. 아키텍처 4.4절 [A-OP-05]). 예외는 `readmodels` 하나다: 같은 웨이브인 W2-16의 구체 타입이고 `TYPE_CHECKING`에서만 import한다. W2-16의 파일이 아직 없을 때 그 import 줄에 나는 mypy 오류는 W2-22의 실패가 아니다(13절). 저장소는 일반 읽기 연결에 묶인 것이고, `StreamHub`가 쓰는 꼬리 전용 연결의 저장소는 조립 루트가 `StreamHub` 생성자에 따로 넘긴다(8.2절).
- api의 대기(허브 루프, 명령 장폴링)는 `asyncio.sleep`을 직접 쓴다(아키텍처 5.1절의 허용 목록). 가상 루프에서도 루프 자신의 타이머는 실제 시간이라서(`testing.md` 4절) `sim day --serve`와 e2e에서 그대로 돈다 [A-TK-05].
- `SymbolNames`: 처음 쓸 때 `reference.instruments()` 전체를 읽어 `{symbol: name}`으로 둔다. 모르는 종목을 물었고 마지막 적재가 `reload_after_s`보다 오래됐으면 한 번 다시 읽는다.
- `EffectiveConfig.values`의 값은 JSON-plain이다(정수는 정수, 소수·실수는 문자열). `config_decimal`은 둘 다 받는다. 변환에 실패하면 `None`.
- 같은 웨이브 결합: W2-23의 세 클래스는 위 Protocol을 **구조적으로** 만족한다. `api/auth.py`·`api/sse.py`·`api/routes_auth.py`는 `api/deps.py`·`api/errors.py`·`api/commands.py`를 import하지 않고 `request.app.state.{settings, deps, auth, hub, runtime}`, `request.state.{request_id, session}`, `schemas.ApiError`만 쓴다. W2-22가 W2-23에서 쓰는 이름은 스텁에 이미 있는 `routes_auth.router`, `sse.router`뿐이다.

### 6.2 `api/app.py`

```python
health_router: APIRouter                                         # /healthz, /readyz
def create_app(settings: ApiSettings, deps: ApiDeps) -> FastAPI
class RequestContextMiddleware;  class BodyGuardMiddleware;  class ApiGuardMiddleware     # 순수 ASGI
PUBLIC_API_PATHS: Final = frozenset({"/api/meta", "/api/auth/login"})
BODY_LIMIT_BYTES: Final = 65_536
```

`create_app`의 순서(고정):

1. `app = openapi.new_fastapi(docs_enabled=settings.api_docs_enabled, lifespan=_lifespan)`(10.1절. 제목·버전·`operation_id` 규칙·`ERROR_RESPONSES`가 스텁 앱과 같아진다).
2. `app.state.settings = settings`, `.deps = deps`, `.auth = deps.auth`, `.hub = deps.hub`, `.runtime = RuntimeFlags()`, `.names = SymbolNames(deps.reference, deps.wall)`.
3. `openapi.include_contract_routes(app)`(`health_router` + 라우터 7개, 고정 순서).
4. 잡이 경로: `@app.api_route("/api/{rest:path}", methods=[모든 메서드], include_in_schema=False)` → `ApiError(NOT_FOUND)`. 알려진 경로의 메서드 불일치도 여기로 떨어져 404가 된다(오류 표에 405가 없다).
5. `errors.install_error_handlers(app)`.
6. `dist = settings.api_web_dist_dir`. `(dist / "index.html").is_file()`이면 `app.frontend("/", directory=dist, fallback="auto")`. 아니면 경고 로그 `web_dist_missing`만 남기고 API만 띄운다(없는 디렉터리를 등록하면 예외가 난다).
7. 미들웨어 등록(나중에 넣은 것이 바깥): `ApiGuardMiddleware` → `BodyGuardMiddleware` → `RequestContextMiddleware`. 실행 순서는 요청 id → 본문 → 세션 → Origin → CSRF → 라우트(아키텍처 13.3절).
8. `_lifespan` 시작: `await deps.hub.prime()`. 실패하면 그대로 올린다(uvicorn 시작 실패 → 6.5절). 종료 쪽에서는 아무것도 하지 않는다(A2·A4는 수명주기가 한다).

`BaseHTTPMiddleware`는 쓰지 않는다(스트림 응답을 감싼다). 세 미들웨어 모두 `scope["type"] != "http"`면 그대로 넘긴다.

**`RequestContextMiddleware`**

1. `request_id = deps.ids.token_hex(8)`(16자 hex. 클라이언트가 보낸 값은 쓰지 않는다). `scope.setdefault("state", {})["request_id"] = request_id`.
2. `runtime.shutting_down`이고 경로가 `/healthz`가 아니면 503 `shutting_down`으로 답하고 끝낸다.
3. `send`를 감싸 `http.response.start`에 헤더를 더한다: `X-Request-ID`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Content-Security-Policy`(아키텍처 13.3절의 값. `API_DOCS_ENABLED`일 때 `/api/docs`만 예외), 그리고 `Cache-Control` — 응답에 이미 있으면 두고(스트림의 `no-cache`), 없으면 `/api/*`·`/healthz`·`/readyz`는 `no-store`, `/assets/*`는 `public, max-age=31536000, immutable`, 그 밖(`index.html`과 SPA 폴백)은 `no-cache`.
4. 안쪽 앱이 예외를 내면: 응답이 시작되기 전이면 500 `internal_error` 봉투를 직접 보내고, 시작된 뒤면 기록만 한다(다시 올리지 않는다). 어느 쪽이든 6.3절 끝의 오류 로그를 남긴다.
5. 끝에 접근 로그 1줄(`event = "http_request"`): `msg`에 메서드, 경로 템플릿(`scope["route"].path`, 없으면 원 경로), 상태, `request_id`, 사용자 이름을 적고 걸린 시간(`wall.wall_monotonic()`의 차)은 `extra`의 `elapsed_ms`로 준다(2.7절). **질의 문자열·헤더·본문은 기록하지 않는다.**

**`BodyGuardMiddleware`** (`POST`·`PUT`·`PATCH`·`DELETE`만. `GET`은 `receive`를 건드리지 않고 넘긴다 — 스트림의 연결 끊김 감지를 깨지 않기 위해서다)

1. `Content-Length`가 정수가 아니면 400 `bad_request`, `BODY_LIMIT_BYTES`보다 크면 413.
2. 본문을 끝까지 읽어 모은다. 누적이 한도를 넘는 순간 413(청크 전송 대비). `http.disconnect`면 조용히 끝낸다.
3. 본문이 비어 있지 않은데 `Content-Type`의 미디어 타입이 `application/json`이 아니면 415.
4. 모은 본문을 한 번 돌려주는 `receive`로 바꿔 안쪽을 부른다(그 뒤의 `receive`는 원래 것에 위임).

**`ApiGuardMiddleware`** (`/api/`로 시작하는 경로만)

1. `public = path in PUBLIC_API_PATHS`. `public`이 아니면 `session = await auth.authenticate(Cookie 헤더)`, `public`이면 `None`. `scope["state"]["session"] = session`.
2. `public`이 아니고 `session is None`이고 경로가 `/api/stream`이 아니면 401 `unauthenticated`(스트림은 통과시킨다 — 거절은 `bye` 프레임이다).
3. 메서드가 `GET`·`HEAD`·`OPTIONS`가 아니면: `auth.origin_allowed(Origin 헤더)`가 거짓이면 403 `origin_rejected`(로그인 포함. `Origin`이 없으면 거절). 이어서 `public`이 아니면 `auth.csrf_valid(Cookie 헤더, X-CSRF-Token 헤더)`가 거짓이면 403 `csrf_failed`.
4. 통과. 원장 장애(`LedgerUnavailableError`)는 503 `ledger_unavailable`로 답한다.

CORS 헤더는 어디에도 붙이지 않는다. `OPTIONS` 프리플라이트는 잡이 경로의 404가 된다.

### 6.3 `api/errors.py`

```python
def error_response(code: ErrorCode, request_id: str, *, message: str | None = None,
                   details: JsonObject | None = None, headers: Mapping[str, str] | None = None) -> JSONResponse
async def send_error(send: Send, code: ErrorCode, request_id: str, *, details: JsonObject | None = None,
                     headers: Mapping[str, str] | None = None) -> None        # 미들웨어용(순수 ASGI)
def to_api_error(exc: Exception) -> ApiError
def install_error_handlers(app: FastAPI) -> None     # ApiError, RequestValidationError, StarletteHTTPException, AgentError, Exception
```

`to_api_error`의 표(위에서부터 처음 맞는 것):

| 예외 | 결과 |
|---|---|
| `ApiError` | 그대로 |
| `RequestValidationError` | 오류 가운데 `type == "json_invalid"`가 있으면 400 `bad_request`. 아니면 422 `validation_error`, `details.fields = [{"loc", "type"}]`(중복 제거, 최대 20개) |
| `StarletteHTTPException` | 404·405 → `not_found`, 401 → `unauthenticated`, 413 → `payload_too_large`, 415 → `unsupported_media_type`, 그 밖의 4xx → `bad_request`, 5xx → `internal_error` |
| `NotFound` | 404, `details = {"kind", "key"}` |
| `CommandRejected` | `invalid_payload` → 422(`details.fields`는 `"body." + 필드`), 그 밖 → 400 `bad_request`(`message = safe_message_ko`) |
| `ConfigError` | 422, `details = {"problems": list(exc.problems)}` |
| `ContractError`(하위 포함) | 422(잘못된 커서·`limit`). `details = {}`. `exc_info`를 붙여 warning으로 기록한다 |
| `LedgerUnavailableError`, `SchemaMismatchError` | 503 `ledger_unavailable`, `Retry-After: 1` |
| 그 밖(`WriteNotAllowedError`, `CalendarMissing` 포함) | 500 `internal_error`. 원인은 로그에만 남는다(아래) |

422 본문에는 입력값, pydantic의 `msg`·`ctx`·`input`을 싣지 않는다(비밀번호가 되돌아가지 않게 한다). 로그도 같다: `RequestValidationError`의 `str()`·`repr()`과 스택에는 거부한 입력값이 그대로 들어 있으므로 `loc`과 `type`만 적고 `exc_info`를 주지 않는다. 모든 오류 응답은 `JSONResponse(ErrorOut.model_dump(mode="json"))`이고 `request_id`는 `request.state.request_id`다.

500을 만드는 두 곳(위 표의 마지막 행, 6.2절 `RequestContextMiddleware`의 4단계)은 `log.error("처리하지 못한 예외 request_id=%s", request_id, exc_info=exc, extra={"event": "api_internal_error"})`를 남긴다. 응답에는 `request_id`밖에 없으므로 이 줄이 원인을 찾는 유일한 단서다.

### 6.4 `api/commands.py`

```python
COMMAND_POLL_S: Final = 0.1
async def submit_command(request: Request, command_type: str, fields: Mapping[str, object],
                         expect: ExpectIn | ExpectVersionIn, idempotency_key: str | None, *,
                         target: str | None = None, confirm_profile: str | None = None,
                         require_confirm: bool = False) -> JSONResponse
async def wait_command(deps: ApiDeps, runtime: RuntimeFlags, command_id: int, wait_ms: int) -> CommandRecord | None
def command_response(record: CommandRecord) -> JSONResponse       # finished면 200, 아니면 202
```

`submit_command`의 순서(고정. 세션·Origin·CSRF·본문 형식은 미들웨어와 FastAPI가 이미 끝냈다):

1. `idempotency_key is None` → 428 `idempotency_key_required`. `is_valid_idempotency_key`가 거짓 → 422(`loc = "header.Idempotency-Key"`).
2. `expect.profile != settings.profile` → 409 `expectation_failed`(F56).
3. `require_confirm`이고 `confirm_profile != settings.profile` → 422(`loc = "body.confirm_profile"`, `type = "confirm_mismatch"`).
4. `payload = parse_command_payload(command_type, fields)`. `expect.version`이 필요한 명령은 호출자가 `fields["expect_version"]`에 넣어 준다.
5. `command_spec(command_type).risk_increasing`이면 `await refresh_trader(deps)` 뒤 `deps.trader_clock.available()`이 거짓일 때 503 `trader_unavailable`(`details = {"trader_status", "age_s"}`). 위험을 줄이는 명령은 이 검사를 하지 않는다(F54).
6. `new = new_command(payload, source=CommandSource.DASHBOARD, actor=actor_of(session), idempotency_key=key, wall_now=deps.wall.wall_now())`.
7. 한 트랜잭션 `await deps.db.write(fn)`(옵션 없음. 6.6절):
   1. `record, created = await deps.commands.insert(tx, new)`.
   2. `created`가 거짓이고 (`record.type != new.type` 또는 `record.payload != new.payload`) → `ApiError(IDEMPOTENCY_KEY_REUSE, details={"command_id": record.id, "type": record.type})`를 올린다(롤백. F55).
   3. `created`면 `await deps.audit.append(tx, AuditEntry(at=new.created_at, actor=new.actor, source=CommandSource.DASHBOARD, action=AUDIT_ACTION_COMMAND_PREFIX + new.type, target=target, outcome=AuditOutcome.OK, ip=client_ip(request), user_agent=UA 앞 200자, command_id=record.id, detail={}))`. payload는 감사 행에 넣지 않는다.
8. `final = await wait_command(deps, runtime, record.id, settings.api_command_wait_ms)`, `command_response(final or record)`.

`wait_command`: `deadline = wall_monotonic() + wait_ms / 1000`. 반복: `rec = await commands.get(id)`(없으면 `None` 반환) → `rec.finished`거나 `runtime.shutting_down`이거나 `wall_monotonic() >= deadline`이면 반환 → `await asyncio.sleep(COMMAND_POLL_S)`. `wait_ms = 0`이면 한 번만 읽는다.

거절(1~5단계)은 원장에 쓰지 않고 로그 한 줄(`event = "command_refused"`, `msg`에 명령 종류·오류 코드·`request_id`. 2.7절)만 남긴다. `expect.version`·전제 조건의 판정은 trader 처리기의 몫이고 결과는 `CommandOut.status = "rejected"`, `error_code`, `error_message`로 돌아온다(`result`는 성공일 때만 결과 모델이고 그 밖에는 `{"detail": …}` 또는 `null`이다 — `ops.md` 7절. api는 해석하지 않고 그대로 내보낸다). api는 `trading_state`·`approvals`·`runtime_settings`를 쓰지 않는다(쓰기 가드가 막는다).

### 6.5 `api/server.py`

```python
class ApiStartupError(RuntimeError): ...
class EmbeddedServer(uvicorn.Server):
    def __init__(self, app: FastAPI, settings: ApiSettings, *, host: str | None = None, port: int | None = None) -> None
    def capture_signals(self) -> AbstractContextManager[None]     # 아무것도 하지 않는다(신호는 수명주기가 받는다)
    @property
    def bound_port(self) -> int | None                            # servers[0].sockets[0].getsockname()[1]. 시작 전에는 None
    async def serve_forever(self) -> None                         # serve(). SystemExit → ApiStartupError
def begin_shutdown(app: FastAPI, server: EmbeddedServer) -> None                     # A1
async def close_streams(app: FastAPI) -> None                                        # A2
async def stop_server(server: EmbeddedServer, serving: asyncio.Future[None], grace_s: float) -> None   # A3
```

- 설정: `uvicorn.Config(app, host=settings.api_host if host is None else host, port=settings.api_port if port is None else port, lifespan="on", log_config=None, access_log=False, proxy_headers=False, server_header=False, date_header=True, timeout_graceful_shutdown=settings.api_shutdown_grace_s)`. `port=0`이면 빈 포트다(테스트, `sim day --serve`. 실제 번호는 `bound_port`). `port or settings.api_port`로 쓰지 않는다 — 0이 거짓이라 `API_PORT`에 붙고, 같은 기계에서 도는 테스트끼리 부딪힌다(고정 포트 금지: 아키텍처 5.9절).
- uvicorn은 시작 실패(포트 사용 중, lifespan 실패)에서 `SystemExit(3)`을 낸다. `serve_forever`가 `ApiStartupError`로 바꾼다(F53: 수명주기가 종료 코드를 정한다).
- 수명주기(W4-02)가 부르는 순서와 뜻: **A1** `begin_shutdown` = `runtime.shutting_down = True` + `server.should_exit = True`(uvicorn이 수신 소켓을 닫고, 남은 keep-alive 요청은 6.2절의 503을 받는다). **A2** `close_streams` = `await app.state.hub.close()`(8.6절). **A3** `stop_server` = `serving`을 `grace_s + 1`초 기다리고, 안 끝나면 `server.force_exit = True` 뒤 1초 더, 그래도 안 끝나면 취소한다. A4(heartbeat `stopped`, 연결 닫기)는 수명주기의 것이다.
- A2를 A3보다 먼저 하는 이유: 열린 스트림은 uvicorn의 정상 종료를 `timeout_graceful_shutdown`까지 붙잡는다.

### 6.6 동시성과 트랜잭션

- 처리 함수는 전부 `async def`이고 블로킹 호출이 없다(`asyncio.to_thread`는 `api/auth.py`의 scrypt뿐).
- 쓰기 트랜잭션은 네 가지뿐이다: 명령 삽입 + 감사(6.4절), 실패한 로그인의 감사 행(7.4절 4번), 로그인 세션 + 감사(7.4절 5번), 로그아웃 폐기 + 감사(7.5절). 넷 다 `db.write(fn)`이고 옵션을 주지 않는다. `durable=True`는 trader 전용이라 api의 연결에서는 `ContractError`다(아키텍처 5.8절, `storage.md` 5.3절) — 주면 로그인과 kill을 포함한 모든 명령이 422로 끝난다. 보통 커밋은 프로세스가 죽어도 남는다. `fn`은 잠금 경합 때 처음부터 다시 불릴 수 있으므로 트랜잭션 밖의 상태를 바꾸지 않는다.
- 그 밖의 경로는 읽기만 한다. 한 요청 안의 여러 읽기는 같은 스냅샷이 아니다(읽기 연결은 자동 커밋). 화면은 이벤트로 다시 조회하므로 허용한다.
- 공유 상태: `RuntimeFlags`, `SymbolNames`, `LoginThrottle`(7.3절), `StreamHub`(8절). 전부 한 이벤트 루프 안에서만 만지고 `await` 사이에 불변식이 깨지는 구간이 없게 짠다(락 없음).

## 7. 인증 (W2-23: `api/auth.py`, `api/routes_auth.py`)

### 7.1 바이트 형식

`b64u(x)` = `base64.urlsafe_b64encode(x)`에서 `=`을 뗀 ASCII. `HM(k, m)` = HMAC-SHA256의 32바이트 결과.

| 이름 | 정의 |
|---|---|
| `S` | `settings.dashboard_session_secret.get_secret_value().encode("utf-8")`(32자 이상. 없으면 설정 검증이 이미 실패한다) |
| `K_session`, `K_csrf` | `HM(S, b"session-v1")`, `HM(S, b"csrf-v1")` |
| `sid` | `secrets.token_urlsafe(32)`(43자). 쿠키 안에만 있다 |
| `sid_hash` | `hashlib.sha256(sid.encode("ascii")).hexdigest()`(64자). `auth_sessions.sid` = `AuthSession.sid`. 원문 `sid`는 저장하지 않는다 |
| `payload` | `json.dumps({"exp": E, "iat": I, "sid": sid, "sub": username}, separators=(",", ":"), sort_keys=True, ensure_ascii=True).encode("ascii")`. `I`, `E`는 `created_at`, `expires_at`의 unix 초(정수) |
| 쿠키 값 | `"v1." + b64u(payload) + "." + b64u(HM(K_session, ("v1." + b64u(payload)).encode("ascii")))` |
| 쿠키 이름 | `settings.session_cookie_name`(`kia_session_<profile>`). `Secure`면 앞에 `__Host-` |
| `Secure` | `DASHBOARD_COOKIE_SECURE`가 `true`면 켬, `false`면 끔, `auto`면 `API_ALLOWED_ORIGINS`가 전부 `https://`로 시작할 때 켬 |
| `Set-Cookie` | `response.set_cookie(key=이름, value=값, max_age=DASHBOARD_SESSION_TTL_S, path="/", httponly=True, secure=Secure, samesite="strict")`. `Domain`은 주지 않는다. 삭제는 같은 속성의 `delete_cookie` |
| CSRF 토큰 | `b64u(HM(K_csrf, sid.encode("ascii")))`(43자). `SessionOut.csrf_token`으로만 나가고 클라이언트는 `X-CSRF-Token`으로 되돌린다 |
| 비밀번호 해시 | `scrypt$32768$8$1$<b64u(salt 16바이트)>$<b64u(dk 32바이트)>`. `hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=1, dklen=32, maxmem=128 * 1024 * 1024)`. 검증은 표준·URL-safe 알파벳과 패딩 유무를 모두 받는다(core `_PASSWORD_HASH_RE`와 같은 범위) |

수명은 고정이다: `created_at = wall_now().replace(microsecond=0)`, `expires_at = created_at + DASHBOARD_SESSION_TTL_S`. 연장하지 않는다. `.env`에서 해시는 작은따옴표로 감싼다(INDEX: **Single-quote** any value containing `$` in `.env` (the scrypt hash)) [A-DP-01].

### 7.2 공개 이름 (`api/auth.py`)

```python
# 감사 action의 글자는 core 상수다(AuditWatcher(W3-08)와 같은 이름을 본다):
# from kiwoom_agent.core.models_ops import AUDIT_ACTION_LOGIN, AUDIT_ACTION_LOGIN_LOCKOUT, AUDIT_ACTION_LOGOUT, AUDIT_ACTION_COMMAND_PREFIX
def hash_password(password: str) -> str                 # 새 salt = secrets.token_bytes(16). W4-03 `admin hash-password`가 부른다
def verify_password(password: str, encoded: str) -> bool        # 동기(약 90 ms). 형식이 틀리면 False. hmac.compare_digest(bytes)

class LoginThrottle:
    def __init__(self, *, max_failures: int, window_s: int, wall: WallClock, max_entries: int = 1024) -> None
    def retry_after_s(self, ip: str) -> int             # 0이면 시도할 수 있다
    def record_failure(self, ip: str) -> datetime | None        # 이번 실패로 잠겼으면 풀리는 벽시계 시각
    def record_success(self, ip: str) -> None

@dataclass(frozen=True, slots=True)
class IssuedSession:   session: AuthSession;  cookie_value: str;  csrf_token: str

class SessionService:                                   # deps.Authenticator를 만족한다
    def __init__(self, settings: ApiSettings, audit: AuditRepo, db: DatabasePort, wall: WallClock) -> None
    @property
    def cookie_name(self) -> str
    @property
    def login_enabled(self) -> bool                     # DASHBOARD_PASSWORD_HASH가 있는가
    async def authenticate(self, cookie_header: str | None) -> AuthSession | None
    def csrf_token(self, cookie_header: str | None) -> str | None
    def csrf_valid(self, cookie_header: str | None, presented: str | None) -> bool
    def origin_allowed(self, origin: str | None) -> bool        # 소문자로 바꾼 값이 API_ALLOWED_ORIGINS에 정확히 있을 때만. None·"null"은 거짓
    async def login(self, username: str, password: str, *, ip: str | None, user_agent: str | None) -> IssuedSession
    async def logout(self, session: AuthSession, *, ip: str | None, user_agent: str | None) -> bool
    def set_cookie(self, response: Response, issued: IssuedSession) -> None
    def clear_cookie(self, response: Response) -> None
```

`authenticate`(요청마다 한 번, 캐시 없음):

1. `Cookie` 헤더를 `;`로 나눠 이름이 정확히 같은 첫 항목을 찾는다. 없거나 값이 1,024자를 넘으면 `None`.
2. `.`으로 나눠 정확히 세 조각, 첫 조각 `v1`.
3. 서명 검사: `hmac.compare_digest(b64u 복원(셋째 조각), HM(K_session, b"v1." + 둘째 조각))`. 복원 실패·불일치면 `None`.
4. payload JSON: 키가 정확히 `{exp, iat, sid, sub}`, 타입 `int, int, str, str`.
5. `exp <= wall_now().timestamp()`면 `None`.
6. `row = await audit.get_session(sid_hash)`. 없음, `revoked_at` 있음, `expires_at <= wall_now()`, `username != sub` 가운데 하나면 `None`.
7. `row`를 돌려준다(`AuthSession.sid`는 `sid_hash`다. 스트림의 세션 키로 쓴다).

`csrf_valid`: 1~4단계로 `sid`를 얻어(원장을 읽지 않는다) `hmac.compare_digest(CSRF 토큰.encode(), presented.encode())`. `presented`가 없거나 ASCII가 아니면 거짓.

### 7.3 로그인 제한 (`LoginThrottle`)

- 메모리 안, IP별(`ip or "unknown"`), 벽시계 단조 시간. 창 `DASHBOARD_LOGIN_WINDOW_S`(300) 안의 실패가 `DASHBOARD_LOGIN_MAX_FAILURES`(5)에 닿으면 **마지막 실패 + 창**까지 잠근다. 잠긴 동안의 시도는 평가하지 않고(scrypt 없음) 잠금을 늘리지도 않는다. 잠금이 풀리면 그 IP의 기록을 지운다. 성공하면 기록을 지운다.
- 항목이 `max_entries`를 넘으면 잠기지 않은 것 가운데 가장 오래 건드리지 않은 것부터 버린다.
- api를 재시작하면 기록이 사라진다(허용: 재시작은 운영자만 한다). 한 IP 뒤에 모두가 보이는 구성의 영향은 11절.

### 7.4 로그인 (`POST /api/auth/login` → `SessionService.login`)

1. (미들웨어가 `Origin`을 확인했다.) `login_enabled`가 거짓이면 503 `login_unavailable`.
2. `retry = throttle.retry_after_s(ip)`. 0보다 크면 429 `login_throttled`(`Retry-After: retry`, `details.retry_after_s`). 감사 행은 쓰지 않는다(잠금이 걸릴 때 이미 썼다).
3. `ok_pw = await asyncio.to_thread(verify_password, password, 해시)` — 사용자 이름이 틀려도 **항상** 실행한다(시간 차를 없앤다). 동시에 도는 검증은 `asyncio.Semaphore(2)`로 묶는다(호출당 메모리 약 32 MiB). `ok_user = hmac.compare_digest(username.encode(), DASHBOARD_ADMIN_USERNAME.encode())`.
4. 실패(`not (ok_user and ok_pw)`): `until = throttle.record_failure(ip)`. 한 트랜잭션으로 감사 행 `login`/`denied`를 쓰고, `until`이 있으면 `login_lockout`/`denied` 행도 쓴다. 응답은 사유와 무관하게 같은 401 `unauthenticated`. **입력한 사용자 이름은 맞지 않으면 어디에도 남기지 않는다**(비밀번호를 이름 칸에 친 경우를 막는다).
5. 성공: `throttle.record_success(ip)`. `sid`를 만들고 `AuthSession(sid=sid_hash, username=관리자 이름, created_at, expires_at, ip, user_agent=앞 200자)`. 한 트랜잭션(옵션 없음. 6.6절): `audit.create_session(tx, session)` + 감사 행 `login`/`ok`. `DuplicateKeyError`면 `sid`를 새로 뽑아 한 번 더 한다.
6. 경로 함수가 `set_cookie` 후 `SessionOut`을 돌려준다. 이미 있던 다른 세션은 건드리지 않는다(탭·기기 여러 개 허용).

비밀번호, `sid`, 쿠키 값, CSRF 토큰은 로그·감사·오류 응답에 넣지 않는다.

### 7.5 세션·로그아웃·메타·감사 행

- `GET /api/auth/session`: `SessionOut(username, csrf_token=auth.csrf_token(Cookie 헤더), created_at, expires_at, profile)`. 세션이 없으면 미들웨어가 401을 낸다(SPA는 이것으로 로그인 여부를 안다).
- `POST /api/auth/logout`: 한 트랜잭션으로 `audit.revoke_session(tx, session.sid, wall_now())` + 감사 행 `logout`/`ok`. 이어서 `hub.close_session(session.sid)`(그 세션의 스트림에 `bye {reason: "session_expired"}`), `clear_cookie`, `OkOut(ok=True)`. 행을 지우지 않고 폐기 시각을 남긴다(아키텍처 13.3절. 행은 보존 정리가 지운다).
- `GET /api/meta`: `MetaOut(profile=settings.profile, env=settings.kiwoom_env, trading_mode=settings.trading_mode, build_id=settings.app_git_sha, contract_version=CONTRACT_VERSION)`.

api가 쓰는 감사 행(AuditWatcher W3-08과의 인터페이스 [A-OP-03]). 공통: `at = wall_now()`, `source = CommandSource.DASHBOARD`, `ip`, `user_agent`.

| `action` | `outcome` | `actor` | `detail` | AuditWatcher가 만드는 이벤트 |
|---|---|---|---|---|
| `login` | `ok` | `dashboard:<관리자>` | `{"username_matched": true}` | `security.dashboard_login`(`username` = `actor`의 접미사, `ok = true`, `ip`) |
| `login` | `denied` | 이름이 맞으면 `dashboard:<관리자>`, 아니면 `dashboard:unknown` | `{"username_matched": bool}` | `security.dashboard_login`(`ok = false`) |
| `login_lockout` | `denied` | `dashboard:unknown` | `{"until": "<27자 UTC>"}` | `security.dashboard_lockout`(`ip`, `until`) |
| `logout` | `ok` | `dashboard:<관리자>` | `{}` | 없음 |
| `command:<type>` | `ok` | `dashboard:<관리자>` | `{}`(`target`, `command_id`는 열) | 없음(`command.*` 이벤트는 디스패처가 낸다) |

## 8. 스트림 (W2-23: `api/sse.py`)

### 8.1 `TraderClockView`

```python
TRADER_COMPONENT: Final = "trader"                      # [A-OP-02]
DEFAULT_STALE_AFTER_S: Final = 15
def quote_is_stale(quote: Quote, now: datetime, stale_after_s: int) -> bool     # (now − quote.received_at) > stale_after_s [A-MD-02]
class TraderClockView:                                  # deps.TraderClock을 만족한다
    def __init__(self, *, wall: WallClock, env: KiwoomEnv, stale_s: int, local_clock: Clock | None = None) -> None
    def observe(self, heartbeats: Sequence[Heartbeat]) -> None
    def mark_sim_finished(self) -> None
    def now(self) -> datetime;  def kind(self) -> ClockKind;  def speed(self) -> Decimal | None
    def liveness(self) -> TickTraderOut;  def available(self) -> bool
```

- `observe`가 고르는 행: `component == TRADER_COMPONENT`. 없으면 `process is ProcessKind.TRADER`인 행 가운데 `wall_at`이 가장 최근인 것. 그것도 없으면 "없음".
- `age_s = max(0, floor(wall_now − hb.wall_at))`, `stale = age_s > stale_s`(`stale_s` = `CONTROL_HEARTBEAT_STALE_S`).

| 조건(위에서부터) | `liveness().status` | `detail` |
|---|---|---|
| `mark_sim_finished()`가 불렸다 | 행의 `status`(없으면 `stopped`) | `"sim_finished"` |
| 행 없음 | `down` | `"no_heartbeat"` |
| `stale` | `down` | `"stale"` |
| 그 밖 | 행의 `status` | `null` |

`available()` = 행이 있고, `stale`이 아니고, `status in {STARTING, OK, DEGRADED}`(6.4절 5단계가 쓴다).

| 경우 | `now()` | `kind()` / `speed()` |
|---|---|---|
| `local_clock`이 있다(`dev`, `sim day --serve`) | `local_clock.now()` | 행의 `clock_kind`·`clock_speed`(행이 없으면 `SYSTEM`, `None`) |
| `env`가 `mock`·`prod`, 또는 행이 없거나 행의 `clock_kind`가 `SYSTEM` | `wall.wall_now()` | `SYSTEM` / `None` |
| `sim`, 행에 `clock_speed`가 있다 | `hb.clock_now + min(wall_now − hb.wall_at, stale_s초) × clock_speed` | 행의 값 |
| `sim`, `VIRTUAL`인데 `clock_speed`가 없다 | `hb.clock_now`(멈춘 값) | `VIRTUAL` / `None` |

### 8.2 `EventTailer`와 `StreamHub`

```python
class EventTailer:                                      # 꼬리 전용 읽기 연결의 저장소를 받는다
    def __init__(self, events: EventRepo, marketdata: MarketDataRepo) -> None
    async def max_event_id(self) -> int                                          # events.bounds()[1]
    async def events_after(self, after_id: int, limit: int = 500) -> tuple[EventRecord, ...]
    async def replay(self, after_id: int, upto_id: int, max_rows: int) -> tuple[EventRecord, ...] | None
    async def quotes(self) -> tuple[Quote, ...]                                  # quotes_since(rev). rev를 스스로 전진시킨다
    async def has_event(self, event_type: str) -> bool                           # events.page(EventFilter(types=(event_type,)), None, 1)

class StreamHub:                                        # deps.StreamHubPort를 만족한다
    def __init__(self, *, settings: ApiSettings, tailer: EventTailer, heartbeats: HeartbeatRepo,
                 trading_state: TradingStateRepo, kv: KvRepo, calendar: MarketCalendarPort,
                 trader_clock: TraderClockView, wall: WallClock) -> None
    async def prime(self) -> None
    async def run(self) -> None                         # Supervisor 태스크 "api.stream_hub"
    async def poll_events(self) -> int;  async def poll_quotes(self) -> int;  async def emit_tick(self) -> None
    def stream(self, *, session: AuthSession | None, last_event_id: str | None) -> AsyncIterator[ServerSentEvent]
    def close_session(self, sid: str) -> int
    async def close(self) -> None
    def stats(self) -> StreamStatsOut

router = APIRouter(prefix="/api")
@router.get("/stream", response_class=EventSourceResponse)
async def stream(request: Request, last_event_id: Annotated[str | None, Query(max_length=64)] = None) -> AsyncIterator[ServerSentEvent]:
    header = request.headers.get("last-event-id")
    frames = request.app.state.hub.stream(session=request.state.session, last_event_id=header or last_event_id)
    async with contextlib.aclosing(frames):          # 바깥 생성기가 닫히면 허브 생성기의 finally가 곧바로 돈다
        async for item in frames:
            yield item
```

허브의 상태: `epoch: str`, `cursor: int`(구독자에게 마지막으로 낸 `events.id`), `closed: bool`, `subs: set[_Subscription]`(발행 대상이자 한도의 기준), `open_streams: int`(8.4절 4단계에 들어가 `finally`에 닿지 않은 생성기 수), `_sent: dict[str, tuple[Quote, bool]]`(종목별 마지막으로 낸 시세와 `stale`), `stale_after_s: int`, 통계 카운터. `_Subscription`(`slots=True, eq=False`): `session: AuthSession`, `queue: asyncio.Queue[ServerSentEvent | None]`(`maxsize=API_SSE_QUEUE_SIZE`), `closing: ByeReason | None`.

`prime()`(lifespan 시작에서 한 번. 멱등): 맨 먼저 `await calendar.reload()`를 부른다. `MarketCalendar`는 생성자에서 아무것도 읽지 않으므로 이 호출이 없으면 `phase`와 `session`이 계속 `null`이다. `StorageError`면 경고 로그(`event = "calendar_reload_failed"`)만 남기고 계속한다 — 캘린더를 못 읽었다고 api가 뜨지 않으면 안 되고, 8.3절의 틱이 다시 읽는다. `ApiDeps.calendar`는 허브의 `calendar`와 같은 객체라서 경로들도 이 적재로 답한다 [A-OP-05]. 이어서 `epoch = await kv.get(*KV_META_STREAM_EPOCH)`(문자열이 아니면 `ContractError` — 마이그레이션된 원장에는 반드시 있다 [A-ST-05]), `cursor = await tailer.max_event_id()`, `await tailer.quotes()`의 결과로 `_sent`를 채우되 **내보내지 않는다**, `stale_after_s` = `kv.get(*KV_SYSTEM_CONFIG)`의 `values["MARKETDATA_STALE_AFTER_S"]`(없으면 `DEFAULT_STALE_AFTER_S`), `await tailer.has_event(SimFinished.EVENT_TYPE)`이면 `trader_clock.mark_sim_finished()`. `stats()`는 동기이고 원장을 읽지 않는다 — `/api/system/status`와 api heartbeat 행의 `detail.sse_connections`(조립 루트의 탐침, `ops.md` 3.4.2절)가 쓴다.

lifespan이 부르는 것은 `prime()`뿐이다. `run()`은 수명주기가 띄운다(`ApiLifecycle.start()`, `ops.md` 9.2절). 그러므로 서버 없이 앱만 구동하면 `hello`와 재생까지만 나오고 새 이벤트와 틱은 나오지 않는다 — 그것까지 보려는 테스트는 `ApiApp.hub_run`을 자기 태스크로 함께 돌린다 [A-TK-04].

프레임 인코딩: 지속 이벤트는 `ServerSentEvent(raw_data=EventOut.of(rec).model_dump_json(), id=f"{epoch}-{rec.id}")`를 **이벤트당 한 번** 만들어 모든 구독자가 공유한다. 이름 있는 프레임은 `ServerSentEvent(event=이름, raw_data=frame.model_dump_json())`이고 `id:`가 없다(브라우저의 마지막 id가 바뀌지 않는다). `retry:`는 보내지 않는다. 한 프레임의 `data:`는 한 줄이다.

### 8.3 루프 (`run()`)

`run()`은 `prime()`이 안 됐으면 먼저 하고, 함수 안의 `asyncio.TaskGroup`으로 세 루프를 돌린다(장수 태스크는 `Supervisor.spawn("api.stream_hub", hub.run)` 하나다 [A-OP-01]). 대기는 `asyncio.sleep`이다(6.1절). 구독자가 없어도 돈다(커서와 시계 뷰를 최신으로 둔다). `close()` 뒤에는 세 루프가 끝나고 `run()`은 취소될 때까지 대기한다(정상 반환을 "죽음"으로 보는 감독자에게 재시작되지 않게 한다).

| 루프 | 주기 | 한 바퀴 |
|---|---|---|
| 이벤트 | `CONTROL_EVENT_TAIL_INTERVAL_S`(0.25) | `poll_events()` |
| 시세 | `CONTROL_QUOTE_TAIL_INTERVAL_S`(1.0) | `poll_quotes()` |
| 틱 | `API_SSE_TICK_INTERVAL_S`(1.0, 실제 시간) | `emit_tick()` |

`poll_events()`:

1. `rows = await tailer.events_after(cursor, 500)`.
2. **`await` 없이** 행마다: 프레임을 만들고 `cursor = row.id`로 올린 뒤 모든 구독자(`tuple(subs)`)의 큐에 `put_nowait`. `QueueFull`이면 그 구독을 `TOO_SLOW`로 닫는다(8.4절의 "닫기". 지속 이벤트는 버리지 않고 느린 소비자를 끊는다).
3. 발행이 끝난 뒤 부수 효과: `rows`에 `CalendarChanged.EVENT_TYPE`이 있으면 `await calendar.reload()`(실패는 기록만), `SimFinished.EVENT_TYPE`이 있으면 `trader_clock.mark_sim_finished()`.
4. `len(rows) == 500`이면 쉬지 않고 1로(한 번에 최대 20바퀴).

2단계가 동기 구간이어야 하는 이유: 구독 등록(8.4절 4단계)이 `cursor`를 읽는 순간과 발행 사이에 다른 코루틴이 끼면 재생 구간과 라이브 구간이 겹치거나 빈다. `events.id`는 커밋 순서이고 작성자가 trader 하나라서 id 순서로 따라가면 빠지는 행이 없다.

`poll_quotes()`: `quotes = await tailer.quotes()`, `now = trader_clock.now()`. 보낼 항목 = 이번에 바뀐 종목 + `_sent`에 있는 종목 가운데 `quote_is_stale(…)`의 값이 마지막으로 보낸 값과 달라진 것. 비어 있지 않으면 종목 코드순의 `QuoteFrame` 하나를 **손실 허용**으로 발행하고 `_sent`를 고친다. `QuoteItem.last = Quote.price`, `bid1 = ask1 = None`(14절의 한계 1).

`emit_tick()`:

1. `trader_clock.observe(await heartbeats.all())`, `ts = await trading_state.load()`.
2. `now = trader_clock.now()`, `trade_date = trade_date_of(now)`, `phase = calendar.phase(now)`(`CalendarMissing`이면 `None`).
3. `TickFrame(now, clock_kind, clock_speed, trade_date, phase, last_event_id=cursor, trader=trader_clock.liveness(), trading_state=ts와 같은 state·version 또는 None)`을 손실 허용으로 발행한다.
4. `wall_now() >= sub.session.expires_at`인 구독을 `SESSION_EXPIRED`로 닫는다.
5. 60바퀴마다 `stale_after_s`를 다시 읽고 `await calendar.reload()`를 부른다(`StorageError`는 기록만 하고 이전 캘린더를 그대로 쓴다). 캘린더 변경 이벤트가 알려 주지 않는 세 경우를 이것이 따라잡는다: `prime()`의 적재 실패, api보다 늦게 쓰인 kv `system/config`(세션 정책 값 [A-MD-01]), `kiwoom-agent calendar import`.

손실 허용 발행: 큐가 절반 이상 찼으면(`qsize() >= maxsize // 2`) 그 구독자에게는 건너뛴다(`dropped_lossy += 1`). `too_slow`를 일으키지 않는다. 원장 읽기가 `LedgerUnavailableError`를 내면 그 바퀴를 건너뛰고(틱은 마지막으로 본 값으로 계속 낸다 — heartbeat 나이가 늘어 `stale`로 바뀐다) 1초 쉰다. 쉬는 곳은 `run()`의 루프뿐이다: `poll_events()`·`poll_quotes()`·`emit_tick()`은 스스로 기다리지 않으므로 테스트가 직접 여러 번 부를 수 있다. 그 밖의 예외는 올려서 `run()`을 끝낸다(감독자가 백오프 재시작).

### 8.4 연결 (`stream()` 생성기)

생성기 안에서는 예외를 올리지 않는다. 거절도 HTTP 200에 `bye` 한 프레임이다.

1. `session is None` → `bye {session_expired}` 후 끝. `closed` → `bye {shutdown}` 후 끝.
2. `len(subs) >= API_SSE_MAX_CONNECTIONS` 또는 같은 `session.sid`의 구독 수 `>= API_SSE_MAX_PER_SESSION` → `bye {too_many_streams}` 후 끝.
3. 재개 값 `v` = `last_event_id`(헤더가 비어 있지 않으면 헤더, 아니면 질의). 형식 `^([0-9a-f]{8})-([0-9]{1,18})$`.
4. **`await` 없이** 구독을 `subs`에 넣고 `open_streams += 1`, `c0 = cursor`를 잡는다. 이 순간부터 `id > c0`인 이벤트가 큐에 쌓인다.
5. 아래 표로 첫 프레임들을 정한다. `hello`는 언제나 첫 프레임이고 `last_event_id = c0`이다.
6. 라이브 루프: `closing`이 걸려 있으면 `bye {closing}`을 내고 끝. 아니면 `item = await queue.get()`. `None`(깨우기 표시)이면 다시 돈다. 아니면 `yield item`.
7. `finally`(4단계부터 감싼 `try`의 것): `subs.discard(sub)`, `open_streams -= 1`. 클라이언트가 끊으면 FastAPI가 생성기를 취소하고 이 블록이 돈다(확인함).

| `v` | 조건 | `hello` 뒤의 프레임 |
|---|---|---|
| 없음 | — | 바로 라이브(`replay_count = 0`) |
| 형식 오류 | — | `reset {bad_last_event_id}` → 라이브 |
| `e-n` | `e != epoch` | `reset {epoch_changed}` → 라이브 |
| `e-n` | `n > c0` | `reset {ahead_of_server}` → 라이브 |
| `e-n` | `n == c0` | 바로 라이브 |
| `e-n` | `n < c0`, 재생 불가 | `reset {too_far_behind}` → 라이브 |
| `e-n` | `n < c0`, 재생 가능 | 이벤트 `k`개(`n < id <= c0`, id 오름차순) → 라이브. `hello.replay_count = k` |

재생 판단: `rows = await tailer.replay(n, c0, API_SSE_REPLAY_MAX)`. `replay`는 `events.after(pos, 500)`을 이어 읽으며 `id <= c0`인 행을 모으고, `id > c0`인 행을 만나거나 500개 미만이 오면 멈춘다. 모은 수가 `max_rows`를 넘으면 `None`. 또 `min_id, _ = await events.bounds()`에서 `min_id > n + 1`이면(보존 정리로 중간이 지워졌다) `None`. `None`이 "재생 불가"다. `reset`의 필드는 `reason`, `stream_epoch = epoch`, `last_event_id = c0`이고, 클라이언트는 캐시를 버리고 다시 조회한 뒤 `c0`부터 이어 간다. 재생을 읽는 동안 들어온 라이브 이벤트는 큐에 있으므로 중복도 누락도 없다.

닫기(`_close_sub(sub, reason)`, 동기): `sub.closing = reason` → `subs.discard(sub)`(그 순간부터 발행받지 않고 한도에 세지 않는다 — 전송이 막힌 연결이 자리를 붙잡지 못한다) → `put_nowait(None)`으로 깨운다(`QueueFull`은 무시 — 큐가 차 있으면 생성기는 `get()`에서 자고 있지 않다). 생성기는 다음에 돌 때 큐에 남은 프레임을 버리고 `bye`를 낸다.

### 8.5 한도·기본값

| 설정 | 기본 | 쓰임 |
|---|---|---|
| `API_SSE_MAX_CONNECTIONS` / `API_SSE_MAX_PER_SESSION` | 16 / 4 | 8.4절 2단계 |
| `API_SSE_QUEUE_SIZE` | 1000 | 구독별 큐. 손실 허용 프레임은 절반부터 건너뛴다 |
| `API_SSE_REPLAY_MAX` | 2000 | 재생 상한 |
| `API_SSE_TICK_INTERVAL_S` | 1.0 | 틱 주기. FastAPI의 15초 `: ping`은 틱 때문에 평소에 나오지 않는다(의존하지 않는다) |
| `CONTROL_EVENT_TAIL_INTERVAL_S` / `CONTROL_QUOTE_TAIL_INTERVAL_S` | 0.25 / 1.0 | 꼬리 주기 |
| `CONTROL_HEARTBEAT_STALE_S` | 20 | `stale` 판단, 외삽 상한 |
| `HUB_CLOSE_WAIT_S`(모듈 상수) | 1.5 | `close()`가 구독 종료를 기다리는 시간 |

### 8.6 `close()`와 `close_session()`

`close()`(A2. 멱등): `closed = True` → 모든 구독을 `SHUTDOWN`으로 닫는다 → `open_streams == 0`이 될 때까지 `asyncio.sleep(0.05)`로 최대 `HUB_CLOSE_WAIT_S` 기다린다 → 반환(남은 연결은 uvicorn이 끊는다). `close_session(sid)`: `session.sid == sid`인 구독을 `SESSION_EXPIRED`로 닫고 개수를 돌려준다. `stats().connections = len(subs)`.

## 9. 경로 구현 규칙 (W3-19, W3-20)

### 9.1 공통

- 읽기 경로의 틀: `deps = get_deps(request)` → 포트·읽기 모델 호출 → `XOut.of(...)` 반환(반환 타입을 선언한다. `JSONResponse`를 직접 만들지 않는다 — `Decimal`이 문자열로 나가게 한다). 없는 엔티티는 `raise ApiError(ErrorCode.NOT_FOUND, details={"kind": …, "key": …})`.
- 명령 경로의 틀은 한 줄이다. 명령 타입은 글자로 쓰지 않고 payload 클래스의 `COMMAND_TYPE`을 쓴다:

```python
return await submit_command(request, OrderCancel.COMMAND_TYPE, {"order_id": order_id}, body.expect,
                            idempotency_key, target=f"order:{order_id}")
```

- `target`: `order:<id>`, `symbol:<종목>`(청산·차단·해제·종목 flatten), `approval:<approval_id>`, `setting:<key>`, `calendar:<date>`, `job:<job_id>`, `diff:<id>`, 그 밖은 `None`.
- "현재 거래일" = `trade_date_of(deps.trader_clock.now())`. "now" = `deps.trader_clock.now()`. 경로가 시계 뷰를 쓰기 전에 `await refresh_trader(deps)`를 부를 필요는 없다(허브의 틱 루프가 1초마다 갱신한다). `trader` 필드를 내보내는 경로(개요, 제어 상태, 시스템 상태)만 부른다.
- 범위·조합 오류는 `ApiError(ErrorCode.VALIDATION_ERROR, details={"fields": [{"loc": "query.from", "type": "range_too_wide"}]})` 꼴로 낸다. 직접 정한 `type` 값: `range_too_wide`, `range_inverted`, `conflict`(같이 줄 수 없는 매개변수), `too_many`, `confirm_mismatch`.
- 종목명은 `await get_names(request).many(symbols)`로 한 번에 받는다.
- 유효 설정값: `cfg = await effective_config(deps)`. 런타임 키는 `kv.runtime_settings()`의 행이 있으면 그 값이 우선이다.
- 응답에 비밀이 들어갈 경로는 없다: 설정은 `redacted_summary` 결과만, 브로커 호출 본문은 저장 시점에 가려진 것만 [A-BR-02], 알림은 `chat_id`를 뺀다.

### 9.2 개요·포지션 (W3-19)

`get_overview`가 읽는 것: `refresh_trader`, `trading_state.load()`, `account.latest_equity()`, `account.first_equity(d)`, `account.latest_snapshot()`, `rm.day_counters(d, now)`, `runs.day_runs(d)`의 마지막 것(+ `rm.decision_briefs`), `account.latest_reconcile()`, `llm_calls.spend_usd_micros(d)`, `calendar.phase(now)`(`CalendarMissing`이면 `None`). `day_start_equity_krw = first.equity_krw`, `day_pnl_krw = latest.equity_krw − first.equity_krw`, `day_pnl_pct = pct_change(latest, first)`(`first > 0`일 때). 둘 중 하나가 없으면 셋 다 `null`.

`list_positions`: `positions.open_positions()`(`include_closed`면 `all()`), `marketdata.latest_quotes(symbols)`, `positions.live_plans()`(→ `position_id`로 대응), `account.active_blocks()`(`block.active(now)`인 것만), `orders.live()`(→ 종목별 `live_order_id`). 파생: `last_price = quote.price`, `last_price_at = quote.at`, `quote_stale = quote_is_stale(quote, now, stale_after_s)`, `eval_krw = last_price × qty`, `unrealized_pnl_krw = eval_krw − cost_basis_krw`, `unrealized_pnl_pct = pct_change(eval_krw, cost_basis_krw)`(`cost_basis_krw > 0`일 때). 시세가 없으면 다섯 값 모두 `null`. 이 값은 매도 비용을 빼기 전의 **표시값**이고, 계좌 단위의 권위 있는 수치는 `EquityPointOut`이다.

### 9.3 승인 (W3-19)

`remaining_s = max(0, floor((expires_at − now).total_seconds()))`(`status == pending`일 때만, 아니면 `null`). 기준 시각이 trader의 시계라서 가상·배속 실행에서도 맞다. 판정 요청은 명령만 넣는다 — 이미 닫힌 승인이면 trader가 `rejected(precondition_failed)`로 끝낸다.

### 9.4 세션 (W3-20)

`get_market_session`: `now`, `kind`, `speed`는 `deps.trader_clock`, `d = trade_date_of(now)`. `phase = calendar.phase(now)`, `day = calendar.day(d)`, `session = calendar.session(d)`(휴장일이면 `null`), `next_open_day`, `prev_open_day`, `coverage_days_left(d)`. 캘린더 호출 가운데 `CalendarMissing`을 내는 것은 각각 `null`로 둔다(전체를 실패시키지 않는다). `open_confirmed = await kv.get(*KV_MARKET_OPEN_CONFIRMED)`. api의 `deps.calendar`가 trader와 같은 세션 정책 값으로 만들어졌다는 것은 가정이다 [A-MD-01].

### 9.5 제어·리스크·설정 (W3-20)

`get_control_state`: `rec = await trading_state.load()`, `await refresh_trader(deps)`.

- `rec is None`(새 원장): `state = null`, `version = 0`, `allowed_actions = (kill, pause)`, `permits_* = false`.
- `allowed_actions`(이 순서로 검사해 담는다): `(kill, TradingTrigger.KILL, StateReason.OPERATOR_KILL)`, `(pause, PAUSE, None)`, `(resume, RESUME, None)`, `(reset, RESET, None)` 각각에 대해 `trigger in allowed_triggers(rec.state)`이고 `plan_trading_change(rec.state, frozenset(rec.reasons), rec.prev_state, trigger, reason).changed`가 참이면 담는다(`IllegalTransition`은 "담지 않음"). `flatten`은 `rec.permits(IntentPurpose.EXIT_MANUAL)`일 때 담는다.
- `permits_entries = rec.permits(IntentPurpose.ENTRY)`, `permits_exits = rec.permits(IntentPurpose.EXIT_MANUAL)`, `permits_cancel = rec.permits_cancel()`. `reasons`는 `REASON_RULES[r]`로 채운다(`auto_release`는 값 문자열 또는 `null`).
- `allowed_actions`는 버튼을 켜고 끄는 **힌트**다. 판정은 trader가 하고, trader가 죽어 있어도 `kill`·`pause`는 받는다.

`get_risk_status`: `latest = account.latest_equity()`, `first = account.first_equity(d)`, `peak = account.peak_equity_krw()`, `counts = rm.day_counters(d, now)`, `canary = kv.get(*KV_RISK_CANARY)`. `day_pnl_*`는 9.2절과 같다. `drawdown_pct = max(0, −pct_change(equity, peak))`(`peak > 0`), `exposure_pct = pct_of(exposure_krw, equity_krw)`(`equity_krw > 0`). 한도 행(이 순서):

| `key` | `used` | `limit`의 설정 이름(`setting`) | `unit` |
|---|---|---|---|
| `daily_loss` | `max(0, −day_pnl_pct)` | `RISK_DAILY_LOSS_LIMIT_PCT` | `%` |
| `drawdown` | `drawdown_pct` | `RISK_MAX_DRAWDOWN_PCT` | `%` |
| `entries` | `counts.entries_today` | `RISK_MAX_ENTRIES_PER_DAY` | `회` |
| `entry_orders` | `counts.entry_orders_today` | `RISK_MAX_ENTRY_ORDERS_PER_DAY` | `회` |
| `positions` | `counts.open_positions` | `RISK_MAX_POSITIONS` | `개` |
| `gross_exposure` | `exposure_pct` | `RISK_MAX_GROSS_EXPOSURE_PCT` | `%` |

`used`·`limit`는 십진 문자열(`decimal_to_text` 또는 `str(int)`), 모르면 `null`. `breached = used >= limit`(둘 다 있을 때, 아니면 `null`). `label_ko`는 모듈 상수 표. 이 화면은 **표시용**이다 — 한도 판정과 `HALTED` 전이는 trader의 리스크 엔진만 한다(`risk.md`) [A-RK-01].

`get_runtime_settings`: `rows = {r.key: r for r in await kv.runtime_settings()}`, `cfg = await effective_config(deps)`. `RUNTIME_SETTING_SPECS`의 키마다: `value = rows[k].value`(행이 있으면) 또는 `cfg.values.get(k)`(없으면 `null`), `source = SettingSource.RUNTIME`(행이 있으면) 또는 `cfg.sources.get(k)`, `version = rows[k].version` 또는 0, `updated_at`·`updated_by`는 행의 값. 명세 필드는 `RuntimeSettingSpec`에서 옮긴다(`kind`·`looser_is`는 값 문자열, `minimum`·`maximum`은 십진 문자열).

`set_runtime_setting`:

1. `key not in RUNTIME_SETTING_SPECS` → 404.
2. `new = normalize_runtime_value(key, body.value)`(`ConfigError` → 422).
3. 현재 값 `cur`을 위 규칙으로 얻어 `normalize_runtime_value(key, cur)`. 얻지 못하거나 정규화에 실패하면 "모름".
4. `loosening = True`(모름) 또는 `is_loosening(key, cur, new)`.
5. `submit_command(request, SettingsSet.COMMAND_TYPE, {"key": key, "value": new, "expect_version": body.expect.version}, body.expect, idempotency_key, target=f"setting:{key}", confirm_profile=body.confirm_profile, require_confirm=loosening)`.

`resume_trading`·`reset_trading`은 `require_confirm=True`로 부른다. `prod`에서 느슨해지는 변경을 막는 것은 trader 처리기다.

### 9.6 활동·시스템 (W3-20)

`list_events` — 두 방식:

| 방식 | 조건 | 동작 |
|---|---|---|
| 앞으로(따라잡기) | `after_id`가 있다(`cursor`와 같이 주면 422 `conflict`) | `rows = events.after(after_id, limit, topics=topics)` → `types`·`severity`·`symbol`·`subject`·`correlation`·`trade_date`를 메모리에서 거른다. `items`는 id 오름차순, `next_cursor = null`, `last_id = rows[-1].id`(거르기 전 기준. 비었으면 `after_id`). 클라이언트는 `last_id`로 이어 부른다 |
| 뒤로(목록) | 그 밖 | `events.page(EventFilter(topics, types, min_severity=severity, symbol, subject, correlation, trade_date), cursor, limit)`. 최신부터. `last_id = items[0].id`(비었으면 0) |

`download_artifact`(유일한 비-JSON 응답):

1. `art = await ops.artifact(id)`. 없거나 `deleted_at`이 있거나 `art.kind not in DOWNLOADABLE_KINDS`(`EXPORT_MD`, `EXPORT_CSV`, `DAILY_REPORT_MD`, `CONFORMANCE_JSONL`) → 404. 백업은 내려받을 수 없다(원장 전체가 들어 있다).
2. 후보는 `(settings.data_dir / art.rel_path).resolve()`(core `Artifact`의 정의 [A-NR-01]), 그다음 `(settings.profile_dir / art.rel_path).resolve()`. `settings.profile_dir.resolve()` 아래에 있고 `is_file()`인 첫 후보를 쓴다. 없으면 404(다른 프로필·경로 탈출 방지).
3. `FileResponse(path, media_type=…, filename=path.name, content_disposition_type="attachment")`. 미디어 타입: md → `text/markdown; charset=utf-8`, csv → `text/csv; charset=utf-8`, jsonl → `application/x-ndjson`.

`get_system_status`: `refresh_trader`, `heartbeats.all()`(`age_s`·`stale`은 8.1절의 식), `ClockOut`은 시계 뷰, `stream = deps.hub.stats()`, `broker_limits = kv.get(*KV_BROKER_LEARNED_LIMITS)`, `llm_breaker = kv.get(*KV_LLM_BREAKER)`, `canary`, `open_confirmed`, `account_masked` = `kv.get(*KV_META_ACCOUNT)`가 dict이고 문자열 `masked`가 있으면 그 값(아니면 `null`. 지문은 내보내지 않는다). 디스크·시계 오차·안전 모드·브로커 스트림 상태는 trader가 heartbeat `detail`에 쓴 것을 `heartbeats[].detail`로 그대로 보여 준다(모양은 `ops.md`) [A-OP-02].

`get_system_config`: `api` = `setting_catalogue()`에서 `ProcessKind.API in info.services`인 항목에 `redacted_summary(settings)`·`setting_sources(settings)`를 붙인 것. `trader` = `ProcessKind.TRADER in info.services`인 항목에 `cfg.values`·`cfg.sources`를 붙인 것(`cfg`가 없으면 값·출처가 `null`). 비밀은 `redacted_summary`가 이미 `"***"` 또는 `null`로 바꿨다 — 그 밖의 가공을 하지 않는다.

`list_jobs`: `plan = await kv.get(*KV_SCHEDULER_PLAN)`. `plan`이 `ops.md` 4.1.3절의 모양(`trade_date`, `slots: [{job_id, due, run_key}]`)이고 `trade_date`가 현재 거래일이면 [A-OP-04] 슬롯마다 `JobOut(job_id, due, run_key, manual_allowed=job_id in MANUAL_JOB_IDS, run=실행 기록)`. 실행 기록은 `ops.job_runs(d)`를 `run_key`로 대응시키고, 계획에 없는 실행(수동·따라잡기)은 `due = null`인 행으로 뒤에 붙인다. `plan`이 없거나 모양·날짜가 다르면 `plan_published = false`로 두고 실행 기록만 낸다(실패시키지 않는다).

`get_wire_assumptions`: 스위치 목록 = `setting_catalogue()`에서 이름이 `settings.WIRE_PREFIX`로 시작하는 항목(설명·타입은 카탈로그). `WireSwitchOut.name`은 접두사를 뗀 스위치 이름이다(core `wire_switch_overrides()`와 같은 규칙). 값 = `kv.get(*KV_BROKER_WIRE_SWITCHES)`의 그 이름 [A-BR-01](`source = null`), 없으면 `cfg.values`의 설정 이름(`source`도 `cfg`에서), 그것도 없으면 `null`. kv에만 있는 이름은 설명이 빈 행으로 뒤에 붙인다. `suggested_value`는 최신 적합성 실행의 결과 가운데 `suggested_switch`(접두사가 있으면 떼고 비교)가 `name`과 같은 것의 값. 이 경로와 `list_broker_calls`는 키움 와이어 이름을 **데이터로만** 내보낸다 — api 코드에는 와이어 글자가 없다.

## 10. OpenAPI·타입·SSE 픽스처 (W0-05)

### 10.1 `api/openapi.py`

```python
OPENAPI_TITLE: Final = "kiwoom-agent API"
def new_fastapi(*, docs_enabled: bool = False,
                lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None) -> FastAPI
def include_contract_routes(app: FastAPI) -> None      # health_router, routes_auth, sse, routes_trading, routes_agent, routes_market, routes_control, routes_system
def contract_app() -> FastAPI                          # new_fastapi() + include_contract_routes(). 설정·원장이 필요 없다
def build_openapi(app: FastAPI | None = None) -> dict[str, Any]
def render_openapi(schema: Mapping[str, Any] | None = None) -> str
def write_openapi(path: Path) -> bool                  # 내용이 바뀌었으면 True
def check_openapi(path: Path) -> bool                  # 파일이 최신이면 True
```

- `new_fastapi`: `FastAPI(title=OPENAPI_TITLE, version=CONTRACT_VERSION, docs_url="/api/docs" if docs_enabled else None, redoc_url=None, openapi_url="/api/openapi.json" if docs_enabled else None, generate_unique_id_function=lambda route: route.name, responses=ERROR_RESPONSES, lifespan=lifespan)`. `include_contract_routes`는 순환 import를 피하려고 함수 안에서 라우터를 import한다.
- `schemas.ERROR_RESPONSES = {c: {"model": ErrorOut} for c in (400, 401, 403, 404, 409, 422, 503)}`(앱 수준에 주면 기본 `HTTPValidationError` 스키마가 사라진다), `schemas.COMMAND_RESPONSES = {202: {"model": CommandOut}, 428: {"model": ErrorOut}}`, 로그인 경로는 `responses={429: {"model": ErrorOut}}`를 더한다.
- `build_openapi`: (1) `app = app or contract_app()`. (2) `schema = fastapi.openapi.utils.get_openapi(title=app.title, version=app.version, routes=app.routes)`(캐시하는 `app.openapi()`를 쓰지 않는다). (3) 이름이 `-Input`·`-Output`으로 끝나는 스키마를 원래 이름으로 되돌린다(자기 자신을 가리키는 `JsonPlain`이 요청과 응답 양쪽에 쓰이면 생성기가 둘로 나눈다). (4) `pydantic.json_schema.models_json_schema([(m, "serialization") for m in STREAM_FRAME_MODELS], ref_template="#/components/schemas/{model}")`의 `$defs`를 `components.schemas`에 합친다(스트림 경로의 응답은 일반 `itemSchema`라서 프레임 모델이 스스로 나오지 않는다). (3)과 (4)에서 같은 이름인데 내용이 다르면 `ContractError`. (5) 원소가 자기 자신을 가리키는 배열(`JsonPlain`)의 `items`를 `{}`로 비운다(그대로 두면 생성된 TypeScript 타입이 순환 참조로 `any`가 되어 payload를 읽는 코드의 검사가 꺼진다). (6) 돌려준다.
- `render_openapi`: `json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"`. 이 저장소에서 두 번 연달아 만든 결과가 바이트 단위로 같음을 확인했다. 결정적이기 위한 규칙: 스키마 생성이 설정·환경 변수·시각을 읽지 않는다, 모델·열거형의 선언 순서를 바꾸지 않는다, `description`은 docstring에서만 온다.
- CLI(W4-03 [A-OP-06]): `kiwoom-agent api openapi --out web/openapi.json`은 `write_openapi`, `--check`는 `check_openapi`가 거짓이면 종료 코드 1과 한 줄 안내(`web/openapi.json is out of date; run: kiwoom-agent api openapi --out web/openapi.json`).
- 구현 앱과의 일치: `build_openapi(create_app(settings, 대역 deps)) == build_openapi()`를 W2-22 테스트가 단언한다(미들웨어·잡이 경로·SPA는 스키마에 나오지 않는다).

### 10.2 타입 생성 (`web/tools/openapi-gen/**`, `web/src/api/schema.d.ts`)

`web/tools/openapi-gen/package.json`(이 내용 그대로)과 그 `package-lock.json`, 한 문단짜리 `README.md`를 둔다:

```json
{
  "name": "openapi-gen",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "description": "Isolated generator: openapi-typescript needs the TypeScript 5 JS compiler API, which typescript@7 no longer ships.",
  "dependencies": { "openapi-typescript": "7.13.0", "typescript": "5.9.3" }
}
```

`web/`에서 실행하는 두 명령(프런트엔드의 `web/package.json`이 `gen:api`, `gen:api:check` 스크립트로 같은 줄을 갖는다 [A-FE-01]):

```
npm --prefix tools/openapi-gen ci --no-audit --no-fund && tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts
tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts --check
```

규칙: 잠금 파일은 W0-05가 `npm --prefix tools/openapi-gen install --no-audit --no-fund`로 한 번 만들어 커밋한다(그 뒤로는 `ci`). `--enum`을 주지 않는다(StrEnum은 문자열 리터럴 합집합이 된다). 생성물은 손대지 않고 커밋한다. 프런트엔드는 `paths`, `components["schemas"][…]`, `operations[…]`만 읽고, 스트림 페이로드 타입은 `components["schemas"]["TickFrame"]` 등을 이벤트 이름에 손으로 대응시킨다(INDEX: hand-write SSE payload types (the generator emits `unknown`)). 계약을 바꾸는 순서는 언제나 `schemas.py`·스텁 → `openapi.json` → `schema.d.ts` → 픽스처다.

### 10.3 어긋남 검사

| 검사 | 명령 | 실행 주체 |
|---|---|---|
| `openapi.json`이 스텁과 같다 | `check_openapi(Path("web/openapi.json"))` | `tests/unit/api/test_openapi_contract.py`(W0-05), CI의 `kiwoom-agent api openapi --check` |
| `schema.d.ts`가 `openapi.json`과 같다 | 10.2절의 `--check` 명령 | 프런트엔드 CI [A-FE-01] |
| 픽스처가 모델·허브와 같다 | pytest(10.5절), vitest | W0-05·W2-23 단위 테스트, W5-01 `tests/contract/api/`, W1-08 |
| `command_catalogue.json`이 core와 같다 | `check_command_catalogue(Path("web/src/api/fixtures/command_catalogue.json"))`(10.6절) | `tests/unit/api/test_openapi_contract.py`(W0-05), vitest `commands/catalogue.test.ts`(W1-08) |

### 10.4 `web/src/api/fixtures/sse_contract.json`

최상위: `{"version": 1, "contract_version": "<CONTRACT_VERSION>", "stream_epoch": "5f3a9c1e", "frames": {…}, "scenarios": […]}`(`contract_version`은 여기와 `frames.hello`의 `data`에서 모두 `core.about.CONTRACT_VERSION`의 지금 값이고 10.5절 1번이 단언한다). core의 계약 버전이 오르면 W0-05의 생성물 넷(`openapi.json`, `command_catalogue.json`, `schema.d.ts`, 이 파일)을 같은 변경에서 다시 만든다. 날짜는 거래일 2026-12-23(시각은 UTC)으로 고정한다.

`frames`의 값: `{"event": SSE 이벤트 이름 또는 null, "id": SSE id 또는 null, "model": 모델 이름, "data": 객체, "raw": 와이어 문자열}`. `raw`는 `data`를 그 모델로 검증해 `model_dump_json()`한 것을 `fastapi.sse.format_sse_event(data_str=…, event=…, id=…)`에 넣은 결과와 **바이트 단위로 같아야** 한다(줄 순서 `event:` → `data:` → `id:`, 끝은 빈 줄).

| 키 | `event` / `id` | 내용 |
|---|---|---|
| `event_order_updated` | `null` / `5f3a9c1e-1041` | `EventOut`: `type = "order.updated"`, `topic = "order"`, `severity = "info"`, `subject = "17"`(주 대상의 id 그대로다. `order:` 같은 접두사를 붙이지 않는다 — 아키텍처 6.7절), `symbol = "005930"`, `payload`는 core `OrderUpdated`의 필드 |
| `event_trading_state_changed` | `null` / `5f3a9c1e-1042` | `EventOut`: `type = "trading.state_changed"`, `severity = "warning"`, `payload`는 core `TradingStateChanged`의 필드 |
| `hello` | `hello` / `null` | `HelloFrame`: `last_event_id = 1042`, `replay_count = 0`, `profile = "sim-live"`, `env = "sim"`, `trading_mode = "live"` |
| `tick` | `tick` / `null` | `TickFrame`: `phase = "CONTINUOUS"`, `clock_kind = "system"`, `trader = {"status": "ok", "age_s": 2, "detail": null}`, `trading_state = {"state": "RUNNING", "version": 3}` |
| `tick_trader_down` | `tick` / `null` | `trader = {"status": "down", "age_s": 45, "detail": "stale"}` |
| `tick_sim_finished` | `tick` / `null` | `clock_kind = "virtual"`, `trader.detail = "sim_finished"` |
| `quote` | `quote` / `null` | `QuoteFrame`: 두 종목(하나는 `stale = true`, `bid1`·`ask1`은 `null`) |
| `reset` | `reset` / `null` | `ResetFrame`: `reason = "too_far_behind"`, `last_event_id = 1042` |
| `bye` | `bye` / `null` | `ByeFrame`: `reason = "shutdown"` |

예(`frames.bye`, `frames.event_order_updated`의 `raw`):

```json
{"event": "bye", "id": null, "model": "ByeFrame", "data": {"reason": "shutdown"},
 "raw": "event: bye\ndata: {\"reason\":\"shutdown\"}\n\n"}
"raw": "data: {\"id\":1041,\"ts\":\"2026-12-23T00:10:00.120000Z\",\"type\":\"order.updated\", …}\nid: 5f3a9c1e-1041\n\n"
```

`scenarios`의 원소: `{"name", "given", "then", "client"}`.

- `given`: `session: bool`, `header: str | null`, `query: str | null`, `epoch`(기본 `5f3a9c1e`), `cursor`(기본 1042), `min_id`(기본 1), `replay_max`(기본 2000), `open_streams_total`(기본 0), `open_streams_for_session`(기본 0).
- `then`: 서버가 내는 순서. 원소는 `{"frame": "hello" | "reset" | "bye" | "event" | "tick" | "quote", "data": 부분 일치할 필드, "id": …}` 또는 서버 쪽 사건 `{"action": "publish_event" | "server_close" | "overflow" | "expire_session", …}`.
- `client`: 기대하는 클라이언트 반응 `{"refetch": bool, "resume_from": int | null, "reconnect": "none" | "immediate" | "backoff", "to_login": bool}`.

| `name` | `given`(기본과 다른 것) | `then` | `client` |
|---|---|---|---|
| `fresh` | 헤더·질의 없음 | `hello{replay_count: 0, last_event_id: 1042}` | `resume_from: 1042` |
| `resume_replay` | `header: "5f3a9c1e-1040"` | `hello{replay_count: 2}`, `event` id `…-1041`, `event` id `…-1042` | `refetch: false` |
| `resume_up_to_date` | `header: "5f3a9c1e-1042"` | `hello{replay_count: 0}` | `refetch: false` |
| `header_beats_query` | `header: "5f3a9c1e-1041"`, `query: "5f3a9c1e-1000"` | `hello{replay_count: 1}`, `event` id `…-1042` | — |
| `query_only` | `query: "5f3a9c1e-1040"` | `resume_replay`와 같다 | — |
| `bad_last_event_id` | `header: "abc"` | `hello`, `reset{reason: "bad_last_event_id", last_event_id: 1042}` | `refetch: true`, `resume_from: 1042` |
| `epoch_changed` | `header: "00000000-1040"` | `hello`, `reset{reason: "epoch_changed"}` | `refetch: true` |
| `ahead_of_server` | `header: "5f3a9c1e-2000"` | `hello`, `reset{reason: "ahead_of_server"}` | `refetch: true` |
| `too_far_behind_count` | `header: "5f3a9c1e-10"`, `replay_max: 5` | `hello`, `reset{reason: "too_far_behind"}` | `refetch: true` |
| `too_far_behind_pruned` | `header: "5f3a9c1e-10"`, `min_id: 500` | `hello`, `reset{reason: "too_far_behind"}` | `refetch: true` |
| `live_event_after_hello` | 헤더 없음 | `hello`, `action: publish_event(1043)`, `event` id `…-1043` | `resume_from: 1043` |
| `refused_no_session` | `session: false` | `bye{reason: "session_expired"}` | `to_login: true`, `reconnect: "none"` |
| `refused_too_many` | `open_streams_for_session: 4` | `bye{reason: "too_many_streams"}` | `reconnect: "none"` |
| `bye_shutdown` | — | `hello`, `action: server_close`, `bye{reason: "shutdown"}` | `reconnect: "backoff"` |
| `bye_too_slow` | — | `hello`, `action: overflow`, `bye{reason: "too_slow"}` | `reconnect: "immediate"`(마지막 id로 재개), `refetch: false` |
| `bye_session_expired` | — | `hello`, `action: expire_session`, `bye{reason: "session_expired"}` | `to_login: true`, `reconnect: "none"` |

`client` 열은 프런트엔드 상태 기계의 기대값이다(구현은 `frontend.md`. 워치독 5초처럼 서버가 관여하지 않는 동작은 이 파일에 넣지 않는다).

### 10.5 픽스처를 쓰는 테스트(내용을 여기서 정한다)

1. 프레임: `frames`의 값마다 `data`가 `model`로 검증되고(`extra="forbid"`), 다시 직렬화해 만든 와이어 문자열이 `raw`와 같다. `STREAM_FRAME_MODELS`의 모든 모델과 `ResetReason`·`ByeReason`의 모든 값이 `frames`·`scenarios`에 한 번 이상 나온다. 최상위와 `frames.hello`의 `contract_version`이 `core.about.CONTRACT_VERSION`과 같다.
2. 시나리오: `given`대로 대역 저장소(epoch, 이벤트 id `min_id..cursor`)와 `StreamHub`를 만들고, `then`의 `action`을 허브 호출로 옮겨 가며(`publish_event` → 대역에 행 추가 + `poll_events()`, `server_close` → `close()`, `overflow` → 구독자가 읽지 않는 동안 이벤트 `API_SSE_QUEUE_SIZE + 1`개, `expire_session` → `FakeWallClock` 전진 + `emit_tick()`) `stream()`이 내는 프레임이 `then`과 순서·내용(부분 일치)까지 같음을 단언한다.

1번은 W0-05, 2번은 W2-23의 단위 테스트다. W5-01의 `tests/contract/api/test_sse_contract.py`는 조립된 앱과 실제 원장(kv `meta/stream_epoch`과 `events` 행을 `given`대로 채운다)에서 같은 시나리오를 `AsgiClient.stream`으로 돌린다 [A-TK-04].

### 10.6 `web/src/api/fixtures/command_catalogue.json`

core `commands.describe_commands()`의 출력을 그대로 담은 생성물이다(명령 21종의 `type`, `priority`, `ttl_s`, `timeout_s`, `sources`, `confirm`, `long_running`, `rerun_on_restart`, `restricted_ok`, `risk_increasing`, `description_ko`, `payload_schema`, `result_schema`. `type` 순). W0-05가 만들어 커밋하고, 프런트엔드는 읽기만 한다(`frontend.md` `commands/catalogue.test.ts`가 확인 수준과 위험 방향을 이 파일과 비교한다).

`api/openapi.py`에 세 함수를 더한다(10.1절의 OpenAPI 함수들과 같은 모양):

```python
def render_command_catalogue() -> str                 # json.dumps(describe_commands(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
def write_command_catalogue(path: Path) -> bool        # 내용이 바뀌었으면 True
def check_command_catalogue(path: Path) -> bool        # 파일이 최신이면 True
```

다시 만들기: `python -c "from pathlib import Path; from kiwoom_agent.api.openapi import write_command_catalogue; write_command_catalogue(Path('web/src/api/fixtures/command_catalogue.json'))"`. core의 명령 카탈로그가 바뀌면(동결 파일이라 `docs/requests/`를 거친다) 이 파일도 같은 변경에서 다시 만든다. 검사는 10.3절 표의 넷째 줄이다.

## 11. 장애 처리

| 장애 | 감지 | 대응 | 아키텍처 |
|---|---|---|---|
| 원장 busy·locked, 읽기 실패 | `LedgerUnavailableError` | 503 `ledger_unavailable` + `Retry-After: 1`. 명령 삽입이 실패하면 아무것도 들어가지 않았다 — 클라이언트는 **같은 `Idempotency-Key`로** 다시 보낸다. 허브 루프는 그 바퀴를 건너뛰고 1초 뒤 다시 한다 | F49 |
| 스키마·프로필 불일치 | 조립 루트의 시작 검사, 실행 중에는 `/readyz` | 시작 거부(종료 코드 78). `/readyz`는 503 | F51 |
| api 다운·재시작 | healthcheck, 재시작 정책 | trader는 영향이 없다. 재시작 뒤 세션은 원장에 있어 유지되고, 클라이언트는 `Last-Event-ID`로 재개한다(커서는 `prime()`이 원장에서 다시 잡는다). 로그인 제한 기록은 사라진다 | F53 |
| uvicorn 시작 실패(포트 사용 중, `prime()` 실패) | `SystemExit(3)` | `ApiStartupError` → 수명주기가 종료 코드를 정한다 | F53 |
| trader 다운 중 조작 | heartbeat 나이(`TraderClockView`) | 위험 증가 명령은 503 `trader_unavailable`, 위험 축소 명령은 적재하고 202. `tick.trader.status = "down"` | F54 |
| 명령 중복 제출 | `(source, idempotency_key)` 유일 키 | 같은 내용이면 기존 행(200/202), 다르면 409. 만료는 trader가 `expired`로 끝낸다. 대기 중에 클라이언트가 끊어도 명령은 들어가 있다(같은 키로 다시 보내면 같은 행) | F55 |
| 다른 프로필의 탭 | `expect.profile` | 409 `expectation_failed`. 쿠키 이름에 프로필이 들어 있어 다른 프로필의 세션은 애초에 붙지 않는다 | F56 |
| 느린 스트림 소비자, 연결 상한, 세션 만료, 원장 복원 | 큐 넘침, 구독 수, `expires_at`, epoch | `bye {too_slow \| too_many_streams \| session_expired}`, `reset {epoch_changed \| …}`(8.4절) | F57 |
| 로그인 무차별 대입 | `LoginThrottle` | 429 + 감사 행 `login_lockout` → AuditWatcher가 `security.dashboard_lockout`. 한 IP 뒤에 모두가 있으면 운영자도 잠긴다 — 창이 지나거나 api를 재시작하면 풀린다 | F60 |
| 허브 태스크가 죽음 | Supervisor | 백오프 재시작(`cursor`·구독은 객체에 남아 이어진다). 그동안 프레임이 없어 클라이언트 워치독(5초)이 재연결한다 | 5.7절 |
| 처리 함수의 예기치 않은 예외, 쓰기 가드 위반 | 예외 처리기, `RequestContextMiddleware` | 500 `internal_error`. 스택·원인은 로그에만 남는다(응답에는 `request_id`뿐) | — |
| `DASHBOARD_SESSION_SECRET` 교체 | 서명 불일치 | 모든 쿠키가 401이 된다(다시 로그인). 의도한 동작이다 | — |
| kv 값의 모양이 기대와 다름(`scheduler/plan`, `system/config`) | 방어적 해석 | 해당 필드를 `null`·`false`로 내고 요청은 성공시킨다 | — |
| 캘린더에 그 연도가 없음, 시작할 때 캘린더를 읽지 못함 | `CalendarMissing`, `reload()`의 `StorageError` | api는 뜨고 `phase`·`session` 등이 `null`이다. 60틱마다 다시 읽는다(8.3절). 거래는 trader가 `HALTED(calendar_missing)`로 막는다 | 5.1절 |

## 12. 테스트 계획

공통(`testing.md` 2절의 규칙 안에서):

- 파일은 `tests/unit/api/`(W2-16만 `tests/unit/storage/`)에 둔다. 테스트 파일끼리 import할 수 없으므로 대역은 **그 파일 안에** 둔다. 브로커·LLM·Telegram·외부 네트워크를 쓰지 않는다.
- HTTP 수준의 검사는 `asgi_client` 픽스처(`testkit.asgi.AsgiClient`: `login`, `command`, `stream`, `lifespan`)로 한다 [A-TK-03]. `TestClient`와 `httpx.ASGITransport`는 쓰지 않는다.
- `tests/unit/api/`의 비동기 테스트는 `@virtual(real_io="timers")`이고 클라이언트는 `asgi_client(app, hold=clock.hold)`로 만든다 [A-TK-05]. api의 대기(장폴링, 허브의 루프, FastAPI가 스트림의 프레임마다 다시 거는 ping 타이머)가 실제 타이머라서 기본 `@virtual`은 그것을 막는다. 스트림에서는 원인과 상관없어 보이는 `RuntimeError: Attempted to exit a cancel scope …`로 나타난다. 실제 이벤트 루프와 소켓을 쓰는 파일은 `test_server.py`뿐이다(`testing.md` 2.2절 규칙 3).
- 명령 경로를 부르는 테스트의 설정은 `make_api_settings(API_COMMAND_WAIT_MS=0)`이다. 기본값 3000이면 끝나지 않은 명령마다 3초를 기다려 단위 테스트의 2초 한도를 넘는다. 기한이 지나는 것을 보는 `test_wait_returns_200_when_finished`만 수십 ms의 값과 `SystemClock()` 벽시계를 쓴다 — `FakeWallClock`은 저절로 가지 않아 기한이 오지 않고 폴링이 끝나지 않는다.
- testkit에는 저장소 가짜가 없다. 각 파일은 `_Stub(**returns)`(호출을 기록하고 정해 둔 값을 돌려주는 async 대역, 15줄 안팎)와 `_deps(**ports) -> ApiDeps`(주지 않은 포트는 빈 `_Stub`)를 갖는다. 모델은 `testkit.builders`, 날짜는 `testkit.dates`, 벽시계는 `testkit.fakes.FakeWallClock`, id는 `ids` 픽스처, 설정은 `make_api_settings` 픽스처로 만든다 [A-TK-01, A-TK-02]. `DatabasePort` 대역의 `write`는 `durable=True`를 받으면 `ContractError`를 낸다 — 실제 원장이 api 역할에게 하는 대로다. 무엇이든 받아 주는 대역이면 모든 명령이 거절되는 코드도 통과한다.
- 경로 테스트(W3)는 `create_app(settings, _deps(…))`를 `AsgiClient`로 구동한다(실제 미들웨어와 오류 처리기를 거친다). 인증은 고정 `AuthSession`을 돌려주는 `Authenticator` 대역으로 통과시킨다. 실제 원장을 쓰는 왕복은 W5-01과 e2e(`with_api`)가 한다 [A-TK-04].

### 12.1 W0-05 — `test_schemas.py`, `test_openapi_contract.py`, `test_sse_fixture.py`

| 테스트 | 단언 |
|---|---|
| `test_projection_parity` | `PROJECTIONS`의 모델마다 필드 집합 = 원본 − `drop` + `add`, 같은 이름은 타입이 같다 |
| `test_out_models_have_no_defaults` | `*Out`·`*Page`·`*List`·`*Frame`의 필드가 전부 필수다. 모든 모델이 frozen이고 `extra="forbid"`다 |
| `test_error_codes_cover_architecture` | `ErrorCode`·`ERROR_STATUS`·`ERROR_MESSAGES_KO`가 2.5절의 표와 같다 |
| `test_route_table_complete` | `contract_app()`의 (메서드, 경로) 집합이 4절의 76개와 같다. `operation_id`가 유일하고 함수 이름과 같다 |
| `test_command_routes_cover_catalogue` | 응답 모델이 `CommandOut`인 `POST` 경로가 21개이고 202·428 응답이 선언돼 있다 |
| `test_openapi_deterministic` | `render_openapi()` 두 번의 결과가 바이트 단위로 같다. `HTTPValidationError`가 없다. `STREAM_FRAME_MODELS`가 `components.schemas`에 있다 |
| `test_openapi_file_up_to_date` | `check_openapi(Path("web/openapi.json"))` |
| `test_command_catalogue_file_up_to_date` | `check_command_catalogue(Path("web/src/api/fixtures/command_catalogue.json"))`(10.6절). 파일의 항목 수가 21이고 `type`의 집합이 `COMMAND_CATALOGUE`의 키와 같다 |
| `test_fixture_frames`, `test_fixture_coverage` | 10.5절 1번 |
| `test_no_future_annotations` | `api/*.py`에 `from __future__ import annotations`가 없다(AST) |

### 12.2 W2-16 — `tests/unit/storage/test_readmodels.py`

`ledger_path` 픽스처의 원장에 표준 `sqlite3`로 행을 넣고(같은 웨이브의 저장소 구현을 쓰지 않는다) `open_db(clock)`로 연 `Database`로 `ReadModels`를 만든다. 비동기 테스트는 기본 `@virtual`이다(실제 SQLite는 추적 연결로 돈다).

| 테스트 | 단언 |
|---|---|
| `test_fills_page_rejects_bad_cursor_and_limit` | 깨진 커서, 원소의 수나 타입이 다른 커서, `limit` 0과 `PAGE_LIMIT_MAX + 1`은 `ContractError`(커서 형식 자체의 검사는 W1-01의 `test_sqlreg.py`에 있다) |
| `test_fills_page_keyset` | 최신부터 나온다. 쪽 사이에 새 체결을 넣어도 중복·누락이 없다. 마지막 쪽의 `next_cursor`는 `None` |
| `test_fills_page_filters` | `symbol`·`side`·`trade_date`·`order_id`·`intent_id` 각각과 조합 |
| `test_intent_order_aggs` | 주문 사슬 3건의 합계, `last_order_state`는 `seq`가 가장 큰 주문의 것, `needs_operator` |
| `test_briefs` | R2·R4의 값 대응. 없는 id는 빠진다. 빈 입력은 질의하지 않는다. 501개는 `ContractError` |
| `test_day_counters` | 11개 값이 손으로 센 값과 같다. `entries_today`는 진입 의도의 상태마다 한 행씩 넣어 본다: `AWAITING_APPROVAL`·`APPROVED`·`SUBMITTING`·`SHADOWED`·`DONE`은 세고 `RISK_REJECTED`·`DENIED`·`EXPIRED`·`CANCELED`·`DONE(NOT_SENT)`는 세지 않는다. `entry_orders_today`는 재전송 횟수를 더하고 아직 청구되지 않은 의도를 1건씩 더한다. 다른 거래일의 행, 청산 의도, 만료된 차단은 빠진다 |
| `test_partial_index_literals_match_core` | R5에 적은 리터럴 목록 셋이 `LIVE_ORDER_STATES`, `OPEN_INTENT_STATES`, `ApprovalStatus.PENDING`과 같다(등록된 문장의 글자에서 읽어 비교한다) |
| `test_markers_window_and_limit` | 창 밖 제외, `limit`를 넘으면 가장 최근 것만, 오름차순, HOLD·암묵 항목 제외 |
| `test_explain_plans` | 5.3절의 EXPLAIN 기대. R5가 표 전체를 훑는 곳은 정확히 셋이다. `scan_ok`인 문장은 R5뿐이다 |
| `test_statements_are_selects` | 이 파일이 등록한 문장이 전부 `SELECT`다 |

### 12.3 W2-22 — `test_app_middleware.py`, `test_errors.py`, `test_commands.py`, `test_server.py`, `test_deps.py`

| 테스트 | 단언 |
|---|---|
| `test_request_id_and_security_headers` | 모든 응답에 `X-Request-ID`(클라이언트 값 무시)·CSP·`nosniff`·`Referrer-Policy`. `/api/*`는 `no-store`, `/assets/*`는 `immutable`, SPA 폴백은 `no-cache` |
| `test_middleware_order` | 본문 초과(413)가 세션 검사보다, 세션 없음(401)이 Origin(403)보다, Origin이 CSRF보다 먼저다 |
| `test_body_guard` | 65,537바이트와 청크 초과는 413, `text/plain`은 415, `GET`의 `receive`는 건드리지 않는다 |
| `test_public_paths_and_stream_passthrough` | `/api/meta`와 로그인은 세션 없이 통과한다. `/api/stream`은 세션 없이도 라우트에 닿는다. 그 밖은 401 |
| `test_unknown_api_is_json_404`, `test_spa_mount` | 없는 `/api/*`와 메서드 불일치는 봉투 404. `index.html`이 있으면 폴백하고, 없으면 등록하지 않는다 |
| `test_validation_error_never_echoes_input` | 본문의 `password` 값이 422 응답에도 로그 레코드(메시지, 추가 필드, `exc_info`)에도 없다. JSON 문법 오류는 400 |
| `test_exception_mapping` | 6.3절 표의 각 행 |
| `test_unhandled_exception_is_enveloped` | 처리 함수의 `RuntimeError`가 500 봉투가 되고 예외 메시지가 응답에 없다. 오류 로그의 `msg`에 응답과 같은 `request_id`가 있다 |
| `test_access_log_line` | 요청마다 `event = "http_request"` 한 줄: `msg`에 메서드·경로 템플릿·상태·`request_id`가 있고 질의 문자열은 없다. `elapsed_ms`가 있다 |
| `test_shutdown_gate` | `begin_shutdown` 뒤의 새 요청은 503 `shutting_down`, `/healthz`는 200 |
| `test_submit_order_of_checks` | 428 → 422(키 형식) → 409(프로필) → 422(확인 문구) → 422(payload) → 503(trader) 순서 |
| `test_submit_writes_command_and_audit_in_one_tx` | `commands.insert`와 `audit.append`가 같은 `tx`로, 옵션 없이 부른 한 번의 `db.write` 안에서 불린다. 감사 행의 `action`·`command_id`. `audit.append`의 예외가 `db.write` 밖으로 나온다 |
| `test_idempotent_replay_and_reuse` | 같은 키·같은 내용은 같은 `command_id`(감사 행을 다시 쓰지 않는다), 다른 내용은 409 |
| `test_risk_reducing_accepted_when_trader_down` | `TradingKill`은 heartbeat가 없어도 202, `TradingResume`은 503 |
| `test_wait_returns_200_when_finished` | 대기 중 종결되면 200, 아니면 `API_COMMAND_WAIT_MS` 뒤 202, `0`이면 한 번만 읽는다. 종료 중이면 곧바로 돌아온다 |
| `test_embedded_server_roundtrip` | `API_PORT`를 이미 쓰이는 포트로 준 설정에서도 `port=0`이면 다른 빈 포트에 뜬다. `bound_port`에 표준 라이브러리 소켓으로 `GET /healthz`. A1 → A2 → A3 뒤 `serve_forever`가 끝난다. 포트 충돌은 `ApiStartupError` |
| `test_create_app_matches_contract` | 10.1절의 일치 |
| `test_symbol_names_reload`, `test_config_helpers` | 6.1절 |

### 12.4 W2-23 — `test_auth_bytes.py`, `test_auth_login.py`, `test_trader_clock_view.py`, `test_stream_hub.py`, `test_routes_auth.py`

대역: `AuditRepo`(dict 기반 `create_session`·`get_session`·`revoke_session`·`append`), `DatabasePort`(`write`가 `fn(tx)`를 부른다), `EventRepo`(`after`·`bounds`·`page`), `MarketDataRepo`(`quotes_since`), `HeartbeatRepo`(`all`), `TradingStateRepo`(`load`), `KvRepo`(`get`), `MarketCalendarPort`(`phase`·`reload`).

| 테스트 | 단언 |
|---|---|
| `test_cookie_golden` | 고정 비밀·`sid`·시각에서 쿠키 값과 CSRF 토큰이 골든 문자열과 같다(7.1절) |
| `test_cookie_tamper_matrix` | 조각 수, 버전, payload 1비트, 서명 1비트, `exp` 경과, 폐기된 행, 없는 행, `sub` 불일치 → 전부 `None` |
| `test_cookie_attributes` | `HttpOnly`, `SameSite=strict`, `Path=/`, `Max-Age`. 허용 출처가 https면 `Secure`와 `__Host-` 접두사 |
| `test_hash_roundtrip_and_format` | `hash_password`의 결과가 core `_PASSWORD_HASH_RE`에 맞고 검증된다. 표준 base64로 적은 해시도 검증된다 |
| `test_login_success_writes_session_and_audit` | 세션 행의 `sid`가 sha256 hex다. 감사 `login`/`ok`. 둘이 옵션 없이 부른 한 번의 `db.write` 안에 있다 |
| `test_login_failure_is_uniform` | 이름이 틀린 경우와 비밀번호가 틀린 경우의 응답이 같다. 틀린 이름이 감사·로그에 없다. scrypt가 두 경우 모두 호출된다 |
| `test_throttle_window_and_lock` | 5번째 실패에서 잠금 행. 잠긴 동안은 429(+`Retry-After`)이고 scrypt를 부르지 않는다. 창이 지나면 풀린다. 성공은 기록을 지운다. `max_entries` 축출 |
| `test_login_unavailable_without_hash` | 503 `login_unavailable` |
| `test_logout_revokes_and_closes_streams` | 폐기 뒤 같은 쿠키는 401이고 `close_session`이 불린다 |
| `test_origin_and_csrf` | `Origin` 누락·불일치는 거짓. 토큰 누락·다른 세션의 토큰은 거짓 |
| `test_clock_view_matrix` | 8.1절 두 표의 각 행 |
| `test_hub_fixture_scenarios` | 10.5절 2번(픽스처의 모든 시나리오) |
| `test_no_gap_no_duplicate_under_interleaving` | 재생을 읽는 동안 `poll_events()`가 끼어들어도 받은 id가 연속이고 중복이 없다 |
| `test_lossy_frames_do_not_trip_too_slow` | 큐가 절반 이상 차면 `tick`·`quote`를 건너뛴다. 지속 이벤트가 넘칠 때만 `too_slow` |
| `test_closed_sub_frees_slot` | 닫힌 구독은 생성기가 아직 끝나지 않았어도 한도에 세지 않고 발행받지 않는다. `close()`는 `open_streams`가 0이 되면 돌아온다 |
| `test_quote_changes_and_stale_flip` | 바뀐 종목만 나간다. `stale`이 뒤집힌 종목은 다시 나간다. `prime()`의 씨앗은 나가지 않는다 |
| `test_side_effects_after_publish` | 캘린더 변경 이벤트 뒤 `reload()`, 시뮬레이션 종료 이벤트 뒤 `detail = "sim_finished"` |
| `test_prime_loads_calendar` | `prime()`이 `reload()`를 부르고 첫 틱의 `phase`가 `null`이 아니다. `reload()`가 `StorageError`를 내도 `prime()`은 끝까지 가고 `phase`만 `null`이다 |
| `test_reload_retried_while_missing` | 적재에 실패한 뒤 `phase`는 60번째 `emit_tick()`이 다시 읽을 때까지 `null`이고 그다음 틱부터 값이 있다. 적재된 뒤의 다시 읽기가 실패하면 이전 캘린더로 계속한다 |
| `test_hub_survives_ledger_errors`, `test_close_is_idempotent` | 읽기 실패 뒤에도 루프가 계속된다. `close()` 뒤의 새 연결은 `bye {shutdown}` |
| `test_stream_route_refusal_is_200_bye` | 최소 앱(`sse.router` + `request.state.session = None`을 넣는 ASGI 래퍼)에서 `GET /api/stream`이 200 + `bye` 한 프레임, `text/event-stream` |

### 12.5 W3-19 — `test_routes_trading.py`, `test_routes_agent.py`

`test_read_routes_ok_when_empty`(대역이 빈 값을 줄 때 모든 읽기 경로가 200 또는 404), `test_overview_numbers`, `test_positions_derived_fields`(시세가 없으면 다섯 값이 `null`), `test_orders_live_flag_conflict`, `test_order_detail_chain`, `test_fills_paging_passes_cursor_through`, `test_equity_downsample_and_range_limit`, `test_run_detail_and_snapshot_404`, `test_detail_routes_include_aggregates`(`UNKNOWN` 주문이 있는 의도를 `get_position`·`get_intent`·`get_run`·`get_approval`이 목록 경로와 같은 `n_orders`·`filled_qty`·`last_order_state`·`needs_operator`로 내보낸다. `RunOut`의 `decision_status`·`n_items`와 `ApprovalOut.intent`도 채워진다), `test_llm_call_includes_prompt`, `test_approvals_default_pending_and_remaining_s`, `test_approval_out_has_no_nonce`, `test_command_routes_payloads`(경로 6개가 3.2절 표의 payload와 `target`으로 들어간다), `test_limit_bounds`(0과 `PAGE_LIMIT_MAX + 1`은 422, 설정 상한 초과도 422).

### 12.6 W3-20 — `test_routes_market.py`, `test_routes_control.py`, `test_routes_system.py`

`test_read_routes_ok_when_empty`, `test_session_nulls_when_calendar_missing`, `test_quotes_symbols_validation`, `test_candles_modes`, `test_markers_merge_order`, `test_allowed_actions_matrix`(네 상태 × 사유 조합이 `plan_trading_change`와 일치한다. 행이 없으면 `kill`·`pause`), `test_resume_reset_require_confirm_profile`, `test_risk_status_formulas`, `test_runtime_settings_join`(행 있음·없음·`cfg` 없음), `test_setting_loosening_needs_confirm`(조이는 변경은 확인 없이 통과, 현재 값을 모르면 확인 필요, 모르는 키는 404, 범위 밖 값은 422), `test_events_two_modes`, `test_artifact_download_guards`(백업·삭제·경로 탈출·없는 파일은 404, 정상은 `attachment`), `test_system_config_redacts`(비밀 값이 응답에 없다), `test_jobs_plan_parse`(`ops.md` 4.1.3절의 예와 깨진 값), `test_wire_assumptions_join`, `test_command_routes_payloads`(경로 15개).

## 13. 패키지 표

| id | 파일(부록 A와 같다) | critical | 규모(코드 줄) | 분할 지점 | 같은 웨이브에서 필요한 것 | 수용 검사 |
|---|---|---|---|---|---|---|
| W0-05 | 0절 | 아니오 | `schemas.py` 1,150(선언뿐) + `openapi.py` 120 + 스텁 8개 620 + 픽스처·도구 | (가) `schemas.py`·`openapi.py`·`openapi.json`·`schema.d.ts` / (나) 스텁·픽스처·`web/tools/openapi-gen/**`. (나)는 (가) 뒤에 한다 | 없음(core만) | 12.1절. `check_openapi`와 `check_command_catalogue`가 참이다(지금의 `CONTRACT_VERSION`으로 만든 파일). 10.2절의 `--check` 명령이 0으로 끝난다. 스텁 앱이 import된다 |
| W2-16 | `storage/repos/readmodels.py` | 아니오 | 520 | — | 없음 | 12.2절. 등록한 문장 7개가 이주한 원장에서 `Database.open()`의 자기 검사를 통과한다 |
| W2-22 | `api/app.py`, `server.py`, `deps.py`, `errors.py`, `commands.py` | **예**(명령 삽입 = 대시보드에서 주문·한도·거래 상태로 가는 유일한 입구. 세션·Origin·CSRF 집행) | 900 | `app.py`의 미들웨어 3개 / 나머지 | W2-16 `ReadModels`(타입 이름만, `TYPE_CHECKING`). W2-23 `routes_auth.router`·`sse.router`는 스텁에 이미 있다. 테스트는 6.1절 Protocol의 파일 안 대역으로 한다 | 12.3절. 루프백 소켓 왕복(`port=0`) |
| W2-23 | `api/auth.py`, `routes_auth.py`, `sse.py` | **예**(인증, 비밀) | 970(`auth.py` 380, `routes_auth.py` 90, `sse.py` 500) | `sse.py` | 없음(6.1절의 Protocol을 구조적으로 만족한다. `app.state.*`·`request.state.*`의 이름은 6.1·6.2절) | 12.4절. 공유 픽스처의 모든 시나리오 |
| W3-19 | `api/routes_trading.py`, `routes_agent.py` | **예**(취소·청산·승인 판정 명령 경로) | 800 | 파일별 | 없음 | 12.5절 |
| W3-20 | `api/routes_market.py`, `routes_control.py`, `routes_system.py` | **예**(kill·resume·reset·리스크 설정 명령 경로) | 950(230 / 300 / 420) | 파일별 | 없음 | 12.6절 |

앞 웨이브에서 필요한 것: W2-16은 W0-03·W1-01, W2-22·W2-23은 W0-05·W1-03(로그의 키, 2.7절), W3-19·W3-20은 W0-05·W2-16·W2-22·W2-23이다. 테스트에는 이 다섯이 모두 W1-04(`testkit.virtual`)와 W1-06(빌더·픽스처)을 쓰고, W2-16을 뺀 넷은 W1-10(`testkit.asgi`, `testkit.fakes`)도 쓴다.

공통 수용 검사(아키텍처 부록 A 규칙 6). W0-05는 자기 웨이브에서 `api`를 혼자 맡으므로 `scripts/check.sh api`다. 나머지 다섯은 같은 웨이브의 다른 패키지와 검사 영역을 나눠 가지므로(W2-16은 `storage`, 나머지는 `api`) **패키지 범위의 검사**로 완료를 판정한다: `scripts/check.sh --own <자기 src 파일들> <자기 테스트 파일들>`(`testing.md` 3.5절. 준 파일만의 `ruff`·`mypy`·`pytest`와, 가드에서 자기 경로의 위반 0건). `scripts/check.sh api`와 `scripts/check.sh storage`는 웨이브가 끝날 때의 합동 관문이다. 관문이 남의 파일 때문에만 실패하면 고치지 않고 `docs/modules/<id>.md`에 적는다. W2-22의 `TYPE_CHECKING` import(`storage.repos.readmodels`)는 W2-16의 파일이 생기기 전에는 풀리지 않는다 — 그 줄의 오류도 남의 것으로 본다.

## 14. 계약 변경 요청

열린 요청은 없다. CR-API-01~05와 `frontend.md`의 CR-FE-05는 계약 1.1.0에 반영됐고 본문은 그 결과를 적는다. 고치지 않기로 하고 남겨 둔 한계는 넷이다.

1. **호가는 화면에 나오지 않는다.** `QuoteOut`과 `quote` 프레임의 `bid1`·`ask1`은 계약 1.x에서 항상 `null`이다. core `Quote`와 `quotes_latest`에 그 필드가 없다(CR-API-01의 결정, 아키텍처 13.4절).
2. **카운터와 한도 표는 표시용이다.** 카운터의 뜻은 리스크 엔진과 같지만(5.3절) 읽은 시각이 다르다. 카나리가 켜져 있을 때 엔진이 쓰는 더 좁은 한도(포지션 수와 하루 진입 주문 수, `risk.md` 6.4절)는 한도 표의 `limit`에 나오지 않는다. 표에 여유가 보이는데 진입이 거절될 수 있고, 화면은 같은 응답의 `canary`로 그 단계임을 알린다.
3. **명령과 세션은 보통 커밋이다.** 프로세스가 죽어도 남지만 호스트의 전원이 나가면 마지막 몇 건을 잃을 수 있다(아키텍처 5.8절). 주문·취소·거래 상태의 기록은 `durable`이라 앞선 커밋까지 함께 디스크에 내리므로, 잃는 명령은 그 기록을 남기기 전의 것이다. 잃은 명령은 그 id의 조회가 404가 되므로 다시 보내면 되고, 잃은 세션은 다시 로그인하면 된다.
4. **화면의 장 단계는 원장보다 최대 60틱 늦다.** 캘린더 변경 이벤트 없이 바뀐 것(CLI의 캘린더 적재, trader가 새로 쓴 세션 정책 값)은 8.3절의 주기 적재가 따라잡는다 [A-MD-01]. 거래의 판정은 trader의 캘린더만 쓴다.

## 15. 다른 영역에 대한 가정

| id | 문서·패키지 | 가정 |
|---|---|---|
| A-ST-01 | `storage.md` 5.2·5.4·5.6절, W1-01 | `storage.db.RepoBase(db)`의 `self._r(None)`이 읽기 연결의 `Reader`다(`one`·`all`·`scalar`에 등록한 문장과 이름 매개변수를 넘기고, 행의 열은 이름으로 읽는다). `storage.sqlreg`의 `register(name, sql, *, index=None, scan_ok=False)`가 문장을 등록하고 `encode_cursor`·`decode_cursor`·`check_limit`이 2.4절의 커서와 상한을 맡는다. `ReadModels`는 이것만 쓴다. `storage.md` 5.6절 7번이 `scan_ok`를 허용하는 문장에 `readmodels.day_counters`가 들어간다 |
| A-ST-02 | `storage.md`, W0-03 | 5.1절의 열 이름 규칙이 5.3절의 문장에 나오는 열 전부에 맞는다(`fills`, `orders`, `order_intents`의 `price_policy_json` 포함, `decisions`, `decision_items`, `approvals.status`, `positions.qty`, `reconcile_diffs`, `symbol_blocks`, `agent_runs.trade_date`) |
| A-ST-03 | `storage.md`, W1-02·W2-10·W2-12~15 | 저장소 구현의 `page`가 2.4절의 커서 형식을 쓰고 잘못된 커서·`limit`에 `ContractError`를 낸다. `api`용 쓰기 가드가 `commands`·`audit_log` 삽입, `auth_sessions` 삽입·갱신, 자기 `heartbeats` 행을 허용한다 |
| A-ST-04 | `storage.md`, W0-03 | 인덱스: `orders(intent_id, seq)`, `orders(trade_date)`, `orders(symbol)`, `fills(order_id)`, `order_intents(run_id)`, `decision_items(decision_id)`, `decision_items(symbol)`. `decisions.run_id`의 유일 키는 아키텍처 9.2절에 있다. R5가 이름으로 지목하는 부분 인덱스 다섯(`ux_orders_one_live_per_symbol`, `ix_order_intents_open`, `ix_approvals_pending`, `ix_reconcile_diffs_open`, `ux_symbol_blocks_active`)의 이름이나 조건이 바뀌면 문장이 준비되지 않아 api가 뜨지 않는다 |
| A-ST-05 | `storage.md`, W0-03 | 마이그레이션된 원장에는 kv `meta/stream_epoch`(8자 hex)와 `meta/profile`이 있고, 복원하면 epoch이 새로 뽑힌다 |
| A-OP-01 | `ops.md` 3절, W1-03 | `Supervisor.spawn(name, factory, *, restart=True, essential=False)`. `restart=True`인 태스크의 정상 반환은 재시작 대상이다(그래서 `hub.run`은 `close()` 뒤에 반환하지 않는다) |
| A-OP-02 | `ops.md` 2.3·3.4.2절 | heartbeat 프로세스 행의 `component`는 `trader`, `api`. 디스크·시계 오차·안전 모드·브로커 스트림 상태는 컴포넌트 행의 `detail`에 있다(api는 불투명하게 전달한다). api 행의 `detail.sse_connections`는 조립 루트가 `hub.stats().connections`로 채운다 |
| A-OP-03 | `ops.md` 7.1.4절, W3-08 | AuditWatcher가 7.5절 표의 `action`·`outcome`·`actor`·`detail`로 `security.dashboard_login`·`security.dashboard_lockout`을 만든다. 명령 처리기는 `error_code`·`error_message`를 채우고, `result`는 성공일 때만 결과 모델이다 |
| A-OP-04 | `ops.md` 4.1.3절·6절 | kv `scheduler/plan`의 모양(`trade_date`, `slots: [{job_id, due, run_key}]`). trader가 시작할 때와 런타임 설정이 바뀔 때 kv `system/config`에 `EffectiveConfig`를 쓴다 |
| A-OP-05 | `ops.md`, W4-01·W4-02 | `build_api_app`이 `SessionService`, `EventTailer`(꼬리 전용 읽기 연결의 `EventRepo`·`MarketDataRepo`), `StreamHub`(같은 연결의 `HeartbeatRepo`·`TradingStateRepo`·`KvRepo`), `TraderClockView`, `ReadModels`, `ApiDeps`를 만들어(`StreamHub`와 `ApiDeps.calendar`에는 **같은** 캘린더 객체를 준다) `create_app`·`EmbeddedServer`에 넘기고, `hub.run`과 `server.serve_forever`를 `Supervisor`에 올린다. 수명주기가 6.5절의 A1 → A2 → A3를 이 순서로 부른다 |
| A-OP-06 | `ops.md`, W4-03 | CLI `api openapi --out\|--check`가 10.1절의 함수를, `admin hash-password`가 `api.auth.hash_password`를 부른다 |
| A-MD-01 | `marketdata.md`, W1-05·W4-01 | api 프로세스의 `MarketCalendarPort` 구현은 `reload()`가 성공한 뒤 trader와 같은 세션 정책 값(kv `system/config`의 값, 없으면 기본값)으로 답해 `phase`·`session`이 trader와 일치한다. 원장을 열기 전에는 그 값을 읽을 수 없으므로(`build_api_app`에는 I/O가 없다) 늦어도 `reload()` 안에서 읽는다. `reload()`는 api의 읽기 연결로 동작하고, 부르는 것은 허브다: `prime()`, `market.calendar_changed`, 60틱마다(8.2·8.3절) |
| A-MD-02 | `marketdata.md` | `Quote.received_at`은 trader의 업무 시계 값이다(`stale` 계산의 기준). kv `market/open_confirmed`는 JSON-plain이다 |
| A-BR-01 | `broker.md` 3절 | kv `broker/wire_switches`는 `{스위치 이름: 값}`이고 이름은 `KIWOOM_WIRE_` 접두사를 뗀 것이다(`wire_switch_values`) |
| A-BR-02 | `broker.md` | `broker_calls.request_json`·`response_text`는 저장 전에 계좌·비밀이 가려진다 |
| A-NR-01 | `notify_reporting.md`, `ops.md`(백업) | `Artifact.rel_path`는 `settings.data_dir` 기준이다(core 독스트링). 프로필 디렉터리 기준으로 적는 쪽이 있어도 9.6절의 두 번째 후보가 받는다 |
| A-RK-01 | `risk.md` | kv `risk/canary`는 JSON-plain이고 화면에 그대로 보여도 된다. `entries_today`·`entry_orders_today`의 정의는 `risk.md` 7.1절이 주인이고 바뀌면 R5도 바꾼다. 9.5절의 수치는 표시용이며 리스크 엔진의 값과 주기만큼 다를 수 있다 |
| A-TK-01 | `testing.md` 5절, W1-06 | 픽스처 `ids`, `make_api_settings`, `ledger_path`, `open_db`. `testkit.builders`의 core 모델 빌더(주문·체결·의도·판단·이벤트·heartbeat·세션). `testkit.dates`의 고정 거래일 |
| A-TK-02 | `testing.md` 6.1절, W1-10 | `testkit.fakes.FakeWallClock`(수동으로 전진시키는 `WallClock`) |
| A-TK-03 | `testing.md` 6.4절, W1-10 | `testkit.asgi.AsgiClient`(`request`, `login`, `command`, `stream`, `lifespan`)와 `SseStream.next`·`until`. 클라이언트는 `Origin`을 붙이고 `GET /api/auth/session`의 `csrf_token`을 쓴다 |
| A-TK-04 | `testing.md` 8.1절, W5-01 | `tests/contract/api/test_openapi_drift.py`, `test_sse_contract.py`가 10.3·10.5절의 검사를 조립된 앱으로 돌린다. e2e가 `with_api`로 명령 왕복을 본다. 하네스는 `ApiApp.start()`를 부르지 않으므로 `with_api`면 언제나 `ApiApp.hub_run`을 자기 태스크로 함께 돌리고, 끝에서 `ops.close_streams()` 뒤에 취소한다(`testing.md` 7.2.2절 4번) — lifespan은 `prime()`만 부르고 허브의 루프를 띄우지 않는다(8.2절) |
| A-TK-05 | `testing.md` 4절, W1-04 | 가상 루프에서도 `loop.time()`·`asyncio.sleep`은 실제 시간이다. API를 같은 루프에 올리는 실행은 실제 타이머를 허용하는 모드다(`testing.md` 4.1절의 `real_io`): `tests/unit/api/`(12절)와 e2e는 `"timers"`, `sim day --serve`는 `"sockets"`. `sim day --hold`가 끝나면 `system.sim_finished`가 원장에 남는다 |
| A-FE-01 | `frontend.md`, W1-07·W1-08 | `web/package.json`에 10.2절의 두 스크립트가 있고 CI가 `gen:api:check`를 돌린다. 클라이언트는 반복 질의 매개변수(`states=A&states=B`)를 쓰고 경로의 id를 `encodeURIComponent`로 싼다. `sse_contract.json`은 읽기만 한다 |
| A-DP-01 | `deploy.md`, W4-05 | 이미지의 `API_WEB_DIST_DIR`에 빌드 결과가 있고, 호스트에는 `127.0.0.1`로만 게시하며, `.env.api`에 `DASHBOARD_PASSWORD_HASH`가 작은따옴표로 들어간다 |

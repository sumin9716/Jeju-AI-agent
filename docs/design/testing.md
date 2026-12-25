# testing.md — testkit, 가상 시간, 가드, 불변식, e2e 시나리오

기준 문서: `docs/ARCHITECTURE.md`(이하 "아키텍처")와 `src/kiwoom_agent/core`(이하 `core`). 이 문서는 둘을 바꾸지 않고, 둘이 남겨 둔 것만 정한다. 아키텍처와 어긋나면 아키텍처가 이긴다. 설정 이름은 환경 변수 표기(대문자)로 적는다. 파이썬 속성은 같은 이름의 소문자다(`settings.sim_seed`).

## 0. 읽기 안내

구현자는 자기 패키지 행만 읽으면 된다. "이 문서" 열의 절은 전부, 나머지 두 열은 적힌 절·모듈만 읽는다.

| 패키지 | 소유 파일 | 이 문서 | 아키텍처 | `core` |
|---|---|---|---|---|
| W0-06 골격 | 3.1절의 디렉터리와 빈 `__init__.py`, `pyproject.toml`, `uv.lock`, `tests/conftest.py`, `tests/unit/guards/*`, `scripts/check.sh`, `.gitignore`, `.dockerignore`, `kit/.gitkeep`, 스텁 `testkit/db.py`·`guards.py`·`pytest_plugin.py` | 2, 3, 5.4(시그니처), 5.5, 5.6, 11 | 2.3(W-1), 2.4, 4.2, 4.3, 4.5, 5.1, 5.9, 부록 A 규칙 | `settings.py`(`KNOWN_PREFIXES`), 나머지는 이름 목록만 |
| W1-04 가상 시간 | `vtime/clock.py`, `loop.py`, `quiescence.py`, `tracked_sqlite.py`, `testkit/virtual.py` | 2.2, 2.5, 3.5(`--own`), 4, 11 | 5.1, 7.8, 14.3 | `clock.py` 전체 |
| W1-06 testkit 기본 | `testkit/dates.py`, `ids.py`, `builders.py`, `db.py`, `guards.py`, `pytest_plugin.py` | 2, 3.5(`--own`), 3.6, 4.1, 5, 11, 13(S-1, S-2) | 5.5, 5.9, 9.1 | `ids.py`, `timeutil.py`, `settings.py`, `models_*.py`, `ports_repos.py`(`DatabasePort`, `Tx`) |
| W1-10 testkit 가짜 | `testkit/fakes.py`, `crash.py`, `events.py`, `asgi.py` | 2.2, 3.5(`--own`), 4.1, 4.7, 6, 11, 13(N-2) | 6.3, 6.4, 7.6, 13.3, 13.4 | `ports_broker.py`, `ports_services.py`, `ports_repos.py`(`DatabasePort`, `EventRepo`), `models_agent.py`, `models_trading.py`, `events.py`, `clock.py`, `errors.py` |
| W4-04 가상 하루 | `app/simday.py`, `testkit/harness.py`, `ledger_views.py`, `invariants.py` | 2, 3.5(`sim` 행, `--own`), 4.1, 4.5, 4.6, 5.3, 6, 7, 9.1, 11, 13 | 7.7, 7.8, 8.5, 9.2, 11.2, 13.3, 14.1, 14.3, 14.4 | `settings.py`, `events.py`, `commands.py`, `transitions.py`, `models_*.py`, `ports_repos.py`, `ids.py`, `about.py` |
| W5-01 계약·통합 | `tests/contract/**`, `tests/integration/**` | 2, 3.5(`--own`), 5.6, 6, 7.2, 7.4, 8, 11, 13 | 5.8, 11.5, 13.4, 14.2, 14.4, 부록 B | `errors.py`, `ports_broker.py`, `settings.py`(`KIWOOM_WIRE_*`) |
| W5-02 e2e A | `tests/e2e/test_s01`…`test_s07`(2.1절 이름) | 2, 3.5(`--own`), 5.3(`an_intent_draft`), 5.6, 6.1, 6.3, 7.1.1(S01의 `run_day`), 7.2, 7.3, 7.4, 9.1, 9.2, 9.3(S01~S07), 11 | 7.1, 7.2, 7.3, 7.4, 7.7, 10.1, 11.2, 12.1, 14.5, 16 | `enums.py`, `events.py`, `commands.py`, `transitions.py`, `ids.py`(`manual_intent_id`), `models_trading.py`(`IntentDraft`, `ProposeResult`), 단언이 읽는 `models_account.py`·`models_agent.py`·`models_ops.py`의 필드 |
| W5-03 e2e B | `tests/e2e/test_s08`…`test_s14` | 같음 + 6.4, 9.3(S08~S14) | 7.4, 7.5, 7.6, 7.7, 8.3, 8.5, 10.1, 11.2, 11.6, 14.5, 16 | 위와 같음 |
| W5-04 e2e C | `tests/e2e/test_s15`…`test_s20` | 같음 + 6.4, 9.3(S15~S20) | 7.4, 7.5, 7.6, 7.7.3, 10.1, 11.2, 12.1, 13.2~13.4, 14.5, 16 | 위와 같음 |

## 1. 범위

| 이 문서가 정하는 것 | 정하지 않는 것 → 정하는 문서 |
|---|---|
| `testkit` 전체의 공개 API(날짜·id·빌더·임시 원장·가드·플러그인·가짜·충돌 주입·이벤트 도우미·ASGI 클라이언트·Harness·원장 뷰·불변식 실행기) | 시뮬레이터 모형, 시나리오 TOML 스키마, 방언 구현, 일지·예절 감사 구현 → `simulator.md` |
| `vtime/` 내부(가상 루프, 가상 시계, 추적 SQLite, 페이싱) | 원장만으로 판정하는 불변식 I2·I3·I7·I8·I10·I11·I12·I14의 SQL → `notify_reporting.md`(W3-17 `reporting/invariants.py`) |
| 가드 4종의 알고리즘과 허용 목록, `scripts/check.sh`, 검사 명령 행렬, `pyproject.toml` 최종 내용 | 각 영역 패키지의 단위 테스트 목록 → 그 영역 문서 |
| `app/simday.py`(`sim day`의 본체), `DayReport`, 원장 요약 해시 | `kiwoom-agent` 인자 해석, `build_trader_app`, 수명주기 → `ops.md` |
| 불변식 I1·I4·I5·I6·I9·I13의 판정식과 `check_all()` | 웹 테스트(vitest, 스모크) → `frontend.md`; 이미지 안 테스트 단계, `scripts/verify_release.sh` → `deploy.md` |
| 계약·통합 테스트 목록(W5-01), e2e S01~S20의 대본과 단언, 시간 예산 | 와이어 이름 → `broker/kiwoom/spec.py`와 아키텍처 부록 B(이 문서에는 와이어 리터럴이 없다) |

## 2. 공통 규칙

아키텍처 5.9절·14.4절이 정한 계층과 금지 사항은 되풀이하지 않는다. 아래는 그 위에 더하는 것이다.

### 2.1 디렉터리와 파일 이름

| 계층 | 위치 | 파일 이름 규칙 | 주인 |
|---|---|---|---|
| 가드 | `tests/unit/guards/` | `test_architecture.py`, `test_time_sources.py`, `test_wire_names.py`, `test_shared_files.py` | W0-06 |
| 단위 | `tests/unit/<package>/` | `test_<module>[_<topic>].py`. `<package>`는 `src/kiwoom_agent/`의 최상위 디렉터리 이름 | 그 모듈의 패키지 |
| 계약 | `tests/contract/{kiwoom,storage,api,graph}/` | 8.1절 | W5-01 |
| 통합 | `tests/integration/{kiwoom_http,kiwoom_ws,scheduler,two_process,crash}/` | 8.2절 | W5-01 |
| e2e | `tests/e2e/` | 아래 20개(다른 이름은 `test_shared_files.py`가 거부) | W5-02~04 |

`tests/` 아래에는 `__init__.py`도 `conftest.py`(루트 한 개 제외)도 두지 않는다. 테스트 파일끼리는 import하지 못한다(`--import-mode=importlib`). 둘 이상의 파일이 쓰는 도우미는 `testkit`에만 둔다. `tests/contract/**`와 `tests/integration/**`에는 `test_*.py`가 아닌 보조 파일(`*.py` 자식 프로세스 진입점, `*.json`, `*.toml`)을 둘 수 있다.

e2e 파일 이름(첫째와 마지막은 아키텍처 4.2절이 고정): `test_s01_normal_day.py`, `test_s02_rate_storm.py`, `test_s03_ws_outage.py`, `test_s04_order_timeout.py`, `test_s05_partial_fill_cancel.py`, `test_s06_reconcile_mismatch.py`, `test_s07_crash_during_order.py`, `test_s08_crash_during_graph.py`, `test_s09_human_approval.py`, `test_s10_kill_switch.py`, `test_s11_daily_loss_halt.py`, `test_s12_llm_failures.py`, `test_s13_token_lifecycle.py`, `test_s14_vi_and_halt.py`, `test_s15_reject_matrix.py`, `test_s16_calendar.py`, `test_s17_stop_between_cycles.py`, `test_s18_shutdown_during_order.py`, `test_s19_two_processes.py`, `test_s20_fee_calibration.py`.

`testkit`과 `vtime`의 단위 테스트 파일(같은 디렉터리를 여러 패키지가 쓰므로 이름을 고정한다):

| 패키지 | 테스트 파일 |
|---|---|
| W1-04 | `tests/unit/vtime/test_clock.py`, `test_loop.py`, `test_quiescence.py`, `test_tracked_sqlite.py`, `test_pace.py`, `tests/unit/testkit/test_virtual.py` |
| W1-06 | `tests/unit/testkit/test_dates.py`, `test_ids.py`, `test_builders.py`, `test_db.py`, `test_guards.py`, `test_plugin.py` |
| W1-10 | `tests/unit/testkit/test_fakes.py`, `test_crash.py`, `test_events.py`, `test_asgi.py` |
| W4-04 | `tests/unit/app/test_simday.py`, `tests/unit/testkit/test_harness.py`, `test_ledger_views.py`, `test_invariants.py` |

### 2.2 테스트 조리법 네 가지 (다른 방식은 규칙 3의 예외뿐이다)

| 조리법 | 언제 | 모양 | 시계 |
|---|---|---|---|
| P 순수 | 순수 함수, 모델, 전이표 | `def test_x():` + 빌더 | 없음. 시각이 필요하면 `kst(D0, "09:10")` |
| M 수동 | 타이머 한두 개의 정확한 경계(백오프, TTL, 디바운스) | `@virtual(auto=False)` + `await clock.advance(s)` | 수동 `VirtualClock` |
| V 자동 | 여러 타이머가 겹치는 서비스, 실제 SQLite, 그래프, e2e | `@virtual` + `await clock.sleep(s)` 또는 `h.run_until(...)` | 자동 `VirtualClock` |
| R 실제 | `tests/integration/**`만: 실제 루프백 소켓, 실 APScheduler, 자식 프로세스 | `async def test_x():`(pytest-asyncio) + `SystemClock()` + `eventually(...)` | 실제(짧게) |

```python
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock

@virtual                                     # V: 테스트마다 새 VirtualEventLoop, 08:20 KST(D0)에서 시작
async def test_entry_ttl_cancels(clock: VirtualClock, ledger_path, ids):
    ...
    await clock.sleep(20)                    # 가상 20초, 실제 0초. 그 사이 다른 태스크의 타이머가 순서대로 돈다

@virtual(auto=False)                         # M: advance()를 부를 때만 시간이 간다
async def test_backoff_boundary(clock: VirtualClock):
    ...
    await clock.advance(4.999)               # 그 구간의 타이머를 순간마다 "한가해질 때까지" 돌린 뒤 돌아온다
```

규칙:

1. `clock`은 픽스처가 **아니다**. `@virtual`이 키워드로 넣는다(4.8절). `clock`이라는 이름의 픽스처는 만들지 않는다.
2. `@virtual` 테스트는 pytest가 보기에 동기 함수다. **async 픽스처를 쓸 수 없다**(다른 루프에 묶인다). 그래서 testkit의 픽스처는 전부 동기 값·동기 팩토리이거나 `async with`로 쓰는 컨텍스트 매니저 팩토리다(5.6절).
3. 조리법 P·M·V에서는 실제 소켓, 실제 타이머(`asyncio.sleep(x>0)` 등), 추적되지 않은 스레드 작업이 **즉시 예외**다(4.4절). 실제 시간이 필요한 것은 R뿐이고 R은 `tests/integration/`에만 있다. `tests/unit/`의 예외는 넷뿐이다:
   - W1-03의 `tests/unit/obs/`와 `tests/unit/runtime/`은 `testkit` 없이 그 파일 안의 작은 수동 시계로 돈다(같은 웨이브라 `testkit`을 쓸 수 없다. `ops.md` 13.1절).
   - 시계·루프·구동기 자체를 시험하는 `tests/unit/core/test_clock.py`, `tests/unit/vtime/`, `tests/unit/scheduler/test_aps_driver.py`(`ops.md` 13.5절)는 보통의 이벤트 루프를 쓴다. 실제로 기다려야 하면 상수를 줄여 짧게 쓴다(단위 테스트의 2초 한도는 그대로다).
   - `tests/unit/testkit/test_guards.py`, `tests/unit/vtime/test_loop.py`, `tests/unit/api/test_server.py`(`api.md` 12.3절)는 `port=0`의 루프백 소켓을 연다.
   - 동기 킷의 기한 초과와 묶인 스레드를 시험하는 자리(`tests/unit/llm/test_kit_model.py`의 `test_timeout_then_busy`, `tests/unit/broker/test_starterkit_adapter.py`에 그런 시험을 두면 그것)는 `SystemClock()`과 실제 0.05초 기한을 쓴다. 스레드가 일하는 동안 가상 시간은 서 있어 가상 기한이 오지 않는다(`agent.md` 12.2절).
4. R의 대기는 `await eventually(pred, timeout_s=2.0)`(5.5절)만 쓴다. `asyncio.sleep`·`asyncio.wait_for`·`time.sleep`을 직접 부르면 가드가 막는다(3.4.2절).
5. 계약·통합·e2e 테스트는 테이블·컬럼 이름을 쓰지 않는다. 원장은 `LedgerViews`(7.3절)로, 이벤트는 `EventLog`(6.3절)로 본다. `LedgerViews`는 웨이브 4에 생기므로 **웨이브 1~3의 단위 테스트**는 자기 영역의 저장소 포트로 읽고, 표를 직접 봐야 할 때만 `testkit.db.ledger_rows`(5.4절)를 쓴다.

### 2.3 마커, 제한 시간, 시간 예산

마커는 경로에서 자동으로 붙는다(`testkit/pytest_plugin.py`, 5.6절). 테스트 파일에 마커를 쓰지 않는다. 예외는 하나다: 전체 스택을 띄우는 `tests/unit/testkit/test_harness.py`(W4-04)는 `pytestmark = pytest.mark.timeout(30)`을 스스로 붙인다. 스스로 `timeout`을 붙인 테스트는 그 값이 한도이고 느림 판정을 받지 않는다.

| 마커 | 경로 | 테스트당 제한(`pytest-timeout`) | 느림 판정 | 계층 전체 실제 시간 예산 |
|---|---|---|---|---|
| `guard` | `tests/unit/guards/` | 30초 | — | 10초 |
| `unit` | `tests/unit/`(가드 제외) | 10초 | 호출 구간 2.0초 초과면 **실패** | 120초 |
| `contract` | `tests/contract/` | 20초 | 5.0초 초과면 실패 | 90초 |
| `integration` | `tests/integration/` | 30초 | — | 150초 |
| `e2e` | `tests/e2e/` | 60초(아키텍처 14.4절) | — | 360초(시나리오당 목표 15초 이하) |

그 밖의 예산:

| 항목 | 값 | 강제 위치 |
|---|---|---|
| `sim day`(S01) 실제 시간 | 상한 60초(`DAYRUN_MAX_WALL_S`), 목표 20초 이하 | `app/simday.py` → `run_virtual(max_wall_s=…)` |
| 가상 시간 정체 | 실제 5초(`VTIME_STALL_REAL_S`) | `vtime/loop.py` |
| 가상 시간 폭주 | 가상 172,800초(`VTIME_MAX_SPAN_S`) | `vtime/loop.py` |
| 트랜잭션 | 100 ms 경고(`db_tx_slow`), 테스트에서 1,000 ms 초과면 실패 | `storage/db.py`가 경고 로그, 플러그인의 로그 검사 픽스처가 실패 처리(5.6절) |
| 루프백 전송 제한 시간(R) | 연결 0.5초, 읽기 0.5초, WS 열기 1.0초 | `tests/integration/**`가 설정 dict로 준다 |
| `eventually` | 기본 상한 2.0초, 주기 5 ms | `testkit/guards.py` |
| `scripts/check.sh all` | 15분 이하(웹 제외) | 3.5절 |

가상 하루가 20초를 넘길 때 줄이는 순서(위에서부터, `SIM_PRESET`만 바꾼다. 7.1.2절): ① `MARKETDATA_QUOTE_FLUSH_INTERVAL_S` 5 → 15 ② `CONTROL_COMMAND_POLL_INTERVAL_S` 1 → 2 ③ `APPROVAL_SWEEP_INTERVAL_S` 2 → 5(`APPROVAL_MODE=auto`일 때만) ④ 마지막 수단으로 `SIM_TICK_INTERVAL_S` 5 → 10. 이때는 `RISK_MAX_QUOTE_AGE_BUY_S`도 10 이상으로 함께 올린다. 기본값 5초는 5초 틱의 경계값이다(`risk.md` A-SIM-1). 틱만 늦추면 진입마다 REST로 시세를 다시 받아야 하고, 받지 못하면 B12가 거절한다. 프로덕션 코드는 건드리지 않는다.

### 2.4 고정 값 (`testkit/dates.py`, `testkit/ids.py`가 내보낸다)

| 이름 | 값 | 뜻 |
|---|---|---|
| `D0` | 2026-12-23 | 정상일(아키텍처 5.9절) |
| `D_NEXT` | 2026-12-24 | `D0`의 다음 거래일(S11의 자동 해제) |
| `D_HOLIDAY`, `D_SAT`, `D_LAST`, `D_LATE_OPEN` | 2026-12-25, 2026-12-26, 2026-12-30, 2027-01-04 | 아키텍처 5.9절 |
| `D_NO_CALENDAR` | 2029-03-05 | 시드에 연도가 없는 평일(S16) |
| `SEED0` | 20261223 | 기본 seed(`SIM_SEED` 기본값과 같다) |
| `DAY_START`, `DAY_END` | `"08:20"`, `"16:05"` | 가상 하루의 시작·끝(KST, 아키텍처 7.8절) |
| `CANARY` | 5.5절 | 테스트 실행 전체에 주입하는 카나리 비밀 값 |

### 2.5 라이브러리 함정 (연구 노트 INDEX의 문장. 이 문서가 닿는 것만)

- SQLite: "DO NOT Share the ledger's write connection with the LangGraph saver" · "DO NOT Let several processes open a fresh file at once: run one migrate step first" — 그래서 템플릿 원장을 한 번 만들어 복사한다(5.4절).
- LangGraph: "pass `durability=\"sync\"`" · "DO NOT `Command(resume=None)` … or `Command(resume={})`" · "Give the saver its own aiosqlite connection and its own file; close it, or the process hangs at exit"(연결 누수 검사가 잡는다, 5.5절).
- APScheduler: "Pass `timezone=KST` to the scheduler **and** to every trigger instance" · "the default `misfire_grace_time` is 1 s"(8.2절의 일치 테스트).
- httpx·FastAPI: "DO NOT Use `ASGITransport` to test timeouts, lifespan or streaming"(그래서 6.4절의 클라이언트는 ASGI를 직접 구동한다).
- anthropic: "Pass `api_key` and `base_url` explicitly in tests; the sandbox sets `ANTHROPIC_BASE_URL`"(`scrub_environment`가 지운다).

---

## 3. W0-06 — 골격, 가드, 검사 명령

### 3.1 디렉터리와 `__init__.py`

`src/kiwoom_agent/` 아래에 다음 디렉터리를 만들고 각각 **0바이트** `__init__.py`를 둔다(이미 있는 `core/`와 최상위는 그대로): `obs`, `runtime`, `storage`, `storage/repos`, `vtime`, `market`, `broker`, `broker/kiwoom`, `broker/resilience`, `broker/starterkit`, `llm`, `notify`, `sim`, `marketdata`, `portfolio`, `risk`, `control`, `execution`, `stops`, `approval`, `agent`, `reporting`, `scheduler`, `api`, `app`, `testkit`. 데이터 디렉터리(`storage/migrations`, `storage/seeds`, `sim/scenarios`)에는 `__init__.py`를 두지 않으며 그 파일의 주인이 만든다. 그 밖에 `tests/unit/guards/`, `scripts/`, `kit/.gitkeep`(0바이트)을 만든다.

### 3.2 `pyproject.toml` (웨이브 0 이후 동결)

지금 파일에서 바꾸는 부분만 적는다. `[project]`의 의존성 범위, `[build-system]`, `[tool.mypy]`는 그대로 둔다. `coverage`는 설치돼 있지 않으므로 넣지 않는다(커버리지 관문 없음).

```toml
[tool.uv]
environments = ["sys_platform != 'emscripten'"]   # 브라우저용 파이썬에서만 필요한 의존성을 잠금에서 뺀다

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
timeout = 60
addopts = "-q --strict-markers --strict-config --import-mode=importlib"
filterwarnings = ["error"]          # 예외 줄은 실제로 난 경고에만, 모듈 정규식과 범주를 좁혀 추가한다(요청 파일)
markers = [
  "guard: 정적 가드(L0)",
  "unit: 단위(L1)",
  "contract: 계약(L2)",
  "integration: 실제 루프백 소켓·실 APScheduler·OS 프로세스(L3)",
  "e2e: 조립 루트 전체 + 시뮬레이터, 시나리오 S01~S20(L4)",
]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "ASYNC", "RUF", "SIM", "PT", "TID251"]

[tool.ruff.lint.flake8-tidy-imports.banned-api]
# 값은 전부 같은 모양: { msg = "Clock/WallClock/IdFactory/Rng 포트를 쓴다 (ARCHITECTURE 5.1)" }
# 키: "time.time", "time.time_ns", "time.monotonic", "time.monotonic_ns", "time.perf_counter", "time.sleep",
#     "datetime.datetime.now", "datetime.datetime.utcnow", "datetime.datetime.today", "datetime.date.today",
#     "asyncio.wait_for", "asyncio.timeout", "asyncio.timeout_at", "asyncio.to_thread",
#     "asyncio.create_task", "asyncio.ensure_future",
#     "uuid.uuid1", "uuid.uuid4", "os.urandom", "secrets.token_hex", "secrets.token_urlsafe", "secrets.token_bytes",
#     "random.random", "random.uniform", "random.randint", "random.randrange", "random.choice", "random.shuffle",
#     "random.SystemRandom"

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["B011", "TID251"]                      # tests/는 AST 가드(3.4.2절)의 축소 목록으로 막는다
# TID251을 끄는 프로덕션 파일 = 3.4.2절 허용 표의 파일 전부(한 줄에 하나씩, 같은 순서로 적는다)
```

검증된 사실(2026-12-22, 설치된 버전): `tests/unit/core` 전부가 `-W error`와 `TZ=Pacific/Kiritimati`에서 통과하고, 런타임 의존성 전부의 import가 `-W error`에서 경고 없이 된다. 그래서 예외 목록은 빈 채로 시작한다.

`uv.lock`은 `uv lock`으로 만든다(공유 가상환경을 고치지 않는다. 네트워크가 없어 만들 수 없으면 `docs/modules/W0-06.md`에 기록하고 요청 파일을 낸다).

### 3.3 그 밖의 공유 파일

| 파일 | 내용 |
|---|---|
| `tests/conftest.py` | 정확히 한 줄 + 개행: `pytest_plugins = ["kiwoom_agent.testkit.pytest_plugin"]`. 검증된 사실: 이 등록은 `pytest`, `pytest tests/unit/x`, 노드 id 지정, `-m e2e`, 하위 디렉터리에서의 실행, 다른 작업 디렉터리에서 `-c`/`--rootdir` 지정 모두에서 동작한다(`rootdir`의 `tests/conftest.py`가 초기 conftest로 읽힌다) |
| `.gitignore` | 지금 내용에 추가: `*.sqlite3`, `*.sqlite3-wal`, `*.sqlite3-shm`, `.env*`, `!.env.example`, `kit/*`, `!kit/.gitkeep`, `/data/`, `/state/`(앞의 `/`가 없으면 이름이 같은 소스 디렉터리까지 가려진다), `web/dist/`, `web/e2e/shots/`, `.coverage`. 기존 `.env` 줄은 `.env*`로 바꾼다 |
| `.dockerignore` | `.git`, `.venv`, `**/__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `**/node_modules`, `web/dist`, `data`, `state`, `*.sqlite3*`, `**/*.sqlite3*`, `.env*`, `**/.env*`, `kit/*`, `!kit/.gitkeep`, `docs/research`(`**/`가 없는 줄은 저장소 루트에서만 맞는다). `tests/`와 `scripts/`는 **넣지 않는다**(이미지의 test 단계가 쓴다) |
| `kit/.gitkeep` | 0바이트 |

### 3.4 가드 4종 (`tests/unit/guards/`)

공통: 각 파일은 자기만으로 완결된다(서로 import하지 않는다). 저장소 루트는 `Path(__file__).resolve().parents[3]`. 대상 파일을 `ast.parse`로 읽고(실행하지 않는다), 위반은 `"<경로>:<줄> <규칙 id> <설명>"` 목록으로 모아 한 번에 실패시킨다. 없는 디렉터리는 건너뛴다(웨이브 초반에도 통과해야 한다). 각 가드는 **자기 검사**를 가진다: 위반을 담은 작은 소스 문자열을 같은 검사 함수에 넣어 잡히는지 확인하는 표 기반 테스트(규칙마다 양성 1개, 음성 1개).

**자기 범위 판정**: 환경 변수 `CHECK_OWN`(빈칸으로 구분한, 저장소 루트 기준 경로들. `check.sh --own`이 준다. 3.5절)이 있으면 그 경로(디렉터리면 그 아래)의 위반만 실패로 세고, 나머지는 `note: <위반>` 줄로 찍기만 한다. 파일 하나를 보는 검사의 경로는 그 파일이다(F2 그 `conftest.py`, F4 `pyproject.toml`, F5 `.gitignore`·`.dockerignore`·`kit/`, F6 `scripts/check.sh`, F7 `testkit/pytest_plugin.py`). 변수가 없으면 전부 실패다. 자기 검사는 이 변수와 상관없이 언제나 돈다.

#### 3.4.1 `test_architecture.py` — import 계층

1. `src/kiwoom_agent/**/*.py`마다 모듈 경로에서 최상위 패키지 `P`를 얻는다. 모든 깊이의 `Import`·`ImportFrom`(함수 안, `TYPE_CHECKING` 블록 포함)과 문자열 리터럴 인자의 `importlib.import_module("…")`·`__import__("…")`를 import로 센다. 상대 import는 절대 이름으로 푼다.
2. 계층 표(아키텍처 4.1절): `core` 0 · `obs`, `runtime`, `storage`, `vtime`, `market` 1 · `broker`, `llm`, `notify`, `sim` 2 · `marketdata`, `portfolio`, `risk`, `control` 3 · `execution`, `stops`, `approval`, `agent`, `reporting` 4 · `scheduler`, `api` 5 · `app` 6 · `testkit` X.
3. 규칙(괄호는 아키텍처 4.3절의 번호):

| id | 규칙 |
|---|---|
| A1 (1) | `kiwoom_agent.Q…`를 import하면 `layer(Q) < layer(P)` 이거나 `Q == P`여야 한다 |
| A2 (2) | 예외는 셋뿐: `sim` → `kiwoom_agent.broker.kiwoom.spec`(그 모듈만) · `broker/resilience/**`는 `broker.kiwoom`·`broker.starterkit`을 import하지 않는다(`broker` 안의 다른 방향은 허용) · `testkit/**`은 A1·A7에서 면제 |
| A3 (2) | `kiwoom_agent.testkit`을 import할 수 있는 것은 `testkit/**`과 `app/simday.py`뿐이고, `simday`는 `testkit.invariants`만. `testkit/invariants.py`와 `testkit/ledger_views.py`는 `pytest`·`_pytest`를 import하지 않고 `kiwoom_agent` 안에서는 `core`, `sim`, `reporting.invariants`, 서로만 import한다 |
| A4 (4) | `agent/**`, `stops/**`, `approval/**`은 `kiwoom_agent.execution`을 import하지 않는다(A1에 포함되지만 메시지를 따로 낸다) |
| A5 (5) | `api/**`와 `scheduler/**`는 `core`와 계층 1만. `api/**`는 추가로 `langgraph`, `anthropic`, `apscheduler`, `websockets`를 import하지 않는다 |
| A6 (6) | `app/doctor.py`는 `core`, `obs`, `broker`, `storage`, `reporting.invariants`만. `app/simday.py`는 `core`, `app.trader`, `sim`, `vtime`, `testkit.invariants`, 그리고 `storage.migrate`(그 모듈만)만. `testkit`을 뺀 나머지 `app/*`는 A1만 적용 |
| A7 (7) | 서드파티 격리: `httpx` → `broker/kiwoom/http.py`, `notify/telegram_client.py`, `llm/openai_compat.py`, `sim/front_inproc.py` · `websockets` → `broker/kiwoom/ws.py`, `sim/front_server.py` · `anthropic` → `llm/anthropic_model.py` · `langgraph` → `agent/graph.py`, `agent/runtime.py`, `storage/checkpoints.py` · `apscheduler` → `scheduler/aps_driver.py` · `aiosqlite` → `storage/db.py`, `storage/checkpoints.py`, `storage/backup.py`, `vtime/tracked_sqlite.py` · `fastapi`, `starlette`, `uvicorn` → `api/**`. `testkit/**`은 이 규칙의 대상이 아니다(A2) |
| A8 | 설치돼 있지 않은 라이브러리의 import는 `src/`와 `tests/` 어디에서도 금지: `h2`, `itsdangerous`, `multipart`, `jinja2`, `orjson`, `sse_starlette`, `asgi_lifespan`, `jwt`, `bcrypt`, `sqlalchemy`, `respx`, `pytest_httpx`, `telegram`, `aiogram`, `aiohttp`, `aiolimiter`, `pandas`, `numpy`, `exchange_calendars`, `holidays`, `langchain`, `hypothesis`, `coverage`, `xdist` |
| A9 | 리터럴이 아닌 인자의 동적 import는 `broker/starterkit/**`, `llm/kit_model.py`, `app/cli.py`, `app/doctor.py`, `testkit/**`에서만 |

#### 3.4.2 `test_time_sources.py` — 시간·난수·스레드·태스크 소스

별칭을 따라간다(`import time as t`, `from datetime import datetime as dt`, `from asyncio import sleep`). 호출 그룹:

| 그룹 | 잡는 호출 |
|---|---|
| TIME | `datetime.now`, `datetime.utcnow`, `datetime.today`, `date.today`, `time.time`, `time.time_ns`, `time.monotonic`, `time.monotonic_ns`, `time.perf_counter`, `time.sleep`, `asyncio.sleep(x)`(`x`가 리터럴 `0`·`0.0`이 아니면), `asyncio.wait_for`, `asyncio.timeout`, `asyncio.timeout_at`, 수신자와 무관한 `.call_later(…)`·`.call_at(…)` |
| THREAD | `asyncio.to_thread`, `.run_in_executor(…)`(수신자가 `super()`인 위임은 제외), `threading.Thread(…)`, `concurrent.futures.*Executor(…)` |
| RANDOM | `random` 모듈의 함수 호출 전부(`random.Random(seed)`처럼 인자를 준 인스턴스 생성은 허용, `random.SystemRandom`은 금지), `uuid.uuid1`, `uuid.uuid4`, `os.urandom`, `secrets.*` |
| TASK | `asyncio.create_task`, `asyncio.ensure_future`, 이름이 `loop`이거나 `_loop`로 끝나는 수신자의 `.create_task(…)`(`TaskGroup`의 `tg.create_task`는 허용) |

허용 표(이 표가 유일한 허용 목록이다. 경로는 `src/kiwoom_agent/` 기준):

| 그룹 | 면제 파일 |
|---|---|
| TIME | `core/clock.py`, `runtime/watchdog.py`, `runtime/heartbeat.py`, `app/lifecycle.py`, `app/healthcheck.py`, `api/**`, `vtime/**`, `sim/front_server.py`, `broker/kiwoom/http.py`, `broker/kiwoom/ws.py`, `notify/telegram_client.py`, `llm/anthropic_model.py`, `llm/openai_compat.py` (아키텍처 5.1절 그대로) |
| THREAD | `storage/**`, `broker/starterkit/adapter.py`, `llm/kit_model.py`(동기 킷 모델. `agent.md` 4.4절), `api/auth.py`, `runtime/watchdog.py`(감시 스레드 자체), `vtime/tracked_sqlite.py` |
| RANDOM | `core/ids.py`, `api/auth.py` |
| TASK | `runtime/tasks.py`, `vtime/**`(`ensure_future`로 대상 감싸기), `core/clock.py` |

`testkit/**`과 `app/simday.py`는 어느 그룹에서도 면제가 아니다. 실제 시간이 필요하면 `SystemClock()`(`core/clock.py`)의 메서드를 부른다. `tests/**`에는 TIME 그룹만 적용한다(면제: 가드 대상 자체를 시험하는 `tests/unit/vtime/**`뿐). 검증된 사실: 현재의 `tests/unit/core`는 이 규칙을 지킨다(`asyncio.sleep(0)`만 쓴다).

#### 3.4.3 `test_wire_names.py` — 한 모듈 규칙(W-1)

1. `kiwoom_agent.broker.kiwoom.spec`을 import해 `ALL_WIRE_NAMES`를 읽는다(모듈이 없으면 정규식 검사만 한다).
2. 일반 낱말 제외: `core`의 모든 모델 필드 이름, 모든 enum 값, 설정 이름(소문자)과 겹치는 와이어 이름은 문자열 전체 일치 검사에서 뺀다(`core`는 정의상 와이어를 모른다). 뺀 이름 목록은 테스트 출력에 한 줄로 남긴다.
3. 검사 대상: `src/kiwoom_agent/**`에서 `broker/kiwoom/**`와 `sim/**`을 뺀 전부(`core/settings.py` 포함), 그리고 `tests/**`에서 `tests/unit/broker/**`, `tests/unit/sim/**`, `tests/integration/kiwoom_http/**`, `tests/integration/kiwoom_ws/**`를 뺀 전부(`tests/contract/kiwoom/**`와 `tests/e2e/**`도 검사한다 — 와이어 이름이 필요하면 `spec`의 상수와 시뮬레이터가 내보내는 표를 이름으로 참조한다).
4. 위반: (a) 문자열 리터럴(dict 키, f-string의 상수 부분 포함)의 **전체 값**이 2의 결과 집합에 있다. (b) 문자열 리터럴·주석·독스트링 어디든 아키텍처 2.3절 W-1의 정규식 두 개 중 하나가 맞는다(이 검사는 파일 텍스트 전체에 한다).

#### 3.4.4 `test_shared_files.py` — 공유 파일

| id | 검사 |
|---|---|
| F1 | `src/kiwoom_agent/**/__init__.py`는 전부 0바이트. 3.1절의 디렉터리마다 존재한다 |
| F2 | `tests/**/__init__.py` 없음. `conftest.py`는 `tests/conftest.py` 하나뿐이고 내용이 3.3절과 바이트 단위로 같다 |
| F3 | `tests/` 아래의 모든 파일이 2.1절의 배치에 맞는다(모르는 최상위 디렉터리, `tests/unit/<없는 패키지>/`, 20개 밖의 e2e 이름, e2e 번호 중복을 거부) |
| F4 | `pyproject.toml`: `asyncio_mode = "auto"`, `--import-mode=importlib`, `--strict-markers`, `filterwarnings`의 첫 항목이 `"error"`, 마커 5개, `TID251` 선택, `[project.optional-dependencies]`에 A8의 이름이 없다 |
| F5 | `.gitignore`와 `.dockerignore`에 `*.sqlite3`, `.env*`, `kit/*`가 있고 `.gitignore`에 `!.env.example`이 있다. `kit/`에 추적되는 파일은 `.gitkeep`뿐(`git ls-files kit`; git이 없으면 건너뜀) |
| F6 | `scripts/check.sh`가 실행 가능하고 3.5절의 영역 이름을 전부 안다(`scripts/check.sh --list` 출력과 대조) |
| F7 | `testkit/pytest_plugin.py`의 픽스처 이름 집합이 5.6절의 동결 목록과 **같다**(AST로 `@pytest.fixture` 함수 이름을 읽는다. 더 많아도 적어도 실패) |

### 3.5 `scripts/check.sh`와 검사 명령 행렬

`scripts/check.sh <area>…`는 유일한 수용 명령이다(다른 러너는 이것을 감쌀 뿐이다). `bash`, `set -euo pipefail`, 저장소 루트로 이동 후 실행. 파이썬은 `${CHECK_PYTHON:-.venv/bin/python}`. 없는 경로는 `skip: <경로>`를 찍고 넘어간다(`sim`의 가상 하루는 `app/simday.py`, `web`은 `web/package.json`이 없으면 건너뛴다). 직접 지정한 영역에서 실행한 명령이 하나도 없으면 종료 코드 2다. 복합 영역(`py`, `all`) 안에서는 건너뛴 하위 영역을 실패로 보지 않고 끝에 `skipped: …` 한 줄로 요약한다. `--strict`를 주면 건너뛴 것이 하나라도 있을 때 실패한다(웨이브 5와 릴리스). `--strict`는 `CHECK_STRICT=1`을 내보낸 채 검사를 돌린다(`frontend.md` 3.2절의 `check:drift`가 읽는다: 비교 도구가 없으면 건너뛰지 않고 실패한다). pytest 종료 코드 5(수집 0건)는 실패로 본다. 영역을 여러 개 주면 차례로 돌리고 하나라도 실패하면 실패한다. `--list`는 영역 이름을 한 줄에 하나씩 찍는다.

| 영역 | 실행하는 것(한 영역 안의 서로 독립인 명령은 동시에 돌리고, 결과를 모아 차례로 찍는다) |
|---|---|
| `<package>` (3.1절의 최상위 이름 + `core`) | ① `ruff check src/kiwoom_agent/<p> tests/unit/<p>` ② `ruff format --check` 같은 경로 ③ `mypy --follow-imports=silent src/kiwoom_agent/<p>` ④ `TZ=Pacific/Kiritimati pytest tests/unit/guards tests/unit/<p>` |
| `lint` | `ruff check src tests`, `ruff format --check src tests` |
| `types` | `mypy`(설정의 `files`) |
| `guards` | `pytest tests/unit/guards` |
| `unit` | `TZ=Pacific/Kiritimati pytest tests/unit` |
| `contract` | `TZ=Pacific/Kiritimati pytest tests/contract` |
| `integration` | `pytest tests/integration` |
| `e2e` | `pytest tests/e2e` |
| `sim` | 위의 `<package>` 검사를 먼저 돌리고, 이어서 가상 하루를 돌린다. `py`·`all` 안에서는 가상 하루만 돈다(패키지 검사는 `lint`·`types`·`unit`이 이미 했다). `app/simday.py`가 없으면 가상 하루만 건너뛰고 패키지 검사로 판정한다. `--list`에는 한 번만 나온다. 가상 하루: (`kiwoom-agent`는 콘솔 스크립트에 기대지 않고 `"$PY" -c 'import sys; from kiwoom_agent.app.cli import main; sys.exit(main(sys.argv[1:]))'`로 부른다) `kiwoom-agent sim day --json --data-dir <임시1>`을 `PYTHONHASHSEED=1`로, 같은 명령을 `<임시2>`와 `PYTHONHASHSEED=2`로 한 번 더 → 둘 다 종료 코드 0, `ok == true`, `round_trips >= 1`, `ledger_digest`와 `journal_digest`가 서로 같음 → `APP_DOTENV=false KIWOOM_ENV=sim TRADING_MODE=live STATE_DIR=<임시1>/state kiwoom-agent export --data-dir <임시1> --date <보고서의 trade_date>`가 종료 코드 0이고, 만들어진 묶음 `<임시1>/sim-live/reports/<trade_date>/`의 `orders.csv`와 `decisions.csv`에 머리글 아래 데이터 행이 1개 이상 있다(완료의 정의 (1)·(3)). 날짜는 언제나 보고서의 것을 준다(빼면 `sim`에서는 `SIM_TRADE_DATE`, 그 밖에는 오늘을 내보낸다. `ops.md` 10.1절). 빈 묶음은 실패다. 임시 디렉터리는 `mktemp -d`로 만들고 끝나면 지운다 |
| `web` | `web/package.json`이 있으면 `npm --prefix web run check`(스크립트 이름은 `frontend.md`가 정한다. 없으면 `skip`) |
| `py` | `lint` → `types` → `unit` → `contract` → `integration` → `e2e` → `sim`의 가상 하루 |
| `all` | `py` → `web` |

**패키지 범위의 검사**: `scripts/check.sh --own <경로>…`. `<package>` 검사는 그 최상위 디렉터리 전체를 보므로, 같은 웨이브의 여러 패키지가 한 영역을 나눠 가지면 형제의 미완성 파일 때문에 실패한다. 그때 패키지 하나의 완료는 이것으로 판정한다(부록 A 규칙 6). 경로는 자기 소유 `src` 파일과 자기 테스트 파일이고 디렉터리도 된다(저장소 루트 기준). 다음을 동시에 돌린다.

1. `ruff check`와 `ruff format --check`: 준 경로의 `.py`만.
2. `mypy --follow-imports=silent`: 준 경로 중 `src/` 아래의 `.py`만. 없으면 건너뛴다.
3. `CHECK_OWN="<준 경로들>" TZ=Pacific/Kiritimati pytest tests/unit/guards <준 경로 중 tests/ 아래의 것>`: 형제의 테스트를 수집하지 않으므로 형제의 모듈이 등록한 SQL도 불러오지 않는다(`Database`의 문장 자가 검사는 import된 모듈의 문장 전부를 본다). 가드는 준 경로의 위반만 실패로 센다(3.4절).

없는 경로가 있거나 `tests/` 아래의 경로가 하나도 없으면 아무것도 돌리지 않고 종료 코드 2다(테스트 없이 완료를 선언하지 못한다). 영역 이름과 섞어 쓰지 않는다.

`mypy --follow-imports=silent`는 **따라 들어간** 파일의 오류만 감춘다. 아직 없는 모듈의 import는 함수 안의 지연 import라도 `import-not-found` 오류다. 그래서 같은 웨이브의 아직 없을 수 있는 모듈을 지연해 쓰는 코드는 `importlib.import_module("<리터럴>")`로 적는다(가드는 이것도 import로 센다. 3.4.1절 1번). 전체 검사(`types`)는 웨이브 끝에 steward가 돌린다.

어디서 무엇을 돌리는가:

| 때 | 명령 | 기대 시간 |
|---|---|---|
| 패키지 완료 선언(부록 A 규칙 6) | 그 웨이브에서 영역을 혼자 맡았으면 `scripts/check.sh <영역>`, 여러 패키지가 나눠 가졌으면 `scripts/check.sh --own <자기 src·테스트 파일들>`(웹 패키지는 `frontend.md` 12절의 범위 한정 검사). 그리고 자기 문서의 수용 검사(이 문서의 패키지는 11절) | 1분 이하 |
| 웨이브 끝의 합동 관문(steward) | `scripts/check.sh lint types unit`. W1과 W2의 끝에는 `web`, W4의 끝에는 `sim`을 더하고, W5의 끝에는 `all` 하나로 대신한다. `contract`는 W5-01이 `tests/contract/`를 만들기 전에는 돌린 명령이 없어 종료 코드 2다 | 3~15분 |
| 이미지의 test 단계(`deploy.md`) | `CHECK_PYTHON=python scripts/check.sh lint types unit`. W5-01 뒤(릴리스 검사 TS01)에는 `contract`도 준다 | 5분 이하 |
| 릴리스(W5-05) | `scripts/check.sh --strict all` → `scripts/verify_release.sh`. `e2e` 전체가 360초 안에 끝나는지(2.3절)도 여기서 본다 | — |

### 3.6 testkit 스텁 3개와 동결되는 것

W0-06은 세 파일을 **아래 범위까지 동작하는 상태**로 만든다. W1-06이 이어받아 5절대로 완성한다. 스텁이 고정하는 것은 (1) 5.6절의 픽스처 이름·범위·반환 형, (2) 5.4·5.5절의 함수 시그니처다. 이름은 이후 바꿀 수 없다.

| 파일 | W0-06이 만드는 것 | W1-06이 채우는 것 |
|---|---|---|
| `testkit/guards.py` | 5.5절 **전부**(표준 라이브러리, `pytest`, `core`만 필요하다. 자동 픽스처가 웨이브 0부터 동작해야 하므로 스텁이 아니다) | `test_guards.py`(5.7절)와 유지보수 |
| `testkit/db.py` | 5.4절의 시그니처 전부, 본문은 `raise NotImplementedError("W1-06")` | 본문 |
| `testkit/pytest_plugin.py` | 5.6절의 모든 픽스처 정의와 훅. 자동 픽스처 4개와 훅은 완전히 동작하고, 나머지 픽스처는 5.6절의 "지연 import" 열대로 함수 안에서 import해 위임한다(대상이 아직 없으면 그 픽스처를 쓴 테스트만 `ImportError`·`NotImplementedError`로 실패한다) | 유지보수만(픽스처 이름·범위는 못 바꾼다) |

플러그인 규칙(동결): **모듈 수준에서는 `pytest`, 표준 라이브러리, `kiwoom_agent.core`, `kiwoom_agent.testkit.guards`만 import한다.** 다른 것은 전부 픽스처 함수 안에서 import한다. 모든 패키지가 같은 작업 트리에서 동시에 일하므로, 플러그인의 import가 깨지면 전원의 테스트가 멈춘다.

### 3.7 W0-06 테스트와 수용

| 테스트 | 단언 |
|---|---|
| 가드 4종의 자기 검사(3.4절) | 규칙마다 양성 소스는 잡히고 음성 소스는 통과 |
| `test_shared_files.py::test_check_script_lists_areas` | `scripts/check.sh --list`가 3.5절의 이름과 같다 |
| `test_shared_files.py`의 `--own` 시험 | 준 경로만 ruff·mypy·pytest에 넘어가고 `CHECK_OWN`이 그 경로들이다. 없는 경로, `tests/` 경로 없음, 영역 이름과 섞음은 아무것도 돌리지 않고 종료 코드 2 |
| 가드마다 `CHECK_OWN` 시험 | 같은 위반 목록이 자기 경로면 실패, 남의 경로면 `note:` 한 줄을 찍고 통과, 변수가 없으면 실패 |
| `test_shared_files.py`의 `--strict` 시험 | `--strict`로 돌린 검사의 환경에는 `CHECK_STRICT=1`이 있고, 그냥 돌리면 없다 |
| `test_shared_files.py`의 가상 하루 시험(대역 CLI) | `export`가 0으로 끝나도 `orders.csv`나 `decisions.csv`에 데이터 행이 없으면 실패 |
| 수용 | `scripts/check.sh guards`, `scripts/check.sh core`, `scripts/check.sh all`이 종료 코드 0(이 시점의 `all`은 `lint`, `types`, `unit`만 실제로 돌고 나머지는 `skip`. `unit`은 `tests/unit/core`와 가드). `scripts/check.sh --own src/kiwoom_agent/testkit/pytest_plugin.py tests/unit/guards`도 0. `python -W error -c "import kiwoom_agent.testkit.pytest_plugin"`이 된다 |

---

## 4. W1-04 — 가상 시간 (`vtime/`, `testkit/virtual.py`)

설계 요지(시제품으로 검증함, 4.11절 끝): **루프 자신의 시계(`loop.time()`, `call_later`)는 실제 시간 그대로 둔다.** 가상 시간은 `VirtualClock`이 가진 별도의 타이머 힙이고, selector가 "루프가 한가한 지점"마다 그 힙을 한 묶음씩 터뜨린다. `api/**`와 전송 계층이 실제 타이머를 쓰는 `--serve`가 같은 루프에서 돌아야 하므로 `loop.time()`을 가상화하지 않는다.

### 4.1 공개 이름 (다른 패키지가 import하는 것은 이것뿐)

```python
# vtime/quiescence.py
class Quiescence:                                   # 루프 스레드에서만 쓴다
    @property
    def inflight(self) -> int: ...                  # 추적 중인 스레드 작업 수
    def begin(self) -> int: ...                     # 순서 있는 작업(SQLite)을 적는다 → 순번. 시작은 제 차례에 한다(4.2절)
    async def end(self, seq: int) -> None: ...      # 더 낮은 순번이 전부 넘겨질 때까지 기다린 뒤 끝낸다. 예외 없음
    def enter(self) -> None: ...                    # 순서 없는 작업(executor) 시작
    def leave(self) -> None: ...

# vtime/clock.py
class VirtualClock:                                 # core.clock.Clock + WallClock(가상 시간에 묶인 구현)
    def __init__(self, start: datetime, *, auto: bool = True) -> None: ...
    auto: bool                                      # 읽기 전용
    quiescence: Quiescence                          # 읽기 전용
    def now(self) -> datetime: ...                  # aware UTC
    def monotonic(self) -> float: ...               # 시작부터의 가상 초
    async def sleep(self, seconds: float) -> None: ...
    async def sleep_until(self, instant: datetime) -> None: ...
    async def wait_for[T](self, awaitable: Awaitable[T], timeout_s: float) -> T: ...
    def wall_now(self) -> datetime: ...             # == now()
    def wall_monotonic(self) -> float: ...          # == monotonic()
    async def advance(self, seconds: float) -> None: ...        # 수동 모드 전용
    async def advance_to(self, instant: datetime) -> None: ...  # 수동 모드 전용
    def hold(self, charge_s: float = 0.0) -> AbstractAsyncContextManager[None]: ...
    def pending_timers(self) -> int: ...
    def next_due(self) -> datetime | None: ...

def hold_if_virtual(clock: Clock, charge_s: float = 0.0) -> AbstractAsyncContextManager[None]: ...
    # clock이 VirtualClock이면 clock.hold(charge_s), 아니면 빈 컨텍스트. 조립 루트가 agent.md의 HoldFn으로 묶어 주입한다

class Pace:                                         # 가상 초 / 실제 초
    def __init__(self, speed: float) -> None: ...   # speed > 0, 아니면 ValueError
    @classmethod
    def for_span(cls, virtual_s: float, wall_s: float) -> "Pace": ...

class ScaledClock:                                  # core.clock.Clock. 실제 타이머로 자는 배속 시계(SIM_CLOCK=scaled)
    def __init__(self, start: datetime, speed: float, *, wall: WallClock | None = None) -> None: ...

# vtime/loop.py
RealIo = Literal["none", "timers", "sockets"]
class VirtualTimeError(RuntimeError): ...
class VirtualTimeStall(VirtualTimeError): ...       # .dump: str (태스크·시계 상태)
class VirtualTimeRunaway(VirtualTimeError): ...
class VirtualTimeLeak(VirtualTimeError): ...        # main이 끝났는데 남은 태스크
class RealIoForbidden(VirtualTimeError): ...
class VirtualTimeSelector(selectors.DefaultSelector): ...
class VirtualEventLoop(asyncio.SelectorEventLoop):
    def attach(self, clock: VirtualClock, *, real_io: RealIo = "none",
               pace: Pace | None = None, max_wall_s: float | None = None) -> None: ...
    def detach(self) -> None: ...
def run_virtual[T](main: Callable[[VirtualClock], Awaitable[T]], *, start: datetime, auto: bool = True,
                   real_io: RealIo = "none", pace: Pace | None = None, max_wall_s: float | None = None,
                   leak_check: bool = True, debug: bool = False) -> T: ...

# vtime/tracked_sqlite.py
class TrackedConnection(aiosqlite.Connection): ...
def tracked_connect(database: str | Path, *, iter_chunk_size: int = 64, **kwargs: Any) -> TrackedConnection: ...
    # aiosqlite.connect와 같은 모양(await 하거나 async with). storage가 주입받는 connect 호출체의 가상 시계용 구현

# testkit/virtual.py
VIRTUAL_DEFAULT_START: Final[datetime]              # 2026-12-23 08:20 KST (core.timeutil.kst_instant로 계산)
def virtual(fn=None, *, start: datetime | None = None, auto: bool = True,
            real_io: RealIo = "none", leak_check: bool = True): ...
```

`real_io` 모드:

| 모드 | 실제 FD 등록 | 실제 타이머(`call_at` 양수 지연) | 정체 감지 | 쓰는 곳 |
|---|---|---|---|---|
| `"none"`(기본) | 예외 | 예외 | 켬 | 단위·계약·e2e, `sim day` |
| `"timers"` | 예외 | 허용 | 켬 | 같은 루프에 `api` ASGI 앱을 올린 e2e(S09·S10·S19). API 호출은 `clock.hold()` 안에서만(6.4절) |
| `"sockets"` | 허용 | 허용 | 끔 | `sim day --serve` |

### 4.2 `Quiescence` — SQLite 작업을 한 번에 하나씩 돌린다

상태: `_inflight: int`, `_next: int`(다음에 내줄 순번), `_head: int`(지금 돌고 있거나 다음에 돌 순번), `_starting`·`_ending: dict[int, Future[None]]`(시작할 차례와 넘겨질 차례를 기다리는 작업), `_changes: int`(무엇이든 움직일 때마다 오른다. 멈춘 작업을 가려내는 데 쓴다).

1. 순서 있는 작업은 루프가 한가할 때만 제출한 순서대로 하나씩 시작하고, 끝나면 다시 한가할 때 넘긴다. 작업 하나는 `begin()`(순번을 받는다) → `_start(seq)`(제 차례까지 기다린다) → 스레드의 일 → `end(seq)`(더 낮은 순번이 전부 넘겨질 때까지 기다린다)이다.
2. `_step()`: selector가 한가한 지점마다 한 번 부른다. 맨 앞 작업을 한 걸음 보낸다 — `_head`가 시작을 기다리면 시작시키고, 넘겨지기를 기다리면 넘긴 뒤 `_head += 1`, `_inflight -= 1`. 움직인 것이 없으면 거짓이다. 시계가 붙지 않은 루프에서는 차례가 오는 즉시 나아간다.
3. `enter()`/`leave()`: `_inflight`만 올리고 내린다(순서 없음. executor 작업용. 스레드 함수가 루프의 일을 기다릴 수 있어 순서를 주면 서로를 기다린다).

효과: 연결이 여럿이어도 문장이 겹쳐 돌지 않고, 앞 작업의 뒤처리가 끝나야 다음 작업이 돈다. 그 사이 `_inflight > 0`이므로 가상 시간은 가지 않는다. 넘기는 순서만 맞추는 것으로는 모자란다: 스레드가 겹쳐 돌면 한 연결의 읽기가 다른 연결의 커밋을 보는지가 스레드의 빠르기에 달린다. 호출자가 취소돼도 순번은 제 차례에 넘어간다(4.7절).

### 4.3 `VirtualClock`

상태: `_epoch`(시작 UTC), `_now_us: int`(시작부터의 마이크로초), `_heap: list[tuple[due_us, kind, seq, Future[None]]]`(`kind` 0 = sleep, 1 = 기한), `_seq`, `_holds: int`, `_manual: tuple[target_us, Future[None]] | None`. 시간은 정수 마이크로초로만 계산한다(부동소수 누적 없음).

| 메서드 | 알고리즘 |
|---|---|
| `now()` / `monotonic()` | `_epoch + _now_us` / `_now_us / 1e6` |
| `sleep(s)` | `s <= 0`이면 `await asyncio.sleep(0)` 한 번 하고 돌아온다. 아니면 `due = _now_us + ceil(round(s × 1e6, 3))`(양수는 최소 1 µs로 올림. `round`가 없으면 `2.007 × 1e6` 같은 값이 1 µs 늦게 깬다), `(due, 0, seq, fut)`를 넣고 `await fut`. 호출자가 취소되면 퓨처가 취소되고 힙에서는 나중에 버려진다 |
| `sleep_until(t)` | `t − now()`를 정수 마이크로초로 구해(`total_seconds()`를 거치지 않는다) 그만큼 잔다. 이미 지났으면 한 번 양보 |
| `wait_for(aw, timeout_s)` | ① `task = asyncio.ensure_future(aw)` ② `due = _now_us + ceil(round(max(0, timeout_s) × 1e6, 3))`로 `kind=1` 타이머를 넣는다 ③ `task`의 완료 콜백과 타이머가 같은 대기 퓨처를 깨운다 ④ 깨어나면 타이머를 취소한다. `task.done()`이면 `task.result()` ⑤ 아니면 `task.cancel()` 후 끝날 때까지 기다리고(예외는 회수해 삼킨다), 그 사이 결과로 끝났으면 결과를 돌려주고, 아니면 `TimeoutError` ⑥ 호출자가 취소되면 타이머를 취소하고 `task`를 취소·대기한 뒤 `CancelledError`를 다시 올린다. `core.clock.SystemClock.wait_for`와 관찰 가능한 동작이 같아야 한다 |
| `advance(s)` | `auto`이면 `RuntimeError`. 이미 진행 중인 `advance`가 있으면 `RuntimeError`. `s < 0`이면 `ValueError`. `_manual = (_now_us + ceil(round(s × 1e6, 3)), fut)`; `await fut`. `advance(0)`은 "지금 순간을 한가해질 때까지 돌린다" |
| `hold(charge_s)` | 진입: `_holds += 1`. 이탈: `_holds -= 1`; 정상 종료이거나 `Exception`이면 `charge_s > 0`일 때 `await self.sleep(charge_s)`; 취소(`BaseException`)면 청구하지 않는다. `_holds > 0`인 동안: 가상 시간 정지(모든 태스크에 대해), 정체 감지 정지, 실제 FD·타이머 허용 |

**두 단계 묶음**(동시 완료 규칙의 구현): selector는 힙 맨 위의 `(due, kind)`가 같은 타이머만 한 번에 터뜨린다. 정렬 키가 `(due, kind, seq)`이므로 같은 순간의 sleep(0)이 전부 먼저 깨고, 루프가 다시 한가해진 뒤에야 같은 순간의 기한(1)이 깬다. 그래서 "기한과 같은 순간에 끝나는 작업"은 루프를 몇 바퀴 더 돌아야 끝나더라도 결과가 이긴다. 기한이 1 µs라도 이르면 `TimeoutError`다.

selector가 부르는 내부 메서드(패키지 밖에서 쓰지 않는다): `_next_due_us() -> int | None`(취소된 퓨처를 버리며 맨 위를 본다), `_fire(due_us) -> None`(`_now_us = max(_now_us, due)` 후 맨 위와 같은 `(due, kind)`를 `seq` 순으로 `set_result`), `_manual_target() -> int | None`, `_finish_manual() -> None`.

### 4.4 `VirtualTimeSelector`와 `VirtualEventLoop`

`VirtualEventLoop.__init__`은 `VirtualTimeSelector()`를 만들어 `SelectorEventLoop`에 넘긴다. 시계가 붙지 않은 동안 selector는 부모와 똑같이 동작한다(통과 모드).

`select(timeout)` — CPython의 `_run_once`는 준비된 콜백이 있거나 멈추는 중이면 `timeout=0`을, 아니면 가장 이른 **실제** 타이머까지의 시간 또는 `None`을 넘긴다(3.13의 `asyncio/base_events.py`에서 확인). 따라서 `timeout > 0` 또는 `None`이 곧 "준비된 콜백 없음"이다.

1. `timeout is not None and timeout <= 0` → 바쁨 계수 `_spins += 1`(1,024회마다 마지막 한가한 지점 이후 실제 시간이 `VTIME_BUSY_REAL_S`를 넘었는지 본다. 넘으면 6의 실패 절차) → `return super().select(0)`.
2. 시계가 없으면 `return super().select(timeout)`.
3. 한가한 지점 기록(`_last_idle_real = time.monotonic()`, `_spins = 0`). `max_wall_s`를 넘었으면 6.
4. `quiescence._step()`이 참이면 `return []`. SQLite 작업 하나를 시작했거나 넘긴 것이고, 그 뒤처리가 끝난 다음의 한가한 지점에서 다음 걸음을 간다(4.2절).
5. 진행 판단:
   - `clock._holds > 0` 또는 `quiescence.inflight > 0` → 7(실제 대기). 추적 작업이 하나도 시작하거나 끝나지 않은 채 `VTIME_INFLIGHT_REAL_S`를 넘게 이어지면 6(쉬지 않고 이어지는 짧은 작업은 멈춘 것이 아니다. `hold` 동안은 세지 않는다).
   - `events = super().select(0)`이 있으면 그대로 반환(이미 와 있는 실제 I/O와 스레드 깨움이 가상 시간보다 먼저다).
   - 자동: `due = clock._next_due_us()`. 없으면 정체 계수(8). 있으면 ① `due`가 시작에서 `VTIME_MAX_SPAN_S`를 넘으면 `VirtualTimeRunaway`로 6(이 검사가 먼저다. 뒤면 한도를 넘는 타이머를 실제 시간으로 기다린 끝에 실패한다) ② `pace`가 있고 `pace`가 정한 실제 시각이 아직이면 `super().select(min(남은 시간, VTIME_IDLE_POLL_S, timeout))`의 결과를 반환(터뜨리지 않는다) ③ `clock._fire(due)`, 정체 계수 초기화, `return []`.
   - 수동: 진행 중인 `advance`가 없으면 정체 계수(8). 있으면 `due <= target`인 묶음이 있을 때 `_fire(due)` 후 `return []`, 없으면 `_now_us = target`으로 맞추고 `advance`를 끝낸 뒤 `return []`.
6. 실패 절차(`_fail(exc)`): 처음이면 태스크 덤프(태스크 이름, 코루틴 이름, 스택 위 3프레임, 시계의 `now`·타이머 수·`inflight`·`holds`)를 `exc.dump`에 담아 `_failure`에 기록하고, main 태스크를 `cancel(msg)`하고, 배수 모드(자동 진행 강제, 페이싱 끔, 정체 한도 `VTIME_DRAIN_REAL_S`)로 바꾼 뒤 `return []`. 배수 모드에서 다시 실패하면 `select()`에서 그 예외를 **그대로 던진다**(루프 밖으로 나간다).
7. 실제 대기: `return super().select(VTIME_IDLE_POLL_S if timeout is None else min(timeout, VTIME_IDLE_POLL_S))`.
8. 정체 계수(`real_io == "sockets"`면 생략하고 7): 처음이면 시각을 기록하고 7. 이미 기록돼 있고 `VTIME_STALL_REAL_S`를 넘었으면 `VirtualTimeStall`로 6.

실제 I/O 차단(시계가 붙어 있고 `_holds == 0`일 때만 적용):

| 지점 | 규칙 |
|---|---|
| `VirtualTimeSelector.register()` | `real_io != "sockets"`이면 `RealIoForbidden`(루프의 self-pipe는 `attach` 전에 등록되므로 해당 없음) |
| `VirtualEventLoop.call_at(when, …)` | `real_io == "none"`이고 `when − self.time() > VTIME_REAL_TIMER_SLACK_S`이면 `RealIoForbidden`(메시지에 콜백 이름. repr에는 묶인 객체의 비밀이 있을 수 있다). `call_later`는 CPython에서 `call_at`으로 위임되므로 따로 덮지 않는다 |
| `VirtualEventLoop.run_in_executor()` | 막지 않고 **추적한다**: `quiescence.enter()` → `super().run_in_executor(…)` → 완료 콜백에서 `leave()`. `asyncio.to_thread`도 이 경로다 |

검증된 사실: `httpx.AsyncClient`에 자체 전송(`httpx.AsyncBaseTransport` 구현)이나 `httpx.MockTransport`를 주면 제한 시간 설정이 있어도 `real_io="none"`에서 실제 타이머·소켓 없이 돈다(시뮬레이터의 프로세스 내 전면, `FakeTelegram`, 브로커 단위 테스트가 이 경로다). LangGraph의 `AsyncSqliteSaver`도 추적 연결 위에서 같다.

결정성의 근거: 한가한 지점마다 실행 가능한 태스크 집합은 그때까지의 사건으로 정해지고, SQLite 작업은 제출 순서로 하나씩 돌고, 타이머는 `(due, kind, seq)` 순서로 전달된다. executor 작업(`to_thread`, 동기 킷)의 결과는 도착하는 대로 오므로, 그것을 쓰는 실행은 예외다(해시를 비교하지 않는다). 남는 비결정 요인은 `set` 순회 순서(해시 무작위화)뿐이며 3.5절의 `sim` 영역이 해시 seed 둘로 잡는다.

### 4.5 `run_virtual`

1. `asyncio.Runner(loop_factory=VirtualEventLoop, debug=debug)`를 연다.
2. `clock = VirtualClock(start, auto=auto)`; `loop.attach(clock, real_io=…, pace=…, max_wall_s=…)`.
3. `runner.run(entry())` — `entry`는 현재 태스크를 main 태스크로 등록하고 `await main(clock)`.
4. `finally`(아직 붙어 있다. 배수 모드): 끝나지 않은 태스크가 있으면 전부 `cancel()`하고 `loop.run_until_complete(asyncio.gather(*left, return_exceptions=True))`. 정리 코드가 가상 시계에서 자도 깨어난다. 비동기 제너레이터도 떼기 전에 닫는다. 정리 전체를 `VTIME_BUSY_REAL_S`로 묶고, 그래도 남는 태스크는 루프의 등록에서 지운다(취소를 거부하는 태스크가 있으면 `Runner.close()`가 끝없이 기다린다).
5. `loop.detach()` — 이후 selector는 통과 모드다. `Runner.close()`의 기본 executor 종료(실제 300초 타이머)가 그래서 정상 동작한다.
6. 올리는 순서: `KeyboardInterrupt` → 기록된 실패(`VirtualTimeStall` 등) → main의 예외 → 정리 실패 → `leak_check`이고 4에서 남은 태스크가 있었으면 `VirtualTimeLeak(태스크 이름들)` → 결과 반환.

`max_wall_s`: 실제 경과가 넘으면 `VirtualTimeStall("wall budget")`으로 6의 절차를 탄다. `pace`와 함께 쓰지 않는다(`ValueError`).

### 4.6 `Pace`와 `ScaledClock`

- `Pace(speed)`: `attach` 때 실제 기준 `t0_real`과 가상 기준 `t0_us`를 잡는다. 가상 `due`를 터뜨려도 되는 실제 시각 = `t0_real + (due − t0_us) / 1e6 / speed`. 계산이 느려 뒤처지면 기다리지 않고 따라잡는다. `Pace.for_span(27_900, 60)`은 08:20~16:05를 실제 60초에 맞춘다(`sim day --wall 60`).
- `ScaledClock(start, speed, wall=None)`: `wall`의 기본은 `SystemClock()`. `monotonic() = (wall.wall_monotonic() − 기준) × speed`, `now() = start + monotonic()`, `sleep(s)` = 실제 `asyncio.sleep(s / speed)`, `sleep_until(t)` = 남은 가상 시간을 다시 계산하며 잔다(`SystemClock.sleep_until`과 같은 루프), `wait_for(aw, timeout_s)` = `SystemClock.wait_for`와 같은 알고리즘에 실제 기한 `timeout_s / speed`. 가상 루프와 무관하게 어떤 루프에서도 돈다. 생성은 조립 루트가 한다(`ops.md`).

### 4.7 `tracked_connect`

`aiosqlite` 0.22.1에서 확인한 사실: 연결은 `Thread` 하위 클래스가 아니고 데몬이 아닌 작업 스레드를 가진다. 모든 작업은 `async _execute(fn, *args, **kwargs)`를 거치고, `_connect()`와 `stop()`만 큐에 직접 넣는다. `close()`는 `_execute(self._conn.close)` 뒤에 `stop()`을 부른다. 스레드는 결과를 `future.get_loop().call_soon_threadsafe`로 돌려준다(selector의 self-pipe를 깨운다).

`TrackedConnection`은 `_execute`, `_connect`, `close` 셋을 `_track(clock, make)`로 감싼다:

1. `clock = 현재 루프가 시계가 붙은 VirtualEventLoop이면 그 시계, 아니면 None`. `None`이거나 이미 추적 중(`ContextVar _TRACKING`이 참)이면 `return await make()`.
2. 이름이 `vtime.tracked`인 내부 태스크를 **빈 문맥**(`_TRACKING`만 참)에서 띄운다: `n = q.begin()` → `await q._start(n)` → `await make()` → `finally: await q.end(n)`. 부른 쪽의 문맥을 물려주면, 문맥으로 앱의 태스크를 찾아 취소하는 `reap`(6.2절)이 스레드에서 아직 도는 작업까지 끊는다.
3. 그 태스크가 끝날 때까지 기다린다. 호출자가 취소되면 기억만 하고 계속 기다린다(스레드가 문장을 끝내기 전에 떠나지 않는다).
4. 기억한 취소가 있으면 다시 올리고, 아니면 결과를 돌려준다.

**쓰기 차례**: `BEGIN IMMEDIATE`·`BEGIN EXCLUSIVE`는 같은 파일의 다른 추적 연결이 쓰기 트랜잭션을 끝낼 때까지 루프에서 기다린다(파일은 `PRAGMA database_list`의 경로로 알아본다). 문장이 하나씩 도므로, 스레드에서 잠금을 기다리면 잠금을 쥔 쪽이 `COMMIT`을 시작하지 못해 `busy_timeout`을 다 쓰고 `database is locked`로 끝난다(trader와 api가 원장을 함께 여는 S09·S10·S19). 차례는 그 트랜잭션을 끝낸 문장(커밋, 롤백, 실패한 `BEGIN`)이나 닫기가 넘긴다.

여는 중에 취소되면 열린 연결을 닫고 취소를 올린다(부른 쪽은 연결을 받지 못하므로 닫지 않으면 스레드가 남는다).

**재진입 규칙**: 추적 중인 작업 안에서 시작된 작업은 따로 추적하지 않는다. `close()`가 안에서 `_execute`를 부르므로, 이 규칙이 없으면 안쪽 작업이 바깥 작업의 순번을 기다리고 바깥은 안쪽을 기다려 교착한다(시제품에서 실제로 났다).

`tracked_connect`는 시계가 없는 루프에서는 보통의 `aiosqlite` 연결과 같게 동작한다. `aiosqlite`의 비공개 표면에 기대므로 `test_tracked_sqlite.py::test_aiosqlite_private_surface`가 버전(`0.22.`)과 세 메서드의 존재·시그니처를 고정한다. 깨지면 `sim day`도 큰 소리로 실패해야 한다(조용한 우회 금지).

### 4.8 `@virtual` (`testkit/virtual.py`)

1. `async def`가 아니면 데코레이션 시점에 `TypeError`.
2. 원래 시그니처에서 `clock` 매개변수를 뺀 것을 `wrapper.__signature__`로 둔다(pytest가 `clock`을 픽스처로 찾지 않게). `functools.wraps` 뒤에 `__wrapped__`를 지운다.
3. `wrapper(*args, **kwargs)`는 **동기** 함수다: `run_virtual(main, start=start or VIRTUAL_DEFAULT_START, auto=auto, real_io=real_io, leak_check=leak_check)`를 부르고, `main(clock)`은 원래 함수가 `clock`을 받으면 `kwargs["clock"] = clock`을 넣어 `await`한다.
4. `wrapper.__kiwoom_virtual__ = True`(플러그인의 누수 검사가 루프 단위 검사를 `run_virtual`에 맡겼음을 안다).

`pytest.mark.parametrize`, 클래스의 메서드, 동기 픽스처와 함께 동작한다(시제품에서 `filterwarnings = error`로 확인). `testkit/virtual.py`는 `core`와 `vtime`만 import한다.

### 4.9 상수 (전부 `vtime/loop.py`의 모듈 상수. 환경 설정이 아니다)

| 이름 | 값 | 뜻 |
|---|---|---|
| `VTIME_STALL_REAL_S` | 5.0 | 타이머도 추적 작업도 없이 실제 시간이 흐른 한도(아키텍처 14.3절) |
| `VTIME_MAX_SPAN_S` | 172,800.0 | 시작부터 진행할 수 있는 가상 시간(아키텍처 14.3절) |
| `VTIME_IDLE_POLL_S` | 0.05 | 진행 못 할 때 실제 대기의 한 조각 |
| `VTIME_BUSY_REAL_S` | 10.0 | 한가한 지점 없이 돈 실제 시간 한도(`while True: await asyncio.sleep(0)` 같은 공회전). 끝난 뒤 정리 전체의 한도이기도 하다(4.5절 4번) |
| `VTIME_INFLIGHT_REAL_S` | 30.0 | 추적 작업이 하나도 움직이지 않는 한도 |
| `VTIME_DRAIN_REAL_S` | 2.0 | 실패 뒤 정리 단계의 정체 한도 |
| `VTIME_REAL_TIMER_SLACK_S` | 0.001 | 이보다 짧은 `call_at`은 "곧"으로 본다 |

### 4.10 실패 처리

| 실패 | 감지 | 대응 |
|---|---|---|
| 정체(영영 오지 않을 것을 기다림) | 4.4절 8 | `VirtualTimeStall` + 덤프. 테스트는 실패, `sim day`는 종료 코드 1 |
| 공회전 | 4.4절 1 | 같음(메시지 `no idle point`) |
| 스레드 작업이 안 끝남 | 4.4절 5 | 같음(메시지 `tracked operation stuck`) |
| 폭주(타이머가 끝없이 생김) | 4.4절 5 | `VirtualTimeRunaway` |
| 실제 소켓·타이머 사용 | 4.4절 표 | `RealIoForbidden`이 **호출한 자리에서** 난다(스택이 범인을 가리킨다) |
| 추적되지 않은 SQLite 연결 사용(`aiosqlite.connect` 직접) | 스레드 결과가 오기 전에 시간이 갈 수 있어 결과가 실행마다 달라진다. 정적으로는 가드 A7(`aiosqlite` import 격리)이, 동적으로는 5.6절의 연결 누수 검사가 잡는다 | 그 연결을 `connect` 주입으로 바꾼다 |
| main이 끝났는데 태스크가 남음 | 4.5절 4 | 취소·정리 후 `VirtualTimeLeak` |
| `aiosqlite` 판올림으로 비공개 표면이 바뀜 | `test_aiosqlite_private_surface` | 구현을 새 표면에 맞춘다. 요청 없이 고칠 수 있다(자기 파일) |

### 4.11 테스트 (플러그인 픽스처에 기대지 않고 `run_virtual`을 직접 부른다)

| 파일 | 케이스(→ 단언) |
|---|---|
| `test_clock.py` | `test_timers_fire_in_due_then_seq_order` · `test_sleep_rounds_up_to_one_microsecond`(`sleep(1e-9)` 뒤 `monotonic() == 1e-6`) · `test_sleep_nonpositive_yields_once` · `test_wait_for_result_wins_on_same_instant`(기한과 같은 순간에 끝나고 루프 5바퀴가 더 필요한 대상 → 결과) · `test_wait_for_times_out_one_microsecond_earlier`(대상은 취소 완료) · `test_wait_for_caller_cancel_cancels_target`(`pending_timers() == 0`) · `test_wait_for_matches_system_clock_table`(완료·예외·취소·기한 표를 `SystemClock`과 `VirtualClock`에 돌려 결과 종류가 같다) · `test_manual_advance_settles_each_instant`(1초 주기 + `advance(3.2)` → 1.0, 2.0, 3.0에서만 실행) · `test_advance_rejected_in_auto_mode` · `test_hold_freezes_time_then_charges`(취소로 나오면 청구 없음) · `test_scaled_clock_speed`(가짜 `WallClock` 주입, 실제 대기 없음) |
| `test_loop.py` | `test_time_only_advances_when_idle` · `test_stall_detected_with_dump`(한도는 monkeypatch로 0.2초, 덤프에 태스크 이름) · `test_busy_spin_detected` · `test_runaway_detected` · `test_wall_budget` · `test_real_socket_forbidden` · `test_real_timer_forbidden` · `test_timers_mode_allows_real_timer` · `test_executor_work_is_tracked`(스레드가 실제 0.2초 일하는 동안 가상 타이머가 깨지 않는다) · `test_leftover_tasks_reported` · `test_cleanup_can_sleep_on_virtual_clock` · `test_detached_loop_is_plain` · `test_deterministic_under_thread_jitter`(태스크 3개 + 추적 연결 2개, 스레드에 무작위 지연을 넣고 5회 → 사건 기록이 바이트 단위로 같다) |
| `test_quiescence.py` | `test_ordered_handover`(1번이 먼저 끝나도 0번이 먼저 넘겨진다) |
| `test_tracked_sqlite.py` | `test_time_frozen_during_statement` · `test_two_connections_ordered` · `test_close_does_not_deadlock` · `test_cancel_waits_for_statement` · `test_aiosqlite_private_surface` · `test_langgraph_saver_on_tracked_connection`(`AsyncSqliteSaver` + `interrupt()` + `Command(resume={"wake": …})` + `durability="sync"`가 `real_io="none"`에서 돌고 노드의 `clock.sleep(8)`만큼만 시간이 간다) |
| `test_pace.py` | `test_pace_waits_real_time` · `test_pace_catches_up`(가짜 실제 시계) |
| `tests/unit/testkit/test_virtual.py` | `test_injects_clock` · `test_manual_mode` · `test_parametrize` · `test_method_in_class` · `test_rejects_sync_function` · `test_sync_fixtures_work` |

시제품으로 확인한 것(설계 근거): 1초 주기 타이머 27,900개(가상 하루) + 추적 SQLite가 실제 0.44초. 동시 완료, 순서 전달, 정체 감지, 소켓·실제 타이머 차단, 수동 진행, executor 추적, LangGraph saver 케이스가 시제품에서 통과했다.

수용(W1-04): `scripts/check.sh vtime`과 `scripts/check.sh --own src/kiwoom_agent/testkit/virtual.py tests/unit/testkit/test_virtual.py` 통과(`vtime`은 혼자 맡고 `testkit`은 W1-06, W1-10과 나눠 가진다), 위 표 전부.

---

## 5. W1-06 — testkit 기본

`testkit`은 무엇이든 import할 수 있지만(아키텍처 4.3절) 아래 표의 범위로 스스로 제한한다. 그래야 웨이브 1 안에서 서로를 기다리지 않는다.

| 파일 | import 범위 |
|---|---|
| `dates.py`, `ids.py` | `core`만 |
| `builders.py` | `core`, `testkit.dates`, `testkit.ids` |
| `guards.py` | 표준 라이브러리, `pytest`, `core` |
| `db.py` | `core`, `testkit.dates`, `testkit.guards`, `testkit.ids`, 그리고 **함수 안에서만** `storage.migrate`·`storage.db`·`storage.guard`·`vtime.tracked_sqlite`(같은 웨이브의 그 모듈들이 아직 없거나 깨져도 설정만 쓰는 테스트는 돈다) |
| `pytest_plugin.py` | 3.6절의 플러그인 규칙 |

### 5.1 `testkit/dates.py`

```python
D0, D_NEXT, D_HOLIDAY, D_SAT, D_LAST, D_LATE_OPEN, D_NO_CALENDAR: Final[date]     # 2.4절
DAY_START: Final = "08:20"
DAY_END: Final = "16:05"
def kst(day: date, hhmm: str) -> datetime: ...   # "HH:MM", "HH:MM:SS", "HH:MM:SS.ffffff"(KST) → aware UTC. 형식이 틀리면 ValueError
def utc(text: str) -> datetime: ...              # 27자 UTC 텍스트 → datetime (core.timeutil.parse_utc_text)
```

### 5.2 `testkit/ids.py`

```python
SEED0: Final = 20261223
SYM_A: Final = "990001"; SYM_B: Final = "990002"; SYM_C: Final = "990003"; SYM_ETF: Final = "990101"   # 빌더 기본 종목(가상의 코드)

class SeqIdFactory:                               # core.ids.IdFactory
    def __init__(self, start: int = 1) -> None: ...
    def token_hex(self, nbytes: int) -> str: ...  # n번째 호출 → format(n, "x").zfill(2 * nbytes) (넘치면 아래 자리만)
    def uuid(self) -> str: ...                    # "00000000000040008000" + 12자리 16진 n (하이픈 없는 32자. 포트의 계약)
    count: int                                    # 지금까지 호출 수

class SeqRng:                                     # core.ports_services.Rng
    def __init__(self, values: Sequence[float] = (0.5,)) -> None: ...   # 차례로 돌려쓴다. [0, 1) 밖이면 ValueError
    def random(self) -> float: ...
    def uniform(self, a: float, b: float) -> float: ...                 # a + (b − a) × 다음 값
```

### 5.3 `testkit/builders.py`

함수 하나가 `core` 모델 하나를 만든다. 규칙: ① 모든 인자는 키워드 전용 `**overrides`이고 모델 필드 이름 그대로다(모르는 이름은 `TypeError`) ② 기본값만으로 유효한 모델이 나오며 서로 맞는다(종목 `SYM_A`, 거래일 `D0`, 시각 `kst(D0, "09:30")`, 가격은 틱에 맞는 값, 수량 10) ③ 반드시 모델 생성자를 거친다(검증을 건너뛰는 `model_construct` 금지) ④ 중첩 필드는 다른 빌더로 만든다 ⑤ 상태가 있는 모델은 기본 상태에 맞는 필드만 채운다(`an_order(state=OrderState.FILLED)`는 `filled_qty`·`closed_at`도 맞춰 준다).

| 묶음 | 빌더 |
|---|---|
| 시장 | `an_instrument`, `a_quote`, `a_book`, `a_bar`, `some_bars(n, *, start_price=…, **overrides) -> tuple[Bar, ...]`, `a_market_day`, `a_session(day=D0) -> SessionInstants`(정상일 시각표), `a_symbol_status`, `a_fee_rate`, `a_tax_rate` |
| 거래 | `an_intent_draft`, `an_intent`, `a_verdict`, `an_order`, `an_order_action`, `a_fill`, `an_order_request`, `a_cancel_request`, `an_order_ack`, `a_cancel_ack`, `a_broker_order`, `a_broker_fill`, `an_order_event`, `a_risk_view` |
| 계좌 | `a_cash_balance`, `a_holding`, `a_holdings_snapshot`, `an_account_snapshot`, `a_balance_event`, `a_position`, `a_plan`, `a_symbol_block`, `a_reconcile_run`, `a_reconcile_diff`, `a_ledger_adjustment`, `a_foreign_order` |
| 에이전트 | `a_cycle_context`, `a_cycle_request`, `an_entry_proposal`, `a_holding_action`, `a_cycle_decision`, `a_model_call`, `a_decision_outcome`, `an_agent_run`, `a_decision_record`, `a_decision_item`, `an_approval` |
| 운영 | `a_command(payload, **overrides) -> NewCommand`(`core.commands.new_command` 경유), `a_command_record`, `an_event(payload, **overrides) -> NewEvent`, `an_event_record(payload, **overrides) -> EventRecord`(`core.events.to_record` 경유), `a_trading_state`, `a_job_slot`, `a_job_run`, `a_notification_draft`, `a_notification`, `a_heartbeat`, `an_auth_session`(대시보드 로그인 세션) |

**진입 제안의 기본값**(다른 문서와 e2e가 기대는 값이다. 바꾸지 않는다):

| 빌더 | 확신 | 크기 | 방식 | 손절 | 익절 | 기대 상승 | 최대 보유 | 그 밖 |
|---|---|---|---|---|---|---|---|---|
| `an_entry_proposal` | `medium` | `half` | `marketable_limit` | 3.0% | 6.0% | 5.0% | 3거래일 | 슬롯 `C01` |
| `an_intent_draft`(`purpose=ENTRY`) | `medium` | `half` | `marketable_limit` | 3% | 6% | 5% | 3거래일 | `source=AGENT`, `ref_price` 70,000원, `valid_until` = `D0` 09:30 + 기본 유효 시간. 시뮬레이터에 쓸 때는 뒤의 둘을 직접 준다(9.1절 "직접 제안") |

이 값은 기본 설정의 진입 규칙 B18~B23(`risk.md` 6.2절: 확신 `medium` 이상, 손절 1.5~6%, 익절÷손절 1.5 이상, 익절은 왕복 비용의 2배 이상, 기대 상승은 3배 이상(시뮬레이터의 요율로 약 3.2~3.5%), 보유 5거래일 이하)을 통과한다. `test_builders.py`가 설정의 기본값과 대조한다.

`tests/unit/testkit/test_builders.py`가 모든 빌더를 표로 돌려 (a) 기본값으로 생성되고 (b) `model_dump()` → `model_validate()` 왕복이 같음을 확인한다(`an_event`는 제외. `NewEvent.payload`는 이벤트마다 타입이 달라 덤프로 돌아오지 않는다. `an_event_record`가 대신 확인한다). 빌더가 없는 모델이 필요하면 그 테스트 파일 안에서 생성자를 직접 부른다(빌더 추가는 요청 파일). 이름 규칙은 `a_`/`an_` 하나다 — 다른 영역 문서가 `make_<x>`로 적은 빌더는 같은 모델의 `a_<x>`/`an_<x>`를 뜻한다(별칭을 두지 않는다).

### 5.4 `testkit/db.py`

```python
@dataclass(frozen=True, slots=True)
class LedgerFiles:
    data_dir: Path; state_dir: Path; profile: str; ledger_path: Path; checkpoint_path: Path

def base_settings_map(root: Path, **overrides: object) -> dict[str, object]: ...
    # KIWOOM_ENV=sim, TRADING_MODE=live, APP_DOTENV=false, DATA_DIR=root/"data", STATE_DIR=root/"state",
    # KIWOOM_MOCK_APP_KEY·KIWOOM_MOCK_APP_SECRET·ANTHROPIC_API_KEY = CANARY 값, 그 위에 overrides.
    # None은 그 설정을 뺀다. 설정 이름이 아니면 TypeError
def trader_settings(root: Path, **overrides: object) -> TraderSettings: ...   # TraderSettings.from_mapping(...)
def api_settings(root: Path, **overrides: object) -> ApiSettings: ...         # + DASHBOARD_SESSION_SECRET = CANARY 값
def migrate_ledger(settings: CommonSettings, *, ids: IdFactory | None = None,
                   wall: WallClock | None = None) -> LedgerFiles: ...   # 동기. storage.migrate.migrate(settings, wall=…, ids=…)
def template_ledger(cache_dir: Path) -> Path: ...                              # sim-live 원장을 한 번 만들어 둔 파일
def copy_ledger(template: Path, settings: CommonSettings) -> LedgerFiles: ...  # settings.ledger_path로 복사
def open_database(settings: CommonSettings, clock: Clock, *, process: ProcessKind = ProcessKind.TRADER,
                  wall: WallClock | None = None,
                  connect: Callable[..., Any] | None = None) -> AbstractAsyncContextManager[DatabasePort]: ...
def ledger_rows(ledger_path: Path, sql: str, params: Sequence[object] = ()) -> list[dict[str, object]]: ...   # 동기
```

- `migrate_ledger`는 testkit에서 `storage/migrate.py`의 진입점을 부르는 **유일한** 자리다(가정 S-1, 13절. `testkit`을 import하지 못하는 `app/simday.py`만 `prepare_run_dir`에서 같은 진입점을 따로 부른다). `ids`의 기본은 `SeqIdFactory()`라서 `ledger_id`와 `stream_epoch`이 실행마다 같다. `wall`의 기본은 `kst(D0, "00:00")`에 고정된 벽시계다(`db.py` 안의 작은 클래스: `wall_now()`는 그 순간, `wall_monotonic()`은 0.0) — 시드 행의 시각이 실행마다 같다. `LedgerFiles.state_dir`은 `TraderSettings`면 `state_dir`, 아니면 `data_dir` 옆의 `state`다(`STATE_DIR`은 trader 설정에만 있다).
- `template_ledger`: 마이그레이션 + 시드 적재는 수십 ms가 걸리므로 세션당 한 번만 하고(`ledger_template` 픽스처), 테스트마다 파일을 복사한다. 템플릿은 연결을 모두 닫은 뒤의 주 파일 하나다(`-wal`·`-shm` 없음 — 마지막 연결이 닫히며 체크포인트된다). 복사본의 프로필이 `sim-live`가 아니면(`TRADING_MODE=paper` 등) 복사하지 않고 새로 마이그레이션한다. 어느 프로필이든 이미 원장이 있거나 지워진 원장의 내용 있는 `-wal`이 남아 있으면 `FileExistsError`, 템플릿에 내용이 있는 `-wal`이 있으면 `ValueError`다.
- `open_database`는 `storage/db.py`의 `Database`를 여는 **유일한** 자리다(가정 S-2). `connect`의 기본은 `tracked_connect`, `wall`의 기본은 `clock`이 `WallClock`이면 그것, 아니면 `SystemClock()`. 나갈 때 닫는다. 돌려주는 객체는 구체 `Database`이며 형만 `DatabasePort`로 적는다.
- `ledger_rows`: 표준 `sqlite3` 읽기 전용 연결(`mode=ro`, `query_only`)을 호출마다 열고 닫아 `SELECT` 한 번을 돌린다(커밋된 것만 보인다). `SELECT`·`WITH`로 시작하지 않으면 `ValueError`. 웨이브 1~3의 단위 테스트가 **자기 영역의 표**를 확인할 때만 쓴다(2.2절 규칙 5).
- 테스트가 쓰는 경로(`DATA_DIR`, `STATE_DIR`, `KIWOOM_TOKEN_CACHE_PATH`)는 `root`(= `tmp_path`) 아래다. `root` 밖을 가리키거나 앞의 둘을 비우면 `ValueError`(`KIT_PATH`와 `API_WEB_DIST_DIR`은 읽기만 하므로 보지 않는다).

### 5.5 `testkit/guards.py`

```python
CANARY: Final[Mapping[str, str]] = {              # 설정 이름 → 값. 로그·원장·API 응답 어디에도 나오면 안 된다(I13)
    "KIWOOM_MOCK_APP_KEY": "CANARY-appkey-7f3a9c", "KIWOOM_MOCK_APP_SECRET": "CANARY-secret-2b8d1e",
    "ANTHROPIC_API_KEY": "sk-CANARY-llm-9a4c2f", "TELEGRAM_BOT_TOKEN": "123456789:CANARY-tg-5e1f0a7c9d",
    "DASHBOARD_SESSION_SECRET": "CANARY-session-0123456789abcdef0123456789abcdef",
    "DASHBOARD_PASSWORD": "CANARY-password-4d7e",   # 설정이 아니라 로그인에 쓰는 평문. 해시는 harness가 만든다
}
class NetworkBlocked(RuntimeError): ...
@dataclass(slots=True)
class NetworkLog:
    attempts: list[str]                           # 막힌 주소
def scrub_environment(monkeypatch: pytest.MonkeyPatch) -> tuple[str, ...]: ...
def block_network(monkeypatch: pytest.MonkeyPatch) -> NetworkLog: ...
async def eventually(pred: Callable[[], bool | Awaitable[bool]], *, timeout_s: float = 2.0,
                     interval_s: float = 0.005, what: str = "") -> None: ...
class LeakCheck:
    def __init__(self) -> None: ...               # 지금 살아 있는 스레드를 기억한다
    def problems(self) -> list[str]: ...          # 새로 생겨 아직 살아 있는 스레드(0.5초까지 join 후), 이름과 함께
class LogCheck(logging.Handler):
    records: list[logging.LogRecord]
    def problems(self) -> list[str]: ...
```

| 함수 | 동작 |
|---|---|
| `scrub_environment` | 이름이 `core.settings.KNOWN_PREFIXES`의 접두사로 시작하거나 접두사가 없는 설정(`core.settings.PREFIXLESS_NAMES`)이거나 별칭(`KIWOOM_MODE`, `APP_KEY`, `APP_SECRET`, `APP_KEY_MOCK`, `APP_SECRET_MOCK`, `ANTHROPIC_API_KEY`)이거나 `ANTHROPIC_`·`LANGSMITH_`·`LANGCHAIN_`으로 시작하는 이름, 대소문자 무관 `HTTP_PROXY`·`HTTPS_PROXY`·`ALL_PROXY`·`NO_PROXY`인 환경 변수를 `monkeypatch.delenv`로 지운다(테스트 뒤 복원). 지운 이름을 돌려준다. `APP_DOTENV`만은 지우지 않고 `false`로 둔다(없으면 설정 로더가 작업 디렉터리의 `.env`에서 개발자의 실제 키를 읽는다). `TZ`는 건드리지 않는다 |
| `block_network` | `socket.socket.connect`·`connect_ex`·`sendto`와 `socket.getaddrinfo`·`gethostbyname`·`gethostbyname_ex`·`gethostbyaddr`를 감싼다. `AF_UNIX`, `127.0.0.0/8`, `::1`, 이름 `localhost`만 통과. 그 밖은 `NetworkLog.attempts`에 적고 `NetworkBlocked`. 포트는 보지 않는다(고정 포트 금지는 리뷰와 `port=0` 관례로 지킨다) |
| `eventually` | 조리법 R 전용. `SystemClock().sleep(interval_s)`로 돌며 `pred`가 참이 되면 돌아온다. 기한이 지나면 `AssertionError(what)`. 가상 루프(`real_io="none"`)에서 부르면 `RealIoForbidden`이 난다 — 의도된 동작이다 |
| `LeakCheck.problems` | aiosqlite 연결을 닫지 않으면 그 작업 스레드가 남는다(연결 누수 = 스레드 누수). pytest-timeout의 스레드, 이름이 `pydevd`로 시작하는 스레드는 무시 |
| `LogCheck.problems` | 테스트 동안 루트 로거에 붙어서 ① `asyncio` 로거의 ERROR 중 메시지에 `Task was destroyed but it is pending` 또는 `exception was never retrieved`가 든 것(그 밖의 `asyncio` 오류는 테스트가 `log_records`로 직접 본다) ② `event == "db_tx_slow"`이고 `elapsed_ms > 1000`인 레코드 ③ 포맷된 메시지나 `args`·`extra`에 `CANARY` 값이 든 레코드(레코드의 로거 이름과 `event`만 보고한다. 값은 다시 찍지 않는다)를 문제로 돌려준다 |

### 5.6 `testkit/pytest_plugin.py` — 픽스처(동결 목록)와 훅

| 픽스처 | 범위 | 자동 | 돌려주는 것 | 지연 import |
|---|---|---|---|---|
| `_kia_env` | function | 예 | `None`. `scrub_environment` | — |
| `_kia_network` | function | 예 | `NetworkLog`. `block_network`. 테스트 뒤 `attempts`가 비지 않으면 실패(재시도 층이 `NetworkBlocked`를 삼켜도 드러난다) | — |
| `_kia_leaks` | function | 예 | `None`. pytest-asyncio의 루프를 닫기 직전에 남아 있던 태스크를 적고, 픽스처 값과 로그 레코드를 놓은 뒤 회수하고(`gc.collect()`), 회수하면서 난 경고와 예외도 이 테스트의 실패로 적는다. 그 셋과 `LeakCheck.problems()`가 비지 않으면 실패. 테스트가 시작한 스레드는 인터프리터가 종료할 때 기다리지 않는다(`Thread.daemon`은 그대로) | — |
| `_kia_logs` | function | 예 | `LogCheck`. 앞 테스트가 끈 로거를 되돌리고 루트 로거를 `INFO`로 둔다. 우리 로거는 `INFO`부터, 라이브러리는 `WARNING`부터 모은다. 테스트 뒤 `problems()`가 비지 않으면 실패 | — |
| `log_records` | function | — | `list[logging.LogRecord]`(`_kia_logs.records`). `[r for r in log_records if r.levelno >= logging.ERROR]`로 오류 로그 0건을 단언한다 | — |
| `canary` | session | — | `CANARY` | — |
| `ids` | function | — | `SeqIdFactory()` | `testkit.ids` |
| `rng` | function | — | `SeqRng()` | `testkit.ids` |
| `ledger_template` | session | — | `Path`(`template_ledger(tmp_path_factory.mktemp("ledger"))`) | `testkit.db` |
| `make_settings` | function | — | `Callable[..., TraderSettings]` = `partial(trader_settings, tmp_path)` | `testkit.db` |
| `make_api_settings` | function | — | `Callable[..., ApiSettings]` = `partial(api_settings, tmp_path)` | `testkit.db` |
| `ledger_path` | function | — | `Path`. `copy_ledger(ledger_template, make_settings())`의 `ledger_path` | `testkit.db` |
| `open_db` | function | — | `Callable[[Clock], AbstractAsyncContextManager[DatabasePort]]`. `ledger_path`를 먼저 만들고 `open_database(make_settings(), clock)`에 묶는다 | `testkit.db` |
| `sim_trader` | function | — | `Callable[..., AbstractAsyncContextManager[Harness]]` = `partial(testkit.harness.sim_trader, tmp_path=tmp_path, template=ledger_template)`(7.2절) | `testkit.harness` |
| `asgi_client` | function | — | `Callable[..., AsgiClient]` = `testkit.asgi.AsgiClient` | `testkit.asgi` |

async 픽스처는 없다(2.2절 규칙 2). 자동 픽스처의 순서는 `_kia_env` → `_kia_network` → `_kia_logs` → `_kia_leaks`(의존 관계로 고정). 누수 검사에서 `@virtual` 테스트의 태스크는 `run_virtual`이 이미 검사했다(`VirtualTimeLeak`). pytest-asyncio 테스트의 떠도는 태스크는 `_kia_leaks`가 잡는다(`asyncio.Runner`는 닫힐 때 남은 태스크를 말없이 취소하므로 로그도 경고도 나지 않는다).

훅:

| 훅 | 동작 |
|---|---|
| `pytest_collection_modifyitems` | 경로로 2.3절의 마커를 붙이고, 테스트에 `timeout` 마커가 없으면 계층의 제한 시간으로 `pytest.mark.timeout(n)`을 붙인다. 이미 있었다는 사실은 `item.stash`에 남긴다(붙인 뒤에는 둘을 구별할 수 없고, 아래의 느림 판정이 읽는다) |
| `pytest_fixture_setup`(wrapper) | 픽스처 값이 `asyncio.Runner`면(pytest-asyncio가 연 루프) 그 루프를 닫기 직전에 남은 태스크를 적는 정리를 건다(`_kia_leaks`가 읽는다) |
| `pytest_runtest_makereport`(wrapper) | `call` 단계가 통과했고, 스스로 붙인 `timeout` 마커가 없고, 계층의 느림 한도(2.3절)를 넘으면 보고서를 실패로 바꾸고 `"slow test: 1.23s > 2.0s"`를 적는다 |

### 5.7 W1-06 테스트와 수용

| 파일 | 케이스 → 단언 |
|---|---|
| `test_dates.py` | `kst(D0, "09:00")`가 `2026-12-23T00:00:00Z` · 고정 날짜의 요일 · 잘못된 형식은 `ValueError` · `TZ=Pacific/Kiritimati`에서도 같다 |
| `test_ids.py` | `SeqIdFactory`가 `IdFactory` 프로토콜을 만족하고 결정적 · `core.ids.new_approval_nonce(SeqIdFactory())` 같은 생성기가 받아들인다 · `SeqRng` 범위 검사 |
| `test_builders.py` | 5.3절의 두 표(진입 제안의 기본값은 `TraderSettings`의 기본 한도와 대조) |
| `test_db.py` | `migrate_ledger`가 WAL 원장을 만들고 `kv`의 프로필이 `sim-live` · `copy_ledger` 복사본 둘이 서로 독립 · `open_database`로 `db.write`가 커밋되고 나가면 스레드가 0 · `ledger_rows`가 커밋된 행만 보고 쓰기 문장은 `ValueError` · `root` 밖 경로는 `ValueError`(조리법 V) |
| `test_guards.py` | 환경: `KIWOOM_ENV=prod`와 `HTTPS_PROXY`를 넣어 두면 테스트 안에서는 없다 · 네트워크(자기 `block_network(monkeypatch)`로): `192.0.2.1:9` 연결이 `NetworkBlocked`, `127.0.0.1`의 `port=0` 서버 연결은 통과(`tests/unit`에서 실제 소켓을 쓰는 파일은 2.2절 규칙 3의 셋뿐이다) · `eventually` 성공·기한 · `LeakCheck`가 일부러 남긴 스레드를 보고 · `LogCheck`가 카나리 값이 든 로그를 보고 |
| `test_plugin.py` | `pytester` 없이: 수집된 항목에 마커와 `timeout`이 붙는다(자기 자신을 조회) · 픽스처 이름 집합이 5.6절과 같다(F7과 같은 검사의 실행 시점 판) |

수용: `scripts/check.sh --own src/kiwoom_agent/testkit/dates.py src/kiwoom_agent/testkit/ids.py src/kiwoom_agent/testkit/builders.py src/kiwoom_agent/testkit/db.py src/kiwoom_agent/testkit/guards.py src/kiwoom_agent/testkit/pytest_plugin.py tests/unit/testkit/test_dates.py tests/unit/testkit/test_ids.py tests/unit/testkit/test_builders.py tests/unit/testkit/test_db.py tests/unit/testkit/test_guards.py tests/unit/testkit/test_plugin.py` 통과(`testkit` 영역은 W1-04, W1-10과 나눠 가진다). `tests/unit/core`가 플러그인 아래에서 그대로 통과(자동 픽스처가 기존 테스트를 깨지 않는다).

---

## 6. W1-10 — testkit 가짜

import 범위: `events.py`는 `core`만, `fakes.py`는 `core`와 `testkit.events`(+ `FakeTelegram`의 응답 객체를 위해 함수 안에서 `httpx`), `crash.py`는 `core`와 `vtime.tracked_sqlite`, `asgi.py`는 `core`와 표준 라이브러리. 가짜는 포트의 계약(독스트링)을 지킨다 — 계약을 어기는 가짜로 통과한 테스트는 다음 웨이브에서 깨진다.

### 6.1 `testkit/fakes.py`

```python
class PortSpy[P]:                                  # 임의의 Protocol 포트를 흉내 낸다(전용 가짜가 없는 포트용)
    def __init__(self, port: type[P], /, **scripts: object) -> None: ...
    def as_port(self) -> P: ...
    def script(self, method: str, *results: object) -> None: ...    # 값 · 예외 인스턴스 · 호출체. 차례로 쓰고 마지막은 되풀이
    def calls(self, method: str | None = None) -> list[Call]: ...   # Call(method, args, kwargs)

class FakeBroker:                                  # BrokerPort. 상태를 직접 고쳐 쓰는 메모리 브로커
    def __init__(self, clock: Clock, *, ids: IdFactory | None = None) -> None: ...
    identity: AccountIdentity; instruments: list[Instrument]
    quotes: dict[str, Quote]; books: dict[str, BookTop]; minute_bars: dict[str, tuple[Bar, ...]]; daily_bars: dict[str, tuple[Bar, ...]]
    cash: CashBalance; holdings: list[Holding]
    open_orders: list[BrokerOrder]; fills: list[BrokerFill]; history: list[BrokerOrder]
    calls: list[Call]; placed: list[OrderRequest]; canceled: list[CancelRequest]
    def fail_next(self, method: str, error: BaseException, *, times: int = 1) -> None: ...
    def delay(self, method: str, seconds: float) -> None: ...        # 응답 전에 clock.sleep
    def on(self, method: str, handler: Callable[..., object]) -> None: ...   # 그 메서드를 통째로 바꾼다
    def hook(self, method: str, fn: Callable[[Call], None]) -> None: ...     # 기본 동작 전에 부른다(예외를 내도 된다)
    def gate(self, method: str) -> "Gate": ...                               # 그 메서드의 호출을 release()까지 붙잡는다
    def fill(self, broker_order_no: str, qty: int, price: int) -> BrokerFill: ...
class Gate:
    waiting: int                                   # 붙잡혀 있는 호출 수
    def release(self, count: int | None = None) -> None: ...   # None = 전부 풀고 관문을 없앤다

class FakeRealtime:                                # RealtimePort
    sinks: RealtimeSinks | None; plans: list[WatchPlan]
    def emit_quote(self, quote: Quote) -> None: ...          # emit_book, emit_order_event, emit_balance_event,
    def set_state(self, state: WsState, reason: str | None = None) -> None: ...   # emit_session, emit_vi도 같은 모양

class FakeWsConnector:                             # WsConnector
    connections: list["FakeWsConnection"]
    def fail_next(self, error: BaseException) -> None: ...
class FakeWsConnection:                            # WsConnection
    sent: list[str]; closed: tuple[int, str] | None
    def push(self, text: str) -> None: ...         # 서버 → 클라이언트 프레임
    def drop(self) -> None: ...                    # 다음 recv/send가 WsClosed

class ScriptedDecisionModel:                       # DecisionModel
    def __init__(self, clock: Clock, steps: Sequence["Step"] = (), *, at: Mapping[str, "Step"] | None = None,
                 default: "Step | None" = None, name: str = "scripted:v1",
                 on_crash: Callable[[], None] | None = None) -> None: ...
    at: dict[str, "Step"]                          # "HH:MM"(KST) → 그 분의 요청에 한 번 쓰는 단계. 실행 중에 더할 수 있다
    on_crash: Callable[[], None] | None            # 나중에 묶을 수 있다(Harness가 cell.die로 묶는다)
    requests: list[CycleRequest]; errors: list[str]; closed: bool
    def push(self, *steps: "Step") -> None: ...
@dataclass(frozen=True, slots=True)
class Step:
    kind: Literal["decide", "fail", "hang", "crash"]
    fn: Callable[[CycleRequest], CycleDecision] | None = None
    status: DecisionStatus = DecisionStatus.OK
    latency_s: float = 8.0
def decide(fn: Callable[[CycleRequest], CycleDecision], *, latency_s: float = 8.0) -> Step: ...
def hold(*, latency_s: float = 8.0) -> Step: ...            # decide(hold_decision)
def fail(status: DecisionStatus, *, latency_s: float = 1.0) -> Step: ...
def hang() -> Step: ...
def crash() -> Step: ...
def hold_decision(request: CycleRequest) -> CycleDecision: ...
def enter_decision(request: CycleRequest, *, symbol: str | None = None, **proposal: Any) -> CycleDecision: ...
def exit_decision(request: CycleRequest, *, symbol: str | None = None, **action: Any) -> CycleDecision: ...

class RecordingNotifier:                           # NotifierPort
    def __init__(self, *, enabled: bool = True) -> None: ...
    drafts: list[NotificationDraft]; flushed: int
class RecordingEvents:                             # EventPublisher. 원장 없이 이벤트를 모은다
    def __init__(self, clock: Clock, bus: EventBus | None = None) -> None: ...
    records: list[EventRecord]
    def log(self) -> EventLog: ...
class DirectBus:                                   # EventBus. 백그라운드 태스크 없음
    published: list[EventRecord]; errors: list[BaseException]
    async def drain(self) -> None: ...             # 밀린 전달을 발행 순서대로 await한다
class SpyDatabase:                                 # DatabasePort. 실제 Database를 감싼다
    def __init__(self, inner: DatabasePort) -> None: ...
    writes: list[WriteCall]                        # WriteCall(durable: bool, critical: bool, ok: bool)
    def fail_write(self, nth: int, error: BaseException) -> None: ...   # nth번째(1부터) write를 fn 실행 전에 실패시킨다

class FakeTelegram:                                # httpx.AsyncBaseTransport 모양(handle_async_request, aclose)
    def __init__(self, clock: Clock, *, token: str, chat_id: int = 1001, user_id: int = 2002) -> None: ...
    sent: list["TgMessage"]; requests: list[Call]
    def say(self, text: str, *, chat_id: int | None = None, user_id: int | None = None, age_s: float = 0.0) -> int: ...
    def press(self, message: "TgMessage", label_or_data: str, *, user_id: int | None = None) -> int: ...
    def redeliver(self, update_id: int) -> None: ...
    def fail_next(self, method: str, *, status: int = 500, retry_after: int | None = None, times: int = 1) -> None: ...
    def last(self, containing: str = "") -> "TgMessage": ...
@dataclass(slots=True)
class TgMessage:
    message_id: int; chat_id: int; text: str; buttons: tuple[tuple[str, str], ...]; at: datetime; edits: list[str]

class FakeWallClock:                               # WallClock. 가상 시계와 독립인 수동 벽시계
    def __init__(self, start: datetime) -> None: ...
    def advance(self, seconds: float) -> None: ...
```

| 가짜 | 의미 |
|---|---|
| `PortSpy` | 포트의 메서드가 코루틴 함수면 async, 아니면 동기 메서드를 만든다(`inspect`). 대본이 없는 메서드를 부르면 `AssertionError("unexpected call …")`. 예외 인스턴스는 던지고, 호출체는 같은 인자로 불러 그 값을(awaitable이면 기다려) 돌려준다. 프로퍼티는 `scripts`의 같은 이름 값 |
| `FakeBroker` | 조회는 상태를 그대로 돌려준다(시세·호가의 `received_at`과 현금의 `as_of`는 응답한 시각으로, 시세의 `source`는 `rest`로 채운다. 없는 종목의 `get_quote`는 `BrokerRejected`). `place_order`는 주문번호를 `"0000001"`부터 매기고 `open_orders`에 잔량 = 수량으로 넣고 `OrderAck`를 준다. `cancel_order`는 미체결에서 빼고 `CancelAck`. `fill()`은 잔량을 줄이고 `fills`에 더한다(현금·보유는 테스트가 직접 고친다). `fail_next`의 오류는 `core.errors`의 것을 그대로 던진다(`BrokerAmbiguous`, `BrokerNotSent`, `BrokerRejected` …). 호출 순서: `calls` 기록 → `hook` → `gate` 대기(보낼 차례를 기다리는 자리. 퓨처, 타이머 없음) → 전송 직전 확인 → `delay`(보낸 뒤 응답을 기다리는 시간) → `fail_next` → `on` 또는 기본 동작. 전송 직전 확인에서 `deadline_at`이 지났으면 조회든 주문이든 `BrokerNotSent`(`limiter_timeout`), `may_send`가 거짓이면 `BrokerNotSent`(`gate_closed`)다. `delay`가 기한을 넘기면 기한에 `BrokerAmbiguous`다. 그래서 "차례를 기다리는 중"은 `gate`로, "전송 중"은 `delay`로 만든다. 모든 호출은 `calls`에 가상 시각과 함께 남는다 |
| `FakeRealtime` | `start(sinks)` 전의 `emit_*`는 `AssertionError`. `set_subscriptions`는 계획을 `plans`에 담고 전부 수락한 `WatchReport`를 준다. `set_state`를 부른 뒤에는 `LIVE`가 아니면 `registered`가 빈 보고를 준다. `set_state`는 `sinks.on_state_change(prev, new, reason)`를 부른다 |
| `FakeWsConnection` | `recv()`는 `asyncio.Queue`를 기다린다(타이머 없음). `drop()` 뒤에는 `core.errors.WsClosed` |
| `RecordingNotifier` | `enqueue`는 `drafts`에 담고 1을 돌려준다. `enabled=False`이거나 같은 채팅에 같은 `dedupe_key`를 다시 넣으면 담지 않고 0. `flush`는 `flushed`를 올리고 0 |
| `RecordingEvents`, `DirectBus` | `append(tx, event)`는 `core.events.to_record(event, event_id=n, ts=clock.now())`를 `records`에 담고 `n`을 돌려주며 `bus`가 있으면 `publish`한다(`tx`는 쓰지 않는다. 롤백의 의미가 필요한 테스트는 실제 저장소를 쓴다). `DirectBus.publish`는 쌓기만 하고, 테스트가 `await bus.drain()`을 부를 때 구독 핸들러를 차례로 await한다(핸들러 예외는 `errors`로) |
| `SpyDatabase` | `write`를 `inner`에 넘기며 인자와 성공 여부를 `writes`에 적는다. 시험하는 서비스에만 준다. 저장소(`Sqlite*Repo`)는 안쪽 `Database`로 만든다 |
| `ScriptedDecisionModel` | 단계 고르기: `kst_time_of(request.context.as_of)`의 `HH:MM`이 `at`에 있으면 그것을 꺼내 쓰고, 없으면 차례 대본의 다음 것, 그것도 없으면 `default`(기본 `hold()`). `decide`: `clock.sleep(latency_s)` 후 `DecisionOutcome(status=OK, value=fn(request), calls=(ModelCall 1건,), model_name=name)`. 그 `ModelCall`은 `provider="scripted"`, `prompt_version`·`schema_version` = `"scripted"`, 토큰·비용 0, 시각은 호출 전후의 `clock.now()`. `fail`: `latency_s` 후 그 `status`와 `value=None`. `hang`: `clock.sleep(request.deadline_s)` 후 `status=TIMEOUT`. `crash`: `on_crash()`를 부른다(`SimulatedCrash`가 올라간다 — 포트 계약의 유일한 예외, 프로세스 사망의 모사). `fn`이 예외를 내면 `errors`에 적고 `status=INTERNAL_ERROR`로 돌려준다(포트는 예외를 내지 않는다) |
| `hold_decision` 등 | `CycleDecision.snapshot_id = request.snapshot_token`으로 두어(검증기 V1) 유효한 `CycleDecision`을 만든다. `symbol`로 후보(진입)·보유(청산) 행을 찾아 그 슬롯을 쓰고, `None`이면 첫 행. 없으면 `LookupError`(후보 목록을 메시지에 담는다. 모델의 `errors`에 남아 테스트가 실패한다). 그래서 **그 시각에 후보 표에 있는 종목만** 대본으로 살 수 있다. 심사가 뺀 종목은 `IntentSink.propose`에 직접 제안한다(9.1절). 나머지 보유는 `HOLD` |
| `enter_decision`의 기본 제안(동결) | `conviction=high`, `size_bucket=half`, `entry_style=marketable_limit`, `stop_loss_pct=3.0`, `take_profit_pct=7.0`, `expected_move_pct=5.0`, `max_hold_days=1`, `evidence=[momentum]`. 기본 설정과 시뮬레이터의 요율에서 B18~B23(`risk.md` 6.2절)을 통과한다. `full`을 기본으로 하지 않는 이유: 15% 포지션은 매수 수수료와 한 틱만으로 자산의 0.05%를 잃어, 손실 한도를 낮춘 시나리오(S11)가 진입 순간에 멈춘다 |
| 그 밖의 포트 | 전용 가짜가 없는 포트(`RiskPort`, `TradingStatePort`, `MarketDataPort`, `MarketCalendarPort`, `CostPort`, `ReconcilerPort`, `IntentSink` …)는 `PortSpy`를 쓴다. 업무·벽 겸용 수동 시계는 조리법 M의 `clock`(`VirtualClock(auto=False)`)이다 |
| `FakeTelegram` | Bot API의 `getUpdates`(쌓인 업데이트가 있으면 즉시, 없으면 요청의 `timeout`초를 가상 시계로 기다린다), `sendMessage`, `editMessageText`, `editMessageReplyMarkup`, `answerCallbackQuery`, `getMe`에 답한다. 경로의 토큰이 `token`과 다르면 401. 모르는 메서드는 404로 답하고 `requests`에 남긴다. `say`의 `age_s`는 메시지의 `date`를 그만큼 과거로 둔다(F59·오래된 명령 시험). JSON POST 본문을 읽고 모르는 요청 필드(예: `link_preview_options`)는 무시한다. `reply_markup.inline_keyboard`에서 `TgMessage.buttons`를 만들고, `reply_markup` 없는 `editMessageText`는 버튼을 지운다. `getMe`는 `id`·`username`을 준다. 메시지의 `date`는 자기 시계의 초다. `getUpdates(offset=-1)`은 가장 새 업데이트 하나만 준다. `fail_next`의 응답 본문은 `{"ok": false, "error_code": <status>, "description": …}`이고 `retry_after`가 있으면 `"parameters": {"retry_after": n}`을 더한다. `update_id`는 10000부터 1씩 올린다(`notify_reporting.md` 가정 T-1). `parse_mode`가 `HTML`인 글에 모르는 태그, 짝이 맞지 않는 태그, 이스케이프를 빠뜨린 `<`가 있으면 400 `can't parse entities`, 태그와 이스케이프를 푼 길이가 4,096자를 넘으면 400 `message is too long`이다. 바뀐 것이 없는 수정은 400 `message is not modified`, 없는 메시지의 수정은 400 `message to edit not found`다. `chat_id`와 `user_id`가 같으면 `private`, 다르면 `group` 방이다(기본값은 다르다: 명령을 받게 하려면 `TELEGRAM_ALLOWED_USER_IDS`에도 `user_id`를 넣는다) |

### 6.2 `testkit/crash.py` — 프로세스 사망의 모사

e2e는 한 프로세스 안에서 돈다. "프로세스 종료"는 **그 화신(incarnation)이 바깥과 닿는 모든 경계를 한순간에 끊는 것**으로 모사한다. 실제 `SIGKILL`은 통합 계층이 따로 검증한다(8.2절).

```python
class SimulatedCrash(BaseException): ...           # except Exception에 잡히지 않는다
class ProcessCell:                                 # 화신 하나의 생사
    alive: bool
    def kill(self, reason: str = "") -> None: ...  # 동기. 이 순간부터 모든 경계가 SimulatedCrash
    def check(self) -> None: ...                   # 죽었으면 SimulatedCrash
    def die(self, reason: str = "") -> NoReturn: ...    # kill() 후 SimulatedCrash를 던진다
    async def wait_dead(self) -> None: ...
@dataclass(frozen=True, slots=True)
class RequestInfo:
    seq: int; method: str; path: str; headers: Mapping[str, str]
class CrashingConnect:                             # tracked_connect와 같은 모양의 호출체
    def __init__(self, cell: ProcessCell, *, on_commit: Callable[[], None] | None = None) -> None: ...
    connections: list[TrackedConnection]           # 지금까지 만든 연결(reap에 넘긴다)
    def __call__(self, database: str | Path, **kwargs: Any) -> TrackedConnection: ...
class CrashingTransport:                           # httpx.AsyncBaseTransport 모양. inner를 감싼다
    def __init__(self, inner: Any, cell: ProcessCell, *, before: Callable[[RequestInfo], None] | None = None,
                 after: Callable[[RequestInfo], None] | None = None) -> None: ...
class CrashingWsConnector:                         # WsConnector. inner를 감싼다
    def __init__(self, inner: WsConnector, cell: ProcessCell) -> None: ...
async def reap(cell: ProcessCell, tasks: Collection[asyncio.Task[Any]],
               connections: Collection[TrackedConnection]) -> None: ...
```

| 경계 | 살아 있을 때 | 죽은 뒤 |
|---|---|---|
| DB (`CrashingConnect`가 만든 연결) | 원시 핸들을 닫는 것을 뺀 모든 작업 앞뒤에서 `cell.check()`(닫기를 막으면 죽은 연결의 스레드가 샌다). 커밋이 끝나면(연결의 `commit` 메서드이거나 첫 낱말이 `COMMIT`·`END`인 문장) `on_commit()`을 **호출자에게 돌아가기 전에** 동기로 부른다 | 새 작업은 스레드에 가지 않고 `SimulatedCrash`. 스레드에서 이미 끝난 커밋은 유지된다(실제 충돌과 같다). 열린 트랜잭션은 `reap`이 핸들을 닫을 때 롤백된다 |
| HTTP (`CrashingTransport`) | `before(info)` → `inner.handle_async_request` → `after(info)` → 응답. 훅이 `cell.die()`를 부르면 그 자리에서 죽는다(`after`에서 죽으면 "요청은 닿았고 응답은 잃음") | `SimulatedCrash` |
| WS (`CrashingWsConnector`) | 통과 | `connect`·`send`·`recv`가 `SimulatedCrash`. `reap`이 셀에 등록된 `inner` 연결을 닫아 정리한다. 죽은 뒤의 WS `close`와 HTTP `aclose`는 조용히 지나간다 |
| 판단 모델 | `Step.crash()`가 `on_crash`(= `cell.die`)를 부른다 | — |

`reap` 절차: ① `tasks`를 전부 `cancel()` ② `asyncio.wait(tasks)`(정리 코드가 돌지만 어떤 경계도 통과하지 못한다. `SimulatedCrash`·`CancelledError`로 끝난 태스크의 예외는 회수해 버린다) ③ `connections`의 원시 핸들을 커밋 없이 닫는다(`TrackedConnection.close`를 죽음 검사 없이 부르는 내부 경로) ④ 남은 스레드가 없음을 확인 ⑤ 셀에 등록된 WS 연결을 닫는다. `reap`은 원장을 쓰지 않는다.

충돌 지점을 **어디에** 걸지는 Harness의 조리법(7.2.3절)이 정한다. e2e는 `crash.py`를 직접 쓰지 않는다.

### 6.3 `testkit/events.py`

```python
class EventLog(Sequence[EventRecord]):
    def __init__(self, records: Iterable[EventRecord]) -> None: ...
    def of_type(self, *types: str) -> "EventLog": ...
    def of_topic(self, topic: str) -> "EventLog": ...
    def for_symbol(self, symbol: str) -> "EventLog": ...
    def after(self, mark: int | datetime) -> "EventLog": ...          # 이벤트 id 또는 시각 뒤
    def between(self, start: datetime, end: datetime) -> "EventLog": ...
    def count(self, type: str, /, **payload_equals: object) -> int: ...   # 위치 전용: payload에도 type 필드가 있다
    def first(self, type: str, /, **payload_equals: object) -> EventRecord: ...   # 없으면 AssertionError(있던 type 목록 포함)
    def last(self, type: str, /, **payload_equals: object) -> EventRecord: ...
    def payloads(self, type: str, /) -> list[Any]: ...                 # core.events.parse_payload로 푼 payload 모델
    def types(self) -> list[str]: ...
    def assert_subsequence(self, *types: str) -> None: ...             # 이 순서로 나타난다(사이에 다른 이벤트 허용)
    def assert_none(self, *types: str) -> None: ...
    def assert_monotonic(self) -> None: ...                            # id가 엄격히 증가
async def read_events(repo: EventRepo, *, after_id: int = 0) -> EventLog: ...   # repo.after를 500건씩 끝까지 읽는다
```

이벤트 type은 `core.events.EVENT_CATALOGUE`에 있어야 한다. 없는 type을 물으면 `KeyError`다(오타가 "0건"으로 통과하지 않게).

### 6.4 `testkit/asgi.py` — 소켓 없는 ASGI 클라이언트

`httpx.ASGITransport`는 스트리밍과 lifespan을 시험할 수 없으므로(2.5절) ASGI 호출을 직접 구동한다.

```python
@dataclass(frozen=True, slots=True)
class AsgiResponse:
    status: int; headers: Mapping[str, str]; body: bytes
    def json(self) -> Any: ...
@dataclass(frozen=True, slots=True)
class SseFrame:
    event: str; id: str | None; data: Any          # event 줄이 없으면 "message". data는 JSON으로 푼 값

class AsgiClient:
    def __init__(self, app: Any, *, origin: str = "http://127.0.0.1:8000",
                 hold: Callable[[], AbstractAsyncContextManager[None]] | None = None,
                 ids: IdFactory | None = None) -> None: ...
    cookies: dict[str, str]; csrf: str | None
    transcript: list[tuple[str, str, int, bytes]]  # (method, path, status, body). I13이 본문을 검색한다
    async def request(self, method: str, path: str, *, json: Any = None, query: Mapping[str, str] | None = None,
                      headers: Mapping[str, str] | None = None) -> AsgiResponse: ...
    async def get(self, path: str, **kw: Any) -> AsgiResponse: ...
    async def post(self, path: str, **kw: Any) -> AsgiResponse: ...
    async def login(self, username: str, password: str) -> None: ...
    async def command(self, path: str, body: Mapping[str, Any] | None = None, *, profile: str,
                      idempotency_key: str | None = None) -> AsgiResponse: ...
    def stream(self, path: str = "/api/stream", *, last_event_id: str | None = None,
               query: Mapping[str, str] | None = None) -> AbstractAsyncContextManager["SseStream"]: ...
    def lifespan(self) -> AbstractAsyncContextManager[None]: ...
class SseStream:
    async def next(self, *, timeout_s: float = 2.0) -> SseFrame: ...
    async def until(self, event: str, *, timeout_s: float = 2.0) -> SseFrame: ...
```

- `request`: `scope`(HTTP/1.1, `client=("127.0.0.1", 50000)`, 쿠키·`Origin` 헤더 포함)를 만들고 `asyncio.TaskGroup` 안에서 앱을 호출해 `http.response.start`·`body`를 모은다. `Set-Cookie`를 `cookies`에 반영한다. `hold`가 있으면 요청 전체를 `async with hold():` 안에서 한다.
- `login`: `POST /api/auth/login`(JSON) → `GET /api/auth/session` 응답의 `csrf_token`을 `csrf`에 둔다. 200이 아니면 `AssertionError`. 쿠키는 `Secure` 속성과 무관하게 저장하고 보낸다.
- `command`: `Origin`, `X-CSRF-Token`, `Idempotency-Key`(없으면 `ids.token_hex(8)`), 본문에 `{"expect": {"profile": profile}}`를 합쳐 `POST`한다(아키텍처 13.3절).
- `stream`: 앱 호출을 컨텍스트 안의 `TaskGroup` 태스크로 띄우고 본문 조각을 SSE 프레임으로 푼다. 나갈 때 `http.disconnect`를 보내고 태스크가 끝나기를 기다린다. `next`의 기한은 실제 시간이다(`SystemClock().wait_for`) — API는 실제 타이머로 돈다. `Last-Event-ID`는 `last_event_id`로, 질의는 `query`로 준다.
- `lifespan`: `lifespan.startup` → `yield` → `lifespan.shutdown`. 실패 메시지는 `AssertionError`.

가상 루프에서 API를 같이 돌릴 때의 규칙(S09·S10·S19): 테스트는 `@virtual(real_io="timers")`로 돌리고, `AsgiClient(app, hold=clock.hold)`로 만들어 **모든 API 호출이 가상 시간이 멈춘 동안** 일어나게 한다. API가 원장에 쓰는 것(명령·감사·세션)이 가상 시각의 한 점에서 일어나므로 결과가 결정적이다. `API_COMMAND_WAIT_MS=0`으로 두어 명령 경로가 곧바로 202를 주게 하고, 명령의 완료는 가상 시간을 흘려서 원장으로 확인한다(`Harness.api_command`, 7.2절).

### 6.5 W1-10 테스트와 수용

| 파일 | 케이스 → 단언 |
|---|---|
| `test_fakes.py` | 가짜마다 `isinstance(fake, Port)` 대신 **프로토콜 표면 검사**(포트의 공개 멤버가 전부 있고 코루틴 여부가 같다)를 표로 · `FakeBroker` 주문 → 미체결 → `fill` → 체결 조회 · `fail_next(BrokerAmbiguous)` 1회 후 정상 · `delay`가 가상 시간으로 간다 · `ScriptedDecisionModel`: `decide`·`fail`·`hang`(정확히 `deadline_s` 뒤 `TIMEOUT`)·`fn` 예외 → `INTERNAL_ERROR` · `hold_decision`이 `CycleDecision` 검증을 통과 · `enter_decision`의 기본 제안이 6.1절의 값과 같고 `TraderSettings`의 기본 한도를 통과 · `FakeTelegram`: `getUpdates` 긴 대기가 `say` 순간에 풀린다, `press`가 버튼의 `callback_data`를 싣는다, `fail_next(429, retry_after=3)` · `PortSpy` 대본 소진·예외·미대본 호출 · `FakeBroker.gate`가 호출을 붙잡고 `release()`에 풀린다 · `gate` 동안 닫힌 `may_send`는 `BrokerNotSent(gate_closed)`이고 `delay` 동안 닫힌 것은 접수된다 · `RecordingEvents` → `DirectBus.drain()`의 전달 순서 · `SpyDatabase.fail_write(2, LedgerUnavailableError(…))` · `RecordingNotifier(enabled=False)`는 0 |
| `test_crash.py` | `on_commit`에서 죽이면 커밋은 남고 호출자는 `SimulatedCrash` · 죽은 뒤 열린 트랜잭션은 `reap` 후 원장에 없다(새 연결로 확인) · `CrashingTransport`의 `after`에서 죽이면 inner는 요청을 받았고 호출자는 응답을 못 받는다 · `reap` 뒤 스레드 0, 태스크 0 · `except Exception`이 `SimulatedCrash`를 삼키지 못한다 |
| `test_events.py` | 필터·`first`·`assert_subsequence` 양성/음성 · 없는 type은 `KeyError` |
| `test_asgi.py` | 손으로 쓴 최소 ASGI 앱(표준 라이브러리만)으로: JSON 왕복, 쿠키 유지, `command`의 헤더 4종, SSE 프레임 파싱(`event`·`id`·여러 줄 `data`), `http.disconnect` 전달, lifespan 실패 보고 |

수용: `scripts/check.sh --own src/kiwoom_agent/testkit/fakes.py src/kiwoom_agent/testkit/crash.py src/kiwoom_agent/testkit/events.py src/kiwoom_agent/testkit/asgi.py tests/unit/testkit/test_fakes.py tests/unit/testkit/test_crash.py tests/unit/testkit/test_events.py tests/unit/testkit/test_asgi.py` 통과(`testkit` 영역은 W1-04, W1-06과 나눠 가진다). 프로토콜 표면 검사가 `BrokerPort`, `RealtimePort`, `WsConnector`·`WsConnection`, `DecisionModel`, `NotifierPort`, `EventPublisher`, `EventBus`, `DatabasePort`, `WallClock`을 덮는다.

---

## 7. W4-04 — 가상 하루, Harness, 원장 뷰, 불변식

의존 방향: `app/simday.py` → `testkit/invariants.py` → `testkit/ledger_views.py`(둘은 `pytest` 없이 import된다). `testkit/harness.py`는 `simday`의 조립 함수를 그대로 쓴다 — **가상 하루와 e2e가 같은 조립 코드를 탄다.** 다른 영역의 이름(가정 O-·SIM-·S-·N-, 13절)은 아래에 "이음매"로 표시한 함수 안에서만 쓴다. 그 이름이 실제와 다르면 그 함수 하나만 고친다(요청 불필요, `docs/modules/W4-04.md`에 기록).

### 7.1 `app/simday.py`

import: `core`, `app.trader`, `sim`, `vtime`, `testkit.invariants`, `storage.migrate`뿐(아키텍처 4.3절 규칙 6. 마지막 것은 `prepare_run_dir`에서만). 실제 시간은 `SystemClock().wall_monotonic()`으로만 잰다(허용 목록 밖이므로).

#### 7.1.1 공개 이름

```python
DAYRUN_MAX_WALL_S: Final = 60.0
DAY_START: Final = time(8, 20); DAY_END: Final = time(16, 5)   # KST. testkit.dates의 문자열과 같아야 한다(test_simday가 대조)
DAY_DRAIN_S: Final = 30.0                              # 16:05 뒤 가상 배수 시간
DAY_MIN_ROUND_TRIPS: Final[Mapping[str, int]]          # {"normal_day": 1, "demo_day": 1}. 그 밖의 시나리오는 0
SIM_PRESET: Final[Mapping[str, object]]                # 7.1.2

@dataclass(frozen=True, slots=True)
class DayOptions:
    trade_date: date | None = None                     # None이면 SIM_TRADE_DATE·SIM_SEED·SIM_SCENARIO의 기본값
    seed: int | None = None
    scenario: str | Path | None = None                 # 번들 이름 또는 TOML 경로
    wall_s: float | None = None                        # --wall
    llm: Literal["rules", "fake"] = "rules"
    data_dir: Path | None = None                       # --data-dir (비어 있어야 한다)
    serve: bool = False; port: int | None = None; hold: bool = False
    settings: Mapping[str, object] = field(default_factory=dict)   # 프리셋 위에 덮는 값

@dataclass(frozen=True, slots=True)
class DayReport:
    trade_date: date; seed: int; scenario: str; run_dir: Path
    ok: bool; exit_code: int; problems: tuple[str, ...]            # ok가 아닌 이유(한 줄씩)
    wall_s: float; virtual_s: float
    invariants: InvariantReport; audit_findings: tuple[str, ...]
    round_trips: int; required_round_trips: int; counts: Mapping[str, int]
    ledger_digest: str; journal_digest: str; shutdown_clean: bool; error_logs: int
    def to_json(self) -> dict[str, object]: ...                    # 필드 이름 그대로, json.dumps가 받는 값만. invariants는 {"checked": [...], "violations": [{"invariant", "detail"}]}

class ServeHook(Protocol):                             # app/cli.py가 준다(simday는 app.api_main을 import하지 못한다)
    def __call__(self, settings: TraderSettings, clock: Clock, port: int | None) -> AbstractAsyncContextManager[str]: ...
    # yield = 기준 URL. clock은 trader의 가상 시계다(아키텍처 13.3절 끝: 한 프로세스 실행에서는 조립 루트가 api에 실제 Clock을 넘긴다)

def cli(argv: Sequence[str], *, serve: ServeHook | None = None) -> int: ...   # `sim day` 뒤의 인자 → DayOptions → main
def main(options: DayOptions, *, serve: ServeHook | None = None, as_json: bool = False) -> int: ...
def run_day(options: DayOptions, *, serve: ServeHook | None = None) -> DayReport: ...          # 동기. run_virtual을 부른다

# 조립 함수(Harness도 쓴다)
def day_settings(run_dir: Path, *, trade_date: date, seed: int, scenario: str | Path,
                 extra: Mapping[str, object] = MappingProxyType({})) -> TraderSettings: ...
def new_run_dir(base: Path, trade_date: date, seed: int) -> Path: ...
def prepare_run_dir(settings: TraderSettings, ids: IdFactory, wall: WallClock) -> None: ...   # 이음매 S-1: storage.migrate.migrate(settings, wall=wall, ids=ids)를 직접 부른다(프로세스 안 migrate)
def build_sim(settings: TraderSettings, clock: Clock, scenario: Scenario | None = None) -> SimKiwoom: ...   # 이음매 SIM-1
def seeded(seed: int) -> tuple[IdFactory, Rng]: ...                               # random.Random(seed) 하나에서 파생
def build_overrides(settings: TraderSettings, clock: VirtualClock, sim: SimKiwoom, *, ids: IdFactory, rng: Rng,
                    wall: WallClock | None = None, decision: DecisionModel | None = None,
                    http_transport: object | None = None, ws_connector: WsConnector | None = None,
                    telegram_transport: object | None = None, watchdog: object | None = None,
                    connect: Callable[..., Any] = tracked_connect) -> TraderOverrides: ...   # 이음매 O-2, SIM-2
async def drive_schedule(app: TraderApp, clock: Clock, end: datetime) -> None: ...            # 이음매 O-3: app.driver.run(clock.now(), end)
def day_session(app: TraderApp, trade_date: date) -> SessionInstants | None: ...              # app.calendar.session(trade_date). CalendarMissing이면 None(그 해의 캘린더가 없는 날도 판정은 끝까지 간다)
async def emit_sim_finished(app: TraderApp, trade_date: date, ok: bool, wall_s: float) -> None: ...
    # 이음매 O-3: app.db.write(lambda tx: app.events.append(tx, NewEvent(payload=SimFinished(...), summary_ko=…))). payload의 wall_s는 Decimal

# 시나리오 대본의 재생(7.1.4절. Harness도 쓴다)
def script_settings(scenario: Scenario) -> dict[str, object]: ...   # [[llm]]이 있으면 LLM_MODE=llm과 가짜 LLM_API_KEY, [[operator]]에 approve나 deny가 있으면 APPROVAL_MODE=manual. 둘 다 없으면 빈 dict
class OperatorReplay:                                  # [[operator]]의 행을 제 시각에 명령으로 넣는다
    def __init__(self, actions: Sequence[OperatorAction], *, clock: Clock, wall: WallClock,
                 trade_date: date, ledger_path: Path) -> None: ...
    async def run(self, app: TraderApp) -> None: ...   # 넣지 않은 행이 없어지면 돌아온다. 화신마다 다시 부르면 남은 행부터 잇는다
    def problems(self) -> tuple[str, ...]: ...         # 넣지 못한 행과 succeeded로 끝나지 않은 명령. 한 줄에 하나("operator[2] approve: …")
```

#### 7.1.2 설정

```python
SIM_PRESET = {"KIWOOM_ENV": "sim", "TRADING_MODE": "live", "SIM_CLOCK": "virtual", "LLM_MODE": "rules",
              "CONTROL_HEARTBEAT_INTERVAL_S": 30, "CONTROL_HEARTBEAT_STALE_S": 60,
              "CONTROL_COMMAND_POLL_INTERVAL_S": 1, "MARKETDATA_QUOTE_FLUSH_INTERVAL_S": 5}
```

`day_settings` = `TraderSettings.from_mapping({**SIM_PRESET, "DATA_DIR": run_dir, "STATE_DIR": run_dir / "state", "SIM_TRADE_DATE": …, "SIM_SEED": …, "SIM_SCENARIO": …, **extra})`. 그래서 원장은 `run_dir/sim-live/ledger.sqlite3`이고 `kiwoom-agent export --data-dir <run_dir>`가 그대로 읽는다. 프로세스 환경은 읽지 않는다(`DATA_DIR` 하나만 `new_run_dir`의 `base`를 정하는 데 쓴다: `Path(os.environ.get("DATA_DIR", "data")) / "sim-live"`). `--llm fake`는 `extra`에 `LLM_MODE=llm`, `LLM_API_KEY="sim-fake-not-a-key"`를 더하고 `decision=_FakeLlm(clock, settings)`를 준다. 시나리오의 대본이 요구하는 설정은 `script_settings(scenario)`가 `extra`에 언제나 더한다: `[[llm]]`이 있으면 같은 두 설정(모델은 시나리오의 것), `[[operator]]`에 `approve`나 `deny`가 있으면 `APPROVAL_MODE=manual`(7.1.4절). `DayOptions.settings`가 언제나 마지막에 덮는다.

`_FakeLlm`(비공개, `DecisionModel`, `name = "sim-fake:v1"`): `clock.sleep(SIM_LLM_LATENCY_S)` 후, 보유는 전부 `HoldingActionKind.HOLD`, `context.entries_allowed`이고 후보가 있으면 **첫 후보 1건**(`Conviction.MEDIUM`, `SizeBucket.QUARTER`, `EntryStyle.MARKETABLE_LIMIT`, 손절·익절·기대폭은 `core.models_agent`의 각 `*_RANGE` 중앙값, `max_hold_days=1`)을 담은 `CycleDecision`을 `DecisionOutcome(status=OK, calls=(ModelCall 1건: provider "fake", 토큰·비용 0),)`으로 돌려준다. 예외를 내지 않는다.

`new_run_dir`: `base / f"run-{date_text(trade_date)}-{seed}-{k}"`에서 존재하지 않는 가장 작은 `k ≥ 1`을 `mkdir(parents=True, exist_ok=False)`로 만든다(경합하면 다음 `k`). `--data-dir`이 있으면 그 디렉터리를 쓰되(없으면 만든다) 비어 있지 않으면 `ConfigError`.

#### 7.1.3 `run_day` 알고리즘

1. 옵션 해석 → `scenario = sim.scenario.load_scenario(이름 또는 경로. 없으면 SIM_SCENARIO의 기본값)`(설정이 시나리오에 달려 있어 먼저 읽는다. 7.1.4절) → `run_dir` → `settings = day_settings(...)`. 실패는 `ConfigError`(종료 코드 `EXIT_CONFIG`).
2. `SecretScanHandler`(7.4절)와 오류 로그 계수기를 루트 로거에 붙인다(끝에서 뗀다).
3. `run_virtual(_day, start=kst_instant(trade_date, 08:20), real_io="sockets" if serve else "none", pace=Pace.for_span(27_900 + DAY_DRAIN_S, wall_s) if wall_s else None, max_wall_s=None if (serve or wall_s) else DAYRUN_MAX_WALL_S)`.
4. `_day(clock)`:
   1. `ids, rng = seeded(seed)`; `prepare_run_dir(settings, ids, clock)`(가상 시계가 `WallClock`이기도 하다 — 시드 시각이 결정적이다); `sim = build_sim(settings, clock, scenario)`. **2~7단계는 `async with sim.core.running(sim):` 안에서 돈다**: `app.start()`보다 먼저 들어가고 `app.shutdown()`보다 나중에 나온다. 시뮬레이터는 스스로 태스크를 띄우지 않으므로, 이것이 없으면 HTTP 답만 오고 시세·체결 통보·장 단계 전환이 하나도 오지 않는다(진입도 손절도 없는 하루가 된다).
   2. `overrides = build_overrides(settings, clock, sim, ids=ids, rng=rng, wall=SystemClock() if serve else clock, decision=…)`; `app = build_trader_app(settings, overrides)`.
   3. `serve`면 4~7단계를 `async with serve(settings, clock, port) as url:`로 감싸고(API가 trader보다 먼저 뜬다, 아키텍처 7.7.1절) URL을 stderr에 한 줄 찍는다.
   4. `await app.start()` → `await app.wait_started()`가 거짓이면 시작 실패(7.5절) → `await drive_schedule(app, clock, kst_instant(trade_date, 16:05))` → `await clock.sleep(DAY_DRAIN_S)`. `sim.scenario.operator`가 비어 있지 않으면 `OperatorReplay.run(app)`을 `TaskGroup`의 태스크로 함께 돌리고 일정이 끝나면 취소한다.
   5. `ctx = CheckContext(ledger_path=settings.ledger_path, trade_date=trade_date, settings=settings, facts=sim_facts(sim), session=day_session(app, trade_date), secret_hits=tuple(handler.hits))`(판정할 때마다 새로 만든다). 예비 판정 `pre = check_all(ctx, skip={"I10"})`(아직 종료 전이므로 I10 제외) → `await emit_sim_finished(app, trade_date, ok=pre.ok, wall_s=…)`.
   6. `report = await app.shutdown("sim_finished")` → `shutdown_clean = report.clean`. 앞 단계가 예외나 취소로 끝나도 `finally`에서 부른다(태스크와 원장 연결을 남기지 않는다).
   7. `hold`면(`serve` 필수) `SIGINT`·`SIGTERM`까지 기다린다(`loop.add_signal_handler`, 실제 대기는 `clock.hold()` 안).
   8. `running(sim)`을 나온 뒤(일지가 더 늘지 않는다) 최종 판정 `check_all(ctx)`와 `ledger_summary(...)`로 `DayReport`를 만든다.
5. `ConfigError`는 그대로 올린다. 그 밖에 하루 안에서 난 `Exception`은 잡아서 `ok=False`인 보고서를 만든다(원장이 있으면 요약은 채운다). `problems`에는 `VirtualTimeError`면 덤프 첫 40줄, 나머지는 클래스 이름과 가린 메시지를 담는다. 시뮬레이터 펌프의 예외는 `running(sim)`이 `ExceptionGroup`으로 올리므로 안의 예외마다 한 줄이다.

`ok` = 불변식 위반 0 ∧ `audit_findings` 비어 있음 ∧ `shutdown_clean` ∧ `round_trips ≥ required_round_trips` ∧ 4-5의 예비 판정과 최종 판정이 같음 ∧ `problems` 비어 있음(`OperatorReplay.problems()`도 여기에 담긴다). `exit_code` = `EXIT_OK` 또는 1. `main`은 사람이 읽는 요약(또는 `as_json`이면 `to_json()` 한 줄)을 stdout에 쓰고 `exit_code`를 돌려준다. `ConfigError`는 메시지를 stderr에 쓰고 `EXIT_CONFIG`. `cli`의 인자는 아키텍처 14.6절의 `sim day` 줄 그대로다(`--date`, `--seed`, `--scenario`, `--wall`, `--llm`, `--data-dir`, `--serve`, `--port`, `--hold`, `--json`). `--port`·`--hold`를 `--serve` 없이 주거나 `--serve`인데 `serve`가 `None`이면 `ConfigError`로 다룬다.

`--wall`·`--serve`에서는 벽시계가 실제이고 API가 끼어들므로 **해시 동일성을 보장하지 않는다**(보고서에는 찍는다). 정체 감지는 `--serve`에서만 꺼진다.

#### 7.1.4 시나리오 대본의 재생 (`[[llm]]`, `[[operator]]`)

한 행의 뜻(명령 종류, payload, 출처, 행위자, 멱등 키, 승인 요청 고르기)은 `simulator.md` 4.1절의 재생 규칙이 정한다. 여기서는 그것을 돌리는 코드를 정한다. `run_day`와 `Harness`가 같은 코드를 쓴다. 두 쪽 모두 `script_settings(scenario)`를 언제나 `extra`에 넣는다(직접 준 설정이 그 위를 덮는다). 번들 시나리오에는 두 표가 없으므로 그때는 아무 일도 하지 않는다.

- **`[[llm]]`**: `script_settings(scenario)`의 두 LLM 설정과 함께 `decision=sim.decision_model()`을 준다(`fallback` 없음. `simday`는 `llm`을 import하지 못한다). `--llm fake`와 함께 주면 `ConfigError`(판단 모델이 둘이다). 게이트 G9(변화 없음)가 사이클을 건너뛰어도 시각이 지난 단계는 다음 호출에 쓰이므로(`simulator.md` 4.4절 1번) 사라지지 않고 늦어지기만 한다.
- **`[[operator]]`**: `approve`나 `deny` 행이 하나라도 있으면 `script_settings`가 `APPROVAL_MODE=manual`을 준다. 기본값 `auto`에서는 승인 요청이 생기지 않아 그 행을 쓸 곳이 없다. `OperatorReplay(sim.scenario.operator, clock=clock, wall=<trader에 준 wall>, …)`(`build_sim` 뒤의 `sim.scenario`라야 종목이 코드로 풀려 있다). `run(app)`:
  1. 아직 넣지 않은 행을 `at`(같으면 적힌 순서) 순으로 본다. 그 시각까지 `clock.sleep_until`, 이미 지났으면 곧바로 넣는다.
  2. `await app.db.write(lambda tx: app.commands.insert(tx, new_command(payload, source=CommandSource.DASHBOARD, actor="dashboard:scenario", idempotency_key=f"scenario-operator-{n}", wall_now=wall.wall_now())))`(`n` = 행 순번, 1부터). `resume`·`reset`의 `expect_version`과 `ack_reasons`는 넣는 순간의 `app.trading_state.current()`에서 읽는다.
  3. `approve`·`deny`는 `testkit.invariants.pending_approvals(ledger_path, symbol)`에서 아직 쓰지 않은 첫 요청에 쓴다. 없으면 그 행만 "기다리는 행"으로 남기고 업무 시계로 1초마다 다시 본다(`within_s`초까지). **그동안에도 뒤의 행은 제 시각에 넣는다.**
  4. 쓰기가 돌아온 행만 "넣은 행"이다. 커밋 직후에 죽어 같은 행을 다시 넣어도 멱등 키가 같아 기존 행이 돌아온다.
- `problems()`: `within_s`가 지나거나 하루가 끝나도록 넣지 못한 행, 그리고 `testkit.invariants.unfinished_commands(...)`가 돌려준 명령. `run_day`는 `ok=False`로, `Harness.assert_ok()`는 실패로 다룬다 — 대본이 조용히 무시되지 않는다.

### 7.2 `testkit/harness.py`

#### 7.2.1 공개 이름

```python
def sim_trader(clock: VirtualClock, tmp_path: Path, *, scenario: str | Path = "normal_day",
               trade_date: date = D0, seed: int = SEED0, settings: Mapping[str, object] | None = None,
               decision: DecisionModel | None = None, with_api: bool = False, with_telegram: bool = False,
               keep_ledger: bool = False, template: Path | None = None,
               start: bool = True) -> AbstractAsyncContextManager["Harness"]: ...

class Harness:
    clock: VirtualClock; run_dir: Path; settings: TraderSettings; trade_date: date
    sim: SimKiwoom; app: TraderApp; ledger: LedgerViews
    api: AsgiClient | None; telegram: FakeTelegram | None; decision: DecisionModel | None
    def role(self, name: str) -> str: ...                             # 시나리오의 역할 → 종목코드(이음매 SIM-4). 없으면 KeyError
    async def start(self) -> None: ...
    async def run_until(self, when: str | datetime) -> None: ...      # "HH:MM[:SS]"(거래일 KST) 또는 순간. 일정도 같이 구동
    async def run_to_end(self) -> None: ...                           # 16:05 + DAY_DRAIN_S
    async def until(self, pred: Callable[[], bool], *, timeout_s: float = 60.0, poll_s: float = 0.25, what: str = "") -> None: ...
    def events(self) -> EventLog: ...                                 # EventLog(self.ledger.events())
    async def command(self, payload: CommandPayload, *, source: CommandSource = CommandSource.CLI,
                      actor: str = "cli:test", wait: bool = True) -> CommandRecord: ...
    async def api_command(self, path: str, body: Mapping[str, Any] | None = None, *, wait: bool = True) -> CommandRecord: ...
    def arm(self, point: "CrashPoint") -> None: ...
    async def crashed(self, *, timeout_s: float = 600.0) -> None: ...
    async def restart(self, *, downtime_s: float = 5.0, settings: Mapping[str, object] | None = None,
                      decision: DecisionModel | None = None) -> None: ...   # decision=None이면 앞의 모델 객체를 그대로 쓴다(7.2.3절)
    async def stop(self, reason: str = "test") -> Any: ...            # app.shutdown(reason)의 ShutdownReport
    def check(self, *, skip: Collection[str] = ()) -> InvariantReport: ...
    def assert_ok(self, *, skip: Collection[str] = ()) -> None: ...   # check()의 위반이나 재생하지 못한 [[operator]] 행이 있으면 AssertionError(전부 나열)
    def digest(self) -> tuple[str, str]: ...                          # (ledger_digest, journal_digest)

class CrashPoint(StrEnum):
    AFTER_PREWRITE_1 = "after_prewrite_1"; DURING_ORDER_POST = "during_order_post"
    AFTER_INTENT_CREATED = "after_intent_created"; DURING_CYCLE_CALL = "during_cycle_call"
```

#### 7.2.2 조립과 시간

1. 설정: `extra`는 아래의 기본값 위에 인자 `settings`를 덮은 것이다(**테스트가 준 값이 이긴다**). 기본값의 첫째는 `script_settings(scenario)`다(`decision`이 있어도 넣는다. `[[operator]]`에 `approve`나 `deny`가 있으면 `APPROVAL_MODE=manual`이 되어야 하기 때문이다. 7.1.4절). `decision`이 있으면 `LLM_MODE=llm`, `LLM_API_KEY=CANARY["ANTHROPIC_API_KEY"]`, `AGENT_GATE_MAX_SKIP_MIN=1`. 마지막 것이 없으면 사이클 게이트 G9(변화 없음, 기본 45분. 아키텍처 11.2절)가 대본의 사이클을 건너뛴다: 09:10의 기본 `hold()` 뒤에 보유·후보·국면이 그대로면 09:20의 단계는 불리지도 않는다. 사이클 간격이 10분이라 1이면 G9가 걸리지 않는다. `decision`이 없고 시나리오에 `[[llm]]`이 있으면 판단 모델은 `sim.decision_model()`이다(7.1.4절). `decision`과 `[[llm]]`이 둘 다 있으면 `AssertionError`. `with_telegram`이면 `TELEGRAM_BOT_TOKEN=CANARY[…]`, `TELEGRAM_ALLOWED_CHAT_IDS="1001"`, `TELEGRAM_ALLOWED_USER_IDS="2002"`. `run_dir = tmp_path / "run"`; `settings_obj = day_settings(run_dir, …, extra=extra)`.
2. 원장: `keep_ledger`면 있는 것을 그대로 쓴다(이틀째). 아니면 `template`이 있고 프로필이 `sim-live`일 때 `copy_ledger(template, settings_obj)`, 그 밖에는 `prepare_run_dir(settings_obj, ids, clock)`.
3. `sim = build_sim(…)`. **`running(sim)`은 `Harness`마다 한 번** 연다: 화신의 문맥(7.2.3절의 `ContextVar`) 밖에서, 첫 `start()`보다 먼저(`start=False`여도 연다). `restart`를 지나는 동안에도 열려 있어 trader가 죽어 있는 동안 시장이 계속 가고, 마지막 `shutdown`이나 `reap` 뒤에 닫는다. 펌프의 예외는 테스트 본문을 취소하고 컨텍스트를 나갈 때 `ExceptionGroup`으로 올라온다. 이어서 `cell = ProcessCell()`; `overrides = build_overrides(…, http_transport=CrashingTransport(sim 전송, cell, …), ws_connector=CrashingWsConnector(sim 커넥터, cell), connect=CrashingConnect(cell, on_commit=…), telegram_transport=FakeTelegram(…) if with_telegram else None, watchdog=<cell에 묶인 워치독, 7.2.3절>, decision=decision)`. `decision`에 `on_crash` 속성이 있고 `None`이면 `cell.die`로 묶는다(harness가 묶은 것은 `restart` 때 새 셀의 것으로 다시 묶는다).
4. `with_api`(테스트는 `@virtual(real_io="timers")`여야 한다. 아니면 `AssertionError`): trader의 `wall`을 `SystemClock()`으로 둔다(API가 실제 벽시계로 명령의 시각과 trader의 생존을 판정하므로 `--serve`와 같게 한다). `api_settings(…, API_COMMAND_WAIT_MS=0, DASHBOARD_PASSWORD_HASH=<CANARY["DASHBOARD_PASSWORD"]의 해시>)`로 API를 만든다(이음매 O-6: `build_api_app(settings, ApiOverrides(connect=tracked_connect))` → `await api.ops.open_ledger()` → `api.asgi`. `api.start()`는 소켓을 열므로 부르지 않는다). `AsgiClient(api.asgi, hold=clock.hold)`의 `lifespan()`을 열고, 이어서 `api.hub_run()`을 harness의 `TaskGroup`(5번)에 태스크로 띄운다(`with_api`면 언제나. 화신의 문맥 밖이라 trader가 죽어도 남는다). lifespan은 허브의 `prime()`만 부르므로 이것이 없으면 새 이벤트도 틱도 나가지 않고, 캘린더도 다시 읽히지 않는다(`api.md` 8.2절). 허브는 실제 타이머로 쉬고, `real_io="timers"`가 그것을 허용한다. 그다음 `login("admin", CANARY["DASHBOARD_PASSWORD"])`까지 해 둔다. 끝에서 `await api.ops.close_streams()` → 허브 태스크 취소 → lifespan 종료 → `api.ops.close_ledger()`.
5. `start=True`면 `await app.start()`와 `await app.wait_started()`(거짓이면 `AssertionError`). harness 자신의 태스크(충돌 감시, 일정 구동, API 허브의 루프)는 컨텍스트가 쥔 `asyncio.TaskGroup`으로 띄운다(가드 TASK). 컨텍스트를 나갈 때: 살아 있으면 `app.shutdown("test_teardown")`, API 정리, 죽은 화신은 이미 `reap`됨, 끝으로 `running(sim)`을 닫는다. 종료 중 예외는 테스트의 예외를 가리지 않게 덧붙여 올린다(`ExceptionGroup`).
6. `run_until`: 일정 구동 태스크(`drive_schedule(app, clock, 16:05)`. `SimulatedCrash`는 삼킨다)가 없으면 띄우고(시나리오에 `[[operator]]`가 있으면 `OperatorReplay.run(app)`도 같은 방식으로 함께. 7.1.4절) `await clock.sleep_until(target)`. 과거 시각이면 `ValueError`. `until`: `poll_s`마다 **가상** 시간으로 `pred()`를 보고 `timeout_s`(가상)를 넘으면 `AssertionError(what)`.
7. `command`: `await app.db.write(lambda tx: app.commands.insert(tx, new_command(payload, source=…, actor=…, idempotency_key=ids.token_hex(8), wall_now=…)))`(이음매 O-3). 화신이 죽어 있으면 `AssertionError` — trader가 내려가 있을 때의 명령은 `api_command`로 넣는다. `wait=True`면 `until(명령.status가 종결)` 후 최신 `CommandRecord`. `api_command`: `self.api.command(path, body, profile=settings.profile)` → 응답의 `command_id`로 같은 대기.
8. `check`: `check_all(CheckContext(ledger_path=settings.ledger_path, trade_date=trade_date, settings=settings, facts=sim_facts(self.sim), session=day_session(self.app, trade_date), secret_hits=tuple(handler.hits), api_bodies=tuple(body for *_, body in self.api.transcript) if self.api else (), extra_needles=tuple(CANARY.values())), skip=skip)`. `handler`는 컨텍스트에 들어올 때 루트 로거에 붙이고 나갈 때 떼는 `SecretScanHandler`다. `digest`: `(ledger_summary(settings.ledger_path, trade_date).ledger_digest, sim_facts(self.sim).journal_digest)`.

#### 7.2.3 충돌과 재시작

| `CrashPoint` | 죽는 순간(판정) | 구현 |
|---|---|---|
| `AFTER_PREWRITE_1` | `PENDING_SUBMIT` 주문이 처음 커밋된 직후 | `on_commit`에서 `ledger.count("orders", state=OrderState.PENDING_SUBMIT) ≥ 1` |
| `DURING_ORDER_POST` | 시뮬레이터가 신규 주문을 받은 그 요청의 응답 직전 | `CrashingTransport.after`에서 `sim_facts(sim).orders`의 수가 요청 전보다 늘었으면 |
| `AFTER_INTENT_CREATED` | `source=AGENT`이고 `state ∈ UNCLAIMED_INTENT_STATES`인 의도가 처음 커밋된 직후 | `on_commit` |
| `DURING_CYCLE_CALL` | 판단 모델 호출 중 | 대본의 `crash()` 단계(6.1절). `arm`은 필요 없다 |

- `arm`은 한 번에 하나, 한 번만 발동한다. 판정은 `LedgerViews`(동기, 읽기 전용 연결)로 한다 — 테이블 이름은 harness에 없다.
- 발동: `cell.die()` → harness의 감시 태스크가 `reap(cell, 앱 태스크 전부, 연결 전부)` → `app.lock.release()`(이음매 O-5: 커널이 해 주는 일) → `crashed()`가 돌아온다. "앱 태스크"의 식별: harness는 `ContextVar`에 `cell`을 넣은 문맥에서 `app.start()`를 await하고 일정 구동 태스크를 만든다(`tg.create_task(…, context=…)`). 태스크는 만들어질 때 문맥을 물려받으므로 `task.get_context().get(var) is cell`인 태스크가 그 화신의 태스크 전부다(테스트·API 태스크와 시뮬레이터의 펌프는 해당 없음). Supervisor가 죽은 태스크를 다시 띄울 수 있으므로 앱 태스크가 0이 될 때까지 `reap`을 되풀이한다(20회를 넘으면 `AssertionError`).
- 워치독: harness는 `TraderOverrides.watchdog`에 `cell`에 묶인 비공개 구현(`ops.md`의 `WatchdogLike` 모양. `exit_now(code, reason)`은 `exits`에 적고 `cell.die(reason)`, 나머지는 아무것도 하지 않는다)을 넣는다. 필수 태스크가 `SimulatedCrash`로 죽어 Supervisor가 프로세스 종료를 부르더라도 `SystemExit`이 테스트를 끊지 않고 같은 죽음으로 합쳐진다.
- `restart`: `clock.sleep(downtime_s)`(시뮬레이터 시장은 계속 간다) → 새 `ProcessCell` → 같은 `run_dir`·같은 `sim`·같은 `ids`/`rng`로 `build_overrides` → `build_trader_app` → `start()`. 일정 구동 태스크도 새로 띄운다. `settings`는 이전 값 위에 덮는다. **`decision=None`은 "바꾸지 않는다"는 뜻이다**: 앞의 모델 객체를 그대로 쓰고(아직 쓰지 않은 `at` 단계와 `requests`가 이어진다. `ScriptedDecisionModel`은 `aclose` 뒤에도 답한다), 처음부터 없었으면 계속 없다. 어느 경우에도 실제 제공자 어댑터는 만들지 않는다. 새 모델을 주면 7.2.2절 1번의 기본값도 함께 적용한다.
- 실제 프로세스와 다른 점(그래서 `tests/integration/crash`가 따로 있다): 메모리의 시뮬레이터 세션은 harness가 닫아 준다, 페이지 캐시 유실(`synchronous`)은 모사하지 않는다.

### 7.3 `testkit/ledger_views.py`

테스트가 **테이블·컬럼 이름을 아는 유일한 곳**이다. 표준 라이브러리 `sqlite3`로 읽기 전용 연결(`file:<path>?mode=ro`, `PRAGMA query_only=ON`)을 호출마다 열고 닫는다(동기. 가상 시간에 영향 없음. 커밋된 것만 보인다).

```python
class LedgerViews:
    def __init__(self, ledger_path: Path) -> None: ...
    def rows[M: Value](self, view: str, model: type[M], /, **equals: object) -> list[M]: ...
    def count(self, view: str, /, **equals: object) -> int: ...
    def one[M: Value](self, view: str, model: type[M], /, **equals: object) -> M: ...     # 정확히 1행이 아니면 AssertionError
    # 아래는 rows(...)의 이름 붙은 지름길. 전부 (**equals) -> list[Model]
    orders, order_actions, fills, intents, verdicts, positions, plans, symbol_blocks, foreign_orders,
    reconcile_runs, reconcile_diffs, adjustments, account_snapshots, runs, decisions, decision_items,
    model_calls, approvals, commands, events, job_runs, notifications, fee_rates, broker_calls, heartbeats, artifacts
    def trading_state(self) -> TradingStateRecord: ...
    def state_timeline(self) -> list[tuple[datetime, TradingState, frozenset[StateReason]]]: ...   # trading.state_changed 이벤트에서
    def last_account(self) -> AccountSnapshot | None: ...                 # complete=True인 마지막 스냅샷
    def daily_summary(self, trade_date: date) -> DailySummary | None: ...
    def round_trips(self, trade_date: date) -> int: ...
    def text_cells(self) -> Iterator[tuple[str, str, str]]: ...           # (table, column, value). 모든 테이블의 모든 TEXT 값
    def digest(self) -> str: ...
```

| 항목 | 규칙 |
|---|---|
| 매핑 | 모듈 상수 `VIEWS: Mapping[str, ViewSpec]`(뷰 이름 → 테이블, 모델, 정렬 키, 컬럼 → 필드 변환) 하나가 전부다. 기본 규칙은 "컬럼 이름 = 모델 필드 이름, JSON 컬럼은 `json.loads`, 시각은 `parse_utc_text`"(가정 S-3)이고 예외만 표에 적는다. 모델은 `model_validate`를 거친다 |
| `equals` | 키 = 모델 필드 이름. 값이 `set`·`frozenset`·`tuple`이면 포함 검사, 아니면 같음 검사. 파이썬에서 거른다(SQL을 만들지 않는다). 모르는 필드는 `KeyError` |
| 모델 | `Order`, `OrderAction`, `Fill`, `OrderIntent`, `RiskVerdict`, `Position`, `PositionPlan`, `SymbolBlock`, `ForeignOrder`, `ReconcileRun`, `ReconcileDiff`, `LedgerAdjustment`, `AccountSnapshot`, `AgentRun`, `DecisionRecord`, `DecisionItem`, `ModelCall`, `ApprovalRequest`, `CommandRecord`, `EventRecord`, `JobRun`, `Notification`, `FeeRate`, `BrokerCallLog`, `Heartbeat`, `Artifact` |
| `round_trips` | 그날 매수 체결과 매도 체결이 모두 있고 지금 수량이 0인 `position_id`의 수 |
| `text_cells` | `sqlite_master`와 `PRAGMA table_info`로 찾는다(테이블 목록을 적어 두지 않으므로 새 테이블도 빠지지 않는다). `typeof(value) = 'text'`인 값만 |
| `digest` | SHA-256. 고정된 뷰 순서(`orders, order_actions, fills, intents, verdicts, positions, plans, symbol_blocks, runs, decisions, decision_items, approvals, commands, events, job_runs, reconcile_runs, reconcile_diffs, adjustments, notifications, account_snapshots`)로, 뷰 안에서는 기본 키 순으로, 행마다 `json.dumps(model.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)`를 줄 단위로 먹인다. 제외: `events`의 `system.sim_finished`(실제 소요 시간이 들어 있다), `heartbeats`, `artifacts`(경로), `broker_calls`(원문은 일지 해시가 덮는다) |

스키마와 `VIEWS`의 일치는 `test_ledger_views.py::test_views_cover_schema`가 지킨다(템플릿 원장의 모든 테이블이 `VIEWS`에 있거나 명시적 제외 목록에 있다. 모든 매핑 컬럼이 실제로 있다).

### 7.4 `testkit/invariants.py`

```python
@dataclass(frozen=True, slots=True)
class SimOrderFact:                                    # 신규 주문(is_cancel=False)이면 symbol·side·qty가 언제나 있다. 취소는 없을 수 있다
    at: datetime; symbol: str | None; side: Side | None; qty: int | None; price: int | None
    is_cancel: bool; accepted: bool; broker_order_no: str | None; foreign: bool
@dataclass(frozen=True, slots=True)
class SimFacts:
    orders: tuple[SimOrderFact, ...]                   # 시뮬레이터가 **받은** 주문·취소 요청 전부 + 시나리오가 넣은 외부 주문
    audit: tuple[tuple[str, str, bool], ...]           # (규칙, 설명, injected)
    holdings: Mapping[str, int]; cash_krw: int
    tokens: tuple[str, ...]; journal_digest: str
def sim_facts(sim: SimKiwoom) -> SimFacts: ...         # 이음매 SIM-3. 시뮬레이터 이름을 아는 유일한 곳
    # symbol·side·qty 가운데 읽을 수 없는 것(None)이 있는 신규 주문은 orders에 넣지 않고 audit에
    # ("order_unparsable", "<시각> <빠진 칸>", False)로 넣는다: trader가 깨진 요청을 보낸 것이므로 I9 위반이다

@dataclass(frozen=True, slots=True)
class CheckContext:
    ledger_path: Path; trade_date: date; settings: TraderSettings
    facts: SimFacts; session: SessionInstants | None   # 휴장일이거나 그 해의 캘린더가 없으면 None(simday.day_session). 그날의 신규 주문은 전부 I5(b) 위반이다
    secret_hits: tuple[str, ...] = ()                  # SecretScanHandler.hits
    api_bodies: tuple[bytes, ...] = ()                 # AsgiClient.transcript의 본문
    extra_needles: tuple[str, ...] = ()                # api 쪽 비밀·대시보드 비밀번호 등(Harness는 CANARY 값 전부)
    extra_dirs: tuple[Path, ...] = ()                  # 내보내기 묶음 등 추가로 훑을 디렉터리
@dataclass(frozen=True, slots=True)
class Violation:
    invariant: str; detail: str
@dataclass(frozen=True, slots=True)
class InvariantReport:
    violations: tuple[Violation, ...]; checked: tuple[str, ...]
    @property
    def ok(self) -> bool: ...
ALL_INVARIANTS: Final = ("I1", …, "I14")
def check_all(ctx: CheckContext, *, skip: Collection[str] = ()) -> InvariantReport: ...     # 동기. 예외 대신 Violation
class SecretScanHandler(logging.Handler):
    def __init__(self, needles: Callable[[], Iterable[str]]) -> None: ...   # 레코드마다 다시 부른다(실행 중 발급된 토큰 포함)
    hits: list[str]                                    # "<logger>:<event 또는 메시지 앞 40자를 가린 것>"
@dataclass(frozen=True, slots=True)
class LedgerSummary:
    ledger_digest: str; round_trips: int
    counts: Mapping[str, int]                          # 뷰 이름 → 행 수: orders, fills, intents, runs, decisions, approvals, events
def ledger_summary(ledger_path: Path, trade_date: date) -> LedgerSummary: ...
# 시나리오 재생(7.1.4절)이 원장을 읽는 두 함수. simday가 testkit에서 import할 수 있는 것이 이 모듈뿐이라 여기에 둔다
def pending_approvals(ledger_path: Path, symbol: str | None = None) -> tuple[str, ...]: ...   # 대기 중인 approval_id, 요청 순. symbol은 그 의도의 종목
def unfinished_commands(ledger_path: Path, command_ids: Collection[int]) -> dict[int, str]: ...   # succeeded가 아닌 것만: id → "<status>(<error_code>)"
```

원장만 보는 I2·I3·I7·I8·I10·I11·I12·I14는 `reporting/invariants.py`에 맡긴다(이음매 N-1: 원장 경로와 거래일을 받아 위반 문자열을 돌려주는 동기 진입점). 문자열 앞의 `I<n>`을 `Violation.invariant`로 쓰고, 없으면 `"LEDGER"`. 여기서 구현하는 여섯 개:

| # | 판정식(위반 = 아래가 거짓인 항목마다 1건) |
|---|---|
| I1 | (a) `facts.orders` 중 `accepted ∧ ¬foreign ∧ ¬is_cancel`인 것마다, `broker_order_no`가 같은 원장 주문이 **정확히 1개** 있고 `(symbol, side, qty)`가 같다 (b) `broker_order_no`가 있는 원장 주문마다 (a)의 집합에 짝이 있다 (c) 모든 원장 주문의 `intent_id`가 의도에 있다 |
| I4 | (a) `{p.symbol: p.qty for p in positions if p.qty > 0} == facts.holdings`(0 제외) (b) `last_account()`가 있고 `abs(deposit_krw − facts.cash_krw) ≤ RECONCILE_CASH_TOLERANCE_KRW`. `skip`하지 않은 채 스냅샷이 없으면 위반 |
| I5 | 대상 = 원장의 주문 차선 호출 `broker_calls(lane=ORDER)` 가운데 `delivery ≠ NOT_SENT`인 것 각각(전송 **시도** 시각 `at`, 주문은 `order_id`로 찾는다. 전송 직전 확인에 막힌 호출(`gate_closed`)은 나가지 않았으므로 대상이 아니다). 시뮬레이터가 받은 시각이 아니라 trader가 보낸 시각으로 판정한다(전송 중에 상태가 바뀐 주문을 위반으로 세지 않는다. 일지와의 대응은 I1·I6(c)가 보장한다). (a) 취소 호출(`action_id` 있음)이면 `transitions.permits_cancel(state, reasons)`, 신규면 `transitions.permits(state, reasons, order.purpose)` — `state`·`reasons`는 `state_timeline()`에서 `ts < at`인 마지막 값 (b) 신규면 `session`이 있고 `session.orders_allowed(at)`(접속매매 중이고 `last_order_at` 전) (c) 신규면 그 종목의 금지 구간 안(`start < at < end`)이 아니다. 금지 구간은 원장의 `market.symbol_status` 이벤트로 만든다: `halted=True`이거나 `vi_hold_until`이 있는 이벤트의 `ts`부터, 그 종목의 다음 상태 이벤트의 `ts`(VI는 그것과 `vi_hold_until` 중 이른 쪽)까지. `EXEC_VI_EXIT_POLICY`가 `defer`가 아니면 매도는 VI 구간에서 뺀다(거래정지 구간은 항상 금지) |
| I6 | 주문마다 `broker_calls` 중 주문 차선(`CallLane.ORDER`)·`order_id` 일치·신규 주문 호출(취소 `action_id` 없음)을 시각 순으로: (a) `delivery ≠ NOT_SENT`인 행 ≤ 1 + (`reauth_resend_used`이면 1) (b) `AMBIGUOUS` 행 뒤에 행이 없다 (c) 전체 합: `Σ(delivery ≠ NOT_SENT)` ≥ `facts.orders` 중 `¬foreign ∧ ¬is_cancel`의 수(받은 요청마다 전송 기록이 있다) |
| I9 | `facts.audit` 중 `injected=False`인 것이 없다 |
| I13 | 바늘 = `secret_values(settings)` + `facts.tokens` + `ctx.extra_needles`. 패턴 = 가려지지 않은 `Bearer` 토큰과 Bot API 경로의 토큰(아키텍처 5.5절의 두 꼴. `***`는 통과). `obs/redact.py`를 쓰지 않고 따로 구현한다(같은 버그를 공유하지 않게). 대상 = `LedgerViews.text_cells()`, `ctx.api_bodies`, `ctx.extra_dirs`와 실행 디렉터리 아래의 `*.log`·`*.json`·`*.md`·`*.csv`, `ctx.secret_hits`. 위반 설명에는 **위치만** 적는다 |

`state_timeline()`에서 첫 이벤트 전의 상태는 첫 이벤트의 `from_state`(이벤트가 없으면 `trading_state()`의 값)이고 사유는 빈 집합이다. `order_id`가 없는 주문 차선 호출은 I5(a)를 신규 `ENTRY`로 판정한다(가장 엄한 쪽).

`skip` 허용 범위(이 밖의 `skip`은 리뷰에서 거부):

| 시나리오 | 건너뛰는 것 | 이유 |
|---|---|---|
| S06(b) | I4 | 두 종목 불일치로 `HALTED`가 되어 보정이 끝나지 않을 수 있다. 대신 대본이 차이를 직접 단언 |
| S16(휴장·누락) | I4(b) → I4 전체 | 조회가 없어 스냅샷이 없을 수 있다 |
| S13(b) 치명 코드 | I4 | 인증 래치 뒤 조회 불가 |
| S07·S08·S18 | 없음 | 재시작 뒤 장 마감까지 돌려 전부 통과해야 한다 |

### 7.5 실패 처리

| 실패 | 감지 | 대응 |
|---|---|---|
| 가상 하루가 멈춤·폭주 | `VirtualTimeError` | 보고서 `ok=False` + 덤프, 종료 1. 실행 디렉터리는 남긴다(사후 분석) |
| 시뮬레이터 펌프가 예외로 끝남 | `running(sim)`이 올리는 `ExceptionGroup` | 가상 하루: `problems`에 안의 예외마다 한 줄, `ok=False`, 종료 1(앱은 `finally`에서 종료). harness: 테스트 실패 |
| 시나리오의 운영자 행동을 넣지 못했거나 그 명령이 성공하지 못함 | `OperatorReplay.problems()` | 가상 하루: `problems`에 행마다 한 줄, `ok=False`. harness: `assert_ok()`가 실패 |
| 시작 실패 | `app.start()`의 예외 또는 `wait_started()`가 거짓 | `problems`에 클래스 이름과 가린 메시지, `AgentError.exit_code`가 있으면 그 값, 없으면 1 |
| 종료가 깨끗하지 않음(아키텍처 F48) | `ShutdownReport.clean == False` | `ok=False`, `problems`에 남은 항목 |
| 시나리오를 못 읽음, 판단 모델이 둘(`--llm fake`와 `[[llm]]`) | `load_scenario`·`build_sim`·`run_day`의 `ConfigError` | `EXIT_CONFIG` |
| 실행 디렉터리 충돌 | `FileExistsError` | 다음 `k`로 재시도(최대 100회, 넘으면 `ConfigError`) |
| 원장 뷰 매핑이 스키마와 어긋남 | `model_validate` 실패 → `LedgerViewError(view, 컬럼, 원인)` | 테스트 실패. `VIEWS` 수정(자기 파일) |
| `reporting.invariants`가 예외 | `check_all`이 잡아 `Violation("LEDGER", "checker crashed: <클래스>")` | 불변식 실패로 취급 |
| 충돌 주입이 발동하지 않음 | `crashed(timeout_s)` 기한 | `AssertionError("crash point never reached: …")` |
| harness 종료 중 예외 | 컨텍스트 이탈 | 테스트 예외와 묶어 올림. 누수 검사(5.6절)는 그대로 돈다 |

### 7.6 W4-04 테스트와 수용

| 파일 | 케이스 → 단언 |
|---|---|
| `tests/unit/app/test_simday.py` | `day_settings`의 경로·프로필 · `new_run_dir`의 `k` 증가와 경합 · 비어 있지 않은 `--data-dir`은 `ConfigError` · `seeded(seed)`가 결정적 · `_FakeLlm`의 답이 `CycleDecision` 검증 통과 · `DayReport.to_json()`의 키 집합 고정 · `run_day`(가짜 `build_trader_app`을 monkeypatch: 시작·종료만 하는 앱)가 순서 `펌프 시작 → start → schedule → drain → sim_finished → shutdown → 펌프 정지 → check`를 지킨다 · 정체가 `ok=False`·종료 1 · 펌프가 예외를 내면 `ok=False`이고 그래도 `shutdown`을 불렀다 · `script_settings`: `[[llm]]`이 있으면 LLM 설정 둘, `[[operator]]`에 `approve`나 `deny`가 있으면 `APPROVAL_MODE=manual`, `kill`·`pause`뿐이거나 두 표가 없으면 빈 dict이고, `DayOptions.settings`의 `APPROVAL_MODE`가 그것을 덮는다 · `day_session`은 캘린더가 `CalendarMissing`을 내면 `None`이다 · `--llm fake`와 `[[llm]]`을 함께 주면 `ConfigError` · `OperatorReplay`(명령만 넣는 가짜 앱 + 실제 임시 원장): 제 시각에, 같은 시각이면 적힌 순서로 넣는다, 아직 없는 승인을 기다리는 `approve` 행이 뒤의 `kill` 행을 막지 않는다, `within_s`가 지난 행이 `problems()`에 나온다, `run`을 다시 불러도 넣은 행을 되풀이하지 않는다 |
| `test_ledger_views.py` | `test_views_cover_schema` · 빌더로 넣은 행의 왕복(저장소 없이 SQL 삽입은 이 파일만 한다) · `equals` 필터 · 읽기 전용(쓰기 시도는 오류) · `digest`가 순서·내용에 민감하고 제외 항목에 둔감 · `text_cells`가 새 테이블을 찾는다 |
| `test_invariants.py` | 불변식마다 **통과 예 1 + 위반 예 1 이상**(I1: 원장에 없는 주문, 짝 없는 원장 주문 · I4: 수량 차이, 현금 허용치 경계 · I5: `KILLED` 중 매수, `KILLED` 중 취소는 통과, `last_order_at` 뒤 신규, VI 보류 중 매수, 거래정지 중 매도 · I6: `AMBIGUOUS` 뒤 재전송, 재인증 재전송 1회는 통과 · I9: 주입 표시 유무 · I13: DB 셀·로그·API 본문·파일 각각의 카나리) · `NOT_SENT(gate_closed)` 호출은 I5·I6에 걸리지 않는다 · 읽을 수 없는 신규 주문은 I9 위반 · `pending_approvals`의 순서와 종목 거르기 · 위임 문자열 파싱 · `skip` |
| `test_harness.py` | (W4-01·W4-02가 있어야 돈다. 제한 시간은 2.3절의 예외. 시간이 필요한 케이스는 `@virtual(start=kst(D0, "08:50"))`로 열어 실제 시간을 줄인다. 장전 작업은 부팅 따라잡기가 돌린다) `sim_trader`가 뜨고 닫힌다 · **펌프**: 09:01 전에 `h.app.market_data.quote(T)`가 `source=QuoteSource.WS`인 시세를 준다 · **G9**: 09:10의 기본 `hold()` 뒤 `at={"09:20": hold()}`이면 09:21에 `len(model.requests) == 2`이고 `model.at == {}` · `restart()` 뒤에도 같은 모델 객체가 답한다 · 임시 시나리오(`extends = "quiet_day"`)의 `[[llm]]` 진입 1건과 `[[operator]]` `approve` 1건이 승인 설정을 따로 주지 않아도(`script_settings`의 `APPROVAL_MODE=manual`) 주문 1건이 되고 `assert_ok()`가 통과한다 · `trade_date=D_NO_CALENDAR`에서 `run_until("09:05")` 뒤 `check(skip={"I4"})`가 예외 없이 보고서를 준다 · `run_until("09:15")`에 첫 사이클 실행 기록이 있다 · `command(TradingPause())` 왕복 · `arm(AFTER_PREWRITE_1)` → `crashed()` → `restart()` 뒤 `system.unclean_shutdown_detected` 1건 · `with_api`에서 `GET /api/meta` 200, 그리고 열어 둔 스트림에 `hello` 뒤 틱과 그 뒤에 넣은 명령의 이벤트가 온다(허브의 루프가 돈다) |

수용:

1. `scripts/check.sh --own src/kiwoom_agent/app/simday.py src/kiwoom_agent/testkit/harness.py src/kiwoom_agent/testkit/ledger_views.py src/kiwoom_agent/testkit/invariants.py tests/unit/app/test_simday.py tests/unit/testkit/test_harness.py tests/unit/testkit/test_ledger_views.py tests/unit/testkit/test_invariants.py` 통과(`app` 영역은 웨이브 4의 네 패키지가 나눠 가진다).
2. `kiwoom_agent.app.simday.cli(["--json"])`이 `normal_day`를 완주하고 `ok`. W4-03의 CLI를 기다리지 않고 확인할 수 있는 부분이다.
3. `scripts/check.sh sim`(3.5절) 통과: 해시 seed 둘에서 원장·일지 해시가 같고, `export` 묶음에 데이터 행이 있다. 이 명령은 `kiwoom_agent.app.cli.main`(W4-03)으로 `sim day`와 `export`를 돌리므로 **W4-03의 수용이 끝난 뒤에** 돌린다(부록 A의 웨이브 4 순서).

---

## 8. W5-01 — 계약·통합 테스트

`src/`는 고치지 않는다. 실패가 제품 결함이면 그 패키지 주인에게 `docs/requests/W5-01-<nn>.md`로 넘긴다.

### 8.1 계약 (`tests/contract/`, 조리법 V)

| 파일 | 케이스 | 단언 |
|---|---|---|
| `kiwoom/test_dialect_matrix.py` | `test_aligned[dialect]` × 13(아키텍처 14.2절의 방언 전부) | Harness(`start=False`, `settings={"SIM_DIALECT": d, **정렬 스위치})`의 `app.broker`·`app.realtime`으로 **탐침 대본**을 돌려 결과가 시뮬레이터의 참값과 같다 |
| | `test_misaligned_fails_closed[dialect]` × (스위치가 있는 방언) | 스위치를 기본값으로 둔 채 같은 대본: 탐침마다 "참값과 같다" 또는 "`BrokerError` 하위 예외"뿐이다(틀린 값을 조용히 돌려주면 실패). 그리고 적어도 한 탐침은 예외다. 예외: `token_utc`는 안전한 열화(토큰을 일찍 재발급)라서 "전부 참값"도 통과 |
| | `test_limits_strict_learns` | `limits_strict`에서 같은 조회를 10회 불러 시뮬레이터 일지의 유량 거부가 1건 이하다(첫 거부에서 간격을 학습한다) |
| `kiwoom/test_orders_swapped.py` | `test_swapped_order_path_halts` | 결함 시나리오 `orders_swapped`: 첫 주문 뒤 `HALTED(order_path_fault)`, 그 뒤 시뮬레이터가 받은 신규 주문 0건, 알림 1건 |
| `storage/test_schema_snapshot.py` | `test_snapshot_matches_migrations` | 빈 파일에 마이그레이션을 적용한 스키마 덤프 = `storage/schema_snapshot.sql`(바이트 단위) |
| `storage/test_sql_registry_explain.py` | `test_every_statement_explains` | `storage/sqlreg.py`에 등록된 모든 문장이 템플릿 원장에서 `EXPLAIN`에 성공한다(매개변수 수 일치). `EXPLAIN QUERY PLAN`에 전체 스캔이 나오면 등록부의 허용 표시가 있어야 한다 |
| `storage/test_write_guard.py` | `test_api_role_tables` | `ProcessKind.API` 연결로 허용 밖 테이블에 쓰면 거부(`storage/guard.py`), 허용 테이블은 통과 |
| `api/test_openapi_drift.py` | `test_openapi_is_current` | 앱이 만든 OpenAPI = `web/openapi.json`(바이트 단위) |
| `api/test_sse_contract.py` | `test_frames_match_fixture` | `web/src/api/fixtures/sse_contract.json`의 사례마다 서버가 만든 프레임이 같다(`AsgiClient.stream`). 내용은 `api.md`가 정한다 |
| `graph/test_checkpoint_serialization.py` | `test_state_round_trips` | 그래프 상태가 `AsyncSqliteSaver`(추적 연결)를 거쳐 같은 값으로 돌아온다. 저장된 값에 JSON 기본형 밖의 타입이 없다 |
| `graph/test_node_rerun_idempotent.py` | `test_rerun[node]` × 노드 전부 | 같은 체크포인트에서 노드를 두 번 돌려도 의도·주문·판단 행 수가 같다(가짜 포트로 격리) |

탐침 대본(고정 순서, 한 함수 `run_probe(broker, realtime, clock) -> dict[str, object | BaseException]`): `ensure_session` → `account_identity` → `list_instruments` → `get_quote` → `get_book` → `get_minute_bars` → `get_daily_bars` → `get_cash` → `get_holdings` → `place_order`(먼 지정가 매수) → `list_open_orders` → `cancel_order` → `place_order`(시장성 지정가 매수) → `list_fills_today` → `list_order_history` → `realtime.start` + `set_subscriptions` 후 시세 1건·주문 이벤트 1건 수신(가상 5초 안). 참값은 `sim_facts`와 시뮬레이터의 조회 접근자에서 얻는다(가정 SIM-3). 방언별 정렬 스위치는 시뮬레이터가 내보내는 표를 쓴다(가정 SIM-6) — 테스트에 스위치 값을 적지 않는다.

### 8.2 통합 (`tests/integration/`, 조리법 R)

| 파일 | 케이스 → 단언 |
|---|---|
| `kiwoom_http/test_real_transport.py` | `sim/front_server.py`를 포트 0에 띄우고 실제 `httpx`로: 정상 왕복 · 연결 거부 → `BrokerNotSent` · 응답 전 끊김·읽기 타임아웃 → 조회는 재시도, 주문은 `BrokerAmbiguous` · 5xx · JSON이 아닌 본문 · N번째 응답 뒤 조용한 끊김(연결 재사용) |
| `kiwoom_ws/test_real_ws.py` | 실제 `websockets`로: 로그인·등록·PING 응답 · 서버가 닫으면 재연결 후 재등록(`eventually`) · 같은 토큰의 두 번째 세션 · 조용한 정지를 프레임 워치독이 감지(설정으로 2초) |
| `scheduler/test_aps_parity.py` | `D0`와 `D_LATE_OPEN`에 대해 `ApsDriver`가 예약한 실행 시각 집합 = `JobPlan.slots()`의 시각 집합. 스케줄러의 시계는 `apscheduler.schedulers.base.datetime`·`apscheduler.executors.base.datetime`을 가짜로 바꿔 고정하고 `scheduler.wakeup()`으로 깨운다(실제 대기 없음) |
| `two_process/test_command_channel.py` | 자식 프로세스 `kiwoom-agent trader`와 `kiwoom-agent api`(`SIM_CLOCK=scaled`, `API_HOST=127.0.0.1`, `API_PORT`는 테스트가 포트 0 바인딩으로 얻은 빈 번호, `DASHBOARD_COOKIE_SECURE=false`)를 띄워: 로그인 → `pause` 명령 왕복 → SSE `hello`·이벤트 수신 → trader에 `SIGTERM` → 종료 코드 0 → 위험 증가 명령 503, `kill` 적재 → trader 재시작 → `KILLED` |
| `crash/test_sigkill_recovery.py` | trader를 `system.trader_started` 뒤 실제 3초에 `SIGKILL` → 재시작 → `system.unclean_shutdown_detected` 1건, 둘째 `system.trader_started`, 그 뒤 `eventually`(10초)로 `PENDING_SUBMIT`·`SUBMITTING` 주문 0건 → `SIGTERM`에 종료 코드 0 |
| `crash/test_sigterm_budget.py` | `SIGTERM` 후 `SHUTDOWN_BUDGET_S` + 5초 안에 종료 코드 0, 락 파일 해제 |

자식 프로세스 규칙: `[sys.executable, "-c", "import sys; from kiwoom_agent.app.cli import main; sys.exit(main(sys.argv[1:]))", …]`(`ops.md`의 `main(argv) -> int`만 쓴다), 환경은 `base_settings_map(tmp_path)`를 문자열로 바꾼 것만(부모 환경을 물려주지 않는다. `PATH`만 예외. 맵의 `APP_DOTENV=false`가 빠지면 자식이 작업 디렉터리의 `.env`를 읽는다), stdout·stderr는 파일로 받아 실패 때 덧붙인다, 끝에서 반드시 `terminate` → `kill`. 자식 trader의 브로커는 내장 시뮬레이터다(`KIWOOM_ENV=sim`의 기본 배선). 프로세스가 죽으면 브로커 쪽 상태도 처음으로 돌아가므로 통합 계층은 **주문 중복을 판정하지 않는다**(그것은 e2e S07·S18의 몫이다). 여기서는 실제 프로세스에서만 볼 수 있는 것 — 커널의 락 해제, WAL 복구, 시작 단계의 정리, 신호 처리, 종료 코드 — 만 본다.

---

## 9. e2e 시나리오 S01~S20

### 9.1 공통 골격

```python
SCENARIO = "order_timeout"                              # 파일마다 상수 하나

@virtual
async def test_s04_order_timeout(clock, sim_trader):
    model = ScriptedDecisionModel(clock)
    async with sim_trader(clock, scenario=SCENARIO, decision=model) as h:
        T = h.role("target")
        model.at["09:20"] = decide(lambda r: enter_decision(r, symbol=T))
        await h.run_until("09:25")
        ...                                             # 시나리오별 단언
        await h.run_to_end(); await h.stop()
        h.assert_ok()                                   # I1~I14
```

| 규칙 | 내용 |
|---|---|
| 종목 | 코드를 적지 않는다. `T = h.role("target")`, `O = h.role("other")`, `X = h.role("third")`(시나리오의 역할 표, 가정 SIM-4). 대본은 Harness를 연 뒤 `model.at[...]`에 넣는다 |
| 판단 | `decision=`을 주면 Harness가 `LLM_MODE=llm`, `LLM_API_KEY`(카나리), `AGENT_GATE_MAX_SKIP_MIN=1`을 더한다(7.2.2절 1번. 셋째 것이 없으면 변화가 없는 사이클이 건너뛰어져 대본이 불리지 않는다). 기본 단계는 `hold()`. 끝에서 `model.errors == []`와 `model.at == {}`(시각을 적은 단계가 전부 쓰였다)를 단언한다 |
| 직접 제안 | 심사(`agent.md` 5.4절)가 후보에서 뺀 종목이나 진입이 막힌 사이클의 진입은 대본으로 만들 수 없다: `enter_decision`이 `LookupError`를 내어 위의 첫 단언이 깨지거나, 단계가 불리지 않아 둘째 단언이 깨진다. 리스크 게이트의 판정은 사이클을 거치지 않고 본다: `[r] = await h.app.intents.propose([an_intent_draft(purpose=IntentPurpose.ENTRY, source=IntentSource.MANUAL, intent_id=manual_intent_id(90001), symbol=O, ref_price=h.app.market_data.quote(O).price, valid_until=clock.now() + timedelta(seconds=60))])`. 기대: `r.state is IntentState.RISK_REJECTED`, `r.reason_code` = 표 순서로 처음 거절한 규칙의 id, 그 규칙의 원인 = `L.verdicts(intent_id=r.intent_id)`의 `rules`에서 같은 `rule_id` 줄의 `note_ko`를 `:` 앞까지 읽은 것, 그 종목의 새 주문 0건. 거절을 확인할 때만 쓴다(통과한 의도를 제출하는 것은 사이클이다). 의도 id의 번호는 90001부터 하나씩 올린다. `source=MANUAL`이라 I11(판단의 사슬)의 대상이 아니다 |
| 진입 시각 | 따로 적지 않으면 `T`는 09:20 사이클, `O`는 09:30, `X`는 09:40에 진입 제안(`EntryStyle.MARKETABLE_LIMIT`) |
| 끝 | 모든 테스트는 `run_to_end()` → `stop()` → `assert_ok(skip=…)`로 끝난다(재시작 시나리오 포함). `skip`은 7.4절의 표만 |
| "중복 주문 0건" | I1 + I6이 판정한다. 따로 세는 경우만 표에 적는다(`facts = sim_facts(h.sim)`) |
| 시나리오 파일 | `SCENARIO` 이름의 번들 파일(9.2절)을 쓴다. 없으면 같은 내용을 테스트가 TOML로 써서 경로를 넘기고 `docs/requests/`에 추가를 요청한다 |
| 이틀 | `async with sim_trader(...)`를 닫고 `await clock.sleep_until(kst(D_NEXT, DAY_START))` 후 `sim_trader(clock, trade_date=D_NEXT, scenario="normal_day", keep_ledger=True, settings={"SIM_INITIAL_CASH_KRW": 전날 시뮬레이터 현금})`. 전날을 보유 0으로 끝낸 경우만 쓴다 |

### 9.2 시나리오 파일이 담아야 하는 것 (`sim/scenarios/<이름>.toml`, W3-03. 스키마는 `simulator.md`)

모든 파일: 역할 `target`·`other`·`third`가 09:10부터 에이전트의 후보에 들 만큼 유동적이고, 아래에 적지 않은 구간의 가격은 진입가의 ±1% 안이다(손절·익절에 닿지 않는다). 시각은 `D0` KST.

| 이름 | 쓰는 곳 | 내용 |
|---|---|---|
| `normal_day` | S01, S16, 이틀째 | 결함 없음. 규칙 모델로 왕복 1건 이상 |
| `quiet_day` | S07~S10, S12, S15(a), S19 | 결함 없음. `near_limit` 역할 종목은 상한가까지 8% 미만 |
| `rate_storm` | S02 | 10:00:00~10:05:00 시세·계좌 조회에 유량 거부 연발(주입 표시) |
| `ws_outage` | S03 | 11:00:00 스트림 끊김, 90초 동안 재연결 거부. 11:00:30 `target` −6% 갭 |
| `order_timeout` | S04 | `target`의 첫 신규 주문: 접수하고 응답은 유실 |
| `partial_fill_cancel` | S05 | `target` 매수: 2초 뒤 40% 체결, 그 뒤 체결 없음 |
| `reconcile_mismatch` / `reconcile_mismatch_two` | S06 | 10:07:30 `target` 보유를 외부에서 절반으로 / `other`도 함께 |
| `daily_loss_halt` | S11 | 10:30:00 `target` −6% 갭 |
| `token_expiry` | S13(a) | 10:00:00 뒤 첫 조회에 토큰 만료 응답, 재발급 60초 뒤 한 번 더 |
| `token_fatal` | S13(b) | 10:00:00 뒤 첫 조회에 치명 인증 응답 |
| `vi_and_halt` | S14 | 10:30:00 `target` VI 120초(그 사이 −6%), 10:39:50 `other` VI 120초, 11:00:00 `third` 거래정지 30분 |
| `reject_matrix` | S15(b) | `target`의 신규 주문 1~5번째를 차례로 틱·제한폭·현금·수량·장 종료 사유로 거부 |
| `stop_between_cycles` | S17 | `target` 매수: 2초 뒤 40% 체결 후 정지. 10:01:00 `target` −6% 갭(한 틱) |
| `shutdown_during_order` | S18 | `target`의 첫 신규 주문: 접수하고 응답을 20초 늦춤 |
| `fee_calibration` | S20 | 수수료율이 시드와 다르다 |
| `orders_swapped` | 8.1절 | 아키텍처 14.2절 |

### 9.3 대본과 단언

표기: `ev` = `h.events()`, `L` = `h.ledger`, 시각은 `D0` KST. "→"는 그 시각까지 `run_until`. 단언은 공통 단언(9.1절)에 **더하는** 것이다. F는 아키텍처 16절의 행.

| # | 설정·시나리오 | 대본 | 단언 | F |
|---|---|---|---|---|
| S01 | `normal_day`, `LLM_MODE=rules` | `run_to_end` | `job_runs`에 `error`·`missed`·`interrupted` 0건, `intraday_cycle`은 슬롯 35개에 `ok` 35건(`run_key` 유일), `pre_market`·`pre_close`·`close`·`eod_report` 각 1건 `ok` · `runs(kind=CYCLE)` 35건, 슬롯 중복 없음, `SKIPPED`가 아닌 실행마다 판단 1개 · **매 사이클 대사**(아키텍처 7.4절 3단계): `SKIPPED(account_stale)`가 아닌 CYCLE 실행마다, 실행의 `started_at`과 판단의 `created_at`(판단이 없으면 실행의 `finished_at`) 사이에 끝난 `reconcile_runs(scope=FULL)` 행이 1개 이상 있고 `outcome`이 `FAILED`가 아니며, 그 대사의 `started_at`~`finished_at` 안에 `broker_as_of`가 든 `account_snapshots` 행이 있다 · `round_trips ≥ 1`, `ev.count("risk.protective_exit") ≥ 1` · 15:30 뒤 `reconcile.finished`의 `outcome ∈ {CLEAN, HEALED}` · `report.daily_published` 1건, `daily_summary(D0)` 있음 · 끝 상태 `RUNNING` · ERROR 로그 0건. 둘째 테스트 `test_s01_same_seed_same_digest`(동기 테스트. `@virtual` 없음): `simday.run_day(DayOptions(data_dir=tmp_path / "a"))`와 `"b"`가 둘 다 `ok`이고 `ledger_digest`·`journal_digest`가 같다 | — |
| S02 | `rate_storm` | `T` 09:20 진입 → 10:02 `command(TradingFlatten(scope=FlattenScope.SYMBOL, symbol=T))`(10:00 사이클이 건너뛰어져도 폭주 중에 주문이 나간다) → 10:10 | `ev.count("broker.rate_limited") ≥ 1` · 10:00~10:05에 만든 주문이 1건 이상이고 전부 `acked_at − created_at ≤ 5초`(주문 차선 우선) · `state_timeline()`에 `HALTED`·`KILLED` 없음 · 폭주 중 `SKIPPED` 실행의 사유는 `account_stale`·`market_data_stale`뿐 | F10 |
| S03 | `ws_outage` | `T` 09:20 진입 → 11:00:20 `O` 직접 제안(9.1절) → 11:10 | `broker.stream_state`가 `LIVE` → (비 `LIVE`) → `LIVE` 순서, 비 `LIVE` 구간 길이 90~150초 · 진입 차단: 11:00 사이클의 요청(`model.requests`)은 `context.entries_allowed is False`이고 `entries_block_reason`이 `health_gate` 또는 `stale_market_data`, 직접 제안은 `B04`(원인 `stream_not_live`)로 거절, 그 구간에 `O`의 주문 0건 · 그 구간 안에 `risk.protective_exit(symbol=T)`와 매도 체결(폴링 경로) · 그 구간의 `broker_calls(lane=QUOTE)` ≥ 3건 · 복귀 뒤 `market.watch_plan_applied` 1건 이상 | F15 |
| S04 | `order_timeout` | `T` 09:20 진입 → 09:25 | `order.unknown` 1건(`delivery=AMBIGUOUS`) → `order.resolved` 1건, 간격 ≤ `EXEC_UNKNOWN_MAX_AGE_S` · 그 주문은 종결 상태이고 `needs_operator=False`, `broker_order_no`가 시뮬레이터의 것과 같다 · 시뮬레이터가 받은 `T` 신규 주문 1건 | F01 |
| S05 | `partial_fill_cancel` | `T` 09:20 진입 → 09:25 | 주문 `CANCELED`, `0 < filled_qty < qty`, `canceled_qty = qty − filled_qty` · 취소 `order_actions` 1건 `CONFIRMED`, 생성 시각이 접수 + `EXEC_ENTRY_MARKETABLE_TTL_S` 이후 5초 안 · 의도 `DONE`, `result=PARTIALLY_FILLED` · 포지션 수량 = `filled_qty`, 그 포지션의 `ACTIVE` 계획 1개 | F37 |
| S06 | (a) `reconcile_mismatch` (b) `reconcile_mismatch_two`, (b)는 `skip={"I4"}` | `T`(와 (b)는 `O`) 진입 → 10:15 | (a) 10:07:30 뒤 `reconcile_runs` 2건이 지난 다음에야 `adjustments` 1건(`symbol=T`) · `symbol_blocks(symbol=T, reason=POSITION_MISMATCH)` 활성 · 포지션 수량 = 시뮬레이터 보유 · 상태 `RUNNING` (b) `HALTED`이고 사유에 `reconcile_mismatch` · 그 뒤 매수 주문 0건 | F39 |
| S07 | `quiet_day` | (a) `arm(AFTER_PREWRITE_1)`, `T` 09:20 진입 → `crashed()` → `restart()` (b) `arm(DURING_ORDER_POST)` 같은 순서 | 공통: `system.unclean_shutdown_detected` 1건 (a) 그 주문 `NOT_SENT`, 의도 `DONE(NOT_SENT)`, 재시작 시점에 시뮬레이터가 받은 주문 0건 (b) `order.unknown` → `order.resolved`, 시뮬레이터가 받은 `T` 신규 주문은 끝까지 1건 | F35, F36, F45 |
| S08 | `quiet_day` | (a) 대본 `at={"09:20": crash()}` → `crashed()` → `restart(decision=새 모델)` (b) `arm(AFTER_INTENT_CREATED)`, `T` 09:20 진입 → `crashed()` → `restart()` → 09:35 | (a) 09:20 실행 `ABANDONED`, 그 실행의 의도 0건, `system.trader_started.runs_abandoned = 1` (b) 실행 `ABANDONED`, 그 의도 `CANCELED`, 시뮬레이터가 받은 주문 0건 · 둘 다: 09:30 실행은 `DONE` 또는 `SKIPPED` | F30 |
| S09 | `quiet_day`, `APPROVAL_MODE=manual`, `with_api`, `with_telegram`, `@virtual(real_io="timers")` | 09:20 `T` 제안 → Telegram 버튼으로 승인(`approval_callback_data`) → 같은 건을 대시보드로 다시 승인·거부 / 09:30 `O` 제안 → 대시보드로 거부 / 09:40 `X` 제안 → 무응답 / 10:00 `X` 재제안 → 대기 중 `stop()` → `restart()` → 대시보드로 승인 | `T`: 승인 → 주문 1건 체결. 같은 판정의 반복은 `SUCCEEDED`, 반대 판정은 `REJECTED(precondition_failed)` · `O`: `DENIED`, 주문 0건 · `X` 1차: `APPROVAL_TTL_S` 뒤 `approval.expired`, 의도 `EXPIRED`, 주문 0건 · `X` 2차: 재시작 뒤에도 `pending`, 승인 뒤 주문 **정확히 1건**, 실행 `WAITING_APPROVAL` → `DONE` · 승인 요청마다 Telegram 메시지 1건이고 닫힐 때 수정된다(`edits`) | F31, F33 |
| S10 | `quiet_day`, `with_api`, `with_telegram`, `real_io="timers"` | (a) 09:50 `O`를 `PASSIVE_LIMIT`로 제안(대기 주문) → 09:51 `api_command("/api/control/kill")`(대기 주문의 수명 `EXEC_ENTRY_PASSIVE_TTL_S` 120초 안) → 10:05 → `stop()`·`restart()` → `reset`(`ack_reasons=[operator_kill]`) → `resume` (b) Telegram `/kill` → 확인 버튼 → 같은 업데이트 `redeliver` | (a) `KILLED`, 사유 `operator_kill` · `KillResult`: `cancel_requested = cancel_confirmed ≥ 1`, `cancel_pending = orders_left = 0`, `deferred`는 거짓. 살아 있는 주문 0건 · kill 뒤 시뮬레이터가 받은 신규 주문 0건 · kill부터 `reset`까지 `intraday_cycle` 작업은 `skipped`(`skip_reason` `trading_killed`)이고 그 사이에 시작한 `runs` 행은 없다(작업 가드가 실행을 만들기 전에 막는다. `ops.md` 4.2.3절 G5) · 재시작 뒤에도 `KILLED` · `reset` → `PAUSED`, `resume` → `RUNNING`(둘 다 `expect.version`) (b) `KILLED`, `commands(type="trading.kill")` 1건(재전달 무시) | F59 |
| S11 | `daily_loss_halt`, `RISK_DAILY_LOSS_LIMIT_PCT="0.2"`(진입 수수료만으로는 닿지 않고 −6% 갭이면 닿는다) | `T` 09:20 진입 → 11:00:20 `O` 직접 제안(9.1절) → 끝 → 이틀째(9.1절) 09:15 | 10:30 전에는 `risk.limit_breached` 0건 · 10:30 뒤 `risk.protective_exit(symbol=T)`와 매도 체결, `risk.limit_breached(reason=daily_loss)` → `HALTED`(사유 `daily_loss`) 순서(한도 판정은 대사 뒤에 돌므로 청산과의 앞뒤는 정하지 않는다) · 정지 뒤 매수 주문 0건: 직접 제안은 `B01`(원인 `trading_not_permitted`)로 거절, 보유가 없는 사이클은 `SKIPPED(nothing_to_decide)`라 모델 호출 0회 · `D_NEXT`: `trading.state_changed`(`trigger=auto_release`) 1건, 새 사유에 `daily_loss` 없음 | F41 |
| S12 | `quiet_day` | 대본(호출 순서. 첫 호출은 09:10): `hold()`, `T` 진입, `fail(REFUSED)`, `fail(TRUNCATED)`, `fail(SCHEMA_FAILED)`(09:50. 차단기가 열려 10:00에는 부르지 않는다), `hold()`(10:10), `hang()`, 그 뒤 기본 `hold()` → 11:30 | 실패 호출마다 판단 `HOLD_FALLBACK` 1건(합 4건), 그 실행의 `outcome=LLM_HOLD` · 셋째 실패에서 `agent.model_fallback(breaker_open=True)` · 열린 동안(`LLM_BREAKER_COOLDOWN_S`) 대본 모델 호출 0회, 판단의 `model_name`은 규칙 모델, `ENTRY` 의도 0건 · 다음 성공에서 `agent.model_fallback(breaker_open=False)` · `hang()`은 `LLM_DEADLINE_S` 뒤 `TIMEOUT`으로 기록 | F25, F26, F29 |
| S13 | (a) `token_expiry` (b) `token_fatal`, `skip={"I4"}`, 진입 없음 | (a) `T` 09:20 진입 → 끝 (b) → 10:10 → 끝 | (a) 만료 뒤 토큰 발급 1회, 실패했던 조회는 성공(`broker.call_failed` 0건) · 둘째 만료 뒤의 발급은 첫 재발급 + 600초(아키텍처 16절 F07의 발급 간격) 이후(I9도 간격을 판정한다) · 상태 `RUNNING` 유지 (b) `broker.auth_failed(fatal=True, latched=True)` → `HALTED`(사유 `broker_auth`) · 그 뒤 `facts.tokens` 수 불변 · 알림 1건 | F07, F08 |
| S14 | `vi_and_halt` | `T` 09:20 진입 / 10:40:20 `O` 직접 제안(9.1절) / 10:50 사이클에 `O` 진입 / 11:10:20 `X` 직접 제안 → 11:20 | `T`: `risk.protective_exit`의 시각 ≥ 그 종목 `market.symbol_status`의 `vi_hold_until`(보류 뒤 재평가), 그 전에 `T` 매도 주문 0건 · 심사: 10:40 요청의 `context`에서 `O`가, 11:10 요청에서 `X`가 `candidates`에 없고 `excluded`에 있다(보류·정지 중에는 틱도 없어 사유는 `vi_or_halt`, `stale`, `not_tradable` 가운데 하나다) · `O`: 직접 제안은 `B11`(원인 `vi_hold`)로 거절, 10:50 진입은 주문 1건 · `X`: `market.symbol_status(halted=True)` 1건, 직접 제안은 `B10`으로 거절되고 `B11` 줄의 원인은 `halted` · I5 통과 | F21 |
| S15 | (a) `quiet_day`. 테스트 셋: ① `RISK_MIN_ORDER_KRW="1000000000"` ② `SIM_INITIAL_CASH_KRW="50000"` ③ 기본 설정 (b) `reject_matrix`, `RISK_MAX_ENTRIES_PER_DAY="10"`(브로커가 거부한 진입도 하루 횟수에 들어간다. 기본 3이면 넷째부터 B08이 막는다) | (a) ①② `T` 09:20 진입 ③ 09:20:20 `near_limit` 직접 제안(9.1절. 상한가에 가까운 종목은 후보가 되지 못한다) → 09:25 (b) 09:20~10:00 다섯 사이클에 `T` 제안 | (a) 의도 `RISK_REJECTED`: ① `B30`(원인 `below_min_order`) ② `B30`(`qty_zero`) ③ `B13`(`near_upper_limit`). 주문 행 0건, 시뮬레이터가 받은 주문 0건 (b) 주문 5건 전부 `REJECTED`, `reject_code` 5개가 서로 다름, 주문마다 전달된 호출 1건(재시도 없음), `UNKNOWN` 0건, 의도 `DONE(BROKER_REJECTED)` | — |
| S16 | `normal_day`; (a) `trade_date=D_HOLIDAY` (b) `D_LATE_OPEN` (c) `D_NO_CALENDAR`, (a)(c)는 `skip={"I4"}` | 각각 `run_to_end` | (a) 시뮬레이터가 받은 주문 0건, 거래일 작업의 `job_runs` 행 0건(그날 계획에는 `plan_day`와 `maintenance_daily`뿐이다), 상태는 `HALTED`가 아님 (b) `intraday_cycle`의 `scheduled_for` = `session.cycle_slots`(첫 슬롯 10:10), `session.open` 전 주문 0건, I1~I14 (c) `HALTED`(사유 `calendar_missing`), 주문 0건, `job_runs`는 부팅의 `plan_day` 한 행뿐이고 `error`다(거래일 작업은 계획에 없어 `skipped` 행도 없다. `ops.md` 4.1.2절) | F23 |
| S17 | `stop_between_cycles` | 10:00 사이클에 `T`를 `PASSIVE_LIMIT`로 제안 → 10:02 | `risk.protective_exit(symbol=T)`의 시각 − 10:01:00 ≤ 0.250초 · 순서: 진입 주문 `CANCELED`(부분 체결 유지) → 매도 `order.created` → 매도 체결 · 포지션 수량 0, 계획 `CLOSED` · I2 통과(동시에 살아 있는 주문 1개 이하) | — |
| S18 | `shutdown_during_order` | `T` 09:20 진입 → `until(SUBMITTING 주문 1건)` → `stop()` → `restart()` → 09:30 | `ShutdownReport.clean`, `system.trader_stopped`의 `budget_used_s ≤ SHUTDOWN_BUDGET_S`, `orders_marked_unknown ≤ 1`(응답을 기다리는 T4 안에 주문 기한 `KIWOOM_ORDER_TOTAL_TIMEOUT_S`가 먼저 끝나면 그 자리에서 `UNKNOWN`이 되어 0이다) · 종료 직후 그 주문 `UNKNOWN`, `SUBMITTING` 0건 · 재시작 뒤 `order.resolved`, 시뮬레이터가 받은 `T` 신규 주문 1건 | F36, F48 |
| S19 | `quiet_day`, `with_api`, `real_io="timers"`, `CONTROL_HEARTBEAT_INTERVAL_S=1`, `CONTROL_HEARTBEAT_STALE_S=2` | 09:30 `pause` 왕복 → SSE 열기·닫기·재개 → `stop()` → 실제 2.2초 대기(`clock.hold()` 안) → `resume` 시도, `kill` 적재 → `restart()` | 명령 `SUCCEEDED`, `GET /api/commands/{id}`가 같은 상태 · SSE: 첫 프레임 `hello`, 이벤트 id가 `<epoch>-<n>` 증가, `Last-Event-ID` 재개는 그 뒤 것만, 틀린 id는 `reset(bad_last_event_id)`, 앞선 id는 `reset(ahead_of_server)`, 세션당 상한 + 1번째 연결에서 `bye(too_many_streams)` 1건 · trader 다운: `resume`은 503 `trader_unavailable`, `kill`은 202와 `PENDING` · 재시작 뒤 `kill` `SUCCEEDED`, 상태 `KILLED` | F54, F57 |
| S20 | `fee_calibration` | `T` 09:20 진입, 09:50 사이클에 `exit_decision(symbol=T)` → 끝 → 이틀째 09:15 | `fee_rates(source=CALIBRATED)` 1건 이상, 같은 `(env, instrument_class, side)`의 시드 행과 `rate`가 다름 · 이틀째 첫 `CycleRequest.context.cost.buy_fee_rate` = 보정된 매수 수수료율 | — |

S09·S10의 Telegram 확인 메시지에서 누를 버튼은 `message.buttons[0]`이다(가정 N-3). API 경로와 본문 모양은 아키텍처 13.2~13.3절의 것만 쓴다.

---

## 10. 실패 처리 요약 (테스트 기반 시설)

패키지별 표는 4.10절(가상 시간)과 7.5절(가상 하루·Harness)에 있다. 나머지:

| 실패 | 감지 | 대응 |
|---|---|---|
| 테스트가 실제 브로커·LLM·Telegram에 닿으려 함 | `block_network`(`NetworkBlocked`), 가상 루프의 `RealIoForbidden` | 테스트 실패. 통과시키는 예외 목록은 없다(루프백만) |
| 개발자 환경의 실제 자격 증명이 테스트에 새어 듦 | `scrub_environment`(자동) | 지워진 채로 실행. 설정은 `base_settings_map`의 카나리만 쓴다 |
| 비밀이 로그·원장·응답에 남음(아키텍처 5.5절) | `LogCheck`(모든 테스트), I13(e2e·`sim day`) | 테스트 실패. 보고에는 위치만 |
| 태스크·스레드·연결 누수 | `VirtualTimeLeak`, `_kia_leaks`(`LeakCheck`를 품는다), `filterwarnings = error` | 테스트 실패 |
| 느린 테스트·느린 트랜잭션 | 5.6절의 훅, `LogCheck` | 테스트 실패(2.3절의 한도) |
| 플러그인 import가 깨짐(모든 패키지가 멈춘다) | W0-06 수용의 `python -W error -c "import …pytest_plugin"`, 가드 F7 | 플러그인은 모듈 수준 import를 3.6절의 넷으로 제한한다 |
| 가짜가 포트 계약과 어긋남 | `test_fakes.py`의 프로토콜 표면 검사 | `core`가 바뀌면(동결이므로 드묾) 가짜를 고친다 |
| 시나리오 파일이 요구(9.2절)와 다름 | `model.errors`(후보에 없는 종목), `model.at`에 남은 단계(불리지 않은 사이클), 대본 단언 실패 | 테스트에 TOML을 쓰고 요청 파일로 번들 수정을 요청 |
| 불변식 위반 | `check_all` | e2e 실패·`sim day` 종료 1. **불변식을 고치지 않는다** — `skip`은 7.4절 표뿐이고 판정식 변경은 이 문서의 개정이다 |

e2e가 덮는 아키텍처 실패 행은 9.3절 표의 F 열이다. 나머지 행은 그 영역 문서의 단위 테스트가 덮는다.

## 11. 패키지 표

파일 목록은 부록 A와 같다(파일 목록에 대한 변경 요청은 없다). "줄"은 `src/` 아래 코드의 추정치이고 테스트는 따로 적었다. 같은 웨이브의 다른 패키지와 검사 영역을 나눠 가진 패키지는 `scripts/check.sh --own`(3.5절)으로 완료를 판정한다. 영역 전체의 검사는 웨이브 끝의 합동 관문이다.

| 패키지 | 파일 | critical | 줄(분할 지점) | 같은 웨이브에서 필요한 것(정확한 이름) | 수용 검사(실제 브로커·LLM·Telegram 없이) |
|---|---|---|---|---|---|
| W0-06 | 0절의 행 | 예(네트워크·환경 가드와 시간·와이어·계층 가드가 이후 모든 웨이브의 안전망) | 490(`guards.py` 170, `pytest_plugin.py` 150, `db.py` 스텁 40, `check.sh` 130) + 가드 테스트 700. `--own`과 `CHECK_OWN`(3.4절, 3.5절), `--strict`의 `CHECK_STRICT=1`, `sim` 영역의 `export` 데이터 행 검사는 첫 구현 뒤에 더한 일이라 이 숫자에 없다. **W0-06에 남은 일이고 웨이브 2가 시작되기 전에 3.7절의 시험과 함께 넣는다**(웨이브 1과 2의 여러 패키지가 `--own`으로 완료를 판정한다) | W0-04 `kiwoom_agent.broker.kiwoom.spec.ALL_WIRE_NAMES: frozenset[str]`(`test_wire_names.py`), W0-01·02 `core.settings.KNOWN_PREFIXES` | 3.7절 |
| W1-04 | `vtime/clock.py`, `loop.py`, `quiescence.py`, `tracked_sqlite.py`, `testkit/virtual.py` | 아니오 | 720(`clock` 240, `loop` 300, `quiescence` 50, `tracked_sqlite` 80, `virtual` 50) | 없음(`core`만) | 4.11절(`scripts/check.sh vtime` + `testkit/virtual.py`의 `--own`) · `test_deterministic_under_thread_jitter` 5회 동일 |
| W1-06 | `testkit/dates.py`, `ids.py`, `builders.py`, `db.py`, `guards.py`, `pytest_plugin.py` | 아니오 | 650(`dates` 40, `ids` 60, `builders` 400, `db` 150). `guards.py`·`pytest_plugin.py`는 W0-06이 만든 것을 유지 | W1-04 `vtime.tracked_sqlite.tracked_connect`, W1-01 `storage.db.Database`·`storage.guard.LedgerRole`(전부 `db.py`의 함수 안 import. 없으면 원장을 여는 테스트만 실패한다). 수용은 둘이 병합된 뒤다(부록 A의 웨이브 1 순서) | 5.7절(`--own`) · `scripts/check.sh core` |
| W1-10 | `testkit/fakes.py`, `crash.py`, `events.py`, `asgi.py` | 아니오 | 1,050(`fakes` 620, `crash` 150, `events` 100, `asgi` 180). 분할: ① `fakes.py` ② `crash.py`·`events.py`·`asgi.py`(서로 독립) | W1-04 `vtime.tracked_sqlite.TrackedConnection`(`crash.py`), `vtime.clock.VirtualClock`·`testkit.virtual.virtual`(테스트) · W1-06 `testkit.builders`·`dates`·`db`·`ids`(테스트). 수용은 둘이 병합된 뒤다(부록 A의 웨이브 1 순서) | 6.5절(`--own`) |
| W4-04 | `app/simday.py`, `testkit/harness.py`, `ledger_views.py`, `invariants.py` | 예(주문·잔고 안전의 판정 기준 I1~I14) | 1,200. 분할: ① `ledger_views.py`(230) + `invariants.py`(330) ② `simday.py`(320) + `harness.py`(320). ①은 W4-01 없이 끝낼 수 있다 | W4-01 `app.trader.build_trader_app`, `TraderOverrides`, `TraderApp`(가정 O-1~O-3, O-5), `app.api_main.build_api_app`·`ApiOverrides`(O-6) · W4-02 `app.lifecycle`(`TraderApp.start`·`shutdown`의 실제 구현) · **W4-03 `app.cli.main`**(`sim day`, `export`): 수용 검사 ③ `scripts/check.sh sim`이 부른다. 그래서 순서는 W4-03 수용 → W4-04 수용이다(코드는 나란히 쓴다. 부록 A의 웨이브 4 순서). 반대 방향으로 W4-03은 `simday.cli`, `simday.main`, `simday.DayOptions`, `simday.ServeHook`, `simday.new_run_dir`을 쓴다(O-7) | 7.6절의 셋: ① `--own` ② `simday.cli(["--json"])`이 `normal_day`를 완주하고 `ok` ③ `scripts/check.sh sim`(W4-03 수용 뒤) |
| W5-01 | `tests/contract/**`, `tests/integration/**` | 예(주문 경로의 닫힌 실패 판정) | 테스트 1,400(계약 800 + 통합 600). 분할: `tests/contract/**` / `tests/integration/**`(서로 독립) | 없음 | `scripts/check.sh --own tests/contract tests/integration`(린트와 가드까지 본다) · 계층 예산(2.3절) 안 |
| W5-02 | `tests/e2e/test_s01`…`test_s07` | 예 | 테스트 750 | 없음 | `scripts/check.sh --own tests/e2e/test_s0[1-7]*.py`(셸이 파일 이름으로 편다) · 각 60초 안 |
| W5-03 | `test_s08`…`test_s14` | 예 | 테스트 850 | 없음 | `scripts/check.sh --own tests/e2e/test_s0[89]*.py tests/e2e/test_s1[0-4]*.py` · 각 60초 안 |
| W5-04 | `test_s15`…`test_s20` | 예 | 테스트 750 | 없음 | `scripts/check.sh --own tests/e2e/test_s1[5-9]*.py tests/e2e/test_s20*.py` · 각 60초 안. S01~S20 전체가 360초 안인지는 세 패키지가 모인 뒤 W5-05가 본다(3.5절의 릴리스 행) |

## 12. 계약 변경 요청과 남은 한계

열려 있는 계약 변경 요청은 없다. 이 문서가 낸 둘(CR-T1, CR-T2)은 계약 1.1.0에서 아키텍처 4.3절의 규칙 7과 규칙 6에 들어갔다.

남은 것은 요청이 아니라 알고 받아들인 한계다. 오른쪽이 그것을 메우는 곳이다.

| 한계 | 메우는 곳 |
|---|---|
| `scripts/check.sh --own`의 통과는 합쳐진 트리의 통과가 아니다: 형제 파일과의 타입, 등록된 SQL 전체의 자가 검사, 남의 경로의 가드 위반은 보지 않는다 | 웨이브 끝의 합동 관문(3.5절) |
| 대본 모델을 쓰는 e2e에서는 게이트 G9(변화 없음)가 언제나 꺼져 있다(7.2.2절 1번) | `agent.md` 12절의 `test_gate.py`(`test_g9_…`) |
| 심사가 먼저 빼는 종목은 사이클에서 리스크 게이트까지 가지 못한다. e2e는 심사의 제외와 게이트의 거절을 따로 본다(9.1절 "직접 제안") | `risk.md`의 규칙 단위 테스트 |
| 시나리오의 `[[llm]]` 재생에는 규칙 모델 대비가 없다: 적지 않은 사이클은 진입 없이 전부 `HOLD`다(7.1.4절) | 규칙 모델의 하루는 `[[llm]]`이 없는 시나리오로 돌린다 |
| `--wall`·`--serve`로 돈 하루는 해시가 같다고 보장하지 않는다(7.1.3절) | 재현성은 기본 `sim day`와 S01의 둘째 테스트가 본다 |
| 충돌 주입은 메모리 안의 사망이다: 페이지 캐시 유실과 커널의 정리는 흉내 내지 않는다(7.2.3절) | `tests/integration/crash`(실제 프로세스) |

요청하지 않고 이 문서 안에서 푼 것: `app/simday.py`·`testkit/**`의 실제 시간(벽시계 허용 목록 밖 → `SystemClock()`의 메서드만 사용) · `simday`의 import 제한(API 서버는 `ServeHook` 주입, 원장 요약과 재생에 쓰는 조회는 `testkit.invariants` 경유) · 시나리오의 종목 지칭(역할 이름, 가정 SIM-4).

## 13. 다른 영역에 대한 가정

이름이 실제와 다르면 "쓰는 자리"의 함수 하나만 고친다(요청 불필요). 동작이 다르면 요청 파일이 필요하다. 계약 스튜어드가 상대 문서와 대조해 어긋난 항목(S-1, S-2, O-4, O-7, N-1, N-3, X-2, X-3)을 양쪽에서 맞췄다.

| id | 문서 · 패키지 | 가정(이름과 시그니처) | 쓰는 자리 |
|---|---|---|---|
| S-1 | `storage.md` 4.1절 · W0-03 | `storage.migrate.migrate(settings: CommonSettings, *, wall: WallClock, ids: IdFactory) -> MigrateReport`(동기, 멱등): 빈 파일에 스키마·시드·kv `meta/*`를 만들고 WAL로 둔다. 표준 `sqlite3`만 쓰고, import만으로는 부작용이 없다 | `testkit.db.migrate_ledger`, `simday.prepare_run_dir` |
| S-2 | `storage.md` 5.1절 · W1-01 | `storage.db.Database(settings, *, role: LedgerRole, clock: Clock, wall: WallClock, connect=…, tail=False, self_check=True)`: 생성자는 I/O가 없다(`open_database`는 `role=LedgerRole(process.value)`로 만든다). `async open()`·`async close()`가 따로 있고 `DatabasePort`를 만족한다. 100 ms(`SQLITE_TX_SLOW_MS`) 이상 걸린 트랜잭션은 `event="db_tx_slow"`, `elapsed_ms`를 단 경고 로그를 남긴다 | `testkit.db.open_database`, `LogCheck` |
| S-3 | `storage.md` · W0-03 | DDL의 컬럼 이름은 `core` 모델의 필드 이름과 같다(JSON 컬럼의 접미사 같은 예외는 `VIEWS`에 적는다). 시각은 27자 UTC 텍스트. `storage/sqlreg.py`가 등록된 SQL을 열거한다. `storage/schema_snapshot.sql`과 `storage/guard.py`(api 쓰기 허용 테이블)가 있다 | `testkit.ledger_views.VIEWS`, 8.1절 |
| O-1 | `ops.md` 8.1절 · W4-01 | `app.trader.build_trader_app(settings: TraderSettings, overrides: TraderOverrides \| None = None) -> TraderApp`(동기, I/O 없음) | `simday`, `harness` |
| O-2 | 같음 | `TraderOverrides`의 필드: `clock`, `wall`, `ids`, `rng`, `http_transport`, `ws_connector`, `telegram_transport`, `decision_model`, `connect`, `watchdog`, `scheduler_autorun`. `http_transport`·`ws_connector`를 주면 내장 시뮬레이터를 만들지 않는다. `decision_model`은 공급자 모델만 대체하고 차단기·규칙 모델이 그대로 감싼다(`agent.md`의 `build_model_set(override=…)`). `sim day`는 실제 LLM을 부르지 않으므로(`--llm rules\|fake`) `hold`는 넘기지 않는다 | `simday.build_overrides` |
| O-3 | 같음 | `TraderApp`: `async start()`, `async wait_started(timeout_s=None) -> bool`, `async shutdown(reason) -> ShutdownReport`(`.clean: bool`), 속성 `db: DatabasePort`, `events: EventPublisher`, `commands: CommandRepo`, `driver`(가상 시계에서는 `ClockJobRunner`: `async run(start, end) -> int`), `calendar`, `broker`, `realtime`, `trading_state`(`current()`), `market_data: MarketDataPort`, `intents: IntentSink` | `simday.drive_schedule`, `emit_sim_finished`, `OperatorReplay`(7.1.4절), `harness`, 8.1절, 직접 제안(9.1절) |
| O-4 | 같음 | (쓰지 않는다. `app.trader`에 마이그레이션 함수를 기대하지 않는다: `simday.prepare_run_dir`는 `storage.migrate.migrate`를 직접 부른다. S-1) | — |
| O-5 | `ops.md` 3.5·3.6절 · W1 | `TraderApp.lock: ProcessLock`의 `release()`는 동기·멱등이다. Supervisor의 치명 경로는 주입된 워치독의 `exit_now(code, reason)`만 부른다(`os._exit` 직접 호출 없음). 가상 시계의 기본 워치독은 스레드를 만들지 않는다 | `harness`(충돌) |
| O-6 | `ops.md` 8.3절 · W4-01, `api.md` · W2-22·23 | `app.api_main.build_api_app(settings: ApiSettings, overrides: ApiOverrides \| None = None) -> ApiApp`. `ApiOverrides(connect=…, port=…)`. `ApiApp.asgi`는 소켓 없이 구동할 수 있는 ASGI 앱이고(lifespan은 허브의 `prime()`만 부른다. 허브의 루프는 `ApiApp.hub_run`이고 `api.start()`를 부르지 않는 쪽이 직접 태스크로 돌린다), `await ApiApp.ops.open_ledger()`·`close_streams()`·`close_ledger()`가 있다. `api.auth.hash_password(password: str) -> str` | `harness`(`with_api`) |
| O-7 | `ops.md` 10.1절 · W4-03 | `app/cli.py`의 `sim day` 처리는 `simday.cli(<sim day 뒤의 인자>, serve=<ServeHook>)` 한 줄이다(자기 파서로 해석했다면 `simday.main(DayOptions(…), serve=…, as_json=…)`). `ServeHook`은 `cli.py`가 만든다(`ops.md` 10.1절의 `_serve_hook`이 이 모양이다): `(settings, clock, port)`를 받아 같은 `DATA_DIR`의 `ApiSettings`로 `build_api_app(…, ApiOverrides(port=…))`를 띄우고 기준 URL을 내주며, 나갈 때 내린다(`clock`을 api에 넘길지는 `ops.md`·`api.md`가 정한다). `simday`는 `app.api_main`을 import하지 못한다. `dev` 명령은 `simday.new_run_dir(base, trade_date, seed)`로 실행 디렉터리를 만든다 | 7.1절, 3.5절 `sim` 영역 |
| SIM-1 | `simulator.md` 13.1절 · W3-02 | `sim.core.build_sim(settings, *, clock, scenario=None) -> SimKiwoom`(동기). 설정은 `SIM_TRADE_DATE`, `SIM_SEED`, `SIM_SCENARIO`(이름 또는 경로), `SIM_DIALECT`, `SIM_INITIAL_CASH_KRW`, `SIM_TICK_INTERVAL_S`. **스스로 태스크를 띄우지 않는다**: `async with sim.core.running(sim):`이 펌프(`run()`)를 돌리고 `wait_started()`가 끝난 뒤 들어오며 나갈 때 `stop()`한다. 첫 브로커 호출보다 먼저 열고 마지막 `shutdown` 뒤에 닫는다. 펌프의 예외는 거기서 `ExceptionGroup`으로 올라온다. 같은 입력이면 같은 하루다. 시나리오가 현금을 명시하지 않으면 `SIM_INITIAL_CASH_KRW`를 쓰고 `normal_day`는 명시하지 않는다 | `simday.build_sim`, `run_day`(7.1.3절), `Harness`(7.2.2절 3번) |
| SIM-2 | `simulator.md` · W2-07 | `sim/front_inproc.py`의 `SimTransport(sim)`(httpx 전송)와 `MemWsConnector(sim)`(`WsConnector`). 전송 결함은 문서화된 `httpx` 예외로 나타난다. 타이머는 주입된 `Clock`으로만 건다 | `simday.build_overrides` |
| SIM-3 | `simulator.md` · W2-07, W3-02 | 일지에서 읽을 수 있다: 받은 주문·취소 요청(가상 시각, 종목, 방향, 수량, 가격, 수락 여부, 주문번호, 외부 주문 표시), 예절 감사 결과(규칙, 설명, 주입 여부), 발급한 토큰, 일지 해시. 그리고 현재 보유·현금·미체결·체결의 참값. 형식이 깨져 읽지 못한 값은 `None`으로 온다(세는 법은 7.4절의 `sim_facts`) | `testkit.invariants.sim_facts`, 8.1절 |
| SIM-4 | `simulator.md` · W2-05, W3-03 | 시나리오에 역할 표(`target`, `other`, `third`, `near_limit` → 종목코드)가 있고 읽을 수 있다. 번들 시나리오가 9.2절의 이름과 내용으로 있다 | `Harness.role`, 9절 |
| SIM-5 | `simulator.md` · W2-07 | `sim/front_server.py`를 포트 0으로 띄우고 실제 주소를 얻을 수 있다 | 8.2절 |
| SIM-6 | `simulator.md` · W2-05 | 방언 이름 → 클라이언트를 그 방언에 맞추는 설정 묶음(`KIWOOM_WIRE_*`)의 표를 내보낸다 | 8.1절 |
| SIM-7 | `simulator.md` 4.1·4.2·4.4절 · W2-05, W3-02 | `sim.scenario.load_scenario(name_or_path) -> Scenario`(못 읽으면 `ConfigError`의 하위 클래스), `Scenario.llm: tuple[LlmStep, ...]`, `SimKiwoom.scenario.operator: tuple[OperatorAction, ...]`(종목이 코드로 풀려 있다. 필드는 `at`, `action`, `symbol`, `within_s`, `reason`), `SimKiwoom.decision_model() -> DecisionModel`(맞는 단계가 없으면 진입 없이 전부 `HOLD`). 두 표의 뜻은 그 문서의 재생 규칙이 정한다 | 7.1.4절 |
| B-1 | `broker.md` · W0-04 | `spec.ALL_WIRE_NAMES: frozenset[str]`은 `spec.py`가 정의한 와이어 리터럴 전부다 | 가드 3.4.3절 |
| N-1 | `notify_reporting.md` 6절 · W3-17 | `reporting.invariants.check_ledger(ledger_path: Path, trade_date: date, *, only: Collection[str] \| None = None) -> tuple[str, ...]`(동기, 표준 `sqlite3`, 읽기 전용). 위반 문자열은 불변식 id(`I<n>`)로 시작한다 | `testkit.invariants.check_all` |
| N-2 | `notify_reporting.md` · W2-10 | Telegram 클라이언트는 주입된 httpx 전송으로 `<TELEGRAM_API_BASE_URL>/bot<token>/<method>`를 부른다 | `FakeTelegram` |
| N-3 | `notify_reporting.md` · W2-11 | 확인이 필요한 Telegram 명령의 확인 메시지에서 첫 버튼이 "확인"이다. 승인 버튼의 콜백 데이터는 `core.ids.approval_callback_data` | S09, S10 |
| A-1 | `api.md` · W2-22, W2-23 | 아키텍처 13.2~13.4절의 경로·인증·SSE 그대로. `API_COMMAND_WAIT_MS=0`이면 명령 경로는 기다리지 않고 202를 준다 | `AsgiClient`, S09·S10·S19 |
| G-1 | `agent.md` · W3-15 | 그래프는 실제 타이머를 쓰지 않는다(`step_timeout`·재시도 정책 없음). 기한은 `Clock.wait_for`로만 건다 | 가상 루프(`real_io="none"`) |
| X-1 | 모든 영역 | 서비스 루프는 주입된 `Clock`으로만 잔다. 스레드 작업은 `storage`(추적 연결)와 3.4.2절 THREAD 표의 파일뿐이다. 그렇지 않으면 가상 하루가 `RealIoForbidden`으로 멈춘다 | 4.4절 |
| X-2 | `execution.md` 9절 | 빌더는 5.3절의 `a_*`·`an_*` 이름이다(그 문서 9절과 가정 T-6이 같은 이름을 쓴다). 전용 가짜가 없는 포트는 `PortSpy`로 만든다. 쓰기 인자 기록·실패 주입은 `SpyDatabase`, 호출을 붙잡는 관문은 `FakeBroker.gate`(보낼 차례를 기다리는 자리다. 보낸 뒤 응답을 기다리는 시간은 `delay`) | 5.3절, 6.1절 |
| X-3 | `agent.md` 12절 | 웨이브 2~3 단위 테스트는 `LedgerViews`(W4-04 산출물)를 쓰지 않는다. 저장소 포트 또는 `testkit.db.ledger_rows(ledger_path, sql, params=())`를 쓴다(그 문서 12절과 가정 A-TST-2가 이렇게 고쳐졌다) | 2.2절 규칙 5 |
| F-1 | `frontend.md` | `web/package.json`의 `check` 스크립트 | 3.5절 `web` 영역 |
| D-1 | `deploy.md` 3.5·11절 · W4-05, W5-05 | 이미지의 test 단계가 `CHECK_PYTHON=python scripts/check.sh lint types unit contract`를 돌린다. `contract`는 W5-01 뒤에만 준다(그 전에는 종료 코드 2). 그래서 이 줄 그대로 쓰는 곳은 릴리스 검사 TS01이다 | 3.5절 |

## 14. 열린 질문

1. 시뮬레이터가 모의투자 서버와 다르게 동작하는 부분(주문 거부 사유의 분류, VI 프레임의 모양, 유량 거부의 표기, 토큰 만료·치명 코드)은 e2e가 **가정에 대해** 통과하는 것이다. 실제 값은 "needs the official spec"이며 `doctor`의 탐침(아키텍처 14.6절)과 방언 행렬이 메운다. 이 문서의 시나리오는 와이어 값에 기대지 않으므로 값이 바뀌어도 고칠 곳은 `spec.py`와 시뮬레이터뿐이다.
2. `aiosqlite`의 비공개 메서드(4.7절)는 판올림 때 바뀔 수 있다. `uv.lock`이 고정하고 `test_aiosqlite_private_surface`가 지킨다.
3. e2e 계층 예산 360초는 하루 1회 실행 15초를 가정한다. 초과하면 2.3절의 순서로 줄이고, 그래도 넘으면 S01의 재현성 테스트를 `scripts/check.sh sim`에만 남긴다.

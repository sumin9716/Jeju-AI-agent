# deploy.md — 배포·릴리스 상세 설계 (W4-05, W5-05)

상위 문서는 `docs/ARCHITECTURE.md` 15절(구속), 14.4·14.6절, 16절, 부록 A이고 계약은 `src/kiwoom_agent/core`다. 이 문서는 그것을 다시 적지 않는다. 15절이 이미 정한 것(서비스·볼륨·유예 시간·비밀 분리·healthcheck)은 값만 옮기고, 15절이 남긴 것(파일 전문, 환경 예시, 점검표, 절차, 한도, 킷 빌드, 시연, 릴리스 검증)을 확정한다.

표시: **[검증]** = 이 설계를 쓰면서 Docker Engine 29.10.1 / Compose v5.8.1 / buildx 0.39.1에서 실제로 돌려 확인한 동작. **[미검증]** = 샌드박스에서 돌릴 수 없던 것(실제 VM, Docker Hub pull, 데몬 재시작). 미검증 항목은 18절에 모았다. `[가정 X-n]`은 17절의 항목이다.

## 0. 읽기 안내

| 패키지 | 파일 | 이 문서에서 읽을 절 | 아키텍처 | core |
|---|---|---|---|---|
| **W4-05 배포** | `compose.yaml`, `deploy/Dockerfile`, `deploy/compose.ca.yaml`, `deploy/compose.verify.yaml`, `deploy/env.example`, `deploy/env.api.example`, `deploy/compose_check.py`, `deploy/build.sh`, `deploy/check.sh`, `deploy/preflight.sh`, `deploy/tests/test_compose_check.py`, `deploy/tests/test_deploy_files.py`, `deploy/tests/compose.config.json` | 1, 2, 3, 4, 5, 6, 7, 8, 13, 14.1, 15, 16, 17. 9·10절은 운영자용이지만 4·5·6절의 근거이므로 훑는다 | 4.2(트리의 `deploy/`·`kit/`·`scripts/`), 4.5, 5.6(설정 접두사), 6.6(킷을 이미지에 넣는 까닭과 첫 한 시간의 순서), 7.7.3(종료 예산), 9.1(파일 배치), 14.4, **15 전부**, 16(F09, F45~F54, F61, F63, F65), 부록 A 규칙 1·2·6과 W4의 순서 문장 | `settings.py`: `CommonSettings`, `TraderSettings`, `ApiSettings`, `SettingsBase.from_mapping`, `render_env_example`, `setting_catalogue`, `SettingInfo`, `is_setting_like`, `unknown_setting_names`, `KNOWN_PREFIXES` · `about.py`: `EXIT_*` · `errors.py`: `ConfigError` · `enums.py`: `ProcessKind`, `KiwoomEnv` |
| **W5-05 릴리스** | `scripts/verify_release.sh` (이 문서. 부록 A의 (b) 묶음). 같은 패키지의 (a) 묶음 가운데 `src/kiwoom_agent/sim/scenarios/demo_day.toml`은 `simulator.md` 16.4절, `web/e2e/**`는 `frontend.md` 11.6절이 정한다 | 1, 2, 3.3(이미지 불변식), 4.4(검증 덮어쓰기), 4.5, 6.4(`build.sh`·`check.sh`의 호출 규약), 7, 11, 12, 13, 14.2, 15, 17 | 7.8(10번), 14.4, 14.6, 15, 부록 A 규칙 6과 W5의 순서 문장 | `about.py`: `EXIT_OK`, `EXIT_LOCKED`(종료 코드의 뜻뿐) |

구현자가 지킬 순서: W4-05는 조립 웨이브의 마지막이다(W4-01 → W4-02 → (W4-03, W4-04 코드 병행) → W4-03 수용 → W4-04 수용 → W4-05). W5-05는 W5-01~W5-04 뒤이고, 그 안은 (a) `demo_day.toml` → `web/e2e/**` → (b) `scripts/verify_release.sh` 순서다. 결정·편차는 `docs/modules/W4-05.md`, `docs/modules/W5-05a.md`((a)), `docs/modules/W5-05b.md`((b))에 적는다.

## 1. 범위

| 이 문서가 정하는 것 | 절 |
|---|---|
| `deploy/Dockerfile` 전문과 이미지 불변식 | 3 |
| `compose.yaml` 전문, 덮어쓰기 파일 둘, 자원 한도, healthcheck 다섯 필드, 로그 회전 | 4 |
| 환경 예시 파일 둘의 생성 규칙, 두 env 파일의 배치표, 사전 점검 | 5, 6 |
| 정적 검사기 `deploy/compose_check.py`와 스크립트 셋의 인터페이스 | 6 |
| 시연 프로필(`demo`) | 7 |
| 행사 당일 절차: 킷 빌드, LLM 제공자, 휴장일 개장 | 8 |
| VM 보안 점검표 | 9 |
| 운영 절차: 첫 배포, 명령 표, 백업 회전과 VM 밖 복사, 복원, 업그레이드·되돌리기, 로그 수집, 재부팅, 계좌 교체 | 10 |
| 릴리스 검증 `scripts/verify_release.sh`와 릴리스 절차 | 11, 12 |

| 정하지 않는 것 | 주인 |
|---|---|
| 프로세스 수명주기, 종료 순서·예산, 종료 코드의 의미, `app/healthcheck.py`, CLI 명령의 동작, 앱 수준 런북(정지 사유, `UNKNOWN` 주문) | `ops.md` 8~12절 |
| `migrate`·`backup`·`prune`·`restore_ledger`의 알고리즘, 백업 파일 이름·보관 수 | `storage.md` 4·8절 |
| `sim day`(`app/simday.py`), `SIM_PRESET`, 실행 디렉터리, `DayReport`, `scripts/check.sh`, `.dockerignore`·`.gitignore`·`pyproject.toml`·`uv.lock` | `testing.md` 3·7절 |
| 시나리오 스키마와 `demo_day.toml`의 내용 | `simulator.md` 4·16절 |
| `web/` 도구 설정, `npm run build`·`check`, `web/e2e/**`의 내부 | `frontend.md` 2·11.6절 |
| CSP·보안 헤더 값과 구현, 로그인, `/healthz`·`/readyz`·`/api/meta` | 아키텍처 13.3절, `api.md` 6·7절 |
| 킷 어댑터, `doctor --kit`의 판정, `KIT_*` 설정의 의미 | 아키텍처 6.6절, `broker.md` 9절 |
| 내보내기 묶음의 파일 구성 | `notify_reporting.md` |
| CI 워크플로 파일 | 부록 A에 소유자가 없다. 이 문서는 CI가 감쌀 명령 순서(12절)만 정한다 |
| 리버스 프록시·TLS, 메트릭 스택, 원격 로그 수집, 업그레이드 자동화 도구 | 아키텍처 18.3절(보류). 이 문서는 절차만 둔다 |

이 문서의 파일은 **원장에 직접 쓰지 않는다**. 원장을 바꾸는 것은 컨테이너 안에서 도는 `kiwoom-agent`의 명령뿐이고 그 트랜잭션 경계는 `storage.md`·`ops.md`의 것이다. 키움 와이어 이름(호스트, 경로, api-id)은 이 문서와 W4-05·W5-05의 어떤 파일에도 쓰지 않는다. 브로커 호스트가 필요한 자리는 "아키텍처 부록 B.1의 호스트"라고만 적는다.

## 2. 공통 규약

### 2.1 구속되는 DO / DO NOT (연구 색인 원문)

`docs/research/INDEX.md`의 Docker / Compose / uv 줄과 이 문서에 걸리는 다른 줄이다. 원문 그대로 지킨다.

| | 원문 |
|---|---|
| DO | `init: true`, exec-form command, `loop.add_signal_handler(SIGTERM, ...)` in every asyncio entrypoint |
| DO | Size `stop_grace_period` to the worst-case shutdown path; SIGKILL arrives at the deadline |
| DO | Fixed uid 10001, `/data` chowned in the image, named volume; first root-owned use makes it unwritable |
| DO | Mount the data volume read-write even for a reader and open with `file:...?mode=ro` |
| DO | Publish the dashboard as `127.0.0.1:PORT:8000`; a bare port binds 0.0.0.0 |
| DO | Python healthchecks; an in-process watchdog that exits non-zero, because Docker never restarts an unhealthy container |
| DO | `uv sync --locked`, `npm ci`; base images as build args; CA bundle only as the optional BuildKit secret |
| DO NOT | Wrap the entrypoint in `sh -c "a; b"`: Python never sees SIGTERM |
| DO NOT | Mount the SQLite volume `:ro`, use `immutable=1`, or put the DB on a shared or network filesystem |
| DO NOT | Treat exit code 143 from `uvicorn.run` as a crash, or audit from container logs (rotation drops lines) |
| DO NOT | Add `apt-get` steps or `# syntax=docker/dockerfile:1` in this sandbox; do not prune or restart the shared daemon |
| DO (pydantic-settings) | **Single-quote** any value containing `$` in `.env` (the scrypt hash). Librarian run: Compose `env_file` truncates the unquoted and the double-quoted form to `scrypt$32768$8$1`; `$$` breaks pydantic-settings; single quotes are literal in both |
| DO NOT (SQLite) | Use SQL features newer than 3.46 without testing in the image (section 4, C17) |
| DO NOT (SQLite) | Copy the DB with `cp`, close a backup target early (segfault), or rely on `journal_size_limit` |

파생 규칙(이 문서): 프록시 주소, CA 번들 경로, 대체 Node 이미지 이름처럼 **빌드 환경에만 속한 값은 저장소의 어떤 파일에도 적지 않는다**. 셸 환경 변수로만 준다(2.3절). 샌드박스에서의 값은 `docs/research/l8_docker.md` 2절에 있다.

### 2.2 이름

| 대상 | 값 | 근거 |
|---|---|---|
| compose 프로젝트 | `kiwoom-agent` (`compose.yaml`의 `name:`) | — |
| 시연 프로젝트 | `kiwoom-agent-demo` (`-p`로 준다, 7절) | 운영 스택과 수명을 분리 |
| 검증 프로젝트 | `kiwoom-agent-verify`(두 프로세스 스택), `kiwoom-agent-verify-demo`(시연) (`-p`로 준다, 11절) | 운영 볼륨·env 파일과 분리 |
| 볼륨 | `kiwoom-agent-data` → `/data`, `kiwoom-agent-state` → `/state` | 아키텍처 15.2절 |
| 검증 볼륨 | `kiwoom-agent-verify-data`, `kiwoom-agent-verify-state` | 4.4절 |
| 런타임 이미지 | `kiwoom-agent:${IMAGE_TAG:-local}` | 모든 서비스가 같은 이미지 |
| 테스트 이미지 | `kiwoom-agent-test:<같은 태그>` | `deploy/Dockerfile`의 `test` 단계 |
| 이미지 태그 | `<UTC 날짜 YYYYMMDD>-<git 짧은 SHA>`, 킷을 넣으면 뒤에 `-kit`, 작업 트리가 더러우면 SHA 뒤에 `-dirty`. 검증용은 `verify-<SHA>` | 6.4절 `build.sh` |
| 컨테이너 사용자 | `app`, uid·gid 10001, 홈 `/app`, 셸 `nologin` | 아키텍처 15.1절 |
| 컨테이너 경로 | `/app/.venv`, `/app/web/dist`, `/app/kit`, `/data`, `/state`, `/tmp`(tmpfs) | 아키텍처 15.1절, `API_WEB_DIST_DIR`·`KIT_PATH`의 코드 기본값 |

### 2.3 compose 보간 변수 (앱 설정이 아니다)

`compose.yaml`과 덮어쓰기 파일이 `${...}`로 읽는 이름이다. 셸 환경 또는 프로젝트 디렉터리의 `.env`에서 온다(Compose는 `.env`를 보간에도 읽는다. 그래서 trader의 `.env`에 함께 적어도 된다 — 아키텍처 15.2절). **이름 규칙: `core.settings.is_setting_like(name)`이 거짓이어야 한다**(검사 S15). 예를 들어 `APP_IMAGE`, `KIWOOM_AGENT_IMAGE` 같은 이름은 앱의 "모르는 변수" 검사에 걸리므로 쓸 수 없다 [검증].

| 변수 | 기본값 | 쓰는 곳 | 뜻 |
|---|---|---|---|
| `IMAGE_TAG` | `local` | 모든 서비스의 `image` | 실행할 이미지 태그. 운영에서는 `.env`에 적어 고정한다(10.6절) |
| `GIT_SHA` | `unknown` | `build.args` | 이미지의 `APP_GIT_SHA`가 된다(빌드할 때만 쓴다) |
| `WITH_KIT` | `0` | `build.args` | `1`이면 `kit/`를 이미지에 넣는다(8절) |
| `PYTHON_IMAGE` | `python:3.13-slim` | `build.args` | 파이썬 기반 이미지(미러·사전 pull 태그로 바꿀 때) |
| `NODE_IMAGE` | `node:22-slim` | `build.args` | Node 기반 이미지 |
| `HOST_PORT` | `8000` | `api.ports` | 호스트 루프백 포트 |
| `DEMO_SCENARIO` | `demo_day` | `demo.command` | 번들 시나리오 이름 |
| `DEMO_WALL_S` | `600` | `demo.command` | 가상 하루를 맞출 실제 초(`--wall`) |
| `DEMO_HOST_PORT` | `8001` | `demo.ports`, `demo`의 `API_ALLOWED_ORIGINS` | 시연 대시보드의 호스트 루프백 포트 |
| `EXTRA_CA_FILE` | (없음, 필수) | `deploy/compose.ca.yaml` | 빌드용 CA 번들 경로 |
| `VERIFY_ENV_DIR` | (없음, 필수) | `deploy/compose.verify.yaml` | 검증용 env 파일 디렉터리 |
| `VERIFY_HOST_PORT` | `18000` | `deploy/compose.verify.yaml` | 검증 스택의 api 포트 |

`DEMO_WALL_S`와 `DEMO_HOST_PORT`가 변수인 이유: 릴리스 검증(11절)이 짧은 하루와 겹치지 않는 포트를 써야 한다. 이름과 기본값은 아키텍처 15.2절과 같다.

### 2.4 스크립트 공통 규칙 (`deploy/*.sh`, `scripts/verify_release.sh`)

1. `#!/usr/bin/env bash`, `set -euo pipefail`, 저장소 루트로 이동한 뒤 실행한다. 호스트에 요구하는 것은 `bash`, `docker`(compose·buildx 플러그인), coreutils, 그리고 표에 따로 적은 것뿐이다. 호스트의 파이썬·`jq`에 기대지 않는다(JSON은 이미지 안의 파이썬으로 읽는다. 개발 기기에서는 `${CHECK_PYTHON:-.venv/bin/python}`).
2. **값을 출력하지 않는다.** env 파일의 내용, `docker compose config`의 출력(비밀이 풀려 나온다 [검증]), Compose의 보간 경고문(해시 조각이 섞인다 [검증])을 터미널·파일에 그대로 내보내지 않는다. 이름과 건수만 낸다. 임시 파일은 `mktemp`(0600)로 만들고 끝날 때 지운다.
3. 종료 코드: 0 = 통과, 1 = 검사 실패, 2 = 환경 문제(도구 없음, 데몬 접근 불가, 인자 오류).
4. 결과 줄: `ok|FAIL|WARN|skip <검사 id> <한 줄 설명>`. 마지막 줄은 요약(`<스크립트>: <n> ok, <n> FAIL, <n> WARN, <n> skip`).
5. **자기가 만든 것만 이름으로 지운다.** `docker system prune`, `docker volume prune`, `docker image prune`, `docker builder prune`을 부르지 않는다. `down -v`는 프로젝트 `kiwoom-agent-verify`에만 쓴다. 데몬을 재시작하지 않는다.
6. 실제 브로커·LLM·Telegram에 닿을 수 있는 설정으로 컨테이너를 띄우지 않는다(`scripts/verify_release.sh`는 검사 E13으로 강제한다).

## 3. 이미지 — `deploy/Dockerfile` (W4-05)

### 3.1 전문

아래 본문을 그대로 쓴다. 장난감 프로젝트(같은 `pyproject.toml` 골격, hatchling, 콘솔 스크립트 `kiwoom-agent`, 의존성 없는 `web/`)로 `runtime`·`test` 대상과 킷 경로를 빌드·실행해 확인했다 [검증]. 실제 패키지로의 빌드는 W4-05의 수용 검사다.

```dockerfile
# deploy/Dockerfile — 빌드 컨텍스트는 저장소 루트다(compose.yaml의 build.context: .).
# "# syntax=" 줄과 apt 단계를 두지 않는다(docs/design/deploy.md 2.1절). 기반 이미지는 빌드 인자다.
# 선택 비밀 extra_ca: TLS를 다시 종단하는 프록시 뒤에서만 준다. 없으면 각 단계의 if가 건너뛴다.

ARG PYTHON_IMAGE=python:3.13-slim
ARG NODE_IMAGE=node:22-slim
ARG WITH_KIT=0

# ---- kit-src: 스타터킷. 이름 있는 빌드 컨텍스트 "kit"(= ./kit)에서만 들어온다 ---------
# WITH_KIT=0이면 kit-1 단계는 해석되지 않으므로 컨텍스트 "kit"이 없어도 빌드된다.
FROM scratch AS kit-0
FROM scratch AS kit-1
COPY --from=kit . /
FROM kit-${WITH_KIT} AS kit-src

# ---- web-build: 대시보드 번들 ---------------------------------------------------------
FROM ${NODE_IMAGE} AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi; \
    npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build && test -s dist/index.html

# ---- py-build: 잠금 파일대로 /app/.venv 구성 -------------------------------------------
FROM ${PYTHON_IMAGE} AS py-build
ARG UV_VERSION=0.11.32
ARG WITH_KIT
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.13 \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
RUN --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore "uv==${UV_VERSION}"
# (a) 서드파티 의존성만: pyproject.toml·uv.lock이 바뀔 때까지 이 층을 재사용한다
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --locked --no-dev --no-install-project
# (b) 프로젝트 자체: 편집 불가 설치(패키지 데이터 포함). 런타임에는 /app/src가 없다
COPY README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --locked --no-dev --no-editable
# (c) 킷: 비밀 파일 거부, 군더더기 제거, 킷 의존성은 우리 잠금을 제약으로 두고 설치
COPY --from=kit-src / /app/kit/
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    --mount=type=secret,id=extra_ca \
    set -eu; \
    if [ "${WITH_KIT}" = "1" ]; then \
      if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
      if find /app/kit -name '.env*' ! -name '*.example' ! -name '*.sample' ! -name '*.template' | grep -q .; then \
        echo "kit: .env 파일이 들어 있다. 키는 저장소 루트의 .env로 옮기고 kit/ 에서는 지운다" >&2; exit 1; fi; \
      find /app/kit -name '*.py' | grep -q . || { echo "kit: WITH_KIT=1인데 파이썬 파일이 없다" >&2; exit 1; }; \
      rm -rf /app/kit/.git /app/kit/.venv /app/kit/venv /app/kit/node_modules; \
      find /app/kit -name '__pycache__' -type d -prune -exec rm -rf {} +; \
      if [ -f /app/kit/requirements.txt ]; then \
        uv export --locked --no-dev --no-emit-project --no-hashes --format requirements.txt -o /tmp/constraints.txt; \
        uv pip install --python /app/.venv/bin/python --constraints /tmp/constraints.txt --requirements /app/kit/requirements.txt; \
      fi; \
      uv pip freeze --python /app/.venv/bin/python > /app/kit/.resolved.txt; \
    fi; \
    chmod -R a+rX /app/kit

# ---- runtime ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ARG APP_UID=10001
ARG APP_GID=10001
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH=/app/.venv/bin:$PATH \
    APP_DOTENV=false \
    DATA_DIR=/data \
    STATE_DIR=/state
RUN groupadd --gid "${APP_GID}" app \
 && useradd --uid "${APP_UID}" --gid "${APP_GID}" --no-create-home --home-dir /app --shell /usr/sbin/nologin app \
 && mkdir -p /app /data /state \
 && chown "${APP_UID}:${APP_GID}" /data /state \
 && chmod 0750 /data \
 && chmod 0700 /state
WORKDIR /app
COPY --from=py-build /app/.venv /app/.venv
COPY --from=py-build /app/kit /app/kit
COPY --from=web-build /web/dist /app/web/dist
# 빌드마다 바뀌는 값은 마지막에 둔다(위 층을 태그 사이에 공유한다)
ARG GIT_SHA=unknown
ENV APP_GIT_SHA=${GIT_SHA}
USER ${APP_UID}:${APP_GID}
EXPOSE 8000
STOPSIGNAL SIGTERM
ENTRYPOINT ["kiwoom-agent"]
CMD ["--help"]

# ---- test: 이미지 안의 저장소 테스트(런타임과 같은 파이썬·SQLite) -------------------------
FROM py-build AS test
ARG APP_UID=10001
ARG APP_GID=10001
ENV PATH=/app/.venv/bin:$PATH \
    CHECK_PYTHON=python \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_DOTENV=false
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --locked --extra dev --no-editable \
 && groupadd --gid "${APP_GID}" app \
 && useradd --uid "${APP_UID}" --gid "${APP_GID}" --no-create-home --home-dir /app --shell /usr/sbin/nologin app \
 && chown "${APP_UID}:${APP_GID}" /app
COPY --chown=${APP_UID}:${APP_GID} . /app/
# web 영역은 node가 없는 이미지에서 건너뛰게 한다. .env.example은 .dockerignore가 빼므로 카탈로그에서 다시 만든다
RUN rm -f /app/web/package.json \
 && python -c "from pathlib import Path; from kiwoom_agent.core.settings import render_env_example; Path('/app/.env.example').write_text(render_env_example(), encoding='utf-8')" \
 && chown "${APP_UID}:${APP_GID}" /app/.env.example
USER ${APP_UID}:${APP_GID}
ENTRYPOINT ["scripts/check.sh"]
CMD ["all"]
```

### 3.2 단계별 규칙

| 단계 | 기반 | 하는 일 | 바꾸면 안 되는 것 |
|---|---|---|---|
| `kit-0`, `kit-1`, `kit-src` | `scratch` | `WITH_KIT`에 따라 빈 단계 또는 이름 있는 컨텍스트 `kit`의 복사본을 고른다 | 루트 컨텍스트의 `COPY kit/`로 바꾸지 않는다. `.dockerignore`가 `kit/*`를 빼므로 `.gitkeep`만 들어온다 [검증]. 이름 있는 컨텍스트는 루트의 `.dockerignore`를 타지 않는다 [검증] |
| `web-build` | `${NODE_IMAGE}` | `npm ci` → `npm run build`(= `tsc -b && vite build`, `frontend.md` 2절) → `dist/index.html` 존재 확인 | `npm install`·`--omit=dev` 금지(빌드에 devDependencies가 필요하다). `web/tools/openapi-gen`은 설치하지 않는다 |
| `py-build` | `${PYTHON_IMAGE}` | uv를 pip으로 설치 → 의존성 층 → 프로젝트 비편집 설치 → 킷 처리 | `uv sync`에는 항상 `--locked`. `--frozen` 금지. 의존성 층 앞에는 `pyproject.toml`·`uv.lock`만 복사한다(`README.md`는 프로젝트 층에서. `pyproject.toml`의 `readme`가 가리킨다) |
| `runtime` | `${PYTHON_IMAGE}` | 사용자·디렉터리 생성, `.venv`·킷·웹 번들 복사, 마지막에 `APP_GIT_SHA` | `HEALTHCHECK`·`VOLUME` 줄 금지(healthcheck는 compose가 다섯 필드를 전부 준다. `VOLUME`은 익명 볼륨을 만든다). `ENV`에 프록시·CA 변수 금지 |
| `test` | `py-build` | `dev` 추가 의존성(`[project.optional-dependencies].dev` — 그룹이 아니라 **extra**다) 설치, 저장소 전체 복사, uid 10001로 `scripts/check.sh` | `web-build`에 의존하지 않는다(Node 이미지 없이 빌드된다 [검증]) |

`test` 단계의 두 손질: ① `rm -f /app/web/package.json` — 이 이미지에는 node가 없고 `scripts/check.sh`는 그 파일이 없으면 `web` 영역을 `skip`한다(`testing.md` 3.5절). `web/openapi.json`과 `web/src/api/fixtures/`는 남아서 계약 테스트가 읽는다. ② `.env.example` 재생성 — `.dockerignore`의 `.env*`가 이 파일도 빼는데 `tests/unit/core/test_settings.py`가 그것을 카탈로그와 대조한다(이미지 안에서는 자명해진다. 실제 drift 검사는 체크아웃에서 도는 `scripts/check.sh`의 몫이다).

`test` 이미지에서 `import kiwoom_agent`는 `site-packages`의 설치본(런타임과 같은 것)이고 `ruff`·`mypy`·가드의 소스 스캔은 `/app/src`를 본다. 같은 컨텍스트에서 왔으므로 내용이 같다.

### 3.3 이미지 불변식

`scripts/verify_release.sh`의 `image` 단계(11.3절 IM01~IM06)가 검사한다.

| # | 불변식 | 관측값 [검증: 장난감 프로젝트] |
|---|---|---|
| I1 | `Config.User == "10001:10001"`, `Entrypoint == ["kiwoom-agent"]`, `Cmd == ["--help"]`, `StopSignal == "SIGTERM"`, `Healthcheck` 없음 | 그대로 |
| I2 | `Config.Env`에 `APP_DOTENV=false`, `DATA_DIR=/data`, `STATE_DIR=/state`, `PYTHONUNBUFFERED=1`, `PYTHONDONTWRITEBYTECODE=1`, `APP_GIT_SHA=<빌드 인자>`. 프록시·CA·`UV_*` 이름 없음 | 그대로 |
| I3 | `/data`는 `10001:10001 0750`, `/state`는 `10001:10001 0700`. 빈 이름 볼륨을 처음 붙이면 이 소유·권한을 물려받는다 | `/data 10001 0750`, `/state 10001 0700`(볼륨 첫 마운트 뒤에도 같음) |
| I4 | `/app`, `/app/.venv`, `/app/kit`, `/app/web/dist`는 root 소유이고 uid 10001이 쓸 수 없다. `/app/src`·`/run/secrets`·`uv`·`node`는 없다 | 그대로 |
| I5 | `sqlite3.sqlite_version_info >= (3, 46, 1)` | 3.46.1 |
| I6 | 패키지 데이터가 설치본에 있다: `importlib.resources.files("kiwoom_agent.sim") / "scenarios" / "normal_day.toml"`, `files("kiwoom_agent.storage")` 아래의 `migrations/0001_initial.sql`과 `seeds/*.json`(`simulator.md` 가정 A-09, `storage.md` 가정 T-6). hatchling은 `packages = ["src/kiwoom_agent"]` 아래의 비파이썬 파일을 기본으로 싣는다 | `scenarios/normal_day.toml` 있음 |
| I7 | `--read-only --cap-drop ALL --security-opt no-new-privileges:true`에서 `kiwoom-agent --help`가 0으로 끝난다 | 그대로 |
| I8 | `docker history --no-trunc`에 빌드 비밀의 경로나 프록시 주소가 없다 | 0건 |

읽기 전용 루트에서 쓸 수 있는 곳은 `/data`, `/state`, `/tmp`뿐이다. 앱과 킷은 그 밖에 파일을 만들지 않아야 한다(`HOME`은 `/app`이고 쓸 수 없다) [가정 O-2].

### 3.4 빌드

정식 경로는 `deploy/build.sh`다(실제 명령은 6.4절의 4·5번). 규칙:

1. `docker buildx build`를 직접 부를 때는 **항상** `--build-context kit=./kit`을 준다. 이것 없이 `WITH_KIT=1`이면 BuildKit이 `kit`을 레지스트리 이미지 이름으로 풀려고 한다 [미검증: 외부 레지스트리에 닿으므로 돌리지 않았다]. `docker compose build`는 `additional_contexts`가 늘 주므로 안전하다 [검증].
2. `--pull`, `--no-cache`를 기본으로 쓰지 않는다(Docker Hub의 받기 제한에 걸리면 빌드가 막힌다). 기반 이미지의 보안 갱신은 릴리스 전에 운영자가 `docker pull python:3.13-slim`으로 따로 받는다. Node 이미지를 받을 수 없으면 미리 받아 둔 태그를 `NODE_IMAGE`로 준다.
3. TLS를 다시 종단하는 프록시 뒤에서는 `EXTRA_CA_FILE=<PEM 번들>`만 준다(`deploy/compose.ca.yaml`. 직접 빌드에는 `--secret id=extra_ca,src=<PEM 번들>`). 프록시 변수와 `--network host`는 PyPI·npm에는 필요 없다(`docs/research/l8_docker.md` 1·2절).

### 3.5 `test` 이미지 쓰는 법

| 명령 | 용도 |
|---|---|
| `docker run --rm --network none kiwoom-agent-test:<태그> lint types unit` | W4-05의 수용 A2. `contract`는 넣지 않는다: `tests/contract/`는 W5-01이 만들고, 그 전에는 돌릴 것이 없어 종료 코드 2다(`testing.md` 3.5절) |
| `docker run --rm --network none kiwoom-agent-test:<태그> lint types unit contract` | W5-01 뒤의 릴리스 검사 TS01(`testing.md` 가정 D-1, 5분 이하). `unit`·`contract`에 저장소 테스트가 들어 있다 — 연구 색인 C17(저장소 테스트를 런타임 이미지의 SQLite로도 돌린다) |
| `docker run --rm --network none kiwoom-agent-test:<태그>` | 기본 인자 `all`(아키텍처 15.1절). `web`은 건너뛴다 |

`--network none`으로 돌린다(테스트는 루프백만 쓴다). `--read-only`는 주지 않는다(pytest·ruff 캐시가 `/app`에 쓴다).

## 4. `compose.yaml` (W4-05)

### 4.1 전문

`docker compose config -q`와 `--format json` 출력으로 확인했다 [검증].

```yaml
# compose.yaml — 키움 자동투자 에이전트 (단일 VM). 설계: docs/design/deploy.md 4절, 아키텍처 15절.
# 규칙: (1) 서비스 명령은 exec 형식 배열이다. 셸로 감싸지 않는다. (2) 호스트 포트는 127.0.0.1에만 묶는다.
#       (3) 비밀은 env 파일에만 있다(.env = trader·cli-broker, .env.api = api·migrate·cli). 이 파일에 비밀을 적지 않는다
#           (demo의 시연용 자격은 비밀이 아니다). (4) 보간 변수 이름은 앱 설정 접두사를 쓰지 않는다.
name: kiwoom-agent

x-logging: &logging
  driver: json-file
  options:
    max-size: 10m
    max-file: "5"

x-app: &app
  image: kiwoom-agent:${IMAGE_TAG:-local}
  pull_policy: never
  init: true
  restart: unless-stopped
  read_only: true
  tmpfs:
    - /tmp:size=67108864,mode=1777
  cap_drop:
    - ALL
  security_opt:
    - no-new-privileges:true
  logging: *logging

x-oneshot: &oneshot
  mem_limit: 512m
  cpus: 1.0
  pids_limit: 128
  oom_score_adj: 300

services:
  migrate:
    <<: [*app, *oneshot]
    restart: "no"
    build:
      context: .
      dockerfile: deploy/Dockerfile
      target: runtime
      additional_contexts:
        kit: ./kit
      args:
        PYTHON_IMAGE: ${PYTHON_IMAGE:-python:3.13-slim}
        NODE_IMAGE: ${NODE_IMAGE:-node:22-slim}
        WITH_KIT: ${WITH_KIT:-0}
        GIT_SHA: ${GIT_SHA:-unknown}
    command: ["migrate"]
    env_file:
      - path: .env.api
        required: false
    environment:
      APP_DOTENV: "false"
      DATA_DIR: /data
      LANGSMITH_TRACING_V2: "false"
    volumes:
      - data:/data

  trader:
    <<: *app
    command: ["trader"]
    depends_on:
      migrate:
        condition: service_completed_successfully
    env_file:
      - path: .env
        required: false
    environment:
      APP_DOTENV: "false"
      DATA_DIR: /data
      LANGSMITH_TRACING_V2: "false"
      STATE_DIR: /state
      STOP_GRACE_PERIOD_S: "45"
    volumes:
      - data:/data
      - state:/state
    stop_grace_period: 45s
    healthcheck:
      test: ["CMD", "python", "-m", "kiwoom_agent.app.healthcheck", "trader"]
      interval: 15s
      timeout: 5s
      retries: 3
      start_period: 240s
      start_interval: 5s
    mem_limit: 1536m
    cpus: 1.5
    pids_limit: 256

  api:
    <<: *app
    command: ["api"]
    depends_on:
      migrate:
        condition: service_completed_successfully
    env_file:
      - path: .env.api
        required: false
    environment:
      APP_DOTENV: "false"
      DATA_DIR: /data
      LANGSMITH_TRACING_V2: "false"
      API_HOST: 0.0.0.0
      API_PORT: "8000"
    volumes:
      - data:/data
    ports:
      - "127.0.0.1:${HOST_PORT:-8000}:8000"
    stop_grace_period: 15s
    healthcheck:
      test: ["CMD", "python", "-m", "kiwoom_agent.app.healthcheck", "api"]
      interval: 15s
      timeout: 5s
      retries: 3
      start_period: 30s
      start_interval: 2s
    mem_limit: 512m
    cpus: 0.75
    pids_limit: 128
    oom_score_adj: 200

  cli:
    <<: [*app, *oneshot]
    restart: "no"
    profiles: ["tools"]
    command: ["--help"]
    env_file:
      - path: .env.api
        required: false
    environment:
      APP_DOTENV: "false"
      DATA_DIR: /data
      LANGSMITH_TRACING_V2: "false"
    volumes:
      - data:/data

  cli-broker:
    <<: [*app, *oneshot]
    restart: "no"
    profiles: ["tools"]
    command: ["--help"]
    env_file:
      - path: .env
        required: false
    environment:
      APP_DOTENV: "false"
      DATA_DIR: /data
      LANGSMITH_TRACING_V2: "false"
      STATE_DIR: /state
    volumes:
      - data:/data
      - state:/state

  demo:
    <<: *app
    profiles: ["demo"]
    restart: "no"
    command: ["sim", "day", "--scenario", "${DEMO_SCENARIO:-demo_day}", "--wall", "${DEMO_WALL_S:-600}", "--serve", "--hold", "--port", "8001"]
    environment:
      APP_DOTENV: "false"
      DATA_DIR: /data
      LANGSMITH_TRACING_V2: "false"
      STATE_DIR: /tmp/state
      KIWOOM_ENV: sim
      TRADING_MODE: live
      LLM_MODE: rules
      API_HOST: 0.0.0.0
      API_ALLOWED_ORIGINS: http://127.0.0.1:${DEMO_HOST_PORT:-8001},http://localhost:${DEMO_HOST_PORT:-8001}
      CONTROL_HEARTBEAT_STALE_S: "90"
      DASHBOARD_ADMIN_USERNAME: demo
      DASHBOARD_PASSWORD_HASH: scrypt$$32768$$8$$1$$a2l3b29tLWRlbW8tc2FsdA$$kB8H5MFPbxagjyfX-W5k0pIG38BByQflUKtn4wRvGCw
      DASHBOARD_SESSION_SECRET: demo-profile-only-session-secret-0000000001
    tmpfs:
      - /tmp:size=67108864,mode=1777
      - /data:uid=10001,gid=10001,mode=0700,size=536870912
    ports:
      - "127.0.0.1:${DEMO_HOST_PORT:-8001}:8001"
    stop_grace_period: 60s
    healthcheck:
      test:
        - CMD-SHELL
        - >-
          d="$$(ls -d /data/sim-live/run-* 2>/dev/null | head -n 1)"
          && [ -n "$$d" ]
          && DATA_DIR="$$d" exec python -m kiwoom_agent.app.healthcheck api
      interval: 15s
      timeout: 5s
      retries: 3
      start_period: 60s
      start_interval: 2s
    mem_limit: 1024m
    cpus: 1.0
    pids_limit: 256
    oom_score_adj: 500

volumes:
  data:
    name: kiwoom-agent-data
  state:
    name: kiwoom-agent-state
```

### 4.2 아키텍처 15.2절에 더해 확정한 값

| 항목 | 값 | 이유 |
|---|---|---|
| `env_file`의 `required: false` (전 서비스) | 파일이 없어도 Compose가 멈추지 않는다 | 기본값(`required: true`)에서는 `demo` 하나만 올려도 `.env`가 없으면 Compose가 실패한다 [검증]. 완료의 정의 (5)는 "자격 증명 없이 `demo`가 healthy"다. 파일 누락은 `deploy/preflight.sh`(P01)와 프로세스의 닫힌 실패(종료 코드 78)가 잡는다 |
| `environment`의 고정값 | 모든 서비스 `APP_DOTENV=false`, `DATA_DIR=/data`, `LANGSMITH_TRACING_V2=false` · trader와 `cli-broker`에 `STATE_DIR=/state` · trader에 `STOP_GRACE_PERIOD_S=45` · api에 `API_HOST=0.0.0.0`, `API_PORT=8000` | Compose의 우선순위는 `environment` > `env_file` > 이미지 `ENV`다. 환경 예시를 그대로 복사한 env 파일에는 코드 기본값(`DATA_DIR=./data`, `APP_DOTENV=true`, `STATE_DIR=./state`)이 살아 있어서, 고정하지 않으면 이미지의 값을 덮는다 [검증]. `LANGSMITH_TRACING_V2`는 우리 설정이 아니다: LangGraph에 딸려 오는 `langsmith`는 환경 변수만 보고 켜져 그래프의 입출력(보유와 판단)을 밖으로 보내는데, 우리 설정 검사는 우리 접두사만 보므로 알려 주지 않는다. 이 값이 있으면 `LANGSMITH_TRACING`, `LANGCHAIN_TRACING_V2`, `LANGCHAIN_TRACING`이 `true`여도 꺼진다 [검증: 설치본] |
| `STOP_GRACE_PERIOD_S=45` ↔ `stop_grace_period: 45s` | 같은 파일의 두 줄이 같은 값이어야 한다(검사 S07) | core의 교차 검사 `STOP_GRACE_PERIOD_S ≥ SHUTDOWN_BUDGET_S + 10`이 Compose의 실제 유예와 같은 숫자를 보게 한다. 운영자가 `.env`에서 `SHUTDOWN_BUDGET_S`를 36 이상으로 올리면 시작이 78로 거부된다(유예를 함께 올려야 한다) |
| `pull_policy: never` | 레지스트리에 이미지 이름을 묻지 않는다 | 이미지는 VM에서 빌드한다. 이미지가 없고 `build:`가 있으면 `up`이 빌드한다 [검증] |
| `restart: "no"`를 일회성 서비스마다 명시 | `migrate`, `cli`, `cli-broker`, `demo` | YAML 병합 `<<: [*app, *oneshot]`은 **앞의 앵커가 이긴다**. `restart`를 `x-oneshot`에 두면 `unless-stopped`가 남는다 [검증]. 그래서 서비스에 직접 적는다(검사 S03) |
| healthcheck 다섯 필드 | trader `15s / 5s / 3 / 240s / 5s`, api `15s / 5s / 3 / 30s / 2s`, demo `15s / 5s / 3 / 60s / 2s` (`interval / timeout / retries / start_period / start_interval`) | Compose는 적지 않은 필드를 이미지나 기본값에서 물려받는다. 전부 적는다(검사 S08). `start_period` 240초는 `SYSTEM_STARTUP_TIMEOUT_S`(180) + 여유, 아키텍처 15.2절의 고정값이다 |
| `cli`, `cli-broker`의 기본 명령 | `["--help"]` | `docker compose --profile tools up`을 실수로 쳐도 탐침이 돌지 않는다. 실제 명령은 `run --rm <서비스> <인자>`로 준다(10.2절) |
| `tmpfs`의 크기 | `/tmp` 64 MiB, `demo`의 `/data` 512 MiB(`uid=10001,gid=10001,mode=0700`) | tmpfs는 컨테이너 메모리로 계산된다. 기본 tmpfs는 `root:root 1777`이라 uid 옵션 없이는 `/data`의 권한이 이미지와 달라진다 [검증] |
| `oom_score_adj` | trader 0(기본, 적지 않는다), api 200, 일회성 300, demo 500 | 메모리가 모자라면 커널이 trader를 가장 나중에 고른다. **음수는 쓰지 않는다**: 권한이 제한된 호스트에서는 컨테이너 생성이 실패한다 [검증: 이 샌드박스에서 `-500`이 `Permission denied`] |
| 네트워크 | 기본 브리지 하나(`<프로젝트>_default`) | 프로세스 사이의 통신은 원장 파일뿐이다. 서로의 포트를 쓰지 않는다 |

`demo` 서비스의 값은 7절에서 설명한다.

### 4.3 자원 한도 (2 vCPU, 4 GB VM)

| 서비스 | `mem_limit` | `cpus` | `pids_limit` | 근거 |
|---|---|---|---|---|
| `trader` | 1536m | 1.5 | 256 | 파이썬 프로세스 하나 + SQLite 작업 스레드. 한도에 닿으면 OOM kill(137) → 재시작 정책 → F45 |
| `api` | 512m | 0.75 | 128 | 읽기 연결과 SSE 큐. 로그인의 scrypt(n=2^15, r=8)는 한 번에 약 32 MiB를 쓴다 |
| `migrate`, `cli`, `cli-broker` | 512m | 1.0 | 128 | 백업·복원은 `sqlite3` 백업 API라 메모리를 거의 쓰지 않는다 |
| `demo` | 1024m | 1.0 | 256 | trader + api + 시뮬레이터가 한 프로세스, tmpfs 원장 포함 |

합계: 상시 2,048 MiB, 시연을 함께 띄우면 3,072 MiB. 나머지(약 0.9 GiB)는 OS·데몬·페이지 캐시 몫이다(검사 S12: `trader + api + demo ≤ 3072 MiB`). `cpus`의 합이 2를 넘는 것은 의도다(상한이지 예약이 아니다). 한도 값이 실제로 강제되는지는 부하로 시험하지 않았다 [미검증: 설정이 컨테이너에 반영되는 것(`HostConfig.Memory`·`NanoCpus`·`PidsLimit`)까지만 확인].

디스크 예산(20 GB): OS 약 5 GB, 이미지 3개 태그 + 빌드 캐시 약 3 GB, 컨테이너 로그 최대 100 MB(`10m × 5` × 상시 2개), 나머지가 볼륨이다. 볼륨에는 원장 1벌 + 일일 백업 `BACKUP_KEEP_DAILY`(14)벌 + 안전 사본 최대 10벌이 있으므로 **원장 크기의 약 25배**를 잡는다. `SYSTEM_MIN_FREE_DISK_MB`(500) 아래로 내려가면 진입이 막힌다(F50). 점검은 9절 V01.

### 4.4 덮어쓰기 파일

`deploy/compose.ca.yaml` — 빌드에만 겹친다.

```yaml
# TLS를 다시 종단하는 프록시 뒤에서 빌드할 때만 겹친다(사내망·샌드박스). 실행에는 쓰지 않는다.
#   EXTRA_CA_FILE=/path/to/bundle.pem docker compose -f compose.yaml -f deploy/compose.ca.yaml build
services:
  migrate:
    build:
      secrets:
        - extra_ca
secrets:
  extra_ca:
    file: ${EXTRA_CA_FILE:?set EXTRA_CA_FILE to a PEM bundle}
```

`deploy/compose.verify.yaml` — `scripts/verify_release.sh`, `deploy/check.sh`(C08·C09), 손으로 하는 검증(15절 A5, 8절 주의 5)이 쓴다. `!override`는 목록을 합치지 않고 **갈아 끼운다**: 운영 `.env`에 실제 키가 있어도 검증 컨테이너에 들어가지 않고, 볼륨 이름과 포트도 따로다 [검증]. `VERIFY_ENV_DIR`가 없으면 Compose가 바로 실패한다 [검증].

```yaml
# 검증 전용(scripts/verify_release.sh와 손으로 하는 확인). 운영 볼륨·env 파일·포트를 건드리지 않게 전부 바꿔 끼운다.
#   docker compose -p kiwoom-agent-verify -f compose.yaml -f deploy/compose.verify.yaml ...
services:
  migrate:
    env_file: !override
      - path: ${VERIFY_ENV_DIR:?set VERIFY_ENV_DIR}/api.env
        required: true
  trader:
    env_file: !override
      - path: ${VERIFY_ENV_DIR:?set VERIFY_ENV_DIR}/trader.env
        required: true
  api:
    env_file: !override
      - path: ${VERIFY_ENV_DIR:?set VERIFY_ENV_DIR}/api.env
        required: true
    ports: !override
      - "127.0.0.1:${VERIFY_HOST_PORT:-18000}:8000"
  cli:
    env_file: !override
      - path: ${VERIFY_ENV_DIR:?set VERIFY_ENV_DIR}/api.env
        required: true
  cli-broker:
    env_file: !override
      - path: ${VERIFY_ENV_DIR:?set VERIFY_ENV_DIR}/trader.env
        required: true
volumes:
  data:
    name: kiwoom-agent-verify-data
  state:
    name: kiwoom-agent-verify-state
```

### 4.5 설계가 기대는 Compose·Docker 동작

전부 이 설계 중에 재현했다 [검증]. 구현자는 다시 확인할 필요가 없고, 어긋나면 `docs/modules/W4-05.md`에 적는다.

| # | 동작 | 설계에서의 쓰임 |
|---|---|---|
| B1 | `docker compose up -d`는 끝난 일회성 서비스 `migrate`를 **매번 다시 실행**한다 | 스키마가 그대로면 `migrate`는 멱등이다. **trader가 돌고 있으면** `migrate`가 락을 못 쥐어 75로 끝나고 `up`은 `service "migrate" didn't complete successfully: exit 75`로 실패한다. 구성이 그대로인 컨테이너는 계속 돌지만 **구성이 바뀐 api는 다시 만들어진 채 시작되지 않는다(`Created`)**. 그래서 trader를 멈추지 않는 변경은 B14의 명령으로 한다(10.3절) |
| B2 | 이미지나 구성이 바뀐 서비스는 `up`의 생성 단계에서 먼저 멈추고(유예 시간 적용) 다시 만들어진 뒤, 시작 단계에서 `migrate` → trader·api 순으로 뜬다 | `docker compose build && docker compose up -d`(아키텍처 15.4절)가 trader 실행 중에도 성립한다. 그래도 10.6절은 먼저 멈추는 순서를 쓴다(결정적이다) |
| B3 | `up -d --wait`는 0으로 끝난 일회성 의존을 실패로 보지 않고, healthcheck가 있는 서비스가 healthy가 될 때까지 기다린다 | 10·11절의 모든 기동 |
| B4 | `environment` 값의 `$$`는 컨테이너에 `$` 하나로 간다. `docker compose config`의 출력에는 `$$`로 다시 나온다 | `demo`의 해시 리터럴, 검사기의 `unescape` |
| B5 | `env_file`의 작은따옴표 값은 글자 그대로다. 따옴표가 없거나 큰따옴표면 `$32768` 등이 변수로 풀려 해시가 `scrypt$32768$8$1`에서 잘리고 stderr에 `variable is not set` 경고가 난다 | 5.3절, 검사 E06 |
| B6 | `docker compose config`(와 `--format json`)는 env 파일의 값을 **그대로 출력한다**. `--no-env-resolution`을 주면 `env_file` 목록만 남고 값은 합쳐지지 않는다 | 구조 검사는 `--no-env-resolution`, 환경 검사는 파이프로만(2.4절 2번) |
| B7 | 서비스 이름을 지정한 `up`(예: `up -d demo`)은 그 서비스와 의존만 만든다. 다른 프로젝트 이름(`-p`)으로 올리면 볼륨도 만들지 않는다 | 7절의 시연 프로젝트 분리 |
| B8 | `docker compose cp`는 이름 볼륨의 파일을 꺼낼 수 있지만 **tmpfs의 파일은 못 꺼낸다**(`Could not find the file`) | 백업 복사는 `cp`, 시연의 내보내기는 `exec … tar`(7.4절) |
| B9 | Compose 밖에서(`docker run -v 이름:/data`) 먼저 만든 볼륨은 `down -v`가 지우지 않는다 | 검증 스크립트는 볼륨을 이름으로도 지운다(11.1절의 정리) |
| B10 | `--read-only` 컨테이너에 파일 하나를 `:ro`로 붙이고 표준 입력을 파이프로 줄 수 있다(붙이는 파일은 uid 10001이 읽을 수 있어야 한다) | `preflight.sh`가 이미지 안의 파이썬으로 검사기를 돌리는 방법(6.4절) |
| B11 | `docker compose config`의 JSON에서 기간은 Go 형식 문자열이다(`45s`, `1m0s`, `4m0s`). `mem_limit`은 바이트 문자열, `required: true`인 `env_file` 항목에는 `required` 키가 없다, 값 0인 `oom_score_adj`는 빠진다 | 검사기의 파싱(6.2절) |
| B12 | `docker compose run --rm`은 서비스의 `restart` 정책을 적용하지 않고 프로세스의 종료 코드를 그대로 돌려준다 | 10절의 도구 명령, 릴리스 검증 SK05(두 번째 trader의 75) |
| B13 | `required: true`인 env 파일이 없으면 `config -q`도 실패한다. `--no-env-resolution`을 주면 파일이 없어도 된다 | `deploy/check.sh` C08·C09의 순서 |
| B14 | `docker compose up -d --wait --no-deps api`는 `migrate`를 돌리지 않고 api만 다시 만들어 띄운다(직전 `migrate`가 75로 끝났어도, api가 `Created`·`Exited`여도). `docker compose restart api`도 된다. `docker compose start api`는 의존을 다시 돌려 75로 실패한다 | trader가 도는 동안의 api 단독 변경·기동(10.3절) |

### 4.6 healthcheck의 뜻과 한계

판정은 `ops.md` 8.4절의 `python -m kiwoom_agent.app.healthcheck <trader|api>`가 하고 이 문서는 부르는 주기만 정한다 [가정 O-1]. healthcheck는 `up --wait`의 완료 조건과 `docker compose ps`의 표시일 뿐 복구 수단이 아니다(아키텍처 15.2절: 복구는 워치독의 종료 코드 70 + 재시작 정책). 멈춘 프로세스가 `unhealthy`로 보이기까지는 최대 약 65초(stale 20초 + 15초 × 3회)이고 그 전에 워치독(`SYSTEM_WATCHDOG_LOOP_STALL_S` = 30초)이 프로세스를 끝낸다. trader는 시작 단계에서도 heartbeat를 쓰므로(`STARTING`도 건강) 보통 수 초 안에 healthy가 된다.

## 5. 환경 파일 (W4-05)

### 5.1 두 파일의 배치표

아키텍처 15.3절의 분리를 이름 단위로 옮긴 것이다. "비밀"은 `setting_catalogue()`에서 `secret`이 참인 설정이고 별칭도 같은 취급을 받는다(검사 E05).

| 파일 | 읽는 서비스 | 들어가는 것 | 들어가면 안 되는 것 |
|---|---|---|---|
| `.env` | `trader`, `cli-broker` (+ Compose 보간) | ★ 공통 설정, trader 설정, 비밀 `KIWOOM_MOCK_APP_KEY`·`KIWOOM_MOCK_APP_SECRET`(또는 `KIWOOM_PROD_*`), `KIWOOM_ACCOUNT_NO`, `LLM_API_KEY`, `TELEGRAM_BOT_TOKEN`, 그리고 2.3절의 보간 변수(`IMAGE_TAG` 등) | `DASHBOARD_PASSWORD_HASH`, `DASHBOARD_SESSION_SECRET` |
| `.env.api` | `api`, `migrate`, `cli` | ★ 공통 설정(`.env`와 **같은 값**), api 설정, 비밀 `DASHBOARD_PASSWORD_HASH`(작은따옴표), `DASHBOARD_SESSION_SECRET`(32자 이상) | 키 쌍, 계좌번호, LLM 키, Telegram 토큰과 그 별칭(`APP_KEY`, `APP_SECRET`, `APP_KEY_MOCK`, `APP_SECRET_MOCK`, `ANTHROPIC_API_KEY`) |

★ 공통 설정 = `CommonSettings.model_fields`의 15개(예시 파일의 "공통" 구역: `KIWOOM_ENV`, `TRADING_MODE`, `DATA_DIR`, `APP_*`, `LOG_*`, `CONTROL_*`, `SQLITE_*`). 운영자가 실제로 두 파일에 적는 것은 보통 `KIWOOM_ENV`, `TRADING_MODE`, `LOG_LEVEL` 셋이다. 두 파일의 값이 다르면 trader와 api가 다른 프로필의 원장을 보게 되므로 검사 E04가 막는다.

### 5.2 예시 파일의 생성

`deploy/env.example`과 `deploy/env.api.example`은 손으로 쓰지 않는다. `python deploy/compose_check.py examples --write`가 만들고 `examples`(인자 없음)가 대조한다(검사 X01~X03).

1. `t = render_env_example(TraderSettings)`, `a = render_env_example(ApiSettings)` (core. 각각 약 1,200줄·160줄, 활성 줄은 `NAME=<코드 기본값>`).
2. 두 텍스트에서 `^(NAME)=(.*)$`에 맞고 `NAME`이 `CONTAINER_OWNED`에 있는 줄을 `# NAME=<값>  # 컨테이너가 정한다(compose.yaml·이미지) — 적지 않는다`로 바꾼다. 그 밖의 줄은 한 글자도 바꾸지 않는다.
3. UTF-8, 줄 끝 `\n`, 파일 끝 개행 하나.

```python
CONTAINER_OWNED: Final[tuple[str, ...]] = (
    "APP_DOTENV", "DATA_DIR", "STATE_DIR", "APP_GIT_SHA", "STOP_GRACE_PERIOD_S",
    "API_HOST", "API_PORT", "API_WEB_DIST_DIR", "KIT_PATH",
)
```

| 이름 | 누가 정하나 | env 파일에 적으면 |
|---|---|---|
| `APP_DOTENV`, `DATA_DIR`, `STATE_DIR`, `STOP_GRACE_PERIOD_S`, `API_HOST`, `API_PORT` | `compose.yaml`의 `environment` | 무시된다(고정값이 이긴다) |
| `APP_GIT_SHA` | 이미지(`ENV`, 빌드 인자 `GIT_SHA`) | **이미지 값을 덮는다.** 예시의 `APP_GIT_SHA=unknown`을 그대로 두면 `/api/meta`의 `build_id`가 `unknown`이 되고 대시보드의 버전 어긋남 잠금(아키텍처 13.5절 규칙 7)이 동작하지 않는다 → 검사 E11이 실패로 처리 |
| `API_WEB_DIST_DIR`, `KIT_PATH` | 코드 기본값(`/app/web/dist`, `/app/kit`) = 이미지의 경로 | 다른 값이면 번들·킷을 못 찾는다 → 검사 E12 경고 |

저장소 루트의 `.env.example`(core의 전체 카탈로그, 활성 줄 포함)은 컨테이너 없이 도는 개발 실행(`APP_DOTENV=true`)용이다. **컨테이너 배포에는 `deploy/`의 두 예시를 복사한다.** `ops.md`의 `admin env-example`은 전체 카탈로그만 출력하므로 이 두 파일의 생성에는 쓰지 않는다.

### 5.3 값 쓰는 규칙

1. `$`가 든 값은 **작은따옴표**로 감싼다(2.1절). 해당하는 것은 `DASHBOARD_PASSWORD_HASH`이고, 다른 비밀에 `$`가 있으면 마찬가지다.
2. `NAME=value` 한 줄에 하나. `=` 양옆에 공백, `export`, 여러 줄 값을 쓰지 않는다. 주석은 줄 전체(`#`으로 시작)로만 쓴다(Compose는 값 뒤의 ` #`를 주석으로 자른다).
3. 빈 값(`NAME=`)은 "설정하지 않음"이다(core). 쓰지 않는 비밀은 비워 둔다.
4. 정식 이름과 별칭을 함께 적지 않는다. core가 `별칭 …와 함께 쓸 수 없다`로 시작을 거부한다 [검증].
5. 접두사가 같은데 카탈로그에 없는 이름은 시작을 거부당한다(오타 방지, 아키텍처 5.6절). 2.3절의 보간 변수는 접두사가 달라서 걸리지 않는다.
6. 권한 `0600`, 소유자는 운영 계정. git에 넣지 않는다(`.gitignore`), 이미지에 들어가지 않는다(`.dockerignore`의 `.env*`). 사본은 VM 밖의 비밀 저장소에 둔다.

### 5.4 만드는 순서

```bash
cp deploy/env.example .env && cp deploy/env.api.example .env.api && chmod 600 .env .env.api
# .env     : KIWOOM_ENV, TRADING_MODE, 키 쌍, KIWOOM_ACCOUNT_NO(쓰는 경우), LLM_MODE, LLM_API_KEY,
#            TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_IDS, 끝에 IMAGE_TAG=<빌드한 태그>
# .env.api : KIWOOM_ENV, TRADING_MODE, LOG_LEVEL을 .env와 같게. 아래 두 값
docker compose --profile tools run --rm cli admin hash-password      # 비밀번호 입력 → 출력 한 줄을 DASHBOARD_PASSWORD_HASH='…'로
                                                                      #   (작은따옴표가 없이 나오면 감싼다. 큰따옴표는 안 된다)
docker run --rm --network none --entrypoint python "kiwoom-agent:${IMAGE_TAG}" \
  -c "import secrets; print(secrets.token_urlsafe(48))"              # → DASHBOARD_SESSION_SECRET
deploy/preflight.sh                                                   # 6.4절. FAIL이 없어야 한다
```

값을 바꾼 뒤의 반영은 10.3절의 "설정·비밀 변경 반영"을 따른다(trader가 도는 동안 `.env.api`만 바꿨으면 `--no-deps api`). `DASHBOARD_SESSION_SECRET`을 바꾸면 모든 대시보드 세션이 끊긴다.

## 6. 정적 검사기와 스크립트 (W4-05)

`deploy/**`는 `src/kiwoom_agent`의 패키지가 아니므로 `scripts/check.sh`의 영역과 가드 F3(`tests/` 배치)의 대상이 아니다. 그래서 W4-05는 **자기 검사기와 자기 테스트 디렉터리(`deploy/tests/`)**를 갖고, `deploy/check.sh`가 그것을 돌린다. 아키텍처 6.9절이 `STOP_GRACE_PERIOD_S`에 붙인 "compose `stop_grace_period`와의 교차 확인"을 실제 파일에 대고 하는 자리다(검사 S07).

### 6.1 `deploy/compose_check.py` — 공개 표면

표준 라이브러리와 `kiwoom_agent.core.settings`·`core.errors`·`core.about`만 import한다(`api`, `storage` 등은 import하지 않는다 — 이미지 안에서도, `.venv`에서도 같은 속도로 돈다). 동기 코드, 스레드·네트워크·하위 프로세스 없음. `docker compose config`를 부르는 것은 호출하는 스크립트이고 이 모듈은 JSON만 받는다.

```python
Level = Literal["FAIL", "WARN"]

@dataclass(frozen=True, slots=True)
class Finding:
    level: Level
    rule: str            # "S01"…"S16", "E01"…"E14", "K01"…"K08", "X01"…"X03"
    service: str         # 서비스 이름. 서비스와 무관하면 "-"
    message_ko: str      # 설정 이름·서비스 이름·기대값만 담는다. 환경에서 온 값은 담지 않는다
    def line(self) -> str: ...                     # "FAIL S04 api 포트가 127.0.0.1에 묶여 있지 않다"

EXPECTED_SERVICES: Final[tuple[str, ...]] = ("migrate", "trader", "api", "cli", "cli-broker", "demo")
CONTAINER_OWNED: Final[tuple[str, ...]]            # 5.2절
DEMO_USERNAME: Final = "demo"
DEMO_PASSWORD: Final = "kiwoom-demo"               # 비밀이 아니다(7.2절). compose.yaml의 해시와 짝
DEMO_PASSWORD_HASH: Final = "scrypt$32768$8$1$a2l3b29tLWRlbW8tc2FsdA$kB8H5MFPbxagjyfX-W5k0pIG38BByQflUKtn4wRvGCw"
DEMO_SESSION_SECRET: Final = "demo-profile-only-session-secret-0000000001"
CHECK_PASSWORD_HASH: Final = "scrypt$32768$8$1$ZGVwbG95LWNoZWNrLXNsdA$kUAvw73b3CSYCpuq9HWFN411nw6ZdwnyNP68AYz4RPw"
CHECK_SESSION_SECRET: Final = "deploy-check-only-session-secret-00000001"   # 둘 다 검사용 공개 값(비밀번호 "deploy-check")

def parse_duration_s(text: str) -> float: ...      # "45s"→45.0, "1m0s"→60.0, "4m0s"→240.0, "1h0m0s"→3600.0. 그 밖은 ValueError
def unescape(value: str) -> str: ...               # "$$" → "$" (동작 B4)
def service_environment(config: Mapping[str, object], service: str) -> dict[str, str]: ...
    # services.<service>.environment를 unescape해서. None 값(키만 있는 항목)은 뺀다. 서비스가 없으면 KeyError
def interpolation_names(compose_text: str) -> frozenset[str]: ...
    # 원문에서 "${NAME", "${NAME:-…}", "${NAME:?…}"의 NAME. "$$"로 이스케이프된 것은 세지 않는다
def check_structure(config: Mapping[str, object], *, compose_text: str | None = None,
                    project: str = "kiwoom-agent") -> list[Finding]: ...              # S 규칙
def check_environment(config: Mapping[str, object], *, interpolation_warnings: int = 0,
                      offline: bool = False, kit_present: bool | None = None) -> list[Finding]: ...   # E 규칙
def check_dockerfile(text: str) -> list[Finding]: ...                                 # K 규칙
def render_examples() -> tuple[str, str]: ...      # (deploy/env.example, deploy/env.api.example)의 기대 내용
def check_examples(trader_text: str, api_text: str) -> list[Finding]: ...             # X 규칙
def render_sample_env(*, host_port: int = 18000) -> tuple[str, str]: ...
    # (trader.env, api.env): 비밀 없는 sim 구성. 11.2절 3단계와 같은 줄이되 사용자 "check", CHECK_* 상수(해시는 작은따옴표)
def render_snapshot(config: Mapping[str, object], *, root: str) -> str: ...
    # 테스트 스냅숏(14.1절): 문자열 값 속의 root를 "/repo"로 바꾸고 json.dumps(indent=2, sort_keys=True, ensure_ascii=False) + "\n"
def main(argv: Sequence[str] | None = None) -> int: ...
```

명령줄:

```
python deploy/compose_check.py structure <JSON 파일|-> [--compose-file compose.yaml] [--project NAME]
python deploy/compose_check.py env <JSON 파일|-> [--stderr FILE | --warnings N] [--offline] [--kit-dir DIR]
python deploy/compose_check.py dockerfile [deploy/Dockerfile]
python deploy/compose_check.py examples [--write]
python deploy/compose_check.py sample-env DIR          # DIR/trader.env, DIR/api.env를 0600으로 쓴다
python deploy/compose_check.py snapshot <JSON 파일|-> --root DIR      # render_snapshot의 결과를 stdout으로
```

| 항목 | 규칙 |
|---|---|
| 입력 | `structure`는 `docker compose --profile tools --profile demo config --no-env-resolution --format json`의 출력(비밀 없음). `env`는 같은 명령에서 `--no-env-resolution`을 뺀 출력(**비밀 있음** — 파이프로만 받는다). `--kit-dir DIR`은 이미지 안에서 돌 때만 준다: 그 폴더 아래에 `*.py`가 하나라도 있으면 `kit_present=True`, 없으면(폴더가 없어도) `False`다. 주지 않으면 `None`이고 E14를 보지 않는다 |
| 출력 | stdout에 `Finding.line()` 한 줄씩, 마지막에 `compose_check: <n> FAIL, <n> WARN`. stderr에는 입력 오류만 |
| 종료 코드 | 0 = FAIL 없음(WARN은 0), 1 = FAIL 있음, 2 = 인자·입력 오류(JSON이 아님, 파일 없음, `services` 없음) |
| 예외 | 검사 함수는 위반을 예외로 내지 않고 `Finding`으로 돌려준다. core의 `ConfigError`는 잡아서 `problems`의 각 항목을 `Finding`으로 바꾼다(`problems`는 이름과 이유만 담는다 — core의 계약). `parse_duration_s`의 `ValueError`는 그 필드의 FAIL로 바뀐다 |
| 비밀 | 어떤 경로로도 환경의 **값**을 출력·기록하지 않는다. `--stderr FILE`(Compose의 stderr를 받아 둔 파일)에서는 `variable is not set`이 든 줄의 **수**만 센다(동작 B5의 경고문에는 해시 조각이 있다). `--warnings N`은 호출자가 센 수를 받는다(파일을 컨테이너에 붙일 수 없을 때). core의 `problems`를 옮길 때는 방어로, 그 서비스 `env`의 값 가운데 8자 이상인 것이 문자열에 들어 있으면 `***`로 바꾼다 |
| 쓰기 | `examples --write`(저장소의 예시 둘)와 `sample-env DIR`(임시 디렉터리의 둘)만 파일을 쓴다. 그 밖에는 읽기뿐 |

### 6.2 규칙

**구조(S)** — `project`가 `kiwoom-agent`가 아니면 볼륨 이름은 `<project>-data`·`<project>-state`, env 파일 이름은 `trader.env`·`api.env`, api 포트는 임의의 루프백 포트를 기대한다(검증 덮어쓰기).

| 규칙 | 실패 조건 |
|---|---|
| S01 | 서비스 집합이 `EXPECTED_SERVICES`와 다르다 · `name`이 `project`와 다르다 · `profiles`가 `cli`·`cli-broker` = `["tools"]`, `demo` = `["demo"]`, 나머지 없음이 아니다 |
| S02 | 어느 서비스든 `init`·`read_only`가 참이 아니다 · `cap_drop != ["ALL"]` · `security_opt`에 `no-new-privileges:true`가 없다 · `pull_policy != "never"` · `image`가 서비스마다 다르다 · `logging`이 `json-file`, `max-size 10m`, `max-file 5`가 아니다 · `tmpfs`에 `/tmp` 항목이 없다 · `privileged`, `cap_add`, `devices`, `pid`, `network_mode`, `user`, `entrypoint` 키가 있다 |
| S03 | `restart`: `trader`·`api`가 `unless-stopped`가 아니다 · 나머지가 `no`가 아니다 |
| S04 | `ports`가 `api`·`demo` 밖에 있다 · 항목이 하나가 아니다 · `host_ip != "127.0.0.1"` · `target`이 api 8000, demo 8001이 아니다 |
| S05 | 볼륨 종류가 `volume`이 아니다(bind 금지) · `read_only`다 · `data` → `/data`가 `migrate`·`trader`·`api`·`cli`·`cli-broker`에 없다 · `state` → `/state`가 `trader`·`cli-broker` 밖에 있다 · 최상위 이름이 기대와 다르다 · `demo`에 볼륨이 있거나 `tmpfs`의 `/data` 항목에 `uid=10001`이 없다 |
| S06 | env 파일: `trader`·`cli-broker`가 정확히 `.env` 하나가 아니다 · `api`·`migrate`·`cli`가 정확히 `.env.api` 하나가 아니다 · `demo`에 env 파일이 있다 |
| S07 | `stop_grace_period`: trader ≠ 45초, api ≠ 15초, demo ≠ 60초 · trader의 `environment.STOP_GRACE_PERIOD_S`가 유예와 다르다 · 유예 < 카탈로그 기본 `SHUTDOWN_BUDGET_S` + 10 |
| S08 | `trader`·`api`·`demo`에 healthcheck 다섯 필드 중 하나가 없다 · trader·api의 `test`가 `["CMD","python","-m","kiwoom_agent.app.healthcheck",<이름>]`이 아니다 · trader의 `interval ≠ 15s` 또는 `start_period` < 카탈로그 기본 `SYSTEM_STARTUP_TIMEOUT_S` + 30 · demo의 `test`가 `CMD-SHELL`이 아니거나 `kiwoom_agent.app.healthcheck api`로 끝나지 않는다 · 일회성 서비스에 healthcheck가 있다 |
| S09 | `depends_on`: `trader`·`api`가 `{migrate: service_completed_successfully}`가 아니다 · 그 밖의 서비스에 의존이 있다(api는 trader에 의존하지 않는다 — F53·F54의 독립성) |
| S10 | `command`가 목록이 아니다 · 첫 원소가 `sh`·`bash`·`/bin/sh`·`/bin/bash`다 · `migrate`·`trader`·`api`의 명령이 `[<이름>]`이 아니다 · `cli`·`cli-broker`가 `["--help"]`가 아니다 · demo가 `["sim","day"]`로 시작하지 않거나 `--scenario`, `--wall`, `--serve`, `--hold`, `--port 8001`이 없다 |
| S11 | 고정값(4.2절)이 없다 · 비-demo 서비스의 `environment`에 비밀 설정 이름이나 `APP_GIT_SHA`가 있다 |
| S12 | `mem_limit`·`cpus`·`pids_limit` 중 하나가 없다 · `trader + api + demo`의 `mem_limit` 합 > 3072 MiB · `oom_score_adj`가 음수다 · trader의 값이 가장 작지 않다 |
| S13 | demo: `KIWOOM_ENV != sim` · `LLM_MODE != rules` · `CONTROL_HEARTBEAT_STALE_S < 60` · trader 비밀 이름이 있다 · 해시·세션 비밀이 `DEMO_*` 상수와 다르다 |
| S14 | `build`가 `migrate` 밖에 있다 · `dockerfile != deploy/Dockerfile` · `target != runtime` · `additional_contexts`에 `kit`이 없다 · `args`의 키가 `PYTHON_IMAGE`, `NODE_IMAGE`, `WITH_KIT`, `GIT_SHA` 밖에 있다 |
| S15 | (`compose_text`가 있을 때) `interpolation_names`의 이름 중 `is_setting_like`가 참인 것이 있다 |
| S16 | 어느 서비스의 `environment` 키에 `unknown_setting_names`가 있다(고정값의 오타) |

**환경(E)** — 서비스마다 `env = service_environment(config, 이름)`.

| 규칙 | 수준 | 조건 |
|---|---|---|
| E01 | FAIL | `TraderSettings.from_mapping(env)`가 `trader`·`cli-broker`에서 `ConfigError` (항목마다 한 줄) |
| E02 | FAIL | `ApiSettings.from_mapping(env)`가 `api`에서 `ConfigError`(잘린 해시의 "`$` 보간 의심"이 여기서 나온다) |
| E03 | FAIL | `CommonSettings.from_mapping(env)`가 `migrate`·`cli`에서 `ConfigError` |
| E04 | FAIL | `CommonSettings.model_fields`의 어느 필드든 다섯 서비스(`trader`, `cli-broker`, `api`, `migrate`, `cli`) 사이에서 해석된 값이 다르다(필드 이름만 보고한다) |
| E05 | FAIL | 비밀 배치: `services == (TRADER,)`인 비밀(별칭 포함)이 `api`·`migrate`·`cli`에 비어 있지 않게 있다 · `services == (API,)`인 비밀이 `trader`·`cli-broker`에 있다 |
| E06 | FAIL | `interpolation_warnings > 0`(Compose의 `variable is not set` 경고. 건수만 보고) |
| E07 | FAIL / WARN | `api`의 `DASHBOARD_PASSWORD_HASH` 또는 `DASHBOARD_SESSION_SECRET`이 `DEMO_*` 상수와 같다(FAIL) · `api`의 해시가 비어 있다(WARN: 로그인이 503) |
| E08 | WARN | `api`의 게시 포트가 `API_ALLOWED_ORIGINS`의 어느 출처의 포트와도 다르다(로그인이 403 `origin_rejected`가 된다) |
| E09 | FAIL | `trader`가 `KIWOOM_ENV=sim`인데 `clock_kind`가 `VIRTUAL`이다(`trader` 명령은 가상 시계로 뜨지 않는다. `SIM_CLOCK=scaled` 또는 `system`) |
| E10 | WARN | 프로필이 `prod-live`다(실거래. 확인 문구는 core가 따로 강제한다) |
| E11 | FAIL | 어느 서비스든 해석된 환경에 `APP_GIT_SHA`가 있다(5.2절) |
| E12 | FAIL / WARN | `unknown_setting_names(env)`가 비어 있지 않다(FAIL) · `API_WEB_DIST_DIR`·`KIT_PATH`가 코드 기본값과 다르다(WARN) |
| E13 | FAIL | (`offline=True`일 때만) `trader`·`cli-broker`가 `KIWOOM_ENV=sim`·`LLM_MODE=rules`가 아니다 · `TELEGRAM_BOT_TOKEN`·`LLM_API_KEY`·키 쌍 중 비어 있지 않은 것이 있다 |
| E14 | FAIL | (`kit_present`가 `False`일 때만) `trader`가 킷을 불러올 설정이다: `KIWOOM_BROKER_IMPL=kit`이거나, `LLM_PROVIDER=kit`이고 `KIT_AGENT`가 있다(`LLM_MODE`는 보지 않는다 [가정 G-1]). 곧 띄울 이미지에 킷이 없으므로 띄우면 종료 코드 78을 되풀이한다 |

**Dockerfile(K)** — 텍스트 검사.

| 규칙 | 실패 조건 |
|---|---|
| K01 | `# syntax=`로 시작하는 줄이 있다 |
| K02 | `apt-get` 또는 `apt install`이 있다 |
| K03 | 단계 이름이 차례대로 `kit-0`, `kit-1`, `kit-src`, `web-build`, `py-build`, `runtime`, `test`가 아니다 |
| K04 | `FROM`의 대상이 `scratch`, `${PYTHON_IMAGE}`, `${NODE_IMAGE}`, `kit-${WITH_KIT}`, 앞 단계 이름 밖이다 |
| K05 | `uv sync`가 있는 줄 묶음에 `--locked`가 없다 · `--frozen`이 있다 · `npm install`이 있다 |
| K06 | `runtime` 단계에 `USER ${APP_UID}:${APP_GID}`, `ENTRYPOINT ["kiwoom-agent"]`, `STOPSIGNAL SIGTERM`이 없다 · `HEALTHCHECK`나 `VOLUME`이 있다 |
| K07 | `ENV`·`ARG` 줄에 `PROXY`, `SSL_CERT_FILE`, `NODE_EXTRA_CA_CERTS`, `PIP_CERT`가 있다(`RUN` 안의 `export`는 허용) · `COPY` 대상에 `.crt`·`.pem`이 있다 |
| K08 | `--mount=type=secret`의 `id`가 `extra_ca`가 아니다 |

**예시(X)**: X01 `deploy/env.example` ≠ `render_examples()[0]` · X02 `deploy/env.api.example` ≠ `render_examples()[1]` · X03 두 파일에서 `CONTAINER_OWNED`의 이름이 활성 줄로 남아 있다.

### 6.3 환경 검사 알고리즘 (`check_environment`)

1. `services`에 `EXPECTED_SERVICES`가 다 있는지 본다(없으면 그 서비스의 규칙은 건너뛰고 `S01`은 구조 검사의 몫이다).
2. 서비스마다 `env`를 만들고 E12(모르는 이름) → E11 → E01~E03 순으로 본다. E12에 걸린 이름은 빼고 `from_mapping`에 넘긴다(core도 같은 이름을 거부하므로 빼지 않으면 두 번 보고된다). `ConfigError`가 난 서비스는 이후 E04·E08~E10·E14에서 뺀다(해석된 값이 없다).
3. E04: 해석에 성공한 서비스들의 `CommonSettings` 필드를 `getattr`로 비교한다(문자열이 아니라 해석된 값 — `INFO`와 `info`는 같다).
4. E05: `setting_catalogue()`에서 `secret`인 항목과 그 `aliases`로 이름 집합 둘(`trader 전용`, `api 전용`)을 만들고 서비스별 `env`의 비어 있지 않은 키와 교차한다.
5. E06 → E07 → E08 → E09 → E10 → (`offline`이면) E13 → E14.
6. 결과는 `(level, rule, service)` 순으로 정렬해 돌려준다(출력이 결정적이다).

### 6.4 스크립트

**`deploy/build.sh [--kit] [--test] [--tag TAG]`** — 빌드의 유일한 정식 경로. `scripts/verify_release.sh`도 이것을 부른다.

1. `sha` = 환경 `GIT_SHA`, 없으면 `git rev-parse --short=12 HEAD`, git이 없으면 `unknown`. `git status --porcelain`이 비어 있지 않으면 `-dirty`를 붙인다.
2. `tag` = `--tag`, 없으면 환경 `IMAGE_TAG`, 없으면 `$(date -u +%Y%m%d)-<sha>`. `--kit`이면 `WITH_KIT=1`과 접미사 `-kit`(이미 있으면 붙이지 않는다). `--kit`인데 호스트의 `kit/` 아래에 `*.py`가 없으면 종료 2.
3. compose 파일: `-f compose.yaml`, 환경 `EXTRA_CA_FILE`이 비어 있지 않으면 `-f deploy/compose.ca.yaml`(파일을 읽을 수 없으면 종료 2).
4. `IMAGE_TAG=<tag> GIT_SHA=<sha> WITH_KIT=<0|1> docker compose <파일들> build migrate`.
5. `--test`면 `docker buildx build -f deploy/Dockerfile --target test --build-context kit=./kit --build-arg WITH_KIT=<0|1> [--build-arg PYTHON_IMAGE=…] [--secret id=extra_ca,src=$EXTRA_CA_FILE] -t kiwoom-agent-test:<tag> .`
6. 진행 출력은 전부 stderr, **stdout의 마지막 줄은 `IMAGE_TAG=<tag>`** 하나다(호출자가 `tail -n 1`로 받는다). 실패는 종료 1.

**`deploy/check.sh [--strict] [--update]`** — W4-05의 수용 명령. 데몬이 없어도 C01~C05가 돈다. 파이썬은 `${CHECK_PYTHON:-.venv/bin/python}`. 모든 Compose 호출에 `--env-file /dev/null`을 준다(개발 기기의 `.env`가 결과를 바꾸지 않는다). `--update`는 검사 전에 예시 둘(`examples --write`)과 테스트 스냅숏(C07의 `config` 출력 → `compose_check.py snapshot - --root "$PWD" > deploy/tests/compose.config.json`, Docker 필요)을 다시 쓴다.

| 검사 | 명령 | 없으면 |
|---|---|---|
| C01 | `ruff check deploy`, `ruff format --check deploy`(저장소 설정 그대로. `deploy/**`에는 `TID251` 면제가 없다 — 검사기는 시계·난수를 쓰지 않는다) | — |
| C02 | `mypy --strict deploy/compose_check.py` | — |
| C03 | `pytest deploy/tests` | — |
| C04 | `compose_check.py dockerfile deploy/Dockerfile` | — |
| C05 | `compose_check.py examples` | — |
| C06 | `docker compose config -q` · `EXTRA_CA_FILE=/dev/null docker compose -f compose.yaml -f deploy/compose.ca.yaml config -q` | `docker compose`가 없으면 `skip` |
| C07 | `docker compose --profile tools --profile demo config --no-env-resolution --format json \| compose_check.py structure - --compose-file compose.yaml` | `skip` |
| C08 | C07을 `VERIFY_ENV_DIR=<임시 디렉터리> … -p kiwoom-agent-verify -f compose.yaml -f deploy/compose.verify.yaml`과 `--project kiwoom-agent-verify`로(env 파일이 아직 없어도 된다 — 동작 B13) | `skip` |
| C09 | `compose_check.py sample-env <임시 디렉터리>` → 검증 덮어쓰기의 `config -q 2><경고 파일>`이 0 → 해석 출력을 `compose_check.py env - --stderr <경고 파일> --offline`으로(작은따옴표 해시가 Compose를 지나 `ApiSettings`에 온전히 닿는지까지 본다) | `skip` |

`--strict`는 `skip`이 하나라도 있으면 종료 2다. 임시 디렉터리는 `mktemp -d`로 만들고 끝날 때 그 경로만 지운다.

**`deploy/preflight.sh`** — 운영자가 `up` 전에 돌린다. 실제 `.env`·`.env.api`를 본다.

| 검사 | 내용 |
|---|---|
| P01 | `.env`, `.env.api`가 있다 |
| P02 | 둘 다 권한 `600`이고 소유자가 실행한 사용자다(`stat -c '%a %U'`) |
| P03 | git이 있으면 `git check-ignore -q .env .env.api`가 성공한다 |
| P04 | `docker image inspect kiwoom-agent:<IMAGE_TAG>`가 성공한다(태그는 Compose와 같은 방식으로 — `docker compose config --images`의 출력에서 읽는다) |
| P05 | `docker compose --profile tools --profile demo config -q 2>"$err"`가 0. `$err`는 `mktemp` 파일(0600)이고 화면에 내지 않는다 |
| P06 | 구조 검사(C07과 같은 파이프) |
| P07 | 환경 검사: `n=$(grep -c 'variable is not set' "$err" \|\| true)` → `docker compose --profile tools --profile demo config --format json 2>/dev/null \| <검사기> env - --warnings "$n"` |

검사기 실행: 환경 `PREFLIGHT_PYTHON`이 있으면 `"$PREFLIGHT_PYTHON" deploy/compose_check.py …`(이미지 밖이므로 `--kit-dir`을 주지 않는다. E14는 보지 못한다고 한 줄 찍는다), 없으면 **곧 띄울 이미지의 core로** 검사한다(동작 B10):

```bash
docker compose --profile tools --profile demo config --format json 2>/dev/null |
docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true \
  --entrypoint python \
  -v "$PWD/deploy/compose_check.py:/opt/compose_check.py:ro" \
  "$image" /opt/compose_check.py env - --warnings "$n" --kit-dir /app/kit
```

해석된 JSON은 파이프 안에만 있고 디스크·터미널에 닿지 않는다. 경고 파일(`0600`)은 컨테이너에 붙이지 않는다 — 컨테이너의 uid 10001이 읽지 못한다. 그래서 건수만 넘긴다. 검사기 파일은 다른 사용자가 읽을 수 있어야 한다(기본 umask의 체크아웃이면 그렇다). 종료 코드는 2.4절 3번. `FAIL`이 하나라도 있으면 띄우지 않는다. `WARN`은 읽고 판단한다.

## 7. 시연 프로필 `demo` (W4-05, 수용은 W5-05)

### 7.1 한 줄

```bash
docker compose -p kiwoom-agent-demo --profile demo up -d --wait demo
# → http://127.0.0.1:8001  (원격이면 ssh -N -L 8001:127.0.0.1:8001 <계정>@<VM>)   로그인 demo / kiwoom-demo
docker compose -p kiwoom-agent-demo --profile demo down          # 끝내기(시연 컨테이너만 지운다)
```

env 파일도 볼륨도 필요 없다(완료의 정의 (5)). 프로젝트 이름을 따로 주는 이유: 같은 VM에서 모의투자 스택(`kiwoom-agent`)이 돌고 있을 때 시연의 `down`이 trader·api를 건드리지 않게 한다. 이 형태로는 시연 컨테이너와 그 네트워크만 만들어지고 운영 볼륨은 만들어지지도 붙지도 않는다(동작 B7). `-p` 없이 `docker compose --profile demo up -d --wait demo`를 써도 동작하지만 그때는 **`down`을 쓰지 말고** `docker compose --profile demo rm -sf demo`로 지운다. 서비스 이름 없이 `docker compose --profile demo up`을 치면 `migrate`·`trader`·`api`도 함께 올라온다 — 쓰지 않는다.

### 7.2 값과 이유

| 항목 | 값 | 이유 |
|---|---|---|
| 명령 | `sim day --scenario ${DEMO_SCENARIO:-demo_day} --wall ${DEMO_WALL_S:-600} --serve --hold --port 8001` | 아키텍처 15.2절. `--data-dir`은 주지 않는다(실행 디렉터리는 `simday`가 만든다) |
| 환경 | `KIWOOM_ENV=sim`, `TRADING_MODE=live`, `LLM_MODE=rules` | 프로필 `sim-live`. 하루의 trader 설정은 `SIM_PRESET`에서 오고 프로세스 환경을 읽지 않는다(`testing.md` 7.1.2절). 이 값들은 같은 프로세스의 api 쪽 설정(`ops.md` 10.1절 `_serve_hook`의 `load_api_settings()`)과 healthcheck가 같은 프로필을 보게 하는 고정값이다 |
| 자격 | `DASHBOARD_ADMIN_USERNAME=demo`, 비밀번호 `kiwoom-demo`의 해시, 고정 세션 비밀 | **비밀이 아니다**(저장소에 공개). 루프백에만 묶이고, 브로커·LLM·Telegram 자격이 없고, 원장은 tmpfs다. 운영 `api`에서 같은 값을 쓰면 검사 E07이 막는다. 해시는 `hashlib.scrypt(b"kiwoom-demo", salt=b"kiwoom-demo-salt", n=2**15, r=8, p=1, dklen=32, maxmem=128 * 1024 * 1024)`를 `api.md` 7.1절 형식으로 적은 것이고 `compose.yaml`에서는 `$`를 `$$`로 쓴다(동작 B4) |
| `API_HOST=0.0.0.0` | — | 컨테이너 안에서 모든 인터페이스에 묶어야 게시 포트가 닿는다. 호스트 쪽은 `127.0.0.1`에만 게시한다 |
| `STATE_DIR=/tmp/state` | — | 하루 자체는 실행 디렉터리 안의 `state/`를 쓴다(`day_settings`). 이 값은 같은 컨테이너에서 `export`(7.4절)가 trader 설정을 읽을 때를 위한 것이다 — 이미지의 `/state`는 이 서비스에서 읽기 전용 루트의 일부라 쓸 수 없다 |
| `API_ALLOWED_ORIGINS` | `http://127.0.0.1:<DEMO_HOST_PORT>`, `http://localhost:<DEMO_HOST_PORT>` | 로그인 `POST`의 `Origin` 검사(`api.md` 7절). 기본값은 8000 포트라 맞지 않는다 |
| `CONTROL_HEARTBEAT_STALE_S=90` | — | 한 프로세스 실행에서 api의 heartbeat는 실제 30초 간격이다(`SIM_PRESET`의 `CONTROL_HEARTBEAT_INTERVAL_S=30`이 ★ 공통 설정으로 넘어온다). healthcheck 프로세스는 문턱을 **자기 환경**에서 읽으므로 기본 20초로는 건강과 비건강을 오간다. 90 = 3 × 30 [가정 T-2] |
| `/data` | tmpfs 512 MiB, uid 10001 | 시연은 흔적을 남기지 않는다. 컨테이너가 멈추면 사라진다 |
| healthcheck | `CMD-SHELL`: `/data/sim-live/run-*`의 첫 디렉터리를 `DATA_DIR`로 주고 `python -m kiwoom_agent.app.healthcheck api` | "api 방식"(아키텍처 15.2절). 그날의 원장은 `/data/sim-live/run-<거래일>-<seed>-1/sim-live/ledger.sqlite3`에 있다(`testing.md` 7.1.2절) — `DATA_DIR=/data`로는 찾지 못한다. healthcheck는 엔트리포인트가 아니므로 셸을 써도 2.1절의 금지에 걸리지 않고, `exec`로 파이썬이 그 자리를 잇는다 [검증: 디렉터리가 생기기 전 1, 생긴 뒤 0] |

### 7.3 동작 순서

`sim day --serve --hold`의 순서는 `testing.md` 7.1.3절이 정한다. 여기는 컨테이너에서 보이는 것이다.

1. 시작 수 초 뒤 실행 디렉터리와 api의 첫 heartbeat가 생기고 healthcheck가 0이 된다 → `up --wait`가 돌아온다.
2. 가상 하루가 실제 `DEMO_WALL_S`초(기본 600초 = 10분)에 걸쳐 흐른다. 끝나면 trader가 내려가고 대시보드에 "시뮬레이션 종료" 배너가 뜬다. `--hold`로 api는 계속 서빙한다(heartbeat도 계속 → healthy 유지).
3. `SIGTERM`(= `docker compose … stop`·`down`) → **종료 코드는 `DayReport.exit_code`**: 불변식·감사·왕복 거래 조건을 모두 만족하면 0, 아니면 1. 릴리스 검증의 "SIGTERM 종료 코드 0"은 이 값이다.

"하루가 끝났는가"를 셸에서 아는 방법(11절 DM06이 쓴다): 컨테이너 안에서 `DATA_DIR=<실행 디렉터리> python -m kiwoom_agent.app.healthcheck trader`가 한 번 0이었다가 1로 바뀌고(trader heartbeat가 `STOPPED`), 같은 명령의 `api`는 0이다.

### 7.4 내보내기 (설계서·발표 자료)

컨테이너가 살아 있는 동안에만 가능하다(tmpfs). `docker compose cp`는 tmpfs를 못 읽으므로 `tar`로 꺼낸다(동작 B8).

```bash
C="docker compose -p kiwoom-agent-demo --profile demo exec -T demo"
RUN_DIR=$($C sh -c 'ls -d /data/sim-live/run-* | head -n 1')
DAY=$(basename "$RUN_DIR" | cut -c5-14)                 # run-<YYYY-MM-DD>-<seed>-<k>의 거래일
$C kiwoom-agent export --data-dir "$RUN_DIR" --date "$DAY"
mkdir -p demo-export && $C tar -C "$RUN_DIR/sim-live" -cf - reports | tar -xf - -C demo-export
```

거래일은 실행 디렉터리 이름에서 읽는다(`testing.md` 7.1.2절의 `new_run_dir`) [가정 T-2]. 결과는 `demo-export/reports/<거래일>/`(아키텍처 9.1절) [가정 O-4].

### 7.5 제약

1. 하루가 **진행 중일 때** `SIGTERM`을 보냈을 때의 종료 코드는 정해져 있지 않다(`testing.md` 7.1.3절은 `--hold` 구간의 신호만 정한다). 시연을 도중에 끝내는 것은 해가 없지만(원장이 tmpfs) 종료 코드로 판정하지 않는다 [가정 T-3].
2. 승인 대기는 생기지 않는다. `sim day`는 `APPROVAL_MODE`를 프로세스 환경에서 읽지 않고 프리셋의 기본은 `auto`다. 승인 방식을 바꾸는 `[[operator]]`의 `approve`·`deny` 행은 번들 시나리오에 없다(`simulator.md` 4.1절, 가정 A-12에 대한 답). 승인 화면의 검사는 픽스처 스모크의 몫이다(`frontend.md` 11.6절 S8).
3. 발표장에서 속도를 바꾸려면 `DEMO_WALL_S`(예: 300), 다른 이야기를 보이려면 `DEMO_SCENARIO`(번들 이름)를 준다. 새 하루는 `up -d --force-recreate --wait demo`.
4. W4-05의 수용은 `DEMO_SCENARIO=normal_day`로 한다(`demo_day.toml`은 W5-05가 넣는다 — 부록 A).

## 8. 행사 당일 절차: 킷 빌드, LLM 제공자, 휴장일 개장 (아키텍처 6.6·19.3절)

첫 한 시간의 순서는 아키텍처 6.6절이 정했다. 이 절은 그것을 컨테이너 명령으로 옮기고, 킷의 의존성과 비밀 파일을 다루는 법, LLM 제공자를 바꾸는 법, 휴장일에 장을 여는 법을 정한다. 킷을 받지 못했어도 2단계의 키와 8·9단계는 한다.

| 단계 | 하는 일 | 확인 |
|---|---|---|
| 1 | 킷을 `kit/`에 푼다: `cp -a <받은 킷>/. kit/` | `git status`에 `kit/`의 파일이 나오지 않는다(`.gitignore`의 `kit/*`) |
| 2 | **`kit/.env`를 지운다.** 킷의 안내서가 키를 `kit/.env`에 넣으라고 해도 따르지 않는다. 키는 저장소 루트의 `.env`에 넣는다(core가 킷의 변수 이름 `APP_KEY`, `APP_SECRET`, `APP_KEY_MOCK`, `APP_SECRET_MOCK`, `KIWOOM_MODE`를 별칭으로 받는다 — 5.3절 4번). **받은 키가 지금 원장과 다른 계좌의 것이면 10.9절(계좌 교체)로 새 원장을 만든 뒤에 띄운다.** 그냥 띄우면 `KILLED(account_mismatch)`로 선다(F09) | `ls -a kit \| grep '^\.env'`가 `.env.example`류만 보인다 |
| 3 | 의존성 확인: `kit/requirements.txt`가 있으면 그대로 둔다. 없는데 킷이 서드파티 패키지를 import하면 그 이름을 `kit/requirements.txt`에 적는다(버전은 적지 않는다) | — |
| 4 | `deploy/build.sh --kit` → 마지막 줄의 `IMAGE_TAG=…-kit` | 빌드 로그에 `kit:` 오류가 없다 |
| 5 | `.env`의 `IMAGE_TAG`를 그 태그로 바꾸고 `KIT_FACADE=<모듈>:<객체>`를 넣는다. 킷에 에이전트 템플릿이 있으면 `KIT_AGENT=<모듈>:<호출체>`도 넣는다 | `deploy/preflight.sh` |
| 6 | `docker compose --profile tools run --rm cli-broker doctor --kit` (정적 검사, 네트워크·락 없음 — trader가 돌고 있어도 된다). `KIT_FACADE`와 `KIT_AGENT`를 함께 본다 | 판정과 다음 단계는 아키텍처 6.6절 (2)~(4), `broker.md` 9절 |
| 7 | 수준이 정해지면 `.env`에 `KIWOOM_BROKER_IMPL`, `KIT_*`를 넣고 10.6절의 U3~U8로 띄운다. U6과 U7 사이, trader가 멈춰 있는 동안 `docker compose --profile tools run --rm cli-broker doctor`를 돌린다(맨 끝의 P2가 10분쯤 걸린다. 수준 B는 P1·P2를 건너뛴다) | `doctor`가 0이고, 수준 B면 서버 증명 `P3.kit_server`가 통과다. 뜬 뒤 `/system`의 `broker`가 `ok`다 — `healthy`인 것으로는 모른다(서버 증명에 실패한 trader는 시작 9단계를 되풀이하면서도 healthy다, F65) |
| 8 | **LLM 제공자.** 아래 표의 줄을 `.env`에 넣고 10.3절의 "설정·비밀 변경 반영"으로 trader를 다시 띄운다. 7단계와 함께 하면 한 번으로 끝난다. 장중이면 보유가 없을 때 한다(멈춘 동안 손절이 없다) | 장이 열린 뒤 첫 사이클이 끝나면 `/decisions` 목록에서 그 행의 `모델`이 표의 이름이고 경고 칩(보류로 대체한 사유)이 없다. 기다리지 않으려면 `지금 판단 실행`을 누른다. 다르면 주의 5 |
| 9 | **휴장일 개장** — 주최 측이 알렸을 때만. 결선 2027-02-13·14는 토·일이라 캘린더가 휴장이고, 그대로 두면 장중 작업이 하나도 없다. `/system?tab=calendar`에서 `특이일만`을 끄고(켜져 있으면 주말이 보이지 않는다) **두 날짜를 각각** `수정`한다(`calendar.set_day`): `is_open=true`, `kind=special`(`특별 일정`), `open_time`·`close_time`은 공지 그대로(KST `HH:MM`). 전날 밤까지 끝낸다 | 그날 00:05의 `plan_day` 뒤에(당일에 고쳤으면 곧바로) `/system?tab=jobs`의 오늘 일정에 `장 전 점검`, `개장 확인`, `장중 판단`이 공지의 시각에 맞게 있다. 주의 6 |

8단계의 표. `LLM_MODE=llm`은 셋에 공통이다. 빠진 값은 `deploy/preflight.sh`(E01)가 잡는다.

| 주최 측이 준 것 | `.env`에 넣는 줄 | `모델`에 나오는 이름 |
|---|---|---|
| Anthropic 키(또는 같은 형식의 다른 주소) | `LLM_PROVIDER=anthropic`, `LLM_MODEL`, `LLM_API_KEY`, 주소를 받았으면 `LLM_BASE_URL` | `anthropic:<LLM_MODEL>` |
| OpenAI 호환 주소 | `LLM_PROVIDER=openai_compat`, `LLM_BASE_URL`, `LLM_MODEL`, 키가 있으면 `LLM_API_KEY`. 서버가 스키마 강제를 받지 않으면 `LLM_JSON_MODE=json_object`, 그것도 안 되면 `none` | `openai_compat:<LLM_MODEL>` |
| 킷의 에이전트 템플릿 | 4단계의 킷 이미지와 `LLM_PROVIDER=kit`, `KIT_AGENT=<모듈>:<호출체>` | `kit:<호출체의 이름>` |

빌드가 하는 일(`py-build`의 (c), 3.1절) [검증]: 킷 안에 `.env*`(`*.example`·`*.sample`·`*.template` 제외)가 있거나 `*.py`가 하나도 없으면 **빌드가 실패한다**(`kit:`으로 시작하는 메시지 — 비밀이 이미지 층에 들어가는 것을 막는다). `.git`·`.venv`·`venv`·`node_modules`·`__pycache__`는 지운다. `requirements.txt`가 있으면 우리 잠금을 제약으로 걸고 설치한다 — **우리가 고정한 버전이 이긴다**. 킷이 다른 버전을 고정했으면 해석 오류로 빌드가 실패하므로 `kit/requirements.txt`에서 그 줄의 버전을 지우고 다시 빌드한다. 설치 결과는 `/app/kit/.resolved.txt`(`uv pip freeze`)에 남는다. `docs/modules/`에 붙여 둔다.

주의:

1. 킷은 `/app/kit`에 **읽기 전용**으로 있다(I4). `broker.md`의 `load_kit`이 `KIT_PATH`를 `sys.path`의 **끝**에 더한다. 킷이 자기 폴더나 작업 디렉터리(`/app`)에 파일(토큰 캐시, 로그)을 쓰려 하면 `OSError: [Errno 30]`이 난다. `doctor --kit`은 정적 검사라 이것을 못 잡는다 — 6단계 뒤에 trader를 한 번 띄워 로그를 본다. 킷에 경로 설정이 있으면 `/tmp`(tmpfs 64 MiB)로 돌린다. 돌릴 수 없으면 그 기능을 킷에 맡기지 않는 수준으로 내린다(아키텍처 6.6절의 표).
2. `kit/pyproject.toml`만 있고 `requirements.txt`가 없는 킷은 자동으로 설치하지 않는다(3단계처럼 손으로 적는다). 킷을 패키지로 설치하지 않는 이유: 킷의 메타데이터가 우리 의존성을 바꾸는 것을 막기 위해서다.
3. **킷 없는 이미지로 되돌리기**: 남은 킷 설정은 무시되지 않는다. `KIT_ORDERS_VIA_KIT=true`는 `KIWOOM_BROKER_IMPL=kiwoom`에서 설정 검사가 거부하고, `LLM_PROVIDER=kit`과 `KIT_AGENT`가 남아 있으면 `LLM_MODE`와 상관없이 조립이 킷을 불러오다 실패한다 [가정 G-1]. 둘 다 종료 코드 78의 반복이고, 그동안 보유 종목에 손절이 없다. 그래서 **trader가 도는 동안** `.env`를 끝까지 고치고 검사한다: ① `IMAGE_TAG`를 이전 태그로, `KIWOOM_BROKER_IMPL=kiwoom`으로 바꾼다 ② `KIT_ORDERS_VIA_KIT`, `KIT_ORDER_RETRY_FREE_ACK`, `KIT_FACADE`, `KIT_AGENT`를 지운다 ③ `LLM_PROVIDER`와 `LLM_MODE`를 되돌린다 ④ 우리 키 쌍이 들어 있는지 본다(수준 B에서는 비워 두었을 수 있다) ⑤ `deploy/preflight.sh`가 `FAIL` 0건이다(남은 킷 설정은 E01과 E14가 잡는다. 컨테이너 밖에서 도는 구성이면 `kiwoom-agent admin check-env .env`가 0). 그 뒤에 10.6절의 R1과 `docker compose up -d --wait`를 한다. 두 이미지의 스키마가 다르면 R2부터 밟는다.
4. 킷의 예제 스크립트를 같은 앱 키로 따로 돌리지 않는다(9절 V11).
5. **8단계에서 이름이 다를 때.** `rules:v1`이면 ① 대시보드에서 `LLM_MODE`를 바꾼 적이 있거나(원장에 저장된 값이 `.env`보다 앞선다. `/risk`에서 `llm`으로 바꾼다) ② 차단기가 열렸거나(연속 `LLM_FAIL_STREAK`번 실패) 하루 예산 `LLM_DAILY_BUDGET_USD`를 다 썼다. 이름은 맞는데 경고 칩이 있으면 호출이 실패해 보류로 대체한 것이다: 실행 상세의 모델 호출 목록에서 오류 코드를 본다. `모델`이 빈 행은 건너뛴 실행이라 세지 않는다(보유가 없고 진입이 막혀 있으면, 예를 들어 `PAUSED`면 늘 건너뛴다). 단가를 모르는 모델은 비용이 0으로 적혀 예산이 걸리지 않으므로(로그 `llm.price_unknown`) `LLM_PRICE_INPUT_USD_PER_MTOK`과 `LLM_PRICE_OUTPUT_USD_PER_MTOK`을 넣는다 [가정 G-1].
   장이 닫혀 있는 동안에는 실제 모델을 부르는 명령이 없다(`agent.md` 14절). 미리 봐야 하면 시뮬레이터로 도는 검증 스택을 쓴다 [미검증]: 저장소의 `.venv`와 그 이미지가 있는 기기에서 `.venv/bin/python deploy/compose_check.py sample-env <빈 폴더>` → 그 폴더의 `trader.env`에서 `LLM_MODE`를 `llm`으로 바꾸고 `SIM_SPEED=1`과 위 표의 줄을 더한다(키움 키와 Telegram 토큰은 넣지 않는다) → `IMAGE_TAG=<태그> VERIFY_ENV_DIR=<폴더> docker compose -p kiwoom-agent-verify -f compose.yaml -f deploy/compose.verify.yaml up -d --wait` → `http://127.0.0.1:18000`에 `check` / `deploy-check`로 로그인한다. 하루가 가상 08:20에 시작하므로 첫 사이클(가상 09:10)은 실제 50분 뒤다. 끝나면 같은 인자로 `down -v`를 하고 폴더를 지운다(LLM 키가 들어 있다).
6. **9단계의 시각.** 하루에 구간은 하나뿐이고, 장 앞뒤의 작업이 그날의 `plan_day`(00:05)와 자정 사이에 들어가야 한다. 그래서 개장은 01:00 이후, 마감은 23:30 이전으로 적고, 자정을 넘기는 시장은 날짜마다 나눠 적는다. `장 전 점검`의 예정 시각(개장 30분 전)이 지난 뒤에 고쳤으면 그 행의 `수동 실행`을 누른다(지나간 시각의 작업은 스스로 돌지 않고, 유니버스는 이 작업이 만든다). 2027년 캘린더 파일을 아직 넣지 않았으면 **먼저** 가져온다 — 가져오기는 그 해 전체를 바꿔서 손으로 고친 날도 지운다(`ops.md` 12.5절). 개장 뒤 15분 안에 개장이 확인되지 않으면 `PAUSED(market_not_open)`이 되고, 확인되면 스스로 풀린다(F22). 모의 서버가 주말 주문을 거부할 수 있다(K05, 18절 Q3). 그때는 7절의 시연으로 보인다. [가정 O-6]

## 9. VM 보안 점검표

첫 배포 전에 한 번, 그 뒤에는 VM이나 Docker를 손댄 날마다 본다. 규격은 아키텍처 15.4절이 정했다(2 vCPU, 4 GB, 20 GB 이상, 서울 리전, 고정 공인 IP, chrony, 인바운드는 SSH만). 여기서는 확인 방법을 정한다.

| # | 항목 | 확인 | 어기면 |
|---|---|---|---|
| V01 | 규격과 디스크 종류: 2 vCPU, 4 GB, 여유 10 GB 이상, Docker 데이터가 **로컬 디스크**(ext4·xfs) | `nproc`, `free -m`, `df -hT /var/lib/docker` | NFS·네트워크 볼륨이면 WAL이 깨진다(2.1절). 여유 500 MB 미만이면 F50 |
| V02 | 고정 공인 IP가 VM에 붙어 있고, 재부팅해도 같고, 키움 포털에 등록돼 있다(등록 요건은 잠정 — 18절 Q1) | 클라우드 콘솔 + `cli-broker doctor`의 인증 단계 | F08(`HALTED(broker_auth)`) |
| V03 | 인바운드는 SSH만. **클라우드 보안 그룹에서** 막는다 | 콘솔의 인바운드 규칙, VM에서 `ss -ltn`에 `0.0.0.0:8000`·`[::]:8000`이 없다(`127.0.0.1:8000`만) | Docker가 게시한 포트는 iptables를 직접 고쳐 `ufw`를 지나친다. 호스트 방화벽만 믿으면 대시보드가 공개된다. 그래서 `compose.yaml`은 루프백에만 게시한다(검사 S04) |
| V04 | SSH는 키 인증만, root 로그인 금지, 운영 계정 하나. `docker` 그룹에는 그 계정만 | `sshd -T \| grep -E 'passwordauthentication\|permitrootlogin'`, `getent group docker` | `docker` 그룹은 root와 같다(볼륨·env 파일을 읽을 수 있다) |
| V05 | 시간 동기화가 켜져 있고 오차가 1초 미만 | `timedatectl`의 `System clock synchronized: yes`, `chronyc tracking` | F14: 2초 이상 경고, 30초 이상 진입 차단. 호스트의 시간대는 무엇이든 된다(컨테이너에 `TZ`를 주지 않는다) |
| V06 | Docker Engine·Compose·buildx가 시험한 버전 이상(29.10.1 / v5.8.1 / 0.39.1)이고 부팅 때 켜진다 | `docker version`, `docker compose version`, `systemctl is-enabled docker` | 낮은 버전이 `!override`·`start_interval`·`env_file.required`를 모르면 `deploy/check.sh`의 C06이 실패한다 |
| V07 | 데몬이 TCP로 열려 있지 않다 | `ss -ltn \| grep -E ':2375\|:2376'`이 비어 있다 | 원격에서 root를 얻는다 |
| V08 | OS 보안 갱신은 켜되 **자동 재부팅은 끈다**. Docker 패키지는 자동 갱신에서 뺀다 | `unattended-upgrades` 설정의 `Automatic-Reboot "false"`, `apt-mark showhold` | 장중 재부팅·데몬 재시작 → trader 강제 종료(F45) |
| V09 | `.env`·`.env.api`가 `0600`, 운영 계정 소유, git이 무시한다. 사본은 VM 밖 비밀 저장소에 있다. 키를 셸 명령줄에 치지 않는다(편집기로 쓴다) | `deploy/preflight.sh`의 P01~P03 | 비밀 유출 |
| V10 | Telegram 봇 토큰을 쓰는 trader는 **하나뿐**이다(다른 VM·노트북·다른 프로필의 trader가 같은 토큰을 쓰지 않는다). `TELEGRAM_ALLOWED_CHAT_IDS`가 채워져 있다 | `.env`와 다른 실행 환경의 대조 | 같은 토큰으로 둘이 폴링하면 409가 반복된다(`notify_reporting.md` Q-5) |
| V11 | 같은 앱 키로 붙는 클라이언트는 trader 하나뿐이다(킷 예제, 다른 봇, HTS 조건검색 연동 포함) | 운영 규칙 | 실시간 세션이 끊길 수 있다 |
| V12 | 아웃바운드 443/TCP가 프록시 없이 열려 있다: 아키텍처 부록 B.1의 호스트, LLM 제공자, Telegram | `cli-broker doctor`, 대시보드의 `notify.test` | 시작 9단계의 재시도 루프(`HALTED`가 아니라 `DEGRADED`) |
| V13 | 스왑이 없거나 1 GB 이하다 | `swapon --show` | 스왑으로 느려진 이벤트 루프는 워치독 종료(F47)를 부른다. 메모리 한도(4.3절)로 빨리 끝나는 편이 낫다 |
| V14 | 재부팅 시험을 한 번 했다(장 마감 뒤): 2분 안에 trader·api가 healthy로 돌아온다 | `sudo reboot` 뒤 `docker compose ps`, trader 컨테이너의 직전 종료 코드 | 10.8절. 종료 코드가 137이면 데몬의 `shutdown-timeout`을 본다 [미검증] |
| V15 | 클라우드 디스크 스냅샷을 원장 백업으로 쓰지 않는다 | 운영 규칙 | 실행 중 스냅샷은 WAL과 어긋날 수 있다. 백업은 `backup` 명령뿐이다(10.4절) |
| V16 | 소유자 과제(아키텍처 19.3절): 주 1회 VM 밖 백업 사본(10.4절), 외부에서의 생존 확인 | 달력 | 위험 K13(아키텍처 19.1절) |

## 10. 운영 절차

앱 수준의 런북(정지 사유별 조치, `UNKNOWN` 주문, 새 원장의 첫 재개)은 `ops.md` 12절이다. 여기는 컨테이너 수준의 명령과 순서다. 모든 명령은 저장소 루트에서 친다.

### 10.1 어느 도구 서비스에서 무엇을 돌리나

| 서비스 | 환경 | 돌리는 명령 |
|---|---|---|
| `cli` | `.env.api`(브로커 비밀 없음) | `admin hash-password`, `admin env-example` — `.env`가 아직 없어도 된다 |
| `cli-broker` | `.env`, 두 볼륨 | `doctor …`, `backup`, `export …`, `restore FILE`, `calendar import FILE` |

`backup`·`export`를 `cli-broker`에 두는 이유: `ops.md` 10.1절과 `storage.md` 8.1절에서 이 두 명령은 **trader 설정**을 읽고(`LedgerMaintenance(settings: TraderSettings)`), core는 `mock`·`prod`의 trader 설정에 키 쌍을 요구한다. `.env.api`만 있는 `cli`에서는 종료 코드 78이 된다. `restore`·`calendar import`는 공통 설정만으로 돌지만 감사 행을 쓰려면 trader 설정이 필요하다(`ops.md` 10.1절). `cli-broker`는 어느 쪽 구현에서도 성립한다 [가정 O-3].

### 10.2 첫 배포 (아키텍처 15.4절의 순서를 명령으로)

| # | 명령 | 통과 기준 |
|---|---|---|
| 1 | 9절 점검표 | 전부 확인 |
| 2 | `deploy/build.sh` | 마지막 줄 `IMAGE_TAG=<태그>` |
| 3 | 5.4절(env 파일 둘, `.env` 끝에 `IMAGE_TAG=<태그>`) | — |
| 4 | `deploy/preflight.sh` | `FAIL` 0건. 아키텍처 15.4절의 "`admin check-env`" 단계는 컨테이너 배포에서 이것이다(두 파일의 불일치·모르는 변수·보간 사고를 Compose가 해석한 결과에서 본다) |
| 5 | `docker compose run --rm migrate` | 종료 코드 0, 요약에 `created`. 볼륨 `kiwoom-agent-data`가 이때 생긴다(소유 10001) |
| 6 | `docker compose --profile tools run --rm cli-broker doctor` | 읽기 탐침 통과(`broker.md` 9절). 볼륨 `kiwoom-agent-state`가 이때 생긴다 |
| 7 | `docker compose up -d --wait --wait-timeout 300` | 종료 코드 0. `docker compose ps`에 trader·api가 `healthy`, `migrate`는 `Exited (0)` |
| 8 | 운영자 기기에서 `ssh -N -L 8000:127.0.0.1:8000 <계정>@<VM>` → `http://127.0.0.1:8000` | 로그인된다. 터널의 로컬 포트는 `HOST_PORT`와 **같게** 한다. 다르게 쓰려면 그 출처를 `.env.api`의 `API_ALLOWED_ORIGINS`에 더한다(아니면 로그인이 403 `origin_rejected`) |
| 9 | `ops.md` 12.1절의 나머지: Telegram 시험(`notify.test`), 새 원장의 `PAUSED(fresh_ledger)`를 `trading.resume`으로 푼다 | — |

### 10.3 일상 명령

| 목적 | 명령 |
|---|---|
| 정상 중지 | `docker compose stop trader`(유예 45초) → `docker inspect -f '{{.State.ExitCode}}' kiwoom-agent-trader-1`이 `0` |
| 시작 | trader가 멈춰 있을 때: `docker compose up -d --wait`. **trader가 도는 동안 api만**: `docker compose up -d --wait --no-deps api`(동작 B14 — 그냥 `up`은 `migrate`가 75로 끝나 실패하고, `start api`도 같다) |
| 상태 | `docker compose ps -a` · `docker compose logs --since 10m trader` |
| 설정·비밀 변경 반영 | `.env.api`만: 파일 수정 → `deploy/preflight.sh` → `docker compose up -d --wait --no-deps api`. `.env`(또는 둘 다): 장 마감 뒤 `docker compose stop trader` → 파일 수정 → `deploy/preflight.sh` → `docker compose up -d --wait`(바뀐 서비스만 다시 만든다). `restart`는 env 파일 변경을 반영하지 않는다 |
| 수동 백업 | `docker compose --profile tools run --rm cli-broker backup`(trader가 돌고 있으면 명령으로 적재돼 trader가 수행한다 — `ops.md` 10.2절) |
| 내보내기 | `docker compose --profile tools run --rm cli-broker export --date 2026-12-23` → `/data/<프로필>/reports/2026-12-23/` |
| 내보낸 묶음 꺼내기 | `docker compose cp api:/data/<프로필>/reports/2026-12-23 ./reports-2026-12-23` |
| 탐침 | `docker compose stop trader` 뒤 `docker compose --profile tools run --rm cli-broker doctor [--orders] [--capture]`(네트워크 탐침은 락을 쥔다. trader가 돌고 있으면 75) |
| 캘린더 가져오기 | trader를 멈추고, 파일을 10.5절 2번처럼 준비한 뒤 `… run --rm -v /srv/kiwoom-restore:/restore:ro cli-broker calendar import /restore/<파일>`. 넣은 파일은 VM 밖 보관처에도 둔다(새 원장에는 다시 넣어야 한다 — 10.9절) |
| 비밀번호 바꾸기 | `docker compose --profile tools run --rm cli admin hash-password` → `.env.api` 수정 → "설정·비밀 변경 반영" |

`<프로필>` = `<KIWOOM_ENV>-<TRADING_MODE>`(예: `mock-live`).

**하지 않는 것**

| 금지 | 이유 | 대신 |
|---|---|---|
| `docker compose down -v`, `docker volume rm kiwoom-agent-*`, `docker system prune --volumes`, `docker volume prune` | 원장·백업·토큰 캐시가 지워진다 | 지울 일이 없다. 계좌가 바뀌어도 지우지 않고 옛 원장을 옆으로 옮긴다(10.9절). 시연·검증 프로젝트는 이름이 다르다 |
| `docker compose down` | 볼륨은 남지만 컨테이너와 그 로그가 사라진다 | `docker compose stop` |
| `docker kill`, `docker compose kill`, `docker rm -f`, `docker compose stop -t <45 미만>` | 종료 순서(아키텍처 7.7.3절)를 건너뛴다 → 다음 시작이 복구 경로(F45) | 급하면 대시보드·Telegram의 킬 스위치, 그 다음 `stop` |
| `ledger.sqlite3`을 `cp`·`docker cp`·`scp`로 복사 | WAL과 어긋난 사본이 된다(2.1절) | `backup` 명령이 만든 `backups/ledger-*.sqlite3` |
| `docker compose config`의 출력을 화면 공유·붙여넣기 | env 파일의 비밀이 풀려 나온다(동작 B6) | `docker compose config --no-env-resolution` |
| 장중 `deploy/build.sh` | 빌드는 컨테이너의 CPU 한도 밖에서 두 코어를 다 쓴다 → 워치독(F47) | 장 마감 뒤 |
| `docker compose --profile demo up`(서비스 이름 없이) | 운영 서비스까지 올리거나 다시 만든다 | 7.1절의 명령 |
| 볼륨을 다른 컨테이너에 `:ro`로 붙이기, 원장을 직접 여는 스크립트 | 2.1절. 쓰는 주체는 trader 하나다(아키텍처 I-5) | `cli-broker`의 명령 |

### 10.4 백업 회전과 VM 밖 복사

회전은 앱이 한다(`storage.md` 8.2·8.3절). 이 문서는 무엇이 어디에 얼마나 남는지와 VM 밖으로 꺼내는 법을 정한다.

| 종류 | 파일 (`/data/<프로필>/backups/` 아래) | 만들어지는 때 | 남는 수 |
|---|---|---|---|
| 일일 | `ledger-<YYYYMMDD>.sqlite3` + `.sha256` | 매 거래일 `maintenance_daily`(`SCHED_MAINTENANCE_TIME` = 20:30 KST), 수동 `backup`(같은 날이면 덮어쓴다) | 최신 `BACKUP_KEEP_DAILY`(14)개 |
| 마이그레이션 전 | `pre-migrate-v<옛 버전>-<UTC 시각>.sqlite3` | 스키마를 올리는 `migrate` 직전(자동) | 최신 5개 |
| 복원 전 | `pre-restore-<UTC 시각>.sqlite3` | `restore` 직전(자동) | 최신 5개 |

- 백업이 실패하면 이전 파일이 남고 알림이 간다(F63). 다음 날 다시 시도한다.
- 체크포인트 파일과 토큰 캐시는 백업하지 않는다(복원이 버리거나 다시 발급한다).
- 백업 파일에는 브로커 키·봇 토큰이 없다(env 파일에만 있다). 거래 기록과 세션 해시는 들어 있으므로 `0600`으로 다룬다.

**VM 밖 복사(주 1회, 스키마가 바뀌는 업그레이드 전에는 반드시)** — 소유자 과제(아키텍처 19.3절):

```bash
P=mock-live                                                      # 프로필
F=$(docker compose exec -T api sh -c "ls /data/$P/backups/ledger-*.sqlite3 | sort | tail -n 1")
mkdir -p -m 700 ~/offsite
docker compose cp "api:$F" ~/offsite/ && docker compose cp "api:$F.sha256" ~/offsite/
(cd ~/offsite && sha256sum -c "$(basename "$F").sha256")         # OK가 나와야 한다
# 운영자 기기에서 끌어간다(VM에는 보관처의 자격을 두지 않는다):
#   scp '<계정>@<VM>:offsite/ledger-*.sqlite3*' <보관 폴더>/ && (cd <보관 폴더> && sha256sum -c ledger-<날짜>.sqlite3.sha256)
```

`~/offsite`에는 최근 2벌만 두고 나머지는 이름을 적어 지운다. `docker compose cp`는 이름 볼륨의 파일을 읽을 수 있다(동작 B8). api 컨테이너가 없으면(한 번도 올리지 않았으면) 먼저 올린다.

### 10.5 복원

판단과 앱 쪽 순서는 `ops.md` 12.4절이다(trader와 api를 **둘 다** 멈춘다, `TRADING_RESUME_AFTER_RESTART=false`, 복원 뒤 `doctor --ledger`, 시작, 대사). 컨테이너 명령:

1. `docker compose stop trader api`.
2. VM 밖 사본을 쓸 때만: 컨테이너 사용자(uid 10001)가 읽을 수 있는 자리에 둔다.
   ```bash
   sudo install -d -o 10001 -g 10001 -m 700 /srv/kiwoom-restore
   sudo install -o 10001 -g 10001 -m 600 ledger-20261222.sqlite3 ledger-20261222.sqlite3.sha256 /srv/kiwoom-restore/
   ```
3. 복원:
   - 볼륨 안의 백업: `docker compose --profile tools run --rm cli-broker restore /data/<프로필>/backups/ledger-20261222.sqlite3`
   - VM 밖 사본: `docker compose --profile tools run --rm -v /srv/kiwoom-restore:/restore:ro cli-broker restore /restore/ledger-20261222.sqlite3` [검증: uid 10001 소유의 `0700` 디렉터리를 읽기 전용 루트의 컨테이너에 붙여 읽을 수 있다]
   - 종료 코드 0과 `RestoreReport` 요약(`pre_restore` 경로 포함)을 확인한다. 75면 trader나 api가 아직 살아 있다.
4. `docker compose --profile tools run --rm cli-broker doctor --ledger`.
5. `docker compose up -d --wait --wait-timeout 300` → 대시보드에서 대사 결과와 거래 상태를 확인한 뒤 재개한다.
6. `/srv/kiwoom-restore`의 파일을 이름을 적어 지운다.

복원은 프로필이 같은 백업만 받는다(`meta/profile` 검사, `storage.md` 8.4절). 모든 대시보드 세션이 끊긴다.

### 10.6 업그레이드

**때**: 거래일 `maintenance_daily`(20:30 KST)가 끝난 뒤부터 다음 거래일 08:00 전. 장중에는 하지 않는다. 도구는 두지 않는다(절차만 — 아키텍처 18.3절).

| # | 하는 일 | 명령 | 확인 |
|---|---|---|---|
| U1 | 새 소스 | `git fetch --tags && git checkout <릴리스>` | `git status --porcelain`이 비어 있다 |
| U2 | 새 이미지(옛 컨테이너는 계속 돈다) | `deploy/build.sh`(킷을 쓰고 있으면 `--kit`) → `NEW=<출력된 태그>` | `docker image inspect kiwoom-agent:$NEW` |
| U3 | 로그 보관(다시 만들면 컨테이너 로그가 사라진다) | `docker compose logs --no-color --timestamps trader api > logs-$(date -u +%Y%m%dT%H%M%SZ).txt` | 파일 크기 |
| U4 | trader 정상 중지 | `docker compose stop trader` | 종료 코드 0 |
| U5 | 마지막 백업(**옛 이미지**로) + VM 밖 복사. 복사는 떠 있는 api를 거치므로 api는 그 뒤에 멈춘다 | `docker compose --profile tools run --rm cli-broker backup` → 10.4절 → `docker compose stop api` | `sha256sum -c`, api의 종료 코드 0 |
| U6 | 태그 교체와 사전 점검(**새 이미지**의 core로 env를 본다 — 이름이 바뀐 설정이 여기서 걸린다) | `.env`의 `IMAGE_TAG=$NEW` → `deploy/preflight.sh` | `FAIL` 0건 |
| U7 | 기동. `migrate`가 스키마를 올리면 `pre-migrate-*`를 스스로 남긴다 | `docker compose up -d --wait --wait-timeout 300` | 종료 코드 0, `healthy` |
| U8 | 확인 | `curl -fsS http://127.0.0.1:8000/api/meta` | `build_id`가 새 SHA. 대시보드 로그인, 정지 사유 없음. `docker compose logs migrate`의 요약에서 `applied`를 적어 둔다(되돌릴 때 쓴다) |

**되돌리기** — 다음 장이 열리기 **전에** 결정한다. 그 뒤에는 되돌리면 그 사이의 기록을 잃는다.

| # | 하는 일 |
|---|---|
| R1 | `docker compose stop trader api` |
| R2 | U8에서 적은 `applied`가 비어 있었는가(스키마가 그대로인가)를 본다. 모르면 `docker compose --profile tools run --rm --entrypoint ls cli -1 /data/<프로필>/backups/`에서 U7 시각의 `pre-migrate-*`가 있는지 본다 |
| R3 | **스키마가 그대로**: `.env`의 `IMAGE_TAG`를 옛 태그로 → `deploy/preflight.sh` → `docker compose up -d --wait`. 끝 |
| R4 | **스키마가 올라갔다**: 옛 코드는 더 새로운 원장을 열지 않는다(`migrate`가 거부, 종료 코드 78 — F51). `.env`의 `IMAGE_TAG`를 옛 태그로, `TRADING_RESUME_AFTER_RESTART=false`로 바꾸고 → `docker compose --profile tools run --rm cli-broker restore /data/<프로필>/backups/pre-migrate-v<n>-<시각>.sqlite3`(옛 이미지가 실행한다) → `deploy/preflight.sh` → `docker compose up -d --wait` → 대사로 브로커 상태를 다시 맞춘다(`ops.md` 12.4절). **업그레이드 뒤에 생긴 주문·체결·판단 기록은 원장에서 사라진다**(`pre-restore-*`에 남는다) |
| R5 | 원인과 시각을 `docs/modules/`의 운영 기록에 적는다. 새 이미지는 지우지 않는다 |

이미지는 최근 3개 태그(현재, 직전, 그 전)를 남기고 더 오래된 것은 이름으로 지운다: `docker image rm kiwoom-agent:<태그> kiwoom-agent-test:<태그>`. `prune` 계열은 쓰지 않는다. 업그레이드 도중에는 아무것도 지우지 않는다.

### 10.7 로그 수집

| 항목 | 결정 |
|---|---|
| 경로 | 프로세스의 stdout·stderr(JSON 줄, `LOG_FORMAT=json`) → Docker `json-file` 드라이버 → `docker compose logs` |
| 회전 | 컨테이너마다 `10m × 5`(최대 50 MB). 넘치면 오래된 줄부터 사라진다 |
| 수명 | 컨테이너를 다시 만들면(이미지·환경 변경 뒤의 `up`, `down`) 그 로그는 사라진다 → U3 |
| 성격 | **감사 기록이 아니다.** 주문·판단·조작의 기록은 원장(`events`, `audit_log`, `broker_calls`)에 있고 `export`와 백업으로 남긴다 |
| 비밀 | 앱의 가리개가 값을 지운다(`ops.md` 3.1절). 릴리스 검증 SK10이 생성한 비밀이 로그에 없는지 본다 |
| 사고 때 모으는 것 | `docker compose logs --no-color --timestamps --since 24h trader api`, `docker compose ps -a --format json`, `docker inspect kiwoom-agent-trader-1`의 `State`, `dmesg \| grep -i -E 'oom\|killed process'`, 그날의 `export` 묶음. env 파일과 `docker compose config` 출력은 **넣지 않는다** |
| 원격 수집·메트릭 | 없다(아키텍처 18.3절 보류). 알림은 Telegram, 상태는 대시보드 |

### 10.8 재부팅과 데몬 재시작

1. `restart: unless-stopped`이므로 돌고 있던 trader·api는 데몬이 뜨면 다시 시작된다. `migrate`는 다시 돌지 않는다(스키마가 그대로라 필요 없다).
2. 운영자가 `docker compose stop`으로 멈춘 서비스는 재부팅 뒤에도 멈춰 있다(의도).
3. trader는 직전 종료가 정상이 아니면 복구 단계를 밟는다(F45). 300초 안에 5번 시작하면 안전 모드다(F46, `ops.md` 12.3절의 `crash_loop`).
4. 데몬이 내려갈 때 trader가 유예 45초를 받는지는 이 설계에서 확인하지 못했다 [미검증]. V14의 시험에서 trader의 직전 종료 코드가 137이면 `/etc/docker/daemon.json`에 `"shutdown-timeout": 60`을 넣고 장 마감 뒤 데몬을 재시작한다. 어느 쪽이든 원장은 F45 경로로 일관성을 되찾는다.

### 10.9 계좌 교체 (새 원장으로 시작)

원장은 처음 인증한 계좌에 묶인다(아키텍처 I-4). 다른 계좌의 키를 받았으면(예: 행사 당일 주최 측의 키) 그 원장을 이어 쓸 수 없다. 볼륨은 지우지 않는다: 옛 프로필 디렉터리를 같은 볼륨 안에서 옆으로 옮기고 새 원장을 만든다. 장이 닫혀 있을 때, **새 키로 trader를 띄우기 전에** 한다. 이미 `KILLED(account_mismatch)`로 섰으면 2단계부터 같다. trader가 알아채 주기를 기다리지 않는다 — 계좌를 확인할 길이 하나도 없는 구성(수준 B에서 계좌 TR, `KIWOOM_ACCOUNT_NO`, 우리 키가 모두 없다)은 바뀐 계좌를 모른다(`ops.md` 6.3.3절) [가정 O-7].

| # | 하는 일 | 명령 | 확인 |
|---|---|---|---|
| 1 | 옛 계좌를 비운다. 새 원장은 옛 계좌의 보유와 주문을 모르고 손절도 걸지 않는다. 버려도 되는 모의 계좌면 건너뛴다 | 장중이면 대시보드의 `trading.flatten`, 아니면 HTS | 보유와 미체결이 0 |
| 2 | trader를 멈추고 백업해 VM 밖으로 복사한다(api는 아직 떠 있어야 한다) | `docker compose stop trader` → `docker compose --profile tools run --rm cli-broker backup` → 10.4절의 복사 | `sha256sum -c`가 `OK` |
| 3 | api를 멈춘다 | `docker compose stop api` | — |
| 4 | 옛 프로필 디렉터리를 옮긴다 | 아래 | 종료 코드 0, 목록에 `ledger.sqlite3`와 `backups`가 있다 |
| 5 | `.env`에 새 키를 넣는다. `KIWOOM_ACCOUNT_NO`를 적어 두었으면 새 번호로 바꾼다(옛 번호가 남으면 새 원장이어도 `KILLED(account_mismatch)`로 뜬다, `ops.md` 6.3.3절) | `deploy/preflight.sh` | `FAIL` 0건 |
| 6 | 새 원장을 만든다 | `docker compose run --rm migrate` | 종료 코드 0, 요약에 `created` |
| 7 | 캘린더와 세율을 다시 넣는다. 시드의 2027년 캘린더는 추정이고 모의·실전 세율은 2026-12-31에 끝난다 | 10.3절의 "캘린더 가져오기"를 파일마다 한 번(`ops.md` 12.5절의 두 파일) | 둘 다 종료 코드 0 |
| 8 | 탐침 | `docker compose --profile tools run --rm cli-broker doctor` | 종료 코드 0, `P3`의 가린 계좌가 새 계좌다. 급하면 맨 끝의 P2(10분쯤)에서 멈춰도 되지만 그 실행은 기록되지 않는다 |
| 9 | 띄우고 다시 로그인한다 | `docker compose up -d --wait --wait-timeout 300` | 상태가 `PAUSED(fresh_ledger)`이고 `/system`의 `broker`·`stream`이 `ok`, 직전 전체 대사가 `CLEAN`이다 |
| 10 | 재개한다 | `trading.resume` | `RUNNING` |

4단계의 명령:

```bash
P=mock-live                                  # 프로필
T=$(date -u +%Y%m%dT%H%M%SZ)                 # 옮긴 자리의 이름. 적어 둔다
docker compose --profile tools run --rm --entrypoint sh cli-broker -c '
  set -eu
  test -f "/data/$1/ledger.sqlite3"
  mkdir "/data/retired-$2"
  mv "/data/$1" "/data/retired-$2/"
  ls "/data/retired-$2/$1"' sh "$P" "$T"
```

프로필 이름이 틀렸거나 같은 이름의 자리가 이미 있으면 아무것도 옮기지 않고 1로 끝난다 [검증: 셸 본문을 임시 디렉터리에서 돌렸다. 컨테이너로는 미검증 — 18절 U8]. 토큰 캐시(`/state`)는 그대로 둔다: 다른 키의 캐시는 쓰이지 않는다 [가정 B-1].

- **새 원장에 없는 것**: 가져온 캘린더·세율(7단계), `calendar.set_day`로 고친 날(8절 9단계를 다시 한다), 대시보드에서 바꾼 런타임 설정, `doctor`의 결과, 카나리 승격(I-7의 한도부터 다시 시작한다), 손실·낙폭의 이력, 로그인 세션.
- **옛 기록 읽기**: `docker compose --profile tools run --rm cli-broker export --data-dir /data/retired-<시각> --date <날짜>` → `/data/retired-<시각>/<프로필>/reports/<날짜>/`(10.3절의 "내보낸 묶음 꺼내기"로 꺼낸다). 옮긴 디렉터리는 지우지 않는다.
- **옛 계좌로 되돌리기**: 3단계까지 멈추고, 새 `T`로 4단계를 돌려 새 원장을 옮긴 뒤, 같은 꼴의 명령으로 `mv "/data/retired-<옛 시각>/<프로필>" /data/`를 돌린다. `.env`를 옛 키로 되돌려 `deploy/preflight.sh` → 9단계.

## 11. 릴리스 검증 — `scripts/verify_release.sh` (W5-05)

부록 A의 W5-05 수용("실제 스택 웹 스모크, 이미지·`demo` 프로필, SIGTERM 종료 코드 0, `export` 묶음")과 완료의 정의 (3)·(4)·(5), 컨테이너 층(아키텍처 14.4절)을 한 명령으로 판정한다. `scripts/check.sh --strict all`이 통과한 뒤에 돌린다(12절).

### 11.1 인터페이스

```
scripts/verify_release.sh [--only STAGE[,STAGE…]] [--skip STAGE[,STAGE…]] [--out DIR] [--keep] [--strict] [--list]
```

| 항목 | 규칙 |
|---|---|
| 단계(이 순서) | `static` → `web` → `build` → `image` → `tests` → `demo` → `stack`. `--list`는 단계와 검사 id를 찍고 0으로 끝난다 |
| 호스트 요구 | 2.4절 1번 + `curl`. `web` 단계와 DM05에는 `node`와 Playwright(`frontend.md` 가정 A-ENV-1, `PLAYWRIGHT_PATH`)가 더 필요하다. 없으면 그 검사는 `skip`, `--strict`에서는 실패 |
| 환경 변수 | `VERIFY_TAG`(기본 `verify-<git 짧은 SHA>`), `VERIFY_DEMO_WALL_S`(120), `VERIFY_DEMO_PORT`(18001), `VERIFY_HOST_PORT`(18000). 그대로 넘기는 것: `EXTRA_CA_FILE`, `PYTHON_IMAGE`, `NODE_IMAGE`, `PLAYWRIGHT_PATH`, `CHECK_PYTHON` |
| 결과물 `--out DIR` | 기본 `mktemp -d "${TMPDIR:-/tmp}/kiwoom-agent-verify.XXXXXX"`(저장소 밖 — 빌드 컨텍스트와 `git status`를 더럽히지 않는다). `summary.txt`(결과 줄), `versions.txt`(docker·compose·buildx 버전, 이미지 id, 기반 이미지 digest, SQLite 버전), `demo.log`, `stack.log`, `export/reports/<거래일>/…`, `shots/*.png` |
| 출력·종료 코드 | 2.4절 3·4번. 한 검사가 실패해도 같은 단계의 나머지를 계속하고, 다음 단계는 앞 단계가 전부 `ok`일 때만 시작한다(`build`가 실패하면 뒤는 `skip`) |
| 격리 | 프로젝트 `kiwoom-agent-verify-demo`(시연)와 `kiwoom-agent-verify`(스택)만 쓴다. 모든 Compose 호출에 `--env-file /dev/null`을 준다(저장소의 `.env`가 보간에 섞이지 않는다 [검증]). 운영 `.env`·`.env.api`를 읽지 않고, 프로젝트 `kiwoom-agent`와 그 볼륨을 건드리지 않고, 포트는 루프백에만 연다 |
| 비밀 | 스택 단계의 대시보드 비밀번호와 세션 비밀은 실행마다 새로 만든다. `mktemp -d`(0700) 안의 `0600` 파일에만 있고 명령줄 인자·출력·결과물에 넣지 않는다 |
| 정리 | `trap`으로 항상: 두 프로젝트의 `down --remove-orphans`(스택은 `-v`), `docker volume rm kiwoom-agent-verify-data kiwoom-agent-verify-state`(없으면 무시 — 동작 B9), 킷 시험 이미지 `kiwoom-agent:<태그>-kitprobe` 삭제, 비밀 디렉터리 삭제. `kiwoom-agent:<태그>`와 `kiwoom-agent-test:<태그>`는 남긴다. `--keep`이면 아무것도 지우지 않고 지우는 명령을 찍는다. `stack`은 시작할 때도 스택 프로젝트를 한 번 지운다(앞선 `--keep`이나 강제 종료가 남긴 원장에는 시뮬레이터 trader를 다시 띄울 수 없다 — `ops.md` 10.1절) |

Compose 호출의 두 모양(스크립트 안의 함수):

```bash
dcd() { docker compose --env-file /dev/null -p kiwoom-agent-verify-demo -f compose.yaml "$@"; }
dcs() { VERIFY_ENV_DIR="$envdir" VERIFY_HOST_PORT="$VERIFY_HOST_PORT" \
        docker compose --env-file /dev/null -p kiwoom-agent-verify -f compose.yaml -f deploy/compose.verify.yaml "$@"; }
py()  { docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true \
        --tmpfs /tmp --entrypoint python "kiwoom-agent:$tag" "$@"; }      # 이미지 안의 파이썬(JSON 파싱, 해시 생성)
```

### 11.2 준비 (단계 `demo`·`stack` 앞에서 한 번)

1. `tag`, `sha`를 정하고 `IMAGE_TAG="$tag"`를 export한다. `demo`·`stack`만 골랐는데 이미지가 없으면 종료 2(`build` 단계를 먼저).
2. `envdir=$(mktemp -d)`; 비밀번호 = `py -c "import secrets; print(secrets.token_urlsafe(24))"`, 세션 비밀 = 같은 방식으로 48바이트, 해시 = 비밀번호를 **표준 입력**으로 넘겨 `py -c "import sys; from kiwoom_agent.api.auth import hash_password; print(hash_password(sys.stdin.readline().rstrip('\n')))"`.
3. `"$envdir/trader.env"`:
   ```
   KIWOOM_ENV=sim
   TRADING_MODE=live
   SIM_CLOCK=scaled
   LLM_MODE=rules
   ```
   `"$envdir/api.env"`:
   ```
   KIWOOM_ENV=sim
   TRADING_MODE=live
   DASHBOARD_ADMIN_USERNAME=verify
   DASHBOARD_PASSWORD_HASH='<해시>'
   DASHBOARD_SESSION_SECRET=<세션 비밀>
   API_ALLOWED_ORIGINS=http://127.0.0.1:<VERIFY_HOST_PORT>
   ```
   `KIWOOM_ENV=sim`의 trader는 프로세스 안의 시뮬레이터에 붙고(`simulator.md` 13절의 기본 배선) `SIM_CLOCK=scaled`로 실제 두 프로세스 구성에서 돈다(`trader` 명령은 가상 시계를 거부한다) [가정 O-5]. 키·토큰이 없으므로 브로커·LLM·Telegram에 닿지 않는다(검사 E13이 강제).

### 11.3 검사

| id | 검사 | 통과 기준 | 제한 시간 |
|---|---|---|---|
| **static** | | | |
| ST01 | `deploy/check.sh --strict` | 종료 0 | 180초 |
| **web** | | | |
| WB01 | `npm --prefix web run e2e`(픽스처 대상, `frontend.md` 11.6절) | 종료 0, `FAIL` 줄 없음, S1~S12 | 300초 |
| **build** | | | |
| BD01 | `deploy/build.sh --test --tag "$tag"` | 종료 0, 마지막 줄 `IMAGE_TAG=$tag`, 두 이미지가 있다 | 1,800초 |
| BD02 | `docker run --rm --network none --entrypoint node "${NODE_IMAGE:-node:22-slim}" -p process.versions.node` | 22.22.2 이상(`web/package.json`의 `engines`, `frontend.md` 가정 A-DP-1) | 30초 |
| BD03 | 킷 경로(양성): 임시 디렉터리에 `facade.py`와 `requirements.txt`(빈 파일)를 두고 `docker buildx build -f deploy/Dockerfile --target runtime --build-arg WITH_KIT=1 --build-context kit=<임시> -t kiwoom-agent:$tag-kitprobe .`(BD01과 같은 `--build-arg`·`--secret`) | 종료 0, 그 이미지에 `/app/kit/facade.py`와 `/app/kit/.resolved.txt`가 있다 | 600초 |
| BD04 | 킷 경로(음성): 같은 임시 디렉터리에 `.env`를 더해 다시 빌드 | 종료 ≠ 0, 출력에 `kit: .env` | 300초 |
| **image** | | | |
| IM01 | `docker image inspect kiwoom-agent:$tag` | 불변식 I1·I2(3.3절). `APP_GIT_SHA=$sha` | — |
| IM02 | `docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true --tmpfs /tmp kiwoom-agent:$tag --help` | 종료 0 (I7) | 30초 |
| IM03 | `py -c <탐침>` | I3·I4·I5·I6: SQLite ≥ 3.46.1, `/app/web/dist/index.html`, `/data`·`/state`의 소유·권한, `/app` 쓰기 불가, `sim/scenarios/normal_day.toml`·`demo_day.toml`, `storage/migrations/0001_initial.sql`, `storage/seeds/*.json` 1개 이상, `/run/secrets` 없음, `shutil.which("uv")`·`which("node")`가 `None` | 30초 |
| IM04 | `docker history --no-trunc --format '{{.CreatedBy}}' kiwoom-agent:$tag` | `EXTRA_CA_FILE`의 값과 호스트의 `*_proxy` 환경 변수 값이 한 번도 나오지 않는다(I8). 건수만 찍는다 | — |
| IM05 | `docker run --rm --network none --read-only --tmpfs /tmp kiwoom-agent:$tag admin env-example`의 출력 | 체크아웃의 `.env.example`과 바이트 단위로 같다(이미지의 core = 체크아웃의 core) | 30초 |
| IM06 | 이미지 크기 | 700 MB 이하. 넘으면 `WARN` | — |
| **tests** | | | |
| TS01 | `docker run --rm --network none kiwoom-agent-test:$tag lint types unit contract` | 종료 0 (연구 색인 C17) | 900초 |
| TS02 | 테스트 이미지와 런타임 이미지의 `sqlite3.sqlite_version` | 같다 | 30초 |
| **demo** | 환경: `DEMO_SCENARIO=demo_day DEMO_WALL_S=$VERIFY_DEMO_WALL_S DEMO_HOST_PORT=$VERIFY_DEMO_PORT` | | |
| DM01 | `dcd --profile demo up -d --wait --wait-timeout 120 demo` | 종료 0(자격 증명·env 파일 없이 healthy — 완료의 정의 (5)). 프로젝트의 컨테이너가 demo 하나뿐이고 이름 볼륨이 없다 | 150초 |
| DM02 | `docker inspect`의 `NetworkSettings.Ports` | `8001/tcp`의 `HostIp`가 `127.0.0.1`뿐 | — |
| DM03 | `curl -fsS` `/healthz`, `/readyz`, `/` | 200 셋. `/readyz`의 `profile == "sim-live"`. `/`의 본문에 `id="root"`, 응답 헤더 `content-security-policy`에 `default-src 'self'` | 10초씩 |
| DM04 | `curl -fsS /api/meta \| py -c …` | `build_id == $sha`, `profile == "sim-live"`, `contract_version`이 비어 있지 않다 | 10초 |
| DM05 | 기동 후 `0.5 × VERIFY_DEMO_WALL_S + 10`초가 지나면(첫 왕복이 끝난 뒤 — `simulator.md` 16.4절) `(cd web && SMOKE_TARGET=real SMOKE_USER=demo SMOKE_PASSWORD=kiwoom-demo node e2e/smoke.cjs http://127.0.0.1:$VERIFY_DEMO_PORT)` | 종료 0, `FAIL` 줄 없음(S1~S6, S11, S12). `web/e2e/shots/*.png`를 `shots/`로 복사, 1장 이상 | 300초 |
| DM06 | 하루의 끝 기다리기: 2초마다 `dcd exec -T demo sh -c 'DATA_DIR="$(ls -d /data/sim-live/run-* \| head -n 1)" python -m kiwoom_agent.app.healthcheck trader'` | 한 번 이상 0이었다가 1이 된다. 그때 같은 명령의 `api`는 0 (7.3절) | `VERIFY_DEMO_WALL_S + 120`초 |
| DM07 | 7.4절의 내보내기와 `tar` | `export` 종료 0. `export/reports/<거래일>/`에 `report.md`, `rationale.md`, `orders.csv`, `fills.csv`, `decisions.csv`가 있고 비어 있지 않다. `orders.csv`가 2줄 이상(`notify_reporting.md` 6.2.2절) | 120초 |
| DM08 | `dcd stop demo`(유예는 서비스의 60초) | 60초 안에 끝나고 `State.ExitCode == 0`, `State.OOMKilled == false`. 0은 `DayReport.ok`(아키텍처 14절의 하루 불변식 I1~I14 — 3.3절의 이미지 불변식과 다른 것, 왕복 1건 이상, 깨끗한 종료)와 같은 뜻이다 | 75초 |
| DM09 | `dcd logs --no-color demo > demo.log` | 파일이 비어 있지 않다 | — |
| **stack** | | | |
| SK01 | 6.4절 P05·P07과 같은 파이프를 `dcs`로: 보간 경고를 파일로 받아 건수를 세고, 해석된 JSON을 이미지 안의 `compose_check.py env - --warnings <건수> --offline`에 넘긴다 | `FAIL` 0건 | 60초 |
| SK02 | `dcs up -d --wait --wait-timeout 300` | 종료 0. `migrate`의 종료 코드 0, trader·api `healthy` | 330초 |
| SK03 | `curl` `/readyz`, `/api/meta`(포트 `VERIFY_HOST_PORT`) | 200, `profile == "sim-live"`, `build_id == $sha` | 10초씩 |
| SK04 | 로그인 왕복: 본문 JSON을 `py`로 `0600` 파일에 만들고 `curl -c jar -H "Origin: http://127.0.0.1:$VERIFY_HOST_PORT" -H 'Content-Type: application/json' --data-binary @본문 …/api/auth/login` → `curl -b jar …/api/auth/session` | 200 둘, `username == "verify"`. 틀린 비밀번호 한 번은 401. **작은따옴표로 쓴 해시가 Compose를 지나 온전하다는 증명**(동작 B5) | 30초 |
| SK05 | 두 번째 trader: `dcs run --rm --no-deps trader` | 30초 안에 종료 코드 75(`EXIT_LOCKED`, F52 — 동작 B12). 첫 trader는 여전히 `healthy` | 60초 |
| SK06 | `dcs stop trader` → `dcs stop api` | trader 45초·api 15초 안에 끝나고 둘 다 `ExitCode == 0`, `OOMKilled == false`(완료의 정의의 "유예 안 SIGTERM 종료 코드 0") | 60초, 30초 |
| SK07 | `dcs --profile tools run --rm cli-broker backup` → `dcs --profile tools run --rm --entrypoint sh cli-broker -c 'cd /data/sim-live/backups && sha256sum -c ledger-*.sqlite3.sha256'` | 종료 0 둘 | 120초 |
| SK08 | 백업 파일 이름을 `ls`로 읽어 `dcs --profile tools run --rm cli-broker restore <그 경로>` | 종료 0 | 120초 |
| SK09 | `dcs up -d --wait --wait-timeout 300` → `curl -b jar …/api/auth/session` | 종료 0, `healthy`. 세션 조회는 401(복원이 세션을 폐기했다 — `storage.md` 8.4절 7단계). 거래 상태는 보지 않는다: 시뮬레이터의 계좌는 메모리에만 있어서, 다시 뜬 trader는 healthy이면서 `HALTED(reconcile_mismatch)`일 수 있다 [가정 O-5] | 330초 |
| SK10 | `dcs logs --no-color > stack.log` → `grep -c -F -f <비밀 두 줄 파일> stack.log` | 0건(비밀이 로그에 없다) | — |

구현 메모:

1. JSON은 `py -c "import json,sys; d=json.load(sys.stdin); …"`로 읽는다(호스트에 `jq`·파이썬을 요구하지 않는다). 시각 측정은 `date +%s`.
2. 종료 코드는 `docker inspect -f '{{.State.ExitCode}} {{.State.OOMKilled}}' "$(dcs ps -aq trader)"`처럼 컨테이너 id로 읽는다(이름을 가정하지 않는다).
3. DM05는 저장소의 `web/`(node 의존성 설치됨)에서 호스트의 node로 돈다. 브라우저의 `Origin`은 `http://127.0.0.1:$VERIFY_DEMO_PORT`이고 `demo` 서비스의 `API_ALLOWED_ORIGINS`가 같은 포트로 보간된다(4.1절).
4. SK05의 `run`은 포트를 게시하지 않고 `--no-deps`로 `migrate`를 다시 돌리지 않는다.
5. `web` 단계와 DM05를 건너뛰는 표준 방법: `--skip web`은 단계 전체, DM05는 node가 없으면 스스로 `skip`. 릴리스 판정은 `--strict`로만 한다.

### 11.4 실패했을 때

| 증상 | 볼 것 |
|---|---|
| DM01이 시간 초과 | `dcd logs demo`. 종료 코드 78이면 `demo` 서비스의 환경(S13), 1이면 `sim day`의 `problems` |
| DM06이 "한 번도 0이 아님" | trader가 시작하지 못했다. `demo.log`의 시작 단계 오류 |
| DM08의 종료 코드 1 | `demo.log` 끝의 `DayReport` 요약: 불변식 위반, 왕복 0건, 종료 불량 중 하나다. 시나리오(`simulator.md` 16.4절)나 그 불변식의 주인에게 넘긴다 |
| DM08의 종료 코드 137 | 60초 안에 못 끝냈다(`ops.md` 9.3절의 api 종료 순서) 또는 OOM(`OOMKilled`) |
| SK04의 401 | `api.env`의 해시가 잘렸다(작은따옴표), 또는 `hash_password`와 `verify_password`의 불일치 |
| SK05가 75가 아님 | `runtime/lock.py`·`lifecycle` 1단계(`ops.md`). **릴리스 차단** — 원장에 쓰는 프로세스가 둘이 될 수 있다 |
| SK06의 137·124 | 종료 예산(F48). `ops.md` 9.3절의 단계별 로그 |
| 정리가 끝나지 않고 죽었을 때 | `docker compose --env-file /dev/null -p kiwoom-agent-verify -f compose.yaml down -v --remove-orphans`(덮어쓰기 파일 없이도 프로젝트 이름으로 지워진다), 시연 프로젝트도 같은 식으로, 그리고 볼륨 둘을 이름으로 |

## 12. 릴리스 절차

저장소에 CI 파일을 가진 패키지는 없다. 나중에 CI를 두면 아래 2~4를 그대로 감싼다.

| # | 명령 | 비고 |
|---|---|---|
| 1 | `git status --porcelain`이 비어 있는 릴리스 커밋 | 아니면 태그에 `-dirty`가 붙는다 |
| 2 | `npm --prefix web ci` → `npm --prefix web/tools/openapi-gen ci --no-audit --no-fund` | 둘째 줄이 없으면 3번의 `--strict` 검사가 `check:drift`에서 실패한다(`frontend.md` 3.2절, 가정 A-DP-2) |
| 3 | `scripts/check.sh --strict all` | `testing.md` 3.5절 |
| 4 | `scripts/verify_release.sh --strict --out <결과 폴더>` | 종료 0 |
| 5 | 결과 폴더 보관: `export/`(설계서·발표의 판단 근거와 표), `shots/`(대시보드 화면), `versions.txt`. 커밋에 태그 | 완료의 정의 (3)·(4) |
| 6 | VM 반영: 10.6절. 기본은 VM에서 같은 커밋을 빌드한다(아키텍처 15.4절) | 기반 이미지를 검증 때와 같게 하려면 `versions.txt`의 digest를 `.env`의 `PYTHON_IMAGE=python@sha256:…`, `NODE_IMAGE=node@sha256:…`로 준다 |

VM이 레지스트리에 닿지 못하거나 검증한 이미지를 **그대로** 쓰고 싶을 때의 대안: `docker save kiwoom-agent:<태그> | gzip | ssh <계정>@<VM> 'gunzip | docker load'` 뒤 `.env`의 `IMAGE_TAG=<태그>`. `pull_policy: never`라 그대로 쓰인다.

## 13. 실패 처리

W4-05·W5-05의 파일은 원장에 쓰지 않으므로 여기의 실패는 전부 "뜨지 않는다" 또는 "닫힌 채 멈춘다"로 끝난다. 프로세스 안쪽의 대응은 아키텍처 16절과 `ops.md` 11절의 것이고, 이 표는 컨테이너 층에서의 감지와 조치다.

### 13.1 종료 코드와 재시작 정책

`restart: unless-stopped`는 종료 코드를 가리지 않고 다시 띄운다(운영자가 `stop`한 경우만 예외). 간격은 Docker의 지수 백오프(100 ms에서 두 배씩, 최대 1분, 10초 이상 살아 있으면 초기화)다. 코드의 뜻은 `core/about.py`와 `ops.md` 9.4절이 정한다. 아래는 trader 컨테이너에서의 결과다.

| 코드 | 일어나는 일 | 운영자 |
|---|---|---|
| 0, 124 | `stop`으로 끝났으면 멈춘 채 둔다(124 = 종료 예산 초과 F48 — 다음 시작은 복구 단계). 스스로 끝났으면 다시 뜬다 | 124면 로그의 단계별 시간 |
| 1, 70 | 다시 뜬다 → 복구 단계(F45), 반복되면 안전 모드(F46). 70은 워치독(F47)이거나 프로세스가 스스로 포기한 것이다: 필수 태스크의 반복 사망, 시작 12~14단계의 반복 실패, 도는 중에 드러난 계좌 불일치(`ops.md` 9.4절) | 로그, 자원(4.3절), 디스크 |
| 75 | 다시 뜨고 또 75 — 다른 trader나 락을 쥔 도구 명령이 살아 있는 동안 반복(F52) | 중복 실행을 찾아 멈춘다(`docker ps`) |
| 78 | 원장을 열기 전에 끝나므로 F46의 계수에 들지 않고 **백오프로 무한 반복**한다(F51) | `docker compose ps`의 `Restarting (78)` → `docker compose stop trader` → `deploy/preflight.sh`, 필요하면 `docker compose run --rm migrate` |
| 137 | SIGKILL: 유예 초과 또는 OOM(`State.OOMKilled`로 구분). 다시 뜬다(F45) | OOM이면 4.3절의 한도와 `dmesg` |
| 143 | 신호 처리기 없이 SIGTERM으로 죽었다. 나오면 안 된다(2.1절) | 엔트리포인트를 셸로 감싸지 않았는지(S10) |

`migrate`(`restart: "no"`)가 0이 아니면 trader·api는 시작하지 않는다(`service_completed_successfully`) — 의도한 닫힌 실패다(api가 `Created`로 남는 경우는 13.2절 D10).

### 13.2 실패 표

| # | 실패 | 감지 | 대응 | 아키텍처 |
|---|---|---|---|---|
| D01 | 기반 이미지를 받지 못한다(받기 제한, 망) | `build.sh`가 `FROM` 해석에서 실패 | 미리 받아 둔 태그나 미러를 `PYTHON_IMAGE`·`NODE_IMAGE`로 준다. 돌고 있는 컨테이너는 영향 없다 | — |
| D02 | 빌드 중 TLS 검증 실패(TLS를 다시 종단하는 프록시) | `npm ci`·`pip`·`uv`의 인증서 오류 | `EXTRA_CA_FILE`을 주고 다시(4.4절). 검증을 끄는 옵션은 쓰지 않는다 | — |
| D03 | 잠금 파일이 `pyproject.toml`·`package.json`과 어긋남 | `uv sync --locked` 또는 `npm ci`가 실패 | 체크아웃에서 잠금을 다시 만들어 커밋(W0-06·W1-07의 파일). 이미지에서 고치지 않는다 | — |
| D04 | 킷 빌드 실패: `.env` 포함, `*.py` 없음, 의존성 충돌 | `kit:` 메시지 또는 `uv pip install`의 해석 오류 | 8절의 표. 킷 없는 이미지는 그대로 쓸 수 있다 | F61(실행 중 킷 예외) |
| D05 | env 파일이 없다, 권한이 넓다, git에 잡힌다 | `preflight.sh` P01~P03. 그냥 띄우면 trader·api가 78 | 5.4절 | F51 |
| D06 | 해시가 잘렸다(따옴표 없음·큰따옴표) | P05·E06(보간 경고 건수), E02("`$` 보간 의심"), 띄우면 api가 78 | 작은따옴표로 고친다 | — |
| D07 | 비밀이 다른 파일에 있다(브로커 키가 `.env.api`에 등) | **E05만 잡는다.** 프로세스는 남의 설정 이름을 조용히 무시한다 | 옮기고, 노출됐다고 보고 키를 재발급한다(아키텍처 19.3절) | — |
| D08 | 두 파일의 ★ 공통 설정이 다르다 | E04. 띄우면 api가 다른 프로필의 원장을 찾아 `/readyz` 503 또는 78 | 같게 고친다 | F51 |
| D09 | 이미지가 없다, 태그 오타 | P04. `up`이 `migrate`를 빌드하려 들거나(`build:`가 있다) 나머지에서 `No such image` | `IMAGE_TAG`를 고치거나 `deploy/build.sh` | — |
| D10 | `migrate` 실패: 78(프로필·더 새로운 원장), 75(trader가 돌고 있음 — 동작 B1) | `up`의 `didn't complete successfully: exit N` | 78은 `docker compose logs migrate`의 사유대로(되돌리는 중이면 10.6절 R4). 75는 trader가 살아 있다는 뜻이다: 돌던 컨테이너는 그대로지만 **구성이 바뀐 api는 `Created`로 남는다**(`docker compose ps -a`) → `docker compose up -d --wait --no-deps api`. 스키마·이미지를 바꾸는 중이었다면 10.6절 순서(먼저 멈춘다) | F51, F52 |
| D11 | 볼륨의 소유가 틀렸다(다른 이미지·root로 먼저 만든 볼륨) | `migrate`·trader의 `PermissionError`, 종료 1 | 컨테이너를 멈추고 `docker run --rm --network none -u 0:0 -v kiwoom-agent-data:/data --entrypoint chown kiwoom-agent:<태그> -R 10001:10001 /data`(state도 같은 식). 볼륨을 지우지 않는다 | — |
| D12 | 읽기 전용 루트에 쓰려는 코드(라이브러리 캐시, 킷) | `OSError: [Errno 30]` | 경로를 `/tmp`·`/data`·`/state`로. `read_only`를 끄지 않는다 | F61 |
| D13 | 포트 충돌(`HOST_PORT`, 8001) | `up`의 `address already in use` | `.env`의 `HOST_PORT`, 시연은 `DEMO_HOST_PORT`(출처도 함께 바뀐다). 운영 api의 출처는 `API_ALLOWED_ORIGINS`로 맞춘다(E08) | — |
| D14 | trader가 unhealthy인데 살아 있다 | `docker compose ps`. Docker는 재시작하지 않는다(4.6절) | 보통 워치독이 먼저 끝낸다(F47). 아니면 로그를 떠 두고 `docker compose restart trader` | F47 |
| D15 | api가 죽었다·느리다 | healthcheck, 터널 접속 실패 | 재시작 정책이 다시 띄운다. trader는 영향 없다. 대시보드가 없는 동안의 조작은 Telegram | F53, F54 |
| D16 | 디스크 부족 | 앱의 `system_guard`(F50) → 진입 차단 + 알림. 호스트에서는 `df`, `docker system df` | 오래된 이미지 태그를 이름으로 지운다(10.6절), `~/offsite` 정리. 볼륨의 백업은 앱이 회전한다 | F50 |
| D17 | VM 재부팅·데몬 재시작·OOM kill | trader의 `system.unclean_shutdown_detected` | 10.8절. 반복되면 안전 모드(F46) | F45, F46 |
| D18 | 시계가 어긋났다 | 앱의 경고·진입 차단 | `chronyc makestep`, V05 | F14 |
| D19 | 고정 IP가 바뀌었다·등록되지 않았다 | `doctor`의 인증 실패, `HALTED(broker_auth)` | 포털 등록 → 재시작 → `trading.reset`(`ops.md` 12.3절) | F08 |
| D20 | `down -v`를 쳤다 | 볼륨이 없다 | VM 밖 사본에서 10.5절(먼저 `docker compose run --rm migrate`로 볼륨과 빈 원장을 만든 뒤 `restore`). 토큰은 다시 발급된다. 그 사이의 기록은 잃는다 → 대사 | 위험 K13(아키텍처 19.1절) |
| D21 | 키가 지금 원장과 다른 계좌의 것이다 | trader는 healthy인데 `KILLED(account_mismatch)`이고, 브로커를 부르는 명령이 `precondition_failed` | 계좌를 바꾼 것이면 10.9절. 키를 잘못 넣었거나 같은 계좌의 키를 다시 발급한 것이면 `ops.md` 12.3절 | F09 |
| D22 | trader가 킷을 불러올 설정인데 이미지에 킷이 없다(`--kit` 없이 다시 빌드했거나 태그만 되돌렸다) | `preflight.sh`의 E14. 그냥 띄우면 `Restarting (78)` | `deploy/build.sh --kit`의 태그를 쓰거나, 8절 주의 3대로 킷 설정을 지운다 | — |

## 14. 테스트 계획

### 14.1 W4-05 — `deploy/tests/` (실행: `deploy/check.sh`의 C03 = `pytest deploy/tests`)

`deploy/`는 파이썬 패키지가 아니고 `tests/` 밖이므로 `tests/conftest.py`(testkit 플러그인)가 읽히지 않는다. **testkit의 픽스처·가짜를 쓰지 않는다.** pytest 내장(`tmp_path`, `capsys`, `monkeypatch`)만 쓴다. `conftest.py`와 `__init__.py`를 두지 않는다. 두 테스트 파일은 같은 여섯 줄로 검사기를 경로에서 읽는다(`--import-mode=importlib`에서는 `deploy/`가 `sys.path`에 없다):

```python
_SPEC = importlib.util.spec_from_file_location("compose_check", Path(__file__).resolve().parents[1] / "compose_check.py")
assert _SPEC is not None and _SPEC.loader is not None
cc = importlib.util.module_from_spec(_SPEC)
sys.modules["compose_check"] = cc          # dataclass가 모듈을 찾는다. exec 전에 등록
_SPEC.loader.exec_module(cc)
ROOT = Path(__file__).resolve().parents[2]
```

저장소 설정이 그대로 걸린다(`filterwarnings = error`, `timeout = 60`, `--strict-markers`). 마커는 쓰지 않는다.

**스냅숏** `deploy/tests/compose.config.json`: `docker compose --env-file /dev/null --profile tools --profile demo config --no-env-resolution --format json`의 출력에서 저장소 루트 경로를 `/repo`로 바꾼 것(비밀 없음). 단위 테스트는 이 파일을 변형해서 규칙을 시험하므로 Docker 없이 돈다. 만드는 법: `deploy/check.sh --update`(스냅숏과 예시 둘을 다시 쓴다). 스냅숏은 규칙 시험의 재료일 뿐이다 — Compose 버전에 따라 출력의 모양이 달라질 수 있으므로 실제 출력과 바이트 비교를 하지 않는다. 실제 파일은 `test_real_compose_structure_clean`과 `check.sh`의 C07이 규칙으로 직접 본다.

`deploy/tests/test_compose_check.py`

| 테스트 | 단언 |
|---|---|
| `test_snapshot_is_clean` | `check_structure(스냅숏, compose_text=compose.yaml 원문)`이 빈 목록 |
| `test_structure_rule_fires[S01…S16]` | 스냅숏을 한 군데 바꾸면 **그 규칙만** `FAIL`로 나온다. 규칙마다 6.2절의 실패 조건에서 1개 이상이고 다음은 반드시 넣는다: S03 `migrate`의 `restart: unless-stopped`(4.2절의 병합 사고) · S04 api `host_ip: 0.0.0.0` · S07 고정값 `STOP_GRACE_PERIOD_S=40` · S10 `["sh","-c","kiwoom-agent trader"]` · S11 trader `environment`에 `LLM_API_KEY`, 그리고 `LANGSMITH_TRACING_V2`를 지운 것 · S12 `oom_score_adj: -500` · S15 원문에 `${APP_IMAGE:-x}` · S16 고정값 이름 `KIWOOM_ENVV` |
| `test_verify_project_shape` | 스냅숏에 검증 덮어쓰기의 효과(볼륨 이름, env 파일 이름, api 포트)를 적용하면 `project="kiwoom-agent-verify"`로는 깨끗하고 `project="kiwoom-agent"`로는 S05·S06이 난다 |
| `test_parse_duration_s` | `45s`, `1m0s`, `4m0s`, `1h0m0s`, `500ms`의 값. `45`, `1 m`, 빈 문자열은 `ValueError` |
| `test_unescape_and_service_environment` | `$$` → `$`. 값이 `None`인 키는 빠진다. demo의 해시가 `DEMO_PASSWORD_HASH`와 같다. 없는 서비스는 `KeyError` |
| `test_interpolation_names` | `${A}`, `${B:-x}`, `${C:?m}`, `$$D`, `$${E}` → `{A, B, C}` |
| `test_render_snapshot` | 문자열 값 속의 root가 `/repo`로 바뀌고 키가 정렬된다. 두 번 돌려도 같다 |
| `test_env_clean_sample` | `render_sample_env(host_port=8000)`의 값을 서비스별 `environment`에 넣은 구성에서 `check_environment(…, offline=True)`가 빈 목록 |
| `test_env_rule_fires[E01…E14]` | 위 구성을 한 군데 바꾸면 그 규칙이 나온다. 규칙마다 1개 이상이고 다음은 반드시 넣는다: E01 `KIWOOM_ENV=mock`에 키 없음(설정 **이름**을 댄다) · E02 api 해시가 `scrypt$32768$8$1`("보간 의심") · E04 두 쪽의 `LOG_LEVEL`이 다름(`INFO`와 `info`는 같다) · E05 api 쪽의 `TELEGRAM_BOT_TOKEN`과 별칭 `APP_KEY`(`api`·`migrate`·`cli` 각각), trader 쪽의 `DASHBOARD_SESSION_SECRET` · E06 `interpolation_warnings=2` → "2건" · E07 `DEMO_PASSWORD_HASH`(`FAIL`)와 빈 해시(`WARN`뿐) · E09 `SIM_CLOCK` 없음(`scaled`면 없다) · E12 `KIWOOM_ENVV`(`FAIL`, E01과 겹쳐 나오지 않는다)와 `KIT_PATH=/elsewhere`(`WARN`) · E13은 `offline=False`에서 나오지 않는다 · E14 `KIWOOM_ENV=mock`·`KIWOOM_BROKER_IMPL=kit`·`KIT_FACADE=x:y`와 `LLM_PROVIDER=kit`·`KIT_AGENT=x:y`(`LLM_MODE=rules`인 채로) 각각: `kit_present=False`면 나오고 `True`·`None`이면 나오지 않는다. `KIT_FACADE`만 남은 것은 나오지 않는다 |
| `test_findings_never_contain_values` | 모든 비밀과 몇몇 일반 설정의 값에 표식 문자열을 넣고 여러 규칙을 터뜨린다. 어떤 `Finding.line()`에도, `main`의 stdout·stderr에도 표식이 없다 |
| `test_findings_sorted` | 같은 입력에 같은 순서(`level`, `rule`, `service`) |
| `test_main_exit_codes` | 깨끗하면 0, `FAIL`이 있으면 1(`--kit-dir`에 빈 폴더를 준 E14 포함. `x.py`가 있으면 0), JSON이 아니거나 파일이 없거나 모드가 틀리면 2. 마지막 줄이 요약 형식 |
| `test_dockerfile_real_file_clean` | `check_dockerfile(deploy/Dockerfile 원문)`이 빈 목록 |
| `test_dockerfile_rule_fires[K01…K08]` | 원문을 한 줄 바꾸면 그 규칙이 나온다(규칙마다 1개 이상: `# syntax=` 줄, `RUN apt-get update`, 단계 이름 변경, `FROM python:3.13-slim`, `--locked` 삭제, `HEALTHCHECK` 추가, `ENV HTTPS_PROXY=x`, `id=npmrc`) |
| `test_examples_match_core` | 저장소의 두 예시가 `render_examples()`와 같다(X01·X02) |
| `test_examples_container_owned_commented` | `CONTAINER_OWNED`의 이름이 활성 줄에 없다(X03). 그 밖의 활성 이름 집합은 `render_env_example(모델)`의 것과 같다. trader 예시에 `DASHBOARD_`가, api 예시에 trader 비밀이 없다 |
| `test_sample_env_loads` | `render_sample_env()`의 두 텍스트를 읽어(작은따옴표를 뗀다) `TraderSettings`·`ApiSettings`가 받는다. trader의 `clock_kind`가 `SCALED` |
| `test_public_hashes_match_passwords` | `DEMO_PASSWORD`·`"deploy-check"`와 상수의 salt로 `hashlib.scrypt(…, maxmem=128 MiB)`를 다시 계산하면 상수와 같다(`api` 패키지를 import하지 않는다) |

`deploy/tests/test_deploy_files.py`

| 테스트 | 단언 |
|---|---|
| `test_compose_yaml_raw_rules` | 탭 문자 없음 · `sh -c` 없음 · 원문의 보간 이름 집합이 2.3절의 표와 **같다** · demo 해시 리터럴이 `DEMO_PASSWORD_HASH`의 `$`를 `$$`로 바꾼 것 · `STOP_GRACE_PERIOD_S: "45"`와 `stop_grace_period: 45s`가 함께 있다 |
| `test_overlays_shape` | `deploy/compose.verify.yaml`에 다섯 서비스의 `env_file: !override`와 api의 `ports: !override`, 볼륨 이름 둘. `deploy/compose.ca.yaml`의 보간 이름은 `EXTRA_CA_FILE`뿐, 비밀 id는 `extra_ca`뿐 |
| `test_scripts_shape` | `deploy/build.sh`·`check.sh`·`preflight.sh`가 실행 가능, 첫 줄 `#!/usr/bin/env bash`, `set -euo pipefail` 포함, `prune`·`down -v`·`--no-cache`·`docker kill`·`config --format json >` 없음, `bash -n` 통과 |
| `test_verify_release_list` | `scripts/verify_release.sh`가 있으면: 위와 같은 모양 검사(단 `down -v`는 `kiwoom-agent-verify`와 같은 줄에서만 허용) + `--list`의 검사 id 집합이 11.3절의 것(ST01, WB01, BD01~BD04, IM01~IM06, TS01~TS02, DM01~DM09, SK01~SK10)과 같다. 없으면 `skip`(W5-05 전) |
| `test_snapshot_names_match_compose_yaml` | 스냅숏의 서비스 이름 집합과 볼륨 이름이 `compose.yaml` 원문에 있는 것과 같다(스냅숏이 낡았는지의 약한 검사) |
| `test_real_compose_structure_clean` | (Docker가 있을 때만, 없으면 `skip`) 실제 `config --no-env-resolution` 출력으로 `check_structure(…, compose_text=원문)`이 빈 목록 |
| `test_real_configs_quiet` | (Docker) 기본과 CA 덮어쓰기(`EXTRA_CA_FILE=/dev/null`)의 `config -q`가 0 |
| `test_real_verify_overlay_clean` | (Docker) `sample-env`를 `tmp_path`에 쓰고 검증 덮어쓰기의 해석 출력으로 `check_structure(project="kiwoom-agent-verify")`와 `check_environment(offline=True)`가 빈 목록 — 작은따옴표 해시가 Compose를 지나 온전하다 |

Docker를 쓰는 테스트는 `docker compose config`만 부른다(컨테이너·네트워크·빌드 없음).

### 14.2 W5-05

W5-05에는 파이썬 패키지 코드가 없다. 검사는 스크립트 자신이다.

| 대상 | 검사 | 어디서 |
|---|---|---|
| `scripts/verify_release.sh`의 모양과 id 목록 | `test_verify_release_list`(14.1절) | `deploy/check.sh` |
| 검사 ST01~SK10 | 11.3절의 통과 기준 | `scripts/verify_release.sh --strict` |
| `demo_day.toml` | `tests/unit/sim/test_scenarios_bundled.py`, `test_demo_day_story`(`simulator.md` 18.5절 — W3-03의 파일이 이 TOML을 읽는다) | `scripts/check.sh sim` |
| `web/e2e/**` | S1~S12(`frontend.md` 11.6절) | WB01, DM05 |

testkit에 요구하는 것: 없다.

## 15. 패키지 표

| | W4-05 배포 | W5-05 릴리스 |
|---|---|---|
| 종류 | infra | tests |
| 파일(부록 A의 범위 안) | `compose.yaml`, `deploy/Dockerfile`, `deploy/compose.ca.yaml`, `deploy/compose.verify.yaml`, `deploy/env.example`, `deploy/env.api.example`, `deploy/compose_check.py`, `deploy/build.sh`, `deploy/check.sh`, `deploy/preflight.sh`, `deploy/tests/test_compose_check.py`, `deploy/tests/test_deploy_files.py`, `deploy/tests/compose.config.json` | (a) `src/kiwoom_agent/sim/scenarios/demo_day.toml`(`simulator.md` 16.4절), `web/e2e/**`(`frontend.md` 11.6절) → (b) `scripts/verify_release.sh`(이 문서) |
| critical | **예** — 비밀의 서비스별 분리, 대시보드 포트의 노출 범위, 토큰 캐시 볼륨, 종료 유예(주문 정리 시간)를 정한다 | 아니오 — 운영 자격·볼륨에 닿지 않는다(11.1절의 격리). 단 SK05(이중 실행)·SK06(종료 코드)이 깨지면 릴리스를 막는다 |
| 크기(생성물·테스트 제외) | 약 1,165줄(부록 A의 어림 1,150에 E14가 더해졌다): `compose_check.py` 570, `compose.yaml` 200, `Dockerfile` 115, `check.sh` 90, `preflight.sh` 80, `build.sh` 70, 덮어쓰기 40 | 약 1,090줄: `verify_release.sh` 430, `web/e2e/**` 600, `demo_day.toml` 60 |
| 나누는 자리 | ① `compose.yaml`, `deploy/Dockerfile`, 덮어쓰기 둘, `build.sh` → ② `compose_check.py`, `deploy/tests/**`, `check.sh`, `preflight.sh`, 예시 둘(②가 ①을 입력으로 쓴다) | 병행하지 않는다: `demo_day.toml` → `web/e2e/**`(픽스처 녹화와 실제 대상 스모크가 `demo_day`를 돌린다) → `verify_release.sh`(WB01·DM05가 `web/e2e/**`를 부른다). 둘이 나누면 첫째가 (a) 전부, 둘째가 (b)다. 둘째는 `--list`와 `bash -n`까지 먼저 쓸 수 있다 |
| 앞 웨이브 의존 | core, W0-06(`pyproject.toml`, `uv.lock`, `.dockerignore`, `scripts/check.sh`, `kit/.gitkeep`), W1-07(`web/package.json`, `package-lock.json`, `npm run build`), W3-03(`normal_day.toml`) | (a) W2-22, W2-23, W3-03, W3-19, W3-20, W4-03, W4-04 / (b) (a)와 W4-05(그 앞의 W4-01, W4-02 포함), W3-17(DM07의 `export` 묶음), W1-07, W0-06, core |
| 같은 웨이브에서 필요한 것 | W4-01: `python -m kiwoom_agent.app.healthcheck trader\|api` · W4-02: SIGTERM → `EXIT_OK`, 종료 코드 70·75·78·124(`app/lifecycle.py`) · W4-03: 콘솔 스크립트 `kiwoom-agent`(`kiwoom_agent.app.cli:main`)의 `migrate`, `trader`, `api`, `sim day`, `doctor`, `export`, `backup`, `restore`, `calendar import`, `admin hash-password`, `admin env-example` · W4-04: `kiwoom_agent.app.simday`(`cli`, `SIM_PRESET`, `new_run_dir`의 배치) | (b)에 W5-01의 `tests/contract/**`(TS01). 수용은 W5-01~W5-04가 끝난 뒤에 돌린다 |

**수용 검사** — 실제 브로커·LLM·Telegram 없이 돈다.

| 패키지 | # | 검사 |
|---|---|---|
| W4-05 | A1 | `deploy/check.sh --strict`가 0 |
| | A2 | `deploy/build.sh --test` 성공 → `docker run --rm --network none kiwoom-agent-test:<태그> lint types unit`가 0. `contract`는 `tests/contract/`를 만드는 W5-01 뒤의 릴리스 검사 TS01에서만 준다(그 전에는 종료 코드 2). 다른 패키지의 파일 때문에만 실패하면 같은 이미지에서 `--list`와 `guards`가 0인 것을 보이고, 실패한 파일을 `docs/modules/W4-05.md`에 적는다(전체는 웨이브 끝의 합동 관문이 본다 — `testing.md` 3.5절) |
| | A3 | 3.3절 불변식 I1~I8(IM01~IM05의 명령을 손으로, 또는 W5-05가 있으면 `scripts/verify_release.sh --only image`) |
| | A4 | `DEMO_SCENARIO=normal_day DEMO_WALL_S=60 docker compose --env-file /dev/null -p kiwoom-agent-demo --profile demo up -d --wait demo`가 env 파일 없이 0 → `/readyz` 200 → 하루가 끝난 뒤(7.3절) `stop`의 종료 코드 0 → `down` |
| | A5 | `python deploy/compose_check.py sample-env <임시>` → 검증 덮어쓰기로 `up -d --wait`가 0(trader·api healthy) → `stop trader`가 45초 안에 종료 코드 0, `stop api`가 15초 안에 0 → `down -v`(프로젝트 `kiwoom-agent-verify`) |
| | A6 | 킷 경로: 11.3절 BD03·BD04의 명령 |
| | A7 | `docs/modules/W4-05.md` |
| W5-05 | B1 | `bash -n scripts/verify_release.sh`, `--list`가 0(Docker 없이), `deploy/check.sh`의 `test_verify_release_list` 통과 |
| | B2 | (a)의 수용: `npm --prefix web run e2e`(픽스처)가 S1~S12 통과 |
| | B3 | (a)의 수용(B2보다 먼저): `scripts/check.sh sim`, `kiwoom-agent sim day --scenario demo_day --json`의 `ok == true`(`simulator.md` 19절) |
| | B4 | `scripts/verify_release.sh --strict --out <폴더>`가 0. 폴더에 `export/reports/<거래일>/`의 다섯 파일과 `shots/`의 PNG |
| | B5 | 끝난 뒤 `docker ps -a --filter name=kiwoom-agent-verify`와 `docker volume ls --filter name=kiwoom-agent-verify`가 비어 있다 |
| | B6 | `docs/modules/W5-05b.md`((a)의 노트는 `docs/modules/W5-05a.md`) |

A2~A6과 B4·B5는 Docker 데몬이 있어야 한다. 없으면 통과로 적지 않고 `docs/modules/<패키지>.md`에 "미실행"과 이유를 적는다. A2~A6은 데몬이 있는 곳에서 릴리스 검증(11절)이 다시 본다.

W5-05가 찾은 결함은 그 파일의 주인 패키지가 고친다(부록 A). `compose.yaml`·`deploy/**`의 결함은 W4-05의 것이다.

## 16. 계약 변경 요청과 남은 한계

열린 요청은 없다. 이 문서가 냈던 네 건은 모두 아키텍처(4.2, 5.6, 14.4, 15.2~15.4절)에 반영되어 지웠다. core에 건 요청은 없었다.

v1이 알고도 남기는 한계:

| 한계 | 결과 | 지금 할 수 있는 것 |
|---|---|---|
| 장이 닫혀 있는 동안 실제 LLM을 확인하는 명령이 없다(`agent.md` 14절) | 행사 당일 바꾼 제공자가 되는지는 첫 장중 사이클에서야 안다. 그때 실패해도 그 사이클은 보류이고, 연속 실패면 규칙 모델이 판단한다(청산과 손절은 모델과 상관없이 돈다) | 8절 주의 5의 검증 스택(실제 50분, 미검증) |
| 계좌를 확인할 길이 하나도 없는 구성(수준 B에서 계좌 TR, `KIWOOM_ACCOUNT_NO`, 우리 키가 모두 없다)은 바뀐 계좌를 모른다 | 다른 계좌로 옛 원장을 이어 쓴다 | 키를 바꾸면 언제나 10.9절을 밟는다. `KIWOOM_ACCOUNT_NO`를 넣으면 비교된다 |
| `healthy`는 "거래할 준비가 됐다"가 아니다. 브로커 인증과 계좌 확인(시작 9단계)을 되풀이하는 동안에도 healthy이고(`ops.md` 9.2절, F65), `up --wait`는 0으로 끝난다 | 띄운 것만으로는 매매가 시작됐는지 모른다 | 띄운 뒤에는 늘 `/system`의 `broker`·`stream`과 거래 상태를 본다 |
| 새 원장은 앞 원장의 것을 물려받지 않는다 | 카나리 한도, 런타임 설정, 손실·낙폭의 이력이 처음부터다 | 10.9절의 목록대로 다시 넣는다. 옛 기록은 옮긴 디렉터리에서 읽는다 |

## 17. 다른 영역에 대한 가정

| id | 문서 · 패키지 | 기대는 것 |
|---|---|---|
| O-1 | `ops.md` 8.4절 · W4-01 | `python -m kiwoom_agent.app.healthcheck <trader\|api>`(`main(argv) -> int`)는 **프로세스 환경만** 읽는다(`DATA_DIR`, `KIWOOM_ENV`, `TRADING_MODE`, `CONTROL_HEARTBEAT_STALE_S`가 원장 위치와 문턱을 정한다). 네트워크를 쓰지 않고, 읽기 전용 루트에서 돌고, 5초 안에 0 또는 1로 끝난다. `STARTING`은 건강, `STOPPED`·`DOWN`·행 없음·오래됨은 1 |
| O-2 | `ops.md` 9절 · W4-02 | SIGTERM에 trader는 `SHUTDOWN_BUDGET_S`(35초) 안에, api는 10초 안에 `EXIT_OK`로 끝난다(`uvicorn.run`의 143이 아니다). 끝에서 heartbeat가 `STOPPED`가 된다. 종료 코드 70·75·78·124는 `core/about.py`의 뜻 그대로. 프로세스는 `/data`, `/state`, `/tmp` 밖에 쓰지 않는다. `trader` 명령은 `ClockKind.VIRTUAL`을 78로 거부한다 |
| O-3 | `ops.md` 10.1·10.2절 · W4-03 | `kiwoom-agent --help`는 설정 없이 0. `migrate`는 멱등이고 락을 못 쥐면 75, 요약에 `created`·`applied`. `backup`·`export`는 trader 설정으로 돌고 trader가 살아 있으면 명령으로 적재한다(그래서 `cli-broker`). `restore FILE`·`calendar import FILE`은 락이 없으면 75. `admin hash-password`는 표준 입력(터미널이면 에코 없이)의 비밀번호로 작은따옴표 한 줄을 낸다. `admin env-example`은 `render_env_example()` 그대로. `calendar import`는 파일의 `kind`로 캘린더와 세율을 가른다. `doctor --kit`은 네트워크·락 없이 돌고, `KIT_AGENT`만 있어도 되고, 적재하지 못하면 0이 아니다 |
| O-4 | `ops.md` 10.1절(`export`, `_serve_hook`) · W4-03 | `export --data-dir DIR --date D`는 `DIR/<프로필>/ledger.sqlite3`을 읽어 `DIR/<프로필>/reports/<D>/`에 쓴다. `sim day --serve`의 api 쪽 설정은 프로세스 환경(`DASHBOARD_*`, `API_ALLOWED_ORIGINS`, `API_HOST`)에서 오고 `--port`에 `API_HOST`로 묶인다. `--hold` 동안 api heartbeat가 실제 30초 간격으로 계속된다 |
| O-5 | `ops.md` 8.2절 2번, `simulator.md` 13절 · W4-01 | `KIWOOM_ENV=sim`, `SIM_CLOCK=scaled`의 `trader` 명령은 프로세스 안의 시뮬레이터로 돌고 밖으로 연결하지 않는다. 시뮬레이터의 계좌와 배속 시계(가상 08:20)는 시작할 때마다 처음부터라서 같은 원장으로 다시 띄우면 대사가 어긋날 수 있다. 그래도 프로세스는 healthy다(SK09) |
| O-6 | `ops.md` 4.2.4·5.1·7.2절 · W2-21, W3-08, W3-18 | `calendar.set_day`는 오늘 이후의 날짜를 연도 행이 있는 해에서만 받는다. 오늘을 고치면 곧바로 다시 계획하되 미래 시각만 등록하고, 다른 날의 계획은 그날의 `plan_day`가 만든다. `pre_market`은 `scheduler.run_job`으로 손으로 돌릴 수 있다 |
| O-7 | `ops.md` 6.3.3·9.2절 · W3-07, W4-02 | 원장의 계좌 지문(kv `meta/account`)과 다른 계좌면 시작 9단계에서 `KILLED(account_mismatch)`가 되고 프로세스는 healthy로 남는다. 새 원장은 첫 인증의 계좌를 고정한다. `KIWOOM_ACCOUNT_NO`가 있으면 그 번호와 먼저 대조하고, 계좌 확인 TR이 말한 계좌와 다르면 고정하지 않고 같은 상태가 된다 |
| T-1 | `testing.md` 3.2·3.3·3.5절 · W0-06 | `.dockerignore`가 3.3절의 목록이다(`.env*`, `kit/*`, `web/dist`를 빼고 `tests/`, `scripts/`, `web/`, `README.md`는 넣는다). `uv.lock`이 커밋돼 있고 `pyproject.toml`과 맞는다. 개발 의존성은 extra `dev`. `scripts/check.sh`는 실행 가능하고 `CHECK_PYTHON`을 따르고 `web/package.json`이 없으면 `web`을 건너뛴다. 가드 F2·F3은 `tests/` 아래만 본다 |
| T-2 | `testing.md` 7.1절 · W4-04 | `SIM_PRESET`의 heartbeat가 30/60초다(demo의 문턱 90초의 근거). 실행 디렉터리는 `<DATA_DIR>/sim-live/run-<거래일>-<seed>-<k>`이고 원장은 그 안의 `sim-live/`에 있다. `--hold` 중 SIGTERM 뒤의 종료 코드가 `DayReport.exit_code`다. 하루는 프로세스 환경을 읽지 않는다 |
| T-3 | `testing.md` 7.1.3절 · W4-04 | 하루 진행 중의 SIGTERM은 정해져 있지 않다 — 이 문서는 그 종료 코드에 기대지 않는다(7.5절) |
| T-4 | `testing.md` 3.3절 · W0-06, `frontend.md` A-DP-1 | `web/e2e/shots/`가 git에서 무시된다(아니면 스모크 뒤의 빌드 태그에 `-dirty`가 붙는다) |
| S-1 | `storage.md` 4·8절 · W0-03, W2-15 | 백업 이름과 곁 파일(`sha256sum -c` 형식), 회전 수(14 / 5 / 5), `pre-migrate-v<n>-<시각>.sqlite3`, 더 새로운 원장의 거부(78), `restore_ledger`의 프로필·무결성 검사와 세션 폐기. `migrate`는 없는 프로필 디렉터리를 만든다(10.9절 6단계) |
| A-1 | `api.md` 4.1·7절 · W2-22, W2-23 | `/healthz`·`/readyz`(`ReadyOut.profile`)·`/api/meta`(`MetaOut.build_id` = `APP_GIT_SHA`)가 로그인 없이 열린다. `POST /api/auth/login`(`LoginIn`)은 `Origin`이 `API_ALLOWED_ORIGINS`에 있어야 한다. `GET /api/auth/session`. 모든 응답에 CSP 헤더. `api.auth.hash_password(password: str) -> str`. `API_WEB_DIST_DIR/index.html`이 있으면 `/`가 그것을 준다 |
| F-1 | `frontend.md` 2·3절 · W1-07 | `web/package.json`·`package-lock.json`이 커밋돼 있고 `npm ci` → `npm run build`가 환경 변수 없이 `web/dist/index.html`(`id="root"`)을 만든다. Node 22.22.2 이상 |
| F-2 | `frontend.md` 11.6절 · W5-05 | `node e2e/smoke.cjs <base-url>`이 `SMOKE_TARGET=real`에서 S1~S6·S11·S12만 하고 `SMOKE_USER`·`SMOKE_PASSWORD`·`PLAYWRIGHT_PATH`를 읽는다. 종료 0/1, 갈무리는 `web/e2e/shots/`. `npm run e2e`는 픽스처 대상 |
| M-1 | `simulator.md` 16절 · W3-03, W5-05 | `normal_day`·`demo_day`가 패키지 데이터로 실린다(가정 A-09에 대한 답: 3.3절 I6). `demo_day`의 첫 왕복이 가상 11:22 전에 끝난다(DM05의 시점). 가정 A-12에 대한 답: `demo` 프로필은 승인 대기를 만들지 않는다(7.5절) |
| B-1 | `broker.md` 8.5~8.7·9절 · W3-01, W4-03 | 킷은 `KIT_PATH`(`/app/kit`)에서 읽히고 `sys.path`의 끝에 붙는다. `doctor --kit`의 기본 대상은 `KIT_FACADE`이고 `KIT_AGENT`가 있으면 그것도 불러와 본다. 토큰 캐시는 앱 키의 지문이 다르면 쓰지 않는다(5.3절 · W2-02) |
| G-1 | `agent.md` 2.2·3.3·4.5·8.2절 · W2-08, W2-09, W3-14 | `build_model_set`은 `LLM_MODE`를 보지 않고 `LLM_PROVIDER=kit`과 `KIT_AGENT`가 있으면 킷을 불러온다(실패는 `ConfigError`, 78). 실행에 적히는 `model_name`은 8절 표의 이름과 `rules:v1`이고, 건너뛴 실행에는 없다. 단가를 모르는 모델의 비용은 0이고 로그 `llm.price_unknown`이 남는다 |
| N-1 | `notify_reporting.md` 6.2.2절 · W3-17 | 묶음의 파일 이름(`report.md`, `rationale.md`, `orders.csv`, `fills.csv`, `decisions.csv` 등)과 자리(`reports/<거래일>/`) |

다른 문서가 이 문서에 건 가정의 답: `api.md` A-DP-01 → 3.1·4.1·5.3절 / `storage.md` D-1 → 4.1절(로컬 이름 볼륨, 읽기·쓰기, `migrate` 선행), I5 / `testing.md` D-1 → 3.5절 / `frontend.md` A-DP-1 → 3.1절·BD02, A-DP-2 → 12절 2번 / `simulator.md` A-09·A-12 → M-1 / `notify_reporting.md` Q-5 → V10.

## 18. 열린 질문과 미검증

| id | 내용 | 영향 | 닫는 방법 |
|---|---|---|---|
| Q1 | 고정 IP 등록 요건, 부록 B.1 호스트의 VM 도달성, 같은 앱 키의 동시 접속 제한 — **needs the official spec** | V02·V11·V12 | 키 발급 직후 `cli-broker doctor` |
| Q2 | VM·개발 기기에서 `node:22-slim`을 받을 수 있는가(받기 제한) | D01 | `NODE_IMAGE`로 미리 받아 둔 태그 |
| Q3 | 결선(토·일)에 주최 측이 모의 시장을 여는가, 연다면 몇 시부터 몇 시까지이고 주문을 받는가 — **needs the official spec** | 8절 9단계 | 2027-02-12 이전에 주최 측에 묻는다(아키텍처 19.3절) |
| U1 | 재부팅·데몬 재시작 때 trader가 유예 45초를 받는가 | 10.8절 | V14의 시험 |
| U2 | 음수 `oom_score_adj` | 쓰지 않기로 했다(4.2절) | — |
| U3 | 실제 애플리케이션으로의 이미지 빌드와 크기(장난감 프로젝트로만 빌드했다) | A2·A3 | W4-05 수용 |
| U4 | 이름 있는 컨텍스트 없이 `WITH_KIT=1`로 직접 빌드할 때의 동작 | 3.4절 규칙 1 | 쓰지 않는다(`build.sh`만) |
| U5 | 킷의 실제 구조와 의존성 | 8절 | 행사 당일 |
| U6 | 시험한 버전보다 낮은 Compose | V06 | `deploy/check.sh` C06 |
| U7 | 자원 한도가 부하에서 기대대로 강제되는가 | 4.3절 | 모의투자 주간의 관찰(`docker stats`) |
| U8 | 계좌 교체(10.9절)를 실제 컨테이너와 볼륨으로 끝까지 | 10.9절 | 행사 전 예행연습에서 한 번(되돌리기까지) |
| U9 | 실제 LLM 제공자를 붙인 검증 스택 | 8절 주의 5 | LLM 키를 받은 뒤 한 번 |

# l8_docker — Docker / Compose for the Kiwoom auto-invest agent (verified 2026-12-22)

Everything below was executed in this session unless it is marked **UNTESTED**.

- Docker Engine 29.10.1 (API 1.57, containerd 2.4.2 image store / overlayfs snapshotter, runc 1.5.3, docker-init 0.19.0, cgroup v1, cgroupfs driver)
- Docker Compose v5.8.1, buildx v0.39.1 (default builder = "docker" driver, BuildKit)
- Base image `python:3.13-slim` = Debian 13 (trixie), Python 3.13.18, pip 26.2.2, SQLite 3.46.1, tzdata 2026f, ca-certificates present, no curl/wget/tini/procps
- Host tools used for lockfiles: uv 0.11.32, node v22.24.0, npm 10.9.9, vite 8.4.5

Scratch directory: `docs/research/l8_docker/`

| Path (under the scratch directory) | What it is |
|---|---|
| `proj/Dockerfile` | VERIFIED multi-stage Dockerfile (section 3) |
| `proj/docker-compose.yml` | VERIFIED compose file (section 4) |
| `proj/compose.sandbox.yml` | build override: extra CA as BuildKit secret |
| `proj/compose.proxy.yml` | build override: host network + proxy build args |
| `proj/.dockerignore`, `proj/.env.example`, `proj/.env` | context filter, env template, test env (WEB_PORT=0) |
| `proj/pyproject.toml`, `proj/uv.lock`, `proj/src/probe_app/{db,agent,web,healthcheck}.py` | tiny writer/reader app (hatchling, src layout, like the real repo) |
| `proj/frontend/` | tiny Vite 8 app with `package-lock.json` |
| `node-standin/Dockerfile`, `node-standin/build.sh` | SANDBOX-ONLY stand-in for `node:22-slim` |
| `sandbox_build.sh` | one-shot: build, up, smoke test, tear down (ran green, 7.7 s warm) |
| `tests/compose.signals.yml` | SIGTERM / init / stop_grace_period matrix |
| `tests/compose.misc.yml` | log rotation, unhealthy dependency, limits, one-shot dependency |
| `tests/compose.deprestart.yml` | `depends_on.restart: true` |
| `tests/ro_longlived.py` | long-lived read-only SQLite connection on `:ro` vs rw mount |
| `tests/syntaxline/Dockerfile` | `# syntax=` directive probe |
| `build_A.log` … `build_final.log`, `compose_build*.log` | raw build logs |

State left behind: no containers, no volumes, no extra networks. Images: `python:3.13-slim` (pre-pulled, kept) and
`local/node-standin:22` (built here, kept on purpose for the later integration phase; remove with
`docker image rm local/node-standin:22`, rebuild with `node-standin/build.sh`). The BuildKit cache was not pruned
(it is shared with other agents).

---

## 1. Sandbox network facts (measured, not assumed)

| Probe | Result |
|---|---|
| `docker pull node:22-slim` (3 attempts over ~12 min) | `429 Too Many Requests` from `registry-1.docker.io` |
| `docker pull python:3.13-slim` (re-pull of the cached tag) | same 429. The local copy still works for `FROM` |
| `docker pull public.ecr.aws/docker/library/node:22-slim` | `error from registry: Data limit exceeded` |
| `FROM python:3.13-slim` in a build | resolves from the local image store ("load metadata … DONE 0.0s"), no registry needed |
| Container on the default **bridge** network, DNS | `pypi.org` and `registry.npmjs.org` resolve; `deb.debian.org` does NOT resolve |
| Container on bridge, `https://pypi.org/simple/pip/` without CA | `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain` |
| Same with `-v /root/.ccr/ca-bundle.crt:/ca.crt:ro -e SSL_CERT_FILE=/ca.crt` | 200 for pypi.org and registry.npmjs.org |
| Host `curl https://deb.debian.org/...` through the proxy | `CONNECT tunnel failed, response 403` (host not on this session's allowlist) |
| Build step with `HTTPS_PROXY=http://127.0.0.1:38655` on bridge | `Connection refused` (the proxy listens on the host loopback only) |
| Same build with `--network host` | works |

Consequences:

1. PyPI and npm are reachable **directly** from build containers on the default network. TLS is re-terminated, so the
   only thing a build step needs is the CA bundle. `--network host` and proxy variables are NOT needed for them.
2. `--network host` + proxy build args are needed only for a host that must go through the proxy on
   `127.0.0.1:38655`. Passing the host's `HTTPS_PROXY` to a build on the default network breaks it.
3. `apt-get` cannot work in this sandbox (`deb.debian.org`: no DNS in containers, 403 through the proxy). The
   Dockerfile therefore contains **no apt step**. That is not a workaround: `python:3.13-slim` already ships tzdata and
   ca-certificates, the healthcheck is pure Python, and `init: true` replaces tini.
4. No Node base image can be pulled. The Dockerfile takes the Node image as `ARG NODE_IMAGE`, and the sandbox passes a
   locally built stand-in (`python:3.13-slim` + the host's `/opt/node22/bin/node` + npm).

---

## 2. Exact build commands for this sandbox

```bash
S=docs/research/l8_docker

# 0) once per sandbox: Node stand-in image (kept; skip if `docker image inspect local/node-standin:22` succeeds)
$S/node-standin/build.sh

# 1) plain docker build: default network + CA as an optional BuildKit secret   (VERIFIED, 6.6 s --no-cache)
cd <project root>
docker build \
  --build-arg NODE_IMAGE=local/node-standin:22 \
  --secret id=extra_ca,src=/root/.ccr/ca-bundle.crt \
  -t kiwoom-agent:local .

# 2) same through compose                                                     (VERIFIED)
NODE_IMAGE=local/node-standin:22 EXTRA_CA_FILE=/root/.ccr/ca-bundle.crt \
  docker compose -f docker-compose.yml -f compose.sandbox.yml build
docker compose up -d --wait        # no override needed at run time

# 3) only if a build step needs a host that is reachable solely through the proxy   (VERIFIED, 8.0 s --no-cache)
docker build --network host --build-arg HTTPS_PROXY --build-arg https_proxy \
  --build-arg NODE_IMAGE=local/node-standin:22 \
  --secret id=extra_ca,src=/root/.ccr/ca-bundle.crt -t kiwoom-agent:local .
#    compose form:
NODE_IMAGE=local/node-standin:22 EXTRA_CA_FILE=/root/.ccr/ca-bundle.crt \
  docker compose -f docker-compose.yml -f compose.sandbox.yml -f compose.proxy.yml build
```

Production VM (**UNTESTED** on a real VM; same files, no overrides, needs Docker Hub access for `node:22-slim`):

```bash
cp .env.example .env && chmod 600 .env
docker compose build && docker compose up -d --wait
```

Negative controls that were run:

| Command | Result |
|---|---|
| `docker build --build-arg NODE_IMAGE=local/node-standin:22 .` (no secret) | fails: pip `CERTIFICATE_VERIFY_FAILED` |
| `docker build --build-arg HTTPS_PROXY --build-arg https_proxy … --secret …` (no `--network host`) | fails: `127.0.0.1:38655 Connection refused` |
| `docker compose build` (no overrides) | fails: `node:22-slim … 429 Too Many Requests` |

Leak check on the built images: `docker history --no-trunc` and `.Config.Env` contain no `ccr`, `38655`, `ca-bundle`
or `proxy` string (0 matches); `/run/secrets` does not exist in the final image.

---

## 3. Dockerfile (verified verbatim; probe names, rename points listed after it)

```dockerfile
# No "# syntax=docker/dockerfile:1" line on purpose: that line makes BuildKit pull the
# frontend image from Docker Hub on every build; the frontend bundled with Docker 29 /
# buildx 0.39 already supports everything used here (RUN --mount=type=cache / type=secret).

# Base images are build args so a mirror / pre-pulled / private-registry tag can be
# swapped in from the command line or compose without editing this file.
ARG PYTHON_IMAGE=python:3.13-slim
ARG NODE_IMAGE=node:22-slim

# ---------- stage 1: build the React/Vite dashboard -------------------------------
FROM ${NODE_IMAGE} AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
# Optional build secret "extra_ca": a PEM bundle for networks that re-terminate TLS
# (corporate / sandbox proxy). Not provided -> the file does not exist -> no-op.
RUN --mount=type=cache,target=/root/.npm,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi; \
    npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- stage 2: resolve Python dependencies with uv --------------------------
FROM ${PYTHON_IMAGE} AS builder
ARG UV_VERSION=0.11.32
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.13 \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
RUN --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore "uv==${UV_VERSION}"
# 2a. third-party dependencies only: this layer is reused until pyproject.toml/uv.lock change
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --locked --no-dev --no-install-project
# 2b. the project itself, as a real (non-editable) install so runtime needs no /app/src
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --locked --no-dev --no-editable

# ---------- stage 3: runtime ------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ARG APP_UID=10001
ARG APP_GID=10001
# tzdata is already part of python:3.13-slim (Debian trixie); TZ alone is enough.
ENV TZ=Asia/Seoul \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH=/app/.venv/bin:$PATH \
    DB_PATH=/data/app.db \
    FRONTEND_DIST=/app/frontend/dist
RUN test -f /usr/share/zoneinfo/${TZ} \
 && groupadd --gid ${APP_GID} app \
 && useradd --uid ${APP_UID} --gid ${APP_GID} --no-create-home --home-dir /app --shell /usr/sbin/nologin app \
 && mkdir -p /app /data \
 && chown ${APP_UID}:${APP_GID} /data
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=frontend /fe/dist /app/frontend/dist
# /data is created and chowned above: an EMPTY named volume mounted here for the first time
# is initialised from this directory, so it comes up owned by app:app (no VOLUME line needed).
USER ${APP_UID}:${APP_GID}
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s --retries=3 \
    CMD ["python", "-m", "probe_app.healthcheck", "web"]
# exec form: python is the signalled process (or the child of docker-init with --init)
CMD ["python", "-m", "probe_app.web"]
```

`.dockerignore` (verified: build context transfer was 600 B):

```
.git
.venv
**/__pycache__
**/*.pyc
**/node_modules
frontend/dist
.env
.env.*
!.env.example
data/
*.db
*.db-wal
*.db-shm
tests/
docs/
```

Rename points for the real repo (structure identical, these exact names are **UNTESTED** with the real package):
`probe_app` -> `kiwoom_agent`; healthcheck module path; `frontend/` directory name and its `dist` output; the
`HEALTHCHECK`/`CMD` targets; the real frontend's build script is `tsc -b && vite build`, which needs devDependencies,
so keep plain `npm ci` (no `--omit=dev`).

What was observed on the built image (205 MB on disk, 49 MB compressed content; base is 179 MB / 45.3 MB):

| Check | Observed |
|---|---|
| `id` | `uid=10001(app) gid=10001(app)` |
| `date` / Python `datetime.now().astimezone()` / `time.tzname` | `KST`, `+09:00`, `('KST','KST')` |
| `/data` | `drwxr-xr-x app app`; `/app` and `/app/.venv` owned by root, not writable by app |
| `sys.prefix`, console scripts | `/app/.venv`; `probe-web` and `probe-agent` on PATH with shebang `#!/app/.venv/bin/python3` |
| Project install | `/app/.venv/lib/python3.13/site-packages/probe_app/` (non-editable; `/app/src` absent) |
| Bytecode | 398 `.pyc` files precompiled by `UV_COMPILE_BYTECODE=1` |
| Tools in the runtime image | no `uv`, `node`, `npm`; base-image `pip` remains at `/usr/local/bin/pip` |
| Image-level HEALTHCHECK, `docker run -d --init` | `starting starting healthy` (healthy after ~3 s thanks to `--start-interval=2s`) |
| `.Config` | `User=10001:10001`, `StopSignal=SIGTERM`, `ExposedPorts 8000/tcp`, Healthcheck as written |

Dockerfile findings:

- **Optional secret mount works as designed.** `RUN --mount=type=secret,id=extra_ca` with no `--secret` given: the file
  is absent and `[ -s … ]` skips the export. With the secret: `NODE_EXTRA_CA_CERTS` (npm), `PIP_CERT` (pip) and
  `SSL_CERT_FILE` (uv) each made its tool trust the bundle. `/root/.ccr/ca-bundle.crt` is a full bundle (172 kB,
  public roots + proxy CA), so replacing the trust store with it is safe.
- **uv is installed with pip from PyPI** in the builder stage. The usual
  `COPY --from=ghcr.io/astral-sh/uv:<ver> /uv /bin/` is **UNTESTED** here (ghcr.io was not probed).
- **`uv sync --locked` vs `--frozen`** (run on the host with a deliberately stale lock): `--locked` stops with
  "hint: To update the lockfile, run `uv lock`"; `--frozen` silently installs the old lock. The Dockerfile uses `--locked`.
- uv 0.11.32 prints "`UV_NATIVE_TLS` is deprecated … use `UV_SYSTEM_CERTS`". `SSL_CERT_FILE` is what the Dockerfile uses.
- **`# syntax=docker/dockerfile:1`**: with that line BuildKit adds a step
  `resolve image config for docker-image://docker.io/docker/dockerfile:1`. It succeeded here from the local BuildKit
  cache, at the same time as Docker Hub answered 429 for image pulls. Leaving the line out removes that dependency, and
  the bundled frontend handled every feature used. Whether a cold cache would fail was not tested.
- Vite 8 (rolldown native binding) built fine on Debian trixie glibc with Node 22.24.0: `✓ built in 49ms`.
- Proxy variables passed as `--build-arg HTTPS_PROXY` need no `ARG` line (predefined args) and left no trace in
  `docker history` or the image env.

---

## 4. docker-compose.yml (verified verbatim)

```yaml
name: l8probe          # pins the project name -> volume is always "l8probe_data"

x-logging: &logging
  driver: json-file
  options:
    max-size: "10m"    # rotate at 10 MB
    max-file: "5"      # keep 5 files per container (50 MB worst case)

x-app: &app
  image: ${APP_IMAGE:-l8probe:compose}
  init: true                      # docker-init is PID 1: forwards signals, reaps zombies
  restart: unless-stopped
  env_file:
    - path: .env                  # secrets / settings injected into the container
      required: false             # compose still parses when .env is absent (CI, first clone)
  environment:
    TZ: Asia/Seoul
    DB_PATH: /data/app.db
  volumes:
    - data:/data
  logging: *logging
  read_only: true                 # root filesystem immutable; state lives in /data only
  tmpfs:
    - /tmp
  cap_drop: [ALL]
  security_opt:
    - no-new-privileges:true

services:
  agent:                          # the ONLY SQLite writer
    <<: *app
    build:
      context: .
      args:
        PYTHON_IMAGE: ${PYTHON_IMAGE:-python:3.13-slim}
        NODE_IMAGE: ${NODE_IMAGE:-node:22-slim}
    command: ["python", "-m", "probe_app.agent"]
    stop_grace_period: 30s        # SIGTERM -> up to 30 s of cleanup -> SIGKILL
    healthcheck:
      test: ["CMD", "python", "-m", "probe_app.healthcheck", "agent"]
      interval: 10s
      timeout: 5s
      retries: 3
      start_period: 20s
      start_interval: 1s

  web:                            # read-only SQLite consumer + dashboard
    <<: *app
    command: ["python", "-m", "probe_app.web"]
    depends_on:
      agent:
        condition: service_healthy
    ports:
      - "127.0.0.1:${WEB_PORT:-8000}:8000"   # loopback only; publish via SSH tunnel / reverse proxy
    stop_grace_period: 15s
    healthcheck:
      test: ["CMD", "python", "-m", "probe_app.healthcheck", "web"]
      interval: 10s
      timeout: 5s
      retries: 3
      start_period: 20s
      start_interval: 1s

  db-check:                       # one-shot tool, started only with --profile tools
    <<: *app
    profiles: ["tools"]
    restart: "no"
    command:
      - python
      - -c
      - |
        import sqlite3
        con = sqlite3.connect("file:/data/app.db?mode=ro", uri=True)
        print("integrity_check:", con.execute("PRAGMA integrity_check").fetchone()[0])
        print("journal_mode:", con.execute("PRAGMA journal_mode").fetchone()[0])
        print("rows:", con.execute("SELECT count(*) FROM ticks").fetchone()[0])

volumes:
  data:
```

`compose.sandbox.yml` (verified):

```yaml
services:
  agent:
    build:
      secrets:
        - extra_ca
secrets:
  extra_ca:
    file: ${EXTRA_CA_FILE:?set EXTRA_CA_FILE to a PEM bundle}
```

`compose.proxy.yml` (verified; stack on top of the previous one):

```yaml
services:
  agent:
    build:
      network: host          # build containers share the host's network namespace
      args:
        - HTTPS_PROXY        # value taken from the calling shell
        - https_proxy
        - NO_PROXY
        - no_proxy
```

Only `agent` has a `build:` section; `web` and `db-check` reuse the same `image:` tag. `docker compose build` builds one
image, and `docker compose up -d` after a rebuild recreated both containers.

---

## 5. Two services, one named volume, SQLite in WAL mode

Design that was run: `agent` opens `/data/app.db` read-write, sets `PRAGMA journal_mode=WAL`, inserts a row every
0.5 s. `web` opens `file:/data/app.db?mode=ro` (URI) per request. Same image, same uid 10001, same named volume
mounted read-write in both.

| Check | Observed |
|---|---|
| Volume root after first `up` | `/data` and `app.db`, `app.db-shm`, `app.db-wal` all `10001:10001` (also on the host under `/var/lib/docker/volumes/l8probe_data/_data`) |
| Reader over HTTP, two calls 2 s apart | `count 23 -> 27`, `journal_mode: wal` |
| Reader tries `INSERT` on its `mode=ro` connection | `OperationalError: attempt to write a readonly database` |
| Writer SIGKILLed mid-run | restarted by the daemon, reopened the DB, row count kept growing (WAL recovery) |
| Clean writer stop (`wal_checkpoint(TRUNCATE)` + close) | only `app.db` left in the volume |
| `docker compose up -d` after an image rebuild | containers recreated, rows preserved (405 -> 413) |
| `docker compose down` | volume kept; `down -v` removes it |
| Hot backup from a second container (`sqlite3.Connection.backup`) while the writer runs | 610 rows, `integrity_check: ok`; `docker compose cp agent:/data/backup/app-backup.db .` copied it out |
| Reader with a different uid (20002), rw mount, `mode=ro` | reads fine (files are 0644) but could not create `-shm` itself |

### Volume ownership (four scenarios run)

| Scenario | Result |
|---|---|
| A. Empty named volume first mounted on the image's chowned `/data` | volume root becomes `10001:10001`, writable. Works without a `VOLUME` instruction |
| B. Volume first touched by a root container (restore job, `python:3.13-slim`) | root-owned; app gets `Permission denied` and `attempt to write a readonly database` |
| B fix | one-shot `docker run --rm -u 0:0 -v <vol>:/data <image> chown -R 10001:10001 /data`, then the app can write |
| C. Bind mount of a root-owned host directory | root-owned inside, `Permission denied` (no ownership copy for bind mounts) |
| D. Root chown with `--cap-drop ALL` | `Operation not permitted`; adding `--cap-add CHOWN` makes it work |

### Read-only volume mount for the reader: do not

| Setup | Result |
|---|---|
| `-v data:/data:ro`, `mode=ro`, writer running (`-shm`/`-wal` exist) | works, sees new rows (82 -> 86) |
| `-v data:/data:ro`, `mode=ro`, only `app.db` present (writer cleanly stopped) | `OperationalError: unable to open database file` |
| `-v data:/data:ro`, `immutable=1`, writer running | opens, but **stale**: 74 -> 74 while the writer was at 86 |
| rw mount, `mode=ro`, long-lived connection opened before the writer starts | works; the same connection sees every new row (461 -> 480) |

---

## 6. Compose features, each one exercised

| Feature | How it was checked | Result |
|---|---|---|
| `healthcheck` | `docker compose up -d --wait`, `docker inspect …State.Health` | both `healthy` in 3.7 s; a probe costs ~0.33 s of Python start-up |
| `depends_on: condition: service_healthy` | timestamps | agent first healthy 08:44:53.17, web started 08:44:53.32 |
| Unhealthy dependency | service with a probe that always fails | `dependency failed to start: container … is unhealthy`, `up` exit code 1, dependent stays `Created` |
| Unhealthy + `restart: unless-stopped` | same service, `RestartCount` | stays `running (unhealthy)`, **0 restarts**: Docker does not restart on unhealthy |
| `condition: service_completed_successfully` | one-shot `oneshot` before `limited` | dependent started after `Exited (0)` |
| `depends_on.restart: true` | `docker compose restart agent` | web restarted too. A daemon-driven restart of agent (crash) did NOT restart web |
| `restart: unless-stopped` | SIGKILL of the python process inside the container | `RestartCount 0 -> 1`, running and healthy 4 s later |
| Manual stop | `docker compose stop` | stays `Exited`, not restarted |
| `init: true` | `/proc/1/comm`, `docker compose top` | PID 1 = `docker-init`, python is PID 7 |
| `stop_grace_period` | `.Config.StopTimeout` | 30 (agent), 15 (web) |
| SIGTERM delivery | see matrix below | |
| Log rotation `json-file`, `max-size: 20k`, `max-file: 3`, 4000 lines | `/var/lib/docker/containers/<id>/` | `…-json.log` 10 kB, `.1` and `.2` 20 kB each; `docker logs` returns only the last 310 lines |
| Log rotation `local` driver, same options | `…/local-logs/` | `container.log` + `container.log.1.gz` + `.2.gz` (1.1 kB each); 493 lines retained |
| `env_file` + `required: false` | `.env` present / moved away | values injected (`QUOTED="has spaces # not a comment"` arrives intact); without `.env`, `docker compose config` still passes and `WEB_PORT` falls back to 8000 |
| `environment:` vs `env_file` precedence | `TZ=UTC` added to `.env` | container keeps `TZ=Asia/Seoul` (`environment:` wins) |
| `profiles` | `docker compose config --services` with and without `--profile tools` | `db-check` listed only with the profile; `docker compose --profile tools run --rm db-check` printed `integrity_check: ok` |
| Bind to 127.0.0.1 only | `docker compose port web 8000`, host `/proc/net/tcp`, curl via host IP 192.0.2.2 | listener is `127.0.0.1:32768` only; via the host IP: connection refused. For contrast `docker run -p 8000` gave `0.0.0.0:32768` |
| `read_only`, `tmpfs: /tmp`, `cap_drop: [ALL]`, `no-new-privileges` | `touch /app/x`, inspect | `Read-only file system`; SQLite on the volume and the heartbeat on tmpfs keep working |
| `mem_limit: 256m`, `cpus: 0.5`, `pids_limit: 128` | `docker inspect` (cgroup v1 host) | `Memory=268435456 NanoCpus=500000000 PidsLimit=128` (limits accepted; enforcement not stress-tested) |
| `WEB_PORT=0` | `docker compose port` | random loopback port, changes on every recreate |
| Stop order on `down` | output | web stopped first, then agent; 1.9 s total |

### SIGTERM matrix (`tests/compose.signals.yml`, `docker compose stop <service>`)

| Service | PID layout | stop took | exit | What happened |
|---|---|---|---|---|
| agent, `init: true`, exec-form command | 1 docker-init, 7 python | 1.3 s | 0 | handler logged `signal SIGTERM received`, 1 s cleanup, clean exit |
| web (uvicorn 0.58 via `uvicorn.run`), `init: true` | 1 docker-init, 6 python | 0.4 s | **143** | "Shutting down … Application shutdown complete … Finished server process", then exit 143 |
| `pid1-handler`: `init: false`, asyncio handler installed | 1 python | 1.4 s | 0 | graceful |
| `pid1-nohandler`: `init: false`, no handler | 1 python | 3.4 s (= grace 3 s) | 137 | SIGTERM ignored by PID 1, killed at the deadline |
| `init-nohandler`: `init: true`, no handler | 1 docker-init, 7 python | 0.4 s | 143 | dies at once on SIGTERM |
| `slow-shutdown`: cleanup 20 s, `stop_grace_period: 2s` | 1 docker-init, 7 python | 2.4 s | 137 | handler started, then SIGKILL mid-cleanup |
| `shell-wrap`: `sh -c "python -m …; echo done"`, `init: true` | 1 docker-init, 7 sh, 8 python | 0.3 s | 143 | sh died, **python never received SIGTERM**, no cleanup ran |
| `shell-exec`: `sh -c "exec python -m …"` | 1 docker-init, 7 python | 1.3 s | 0 | graceful |
| `string-command`: `command: python -m probe_app.agent` (YAML string) | 1 docker-init, 7 python | 1.4 s | 0 | compose split it into exec form `["python","-m","probe_app.agent"]`, no shell involved |

The asyncio pattern that was run in the writer:

```python
stop = asyncio.Event()
loop = asyncio.get_running_loop()
for sig in (signal.SIGTERM, signal.SIGINT):
    loop.add_signal_handler(sig, on_signal, sig.name)   # on_signal sets `stop`
...
await asyncio.wait_for(stop.wait(), timeout=INTERVAL)    # loop body; TimeoutError = next tick
```

---

## 7. Pitfalls

1. **Compose `healthcheck` fields set to `0s` inherit the image's HEALTHCHECK value.** A service with
   `start_period: 0s` on an image whose Dockerfile says `--start-period=20s --start-interval=2s` ran with
   `StartPeriod=20s, StartInterval=2s` (seen in `.Config.Healthcheck`). Failures during those 20 s did not count, so
   "unhealthy" arrived after ~22 s instead of ~2 s. Fields not mentioned in compose are inherited the same way.
2. **uvicorn exits 143 after a graceful shutdown** when started with `uvicorn.run`. It is not a crash. Do not use
   `restart: on-failure` semantics or alerting that treats 143 as a failure for that service.
3. **A wrapper shell swallows SIGTERM handling.** With `init: true` and `sh -c "a; b"`, the shell dies with 143 and the
   Python child never runs its cleanup (for a trading agent: open orders are not cancelled, no final checkpoint).
4. **Without `init: true`, a PID-1 process that installs no SIGTERM handler ignores SIGTERM** and is SIGKILLed after the
   whole grace period.
5. **Cleanup longer than `stop_grace_period` is cut by SIGKILL (137).** Size it to the worst-case shutdown path.
6. **Docker never restarts an unhealthy container.** `restart:` reacts to process exit only. A stuck event loop needs an
   in-process watchdog that exits non-zero.
7. **`depends_on.restart: true` only follows compose-initiated restarts**, not a crash restart done by the daemon.
8. **WAL + `:ro` volume mount is fragile** (fails when `-shm` is absent), and `immutable=1` returns stale data next to a
   live writer.
9. **Volume ownership is decided at first use.** A volume first written by a root container stays root-owned; bind
   mounts never get the image's ownership.
10. **`env_file: .env` injects the whole file into every service that lists it**, including variables meant only for
    compose interpolation (`WEB_PORT` showed up inside the container) and every secret.
11. **Log rotation discards old lines**: with `max-size`/`max-file`, `docker logs` only reaches what is still on disk.
    Anything needed for audit belongs in SQLite, not in container logs.
12. **`-p 8000` or `"8000:8000"` binds 0.0.0.0.** Only the `127.0.0.1:` prefix keeps the dashboard off the public NIC.
13. **In this sandbox, passing the host's proxy variables to a build without `--network host` breaks a build that would
    otherwise work**, because PyPI and npm are reachable directly.
14. `EXPOSE 8000` makes `docker compose ps` show `8000/tcp` for the agent too. It publishes nothing.

---

## 8. DO / DO NOT

DO
- Keep base images as `ARG PYTHON_IMAGE` / `ARG NODE_IMAGE` and pass sandbox values from the command line.
- Pass the proxy CA as the optional BuildKit secret `extra_ca`; export the CA variable only inside the `RUN` that needs it.
- Build on the default network in this sandbox; add `--network host` + proxy build args only for proxy-only hosts.
- Commit `uv.lock` and `frontend/package-lock.json`; use `uv sync --locked` and `npm ci`.
- Run as a fixed numeric uid (10001) in every service that touches `/data`, with `/data` chowned in the image.
- Use `init: true`, exec-form `command`, and `loop.add_signal_handler(SIGTERM, …)` in every asyncio entrypoint.
- Mount the data volume read-write in the reader and open SQLite with `file:…?mode=ro` (URI).
- Keep exactly one writer process per SQLite file; set `busy_timeout` on every connection.
- Use Python for healthchecks (`python -m <pkg>.healthcheck`); the slim image has no curl.
- Publish the dashboard as `127.0.0.1:PORT:8000`.
- Set `logging` options on every service and `stop_grace_period` on the agent.
- Pass `timezone` explicitly to APScheduler as well; `TZ=Asia/Seoul` covers `date`, logs and naive `datetime.now()`.

DO NOT
- Do not write the proxy address, `/root/.ccr/...` or the stand-in image name into the Dockerfile or `docker-compose.yml`.
- Do not `COPY` a CA bundle into a layer or set `ENV HTTPS_PROXY` / `ENV SSL_CERT_FILE` in the image.
- Do not add `apt-get` steps expecting them to build in this sandbox.
- Do not add `# syntax=docker/dockerfile:1` (extra Docker Hub dependency, nothing gained here).
- Do not wrap the entrypoint in `sh -c "…; …"` or a shell script without `exec`.
- Do not mount the SQLite volume `:ro`, and do not use `immutable=1` or `nolock` while the writer is alive.
- Do not run two writers, and do not put the DB on a bind mount shared with another host or a network filesystem (**UNTESTED** here; SQLite WAL needs shared memory on one host).
- Do not rely on `healthcheck` to restart anything.
- Do not stop, restart or prune the shared Docker daemon / builder cache in this sandbox.

---

## 9. UNTESTED items

- Real `node:22-slim` image (Docker Hub 429 all session). The frontend stage ran on a stand-in built from the host's Node 22.24.0.
- Production VM run: reboot survival of `restart: unless-stopped`, `systemctl enable docker`, daemon-wide `log-opts` in `/etc/docker/daemon.json` (the daemon must not be restarted here).
- `COPY --from=ghcr.io/astral-sh/uv` as the uv source.
- Runtime egress from containers to Kiwoom / Anthropic / Telegram hosts (blocked in the sandbox; on bridge the proxy at 127.0.0.1 is unreachable, so in-sandbox live calls would need `network_mode: host` plus proxy and CA env).
- `apt-get install` of any extra OS package.
- The real project's dependency set (`uvicorn[standard]`, langgraph, anthropic …) inside the image; the probe installed fastapi 0.168.4 + uvicorn 0.58.0 + tzdata only.
- Memory/CPU limit enforcement under load, and compose `deploy.resources` syntax.
- Cold-cache behaviour of a `# syntax=` directive.

# L5 — FastAPI / Starlette / uvicorn / pydantic / pydantic-settings (verified by execution, 2026-12-22)

Scope: the operations-dashboard backend of the Kiwoom auto-investing agent (FastAPI API + SSE + built React SPA,
served by uvicorn that runs **inside** the agent's own asyncio program).

Everything below was **executed in this session** against the shared venv unless it carries an explicit
`UNTESTED` / `RECALL` tag. Interpreter: `/home/user/Jeju-AI-agent/.venv/bin/python` (3.13.18). Nothing was
installed, and nothing under `/home/user/Jeju-AI-agent` was touched.

## 0. Versions and what is (not) installed

| package | version | note |
|---|---|---|
| fastapi | 0.168.4 | ships `fastapi.sse`, `app.frontend()`, `Depends(scope="lifespan")`, `max_body_size`, native OpenTelemetry hooks |
| starlette | 1.11.2 | `TestClient` is now an **`httpx2.Client`** |
| uvicorn | 0.58.0 | httptools 0.9.0 + uvloop 0.24.0 + websockets 17.4 present; `zttp` (HTTP/2) absent |
| pydantic / pydantic-core | 2.14.4 / 2.50.5 | |
| pydantic-settings | 2.16.4 | python-dotenv 1.2.4 present |
| httpx / httpx2 | 0.29.0 / 2.18.1 | both installed; `httpx2` has a first-class SSE client (`client.sse(url)`) |
| anyio | 4.16.0 | default worker-thread limiter = 40 tokens (measured) |
| pytest / pytest-asyncio | 9.2.0 / 1.5.0 | |
| opentelemetry-api | 1.46.2 | hard dependency of this FastAPI; inert until a provider is configured |

**NOT installed** (checked with `importlib.metadata`): `itsdangerous`, `python-multipart`, `jinja2`, `orjson`,
`sse-starlette`, `asgi-lifespan`, `pyjwt`, `bcrypt`, `argon2-cffi`, `aiofiles`. Consequences, all executed:

- `from starlette.middleware.sessions import SessionMiddleware` -> `ModuleNotFoundError: No module named 'itsdangerous'`.
  => sessions are hand-rolled with stdlib `hmac` (section 3).
- `Form()` parameters raise `RuntimeError: Form data requires "python-multipart"` **at route definition time**.
  => login takes a JSON body; `OAuth2PasswordRequestForm` is unusable.
- `ORJSONResponse` / `UJSONResponse` are deprecated in this FastAPI anyway (pydantic serialises straight to bytes).
- no `sse-starlette` needed: FastAPI has its own helper (section 4).
- no `asgi-lifespan`: a 60-line replacement is in section 8.

## 1. Lifespan

Executed in `p01_lifespan_router.py`, `p14_state_under_uvicorn.py`, `p11_misc.py`.

```python
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Annotated, TypedDict
from fastapi import Depends, FastAPI, Request

class AppState(TypedDict):
    db: dict

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[AppState]:
    app.state.engine = "..."            # process-wide, read via request.app.state.engine
    yield {"db": {...}}                 # lifespan state -> request.state.db
    # shutdown code here

app = FastAPI(lifespan=lifespan)
```

Three places to keep shared objects (all verified under a real uvicorn server):

| where | read as | semantics |
|---|---|---|
| `app.state.x = ...` | `request.app.state.x` | one object per app |
| `yield {"x": ...}` from lifespan | `request.state.x` | dict is **shallow-copied per request**: `request.state.counter += 1` does not persist (`counter` stayed `1` over 3 requests), but a mutable object inside it is shared (`hits` went 1,2,3) |
| `Depends(get_pool, scope="lifespan")` | normal dependency parameter | called **once at startup**; a `yield` dependency is cleaned up at shutdown |

Lifespan-scoped dependencies are new in this FastAPI and are what its docstrings now recommend
("For new code, use lifespan dependencies"):

```python
async def get_pool() -> AsyncIterator[dict]:
    yield {"pool": True}                 # opened before the lifespan body, closed after it

PoolDep = Annotated[dict, Depends(get_pool, scope="lifespan")]   # use_cache=False raises ValueError (read in source)
```

Measured order: `['pool-open', 'startup', 'shutdown', 'pool-close']` (dependencies wrap the `lifespan=` context).
`request.state` then also contains an internal key `fastapi` (the dependency cache) — do not iterate
`request.state` blindly and do not use the key name `fastapi` yourself.

Pitfalls (executed):

- **Without a running lifespan every route that uses a lifespan dependency fails** with
  `fastapi.exceptions.DependencyScopeError: Lifespan dependency ... was not initialized`. This is what you
  get from `TestClient(app).get(...)` without `with`, and from a bare `httpx.ASGITransport` (section 8).
- `@app.on_event("startup")` still works but emits `DeprecationWarning` (twice). Do not use.
- `FastAPI(lifespan=..., on_startup=[...], on_shutdown=[...])` is accepted **silently and the handlers never
  run** (`p15_small_checks.py`: only `['lifespan-start', 'lifespan-stop']`, no warning). Do not mix.
- `async def ep(request: Request[State])` (Starlette's generic request) is **rejected** by FastAPI:
  `FastAPIError: Invalid args for response field`. Annotate with bare `Request`.
- An exception in startup under embedded uvicorn becomes `SystemExit(3)` (section 6).

Recommended shape for this project (the asyncio host program owns engine / DB / scheduler; the web app only
borrows them) — executed in `p11_misc.py`:

```python
def create_app(engine: Engine, *, expose_docs: bool) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[State]:
        yield {"engine": engine}
    return FastAPI(lifespan=lifespan,
                   docs_url="/api/docs" if expose_docs else None, redoc_url=None,
                   openapi_url="/api/openapi.json" if expose_docs else None)
```

## 2. APIRouter structure

Executed in `p01_lifespan_router.py`, `p02_routes_introspect.py`, `p03_auth.py`.

```python
from fastapi import APIRouter, Depends

auth      = APIRouter(prefix="/auth", tags=["auth"])
public    = APIRouter(prefix="/api")
protected = APIRouter(prefix="/api", dependencies=[Depends(require_session), Depends(require_csrf)])
public.include_router(auth)            # -> /api/auth/...
app.include_router(public)
app.include_router(protected)          # every route below needs a session; unsafe methods also CSRF
```

Behaviour changes versus what older training data says:

- **`include_router` is now live, not a copy.** `app.routes` holds `_IncludedRouter` objects:
  `[type(r).__name__ for r in app.routes] == ['Route','Route','Route','Route','_IncludedRouter']`.
  A child router included *after* its parent was included, and a route added to a router *after* it was
  included, both become reachable and appear in OpenAPI (verified: `/api/late/x` and
  `/api/orders/after/include` -> 200).
- Consequently `for r in app.routes: r.path` **no longer lists API routes**. Use:

```python
from fastapi.routing import iter_route_contexts
for rc in iter_route_contexts(app.routes):
    rc.path, rc.methods, rc.name, rc.endpoint, rc.route      # '/api/orders/{oid}', {'GET'}, 'get_order', ...
```

- `app.url_path_for("get_order", oid=3)` -> `/api/orders/3` still works.
- Sync `def` endpoints/dependencies run in the AnyIO threadpool (`'AnyIO worker thread'`, 40 threads);
  `async def` ones run on the event loop. Put blocking work (scrypt, sqlite3) in `def`, never in `async def`.
- **`from __future__ import annotations` + a dependency alias defined inside a function is a silent bug**
  (`p03b_future_annotations_pitfall.py`): the alias cannot be resolved, FastAPI treats the parameter as a
  query parameter and every request gets `422 {"loc":["query","user"],"msg":"Field required"}`.
  Module-level aliases are fine; inside factories either avoid the future import (Python 3.13 does not need
  it) or use the `x: T = Depends(dep)` default form.
- `add_middleware()` after the first request raises `RuntimeError: Cannot add middleware after an application has started`.
- Unknown JSON body without `Content-Type: application/json` is **not** parsed (`strict_content_type=True`
  default) -> 422 `model_attributes_type`. `httpx`'s `json=` and browsers' `fetch` with the header are fine;
  `curl -d '{...}'` without `-H 'content-type: application/json'` is not.
- `FastAPI(max_body_size=2048)` -> oversized body answers `413 Content Too Large` (verified). Worth setting
  (e.g. 64 KiB) since the dashboard never uploads files.

## 3. Single-admin authentication with no extra dependencies

Design, all executed end-to-end (`p03_auth.py`, `p12_integration.py`):

| concern | choice |
|---|---|
| password hash | `hashlib.scrypt` (OpenSSL 3.5.9), n=2**15, r=8, p=1, 16-byte salt, stored as `scrypt$32768$8$1$<salt_b64>$<hash_b64>`; 70–110 ms per check on this VM |
| comparison | `hmac.compare_digest` on **bytes** for hash, signature, username and CSRF token |
| session | stateless token `v1.<payload_b64url>.<hmac_sha256_b64url>` (157 chars), payload `{sub,sid,iat,exp}`; cookie `HttpOnly; SameSite=Strict; Path=/; Max-Age=ttl; Secure` |
| CSRF | per-session token = `HMAC(key_csrf, sid)`; returned by `POST /api/auth/login` and `GET /api/auth/me`; the SPA echoes it in `X-CSRF-Token` on every non-GET/HEAD/OPTIONS; plus an `Origin` / `Sec-Fetch-Site` check |
| key separation | session signature and CSRF token use different derived keys (a session signature is rejected as CSRF token — asserted) |
| brute force | in-memory counter: 5 failures -> 429 with `Retry-After` for 300 s |
| logout | cookie deleted **and** `sid` added to a revocation set (replaying the old cookie -> 401, asserted) |
| user enumeration | unknown user still runs one scrypt against a dummy hash |

Facts that shaped it (each one executed):

- `hashlib.scrypt(..., n=2**15, r=8, p=1)` **fails with OpenSSL's default memory cap**:
  `ValueError: [digital envelope routines] memory limit exceeded`. Pass `maxmem=` (kit uses 128 MiB).
  Timings here: n=2**14 36 ms, n=2**15 87 ms, n=2**17 420 ms; `pbkdf2_hmac('sha256', 600_000)` 108 ms.
- `hmac.compare_digest(str, str)` raises `TypeError` for non-ASCII strings; a client can send any header value,
  so encode to bytes first (asserted with the header value `한글`).
- The login endpoint is a plain `def` so the ~90 ms scrypt runs in the threadpool, not on the trading loop.
- **FastAPI's default 422 body echoes the request input.** With a mistyped field the *whole body* comes back:
  `{"detail":[{"type":"missing","loc":["body","username"],"msg":"Field required","input":{"password":"hunter2-secret"}}]}`.
  Install the handler at the bottom of the kit (`install_safe_validation_handler`) — after it the body is
  `{"detail":[{"type":"missing","loc":["body","username"],"msg":"Field required"}]}`.
- `response.set_cookie(name, value, max_age=..., path="/", httponly=True, secure=True, samesite="strict")`
  produces `HttpOnly; Max-Age=43200; Path=/; SameSite=strict; Secure`.
  `response.delete_cookie(name, path="/", httponly=True, secure=..., samesite="strict")` produces
  `kia_session=""; expires=...; HttpOnly; Max-Age=0; Path=/; SameSite=strict`.
- Inject `response: Response` as a parameter to set cookies/headers while still returning a model.
- **Behind a TLS-terminating proxy the app sees `scheme=http`** unless forwarded headers are trusted, so
  `Origin == f"{request.url.scheme}://{host}"` fails: browser login -> `403 cross-origin request rejected`.
  With `allowed_origins={"https://ops.example.com"}` -> 200 (`p12_integration.py`). Configure the public
  origin explicitly instead of relying on proxy headers.
- `SameSite=Strict` + `HttpOnly` means JS can never read the cookie and cross-site requests never carry it;
  the CSRF header is defence in depth and also covers same-site-different-origin setups.
- `EventSource` cannot send custom headers, so `GET /api/events` is authenticated by the cookie alone — fine,
  because it is a safe method (verified: 401 without cookie, 200 + `text/event-stream` with it).
- A cookie named `__Host-...` requires `Secure`, `Path=/`, no `Domain` (browser rule, RECALL) — use it only
  when `secure=True`; over plain http in dev keep a non-prefixed name.

Complete module as executed (`docs/research/l5_fastapi/auth_kit.py`):

```python
"""Single-admin auth with zero extra dependencies (stdlib + FastAPI only).

- password hash : hashlib.scrypt, PHC-like string  scrypt$n$r$p$salt_b64$hash_b64
- session cookie: HttpOnly, signed (HMAC-SHA256) token  v1.<payload_b64url>.<sig_b64url>
- CSRF          : per-session token derived by HMAC from the session id; client echoes it in X-CSRF-Token
                  for unsafe methods; plus Origin/Sec-Fetch-Site check
- all secret comparisons via hmac.compare_digest

NOTE: do NOT add `from __future__ import annotations` here: Annotated dependency aliases defined inside
build_auth() (closure locals) would become unresolvable strings and FastAPI would treat them as query params.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, SecretStr

# ---------------------------------------------------------------- password hashing
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P, _DKLEN = 2**15, 8, 1, 32
_MAXMEM = 128 * 1024 * 1024  # n=2**15,r=8 needs ~32 MiB; OpenSSL default cap is 32 MiB -> must raise


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str, *, n: int = _SCRYPT_N, r: int = _SCRYPT_R, p: int = _SCRYPT_P) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=_DKLEN, maxmem=_MAXMEM)
    return f"scrypt${n}${r}${p}${_b64e(salt)}${_b64e(dk)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_s, dk_s = encoded.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = _b64d(salt_s), _b64d(dk_s)
        dk = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected), maxmem=_MAXMEM
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, expected)


# ---------------------------------------------------------------- signed session token
@dataclass(frozen=True, slots=True)
class Session:
    sub: str
    sid: str
    iat: int
    exp: int


class SessionCodec:
    def __init__(self, secret: bytes, *, ttl_seconds: int = 12 * 3600) -> None:
        if len(secret) < 32:
            raise ValueError("session secret must be >= 32 bytes")
        self._secret = secret
        self.ttl = ttl_seconds

    def _sig(self, msg: bytes, purpose: bytes) -> bytes:
        # purpose-separated keys so a session signature can never be replayed as a CSRF token
        key = hmac.new(self._secret, b"purpose:" + purpose, hashlib.sha256).digest()
        return hmac.new(key, msg, hashlib.sha256).digest()

    def issue(self, sub: str, *, now: float | None = None) -> tuple[str, Session]:
        iat = int(now if now is not None else time.time())
        s = Session(sub=sub, sid=secrets.token_urlsafe(18), iat=iat, exp=iat + self.ttl)
        payload = _b64e(json.dumps({"sub": s.sub, "sid": s.sid, "iat": s.iat, "exp": s.exp}, separators=(",", ":")).encode())
        signed = f"v1.{payload}"
        return f"{signed}.{_b64e(self._sig(signed.encode(), b'session'))}", s

    def verify(self, token: str, *, now: float | None = None) -> Session | None:
        try:
            ver, payload, sig = token.split(".")
            if ver != "v1":
                return None
            expected = self._sig(f"{ver}.{payload}".encode(), b"session")
            if not hmac.compare_digest(_b64d(sig), expected):
                return None
            d = json.loads(_b64d(payload))
            s = Session(sub=str(d["sub"]), sid=str(d["sid"]), iat=int(d["iat"]), exp=int(d["exp"]))
        except (ValueError, KeyError, TypeError):  # binascii.Error & JSONDecodeError are ValueError subclasses
            return None
        if (now if now is not None else time.time()) >= s.exp:
            return None
        return s

    def csrf_token(self, session: Session) -> str:
        return _b64e(self._sig(session.sid.encode(), b"csrf"))

    def csrf_ok(self, session: Session, presented: str | None) -> bool:
        if not presented:
            return False
        # compare_digest on str requires ASCII -> compare bytes
        return hmac.compare_digest(presented.encode("utf-8"), self.csrf_token(session).encode("ascii"))


# ---------------------------------------------------------------- FastAPI wiring
@dataclass(slots=True)
class AuthConfig:
    username: str
    password_hash: str
    codec: SessionCodec
    cookie_name: str = "kia_session"  # use "__Host-kia_session" when secure=True in production
    secure: bool = True
    allowed_origins: frozenset[str] = frozenset()  # e.g. {"https://ops.example.com"}; empty -> same-origin only
    max_failures: int = 5
    lockout_seconds: int = 300
    # stateless tokens stay valid until exp even after logout -> keep a revocation set
    # (in production back it with a SQLite table keyed by sid, pruned by exp)
    revoked_sids: set[str] = field(default_factory=set)


class LoginThrottle:
    """In-memory brute-force brake (single process, single admin => global counter is enough)."""

    def __init__(self, max_failures: int, lockout_seconds: int) -> None:
        self.max_failures, self.lockout = max_failures, lockout_seconds
        self.failures, self.locked_until = 0, 0.0

    def check(self, now: float) -> float:
        return max(0.0, self.locked_until - now)

    def fail(self, now: float) -> None:
        self.failures += 1
        if self.failures >= self.max_failures:
            self.locked_until, self.failures = now + self.lockout, 0

    def ok(self) -> None:
        self.failures = 0


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class LoginIn(BaseModel):
    username: str
    password: SecretStr


class SessionOut(BaseModel):
    username: str
    csrf_token: str
    expires_at: int


def build_auth(cfg: AuthConfig) -> tuple[APIRouter, Any, Any]:
    """Returns (auth_router, require_session, require_csrf)."""
    throttle = LoginThrottle(cfg.max_failures, cfg.lockout_seconds)
    # hash of a dummy password so unknown-user logins cost the same as wrong-password logins
    dummy_hash = hash_password(secrets.token_urlsafe(16))

    def require_session(request: Request) -> Session:
        token = request.cookies.get(cfg.cookie_name)
        s = cfg.codec.verify(token) if token else None
        if s is None or s.sid in cfg.revoked_sids:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
        request.state.session = s
        return s

    SessionDep = Annotated[Session, Depends(require_session)]

    def _origin_ok(request: Request) -> bool:
        origin = request.headers.get("origin")
        if origin is None:
            # non-browser clients (curl, tests) send no Origin; browsers always send it on non-GET.
            sfs = request.headers.get("sec-fetch-site")
            return sfs in (None, "same-origin", "none")
        if origin in cfg.allowed_origins:
            return True
        return origin == f"{request.url.scheme}://{request.headers.get('host', '')}"

    def require_csrf(request: Request, session: SessionDep) -> None:
        if request.method in SAFE_METHODS:
            return
        if not _origin_ok(request):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "cross-origin request rejected")
        if not cfg.codec.csrf_ok(session, request.headers.get("x-csrf-token")):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "missing or invalid CSRF token")

    router = APIRouter(prefix="/auth", tags=["auth"])

    def _set_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            cfg.cookie_name, token, max_age=cfg.codec.ttl, path="/", httponly=True, secure=cfg.secure, samesite="strict"
        )

    @router.post("/login", response_model=SessionOut)
    def login(body: LoginIn, request: Request, response: Response) -> SessionOut:
        # sync def on purpose: scrypt blocks ~90 ms, FastAPI runs sync endpoints in the threadpool.
        now = time.time()
        if (wait := throttle.check(now)) > 0:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "too many failed logins", headers={"Retry-After": str(int(wait) + 1)}
            )
        if not _origin_ok(request):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "cross-origin request rejected")
        user_ok = hmac.compare_digest(body.username.encode("utf-8"), cfg.username.encode("utf-8"))
        pw_ok = verify_password(body.password.get_secret_value(), cfg.password_hash if user_ok else dummy_hash)
        if not (user_ok and pw_ok):
            throttle.fail(now)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
        throttle.ok()
        token, s = cfg.codec.issue(cfg.username)
        _set_cookie(response, token)
        response.headers["Cache-Control"] = "no-store"
        return SessionOut(username=s.sub, csrf_token=cfg.codec.csrf_token(s), expires_at=s.exp)

    @router.get("/me", response_model=SessionOut)
    def me(session: SessionDep, response: Response) -> SessionOut:
        response.headers["Cache-Control"] = "no-store"
        return SessionOut(username=session.sub, csrf_token=cfg.codec.csrf_token(session), expires_at=session.exp)

    @router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])
    def logout(session: SessionDep, response: Response) -> None:
        cfg.revoked_sids.add(session.sid)
        response.delete_cookie(cfg.cookie_name, path="/", httponly=True, secure=cfg.secure, samesite="strict")

    return router, require_session, require_csrf


# ---------------------------------------------------------------- 422 handler that never echoes inputs
def install_safe_validation_handler(app: Any) -> None:
    """FastAPI's default 422 body contains `input` (the offending value or the WHOLE body when a field is
    missing) -> a login request with a typo'd field name would echo the password back and into logs."""
    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import JSONResponse

    async def handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"type": e.get("type"), "loc": list(e.get("loc", ())), "msg": e.get("msg")} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    app.add_exception_handler(RequestValidationError, handler)
```

Wiring and client usage as executed:

```python
cfg = AuthConfig(username="admin", password_hash=PW_HASH, codec=SessionCodec(secret_bytes), secure=True,
                 cookie_name="__Host-kia_session", allowed_origins=frozenset({"https://ops.example.com"}))
auth_router, require_session, require_csrf = build_auth(cfg)
public = APIRouter(prefix="/api"); public.include_router(auth_router)
protected = APIRouter(prefix="/api", dependencies=[Depends(require_session), Depends(require_csrf)])
install_safe_validation_handler(app)

r = client.post("/api/auth/login", json={"username": "admin", "password": "..."})   # sets the cookie
csrf = r.json()["csrf_token"]
client.post("/api/kill-switch", headers={"X-CSRF-Token": csrf})                      # 200; without header 403
```

Observed status matrix: no cookie -> 401; wrong password / unknown user -> 401; cookie + GET -> 200;
cookie + POST without token -> 403; bad token -> 403; `Origin: https://evil.example` -> 403;
`Sec-Fetch-Site: cross-site` -> 403; tampered cookie -> 401; 4th bad login -> 429 (`Retry-After: 30` in the
test config) and a correct password is refused while locked.

Limits of the kit, to decide in design: the throttle and the revocation set are in-memory (lost on restart —
a restart therefore re-validates cookies revoked by logout until their `exp`; persist `sid` in SQLite if that
matters); one global lockout counter means an attacker can lock the admin out (acceptable for a private
dashboard, otherwise key the counter by client IP).

## 4. Server-Sent Events

**This FastAPI ships a built-in SSE helper** — `fastapi/sse.py` (241 lines) plus the streaming branch in
`fastapi/routing.py`. Do not add `sse-starlette`; do not hand-roll `StreamingResponse` unless you need a
different heartbeat.

```python
from fastapi.sse import EventSourceResponse, ServerSentEvent, format_sse_event, KEEPALIVE_COMMENT

class ServerSentEvent(BaseModel):
    data: Any = None            # ALWAYS JSON-encoded ("hello" -> data: "hello")
    raw_data: str | None = None # sent verbatim; multi-line -> several data: lines; exclusive with data
    event: str | None = None    # single line
    id: str | None = None       # single line, no NUL
    retry: int | None = None    # ms, >= 0
    comment: str | None = None  # ": text" lines

def format_sse_event(*, data_str=None, event=None, id=None, retry=None, comment=None) -> bytes
KEEPALIVE_COMMENT = b": ping\n\n"      # fastapi.sse._PING_INTERVAL = 15.0 seconds
```

Usage: a **generator** endpoint with `response_class=EventSourceResponse`:

```python
@router.get("/events", response_class=EventSourceResponse)
async def events(last_event_id: Annotated[str | None, Header()] = None) -> AsyncIterator[ServerSentEvent]:
    yield ServerSentEvent(comment="connected", retry=3000)
    yield ServerSentEvent(id="abc-1", event="fill", data=FillModel(...))
```

What the framework does for you (all observed on the wire through a real uvicorn socket, `p04_sse.py`):

- Response headers: `content-type: text/event-stream; charset=utf-8`, `cache-control: no-cache`,
  `x-accel-buffering: no`, chunked.
- **Heartbeat built in**: when the generator yields nothing for `_PING_INTERVAL` seconds it emits `: ping`.
  With the interval patched to 0.3 s, two pings arrived after 0.60 s idle. The value is imported **by value**
  into `fastapi.routing`, so tests must patch `fastapi.routing._PING_INTERVAL` (patching
  `fastapi.sse._PING_INTERVAL` does nothing). It is a private name — there is no public knob. (15 s being below typical reverse-proxy idle
  timeouts is RECALL, not measured.)
- **Disconnect detection is automatic**: when the client closed the connection (stream idle at that moment)
  the generator was cancelled and its `finally` / `with` blocks ran **11 ms** later; a `yield` dependency of
  the route was finalised too (`dep_log == ['dep-enter', 'dep-exit']`). No `request.is_disconnected()` polling
  is needed with the helper. (uvicorn advertises ASGI spec 2.3 for HTTP, so Starlette runs a
  `listen_for_disconnect` task next to the stream.)
- `Last-Event-ID` arrives as a normal header parameter: `last_event_id: Annotated[str | None, Header()] = None`.
- Wire format of the different yield types (verbatim output):

```text
data: {"plain": "dict", "d": 1.1}

data: {"symbol": "005930", "qty": 3, "price": "71200.50", "at": "2026-12-22T09:00:00+09:00"}

event: raw
data: line1
data: line2
id: 7

data: "str is JSON-quoted"

event: dict
data: {"price": 1.1, "f": null}
```

  - plain `dict` -> `jsonable_encoder` -> **`Decimal("1.10")` became the float `1.1`**, NaN became `null`
  - pydantic model -> **`Decimal` stays a string** (`"71200.50"`), datetimes ISO-8601 with offset
  - `ServerSentEvent(data="text")` is JSON-quoted; use `raw_data=` for verbatim text
  - => always yield pydantic models (or `ServerSentEvent(data=<model>)`) for anything holding money.
- With a return annotation `AsyncIterator[OrderOut]` the items are validated/serialised by that model and the
  OpenAPI response gets `text/event-stream` + `itemSchema` (section 7).
- Works unbuffered through `GZipMiddleware` (`text/event-stream` is in its exclusion list) and through
  `@app.middleware("http")` (`p04b_sse_variants.py`: first events after 0.05 s, `x-mw` header present).

Pitfalls (executed):

- **Never raise `HTTPException` inside the generator.** The 200 and headers are already sent; the server logs
  an `ExceptionGroup` and the client sees `RemoteProtocolError: peer closed connection without sending
  complete message body`. Do auth and validation in **dependencies** — those run before the stream starts and
  produce a proper `401 application/json`.
- An open stream blocks uvicorn's graceful shutdown. With `timeout_graceful_shutdown=1` uvicorn cancelled the
  task after 1.17 s, logged `ERROR Cancel 1 running task(s), timeout graceful shutdown exceeded` plus a
  traceback, and the client got `RemoteProtocolError`. With `timeout_graceful_shutdown=None` (the default) it
  waits forever. Clean way: end the streams yourself first (`bus.close()` below ended the stream in 1 ms and
  the server then stopped in 0.16 s).
- `httpx.ASGITransport` (and `httpx2.ASGITransport`) **buffer the whole response**: a never-ending stream
  hangs both `.get()` and `.stream()` (`p13_asgitransport_stream.py`, `TimeoutError`). Finite streams work.
  Test live streams with `TestClient` (it does stream) or a real uvicorn on port 0.

Event bus + endpoint as executed (`docs/research/l5_fastapi/sse_kit.py`). Event ids are `<boot>-<seq>`; reconnecting
with a known id replays the missed events from a bounded backlog; an unknown / too old / foreign-boot id gets
one `event: reset` so the SPA re-fetches its REST snapshot; a subscriber whose queue overflows is dropped and
recovers through the same resume path:

```python
"""In-process event bus + SSE endpoint using FastAPI's built-in fastapi.sse helper.

Event ids are "<boot>-<seq>": `boot` changes on every process start, `seq` is monotonic.
A client reconnecting with Last-Event-ID gets the missed events replayed from a bounded backlog;
if the id is unknown (server restarted, or fell out of the backlog) it gets one `reset` event and must
re-fetch its REST snapshot.
"""
import asyncio
import secrets
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent


@dataclass(frozen=True, slots=True)
class BusEvent:
    seq: int
    event: str
    data: Any


_CLOSE = object()


class Subscription:
    def __init__(self, bus: "EventBus", maxsize: int) -> None:
        self._bus = bus
        self.queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=maxsize)
        self.overflowed = False

    def _offer(self, item: Any) -> None:
        if self.overflowed:
            return
        try:
            self.queue.put_nowait(item)
        except asyncio.QueueFull:
            # slow consumer: drop it; the browser reconnects with Last-Event-ID and replays from the backlog
            self.overflowed = True
            while not self.queue.empty():
                self.queue.get_nowait()
            self.queue.put_nowait(_CLOSE)

    def __enter__(self) -> "Subscription":
        return self

    def __exit__(self, *exc: object) -> None:
        self._bus._subs.discard(self)

    def __aiter__(self) -> "Subscription":
        return self

    async def __anext__(self) -> BusEvent:
        item = await self.queue.get()
        if item is _CLOSE:
            raise StopAsyncIteration
        return item


class EventBus:
    """Single event loop only: publish() must be called from the loop thread (use loop.call_soon_threadsafe otherwise)."""

    def __init__(self, *, backlog: int = 1000, subscriber_queue: int = 256) -> None:
        self.boot = secrets.token_hex(4)
        self._seq = 0
        self._backlog: deque[BusEvent] = deque(maxlen=backlog)
        self._subs: set[Subscription] = set()
        self._subscriber_queue = subscriber_queue
        self.closed = False

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def format_id(self, seq: int) -> str:
        return f"{self.boot}-{seq}"

    def publish(self, event: str, data: Any) -> BusEvent:
        self._seq += 1
        ev = BusEvent(self._seq, event, data)
        self._backlog.append(ev)
        for sub in tuple(self._subs):
            sub._offer(ev)
        return ev

    def subscribe(self, last_event_id: str | None = None) -> tuple[Subscription, list[BusEvent], bool]:
        """Returns (subscription, replay, reset). Atomic w.r.t. publish() because nothing awaits in here."""
        sub = Subscription(self, self._subscriber_queue)
        replay: list[BusEvent] = []
        reset = False
        if last_event_id:
            boot, _, seq_s = last_event_id.partition("-")
            oldest = self._backlog[0].seq if self._backlog else self._seq + 1
            if boot != self.boot or not seq_s.isdigit() or int(seq_s) > self._seq or int(seq_s) < oldest - 1:
                reset = True
            else:
                replay = [e for e in self._backlog if e.seq > int(seq_s)]
        if self.closed:
            sub.queue.put_nowait(_CLOSE)
        else:
            self._subs.add(sub)
        return sub, replay, reset

    def close(self) -> None:
        """Ends every open stream (call BEFORE asking uvicorn to exit, otherwise it waits for them)."""
        self.closed = True
        for sub in tuple(self._subs):
            sub.overflowed = False
            try:
                sub.queue.put_nowait(_CLOSE)
            except asyncio.QueueFull:
                sub._offer(_CLOSE)


def build_sse_router(bus: EventBus, *, retry_ms: int = 3000) -> APIRouter:
    router = APIRouter()

    @router.get("/events", response_class=EventSourceResponse)
    async def events(
        request: Request,
        last_event_id: Annotated[str | None, Header()] = None,  # -> "Last-Event-ID" request header
    ) -> AsyncIterator[ServerSentEvent]:
        sub, replay, reset = bus.subscribe(last_event_id)
        with sub:  # removed from the bus on normal end, client disconnect (cancellation) or error
            yield ServerSentEvent(comment="connected", retry=retry_ms)
            if reset:
                yield ServerSentEvent(event="reset", data={"reason": "unknown_last_event_id"})
            for ev in replay:
                yield ServerSentEvent(id=bus.format_id(ev.seq), event=ev.event, data=ev.data)
            async for ev in sub:
                yield ServerSentEvent(id=bus.format_id(ev.seq), event=ev.event, data=ev.data)

    return router
```

Observed (`p04_sse.py`):

```text
dep-denied: 401 application/json {"detail":"nope"}
raise-in-generator client error: RemoteProtocolError peer closed connection without sending complete message body (incomplete chunked read)
subscribers while connected: 1
2 pings after 0.60s idle
live lines: [': connected', 'retry: 3000', '', 'event: fill', 'data: {"symbol":"005930","qty":1,"price":"71200","at":"2026-12-22T00:00:00Z"}', 'id: 64ae6d88-1', '', 'event: log', 'data: {"msg": "hello"}', 'id: 64ae6d88-2', '', ': ping', '', ': ping']
after client close: subscribers=0 detected in 0.011s; dep_log=['dep-enter', 'dep-exit']
resume from 64ae6d88-2 -> ['event: tick', 'data: {"i": 0}', 'id: 64ae6d88-3', 'event: tick', 'data: {"i": 1}', 'id: 64ae6d88-4', 'event: tick', 'data: {"i": 2}', 'id: 64ae6d88-5']
resume too old: [': connected', 'retry: 3000', '', 'event: reset', 'data: {"reason": "unknown_last_event_id"}']
resume other boot: [': connected', 'retry: 3000', '', 'event: reset', 'data: {"reason": "unknown_last_event_id"}']
resume garbage: [': connected', 'retry: 3000', '', 'event: reset', 'data: {"reason": "unknown_last_event_id"}']
httpx2 sse events: [ServerSentEvent(event='message', data='{"plain": "dict", "d": 1.1}', id='', retry=None), ServerSentEvent(event='message', data='{"symbol": "005930", "qty": 3, "price": "71200.50", "at": "2026-12-22T09:00:00+09:00"}', id='', retry=None), ServerSentEvent(event='raw', data='line1\nline2', id='7', retry=None), Se
overflowed subscriber stream ends immediately: [] True
bus.close() ended the stream in 0.001s; tail=['retry: 3000', '']
server shutdown after bus.close(): 0.14s
```

Manual alternative (also executed in `p04b_sse_variants.py`, only needed for a custom heartbeat):
`StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`
with `asyncio.wait_for(queue.get(), timeout=hb)` -> on `TimeoutError` check `await request.is_disconnected()` and
`yield b": hb\n\n"`. Disconnect was detected in 11 ms as well (Starlette cancels the stream task).

Clients: `httpx2.AsyncClient().sse(url)` yields parsed `ServerSentEvent(event, data, id, retry)` objects with
`.json()` (executed); note it carries the last seen `id` forward onto later events, as the SSE spec says.
Browser side (RECALL, not executable here): `new EventSource("/api/events")` sends cookies same-origin,
reconnects after `retry` ms and sends `Last-Event-ID` automatically; HTTP/1.1 browsers allow ~6 connections
per origin, so one EventSource per tab, multiplex all topics over it.

Publishing from a non-loop thread: `loop.call_soon_threadsafe(bus.publish, "evt", data)` (executed in p13).

## 5. Serving the built SPA next to `/api`

**Built in**: `app.frontend(path, *, directory, fallback="auto", check_dir="auto")` (also on `APIRouter`).
Frontend routes are "low priority": normal path operations are matched first regardless of registration order.

```python
app = FastAPI(docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
app.include_router(api)
app.frontend("/", directory="web/dist")      # fallback: "auto" | "index.html" | "404.html" | None
```

Observed behaviour of `fallback="auto"` with an `index.html` in the directory (`p07_spa.py`):

| request | result |
|---|---|
| `GET /`, `/index.html` | 200 `text/html`, `etag` + `last-modified`, conditional GET -> 304 |
| `GET /assets/app-abc123.js` | 200 `text/javascript` |
| `GET /positions/005930` with `Accept: text/html` (browser navigation) | **200 index.html** |
| same path with `Accept: application/json` or `*/*` (fetch, curl) | **404 JSON** `{"detail":"Not Found"}` |
| `GET /assets/missing.js` (`*/*`) | 404 JSON (not the shell) |
| `GET /api/ping` | 200 from the API |
| `GET /api/nope` JSON | 404 JSON |
| `GET /api/nope` with `Accept: text/html` | 200 index.html (only when a human types an unknown API URL) |
| `GET /api/orders` where only POST exists | 405 + `Allow: POST` |
| `POST /positions` | 404 |
| `HEAD /` | 200, empty body |
| `/%2e%2e/secret.txt`, `/..%2fsecret.txt` | 404 (no traversal) |
| a symlink inside `dist` pointing outside it | 404 (`p15_small_checks.py`) |
| frontend in OpenAPI | no |

- The index fallback is keyed on the **`Accept` header containing `text/html`**, not on the path. Tests that
  expect the shell must send that header.
- Missing directory: `RuntimeError: Frontend directory '...' does not exist` at `app.frontend()` time. With
  `FASTAPI_ENV=development` it is only a warning, but the first request then fails with a 500 — in dev either
  build once or skip registering the frontend when the directory is absent. `check_dir=False` skips the check.
- No `Cache-Control` is set. Add a pure-ASGI middleware (executed, in `p07_spa.py`):
  `/assets/*` 200 -> `public, max-age=31536000, immutable`; `text/html` -> `no-cache`; `/api/*` -> `no-store`.
- Keep docs/schema under `/api/...` so they do not collide with client-side routes (`/openapi.json` -> 404).
- Adding a catch-all `@app.api_route("/api/{rest:path}")` to force JSON 404s for navigations also turns the
  405 above into a 404 — not worth it.

Classic alternative (also executed; needed only on an older FastAPI): subclass `StaticFiles`, mount last.
It keys on the path instead of `Accept`, so `fetch('/positions/1')` gets the shell with 200:

```python
class SPAStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:      # starlette.exceptions.HTTPException
            if exc.status_code != 404 or scope["method"] not in ("GET", "HEAD"):
                raise
            if path.startswith(("api/", "assets/")) or "." in path.rsplit("/", 1)[-1]:
                raise
            return await super().get_response("index.html", scope)

app.mount("/", SPAStaticFiles(directory=dist, html=True), name="spa")   # MUST be the last registration
```

## 6. uvicorn inside an existing asyncio program

Executed in `p05_uvicorn_embed.py`, `p06_signals.py`, `p11_misc.py`, `p12_integration.py`.

Signatures read from the installed source:

```python
uvicorn.Config(app, host="127.0.0.1", port=8000, uds=None, fd=None, loop="auto", http="auto", http2=False,
               ws="auto", lifespan="auto", log_config=LOGGING_CONFIG, log_level=None, access_log=True,
               proxy_headers=True, forwarded_allow_ips=None, server_header=True, date_header=True,
               root_path="", limit_concurrency=None, timeout_keep_alive=5,
               timeout_graceful_shutdown=None, timeout_lame_duck=0, ...)
server = uvicorn.Server(config)
await server.serve(sockets=None)       # attributes: .started .should_exit .force_exit .servers
```

Helper as executed (`docs/research/l5_fastapi/uvicorn_embed.py`):

```python
"""Run uvicorn inside an existing asyncio program (no uvicorn.run, no signal hijacking)."""
import asyncio
import contextlib
import socket
from collections.abc import AsyncIterator, Iterator
from typing import Any

import uvicorn


class EmbeddedServer(uvicorn.Server):
    """uvicorn.Server.serve() wraps itself in capture_signals(), which replaces the process-wide SIGINT/SIGTERM
    handlers (signal.signal) for as long as it runs and RE-RAISES the captured signal after shutdown.
    The host program owns signals, so make it a no-op."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield

    @property
    def bound_port(self) -> int:
        return self.servers[0].sockets[0].getsockname()[1]


class WebStartupError(RuntimeError):
    pass


def make_server(app: Any, *, host: str = "127.0.0.1", port: int = 0, graceful_timeout: int = 10) -> EmbeddedServer:
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        lifespan="on",  # "auto" swallows lifespan exceptions and serves anyway
        log_config=None,  # keep the host program's logging config (default would dictConfig uvicorn's)
        access_log=False,
        timeout_graceful_shutdown=graceful_timeout,  # None (default) = wait forever for open SSE/WebSocket
        proxy_headers=False,  # enable (+ forwarded_allow_ips) only behind a trusted reverse proxy
        server_header=False,
    )
    return EmbeddedServer(config)


async def _serve_guarded(server: uvicorn.Server, sockets: list[socket.socket] | None) -> None:
    try:
        await server.serve(sockets=sockets)
    except SystemExit as exc:  # uvicorn calls sys.exit(3) on lifespan/bind failure
        raise WebStartupError(f"uvicorn exited during startup (code {exc.code})") from None


@contextlib.asynccontextmanager
async def running_server(
    app: Any, *, host: str = "127.0.0.1", port: int = 0, graceful_timeout: int = 10
) -> AsyncIterator[EmbeddedServer]:
    server = make_server(app, host=host, port=port, graceful_timeout=graceful_timeout)
    task = asyncio.create_task(_serve_guarded(server, None), name="uvicorn")
    try:
        while not server.started:
            if task.done():
                task.result()  # raises WebStartupError
                raise WebStartupError("uvicorn stopped before startup completed")
            await asyncio.sleep(0.01)
        yield server
    finally:
        server.should_exit = True
        # shield: if the host task is being cancelled we still want uvicorn to finish its shutdown
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.shield(task)
```

```python
async with running_server(app, host="0.0.0.0", port=8000) as server:   # port=0 -> server.bound_port
    await stop_event.wait()
    bus.close()                    # 1) end SSE streams
# 2) leaving the block sets should_exit and awaits uvicorn's own shutdown (in-flight requests finish, then lifespan shutdown)
```

Why each piece exists (all observed):

- **Signals.** `uvicorn.Server.serve()` installs its own `signal.signal` handlers for SIGINT/SIGTERM while it
  runs and **re-raises the captured signal after shutdown**. Three runs of the same child program:

```text
--- mode=default returncode=0
    READY 21022
    HOST handler got SIGTERM
    first to finish: host stop event
    uvicorn stopped; host doing its own cleanup (orders flushed, db closed)
    HOST handler got SIGTERM
    EXIT CLEAN
--- mode=embedded returncode=0
    READY 21155
    HOST handler got SIGTERM
    first to finish: host stop event
    uvicorn stopped; host doing its own cleanup (orders flushed, db closed)
    EXIT CLEAN
--- mode=default-nohandler returncode=-15
    READY 21316
```

  i.e. with the stock `Server` and the host's own `loop.add_signal_handler`, the host handler fires **twice**;
  with the stock `Server` and no host handler the process is **killed by the re-raised SIGTERM (rc -15) before
  the host's cleanup runs** — for a trading agent that means open orders/DB are not flushed.
  `EmbeddedServer.capture_signals` as a no-op gives exactly one delivery to the host.
- **Startup failures are `SystemExit(3)`.** A raising lifespan, or a port already in use, makes uvicorn call
  `sys.exit(3)` inside the task. `_serve_guarded` converts that into `WebStartupError`; unguarded, the
  `SystemExit` would tear down the whole asyncio program. (In the port-in-use case the app lifespan had already
  started and is shut down again before the exit.)
- **`lifespan="on"`**: the default `"auto"` logs a failing lifespan and serves anyway.
- **`log_config=None`**: the default calls `logging.config.dictConfig(uvicorn's config)` in `Config.__init__`.
  With `None` the `uvicorn.error` / `uvicorn.access` loggers simply propagate to the host's logging setup.
- **`timeout_graceful_shutdown`**: bounds the wait for open connections (SSE!). Default `None` = wait forever.
- **`proxy_headers`**: uvicorn's default is `True` with `forwarded_allow_ips = $FORWARDED_ALLOW_IPS or
  "127.0.0.1,::1"`. Verified: a request from 127.0.0.1 with `X-Forwarded-Proto: https`,
  `X-Forwarded-For: 203.0.113.9` is seen as `scheme=https, client=203.0.113.9`; with `proxy_headers=False`
  as `http / 127.0.0.1`. A reverse proxy in another container is **not** 127.0.0.1, so its headers are
  ignored unless you list its address — hence the explicit `allowed_origins` in section 3.
- Port 0 works: `server.servers[0].sockets[0].getsockname()[1]`. Alternative when the port must be known before
  startup: bind a socket yourself and `await server.serve(sockets=[sock])` (verified; uvicorn closes the socket
  on shutdown and does not log the "running on" line).
- Graceful shutdown lets an in-flight request finish: a 0.5 s request started before `should_exit=True`
  returned 200, total shutdown 0.44 s; lifespan shutdown ran afterwards.
- Cancelling the host task that sits inside `running_server` still shuts uvicorn down cleanly (`asyncio.shield`).
- uvicorn ran on the host's plain asyncio loop with `HttpToolsProtocol`; `Config(loop=...)` only matters for
  `uvicorn.run()` / `Server.run()`, which this project must not call.
- A ticker task kept running at its 10 ms cadence while the server served requests (55 ticks in ~0.6 s).

## 7. JSON serialisation of Decimal / datetime, and OpenAPI export

Executed in `p08_json_openapi.py`. The same payload through different return paths:

```text
/api/typed             200 {"order_id":"A1","price":"71200.50","ratio":0.1234,"qty":3,"placed_at":"2026-12-22T09:00:01.123456+09:00","naive_at":"2026-12-22T09:00:01","day":"2026-12-22","elapsed":"PT1M30S"}
/api/typed-list        200 [{"order_id":"A1","price":"71200.50","ratio":0.1234,"qty":3,"placed_at":"2026-12-22T09:00:01.123456+09:00","naive_at":"2026-12-22T09:00:01","day":"2026-12-22","elapsed":"PT1M30S"}]
/api/untyped           200 {"order_id":"A1","price":71200.5,"ratio":0.1234,"qty":3,"placed_at":"2026-12-22T09:00:01.123456+09:00","naive_at":"2026-12-22T09:00:01","day":"2026-12-22","elapsed":90.0}
/api/untyped-model     200 {"wrapped":{"order_id":"A1","price":"71200.50","ratio":0.1234,"qty":3,"placed_at":"2026-12-22T09:00:01.123456+09:00","naive_at":"2026-12-22T09:00:01","day":"2026-12-22","elapsed":"PT1M30S"}}
/api/raw-jsonresponse  500 Internal Server Error
sse typed items: 'data: {"order_id":"A1","price":"71200.50","ratio":0.1234,"qty":3,"placed_at":"2026-12-22T09:00:01.123456+09:00","naive_at":"2026-12-22T09:00:01","day":"2026-12-22","elapsed":"PT1M30S"}\n\n'
POST str decimal : 201 71200.5
POST num decimal : 201 71200.5
POST float 0.1+0.2: 422 {"detail":[{"type":"decimal_max_digits","loc":["body","price"],"msg":"Decimal input should have no more than 12 digits in total","input":0.30000000000000004,"ct
POST without Content-Type (strict_content_type default): 422 {"detail":[{"type":"model_attributes_type","loc":["body"],"msg":"Input should be a valid dictionary or object to extract fields from","input
POST 5000 bytes with max_body_size=2048: 413 Content Too Large
```

Rules that follow:

- **Always declare the return type (or `response_model=`).** Then pydantic serialises: `Decimal` -> JSON
  **string** preserving scale (`"71200.50"`), aware `datetime` -> ISO-8601 with offset
  (`2026-12-22T09:00:01.123456+09:00`, UTC as `...Z`), `date` -> `2026-12-22`, `timedelta` -> `PT1M30S`.
- Without a declared type a `dict` goes through `jsonable_encoder`: `Decimal` -> **float** (`71200.5`; integral
  values -> int), `timedelta` -> float seconds (`90.0`). Silent precision/format drift between endpoints.
- `JSONResponse({"price": Decimal("1.5")})` -> 500 (stdlib `json.dumps` raises `TypeError: Object of type Decimal is not JSON serializable`).
  For hand-built responses use `Model.model_dump(mode="json")` or `TypeAdapter(T).dump_json(...)`.
- `Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]` emits a JSON number and
  types it as `number` in OpenAPI — use only for chart series; money and prices stay strings (or `int` KRW).
- `AwareDatetime` rejects naive datetimes (`timezone_aware` error). Naive datetimes serialise without an
  offset (`2026-12-22T09:00:01`) and the browser will read them as local time — forbid them in API models.
- Requests: a `Decimal` field accepts JSON strings and numbers; `0.1 + 0.2` sent as a float arrived as
  `0.30000000000000004` and failed `max_digits` — the SPA must send decimal **strings**.
- Round trip `Model.model_validate_json(m.model_dump_json()) == m` holds (Decimal scale and tz preserved).
- Korean text is emitted as UTF-8, not `\u` escapes.

OpenAPI:

```python
schema = app.openapi()          # dict, cached on app.openapi_schema; no server, no lifespan needed
Path("openapi.json").write_text(json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
```

- `schema["openapi"] == "3.1.0"`; identical to what `GET /api/openapi.json` serves.
- `app.openapi()` still works with `docs_url=None, openapi_url=None` (docs hidden in production, schema still
  exportable in CI for the TypeScript client).
- `FastAPI(generate_unique_id_function=lambda route: route.name)` gives `operationId` == function name
  (`typed`, `create`, ...). Colliding names emit `UserWarning: Duplicate Operation ID`.
- Schema shapes: output `Decimal` -> `{"type":"string"}`; input `Decimal` ->
  `{"anyOf":[{"type":"number"},{"type":"string"}]}`; `datetime` -> `format: date-time`; `timedelta` ->
  `format: duration`.
- A model used as both request and response with a `Decimal` field is split into `Money-Input` /
  `Money-Output` components. `FastAPI(separate_input_output_schemas=False)` keeps a single `Money` (with the
  input-style `anyOf`). Simplest: separate `XxxIn` / `XxxOut` models, as the probe does.
- SSE endpoint with `-> AsyncIterator[OrderOut]`: response content `text/event-stream` with an `itemSchema`
  whose `data` has `contentSchema: {"$ref": "#/components/schemas/OrderOut"}`. `itemSchema` is an OpenAPI 3.2
  keyword inside a 3.1.0 document; whether the chosen TS generator understands it is UNTESTED.

## 8. Testing

Executed: `p10_tests/` (`pytest -q` -> 9 passed with `filterwarnings = error`).

`pytest.ini` used:

```ini
[pytest]
asyncio_mode = auto
asyncio_default_fixture_loop_scope = function
filterwarnings = error
```

### 8.1 `TestClient` (sync)

```python
from fastapi.testclient import TestClient      # == starlette.testclient.TestClient
TestClient(app, base_url="http://testserver", raise_server_exceptions=True, root_path="", backend="asyncio",
           backend_options=None, cookies=None, headers=None, follow_redirects=True, client=("testclient", 50000))
```

- It is an **`httpx2.Client`** (`isinstance(c, httpx.Client)` is False). Responses are `httpx2.Response`;
  catch `httpx2.*` exceptions, not `httpx.*`. It also has `.sse(url)` and `.stream(...)`.
- Lifespan runs **only** inside `with TestClient(app) as c:`.
- It streams: reading 3 lines of an endless SSE response and leaving the `with c.stream(...)` block cancelled
  the app-side generator (`open=0` afterwards).
- `raise_server_exceptions=False` -> a crashing endpoint gives a 500 response instead of raising.
- Cookie jar: server-set cookies are stored for domain `testserver.local`. `c.cookies.set(name, value)`
  without a domain **adds a second cookie** (domain `""`) instead of replacing — call `c.cookies.clear()` first.
- **`Secure` cookies are not sent back over `http://testserver`** (login 200, next request 401). Use
  `TestClient(app, base_url="https://testserver")` when testing with `secure=True`.
- Per-request `cookies=` emits `DeprecationWarning`; a `timeout=` argument emits
  `StarletteDeprecationWarning` (both observed) — with `filterwarnings = error` they fail the test.

### 8.2 `httpx.ASGITransport` + `AsyncClient` (async)

`httpx.ASGITransport(app, raise_app_exceptions=True, root_path="", client=("127.0.0.1", 123))`

- sends **no lifespan events and no `scope["state"]`** -> lifespan state and lifespan dependencies are missing;
- buffers the entire response (no endless SSE, section 4);
- `raise_app_exceptions=True` re-raises the app's exception in the test; `False` -> 500.

Running the lifespan "by hand" with `async with app.router.lifespan_context(app)` inside a pytest-asyncio
fixture **fails at teardown** when the lifespan holds an anyio task group, because fixture setup and teardown
run in different tasks: `RuntimeError: Attempted to exit cancel scope in a different task than it was entered
in` (`p10_tests/naive_lifespan_fixture_fails.py`, kept as a failing demonstration, not collected by default).
The helper below drives the ASGI lifespan protocol in one dedicated task and injects the state
(`docs/research/l5_fastapi/p10_tests/asgi_testkit.py`):

```python
"""Test helpers: run an ASGI app's lifespan (protocol-level, in its own task) and talk to it via httpx.ASGITransport."""
import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Any

import httpx


class LifespanManager:
    """Minimal stand-in for the `asgi-lifespan` package (not installed).

    - speaks the ASGI lifespan protocol, so startup/shutdown run exactly like under uvicorn
    - runs the app's lifespan in ONE dedicated task (task groups inside the lifespan stay happy even when
      pytest-asyncio runs fixture setup / teardown in different tasks)
    - exposes `.app`: a wrapper that injects the lifespan state into every http/websocket scope, because
      httpx.ASGITransport sends neither lifespan events nor `scope["state"]`
    """

    def __init__(self, app: Any, *, timeout: float = 10.0) -> None:
        self._app = app
        self._timeout = timeout
        self.state: dict[str, Any] = {}
        self._to_app: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._from_app: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    async def app(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            scope = {**scope, "state": dict(self.state)}  # shallow copy per request, like uvicorn
        await self._app(scope, receive, send)

    async def _run(self) -> None:
        scope = {"type": "lifespan", "asgi": {"version": "3.0", "spec_version": "2.0"}, "state": self.state}
        try:
            await self._app(scope, self._to_app.get, self._from_app.put)
        except BaseException as exc:  # surfaced through _expect
            await self._from_app.put({"type": "lifespan.crashed", "exc": exc})
            raise

    async def _expect(self, ok: str) -> None:
        msg = await asyncio.wait_for(self._from_app.get(), self._timeout)
        if msg["type"] == ok:
            return
        if msg["type"] == "lifespan.crashed":
            raise msg["exc"]
        raise RuntimeError(f"lifespan failed: {msg}")

    async def __aenter__(self) -> "LifespanManager":
        self._task = asyncio.create_task(self._run(), name="asgi-lifespan")
        await self._to_app.put({"type": "lifespan.startup"})
        try:
            await self._expect("lifespan.startup.complete")
        except BaseException:
            self._task.cancel()
            with contextlib.suppress(BaseException):
                await self._task
            raise
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self._task is not None
        await self._to_app.put({"type": "lifespan.shutdown"})
        try:
            await self._expect("lifespan.shutdown.complete")
        finally:
            with contextlib.suppress(BaseException):
                await asyncio.wait_for(self._task, self._timeout)


@contextlib.asynccontextmanager
async def app_client(app: Any, *, base_url: str = "https://testserver", **client_kw: Any) -> AsyncIterator[httpx.AsyncClient]:
    """https base_url so that `Secure` cookies round-trip in the client's cookie jar."""
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url=base_url, **client_kw) as client:
            yield client
```

```python
@pytest_asyncio.fixture
async def client():
    app = create_app()
    app.dependency_overrides[get_broker] = lambda: Broker("fake")
    async with app_client(app) as c:          # https base_url -> Secure cookies round-trip
        yield c
```

- `app.dependency_overrides[dep] = replacement` works for request dependencies; for **lifespan-scoped**
  dependencies it must be set **before** the lifespan starts (verified: the real `get_pool` was never opened).
- Startup failure surfaces as `RuntimeError("lifespan failed: {... 'lifespan.startup.failed' ...}")`.

### 8.3 Real socket

For SSE, shutdown and proxy-header tests use `running_server(app)` (port 0) + a normal `httpx.AsyncClient` —
that is what `p04`, `p05`, `p11`, `p12`, `p14` do. Measured cost per server: start ≈ 27 ms, stop ≈ 190 ms
(uvicorn's shutdown path contains fixed 0.1 s sleeps), so share one server per test module when possible.

## 9. pydantic-settings

Executed in `p09_settings.py`.

```python
from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

class KiwoomSettings(BaseModel):          # nested groups are plain BaseModel
    app_key: SecretStr
    app_secret: SecretStr
    account_no: str
    mock: bool = True

class WebSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=0, le=65535)
    admin_password_hash: SecretStr
    session_secret: SecretStr = Field(min_length=32)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KIA_", env_nested_delimiter="__", env_file=".env",
                                      env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True)
    env: Literal["dev", "paper", "live"] = "dev"
    max_order_krw: Decimal = Decimal("1000000")
    symbols: Annotated[list[str], NoDecode] = []      # + a mode="before" validator splitting on ","
    telegram_bot_token: SecretStr | None = None
    kiwoom: KiwoomSettings
    web: WebSettings
```

Environment names: `KIA_ENV`, `KIA_SYMBOLS=005930, 000660`, `KIA_KIWOOM__APP_KEY`, `KIA_WEB__PORT`, ...

Verified behaviour:

- Priority: **init kwargs > process env > `.env` > secrets dir > defaults**. Env beats `.env` per leaf
  (`KIA_WEB__PORT` from env while `KIA_KIWOOM__APP_KEY` still came from `.env`).
- Names are case-insensitive (`kia_web__port` worked).
- `.env` parsing: `# comments`, `export KEY=...`, quoted values with spaces, and an unquoted value containing
  `$` (`scrypt$32768$8$1$...`) all came through literally — the password hash can live in `.env` unquoted.
  (Docker Compose's own `.env` interpolation of `$` is a different parser — UNTESTED; escape as `$$` there or
  use `env_file:`/secrets.)
- A missing `.env` is silently ignored (you then get the normal "field required" errors).
- **`extra` defaults to `"forbid"` for `BaseSettings`**, and then *every* unknown key in `.env` — even one
  without the prefix (`UNRELATED=1`) — raises `extra_forbidden`. Set `extra="ignore"` because the `.env` is
  shared with Docker Compose and other tools.
- `SecretStr`: `repr()` and `model_dump_json()` print `**********`; `.get_secret_value()` returns the value;
  `model_dump()` keeps `SecretStr` objects; returning one from an endpoint also yields `"**********"`.
- **`hide_input_in_errors=True`** keeps secret inputs out of `str(ValidationError)` (without it a missing
  `app_secret` printed the sibling `app_key`). `e.errors()` still contains inputs — log
  `e.errors(include_input=False)`.
- `list[str]` from env expects JSON (`'["005930","000660"]'`); `005930,000660` raises `SettingsError` unless
  the field is `Annotated[list[str], NoDecode]` with a splitting validator.
- A whole nested group can be given as JSON (`KIA_KIWOOM='{"app_key": ...}'`) and a leaf env var overrides it.
- Empty env var (`KIA_WEB__PORT=`) is a value -> `int_parsing` error; `env_ignore_empty=True` makes it fall
  back to the default. Compose passes empty strings for unset `${VAR}` — turn this on.
- `secrets_dir="/run/secrets"`: file name = prefixed name (`kia_telegram_bot_token`), trailing newline stripped.
- Tests: `Settings(_env_file=None, ...)` disables the dotenv file, but **process env still applies** (the
  nested `web.port` came from `os.environ` even though `web={...}` was passed as a kwarg) — clear `KIA_*`
  with `monkeypatch.delenv` in tests.
- `@lru_cache def get_settings()` + `Depends(get_settings)` + `app.dependency_overrides[get_settings]` works;
  `get_settings.cache_clear()` between tests.
- `frozen=True` in the config makes the instance immutable (`frozen_instance` error).
- Other config keys present in 2.16.4 (seen in source, not exercised): `env_prefix_target`,
  `dotenv_filtering` (`"match_prefix"` / `"only_existing"`), `env_file_depth`, `env_nested_max_split`,
  `secrets_dir_missing`, `secrets_prefix`, `secrets_nested_delimiter`, `nested_model_default_partial_update`.

## 10. Other verified bits

- Error envelope: `@app.exception_handler(DomainError)` -> custom 409 JSON; `@app.exception_handler(Exception)`
  -> custom 500 JSON body (the exception is still re-raised to the server log / `TestClient` unless
  `raise_server_exceptions=False`).
- `TrustedHostMiddleware(allowed_hosts=[...])`: wrong `Host` -> `400 Invalid host header`.
- `CORSMiddleware(allow_origins=["http://localhost:5173"], allow_credentials=True, allow_methods=[...],
  allow_headers=["X-CSRF-Token", "Content-Type"])`: preflight from the allowed origin -> 200 with
  `access-control-allow-credentials: true`; other origin -> `400 Disallowed CORS origin`. Production is
  same-origin (SPA served by FastAPI) so no CORS middleware is needed; in dev prefer the Vite proxy so the
  cookie stays same-origin (the Vite side is UNTESTED here).
- Native telemetry (`FastAPI(telemetry={...})`) is inert unless an OpenTelemetry provider is configured or
  `FASTAPI_OTEL_AUTO_CONFIGURE=true`; when active its "logs" signal records validation failures — do not
  enable it without checking what it captures (read in source, not exercised).

## 11. DO / DO NOT

DO
- build the app with a factory `create_app(deps...)`; hand in engine/DB/bus owned by the host program.
- run uvicorn with `EmbeddedServer` + `running_server()`; `lifespan="on"`, `log_config=None`,
  `timeout_graceful_shutdown=<n>`; convert `SystemExit` to an exception.
- shut down in this order: stop producing -> `bus.close()` -> `server.should_exit = True` -> await server -> close DB.
- declare a return type on every JSON endpoint; use `Decimal` (string on the wire) or `int` KRW, and
  `AwareDatetime` (KST or UTC) in API models; separate `XxxIn` / `XxxOut` models.
- use `fastapi.sse.EventSourceResponse` + `ServerSentEvent`; yield pydantic models; authenticate in dependencies.
- give every SSE event an id and support `Last-Event-ID` with a bounded backlog and a `reset` event.
- use `app.frontend("/", directory=...)`; keep the API, docs and schema under `/api`; add cache headers.
- protect writes with session cookie + `X-CSRF-Token` + Origin check; configure the public origin explicitly.
- install the input-free 422 handler; set `max_body_size`.
- use `Settings` with `env_prefix`, `env_nested_delimiter="__"`, `extra="ignore"`, `hide_input_in_errors=True`,
  `env_ignore_empty=True`, `SecretStr` for every credential.
- test with `with TestClient(app, base_url="https://testserver")` or `app_client(app)`; real socket for SSE/shutdown.
- enumerate routes with `fastapi.routing.iter_route_contexts(app.routes)`.

DO NOT
- call `uvicorn.run()` / `Server.run()` or the stock `Server.serve()` from the agent process (signal hijack,
  re-raised SIGTERM kills the process before cleanup).
- rely on `itsdangerous`, `python-multipart`, `sse-starlette`, `asgi-lifespan`, `orjson`, `jinja2` — not installed.
- use `SessionMiddleware`, `Form()`, `OAuth2PasswordRequestForm`, `ORJSONResponse`, `@app.on_event`.
- raise `HTTPException` inside an SSE generator, or return bare dicts containing `Decimal` / `timedelta`.
- pass `Decimal` to `JSONResponse` directly.
- put `from __future__ import annotations` in a module that defines dependency aliases inside functions.
- annotate with `Request[State]`.
- iterate `app.routes` expecting `APIRoute` objects, or call `add_middleware` after the first request.
- test endless streams through `httpx.ASGITransport`; or expect it to run the lifespan.
- compare secrets with `==`, or call `hmac.compare_digest` on raw `str` from a request.
- do blocking work (scrypt, sqlite3) inside `async def` endpoints.
- leave `timeout_graceful_shutdown=None` with SSE clients connected.
- patch `fastapi.sse._PING_INTERVAL` (patch `fastapi.routing._PING_INTERVAL`, tests only).

## 12. Probe scripts (all under `docs/research/l5_fastapi/`)

| file | what it proves | last result |
|---|---|---|
| `p01_lifespan_router.py` | lifespan cm, state, lifespan-scoped deps, router nesting, missing-lifespan failures, deprecated `on_event` | exit 0 |
| `p02_routes_introspect.py` | live `include_router`, `iter_route_contexts`, `url_path_for` | exit 0 |
| `auth_kit.py` + `p03_auth.py` | scrypt hash, signed cookie, CSRF, throttle, revocation, safe 422 handler, Secure-cookie/TestClient behaviour | exit 0 |
| `p03b_future_annotations_pitfall.py` | future-annotations + local dependency alias -> 422 | exit 0 |
| `sse_kit.py` + `p04_sse.py` | built-in SSE wire format, heartbeat, disconnect, Last-Event-ID resume/reset, overflow, `bus.close()` | exit 0 |
| `p04b_sse_variants.py` | manual `StreamingResponse` SSE, GZip + http middleware, forced shutdown, TestClient streaming | exit 0 |
| `uvicorn_embed.py` + `p05_uvicorn_embed.py` | embedded server, port 0, graceful shutdown, startup failures, host-task cancellation | exit 0 |
| `p06_signals.py` (+ `p06_signals_child.py`) | signal ownership: stock vs embedded server | exit 0 |
| `p07_spa.py` | `app.frontend`, fallback matrix, traversal, missing dir, classic mount, cache-header middleware | exit 0 |
| `p08_json_openapi.py` | Decimal/datetime on every return path, request parsing, body limit, OpenAPI export and shapes | exit 0 |
| `p09_settings.py` | pydantic-settings matrix | exit 0 |
| `p10_tests/` (`asgi_testkit.py`, `demo_app.py`, `test_demo.py`, `pytest.ini`) | pytest suite: ASGITransport + lifespan helper, TestClient, overrides | 9 passed |
| `p10_tests/naive_lifespan_fixture_fails.py` | the naive fixture approach fails (intentionally red) | 2 passed, 1 error |
| `p11_misc.py` | app factory, threadpool, error handlers, docs off, TrustedHost, CORS, proxy headers, pre-bound socket | exit 0 |
| `p12_integration.py` | auth + CSRF + SSE + SPA + embedded uvicorn together over a socket; TLS-proxy origin case | exit 0 |
| `p13_asgitransport_stream.py` | ASGITransport buffering, threadpool size, thread-safe publish | exit 0 |
| `p14_state_under_uvicorn.py` | lifespan state copy semantics under real uvicorn | exit 0 |
| `p15_small_checks.py` | `lifespan`+`on_startup` mix, server start/stop cost, symlink in frontend dir, TestClient `timeout=` warning | exit 0 |
| `out/*.txt` | captured stdout/stderr of the final run of each probe | |
| `_build_notes.py` | assembles this file from the modules above | |

Re-run: `cd docs/research/l5_fastapi && /home/user/Jeju-AI-agent/.venv/bin/python p04_sse.py` (each probe is
standalone; `p10_tests` via `cd p10_tests && /home/user/Jeju-AI-agent/.venv/bin/python -m pytest -q -p no:cacheprovider`).

## 13. Not verified here

- Browser behaviour: `EventSource` auto-reconnect / `Last-Event-ID` resend, `__Host-` cookie prefix rules,
  the 6-connections-per-origin limit, `Sec-Fetch-Site` being sent — RECALL of web standards, no browser was run.
- nginx / Caddy in front (buffering, idle timeouts, forwarded headers from a non-loopback proxy address).
- Docker Compose `.env` `$` interpolation of the scrypt hash string.
- TypeScript client generation from the exported schema (`itemSchema`, `Money-Input/-Output` naming).
- Native OpenTelemetry integration, WebSocket endpoints, HTTP/2 (`zttp` not installed), multi-worker uvicorn.

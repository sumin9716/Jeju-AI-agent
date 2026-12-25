# l4_http_ws: httpx 0.29.0 and websockets 17.4, verified by execution

Verified on 2026-12-22 with `/home/user/Jeju-AI-agent/.venv/bin/python` (CPython 3.13.18).
Installed: httpx 0.29.0, httpcore 1.0.9, h11 0.16.0, anyio 4.16.0, certifi 2026.11.20, websockets 17.4,
uvloop 0.24.0, pytest 9.2.0, pytest-asyncio 1.5.0. Not installed: `h2`, `socksio`, `brotli`.

Legend
- **[RUN]** executed in this session; the quoted output is copied from the probe's output file.
- **[SRC]** read from the installed source under `.venv/lib/python3.13/site-packages`, not separately executed.
- **[G]** my judgment / recommendation (numbers such as timeout values are not measured against Kiwoom).
- **UNTESTED** not executed.

No external host was contacted. Every server in these probes is a local fake on an ephemeral port.
Kiwoom message shapes used by the WebSocket mock (`LOGIN`, `REG`, `PING`, `REAL`, `SYSTEM`) are copied
from the sibling note `docs/research/k5_websocket.md`; this note does
not verify them, it verifies the library behaviour around them.

## 0. Probe scripts (all in `docs/research/l4_http_ws/`)

| Script | Output | What it proves |
|---|---|---|
| `p01_httpx_basics.py` | `out_p01.txt` | AsyncClient signature/defaults, `base_url` merge, `Timeout` forms, MockTransport, event hooks, logger |
| `p02_httpx_asgi.py` | `out_p02.txt` | `ASGITransport` against FastAPI 0.168.4 and a raw ASGI app; its three pitfalls |
| `p03_httpx_exceptions.py` (+ `p03_lib.py`) | `out_p03.txt`, `out_p03_uvloop.txt` | exception tree; 16 failure modes on real local sockets with "did the server see the request?" |
| `p04_httpx_retries_limits.py` | `out_p04.txt` | transport `retries`, `Limits`/keep-alive, trace extension, `classify()` retry wrapper |
| `p05_httpx_tls_proxy_env.py` (+ `certs/`) | `out_p05.txt` | TLS verify, `SSL_CERT_FILE`, `trust_env`, env proxies, `proxy=`, `mounts=`, `ProxyError` |
| `p06_ws_basics.py` | `out_p06.txt`, `out_p06_uvloop.txt` | `connect()`/`serve()` signatures, frames, close codes to exceptions, handshake failures, keepalive, close |
| `p07_ws_reconnect_tls_proxy.py` | `out_p07.txt` | reconnect iterator (retry/fatal table, backoff, hot loop, `break`), wss/TLS, proxy |
| `mock_kiwoom_ws.py` | n/a | reusable mock server: JSON PING that must be echoed, REAL pushes, fault injection |
| `ws_client_skeleton.py` | n/a | reconnecting client: LOGIN, re-REG, PING echo, heartbeat watchdog, session backoff |
| `p08_ws_skeleton_run.py` | `out_p08.txt`, `out_p08_uvloop.txt` | 14 scenarios A to N, all asserted, "ALL SCENARIOS PASSED" on asyncio and on uvloop |
| `p09_extras.py` | `out_p09.txt` | read-timeout semantics, `httpx.Auth`, `build_request`/`send`, loop binding, ws concurrent send, flow control |
| `p10_test_pytest_fixtures.py` | `out_p10.txt` | pytest-asyncio fixtures for both fakes: 5 passed |
| `p11_recommended_http.py` | `out_p11.txt` | the recommended two-client wiring and `submit_order()` executed end to end |
| `p12_ws_handler_error.py` | `out_p12.txt` | a raising server handler closes with 1011 and logs on `websockets.server` |

Re-run any of them with `/home/user/Jeju-AI-agent/.venv/bin/python <script>` from that directory
(`PROBE_LOOP=uvloop` switches p03/p06/p08 to uvloop). p10 runs with
`python -m pytest p10_test_pytest_fixtures.py -q -o asyncio_mode=auto -o asyncio_default_fixture_loop_scope=function -p no:cacheprovider --rootdir .`

---

# Part 1: httpx 0.29.0

## 1.1 Imports and signatures [RUN p01]

```python
import httpx
# everything needed is on the top-level module:
# httpx.AsyncClient, httpx.AsyncHTTPTransport, httpx.MockTransport, httpx.ASGITransport,
# httpx.Timeout, httpx.Limits, httpx.Proxy, httpx.Auth, httpx.Request, httpx.Response, httpx.URL
```

```
AsyncClient.__init__(self, *, auth=None, params=None, headers=None, cookies=None,
    verify: ssl.SSLContext | str | bool = True, cert=None, http1=True, http2=False,
    proxy: ProxyTypes | None = None, mounts: Mapping[str, AsyncBaseTransport | None] | None = None,
    timeout=Timeout(timeout=5.0), follow_redirects=False,
    limits=Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=5.0),
    max_redirects=20, event_hooks: Mapping[str, list[EventHook]] | None = None,
    base_url: URL | str = '', transport: AsyncBaseTransport | None = None,
    trust_env=True, default_encoding='utf-8')

AsyncHTTPTransport.__init__(self, verify=True, cert=None, trust_env=True, http1=True, http2=False,
    limits=Limits(100, 20, 5.0), proxy=None, uds=None, local_address=None, retries=0, socket_options=None)

ASGITransport.__init__(self, app, raise_app_exceptions=True, root_path='', client=('127.0.0.1', 123))
```

Defaults observed: timeout 5.0 s for all four phases; `follow_redirects=False`; default headers
`accept: */*`, `accept-encoding: gzip, deflate, zstd`, `connection: keep-alive`, `user-agent: python-httpx/0.29.0`.

- There is no `proxies=` argument: `AsyncClient(proxies=...)` raises `TypeError` [RUN p05]. Use `proxy=` or `mounts=`.
- `http2=True` raises `ImportError` here because `h2` is not installed [RUN p04]. Stay on HTTP/1.1.
- `verify="<path>"` and `cert=` still work but emit `DeprecationWarning`; pass an `ssl.SSLContext` [RUN p05].

## 1.2 base_url, headers, JSON bodies [RUN p01]

```python
async with httpx.AsyncClient(
    base_url="https://api.kiwoom.com",
    transport=httpx.MockTransport(handler),
    headers={"content-type": "application/json;charset=UTF-8"},
    timeout=httpx.Timeout(10.0, connect=3.0),
) as client:
    r = await client.post("/api/dostk/ordr", json={"stk_cd": "005930"}, headers={"api-id": "kt10000"})
```

| Call | Resulting URL |
|---|---|
| base `https://api.kiwoom.com` + `"/api/dostk/ordr"` | `https://api.kiwoom.com/api/dostk/ordr` |
| same base + `"api/dostk/ordr"` (no leading slash) | `https://api.kiwoom.com/api/dostk/ordr` |
| any base + absolute `"https://other.example/x"` | `https://other.example/x` (base ignored) |
| base `https://mockapi.kiwoom.com/api` + `"/dostk/acnt"` | `https://mockapi.kiwoom.com/api/dostk/acnt` (a leading slash does NOT reset to the host root) |

- Per-request `headers=` are merged over the client headers. A client-level `content-type` survives `json=`
  (the request went out as `application/json;charset=UTF-8`, p09 section 3).
- `json=` serialises compactly as UTF-8 without ASCII escaping: `{"k": "가", "n": 1}` became
  `b'{"k":"\xea\xb0\x80","n":1}'`, `content-length: 17`.
- `json={"x": float("nan")}` raises builtin `ValueError`, a non-serialisable object raises `TypeError`, a
  non-ASCII header value raises `UnicodeEncodeError`. None of these is an `httpx.HTTPError`, and nothing is sent [RUN p03 section 12].
- Response headers are case-insensitive: `r.headers["Cont-Yn"]` reads a `cont-yn` header.
- `r.json()` on a non-JSON body raises `json.decoder.JSONDecodeError`, not an httpx error [RUN p03 section 13].
- `r.raise_for_status()` returns the response, so it chains [RUN p09]. A 4xx/5xx never raises by itself.
- `client.headers["authorization"] = ...` can be changed between requests [RUN p09 section 2b].
- A closed client raises `RuntimeError: Cannot send a request, as the client has been closed.`

## 1.3 Timeouts [RUN p01, p03, p09]

```python
httpx.Timeout(5.0)                                        # Timeout(timeout=5.0)
httpx.Timeout(10.0, connect=3.0)                          # connect=3.0, read=10.0, write=10.0, pool=10.0
httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=2.0)
httpx.Timeout(None)                                       # no timeouts at all
httpx.Timeout(connect=3.0)                                # ValueError: must include a default or set all four
r = await client.get("/x", timeout=httpx.Timeout(1.0, read=30.0))   # per-request override
```

| Phase | Raises | Measured |
|---|---|---|
| `connect` (TCP connect AND TLS handshake) | `ConnectTimeout` | 0.40 s with `connect=0.4` against a full accept backlog; a TLS client pointed at a plain-TCP port also ends in `ConnectTimeout` (p05 TLS 6) |
| `write` | `WriteTimeout` | 64 MiB body to a server that never reads, `write=0.3` |
| `read` | `ReadTimeout` | server read the request and stayed silent, `read=0.5` |
| `pool` | `PoolTimeout` | `max_connections=1`, second request waited `pool=0.2` |

Pitfalls
- **`read` is the maximum gap between two received chunks, not a total deadline.** A body dripping one byte
  every 0.2 s for 1.4 s completed with `read=0.5` and no error. For a total budget wrap the call in
  `asyncio.timeout()`, which raises builtin `TimeoutError` (not an `httpx.TimeoutException`) [RUN p09 section 1].
- `httpx.TimeoutException` is NOT a subclass of builtin `TimeoutError`, and `ConnectError` is NOT an `OSError`
  [RUN p03]. `except TimeoutError` does not catch httpx timeouts; `except OSError` does not catch connect failures.
- `ConnectTimeout`/`ReadTimeout` have an empty message (`str(e) == ''`). Log `type(e).__name__`.
- With transport `retries=N` the connect timeout applies per attempt: `retries=2`, `connect=0.3` took 1.41 s [RUN p04 1c].

## 1.4 Limits and keep-alive [RUN p04 section 2]

```python
httpx.Limits(max_connections=10, max_keepalive_connections=5, keepalive_expiry=15.0)
```

| Observation | Result |
|---|---|
| 5 sequential requests, default limits | 1 TCP connection |
| then 8 concurrent | 8 connections in total |
| `max_connections=2`, 8 concurrent requests of 50 ms | 2 connections, 0.21 s (requests queue in the pool) |
| `keepalive_expiry=0.2`, 0.4 s pause | idle connection dropped client-side, second connection opened |
| `max_keepalive_connections=0` | a new connection for every request |
| request header `connection: close` | a new connection for every request |

- `httpx.Limits()` with no arguments is `Limits(max_connections=None, max_keepalive_connections=None, keepalive_expiry=5.0)`,
  i.e. unlimited. It is not the client default (100 / 20 / 5.0).
- Stale keep-alive, benign case: the server closed the idle socket, 0.2 s later the pool noticed the readable
  socket, dropped it silently and opened a new connection. No error surfaced [RUN p03 section 14].
- Stale keep-alive, race case: the server closes at the moment the next request is written. The client gets
  `RemoteProtocolError("Server disconnected without sending a response.")` on asyncio and `ReadError('')` on
  uvloop, although the server never read the request [RUN p03 section 14b, both loops]. The same exception text
  appears when the server did read the request and then closed (section 5). They cannot be told apart.
  p09 hit this race by accident with a server that closed 0.2 s after answering.

## 1.5 Transport-level connection retries [RUN p04 section 1, SRC httpcore/_async/connection.py]

```python
transport = httpx.AsyncHTTPTransport(retries=3)
async with httpx.AsyncClient(transport=transport, timeout=2.0) as c: ...
```

- Only `ConnectError` and `ConnectTimeout` raised while establishing the connection (TCP + TLS) are retried.
  Trace of `retries=3` against a closed port: 4 connect attempts, sleeps of 0, 0.5, 1.0 s, total 1.56 s
  (backoff 0, 0.5, 1, 2, ... with factor 0.5).
- Nothing after the connect phase is retried: with `retries=3` a server that read the request and closed
  saw exactly 1 request and the client got `RemoteProtocolError` [RUN p04 1b]. So transport retries are safe
  for order POSTs.
- **Passing `transport=` changes three things silently** [RUN p04 1d, p05 PROXY 1, SRC `_client.py` line 1399]:
  1. client-level `limits=`, `verify=`, `cert=`, `http2=` are ignored (pool stayed at 100 although the client got `Limits(max_connections=7)`); put them on the transport;
  2. environment proxies are ignored even with `trust_env=True` (`allow_env_proxies = trust_env and transport is None`);
  3. `mounts` is empty.
- `AsyncHTTPTransport(proxy=..., retries=3)` creates an `AsyncHTTPProxy` pool whose `_retries` is 0: retries
  are not applied on the proxy path [RUN p05 PROXY 5].

## 1.6 Event hooks [RUN p01, p03 section 16, p09]

```python
async def on_request(request: httpx.Request) -> None:
    request.headers["x-trace"] = "abc"          # hooks may mutate the outgoing request

async def on_response(response: httpx.Response) -> None:
    await response.aread()                        # body is NOT read yet inside the hook
    ...

client = httpx.AsyncClient(event_hooks={"request": [on_request], "response": [on_response]})
```

- Hooks on `AsyncClient` must be `async def`. A plain function fails at request time with
  `TypeError: object NoneType can't be used in 'await' expression`.
- Inside a response hook `response.text` raises `httpx.ResponseNotRead` until `await response.aread()`.
- An exception raised in a hook propagates to the caller (`response.raise_for_status()` in a hook works).
- On a transport error only the request hook runs; the response hook is not called (`hooks called: ['request']`).
- With an `httpx.Auth` flow that re-sends after 401 the response hook fires for both responses (`[401, 200]`).
- Only the keys `request` and `response` exist.

Logging pitfall [RUN p01, p11]: the stock `httpx` logger emits one INFO line per request with the full URL,
query string and path included:
`HTTP Request: POST https://api.telegram.org/bot123456:FAKE-BOT-TOKEN/sendMessage "HTTP/1.1 200 OK"`.
A Telegram bot token lives in the URL path, so this leaks it into logs. `logging.getLogger("httpx").setLevel(logging.WARNING)`
removed the line. `str(httpx.HTTPStatusError)` also contains the full URL.

## 1.7 MockTransport [RUN p01, p09, p10, p11]

```python
def handler(request: httpx.Request) -> httpx.Response:        # sync or async def both work
    body = json.loads(request.content) if request.content else None
    return httpx.Response(200, json={"path": request.url.path, "body": body},
                          headers={"cont-yn": "N", "next-key": ""})

client = httpx.AsyncClient(base_url="https://api.kiwoom.com", transport=httpx.MockTransport(handler))
```

- Inject transport failures by raising them from the handler: `raise httpx.ConnectError("boom", request=request)`,
  `raise httpx.ReadTimeout("slow", request=request)`. `e.request` is then populated.
- Any other exception raised in the handler (e.g. `KeyError`) reaches the caller unchanged.
- `r.elapsed` raises `RuntimeError` with MockTransport (it is only set by a real transport read).
- `request.extensions["timeout"]` holds the effective timeout dict, useful to assert per-call overrides.
- Timeouts are not simulated; nothing sleeps unless the handler does.

## 1.8 ASGITransport [RUN p02]

```python
transport = httpx.ASGITransport(app=app)                       # FastAPI app or raw ASGI callable
async with httpx.AsyncClient(transport=transport, base_url="https://mockapi.kiwoom.com") as client:
    r = await client.post("/oauth2/token", json={...})
```

The app saw `host: mockapi.kiwoom.com`, `scheme: https`, client `127.0.0.1`. Pitfalls, all executed:
1. **Lifespan is not run.** `lifespan_started` stayed `False`. Wrap the test in `async with app.router.lifespan_context(app):`.
2. **httpx timeouts are not enforced.** `timeout=0.05` against a 0.5 s handler returned 200 after 0.50 s. Use `asyncio.timeout()`.
3. **App exceptions propagate** as the original exception (`RuntimeError: app bug`). `ASGITransport(app=app, raise_app_exceptions=False)` gives a 500 response instead.
4. Streaming responses are buffered: 3 chunks sent 0.1 s apart arrived as 1 chunk at 0.30 s. Not usable to test SSE timing.

For anything that depends on real socket behaviour (timeouts, disconnects, keep-alive) use a real local server on
port 0 (`p03_lib.RawServer`, or uvicorn) instead of ASGITransport.

## 1.9 trust_env, proxies, SSL_CERT_FILE [RUN p05, SRC `_config.py`, `_utils.py`]

What `trust_env=True` (the default) reads in 0.29.0: `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` / `NO_PROXY`
(both cases, via `urllib.request.getproxies()`), and `SSL_CERT_FILE` / `SSL_CERT_DIR`. The string "netrc" does
not occur in `httpx/_client.py` [SRC].

TLS
| Setup | Result |
|---|---|
| default `verify=True`, server cert from a private CA | `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] ... unable to get local issuer certificate`; server saw 0 requests |
| `verify=ssl.create_default_context(cafile=CA)` | OK (IP SAN and `localhost`) |
| `SSL_CERT_FILE=CA`, `trust_env=True` | OK |
| `SSL_CERT_FILE=CA`, `trust_env=False` | `ConnectError` (env ignored, certifi used) |
| client built while `SSL_CERT_FILE` was set, env removed later | still OK: the env is read once, at construction |
| hostname mismatch (`extensions={"sni_hostname": "api.kiwoom.com"}`) | `ConnectError: ... Hostname mismatch` |
| `verify=False` | OK, no verification (do not use) |
| `http://` to a TLS port | `RemoteProtocolError: Server disconnected without sending a response.` |

- **`SSL_CERT_FILE` replaces certifi, it does not add to it**: the context held 1 CA with the variable set and 113 without.
  A stray `SSL_CERT_FILE` in the container breaks every public HTTPS host.
- TLS failures are `ConnectError`, i.e. connect phase: the HTTP request was never written.

Proxies
| Setup | Result |
|---|---|
| `HTTP_PROXY`/`HTTPS_PROXY` set, default client | http target: proxy received `POST http://upstream.test/q HTTP/1.1`; https target: `CONNECT 127.0.0.1:<port>` tunnel |
| same, target `http://127.0.0.1:...`, no `NO_PROXY` | also sent to the proxy (loopback is not bypassed automatically) |
| `trust_env=False` | direct |
| explicit `transport=` with `trust_env=True` | direct: env proxy ignored |
| `NO_PROXY=127.0.0.1,localhost,.kiwoom.com` | `api.kiwoom.com` and `mockapi.kiwoom.com` direct, bare `kiwoom.com` still proxied, `localhost` direct |
| `proxy="http://user:p%40ss@127.0.0.1:P"` | proxy received `Proxy-Authorization: Basic dXNlcjpwQHNz`; overrides env |
| `proxy=httpx.Proxy(url, auth=(u, p), headers={...})` | works; `repr()` masks the password |
| `mounts={"all://upstream.test": httpx.AsyncHTTPTransport(proxy=...)}` | only that host goes through the proxy |
| proxy answers CONNECT with 403 | `httpx.ProxyError: 403 Forbidden`; origin saw nothing |
| proxy not listening | `httpx.ConnectError: All connection attempts failed` |

In this sandbox `HTTPS_PROXY` and `SSL_CERT_FILE` are set, so a default `httpx.AsyncClient()` would route
`https://api.kiwoom.com` through the sandbox proxy and `http://127.0.0.1` directly [RUN p05 last section].
Tests that must not depend on the host environment should pass `trust_env=False` or an explicit transport.

## 1.10 Exception hierarchy and the retry decision [RUN p03, p04, p05, p11]

Tree walked from the live classes (base of `HTTPError` is `Exception`):

```
HTTPError
  HTTPStatusError                      (only from raise_for_status(); has .request and .response)
  RequestError                         (has .request)
    DecodingError
    TooManyRedirects
    TransportError
      NetworkError:     CloseError, ConnectError, ReadError, WriteError
      ProtocolError:    LocalProtocolError, RemoteProtocolError
      ProxyError
      TimeoutException: ConnectTimeout, PoolTimeout, ReadTimeout, WriteTimeout
      UnsupportedProtocol
InvalidURL, CookieConflict, StreamError (RequestNotRead, ResponseNotRead, StreamClosed, StreamConsumed)
```

Each row below was produced on a real local socket; "server saw" is the count of complete requests the fake
server had read when the exception surfaced.

| # | Failure | Exception | Server saw | Class |
|---|---|---|---|---|
| 1 | closed port | `ConnectError('All connection attempts failed')` | n/a | NOT_SENT |
| 2 | DNS failure (`.invalid`) | `ConnectError('[Errno -2] Name or service not known')` | n/a | NOT_SENT |
| 3 | SYN dropped (full backlog) | `ConnectTimeout('')` | 0 | NOT_SENT |
| - | TLS: unknown CA / hostname mismatch | `ConnectError('[SSL: CERTIFICATE_VERIFY_FAILED] ...')` | 0 | NOT_SENT |
| - | TLS handshake never answered | `ConnectTimeout('')` | 0 | NOT_SENT |
| 10 | pool exhausted | `PoolTimeout('')` | only the first request | NOT_SENT |
| 12 | `ftp://`, or relative URL without base_url | `UnsupportedProtocol` | 0 | NOT_SENT |
| 12 | header value containing `\r\n` | `LocalProtocolError("Illegal header value ...")` | 0 (a connection was opened) | NOT_SENT, but it is a local bug |
| - | proxy refuses CONNECT | `ProxyError('403 Forbidden')` | 0 | NOT_SENT |
| 4 | server read the request, silent | `ReadTimeout('')` | 1 | AMBIGUOUS |
| 9 | headers arrived, body stalled | `ReadTimeout('')` raised from `.post()` | 1 | AMBIGUOUS (processed) |
| 5 | server read the request, closed (FIN) | `RemoteProtocolError('Server disconnected without sending a response.')` | 1 | AMBIGUOUS |
| 14b | keep-alive race, request never read | same `RemoteProtocolError` (asyncio) / `ReadError('')` (uvloop) | 0 new | AMBIGUOUS |
| 6 | accept then RST, nothing read | `ReadError('')` | 0 | AMBIGUOUS |
| 6b | request read, then RST | `ReadError('')` | 1 | AMBIGUOUS |
| 7 | truncated body | `RemoteProtocolError('peer closed connection without sending complete message body ...')` | 1 | AMBIGUOUS (processed) |
| 8 | non-HTTP reply | `RemoteProtocolError("illegal status line: ...")` | 1 | AMBIGUOUS (processed) |
| 11 | server never reads a large body | `WriteTimeout('')` | 0 | AMBIGUOUS |
| p04-4 | RST during upload | `ReadError('')` (never `WriteError`) | partial | AMBIGUOUS |
| 15 | `asyncio.timeout()` / `task.cancel()` around the call | builtin `TimeoutError` / `CancelledError` | 1 each | AMBIGUOUS |
| 13 | HTTP 500 + `raise_for_status()` | `HTTPStatusError` | 1 | RESPONDED |
| 13 | bad gzip body | `DecodingError` | 1 | RESPONDED |

Why the middle block is ambiguous: rows 6 and 6b give the identical `ReadError('')`, rows 5 and 14b the identical
`RemoteProtocolError`, and the server had the request in one of each pair but not in the other.
`WriteError` never surfaces: httpcore swallows it and goes on to read the response [SRC `http11.py`, RUN p04 section 4].

Classification used and executed in p04 and p11:

```python
class Delivery(enum.Enum):
    NOT_SENT = "not_sent"      # provably never reached the server -> safe to re-send, even an order
    AMBIGUOUS = "ambiguous"    # may have been processed -> reconcile before any re-send
    RESPONDED = "responded"    # a response came back -> the server handled the request

_NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout, httpx.UnsupportedProtocol,
             httpx.ProxyError, httpx.LocalProtocolError)
_RESPONDED = (httpx.HTTPStatusError, httpx.DecodingError, httpx.TooManyRedirects)

def classify(exc: BaseException) -> Delivery:
    if isinstance(exc, _RESPONDED):
        return Delivery.RESPONDED
    if isinstance(exc, _NOT_SENT):
        return Delivery.NOT_SENT
    return Delivery.AMBIGUOUS  # ReadTimeout, WriteTimeout, ReadError, WriteError, CloseError,
                               # RemoteProtocolError, TimeoutError, CancelledError, unknown
```

Rule for an order POST: re-send only on NOT_SENT. On AMBIGUOUS raise to the caller, which must query open
orders / fills and decide. On a 5xx response treat the outcome as unknown as well ([G]: whether Kiwoom can
return 5xx after accepting an order needs the official spec). Idempotent queries may be retried on AMBIGUOUS.

Other corners
- An out-of-range port (`http://127.0.0.1:99999`) leaks a builtin `ExceptionGroup` wrapping `OverflowError` on
  asyncio, and becomes `ConnectError` on uvloop [RUN p03 on both loops]. Not reachable with a fixed base_url.
- `ProxyError` only arises during the CONNECT tunnel set-up [SRC `http_proxy.py` line 292], hence NOT_SENT.

## 1.11 Recommended wiring, executed [RUN p11]

```python
def build_ssl_context(cafile: str | None = None) -> ssl.SSLContext:
    """One context for httpx AND websockets, independent of SSL_CERT_FILE and of the OS trust store."""
    return ssl.create_default_context(cafile=cafile or certifi.where())

def make_clients(base_url: str, ctx: ssl.SSLContext) -> tuple[httpx.AsyncClient, httpx.AsyncClient]:
    common: dict[str, Any] = dict(
        base_url=base_url,
        headers={"content-type": "application/json;charset=UTF-8"},
        event_hooks={"response": [_log_response]},
        follow_redirects=False,
    )
    query = httpx.AsyncClient(
        transport=httpx.AsyncHTTPTransport(
            verify=ctx, retries=2, trust_env=False,
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5, keepalive_expiry=15.0),
        ),
        timeout=httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=5.0),
        **common,
    )
    order = httpx.AsyncClient(
        transport=httpx.AsyncHTTPTransport(
            verify=ctx, retries=1, trust_env=False,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=0),
        ),
        timeout=httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=2.0),
        **common,
    )
    return query, order
```

Measured over real TLS: three queries reused one connection (`Request Count: 3`); two orders left the order
pool empty (a fresh connection each). The numbers (3 s / 10 s / 15 s keep-alive, 10 connections) are [G].
Why a separate order client without keep-alive [G]: it removes the stale-connection race of section 1.4 from
the order path, so the common network failure for an order becomes a clean `ConnectError` (NOT_SENT). The cost
is one TCP+TLS handshake per order.

`submit_order()` in p11 re-sends only on NOT_SENT and converts everything else into `OrderOutcomeUnknown`:

| Server behaviour | Result | Server saw |
|---|---|---|
| reads the request, stays silent | `OrderOutcomeUnknown: ReadTimeout` (no second attempt) | 1 |
| HTTP 503 | `OrderOutcomeUnknown: HTTP 503` | 1 |
| HTTP 400 | `HTTPStatusError` (rejected) | 1 |
| OK | returned `{'return_code': 0}` | 1 |
| closed port | `ConnectError: order not sent after 3 attempts`, 0.36 s (3 app attempts x 2 transport attempts) | 0 |

## 1.12 Other verified details

- `httpx.Auth` subclass with `async_auth_flow` [RUN p09 section 2]: inject `authorization`, on 401 refresh once
  and `yield request` again. The server saw `['Bearer OLD', 'Bearer NEW']`, the JSON body was re-sent intact.
  `auth=None` on one call disables the client-level auth for that call. The refresh itself must use a separate
  client (calling the same client from inside its own auth flow is UNTESTED).
- `client.build_request(...)` then `await client.send(req)`: the same `Request` object can be sent again after a
  `ConnectError` because the JSON body is buffered bytes [RUN p09 section 3].
- **An `AsyncClient` with a pooled connection is bound to the event loop that opened it.** Reusing it in a
  second `asyncio.run()` raised `RuntimeError: Event loop is closed` [RUN p09 section 4]. Create the client
  inside the running loop (app start-up, or a function-scoped pytest fixture), never at import time.
- Trace hook [RUN p04 section 3]: `extensions={"trace": async_callback}` receives
  `connection.connect_tcp.started/complete`, `http11.send_request_headers.*`, `http11.send_request_body.*`,
  `http11.receive_response_headers.*`, `http11.receive_response_body.*`, `http11.response_closed.*`, and
  `connection.retry.*` during retries. `r.elapsed`, `r.http_version` (`HTTP/1.1`) work on real transports.
- uvloop 0.24.0: p03 output is identical except the two differences already listed (bad port, keep-alive race).
- Side observation: `anthropic` 2.24.0 depends on `httpx2` 2.18.1, a different package.
  `httpx2.ConnectError is httpx.ConnectError` is `False` and they are not subclasses of each other [RUN].
  `except httpx.HTTPError` does not catch errors coming out of the Anthropic SDK.

---

# Part 2: websockets 17.4 (asyncio implementation)

## 2.1 Imports and signatures [RUN p06]

```python
from websockets.asyncio.client import connect, ClientConnection
from websockets.asyncio.server import serve, Server, ServerConnection, broadcast
from websockets.exceptions import (ConnectionClosed, ConnectionClosedOK, ConnectionClosedError,
    InvalidStatus, InvalidHandshake, InvalidMessage, InvalidURI, ConcurrencyError, WebSocketException)
from websockets.protocol import State                 # State.OPEN / CLOSING / CLOSED
from websockets.client import backoff, process_exception
```

`websockets.connect is websockets.asyncio.client.connect` and `websockets.serve is websockets.asyncio.server.serve`
are both `True`: the top-level names are the asyncio implementation.

```
connect(uri, *, origin=None, extensions=None, subprotocols=None, compression='deflate',
    additional_headers=None, user_agent_header='Python/3.13 websockets/17.4',
    proxy: str | Literal[True] | None = True, process_exception=<websockets.client.process_exception>,
    open_timeout=10, ping_interval=20, ping_timeout=20, close_timeout=10,
    reconnect_delays: Callable[[], Generator[float]] = <websockets.client.backoff>,
    max_size=1048576, max_queue=16, write_limit=32768, logger=None, create_connection=None,
    **kwargs)        # kwargs go to loop.create_connection: ssl=, server_hostname=, host=, port=, sock=, ...

serve(handler, host=None, port=None, *, origins=None, extensions=None, subprotocols=None,
    select_subprotocol=None, compression='deflate', process_request=None, process_response=None,
    server_header='Python/3.13 websockets/17.4', open_timeout=10, ping_interval=20, ping_timeout=20,
    close_timeout=10, max_size=1048576, max_queue=16, write_limit=32768, logger=None,
    create_connection=None, **kwargs) -> Server

ClientConnection.recv(self, decode: bool | None = None) -> str | bytes
ClientConnection.send(self, message, *, text: bool | None = None) -> None
ClientConnection.close(self, code=1000, reason='') -> None
ClientConnection.ping(self, data=None) -> Awaitable[float]
Server.close(self, close_connections=True, code=1001, reason='') -> None
broadcast(connections, message, *, text=None, raise_exceptions=False) -> None     # synchronous
```

Three ways to use `connect` [SRC docstring, RUN]: `async with connect(...) as ws` (closes on exit),
`ws = await connect(...)` (caller must `await ws.close()`), `async for ws in connect(...)` (reconnect iterator).

## 2.2 Frames and JSON [RUN p06 section 1, p09]

| Call | Peer receives |
|---|---|
| `await ws.send(json.dumps(payload, ensure_ascii=False))` (str) | text frame; `recv()` returns `str` |
| `await ws.send(b"...")` | binary frame; `recv()` returns `bytes` |
| `await ws.send(b"...", text=True)` | text frame from bytes |
| `await ws.recv(decode=False)` on a text frame | `bytes` |
| `await ws.recv(decode=True)` | always `str`, also for binary frames |
| `await ws.send({"trnm": "REG"})` | `TypeError: data is a dict-like object`; the connection stays OPEN |

- An application-level `{"trnm":"PING"}` is echoed with `raw = await ws.recv(); await ws.send(raw)`. A raw
  (non-websockets) server received opcode 1 (text) with payload `b'{"trnm":"PING"}'` [RUN p06 5b].
- `recv()` is cancel-safe: after `asyncio.timeout(0.1)` expired, the next `recv()` returned the next message.
- Two concurrent `recv()` calls raise `ConcurrencyError`. Use exactly one reader task.
- `send()` from many tasks is safe: 300 concurrent sends arrived as 300 intact messages [RUN p09 section 5].
- Messages received before the close are still returned: the peer sent 3 messages and closed; 0.2 s later the
  state was CLOSED and `recv()` returned all three, then raised `ConnectionClosedOK` [RUN p09 section 6].
- Flow control: a client that stops calling `recv()` stalls the server after about 92 frames of 60 kB
  (`max_queue=16` plus socket buffers) [RUN p09 section 7]. A slow consumer therefore delays the PING too:
  keep the reader loop fast and hand events to a queue.
- `max_size` (default 1 MiB): a larger incoming message closes the connection with 1009; the client sees
  `ConnectionClosedError` whose cause is `PayloadTooBig` [RUN p06 section 4].
- Default compression: `PerMessageDeflate` was negotiated with the local server; `compression=None` disables it.
- Server side: `ws.request.path`, `ws.request.headers`, `ws.remote_address`, `ws.id` (UUID). Client side:
  `ws.response.status_code == 101`, `ws.state.name`, `ws.close_code`, `ws.close_reason`, `ws.latency`.
  `print(ws.state)` prints `1`; use `ws.state.name` or compare with `State.OPEN`.

## 2.3 Exceptions [RUN p06 sections 2 to 4]

`ConnectionClosed` and `InvalidHandshake` derive from `WebSocketException(Exception)`, not from `OSError`.

| Event | Exception from `recv()`/`send()` | Attributes |
|---|---|---|
| peer closes with 1000 or 1001 | `ConnectionClosedOK` | `e.rcvd.code`, `e.rcvd.reason`, `e.sent.code`, `e.rcvd_then_sent=True` |
| peer closes with 1008, 1011, 1012, 4000 | `ConnectionClosedError` | same attributes |
| TCP dropped, no close frame | `ConnectionClosedError`, `str(e) == 'no close frame received or sent'` | `e.rcvd is None`, `e.sent is None`, `ws.close_code == 1006` |
| protocol keepalive timeout | `ConnectionClosedError` | `e.sent` = `1011 (internal error) keepalive ping timeout`, `e.rcvd is None` |
| oversized message | `ConnectionClosedError` | `e.sent` = `1009 (message too big)` |

- `async for message in ws` ends silently on 1000/1001 and raises `ConnectionClosedError` otherwise. A reader
  written as `async for` therefore falls out of the loop without an exception on a normal server close.
- `Server.close()` sends 1001, which the client sees as `ConnectionClosedOK`. "OK" does not mean "do not reconnect".

Opening handshake
| Failure | Exception |
|---|---|
| closed port | `ConnectionRefusedError` (an `OSError`, not a `WebSocketException`) |
| HTTP 403 / 503 / 200 instead of 101 | `InvalidStatus` (`e.response.status_code`, `e.response.body`); subclass of `InvalidHandshake` |
| EOF during the handshake | `InvalidMessage('did not receive a valid HTTP response')`, cause `EOFError` |
| no answer within `open_timeout` | builtin `TimeoutError('timed out during opening handshake')`, 0.30 s with `open_timeout=0.3` |
| `http://` URI | `InvalidURI` |
| untrusted TLS certificate | `ssl.SSLCertVerificationError` (an `OSError`) |
| proxy refuses CONNECT | `websockets.exceptions.InvalidProxyStatus` |
| `ssl=` given with a `ws://` URI | `ValueError` |

## 2.4 Keepalive and heartbeat [RUN p06 section 5]

- Protocol keepalive (`ping_interval=20`, `ping_timeout=20` by default) sends Ping frames and requires Pong.
  Against a peer that never answers Ping, `ping_interval=0.3, ping_timeout=0.3` ended the connection after
  0.80 s: the mute peer received a Ping at 0.3 s and a Close at 0.6 s.
- `ping_interval=None` sends no Ping frames at all (the raw peer received nothing in 1.0 s) and the library
  then has no dead-peer detection of its own.
- A websockets server answers Ping automatically; `pong = await ws.ping(); latency = await pong` measured 0.11 ms.
- Consequence for Kiwoom [G]: whether the real server answers protocol Ping frames is unknown. If it does not,
  the defaults would kill a healthy connection about every 40 s. The skeleton therefore uses
  `ping_interval=None` and its own watchdog on "any frame received" (the JSON PING arrives periodically).
  Test on the mock-trading host with one `await asyncio.wait_for(await ws.ping(), 5)` before enabling it.

## 2.5 Closing [RUN p06 section 6]

- `await ws.close(code=1000, reason="client shutdown")` performs the closing handshake; the server handler's
  `async for` ended with `close_code=1000 reason='client shutdown'`. `close()` is idempotent.
- Against a peer that never answers the close frame, `close()` returned after `close_timeout` (0.20 s with
  `close_timeout=0.2`) and `ws.close_code` was 1006. With the default 10 s a dead peer delays shutdown by 10 s.
- `ws.transport.abort()` drops the TCP connection immediately without a close frame (used after a heartbeat timeout).
- `await ws.wait_closed()` waits for the TCP connection to end.

## 2.6 The reconnect iterator [RUN p07, SRC `asyncio/client.py` `__aiter__`]

```python
async for ws in connect(uri, reconnect_delays=..., process_exception=..., proxy=None):
    try:
        ...
    except ConnectionClosed:
        continue
```

What it does: it retries only the CONNECT phase. Each failed connect goes through `process_exception(exc)`;
`None` means retry after the next delay, an exception means raise out of the loop.

Default `websockets.client.process_exception`, each row executed:

| Exception | Verdict |
|---|---|
| `ConnectionRefusedError`, `socket.gaierror` (any `OSError`) | RETRY |
| `ssl.SSLCertVerificationError` (it is an `OSError`) | RETRY (forever) |
| `TimeoutError` (open_timeout) | RETRY |
| `InvalidMessage` caused by `EOFError` | RETRY |
| `InvalidStatus` 500, 502, 503, 504 | RETRY |
| `InvalidStatus` 401, 403, 404, 429 | FATAL |
| `InvalidURI`, `InvalidProxyStatus` | FATAL |

Delays: `reconnect_delays` is a zero-argument callable returning a generator. The default `backoff()` yields a
random first delay in [0, 5) s, then 3.1, 5.02, 8.12, 13.13, 21.25, 34.38, 55.62, 89.99, 90.0, 90.0, ...
The environment variables `WEBSOCKETS_BACKOFF_INITIAL_DELAY`, `_MIN_DELAY`, `_MAX_DELAY`, `_FACTOR` are read at
import time [SRC]. Each retry logs at INFO on logger `websockets.client`:
`connect failed; reconnecting in 0.1 seconds: ConnectionRefusedError: ...`. The delay sequence restarts after
every successful connect.

Pitfalls, all executed
1. **No backoff after a successful connect.** A server that accepts and immediately closes, combined with the
   documented `except ConnectionClosed: continue`, produced 511 connect/close cycles in 0.50 s with the DEFAULT
   backoff. A login rejection or a duplicate-login kick would hammer the server. Add your own sleep before `continue`.
2. **Exceptions raised in the loop body bypass `process_exception`** and simply propagate (`process_exception saw: []`).
   Catch `ConnectionClosed` and your own session errors inside the body.
3. **TLS certificate errors are retried forever** at INFO level by the default policy. Make them fatal in a
   custom `process_exception` (the skeleton does; scenario N).
4. **`break` does not close the connection by itself.** Immediately after `break` the state was OPEN; it became
   CLOSED 50 ms later only because CPython finalised the abandoned generator. With a reference to the generator
   still held it stayed OPEN until `await agen.aclose()`. Use
   `agen = connect(...).__aiter__(); async with contextlib.aclosing(agen): async for ws in agen: ...`.
5. A 503 handshake was retried twice and then connected; a 403 was raised out of the `async for` as `InvalidStatus`.
6. A custom `process_exception` can stop after N attempts by returning a new exception; it is raised with the
   original as `__cause__`.

## 2.7 TLS and proxies [RUN p07 sections 5 and 6]

TLS
- `wss://` without `ssl=` uses `ssl.create_default_context()`: the OS trust store (here `/etc/ssl/cert.pem`,
  `/etc/ssl/certs`, 115 CAs), not certifi (113 CAs). httpx uses certifi. In a container image without
  `ca-certificates`, httpx would work and wss would fail. Pass the same context to both:
  `connect(uri, ssl=ctx)` and `httpx.AsyncHTTPTransport(verify=ctx)`.
- `ssl=ssl.create_default_context(cafile=CA)` connected (TLSv1.3). `SSL_CERT_FILE` is also honoured (by OpenSSL).
- `host="127.0.0.1"` with `wss://localhost:PORT/` connects to the given address while keeping `localhost` for
  TLS and the Host header.

Proxies
- **`proxy=True` is the default and reads the environment.** With `HTTPS_PROXY`/`HTTP_PROXY` set, even
  `ws://127.0.0.1` was tunnelled (`CONNECT 127.0.0.1:<port>`), and `wss://` likewise. `NO_PROXY=127.0.0.1`
  or `proxy=None` made it direct. `proxy="http://host:port"` forces a specific proxy.
- In this sandbox `get_proxy(wss://api.kiwoom.com:10000/...)` returns a proxy and `get_proxy(ws://127.0.0.1:1)`
  returns `None` (the sandbox `NO_PROXY` covers loopback). Local tests pass `proxy=None` to be independent of that.
- A proxy that refuses CONNECT raises `InvalidProxyStatus`, which the default policy treats as FATAL.

## 2.8 Server API for local mocks [RUN p06, mock_kiwoom_ws.py, p10]

```python
async def handler(ws: ServerConnection) -> None:
    async for raw in ws:                      # ends when the client closes
        await ws.send(raw)

async with serve(handler, "127.0.0.1", 0) as server:          # port 0 -> ephemeral
    port = server.sockets[0].getsockname()[1]
    ...
# or: server = await serve(handler, "127.0.0.1", 0, ping_interval=None); ...; server.close(); await server.wait_closed()
```

- Reject the handshake: `serve(..., process_request=fn)` with
  `def fn(connection, request): return connection.respond(http.HTTPStatus.FORBIDDEN, "nope\n")` (return `None` to accept).
- Fault injection from the handler side: `await ws.close(1001, "going away")` (graceful),
  `ws.transport.abort()` (no close frame), or simply stop sending (half-dead link).
- `server.connections` is the set of open connections; `broadcast(server.connections, text)` is synchronous
  and has no backpressure.
- `Server.close()` closes every connection with 1001 and `await server.wait_closed()` waits for the handlers.
- A handler exception closes the connection with 1011: the client got `ConnectionClosedError`, `rcvd: 1011 (internal error)`,
  and the server logged `ERROR: connection handler failed` on logger `websockets.server` after the closing handshake [RUN p12].
  A bug in a test mock therefore looks like a server-side 1011 to the client under test.
- TLS mock: `serve(handler, "127.0.0.1", 0, ssl=server_ctx)`.
- pytest: `@pytest_asyncio.fixture` that starts the mock on port 0, yields it and stops it; 5 tests passed in
  0.11 s with `asyncio_mode=auto` and `asyncio_default_fixture_loop_scope=function` (the repository's settings).

## 2.9 Client skeleton against the mock: results [RUN p08, asyncio and uvloop]

Design of `ws_client_skeleton.RealtimeClient` (full source in Appendix A):
- outer loop: `async for ws in connect(..., ping_interval=None, proxy=None, process_exception=..., reconnect_delays=...)`
  inside `contextlib.aclosing`; connect failures and session failures share one exponential `Backoff`, reset
  only after a session that lived at least `healthy_after` seconds;
- per session: one reader task and one setup task. Setup sends LOGIN (token from an injected
  `async token_provider(force_refresh: bool)`), then REG for every desired group from local state;
- reader: `async with asyncio.timeout(heartbeat_timeout): raw = await ws.recv(decode=True)`; a timeout raises
  `HeartbeatTimeout` and the socket is aborted. PING is echoed with the unchanged text, REAL goes to
  `client.events` (bounded queue), control replies resolve the pending future, SYSTEM raises `KickedByServer`;
- control requests are serialised by a lock because replies carry no correlation id;
- `subscribe()` updates the desired state and applies it at once when connected;
- LOGIN rejection forces `token_provider(True)` next time; `max_login_failures` consecutive rejections raise
  `FatalClientError`; a SYSTEM kick waits `kick_backoff` before reconnecting;
- `stop()` closes with 1000 and cancels the run task if it is stuck in the library's reconnect sleep.

Scenario log (asyncio run; the uvloop run passed with the same sequence):

```
[  0.30s] A  server down: 3 connect retries so far, no connection
[  0.66s] A  connected: LOGIN -> REG x2 -> REAL flowing (12) | server pings=2 echoes=2 | first event 000660 70100
[  0.73s] B  server close 1001 -> reconnected (conn #2), re-LOGIN + re-REG ok | end reason: closed: received 1001 (going away) going away; then sent 1001 (going away) going away
[  0.84s] C  TCP abort -> reconnected (conn #3) | end reason: closed: no close frame received or sent
[  1.65s] D  silent server -> watchdog fired after 0.60s (heartbeat_timeout=0.6) -> reconnected (conn #4) | no frame for 0.6s
[  1.96s] E  stale token rejected once (conn #5), provider called with force_refresh=[False, True], conn #6 logged in with T2
[  2.37s] F  live subscribe acknowledged; after another reconnect conn #7 has groups ['1', '2', '3']
[  3.02s] G  no PING echo -> server dropped conn #7 after 3 pings/0 echoes -> client reconnected (conn #8)
[  3.84s] H  SYSTEM kick -> waited 0.81s (kick_backoff=0.8) before reconnecting | states: ['kicked']
[  4.55s] I  server restart -> 2 failed connect attempt(s) while down, then conn #10 | closed: received 1001 (going away); then sent 1001 (going away)
[  4.56s] J  20 concurrent subscribe() calls -> all acked=True, server got 39 extra control msgs (serialised by the lock)
[  4.57s] K  stop() -> server saw close code 1000 (client_close); run task finished cleanly; no leftover client tasks
[  4.57s]    totals: connects=10 logins_ok=9 login_rejects=1 regs_sent=62 pings_echoed=3 reals=51 heartbeat_timeouts=1 kicks=1 dropped_events=0
[  4.57s]    session backoff sleeps: [0.05, 0.1, 0.05, 0.1, 0.2, 0.4, 0.05, 0.8, 0.1]
[  4.73s] L  always-rejecting server -> FatalClientError: 3 consecutive LOGIN rejections after 3 connections in 0.16s; force_refresh flags [False, True, True]
[  5.28s] M  stop() during the library's reconnect sleep -> returned in 0.30s (task cancelled=True)
[  5.28s] N  handshake 403 -> FatalClientError: handshake failed: server rejected WebSocket connection: HTTP 403
[  5.33s] N  untrusted TLS certificate -> raised SSLCertVerificationError instead of retrying forever (connect_retries=0)
ALL SCENARIOS PASSED
```

Each line is backed by assertions in p08 (server-side connection records: token, `received` order
`LOGIN, REG, REG`, subscription view per connection, close code).

Known limits of the skeleton (not bugs found by the run, but things the real client must decide)
- `_publish` drops events when the queue is full and only counts them. Order/fill events must never be dropped
  silently: use a separate unbounded queue for account types or trigger a REST reconciliation on overflow.
- Scenario J shows `subscribe()` re-sending a whole group per change (39 control messages for 20 calls).
  Batch changes before sending.
- The mock's error codes (9001 to 9003), its "drop a client that does not echo PING" rule and the SYSTEM kick
  sequence are inventions of the mock. Only the client's reaction is verified.
- A token that expires while the socket stays up is not exercised (the real behaviour is unknown).

---

# DO / DO NOT

httpx
- DO create one long-lived `AsyncClient` per purpose inside the running event loop and close it at shutdown.
- DO put `verify`, `limits`, `retries` on `httpx.AsyncHTTPTransport(...)` when you pass `transport=`.
- DO set all four timeouts explicitly and add `asyncio.timeout()` where a total deadline matters.
- DO re-send an order only when `classify(exc) is Delivery.NOT_SENT`; otherwise reconcile first.
- DO use `transport retries` for connect-phase resilience; they never re-send a request.
- DO set `logging.getLogger("httpx").setLevel(logging.WARNING)` and log path + status from your own hook.
- DO use `MockTransport` for unit tests and a real local server for timeout/disconnect behaviour.
- DO NOT rely on `except TimeoutError` or `except OSError` to catch httpx errors; catch `httpx.TransportError`.
- DO NOT blind-retry `ReadTimeout`, `ReadError`, `RemoteProtocolError`, `WriteTimeout`, or a cancelled call for an order.
- DO NOT pass `limits=`/`verify=` to the client together with `transport=`; they are ignored.
- DO NOT expect env proxies or `retries` to combine: explicit transport ignores env proxies, proxy transports ignore `retries`.
- DO NOT use `ASGITransport` to test timeouts, lifespan or streaming.
- DO NOT share an `AsyncClient` between event loops or create it at import time.
- DO NOT use `httpx.Limits()` thinking it equals the defaults, `verify=False`, `verify="<path>"`, `proxies=`, or `http2=True`.
- DO NOT catch `httpx.HTTPError` around Anthropic SDK calls; that SDK raises `httpx2`/`anthropic` errors.

websockets
- DO import from `websockets.asyncio.client` / `websockets.asyncio.server`.
- DO pass `proxy=None` (or an explicit proxy) and an explicit `ssl=` context.
- DO run exactly one reader task, keep it fast, echo the JSON PING with the received text unchanged.
- DO keep the desired subscriptions in local state and re-LOGIN + re-REG on every new connection.
- DO implement a watchdog on "time since last received frame" and abort the socket when it fires.
- DO add your own backoff after short-lived sessions, and a long one after a duplicate-login kick.
- DO make TLS certificate errors and repeated LOGIN rejections fatal and alert on them.
- DO wrap the reconnect iterator in `contextlib.aclosing` and set a short `close_timeout`.
- DO NOT use `except ConnectionClosed: continue` without a delay.
- DO NOT treat `ConnectionClosedOK` (1000/1001) as "finished"; the stream is gone, reconnect.
- DO NOT write the reader as a bare `async for message in ws` if you need to know why it ended.
- DO NOT call `recv()` from two tasks, and DO NOT `send()` a dict.
- DO NOT leave `ping_interval` at 20 s until the real server is known to answer Ping frames.
- DO NOT block the reader with slow handlers (database writes, LLM calls); hand off through a queue.

# Open questions (need the official spec or a test against the mock-trading host)

1. Does the Kiwoom WebSocket server answer protocol-level Ping frames? Decides whether `ping_interval` can be enabled.
2. Interval of the server's JSON PING and its tolerance for a missing echo. Decides `heartbeat_timeout` (the 90 s default in the skeleton is a guess).
3. Idle keep-alive timeout of the Kiwoom REST front end. `keepalive_expiry` of the query client should be lower.
4. How rate limiting is signalled over REST (HTTP 429 with `Retry-After`, or HTTP 200 with a non-zero `return_code`), and whether a 5xx can follow an accepted order.
5. Whether an order request can carry a client-side idempotency key or client order id, which would allow safe re-sends after an ambiguous failure.
6. What the server does after a rejected LOGIN and on a duplicate login (close code, SYSTEM message sequence).
7. Whether real-time frames are text or binary, whether permessage-deflate is negotiated, and the largest REAL frame (default `max_size` is 1 MiB).
8. Whether an established socket survives expiry of the token it logged in with.
9. Whether the production VM needs an egress proxy or a registered source IP; that changes `proxy=` for both libraries.

---

# Appendix A: `ws_client_skeleton.py` (verbatim, executed by p08 and p10)

```python
"""Reconnecting real-time WebSocket client skeleton (websockets 17.4, asyncio).

What it does, in order, on every (re)connection:
  1. connect            - 'async for ws in connect(...)' handles connect-phase failures with backoff
  2. LOGIN              - token from an injected async provider; a rejection forces a token refresh
  3. re-REG             - every desired subscription group is registered again from local state
  4. receive loop       - PING is echoed unchanged; REAL goes to a queue; control replies resolve futures
  5. heartbeat watchdog - no frame of any kind for `heartbeat_timeout` seconds => the link is declared dead
  6. session backoff    - the library only backs off when CONNECT fails; a session that dies right after
                          connecting (kick, login reject) would otherwise reconnect in a hot loop

Message shapes follow the sibling note k5_websocket.md (not verified against the real server here).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random
import ssl as ssl_module
from collections.abc import Awaitable, Callable, Generator
from dataclasses import dataclass, field
from typing import Any

from websockets.asyncio.client import ClientConnection, connect
from websockets.client import process_exception as default_process_exception
from websockets.exceptions import ConnectionClosed, InvalidHandshake

log = logging.getLogger("kiwoom.ws")

TokenProvider = Callable[[bool], Awaitable[str]]  # arg: force_refresh
StateCallback = Callable[[str, str], None]  # (state, detail)


class SessionError(Exception):
    """Base for errors that end one WebSocket session (the client then reconnects)."""


class LoginRejected(SessionError):
    def __init__(self, code: Any, msg: str) -> None:
        super().__init__(f"LOGIN rejected: return_code={code} {msg}")
        self.code = code


class RegRejected(SessionError):
    pass


class HeartbeatTimeout(SessionError):
    pass


class ControlTimeout(SessionError):
    pass


class KickedByServer(SessionError):
    pass


class FatalClientError(Exception):
    """Raised out of run(): reconnecting cannot help (bad URI/handshake, repeated login rejections)."""


@dataclass(frozen=True)
class Subscription:
    grp_no: str
    items: tuple[str, ...]
    types: tuple[str, ...]

    def reg_message(self, refresh: str = "1") -> dict[str, Any]:
        return {"trnm": "REG", "grp_no": self.grp_no, "refresh": refresh, "data": [{"item": list(self.items), "type": list(self.types)}]}


@dataclass
class WsConfig:
    uri: str
    heartbeat_timeout: float = 90.0  # silence (no PING, no REAL, nothing) longer than this => reconnect
    control_timeout: float = 10.0  # deadline for LOGIN / REG / REMOVE replies and for the PING echo write
    open_timeout: float = 10.0
    close_timeout: float = 3.0
    ws_ping_interval: float | None = None  # protocol-level Ping frames; None = rely on the JSON heartbeat
    ws_ping_timeout: float | None = None
    max_size: int = 4 * 2**20
    backoff_initial: float = 1.0
    backoff_max: float = 60.0
    backoff_factor: float = 2.0
    backoff_jitter: float = 0.2  # +-20 %
    healthy_after: float = 30.0  # a session that lived this long resets the backoff
    kick_backoff: float = 300.0  # wait after a SYSTEM kick (duplicate login): do not fight the other session
    max_login_failures: int = 3
    event_queue_size: int = 10_000
    ssl: ssl_module.SSLContext | None = None  # wss:// only; None => ssl.create_default_context()
    proxy: str | None = None  # None = always direct (the library default True would read HTTPS_PROXY)


@dataclass
class Stats:
    connects: int = 0
    logins_ok: int = 0
    login_rejects: int = 0
    regs_sent: int = 0
    pings_echoed: int = 0
    reals: int = 0
    dropped_events: int = 0
    heartbeat_timeouts: int = 0
    kicks: int = 0
    session_ends: list[str] = field(default_factory=list)
    backoff_sleeps: list[float] = field(default_factory=list)
    connect_retries: int = 0


class Backoff:
    def __init__(self, initial: float, maximum: float, factor: float, jitter: float) -> None:
        self.initial, self.maximum, self.factor, self.jitter = initial, maximum, factor, jitter
        self._n = 0

    def reset(self) -> None:
        self._n = 0

    def next(self) -> float:
        base = min(self.maximum, self.initial * self.factor**self._n)
        self._n += 1
        return base * (1 + random.uniform(-self.jitter, self.jitter))


class RealtimeClient:
    def __init__(self, cfg: WsConfig, token_provider: TokenProvider, on_state: StateCallback | None = None) -> None:
        self.cfg = cfg
        self._token_provider = token_provider
        self._on_state = on_state or (lambda state, detail: None)
        self.events: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=cfg.event_queue_size)
        self.stats = Stats()
        self.connected = asyncio.Event()  # set while logged in and fully subscribed
        self.echo_pings = True  # test hook: set False to simulate a client that forgets to answer PING
        self._desired: dict[str, Subscription] = {}
        self._applied: dict[str, Subscription] = {}
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._ctl_lock = asyncio.Lock()  # one control request in flight: replies carry no correlation id
        self._ws: ClientConnection | None = None
        self._task: asyncio.Task[None] | None = None
        self._stopping = False
        self._stop_event = asyncio.Event()
        self._force_token_refresh = False
        self._login_failures = 0
        self._backoff = Backoff(cfg.backoff_initial, cfg.backoff_max, cfg.backoff_factor, cfg.backoff_jitter)

    # ------------------------------------------------------------------ public API
    def start(self) -> asyncio.Task[None]:
        self._task = asyncio.create_task(self.run(), name="kiwoom-ws-run")
        return self._task

    async def stop(self, timeout: float = 5.0) -> None:
        self._stopping = True
        self._stop_event.set()
        ws = self._ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close(1000, "client shutdown")  # graceful: close frame, wait for the peer's
        if self._task is not None and not self._task.done():
            done, _ = await asyncio.wait({self._task}, timeout=timeout)
            if not done:  # e.g. stuck inside the library's own reconnect sleep
                self._task.cancel()
                await asyncio.gather(self._task, return_exceptions=True)
        self._state("stopped", "")

    async def subscribe(self, grp_no: str, items: list[str], types: list[str]) -> bool:
        """Add to the desired state; apply now if connected. Returns True when the server acknowledged."""
        old = self._desired.get(grp_no)
        merged_items = tuple(dict.fromkeys((old.items if old else ()) + tuple(items)))
        merged_types = tuple(dict.fromkeys((old.types if old else ()) + tuple(types)))
        self._desired[grp_no] = Subscription(grp_no, merged_items, merged_types)
        ws = self._ws
        if ws is None or not self.connected.is_set():
            return False  # will be registered by the next session setup
        try:
            await self._sync_subscriptions(ws)
        except (SessionError, ConnectionClosed):
            return False  # stays in the desired state; re-applied after the reconnect
        return True

    # ------------------------------------------------------------------ main loop
    async def run(self) -> None:
        cfg = self.cfg
        loop = asyncio.get_running_loop()

        def connect_delays() -> Generator[float]:
            while True:  # shared with the session backoff so both phases escalate together
                self.stats.connect_retries += 1
                yield self._backoff.next()

        kwargs: dict[str, Any] = {}
        if cfg.ssl is not None:
            kwargs["ssl"] = cfg.ssl
        agen = connect(
            cfg.uri,
            open_timeout=cfg.open_timeout,
            ping_interval=cfg.ws_ping_interval,
            ping_timeout=cfg.ws_ping_timeout,
            close_timeout=cfg.close_timeout,
            max_size=cfg.max_size,
            proxy=cfg.proxy,
            process_exception=self._process_connect_exception,
            reconnect_delays=connect_delays,
            **kwargs,
        ).__aiter__()
        self._state("connecting", cfg.uri)
        try:
            async with contextlib.aclosing(agen):  # deterministic close of the generator and its socket
                async for ws in agen:
                    self.stats.connects += 1
                    self._ws = ws
                    started = loop.time()
                    delay: float | None = None
                    try:
                        await self._session(ws)
                        reason = "session returned"
                    except ConnectionClosed as e:
                        reason = f"closed: {e}"
                    except LoginRejected as e:
                        self.stats.login_rejects += 1
                        self._login_failures += 1
                        self._force_token_refresh = True
                        reason = str(e)
                        self._state("login_rejected", reason)
                        if self._login_failures >= cfg.max_login_failures:
                            raise FatalClientError(f"{self._login_failures} consecutive LOGIN rejections") from e
                    except HeartbeatTimeout as e:
                        self.stats.heartbeat_timeouts += 1
                        reason = str(e)
                        ws.transport.abort()  # peer is presumed dead: skip the closing handshake
                    except KickedByServer as e:
                        self.stats.kicks += 1
                        reason = str(e)
                        delay = cfg.kick_backoff
                        self._state("kicked", reason)
                    except SessionError as e:
                        reason = f"{type(e).__name__}: {e}"
                    finally:
                        self._ws = None
                        self.connected.clear()
                    self.stats.session_ends.append(reason)
                    if self._stopping:
                        break
                    self._state("disconnected", reason)
                    if delay is None:
                        if loop.time() - started >= cfg.healthy_after:
                            self._backoff.reset()
                        delay = self._backoff.next()
                    self.stats.backoff_sleeps.append(delay)
                    if await self._sleep_or_stop(delay):
                        break
                    self._state("connecting", cfg.uri)
        except InvalidHandshake as e:  # fatal by process_exception: 4xx handshake, bad proxy, ...
            raise FatalClientError(f"handshake failed: {e}") from e

    def _process_connect_exception(self, exc: Exception) -> Exception | None:
        # Default policy retries OSError (incl. TLS certificate errors!), TimeoutError, EOF, 500/502/503/504.
        if isinstance(exc, ssl_module.SSLCertVerificationError):
            return exc  # a certificate problem will not fix itself: fail loudly instead of retrying forever
        verdict = default_process_exception(exc)
        if verdict is None:
            self._state("connect_failed", f"{type(exc).__name__}: {exc}")
        return verdict

    async def _sleep_or_stop(self, delay: float) -> bool:
        """Sleep `delay` seconds; return True at once if stop() was called."""
        try:
            async with asyncio.timeout(delay):
                await self._stop_event.wait()
            return True
        except TimeoutError:
            return False

    def _state(self, state: str, detail: str) -> None:
        log.info("ws state=%s %s", state, detail)
        try:
            self._on_state(state, detail)
        except Exception:  # a broken callback must never kill the connection loop
            log.exception("on_state callback failed")

    # ------------------------------------------------------------------ one session
    async def _session(self, ws: ClientConnection) -> None:
        self._applied = {}
        reader = asyncio.create_task(self._reader(ws), name="kiwoom-ws-reader")
        setup = asyncio.create_task(self._setup(ws), name="kiwoom-ws-setup")
        try:
            done, _ = await asyncio.wait({reader, setup}, return_when=asyncio.FIRST_COMPLETED)
            if setup not in done:  # the reader died first (closed / heartbeat / kick)
                setup.cancel()
                await asyncio.gather(setup, return_exceptions=True)
                reader.result()  # re-raises the reader's exception
                raise SessionError("reader exited without an error")
            setup.result()  # re-raises LoginRejected / RegRejected / ControlTimeout
            self._login_failures = 0
            self.connected.set()
            self._state("connected", f"{len(self._applied)} subscription group(s)")
            await reader  # runs until the connection dies; always ends with an exception
        finally:
            for task in (reader, setup):
                if not task.done():
                    task.cancel()
            await asyncio.gather(reader, setup, return_exceptions=True)
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(SessionError("session ended"))
            self._pending.clear()

    async def _setup(self, ws: ClientConnection) -> None:
        token = await self._token_provider(self._force_token_refresh)
        reply = await self._request(ws, {"trnm": "LOGIN", "token": token})
        if str(reply.get("return_code")) != "0":
            raise LoginRejected(reply.get("return_code"), str(reply.get("return_msg", "")))
        self._force_token_refresh = False
        self.stats.logins_ok += 1
        await self._sync_subscriptions(ws)

    async def _sync_subscriptions(self, ws: ClientConnection) -> None:
        """Register every desired group that this session has not acknowledged yet."""
        while True:
            todo = [s for g, s in self._desired.items() if self._applied.get(g) != s]
            if not todo:
                return
            for sub in todo:
                reply = await self._request(ws, sub.reg_message())
                self.stats.regs_sent += 1
                if str(reply.get("return_code")) != "0":
                    raise RegRejected(f"REG grp {sub.grp_no}: {reply.get('return_code')} {reply.get('return_msg')}")
                self._applied[sub.grp_no] = sub

    async def _request(self, ws: ClientConnection, payload: dict[str, Any]) -> dict[str, Any]:
        trnm = payload["trnm"]
        async with self._ctl_lock:
            fut: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
            self._pending[trnm] = fut
            try:
                async with asyncio.timeout(self.cfg.control_timeout):
                    await ws.send(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
                    return await fut
            except TimeoutError:
                raise ControlTimeout(f"no {trnm} reply within {self.cfg.control_timeout}s") from None
            finally:
                self._pending.pop(trnm, None)

    async def _reader(self, ws: ClientConnection) -> None:
        cfg = self.cfg
        while True:
            try:
                async with asyncio.timeout(cfg.heartbeat_timeout):  # recv() is cancel-safe
                    raw = await ws.recv(decode=True)
            except TimeoutError:
                raise HeartbeatTimeout(f"no frame for {cfg.heartbeat_timeout}s") from None
            try:
                msg = json.loads(raw)
                trnm = msg.get("trnm")
            except (ValueError, AttributeError):
                log.warning("ignoring non-JSON-object frame (%d chars)", len(raw))
                continue
            if trnm == "PING":
                if self.echo_pings:
                    try:
                        async with asyncio.timeout(cfg.control_timeout):
                            await ws.send(raw)  # echo the received text unchanged
                    except TimeoutError:  # write buffer full: the peer stopped reading
                        raise ControlTimeout("PING echo could not be written") from None
                    self.stats.pings_echoed += 1
            elif trnm == "REAL":
                self.stats.reals += 1
                self._publish(msg)
            elif trnm == "SYSTEM":
                self._publish(msg)
                raise KickedByServer(f"SYSTEM {msg.get('code')}: {msg.get('message')}")
            elif (fut := self._pending.get(trnm)) is not None and not fut.done():
                fut.set_result(msg)
            else:
                log.warning("unsolicited %s message", trnm)
                self._publish(msg)

    def _publish(self, msg: dict[str, Any]) -> None:
        try:
            self.events.put_nowait(msg)
        except asyncio.QueueFull:
            # Skeleton policy: count and drop. A real client must NOT silently drop account events
            # (order/fill): either use an unbounded queue for them or trigger a REST reconciliation.
            self.stats.dropped_events += 1
```

# Appendix B: `mock_kiwoom_ws.py` (verbatim, executed by p08 and p10)

```python
"""Local mock of a Kiwoom-style real-time WebSocket server (websockets 17.4 asyncio server API).

Wire protocol (message SHAPES are copied from the sibling research note k5_websocket.md; they were
NOT verified against the real server by this probe):

  C->S {"trnm":"LOGIN","token":"..."}            S->C {"trnm":"LOGIN","return_code":0,"return_msg":""}
  C->S {"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":[..],"type":[..]}]}
                                                 S->C {"trnm":"REG","return_code":0,"return_msg":""}
  C->S {"trnm":"REMOVE","grp_no":"1","data":[...]} S->C {"trnm":"REMOVE","return_code":0,"return_msg":""}
  S->C {"trnm":"PING"}                           C->S the same text, echoed unchanged
  S->C {"trnm":"REAL","data":[{"type":"0B","name":"...","item":"005930","values":{...}}]}
  S->C {"trnm":"SYSTEM","code":"R10001","message":"..."}   then the server closes

Mock-only behaviour (invented for testing, clearly not Kiwoom facts):
  * error return_code values are 9001 (bad token), 9002 (not logged in), 9003 (unknown trnm)
  * a client that does not echo PING within `ping_timeout` is dropped at TCP level
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed


@dataclass
class ConnRecord:
    idx: int
    ws: ServerConnection
    opened_at: float = field(default_factory=time.monotonic)
    token: str | None = None
    logged_in: bool = False
    login_attempts: int = 0
    subs: dict[str, dict[str, set[str]]] = field(default_factory=dict)  # grp_no -> {"item": set, "type": set}
    received: list[str] = field(default_factory=list)  # trnm of every client message, in order
    pings_sent: int = 0
    echoes: int = 0
    last_echo: float = field(default_factory=time.monotonic)
    reals_sent: int = 0
    silent: bool = False
    ended: str | None = None  # how the connection ended, from the server's point of view
    close_code: int | None = None

    def sub_view(self) -> dict[str, tuple[list[str], list[str]]]:
        return {g: (sorted(v["item"]), sorted(v["type"])) for g, v in sorted(self.subs.items())}


class MockKiwoomWs:
    def __init__(
        self,
        *,
        valid_tokens: set[str],
        ping_interval: float = 0.15,
        ping_timeout: float = 0.5,
        real_interval: float = 0.05,
        close_after_login_reject: bool = False,
    ) -> None:
        self.valid_tokens = valid_tokens
        self.ping_interval = ping_interval
        self.ping_timeout = ping_timeout
        self.real_interval = real_interval
        self.close_after_login_reject = close_after_login_reject
        self.conns: list[ConnRecord] = []
        self.port = 0
        self._server: Server | None = None

    # ------------------------------------------------------------------ lifecycle
    async def start(self, port: int = 0) -> None:
        # ping_interval=None: this mock does not use protocol-level Ping frames, only the JSON PING.
        self._server = await serve(self._handler, "127.0.0.1", port, ping_interval=None, close_timeout=0.3)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()  # 1001 going away to every open connection
            await self._server.wait_closed()
            self._server = None

    @property
    def uri(self) -> str:
        return f"ws://127.0.0.1:{self.port}/api/dostk/websocket"

    @property
    def current(self) -> ConnRecord:
        return self.conns[-1]

    # ------------------------------------------------------------------ fault injection
    async def inject(self, mode: str) -> None:
        rec = self.current
        if mode == "close":  # graceful close frame, code 1001
            rec.ended = "server_close_1001"
            await rec.ws.close(1001, "going away")
        elif mode == "abort":  # TCP dropped without a close frame
            rec.ended = "server_abort"
            rec.ws.transport.abort()
        elif mode == "silent":  # socket stays open but nothing is sent any more (half-dead link)
            rec.silent = True
        elif mode == "kick":  # duplicate-login style notice, then close
            rec.ended = "server_kick"
            await rec.ws.send(json.dumps({"trnm": "SYSTEM", "code": "R10001", "message": "mock: same app key connected elsewhere"}, ensure_ascii=False))
            await rec.ws.close(1000, "kicked")
        else:
            raise ValueError(mode)

    # ------------------------------------------------------------------ connection handler
    async def _handler(self, ws: ServerConnection) -> None:
        rec = ConnRecord(idx=len(self.conns) + 1, ws=ws)
        self.conns.append(rec)
        pinger = asyncio.create_task(self._pinger(rec))
        pusher = asyncio.create_task(self._pusher(rec))
        try:
            async for raw in ws:
                await self._on_message(rec, raw)
            rec.ended = rec.ended or "client_close"
        except ConnectionClosed:
            rec.ended = rec.ended or "connection_lost"
        finally:
            rec.close_code = ws.close_code
            pinger.cancel()
            pusher.cancel()
            await asyncio.gather(pinger, pusher, return_exceptions=True)

    async def _on_message(self, rec: ConnRecord, raw: str | bytes) -> None:
        msg: dict[str, Any] = json.loads(raw)
        trnm = msg.get("trnm")
        rec.received.append(str(trnm))
        if trnm == "PING":
            rec.echoes += 1
            rec.last_echo = time.monotonic()
            return
        if trnm == "LOGIN":
            rec.login_attempts += 1
            rec.token = msg.get("token")
            if rec.token in self.valid_tokens:
                rec.logged_in = True
                await self._reply(rec, {"trnm": "LOGIN", "return_code": 0, "return_msg": ""})
            else:
                await self._reply(rec, {"trnm": "LOGIN", "return_code": 9001, "return_msg": "mock: invalid or expired token"})
                if self.close_after_login_reject:
                    rec.ended = "login_rejected"
                    await rec.ws.close(1008, "login rejected")
            return
        if not rec.logged_in:
            await self._reply(rec, {"trnm": trnm, "return_code": 9002, "return_msg": "mock: not logged in"})
            return
        if trnm == "REG":
            grp = str(msg["grp_no"])
            if msg.get("refresh") == "0":
                rec.subs.pop(grp, None)
            slot = rec.subs.setdefault(grp, {"item": set(), "type": set()})
            for entry in msg.get("data", []):
                slot["item"].update(entry.get("item", []))
                slot["type"].update(entry.get("type", []))
            await self._reply(rec, {"trnm": "REG", "return_code": 0, "return_msg": ""})
        elif trnm == "REMOVE":
            grp = str(msg["grp_no"])
            slot = rec.subs.get(grp)
            if slot is not None:
                for entry in msg.get("data", []):
                    slot["item"].difference_update(entry.get("item", []))
                if not slot["item"]:
                    rec.subs.pop(grp)
            await self._reply(rec, {"trnm": "REMOVE", "return_code": 0, "return_msg": ""})
        else:
            await self._reply(rec, {"trnm": trnm, "return_code": 9003, "return_msg": "mock: unknown trnm"})

    async def _reply(self, rec: ConnRecord, payload: dict[str, Any]) -> None:
        if not rec.silent:
            await rec.ws.send(json.dumps(payload, ensure_ascii=False))

    async def _pinger(self, rec: ConnRecord) -> None:
        try:
            while True:
                await asyncio.sleep(self.ping_interval)
                if rec.silent:
                    continue
                if rec.pings_sent and time.monotonic() - rec.last_echo > self.ping_timeout:
                    rec.ended = "no_ping_echo"
                    rec.ws.transport.abort()
                    return
                await rec.ws.send('{"trnm":"PING"}')
                rec.pings_sent += 1
        except ConnectionClosed:
            pass

    async def _pusher(self, rec: ConnRecord) -> None:
        price = 70000
        try:
            while True:
                await asyncio.sleep(self.real_interval)
                if rec.silent or not rec.logged_in:
                    continue
                for slot in list(rec.subs.values()):
                    if "0B" not in slot["type"]:
                        continue
                    for item in sorted(slot["item"]):
                        price += 100
                        await rec.ws.send(json.dumps(
                            {"trnm": "REAL", "data": [{"type": "0B", "name": "주식체결", "item": item, "values": {"10": str(price), "20": time.strftime("%H%M%S")}}]},
                            ensure_ascii=False,
                        ))
                        rec.reals_sent += 1
        except ConnectionClosed:
            pass
```

# Appendix C: `submit_order()` from `p11_recommended_http.py` (verbatim, executed)

```python
async def submit_order(order: httpx.AsyncClient, body: dict[str, Any], *, token: str, api_id: str, attempts: int = 3, deadline: float = 15.0) -> dict[str, Any]:
    """POST an order. Re-sends only when the previous attempt provably never reached the server."""
    last: BaseException | None = None
    for i in range(attempts):
        try:
            async with asyncio.timeout(deadline):  # httpx read timeout is per chunk; this is the total budget
                r = await order.post("/api/dostk/ordr", json=body, headers={"authorization": f"Bearer {token}", "api-id": api_id})
        except httpx.TransportError as e:
            if classify(e) is Delivery.NOT_SENT:
                last = e
                await asyncio.sleep(0.05 * 2**i)
                continue
            raise OrderOutcomeUnknown(f"{type(e).__name__}: {e}") from e
        except TimeoutError as e:  # the asyncio.timeout() budget: request may be in flight
            raise OrderOutcomeUnknown("total deadline exceeded") from e
        if r.status_code >= 500:
            raise OrderOutcomeUnknown(f"HTTP {r.status_code}")  # the server answered, but did it place the order?
        r.raise_for_status()  # 4xx: rejected, definitely not placed
        try:
            return r.json()
        except ValueError as e:
            raise OrderOutcomeUnknown("2xx with an unparsable body") from e
    raise httpx.ConnectError(f"order not sent after {attempts} attempts") from last
```

# Appendix D: pytest fixtures from `p10_test_pytest_fixtures.py` (verbatim, 5 passed)

```python
@pytest_asyncio.fixture
async def ws_server() -> AsyncIterator[MockKiwoomWs]:
    server = MockKiwoomWs(valid_tokens={"T1"}, ping_interval=0.05, ping_timeout=0.3, real_interval=0.02)
    await server.start()  # port 0 -> ephemeral
    yield server
    await server.stop()


@pytest_asyncio.fixture
async def ws_client(ws_server: MockKiwoomWs) -> AsyncIterator[RealtimeClient]:
    async def token(force: bool) -> str:
        return "T1"

    cfg = WsConfig(uri=ws_server.uri, heartbeat_timeout=0.5, control_timeout=0.5, close_timeout=0.3,
                   backoff_initial=0.02, backoff_max=0.2, backoff_jitter=0.0, healthy_after=0.2)
    client = RealtimeClient(cfg, token)
    await client.subscribe("2", ["005930"], ["0B"])
    client.start()
    async with asyncio.timeout(2):
        await client.connected.wait()
    yield client
    await client.stop(timeout=1.0)


@pytest_asyncio.fixture
async def http_client() -> AsyncIterator[tuple[httpx.AsyncClient, list[httpx.Request]]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/oauth2/token":
            return httpx.Response(200, json={"token": "T1", "token_type": "bearer", "expires_dt": "20261223090000", "return_code": 0})
        return httpx.Response(200, json={"return_code": 0, "echo": json.loads(request.content)}, headers={"cont-yn": "N", "next-key": ""})

    async with httpx.AsyncClient(base_url="https://mockapi.test", transport=httpx.MockTransport(handler)) as client:
        yield client, seen
```

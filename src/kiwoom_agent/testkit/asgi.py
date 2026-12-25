"""소켓 없는 ASGI 클라이언트(testing.md 6.4절).

앱을 같은 이벤트 루프에서 직접 부르므로 스트리밍과 lifespan까지 시험할 수 있다. 가상 루프에서는
`hold`에 가상 시계의 `hold`를 넘긴다. API를 부르거나 기다리는 동안 가상 시간이 멈춰서, API가
원장에 쓰는 일이 가상 시각의 한 점에서 일어난다.

기한은 `SseStream`의 읽기에만 있다. 그 밖의 자리에서 앱이 멈추면 테스트의 제한 시간이 잡는다.
"""

import asyncio
from codecs import getincrementaldecoder
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext
from dataclasses import dataclass
from json import dumps, loads
from typing import Any, Final
from urllib.parse import quote, unquote, urlencode, urlsplit

from kiwoom_agent.core.clock import SystemClock
from kiwoom_agent.core.ids import IdFactory, SystemIdFactory

type _Hold = Callable[[], AbstractAsyncContextManager[None]]
type _Query = Mapping[str, str | Sequence[str]]
type _Headers = Mapping[str, str | None]
type _Message = dict[str, Any]

# uvicorn이 HTTP에 알리는 판. 2.4부터는 앱이 끊김을 `receive`가 아니라 `send`의 예외로 안다.
_ASGI: Final = {"version": "3.0", "spec_version": "2.3"}


@dataclass(frozen=True, slots=True)
class AsgiResponse:
    status: int
    headers: Mapping[str, str]  # 이름은 소문자. 되풀이된 헤더는 ", "로 잇는다
    body: bytes

    def json(self) -> Any:
        return loads(self.body)


@dataclass(frozen=True, slots=True)
class SseFrame:
    event: str  # event 줄이 없으면 "message"
    id: str | None
    data: Any  # JSON으로 푼 값


class AsgiClient:
    """브라우저 하나. 쿠키와 CSRF 토큰을 기억하고 모든 요청에 `Origin`을 붙인다."""

    def __init__(
        self,
        app: Any,
        *,
        origin: str = "http://127.0.0.1:8000",
        hold: _Hold | None = None,
        ids: IdFactory | None = None,
    ) -> None:
        self._app = app
        self._origin = origin
        self._hold: _Hold = hold or nullcontext
        self._ids: IdFactory = ids or SystemIdFactory()
        self._state: dict[str, Any] = {}  # lifespan이 채우고 요청마다 사본을 받는 상태
        self.cookies: dict[str, str] = {}
        self.csrf: str | None = None
        self.transcript: list[tuple[str, str, int, bytes]] = []  # (메서드, 경로, 상태, 응답 본문)

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        query: _Query | None = None,
        headers: _Headers | None = None,
    ) -> AsgiResponse:
        """요청 하나를 보내고 앱이 끝날 때까지 기다린다.

        `json`이 bytes면 그대로 보낸다(깨진 본문의 시험). 헤더 값이 None이면 그 헤더를 뺀다
        (`Origin` 없는 요청의 시험).

        Raises:
            앱이 낸 예외를 그대로 올린다. 다만 500 응답까지 보내고 다시 던진 예외는 서버의
            로그에 남기려는 것이므로 응답을 돌려준다.
            RuntimeError: 실제 서버가 거절하는 차례로 응답을 보냈다. 앱이 삼켜도 올린다.
        """
        body = _encoded(json)
        content = {} if json is None else {"content-type": "application/json"}
        scope = self._scope(method, path, query, content | _lowered(headers), body)
        exchange = _Exchange(body)
        async with self._hold(), _task_group() as group:
            group.create_task(exchange.run(self._app, scope))
        if exchange.refused or not exchange.complete or exchange.status != 500:
            exchange.raise_error()
        if not exchange.complete:
            raise AssertionError(f"앱이 응답을 끝내지 않았다: {method} {path}")
        return self._received(method, path, exchange)

    async def get(self, path: str, **kw: Any) -> AsgiResponse:
        return await self.request("GET", path, **kw)

    async def post(self, path: str, **kw: Any) -> AsgiResponse:
        return await self.request("POST", path, **kw)

    async def login(self, username: str, password: str) -> None:
        """로그인하고 CSRF 토큰을 받는다. 어느 단계든 200이 아니면 AssertionError."""
        credentials = {"username": username, "password": password}
        _expect_ok(await self.post("/api/auth/login", json=credentials))
        session = _expect_ok(await self.get("/api/auth/session"))
        self.csrf = session.json()["csrf_token"]

    async def command(
        self,
        path: str,
        body: Mapping[str, Any] | None = None,
        *,
        profile: str,
        idempotency_key: str | None = None,
    ) -> AsgiResponse:
        """운영자 명령. 본문의 `expect`에 `profile`을 더한다(본문이 이미 정했으면 그대로 둔다)."""
        given = dict(body or {})
        given["expect"] = {"profile": profile, **given.get("expect", {})}
        headers = {
            "x-csrf-token": self.csrf,
            "idempotency-key": idempotency_key or self._ids.token_hex(8),
        }
        return await self.post(path, json=given, headers=headers)

    @asynccontextmanager
    async def stream(
        self,
        path: str = "/api/stream",
        *,
        last_event_id: str | None = None,
        query: _Query | None = None,
    ) -> AsyncIterator["SseStream"]:
        """이벤트 스트림을 연다. 나갈 때 `http.disconnect`를 보내고 앱이 끝나기를 기다린다.

        Raises:
            AssertionError: 200이 아닌 응답이 왔다.
        """
        resume = {"accept": "text/event-stream", "last-event-id": last_event_id}
        scope = self._scope("GET", path, query, resume, b"")
        exchange = _Exchange(b"")
        async with _task_group() as group:
            async with self._hold():
                task = group.create_task(exchange.run(self._app, scope))
                await exchange.started.wait()
            try:
                if exchange.status != 200:
                    exchange.raise_error()
                    raise AssertionError(f"스트림이 열리지 않았다: {exchange.status} {path}")
                yield SseStream(exchange, self._hold)
            finally:
                async with self._hold():
                    exchange.gone.set()
                    await task
                self._received("GET", path, exchange)
        exchange.raise_error()

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """앱의 시작과 종료 절차. 어느 쪽이든 실패하면 앱의 메시지를 담은 AssertionError."""
        scope = {"type": "lifespan", "asgi": _ASGI, "state": self._state}
        life = _Lifespan()
        async with _task_group() as group:
            async with self._hold():
                group.create_task(life.run(self._app, scope))
                await life.step("startup")
            try:
                yield
            finally:
                async with self._hold():
                    await life.step("shutdown")

    # ----------------------------------------------------------------- 내부

    def _scope(
        self, method: str, target: str, query: _Query | None, headers: _Headers, body: bytes
    ) -> _Message:
        site = urlsplit(self._origin)
        path, _, inline = target.partition("?")
        raw_path = quote(path, safe="/%:@,;=+~!$&'()*")
        merged = {
            "host": site.netloc,
            "origin": self._origin,
            "cookie": "; ".join(f"{name}={value}" for name, value in self.cookies.items()) or None,
            "content-length": str(len(body)) if body else None,
            **headers,
        }
        return {
            "type": "http",
            "asgi": _ASGI,
            "http_version": "1.1",
            "method": method,
            "scheme": site.scheme,
            "path": unquote(raw_path),
            "raw_path": raw_path.encode(),
            "query_string": "&".join(
                part for part in (inline, urlencode(query or {}, doseq=True)) if part
            ).encode(),
            "root_path": "",
            "headers": [
                (name.encode("latin-1"), value.encode("latin-1"))
                for name, value in merged.items()
                if value is not None
            ],
            "client": ("127.0.0.1", 50000),
            "server": (site.hostname, site.port),
            "state": self._state.copy(),
        }

    def _received(self, method: str, path: str, exchange: "_Exchange") -> AsgiResponse:
        headers: dict[str, str] = {}
        for name, value in exchange.headers:
            headers[name] = f"{headers[name]}, {value}" if name in headers else value
            if name == "set-cookie":
                self._store_cookie(value)
        body = bytes(exchange.body)
        self.transcript.append((method, path, exchange.status, body))
        return AsgiResponse(exchange.status, headers, body)

    def _store_cookie(self, header: str) -> None:
        """`Secure`와 `Path`는 보지 않는다. 수명이 0이면 지운다(로그아웃)."""
        pair, *attributes = (part.strip() for part in header.split(";"))
        name, _, value = pair.partition("=")
        if "max-age=0" in (attribute.lower() for attribute in attributes):
            self.cookies.pop(name, None)
        else:
            self.cookies[name] = value


class SseStream:
    """열려 있는 이벤트 스트림. 주석(keep-alive)은 건너뛴다. 기한은 실제 시간이다."""

    def __init__(self, exchange: "_Exchange", hold: _Hold) -> None:
        self._exchange = exchange
        self._hold = hold
        self._decode = getincrementaldecoder("utf-8")().decode
        self._text = ""  # 아직 빈 줄로 끝나지 않은 부분
        self._ready: list[SseFrame] = []
        self._passed: list[str] = []  # 이미 내준 프레임의 이름. 실패 메시지에 쓴다

    async def next(self, *, timeout_s: float = 2.0) -> SseFrame:
        """다음 프레임.

        Raises:
            TimeoutError: 기한 안에 오지 않았다.
            EOFError: 앱이 스트림을 끝냈다. 예외로 끝났으면 그 예외를 올린다.
        """
        return await self._within(self._read, timeout_s)

    async def until(self, event: str, *, timeout_s: float = 2.0) -> SseFrame:
        """이름이 `event`인 프레임까지 읽는다. 앞의 프레임은 버리고, 기한은 전체에 걸린다."""

        async def read() -> SseFrame:
            while (frame := await self._read()).event != event:
                pass
            return frame

        return await self._within(read, timeout_s)

    async def _within(self, read: Callable[[], Awaitable[SseFrame]], timeout_s: float) -> SseFrame:
        try:
            async with self._hold():
                return await SystemClock().wait_for(read(), timeout_s)
        except TimeoutError:
            raise TimeoutError(f"{timeout_s}초가 지났다. 지나간 프레임: {self._passed}") from None
        except EOFError:
            self._exchange.raise_error()
            raise EOFError(f"스트림이 끝났다. 지나간 프레임: {self._passed}") from None

    async def _read(self) -> SseFrame:
        while not self._ready:
            chunk = await self._exchange.chunks.get()
            if chunk is None:
                self._exchange.chunks.put_nowait(None)  # 다시 읽어도 끝이다
                raise EOFError
            # 줄 끝과 글자가 조각의 경계에서 갈라져도 이어 붙인 뒤에 푼다.
            self._text = (self._text + self._decode(chunk)).replace("\r\n", "\n")
            *blocks, self._text = self._text.split("\n\n")
            self._ready.extend(frame for block in blocks if (frame := _parse_frame(block)))
        frame = self._ready.pop(0)
        self._passed.append(frame.event)
        return frame


class _Exchange:
    """HTTP 호출 하나. 앱이 부르는 `receive`·`send`와 클라이언트가 읽는 쪽을 잇는다."""

    def __init__(self, request_body: bytes) -> None:
        self._request_body: bytes | None = request_body
        self._error: Exception | None = None
        self.refused: RuntimeError | None = None  # `send`가 거절한 메시지. 앱이 삼켰을 수 있다
        self.status = 0  # 앱이 응답을 시작하기 전이다
        self.headers: list[tuple[str, str]] = []
        self.body = bytearray()
        self.chunks: asyncio.Queue[bytes | None] = asyncio.Queue()  # None이면 더 오지 않는다
        self.started = asyncio.Event()  # 응답이 시작됐거나 앱이 끝났다
        self.gone = asyncio.Event()  # 응답이 끝났거나 클라이언트가 떠났다
        self.complete = False

    async def run(self, app: Any, scope: _Message) -> None:
        try:
            await app(scope, self._receive, self._send)
        except Exception as error:
            self._error = error
        finally:
            self.started.set()
            self.chunks.put_nowait(None)

    def raise_error(self) -> None:
        """앱이 응답의 차례를 어겼거나 예외로 끝났으면 그 예외를 올린다."""
        for error in (self.refused, self._error):
            if error is not None:
                raise error

    async def _receive(self) -> _Message:
        if self._request_body is not None:
            body, self._request_body = self._request_body, None
            return {"type": "http.request", "body": body, "more_body": False}
        await self.gone.wait()
        return {"type": "http.disconnect"}

    async def _send(self, message: Mapping[str, Any]) -> None:
        if self.gone.is_set() and not self.complete:
            return  # uvicorn도 떠난 클라이언트에게 가는 것을 조용히 버린다
        turn = "http.response.body" if self.status else "http.response.start"
        if self.complete or message["type"] != turn:
            # uvicorn과 같다. 받아 주면 실제로는 깨진 응답이 테스트에서 멀쩡해 보인다.
            expected = "응답이 끝난 뒤" if self.complete else f"{turn}의 차례"
            self.refused = RuntimeError(f"{expected}에 {message['type']} 메시지가 왔다")
            raise self.refused
        if not self.status:
            self.status = message["status"]
            self.headers = [
                (name.decode("latin-1").lower(), value.decode("latin-1"))
                for name, value in message.get("headers", ())
            ]
            self.started.set()
            return
        if chunk := message.get("body", b""):
            self.body += chunk
            self.chunks.put_nowait(chunk)
        if not message.get("more_body", False):
            self.complete = True
            self.gone.set()


class _Lifespan:
    """lifespan 호출 하나."""

    def __init__(self) -> None:
        self._requests: asyncio.Queue[str] = asyncio.Queue()
        self._answers: asyncio.Queue[tuple[str, object]] = asyncio.Queue()

    async def run(self, app: Any, scope: _Message) -> None:
        try:
            await app(scope, self._receive, self._send)
        except Exception as error:
            self._answers.put_nowait(("raised", error))
        else:
            self._answers.put_nowait(("returned", "답하지 않고 끝났다"))

    async def step(self, name: str) -> None:
        self._requests.put_nowait(name)
        answer, detail = await self._answers.get()
        if answer != f"lifespan.{name}.complete":
            cause = detail if isinstance(detail, Exception) else None
            raise AssertionError(f"lifespan {name} 실패({answer}): {detail}") from cause

    async def _receive(self) -> _Message:
        return {"type": f"lifespan.{await self._requests.get()}"}

    async def _send(self, message: Mapping[str, Any]) -> None:
        self._answers.put_nowait((message["type"], message.get("message", "")))


@asynccontextmanager
async def _task_group() -> AsyncIterator[asyncio.TaskGroup]:
    """`TaskGroup`이 씌우는 `ExceptionGroup`을 벗긴다. 본문의 단언이 그대로 올라가야 한다."""
    error: BaseException | None = None
    try:
        async with asyncio.TaskGroup() as group:
            yield group
    except BaseExceptionGroup as errors:
        error = errors.exceptions[0]
    if error is not None:
        raise error  # except 안에서 던지면 원래 예외의 원인 사슬이 껍질로 바뀐다


def _parse_frame(block: str) -> SseFrame | None:
    """빈 줄로 나뉜 묶음 하나. `data`가 없으면(주석, `retry`) None."""
    event, frame_id, data = "", None, []
    for line in block.split("\n"):
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "event":
            event = value
        elif name == "id":
            frame_id = value
        elif name == "data":
            data.append(value)
    return SseFrame(event or "message", frame_id, loads("\n".join(data))) if data else None


def _encoded(value: Any) -> bytes:
    if value is None:
        return b""
    return value if isinstance(value, bytes) else dumps(value, ensure_ascii=False).encode()


def _lowered(headers: _Headers | None) -> dict[str, str | None]:
    return {name.lower(): value for name, value in (headers or {}).items()}


def _expect_ok(response: AsgiResponse) -> AsgiResponse:
    if response.status != 200:
        raise AssertionError(f"로그인하지 못했다: {response.status} {response.body!r}")
    return response

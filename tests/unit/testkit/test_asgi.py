"""`testkit/asgi.py`: 소켓 없는 ASGI 클라이언트. 앱은 표준 라이브러리만으로 손으로 쓴다."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, nullcontext, suppress
from typing import Any

import pytest

from kiwoom_agent.core.ids import IdFactory, is_valid_idempotency_key
from kiwoom_agent.testkit.asgi import AsgiClient, SseFrame
from kiwoom_agent.testkit.virtual import virtual
from kiwoom_agent.vtime.clock import VirtualClock

type _Message = dict[str, Any]
type _Receive = Callable[[], Awaitable[_Message]]
type _Send = Callable[[_Message], Awaitable[None]]
type _App = Callable[[_Message, _Receive, _Send], Awaitable[None]]

_ORIGIN = "http://127.0.0.1:8000"


async def _start(send: _Send, status: int, *headers: tuple[bytes, bytes]) -> None:
    await send({"type": "http.response.start", "status": status, "headers": headers})


async def _reply(
    send: _Send, value: object, *headers: tuple[bytes, bytes], status: int = 200
) -> None:
    await _start(send, status, (b"Content-Type", b"application/json"), *headers)
    # 본문을 두 조각으로 나눠 보낸다. 클라이언트가 이어 붙여야 한다.
    body = json.dumps(value, ensure_ascii=False).encode()
    await send({"type": "http.response.body", "body": body[:5], "more_body": True})
    await send({"type": "http.response.body", "body": body[5:]})


async def _echo(scope: _Message, receive: _Receive, send: _Send) -> None:
    """받은 것을 그대로 돌려준다."""
    request = await receive()
    assert (request["type"], request["more_body"]) == ("http.request", False)
    received = {
        "method": scope["method"],
        "path": scope["path"],
        "query": scope["query_string"].decode(),
        "headers": {name.decode(): value.decode() for name, value in scope["headers"]},
        "body": request["body"].decode(),
    }
    await _reply(send, received)


async def _login_app(scope: _Message, receive: _Receive, send: _Send) -> None:
    """비밀번호가 맞으면 쿠키를 주고, 쿠키가 있어야 CSRF 토큰을 준다."""
    cookies = dict(scope["headers"]).get(b"cookie", b"")
    match scope["method"], scope["path"]:
        case "POST", "/api/auth/login":
            given = json.loads((await receive())["body"])
            if given != {"username": "admin", "password": "맞는 비밀번호"}:
                await _reply(send, {"code": "bad_credentials"}, status=401)
                return
            session = (b"Set-Cookie", b"kia_session=s1; HttpOnly; Secure; Path=/")
            theme = (b"set-cookie", b"theme=dark=1; Path=/")
            await _reply(send, {}, session, theme)
        case "GET", "/api/auth/session":
            ok = b"kia_session=s1" in cookies
            await _reply(send, {"csrf_token": "csrf-1"}, status=200 if ok else 401)
        case "POST", "/api/auth/logout":
            await _reply(send, {}, (b"Set-Cookie", b'kia_session=""; Max-Age=0; Path=/'))
        case _:
            await _reply(send, {"cookie": cookies.decode()})


def _stream_of(*chunks: bytes) -> _App:
    """조각을 차례로 보내고 스트림을 끝내는 앱."""

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _start(send, 200, (b"content-type", b"text/event-stream"))
        for chunk in chunks:
            await send({"type": "http.response.body", "body": chunk, "more_body": True})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    return app


# --------------------------------------------------------------------------- 요청


@virtual
async def test_json_round_trip() -> None:
    client = AsgiClient(_echo)
    given = {"종목": "990001", "qty": 3}
    response = await client.post(
        "/api/종목/a%20b?x=1",
        json=given,
        query={"y": "둘", "z": ["3", "4"]},
        headers={"X-Test": "t"},
    )
    assert response.status == 200
    assert response.headers == {"content-type": "application/json"}
    echoed = response.json()
    assert json.loads(echoed.pop("body")) == given
    assert echoed == {
        "method": "POST",
        "path": "/api/종목/a b",
        "query": "x=1&y=%EB%91%98&z=3&z=4",
        "headers": {
            "host": "127.0.0.1:8000",
            "origin": _ORIGIN,
            "content-type": "application/json",
            "content-length": str(len(json.dumps(given, ensure_ascii=False).encode())),
            "x-test": "t",
        },
    }


@virtual
async def test_repeated_response_headers_are_joined() -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _reply(send, None, (b"Vary", b"Origin"), (b"vary", b"Cookie"))

    assert (await AsgiClient(app).get("/")).headers["vary"] == "Origin, Cookie"


@virtual
async def test_a_request_without_a_body() -> None:
    echoed = (await AsgiClient(_echo, origin="https://kia.example").get("/healthz")).json()
    assert echoed["method"] == "GET"
    assert echoed["body"] == ""
    assert echoed["headers"] == {"host": "kia.example", "origin": "https://kia.example"}


@virtual
async def test_what_a_broken_client_would_send() -> None:
    client = AsgiClient(_echo)
    echoed = (await client.post("/api/x", json=b'{"cut', headers={"Origin": None})).json()
    assert echoed["body"] == '{"cut'
    assert "origin" not in echoed["headers"]


@virtual
async def test_the_scope_is_a_real_servers() -> None:
    seen: _Message = {}

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        seen.update(scope)
        await _reply(send, None)

    await AsgiClient(app).get("/api/a")
    assert (seen["type"], seen["http_version"], seen["scheme"]) == ("http", "1.1", "http")
    assert (seen["client"], seen["server"]) == (("127.0.0.1", 50000), ("127.0.0.1", 8000))
    # 2.4 이상이면 starlette가 끊김을 `receive`로 듣지 않는다.
    assert seen["asgi"]["spec_version"] == "2.3"
    assert seen["raw_path"] == b"/api/a"


# --------------------------------------------------------------------------- 세션과 명령


@virtual
async def test_login_keeps_cookies_and_the_csrf_token() -> None:
    client = AsgiClient(_login_app)
    await client.login("admin", "맞는 비밀번호")
    assert client.csrf == "csrf-1"
    assert client.cookies == {"kia_session": "s1", "theme": "dark=1"}
    assert (await client.get("/other")).json() == {"cookie": "kia_session=s1; theme=dark=1"}

    await client.post("/api/auth/logout")
    assert client.cookies == {"theme": "dark=1"}


@virtual
async def test_a_failed_login_is_an_assertion_error() -> None:
    client = AsgiClient(_login_app)
    with pytest.raises(AssertionError, match=r"401.*bad_credentials"):
        await client.login("admin", "틀린 비밀번호")
    assert client.csrf is None


@virtual
async def test_the_transcript_holds_responses_but_never_what_was_sent() -> None:
    client = AsgiClient(_login_app)
    await client.login("admin", "맞는 비밀번호")
    assert client.transcript == [
        ("POST", "/api/auth/login", 200, b"{}"),
        ("GET", "/api/auth/session", 200, b'{"csrf_token": "csrf-1"}'),
    ]


@virtual
async def test_command_headers_and_body(ids: IdFactory) -> None:
    client = AsgiClient(_echo, ids=ids)
    client.csrf = "csrf-1"
    client.cookies["kia_session"] = "s1"
    body = {"reason": "점검", "expect": {"state_version": 3}}
    response = await client.command("/api/trading/pause", body, profile="sim-live")
    echoed = response.json()
    assert (echoed["method"], echoed["path"]) == ("POST", "/api/trading/pause")
    headers = echoed["headers"]
    assert headers["origin"] == _ORIGIN
    assert headers["cookie"] == "kia_session=s1"
    assert headers["x-csrf-token"] == "csrf-1"
    assert headers["idempotency-key"] == "0000000000000001"
    assert json.loads(echoed["body"]) == {
        "reason": "점검",
        "expect": {"profile": "sim-live", "state_version": 3},
    }
    assert body == {"reason": "점검", "expect": {"state_version": 3}}  # 준 것은 고치지 않는다


@virtual
async def test_command_defaults_and_overrides() -> None:
    client = AsgiClient(_echo)
    first, second = [
        (await client.command("/api/trading/resume", profile="sim-live")).json() for _ in range(2)
    ]
    assert json.loads(first["body"]) == {"expect": {"profile": "sim-live"}}
    assert "x-csrf-token" not in first["headers"]  # 로그인하지 않았다
    keys = [sent["headers"]["idempotency-key"] for sent in (first, second)]
    assert all(is_valid_idempotency_key(key) for key in keys)
    assert keys[0] != keys[1]

    wrong_profile = {"expect": {"profile": "mock-live"}}
    echoed = (
        await client.command(
            "/api/x", wrong_profile, profile="sim-live", idempotency_key="key-0001"
        )
    ).json()
    assert echoed["headers"]["idempotency-key"] == "key-0001"
    assert json.loads(echoed["body"]) == wrong_profile


# --------------------------------------------------------------------------- 앱의 실패


@pytest.mark.parametrize("answered", [False, True], ids=["at-once", "after-a-200"])
@virtual
async def test_an_app_error_comes_out_as_it_is(answered: bool) -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        if answered:
            await _reply(send, {})
        raise ValueError("앱의 버그") from KeyError("원인")

    with pytest.raises(ValueError, match="앱의 버그") as raised:
        await AsgiClient(app).get("/")
    assert isinstance(raised.value.__cause__, KeyError)


@virtual
async def test_the_app_hears_a_disconnect_once_it_has_answered() -> None:
    heard: list[str] = []

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _reply(send, None)
        heard.extend([(await receive())["type"] for _ in range(3)])

    await AsgiClient(app).get("/")
    assert heard == ["http.request", "http.disconnect", "http.disconnect"]


@virtual
async def test_a_500_that_is_raised_again_is_still_a_response() -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _reply(send, {"code": "internal"}, status=500)
        raise ValueError("서버의 로그에 남기려고 다시 던진다")

    response = await AsgiClient(app).get("/")
    assert (response.status, response.json()) == (500, {"code": "internal"})


@virtual
async def test_an_unfinished_response_is_an_assertion_error() -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _start(send, 200)

    with pytest.raises(AssertionError, match="GET /half"):
        await AsgiClient(app).get("/half")


def _begin(status: int) -> _Message:
    return {"type": "http.response.start", "status": status}


def _part(body: bytes, *, more: bool = False) -> _Message:
    return {"type": "http.response.body", "body": body, "more_body": more}


@pytest.mark.parametrize(
    ("sent", "accepted"),
    [
        pytest.param([_part(b"{}")], 0, id="no-start"),
        pytest.param([_begin(200), _part(b"[1,", more=True), _begin(500)], 2, id="error-midway"),
        pytest.param([_begin(202), _part(b"{}"), _begin(403)], 2, id="two-answers"),
        pytest.param([_begin(500), _part(b"{}"), _begin(500)], 2, id="two-500s"),
        pytest.param([_begin(200), _part(b"{}"), _part(b"")], 2, id="after-the-end"),
        pytest.param([_begin(200), {"type": "http.response.bdoy"}], 1, id="misspelled"),
    ],
)
@pytest.mark.parametrize("swallowed", [False, True], ids=["raised", "swallowed"])
@virtual
async def test_what_a_real_server_refuses_is_an_error(
    sent: list[_Message], accepted: int, swallowed: bool
) -> None:
    """응답을 시작한 뒤 오류 응답을 또 보내는 버그가 정상 응답으로 보이면 안 된다."""
    reached: list[_Message] = []

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        with suppress(RuntimeError) if swallowed else nullcontext():
            for message in [*sent, _part(b"rest")]:
                await send(message)
                reached.append(message)

    client = AsgiClient(app)
    with pytest.raises(RuntimeError, match=sent[accepted]["type"]):
        await client.get("/")
    assert reached == sent[:accepted]  # 앱에는 그 자리에서 알린다. 뒤의 코드는 돌지 않는다
    assert client.transcript == []


# --------------------------------------------------------------------------- 스트림


@virtual
async def test_sse_frames(clock: VirtualClock) -> None:
    text = (
        "retry: 3000\n\n"
        'event: hello\nid: a1-1\ndata: {"종목": 1}\n\n'
        ": ping\n\n"
        'id: a1-2\ndata: {"rows": [\ndata: 1,\ndata: 2]}\n\n'
        'event:tick\r\ndata:"붙여 쓴 값"\r\n\r\n'
    ).encode()
    # 글자·줄 끝·빈 줄이 어디에서 갈라져도 같은 프레임이 나와야 한다.
    for size in (1, 7, len(text)):
        chunks = [text[at : at + size] for at in range(0, len(text), size)]
        client = AsgiClient(_stream_of(*chunks), hold=clock.hold)
        async with client.stream() as stream:
            assert [await stream.next() for _ in range(3)] == [
                SseFrame("hello", "a1-1", {"종목": 1}),
                SseFrame("message", "a1-2", {"rows": [1, 2]}),
                SseFrame("tick", None, "붙여 쓴 값"),
            ]
        assert client.transcript == [("GET", "/api/stream", 200, text)]


@virtual
async def test_until_skips_other_frames_and_reports_the_end(clock: VirtualClock) -> None:
    app = _stream_of(b"event: hello\ndata: 1\n\ndata: 2\n\nevent: bye\ndata: 3\n\n")
    async with AsgiClient(app, hold=clock.hold).stream() as stream:
        assert await stream.until("message") == SseFrame("message", None, 2)
        for _ in range(2):  # 끝난 스트림은 몇 번을 읽어도 끝이다
            with pytest.raises(EOFError, match=r"\['hello', 'message', 'bye'\]"):
                await stream.until("tick")


@virtual
async def test_leaving_the_stream_tells_the_app(clock: VirtualClock) -> None:
    heard: list[str] = []

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        headers = {name.decode(): value.decode() for name, value in scope["headers"]}
        heard.append(f"{headers['last-event-id']} {scope['query_string'].decode()}")
        await _start(send, 200)
        await send({"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True})
        while heard[-1] != "http.disconnect":
            heard.append((await receive())["type"])
        await send({"type": "http.response.body", "body": b"late", "more_body": True})
        heard.append("정리 끝")

    client = AsgiClient(app, hold=clock.hold)
    async with client.stream(last_event_id="a1-7", query={"topics": "order"}) as stream:
        assert (await stream.next()).data == 1
        assert heard == ["a1-7 topics=order", "http.request"]
        with pytest.raises(TimeoutError, match=r"0\.01초"):  # 앱은 더 보낼 것이 없다
            await stream.next(timeout_s=0.01)
    assert heard[2:] == ["http.disconnect", "정리 끝"]
    assert client.transcript[-1][3] == b"data: 1\n\n"  # 떠난 뒤에 온 것은 받지 않는다


@virtual
async def test_a_stream_that_ends_twice_is_an_error(clock: VirtualClock) -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        with suppress(RuntimeError):  # 작별 인사를 두 번 한다. 예외는 앱이 삼킨다
            for _ in range(2):
                await _stream_of(b"event: bye\ndata: 1\n\n")(scope, receive, send)

    with pytest.raises(RuntimeError, match=r"http\.response\.start"):
        async with AsgiClient(app, hold=clock.hold).stream() as stream:
            assert (await stream.next()).event == "bye"


@virtual
async def test_a_timeout_loses_nothing(clock: VirtualClock) -> None:
    """기한 안에 오지 않았음을 확인한 뒤에도 이어서 읽을 수 있다."""
    ready = asyncio.Event()

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _start(send, 200)
        await send({"type": "http.response.body", "body": b"data: 1\n\ndata:", "more_body": True})
        await ready.wait()
        await send({"type": "http.response.body", "body": b" 2\n\n"})

    async with AsgiClient(app, hold=clock.hold).stream() as stream:
        assert (await stream.next()).data == 1
        for _ in range(2):
            with pytest.raises(TimeoutError, match=r"\['message'\]"):
                await stream.next(timeout_s=0.01)
        ready.set()
        assert (await stream.next()).data == 2


@virtual
async def test_a_refused_stream_is_an_assertion_error() -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _reply(send, {"code": "not_authenticated"}, status=401)

    with pytest.raises(AssertionError, match="401 /api/stream"):
        async with AsgiClient(app).stream():
            pytest.fail("열리지 않아야 한다")


@virtual
async def test_an_app_error_before_the_stream_opens() -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        raise ValueError("앱의 버그")

    with pytest.raises(ValueError, match="앱의 버그"):
        async with AsgiClient(app).stream():
            pytest.fail("열리지 않아야 한다")


@virtual
async def test_an_app_error_ends_the_stream(clock: VirtualClock) -> None:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        await _start(send, 200)
        await send({"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True})
        raise TimeoutError("앱의 기한 초과")

    client = AsgiClient(app, hold=clock.hold)

    async def read(frames: int) -> None:
        async with client.stream() as stream:
            for _ in range(frames):
                assert (await stream.next()).data == 1

    with pytest.raises(TimeoutError, match="앱의 기한 초과"):
        await read(2)
    # 거기까지 읽지 않고 나가도 앱의 실패는 묻히지 않는다.
    with pytest.raises(TimeoutError, match="앱의 기한 초과"):
        await read(1)


# --------------------------------------------------------------------------- lifespan


def _lifespan_app(events: list[str], *, fail_at: str = "") -> _App:
    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        if scope["type"] == "http":
            await _reply(send, scope["state"])
            scope["state"]["step"] = "요청이 바꾼 값"
            return
        for step in ("startup", "shutdown"):
            assert (await receive())["type"] == f"lifespan.{step}"
            events.append(step)
            scope["state"]["step"] = step
            if step == fail_at:
                await send({"type": f"lifespan.{step}.failed", "message": "원장이 없다"})
                return
            await send({"type": f"lifespan.{step}.complete"})

    return app


@virtual
async def test_lifespan_wraps_the_requests() -> None:
    events: list[str] = []
    client = AsgiClient(_lifespan_app(events))
    async with client.lifespan():
        assert events == ["startup"]
        for _ in range(2):  # 요청마다 사본을 받으므로 앞 요청이 바꾼 값은 보이지 않는다
            assert (await client.get("/")).json() == {"step": "startup"}
    assert events == ["startup", "shutdown"]


@pytest.mark.parametrize(
    ("fail_at", "entered"), [("startup", False), ("shutdown", True)], ids=["startup", "shutdown"]
)
@virtual
async def test_a_lifespan_failure_is_reported(fail_at: str, entered: bool) -> None:
    ran = False
    with pytest.raises(AssertionError, match=f"{fail_at}.*원장이 없다"):
        async with AsgiClient(_lifespan_app([], fail_at=fail_at)).lifespan():
            ran = True
    assert ran is entered


@virtual
async def test_a_lifespan_that_raises_or_returns_early() -> None:
    async def raises(scope: _Message, receive: _Receive, send: _Send) -> None:
        raise ValueError("앱의 버그")

    async def returns(scope: _Message, receive: _Receive, send: _Send) -> None:
        return

    with pytest.raises(AssertionError, match="앱의 버그") as raised:
        async with AsgiClient(raises).lifespan():
            pytest.fail("시작하지 못해야 한다")
    assert isinstance(raised.value.__cause__, ValueError)
    with pytest.raises(AssertionError, match="답하지 않고"):
        async with AsgiClient(returns).lifespan():
            pytest.fail("시작하지 못해야 한다")


# --------------------------------------------------------------------------- 테스트의 사정


@virtual
async def test_the_tests_own_failure_comes_out_unwrapped() -> None:
    events: list[str] = []
    client = AsgiClient(_lifespan_app(events))
    with pytest.raises(LookupError, match="테스트의 실패"):
        async with client.lifespan():
            raise LookupError("테스트의 실패")
    assert events == ["startup", "shutdown"]  # 실패해도 앱은 정리한다
    with pytest.raises(LookupError, match="테스트의 실패"):
        async with AsgiClient(_stream_of()).stream():
            raise LookupError("테스트의 실패")


@virtual
async def test_virtual_time_is_held_only_while_the_app_is_used(clock: VirtualClock) -> None:
    held = 0
    seen: list[int] = []

    @asynccontextmanager
    async def hold() -> AsyncIterator[None]:
        nonlocal held
        held += 1
        async with clock.hold():
            yield
        held -= 1

    async def app(scope: _Message, receive: _Receive, send: _Send) -> None:
        seen.append(held)
        if scope["type"] == "lifespan":
            await _lifespan_app([])(scope, receive, send)
        elif scope["path"] == "/":
            await _reply(send, None)
        else:
            await _start(send, 200)
            await send({"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True})
            while (await receive())["type"] != "http.disconnect":
                pass
        seen.append(held)

    client = AsgiClient(app, hold=hold)
    async with client.lifespan():
        assert held == 0
        await client.get("/")
        async with client.stream() as stream:
            assert held == 0  # 그 사이 가상 시간이 흘러 trader가 움직일 수 있다
            await stream.next()
        assert held == 0
    assert seen == [1] * 6  # 끊김을 듣고 정리하는 동안에도 멈춰 있다
    assert held == 0

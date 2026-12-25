"""비밀 가림(ops.md 3.1절). 여기의 비밀은 전부 지어낸 값이다."""

import json
from collections.abc import Callable
from typing import Any

import pytest

from kiwoom_agent.core import settings as core_settings
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.obs.redact import (
    MIN_SECRET_LEN,
    REDACTED,
    Redactor,
    mask_tail,
    redactor_from_settings,
)

SECRET = 'fake/secret+"한글"\\value'  # URL과 JSON에서 모두 다른 꼴이 되는 값


class _Unprintable:
    def __str__(self) -> str:
        raise RuntimeError("str 실패")


class _UnprintableError(Exception):
    def __str__(self) -> str:
        raise RuntimeError("str 실패")


@pytest.mark.parametrize(
    "shown",
    [
        SECRET,
        "fake%2Fsecret%2B%22%ED%95%9C%EA%B8%80%22%5Cvalue",
        json.dumps(SECRET)[1:-1],
        json.dumps(SECRET, ensure_ascii=False)[1:-1],
    ],
    ids=["raw", "url", "json_ascii", "json_unicode"],
)
def test_literal_and_encoded_forms(shown: str) -> None:
    redactor = Redactor([SECRET])
    text = f"앞 {shown} 뒤"
    assert redactor.contains_secret(text)
    assert redactor.redact_text(text) == "앞 *** 뒤"


def test_registered_later_and_longest_first() -> None:
    redactor = Redactor()
    assert redactor.redact_text("abcdef-longer") == "abcdef-longer"
    redactor.register("abcdef", None, "", "abcdef-longer")
    # 짧은 쪽을 먼저 지우면 "***-longer"가 남는다.
    assert redactor.redact_text("abcdef-longer abcdef") == "*** ***"


def test_short_secret_ignored() -> None:
    assert MIN_SECRET_LEN == 6
    redactor = Redactor(["x" * (MIN_SECRET_LEN - 1)])
    assert redactor.redact_text("x" * 20) == "x" * 20
    assert not redactor.contains_secret("x" * 20)
    redactor.register("y" * MIN_SECRET_LEN)
    assert redactor.redact_text("y" * MIN_SECRET_LEN) == REDACTED


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # R1
        ("got Bearer abcdefgh.IJK-_~+/= end", "got Bearer *** end"),
        ("got bearer short", "got bearer short"),
        # R2
        ("https://h/bot123:AbC/getMe?x=1", "https://h/bot***/getMe?x=1"),
        # R3
        ("Authorization: Bearer abcdefghij", "Authorization: ***"),
        ("a\ncookie: s=1; t=2\nb", "a\ncookie: ***\nb"),
        ("Set-Cookie:s=1; Path=/", "Set-Cookie: ***"),
        ("X-CSRF-Token : abc", "X-CSRF-Token: ***"),
        ("a\nx-csrf-token: a b\nc", "a\nx-csrf-token: ***\nc"),
        # 줄 가운데의 헤더: 값에 든 빈칸과 `;` 뒤도 남지 않는다
        ("sent Authorization: Basic dXNlcg== now", "sent Authorization: ***"),
        ("sent cookie=s=1; t=2\nnext", "sent cookie=***\nnext"),
        ("Call(authorization='a b', n=1)", "Call(authorization='***', n=1)"),
        # R4
        ("token=abc&page=2", "token=***&page=2"),
        ("app_key: abc, x", "app_key: ***, x"),
        ('{"secretkey":"a b,c","x":1}', '{"secretkey":"***","x":1}'),
        ("{'password': 'a b', 'x': 1}", "{'password': '***', 'x': 1}"),
        ('{"token":"a\\"b","x":1}', '{"token":"***","x":1}'),
        ("Token(token='abc', n=1)", "Token(token='***', n=1)"),
        ('"token":"cut off here, no end', '"token":"***'),
        (
            '{"b":"{\\"token\\":\\"a\\\\\\"b c\\",\\"x\\":1}"}',
            '{"b":"{\\"token\\":\\"***\\",\\"x\\":1}"}',
        ),
    ],
)
def test_patterns_r1_to_r4(text: str, expected: str) -> None:
    redactor = Redactor()
    assert redactor.redact_text(text) == expected
    assert redactor.redact_text(expected) == expected  # 두 번 가려도 같다


@pytest.mark.parametrize(
    "key",
    [
        "appkey",
        "app_key",
        "appsecret",
        "app_secret",
        "secretkey",
        "secret_key",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "bot_token",
        "password",
        "passwd",
        "authorization",
        "cookie",
        "csrf",
        "csrf_token",
        "csrf-token",
        "session_secret",
    ],
)
def test_every_sensitive_key_in_every_place(key: str) -> None:
    redactor = Redactor()
    for name in (key, key.upper()):
        assert redactor.redact_text(f"{name}=hidden") == f"{name}=***"
        assert redactor.redact_text(f'"{name}": "hidden"') == f'"{name}": "***"'
        assert redactor.redact_json({name: "hidden"}) == {name: "***"}
        assert redactor.redact_headers({name: "hidden"}) == {name: "***"}


@pytest.mark.parametrize(
    "key",
    [
        "idempotency_key",
        "run_key",
        "dedupe_key",
        "client_key",
        "page-key",
        "page_token",
        "tokens",
        "input_tokens",
        "token_type",
        "secretary",
        "my_password_hint",
    ],
)
def test_keys_not_overmatched(key: str) -> None:
    redactor = Redactor()
    assert redactor.redact_text(f"{key}=shown") == f"{key}=shown"
    assert redactor.redact_text(f'"{key}": "shown"') == f'"{key}": "shown"'
    assert redactor.redact_json({key: "shown"}) == {key: "shown"}


def test_added_sensitive_keys_are_literal_names() -> None:
    redactor = Redactor()
    redactor.add_sensitive_keys("acct.pin", "")
    assert redactor.redact_text("ACCT.PIN=1234 acctxpin=5") == "ACCT.PIN=*** acctxpin=5"
    assert redactor.redact_json({"acct.pin": 1234, "token": "t"}) == {
        "acct.pin": "***",
        "token": "***",
    }


def test_redact_json_is_pure() -> None:
    redactor = Redactor(["registered-1"])
    given: dict[str, Any] = {
        "token": {"nested": "x"},
        "secret": None,
        "list": ["registered-1", 1, True, None, {"password": "p", "ok": "run_key=k"}],
        "registered-1": "key",
        "note": "got Bearer abcdefgh",
    }
    before = json.dumps(given)
    result = redactor.redact_json(given)
    assert result == {
        "token": "***",
        "secret": "***",
        "list": ["***", 1, True, None, {"password": "***", "ok": "run_key=k"}],
        "***": "key",
        "note": "got Bearer ***",
    }
    assert json.dumps(given) == before
    assert isinstance(result, dict)
    assert result["list"] is not given["list"]


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (12345678, "***"),
        (-9912345678, "***"),  # 다른 숫자에 붙어 있어도
        (1234567, 1234567),
        (0, 0),
        (True, True),
    ],
)
def test_redact_json_hides_a_secret_written_as_a_number(number: int, expected: object) -> None:
    """계좌번호는 숫자뿐이라 JSON에서 따옴표 없이 올 수 있다."""
    redactor = Redactor(["12345678"])
    result = redactor.redact_json({"acct": number, "rows": [number]})
    assert json.dumps(result) == json.dumps({"acct": expected, "rows": [expected]})


def test_redact_headers_keeps_ordinary_values() -> None:
    redactor = Redactor(["registered-1"])
    assert redactor.redact_headers(
        {"Set-Cookie": "a", "X-CSRF-Token": "b", "X-Trace": "registered-1 t", "Accept": "x"}
    ) == {"Set-Cookie": "***", "X-CSRF-Token": "***", "X-Trace": "*** t", "Accept": "x"}


def test_redact_exception_hides_before_cutting() -> None:
    secret = "registered-secret-value"
    redactor = Redactor([secret])
    # 먼저 자르면 비밀의 앞부분이 등록된 글자와 달라져 그대로 남는다.
    shown = redactor.redact_exception(ValueError("x" * 480 + secret), limit=500)
    assert "registered" not in shown
    assert shown == "ValueError: " + "x" * 480 + "***"
    assert redactor.redact_exception(ValueError("y" * 900)) == "ValueError: " + "y" * 488


@pytest.mark.parametrize(
    "call",
    [
        lambda r: r.redact_text(None),
        lambda r: r.redact_text(b"token=x"),
        lambda r: r.redact_text(_Unprintable()),
        lambda r: r.redact_text("\ud800 token=\ud800"),
        lambda r: r.redact_json({1: 1.5, "x": _Unprintable(), "t": (1, {"a"})}),
        lambda r: r.redact_exception(_UnprintableError()),
        lambda r: r.contains_secret(_Unprintable()),
        lambda r: r.register("\ud800\ud800\ud800\ud800\ud800\ud800", 1234567),
    ],
)
def test_never_raises(call: Callable[[Redactor], object]) -> None:
    redactor = Redactor(["registered-1"])
    call(redactor)
    assert redactor.redact_text("registered-1") == REDACTED  # 그 뒤에도 제대로 돈다


def test_json_too_deep_to_walk_is_dropped() -> None:
    value: Any = "registered-1"
    for _ in range(100_000):
        value = [value]
    try:
        assert Redactor(["registered-1"]).redact_json(value) == REDACTED
    finally:
        while isinstance(value, list):  # 깊은 목록을 한 번에 버리면 해제가 재귀한다
            value = value.pop()


def test_redactor_from_settings_registers_every_secret() -> None:
    settings = TraderSettings.from_mapping(
        {
            "KIWOOM_ENV": "mock",
            "KIWOOM_MOCK_APP_KEY": "fake-app-key-0001",
            "KIWOOM_MOCK_APP_SECRET": "fake-app-secret-0001",
            "ANTHROPIC_API_KEY": "fake-llm-key-0001",
        }
    )
    redactor = redactor_from_settings(settings)
    values = ("fake-app-key-0001", "fake-app-secret-0001", "fake-llm-key-0001")
    assert redactor.redact_text(" ".join(values)) == "*** *** ***"
    assert REDACTED == core_settings.REDACTED


@pytest.mark.parametrize(
    ("value", "keep", "expected"),
    [
        ("1234567890", 4, "****7890"),
        ("1234567890", 2, "****90"),
        ("1234", 4, "****"),
        ("", 4, "****"),
        ("1234567890", 0, "****"),
    ],
)
def test_mask_tail(value: str, keep: int, expected: str) -> None:
    assert mask_tail(value, keep) == expected
    assert mask_tail("5012345678") == "****5678"

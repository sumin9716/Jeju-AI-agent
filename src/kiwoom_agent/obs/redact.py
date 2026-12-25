"""비밀 가림(ops.md 3.1절, 아키텍처 5.5절).

두 겹이다. 아는 비밀은 등록해 두고 글자 그대로 찾아 지운다. 등록되지 않은 비밀(방금 발급돼 아직
등록 전인 토큰, 외부 응답에 섞여 온 값)은 `token=…` 같은 자리를 보고 패턴으로 지운다.

조립 루트가 만든 한 인스턴스를 로깅 핸들러와, 바깥에서 온 글을 저장하는 패키지가 함께 쓴다. 어떤
입력에도 예외를 내지 않는다: 로그를 남기다 매매가 멈춰도, 가리지 못했다고 원문이 나가도 안 된다.
"""

import json
import re
from collections.abc import Iterable, Mapping
from typing import Final
from urllib.parse import quote

from kiwoom_agent.core.model import JsonPlain
from kiwoom_agent.core.settings import REDACTED as _MASK
from kiwoom_agent.core.settings import SettingsBase, secret_values

MIN_SECRET_LEN: Final = 6  # 이보다 짧은 값은 등록하지 않는다(엉뚱한 글자를 지운다)
REDACTED: Final = _MASK

# 기본 민감 키(정규식 조각). `csrf` 뒤의 길이를 묶어, 긴 입력에서도 걸리는 시간이 길이에 비례한다.
_SENSITIVE_KEYS: Final = (
    "app_?key",
    "app_?secret",
    "secret_?key",
    "secret",
    "(?:access_|refresh_|bot_)?token",
    "password",
    "passwd",
    "authorization",
    "cookie",
    "csrf[a-z_-]{0,32}",
    "session_secret",
)

# 규칙이 하나라도 맞으려면 이 가운데 하나는 글에 있어야 한다(소문자). 브로커 응답처럼 길고 비밀이
# 없는 글이 대부분인데, 글자마다 정규식을 대 보면 1KB에 0.3ms씩 이벤트 루프를 붙잡는다.
_HINTS: Final = (
    "bearer",
    "/bot",
    "key",
    "secret",
    "token",
    "passw",
    "authorization",
    "cookie",
    "csrf",
)

# 민감 키 목록과 무관한 규칙(위에서부터 차례로 적용한다).
_FIXED_RULES: Final = (
    (re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE), f"Bearer {_MASK}"),
    # Telegram은 토큰이 URL 경로에 있다.
    (re.compile(r"/bot[^/\s]+/"), f"/bot{_MASK}/"),
    (
        re.compile(
            r"^(authorization|cookie|set-cookie|x-csrf-token)\s*:.*$", re.IGNORECASE | re.MULTILINE
        ),
        rf"\1: {_MASK}",
    ),
    # 줄 첫머리가 아닌 같은 헤더. 값에 빈칸과 `;`가 들어 있어(`Basic …`, `a=1; b=2`) 아래의
    # `키=값` 규칙만으로는 뒷부분이 남는다.
    (
        re.compile(
            r"""(?<![A-Za-z0-9_])((?:authorization|cookie)\s*[:=]\s*)(?![\s\\"'])[^\r\n]+""",
            re.IGNORECASE,
        ),
        rf"\1{_MASK}",
    ),
)

type _Rules = tuple[tuple[re.Pattern[str], str], ...]


class Redactor:
    """비밀 등록부와 가림 규칙.

    모든 메서드는 동기다. 등록은 루프 스레드에서만 하고, 가리는 쪽은 어느 스레드에서나 락 없이
    부른다(등록할 때마다 새 목록을 만들어 통째로 바꾼다).
    """

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        self._literals: tuple[str, ...] = ()
        self._keys: tuple[str, ...] = _SENSITIVE_KEYS
        self._hints: tuple[str, ...] = _HINTS
        self._key, self._rules = _compile(self._keys)
        self.register(*secrets)

    def register(self, *values: str | None) -> None:
        """비밀의 원문을 등록한다. None과 `MIN_SECRET_LEN`보다 짧은 값은 무시한다.

        URL과 JSON 안에서는 글자가 바뀌어 나타나므로 그 꼴도 함께 등록한다.
        """
        found = set(self._literals)
        for value in values:
            text = "" if value is None else _text(value)
            if len(text) >= MIN_SECRET_LEN:
                found.update(_forms(text))
        # 긴 것부터 지운다. 짧은 비밀이 긴 비밀의 일부면 긴 쪽의 나머지가 남기 때문이다.
        self._literals = tuple(sorted(found, key=lambda text: (-len(text), text)))

    def add_sensitive_keys(self, *names: str) -> None:
        """값을 가릴 키 이름을 더한다(대소문자를 가리지 않는다. 정규식이 아니라 글자 그대로다)."""
        added = [_text(name) for name in names if name]
        self._keys = tuple(dict.fromkeys((*self._keys, *map(re.escape, added))))
        self._hints = tuple(dict.fromkeys((*self._hints, *(name.lower() for name in added))))
        self._key, self._rules = _compile(self._keys)

    def redact_text(self, text: str) -> str:
        """등록된 비밀을 지운 뒤, 비밀이 놓이는 자리를 패턴으로 지운다."""
        shown = self._without_literals(_text(text))
        lowered = shown.lower()
        if any(hint in lowered for hint in self._hints):
            for pattern, replacement in self._rules:
                shown = pattern.sub(replacement, shown)
        return shown

    def redact_json(self, value: JsonPlain) -> JsonPlain:
        """민감한 키의 값은 통째로, 나머지 문자열은 `redact_text`로 가린 새 값. 입력은 그대로다.

        등록된 비밀이 든 정수도 통째로 가린다. 계좌번호는 숫자뿐이라 따옴표 없이 올 수 있다.
        """
        try:
            return self._json(value)
        except RecursionError:
            return REDACTED  # 끝까지 훑지 못한 값은 내보내지 않는다

    def redact_headers(self, headers: Mapping[str, str]) -> dict[str, str]:
        return {
            name: REDACTED if self._is_sensitive(name) else self.redact_text(value)
            for name, value in headers.items()
        }

    def redact_exception(self, exc: BaseException, *, limit: int = 500) -> str:
        """`<클래스>: <가린 메시지>`를 `limit`자까지. 자르고 나서 가리면 잘린 비밀을 놓친다."""
        return f"{type(exc).__name__}: {self.redact_text(_text(exc))}"[:limit]

    def contains_secret(self, text: str) -> bool:
        """등록된 비밀이 (어느 꼴로든) 들어 있는가."""
        shown = _text(text)
        return any(literal in shown for literal in self._literals)

    def _json(self, value: object) -> JsonPlain:
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, int):
            return REDACTED if self.contains_secret(_text(value)) else value
        if isinstance(value, Mapping):
            return {
                self._without_literals(_text(key)): (
                    REDACTED if self._is_sensitive(key) else self._json(item)
                )
                for key, item in value.items()
            }
        if isinstance(value, list | tuple):
            return [self._json(item) for item in value]
        return self.redact_text(_text(value))

    def _without_literals(self, text: str) -> str:
        for literal in self._literals:
            text = text.replace(literal, REDACTED)
        return text

    def _is_sensitive(self, name: object) -> bool:
        return self._key.search(_text(name)) is not None


def mask_tail(value: str, keep: int = 4) -> str:
    """뒤의 `keep`자만 보인다(`****1234`). 계좌번호 표시용. 그보다 짧으면 전부 가린다."""
    return f"****{value[-keep:]}" if 0 < keep < len(value) else "****"


def redactor_from_settings(settings: SettingsBase) -> Redactor:
    """설정에 든 비밀을 모두 등록한 가림기."""
    return Redactor(secret_values(settings))


def _forms(secret: str) -> set[str]:
    """비밀이 글 속에 나타나는 꼴: 원문, URL, JSON 문자열(비ASCII를 escape한 것과 그대로 둔 것)."""
    return {
        secret,
        quote(secret, safe="", errors="surrogatepass"),
        json.dumps(secret)[1:-1],
        json.dumps(secret, ensure_ascii=False)[1:-1],
    }


def _compile(keys: Iterable[str]) -> tuple[re.Pattern[str], _Rules]:
    """민감 키 목록 → (키 이름만 보는 정규식, 글에 적용할 규칙 전부)."""
    # 이름 전체가 같아야 한다: `page_token`, `tokens`는 다른 키다. 뒤쪽은 아래 두 식이 `:`나 `=`,
    # 또는 끝을 요구하므로 저절로 갈린다.
    name = rf"(?<![A-Za-z0-9_])(?:{'|'.join(keys)})"
    pair = re.compile(
        rf"(?P<key>{name}(?:\\*[\"'])?\s*[:=]\s*)"
        # 따옴표로 감싼 값. JSON 안에 든 JSON은 따옴표마다 역슬래시가 붙으므로 여는 쪽과 같은 수의
        # 역슬래시가 붙은 따옴표에서 끝난다. 잘린 글이라 닫히지 않았으면 끝까지 가린다.
        r"(?:(?P<quote>\\*[\"'])(?s:.*?)(?P<end>(?<!\\)(?P=quote)|\Z)"
        r"|[^\s,&;}\]]+)",
        re.IGNORECASE,
    )
    rules = (*_FIXED_RULES, (pair, rf"\g<key>\g<quote>{_MASK}\g<end>"))
    return re.compile(rf"{name}\Z", re.IGNORECASE), rules


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    try:
        return str(value)
    except Exception:
        return f"<{type(value).__name__}>"

"""구조화 로그(ops.md 3.2절, 아키텍처 5.5절).

기록 하나가 한 줄이다. 실리는 키는 정해진 16개(`LOG_KEYS`와 `exc_type`, `exc`)뿐이고 그 밖의
`extra`는 버린다. 가림은 두 번 한다: 값마다 한 번, 완성된 줄에 한 번.

쓰는 법: `log.info("주문 접수", extra={"event": "order_submitted", "elapsed_ms": 12})`. 프롬프트,
모델 응답, 브로커 원문, 계좌번호 전체는 메시지에 넣지 않는다.
"""

import contextlib
import json
import logging
import re
import sys
import traceback
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Final, TextIO

from kiwoom_agent.core.enums import LogFormat, ProcessKind
from kiwoom_agent.core.errors import ConfigError
from kiwoom_agent.core.timeutil import to_kst
from kiwoom_agent.obs.redact import Redactor

LOG_KEYS: Final[tuple[str, ...]] = (
    "ts",
    "level",
    "logger",
    "event",
    "msg",
    "profile",
    "process",
    "component",
    "run_id",
    "intent_id",
    "order_id",
    "command_id",
    "api_id",
    "elapsed_ms",
)
CONTEXT_KEYS: Final = ("component", "run_id", "intent_id", "order_id", "command_id", "api_id")
# 요청마다 한 줄을 남기거나, DEBUG에서 요청 본문·프롬프트·SQL 인자를 통째로 찍는 라이브러리.
QUIET_LOGGERS: Final = (
    "httpx",
    "httpcore",
    "httpx2",  # anthropic이 쓰는 HTTP 클라이언트
    "httpcore2",
    "anthropic",
    "websockets",
    "apscheduler",
    "uvicorn.access",
    "aiosqlite",
)

_LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
# 가리지 못했거나 만들지 못한 줄은 내용 없이 사건만 남긴다. 그 순간에 더 부를 것이 없도록 상수다.
_REDACTION_FAILED: Final = '{"event":"log_redaction_failed"}'
_FORMAT_FAILED: Final = '{"event":"log_format_failed"}'

# 콘솔 줄에서 `key=value`로 되풀이하지 않는 키.
_CONSOLE_HEAD: Final = frozenset({"ts", "level", "component", "event", "msg", "profile", "process"})
# 바깥에서 온 글의 줄바꿈과 터미널 제어 문자가 한 줄을 깨거나 다른 줄인 척하지 못하게 한다.
_CONTROL_CHARS: Final = {
    code: repr(chr(code))[1:-1] for code in (*range(0x20), *range(0x7F, 0xA0), 0x2028, 0x2029)
}
_UNNAMED_TASK: Final = re.compile(r"Task-\d+")

_NO_CONTEXT: Final[Mapping[str, str | int]] = MappingProxyType({})
_CONTEXT: ContextVar[Mapping[str, str | int]] = ContextVar(
    "kiwoom_agent_log_context", default=_NO_CONTEXT
)


# --------------------------------------------------------------------------- 설치


def configure_logging(
    *,
    level: str,
    fmt: LogFormat,
    profile: str,
    process: ProcessKind,
    redactor: Redactor,
    stream: TextIO | None = None,
) -> None:
    """루트 로거에 가림 핸들러 하나를 단다. 다시 부르면 갈아 끼운다.

    Raises:
        ConfigError: `level`이 표준 수준 이름이 아니다. 이때 아무것도 바꾸지 않는다.
    """
    if level not in _LEVELS:
        raise ConfigError(problems=[f"LOG_LEVEL: {', '.join(_LEVELS)} 중 하나여야 한다"])
    number = logging.getLevelNamesMapping()[level]
    handler = _Handler(sys.stdout if stream is None else stream)
    handler.setFormatter(
        _Formatter(
            fmt=fmt,
            profile=profile,
            process=process,
            redactor=redactor,
            with_stack=number <= logging.DEBUG,
        )
    )
    root = logging.getLogger()
    for old in tuple(root.handlers):
        # `logging.basicConfig`가 단 기본 핸들러는 같은 기록을 가리지 않고 찍는다. 함께 뗀다.
        if isinstance(old, _Handler) or type(old) is logging.StreamHandler:
            root.removeHandler(old)
            old.close()
    root.addHandler(handler)
    root.setLevel(number)
    for name in QUIET_LOGGERS:
        # 하위 로거의 수준은 루트보다 먼저 보므로, 루트가 더 엄하면 그쪽을 따른다.
        logging.getLogger(name).setLevel(max(number, logging.WARNING))
    logging.captureWarnings(True)


class _Handler(logging.StreamHandler[TextIO]):
    def handleError(self, record: logging.LogRecord) -> None:
        # 기본 구현은 서식 인자를 가리지 않은 채 stderr에 찍는다. 그 줄을 잃는 편이 낫다.
        with contextlib.suppress(Exception):
            sys.stderr.write('{"event":"log_write_failed"}\n')


# --------------------------------------------------------------------------- 문맥


@contextmanager
def log_context(**fields: str | int | None) -> Iterator[None]:
    """이 블록 안의 로그에 문맥 키를 붙이고, 나올 때 되돌린다. None은 그 키를 뺀다는 뜻이다.

    `CONTEXT_KEYS` 밖의 이름은 버린다. 블록 안에서 만든 태스크에도 이어진다.
    """
    token = _CONTEXT.set(_merged(fields))
    try:
        yield
    finally:
        # 비동기 제너레이터 안의 블록은 다른 문맥에서 닫힐 수 있다. 거기에는 되돌릴 것이 없다.
        with contextlib.suppress(ValueError):
            _CONTEXT.reset(token)


def bind_log_context(**fields: str | int | None) -> None:
    """현재 문맥에 계속 붙여 둔다. 태스크의 진입 지점에서 한 번 부른다."""
    _CONTEXT.set(_merged(fields))


def current_log_context() -> Mapping[str, str | int]:
    """지금 붙어 있는 문맥(읽기 전용)."""
    return _CONTEXT.get()


def _merged(fields: Mapping[str, str | int | None]) -> Mapping[str, str | int]:
    known = {key: value for key, value in fields.items() if key in CONTEXT_KEYS}
    merged = {**_CONTEXT.get(), **known}
    return MappingProxyType({key: value for key, value in merged.items() if value is not None})


# --------------------------------------------------------------------------- 한 줄


class _Formatter(logging.Formatter):
    def __init__(
        self,
        *,
        fmt: LogFormat,
        profile: str,
        process: ProcessKind,
        redactor: Redactor,
        with_stack: bool,
    ) -> None:
        super().__init__()
        self._render = _console_line if fmt is LogFormat.CONSOLE else _json_line
        self._profile = profile
        self._process = process
        self._redactor = redactor
        self._with_stack = with_stack

    def format(self, record: logging.LogRecord) -> str:
        """기록 → 한 줄. 어떤 기록에도 예외를 내지 않는다."""
        try:
            fields = {
                key: value if isinstance(value, int | float) else self._redactor.redact_text(value)
                for key, value in self._fields(record).items()
                if value is not None
            }
            line = self._render(record, fields)
            if self._redactor.contains_secret(line):
                return _REDACTION_FAILED
            # 짝 없는 서로게이트가 든 글은 UTF-8 스트림에 쓸 수 없다.
            return line.encode("utf-8", "backslashreplace").decode("utf-8")
        except Exception:
            return _FORMAT_FAILED

    def _fields(self, record: logging.LogRecord) -> dict[str, str | int | float | None]:
        context = current_log_context()
        fields: dict[str, str | int | float | None] = {
            "ts": _utc_ms(record.created),
            "level": record.levelname,
            "logger": record.name,
            "event": _extra(record, "event") or "log",
            "msg": _message(record),
            "profile": self._profile,
            "process": self._process,
        }
        for key in CONTEXT_KEYS:
            value = _extra(record, key)
            fields[key] = context.get(key) if value is None else value
        if fields["component"] is None:
            fields["component"] = _task_component(record)
        fields["elapsed_ms"] = _extra(record, "elapsed_ms")
        error = record.exc_info[1] if record.exc_info else None
        if error is not None:
            fields["exc_type"] = type(error).__name__
            shown = self._redactor.redact_exception(error)
            if self._with_stack:
                shown += "\n" + "".join(traceback.format_exception(error))
            fields["exc"] = shown
        return fields


def _json_line(record: logging.LogRecord, fields: Mapping[str, str | int | float]) -> str:
    return json.dumps(fields, ensure_ascii=False, separators=(",", ":"))


def _console_line(record: logging.LogRecord, fields: Mapping[str, str | int | float]) -> str:
    at = to_kst(datetime.fromtimestamp(record.created, UTC))
    head = [
        f"{at:%H:%M:%S}.{at.microsecond // 1000:03d}",
        str(fields["level"]),
        str(fields.get("component", "-")),
        str(fields["event"]),
        str(fields["msg"]),
    ]
    rest = [f"{key}={value}" for key, value in fields.items() if key not in _CONSOLE_HEAD]
    return " ".join(head + rest).translate(_CONTROL_CHARS)


def _utc_ms(created: float) -> str:
    text = datetime.fromtimestamp(created, UTC).isoformat(timespec="milliseconds")
    return text.replace("+00:00", "Z")


def _extra(record: logging.LogRecord, key: str) -> str | int | float | None:
    value: object = getattr(record, key, None)
    return value if value is None or isinstance(value, str | int | float) else str(value)


def _message(record: logging.LogRecord) -> str:
    try:
        return record.getMessage()
    except Exception as error:
        # 서식과 인자가 어긋났다. 인자에 무엇이 들었는지 모르므로 서식 문자열만 남긴다.
        return f"{record.msg} (로그 서식 오류: {type(error).__name__})"


def _task_component(record: logging.LogRecord) -> str | None:
    """기록을 남긴 태스크 이름 `<component>.<role>`의 첫 마디. 이름을 짓지 않은 태스크면 없다."""
    name = record.taskName
    if not name or _UNNAMED_TASK.fullmatch(name):
        return None
    return name.partition(".")[0]

"""구조화 로그(ops.md 3.2절).

플러그인의 `LogCheck`는 가리기 전의 레코드에서 `CANARY`를 찾으므로, 여기서는 지어낸 다른 값을 쓴다.
"""

import asyncio
import contextvars
import io
import json
import logging
import sys
import warnings
from collections.abc import Iterator
from typing import Any

import pytest

from kiwoom_agent.core.enums import LogFormat, ProcessKind
from kiwoom_agent.core.errors import ConfigError
from kiwoom_agent.obs.logging import (
    CONTEXT_KEYS,
    LOG_KEYS,
    QUIET_LOGGERS,
    bind_log_context,
    configure_logging,
    current_log_context,
    log_context,
)
from kiwoom_agent.obs.redact import Redactor

SECRET = "fake-registered-secret"
CREATED = 1_767_225_599.9876  # 2025-12-31T23:59:59.9876Z = 2026-01-01 08:59:59 KST

log = logging.getLogger("kiwoom_agent.demo")


@pytest.fixture(autouse=True)
def _logging_levels() -> Iterator[None]:
    """핸들러는 플러그인이 되돌린다. 수준까지 되돌려야 다음 테스트가 순서를 타지 않는다."""
    loggers = [logging.getLogger(name) for name in ("", *QUIET_LOGGERS)]
    before = [logger.level for logger in loggers]
    yield
    for logger, level in zip(loggers, before, strict=True):
        logger.setLevel(level)


class _Out:
    """설정된 로거가 쓴 줄들."""

    def __init__(
        self,
        *,
        fmt: LogFormat = LogFormat.JSON,
        level: str = "INFO",
        redactor: Redactor | None = None,
    ) -> None:
        self.stream = io.StringIO()
        configure_logging(
            level=level,
            fmt=fmt,
            profile="mock-live",
            process=ProcessKind.TRADER,
            redactor=redactor or Redactor([SECRET]),
            stream=self.stream,
        )
        self._handler = logging.getLogger().handlers[-1]

    def feed(self, record: logging.LogRecord) -> None:
        """우리 핸들러에만 넣는다. pytest의 핸들러는 서식이 어긋난 레코드에 예외를 낸다."""
        self._handler.handle(record)

    @property
    def text(self) -> str:
        return self.stream.getvalue()

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines()

    @property
    def last(self) -> dict[str, Any]:
        parsed = json.loads(self.lines[-1])
        assert isinstance(parsed, dict)
        return parsed


def _record(msg: object, *args: object, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("demo", logging.INFO, "x.py", 1, msg, args, None)
    record.created = CREATED
    vars(record).update(extra)
    return record


def _warn(message: str) -> None:
    """이 저장소의 테스트는 경고를 오류로 바꾼다. 여기서만 원래대로 보이게 한다."""
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn(message, DeprecationWarning, stacklevel=1)


# --------------------------------------------------------------------------- 한 줄


def test_json_line_keys() -> None:
    out = _Out()
    ids = {"run_id": "run:1", "intent_id": "i1", "order_id": 7, "command_id": "c1", "api_id": "a1"}
    log.info(
        "주문 %s",
        "접수",
        extra={"event": "order_submitted", "component": "orders", "elapsed_ms": 12, **ids}
        | {"symbol": "버려진다", "price": 1},
    )
    line = out.last
    assert tuple(line) == LOG_KEYS  # 순서까지 고정이고 모르는 extra는 없다
    assert line | {"ts": ""} == {
        "ts": "",
        "level": "INFO",
        "logger": "kiwoom_agent.demo",
        "event": "order_submitted",
        "msg": "주문 접수",
        "profile": "mock-live",
        "process": "trader",
        "component": "orders",
        "elapsed_ms": 12,
        **ids,
    }
    assert "주문 접수" in out.text  # 한글을 \\u로 바꾸지 않는다


def test_missing_keys_are_omitted_and_event_defaults() -> None:
    out = _Out()
    log.info("짧은 줄", extra={"order_id": None})
    assert set(out.last) == {"ts", "level", "logger", "event", "msg", "profile", "process"}
    assert out.last["event"] == "log"


def test_timestamp_is_record_time_in_utc_milliseconds() -> None:
    out = _Out()
    out.feed(_record("x"))
    assert out.last["ts"] == "2025-12-31T23:59:59.987Z"


@pytest.mark.parametrize("level", ["INFO", "DEBUG"])
def test_exception_fields_and_stack_only_in_debug(level: str) -> None:
    out = _Out(level=level)
    try:
        raise ValueError(f"password=hunter {SECRET}")
    except ValueError:
        log.exception("실패", extra={"event": "x_failed"})
    line = out.last
    assert line["exc_type"] == "ValueError"
    assert line["exc"].startswith("ValueError: password=*** ***")
    assert ("Traceback" in line["exc"]) is (level == "DEBUG")
    assert "hunter" not in out.text
    assert SECRET not in out.text


def test_long_exception_is_cut_after_redaction() -> None:
    out = _Out()
    try:
        raise ValueError("x" * 480 + SECRET + "y" * 500)
    except ValueError:
        log.exception("실패")
    assert out.last["exc"] == "ValueError: " + "x" * 480 + "***" + "y" * 5


def test_console_line_is_one_line() -> None:
    out = _Out(fmt=LogFormat.CONSOLE)
    with log_context(run_id="run:1"):
        out.feed(
            _record("뉴스\n12:00:00.000 INFO 가짜 \x1b[31m줄", event="news_seen", elapsed_ms=3)
        )
        out.feed(_record("\x00 \x1f \x7f \x9f \u2028 \u2029", component="news"))
    assert out.lines == [
        r"08:59:59.987 INFO - news_seen 뉴스\n12:00:00.000 INFO 가짜 \x1b[31m줄"
        " logger=demo run_id=run:1 elapsed_ms=3",
        r"08:59:59.987 INFO news log \x00 \x1f \x7f \x9f \u2028 \u2029 logger=demo run_id=run:1",
    ]


# --------------------------------------------------------------------------- 문맥


def test_context_propagates_to_child_task() -> None:
    out = _Out()

    async def child() -> None:
        log.info("자식")
        bind_log_context(order_id=9)
        log.info("자식이 묶은 뒤")

    async def main() -> None:
        with log_context(component="agent", run_id="run:1"):
            task = asyncio.create_task(child())
        await task
        log.info("부모")

    asyncio.run(main())
    first, second, parent = (json.loads(line) for line in out.lines)
    assert (first["component"], first["run_id"]) == ("agent", "run:1")
    assert second["order_id"] == 9
    # 블록을 나왔고, 자식이 묶은 것은 자식의 문맥에만 있다.
    assert parent.keys().isdisjoint(CONTEXT_KEYS)


def test_log_context_nests_overrides_and_restores() -> None:
    def fail_inside() -> None:
        with log_context(order_id=2, run_id="r", command_id=None, typo="x"):
            assert current_log_context() == {"component": "stream", "order_id": 2, "run_id": "r"}
            with log_context(order_id=None):
                assert current_log_context() == {"component": "stream", "run_id": "r"}
            raise RuntimeError

    def run() -> None:
        bind_log_context(component="stream", order_id=1)
        with pytest.raises(RuntimeError):
            fail_inside()
        assert current_log_context() == {"component": "stream", "order_id": 1}

    contextvars.Context().run(run)
    assert current_log_context() == {}


def test_log_context_closed_from_another_context_is_harmless() -> None:
    """취소된 비동기 제너레이터는 다른 문맥에서 닫힐 수 있다. 정리하다 예외가 나면 안 된다."""

    def generator() -> Iterator[None]:
        with log_context(run_id="r"):
            yield

    opened = generator()
    contextvars.Context().run(next, opened)
    contextvars.Context().run(opened.close)


def test_extra_beats_context() -> None:
    out = _Out()
    with log_context(order_id=1, run_id="r"):
        log.info("x", extra={"order_id": 2, "run_id": None})
    assert (out.last["order_id"], out.last["run_id"]) == (2, "r")


@pytest.mark.parametrize(
    ("name", "expected"),
    [("scheduler.job:run:1.x", "scheduler"), ("lifecycle", "lifecycle"), (None, None)],
)
def test_component_falls_back_to_task_name(name: str | None, expected: str | None) -> None:
    out = _Out()

    async def body() -> None:
        log.info("x")

    async def main() -> None:
        await asyncio.create_task(body(), name=name)

    asyncio.run(main())
    assert out.last.get("component") == expected  # 자동 이름 `Task-2`는 구성 요소가 아니다


# --------------------------------------------------------------------------- 가림


@pytest.mark.parametrize("fmt", list(LogFormat))
@pytest.mark.parametrize("level", ["INFO", "DEBUG"])
def test_canary_secret_sweep(fmt: LogFormat, level: str) -> None:
    """로그 한 줄에 닿는 모든 길에 비밀을 흘려도 어느 줄에도 나오지 않는다(I13)."""
    canary = 'fake/canary+"값"\\0001'
    out = _Out(fmt=fmt, level=level, redactor=Redactor([canary]))

    class CanaryError(Exception):
        pass

    log.info("형식 %s", canary)
    log.info(canary)
    log.info("json %s", json.dumps({"k": canary}))
    for key in ("event", *CONTEXT_KEYS):
        log.info("extra", extra={key: canary})
    log.info("원문 객체", extra={"component": Exception(canary)})
    with log_context(run_id=canary):
        log.info("문맥")
    try:
        try:
            raise CanaryError(canary)
        except CanaryError as cause:
            raise RuntimeError(f"겉 {canary}") from cause
    except RuntimeError:
        log.exception("예외")
    out.feed(_record("인자가 어긋난 %d ***", canary))
    logging.getLogger(canary).warning("로거 이름")
    _warn(f"경고 {canary}")

    async def named() -> None:
        log.info("태스크 이름")

    async def main() -> None:
        await asyncio.create_task(named(), name=canary)

    asyncio.run(main())
    ours = [line for line in out.lines if "asyncio" not in line]  # DEBUG에서는 asyncio도 말한다
    assert len(ours) == 17
    assert "log_redaction_failed" not in out.text  # 값마다 가린 것으로 충분했다
    for form in (canary, json.dumps(canary)[1:-1], json.dumps(canary, ensure_ascii=False)[1:-1]):
        assert form not in out.text
    assert out.text.count("***") >= len(ours)


@pytest.mark.parametrize("fmt", list(LogFormat))
def test_line_that_still_holds_a_secret_is_replaced(fmt: LogFormat) -> None:
    class Blind(Redactor):
        """값마다 하는 가림이 실패했다."""

        def redact_text(self, text: str) -> str:
            return text

    out = _Out(fmt=fmt, redactor=Blind([SECRET]))
    log.info("새어 나간 %s", SECRET, extra={"event": "leaky"})
    assert out.lines == ['{"event":"log_redaction_failed"}']


@pytest.mark.parametrize("template", ["값 %d", "값 %s %s", "값 없음"])
def test_mismatched_arguments_are_dropped_not_printed(
    template: str, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _Out()
    out.feed(_record(template, "원문 인자"))
    assert out.last["msg"] == f"{template} (로그 서식 오류: TypeError)"
    assert "원문 인자" not in out.text + capsys.readouterr().err


def test_unprintable_message_becomes_a_fixed_line() -> None:
    class Unprintable:
        def __str__(self) -> str:
            raise RuntimeError

    out = _Out()
    out.feed(_record(Unprintable()))
    assert out.lines == ['{"event":"log_format_failed"}']


@pytest.mark.parametrize("fmt", list(LogFormat))
def test_lone_surrogate_does_not_lose_the_line(
    fmt: LogFormat, capsys: pytest.CaptureFixture[str]
) -> None:
    """외부 JSON의 `\\ud800`은 UTF-8로 쓸 수 없는 글자가 된다."""
    raw = io.BytesIO()
    configure_logging(
        level="INFO",
        fmt=fmt,
        profile="p",
        process=ProcessKind.API,
        redactor=Redactor(),
        stream=io.TextIOWrapper(raw, encoding="utf-8", write_through=True),
    )
    log.info("제목 %s 끝", "\ud800")
    assert "제목 \\ud800 끝" in raw.getvalue().decode("utf-8")
    assert capsys.readouterr().err == ""


def test_broken_stream_does_not_print_the_record(capsys: pytest.CaptureFixture[str]) -> None:
    out = _Out()
    out.stream.close()
    log.info("값 %s", SECRET)  # 예외도 나지 않는다
    assert capsys.readouterr().err == '{"event":"log_write_failed"}\n'


# --------------------------------------------------------------------------- 설치


@pytest.mark.parametrize(
    "name",
    [
        "httpx",  # INFO에 Telegram 토큰이 든 URL
        "httpcore.http11",
        "httpx2",
        "httpcore2.http11",
        "anthropic._base_client",  # DEBUG에 프롬프트 전문
        "websockets.client",
        "apscheduler.scheduler",
        "uvicorn.access",
        "aiosqlite",
    ],
)
def test_quiet_loggers(name: str) -> None:
    out = _Out(level="DEBUG")
    logging.getLogger(name).debug("시끄러운 줄")
    logging.getLogger(name).info("시끄러운 줄")
    logging.getLogger(name).warning("경고")
    assert [json.loads(line)["msg"] for line in out.lines] == ["경고"]


@pytest.mark.parametrize("level", ["ERROR", "CRITICAL"])
def test_stricter_root_level_also_binds_quiet_loggers(level: str) -> None:
    out = _Out(level=level)
    logging.getLogger("httpx").warning("루트가 버리기로 한 수준")
    log.warning("같은 수준")
    assert out.text == ""


def test_configure_idempotent() -> None:
    first = _Out()
    count = len(logging.getLogger().handlers)
    second = _Out(level="WARNING")
    assert len(logging.getLogger().handlers) == count  # 하나를 떼고 하나를 달았다
    log.info("버려진다")
    log.warning("한 번만")
    assert first.text == ""
    assert [json.loads(line)["msg"] for line in second.lines] == ["한 번만"]


def test_foreign_plain_handler_is_removed_but_test_handlers_stay(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    """`basicConfig`의 핸들러는 가리지 않고 찍는다. 그대로 두면 같은 기록이 한 번 더 나간다."""
    logging.getLogger().addHandler(logging.StreamHandler(sys.stderr))
    out = _Out()
    log.info("값 %s", SECRET)
    assert capsys.readouterr().err == ""
    assert out.last["msg"] == "값 ***"
    assert [record.getMessage() for record in caplog.records] == [f"값 {SECRET}"]


def test_default_stream_is_the_current_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(
        level="INFO",
        fmt=LogFormat.JSON,
        profile="mock-live",
        process=ProcessKind.API,
        redactor=Redactor(),
    )
    log.info("표준 출력")
    line = json.loads(capsys.readouterr().out)
    assert (line["msg"], line["process"]) == ("표준 출력", "api")


@pytest.mark.parametrize("level", ["VERBOSE", "", "info", "NOTSET", "10"])
def test_unknown_level_is_config_error_and_changes_nothing(level: str) -> None:
    out = _Out()
    with pytest.raises(ConfigError, match="LOG_LEVEL") as caught:
        _Out(level=level)
    assert caught.value.exit_code == 78
    log.info("여전히 첫 설정")
    assert out.last["msg"] == "여전히 첫 설정"


def test_warnings_go_through_the_same_handler() -> None:
    out = _Out()
    _warn(f"낡은 호출 {SECRET}")
    line = out.last
    assert line["logger"] == "py.warnings"
    assert "낡은 호출 ***" in line["msg"]

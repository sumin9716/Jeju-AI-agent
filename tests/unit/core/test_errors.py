"""오류 계층(5.4절).

가장 중요한 성질: 브로커 오류는 "요청이 서버에 닿지 않았음이 증명됐는가"를 반드시 말한다.
주문 재전송은 미접수가 증명된 경우에만 허용되므로, 클래스마다 그 값이 무엇인지와
`classify_order_failure`의 판정을 여기서 고정한다.
"""

import inspect
from datetime import UTC, datetime

import pytest

from kiwoom_agent.core import errors
from kiwoom_agent.core.about import EXIT_CONFIG
from kiwoom_agent.core.enums import CallLane, CommandErrorCode, Delivery, OrderFailureKind
from kiwoom_agent.core.errors import (
    AgentError,
    BrokerActionMismatch,
    BrokerAmbiguous,
    BrokerAuthExpired,
    BrokerAuthFatal,
    BrokerError,
    BrokerMaintenance,
    BrokerNotSent,
    BrokerRateLimited,
    BrokerRejected,
    BrokerUnavailable,
    CommandRejected,
    ConfigError,
    ContractError,
    IllegalTransition,
    StorageError,
    WireContractError,
)
from kiwoom_agent.core.models_ops import BrokerCallLog

API = "test.api"


def _all_error_classes() -> list[type[AgentError]]:
    return [
        cls
        for _, cls in inspect.getmembers(errors, inspect.isclass)
        if issubclass(cls, Exception) and cls.__module__ == errors.__name__
    ]


def test_there_is_one_hierarchy() -> None:
    classes = _all_error_classes()
    assert AgentError in classes
    assert len(classes) >= 25
    for cls in classes:
        assert issubclass(cls, AgentError), cls.__name__


def test_error_codes_are_unique_snake_case() -> None:
    codes = [cls.code for cls in _all_error_classes()]
    assert len(codes) == len(set(codes))
    for code in codes:
        assert code == code.lower()
        assert code.replace("_", "").isalnum()


def test_error_codes_are_frozen() -> None:
    assert {cls.__name__: cls.code for cls in _all_error_classes()} == {
        "AgentError": "agent_error",
        "ConfigError": "config_error",
        "ContractError": "contract_error",
        "IllegalTransition": "illegal_transition",
        "NotFound": "not_found",
        "NotSupported": "not_supported",
        "BrokerError": "broker_error",
        "BrokerNotSent": "broker_not_sent",
        "BrokerAmbiguous": "broker_ambiguous",
        "BrokerActionMismatch": "broker_action_mismatch",
        "BrokerRejected": "broker_rejected",
        "BrokerRateLimited": "broker_rate_limited",
        "BrokerAuthExpired": "broker_auth_expired",
        "BrokerAuthFatal": "broker_auth_fatal",
        "BrokerMaintenance": "broker_maintenance",
        "WireContractError": "wire_contract_error",
        "BrokerUnavailable": "broker_unavailable",
        "WsClosed": "ws_closed",
        "StorageError": "storage_error",
        "DuplicateKeyError": "duplicate_key",
        "StaleStateError": "stale_state",
        "WriteNotAllowedError": "write_not_allowed",
        "LedgerUnavailableError": "ledger_unavailable",
        "SchemaMismatchError": "schema_mismatch",
        "CommandRejected": "command_rejected",
        "MarketDataStale": "market_data_stale",
        "AccountStale": "account_stale",
        "CalendarMissing": "calendar_missing",
    }


def test_every_error_has_a_safe_korean_message() -> None:
    plain = AgentError()
    assert plain.safe_message_ko == AgentError.default_message_ko
    assert str(plain) == f"agent_error: {AgentError.default_message_ko}"
    custom = StorageError("원장 파일을 열 수 없습니다.")
    assert custom.safe_message_ko == "원장 파일을 열 수 없습니다."
    assert str(custom).startswith("storage_error: ")
    for cls in _all_error_classes():
        assert cls.default_message_ko


def test_storage_errors_share_a_base() -> None:
    for cls in (
        errors.DuplicateKeyError,
        errors.StaleStateError,
        errors.WriteNotAllowedError,
        errors.LedgerUnavailableError,
        errors.SchemaMismatchError,
    ):
        assert issubclass(cls, StorageError)
        assert not issubclass(cls, BrokerError)


# --------------------------------------------------------------------------- 브로커 오류


def _broker_errors() -> dict[str, BrokerError]:
    return {
        "not_sent": BrokerNotSent(api_id=API, cause_kind="connect_error"),
        "unavailable": BrokerUnavailable(api_id=API, lane=CallLane.ORDER, retry_after_s=30.0),
        "ambiguous": BrokerAmbiguous(api_id=API, http_status=502),
        "ambiguous_responded": BrokerAmbiguous(api_id=API, delivery=Delivery.RESPONDED),
        "action_mismatch": BrokerActionMismatch(api_id=API, http_status=200),
        "rejected": BrokerRejected("E100", "잔고 부족", api_id=API, http_status=200),
        "rate_limited": BrokerRateLimited(api_id=API, limit_n=5, retry_after_s=1.0),
        "auth_expired": BrokerAuthExpired(api_id=API, http_status=401),
        "auth_fatal": BrokerAuthFatal(api_id=API),
        "maintenance": BrokerMaintenance(api_id=API, http_status=503),
        "wire": WireContractError(api_id=API, missing_keys=["price"]),
    }


def test_only_proven_non_delivery_permits_a_resend() -> None:
    """`never_reached_server`가 참인 것은 NOT_SENT가 증명된 두 클래스뿐이다."""
    reached = {name: error.never_reached_server for name, error in _broker_errors().items()}
    assert reached == {
        "not_sent": True,
        "unavailable": True,
        "ambiguous": False,
        "ambiguous_responded": False,
        "action_mismatch": False,
        "rejected": False,
        "rate_limited": False,
        "auth_expired": False,
        "auth_fatal": False,
        "maintenance": False,
        "wire": False,
    }


def test_delivery_of_each_broker_error() -> None:
    deliveries = {name: error.delivery for name, error in _broker_errors().items()}
    assert deliveries == {
        "not_sent": Delivery.NOT_SENT,
        "unavailable": Delivery.NOT_SENT,
        "ambiguous": Delivery.AMBIGUOUS,
        "ambiguous_responded": Delivery.RESPONDED,
        "action_mismatch": Delivery.RESPONDED,
        "rejected": Delivery.RESPONDED,
        "rate_limited": Delivery.RESPONDED,
        "auth_expired": Delivery.RESPONDED,
        "auth_fatal": Delivery.RESPONDED,
        "maintenance": Delivery.RESPONDED,
        "wire": Delivery.RESPONDED,
    }


def test_order_failure_classification_of_each_broker_error() -> None:
    """7.1절 8단계의 표. 재전송이 가능한 것은 NOT_SENT와 REAUTH 둘뿐이다."""
    kinds = {name: errors.classify_order_failure(e) for name, e in _broker_errors().items()}
    assert kinds == {
        "not_sent": OrderFailureKind.NOT_SENT,
        "unavailable": OrderFailureKind.NOT_SENT,
        "ambiguous": OrderFailureKind.UNKNOWN,
        "ambiguous_responded": OrderFailureKind.UNKNOWN,
        "action_mismatch": OrderFailureKind.UNKNOWN,
        "rejected": OrderFailureKind.REJECTED,
        "rate_limited": OrderFailureKind.UNKNOWN,
        "auth_expired": OrderFailureKind.UNKNOWN,
        "auth_fatal": OrderFailureKind.UNKNOWN,
        "maintenance": OrderFailureKind.UNKNOWN,
        "wire": OrderFailureKind.UNKNOWN,
    }


def test_token_expiry_permits_a_resend_only_with_proof_of_non_acceptance() -> None:
    by_status = BrokerAuthExpired(api_id=API, http_status=401)
    assert by_status.not_accepted_proven is False
    assert errors.classify_order_failure(by_status) is OrderFailureKind.UNKNOWN
    by_body = BrokerAuthExpired(api_id=API, broker_code="T1", not_accepted_proven=True)
    assert by_body.never_reached_server is False
    assert errors.classify_order_failure(by_body) is OrderFailureKind.REAUTH
    # 본문 코드가 있어도 어댑터가 증명을 표시하지 않았으면 다시 보내지 않는다.
    unproven = BrokerAuthExpired(api_id=API, broker_code="T1")
    assert errors.classify_order_failure(unproven) is OrderFailureKind.UNKNOWN


def test_order_failure_classification_fails_closed() -> None:
    """모르는 브로커 오류와 닿았을지 모르는 오류는 전부 UNKNOWN이다(다시 보내지 않는다)."""

    class FutureBrokerError(BrokerError):
        code = "future_broker_error"

    for delivery in (Delivery.AMBIGUOUS, Delivery.RESPONDED):
        for error in (
            BrokerError(delivery=delivery, api_id=API),
            FutureBrokerError(delivery=delivery, api_id=API),
        ):
            assert errors.classify_order_failure(error) is OrderFailureKind.UNKNOWN
    assert (
        errors.classify_order_failure(BrokerError(delivery=Delivery.NOT_SENT))
        is OrderFailureKind.NOT_SENT
    )
    assert (
        errors.classify_order_failure(BrokerAuthFatal(delivery=Delivery.NOT_SENT))
        is OrderFailureKind.NOT_SENT
    )
    # 업무 거부는 응답을 받은 것이지만 주문이 없다는 것이 분명하다.
    rejected = BrokerRejected("E100", "잔고 부족", api_id=API)
    assert rejected.never_reached_server is False
    assert errors.classify_order_failure(rejected) is OrderFailureKind.REJECTED


def test_every_broker_error_class_is_covered_by_the_classification_table() -> None:
    covered = {type(error) for error in _broker_errors().values()}
    declared = {cls for cls in _all_error_classes() if issubclass(cls, BrokerError)}
    assert declared - covered == {BrokerError}


@pytest.mark.parametrize("delivery", list(Delivery))
def test_never_reached_server_follows_delivery_alone(delivery: Delivery) -> None:
    error = BrokerError(delivery=delivery, api_id=API)
    assert error.never_reached_server is (delivery is Delivery.NOT_SENT)


def test_base_broker_error_requires_a_delivery() -> None:
    with pytest.raises(TypeError):
        BrokerError("전송 사실 없이 만들 수 없다")


def test_ambiguous_cannot_claim_non_delivery() -> None:
    with pytest.raises(ValueError, match="NOT_SENT"):
        BrokerAmbiguous(api_id=API, delivery=Delivery.NOT_SENT)
    hinted = BrokerAmbiguous(api_id=API, hint_order_no="0001234")
    assert hinted.hint_order_no == "0001234"
    assert hinted.never_reached_server is False


def test_action_mismatch_is_an_ambiguous_result_that_was_fully_answered() -> None:
    """방향 트립와이어(I-9): 응답을 다 받았지만 주문이 무엇이 됐는지 모른다. 다시 보내지 않는다."""
    error = BrokerActionMismatch(api_id=API, http_status=200, hint_order_no="0001234")
    assert isinstance(error, BrokerAmbiguous)
    assert error.delivery is Delivery.RESPONDED
    assert error.never_reached_server is False
    assert error.hint_order_no == "0001234"
    assert error.http_status == 200
    assert error.code == "broker_action_mismatch"
    assert error.safe_message_ko == BrokerActionMismatch.default_message_ko
    assert errors.classify_order_failure(error) is OrderFailureKind.UNKNOWN
    # 전송 사실은 고정이다(호출자가 고를 수 없다).
    with pytest.raises(TypeError):
        BrokerActionMismatch(api_id=API, delivery=Delivery.AMBIGUOUS)  # type: ignore[call-arg]
    assert BrokerActionMismatch().hint_order_no is None


def test_auth_fatal_may_be_raised_before_sending() -> None:
    local = BrokerAuthFatal(delivery=Delivery.NOT_SENT)
    assert local.never_reached_server is True


def test_every_broker_error_is_catchable_as_broker_error() -> None:
    for error in _broker_errors().values():
        assert isinstance(error, BrokerError)
        assert error.api_id == API
        assert error.call_log is None


def test_rate_limit_error_carries_api_id_and_advertised_limit() -> None:
    known = BrokerRateLimited(
        api_id=API, limit_n=5, retry_after_s=0.2, http_status=429, broker_code="1700"
    )
    assert (known.api_id, known.limit_n, known.retry_after_s) == (API, 5, 0.2)
    assert (known.http_status, known.broker_code) == (429, "1700")
    unknown = BrokerRateLimited(api_id=API)
    assert unknown.limit_n is None
    assert unknown.retry_after_s is None
    with pytest.raises(TypeError):
        BrokerRateLimited()


def test_rejection_keeps_code_and_text_but_hides_text_from_the_message() -> None:
    error = BrokerRejected("E100", "주문가능금액 부족", api_id=API, symbol_level=True)
    assert error.reject_code == "E100"
    assert error.broker_code == "E100"
    assert error.text == "주문가능금액 부족"
    assert error.symbol_level is True
    assert "E100" in error.safe_message_ko
    assert "주문가능금액" not in error.safe_message_ko


def test_other_broker_error_details() -> None:
    assert BrokerNotSent(cause_kind="pool_timeout").cause_kind == "pool_timeout"
    closed = BrokerNotSent(cause_kind=errors.NOT_SENT_GATE_CLOSED)
    assert closed.cause_kind == "gate_closed"
    assert closed.never_reached_server is True
    assert BrokerMaintenance().retry_after_s == 120.0
    wire = WireContractError(missing_keys=["a"], unexpected_keys=["b", "c"])
    assert wire.missing_keys == ("a",)
    assert wire.unexpected_keys == ("b", "c")
    unavailable = BrokerUnavailable(lane=CallLane.ORDER, retry_after_s=30.0)
    assert unavailable.lane is CallLane.ORDER
    assert unavailable.retry_after_s == 30.0


def test_order_call_log_travels_with_the_error() -> None:
    """주문·취소 실패의 호출 기록은 예외에 붙어 결과 트랜잭션까지 간다."""
    log = BrokerCallLog(
        at=datetime(2026, 12, 23, 0, 30, tzinfo=UTC),
        api_id=API,
        lane=CallLane.ORDER,
        order_id=11,
        delivery=Delivery.AMBIGUOUS,
        elapsed_ms=8000,
    )
    error = BrokerAmbiguous(api_id=API)
    error.call_log = log
    assert error.call_log is log
    # 인스턴스에만 붙는다(다른 오류로 새지 않는다).
    assert BrokerAmbiguous(api_id=API).call_log is None
    assert BrokerError.call_log is None


# --------------------------------------------------------------------------- 그 밖


def test_config_error_lists_names_and_exits_with_78() -> None:
    error = ConfigError(
        problems=["RISK_MAX_POSITIONS: 20 이하여야 한다", "KIWOOM_FOO: 모르는 이름"]
    )
    assert error.problems == ("RISK_MAX_POSITIONS: 20 이하여야 한다", "KIWOOM_FOO: 모르는 이름")
    assert ConfigError.exit_code == EXIT_CONFIG == 78
    assert "RISK_MAX_POSITIONS" in error.safe_message_ko
    assert "KIWOOM_FOO" in str(error)
    plain = ConfigError()
    assert plain.problems == ()
    assert plain.safe_message_ko == ConfigError.default_message_ko
    explicit = ConfigError("직접 쓴 메시지", problems=["A: b"])
    assert explicit.safe_message_ko == "직접 쓴 메시지"


def test_illegal_transition_fields() -> None:
    error = IllegalTransition("Order", "FILLED", "fill")
    assert isinstance(error, ContractError)
    assert (error.machine, error.state, error.trigger) == ("Order", "FILLED", "fill")
    assert "FILLED" in error.safe_message_ko
    fresh = IllegalTransition("Order", None, "ack")
    assert fresh.state is None
    assert "(없음)" in fresh.safe_message_ko


def test_not_found_and_calendar_missing() -> None:
    missing = errors.NotFound("order", 17)
    assert (missing.kind, missing.key) == ("order", "17")
    assert "17" in missing.safe_message_ko
    calendar = errors.CalendarMissing("2027-01-04")
    assert calendar.date_text == "2027-01-04"
    assert "2027-01-04" in calendar.safe_message_ko


def test_command_rejected_carries_the_catalogue_code() -> None:
    error = CommandRejected(
        CommandErrorCode.STATE_FORBIDDEN, "KILLED에서는 할 수 없습니다.", detail={"state": "KILLED"}
    )
    assert error.error_code is CommandErrorCode.STATE_FORBIDDEN
    assert error.detail == {"state": "KILLED"}
    assert error.code == "command_rejected"
    assert CommandRejected(CommandErrorCode.TIMEOUT).safe_message_ko


def test_storage_error_details() -> None:
    duplicate = errors.DuplicateKeyError(constraint=errors.CONSTRAINT_LIVE_ORDER_PER_SYMBOL)
    assert duplicate.constraint == "ux_orders_one_live_per_symbol"
    assert errors.CONSTRAINT_ORDER_CLIENT_KEY == "ux_orders_client_key"
    assert errors.CONSTRAINT_ORDER_BROKER_NO == "ux_orders_broker_no"
    stale = errors.StaleStateError(current={"version": 4})
    assert stale.current == {"version": 4}
    mismatch = errors.SchemaMismatchError(expected=2, found=None)
    assert (mismatch.expected, mismatch.found) == (2, None)


def test_remaining_error_details() -> None:
    closed = errors.WsClosed(1006, "abnormal", clean=False)
    assert (closed.close_code, closed.reason, closed.clean) == (1006, "abnormal", False)
    stale_quote = errors.MarketDataStale("005930", age_s=42.0)
    assert (stale_quote.symbol, stale_quote.age_s) == ("005930", 42.0)
    assert errors.AccountStale(age_s=120.0).age_s == 120.0
    assert issubclass(errors.NotSupported, AgentError)

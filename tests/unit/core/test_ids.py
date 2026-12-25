"""식별자 규칙(5.3절). 결정적 id가 곧 멱등 키이므로 형식이 한 글자라도 바뀌면 안 된다."""

from datetime import UTC, date, datetime

import pytest

from kiwoom_agent.core import ids
from kiwoom_agent.core.enums import (
    ApprovalVerdict,
    DecisionItemKind,
    KiwoomEnv,
    RunKind,
    StopTrigger,
    TradingMode,
)

D0 = date(2026, 12, 23)
# 2026-12-23 09:10:05 KST
T0 = datetime(2026, 12, 23, 0, 10, 5, tzinfo=UTC)


class SeqIds:
    """순번으로 값을 내는 테스트용 팩토리(무작위 없음)."""

    def __init__(self) -> None:
        self.n = 0

    def token_hex(self, nbytes: int) -> str:
        self.n += 1
        return f"{self.n:0{2 * nbytes}x}"

    def uuid(self) -> str:
        self.n += 1
        return f"{self.n:032x}"


# --------------------------------------------------------------------------- 무작위 값


def test_system_factory_shapes() -> None:
    factory = ids.SystemIdFactory()
    token = factory.token_hex(4)
    assert len(token) == 8
    assert set(token) <= set("0123456789abcdef")
    uid = factory.uuid()
    assert len(uid) == 32
    assert "-" not in uid
    assert set(uid) <= set("0123456789abcdef")
    assert factory.uuid() != uid


def test_random_ids_come_only_from_the_factory() -> None:
    factory = SeqIds()
    assert ids.new_ledger_id(factory) == "0" * 31 + "1"
    assert len(ids.new_ledger_id(factory)) == ids.LEDGER_ID_LEN == 32
    assert ids.new_stream_epoch(factory) == "00000003"
    assert len(ids.new_instance_id(factory)) == 12
    assert ids.new_approval_nonce(factory) == "00000005"
    assert ids.ledger_id8("abcdef0123456789" * 2) == "abcdef01"


# --------------------------------------------------------------------------- 프로필·실행


@pytest.mark.parametrize(
    ("env", "mode", "expected"),
    [
        (KiwoomEnv.SIM, TradingMode.LIVE, "sim-live"),
        (KiwoomEnv.MOCK, TradingMode.PAPER, "mock-paper"),
        (KiwoomEnv.PROD, TradingMode.LIVE, "prod-live"),
    ],
)
def test_profile_name(env: KiwoomEnv, mode: TradingMode, expected: str) -> None:
    assert ids.profile_name(env, mode) == expected


def test_run_ids_are_deterministic_and_parse_back() -> None:
    slot = ids.cycle_slot(T0)
    assert slot == "0910"
    run = ids.run_id(D0, RunKind.CYCLE, slot)
    assert run == "run:2026-12-23:cycle:0910"
    assert ids.run_id(D0, RunKind.CYCLE, slot) == run
    assert ids.parse_run_id(run) == (D0, RunKind.CYCLE, "0910")
    manual = ids.run_id(D0, RunKind.MANUAL, ids.manual_slot(42))
    assert manual == "run:2026-12-23:manual:c42"
    assert ids.parse_run_id(manual).kind is RunKind.MANUAL


@pytest.mark.parametrize("slot", ["", "09:10", "a b", "x" * 33, "슬롯"])
def test_run_id_rejects_bad_slots(slot: str) -> None:
    with pytest.raises(ValueError, match="슬롯"):
        ids.run_id(D0, RunKind.CYCLE, slot)
    with pytest.raises(ValueError, match="슬롯"):
        ids.job_run_key("pre_market", D0, slot)


@pytest.mark.parametrize("bad", ["", "run:2026-12-23:cycle", "job:2026-12-23:cycle:0910", "x"])
def test_parse_run_id_rejects_other_shapes(bad: str) -> None:
    with pytest.raises(ValueError, match="run_id"):
        ids.parse_run_id(bad)


def test_manual_slot_needs_a_positive_command_id() -> None:
    assert ids.manual_slot(1) == "c1"
    with pytest.raises(ValueError, match="양수"):
        ids.manual_slot(0)


def test_snapshot_and_decision_ids_derive_from_the_run() -> None:
    run = ids.run_id(D0, RunKind.CYCLE, "0910")
    assert ids.snapshot_id(run) == "snap:run:2026-12-23:cycle:0910"
    decision = ids.decision_id(run)
    assert decision == "dec:run:2026-12-23:cycle:0910"
    assert ids.decision_item_id(decision, DecisionItemKind.ENTRY, "C03") == f"{decision}:E:C03"
    assert ids.decision_item_id(decision, DecisionItemKind.HOLDING, "H01") == f"{decision}:H:H01"
    assert ids.tighten_source_key(f"{decision}:H:H01") == f"{decision}:H:H01:tighten"


def test_snapshot_token_uses_kst_wall_time() -> None:
    assert ids.snapshot_token(T0, "a1b2") == "S-091005-a1b2"
    for bad in ("a1b", "a1b2c", "A1B2", "zzzz"):
        with pytest.raises(ValueError, match="hex4"):
            ids.snapshot_token(T0, bad)


# --------------------------------------------------------------------------- 의도·주문


def test_intent_ids_per_source() -> None:
    run = ids.run_id(D0, RunKind.CYCLE, "0910")
    assert ids.agent_intent_id(run, DecisionItemKind.ENTRY, "C03") == f"int:{run}:E:C03"
    assert ids.agent_intent_id(run, DecisionItemKind.HOLDING, "H02") == f"int:{run}:H:H02"
    position = ids.position_id("005930", D0, 1)
    assert position == "pos:005930:2026-12-23:1"
    assert (
        ids.stop_intent_id(position, StopTrigger.STOP_LOSS, 2)
        == "int:stop:pos:005930:2026-12-23:1:stop_loss:2"
    )
    # 재무장(plan_version 증가)하면 다른 의도가 된다.
    assert ids.stop_intent_id(position, StopTrigger.STOP_LOSS, 3) != ids.stop_intent_id(
        position, StopTrigger.STOP_LOSS, 2
    )
    assert ids.manual_intent_id(7) == "int:man:7"
    assert ids.flatten_intent_id(7, "005930") == "int:man:7:005930"
    assert ids.eod_intent_id(D0, "005930", 1) == "int:eod:2026-12-23:005930:1"
    assert ids.recovery_intent_id(D0, "0012345") == "int:rec:2026-12-23:0012345"
    assert ids.approval_id("int:man:7") == "ap:int:man:7"
    assert ids.approval_notification_key("ap:int:man:7") == "ntf:ap:int:man:7:request"


def test_same_inputs_always_give_the_same_id() -> None:
    run = ids.run_id(D0, RunKind.CYCLE, "0910")
    first = ids.agent_intent_id(run, DecisionItemKind.ENTRY, "C01")
    second = ids.agent_intent_id(run, DecisionItemKind.ENTRY, "C01")
    assert first == second
    assert first != ids.agent_intent_id(run, DecisionItemKind.ENTRY, "C02")


def test_client_key_round_trip() -> None:
    intent = "int:run:2026-12-23:cycle:0910:E:C03"
    key = ids.client_key(intent, 2)
    assert key == f"{intent}:2"
    assert ids.parse_client_key(key) == (intent, 2)
    with pytest.raises(ValueError, match="seq"):
        ids.client_key(intent, 0)
    for bad in ("", "nokey", ":1", "int:x:", "int:x:one"):
        with pytest.raises(ValueError, match="client_key"):
            ids.parse_client_key(bad)


@pytest.mark.parametrize("symbol", ["5930", "00593", "0059300", "00593a", "A05930 ", ""])
def test_symbol_bearing_ids_validate_the_symbol(symbol: str) -> None:
    with pytest.raises(ValueError, match="종목"):
        ids.position_id(symbol, D0, 1)
    with pytest.raises(ValueError, match="종목"):
        ids.eod_intent_id(D0, symbol, 1)
    with pytest.raises(ValueError, match="종목"):
        ids.flatten_intent_id(1, symbol)


def test_alphanumeric_symbols_are_valid() -> None:
    assert ids.position_id("0001A0", D0, 1) == "pos:0001A0:2026-12-23:1"


def test_position_id_counter() -> None:
    with pytest.raises(ValueError, match="1부터"):
        ids.position_id("005930", D0, 0)
    first = ids.next_position_id(None, "005930", D0)
    assert first == "pos:005930:2026-12-23:1"
    second = ids.next_position_id(first, "005930", D0)
    assert second == "pos:005930:2026-12-23:2"
    assert ids.next_position_id(second, "005930", D0) == "pos:005930:2026-12-23:3"
    # 다른 날이나 다른 종목의 id는 이어 세지 않는다.
    assert ids.next_position_id(second, "005930", date(2026, 12, 24)) == "pos:005930:2026-12-24:1"
    assert ids.next_position_id(second, "000660", D0) == "pos:000660:2026-12-23:1"
    assert ids.next_position_id("pos:005930:2026-12-23:x", "005930", D0) == first


# --------------------------------------------------------------------------- 일정·알림·명령


def test_job_run_key() -> None:
    assert ids.job_run_key("pre_market", D0, "0830") == "job:pre_market:2026-12-23:0830"
    assert ids.job_run_key("eod_report", D0, ids.manual_slot(9)) == "job:eod_report:2026-12-23:c9"


def test_telegram_and_command_keys() -> None:
    assert ids.telegram_idempotency_key(123456) == "tg:123456"
    # 작은 번호도 명령 멱등 키의 최소 길이(8자)를 채운다.
    assert ids.telegram_idempotency_key(42) == "tg:00042"
    assert ids.telegram_idempotency_key(0) == "tg:00000"
    assert ids.telegram_idempotency_key(99999) == "tg:99999"
    assert ids.telegram_idempotency_key(100000) == "tg:100000"
    for update_id in (0, 7, 42, 99999, 100000, 987654321):
        key = ids.telegram_idempotency_key(update_id)
        assert ids.is_valid_idempotency_key(key), key
        assert len(key) >= ids.IDEMPOTENCY_KEY_MIN
    assert len({ids.telegram_idempotency_key(n) for n in range(0, 200000, 7)}) == len(
        range(0, 200000, 7)
    )
    with pytest.raises(ValueError, match="update_id"):
        ids.telegram_idempotency_key(-1)
    assert ids.telegram_actor(99) == "telegram:99"
    assert ids.command_correlation(5) == "command:5"


def test_approval_callback_round_trip() -> None:
    data = ids.approval_callback_data(17, "0a1b2c3d", ApprovalVerdict.APPROVE)
    assert data == "apv:17:0a1b2c3d:ok"
    assert ids.parse_approval_callback(data) == (17, "0a1b2c3d", ApprovalVerdict.APPROVE)
    denied = ids.approval_callback_data(17, "0a1b2c3d", ApprovalVerdict.DENY)
    assert denied.endswith(":no")
    assert ids.parse_approval_callback(denied) == (17, "0a1b2c3d", ApprovalVerdict.DENY)
    largest = ids.approval_callback_data(10**17, "ffffffff", ApprovalVerdict.APPROVE)
    assert len(largest.encode()) <= ids.TELEGRAM_CALLBACK_MAX_BYTES == 64


@pytest.mark.parametrize("nonce", ["", "0a1b2c3", "0a1b2c3d4", "0A1B2C3D", "zzzzzzzz"])
def test_approval_callback_rejects_bad_nonce(nonce: str) -> None:
    with pytest.raises(ValueError, match="nonce"):
        ids.approval_callback_data(1, nonce, ApprovalVerdict.APPROVE)


@pytest.mark.parametrize(
    "data",
    [
        "",
        "apv:17:0a1b2c3d",
        "apv:17:0a1b2c3d:yes",
        "apv:x:0a1b2c3d:ok",
        "apv:17:0A1B2C3D:ok",
        "apv:-1:0a1b2c3d:ok",
        "xyz:17:0a1b2c3d:ok",
        "apv:17:0a1b2c3d:ok\n",
        "apv:17:0a1b2c3d:ok:extra",
    ],
)
def test_malformed_callback_data_is_ignored(data: str) -> None:
    assert ids.parse_approval_callback(data) is None


@pytest.mark.parametrize(
    ("key", "valid"),
    [
        ("12345678", True),
        ("a" * 128, True),
        ("550e8400-e29b-41d4-a716-446655440000", True),
        ("1234567", False),
        ("a" * 129, False),
        ("has space", False),
        ("한글키한글키한글키", False),
        ("tab\tinside1", False),
        ("", False),
    ],
)
def test_idempotency_key_validity(key: str, valid: bool) -> None:
    assert ids.is_valid_idempotency_key(key) is valid

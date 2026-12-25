"""`testkit/ids.py`: 프로덕션의 무작위 값을 대신하는 순번."""

import re
from collections.abc import Sequence
from uuid import RFC_4122, UUID

import pytest

from kiwoom_agent.core import ids as core_ids
from kiwoom_agent.core.ids import IdFactory, SystemIdFactory
from kiwoom_agent.core.ports_services import Rng
from kiwoom_agent.storage.migrate import read_universe_seed
from kiwoom_agent.testkit.ids import SYM_A, SYM_B, SYM_C, SYM_ETF, SeqIdFactory, SeqRng


@pytest.mark.parametrize("factory", [SystemIdFactory(), SeqIdFactory()], ids=["system", "sequence"])
def test_both_factories_keep_the_port_contract(factory: IdFactory) -> None:
    for nbytes in (1, 2, 4, 16):
        assert re.fullmatch(rf"[0-9a-f]{{{2 * nbytes}}}", factory.token_hex(nbytes))
    text = factory.uuid()
    assert re.fullmatch(r"[0-9a-f]{32}", text)
    assert (UUID(text).version, UUID(text).variant) == (4, RFC_4122)


def test_sequence_is_shared_and_repeatable() -> None:
    def draw(factory: SeqIdFactory) -> list[str]:
        return [factory.token_hex(2), factory.uuid(), factory.token_hex(4), factory.uuid()]

    factory = SeqIdFactory()
    drawn = draw(factory)
    assert drawn == [
        "0001",
        "00000000000040008000000000000002",
        "00000003",
        "00000000000040008000000000000004",
    ]
    assert factory.count == 4
    assert draw(SeqIdFactory()) == drawn
    assert SeqIdFactory(start=500).token_hex(2) == "01f4"


def test_token_keeps_its_length_when_the_sequence_overflows() -> None:
    factory = SeqIdFactory(start=255)
    assert [factory.token_hex(1), factory.token_hex(1), factory.token_hex(2)] == [
        "ff",
        "00",
        "0101",
    ]


def test_negative_start_is_refused() -> None:
    assert SeqIdFactory(start=0).token_hex(1) == "00"
    with pytest.raises(ValueError, match="start"):
        SeqIdFactory(start=-1)


def test_core_generators_accept_the_sequence() -> None:
    factory = SeqIdFactory()
    assert core_ids.new_approval_nonce(factory) == "00000001"
    assert core_ids.new_stream_epoch(factory) == "00000002"
    assert core_ids.new_instance_id(factory) == "000000000003"
    assert core_ids.new_ledger_id(factory) == "4".zfill(32)


def test_symbols_are_distinct_valid_and_unlisted() -> None:
    symbols = [SYM_A, SYM_B, SYM_C, SYM_ETF]
    assert len(set(symbols)) == 4
    for symbol in symbols:
        assert core_ids.flatten_intent_id(1, symbol)  # 종목 코드의 형식 검사를 지난다
    assert not set(symbols) & set(read_universe_seed())


@pytest.mark.parametrize(
    ("values", "expected"),
    [((0.5,), [0.5, 0.5, 0.5, 0.5]), ((0.0, 0.25, 0.999), [0.0, 0.25, 0.999, 0.0])],
)
def test_rng_repeats_its_values(values: Sequence[float], expected: list[float]) -> None:
    rng: Rng = SeqRng(values)
    assert [rng.random() for _ in expected] == expected


def test_rng_defaults_to_the_middle_of_the_range() -> None:
    rng = SeqRng()
    assert rng.random() == 0.5
    assert rng.uniform(10, 30) == 20
    # `random`과 `uniform`은 같은 줄에서 차례로 꺼낸다.
    mixed = SeqRng((0.0, 0.75))
    assert [mixed.uniform(-1, 1), mixed.random(), mixed.uniform(-1, 1)] == [-1.0, 0.75, -1.0]


@pytest.mark.parametrize("values", [(), (1.0,), (-0.1,), (0.5, 1.5), (float("nan"),)])
def test_rng_refuses_values_outside_the_range(values: Sequence[float]) -> None:
    with pytest.raises(ValueError, match=r"\[0, 1\)"):
        SeqRng(values)

"""SSE 공유 픽스처 `web/src/api/fixtures/sse_contract.json`(api.md 10.4절, 10.5절 1번).

서버(W2-23)와 화면(W1-08)이 같은 파일로 자기 쪽을 시험한다. 파일이 모델이나 와이어 형식과
어긋나면 양쪽 테스트가 나란히 틀린 계약을 통과시키므로, 여기서 파일 자체를 검사한다.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.sse import format_sse_event

from kiwoom_agent.api.schemas import STREAM_FRAME_MODELS, ApiModel, ByeReason, ResetReason
from kiwoom_agent.core.about import CONTRACT_VERSION
from kiwoom_agent.core.events import dump_payload, event_spec, parse_payload

_PATH = Path(__file__).resolve().parents[3] / "web/src/api/fixtures/sse_contract.json"
_FIXTURE: dict[str, Any] = json.loads(_PATH.read_text(encoding="utf-8"))
_FRAMES: dict[str, dict[str, Any]] = _FIXTURE["frames"]
_SCENARIOS: dict[str, dict[str, Any]] = {item["name"]: item for item in _FIXTURE["scenarios"]}
_MODELS: dict[str, type[ApiModel]] = {model.__name__: model for model in STREAM_FRAME_MODELS}

_EPOCH = "5f3a9c1e"

# 프레임 이름(시나리오의 `frame`)과 모델(3.8절). 이름 없는 SSE 이벤트를 여기서는 event라 부른다.
_FRAME_MODEL = {
    "event": "EventOut",
    "hello": "HelloFrame",
    "tick": "TickFrame",
    "quote": "QuoteFrame",
    "reset": "ResetFrame",
    "bye": "ByeFrame",
}

# --------------------------------------------------------------------------- 문서의 표(10.4절)

_RUNNING = {"state": "RUNNING", "version": 3}
_DOWN = {"status": "down", "age_s": 45, "detail": "stale"}

_FRAME_FIELDS: dict[str, tuple[str, dict[str, Any]]] = {
    "event_order_updated": (
        "event",
        {
            "id": 1041,
            "type": "order.updated",
            "topic": "order",
            "severity": "info",
            "subject": "order:17",
            "symbol": "005930",
        },
    ),
    "event_trading_state_changed": (
        "event",
        {"id": 1042, "type": "trading.state_changed", "severity": "warning"},
    ),
    "hello": (
        "hello",
        {
            "last_event_id": 1042,
            "replay_count": 0,
            "profile": "sim-live",
            "env": "sim",
            "trading_mode": "live",
        },
    ),
    "tick": (
        "tick",
        {
            "phase": "CONTINUOUS",
            "clock_kind": "system",
            "trader": {"status": "ok", "age_s": 2, "detail": None},
            "trading_state": _RUNNING,
        },
    ),
    "tick_trader_down": ("tick", {"trader": _DOWN}),
    "tick_sim_finished": ("tick", {"clock_kind": "virtual"}),
    "quote": ("quote", {}),
    "reset": ("reset", {"reason": "too_far_behind", "last_event_id": 1042}),
    "bye": ("bye", {"reason": "shutdown"}),
}

_GIVEN = {
    "session": True,
    "header": None,
    "query": None,
    "epoch": _EPOCH,
    "cursor": 1042,
    "min_id": 1,
    "replay_max": 2000,
    "open_streams_total": 0,
    "open_streams_for_session": 0,
}
_REPLAYED = ["hello 2", "event 1041", "event 1042"]
_LOGIN = {"to_login": True, "reconnect": "none"}

# 이름 → (기본과 다른 given, 서버가 내는 순서, 화면의 반응)
_SCENARIO_TABLE: dict[str, tuple[dict[str, Any], list[str], dict[str, Any]]] = {
    "fresh": ({}, ["hello 0"], {"resume_from": 1042}),
    "resume_replay": ({"header": "5f3a9c1e-1040"}, _REPLAYED, {"refetch": False}),
    "resume_up_to_date": ({"header": "5f3a9c1e-1042"}, ["hello 0"], {"refetch": False}),
    "header_beats_query": (
        {"header": "5f3a9c1e-1041", "query": "5f3a9c1e-1000"},
        ["hello 1", "event 1042"],
        {},
    ),
    "query_only": ({"query": "5f3a9c1e-1040"}, _REPLAYED, {}),
    "bad_last_event_id": (
        {"header": "abc"},
        ["hello 0", "reset bad_last_event_id"],
        {"refetch": True, "resume_from": 1042},
    ),
    "epoch_changed": (
        {"header": "00000000-1040"},
        ["hello 0", "reset epoch_changed"],
        {"refetch": True},
    ),
    "ahead_of_server": (
        {"header": "5f3a9c1e-2000"},
        ["hello 0", "reset ahead_of_server"],
        {"refetch": True},
    ),
    "too_far_behind_count": (
        {"header": "5f3a9c1e-10", "replay_max": 5},
        ["hello 0", "reset too_far_behind"],
        {"refetch": True},
    ),
    "too_far_behind_pruned": (
        {"header": "5f3a9c1e-10", "min_id": 500},
        ["hello 0", "reset too_far_behind"],
        {"refetch": True},
    ),
    "live_event_after_hello": (
        {},
        ["hello 0", "action publish_event 1043", "event 1043"],
        {"resume_from": 1043},
    ),
    "refused_no_session": ({"session": False}, ["bye session_expired"], _LOGIN),
    "refused_too_many": (
        {"open_streams_for_session": 4},
        ["bye too_many_streams"],
        {"reconnect": "none"},
    ),
    "bye_shutdown": (
        {},
        ["hello 0", "action server_close", "bye shutdown"],
        {"reconnect": "backoff"},
    ),
    "bye_too_slow": (
        {},
        ["hello 0", "action overflow", "bye too_slow"],
        {"reconnect": "immediate", "refetch": False},
    ),
    "bye_session_expired": (
        {},
        ["hello 0", "action expire_session", "bye session_expired"],
        _LOGIN,
    ),
}

# --------------------------------------------------------------------------- 프레임


@pytest.mark.parametrize("name", _FRAMES)
def test_fixture_frames(name: str) -> None:
    frame = _FRAMES[name]
    value = _MODELS[frame["model"]].model_validate(frame["data"])

    # 쓰인 그대로가 정규형이다. 화면은 이 객체를, 서버는 raw를 비교한다.
    assert value.model_dump(mode="json") == frame["data"]
    assert frame["raw"].encode() == format_sse_event(
        data_str=value.model_dump_json(), event=frame["event"], id=frame["id"]
    )
    assert list(frame["data"]) == list(type(value).model_fields)


@pytest.mark.parametrize("name", _FRAME_FIELDS)
def test_frame_contents_match_the_document(name: str) -> None:
    kind, fields = _FRAME_FIELDS[name]
    frame = _FRAMES[name]
    data = frame["data"]

    assert frame["model"] == _FRAME_MODEL[kind]
    assert {key: data[key] for key in fields} == fields
    # 원장 이벤트만 이름이 없고 id가 있다. 브라우저는 id가 있는 프레임에서만 이어받기 위치를 옮긴다.
    if kind == "event":
        assert (frame["event"], frame["id"]) == (None, f"{_EPOCH}-{data['id']}")
    else:
        assert (frame["event"], frame["id"]) == (kind, None)


@pytest.mark.parametrize("name", [n for n, f in _FRAMES.items() if f["model"] == "EventOut"])
def test_event_payloads_follow_the_catalogue(name: str) -> None:
    data = _FRAMES[name]["data"]
    payload = parse_payload(data["type"], data["payload"])
    assert dump_payload(payload) == data["payload"]
    assert data["topic"] == event_spec(data["type"]).topic


def test_quote_example_has_a_fresh_and_a_stale_row() -> None:
    quotes = _FRAMES["quote"]["data"]["quotes"]
    assert sorted(quote["stale"] for quote in quotes) == [False, True]
    assert {(quote["bid1"], quote["ask1"]) for quote in quotes} == {(None, None)}


def test_sim_finished_example_is_not_an_outage() -> None:
    """하루 시뮬레이션이 끝난 것과 trader가 죽은 것을 화면이 구별할 수 있어야 한다."""
    trader = _FRAMES["tick_sim_finished"]["data"]["trader"]
    assert trader["detail"] == "sim_finished"
    assert trader["status"] != _DOWN["status"]


# --------------------------------------------------------------------------- 시나리오


def _brief(step: dict[str, Any]) -> str:
    """한 단계를 문서의 표와 비교할 짧은 글자로. 모르는 모양이면 KeyError다."""
    if "action" in step:
        return " ".join(str(value) for value in ("action", *step.values()))
    key = {"hello": "replay_count", "event": "id", "reset": "reason", "bye": "reason"}
    return f"{step['frame']} {step['data'][key[step['frame']]]}"


def test_scenarios_match_the_document() -> None:
    assert list(_SCENARIOS) == list(_SCENARIO_TABLE)
    assert len(_FIXTURE["scenarios"]) == len(_SCENARIOS)  # 이름이 겹치지 않는다


@pytest.mark.parametrize("name", _SCENARIO_TABLE)
def test_scenario(name: str) -> None:
    given, then, client = _SCENARIO_TABLE[name]
    scenario = _SCENARIOS[name]
    assert set(scenario) == {"name", "given", "then", "client"}
    assert scenario["given"] == {**_GIVEN, **given}
    assert [_brief(step) for step in scenario["then"]] == then
    assert scenario["client"] == client


@pytest.mark.parametrize("name", _SCENARIO_TABLE)
def test_scenario_frames_are_partial_frames(name: str) -> None:
    """`then`의 `data`는 부분 일치용이다. 없는 필드나 틀린 타입이면 어떤 구현도 통과하지 못한다."""
    scenario = _SCENARIOS[name]
    given = scenario["given"]
    for step in scenario["then"]:
        if "action" in step:
            continue
        model = _MODELS[_FRAME_MODEL[step["frame"]]]
        example = next(f["data"] for f in _FRAMES.values() if f["model"] == model.__name__)
        dumped = model.model_validate({**example, **step["data"]}).model_dump(mode="json")
        assert {key: dumped[key] for key in step["data"]} == step["data"]

        if step["frame"] == "event":
            assert step["id"] == f"{given['epoch']}-{step['data']['id']}"
        else:
            assert step["id"] is None
        if step["frame"] in ("hello", "reset"):
            position = (step["data"]["stream_epoch"], step["data"]["last_event_id"])
            assert position == (given["epoch"], given["cursor"])


# --------------------------------------------------------------------------- 범위


def test_fixture_coverage() -> None:
    assert (_FIXTURE["version"], _FIXTURE["stream_epoch"]) == (1, _EPOCH)
    assert _FIXTURE["contract_version"] == CONTRACT_VERSION
    assert _FRAMES["hello"]["data"]["contract_version"] == CONTRACT_VERSION
    assert re.fullmatch(r"[0-9a-f]{8}", _EPOCH)

    assert set(_FRAMES) == set(_FRAME_FIELDS)
    assert {frame["model"] for frame in _FRAMES.values()} == set(_MODELS)

    steps = [step for scenario in _SCENARIOS.values() for step in scenario["then"]]
    seen = [(step.get("frame"), step["data"]) for step in steps if "data" in step]
    seen += [(frame["event"], frame["data"]) for frame in _FRAMES.values()]
    assert {data["reason"] for kind, data in seen if kind == "reset"} == set(ResetReason)
    assert {data["reason"] for kind, data in seen if kind == "bye"} == set(ByeReason)

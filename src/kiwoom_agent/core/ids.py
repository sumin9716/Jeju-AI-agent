"""식별자 규칙(5.3절). 결정적 id가 곧 멱등 키다.

같은 일을 두 번 하면 같은 id가 나오고, 원장의 유일 제약이 두 번째를 막는다. 그래서 id를
만드는 식은 이 파일에만 둔다(각자 f-string으로 만들면 한 글자 차이로 중복 주문이 생긴다).

무작위 값(uuid4, secrets)은 `IdFactory` 뒤에만 있다. 테스트는 순번 팩토리를 주입한다.
"""

import re
import secrets
import uuid
from datetime import date, datetime
from typing import Final, NamedTuple, Protocol

from kiwoom_agent.core.enums import (
    ApprovalVerdict,
    DecisionItemKind,
    KiwoomEnv,
    RunKind,
    StopTrigger,
    TradingMode,
)
from kiwoom_agent.core.timeutil import slot_text, to_kst

_SLOT_RE: Final = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_SYMBOL_RE: Final = re.compile(r"^[0-9A-Z]{6}$")
_HEX_RE: Final = re.compile(r"^[0-9a-f]+$")
_CALLBACK_RE: Final = re.compile(r"^apv:(\d{1,18}):([0-9a-f]{8}):(ok|no)$")

LEDGER_ID_LEN: Final = 32
STREAM_EPOCH_LEN: Final = 8
APPROVAL_NONCE_LEN: Final = 8
TELEGRAM_CALLBACK_MAX_BYTES: Final = 64
IDEMPOTENCY_KEY_MIN: Final = 8
IDEMPOTENCY_KEY_MAX: Final = 128


class IdFactory(Protocol):
    """무작위 식별자의 유일한 출처. 프로덕션은 `SystemIdFactory`, 테스트는 순번 구현."""

    def token_hex(self, nbytes: int) -> str:
        """`2 * nbytes` 글자의 소문자 16진 문자열."""
        ...

    def uuid(self) -> str:
        """하이픈 없는 32자 소문자 16진 UUID."""
        ...


class SystemIdFactory:
    """`secrets`·`uuid4` 기반 구현. 이 모듈 밖에서는 두 모듈을 직접 부르지 않는다."""

    def token_hex(self, nbytes: int) -> str:
        return secrets.token_hex(nbytes)

    def uuid(self) -> str:
        return uuid.uuid4().hex


# --------------------------------------------------------------------------- 프로필·원장


def profile_name(env: KiwoomEnv, mode: TradingMode) -> str:
    """`<KIWOOM_ENV>-<TRADING_MODE>`. 데이터 디렉터리와 확인 입력에 쓰는 이름."""
    return f"{env.value}-{mode.value}"


def new_ledger_id(ids: IdFactory) -> str:
    return ids.token_hex(LEDGER_ID_LEN // 2)


def ledger_id8(ledger_id: str) -> str:
    return ledger_id[:8]


def new_stream_epoch(ids: IdFactory) -> str:
    return ids.token_hex(STREAM_EPOCH_LEN // 2)


def new_instance_id(ids: IdFactory) -> str:
    """프로세스 인스턴스 id(12자 16진). heartbeat와 명령 청구에 남는다."""
    return ids.token_hex(6)


# --------------------------------------------------------------------------- 실행·판단


def cycle_slot(slot_at: datetime) -> str:
    """일정 사이클의 슬롯 이름(KST `HHMM`)."""
    return slot_text(slot_at)


def manual_slot(command_id: int) -> str:
    """수동 사이클(`agent.run_now`)의 슬롯 이름. 명령 하나가 실행 하나다."""
    if command_id <= 0:
        raise ValueError("command_id는 양수여야 한다")
    return f"c{command_id}"


def run_id(trade_date: date, kind: RunKind, slot: str) -> str:
    """`run:{trade_date}:{kind}:{slot}`. LangGraph thread_id로도 쓴다."""
    if not _SLOT_RE.fullmatch(slot):
        raise ValueError("슬롯 이름이 올바르지 않다")
    return f"run:{trade_date.isoformat()}:{kind.value}:{slot}"


class RunIdParts(NamedTuple):
    trade_date: date
    kind: RunKind
    slot: str


def parse_run_id(value: str) -> RunIdParts:
    parts = value.split(":")
    if len(parts) != 4 or parts[0] != "run":
        raise ValueError("run_id 형식이 아니다")
    return RunIdParts(date.fromisoformat(parts[1]), RunKind(parts[2]), parts[3])


def snapshot_id(run: str) -> str:
    return f"snap:{run}"


def snapshot_token(as_of: datetime, hex4: str) -> str:
    """프롬프트에 보이고 모델이 되돌려 주는 짧은 토큰 `S-{HHMMSS}-{hex4}`(KST)."""
    if len(hex4) != 4 or not _HEX_RE.fullmatch(hex4):
        raise ValueError("hex4는 4자 16진 문자열이어야 한다")
    local = to_kst(as_of)
    return f"S-{local.hour:02d}{local.minute:02d}{local.second:02d}-{hex4}"


def decision_id(run: str) -> str:
    return f"dec:{run}"


def decision_item_id(decision: str, kind: DecisionItemKind, slot: str) -> str:
    """`{decision_id}:E:{slot}` 또는 `{decision_id}:H:{slot}`."""
    return f"{decision}:{kind.value}:{slot}"


# --------------------------------------------------------------------------- 의도·주문


def agent_intent_id(run: str, kind: DecisionItemKind, slot: str) -> str:
    return f"int:{run}:{kind.value}:{slot}"


def stop_intent_id(position: str, trigger: StopTrigger, plan_version: int) -> str:
    """보호 청산 의도. plan_version이 들어가므로 재무장하면 새 의도가 된다."""
    return f"int:stop:{position}:{trigger.value}:{plan_version}"


def manual_intent_id(command_id: int) -> str:
    return f"int:man:{command_id}"


def eod_intent_id(trade_date: date, symbol: str, n: int) -> str:
    return f"int:eod:{trade_date.isoformat()}:{_symbol(symbol)}:{n}"


def recovery_intent_id(trade_date: date, broker_order_no: str) -> str:
    return f"int:rec:{trade_date.isoformat()}:{broker_order_no}"


def flatten_intent_id(command_id: int, symbol: str) -> str:
    """`trading.flatten`이 종목마다 만드는 수동 청산 의도."""
    return f"int:man:{command_id}:{_symbol(symbol)}"


def approval_id(intent: str) -> str:
    return f"ap:{intent}"


def client_key(intent: str, seq: int) -> str:
    """`{intent_id}:{seq}`. 우리 쪽 주문 유일 키(브로커로는 보내지 않는다)."""
    if seq < 1:
        raise ValueError("seq는 1부터 시작한다")
    return f"{intent}:{seq}"


class ClientKeyParts(NamedTuple):
    intent_id: str
    seq: int


def parse_client_key(value: str) -> ClientKeyParts:
    intent, sep, seq = value.rpartition(":")
    if not sep or not intent or not seq.isdigit():
        raise ValueError("client_key 형식이 아니다")
    return ClientKeyParts(intent, int(seq))


def position_id(symbol: str, trade_date: date, n: int) -> str:
    """`pos:{symbol}:{trade_date}:{n}`. 수량이 0에서 양수가 될 때마다 새로 만든다."""
    if n < 1:
        raise ValueError("n은 1부터 시작한다")
    return f"pos:{_symbol(symbol)}:{trade_date.isoformat()}:{n}"


def next_position_id(previous: str | None, symbol: str, trade_date: date) -> str:
    """수량이 0에서 양수가 될 때 쓸 새 포지션 id. 같은 날 다시 열면 번호가 하나 오른다."""
    prefix = f"pos:{_symbol(symbol)}:{trade_date.isoformat()}:"
    if previous is not None and previous.startswith(prefix):
        tail = previous[len(prefix) :]
        if tail.isdigit():
            return position_id(symbol, trade_date, int(tail) + 1)
    return position_id(symbol, trade_date, 1)


def job_run_key(job_id: str, trade_date: date, slot: str) -> str:
    """일정 작업 실행의 유일 키 `job:{job_id}:{trade_date}:{slot}`.

    슬롯은 예정 시각의 KST `HHMM`(일정·따라잡기) 또는 `manual_slot(command_id)`(수동 실행)이다.
    같은 슬롯은 어느 구동기가 깨우든 같은 키가 되어 한 번만 실행된다.
    """
    if not _SLOT_RE.fullmatch(slot):
        raise ValueError("슬롯 이름이 올바르지 않다")
    return f"job:{job_id}:{trade_date.isoformat()}:{slot}"


# --------------------------------------------------------------------------- 알림·명령


def approval_notification_key(approval: str) -> str:
    return f"ntf:{approval}:request"


def tighten_source_key(item_id: str) -> str:
    return f"{item_id}:tighten"


def telegram_idempotency_key(update_id: int) -> str:
    """Telegram 명령의 멱등 키 `tg:<update_id>`. 같은 update는 같은 키라 명령이 한 번만 생긴다.

    `NewCommand.idempotency_key`가 8자 이상이어야 하므로 번호를 5자리가 되도록 0으로 채운다
    (`tg:00042`). 5자리가 넘는 번호는 그대로다.
    """
    if update_id < 0:
        raise ValueError("update_id는 0 이상이어야 한다")
    return f"tg:{update_id:05d}"


def telegram_actor(user_id: int) -> str:
    return f"telegram:{user_id}"


def command_correlation(command_id: int) -> str:
    return f"command:{command_id}"


def approval_callback_data(approval_no: int, nonce: str, verdict: ApprovalVerdict) -> str:
    """Telegram 승인 버튼의 콜백 데이터 `apv:<approval_no>:<nonce8>:ok|no`(64바이트 이하)."""
    if len(nonce) != APPROVAL_NONCE_LEN or not _HEX_RE.fullmatch(nonce):
        raise ValueError("nonce는 8자 16진 문자열이어야 한다")
    tail = "ok" if verdict is ApprovalVerdict.APPROVE else "no"
    data = f"apv:{approval_no}:{nonce}:{tail}"
    if len(data.encode()) > TELEGRAM_CALLBACK_MAX_BYTES:
        raise ValueError("콜백 데이터가 64바이트를 넘는다")
    return data


class ApprovalCallback(NamedTuple):
    approval_no: int
    nonce: str
    verdict: ApprovalVerdict


def parse_approval_callback(data: str) -> ApprovalCallback | None:
    """콜백 데이터 해석. 형식이 다르면 None(공격·오래된 버튼을 조용히 무시한다)."""
    match = _CALLBACK_RE.fullmatch(data)
    if match is None:
        return None
    verdict = ApprovalVerdict.APPROVE if match[3] == "ok" else ApprovalVerdict.DENY
    return ApprovalCallback(int(match[1]), match[2], verdict)


def new_approval_nonce(ids: IdFactory) -> str:
    return ids.token_hex(APPROVAL_NONCE_LEN // 2)


def is_valid_idempotency_key(key: str) -> bool:
    """`Idempotency-Key`는 8~128자의 출력 가능한 ASCII."""
    return (
        IDEMPOTENCY_KEY_MIN <= len(key) <= IDEMPOTENCY_KEY_MAX
        and key.isascii()
        and key.isprintable()
        and " " not in key
    )


def _symbol(symbol: str) -> str:
    if not _SYMBOL_RE.fullmatch(symbol):
        raise ValueError("종목 코드는 6자리여야 한다")
    return symbol

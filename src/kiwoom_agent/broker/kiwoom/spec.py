"""키움 REST·WebSocket의 와이어 사실이 사는 유일한 자리(W-1): 이름, TR 표, 스위치, 한도, 코드.

- 이 파일 밖의 코드는 상수 이름으로만 가리킨다(`broker/kiwoom/`의 다른 파일과 `sim/`도 같다). 공식
  스펙을 읽지 못해 값이 전부 **잠정**이라, 가정이 틀렸을 때 고칠 곳이 이 파일과 아키텍처 부록 B
  둘뿐이어야 하기 때문이다.
- 순수 데이터다. 함수는 `resolve_wire`, `wire_switch_values`, `base_intervals_ms` 셋뿐이고 I/O도
  시간도 없다. 값의 해석은 `codec.py`, 요청 조립과 응답 파싱은 `tr_*.py`·`ws_frames.py`가 한다.
- 주문 TR은 매수·매도·취소 셋뿐이다. 정정 TR은 실수로도 부를 수 없게 상수조차 두지 않는다(W-5).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final, Literal

from kiwoom_agent.core.enums import CallLane, InstrumentFlag, KiwoomEnv, Market, SessionPhase
from kiwoom_agent.core.errors import ConfigError
from kiwoom_agent.core.model import JsonPlain

# --------------------------------------------------------------------------- 타입


class Kind(StrEnum):
    """값 코덱의 종류. 뜻과 규칙은 `codec.convert`에 있다."""

    TEXT = "text"
    PRICE = "price"
    QTY = "qty"
    AMOUNT = "amount"
    RATE = "rate"
    CODE = "code"
    ORDER_NO = "order_no"
    PARENT_NO = "parent_no"
    DATE = "date"
    TIME = "time"
    DATETIME = "datetime"


@dataclass(frozen=True, slots=True)
class Req:
    """요청 본문의 필드 하나."""

    key: str  # 와이어 키
    name: str  # 논리 이름(빌더의 인자 또는 요청 모델의 필드 이름)
    fixed: str | None = None  # 고정 값(빈 문자열도 고정 값이다). None이면 빌더가 채운다
    switch: str | None = None  # 값이나 존재를 정하는 스위치 이름


@dataclass(frozen=True, slots=True)
class F:
    """응답의 필드 하나."""

    name: str  # 논리 이름(파서가 쓰는 이름)
    keys: tuple[str, ...]  # 받아들이는 와이어 키(앞이 우선)
    kind: Kind
    required: bool = False  # True인데 없거나 해석할 수 없으면 WireContractError


@dataclass(frozen=True, slots=True)
class TrSpec:
    """TR 하나의 모양과 다루는 법."""

    api_id: str
    path: str
    lane: CallLane
    port_method: str  # BrokerPort 메서드 이름(문서·doctor 표시용)
    request: tuple[Req, ...]
    scalars: tuple[F, ...] = ()  # 최상위 스칼라
    list_key: str | None = None  # 목록 키(목록 TR만)
    rows: tuple[F, ...] = ()  # 목록 행의 필드
    row_marker: str | None = None  # 목록 키가 없을 때 "행"임을 알아보는 논리 이름(대체 탐색)
    row_identity: tuple[str, ...] = ()  # 페이지 경계의 중복 제거 키(논리 이름). 비면 하지 않는다
    extra_top: tuple[str, ...] = ()  # 알지만 읽지 않는 최상위 키(드리프트로 세지 않는다)
    paged: bool = False
    max_pages: int = 1
    # 빠짐이 있으면 안 되는 목록(차트만 False). 상한에 닿고도 이어질 게 남으면 닫힌 실패이고,
    # 수량이 적힌 행은 식별 필드가 비었어도 버리지 않는다(codec.rows_of)
    complete_required: bool = True
    log_response: bool = True  # False면 응답 본문을 broker_calls에 남기지 않는다
    # doctor P4가 채울 논리 이름 → 값. 고정 값과 스위치로 정해지는 항목은 뺀다. None = P4 대상 아님
    probe_request: Mapping[str, str] | None = None
    confidence: str = "R"  # V 출처 확인 / R 기억 / C 출처끼리 충돌 / U 모름
    probe: str | None = None  # 이 TR을 확인하는 탐침


@dataclass(frozen=True, slots=True)
class SwitchSpec:
    """와이어 스위치 하나(부록 B.1의 한 행)."""

    name: str  # 접두사 없는 이름
    kind: Literal["bool", "int", "str", "choice", "list", "json"]
    default: object
    choices: tuple[str, ...] = ()  # choice·list의 허용 값(비면 제한 없음)
    probe: str | None = None  # 이 가정을 확인하는 탐침(없으면 공식 문서로만 확인된다)


@dataclass(frozen=True, slots=True)
class WireConfig:
    """스위치의 확정 값. 필드 이름 = 스위치 이름의 소문자. `resolve_wire`로만 만든다."""

    auth_send_api_id_header: bool
    auth_require_return_code: bool
    token_expires_tz: Literal["KST", "UTC"]
    token_min_issue_interval_s: int
    expired_token_signals: tuple[Literal["body_code", "top_code", "http_401"], ...]
    paging_first_request: Literal["send_n", "omit"]
    send_account_no: bool
    account_guard: bool
    order_venue: str
    order_type_code_limit: str
    order_type_code_market: str
    order_market_price_value: Literal["empty", "omit", "zero"]
    cancel_all_qty_value: str
    orders_resend_after_reauth: bool
    orders_resend_on_rate_limit: bool
    open_orders_shape: Literal["all_symbols", "by_symbol"]
    query_venue_code: str
    fills_price_keys: tuple[str, ...]
    price_abs: bool
    query_busy_retry: bool
    ws_account_reg_item: Literal["empty_list", "blank_string"]
    ws_session_info_separate_reg: bool
    ws_max_symbols: int
    ws_use_book_stream: bool
    ws_fill_qty_source: Literal["crosscheck", "cumulative_only"]
    ws_watchdog_s: int
    ws_control_spacing_ms: int
    limit_mock_per_tr_ms: int
    limit_prod_account_ms: int
    limit_prod_quote_ms: int
    limit_prod_order_ms: int
    limit_global_ms: int
    limit_overrides: Mapping[str, int]


# --------------------------------------------------------------------------- 호스트·경로·헤더·봉투

REST_BASE_URLS: Final[Mapping[KiwoomEnv, str]] = MappingProxyType(
    {
        KiwoomEnv.PROD: "https://api.kiwoom.com",
        KiwoomEnv.MOCK: "https://mockapi.kiwoom.com",
        KiwoomEnv.SIM: "http://127.0.0.1",  # 프로세스 내 전송이 무시한다
    }
)
WS_URLS: Final[Mapping[KiwoomEnv, str]] = MappingProxyType(
    {
        KiwoomEnv.PROD: "wss://api.kiwoom.com:10000/api/dostk/websocket",
        KiwoomEnv.MOCK: "wss://mockapi.kiwoom.com:10000/api/dostk/websocket",
        KiwoomEnv.SIM: "ws://127.0.0.1/api/dostk/websocket",
    }
)

PATH_TOKEN: Final = "/oauth2/token"
PATH_REVOKE: Final = "/oauth2/revoke"
PATH_STKINFO: Final = "/api/dostk/stkinfo"
PATH_MRKCOND: Final = "/api/dostk/mrkcond"
PATH_CHART: Final = "/api/dostk/chart"
PATH_ORDER: Final = "/api/dostk/ordr"
PATH_ACCOUNT: Final = "/api/dostk/acnt"

H_CONTENT_TYPE: Final = "content-type"
CONTENT_TYPE_JSON: Final = "application/json;charset=UTF-8"
H_AUTHORIZATION: Final = "authorization"
AUTH_SCHEME: Final = "Bearer"
H_API_ID: Final = "api-id"
H_CONT_YN: Final = "cont-yn"
H_NEXT_KEY: Final = "next-key"
H_DATE: Final = "date"
CONT_YES: Final = "Y"
CONT_NO: Final = "N"

K_RETURN_CODE: Final = "return_code"
K_RETURN_MSG: Final = "return_msg"
K_ACCOUNT_NO_REQ: Final = "acc_no"  # SEND_ACCOUNT_NO가 켜졌을 때만 요청에 더하는 키
ACCOUNT_KEYS: Final = ("acnt_no", "acctNo", "acc_no")  # 로그에서 끝 4자리만 남긴다
SENSITIVE_KEYS: Final = ("appkey", "secretkey", "token")  # 가림 등록부에 넣는 키

SIM_CREDENTIALS: Final = ("sim-app-key", "sim-app-secret")  # 내장 시뮬레이터 전용(와이어가 아니다)
PROBE_SYMBOL: Final = "005930"
# probe_request의 "오늘(KST)" 표지. 이 모듈은 시간을 모르므로 보내는 쪽이 날짜로 바꾼다.
PROBE_TODAY: Final = "<today>"

# --------------------------------------------------------------------------- 요청 값

MARKET_CODE: Final[Mapping[Market, str]] = MappingProxyType(
    {Market.KOSPI: "0", Market.KOSDAQ: "10"}
)
MARKET_CODE_ETF: Final = "8"
HOLDINGS_VENUE: Final = "KRX"
OPEN_ALL: Final = "0"
OPEN_BY_SYMBOL: Final = "1"
QUERY_VENUE_ALT: Final = "1"  # QUERY_VENUE_CODE의 대체 값(탐침 P7이 제안할 때만 쓴다)
# ORDER_MARKET_PRICE_VALUE의 선택지 → 단가 칸에 넣을 글. None이면 키 자체를 넣지 않는다.
MARKET_PRICE_LITERALS: Final[Mapping[str, str | None]] = MappingProxyType(
    {"empty": "", "omit": None, "zero": "0"}
)
# 다른 거래소로 나가는 주문을 설정 단계에서 막는다(W-5).
ORDER_VENUE_FORBIDDEN: Final = frozenset({"NXT", "SOR"})

# 받은 종목 코드에만 붙어 있는 표기: 계좌 TR의 접두 한 글자(종류), 시세 TR의 거래소 접미.
SYMBOL_PREFIX_STOCK: Final = "A"
SYMBOL_PREFIX_ELW: Final = "J"
SYMBOL_PREFIX_ETN: Final = "Q"
SYMBOL_SUFFIX_NXT: Final = "_NX"
SYMBOL_SUFFIX_UNIFIED: Final = "_AL"
# 1번 그룹 = 접두, 2번 = 6자 원 코드, 3번 = 접미. 원 코드 안의 글자는 지우지 않는다("0015B0").
RE_SYMBOL: Final = re.compile(
    f"([{SYMBOL_PREFIX_STOCK}{SYMBOL_PREFIX_ELW}{SYMBOL_PREFIX_ETN}])?([0-9A-Z]{{6}})"
    f"({SYMBOL_SUFFIX_NXT}|{SYMBOL_SUFFIX_UNIFIED})?"
)

# --------------------------------------------------------------------------- TR 표

API_TOKEN_ISSUE: Final = "au10001"
API_TOKEN_REVOKE: Final = "au10002"
API_QUOTE: Final = "ka10001"
API_BOOK: Final = "ka10004"
API_MINUTE_BARS: Final = "ka10080"
API_DAILY_BARS: Final = "ka10081"
API_INSTRUMENTS: Final = "ka10099"
API_ORDER_BUY: Final = "kt10000"
API_ORDER_SELL: Final = "kt10001"
API_ORDER_CANCEL: Final = "kt10003"
API_CASH: Final = "kt00001"
API_HOLDINGS: Final = "kt00018"
API_OPEN_ORDERS: Final = "ka10075"
API_FILLS_TODAY: Final = "ka10076"
API_ORDER_HISTORY: Final = "kt00007"
API_ACCOUNT_ID: Final = "ka00001"

_PROBE_SYMBOL_ONLY: Final[Mapping[str, str]] = MappingProxyType({"symbol": PROBE_SYMBOL})
_PROBE_NOTHING: Final[Mapping[str, str]] = MappingProxyType({})

# 분봉과 일봉이 같은 키를 쓴다.
_BAR_VALUES: Final = (
    F("close", ("cur_prc",), Kind.PRICE, required=True),
    F("open", ("open_pric",), Kind.PRICE, required=True),
    F("high", ("high_pric",), Kind.PRICE, required=True),
    F("low", ("low_pric",), Kind.PRICE, required=True),
    F("volume", ("trde_qty",), Kind.QTY, required=True),
)

# 매수와 매도는 본문이 같고 api-id만 다르다.
_ORDER_REQUEST: Final = (
    Req("dmst_stex_tp", "venue", switch="ORDER_VENUE"),
    Req("stk_cd", "symbol"),
    Req("ord_qty", "qty"),
    Req("ord_uv", "limit_price", switch="ORDER_MARKET_PRICE_VALUE"),  # 시장가일 때만 스위치 값
    # 지정가 코드와 시장가 코드 두 스위치가 정한다(칸이 하나라 지정가 쪽 이름만 적는다).
    Req("trde_tp", "order_type", switch="ORDER_TYPE_CODE_LIMIT"),
    Req("cond_uv", "condition_price", fixed=""),
)
_ORDER_ACK: Final = (
    # 없으면 WireContractError가 아니라 BrokerAmbiguous로 다룬다(접수됐는지 알 수 없다, W-3).
    F("order_no", ("ord_no",), Kind.ORDER_NO, required=True),
    F("venue", ("dmst_stex_tp",), Kind.TEXT),
)

_TRS: Final = (
    TrSpec(
        API_TOKEN_ISSUE,
        PATH_TOKEN,
        CallLane.AUTH,
        "ensure_session",
        request=(
            Req("grant_type", "grant_type", fixed="client_credentials"),
            Req("appkey", "app_key"),
            Req("secretkey", "secret_key"),
        ),
        scalars=(
            F("token", ("token",), Kind.TEXT, required=True),
            F("expires_at", ("expires_dt",), Kind.DATETIME, required=True),
            F("token_type", ("token_type",), Kind.TEXT),
        ),
        confidence="C",
        probe="P1",
    ),
    TrSpec(
        API_TOKEN_REVOKE,
        PATH_REVOKE,
        CallLane.AUTH,
        "ensure_session",  # 부르는 것은 doctor P2뿐이다. 종료 때도 폐기하지 않는다
        request=(
            Req("appkey", "app_key"),
            Req("secretkey", "secret_key"),
            Req("token", "token"),
        ),
        confidence="V",
        probe="P2",
    ),
    TrSpec(
        API_QUOTE,
        PATH_STKINFO,
        CallLane.QUOTE,
        "get_quote",
        request=(Req("stk_cd", "symbol"),),
        scalars=(
            F("price", ("cur_prc",), Kind.PRICE, required=True),
            F("symbol", ("stk_cd",), Kind.CODE),
            F("base_price", ("base_pric",), Kind.PRICE),
            F("change", ("pred_pre",), Kind.AMOUNT),
            F("change_pct", ("flu_rt",), Kind.RATE),
            F("volume", ("trde_qty",), Kind.QTY),
            F("upper_limit", ("upl_pric",), Kind.PRICE),
            F("lower_limit", ("lst_pric",), Kind.PRICE),  # 이름과 달리 하한가다
        ),
        probe_request=_PROBE_SYMBOL_ONLY,
        probe="P4",
    ),
    TrSpec(
        API_BOOK,
        PATH_MRKCOND,
        CallLane.QUOTE,
        "get_book",
        request=(Req("stk_cd", "symbol"),),
        scalars=(
            F("ask1", ("sel_fpr_bid",), Kind.PRICE, required=True),
            F("ask1_qty", ("sel_fpr_req",), Kind.QTY, required=True),
            F("bid1", ("buy_fpr_bid",), Kind.PRICE, required=True),
            F("bid1_qty", ("buy_fpr_req",), Kind.QTY, required=True),
            F("book_time", ("bid_req_base_tm",), Kind.TIME),
        ),
        probe_request=_PROBE_SYMBOL_ONLY,
        confidence="V",
        probe="P4",
    ),
    TrSpec(
        API_MINUTE_BARS,
        PATH_CHART,
        CallLane.QUOTE,
        "get_minute_bars",
        request=(
            Req("stk_cd", "symbol"),
            Req("tic_scope", "minute_unit", fixed="1"),
            Req("upd_stkpc_tp", "adjusted", fixed="1"),
        ),
        list_key="stk_min_pole_chart_qry",  # 최신이 먼저 온다
        rows=(F("bar_time", ("cntr_tm",), Kind.DATETIME, required=True), *_BAR_VALUES),
        row_identity=("bar_time",),
        extra_top=("stk_cd",),
        paged=True,
        max_pages=5,
        complete_required=False,
        probe_request=_PROBE_SYMBOL_ONLY,
        confidence="V",
        probe="P4",
    ),
    TrSpec(
        API_DAILY_BARS,
        PATH_CHART,
        CallLane.QUOTE,
        "get_daily_bars",
        request=(
            Req("stk_cd", "symbol"),
            Req("base_dt", "base_date"),
            Req("upd_stkpc_tp", "adjusted", fixed="1"),
        ),
        list_key="stk_dt_pole_chart_qry",  # 최신이 먼저 온다
        rows=(
            F("bar_date", ("dt",), Kind.DATE, required=True),
            *_BAR_VALUES,
            F("turnover_mn", ("trde_prica",), Kind.AMOUNT),  # 단위가 백만 원이다
        ),
        row_identity=("bar_date",),
        extra_top=("stk_cd",),
        paged=True,
        max_pages=5,
        complete_required=False,
        probe_request=MappingProxyType({"symbol": PROBE_SYMBOL, "base_date": PROBE_TODAY}),
        confidence="V",
        probe="P4",
    ),
    TrSpec(
        API_INSTRUMENTS,
        PATH_STKINFO,
        CallLane.QUOTE,
        "list_instruments",
        request=(Req("mrkt_tp", "market_code"),),
        list_key="list",
        rows=(
            F("symbol", ("code",), Kind.CODE, required=True),
            F("name", ("name",), Kind.TEXT, required=True),
            F("prev_close", ("lastPrice",), Kind.PRICE),
            F("audit", ("auditInfo",), Kind.TEXT),
            F("state", ("state",), Kind.TEXT),
            F("warning", ("orderWarning",), Kind.TEXT),
            F("listed_on", ("regDay",), Kind.DATE),
        ),
        row_identity=("symbol",),
        paged=True,
        max_pages=60,
        probe_request=MappingProxyType({"market_code": MARKET_CODE[Market.KOSPI]}),
        probe="P4,P5",
    ),
    TrSpec(
        API_ORDER_BUY,
        PATH_ORDER,
        CallLane.ORDER,
        "place_order",
        request=_ORDER_REQUEST,
        scalars=_ORDER_ACK,
        confidence="V",
        probe="P7",
    ),
    TrSpec(
        API_ORDER_SELL,
        PATH_ORDER,
        CallLane.ORDER,
        "place_order",
        request=_ORDER_REQUEST,
        scalars=_ORDER_ACK,
        confidence="V",
        probe="P7",
    ),
    TrSpec(
        API_ORDER_CANCEL,
        PATH_ORDER,
        CallLane.ORDER,
        "cancel_order",
        request=(
            Req("dmst_stex_tp", "venue", switch="ORDER_VENUE"),
            Req("orig_ord_no", "orig_broker_order_no"),
            Req("stk_cd", "symbol"),
            Req("cncl_qty", "qty", switch="CANCEL_ALL_QTY_VALUE"),  # 잔량 전부일 때만
        ),
        scalars=(
            F("order_no", ("ord_no",), Kind.ORDER_NO, required=True),  # 취소 접수 번호
            F("orig_order_no", ("base_orig_ord_no", "orig_ord_no"), Kind.PARENT_NO),
            F("canceled_qty", ("cncl_qty",), Kind.QTY),
        ),
        confidence="V",
        probe="P7",
    ),
    TrSpec(
        API_CASH,
        PATH_ACCOUNT,
        CallLane.ACCOUNT,
        "get_cash",
        request=(Req("qry_tp", "query_type", fixed="3"),),
        scalars=(
            F("deposit", ("entr",), Kind.AMOUNT, required=True),
            F("orderable", ("ord_alow_amt",), Kind.AMOUNT, required=True),
            F("orderable_cash_only", ("100stk_ord_alow_amt",), Kind.AMOUNT, required=True),
            F("d2_estimated", ("d2_entra",), Kind.AMOUNT),
            F("unsettled_debt", ("ch_uncla",), Kind.AMOUNT),
        ),
        probe_request=_PROBE_NOTHING,
        confidence="V",
        probe="P4",
    ),
    TrSpec(
        API_HOLDINGS,
        PATH_ACCOUNT,
        CallLane.ACCOUNT,
        "get_holdings",
        request=(
            Req("qry_tp", "query_type", fixed="1"),
            Req("dmst_stex_tp", "venue", fixed=HOLDINGS_VENUE),
        ),
        scalars=(
            F("total_eval", ("tot_evlt_amt",), Kind.AMOUNT),
            F("total_purchase", ("tot_pur_amt",), Kind.AMOUNT),
        ),
        list_key="acnt_evlt_remn_indv_tot",
        rows=(
            F("symbol", ("stk_cd",), Kind.CODE, required=True),  # 접두 문자가 붙어 온다
            F("name", ("stk_nm",), Kind.TEXT),
            F("qty", ("rmnd_qty",), Kind.QTY, required=True),
            F("sellable_qty", ("trde_able_qty",), Kind.QTY, required=True),
            F("avg_cost", ("pur_pric",), Kind.RATE, required=True),  # 소수일 수 있다
            F("eval_price", ("cur_prc",), Kind.PRICE),
        ),
        row_marker="symbol",
        row_identity=("symbol",),
        extra_top=(
            "tot_evlt_pl",
            "tot_prft_rt",
            "prsm_dpst_aset_amt",
            "tot_loan_amt",
            "tot_crd_loan_amt",
            "tot_crd_ls_amt",
        ),
        paged=True,
        max_pages=10,
        probe_request=_PROBE_NOTHING,
        confidence="V",
        probe="P4",
    ),
    TrSpec(
        API_OPEN_ORDERS,
        PATH_ACCOUNT,
        CallLane.ACCOUNT,
        "list_open_orders",
        request=(
            Req("all_stk_tp", "scope"),  # OPEN_ALL 또는 OPEN_BY_SYMBOL
            Req("trde_tp", "side_filter", fixed="0"),  # 주문 유형 코드와 이름만 같다
            Req("stk_cd", "symbol"),  # 전 종목이면 빈 문자열
            Req("stex_tp", "query_venue", switch="QUERY_VENUE_CODE"),
        ),
        list_key="oso",
        rows=(
            F("order_no", ("ord_no",), Kind.ORDER_NO, required=True),
            F("orig_order_no", ("orig_ord_no",), Kind.PARENT_NO),
            F("symbol", ("stk_cd",), Kind.CODE, required=True),
            F("qty", ("ord_qty",), Kind.QTY, required=True),
            F("remaining_qty", ("oso_qty",), Kind.QTY, required=True),
            F("price", ("ord_pric",), Kind.PRICE),
            F("side_text", ("io_tp_nm",), Kind.TEXT),
            F("order_time", ("tm",), Kind.TIME),
            F("filled_amount", ("cntr_tot_amt",), Kind.AMOUNT),
        ),
        row_marker="order_no",
        row_identity=("order_no",),
        paged=True,
        max_pages=5,
        probe_request=MappingProxyType({"scope": OPEN_ALL, "symbol": ""}),
        confidence="C",
        probe="P4",
    ),
    TrSpec(
        # 언제나 전 종목이다. 미체결 조회와 비슷해 보여도 키 이름이 다르다.
        API_FILLS_TODAY,
        PATH_ACCOUNT,
        CallLane.ACCOUNT,
        "list_fills_today",
        request=(
            Req("stk_cd", "symbol", fixed=""),
            Req("qry_tp", "query_type", fixed="0"),
            Req("sell_tp", "side_filter", fixed="0"),
            Req("ord_no", "order_no", fixed=""),
            Req("stex_tp", "query_venue", switch="QUERY_VENUE_CODE"),
        ),
        list_key="cntr",
        rows=(
            F("order_no", ("ord_no",), Kind.ORDER_NO, required=True),
            F("symbol", ("stk_cd",), Kind.CODE, required=True),
            F("filled_qty", ("cntr_qty",), Kind.QTY, required=True),
            # 실제 키는 FILLS_PRICE_KEYS가 정한다(codec.extract가 바꿔 읽는다). 체결량 > 0인
            # 행에서만 필수라 여기서는 선택이고, 그 판정은 parse_fills가 한다.
            F("fill_price", ("cntr_pric", "cntr_uv"), Kind.PRICE),
            F("order_qty", ("ord_qty",), Kind.QTY),
            F("remaining_qty", ("oso_qty",), Kind.QTY),
            F("side_text", ("io_tp_nm",), Kind.TEXT),
            F("fee", ("tdy_trde_cmsn",), Kind.AMOUNT),
            F("tax", ("tdy_trde_tax",), Kind.AMOUNT),
            F("orig_order_no", ("orig_ord_no",), Kind.PARENT_NO),
        ),
        row_marker="order_no",
        # row_identity 없음: 한 주문이 여러 체결 행으로 온다. 주문번호로 묶어 합산한다.
        paged=True,
        max_pages=10,
        probe_request=_PROBE_NOTHING,
        confidence="C",
        probe="P7",
    ),
    TrSpec(
        API_ORDER_HISTORY,
        PATH_ACCOUNT,
        CallLane.ACCOUNT,
        "list_order_history",
        request=(
            Req("ord_dt", "trade_date"),
            Req("qry_tp", "query_type", fixed="1"),
            Req("stk_bond_tp", "asset_filter", fixed="0"),
            Req("sell_tp", "side_filter", fixed="0"),
            Req("stk_cd", "symbol", fixed=""),
            Req("fr_ord_no", "from_order_no", fixed=""),
            Req("dmst_stex_tp", "venue", fixed="%"),
        ),
        list_key="acnt_ord_cntr_prps_dtl",
        rows=(
            F("order_no", ("ord_no",), Kind.ORDER_NO, required=True),
            F("symbol", ("stk_cd",), Kind.CODE, required=True),  # 접두 문자가 붙어 온다
            F("qty", ("ord_qty",), Kind.QTY, required=True),
            F("remaining_qty", ("ord_remnq",), Kind.QTY, required=True),
            F("filled_qty", ("cntr_qty",), Kind.QTY, required=True),
            F("price", ("ord_uv",), Kind.PRICE),
            F("fill_price", ("cntr_uv",), Kind.PRICE),
            F("orig_order_no", ("ori_ord",), Kind.PARENT_NO),
            F("side_text", ("io_tp_nm",), Kind.TEXT),
            F("change_text", ("mdfy_cncl",), Kind.TEXT),
            F("order_time", ("ord_tm",), Kind.TIME),
        ),
        row_marker="order_no",
        row_identity=("order_no",),
        paged=True,
        max_pages=10,
        probe_request=MappingProxyType({"trade_date": PROBE_TODAY}),
        probe="P7",
    ),
    TrSpec(
        API_ACCOUNT_ID,
        PATH_ACCOUNT,
        CallLane.ACCOUNT,
        "account_identity",
        request=(),
        scalars=(F("account_no", ("acctNo",), Kind.TEXT, required=True),),
        log_response=False,  # 본문이 계좌번호 원문이다
        probe_request=_PROBE_NOTHING,
        probe="P3",
    ),
)
TR: Final[Mapping[str, TrSpec]] = MappingProxyType({tr.api_id: tr for tr in _TRS})

# 주문 전송이 허용하는 TR의 전부(W-5 화이트리스트).
ORDER_API_IDS: Final = frozenset({API_ORDER_BUY, API_ORDER_SELL, API_ORDER_CANCEL})
LANE_OF: Final[Mapping[str, CallLane]] = MappingProxyType(
    {api_id: tr.lane for api_id, tr in TR.items()}
)

# --------------------------------------------------------------------------- 종목 표시 어휘

# audit·state는 부분 문자열로 견주고 표의 순서대로 먼저 맞는 것을 쓴다. 어느 표에도 맞지 않는 값은
# InstrumentFlag.OTHER다(진입 금지 쪽으로 닫힌다).
AUDIT_NORMAL: Final = "정상"
AUDIT_FLAGS: Final[Mapping[str, InstrumentFlag]] = MappingProxyType(
    {
        "투자주의": InstrumentFlag.INVESTMENT_CAUTION,
        "투자경고": InstrumentFlag.INVESTMENT_WARNING,
        "투자위험": InstrumentFlag.INVESTMENT_RISK,
    }
)
# 한 자리 코드표다. 반드시 **값 전체**로 견준다: 부분 문자열로 보면 모르는 코드 "10"이 "0"에 맞아
# 표시 없음(진입 허용)으로 읽힌다. None = 표시 없음.
WARNING_FLAGS: Final[Mapping[str, InstrumentFlag | None]] = MappingProxyType(
    {
        "0": None,
        "1": InstrumentFlag.INVESTMENT_CAUTION,
        "2": InstrumentFlag.LIQUIDATION,
        "3": InstrumentFlag.OVERHEATED,
        "4": InstrumentFlag.INVESTMENT_RISK,
        "5": InstrumentFlag.INVESTMENT_WARNING,
    }
)
STATE_SEPARATOR: Final = "|"
STATE_FLAGS: Final[Mapping[str, InstrumentFlag]] = MappingProxyType(
    {
        "관리종목": InstrumentFlag.ADMINISTRATIVE,
        "거래정지": InstrumentFlag.TRADING_HALT,
        "정리매매": InstrumentFlag.LIQUIDATION,
        "불성실": InstrumentFlag.UNFAITHFUL_DISCLOSURE,
        "단기과열": InstrumentFlag.OVERHEATED,
        **AUDIT_FLAGS,
        "증거금100": InstrumentFlag.CREDIT_RESTRICTED,
    }
)
STATE_IGNORED: Final = ("증거금", "담보대출", "신용가능")  # 표시가 아니다. STATE_FLAGS 다음에 본다
NAME_SPAC: Final = "스팩"
NAME_ETN: Final = "ETN"

# --------------------------------------------------------------------------- 스위치 등록부

SWITCH_ENV_PREFIX: Final = "KIWOOM_WIRE_"  # 운영자가 .env에서 찾는 이름(오류 문구용)

_SWITCHES: Final = (
    SwitchSpec("AUTH_SEND_API_ID_HEADER", "bool", False, probe="P1"),
    SwitchSpec("AUTH_REQUIRE_RETURN_CODE", "bool", False, probe="P1"),
    SwitchSpec("TOKEN_EXPIRES_TZ", "choice", "KST", ("KST", "UTC"), probe="P1"),
    SwitchSpec("TOKEN_MIN_ISSUE_INTERVAL_S", "int", 600),
    SwitchSpec(
        "EXPIRED_TOKEN_SIGNALS",
        "list",
        ("body_code", "top_code", "http_401"),
        ("body_code", "top_code", "http_401"),
        probe="P11",
    ),
    SwitchSpec("PAGING_FIRST_REQUEST", "choice", "send_n", ("send_n", "omit"), probe="P5"),
    SwitchSpec("SEND_ACCOUNT_NO", "bool", False, probe="P3,P4"),
    SwitchSpec("ACCOUNT_GUARD", "bool", True, probe="P3"),
    SwitchSpec("ORDER_VENUE", "str", "KRX", probe="P7"),
    SwitchSpec("ORDER_TYPE_CODE_LIMIT", "str", "0", probe="P7"),
    SwitchSpec("ORDER_TYPE_CODE_MARKET", "str", "3", probe="P7"),
    SwitchSpec(
        "ORDER_MARKET_PRICE_VALUE",
        "choice",
        "empty",
        tuple(MARKET_PRICE_LITERALS),
        probe="P8",
    ),
    SwitchSpec("CANCEL_ALL_QTY_VALUE", "str", "0", probe="P7"),
    SwitchSpec("ORDERS_RESEND_AFTER_REAUTH", "bool", True),
    SwitchSpec("ORDERS_RESEND_ON_RATE_LIMIT", "bool", False, probe="P9"),
    SwitchSpec(
        "OPEN_ORDERS_SHAPE",
        "choice",
        "all_symbols",
        ("all_symbols", "by_symbol"),
        probe="P4",
    ),
    SwitchSpec("QUERY_VENUE_CODE", "str", "0", probe="P4"),
    SwitchSpec("FILLS_PRICE_KEYS", "list", ("cntr_pric", "cntr_uv"), probe="P7"),
    SwitchSpec("PRICE_ABS", "bool", True, probe="P4"),
    SwitchSpec("QUERY_BUSY_RETRY", "bool", True, probe="P6"),
    SwitchSpec(
        "WS_ACCOUNT_REG_ITEM",
        "choice",
        "empty_list",
        ("empty_list", "blank_string"),
        probe="P10",
    ),
    SwitchSpec("WS_SESSION_INFO_SEPARATE_REG", "bool", True, probe="P10"),
    SwitchSpec("WS_MAX_SYMBOLS", "int", 100, probe="P10"),
    SwitchSpec("WS_USE_BOOK_STREAM", "bool", True, probe="P10"),
    SwitchSpec(
        "WS_FILL_QTY_SOURCE",
        "choice",
        "crosscheck",
        ("crosscheck", "cumulative_only"),
        probe="P7",
    ),
    SwitchSpec("WS_WATCHDOG_S", "int", 60, probe="P10"),
    SwitchSpec("WS_CONTROL_SPACING_MS", "int", 300, probe="P10"),
    SwitchSpec("LIMIT_MOCK_PER_TR_MS", "int", 1100, probe="P6"),
    SwitchSpec("LIMIT_PROD_ACCOUNT_MS", "int", 1100),
    SwitchSpec("LIMIT_PROD_QUOTE_MS", "int", 350),
    SwitchSpec("LIMIT_PROD_ORDER_MS", "int", 220),
    SwitchSpec("LIMIT_GLOBAL_MS", "int", 200, probe="P6"),
    SwitchSpec("LIMIT_OVERRIDES", "json", MappingProxyType({})),
)
WIRE_SWITCHES: Final[Mapping[str, SwitchSpec]] = MappingProxyType(
    {switch.name: switch for switch in _SWITCHES}
)


def resolve_wire(env: KiwoomEnv, overrides: Mapping[str, object]) -> WireConfig:
    """기본값 위에 운영자 값(`TraderSettings.wire_switch_overrides()`)을 덮는다.

    잘못된 값은 기본값으로 되돌리지 않고 거부한다. 스위치는 탐침이 틀렸다고 밝힌 가정을 고치는
    손잡이라, 조용히 무시되면 고쳤다고 믿은 채 틀린 요청을 보내게 된다. 문제는 전부 모아 한 번에
    알리고 문구에는 이름과 이유만 싣는다(값은 싣지 않는다).

    `env`는 값에 영향이 없다: 부록 B.1의 기본값은 환경마다 다르지 않고, 환경 차이가 있는 한도는
    `base_intervals_ms`가 정한다.

    Raises:
        ConfigError: 모르는 이름, kind·choices 위반(빈 문자열 포함), int가 0 이하, 막아 둔 거래소,
            두 주문 유형 코드가 같음, LIMIT_OVERRIDES의 값이 양의 정수가 아니거나 limiter가 다루지
            않는 TR.
    """
    values: dict[str, Any] = {name: switch.default for name, switch in WIRE_SWITCHES.items()}
    problems: list[str] = []
    for name, raw in overrides.items():
        switch = WIRE_SWITCHES.get(name)
        if switch is None:
            problems.append(f"{SWITCH_ENV_PREFIX}{name}: 없는 와이어 스위치다")
            continue
        value: object = raw
        problem: str | None = None
        match switch.kind:
            case "bool":
                if not isinstance(raw, bool):
                    problem = "참/거짓이어야 한다"
            case "int":
                if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
                    problem = "1 이상의 정수여야 한다"
            case "str":
                value = raw.strip() if isinstance(raw, str) else ""
                if not value:
                    problem = "비어 있지 않은 문자열이어야 한다"
            case "choice":
                if raw not in switch.choices:
                    problem = f"{'|'.join(switch.choices)} 가운데 하나여야 한다"
            case "list":
                value = tuple(raw) if isinstance(raw, list | tuple) else None
                if value is None or not all(
                    isinstance(v, str) and v and v == v.strip() for v in value
                ):
                    problem = "앞뒤 공백 없는 문자열의 목록이어야 한다"
                elif switch.choices and not set(value) <= set(switch.choices):
                    problem = f"{'|'.join(switch.choices)}만 담을 수 있다"
                elif not switch.choices and not value:
                    problem = "하나 이상 있어야 한다"
            case "json":
                value = MappingProxyType(dict(raw)) if isinstance(raw, Mapping) else None
                if value is None or any(
                    isinstance(v, bool) or not isinstance(v, int) or v <= 0 for v in value.values()
                ):
                    problem = "TR 식별자 → 1 이상의 정수(ms)인 객체여야 한다"
                elif any(LANE_OF.get(k, CallLane.AUTH) is CallLane.AUTH for k in value):
                    # 오타가 난 덮어쓰기는 아무 효과 없이 지나가므로 여기서 잡는다.
                    problem = "간격을 조절할 수 없는 TR 식별자가 있다(부록 B.2의 시세·주문·계좌만)"
        if problem is None:
            values[name] = value
        else:
            problems.append(f"{SWITCH_ENV_PREFIX}{name}: {problem}")
    if values["ORDER_VENUE"].upper() in ORDER_VENUE_FORBIDDEN:
        problems.append(f"{SWITCH_ENV_PREFIX}ORDER_VENUE: 주문을 보내지 않기로 한 거래소다")
    # "3"과 "03"은 한 코드의 두 표기다. 한쪽만 고치다 같은 코드가 되면 지정가가 시장가로 나간다.
    if values["ORDER_TYPE_CODE_LIMIT"].lstrip("0") == values["ORDER_TYPE_CODE_MARKET"].lstrip("0"):
        problems.append(
            f"{SWITCH_ENV_PREFIX}ORDER_TYPE_CODE_LIMIT: 시장가 코드와 달라야 한다"
            f"({SWITCH_ENV_PREFIX}ORDER_TYPE_CODE_MARKET)"
        )
    if problems:
        raise ConfigError(problems=problems)
    return WireConfig(**{name.lower(): value for name, value in values.items()})


def wire_switch_values(wire: WireConfig) -> dict[str, JsonPlain]:
    """kv `broker/wire_switches`에 쓸 {스위치 이름: 값}. 33개 전부이고 list는 JSON 배열이 된다."""
    plain: dict[str, JsonPlain] = {}
    for name in WIRE_SWITCHES:
        value = getattr(wire, name.lower())
        if isinstance(value, tuple):
            value = list(value)
        elif isinstance(value, Mapping):
            value = dict(value)
        plain[name] = value
    return plain


# --------------------------------------------------------------------------- 한도


def base_intervals_ms(env: KiwoomEnv, wire: WireConfig) -> dict[str, int]:
    """api-id → 기본 최소 간격(ms). AUTH 차선은 limiter 밖(발급 간격이 따로 있다)이라 넣지 않는다.

    모의와 시뮬레이터는 모든 TR이 한 값이고, 실전은 차선마다 다르다.
    """
    if env is KiwoomEnv.PROD:
        by_lane = {
            CallLane.QUOTE: wire.limit_prod_quote_ms,
            CallLane.ACCOUNT: wire.limit_prod_account_ms,
            CallLane.ORDER: wire.limit_prod_order_ms,
        }
    else:
        by_lane = dict.fromkeys(
            (CallLane.QUOTE, CallLane.ACCOUNT, CallLane.ORDER), wire.limit_mock_per_tr_ms
        )
    return {
        api_id: wire.limit_overrides.get(api_id, by_lane[lane])
        for api_id, lane in LANE_OF.items()
        if lane in by_lane
    }


# --------------------------------------------------------------------------- 응답 코드

REAUTH_CODES: Final = frozenset({"8005", "8031", "8103"})  # 재발급 뒤 한 번 다시 해 볼 수 있다
# 자격 증명·IP·환경 불일치. 다시 발급하면 잠길 수 있어 발급을 멈춘다.
FATAL_AUTH_CODES: Final = frozenset({"8001", "8002", "8010", "8030", "8050", "8052"})
RATE_CODES: Final = frozenset({"1700", "1701", "1702"})
RATE_GLOBAL_CODES: Final = frozenset({"1701"})  # 그중 전체 한도
BUSY_CODES: Final = frozenset({"1687"})  # 일시적 과부하(잠정)
UNEXPECTED_CODES: Final = frozenset({"1999"})  # 서버의 예기치 못한 오류. 처리됐는지 알 수 없다
CLIENT_BUG_CODES: Final = frozenset(  # 우리 요청의 결함
    {"1501", "1504", "1505", "1511", "1512", "1513", "1514", "1515", "1516", "1517"}
)
AUTH_HEADER_HINT_CODES: Final = frozenset({"1501", "1512"})  # 발급에 H_API_ID가 필요하다(P1)
MISSING_INPUT_CODES: Final = frozenset({"1511"})  # 필수 입력 누락(P3·P4의 제안 근거)
SYMBOL_REJECT_CODES: Final = frozenset({"1901", "1902", "1903", "RC4007"})  # 종목 자체가 사유
UNSUPPORTED_CODES: Final = frozenset({"8104", "8200", "1505"})  # 이 환경·계좌에서 못 쓰는 TR

HTTP_UNAUTHORIZED: Final = 401
HTTP_TOO_MANY: Final = 429

RE_GATEWAY_CODE: Final = re.compile(r"\[(\d{4})(?::|\])")  # "[8005:…]", "[2000](…)"
RE_BUSINESS_CODE: Final = re.compile(r"\(([A-Z]{0,2}\d{4,6}):([^)]*)\)")  # "(RC4058:…)"
RE_WS_CODE: Final = re.compile(r"CODE=(\d{4,6})")
RE_QUOTA_N: Final = re.compile(r"유량\s*=\s*(\d+)")
RE_QUOTA_API: Final = re.compile(r"API\s*ID\s*=\s*([A-Za-z0-9]+)")

# 방향·동작 낱말. 부분 문자열로만 견준다("현금매수", "매도취소" 같은 글로 온다).
WORD_BUY: Final = "매수"
WORD_SELL: Final = "매도"
WORD_MODIFY: Final = "정정"
WORD_CANCEL: Final = "취소"

# --------------------------------------------------------------------------- WebSocket

K_TRNM: Final = "trnm"
WS_LOGIN: Final = "LOGIN"
WS_PING: Final = "PING"
WS_REG: Final = "REG"
WS_REMOVE: Final = "REMOVE"
WS_REAL: Final = "REAL"
WS_SYSTEM: Final = "SYSTEM"

K_TOKEN: Final = "token"
K_GRP_NO: Final = "grp_no"
K_REFRESH: Final = "refresh"
REFRESH_KEEP: Final = "1"  # 이 값이 아니면 묶음의 기존 등록이 지워진다
K_DATA: Final = "data"
K_ITEM: Final = "item"
K_TYPE: Final = "type"
K_VALUES: Final = "values"
K_CODE: Final = "code"
K_MESSAGE: Final = "message"

# 실시간 타입. 대소문자를 구분한다.
RT_ORDER: Final = "00"
RT_BALANCE: Final = "04"
RT_TICK: Final = "0B"
RT_BOOK: Final = "0D"
RT_SESSION: Final = "0s"
RT_VI: Final = "1h"

GRP_ACCOUNT: Final = "1"
GRP_HOLDINGS: Final = "2"
GRP_WATCH: Final = "3"
GRP_SESSION: Final = "4"
# WS_ACCOUNT_REG_ITEM의 선택지 → 계좌 실시간 등록의 종목 항목.
WS_ACCOUNT_ITEMS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {"empty_list": (), "blank_string": ("",)}
)
WS_SESSION_ITEMS: Final = ("",)

WS_SIDE_SELL: Final = "1"
WS_SIDE_BUY: Final = "2"
WS_REJECT_NONE: Final = ("", "0")  # 거부 사유 칸이 이 값이면 거부가 아니다
WS_STATUS_FILLED: Final = "체결"  # 주문 프레임의 상태 글에 이 낱말이 있어야 체결로 본다

# 논리 이름 → FID. "필수"가 없거나 읽을 수 없으면 그 항목을 버린다.
FID_ORDER: Final[Mapping[str, str]] = MappingProxyType(
    {
        "account": "9201",
        "order_no": "9203",  # 필수
        "symbol": "9001",  # 필수. 접두 문자가 붙어 올 수 있다
        "status_text": "913",
        "order_qty": "900",
        "order_price": "901",
        "remaining_qty": "902",
        "orig_order_no": "904",
        "kind_text": "905",
        "side_code": "907",
        "time": "908",
        "exec_no": "909",
        "exec_price": "910",
        "exec_qty": "911",
        "unit_exec_qty": "915",
        "fee": "938",
        "tax": "939",
        "reject_reason": "919",
    }
)
FID_BALANCE: Final[Mapping[str, str]] = MappingProxyType(
    {
        "account": "9201",
        "symbol": "9001",  # 필수
        "qty": "930",
        "avg_cost": "931",
        "sellable_qty": "933",
    }
)
FID_TICK: Final[Mapping[str, str]] = MappingProxyType(
    {
        "price": "10",  # 필수
        "time": "20",
        "change_pct": "12",
        "cum_volume": "13",
    }
)
FID_BOOK: Final[Mapping[str, str]] = MappingProxyType(
    {
        "ask1": "41",  # 필수
        "bid1": "51",  # 필수
        "ask1_qty": "61",  # 필수
        "bid1_qty": "71",  # 필수
        "time": "21",
    }
)
FID_SESSION: Final[Mapping[str, str]] = MappingProxyType(
    {
        "code": "215",  # 필수
        "time": "20",
    }
)
FID_VI: Final[Mapping[str, str]] = MappingProxyType(
    {
        "symbol": "9001",  # 필수
        "kind": "9068",
        "release_time": "1224",
        "time": "1223",
    }
)

# 장운영 코드 → 단계(참고 값이다. 단계 판정은 달력과 시계가 한다). 시뮬레이터가 단계마다 첫 코드를
# 보내므로 순서에 뜻이 있다.
SESSION_CODE_PHASE: Final[Mapping[str, SessionPhase]] = MappingProxyType(
    {
        "0": SessionPhase.OPENING_AUCTION,
        "3": SessionPhase.CONTINUOUS,
        "2": SessionPhase.CLOSING_AUCTION,
        "4": SessionPhase.POST_CLOSE,
        "8": SessionPhase.POST_CLOSE,
        "9": SessionPhase.POST_CLOSE,
    }
)
# 뜻까지는 몰라도 본 적 있는 코드(한 글자씩, 대소문자 구분). 여기에도 없으면 드리프트로 센다.
SESSION_CODES_KNOWN: Final = frozenset("032489abcdefosPQRSTUV")

# --------------------------------------------------------------------------- W-1 가드의 이름 집합

# 와이어 이름이지만 다른 모듈도 정당하게 쓰는 일반 낱말(`obs/redact.py`의 가림 패턴 등).
_GENERAL_WORDS: Final = frozenset(
    {
        "token",
        "appkey",
        "secretkey",
        "authorization",
        "content-type",
        "grant_type",
        "token_type",
        "client_credentials",
        "KRX",
        "data",
        "item",
        "type",
        "values",
        "refresh",
        "code",
        "message",
        "name",
        "list",
        "state",
    }
)
_BODY_KEYS: Final = frozenset(
    key
    for tr in TR.values()
    for keys in (
        *(field.keys for field in (*tr.scalars, *tr.rows)),
        tuple(req.key for req in tr.request),
        (tr.list_key,) if tr.list_key else (),
        tr.extra_top,
    )
    for key in keys
) | {K_RETURN_CODE, K_RETURN_MSG, K_GRP_NO, K_TRNM}

# `broker/kiwoom/`과 `sim/` 밖의 문자열 리터럴에 있으면 안 되는, 식별력 있는 이름.
ALL_WIRE_NAMES: Final[frozenset[str]] = (
    frozenset(TR)
    | {tr.path for tr in TR.values()}
    | {H_API_ID, H_CONT_YN, H_NEXT_KEY}
    | {key for key in _BODY_KEYS if len(key) >= 6 and "_" in key and key not in _GENERAL_WORDS}
)
# 우연히 겹치기 쉬워 가드에서 뺀 이름(숫자뿐, 5자 이하, 낙타 표기, 한글, 일반 낱말). 문서용이다.
WIRE_NAMES_UNGUARDED: Final[frozenset[str]] = (
    _GENERAL_WORDS
    | _BODY_KEYS
    | {*ACCOUNT_KEYS, H_DATE}
    | {WORD_BUY, WORD_SELL, WORD_MODIFY, WORD_CANCEL, WS_STATUS_FILLED, AUDIT_NORMAL}
    | {*AUDIT_FLAGS, *STATE_FLAGS, *STATE_IGNORED, NAME_SPAC, NAME_ETN}
    | {RT_ORDER, RT_BALANCE, RT_TICK, RT_BOOK, RT_SESSION, RT_VI}
    | (REAUTH_CODES | FATAL_AUTH_CODES | RATE_CODES | BUSY_CODES | UNEXPECTED_CODES)
    | (CLIENT_BUG_CODES | SYMBOL_REJECT_CODES | UNSUPPORTED_CODES)
    | {
        fid
        for table in (FID_ORDER, FID_BALANCE, FID_TICK, FID_BOOK, FID_SESSION, FID_VI)
        for fid in table.values()
    }
) - ALL_WIRE_NAMES

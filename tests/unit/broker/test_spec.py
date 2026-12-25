"""와이어 표(`spec.py`)가 문서와 같은가: TR 16개, 스위치 33개, 한도, 응답 코드, 가드의 이름 집합.

기대값은 전부 broker.md 3절과 아키텍처 부록 B에서 옮겨 적은 글이다. spec으로 계산한 기대값은
옮겨 적다 생긴 실수를 잡지 못한다. 가정이 바뀌면 문서, `spec.py`, 이 파일이 함께 바뀐다.
"""

import dataclasses
import inspect
import json
import re
from pathlib import Path
from typing import Any, get_args, get_type_hints

import pytest

from kiwoom_agent.broker.kiwoom import spec
from kiwoom_agent.broker.kiwoom.spec import F, Req, WireConfig, resolve_wire
from kiwoom_agent.core import settings as st
from kiwoom_agent.core.enums import CallLane, InstrumentFlag, KiwoomEnv, Market, SessionPhase
from kiwoom_agent.core.errors import ConfigError
from kiwoom_agent.core.ports_broker import BrokerPort
from kiwoom_agent.core.settings import TraderSettings

# --------------------------------------------------------------------------- 문서에서 옮겨 적은 표


def _words(text: str) -> set[str]:
    return set(text.split())


QUOTE, ACCOUNT, ORDER, AUTH = CallLane.QUOTE, CallLane.ACCOUNT, CallLane.ORDER, CallLane.AUTH

# api-id → 상수, 경로, 차선, 포트 메서드, 최대 페이지, 신뢰도, 탐침 (부록 B.2, 3.3절)
TR_TABLE = {
    "au10001": ("TOKEN_ISSUE", "/oauth2/token", AUTH, "ensure_session", 1, "C", "P1"),
    "au10002": ("TOKEN_REVOKE", "/oauth2/revoke", AUTH, "ensure_session", 1, "V", "P2"),
    "ka10001": ("QUOTE", "/api/dostk/stkinfo", QUOTE, "get_quote", 1, "R", "P4"),
    "ka10004": ("BOOK", "/api/dostk/mrkcond", QUOTE, "get_book", 1, "V", "P4"),
    "ka10080": ("MINUTE_BARS", "/api/dostk/chart", QUOTE, "get_minute_bars", 5, "V", "P4"),
    "ka10081": ("DAILY_BARS", "/api/dostk/chart", QUOTE, "get_daily_bars", 5, "V", "P4"),
    "ka10099": ("INSTRUMENTS", "/api/dostk/stkinfo", QUOTE, "list_instruments", 60, "R", "P4,P5"),
    "kt10000": ("ORDER_BUY", "/api/dostk/ordr", ORDER, "place_order", 1, "V", "P7"),
    "kt10001": ("ORDER_SELL", "/api/dostk/ordr", ORDER, "place_order", 1, "V", "P7"),
    "kt10003": ("ORDER_CANCEL", "/api/dostk/ordr", ORDER, "cancel_order", 1, "V", "P7"),
    "kt00001": ("CASH", "/api/dostk/acnt", ACCOUNT, "get_cash", 1, "V", "P4"),
    "kt00018": ("HOLDINGS", "/api/dostk/acnt", ACCOUNT, "get_holdings", 10, "V", "P4"),
    "ka10075": ("OPEN_ORDERS", "/api/dostk/acnt", ACCOUNT, "list_open_orders", 5, "C", "P4"),
    "ka10076": ("FILLS_TODAY", "/api/dostk/acnt", ACCOUNT, "list_fills_today", 10, "C", "P7"),
    "kt00007": ("ORDER_HISTORY", "/api/dostk/acnt", ACCOUNT, "list_order_history", 10, "R", "P7"),
    "ka00001": ("ACCOUNT_ID", "/api/dostk/acnt", ACCOUNT, "account_identity", 1, "R", "P3"),
}
CHARTS = {"ka10080", "ka10081"}

# 요청 본문. `논리이름>와이어키`에 `=값`은 고정 값, `=[이름]`은 스위치, 없으면 빌더가 채운다.
# 논리 이름은 문서에 없고 여기서 정했다. 요청 빌더와 시뮬레이터가 이 이름으로 칸을 찾는다.
ORDER_BODY = (
    "venue>dmst_stex_tp=[ORDER_VENUE] symbol>stk_cd qty>ord_qty"
    " limit_price>ord_uv=[ORDER_MARKET_PRICE_VALUE] order_type>trde_tp=[ORDER_TYPE_CODE_LIMIT]"
    " condition_price>cond_uv="
)
REQUESTS = {
    "au10001": "grant_type>grant_type=client_credentials app_key>appkey secret_key>secretkey",
    "au10002": "app_key>appkey secret_key>secretkey token>token",
    "ka10001": "symbol>stk_cd",
    "ka10004": "symbol>stk_cd",
    "ka10080": "symbol>stk_cd minute_unit>tic_scope=1 adjusted>upd_stkpc_tp=1",
    "ka10081": "symbol>stk_cd base_date>base_dt adjusted>upd_stkpc_tp=1",
    "ka10099": "market_code>mrkt_tp",
    "kt10000": ORDER_BODY,
    "kt10001": ORDER_BODY,
    "kt10003": (
        "venue>dmst_stex_tp=[ORDER_VENUE] orig_broker_order_no>orig_ord_no symbol>stk_cd"
        " qty>cncl_qty=[CANCEL_ALL_QTY_VALUE]"
    ),
    "kt00001": "query_type>qry_tp=3",
    "kt00018": "query_type>qry_tp=1 venue>dmst_stex_tp=KRX",
    "ka10075": (
        "scope>all_stk_tp side_filter>trde_tp=0 symbol>stk_cd"
        " query_venue>stex_tp=[QUERY_VENUE_CODE]"
    ),
    "ka10076": (
        "symbol>stk_cd= query_type>qry_tp=0 side_filter>sell_tp=0 order_no>ord_no="
        " query_venue>stex_tp=[QUERY_VENUE_CODE]"
    ),
    "kt00007": (
        "trade_date>ord_dt query_type>qry_tp=1 asset_filter>stk_bond_tp=0 side_filter>sell_tp=0"
        " symbol>stk_cd= from_order_no>fr_ord_no= venue>dmst_stex_tp=%"
    ),
    "ka00001": "",
}

# 응답 필드. `논리이름<와이어키:종류`, `!`는 필수, 키가 여럿이면 `|`로 잇는다(앞이 우선).
BARS = (
    "close!<cur_prc:price open!<open_pric:price high!<high_pric:price low!<low_pric:price"
    " volume!<trde_qty:qty"
)
ORDER_ACK = "order_no!<ord_no:order_no venue<dmst_stex_tp:text"
SCALARS = {
    "au10001": "token!<token:text expires_at!<expires_dt:datetime token_type<token_type:text",
    "ka10001": (
        "price!<cur_prc:price symbol<stk_cd:code base_price<base_pric:price change<pred_pre:amount"
        " change_pct<flu_rt:rate volume<trde_qty:qty upper_limit<upl_pric:price"
        " lower_limit<lst_pric:price"
    ),
    "ka10004": (
        "ask1!<sel_fpr_bid:price ask1_qty!<sel_fpr_req:qty bid1!<buy_fpr_bid:price"
        " bid1_qty!<buy_fpr_req:qty book_time<bid_req_base_tm:time"
    ),
    "kt10000": ORDER_ACK,
    "kt10001": ORDER_ACK,
    "kt10003": (
        "order_no!<ord_no:order_no orig_order_no<base_orig_ord_no|orig_ord_no:parent_no"
        " canceled_qty<cncl_qty:qty"
    ),
    "kt00001": (
        "deposit!<entr:amount orderable!<ord_alow_amt:amount"
        " orderable_cash_only!<100stk_ord_alow_amt:amount d2_estimated<d2_entra:amount"
        " unsettled_debt<ch_uncla:amount"
    ),
    "kt00018": "total_eval<tot_evlt_amt:amount total_purchase<tot_pur_amt:amount",
    "ka00001": "account_no!<acctNo:text",
}
ROWS = {
    "ka10080": f"bar_time!<cntr_tm:datetime {BARS}",
    "ka10081": f"bar_date!<dt:date {BARS} turnover_mn<trde_prica:amount",
    "ka10099": (
        "symbol!<code:code name!<name:text prev_close<lastPrice:price audit<auditInfo:text"
        " state<state:text warning<orderWarning:text listed_on<regDay:date"
    ),
    "kt00018": (
        "symbol!<stk_cd:code name<stk_nm:text qty!<rmnd_qty:qty sellable_qty!<trde_able_qty:qty"
        " avg_cost!<pur_pric:rate eval_price<cur_prc:price"
    ),
    "ka10075": (
        "order_no!<ord_no:order_no orig_order_no<orig_ord_no:parent_no symbol!<stk_cd:code"
        " qty!<ord_qty:qty remaining_qty!<oso_qty:qty price<ord_pric:price"
        " side_text<io_tp_nm:text order_time<tm:time filled_amount<cntr_tot_amt:amount"
    ),
    "ka10076": (
        "order_no!<ord_no:order_no symbol!<stk_cd:code filled_qty!<cntr_qty:qty"
        " fill_price<cntr_pric|cntr_uv:price order_qty<ord_qty:qty remaining_qty<oso_qty:qty"
        " side_text<io_tp_nm:text fee<tdy_trde_cmsn:amount tax<tdy_trde_tax:amount"
        " orig_order_no<orig_ord_no:parent_no"
    ),
    "kt00007": (
        "order_no!<ord_no:order_no symbol!<stk_cd:code qty!<ord_qty:qty"
        " remaining_qty!<ord_remnq:qty filled_qty!<cntr_qty:qty price<ord_uv:price"
        " fill_price<cntr_uv:price orig_order_no<ori_ord:parent_no side_text<io_tp_nm:text"
        " change_text<mdfy_cncl:text order_time<ord_tm:time"
    ),
}
# api-id → 목록 키, 행 표지, 식별, 읽지 않는 최상위 키
LISTS = {
    "ka10080": ("stk_min_pole_chart_qry", None, ("bar_time",), "stk_cd"),
    "ka10081": ("stk_dt_pole_chart_qry", None, ("bar_date",), "stk_cd"),
    "ka10099": ("list", None, ("symbol",), ""),
    "kt00018": (
        "acnt_evlt_remn_indv_tot",
        "symbol",
        ("symbol",),
        "tot_evlt_pl tot_prft_rt prsm_dpst_aset_amt tot_loan_amt tot_crd_loan_amt tot_crd_ls_amt",
    ),
    "ka10075": ("oso", "order_no", ("order_no",), ""),
    "ka10076": ("cntr", "order_no", (), ""),  # 한 주문이 여러 행이라 중복 제거를 하지 않는다
    "kt00007": ("acnt_ord_cntr_prps_dtl", "order_no", ("order_no",), ""),
}

# 이름 → kind, 기본값, 선택지, 탐침 (부록 B.1, 3.4절)
SWITCHES: dict[str, tuple[str, object, tuple[str, ...], str | None]] = {
    "AUTH_SEND_API_ID_HEADER": ("bool", False, (), "P1"),
    "AUTH_REQUIRE_RETURN_CODE": ("bool", False, (), "P1"),
    "TOKEN_EXPIRES_TZ": ("choice", "KST", ("KST", "UTC"), "P1"),
    "TOKEN_MIN_ISSUE_INTERVAL_S": ("int", 600, (), None),
    "EXPIRED_TOKEN_SIGNALS": (
        "list",
        ("body_code", "top_code", "http_401"),
        ("body_code", "top_code", "http_401"),
        "P11",
    ),
    "PAGING_FIRST_REQUEST": ("choice", "send_n", ("send_n", "omit"), "P5"),
    "SEND_ACCOUNT_NO": ("bool", False, (), "P3,P4"),
    "ACCOUNT_GUARD": ("bool", True, (), "P3"),
    "ORDER_VENUE": ("str", "KRX", (), "P7"),
    "ORDER_TYPE_CODE_LIMIT": ("str", "0", (), "P7"),
    "ORDER_TYPE_CODE_MARKET": ("str", "3", (), "P7"),
    "ORDER_MARKET_PRICE_VALUE": ("choice", "empty", ("empty", "omit", "zero"), "P8"),
    "CANCEL_ALL_QTY_VALUE": ("str", "0", (), "P7"),
    "ORDERS_RESEND_AFTER_REAUTH": ("bool", True, (), None),
    "ORDERS_RESEND_ON_RATE_LIMIT": ("bool", False, (), "P9"),
    "OPEN_ORDERS_SHAPE": ("choice", "all_symbols", ("all_symbols", "by_symbol"), "P4"),
    "QUERY_VENUE_CODE": ("str", "0", (), "P4"),
    "FILLS_PRICE_KEYS": ("list", ("cntr_pric", "cntr_uv"), (), "P7"),
    "PRICE_ABS": ("bool", True, (), "P4"),
    "QUERY_BUSY_RETRY": ("bool", True, (), "P6"),
    "WS_ACCOUNT_REG_ITEM": ("choice", "empty_list", ("empty_list", "blank_string"), "P10"),
    "WS_SESSION_INFO_SEPARATE_REG": ("bool", True, (), "P10"),
    "WS_MAX_SYMBOLS": ("int", 100, (), "P10"),
    "WS_USE_BOOK_STREAM": ("bool", True, (), "P10"),
    "WS_FILL_QTY_SOURCE": ("choice", "crosscheck", ("crosscheck", "cumulative_only"), "P7"),
    "WS_WATCHDOG_S": ("int", 60, (), "P10"),
    "WS_CONTROL_SPACING_MS": ("int", 300, (), "P10"),
    "LIMIT_MOCK_PER_TR_MS": ("int", 1100, (), "P6"),
    "LIMIT_PROD_ACCOUNT_MS": ("int", 1100, (), None),
    "LIMIT_PROD_QUOTE_MS": ("int", 350, (), None),
    "LIMIT_PROD_ORDER_MS": ("int", 220, (), None),
    "LIMIT_GLOBAL_MS": ("int", 200, (), "P6"),
    "LIMIT_OVERRIDES": ("json", {}, (), None),
}

# 3.2절, 3.3절의 값, 3.6절, 3.7절
CONSTANTS: dict[str, object] = {
    "REST_BASE_URLS": {
        KiwoomEnv.PROD: "https://api.kiwoom.com",
        KiwoomEnv.MOCK: "https://mockapi.kiwoom.com",
        KiwoomEnv.SIM: "http://127.0.0.1",
    },
    "WS_URLS": {
        KiwoomEnv.PROD: "wss://api.kiwoom.com:10000/api/dostk/websocket",
        KiwoomEnv.MOCK: "wss://mockapi.kiwoom.com:10000/api/dostk/websocket",
        KiwoomEnv.SIM: "ws://127.0.0.1/api/dostk/websocket",
    },
    "H_CONTENT_TYPE": "content-type",
    "CONTENT_TYPE_JSON": "application/json;charset=UTF-8",
    "H_AUTHORIZATION": "authorization",
    "AUTH_SCHEME": "Bearer",
    "H_API_ID": "api-id",
    "H_CONT_YN": "cont-yn",
    "H_NEXT_KEY": "next-key",
    "H_DATE": "date",
    "CONT_YES": "Y",
    "CONT_NO": "N",
    "K_RETURN_CODE": "return_code",
    "K_RETURN_MSG": "return_msg",
    "K_ACCOUNT_NO_REQ": "acc_no",
    "ACCOUNT_KEYS": ("acnt_no", "acctNo", "acc_no"),
    "SENSITIVE_KEYS": ("appkey", "secretkey", "token"),
    "SIM_CREDENTIALS": ("sim-app-key", "sim-app-secret"),
    "PROBE_SYMBOL": "005930",
    "MARKET_CODE": {Market.KOSPI: "0", Market.KOSDAQ: "10"},
    "MARKET_CODE_ETF": "8",
    "HOLDINGS_VENUE": "KRX",
    "OPEN_ALL": "0",
    "OPEN_BY_SYMBOL": "1",
    "QUERY_VENUE_ALT": "1",
    "MARKET_PRICE_LITERALS": {"empty": "", "omit": None, "zero": "0"},
    "ORDER_VENUE_FORBIDDEN": {"NXT", "SOR"},
    "REAUTH_CODES": {"8005", "8031", "8103"},
    "FATAL_AUTH_CODES": {"8001", "8002", "8010", "8030", "8050", "8052"},
    "RATE_CODES": {"1700", "1701", "1702"},
    "RATE_GLOBAL_CODES": {"1701"},
    "BUSY_CODES": {"1687"},
    "UNEXPECTED_CODES": {"1999"},
    "CLIENT_BUG_CODES": _words("1501 1504 1505 1511 1512 1513 1514 1515 1516 1517"),
    "AUTH_HEADER_HINT_CODES": {"1501", "1512"},
    "MISSING_INPUT_CODES": {"1511"},
    "SYMBOL_REJECT_CODES": {"1901", "1902", "1903", "RC4007"},
    "UNSUPPORTED_CODES": {"8104", "8200", "1505"},
    "HTTP_UNAUTHORIZED": 401,
    "HTTP_TOO_MANY": 429,
    "WORD_BUY": "매수",
    "WORD_SELL": "매도",
    "WORD_MODIFY": "정정",
    "WORD_CANCEL": "취소",
    "K_TRNM": "trnm",
    "WS_LOGIN": "LOGIN",
    "WS_PING": "PING",
    "WS_REG": "REG",
    "WS_REMOVE": "REMOVE",
    "WS_REAL": "REAL",
    "WS_SYSTEM": "SYSTEM",
    "K_TOKEN": "token",
    "K_GRP_NO": "grp_no",
    "K_REFRESH": "refresh",
    "REFRESH_KEEP": "1",
    "K_DATA": "data",
    "K_ITEM": "item",
    "K_TYPE": "type",
    "K_VALUES": "values",
    "K_CODE": "code",
    "K_MESSAGE": "message",
    "RT_ORDER": "00",
    "RT_BALANCE": "04",
    "RT_TICK": "0B",
    "RT_BOOK": "0D",
    "RT_SESSION": "0s",
    "RT_VI": "1h",
    "GRP_ACCOUNT": "1",
    "GRP_HOLDINGS": "2",
    "GRP_WATCH": "3",
    "GRP_SESSION": "4",
    "WS_ACCOUNT_ITEMS": {"empty_list": (), "blank_string": ("",)},
    "WS_SESSION_ITEMS": ("",),
    "WS_SIDE_SELL": "1",
    "WS_SIDE_BUY": "2",
    "WS_REJECT_NONE": ("", "0"),
    "WS_STATUS_FILLED": "체결",
    "SESSION_CODE_PHASE": {
        "0": SessionPhase.OPENING_AUCTION,
        "3": SessionPhase.CONTINUOUS,
        "2": SessionPhase.CLOSING_AUCTION,
        "4": SessionPhase.POST_CLOSE,
        "8": SessionPhase.POST_CLOSE,
        "9": SessionPhase.POST_CLOSE,
    },
    "SESSION_CODES_KNOWN": _words("0 3 2 4 8 9 a b c d e f o s P Q R S T U V"),
}
FIDS = {
    "FID_ORDER": (
        "account=9201 order_no=9203 symbol=9001 status_text=913 order_qty=900 order_price=901"
        " remaining_qty=902 orig_order_no=904 kind_text=905 side_code=907 time=908 exec_no=909"
        " exec_price=910 exec_qty=911 unit_exec_qty=915 fee=938 tax=939 reject_reason=919"
    ),
    "FID_BALANCE": "account=9201 symbol=9001 qty=930 avg_cost=931 sellable_qty=933",
    "FID_TICK": "price=10 time=20 change_pct=12 cum_volume=13",
    "FID_BOOK": "ask1=41 bid1=51 ask1_qty=61 bid1_qty=71 time=21",
    "FID_SESSION": "code=215 time=20",
    "FID_VI": "symbol=9001 kind=9068 release_time=1224 time=1223",
}
# 3.8절 3번의 일반 낱말
GENERAL_WORDS = _words(
    "token appkey secretkey authorization content-type grant_type token_type client_credentials"
    " KRX data item type values refresh code message name list state"
)

ALL_TR = pytest.mark.parametrize("api_id", TR_TABLE)
ALL_ENV = pytest.mark.parametrize("env", KiwoomEnv)


def wire_with(**overrides: object) -> WireConfig:
    return resolve_wire(KiwoomEnv.SIM, overrides)


def _show_request(req: Req) -> str:
    assert req.fixed is None or req.switch is None, req.key
    value = f"[{req.switch}]" if req.switch is not None else req.fixed
    return f"{req.name}>{req.key}" + ("" if value is None else f"={value}")


def _show_field(field: F) -> str:
    mark = "!" if field.required else ""
    return f"{field.name}{mark}<{'|'.join(field.keys)}:{field.kind}"


# --------------------------------------------------------------------------- TR 표


def test_tr_table_complete() -> None:
    assert set(spec.TR) == set(TR_TABLE)
    assert len(spec.TR) == 16
    for api_id, (const, path, lane, method, max_pages, confidence, probe) in TR_TABLE.items():
        tr = spec.TR[api_id]
        assert getattr(spec, f"API_{const}") == api_id
        assert (tr.api_id, tr.path, tr.lane, tr.port_method) == (api_id, path, lane, method)
        assert (tr.paged, tr.max_pages) == (max_pages > 1, max_pages), api_id
        assert (tr.confidence, tr.probe) == (confidence, probe), api_id
    assert dict(spec.LANE_OF) == {api_id: row[2] for api_id, row in TR_TABLE.items()}
    assert set(spec.ORDER_API_IDS) == {"kt10000", "kt10001", "kt10003"}


def test_api_constants_are_only_the_sixteen() -> None:
    constants = {name for name in vars(spec) if name.startswith("API_")}
    assert constants == {f"API_{row[0]}" for row in TR_TABLE.values()}


@ALL_TR
def test_request_body_matches_document(api_id: str) -> None:
    assert [_show_request(req) for req in spec.TR[api_id].request] == REQUESTS[api_id].split()


@ALL_TR
def test_response_fields_match_document(api_id: str) -> None:
    tr = spec.TR[api_id]
    assert [_show_field(field) for field in tr.scalars] == SCALARS.get(api_id, "").split()
    assert [_show_field(field) for field in tr.rows] == ROWS.get(api_id, "").split()
    list_key, marker, identity, extra_top = LISTS.get(api_id, (None, None, (), ""))
    assert (tr.list_key, tr.row_marker, tr.row_identity) == (list_key, marker, identity)
    assert tr.extra_top == tuple(extra_top.split())


@ALL_TR
def test_required_fields_have_keys(api_id: str) -> None:
    tr = spec.TR[api_id]
    for fields in (tr.scalars, tr.rows):
        assert all(field.keys and all(field.keys) for field in fields)
        names = [field.name for field in fields]
        assert len(names) == len(set(names)), "같은 논리 이름이 둘이면 뒤의 것이 앞을 덮는다"
    row_names = {field.name for field in tr.rows}
    assert set(tr.row_identity) <= row_names
    assert tr.row_marker is None or tr.row_marker in row_names
    # 행의 모양과 목록 키는 함께 있거나 함께 없다.
    assert (tr.list_key is None) == (not tr.rows)
    assert not tr.paged or tr.list_key is not None


@ALL_TR
def test_request_fields_are_consistent(api_id: str) -> None:
    request = spec.TR[api_id].request
    for attribute in ("key", "name"):
        values = [getattr(req, attribute) for req in request]
        assert len(values) == len(set(values)), attribute
    assert {req.switch for req in request if req.switch} <= set(SWITCHES)


def test_only_charts_may_stop_early() -> None:
    """잔고·주문 목록이 중간에 끊기면 "그런 주문은 없다"가 된다. 덜 읽어도 되는 것은 차트뿐이다."""
    assert {a for a, tr in spec.TR.items() if not tr.complete_required} == CHARTS


def test_only_account_number_response_is_kept_out_of_logs() -> None:
    assert {a for a, tr in spec.TR.items() if not tr.log_response} == {"ka00001"}


def test_port_methods_exist_on_broker_port() -> None:
    assert all(hasattr(BrokerPort, tr.port_method) for tr in spec.TR.values())


def test_no_modify_api() -> None:
    """정정 TR은 상수로도, 주석으로도 두지 않는다. 부를 수 없어야 원주문과 섞이지 않는다."""
    assert len(spec.ORDER_API_IDS) == 3
    assert {a for a, lane in spec.LANE_OF.items() if lane is ORDER} == spec.ORDER_API_IDS
    assert "kt10002" not in Path(spec.__file__).read_text(encoding="utf-8")


@ALL_TR
def test_probe_request_is_a_complete_recipe(api_id: str) -> None:
    """doctor P4가 표만 보고 본문을 만들 수 있다: 고정 값과 스위치 말고 남는 칸이 전부 있다."""
    tr = spec.TR[api_id]
    if tr.lane in (ORDER, AUTH):
        assert tr.probe_request is None  # P1·P2·P7이 따로 다룬다
        return
    assert tr.probe_request is not None
    unfilled = {req.name for req in tr.request if req.fixed is None and req.switch is None}
    assert set(tr.probe_request) == unfilled


def test_probe_request_values() -> None:
    by_symbol = {"symbol": "005930"}
    assert spec.TR["ka10001"].probe_request == by_symbol
    assert spec.TR["ka10004"].probe_request == by_symbol
    assert spec.TR["ka10080"].probe_request == by_symbol
    assert spec.TR["ka10081"].probe_request == by_symbol | {"base_date": spec.PROBE_TODAY}
    assert spec.TR["ka10099"].probe_request == {"market_code": "0"}
    assert spec.TR["ka10075"].probe_request == {"scope": "0", "symbol": ""}
    assert spec.TR["kt00007"].probe_request == {"trade_date": spec.PROBE_TODAY}
    # 표지가 그대로 나가면 서버가 거부할 모양이어야 한다(조용히 틀린 날짜가 되지 않는다).
    assert not spec.PROBE_TODAY.isdigit()


# --------------------------------------------------------------------------- 상수와 어휘


def test_constants_match_document() -> None:
    assert {name: getattr(spec, name) for name in CONSTANTS} == CONSTANTS


@pytest.mark.parametrize("name", FIDS)
def test_fid_tables_match_document(name: str) -> None:
    table: dict[str, str] = getattr(spec, name)
    assert [f"{logical}={fid}" for logical, fid in table.items()] == FIDS[name].split()


def test_first_session_code_of_each_phase() -> None:
    """시뮬레이터가 단계마다 첫 코드를 보내므로 표의 순서도 값이다."""
    first: dict[SessionPhase, str] = {}
    for code, phase in spec.SESSION_CODE_PHASE.items():
        first.setdefault(phase, code)
    assert first == {
        SessionPhase.OPENING_AUCTION: "0",
        SessionPhase.CONTINUOUS: "3",
        SessionPhase.CLOSING_AUCTION: "2",
        SessionPhase.POST_CLOSE: "4",
    }
    assert set(spec.SESSION_CODE_PHASE) <= spec.SESSION_CODES_KNOWN


def test_instrument_flag_vocabulary() -> None:
    audit = [
        ("투자주의", InstrumentFlag.INVESTMENT_CAUTION),
        ("투자경고", InstrumentFlag.INVESTMENT_WARNING),
        ("투자위험", InstrumentFlag.INVESTMENT_RISK),
    ]
    assert spec.AUDIT_NORMAL == "정상"
    assert list(spec.AUDIT_FLAGS.items()) == audit
    assert spec.WARNING_FLAGS == {
        "0": None,
        "1": InstrumentFlag.INVESTMENT_CAUTION,
        "2": InstrumentFlag.LIQUIDATION,
        "3": InstrumentFlag.OVERHEATED,
        "4": InstrumentFlag.INVESTMENT_RISK,
        "5": InstrumentFlag.INVESTMENT_WARNING,
    }
    assert spec.STATE_SEPARATOR == "|"
    assert list(spec.STATE_FLAGS.items()) == [  # 앞에서부터 먼저 맞는 것을 쓰므로 순서도 값이다
        ("관리종목", InstrumentFlag.ADMINISTRATIVE),
        ("거래정지", InstrumentFlag.TRADING_HALT),
        ("정리매매", InstrumentFlag.LIQUIDATION),
        ("불성실", InstrumentFlag.UNFAITHFUL_DISCLOSURE),
        ("단기과열", InstrumentFlag.OVERHEATED),
        *audit,
        ("증거금100", InstrumentFlag.CREDIT_RESTRICTED),
    ]
    assert spec.STATE_IGNORED == ("증거금", "담보대출", "신용가능")
    assert (spec.NAME_SPAC, spec.NAME_ETN) == ("스팩", "ETN")


def test_code_sets_do_not_contradict() -> None:
    # 같은 코드가 "다시 발급하라"와 "발급을 멈춰라"를 함께 뜻할 수 없다.
    assert spec.REAUTH_CODES.isdisjoint(spec.FATAL_AUTH_CODES)
    assert spec.RATE_GLOBAL_CODES <= spec.RATE_CODES
    assert spec.CLIENT_BUG_CODES >= spec.AUTH_HEADER_HINT_CODES | spec.MISSING_INPUT_CODES
    retryable = spec.RATE_CODES | spec.BUSY_CODES
    assert retryable.isdisjoint(spec.CLIENT_BUG_CODES | spec.UNSUPPORTED_CODES)
    # 시뮬레이터가 갈래마다 대표 코드를 하나씩 뽑는다. 비면 그 오류를 흉내 낼 수 없다.
    assert spec.RATE_CODES - spec.RATE_GLOBAL_CODES
    assert spec.UNSUPPORTED_CODES - spec.CLIENT_BUG_CODES
    assert spec.CLIENT_BUG_CODES - spec.MISSING_INPUT_CODES - spec.AUTH_HEADER_HINT_CODES


@pytest.mark.parametrize(
    ("pattern", "message", "groups"),
    [
        (spec.RE_GATEWAY_CODE, "[8005:Token이 유효하지 않습니다]", ("8005",)),
        (spec.RE_GATEWAY_CODE, "[2000](RC4058:모의투자 장종료)", ("2000",)),
        (spec.RE_GATEWAY_CODE, "[28005:다섯 자리]", None),
        (spec.RE_BUSINESS_CODE, "[2000](RC4058:모의투자 장종료)", ("RC4058", "모의투자 장종료")),
        (spec.RE_BUSINESS_CODE, "[2000](571489:문구)", ("571489", "문구")),
        (spec.RE_BUSINESS_CODE, "[2000](사유 없음)", None),
        (spec.RE_WS_CODE, "토큰 인증 실패 CODE=8005", ("8005",)),
        (
            spec.RE_QUOTA_N,
            "[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080]",
            ("5",),
        ),
        (
            spec.RE_QUOTA_API,
            "[1700:허용된 API 요청 개수를 초과하였습니다. 유량=5, API ID=ka10080]",
            ("ka10080",),
        ),
        (spec.RE_QUOTA_API, "유량 = 1, API  ID = ka10027", ("ka10027",)),
    ],
)
def test_message_patterns(
    pattern: re.Pattern[str], message: str, groups: tuple[str, ...] | None
) -> None:
    match = pattern.search(message)
    assert (None if match is None else match.groups()) == groups


# --------------------------------------------------------------------------- 스위치


def test_switch_defaults_match_appendix_b() -> None:
    assert len(SWITCHES) == 33
    assert {
        name: (switch.kind, switch.default, switch.choices, switch.probe)
        for name, switch in spec.WIRE_SWITCHES.items()
    } == SWITCHES
    # 1 == True라 값만 견주면 참거짓과 정수가 뒤바뀐 것을 놓친다.
    for name, (_, default, *_) in SWITCHES.items():
        actual = spec.WIRE_SWITCHES[name].default
        assert isinstance(actual, bool) == isinstance(default, bool), name
    assert all(name == switch.name for name, switch in spec.WIRE_SWITCHES.items())


def test_wire_config_fields() -> None:
    fields = dataclasses.fields(WireConfig)
    assert [field.name for field in fields] == [name.lower() for name in SWITCHES]
    # 기본값은 등록부 한 곳에만 있다. 여기에도 있으면 빠뜨린 스위치가 조용히 채워진다.
    assert all(field.default is dataclasses.MISSING for field in fields)
    assert all(field.default_factory is dataclasses.MISSING for field in fields)


def test_settings_fields_cover_switches() -> None:
    prefix = "kiwoom_wire_"
    declared = {name for name in TraderSettings.model_fields if name.startswith(prefix)}
    assert declared == {prefix + name.lower() for name in spec.WIRE_SWITCHES}
    assert spec.SWITCH_ENV_PREFIX == st.WIRE_PREFIX


def test_choices_agree_with_settings_and_config() -> None:
    """설정이 받아 준 선택지를 여기서 거부하거나 그 반대면, 운영자는 그 스위치를 쓸 수 없다."""
    literals: dict[str, Any] = {
        "TOKEN_EXPIRES_TZ": st.TokenTz,
        "EXPIRED_TOKEN_SIGNALS": st.ExpiredTokenSignal,
        "PAGING_FIRST_REQUEST": st.PagingFirstRequest,
        "ORDER_MARKET_PRICE_VALUE": st.MarketPriceValue,
        "OPEN_ORDERS_SHAPE": st.OpenOrdersShape,
        "WS_ACCOUNT_REG_ITEM": st.WsAccountRegItem,
        "WS_FILL_QTY_SOURCE": st.WsFillQtySource,
    }
    with_choices = {name: s.choices for name, s in spec.WIRE_SWITCHES.items() if s.choices}
    assert with_choices == {name: get_args(literal) for name, literal in literals.items()}
    hints = get_type_hints(WireConfig)
    for name, choices in with_choices.items():
        hint = hints[name.lower()]
        is_list = spec.WIRE_SWITCHES[name].kind == "list"
        assert get_args(get_args(hint)[0] if is_list else hint) == choices, name


@ALL_ENV
def test_defaults_resolve_the_same_in_every_environment(env: KiwoomEnv) -> None:
    wire = resolve_wire(env, {})
    assert {name: getattr(wire, name.lower()) for name in SWITCHES} == {
        name: default for name, (_, default, *_) in SWITCHES.items()
    }


def test_resolve_wire_overrides() -> None:
    """운영자가 환경 변수에 적은 글이 설정을 거쳐 `WireConfig`까지 온다."""
    written: dict[str, tuple[str, object]] = {
        "AUTH_SEND_API_ID_HEADER": ("true", True),
        "TOKEN_EXPIRES_TZ": ("UTC", "UTC"),
        "TOKEN_MIN_ISSUE_INTERVAL_S": ("30", 30),
        "EXPIRED_TOKEN_SIGNALS": ("body_code,http_401", ("body_code", "http_401")),
        "ORDER_VENUE": ("KRX2", "KRX2"),
        "ORDER_TYPE_CODE_LIMIT": ("00", "00"),
        "ORDER_MARKET_PRICE_VALUE": ("zero", "zero"),
        "FILLS_PRICE_KEYS": ("cntr_uv", ("cntr_uv",)),
        "PRICE_ABS": ("false", False),
        "LIMIT_OVERRIDES": ('{"kt10000": 900}', {"kt10000": 900}),
    }
    settings = TraderSettings.from_mapping(
        {f"KIWOOM_WIRE_{name}": text for name, (text, _) in written.items()}
    )
    wire = resolve_wire(KiwoomEnv.MOCK, settings.wire_switch_overrides())
    expected = {name: default for name, (_, default, *_) in SWITCHES.items()}
    expected |= {name: value for name, (_, value) in written.items()}
    assert {name: getattr(wire, name.lower()) for name in SWITCHES} == expected


def test_resolve_wire_accepts_the_documented_edges() -> None:
    assert wire_with(ORDER_VENUE=" KRX ").order_venue == "KRX"  # .env에 섞인 공백
    # 신호를 전부 끄는 것은 "만료를 코드로 알아보지 않는다"는 뜻이 있는 선택이다.
    assert wire_with(EXPIRED_TOKEN_SIGNALS=()).expired_token_signals == ()
    both = wire_with(ORDER_TYPE_CODE_LIMIT="3", ORDER_TYPE_CODE_MARKET="0")
    assert (both.order_type_code_limit, both.order_type_code_market) == ("3", "0")
    padded = wire_with(ORDER_TYPE_CODE_LIMIT="00", ORDER_TYPE_CODE_MARKET="03")
    assert (padded.order_type_code_limit, padded.order_type_code_market) == ("00", "03")
    assert wire_with(LIMIT_OVERRIDES={"kt10000": 1}).limit_overrides == {"kt10000": 1}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TOKEN_TZ", "KST"),  # 없는 이름
        ("order_venue", "KRX"),  # 이름은 대문자다
        ("SEND_ACCOUNT_NO", "true"),
        ("PRICE_ABS", 1),
        ("WS_WATCHDOG_S", 0),
        ("WS_WATCHDOG_S", -1),
        ("WS_WATCHDOG_S", True),
        ("WS_WATCHDOG_S", 1.5),
        ("WS_WATCHDOG_S", "60"),
        ("CANCEL_ALL_QTY_VALUE", ""),
        ("CANCEL_ALL_QTY_VALUE", "  "),
        ("CANCEL_ALL_QTY_VALUE", 0),
        ("TOKEN_EXPIRES_TZ", "kst"),
        ("TOKEN_EXPIRES_TZ", None),
        ("EXPIRED_TOKEN_SIGNALS", ["http_401", "http_403"]),
        ("FILLS_PRICE_KEYS", []),
        ("FILLS_PRICE_KEYS", "cntr_uv"),  # 글자마다 키로 쪼개지면 안 된다
        ("FILLS_PRICE_KEYS", ["cntr_uv", " "]),
        ("FILLS_PRICE_KEYS", ["cntr_pric", " cntr_uv"]),
        ("FILLS_PRICE_KEYS", ["cntr_uv", 1]),
        ("LIMIT_OVERRIDES", {"kt10000": 0}),
        ("LIMIT_OVERRIDES", {"kt10000": True}),
        ("LIMIT_OVERRIDES", {"kt10000": "900"}),
        ("LIMIT_OVERRIDES", {"kt1000": 900}),  # 오타. 받아 주면 아무 효과가 없다
        ("LIMIT_OVERRIDES", {"au10001": 900}),  # 발급 간격은 limiter가 다루지 않는다
        ("LIMIT_OVERRIDES", [("kt10000", 900)]),
        ("ORDER_VENUE", "NXT"),
        ("ORDER_VENUE", "sor"),
    ],
)
def test_resolve_wire_rejects(name: str, value: object) -> None:
    with pytest.raises(ConfigError) as caught:
        resolve_wire(KiwoomEnv.SIM, {name: value})
    (problem,) = caught.value.problems
    assert problem.startswith(f"KIWOOM_WIRE_{name}: ")


@pytest.mark.parametrize(
    "overrides",
    [
        {"ORDER_TYPE_CODE_LIMIT": "3"},
        {"ORDER_TYPE_CODE_MARKET": "0"},
        {"ORDER_TYPE_CODE_LIMIT": "7", "ORDER_TYPE_CODE_MARKET": "7 "},
        # 0을 채운 표기로 바꾸다 한쪽만 고친 설정
        {"ORDER_TYPE_CODE_LIMIT": "03"},
        {"ORDER_TYPE_CODE_MARKET": "00"},
        {"ORDER_TYPE_CODE_LIMIT": "00", "ORDER_TYPE_CODE_MARKET": "0"},
    ],
)
def test_same_order_type_codes_are_rejected(overrides: dict[str, object]) -> None:
    """두 코드가 같으면 지정가 주문이 시장가로 나간다. 어느 쪽을 고쳤든 두 이름을 다 알린다."""
    with pytest.raises(ConfigError) as caught:
        resolve_wire(KiwoomEnv.SIM, overrides)
    (problem,) = caught.value.problems
    assert "KIWOOM_WIRE_ORDER_TYPE_CODE_LIMIT" in problem
    assert "KIWOOM_WIRE_ORDER_TYPE_CODE_MARKET" in problem


def test_all_problems_are_reported_together_without_values() -> None:
    overrides = {
        "WS_WATCHDOG_S": -987654,
        "ORDER_VENUE": "SOR",
        "PAGING_FIRST_REQUEST": "secret-value",
        "NO_SUCH_SWITCH": "secret-value",
    }
    with pytest.raises(ConfigError) as caught:
        resolve_wire(KiwoomEnv.SIM, overrides)
    named = {problem.split(":")[0] for problem in caught.value.problems}
    assert named == {f"KIWOOM_WIRE_{name}" for name in overrides}
    for value in ("987654", "SOR", "secret-value"):
        assert value not in str(caught.value)


def test_wire_config_cannot_be_changed_behind_its_back() -> None:
    source = {"kt10000": 900}
    wire = wire_with(LIMIT_OVERRIDES=source)
    source["kt10000"] = 1
    assert wire.limit_overrides == {"kt10000": 900}
    with pytest.raises(TypeError):
        wire.limit_overrides["kt10000"] = 1  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        wire.price_abs = False  # type: ignore[misc]
    # 탐침과 미체결 조회는 한 값만 바꾼 사본을 만든다. 원본은 그대로다.
    changed = dataclasses.replace(wire, query_venue_code=spec.QUERY_VENUE_ALT)
    assert (changed.query_venue_code, wire.query_venue_code) == ("1", "0")


def test_wire_switch_values_round_trip() -> None:
    wire = wire_with(
        EXPIRED_TOKEN_SIGNALS=["top_code"], LIMIT_OVERRIDES={"ka10001": 500}, WS_MAX_SYMBOLS=40
    )
    values = spec.wire_switch_values(wire)
    assert list(values) == list(SWITCHES)
    assert values["EXPIRED_TOKEN_SIGNALS"] == ["top_code"]
    assert values["LIMIT_OVERRIDES"] == {"ka10001": 500}
    stored = json.loads(json.dumps(values))
    assert resolve_wire(KiwoomEnv.SIM, stored) == wire


# --------------------------------------------------------------------------- 한도


@pytest.mark.parametrize(
    ("env", "quote", "account", "order"),
    [
        (KiwoomEnv.MOCK, 1100, 1100, 1100),
        (KiwoomEnv.SIM, 1100, 1100, 1100),
        (KiwoomEnv.PROD, 350, 1100, 220),
    ],
)
def test_base_intervals(env: KiwoomEnv, quote: int, account: int, order: int) -> None:
    expected = {QUOTE: quote, ACCOUNT: account, ORDER: order}
    assert spec.base_intervals_ms(env, resolve_wire(env, {})) == {
        api_id: expected[lane]
        for api_id, (_, _, lane, *_) in TR_TABLE.items()
        if lane is not AUTH  # limiter 밖이다
    }


@pytest.mark.parametrize(
    ("env", "quote", "account", "order"),
    [(KiwoomEnv.MOCK, 4, 4, 4), (KiwoomEnv.SIM, 4, 4, 4), (KiwoomEnv.PROD, 1, 2, 3)],
)
def test_base_intervals_follow_switches(
    env: KiwoomEnv, quote: int, account: int, order: int
) -> None:
    wire = wire_with(
        LIMIT_PROD_QUOTE_MS=1,
        LIMIT_PROD_ACCOUNT_MS=2,
        LIMIT_PROD_ORDER_MS=3,
        LIMIT_MOCK_PER_TR_MS=4,
        LIMIT_OVERRIDES={"ka10099": 5000},
    )
    intervals = spec.base_intervals_ms(env, wire)
    assert intervals["ka10099"] == 5000
    assert (intervals["ka10001"], intervals["kt00001"], intervals["kt10003"]) == (
        quote,
        account,
        order,
    )


@ALL_ENV
def test_default_intervals_allow_the_default_reprice_pace(env: KiwoomEnv) -> None:
    """기본 설정만으로 시작이 거부되면 안 된다(조립 단계가 하는 검사와 같다)."""
    interval = spec.base_intervals_ms(env, resolve_wire(env, {}))[spec.API_ORDER_CANCEL]
    assert TraderSettings.from_mapping({}).reprice_interval_problem(interval) is None


# --------------------------------------------------------------------------- 가드의 이름 집합


def test_all_wire_names_rule() -> None:
    body_keys = {"return_code", "return_msg", "grp_no", "trnm"}
    for text in REQUESTS.values():
        body_keys |= {item.split(">")[1].split("=")[0] for item in text.split()}
    for text in (*SCALARS.values(), *ROWS.values()):
        for item in text.split():
            body_keys |= set(item.split("<")[1].split(":")[0].split("|"))
    for list_key, _, _, extra_top in LISTS.values():
        body_keys |= {list_key, *extra_top.split()}
    distinctive = {key for key in body_keys if len(key) >= 6 and "_" in key} - GENERAL_WORDS

    assert set(spec.ALL_WIRE_NAMES) == (
        set(TR_TABLE)
        | {row[1] for row in TR_TABLE.values()}
        | {"api-id", "cont-yn", "next-key"}
        | distinctive
    )
    assert not spec.ALL_WIRE_NAMES & (GENERAL_WORDS | {"acctNo", "oso", "dt", "tm", "9203", "매수"})


def test_unguarded_names_are_documented_and_disjoint() -> None:
    assert spec.WIRE_NAMES_UNGUARDED.isdisjoint(spec.ALL_WIRE_NAMES)
    assert spec.WIRE_NAMES_UNGUARDED >= GENERAL_WORDS
    # 규칙 3의 갈래마다 하나: 숫자뿐(FID, 코드 값), 5자 이하, 낙타 표기, 한글
    examples = {"9203", "8005", "1700", "oso", "lastPrice", "acctNo", "매수"}
    assert examples <= spec.WIRE_NAMES_UNGUARDED


# --------------------------------------------------------------------------- 모듈의 성질


def test_spec_has_only_three_functions() -> None:
    functions = {
        name
        for name, value in inspect.getmembers(spec, inspect.isfunction)
        if value.__module__ == spec.__name__
    }
    assert functions == {"resolve_wire", "wire_switch_values", "base_intervals_ms"}


@pytest.mark.parametrize(
    "name",
    [
        "TR",
        "LANE_OF",
        "WIRE_SWITCHES",
        "REST_BASE_URLS",
        "WS_URLS",
        "MARKET_CODE",
        "MARKET_PRICE_LITERALS",
        "AUDIT_FLAGS",
        "WARNING_FLAGS",
        "STATE_FLAGS",
        "WS_ACCOUNT_ITEMS",
        "SESSION_CODE_PHASE",
        *FIDS,
    ],
)
def test_tables_are_read_only(name: str) -> None:
    """프로세스 전체가 나눠 쓰는 표다. 한 테스트나 한 모듈이 바꾸면 모두가 틀린 요청을 보낸다."""
    table = getattr(spec, name)
    with pytest.raises(TypeError):
        table["x"] = "y"

# k5 — Kiwoom REST API real-time WebSocket (research notes, 2026-12-22)

## 0. How to read this file

Evidence levels used on every item:

- **[V]** VERIFIED this session = stated in a WebSearch answer that attributed it to a named source (URL given).
  Caveat: direct page fetching is blocked in this sandbox, so "verified" means *search-answer level*
  (the search tool read the page and quoted/paraphrased it). I never saw the raw page. Treat [V] as
  "a current source says so", not as "I read the official spec table myself".
- **[R]** RECALL = from my own memory of the official Kiwoom REST API guide (openapi.kiwoom.com) and its
  sample code. Not confirmed this session. Field ids are usually right, but can be stale or mis-remembered.
- **[G]** GUESS = inference / engineering judgement. Must be confirmed on the mock server.

**Search budget note:** the shared WebSearch budget for this turn ran out after 21 queries
(the last 3 were not executed). Planned but not run: the official GitHub repo
`Kiwoom-Securities/Kiwoom-REST-API`, the `SungmanHan/kiwoom-rest-api-java` pitfalls list, and the full
215 code table. Sections 8-10 (limits, duplicate login, token expiry, idle rules) are therefore mostly
[R]/[G] and are the first things to probe against `mockapi.kiwoom.com` once the host is reachable.

Sources referenced (short keys used below):

| Key | URL | What it is |
|---|---|---|
| OFF-GUIDE | https://openapi.kiwoom.com/m/guide/index?guideNum=04 | Official Kiwoom REST API guide (WebSocket example page) |
| OFF-API | https://openapi.kiwoom.com/m/guide/apiguide?jobTpCode=05 | Official API guide, real-time list |
| SCRIBD | https://www.scribd.com/document/985843361/%ED%82%A4%EC%9B%80-REST-API-%EB%AC%B8%EC%84%9C | Third-party upload of the official spec PDF (unofficial copy, date unknown) |
| ALGO-WS | https://algolab.co.kr/blog/kiwoom-rest-api-realtime-websocket-0b-0d-2026 | Blog: WebSocket 0B/0D registration (2026) |
| ALGO-CS | https://algolab.co.kr/blog/kiwoom-rest-condition-search-websocket-2026 | Blog: condition search over WebSocket (2026) |
| YH | https://github.com/younghwan91/kiwoom-rest-api | Python wrapper README (kiwoom-client) |
| KR-PYPI | https://pypi.org/project/kiwoomRest/ | Python wrapper docs (kiwoomRest) |
| NET-0.11 | https://github.com/Erin-Wave/KiwoomRestApi.Net/releases/tag/v0.11.0 | .NET wrapper release notes, 2026-12-10 |
| OPKR-415 | https://github.com/kims34/openpilot-opkr/pull/415 | Community PR discussing LOGIN failures 805004 / 8050 |
| PJK | https://github.com/pjk8205088-hub/kiwoom-auto-trader | Auto-trader project README (uses 0s 215=3 / 0B 290=2 gate) |
| VALLY-100 | https://github.com/Soochol/vallythevally/issues/100 | Issue: can Kiwoom API tell holidays (no) |
| EC-61 | https://github.com/hdlee73/EveryCorp/pull/61 | PR describing REST real-time quote implementation |
| MYIP | https://myip.co.kr/board/read.php?id=2466&table=tip&category1=finance&category2=stock | Forum post on the "100 symbols" real-time limit |
| BAMJUN | https://github.com/bamjun/kiwoom-rest-api | Python client (callbacks check `trnm == 'REAL'`) |
| PYKR | https://github.com/unohee/pykiwoom-rest/blob/master/docs/KIWOOM_API_REFERENCE.md | API reference table (ids 166 0B, 168 0D, 177 0s ...) |
| OAPI+ | https://download.kiwoom.com/web/openapi/kiwoom_openapi_plus_devguide_ver_1.5.pdf | Legacy OpenAPI+ (OCX) dev guide. Same FID numbering family, different value sets. Do NOT treat as REST spec |
| OFF-GH | https://github.com/Kiwoom-Securities/Kiwoom-REST-API | Appeared in results as "키움증권 공식 REST API 클라이언트 · 샘플코드 · CLI(kwcli)". Title only seen; not examined |
| SM-JAVA | https://github.com/SungmanHan/kiwoom-rest-api-java | "실전 사용 기록 + 문서에 없는 함정 모음". Title only seen; not examined |

---

## 1. Endpoints

| Env | URL | Level | Source |
|---|---|---|---|
| Production | `wss://api.kiwoom.com:10000/api/dostk/websocket` | [V] | ALGO-WS, OFF-GUIDE, SCRIBD |
| Mock (모의투자) | `wss://mockapi.kiwoom.com:10000/api/dostk/websocket` | [V] | ALGO-WS, SCRIBD, YH |

- Port is **10000** for both; path is the same `/api/dostk/websocket` for real-time AND condition search. [V] ALGO-WS, ALGO-CS
- Mock supports **KRX only** (no NXT / SOR). [R]
- No auth header on the HTTP upgrade is needed; auth is the first JSON message (`LOGIN`). [V] ALGO-WS (flow) / [R] (no header)
- The official spec tables also list header fields (`api-id`, `authorization`, `cont-yn`, `next-key`) for the
  real-time "APIs", but the official sample connects with a bare `websockets.connect(uri)` and puts everything
  in the JSON body. [R]
- All frames are UTF-8 JSON text frames. [R]
- Docker/VM firewall: outbound TCP **10000** must be open (not just 443). [G, but follows from the URL]

## 2. Message catalogue (`trnm` values)

| trnm | Direction | Purpose | Level |
|---|---|---|---|
| `LOGIN` | C->S, S->C | Authenticate the socket with the REST access token | [V] ALGO-WS |
| `PING` | S->C, C->S | Server heartbeat; client echoes the same message back | [V] ALGO-CS, YH |
| `REG` | C->S, S->C | Register real-time items/types | [V] OFF-GUIDE, ALGO-WS |
| `REMOVE` | C->S, S->C | Unregister | [V] KR-PYPI |
| `REAL` | S->C | Real-time push | [V] BAMJUN, ALGO-WS |
| `CNSRLST` | C->S, S->C | Condition list (ka10171) | [V] KR-PYPI, ALGO-CS |
| `CNSRREQ` | C->S, S->C | Condition search, one-shot (ka10172) or one-shot + real-time (ka10173) | [V] KR-PYPI, SCRIBD |
| `CNSRCLR` | C->S, S->C | Stop real-time condition (ka10174) | [V] KR-PYPI, SCRIBD |
| `SYSTEM` | S->C | Server notice, e.g. duplicate-session kick (`code`, `message`) | [R] medium confidence |

### 2.1 LOGIN

Request [V] ALGO-WS:

```json
{"trnm": "LOGIN", "token": "<access token from au10001, WITHOUT the 'Bearer ' prefix>"}
```

("without Bearer" is [R]: the official sample passes the raw token string.)

Response [V] for `trnm` + `return_code` semantics (ALGO-WS, ALGO-CS: "LOGIN 응답의 return_code 가 0 이 아니면 그 값이 실패 사유"); exact shape [R]:

```json
{"trnm": "LOGIN", "return_code": 0, "return_msg": ""}
```

- `return_code` is a JSON **number** (official sample compares `!= 0`). [R]
- Failure: non-zero `return_code` + `return_msg`. The official sample then closes the socket itself. [R]
- Community-reported LOGIN failure codes: `805004` and `8050` (reported while account settings were said to be fine; cause not established). [V] OPKR-415
- Related REST error codes, from memory [R]: 8005 "Token이 유효하지 않습니다", 8010 "Token을 발급받은 IP와 서비스를 요청한 IP가 동일하지 않습니다",
  8030/8031 "투자구분(실전/모의)이 달라서 Appkey/Token 을 사용할 수 없습니다", 8040 "단말기 인증 실패", 8050 "지정단말기 인증에 실패했습니다",
  8103 "토큰 인증 또는 단말기IP 인증에 실패했습니다". If 8050 really is "designated terminal/IP auth failed" then the VM's
  egress IP must be the one registered in the Kiwoom portal. Confirm before relying on the mapping.
- Do not send REG before the LOGIN response arrives (official sample sleeps 1 s; better to await the LOGIN reply). [R]/[G]

### 2.2 PING (heartbeat)

- Server sends `{"trnm": "PING"}` periodically; the client must send **the received message back unchanged**. [V] ALGO-CS ("수신 루프 첫 분기에서 받은 메시지를 그대로 회신"), YH (`listen()` answers PING)
- If the echo is missing the session is dropped silently; this is described as the main cause of "real-time data just stopped". [V] ALGO-CS
- Official sample [R]:

```python
elif response.get('trnm') == 'PING':
    await self.send_message(response)   # echo as-is
```

- PING interval and the server's tolerance are **unknown** (not in any source found). [G] treat ">90 s without any frame (PING or REAL)" as a dead link and reconnect.
- PING frames carry no `return_code`; do not run them through the generic error check. [G]
- Whether the client may also use WebSocket protocol-level ping frames is unknown; with the `websockets` library, consider `ping_interval=None` if protocol pings turn out to be unanswered. [G]

### 2.3 REG / REMOVE

Request fields:

| Field | Type | Req | Meaning | Level |
|---|---|---|---|---|
| `trnm` | String | Y | `REG` or `REMOVE` | [V] OFF-GUIDE, KR-PYPI |
| `grp_no` | String (max 4 chars) | Y | Group number = name of the registration bundle | [V] ALGO-WS |
| `refresh` | String(1) | Y for REG | `"0"` = do not keep existing registrations (existing item/type of the group are dropped), `"1"` = keep existing (default). Not needed for REMOVE | [V] ALGO-WS; "of the group" scope is [R] |
| `data` | Array | Y | Registration list | [V] |
| `data[].item` | Array of String | Y* | Symbol / industry codes. KRX `"005930"`, NXT `"005930_NX"`, SOR(통합) `"005930_AL"` | [V] item is an array of codes (ALGO-WS); suffixes [R] |
| `data[].type` | Array of String | Y | Real-time type codes (`"0B"`, `"0D"` ...) | [V] |

Literal request [V] OFF-GUIDE / ALGO-WS:

```json
{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":["005930"],"type":["0B"]}]}
```

Multiple items x multiple types in one element (cross product) [R]:

```json
{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":["005930","000660"],"type":["0B","0D","1h"]}]}
```

REMOVE [V] KR-PYPI (same structure, trnm swapped):

```json
{"trnm":"REMOVE","grp_no":"1","data":[{"item":["005930"],"type":["0B"]}]}
```

Response fields:

| Field | Type | Meaning | Level |
|---|---|---|---|
| `return_code` | Number | 0 = OK, non-zero = error. **Sent only for REG/REMOVE (and LOGIN/CNSR*) replies, never on REAL pushes** | [V] ALGO-WS (quoting the spec) |
| `return_msg` | String | Message | [R] |
| `trnm` | String | Echo of request trnm (`REG`/`REMOVE`); `REAL` on pushes | [V]/[R] |

Literal response [R]:

```json
{"trnm":"REG","return_code":0,"return_msg":""}
```

The reply does not echo `grp_no` or the item list [R], so correlate by "one REG in flight at a time" (serialize control messages through one queue). [G]

### 2.4 REAL push

Structure [V] ALGO-WS / YH / BAMJUN (`trnm == "REAL"`, `data[]`, `values` keyed by FID strings, plus type and item); `name` key and literal example [R]:

```json
{
  "trnm": "REAL",
  "data": [
    {
      "type": "0B",
      "name": "주식체결",
      "item": "005930",
      "values": {"20":"165208","10":"-20800","11":"-50","12":"-0.24","27":"-20800","28":"-20700","15":"+82","13":"30379732","14":"632640","16":"20850","17":"+21150","18":"-20450","25":"5","228":"98.92","290":"2","9081":"1"}
    }
  ]
}
```

Rules for the parser:

- `data` is an **array**; one frame may carry several entries. Iterate, never index `[0]` only. [R]
- `values` keys are FID numbers **as strings**; values are **strings**. [V] ALGO-WS, EC-61
- Price-like values carry a **sign prefix** (`+70000`, `-20800`) that encodes direction vs previous close, not a negative price. Use `abs(int(v))` for prices. [V] YH example `"+70000"`; interpretation [R]
- Volume FID 15 in 0B: sign = side of the trade (`+` buy-initiated, `-` sell-initiated). [R]
- Empty string is common for "not applicable". Parse defensively (`""` -> None). [R]
- No `return_code` on REAL frames. [V] ALGO-WS
- `item` in REAL for account types (00/04) is the stock code of the affected order/position; inside `values`, FID 9001 may carry an `A` prefix (`"A005930"`). [R] Strip a leading `A` when matching symbols.

---

## 3. Real-time type codes

19 types [V] YH (list: 00, 04, 0A, 0B, 0C, 0D, 0E, 0F, 0G, 0H, 0I, 0J, 0U, 0g, 0m, 0s, 0u, 0w, 1h). Names: [V] where a source is given, else [R].

| type | Name | item to register | Level of name |
|---|---|---|---|
| `00` | 주문체결 (order accepted / filled / amended / cancelled / rejected) | account-level, item `""` | [V] SCRIBD |
| `04` | 잔고 (position after fill) | account-level, item `""` | [V] SCRIBD |
| `0A` | 주식기세 | stock code | [R] |
| `0B` | 주식체결 (trade tick) | stock code | [V] PYKR, ALGO-WS |
| `0C` | 주식우선호가 (best bid/ask) | stock code | [V] KR-PYPI ("우선호가(0C)") |
| `0D` | 주식호가잔량 (10-level book) | stock code | [V] PYKR, ALGO-WS |
| `0E` | 주식시간외호가 | stock code | [R] |
| `0F` | 주식당일거래원 | stock code | [R] |
| `0G` | ETF NAV | ETF code | [R] |
| `0H` | 주식예상체결 (expected auction price) | stock code | [R] |
| `0I` | 국제금환산가격 | (gold item) | [R]; code exists [V] YH |
| `0J` | 업종지수 | industry code e.g. `"001"` | [R] |
| `0U` | 업종등락 | industry code | [R] |
| `0g` | 주식종목정보 | stock code | [R] |
| `0m` | ELW 이론가 | ELW code | [R] |
| `0s` | 장시작시간 (market phase) | `""` | [V] PYKR, SCRIBD |
| `0u` | ELW 지표 | ELW code | [R] |
| `0w` | 종목프로그램매매 | stock code | [R] |
| `1h` | VI발동/해제 | stock code (example `'item':'005930'`) | [V] OFF-API, SCRIBD |
| `02` | 조건검색 (push type for real-time condition search; not registered via REG) | n/a | [R] |

Case matters: `0g`, `0m`, `0s`, `0u`, `0w`, `1h` are lower-case; `0A`..`0U` upper-case. [V] from the YH list spelling.

---

## 4. Account-level types (00, 04): how to register

- **Behaviour [V] SCRIBD (quote of the spec):** "실시간 항목 00(주문체결)은 종목코드(item) 등록과 상관 없이 ACCESS TOKEN을 발급한 계좌에 주문 접수, 체결, 정정, 취소 등 매매가 발생할 경우 데이터가 수신됩니다." Same sentence for 04 with "주문 체결이 발생할 경우".
- So the account is identified by the **token**, not by `item`.
- **Registration message [R]** (official sample uses an empty string inside the array):

```json
{"trnm":"REG","grp_no":"1","refresh":"1","data":[{"item":[""],"type":["00","04"]}]}
```

- You still have to REG the types (they are not pushed without registration). [R]
- 04 fires on fills (position change), not on plain order acceptance. [V] wording of the spec quote. Do not use 04 as a price feed.
- One appkey = one account in Kiwoom REST, so there is no account selector. [R]

---

## 5. Field maps for the important types

Value format conventions [R] unless marked: every value is a string; times `HHMMSS`; prices signed; rates like `"-0.24"` (percent with sign); quantities unsigned unless stated.

### 5.1 `0B` 주식체결

| FID | Meaning | Format / notes | Level |
|---|---|---|---|
| 20 | 체결시간 | `HHMMSS` | [V] ALGO-WS |
| 10 | 현재가 | signed, KRW (`"+70000"`) | [V] ALGO-WS, YH |
| 11 | 전일대비 | signed | [V] ALGO-WS |
| 12 | 등락율 | signed percent | [V] ALGO-WS |
| 27 | (최우선)매도호가 | signed | [V] ALGO-WS |
| 28 | (최우선)매수호가 | signed | [V] ALGO-WS |
| 15 | 거래량 (this tick) | `+` buy-side fill, `-` sell-side fill | [V] id; sign meaning [R] |
| 13 | 누적거래량 | | [V] ALGO-WS |
| 14 | 누적거래대금 | unit 백만원 (million KRW) | [R]; unit [G] |
| 16 | 시가 | signed | [R] |
| 17 | 고가 | signed | [R] |
| 18 | 저가 | signed | [R] |
| 25 | 전일대비기호 | 1 상한, 2 상승, 3 보합, 4 하한, 5 하락 | [R] |
| 26 | 전일거래량대비(계약,주) | | [R] |
| 29 | 거래대금증감 | | [R] |
| 30 | 전일거래량대비(비율) | | [R] |
| 31 | 거래회전율 | | [R] |
| 32 | 거래비용 | | [R] |
| 228 | 체결강도 | percent, 2 decimals | [V] search answer citing ALGO-WS/OAPI+ |
| 311 | 시가총액(억) | | [R] |
| 290 | 장구분 | `2` = regular session (장중). Other values: 1 장전 시간외?, 3 장후 시간외? | [V] PJK uses `290=2` as "regular session confirmed"; other values [G] |
| 691 | K.O 접근도 | | [R] |
| 567 / 568 | 상한가발생시간 / 하한가발생시간 | | [R] |
| 851 | 전일 동시간 거래량 비율 | | [R] |
| 1890-1892 | 시간외단일가 현재가 / 전일대비 / 등락율 | | [R] |
| 1030 / 1031 / 1032 | 매도체결량 / 매수체결량 / 매수비율 | | [R] |
| 1071 / 1072 | 매도체결건수 / 매수체결건수 | | [R] |
| 1313 | 순간거래대금 | | [R] |
| 1315 / 1316 / 1314 | 매도체결량_단건 / 매수체결량_단건 / 순매수체결량 | | [R] |
| 620 | 당일거래평균가 | | [R] |
| 9081 | 거래소구분 | 1 KRX, 2 NXT | [R] |

ALGO-WS has a section on "FID와 단위 함정" (unit pitfalls) whose content I could not retrieve. [V] that it exists; contents unknown.

### 5.2 `0D` 주식호가잔량

| FID | Meaning | Level |
|---|---|---|
| 21 | 호가시간 `HHMMSS` | [R] (key `21` appears in the spec example: [V] SCRIBD, label not seen) |
| 41-50 | 매도호가 1-10 (41 = best ask) | [V] ALGO-WS/EC-61 answer |
| 51-60 | 매수호가 1-10 (51 = best bid) | [V] same |
| 61-70 | 매도호가수량 1-10 | [V] same |
| 71-80 | 매수호가수량 1-10 | [V] same |
| 81-90 | 매도호가직전대비 1-10 | [R] |
| 91-100 | 매수호가직전대비 1-10 | [R] |
| 121 / 122 | 매도호가총잔량 / 직전대비 | [R] |
| 125 / 126 | 매수호가총잔량 / 직전대비 | [R] |
| 23 / 24 | 예상체결가 / 예상체결수량 | [R] |
| 128 / 129 | 순매수잔량 / 매수비율 | [R] |
| 138 / 139 | 순매도잔량 / 매도비율 | [R] |
| 200 / 201 / 238 | 예상체결가 전일종가대비 / 등락율 / 기호 | [R] |
| 291-295 | 예상체결가 / 예상체결량 / 전일대비기호 / 전일대비 / 등락율 | [R] |
| 13 | 누적거래량 | [R] |
| 299 | 전일거래량대비예상체결률 | [R] |
| 215 | 장운영구분 | [R] |
| 216 | 투자자별 ticker | [R] |
| 6044-6063 | KRX-only 잔량 (per level) | [V] ALGO-WS/EC-61 answer |
| 6066-6085 | NXT-only 잔량 (per level) | [V] same |
| 6086 / 6087 | NXT 총잔량 (ask / bid) | [V] same; which is ask vs bid [G] |

Attribution note: the search answer said "한 블로그 가이드" for the 41-80 and 60xx ranges; the candidate pages were ALGO-WS and EC-61.

### 5.3 `0A` 주식기세 [R, whole table]

10 현재가, 11 전일대비, 12 등락율, 27 매도호가, 28 매수호가, 13 누적거래량, 14 누적거래대금, 16 시가, 17 고가, 18 저가, 25 전일대비기호, 26 전일거래량대비, 29 거래대금증감, 30 전일거래량대비(비율), 31 거래회전율, 32 거래비용, 311 시가총액(억), 567 상한가발생시간, 568 하한가발생시간.
(Pushed when the quote changes without a trade. No FID 20.)

### 5.4 `0C` 주식우선호가 [R]

27 (최우선)매도호가, 28 (최우선)매수호가. (The search confirmed only that 0C = 우선호가 [V] KR-PYPI; YH mentions 41 = 매도최우선호가 for the book type.)

### 5.5 `0H` 주식예상체결 [R, whole table]

20 체결시간, 10 현재가(= expected price), 11 전일대비, 12 등락율, 15 거래량(expected qty), 13 누적거래량, 25 전일대비기호.
Only pushed during auction phases (08:30-09:00 pre-open, 15:20-15:30 closing, VI single-price). [G]

### 5.6 `0s` 장시작시간

Fields [V] ALGO-WS / SCRIBD:

| FID | Meaning | Format |
|---|---|---|
| 215 | 장운영구분 | 1-char code, table below |
| 20 | 체결시간 | `HHMMSS` |
| 214 | 장시작예상잔여시간 | `HHMMSS`-like remaining time [R] |

215 codes [V] SCRIBD (via two search answers) unless marked:

| 215 | Meaning | Level |
|---|---|---|
| `0` | 장시작 전 알림 (from 08:40) | [V] |
| `3` | 장시작 (09:00) | [V] |
| `2` | 장마감 알림 (from 15:20) | [V] |
| `4` | 장마감 (15:30) | [V] |
| `8` | 정규장 마감 (거래소 수신 기준 15:30 이후) | [V] |
| `9` | 전체장 마감 (거래소 수신 기준 18:00 이후) | [V] |
| `a` | 시간외 종가매매 시작 (15:40) | [V] code; time [R] |
| `b` | 시간외 종가매매 종료 (16:00) | [V] |
| `c` | 시간외 단일가 시작 (16:00) | [V] |
| `d` | 시간외 단일가 종료 (18:00) | [V] |
| `e` | 선옵 장마감 전 동시호가 종료 | [V] |
| `f` | 선물옵션 장운영시간 알림 (조기개장 상품) | [V] |
| `o` | 선옵 장시작 | [V] |
| `s` | 선옵 장마감 전 ... (text truncated in the copy; from memory "동시호가 시작") | [V] code; text [R] |
| `P` | NXT 프리마켓 시작 알림 | [V] |
| `Q` | NXT 프리마켓 종료 알림 | [V] |
| `R` | NXT 메인마켓 시작 알림 | [V] |
| `S` | NXT 메인마켓 종료 알림 | [V] |
| `T` | NXT 에프터마켓 단일가 시작 알림 | [V] |
| `U` | NXT 에프터마켓 시작 알림 | [V] |
| `V` | NXT 에프터마켓 종료 알림 | [V] |
| `G`,`H`,`I`,`J`,`X`,`Y` | 사이드카 발동/해제 (added to the official guide Oct-Dec 2026). Which letter is which market / trigger vs release is **unknown** | [V] NET-0.11 (existence only) |

Disagreements / cautions:

- Legacy OpenAPI+ guide says 215 = "0:장시작전, 2:장종료전, 3:장시작, 4,8:장종료, 9:장마감" (fewer values). [V] OAPI+. Use the REST table.
- A second memory of mine has `V` = "NXT 종가매매 종료" and `W` = "NXT 애프터마켓 종료" [R, low confidence]. The Scribd copy says `V` = 애프터마켓 종료. Treat `V` and `W` as "NXT after-market ending" and log the raw code.
- Codes are case-sensitive: lower-case `s` (derivatives) vs upper-case `S` (NXT main market close).
- Codes `0` and `2` are sent repeatedly as countdown notices (with FID 214 remaining time). [R]
- 0s is pushed only on trading days; Kiwoom REST has no holiday/business-day API, so 0s cannot be used to detect holidays in advance. [V] VALLY-100
- A known project gates order evaluation on "0s 215 == 3 OR 0B 290 == 2 seen". [V] PJK. Good pattern: the agent may start after 09:00 (missed the `3` event), so also accept a 0B tick with 290=2.
- Unknown code -> log and ignore; never crash the state machine. [G]

### 5.7 `1h` VI발동/해제

| FID | Meaning | Values / format | Level |
|---|---|---|---|
| 9001 | 종목코드 | | [V] SCRIBD |
| 302 | 종목명 | | [V] SCRIBD |
| 13 | 누적거래량 | | [V] SCRIBD |
| 14 | 누적거래대금 | | [V] SCRIBD |
| 9068 | VI발동구분 | 1 = 발동, 2 = 해제 | [V] id+name; values [R] |
| 9008 | KOSPI,KOSDAQ,전체구분 | 101 KOSPI / 201 KOSDAQ? | [V] id near "KOSPI, KOSDAQ, 전체"; values [G] |
| 9075 | 장전구분 | | [V] SCRIBD |
| 1221 | VI발동가격 | | [V] SCRIBD |
| 1223 | 매매체결처리시각 | `HHMMSS` | [V] SCRIBD |
| 1224 | VI해제시각 | `HHMMSS` | [V] SCRIBD |
| 1225 | VI적용구분 | 정적 / 동적 / 동적+정적 | [V] id; values [R] |
| 1236 | 기준가격 정적 | | [R] |
| 1237 | 기준가격 동적 | | [R] |
| 1238 | 괴리율 정적 | | [R] |
| 1239 | 괴리율 동적 | | [R] |
| 1489 | VI발동가 등락율 | | [R] |
| 1490 | VI발동횟수 | | [V] SCRIBD |
| 9069 | 발동방향구분 | 1 상승, 2 하락 | [V] id; values [R] |
| 1279 | Extra Item | | [V] SCRIBD |

Registration [V] OFF-API/SCRIBD example: `'type':'1h', 'item':'005930'` (per-symbol). Whether item `""` subscribes to all symbols is unknown. [G]

### 5.8 `00` 주문체결

| FID | Meaning | Values / format | Level |
|---|---|---|---|
| 9201 | 계좌번호 | | [V] SCRIBD |
| 9203 | 주문번호 | zero-padded string, e.g. `"0000018"` | [V] id; format [R] |
| 9205 | 관리자사번 | | [R] |
| 9001 | 종목코드,업종코드 | may be `A005930` | [V] id; prefix [R] |
| 912 | 주문업무분류 | `JJ` 주식주문 (legacy list: JJ, FJ, JG, FG) | [V] id (SCRIBD); values [V] OAPI+ only |
| 913 | 주문상태 | 접수, 체결, 확인, 취소, 거부 (Korean text) | [V] SCRIBD |
| 302 | 종목명 | | [V] SCRIBD example |
| 900 | 주문수량 | | [V] SCRIBD |
| 901 | 주문가격 | `0` for market orders | [V] SCRIBD example; note [R] |
| 902 | 미체결수량 | | [R] (search found it only in OAPI+; not seen in the REST excerpt) |
| 903 | 체결누계금액 | | [R] |
| 904 | 원주문번호 | | [R] |
| 905 | 주문구분 | text with sign: `+매수`, `-매도`, `매수정정`, `매도정정`, `매수취소`, `매도취소` | [V] id; values [R] |
| 906 | 매매구분 | 보통, 시장가, ... (text) | [R] |
| 907 | 매도수구분 | `1` 매도, `2` 매수 | [V] SCRIBD |
| 908 | 주문/체결시간 | `HHMMSS` | [R] |
| 909 | 체결번호 | empty until a fill | [R] |
| 910 | 체결가 | per-order average / last fill price (empty on 접수) | [V] id; semantics [R] |
| 911 | 체결량 | **cumulative** filled qty for the order | [V] id; cumulative [R] |
| 10 | 현재가 | signed | [R] |
| 27 / 28 | (최우선)매도호가 / 매수호가 | signed | [R] |
| 914 | 단위체결가 | price of THIS fill | [R] |
| 915 | 단위체결량 | qty of THIS fill | [R] |
| 938 / 939 | 당일매매수수료 / 당일매매세금 | | [R] |
| 919 | 거부사유 | | [R] |
| 920 / 921 | 화면번호 / 터미널번호 | | [R] |
| 922 / 923 | 신용구분 / 대출일 (실시간 체결용) | | [R] |
| 10010 | 시간외단일가_현재가 | | [R] |
| 2134 | 거래소구분 | 0 통합, 1 KRX, 2 NXT | [R] |
| 2135 | 거래소구분명 | | [R] |
| 2136 | SOR여부 | Y / N | [R] |

Literal example [R] (reconstructed from the official sample output; values illustrative):

```json
{"trnm":"REAL","data":[{"type":"00","name":"주문체결","item":"005930","values":{
 "9201":"1111111111","9203":"0000018","9205":"","9001":"A005930","912":"JJ","913":"접수","302":"삼성전자",
 "900":"1","901":"0","902":"1","903":"0","904":"0000000","905":"+매수","906":"시장가","907":"2","908":"094022",
 "909":"","910":"","911":"","10":"+60700","27":"+60700","28":"-60000","914":"","915":"","938":"0","939":"0",
 "919":"0","920":"","921":"0000000000","922":"00","923":"00000000","10010":""}}]}
```

Implementation notes [G]:

- Fill detection: `913 == "체결"` and non-empty `909`; dedupe on `(9203, 909)`. Use 914/915 for the fill row and 911/902 for order state.
- `913` is Korean text, not a code; compare after `.strip()`.
- Amend/cancel produce a `확인` event for the new order number with `904` = original order number.
- Because several of these ids are recall-only, the order state machine must also be driven by REST reconciliation (미체결/체결 조회) every cycle, with WS as the fast path.

### 5.9 `04` 잔고

| FID | Meaning | Level |
|---|---|---|
| 9201 | 계좌번호 | [R] |
| 9001 | 종목코드,업종코드 (may be `A`-prefixed) | [R] |
| 917 / 916 | 신용구분 / 대출일 | [R] |
| 302 | 종목명 | [R] |
| 10 | 현재가 (signed) | [R] |
| 930 | 보유수량 | [V] SCRIBD / OFF-API |
| 931 | 매입단가 | [V] |
| 932 | 총매입가(당일누적) | [V] |
| 933 | 주문가능수량 | [V] |
| 945 | 당일순매수량 | [R] (seen only in OAPI+ under 신용잔고) |
| 946 | 매도/매수구분 | [R] |
| 950 | 당일총매도손익 | [R] |
| 951 | Extra Item | [R] |
| 27 / 28 | (최우선)매도호가 / 매수호가 | [R] |
| 307 | 기준가 | [R] |
| 8019 | 손익률(실현손익) | [R] |
| 957 / 958 | 신용금액 / 신용이자 | [R] |
| 918 | 만기일 | [R] |
| 990 | 당일실현손익(유가) | [V] SCRIBD (name "당일실현손익") |
| 991 | 당일실현손익률(유가) | [R] |
| 992 / 993 | 당일실현손익(신용) / 손익률(신용) | [R] |
| 959 | 담보대출수량 | [R] |
| 924 | Extra Item | [R] |

04 does not contain cash/deposit; cash must come from REST (예수금 조회). [R]

---

## 6. Condition search over the same WebSocket (ka10171-ka10174)

Transport: same socket, same LOGIN; JSON messages with `trnm` = CNSRLST / CNSRREQ / CNSRCLR. [V] ALGO-CS (one wrapper exposes them through a REST-looking `api.request("ka10171", ...)` facade, but the wire is WebSocket; the spec lists URL `/api/dostk/websocket` for them: [V] SCRIBD).
Conditions themselves are authored in HTS (영웅문4) and stored server-side per user; the API only lists/runs them. [R]

### 6.1 ka10171 — list (`CNSRLST`)

Request [V] KR-PYPI/SCRIBD:

```json
{"trnm":"CNSRLST"}
```

Response: `data` = LIST of (`seq` 조건검색식 일련번호 String, `name` 조건검색식 명). [V] SCRIBD. Wire shape is an array of 2-element arrays `[[seq, name], ...]` per ALGO-CS code comment [V, blog-level] and my recall [R]:

```json
{"trnm":"CNSRLST","return_code":0,"return_msg":"","data":[["0","조건1"],["1","조건2"],["2","조건3"]]}
```

- `seq` values are server-assigned; never hard-code them. [V] ALGO-CS
- CNSRLST **must be called first** on each connection before CNSRREQ. [V] SCRIBD/KR-PYPI ("조건검색 목록조회를 먼저 진행한 뒤 이용")

### 6.2 ka10172 — one-shot search (`CNSRREQ`, `search_type` "0")

Request [V] fields (KR-PYPI, SCRIBD):

| Field | Meaning | Level |
|---|---|---|
| `trnm` | `CNSRREQ` (fixed) | [V] |
| `seq` | condition seq from CNSRLST | [V] |
| `search_type` | `"0"` = 조건검색 (one-shot) | [V] |
| `stex_tp` | exchange: `"K"` = KRX | [V] field; value `K` [R] |
| `cont_yn` | `"Y"` continuation / `"N"` | [V] KR-PYPI |
| `next_key` | required when `cont_yn` = `"Y"` | [V] KR-PYPI |

```json
{"trnm":"CNSRREQ","seq":"4","search_type":"0","stex_tp":"K","cont_yn":"N","next_key":""}
```

Response [R] (row field ids from memory):

```json
{"trnm":"CNSRREQ","seq":"4","cont_yn":"N","next_key":"","return_code":0,
 "data":[{"9001":"A005930","302":"삼성전자","10":"000021850","25":"3","11":"-00000100","12":"-00000450","13":"000000000","16":"000000000","17":"000000000","18":"000000000"}]}
```

Row FIDs [R]: 9001 종목코드 (A-prefixed), 302 종목명, 10 현재가, 25 전일대비기호, 11 전일대비, 12 등락율, 13 누적거래량, 16 시가, 17 고가, 18 저가.
Numbers are zero-padded fixed-width strings here (unlike REAL frames); 12 등락율 looks scaled x1000 (`-00000450` = -0.45%). [R]/[G]
`seq` in the response may be space-padded (`"4  "`): strip before comparing. [R]
A wrapper changelog notes a bug where ka10172 results were not delivered as events, i.e. responses arrive asynchronously on the socket and must be routed by `trnm` + `seq`. [V] search answer citing the kiwoom-client repo

### 6.3 ka10173 — search + real-time (`CNSRREQ`, `search_type` "1")

Request [V] (`search_type` "1" = 조건검색 + 실시간조건검색):

```json
{"trnm":"CNSRREQ","seq":"4","search_type":"1","stex_tp":"K"}
```

Initial response [R] (current members; note the different key `jmcode`):

```json
{"trnm":"CNSRREQ","seq":"4","return_code":0,"data":[{"jmcode":"A005930"},{"jmcode":"A005380"}]}
```

Real-time push afterwards. [V] that the example contains keys `841`, `9001`, `843` (SCRIBD via KR-PYPI); labels [R]:

```json
{"trnm":"REAL","data":[{"type":"02","name":"조건검색","item":"005930","values":{"841":"4","9001":"005930","843":"I","20":"152028","907":"2"}}]}
```

| FID | Meaning | Level |
|---|---|---|
| 841 | 일련번호 (condition seq) | [V] key; label [R] |
| 9001 | 종목코드 | [V] key; label [R] |
| 843 | 삽입삭제 구분: `I` 편입(insert), `D` 이탈(delete) | [V] key; values [R] |
| 20 | 체결시간 `HHMMSS` | [R] |
| 907 | 매도/수 구분 | [R] |

### 6.4 ka10174 — stop real-time (`CNSRCLR`)

Request / response [V] SCRIBD/KR-PYPI:

```json
{"trnm":"CNSRCLR","seq":"1"}
```
```json
{"trnm":"CNSRCLR","seq":"1","return_code":0,"return_msg":""}
```

### 6.5 Condition search limits

- Max simultaneous real-time conditions: unknown for REST (legacy OpenAPI+ was 10). [G]
- One-shot request frequency limit: unknown for REST (legacy was 1 per condition per minute). [G]
- Mock server support for condition search: unknown. [G] probe.

---

## 7. Lifecycle the client should implement (synthesis)

1. Get token via REST `au10001` (see the auth research file).
2. `connect(wss://...:10000/api/dostk/websocket)`.
3. Send `LOGIN`; wait for `trnm=LOGIN`; `return_code != 0` -> close, classify (token vs IP/terminal vs env mismatch), alert, back off.
4. Send REG for account types: `item:[""]`, `type:["00","04"]`; and `0s` with `item:[""]`.
5. Send REG for the watch list (`0B`, optionally `0D`/`0H`/`1h`) in chunks (see limits).
6. Receive loop: `PING` -> echo unchanged; `REAL` -> iterate `data[]` and dispatch on `type`; `REG`/`REMOVE`/`CNSR*` -> resolve the pending control future; `SYSTEM` or unknown -> log (+ alert when it announces session termination).
7. On close / error / watchdog timeout: reconnect with exponential backoff + jitter (1 s -> 60 s cap), fetch a fresh token if the old one is near expiry, re-LOGIN, re-REG the full desired subscription set from local state (the server does not remember subscriptions across connections [R]; YH's client also "re-logs in and restores subscriptions" on reconnect [V] YH).
8. After every reconnect, run the REST reconciliation (open orders, fills, holdings) because 00/04 events during the gap are **not replayed**. [G, strongly recommended]

---

## 8. Registration limits

| Claim | Level | Source |
|---|---|---|
| Up to **100 stock codes per `grp_no`** ("grp_no(그룹 번호) 별 종목코드(최대 100개) 관리 필요") | [V] | KR-PYPI |
| "키움 REST API 는 실시간 웹소켓 구독을 **100종목으로 제한**" (reads as a total cap; the post is about working around it) | [V] | MYIP |
| `grp_no` is a string of at most 4 characters | [V] | ALGO-WS |
| Legacy OpenAPI+: 100 codes and 100 FIDs per registration call | [V] | OAPI+ (legacy, not REST) |
| Number of groups allowed / total cap across groups / per-type counting (does 005930 x {0B,0D} count 1 or 2?) | UNKNOWN | - |
| Max items per single REG message | UNKNOWN | [G] keep each REG at <= 100 codes |

The two [V] claims conflict on whether 100 is per group or per connection/account. **Design for the worst case: <= 100 distinct symbols in total** (watch list + holdings), make the cap a config value, and probe the mock/prod server (register 101+ symbols in one group, then 100 + 100 in two groups, and inspect `return_code`/`return_msg`).

`refresh` semantics [V] ALGO-WS: `"1"` keep existing registrations (default), `"0"` drop existing. Use `"1"` for incremental adds, and `"0"` on a group when rebuilding it. Whether `"0"` clears only that `grp_no` or everything is [R] "that group".

Suggested grouping [G]: grp `"1"` = account + market (`00`, `04`, `0s`), grp `"2"` = holdings quotes, grp `"3"` = candidate watch list. REMOVE needs the same `grp_no` the item was registered under [R].

## 9. Duplicate login / multiple connections

- No source found this session describes the behaviour. UNKNOWN at [V] level.
- [R] (medium confidence): opening a second socket with the same app key kicks the older session, which receives something like
  `{"trnm":"SYSTEM","code":"R10001","message":"동일한 App key로 접속이 되었습니다. 기존 세션은 종료 됩니다."}` and is then closed.
- Consequences if true [G]:
  - Exactly **one** WebSocket per app key. Multiplex quotes, account events and condition search on it.
  - A naive auto-reconnect in two processes (e.g. old container still running during a deploy, or dev laptop + VM) produces an endless kick/reconnect ping-pong. Mitigation: single-instance lock, and on receiving the SYSTEM kick do NOT reconnect immediately: alert via Telegram and back off for minutes.
  - Use a separate app key (mock) for development.
- Whether issuing a new REST token invalidates the token used by the live socket is UNKNOWN (see 10).

## 10. Token expiry while connected, idle rules, reconnection

| Question | Finding | Level |
|---|---|---|
| Token lifetime | about 24 h (`expires_dt` in au10001 response) | [R] |
| REST behaviour on expired token | HTTP 200 with `return_code: 3` (not 401) | [V] YH |
| Does an established socket survive token expiry? | UNKNOWN. The token is only presented at LOGIN, so the session plausibly continues until the server closes it | [G] |
| Does re-issuing a token (au10001) kill the old token / socket? | UNKNOWN | - |
| Server-side daily disconnect / maintenance window | UNKNOWN; expect drops around system maintenance (early morning) | [G] |
| PING interval / timeout | UNKNOWN; missing echo -> silent drop | [V] ALGO-CS for the consequence |
| Are subscriptions kept across reconnects? | No; client must re-LOGIN and re-REG | [V] YH (its client restores them), [R] |
| Is missed 00/04 data replayed? | No | [G] |

Recommended policy [G]:

- Planned daily reconnect in the pre-market job (e.g. 07:50 KST): new token -> new socket -> LOGIN -> REG. Never let the socket outlive its token.
- When the REST token is refreshed intraday (proactive refresh ~60 s before expiry is what YH does [V]), schedule a WS re-login with the new token at a quiet moment rather than waiting for a failure.
- Watchdog: no frame for N seconds (start with 90 s during market hours) -> force reconnect. Outside market hours rely on PING only.
- LOGIN failure with a token-type error -> re-issue the token once, retry; second failure -> alert and stop (avoid lockouts).
- Backoff: 1, 2, 4, ... 60 s with jitter; reset after a connection that stayed up > 60 s.
- Every reconnect triggers the REST reconciliation pass before the agent may trade again.

---

## 11. Explicit unknowns to probe on the mock server (in order)

1. Raw LOGIN success/failure frames (exact keys, numeric vs string `return_code`).
2. Raw PING frame and its interval; what happens when it is not echoed (how long until close, close code).
3. REG reply shape; error reply for a bad type / bad code; effect of `refresh:"0"`.
4. Registration cap: 101 codes in one group; 100 + 100 in two groups; does type count multiply.
5. Account registration with `item:[""]` vs `item:[]` vs omitted; does 00 arrive for REST orders placed by this app and for HTS orders.
6. Full raw `00` frames for 접수 / 체결 (partial + full) / 정정 확인 / 취소 확인 / 거부, to confirm 902, 909, 911, 914, 915, 919 and the text values of 913 and 905.
7. Full raw `04` frame after a fill.
8. `0s` codes actually seen across one full day (which of 0/3/2/4/8/9/a-d/P-V/G-J/X/Y appear on mock; mock is KRX-only so NXT codes may never appear).
9. Second connection with the same app key: what the first one receives (SYSTEM / R10001?) and its close code.
10. Behaviour of a live socket when a new token is issued, and when the token's `expires_dt` passes.
11. Condition search on mock: CNSRLST shape (array-of-arrays?), CNSRREQ rows, real-time `02` pushes, and limits.
12. Whether mock pushes `0B`/`0D` at all outside KRX regular hours.

Build the client so that every unknown FID / trnm / 215 code is logged raw (SQLite `ws_raw_events` table with sampling for 0B/0D) and never raises.

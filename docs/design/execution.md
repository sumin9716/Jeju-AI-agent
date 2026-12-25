# execution.md — 주문 실행·체결·해소·복구·대사 상세 설계

상위 문서: `docs/ARCHITECTURE.md`(이하 "아키텍처"), 계약: `src/kiwoom_agent/core/`. 이 문서는 그 둘이 남겨 둔 것만 적는다. 절 번호만 쓰면 이 문서의 절이고, 아키텍처의 절은 "아키텍처 7.1절"처럼 쓴다. 계약 1.2.0을 기준으로 쓴다. 열린 계약 변경 요청은 없고, 남은 한계는 11절에 적는다.

## 0. 읽기 안내

| 패키지 | 소유 파일(`src/kiwoom_agent/` 기준) | 이 문서에서 읽을 절 | 아키텍처 절 | core 모듈과 심볼 |
|---|---|---|---|---|
| W2-17 포트폴리오 순수 | `portfolio/ledger.py`, `portfolio/funds.py`, `stops/levels.py` | 1, 3, 9.1, 10, 12 | 5.2, 7.3(끝의 식 셋), 10.2 | `money.py` 전부, `models_account.py`(`Position`, `Holding`, `AccountSnapshot`, `EquityPoint`), `models_trading.py`(`Order`, `Fill`, `ReservedTotals`, `BrokerOrder`, `BrokerFill`), `ids.next_position_id`, `enums.py`(`Side`, `PositionOrigin`, `StopKind`, `DiffCode`) |
| W3-05 계좌·대사 | `portfolio/poller.py`, `portfolio/reconciler.py` | 1, 2, 3.1·3.2(호출하는 함수), 5.4(`sync_orders`의 계약), 6.3(`claim`의 반환값), 7, 8, 9.5, 10, 11, 12 | 5.7, 5.8, 7.3, 7.4(3단계), 7.7.1, 8.3(halt), 16(F13·F15·F19·F23·F39~F41·F43·F64) | `ports_services.py`(`PortfolioPort`, `ReconcilerPort`, `TradingStatePort`, `MarketCalendarPort`의 `phase`·`session`·`prev_open_day`, `EventPublisher`, `EventBus`), `errors.py`(`AccountStale`, `CalendarMissing`, `BrokerError`, `NotSupported`), `ports_broker.py`(`BrokerPort`의 조회 5종, `RealtimeSinks.on_balance_event`), `ports_repos.py`(`Tx`, `DatabasePort`, `AccountRepo`, `PositionRepo`, `OrderRepo` 읽기, `IntentRepo.reserved_totals`), `models_account.py` 전부, `models_trading.py`(`OpenOrdersSnapshot`, `FillsSnapshot`, `BrokerOrder`), `money.py`(`krw_from_pct`, `pct_of`), `events.py`(`AccountUpdated`, `ReconcileFinished`, `DiffFound`, `SymbolBlockChanged`, `PositionUpdated`, `LimitBreached`, `EventRecord`) |
| W3-09 실행: 제출 | `execution/intents.py`, `execution/order_manager.py` | 1, 2, 4, 5.3(`on_acked`), 5.6(반환값의 뜻), 8, 9.2, 10, 11, 12 | 5.4, 5.7, 5.8, 5.10, 7.1(1~8·12단계), 7.4(8단계), 7.7.3, 8.1, 8.2, 16(F01~F05·F07·F21·F23·F35·F36·F49·F61) | `ports_services.py`(`IntentSink`, `OrderExecutionPort`, `RiskPort`, `TradingStatePort`, `MarketDataPort`의 `ensure_quote`·`ensure_book`·`status`, `PortfolioPort.ensure_fresh`, `MarketCalendarPort`, `EventPublisher`), `ports_broker.py`(`BrokerPort.place_order`와 `may_send`, `ensure_session`), `ports_repos.py`(`Tx`, `DatabasePort`, `IntentRepo`, `ApprovalRepo`, `OrderRepo`, `AccountRepo.set_block`·`active_blocks`, `BrokerLogRepo`), `models_trading.py` 전부, `models_account.SymbolBlock`, `transitions.py`(`INTENT_TRANSITIONS`, `ORDER_TRANSITIONS`, `apply`, `apply_order`, `intent_result`, `UNCLAIMED_INTENT_STATES`, `CANCELABLE_ORDER_STATES`, `TERMINAL_ORDER_STATES`), `money.notional_krw`, `errors.py`(`classify_order_failure`, `NOT_SENT_GATE_CLOSED`, `Broker*` — 트립와이어는 `BrokerActionMismatch`, 그리고 `MarketDataStale`·`AccountStale`·`CalendarMissing`), `ids.py`(`IdFactory`, `client_key`, `approval_id`, `new_approval_nonce`), `events.py`(`Intent*`, `Order*`, `VerdictRecorded`, `Approval*`, `SymbolBlockChanged`) |
| W3-10 실행: 취소·체결 | `execution/cancels.py`, `execution/fills.py` | 1, 2, 3.1(호출하는 함수), 4.5(`ChainOps`의 계약), 5, 8, 9.3, 10, 11, 12 | 5.7, 5.8, 5.10, 7.1(9~12단계), 7.2(끝의 "부재의 증거력"), 7.3(3단계), 7.7.2, 8.2(취소 시도 기계 포함), 12.2, 16(F05·F06·F17~F19·F23·F37·F38·F42·F44·F64) | `ports_broker.py`(`cancel_order`, `list_open_orders`, `list_fills_today`, `list_order_history`, `RealtimeSinks.on_order_event`), `ports_repos.py`(`Tx`, `DatabasePort`, `OrderRepo`, `IntentRepo`, `PositionRepo`, `AccountRepo.set_block`, `BrokerLogRepo.add_call`), `ports_services.py`(`CostPort`, `ReconcilerPort.request`, `TradingStatePort`, `MarketCalendarPort`, `EventPublisher`, `EventBus`), `models_trading.py`(`Order`, `OrderPatch`, `OrderFilter`, `IntentFilter`, `Fill`, `OrderEvent`, `BrokerOrder`, `BrokerFill`, `OpenOrdersSnapshot`, `FillsSnapshot`, `CancelRequest`, `CancelAck`, `OrderAction*`, `CancelAllOutcome`), `transitions.py`(`ORDER_TRANSITIONS`, `ORDER_ACTION_TRANSITIONS`, `apply_order`, `CANCELABLE_ORDER_STATES`), `money.py`(`notional_krw`, `avg_price`), `errors.py`(`BrokerError`, `BrokerRejected`, `BrokerActionMismatch`, `BrokerAuthExpired`, `BrokerUnavailable`, `NotSupported`, `CalendarMissing`, `LedgerUnavailableError`), `enums.py`(`KiwoomEnv`, `CancelReason`, `OrderActionState`), `events.py`(`FillRecorded`, `OrderUpdated`, `OrderUnknown`, `PositionUpdated`, `SymbolBlockChanged`, `BrokerWireDrift`) |
| W3-11 실행: 해소·복구 | `execution/resolver.py`, `execution/recovery.py` | 1, 2, 4.5(`settle`), 5.4(`sweep`·`adopt`의 계약, `proves_absence`), 5.6(반환값의 뜻), 5.9, 6, 8, 9.4, 10, 11, 12 | 5.7, 7.2, 7.7.1(10·13단계), 7.7.2, 8.2, 16(F01·F03·F19·F35·F36·F44) | `ports_services.py`(`OrderExecutionPort.resolve_unknown`·`recover`의 문서, `ReconcilerPort.request`, `TradingStatePort`, `EventPublisher`, `EventBus`), `ports_broker.py`(`list_open_orders`, `list_fills_today`, `list_order_history`), `ports_repos.py`(`Tx`, `DatabasePort`, `OrderRepo`, `IntentRepo`, `AccountRepo`의 차단·외부 주문), `models_trading.py`(`Order`, `OrderPatch`, `BrokerOrder`, `BrokerFill`, `RecoveryReport`), `transitions.py`(`apply_order`, `LATE_ADOPT_TRIGGERS`), `errors.py`(`NotSupported`, `BrokerError`, `BrokerUnavailable`), `enums.py`(`OrderReason`, `OrderAttribution`, `ResolveAction`, `SymbolBlockReason`), `events.py`(`OrderUpdated`, `OrderResolved`, `OrderUnknown`, `SymbolBlockChanged`) |

모든 패키지의 공통 필독: 아키텍처 4.3~4.5절, 5.7~5.9절, 부록 A의 규칙 1~6. 표에 없어도 공통인 core: `clock.Clock`, `settings.TraderSettings`(각 절이 적은 필드), `timeutil.py`(`trade_date_of`, `seconds_between`, `KST`), `enums.py`, 그리고 `errors.py`의 원장 오류(`LedgerUnavailableError`, `DuplicateKeyError`와 `CONSTRAINT_*`, `StaleStateError`, `NotFound`, `ContractError`). 태스크와 루프의 규약은 2.3절(`runtime.tasks.Supervisor`는 W1-03의 것이고 `ops.md` 3.3절이 정한다), 테스트 도구의 이름은 9절 머리말(`testing.md` 5~6절).

## 1. 범위

**이 문서가 정하는 것**: 위 다섯 패키지의 파일별 공개 시그니처와 생성자, 패키지 사이의 내부 시그니처(2.2절), `propose`·`submit`·취소·재호가의 의사 코드와 트랜잭션 경계(저장소 메서드 순서), 종목별 락, 접수 전 프레임 버퍼, 체결 병합(`ADJ` 포함), 해소기의 일치 함수와 허용 오차, 복구 절차, 일괄 취소, 타이머, 대사 알고리즘과 차이 분류 표, 평균단가·실현손익·가용 현금·매도 가능 수량·보호 가격의 계산식.

**이 문서가 정하지 않는 것**

| 주제 | 정하는 문서 |
|---|---|
| SQL 문장·인덱스·DDL(저장소 메서드의 구현). 이 문서는 메서드 호출 순서와, 문장이 지켜야 할 의미만 적는다(2.8절, 12절 가정 S-1~S-9) | `storage.md` |
| `BrokerPort` 구현, limiter, 실패 분류(`Delivery`·`call_log`), 와이어 이름 전부 | `broker.md` (와이어 리터럴은 `broker/kiwoom/spec.py`와 아키텍처 부록 B에만 있다. 이 문서에는 하나도 없다) |
| 리스크 규칙 B00~B60·S01~S10·P1~P9, 수량·가격 산정, `PricePolicy`를 만드는 설정 해석 | `risk.md` |
| 보호 청산 판정·선점·재무장(`stops/service.py`), 보호 가격 **식의 근거** | `risk.md` (이 문서 3.3절은 `stops/levels.py`의 시그니처와 아키텍처 10.2절의 식을 코드 모양으로 고정한다) |
| 거래 상태 전이, 명령 처리기, 런타임 설정, Supervisor, 시작·종료 순서의 코드 | `ops.md` |
| 승인 CAS(`approve`·`deny`)와 스위퍼(W3-13 `approval/service.py`) | 아키텍처 8.5절이 상태 기계를 고정한다. 이 문서는 `propose`가 승인 요청 행을 만드는 것과 `cancel_open`·`expire_due`의 승인 정리까지만 적는다(4.1절, 12절 N-1·N-2) |
| 가짜 브로커·가상 시계·임시 원장 픽스처 | `testing.md` |

용어: "원장" = SQLite 파일, "살아 있는 주문" = `transitions.LIVE_ORDER_STATES`, "사슬" = 한 의도에 속한 주문들(`seq` 1, 2, …), "스윕" = 미체결 조회 → 당일 체결 조회 → 원장 대조 한 번(5.4절).

## 2. 공통 구조

### 2.1 구성 요소

| 클래스(모듈) | 패키지 | 구현하는 포트 | 루프와 일회성 태스크(`Supervisor` 이름) | 한 줄 책임 |
|---|---|---|---|---|
| `IntentService` (`execution/intents.py`) | W3-09 | `IntentSink` | — | 의도 삽입·판정·예약·승인 요청 행, 미청구 의도 취소·만료 |
| `OrderManager` (`execution/order_manager.py`) | W3-09 | `OrderExecutionPort`(전면) | 제출마다 일회성 `execution.submit:<n>` | 청구, 선기록 2회, 전송, 결과 분류, 사슬(재호가) 정책, 종목별 락, 종료 동결 |
| `FillIngestor` (`execution/fills.py`) | W3-10 | — (`RealtimeSinks.on_order_event`의 수신자) | `execution.fills`, 스윕마다 일회성 `execution.sweep:<n>`, 재확인마다 `execution.recheck:<n>` | WS 프레임 수신함, 접수 전 버퍼, 누적 식별 체결 기장(닫힌 주문 포함), 스윕과 REST 대조, 목록의 증거력, `ADJ` |
| `CancelService` (`execution/cancels.py`) | W3-10 | — (`OrderManager`가 위임) | `execution.lifetimes`, 취소마다 일회성 `execution.cancel:<n>` | 취소 선기록·전송·검증·재시도, 주문 수명·재호가 타이머, 폴링 보조, 일괄 취소, 장 종료 만료 |
| `UnknownResolver` (`execution/resolver.py`) | W3-11 | — (`OrderManager`가 위임) | `execution.resolver` | `UNKNOWN` 해소 R1~R6, 일치 함수, 늦은 발견, 지난 거래일의 `UNKNOWN` 정리, 운영자 해소 |
| `OrderRecovery` (`execution/recovery.py`) | W3-11 | — (`OrderManager`가 위임) | — | 시작 시 주문 복구(아키텍처 7.7.2절) |
| `AccountPoller` (`portfolio/poller.py`) | W3-05 | `PortfolioPort` | — | 계좌 조회(전부-아니면-전무, 체결과 겹친 조회의 판별), `ensure_fresh`, 가용 현금·매도 가능 수량의 입구 |
| `Reconciler` (`portfolio/reconciler.py`) | W3-05 | `ReconcilerPort` | `portfolio.reconcile`, 실행마다 일회성 `portfolio.reconcile-run:<n>` | 대사 실행·단일 비행·디바운스·주기, 차이 분류, 치유·차단, 손실 한도 평가 |

W2-17의 세 파일은 클래스 없이 순수 함수와 값 타입만 내보낸다(3절).

### 2.2 패키지 사이의 내부 시그니처

같은 웨이브의 패키지는 서로를 import하지 않는다(부록 A 규칙 2). 그래서 W3-05·W3-09·W3-10·W3-11은 **상대의 클래스를 이름으로 부르지 않고**, 자기 모듈에 아래 `Protocol`을 선언해 생성자(또는 `bind`)로 주입받는다. 선언은 소비하는 쪽 모듈마다 필요한 메서드만 골라 그대로 옮겨 적는다(구조적 타이핑이라 이름이 달라도 되지만 아래 이름을 쓴다). 이 표가 시그니처의 유일한 원본이다. 인자 타입은 전부 `core` 타입이거나 W2-17(`portfolio/ledger.py`)의 값 타입이다.

```python
# ---- 구현: execution.order_manager.OrderManager  /  소비: fills.py, cancels.py, resolver.py, recovery.py
class ChainOps(Protocol):
    def symbol_lock(self, symbol: str) -> asyncio.Lock: ...
    async def settle(self, tx: Tx, order: Order, *, cancel_reason: CancelReason | None = None) -> bool: ...
    def deadline_of(self, order: Order, intent: OrderIntent) -> tuple[datetime, CancelReason] | None: ...
    async def continue_chain(self, intent_id: str) -> SubmitResult: ...
    def stop_chain(self, intent_id: str) -> None: ...          # 재호가를 더 잇지 않는다(메모리 표지, 4.5절)

# ---- 구현: execution.fills.FillIngestor  /  소비: order_manager.py, resolver.py, recovery.py, portfolio/reconciler.py
class FillOps(Protocol):
    async def on_acked(self, order: Order) -> None: ...
    def hint_for(self, order: Order) -> str | None: ...
    def last_observed_at(self, order_id: int) -> datetime | None: ...
    async def sweep(self, *, symbol: str | None = None, priority: CallPriority = CallPriority.HIGH,
                    source: FillSource = FillSource.REST, eod: bool = False) -> OrderSyncReport: ...
    async def sync_orders(self, open_orders: OpenOrdersSnapshot, fills: FillsSnapshot, *,
                          source: FillSource = FillSource.REST, eod: bool = False,
                          history: Sequence[BrokerOrder] = ()) -> OrderSyncReport: ...
    async def adopt(self, order_id: int, broker_order_no: str, row: BrokerOrder | None,
                    fill_row: BrokerFill | None, *, in_open_list: bool, attribution: OrderAttribution,
                    source: FillSource = FillSource.REST, reason: OrderReason | None = None,
                    in_tx: Callable[[Tx, Order], Awaitable[None]] | None = None) -> Order: ...

# ---- 구현: execution.cancels.CancelService  /  소비: order_manager.py, recovery.py
class CancelOps(Protocol):
    async def cancel(self, order_id: int, reason: CancelReason) -> OrderActionState: ...
    async def cancel_all(self, flt: OrderFilter, reason: CancelReason, *, deadline_at: datetime) -> CancelAllOutcome: ...
    async def expire_day_orders(self, trade_date: date) -> int: ...
    async def resume_actions(self) -> int: ...
    async def drain(self, deadline_at: datetime) -> int: ...

# ---- 구현: execution.resolver.UnknownResolver  /  소비: order_manager.py, recovery.py(같은 패키지), portfolio/reconciler.py
class ResolveOps(Protocol):
    async def resolve_unknown(self, order_id: int, action: ResolveAction,
                              broker_order_no: str | None = None) -> Order: ...
    async def claim(self, report: OrderSyncReport) -> frozenset[str]: ...
    async def close_past_day(self, trade_date: date) -> int: ...   # 지난 거래일의 UNKNOWN(6.4절)

# ---- 구현: execution.recovery.OrderRecovery  /  소비: order_manager.py
class RecoveryOps(Protocol):
    async def recover(self) -> RecoveryReport: ...
```

메서드의 의미는 구현하는 쪽 절에 있다: `ChainOps` 4.5절, `FillOps` 5.1~5.4절, `CancelOps` 5.5~5.9절, `ResolveOps` 6절, `RecoveryOps` 6.5절. `OrderSyncReport`와 `OrderFinding`은 3.1절(W2-17, 이전 웨이브라 import할 수 있다).

모듈 의존(같은 작업 패키지 안의 import만 허용):

| 모듈 | import하는 내부 모듈 | 주입받는 내부 프로토콜 |
|---|---|---|
| `execution/intents.py` | — | — |
| `execution/order_manager.py` | — (`IntentSink`·`PortfolioPort`는 포트로 주입받는다) | `FillOps`(일부), `CancelOps`, `ResolveOps`(일부), `RecoveryOps` — `bind()`로 |
| `execution/fills.py` | `portfolio.ledger` | `ChainOps` |
| `execution/cancels.py` | `execution.fills`(같은 패키지 W3-10) | `ChainOps` |
| `execution/resolver.py` | `portfolio.ledger`(값 타입만) | `ChainOps`, `FillOps`, `cancel: Callable[[int, CancelReason], Awaitable[OrderActionState]]` |
| `execution/recovery.py` | `execution.resolver`(같은 패키지 W3-11) | `ChainOps`, `FillOps`, `CancelOps` |
| `portfolio/poller.py` | `portfolio.funds`, `portfolio.ledger` | — |
| `portfolio/reconciler.py` | `portfolio.poller`, `portfolio.ledger` | `OrderSync`(= `FillOps.sync_orders`), `Claimer`(= `ResolveOps.claim`) — `bind()`로(7.2절) |

조립 순서(조립 루트 `app/trader.py`가 따른다 — 12절 가정 O-4): `IntentService(…, market=market_data)` → `OrderManager` → `AccountPoller` → `Reconciler` → `FillIngestor(chain=order_manager, reconciler=reconciler, orders_visible=parts.visibility.get, mark_orders_visible=parts.visibility.put)` → `CancelService(chain=order_manager, fills=fill_ingestor)` → `UnknownResolver(chain=order_manager, fills=fill_ingestor, cancel=order_manager.cancel)` → `OrderRecovery(...)` → `order_manager.bind(fills=…, cancels=…, resolver=…, recovery=…, portfolio=account_poller)` → `reconciler.bind(order_sync=fill_ingestor, claimer=unknown_resolver)`. `Reconciler`의 생성자는 받은 `poller`에 `poller.bind(reconciler=self)`를 부른다. `bind` 전에 포트 메서드가 불리면 `ContractError`. 생성자와 `bind`는 I/O를 하지 않고 태스크도 만들지 않는다.

조립 루트가 이 영역에서 가져가는 것(`ops.md` 8.1~8.2절의 `TraderApp`·`AppOps`에 넣는다):

| 넣는 자리 | 값 |
|---|---|
| 포트 구현 | `IntentSink` = `IntentService`, `OrderExecutionPort` = `OrderManager`, `PortfolioPort` = `AccountPoller`, `ReconcilerPort` = `Reconciler` |
| `AppOps.before_stream`(11단계, 스트림 시작 전) | `fill_ingestor.start()` |
| `AppOps.start_services`(13단계) | `cancel_service.start()`, `unknown_resolver.start()`, `reconciler.start()`. 앞 줄과 함께 `broker_allowed()`가 참일 때만 부른다(`ops.md` 9.2절) |
| `AppOps.cleanup_tx["reconciles"]`(5단계) | `account_repo.fail_running_reconciles(tx, tx.now)` |
| `AppOps.stop_accepting_orders`(T1) | `order_manager.stop_accepting` |
| `AppOps.drain_order_posts`(T4) | `order_manager.drain` |
| `AppOps.freeze_orders`(T6) | `order_manager.freeze_inflight` |
| `RealtimeSinks` 합성체 | `on_order_event` → `fill_ingestor.on_order_event`, `on_balance_event` → `reconciler.on_balance_event` |
| 런타임 값 공급자 | `OrderManager(notify_accepted=lambda: effective().telegram_notify_order_accepted)`, `Reconciler(daily_loss_limit_pct=lambda: effective().risk_daily_loss_limit_pct)` |
| 브로커 스위치 | `broker_allowed=lambda: app.broker_allowed()`(`ops.md` 8.1절)를 `OrderManager`·`FillIngestor`·`CancelService`·`UnknownResolver`·`Reconciler`의 생성자에 넘긴다. 기본값이 없는 인자다(2.3절) |
| 조회 가시성 | `parts.visibility`의 `get`·`put`(`broker.md` 8.7절)을 `FillIngestor`에 넘긴다(5.4절 "목록의 증거력"). `BrokerParts`를 통째로 넘기지 않는다 |

같은 일을 하는 다른 모양도 내놓는다(조립 루트는 자리마다 **하나만** 쓴다). `start()` 대신 루프 본체를 `LoopSpec`으로 넘길 수 있다: `("execution.fills", fill_ingestor.run, 11단계)`, `("execution.lifetimes", cancel_service.run, 13)`, `("execution.resolver", unknown_resolver.run, 13)`, `("portfolio.reconcile", reconciler.run_loop, 13)` — 전부 `restart=True`, `essential=False`. T6을 수명주기의 한 트랜잭션으로 묶으려면 `freeze_inflight` 대신 그 트랜잭션 안에서 `order_manager.freeze_tx(tx)`를 부른다(4.6절).

### 2.3 동시성

모든 코드는 trader 프로세스의 한 이벤트 루프에서 돈다. 시간은 `Clock` 포트만 쓴다(아키텍처 5.7절의 금지 목록 그대로).

| 이름 | 진입점 | 띄우는 곳 | 하는 일 | 취소·재시작되면 |
|---|---|---|---|---|
| `execution.fills` | `FillIngestor.run()` | `FillIngestor.start()`(11단계, 스트림 시작 전) | 수신함에서 프레임을 꺼내 5.2절 처리 | 수신함은 객체에 남아 다시 뜬 루프가 이어 꺼낸다(프로세스 종료 시 버려도 REST 대조가 채운다) |
| `execution.lifetimes` | `CancelService.run()` | `CancelService.start()`(13단계) | 5.7절 타이머 루프 | 안전(원장에서 다시 계산) |
| `execution.resolver` | `UnknownResolver.run()` | `UnknownResolver.start()`(13단계) | 6.3절 조회 루프 | 안전(추적 기록은 객체에 남는다) |
| `portfolio.reconcile` | `Reconciler.run_loop()` | `Reconciler.start()`(13단계) | 7.5절 주기·디바운스 루프 | 안전(걸린 요청은 객체에 남는다) |
| `execution.submit:<n>` | `OrderManager`의 파이프라인 | `submit`, `continue_chain` | 4.3절 한 번 | T10에서만 취소된다. 그 전에 T4 배수와 T6 동결이 끝나 있다(4.6절) |
| `execution.cancel:<n>` | `CancelService`의 취소 한 건 | `CancelService.cancel` | 5.6절(재시도 포함) | 위와 같음 |
| `execution.sweep:<n>` | `FillIngestor`의 스윕 본체 | `FillIngestor.sweep` | 5.4절의 조회 쌍 + 대조 한 번 | 반영된 주문까지만 남는다(주문마다 자기 트랜잭션) |
| `execution.recheck:<n>` | `FillIngestor`의 재확인 예약 | `FillIngestor.sync_orders` | `RACE_GUARD_S`초 쉰 뒤 `ReconcilerPort.request(ReconcileScope.ORDERS)` 한 번(5.4절). 동시에 하나만 있다 | 안전(폴링 보조와 주기 대사가 같은 일을 한다) |
| `portfolio.reconcile-run:<n>` | `Reconciler`의 실행 본체 | `Reconciler.run` | 7.3절 한 번 | 실행 행이 미종결로 남고 다음 실행의 1단계가 닫는다 |
| `execution.reprice:<n>` | `ChainOps.continue_chain` 한 번 | `CancelService`(5.7절 T4) | 후속 주문 | T10에서만 취소된다 |
| `execution.submit-cancel:<n>`, `execution.resolver-cancel:<n>` | `cancel` 한 번 | `OrderManager`(4.3절 9단계), `UnknownResolver`(6.3절) | 접수·채택 직후의 취소 | 위와 같음 |

**루프 넷**의 본체는 인자 없는 코루틴이다(`run()`, `Reconciler`만 `run_loop()`. 취소로 끝난다). `start()`는 `self._supervisor.spawn(<이름>, self.run)` 한 줄이고(`restart=True`, `essential=False`), 그 이름이 이미 살아 있으면(`supervisor.is_alive(<이름>)`) 아무것도 하지 않는다. 부르는 곳은 조립 루트가 채운 `AppOps`를 통한 `app/lifecycle.py`다(2.2절 표, 12절 O-5). 루프가 뜨기 전에도 포트 메서드(`recover`, `run`, `sweep`, `cancel` 등)는 전부 동작한다 — 시작 10단계가 그렇게 쓴다. 버스 구독은 루프 본체가 진입할 때 `bus.subscribe(topics, handler, name=<루프 이름>)`으로 걸고 `finally`에서 `await subscription.aclose()`로 닫는다(다시 떠도 구독이 겹치지 않는다). 처리기는 깨움 `Event.set`만 한다. 본체 밖으로 빠져나온 예외는 Supervisor가 백오프 뒤 다시 띄운다.

**일회성 태스크**는 `supervisor.launch(name, coro)`로 만든다. `launch`는 같은 이름이 살아 있으면 `ValueError`이므로 이름 끝의 `<n>`은 클래스마다 하나인 `itertools.count(1)`로 매긴다. 오류를 대기자가 받는 스윕 본체만 `on_error="ignore"`로 띄운다. 일회성 태스크를 쓰는 이유: 포트 호출자가 취소돼도 전송과 결과 기록이 끝까지 가야 한다(`OrderExecutionPort.submit`의 문서). 호출자는 `_Flight`(완료 `asyncio.Event`와 결과·예외 칸)의 완료를 `clock.wait_for`로 기다릴 뿐이고, 호출자의 취소·시간 초과는 태스크에 닿지 않는다. 태스크나 퓨처를 직접 `await`하지 않고(기다리던 쪽이 취소되면 대상까지 취소된다) `asyncio.shield`도 쓰지 않는다.

**락과 큐(전부)**

| 이름 | 종류 | 누가 쥐나 | 쥔 채로 하는 일 | 넘칠 때 |
|---|---|---|---|---|
| 종목별 주문 락 `OrderManager.symbol_lock(symbol)` | `asyncio.Lock`(종목당 하나, `dict[str, asyncio.Lock]`, 지우지 않는다) | 제출 파이프라인(4.3절 3~9단계 전체), 취소 한 시도(5.6절 C2~C5), 후속 주문(`continue_chain`) | 원장 쓰기, 전송 직전의 시세·호가(진입이면 계좌까지) 확보, **브로커 POST 한 번**(아키텍처 5.7절이 허용한 예외). 대사·대조·해소는 이 락을 잡지 않으므로 락을 쥔 채 대사를 기다려도 교착이 없다 | — |
| 체결 수신함 | `asyncio.Queue[OrderEvent]`, `maxsize=INBOX_MAX`(2,000) | `on_order_event`가 `put_nowait`, `execution.fills`가 꺼낸다 | — | 새 프레임을 버리고 `lost` 표시 → 소비 태스크가 `ReconcilerPort.request(ReconcileScope.ORDERS)`와 경고 로그(REST 대조가 누적 식별자로 채운다) |
| 접수 전 버퍼 | `dict[str, deque[tuple[OrderEvent, datetime]]]`(종목별, `maxlen=PREACK_BUFFER_MAX`=64) | `execution.fills` | — | 가장 오래된 프레임이 밀려난다(로그) |
| 제출·취소 진행표 | `dict[str, _Flight]`(의도 id), `dict[int, _Flight]`(주문 id) | `OrderManager`, `CancelService` | — | 동시에 진행 중인 수는 살아 있는 종목 수를 넘지 못한다(종목당 살아 있는 주문 하나) |
| 대사 요청 | 범위별 가장 이른 실행 시각 하나(`dict[ReconcileScope, datetime]`) | `Reconciler.request` | — | 합쳐진다(7.5절) |

**브로커 스위치** `broker_allowed: Callable[[], bool]`: 조립 루트가 넘기는 동기 함수이고 부를 때의 값을 준다(`ops.md` 8.1절: 계좌 확인이 끝나기 전, 안전 모드, 계좌 불일치에서 거짓). 거짓인 동안 이 영역은 브로커를 부르지 않고, 브로커에서 읽은 것을 원장에 쓰지 않는다.

| 곳 | 거짓이면 |
|---|---|
| `submit`(`_gate`), `continue_chain`, 전송 직전의 `may_send` | `BLOCKED(broker_not_allowed)` / 사슬을 닫는다 / 보내지 않는다(4.3·4.5절) |
| `FillIngestor.sweep` | 부르지 않고 `BrokerUnavailable`을 올린다 |
| `CancelService.cancel` | 시도를 기록하지 않고 `NOT_SENT`(`permits_cancel()`이 거짓일 때와 같다) |
| `expire_day_orders`, `close_past_day`, `UnknownResolver`의 조회 | 아무 행도 닫지 않는다(0) / 조회하지 않는다. `resolve_unknown`의 채택은 `BrokerUnavailable` |
| `Reconciler.run` | 호출도 원장 행도 없이 `ReconcileRun(outcome=FAILED, error="broker_not_allowed")`(7.2절). 조회가 끝난 직후에도 한 번 더 본다 |
| 루프 넷 | 본체는 떠 있지만 `reconcile_light_interval_s`마다 이 값을 다시 볼 뿐이다. `execution.fills`는 수신함을 비우지 않고 둔다 |

체결 기장(5.2절)과 REST 대조(5.4절), 해소(6절)는 **종목 락을 잡지 않는다**. POST가 끝나기를 기다리면 안 되기 때문이다. 대신 이 경로들의 쓰기 트랜잭션은 **트랜잭션 안에서** 대상 주문을 다시 읽고(`orders.get(order_id, tx)`) 그 행으로 판단한 뒤 `from_states`를 가진 CAS로 쓴다. 쓰기 트랜잭션은 `DatabasePort.write`가 한 줄로 세우므로 읽기와 CAS 사이에 행이 바뀌지 않는다(이 경로에서 CAS가 0행이면 버그이고 `ContractError`다). 락을 쥔 제출·취소 경로는 트랜잭션 밖에서 읽은 행으로 POST를 하므로, 결과를 쓸 때 CAS가 0행일 수 있고 그 처리는 4.4절과 5.6절에 있다.

### 2.4 트랜잭션 규약

1. `DatabasePort.write(fn, …)`의 `fn`은 통째로 다시 실행될 수 있다. `fn` 안에서는 메모리 상태를 바꾸지 않고, 커밋 뒤에 할 일은 `tx.after_commit(hook)`으로만 등록한다(훅은 동기 함수이며 깨우기만 한다: `Event.set`, `ReconcilerPort.request`).
2. `fn` 안에서 await하는 것은 저장소 메서드, `EventPublisher.append`뿐이다. 브로커·시세·비용 추정(`CostPort`)·리스크 뷰는 **트랜잭션 전에** 끝낸다.
3. 모든 상태 전이는 `transitions.apply`(주문은 `apply_order`)로 다음 상태를 구한 뒤 저장소 CAS로 쓴다. 같은 트랜잭션에서 이벤트를 남긴다(2.5절).
4. 시각은 `tx.now`를 쓴다(`created_at`, `sent_at`, `closed_at`, 이벤트). 브로커가 준 시각(`OrderAck.accepted_at`, `BrokerFill.last_exec_at`)은 그 필드에만 쓴다.
5. `durable`·`critical` 사용처(이 표 밖에서는 둘 다 `False`):

| 트랜잭션 | `durable` | `critical` | 실패하면 |
|---|---|---|---|
| 선기록 1(4.3절 6단계) | 예 | 아니오 | 주문은 없다. `SubmitResult.BLOCKED`(의도는 `APPROVED`로 남는다) |
| 선기록 2(4.3절 8단계) | 예 | 아니오 | 전송하지 않는다. `ABORT_BEFORE_SEND`를 시도하고, 그것도 실패하면 행은 `PENDING_SUBMIT`으로 남아 복구가 닫는다 |
| 전송 결과(4.4절) | 아니오 | 예 | 4.4절 "결과 기록 실패" |
| 취소 선기록(5.6절 C3) | 예 | 아니오 | 취소를 보내지 않는다. `NOT_SENT` 반환 |
| 취소 결과(5.6절 C5) | 아니오 | 예 | 시도 행이 `SENDING`으로 남는다 → 수명 루프와 복구가 `UNKNOWN`으로 돌려 검증한다 |
| 체결 기장(5.2·5.4절) | 아니오 | 예 | 그 관측을 버린다. 다음 프레임·스윕이 같은 누적 식별자로 다시 넣는다 |
| 종료 동결(4.6절 `freeze_inflight`) | 예(아키텍처 7.7.3절 T6의 "내구성") | 예 | 예외를 그대로 올린다(수명주기가 단계 실패로 적는다). 재시작 복구가 같은 결과를 낸다 |
| 그 밖(의도 삽입, 해소, 대사 저장 등) | 아니오 | 아니오 | 각 절 |

6. `LedgerUnavailableError`는 포트 문서가 허용한 곳(`IntentSink.propose`)에서만 밖으로 나간다. `submit`은 `SubmitResult`로, `cancel`은 `OrderActionState`로, `Reconciler.run`은 `outcome=FAILED`로, `recover`는 `halt(LEDGER_FAULT)`와 `clean=False`로 바꾼다(6.5절).

### 2.5 이벤트 규약

모든 이벤트는 상태를 바꾼 트랜잭션 안에서 `EventPublisher.append(tx, NewEvent(...))`로 낸다. 공통 필드: `symbol`은 그 종목, `trade_date`는 주문·의도의 `trade_date`, `correlation`은 의도 id(주문·체결·의도 이벤트), 대사 이벤트는 `None`. `subject`는 주문 이벤트면 `str(order.id)`, 의도 이벤트면 `intent_id`, 체결이면 `str(fill_id)`, 종목 차단이면 종목 코드, 대사면 `str(reconcile_id)`.

| 이벤트(payload 클래스) | 내는 곳 | `summary_ko` 틀 | `notify` |
|---|---|---|---|
| `IntentCreated` | `IntentService.propose` | `"{symbol} {매수\|매도} 의도 {state}"` | — |
| `IntentUpdated` | `IntentService`(취소·만료), `OrderManager`(청구, 재검사 거부, `settle`) | `"의도 {state}{ ·result}{ ·state_reason}"` | — |
| `VerdictRecorded` | `IntentService`(`GATE`), `OrderManager`(`PRESUBMIT`) | `"리스크 판정 {decision}{ ·reason_code}"` | — |
| `ApprovalRequested` | `IntentService.propose` | `"승인 요청 #{approval_no}: {symbol} {qty}주"` | 카탈로그가 항상 |
| `ApprovalDecided`(`status=CANCELED`) | `IntentService.cancel_open` | `"승인 요청 취소"` | 카탈로그가 항상 |
| `OrderCreated` | `OrderManager`(선기록 1) | `"{symbol} {side} {qty}주 주문 기록(seq {seq})"` | — |
| `OrderUpdated` | `OrderManager`, `CancelService`, `FillIngestor`, `UnknownResolver`, `OrderRecovery` | `"주문 {state}{ ·state_reason} 체결 {filled_qty}/{qty}"` | 접수(`SUBMITTED`) 전이에서 `notify_accepted()`(4.2절)가 참이면 `True`. 거부·`needs_operator`는 카탈로그의 payload 규칙이 알린다(같은 주문·상태는 10분에 한 번) |
| `OrderUnknown` | `OrderManager`(4.4절, 4.6절), `OrderRecovery` | `"{symbol} 주문 결과를 알 수 없음 — 해소 시작"` | 카탈로그가 항상 |
| `OrderResolved` | `UnknownResolver` | `"UNKNOWN 해소: {state}{ ·attribution}"` | 카탈로그가 항상 |
| `FillRecorded` | `FillIngestor` | `"{symbol} {side} {qty}주 @ {price} (누적 {cum_qty_after})"`; `ADJ`는 `"{symbol} 체결 금액·비용 보정"` | 카탈로그의 payload 규칙(수량이 있는 체결만. `ADJ`는 알리지 않는다) |
| `PositionUpdated` | `FillIngestor`, `Reconciler`(입양·보정) | `"{symbol} 보유 {qty}주 평균 {avg_cost}"` | — |
| `SymbolBlockChanged` | `OrderManager`, `FillIngestor`, `UnknownResolver`, `OrderRecovery`, `Reconciler` | `"{symbol} 차단 {reason}({scope}) {설정\|해제}"` | 카탈로그가 항상 |
| `AccountUpdated`, `ReconcileFinished`, `DiffFound`, `LimitBreached` | `Reconciler` | 7.3절 | 카탈로그 규칙 |
| `BrokerWireDrift` | `FillIngestor`(5.2절의 교차 확인 불일치. `subject=str(order.id)`) | `"체결 프레임의 건별 수량이 누적 증가분과 다름"` | 카탈로그 규칙(필수 키 누락이 아니라서 Telegram으로는 가지 않는다) |

아키텍처 6.7절의 "생산자" 열은 대표 이름이다. `risk.symbol_block_changed`를 `OrderManager`·`FillIngestor`·`OrderRecovery`도 내고, `account.updated`를 `Reconciler`가 저장 트랜잭션에서 내고, `position.updated`를 `portfolio/ledger.py`의 계산 결과를 저장하는 쪽(`FillIngestor`, `Reconciler`)이 내는 것은 그 표의 세분이지 변경이 아니다("모든 전이는 같은 트랜잭션에서 이벤트를 남긴다"는 아키텍처 8절 머리말을 따른 결과다). `broker.wire_drift`는 파서 말고 `FillIngestor`도 낸다 — 건별 수량과 누적 증가분의 대조는 원장의 `filled_qty`를 아는 쪽만 할 수 있다(아키텍처 부록 B의 `WS_FILL_QTY_SOURCE` 행, `broker.md` 가정 A-E3).

`FillRecorded.qty`와 `price`: `ADJ` 행은 `qty=0`, `price=None`.

### 2.6 타이머 표

| 타이머 | 기준 시각 | 길이(설정, 기본값) | 소유 | 만료되면 |
|---|---|---|---|---|
| 제출 대기 | `submit()` 진입 | `wait_s` 또는 `exec_submit_wait_s`(3.0) | `OrderManager.submit` | `SubmitResult.PENDING` 반환(파이프라인은 계속) |
| 주문 POST 전체 기한 | 선기록 2 직전의 `clock.now()` | `kiwoom_order_total_timeout_s`(12.0) | `OrderManager`(값을 `place_order(deadline_at=…)`에 넘긴다) | 브로커 어댑터가 `BrokerNotSent(cause_kind="limiter_timeout")` 또는 애매한 결과를 낸다 |
| 취소 POST 전체 기한 | 취소 선기록 직전 | `kiwoom_order_total_timeout_s`(12.0) | `CancelService` | 같음 |
| 조회 기한(스윕·해소·대사의 호출마다) | 호출 직전 | `kiwoom_query_total_timeout_s`(20.0) | 호출하는 쪽 | `BrokerError` → 그 스윕·관측·실행 무효 |
| 진입 주문 수명 | `Order.acked_at` | `intent.price_policy.ttl_s`(리스크가 `exec_entry_marketable_ttl_s` 20 / `exec_entry_passive_ttl_s` 120에서 정한다) | `execution.lifetimes` | 취소(`CancelReason.TTL`) |
| 청산 주문 재호가 | `Order.acked_at` | `max(price_policy.reprice_after_s, exec_reprice_min_interval_s(5))` | `execution.lifetimes` | 다음 단계가 있으면 취소(`REPRICE`) → 확인 뒤 후속 주문. 없으면 아래 줄 |
| 청산 주문 수명(마지막 단계) | `Order.acked_at` | `price_policy.ttl_s` | `execution.lifetimes` | 취소(`TTL`) |
| 취소 한 호출의 대기 | `cancel()` 진입 | `exec_cancel_all_deadline_s`(60) | `CancelService.cancel` | 그때까지의 마지막 시도 상태를 돌려준다(취소 태스크는 계속) |
| 취소 확인 대기 | 취소 접수(`ACKED`) | `exec_cancel_confirm_timeout_s`(5) × `CANCEL_VERIFY_SWEEPS`(2) | `CancelService` | `ACKED`인 채 반환, 이후 수명 루프가 폴링 주기로 재검증 |
| 거부된 취소의 재시도 | 시도의 종결(`REJECTED`) | `exec_cancel_confirm_timeout_s`(5) | 취소 태스크 | 다음 시도(보낸 시도 최대 `CANCEL_MAX_ATTEMPTS`) |
| 보내지 못한 취소의 재시도 | 시도의 종결(`NOT_SENT`), 연달아 k번째 | `min(CANCEL_UNSENT_RETRY_MAX_S, max(exec_cancel_confirm_timeout_s × 2^(k−1), 오류의 retry_after_s))` | 취소 태스크 | 다음 시도(횟수 제한 없음, 5.6절 C7) |
| 취소 미확정 경보 | 마지막 취소 시도의 `sent_at`(하나도 보내지 못했으면 취소 요청을 받은 때) | `exec_cancel_all_deadline_s`(60) | `execution.lifetimes`, 취소 태스크 | 주문 `needs_operator=True` + 알림. 확인·재시도는 계속한다 |
| 폴링 보조 | 주문별 마지막 관측(`FillOps.last_observed_at`) | `exec_order_poll_interval_s`(10) | `execution.lifetimes` | 스윕 1회 |
| 부재(또는 닫힌 주문의 재등장) 재확인 | 그것을 처음 본 대조 | `RACE_GUARD_S`(5) | `execution.recheck:<n>` | `request(ORDERS)`(5.4절) |
| 지난 거래일의 주문 | 직전 시도 | `reconcile_full_interval_s`(300) | `execution.lifetimes`, `execution.resolver` | `expire_day_orders(오늘 − 1일)`, `close_past_day(오늘 − 1일)`을 다시(5.9·6.4절) |
| 일괄 취소 기한 | 호출자가 준 `deadline_at`(명령 처리기 기본 `now + exec_cancel_all_deadline_s`) | — | `CancelService.cancel_all` | 그때까지의 집계를 반환(취소 태스크는 계속) |
| `UNKNOWN` 첫 조회 | 추적 시작 | `exec_unknown_first_probe_delay_s`(2) | `execution.resolver` | 조회 1회 |
| `UNKNOWN` 조회 주기 | 직전 조회 종료 | `exec_unknown_probe_interval_s`(5) | 같음 | 조회 1회 |
| 부재 증명 창 | `base_at`(6.1절) | `exec_unknown_absence_window_s`(20) | 같음 | 조건이 맞으면 R5 |
| 해소 한계 | `base_at` | `exec_unknown_max_age_s`(120) | 같음 | R6(`needs_operator`) |
| 접수 전 버퍼 보존 | 프레임 수신 시각 | `exec_unknown_match_window_s`(30) | `execution.fills` | 버리고 대사를 요청한다(5.3절) |
| 대사 디바운스 | 첫 요청 | `reconcile_event_debounce_s`(2) | `portfolio.reconcile` | 실행 |
| 계좌 조회 전의 대기 | 마지막으로 기록한 체결의 `recorded_at` | `RACE_GUARD_S`(5) | `Reconciler`의 실행 본체 | 계좌 조회를 시작한다(7.3절 2단계) |
| 미확정 보유 차이의 재확인(실행 안) | 직전 대조가 끝난 때 | `RACE_GUARD_S`(5) | 같음 | 조회와 대조를 다시(7.3절 8단계) |
| 브로커 스위치 확인 | `broker_allowed()`가 거짓인 동안 | `reconcile_light_interval_s`(60) | 루프 넷 | 다시 본다(2.3절) |
| 주문·체결 범위 주기 | 직전 `ORDERS` 이상 실행 종료 | `reconcile_light_interval_s`(60), 살아 있는 주문이 있을 때만 | `portfolio.reconcile` | `run(ORDERS, SCHEDULE)` |
| 전체 주기 | 직전 `FULL` 이상 실행 종료 | `reconcile_full_interval_s`(300), 단계가 `OPENING_AUCTION`·`CONTINUOUS`·`CLOSING_AUCTION`일 때만 | `portfolio.reconcile` | `run(FULL, SCHEDULE)` |
| 결과 기록 재시도 | 실패 직후 | `PENDING_OUTCOME_RETRY_S`(1.0) 간격 | `OrderManager` | 4.4절 |

### 2.7 모듈 상수

설정 카탈로그에 없고 운영자가 바꿀 이유가 없는 값은 모듈 상수다(아키텍처 본문의 숫자이거나 내부 용량). 새 설정 요청은 없다.

| 상수(모듈) | 값 | 근거 |
|---|---|---|
| `RACE_GUARD_S` (`execution/fills.py`, `portfolio/reconciler.py`에 각각) | 5 | 아키텍처 7.3절 3·5단계의 5초("`fetch_started_at − 5초`", 연속한 두 부재의 최소 간격) |
| `INBOX_MAX`, `PREACK_BUFFER_MAX` (`execution/fills.py`) | 2000, 64 | 2.3절 |
| `CANCEL_MAX_ATTEMPTS`, `CANCEL_VERIFY_SWEEPS`, `CANCEL_UNSENT_RETRY_MAX_S` (`execution/cancels.py`) | 3, 2, 30.0 | 아키텍처 5.10절: 3은 **보낸**(접수·거부·애매) 시도의 상한이지 `attempt` 번호의 상한이 아니다. 나머지 둘은 5.6절 C6·C7 |
| `MIN_CLEAN_OBSERVATIONS` (`execution/resolver.py`) | 2 | 아키텍처 7.2절 R5의 "연속" |
| `PENDING_OUTCOME_RETRY_S` (`execution/order_manager.py`) | 1.0 | 4.4절 |
| `ACCOUNT_AGE_MARGIN_S`, `PROTECTIVE_QUOTE_MAX_AGE_S` (`execution/order_manager.py`) | 15, 10 | 아키텍처 7.1절 4단계의 두 숫자 |
| `FILL_DRIFT_API_ID`, `DRIFT_MIN_INTERVAL_S` (`execution/fills.py`) | `"websocket"`, 3600 | 5.2절의 `BrokerWireDrift`. 앞의 값은 `broker.md`의 `WS_DRIFT_ID`와 같은 표시용 이름이며 와이어 이름이 아니다 |

### 2.8 SQL 의미 — 저장소 문장이 지켜야 할 모양

이 영역은 SQL을 직접 쓰지 않고 `core/ports_repos.py`의 메서드만 부른다. 문장의 최종 본문과 등록부 id는 `storage.md`가 가진다. 아래는 이 영역의 알고리즘이 **기대는 술어**다(컬럼 이름은 `core` 모델의 필드 이름, 테이블·인덱스 이름은 아키텍처 9.2절). 두 문서가 어긋나 보이면 `storage.md`의 문장이 이 술어를 만족하는지로 판정하고, 만족하지 못하면 `docs/requests/`로 올린다.

| 메서드 | 문장의 모양 | 이 영역이 기대는 것 |
|---|---|---|
| `IntentRepo.insert` | `INSERT INTO order_intents (…) VALUES (…) ON CONFLICT(intent_id) DO NOTHING` → 영향 1행이면 `True` | `propose`의 멱등 |
| `IntentRepo.claim_for_submit` | `UPDATE order_intents SET state='SUBMITTING', updated_at=:now WHERE intent_id=:id AND state='APPROVED' AND valid_until > :now` | 청구는 정확히 한 번. 예약은 그대로 둔다 |
| `IntentRepo.cas_state` | `UPDATE order_intents SET state=:to, <patch에 설정된 필드>, updated_at=:now WHERE intent_id=:id AND state IN (:from…)` | 종결과 예약 해제가 한 문장 |
| `IntentRepo.expire_due` | `UPDATE order_intents SET state='EXPIRED', state_reason='valid_until_passed', reserved_cash_krw=0, reserved_qty=0, updated_at=:now WHERE state IN ('AWAITING_APPROVAL','APPROVED') AND valid_until <= :now RETURNING *` | `SUBMITTING`은 건드리지 않는다 |
| `IntentRepo.reserved_totals` | 예약: `SELECT COALESCE(SUM(i.reserved_cash_krw),0) FROM order_intents i WHERE i.state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING') AND (:as_of IS NULL OR NOT EXISTS (SELECT 1 FROM orders o WHERE o.intent_id=i.intent_id AND o.acked_at IS NOT NULL AND o.acked_at <= :as_of AND o.state IN ('SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING')))`. 수량: 같은 술어로 `SUM(i.reserved_qty) GROUP BY i.symbol`. 지출(`spent_cash_krw`): `SELECT COALESCE(SUM(o.filled_amount_krw + o.fee_krw),0) FROM orders o JOIN order_intents i ON i.intent_id=o.intent_id WHERE o.side='BUY' AND o.acked_at > :as_of AND o.state IN (<종결 상태>) AND i.state NOT IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING')`(`:as_of`가 NULL이면 0). 예약과 지출은 **한 문장**으로 읽는다 | 스냅샷 이전에 접수돼 **지금도 브로커에 살아 있는** 매수는 브로커의 주문 가능 금액에 이미 반영됐으므로 두 번 빼지 않는다(3.2절). 이미 끝난 앞 주문은 근거가 아니다(`storage.md` 7.6절과 같은 술어). 의도가 끝나는 순간 예약은 0이 되므로, 스냅샷 뒤에 접수돼 다 체결된 매수는 그때부터 지출로 센다 — 의도가 열려 있으면 예약만, 끝났으면 지출만이라 겹치지도 새지도 않는다 |
| `OrderRepo.insert_pending` | `INSERT INTO orders (…, state='PENDING_SUBMIT') VALUES (…)`. 유일 위반은 `ux_orders_one_live_per_symbol` 또는 `ux_orders_client_key`를 `DuplicateKeyError.constraint`로 구분 | 종목당 살아 있는 주문 하나(4.3절 6단계의 `BLOCKED`) |
| `OrderRepo.cas_state` | `UPDATE orders SET state=:to, <patch에 설정된 필드>, updated_at=:now WHERE id=:id AND state IN (:from…)`. `:to`가 `:from`에 있어도 된다 | 모든 주문 전이. `broker_order_no` 중복은 `ux_orders_broker_no` |
| `OrderRepo.insert_fill` | `INSERT INTO fills (…) VALUES (…) ON CONFLICT DO NOTHING` → 영향 1행이면 `True`. 충돌 대상은 `ux_fills_cum`, `ux_fills_exec_no`, `ux_fills_adj` 셋 모두 | 같은 누적 수량의 체결은 경로가 달라도 한 번만(5.2·5.4절). **`False`면 호출자는 그 트랜잭션에서 주문·포지션을 건드리지 않는다** |
| `OrderRepo.insert_action` / `cas_action` | `INSERT INTO order_actions (…)`(`UNIQUE(order_id, attempt)`) / `UPDATE order_actions SET state=:to, <patch> WHERE id=:id AND state IN (:from…)` | `attempt`는 주문별 일련번호이고 상한이 없다(보내지 못한 시도도 한 행이다). 보낸 시도의 상한은 서비스가 센다(5.6절 C2) |
| `OrderRepo.live` | `SELECT … FROM orders WHERE state IN (살아 있는 6개) [AND symbol=:symbol] ORDER BY id` | 수명 루프·일괄 취소·대사의 대상 집합 |
| `PositionRepo.upsert` | `INSERT INTO positions (…) VALUES (…) ON CONFLICT(symbol) DO UPDATE SET <전 컬럼>` | 포지션 행은 종목당 하나이고 지우지 않는다. 계산은 `portfolio/ledger.py`가 끝낸 값을 그대로 쓴다 |
| `AccountRepo.set_block` | `INSERT INTO symbol_blocks (…) VALUES (…) ON CONFLICT(symbol, reason) WHERE cleared_at IS NULL DO NOTHING` → 영향 1행이면 `True` | 같은 사유의 차단은 한 행. `True`일 때만 `SymbolBlockChanged`를 낸다 |
| `AccountRepo.clear_block` | `UPDATE symbol_blocks SET cleared_at=:at, cleared_by=:by WHERE symbol=:symbol AND reason=:reason AND cleared_at IS NULL` | 영향 1행일 때만 `SymbolBlockChanged(active=False)` |
| `AccountRepo.upsert_foreign_order` | `INSERT INTO foreign_orders (…) VALUES (…) ON CONFLICT(trade_date, broker_order_no) DO UPDATE SET qty, price, filled_qty, remaining_qty, last_seen_at = excluded.*, status = CASE WHEN status='ADOPTED' THEN status ELSE excluded.status END, suspected_duplicate = suspected_duplicate OR excluded.suspected_duplicate` → 새 행이면 `True`. `first_seen_at`은 바꾸지 않는다 | 6.2절의 "보낸 시각 이전에 처음 본 외부 주문" 판정. **새 행 여부(`True`)가 차단·차이를 번호당 한 번만 만드는 기준이다**(7.3절 6단계) |
| `AccountRepo.begin_reconcile` / `finish_reconcile` | `INSERT INTO reconcile_runs (…, outcome NULL)` / `UPDATE reconcile_runs SET outcome=:o, finished_at=:at, calls=:c, diffs=:d, error=:e WHERE id=:id AND outcome IS NULL` | 실행 행은 한 번만 닫힌다 |
| `AccountRepo.fail_running_reconciles` | `UPDATE reconcile_runs SET outcome='FAILED', finished_at=:at, error='interrupted' WHERE outcome IS NULL` → 영향 행 수 | 고아 실행 행(이전 프로세스, 저장 실패, 취소된 실행)을 닫는다. 부르는 곳은 둘이고 멱등이다: 시작 5단계의 정리(2.2절 표)와 7.3절 1단계 |

이 영역은 `OrderRepo.insert_adopted`를 부르지 않는다: `UNKNOWN`의 채택은 기존 주문 행의 CAS이고(5.4절 `adopt`), 외부 주문은 원장의 주문으로 받아들이지 않고 `foreign_orders`에만 적는다.

## 3. W2-17 — 포트폴리오 순수 계산

세 파일 모두 **순수**하다: 입출력·시계·저장소·로깅이 없고, `core`와(필요하면) 서로만 import한다. 금액·수량은 `int`, 비율은 `Decimal`(`*_pct`는 2.5 = 2.5%)이며 `float`는 쓰지 않는다. 나눗셈은 아래에 적힌 방향으로만 한다.

### 3.1 `portfolio/ledger.py`

```python
class FillEffect(NamedTuple):
    position: Position            # 적용 뒤의 행. 호출자가 그대로 PositionRepo.upsert 한다
    realized_pnl_krw: int | None  # 매도(또는 매도 주문의 보정)면 이번 건의 순실현손익, 매수면 None
    opened: bool                  # 수량 0 → 양수(새 position_id가 매겨졌다)
    closed: bool                  # 수량 양수 → 0
    shortfall_qty: int            # 원장 보유보다 많이 팔린 수량(정상은 0)

def apply_fill(position: Position | None, *, symbol: str, side: Side, qty: int, amount_krw: int,
               fee_krw: int, tax_krw: int, trade_date: date, at: datetime,
               origin: PositionOrigin = PositionOrigin.AGENT) -> FillEffect: ...
def apply_adjustment(position: Position | None, *, side: Side, d_amount_krw: int, d_fee_krw: int,
                     d_tax_krw: int, trade_date: date, at: datetime) -> FillEffect: ...
def adopt_external(previous: Position | None, holding: Holding, *, trade_date: date,
                   seen_at: datetime, at: datetime) -> Position: ...
def align_to_broker(position: Position, broker_qty: int, broker_avg_cost: Decimal | None, *,
                    at: datetime) -> tuple[Position, int, int]: ...      # (새 행, delta_qty, delta_krw)
def mark_broker_seen(position: Position, *, broker_qty: int, broker_sellable_qty: int,
                     seen_at: datetime) -> Position: ...
def equity_point(snapshot: AccountSnapshot, positions: Sequence[Position], *, at: datetime,
                 trade_date: date) -> EquityPoint: ...

class OrderFinding(NamedTuple):       # 주문 대조가 찾은 이상(차이 초안). 7.4절 표로 처리된다
    code: DiffCode                    # FILL_EXCESS, SIDE_MISMATCH, ORDER_MISMATCH, 또는 FOREIGN_ORDER(닫힌 우리 주문이 살아 있음)
    symbol: str
    order_id: int | None
    ledger: JsonObject                # → ReconcileDiff.ledger_json
    broker: JsonObject                # → ReconcileDiff.broker_json

class OrderSyncReport(NamedTuple):    # FillOps.sync_orders / sweep 의 결과
    symbol: str | None                # 조회 범위. None = 전 종목
    fetch_started_at: datetime        # 미체결 조회를 시작한 시각(관측 쌍의 기준 시각 T)
    server_time: datetime | None      # 쌍의 마지막 응답이 준 서버 시각(체결 조회, 없으면 미체결 조회)
    fills_applied: int                # 새로 넣은 EXEC 행 수
    orders_closed: int                # 이 대조로 종결된 주문 수
    healed_order_ids: tuple[int, ...] # REST가 빠진 체결을 채운 주문(FILL_GAP 기록용)
    findings: tuple[OrderFinding, ...]
    unknown: tuple[BrokerOrder, ...]          # 원장이 번호를 모르는 미체결 주문
    unknown_fills: tuple[BrokerFill, ...]     # 원장이 번호를 모르는 당일 체결 행
    unknown_history: tuple[BrokerOrder, ...]  # 원장이 번호를 모르는 주문 내역 행(EOD에서만 채워진다)
    proves_absence: bool              # 이 조회가 우리 주문을 보여 준다는 것이 확인됐는가(5.4절). 거짓이면 "없음"은 증거가 아니다
    absent: tuple[int, ...]           # 미체결 목록에 없지만 이 대조가 닫지 않은 살아 있는 주문의 id
```

**`apply_fill`** — 입력 전제: `qty > 0`, `amount_krw ≥ 0`, `fee_krw ≥ 0`, `tax_krw ≥ 0`(어기면 `ValueError`). 기호: 적용 전 행의 `qty0`, `cost0 = cost_basis_krw`, `pool0 = buy_fee_pool_krw`(행이 없으면 모두 0).

1. 당일 실현손익의 날짜 넘김: `today0 = position.realized_pnl_today_krw`(단 `position.realized_trade_date != trade_date`이면 0). 결과 행의 `realized_trade_date = trade_date`.
2. **매수**:
   - `qty0 == 0`이면 새 포지션: `position_id = ids.next_position_id(position.position_id if position else None, symbol, trade_date)`, `opened_at = at`, `origin = origin`, `opened = True`. 브로커 관측 필드(`broker_qty`, `broker_sellable_qty`, `broker_seen_at`)는 이전 행 값을 그대로 둔다(없으면 `None`).
   - `qty' = qty0 + qty`, `cost' = cost0 + amount_krw`, `pool' = pool0 + fee_krw`, `avg_cost' = money.avg_price(cost', qty')`. `realized_pnl_krw = None`.
3. **매도**: `covered = min(qty, qty0)`, `shortfall_qty = qty − covered`.
   - `covered == 0`이면 수량·원가는 그대로, `realized = −fee_krw − tax_krw`(비용만 실현). 아래 식에서 `cost_out = fee_out = amount_cov = 0`으로 둔 것과 같다.
   - `cost_out = cost0 × covered // qty0`, `fee_out = pool0 × covered // qty0`(정수 내림. `covered == qty0`이면 정확히 `cost0`, `pool0`이라 닫힌 포지션에 잔돈이 남지 않는다).
   - `amount_cov = amount_krw × covered // qty`.
   - `realized = amount_cov − cost_out − fee_out − fee_krw − tax_krw`.
   - `qty' = qty0 − covered`, `cost' = cost0 − cost_out`, `pool' = pool0 − fee_out`, `avg_cost' = money.avg_price(cost', qty')`(단 `qty' == 0`이면 `Decimal(0)`), `closed = (qty0 > 0 and qty' == 0)`.
   - `realized_pnl_today' = today0 + realized`, `realized_pnl_krw = realized`.
4. `updated_at = at`. `position_id`·`opened_at`·`origin`은 매도와 추가 매수에서 바뀌지 않는다.

**`Position.updated_at`의 뜻(이 영역의 불변식)**: 수량·원가가 체결이나 보정으로 **마지막에 바뀐 시각**이다. 브로커 관측만 갱신하는 `mark_broker_seen`은 `updated_at`을 건드리지 않는다. 3.2절의 신선도 판정이 이것에 기댄다.

**골든 벡터**(테스트 `test_ledger.py`가 그대로 쓴다. 수수료·세금은 입력이다):

| # | 입력 | 적용 뒤 `qty` / `cost_basis_krw` / `buy_fee_pool_krw` / `avg_cost` | `realized_pnl_krw` |
|---|---|---|---|
| 1 | 매수 10주, 금액 700,000, 수수료 105 | 10 / 700,000 / 105 / 70000.0000 | `None` |
| 2 | 매수 5주, 금액 355,000, 수수료 53 | 15 / 1,055,000 / 158 / 70333.3333 | `None` |
| 3 | 매도 6주, 금액 432,000, 수수료 64, 세금 648 | 9 / 633,000 / 95 / 70333.3333 | 432,000 − 422,000 − 63 − 64 − 648 = **9,225** |
| 4 | 매도 9주, 금액 621,000, 수수료 93, 세금 931 | 0 / 0 / 0 / 0 | 621,000 − 633,000 − 95 − 93 − 931 = **−13,119** |

4번 뒤 `realized_pnl_today_krw = −3,894`, `closed = True`. 이어서 같은 종목을 같은 날 다시 사면 `position_id`의 끝 번호가 1 늘고(`ids.next_position_id`), 다음 거래일의 첫 체결에서 `realized_pnl_today_krw`가 0에서 다시 시작한다.

**`apply_adjustment`** — `ADJ` 체결 행(5.4절)의 포지션 반영. `position is None`이면 `ValueError`.

- 매도 주문의 보정: `realized = d_amount_krw − d_fee_krw − d_tax_krw`, `realized_pnl_today' = today0 + realized`, `realized_pnl_krw = realized`. 수량·원가는 그대로.
- 매수 주문의 보정, 포지션이 열려 있음(`qty0 > 0`): `cost' = max(0, cost0 + d_amount_krw)`, `pool' = max(0, pool0 + d_fee_krw)`, `avg_cost'` 재계산. `realized_pnl_krw = None`.
- 매수 주문의 보정, 포지션이 이미 닫힘: `realized_pnl_today' = today0 − d_amount_krw − d_fee_krw`. `realized_pnl_krw = None`.
- 근사: 매수분의 일부를 이미 판 뒤에 오는 매수 보정은 남은 수량에 전부 얹는다(보정 폭은 수수료 추정의 반올림 차이 수준이다). `updated_at = at`.

**`adopt_external`** — 원장 0주, 브로커 보유 > 0일 때의 입양 행: `qty = holding.qty`, `cost_basis_krw = int((holding.avg_cost × holding.qty).to_integral_value(ROUND_HALF_UP))`, `buy_fee_pool_krw = 0`, `avg_cost = money.avg_price(cost_basis_krw, qty)`, `origin = PositionOrigin.EXTERNAL`, `position_id = ids.next_position_id(previous.position_id if previous else None, holding.symbol, trade_date)`, `opened_at = updated_at = at`, `broker_qty = holding.qty`, `broker_sellable_qty = holding.sellable_qty`, `broker_seen_at = seen_at`. 당일 실현손익은 `apply_fill` 1번 규칙으로 넘긴다.

**`align_to_broker`** — 수량 불일치를 브로커 값에 맞춘다(체결이 아니므로 실현손익은 건드리지 않는다). 전제 `position.qty > 0`, `broker_qty ≥ 0`, `broker_qty != position.qty`.

- 브로커가 적다: `removed = qty0 − broker_qty`, `cost_out = cost0 × removed // qty0`, `pool_out = pool0 × removed // qty0` → `(qty' = broker_qty, cost' = cost0 − cost_out, pool' = pool0 − pool_out)`, 반환 `delta_qty = −removed`, `delta_krw = −cost_out`. `broker_qty == 0`이면 원가·풀은 0.
- 브로커가 많다: `added = broker_qty − qty0`, `unit = broker_avg_cost if broker_avg_cost is not None else position.avg_cost`, `add_cost = int((unit × added).to_integral_value(ROUND_HALF_UP))` → `cost' = cost0 + add_cost`, 반환 `delta_qty = +added`, `delta_krw = +add_cost`.
- `avg_cost'` 재계산, `updated_at = at`.

**`equity_point`**: `equity_krw = snapshot.equity_krw`; `cash_krw = snapshot.d2_estimated_krw`(없으면 `deposit_krw`); `exposure_krw = max(0, equity_krw − cash_krw)`; `realized_today_krw = Σ p.realized_pnl_today_krw`(`p.realized_trade_date == trade_date`인 행만, 닫힌 포지션 포함 — 호출자는 `PositionRepo.all()`을 넘긴다); `unrealized_krw = Σ (h.eval_price × p.qty − p.cost_basis_krw − p.buy_fee_pool_krw)`(열린 포지션 가운데 스냅샷에 같은 종목의 `Holding`이 있고 `eval_price`가 있는 것만).

### 3.2 `portfolio/funds.py`

가용 현금과 매도 가능 수량의 유일한 계산식이다(아키텍처 7.3절 끝). 다른 모듈은 이 값들을 스스로 계산하지 않는다.

```python
def cash_headroom(snapshot: AccountSnapshot, reserved: ReservedTotals, *, cash_buffer_pct: Decimal) -> int: ...   # 음수일 수 있다
def available_cash(snapshot: AccountSnapshot, reserved: ReservedTotals, *, cash_buffer_pct: Decimal) -> int: ...  # 0 이상
def broker_view_fresh(position: Position, *, now: datetime, max_age_s: int) -> bool: ...
def sellable_qty(position: Position | None, live_order: Order | None, *, now: datetime, max_age_s: int) -> int: ...
```

- `cash_headroom = snapshot.orderable_cash_only_krw − reserved.cash_krw − reserved.spent_cash_krw − money.krw_from_pct(max(0, snapshot.equity_krw), cash_buffer_pct)`. **0에서 자르지 않는다.** `reserved`는 호출자가 `IntentRepo.reserved_totals(not_reflected_as_of=snapshot.broker_as_of)` **한 번**으로 구한 값이다("스냅샷에 아직 반영되지 않은 매수 의도"와 "스냅샷 뒤에 접수돼 이미 끝난 매수"의 판정은 저장소가 한다 — 12절 S-3). `cash_buffer_pct`는 `risk_cash_buffer_pct`(1.0).
- `available_cash = max(0, cash_headroom(…))`. 새 의도의 수량 산정과 B50이 쓴다. 전송 직전 재검사 P7은 자기 의도의 예약을 되돌려 더해야 하므로 `cash_headroom`을 쓴다. 예: 주문 가능 1,000,000, 예약 950,000(전부 자기 의도), 완충 100,000이면 `cash_headroom = −50,000`이고 되돌려 더한 한도는 900,000이다. 0에서 자른 값에 더하면 950,000이 되어 완충분을 헐어 쓴다.
- `broker_view_fresh`: `position.broker_seen_at`과 `broker_sellable_qty`가 있고, `position.broker_seen_at ≥ position.updated_at`이며(관측 뒤에 체결·보정이 없었다), `timeutil.seconds_between(position.broker_seen_at, now) ≤ max_age_s`. `max_age_s`는 `risk_max_account_age_s`(90).
- `sellable_qty`:
  1. `position is None` 또는 `position.qty ≤ 0` → 0.
  2. `fresh = broker_view_fresh(...)`. `base = min(position.qty, position.broker_sellable_qty)`(fresh일 때) 또는 `position.qty`(아닐 때 — 브로커 값이 낡았다고 보호 청산을 막지 않는다. 틀리면 브로커가 거부하고 그것은 안전한 실패다).
  3. `live_order`가 그 종목의 살아 있는 **매도** 주문이면: fresh이고 `live_order.acked_at`이 있고 `live_order.acked_at ≤ position.broker_seen_at`이면 이미 브로커 값에 반영됐으므로 0, 아니면 `live_order.remaining_qty`를 뺀다. (종목당 살아 있는 주문은 하나라 합이 아니라 한 항이다.)
  4. `max(0, base − 뺄 값)`.

### 3.3 `stops/levels.py`

보호 가격 계산(아키텍처 10.2절 표의 식). 판정(연속 확인 틱, 깊은 이탈, 개장 보호 시간)과 계획 CAS는 `stops/service.py`(W3-12, `risk.md`)의 일이고 여기에는 없다. 호가 단위는 호출자가 `market/ticks.py`에서 만들어 넘긴다(12절 M-2) — 그래서 이 파일은 `core`만 import한다.

```python
class Ticks(NamedTuple):
    floor: Callable[[Decimal], int]   # 값 이하의 가장 가까운 호가
    ceil: Callable[[Decimal], int]    # 값 이상의 가장 가까운 호가
    size: Callable[[int], int]        # 그 가격대의 호가 단위

class StopLevel(NamedTuple):
    price: int
    kind: StopKind

def initial_stop_price(avg_cost: Decimal, stop_loss_pct: Decimal, ticks: Ticks) -> int: ...
def take_profit_price(avg_cost: Decimal, take_profit_pct: Decimal, ticks: Ticks) -> int: ...
def breakeven_stop_price(avg_cost: Decimal, entry_cost_pct: Decimal, ticks: Ticks) -> int: ...
def trailing_stop_price(high_water: int, trail_pct: Decimal, ticks: Ticks) -> int: ...
def ratchet(current: StopLevel, *, avg_cost: Decimal, high_water: int, entry_cost_pct: Decimal | None,
            arm_pct: Decimal, activate_pct: Decimal, trail_pct: Decimal, ticks: Ticks) -> StopLevel: ...
def tightened_stop_price(current_stop: int, avg_cost: Decimal, new_stop_pct: Decimal, *,
                         min_ticks: int, ticks: Ticks) -> int | None: ...
def default_levels(avg_cost: Decimal, *, stop_pct: Decimal, tp_pct: Decimal, ticks: Ticks) -> tuple[int, int]: ...
def time_stop_date(entry_date: date, max_hold_days: int,
                   add_open_days: Callable[[date, int], date]) -> date: ...
```

| 함수 | 식 | 비고 |
|---|---|---|
| `initial_stop_price` | `ticks.floor(avg_cost × (1 − stop_loss_pct / 100))` | `stop_loss_pct > 0` 아니면 `ValueError` |
| `take_profit_price` | `ticks.ceil(avg_cost × (1 + take_profit_pct / 100))` | |
| `breakeven_stop_price` | `ticks.ceil(avg_cost × (1 + entry_cost_pct / 100))` | "이상으로"이므로 올림 |
| `trailing_stop_price` | `ticks.floor(high_water × (1 − trail_pct / 100))` | |
| `ratchet` | 후보 = {`current`} ∪ {본전: `high_water ≥ avg_cost × (1 + arm_pct / 100)`이고 `entry_cost_pct`가 있을 때 `(breakeven_stop_price, BREAKEVEN)`} ∪ {추적: `high_water ≥ avg_cost × (1 + activate_pct / 100)`일 때 `(trailing_stop_price, TRAILING)`}. 가격이 가장 높은 후보를 돌려준다. 같은 가격이면 `current`를 유지 | **손절가는 내려가지 않는다**: 결과 `price ≥ current.price` |
| `tightened_stop_price` | `cand = ticks.floor(avg_cost × (1 − new_stop_pct / 100))`. `cand ≥ current_stop + min_ticks × ticks.size(current_stop)`이면 `cand`, 아니면 `None` | 더 느슨하거나 최소 변화폭 미만이면 거부(`None`) |
| `default_levels` | `(initial_stop_price(avg_cost, stop_pct, ticks), take_profit_price(avg_cost, tp_pct, ticks))` | 계획 없는 보유의 기본 계획 |
| `time_stop_date` | `add_open_days(entry_date, max_hold_days)` | `MarketCalendarPort.add_open_days`를 넘긴다 |

설정과의 대응(값을 넘기는 것은 호출자): `arm_pct = stops_breakeven_arm_pct`(2.0), `activate_pct = stops_trail_activate_pct`(3.0), `trail_pct = stops_trail_pct`(2.5), `min_ticks = stops_min_tighten_ticks`(2), `stop_pct = stops_default_stop_pct`(3.0), `tp_pct = stops_default_tp_pct`(7.0). 식의 근거와 반올림 방향에 대한 최종 설명은 `risk.md`에 있고, 두 문서가 어긋나면 식은 `risk.md`가, 시그니처는 이 절이 이긴다(12절 R-4).

## 4. W3-09 — 의도와 제출

### 4.1 `execution/intents.py` — `IntentService` (`IntentSink`)

```python
class IntentService:
    def __init__(self, *, db: DatabasePort, intents: IntentRepo, approvals: ApprovalRepo,
                 events: EventPublisher, risk: RiskPort, trading: TradingStatePort, market: MarketDataPort,
                 clock: Clock, ids: IdFactory, settings: TraderSettings) -> None: ...
    async def propose(self, drafts: Sequence[IntentDraft]) -> list[ProposeResult]: ...
    async def cancel_open(self, flt: IntentFilter, reason: IntentReason) -> int: ...
    async def expire_due(self) -> int: ...
```

장수 태스크와 시작·정지 메서드는 없다. 세 메서드는 서로 겹쳐 불려도 된다(각자 자기 트랜잭션).

**`propose`** — 처리 순서는 `side == SELL`인 초안 먼저(입력 순서 유지), 그다음 `BUY`. 반환 리스트는 입력 순서.

**매수 전 시세·호가 확보**(아키텍처 7.4절 8단계): 매도 초안을 다 처리한 뒤, 첫 매수 초안의 판정 전에 한 번 한다. 대상은 아직 원장에 없는(`intents.get(…) is None`) 매수 초안의 종목이다(중복 제거, 입력 순서). 트랜잭션 밖이다.

```python
deadline_at = clock.now() + timedelta(seconds=settings.exec_submit_wait_s)      # 매수 초안 전부가 나눠 쓴다(3초)
for symbol in symbols:
    for ensure in (market.ensure_quote, market.ensure_book):
        try:
            await ensure(symbol, settings.risk_max_quote_age_buy_s / 2, priority=CallPriority.HIGH, deadline_at=deadline_at)
        except MarketDataStale:
            pass                                                                # 판정은 B12·B40이 한다
```

판단에는 5~45초가 걸리므로 그 사이 호가가 바뀌지 않은 종목의 캐시는 이미 낡아 있다. 이 단계가 없으면 B12가 그런 진입을 모두 거절한다. 기준 나이가 한도의 절반(2.5초)인 것은 확보와 판정 사이에 다시 낡지 않게 하려는 것이고, 캐시가 신선하면 브로커 호출은 0건이다(`marketdata.md` 4.6절). 차례로 부르는 까닭은 모의 환경의 조회 간격이 1초 남짓이라 동시에 불러도 빨라지지 않고, 앞 종목부터 기한을 쓰는 편이 하나라도 온전히 확보하기 때문이다.

초안 하나마다:

1. `existing = await intents.get(draft.intent_id)`. 있으면 `ProposeResult(intent_id, state=existing.state, created=False, reason_code=existing.state_reason)`.
2. `view = await risk.build_view((draft.symbol,), run_id=draft.run_id)`; `verdict = risk.evaluate(draft, view)`. (트랜잭션 밖. `build_view`는 브로커를 부르지 않는다.) 앞 초안의 예약이 뒤 초안의 뷰에 보이도록 초안마다 뷰를 새로 만든다.
3. 상태 결정(위에서부터 처음 맞는 줄):

| 조건 | 계기(`IntentTrigger`) → 상태 | `qty` / `price_policy` | 예약 | `state_reason` | `valid_until` |
|---|---|---|---|---|---|
| `not verdict.approved` | `PROPOSE_REJECTED` → `RISK_REJECTED` | 0 / `None` | 없음 | `verdict.reason_code` | `draft.valid_until` |
| `settings.trading_mode is TradingMode.PAPER` | `PROPOSE_SHADOWED` → `SHADOWED` | `verdict.qty` / `verdict.price_policy` | 없음 | `IntentReason.PAPER_MODE` | `draft.valid_until` |
| `verdict.requires_approval` | `PROPOSE_NEEDS_APPROVAL` → `AWAITING_APPROVAL` | 같음 | 있음 | `None` | `max(draft.valid_until, tx.now + approval_ttl_s)` |
| 그 밖 | `PROPOSE_APPROVED` → `APPROVED` | 같음 | 있음 | `None` | `draft.valid_until` |

   예약: 매수는 `reserved_cash_krw = verdict.est_cost_krw`(없으면 `money.notional_krw(verdict.price_policy.limit_price, verdict.qty)`), 매도는 `reserved_qty = verdict.qty`. `stop_loss_pct`·`take_profit_pct`는 판정이 조인 값이 있으면 그 값, 없으면 초안 값. 나머지 필드는 초안에서 그대로 옮긴다. `trade_date = timeutil.trade_date_of(tx.now)`, `created_at = updated_at = tx.now`.

4. 한 트랜잭션(`durable=False`):
   1. `created = await intents.insert(tx, intent)`. `False`면(경합으로 방금 생김) 아무것도 더 쓰지 않고 1번처럼 현재 행을 읽어 `created=False`로 답한다.
   2. `await intents.add_verdict(tx, verdict)`.
   3. `AWAITING_APPROVAL`이면: `approvals.insert(tx, ApprovalRequest(approval_id=ids.approval_id(intent_id), intent_id=…, run_id=draft.run_id, status=ApprovalStatus.PENDING, nonce=ids.new_approval_nonce(self._ids), summary_ko=…, est_cost_krw=예약 기준 금액, requested_at=tx.now, expires_at=tx.now + approval_ttl_s))`. 돌려받은 행의 `approval_no`로 `ApprovalRequested`를 append한다. **승인 행 삽입이 이벤트 append보다 먼저다** — 버튼 알림을 만드는 쪽이 같은 트랜잭션에서 그 행(`nonce`, `approval_no`)을 읽는다(12절 N-1). `IntentService`는 `NotifierPort`를 직접 부르지 않는다.
   4. 이벤트: `IntentCreated`, `VerdictRecorded(stage=GATE)`, (승인 필요 시) `ApprovalRequested`.
5. 커밋 뒤: `verdict.halt_reason`이 있으면 `await trading.halt(verdict.halt_reason)`.
6. 한 초안의 처리에서 `LedgerUnavailableError` 밖의 예외가 나면 그 초안만 건너뛰고(로그 `error`) 다음으로 간다. 건너뛴 초안의 결과는 원장을 다시 읽어 만든다: 행이 있으면 `created=False`와 현재 상태, 없으면 `ContractError`를 올린다(행 없는 결과는 지어내지 않는다). `LedgerUnavailableError`는 즉시 올린다(이미 커밋된 초안은 남고, 재호출은 1번 덕에 멱등이다).

승인 요청의 `summary_ko`: `"{symbol} {매수|매도} {qty}주 · 지정가 {limit_price:,}원 · 예상 {est_cost_krw:,}원"`.

**`cancel_open`** — 한 트랜잭션:

1. `rows = await intents.open_intents(flt', tx)` — `flt'`는 `flt`의 `states`를 `UNCLAIMED_INTENT_STATES`와 교집합(없으면 그 둘)으로 바꾼 것.
2. 행마다 `intents.cas_state(tx, id, (그 행의 state,), CANCELED, IntentPatch(state_reason=reason, reserved_cash_krw=0, reserved_qty=0))`. 참이면 `IntentUpdated`.
3. 취소된 것 가운데 `AWAITING_APPROVAL`이던 의도: `ap = await approvals.get_by_intent(id, tx)`가 `PENDING`이면 모아서 `approvals.cancel_for_intents(tx, ids, tx.now)` 한 번, 그리고 승인마다 `ApprovalDecided(approval_id, status=ApprovalStatus.CANCELED, actor="system")`.
4. 반환: 취소한 의도 수. `SUBMITTING`은 조건에 있어도 건드리지 않는다.

**`expire_due`** — 한 트랜잭션: `rows = await intents.expire_due(tx, tx.now)`(저장소가 상태·사유·예약을 바꾼 뒤의 행을 준다 — 12절 S-2). 행마다 `IntentUpdated(state=EXPIRED, state_reason=IntentReason.VALID_UNTIL_PASSED)`. `requires_approval`인 행은 위 3번과 같은 승인 정리. 반환: 행 수.

### 4.2 `execution/order_manager.py` — `OrderManager`의 공개면

```python
class OrderManager:                      # OrderExecutionPort 전면 + ChainOps(2.2절)
    def __init__(self, *, db: DatabasePort, intents: IntentRepo, orders: OrderRepo, account: AccountRepo,
                 broker_log: BrokerLogRepo, sink: IntentSink, broker: BrokerPort, market: MarketDataPort,
                 calendar: MarketCalendarPort, risk: RiskPort, trading: TradingStatePort,
                 events: EventPublisher, clock: Clock, supervisor: Supervisor, settings: TraderSettings,
                 notify_accepted: Callable[[], bool], broker_allowed: Callable[[], bool]) -> None: ...
    def bind(self, *, fills: FillOps, cancels: CancelOps, resolver: ResolveOps, recovery: RecoveryOps,
             portfolio: PortfolioPort) -> None: ...

    # --- OrderExecutionPort
    async def submit(self, intent_id: str, *, wait_s: float | None = None) -> SubmitResult: ...       # 4.3절
    async def cancel(self, order_id: int, reason: CancelReason) -> OrderActionState: ...              # → cancels.cancel
    async def cancel_all(self, flt: OrderFilter, reason: CancelReason, *, deadline_at: datetime) -> CancelAllOutcome: ...
    async def resolve_unknown(self, order_id: int, action: ResolveAction, broker_order_no: str | None = None) -> Order: ...
    async def recover(self) -> RecoveryReport: ...                                                    # → recovery.recover
    async def expire_day_orders(self, trade_date: date) -> int: ...                                   # 아래 위임 규칙
    async def live_orders(self, symbol: str | None = None) -> tuple[Order, ...]: ...                  # orders.live(symbol)

    # --- ChainOps (4.5절)
    def symbol_lock(self, symbol: str) -> asyncio.Lock: ...
    async def settle(self, tx: Tx, order: Order, *, cancel_reason: CancelReason | None = None) -> bool: ...
    def deadline_of(self, order: Order, intent: OrderIntent) -> tuple[datetime, CancelReason] | None: ...
    async def continue_chain(self, intent_id: str) -> SubmitResult: ...
    def stop_chain(self, intent_id: str) -> None: ...

    # --- 종료 훅(4.6절. 조립 루트가 ops.md의 AppOps에 넣는다 — 2.2절 표)
    def stop_accepting(self) -> None: ...                         # T1. 멱등
    async def drain(self, deadline_at: datetime) -> int: ...      # T4
    async def freeze_inflight(self) -> int: ...                   # T6. 자기 내구성 트랜잭션
    async def freeze_tx(self, tx: Tx) -> int: ...                 # freeze_inflight의 본체(트랜잭션 단위)
```

- `supervisor`는 `runtime.tasks.Supervisor`(L1, W1-03)이고 일회성 태스크의 `launch`에만 쓴다(2.3절). `notify_accepted`는 런타임 설정 `TELEGRAM_NOTIFY_ORDER_ACCEPTED`의 **현재** 값을 돌려주는 함수다(조립 루트가 2.2절 표의 람다를 넘긴다 — 12절 O-2). 쓸 때마다 부르고 값을 복사해 두지 않는다. 그 밖의 설정은 생성 시의 `settings`에서 읽는다(`OrderManager`가 쓰는 런타임 설정 키는 이것 하나다).
- 위임 메서드는 인자를 그대로 넘기고 결과를 그대로 돌려준다. 예외도 그대로다(`NotFound`, `StaleStateError`, `BrokerError`). 하나만 다르다: `expire_day_orders(d)`는 `cancels.expire_day_orders(d)`의 값이고, `d`가 오늘(`trade_date_of(clock.now())`)보다 앞이면 거기에 `resolver.close_past_day(d)`의 값을 더한다(그날의 `UNKNOWN` 주문, 6.4절).
- `submit`은 어떤 경우에도 예외를 내지 않는다(`CancelledError` 제외). 파이프라인 안의 예외는 `except Exception`으로만 잡아(`BaseException`은 잡지 않는다) 로그 `error`로 남기고, 선기록 2 **이전**이면 `BLOCKED`, **이후**면 애매한 결과(4.4절 마지막 줄)로 처리한다.

### 4.3 `submit` — 의사 코드

```python
async def submit(self, intent_id, *, wait_s=None):
    flight = self._flights.get(intent_id)                 # 같은 의도의 동시 호출은 한 파이프라인을 공유
    if flight is None:
        if self._stopping:
            return SubmitResult.BLOCKED
        flight = _Flight()                                # done: asyncio.Event, result: SubmitResult | None
        self._flights[intent_id] = flight
        self._supervisor.launch(f"execution.submit:{next(self._seq)}", self._pipeline(intent_id, flight))
    try:
        await self._clock.wait_for(flight.done.wait(), self._settings.exec_submit_wait_s if wait_s is None else wait_s)
    except TimeoutError:
        return SubmitResult.PENDING
    return flight.result
```

`wait_s=0`이면 파이프라인을 띄우고 곧바로 `PENDING`을 돌려준다(결과는 원장과 이벤트로 본다). `_pipeline`은 `finally`에서 진행표의 항목을 지우고 `flight.done.set()`을 한다. 단계(아키텍처 7.1절 1~8단계와 같은 순서):

1. **적재**: `intent = await intents.get(intent_id)`. 없거나 `state is not APPROVED` → `ALREADY_HANDLED`.
2. **만료 확인**: `intent.valid_until ≤ now` → `await sink.expire_due()` → `ALREADY_HANDLED`(죽은 `APPROVED` 의도를 남기지 않는다).
3. **락**: `async with self.symbol_lock(intent.symbol):` — 이하 9단계까지 전부 락 안. 락을 얻은 뒤 1·2단계를 다시 확인한다(기다리는 동안 바뀌었을 수 있다).
4. **사전 확인**(트랜잭션 없음, `_gate(intent, now)`). 아래 가운데 하나라도 참이면 `BLOCKED`(사유는 구조화 로그의 `block_reason`):

| `block_reason` | 조건 |
|---|---|
| `stopping` | `self._stopping`, 또는 `self._no_new_entries`이고 `intent.purpose is ENTRY`(둘 다 4.6절) |
| `broker_not_allowed` | `not broker_allowed()`(2.3절) |
| `trading_state` | `not trading.permits(intent.purpose)` |
| `symbol_block` | `account.active_blocks(symbol)` 중 `b.active(now)`이고 (`b.scope is BlockScope.ALL` 또는 (`b.scope is BlockScope.ENTRY` 그리고 `intent.purpose is ENTRY`)) |
| `phase` | `calendar.phase(now) is not SessionPhase.CONTINUOUS`. `phase`나 `session`이 `CalendarMissing`을 내도 이 사유다(그 해의 캘린더 행이 없으면 장이 열렸다는 근거가 없다. 예외를 밖으로 올리지 않는다) |
| `order_window` | `session = calendar.session(timeutil.trade_date_of(now))`가 `None`이거나, `not (session.open + m ≤ now < session.last_order_at − m)`, `m = system_clock_skew_margin_s`초 |
| `halted` | `status = market.status(symbol)`이 있고 `status.halted` |
| `vi_hold` | `status.vi_hold_until`이 있고 `now < status.vi_hold_until`이며, (`intent.purpose is ENTRY` 또는 `exec_vi_exit_policy is ViExitPolicy.DEFER`) |
| `live_order_exists` | `await orders.live(symbol)`이 비어 있지 않다 |

5. **계좌·시세 확보와 전송 직전 재검사**(트랜잭션 밖):
   1. **확보**. 어느 것이 실패해도 여기서 끝내지 않는다 — 낡은 값으로 낼지 말지는 재검사 규칙이 정한다.
      - 진입이면 먼저 계좌: `await clock.wait_for(portfolio.ensure_fresh(risk_max_account_age_s − ACCOUNT_AGE_MARGIN_S), kiwoom_query_total_timeout_s)`. `AccountStale`과 `TimeoutError`는 삼킨다. 대개 호출이 없고, 승인을 오래 기다린 의도에서 전체 대사가 한 번 돈다.
      - 이어서 시세: 기준 나이 `age`는 매수 `risk_max_quote_age_buy_s / 2`(2.5), 보호 청산(`EXIT_PROTECTIVE`) `PROTECTIVE_QUOTE_MAX_AGE_S`(10), 그 밖의 매도 `risk_max_quote_age_sell_s / 2`(5). `D = clock.now() + exec_submit_wait_s`. `await market.ensure_quote(symbol, age, priority=CallPriority.HIGH, deadline_at=D)`, 매수면 이어서 `await market.ensure_book(symbol, age, priority=CallPriority.HIGH, deadline_at=D)`. `MarketDataStale`은 삼킨다.
   2. **사전 확인을 한 번 더**: 확보하는 동안 거래 상태·차단·주문 창이 바뀌었을 수 있으므로 4단계의 `_gate`를 다시 부른다. 막히면 `BLOCKED`. 그다음 `view = await risk.build_view((symbol,), run_id=intent.run_id)`; `verdict = risk.presubmit(intent, view)`.
   3. `not verdict.approved` → 한 트랜잭션: `intents.cas_state(tx, id, (APPROVED,), RISK_REJECTED, IntentPatch(state_reason=verdict.reason_code, reserved_cash_krw=0, reserved_qty=0))`(계기 `PRESUBMIT_REJECT`), `intents.add_verdict(tx, verdict)`, `VerdictRecorded(stage=PRESUBMIT)`, `IntentUpdated`. 커밋 뒤 `verdict.halt_reason`이 있으면 `trading.halt`. → `REJECTED`. (CAS가 거짓이면 `ALREADY_HANDLED`.)
6. **선기록 1**(`durable=True`). 주문 값: `seq = 1`, `client_key = ids.client_key(intent_id, 1)`, `order_type = LIMIT`, `limit_price = (verdict.price_policy or intent.price_policy).limit_price`, `qty = verdict.qty if 0 < verdict.qty ≤ intent.qty else intent.qty`, `purpose = intent.purpose`, `trade_date = timeutil.trade_date_of(tx.now)`, `state = PENDING_SUBMIT`, `created_at = updated_at = tx.now`.
   1. `await intents.claim_for_submit(tx, intent_id, tx.now)` — 거짓이면 아무것도 쓰지 않고 `ALREADY_HANDLED`.
   2. `order_id = await orders.insert_pending(tx, order)`. `DuplicateKeyError`는 트랜잭션 전체를 되돌린다(청구도 취소된다): `constraint == CONSTRAINT_LIVE_ORDER_PER_SYMBOL` → `BLOCKED`(`live_order_exists`), `CONSTRAINT_ORDER_CLIENT_KEY` → `ALREADY_HANDLED`.
   3. `await intents.add_verdict(tx, verdict)`.
   4. 이벤트: `VerdictRecorded(stage=PRESUBMIT)`, `IntentUpdated(state=SUBMITTING)`, `OrderCreated`.
7. **기한**: `deadline_at = clock.now() + kiwoom_order_total_timeout_s`. 한 번만 정하고 재전송에도 같은 값을 쓴다.
8. **전송 루프**:
   1. 전송 전 확인(메모리): `_send_block(order) -> OrderReason | None` — 4단계의 `stopping` 조건이면 `SHUTDOWN_BEFORE_SEND`. `not trading.permits(order.purpose)`이거나 `not broker_allowed()`이거나 재호가 주문(`order.seq > 1`)인데 그 사슬이 멈췄으면(`stop_chain`, 4.5절) `KILL_BEFORE_SEND`(사유 어휘에 더 가까운 값이 없다). 이어서 시장 조건: 4단계 표의 `phase`, `halted`, `vi_hold` 줄(목적은 `order.purpose`로 본다. 시장가 주문은 `exec_vi_exit_policy`와 무관하게 VI 보류면 막는다, 4.5절)이거나 여유 없는 주문 창 밖(`session = calendar.session(timeutil.trade_date_of(now))`가 `None`이거나 `not session.orders_allowed(now)`)이면 `MARKET_BEFORE_SEND`. `CalendarMissing`은 닫힌 것으로 보고, 전부 메모리에서 읽는다(`now = clock.now()`). 여유 `m`은 4단계에서만 쓴다: 이미 줄에 선 주문을 막는 경계는 I5가 판정하는 경계와 같아야 한다. 아니면 `None`. 값이 있으면 `ABORT_BEFORE_SEND`(그 사유). 재진입인데 `clock.now() ≥ deadline_at` → `ABORT_BEFORE_SEND`(`RESEND_EXHAUSTED`). 어느 쪽이든 한 트랜잭션에서 `orders.cas_state((PENDING_SUBMIT,), NOT_SENT, OrderPatch(state_reason=…, closed_at=tx.now))` + `OrderUpdated` + `self.settle(tx, order)` → `NOT_SENT`. CAS가 거짓이면(종료 동결이 먼저 닫았다) 아무것도 쓰지 않고 현재 행의 상태로 답한다.
   2. **선기록 2**(`durable=True`): `orders.cas_state(tx, order_id, (PENDING_SUBMIT,), SUBMITTING, OrderPatch(sent_at=tx.now))`(계기 `SEND`) + `OrderUpdated`. 거짓이면(동결·복구가 먼저 닫았다) 현재 행의 상태로 답하고 끝낸다.
   3. **전송**: 요청을 **매번 새로** 만든다 — `OrderRequest(client_key=order.client_key, symbol=…, side=…, qty=order.qty, order_type=order.order_type, limit_price=order.limit_price)`. limiter 대기는 이 호출 안에 있고, 선기록 2의 커밋과 이 호출 사이에는 다른 await가 없다. 기다리는 동안(길게는 12초) 거래 상태가 바뀌거나 주문 창이 끝나거나 VI·거래정지가 시작될 수 있으므로 **차례가 온 뒤 POST 바로 전에** 어댑터가 부를 확인을 함께 넘긴다:

      ```python
      closed_by: OrderReason | None = None
      def may_send() -> bool:                       # 동기, I/O 없음, 예외 없음. place_order 한 번에 한 번 불린다
          nonlocal closed_by
          closed_by = self._send_block(order)
          return closed_by is None
      ack = await broker.place_order(request, deadline_at=deadline_at, may_send=may_send)
      ```

      거짓이면 POST는 나가지 않고 `BrokerNotSent(cause_kind=NOT_SENT_GATE_CLOSED)`가 온다(4.4절 3번 줄이 `closed_by`를 사유로 닫는다). 취소에는 이 확인이 없다 — kill이 자기 취소를 막지 않게.
   4. 결과 분류와 기록(4.4절). "다시 대기열로"인 줄이면 8.1로 돌아간다.
9. **접수 뒤**(락 안, 커밋 뒤): `await fills.on_acked(order)`(접수 전 버퍼 적용, 5.3절). 이어서 **고아 방지 규칙** — `state = trading.current().state`가 `KILLED`이거나(목적 불문), `HALTED`이고 `order.purpose is ENTRY`이며, `trading.permits_cancel()`이면 락을 놓은 뒤 `cancels.cancel(order.id, CancelReason.KILL if state is KILLED else CancelReason.STALE)`을 일회성 태스크 `execution.submit-cancel:<n>`으로 건다(사유는 거래 상태 서비스가 같은 부수 효과에 쓰는 값이다 — 5.8절). kill은 전 주문을, halt는 진입 주문을 취소한다는 아키텍처 8.3절의 부작용을, 그 처리기가 돌 때 아직 번호가 없던 주문에도 지키는 것이다(`PAUSED`는 주문을 취소하지 않는다).

순서는 포트와 아키텍처 7.1절 6·7단계가 정한 대로다: `BrokerPort.place_order`는 limiter 대기를 호출 안에 포함하고, 선기록 2는 그 호출 **전에** 끝낸다. 그래서 `sent_at`은 limiter 대기 **이전** 시각이고, limiter 기한 초과와 `may_send`의 거절은 `SUBMITTING`에서 관측된다(4.4절 3번 줄). kill·정지·종료가 대기 중에 오면 그 주문은 나가지 않고(그 사이 주문 창이 끝나거나 VI·거래정지가 시작돼도 같다), `may_send` 뒤에 오면 9단계의 고아 방지 규칙이 접수 직후에 취소한다. 안전 논거: `deadline_at ≤ sent_at + 12초`이므로 우리 요청이 나갈 수 있는 마지막 순간은 어느 순서로 하든 `sent_at + 12초` 이전이고, 부재 증명 창(`sent_at + exec_unknown_absence_window_s`, 20초)은 그보다 8초 길다(두 값의 부등식은 설정 적재가 지킨다, 6.1절). limiter 대기 중에 죽으면 주문은 `SUBMITTING`으로 남아 복구에서 `UNKNOWN`이 되고 부재 증명으로 닫힌다(느리지만 안전하다).

### 4.4 전송 결과의 분류와 기록

분류는 `errors.classify_order_failure`(반환 `OrderFailureKind`, 표의 `classify`)와 아래 표의 `isinstance` 검사만으로 한다. `OrderAck.raw_action_text`·`BrokerRejected.text`로 분기하지 않는다. 결과 트랜잭션은 `critical=True`이고, 호출 기록이 있으면(`ack.call` 또는 `error.call_log`) `order_id`를 채운 사본을 같은 트랜잭션에서 `broker_log.add_call(tx, row)` 한다.

| # | 결과(위에서부터 처음 맞는 줄) | 주문 전이(계기) · `state_reason` · 패치 | 같은 트랜잭션의 나머지 | 커밋 뒤 | `SubmitResult` |
|---|---|---|---|---|---|
| 1 | `OrderAck` 반환 | `ACK` → `SUBMITTED` · — · `broker_order_no`, `acked_at=ack.accepted_at`, `attribution=CERTAIN` | `OrderUpdated`(`notify=notify_accepted()`) | 4.3절 9단계 | `SUBMITTED` |
| 2 | `BrokerActionMismatch` | `LOSE_TRACK` → `UNKNOWN` · `TRIPWIRE` · `needs_operator=True`, `hint_order_no=error.hint_order_no` | 차단 `TRIPWIRE`(`ALL`, `ref_order_id`), `OrderUpdated`, `OrderUnknown(delivery=error.delivery)` | `await trading.halt(StateReason.ORDER_PATH_FAULT)` | `UNKNOWN` |
| 3 | `BrokerNotSent`이고 `cause_kind`가 `"limiter_timeout"` 또는 `NOT_SENT_GATE_CLOSED` | `GIVE_UP` → `NOT_SENT` · 앞의 것은 `LIMITER_TIMEOUT`, 뒤의 것은 `may_send`가 남긴 `closed_by`(`KILL_BEFORE_SEND`·`SHUTDOWN_BEFORE_SEND`·`MARKET_BEFORE_SEND`) · `closed_at` | `OrderUpdated`, `settle` | — (어느 쪽도 다시 보내지 않는다) | `NOT_SENT` |
| 4 | `classify == REJECTED` | `REJECT` → `REJECTED` · `BROKER_REJECTED` · `reject_code=error.reject_code`, `closed_at` | `OrderUpdated`, `settle`; `error.symbol_level`이면 차단 `SYMBOL_REJECTED`(`ENTRY`, `expires_at` = 다음 날 00:00 KST) | — | `REJECTED` |
| 5 | `classify == NOT_SENT`, `order.not_sent_resends == 0`, `clock.now() < deadline_at` | `REQUEUE` → `PENDING_SUBMIT` · — · `not_sent_resends=1` | `OrderUpdated` | 8.1로 | (계속) |
| 6 | `classify == NOT_SENT`(그 밖) | `GIVE_UP` → `NOT_SENT` · `RESEND_EXHAUSTED` · `closed_at` | `OrderUpdated`, `settle` | — | `NOT_SENT` |
| 7 | `classify == REAUTH`, `not order.reauth_resend_used` | `REQUEUE` → `PENDING_SUBMIT` · — · `reauth_resend_used=True` | `OrderUpdated` | `await broker.ensure_session()`. 성공이면 8.1로. `BrokerError`면 8.1의 `ABORT_BEFORE_SEND`(`RESEND_EXHAUSTED`) | (계속) 또는 `NOT_SENT` |
| 8 | `classify == REAUTH`(이미 한 번 씀) | `GIVE_UP` → `NOT_SENT` · `RESEND_EXHAUSTED` · `closed_at` | `OrderUpdated`, `settle` | — | `NOT_SENT` |
| 9 | `BrokerRateLimited` | `LOSE_TRACK` → `UNKNOWN` · `RATE_LIMITED_REFUSAL` · — | 차단 `UNKNOWN_ORDER`(`ALL`), `OrderUpdated`, `OrderUnknown(delivery=RESPONDED)` | — | `UNKNOWN` |
| 10 | 그 밖 전부(`classify == UNKNOWN`, `BrokerError`가 아닌 예외 포함) | `LOSE_TRACK` → `UNKNOWN` · `AMBIGUOUS` · `hint_order_no`(`BrokerAmbiguous.hint_order_no`가 있으면) | 차단 `UNKNOWN_ORDER`(`ALL`), `OrderUpdated`, `OrderUnknown(delivery=error.delivery, 예외가 BrokerError가 아니면 AMBIGUOUS)` | — | `UNKNOWN` |

- 모든 CAS의 `from_states`는 `(SUBMITTING,)`이다. **CAS가 0행이면**(종료 동결이나 복구가 먼저 `UNKNOWN`으로 돌렸다) 표의 전이를 포기한다. 1번 줄이었으면 번호만 남긴다 — `orders.cas_state(tx, id, (UNKNOWN,), UNKNOWN, OrderPatch(hint_order_no=ack.broker_order_no))` — 해소기가 그 번호를 우선 후보로 쓴다. 반환은 `UNKNOWN`.
- 1번 줄에서 `DuplicateKeyError(CONSTRAINT_ORDER_BROKER_NO)`가 나면(같은 번호가 이미 다른 주문에 있다) 2번 줄과 똑같이 처리한다(`hint_order_no=ack.broker_order_no`).
- 5·7번 줄은 재전송 **허용 사실**만 기록한다. 실제로 다시 보낼지는 8.1의 확인(종료, 거래 상태, 기한)이 정한다. 재전송은 주문당 미도달 1회 + 재인증 1회가 전부다(아키텍처 5.10절).
- 차단을 거는 줄: `created = await account.set_block(tx, SymbolBlock(symbol=…, reason=…, scope=…, ref_order_id=order.id, created_at=tx.now, expires_at=…))`, 참이면 `SymbolBlockChanged(active=True)`. 만료 시각이 있는 차단(이 영역에서는 `SYMBOL_REJECTED`와 6.3절의 `LATE_ADOPTION`)은 걸기 전에 같은 트랜잭션에서 `account.active_blocks(symbol, tx)`를 읽어, 같은 사유의 행이 이미 만료됐으면(`not b.active(tx.now)`) `account.clear_block(tx, symbol, reason, "system", tx.now)`로 먼저 치운다 — 만료됐지만 풀지 않은 행도 유일 자리를 차지한다(`storage.md` 가정 E-3).
- `UNKNOWN`이 된 주문의 의도는 `SUBMITTING`에 머문다. 해소는 버스의 `order` 토픽으로 깨어난 `UnknownResolver`가 한다(6절).
- **결과 기록 실패**(`LedgerUnavailableError`): 결과를 `self._pending_outcomes[order_id]`에 두고 `await trading.halt(StateReason.LEDGER_FAULT)`, `PENDING_OUTCOME_RETRY_S` 간격으로 같은 트랜잭션을 다시 시도한다(`_stopping`이 설 때까지, 종목 락을 쥔 채 — 원장이 안 써지는 동안 그 종목에 할 수 있는 일은 없다). 끝내 못 쓰고 프로세스가 끝나면 행은 `SUBMITTING`으로 남고 복구가 `UNKNOWN` → 일치 채택으로 닫는다(F49).

### 4.5 사슬 정책 — 재호가는 청산 주문에만

설정(`exec_exit_*`, `exec_entry_*`)을 `PricePolicy`로 바꾸는 것은 리스크(`risk/pricing.py`)다. 실행은 **의도의 `price_policy`와 `exec_reprice_min_interval_s`만** 본다. 주문의 지정가는 그 주문 직전의 `PRESUBMIT` 판정이 준 값이고, 기한 계산은 언제나 `intent.price_policy`로 한다(주문 행만으로 재시작 뒤에도 다시 계산된다).

사슬의 모양(`m = price_policy.max_reprices`): `seq 1`(지정가, `reprice_count 0`) → 재호가 `seq 2 … m+1`(지정가, `reprice_count 1 … m`) → `final_market`이면 `seq m+2`(시장가, `reprice_count m+1`). 기본값(`exec_exit_max_reprices` 2, `exec_exit_final_market` 참)이면 최대 네 주문이다. 진입 의도는 `seq 1` 하나뿐이다.

```python
def _next_type(intent: OrderIntent, last: Order, chain_filled: int,
               cancel_reason: CancelReason | None, *, stopped: bool) -> OrderType | None:
    p = intent.price_policy
    if (stopped or intent.purpose is IntentPurpose.ENTRY or p is None or last.state is not OrderState.CANCELED
            or cancel_reason is not CancelReason.REPRICE or last.order_type is OrderType.MARKET
            or intent.qty - chain_filled <= 0):
        return None
    if last.reprice_count < p.max_reprices:
        return OrderType.LIMIT
    if last.reprice_count == p.max_reprices and p.final_market:
        return OrderType.MARKET
    return None
```

**`deadline_of(order, intent)`** — 수명 루프(5.7절)가 묻는다. `order.state not in CANCELABLE_ORDER_STATES` 또는 `order.acked_at is None` 또는 `intent.price_policy is None`이면 `None`. 다음 단계가 있으면(`intent.purpose`가 진입이 아니고, `order.order_type is LIMIT`, `p.reprice_after_s`가 있고, `order.reprice_count < p.max_reprices` 또는 (`== p.max_reprices` 그리고 `p.final_market`)) `(order.acked_at + max(p.reprice_after_s, exec_reprice_min_interval_s), CancelReason.REPRICE)`. 아니면 `(order.acked_at + p.ttl_s, CancelReason.TTL)`.

**`settle(tx, order, *, cancel_reason=None)`** — 주문이 종결된 **그 트랜잭션에서** 종결시킨 쪽이 부른다(아키텍처 7.1절 12단계). `order`는 종결 뒤의 행이다. 반환값은 "의도가 열린 채 남았는가(후속 주문 예정)".

1. `order.state not in TERMINAL_ORDER_STATES` → `ContractError`.
2. `intent = await intents.get(order.intent_id, tx)`. 없거나 `state is not SUBMITTING` → `False`(늦은 채택된 주문 등: 의도는 이미 끝났다).
3. `chain = await orders.by_intent(order.intent_id, tx)`. 사슬의 마지막 `seq`가 `order.seq`가 아니면 `False`(이미 후속 주문이 있다).
4. `chain_filled = Σ filled_qty`(사슬에서 `order.id`인 행은 인자 `order`의 값으로 센다).
5. `_next_type(intent, order, chain_filled, cancel_reason, stopped=order.intent_id in self._stopped_chains)`이 `None`이 아니면 `True`(의도는 `SUBMITTING` 유지).
6. 아니면 계기 `COMPLETE`: `intents.cas_state(tx, id, (SUBMITTING,), DONE, IntentPatch(result=transitions.intent_result(qty=intent.qty, filled_qty=min(chain_filled, intent.qty), last_order_state=order.state), state_reason=IntentReason.CHAIN_FINISHED, reserved_cash_krw=0, reserved_qty=0))` + `IntentUpdated` → `False`.

취소로 닫힌 주문의 `cancel_reason`은 그 주문의 **마지막 취소 시도 행**의 `reason`이다(`orders.actions(order_id, tx)`의 마지막). 브로커 쪽 소멸(`BROKER_CANCELED`)·만료에는 `None`을 준다.

**`stop_chain(intent_id)`** — 동기, 멱등, 메모리만: `self._stopped_chains: set[str]`에 넣고 지우지 않는다(의도 하나에 한 번이라 하루 수십 개다). 부르는 곳은 `CancelService.cancel` 하나다: 사유가 `REPRICE`가 아닌 취소 요청이 오면 **그 요청이 새 취소를 시작하든, 도는 재호가 취소에 합류하든, 주문이 이미 끝나 있든** 먼저 부른다(5.6절 C0). 그래서 운영자 취소·선점·kill을 받은 사슬은 다음 주문을 내지 않고, 의도는 `settle`이나 `_finish`에서 끝난다. 원장에 적지 않는 까닭: 재시작 전에 건 재호가 취소는 다시 시작한 프로세스가 잇지 않는다(5.7절 T4, 6.5절 V7).

**`continue_chain(intent_id)`** — 재호가 취소가 확인된 뒤 수명 루프가 부른다(5.7절 T4). `submit`과 같은 진행표·일회성 태스크를 쓰되 끝까지 기다려 결과를 돌려준다.

1. `async with symbol_lock(symbol)`: 의도 재조회 — `SUBMITTING`이 아니면 `ALREADY_HANDLED`. `chain`의 마지막 주문 `last`가 종결이 아니면 `ALREADY_HANDLED`.
2. `t = _next_type(intent, last, chain_filled, 마지막 취소 시도의 reason, stopped=intent_id in self._stopped_chains)`. `None`이면 `_finish(last)`.
3. `_gate(intent, now)`가 막으면 `_finish(last)` — `BLOCKED`로 남기지 않고 사슬을 닫는다(보호 청산은 `stops_retry_s` 뒤 새 의도로 재무장한다).
4. `t is MARKET`인데 `status.vi_hold_until`이 남아 있으면(`exec_vi_exit_policy`가 `ViExitPolicy.LIMIT`이어도) `_finish(last)` — 시장가 전환은 접속매매·VI 아님일 때만이다.
5. 4.3절 5단계(확보·사전 확인·재검사). 사전 확인이 막으면 `_finish(last)`. 거부면 판정 행을 남기고 `_finish(last)`(의도는 이미 `SUBMITTING`이라 `RISK_REJECTED`로 갈 수 없다).
6. `qty = min(intent.qty − chain_filled, verdict.qty if verdict.qty > 0 else intent.qty − chain_filled)`. 0 이하면 `_finish(last)`.
7. 넣기 바로 전에 `intent_id in self._stopped_chains`이면 `_finish(last)`(5단계를 기다리는 동안 취소 요청이 왔다). 선기록 1(`durable=True`, 청구 CAS 없음): `orders.insert_pending(tx, Order(seq=last.seq + 1, client_key=ids.client_key(intent_id, last.seq + 1), replaces_order_id=last.id, reprice_count=last.reprice_count + 1, order_type=t, limit_price=(판정의 지정가 if t is LIMIT else None), qty=qty, …))`, `add_verdict`, `VerdictRecorded`, `OrderCreated`. 그다음 4.3절 7~9단계를 그대로.

`_finish(last)`: 한 트랜잭션에서 `self.settle(tx, last, cancel_reason=None)` → 의도 `DONE(result)`. `_finish`로 끝난 `continue_chain`은 `SubmitResult.ALREADY_HANDLED`를 돌려준다(후속 주문을 내지 않았다는 뜻이다. 호출자는 수명 루프뿐이고 값은 로그에만 쓴다).

### 4.6 종료와 동결 (아키텍처 7.7.3절)

이 영역은 종료 순서를 모른다. 아래를 내놓고, 조립 루트가 `ops.md`의 `AppOps`에 넣어 `app/lifecycle.py`가 부른다(2.2절 표, 12절 O-5).

| 시점 | 불리는 것 | 동작 |
|---|---|---|
| T1 | `order_manager.stop_accepting()` | `_stopping = True`(멱등). 새 `submit`과 `continue_chain`은 `BLOCKED`, 진행 중 파이프라인은 다음 확인 지점(4.3절 4단계, 5.2, 8.1)에서 멈춘다. limiter의 차례를 기다리던 주문은 `may_send`가 거짓이 되어 나가지 않는다(`SHUTDOWN_BEFORE_SEND`). 이미 나간 POST는 건드리지 않는다 |
| T3 | 포트 `cancel_all(OrderFilter(purposes=(IntentPurpose.ENTRY,)), CancelReason.SHUTDOWN, deadline_at=…)` | 5.8절. 청산 주문은 남긴다. `reason is CancelReason.SHUTDOWN`인 호출을 받으면 `OrderManager`는 위임하기 전에 `_no_new_entries = True`를 세운다 — T1의 호출이 빠졌더라도 방금 취소한 자리에 새 진입 주문이 나가지 않는다 |
| T4 | `await order_manager.drain(deadline_at)` | ① `stop_accepting()`(이미 불렸으면 무동작) ② 제출 진행표가 비고 `await cancels.drain(deadline_at)`(5.9절)이 끝날 때까지 `clock.wait_for`로 기다린다. 진행 중인 POST는 건드리지 않는다. 반환: 기한에 아직 남은 수(제출 + 취소) |
| T6 | `await order_manager.freeze_inflight()` | `return await db.write(self.freeze_tx, durable=True, critical=True)`. `LedgerUnavailableError`는 그대로 올린다 |

`freeze_tx(tx)`: `await orders.in_states((PENDING_SUBMIT, SUBMITTING), tx)`의 행마다 — `PENDING_SUBMIT` → `ABORT_BEFORE_SEND` → `NOT_SENT`(`SHUTDOWN_BEFORE_SEND`, `closed_at`) + `OrderUpdated` + `settle`; `SUBMITTING` → `LOSE_TRACK` → `UNKNOWN`(`SHUTDOWN_INFLIGHT`) + 차단 `UNKNOWN_ORDER`(`ALL`) + `OrderUpdated` + `OrderUnknown(delivery=AMBIGUOUS)` + `SymbolBlockChanged`. 반환: `UNKNOWN`으로 돌린 수(`system.trader_stopped.orders_marked_unknown`). 다시 실행될 수 있으므로 메모리 상태를 바꾸지 않는다. 공개 메서드다 — 수명주기가 T6의 다른 기록과 한 트랜잭션으로 묶을 때는 `freeze_inflight` 대신 이것을 그 트랜잭션 안에서 부른다(둘 중 하나만).

동결 뒤에 POST가 돌아오면 4.4절의 "CAS가 0행" 규칙이 적용된다(접수 번호는 힌트로만 남는다). T10에서 일회성 태스크가 취소되면 아무것도 더 쓰지 않는다 — 원장은 이미 동결 상태다.

## 5. W3-10 — 체결과 취소

### 5.1 `execution/fills.py` — `FillIngestor`의 공개면

```python
class FillIngestor:                        # FillOps(2.2절) + RealtimeSinks.on_order_event의 수신자
    def __init__(self, *, db: DatabasePort, orders: OrderRepo, positions: PositionRepo, account: AccountRepo,
                 broker: BrokerPort, costs: CostPort, events: EventPublisher, reconciler: ReconcilerPort,
                 trading: TradingStatePort, chain: ChainOps, clock: Clock, supervisor: Supervisor,
                 settings: TraderSettings, broker_allowed: Callable[[], bool],
                 orders_visible: Callable[[], Awaitable[bool | None]],
                 mark_orders_visible: Callable[[bool], Awaitable[None]]) -> None: ...      # 5.4절 "목록의 증거력"
    def start(self) -> None: ...                                  # 루프 execution.fills를 띄운다(2.3절). 스트림 시작(11단계) 전에
    async def run(self) -> None: ...                              # 루프 본체: 수신함 소비
    def on_order_event(self, event: OrderEvent) -> None: ...      # 동기. 수신함에 put_nowait만 한다
    def observed(self, order_id: int) -> asyncio.Event: ...       # 그 주문의 다음 관측(프레임·대조)에 set. cancels.py 전용
    async def close_from_history(self, order_id: int, row: BrokerOrder | None) -> Order: ...   # 지난 거래일의 주문(5.9절). cancels.py 전용
    # --- FillOps
    async def on_acked(self, order: Order) -> None: ...
    def hint_for(self, order: Order) -> str | None: ...
    def last_observed_at(self, order_id: int) -> datetime | None: ...
    async def sweep(self, *, symbol: str | None = None, priority: CallPriority = CallPriority.HIGH,
                    source: FillSource = FillSource.REST, eod: bool = False) -> OrderSyncReport: ...
    async def sync_orders(self, open_orders: OpenOrdersSnapshot, fills: FillsSnapshot, *,
                          source: FillSource = FillSource.REST, eod: bool = False,
                          history: Sequence[BrokerOrder] = ()) -> OrderSyncReport: ...
    async def adopt(self, order_id: int, broker_order_no: str, row: BrokerOrder | None,
                    fill_row: BrokerFill | None, *, in_open_list: bool, attribution: OrderAttribution,
                    source: FillSource = FillSource.REST, reason: OrderReason | None = None,
                    in_tx: Callable[[Tx, Order], Awaitable[None]] | None = None) -> Order: ...
```

조립 루트는 `RealtimeSinks`의 `on_order_event`를 이 객체의 같은 이름 메서드에 잇는다(12절 O-3). 루프가 뜨기 전에 온 프레임은 수신함에서 기다린다. 메모리 상태: 수신함, 접수 전 버퍼, 주문별 마지막 관측 시각(`dict[int, datetime]`, 종결된 주문은 지운다), 미체결 목록에서 처음 사라진 시각 `_absent`와 닫힌 주문이 다시 나타난 시각 `_reappeared`(`dict[int, datetime]`), 이미 올린 모순 `_raised`(`set[tuple[int, DiffCode]]`), 목록의 증거력(뒤의 넷은 5.4절). 모두 재시작하면 비고 원장과 REST가 다시 채운다(부재는 처음부터 다시 센다). 메모리는 트랜잭션이 커밋된 뒤에만 바꾼다(2.4절 1번).

**체결 한 건의 기장 `_book`** — WS·REST·채택이 모두 이 한 함수를 쓴다. 입력: `order_id`, 누적 수량 `cum`, 이번 증가분의 `amount_krw`·`price`·`price_estimated`, `broker_exec_no`, `source`, `executed_at`. 비용 추정은 트랜잭션 **전에** 한다: `c = await costs.estimate_fill_costs(symbol, side, amount_krw, order.trade_date)` → `None`이면 수수료·세금 0에 `FeeTaxSource.MISSING`, 아니면 `c.fee_krw`·`c.tax_krw`에 `ESTIMATED`. 트랜잭션(`critical=True`) 안의 순서:

1. `order = await orders.get(order_id, tx)`. 상태가 살아 있는 셋(`SUBMITTED`·`PARTIALLY_FILLED`·`CANCEL_PENDING`)도 닫힌 둘(`CANCELED`·`EXPIRED`)도 아니거나, `cum ≤ order.filled_qty`면 아무것도 쓰지 않고 끝낸다(중복·역순, F18).
2. `delta = cum − order.filled_qty`. `position = await positions.get(order.symbol, tx)`; `effect = ledger.apply_fill(position, symbol=…, side=order.side, qty=delta, amount_krw=…, fee_krw=…, tax_krw=…, trade_date=order.trade_date, at=tx.now)`.
3. `inserted = await orders.insert_fill(tx, Fill(order_id=…, kind=FillKind.EXEC, cum_qty_after=cum, qty=delta, price=…, amount_krw=…, broker_exec_no=…, source=…, price_estimated=…, fee_krw=…, tax_krw=…, fee_tax_source=…, realized_pnl_krw=effect.realized_pnl_krw, executed_at=…, recorded_at=tx.now))`. `False`면 끝낸다(2.8절).
4. 계기 = `FILL`(`cum == order.qty`) 또는 `PARTIAL_FILL`. `new_state = apply_order(order.state, 계기)`. `orders.cas_state(tx, id, (order.state,), new_state, OrderPatch(filled_qty=cum, filled_amount_krw=order.filled_amount_krw + amount_krw, fee_krw=order.fee_krw + fee, tax_krw=order.tax_krw + tax, fee_tax_source=…, closed_at=tx.now if FILLED))`. 주문의 `fee_tax_source`는 이번이나 이전 체결 가운데 추정하지 못한 것이 있으면 `MISSING`, 아니면 `ESTIMATED`. **닫힌 주문**(F64)이면 계기 없이 **같은 상태의 CAS**다: 같은 패치에서 `closed_at`을 빼고, `CANCELED`면 `canceled_qty=order.qty − cum`을 더한다. 6·8단계는 하지 않는다 — 의도는 이미 끝났고 그 `result`는 고치지 않는다(11절).
5. `await positions.upsert(tx, effect.position)`.
6. `FILLED`면 그 주문의 취소 시도 중 `PENDING`·`ACKED`·`UNKNOWN`인 행을 `MOOT`로 닫는다(`closed_at=tx.now`). `SENDING`은 두고, 취소 결과 트랜잭션 뒤의 검증(5.6절 C6)이 닫는다.
7. 이벤트: `FillRecorded`, `OrderUpdated`, `PositionUpdated`.
8. `FILLED`면 `await chain.settle(tx, 갱신된 주문)`.
9. `tx.after_commit`: `observed(order_id)`를 set, 관측 시각 갱신, `effect.shortfall_qty > 0`이면 `reconciler.request(ReconcileScope.FULL)`(원장보다 많이 팔렸다 — 보유 대조가 맞춘다).

커밋 뒤 버스가 `fill.recorded`·`position.updated`로 보호 청산과 대사를 깨운다(구독은 그쪽 일이다).

### 5.2 WS 경로

`on_order_event`는 `put_nowait`만 한다. 수신함은 프레임을 합치거나 고르지 않는다(시세 큐와 다르다). 용량 `INBOX_MAX`를 넘는 일은 종목당 살아 있는 주문 하나라는 제약에서 정상적으로는 없고, 넘치면 2.3절 표대로 한다. 소비 태스크는 프레임을 도착 순서대로 하나씩 `_handle`한다. 한 프레임의 처리에서 난 예외는 기록하고 다음 프레임으로 간다(`reconciler.request(ReconcileScope.ORDERS)`를 건다).

`_handle(event)`:

1. `order = await orders.by_broker_no(timeutil.trade_date_of(event.received_at), event.broker_order_no)`.
2. 없으면: `event.orig_order_no`로 다시 찾는다. 찾으면 그 주문의 관측으로만 쓴다(`observed` set — 우리 주문에 대한 취소·정정 접수 프레임이다). 그것도 없으면 5.3절.
3. 있으면 관측 시각을 갱신하고 `observed(order.id)`를 set 한다. `event.kind`가 `FILL`이 아니면: `CANCEL_OR_MODIFY`·`REJECT`일 때 `reconciler.request(ReconcileScope.ORDERS)`를 걸고 끝낸다. **WS 프레임만으로 주문을 `CANCELED`로 닫지 않는다** — 취소·소멸의 확정은 REST 관측 쌍(5.4절)으로만 한다. 이유: 취소 수량은 `qty − filled_qty`여야 하는데(`Order`의 검증), 프레임이 빠졌다면 WS만으로는 최종 누적 체결을 알 수 없다. 취소 프레임은 그 확인을 **즉시 깨우는 신호**다(아키텍처 7.1절 11단계의 "WS 프레임 또는 미체결 조회"를 이렇게 구현한다).
4. `FILL` 프레임의 검사(위에서부터, 걸리면 기장하지 않는다):

| 검사 | 걸리면 |
|---|---|
| `event.symbol != order.symbol` | 로그 `error fill_symbol_mismatch`, `reconciler.request(ORDERS)`. 번호가 거래소마다 따로 매겨질 수 있다면(13절) 남의 체결이다. 우리 주문에 적지 않는다 |
| `event.side`가 있고 `order.side`와 다르다 | 한 트랜잭션에서 차단 `SIDE_MISMATCH`(`ALL`) + `SymbolBlockChanged` → 커밋 뒤 `await trading.halt(StateReason.ORDER_PATH_FAULT)`, `reconciler.request(ORDERS)`(차이 행은 대사가 남긴다, 7.4절). F05 |
| `event.cum_filled_qty is None` 또는 `event.order_qty != order.qty` 또는 `cum > order.qty` | `reconciler.request(ORDERS)` |
| `cum ≤ order.filled_qty` | 무시(F18) |
| 주문이 `CANCELED`·`EXPIRED`인데 `event.exec_qty_hint`가 `cum − order.filled_qty`와 다르다(힌트가 없는 것도) | `reconciler.request(ORDERS)`. 닫힌 주문에는 교차 확인이 되는 프레임만 바로 적는다 — 취소 확인 프레임의 "미체결 0"이 체결로 읽히는 일을 막는다(13절). 나머지는 REST가 채운다(5.4절 4단계) |
| `event.exec_price is None` | `reconciler.request(ORDERS)`(REST가 금액과 함께 넣는다) |
| `event.exec_qty_hint`가 있고 `cum − order.filled_qty`와 다르다 | `reconciler.request(ORDERS)` — 프레임이 빠졌거나 필드 뜻이 다르다. 건별 수량은 **더하지 않고** 교차 확인에만 쓴다. 그리고 자기 트랜잭션 하나로 `BrokerWireDrift(api_id=FILL_DRIFT_API_ID, missing_keys=(), unexpected_keys=("exec_qty_hint:mismatch",))`를 남긴다(마지막으로 낸 지 `DRIFT_MIN_INTERVAL_S`가 지났을 때만 — 아키텍처 부록 B의 `WS_FILL_QTY_SOURCE` 행) |

5. 통과하면 `_book(order.id, cum, amount_krw=money.notional_krw(event.exec_price, delta), price=event.exec_price, price_estimated=(event.exec_qty_hint is None), broker_exec_no=event.exec_no, source=FillSource.WS, executed_at=event.event_at or event.received_at)`. `fee_krw_hint`·`tax_krw_hint`는 쓰지 않는다(브로커 값은 `ADJ`로만 들어온다).

### 5.3 접수 전 프레임 버퍼

주문 POST의 응답보다 WS 프레임이 먼저 올 수 있고, 애매한 결과 뒤에는 프레임이 유일한 단서다.

- **넣는 조건**: 번호도 원 번호도 원장에 없고, `await orders.live(event.symbol)`의 주문이 `PENDING_SUBMIT`·`SUBMITTING`·`UNKNOWN` 가운데 하나다. 그 종목의 버퍼(`deque`, 최대 `PREACK_BUFFER_MAX`)에 `(event, clock.now())`를 넣는다.
- **조건이 아니면**(그 종목에 우리가 보낸 것이 없다): 프레임을 버리고 `reconciler.request(ReconcileScope.ORDERS)`만 한다. 외부 주문 행(`foreign_orders`)·차단·차이는 대사가 REST로 확인한 뒤에만 만든다(7.3절 6단계) — 프레임 하나로 종목을 막지 않고, 외부 주문 행을 만드는 곳은 대사 하나뿐이다.
- **`on_acked(order)`**(`OrderManager`가 접수 커밋 뒤 락 안에서, `adopt`가 채택 커밋 뒤에 부른다): 그 종목 버퍼에서 `broker_order_no == order.broker_order_no`인 프레임을 도착 순서대로 꺼내 `_handle`에 다시 넣는다. 다른 번호의 프레임은 남긴다. 목록의 증거력이 아직 확인되지 않았으면 `reconciler.request(ReconcileScope.ORDERS)`도 건다(살아 있는 동안 미체결 목록에서 한 번 보아 두려는 것이다, 5.4절).
- **`hint_for(order)`**: 그 종목 버퍼의 프레임 가운데 `side`가 없거나 같고, `order_qty`가 없거나 `order.qty`와 같고, 수신 시각이 `order.sent_at − system_clock_skew_block_s` 이후인 것의 번호 집합. 정확히 하나면 그 번호, 아니면 `None`.
- **보존과 방출**: 프레임은 `exec_unknown_match_window_s` 동안 둔다. 기한이 지났거나 그 종목에 `PENDING_SUBMIT`·`SUBMITTING`·`UNKNOWN` 주문이 더 없으면, 남은 프레임을 버리고 위 "조건이 아니면"처럼 대사 요청을 한 번 건다. 소비 태스크는 버퍼가 비어 있지 않을 때만 가장 이른 기한까지의 시간 제한을 걸고 수신함을 기다린다(버퍼가 비면 타이머가 없다).

### 5.4 스윕, REST 대조, 채택, `ADJ`

**`sweep`** — 미체결 조회와 당일 체결 조회를 한 쌍으로 하고 원장에 대조한다. `broker_allowed()`가 거짓이면 부르지 않고 `BrokerUnavailable`을 올린다(2.3절).

1. 합치기: 같은 범위(`symbol`)의 스윕이 **대기 중**이면 거기에 합류한다. **실행 중**이면 그것이 끝난 뒤 시작할 다음 세대 하나를 예약하고 그 결과를 기다린다(요청보다 먼저 시작한 조회의 결과는 받지 않는다). 범위가 다른 스윕은 차례로 돈다. 본체(2~3단계)는 일회성 태스크 `execution.sweep:<n>`에서 돌고 호출자들은 `_Flight`로 결과를 기다린다 — 호출자 하나가 취소돼도 스윕과 다른 대기자는 영향을 받지 않고, 본체의 예외는 기다리던 모든 호출자에게 그대로 올라간다.
2. `open_ = await broker.list_open_orders(symbol, priority=priority, deadline_at=now + kiwoom_query_total_timeout_s)` → 이어서 `fills_ = await broker.list_fills_today(symbol, priority=priority, deadline_at=…)`. **순서는 미체결 먼저**다: 미체결 목록에 없는 주문은 그 시점에 이미 끝났고, 나중에 받은 체결 목록은 그때까지의 체결을 모두 담는다. 반대로 받으면 사이의 체결을 놓친 채 취소로 닫을 수 있다.
3. `report = await self.sync_orders(open_, fills_, source=source, eod=eod)`. `report.findings`가 있으면 `reconciler.request(ReconcileScope.ORDERS)`(차이 행 기록은 대사의 일이다).
4. `BrokerError`는 그대로 올린다(아무것도 반영하지 않는다). 호출자: 취소 검증(5.6절), 수명 루프(5.7절), 해소 루프(6.3절), 복구(6.5절), 장 종료 만료(5.9절).

**목록의 증거력** (아키텍처 7.2절 끝) — "목록에 없다"는 그 조회가 **우리 주문을 보여 준다는 것이 확인된 뒤에만** 증거다. 조회의 거래소 구분 같은 잠정 값이 틀리면 조회는 성공하면서 빈 목록을 준다. 그 목록을 믿으면 살아 있는 주문을 닫고, 모든 취소를 확정으로 보고, `UNKNOWN`을 부재로 증명하게 된다.

- **확인**: 미체결 목록에서 우리 주문번호(`known`)를 한 번 본 것이다. 당일 체결 목록에서만 본 것은 확인이 아니다(그 목록은 지금 살아 있는지를 말하지 못한다). 확인되면 `await mark_orders_visible(True)`(실패는 경고만)이고, 이 프로세스에서는 다시 묻지 않는다.
- **시작값**: `await orders_visible()`(`broker.md` 8.7절의 `parts.visibility.get`. 값의 자리는 그 하나뿐이다). `True`면 이미 확인됐다. `None`(잰 적이 없거나 조회 스위치가 바뀌었다)이면 위의 확인을 기다린다. `False`(`doctor`의 P7이 보이지 않는다고 쟀다)면 미체결 목록과 당일 체결 목록 **양쪽**에서 우리 번호를 한 번씩 본 뒤에야 `True`로 바꾼다. `settings.kiwoom_env is KiwoomEnv.SIM`이면 언제나 확인된 것이다(내장 시뮬레이터의 스위치는 우리 코드와 같은 값이다).
- **확인되지 않았으면** 보고서의 `proves_absence`가 거짓이고, 부재로는 아무것도 하지 않는다: 주문을 닫지 않고, 취소를 확정하지 않고(5.6절 C6), 해소기의 부재 관찰로 세지 않는다(6.3절). 아래 2.4의 "닫는다"에 닿은 주문은 닫는 대신 사람에게 넘긴다 — `needs_operator`가 아니면 한 트랜잭션에서 같은 상태의 CAS로 `needs_operator=True` + `OrderUpdated`, 커밋 뒤 `await trading.halt(StateReason.RECONCILE_MISMATCH, "orders_not_visible")`(진입만 멈춘다). 이미 서 있으면 둘 다 하지 않는다(주문마다 한 번). 뒤에 확인되면 다음 대조가 평소대로 닫는다. 정지는 운영자가 푼다. 운영자가 할 일: HTS에서 그 주문을 확인하고, 조회 스위치를 `doctor --orders`(P7)로 잰다.

**`sync_orders`** — 대사(7.3절 3단계)와 `sweep`이 부른다. 전제: 두 스냅샷의 `symbol` 범위가 같고 `fills.fetch_started_at ≥ open_orders.fetch_started_at`. 어기면 `ContractError`. `T = open_orders.fetch_started_at`.

1. 색인과 증거력(위): `open_by_no` = `open_orders.orders` 가운데 `is_cancel_or_modify`가 아닌 것, `fill_by_no` = `fills.fills`(같은 번호가 여럿이면 `cum_filled_qty`가 가장 큰 행), `hist_by_no` = `history`(EOD만). 원장 쪽: `day = await orders.day_orders(trade_date_of(T))`(범위 종목만. 지난 거래일의 주문은 오늘의 목록과 대조하지 않는다 — 5.9절), `known` = 그 주문들의 `broker_order_no` 집합.
2. **살아 있는 주문**(`SUBMITTED`·`PARTIALLY_FILLED`·`CANCEL_PENDING`)마다, 주문 하나에 트랜잭션 하나(`critical=True`), 그 안에서 주문을 다시 읽고:
   1. 신원 검사(걸리면 기장하지 않고 이상으로 보고): 브로커 행의 종목이 다르거나 수량(`BrokerOrder.qty` 또는 `BrokerFill.order_qty`)이 `order.qty`와 다르면 `ORDER_MISMATCH`. 방향이 있고 다르면 `SIDE_MISMATCH`. `cum = max(fill_row.cum_filled_qty, open_row.filled_qty)`(없는 쪽은 0)가 `order.qty`를 넘으면 `FILL_EXCESS`. 뒤의 둘은 **같은 트랜잭션에서** 차단(`SIDE_MISMATCH` 또는 `FILL_EXCESS`, `ALL`)을 걸고 커밋 뒤 `trading.halt(ORDER_PATH_FAULT 또는 EXECUTION_FAULT)`를 부른다(F05·F06). 차단과 정지는 `(주문, 코드)`마다 이 프로세스에서 **한 번만** 한다(`_raised`. WS 경로와 함께 쓴다): 브로커의 체결 목록은 그날 내내 같은 모순을 보여 주므로, 되풀이하면 운영자가 확인하고 푼 정지를 다음 대조가 다시 건다. 이상 보고(`findings`)는 매번 한다.
   2. `cum > order.filled_qty`면 `_book`의 2~8단계를 이 트랜잭션에서 실행한다. 금액은 아래 "REST 금액 규칙".
   3. 미체결 목록에 **있으면** 여기서 끝(취소 대기 중이면 그대로 대기). `_absent`에서 지운다.
   4. 목록에 **없고** 아직 종결이 아니면, 위에서부터 처음 맞는 줄. 닫지 않은 주문의 id는 `absent`에 넣는다:

| # | 조건 | 처리 |
|---|---|---|
| 가 | `CANCEL_PENDING`이고 취소 시도 중 `ACKED`가 있다 | **닫는다**: `CANCEL_CONFIRMED` → `CANCELED`, `canceled_qty = qty − filled_qty`, 사유 `CANCEL_CONFIRMED`. 취소 시도 `ACKED`·`UNKNOWN` → `CONFIRMED`. `chain.settle(tx, 주문, cancel_reason=마지막 시도의 reason)` |
| 나 | `eod` | **닫는다**: `CANCEL_PENDING`이면 가와 같은 전이. 아니면 `EXPIRE` → `EXPIRED`, 사유 `EOD_EXPIRED`, `settle` |
| 다 | `order.acked_at ≥ T − RACE_GUARD_S` | 세지 않는다(접수와 조회의 경합) |
| 라 | `_absent`에 없다(첫 부재), 또는 `T < _absent[id] + RACE_GUARD_S` | 주문을 건드리지 않는다. 첫 부재면 `_absent[id] = T`를 적는다. 어느 쪽이든 재확인을 예약한다 |
| 마 | 그 밖(시작이 5초 이상 떨어진 완전한 조회 두 번에 연속으로 없다) | **닫는다**: `CANCEL_PENDING`이면 가와 같은 전이(마지막 시도가 접수되지 않았어도). 아니면 `BROKER_CANCELED` → `CANCELED`, `canceled_qty`, 사유 `BROKER_SIDE`, `settle` |

      "닫는다"의 CAS는 `closed_at=tx.now`와 `needs_operator=False`를 함께 쓴다(닫힌 주문에 사람이 할 일은 없다). `proves_absence`가 거짓이면 닫는 대신 위 "확인되지 않았으면"대로 한다. 한 번의 부재로 닫지 않는 까닭(라): 목록이 늦거나 한 번 빠진 것을 소멸로 보면 살아 있는 주문을 잃고, 그 종목에 다음 주문이 나간다. 재확인은 일회성 태스크 `execution.recheck:<n>`이 `RACE_GUARD_S`초 쉰 뒤 `reconciler.request(ReconcileScope.ORDERS)`를 부르는 것이고, 하나가 살아 있으면 더 만들지 않는다.

   5. 이벤트 `OrderUpdated`(상태가 바뀌었을 때). 커밋 뒤 관측 시각 = `T`, `observed` set.
3. 2단계에서 REST가 체결을 새로 넣은 주문의 id를 `healed_order_ids`에 모은다(WS가 놓친 것 — `FILL_GAP`).
4. **당일 닫힌 주문**(`day` 가운데 `FILLED`·`CANCELED`·`EXPIRED`이고 `broker_order_no`가 있는 것). 원장에서 닫혔어도 그날은 계속 본다(아키텍처 7.3절 3단계, F64). 1~3은 `closed_at ≤ T − RACE_GUARD_S`인 주문만이다:
   1. 신원 검사는 2.1과 같다(차단과 정지까지).
   2. `cum > order.filled_qty`면 증가분을 `_book`으로 그 주문과 포지션에 기장한다(상태는 그대로). id를 `healed_order_ids`에 넣는다(`FILL_GAP`).
   3. 미체결 목록에 `remaining_qty > 0`으로 있으면 원장이 놓친 **살아 있는 주문**이다. 처음 보았으면 `_reappeared[id] = T`를 적고 재확인을 예약한다. `T ≥ _reappeared[id] + RACE_GUARD_S`인 조회에서 다시 보이면 한 트랜잭션에서 차단 `FOREIGN_ORDER`(`ALL`, `ref_order_id=order.id`)를 걸고 이상 `OrderFinding(FOREIGN_ORDER, symbol, order.id, …)`을 보고한다(보이는 동안 매번. 차이 행은 7.4절이 한 번만 만든다). **자동으로 취소하지 않는다** — 외부 주문과 똑같이 운영자가 정리한다. 목록에서 사라지면 `_reappeared`에서 지운다.
   4. `fill_row.cum_filled_qty == order.filled_qty`면 아래 `ADJ` 규칙.
5. `unknown` = `open_by_no`에서 번호가 `known`에 없는 행, `unknown_history` = `hist_by_no`에서 `known`에도 `open_by_no`에도 없는 행, `unknown_fills` = `fill_by_no`에서 번호가 `known`에 없는 행. 이 함수는 그것들을 **돌려주기만** 한다(채택은 6.3절, 외부 주문 기록은 7.3절). 보고서의 `symbol`·`fetch_started_at`은 미체결 스냅샷의 값, `server_time`은 `fills.server_time or open_orders.server_time`, `proves_absence`는 1단계의 증거력이다.

**REST 금액 규칙**(증가분 `delta = cum − order.filled_qty`): 브로커의 누적 금액 `total` = `fill_row.filled_amount_krw` → 없으면 `int((fill_row.avg_price × cum).to_integral_value(ROUND_HALF_UP))` → 없으면 `open_row.filled_amount_krw`. `total`이 있고 `total > order.filled_amount_krw`면 `amount = total − order.filled_amount_krw`, `price = int((Decimal(amount) / delta).to_integral_value(ROUND_HALF_UP))`, `price_estimated=False`. 아니면 `price = order.limit_price`, `amount = money.notional_krw(price, delta)`, `price_estimated=True`. 그것도 없으면(가격 정보가 없는 시장가) 기장하지 않고 `ORDER_MISMATCH`로 보고한다. REST 행의 `broker_exec_no`는 쓰지 않는다(`None`). `executed_at = fill_row.last_exec_at or T`.

**`ADJ` 규칙**(주문당 한 행, 종결 뒤 금액·비용을 브로커 값에 맞춘다): 조건은 주문이 종결이고 `order.filled_qty > 0`이고 `order.fee_tax_source is not BROKER`이고 `fill_row.cum_filled_qty == order.filled_qty`이며, **수수료와 세금이 둘 다 있거나**(`fill_row.fee_krw`·`tax_krw`) **`eod`인 것**. 계산: `b_amount` = 위 `total`(없으면 `order.filled_amount_krw`), `b_fee = fill_row.fee_krw`(없으면 `order.fee_krw`), `b_tax` 같음. `d_* = b_* − order.*`.

1. 셋 다 0이면: 수수료·세금이 있었을 때만 `orders.cas_state(…같은 상태…, OrderPatch(fee_tax_source=BROKER))`. 행은 만들지 않는다.
2. 아니면 한 트랜잭션에서: `effect = ledger.apply_adjustment(position, side=order.side, d_amount_krw=…, d_fee_krw=…, d_tax_krw=…, trade_date=order.trade_date, at=tx.now)` → `insert_fill(Fill(kind=ADJ, cum_qty_after=order.filled_qty, qty=0, price=None, amount_krw=d_amount, fee_krw=d_fee, tax_krw=d_tax, fee_tax_source=BROKER(수수료가 있었을 때) 또는 ESTIMATED, realized_pnl_krw=effect.realized_pnl_krw, source=FillSource.EOD_AUDIT if eod else FillSource.REST_TRUEUP, …))` → `False`면(이미 `ADJ`가 있다) 끝내고, `eod`이면 `ORDER_MISMATCH`로 보고 → `orders.cas_state(…같은 상태…, OrderPatch(filled_amount_krw=b_amount, fee_krw=b_fee, tax_krw=b_tax, fee_tax_source=…))` → `positions.upsert` → `FillRecorded(qty=0, price=None)`, `OrderUpdated`, `PositionUpdated`.

**`adopt`** — 해소기(6절)만 부른다. 브로커 주문 `broker_order_no`를 원장 주문 `order_id`의 것으로 받아들인다. 한 트랜잭션(`critical=True`):

1. 주문을 다시 읽는다. `attribution is LATE_ADOPTED`면 상태가 `NOT_SENT`이고 `state_reason == absent_proven`이어야 하고, 그 밖에는 `UNKNOWN`이어야 한다. 아니면 `StaleStateError(current=order)`.
2. `row`는 그 번호의 미체결 행(`in_open_list=True`) 또는 주문 내역 행(`False`), 없으면 `None`이다. `cum = max(fill_row.cum_filled_qty, row.filled_qty)`(없는 쪽은 0), 금액은 위 규칙대로. 계기는 위에서부터 처음 맞는 것:
   - `cum == qty` → `…_FILLED`.
   - `in_open_list` → `cum == 0`이면 `…_SUBMITTED`, 아니면 `…_PARTIAL`.
   - `row is None`(당일 체결 목록에서만 보았다. 따라서 `cum > 0`) → `…_PARTIAL`. **살아 있는 것으로 받아들인다**: 미체결 조회와 체결 조회 사이에 접수돼 일부 체결된 주문이 이렇게 보인다. 정말 끝난 주문이면 다음 대조가 두 번의 부재로 닫는다.
   - 주문 내역 행이고 `cum < qty` → `order.trade_date`가 지난 날이거나 `source is FillSource.EOD_AUDIT`이거나 목록의 증거력이 확인됐으면 `…_CANCELED`(`canceled_qty = qty − cum`), 아니면 살아 있는 것으로(`cum == 0`이면 `…_SUBMITTED`, 아니면 `…_PARTIAL`).

   접두는 `ADOPT`(`UNKNOWN`에서) 또는 `LATE_ADOPT`. 다음 상태는 `apply_order(order.state, 계기, state_reason=order.state_reason)`.
3. `cum > 0`이면 `EXEC` 한 행(`cum_qty_after=cum`, `qty=cum`)을 넣고 포지션에 적용한다(`_book`의 2·3·5단계).
4. `orders.cas_state(tx, id, (order.state,), 다음 상태, OrderPatch(broker_order_no=…, attribution=attribution, state_reason=reason, needs_operator=False, acked_at=tx.now if row is None else (row.order_time or order.sent_at), filled_qty=cum, filled_amount_krw=…, fee_krw=…, tax_krw=…, fee_tax_source=…, canceled_qty=…, closed_at=종결이면 tx.now))`. `DuplicateKeyError`(번호가 다른 주문의 것이다, 또는 늦은 채택이 그 종목의 다른 살아 있는 주문과 부딪혔다)는 그대로 올린다.
5. 이벤트 `FillRecorded`(3단계가 있었을 때), `OrderUpdated`, `PositionUpdated`. 이어서 `await in_tx(tx, 주문)`(해소기가 차단 해제와 `OrderResolved`를 같은 트랜잭션에 넣는다). 종결이면 `chain.settle`.
6. 커밋 뒤 `await self.on_acked(주문)`(버퍼에 있던 그 번호의 프레임 적용). 갱신된 주문을 돌려준다.

### 5.5 `execution/cancels.py` — `CancelService`의 공개면

```python
class CancelService:                       # CancelOps(2.2절)
    def __init__(self, *, db: DatabasePort, orders: OrderRepo, intents: IntentRepo, account: AccountRepo,
                 broker_log: BrokerLogRepo, broker: BrokerPort, calendar: MarketCalendarPort,
                 trading: TradingStatePort, events: EventPublisher, bus: EventBus, chain: ChainOps,
                 fills: FillIngestor, clock: Clock, supervisor: Supervisor, settings: TraderSettings,
                 broker_allowed: Callable[[], bool]) -> None: ...
    def start(self) -> None: ...             # 루프 execution.lifetimes를 띄운다(2.3절). 시작 13단계
    async def run(self) -> None: ...         # 루프 본체(5.7절). 진입 시 버스 구독(order, fill)
    async def cancel(self, order_id: int, reason: CancelReason) -> OrderActionState: ...
    async def cancel_all(self, flt: OrderFilter, reason: CancelReason, *, deadline_at: datetime) -> CancelAllOutcome: ...
    async def expire_day_orders(self, trade_date: date) -> int: ...
    async def resume_actions(self) -> int: ...
    async def drain(self, deadline_at: datetime) -> int: ...
```

### 5.6 취소 흐름

`cancel(order_id, reason)`의 반환값은 **호출자가 알아야 할 결과**다: 주문이 취소로 끝났으면 `CONFIRMED`, 다른 이유로 끝났으면(전량 체결 등) `MOOT`, 취소를 보내지 않았으면 `NOT_SENT`, 접수됐지만 아직 확인되지 않았으면 `ACKED`, 거부가 이어져 포기했으면 `REJECTED`, 결과를 모르면 `UNKNOWN`. `cancel`은 `exec_cancel_all_deadline_s` 안에 돌아온다. 그때 태스크가 아직 일하고 있으면 마지막 시도의 상태가 답이다.

**세는 규칙**(아키텍처 5.10절). `OrderAction.attempt`는 주문별 일련번호이고 상한이 없다. 상한 `CANCEL_MAX_ATTEMPTS`는 **보낸 시도**, 곧 `state`가 `PENDING`·`NOT_SENT`가 아닌 행만 센다(`sent_at`으로 세지 않는다 — 선기록이 보내기 전에 적는 값이다). 보내지 않았음이 증명된 시도는 세지 않으므로, 회로 차단기가 열린 동안의 취소가 횟수를 태우지 않는다. 자동 사유(`TTL`·`REPRICE`·`STALE`·`SHUTDOWN`·`DUPLICATE`)는 그 주문의 모든 행에서 세고, **강한 사유**(세기 순서 `KILL > OPERATOR > PREEMPT > EOD`)는 그 요청 뒤에 만든 행에서만 센다. 그래서 자동 취소가 상한을 다 쓴 주문에도 kill·운영자·선점·마감 취소는 다시 나간다. `needs_operator`는 이 판단에 쓰지 않는다.

C0. **입구**(호출자 쪽, 순서대로):

   1. `order = await orders.get(order_id)` — 없으면 `NotFound`.
   2. 사유가 `REPRICE`가 아니면 `chain.stop_chain(order.intent_id)`(4.5절). 주문이 이미 끝났거나 도는 취소에 합류하는 경우에도 한다.
   3. 종결이면 `MOOT`(아무것도 쓰지 않는다). `not trading.permits_cancel()`이거나 `not broker_allowed()`면 `NOT_SENT`(기록도 전송도 없다).
   4. 진행표에 그 주문이 있으면 합류한다. 새 사유가 도는 취소의 사유보다 강하면 그 취소의 **사유를 새 사유로 바꾸고**, 세는 기준을 지금의 행 수로 옮기고, C7에서 쉬고 있으면 깨운다. 이미 적힌 시도 행의 `reason`은 그대로이고 다음 행부터 새 사유다(11절). 약하거나 같으면 합류만 한다. 진행표에 없으면 일회성 태스크 `execution.cancel:<n>`을 띄운다.
   5. 결과를 `exec_cancel_all_deadline_s`까지 기다린다. 시간이 지나거나 호출자가 취소돼도 태스크는 끝까지 간다.

태스크는 아래를 되풀이한다.

C1. `async with chain.symbol_lock(order.symbol):`(그 종목의 제출 POST가 진행 중이면 끝날 때까지 기다린다) — C2~C5가 락 안이다.

C2. 주문과 `rows = await orders.actions(order_id)`를 다시 읽고 위에서부터 처음 맞는 줄:

   - 종결 → 이 태스크가 시도를 하나라도 만들었으면 C6 표의 첫 두 줄대로 답하고, 아니면 `MOOT`.
   - `UNKNOWN`·`PENDING_SUBMIT`·`SUBMITTING`(번호가 없다) → `NOT_SENT`.
   - `not trading.permits_cancel()`이거나 `not broker_allowed()` → 마지막 시도의 상태(이 태스크가 만든 것이 없으면 `NOT_SENT`)로 끝낸다. 다시 허용되면 T3이 잇는다.
   - 마지막 행이 `SENDING`(앞선 태스크의 결과 기록 실패의 흔적) → 한 트랜잭션에서 `LOSE_TRACK`으로 `UNKNOWN`으로 돌리고 다음 줄로.
   - 마지막 행이 `UNKNOWN`(앞선 태스크가 남긴 것이다. 이 태스크의 애매한 시도는 C6이 닫거나 반환하므로 여기 오지 않는다) → **보내기 전에 조회한다**(아키텍처 5.10절). 락을 놓고 `fills.sweep(symbol=order.symbol)`(`BrokerError`면 `exec_cancel_confirm_timeout_s` 뒤 다시, 모두 `CANCEL_VERIFY_SWEEPS`번까지). 성공한 스윕의 `absent`에 이 주문이 없으면 그 행을 `REJECT`로 `REJECTED`로 닫고(체결 기장이나 부재 처리가 먼저 닫았으면 그대로 두고) 쉬지 않고 C1로 간다: 살아 있으면 C3이 새 시도를 보내고, 종결됐으면 첫 줄이 답한다. `absent`에 있거나 스윕이 모두 실패했으면 `UNKNOWN`을 반환한다. **강한 사유도 예외가 아니다**: 살아 있다는 근거 없이 다시 보내지 않고, 되풀이하는 쪽(`ops.md` 6.1.6절의 kill, 보호 청산 워커의 선점, 5.7절 T3)이 부를 때마다 다시 조회한다.
   - 마지막 행이 `ACKED`이고 `now − sent_at ≤ exec_cancel_all_deadline_s` → 접수된 취소가 확인을 기다리는 중이다. 새로 보내지 않고 C6으로.
   - 보낸 시도(위의 규칙)가 `CANCEL_MAX_ATTEMPTS` 이상 → C8.

   그 밖이면 `n = len(rows) + 1`.

C3. **취소 선기록**(`durable=True`), 한 트랜잭션: 주문이 `CANCELABLE_ORDER_STATES`면 `REQUEST_CANCEL` → `CANCEL_PENDING` + `OrderUpdated`(`needs_operator`가 서 있었으면 같은 패치에서 내린다 — 새 취소가 나가는 중이고, 또 실패하면 C8이 다시 세운다. 알림은 같은 주문·상태면 10분에 한 번이다(core의 간격 제한) — kill과 보호 청산은 취소를 되풀이해 요청하므로, 제한이 없으면 거부가 이어지는 동안 같은 긴급 알림이 쌓인다. 이미 `CANCEL_PENDING`이면 그대로) → `action_id = orders.insert_action(tx, OrderAction(order_id=…, attempt=n, reason=reason, state=OrderActionState.PENDING, created_at=tx.now))` → `orders.cas_action(tx, action_id, (PENDING,), SENDING, OrderActionPatch(sent_at=tx.now))`.

C4. **전송**: `ack = await broker.cancel_order(CancelRequest(client_key=order.client_key, symbol=order.symbol, orig_broker_order_no=order.broker_order_no, qty=None), deadline_at=clock.now() + kiwoom_order_total_timeout_s)`. `qty=None`은 "잔량 전부"다. 수량을 계산해 넣지 않는다.

C5. **취소 결과**(`critical=True`), 한 트랜잭션. 호출 기록(`ack.call` 또는 `error.call_log`)에 `order_id`·`action_id`를 채워 `broker_log.add_call`.

| 결과(위에서부터) | 시도 행 | 그 밖 |
|---|---|---|
| `CancelAck` | `ACK` → `ACKED`, `broker_order_no=ack.broker_order_no` | — |
| `BrokerActionMismatch` | `LOSE_TRACK` → `UNKNOWN`, `result_code=error.code` | 주문 `needs_operator=True`, 차단 `TRIPWIRE`(`ALL`), 커밋 뒤 `trading.halt(ORDER_PATH_FAULT)`. 태스크는 `UNKNOWN`을 돌려주고 끝난다 |
| `BrokerRejected` | `REJECT` → `REJECTED`, `result_code=error.reject_code`, `closed_at` | — |
| `error.never_reached_server`(limiter 기한, 연결 실패, 열린 차단기) | `NOT_SENT` → `NOT_SENT`, `closed_at` | 세지 않는다. `BrokerUnavailable.retry_after_s`가 있으면 C7의 쉬는 시간에 쓴다 |
| 그 밖(애매, 유량 거부, 재인증 코드, 점검, 뜻밖의 예외) | `LOSE_TRACK` → `UNKNOWN`, `result_code=error.code`(`AgentError`가 아닌 예외면 `"unexpected"`) | `BrokerAuthExpired`였으면 락을 놓은 뒤 `broker.ensure_session()`(실패는 무시) |

C6. **검증**(락 밖). 시도가 `NOT_SENT`면 확인할 것이 없으므로 바로 C7. 그 밖에는 `report = await fills.sweep(symbol=order.symbol)` 뒤 주문을 다시 읽는다. 스윕이 `BrokerError`면 `exec_cancel_confirm_timeout_s` 뒤 다시 한다(횟수에 든다).

| 주문 | 시도 행 | 처리 |
|---|---|---|
| `FILLED` | `ACKED`·`UNKNOWN` → `MOOT`(이미 닫혔으면 그대로) | 반환 `MOOT` |
| `CANCELED`·`EXPIRED` | `ACKED`·`UNKNOWN` → `CONFIRMED` | 반환 `CONFIRMED` |
| 아직 살아 있음, 시도 `ACKED` 또는 `UNKNOWN` | — | `clock.wait_for(fills.observed(order.id).wait(), exec_cancel_confirm_timeout_s)`(시간 초과는 정상) 뒤 다시 스윕, 모두 `CANCEL_VERIFY_SWEEPS`번. 마지막 `report.absent`에 이 주문이 있으면(목록에서 사라졌지만 아직 닫지 못했다) `RACE_GUARD_S`초 쉬고 한 번 더 — 연속한 두 번째 부재가 되어 5.4절 2.4가 닫는다. 그래도 살아 있으면: `ACKED`는 그대로 두고 **`ACKED`를 반환**(주문은 `CANCEL_PENDING`, 이후는 5.7절 T3). `UNKNOWN`은 주문이 `absent`에 없을 때(= 미체결 목록에 살아 있다) 취소가 반영되지 않은 것이므로 `REJECT` → `REJECTED`(`result_code`는 그대로)로 닫고 C7, `absent`에 있거나 스윕이 한 번도 성공하지 못했으면 `UNKNOWN`을 반환한다(살아 있다는 근거 없이 다시 보내지 않는다) |
| 아직 살아 있음, 시도 `REJECTED` | — | C7 |

C7. **재시도**. 쉬는 동안 더 강한 사유가 합류하면(C0의 4) 바로 깨어난다. 쉬는 것은 락 밖이고 `clock.wait_for(flight.wake.wait(), 쉴 시간)`이다(시간 초과가 정상).

   - 직전 시도가 `REJECTED`: 한 트랜잭션에서 주문을 `CANCEL_FAILED_OPEN`(`filled_qty == 0`) 또는 `CANCEL_FAILED_PARTIAL`로 `SUBMITTED`·`PARTIALLY_FILLED`에 돌려놓고 `OrderUpdated`. `exec_cancel_confirm_timeout_s`를 쉰 뒤 C1로.
   - 직전 시도가 `NOT_SENT`: 주문은 `CANCEL_PENDING` 그대로다(취소를 요청한 상태가 맞다. 이벤트도 없다). `min(CANCEL_UNSENT_RETRY_MAX_S, max(exec_cancel_confirm_timeout_s × 2^(k−1), retry_after_s 또는 0))`초를 쉰 뒤 C1로. `k`는 이 태스크에서 연달아 보내지 못한 횟수(1부터. 사유가 바뀌면 다시 1)다: 5·10·20·30·30…초. 취소가 허용되고 주문이 살아 있는 한 횟수 제한은 없다. 요청 뒤 `exec_cancel_all_deadline_s` 동안 하나도 보내지 못했으면 `needs_operator=True` + `OrderUpdated`를 한 번 남기고(알림) 계속한다.

C8. **소진**(보낸 시도가 상한에 닿았다): 한 트랜잭션에서 주문이 `CANCEL_PENDING`이면 C7의 첫 줄처럼 되돌리고, `needs_operator`가 아니면 `needs_operator=True`를 함께 쓴다 + `OrderUpdated`(카탈로그 규칙이 알린다). 둘 다 이미 그렇다면 아무것도 쓰지 않는다. 마지막 시도 행의 상태를 돌려준다(F38). 이후 **자동 사유**의 취소는 이 주문에 더 나가지 않는다. 운영자가 취소를 다시 누르거나 kill·선점·마감 취소가 오면 기준을 새로 잡고 다시 보낸다(위의 세는 규칙). 운영자가 브로커 화면에서 정리하면 스윕이 두 번의 부재로 닫는다.

취소 결과의 CAS가 0행이면(체결 기장이 먼저 시도 행을 `MOOT`로 닫았다) 그대로 두고 C6으로 간다.

### 5.7 수명 루프 `execution.lifetimes`

주문의 상태를 메모리에 들고 있지 않다. 깰 때마다 원장에서 다시 계산한다. `CancelService`가 메모리에 두는 것은 둘뿐이다: 취소 진행표와 `_started_at`(생성자에서 한 번 읽은 `clock.now()`. 루프가 다시 떠도 바뀌지 않는다). 깨우는 것: 버스 토픽 `order`·`fill`(구독 이름 `execution.lifetimes`, 처리기는 `Event.set`만), 가장 이른 기한, 폴링 주기. **살아 있는 주문이 없고 T4의 대상도 없으면 타이머 없이 깨움만 기다린다.** `broker_allowed()`가 거짓이면 아래를 하지 않고 쉰다(2.3절).

T1. `live = await orders.live()`. T2~T5는 오늘(`trade_date_of(now)`)의 주문만 본다. 지난 거래일의 주문(`UNKNOWN` 제외)이 남아 있으면 — 그날의 내역을 아직 얻지 못했다 — `expire_day_orders(오늘 − 1일)`을 `reconcile_full_interval_s` 간격으로 부른다(5.9절. 그 앞의 날짜도 함께 덮는다).

T2. **기한**: `CANCELABLE_ORDER_STATES`이고 진행 중인 취소가 없는 주문마다 `d = chain.deadline_of(order, await intents.get(order.intent_id))`. `d`가 있고 `now ≥ d[0]`이며 보낸 시도가 상한 미만이면(`needs_operator`가 아니라 시도 행으로 판단한다) `cancel(order.id, 사유)`를 **기다리지 않고** 건다. 사유는 `d[1]`. 단, `d[0] ≤ _started_at`이면(이 프로세스가 뜨기 전에 이미 기한이 지났다) `CancelReason.STALE`로 바꾼다 — 재시작 뒤에는 밀린 재호가를 잇지 않고 사슬을 닫는다(보호 청산은 새 의도로 재무장한다).

T3. **취소 대기 주문**: `CANCEL_PENDING`이고 진행 중인 취소가 없는 주문마다 — 마지막 관측이 `exec_order_poll_interval_s`보다 오래됐으면 스윕. 그래도 살아 있으면 마지막 시도 행을 보고 위에서부터 처음 맞는 줄:

| 마지막 시도 | 처리 |
|---|---|
| `SENDING`(결과 기록 실패의 흔적) | `LOSE_TRACK`으로 `UNKNOWN`으로 돌리고 스윕한 뒤 다음 줄 |
| `UNKNOWN`(재시작의 `resume_actions`가 돌린 것 포함) | 이 깨움에서 성공한 스윕(없었으면 지금 한 번)의 `absent`에 주문이 없으면(목록에 살아 있다) `REJECTED`로 닫고 마지막 줄로. `absent`에 있거나 스윕이 실패했으면 둔다(다음 부재나 사람이 닫는다) |
| `ACKED`이고 `now − sent_at ≤ exec_cancel_all_deadline_s` | 기다린다 |
| `ACKED`(그보다 오래됨) | `needs_operator`가 아니면 `needs_operator=True` + `OrderUpdated`. 이어서 마지막 줄로(다시 보낸다) |
| 종결(`REJECTED`·`NOT_SENT`), 또는 시도 행이 없다 | 그 시도의 사유로 취소를 **잇는다**. 행이 없으면 `STALE`, 사유가 `REPRICE`인데 그 행의 `created_at < _started_at`이면 `STALE` |

   잇는 취소는 새 요청이 아니다: 강한 사유라도 기준을 새로 잡지 않고, 같은 사유로 이어진 마지막 행들부터 센다. 상한이면 C8이 되돌리고 표시한다.

T4. **재호가 잇기**(레벨 트리거): `await intents.open_intents(IntentFilter(states=(IntentState.SUBMITTING,)))` 가운데 살아 있는 주문이 없는 의도마다 사슬의 마지막 주문 `last`를 본다. `last`가 `CANCELED`이고 마지막 취소 시도의 사유가 `REPRICE`이며 그 행의 `created_at ≥ _started_at`이고 이어 가기가 진행 중이 아니면 일회성 태스크 `execution.reprice:<n>`에서 `await chain.continue_chain(intent_id)`(멈춘 사슬이면 그 안에서 닫힌다, 4.5절). 그 밖의 종결 상태로 남아 있으면(재시작 전에 건 재호가 취소 포함) 한 트랜잭션에서 `chain.settle(tx, last)`로 의도를 닫는다.

T5. **폴링 보조**: `CANCELABLE_ORDER_STATES` 주문 가운데 `fills.last_observed_at(order.id)`가 없거나 `exec_order_poll_interval_s`보다 오래된 것이 있으면 `fills.sweep(symbol=그런 주문이 하나면 그 종목, 여럿이면 None, priority=CallPriority.NORMAL)` 한 번. `BrokerError`는 기록만 한다. 오늘의 `session.close`가 지났으면(세션이 없거나 `CalendarMissing`이어도) 간격을 `reconcile_full_interval_s`로 늘린다(밤새 목록에 남은 주문을 10초마다 묻지 않는다).

T6. 다음 깨움 = min(아직 지나지 않은 `d[0]`들, `now` + T5의 폴링 간격). 이미 지난 기한(취소가 도는 중이거나 상한에 닿은 주문)은 넣지 않는다 — 넣으면 루프가 쉬지 않고 돈다. 그때까지 `clock.wait_for(wake.wait(), …)`.

### 5.8 일괄 취소 `cancel_all`

1. 대상 = `await orders.live()` 가운데 `flt`에 맞는 것(`symbol`, `side`, `purposes`, `states`, `intent_id`를 AND로. `trade_date`·`needs_operator`도 주어지면 적용). `requested = len(대상)`, `order_ids` = 대상의 id(오름차순).
2. 대상마다 `cancel(order.id, reason)`을 동시에 건다(주문마다 자기 태스크, 종목 락이 서로 다르다). `PENDING_SUBMIT`·`SUBMITTING`인 대상은 C1에서 제출이 끝나기를 기다렸다가 취소로 이어진다. `UNKNOWN`인 대상은 `NOT_SENT`가 돌아오고, 해소된 뒤 4.3절 9단계의 규칙(채택 뒤에는 6.3절)이 취소한다.
3. `deadline_at`까지 기다린다(`clock.wait_for`). 그 시점에 대상 주문을 다시 읽어 종결된 수를 `confirmed`로, `pending = requested − confirmed`로 돌려준다. 기한 뒤에도 취소 태스크는 계속 간다.
4. `permits_cancel()`이나 `broker_allowed()`가 거짓이면 아무것도 보내지 않고 `CancelAllOutcome(requested=n, confirmed=0, pending=n, order_ids=…)`.

사용처와 인자(호출은 전부 `ops.md`의 영역이다 — 거래 상태 서비스의 부수 효과, 명령 처리기, 일정 작업, 종료 순서): 종료 T3 `OrderFilter(purposes=(ENTRY,))`·`SHUTDOWN`(4.6절의 진입 차단 플래그를 함께 세운다), `pre_close` 작업 `OrderFilter(purposes=(ENTRY,))`·`EOD`, kill `OrderFilter()`·`KILL`, halt `OrderFilter(purposes=(ENTRY,))`·`STALE`(pause는 대기 중인 진입 **의도**만 취소하고 주문은 둔다 — 아키텍처 8.3절), 운영자 명령 `OPERATOR`. 겹쳐 불러도 안전하다: 주문마다 취소 진행표가 하나라 같은 주문에는 한 시도만 돌고, 접수된 취소가 확인을 기다리는 동안에는 새로 보내지 않으며(C2), 결과를 모르는 취소 뒤에는 조회부터 하고(C2), 이미 종결된 주문은 `MOOT`다. 거래 상태 서비스가 kill의 취소를 되풀이하면(`ops.md` 6.1.6절) 그때마다 보낸 시도를 새로 센다. 이 영역은 `trading.state_changed`를 구독하지 않는다 — 부수 효과는 거래 상태 서비스가 포트로 실행하고, 그 호출이 놓치는 전송 중 주문은 4.3절 9단계가 맡는다.

### 5.9 장 종료 만료 `expire_day_orders`

원칙(F44): 당일 주문은 장이 끝나면 남지 않지만, **체결이 있었는지 본 뒤에** 닫는다. 오늘의 주문은 장이 끝난 뒤의 대조로, 지난 거래일의 주문은 그날의 주문 내역으로 본다.

1. `not broker_allowed()`면 0. `trade_date`가 오늘(`trade_date_of(clock.now())`)이면 `session = calendar.session(trade_date)`를 본다: `CalendarMissing`이면 경고를 남기고 0(장이 끝났다는 근거가 없다. 날짜가 바뀌면 4단계가 닫는다), 세션이 있고 `clock.now() < session.close`면 오류 로그를 남기고 0(장중에 부르면 안 된다). 지난 날짜에는 캘린더를 보지 않는다.
2. 대상 = `await orders.live()` 가운데 `order.trade_date ≤ trade_date`. 없으면 0.
3. **오늘의 접수된 주문**이 있으면 `await fills.sweep(source=FillSource.EOD_AUDIT, eod=True)` — 빠진 체결을 먼저 채우고 사라진 주문을 `EXPIRED`·`CANCELED`로 닫는다. `BrokerError`이거나, 대조 뒤에도 살아 있는 주문(목록에 남아 있다, 또는 증거력 미확인)은 **닫지 않는다**: 뒤따르는 `run(EOD, CLOSE)`, 수명 루프의 폴링, 다음 거래일의 4단계가 다시 한다. 보지 않고 만료로 적으면 마감 동시호가에서 체결된 수량과 손익을 잃는다.
4. **지난 거래일의 접수된 주문**: 날짜마다 `rows = await broker.list_order_history(d, deadline_at=now + kiwoom_query_total_timeout_s)`(`is_cancel_or_modify` 행 제외) 뒤 주문마다 `await fills.close_from_history(order.id, 그 번호의 행 또는 None)`. `NotSupported`(내역 조회가 없는 환경)면 모든 주문을 행 없이(`None`) 부른다. `BrokerError`면 기록하고 그날의 주문을 **살아 있는 채로 둔다** — 수명 루프(5.7절 T1), 다음 `pre_market`, 시작 복구(6.5절 V4)가 다시 한다.
5. **번호가 없는 대상**(오늘·지난 거래일 공통)은 `async with chain.symbol_lock(symbol)`(획득은 `exec_cancel_confirm_timeout_s`까지만 기다리고, 못 얻으면 그 주문은 건너뛴다) 안에서 한 트랜잭션:

| 상태 | 처리 |
|---|---|
| `PENDING_SUBMIT` | `ABORT_BEFORE_SEND` → `NOT_SENT`(`RECOVERY_NOT_SENT`) + `settle`(락을 얻었으므로 진행 중인 제출이 없다) |
| `SUBMITTING` | `LOSE_TRACK` → `UNKNOWN`(`RECOVERY_UNKNOWN`) + 차단 `UNKNOWN_ORDER` + `OrderUnknown` |
| `UNKNOWN` | 오늘의 주문이면 `needs_operator=True` + `OrderUpdated`(F44). 상태는 그대로 — 운영자나 `run(EOD, CLOSE)`의 내역 감사가 닫는다. 지난 거래일의 주문은 여기서 건드리지 않는다: `OrderManager.expire_day_orders`가 이어서 `UnknownResolver.close_past_day`를 부른다(4.2·6.4절) |

6. 반환: 이 호출에서 종결된 주문 수.

**`FillIngestor.close_from_history(order_id, row)`** — 지난 거래일의 주문 하나를 닫는다. 한 트랜잭션(`critical=True`)에서 주문을 다시 읽고, `SUBMITTED`·`PARTIALLY_FILLED`·`CANCEL_PENDING`이 아니면 그대로 돌려준다.

1. `row`가 있고 신원이 맞으면(종목·방향·수량이 같고 `row.filled_qty ≤ order.qty`): `cum = row.filled_qty`가 `order.filled_qty`보다 큰 만큼을 `_book`의 2~8단계로 기장한다(금액은 5.4절의 REST 금액 규칙에서 `open_row` 자리에 `row`를 넣은 것이고, 정할 수 없으면 3번으로. `source=FillSource.EOD_AUDIT`, `executed_at=row.order_time or order.acked_at`). 포지션에 적용할 때의 거래일은 `order.trade_date`와 포지션의 `realized_trade_date` 가운데 늦은 날이다(그 사이 오늘의 실현손익이 쌓였으면 지우지 않게).
2. 아직 종결이 아니면 닫는다: `CANCEL_PENDING`은 `CANCEL_CONFIRMED` → `CANCELED`(`canceled_qty`), 나머지는 `EXPIRE` → `EXPIRED`. 사유는 어느 쪽이든 `EOD_EXPIRED`, `closed_at`, `needs_operator=False`. 시도 행: `SENDING`은 `LOSE_TRACK`으로 `UNKNOWN`, 이어서 `ACKED`·`UNKNOWN`은 `CONFIRMED`, `PENDING`은 `NOT_SENT`. `OrderUpdated`, `settle`.
3. `row`가 없거나 신원이 어긋나면 체결 없이 2번만 하고, 그 `OrderUpdated`를 `severity=Severity.WARNING`, `notify=True`, `summary_ko="{symbol} 주문 #{id}: 그날의 내역을 확인하지 못한 채 만료 처리했습니다. HTS에서 체결 여부를 확인하세요"`로 낸다. 닫힌 주문에 `needs_operator`는 남기지 않는다(닫힌 주문에서 그 표지를 내릴 명령이 없다). 체결이 있었다면 보유 대조(7.3절 7단계)가 수량을 맞추고 그 종목의 진입을 막는다.

**`resume_actions()`**(복구 V3): `await orders.actions_in_states((PENDING, SENDING))`의 행마다 `PENDING` → `NOT_SENT`(보내지 않았다), `SENDING` → `LOSE_TRACK` → `UNKNOWN`(보냈을 수 있다). 반환: 바꾼 행 수. 주문 상태는 건드리지 않는다(뒤따르는 스윕과 T3이 정리한다).

**`drain(deadline_at)`**: C3~C5 구간(선기록 뒤, 결과 기록 전)에 있는 취소 태스크가 없어질 때까지 기다린다. 반환: 기한에 아직 그 구간에 있는 수.

## 6. W3-11 — `UNKNOWN` 해소와 시작 복구

### 6.1 `execution/resolver.py` — 공개면

```python
class Candidate(NamedTuple):               # 원장이 모르는 브로커 주문 하나(번호 기준으로 묶은 것)
    broker_order_no: str
    row: BrokerOrder | None                # 미체결 행 또는 주문 내역 행
    fill_row: BrokerFill | None
    in_open_list: bool

def candidates(report: OrderSyncReport) -> tuple[Candidate, ...]: ...
def matches(order: Order, cand: Candidate, *, skew_s: int, window_s: int) -> bool: ...     # 6.2절, 순수

class UnknownResolver:                     # ResolveOps(2.2절)
    def __init__(self, *, db: DatabasePort, orders: OrderRepo, account: AccountRepo, broker: BrokerPort,
                 events: EventPublisher, bus: EventBus, reconciler: ReconcilerPort, trading: TradingStatePort,
                 chain: ChainOps, fills: FillOps,
                 cancel: Callable[[int, CancelReason], Awaitable[OrderActionState]],
                 clock: Clock, supervisor: Supervisor, settings: TraderSettings,
                 broker_allowed: Callable[[], bool]) -> None: ...
    def start(self) -> None: ...             # 루프 execution.resolver를 띄운다(2.3절). 시작 13단계
    async def run(self) -> None: ...         # 루프 본체(6.3절 L1~L5). 진입 시 버스 구독(order)
    async def resolve_unknown(self, order_id: int, action: ResolveAction,
                              broker_order_no: str | None = None) -> Order: ...               # 6.4절
    async def claim(self, report: OrderSyncReport) -> frozenset[str]: ...                     # 6.3절
    async def close_past_day(self, trade_date: date) -> int: ...                              # 6.4절 끝
```

부재 증명의 창이 POST 하나의 전체 기한보다 길어야 한다는 부등식(4.3절 8단계의 논거가 여기에 기댄다)은 설정 적재가 확인한다(`EXEC_UNKNOWN_ABSENCE_WINDOW_S ≥ KIWOOM_ORDER_TOTAL_TIMEOUT_S + EXEC_UNKNOWN_PROBE_INTERVAL_S`, core `settings.py`). 여기서 다시 확인하지 않는다. 생성 시각 `self._born_at = clock.now()`를 기억한다.

메모리 상태: `UNKNOWN` 주문별 추적 기록 `_Track(order_id, base_at, clean, next_probe_at)`. `claim`은 내부 `asyncio.Lock`으로 한 번에 하나만 돈다(해소 루프·대사·복구가 겹쳐 부른다. 락 안에서는 원장 쓰기만 한다).

- **`base_at`**(관찰 창의 시작): 이 프로세스가 보낸 주문(`order.sent_at ≥ self._born_at`)이면 `order.sent_at`. 재시작 전에 보낸 주문이면 그 주문을 처음 추적한 시각 — 아키텍처 7.7.2절의 "관찰 창은 재시작 시각부터 다시 센다".
- **`clean`**: 후보가 0개였던 유효한 관찰의 **연속** 횟수. 후보가 하나라도 보이면 0으로 돌아간다.

### 6.2 일치 함수와 허용 오차

`candidates(report)`: `report.unknown`(→ `in_open_list=True`), `report.unknown_history`(→ `False`), `report.unknown_fills`를 번호로 묶는다. `is_cancel_or_modify`인 행은 뺀다.

`matches(order, cand, skew_s, window_s)` — 아래가 **전부** 참일 때만 참이다. `side`·수량은 `row`에서, 없으면 `fill_row`에서 읽는다.

| 항목 | 조건 | 허용 오차 |
|---|---|---|
| 종목 | 행의 `symbol == order.symbol` | 없음 |
| 방향 | `side`가 `None`이 아니고 `order.side`와 같다 | 없음. 방향을 해석하지 못한 행은 후보가 아니다 |
| 수량 | `row.qty == order.qty`. 체결 행만 있으면 `fill_row.order_qty == order.qty`(`None`이면 `fill_row.cum_filled_qty ≤ order.qty`) | 없음 |
| 가격 | 지정가 주문: `row.price == order.limit_price`. 체결 행만 있으면 `avg_price`가 `None`이거나, 매수 `avg_price ≤ limit_price`, 매도 `avg_price ≥ limit_price`. 시장가 주문: `row.price is None`(체결 행만 있으면 통과) | 없음(가격은 호가 단위에 맞춘 정수다) |
| 시각 | `t = row.order_time`(없으면 `fill_row.last_exec_at`). `t`가 없으면 통과. `row`가 있으면 `order.sent_at − skew_s ≤ t ≤ order.sent_at + window_s`, 체결 행만 있으면 `t ≥ order.sent_at − skew_s` | `skew_s = system_clock_skew_block_s`(30), `window_s = exec_unknown_match_window_s`(30) |

`claim`이 덧붙이는 자격 조건(순수 함수 밖): 그 번호가 `foreign_orders`에 있고 `first_seen_at < order.sent_at − skew_s`이면 후보가 아니다(우리가 보내기 전부터 있던 주문이다). `account.foreign_orders(trade_date)`를 한 번 읽어 판정한다.

**힌트**: `hint = order.hint_order_no or fills.hint_for(order)`. 일치한 후보 가운데 번호가 힌트와 같은 것이 있으면 그것 하나만 남긴다(R3의 "우선").

### 6.3 `claim` — R3~R6과 늦은 발견

입력은 한 번의 **유효한 관찰**(미체결·체결 두 조회가 전 페이지 성공한 쌍)이다. 반환은 이 호출이 책임진 브로커 주문번호의 집합이고, 호출자(대사)는 거기에 없는 것만 외부 주문으로 다룬다. **`observed_at = min(report.fetch_started_at, report.server_time)`**(서버 시각이 없으면 `fetch_started_at`): 부재의 창은 우리 시계와 서버 시계 **양쪽**에서 지나야 한다(아키텍처 7.2절 R5). 빠른 서버 시계는 창을 줄이지 못하고, 느린 서버 시계는 늘리기만 한다.

1. `cands = candidates(report)`. `targets` = `await orders.in_states((OrderState.UNKNOWN,))` 가운데 `trade_date`가 이 관찰의 거래일(`trade_date_of(report.fetch_started_at)`)인 것(오늘의 목록은 지난 거래일의 주문에 대해 아무것도 말하지 않는다 — 6.4절의 `close_past_day`가 맡는다). 처음 보는 주문에 `_Track`을 만든다.
2. **보류**: `await orders.in_states((PENDING_SUBMIT, SUBMITTING))`의 주문과 종목·방향·수량이 같은 후보는 채택하지 않고 반환 집합에만 넣는다(POST가 진행 중인 주문의 것일 수 있다. 외부 주문으로 기록되면 안 된다).
3. `targets`를 id 순으로, 주문 `o`마다: 이 관찰이 `o`의 **부재에** 유효한지 = `report.proves_absence`(목록의 증거력, 5.4절) 그리고 `report.symbol in (None, o.symbol)` 그리고 `report.fetch_started_at ≥ track.base_at`. 후보가 **있다**는 것은 증거력과 상관없이 유효하다. `ms` = 자격이 있고 `matches`가 참인 후보(힌트 규칙 적용).

| 경우 | 처리 |
|---|---|
| `o.state_reason == tripwire` | 자동 해소하지 않는다. `ms`를 반환 집합에 넣고 다음 주문으로(운영자가 6.4절로 닫는다) |
| `len(ms) == 1` — **R4 채택** | `o2 = await fills.adopt(o.id, c.broker_order_no, c.row, c.fill_row, in_open_list=c.in_open_list, attribution=OrderAttribution.ADOPTED, in_tx=hook)`. `hook(tx, order)`: `account.clear_block(tx, symbol, UNKNOWN_ORDER, by="resolver", at=tx.now)` → 참이면 `SymbolBlockChanged(active=False)`; 그 번호가 `foreign_orders`에 있었으면 `upsert_foreign_order(status=ADOPTED, adopted_order_id=o.id)`; `OrderResolved(order_id, attribution=ADOPTED, state=order.state)`. 커밋 뒤 추적 삭제, **채택 뒤 규칙**(아래). `StaleStateError`면(다른 경로가 먼저 닫았다) 추적만 지운다. `DuplicateKeyError`면 R6으로 |
| `len(ms) ≥ 2` — **R6 모호** | `clean = 0`. 아직 표시하지 않았으면 한 트랜잭션: `orders.cas_state(tx, o.id, (UNKNOWN,), UNKNOWN, OrderPatch(needs_operator=True, attribution=OrderAttribution.AMBIGUOUS))`, `set_block(AMBIGUOUS_ADOPTION, ALL)`, `OrderUpdated`, `SymbolBlockChanged`. `ms` 전부를 반환 집합에. 외부 주문 행은 만들지 않는다 — 운영자가 하나를 채택한 뒤 남은 후보는 대사가 `suspected_duplicate`와 함께 기록한다(7.3절 6단계) |
| `len(ms) == 0`, 관찰이 유효 | `clean += 1`. **R5 부재 증명**: `clean ≥ MIN_CLEAN_OBSERVATIONS`이고 `hint is None`이고 `not o.needs_operator`이고 `observed_at > track.base_at + exec_unknown_absence_window_s`이면 한 트랜잭션: 주문을 다시 읽어 `UNKNOWN`이면 `DECLARE_ABSENT` → `NOT_SENT`(`state_reason=ABSENT_PROVEN`, `closed_at`), `clear_block(UNKNOWN_ORDER)` + `SymbolBlockChanged`, `OrderUpdated`, `OrderResolved(attribution=None, state=NOT_SENT)`, `chain.settle(tx, 주문)`(의도 `DONE(NOT_SENT)`). 추적 삭제 |
| `len(ms) == 0`, 관찰이 이 주문에 유효하지 않음 | 아무것도 하지 않는다. 증거력이 끝내 확인되지 않으면 L4가 운영자에게 넘긴다 |

   힌트가 있는데 그 번호가 관찰에 없으면 부재로 닫지 않는다(WS는 주문이 있다고 했다). 그대로 두면 해소 한계(아래 L4)가 운영자에게 넘긴다.

4. **늦은 발견**: 아직 남은 후보를 오늘의 `NOT_SENT`·`state_reason == absent_proven` 주문(`orders.day_orders(trade_date)`에서 고른다)에 `matches`로 맞춘다. 후보와 주문이 일대일로 맞으면 `fills.adopt(…, attribution=OrderAttribution.LATE_ADOPTED, in_tx=late_hook)`. `late_hook`: `set_block(LATE_ADOPTION, ENTRY, expires_at=다음 날 00:00 KST)` + `SymbolBlockChanged`(이 사유를 푸는 명령이 없으므로 당일 한정이다. 거는 법은 4.4절의 만료 규칙), 그 번호가 `foreign_orders`에 있었으면 `ADOPTED` 표시(R4와 같다), `OrderResolved(attribution=LATE_ADOPTED, state=…)`. 커밋 뒤 주문이 살아 있으면 목적을 가리지 않고 `cancel(o.id, CancelReason.DUPLICATE)`를 건다(그 의도는 이미 끝났고, 보호 청산이었다면 새 의도로 재무장했다). 체결돼 있었으면 체결 기장이 포지션을 만들고 `position.updated`가 보호 계획을 붙인다. `DuplicateKeyError`(그 종목에 다른 살아 있는 주문이 있다)면 반환 집합에 넣지 않는다 — 대사가 외부 주문으로 막고(`FOREIGN_ORDER`), 다음 관찰에서 다시 시도된다.
5. 반환.

**채택 뒤 규칙**: 채택된 주문이 살아 있으면 4.3절 9단계의 고아 방지 규칙을 그대로 적용한다(`KILLED`면 목적 불문, `HALTED`면 진입 주문만, `permits_cancel()`이 참일 때 `cancel(o2.id, KILL 또는 STALE)`). `cancel`은 주입받은 함수이고 **기다리지 않는다**(일회성 태스크 `execution.resolver-cancel:<n>`).

**해소 루프 `execution.resolver`**

L1. 깨우는 것: 버스 토픽 `order`(구독 이름 `execution.resolver`, 처리기는 `Event.set`만), 가장 이른 `next_probe_at`. `await orders.in_states((UNKNOWN,))`가 비면 추적을 비우고 **타이머 없이** 깨움만 기다린다. `broker_allowed()`가 거짓이면 조회하지 않고 쉰다(2.3절). 처음 보는 주문에는 지난 거래일의 것까지 `_Track`을 만든다(L4가 둘 다 본다). 지난 거래일의 `UNKNOWN`은 L2·L3·L5 대신 `close_past_day(오늘 − 1일)`이 맡는다: 처음 한 번, 그 뒤로 `reconcile_full_interval_s` 간격으로 부른다(트립와이어 주문만 남았으면 부르지 않는다).

L2. 새 주문의 `next_probe_at = 추적 시작 + exec_unknown_first_probe_delay_s`.

L3. 기한이 된 주문이 있으면 조회 한 번: `report = await fills.sweep(symbol=추적 중인 주문의 종목이 하나뿐이면 그 종목, 아니면 None, priority=CallPriority.HIGH)`. 성공하면 `claimed = await self.claim(report)`. 관찰에 남은 번호(`report.unknown*` − `claimed`)가 있으면 `reconciler.request(ReconcileScope.ORDERS)`(외부 주문 기록은 대사의 일). `BrokerError`면 기록만 한다(유효한 관찰이 아니다).

L4. **R6 한계**: 추적 중인 주문 가운데 `clock.now() > track.base_at + exec_unknown_max_age_s`이고 `not needs_operator`인 것 → 한 트랜잭션 `OrderPatch(needs_operator=True)` + `OrderUpdated`(카탈로그 규칙이 긴급 알림). 차단은 그대로 둔다.

L5. `next_probe_at = now + exec_unknown_probe_interval_s`. `needs_operator` 주문은 `now + reconcile_light_interval_s`(계속 보되 느리게 — 뒤늦게 조회가 살아나면 R4·R5가 그대로 동작한다. 단 R5는 `needs_operator`인 주문을 닫지 않는다).

### 6.4 운영자 해소 `resolve_unknown`

1. `order = await orders.get(order_id)` — 없으면 `NotFound`. `UNKNOWN`이 아니면 `StaleStateError(current=order)`.
2. `ResolveAction.DECLARE_ABSENT`: R5의 트랜잭션과 같되 `state_reason=OPERATOR_DECLARED_ABSENT`이고, 그 종목의 `UNKNOWN_ORDER`·`AMBIGUOUS_ADOPTION`·`TRIPWIRE` 차단을 모두 푼다(`by="operator"`). 이렇게 닫은 주문은 늦은 발견의 대상이 아니다(전이표가 `absent_proven`만 허용한다).
3. `ResolveAction.ADOPT`: `broker_order_no`가 없으면 `NotFound`. 조회(우선순위 `HIGH`, 종목 범위): `list_open_orders` → `list_fills_today` → 둘 다에 그 번호가 없으면 `list_order_history(order.trade_date)`. `broker_allowed()`가 거짓이면 부르지 않고 `BrokerUnavailable`, `BrokerError`는 그대로 올린다. 어디에도 없거나, 찾은 행의 종목·방향·수량이 주문과 다르면 `NotFound`(가격과 시각은 보지 않는다 — 운영자의 판단이 우선한다). `fills.adopt(order.id, broker_order_no, row, fill_row, in_open_list=…, attribution=ADOPTED, reason=OrderReason.OPERATOR_ADOPT, in_tx=hook)` — `hook`은 2번과 같은 세 차단 해제, `foreign_orders` 행의 `ADOPTED` 표시, `OrderResolved`. 채택 뒤 규칙(6.3절)을 적용하고 갱신된 주문을 돌려준다. 그 번호 때문에 이미 올라간 `FOREIGN_ORDER` 차이와 차단은 여기서 건드리지 않는다 — 운영자가 `reconcile.resolve_diff`로 닫는다.

**`close_past_day(trade_date) -> int`** — 지난 거래일의 `UNKNOWN`을 그날의 주문 내역으로 닫는다. 끝난 날의 내역은 더 바뀌지 않으므로 관찰 창이 필요 없고, `needs_operator`가 서 있어도 닫는다(운영자에게 넘긴 까닭이 여기서 풀린다). 부르는 곳: `OrderManager.expire_day_orders`(4.2절), 복구 V4, 해소 루프 L1. 예외를 내지 않는다.

1. `not broker_allowed()`면 0. 대상 = `UNKNOWN`이고 `trade_date ≤` 인자, 오늘보다 이르고, `state_reason`이 `tripwire`가 아닌 주문. 날짜 `d`마다:
2. `rows = await broker.list_order_history(d, deadline_at=now + kiwoom_query_total_timeout_s)`. `BrokerError`면 기록하고 그 날짜를 건너뛴다(L1이 다시 부르고, 오래가면 L4가 표시한다). `NotSupported`면 대상에 `needs_operator=True` + `OrderUpdated`(이미 서 있으면 쓰지 않는다).
3. 후보 = `is_cancel_or_modify`가 아니고 그날의 원장(`orders.day_orders(d)`)이 모르는 번호의 행. 주문마다 6.2절의 `matches`와 힌트 규칙으로 `ms`를 고른다.
   - 정확히 1개 → R4의 `adopt`(5.4절 `adopt`가 지난 날의 주문을 `FILLED`나 `CANCELED`로 닫는다).
   - 2개 이상 → R6.
   - 0개이고, 힌트가 없고, 내역이 그날의 **다른** 우리 주문번호를 하나라도 보여 준다(= 이 조회는 우리 주문을 보여 준다) → R5의 트랜잭션(`NOT_SENT`, `absent_proven`).
   - 그 밖(그날의 우리 주문이 하나도 보이지 않는다, 힌트의 번호가 내역에 없다) → 닫지 않는다. `needs_operator=True` + `OrderUpdated`.
4. 반환: 닫은 주문 수.

### 6.5 `execution/recovery.py` — 시작 시 주문 복구

```python
class OrderRecovery:                       # RecoveryOps(2.2절)
    def __init__(self, *, db: DatabasePort, orders: OrderRepo, intents: IntentRepo, account: AccountRepo,
                 events: EventPublisher, trading: TradingStatePort, chain: ChainOps, fills: FillOps,
                 cancels: CancelOps, resolver: UnknownResolver, clock: Clock,
                 settings: TraderSettings) -> None: ...
    async def recover(self) -> RecoveryReport: ...
```

`app/lifecycle.py`가 시작 10단계에서, 스트림과 루프를 띄우기 **전에** 부른다. 멱등이다(다시 불러도 같은 결과). 밖으로 나가는 예외는 `BrokerError`뿐이다(V5의 조회 실패). 그때 V1~V4는 이미 커밋돼 있고 수명주기는 9단계부터 다시 한다(12절 O-5). `broker_allowed()`가 거짓이면 수명주기가 이 단계를 건너뛴다(`ops.md` 9.2절). 원장 쓰기 실패(`LedgerUnavailableError`)는 올리지 않는다: 남은 단계를 건너뛰고 `await trading.halt(StateReason.LEDGER_FAULT)` 뒤 그때까지의 수치와 `clean=False`로 돌려준다.

| 단계 | 아키텍처 7.7.2절의 줄 | 동작 |
|---|---|---|
| V1 | `PENDING_SUBMIT` | 주문마다 한 트랜잭션: `ABORT_BEFORE_SEND` → `NOT_SENT`(`RECOVERY_NOT_SENT`, `closed_at`), `OrderUpdated`, `chain.settle`(의도 `DONE(NOT_SENT)`). 수 = `not_sent` (F35) |
| V2 | `SUBMITTING` | 주문마다 한 트랜잭션: `LOSE_TRACK` → `UNKNOWN`(`RECOVERY_UNKNOWN`), `set_block(UNKNOWN_ORDER, ALL)`, `OrderUpdated`, `OrderUnknown(delivery=AMBIGUOUS)`, `SymbolBlockChanged`. 수 = `marked_unknown` (F36) |
| V3 | `order_actions`의 `SENDING` | `await cancels.resume_actions()`. `n_cp = len(await orders.in_states((CANCEL_PENDING,)))`를 `cancels_resumed`로 기록한다 |
| V4 | 전날 주문 | 살아 있는 주문 가운데 `trade_date`가 오늘(`timeutil.trade_date_of(clock.now())`)보다 이른 것이 있으면 `expired = await cancels.expire_day_orders(오늘 − 1일) + await resolver.close_past_day(오늘 − 1일)`(5.9·6.4절). 그날의 주문 내역으로 빠진 체결을 먼저 기장한 뒤 닫는다: 프로세스가 내려가 있는 동안 체결된 주문이 여기서 들어온다. 내역을 얻지 못하면 살아 있는 채로 두고 루프가 다시 한다(시작을 막지 않는다) |
| V5 | `SUBMITTED`·`PARTIALLY_FILLED`·`CANCEL_PENDING` | `report = await fills.sweep(source=FillSource.RECOVERY)`(전 종목). 빠진 체결이 들어가고, 사라진 주문이 닫히고, 사라진 취소 대기 주문이 `CANCELED`·`CONFIRMED`가 된다 |
| V6 | `UNKNOWN`, 브로커에만 있는 주문 | `await resolver.claim(report)` — 일치하면 채택. 부재 증명은 여기서 일어나지 않는다(관찰 창을 새로 센다). `unknown_left = len(await orders.in_states((UNKNOWN,)))`. 남은 모르는 번호는 뒤따르는 전체 대사(10단계의 나머지)가 7.3절 6단계로 기록한다 |
| V7 | 남아 있는 `CANCEL_PENDING` | 스윕 뒤에도 살아 있는 취소 대기 주문마다 `cancels.cancel(order.id, 사유)`("남아 있으면 취소 재시도"). 사유는 마지막 시도 행의 `reason`이고, **`REPRICE`면 `CancelReason.STALE`**이다(재호가 사슬을 재시작 뒤에 잇지 않는다. 행이 없어도 `STALE`). 주문마다 일회성 태스크로 동시에 걸고 모두 합쳐 `exec_cancel_confirm_timeout_s`까지만 기다린다 — 끝나지 않은 취소는 계속 돌고, 시작은 그것을 기다리지 않는다 |
| V8 | (사슬 정리) | `SUBMITTING` 의도 가운데 살아 있는 주문이 없는 것: 사슬의 마지막 주문이 종결이면 한 트랜잭션에서 `chain.settle(tx, last)` — 재시작 뒤에는 재호가를 잇지 않는다 |
| V9 | (재확인과 보고) | (a) `UNKNOWN`이고 `state_reason == tripwire`인 주문이 남아 있으면 `await trading.halt(StateReason.ORDER_PATH_FAULT)` — 충돌이 결과 커밋과 `halt` 사이에 났다면 거래 상태에 사유가 빠져 있다(멱등이라 이미 있으면 무동작). (b) V5의 `report.findings`에 `SIDE_MISMATCH`·`FILL_EXCESS`가 있었으면 `FillIngestor`가 이미 `halt`를 불렀다(5.4절). `clean = not (a or b)`. `RecoveryReport(not_sent, marked_unknown, unknown_left, expired, cancels_resumed, clean)` |

V1·V2는 종목 락을 잡지 않는다(이 시점에는 제출 파이프라인이 없다). 거래 상태가 취소를 금지하면(`permits_cancel()` 거짓) V7의 `cancel`은 `NOT_SENT`를 돌려주고 주문은 `CANCEL_PENDING`으로 남는다 — 운영자가 거래 상태를 푼 뒤 수명 루프(5.7절 T3)가 이어 간다.

**`clean`의 뜻**: "이 복구가 거래 상태에 정지 사유를 더하지 않았다"이다. 해소 중인 `UNKNOWN`이 남은 것(`unknown_left > 0`)은 **깨끗한 복구다** — 그동안의 진입은 리스크 규칙 B04가 막고, 채택이나 부재 증명으로 저절로 풀린다(F01·F36의 "자동 복귀"). `clean=False`면 위 (a)·(b)나 원장 실패에서 이미 해당 사유로 `TradingStatePort.halt`가 불려 있다(`RecoveryReport`의 문서, `ops.md` 가정 A-EXE-2). 수명주기의 13단계는 이 값과 전체 대사의 `outcome`으로 재개 여부를 정한다. (a)는 보수적이다: 운영자가 `trading.reset`만 하고 트립와이어 주문을 6.4절로 닫지 않은 채 재시작하면 다시 정지된다.

## 7. W3-05 — 계좌와 대사

### 7.1 `portfolio/poller.py` — `AccountPoller` (`PortfolioPort`)

```python
class AccountFetch(NamedTuple):
    holdings: HoldingsSnapshot
    cash: CashBalance                      # 보유 **뒤에** 읽은 값
    fetch_started_at: datetime
    calls: int
    torn: bool                             # 보유의 앞뒤에서 읽은 현금이 다르다

def build_snapshot(fetch: AccountFetch) -> AccountSnapshot: ...          # 순수

class AccountPoller:                       # PortfolioPort
    def __init__(self, *, account: AccountRepo, positions: PositionRepo, orders: OrderRepo, intents: IntentRepo,
                 broker: BrokerPort, clock: Clock, settings: TraderSettings) -> None: ...
    def bind(self, *, reconciler: ReconcilerPort) -> None: ...            # Reconciler의 생성자가 부른다
    async def fetch_account(self, *, deadline_at: datetime) -> AccountFetch: ...   # Reconciler 전용
    # PortfolioPort의 일곱 메서드: ensure_fresh, snapshot, available_cash, cash_headroom, sellable_qty, positions, equity
```

- `fetch_account`: `fetch_started_at = clock.now()` → `before = await broker.get_cash(deadline_at=…)` → `holdings = await broker.get_holdings(deadline_at=…)` → `cash = await broker.get_cash(deadline_at=…)`. 하나라도 `BrokerError`면 그대로 올린다(전부-아니면-전무. F13). 현금을 두 번 읽는 까닭: 보유와 현금은 다른 순간의 값이라, 그 사이에 매수가 체결되면 평가 자산이 체결 금액만큼 꺼져 보이고(없는 손실로 정지한다) 매도가 체결되면 두 번 세어진다(부푼 값이 사상 최고점으로 남아 낙폭 정지가 풀리지 않는다). `torn` = `d2_estimated_krw`(없으면 `deposit_krw`)가 두 조회에서 다르다.
- `build_snapshot`: `broker_as_of = fetch.fetch_started_at`, 현금 필드는 `CashBalance`에서 그대로, `holdings = fetch.holdings.holdings`, `equity_krw = (cash.d2_estimated_krw if not None else cash.deposit_krw) + (holdings.total_eval_krw if not None else Σ h.qty × (h.eval_price if not None else int(h.avg_cost)))`, `complete=True`.
- `ensure_fresh(max_age_s, scope)`: `snap = await account.latest_snapshot()`. `max_age_s > 0`이고 있고 `timeutil.seconds_between(snap.broker_as_of, clock.now()) ≤ max_age_s`면 그대로. 아니면 `run = await reconciler.run(ReconcileScope.FULL if scope is ReconcileScope.ORDERS else scope, ReconcileTrigger.ENSURE_FRESH)`(`ORDERS` 범위는 계좌를 새로 읽지 않으므로 `FULL`로 올린다). `run.outcome is FAILED`면 `AccountStale`, 아니면 `await account.latest_snapshot()`을 그대로 돌려준다(나이를 다시 재지 않는다 — 포트 문서). 스냅샷 뒤의 체결은 나이에 넣지 않는다: 매수는 `spent_cash_krw`가 현금에서 빼고, 매도는 돈이 덜 보일 뿐이며, 체결마다 `FULL` 대사가 요청돼 있다(7.5절).
- `cash_headroom()`: 스냅샷이 없으면 `AccountStale`. `funds.cash_headroom(snap, await intents.reserved_totals(not_reflected_as_of=snap.broker_as_of), cash_buffer_pct=settings.risk_cash_buffer_pct)`. `available_cash()`는 같은 인자의 `funds.available_cash`(= 0에서 자른 값)다.
- `sellable_qty(symbol)`: `funds.sellable_qty(await positions.get(symbol), 그 종목의 살아 있는 주문 또는 None, now=clock.now(), max_age_s=settings.risk_max_account_age_s)`.
- `snapshot()` = `account.latest_snapshot()`, `positions()` = `positions.open_positions()`, `equity()` = `account.latest_equity()`. 캐시를 두지 않는다(읽기는 원장의 읽기 연결).

### 7.2 `portfolio/reconciler.py` — `Reconciler` (`ReconcilerPort`)

```python
class OrderSync(Protocol):                 # = FillOps.sync_orders (2.2절)
    async def sync_orders(self, open_orders: OpenOrdersSnapshot, fills: FillsSnapshot, *,
                          source: FillSource = FillSource.REST, eod: bool = False,
                          history: Sequence[BrokerOrder] = ()) -> OrderSyncReport: ...
class Claimer(Protocol):                   # = ResolveOps.claim
    async def claim(self, report: OrderSyncReport) -> frozenset[str]: ...

class Reconciler:                          # ReconcilerPort + RealtimeSinks.on_balance_event의 수신자
    def __init__(self, *, db: DatabasePort, account: AccountRepo, positions: PositionRepo, orders: OrderRepo,
                 broker: BrokerPort, poller: AccountPoller, calendar: MarketCalendarPort,
                 trading: TradingStatePort, events: EventPublisher, bus: EventBus, clock: Clock,
                 supervisor: Supervisor, settings: TraderSettings,
                 daily_loss_limit_pct: Callable[[], Decimal],
                 broker_allowed: Callable[[], bool]) -> None: ...
    def bind(self, *, order_sync: OrderSync, claimer: Claimer) -> None: ...
    def start(self) -> None: ...             # 루프 portfolio.reconcile을 띄운다(2.3절). 시작 13단계
    async def run_loop(self) -> None: ...    # 루프 본체(7.5절). 진입 시 버스 구독
    async def run(self, scope: ReconcileScope, trigger: ReconcileTrigger) -> ReconcileRun: ...
    def request(self, scope: ReconcileScope, trigger: ReconcileTrigger = ReconcileTrigger.EVENT) -> None: ...
    def on_balance_event(self, event: BalanceEvent) -> None: ...     # self.request(ReconcileScope.FULL)만 한다
```

`daily_loss_limit_pct`는 런타임 설정 `RISK_DAILY_LOSS_LIMIT_PCT`의 **현재** 값을 주는 함수다(조립 루트가 2.2절 표의 람다를 넘긴다 — 12절 O-2). 쓸 때마다 부르고 값을 복사해 두지 않는다. `run`은 `start()` 없이도 동작한다(시작 10단계의 전체 대사, 테스트). `bind` 전의 `run`은 `ContractError`. `broker_allowed()`가 거짓이면 `run`은 브로커도 원장도 건드리지 않고 메모리의 `ReconcileRun(scope, trigger, outcome=FAILED, started_at=now, finished_at=now, error="broker_not_allowed")`를 돌려준다. 조회하는 동안 거짓이 됐으면(다른 계좌로 드러났다) 읽은 것을 반영하지 않고 같은 `error`로 `FAILED`다(2.3절).

**범위**: `ORDERS` = 미체결 + 당일 체결. `POSITIONS` = 보유 + 예수금. `FULL` = 둘 다. `EOD` = `FULL` + 주문 내역(`list_order_history`). 포함 관계 `EOD ⊇ FULL ⊇ {ORDERS, POSITIONS}`.

**단일 비행**: 실행은 한 번에 하나다. 실행 본체(7.3절)는 일회성 태스크 `portfolio.reconcile-run:<n>`에서 돌고 호출자들은 `_Flight`로 결과를 기다린다 — 호출자가 취소돼도 실행은 끝까지 가고, 함께 기다리던 호출자도 영향을 받지 않는다. `run`이 불렸을 때:

- 진행 중인 실행이 셋을 **모두** 만족하면 그 결과를 함께 쓴다: (1) 범위가 요청 범위를 포함한다. (2) 아직 8단계에 들어가지 않았다. (3) 그 실행이 조회를 시작한 뒤에 범위가 겹치는 `request`가 오지 않았다. (3)이 "체결이 난 뒤에 온 호출이 체결 전에 읽은 계좌를 답으로 받는" 일을 막는다: 체결은 `fill.recorded` → `request(FULL)`(7.5절)로 진행 중인 실행에 `superseded` 표시를 남긴다.
- 아니면 **다음 세대**를 기다린다. 다음 세대는 하나뿐이다: 줄 선 호출의 범위를 합친 실행 하나가 앞의 실행이 끝난 뒤 돈다(`ORDERS` + `POSITIONS` = `FULL`, `EOD`는 전부를 덮는다). 진행 중인 실행이 없으면 바로 시작한다.
- 합류하거나 줄 선 호출의 계기가 **판정 계기**(`STARTUP`·`PRE_MARKET`·`COMMAND`·`CLOSE`)면 그 실행은 판정 실행이다(8단계). 행의 `trigger`는 실행을 시작한 첫 호출의 것이다.

그래서 돌려받은 실행은 항상 요청한 범위를 덮고, 요청하기 전에 알려진 체결이 빠진 계좌를 답으로 주지 않는다.

### 7.3 `run` — 알고리즘

아키텍처 7.3절의 1~8단계를 그대로 구현한다. 번호의 대응(아키텍처 → 이 절): 1·2 → 1·2, 3(주문 대조) → 3·4, 4(모르는 브로커 주문) → 5·6, 5(보유 대조) → 7, 6·7(현금·저장) → 8, 8(사후) → 9. 이 함수는 예외를 내지 않는다: 어느 단계의 예외든 잡아 8단계의 `FAILED` 경로로 간다(`CancelledError` 제외).

1. **시작**: 한 트랜잭션 — `await account.fail_running_reconciles(tx, tx.now)`(저장 실패·취소된 실행이 남긴 미종결 행을 `FAILED`로 닫는다. 단일 비행이라 이 시점에 진행 중인 다른 실행은 없다. 이전 프로세스의 것은 시작 5단계의 정리가 같은 메서드로 이미 닫았다) → `reconcile_id = await account.begin_reconcile(tx, ReconcileRun(scope=…, trigger=…, started_at=tx.now))`.
2. **조회**(트랜잭션 밖, 호출마다 `deadline_at = now + kiwoom_query_total_timeout_s`, 우선순위 `NORMAL`). 순서 고정: `list_open_orders()` → `list_fills_today()` → (`EOD`) `list_order_history(trade_date)` → 계좌. 범위에 없는 것은 건너뛴다(호출 수: `ORDERS` 2, `POSITIONS` 3, `FULL` 5, `EOD` 6). 하나라도 `BrokerError`면 **아무것도 반영하지 않고** 8단계 `FAILED`(`error` = 오류의 `code`). `list_order_history`의 `NotSupported`만은 빈 내역으로 보고 계속한다(경고 로그).
   - **계좌 읽기** = (조용해지기를 기다림) → `poller.fetch_account(…)` → (찢어짐 판정). 기다림: 오늘의 마지막 `EXEC` 체결(`orders.day_fills`)의 `recorded_at`이 `RACE_GUARD_S`초보다 가까우면 모자란 만큼(최대 `RACE_GUARD_S`) 쉰다 — 브로커의 잔고가 체결을 따라올 시간이다. **찢어짐**: `fetch.torn`이거나, `recorded_at > T − RACE_GUARD_S`인 `EXEC` 체결이 있다(`T = fetch.fetch_started_at`. 이 실행의 3단계가 넣은 것 — `report.healed_order_ids`의 주문이고 `source`가 `WS`가 아닌 것 — 은 뺀다: 계좌보다 먼저 읽은 목록에 있던 체결이다). 찢어졌으면 계좌 읽기만 **한 번 더** 하고 나중 것을 쓴다. 저장 직전(8단계)에 두 번째 조건을 다시 본다.
3. **주문 대조**(범위에 주문이 있을 때): `report = await order_sync.sync_orders(open_, fills_, source=(FillSource.EOD_AUDIT if eod else FillSource.REST), eod=eod, history=history)`. `eod`는 범위가 `EOD`이고 그날 세션이 끝났을 때(`calendar.session(trade_date)`의 `close ≤ now`)만 참이다(`CalendarMissing`이면 거짓 — 한 번의 부재로 닫을 근거가 없다).
4. **주문 차이 기록**: `report.healed_order_ids`와 `report.findings`를 7.4절 표대로 `reconcile_diffs`에 남긴다. 같은 `(code, symbol, order_id)`의 열린 차이가 이미 있으면 새로 만들지 않는다. `FOREIGN_ORDER`가 아니면 이 프로세스가 전에 만든 것도 다시 만들지 않는다(메모리의 집합. 운영자가 닫은 뒤에도 그날의 체결 목록에는 같은 모순이 남아 있다).
5. **모르는 브로커 주문의 귀속**: `claimed = await claimer.claim(report)`.
6. **외부 주문**: 귀속되지 않은 번호마다 한 트랜잭션. `foreign_orders` 행을 **만드는** 곳은 이 단계뿐이다(체결 수집은 만들지 않고, 해소기는 채택한 번호의 기존 행을 `ADOPTED`로 고칠 뿐이다). 그래서 `upsert_foreign_order`가 `True`(새 행)를 주면 "처음 확인된 외부 주문"이고, **차단과 차이는 그때 한 번만 만든다.** 운영자가 차이를 닫은 뒤(`reconcile.resolve_diff`) 같은 주문이 계속 보여도 다시 막지 않고, 다른 번호가 나타나면 새 차이와 차단이 생긴다.
   - 미체결 목록에 있는 것: `created = await account.upsert_foreign_order(tx, ForeignOrder(trade_date=…, broker_order_no=…, symbol=…, side=row.side, qty=row.qty, price=row.price, filled_qty=row.filled_qty, remaining_qty=row.remaining_qty, status=ForeignOrderStatus.OPEN, suspected_duplicate=dup, first_seen_at=tx.now, last_seen_at=tx.now))`. `created`일 때만 `set_block(FOREIGN_ORDER, ALL)`(새로 걸렸으면 `SymbolBlockChanged`)과 `add_diff(code=FOREIGN_ORDER, severity=BLOCKING, action=BLOCKED, broker_json=행)` + `DiffFound`. **자동으로 취소하지 않는다.**
   - 체결 행·주문 내역에만 있는 것(이미 끝난 주문): `upsert_foreign_order(status=CLOSED, …)`(체결 행만 있으면 `qty = order_qty or cum_filled_qty`, `filled_qty = cum_filled_qty`, `remaining_qty = 0`). `created`일 때만 `add_diff(FOREIGN_ORDER, WARNING, action=RECORDED)` + `DiffFound`. 차단하지 않는다(보유가 달라졌다면 7단계가 잡는다).
   - `dup`(`suspected_duplicate`): 오늘의 주문(`orders.day_orders(trade_date)`) 가운데 종목·수량이 그 행과 같고(방향은 양쪽에 다 있을 때만 비교한다) 귀속이 불확실했던 주문 — 상태가 `UNKNOWN`이거나, `attribution`이 `ADOPTED`·`AMBIGUOUS`·`LATE_ADOPTED`이거나, `state_reason`이 `absent_proven`·`operator_declared_absent` — 이 있으면 참.
   - 전 종목 조회였으면 `account.foreign_orders(trade_date, ForeignOrderStatus.OPEN)` 가운데 이번 미체결 목록에 없는 행을 `CLOSED`로 갱신한다. 차단과 차이는 그대로 둔다 — 푸는 것은 운영자다(`reconcile.resolve_diff`, F19).
7. **보유 대조**(범위에 계좌가 있을 때). `T = fetch.fetch_started_at`. 원장의 열린 포지션과 브로커 보유의 합집합 종목마다:
   1. 건너뛰기: 그 종목에 살아 있는 주문이 있거나, `closed_at > T − RACE_GUARD_S`인 오늘의 주문이 있거나(조회할 때는 살아서 매도 가능 수량을 묶고 있었을 수 있다. 그 값을 신선한 것으로 적으면 손절이 팔 수량을 0으로 본다), `position.updated_at > T − RACE_GUARD_S`(조회 직전에 체결·보정이 기록됐다 — 3.1절의 `updated_at` 불변식).
   2. `ledger_qty`(행이 없으면 0)와 `broker_qty`(보유에 없으면 0)가 **같으면**: 포지션이 열려 있을 때 `positions.upsert(tx, ledger.mark_broker_seen(position, broker_qty=…, broker_sellable_qty=holding.sellable_qty, seen_at=T))`. 그 종목에 확인 대기 중인 차이(아래)가 있으면 `resolve_diff(by="reconciler")`. `holding.sellable_qty < position.qty`인데 살아 있는 매도 주문이 없으면 구조화 로그 `sellable_below_ledger`만 남긴다(F43 — 수량 제한은 3.2절의 식이 한다).
   3. **다르면** 확인 횟수를 센다. 코드 = `UNEXPECTED_POSITION`(`ledger_qty == 0`) 또는 `POSITION_MISMATCH`. 코드가 `UNEXPECTED_POSITION`이고 `reconcile_adopt_external`이 거짓이며 그 종목에 `action=BLOCKED`인 열린 차이가 있고 그 `broker_json`의 수량이 지금과 같으면 이 종목은 건너뛴다 — 입양하지 않은 보유는 원장이 그대로라 실행마다 다시 보이는데, 운영자가 닫을 때까지 같은 차이를 다시 만들지 않는다(닫은 뒤에도 보유가 남아 있으면 새 확인 주기와 새 차이 행으로 다시 올린다. 이 상태는 보유가 밖에서 정리되거나 설정을 참으로 바꿔 입양하면 끝난다. 나머지 두 처리는 원장을 브로커에 맞추므로 다음 불일치는 새 사건이다). 그 `(code, symbol)`의 열린 차이 가운데 `severity=INFO`·`action=None`인 것(확인 대기)을 찾는다. 없으면 `add_diff(severity=INFO, confirmed=1, ledger_json={"qty": ledger_qty}, broker_json={"qty": broker_qty})`를 만들고 `self.request(ReconcileScope.FULL)`. 있고 `broker_json`이 같으면 `update_diff(confirmed=n + 1)`, 다르면 그 차이를 닫고 새로 만든다. `confirmed ≥ reconcile_mismatch_confirmations`가 되면 아래 처리를 한 트랜잭션에서 한다(`reconcile_mismatch_confirmations = 1`이면 첫 관측에서 바로).

| 차이 | 처리(한 트랜잭션) | 차이 행 |
|---|---|---|
| 원장 0, 브로커 > 0, `reconcile_adopt_external` 참 | `positions.upsert(ledger.adopt_external(이전 행, holding, trade_date=…, seen_at=T, at=tx.now))`, `add_adjustment(kind=EXTERNAL_POSITION, delta_qty=+broker_qty, delta_krw=+cost_basis_krw, reason="unexpected_position")`, `set_block(UNEXPECTED_POSITION, ENTRY)`, `PositionUpdated`, `SymbolBlockChanged` | `WARNING`, `HEALED` |
| 원장 0, 브로커 > 0, 설정 거짓 | `set_block(UNEXPECTED_POSITION, ENTRY)`, `SymbolBlockChanged`(원장은 그대로) | `BLOCKING`, `BLOCKED` |
| 수량 불일치(원장 > 0) | `new, dq, dk = ledger.align_to_broker(position, broker_qty, holding.avg_cost if holding else None, at=tx.now)` → `positions.upsert(ledger.mark_broker_seen(new, …))`, `add_adjustment(kind=POSITION_QTY, delta_qty=dq, delta_krw=dk, before_json, after_json, reason="position_mismatch")`, `set_block(POSITION_MISMATCH, ENTRY)`, `PositionUpdated`, `SymbolBlockChanged` | `BLOCKING`, `BLOCKED` |

      모두 `update_diff(severity=…, action=…)` + `DiffFound`를 같은 트랜잭션에서 한다. 한 실행에서 세 번째 줄이 2종목 이상이면 커밋 뒤 `await trading.halt(StateReason.RECONCILE_MISMATCH)`를 부르고 그 차이들의 `action`을 `HALTED`로 바꾼다(F39). 보호 계획은 `position.updated` 이벤트로 보호 청산 서비스가 붙인다(아키텍처 7.3절 8단계의 "보호 계획 동기화").
   4. 평균단가는 비교하지 않는다(브로커 평균단가의 산식은 13절의 열린 질문. `AdjustmentKind.AVG_COST`와 `CASH`는 v1에서 쓰지 않는다).
8. **현금 차이와 저장**. 먼저 찢어짐을 다시 판정한다(2단계). 찢어진 실행은 현금 차이를 보지 않는다. 직전 스냅샷 `prev`가 같은 거래일의 것이고 양쪽에 `d2_estimated_krw`가 있으면: `expected = prev.d2_estimated_krw + Σ(그 사이 기록된 매도 체결의 amount − fee − tax) − Σ(매수 체결의 amount + fee)`(`orders.day_fills`·`day_orders`에서 `recorded_at`이 `(prev.broker_as_of, T]`인 행, `ADJ` 포함). `abs(snapshot.d2_estimated_krw − expected) > reconcile_cash_tolerance_krw`면 `CASH_DIFF` 차이(7.4절). 이어서 **한 트랜잭션**:
   - 계좌가 있으면 `snapshot_id = await account.save_snapshot(tx, build_snapshot(fetch), reconcile_id=reconcile_id)`, `await account.add_equity(tx, ledger.equity_point(snapshot, 모든 포지션 행, at=tx.now, trade_date=…))`, `AccountUpdated(snapshot_id, equity_krw, orderable_krw, broker_as_of)`. **찢어졌으면** 스냅샷과 이벤트만 쓰고 `add_equity`를 하지 않으며, 9단계를 건너뛰고, 커밋 뒤 `self.request(ReconcileScope.FULL)`을 건다. 평가 자산의 점은 지우거나 고치지 않으므로 의심스러운 값은 처음부터 넣지 않는다.
   - **일일 손실의 기준**(아키텍처 7.3절 8단계): `prev_eq = await account.latest_equity(tx)`가 오늘보다 이른 거래일의 점이고, `prev_eq.trade_date ≥ calendar.prev_open_day(trade_date)`이고, 오늘의 `session.open ≤ tx.now`면, 이번 점보다 **먼저** `prev_eq`를 오늘의 첫 점으로 한 번 더 적는다(`at=session.open`, `trade_date=오늘`, `realized_today_krw=0`, 나머지는 그대로). 개장 뒤에 늦게 시작한 날에도 전날 종가부터의 손실을 센다. 캘린더 값은 트랜잭션 전에 읽어 두고, `CalendarMissing`이거나 오늘 세션이 없으면 하지 않는다.
   - `await account.finish_reconcile(tx, reconcile_id, outcome, finished_at=tx.now, calls=…, diffs=…, error=…)`, `ReconcileFinished(reconcile_id, scope, trigger, outcome, diffs)`.
   - `outcome`의 우선순위: `FAILED` > `BLOCKING`(이 실행이 `BLOCKING` 차이를 만들었거나 갱신했다) > `HEALED`(`action=HEALED`인 차이가 있다) > `CLEAN`(차이가 없거나 `RECORDED`뿐이다).
   - **확인 대기 중인 보유 차이**(7단계 3번의 `INFO`·`action=None`)가 남은 실행. **판정 실행**(7.2절: `STARTUP`·`PRE_MARKET`·`COMMAND`·`CLOSE`가 하나라도 붙었다)은 이 상태로 끝내지 않는다: 저장하기 전에 `RACE_GUARD_S`초 쉬고 2~7단계를 되풀이해(최대 `reconcile_mismatch_confirmations`번 더) 차이가 확인되거나(`BLOCKING`·`HEALED`) 사라지게 한 뒤 결과를 정한다. 그래도 대기 중이면(수량이 볼 때마다 다르다) `BLOCKING`이다. 재시작·재개·자동 해제가 이 결과를 근거로 거래를 풀기 때문이다. 그 밖의 계기(`SCHEDULE`·`EVENT`·`ENSURE_FRESH`)는 대기 중인 차이를 `outcome`에 넣지 않고, 7단계가 건 `request(FULL)`이 곧 판정한다.
   - `FAILED`면 스냅샷·평가 자산을 쓰지 않는다. 이 트랜잭션 자체가 실패하면(`LedgerUnavailableError`) 메모리의 `ReconcileRun(outcome=FAILED)`를 돌려준다(행은 다음 실행의 1단계가 닫는다).
9. **사후**(평가 자산의 점을 넣은 실행만, 커밋 뒤):
   - 일일 손실: `first = await account.first_equity(trade_date)`. `loss = first.equity_krw − snapshot.equity_krw`, `limit = money.krw_from_pct(first.equity_krw, daily_loss_limit_pct())`. `limit > 0`이고 `loss ≥ limit`이고 `StateReason.DAILY_LOSS not in trading.current().reasons`이면: 한 트랜잭션에서 `LimitBreached(reason=StateReason.DAILY_LOSS, observed=money.pct_of(loss, first.equity_krw), limit=daily_loss_limit_pct())`, 커밋 뒤 `await trading.halt(StateReason.DAILY_LOSS)`.
   - 낙폭: `peak = await account.peak_equity_krw()`. `dd = money.pct_of(peak − snapshot.equity_krw, peak)`. `peak`가 있고 `dd ≥ risk_max_drawdown_pct`이고 `StateReason.DRAWDOWN`이 현재 사유에 없으면 같은 방식으로 `LimitBreached(DRAWDOWN, observed=dd, limit=risk_max_drawdown_pct)` + `trading.halt(StateReason.DRAWDOWN)`(F41). 연속 손실(B07)은 리스크의 일이다.

**차단에 대한 규칙**: 대사는 차단을 걸기만 한다. `clear_block`을 부르지 않고, `OPERATOR` 사유의 차단은 읽지도 고치지도 않는다. 차단은 새 차이 행을 만들거나 확인 대기 차이를 처리하는 그 트랜잭션에서만 걸고, 닫힌 차이를 근거로 다시 걸지 않는다. 푸는 것은 운영자 명령이다(대사가 건 차단은 `reconcile.resolve_diff`, `OPERATOR` 차단은 `symbol.unblock` — `ops.md`).

이벤트의 `summary_ko`: `AccountUpdated` `"계좌 갱신: 평가 {equity_krw:,}원, 주문 가능 {orderable_krw:,}원"`, `ReconcileFinished` `"대사 {scope} {outcome} (차이 {diffs}건)"`, `DiffFound` `"대사 차이 {code}{ ·symbol} — {action}"`, `LimitBreached` `"한도 초과 {reason}: {observed}% (한도 {limit}%)"`.

### 7.4 차이 분류 표

차이 행의 공통 필드: `reconcile_id`, `symbol`, `order_id`(주문 차이일 때), `created_at=tx.now`. "즉시 닫음"은 만든 트랜잭션에서 `resolve_diff(by="reconciler")`까지 한다는 뜻이다(열린 차이 목록에는 사람이 볼 것만 남긴다).

| `DiffCode` | 찾는 곳 | `severity` / `action` | 같이 하는 일 | 닫히는 길 |
|---|---|---|---|---|
| `FILL_GAP` | 4단계 `healed_order_ids`(닫힌 주문의 늦은 체결 포함, 5.4절) | `INFO` / `HEALED` | 없음(체결은 3단계가 이미 넣었다) | 즉시 닫음 |
| `FILL_EXCESS` | 4단계 `findings` | `BLOCKING` / `HALTED` | 차단 `FILL_EXCESS`(`ALL`)과 `halt(EXECUTION_FAULT)`는 `FillIngestor`가 이미 했다(5.4절) | 운영자 `reconcile.resolve_diff` + `trading.reset` |
| `SIDE_MISMATCH` | 4단계 `findings` | `BLOCKING` / `HALTED` | 차단 `SIDE_MISMATCH`(`ALL`)과 `halt(ORDER_PATH_FAULT)`는 `FillIngestor`가 이미 했다 | 같음 |
| `ORDER_MISMATCH` | 4단계 `findings` | `WARNING` / `RECORDED` | `self.request(ReconcileScope.FULL)`(보유 대조가 포지션을 맞춘다) | 운영자 |
| `FOREIGN_ORDER` | 6단계 | 살아 있음: `BLOCKING` / `BLOCKED`. 이미 끝남: `WARNING` / `RECORDED` | 살아 있으면 차단 `FOREIGN_ORDER`(`ALL`). 번호당 한 번(7.3절 6단계) | 운영자 |
| `FOREIGN_ORDER`(닫힌 **우리** 주문이 살아 있음, F64) | 4단계 `findings`(`order_id`가 있다) | `BLOCKING` / `BLOCKED` | 차단 `FOREIGN_ORDER`(`ALL`)는 `FillIngestor`가 이미 했다(5.4절). `foreign_orders` 행은 만들지 않는다 | 운영자가 HTS에서 그 주문을 정리한 뒤 `reconcile.resolve_diff`. 정리하지 않고 닫으면 다음 대사가 다시 막는다 |
| `UNEXPECTED_POSITION` | 7단계 | 입양: `WARNING` / `HEALED`. 입양 안 함: `BLOCKING` / `BLOCKED` | 차단 `UNEXPECTED_POSITION`(`ENTRY`), 입양이면 `EXTERNAL` 포지션 + 보정 행 | 운영자 |
| `POSITION_MISMATCH` | 7단계 | `BLOCKING` / `BLOCKED`(2종목 이상이면 `HALTED`) | 브로커에 맞춘 보정 행, 차단 `POSITION_MISMATCH`(`ENTRY`), 필요하면 `halt(RECONCILE_MISMATCH)` | 운영자 |
| `CASH_DIFF` | 8단계 | `INFO` / `RECORDED` | 없음(브로커 값이 이긴다) | 즉시 닫음 |

확인 대기 중인 보유 차이(`INFO`, `action=None`)는 위 표의 `UNEXPECTED_POSITION`·`POSITION_MISMATCH`가 되기 전 단계이며, 다음 관측에서 수량이 같아지면 닫힌다. 차단성 차이의 개수(`open_diffs(DiffSeverity.BLOCKING)`)는 리스크 규칙 B04의 입력이다.

### 7.5 요청·디바운스·주기 루프 `portfolio.reconcile`

- **`request(scope, trigger)`**(동기, 즉시 반환): `due[scope] = min(기존 값, clock.now() + reconcile_event_debounce_s)`, 진행 중인 실행이 이미 조회를 시작했고 범위가 겹치면 `superseded` 표시(7.2절), 깨움 이벤트 set. 실행은 **조회를 시작할 때** 자기 범위가 덮는 `due`를 지운다 — 그 뒤에 온 요청은 남아 다음 실행을 부른다. 실행할 때 합친다 — `FULL`이 걸려 있거나 `ORDERS`와 `POSITIONS`가 둘 다 걸려 있으면 `FULL` 한 번, 아니면 걸린 범위 한 번. `EOD`는 요청으로 돌지 않는다(`close` 작업이 `run(EOD, CLOSE)`를 직접 부른다).
- **버스 구독**(루프 본체 `run_loop()`가 진입할 때 걸고 나갈 때 닫는다. 이름 `portfolio.reconcile`, 토픽 `fill`·`order`·`broker`·`market`, 처리기는 `EventRecord.type`만 본다): `fill.recorded` → `request(FULL)`; `order.unknown`·`order.resolved` → `request(ORDERS)`; `broker.stream_state` → `request(FULL)`(재연결 뒤 대사. 폭주는 디바운스와 단일 비행이 묶는다); 그 밖의 `order.*`·`market.*` → 깨우기만(주기 타이머를 다시 계산).
- **캘린더가 없는 해**(F23): 루프 안의 모든 `calendar.phase(now)`는 `CalendarMissing`을 잡아 **장외로 본다**. 주기적인 전체 대사만 쉬고, 요청받은 대사와 가벼운 주기는 그대로 돈다(살아 있는 주문과 보유는 캘린더와 상관없이 지켜본다). 경고 로그는 프로세스당 하루 한 번.
- **`broker_allowed()`가 거짓**이면 `due`를 두고 쉰다(2.3절).
- **주기**: 살아 있는 주문이 있고 마지막 `ORDERS` 이상 실행이 끝난 지 `reconcile_light_interval_s`가 지났으면 `run(ORDERS, SCHEDULE)`. `calendar.phase(now)`가 `OPENING_AUCTION`·`CONTINUOUS`·`CLOSING_AUCTION`이고 마지막 `FULL` 이상 실행이 끝난 지 `reconcile_full_interval_s`가 지났으면 `run(FULL, SCHEDULE)`.
- **잠**: 다음 깨움 = min(가장 이른 `due`, 살아 있는 주문이 있으면 다음 가벼운 주기, 장중이면 다음 전체 주기). 셋 다 없으면 타이머 없이 깨움만 기다린다.
- 루프 안의 `run` 예외는 없다(7.3절). 루프 자체의 예외는 Supervisor가 재시작한다.

## 8. 실패 처리

"F"는 아키텍처 16절의 실패 모드 표의 행이다. 아래 표는 그 행들이 **이 영역의 어느 코드에서** 감지되고 처리되는지, 그리고 그 표에 없는 이 영역 고유의 실패를 적는다.

| 실패 | 감지하는 곳 | 대응 | F |
|---|---|---|---|
| 주문 POST가 전송 뒤 애매(시간 초과, 끊김, 5xx, 해석 불가, 필수 키 없음, 킷 예외) | 4.4절 10번 줄(`classify_order_failure` = `UNKNOWN`, 뜻밖의 예외 포함) | 재전송 없음. `UNKNOWN` + 차단 + `order.unknown` → 6.3절 | F01, F12, F61 |
| 주문이 닿지 않음 | 4.4절 3·5·6번 줄 | limiter 기한이나 `may_send`의 거절이면 바로 `NOT_SENT`. 그 밖에는 같은 기한 안에서 1회 재전송 | F02 |
| 주문 유량 거부 | 4.4절 9번 줄 | `UNKNOWN(rate_limited_refusal)` → 부재 증명 | F03 |
| 주문 업무 거부 | 4.4절 4번 줄 | `REJECTED`, 의도 `DONE(BROKER_REJECTED)`, 종목 사유면 당일 진입 차단 | F04 |
| 응답이 다른 동작을 명시 | 4.4절 2번 줄, 5.6절 C5 | `UNKNOWN(tripwire)`, 차단 `TRIPWIRE`, `halt(ORDER_PATH_FAULT)`. 자동 해소하지 않는다 | F05 |
| 반대 방향 체결 | 5.2절 4단계, 5.4절 2.1단계 | 기장하지 않음, 차단 `SIDE_MISMATCH`, `halt(ORDER_PATH_FAULT)`, 차이 행 | F05 |
| 주문 수량을 넘는 체결 | 5.4절 2.1단계 | 기장하지 않음, 차단 `FILL_EXCESS`, `halt(EXECUTION_FAULT)`, 차이 행 | F06 |
| 재인증 코드 | 4.4절 7·8번 줄 | `ensure_session()` 뒤 1회 재전송. 재발급이 안 되면 `NOT_SENT` | F07 |
| 보유 조회 일부 실패 | 7.3절 2단계 | 전부 폐기, `FAILED`, 이전 스냅샷 유지 | F13 |
| WS 재연결 | 7.5절(`broker.stream_state`) | 전체 대사 요청 | F15 |
| 체결 프레임 유실 | 5.4절 `sync_orders` 2.2·4단계, 5.7절 T5 | REST가 누적 식별자로 채움, `FILL_GAP` | F17 |
| 프레임 중복·역순 | `_book` 1단계, `insert_fill`의 유일 키 | 무시 | F18 |
| 모르는 주문번호 | 5.3절, 7.3절 5·6단계 | 버퍼(힌트) → 귀속 → 아니면 대사가 `foreign_orders` + 차단 + 차이(번호당 한 번). 자동 취소 없음 | F19 |
| 캘린더에 그 해가 없음 | 4.3절 4단계, 5.9절 1단계, 7.5절 | 관문은 `phase`로 막고, 만료는 그날 하지 않고, 대사 루프는 장외로 보고 계속 돈다. 어느 것도 `CalendarMissing`으로 죽지 않는다 | F23 |
| VI 보류 중 제출 | 4.3절 4단계 `vi_hold`, 4.5절 4단계. 유량 차례를 기다리는 동안 시작됐으면 4.3절 8단계의 `may_send` | `BLOCKED`(진입, 정책 `defer`의 청산). 시장가 단계는 건너뛰고 사슬을 닫는다. 기다리던 주문은 `NOT_SENT(market_before_send)` | F21 |
| 선기록 1·2 사이 충돌 | 6.5절 V1 | `NOT_SENT`, 의도 `DONE(NOT_SENT)` | F35 |
| POST 중 충돌, 종료 T6에 POST 진행 중 | 6.5절 V2, 4.6절 | `UNKNOWN` → 해소 | F36 |
| 부분 체결 뒤 정체 | 5.7절 T2 | 잔량 취소(`TTL`), 청산이면 재호가 | F37 |
| 취소 실패·체결과 경합 | 5.6절 C6~C8 | 체결됐으면 `MOOT`. 살아 있으면 조회 뒤 재시도(보낸 시도 3회, 강한 사유는 요청마다 새로 센다), 소진 시 `needs_operator` | F38 |
| 포지션 불일치 | 7.3절 7단계 | 확인 뒤 브로커에 맞춤, 진입 차단, 2종목이면 `halt(RECONCILE_MISMATCH)` | F39 |
| 예상 밖 보유 | 7.3절 7단계 | `EXTERNAL` 입양, 진입 차단 | F40 |
| 일일 손실·낙폭 | 7.3절 9단계(기준은 8단계) | `risk.limit_breached` + `halt`. 찢어진 조회로는 평가하지 않는다 | F41 |
| 보호 청산 미체결 | 4.5절, 5.7절 T2·T4 | 재호가 `max_reprices`회 → 조건이 맞으면 시장가 → 의도 종료(재무장은 보호 청산 서비스) | F42 |
| 매도 가능 수량 < 원장 수량 | 3.2절, 7.3절 7.2단계 | 식이 작은 값을 준다. 로그 `sellable_below_ledger` | F43 |
| 날짜가 바뀐 살아 있는 주문·`UNKNOWN` | 5.7절 T1, 5.9절, 6.4절 `close_past_day`, 6.5절 V4 | 그날의 주문 내역으로 체결을 채운 뒤 `EXPIRED`·`CANCELED`. 내역을 못 얻으면 닫지 않고 다시 한다. `UNKNOWN`은 내역이 증명하면 닫고 아니면 `needs_operator` | F44 |
| 원장 쓰기 실패 | 2.4절 표 | 선기록 실패 → 보내지 않는다. 결과 기록 실패 → `halt(LEDGER_FAULT)` + 재시도(4.4절) | F49 |
| 닫힌 주문이 살아 있거나 뒤늦게 체결됨 | 5.2절 4단계, 5.4절 `sync_orders` 4단계 | 체결 증가분은 기장. 살아 있으면 차단 `FOREIGN_ORDER` + 차이, 자동 취소 없음 | F64 |

이 영역 고유:

| 실패 | 감지 | 대응 |
|---|---|---|
| `submit` 호출자의 취소·시간 초과 | `clock.wait_for`의 `TimeoutError`, `CancelledError` | 파이프라인은 일회성 태스크에서 계속. 반환은 `PENDING`(취소면 예외 전파) |
| 유량 차례를 기다리는 동안 kill·halt·종료, 주문 창의 끝, VI·거래정지의 시작 | 4.3절 8단계의 `may_send` | 보내지 않는다. `NOT_SENT(kill_before_send`, `shutdown_before_send` 또는 `market_before_send)` |
| 바이트가 나간 뒤 응답 전에 kill·halt | 4.3절 9단계 | 접수되면 곧바로 취소(kill이면 모든 주문 `KILL`, halt면 진입 주문 `STALE`) |
| 취소를 보낼 수 없음(열린 차단기, 끊김, 유량 기한) | 5.6절 C5·C7 | 세지 않고 늘어나는 간격으로 계속 보낸다. 60초 동안 하나도 못 보내면 `needs_operator`(알림) |
| 재호가 취소가 도는 동안 운영자·선점·kill의 취소 | 5.6절 C0, 4.5절 `stop_chain` | 사슬을 멈춘다. 다음 주문을 내지 않고 의도를 닫는다 |
| 미체결 목록이 늦거나 한 번 빠짐 | 5.4절 2.4 | 5초 이상 떨어진 두 번의 연속 부재에서만 닫는다 |
| 조회가 우리 주문을 보여 준 적이 없음 | 5.4절 "목록의 증거력" | 부재로 아무것도 닫거나 확정하지 않는다. `needs_operator` + `halt(RECONCILE_MISMATCH)` |
| 보유와 현금 사이에 체결 | 7.1·7.3절의 찢어짐 판정 | 계좌를 한 번 더 읽고, 그래도면 평가 자산을 적지 않고 다시 요청한다 |
| 체결 전에 시작한 대사에 합류 | 7.2절 `superseded` | 다음 세대를 기다린다 |
| 안전 모드·다른 계좌(`broker_allowed()` 거짓) | 2.3절 표 | 브로커 호출도 원장 반영도 하지 않는다 |
| 종료 동결 뒤에 도착한 접수 응답 | 4.4절 "CAS가 0행" | 번호를 `hint_order_no`로만 남긴다. 재시작 복구가 채택한다 |
| 접수 응답의 주문번호가 이미 다른 주문의 것 | 결과 트랜잭션의 `DuplicateKeyError(CONSTRAINT_ORDER_BROKER_NO)` | 트립와이어와 같은 처리 |
| 체결 수신함 넘침 | `put_nowait`의 `QueueFull` | 프레임을 버리고 `request(ORDERS)` — REST가 채운다 |
| 수수료 일정 없음(`estimate_fill_costs`가 `None`) | `_book` 진입 전 | 0으로 기장하고 `fee_tax_source=MISSING`. 브로커 값이 오면 `ADJ` |
| 가격 정보 없는 REST 체결 | 5.4절 REST 금액 규칙 | 기장하지 않고 `ORDER_MISMATCH`. 보유 대조가 포지션을 맞춘다 |
| 원장 보유보다 많이 팔림 | `apply_fill`의 `shortfall_qty` | 기장은 하고(수량 0에서 멈춤) `request(FULL)` |
| 취소 선기록 실패 | C3의 `LedgerUnavailableError` | 보내지 않고 `NOT_SENT` |
| 취소 결과 기록 실패 | C5의 `LedgerUnavailableError` | 시도 행이 `SENDING`으로 남는다 → T3(또는 재시작의 `resume_actions`)이 `UNKNOWN`으로 돌려 검증 |
| 취소 접수 뒤 확인이 안 됨 | 5.7절 T3 | 폴링 주기로 재검증, `exec_cancel_all_deadline_s` 뒤 `needs_operator`와 함께 다시 보낸다(보낸 시도로 센다) |
| 해소 조회가 계속 실패, 힌트만 있고 주문이 안 보임 | 6.3절 L4 | `exec_unknown_max_age_s` 뒤 `needs_operator`. 느린 주기로 계속 본다 |
| 일치 후보 2개 이상 | 6.3절 3단계 | `attribution=AMBIGUOUS`, 차단 `AMBIGUOUS_ADOPTION`, 운영자 |
| 부재로 닫은 주문이 뒤늦게 나타남 | 6.3절 4단계 | 늦은 채택, 살아 있으면 취소, 진입 차단 `LATE_ADOPTION` |
| 복구 중 브로커 불통 | 6.5절 V5 | `BrokerError`를 올린다(원장 단계는 이미 커밋). 수명주기가 다시 부른다 |
| 복구 중 원장 쓰기 실패 | 6.5절(`LedgerUnavailableError`) | `halt(LEDGER_FAULT)`, `clean=False`로 반환. 닫지 못한 행은 다음 시작의 복구가 다시 본다 |
| 트립와이어 커밋 뒤 `halt` 전에 충돌 | 6.5절 V9 | 복구가 `halt(ORDER_PATH_FAULT)`를 다시 부른다 |
| 프레임의 건별 수량이 누적 증가분과 다름 | 5.2절 4단계 | 기장하지 않고 대사 요청, `broker.wire_drift`(`DRIFT_MIN_INTERVAL_S`에 한 번) |
| 대사 저장 트랜잭션 실패 | 7.3절 8단계 | 메모리의 `FAILED` 실행을 돌려준다. 다음 실행이 다시 한다 |
| 루프 본체의 예외 | Supervisor | 백오프 뒤 재시작. 네 루프 모두 상태를 원장에서 다시 읽으므로 잃는 것은 메모리의 관찰 횟수뿐이다(수신함·버퍼·걸린 요청은 객체에 남는다) |

## 9. 테스트 계획

공통: 모든 테스트는 `tests/unit/<파이썬 패키지>/`에 있고, 디렉터리별 conftest는 없다. 도구는 `testing.md`의 것을 그 이름대로 쓴다(12절 T-1~T-8). 시간은 `@virtual`(조리법 V) 또는 `@virtual(auto=False)`(조리법 M)이 키워드로 넣어 주는 `clock`이다(픽스처가 아니다). 원장은 픽스처 `ledger_path`·`open_db` 위의 **실제 저장소 구현**(W2-12·W2-13·W2-14)과 실제 `EventPublisher`(W1-02)이고, 상태 확인도 저장소 포트의 조회 메서드로 한다(테이블·컬럼 이름을 쓰지 않는다). 쓰기 인자(`durable`·`critical`)의 확인과 쓰기 실패 주입은 `SpyDatabase`, 브로커는 `FakeBroker`(`fail_next`, `hook`, `gate`, `delay`, `on`), 전용 가짜가 없는 포트(`RiskPort`, `TradingStatePort`, `MarketDataPort`, `MarketCalendarPort`, `CostPort`, `ReconcilerPort`, `IntentSink`)는 `PortSpy`, 버스는 `DirectBus`, 이벤트 확인은 `await read_events(event_repo)`가 주는 `EventLog`, 태스크는 실제 `runtime.tasks.Supervisor(clock, SeqRng())`, 모델은 `testkit.builders`의 `an_order` 등으로 만든다(빌더가 없는 `OpenOrdersSnapshot`·`FillsSnapshot`은 생성자를 직접 부른다). 같은 웨이브의 상대인 2.2절의 내부 프로토콜은 테스트 파일 안의 작은 가짜 클래스로 대신한다. 모의 충돌은 `testkit.crash.SimulatedCrash`를 `FakeBroker.hook`이나 `SpyDatabase.fail_write`로 던진다. 전송 중(`test_killed_during_post_cancels_after_ack`, `test_halted_during_post_cancels_entry_only`, `test_late_ack_after_freeze_records_hint`)은 `delay`로, 차례를 기다리는 동안의 kill·정지·종료(`gate_closed`)는 `gate`로 만든다. `broker_allowed`는 `lambda: True`, 목록의 증거력(5.4절)은 `make_settings()`의 기본값 `KIWOOM_ENV=sim`에서 언제나 확인된 것이다. 확인되지 않은 경우의 테스트만 `KIWOOM_ENV=mock`(가짜 키 쌍)과 `orders_visible`·`mark_orders_visible` 가짜를 쓴다.

### 9.1 W2-17

| 파일 | 테스트 | 단언 |
|---|---|---|
| `tests/unit/portfolio/test_ledger.py` | `test_golden_buy_buy_sell_close` | 3.1절 골든 벡터 네 줄의 모든 필드, 끝의 `realized_pnl_today_krw == -3894`, `closed` |
| | `test_reopen_mints_next_position_id` | 닫힌 뒤 매수 → `ids.next_position_id` 값, `opened`, 브로커 관측 필드 보존 |
| | `test_realized_rolls_over_on_new_trade_date` | 다음 거래일 첫 체결에서 당일 실현손익이 0부터 |
| | `test_sell_beyond_ledger_reports_shortfall` | 10주 보유에 12주 매도 → 수량 0, `shortfall_qty == 2`, 금액은 덮인 몫만 |
| | `test_piecewise_sells_leave_no_remainder` | 여러 번 나눠 다 팔면 `cost_basis_krw == 0 and buy_fee_pool_krw == 0`(분할 비율을 바꾼 여러 벡터) |
| | `test_apply_adjustment_three_branches` | 매도 보정, 열린 매수 보정, 닫힌 매수 보정 |
| | `test_adopt_external`, `test_align_to_broker_both_directions` | 원가·델타, 실현손익 불변 |
| | `test_mark_broker_seen_keeps_updated_at`, `test_equity_point_fields` | 3.1절의 식 |
| | `test_types_are_int_and_decimal` | 결과에 `float` 없음 |
| `tests/unit/portfolio/test_funds.py` | `test_available_cash_formula` | 표(주문 가능, 예약, 지출, 완충) → 기대값, 음수 없음 |
| | `test_cash_headroom_negative_and_spent` | 예약이 주문 가능 금액을 넘으면 음수 그대로, `spent_cash_krw`를 뺀다, `available_cash == max(0, cash_headroom)` |
| | `test_sellable_qty_table` | 신선·낡음 × 살아 있는 매도 주문의 반영 여부 × 보유 없음(8줄) |
| | `test_broker_view_not_fresh_after_fill` | `broker_seen_at < updated_at`이면 거짓 |
| `tests/unit/stops/test_levels.py` | `test_rounding_directions` | 100원 호가 스텁에서 평균 70333.3333, 손절 3% → 68,200, 익절 7% → 75,300 |
| | `test_breakeven_and_trailing_thresholds` | 무장·활성 문턱 바로 아래·위 |
| | `test_ratchet_never_lowers`, `test_tightened_rejects_looser_or_small` | 결과 `≥ current`, 최소 변화폭 |
| | `test_default_levels`, `test_time_stop_date_skips_closed_days` | `D_HOLIDAY`·`D_SAT`를 건너뛰는 가짜 `add_open_days` |

필요한 testkit: `testkit.dates`(`D0`, `D_HOLIDAY`, `D_SAT`, `kst`), `testkit.builders`의 `a_position`, `a_holding`, `an_account_snapshot`, `an_order`. 전부 조리법 P(순수)다.

### 9.2 W3-09

| 파일 | 테스트 | 단언 |
|---|---|---|
| `tests/unit/execution/test_intents.py` | `test_propose_states_by_verdict` | 4.1절 표의 네 줄(상태, 예약, 판정 행, 이벤트). 승인 필요 줄은 `approvals` 행과 `approval.requested`가 같은 트랜잭션 |
| | `test_propose_idempotent`, `test_propose_sells_first_results_in_input_order` | 두 번째 호출 `created=False`, 추가 행·이벤트 없음 / 처리 순서와 반환 순서 |
| | `test_propose_halt_reason_calls_halt`, `test_propose_ledger_unavailable_propagates` | |
| | `test_propose_refreshes_prices_before_gate` | 8초 된 캐시 호가 + 새 진입 초안: 매도 초안을 다 처리한 뒤 `ensure_quote`·`ensure_book`이 종목마다 한 번(나이 2.5초, `HIGH`, 같은 `deadline_at`) → `APPROVED`. 매도만 있는 묶음과 이미 있는 의도에는 부르지 않는다 |
| | `test_propose_refresh_failure_still_judged` | `MarketDataStale`을 삼키고 판정까지 간다(`book_stale`로 거절) |
| | `test_cancel_open_unclaimed_only`, `test_expire_due_events_and_approvals` | `SUBMITTING` 불변, 예약 0, `approval.decided(canceled)` |
| `tests/unit/execution/test_submit.py` | `test_two_write_aheads_before_post` | `FakeBroker.hook("place_order", …)`가 원장에서 `SUBMITTING`·`sent_at`을 본다. `SpyDatabase.writes`에서 두 선기록이 `durable=True` |
| | `test_not_approved_is_already_handled`, `test_expired_intent_expires` | |
| | `test_gate_blocks`(표의 줄마다 하나) | 4.3절 4단계의 각 줄: 의도 `APPROVED` 유지, 주문 행 없음, 브로커 호출 없음. `CalendarMissing`은 `phase`, `broker_allowed()`가 거짓이면 `broker_not_allowed` |
| | `test_submit_refreshes_account_quote_and_book` | 5.1단계: 진입은 계좌·시세·호가, 청산은 시세만. 실패는 모두 삼키고 `presubmit`이 판정한다 |
| | `test_presubmit_reject` | 의도 `RISK_REJECTED`, 판정 행 단계 `PRESUBMIT`, 예약 0 |
| | `test_live_order_constraint_rolls_back_claim` | `BLOCKED`, 의도 `APPROVED` |
| | `test_concurrent_submit_single_post`, `test_symbol_lock_serializes` | POST 1회 / 두 번째 의도는 첫 주문이 끝난 뒤 진행 |
| | `test_wait_timeout_returns_pending`, `test_wait_zero_returns_pending`, `test_caller_cancel_does_not_cancel_post` | 파이프라인이 끝까지 가 `SUBMITTED` |
| | `test_request_built_fresh_per_send` | 재전송의 `OrderRequest`가 새 객체 |
| `tests/unit/execution/test_submit_outcomes.py` | `test_outcome_row_1` … `test_outcome_row_10` | 4.4절 표의 줄마다: 주문 상태·사유·패치, 차단, 이벤트, 반환값, `broker_log` 행 |
| | `test_no_resend_after_ambiguous`, `test_not_sent_resend_once_same_deadline`, `test_reauth_resend_once` | POST 횟수와 `deadline_at` 동일성 |
| | `test_late_ack_after_freeze_records_hint`, `test_duplicate_broker_no_is_tripwire` | |
| | `test_outcome_record_failure_halts_and_retries` | 결과 트랜잭션 2회 실패 주입 → `halt(LEDGER_FAULT)`, 세 번째에 기록 |
| | `test_killed_while_waiting_for_slot_sends_nothing`, `test_stopping_while_waiting_for_slot` | `gate`에 잡힌 동안 kill(정지는 진입만)·`stop_accepting` → POST 0건, `NOT_SENT(kill_before_send` / `shutdown_before_send)`, 예약 0 |
| | `test_market_closes_while_waiting_for_slot` | `gate`에 잡힌 동안 VI 보류가 시작되거나, `halted`가 되거나, 시각이 `session.last_order_at`에 닿음 → POST 0건, `NOT_SENT(market_before_send)`, 예약 0. `last_order_at` 직전(여유 `m` 안)에 차례가 오면 나간다. `EXEC_VI_EXIT_POLICY=limit`이면 VI 보류 중의 청산은 나간다 |
| | `test_killed_during_post_cancels_after_ack`, `test_halted_during_post_cancels_entry_only` | 9단계 규칙(`KILL` / `STALE`, 청산 주문은 남는다) |
| `tests/unit/execution/test_chain.py` | `test_settle_result_table` | 마지막 주문 상태 × 체결 합 → `IntentResult`, 예약 0 |
| | `test_next_type_table`, `test_deadline_of_table` | 4.5절의 두 함수 |
| | `test_continue_chain_places_next_seq` | `seq + 1`, `replaces_order_id`, `reprice_count + 1`, 수량 = 잔량 |
| | `test_continue_chain_market_skipped_under_vi`, `test_continue_chain_gate_blocked_finishes`, `test_stopped_chain_settles` | 의도 `DONE`, 새 주문 없음(멈춘 사슬은 2·5·7단계 어디서 멈춰도 같다) |
| `tests/unit/execution/test_shutdown_freeze.py` | `test_stop_accepting_blocks`, `test_drain_stops_accepting_and_waits`, `test_shutdown_cancel_all_blocks_new_entries` | 4.6절 표의 T1·T3·T4 |
| | `test_freeze_marks_unknown_and_not_sent`, `test_freeze_tx_in_caller_transaction` | `PENDING_SUBMIT` → `NOT_SENT` + 의도 종결, `SUBMITTING` → `UNKNOWN` + 차단 + `order.unknown`, 반환값 = `UNKNOWN` 수, `SpyDatabase.writes`에 `durable`·`critical` / 호출자 트랜잭션이 되돌려지면 흔적 없음 |
| | `test_crash_between_write_aheads`, `test_crash_during_post` | 충돌 주입 뒤 원장에 `PENDING_SUBMIT` / `SUBMITTING`이 남는다(F35·F36의 전제) |

필요한 testkit: `@virtual`의 `clock`, 픽스처 `ledger_path`·`open_db`·`ids`·`make_settings`, `SpyDatabase`, 빌더(`an_intent_draft`, `an_intent`, `a_verdict`, `a_risk_view`, `a_symbol_status`, `a_session`, `an_order_ack`), `FakeBroker`(`fail_next`·`hook`·`gate`·`delay`), `PortSpy`로 만든 `PortfolioPort`·`RiskPort`·`TradingStatePort`·`MarketDataPort`·`MarketCalendarPort`, `read_events`·`EventLog`, `SimulatedCrash`.

### 9.3 W3-10

| 파일 | 테스트 | 단언 |
|---|---|---|
| `tests/unit/execution/test_fills_ws.py` | `test_frames_book_by_cumulative_qty` | 누적 3·7·10 → `EXEC` 세 행, 주문 `FILLED`, 포지션 10주, `settle` 호출 |
| | `test_duplicate_and_out_of_order_ignored`, `test_exec_qty_hint_never_summed` | 행 수 불변 / 힌트 불일치면 기장 없이 대사 요청 + `broker.wire_drift` 한 번(간격 안의 두 번째는 내지 않는다) |
| | `test_side_mismatch_blocks_and_halts`, `test_symbol_mismatch_not_booked`, `test_missing_price_defers_to_rest`, `test_cancel_frame_does_not_close_order` | 5.2절 표 |
| | `test_closed_order_late_fill_booked` | `CANCELED` 주문의 늦은 체결 프레임(건별 수량이 증가분과 같다) → 상태 그대로, `filled_qty` 증가·`canceled_qty` 감소, 포지션 생성. 건별 수량이 없거나 다르면 대사 요청만 |
| | `test_preack_buffer_applied_on_ack`, `test_hint_for_single_number`, `test_buffer_expiry_requests_reconcile` | 5.3절 |
| | `test_unknown_number_only_requests_reconcile` | `foreign_orders` 행도 차단도 만들지 않는다. 대사 요청 1회 |
| | `test_inbox_overflow_requests_reconcile`, `test_costs_missing_marks_source` | |
| `tests/unit/execution/test_fills_sync.py` | `test_gap_filled_once` | REST가 채운 뒤 같은 WS 프레임이 와도 행이 늘지 않는다. `healed_order_ids` |
| | `test_requires_open_before_fills` | 순서가 뒤집힌 스냅샷 → `ContractError` |
| | `test_absence_needs_two_observations`, `test_acked_cancel_closes_on_first_absence`, `test_absent_order_table` | 첫 부재에는 그대로(`absent`에 들고 재확인 예약), 5초 이상 떨어진 둘째 부재에서 `BROKER_SIDE`. 사이에 다시 보이면 처음부터 / 5.4절 2.4단계 표의 다섯 줄 |
| | `test_unproven_visibility_never_closes` | `KIWOOM_ENV=mock`, `orders_visible`이 `None`, 빈 목록 세 번: 주문 `SUBMITTED` 유지, `proves_absence` 거짓, `needs_operator`, `halt(RECONCILE_MISMATCH)` |
| | `test_visibility_marked_from_open_list` | `None`이면 미체결 목록에서 한 번 본 것으로 `mark_orders_visible(True)`(체결 목록만으로는 아니다). `False`면 두 목록에서 한 번씩 봐야 한다. 그 뒤로는 `orders_visible`을 다시 부르지 않는다 |
| | `test_fill_excess_and_identity_mismatch` | 기장 없음, 차단·`halt`, 이상 보고 |
| | `test_adj_single_row`, `test_adj_waits_for_fees_unless_eod`, `test_adj_zero_delta_marks_broker` | 부호 있는 보정분, 주문 합계 = 브로커 값, 두 번째 대조는 쓰지 않음 |
| | `test_closed_order_extra_fill_booked`, `test_reappeared_closed_order_blocks`, `test_unknown_rows_returned_only` | 닫힌 주문의 누적 증가분을 기장(`healed_order_ids`) / 닫힌 주문이 두 조회에 연속으로 보이면 차단 `FOREIGN_ORDER`와 이상 보고, `cancel_order` 0회. 닫힌 지 5초 안이면 보지 않는다 |
| | `test_sweep_never_returns_older_fetch`, `test_sweep_survives_caller_cancel` | 실행 중 스윕에 합류하지 않고 다음 세대를 받는다 / 호출자 하나가 취소돼도 다른 대기자가 결과를 받는다 |
| | `test_adopt_transition_table`, `test_adopt_fills_only_partial_is_live` | 계기 선택, `LATE_ADOPTED`의 전제, `StaleStateError` / 미체결 조회와 체결 조회 사이에 접수돼 3/10 체결된 주문 → `PARTIALLY_FILLED`, 다음 대조가 닫거나 이어 간다 |
| `tests/unit/execution/test_cancels.py` | `test_cancel_happy_path` | 브로커 호출 시점에 주문 `CANCEL_PENDING`·시도 `SENDING`(내구성 커밋) → `ACKED` → 스윕 → `CANCELED`·`CONFIRMED` |
| | `test_cancel_precheck_table` | 종결 `MOOT`(행 없음), 금지·`broker_allowed()` 거짓 `NOT_SENT`(행 없음), `UNKNOWN` 주문 `NOT_SENT`, 없는 주문 `NotFound` |
| | `test_fill_race_is_moot`, `test_rejected_retries_up_to_three_then_operator` | 거부 세 번 → `needs_operator`, 주문은 되돌아간다. 이후 `TTL` 취소는 나가지 않는다 |
| | `test_unsent_attempts_do_not_count`, `test_breaker_open_then_kill_cancels` | `TTL` 취소 중 차단기 30초 열림: `NOT_SENT` 행이 셋을 넘어도 계속 보낸다(5·10·20초 간격) / 그 사이에 온 `KILL`이 쉬는 것을 깨우고, 차단기가 닫히면 취소 POST가 나가 주문이 닫힌다 |
| | `test_strong_reason_after_exhaustion` | 보낸 시도 셋을 다 쓴 주문에 `KILL`·`OPERATOR`·`PREEMPT`·`EOD` → 새 시도(번호 4)가 나간다 |
| | `test_joining_reason_stops_chain`(`OPERATOR`, `PREEMPT`) | 재호가 취소에 합류 → 취소는 한 번, 뒤이은 주문 없음, 의도 `DONE` |
| | `test_acked_cancel_not_resent`, `test_cancel_wait_is_bounded` | 접수 뒤 확인을 기다리는 동안의 두 번째 호출은 POST를 만들지 않는다 / `exec_cancel_all_deadline_s`에 마지막 시도의 상태로 돌아온다 |
| | `test_ambiguous_checks_open_orders_before_resend` | 두 번째 POST 전에 조회 쌍이 있다 |
| | `test_new_request_after_unknown_checks_first` | `UNKNOWN`을 반환하고 끝난 취소 뒤의 `KILL`: POST 전에 조회 쌍이 하나 있고, 주문이 목록에 살아 있으면 앞의 행이 `REJECTED`로 닫힌 뒤 곧바로 새 시도가 나간다. `absent`에 있거나 스윕이 모두 실패하면 POST 0건에 `UNKNOWN`. `SENDING`으로 남은 행도 같다 |
| | `test_cancel_qty_is_none`, `test_waits_for_symbol_lock`, `test_single_flight`, `test_tripwire_on_cancel` | |
| `tests/unit/execution/test_lifetimes.py` | `test_entry_ttl`, `test_reprice_then_continue_chain`, `test_overdue_at_first_sight_is_stale` | 사유와 `continue_chain` 호출 시점(확인 뒤) |
| | `test_poll_fallback`, `test_unconfirmed_cancel_needs_operator`, `test_idle_has_no_timers` | |
| `tests/unit/execution/test_cancel_all_expire.py` | `test_cancel_all_filter_and_counts`, `test_cancel_all_returns_at_deadline` | `requested`/`confirmed`/`pending`/`order_ids` |
| | `test_expire_guard_before_close`, `test_expire_without_calendar`, `test_resume_actions`, `test_drain` | 5.9절 |
| | `test_expire_broker_error_keeps_orders` | 오늘의 대조가 실패하면 주문은 살아 있고 다음 `run(EOD, CLOSE)`이나 다음 날의 내역이 닫는다 |
| | `test_expire_past_day_uses_history` | 어제 주문이 내역에 전량 체결로 있으면 체결을 기장하고 `FILLED`, 일부면 기장 뒤 `EXPIRED`, 없으면 체결 없이 `EXPIRED` + 경고 알림, `BrokerError`면 그대로 |

필요한 testkit: 9.2와 같은 것 + 빌더(`an_order`, `an_order_event`, `a_broker_order`, `a_broker_fill`, `an_order_action`, `a_cancel_ack`), `DirectBus`, `PortSpy`로 만든 `CostPort`·`ReconcilerPort`. `OpenOrdersSnapshot`·`FillsSnapshot`은 생성자로 만든다. `ChainOps`는 테스트 파일의 가짜.

### 9.4 W3-11

| 파일 | 테스트 | 단언 |
|---|---|---|
| `tests/unit/execution/test_resolver_match.py` | `test_matches_table` | 6.2절 표의 항목마다 하나씩 어긋나게 한 줄, 시각 창의 양 끝(포함), 체결 행만 있는 후보, 시장가 |
| `tests/unit/execution/test_resolver_claim.py` | `test_single_candidate_adopted`, `test_hint_breaks_tie` | 상태가 브로커대로, 차단 해제, `order.resolved` |
| | `test_two_candidates_need_operator` | `AMBIGUOUS`, 차단 `AMBIGUOUS_ADOPTION`, 후보 둘 다 반환 집합에, `foreign_orders` 행 없음 |
| | `test_absence_needs_two_observations_and_window` | 1회·창 이전에는 닫지 않음. 조건이 차면 `NOT_SENT(absent_proven)`, `settle` |
| | `test_absence_needs_both_clocks` | 서버 시계가 25초 빠르거나 느려도, 우리 시계로 창(20초)이 지나기 전에는 부재로 닫지 않는다. 느린 쪽은 서버 시각이 창을 넘을 때까지 더 기다린다 |
| | `test_unproven_visibility_not_clean` | `proves_absence`가 거짓인 보고는 `clean`을 올리지 않고, `exec_unknown_max_age_s` 뒤 `needs_operator` |
| | `test_scope_must_cover_symbol`, `test_hint_without_candidate_blocks_absence` | |
| | `test_restart_orders_restart_window`, `test_tripwire_never_auto`, `test_inflight_candidates_held` | |
| | `test_foreign_seen_before_send_excluded`, `test_late_discovery_live_is_cancelled`, `test_late_discovery_filled_blocks_entry` | |
| | `test_max_age_needs_operator`, `test_loop_probe_schedule`, `test_loop_idle_has_no_timers`, `test_post_adoption_cancel_when_killed` | |
| `tests/unit/execution/test_resolver_past_day.py` | `test_past_day_unknown_closed_by_history`, `test_past_day_without_evidence_needs_operator` | 6.4절 `close_past_day`: 일치 하나 → 채택(`FILLED`·`CANCELED`), 없고 내역이 다른 우리 번호를 보여 준다 → `NOT_SENT(absent_proven)` / 내역이 비었거나 `NotSupported` → 닫지 않고 `needs_operator`, `BrokerError` → 그대로 |
| `tests/unit/execution/test_resolver_operator.py` | `test_declare_absent`, `test_adopt_requires_matching_row`, `test_adopt_from_history`, `test_not_unknown_is_stale`, `test_broker_error_propagates` | 6.4절 |
| `tests/unit/execution/test_recovery.py` | `test_v1_pending_submit`, `test_v2_submitting`, `test_v3_sending_action`, `test_v4_previous_day_fill_booked` | 6.5절 표의 줄마다. V4: 내려가 있는 동안 체결된 어제 주문의 체결·손익이 기장된 뒤 닫힌다 |
| | `test_v5_sweep_heals`, `test_v7_recancel`, `test_v7_reprice_becomes_stale`, `test_v8_orphan_chain`, `test_idempotent`, `test_broker_error_after_ledger_steps` | 재호가 취소 중 재시작 → `STALE`로 취소하고 같은 사슬의 다음 주문은 없다 |
| | `test_clean_with_unknown_left`, `test_tripwire_unknown_rehalts`, `test_ledger_failure_halts_and_returns_unclean` | V9와 `clean`의 뜻: 해소 중인 `UNKNOWN`만 남으면 `clean=True`·`halt` 0회 / `halt(ORDER_PATH_FAULT)`·`clean=False` / `halt(LEDGER_FAULT)`·`clean=False`·예외 없음 |

`FillOps`·`ChainOps`·`CancelOps`는 테스트 파일의 가짜(원장에 실제로 쓰는 얇은 구현이면 충분하다). 그 밖의 도구는 9.3과 같다.

### 9.5 W3-05

| 파일 | 테스트 | 단언 |
|---|---|---|
| `tests/unit/portfolio/test_poller.py` | `test_fetch_all_or_nothing`, `test_fetch_reads_cash_twice`, `test_build_snapshot_equity` | 한쪽 실패 → 예외 / 현금·보유·현금 순서, 다르면 `torn` / 평가 자산 식 |
| | `test_ensure_fresh_paths`, `test_ensure_fresh_zero_always_runs`, `test_ensure_fresh_raises_account_stale` | 신선하면 대사 호출 없음 / 같은 시각의 스냅샷이 있어도 한 번 돈다 / 대사가 `FAILED`일 때만 |
| | `test_available_cash_unreflected_only`, `test_cash_headroom_not_floored`, `test_available_cash_without_snapshot`, `test_sellable_qty_wiring` | 음수 여유 현금은 `cash_headroom()`에 그대로, `available_cash()`는 0 |
| `tests/unit/portfolio/test_reconciler.py` | `test_failed_fetch_changes_nothing` | 스냅샷·포지션·차이 불변, `FAILED`, `reconcile.finished` |
| | `test_fetch_order_fixed`, `test_orders_scope_saves_no_snapshot` | 호출 순서 |
| | `test_equal_marks_broker_seen`, `test_skip_live_order_or_recent_fill`, `test_closed_order_after_fetch_skips_symbol` | `updated_at` 불변 / 조회와 대조 사이에 취소된 매도 주문의 종목은 `broker_sellable_qty`를 고치지 않는다 |
| | `test_torn_fetch_no_equity_no_halt`(매수 체결, 매도 체결) | 보유와 현금 사이에 체결: 한 번 더 읽어 맞으면 그 값으로 점 하나. 두 번 다 찢어지면 스냅샷만, `equity`의 점과 최고값 불변, `halt` 0회, `FULL` 요청 1회 |
| | `test_waits_for_quiet_before_account_read` | 1초 전의 체결 → 4초 쉰 뒤 계좌를 읽는다. 체결이 없으면 바로 |
| | `test_mismatch_needs_confirmations`, `test_mismatch_aligns_and_blocks`, `test_two_symbols_halt` | 보정 행, 차단 범위 `ENTRY` |
| | `test_pending_mismatch_by_trigger` | 판정 계기 넷: 같은 실행에서 5초 뒤 다시 봐 확인되면 `BLOCKING`, 사라지면 `CLEAN`. `SCHEDULE`·`EVENT`·`ENSURE_FRESH`: `CLEAN` + `FULL` 요청 |
| | `test_unadopted_position_not_reraised_while_open`, `test_never_clears_blocks` | 입양하지 않은 보유의 열린 차이가 있으면 새 행 없음, 닫은 뒤에는 새 차이 / `clear_block` 0회, `OPERATOR` 차단 불변 |
| | `test_unexpected_position_adopted`, `test_unexpected_position_blocked_when_off` | |
| | `test_foreign_open_blocks_never_cancels`, `test_foreign_closed_recorded`, `test_claimed_not_foreign` | `cancel_order` 호출 0회 |
| | `test_foreign_raised_once_per_number`, `test_suspected_duplicate_flag` | 차이를 닫고 차단을 푼 뒤 같은 번호가 계속 보여도 차단·차이가 다시 생기지 않고 `outcome`은 `CLEAN`. 새 번호는 새 차이 / 6단계의 `dup` 규칙 |
| | `test_findings_become_diffs_once`, `test_cash_diff_info`, `test_outcome_precedence` | 7.4절 |
| | `test_daily_loss_halts_once`, `test_daily_loss_limit_read_at_use`, `test_daily_loss_baseline_from_previous_day`, `test_drawdown_halts`, `test_run_never_raises` | 한도는 `daily_loss_limit_pct()`를 평가마다 부른다 / 11시에 처음 뜬 날의 첫 점은 전 거래일의 마지막 값이다(개장 전에 떴거나 그 값이 없으면 이번 값) |
| | `test_single_flight_and_coverage`, `test_request_during_read_runs_again`, `test_run_survives_caller_cancel`, `test_begin_closes_orphan_runs` | 7.2절 단일 비행 / 보유를 읽는 동안의 체결 → 뒤에 온 `run`은 둘째 실행의 결과를 받는다 / 7.3절 1단계 |
| | `test_run_when_broker_not_allowed` | 브로커 호출 0회, 원장 행 0개, `FAILED`·`broker_not_allowed`. 조회 중에 거짓이 되면 반영 없이 `FAILED` |
| `tests/unit/portfolio/test_reconciler_loop.py` | `test_debounce_and_scope_merge`, `test_light_interval_needs_live_orders`, `test_full_interval_in_session_only` | 7.5절 |
| | `test_bus_events_request`, `test_balance_event_requests_full`, `test_idle_has_no_timers`, `test_requests_before_loop_are_kept` | |
| | `test_loop_without_calendar` | `phase`가 `CalendarMissing`: 루프가 살아 있고, 주기적 `FULL`은 없고, 요청한 대사와 가벼운 주기는 돈다 |

`OrderSync`·`Claimer`는 테스트 파일의 가짜(대본대로 `OrderSyncReport`를 돌려준다). 필요한 testkit: 9.2의 픽스처와 `SpyDatabase`·`FakeBroker`·`PortSpy`·`DirectBus`·`EventLog`, 빌더(`a_position`, `a_holding`, `a_holdings_snapshot`, `a_cash_balance`, `an_account_snapshot`, `a_broker_order`, `a_broker_fill`, `a_balance_event`, `a_foreign_order`, `an_order`).

## 10. 패키지 표

| 패키지 | 파일(부록 A와 같다) | 중요 | 크기(프로덕션 줄) | 같은 웨이브에서 필요한 것(정확한 이름) | 브로커·LLM·Telegram 없이 도는 수용 검사 |
|---|---|---|---|---|---|
| W2-17 | `portfolio/ledger.py`, `portfolio/funds.py`, `stops/levels.py` | 예(금액·포지션·보호 가격) | 약 600(330 + 90 + 180) | 없음 | `pytest tests/unit/portfolio/test_ledger.py tests/unit/portfolio/test_funds.py tests/unit/stops/test_levels.py`; 세 파일이 `core` 밖을 import하지 않음(`ledger.py`·`funds.py`·`levels.py` 모두); 골든 벡터 통과; `available_cash == max(0, cash_headroom)`이고 예약과 지출(`spent_cash_krw`)을 모두 뺀다 |
| W3-05 | `portfolio/poller.py`, `portfolio/reconciler.py` | 예(포지션·현금·손실 한도) | 약 800(170 + 630) | 2.2절 `FillOps.sync_orders`(W3-10), `ResolveOps.claim`(W3-11) — `bind`로 주입. 포트: `TradingStatePort`(W3-07), `BrokerPort`(W3-01) | `pytest tests/unit/portfolio/test_poller.py tests/unit/portfolio/test_reconciler.py tests/unit/portfolio/test_reconciler_loop.py`; `portfolio/*`가 `execution`·`broker`를 import하지 않음; 보유와 현금 사이에 체결이 낀 조회가 평가 자산의 점도 정지도 만들지 않음; 체결 전에 조회를 시작한 실행이 그 뒤에 온 `run`의 답이 되지 않음; 캘린더가 없어도 루프가 살아 있음 |
| W3-09 | `execution/intents.py`, `execution/order_manager.py` | 예(주문·예약) | 약 900(260 + 640). 넘으면 부록 A대로 `intents.py`에서 가른다 | 2.2절 `FillOps.on_acked`(W3-10), `CancelOps` 전부(W3-10), `ResolveOps.resolve_unknown`·`close_past_day`(W3-11), `RecoveryOps.recover`(W3-11) — `bind`로. 포트: `PortfolioPort.ensure_fresh`(W3-05), `RiskPort`(W3-06), `TradingStatePort`(W3-07), `MarketDataPort`(W3-04), `BrokerPort`(W3-01) | `pytest tests/unit/execution/test_intents.py tests/unit/execution/test_submit.py tests/unit/execution/test_submit_outcomes.py tests/unit/execution/test_chain.py tests/unit/execution/test_shutdown_freeze.py`; 4.4절 표 10줄 전부 통과; POST 전에 내구성 커밋 2회; 캐시의 호가가 8초 된 진입 초안이 REST 호가 한 번 뒤 `APPROVED`; 유량 차례를 기다리는 동안의 kill·종료·VI 시작·주문 창의 끝에서 주문 POST 0건 |
| W3-10 | `execution/cancels.py`, `execution/fills.py` | 예(체결·포지션·취소) | 약 1,000(`fills.py` 540 + `cancels.py` 460). 넘으면 부록 A대로 파일 경계에서 가른다(`fills.py` 먼저, 이어서 `cancels.py`) | 2.2절 `ChainOps` 전부(W3-09). 포트: `ReconcilerPort.request`(W3-05), `TradingStatePort`(W3-07), `BrokerPort`(W3-01). 함수로: `BrokerParts.visibility`의 `get`·`put`(W3-01, `broker.md` 8.7절) | `pytest tests/unit/execution/test_fills_ws.py tests/unit/execution/test_fills_sync.py tests/unit/execution/test_cancels.py tests/unit/execution/test_lifetimes.py tests/unit/execution/test_cancel_all_expire.py`; 건별 체결량을 더하는 코드 없음(검토 항목); `CancelRequest.qty`는 항상 `None`; 접수되지 않은 취소의 주문을 한 번의 부재로 닫지 않고, 증거력 없는 목록으로는 아무 주문도 닫지 않음; 차단기가 30초 열렸던 주문에 kill의 취소 POST가 나가 닫힘; 대조나 그날의 내역을 보지 않고 만료로 닫지 않음(내역 조회가 없는 환경은 알림과 함께) |
| W3-11 | `execution/resolver.py`, `execution/recovery.py` | 예(주문 귀속·부재 증명) | 약 600(410 + 190) | 2.2절 `ChainOps.settle`(W3-09), `FillOps.sweep`·`adopt`·`hint_for`(W3-10), `CancelOps.resume_actions`·`expire_day_orders`·`cancel`(W3-10). 포트: `ReconcilerPort.request`(W3-05), `TradingStatePort`(W3-07), `BrokerPort`(W3-01) | `pytest tests/unit/execution/test_resolver_match.py tests/unit/execution/test_resolver_claim.py tests/unit/execution/test_resolver_operator.py tests/unit/execution/test_resolver_past_day.py tests/unit/execution/test_recovery.py`; `UNKNOWN` 주문에 대한 `place_order` 호출 0회; 서버 시계가 25초 어긋나도 우리 시계로 20초가 지나기 전에는 부재로 닫지 않음; 내려가 있는 동안의 체결이 다음 시작에 기장됨 |

모든 패키지 공통 수용: 부록 A 규칙 6의 검사(`ruff`·`mypy`·`pytest`·가드. `testing.md` 3.5절). `execution`을 나눠 가지는 W3-09·W3-10·W3-11은 `scripts/check.sh --own <자기 src·테스트 파일들>`이고 `scripts/check.sh execution`은 웨이브 3 끝의 합동 관문이다. 영역을 혼자 맡는 W2-17은 `scripts/check.sh portfolio stops`, W3-05는 `scripts/check.sh portfolio`다. 그 밖에 새 설정 없음, 와이어 리터럴 없음, `asyncio.create_task`·`time.*`·`datetime.now` 직접 사용 없음.

## 11. 남은 한계

열린 계약 변경 요청은 없다. 이 문서가 냈던 둘(선기록 2와 limiter 대기의 순서, `core.errors.BrokerActionMismatch`)은 계약 1.1.0에 반영됐고, 본문은 그 결과대로 적혀 있다. 아래는 v1에서 알고 남긴 것이다. 우회 코드를 만들지 않는다.

| # | 한계 | 영향과 지금의 대응 |
|---|---|---|
| L1 | 이미 적힌 취소 시도 행의 `reason`은 나중에 합류한 더 강한 사유로 바뀌지 않는다(`OrderActionPatch`에 그 필드가 없다) | 기록에는 그 취소가 `REPRICE`로 남는다. 동작은 맞다: 사슬은 메모리 표지로 멈추고, 다시 시작한 프로세스는 재호가를 잇지 않는다(4.5절 `stop_chain`, 5.7절 T4) |
| L2 | 정지(`STALE`)와 종료(`SHUTDOWN`)의 취소는 자동 사유다(아키텍처 5.10절). 보낸 시도 셋을 다 쓴 주문에는 이 둘도 나가지 않는다. 청산 주문이면 그 가격에 남는다 | 셋째 실패에서 `needs_operator`로 알린다. 운영자 취소, kill, 선점, 마감 취소는 새로 센 시도로 나간다(5.6절) |
| L3 | 조회가 우리 주문을 보여 준다는 것이 한 번도 확인되지 않은 계좌에서는 부재를 판정하지 못한다 | 목록에 없는 주문은 닫히지 않고 `needs_operator`가 되며 진입이 멈춘다. 첫 거래 전에 장중 `doctor --orders`(P7)를 돌려 둔다(5.4절) |
| L4 | 주문 내역 조회가 없는 환경(킷)에서는 지난 거래일의 주문을 체결 여부를 보지 못한 채 닫는다 | 알림을 낸다. 체결이 있었다면 보유 대조가 수량을 맞추지만 그 체결의 손익은 원장에 없다(5.9절) |
| L5 | 닫힌 주문에 뒤늦게 적은 체결은 의도의 `result`를 고치지 않는다 | 의도는 `UNFILLED`인데 주문에는 체결이 있을 수 있다. 수량과 손익은 주문·체결·포지션 행이 맞다(5.1절 `_book`) |
| L6 | 지난 거래일의 체결을 뒤늦게 적어도 그날의 요약(`daily_summaries`)을 다시 만들지 않는다 | 그날의 요약에는 그 체결이 빠져 있다. 위와 같이 체결 행이 맞다(5.9절 `close_from_history`) |
| L7 | 체결이 5초보다 촘촘하게 이어지는 동안에는 계좌 조회가 계속 찢어져 평가 자산의 점이 늦어진다 | 일일 손실과 낙폭의 판정이 그만큼 늦다. 보호 청산은 시세로 움직이므로 늦지 않는다(7.3절) |
| L8 | `RACE_GUARD_S`(5초)는 브로커의 목록과 잔고가 5초 안에 접수와 체결을 따라온다고 본다(13절) | 더 느리면 살아 있는 주문을 닫을 수 있다. 닫힌 주문도 그날은 계속 대조하므로, 다시 보이면 종목을 막고 알린다(5.4절 `sync_orders` 4단계) |
| L9 | `LATE_ADOPTION` 차단을 푸는 명령이 없다 | 다음 날 00:00에 만료된다. 그날 그 종목에는 진입하지 않는다(6.3절) |
| L10 | 이미 올린 모순(방향, 초과 체결)의 표지는 메모리에만 있다 | 다시 시작하면 그날의 같은 모순이 한 번 더 정지시킨다. 운영자가 다시 `trading.reset`으로 푼다(5.4절) |

## 12. 다른 영역에 대한 가정

괄호 안은 그 가정을 받는 문서의 자리다(이 문서를 쓰는 시점의 절 번호).

**저장소(`storage.md`, W1-01·W1-02·W2-12·W2-13·W2-14)**

- S-1. 2.8절 표의 술어를 저장소 문장이 만족한다(`storage.md` 7.6~7.7절). 특히 `OrderRepo.insert_fill`이 세 유일 키 모두에서 `False`를 돌려주고, `OrderRepo.cas_state`가 `to_state ∈ from_states`를 허용한다.
- S-2. `IntentRepo.expire_due(tx, now)`는 상태·`state_reason='valid_until_passed'`·예약 0을 한 문장으로 바꾸고 바뀐 뒤의 행을 돌려준다.
- S-3. `IntentRepo.reserved_totals(not_reflected_as_of=…)`는 예약과 지출(`spent_cash_krw`)을 한 문장으로 읽고, 2.8절의 술어(= `storage.md` 7.6절, 그 문서의 가정 E-2)대로 센다.
- S-4. `DatabasePort.write`는 호출자가 취소돼도 커밋이나 롤백 가운데 하나로 끝난다(반쯤 열린 트랜잭션이 없다). `durable=True`면 반환 전에 디스크 동기화가 끝나 있고, `critical=True`는 재시도 8회다. `durable=True`는 포트 문서가 든 곳 말고 종료 동결(4.6절, 아키텍처 T6)에서도 쓴다.
- S-5. `EventPublisher.append`는 카탈로그의 Telegram 규칙에 따라 같은 트랜잭션에서 outbox 행을 만든다(`NewEvent.notify`는 `EMITTER` 규칙의 입력). 커밋 뒤 버스 발행은 커밋 순서를 지킨다.
- S-6. `AccountRepo.upsert_foreign_order`는 **새 행을 넣었을 때만** `True`를 주고, 갱신 규칙은 2.8절과 같다(`first_seen_at` 보존, `ADOPTED`는 되돌리지 않음, `suspected_duplicate`는 OR, `adopted_order_id`는 준 값만).
- S-7. `PositionRepo.all()`은 닫힌 포지션을 포함한 모든 행을 돌려준다(`equity_point`의 당일 실현손익 합).
- S-8. `AccountRepo.fail_running_reconciles(tx, at)`는 `outcome`이 없는 실행 행 전부를 닫고 멱등이다. 만료됐지만 풀지 않은 차단은 `set_block`의 자리를 차지한다(`storage.md` 가정 E-3 — 이 영역은 4.4절의 규칙으로 먼저 치운다). 전이의 합법성과 초과 체결은 이 영역이 문장 전에 검사한다(같은 문서의 E-1).
- S-9. `order_actions.attempt`에는 상한이 없다(`storage.md` 3.2절의 `CHECK (attempt >= 1)`). 상한이 있는 원장에서는 네 번째 취소의 선기록이 `CHECK` 위반으로 실패하고 취소가 나가지 않는다. `storage/migrations/0001_initial.sql`은 W3-10이 시작되기 전에 이렇게 고쳐져 있고(`storage.md` 4.3절의 예외), `test_schema.py::test_cancel_attempts_have_no_ceiling`이 지킨다. W3-10은 그 테스트가 통과하는지부터 확인한다.

**알림·승인(`notify_reporting.md`, `agent.md`의 승인 서비스 W3-13)**

- N-1. `approval.requested`의 버튼 알림은 이벤트를 쓰는 쪽이 같은 트랜잭션에서 만든다(`approvals` 행에서 `nonce`·`approval_no`를 읽고 `dedupe_key = ids.approval_notification_key(approval_id)`). `IntentService`는 `NotifierPort`를 부르지 않는다. `approval.decided(status=CANCELED)`를 보면 원 메시지를 고친다.
- N-2. 승인 스위퍼(W3-13)는 주기마다 승인 만료 패스(승인 `expired` + 의도 `EXPIRED`, 사유 `approval_expired` — 승인 서비스가 `IntentRepo.cas_state`로 직접 한다)를 먼저 하고 그다음 `IntentSink.expire_due()`를 부른다. 승인·거부 CAS도 승인 서비스의 일이고, `approve`는 의도의 `valid_until`을 `expires_at + approval_submit_grace_s`로 올린다(아키텍처 8.1절). `expire_due`가 아직 `PENDING`인 승인을 만나면 `canceled`로 닫는다(4.1절).

**브로커(`broker.md`, W3-01)**

- B-1. `place_order`·`cancel_order`는 limiter 대기를 안에 두고, 차례가 오기 전에 기한이 지나면 `BrokerNotSent(cause_kind="limiter_timeout")`을 낸다. `place_order(may_send=…)`는 차례와 토큰을 다 기다린 뒤 전송 바로 전에 `may_send()`를 한 번 묻고, 거짓이면 보내지 않고 `BrokerNotSent(cause_kind=errors.NOT_SENT_GATE_CLOSED)`를 낸다. 반환·예외에는 호출 기록(`OrderAck.call`, `CancelAck.call`, `BrokerError.call_log`)이 붙어 있다.
- B-2. 응답이 다른 동작을 명시하면 `BrokerActionMismatch`를 낸다. 판정할 낱말이 없는 문구로는 내지 않는다.
- B-3. `list_fills_today`의 `BrokerFill`은 **주문번호별 누적**이다(건별 행을 어댑터가 합친다). 같은 번호가 여러 행이면 누적이 가장 큰 행이 최신이다. `fee_krw`·`tax_krw`·`filled_amount_krw`·`avg_price`는 `None`일 수 있고, `exec_no`·`last_exec_at`은 `None`으로 온다(`broker.md` 가정 A-E3).
- B-4. `list_open_orders`는 그 시점에 잔량이 남은 주문 전부(모든 페이지)이고, 취소·정정 주문 자체의 행은 `is_cancel_or_modify=True`다. 두 조회의 `fetch_started_at`은 호출을 시작한 `Clock.now()`이고, `server_time`은 마지막 응답의 서버 시각이거나 `None`이다.
- B-5. `BrokerAuthExpired` 뒤의 `ensure_session()`은 발급 간격이 허용하면 재발급하고, 아니면 `BrokerError`(`BrokerUnavailable` 등)를 낸다.
- B-6. `list_order_history(trade_date)`를 지원하지 않으면 `NotSupported`를 낸다.
- B-7. `OrderEvent`는 도착 순서대로 `on_order_event`에 온다. 우리 주문에 대한 취소·정정 접수 프레임은 `orig_order_no`에 원 주문번호를 싣는다(없으면 5.3절의 버퍼·대사 요청 경로로 가고 대사가 정리한다). 체결은 `kind is FILL`인 프레임의 `cum_filled_qty` 증가로만 기록하고, `exec_qty_hint`는 `WS_FILL_QTY_SOURCE`가 누적 전용이면 `None`으로 온다.
- B-8. 조회 가시성의 자리는 `BrokerParts.visibility` 하나다(`broker.md` 8.7절): `await get()`은 `True`·`False`·`None`, `await put(visible)`이 같은 칸에 적는다. 조회 스위치가 바뀌면 `get()`이 `None`으로 돌아간다. `doctor`의 P7은 잰 값을, 이 영역은 `True`만 적는다(5.4절).

**리스크·보호 청산(`risk.md`, W2-18·W3-06·W3-12)**

- R-1. `RiskPort.presubmit`은 통과 시 최신 시세로 다시 계산한 `price_policy`(같은 `style`, 새 `limit_price`)와 `qty ≤ intent.qty`를 준다. 낡은 시세의 처리(목적별)는 그 규칙이 한다. 현금 재검사(P7)는 `view.cash_headroom_krw`에 그 의도의 예약을 되돌려 더해 본다(0에서 자른 `available_cash`가 아니다). `evaluate`의 `est_cost_krw`는 매수 수수료를 포함한 예상 금액이고, B12·B40은 4.1절이 방금 확보한 캐시의 시세와 호가를 본다.
- R-2. `PricePolicy`의 `ttl_s`·`reprice_after_s`·`max_reprices`·`final_market`은 리스크가 `exec_*` 설정에서 채운다. 진입 정책은 `max_reprices=0`이다.
- R-3. 보호 청산 서비스는 `submit`의 `BLOCKED`·`NOT_SENT`·부분 체결을 보고 `stops_retry_s` 뒤 **새 의도**로 재무장하고, `position.updated`를 구독해 계획 없는 포지션(외부 입양·늦은 채택 포함)에 기본 계획을 붙인다.
- R-4. `stops/levels.py`의 시그니처는 3.3절이 원본이다. `risk.md`가 식을 다르게 적으면 `docs/requests/`로 맞춘다. `stops/service.py`가 `market/ticks.py`의 함수로 `Ticks`를 만들어 넘긴다.
- R-5. 리스크 규칙 B04는 `UNKNOWN` 주문이 하나라도 있거나 열린 차단성 차이가 있으면 신규 진입을 막는다(아키텍처 7.2절). 시작 복구가 `UNKNOWN`을 남긴 채 `clean=True`를 주는 근거다(6.5절).

**시세·시장 규칙(`marketdata.md`, W1-05·W3-04)**

- M-1. `MarketDataPort.status(symbol)`의 `vi_hold_until`·`halted`가 VI·정지를 반영하고, `ensure_quote`·`ensure_book`은 캐시가 `max_age_s` 안이면 즉시, 아니면 REST 1회 뒤 `MarketDataStale`이다(다른 예외는 내지 않는다).
- M-2. `market/ticks.py`가 "값 이하·이상의 가장 가까운 호가"와 "가격대의 호가 단위"를 주는 순수 함수를 내보낸다(`Ticks`의 세 필드에 대응).
- M-3. `MarketCalendarPort.session(day).last_order_at`이 `exec_no_new_order_before_cont_end_min`을 이미 반영한다.

**운영·조립(`ops.md`, W1-03·W3-07·W3-08·W3-18·W4-01·W4-02)**

- O-1. `runtime.tasks.Supervisor`(`ops.md` 3.3절): `spawn(name, factory, *, restart=True, essential=False) -> None`, `launch(name, coro, *, on_error="log") -> asyncio.Task[T]`(같은 이름이 살아 있으면 `ValueError`), `is_alive(name) -> bool`. 두 메서드로 만든 태스크에는 만든 쪽의 취소가 전파되지 않고, T10의 `stop_all`에서만 취소된다.
- O-2. 조립 루트가 런타임 설정의 현재 값을 주는 함수 둘을 넘긴다: `notify_accepted: Callable[[], bool]`(`TELEGRAM_NOTIFY_ORDER_ACCEPTED`), `daily_loss_limit_pct: Callable[[], Decimal]`(`RISK_DAILY_LOSS_LIMIT_PCT`) — 2.2절 표의 람다(`ops.md` 8.2절).
- O-3. 조립 루트의 `RealtimeSinks` 합성체가 `on_order_event` → `FillIngestor.on_order_event`, `on_balance_event` → `Reconciler.on_balance_event`로 잇는다. `trading_state.bind_effects(intents=IntentService, orders=OrderManager, …)`도 조립 루트가 한다.
- O-4. 조립 순서와 `bind` 호출, `AppOps`에 넣는 값은 2.2절과 같다(`ops.md` 8.2절 8·12·14번). 계약 1.2.0에서 늘어난 인자: `IntentService(market=…)`, `order_manager.bind(portfolio=…)`, `FillIngestor(orders_visible=parts.visibility.get, mark_orders_visible=parts.visibility.put)`, 다섯 생성자(`OrderManager`, `FillIngestor`, `CancelService`, `UnknownResolver`, `Reconciler`)의 `broker_allowed`.
- O-5. `app/lifecycle.py`(`ops.md` 9.2~9.3절). 시작: 5단계의 정리가 `fail_running_reconciles`를 부른다 → 10단계 `OrderExecutionPort.recover()` → `ReconcilerPort.run(FULL, STARTUP)`(`recover()`의 `BrokerError`와 대사의 `FAILED`는 9단계부터 다시) → 11단계 스트림 시작 **전에** `FillIngestor.start()` → 13단계 거래 상태를 확정한 뒤 `CancelService.start()`·`UnknownResolver.start()`·`Reconciler.start()`. 10·11단계와 13단계의 세 `start()`는 `broker_allowed()`가 참일 때만 온다. 종료: T1 `stop_accepting()` → T3 `IntentSink.cancel_open(IntentFilter(states=(IntentState.APPROVED,)), IntentReason.SHUTDOWN_DRAIN)`(승인됐지만 청구되지 않은 의도를 목적 불문하고 닫는다. `AWAITING_APPROVAL`은 남긴다 — `ops.md` 가정 A-EXE-3)과 `cancel_all(OrderFilter(purposes=(ENTRY,)), CancelReason.SHUTDOWN, deadline_at=now + shutdown_cancel_entries_s)` → T4 `drain(deadline_at)` → T6 `freeze_inflight()`(또는 자기 트랜잭션 안의 `freeze_tx(tx)`) → T10 `Supervisor.stop_all`. T1의 호출이 빠져도 T3·T4가 같은 효과를 낸다(4.6절).
- O-6. 거래 상태 서비스(`ops.md` 6.1.6절)가 아키텍처 8.3절의 부수 효과를 포트로 실행한다: pause는 `cancel_open(IntentFilter(purposes=(ENTRY,)), TRADING_PAUSED)`만, halt는 그것(`TRADING_HALTED`)과 `cancel_all(OrderFilter(purposes=(ENTRY,)), CancelReason.STALE, deadline_at=now + exec_cancel_all_deadline_s)`, kill은 `cancel_open(IntentFilter(), TRADING_KILLED)`와 `cancel_all(OrderFilter(), CancelReason.KILL, …)`. 주문 경로가 준비되기 전(시작 10단계 이전)의 주문 쪽 효과는 준비된 뒤 실행하고, 대상 주문이 남아 있는 동안 같은 `cancel_all`을 되풀이한다(kill의 되풀이는 그때마다 보낸 시도를 새로 센다, 5.6절). `reconcile.resolve_diff`는 `AccountRepo.resolve_diff`와, 같은 `(code, symbol)`의 다른 열린 차이가 없을 때 그 이름의 차단 `clear_block`을 한 트랜잭션에서 하고 `SymbolBlockChanged`를 낸다.
- O-7. 일정 작업: `pre_close`가 `cancel_all(OrderFilter(purposes=(ENTRY,)), CancelReason.EOD, …)`, `close`가 `expire_day_orders(trade_date)` → `ReconcilerPort.run(EOD, CLOSE)` → 미종결 의도 정리(`IntentSink.expire_due()`, 남은 미청구 의도는 `cancel_open(IntentFilter(), IntentReason.SESSION_CLOSED)`), 다음 `pre_market`이 전 거래일에 대해 `expire_day_orders`를 한 번 더 부른다(F44).
- O-8. `TradingStatePort.halt`는 예외를 내지 않고 멱등이다. `ORDER_PATH_FAULT`·`BROKER_AUTH`·`LEDGER_FAULT`에서 `permits_cancel()`이 거짓이 된다.
- O-9. 시작 13단계 첫머리의 `finalize_startup`은 `RecoveryReport.clean`을 6.5절의 뜻으로 쓴다: `unknown_left > 0`만으로는 정지를 걸지 않는다. `clean=False`면 이 영역이 이미 정확한 사유로 `halt`를 불렀다(`ops.md` 가정 A-EXE-2와 같은 내용).

**테스트(`testing.md`, W1-04·W1-06·W1-10, e2e는 W4-04·W5)**

- T-1. `testkit.virtual.virtual`: `@virtual`(조리법 V)·`@virtual(auto=False)`(조리법 M)이 `clock: VirtualClock`을 키워드로 넣는다. 서비스의 대기는 주입된 `Clock`으로만 한다.
- T-2. `testkit.db`: 픽스처 `make_settings`, `ledger_path`, `open_db`(`Callable[[Clock], AbstractAsyncContextManager[DatabasePort]]`) — 마이그레이션된 임시 원장과 실제 `DatabasePort`. 저장소 구현과 `EventPublisher`는 테스트가 그 위에 직접 만든다.
- T-3. `testkit.fakes.SpyDatabase(inner)`: `writes: list[WriteCall(durable, critical, ok)]`, `fail_write(nth, error)`(그 번째 `write`를 `fn` 실행 전에 실패시킨다. `LedgerUnavailableError`와 `SimulatedCrash` 둘 다 넣을 수 있다).
- T-4. `testkit.fakes.FakeBroker(clock, *, ids=None)`: 상태 `open_orders`·`fills`·`history`·`holdings`·`cash`, 기록 `calls`·`placed`·`canceled`, `fail_next(method, error, *, times=1)`, `on(method, handler)`, `hook(method, fn)`(기본 동작 전에 부르고 예외를 낼 수 있다), `gate(method)`(`waiting`, `release()`), `delay(method, seconds)`, `fill(broker_order_no, qty, price)`. 한 호출이 지나는 순서: `calls` 기록 → `hook` → `gate`(보내기 전의 차례) → 전송 직전 확인(기한, `may_send`) → `delay`(보낸 뒤의 응답 대기) → `fail_next` → `on` 또는 기본 동작.
- T-5. `testkit.fakes.PortSpy(port, **scripts)`(`as_port()`, `script()`, `calls()`): `RiskPort`, `TradingStatePort`(`halt` 호출 기록), `MarketDataPort`, `MarketCalendarPort`, `CostPort`, `ReconcilerPort`, `IntentSink`에 쓴다. `DirectBus`(`drain()`), `FakeRealtime.emit_order_event`.
- T-6. `testkit.builders`: 9절에 적은 `a_*`·`an_*` 빌더(유효한 기본값 + 키워드 덮어쓰기). `testkit.dates`의 `D0`·`D_HOLIDAY`·`D_SAT`·`kst`, `testkit.ids`의 `SeqIdFactory`·`SeqRng`·`SYM_A`.
- T-7. `testkit.events`: `read_events(repo) -> EventLog`, `EventLog`(`of_type`, `count`, `first`, `payloads`, `assert_subsequence`, `assert_none`). `testkit.crash.SimulatedCrash`(`BaseException`). 이 영역의 프로덕션 코드에는 충돌 지점 훅을 심지 않는다(`except Exception`만 쓰므로 모의 충돌은 그대로 빠져나간다). 쓰는 지점 넷: 선기록 2의 쓰기(→ `PENDING_SUBMIT`이 남는다), `place_order` 호출 중(→ `SUBMITTING`), 결과 쓰기(→ `SUBMITTING`), `cancel_order` 호출 중(→ 시도 `SENDING`). 충돌 뒤에는 같은 원장 위에 서비스 객체를 새로 만들어 `recover()`를 돌린다.
- T-8. e2e 시나리오 S04·S05·S06·S07·S10·S11·S14·S15·S16(c)·S17·S18과 불변식 I1~I6·I14가 이 영역의 흐름을 가상 하루에서 검증한다(W4-04, W5). I6의 판정은 아키텍처 5.10절대로 `client_key`당 POST를 "첫 전송 + 미도달 재전송 1회 + 재인증 재전송 1회"까지 허용해야 한다(4.4절 5·7번 줄). I5는 전송 직전 확인에 막힌 호출(`delivery = NOT_SENT`)을 세지 않는다.

## 13. 열린 질문 — 공식 스펙이 필요한 것

코드가 지금 취하는 보수적 동작을 함께 적는다. 어느 것도 구현을 막지 않는다.

| 질문 | 지금의 동작 |
|---|---|
| 당일 체결 조회가 주문별 수수료·세금·정확한 금액을 장중에 주는가 | 있으면 장중 `ADJ`, 없으면 추정값 유지(`fee_tax_source=ESTIMATED`), 마감 감사에서 금액만이라도 맞춘다 |
| 브로커 주문 행에 해석 가능한 주문 시각이 항상 있는가 | 없으면 일치 함수의 시각 항목을 건너뛴다(나머지 항목과 `first_seen_at` 조건이 막는다) |
| WS의 취소·정정 프레임이 접수인가 완료인가 | 구분하지 않는다. 프레임은 REST 확인을 깨우기만 한다(5.2절) |
| 방금 접수된 주문이 미체결 조회에 보이기까지의 지연 | 접수 뒤 `RACE_GUARD_S`(5초) 안의 부재는 세지 않고, 그 뒤에도 5초 이상 떨어진 두 조회에 연속으로 없을 때만 닫는다(5.4절 2.4). 닫은 주문이 다시 보이면 종목을 막고 알린다 |
| 브로커 평균단가에 수수료가 들어 있는가 | 평균단가를 대조하지 않는다. 외부 입양의 원가에만 쓴다 |
| 유량 거부된 주문이 생성되지 않는다는 보장 | 없다고 보고 `UNKNOWN` → 부재 증명 |
| 주문 내역 조회에서 끝난 주문의 잔량 표기 | 주문 내역 행은 `in_open_list=False`로만 쓰고 잔량으로 상태를 추정하지 않는다 |
| 두 주문 조회에 보내는 거래소 구분 값이 맞는가(틀리면 조회가 성공하면서 빈 목록을 준다) | 우리 주문을 한 번 보여 주기 전에는 부재로 아무것도 닫지 않는다(5.4절 "목록의 증거력"). `doctor --orders`의 P7로 잰다 |
| 주문번호가 거래소를 넘어 유일한가 | `(거래일, 번호)`로 찾은 뒤 종목·방향·수량이 다르면 기장하지 않는다(5.2절 4단계, 5.4절 2.1) |
| D+2 추정 예수금이 체결 순간에 바뀌는가 | 앞뒤로 읽은 두 값의 차이만 믿지 않고 기록된 체결의 시각도 본다. 계좌는 마지막 체결에서 5초가 지난 뒤에 읽는다(7.3절 2단계). 둘 다 놓치는 것은 스트림이 끊긴 동안 이 값까지 늦게 바뀔 때뿐이다 |
| 취소 확인 프레임의 "미체결 0"이 체결로 읽힐 수 있는가 | 닫힌 주문에는 건별 수량이 증가분과 맞는 프레임만 적고, 나머지는 REST가 채운다(5.2절 4단계) |
| 주문 내역 조회가 지난 거래일을 며칠 전까지 주는가 | 내역에 없는 주문은 체결 없이 닫고 알린다(5.9절). `UNKNOWN`은 닫지 않고 운영자에게 넘긴다(6.4절) |

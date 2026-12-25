"""열거형 값의 스냅샷. 값은 원장에 저장되고 브라우저로 나가므로 바뀌면 안 된다.

이 테스트가 깨졌다면 값을 **바꾸거나 지운** 것이다. 그러면 원장의 CHECK 제약, 저장된 행,
프런트엔드 타입이 함께 깨진다. 새 멤버·새 열거형을 더한 경우에만 스냅샷을 고친다
(계약 버전도 함께 올린다).
"""

import inspect
from enum import StrEnum

import pytest

from kiwoom_agent.core import enums

# 클래스 이름 → "멤버이름=값" 목록(선언 순서).
SNAPSHOT: dict[str, str] = {
    "KiwoomEnv": "SIM=sim MOCK=mock PROD=prod",
    "TradingMode": "LIVE=live PAPER=paper",
    "LlmMode": "LLM=llm RULES=rules OFF=off",
    "LlmProvider": "ANTHROPIC=anthropic OPENAI_COMPAT=openai_compat KIT=kit",
    "ApprovalMode": "AUTO=auto MANUAL=manual MANUAL_ABOVE=manual_above",
    "BrokerImpl": "KIWOOM=kiwoom KIT=kit",
    "CanaryMode": "AUTO=auto ON=on OFF=off",
    "ViExitPolicy": "DEFER=defer LIMIT=limit",
    "ClockKind": "SYSTEM=system SCALED=scaled VIRTUAL=virtual",
    "InitialState": "AUTO=auto PAUSED=PAUSED RUNNING=RUNNING",
    "LogFormat": "JSON=json CONSOLE=console",
    "LlmEffort": "LOW=low MEDIUM=medium HIGH=high",
    "LlmCacheTtl": "ONE_HOUR=1h FIVE_MIN=5m OFF=off",
    "LlmFallbacks": "DEFAULT=default OFF=off",
    "LlmJsonMode": "JSON_SCHEMA=json_schema JSON_OBJECT=json_object NONE=none",
    "CookieSecure": "AUTO=auto TRUE=true FALSE=false",
    "ProcessKind": "TRADER=trader API=api",
    "Side": "BUY=BUY SELL=SELL",
    "OrderType": "LIMIT=LIMIT MARKET=MARKET",
    "Market": "KOSPI=KOSPI KOSDAQ=KOSDAQ",
    "InstrumentClass": "STOCK=STOCK ETF=ETF ETN=ETN",
    "InstrumentFlag": (
        "ADMINISTRATIVE=administrative INVESTMENT_CAUTION=investment_caution "
        "INVESTMENT_WARNING=investment_warning INVESTMENT_RISK=investment_risk "
        "OVERHEATED=overheated TRADING_HALT=trading_halt LIQUIDATION=liquidation "
        "UNFAITHFUL_DISCLOSURE=unfaithful_disclosure NEW_LISTING=new_listing "
        "PREFERRED=preferred SPAC=spac CREDIT_RESTRICTED=credit_restricted OTHER=other"
    ),
    "SessionPhase": (
        "CLOSED_DAY=CLOSED_DAY PRE_OPEN=PRE_OPEN OPENING_AUCTION=OPENING_AUCTION "
        "CONTINUOUS=CONTINUOUS CLOSING_AUCTION=CLOSING_AUCTION POST_CLOSE=POST_CLOSE"
    ),
    "DayKind": (
        "NORMAL=normal LATE_OPEN=late_open EARLY_CLOSE=early_close SPECIAL=special "
        "WEEKEND=weekend HOLIDAY=holiday YEAR_END_CLOSED=year_end_closed "
        "MANUAL_CLOSED=manual_closed"
    ),
    "CalendarYearStatus": "FINAL=final PROJECTED=projected",
    "BarInterval": "MIN_1=1m DAY_1=1d",
    "QuoteSource": "WS=ws REST=rest",
    "ViState": "TRIGGERED=TRIGGERED RELEASED=RELEASED UNKNOWN=UNKNOWN",
    "OpenEvidenceKind": "FIRST_TICK=first_tick SESSION_SIGNAL=session_signal",
    "WatchRole": "TRADE=trade REGIME=regime HOLDING=holding",
    "Rounding": "FLOOR=floor ROUND=round CEIL=ceil",
    "RateSource": "SEED=seed OPERATOR=operator CALIBRATED=calibrated",
    "RateConfidence": "VERIFIED=verified RECALL=recall MEASURED=measured EXPIRED=expired",
    "WsState": (
        "DISCONNECTED=DISCONNECTED CONNECTING=CONNECTING LOGGING_IN=LOGGING_IN "
        "REGISTERING=REGISTERING LIVE=LIVE BACKOFF=BACKOFF SUSPENDED=SUSPENDED CLOSED=CLOSED"
    ),
    "WsTrigger": (
        "START=start CONNECTED=connected LOGGED_IN=logged_in REGISTERED=registered "
        "REFRESH=refresh FAIL=fail RETRY=retry SUSPEND=suspend STOP=stop"
    ),
    "TradingState": "RUNNING=RUNNING PAUSED=PAUSED HALTED=HALTED KILLED=KILLED",
    "StateReason": (
        "OPERATOR=operator STARTUP=startup FRESH_LEDGER=fresh_ledger "
        "MARKET_NOT_OPEN=market_not_open DAILY_LOSS=daily_loss "
        "CONSECUTIVE_LOSSES=consecutive_losses DRAWDOWN=drawdown "
        "RECONCILE_MISMATCH=reconcile_mismatch EXECUTION_FAULT=execution_fault "
        "ORDER_PATH_FAULT=order_path_fault BROKER_AUTH=broker_auth LEDGER_FAULT=ledger_fault "
        "CRASH_LOOP=crash_loop CALENDAR_MISSING=calendar_missing OPERATOR_KILL=operator_kill "
        "ACCOUNT_MISMATCH=account_mismatch"
    ),
    "TradingTrigger": (
        "PAUSE=pause RESUME=resume RESET=reset KILL=kill HALT=halt "
        "MARKET_NOT_OPEN=market_not_open OPEN_CONFIRMED=open_confirmed "
        "AUTO_RELEASE=auto_release"
    ),
    "CycleMode": "FULL=full MANAGE_ONLY=manage_only SKIP=skip",
    "IntentSource": "AGENT=AGENT STOP=STOP MANUAL=MANUAL EOD=EOD RECOVERY=RECOVERY",
    "IntentPurpose": (
        "ENTRY=ENTRY EXIT_DISCRETIONARY=EXIT_DISCRETIONARY EXIT_PROTECTIVE=EXIT_PROTECTIVE "
        "EXIT_MANUAL=EXIT_MANUAL EXIT_EOD=EXIT_EOD"
    ),
    "IntentState": (
        "RISK_REJECTED=RISK_REJECTED AWAITING_APPROVAL=AWAITING_APPROVAL APPROVED=APPROVED "
        "DENIED=DENIED EXPIRED=EXPIRED CANCELED=CANCELED SHADOWED=SHADOWED "
        "SUBMITTING=SUBMITTING DONE=DONE"
    ),
    "IntentResult": (
        "FILLED=FILLED PARTIALLY_FILLED=PARTIALLY_FILLED UNFILLED=UNFILLED "
        "BROKER_REJECTED=BROKER_REJECTED NOT_SENT=NOT_SENT"
    ),
    "IntentTrigger": (
        "PROPOSE_REJECTED=propose_rejected PROPOSE_SHADOWED=propose_shadowed "
        "PROPOSE_NEEDS_APPROVAL=propose_needs_approval PROPOSE_APPROVED=propose_approved "
        "APPROVE=approve DENY=deny EXPIRE=expire CANCEL=cancel CLAIM=claim "
        "PRESUBMIT_REJECT=presubmit_reject COMPLETE=complete"
    ),
    "IntentReason": (
        "APPROVAL_DENIED=approval_denied APPROVAL_EXPIRED=approval_expired "
        "VALID_UNTIL_PASSED=valid_until_passed RUN_ABANDONED=run_abandoned "
        "TRADING_KILLED=trading_killed TRADING_PAUSED=trading_paused "
        "TRADING_HALTED=trading_halted OPERATOR_CANCEL=operator_cancel "
        "SHUTDOWN_DRAIN=shutdown_drain SESSION_CLOSED=session_closed PAPER_MODE=paper_mode "
        "CHAIN_FINISHED=chain_finished"
    ),
    "OrderState": (
        "PENDING_SUBMIT=PENDING_SUBMIT SUBMITTING=SUBMITTING SUBMITTED=SUBMITTED "
        "PARTIALLY_FILLED=PARTIALLY_FILLED CANCEL_PENDING=CANCEL_PENDING UNKNOWN=UNKNOWN "
        "FILLED=FILLED CANCELED=CANCELED REJECTED=REJECTED EXPIRED=EXPIRED NOT_SENT=NOT_SENT"
    ),
    "OrderTrigger": (
        "CREATE=create SEND=send ABORT_BEFORE_SEND=abort_before_send ACK=ack REJECT=reject "
        "REQUEUE=requeue GIVE_UP=give_up LOSE_TRACK=lose_track PARTIAL_FILL=partial_fill "
        "FILL=fill REQUEST_CANCEL=request_cancel CANCEL_CONFIRMED=cancel_confirmed "
        "CANCEL_FAILED_OPEN=cancel_failed_open CANCEL_FAILED_PARTIAL=cancel_failed_partial "
        "BROKER_CANCELED=broker_canceled EXPIRE=expire ADOPT_SUBMITTED=adopt_submitted "
        "ADOPT_PARTIAL=adopt_partial ADOPT_FILLED=adopt_filled ADOPT_CANCELED=adopt_canceled "
        "DECLARE_ABSENT=declare_absent LATE_ADOPT_SUBMITTED=late_adopt_submitted "
        "LATE_ADOPT_PARTIAL=late_adopt_partial LATE_ADOPT_FILLED=late_adopt_filled "
        "LATE_ADOPT_CANCELED=late_adopt_canceled"
    ),
    "OrderReason": (
        "LIMITER_TIMEOUT=limiter_timeout RESEND_EXHAUSTED=resend_exhausted "
        "KILL_BEFORE_SEND=kill_before_send SHUTDOWN_BEFORE_SEND=shutdown_before_send "
        "MARKET_BEFORE_SEND=market_before_send "
        "RECOVERY_NOT_SENT=recovery_not_sent RECOVERY_UNKNOWN=recovery_unknown "
        "SHUTDOWN_INFLIGHT=shutdown_inflight AMBIGUOUS=ambiguous "
        "RATE_LIMITED_REFUSAL=rate_limited_refusal TRIPWIRE=tripwire "
        "BROKER_REJECTED=broker_rejected BROKER_SIDE=broker_side ABSENT_PROVEN=absent_proven "
        "EOD_EXPIRED=eod_expired CANCEL_CONFIRMED=cancel_confirmed "
        "OPERATOR_ADOPT=operator_adopt OPERATOR_DECLARED_ABSENT=operator_declared_absent"
    ),
    "OrderAttribution": (
        "CERTAIN=certain ADOPTED=adopted AMBIGUOUS=ambiguous LATE_ADOPTED=late_adopted"
    ),
    "CancelReason": (
        "STALE=STALE TTL=TTL REPRICE=REPRICE EOD=EOD PREEMPT=PREEMPT OPERATOR=OPERATOR "
        "KILL=KILL SHUTDOWN=SHUTDOWN DUPLICATE=DUPLICATE"
    ),
    "OrderActionKind": "CANCEL=CANCEL",
    "OrderActionState": (
        "PENDING=PENDING SENDING=SENDING ACKED=ACKED REJECTED=REJECTED UNKNOWN=UNKNOWN "
        "NOT_SENT=NOT_SENT CONFIRMED=CONFIRMED MOOT=MOOT"
    ),
    "OrderActionTrigger": (
        "CREATE=create SEND=send ACK=ack REJECT=reject NOT_SENT=not_sent "
        "LOSE_TRACK=lose_track CONFIRM=confirm MOOT=moot"
    ),
    "OrderEventKind": (
        "ACK=ACK FILL=FILL CANCEL_OR_MODIFY=CANCEL_OR_MODIFY REJECT=REJECT OTHER=OTHER"
    ),
    "FillKind": "EXEC=EXEC ADJ=ADJ",
    "FillSource": "WS=ws REST=rest RECOVERY=recovery REST_TRUEUP=rest_trueup EOD_AUDIT=eod_audit",
    "FeeTaxSource": "ESTIMATED=estimated BROKER=broker MISSING=missing",
    "Delivery": "NOT_SENT=NOT_SENT AMBIGUOUS=AMBIGUOUS RESPONDED=RESPONDED",
    "OrderFailureKind": "REJECTED=REJECTED NOT_SENT=NOT_SENT REAUTH=REAUTH UNKNOWN=UNKNOWN",
    "SubmitResult": (
        "SUBMITTED=SUBMITTED ALREADY_HANDLED=ALREADY_HANDLED BLOCKED=BLOCKED "
        "REJECTED=REJECTED NOT_SENT=NOT_SENT UNKNOWN=UNKNOWN PENDING=PENDING"
    ),
    "CallPriority": "HIGH=HIGH NORMAL=NORMAL",
    "CallLane": "QUOTE=quote ACCOUNT=account ORDER=order AUTH=auth",
    "RiskStage": "GATE=GATE PRESUBMIT=PRESUBMIT",
    "RiskDecision": "APPROVE=APPROVE APPROVE_REDUCED=APPROVE_REDUCED REJECT=REJECT",
    "RuleOutcome": "PASS=PASS CLAMP=CLAMP REDUCE=REDUCE REJECT=REJECT SKIP=SKIP",
    "PriceStyle": (
        "MARKETABLE_LIMIT=MARKETABLE_LIMIT PASSIVE_LIMIT=PASSIVE_LIMIT "
        "EXIT_NORMAL=EXIT_NORMAL EXIT_URGENT=EXIT_URGENT"
    ),
    "SizeConstraint": (
        "REQUESTED=requested RISK=risk WEIGHT=weight EXPOSURE=exposure CASH=cash "
        "LIQUIDITY=liquidity TURNOVER=turnover ORDER=order CANARY=canary SELLABLE=sellable"
    ),
    "ApprovalStatus": (
        "PENDING=pending APPROVED=approved DENIED=denied EXPIRED=expired CANCELED=canceled"
    ),
    "ApprovalTrigger": "REQUEST=request APPROVE=approve DENY=deny EXPIRE=expire CANCEL=cancel",
    "ApprovalVerdict": "APPROVE=approve DENY=deny",
    "RunKind": "CYCLE=cycle MANUAL=manual",
    "RunStatus": (
        "RUNNING=RUNNING WAITING_APPROVAL=WAITING_APPROVAL DONE=DONE FAILED=FAILED "
        "SKIPPED=SKIPPED ABANDONED=ABANDONED"
    ),
    "RunTrigger": (
        "BEGIN=begin SKIP=skip WAIT_APPROVAL=wait_approval WAKE=wake FINISH=finish FAIL=fail "
        "ABANDON=abandon"
    ),
    "RunOutcome": (
        "ACTED=ACTED NO_ACTION=NO_ACTION LLM_HOLD=LLM_HOLD SKIPPED=SKIPPED STALE=STALE ERROR=ERROR"
    ),
    "SkipReason": (
        "LLM_MODE_OFF=llm_mode_off TRADING_KILLED=trading_killed "
        "NOT_IN_SESSION=not_in_session ACCOUNT_STALE=account_stale "
        "MARKET_DATA_STALE=market_data_stale LLM_BUDGET_EXHAUSTED=llm_budget_exhausted "
        "NOTHING_TO_DECIDE=nothing_to_decide NO_MATERIAL_CHANGE=no_material_change"
    ),
    "DecisionStatus": (
        "OK=OK TIMEOUT=TIMEOUT REFUSED=REFUSED TRUNCATED=TRUNCATED "
        "SCHEMA_FAILED=SCHEMA_FAILED INVALID_OUTPUT=INVALID_OUTPUT EMPTY_OUTPUT=EMPTY_OUTPUT "
        "UNEXPECTED_STOP=UNEXPECTED_STOP RATE_LIMITED=RATE_LIMITED "
        "REQUEST_REJECTED=REQUEST_REJECTED API_ERROR=API_ERROR "
        "CONNECTION_ERROR=CONNECTION_ERROR CANCELLED=CANCELLED DISABLED=DISABLED "
        "BREAKER_OPEN=BREAKER_OPEN STALE_DISCARDED=STALE_DISCARDED "
        "INTERNAL_ERROR=INTERNAL_ERROR"
    ),
    "DecisionRecordStatus": "OK=OK HOLD_FALLBACK=HOLD_FALLBACK",
    "DecisionItemKind": "ENTRY=E HOLDING=H",
    "DecisionAction": (
        "ENTER=ENTER HOLD=HOLD TIGHTEN_STOP=TIGHTEN_STOP REDUCE_HALF=REDUCE_HALF EXIT=EXIT"
    ),
    "ItemResult": "ACCEPTED=ACCEPTED CLAMPED=CLAMPED REJECTED=REJECTED IMPLICIT=IMPLICIT",
    "Conviction": "LOW=low MEDIUM=medium HIGH=high",
    "SizeBucket": "QUARTER=quarter HALF=half FULL=full",
    "EntryStyle": "MARKETABLE_LIMIT=marketable_limit PASSIVE_LIMIT=passive_limit",
    "HoldingActionKind": "HOLD=HOLD TIGHTEN_STOP=TIGHTEN_STOP REDUCE_HALF=REDUCE_HALF EXIT=EXIT",
    "MarketView": "RISK_ON=risk_on NEUTRAL=neutral RISK_OFF=risk_off",
    "DataQuality": "OK=ok STALE_OR_MISSING=stale_or_missing INCONSISTENT=inconsistent",
    "EvidenceTag": (
        "TREND=trend BREAKOUT=breakout PULLBACK=pullback MOMENTUM=momentum VOLUME=volume "
        "VWAP=vwap ORDERBOOK=orderbook REGIME=regime STOP_NEAR=stop_near "
        "TARGET_NEAR=target_near COST=cost TIME_IN_TRADE=time_in_trade "
        "DATA_QUALITY=data_quality"
    ),
    "Trend": "UP=up DOWN=down MIXED=mixed",
    "OutcomeHorizon": "MIN_15=15m MIN_60=60m CLOSE=close DAY_1=1d DAY_3=3d",
    "PlanState": "ACTIVE=ACTIVE EXITING=EXITING CLOSED=CLOSED",
    "PlanTrigger": (
        "OPEN=open UPDATE_LEVELS=update_levels TRIGGER_EXIT=trigger_exit REARM=rearm CLOSE=close"
    ),
    "StopKind": "INITIAL=initial TIGHTENED=tightened BREAKEVEN=breakeven TRAILING=trailing",
    "StopTrigger": "STOP_LOSS=stop_loss TAKE_PROFIT=take_profit TIME_STOP=time_stop",
    "PlanOrigin": "DECISION=decision DEFAULT=default MANUAL=manual",
    "PlanEventKind": (
        "OPEN=open TIGHTEN=tighten BREAKEVEN=breakeven TRAIL=trail TRIGGER=trigger "
        "REARM=rearm CLOSE=close MANUAL=manual"
    ),
    "TightenReject": (
        "NO_PLAN=no_plan NOT_TIGHTER=not_tighter BELOW_MIN_CHANGE=below_min_change "
        "DUPLICATE=duplicate"
    ),
    "PositionOrigin": "AGENT=AGENT EXTERNAL=EXTERNAL",
    "ReconcileScope": "ORDERS=ORDERS POSITIONS=POSITIONS FULL=FULL EOD=EOD",
    "ReconcileTrigger": (
        "SCHEDULE=schedule EVENT=event COMMAND=command STARTUP=startup "
        "ENSURE_FRESH=ensure_fresh PRE_MARKET=pre_market CLOSE=close"
    ),
    "ReconcileOutcome": "CLEAN=CLEAN HEALED=HEALED BLOCKING=BLOCKING FAILED=FAILED",
    "DiffSeverity": "INFO=info WARNING=warning BLOCKING=blocking",
    "DiffCode": (
        "FOREIGN_ORDER=FOREIGN_ORDER ORDER_MISMATCH=ORDER_MISMATCH FILL_GAP=FILL_GAP "
        "FILL_EXCESS=FILL_EXCESS SIDE_MISMATCH=SIDE_MISMATCH "
        "POSITION_MISMATCH=POSITION_MISMATCH UNEXPECTED_POSITION=UNEXPECTED_POSITION "
        "CASH_DIFF=CASH_DIFF"
    ),
    "DiffAction": "HEALED=healed BLOCKED=blocked HALTED=halted RECORDED=recorded",
    "DiffResolveAction": "ACCEPT_BROKER=accept_broker KEEP_BLOCK=keep_block",
    "AdjustmentKind": (
        "POSITION_QTY=POSITION_QTY AVG_COST=AVG_COST CASH=CASH EXTERNAL_POSITION=EXTERNAL_POSITION"
    ),
    "ForeignOrderStatus": "OPEN=OPEN CLOSED=CLOSED ADOPTED=ADOPTED",
    "SymbolBlockReason": (
        "UNKNOWN_ORDER=UNKNOWN_ORDER FOREIGN_ORDER=FOREIGN_ORDER "
        "POSITION_MISMATCH=POSITION_MISMATCH UNEXPECTED_POSITION=UNEXPECTED_POSITION "
        "SIDE_MISMATCH=SIDE_MISMATCH FILL_EXCESS=FILL_EXCESS LATE_ADOPTION=LATE_ADOPTION "
        "AMBIGUOUS_ADOPTION=AMBIGUOUS_ADOPTION TRIPWIRE=TRIPWIRE "
        "SYMBOL_REJECTED=SYMBOL_REJECTED OPERATOR=OPERATOR"
    ),
    "BlockScope": "ALL=ALL ENTRY=ENTRY",
    "CommandStatus": (
        "PENDING=pending RUNNING=running SUCCEEDED=succeeded FAILED=failed REJECTED=rejected "
        "EXPIRED=expired"
    ),
    "CommandSource": "DASHBOARD=dashboard TELEGRAM=telegram CLI=cli SYSTEM=system",
    "CommandErrorCode": (
        "INVALID_PAYLOAD=invalid_payload UNKNOWN_TYPE=unknown_type "
        "STATE_FORBIDDEN=state_forbidden PRECONDITION_FAILED=precondition_failed "
        "EXPECTATION_FAILED=expectation_failed NOT_FOUND=not_found DISABLED=disabled "
        "MARKET_CLOSED=market_closed JOB_RUNNING=job_running "
        "BROKER_UNAVAILABLE=broker_unavailable TIMEOUT=timeout INTERRUPTED=interrupted "
        "HANDLER_ERROR=handler_error"
    ),
    "ConfirmLevel": "NONE=none CONFIRM=confirm TYPE_PROFILE=type_profile",
    "FlattenScope": "ALL=all SYMBOL=symbol",
    "CancelScope": "ALL=all ENTRIES=entries",
    "ExitUrgency": "NORMAL=normal URGENT=urgent",
    "ResolveAction": "ADOPT=adopt DECLARE_ABSENT=declare_absent",
    "Severity": "DEBUG=debug INFO=info NOTICE=notice WARNING=warning ERROR=error CRITICAL=critical",
    "ComponentStatus": (
        "STARTING=starting OK=ok DEGRADED=degraded DOWN=down STOPPING=stopping "
        "STOPPED=stopped DISABLED=disabled"
    ),
    "JobTrigger": "SCHEDULE=schedule CATCH_UP=catch_up MANUAL=manual BOOT=boot VIRTUAL=virtual",
    "JobRunStatus": (
        "RUNNING=running OK=ok SKIPPED=skipped ERROR=error MISSED=missed INTERRUPTED=interrupted"
    ),
    "JobId": (
        "PLAN_DAY=plan_day MORNING_NOTICE=morning_notice BROKER_WARMUP=broker_warmup "
        "PRE_MARKET=pre_market MARKET_OPEN_CHECK=market_open_check "
        "INTRADAY_CYCLE=intraday_cycle PRE_CLOSE=pre_close CLOSE=close EOD_REPORT=eod_report "
        "MAINTENANCE_DAILY=maintenance_daily"
    ),
    "NotificationStatus": "PENDING=pending SENDING=sending SENT=sent FAILED=failed DROPPED=dropped",
    "NotificationOp": "SEND=send EDIT=edit",
    "TelegramRule": "NEVER=never ALWAYS=always PAYLOAD=payload EMITTER=emitter",
    "AuditOutcome": "OK=ok DENIED=denied ERROR=error",
    "ArtifactKind": (
        "BACKUP_LEDGER=backup_ledger BACKUP_CHECKPOINTS=backup_checkpoints "
        "EXPORT_MD=export_md EXPORT_CSV=export_csv DAILY_REPORT_MD=daily_report_md "
        "CONFORMANCE_JSONL=conformance_jsonl OTHER=other"
    ),
    "ReportBlockKind": (
        "SUMMARY=summary TRADES=trades DECISIONS=decisions RISK=risk COSTS=costs "
        "INCIDENTS=incidents NOTES=notes"
    ),
    "ResourceKind": "DISK=disk WAL=wal CLOCK_SKEW=clock_skew LOOP_LAG=loop_lag TX_SLOW=tx_slow",
    "ConfigWarningCode": (
        "CALENDAR_EXPIRING=calendar_expiring CALENDAR_PROJECTED=calendar_projected "
        "FEE_SCHEDULE_EXPIRING=fee_schedule_expiring "
        "TAX_SCHEDULE_MISSING=tax_schedule_missing PROBE_NEVER_RUN=probe_never_run "
        "ACCOUNT_GUARD_OFF=account_guard_off"
    ),
    "SettingKind": "INT=int DECIMAL=decimal BOOL=bool ENUM=enum",
    "SettingSource": "DEFAULT=default ENV=env RUNTIME=runtime",
    "LooserIs": "HIGHER=higher LOWER=lower NEITHER=neither CUSTOM=custom",
}


def _declared() -> dict[str, type[StrEnum]]:
    return {
        name: cls
        for name, cls in vars(enums).items()
        if inspect.isclass(cls) and issubclass(cls, StrEnum) and cls is not StrEnum
    }


def _render(cls: type[StrEnum]) -> str:
    return " ".join(f"{member.name}={member.value}" for member in cls)


def test_snapshot_covers_every_enum() -> None:
    assert sorted(_declared()) == sorted(SNAPSHOT)


@pytest.mark.parametrize("name", sorted(SNAPSHOT))
def test_enum_values_are_frozen(name: str) -> None:
    assert _render(_declared()[name]) == SNAPSHOT[name]


@pytest.mark.parametrize("name", sorted(SNAPSHOT))
def test_enum_values_are_unique_and_single_cased(name: str) -> None:
    values = [member.value for member in _declared()[name]]
    assert len(values) == len(set(values))
    for value in values:
        assert value
        assert value == value.strip()
        # 값 하나 안에서 대소문자를 섞지 않는다(원장 CHECK와 프런트 타입이 대소문자를 구분한다).
        assert value in (value.lower(), value.upper())


def test_enum_module_contains_only_str_enums() -> None:
    for name, cls in vars(enums).items():
        if inspect.isclass(cls) and cls.__module__ == enums.__name__:
            assert issubclass(cls, StrEnum), name


def test_state_machine_values_are_uppercase() -> None:
    """도메인 상태 기계의 값은 대문자, 제어 평면의 상태는 소문자(6.1절)."""
    upper = (
        enums.TradingState,
        enums.IntentState,
        enums.IntentResult,
        enums.OrderState,
        enums.OrderActionState,
        enums.RunStatus,
        enums.PlanState,
        enums.WsState,
        enums.Side,
        enums.OrderType,
        enums.IntentPurpose,
    )
    lower = (
        enums.CommandStatus,
        enums.NotificationStatus,
        enums.JobRunStatus,
        enums.ComponentStatus,
        enums.ApprovalStatus,
        enums.Severity,
        enums.StateReason,
    )
    for cls in upper:
        assert all(member.value.isupper() for member in cls), cls.__name__
    for cls in lower:
        assert all(member.value.islower() for member in cls), cls.__name__


def test_members_compare_equal_to_their_stored_text() -> None:
    assert enums.OrderState.SUBMITTED == "SUBMITTED"
    assert enums.OrderState("UNKNOWN") is enums.OrderState.UNKNOWN
    assert f"{enums.KiwoomEnv.MOCK}" == "mock"
    with pytest.raises(ValueError, match="not a valid"):
        enums.OrderState("submitted")

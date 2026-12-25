-- 1
CREATE TABLE schema_migrations (
  version INTEGER PRIMARY KEY CHECK (version >= 1),
  name TEXT NOT NULL,
  checksum TEXT NOT NULL CHECK (length(checksum) = 64),
  applied_at TEXT NOT NULL CHECK (length(applied_at) = 27)
) STRICT;
-- 2
CREATE TABLE kv (
  namespace TEXT NOT NULL CHECK (length(namespace) BETWEEN 1 AND 64),
  key TEXT NOT NULL CHECK (length(key) BETWEEN 1 AND 128),
  value_json TEXT NOT NULL CHECK (json_valid(value_json) AND value_json <> 'null'),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  PRIMARY KEY (namespace, key)
) STRICT;
-- 3
CREATE TABLE runtime_settings (
  key TEXT PRIMARY KEY CHECK (length(key) BETWEEN 1 AND 128),
  value_json TEXT NOT NULL CHECK (json_valid(value_json)),
  version INTEGER NOT NULL CHECK (version >= 1),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  updated_by TEXT NOT NULL,
  command_id INTEGER
) STRICT;
-- 4
CREATE TABLE trading_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  state TEXT NOT NULL CHECK (state IN ('RUNNING','PAUSED','HALTED','KILLED')),
  reasons_json TEXT NOT NULL CHECK (json_valid(reasons_json)),
  prev_state TEXT CHECK (prev_state IN ('RUNNING','PAUSED')),
  changed_at TEXT NOT NULL CHECK (length(changed_at) = 27),
  changed_by TEXT NOT NULL,
  version INTEGER NOT NULL CHECK (version >= 1)
) STRICT;
-- 5
CREATE TABLE commands (
  id INTEGER PRIMARY KEY,
  type TEXT NOT NULL,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 9),
  status TEXT NOT NULL CHECK (status IN ('pending','running','succeeded','failed','rejected','expired')),
  source TEXT NOT NULL CHECK (source IN ('dashboard','telegram','cli','system')),
  actor TEXT NOT NULL,
  idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 8 AND 128),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT NOT NULL CHECK (length(expires_at) = 27),
  claimed_at TEXT CHECK (length(claimed_at) = 27),
  claimed_by TEXT,
  finished_at TEXT CHECK (length(finished_at) = 27),
  result_json TEXT CHECK (json_valid(result_json)),
  error_code TEXT,
  error_message TEXT,
  CHECK (expires_at > created_at)
) STRICT;
CREATE UNIQUE INDEX ux_commands_idem ON commands (source, idempotency_key);
CREATE INDEX ix_commands_pending ON commands (priority, id) WHERE status = 'pending';
CREATE INDEX ix_commands_running ON commands (id) WHERE status = 'running';
-- 6
CREATE TABLE events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL CHECK (length(ts) = 27),
  type TEXT NOT NULL,
  topic TEXT NOT NULL,
  v INTEGER NOT NULL CHECK (v >= 1),
  severity TEXT NOT NULL CHECK (severity IN ('debug','info','notice','warning','error','critical')),
  subject TEXT,
  symbol TEXT,
  correlation TEXT,
  trade_date TEXT CHECK (length(trade_date) = 10),
  summary_ko TEXT NOT NULL,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json))
) STRICT;
CREATE INDEX ix_events_ts ON events (ts);
CREATE INDEX ix_events_correlation ON events (correlation, id) WHERE correlation IS NOT NULL;
CREATE INDEX ix_events_symbol ON events (symbol, id) WHERE symbol IS NOT NULL;
CREATE INDEX ix_events_day ON events (trade_date, id) WHERE trade_date IS NOT NULL;
-- 7
CREATE TABLE heartbeats (
  component TEXT PRIMARY KEY CHECK (length(component) BETWEEN 1 AND 64),
  process TEXT NOT NULL CHECK (process IN ('trader','api')),
  instance_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('starting','ok','degraded','down','stopping','stopped','disabled')),
  seq INTEGER NOT NULL CHECK (seq >= 0),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  wall_at TEXT NOT NULL CHECK (length(wall_at) = 27),
  clock_now TEXT NOT NULL CHECK (length(clock_now) = 27),
  clock_kind TEXT NOT NULL CHECK (clock_kind IN ('system','scaled','virtual')),
  clock_speed TEXT,
  detail_json TEXT NOT NULL CHECK (json_valid(detail_json))
) STRICT, WITHOUT ROWID;
-- 8
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL CHECK (length(at) = 27),
  actor TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('dashboard','telegram','cli','system')),
  action TEXT NOT NULL,
  target TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('ok','denied','error')),
  ip TEXT,
  user_agent TEXT,
  command_id INTEGER,
  detail_json TEXT NOT NULL CHECK (json_valid(detail_json))
) STRICT;
-- 9
CREATE TABLE auth_sessions (
  sid TEXT PRIMARY KEY CHECK (length(sid) >= 22),
  username TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT NOT NULL CHECK (length(expires_at) = 27),
  revoked_at TEXT CHECK (length(revoked_at) = 27),
  ip TEXT,
  user_agent TEXT
) STRICT;
CREATE INDEX ix_auth_sessions_expires ON auth_sessions (expires_at);
-- 10
CREATE TABLE scheduler_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_key TEXT NOT NULL,
  job_id TEXT NOT NULL,
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  scheduled_for TEXT NOT NULL CHECK (length(scheduled_for) = 27),
  trigger TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('running','ok','skipped','error','missed','interrupted')),
  skip_reason TEXT,
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT CHECK (length(finished_at) = 27),
  duration_ms INTEGER CHECK (duration_ms >= 0),
  error_type TEXT,
  error_message TEXT,
  detail_json TEXT NOT NULL CHECK (json_valid(detail_json)),
  CHECK ((status = 'running') = (finished_at IS NULL))
) STRICT;
CREATE UNIQUE INDEX ux_scheduler_runs_key ON scheduler_runs (run_key);
CREATE INDEX ix_scheduler_runs_day ON scheduler_runs (trade_date, scheduled_for);
CREATE INDEX ix_scheduler_runs_started ON scheduler_runs (started_at);
-- 11
CREATE TABLE process_starts (
  id INTEGER PRIMARY KEY,
  instance_id TEXT NOT NULL,
  wall_at TEXT NOT NULL CHECK (length(wall_at) = 27)
) STRICT;
CREATE INDEX ix_process_starts_wall ON process_starts (wall_at);
-- 12
CREATE TABLE notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 9),
  dedupe_key TEXT NOT NULL,
  text_html TEXT NOT NULL CHECK (length(text_html) BETWEEN 1 AND 4096),
  reply_markup_json TEXT CHECK (json_valid(reply_markup_json)),
  op TEXT NOT NULL CHECK (op IN ('send','edit')),
  edit_of_id INTEGER,
  status TEXT NOT NULL CHECK (status IN ('pending','sending','sent','failed','dropped')),
  attempts INTEGER NOT NULL CHECK (attempts >= 0),
  next_attempt_at TEXT CHECK (length(next_attempt_at) = 27),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT CHECK (length(expires_at) = 27),
  sent_at TEXT CHECK (length(sent_at) = 27),
  telegram_message_id INTEGER,
  approval_id TEXT,
  event_id INTEGER,
  last_error TEXT,
  drop_reason TEXT,
  CHECK ((op = 'edit') = (edit_of_id IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_notifications_dedupe ON notifications (chat_id, dedupe_key);
CREATE INDEX ix_notifications_pending ON notifications (priority, id) WHERE status = 'pending';
CREATE INDEX ix_notifications_approval ON notifications (approval_id) WHERE approval_id IS NOT NULL;
CREATE INDEX ix_notifications_created ON notifications (created_at);
-- 13
CREATE TABLE artifacts (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,
  rel_path TEXT NOT NULL,
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
  trade_date TEXT CHECK (length(trade_date) = 10),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  created_by TEXT NOT NULL,
  meta_json TEXT NOT NULL CHECK (json_valid(meta_json)),
  deleted_at TEXT CHECK (length(deleted_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_artifacts_rel_path ON artifacts (rel_path);
-- 14
CREATE TABLE instruments (
  symbol TEXT PRIMARY KEY CHECK (length(symbol) = 6),
  name TEXT NOT NULL,
  market TEXT NOT NULL CHECK (market IN ('KOSPI','KOSDAQ')),
  instrument_class TEXT NOT NULL CHECK (instrument_class IN ('STOCK','ETF','ETN')),
  tradable INTEGER NOT NULL CHECK (tradable IN (0,1)),
  flags_json TEXT NOT NULL CHECK (json_valid(flags_json)),
  prev_close INTEGER CHECK (prev_close > 0),
  upper_limit INTEGER CHECK (upper_limit > 0),
  lower_limit INTEGER CHECK (lower_limit > 0),
  as_of TEXT NOT NULL CHECK (length(as_of) = 10),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (lower_limit IS NULL OR upper_limit IS NULL OR lower_limit <= upper_limit)
) STRICT;
-- 15
CREATE TABLE market_calendar_years (
  year INTEGER PRIMARY KEY CHECK (year BETWEEN 2000 AND 2100),
  status TEXT NOT NULL CHECK (status IN ('final','projected')),
  source TEXT NOT NULL,
  verified_on TEXT CHECK (length(verified_on) = 10),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27)
) STRICT;
-- 16
CREATE TABLE market_days (
  date TEXT PRIMARY KEY CHECK (length(date) = 10),
  year INTEGER NOT NULL REFERENCES market_calendar_years (year),
  is_open INTEGER NOT NULL CHECK (is_open IN (0,1)),
  kind TEXT NOT NULL CHECK (kind IN ('normal','late_open','early_close','special','weekend','holiday','year_end_closed','manual_closed')),
  open_time TEXT CHECK (length(open_time) = 5),
  close_time TEXT CHECK (length(close_time) = 5),
  note TEXT,
  source TEXT NOT NULL CHECK (source IN ('seed','operator')),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  updated_by TEXT NOT NULL,
  CHECK (year = CAST(substr(date, 1, 4) AS INTEGER)),
  CHECK (is_open = (kind IN ('normal','late_open','early_close','special'))),
  CHECK ((is_open = 1 AND open_time IS NOT NULL AND close_time IS NOT NULL AND open_time < close_time)
      OR (is_open = 0 AND open_time IS NULL AND close_time IS NULL))
) STRICT, WITHOUT ROWID;
CREATE INDEX ix_market_days_year ON market_days (year, date);
-- 17
CREATE TABLE fee_schedules (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('sim','mock','prod')),
  instrument_class TEXT NOT NULL CHECK (instrument_class IN ('STOCK','ETF','ETN')),
  side TEXT CHECK (side IN ('BUY','SELL')),
  rate TEXT NOT NULL,
  rounding TEXT NOT NULL CHECK (rounding IN ('floor','round','ceil')),
  round_unit INTEGER NOT NULL CHECK (round_unit >= 1),
  min_fee_krw INTEGER NOT NULL CHECK (min_fee_krw >= 0),
  effective_from TEXT NOT NULL CHECK (length(effective_from) = 10),
  effective_to TEXT CHECK (length(effective_to) = 10),
  source TEXT NOT NULL CHECK (source IN ('seed','operator','calibrated')),
  confidence TEXT NOT NULL CHECK (confidence IN ('verified','recall','measured','expired')),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  CHECK (effective_to >= effective_from)
) STRICT;
CREATE UNIQUE INDEX ux_fee_schedules_key ON fee_schedules (env, instrument_class, coalesce(side, '*'), effective_from, source);
-- 18
CREATE TABLE tax_schedules (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('sim','mock','prod')),
  market TEXT NOT NULL CHECK (market IN ('KOSPI','KOSDAQ')),
  instrument_class TEXT NOT NULL CHECK (instrument_class IN ('STOCK','ETF','ETN')),
  rate TEXT NOT NULL,
  round_unit INTEGER NOT NULL CHECK (round_unit >= 1),
  effective_from TEXT NOT NULL CHECK (length(effective_from) = 10),
  effective_to TEXT NOT NULL CHECK (length(effective_to) = 10),
  source TEXT NOT NULL CHECK (source IN ('seed','operator','calibrated')),
  confidence TEXT NOT NULL CHECK (confidence IN ('verified','recall','measured','expired')),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  CHECK (effective_to >= effective_from)
) STRICT;
CREATE UNIQUE INDEX ux_tax_schedules_key ON tax_schedules (env, market, instrument_class, effective_from);
-- 19
CREATE TABLE watchlist_entries (
  symbol TEXT PRIMARY KEY REFERENCES instruments (symbol),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  rank INTEGER NOT NULL CHECK (rank >= 1),
  role TEXT NOT NULL,
  adv_krw INTEGER,
  note TEXT
) STRICT;
-- 20
CREATE TABLE symbol_blocks (
  id INTEGER PRIMARY KEY,
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  reason TEXT NOT NULL,
  scope TEXT NOT NULL CHECK (scope IN ('ALL','ENTRY')),
  ref_order_id INTEGER,
  note TEXT,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  expires_at TEXT CHECK (length(expires_at) = 27),
  cleared_at TEXT CHECK (length(cleared_at) = 27),
  cleared_by TEXT
) STRICT;
CREATE UNIQUE INDEX ux_symbol_blocks_active ON symbol_blocks (symbol, reason) WHERE cleared_at IS NULL;
-- 21
CREATE TABLE prompt_versions (
  version TEXT PRIMARY KEY,
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  text TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
-- 22
CREATE TABLE agent_runs (
  run_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('cycle','manual')),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  slot TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('RUNNING','WAITING_APPROVAL','DONE','FAILED','SKIPPED','ABANDONED')),
  skip_reason TEXT,
  snapshot_id TEXT,
  decision_id TEXT,
  outcome TEXT,
  model_name TEXT,
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT CHECK (length(finished_at) = 27),
  timings_json TEXT NOT NULL CHECK (json_valid(timings_json)),
  errors_json TEXT NOT NULL CHECK (json_valid(errors_json)),
  CHECK ((status = 'SKIPPED') = (skip_reason IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_agent_runs_slot ON agent_runs (trade_date, kind, slot);
CREATE INDEX ix_agent_runs_open ON agent_runs (run_id) WHERE status IN ('RUNNING','WAITING_APPROVAL');
-- 23
CREATE TABLE context_snapshots (
  snapshot_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES agent_runs (run_id),
  token TEXT NOT NULL,
  as_of TEXT NOT NULL CHECK (length(as_of) = 27),
  feature_version TEXT NOT NULL,
  context_json TEXT NOT NULL CHECK (json_valid(context_json)),
  rendered_text TEXT NOT NULL,
  token_estimate INTEGER NOT NULL CHECK (token_estimate >= 0),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_context_snapshots_run ON context_snapshots (run_id);
-- 24
CREATE TABLE decisions (
  decision_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES agent_runs (run_id),
  snapshot_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('OK','HOLD_FALLBACK')),
  fallback_reason TEXT,
  model_name TEXT NOT NULL,
  market_view TEXT,
  data_quality TEXT,
  summary_ko TEXT NOT NULL,
  no_entry_reason_ko TEXT,
  valid_until TEXT NOT NULL CHECK (length(valid_until) = 27),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  CHECK ((status = 'HOLD_FALLBACK') = (fallback_reason IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_decisions_run ON decisions (run_id);
-- 25
CREATE TABLE decision_items (
  item_id TEXT PRIMARY KEY,
  decision_id TEXT NOT NULL REFERENCES decisions (decision_id),
  kind TEXT NOT NULL CHECK (kind IN ('E','H')),
  slot TEXT NOT NULL,
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  name TEXT,
  action TEXT NOT NULL CHECK (action IN ('ENTER','HOLD','TIGHTEN_STOP','REDUCE_HALF','EXIT')),
  result TEXT NOT NULL CHECK (result IN ('ACCEPTED','CLAMPED','REJECTED','IMPLICIT')),
  reject_reason TEXT,
  conviction TEXT,
  size_bucket TEXT,
  entry_style TEXT,
  stop_loss_pct TEXT,
  take_profit_pct TEXT,
  expected_move_pct TEXT,
  new_stop_loss_pct TEXT,
  max_hold_days INTEGER,
  text_ko TEXT,
  invalidation_ko TEXT,
  evidence_json TEXT NOT NULL CHECK (json_valid(evidence_json)),
  ref_price INTEGER CHECK (ref_price > 0),
  raw_json TEXT CHECK (json_valid(raw_json)),
  intent_id TEXT,
  CHECK ((kind = 'E') = (action = 'ENTER')),
  CHECK ((result = 'REJECTED') = (reject_reason IS NOT NULL))
) STRICT;
CREATE INDEX ix_decision_items_decision ON decision_items (decision_id);
CREATE INDEX ix_decision_items_symbol ON decision_items (symbol);
-- 26
CREATE TABLE llm_calls (
  id INTEGER PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES agent_runs (run_id),
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  model_served TEXT,
  status TEXT NOT NULL,
  stop_reason TEXT,
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  input_tokens INTEGER NOT NULL CHECK (input_tokens >= 0),
  output_tokens INTEGER NOT NULL CHECK (output_tokens >= 0),
  cache_read_tokens INTEGER NOT NULL CHECK (cache_read_tokens >= 0),
  cache_write_tokens INTEGER NOT NULL CHECK (cache_write_tokens >= 0),
  cost_usd_micros INTEGER NOT NULL CHECK (cost_usd_micros >= 0),
  latency_ms INTEGER NOT NULL CHECK (latency_ms >= 0),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT NOT NULL CHECK (length(finished_at) = 27),
  http_status INTEGER,
  request_id TEXT,
  error_code TEXT,
  error_text TEXT,
  prompt_version TEXT NOT NULL REFERENCES prompt_versions (version),
  schema_version TEXT NOT NULL,
  request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
  user_text TEXT NOT NULL,
  response_text TEXT
) STRICT;
CREATE INDEX ix_llm_calls_run ON llm_calls (run_id, id);
-- 27
CREATE TABLE decision_outcomes (
  id INTEGER PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES decision_items (item_id),
  horizon TEXT NOT NULL CHECK (horizon IN ('15m','60m','close','1d','3d')),
  ref_price INTEGER NOT NULL CHECK (ref_price > 0),
  price INTEGER NOT NULL CHECK (price > 0),
  ret_pct TEXT NOT NULL,
  net_ret_pct TEXT NOT NULL,
  labelled_at TEXT NOT NULL CHECK (length(labelled_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_decision_outcomes_key ON decision_outcomes (item_id, horizon);
-- 28
CREATE TABLE daily_reports (
  trade_date TEXT PRIMARY KEY CHECK (length(trade_date) = 10),
  blocks_json TEXT NOT NULL CHECK (json_valid(blocks_json)),
  generated_at TEXT NOT NULL CHECK (length(generated_at) = 27)
) STRICT;
-- 29
CREATE TABLE order_intents (
  intent_id TEXT PRIMARY KEY,
  source TEXT NOT NULL CHECK (source IN ('AGENT','STOP','MANUAL','EOD','RECOVERY')),
  purpose TEXT NOT NULL CHECK (purpose IN ('ENTRY','EXIT_DISCRETIONARY','EXIT_PROTECTIVE','EXIT_MANUAL','EXIT_EOD')),
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  state TEXT NOT NULL CHECK (state IN ('RISK_REJECTED','AWAITING_APPROVAL','APPROVED','DENIED','EXPIRED','CANCELED','SHADOWED','SUBMITTING','DONE')),
  result TEXT CHECK (result IN ('FILLED','PARTIALLY_FILLED','UNFILLED','BROKER_REJECTED','NOT_SENT')),
  state_reason TEXT,
  requested_qty INTEGER CHECK (requested_qty > 0),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  size_bucket TEXT,
  conviction TEXT,
  stop_loss_pct TEXT,
  take_profit_pct TEXT,
  expected_move_pct TEXT,
  max_hold_days INTEGER CHECK (max_hold_days >= 0),
  price_style TEXT NOT NULL CHECK (price_style IN ('MARKETABLE_LIMIT','PASSIVE_LIMIT','EXIT_NORMAL','EXIT_URGENT')),
  price_policy_json TEXT CHECK (json_valid(price_policy_json)),
  ref_price INTEGER CHECK (ref_price > 0),
  reserved_cash_krw INTEGER NOT NULL,
  reserved_qty INTEGER NOT NULL,
  requires_approval INTEGER NOT NULL CHECK (requires_approval IN (0,1)),
  valid_until TEXT NOT NULL CHECK (length(valid_until) = 27),
  run_id TEXT,
  decision_item_id TEXT,
  position_id TEXT,
  rationale_ko TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (reserved_cash_krw >= 0 AND reserved_qty >= 0),
  CHECK ((purpose = 'ENTRY') = (side = 'BUY')),
  CHECK ((state = 'DONE') = (result IS NOT NULL)),
  CHECK (side = 'SELL' OR reserved_qty = 0),
  CHECK (side = 'BUY' OR reserved_cash_krw = 0),
  CHECK (state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING') OR (reserved_cash_krw = 0 AND reserved_qty = 0))
) STRICT;
CREATE INDEX ix_order_intents_open ON order_intents (valid_until) WHERE state IN ('AWAITING_APPROVAL','APPROVED','SUBMITTING');
CREATE INDEX ix_order_intents_run ON order_intents (run_id) WHERE run_id IS NOT NULL;
-- 30
CREATE TABLE risk_verdicts (
  id INTEGER PRIMARY KEY,
  intent_id TEXT NOT NULL REFERENCES order_intents (intent_id),
  stage TEXT NOT NULL CHECK (stage IN ('GATE','PRESUBMIT')),
  seq INTEGER NOT NULL CHECK (seq >= 1),
  decision TEXT NOT NULL CHECK (decision IN ('APPROVE','APPROVE_REDUCED','REJECT')),
  reason_code TEXT,
  rules_json TEXT NOT NULL CHECK (json_valid(rules_json)),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  price_policy_json TEXT CHECK (json_valid(price_policy_json)),
  size_binding TEXT,
  requires_approval INTEGER NOT NULL CHECK (requires_approval IN (0,1)),
  stop_loss_pct TEXT,
  take_profit_pct TEXT,
  cost_pct TEXT,
  est_cost_krw INTEGER CHECK (est_cost_krw >= 0),
  halt_reason TEXT,
  evaluated_at TEXT NOT NULL CHECK (length(evaluated_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_risk_verdicts_key ON risk_verdicts (intent_id, stage, seq);
-- 31
CREATE TABLE approvals (
  approval_no INTEGER PRIMARY KEY,
  approval_id TEXT NOT NULL,
  intent_id TEXT NOT NULL REFERENCES order_intents (intent_id),
  run_id TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending','approved','denied','expired','canceled')),
  nonce TEXT NOT NULL,
  summary_ko TEXT NOT NULL,
  est_cost_krw INTEGER NOT NULL CHECK (est_cost_krw >= 0),
  requested_at TEXT NOT NULL CHECK (length(requested_at) = 27),
  expires_at TEXT NOT NULL CHECK (length(expires_at) = 27),
  resolved_at TEXT CHECK (length(resolved_at) = 27),
  resolved_by TEXT,
  note TEXT,
  CHECK (expires_at > requested_at),
  CHECK ((status = 'pending') = (resolved_at IS NULL))
) STRICT;
CREATE UNIQUE INDEX ux_approvals_id ON approvals (approval_id);
CREATE UNIQUE INDEX ux_approvals_intent ON approvals (intent_id);
CREATE INDEX ix_approvals_pending ON approvals (approval_no) WHERE status = 'pending';
-- 32
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  client_key TEXT NOT NULL,
  intent_id TEXT NOT NULL REFERENCES order_intents (intent_id),
  seq INTEGER NOT NULL CHECK (seq >= 1),
  replaces_order_id INTEGER REFERENCES orders (id),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  order_type TEXT NOT NULL CHECK (order_type IN ('LIMIT','MARKET')),
  qty INTEGER NOT NULL CHECK (qty > 0),
  limit_price INTEGER CHECK (limit_price > 0),
  purpose TEXT NOT NULL CHECK (purpose IN ('ENTRY','EXIT_DISCRETIONARY','EXIT_PROTECTIVE','EXIT_MANUAL','EXIT_EOD')),
  state TEXT NOT NULL CHECK (state IN ('PENDING_SUBMIT','SUBMITTING','SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING','UNKNOWN','FILLED','CANCELED','REJECTED','EXPIRED','NOT_SENT')),
  state_reason TEXT,
  reject_code TEXT,
  attribution TEXT CHECK (attribution IN ('certain','adopted','ambiguous','late_adopted')),
  needs_operator INTEGER NOT NULL CHECK (needs_operator IN (0,1)),
  broker_order_no TEXT,
  hint_order_no TEXT,
  filled_qty INTEGER NOT NULL CHECK (filled_qty >= 0),
  filled_amount_krw INTEGER NOT NULL CHECK (filled_amount_krw >= 0),
  canceled_qty INTEGER NOT NULL CHECK (canceled_qty >= 0),
  fee_krw INTEGER NOT NULL CHECK (fee_krw >= 0),
  tax_krw INTEGER NOT NULL CHECK (tax_krw >= 0),
  fee_tax_source TEXT NOT NULL CHECK (fee_tax_source IN ('estimated','broker','missing')),
  not_sent_resends INTEGER NOT NULL CHECK (not_sent_resends IN (0,1)),
  reauth_resend_used INTEGER NOT NULL CHECK (reauth_resend_used IN (0,1)),
  reprice_count INTEGER NOT NULL CHECK (reprice_count >= 0),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  sent_at TEXT CHECK (length(sent_at) = 27),
  acked_at TEXT CHECK (length(acked_at) = 27),
  closed_at TEXT CHECK (length(closed_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (filled_qty + canceled_qty <= qty),
  CHECK ((purpose = 'ENTRY') = (side = 'BUY')),
  CHECK ((order_type = 'LIMIT') = (limit_price IS NOT NULL)),
  CHECK (NOT (side = 'BUY' AND order_type = 'MARKET')),
  CHECK (state <> 'FILLED' OR filled_qty = qty),
  CHECK (state <> 'CANCELED' OR filled_qty + canceled_qty = qty),
  CHECK (state <> 'PENDING_SUBMIT' OR (broker_order_no IS NULL AND filled_qty = 0)),
  CHECK (filled_qty > 0 OR filled_amount_krw = 0)
) STRICT;
CREATE UNIQUE INDEX ux_orders_client_key ON orders (client_key);
CREATE UNIQUE INDEX ux_orders_broker_no ON orders (trade_date, broker_order_no) WHERE broker_order_no IS NOT NULL;
CREATE UNIQUE INDEX ux_orders_one_live_per_symbol ON orders (symbol)
  WHERE state IN ('PENDING_SUBMIT','SUBMITTING','SUBMITTED','PARTIALLY_FILLED','CANCEL_PENDING','UNKNOWN');
CREATE INDEX ix_orders_intent ON orders (intent_id, seq);
CREATE INDEX ix_orders_symbol ON orders (symbol, id);
CREATE INDEX ix_orders_day ON orders (trade_date, id);
-- 33
CREATE TABLE order_actions (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders (id),
  action TEXT NOT NULL CHECK (action IN ('CANCEL')),
  attempt INTEGER NOT NULL CHECK (attempt BETWEEN 1 AND 3),
  reason TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('PENDING','SENDING','ACKED','REJECTED','UNKNOWN','NOT_SENT','CONFIRMED','MOOT')),
  broker_order_no TEXT,
  result_code TEXT,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  sent_at TEXT CHECK (length(sent_at) = 27),
  closed_at TEXT CHECK (length(closed_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_order_actions_attempt ON order_actions (order_id, attempt);
-- 34
CREATE TABLE fills (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders (id),
  kind TEXT NOT NULL CHECK (kind IN ('EXEC','ADJ')),
  cum_qty_after INTEGER NOT NULL CHECK (cum_qty_after >= 0),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  price INTEGER CHECK (price > 0),
  amount_krw INTEGER NOT NULL,
  broker_exec_no TEXT,
  source TEXT NOT NULL CHECK (source IN ('ws','rest','recovery','rest_trueup','eod_audit')),
  price_estimated INTEGER NOT NULL CHECK (price_estimated IN (0,1)),
  fee_krw INTEGER NOT NULL,
  tax_krw INTEGER NOT NULL,
  fee_tax_source TEXT NOT NULL CHECK (fee_tax_source IN ('estimated','broker','missing')),
  realized_pnl_krw INTEGER,
  executed_at TEXT NOT NULL CHECK (length(executed_at) = 27),
  recorded_at TEXT NOT NULL CHECK (length(recorded_at) = 27),
  CHECK ((kind = 'EXEC' AND qty > 0 AND price IS NOT NULL AND cum_qty_after >= qty
          AND amount_krw >= 0 AND fee_krw >= 0 AND tax_krw >= 0)
      OR (kind = 'ADJ' AND qty = 0))
) STRICT;
CREATE UNIQUE INDEX ux_fills_cum ON fills (order_id, cum_qty_after) WHERE kind = 'EXEC';
CREATE UNIQUE INDEX ux_fills_exec_no ON fills (order_id, broker_exec_no) WHERE broker_exec_no IS NOT NULL;
CREATE UNIQUE INDEX ux_fills_adj ON fills (order_id) WHERE kind = 'ADJ';
CREATE INDEX ix_fills_order ON fills (order_id, id);
-- 35
CREATE TABLE foreign_orders (
  id INTEGER PRIMARY KEY,
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  broker_order_no TEXT NOT NULL,
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  side TEXT CHECK (side IN ('BUY','SELL')),
  qty INTEGER NOT NULL CHECK (qty >= 0),
  price INTEGER CHECK (price > 0),
  filled_qty INTEGER NOT NULL CHECK (filled_qty >= 0),
  remaining_qty INTEGER NOT NULL CHECK (remaining_qty >= 0),
  status TEXT NOT NULL CHECK (status IN ('OPEN','CLOSED','ADOPTED')),
  suspected_duplicate INTEGER NOT NULL CHECK (suspected_duplicate IN (0,1)),
  adopted_order_id INTEGER,
  first_seen_at TEXT NOT NULL CHECK (length(first_seen_at) = 27),
  last_seen_at TEXT NOT NULL CHECK (length(last_seen_at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_foreign_orders_no ON foreign_orders (trade_date, broker_order_no);
-- 36
CREATE TABLE positions (
  symbol TEXT PRIMARY KEY CHECK (length(symbol) = 6),
  position_id TEXT NOT NULL,
  qty INTEGER NOT NULL CHECK (qty >= 0),
  cost_basis_krw INTEGER NOT NULL CHECK (cost_basis_krw >= 0),
  avg_cost TEXT NOT NULL,
  buy_fee_pool_krw INTEGER NOT NULL CHECK (buy_fee_pool_krw >= 0),
  realized_pnl_today_krw INTEGER NOT NULL,
  realized_trade_date TEXT CHECK (length(realized_trade_date) = 10),
  origin TEXT NOT NULL CHECK (origin IN ('AGENT','EXTERNAL')),
  broker_qty INTEGER CHECK (broker_qty >= 0),
  broker_sellable_qty INTEGER CHECK (broker_sellable_qty >= 0),
  broker_seen_at TEXT CHECK (length(broker_seen_at) = 27),
  opened_at TEXT CHECK (length(opened_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (qty > 0 OR (cost_basis_krw = 0 AND buy_fee_pool_krw = 0))
) STRICT;
-- 37
CREATE TABLE position_plans (
  position_id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL REFERENCES positions (symbol),
  state TEXT NOT NULL CHECK (state IN ('ACTIVE','EXITING','CLOSED')),
  plan_version INTEGER NOT NULL CHECK (plan_version >= 1),
  origin TEXT NOT NULL CHECK (origin IN ('decision','default','manual')),
  stop_price INTEGER NOT NULL CHECK (stop_price > 0),
  stop_kind TEXT NOT NULL CHECK (stop_kind IN ('initial','tightened','breakeven','trailing')),
  tp_price INTEGER CHECK (tp_price > 0),
  high_water INTEGER CHECK (high_water > 0),
  time_stop_date TEXT CHECK (length(time_stop_date) = 10),
  entry_cost_pct TEXT,
  thesis_ko TEXT,
  invalidation_ko TEXT,
  opened_at TEXT NOT NULL CHECK (length(opened_at) = 27),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27),
  CHECK (tp_price IS NULL OR tp_price > stop_price)
) STRICT;
CREATE INDEX ix_position_plans_live ON position_plans (symbol) WHERE state IN ('ACTIVE','EXITING');
-- 38
CREATE TABLE position_plan_events (
  id INTEGER PRIMARY KEY,
  source_key TEXT NOT NULL,
  position_id TEXT NOT NULL REFERENCES position_plans (position_id),
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  plan_version INTEGER NOT NULL CHECK (plan_version >= 1),
  kind TEXT NOT NULL,
  stop_price_before INTEGER CHECK (stop_price_before > 0),
  stop_price_after INTEGER CHECK (stop_price_after > 0),
  stop_kind TEXT,
  tp_price_after INTEGER CHECK (tp_price_after > 0),
  note_ko TEXT,
  at TEXT NOT NULL CHECK (length(at) = 27)
) STRICT;
CREATE UNIQUE INDEX ux_position_plan_events_key ON position_plan_events (source_key);
CREATE INDEX ix_position_plan_events_plan ON position_plan_events (position_id, id);
-- 39
CREATE TABLE account_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reconcile_id INTEGER REFERENCES reconcile_runs (id),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  broker_as_of TEXT NOT NULL CHECK (length(broker_as_of) = 27),
  deposit_krw INTEGER NOT NULL,
  orderable_krw INTEGER NOT NULL,
  orderable_cash_only_krw INTEGER NOT NULL,
  d2_estimated_krw INTEGER,
  unsettled_debt_krw INTEGER NOT NULL CHECK (unsettled_debt_krw >= 0),
  holdings_json TEXT NOT NULL CHECK (json_valid(holdings_json)),
  equity_krw INTEGER NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
CREATE INDEX ix_account_snapshots_day ON account_snapshots (trade_date, id);
-- 40
CREATE TABLE equity_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL CHECK (length(at) = 27),
  trade_date TEXT NOT NULL CHECK (length(trade_date) = 10),
  equity_krw INTEGER NOT NULL,
  cash_krw INTEGER NOT NULL,
  exposure_krw INTEGER NOT NULL CHECK (exposure_krw >= 0),
  realized_today_krw INTEGER NOT NULL,
  unrealized_krw INTEGER NOT NULL
) STRICT;
CREATE INDEX ix_equity_snapshots_at ON equity_snapshots (at);
CREATE INDEX ix_equity_snapshots_day ON equity_snapshots (trade_date, id);
CREATE INDEX ix_equity_snapshots_equity ON equity_snapshots (equity_krw);
-- 41
CREATE TABLE reconcile_runs (
  id INTEGER PRIMARY KEY,
  scope TEXT NOT NULL CHECK (scope IN ('ORDERS','POSITIONS','FULL','EOD')),
  trigger TEXT NOT NULL,
  outcome TEXT CHECK (outcome IN ('CLEAN','HEALED','BLOCKING','FAILED')),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT CHECK (length(finished_at) = 27),
  calls INTEGER NOT NULL CHECK (calls >= 0),
  diffs INTEGER NOT NULL CHECK (diffs >= 0),
  error TEXT,
  CHECK ((outcome IS NULL) = (finished_at IS NULL))
) STRICT;
CREATE INDEX ix_reconcile_runs_running ON reconcile_runs (id) WHERE outcome IS NULL;
-- 42
CREATE TABLE reconcile_diffs (
  id INTEGER PRIMARY KEY,
  reconcile_id INTEGER NOT NULL REFERENCES reconcile_runs (id),
  code TEXT NOT NULL,
  severity TEXT NOT NULL CHECK (severity IN ('info','warning','blocking')),
  symbol TEXT CHECK (length(symbol) = 6),
  order_id INTEGER,
  ledger_json TEXT CHECK (json_valid(ledger_json)),
  broker_json TEXT CHECK (json_valid(broker_json)),
  action TEXT CHECK (action IN ('healed','blocked','halted','recorded')),
  confirmed INTEGER NOT NULL CHECK (confirmed >= 1),
  created_at TEXT NOT NULL CHECK (length(created_at) = 27),
  resolved_at TEXT CHECK (length(resolved_at) = 27),
  resolved_by TEXT
) STRICT;
CREATE INDEX ix_reconcile_diffs_open ON reconcile_diffs (id) WHERE resolved_at IS NULL;
CREATE INDEX ix_reconcile_diffs_run ON reconcile_diffs (reconcile_id, id);
-- 43
CREATE TABLE ledger_adjustments (
  id INTEGER PRIMARY KEY,
  reconcile_id INTEGER REFERENCES reconcile_runs (id),
  kind TEXT NOT NULL CHECK (kind IN ('POSITION_QTY','AVG_COST','CASH','EXTERNAL_POSITION')),
  symbol TEXT CHECK (length(symbol) = 6),
  delta_qty INTEGER NOT NULL,
  delta_krw INTEGER NOT NULL,
  before_json TEXT CHECK (json_valid(before_json)),
  after_json TEXT CHECK (json_valid(after_json)),
  reason TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK (length(created_at) = 27)
) STRICT;
-- 44
CREATE TABLE daily_summaries (
  trade_date TEXT PRIMARY KEY CHECK (length(trade_date) = 10),
  start_equity_krw INTEGER NOT NULL,
  end_equity_krw INTEGER NOT NULL,
  realized_pnl_krw INTEGER NOT NULL,
  unrealized_pnl_krw INTEGER NOT NULL,
  fees_krw INTEGER NOT NULL CHECK (fees_krw >= 0),
  taxes_krw INTEGER NOT NULL CHECK (taxes_krw >= 0),
  turnover_krw INTEGER NOT NULL CHECK (turnover_krw >= 0),
  n_entries INTEGER NOT NULL CHECK (n_entries >= 0),
  n_exits INTEGER NOT NULL CHECK (n_exits >= 0),
  n_round_trips INTEGER NOT NULL CHECK (n_round_trips >= 0),
  n_wins INTEGER NOT NULL CHECK (n_wins >= 0),
  n_losses INTEGER NOT NULL CHECK (n_losses >= 0),
  max_drawdown_pct TEXT,
  llm_cost_usd_micros INTEGER NOT NULL CHECK (llm_cost_usd_micros >= 0),
  n_cycles INTEGER NOT NULL CHECK (n_cycles >= 0),
  n_llm_calls INTEGER NOT NULL CHECK (n_llm_calls >= 0),
  updated_at TEXT NOT NULL CHECK (length(updated_at) = 27)
) STRICT;
-- 45
CREATE TABLE quotes_latest (
  symbol TEXT PRIMARY KEY CHECK (length(symbol) = 6),
  price INTEGER NOT NULL CHECK (price > 0),
  prev_close INTEGER CHECK (prev_close > 0),
  change_pct TEXT,
  volume INTEGER CHECK (volume >= 0),
  turnover_krw INTEGER CHECK (turnover_krw >= 0),
  at TEXT NOT NULL CHECK (length(at) = 27),
  received_at TEXT NOT NULL CHECK (length(received_at) = 27),
  source TEXT NOT NULL CHECK (source IN ('ws','rest')),
  rev INTEGER NOT NULL CHECK (rev >= 0)
) STRICT, WITHOUT ROWID;
CREATE INDEX ix_quotes_latest_rev ON quotes_latest (rev);
-- 46
CREATE TABLE bars (
  symbol TEXT NOT NULL CHECK (length(symbol) = 6),
  interval TEXT NOT NULL CHECK (interval IN ('1m','1d')),
  start_at TEXT NOT NULL CHECK (length(start_at) = 27),
  open INTEGER NOT NULL CHECK (open > 0),
  high INTEGER NOT NULL CHECK (high > 0),
  low INTEGER NOT NULL CHECK (low > 0),
  close INTEGER NOT NULL CHECK (close > 0),
  volume INTEGER NOT NULL CHECK (volume >= 0),
  turnover_krw INTEGER CHECK (turnover_krw >= 0),
  complete INTEGER NOT NULL CHECK (complete IN (0,1)),
  PRIMARY KEY (symbol, interval, start_at),
  CHECK (low <= open AND open <= high AND low <= close AND close <= high)
) STRICT, WITHOUT ROWID;
CREATE INDEX ix_bars_prune ON bars (interval, start_at);
-- 47
CREATE TABLE broker_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL CHECK (length(at) = 27),
  api_id TEXT NOT NULL,
  lane TEXT NOT NULL CHECK (lane IN ('quote','account','order','auth')),
  order_id INTEGER,
  action_id INTEGER,
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  delivery TEXT NOT NULL CHECK (delivery IN ('NOT_SENT','AMBIGUOUS','RESPONDED')),
  http_status INTEGER,
  broker_code TEXT,
  error_kind TEXT,
  elapsed_ms INTEGER NOT NULL CHECK (elapsed_ms >= 0),
  request_json TEXT,
  response_text TEXT
) STRICT;
CREATE INDEX ix_broker_calls_order ON broker_calls (order_id, id) WHERE order_id IS NOT NULL;
CREATE INDEX ix_broker_calls_at ON broker_calls (at);
-- 48
CREATE TABLE ws_raw_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  received_at TEXT NOT NULL CHECK (length(received_at) = 27),
  conn_seq INTEGER NOT NULL CHECK (conn_seq >= 0),
  frame_type TEXT NOT NULL,
  item TEXT,
  order_id INTEGER,
  payload TEXT NOT NULL
) STRICT;
CREATE INDEX ix_ws_raw_events_at ON ws_raw_events (received_at);
-- 49
CREATE TABLE conformance_runs (
  id INTEGER PRIMARY KEY,
  env TEXT NOT NULL CHECK (env IN ('sim','mock','prod')),
  started_at TEXT NOT NULL CHECK (length(started_at) = 27),
  finished_at TEXT NOT NULL CHECK (length(finished_at) = 27),
  passed INTEGER NOT NULL CHECK (passed >= 0),
  failed INTEGER NOT NULL CHECK (failed >= 0),
  skipped INTEGER NOT NULL CHECK (skipped >= 0),
  artifact_id INTEGER
) STRICT;
-- 50
CREATE TABLE conformance_findings (
  id INTEGER PRIMARY KEY,
  conformance_id INTEGER NOT NULL REFERENCES conformance_runs (id),
  probe_id TEXT NOT NULL,
  passed INTEGER CHECK (passed IN (0,1)),
  detail TEXT,
  suggested_switch TEXT,
  suggested_value TEXT
) STRICT;
CREATE INDEX ix_conformance_findings_run ON conformance_findings (conformance_id, probe_id);

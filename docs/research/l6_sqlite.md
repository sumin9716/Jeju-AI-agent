# l6_sqlite — aiosqlite 0.22.1 / SQLite 3.55.0 / Python 3.13.18, verified by execution

Everything below was run on 2026-12-22 with `/home/user/Jeju-AI-agent/.venv/bin/python`
(aiosqlite 0.22.1, sqlite3 module linked against SQLite 3.55.0, pydantic 2.14.4, 4 vCPU sandbox VM, local disk).
Probe scripts live in `docs/research/l6_sqlite/` (list in section 15).
Statements marked **(recall)** come from memory and were not executed; **UNTESTED** means exactly that.
Latency and throughput figures are from this sandbox and will differ on the real VM; the error counts are the
point, not the milliseconds.

---

## 0. TL;DR — the recipe that produced zero "database is locked" in every run

1. One-time, by the migration step only: `PRAGMA journal_mode=WAL` (persistent in the file).
2. On **every** connection, in this order: `PRAGMA busy_timeout=5000` -> `PRAGMA synchronous=NORMAL` ->
   `PRAGMA foreign_keys=ON` (all three are per-connection and reset on reconnect).
3. Open with `aiosqlite.connect(path, isolation_level=None)` and send transaction SQL yourself.
4. Every write transaction starts with **`BEGIN IMMEDIATE`** (never plain `BEGIN`, never `autocommit=False`).
5. Per process: one write connection guarded by one `asyncio.Lock`, one separate read connection.
6. Never `await` network I/O (Kiwoom, Anthropic, Telegram) inside a write transaction.
7. Backup = `Connection.backup()` with the default `pages=0` on a dedicated connection, or `VACUUM INTO`. Never `cp`.
8. Always close connections (`async with` / `try/finally`): an unclosed aiosqlite connection hangs interpreter exit.

Measured effect (two or more processes hammering one file with no sleeps, 5 s per scenario, no retries):

| # | journal | busy_timeout | transaction start | errors | write tx ok |
|---|---|---|---|---|---|
| 01 | DELETE | 0 | `BEGIN` (deferred) | **26790** | 1885 |
| 02 | DELETE | 5000 | `BEGIN` (deferred) | **272** | 2512 |
| 03 | DELETE | 5000 | `BEGIN IMMEDIATE` | 0 | 2348 |
| 04 | WAL | 0 | `BEGIN` (deferred) | **3206** | 7335 |
| 05 | WAL | 0 | `BEGIN IMMEDIATE` | **6647** | 6701 |
| 06 | WAL | 5000 | `BEGIN` (deferred) | **3057** | 7289 |
| 07 | WAL | 5000 | Python legacy implicit (default `isolation_level=''`) | 0 (but see 4.3) | 6653 |
| 08 | WAL | 5000 | `autocommit=False` | **3695** | 7953 |
| 09 | WAL | 5000 | `BEGIN IMMEDIATE` (**recommended**) | **0** | 6752 |
| 10 | WAL | 5000 | `BEGIN IMMEDIATE`, `synchronous=FULL` | 0 | 4711 |
| 11 | WAL | 5000 | `BEGIN IMMEDIATE`, 4 processes | 0 | 8404 |
| 12 | WAL | 5000 | `BEGIN IMMEDIATE`, 6 writer processes | 0 | 8145 |
| 13 | WAL | 1000 | `BEGIN IMMEDIATE`, 6 writer processes | **11** | 7569 |
| 17 | WAL | 300 | `BEGIN IMMEDIATE`, 6 writer processes | **44** | 6492 |
| 18 | WAL | 300 | same as 17 + retry whole tx on SQLITE_BUSY (max 8) | 0 (42 retries) | 5787 |
| 14 | WAL | 5000 | `BEGIN IMMEDIATE`, paced (bot 10 ms, dash 20 ms, reader 5 ms) | 0 | 560 |
| 15 | WAL | 5000 | `BEGIN` (deferred), same pacing | **16** | 544 |
| 16 | DELETE | 5000 | `BEGIN IMMEDIATE`, same pacing | 0 | 478 |

Every scenario ended with `PRAGMA integrity_check = ok` and row counts equal to the acknowledged commits, so
"database is locked" never corrupted anything; it only loses the failed transaction.

---

## 1. aiosqlite 0.22.1 — API facts read from the installed source and exercised

Source: `/home/user/Jeju-AI-agent/.venv/lib/python3.13/site-packages/aiosqlite/{core,cursor,context}.py`.

```python
import aiosqlite
# re-exported from sqlite3: aiosqlite.Row, Error, DatabaseError, IntegrityError, OperationalError,
# ProgrammingError, NotSupportedError, Warning, register_adapter, register_converter, sqlite_version

aiosqlite.connect(database: str | Path, *, iter_chunk_size=64, loop=None, **kwargs) -> aiosqlite.Connection
#   **kwargs go straight to sqlite3.connect: timeout=, isolation_level=, autocommit=, uri=, detect_types=, ...
#   `await aiosqlite.connect(...)` or `async with aiosqlite.connect(...) as db:`
```

`Connection` (class `aiosqlite.core.Connection`; in 0.22 it is **not** a `threading.Thread` subclass any more — it
owns `self._thread`, a non-daemon thread started by the first `await`):

| member | notes |
|---|---|
| `execute(sql, parameters=None) -> Cursor` | awaitable **and** async context manager (`async with db.execute(...) as cur:` closes the cursor) |
| `execute_fetchall(sql, parameters=None)` | returns a `list` of rows, cursor is finished |
| `execute_insert(sql, parameters=None)` | returns the row of `SELECT last_insert_rowid()`, e.g. `(2,)` |
| `executemany(sql, parameters)`, `executescript(sql_script)` | |
| `commit()`, `rollback()`, `close()`, `cursor()` | coroutines |
| `interrupt()` | coroutine, aborts the running statement (`OperationalError: interrupted`) |
| `backup(target, *, pages=0, progress=None, name="main", sleep=0.250)` | target = aiosqlite or sqlite3 connection |
| `iterdump()` | async iterator of SQL text |
| `create_function(name, num_params, func, deterministic=False)`, `set_trace_callback`, `set_progress_handler`, `set_authorizer`, `enable_load_extension`, `load_extension` | coroutines |
| `in_transaction`, `total_changes`, `isolation_level` (settable), `row_factory` (settable), `text_factory` (settable) | plain properties, readable from the event-loop thread |

`Cursor`: `execute`, `executemany`, `executescript`, `fetchone`, `fetchmany(size=None)`, `fetchall`, `close`
(coroutines); `rowcount`, `lastrowid`, `arraysize`, `description`, `row_factory`, `connection` (properties);
`async for row in cursor` fetches in chunks of `iter_chunk_size`.

Executed facts (`p01_basics.py`, `p01b_unclosed_hang.py`):

- There is **no `autocommit` property** on `aiosqlite.Connection`. Pass `autocommit=` to `connect()`. Reading
  `db._conn.autocommit` from the event-loop thread raises
  `sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread`.
  (`in_transaction`, `total_changes`, `isolation_level` do work from the loop thread.)
- `cur.lastrowid` / `cur.rowcount` work; `INSERT ... RETURNING id, v` works (`(5, 'e')`).
- Named parameters work: `db.execute("... WHERE v = :v", {"v": "c"})`.
- After `close()`: `ValueError: no active connection`.
- One connection = one worker thread; all statements of that connection are executed strictly one after another.
- **Unclosed connection hangs the process at exit.** Cases run in child interpreters with a 6 s limit:

  | case | result |
  |---|---|
  | `db = await aiosqlite.connect(...)`, then an exception, no close | **HANG** |
  | connection kept in a global, `asyncio.run` returns, no close | **HANG** |
  | `raise SystemExit(3)` with an open connection | **HANG** |
  | `async with aiosqlite.connect(...)` + exception | exits normally |
  | `try: ... finally: await db.close()` | exits normally |
  | `conn = aiosqlite.connect(...); conn._thread.daemon = True; db = await conn` (private attribute) | exits, `ResourceWarning` |

  In Docker this shows up as a container that never stops after a crash until SIGKILL. Close in `finally`, and close
  the half-opened connection when a PRAGMA in your open routine fails (see `Database._open` in `repo.py`).
- `asyncio.wait_for(db.execute(slow), 0.01)` times out the *await* only: the statement kept running to completion
  (1,500,000 rows inserted) and the next query on that connection waited 0.297 s behind it. `await db.interrupt()`
  does abort it (`OperationalError: interrupted`, 0 rows).

---

## 2. PRAGMAs: defaults, persistence, order (`p01_basics.py`)

Defaults on a brand-new file through `aiosqlite.connect(path)`:

| pragma | default | persistent in file? |
|---|---|---|
| `journal_mode` | `delete` | **yes** (after `=WAL` a new connection reports `wal`) |
| `busy_timeout` | `5000` (comes from sqlite3's `timeout=5.0`; `connect(timeout=1.5)` -> 1500) | no |
| `synchronous` | `2` (FULL) | **no** — a new connection is back at 2 |
| `foreign_keys` | `0` (OFF) | **no** — a new connection is back at 0 |
| `wal_autocheckpoint` | 1000 pages | no |
| `page_size` 4096, `cache_size` -2000, `auto_vacuum` 0, `user_version` 0 | | |

Return values: `PRAGMA journal_mode=WAL` returns a row `('wal',)` — **check it**; `PRAGMA busy_timeout=7000`
returns `(7000,)`; `synchronous=` and `foreign_keys=` return nothing.

Pitfalls, all executed:

- A misspelt pragma is silently ignored: `PRAGMA foreign_key=ON` returned `[]` and `foreign_keys` stayed 0.
  Read the value back after setting it, at least in a start-up assertion.
- `PRAGMA foreign_keys=ON` inside a transaction is a silent no-op (`BEGIN; PRAGMA foreign_keys=ON;` -> still 0).
- `PRAGMA journal_mode=...` inside a transaction does not change anything (and raises
  `cannot change into wal mode from within a transaction` under `autocommit=False`).
- In WAL mode the files `x.db-wal` and `x.db-shm` exist next to `x.db` while any connection is open and disappear
  when the last connection closes cleanly. After SIGKILL they stay (`crash.db`, `crash.db-shm`, `crash.db-wal`)
  and are needed for recovery.
- FK violation: `sqlite3.IntegrityError: FOREIGN KEY constraint failed`, `e.sqlite_errorname ==
  'SQLITE_CONSTRAINT_FOREIGNKEY'`.

`synchronous`: NORMAL vs FULL in WAL under the same two-process load: 6752 vs 4711 write transactions in 5 s
(scenarios 09 / 10). A SIGKILLed writer lost nothing with NORMAL (section 12). Loss of the last commits on
power failure / kernel crash with NORMAL is documented SQLite behaviour **(recall, UNTESTED)**; the database stays
consistent either way. Since holdings are reconciled against the broker API every cycle, NORMAL is the reasonable
choice; choose FULL only if the last few ledger rows must survive a host crash.

---

## 3. Transaction control (`p02_transactions.py`)

Four modes exist in Python 3.13's sqlite3; aiosqlite passes them through.

| mode | how | behaviour observed |
|---|---|---|
| legacy implicit (default) | `connect(path)` -> `isolation_level == ''`, autocommit attr = `-1` (`sqlite3.LEGACY_TRANSACTION_CONTROL`) | implicit deferred `BEGIN` before the INSERT (`in_transaction`: after DDL False, after SELECT False, after INSERT True); `executescript()` commits first; `close()` without `commit()` **loses** the pending rows |
| legacy manual (**recommended**) | `connect(path, isolation_level=None)` | no implicit BEGIN: every statement autocommits unless you send `BEGIN IMMEDIATE`; `await db.commit()` / `rollback()` do work on an explicit transaction; `executescript()` **commits an open explicit transaction first** |
| `autocommit=True` | `connect(path, autocommit=True)` | like manual, but `db.commit()` and `db.rollback()` are **silent no-ops** even after an explicit `BEGIN` (transaction stayed open, other connection saw 0 rows) — you must `execute("COMMIT")`; `executescript()` does **not** commit an open transaction; `close()` with an open explicit tx rolls it back |
| `autocommit=False` | `connect(path, autocommit=False)` | always inside a transaction (`in_transaction` is True right after connect and right after `commit()`); `PRAGMA journal_mode=WAL` -> `OperationalError: cannot change into wal mode from within a transaction`; `PRAGMA foreign_keys=ON` silently ignored; explicit `BEGIN IMMEDIATE` -> `cannot start a transaction within a transaction`; `close()` rolls back |

### 3.1 Why `BEGIN IMMEDIATE`

Two connections, WAL, `busy_timeout=2000`:

```
a: BEGIN; SELECT ...            # deferred: takes a read snapshot
b: INSERT ...                   # commits
a: INSERT ...  -> OperationalError: database is locked | SQLITE_BUSY_SNAPSHOT (517) after 0.000 s
```
The busy timeout is **not** honoured for a read-to-write upgrade: the error is immediate. With `BEGIN IMMEDIATE`
the same contention waited (0.531 s in the probe) and succeeded; when the other writer held the lock longer than
`busy_timeout` (300 ms) it failed after 0.302 s with plain `SQLITE_BUSY`. A reader was not blocked by the open
write transaction (0.9 ms).

`autocommit=False` is the same trap in disguise: after each `commit()` a new deferred transaction is open, so the
first SELECT pins a snapshot and the next write can fail with `SQLITE_BUSY_SNAPSHOT` (scenario 08: 3695 errors).

### 3.2 One connection has exactly one transaction — asyncio tasks interleave inside it

Executed on one shared connection:

- task A: `BEGIN IMMEDIATE; INSERT a; await asyncio.sleep(0.05); ROLLBACK` — task B inserted in between;
  result `rows == []`: **B's insert was rolled back by A**.
- two tasks both doing `BEGIN IMMEDIATE` -> `['ok', 'OperationalError: cannot start a transaction within a transaction']`.
- with one `asyncio.Lock` around the whole transaction -> `['ok', 'ok', 'ok', 'ok']`.

### 3.3 Cancellation

- Naive `BEGIN IMMEDIATE ... await ... COMMIT` cancelled in the middle: `in_transaction` stayed True, i.e. the
  write lock is held until someone rolls back — every other process then times out.
- `except BaseException: await asyncio.shield(db.execute("ROLLBACK")); raise` -> `in_transaction == False`, 0 rows.

### 3.4 The transaction helper that was used in all zero-error runs (from `repo.py`, executed by p09/p11)

```python
@asynccontextmanager
async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
    assert self._w is not None, "Database not open"
    async with self._lock:                       # asyncio.Lock: one transaction at a time per connection
        await self._w.execute("BEGIN IMMEDIATE")
        try:
            yield self._w
            await self._w.execute("COMMIT")
        except BaseException:
            if self._w.in_transaction:
                await asyncio.shield(self._w.execute("ROLLBACK"))
            raise
```
Verified: 200 concurrent tasks -> 200 rows; duplicate key inside the block -> earlier UPDATE of the same block
rolled back; task cancelled inside the block -> rolled back and the lock released (next transaction ran).

Also available and executed: `SAVEPOINT sp1` / `ROLLBACK TO sp1` / `RELEASE sp1` inside a transaction.

---

## 4. Two processes on one file — stress probe (`p03_stress.py`, results in `p03_output.txt`, `p03_output_extra.txt`, `p03_results*.json`)

Setup: each process is its own interpreter with its own aiosqlite connection. `bot` = write transactions shaped
like the real thing (`BEGIN`; `SELECT max(seq)`; insert order; insert 2 events; upsert balance; `COMMIT`);
`dash` = alternating 4 read queries and one small write transaction; `reader` = reads only. No sleeps unless
"paced". Errors are counted, the transaction is rolled back, no retry. Table in section 0.

### 4.1 What the errors were

- Rollback journal (`DELETE`), no timeout: readers fail too (8868 `R SQLITE_BUSY`), writers fail massively.
- WAL removes **all reader errors** in every scenario — a reader never got "database is locked" in WAL.
- WAL + deferred `BEGIN` keeps failing regardless of `busy_timeout` (06: 3057 errors with 5 s), in two flavours:
  `SQLITE_BUSY_SNAPSHOT` (someone committed after my snapshot) and plain `SQLITE_BUSY` (someone holds the write
  lock at the moment of my upgrade). Both return immediately; the timeout is not applied. Even at realistic pacing
  (scenario 15) 16 of 560 transactions failed.
- WAL + `BEGIN IMMEDIATE` + `busy_timeout=0` fails whenever the lock is taken (05: 6647).
- WAL + `BEGIN IMMEDIATE` + `busy_timeout=5000`: **0 errors** with 2, 4 and 6 processes (scenarios 09, 11, 12, each run twice).

### 4.2 Lock hand-over is not fair — size `busy_timeout` for that

The waiting side polls with back-off; a process that re-takes the lock in a tight loop starves the others.
Measured with `BEGIN IMMEDIATE` + 5 s timeout, hammering:

- 2 processes: the dashboard's worst write wait was 2034 ms and it completed only 46 writes in 5 s
  (p50 was still 0.96 ms).
- 6 writers: worst single transaction 4337 ms (close to the 5 s limit); with a 1 s timeout 11 transactions
  failed, with 0.3 s 44 failed.
- Realistic pacing (bot every 10 ms, dashboard every 20 ms, reader every 5 ms): worst write 6.6 ms, 0 errors.

Conclusions: keep `busy_timeout` at 5000 ms or more, keep write transactions short, yield between them
(the real bot does), and wrap writes that must not be lost (fills, order state) in a retry of the **whole**
transaction on `SQLITE_BUSY` — scenario 18: same hostile load as 17, 42 retries, 0 lost transactions:

```python
# verbatim from p03_stress.py (worker loop); write_tx = BEGIN IMMEDIATE ... COMMIT, rollback = ROLLBACK if in_transaction
for attempt in range(cfg.get("retries", 0) + 1):
    try:
        await write_tx(db, cfg, cfg["src"], i)
        break
    except sqlite3.OperationalError as e:
        if (e.sqlite_errorcode & 0xFF) != sqlite3.SQLITE_BUSY or attempt == cfg.get("retries", 0):
            raise
        await rollback(db, cfg)
        res["retried"] = res.get("retried", 0) + 1
        await asyncio.sleep(0.01 * (attempt + 1))
```
Match on `e.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY` (5); the extended code 517 is
`sqlite3.SQLITE_BUSY_SNAPSHOT`. The message is "database is locked" for both.

### 4.3 Why "Python legacy implicit" (scenario 07) showed 0 errors and is still the wrong choice

In legacy mode the SELECT before the INSERT runs outside any transaction, and the implicit `BEGIN` is immediately
followed by a write, which does wait for the lock. So nothing fails — but the read and the write are **not** in
one transaction (read-modify-write is racy), `executescript` commits behind your back, and forgetting `commit()`
loses data at `close()`. Use explicit `BEGIN IMMEDIATE`.

### 4.4 Rollback journal with IMMEDIATE also reaches 0 errors, but slower

Scenario 16 vs 14 (same pacing): write p50 2.46 ms vs 0.98 ms, reader max 34 ms vs 5 ms. Under hammering, readers in
rollback-journal mode wait for writers: read batch p99 130 ms / max 246 ms (scenario 02) against p99 2.6 ms /
max 5 ms in WAL (scenario 06). WAL is the right mode.

### 4.5 End-to-end run of the recommended code (`p11_final_stress.py`, 3 runs)

`migrate.py` creates the DB; process "bot" = 4 asyncio tasks placing orders and applying fills through
`Database.transaction()` with no sleeps; process "dashboard" = 3 reader tasks (keyset page, open orders, a
two-query snapshot that asserts `sum(orders.filled_qty) == sum(fills.qty)`), one task writing a "command" every
50 ms, and once per second an online backup (+ integrity check of the copy) and `PRAGMA wal_checkpoint(TRUNCATE)`
on a dedicated connection. Result each time: **TOTAL ERRORS: 0**, no inconsistent snapshot, no bad backup,
`integrity_check ok`, `foreign_key_check []`, WAL 0 MB at the end (e.g. 2392 orders + 4784 fills in 6 s, bot max
transaction 45.7 ms, dashboard command max 432.9 ms, reads max 14.8 ms).

---

## 5. Start-up race when several processes open a fresh DB together (`p03b_startup_race.py`)

8 processes started at the same instant on a non-existent file, each doing "set WAL, create schema, insert":

| variant | rounds with errors | what failed |
|---|---|---|
| `timeout=0` | 25 / 25 | `PRAGMA journal_mode=WAL` -> SQLITE_BUSY (167x) |
| 10 s timeout, schema in deferred `BEGIN` | 17 / 25 | `CREATE TABLE` -> SQLITE_BUSY / SQLITE_BUSY_SNAPSHOT |
| 10 s timeout, schema in `BEGIN IMMEDIATE` | 2 / 25 | **`PRAGMA journal_mode=WAL` -> SQLITE_BUSY (13x) despite the 10 s timeout** |
| same + retry loop around the journal_mode pragma | 0 / 40 | 8 retries were needed |
| file already in WAL mode (normal restart) | 0 / 40 | nothing |

So the switch of a fresh file to WAL does not reliably wait. Either (a) let exactly one step create/migrate the
database before the other processes start (compose: migrate service -> bot and dashboard), or (b) retry that pragma
(`_set_wal` in `migrate.py`), and in the other processes only *check* `PRAGMA journal_mode == 'wal'`
(`Database._open` in `repo.py` does that and refuses to run otherwise).

---

## 6. Datetime and Decimal storage (`p04_types.py`)

### 6.1 Timestamps: fixed-width UTC text

```python
UTC = timezone.utc
def to_db_ts(dt: datetime) -> str:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("naive datetime refused")
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")     # always 27 chars

def from_db_ts(s: str) -> datetime:
    return datetime.fromisoformat(s)                                 # 3.11+: accepts the trailing 'Z'
```
`2026-12-22T09:00:00.123456+09:00` -> `'2026-12-22T00:00:00.123456Z'` -> equal aware datetime (tz UTC);
whole seconds give `...00.000000Z`.

Why fixed width matters — `ORDER BY ts` on mixed formats returned this (true order is A..F):

```
E t+2.0s  2026-12-22 00:00:02            <- space sorts before 'T'
A t+0.0s  2026-12-22T00:00:00+00:00
B t+0.5s  2026-12-22T00:00:00.500000+00:00
D t+1.5s  2026-12-22T00:00:01.500000Z
C t+1.0s  2026-12-22T00:00:01Z           <- 'Z' sorts after '.', so 1.0 s lands after 1.5 s
F t+3.0s  2026-12-22T09:00:03+09:00      <- local offset text sorts by wall clock
```
Formats that break ordering: `datetime.isoformat()` (drops `.ffffff` when it is zero), Pydantic's default JSON
datetime (`...:01Z`), SQLite `CURRENT_TIMESTAMP` (space separator, seconds), any non-UTC offset, and millisecond
text mixed with microsecond text (`'…00.123Z' < '…00.123456Z'` is **0**).

Other executed facts:

- Passing `datetime` / `date` objects as parameters still works but emits `DeprecationWarning: The default datetime
  adapter is deprecated as of Python 3.12` and stores `'2026-12-22 09:00:00.500000+09:00'` (space, local offset).
  Convert explicitly; do not rely on adapters.
- `Decimal`, `dict`, `list` parameters -> `ProgrammingError: Error binding parameter N: type '...' is not supported`.
  `bool` is stored as integer 1/0. `2**63` -> `OverflowError: Python int too large to convert to SQLite INTEGER`.
- SQLite date functions accept the stored format: `unixepoch(ts)` = 1797953400, `date(ts)`, `date(ts, '+9 hours')`
  (KST date), `strftime('%H:%M', ts, '+9 hours')`, `julianday(a) - julianday(b)`. They only keep **milliseconds**
  (`unixepoch(ts, 'subsec')` = ...400.123 for .123456).
- `strftime('%Y-%m-%dT%H:%M:%fZ', 'now')` yields 24 characters (ms). Do not use SQL-side "now" defaults in tables
  whose other rows come from Python (27 chars); generate all timestamps in Python.
- KST trading date as a generated column + index, and a format guard, both executed:

```sql
ts TEXT NOT NULL CHECK (length(ts) = 27 AND ts LIKE '____-__-__T__:__:__.______Z' AND julianday(ts) IS NOT NULL),
trade_date TEXT GENERATED ALWAYS AS (date(ts, '+9 hours')) VIRTUAL,
...
CREATE INDEX ix_fills_trade_date ON fills(trade_date, id);
-- 2026-12-21T15:00:01.000000Z -> trade_date 2026-12-22;  plan: SEARCH fills USING INDEX ix_fills_trade_date (trade_date=?)
-- rejected: '2026-12-22 09:00:00', '2026-12-22T09:00:00Z', '2026-13-45T09:00:00.000000Z', '...+09:00'
```

### 6.2 Money: INTEGER KRW; rates and averages: TEXT decimal; never REAL

| stored as | `sum()` of 0.1 + 0.2 + 70000.35 |
|---|---|
| `REAL` | 70000.65000000001 |
| `TEXT` decimal summed in SQL | 70000.65000000001 (`typeof` = real: SQL arithmetic on text is float) |
| `TEXT` decimal summed in Python `Decimal` | 70000.65 |
| `INTEGER` | exact, `typeof(sum)` = integer |

- `0.1 + 0.2 = 0.3` in SQLite is 0. There is no decimal extension in this build (`no such function: decimal_add`).
- Integer pitfalls: `7 / 2` = 3 (integer division), `avg(int)` returns REAL, `total()` returns REAL,
  `sum()` beyond int64 raises `OperationalError: integer overflow`.
- A STRICT `INTEGER` column accepts `70000.0`, `'70000'`, `'70000.0'`, `'7e4'` (stored as integer 70000) and rejects
  `70000.5` (`cannot store REAL value in INTEGER column`) and `'abc'`. So STRICT is not a substitute for typing the
  value correctly in Python (`Annotated[int, Field(strict=True)]` rejected `70100.0` with `int_type`).
- Compute fees/taxes in Python with `Decimal` and store integer won:
  `int((Decimal(notional) * rate).quantize(Decimal(1), rounding=ROUND_DOWN))` -> 1440 where float gave
  1440.5549999999998. The rounding rule itself (truncate vs round, per fee type) **needs the official spec**.
- Store Decimal rates with `str()`/`format(d, "f")`: `str(Decimal("1E-7"))` is `'1E-7'`, `format(..., "f")` is
  `'0.0000001'`. Round trip `Decimal(text) == original` verified, trailing zeros preserved (`70040.0000`).
- `sqlite3.register_adapter(Decimal, str)` works but is process-global (it also changes LangGraph's connections);
  explicit conversion in the repository is preferable.

---

## 7. STRICT tables and JSON (`p05_json_strict.py`)

### 7.1 STRICT

- Allowed column types: `INT`, `INTEGER`, `REAL`, `TEXT`, `BLOB`, `ANY`. Rejected at CREATE time: `NUMERIC`,
  `BOOLEAN`, `DATETIME`, `VARCHAR(10)`, `JSON` (`unknown datatype`), and a missing type (`missing datatype`).
- Non-STRICT table stored `'abc'` in an INTEGER column and `'x'` in a REAL column without complaint.
- STRICT violations raise `sqlite3.IntegrityError: cannot store TEXT value in INTEGER column t.c` with
  `sqlite_errorcode == 3091`, `sqlite_errorname == 'unknown'` (Python has no name for
  SQLITE_CONSTRAINT_DATATYPE; `sqlite3.SQLITE_CONSTRAINT_DATATYPE` does not exist), primary code 19.
- Lossless coercions still happen: `'12'` -> integer 12 in INTEGER, `123` -> `'123'` in TEXT, `5` -> 5.0 in REAL.
  BLOB into TEXT is rejected. NULL is allowed unless `NOT NULL`. Python `True` -> 1.
- STRICT gives types only. Enumerations and ranges need CHECKs:
  `CHECK (side IN ('BUY','SELL'))`, `CHECK (qty > 0)`, `CHECK (is_paper IN (0,1))` -> `SQLITE_CONSTRAINT_CHECK`.
- `PRAGMA table_list` shows the `strict` flag. Options combine: `) STRICT, WITHOUT ROWID;` (used for `positions`).
- `ALTER TABLE ... ADD COLUMN ... GENERATED ALWAYS AS (...) VIRTUAL` works; `STORED` -> `cannot add a STORED column`.
  `SELECT *` includes VIRTUAL generated columns (a Pydantic model with `extra="forbid"` must list them or the query
  must name columns).

### 7.2 JSON columns

Declare as `TEXT NOT NULL CHECK (json_valid(col))` (add `AND json_type(col) = 'object'` to require an object).
`json_valid(NULL)` is NULL, which passes a CHECK, hence `NOT NULL`. Bind the string yourself
(`model.model_dump_json()` / `json.dumps(..., ensure_ascii=False)`); binding a dict raises `ProgrammingError`.

| expression | result | SQL type |
|---|---|---|
| `json_extract(j, '$.signal')` | `momentum` | text |
| `json_extract(j, '$.score')` | 0.82 | real |
| `json_extract(j, '$.tags')` | `["kospi","large"]` | text (JSON) |
| `j -> '$.signal'` | `"momentum"` (JSON text, quoted) | text |
| `j ->> '$.signal'`, `j ->> 'signal'` | `momentum` | text |
| `j ->> '$.llm.confidence'` | 0.7 | real |
| `j ->> '$.tags[0]'`, `j ->> '$.llm.reasons[#-1]'` | `kospi`, `r2` | |
| `json_extract(j, '$.missing')` | NULL | |
| `json_extract(j, '$.a', '$.b')` | JSON array of both | |

Also executed: `json_each(j, '$.tags')`, `json_tree`, `json_array_length`, `json_set`, `json_patch` (null removes a
key), `json_remove`, Korean text round trip, `WHERE j ->> '$.signal' = ?`.

Pitfalls:

- `json_set(doc, '$.a', ?)` with a string parameter stores a JSON **string** (`{"a":"{\"x\":1}"}`); wrap the
  parameter as `json(?)` to insert an object.
- JSON `true` comes back as integer 1; numbers with a fraction come back REAL (`70000.10` -> 70000.1); integers above
  int64 become REAL. Keep money out of JSON, or store it there as a string.
- `json_extract` on malformed text raises `OperationalError: malformed JSON` — the CHECK prevents that at insert time.
- An expression index is used only when the query repeats the **same expression**:
  index on `rationale ->> '$.signal'` -> `SEARCH ... USING COVERING INDEX ix_orders_signal (<expr>=?)` for
  `WHERE rationale ->> '$.signal' = ...` but `SCAN orders` for `WHERE json_extract(rationale, '$.signal') = ...`.
  A VIRTUAL generated column plus a normal index avoids the ambiguity (`SEARCH orders USING INDEX ix_orders_signal2 (signal=?)`).
- JSONB works (`jsonb(?)` into a `BLOB` column with `CHECK (json_valid(doc, 8))`, `doc ->> '$.a.b[1]'`, `json(doc)`),
  but it is unreadable in ad-hoc tools; TEXT JSON is the better fit for rationale that gets reused in documents.

---

## 8. Indexes and query plans for time-ordered event tables (`p06_indexes.py`, `p06_output.txt`)

Table: `events(id INTEGER PRIMARY KEY, ts TEXT, kind TEXT, symbol TEXT, run_id TEXT, payload TEXT)` STRICT,
300,000 rows over 21 days, 200 symbols; `orders` 50,000 rows with ~1 % open.

Indexes used: `(ts)`, `(symbol, ts)`, `(kind, ts)`, and partial
`orders(status, created_at) WHERE status IN ('NEW','SENT','PARTIAL')`.

| query | no index | with index | plan with index |
|---|---|---|---|
| latest 50: `ORDER BY id DESC LIMIT 50` | 0.06 ms | 0.18 ms | `SCAN events` (rowid order, no index needed) |
| `ORDER BY ts DESC LIMIT 50` | 71 ms | 0.16 ms | `SCAN events USING INDEX ix_events_ts` |
| `WHERE ts >= ? AND ts < ? ORDER BY ts` (14.5k rows) | 32 ms | 17.7 ms | `SEARCH ... ix_events_ts (ts>? AND ts<?)` |
| `WHERE symbol = ? ORDER BY ts DESC LIMIT 20` | 16.9 ms | 0.11 ms | `SEARCH ... ix_events_symbol_ts (symbol=?)` |
| `WHERE kind = ? AND ts >= ? AND ts < ? ORDER BY ts` | 21.7 ms | 1.28 ms | `SEARCH ... COVERING INDEX ix_events_kind_ts` |
| keyset page `WHERE (ts, id) < (?, ?) ORDER BY ts DESC, id DESC LIMIT 50` | 51 ms | 0.16 ms | `SEARCH ... ix_events_ts (ts<?)` |
| `... LIMIT 50 OFFSET 200000` | 351 ms | 8.3 ms | `SCAN ... ix_events_ts` (walks 200k entries) |
| open orders, `WHERE status IN ('NEW','SENT','PARTIAL')` | 8.0 ms | 0.91 ms | `SEARCH orders USING INDEX ix_orders_open` |

Things that defeat an index (all executed):

- A function on the column: `WHERE date(ts) = ?` (34 ms), `substr(ts,1,10) = ?` (22 ms), `ts LIKE ?` with a bound
  prefix (24 ms) -> full index scan. Use a half-open range `ts >= ? AND ts < ?` (0.70 ms) or the generated
  `trade_date` column. (`ts GLOB '2026-12-10*'` as a literal is optimised, a bound LIKE is not.)
- Partial index: only the **same predicate text** qualifies. `WHERE status = ?` (bound), `WHERE status = 'SENT'`,
  and `WHERE status <> 'FILLED' AND status <> 'CANCELLED'` all gave `SCAN orders`.
- `ORDER BY` must match the index tail. With index `(kind, ts)`:
  `WHERE kind = 'decision' ORDER BY id DESC LIMIT 20` -> `USE TEMP B-TREE FOR ORDER BY` (3.7–19 ms), whereas
  `ORDER BY ts DESC, id DESC` -> 0.02 ms with no sort. An extra index on `(kind)` alone (= kind, rowid) serves
  `ORDER BY id DESC` (0.02 ms, and 0.01 ms for a kind with no rows versus 23 ms for a backwards table scan).
- Mixed directions `ORDER BY ts DESC, id ASC` -> `USE TEMP B-TREE FOR LAST TERM OF ORDER BY`.
- "Latest row per symbol" via `SELECT symbol, max(ts), ... GROUP BY symbol` took 376 ms; a correlated subquery per
  symbol took 12 ms. For "latest quote per symbol" keep a small upserted table instead of querying the event log.

Costs measured:

- Bulk load of 300k events + 50k orders in one transaction via `executemany`: 0.68 s; building 4 indexes: 0.82 s.
- With 3 secondary indexes: 2000 single-insert transactions = 0.269 ms each (about 3700 tx/s, synchronous=NORMAL);
  2000 inserts inside one transaction = 0.095 ms per row. Batch high-frequency rows (ticks) per flush.
- Size: table 25.2 MB, each index 11–13 MB (67 MB total). Every index roughly adds half the table again; create only
  the ones a real query needs.
- `ANALYZE` 0.09 s (fills `sqlite_stat1`); `PRAGMA optimize` returned immediately. Deleting 80,858 old tick rows:
  0.29 s; the file does not shrink (812 free pages are reused) unless `VACUUM` runs.
- `SELECT name, sum(pgsize) FROM dbstat GROUP BY name` works in this build for a size breakdown.

---

## 9. Online backup while a writer is active (`p07_backup.py`, `p07b_backup_pitfalls.py`)

Live DB 38 MB, a separate **process** committing about 500 transactions/s (each inserts one row into `a`, one into
`b`, bumps `counter`, so a consistent copy has `count(a) == count(b) == counter`).

| method | time | copy state | notes |
|---|---|---|---|
| `await src.backup(dst)` (aiosqlite target, default `pages=0`) | 0.079–0.090 s | integrity ok, consistent | whole DB in one step; writer advanced 42–48 tx meanwhile, no errors; event-loop lag max 1.2 ms |
| `await src.backup(sqlite3.connect(out))` (plain sqlite3 target created on the loop thread) | — | ok, consistent | works, no thread error |
| `await src.backup(dst, pages=500, sleep=0.05, progress=cb)` | **did not finish** in 4 s; finished 12.9 s later, only after the writer stopped | ok at the end | 3470 steps and 1216 restarts in 4 s: every commit by another connection restarts the copy; `sleep` is not applied between successful steps |
| `await src.execute("VACUUM INTO ?", (out,))` | 0.111 s | ok, consistent, `journal_mode=delete`, compacted | fails with `output file already exists` if the target exists |
| backup -> `PRAGMA integrity_check` on target -> `PRAGMA journal_mode=DELETE` -> `os.replace(tmp, final)` | — | ok, single self-contained file | the copy made by `backup()` is itself in WAL mode; switching it to DELETE leaves no `-wal`/`-shm` |

Writer process during all of this: 7451 + 3850 transactions, **0 errors**, max transaction 9.8 ms.

Pitfalls, all executed:

- While `backup()` runs it occupies the source connection's worker thread: another query on the **same** connection
  was `BLOCKED (queued behind backup)`. Use a dedicated connection for backups.
- `src.interrupt()` does not stop a running backup.
- The `progress` callback runs on the aiosqlite worker thread (`Thread-2 (_connection_worker_thread)`), not on the
  event loop — do not touch asyncio objects from it.
- **Closing the target connection while `backup()` is still running crashed the interpreter**: child exit code -11,
  `Fatal Python error: Segmentation fault`. Keep the target open until the `await` returns (do not wrap the backup
  in `wait_for` plus an `async with` target).
- File copy instead of the backup API: a plain copy of `live.db` alone silently missed the 299 most recent committed
  transactions (they were still in the 6.3 MB `-wal`). A slow chunked copy during writes and checkpoints produced a
  **corrupt file in 6 of 6 trials** (`database disk image is malformed`, `Child page depth differs`, ...).
- A restored backup opened and accepted writes normally; `user_version` is carried over.

Recommended job (post-close): dedicated connection -> `backup()` with default pages to `name.tmp` ->
`integrity_check` on the copy -> `journal_mode=DELETE` -> `os.replace` -> then `PRAGMA wal_checkpoint(TRUNCATE)` on
the live DB.

---

## 10. Migration runner: `PRAGMA user_version` + numbered SQL files (`migrate.py`, tested by `p08_migrations.py`)

Import surface of the executed module:

```python
from migrate import migrate, discover, assert_schema, current_version, MigrationError, Migration
async def migrate(db_path: str | Path, directory: str | Path, *, busy_timeout_ms: int = 30_000) -> list[int]
def discover(directory: str | Path) -> list[Migration]        # NNNN_snake_case.sql, contiguous from 0001
async def assert_schema(db: aiosqlite.Connection, expected: int) -> None
```

Core of `migrate()` (verbatim from the executed file; the surrounding `try/finally: await db.close()` and the
checksum drift check after the loop are omitted here):

```python
db = await aiosqlite.connect(str(db_path), autocommit=True, timeout=busy_timeout_ms / 1000)
...
    await db.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
    await _set_wal(db)
    await db.execute("PRAGMA foreign_keys=OFF")
    while True:
        await db.execute("BEGIN IMMEDIATE")          # take the write lock BEFORE reading the version
        try:
            current = await current_version(db)
            if current > latest:
                raise MigrationError(f"database schema v{current} is newer than this code (v{latest})")
            if current == latest:
                await db.execute("ROLLBACK")
                break
            mig = migrations[current]                # version == current + 1
            await db.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations("
                " version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL,"
                " applied_at TEXT NOT NULL) STRICT")
            await db.executescript(mig.sql)
            if not db.in_transaction:
                raise MigrationError(f"{mig.version:04d}_{mig.name}: script ended the transaction "
                                     "(remove BEGIN/COMMIT/ROLLBACK from the file)")
            async with db.execute("PRAGMA foreign_key_check") as cur:
                bad = await cur.fetchall()
            if bad:
                raise MigrationError(f"{mig.version:04d}_{mig.name}: foreign_key_check failed: {list(map(tuple, bad))[:5]}")
            await db.execute(
                "INSERT INTO schema_migrations(version, name, checksum, applied_at) VALUES (?,?,?,?)",
                (mig.version, mig.name, mig.checksum,
                 datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")))
            await db.execute(f"PRAGMA user_version={int(mig.version)}")   # PRAGMA takes no bound parameters
            await db.execute("COMMIT")
            applied.append(mig.version)
        except BaseException:
            if db.in_transaction:
                await db.execute("ROLLBACK")
            raise
```

`_set_wal` (verbatim): retry `PRAGMA journal_mode=WAL` up to 50 times on SQLITE_BUSY and require the answer `wal`:

```python
async def _set_wal(db: aiosqlite.Connection) -> None:
    for attempt in range(50):
        try:
            async with db.execute("PRAGMA journal_mode=WAL") as cur:
                mode = (await cur.fetchone())[0]
            if mode != "wal":
                raise MigrationError(f"could not enable WAL, journal_mode={mode!r}")
            return
        except sqlite3.OperationalError as e:
            if (e.sqlite_errorcode & 0xFF) != sqlite3.SQLITE_BUSY or attempt == 49:
                raise
            await asyncio.sleep(0.02 * (attempt + 1))
```

Why these choices (each one executed):

- **`autocommit=True` for this connection**: `executescript()` then does not commit the open transaction. In legacy
  mode (default or `isolation_level=None`) `executescript()` issues a COMMIT first, which makes "script + version
  bump" non-atomic. Remember that with `autocommit=True` you must `execute("COMMIT")`; `db.commit()` is a no-op.
- `PRAGMA user_version` **is transactional** (set to 99 inside a transaction, 4 again after ROLLBACK) and takes no
  bound parameter (`PRAGMA user_version=?` -> `near "?": syntax error`) — format an `int` into the SQL.
- SQLite DDL is transactional: a migration whose third statement failed left **no** trace (table from statement 1
  gone, insert from statement 2 gone, `user_version` unchanged).
- Contrast, naive runner (default connection + `executescript`): after the same failure the DB contained the
  half-created table and the inserted row with `user_version` still 0.
- `executescript` handles trigger bodies (`BEGIN ... END;` with inner semicolons); a `split(';')` runner would not.
- Table rebuild (create new, copy, drop, rename, recreate index and trigger) works inside the transaction because
  `foreign_keys` is OFF on the migration connection; `PRAGMA foreign_key_check` before COMMIT caught a deliberately
  dangling row (`[('fills', 2, 'orders', 0)]`) and rolled back. Data and FK links survived the rebuild.
- A script that contains its own `COMMIT` is detected (`script ended the transaction`), but what it committed stays
  committed — keep BEGIN/COMMIT/ROLLBACK/VACUUM and `PRAGMA journal_mode` out of migration files.
- Detected and refused: file edited after it was applied (sha256 in `schema_migrations`), database newer than the
  code, gap in numbering (`[1, 3]`), bad file name.
- **Race**: 6 processes calling `migrate()` on the same fresh file at the same instant, 15 rounds: 0 problems; each
  migration was applied exactly once (split across processes as `[0,0,0,0,0,4]`, `[0,0,0,0,1,3]` or `[0,0,0,1,1,2]`).
- Processes that must not migrate (dashboard) call `assert_schema(conn, EXPECTED)` and refuse to start on mismatch.

---

## 11. Repository pattern returning Pydantic models (`repo.py`, tested by `p09_repository.py`, `p11_final_stress.py`)

Import surface of the executed module:

```python
from repo import (Database, OrderRepository, NewOrder, Order, Fill, PositionRow, Rationale, Side, OrderStatus,
                  DuplicateOrder, SCHEMA_SQL, to_db_ts, utcnow, UtcDateTime, Krw, Qty, UTC)

class Database:
    def __init__(self, path: str, *, busy_timeout_ms: int = 5000) -> None
    async def open(self) -> "Database"; async def close(self) -> None        # also `async with Database(path) as db`
    read: aiosqlite.Connection                                               # PRAGMA query_only=ON
    def transaction(self) -> AsyncContextManager[aiosqlite.Connection]       # lock + BEGIN IMMEDIATE ... COMMIT/ROLLBACK
    def snapshot(self) -> AsyncContextManager[aiosqlite.Connection]          # BEGIN ... COMMIT on the read connection

class OrderRepository:
    def __init__(self, db: Database) -> None
    async def insert_order(self, tx, o: NewOrder) -> Order                   # raises DuplicateOrder
    async def mark_sent(self, tx, order_id: int, broker_order_no: str, at: datetime) -> Order
    async def apply_fill(self, tx, f: Fill) -> tuple[Order, bool]            # idempotent on exec_id
    async def replace_positions(self, tx, rows: list[PositionRow]) -> None
    async def get(self, order_id: int, *, conn=None) -> Order | None
    async def get_by_client_oid(self, client_oid: str) -> Order | None
    async def open_orders(self, *, conn=None) -> list[Order]
    async def fills_between(self, start: datetime, end: datetime) -> list[Fill]
    async def page_orders(self, *, limit: int = 50, before: tuple[str, int] | None = None) -> list[Order]
    async def positions(self, *, conn=None) -> list[PositionRow]
    async def realized_cash_flow(self, start: datetime, end: datetime) -> int
```

Connection open routine (verbatim, executed):

```python
db = await aiosqlite.connect(self._path, timeout=self._busy / 1000, isolation_level=None)
try:
    await db.execute(f"PRAGMA busy_timeout={int(self._busy)}")       # first: later pragmas may wait
    async with db.execute("PRAGMA journal_mode") as cur:
        mode = (await cur.fetchone())[0]
    if mode != "wal":
        raise RuntimeError(f"database is not in WAL mode ({mode!r}); run migrations first")
    await db.execute("PRAGMA synchronous=NORMAL")
    await db.execute("PRAGMA foreign_keys=ON")
    if read_only:
        await db.execute("PRAGMA query_only=ON")
    db.row_factory = aiosqlite.Row
    return db
except BaseException:
    await db.close()            # an un-closed aiosqlite connection keeps the process alive
    raise
```

Pydantic 2.14.4 building blocks (executed):

```python
UtcDateTime = Annotated[AwareDatetime, AfterValidator(lambda d: d.astimezone(UTC)),
                        PlainSerializer(to_db_ts, return_type=str, when_used="json")]
Krw = Annotated[int, Field(strict=True, ge=-(2**62), le=2**62)]
Qty = Annotated[int, Field(strict=True, gt=0)]

def _order_from_row(row: sqlite3.Row) -> Order:
    d = dict(row)                                                    # sqlite3.Row -> dict works
    d["rationale"] = Rationale.model_validate_json(d["rationale"])   # JSON column -> nested model
    return Order.model_validate(d)
```

Observed behaviour:

- `o.model_dump(mode="json")` gives DB-ready scalars: enums as strings, timestamps as
  `"2026-12-22T00:00:00.250000Z"`; the same dump is the HTTP API payload, and
  `TypeAdapter(list[Order]).dump_json(...)` / `.validate_json(...)` round-trips to equal models.
- Validation runs before any SQL: `qty=0` (`greater_than`), `qty=1.5` and `limit_price=70100.0` (`int_type`, because
  strict), `side="HOLD"` (`enum`), naive datetime (`timezone_aware`), unknown field (`extra_forbidden`).
- Writes use `INSERT ... RETURNING *` / `UPDATE ... RETURNING *`, so the model returned is what the DB holds
  (defaults included) without a second SELECT.
- Unique violation mapped to a domain error by code:
  `e.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE` -> `DuplicateOrder`; the surrounding transaction rolled back.
- Idempotent fills: `INSERT ... ON CONFLICT(exec_id) DO NOTHING` and `cur.rowcount == 1` decides whether the order
  row is updated. Each fill delivered twice: `applied=True, False, True, False`; status went
  `PARTIAL 4/10 -> FILLED 10/10`. Over-fill was rejected by `CHECK (filled_qty <= qty)` and the fill insert rolled
  back with it. Fill for an unknown order -> `SQLITE_CONSTRAINT_FOREIGNKEY`.
- Integer cash-flow aggregate in SQL matched the hand computation (-700505).
- Write on the read connection: `OperationalError: attempt to write a readonly database` (`SQLITE_READONLY`).
- `Decimal` average price stored via `format(d, "f")` in a TEXT column came back as an equal `Decimal`.
- `snapshot()`: two reads inside saw the same state (2 positions, 2 positions) although a write committed in
  between; after the snapshot the read connection saw the new state (1).
- Keyset pagination over 201 rows in pages of 64: 4 pages, no duplicates, strictly newest first.
- Reconciliation shape used: inside one transaction `DELETE FROM positions` + `executemany(INSERT ...)` with the
  broker's holdings (the API is the source of truth); compare with the previous local view before overwriting and
  log differences as events.

Design rules that follow:

- Write methods take the transaction connection as an argument, so "insert order + mark sent + event row" is one
  atomic unit chosen by the caller; read methods use `db.read` (or a snapshot connection).
- Record intent before the network call and the outcome after it, in two short transactions:
  `tx1: insert order (NEW)` -> call Kiwoom -> `tx2: mark SENT / REJECTED`. Never hold `transaction()` across the call.

---

## 12. WAL operations (`p10_wal_ops.py`)

- With no reader pinning it, the WAL stayed at 4.21 MB (auto-checkpoint at 1000 pages) while 10 MB were inserted.
  `PRAGMA wal_checkpoint(PASSIVE)` -> `(0, 511, 511)` (busy, WAL frames, checkpointed) and leaves the file size;
  `wal_checkpoint(TRUNCATE)` -> `(0, 0, 0)` and a 0-byte WAL.
- **A read transaction left open pins the WAL**: reader did `BEGIN; SELECT`, writer added 20 MB -> WAL 21.06 MB,
  PASSIVE checkpointed 0 frames, TRUNCATE returned `busy=1` after waiting `busy_timeout`. After the reader's COMMIT
  the WAL truncated to 0.
- **An unfinished cursor pins it too**, although `in_transaction` is False: `cur = await r.execute("SELECT ...");
  await cur.fetchone()` and nothing else -> WAL grew to 8.43 MB, TRUNCATE busy; after `await cur.close()` it
  truncated. `execute_fetchall` and `async with db.execute(...)` never leave a cursor open. A slow
  `async for row in cursor` over a large result has the same effect while it runs.
- `PRAGMA journal_size_limit=1048576` did not keep the WAL file under 1 MB in this test (4.21 MB after 12 MB of
  inserts). Do not rely on it; run `wal_checkpoint(TRUNCATE)` in the close-of-day job.
- Read-only opens: `aiosqlite.connect(f"file:{path}?mode=ro", uri=True)` reads a live WAL database, sees new commits
  of the writer, and fails writes with `SQLITE_READONLY`; on a **missing** file it raises `unable to open database
  file`. A default connect on a missing/typo path silently **creates an empty file** (verified: 0-byte `typo.db`);
  `?mode=rw` refuses to create. `PRAGMA query_only=ON` gives the same write protection on a normal connection.
- Crash: writer process SIGKILLed mid-stream (synchronous=NORMAL, 2 rows per transaction, last acknowledged commit
  8478) -> after reopening: 8478 rows, no half transaction, `integrity_check ok`. The leftover `-wal`/`-shm` were
  replayed automatically.
- Error codes: NOT NULL 1299 `SQLITE_CONSTRAINT_NOTNULL`, UNIQUE 2067 `SQLITE_CONSTRAINT_UNIQUE`, STRICT datatype
  3091 (name `unknown`), syntax / missing table 1 `SQLITE_ERROR` (`OperationalError`), busy 5 / 517.
- UNTESTED here: behaviour on a directory the process cannot write (the sandbox runs as root, permissions are not
  enforced). A WAL reader needs to create/write the `-shm` file **(recall)**, so the dashboard container needs
  write access to the data directory even if it only reads.

---

## 13. Interaction with LangGraph's SQLite checkpointer (`p12_langgraph_saver_compat.py`)

- `langgraph-checkpoint-sqlite 3.2.0` `AsyncSqliteSaver.from_conn_string(path)` + `await saver.setup()` works on
  aiosqlite 0.22.1 (tables `checkpoints`, `writes`; it sets `journal_mode=wal` itself; its connection uses the
  legacy default `isolation_level == ''` and calls `conn.commit()`).
- Sharing the ledger's write connection with the saver is unsafe: with our `BEGIN IMMEDIATE` + one insert pending,
  `await saver.setup()` left `in_transaction == False` — the saver committed our half-finished transaction.
- Therefore give the checkpointer its **own connection**, and preferably its own file (`checkpoints.db`) so that
  checkpoint writes do not compete for the ledger's single write lock and ledger backups stay small. Details of the
  saver API belong to the l1_langgraph notes.

---

## 14. DO / DO NOT

DO
- DO set `busy_timeout` (first), `synchronous=NORMAL`, `foreign_keys=ON` on every new connection; set
  `journal_mode=WAL` once and assert `== 'wal'` afterwards.
- DO open with `isolation_level=None` and begin every write transaction with `BEGIN IMMEDIATE`.
- DO serialise transactions on a connection with an `asyncio.Lock`; use a second connection for reads.
- DO roll back in `except BaseException` with `asyncio.shield(...)`.
- DO retry the whole transaction on `sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY` for writes that must not be lost.
- DO store timestamps as 27-character UTC text produced by one helper; compare with half-open ranges.
- DO store KRW as INTEGER, rates/average prices as TEXT decimals, and do decimal arithmetic in Python.
- DO declare tables `STRICT`, add CHECKs for enumerations/ranges/JSON validity, and `UNIQUE` keys for idempotency
  (`client_oid`, `exec_id`).
- DO finish cursors (`execute_fetchall`, `async with db.execute(...)`).
- DO back up with `Connection.backup()` (default pages) or `VACUUM INTO` on a dedicated connection, verify the copy,
  and keep the target open until the call returns.
- DO run migrations in one place before other processes start; others call `assert_schema`.
- DO close every connection in `finally`.
- DO open the dashboard's connection with `file:...?mode=ro` (uri=True) or `PRAGMA query_only=ON`.

DO NOT
- DO NOT use plain `BEGIN` (deferred) or `autocommit=False` for anything that reads then writes.
- DO NOT call `db.commit()` / `db.rollback()` on an `autocommit=True` connection and expect an effect.
- DO NOT use `executescript()` inside an explicit transaction on a legacy-mode connection (it commits it).
- DO NOT share one connection's transaction between tasks, or share the ledger connection with LangGraph's saver.
- DO NOT await HTTP / WebSocket / LLM / Telegram calls inside `transaction()`.
- DO NOT pass `datetime`, `date`, `Decimal`, `dict` or `list` objects as SQL parameters.
- DO NOT mix timestamp formats (isoformat without fixed fraction, Pydantic default, `CURRENT_TIMESTAMP`, local offset,
  SQL `'now'` at ms precision) in a column you sort or range-scan.
- DO NOT store money as REAL or sum TEXT decimals in SQL.
- DO NOT wrap an indexed column in a function in WHERE, or expect a partial / expression index to be used when the
  query text differs from the index definition.
- DO NOT use `backup(pages=N)` with N > 0 while writers are active, close the backup target early, or copy the
  database file with `cp`/`rsync`/`tar` while the application runs.
- DO NOT set PRAGMAs inside a transaction, and do not trust a PRAGMA you have not read back.
- DO NOT leave a read transaction or an unfinished cursor open (WAL grows without bound, checkpoints starve).
- DO NOT read `db._conn.<attr>` from the event loop (thread check) or rely on `journal_size_limit`.

---

## 15. Probe scripts (all in `docs/research/l6_sqlite/`)

| file | what it verifies |
|---|---|
| `p01_basics.py` | aiosqlite API surface, PRAGMA defaults / persistence / return values, FK enforcement |
| `p01b_unclosed_hang.py` | unclosed connection hangs interpreter exit (7 cases in child interpreters) |
| `p02_transactions.py` | four transaction-control modes, deferred vs IMMEDIATE, task interleaving, cancellation, interrupt |
| `p03_stress.py` (+ `p03_output.txt`, `p03_output_extra.txt`, `p03_results*.json`) | multi-process read/write stress matrix, pacing, starvation, retry |
| `p03b_startup_race.py` | concurrent first open: journal_mode switch race and its fixes |
| `p04_types.py` | datetime text formats and ordering, SQLite date functions, generated KST date column, integer/REAL/TEXT money |
| `p05_json_strict.py` | STRICT rules, CHECKs, JSON functions/operators, JSON indexes, JSONB |
| `p06_indexes.py` (+ `p06_output.txt`) | 300k-row event table: plans and timings with and without indexes |
| `p07_backup.py` (+ `p07_output.txt`) | online backup variants against a writing process |
| `p07b_backup_pitfalls.py` (+ `p07b_output.txt`) | segfault when the backup target is closed early; corrupt file copies |
| `migrate.py`, `p08_migrations.py` (+ `p08_output.txt`) | migration runner and its tests including a 6-process race |
| `repo.py`, `p09_repository.py` (+ `p09_output.txt`) | Database + repository returning Pydantic models |
| `p10_wal_ops.py` (+ `p10_output.txt`) | checkpoints, WAL pinning, read-only opens, SIGKILL recovery, error codes |
| `p11_final_stress.py` (+ `p11_output.txt`) | two-process end-to-end run of `repo.py` + `migrate.py` with backups and checkpoints |
| `p12_langgraph_saver_compat.py` | AsyncSqliteSaver on aiosqlite 0.22.1; shared-connection hazard |

Run any of them with `/home/user/Jeju-AI-agent/.venv/bin/python <file>`; they create their databases under
`l6_sqlite/tmp/` (deleted after the runs; recreated on demand). `migrate.py` and `repo.py` are reference
implementations that the design step can lift as-is; they import only `aiosqlite`, `pydantic` and the standard library.

---

## 16. UNTESTED and open questions

- UNTESTED: Docker specifics. The DB directory (not just the `.db` file) must be the mounted volume because
  `-wal`/`-shm` live beside it; both containers must mount the same local volume; network or host-shared
  filesystems (NFS, some desktop bind mounts) are unsafe for WAL **(recall)**. Verify on the target VM with
  `p11_final_stress.py`.
- UNTESTED: power-loss durability of `synchronous=NORMAL` (only process SIGKILL was tested).
- UNTESTED: read-only filesystem / non-root permissions for the dashboard's reader.
- UNTESTED: mechanism claims marked (recall): busy-handler back-off schedule, `pages=0` being mapped to "all pages"
  inside CPython (the observable behaviour — one-step complete copy — is verified).
- Needs the official spec: whether Kiwoom execution identifiers / order numbers are unique globally or only per
  trading day or per account (decides whether `UNIQUE(exec_id)` is enough or must be `(trade_date, order_no, exec_no)`).
- Needs the official spec: numeric formats in Kiwoom responses (signed/zero-padded strings, fractional average
  purchase price), which fields are integer KRW, and the fee/tax rounding rule.
- Design decision for the next step: one file or several (ledger `app.db`, LangGraph `checkpoints.db`, optional
  high-volume `ticks.db`). The probes support separating at least the checkpointer.
- Design decision: retention for high-frequency rows (ticks) and whether to VACUUM periodically; deletes do not
  shrink the file.

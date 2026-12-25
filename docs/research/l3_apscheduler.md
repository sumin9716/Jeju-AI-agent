# l3_apscheduler — APScheduler 3.11.4 `AsyncIOScheduler`, verified by execution

Session date 2026-12-22 (Tue, KST). Interpreter `/home/user/Jeju-AI-agent/.venv/bin/python` = CPython 3.13.18,
APScheduler 3.11.4, tzlocal 5.4.5, tzdata 2026.6, pytest 9.2.0, pytest-asyncio 1.5.0, uvloop 0.24.0,
uvicorn 0.58.0, fastapi 0.168.4. Host local zone of this sandbox (and of a default Docker container): `Etc/UTC`.

Everything below was executed in this session unless it carries the word **UNTESTED** or **(source read)**.
Probe scripts and their captured outputs are listed in section 14. All probes end with
`ALL pNN ASSERTIONS PASSED`; the pytest suite is `18 passed in 0.20s`.

---

## 0. TL;DR for implementers

1. **Stay on APScheduler 3.x** (`apscheduler>=3.11.4,<4`, already in `pyproject.toml`). APScheduler 4 is still
   alpha only (`4.0.0a6`, uploaded 2025-04-27); it is a different API. 3.11.4 was uploaded 2026-12-21 and
   contains two AsyncIOScheduler fixes we want (section 1).
2. **Always pass `timezone=KST` explicitly** on the scheduler *and* on every trigger *instance*
   (`CronTrigger(...)`, `DateTrigger(...)`, `OrTrigger([...])`). A trigger instance built without `timezone`
   uses the **host** zone (UTC in Docker) and does **not** inherit the scheduler zone -> fires 9 h off.
3. **Never rely on the default `misfire_grace_time=1`** (one second). A loop stall of >1 s silently drops the
   run (only a WARNING log + `EVENT_JOB_MISSED`). Set `job_defaults` explicitly and per-job values.
4. `hour="9-15", minute="*/5"` fires until **15:55**. Exact 09:00..15:30 needs an `OrTrigger` of two crons.
5. `CronTrigger.from_crontab("30 8 * * 1-5")` is **Tue..Sat** (0 = Monday in APScheduler 3). Use `mon-fri`.
6. `shutdown(wait=True)` does **not** wait for coroutine jobs: it **cancels** them (CancelledError inside the
   job, reported as `EVENT_JOB_ERROR`). And `shutdown()` is **deferred to the next loop turn**. Use the
   drain recipe in section 8.
7. Listeners are **sync callbacks, never awaited**; an `async def` listener silently does nothing. Bridge to
   asyncio with `queue.put_nowait(...)`.
8. Job functions must be real `async def` (bound methods, `functools.partial`, `@wraps` async wrappers are
   fine). A `lambda: coro()` or a sync wrapper returning a coroutine is "executed successfully" **without ever
   running**.
9. Cron knows nothing about KRX holidays (it fires on Fri 2026-12-25 and Thu 2026-12-31). Guard inside the
   job with the market calendar.
10. MemoryJobStore: nothing survives a restart, and a slot missed while the process was down is **never**
    replayed. Re-register jobs at boot and do an explicit catch-up decision (section 12, test
    `test_l4_late_boot_never_replays_pre_market`).

---

## 1. Version decision (APScheduler 3 vs 4)

Executed (`out_versions.txt`):

```
$ pip index versions apscheduler --pre
apscheduler (4.0.0a6)
Available versions: 4.0.0a6, 4.0.0a5, 4.0.0a4, 4.0.0a3, 4.0.0a2, 4.0.0a1, 3.11.4, 3.11.3, 3.11.2, 3.11.1, 3.11.0, 3.10.4, ...
$ pip index versions apscheduler
apscheduler (3.11.4)
```

PyPI JSON upload dates: 3.11.0 2024-11-24, 3.11.1 2025-10-31, 3.11.2 2025-12-22, 3.11.3 2026-06-28,
**3.11.4 2026-12-21**; 4.0.0a1 2022-08-16 ... a5 2024-05-15, **4.0.0a6 2025-04-27** (no beta, no rc, no final).
`Requires-Python: >=3.8`, classifiers include 3.13 and 3.14, `Development Status :: 5 - Production/Stable`.

Verdict: **3.x is the only stable line; staying on it is right.** Pin `>=3.11.4,<4`.

3.11.4 changelog (read from the sdist `docs/versionhistory.rst`, downloaded from PyPI), items relevant to us:
- "Fixed `AsyncIOScheduler` permanently stopping the processing of jobs if `_process_jobs()` raised an
  exception, as the wakeup timer was then never rearmed" -> do not allow `<3.11.4`.
- "Fixed `AsyncIOScheduler` ... running due jobs and trying to rearm the wakeup timer when a wakeup was queued
  behind `shutdown()`".
- "Included job IDs in scheduler and executor log messages" (confirmed in `out_p11.txt`).
- Many DST fixes for Cron/Interval/Or triggers (irrelevant for Asia/Seoul: fixed +09:00 all year, verified).

No `pytz` needed: 3.11 uses `zoneinfo`; `scheduler.timezone` is `zoneinfo.ZoneInfo(key='Asia/Seoul')`.

---

## 2. Import paths and signatures (read from installed source, then exercised)

```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.schedulers import SchedulerAlreadyRunningError, SchedulerNotRunningError
from apscheduler.schedulers.base import STATE_STOPPED, STATE_RUNNING, STATE_PAUSED   # 0, 1, 2
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.combining import OrTrigger, AndTrigger
from apscheduler.job import Job
from apscheduler.jobstores.base import JobLookupError, ConflictingIdError
from apscheduler.events import (
    EVENT_ALL, EVENT_JOB_SUBMITTED, EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, EVENT_JOB_MISSED,
    EVENT_JOB_MAX_INSTANCES, EVENT_JOB_ADDED, EVENT_JOB_REMOVED, EVENT_JOB_MODIFIED,
    EVENT_SCHEDULER_STARTED, EVENT_SCHEDULER_SHUTDOWN, EVENT_SCHEDULER_PAUSED, EVENT_SCHEDULER_RESUMED,
    SchedulerEvent, JobEvent, JobSubmissionEvent, JobExecutionEvent,
)
```

Scheduler:

```
AsyncIOScheduler(gconfig={}, **options)   # options used here: timezone=tzinfo|str, job_defaults=dict, event_loop=loop
  .start(paused=False)            # needs a RUNNING loop: uses asyncio.get_running_loop(); else RuntimeError("no running event loop")
  .shutdown(wait=True) -> None    # plain def; deferred via loop.call_soon_threadsafe; wait is IGNORED for asyncio jobs
  .pause() / .resume()            # scheduler-wide; state STATE_PAUSED; `.running` stays True while paused
  .running -> bool                # state != STATE_STOPPED
  .state  -> 0|1|2
  .timezone -> ZoneInfo
  .add_job(func, trigger=None, args=None, kwargs=None, id=None, name=None,
           misfire_grace_time=undefined, coalesce=undefined, max_instances=undefined,
           next_run_time=undefined, jobstore="default", executor="default",
           replace_existing=False, **trigger_args) -> Job
  .get_job(job_id, jobstore=None) -> Job | None          # None for unknown id, no exception
  .get_jobs(jobstore=None) -> list[Job]                  # sorted by next_run_time, paused jobs last
  .modify_job(job_id, jobstore=None, **changes) -> Job
  .reschedule_job(job_id, jobstore=None, trigger=None, **trigger_args) -> Job
  .pause_job(job_id, jobstore=None) -> Job               # == modify_job(next_run_time=None)
  .resume_job(job_id, jobstore=None) -> Job | None       # None when the trigger is exhausted (job removed)
  .remove_job(job_id, jobstore=None)                     # JobLookupError if unknown
  .remove_all_jobs(jobstore=None)
  .add_listener(callback, mask=EVENT_ALL) / .remove_listener(callback)
  .print_jobs(jobstore=None, out=None)
  .wakeup()                                              # thread-safe; queues _process_jobs() on the loop
```

Job (never instantiate): attributes `id, name, func, args, kwargs, trigger, executor, coalesce,
misfire_grace_time, max_instances, next_run_time`, property `pending`; methods `modify(**changes)`,
`reschedule(trigger, **trigger_args)`, `pause()`, `resume()`, `remove()` (first four return the Job).

Triggers:

```
CronTrigger(year=None, month=None, day=None, week=None, day_of_week=None, hour=None, minute=None,
            second=None, start_date=None, end_date=None, timezone=None, jitter=None)
CronTrigger.from_crontab(expr, timezone=None)            # 5 fields; day-of-week 0 = MONDAY
DateTrigger(run_date=None, timezone=None)                # run_date None -> "now" at construction time
IntervalTrigger(weeks=0, days=0, hours=0, minutes=0, seconds=0, start_date=None, end_date=None,
                timezone=None, jitter=None)              # float seconds accepted (0.2 used in probes)
OrTrigger(triggers, jitter=None)
trigger.get_next_fire_time(previous_fire_time, now) -> aware datetime | None
```

Events (`out_p11.txt`):

```
SchedulerEvent(code, alias=None)
JobEvent(code, job_id, jobstore)                                         # ADDED / REMOVED / MODIFIED
JobSubmissionEvent(code, job_id, jobstore, scheduled_run_times)          # SUBMITTED / MAX_INSTANCES  (list!)
JobExecutionEvent(code, job_id, jobstore, scheduled_run_time,
                  retval=None, exception=None, traceback=None)           # EXECUTED / ERROR / MISSED
EVENT_JOB_EXECUTED=4096  EVENT_JOB_ERROR=8192  EVENT_JOB_MISSED=16384
EVENT_JOB_SUBMITTED=32768  EVENT_JOB_MAX_INSTANCES=65536  EVENT_ALL=131071
```
`repr(event)` is useless (`<self.__class__.__name__ (code=4096)>`, an f-string bug in 3.11.4): log the fields yourself.
`event.traceback` is a **str** (formatted), `event.exception` is the exception object.

Defaults after `start()` (`out_p02.txt`): executor `AsyncIOExecutor`, job store `MemoryJobStore`,
`job_defaults = {'misfire_grace_time': 1, 'coalesce': True, 'max_instances': 1}`.

---

## 3. Cron triggers with Asia/Seoul (`p01_cron_trigger.py`, pure trigger math)

Helper used everywhere (enumerates fire times exactly the way the scheduler does, no sleeping):

```python
def fire_times(trigger, start, n):
    out, prev, now = [], None, start
    for _ in range(n):
        nxt = trigger.get_next_fire_time(prev, now)
        if nxt is None:
            break
        out.append(nxt)
        prev, now = nxt, nxt
    return out
```

Verified facts:

| Expression | Result |
|---|---|
| `CronTrigger(day_of_week="mon-fri", hour=8, minute=30, timezone=KST)` from Tue 08:00 | Tue, Wed, Thu, Fri, **Mon**, Tue at 08:30:00+09:00 |
| `CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*/5", timezone=KST)` | 09:00 .. **15:55**, 84 fires/day (NOT until 15:30) |
| `OrTrigger([Cron(mon-fri, hour="9-14", minute="*/5"), Cron(mon-fri, hour=15, minute="0-30/5")])` | 09:00 .. 15:30 inclusive, **79** fires/day; after Tue 15:30 -> Wed 09:00; after Fri 15:30:01 -> Mon 09:00 |
| `minute="2-59/5", second=10` | 09:02:10, 09:07:10, 09:12:10 (offset steps to avoid the exact :00 burst) |
| `CronTrigger(hour=9)` | 09:00:00 daily (fields *less* significant than the last given default to their minimum) |
| `CronTrigger(day_of_week="mon-fri")` | **00:00:00** on weekdays only (midnight!) |
| `CronTrigger(minute="*/20")` | every hour, every day |
| `second="*/15"` with `hour=9, minute=0` | 09:00:00, :15, :30, :45 then next day |
| `CronTrigger.from_crontab("30 8 * * 1-5", timezone=KST)` | **Tue..Sat** (0=Mon) — wrong for us |
| `CronTrigger.from_crontab("30 8 * * mon-fri", timezone=KST)` / `day_of_week="0-4"` | Mon..Fri |
| `start_date="2026-12-24", end_date="2026-12-29 23:59:59"` | strings are read in the trigger tz; fires 12-24, 12-25, 12-28, 12-29 |
| `jitter=30` | each fire time is `slot + U(0, 30 s)` |
| invalid (`minute="*/0"`, `hour="25"`, `day_of_week="mon-fry"`, `minute="61"`) | `ValueError` at construction time |

Timezone resolution (the big trap, `out_p01.txt` [6], `out_p07.txt` [1]):

```
sched = AsyncIOScheduler(timezone="Asia/Seoul")                       # str accepted -> ZoneInfo('Asia/Seoul')
sched.add_job(f, "cron", hour=9, minute=0)                            # alias form -> trigger tz Asia/Seoul (inherits)
sched.add_job(f, CronTrigger(hour=9, minute=0))                       # instance   -> trigger tz Etc/UTC (HOST zone!) = 18:00 KST
sched.add_job(f, CronTrigger(hour=9, minute=0, timezone="Asia/Seoul"))# instance with tz -> Asia/Seoul
sched.add_job(f, DateTrigger(run_date=datetime(2026,12,23,8,50)))     # naive + instance -> 08:50 **UTC**, 9 h off
sched.add_job(f, "date", run_date=datetime(2026,12,23,8,50))          # naive + alias    -> 08:50 KST
```

- `get_next_fire_time(prev, now)`: `now` may be in any zone (UTC `now` gave the right KST result); the result is
  always in the trigger zone; `now` is inclusive (`now == 09:00:00` returns 09:00:00).
  A **naive** `now` is accepted and treated as host-local (UTC) -> wrong day; always pass aware datetimes.
- Asia/Seoul has no DST: all 12 months of 2026 give utcoffset +09:00.
- Holiday blindness: `mon-fri 08:30` fires on Fri 2026-12-25 and Thu 2026-12-31 and Fri 2027-01-01.
- `job.next_run_time` of an `OrTrigger`/cron job is an aware datetime in the trigger zone (`tzinfo == KST`).

---

## 4. Coroutine jobs and where things run (`p02`, `p11`)

- `async def` jobs run **as a task on the scheduler's loop** (`MainThread`); plain `def` jobs run in the loop's
  **default thread pool** (`asyncio_0` / `uvloop_0`), size `min(32, cpu+4)` (CPython source).
- Detection is `apscheduler.util.iscoroutinefunction_partial(func)`:

  | callable | coroutine job? |
  |---|---|
  | `async def`, bound async method, async `staticmethod`/`classmethod` | yes |
  | `functools.partial(async_fn, ...)` | yes |
  | `@functools.wraps` wrapper that is itself `async def` | yes |
  | `lambda: coro()`, sync function returning a coroutine, object with `async def __call__` | **NO** — runs in a thread, returns an un-awaited coroutine, reported as `EVENT_JOB_EXECUTED` with `retval=<coroutine>`; the work never happens (only a `RuntimeWarning: coroutine ... was never awaited`) |

- `args=[...]`, `kwargs={...}` are bound-checked eagerly: a missing argument raises
  `ValueError: The following arguments have not been supplied: x` at `add_job` time.
- `add_job` validation: `misfire_grace_time` must be `None` or a positive **int** (`0` and `1.5` ->
  `TypeError`), `max_instances` positive int, unknown trigger alias -> `LookupError`.
- If `name` is omitted it defaults to the function name; `id` defaults to a uuid4 hex.
- `BaseException` inside a job is swallowed too: `SystemExit`/`KeyboardInterrupt` raised in a coroutine job
  become `EVENT_JOB_ERROR`, the process keeps running (`out_p09.txt` part 6). A kill switch must call
  `scheduler.shutdown()` / set a stop event, not `sys.exit()`.
- An exception in a recurring job never unschedules it: `flaky` kept firing, one `EVENT_JOB_ERROR` per run.
- Log on job failure: logger `apscheduler.executors.default`, level ERROR, with traceback
  (`Job "<name> (trigger: ..., next run at: ...)" (id: <id>) raised an exception`).

---

## 5. Events and listeners (`p02`, `p03`, `p05`, `p11`)

```python
def on_event(event) -> None: ...          # SYNC callable, one positional argument
sched.add_listener(on_event, EVENT_JOB_ERROR | EVENT_JOB_MISSED | EVENT_JOB_MAX_INSTANCES | EVENT_JOB_EXECUTED)
```

- Listeners run **on the event-loop thread** for both coroutine jobs and thread jobs (observed
  `{'MainThread'}`), so `asyncio.Queue.put_nowait`, `loop.create_task` are safe inside them. They must not block.
- An `async def` listener is called but **never awaited**: body executed 0 times, only
  `RuntimeWarning: coroutine '...async_listener' was never awaited`.
- A listener that raises is isolated: logger `apscheduler.scheduler` ERROR `Error notifying listener`
  (with exc_info); later listeners still receive the event; the scheduler keeps running.
- Which event for what:

  | Situation | Event | Class / useful fields |
  |---|---|---|
  | job returned | `EVENT_JOB_EXECUTED` | `JobExecutionEvent`: `job_id`, `scheduled_run_time` (aware), `retval` |
  | job raised (incl. `CancelledError` at shutdown) | `EVENT_JOB_ERROR` | `JobExecutionEvent`: `exception`, `traceback` (str) |
  | run started later than `misfire_grace_time` | `EVENT_JOB_MISSED` | `JobExecutionEvent`: `scheduled_run_time`; job function NOT called |
  | previous instance still running | `EVENT_JOB_MAX_INSTANCES` | **`JobSubmissionEvent`**: `scheduled_run_times` (list); no `scheduled_run_time`, no `exception` attribute |
  | handed to executor | `EVENT_JOB_SUBMITTED` | `JobSubmissionEvent`: `scheduled_run_times` |

- Event order for a one-off date job: `JOB_ADDED, JOB_REMOVED, JOB_SUBMITTED, JOB_EXECUTED` (REMOVED comes
  *before* SUBMITTED). For a missed one-off: `JOB_ADDED, JOB_REMOVED, JOB_SUBMITTED, JOB_MISSED`.
- Lag metric for free: `datetime.now(KST) - event.scheduled_run_time` in the EXECUTED listener
  (healthy loop: mean about 1.1 ms, max 1.6-1.7 ms over 10 runs).

Verified listener (verbatim from `p08_testing/sched_recipe.py`):

```python
def make_listener(alerts: asyncio.Queue[Alert]) -> Callable[[object], None]:
    """Sync listener (APScheduler never awaits listeners). Must not raise, must not block."""

    def on_event(event: object) -> None:
        if isinstance(event, JobExecutionEvent):
            if event.code == EVENT_JOB_ERROR:
                if isinstance(event.exception, asyncio.CancelledError):
                    return  # shutdown cancelled the job: not an operational failure
                alerts.put_nowait(Alert("error", event.job_id, repr(event.exception)))
            elif event.code == EVENT_JOB_MISSED:
                alerts.put_nowait(Alert("missed", event.job_id, event.scheduled_run_time.isoformat()))
        elif isinstance(event, JobSubmissionEvent) and event.code == EVENT_JOB_MAX_INSTANCES:
            alerts.put_nowait(Alert("overlap", event.job_id, event.scheduled_run_times[-1].isoformat()))

    return on_event
```

---

## 6. misfire_grace_time / coalesce / max_instances (`p03`, `p06`, pytest L4)

How it works (source `schedulers/base.py::_process_jobs`, `executors/base.py::run_coroutine_job`, confirmed
by measurement): on each wakeup the scheduler collects every run time `<= now` for a due job; with
`coalesce=True` it keeps only the **latest**; then *inside the executor, when the run actually starts*, each
kept run time older than `misfire_grace_time` seconds becomes `EVENT_JOB_MISSED` instead of a call.

Backlog of 4 slots at -6.5, -4.5, -2.5, -0.5 s:

| coalesce | grace | job calls | MISSED events |
|---|---|---|---|
| True | 1 (library default) | 1 (the -0.5 s slot) | 0 |
| False | 1 | 1 | 3 |
| False | 5 | 3 | 1 |
| False | None | 4, back-to-back, sequentially in ONE task | 0 |
| True | None | 1 | 0 |

Backlog of 2 slots at -7.5, -2.5 s: `coalesce=True, grace=1` -> **0 calls, 1 MISSED** (coalesce does not rescue
a late run); `grace=60` or `None` -> 1 call.

- Coalesced-away slots produce **no event at all**.
- After a miss, `next_run_time` is simply the next regular slot.
- `job_defaults={"misfire_grace_time": 30, "coalesce": True, "max_instances": 1}` on the scheduler is applied
  to every job; per-job arguments override (`misfire_grace_time=None, max_instances=3` verified).
- `max_instances` (job takes 0.7 s, fires every 0.2 s): with 1 -> peak concurrency 1, skipped slots raise
  `EVENT_JOB_MAX_INSTANCES` (6 of them) and are **dropped, not queued** — nothing is replayed when the slow run
  ends, the job simply fires again on the next grid slot. With 2 -> peak concurrency 2.
  Log: `apscheduler.scheduler WARNING Execution of job "..." (id: slow) skipped: maximum number of running instances reached (1)`.
- `max_instances` is counted per job id. A separate "manual run" job id would NOT be protected against
  overlapping the scheduled job; `modify_job(id, next_run_time=now)` keeps the protection (section 7).

Recommended explicit settings (design recommendation, exercised in the pytest suite):

```python
JOB_DEFAULTS = {"coalesce": True, "max_instances": 1, "misfire_grace_time": 60}
# pre_market: misfire_grace_time=20*60; intraday (5 min grid): 60; close: 2*60*60
```

Reason for a grace smaller than the intraday period: with `coalesce=True` a stall collapses into the latest
slot; `grace=60` means "run it if we are back within a minute of a slot, otherwise wait for the next slot and
raise a `missed` alert" (verified in `test_l4_stall_is_coalesced_or_missed_according_to_grace`).

---

## 7. Runtime control and reading next_run_time (`p04`, `p12`, `p09` part 4)

- **Before `start()`** jobs are *pending*: `job.pending is True`, `job.next_run_time` raises `AttributeError`,
  values coming from `job_defaults` (`coalesce`, ...) are not on the job yet (`hasattr` False); explicitly passed
  ones are. `get_jobs()` returns the pending jobs. `str(job)` ends with `, pending)`.
- After `start()`: `job.next_run_time` is an aware datetime (`tzinfo == ZoneInfo('Asia/Seoul')`).
  With MemoryJobStore `sched.get_job(id) is job` (the same object, so the handle stays live) — until the job is
  replaced or removed, after which the old handle is stale (it still shows a `next_run_time`; `remove()`/
  `pause()` on it raise `JobLookupError`).
- **Paused job == `next_run_time is None`.** `pause_job`/`resume_job` return the Job; pausing twice or resuming
  a running job is harmless; unknown id -> `JobLookupError`.
- A paused recurring job does not replay skipped slots on resume (next_run_time = next future slot).
- `resume_job` on a paused **date** job whose `run_date` already passed does NOT remove it: it becomes due
  immediately and the misfire rule decides (0.2 s late with grace 1 -> ran; 1.4 s late -> `EVENT_JOB_MISSED`;
  `misfire_grace_time=None` -> ran). `resume_job` returns `None` and removes the job only when the trigger is
  really exhausted (interval with a passed `end_date`).
- `reschedule_job(id, trigger="cron", ...)` (alias form inherits scheduler tz) / `job.reschedule(CronTrigger(..., timezone=KST))`
  recompute `next_run_time`. **Rescheduling a paused job un-pauses it.**
- `job.modify(trigger=...)` alone leaves `next_run_time` **stale** -> always use `reschedule_job` for trigger
  changes. `modify` accepts `name, max_instances, misfire_grace_time, coalesce, next_run_time, args, kwargs, func, ...`;
  `id` cannot be changed (`ValueError`); unknown attribute -> `AttributeError`; a naive `next_run_time` is read
  in the **scheduler** tz.
- Duplicate id on a running scheduler -> `ConflictingIdError`; `replace_existing=True` swaps in a **new Job
  object** (and resets `name` to the function name unless given again).
- `pause_job`, `remove_job` and `scheduler.pause()` never interrupt an instance that is already running; it
  finishes and its `EVENT_JOB_EXECUTED` is still delivered (`out_p12.txt`).
- Scheduler-wide `pause()`: state `STATE_PAUSED` (2), `.running` stays True, no job is submitted, jobs keep a
  stale `next_run_time` in the past; jobs can be added while paused; `resume()` processes the backlog with the
  normal coalesce/misfire rules (4 skipped 0.2 s slots -> 1 run). `start(paused=True)` also works.
- **Run now** (`modify_job(id, next_run_time=datetime.now(sched.timezone))`): fires once immediately, then
  `next_run_time` returns to the regular cron slot; if the job was paused it is **un-paused**; if an instance
  is already running the manual fire is dropped with `EVENT_JOB_MAX_INSTANCES`.
- Lifecycle errors: `start()` twice -> `SchedulerAlreadyRunningError`; `shutdown()`/`pause()` on a stopped
  scheduler -> `SchedulerNotRunningError`; `remove_job` twice -> `JobLookupError`.
- Calling `add_job` from a worker thread while the loop runs works; the coroutine job still runs on
  `MainThread` (`wakeup` uses `call_soon_threadsafe`).

Dashboard payload (verbatim from the recipe; works before and after start):

```python
def job_rows(sched: AsyncIOScheduler) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for job in sched.get_jobs():
        nrt: datetime | None = getattr(job, "next_run_time", None)  # attribute missing while pending
        rows.append(
            {
                "id": job.id,
                "name": job.name,
                "trigger": str(job.trigger),
                "next_run_time": nrt.isoformat() if nrt else None,
                "paused": (not job.pending) and nrt is None,
                "pending": job.pending,
            }
        )
    return rows
```

Example row: `{'id': 'intraday', 'name': 'intraday loop', 'next_run_time': '2026-12-23T09:00:00+09:00', 'paused': False, 'trigger': "cron[day_of_week='mon-fri', hour='9-14', minute='*/5']"}`.
`get_jobs()` order = by `next_run_time`, paused last. Verified over HTTP through FastAPI + uvicorn on port 0
(`GET /jobs`, `POST /jobs/{id}/pause|resume|run`, 404 via `JobLookupError`).

---

## 8. Shutdown with running coroutine jobs (`p05`, `p09`, `p10`)

Observed behaviour:

| Fact | Evidence |
|---|---|
| `shutdown()` is a plain function returning `None` in ~0 ms; the real work is queued with `call_soon_threadsafe` | `sched.running` is still **True** in the same loop turn, False after `await asyncio.sleep(0)` |
| `wait=True` is ignored by `AsyncIOExecutor`: every in-flight coroutine job is **cancelled** | trace `['start', 'cancelled', 'finally']`; source comment "There is no way to honor wait=True without converting this method into a coroutine method" |
| the cancellation is reported as `EVENT_JOB_ERROR` with `exception=CancelledError`, delivered **after** `EVENT_SCHEDULER_SHUTDOWN`, plus an ERROR log with traceback | last two events `['EVENT_SCHEDULER_SHUTDOWN', 'EVENT_JOB_ERROR']` |
| `run_coroutine_job` catches `BaseException`, so a job that swallows `CancelledError` keeps running after shutdown and even reports `EVENT_JOB_EXECUTED` | trace `['cancel swallowed', 'kept going']` |
| with `coalesce=False` and several due run times, cancellation kills only the current run; the remaining run times are **still executed after shutdown** | job function started 3 times |
| a thread (`def`) job cannot be cancelled: the thread finishes, but **no** EXECUTED/ERROR event is ever dispatched; log `apscheduler.executors.default ERROR Error running job thr` | part D |
| `shutdown()` from inside a coroutine job works (kill switch); the calling job gets `CancelledError` at its next `await`; later jobs never run | part F |
| after shutdown the MemoryJobStore is emptied (`get_jobs() == []`); `start()` again works but jobs must be re-registered | part G |
| `start()` right after `shutdown()` in the same loop turn -> `SchedulerAlreadyRunningError`; a second `shutdown()` in the same turn raises nothing to the caller but a `SchedulerNotRunningError` lands in the loop exception handler | part G |
| `add_job` on a stopped scheduler silently creates a pending job that never runs | part H |
| `asyncio.run()` returning without `shutdown()`: exit code 0, in-flight job gets `CancelledError` at loop teardown (ERROR log), `sched.running` stays True (stale) | `p09` part 1 |
| a scheduler left running on a closed loop cannot be restarted (`SchedulerAlreadyRunningError`) nor shut down (`RuntimeError: Event loop is closed`); a properly shut down one can be reused in a new loop | `p09` part 5 |

Graceful drain recipe (verbatim from `p05_shutdown.py`, case E; `clean=True in 0.27 s`, the in-flight job
finished, no new runs were submitted during the drain):

```python
inflight: set[asyncio.Task] = set()

def tracked(fn):
    """Wrap a coroutine function so its running task is registered (must stay `async def`)."""

    async def wrapper(*a, **kw):
        task = asyncio.current_task()
        inflight.add(task)
        try:
            return await fn(*a, **kw)
        finally:
            inflight.discard(task)

    wrapper.__name__ = fn.__name__
    return wrapper

async def graceful_stop(scheduler: AsyncIOScheduler, timeout: float) -> bool:
    if not scheduler.running:
        return True
    scheduler.pause()  # 1. no new submissions (already running jobs continue)
    pending = set(inflight)
    clean = True
    if pending:
        _, still = await asyncio.wait(pending, timeout=timeout)  # 2. drain
        clean = not still
    scheduler.shutdown(wait=False)  # 3. cancels whatever is left
    await asyncio.sleep(0)  # 4. let the deferred _shutdown run so `running` flips
    return clean
```

Private alternative without the wrapper (works in 3.11.4, private API):
`set(sched._lookup_executor("default")._pending_futures)` -> the in-flight `Task` objects.

SIGTERM (what `docker stop` sends), standalone asyncio process (`p09` part 2): `loop.add_signal_handler(SIGTERM, stop.set)`
-> `await stop.wait()` -> `pause()` -> drain -> `shutdown(wait=False)` -> exit code 0, stdout
`ready | cycle start | signal received | cycle committed | drained clean: True | running: False`.

Scheduler inside FastAPI lifespan under `uvicorn.Server.serve()` (`p10_uvicorn_sigterm.py`): the lifespan
shutdown part runs on SIGTERM and the drain works (`cycle committed | drained clean: True | lifespan down, scheduler running: False`).
**But** uvicorn re-raises the captured signal after `serve()` returns: with default signal handlers the
process dies right there with exit code **-15** and code after `await server.serve()` never runs; with our own
`loop.add_signal_handler` installed before `serve()` the process exits 0 and the code after `serve()` runs.
-> Put the scheduler drain **inside the lifespan** (or install your own handlers first).

Verified lifespan (verbatim from the child program in `p10`):

```python
@asynccontextmanager
async def lifespan(app):
    sched = AsyncIOScheduler(timezone=KST, job_defaults={"misfire_grace_time": 60, "coalesce": True, "max_instances": 1})
    sched.start()
    sched.add_job(order_cycle, "interval", seconds=30, id="cycle", next_run_time=datetime.now(KST))
    print("lifespan up", flush=True)
    try:
        yield
    finally:
        sched.pause()
        if inflight:
            _, still = await asyncio.wait(set(inflight), timeout=10)
            print("drained clean:", not still, flush=True)
        sched.shutdown(wait=False)
        await asyncio.sleep(0)
        print("lifespan down, scheduler running:", sched.running, flush=True)
```

uvloop: everything above behaves the same on `uvloop.Loop` (`asyncio.run(..., loop_factory=uvloop.new_event_loop)`):
coroutine jobs on MainThread, sync jobs on `uvloop_0`, interval ticks, cron `next_run_time`, shutdown.

---

## 9. A blocked event loop (`p06_blocked_loop.py`)

Setup: a "blocker" job starts at +0.1 s and occupies 2.0 s; a "victim" one-off is due at +0.5 s.

| blocker | victim grace | victim |
|---|---|---|
| `async def` calling `time.sleep(2)` | default 1 s | **never runs** — `EVENT_JOB_MISSED` (lag 1.6 s), WARNING `... was missed by 0:00:01.6` |
| same | 30 | runs late at +2.1 s (lag 1.6 s) |
| same | None | runs late at +2.1 s |
| `await asyncio.to_thread(time.sleep, 2)` | default | on time (+0.5 s) |
| plain `def` job (thread pool) | default | on time (+0.5 s) |

Recurring 0.5 s victim across the same 2 s stall (slots +0.5, +1.0, +1.5, +2.0):
- `coalesce=True`, default grace: **one** run at +2.1 s (latest slot, 0.1 s old), then normal.
- `coalesce=False`, default grace: 2 MISSED + the fresh slots run.
- `coalesce=False`, `grace=None`: all 4 replayed back-to-back at +2.1 s (burst — dangerous for order loops).

Detection:
- With `coalesce=True` an APScheduler heartbeat job **hides** the stall: the reported `scheduled_run_time` is
  the latest slot (worst lag seen 0.0 s for a 1.5 s stall). With `coalesce=False, misfire_grace_time=None` the
  lag is visible (1.4 s) but every slot is replayed.
- Robust and scheduler-independent (verbatim, detected `[1.45]` for a 1.5 s stall):

```python
async def loop_lag_monitor(interval: float, threshold: float):
    loop = asyncio.get_running_loop()
    while True:
        t = loop.time()
        await asyncio.sleep(interval)
        lag_s = loop.time() - t - interval
        if lag_s > threshold:
            stalls.append(round(lag_s, 2))
```

- asyncio debug mode (`loop.set_debug(True)`, `loop.slow_callback_duration = 0.3`) logs on logger `asyncio`:
  `Executing <Task ... coro=<run_coroutine_job() ...> took 0.6xx seconds` — it names APScheduler's
  `run_coroutine_job`, not your job function, so it tells you *that* a job blocked, not *which*.

Consequences for this project: every blocking call (sync SQLite, `requests`, CPU-heavy pandas, a sync SDK)
inside a coroutine job must go through `asyncio.to_thread` / an async client; the scheduler shares its loop
with the WebSocket reader, the Telegram poller and uvicorn.

---

## 10. One-off date jobs (`p07_date_jobs.py`)

- `run_date` forms via the alias `"date"`: aware KST datetime; aware UTC datetime (same instant, kept in UTC);
  **naive datetime -> read in the scheduler tz**; string `"2026-12-23 08:50:00"` -> scheduler tz. A
  `DateTrigger(run_date=naive)` **instance** uses the host tz (9 h off).
- Lifecycle: runs once, then the job is removed (`get_job(id) is None`); events
  `JOB_ADDED, JOB_REMOVED, JOB_SUBMITTED, JOB_EXECUTED`. Old handles are stale (`JobLookupError`).
- `add_job(func)` with no trigger, or `"date"` without `run_date`, runs **immediately** (run_date = now).
- `run_date` in the past: 0.5 s ago -> runs (within the 1 s default grace); 5 s ago -> `EVENT_JOB_MISSED`, never
  runs; 5 s ago with `misfire_grace_time=None` -> runs.
- **Trap**: `add_job(func)` *before* `start()` fixes `run_date` at add time; if `start()` comes 1.2 s later the
  job is MISSED and never runs. Add "run at boot" jobs after `start()` or with `misfire_grace_time=None`.
- Cancel before it fires: `remove_job(id)`; wrap in `try/except JobLookupError` because the job vanishes once
  it has fired.
- Idempotent re-arm: stable id + `replace_existing=True` (without it `ConflictingIdError`). Moving an armed
  one-off: `reschedule_job(id, trigger="date", run_date=...)`.
- Several one-offs at the same instant all start concurrently. Their start order is not insertion order:
  MemoryJobStore keeps jobs "sorted by next_run_time and job id" (source comment), so with auto uuid ids it
  varies per run (observed `start:2, start:0, start:1` in one run and `start:0, start:1, start:2` in another).
- Precision: fired about 1 ms after a microsecond-precision `run_date` (1.1 ms measured).
- Far-future one-offs live only in memory (lost on restart) -> persist the intent in SQLite and re-arm at boot.

---

## 11. Testing approach (`p08_testing/`, 18 tests, 0.20 s total)

Project settings mirrored: `asyncio_mode = auto`, `asyncio_default_fixture_loop_scope = function`, `timeout = 60`.

Four layers, cheapest first:

1. **L1 trigger math** — sync tests, no loop: `fire_times(trigger, start, n)` and
   `trigger.get_next_fire_time(None, now)` with `pytest.mark.parametrize`.
2. **L2 schedule table** — `build_scheduler(...)` is a pure function (the `AsyncIOScheduler` constructor and
   `add_job` need no running loop); assert on pending jobs: ids, `str(job.trigger)`, `job.trigger.timezone`,
   explicitly passed options, `sched._job_defaults`.
   `sched.start()` outside a loop -> `RuntimeError: no running event loop` (tested).
3. **L3 real scheduler, real clock** — async fixture starts the scheduler inside the test's loop and always
   shuts it down (`shutdown(wait=False)` + `await asyncio.sleep(0)`). Fire jobs deterministically with
   `run_now()` / a date job, and await completion through a listener-based `Recorder.settle()` instead of
   sleeping blindly. Covered: defaults resolved after start, run-now keeps the schedule, run-now un-pauses,
   job error -> alert and job stays scheduled, overlap -> `EVENT_JOB_MAX_INSTANCES` and nothing replayed,
   shutdown cancellation not alerted, one-off awaited through a Future.
4. **L4 real scheduler, fake clock** — replace `datetime` in the only two modules that call `datetime.now()`
   during processing, then drive `_process_jobs()` with the public `scheduler.wakeup()`:

```python
class FakeClock:
    """Wall clock replacement for the two APScheduler modules that call datetime.now()."""

    def __init__(self, start: datetime) -> None:
        assert start.tzinfo is not None
        self.current = start

    def now(self, tz=None) -> datetime:  # same call shape as datetime.now
        return self.current.astimezone(tz) if tz is not None else self.current.replace(tzinfo=None)

    def set(self, when: datetime) -> None:
        assert when >= self.current, "the clock only moves forward"
        self.current = when

    def advance(self, **delta) -> None:
        self.current += timedelta(**delta)


@pytest.fixture
def fake_clock(monkeypatch) -> FakeClock:
    clock = FakeClock(datetime(2026, 12, 22, 8, 0, tzinfo=KST))  # Tuesday 08:00 KST
    # Both modules do `from datetime import datetime` and only ever call `datetime.now(tz)`.
    monkeypatch.setattr("apscheduler.schedulers.base.datetime", clock)
    monkeypatch.setattr("apscheduler.executors.base.datetime", clock)
    return clock


async def tick_to(sched: AsyncIOScheduler, rec: Recorder, clock: FakeClock, when: datetime) -> None:
    clock.set(when)
    sched.wakeup()  # thread-safe, queued on the loop; _process_jobs() runs on the next turn
    await rec.settle()
```

   `Recorder` (verbatim):

```python
class Recorder:
    """Collects job events and lets a test await 'all submitted runs have finished'."""

    MASK = EVENT_JOB_SUBMITTED | EVENT_JOB_EXECUTED | EVENT_JOB_ERROR | EVENT_JOB_MISSED | EVENT_JOB_MAX_INSTANCES

    def __init__(self, sched: AsyncIOScheduler) -> None:
        self.events: list = []
        self._open = 0
        self._idle = asyncio.Event()
        self._idle.set()
        sched.add_listener(self._on_event, self.MASK)

    def _on_event(self, event) -> None:
        self.events.append(event)
        if event.code == EVENT_JOB_SUBMITTED:
            self._open += len(event.scheduled_run_times)
            self._idle.clear()
        elif event.code in (EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, EVENT_JOB_MISSED):
            self._open -= 1
            if self._open == 0:
                self._idle.set()

    async def settle(self, timeout: float = 5.0) -> None:
        await asyncio.sleep(0)  # let the queued scheduler.wakeup() run _process_jobs()
        await asyncio.wait_for(self._idle.wait(), timeout)
```

   Results with the fake clock:
   - a whole trading day (481 one-minute ticks, Tue 08:00 -> 16:00) in well under a second:
     `pre_market` x1 at 08:30, `intraday` x79 (09:00 .. 15:30), `close` x1 at 15:40, zero MISSED, next intraday
     run Wed 09:00;
   - a weekend (48 hourly ticks Sat+Sun) is silent, next pre-market Mon 08:30;
   - jumping 08:00 -> 09:00 in one step makes the 08:30 pre-market MISSED (30 min late > 20 min grace) — the fake
     clock reproduces real misfire logic, so tick through the slots you care about;
   - 12-minute stall: slots 09:05 and 09:10 collapse to 09:10, 120 s old > grace 60 -> `missed` alert, no run;
     coming back at 09:20:30 -> exactly one run for the 09:20 slot;
   - late boot at 08:33: nothing is replayed; the explicit catch-up
     (`modify_job("pre_market", next_run_time=<08:30 slot>)`) runs it once (180 s late, grace 1200 s) and the
     schedule continues with Wed 08:30.

   Limits of the fake clock: it relies on two module attributes (`apscheduler.schedulers.base.datetime`,
   `apscheduler.executors.base.datetime`) — fine while pinned to 3.11.x, re-check on upgrade. `IntervalTrigger`
   without `start_date` and `DateTrigger` without `run_date` read the real clock in their constructors (their
   own modules are not patched) -> pass explicit dates in fake-clock tests. The real loop timer still exists
   (armed with a real-seconds delay derived from the fake clock) but never matters in sub-second tests.
   `time-machine` / `freezegun` as alternatives: **UNTESTED** (not installed, not needed).

- One scheduler object per test; never share a started scheduler across event loops (section 8).
- `caplog` shows `apscheduler.executors.default` WARNING lines for misses, useful for assertions.

---

## 12. Reference schedule table (verbatim from `p08_testing/sched_recipe.py`, exercised by all L2-L4 tests)

```python
KST = ZoneInfo("Asia/Seoul")
JOB_DEFAULTS = {"coalesce": True, "max_instances": 1, "misfire_grace_time": 60}

def intraday_trigger(step_min: int = 5) -> OrTrigger:
    """Mon-Fri 09:00 .. 15:30 KST inclusive, every `step_min` minutes."""
    return OrTrigger(
        [
            CronTrigger(day_of_week="mon-fri", hour="9-14", minute=f"*/{step_min}", timezone=KST),
            CronTrigger(day_of_week="mon-fri", hour=15, minute=f"0-30/{step_min}", timezone=KST),
        ]
    )

def build_scheduler(
    *, pre_market: JobFn, intraday: JobFn, close: JobFn, alerts: asyncio.Queue[Alert]
) -> AsyncIOScheduler:
    """Pure construction: no running loop needed, nothing starts until .start()."""
    sched = AsyncIOScheduler(timezone=KST, job_defaults=JOB_DEFAULTS)
    sched.add_job(
        pre_market,
        CronTrigger(day_of_week="mon-fri", hour=8, minute=30, timezone=KST),
        id="pre_market",
        name="장전 루프",
        misfire_grace_time=20 * 60,
    )
    sched.add_job(intraday, intraday_trigger(5), id="intraday", name="장중 루프", misfire_grace_time=60)
    sched.add_job(
        close,
        CronTrigger(day_of_week="mon-fri", hour=15, minute=40, timezone=KST),
        id="close",
        name="마감 루프",
        misfire_grace_time=2 * 60 * 60,
    )
    sched.add_listener(
        make_listener(alerts),
        EVENT_JOB_ERROR | EVENT_JOB_MISSED | EVENT_JOB_MAX_INSTANCES | EVENT_JOB_EXECUTED,
    )
    return sched

def run_now(sched: AsyncIOScheduler, job_id: str) -> None:
    """'Run now' button: fire the job once immediately, keep its normal schedule afterwards."""
    sched.modify_job(job_id, next_run_time=datetime.now(sched.timezone))
```

The clock times (08:30 / 09:00-15:30 / 15:40) and the grace values are placeholders chosen for the probes;
the real session times and the special-session rules belong to the market-rules notes, not to this library note.

Boot catch-up helper (verbatim from the test, executed):

```python
def missed_slot_today(trigger: CronTrigger, now: datetime) -> datetime | None:
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    first_today = trigger.get_next_fire_time(None, midnight)
    return first_today if first_today is not None and midnight <= first_today <= now else None
```

Logging: loggers `apscheduler.scheduler` (INFO add/remove, DEBUG every wakeup, WARNING max-instances skip, ERROR
listener failures) and `apscheduler.executors.default` (INFO `Running job ...` / `executed successfully` per run,
WARNING misses, ERROR job exceptions with traceback). 3.11.4 messages include `(id: <job id>)`.

---

## 13. DO / DO NOT

DO
- `AsyncIOScheduler(timezone=KST, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": <explicit>})`.
- Pass `timezone=KST` to every trigger instance; pass aware datetimes everywhere.
- Use `day_of_week="mon-fri"` (names), never crontab numbers.
- Use `OrTrigger` (or a guard inside the job) for 09:00..15:30; test the table with `fire_times`.
- Give every job a stable `id` and a human `name`; use `replace_existing=True` when re-registering.
- Write jobs as real `async def`; offload blocking work with `asyncio.to_thread`.
- Call `start()` inside the running loop (FastAPI lifespan / `async def main`), add "run at boot" jobs after `start()`.
- Stop with: `pause()` -> await in-flight tasks -> `shutdown(wait=False)` -> `await asyncio.sleep(0)`.
- Treat `EVENT_JOB_ERROR` with `CancelledError` as shutdown noise; alert on other errors, on `EVENT_JOB_MISSED`
  and on `EVENT_JOB_MAX_INSTANCES`.
- Use `reschedule_job` for trigger changes; read `next_run_time is None` as "paused".
- Catch `JobLookupError` around `remove_job`/`pause_job`/`resume_job` (HTTP 404 in the dashboard API).
- Check the trading calendar inside each job (cron fires on holidays).
- Keep an independent `loop_lag_monitor` task; record run history in SQLite yourself (APScheduler keeps none).
- Wrap each job body in its own try/except for domain handling; the listener is only the last safety net.

DO NOT
- Do not rely on `misfire_grace_time` default (1 s), nor set `misfire_grace_time=None` together with
  `coalesce=False` on order-placing loops (burst replay after a stall, and continued execution after shutdown).
- Do not construct `CronTrigger(...)`/`DateTrigger(...)` without `timezone`.
- Do not use `hour="9-15", minute="*/5"` and assume it stops at 15:30.
- Do not register `async def` listeners, lambdas returning coroutines, or sync wrappers around coroutines.
- Do not expect `shutdown(wait=True)` to wait, or `scheduler.running` to be False right after `shutdown()`.
- Do not call `shutdown()` twice in one loop turn, or `start()` right after `shutdown()` without yielding.
- Do not swallow `asyncio.CancelledError` in job code (the job would outlive the scheduler).
- Do not call `sys.exit()` in a job (swallowed) — signal the main task instead.
- Do not use `job.modify(trigger=...)` (stale `next_run_time`).
- Do not keep Job handles of one-off or replaced jobs; look them up by id.
- Do not use a separate job id for manual runs if overlap with the scheduled run must be prevented.
- Do not block the loop with `time.sleep`, sync HTTP or sync DB calls inside coroutine jobs.
- Do not expect missed slots to be replayed after a restart (MemoryJobStore), and do not put cleanup code after
  `await uvicorn.Server.serve()` unless you installed your own signal handlers first.
- Do not share one started scheduler across event loops (tests!).
- Do not upgrade to APScheduler 4 alphas.

---

## 14. Probe scripts (all under `docs/research/l3_apscheduler/`)

Run each with `/home/user/Jeju-AI-agent/.venv/bin/python <script>`; outputs captured next to them.

| Script | Output | Topic |
|---|---|---|
| `p01_cron_trigger.py` | `out_p01.txt` | cron math, Asia/Seoul, weekday-only, minute steps, OrTrigger, from_crontab, tz traps, jitter, holidays (leftover from an interrupted run; reviewed and re-executed in this session) |
| `p02_coroutine_events.py` | `out_p02.txt` | coroutine vs thread jobs, EXECUTED/ERROR events, listener threads, listener exceptions, async-listener trap, eager validation (leftover, reviewed, re-executed) |
| `p03_misfire_coalesce_maxinst.py` | `out_p03.txt` | misfire_grace_time x coalesce matrix, job_defaults, max_instances, MAX_INSTANCES event shape (leftover, reviewed, re-executed) |
| `p04_runtime_control.py` | `out_p04.txt` | pending jobs, next_run_time, pause/resume/reschedule/modify/remove, replace_existing, get_jobs/print_jobs, scheduler pause/resume, lifecycle errors |
| `p05_shutdown.py` | `out_p05.txt` | shutdown with in-flight coroutine/thread jobs, deferred shutdown, cancel semantics, drain recipe, kill switch, restart |
| `p06_blocked_loop.py` | `out_p06.txt` | blocked loop vs grace/coalesce, to_thread, lag metrics, watchdogs, asyncio debug, add_job from a thread |
| `p07_date_jobs.py` | `out_p07.txt` | one-off date jobs: run_date forms, lifecycle, run-now, past dates, cancel, re-arm, pending-then-late-start trap |
| `p08_testing/sched_recipe.py`, `p08_testing/test_p08_scheduler.py`, `p08_testing/pytest.ini` | `out_p08.txt` | reference schedule table + listener; 18 pytest tests (L1..L4, fake clock). Run: `cd p08_testing && /home/user/Jeju-AI-agent/.venv/bin/python -m pytest -v` |
| `p09_lifecycle.py` | `out_p09.txt` | loop exit without shutdown, SIGTERM drain, uvloop, FastAPI lifespan + uvicorn on port 0 + httpx, scheduler across loops, SystemExit in a job |
| `p10_uvicorn_sigterm.py` | `out_p10.txt` | uvicorn + lifespan-owned scheduler under SIGTERM, default vs own signal handlers |
| `p11_misc.py` | `out_p11.txt` | event constants/classes, coroutine detection table, log lines |
| `p12_remove_while_running.py` | `out_p12.txt` | pause_job / remove_job / scheduler.pause do not interrupt a running instance |
| — | `out_versions.txt` | `pip index versions apscheduler --pre`, PyPI upload dates |

Other directories there: `sdist_dl/` (APScheduler 3.11.4 sdist from PyPI, only `docs/*.rst` and `README.rst`
extracted and read), `pipvenv/` (empty leftover venv from the interrupted run, unused).

Nothing under `/home/user/Jeju-AI-agent` was created or modified (`git status --short` empty).

---

## 15. Not verified / open

- **UNTESTED**: persistent job stores (`SQLAlchemyJobStore`; sqlalchemy is not installed). The design here assumes
  MemoryJobStore + re-registration at boot + our own SQLite run log.
- **UNTESTED**: behaviour when the wall clock steps (NTP correction) or the VM is suspended. From the source the
  wakeup timer is `loop.call_later(wait_seconds)` (monotonic), so a forward wall-clock step makes the job late
  by the step size and subject to `misfire_grace_time`.
- **UNTESTED**: `time-machine` / `freezegun` with APScheduler (the in-repo `FakeClock` covers the need).
- **UNTESTED**: thread-pool saturation delaying plain `def` jobs past their grace (documented in the upstream user guide).
- **UNTESTED**: `AsyncIOScheduler(event_loop=...)` option and `AndTrigger`.
- Real KRX session times, half-days and delayed-open days are outside this note (market-rules notes / official
  calendar); cron cannot express them, so the job-level calendar guard is mandatory.

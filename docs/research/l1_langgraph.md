# l1_langgraph — LangGraph 1.3.5 + langgraph-checkpoint-sqlite 3.2.0 (verified by execution)

Verified 2026-12-22 against the shared venv `/home/user/Jeju-AI-agent/.venv` (nothing installed or changed there).

| package | version |
|---|---|
| Python | 3.13.18 (sqlite lib 3.55.0) |
| langgraph | 1.3.5 |
| langgraph-checkpoint | 4.4.1 |
| langgraph-checkpoint-sqlite | 3.2.0 |
| langgraph-prebuilt | 1.2.0 |
| langchain-core | 1.9.6 (hard dependency of langgraph; no `langchain` / `langchain-anthropic` installed or needed) |
| aiosqlite | 0.22.1 |
| ormsgpack | 1.13.1 |
| pydantic | 2.14.4 |
| anthropic | 2.24.0 (built on `httpx2` 2.18.1, not `httpx`) |

Everything below was executed in this session unless marked **UNTESTED**. Probe scripts and their captured
outputs are in `docs/research/l1_langgraph/` (list at the end).
Snippets are excerpts of those scripts; the `# ->` comments are the real captured output.

---

## 0. The ten facts that should shape the design

1. **LangGraph is at-least-once, never exactly-once.** After a failure/crash, the node that did not finish
   re-runs from its first line. Even a `@task` result and even `durability="sync"` do not close the window
   (a hard kill right after the side effect re-executes it — probe p11). Order placement therefore needs our
   own idempotency: a client order key in graph state + an `orders` row committed *before* the broker call +
   reconcile-instead-of-resend on re-entry (skeleton verified in p12).
2. **Resume = same `thread_id` + input `None`.** Only unfinished nodes of the failed superstep re-run; nodes that
   completed in that superstep are not re-run (their writes are saved as "pending writes"). Passing a *new input*
   instead of `None` restarts from `START` on top of the saved state and discards those pending writes.
3. **Default durability is `"async"`**; a hard process death can lose the last 1–2 checkpoints so that
   already-finished nodes re-run. Use `durability="sync"` for any graph with side effects. `"exit"` persists
   nothing until the run ends: a crash leaves no checkpoint at all.
4. **`interrupt()` re-executes the whole node from the top on resume.** Keep interrupting nodes free of side
   effects before the `interrupt()` call (put the side effect in a later node).
5. **`Command(resume=None)` crashes** (`UnboundLocalError` inside langgraph 1.3.5) and **`Command(resume={})`
   does not resume** (re-interrupts). Always resume with a non-empty dict such as `{"approved": True}`.
6. **`default_retry_on` does not retry `TimeoutError`, `OSError`, `RuntimeError`, `ValueError`, or httpx 4xx
   (incl. 429).** It retries `ConnectionError`, httpx 5xx, `NodeTimeoutError` and any other custom exception.
   Give every `RetryPolicy` an explicit `retry_on`.
7. **Node `timeout=` only works on async nodes** and raises `langgraph.errors.NodeTimeoutError`, which is *not* a
   subclass of `TimeoutError`.
8. **Serialization**: Decimal, datetime/date/time/timedelta, UUID, set/frozenset, Enum, dataclass, Pydantic
   models all round-trip. But tuples come back as lists, `ZoneInfo` tz comes back as a fixed-offset `timezone`,
   Enum/date dict *keys* come back as plain `str`, ints beyond 64 bit and Decimal dict keys fail to serialize.
   App-defined types log an "unregistered type ... will be blocked in a future version" warning once per type.
9. **Checkpoint DB grows O(steps × state size)**: every superstep stores a full snapshot of all channels.
   `AsyncSqliteSaver` implements `adelete_thread` only (`aprune`, `adelete_for_runs`, `acopy_thread` raise
   `NotImplementedError`); deleted space is reclaimed only by `VACUUM`.
10. **Pydantic graph state can poison a thread**: node outputs are not validated when written, only when the next
    node's input is built. A bad value is checkpointed and then `aget_state`, `aupdate_state`, `ainvoke(None)` and
    `ainvoke(new_input)` all raise `ValidationError`. Use `TypedDict` for the graph state and Pydantic models for
    the *values* inside it.

---

## 1. Imports (exact paths, all executed)

```python
from langgraph.graph import END, START, StateGraph
from langgraph.types import (
    Command, Send, interrupt, Interrupt, Overwrite, RetryPolicy, TimeoutPolicy,
    StreamWriter, StateSnapshot, Durability, GraphOutput,
)
from langgraph.errors import (
    GraphRecursionError, NodeTimeoutError, GraphDrained, NodeError,
    InvalidUpdateError, EmptyInputError, GraphInterrupt, is_invalid_resume,
)
from langgraph.runtime import Runtime, RunControl          # Runtime[ContextT]
from langgraph.config import get_stream_writer, get_config
from langgraph.func import task, entrypoint
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langchain_core.runnables import RunnableConfig         # only LangChain import a node ever needs
```

Signatures read from the installed source:

```python
StateGraph(state_schema, context_schema=None, *, input_schema=None, output_schema=None)
StateGraph.add_node(name, action, *, defer=False, metadata=None, input_schema=None,
                    retry_policy: RetryPolicy | Sequence[RetryPolicy] | None = None,
                    cache_policy=None, error_handler=None, destinations=None,
                    timeout: float | timedelta | TimeoutPolicy | None = None, trace_policy=None)
StateGraph.compile(checkpointer=None, *, cache=None, store=None, interrupt_before=None,
                   interrupt_after=None, debug=False, name=None, transformers=None)
graph.ainvoke(input: dict | Command | None, config=None, *, context=None, stream_mode="values",
              print_mode=(), output_keys=None, interrupt_before=None, interrupt_after=None,
              durability: Literal["sync","async","exit"] | None = None, control: RunControl | None = None,
              version: Literal["v1","v2"] = "v1")
graph.astream(input, config=None, *, context=None, stream_mode=None, ..., durability=None, control=None,
              subgraphs=False, debug=None, version="v1")
RetryPolicy(initial_interval=0.5, backoff_factor=2.0, max_interval=128.0, max_attempts=3, jitter=True,
            retry_on=default_retry_on)      # max_attempts INCLUDES the first attempt
TimeoutPolicy(run_timeout=None, idle_timeout=None, refresh_on: Literal["auto","heartbeat"] = "auto")
StreamMode = Literal["values","updates","checkpoints","tasks","debug","messages","custom","tools"]
StateSnapshot: values, next, config, metadata, created_at, parent_config, tasks, interrupts
AsyncSqliteSaver(conn: aiosqlite.Connection, *, serde: SerializerProtocol | None = None)
AsyncSqliteSaver.from_conn_string(conn_string) -> async context manager   # no serde parameter
```

Node function signatures that work (all executed): `async def node(state)`, `(state, config: RunnableConfig)`,
`(state, runtime: Runtime[Ctx])`, `(state, writer: StreamWriter)`. A node returns a partial-state `dict`, a
`Command(update=..., goto=...)`, or `None`.

---

## 2. Minimal async StateGraph + AsyncSqliteSaver on a file (p01_basic.py)

```python
class TDState(TypedDict, total=False):
    symbol: str
    price: int
    log: Annotated[list[str], operator.add]   # reducer: append
    decision: str

async def fetch(state: TDState) -> dict:
    return {"price": 71000, "log": ["fetch"]}

async def decide(state: TDState) -> dict:
    return {"decision": "buy" if state["price"] < 72000 else "hold", "log": ["decide"]}

def route(state: TDState) -> Literal["order", "skip"]:
    return "order" if state["decision"] == "buy" else "skip"

b = StateGraph(TDState)
b.add_node("fetch", fetch); b.add_node("decide", decide); b.add_node("order", order); b.add_node("skip", skip)
b.add_edge(START, "fetch")
b.add_edge("fetch", "decide")
b.add_conditional_edges("decide", route, {"order": "order", "skip": "skip"})   # or a list: ["order", "skip"]
b.add_edge("order", END); b.add_edge("skip", END)

async with AsyncSqliteSaver.from_conn_string(DB) as saver:
    g1 = b.compile(checkpointer=saver)
    cfg1 = {"configurable": {"thread_id": "td-1"}}
    out1 = await g1.ainvoke({"symbol": "005930", "log": ["input"]}, cfg1)
# -> {'symbol': '005930', 'price': 71000, 'log': ['input', 'fetch', 'decide', 'order'], 'decision': 'buy'}  (a dict)
```

Proof of persistence, read with a separate plain `sqlite3` connection after the saver was closed:

```
journal_mode: ('wal',)
tables: [('checkpoints',), ('writes',)]
checkpoints: ('td-1', '', 5, 3668, 'msgpack')      # thread, ns, rows, bytes, type
writes channels: [('symbol','msgpack'), ('log','msgpack'), ('branch:to:fetch','null'), ('price','msgpack'), ...]
sample metadata: (b'{"source": "input", "step": -1, "parents": {}}',)
after reopen (new saver, new graph object): {'symbol': '005930', 'price': 71000, 'log': [...], 'decision': 'buy'} ()
```

History for a 3-node run = 5 checkpoints: `step -1 (source input, next __start__)`, `step 0 (next fetch)`,
`step 1`, `step 2`, `step 3 (next ())`. `aget_state_history` yields newest first.

Facts observed:

- Pydantic state (`StateGraph(PState)` with `PState(BaseModel)`): nodes receive a `PState` instance; nodes still
  return partial dicts; **`ainvoke` returns a plain `dict`** and `snapshot.values` is a `dict`, not the model.
  Bad *input* raises `pydantic.ValidationError` at invoke time.
- Calling `ainvoke` again with a new input on a *finished* thread starts a new run **on top of the saved state**:
  the reducer keeps accumulating (`log` became 8 entries). One logical run = one `thread_id`.
- With a checkpointer, a missing `thread_id` raises
  `ValueError: Checkpointer requires one or more of the following 'configurable' keys: thread_id, checkpoint_ns, checkpoint_id`.
- `saver.is_setup` is `False` after construction; tables are created lazily on first graph use.

### State rules (p12_state_rules.py)

```python
def merge_dict(left, right): return {**(left or {}), **(right or {})}
def keep_last_n(n):
    def reducer(left, right): return ((left or []) + (right or []))[-n:]
    return reducer

class S(TypedDict, total=False):
    log: Annotated[list[str], operator.add]
    quotes: Annotated[dict[str, int], merge_dict]
    recent: Annotated[list[int], keep_last_n(3)]
    plain: str
# -> {'log': ['in','a','b'], 'quotes': {'005930': 71000, '000660': 180000}, 'recent': [2, 3, 4], 'plain': 'a'}

return {"log": Overwrite(["reset"]), "quotes": Overwrite({})}     # bypass the reducer
# -> {'log': ['reset'], 'quotes': {}, ...}
```

- Two parallel nodes writing a key that has no reducer:
  `InvalidUpdateError: At key 'plain': Can receive only one value per step. Use an Annotated key to handle multiple values.`
- A node returning a key that is not in the schema is **silently ignored** (no error, value dropped).
- `StateGraph(Full, input_schema=In, output_schema=Out)` returns only the `Out` keys (`{'answer': 'ok:005930'}`).
- Channels with a reducer show up in the result with their empty default (`'quotes': {}, 'recent': []`) even
  when never written.

### Pydantic state poisoning (p12, p13_poisoned.py)

```
pydantic bad node output -> ValidationError raised when entering the NEXT node
   aget_state on the poisoned thread ALSO raises: ValidationError
   raw checkpoint channel_values: {'qty': 'not-an-int', 'tags': ['bad_writer-ran']}
   aget_state_history / aupdate_state(...) / aupdate_state(as_node=...) / ainvoke(None) / ainvoke({'qty': 2}): ValidationError
   replay from the step-0 checkpoint config: OK       # saver.alist(cfg) -> pick an earlier tuple.config -> ainvoke(None, that_config)
   adelete_thread then fresh run: OK
```

---

## 3. Crash and resume

### 3.1 A node raises (p02_crash_resume.py)

Graph: `START -> a -> (b, c in parallel) -> d -> END`; `c` performs a side effect and then raises.

```
run1 raised: RuntimeError('boom in c')
effects after run1: ['a', 'b', 'c:side-effect-before-failure']
[after failure] next=('c',) step=1 log=['in', 'a', 'b']
    task b: error=None result={'log': ['b']}
    task c: error="RuntimeError('boom in c')" result=None
writes rows: [..., ('log','msgpack'), ('join:b+c:d','msgpack'), ('__error__','msgpack')]
run2 (ainvoke(None, cfg), c still failing): effects ['c:side-effect-before-failure']      # only c re-ran
run3 (c fixed, ainvoke(None, cfg)): effects ['c:side-effect-before-failure', 'c:done', 'd']
run3 result: {'log': ['in', 'a', 'b', 'c', 'd']}
run4 (None on a finished thread): returns the final state, runs nothing
```

Exactly which nodes re-run after an exception:

| situation | re-runs on `ainvoke(None, same cfg)` | does not re-run |
|---|---|---|
| `c` failed, sibling `b` finished in the same superstep | `c` (from its first line), then `d` | `a`, `b` |
| `d` failed (single node in its superstep) | `d` only | `a`, `b`, `c` |
| new input instead of `None` on the failed thread | everything from `START` (`a,b,c,d`); `b`'s saved write is discarded; state accumulates: `['in','a','in-again','a','b','c','d']` | — |

- The exception is re-raised from `ainvoke` unchanged (`RuntimeError`), the thread stays resumable.
- `snapshot.values` after the failure already includes the successful sibling's write (`log=['in','a','b']`),
  `snapshot.next == ('c',)`, and `snapshot.tasks[i].error` holds the repr of the exception.
- `ainvoke(None)` with no checkpointer, or on a thread that has no checkpoint:
  `EmptyInputError: Received no input for __start__`.

### 3.2 The process dies mid-graph (p03_kill.py + p03_kill_child.py)

Same graph. Child process is killed while `c` is running; a fresh process then calls `ainvoke(None, cfg)`.
`run_sleep` = parent sends SIGKILL after `c` has been sleeping 0.5 s. `run_exit` = `c` calls `os._exit(137)`
on its first line (no `await` after the previous superstep, so background writes never get a chance).

| durability | kill mode | checkpoints in DB after kill | nodes executed by the resume | verdict |
|---|---|---|---|---|
| `sync` | SIGKILL while c awaits | steps -1, 0, 1 + b's pending write | `c`, `d` | ideal |
| `sync` | `os._exit` at top of c | steps -1, 0, 1, **no** pending write for b | `b`, `c`, `d` | b ran twice |
| `async` (default) | SIGKILL while c awaits | steps -1, 0, 1 + b's pending write | `c`, `d` | ideal |
| `async` (default) | `os._exit` at top of c | **only step -1** | `a`, `b`, `c`, `d` | a and b ran twice |
| `exit` | either | **none** | nothing: `EmptyInputError` | run is lost |

Conclusions:

- `sync` guarantees every *completed superstep* is on disk before the next superstep starts. `async` does not.
- No mode guarantees that a node which finished *inside the superstep that was interrupted* will not re-run
  (pending writes are saved in the background).
- With `exit`, a mid-run crash leaves no trace; the resume call raises `EmptyInputError`.

### 3.3 `@task` inside a node (p10_extras.py, p11_task_kill.py)

```python
from langgraph.func import task

@task
async def place_order(order_key: str) -> str:
    EFFECTS.append(f"TASK place_order({order_key})")
    return f"KRX-{order_key}"

async def order_then_confirm(state: S) -> dict:
    EFFECTS.append("node:top")
    order_no = await place_order("k1")          # result is saved as a '__return__' write
    EFFECTS.append("node:after-task")
    ok = interrupt({"confirm": order_no})
    ...
# run 1:              ['node:top', 'TASK place_order(k1)', 'node:after-task']
# ainvoke(None):      ['node:top', 'node:after-task']                       <- task NOT re-executed
# Command(resume=..): ['node:top', 'node:after-task', 'node:after-interrupt']
```

A task result is reused when the surrounding node re-executes (interrupt resume, node failure retry via
`None`). It is **not** a durability guarantee across process death:

| durability | process dies right after the task returned, no `await` in between | dies 0.3 s (one `await`) later |
|---|---|---|
| `sync` | task executed **2** times in total | 1 |
| `async` | task executed **2** times in total | 1 |
| `exit` | 1 execution, but the run cannot be resumed at all (`EmptyInputError`) | same |

Replaying from an older `checkpoint_id` (time travel / fork) also re-executes tasks and nodes:
`replay from old checkpoint_id -> effects: ['node:top', 'TASK place_order(k1)', 'node:after-task']`.

### 3.4 Cancellation, drain, lock errors

- `asyncio.Task.cancel()` on a running `ainvoke` (p10): the node receives `CancelledError`; the checkpoint of the
  last finished superstep stays (`next=('slow',)`, `log=['in','quick']`); `ainvoke(None)` re-runs the cancelled node.
- `asyncio.timeout(0.2)` around `ainvoke` (p05): `TimeoutError`, state `next=('slow',)`, resumable.
- Graceful shutdown (p05): `control = RunControl(); control.request_drain("sigterm")` stops at the next superstep
  boundary with `GraphDrained` (`e.reason == "sigterm"`); saved state `next=('s2',)`; `ainvoke(None, cfg)` continues.
  ```python
  control = RunControl()
  loop.call_later(0.05, control.request_drain, "sigterm")
  try:
      await graph.ainvoke({"log": []}, cfg, control=control)
  except GraphDrained as e: ...
  # -> drain -> GraphDrained reason: sigterm | saved log: ['s1'] next: ('s2',)
  # -> resume after drain -> {'log': ['s1', 's2']}
  ```
- If the checkpointer itself cannot write (`sqlite3.OperationalError: database is locked`), `ainvoke` raises that
  error and in the observed case (p08 6b) **no checkpoint existed** afterwards: `ainvoke(None)` gave
  `EmptyInputError`. A failed first write means the run must be restarted with its input.

### 3.5 Thread status from one `aget_state` call (p12, verified through NEW → WAITING_HUMAN → FAILED → DONE)

```python
async def status(cfg) -> str:
    s = await graph.aget_state(cfg)
    if s.created_at is None:
        return "NEW"                       # unknown thread: values {} next () created_at None
    if not s.next:
        return "DONE"
    if any(t.error for t in s.tasks):
        return "FAILED"                    # check errors BEFORE interrupts
    if s.interrupts:
        return "WAITING_HUMAN"
    return "INCOMPLETE"                    # cancelled, process died, or still running somewhere
```

- Order matters: after "resume, then the node raises", the snapshot shows **both** `interrupts=['q']` and
  `task.error=RuntimeError(...)` (p11). The resume value is already saved, so `ainvoke(None)` completes it.
- A checkpoint cannot tell "crashed" from "currently running in another task". The app needs its own
  run registry / lock.
- LangGraph does not lock a thread: three concurrent `ainvoke` calls on the same `thread_id` all ran to
  completion without any error (p08). Serialize per-thread access ourselves.

---

## 4. interrupt() and Command(resume=...) (p04_interrupt.py, p10, p14_misc.py)

```python
async def approve(state: S) -> dict:
    EFFECTS.append("approve:BEFORE-interrupt")       # re-executes on resume
    answer = interrupt({"question": "Place order 005930 x10 @71000?", "order_key": "ord-1"})
    EFFECTS.append(f"approve:AFTER-interrupt answer={answer!r}")
    return {"approved": bool(answer), "log": [f"approve={answer}"]}

out = await graph.ainvoke({"log": ["in"]}, cfg)
# -> {'log': ['in', 'plan'], '__interrupt__': [Interrupt(value={...}, id='49646747702ac4375489d2fe361efbdc', response_schema=None)]}

snap = await graph.aget_state(cfg)
pending = [(i.id, i.value) for i in snap.interrupts]          # list pending interrupts
# snap.next == ('approve',); snap.tasks[0].interrupts holds the same Interrupt objects

# after a "restart" (new connection, new saver, new compiled graph):
out = await graph.ainvoke(Command(resume=True), cfg)
# effects during resume: ['approve:BEFORE-interrupt', 'approve:AFTER-interrupt answer=True', 'execute']
```

Verified behaviour:

- `ainvoke` does **not raise** on interrupt. v1 result = state dict + `"__interrupt__"` key (a list).
  With `version="v2"` the result is a `GraphOutput` with `.value` (state) and `.interrupts` (tuple).
- Interrupt ids are stable for a thread: `ainvoke(None)` on an interrupted thread re-runs the node up to
  `interrupt()` and returns the same id; `aget_state` shows the same id.
- `Command(resume={interrupt_id: value})` resumes by id. With two pending interrupts (parallel nodes) a bare
  value raises `RuntimeError: When there are multiple pending interrupts, you must specify the interrupt id when resuming`;
  answering one id leaves the other pending.
- Two `interrupt()` calls in one node: the node body runs three times in total
  (`['two_q:start', 'two_q:start', 'two_q:between a1=A1', 'two_q:start', 'two_q:between a1=A1', 'two_q:end a2=A2']`).
- `Command(resume=True, update={"log": ["human-note"]})` applies the update and resumes.
- New input while interrupted abandons the interrupt and restarts at `START`
  (`log: ['in','plan','in2','plan']`, interrupt raised again with a new id).
- `Command(resume=...)` on a finished thread returns the final state and runs nothing.
- Resume values: `False`, `0`, `''`, `[]` work. **`None` raises `UnboundLocalError: cannot access local variable
  'resume_is_map'` (langgraph `pregel/_loop.py:1116`). `{}` re-interrupts** (treated as an empty id map).
  A non-empty dict such as `{"approved": True}` is delivered as-is.
- `interrupt("typed?", response_schema=Decision)` validates the resume payload with Pydantic and hands the node a
  `Decision` instance; a bad payload raises `ValidationError` with `is_invalid_resume(e) is True` and the
  interrupt stays pending.
- Static breakpoints (`compile(interrupt_before=["execute"])`): the result has **no** `__interrupt__` key and
  `snap.interrupts == ()`; detect via `snap.next == ('execute',)` and continue with `ainvoke(None, cfg)`.
- `interrupt()` in a graph without a checkpointer still returns `__interrupt__` (resuming it was not attempted;
  with no saved state there is nothing to resume from).
- A `RetryPolicy(retry_on=Exception)` on the node does not retry the interrupt (node called once).
- `aupdate_state(cfg, values, as_node="approve_node")` on an interrupted thread clears the interrupt and moves
  `next` to that node's successors; `ainvoke(None)` then continues without running the node (operator override).
- Interrupts are visible in streams: v1 `updates` yields `{'__interrupt__': (Interrupt(...),)}`; v2 `values`
  parts carry an `interrupts` field.
- `durability="exit"` still writes the checkpoint when the run stops on an interrupt, and resume works.

---

## 5. RetryPolicy, timeouts, recursion_limit, durability, astream (p05_retry_timeout.py, p06_stream_durability.py)

### 5.1 RetryPolicy

```python
fast = RetryPolicy(initial_interval=0.01, backoff_factor=1.0, jitter=False, max_attempts=3)
g.add_node("flaky", flaky, retry_policy=fast)

async def flaky(state: S, runtime: Runtime) -> dict:
    info = runtime.execution_info        # .node_attempt, .thread_id, .task_id, .checkpoint_id, .run_id
# ->  flaky call#1 node_attempt=1 thread=r1 ...  call#2 node_attempt=2 ...  call#3 node_attempt=3
# ->  flaky result: {'log': ['flaky-ok-after-3']} calls: 3
```

`default_retry_on` results (executed):

| exception | retried by default |
|---|---|
| `ConnectionError`, `httpx.ConnectError`, `httpx.ReadTimeout` | yes |
| `httpx.HTTPStatusError` 503 | yes |
| `httpx.HTTPStatusError` 429 | **no** (only 5xx) |
| builtin `TimeoutError` (== `asyncio.TimeoutError`) | **no** (it is an `OSError` subclass) |
| `OSError`, `RuntimeError`, `ValueError`, `KeyError` | no |
| any custom `Exception` subclass | yes |
| `NodeTimeoutError` | yes |

- `default_retry_on` imports both `httpx` and `requests` when called (both are installed here).
  It knows nothing about `httpx2` exception classes — **UNTESTED** how `httpx2`/anthropic errors classify; pass an
  explicit `retry_on`.
- `retry_on` accepts an exception class, a tuple of classes, or `Callable[[Exception], bool]`.
- No `retry_policy` = the node runs once. `max_attempts` counts the first attempt.
- After retries are exhausted the original exception propagates; the thread is left `next=('always_fails',)`
  with `task.error` set and is resumable with `None`.
- A retry re-runs the node from its first line (same at-least-once rule as resume).
- `add_node(..., error_handler=handler)`: after retries are exhausted the handler node runs instead of raising.
  ```python
  async def handler(state: S, error: NodeError) -> Command:
      return Command(update={"log": [f"handled {error.node}: {error.error!r}"]}, goto="after")
  # -> {'log': ["handled always_fails: TransientError('nope')", 'after']} | node calls: 3
  # compiled nodes: ['__start__', '__error_handler__always_fails', 'always_fails', 'after']
  ```

### 5.2 Timeouts

```python
g.add_node("slow", slow, timeout=0.2)                 # float/timedelta = hard run_timeout per attempt
# -> NodeTimeoutError kind=run timeout=0.2 elapsed=0.20 ... isinstance TimeoutError=False
g.add_node("hb", heartbeating, timeout=TimeoutPolicy(idle_timeout=0.3, refresh_on="heartbeat"))
#    inside the node: runtime.heartbeat()   -> finishes although it runs 0.6 s
# without heartbeats -> "Node 'silent' exceeded its idle timeout of 0.300s without making progress"
```

- `timeout=` on a **sync** node fails at run time: `ValueError: Node timeouts are only supported for async nodes
  because sync Python execution cannot be safely cancelled in-process. Node 'sync_slow' is sync.`
- `timeout=0.1` + `RetryPolicy(max_attempts=3)` → 3 attempts (timeouts are retried by the default predicate).
- `compiled.step_timeout = 0.2` (attribute on the compiled graph): raises builtin `TimeoutError` for the whole
  superstep and cancels its nodes (p10). The source marks it deprecated for sync `invoke()`/`stream()`.
- Whole-run cap: wrap in `asyncio.timeout(...)`; state stays resumable.

### 5.3 recursion_limit

```python
cfg = {"configurable": {"thread_id": "rec"}, "recursion_limit": 5}
# -> GraphRecursionError: Recursion limit of 5 reached without hitting a stop condition. ...
#    state after the error: n=5 next=('loop',) step=5      (progress is checkpointed)
out = await loop_graph.ainvoke(None, {"configurable": {"thread_id": "rec"}, "recursion_limit": 100})   # -> n=50
```

- `recursion_limit` is a top-level config key (not inside `configurable`) and counts supersteps.
- **The default in 1.3.5 is 10007** (`LANGGRAPH_DEFAULT_RECURSION_LIMIT` env var), not 25. A runaway loop will
  run ~10k supersteps before stopping; set an explicit small limit for every agent loop.
- `GraphRecursionError` subclasses `RecursionError`.

### 5.4 Durability (`durability=` on ainvoke/astream; default `"async"`)

```
durability=sync : checkpoints (step,source) = [(2,'loop'),(1,'loop'),(0,'loop'),(-1,'input')]  writes_rows=6
durability=async: same rows at the end of a normal run
durability=exit : checkpoints = [(2,'loop')]  writes_rows=0          # one row per run
exit+interrupt  : checkpoint written, pending interrupt visible, resume works
exit+exception  : checkpoints=[(1,'loop')] next=('boom',)            # state saved when the graph exits on error
```

`durability=` without a checkpointer only logs a warning (read in source, **UNTESTED**).

### 5.5 astream modes

```python
async for chunk in graph.astream(inp, cfg, stream_mode="updates"):   # also the default when stream_mode is None
#  {'fetch': {'price': 71000, 'log': ['fetch']}}      one dict per finished node
stream_mode="values"   # full state after each superstep, starting with the input state
stream_mode="custom"   # whatever nodes pass to the stream writer
stream_mode=["updates", "custom"]                    # v1 -> (mode, chunk) tuples
... version="v2"                                     # -> {'type': 'updates'|'values'|'custom'|..., 'ns': (), 'data': ...}
stream_mode="tasks"        # task start / result events (name, input, result)
stream_mode="checkpoints"  # one event per checkpoint: data['metadata']['step'], data['next'], data['values']
stream_mode="debug"        # event types: 'task', 'task_result', ...
stream_mode="messages"     # 0 chunks with plain-function nodes (needs LangChain chat models)
```

Three equivalent ways to emit custom progress events from a node (all executed):

```python
async def fetch(state: S, writer: StreamWriter) -> dict:
    writer({"event": "progress", "pct": 50})              # injected parameter
    get_stream_writer()({"event": "progress", "pct": 100})   # from langgraph.config
async def decide(state: S, runtime: Runtime) -> dict:
    runtime.stream_writer({"event": "llm_call"})          # via Runtime
```

- The writer is a no-op under `ainvoke` (no error).
- Breaking out of `astream` early and calling `aclose()` stops the run; the checkpoints written so far remain
  (`next=('decide',)`), so the thread is resumable.

---

## 6. Serialization with the default serializer (p07_serde.py, p07_graph.py, p07_types.py, p15_keys.py)

`AsyncSqliteSaver` uses `JsonPlusSerializer()` → ormsgpack with extension types. Stored `type` column values:
`msgpack`, `null` (None), `bytes`.

| Python value | round-trip | note |
|---|---|---|
| int / float / str / bool / None, `inf` | exact | |
| `int` > 64 bit (`2**70`) | **dump fails** | `TypeError: Integer exceeds 64-bit range` |
| `Decimal` (incl. 28 digits) | exact, `Decimal` | safe type, no warning |
| `datetime` naive / aware, `date`, `time`, `timedelta` | equal | safe types |
| aware `datetime` with `ZoneInfo("Asia/Seoul")` | equal instant, **tzinfo becomes `timezone(timedelta(seconds=32400))`** | zone name lost |
| `ZoneInfo`, `UUID`, `Path`, `set`, `frozenset`, `deque` | exact | safe types |
| `bytes` | exact | stored as type `bytes` |
| `tuple` | **becomes `list`** | also inside dict values |
| dict with `int` keys, `tuple` keys | exact | |
| dict with `Decimal` keys | **dump fails** | `TypeError: Dict key must a type serializable with OPT_NON_STR_KEYS` |
| dict with Enum / `date` keys | key becomes plain `str` (`'buy'`, `'pre'`, `'2026-12-22'`) | silent |
| `Enum`, `str`-Enum, `IntEnum`, `StrEnum` | exact, same class | **warning** (unregistered type) |
| `@dataclass` (frozen, slots) with Decimal/datetime/Enum fields | exact, same class | **warning** |
| Pydantic v2 `BaseModel` (nested, Decimal, datetime, Enum fields) | exact, same class | **warning** |
| `NamedTuple` / `namedtuple` | exact, same class | **warning** |
| exception instance | becomes `str` (`"ValueError('boom')"`) | |
| arbitrary object | `TypeError: Type is not msgpack serializable: Weird` | `pickle_fallback=True` exists; avoid |

The warning (logger `langgraph.checkpoint.serde.jsonplus`, once per type per process, emitted on *load*):

```
Deserializing unregistered type p07_types.OrderIntent from checkpoint. This will be blocked in a future version.
Set LANGGRAPH_STRICT_MSGPACK=true to block now, or add to allowed_msgpack_modules to allow explicitly: [('p07_types', 'OrderIntent')]
```

Cross-process test (one process writes and stops at an interrupt, another process reads and resumes):

- Default mode: every type came back as its class (`OrderIntent`, `Quote`, `Side`, `Decimal`, `Phase`, `Fill`),
  with one warning per app type; tuple → list; `ZoneInfo` → fixed offset.
- `LANGGRAPH_STRICT_MSGPACK=true` (env var, read at import): `compile()` builds an allowlist from the state
  schema annotations — `[('p07_types','OrderIntent'), ('p07_types','Quote'), ('p07_types','Side')]` — and those
  load without warnings. Types that only appear inside an un-annotated `dict[str, Any]` field are **blocked and
  silently degraded**: `Phase` enum → `str`, `Fill` namedtuple → `dict`, with log
  `Blocked deserialization of p07_types.Phase - not in allowed_msgpack_modules`.
- Explicit allowlist (no env var needed; silences the warnings for listed types, blocks the rest):
  ```python
  serde = JsonPlusSerializer(allowed_msgpack_modules=[OrderIntent, Side, ("p07_types", "Quote")])
  conn = await aiosqlite.connect(path)
  saver = AsyncSqliteSaver(conn, serde=serde)      # from_conn_string() has no serde argument
  ```
  With this serializer an unlisted Enum came back as `str` plus a "Blocked deserialization" warning.
- `allowed_msgpack_modules=None`: only the built-in safe types; Pydantic models and dataclasses come back as `dict`.
- Types are stored as `(module, class name)` and re-imported on load: the defining module must be importable
  under the same path in the reading process. A model defined in a script got stored as `('__main__', 'Decision')`
  (p09) — define state value types in a real package module and do not rename/move them while threads are live.
- `InMemorySaver` runs the same serializer (same warnings), so unit tests exercise serialization too.
- Interrupt payloads and resume values are stored through the same serializer (`__interrupt__` / `__resume__`
  rows in `writes`).
- `context=` (Runtime context) is never checkpointed: clients and other unpicklable objects are fine there.

---

## 7. Checkpoint database lifecycle (p08_lifecycle.py)

### 7.1 Setup and schema

```
is_setup right after construction: False | file exists: True {'p08_a.sqlite': 0}
adelete_thread before setup -> OperationalError no such table: checkpoints
table checkpoints cols: thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint (BLOB), metadata (BLOB, JSON)
table writes cols:      thread_id, checkpoint_ns, checkpoint_id, task_id, task_path, idx, channel, type, value (BLOB)
PK checkpoints (thread_id, checkpoint_ns, checkpoint_id);  PK writes (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
PRAGMA journal_mode = wal        (set by setup())
PRAGMA synchronous = 2 (FULL)    PRAGMA wal_autocheckpoint = 1000    PRAGMA busy_timeout = 5000    auto_vacuum = 0
```

- `await saver.setup()` is idempotent and is called automatically by graph runs, but **not** by
  `adelete_thread`. Call `setup()` once at startup before any maintenance.
- `busy_timeout` 5000 ms comes from `aiosqlite.connect(..., timeout=5.0)` default.
- There is **no timestamp column**. `checkpoint_id` is a time-ordered UUID (sorts chronologically), the
  timestamp lives inside the blob / `snapshot.created_at`. `metadata` is JSON: `{"source","step","parents"}` plus
  anything passed in `config["metadata"]`:
  ```python
  await graph.ainvoke(inp, {"configurable": {"thread_id": "meta-1"},
                            "metadata": {"trade_date": "2026-12-22", "loop": "premarket"}})
  # metadata column: {"source": "loop", "step": 1, "parents": {}, "trade_date": "2026-12-22", "loop": "premarket"}
  [t.config["configurable"]["thread_id"] async for t in saver.alist(None, filter={"trade_date": "2026-12-22"})]  # -> ['meta-1']
  ```
- A subgraph adds rows with a non-empty `checkpoint_ns` such as `child:45115b8b...` under the same thread (p10).
- `AsyncSqliteSaver(conn)` must be constructed inside a running event loop
  (`RuntimeError: no running event loop` otherwise — p14).
- **An unclosed aiosqlite connection keeps the process alive**: the script printed "after asyncio.run" and then
  hung until killed (p14). Always close (`async with ...` or `await conn.close()` in shutdown).

### 7.2 Growth

Loop of 50 supersteps, each adding ~1 KB to a list channel:

```
durability=sync: checkpoints rows=52 bytes=1,337,885 | writes rows=151 bytes=51,351
durability=exit: checkpoints rows=1  bytes=51,824    | writes rows=0
per-step blob size: (-1, 247), (0, 462), (1, 1631) ... (48, 49806), (49, 50834), (50, 51826)
```

Every checkpoint row holds the full value of every channel, so a thread costs
`supersteps × state size`. Keep state small (ids and decisions, not raw tick history) and keep bulk data in
the app database.

### 7.3 Listing, deleting, pruning, reclaiming space

```python
[t.metadata["step"] async for t in saver.alist({"configurable": {"thread_id": "grow-sync"}}, limit=3)]  # [50, 49, 48]
async for t in saver.alist(None): ...                 # all checkpoints of all threads
# SQL: SELECT thread_id, count(*), max(checkpoint_id) FROM checkpoints GROUP BY thread_id

await saver.adelete_thread("grow-sync")               # deletes rows in both tables for that thread
# aprune / adelete_for_runs / acopy_thread -> NotImplementedError on AsyncSqliteSaver 3.2.0
```

Manual prune that keeps only the newest checkpoint per thread (executed; the thread stayed readable and usable):

```python
async with saver.lock:                                # keep graph writes out while pruning on the same connection
    await saver.conn.execute("""
        DELETE FROM writes WHERE thread_id = :t AND checkpoint_id NOT IN (
            SELECT max(checkpoint_id) FROM checkpoints WHERE thread_id = :t GROUP BY checkpoint_ns)""", {"t": thread})
    await saver.conn.execute("""
        DELETE FROM checkpoints WHERE thread_id = :t AND checkpoint_id NOT IN (
            SELECT max(checkpoint_id) FROM checkpoints WHERE thread_id = :t GROUP BY checkpoint_ns)""", {"t": thread})
    await saver.conn.commit()
# ((52, 1337924), (151, 51351)) -> ((1, 51830), (0, 0)); aget_state ok: n=50 next=(); history after prune: [50]
```

Only prune threads that are `DONE`. Inference from the observed rows (not separately executed): the `writes`
table is where pending node results, `__interrupt__`, `__resume__` and `__error__` live, so pruning an unfinished
thread would discard them.

Space is not returned by deletes:

```
after adelete_thread x3: rows 0/0, files {'p08_a.sqlite': 4096, '-wal': 3440232, '-shm': 32768}; freelist_count: 377
VACUUM with an unread cursor still open -> OperationalError cannot VACUUM - SQL statements in progress
after VACUUM + PRAGMA wal_checkpoint(TRUNCATE): {'p08_a.sqlite': 20480, '-wal': 0, '-shm': 32768}
files after connection closed: {'p08_a.sqlite': 20480}          # -wal/-shm disappear on clean close
```

- Fetch and close every cursor (`async with conn.execute(sql) as cur: await cur.fetchall()`) before `VACUUM`.
- The `-wal` file grew to 3.4 MB while the main file was 4 KB: the WAL is only folded back at
  `wal_autocheckpoint` (1000 pages) or on close. Back up with the sqlite backup API or after
  `wal_checkpoint(TRUNCATE)`, never by copying the main file alone.
- After `adelete_thread`, `aget_state` returns an empty snapshot (`values={}`, `next=()`, `created_at=None`).

### 7.4 Own long-lived connection, PRAGMAs, concurrency

```python
conn = await aiosqlite.connect(db, timeout=5.0)
await conn.execute("PRAGMA busy_timeout=5000")
saver = AsyncSqliteSaver(conn, serde=JsonPlusSerializer(allowed_msgpack_modules=[...]))
await saver.setup()                                   # creates tables, switches to WAL
await conn.execute("PRAGMA synchronous=NORMAL")       # optional; default observed is FULL (2)
graph = builder.compile(checkpointer=saver)
...
await conn.close()                                    # required, or the process never exits
# -> journal_mode: wal | synchronous: 1
```

- 30 different `thread_id`s run concurrently through one saver/connection: all correct, 0.24 s
  (the saver serializes DB access with an `asyncio.Lock`).
- One compiled graph object is safely reused for many sequential and concurrent invocations (p14).
- A graph can be compiled once without a checkpointer and get it later: `compiled.checkpointer = saver` (p14).
  `compiled.with_config({"configurable": {"thread_id": ...}, "recursion_limit": 50})` binds defaults.

### 7.5 Separate file vs shared file

Sharing works mechanically: app tables (`orders`) and `checkpoints`/`writes` coexisted in one file, each side on
its own connection. Contention results:

```
(a) app connection holds the write lock 0.5 s, checkpointer busy_timeout 5 s -> graph waited, finished after 0.59 s
(b) lock held 0.8 s, checkpointer timeout 0.1 s -> sqlite3.OperationalError: database is locked (raised from ainvoke)
    afterwards the thread had no checkpoint: ainvoke(None) -> EmptyInputError
(c) aget_state while another connection holds the write lock: 0.001 s (WAL readers are not blocked)
```

Recommendation: **separate file** for checkpoints (`checkpoints.sqlite`) and for the app/audit database.
Reasons observed: SQLite has one writer per file, so a long app transaction stalls or fails checkpoint writes;
checkpoint data is disposable and bulky (`VACUUM`/pruning/deleting the whole file must not touch the order
audit trail); `setup()` forces WAL on whatever file it is given. If they ever share a file, keep
`busy_timeout` ≥ 5 s and app write transactions short.

Test doubles: `InMemorySaver()` and `AsyncSqliteSaver.from_conn_string(":memory:")` both work
(`journal_mode` reports `memory`).

---

## 8. LangGraph without LangChain chat models (p09_no_langchain_mermaid.py)

Nodes are plain `async def` functions; the LLM is a port injected through the run context.

```python
@dataclasses.dataclass
class Ctx:
    llm: DecisionLLM          # Protocol with: async def decide(self, symbol: str, price: int) -> Decision
    dry_run: bool = True

class S(TypedDict, total=False):
    symbols: list[str]
    decisions: Annotated[list[Decision], operator.add]     # Decision is a Pydantic BaseModel
    log: Annotated[list[str], operator.add]

async def screen(state: S) -> Command[Literal["analyze", "report"]]:
    if not state.get("symbols"):
        return Command(goto="report", update={"log": ["screen:empty"]})
    return Command(goto=[Send("analyze", {"symbol": s}) for s in state["symbols"]],     # fan-out, one task per symbol
                   update={"log": [f"screen:{len(state['symbols'])}"]})

async def analyze(state: PerSymbol, runtime: Runtime[Ctx]) -> dict:
    d = await runtime.context.llm.decide(state["symbol"], 71000)
    return {"decisions": [d], "log": [f"analyze:{state['symbol']}"]}

g = StateGraph(S, context_schema=Ctx)
g.add_node("screen", screen)
g.add_node("analyze", analyze, retry_policy=RetryPolicy(max_attempts=2, initial_interval=0.01, jitter=False))
g.add_node("report", report)
g.add_edge(START, "screen"); g.add_edge("analyze", "report"); g.add_edge("report", END)
graph = g.compile(checkpointer=saver)
out = await graph.ainvoke({"symbols": ["005930", "000660", "035420"]}, cfg, context=Ctx(llm=FakeLLM()))
# -> [('005930','buy','Decision'), ('000660','buy','Decision'), ('035420','buy','Decision')]
#    ['screen:3', 'analyze:005930', 'analyze:000660', 'analyze:035420', 'report:3 dry_run=True']
```

The same graph with the official SDK called directly inside the adapter (HTTP served by a mock transport):

```python
import httpx2 as httpx        # anthropic 2.24.0 rejects httpx.AsyncClient: "this SDK uses `httpx2`"
self.client = anthropic.AsyncAnthropic(api_key="test-key", max_retries=0,
    http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
msg = await self.client.messages.create(model="claude-opus-5-6", max_tokens=256, messages=[...])
return Decision.model_validate_json(msg.content[0].text)
# -> symbol='005930' action='hold' qty=0 limit_price=Decimal('71000') rationale='mocked'
#    http: [{'path': '/v1/messages', 'model': 'claude-opus-5-6'}]
```

(Only `messages.create` against a mocked `/v1/messages` was exercised here. The SDK's structured-output helpers
belong to the l2_anthropic notes and are **UNTESTED** in this probe.)

Observed:

- Imported roots: `langchain_core`, `langchain_protocol`, `langgraph`, `langgraph_sdk`, `langsmith`. No chat-model
  module was imported. No `LANGSMITH_*` / `LANGCHAIN_*` env vars are set. The sandbox proxy reported exactly one
  refused outbound connection across all probes: the deliberate `draw_mermaid_png` call to mermaid.ink. No
  tracing host was reported (inference: tracing stays off unless those env vars are set).
- `Command[Literal["analyze","report"]]` as the return annotation is enough for routing and for the diagram
  (dashed edges), no `add_conditional_edges` needed.
- Forgetting `context=` gives `runtime.context is None` → `AttributeError: 'NoneType' object has no attribute 'llm'`.
- The checkpoint holds only state channels (`decisions`, `log`, `symbols`, `__pregel_tasks`), not the context.
- `stream_mode="messages"` yields nothing in this setup; use `"custom"` + the stream writer for LLM progress.

---

## 9. Mermaid export (p09)

```python
drawable = graph.get_graph()                 # get_graph(xray=True) expands subgraphs (xray UNTESTED)
mermaid = drawable.draw_mermaid()            # pure text, offline
open(path, "w").write(mermaid)
drawable.draw_mermaid(with_styles=False)     # minimal form
```

Output (saved as `p09_graph.mmd`):

```
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	screen(screen)
	analyze(analyze)
	report(report)
	__end__([<p>__end__</p>]):::last
	__start__ --> screen;
	analyze --> report;
	screen -.-> analyze;
	screen -.-> report;
	report --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

- `drawable.nodes` / `drawable.edges` (`source`, `target`, `conditional`) are available for a custom renderer.
- `draw_mermaid_png()` defaults to the remote mermaid.ink API: fails offline
  (`ValueError: Failed to reach https://mermaid.ink API ...`). The other method (`MermaidDrawMethod.PYPPETEER`)
  needs pyppeteer, which is not installed. Render the `.mmd` text in the React dashboard (mermaid npm package)
  or in Markdown instead — rendering side **UNTESTED** here.
- `draw_ascii()` needs `grandalf` (`ImportError: Install grandalf to draw graphs`), not installed.

---

## 10. Verified skeleton for a side-effecting node (p12)

```python
async def plan(state: OS, runtime: Runtime) -> dict:
    # deterministic key, stable across re-execution of later nodes
    return {"client_key": f"{runtime.execution_info.thread_id}:005930:buy:1", "log": ["plan"]}

async def approve(state: OS) -> dict:          # no side effects before interrupt()
    return {"approved": bool(interrupt({"approve_order": state["client_key"]})), "log": ["approve"]}

async def place(state: OS) -> dict:
    key = state["client_key"]
    row = app.execute("SELECT status, broker_no FROM orders WHERE client_key=?", (key,)).fetchone()
    if row and row[0] == "ACKED":
        return {"broker_no": row[1], "log": ["place:reused"]}
    if row and row[0] == "SENDING":            # died between send and ack: reconcile with the broker, do not resend
        ...
        return {"broker_no": broker_no, "log": ["place:reconciled"]}
    app.execute("INSERT INTO orders VALUES (?, 'SENDING', NULL)", (key,)); app.commit()   # durable BEFORE the call
    broker_calls.append(key)                   # the broker request
    ...
```

Run: `NEW` → interrupt (`WAITING_HUMAN`) → `Command(resume=True)` → `place` raises after the broker call
(`FAILED`, broker calls: 1) → `ainvoke(None)` → `['plan','approve','place:reconciled']`, `DONE`, **broker calls
still 1**. All invocations used `durability="sync"`.

---

## 11. DO / DO NOT

DO

- Use `TypedDict` for graph state; put Pydantic models / dataclasses / Enums / Decimals *inside* it.
- Pass `durability="sync"` on every `ainvoke`/`astream` of a graph that touches the broker.
- Use one `thread_id` per logical run (e.g. `"2026-12-22:intraday:0930"`), resume with `ainvoke(None, cfg)`,
  answer interrupts with `Command(resume={...non-empty dict...})`.
- Make each side-effecting node idempotent with a key held in state and an app-DB row written first.
- Split nodes so that one node = at most one external side effect; keep `interrupt()` nodes pure.
- Give every node that does I/O an explicit `RetryPolicy(retry_on=...)` and (async nodes) a `timeout=`.
- Set `recursion_limit` explicitly in config for every run.
- Classify thread state with errors checked before interrupts (section 3.5); keep our own run lock per thread.
- Keep checkpoints in their own SQLite file; call `saver.setup()` at startup; delete or prune `DONE` threads on a
  schedule; `VACUUM` occasionally; close the connection on shutdown.
- Register app types: `JsonPlusSerializer(allowed_msgpack_modules=[...])` passed as `serde=`.
- Store datetimes as aware values and re-attach `ZoneInfo("Asia/Seoul")` after loading if the zone name matters.
- Inject clients via `context_schema` / `context=`; emit progress with the stream writer (`stream_mode="custom"`).
- Handle SIGTERM with `RunControl.request_drain()` and catch `GraphDrained`.

DO NOT

- Do not rely on LangGraph (checkpoints, `@task`, `durability="sync"`) for exactly-once order submission.
- Do not pass a new input to a failed or interrupted thread unless a restart from `START` is intended.
- Do not use `Command(resume=None)` or `Command(resume={})`.
- Do not use the default `RetryPolicy()` for HTTP: no retry on `TimeoutError`/`OSError`/429.
- Do not catch `TimeoutError` expecting node timeouts; catch `NodeTimeoutError`. Do not put `timeout=` on sync nodes.
- Do not use `durability="exit"` for anything that must survive a crash.
- Do not replay/fork from an old `checkpoint_id` on a live trading thread: side effects (including `@task`s) run again.
- Do not put tuples, >64-bit ints, Decimal-keyed dicts, Enum/date-keyed dicts or exceptions in state expecting
  them to survive unchanged.
- Do not define state value classes in `__main__` or move/rename their module while threads exist.
- Do not use a Pydantic model as the graph state schema unless node outputs are validated before returning.
- Do not run two invocations on the same `thread_id` concurrently.
- Do not call `adelete_thread` before `setup()`; do not `VACUUM` with open cursors; do not copy the main DB file
  without its `-wal`.
- Do not call `draw_mermaid_png()` / `draw_ascii()` in the container (network / missing `grandalf`).

---

## 12. Probe scripts (all executed in this session; outputs in the matching `.out` files)

Directory: `docs/research/l1_langgraph/`

| script | covers |
|---|---|
| `p01_basic.py` | TypedDict + Pydantic state, reducer, conditional edges, AsyncSqliteSaver file DB, persistence proof |
| `p02_crash_resume.py` | node failure, resume with `None`, which nodes re-run, new-input variant |
| `p03_kill.py`, `p03_kill_child.py` | SIGKILL / `os._exit` mid-graph for `sync` / `async` / `exit`, resume in a fresh process |
| `p04_interrupt.py` | `interrupt()`, `Command(resume=)`, pending interrupts, v1/v2 results, falsy values, parallel, `response_schema`, static breakpoints |
| `p05_retry_timeout.py` | `RetryPolicy`, `default_retry_on` table, node timeouts, idle timeout/heartbeat, `recursion_limit`, `error_handler`, `RunControl` drain |
| `p06_stream_durability.py` | all `astream` modes v1/v2, custom writer, interrupts in streams, early break, durability row counts |
| `p07_types.py`, `p07_serde.py`, `p07_graph.py`, `p15_keys.py` | serializer round-trips, allowlist, strict mode, cross-process types, dict key types |
| `p08_lifecycle.py` | setup, schema, PRAGMAs, growth, listing, delete/prune/VACUUM, own connection, concurrency, shared-file contention |
| `p09_no_langchain_mermaid.py` (+ `p09_graph.mmd`) | plain nodes + anthropic SDK over mock transport, context injection, `Send`, `Command(goto)`, Mermaid |
| `p10_extras.py` | `@task` caching, interrupt id stability, status, `aupdate_state`, fork, cancellation, `step_timeout`, subgraph ns |
| `p11_task_kill.py` | `@task` durability across process death per durability mode; resume-then-fail snapshot |
| `p12_state_rules.py` | custom reducers, `Overwrite`, `InvalidUpdateError`, Pydantic poisoning, debug/messages modes, idempotent order skeleton + status classifier |
| `p13_poisoned.py` | recovery options for a schema-violating checkpoint |
| `p14_misc.py` | saver outside a loop, unclosed connection hang, `resume=None` / `{}`, graph reuse, late checkpointer |

The scripts `p01`–`p06` were left by an interrupted earlier run; they were read, and re-executed here before any
of their results were used.

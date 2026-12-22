# l2_anthropic: anthropic Python SDK 2.24.0, Pydantic structured outputs, `claude-opus-5-6`

Research date 2026-12-22. Everything marked **[verified]** was executed in this session against the
installed SDK with a local `httpx2.MockTransport` (no network, no credentials). Everything marked
**[doc]** comes from the bundled `claude-api` skill reference and describes live-API behaviour that
cannot be tested offline. Nothing here was tested against the real API.

| Package | Version (shared venv `/home/user/Jeju-AI-agent/.venv`, Python 3.13.18) |
|---|---|
| `anthropic` | 2.24.0 (default `anthropic-version` header: `2026-10-21`) |
| `httpx2` | 2.18.1 (the SDK's HTTP library; `httpx` 0.29.0 is also installed and is the WRONG one for the SDK) |
| `pydantic` / `pydantic_core` | 2.14.4 / 2.50.5 |
| `pytest` / `pytest-asyncio` | 9.2.0 / 1.5.0 |

`langchain_anthropic` is NOT installed (only `langchain_core` 1.9.6 and `langgraph` 1.3.5), so the LLM
calls inside LangGraph nodes go through the `anthropic` SDK directly. That is the right choice anyway:
see "Frameworks" under DO NOT.

---

## 1. Bottom line for the design team

1. `AsyncAnthropic().messages.parse(output_format=Model, ...)` works as documented, and the request it
   sends is exactly `messages.create(output_config={"format": {"type": "json_schema", "schema":
   anthropic.transform_schema(Model)}})`. **[verified]**
2. `parse()` has one property that matters for a trading agent: on cut-off JSON it raises
   `pydantic.ValidationError` (not an `anthropic` error) **before** returning, so `stop_reason`, `usage`
   and `_request_id` are lost. That happens for `max_tokens`, a partial `refusal` and a partial
   `schema_enforcement_failed`. **[verified]** The wrapper in section 9 therefore uses `create()` +
   `transform_schema()` and checks `stop_reason` first. It is tested (28 tests).
3. Numeric and string constraints (`ge`, `le`, `gt`, `multiple_of`, `min_length`, `max_length`,
   `pattern`, `max_items`, `min_items` above 1) are **removed from the schema sent to the API**, appended
   to the field's `description` as text, and enforced only on our side by Pydantic. The model can
   violate them; the result is a `ValidationError`. **[verified]**
4. A `dict[...]` field is sent as an object with **no keys** (`"properties": {}`), so it comes back as
   `{}` with no error. `Any`, tuples and recursive models are also unusable. **[verified]** (wire schema)
   / **[doc]** (the `{}` reply).
5. `client.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", ...)` is
   accepted by the SDK and sent as header `anthropic-beta: server-side-fallback-2026-07-01` + body
   `"fallbacks": "default"`. The SDK does **not** add the header by itself. **[verified]** Whether the
   live API accepts it for our organisation and `claude-opus-5-6` is an open question.
6. The SDK retries 408/409/429/5xx and connection errors by itself (`max_retries=2` by default) and
   obeys `retry-after` however long it is. Put one `asyncio.timeout()` around every call and do not
   write a retry loop for API errors. **[verified]**

---

## 2. Imports and signatures **[verified]**

```python
import anthropic
import httpx2                                  # NOT httpx
from anthropic import AsyncAnthropic, DefaultAsyncHttpxClient
from anthropic import transform_schema         # public; anthropic.lib._parse._transform.transform_schema
from anthropic.types import ParsedMessage      # module anthropic.types.parsed_message
from anthropic.types.beta import ParsedBetaMessage
```

`AsyncAnthropic.__init__` (keyword-only; the ones we use):

```
api_key: str | None = None            # else ANTHROPIC_API_KEY, then ANTHROPIC_AUTH_TOKEN, then a profile
base_url: str | httpx2.URL | None     # else ANTHROPIC_BASE_URL, else https://api.anthropic.com
timeout: float | httpx2.Timeout | None | NotGiven   # default Timeout(connect=5.0, read=600, write=600, pool=600)
max_retries: int = 2
http_client: httpx2.AsyncClient | None
default_headers, default_query, middleware, profile, credentials, auth_token, ...
```

`AsyncMessages.parse` (all keyword-only), from `inspect.signature`:

```
max_tokens: int, messages: Iterable[MessageParam], model: ModelParam,          # required
cache_control, container, diagnostics, inference_geo, metadata,
output_config: OutputConfigParam,       # TypedDict: effort: "low"|"medium"|"high"|"xhigh"|"max", format
service_tier, speed, stop_sequences,
system: str | Iterable[TextBlockParam],
thinking, tool_choice, tools, user_profile_id, workspace_id,
output_format: type[T] | None,          # a TYPE (Pydantic model, or anything TypeAdapter accepts)
extra_headers, extra_query, extra_body,
timeout: float | httpx2.Timeout | None | NotGiven
-> ParsedMessage[T]
```

There is no `temperature`, `top_p` or `top_k` parameter on `parse()` in this SDK, and no `betas` or
`fallbacks` (passing either is a `TypeError`).

`client.beta.messages.parse` adds, among others: `betas: List[AnthropicBetaParam]`,
`fallbacks: Iterable[BetaFallbackParam] | Literal["default"] | None`, `fallback_credit_token`,
`context_management`, `compaction`, `mcp_servers`, `thread`, and returns `ParsedBetaMessage[T]`.

Other entry points:

| Call | Exists | Note |
|---|---|---|
| `client.messages.parse` / `.create` / `.stream` / `.count_tokens` | yes | `.stream(output_format=Model)` gives a `ParsedMessage` from `get_final_message()` |
| `client.messages.with_raw_response.parse` | **no** | only `create`, `count_tokens`, `batches` |
| `client.beta.messages.with_raw_response.parse` | yes | |
| `client.with_options(timeout=..., max_retries=...)` | yes | returns a new client object that shares the same underlying `httpx2` client |

---

## 3. Minimal snippets, executed verbatim (`notes_snippets.py`) **[verified]**

### A. Client wired to a mock transport

```python
import anthropic
import httpx2  # NOT httpx
from anthropic import AsyncAnthropic, DefaultAsyncHttpxClient

CANNED = {
    "id": "msg_01", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
    "content": [{"type": "text", "text": '{"action": "HOLD", "qty": 0, "note": null}'}],
    "stop_reason": "end_turn", "stop_sequence": None, "stop_details": None,
    "usage": {"input_tokens": 12, "output_tokens": 34,
              "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
}
seen: list[httpx2.Request] = []


def handler(request: httpx2.Request) -> httpx2.Response:  # sync or async def both work
    seen.append(request)
    return httpx2.Response(200, json=CANNED, headers={"request-id": "req_01"})


def mock_client(h=handler, **kw) -> AsyncAnthropic:
    return AsyncAnthropic(
        api_key="test-key-not-real",          # explicit: never read real credentials in tests
        base_url="http://mock.invalid",       # explicit: ANTHROPIC_BASE_URL may be set in the env
        max_retries=kw.pop("max_retries", 0),
        http_client=DefaultAsyncHttpxClient(transport=httpx2.MockTransport(h)),
        **kw,
    )
```

Canned bodies for the other stop reasons differ only in three fields:

| Case | `content` | `stop_reason` | `stop_details` |
|---|---|---|---|
| end_turn | `[{"type": "text", "text": "<json>"}]` (optionally preceded by `{"type": "thinking", "thinking": "", "signature": "..."}`) | `"end_turn"` | `None` |
| max_tokens | `[]`, or a text block with cut JSON | `"max_tokens"` | `None` |
| refusal | `[]` (or partial text) | `"refusal"` | `None` or `{"type": "refusal", "category": "cyber", "explanation": "..."}` |
| schema_enforcement_failed | `[]`, cut JSON, or even complete-looking JSON | `"schema_enforcement_failed"` | `None` |
| API error | HTTP 4xx/5xx with `{"type": "error", "error": {"type": "overloaded_error", "message": "..."}, "request_id": "..."}`; an error code goes in `error.details.error_code` | | |

A ready-made `message_body()` / `error_body()` / `Recorder` / `make_client()` set is in `fakes.py`.

### B. `messages.parse` with a Pydantic model, effort, cached system prompt, timeout

```python
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field


class Decision(BaseModel):
    action: Literal["BUY", "SELL", "HOLD"]
    qty: Annotated[int, Field(ge=0, le=1000)]
    note: Optional[str]                       # required key, nullable value


async def snippet_b() -> None:
    client = mock_client()
    resp = await client.messages.parse(
        model="claude-opus-5-6",
        max_tokens=16_000,
        system=[{"type": "text", "text": "frozen system prompt", "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": "volatile data goes here"}],
        output_config={"effort": "medium"},   # merged with the schema into output_config.format
        output_format=Decision,
        timeout=60.0,                         # per-request override (float or httpx2.Timeout)
    )
    assert resp.stop_reason == "end_turn"     # check BEFORE trusting parsed_output
    assert resp.parsed_output == Decision(action="HOLD", qty=0, note=None)
    assert (resp.model, resp.id, resp._request_id, resp.stop_details) == ("claude-opus-5-6", "msg_01", "req_01", None)
    assert (resp.usage.input_tokens, resp.usage.output_tokens, resp.usage.cache_read_input_tokens) == (12, 34, 0)
    body = json.loads(seen[-1].content)
    assert sorted(body) == ["max_tokens", "messages", "model", "output_config", "system"]
    assert sorted(body["output_config"]) == ["effort", "format"]
    assert body["output_config"]["format"]["schema"] == anthropic.transform_schema(Decision)
    await client.close()
```

### C. Beta endpoint with server-side fallback

```python
async def snippet_c() -> None:
    client = mock_client()
    resp = await client.beta.messages.parse(
        model="claude-opus-5-6",
        max_tokens=16_000,
        betas=["server-side-fallback-2026-07-01"],  # the SDK does NOT add this header for you
        fallbacks="default",
        messages=[{"role": "user", "content": "x"}],
        output_format=Decision,
    )
    req = seen[-1]
    assert req.headers["anthropic-beta"] == "server-side-fallback-2026-07-01"
    assert json.loads(req.content)["fallbacks"] == "default"
    assert type(resp).__name__ == "ParsedBetaMessage" and resp.parsed_output.action == "HOLD"
    fallback_ran = any(i.type == "fallback_message" for i in (resp.usage.iterations or []))
    assert fallback_ran is False
    await client.close()
```

### D. What `transform_schema` does

```python
def snippet_d() -> None:
    s = anthropic.transform_schema(Decision)
    assert s["additionalProperties"] is False and s["required"] == ["action", "qty", "note"]
    assert s["properties"]["action"] == {"enum": ["BUY", "SELL", "HOLD"], "title": "Action"}
    assert s["properties"]["qty"] == {"type": "integer", "title": "Qty", "description": "{maximum: 1000, minimum: 0}"}
    assert s["properties"]["note"] == {"anyOf": [{"type": "string"}, {"type": "null"}], "title": "Note"}

    class Weights(BaseModel):
        w: dict[str, float]

    assert anthropic.transform_schema(Weights)["properties"]["w"] == {
        "type": "object", "title": "W", "properties": {}, "additionalProperties": False}
```

### E. Typed exceptions, most specific first

```python
async def snippet_e() -> None:
    def overloaded(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(529, headers={"request-id": "req_e", "retry-after-ms": "1"}, json={
            "type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})

    client = mock_client(overloaded, max_retries=1)
    outcome = None
    try:
        await client.messages.parse(model="claude-opus-5-6", max_tokens=100,
                                    messages=[{"role": "user", "content": "x"}], output_format=Decision)
    except anthropic.RateLimitError as e:          # 429 (subclasses carry e.error_code)
        outcome = ("rate_limited", e.error_code)
    except anthropic.OverloadedError as e:         # 529; subclass of InternalServerError: catch first
        outcome = ("overloaded", e.status_code, e.type, e.request_id)
    except anthropic.APIStatusError as e:          # any other non-2xx
        outcome = ("status", e.status_code)
    except anthropic.APITimeoutError:              # subclass of APIConnectionError: catch first
        outcome = ("timeout",)
    except anthropic.APIConnectionError:
        outcome = ("connection",)
    assert outcome == ("overloaded", 529, "overloaded_error", "req_e")
    await client.close()
```

---

## 4. What goes on the wire **[verified]** (`probe_01`, `probe_05`)

`POST {base_url}/v1/messages`, headers of interest:

| Header | Value |
|---|---|
| `anthropic-version` | `2026-10-21` |
| `authorization` | `Bearer <api key>`; **no `x-api-key` header is sent** (matters for any gateway in front) |
| `anthropic-beta` | only what you pass in `betas=[...]` (beta namespace) or `extra_headers` |
| `x-stainless-helper` | `messages.parse` or `beta.messages.parse` |
| `x-stainless-retry-count` | `0`, `1`, `2`, ... per attempt |
| `x-stainless-timeout`, `x-stainless-read-timeout` | seconds |

Body for snippet B: keys `max_tokens`, `messages`, `model`, `output_config`, `system`. There is no
`output_format` key; the schema is under `output_config.format = {"type": "json_schema", "schema": {...}}`
beside `output_config.effort`. `system`, `cache_control` (top-level or on a block), `thinking`,
`metadata` are passed through unchanged. `betas` never appears in the body.

Combination rules:

| Combination | Result |
|---|---|
| `output_format=Model` + `output_config={"effort": ...}` | merged; fine on both namespaces |
| `output_format=Model` + `output_config={"format": {...}}` on `client.messages.parse` | accepted; the Pydantic schema silently **replaces** the raw one |
| same on `client.beta.messages.parse` | `anthropic.AnthropicError("Both output_format and output_config.format were provided...")` before sending |
| `output_format={"type": "object"}` (a dict) | `TypeError: output_format must be a type; pass a schema dict as output_config={'format': ...}` |
| `parse()` with only `output_config.format` (raw schema) | request is fine, `parsed_output` is `None` (nothing to validate against) |
| `fallbacks="default"` without `betas` | body has `fallbacks`, **no** `anthropic-beta` header is added |
| Two calls with the same model class | byte-identical schema JSON (the SDK caches per type; the returned dict is a private copy) |

---

## 5. Response object **[verified]**

`ParsedMessage[T]` is a `Message` subclass. Fields used by us:

| Attribute | Type / value |
|---|---|
| `parsed_output` | `T | None`: the first `text` block whose `parsed_output` is not `None`. It is a property, excluded from `to_dict()` / `to_json()`. |
| `content` | list of blocks: `ParsedTextBlock` (`.text`, `.parsed_output`), `ThinkingBlock`, ... On the beta namespace also `BetaFallbackBlock` (`.from_.model`, `.to.model`). |
| `stop_reason` | `Literal["end_turn", "max_tokens", "stop_sequence", "tool_use", "pause_turn", "refusal", "model_context_window_exceeded", "schema_enforcement_failed"]` (beta adds `"compaction"`). Unknown future values are **accepted** at runtime, not rejected. |
| `stop_details` | `RefusalStopDetails | None`: `.type == "refusal"`, `.category` in `cyber`, `bio`, `frontier_llm`, `reasoning_extraction`, `general_harms`, `cryptanalysis` or `None` (unknown strings also pass through), `.explanation: str | None`. Beta adds `.recommended_model`, `.fallback_credit_token`, `.fallback_has_prefill_claim`. Can be `None` on a refusal. |
| `usage` | `.input_tokens`, `.output_tokens`, `.cache_creation_input_tokens`, `.cache_read_input_tokens`, `.cache_creation.ephemeral_5m_input_tokens` / `.ephemeral_1h_input_tokens`, `.output_tokens_details.thinking_tokens`, `.service_tier`, `.speed`, `.inference_geo`; beta: `.iterations` (entries with `.type` `"message"` / `"fallback_message"` and `.model`). `usage.to_dict()` is JSON-ready for SQLite. |
| `model` | the model that produced the message (the fallback model after a fallback) |
| `id` | message id (`msg_...`) |
| `_request_id` | from the `request-id` response header; public despite the underscore |

`resp.to_dict()` is JSON-serialisable and `ParsedMessage` survives `pickle`. For LangGraph state and
SQLite, store `resp.parsed_output.model_dump(mode="json")` plus the scalar fields, not the SDK object.

Total prompt size is `input_tokens + cache_creation_input_tokens + cache_read_input_tokens` **[doc]**.

### `parse()` outcome per response shape **[verified]** (`probe_02`, 17 cases)

| Canned response | `parse()` result |
|---|---|
| `end_turn`, valid JSON | `parsed_output` is the model instance |
| `end_turn`, thinking block then text | same (non-text blocks are skipped) |
| `end_turn`, JSON violates a Pydantic constraint (`qty=500` with `le=100`) | **raises `pydantic.ValidationError`** (`less_than_equal`) |
| `end_turn`, JSON has an extra key, default model config | accepted, extra key dropped. With `ConfigDict(extra="forbid")` it raises `extra_forbidden`. |
| `end_turn`, two text blocks and the first is prose or empty | **raises `ValidationError`** (`json_invalid`): `parse()` validates every text block |
| `max_tokens`, cut JSON | **raises `ValidationError`** (`json_invalid`); the response object is lost |
| `max_tokens`, empty content or only a thinking block | returns; `parsed_output is None` |
| `refusal`, empty content (details present, null, or unknown category) | returns; `parsed_output is None` |
| `refusal`, partial text | **raises `ValidationError`** |
| `schema_enforcement_failed`, empty | returns; `parsed_output is None` |
| `schema_enforcement_failed`, cut JSON | **raises `ValidationError`** |
| `schema_enforcement_failed`, complete-looking JSON | returns **a populated `parsed_output`**; it must still be discarded |
| unknown future `stop_reason`, valid JSON | returns a populated `parsed_output` |

In every case exactly one HTTP call was made: the SDK does not retry on any 200.
`pydantic.ValidationError` is not a subclass of `anthropic.AnthropicError`.

Consequence: `parsed_output is not None` is **not** a success test. The only success test is
`stop_reason == "end_turn"` and a validated value.

---

## 6. How the SDK transforms a Pydantic schema **[verified]** (`probe_03`, full before/after in `probe_03.out`)

`transform_schema(Model)` == the schema `parse()` sends (checked for equality and key order).
Algorithm (source `anthropic/lib/_parse/_transform.py`): keep `type`, `enum`/`const` (dropping `type`
next to them), `anyOf`, `allOf`, `oneOf` (rewritten to `anyOf`), `$ref`, `$defs`, `title`, `description`,
object `properties` / `required`, array `items`, `minItems` 0 or 1, and string `format` if it is one of
`date-time, time, date, duration, email, hostname, uri, ipv4, ipv6, uuid`. Force
`additionalProperties: false` on every object. **Every other keyword is removed and appended to
`description` as `{key: value, ...}` text.**

| Python type | Sent to the API | Verdict |
|---|---|---|
| `int` / `float` / `bool` / `str` | `{"type": "integer" / "number" / "boolean" / "string"}` | use |
| `Annotated[int, Field(ge=1, le=10)]` | `{"type": "integer", "description": "{maximum: 10, minimum: 1}"}` | hint only; enforced client-side |
| `Field(gt=0, lt=1, multiple_of=0.05)` | description `{exclusiveMaximum: 1, exclusiveMinimum: 0, multipleOf: 0.05}` | hint only |
| `Field(min_length=6, max_length=6, pattern=r"^\d{6}$")` | description `{maxLength: 6, minLength: 6, pattern: ^\d{6}$}` | hint only |
| `Literal["BUY", "SELL", "HOLD"]` | `{"enum": ["BUY", "SELL", "HOLD"]}` (no `type`) | **enforced by the API**; best way to constrain |
| `Literal["v1"]` | `{"const": "v1"}` | enforced |
| `class Side(str, Enum)` / `IntEnum` | `$defs` entry `{"enum": [...]}` + `$ref` | enforced |
| `Optional[int]` (no default) | `anyOf: [integer, null]`, key in `required` | **the right way to say "may be missing"** |
| `Optional[int] = None` or `n: int = 5` | key is **left out of `required`**; description gets `{default: None}` | avoid: the key may be absent, Pydantic fills the default |
| nested `BaseModel`, `list[Model]` | `$defs` + `$ref`, `additionalProperties: false` on each | use |
| `list[X]` with `min_length=1` | `minItems: 1` kept | enforced |
| `list[X]` with `min_length=2` or any `max_length` | moved to description | hint only |
| `Decimal` | `anyOf: [{"type": "number"}, {"type": "string"}]` | works; either form validates. Prefer `int` KRW. |
| `datetime` / `date` / `time` | `{"type": "string", "format": "date-time" / "date" / "time"}` | use |
| `dict[str, float]`, `dict[str, Model]`, `dict[str, Any]` | `{"type": "object", "properties": {}, "additionalProperties": false}` | **never**: comes back `{}` |
| `Any` | `ValueError: Schema must have a 'type', 'anyOf', ...` at call time | never |
| `tuple[int, str]` | `{"type": "array"}` with **no `items`**; `prefixItems` dumped into description | never |
| `set[str]` | array of strings; `uniqueItems` moved to description | use `list` |
| `Union[Model, str]` | `anyOf` | use sparingly |
| discriminated union (`Field(discriminator="kind")`) | `anyOf` of `$ref`s; `discriminator` mapping moved to description; each variant keeps its `const` tag | works |
| recursive model | passed through unchanged with a self-`$ref` | never (API does not support recursion **[doc]**) |
| `json_schema_extra={"nullable": True}`, `examples=[...]`, `x-order` | folded into description by `parse()` / `transform_schema` | harmless here; in a raw schema or strict tool they return a 400 on Opus 5.6 **[doc]** |
| class docstring, `Field(description=..., title=...)` | kept as `description` / `title` | use descriptions generously |
| top-level `list[Model]`, `RootModel[list[Model]]`, `str` | sent as a top-level array / string schema | untested against the API; use an object model at the top level |

### Client-side validation semantics **[verified]** (`probe_06`)

`parse()` validates with `TypeAdapter(output_format).validate_json(text)`, i.e. normal lax-mode Pydantic:

| Reply | Result |
|---|---|
| `Decimal` field given `71200.5` or `"71200.50"` | both validate; `0.1` becomes exactly `Decimal('0.1')` |
| `decimal_places=2` given `10.255` | `ValidationError` (`decimal_max_places`) |
| `int` field given `3.0` | accepted as `3`; given `3.5` rejected (`int_from_float`); given `"3"` accepted unless `ConfigDict(strict=True)` |
| pattern / `Literal` / `gt` violated | `ValidationError` (`string_pattern_mismatch`, `literal_error`, `greater_than`) |
| extra key | dropped by default, `extra_forbidden` with `extra="forbid"` |
| key absent but field has a default | default is used silently |
| `datetime` with offset / naive | aware / naive `datetime`; nothing enforces a timezone |
| whitespace around the JSON | fine |
| markdown-fenced JSON | `ValidationError` (`json_invalid`) |

---

## 7. Schema-design rules for this project

1. **One object model per call** at the top level, small and flat. Nest at most a list of sub-objects.
2. **Every field required.** No defaults. For "may be absent" use `X | None` with no default, and tell
   the model in the description when to use `null`. The docs say to give every possible reply a place
   in the schema, otherwise `schema_enforcement_failed` or invented values follow **[doc]**.
3. **Closed sets as `Literal[...]` or `Enum`.** These are the only value constraints the API enforces.
   Always include an explicit "do nothing" member (`"HOLD"`, `"NONE"`), so the model is never forced to
   act.
4. **No `dict` fields.** Use `list[KV]` with `class KV(BaseModel): key: str; value: float`.
   No `Any`, no `tuple`, no `set`, no recursion.
5. **Bounds are hints, not guarantees.** Keep `Field(ge=..., le=...)` (it gives client-side validation
   and a text hint), repeat the bound in plain words in `description`, and treat a violation as
   `INVALID_OUTPUT` meaning no trade. Risk limits (max order size, max position, price bands, tick
   size) belong in deterministic code after the LLM, never only in the schema.
6. **Money and quantities as `int`** (KRW and share counts are integers). If a ratio is needed use
   `float` with `ge=0, le=1`. `Decimal` works but produces a number-or-string union.
7. **Stock codes as `str`** with `pattern=r"^\d{6}$"` (client-side check keeps leading zeros honest),
   and still verify the code against the universe we passed in. The model can return a syntactically
   valid code that we never offered.
8. **Rationale as a field**: `rationale: str` (and optionally `risks: list[str]`) gives the stored
   decision basis for SQLite. Put it last or anywhere; read fields by key, order can vary **[doc]**.
9. **Use `ConfigDict(extra="forbid")`** if an unexpected key should be an error. The wire schema is the
   same either way.
10. **Keep schemas stable.** A new schema costs a one-time compilation, cached 24 h; Opus 5.6 can
    recompile, and compiling many different schemas can return 429
    `schema_compilation_rate_limit_exceeded` **[doc]**. Define models at module level; never build
    them per request (`pydantic.create_model` in a loop).
11. **Lint every schema in a unit test** with `lint_schema()` from section 9. It flags dict fields,
    tuples, `Any`, optional keys and recursion.
12. **Do not use non-JSON-Schema keywords in raw schemas** (`nullable`, `x-*`): 400 on Opus 5.6 **[doc]**.

Example that passes `lint_schema` and is used in the tests:

```python
class Order(BaseModel):
    symbol: str = Field(description="KRX 6-digit code")
    qty: Annotated[int, Field(ge=1, le=1000)]
    limit_price: Optional[int] = Field(description="KRW; null for a market order")


class Decision(BaseModel):
    """One trading decision."""

    action: Literal["BUY", "SELL", "HOLD"]
    orders: list[Order]
    confidence: Annotated[float, Field(ge=0, le=1)]
    rationale: str
```

---

## 8. Errors, retries, timeouts **[verified]** (`probe_04`, `probe_06`, `probe_06b`, `probe_07`)

### Exception classes (importable from `anthropic`, except `SchemaCompilationRateLimitExceededError`, which is `anthropic.types.SchemaCompilationRateLimitExceededError`)

```
AnthropicError
├─ APIError
│  ├─ APIStatusError            .status_code .type .request_id .error_code .details .api_message .message .body .response
│  │  ├─ BadRequestError 400         ├─ AuthenticationError 401     ├─ PaymentRequiredError 402
│  │  ├─ PermissionDeniedError 403   ├─ NotFoundError 404           ├─ ConflictError 409
│  │  ├─ ContentTooLargeError 413    ├─ UnprocessableEntityError 422
│  │  ├─ RateLimitError 429
│  │  │   ├─ SchemaCompilationRateLimitExceededError   (error_code schema_compilation_rate_limit_exceeded)
│  │  │   └─ EnforcedSpendLimitReachedError            (error_code enforced_spend_limit_reached: monthly cap, not a rate limit)
│  │  └─ InternalServerError >=500
│  │      ├─ ServiceUnavailableError 503   ├─ GatewayTimeoutError 504   └─ OverloadedError 529
│  └─ APIConnectionError        (network failure; .__cause__ is the httpx2 error)
│      └─ APITimeoutError       (httpx2.ReadTimeout / ConnectTimeout)
└─ CredentialsError             (e.g. a named profile's config file is missing)
```

Measured with `max_retries=2`:

| Response | Raised | HTTP calls |
|---|---|---|
| 400, 401, 402, 403, 404, 413, 422 | class above | 1 (not retried) |
| 409 | `ConflictError` | 3 (retried) |
| 429 (any or no error code) | `RateLimitError` or its subclass | 3 |
| 500, 503, 504, 529 | `InternalServerError` family | 3 |
| 500 with header `x-should-retry: false` (the header is obeyed before the status rules) | `InternalServerError` | 1 |
| `httpx2.ReadTimeout`, `ConnectTimeout` | `APITimeoutError` | 1 + max_retries |
| `httpx2.ConnectError`, `RemoteProtocolError` | `APIConnectionError` | 1 + max_retries |
| 529 then 429 then 200 | no exception, parsed result | 3 |
| HTTP 200 with a non-JSON body (e.g. a proxy's HTML page, `content-type: text/html`) | `create()` **returns a plain `str`** instead of a `Message`; `parse()` raises **`AttributeError`** (`'str' object has no attribute 'content'`). Neither is an anthropic error. | 1 |
| `error` event inside an SSE stream | `APIStatusError` with `status_code == 200`, `.type == "overloaded_error"`; not retried | 1 |
| no credentials at all (no env, no profile) | client constructs; the first request raises builtin **`TypeError`** ("Could not resolve authentication method...") with 0 HTTP calls | 0 |

An unknown `error_code` keeps the status class and `e.error_code` holds the string, but `e.details` is
typed as an unrelated details class. Branch on `e.error_code` or the class, never on `type(e.details)`.

### Retry timing

- Backoff without a header: `min(0.5 * 2**n, 8.0)` seconds times a jitter in `[0.75, 1.0]`
  (measured about 0.46 s before the first retry).
- `retry-after-ms` wins over `retry-after`. Whatever the server asks is obeyed, capped only at about
  4.29 million seconds. With `retry-after: 3600` the call was still sleeping when an outer
  `asyncio.timeout(0.4)` cancelled it.
- Total attempts = `1 + max_retries`. `client.with_options(max_retries=3)` overrides per call.

### Timeouts

- Default `Timeout(connect=5.0, read=600, write=600, pool=600)`.
- Per request: `timeout=30.0` or `timeout=httpx2.Timeout(45.0, connect=3.0)` on the call, or
  `client.with_options(timeout=...)`.
- **Non-streaming size guard**: with the default client timeout and no per-call timeout, the SDK
  estimates `3600 s * max_tokens / 128_000` and raises
  `ValueError("Streaming is required for operations that may take longer than 10 minutes...")` when
  that exceeds 600 s. Measured: `max_tokens=21_333` passes, `21_334` raises. Passing any explicit
  `timeout` (per call or on the client) disables the guard. Our decisions fit in 16,000, so stay
  non-streaming with `max_tokens=16_000`.
- `httpx2.MockTransport` does not enforce timeouts; simulate one by raising `httpx2.ReadTimeout` from
  the handler.
- `asyncio.timeout()` raises builtin `TimeoutError`, which is not an anthropic error; catch it separately.

### Streaming alternative (only if `max_tokens` must exceed about 21k)

`async with client.messages.stream(model=..., max_tokens=64_000, output_format=Model, messages=...) as s:`
then `msg = await s.get_final_message()` returns a `ParsedMessage` with `parsed_output` (request has
`"stream": true` and the same `output_config.format`). Cut JSON at `max_tokens` raises
`pydantic.ValidationError` here too; empty `refusal` / `schema_enforcement_failed` return with
`parsed_output None`.

---

## 9. Tested async wrapper sketch

File: `docs/research/l2_anthropic/llm_structured.py`, tests in
`test_llm_structured.py` (28 passed, `pytest -o asyncio_mode=strict`). Copy and adapt; names are
suggestions.

Contract:

- `StructuredLLM(client, model="claude-opus-5-6", max_tokens=16_000, effort="medium", deadline_s=120.0,
  fallbacks="default" | None, schema_retries=1, cache_ttl="5m" | "1h" | None, max_concurrency=4)`
- `await llm.ask(Schema, system=str, user=str | list[content blocks], max_tokens=None, effort=None,
  deadline_s=None) -> LLMResult[Schema]`. It never raises for an LLM-side failure.
- `LLMResult`: `status`, `value`, `stop_reason`, `refusal_category`, `model_requested`, `model_served`,
  `message_id`, `request_id`, `usage` (dict), `attempts`, `fallback_ran`, `error`, `error_code`,
  `http_status`, `latency_ms`, and `.ok`.
- Caller rule: **anything but `result.ok` means no order is placed**; log the row and alert on
  `REQUEST_REJECTED`, `INTERNAL_ERROR` and repeated `RATE_LIMITED`.

| `LLMStatus` | When | What the agent should do |
|---|---|---|
| `OK` | `end_turn` and the last text block validates | use `value` |
| `TRUNCATED` | `stop_reason == "max_tokens"` | no trade; raise `max_tokens` (thinking counts toward it) |
| `REFUSED` | `stop_reason == "refusal"` (after any fallback) | no trade; log `refusal_category`; do not loop |
| `SCHEMA_FAILED` | `schema_enforcement_failed` again after one resend | no trade; check prompt and schema agree |
| `EMPTY_OUTPUT` | `end_turn` with no text block | no trade |
| `INVALID_OUTPUT` | JSON fails Pydantic validation (bounds, pattern, cut JSON) | no trade; `error` lists `field: error_type` |
| `UNEXPECTED_STOP` | `tool_use`, `pause_turn`, `model_context_window_exceeded`, unknown | no trade; investigate |
| `RATE_LIMITED` | 429 after SDK retries; `error_code` tells spend cap vs schema compilation vs plain | skip this cycle |
| `API_ERROR` | 5xx / 529 after SDK retries | skip this cycle |
| `REQUEST_REJECTED` | other 4xx (bad request, auth, model not found, beta not enabled, data retention) | alert a human; retrying will not help |
| `CONNECTION_ERROR` / `TIMEOUT` | network failure / SDK timeout or the outer deadline | skip this cycle |
| `INTERNAL_ERROR` | anything else (missing credentials `TypeError`; a non-JSON 200 that `create()` returns as a `str`) | alert |

Behaviour covered by the tests: wire parity with `messages.parse`; beta header and `fallbacks` body
field; each non-OK stop reason returns without raising and keeps `request_id` and `usage`; refusal
category; `schema_enforcement_failed` resent exactly once with an identical body, and complete-looking
JSON under that stop reason discarded; client-side bound violation; last text block wins; SDK retries
counted separately from wrapper attempts; status mapping for 429/529/500/400/401/404; connection and
timeout errors; outer deadline beating `retry-after: 3600`; non-JSON 200; missing credentials;
concurrency bound;
`lint_schema`; cost arithmetic.

```python
"""Async structured-output wrapper sketch for anthropic 2.24.0 + claude-opus-5-6.

Design choices (each one is backed by a probe in this directory):

* Uses `messages.create(output_config={"format": ...})` with `anthropic.transform_schema(Model)`
  instead of `messages.parse(output_format=Model)`. The wire request is identical
  (probe_03 / test_wire_parity), but `parse()` raises `pydantic.ValidationError` on cut-off
  JSON BEFORE the caller can read `stop_reason`, `usage` or `_request_id` (probe_02). Here the
  stop reason is checked first and the response is always kept for the audit log.
* Reads the LAST text block (the documented place for the JSON); `parse()` validates every
  text block and returns the first.
* Never raises for an LLM-side failure: the caller gets an `LLMResult` whose `status` says
  what happened. A trading node must treat every status except OK as "no decision".
* No retry loop around API errors: the SDK already retries 408/409/429/5xx and connection
  errors `max_retries` times. The only resend here is for `schema_enforcement_failed`.
* An outer `asyncio.timeout` bounds the whole call, because the SDK obeys `retry-after`
  however long it is (probe_06).
"""

from __future__ import annotations

import asyncio
import enum
import logging
import time
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

import anthropic
import pydantic
from anthropic import AsyncAnthropic
from pydantic import BaseModel

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "claude-opus-5-6"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
Effort = Literal["low", "medium", "high", "xhigh", "max"]


class LLMStatus(str, enum.Enum):
    OK = "ok"
    TRUNCATED = "max_tokens"  # raise max_tokens; output unusable
    REFUSED = "refusal"  # classifier or model declined (after any fallback)
    SCHEMA_FAILED = "schema_enforcement_failed"  # billed 200, output never matched the schema
    EMPTY_OUTPUT = "empty_output"  # end_turn without a text block
    INVALID_OUTPUT = "invalid_output"  # JSON arrived but failed client-side validation
    UNEXPECTED_STOP = "unexpected_stop"  # tool_use, pause_turn, context window, future values
    RATE_LIMITED = "rate_limited"  # 429 after the SDK's retries
    REQUEST_REJECTED = "request_rejected"  # other 4xx: a bug or account problem, alert a human
    API_ERROR = "api_error"  # 5xx/529 after the SDK's retries
    CONNECTION_ERROR = "connection_error"
    TIMEOUT = "timeout"  # SDK request timeout or the outer deadline
    INTERNAL_ERROR = "internal_error"  # anything else (missing credentials, non-JSON 200 body, ...)


@dataclass(frozen=True, slots=True)
class LLMResult(Generic[T]):
    status: LLMStatus
    value: T | None = None
    stop_reason: str | None = None
    refusal_category: str | None = None
    model_requested: str = DEFAULT_MODEL
    model_served: str | None = None
    message_id: str | None = None
    request_id: str | None = None
    usage: dict[str, Any] | None = None  # of the attempt that produced this result
    attempts: int = 0  # requests this wrapper sent (SDK-internal retries are not counted)
    fallback_ran: bool = False
    error: str | None = None
    error_code: str | None = None
    http_status: int | None = None
    latency_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.status is LLMStatus.OK and self.value is not None


# --------------------------------------------------------------------------- schema lint


def lint_schema(model: type[BaseModel]) -> list[str]:
    """Problems that make `model` unsafe as a structured-output schema. Empty list = fine.

    Run once per schema at import/startup (or in a unit test), never per request.
    """
    problems: list[str] = []
    raw = model.model_json_schema()
    defs: dict[str, Any] = raw.get("$defs", {})

    def walk(node: Any, path: str) -> None:
        if isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]")
            return
        if not isinstance(node, dict):
            return
        if node.get("type") == "object":
            props = node.get("properties") or {}
            if not props:
                problems.append(f"{path}: dict/free-form object; the SDK sends it as an object with no keys, so it comes back {{}}")
            optional = sorted(set(props) - set(node.get("required", [])))
            if optional:
                problems.append(f"{path}: keys {optional} are not required; make them required and use `X | None` for a missing value")
        if "prefixItems" in node:
            problems.append(f"{path}: tuple; the SDK drops prefixItems and sends an untyped array")
        if node.get("type") == "array" and "items" not in node and "prefixItems" not in node:
            problems.append(f"{path}: array without an item type")
        if not ({"type", "anyOf", "oneOf", "allOf", "$ref", "enum", "const"} & node.keys()) and path.count("/properties/"):
            problems.append(f"{path}: untyped value (Any); transform_schema raises ValueError")
        for key in ("properties", "$defs"):
            for name, sub in (node.get(key) or {}).items():
                walk(sub, f"{path}/{key}/{name}")
        for key in ("items", "anyOf", "oneOf", "allOf", "prefixItems"):
            if key in node:
                walk(node[key], f"{path}/{key}")

    walk(raw, "#")

    def refs(node: Any) -> set[str]:
        out: set[str] = set()
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                out.add(ref.rsplit("/", 1)[-1])
            for v in node.values():
                out |= refs(v)
        elif isinstance(node, list):
            for v in node:
                out |= refs(v)
        return out

    graph = {name: refs(sub) for name, sub in defs.items()}

    def reaches(start: str, target: str, seen: set[str]) -> bool:
        for nxt in graph.get(start, ()):
            if nxt == target or (nxt not in seen and reaches(nxt, target, seen | {nxt})):
                return True
        return False

    for name in graph:
        if reaches(name, name, {name}):
            problems.append(f"#/$defs/{name}: recursive schema (not supported by structured outputs)")

    try:
        anthropic.transform_schema(model)
    except ValueError as e:
        problems.append(f"transform_schema failed: {e}")
    return problems


# --------------------------------------------------------------------------- wrapper


class StructuredLLM:
    """One instance per process; share the `AsyncAnthropic` client (it owns the connection pool)."""

    def __init__(
        self,
        client: AsyncAnthropic,
        *,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 16_000,
        effort: Effort = "medium",
        deadline_s: float = 120.0,
        fallbacks: Literal["default"] | None = "default",
        schema_retries: int = 1,
        cache_ttl: Literal["5m", "1h"] | None = "5m",
        max_concurrency: int = 4,
    ) -> None:
        self._client = client
        self._model = model
        self._max_tokens = max_tokens
        self._effort: Effort = effort
        self._deadline_s = deadline_s
        self._fallbacks = fallbacks
        self._schema_retries = schema_retries
        self._cache_ttl = cache_ttl
        self._sem = asyncio.Semaphore(max_concurrency)
        self._formats: dict[type[BaseModel], dict[str, Any]] = {}

    def _format(self, schema: type[BaseModel]) -> dict[str, Any]:
        fmt = self._formats.get(schema)
        if fmt is None:
            fmt = {"type": "json_schema", "schema": anthropic.transform_schema(schema)}
            self._formats[schema] = fmt
        return fmt

    def _system(self, system: str) -> list[dict[str, Any]]:
        block: dict[str, Any] = {"type": "text", "text": system}
        if self._cache_ttl is not None:
            cc: dict[str, Any] = {"type": "ephemeral"}
            if self._cache_ttl == "1h":
                cc["ttl"] = "1h"
            block["cache_control"] = cc
        return [block]

    async def ask(
        self,
        schema: type[T],
        *,
        system: str,
        user: str | list[dict[str, Any]],
        max_tokens: int | None = None,
        effort: Effort | None = None,
        deadline_s: float | None = None,
    ) -> LLMResult[T]:
        """Ask for one `schema` instance. Keep `system` byte-stable; put volatile data in `user`."""
        started = time.monotonic()
        attempts = 0
        result: LLMResult[T] = LLMResult(status=LLMStatus.INTERNAL_ERROR, model_requested=self._model)

        def done(**kw: Any) -> LLMResult[T]:
            return LLMResult(
                model_requested=self._model,
                attempts=attempts,
                latency_ms=int((time.monotonic() - started) * 1000),
                **kw,
            )

        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens or self._max_tokens,
            "system": self._system(system),
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": effort or self._effort, "format": self._format(schema)},
        }
        try:
            async with self._sem, asyncio.timeout(deadline_s or self._deadline_s):
                while True:
                    attempts += 1
                    if self._fallbacks is not None:
                        msg = await self._client.beta.messages.create(
                            betas=[FALLBACK_BETA], fallbacks=self._fallbacks, **kwargs
                        )
                    else:
                        msg = await self._client.messages.create(**kwargs)
                    if not hasattr(msg, "stop_reason"):
                        # a 200 whose body is not JSON (a proxy's HTML page) comes back as a plain str
                        return done(status=LLMStatus.INTERNAL_ERROR,
                                    error=f"unexpected response type {type(msg).__name__}: {str(msg)[:80]!r}")
                    result = self._classify(schema, msg, done)
                    if result.status is LLMStatus.SCHEMA_FAILED and attempts <= self._schema_retries:
                        log.warning("schema_enforcement_failed (request_id=%s); resending once", result.request_id)
                        continue
                    return result
        except TimeoutError:  # the outer deadline; anthropic.APITimeoutError is handled below
            return done(status=LLMStatus.TIMEOUT, error=f"deadline of {deadline_s or self._deadline_s}s exceeded")
        except anthropic.RateLimitError as e:
            return done(status=LLMStatus.RATE_LIMITED, **_status_error_fields(e))
        except anthropic.APIStatusError as e:
            status = LLMStatus.API_ERROR if e.status_code >= 500 else LLMStatus.REQUEST_REJECTED
            return done(status=status, **_status_error_fields(e))
        except anthropic.APITimeoutError as e:  # subclass of APIConnectionError: catch it first
            return done(status=LLMStatus.TIMEOUT, error=str(e))
        except anthropic.APIConnectionError as e:
            return done(status=LLMStatus.CONNECTION_ERROR, error=f"{e} (cause: {type(e.__cause__).__name__})")
        except Exception as e:  # noqa: BLE001 - boundary: the trading loop must not die on an LLM call
            log.exception("unexpected failure in the LLM call")
            return done(status=LLMStatus.INTERNAL_ERROR, error=f"{type(e).__name__}: {e}")

    @staticmethod
    def _classify(schema: type[T], msg: Any, done: Any) -> LLMResult[T]:
        usage = msg.usage.to_dict() if msg.usage is not None else None
        iterations = getattr(msg.usage, "iterations", None) or []
        common: dict[str, Any] = {
            "stop_reason": msg.stop_reason,
            "model_served": msg.model,
            "message_id": msg.id,
            "request_id": msg._request_id,
            "usage": usage,
            "fallback_ran": any(getattr(i, "type", None) == "fallback_message" for i in iterations),
        }
        reason = msg.stop_reason
        if reason == "refusal":
            details = msg.stop_details  # informational only: may be None, category may be None
            return done(status=LLMStatus.REFUSED, refusal_category=getattr(details, "category", None), **common)
        if reason == "max_tokens":
            return done(status=LLMStatus.TRUNCATED, **common)
        if reason == "schema_enforcement_failed":
            return done(status=LLMStatus.SCHEMA_FAILED, **common)
        if reason != "end_turn":
            return done(status=LLMStatus.UNEXPECTED_STOP, **common)
        text = next((b.text for b in reversed(msg.content) if b.type == "text"), None)
        if not text:
            return done(status=LLMStatus.EMPTY_OUTPUT, **common)
        try:
            value = schema.model_validate_json(text)
        except pydantic.ValidationError as e:
            brief = "; ".join(f"{'.'.join(map(str, x['loc'])) or '<root>'}: {x['type']}" for x in e.errors()[:5])
            return done(status=LLMStatus.INVALID_OUTPUT, error=brief, **common)
        return done(status=LLMStatus.OK, value=value, **common)


def _status_error_fields(e: anthropic.APIStatusError) -> dict[str, Any]:
    return {
        "error": f"{e.type}: {e.api_message}" if e.type else str(e),
        "error_code": e.error_code,
        "http_status": e.status_code,
        "request_id": e.request_id,
    }


# --------------------------------------------------------------------------- cost (prices: bundled claude-api skill, 2026-12)

OPUS_5_6_USD_PER_MTOK = {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write_5m": 5.00, "cache_write_1h": 8.00}


def estimate_cost_usd(usage: dict[str, Any], prices: dict[str, float] = OPUS_5_6_USD_PER_MTOK) -> float:
    """Rough cost of one attempt from `usage.to_dict()`. Valid only for the model the prices belong to."""
    creation = usage.get("cache_creation") or {}
    w5 = creation.get("ephemeral_5m_input_tokens")
    w1 = creation.get("ephemeral_1h_input_tokens") or 0
    if w5 is None:  # no per-TTL breakdown: assume the 5-minute price
        w5 = usage.get("cache_creation_input_tokens") or 0
    total = (
        (usage.get("input_tokens") or 0) * prices["input"]
        + (usage.get("output_tokens") or 0) * prices["output"]
        + (usage.get("cache_read_input_tokens") or 0) * prices["cache_read"]
        + w5 * prices["cache_write_5m"]
        + w1 * prices["cache_write_1h"]
    )
    return total / 1_000_000
```

Usage sketch inside a LangGraph node (pattern only; the node wiring itself is UNTESTED here):

```python
# built once at startup and shared; closed with `await client.close()` at shutdown
# client = AsyncAnthropic(max_retries=2)            # credentials from ANTHROPIC_API_KEY
# llm = StructuredLLM(client, deadline_s=90.0)
#
# async def decide_node(state):
#     res = await llm.ask(Decision, system=SYSTEM_PROMPT, user=render_snapshot(state))
#     record_llm_call(res)                          # status, request_id, usage, value.model_dump(mode="json")
#     if not res.ok:
#         return {"decision": None, "llm_status": res.status.value}
#     return {"decision": res.value.model_dump(mode="json"), "llm_status": "ok"}
```

---

## 10. Model-specific facts for `claude-opus-5-6` **[doc]** (bundled skill, not runtime-tested)

- Model ID is exactly `claude-opus-5-6` (no date suffix). It is in the installed SDK's `ModelParam`
  literal **[verified]**. 1M context, 128K max output, $4 / $20 per MTok input / output.
- **Requires 30-day data retention.** Under zero data retention every request is a 400 unless Anthropic
  has authorised the organisation. Check the account before go-live.
- Thinking is always on. Omit `thinking` (or send `{"type": "adaptive"}`); `{"type": "disabled"}` and
  `budget_tokens` are 400s. Control depth with `output_config.effort`; the default is `medium`.
- `temperature`, `top_p`, `top_k`, assistant prefill and forced `tool_choice` (`any` / `tool`) are 400s.
  Structured outputs are the replacement for all three.
- Output that never matches the schema is a **billed HTTP 200 with
  `stop_reason: "schema_enforcement_failed"`**. The SDK neither retries nor raises. Discard the
  content; resending can succeed.
- Check `stop_reason` before parsing. At `end_turn` read the JSON from the **last** text block and read
  values by key.
- Leave room in `max_tokens`: about twice the expected output, and thinking counts toward the limit
  even when it is not returned. 16,000 is the suggested floor for our decisions.
- Refusals: HTTP 200 with `stop_reason: "refusal"`; `stop_details` is informational and can be `null`.
  Branch on `stop_reason` only. With a schema, a refusal can come back with no fallback attempt even
  when `fallbacks` is set.
- Server-side fallback: beta header `server-side-fallback-2026-07-01`; `fallbacks: "default"` needs that
  exact header. Permitted fallback targets for Opus 5.6 are `claude-opus-5-5`, `claude-opus-5`,
  `claude-opus-4-8`. It triggers on policy declines only, never on rate limits or overloads. Not
  available on the Batches API, Bedrock, Vertex or Foundry. A beta header the organisation is not
  enabled for is a 400 on every request, so keep a config switch to turn it off.
- Prompt caching: prefix match over `tools` then `system` then `messages`. (The reference itself says
  to check the caching docs before relying on the next figure.) Minimum cacheable prefix on
  Opus 5.6 is 512 tokens; shorter prefixes silently do not cache. Cache reads cost 0.05x input on
  Opus 5.6, writes 1.25x (5-minute TTL) or 2x (1-hour TTL). Changing `effort` or `thinking`
  invalidates the cache, so pin effort per route. `max_tokens: 0` pre-warming is rejected together
  with `output_config.format`.
- Schema compilation: first use of a schema is slower; cached 24 h; too many distinct schemas can
  return 429 with `error_code` `schema_compilation_rate_limit_exceeded`.
- Structured outputs are incompatible with citations and prefill; they work with streaming, batches,
  token counting and thinking.

### Caching plan for our three loops

- Put the stable instructions (role, rules, output conventions, market rules) in **one frozen `system`
  text block** with `cache_control: {"type": "ephemeral"}`. No date, account number, mode flag or
  position data in it.
- Put everything volatile (KST timestamp, quotes, holdings, open orders) in the `user` message.
- Intraday loop calls less than 5 minutes apart keep the 5-minute cache warm for free. For a 5 to 60
  minute cadence use `ttl: "1h"` (write costs 2x). Pre-market and close runs are single calls; caching
  gives nothing there unless several calls share the prefix.
- Verify with `usage.cache_read_input_tokens > 0` on the second call of a burst, and store the usage
  dict per call so a regression is visible.
- If the system prompt is under 512 tokens the marker does nothing; that is harmless.

---

## 11. DO / DO NOT

DO

- DO build one `AsyncAnthropic` at startup, share it, and `await client.close()` (or `async with`) at
  shutdown. Closing the client closes an injected `http_client` too **[verified]**.
- DO inject transports with `DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))`; it keeps
  the SDK's timeout and limits **[verified]**.
- DO pass `api_key=` and `base_url=` explicitly in tests so no environment variable
  (`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, `ANTHROPIC_PROFILE`,
  `ANTHROPIC_CONFIG_DIR`, `ANTHROPIC_CUSTOM_HEADERS`) changes behaviour. This sandbox has
  `ANTHROPIC_BASE_URL` set **[verified]**.
- DO check `stop_reason == "end_turn"` before using any output, and handle `max_tokens`, `refusal` and
  `schema_enforcement_failed` explicitly.
- DO wrap every call in `asyncio.timeout(deadline)` and treat builtin `TimeoutError` separately.
- DO log `_request_id`, `id`, `model`, `stop_reason`, `usage.to_dict()` and the validated output with
  every decision.
- DO catch exceptions most specific first: `RateLimitError` before `APIStatusError`, `OverloadedError`
  before `InternalServerError`, `APITimeoutError` before `APIConnectionError`.
- DO keep `max_tokens <= 21_333` for non-streaming calls on the default timeout, or pass an explicit
  `timeout`.
- DO lint schemas with `lint_schema()` in CI and keep them module-level and stable.
- DO keep hard risk limits in deterministic code after the LLM.

DO NOT

- DO NOT `import httpx` for anything given to the SDK. `httpx.AsyncClient`, `httpx.MockTransport` and
  `httpx.Timeout` are rejected with `TypeError: ... is from the httpx package, but this SDK uses httpx2`
  **[verified]**. Mocking libraries written for `httpx` (`respx`, `pytest-httpx`; neither is installed, UNTESTED) target the other package; use `httpx2.MockTransport`.
- DO NOT treat `parsed_output is not None` as success, and do not let `pydantic.ValidationError` from
  `parse()` escape as an unhandled crash.
- DO NOT write a retry loop around API errors; raise or lower `max_retries` instead. The only resend
  worth having is one for `schema_enforcement_failed`.
- DO NOT use `dict`, `Any`, `tuple`, `set`, recursive models or defaulted fields in output schemas.
- DO NOT rely on `ge` / `le` / `pattern` / `max_length` being enforced by the API.
- DO NOT send `temperature`, `top_p`, `top_k`, `thinking={"type": "disabled"}`, `budget_tokens`,
  assistant prefill or forced `tool_choice` to `claude-opus-5-6` **[doc]**.
- DO NOT pass `fallbacks` without `betas=["server-side-fallback-2026-07-01"]`; the SDK will not add the
  header **[verified]**.
- DO NOT pass both `output_format` and `output_config["format"]`.
- DO NOT put timestamps, account ids or per-request data in the cached `system` block.
- DO NOT branch on `stop_details` (it can be `None` on a refusal) or on error message text.
- DO NOT store the SDK response object in LangGraph state; store plain dicts.
- DO NOT route these calls through LangChain's `with_structured_output` or another framework helper
  without checking it knows `claude-opus-5-6`: helpers that force a tool call or send sampling
  parameters get a 400, and JSON-schema modes return empty dict fields **[doc]**.
- DO NOT put a real API key in code, tests or the Docker image; read it from the environment.

---

## 12. Probe scripts (all in `docs/research/l2_anthropic/`)

Run with `/home/user/Jeju-AI-agent/.venv/bin/python <script>` from that directory
(`PYTHONDONTWRITEBYTECODE=1`). All exited 0 in this session; outputs are saved beside them.

| Script | Output | What it shows |
|---|---|---|
| `fakes.py` | | `message_body()`, `error_body()`, `Recorder`, `make_client()` shared by all probes and tests |
| `probe_01_parse_basic.py` | `probe_01.out` | `parse()` signature, wire headers and body, response fields |
| `probe_02_stop_reasons.py` | `probe_02.out` | 17 response shapes versus `parse()` behaviour |
| `probe_03_schema_transform.py` | `probe_03.out` | before/after schema for 34 type shapes; parity with `transform_schema`; determinism |
| `probe_04_errors_retries_timeouts.py` | `probe_04.out` | status to exception matrix, retries, backoff, timeouts, `max_tokens` guard, `httpx` rejection |
| `probe_05_beta_fallbacks_and_combos.py` | `probe_05.out` | beta `parse` with `betas` + `fallbacks`, fallback block and `usage.iterations`, parameter combinations, raw response |
| `probe_06_parse_semantics_and_ops.py` | `probe_06.out` | client-side validation table, long `retry-after`, env handling |
| `probe_06b_no_credentials.py` | `probe_06b.out` | request with no credentials raises `TypeError` before sending |
| `probe_07_stream_parse.py` | `probe_07.out` | `messages.stream(output_format=...)` on canned SSE, stream error event |
| `probe_08_misc.py` | `probe_08.out` | `with_options` sharing, exception inheritance, where the error-code classes live |
| `notes_snippets.py` | `notes_snippets.out` | snippets A to E of section 3, verbatim |
| `llm_structured.py` | | the wrapper sketch |
| `test_llm_structured.py` | `pytest.out` | 28 tests: `python -m pytest test_llm_structured.py -q -p no:cacheprovider --rootdir=. -c /dev/null -o asyncio_mode=strict -o asyncio_default_fixture_loop_scope=function` |

SDK sources read: `anthropic/resources/messages/messages.py` (`AsyncMessages.parse`),
`anthropic/resources/beta/messages/messages.py`, `anthropic/lib/_parse/_transform.py`,
`anthropic/lib/_parse/_response.py`, `anthropic/types/parsed_message.py`,
`anthropic/types/stop_reason.py`, `anthropic/types/refusal_stop_details.py`,
`anthropic/types/beta/beta_fallbacks_param.py`, `anthropic/types/beta/beta_fallback_param.py`,
`anthropic/_base_client.py` (retry and timeout logic), `anthropic/_constants.py`, `anthropic/_client.py`.

---

## 13. Open questions (need a live API call or an account check; none was made)

1. Does our organisation have the `server-side-fallback-2026-07-01` beta, and does the live API accept
   `fallbacks: "default"` together with `output_config.format` on `claude-opus-5-6`? If the beta is not
   enabled, every request with the header is a 400. The wrapper default is `fallbacks="default"`
   following the reference guidance; the design team should decide the default and keep the switch.
2. Is the account on 30-day data retention? `claude-opus-5-6` returns 400 on every request under zero
   data retention unless authorised.
3. How often does `schema_enforcement_failed` occur for our schemas, and does one resend clear it?
   Only production data answers this; the wrapper logs it.
4. Does the live API accept optional (non-required) keys, top-level array schemas, or `Decimal`'s
   `anyOf[number, string]`, and are there limits on schema size or the number of optional parameters?
   The rules in section 7 avoid all of these so the answer is not needed for launch.
5. Real latency and thinking-token usage per effort level for our prompts (to size `deadline_s` and
   `max_tokens`). Start at `medium`, 16,000 and 90 to 120 s, then measure.
6. Whether our system prompt exceeds the 512-token cache minimum, and the actual cache hit rate in the
   intraday loop.
7. Rate limits (RPM / ITPM / OTPM) of the account tier, to size `max_concurrency`.

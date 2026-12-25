# l9_telegram — Telegram Bot API over plain httpx (alerts + operator commands)

Date of research: 2026-12-22. Author: research agent l9_telegram.

## 0. Evidence status — read this first

| Label | Meaning in this file |
|---|---|
| **VERIFIED** | Stated by a WebSearch answer summary obtained this session. I read the summary, not the page. |
| **RAN** | Observed by running code in this sandbox (httpx 0.29.0, Python 3.13.18, pytest 9.2.0, pytest-asyncio 1.5.0) against `httpx.MockTransport`. This proves our client's behaviour and httpx's behaviour. It proves nothing about what the real Telegram server does. |
| **RECALL** | My memory of the Bot API docs (training cutoff mid-2026). Not checked this session. |
| **GUESS** | Inference. |

**Search budget.** Only one WebSearch call succeeded; the shared budget (200 calls per turn) was exhausted on the second call. So almost all Bot API facts below are RECALL. api.telegram.org is blocked here, so nothing was tested against the real API. The Bot API has been stable in these areas for years, and my recall of them is high-confidence, but the one search that did succeed surfaced a change I did not know about (section 1.3), so the page should be re-checked before relying on rarely used parameters.

Sources for the VERIFIED rows (search summary of official pages):
- https://core.telegram.org/bots/api
- https://core.telegram.org/bots/api/methods/sendmessage.md
- https://core.telegram.org/bots/api-changelog

## 1. Transport basics

### 1.1 Request shape (RECALL)

```
POST https://api.telegram.org/bot<TOKEN>/<methodName>
Content-Type: application/json

{"chat_id": 5550001, "text": "hello"}
```

- GET and POST both work; parameters may be a query string, `application/x-www-form-urlencoded`, `application/json` (not for file upload) or `multipart/form-data`. We use JSON POST only.
- With JSON, nested objects such as `reply_markup` and `link_preview_options` are sent as real JSON objects. With form encoding they must be JSON-serialized strings. Sticking to JSON avoids that trap.
- Method names are case-insensitive. All requests must be HTTPS and UTF-8.
- The token is part of the URL path. Format `<bot_id>:<35-ish chars of [A-Za-z0-9_-]>`.

### 1.2 Response envelope (RECALL)

Success:
```json
{"ok": true, "result": {"message_id": 101, "date": 1798000000, "chat": {"id": 5550001, "type": "private"}, "text": "hello"}}
```

Failure (HTTP status mirrors `error_code`):
```json
{"ok": false, "error_code": 429, "description": "Too Many Requests: retry after 7", "parameters": {"retry_after": 7}}
```

`parameters` is the optional `ResponseParameters` object:

| Field | Type | Meaning |
|---|---|---|
| `retry_after` | Integer (seconds) | Flood control: wait this long before repeating the request. |
| `migrate_to_chat_id` | Integer | The group was upgraded to a supergroup with this id. Use the new id from now on. |

`description` is human-readable and may change; branch on `error_code` and `parameters`, and use `description` substrings only for the few cases in section 7.

### 1.3 A change found this session (VERIFIED, summary only)

The search summary of the official changelog says: "Added the class `EphemeralMessageParameters` and replaced the parameters `receiver_user_id` and `callback_query_id` in the methods `sendMessage` ...". The same summary lists a method `sendRichMessage` with an optional `reply_parameters`. Both are newer than my recall. Neither is needed for our use (plain `sendMessage` with `chat_id`, `text`, `parse_mode`, `reply_markup`), but it shows the parameter table in 2.1 is not guaranteed complete.

## 2. sendMessage

### 2.1 Parameters

| Parameter | Type | Required | Notes | Status |
|---|---|---|---|---|
| `chat_id` | Integer or String | yes | Numeric id, or `@channelusername`. Private chat id equals the user's id. Groups are negative; supergroups and channels look like `-100xxxxxxxxxx`. Store as 64-bit integer. | RECALL |
| `text` | String | yes | "1-4096 characters after entities parsing". | **VERIFIED** |
| `parse_mode` | String | no | `"HTML"`, `"MarkdownV2"`, or legacy `"Markdown"`. Omit for plain text. | RECALL |
| `entities` | Array of MessageEntity | no | Alternative to `parse_mode`. | RECALL |
| `link_preview_options` | LinkPreviewOptions | no | Controls link preview generation. Use `{"is_disabled": true}` for alerts. Replaced the old `disable_web_page_preview` boolean (Bot API 7.0). | **VERIFIED** that the parameter exists and its type; the `is_disabled` field name and the 7.0 history are RECALL |
| `disable_notification` | Boolean | no | Silent delivery. Useful for routine fills; leave off for risk alerts. | RECALL |
| `protect_content` | Boolean | no | Blocks forwarding and saving. | RECALL |
| `message_thread_id` | Integer | no | Forum topic in a supergroup. | RECALL |
| `reply_parameters` | ReplyParameters | no | `{"message_id": 123}`. Replaced `reply_to_message_id` (Bot API 7.0). | RECALL; the search summary could not confirm it on `sendMessage` |
| `reply_markup` | InlineKeyboardMarkup / ReplyKeyboardMarkup / ReplyKeyboardRemove / ForceReply | no | See section 5. | RECALL |
| `business_connection_id`, `message_effect_id`, `allow_paid_broadcast`, `direct_messages_topic_id`, `suggested_post_parameters` | various | no | Not needed. | RECALL |
| ephemeral-message parameters | `EphemeralMessageParameters` | no | See 1.3. Exact parameter name unknown. | VERIFIED that it exists; name unknown |

Returns the sent `Message`. Fields we use: `message_id` (Integer), `date` (Unix seconds), `chat.id`, `text`.

Minimal request we send (RAN — this is the exact body our notifier produces):
```json
{"chat_id": 5550001, "text": "<b>삼성전자 &lt;005930&gt; &amp; 매수</b>", "parse_mode": "HTML", "link_preview_options": {"is_disabled": true}}
```

### 2.2 parse_mode HTML (RECALL)

Escaping rule: every `<`, `>` and `&` that is not part of a tag or entity must be written `&lt;`, `&gt;`, `&amp;`. Named entities supported: only `&lt;` `&gt;` `&amp;` `&quot;`. Numeric entities (`&#128200;`) are supported. Quotes need escaping only inside attribute values.

```python
def escape_html(value):  # body text
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def escape_attr(value):  # inside href="..."
    return escape_html(value).replace('"', "&quot;")
```

Supported tags:

| Markup | Effect |
|---|---|
| `<b>`, `<strong>` | bold |
| `<i>`, `<em>` | italic |
| `<u>`, `<ins>` | underline |
| `<s>`, `<strike>`, `<del>` | strikethrough |
| `<span class="tg-spoiler">`, `<tg-spoiler>` | spoiler |
| `<a href="https://...">` | link; `tg://user?id=123` mentions a user |
| `<code>` | inline monospace |
| `<pre>` | monospace block; `<pre><code class="language-python">` adds a language |
| `<blockquote>`, `<blockquote expandable>` | quote |
| `<tg-emoji emoji-id="...">` | custom emoji |

Rules: tags may nest, except that `<pre>` and `<code>` cannot contain other formatting. Any other tag (`<br>`, `<p>`, `<div>`, `<table>`) is rejected with a 400 — use `\n` for line breaks and `<pre>` for tables. An unescaped `<` in dynamic text (a stock name, an exception message, an LLM rationale) fails the whole message:

```json
{"ok": false, "error_code": 400, "description": "Bad Request: can't parse entities: Unsupported start tag \"x\" at byte offset 6"}
```

Recommendation: HTML over MarkdownV2. MarkdownV2 requires escaping 18 characters (`_*[]()~`>#+-=|{}.!`), and `.`, `-`, `(`, `+` appear in every price and quantity. HTML needs three.

### 2.3 The 4096 limit

- VERIFIED: the limit is "1-4096 characters after entities parsing", so tags do not count and `&amp;` counts as one character.
- RECALL: over the limit returns `400 Bad Request: message is too long`. Empty text returns `400 Bad Request: message text is empty`. Telegram does not split for you.
- RECALL, lower confidence: the unit is UTF-16 code units (the unit used for `MessageEntity.offset`/`length`), so most emoji count 2. Hangul is 1 either way.
- RECALL: at most 100 entities per message; extra ones are ignored.
- Other limits (RECALL): photo/document `caption` 0-1024; `answerCallbackQuery.text` 0-200; `callback_data` 1-64 bytes.

Our splitter (section 9) defaults to measuring the raw markup in UTF-16 units. That is always greater than or equal to the documented measure under either unit interpretation, so it can split early but never late.

## 3. Rate limits and 429

### 3.1 Limits (RECALL — from the official Bots FAQ; the confirming search was refused)

| Scope | Limit |
|---|---|
| One chat | about 1 message per second. Short bursts are tolerated, then 429. |
| One group | 20 messages per minute |
| All chats together (bulk) | about 30 messages per second |
| Paid broadcast (`allow_paid_broadcast`) | up to 1000 per second, paid in Stars — irrelevant here |

Telegram does not publish exact per-method quotas; the server decides and tells you through `retry_after`. A single operator chat will only hit the per-chat limit, typically when a burst of fills arrives or a long report is split into several parts.

### 3.2 Handling 429 (RECALL for the wire format; RAN for our handling)

```json
{"ok": false, "error_code": 429, "description": "Too Many Requests: retry after 7", "parameters": {"retry_after": 7}}
```

- Sleep `retry_after` seconds (we add 0.5 s) and resend the same request. Retrying sooner extends the penalty.
- `retry_after` is normally a few seconds but can be minutes after sustained abuse. Cap what you are willing to sleep (we cap at 120 s and raise above that).
- If `parameters` is missing, parse `retry after N` from `description` as a fallback.
- Keep the wait out of the trading path: alerts go through a queue drained by a background task.

## 4. getUpdates long polling

### 4.1 Parameters (RECALL)

| Parameter | Type | Default | Notes |
|---|---|---|---|
| `offset` | Integer | — | Id of the first update to return. Must be `last_update_id + 1` to confirm everything up to `last_update_id`. A negative value counts from the end of the queue: `-1` returns only the newest update and forgets all earlier ones. |
| `limit` | Integer | 100 | 1-100. |
| `timeout` | Integer (seconds) | 0 | 0 is short polling (testing only). A positive value holds the connection until an update arrives or the timeout passes. 25-50 is usual. |
| `allowed_updates` | Array of String | all except `chat_member`, `message_reaction`, `message_reaction_count` | e.g. `["message", "callback_query"]`. The list is remembered server-side until changed. It does not affect updates created before the call, so unwanted types can still arrive briefly — the dispatcher must ignore types it does not handle. |

Returns `Array of Update`, ordered by `update_id`.

Request our poller sends (RAN):
```json
{"offset": 504, "limit": 100, "timeout": 25, "allowed_updates": ["message", "callback_query"]}
```

### 4.2 Semantics (RECALL)

- An update is confirmed (deleted server-side) once getUpdates is called with an `offset` higher than its `update_id`. If you never raise the offset you get the same updates forever.
- Unconfirmed updates are kept for at most 24 hours.
- `update_id` values increase sequentially while the bot is active; after a week without updates the next id may be chosen randomly. Never assume continuity across long gaps; always use "last seen + 1".
- getUpdates and webhooks are mutually exclusive. With a webhook set:
  ```json
  {"ok": false, "error_code": 409, "description": "Conflict: can't use getUpdates method while webhook is active; use deleteWebhook to delete the webhook first"}
  ```
  Fix: call `deleteWebhook` once (optionally `{"drop_pending_updates": true}`).
- Only one long-poll consumer per token. A second one produces:
  ```json
  {"ok": false, "error_code": 409, "description": "Conflict: terminated by other getUpdates request; make sure that only one bot instance is running"}
  ```
  This matters for us: one VM, one container, one poller task. A dev laptop running the same token will steal updates from production. Use a separate bot token for the mock/paper environment.
- The HTTP read timeout must exceed the long-poll `timeout`. httpx's default is 5 s (RAN: `Timeout(timeout=5.0)`), which would abort every long poll. We pass a per-request read timeout of `timeout + 10`.

### 4.3 Update and Message shapes (RECALL)

Text command:
```json
{
  "update_id": 503,
  "message": {
    "message_id": 88,
    "date": 1798000000,
    "chat": {"id": 5550001, "type": "private", "first_name": "Op"},
    "from": {"id": 5550001, "is_bot": false, "first_name": "Op", "language_code": "ko"},
    "text": "/status 005930",
    "entities": [{"type": "bot_command", "offset": 0, "length": 7}]
  }
}
```

- Exactly one optional payload field is present per update: `message`, `edited_message`, `channel_post`, `callback_query`, `my_chat_member`, ...
- `chat.type` is `"private"`, `"group"`, `"supergroup"` or `"channel"`.
- `from` is absent for channel posts. `message.date` is Unix seconds.
- In groups a command may arrive as `/status@OurBotName`. With privacy mode on (the default) the bot only receives commands, replies to its own messages and service messages.
- `setMyCommands` (`{"commands": [{"command": "status", "description": "..."}]}`) fills the client's command menu. Command names: 1-32 characters, lowercase letters, digits, underscore.

## 5. Inline keyboards, callback_query, answerCallbackQuery

### 5.1 Sending buttons (RECALL)

`reply_markup` for an approve/reject prompt (RAN — exact object our helper builds):
```json
{"inline_keyboard": [[{"text": "승인", "callback_data": "apv:42:ok"}, {"text": "거부", "callback_data": "apv:42:no"}]]}
```

- `inline_keyboard` is an array of rows; each row is an array of `InlineKeyboardButton`.
- A button has `text` plus exactly one action field: `callback_data` (1-64 **bytes**), `url`, `web_app`, `login_url`, `switch_inline_query`, `copy_text`, ...
- 64 bytes is small: put only an opaque id and a verdict in `callback_data` and keep the order details in SQLite. A UUID (36 bytes) plus prefix fits; a JSON blob does not.
- `callback_data` comes back from the client unsigned. Treat it as untrusted input: look the id up in the DB and check its state, never execute what the string says.
- GUESS/RECALL, low confidence: Bot API 9.4 (early 2026) added an optional button `style` (`"primary"`, `"success"`, `"danger"`). Not needed; needs the official page before use.

### 5.2 The callback_query update (RECALL)

```json
{
  "update_id": 504,
  "callback_query": {
    "id": "4382bfdwdsb323b2d9",
    "from": {"id": 5550001, "is_bot": false, "first_name": "Op"},
    "message": {"message_id": 101, "date": 1798000000, "chat": {"id": 5550001, "type": "private"}, "text": "삼성전자 10주 매수 승인?"},
    "chat_instance": "-8123456789012345678",
    "data": "apv:42:ok"
  }
}
```

| Field | Type | Notes |
|---|---|---|
| `id` | String | Pass to `answerCallbackQuery`. |
| `from` | User | Who pressed. In a group this can be any member — check it. |
| `message` | MaybeInaccessibleMessage | The message that carried the button. Optional. For very old messages only `chat`, `message_id` and `date: 0` are present. |
| `data` | String | Our `callback_data`. Optional (absent for game buttons). |
| `chat_instance` | String | Opaque. |
| `inline_message_id` | String | Only for messages sent via inline mode; we do not use it. |

There is no timestamp on the callback itself (`message.date` is when the prompt was sent). Approval expiry must therefore be enforced by our own `expires_at` column, not by Telegram data.

### 5.3 answerCallbackQuery (RECALL)

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `callback_query_id` | String | yes | |
| `text` | String | no | 0-200 characters. Shown as a toast. |
| `show_alert` | Boolean | no | `true` shows a modal dialog instead of a toast. |
| `url` | String | no | Games / deep links only. |
| `cache_time` | Integer | no | Seconds the client may cache the answer. Default 0. |

Returns `true`. Rules:
- Always answer, even with no text. Until answered, the client shows a loading spinner on the button.
- Answer promptly. Late answers fail with:
  ```json
  {"ok": false, "error_code": 400, "description": "Bad Request: query is too old and response timeout expired or query ID is invalid"}
  ```
  The exact deadline is not documented as far as I recall (commonly reported as tens of seconds). Consequence: answer first, then do slow work (order placement), then edit the message with the outcome.
- A given callback can be answered once.

### 5.4 editMessageText (RECALL)

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `chat_id` | Integer or String | yes, unless `inline_message_id` | |
| `message_id` | Integer | yes, unless `inline_message_id` | |
| `inline_message_id` | String | alternative | |
| `text` | String | yes | 1-4096 after entity parsing. |
| `parse_mode` / `entities` | | no | |
| `link_preview_options` | LinkPreviewOptions | no | |
| `reply_markup` | InlineKeyboardMarkup | no | **Omitting it removes the keyboard.** Pass the same markup again to keep the buttons. |
| `business_connection_id` | String | no | |

Returns the edited `Message` (or `true` for inline messages). Related: `editMessageReplyMarkup` changes only the keyboard; `deleteMessage` removes the message.

- Editing to identical text and markup fails; treat as success:
  ```json
  {"ok": false, "error_code": 400, "description": "Bad Request: message is not modified: specified new message content and reply markup are exactly the same as a current content and reply markup of the message"}
  ```
- RECALL, lower confidence: a bot can edit its own messages without a time limit (the 48-hour limit applies to `deleteMessage` and to business messages). Open question 6.

### 5.5 Approve / reject flow we should implement

1. Agent proposes an order. Insert `approvals(id, payload, status='pending', expires_at, tg_chat_id, tg_message_id)`.
2. `sendMessage` with the keyboard from 5.1; store the returned `message_id`.
3. Poller receives `callback_query`. Check chat and user allow-list. Parse `apv:<id>:<ok|no>`.
4. In one SQLite transaction: `UPDATE approvals SET status=? WHERE id=? AND status='pending' AND expires_at > now`. `rowcount == 1` is the only path that may place an order. This makes a double tap, a replayed update and an expired prompt all harmless.
5. `answerCallbackQuery` (toast "승인됨" / "이미 처리됨" / "만료됨").
6. `editMessageText` with the verdict and no `reply_markup`, so the buttons disappear.
7. A scheduler job expires pending approvals and edits their messages to "만료됨".

## 6. Restricting commands to allowed chats

Anyone who finds the bot's username can message it; Telegram has no server-side allow-list for a bot. Filtering is ours.

- Config: `TELEGRAM_ALLOWED_CHAT_IDS` (comma-separated integers) and optionally `TELEGRAM_ALLOWED_USER_IDS`.
- Messages: compare `message.chat.id` with the allow-list. Callbacks: compare `callback_query.message.chat.id` and `callback_query.from.id`.
- If the operator chat is a group, checking the chat id alone lets every member command the bot. Also check `from.id`. Simplest safe setup: a private chat with the bot, where `chat.id == from.id`.
- Unknown chats: drop silently, log chat id and user id, still advance the offset. Do not reply — a reply confirms the bot is live and costs rate limit.
- Never accept the chat id from the message text or from `callback_data`.
- Finding your chat id: send `/start` to the bot, then read `message.chat.id` from a getUpdates response (the poller logs ignored chat ids, which serves the same purpose on first run).
- A bot cannot start a conversation: `sendMessage` to a user who never pressed Start fails with `403 Forbidden: bot can't initiate conversation with a user`. If the user blocks the bot: `403 Forbidden: bot was blocked by the user`. A wrong id: `400 Bad Request: chat not found`. (RECALL)

## 7. Error catalogue for the client

All RECALL for the wire text; the handling column is what our client does (RAN against the mock).

| HTTP / error_code | Typical description | Handling |
|---|---|---|
| 400 | `Bad Request: can't parse entities: ...` | Resend once as plain text with tags stripped. Log as a bug in our formatting. |
| 400 | `Bad Request: message is too long` | Should not occur after splitting. Raise. |
| 400 | `Bad Request: message text is empty` | Rejected locally before sending. |
| 400 | `Bad Request: message is not modified: ...` | Treat as success. |
| 400 | `Bad Request: query is too old and response timeout expired or query ID is invalid` | Log at info, continue. |
| 400 | `Bad Request: chat not found` | Configuration error. Raise. |
| 400 + `parameters.migrate_to_chat_id` | `Bad Request: group chat was upgraded to a supergroup chat` | Not automated; surface the new id (exposed as `TelegramApiError.migrate_to_chat_id`). |
| 401 | `Unauthorized` | Token revoked or wrong. Fatal; stop the poller. |
| 403 | `Forbidden: bot was blocked by the user` | Raise; the queue worker logs and continues. |
| 404 | `Not Found` | Malformed token or wrong method name. Fatal. |
| 409 | `Conflict: ...` (see 4.2) | Poller backs off 5 s, 10 s, ... up to 60 s and keeps trying. |
| 429 | `Too Many Requests: retry after N` | Sleep `retry_after + 0.5`, retry; raise if above the 120 s cap. |
| 5xx, or non-JSON body (e.g. a 502 HTML page) | | Exponential backoff 0.5, 1, 2, 4 s (jittered), up to 5 attempts. |
| httpx.TransportError (connect, read timeout, ...) | | Same backoff. Then `TelegramNetworkError`. |

## 8. Security: the token is in the URL (RAN)

Observed with httpx 0.29.0 in this sandbox:

1. httpx logs every request at INFO on logger `httpx` as `HTTP Request: POST https://api.telegram.org/bot<TOKEN>/sendMessage "HTTP/1.1 200 OK"`. With root logging at INFO the full token lands in container logs. Confirmed by a test that captures the record and finds the token in it.
2. `response.raise_for_status()` produces an `HTTPStatusError` whose message contains the full URL, token included. `repr(exc.request)` does too.

Mitigations in the prototype:
- `install_httpx_log_redaction()` adds a logging filter to `httpx` and `httpcore` that rewrites `/bot<TOKEN>` to `/bot<redacted>`. Tested: the same call logs the token before installing it and not after. Alternative: `logging.getLogger("httpx").setLevel(logging.WARNING)`.
- The client never calls `raise_for_status()` and never formats `exc.request`; transport error text passes through `redact()` before it is logged or raised.
- Never put these exception messages into the dashboard API or back into a Telegram message without redaction.
- Keep the token in env / secrets (pydantic-settings `SecretStr`), not in SQLite or the repo.

## 9. Prototype module

Files (not installed anywhere; nothing was added to the shared venv):

- `docs/research/l9_telegram/tg.py` — module
- `docs/research/l9_telegram/test_tg.py` — 41 tests
- `docs/research/l9_telegram/pytest.ini`

Run:
```
cd docs/research/l9_telegram
PYTHONDONTWRITEBYTECODE=1 /home/user/Jeju-AI-agent/.venv/bin/python -m pytest test_tg.py
```
Result of the last run: `41 passed in 0.15s`. First run had 1 failure out of 41; the cause was the test, not the module (my fake clock makes sleeps instant, so an assertion that a task was "still waiting" could not hold). I rewrote that test to assert on the recorded sleep durations instead. Formatted with `ruff format`; two cosmetic ruff findings remain (SIM103 in `_authorized`, an unused variable in one test).

### 9.1 Public surface

```python
class TelegramClient:
    def __init__(self, token, *, http: httpx.AsyncClient | None = None, base_url="https://api.telegram.org",
                 max_attempts=5, max_retry_after=120.0, retry_margin=0.5, backoff_base=0.5, backoff_cap=30.0,
                 sleep=asyncio.sleep, clock=time.monotonic, rng=random.random)
    async def call(self, method: str, params: dict | None = None, *, read_timeout: float | None = None) -> Any
    async def aclose(self)

class TelegramApiError(TelegramError):      # .method .error_code .description .parameters .retry_after .migrate_to_chat_id
class TelegramNetworkError(TelegramError):  # transport / 5xx after all attempts; message is token-free

def escape_html(value) -> str
def escape_attr(value) -> str
def strip_html(markup) -> str
def u16len(text) -> int
def split_html(markup, limit=4096, *, count="raw") -> list[str]     # count="parsed" packs tighter
def approval_keyboard(approval_id, *, approve="승인", reject="거부") -> dict
def redact(text) -> str
def install_httpx_log_redaction() -> None

class TelegramNotifier:
    def __init__(self, client, default_chat_id, *, min_interval=1.05, limit=4096, queue_size=500, sleep=..., clock=...)
    async def send(self, text, *, chat_id=None, parse_mode="HTML", reply_markup=None, silent=False, disable_preview=True) -> list[dict]
    async def ask_approval(self, approval_id, text, *, chat_id=None) -> dict       # Message carrying the buttons
    async def edit(self, chat_id, message_id, text, *, parse_mode="HTML", reply_markup=None)
    def notify_nowait(self, text, **kwargs) -> bool      # False when the queue is full (counted in .dropped)
    async def run_queue(self)                            # background task
    async def drain(self)

class CommandPoller:
    def __init__(self, client, notifier, *, allowed_chat_ids, allowed_user_ids=None, poll_timeout=25, limit=100,
                 allowed_updates=("message", "callback_query"), bot_username=None, max_command_age=120.0,
                 load_offset=None, save_offset=None, now=time.time, sleep=asyncio.sleep)
    def add_command(self, name, handler)       # async def handler(ctx: CommandContext)
    def add_callback(self, prefix, handler)    # async def handler(ctx: CallbackContext)
    async def skip_backlog(self)
    async def poll_once(self) -> int
    async def run(self, stop: asyncio.Event | None = None)

CommandContext:  .chat_id .user_id .command .args .message ; await ctx.reply(text)
CallbackContext: .query_id .chat_id .user_id .data .message ; await ctx.answer(text=None, show_alert=False) ; await ctx.edit(text)
```

### 9.2 Behaviours demonstrated by the tests (RAN, against the mock)

| Area | Behaviour |
|---|---|
| 429 | Sleeps exactly `retry_after + 0.5` then resends. Falls back to parsing `retry after N` from `description`. `retry_after` above the cap is raised without sleeping. While one sender waits out a 429, another sender to the same chat waits too; a different chat is not delayed. |
| Other retries | 502 with an HTML body and a JSON 500 are retried with backoff. Three transport errors exhaust `max_attempts=3` and raise `TelegramNetworkError` with the token redacted. 400 is raised immediately with no sleep. |
| Body | `None` parameters are dropped; body is JSON; path is `/bot<token>/<method>`. |
| Splitting | Short text untouched. Line-structured text is cut at line boundaries and the parts rejoin to the original. A 10,000-character single line is hard-cut 4096/4096/1808. Emoji counted as 2 UTF-16 units, never cut in half. `&amp;` is never cut. A long `<pre>` block and nested `<a><b>` are closed at each cut and re-opened in the next part, with no line lost or duplicated. An impossible limit raises `ValueError`. |
| Notifier | Parts of one message are spaced 1.05 s apart per chat. The keyboard is attached to the last part only. Whitespace-only text is rejected locally. A `can't parse entities` 400 triggers one plain-text resend. `message is not modified` is swallowed. The queue worker survives a 403 and delivers the next message; a full queue returns `False` and counts the drop. |
| Offset | First call has no `offset`. A stored offset is sent on resume. After updates 500 and 503 the next call sends `offset=504`. The offset is persisted before each handler runs, and a handler that raises does not block the following update. |
| Allow-list | A message and a button press from an unknown chat are counted, not dispatched, not replied to, not answered, and their offset is still consumed. With `allowed_user_ids`, a non-listed member of an allowed group is ignored. |
| Commands | `/buy@OurBot 005930 10`, case-insensitive names, `/buy@OtherBot` ignored, plain text ignored, unknown command gets a reply. A command older than `max_command_age` is refused with a reply. `skip_backlog()` sends `offset=-1`. |
| Callbacks | Approve round trip: `sendMessage` with keyboard, callback dispatched by prefix, `answerCallbackQuery` precedes `editMessageText`, edit omits `reply_markup`. Every callback is answered exactly once, including when the handler forgets, raises, or no handler matches. An expired-query 400 is tolerated. |
| Poller loop | 409 backs off 5 s and continues; 401 stops the loop by raising; a stop event ends the loop. |
| Long poll | The getUpdates request carries read timeout 35 s (25 + 10) and connect timeout 10 s. |
| Logs | The httpx INFO line contains the token before the filter is installed and `/bot<redacted>/getMe` after. |

### 9.3 Design decisions worth carrying into the real module

1. **At-most-once commands.** The offset is advanced and saved before dispatch. A crash mid-handler loses that command (the operator sees no reply and resends); it cannot execute twice. For a trading bot a duplicated `/sell` is the worse failure. Persist the offset in SQLite (`kv` table) through `load_offset` / `save_offset`.
2. **Stale commands.** Telegram keeps updates for up to 24 hours. After downtime the bot would otherwise execute yesterday's `/buy`. Two guards: `skip_backlog()` at startup, and `max_command_age` (120 s) on `message.date`. Callbacks have no timestamp, so approvals rely on the DB `expires_at`.
3. **Alerts never block trading.** `notify_nowait()` + `run_queue()`; a 429 or a Telegram outage delays alerts only. The queue is bounded (500) and drops are counted — expose `dropped` on the dashboard.
4. **Alerts are at-least-once.** A read timeout after Telegram accepted the message leads to a duplicate on retry. Acceptable for alerts.
5. **One poller per token.** Enforce a single instance; use a different bot for paper trading.
6. **Split markup, not bytes.** Use `split_html`; put tabular data in `<pre>`.
7. **Escape at the edge.** Every interpolated value goes through `escape_html`. The plain-text fallback exists so that a formatting bug degrades an alert instead of losing it.

### 9.4 Not covered by the prototype

- Nothing ran against the real Telegram server. All wire formats in the mock come from recall.
- No `deleteWebhook`, `getMe` or `setMyCommands` call at startup (worth adding: `getMe` validates the token and yields `username` for `bot_username`).
- No handling of `migrate_to_chat_id` beyond exposing it.
- The flood gate is keyed by `chat_id`; a 429 on a chat-less method (getUpdates) gates only other chat-less calls.
- No file or photo sending (`sendDocument` needs multipart).
- `split_html` trusts that the input is valid Telegram HTML. An unescaped `<` in the input is passed through and will be rejected by Telegram (then the plain-text fallback applies).
- `count="parsed"` mode is implemented and has one test; `count="raw"` is the default and has the bulk of the coverage.

## 10. Open questions

1. Is the 4096 limit counted in UTF-16 code units or Unicode code points? (Default splitter is safe under both.)
2. Exact current `sendMessage` parameter list, including the `EphemeralMessageParameters` parameter name and whether `reply_parameters` is unchanged — needs a read of https://core.telegram.org/bots/api#sendmessage.
3. Current wording of the rate limits in https://core.telegram.org/bots/faq (1/s per chat, 20/min per group, 30/s overall are recall).
4. Deadline for `answerCallbackQuery` before "query is too old".
5. Whether `getUpdates` with `offset=-1` still behaves as recalled (returns the last update and drops earlier ones). `max_command_age` covers us if not.
6. Whether there is any time limit on a bot editing its own old message (matters for approvals edited to "expired" hours later).
7. InlineKeyboardButton `style` field: exists? allowed values?
8. Whether the production VM can reach api.telegram.org (it is blocked in this sandbox), and whether the environment's egress allow-list needs that host.

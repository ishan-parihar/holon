# F-ANALYSIS — the artefacts under review

The code as it stands, quoted at the line a proposal would have to change. Read this before
judging any of §C's four asks: three of them are decisions about *this* file.

---

## F-1 · One identity, resolved per update, and no path to another

`adapters/telegram/holon_telegram.py`, `poll_once`:

```python
identity = f"telegram:{msg.get('from', {}).get('id') or cb.get('from', {}).get('id')}"
who = self.k.actor(identity)
if who is None:
    self._send(chat, "I can't reach the organization right now.\n"
                     "This is about the connection, not about you.\n"
                     "Try again in a moment.")
    continue
if who != vocab.CHAIR:
    self._send(chat, "This channel is not the Chair's.")
    continue
```

The kernel's answer is a **person**, and the adapter accepts exactly one of them. There is no
variable, parameter, or branch anywhere below this that carries *which employee or HOD the Chair
meant*. Every kernel call in the adapter is made as the Chair.

This is the single line ASK-2's chosen shape has to grow around. It is not a filter to relax —
it is the place a *conversation target* would be introduced, and the thing that must keep
refusing everyone who is not the Chair.

## F-2 · Pending state is keyed by `chat`, so topics collide

```python
self.pending: dict[int, dict] = self._load_pending()
...
self.pending[chat] = {"mode": "confirm", "data": data, "verb": action, "id": rid, ...}
```

Keyed by the **chat id**, persisted to `telegram-offset-pending`, and consumed by:

```python
if text.lower() == "/cancel" and chat in self.pending:
    self._second_tap(chat, text)
elif cb:
    self._callback(chat, cb)
elif text.startswith("/"):
    self._command(chat, text)
elif chat in self.pending:
    self._second_tap(chat, text)
```

In a supergroup with N topics, `chat` is **the same integer for all of them**. A confirmation
armed by an Approve tap in the `Rook` topic is still armed when the Chair types in the `Iris`
topic, and that sentence is consumed as the confirmation. This is the concrete blocker behind
ASK-2, and it is a **key change**, not a plumbing change: `dict[int, dict]` becomes
`dict[tuple[int, int], dict]`, with the migration of the on-disk file beside it.

The nav stack has the same shape (`self._nav_stack.setdefault(chat_key, [])`, 2 call sites).

## F-3 · The routing card the operator rejected

`poll_once`'s final branch:

```python
else:
    # A message with nothing pending used to get NO reply at all, and then got
    # "Send /help to see what I can do." -- instructions for escaping a dead end,
    # which is not an answer. Offer the four things the kernel can do with a sentence.
    body, keys = _render.screen("route")
    self._send(chat, body, keys, escape=False)
```

`_render.screen("route")` returns:

```
I don't know a command for that.

I can look something up, message someone, or ask a department for work.
[🔎 Find] [✉ Message]
[📋 Request] [✖ Discard]
```

The operator's ruling on this, verbatim: *"I want direct responses if I want to know about
something."* So this branch is **shipped, tested, and wrong** — it answers a question with a menu.
A reviewer should treat T-16 as superseded and price ASK-3 against this exact code, not against
the abstraction.

## F-4 · `_send` and `_edit` are the only places a keyboard or a thread can travel

```python
def _send(self, chat: int, text: str, keys: list[list[dict]] | None = None,
          escape: bool = True) -> bool:

def _edit(self, chat: int, message_id, text: str,
          keys: list[list[dict]], escape: bool = True) -> bool:
```

Both take `chat` and neither takes a thread. Telegram requires `message_thread_id` on
`sendMessage`, `editMessageText` and `createForumTopic` for a topic to be addressed at all.
So the thread id has to enter at exactly these two signatures and be threaded through:

| function | line | why it matters for topics |
|---|---|---|
| `_send` | 464 | every message, including every screen |
| `_edit` | 488 | every button press, including every confirm |
| `deliver` | 527 | the outbound digest — one thread, or a copy per agent? |
| `poll_once` | 612 | reads `message_thread_id` to know which thread spoke |
| `_callback` | 705 | must answer in the thread the button was pressed in |
| `_second_tap` | 837 | must consume the confirmation armed in *that* thread |

Six signatures, and the last two are where the collision in F-2 bites.

## F-5 · The doctor contradiction, in code

`holon/integrity/doctor.py`:

```python
try:
    r = subprocess.run(["systemctl", "--user", "is-active",
                        "holon-telegram-dashboard.service"],
                       capture_output=True, text=True, timeout=15)
    state = (r.stdout or "").strip()
except (OSError, subprocess.SubprocessError):
    state = ""
if state != "active":
    add("error", "telegram.buttons",
        f"messages still reach the Chair but NOTHING answers their taps: "
        f"holon-telegram-dashboard.service is '{state or 'not running'}'. ...")
```

The `except` branch sets `state = ""`, which then reads as `'not running'`. So **a sandbox with no
user bus, or any host where `systemctl --user` is unreachable, produces the same error as a
genuinely dead serve.** And the adapter's own heartbeat — which is the direct evidence — is read
by a *different* check (`telegram.poller`) and never consulted here.

Measured this session: heartbeat 15 s old, 0 errors, live pid, and `telegram.buttons` = error.

## F-6 · What a message carries, and what the adapter reads from it

```python
chat = (msg.get("chat") or cb.get("from", {}).get("chat") or {}).get("id") \
    or cb.get("message", {}).get("chat", {}).get("id")
```

Correct today. Under topics the same update also carries `message_thread_id`, and a callback
carries it on `cb["message"]`. **Zero occurrences of `message_thread_id` in the adapter** means
the thread is not merely unrouted — it is unread, so the adapter cannot even tell which topic a
tap came from.

## F-7 · The kernel side is ready; the surface is not

The verbs the operator selected for ASK-2's intervention row exist, are Chair-gated, and are
reachable from a terminal:

```
task   answer cancel replan retry supersede
hr     activate authority fire hire key pause reassign set-driver
schedule add command cron disable enable
lifecycle adopt promote release retire testing
plan   approve grade reject
incident waive
```

Every one of them is `actor == "chair"`, so a phone that can prove the channel is the Chair's can
call any of them. **Nothing in the kernel blocks the build.** The entire gap is that
`poll_once` routes 8 slash commands and 4 callback namespaces, and none of these 26 is among them.

## F-8 · The hermes source (ASK-1)

> **PENDING** — see §E-1. The subagent's audit has not returned. A reviewer must treat ASK-1 as
> undecidable until it does, and must say so rather than assuming either reading of
> *"port the code directly"*.

---

## The synthesis this analysis supports — WITHDRAWN AND REWRITTEN

> **The first draft of this section said three of the four asks are not blocked by the kernel, and
> that "ASK-4's trajectory is blocked by zero lines — the 16 metric groups exist and 0 screens read
> them".** The reviewer of this pack refused both claims, correctly: §E-4a proves there are **zero
> time buckets in the kernel**, `cycle_time_h_by_stage` is one `AVG()`, and `holon metrics` has no
> `--since`/`--until`. A renderer cannot render a series that is never computed. That draft was
> written before the correction and was not reconciled with it — the pack's own failure mode
> (rule 11: a universal claim above a table it contradicts).

What the code actually says:

- **ASK-1** is blocked by an artefact nobody has read: the hermes dependency audit is **PENDING**
  (§E-1, §F-8). It is the only ask whose answer the pack cannot price.
- **ASK-2** is blocked by **six signatures and two dict keys** (F-2, F-4, F-6) — and the reviewer
  adds a further block that the pack did not state: the chosen supergroup shape puts a
  Chair-privileged bot inside a shared group, which is a **security** block, not a plumbing one.
- **ASK-3** is blocked by **the absence of a retrieval layer**, and by §E-13's finding that 6
  reads-in-substance are refused under `--mode ro`. Law 2 governs where the answerer may live.
- **ASK-4** is blocked by the **kernel**, not the renderer: no history is kept in a bucketed form,
  and the pack does not yet know which of the other 15 metric groups retain timestamps at all.

So the honest ranking is the reviewer's: **R5 (the authority gap) first, then R1 (the audit), then
R2, R4, R3.** The pack's own first draft ranked R4 last on the grounds that it was cheap; it is
cheap only because it is impossible.
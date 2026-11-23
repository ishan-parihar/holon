# B-STATE — the surface's own account of itself

What the surface says it does, in its own words. This is not the plan; it is the artefact's
self-description, read so a reviewer can compare it against what it actually does.

## 1. The adapter's own docstring, verbatim

`adapters/telegram/holon_telegram.py` opens by declaring what it is:

> "the Chair's Telegram surface: one bot, one long-poll, one keyboard per message. It renders what
> the kernel says and routes what the Chair presses. It owns no policy: every command it runs is
> one the kernel already exposes, and every write takes two taps."

## 2. What `/help` promises

| You press | The kernel runs | What you get |
|---|---|---|
| `/status` | `holon status` | how the organisation is: work, stages, what awaits you |
| `/board` | `holon task list --stages --status ready` | the ready stages, grouped, with a button each |
| `/approvals` | `holon plan queue` | every plan awaiting your yes/no, with **Approve** and **Reject** buttons |
| `/digest` | `holon --json notify`-shaped rows | what needs you now, with a button per row |
| `/msg <id> <text>` | `holon msg reply <id> <text>` | an answer to a body that asked |
| `/board`, then a row's **Show** | `holon task show <id>` | that one row in full |
| an **Approve** button | `holon plan approve <id>` | the plan is approved; the message edits to say so |
| a **Reply** button on a question | a two-step prompt, then `holon msg reply` | your answer reaches the body that asked |

The help then says, verbatim:

> "### Modals: there is no such thing in Telegram, and here is the honest equivalent
>
> There are no modal dialogs in the Bot API. There is `answerCallbackQuery` with `text` (a
> 200-character toast), and there is `editMessageText` (the message rewrites itself in place).
> Those two are equivalent to a modal for everything this surface does: a press toasts
> "approve this? tap again to confirm" and the second press does it, which is the second gate a
> destructive action needs (finding R4 in the 2026-10-24 red-team audit) and it is the reason EVERY
> mutating action takes two taps."

## 3. What the renderer owns

**13 screens**, measured from `render.py` (`measure_pack.py` §5):

```
approvals board health home inbox incidents item messages people route thread window
```

plus `_screen_home_name`, a helper. Each screen takes `rows` (or `payload` for `window`/`thread`)
plus a page, and returns `(text, keyboard)`. The renderer owns shape — budgets, pagination, the
array-of-rows keyboard, plain language, absence states — and the adapter owns only which rows to
fetch.

## 4. The vocabulary the renderer may not restate

`render.py` holds its own contracts as data:

| constant | value |
|---|---|
| `_DIGEST_KINDS` | `decision question incident notice` |
| `_ROW_FIELDS` | the 11 field names a row may carry |
| `MAX_ROWS` | 12 rows to a page |
| `SUBJECT_CHARS` | 96 characters to a list row's subject |
| `MAX_MESSAGE_CHARS` | 3,500 (Telegram's cap is 4,096) |
| `MAX_CALLBACK_BYTES` | 64 **bytes**, with clip+hash for longer values |
| `MAX_BUTTONS` | 90 per keyboard, nav counted in |

## 5. What the surface says about the operator's relationship to it

The adapter resolves the channel's identity once per update:

```python
identity = f"telegram:{msg.get('from', {}).get('id') or cb.get('from', {}).get('id')}"
who = self.k.actor(identity)
if who is None:  # the kernel did NOT answer -- a different fact from "you are not the Chair"
    self._send(chat, "I can't reach the organization right now.\\n...")
    continue
if who != vocab.CHAIR:
    self._send(chat, "This channel is not the Chair's.")
    continue
```

So: **exactly one identity is ever served** — the Chair, and nobody else. There is no path in the
adapter that resolves an employee, a department head, or a different conversation target.

## 6. The two facts this self-description does not cover

The docstring says "every command it runs is one the kernel already exposes" — true, and it does
not say the converse, which is false: **the kernel exposes 198 commands and this surface runs 8.**
And it says "every write takes two taps" — true of the writes it performs, and it performs two
(`plan approve`, `plan reject`) plus `msg reply` and `msg ack`.
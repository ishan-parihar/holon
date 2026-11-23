# B-STATE — what the surface says about itself

Verbatim from the adapter's own module docstring (`adapters/telegram/holon_telegram.py`, lines
1-56) and the renderer's own constants. The reviewer should read this as **the subject's
self-description**, then test it against EVIDENCE.

## The adapter's own account of its two directions

> **out.** the kernel's heartbeat shells `[notify] command` with `{message}` and `{digest_json}`
> substituted. This is that command: it renders the digest as a Telegram message with one inline
> button per row, so a Chair reads "what needs me" and presses it instead of answering a wall of
> hashes.
>
> **in.** a `getUpdates` long-poll loop answers slash commands and `callback_query` button
> presses. There is **no new auth in here**: an inbound update is offered to the kernel's own
> `holon chair-check <telegram:id>`, and the actor gate is enforced where the command RUNS
> (`security.principal()` on the process, which is this process — outside every sandbox, holding
> the Chair key).

## The surface it advertises (`/help`, verbatim table)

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

## Its own account of why there are no modals

> There are no modal dialogs in the Bot API. There is `answerCallbackQuery` with `text` (a
> 200-character toast), and there is `editMessageText` (the message rewrites itself in place).
> Those two are equivalent to a modal for everything this surface does: a press toasts "approve
> this? tap again to confirm" and the second press does it, which is the second gate a
> destructive action needs (finding R4 in the 2026-10-24 red-team audit) and it is the reason
> EVERY mutating action takes two taps.

## The whole interactive vocabulary, counted from the code

| class | members |
|---|---|
| slash commands | `/approvals` `/board` `/cancel` `/digest` `/help` `/msg` `/start` `/status` (8) |
| nav destinations | `nav:home` `nav:inbox` `nav:approvals` `nav:incidents` `nav:people` `nav:health` `nav:back` `nav:details` `nav:refresh` (9) |
| row actions | `act:approve` `act:reject` `act:show` `act:answer` (4) |
| group actions | `open:incidents` (1) |
| screens the renderer owns | `home` `inbox` `incidents` `approvals` `item` `people` `health` (7) |
| **distinct verbs, total** | **22** — 8 slash + 9 nav + 4 row actions + 1 group action |

## The renderer's own limits (`adapters/telegram/render.py`)

| constant | value | its stated reason |
|---|---|---|
| `MAX_ROWS` | 12 | rows per screen before pagination |
| `SUBJECT_CHARS` | 96 | "a subject line a thumb can read" |
| `MAX_MESSAGE_CHARS` | 3500 | "Telegram's hard cap is 4096; leave room for markdown" |
| `ITEM_CHARS` | 2600 | "a detail view must fit inside one message" |
| `_LINE_CHARS` | 280 | "a list row is never longer than this" |
| `MAX_BUTTONS` | 90 | "hard cap 100" |
| `MAX_CALLBACK_BYTES` | 64 | Telegram's own callback cap, in bytes |

## The bot tokens, as the code resolves them

Resolution order in `_config` (adapter), verbatim from the code:

1. `TELEGRAM_BOT_TOKEN` in the environment — **wins**
2. this adapter's `telegram.json` (the checkout) — a placeholder
3. `~/.config/holon/telegram.json` — the operator's shared config, **scoped** to instances under
   the operator's home
4. `$HOLON_HOME/telegram.json` — the instance's own config

The reviewer is not given any token value. Two bot identities exist and are named in EVIDENCE.
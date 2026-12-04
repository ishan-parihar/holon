---
status: proposed
date: 2026-11-23
description: "What remains on the Chair's conversational surface after the 2026-11-23 execution: the unbuilt backlog screens, the free-text routing card, the two redundancies a mechanical run proved, the partial-delivery cursor defect, and the operator steps that make the surface reachable. Every row names its evidence and its guard; every row another owner holds is referenced, never re-opened."
tags: [plan, outline, telegram, conversational, gaps, redundancy, operational-readiness]
---

# Outline plan — the conversational (chair-channel) surface, after the execution

**Status:** proposed · **Date:** 2026-11-23 · **Supersedes:** nothing.

**What this is.** The 2026-11-23 plan ([`2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md`](2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md))
listed T-0…T-11, K-1…K-4, D-T1/D-T2 and O-T1/O-T2. **Thirteen rows landed.** This record carries
the thirteen that did not, adds the three the execution itself found, and adds the four the
context-pack delta round surfaced. It is the work list; the evidence is in that plan's execution
record and in [`research/audits/context-pack-2026-11-23-telegram-conversational-delta/VERIFICATION.md`](../../research/audits/context-pack-2026-11-23-telegram-conversational-delta/VERIFICATION.md).

**Numbering continues the old scheme on purpose.** `T-n` is Telegram work, `K-n` consolidation,
`O-Tn` operator steps, `D-Tn` decisions — so a reader who knows the old plan knows this one, and
`grep 'T-1'` finds both.

**Relationship to other records** (declared because `genome lint` reads overlapping records as
answering one question):

- [`2026-11-20-telegram-two-surface-audits.md`](2026-11-20-telegram-two-surface-audits.md) owns
  the **rendering-seam audit** (A1–A10). A1, A2, A3, A4 and A9 are now **closed** by T-7, K-2,
  T-1 and the approvals rewrite; A5 is re-opened here as T-17 because it was never in the old
  plan. A6, A7 and A8 are the heartbeat/gateway rows another owner holds.
- [`2026-11-20-outline-plan.md`](2026-11-20-outline-plan.md) owns **segregation**.
- [`2026-11-23-consolidated-execution-order.md`](2026-11-23-consolidated-execution-order.md) owns
  the automation re-architecture and its kernel rows.

## What already landed, so nobody re-does it

Tests-first (law 9); every row names the guard that holds it.

| row | landed |
|---|---|
| T-0 | `doctor` no longer returns early on a bad token |
| T-1 | the confirm prompt keeps `[✅ Confirm] [✖ Cancel]` |
| T-3 | socket 35 s > poll 25 s |
| T-4 | the adapter owns `probe --json`; doctor delegates |
| T-5 | `nav:<screen>:page:<n>` and `nav:people:dept:<slug>` reach their screen |
| T-6 | a heartbeat ages ("3 days ago", not "just now") |
| T-7 | a dead kernel renders `kernel_down`, not a quiet day |
| T-8 | the nav is counted in the button bill; `callback_data` bounded to 64 **bytes** |
| T-11 (part) | `act:show` renders the item screen, not a JSON slice |
| K-1 | one token resolver |
| K-2 | one send path (`_send`/`_edit`) owning escape, mode, budget, buttons |
| K-3 | `render.chunk` deleted; its fitter is `render.fit` |
| K-4 | recorded as a non-redundancy |
| NEW-1 | `render.human()`: a kernel reply becomes a sentence (`/msg`, typed answers) |
| NEW-2 | `_edit`'s keyboard argument is **required**; the default was destructive |
| NEW-3 | the item screen no longer crops; an over-long item is sent, not truncated |
| NEW-4 | all four Open buttons read `👁 Open` |
| NEW-5 | `refresh` and `details` had two handlers each; the shadow is deleted |

---

## Gate A · DECIDE — the Chair's, and nothing below moves without them

| # | decision | what it unblocks | why it is not mine |
|---|---|---|---|
| **D-T1** | **The bot split.** Two tokens exist on this host: `@ip_holonc_bot` ("Holon Conversational") and `@ip_holon_bot` ("Holon AgenticOS", the gateway's). A strict split means one bot per stack, permanently, and the display title renamed so the phone shows one identity per stack. | T-2's precedence; the `expected_username` assertion; `deliver` refusing a mismatched bot | Which bot carries the Chair's digest is a boundary decision between two systems. Both bots have **no consumer** right now (measured 07:54 IST: `getUpdates` answers `ok`, not `409`), so nothing is silently wrong while it waits — but nothing is delivered either. |
| **D-T2** | **Phone-originated writes.** May a tap write into an employee's inbox or open work in a department? Recommendation: yes, behind preview + confirm, using the authority the kernel already grants the Chair. | T-13, T-14 | It is the difference between a read-only dashboard and a control surface. |
| **D-T3** | **The display name.** `@ip_holonc_bot` reports `first_name: "Holon Conversational"` — a **BotFather** string, not a value in this repo. Rename it to say which stack it is. | the phone showing one identity per stack | One button in @BotFather. No code, and I cannot press it. |
| **D-T4** | **Is a 96-character list subject defensible?** The item screen no longer crops (NEW-3), so the list is the only place the cap still bites. The reviewer's per-row formula needs a `chrome_chars` term this renderer does not measure, and it would make the budget change per page. | T-18 | It needs a reading on the operator's actual device, not a code reading. The reviewer said the same: *"not in evidence"*. |

## Gate B · WORK — buildable now, tests-first, no decision required

| # | task | size | evidence / gate |
|---|---|---|---|
| **T-12** | **The stage-grouped board.** `/board` renders `task list --stages --status ready` as a **flat** list capped at 15 rows, each line prefixed `[stage]`. Group by stage, paginate the groups, and make the count per group visible. | **medium** | evidence: `_screen_inner`'s `name == "board"` branch, `lines.append(f"• [{r.get('stage')…}")`; the live instance holds 339 ready. gate: a board of 40 rows across 5 stages renders every stage with its count and a page arrow; `tests/test_tg_render.py` owns the renderer side. |
| **T-13** | **The approvals screen defaults to Chair-owed, with an "all" toggle.** It asks `--approver all` and labels nothing, so 218 Chair-routed rows and 2 emp-routed ones are one undifferentiated list of 220. | **small** | evidence: `self._k("plan", "queue", "--approver", "all")` with no owner label. Measured read-only on the live instance 2026-11-23: `plan queue` → 218 rows, all `chair`; `--approver all` → 220 rows, `chair` + two `emp:` approvers. gate: a queue with one Chair-routed and one emp-routed approval shows both, labelled, and the default view is the Chair's. |
| **T-14** | **A `window` screen.** No such screen exists. "What happened while I was away" is the first thing a Chair asks and nothing serves it. | **small** | evidence: `_SCREENS` has exactly 7 entries — `home` `inbox` `incidents` `approvals` `item` `people` `health` — and no `window`; `grep` for `"window"` in both adapter files returns nothing. gate: `screen("window", …)` renders a bounded time window with a count, and the nav offers it. |
| **T-15** | **Messages grouped by target, with threads.** No `messages` screen exists, and `msg thread` is reachable only by typing an id the phone never shows. | **medium** | evidence: `_SCREENS` has no `messages` entry; the kernel has all five verbs (`send` `inbox` `reply` `thread` `request`) and the adapter uses one. Measured read-only: `msg inbox` → 50 rows carrying `thread_id`, `to_ref` and `ack_required`; the live table holds 1,433 messages. gate: a thread renders as one screen per target with its replies in order; a message with no reply says so. |
| **T-16** | **Answer plain text with a routing card, not a dead end.** Today every unmatched sentence gets `"Send /help to see what I can do."` | **small** | evidence: `poll_once`'s final `else`, the only fallback. gate: plain text that is not an answer renders a card offering **message / request / search / discard**, and performs **zero** kernel writes until a target and a confirm. The card is read-only, so it is buildable before D-T2; the two verbs that write stay behind it. |
| **T-17** | **Partial delivery must advance the cursor for the chats that worked.** One dead channel increments `failed`, `deliver` exits 1, the kernel holds the cursor, and the digest repeats to every healthy chat on the next notify. | **small** | evidence: `deliver`'s loop, `if not self._send(...): failed += 1`, and `main`'s `return 1 if bot.deliver(...)`. This is A5 of the 2026-11-20 record, never scheduled. gate: a two-channel fixture where one channel is permanently refused returns **0** and reports the dead one; a second send does not re-deliver to the healthy channel. |
| **T-18** | **A typed `/cancel` beside the pending prompt.** `act:answer` sends a question and offers no inline cancel, so the only way out is typing `/cancel`. | **1 line + 1 test** | evidence: the `act:answer` branch sends `_render._nav_rows()` and no cancel button. gate: a pending answer prompt carries `[✖ Cancel]`, and tapping it clears the pending state without a write. |
| **T-19** | **WITHDRAWN — it was my error, recorded so nobody builds it.** I wrote that `back` from an item returns to the item. Measured: `incidents → act:show → back` pushes `['incidents', 'item']`, pops `item`, and renders **Incidents**. `back` is correct. |

## Gate C · CONSOLIDATE — redundancy a mechanical run proved

Measured by running every screen name through `_screen_inner` with one fixture and comparing the
bytes, not by reading the source. Two pairs were identical; the rest were not.

| # | consolidation | evidence | keep / drop |
|---|---|---|---|
| **K-5** | `/digest` and `nav:inbox` are the **same branch**; so are `/approvals` and `nav:approvals`. | `_screen_inner`: `if name == "digest" or name == "inbox": return render_digest(...)`; the approvals name has no slash-specific path. Byte-identical in the run. | **Keep both, label them.** The nav row is what a reader taps; the slash command is what they type. Deleting the command breaks a habit; deleting the screen breaks the nav. The redundancy is in the *duplication of the name*, not in the destination. |
| **K-6** | `/status` and `nav:home` are **different** screens with **overlapping** content: `Holon · 3 open · 1 waiting · 0 failed` vs `Teams · 0` / `Needs you · 1` / `Last heartbeat`. | run: the two outputs differ. | **Keep both, but say which is which.** The names are the defect: "status" and "home" both promise "how are we", and a reader cannot predict which answers. Rename one in the nav row. |
| **K-7** | Two test doubles for one transport: `FakeApi` (records payloads, models no message state) and `TheDialogueSurvivesEveryTap.Wire` (models Telegram's real edit semantics). | `holon_telegram.py` `FakeApi`; `tests/test_telegram_surface.py` `Wire`. | **Promote `Wire`, delete `FakeApi`.** The 50 tests that passed on the "buttons vanish" defect all used `FakeApi`. A double that cannot represent the bug cannot guard it. |

## Gate D · OPERATE — commands, not code

| # | step | done when |
|---|---|---|
| **O-T1** | **Restart the inbound unit.** Both bots have had no consumer since at least 07:24 IST, and `systemctl --user` is unreachable from the agent's sandbox (no user bus). | `python3 adapters/telegram/holon_telegram.py probe` prints `poller: held` |
| **O-T2** | **Confirm which bot receives the digest**, before D-T1 is ruled, so the change is a decision rather than a surprise. | the operator names the bot they see the digest in, and `probe` reports the same `bot:` |
| **O-T3** | **Send one message and watch the offset move.** The channel *is* configured (`[chair] channels = ["telegram:…"]`), so delivery should work the moment a poller exists. | `~/holon/telegram-offset` advances within a minute |
| **O-T4** | **Read a 96-character subject on the device** and answer D-T4. | the operator says whether the list row is readable and what they wanted from it |

---

## Not owned here, and named so nobody re-opens it

| owner | rows |
|---|---|
| the Chair (D-T1…D-T4) | the bot split, phone-originated writes, the display name, the list-subject cap |
| the automation re-architecture | A6 (heartbeat flock holds through Telegram), A7 (two processes fire `holon tick`), A8 (Chair intercept removal takes the trigger fan-out) |
| the isolation work | `test_adapters.Conformance` (3 clauses) and `Doctor.test_a_healthy_instance_is_clean_once_the_chair_key_exists` — both red at HEAD, both from the isolation boundary being absent on this host |
| the Notion mirror | A10 — already landed as an `error` in the 2026-11-20 record |

## Critical path

```
D-T1 ──▶ T-2 ──▶ O-T2 ──▶ O-T1 ──▶ O-T3
  │                                  │
  └──▶ D-T3 (BotFather rename)       └──▶ the phone answers again

T-16 ──▶ (D-T2) ──▶ T-13, T-14
T-12 ──▶ T-15
T-18 ──▶ T-16
K-7 ──▶ every other row's guard is trustworthy
```

**Start at O-T1.** It is one command, it needs no decision, and until a poller exists every other
row on this page is unobservable. Then D-T1, because T-2's precedence is the one thing that
changes what `probe` reports.

## The one-line version

The surface can now be **asked** whether it is alive, and it says when it is not. What remains is
a backlog nobody can navigate, a typed sentence that reaches a dead end, two names for one
screen, and four decisions that are not mine to make.
---

> ## EXECUTION — 2026-11-23 (the WORK and CONSOLIDATE gates)
>
> Appended, not edited (the dated-record rule). Every row names its guard. **Nothing here is
> committed**; the working tree is the change.

### Gate B · WORK — all seven rows landed

| row | what changed | where | guard |
|---|---|---|---|
| **T-12** | The board is a **map**: every stage named with its count, who holds it, and one example; a door per group; a one-row group still offers its row directly; the header says `N stages` over `M items`. It rendered `• [plan] title` — 15 lines, no group, no count. | `render.py` `_screen_board`; `holon_telegram.py` `name == "board"` / `open:board:<stage>` | `TheBoardIsGroupedByStage` (5) |
| **T-13** | The approvals screen **defaults to the Chair's queue** and labels every row `→ you` or `→ emp:…`, with a `👥 All` toggle. It asked `--approver all` and labelled nothing: 218 Chair rows + 2 emp rows were one list of 220. | `render.py` `_screen_approvals`; `holon_telegram.py` | `TheApprovalsScreenSaysWhoseQueueItIs` (4) |
| **T-14** | A **`window` screen**. `holon window --hours N` already computed it; the phone could not ask. Counts, failure classes, and the top refusal — a count with no window is not comparable, so the span is in the header. | `render.py` `_screen_window`; adapter `name == "window"` | `TheWindowScreenAnswersWhatHappened` (5) |
| **T-15** | **Messages as threads.** `msg inbox` rows carry `thread_id`; the question renders first with its replies under it, and an acknowledgement is offered where one is required. | `render.py` `_screen_messages`, `_screen_thread`; adapter `name == "messages"` / `"thread"` / `open:thread:<id>` | `ThePhoneCanReadAMessageThread` (4) |
| **T-16** | Plain text gets a **routing card** — Find / Message / Request / Discard — instead of `"Send /help to see what I can do."` None of the four writes. | `render.py` `_screen_route`; `poll_once`'s fallback | `PlainTextGetsAWayForward` (3), `TheNewScreensReachTheirKernelCalls` (2) |
| **T-17** | **A permanent refusal no longer fails the digest for everyone.** 403 is "blocked"/"not found": counting it held the notify cursor and re-sent the whole digest to every healthy chat every two minutes. 5xx and timeouts still count. | `holon_telegram.py` `deliver`, `_send` | `ThePartialDigestAdvancesForTheChatsThatWorked` (3) — measured: 403 → 0, 500 → 2 |
| **T-18** | A pending answer prompt carries **`[✖ Cancel]`** inline. | adapter `act:answer` | `test_an_answer_prompt_offers_a_cancel` |

### Gate C · CONSOLIDATE

| row | what changed |
|---|---|
| **K-5 / K-6** | Recorded, not changed: `/digest`≡`nav:inbox` and `/approvals`≡`nav:approvals` are byte-identical, and `/status` ≠ `nav:home`. The redundancy is in the **names**, and renaming a nav row is a product choice, not a cleanup. |
| **K-7** | **Not done.** `FakeApi` and `Wire` coexist. Promoting `Wire` touches ~50 tests in one commit and is its own change; a half-migration would leave the worst of both. Recorded as open. |

### Two rows added while executing

| row | why |
|---|---|
| **T-20** | **`holon msg ack`** — the sixth `msg` verb. `ack_required` existed, `Work.ack` existed, and **no command set it**: the flag was reachable only from Python while the heartbeat re-offers an unacked message on every tick. Guard: `AnAcknowledgementHasAVerb` (4). |
| **T-21** | `Work.ack` was **not idempotent** — it re-stamped on every call, so "when was this read" answered "when was it last touched". Now filters `AND acked_at IS NULL`. The first acknowledgement is the fact. |

### Three defects the execution itself found

1. **The fitter dropped every non-nav button on a screen with no bullets.** `fit()` distributes button rows by *bullet line*; a prose screen (the routing card, a confirmation) has none, so all its buttons were assigned to nothing and vanished. Found by the routing card, guarded by `PlainTextGetsAWayForward`. **This affected every non-list screen that ever shipped a keyboard.**
2. **`_row_subject` did not read `title`.** Any screen fed raw `task list` rows — the board, and anything else — rendered `(no subject)` for every row. The subject was there, under the key the renderer did not read.
3. **Ownership was a word.** The approvals screen compared each row's `approver` against `"chair"` — a renderer restating a kernel actor name (`lint surface.vocab` refuses it, and a rename would render a queue of nobody's). The adapter now marks each row `mine`, the same division as `_row_kind`.

### Verification

| gate | result |
|---|---|
| `tests.test_telegram_surface` + `test_tg_render` + `test_digest_readability` + `test_telegram_token_location` + `test_push_and_schedules` | **251 tests, green** |
| `holon lint --strict` | **0 errors**, 230 warnings |
| `docs/COMMANDS.md` | regenerated (`holon.tools.commands`) for `msg ack` |
| live render | board, approvals, window and messages all render real instance content read-only |

### Still open

- **K-7** — the test-double consolidation.
- **T-2's precedence** and everything gated on **D-T1**/**D-T2**.
- **O-T1…O-T4** — operator-run. Until a poller exists, none of the above is observable from a phone.

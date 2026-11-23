# CONTEXT PACK — context-pack-2026-11-23-telegram-conversational-delta

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/A-DELTA.md (lines 1,61)

# A-DELTA — what changed since the 2026-11-23 telegram-surface round

The prior round (`research/audits/context-pack-2026-11-23-telegram-surface/`) was **sent and
answered**, and its findings were verified into `VERIFICATION.md` + `CORRECTION.md`. This section
is what landed *after* it, so the reviewer audits new code rather than re-litigating settled
rulings.

Three of the prior round's rulings were **retracted by the operator's agent** in that round's
`CORRECTION.md`. They are the reason this delta exists in the shape it does:

- **C1** — "A2 four send paths ship raw kernel JSON → fixed" was wrong. A2 named **five** paths;
  the reviewer's claim was right and the pack's fix-claim was over-generalised from three.
- **C2** — A1 ("a dead kernel renders as 'Nothing needs you.'") was **omitted** from the D5
  table, which read as a clean bill. It was still open.
- **C3** — B-STATE's intent-vs-wire wording was corrected.

## What landed (all uncommitted in the working tree at the time of packing)

| row | change | file | guard |
|---|---|---|---|
| **T-0** | `doctor` no longer returns early on a bad token. Every token branch used to `return`, so a missing/rejected token skipped the unit, poller and renderer checks entirely | `holon/integrity/doctor.py` | `Doctor.test_a_rejected_token_does_not_silence_the_button_checks`, `test_a_missing_token_is_an_error_and_says_where_it_looked` |
| **T-1** | The confirm prompt keeps its `[✅ Confirm] [✖ Cancel]` buttons | `holon_telegram.py` | `TheTelegramSurface.test_the_confirm_prompt_keeps_the_button_the_reader_must_press` |
| **T-3** | `LONGPOLL_TIMEOUT_S = 25`, `SOCKET_MARGIN_S = 10`; the socket is 35 s and a payload asking more is clamped | `holon_telegram.py` | `TestWhatTheWireActuallyCarries` |
| **T-4** | The adapter owns `probe --json`: token + source file, `getMe` identity, poller state, heartbeat age. `doctor` **delegates** to it | `holon_telegram.py`, `doctor.py` | `TheAdapterAnswersForItself` (6) |
| **T-5** | `nav:<screen>:page:<n>` and `nav:people:dept:<slug>` reach the screen they name | `holon_telegram.py` | `TestEveryButtonReachesItsHandler` (paging, department) |
| **T-6** | `_iso_or_text` no longer passes the stamp's own epoch as `now`; a three-day-old heartbeat renders "3 days ago" | `render.py` | `tests/test_tg_render.py` |
| **T-7** | `_KernelDown` + `Bot._k`: a kernel that did not answer renders `absence("kernel_down")` | `holon_telegram.py` | `TestEveryButtonReachesItsHandler` |
| **T-8** | The nav is counted against the button budget **before** the split; `callback_data` bounded to 64 **bytes** and hashed | `render.py`, `holon_telegram.py` | `ChunkBudgetsAreHeld.test_the_nav_rows_are_counted_against_the_button_bill`, `CallbackDataFitsWhatTelegramAccepts` (4) |
| **T-11 (partial)** | `act:show` renders the renderer's item screen instead of a `[:3900]` JSON slice | `holon_telegram.py` | `test_opening_an_item_shows_the_item_and_not_the_kernels_json` |
| **K-1** | One token resolver; `doctor` asks the adapter | `doctor.py` | `Doctor.test_the_dashboard_surface_is_checked_as_a_hard_blocker` |
| **K-2** | One send path (`_send`/`_edit`) owning escape, `parse_mode`, budget, buttons | `holon_telegram.py` | `TheDialogueSurvivesEveryTap` (6) |
| **K-3** | `render.chunk` (64 lines, no caller) deleted; its fitter moved into `render.fit` | `render.py` | `tests/test_tg_render.py::ChunkBudgetsAreHeld` |
| **NEW-1** | `render.human()`: a kernel reply becomes a sentence. `/msg` and a typed answer both shipped `{"ok": true, ...}` | `render.py`, `holon_telegram.py` | `TheDialogueSurvivesEveryTap.test_a_reply_command_is_not_the_kernels_json_either`, `test_an_answer_to_a_question_is_not_the_kernels_json_either` |

## Three defects the execution itself introduced (recorded, each guarded)

1. **Delegating the token re-introduced a fixed defect.** `doctor` had scoped the shared
   `~/.config/holon/telegram.json` fallback to the instance under check; K-1 moved resolution into
   the adapter, which read it unconditionally — so every test instance borrowed the operator's live
   bot token. Caught by `Doctor.test_a_healthy_instance_is_clean_once_the_chair_key_exists`; fixed
   by scoping the fallback to instances **under the operator's home**.
2. **A refused write rendered as the unchanged item**, which reads as "done".
   `TestEveryButtonReachesItsHandler.test_a_write_the_kernel_refused_says_it_was_refused`.
3. **The probe inherited the serve's 35 s socket** — 70 s inside the heartbeat's doctor budget.
   It now builds its own client at `PROBE_SOCKET_S = 8`.

## What did **not** land, and is the reason this round is open

- **The bot split (prior D-T1)** is undecided. The code shape landed (`_token_from`, `probe`) but
  the precedence did not change: demoting `TELEGRAM_BOT_TOKEN` would change which bot delivers.
- **There is still no conversational agent.** No model call exists in the adapter
  (`grep -niE 'classifier|llm|complete\(|anthropic|openai|gemini'` returns one prose hit, zero
  calls). Free text that is not an answer to a pending question gets one sentence:
  `"Send /help to see what I can do."`
- **T-11's backlog screens** (stage-grouped board, approvals toggle, `window`, `thread`) are unbuilt.

## Owners

Adapter and renderer: the operator's agent, this session. `doctor.py`: same. Nothing here is
committed; a concurrent session owns commits in this tree (the O-2 hazard), and the working tree
is what the next tick imports.

# SECTION B-STATE

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/B-STATE.md (lines 1,75)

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

# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/C-ASK.md (lines 1,75)

# C-ASK — the decisions that are open, and who owns them

Three questions. The first is the one the operator actually asked. The other two are what the
code cannot answer without a ruling.

## ASK-1 — what is the second surface area, and where is it? (owner: the operator)

The operator's words, verbatim:

> There are supposed to be two surface areas, but I can only see the dashboard one within the
> conversational bot token, and no conversational agent capabilities.

What the code shows (EVIDENCE §1):

- One process serves one token. It is a **dashboard**: 8 slash commands, 9 nav destinations,
  4 row actions, 1 group action, 7 screens.
- **No model is called anywhere in the adapter.** `grep -niE
  'classifier|llm|complete\(|anthropic|openai|gemini'` over `holon_telegram.py` returns one hit,
  and it is prose in the docstring. There is no path from a typed sentence to a generated reply.
- Free text that is not an answer to a pending question receives exactly one sentence:
  `"Send /help to see what I can do."`

So "two surface areas" is not a wiring bug in this repository. It is either
(a) a **second bot** (the agenticos bot, stack B, a different system — law 10), or
(b) a **second mode** of this bot (a conversational loop) that was never built.

**The question for the reviewer:** which of those two is the coherent design, and what is the
smallest thing that makes the phone feel like one product rather than a form?

## ASK-2 — what does "conversational" mean here, mechanically? (owner: the operator, advised)

If the answer to ASK-1 is (b), the design question is what the loop is *for*. The candidates the
code supports today:

| candidate | what exists | what is missing |
|---|---|---|
| **answer a question about the org** ("what is blocking the migration?") | every screen is a `holon` query; the renderer can render any list | a parser from the sentence to a query, and an answer that admits when it does not know |
| **originate work** ("ask the platform team to fix X") | `holon msg send` / `msg request` exist (T-9, gated on D-T2) | preview + confirm, and a target resolver for a name typed by a human |
| **dictate a decision** ("approve the top three") | `plan approve` per id, two-tap | a batch path, and a rule for what "top" means |
| **be a person to talk to** | nothing | a model, a persona, and an answer to why a kernel dashboard needs one |

The reviewer should say which of these is worth building and which is a feature the kernel
already has a better surface for (the Notion mirror, the CLI).

## ASK-3 — is the crop a defect or a decision? (owner: the operator, advised)

Three constants crop what the reader sees:

| constant | value | where it bites |
|---|---|---|
| `SUBJECT_CHARS` | 96 | every digest row's subject, and the item screen's title |
| `_LINE_CHARS` | 280 | every list row, every item body line |
| `ITEM_CHARS` | 2600 | the item screen's body, which must fit one message |

The operator's report:

> Moreover, the lines are cropped at a hard-cap, why?

The current design's answer is "a thumb reads a short line, and the full text is one tap away".
But the tap target — the `👁` button — is unlabelled in two of its three occurrences
(`render.py:637`, `:640`), and the item it opens shows the same cropped title with the body
clipped at `_LINE_CHARS`. So the design's escape hatch may not actually exist.

**The question for the reviewer:** is a 96-character subject defensible for a control surface, or
is it a number inherited from a different medium? If it is inherited, what should it be derived
from — Telegram's own 4096-character message cap, the reader's thumb, or something else?

## What is already ruled (do not re-open)

- **D-T1 (the bot split)** — ruled *pending*: the recommendation is a strict split, one bot per
  stack, permanently. The code shape landed; the precedence change waits on it.
- **D-T2 (phone-originated writes)** — ruled *pending*: yes, behind preview + confirm. T-9/T-10
  are gated on it.
- **R4 (two taps for a mutation)** — ruled and implemented.
- **Law 2** — Telegram is a harness; nothing under `holon/` may name it.

# SECTION D-LAW

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/D-LAW.md (lines 1,75)

# D-LAW — the rules a proposal must survive, verbatim

These are the repository's own laws (`AGENTS.md`, "Laws"), quoted as they stand. A proposal that
breaks one is not a proposal; it is a defect with a good argument.

## The ten laws

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is
   `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every
   transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so
   it writes the row and its event directly. That is deliberate and load-bearing — the alternative
   is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is
   written by hand rather than by the primitive, so anything asserting on the chain must not assume
   `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path.

## The law that decides most of this round: law 2 and its consequence for the adapter

`adapters/telegram/` may name Telegram; `holon/` may not. The adapter therefore **cannot import
the kernel** — it runs `holon` as a subprocess and reads its CLI. Two consequences a proposal must
hold:

- **No kernel vocabulary may be restated in the adapter.** `holon lint`'s `surface.vocab` rule
  fails a string literal that duplicates a `holon.core.vocab` enumeration. Measured during this
  round: writing `s.get("status") == "ready"` in the adapter produced
  `ERRO surface.vocab ... duplicates holon.core.vocab.STAGE_STATUSES`. The fix was to stop
  re-deriving the kind from stage statuses and read the kind the **digest** gave the row
  (`Bot._row_kind`), which is the kernel's own classification rather than a copy of its words.
- **The renderer restates kernel tokens as DATA, not code.** `render.py` holds `_STATUS_WORDS`
  and `_SEVERITY_GLYPHS` as tables, parsed at import, and `tests/test_tg_render.py` crosses the
  seam by comparing them against the live `vocab`. That is the sanctioned exception, and it is
  why a new table belongs beside them rather than in the adapter.

## The verification law, as the repository states it

> ```sh
> python3 -m unittest discover -s tests -t .
> python3 -m holon --home "$(mktemp -d)" lint --strict   # zero errors and zero warnings before you commit
> ```

And, load-bearing for this round:

> **A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
> symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has
> not been committed is live in production on the next tick, untested and unlinted, and a raise in
> it takes dispatch, retros, incidents and the backup down with it.

The instance under review runs exactly that way. A stale serve is therefore not a hypothetical:
it is the default state after any edit to the adapter.

## What the laws forbid in this specific design space

- **A second writer of `tasks`/`task_needs`/`outputs`/`runs`** — only `holon/execution/work.py`.
  A phone-originated work request goes through the CLI, never through SQL from the adapter.
- **A kernel import in the adapter** — so no `from holon...` and no restated enum.
- **An adapter-owned notion of "who is the Chair"** — the kernel answers `holon chair-check`, and
  the adapter has no channel list of its own. Two stores of "who is the Chair" is the R5 defect.
- **A token in the repository.** `adapters/telegram/telegram.json` is a tracked placeholder;
  instance specifics live in `$HOLON_HOME` or the operator's config dir at 0600. `lint`'s
  `SCRUB_PATHS` does **not** cover `adapters/` (measured: `lint.py:2251`), so the adapter's own
  hygiene is a test's job, not a linter's.

# SECTION E-EVIDENCE

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/E-EVIDENCE.md (lines 1,163)

# E-EVIDENCE — what was measured, when, and what it bounds

Every figure below carries its population, its basis and how it was taken. Anything not measured
here is not claimed. Evidence classes: `[LIVE]` read from the running host, `[CODE]` read from the
working tree, `[REPRO]` produced by running the real code against a wire that models Telegram.

## 1. The two bots, and which one has a consumer `[LIVE]` 2026-11-23 07:54 IST

Measured with `getMe` + `getUpdates?offset=-1&limit=1&timeout=0` + `getWebhookInfo`, one call each
per token. **No token value is reproduced here** — the identities are public, the credentials are
not.

| | bot | display name | numeric id | long-poll consumer | webhook | pending |
|---|---|---|---|---|---|---|
| **A** | `@ip_holonc_bot` | "Holon Conversational" | 8171621231 | **none** (`ok`, not `409`) | none | 0 |
| **B** | `@ip_holon_bot` | "Holon AgenticOS" | 8332461139 | **none** (`ok`, not `409`) | none | 0 |

Basis: Telegram permits exactly **one** `getUpdates` consumer per token; a second receives
`409 Conflict`. Both tokens answer `ok`, so **neither bot has a live consumer at this instant**.
Population: the two tokens the operator's host holds — A in `~/.config/holon/telegram.json`
(mode 0600), B in `~/.operant/operant.toml` (stack B, the gateway).

**What this bounds:** it bounds *now*. It does not say the operator's session was with a dead
surface — see §2.

## 2. The dialogue the operator described was a serve running old code `[LIVE]` + `[CODE]`

The operator's report (verbatim):

> Clicking any button, removes the entire dialogue, and throws a log like: `{"work": {"id":
> "tsk_01M82XY0F2EBMRTW38JDMX7NYV", ... "stages": [...]}`

Three measurements place it:

1. **The JSON blob is `Holon.run` stdout.** `Holon.run` always passes `--json`
   (`holon_telegram.py`, `run()`), so `task show` returns a JSON object. The pre-fix `_act` tail
   was `return self.k.run("task", "show", rid)` — that exact object, unedited, handed to the wire.
   `[CODE]`
2. **The live poll offset moved at 07:24**, 0.9 h before this measurement
   (`~/holon/telegram-offset`, mtime `Nov 23 07:24`, 9 bytes). Something was consuming updates
   then. `[LIVE]`
3. **The heartbeat file does not exist** (`~/holon/telegram-heartbeat`: absent). The heartbeat is
   written on every poll by the *current* code (`_beat`, added 07:29). Its absence means the
   process that advanced the offset at 07:24 was started **before** 07:29 and therefore ran
   pre-heartbeat, pre-`_act` code. `[LIVE]`

Adapter mtimes for comparison: `holon_telegram.py` 07:29:33, `render.py` 07:34:20.

**What this bounds:** the operator's JSON dump is explained by a **stale serve**, not by a defect
in the code as it now stands. It does **not** bound the claim that the JSON paths are all closed —
two remained and are §4.

## 3. The conversational surface, inventoried `[CODE]`

Counted mechanically from `render.py` and `holon_telegram.py` (not from their docstrings):

| class | count | members |
|---|---|---|
| slash commands | 8 | `/start` `/help` `/status` `/board` `/approvals` `/digest` `/msg` `/cancel` |
| nav destinations | 9 | `home` `inbox` `approvals` `incidents` `people` `health` `back` `details` `refresh` |
| row actions | 4 | `act:approve` `act:reject` `act:show` `act:answer` |
| group actions | 1 | `open:incidents` |
| rendered screens | 7 | `home` `inbox` `incidents` `approvals` `item` `people` `health` |
| **model calls** | **0** | — |

Basis for the zero: `grep -niE 'classifier|llm|complete\(|anthropic|openai|gemini|prompt'` over
`adapters/telegram/holon_telegram.py` (1,291 lines) returns **one** line, and it is prose inside
the module docstring (`| a **Reply** button on a question | a two-step prompt, ... |`). There is
no API call, no subprocess to a model, no import.

**Where unmatched free text goes.** `poll_once`, final `else`:
`self._send(chat, "Send /help to see what I can do.", _render._nav_rows())`. That is the entire
conversational fallback.

## 4. Two paths still shipped raw kernel JSON, and are now fixed `[REPRO]`

`[REPRO]` method: the real `Bot` driven over a transport that models Telegram's actual
`editMessageText` semantics — a message **has** a keyboard, and an edit whose payload **omits**
`reply_markup` **clears** it. `FakeApi` (the test double) models no message state at all, which is
why 50 passing tests could not see the operator's "the dialogue is gone".

| path | before | after |
|---|---|---|
| `act:show:<id>` (the 👁 button) | `Holon.run` stdout — the JSON dump | `render.screen("item", ...)` — title, status, risk, source, intent, id once |
| `/msg <id> <text>` | `{"sent": true, "id": "msg_2"}` on the wire | `Sent (msg_2).` |
| a typed answer to a question | `{"ok": true, "message": {"id": "msg_1"}}` | `Sent (msg_1).` |

Note on why the earlier assertion missed it: `_send` escapes for MarkdownV2, so a JSON dump arrives
as `\{` and a `startswith("{")` test reads it as prose. The guard asserts on the **field markup**
(`'"ok":'`), not the leading brace.

## 5. The keyboard now survives every tap `[REPRO]`

Driven over the same wire model. Seven taps on one digest message:

| tap | keyboard after | text |
|---|---|---|
| 👁 on a row | **KEPT** | `*Notes digest*` … |
| Incidents | **KEPT** | `Incidents · 1 incident` … |
| People | **KEPT** | `This organisation is brand new` … |
| Answer | **KEPT** | (prompt) |
| Approve, 1st press | **KEPT** | `Confirm: approve tsk\_01M5…` |
| Approve, 2nd press | **KEPT** | `*Notes digest*` … |
| Cancel | **KEPT** | `Cancelled.` |

Guarded by `tests/test_telegram_surface.py::TheDialogueSurvivesEveryTap` (6 tests).

## 6. The crop, measured `[CODE]`

| constant | value | what it clips | where |
|---|---|---|---|
| `SUBJECT_CHARS` | 96 | every digest row's subject; the item screen's title | `render.py:193`, `:727` |
| `_LINE_CHARS` | 280 | every list row; every item body line | `render.py:595`, `:741`, `:781`, `:823` |
| `ITEM_CHARS` | 2600 | the item body, so the item fits one message | `render.py:746` |
| `MAX_ROWS` | 12 | rows per screen before pagination | `render.py:251` |
| `MAX_MESSAGE_CHARS` | 3500 | the send budget (cap 4096) | `render.py:36` |

The clipping is a **word-boundary** clip with an ellipsis, not a byte cut
(`subject()`, `render.py:333-347`). A subject of 200 characters renders as 96 characters ending in
`…`.

## 7. The four ways a row opens its item `[CODE]`

Population: every `_button(..., "act:show:…")` call site in `render.py`. There are **four**, not
three — a count taken by grepping the label misses the one whose label is computed.

| site | label | file:line |
|---|---|---|
| inbox, decision row | `👁` (bare glyph) | `render.py:637` |
| inbox, question row | `👁` (bare glyph) | `render.py:640` |
| incidents, a small group's row | `_clip(_row_subject(r), 40)` — the row's own subject, clipped to 40 | `render.py:699` |
| approvals, item row | `👁 Read` | `render.py:713` |

Two of four carry no word at all. The third repeats the subject of the row directly above it,
which spends a button on a label the reader has already read. The fourth is the only one that says
what it does.

## 8. The doctor's verdict on the live surface `[LIVE]` 2026-11-23 07:1x IST

Running the new `_telegram_surface` against `~/holon` read-only:

```
[error] telegram.poller: NOTHING is consuming the Chair's inbox: the dashboard's own
        getUpdates answered normally for @ip_holonc_bot (from ~/.config/holon/telegram.json)
[error] telegram.buttons: messages still reach the Chair but NOTHING answers their taps:
        holon-telegram-dashboard.service is 'not running'
```

Both were **invisible before T-0**: every token branch used to `return`, and the token check was
the one that fired first.

## 9. What is NOT in evidence

- **Why the serve stopped.** `systemctl --user` is unreachable from the agent's sandbox (no user
  bus: `Failed to connect to user scope bus via local transport`). The unit declares
  `Restart=always` + `RestartSec=15`, so a crash would have restarted it; a *stop* would not. Which
  happened is not in evidence.
- **Whether the operator's taps reached this adapter at all.** No consumer exists now (§1), so
  there is no log of what answered them. The JSON in their report matches this adapter's pre-fix
  `_act` byte for byte in shape, which is strong but not conclusive.
- **Any model's behaviour.** No model is called (§3), so nothing about answer quality is measurable.
- **Telegram's own rendering of a 96-character subject on the operator's actual device.** The cap
  is measured in the code; how it reads on a phone is the operator's to say.

# SECTION F-ANALYSIS

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/F-ANALYSIS.md (lines 1,209)

# F-ANALYSIS — the artefacts under review

These are the slices that carry the claims the reviewer is asked to attack. They are the code
**as it stands after this session's fixes**, so the reviewer is auditing what would ship rather
than what was broken.

Read them in this order. The lens table is §G-LENSES.

---

## F-1 — the whole conversational surface, and its total vocabulary

`adapters/telegram/holon_telegram.py` is 1,291 lines. It is the only Telegram adapter in stack A.
Its complete inbound vocabulary is:

- 8 slash commands
- 9 nav destinations
- 4 row actions (`act:approve`, `act:reject`, `act:show`, `act:answer`)
- 1 group action (`open:incidents`)
- 7 rendered screens
- **0 model calls**

`render.py` is 800+ lines and holds every screen. It is pure: no kernel import, no socket, no
mutation, and it may not obtain any of the three.

## F-2 — where free text goes: the entire fallback

From `poll_once`'s dispatch tail:

```python
elif chat in self.pending:
    self._second_tap(chat, text)
else:
    # A message with nothing pending used to get NO reply at all. Say what is
    # available rather than leaving the operator typing into silence.
    self._send(chat, "Send /help to see what I can do.", _render._nav_rows())
```

That comment is the last word the code has on conversation. `_second_tap` is the only other
recipient, and it handles exactly two things: an answer to a pending question, and `/cancel`.
Anything else typed — a sentence, a name, a question, a request — produces that one line.

## F-3 — the renderer's own limits, and what each one crops

```python
MAX_ROWS = 12              # rows per screen before pagination
SUBJECT_CHARS = 96         # a subject line a thumb can read
MAX_MESSAGE_CHARS = 3500   # Telegram's hard cap is 4096; leave room for markdown
ITEM_CHARS = 2600          # a detail view must fit inside one message
_LINE_CHARS = 280          # a list row is never longer than this
MAX_BUTTONS = 90           # hard cap 100
MAX_CALLBACK_BYTES = 64    # Telegram's own cap, in bytes
```

`SUBJECT_CHARS` is the number the operator asked about. It clips:
- every digest row's subject (`subject()`, and `_list_view`'s line builder)
- the item screen's title, twice (`_row_subject` then `_clip(title, SUBJECT_CHARS)`)

`_LINE_CHARS` clips every item body line. `ITEM_CHARS` caps the item's body so the whole view is
one message.

## F-4 — the clipping is a word-boundary ellipsis, not a byte cut

```python
if len(text) <= SUBJECT_CHARS:
    return text
cut = text[:SUBJECT_CHARS]
if " " in cut:
    cut = cut[:cut.rfind(" ")]
cut = cut.rstrip(" ,;:—-")
if not cut:
    cut = text[:SUBJECT_CHARS - 1].rstrip()
return cut + "…"
```

The ellipsis is the only signal that text is missing. There is no "read more", no expand, and no
indication of how much was cut.

## F-5 — the three buttons a reader taps to get the full text

| row kind | buttons | source |
|---|---|---|
| a decision | `[✅ Approve] [✖ Reject] [👁]` | `render.py:635-637` |
| a question | `[💬 Answer] [👁]` | `render.py:639-640` |
| an incident in a small group | `[<the row's own subject, clipped to 40>]` | `render.py:699` |
| an approval | `[✅ Approve] [✖ Reject] [👁 Read]` | `render.py:711-713` |

Four call sites, four different answers to "how do I open this". Two are a bare glyph, one is the
subject the reader just read, one is a word. None says *what it opens*, and the thing it opens
(`_screen_item`) re-crops the same title to the same 96 characters and clips its body at
`_LINE_CHARS`.

## F-6 — the item screen, in full

```python
def _screen_item(rows, page, kw):
    row = rows[0] if rows else {}
    rid = str(kw.get("id") or _id(row) or "").strip()
    ...
    title = _clip(title, SUBJECT_CHARS)
    kind = _kind(row) or str(kw.get("kind") or "").strip().lower()

    body_bits = []
    for key, value in (kw.get("fields") or []):
        body_bits.append(f"{key}: {value}")
    raw_body = kw.get("body")
    ...
    if not body_bits:
        body_bits = str(row.get(F_TEXT) or row.get(F_SUBJECT) or "No detail yet.").splitlines()

    body = "\n".join(_redact_and_clip(bit, _LINE_CHARS) for bit in body_bits if bit.strip())
    head = f"*{title}*\n\n"
    foot = f"\n\n🆔 {_short_id(rid) if rid else '—'}"
    room = ITEM_CHARS - len(head) - len(foot)
    if len(body) > room:
        body = body[:max(1, room - 1)].rstrip() + "…"
    text = head + body + foot

    keyboard = []
    if kind == DECISION:
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}")])
    keyboard.append(_back_row())
    return text, _with_nav("item", keyboard, 0, 1)
```

Two things to attack here. `text` is the kernel's one-line subject — not the work's `intent` or
`acceptance` — so an item whose real content is in its intent shows a cropped subject and, unless
the adapter supplies `body=`, the words "No detail yet."

## F-7 — the adapter's own `/help` table, and the gap between it and the code

The docstring table (quoted in B-STATE) says that tapping a row's **Show** gives "that one row
in full". The item screen does not make that true: it crops the title again and clips the body.

## F-8 — the two JSON paths that were fixed this session

Before:

```python
elif cmd == "/msg" and len(args) >= 2:
    body, keys = self.k.run("msg", "reply", args[0], " ".join(args[1:])), None
```

```python
if wait.get("mode") == "input":
    body = self.k.run("msg", "reply", wait["id"], text.strip())
    self._send(chat, body, _render._nav_rows())
```

`Holon.run` always passes `--json`, so `body` was an object. After: both go through
`_render.human()`, which turns a JSON payload into one sentence and passes non-JSON prose through.

`Holon.run` itself:

```python
cmd = [sys.executable, "-m", "holon", "--home", self.home, "--json", *map(str, argv)]
p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, ...)
if p.stdout.strip().startswith(("{", "[")):
    self.ok = True
    return p.stdout
self.ok = False
return f"holon {argv[0] if argv else '?'} failed (exit {p.returncode}): ..."
```

## F-9 — the keyboard-preservation helper, and the semantic it guards

```python
def _edit(self, chat, message_id, text, keys=None, escape=True) -> bool:
    """Rewrite a message in place. `keys=None` leaves its keyboard alone.

    OMITTING `reply_markup` REMOVES a message's inline keyboard, which is why this takes the
    keyboard as an argument instead of dropping it: the first tap of a confirmation used to
    edit the message with `text=` only, so the button it told the reader to press again was
    gone. A caller that means to clear the keyboard passes `[]`.
    """
```

This docstring used to read **"`keys=None` leaves its keyboard alone."** It said that above a body
that did the opposite:

```python
    if keys is not None:
        payload["reply_markup"] = {"inline_keyboard": keys}
```

Telegram's `editMessageText` has no "unchanged" state for `reply_markup`. Omitted means cleared.
So the function documented a behaviour the API does not have, and a reader who trusted the sentence
would write a caller that silently empties the screen it just told someone to press a button on.

The fix that shipped inverts the default rather than the doc: `None` now resolves to the nav row, so
a caller that forgets leaves the reader mobile, and `[]` is the deliberate clear. All five call
sites pass a keyboard explicitly, so none of them changed behaviour — which is exactly why the
defect survived 50 passing tests: **the default was never exercised.**

The question to attack is whether redirecting the default to the nav is right, or whether the
honest fix is to make the parameter **required** so no caller can have an opinion-free opinion.

## F-10 — the measurement table this pack is tested against

| # | claim | where |
|---|---|---|
| 1 | the surface has 0 model calls | §3 |
| 2 | free text gets one sentence | F-2 |
| 3 | `👁` is unlabelled in 2 of 3 places | F-5 |
| 4 | the item screen re-crops to the same cap | F-6 |
| 5 | `_edit`'s default cleared the keyboard while its docstring said the opposite; now fixed, and untested until this round | F-9 |
| 6 | the JSON paths were real and are now closed | F-8 |
| 7 | both bots have no consumer right now | E-EVIDENCE §1 |

# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/G-LENSES.md (lines 1,55)

# G-LENSES — six instruments, each required to name a finding

Use each lens in order. A lens that produces no finding says "nothing" out loud; it does not skip.

## Lens 1 — the vocabulary census

Count what the surface can SAY, not what it can do. Every button label, every screen heading,
every sentence the adapter sends. Then ask: which of these would a person who has never seen the
kernel understand?

Name one label or sentence that fails, and say what a reader would think it meant.

## Lens 2 — the missing-verb test

For each of these, answer in one line: can the reader do it from the phone today, yes or no, and
if no, what is the smallest addition?

1. ask a question about the organisation in their own words
2. find one specific thing by name ("the migration incident")
3. see the whole text of something whose subject was cropped
4. do something to more than one item at once
5. undo something they just did
6. tell the difference between "nothing needs you" and "the kernel is unreachable"
7. know which bot they are talking to, and why there is another one

## Lens 3 — the crop audit

Three constants decide what a reader sees: 96, 280, 2600. For each, name the real content it
destroys on this instance and say whether the reader has a way to get it back. If the way back is
the 👁 button, say whether that button's label tells them so.

## Lens 4 — the two-surface test

The operator sees one surface where they expected two. Write the two sentences you would put in
the README: what surface A is, and what surface B is. If you cannot write the second without
inventing a feature, say that plainly — that is a finding, and it is the most valuable one in this
round.

## Lens 5 — the stale-code test

The serve imports the working tree. Name every way a reader can end up talking to code that is not
what is on disk, and say which of them the doctor now catches. If one is uncatchable, name it.

## Lens 6 — the subtraction test

For each of the 8 slash commands, 9 nav destinations and 4 row actions: if this were removed,
what would the reader lose? Name anything whose removal costs nothing. Those are the candidates
for deletion, and a surface with fewer, sharper verbs is easier to make conversational than one
with twenty.

## Output shape

For each lens: **finding** (one sentence), **evidence** (the file or figure it rests on), and
**what would change your mind**. If the pack does not carry the evidence for a finding, write
"not in evidence" rather than reasoning around the gap.

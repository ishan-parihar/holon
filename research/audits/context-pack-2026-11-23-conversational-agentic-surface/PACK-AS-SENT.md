# CONTEXT PACK — context-pack-2026-11-23-conversational-agentic-surface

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

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/A-DELTA.md (lines 1,97)

# A-DELTA — what the Chair decided, and what landed since the last round

**Round:** `context-pack-2026-11-23-conversational-agentic-surface`
**Prior round on this subject:** `context-pack-2026-11-23-telegram-conversational-delta` — **sent and answered**
(`RESPONSE.md`, 24,987 B). Its rulings sheet is
[`../context-pack-2026-11-23-telegram-conversational-delta/VERIFICATION.md`](../context-pack-2026-11-23-telegram-conversational-delta/VERIFICATION.md).

This is a delta round: it carries the **operator's own decisions**, taken in an interview on
2026-11-23, plus the code that landed after the last pack. It does not re-ask anything the prior
round settled.

---

## 1. The operator's answers, verbatim where they redefine the question

The last round asked *"what is the second surface?"* and offered three readings. **The operator
rejected all three.** Their answer, verbatim:

> "The conversational bot must be able to change its employee or HOD that I want to interact with,
> along with having multiple parallel threads, so that I can interact with multiple agents at once.
> I wanted this feature to be ported the code directly from
> `/home/ishanp/Documents/github/my-projects/agentic-harness/external-repos/hermes-agent/`, but
> your previous self was unable to do so and deviated. The dashboard bot, need to provide the
> complete surface area for understanding what is happening in the agentic-os, and what has
> happened. Basically a complete dashboard for previewing the operational status and trajectory of
> the core os, and its departments."

So there are **two** surfaces, and they are two different products:

| surface | what it is | state today |
|---|---|---|
| **conversational** | a multi-agent chat client: the Chair picks an employee or HOD, holds **N parallel threads**, talks to several agents at once | **single-identity, single-thread.** 1 chat, no topics, `--as` never used |
| **dashboard** | the complete operational picture: status **and trajectory** of the core OS and its departments | **status only.** 13 screens, zero with history |

On free text, verbatim:

> "This is the reason, I want direct responses if I want to know about something. Why the fuck why
> would I wait for immediate answers? Moreover, does our holon cli/mcp have all the
> features/capabilities required for the agents to find out everything about everything?"

That rejects the routing card shipped in the last round (T-16). The card is a menu; the operator
wants an answer. **This pack treats T-16 as superseded**, not as a shipped improvement.

On scope, verbatim:

> "Both features are equally important. Also, it is not just about conversation, but about manual
> ops, engineering, and architecting, in case the ops are not working as intended."

So the surface is not only read-and-talk. It is the **intervention** surface — the thing the Chair
reaches for when a loop is misbehaving.

## 2. The three choices the operator did make

| question | answer | what it binds |
|---|---|---|
| parallel threads | **one topic per agent, in a supergroup** | the adapter must learn `message_thread_id`, `createForumTopic`, and per-thread state |
| who can be reached | **any employee or HOD, as the Chair** | not impersonation: `emp:chair` is refused by the kernel, guarded by a test |
| intervention | **the intervention verbs** — task cancel/retry/replan, hr pause/reassign, schedule disable/cron, plan approve/reject, lifecycle release | ~26 Chair mutating verbs, all behind the existing two-tap confirm |

## 3. What landed in the code since the last pack

The previous execution's rows, with the guard that holds each. **All committed** (HEAD `5a16d10`).

| row | landed | guard |
|---|---|---|
| T-12 | the board is a map: every stage with its count, a door per group | `TheBoardIsGroupedByStage` |
| T-13 | approvals default to the Chair's queue, every row labelled `→ you` / `→ emp:…` | `TheApprovalsScreenSaysWhoseQueueItIs` |
| T-14 | a `window` screen — runs, failures, the refusals that explain themselves | `TheWindowScreenAnswersWhatHappened` |
| T-15 | messages as threads, `msg inbox` / `msg thread` | `ThePhoneCanReadAMessageThread` |
| T-16 | **a routing card — since rejected by the operator, see §1** | `PlainTextGetsAWayForward` |
| T-17 | a 403 no longer holds the notify cursor for every chat | `ThePartialDigestAdvancesForTheChatsThatWorked` |
| T-18 | `[✖ Cancel]` inline on a pending answer | `test_an_answer_prompt_offers_a_cancel` |
| T-20 | **`holon msg ack`** — the sixth `msg` verb; `ack_required` had no setter | `AnAcknowledgementHasAVerb` |
| T-21 | `Work.ack` is idempotent (filters `acked_at IS NULL`) | `test_acking_twice_is_not_a_second_ack` |

Three defects the execution itself found, recorded so they are not re-discovered:

1. **The fitter dropped every non-nav button on a screen with no bullets.** `fit()` distributes
   button rows by *bullet line*; a prose screen has none, so all its buttons vanished. It affected
   every non-list screen that ever shipped a keyboard.
2. **`_row_subject` never read `title`** — any screen fed raw `task list` rows rendered
   `(no subject)` for every row.
3. **Ownership was a word.** The approvals screen compared `approver` against `"chair"`, restating a
   kernel actor name in a pure renderer (`lint surface.vocab` refuses it). The adapter now marks
   each row `mine`.

## 4. What this round is asked that the last one was not

The last round asked *"is the surface sound?"* and answered it. This round asks a different
question, because the operator changed it:

> **The kernel is 5% reachable. Rank the work that closes the gap between a 198-command operating
> system and a phone that offers eight of them — and say which of the operator's three decisions
> is the bottleneck.**

The pack carries the measurements (§E), the code under review (§F), and the four decisions that
block the build (§C).

# SECTION B-STATE

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/B-STATE.md (lines 1,88)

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

# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/C-ASK.md (lines 1,214)

# C-ASK — the four decisions that block the build

Each is a decision the Chair has not made. Each names **who owns it**, **what it unblocks**, and
**the strongest argument against the recommendation** — stated at full strength by its own holder,
because a counter-proposal without its reasoning reads as already rejected.

A reviewer's job on this section is **not** to ratify these. It is to say which one is the
bottleneck, and whether any of them is the wrong question.

---

## ASK-1 · The hermes port: port the code, or port the mechanism?

**Owner:** the Chair's engineering judgement (with the reviewer's recommendation).
**Unblocks:** the entire conversational surface.

The operator's stated intent is a **code port**:

> "I wanted this feature to be ported the code directly from
> `/home/ishanp/Documents/github/my-projects/agentic-harness/external-repos/hermes-agent/`, but
> your previous self was unable to do so and deviated."

Two readings of "deviated", and they lead to different builds:

**(a) Port the module.** Take hermes-agent's agent-selection and concurrent-thread code as-is into
`adapters/`, adapted to holon's CLI. Fast if the module is self-contained; a dependency transplant
if it is not.

**(b) Port the mechanism.** Reimplement "select agent + N parallel threads" natively against
holon's own registry (`emp list`, `emp show`, `msg send/reply/inbox/thread`) and Telegram's forum
topics. Nothing foreign lands, so law 2 is untouched by construction.

**The argument against the recommendation, at full strength, held by the operator:** *"a
reimplementation is what 'deviated' meant last time."* If the operator asked for a port twice and
got a redesign twice, then a third redesign — however clean — is the same failure wearing a new
name. A reviewer that recommends (b) without addressing that history has not answered the question.

**What the pack carries to settle it:** §E-1's measured **size** (91,674 LOC, a 505-line channel
layer) and nothing else.

> **Corrected after the reviewer refused this paragraph.** Its first draft said the pack carries
> "§E-1's dependency table and §F-6's three call sites". §E-1 carries the size and **declares the
> dependency table PENDING**; §F-4 lists **six** signatures, not three. So **ASK-1 is not
> decidable from this pack.** The one reading the pack supports: *a 91,674-LOC system whose
> channel layer is 505 lines cannot be ported wholesale into a stdlib-only kernel.* The size half
> is settled; the mechanism half is not.

---

## ASK-2 · N topics or one switch?

**Owner:** the Chair. **Their answer is recorded: one topic per agent, in a supergroup.**
**Unblocks:** the state model, and therefore every screen.

The chosen shape needs four things the adapter has zero of (measured, `measure_pack.py` §6):

| needed | occurrences in the adapter today |
|---|---|
| `message_thread_id` | **0** |
| `createForumTopic` | **0** |
| `is_topic_message` | **0** |
| `forum` | **0** |

And one thing it has that must change: **pending state is keyed by `chat` alone**, so all N topics
in one group would share a single confirmation slot — a confirm armed in the `Rook` topic would be
consumed by the next message in the `Iris` topic.

**The argument against the recommendation, at full strength:** a supergroup changes the threat
model. Every employee the bot can reach is reachable from a chat the Chair shares with the bot;
group membership, topic permissions, and who can invite whom all become part of the security
surface, and none of it is the kernel's to enforce. The single-chat switch has none of that and is
one afternoon's work. A reviewer that waves this through as "the operator chose it" has skipped
the only question here with a security consequence.

---

## ASK-3 · What does "direct answers" mean, physically?

**Owner:** the Chair's expectation; the reviewer's to price.
**Unblocks:** whether the answer layer is retrieval, a model, or both.

The operator rejected the routing card:

> "I want direct responses if I want to know about something. Why the fuck why would I wait for
> immediate answers?"

Three readings, and they cost differently:

**(a) Retrieval over the kernel.** The message is parsed into a kernel query and the kernel's own
answer is rendered. Bounded, testable, no model. Answers the questions the kernel can express.

**(b) A model over the kernel's output.** The kernel answers, a model writes the sentence. Handles
"why", "compare", "what changed" — the questions (a) cannot.

**(c) A model with retrieval.** A model that calls the kernel's 92 MCP tools itself and composes.

**The argument against the recommendation, at full strength, held by the reviewer of the prior
round:** *"adding a free-form generated-reply loop over the same privileged adapter risks violating
deterministic state transitions"* — and the stronger form is law 2: this adapter runs with the
Chair's key, outside every sandbox, and `holon/` may name no harness. A model **inside** this
process is the one placement the laws forbid outright.

**The fact that makes this answerable rather than a matter of taste:** the operator's own
question — *"does our holon cli/mcp have all the features/capabilities required for the agents to
find out everything about everything?"* — is measured in §E-2: **93 tools** at HEAD `ee68821`
(92 at `5a16d10`), out of 198 commands.

> **Corrected after the reviewer refused this paragraph.** Its first draft said §E-2 provides
> "a named list of what they cannot answer". It does not: §E-2 carries **counts only**. The named
> gap list is in a separate capability audit completed while this round was being built, and it
> was never sliced into the pack.
>
> That omission decides this ask, so the honest statement is: **the pack does not yet contain the
> evidence to price ASK-3.** What it holds is the count (93), the law that governs placement
> (Law 2), and one measured blocker (§E-13: 6 reads refused under `--mode ro`). A reviewer must
> treat ASK-3 as **not in evidence**.

If the gap is small, (a) is enough. If it is large, (a) cannot satisfy "direct answers" and the
choice is (b) or (c) — a much bigger decision than this round has treated it as.

---

## ASK-4 · What is the dashboard's "complete"?

**Owner:** the Chair. **Their words:** *"a complete dashboard for previewing the operational
status and trajectory of the core os, and its departments."*
**Unblocks:** the dashboard's screen list, and whether it is a renderer or a different artifact.

> **CORRECTED BEFORE THIS ROUND WAS SENT.** This section's first draft said *"the kernel already
> computes trajectory"*. That is false and the pack now says so in §E-4a: there are **zero time
> buckets in the kernel**, `cycle_time_h_by_stage` is a single `AVG()`, and `holon metrics` has no
> `--since`/`--until`. **A trajectory cannot be rendered from any surface today.** The question is
> therefore no longer "which metrics does the dashboard show" but *"where does a time series get
> built, and by whom"*.
>
> That correction changes ASK-4 from a renderer question into a **kernel** one, and it is the
> single most likely thing in this pack to be wrong about.

What exists is **16 windowed snapshot groups**, each carrying its counter-metric:

```
agent_share  backlog  budget  cost_per_verified_result  cycle_time_h_by_stage
first_pass_rate  gate_latency_h  rejection_rate  repeat_count  research_reuse
rework_rate  rubric_agreement  verify_pass_rate  work_by_lane
```

The dashboard renders **none of them**. The live values a dashboard would show today:

| metric | value | n | counter-metric |
|---|---|---|---|
| `rework_rate` | **0.964** | 112 | `first_pass_rate` |
| `rejection_rate` | **0.606** | 426 | `gate_latency_h` |
| `gate_latency_h` | **17.56** | 426 | `rejection_rate` |
| `verify_pass_rate` | **0.188** | 16 | `rework_rate` |
| `backlog` | **758 ready, oldest 566.7 h** | — | — |
| `agent_share` | **0.94** | 2,769 | `first_pass_rate` |

**The argument against the recommendation, at full strength:** a *trajectory* is not a set of
numbers, it is a set of **differences** — this week against last, this department against that. A
dashboard that shows a single windowed snapshot with no comparison renders "what", never
"trajectory", and the operator would be right to call it incomplete again.

**And the correction makes that warning concrete rather than rhetorical:** the prior window does
not exist, so *building the dashboard cannot satisfy this ask*. Either the kernel grows a
time-bucketed query (a migration-free change to `metrics()`, plus a CLI flag), or the dashboard
calls `metrics()` N times with different windows and diffs — and the second is a lie waiting to be
caught, because it re-runs the same aggregation rather than reading a series.

**The candidate to attack is the question, not the plan:** should ASK-4 be *"what does the
dashboard show"*, or is the real first decision *"does this kernel keep history at all"*? Every
other ask on this page is cheaper than that, and if the answer is "no history", the dashboard is
blocked behind a kernel change the pack has not scoped.

---

## What is explicitly NOT in this section

The bot split (D-T1), the BotFather display-name change (D-T3), and the 96-character list cap
(D-T4) are all still open from the prior round. They are **not re-asked here**: D-T1 and D-T3 are
one operator action each and were never in doubt, and D-T4 needs a reading on the device, not a
review.
---

## ASK-5 · Is the bottleneck even on this page?

**Owner:** the reviewer, to rule on. **Unblocks:** the ranking of ASK-1 through ASK-4.

The pack's four asks all assume the constraint is the surface. §E-11 measures a different
constraint, and `holon doctor` reports it as an **error** rather than a warning:

| fact | value |
|---|---|
| approvals only the Chair can sign | **384** (G2: 279 · G3: 105) |
| highest authority any active employee holds | **G1** — Tess |
| active employees | 20 of 29 |
| departments with unfilled role slots | **3** — executive, pioneer, ops |
| ready stages | **768**, oldest **567.8 h** (23.7 days) |
| dispatches refused in the last hour | **241 of 249** — *"the only work it could claim is held by the circuit breaker"* |

The operator's own framing invites this reading: *"in case the ops are not working as intended."*
They are not. And no amount of conversational surface changes that — it changes how fast the Chair
can act on a queue that **structurally cannot drain**, because the grading floors that produce G2/G3
sit above every employee's authority, and three departments have nobody in them at all.

**The strongest argument against putting this on the same page as the four asks:** it is not a
surface question at all. It is `hr authority` and hiring. A reviewer who ranks it first is answering
a question the pack's four asks did not pose — and may be right to.

**The strongest argument for it:** every one of the four asks is *downstream* of it. A conversational
surface built for an org whose queue cannot drain is a faster way to watch the same blockage. If the
reviewer names ASK-5 the bottleneck, the honest build order is: surface that **reports the authority
gap** first (cheap, and it is the thing the Chair cannot see), then the conversation.

**The pack takes no position.** The reviewer is asked to rule on it in R5.

# SECTION D-LAW

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/D-LAW.md (lines 1,46)

# D-LAW — the rules a proposal must survive, verbatim

From `AGENTS.md` "Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 --
CI)". A proposal on this surface must survive all ten; **`holon lint --strict` must finish at 0
errors, 0 warnings**, and the tests-first gate must pass.

| # | law | what it forbids *here* |
|---|---|---|
| **1** | **Stdlib only** under `holon/`. | No vendored dependency inside the kernel. Anything foreign lives in `adapters/` or a venv it owns. |
| **2** | **No harness named under `holon/`.** Harness specifics live in `adapters/`. | This is the law that settles ASK-3 (b): a model, a Telegram call, or a hermes import inside `holon/` fails lint. A concurrency harness for the Chair's chat belongs in `adapters/`. |
| **3** | **One writer per database.** Other capabilities' databases are opened read-only. | The adapter must not open `work.db` directly. Every fact comes through a command. |
| **4** | **Status changes go through `Work._set`** (the sole exception is `Work.replan`). | A button that changes work status must call a kernel command, never write. |
| **5** | **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint. | `render.py` may not restate a kernel actor name, status or kind. The rule `surface.vocab` rejects it — measured this session, when the approvals screen compared `approver` against `"chair"`. |
| **6** | **Schema changes are new migration files.** | A new `messages` column for threads is a migration, never an edit. |
| **7** | **Every org term binds to a mechanism** in the INTENT and BYLAWS tables. | "Conversation", "thread", "agent" must be bound to a mechanism if they enter the vocabulary. |
| **8** | **Every command declares its actor class** in the registry. | Every verb this surface gains still declares one; `msg ack` declares `employee` for exactly this reason. |
| **9** | **Tests first** for any change to the graph, the contract, security or drivers. | `adapters/` is in scope. A change under `adapters/` with no change under `tests/` fails CI (`tools/tests_first_gate.py`). |
| **10** | **Two stacks, never one system.** This repository is **A**; the Chair's production venture runtime is **B**. They share vocabulary and nothing else. A finding about one is never evidence about the other. | `hermes-agent` sits under `agentic-harness` — **B-side**. Law 10 says a gap in A is A's to close, and A's work never waits on B. **This is the law the hermes port (ASK-1) collides with**, and the pack does not resolve it. |

## The one rule AGENTS.md adds about this surface specifically

> "**A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
> symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has
> not been committed is live in production on the next tick, untested and unlinted, and a raise in
> it takes dispatch, retros, incidents and the backup down with it. `holon doctor` reports this as
> `code.dirty`."

The adversarial consequence for everything in this pack: **the surface that serves the phone is a
long-running `serve`**, so every change shipped here is invisible to it until it restarts. That is
the defect that made the operator's tap history incoherent on 2026-11-23 (three rounds of button
fixes shipped under a serve running Nov-19 code; `systemctl` read "active" and no check existed).

## The measured failure mode this round is at risk of repeating

`holon doctor` **contradicts itself today**, and the contradiction ships with this pack:

- `holon doctor` reports `telegram.buttons` as an **error**: *"NOTHING answers their taps:
  holon-telegram-dashboard.service is 'not running'"*. Its check runs `systemctl --user is-active`
  and reads nothing else.
- The heartbeat file, written by the adapter **every poll**, is 15 seconds old with 0 errors and a
  live pid (`measure_pack.py` §8). A poller is answering.

Both verdicts cannot be true. The one that is wrong is the one an agent can see from a phone. A
surface whose own health check disagrees with its own heartbeat is the reason the operator wrote
"sending messages does nothing for it": **the message says dead while the buttons are alive, or the
message says alive while the buttons are dead, and no signal distinguishes them.**

# SECTION E-EVIDENCE

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/E-EVIDENCE.md (lines 1,329)

# E-EVIDENCE — what was measured, when, and what it bounds

Every figure below is produced by `measure_pack.py` (beside this spec) and is re-derivable by
running it from the repository root. **Read-only:** every kernel call carries `--mode ro`.

Measured **2026-11-23, 19:44–20:5x IST**, against `$HOLON_HOME = /home/ishanp/holon`, re-derived at
HEAD `ee68821`. **The tree is edited live by peer sessions**, so every count below carries its HEAD
and the derivation that produces it. The two counts that moved mid-round:

| | at `5a16d10` | at `ee68821` | why |
|---|---|---|---|
| registered commands | 197 | **198** | a peer added one |
| MCP tools | 92 | **93** | derived from the registry, so it follows |

A figure here that disagrees with a fresh `measure_pack.py` run is the tree moving, not a slip —
the script is the authority.

---

## E-1 · The hermes-agent source (ASK-1's input), measured directly

`/home/ishanp/Documents/github/my-projects/agentic-harness/external-repos/hermes-agent/`, measured
2026-11-23 20:33 IST.

| measure | value |
|---|---|
| repository size | **1.5 GB** |
| `.py` files, all | **2,229** |
| `.py` files, excluding `tests/` | **91,674 LOC** |
| `tests/` | **9,147 files** |
| largest packages | `hermes_cli` 886 · `agent` 477 · `gateway` 410 · `tools` 398 · `persistence` 169 · `tui_gateway` 130 |

The candidate mechanism lives in `gateway/`, which is a per-platform **channel directory and
router**:

| file | lines | what it is |
|---|---|---|
| `gateway/channel_directory.py` | 505 | the channel registry: enumerate, alias, qualify labels, build from sessions |
| `gateway/platforms/base.py` | — | the platform adapter interface (Slack, Discord, and others) |
| `gateway/approval_actor.py` | — | whose identity an approval is attributed to |
| `gateway/authz_mixin.py` | — | the authorization check on a platform message |

The concurrency primitives (`asyncio.gather`, `ThreadPoolExecutor`) appear in
`gateway/platforms/webhook_coalesce.py`, `gateway/platforms/api_server.py` and
`gateway/active_lease_io.py` — that is, the parallelism is in the **platform layer**, not in a
conversational thread model.

**What this bounds, and what it does not.** It bounds ASK-1's *size*: a 91,674-LOC system whose
channel layer is 505 lines cannot be "ported" wholesale into a stdlib-only kernel — that is an
adoption of a platform, not a port of a feature. It does **not** yet identify the minimal
agent-selection-plus-threads core, and it does not yet give the dependency verdict per file.

> **Still pending:** the per-file dependency table (holon has it / has nothing / must live in
> `adapters/`) and the ranked top-3 portable cores. A reviewer must treat the *mechanism* half of
> ASK-1 as undecidable and say so; the *size* half is settled by the table above.

## E-2 · The kernel's surface, and how much of it the phone reaches

| measure | value | derived by |
|---|---|---|
| registered commands | **198** | `len(REGISTRY)` (197 at `5a16d10`) |
| chair-class | **93** | `c.actor == vocab.CHAIR` |
| chair-class **mutating** | **85** | `c.mutates` |
| employee-class | **16** (12 mutating) | `c.actor == "employee"` |
| command groups | **35** | `c.path[0]` |
| MCP tools exposed to agents | **93** | `len(mcp.tools())` (92 at `5a16d10`) |
| agent-visible commands | **93** | `len(mcp.agent_commands())` |
| **slash commands on the phone** | **8** | `"/approvals" "/board" "/cancel" "/digest" "/help" "/msg" "/start" "/status"` |
| **verbs reachable from the phone** | **8 of 198 = 4.0%** | ratio of the two rows above |

The 93 MCP tools and the 93 agent commands are **the same set**, derived once by
`agent_commands()` and consumed by both the MCP fence and the broker's — one derivation, so an
agent's reach does not depend on its transport (`holon/mcp.py`).

## E-3 · Who the organisation is

**29 employees, 9 heads of department, 10 departments.** The HODs, from `emp list --json`
(`is_head` is a real column):

| HOD | title | department |
|---|---|---|
| Ava | Chief Executive Officer | `dept_01M4R96` |
| CAR-lead | Head of the Route | `dept_01M5QX2` |
| LoO Lead | Community Lead | `dept_01M79F0` |
| ARC-lead | Head of the Route | `dept_01M5QY0` |
| FRE-lead | Head of the Route | `dept_01M5QXY` |
| OPP-lead | Head of the Route | `dept_01M76PT` |
| Iris | Head of OSS Growth | `dept_01M76BW` |
| Rook | Head of Platform Ops | `dept_01M76NB` |
| Tess | Head of Tools | `dept_01M4RAJ` |

Each HOD owns stages `shape / approve / retro / repair`. The board is therefore **9 doors plus the
CEO**, and the phone offers none of them as a conversation target.

## E-4 · What the organisation is doing, and its trajectory

`status --json`:

```
work: {"cancelled": 345, "done": 1678, "failed": 96, "needs_input": 12, "open": 697}
awaiting_chair: 381   employees: 29   departments: 10
ready (cap 400): approve 192 · research 111 · retro 59 · plan 37 · verify 1
```

**The backlog is the headline and the phone cannot show it honestly:** the board caps its fetch at
300 rows (`measure_pack.py` §3 reads 400 of a larger set), and `metrics` reports **757 ready
stages with an oldest age of 566.9 hours — 23.6 days.**

`metrics --days 30` returns **16 metric groups**, each pairing its counter-metric:

| metric | value | n | counter-metric |
|---|---|---|---|
| `rework_rate` | **0.964** | 112 | `first_pass_rate` |
| `rejection_rate` | **0.607** | 427 | `gate_latency_h` |
| `gate_latency_h` | **17.52** | 427 | `rejection_rate` |
| `verify_pass_rate` | **0.188** | 16 | `rework_rate` |
| `first_pass_rate` | **1.0** | 3 | `verify_pass_rate` |
| `repeat_count` | **317** | 2,607 | `first_pass_rate` |
| `research_reuse` | **0.352** | 5,594 | `first_pass_rate` |
| `agent_share` | **0.94** | 2,773 | `first_pass_rate` |
| `cost_per_verified_result` | **None** | **0** | `verify_pass_rate` |
| `rubric_agreement` | **None** | **0** | `verify_pass_rate` |
| `work_by_lane` | `fast 3 · full 2604 · script 166` | — | — |
| `cycle_time_h_by_stage` | approve 0.04 · execute 0.11 · plan 0.11 · repair 0.09 · research 0.12 · retro 0.12 · shape 0.0 | — | — |

Two `None`s with `n=0` are **blind sensors**: `cost_per_verified_result` and `rubric_agreement`
read as "free" and "in agreement" and mean "unmeasured" (`service.py` says so in its own comment).
A dashboard that renders them without the denominator would lie.

**The dashboard renders none of these 16 groups.** The 13 screens (§E-5) contain no metric.

## E-5 · What the renderer owns

**13 screens**, from `render.py`:

```
approvals board health home inbox incidents item messages people route thread window
```

`render.py` = 1,096 lines / 49,979 B. `holon_telegram.py` = 1,439 lines / 83,588 B.

## E-6 · The topic gap (ASK-2)

The adapter's total knowledge of Telegram's forum-topic API:

| term | occurrences in `holon_telegram.py` |
|---|---|
| `message_thread_id` | **0** |
| `createForumTopic` | **0** |
| `is_topic_message` | **0** |
| `forum` | **0** |

And one structural blocker:

- **pending state is keyed by `chat` alone** (`self.pending[chat]`) — so N topics in one supergroup
  would share one confirmation slot. A confirm armed in one topic is consumed by the next message
  in another.
- the chat is resolved from `msg.get("chat")` and `cb.get("message", {}).get("chat", {})` — a
  callback's chat is the message's chat, which is correct today and unchanged by topics.

## E-7 · The identity gap (ASK-2's other half)

| measure | value |
|---|---|
| adapter's `--as` occurrences | **0** |
| identity resolution path | `chair-check` only (4 call sites) |
| `vocab.ACTOR_CLASSES` | `('chair', 'employee', 'intake', 'any', 'kernel')` |

The kernel's own refusal, guarded by a test
(`TheChannelIsReachableFromTheCli.test_the_chair_naming_itself_as_an_employee_is_refused`):

> "`--as chair` from the Chair is not an employee id: it produced `emp:chair`, which no employee
> key resolves to and which every later reader would treat as a body."

**So impersonation is closed by the kernel, not by the adapter.** Whatever "change the employee I
interact with" becomes, it is a *conversation target*, and the Chair's key stays the Chair's.

## E-8 · The intervention surface the phone cannot reach

Chair-class verbs by group, none of which appears on the phone:

| group | n | verbs |
|---|---|---|
| `hr` | 8 | activate authority fire hire key pause reassign set-driver |
| `task` | 5 | answer cancel replan retry supersede |
| `lifecycle` | 5 | adopt promote release retire testing |
| `schedule` | 5 | add command cron disable enable |
| `automation` | 4 | adopt reconcile retire scan |
| `plan` | 3 | approve grade reject |
| `incident` | 1 | waive |

The operator's §1 answer selected a subset of these — the intervention verbs — and the phone
reaches **zero** of them.

## E-9 · The doctor contradiction

| check | what it reads | what it says right now |
|---|---|---|
| `telegram.buttons` | `systemctl --user is-active holon-telegram-dashboard.service` **only** | **error** — "NOTHING answers their taps: ... is 'not running'" |
| the adapter's heartbeat | the file the adapter writes **every poll** | 15 s old, `errors: 0`, live pid |

Both cannot be true. The heartbeat is written by the code that answers the taps, so **the poller
is alive and `telegram.buttons` is a false error** — or the heartbeat is stale and the error is
right. The check that a human reads is the one that disagrees with its own heartbeat.

This is not hypothetical. It is the mechanism behind the operator's 2026-11-23 report: the tap
history was incoherent because the serve was running Nov-19 code while three rounds of button
fixes shipped under it.

## E-10 · Sizes and the bound on each

| artefact | lines | bytes |
|---|---|---|
| `adapters/telegram/holon_telegram.py` | 1,439 | 83,588 |
| `adapters/telegram/render.py` | 1,096 | 49,979 |
| **this pack** | **56,984 bytes ≈ 18.9k tokens** | — |

**What this evidence does NOT bound:** it says nothing about whether a topic model is the right
one (ASK-2), nothing about hermes-agent (E-1, pending), and nothing about the operator's actual
reading experience on a phone (ASK-4 needs a device).
---

## E-4a · A trajectory does not exist, and this is a KERNEL gap, not a surface gap

**Corrected during the round, against this pack's own first draft.** §E-4 below says the kernel
"computes trajectory" and "the dashboard renders none of it". The first half is false, and the
distinction decides ASK-4.

`cycle_time_h_by_stage` is a **single `AVG()` over the whole window**, grouped by stage:

```sql
SELECT t.stage, avg((julianday(r.ended_at)-julianday(r.started_at))*24)
  FROM runs r JOIN tasks t ON t.id=r.task_id WHERE r.status='succeeded' AND {where}
 GROUP BY t.stage
```

Measured across the kernel: **zero time buckets.** No `GROUP BY date(...)`, no `strftime` bucketing,
no `_by_day` / `_by_week` / `time_series` / `bucket` anywhere in `holon/`. And `holon metrics` has
**no `--since` / `--until`** flag on the CLI (`arg("--since")` appears 0 times), even though
`Kernel.metrics()` accepts both parameters for its two internal callers (the Assay and the retro
loop).

So a **trajectory is not renderable from the kernel today**, by any surface, however good. What
exists is **N independent snapshots**, each a windowed aggregate; a trend would have to be built by
calling `metrics()` repeatedly with different `since`/`until` and diffing the results — a kernel
change (a time-bucketed query, or a CLI that takes a window), not a renderer one.

**This is the pack's most load-bearing correction.** A reviewer told "the dashboard renders none of
the 16 metric groups" would rank the dashboard first. The truth is that even a perfect dashboard
renders 16 numbers, and none of them is a trend.

## E-11 · The finding that reframes the whole round: the Chair is the only signer

`holon doctor` reports this itself, and it is not a surface defect. Verbatim:

> **ERRO `approvals.unreachable`** — 384 ready approval(s) sit at a grade no employee can sign
> (G2: 279, G3: 105), so every one routes to the Chair: **the highest authority any active employee
> holds is G1** (Tess), and the grading floors that produce these grades — script-lane work and
> novel task classes among them — sit above it. The queue grows without bound and **no code path
> can clear it**. Either widen an employee's authority (`holon hr authority <emp> <class> <grade>
> <reason>`) or lower the floors; both are the Chair's.

Verified independently, read-only:

| measure | value |
|---|---|
| `plan queue --approver all` | **386** rows |
| by grade | **G1: 2 · G2: 279 · G3: 105** |
| active employees | 20 (of 29) |
| highest active authority | **G1** — Tess |
| the Chair's own queue | **384** — every row above G1 |

And three departments are **roster-incomplete**, so their ready work is unclaimable forever
(`slots.vacant` ×3, verbatim):

- **executive** — cannot perform `repair`, `retro`; its profile declares `charter (steward, needs 1)` and nobody fills it.
- **pioneer** — cannot perform `approve, execute, plan, repair, research, retro, verify`; declares `lead / maker / checker`, nobody fills them.
- **ops** — cannot perform `approve, execute, plan, repair, research, retro, verify`; same three unfilled roles.

**What this bounds.** The operator's complaint is *"it is not just about conversation, but about
manual ops, engineering, and architecting, in case the ops are not working as intended."* The ops
are not working as intended **because of the org chart, not the phone**: 384 items have exactly one
possible signer, and 3 departments have nobody in them. A perfect conversational surface would let
the Chair clear the queue faster, one tap at a time — and the queue would still grow, because the
grading floors sit above every employee.

**A surface that reports this is worth more than a surface that reports counts.** The dashboard's
first screen should arguably be the one that says *"384 items can only ever reach you, and here is
the authority gap that causes it"* — because that is the fact the Chair cannot see from the current
eight screens, and it is the one that turns "the org is slow" into "the org is structurally
blocked".

## E-12 · The cost column is empty, so any cost line in a plan is built on nothing

| measure | value |
|---|---|
| `cost_per_verified_result` | **None** |
| `n` | **0** |
| tokens (30 d) | **26,210,659** |
| `doctor` `metrics.unpriced` | **9 occurrences** |

Tokens are real; dollars are not measured at all. `metrics` returns `null` plus an `unpriced_runs`
count as the honest denominator's other half (`service.py` says so in its own comment). A dashboard
that renders `cost_per_verified_result` without that denominator reads as "free" and means
"unmeasured".

## E-13 · The read-only door is opt-in per command, so "can an agent read this" has two answers

`holon/cli.py` decides `--mode ro` per command. Six reads-in-substance declare `mutates=True` and
therefore return **rc=4 under `--mode ro`**:

```
lifecycle list · lifecycle dedup · lifecycle dossier · census · manifest list · variation list
```

Source inspection finds no `INSERT`/`UPDATE`/`DELETE` in their bodies. So the same question gets a
different answer depending on the door: an agent over MCP/broker reaches them on the **write** door,
and a `--mode ro` caller cannot reach them at all. **Any phone plan has to name its transport**,
because "the phone can read X" is true or false depending on which door it uses.

## E-14 · The Chair is whoever can read a key file

`whoami` returned `"principal": "chair"` on **every** call with no token and no key in the
environment: `security.py` falls back to `~/.config/holon/keys/<instance>.chair`, and this shell
owns that file. The file is 0600 and `keys/` is 0700, but the parent `~/.config/holon/` is 0770 with
a default ACL granting the agent user `rwx`, and `keys.quarantine/` holds **454** quarantined
`.chair` keys under the same ACL. `holon keys secure` exists for exactly this. **Reported as a fact,
not as a finding for this round** — it is a security matter with its own owner, and it bounds any
claim that "the Chair" is an authenticated identity on this host rather than a file.

# SECTION F-ANALYSIS

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/F-ANALYSIS.md (lines 1,202)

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

# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-23-conversational-agentic-surface/G-LENSES.md (lines 1,83)

# G-LENSES — four instruments, each required to name a finding

A lens that names nothing has not been applied. Each one below is a real method with a pass
condition, and the reviewer must report its result inside its own section, by name.

---

## L1 · The coverage lens — *what is the reachable share of the system?*

The measured fact: **198 registered commands, 93 agent tools, 8 slash commands on the phone (4.0%).**

Apply it to the whole surface, not to the four asks:

1. Enumerate every capability class the kernel exposes (not every verb — every *class*: read,
   write, intervene, configure, direct, introduce).
2. Against each, say which are on the phone, which are on the phone but crippled, and which are absent.
3. **The finding required:** name the class whose absence most blocks "run the organisation from
   the phone", and say whether it is absent because the phone lacks the feature or because the
   kernel lacks it.

---

## L2 · The seam lens — *where does a new feature have to touch this code?*

`F-ANALYSIS` named six signatures a thread model must enter (`_send`, `_edit`, `deliver`,
`poll_once`, `_callback`, `_second_tap`) and one dict key that must change
(`self.pending` from `int` to `tuple[int, int]`).

Apply it to each of the four asks:

1. List the functions a change must touch.
2. For each, ask: **is this function the right place, or is it now doing two jobs?** A signature
   that acquires a fifth keyword is the signal.
3. **The finding required:** name the one place this design is wrong in a way that adding the
   feature will not fix — a seam that should move before the feature goes through it.

---

## L3 · The contradiction lens — *what does this system say that its own evidence refutes?*

Measured contradictions in the pack, and the one that must be checked:

| claim | evidence |
|---|---|
| `doctor` says `telegram.buttons` = **error** | the adapter's heartbeat is 15 s old, 0 errors, live pid |
| `/help` says `/msg` answers a body | the routing card (`F-3`) answers with a menu instead |
| `metric` says `rubric_agreement` and `cost_per_verified_result` are `None` with `n=0` | they render as "free" and "in agreement" if shown without the denominator |
| `ASk-1` says "port the code directly" | the source is 91,674 LOC with a 505-line channel layer |

Apply it to the whole pack:

1. Find every place a claim and a measurement disagree.
2. **The finding required:** pick the contradiction that would cost the operator the most to
   discover from the phone, and say what the honest rendering of it is.

---

## L4 · The dependency lens — *which of the four asks, if answered, unblocks the rest?*

Four asks: **hermes port** (ASK-1), **topic model** (ASK-2), **direct answers** (ASK-3),
**trajectory dashboard** (ASK-4). They are not independent — several consume each other's output.

Apply the lens as a graph, not a list:

1. Draw the dependency: which ask consumes another's output?
2. Apply the **bottleneck test**: *which ask, if it is the wrong answer, invalidates the most work
   behind it?* (A cheap ask that blocks an expensive one is still first.)
3. **The finding required:** name the bottleneck and rank the remaining three behind it. Then
   state, separately, **the answer to ASK-1 that would make the cheapest build the wrong one** —
   because that is the single risk in this pack that cannot be re-derived later.

---

## What every lens must respect

- **Law 10 is load-bearing here.** `hermes-agent` sits under `agentic-harness`, the operator's
  Stack B. A finding that treats A's gap as B's to close — or B's artefact as A's evidence — has
  answered a question this repo does not ask.
- **Law 2 forbids the obvious fix to ASK-3.** A model inside `holon/` or inside this adapter is
  refused by name. If the instrument that would answer the operator's question cannot live there,
  the instrument has to move, not the law.
- **`--mode ro` is the evidence standard.** Every figure a reviewer accepts here must be
  re-derivable with `measure_pack.py`, against the same home and HEAD, or it is a claim.

---
status: proposed
date: 2026-11-24
description: "The conversational surface: a client for the agent runtimes the Chair already has. ACP over the live jcode daemon, one persistent session per (thread, agent), CEO + HODs reachable, a new `hod` actor class scoped to the department they head, and a slash command that switches which agent holds the current thread."
tags: [design, plan, telegram, conversational, acp, agentic]
---

# The conversational surface: a client, not a reimplementation

**Status:** proposed · **Date:** 2026-11-24 · **Method:** a grilling session against measured
facts, with every number re-derived from `$HOLON_HOME` and from the live jcode daemon.

**Declared relationships.** This record owns the **conversational surface** and the `hod` authority
class. It declares three relationships:

- It **extends** [`2026-11-24-the-telegram-surface-gaps-and-the-agentic-experience.md`](2026-11-24-the-telegram-surface-gaps-and-the-agentic-experience.md) — that record closed the dashboard's gaps (the stale serve, the blind freshness guard, the silent fallback, the orphan `window`). This one builds what it left open: a surface where the org *talks back*.
- It **applies** [`../decisions/AD-007-a-topic-is-a-rendering-of-kernel-bound-identity.md`](../decisions/AD-007-a-topic-is-a-rendering-of-kernel-bound-identity.md) — a topic's `emp:<id>` is kernel-minted, and a thread's *agent* is a property of the thread, not of the platform.
- It **obeys** law 10. jcode and hermes are **Stack B**. Nothing here imports them, waits on them, or copies their code. The phone is a **client of the jcode daemon** over ACP, exactly as a supervisor is a client of the kernel over §12.

---

## §0 The sentence

> **The phone cannot have a conversation with an agent until something that can hold a conversation is behind it. That something is jcode, and it is already running. What is missing is the client.**

Measured while writing this: a jcode daemon is live — **pid 7195, socket `/run/user/1000/jcode.sock`**
— exposing `jcode acp`, an Agent Client Protocol adapter over that socket. **Holon has 0 ACP
references.** That is the whole gap.

Everything else in this record is either a caller for a mechanism that already exists, or a
deliberately small addition.

---

## §1 What is already true (and was measured, not assumed)

| fact | value | how it was read |
|---|---|---|
| a jcode daemon is running | **pid 7195**, `/run/user/1000/jcode.sock` | `ps -eo pid,cmd \| grep jcode` |
| it speaks ACP | `jcode acp` — "an ACP adapter backed by the Jcode daemon" | `jcode acp --help` |
| it has a text-inject primitive | `jcode transcript --mode send\|insert\|append\|replace` | `jcode transcript --help` |
| holon's ACP references | **0** | `grep -rc acp holon/ adapters/` |
| Stack A's bot | **`@ip_holonc_bot`** (id 8171621231) — *named* "Holon Conversational", currently polling for the **dashboard** | `getMe` on `~/.config/holon/telegram.json` |
| Stack B's bot | **`@ip_holon_bot`** (id 8332461139) | `~/.operant/operant.toml:117` |
| consumers per token | **1** — a second gets HTTP 409 and both go deaf | Telegram Bot API |
| departments | **10**, of which **`ops` has no head** | `dept list` |
| the CEO's authority | **G1**, same as the 8 HODs; only the Chair is G4 | `charter authority` |
| role → stage | `head`→shape/approve · `planner`→plan · `executor`→execute · `researcher`→research · `verifier`→verify · `steward`→retro/repair | `vocab.ROLE_STAGES` |
| posture | `execute` = **act** (may change the world); **every other stage = observe** | `vocab.POSTURE` |
| the `hr` verbs today | `hire`, `reassign`, `fire` are all **`actor=chair`** | `REGISTRY` |

**The last two rows are the finding.** "HODs orchestrate employees" is not a screen to add — it is
an **authority class that does not exist**. And the CEO's power is a *role the org currently
expresses only as "head of the executive department"*.

---

## §2 The architecture

```
  your phone
  ┌──────────────────────────────┐         ┌─────────────────────────────────┐
  │ @ip_holon_bot                │         │ @ip_holonc_bot                  │
  │  dashboard serve             │         │  conversational service         │
  │  (reads org state)           │         │  (ACP client, N sessions)       │
  └──────────────┬───────────────┘         └──────────────┬──────────────────┘
                 │ holon --mode ro                    ┌─────┴─────┐
                 ▼                                  │  ACP      │  JSON-RPC 2.0
  ┌──────────────────────────────────┐              │  client   │  over the socket
  │  holon kernel (Stack A)          │              └─────┬─────┘
  │  kernel-minted topic bindings    │                    │
  │  ROLE_STAGES / POSTURE           │                    ▼
  │  hod actor class        ◄────────┼────────────────────┤
  └──────────────────────────────────┘   msg reply        │
                              (every turn recorded)       │
                                                          ▼
                                    ┌───────────────────────────────────────┐
                                    │  jcode daemon  (Stack B, pid 7195)    │
                                    │  one ACP session per (thread, agent)  │
                                    └───────────────────────────────────────┘
```

**Two directions, one wall.**

- **agent → phone** already works and needs nothing new: `holon_msg_send` and `holon_msg_reply`
  are in the MCP fence (94 tools), and `msg send` resolves the authenticated principal, refusing
  `--as chair`. The agent's words arrive as kernel messages and render in the topic.
- **phone → agent** is the new leg: an ACP prompt on the jcode daemon. It **also** records a
  `msg reply` in the kernel, so the org holds a durable transcript of a live conversation.

Nothing in Stack A waits on Stack B. If the daemon is down, the phone says so and the dashboard
keeps working.

---

## §3 The rows

### C-1 · The bot split — *the API forces it*

**One `getUpdates` consumer per token.** A second consumer gets 409 and both stop receiving. So the
conversational service and the dashboard **cannot** share `@ip_holonc_bot`.

| bot | gets | why |
|---|---|---|
| `@ip_holonc_bot` | **conversational** | it is named "Holon Conversational" and has never had a conversational surface |
| `@ip_holon_bot` | **dashboard** | it is Stack B's own bot and already has a gateway |

**Fix:** write the new token into `[chair] channels`-adjacent config, restart the dashboard under
it, start the conversational service under the other. **Guard:** `doctor` must report a surface
whose token has no consumer — the `telegram.poller` check already does this, so it extends.

**Reversible?** Yes — two config values and two restarts.

### C-2 · The `[conversational]` config block

Four keys, documented in `docs/BYLAWS.md` §6 (lint `bind.config` fails otherwise):

| key | what it holds |
|---|---|
| `enabled` | whether the service runs |
| `agents` | **the allowlist** — who may hold a thread. The load-bearing key: an employee added tomorrow is not reachable until someone adds them here |
| `socket` | the jcode daemon socket path |
| `max_sessions` | the session ceiling, so a burst of topics cannot exhaust the daemon |

**Guard:** `TheAllowlistDecidesWhoIsReachable` — an employee not in `agents` cannot be opened,
however valid their id.

### C-3 · The `hod` actor class — *the authority that does not exist*

**A new actor class, checked in `Org`, not in the CLI.** Law: *"a grant of authority checked at the
edge is a grant the next entry point forgets"* — so the check goes in the mutator, where every
caller inherits it.

| verb | today | with `hod` |
|---|---|---|
| `hr hire` | chair | **hod** — may hire into the department they head |
| `hr reassign` | chair | **hod** — within their own department only |
| `hr fire` | chair | **hod** — within their own department only |

**The refusal that matters:** a HOD touching another department's people. That is the test, and it
is the same shape as the 2026-10-22 rejection — *"a thread that re-derives 'who' from a
platform-side channel id builds a second identity beside the one the kernel enforces."*

**Guard:** `test_a_head_cannot_touch_another_departments_people`, driven through `Org` and through
the CLI, because the CLI is not the only caller.

### C-4 · The CEO's reach is the union of the HODs'

Ava heads `executive`, so she is a HOD like the other eight — **and** the orchestration surface for
inter-departmental work. The implementation is one code path: the CEO topic is the HOD topic with a
wider department argument.

**No new authority.** Ava stays G1. "What can Ava do" = "what her HODs can do, in any department".
That is a sentence the kernel can enforce rather than a screen that hopes.

**Guard:** `test_the_ceo_reaches_every_department`, `test_the_ceo_is_still_g1`.

### C-5 · The ACP client — *the missing piece*

`adapters/telegram/acp_client.py`, ~600 lines, stdlib only (law 1).

| part | what it does |
|---|---|
| `Session` | one ACP session per `(thread_id, employee)`; `newSession`, `prompt`, notifications |
| `Stream` | text deltas, tool-call starts with arguments, results, permission requests |
| `Permission` | a request arrives as a button in the topic; the tap answers it |

**Scope is derived, not configured.** `execute` ∈ the employee's roles → act (full tools);
otherwise observe (reads, writes behind a tap). One function over `ROLE_STAGES` + `POSTURE` — so
the phone and the work graph cannot disagree about what an agent may do, because they read the same
enum.

**Guard:** `test_the_scope_comes_from_the_roles` — an `executor` gets act; a `researcher` gets
observe; and the CEO, `head+planner`, gets observe like any HOD.

### C-6 · Threads and `/as`

**Many threads, each with an agent slot.** A thread is a conversation; the agent is a property of it.

| command | what it does |
|---|---|
| `/as Rook` | the current thread becomes Rook's; Rook's session resumes with its history |
| `/as Iris` | the same thread becomes Iris's; Rook's session stays alive and idle |
| `/as` | lists who may hold this thread |

**Resource bound:** one live session per `(thread, agent)` pair actually used, capped by
`max_sessions`. Idle sessions evict oldest-first — never a live one.

**Guard:** `test_switching_away_and_back_resumes`, `test_the_agent_must_be_in_the_allowlist`.

### C-7 · Every turn is recorded

Each prompt and each reply is written to the kernel as a `msg reply`, so `msg thread` is the
transcript after the context window is gone. **Law 10 intact:** nothing in Stack A waits on Stack B
— the record is written from what came back, not from a callback the daemon makes.

**Guard:** `test_a_turn_is_recorded_as_a_message`, `test_the_daemon_cannot_write_to_the_kernel`.

### C-8 · `ops` is empty, not headless — *no change needed*

**Correction.** The grilling session ruled "Rook heads `ops` as well as `platform-ops`" on the
evidence that `ops` carried four people (Rook, Ada, Ves, Juno) and no head. Re-measured when the
execution began: **all four are now in `platform-ops`, and `ops` has no staff at all.**

```
ops           head_id = NULL   staff = 0
platform-ops  head_id = Rook   staff = Rook, Ada, Ves, Juno (all probation)
```

So the ruling is moot and **nothing was changed**. An empty department with no head is a profile
choice, not a defect — the same rule the `slots.vacant` check already applies, and the reason
`dept.headless` is correctly silent on the live instance.

**What C-8 did ship**, because the ruling exposed a real gap: **there was no verb to set a
department's head at all.** `head_id` is written at hire time when the slot contains `head`, and by
`fire`'s successor — and by nothing else. A department that lost its head had no way back.

- `Org.set_head(dept, employee, reason)` — refuses a head from another department, a retired
  employee, or an unknown id. The cross-department refusal is the 2026-10-22 failure: a second
  identity beside the one the kernel enforces.
- `Org.clear_head(dept, reason)` — vacate without closing.
- `holon dept set-head` / `holon dept clear-head` (chair).
- **`doctor` `dept.headless`** — a department with active staff and no head is an error, because
  it is the one gap that blocks every personnel verb in that subtree. Empty departments are silent.

**Guards:** `tests/test_dept_head.py` (9) — the set/clear lifecycle, every refusal, the event, and
the doctor check driven through `doctor.run` in both directions (reported when staffed, silent when
empty).

---

## §4 Order, and why

```
1  C-8  dept set-head + headless (SHIPPED 2026-11-24; ops was empty, so no head was set)
2  C-3  the hod actor class      (kernel; the authority C-4/C-6 depend on)
3  C-2  [conversational] config  (lint-checked before anything reads it)
4  C-5  the ACP client           (the missing piece; biggest row)
5  C-6  threads and /as          (needs C-5's sessions)
6  C-7  record every turn        (needs C-5's stream)
7  C-1  the bot split            (last: it is two restarts, and nothing above needs it)
```

**Start at C-8, and it is done.** The ruling turned out to be moot — `ops` is empty — but the
question it asked exposed a missing verb, and that is shipped with a doctor check and 9 tests.

---

## §5 What this does NOT do

- **No model in `holon/`.** The model lives behind ACP, in the daemon. Law 2, and the stronger
  reason: this process holds the Chair's authority outside every sandbox.
- **No employee threads.** Employees are reached *through* their HOD. That is your hierarchy, and
  the allowlist enforces it.
- **No `delegate_task`.** Hermes' sub-agents work outside the work graph; jcode's own installer
  disables them for the same reason.
- **No bridge that lets an agent drive the phone.** Law 10 forbids it, and the 2026-11-23 rulings
  round already marked a Chair-gated bridge as a separate program.

---

## §6 Verdict

**Not built yet — this is the plan.** The dashboard's gaps are closed and verified; the
conversational surface is one ACP client, one actor class, one config block, and one Chair ruling
away from existing.

**The cheapest wrong build:** a deterministic "agent" that renders kernel state under an employee's
name. It would look like a conversation and be a state viewer — which is exactly what I built
before you corrected me.

**Not checked:** whether the jcode daemon survives a restart with its sessions intact (its own
session persistence is untested here); whether `jcode acp` accepts a second concurrent client;
and the 96-character phone rendering, which still needs a device.
---

> ## EXECUTION — 2026-11-24 (rows C-8, C-2, C-3 shipped; C-1/C-5/C-6/C-7 remain)
>
> Appended, not edited. **A peer session ran `git reset` three times mid-execution** and erased
> ~1,000 lines of uncommitted work; it was recovered from a peer's own `git add -A` WIP commit
> (`d4b8fcb7`) and three files were redone by hand. Ledger row: Round 148.

### C-8 · `dept set-head` — *shipped, and the ruling was moot*

The grilling session ruled "Rook heads `ops` as well as `platform-ops`" on the evidence that `ops`
carried four people. Re-measured when execution began: **all four had moved to `platform-ops` and
`ops` had no staff at all.** So the ruling changed nothing — recorded in §3 above.

**What shipped anyway, because the question exposed a real gap: there was no verb to set a
department's head.** `head_id` was written at hire time (slot containing `head`) and by `fire`'s
successor, and by nothing else.

- `Org.set_head` / `Org.clear_head` — refuse a head from another department, a retired employee, an
  unknown id. The cross-department refusal is the 2026-10-22 failure.
- `holon dept set-head` / `holon dept clear-head` (chair).
- **`doctor` `dept.headless`** — active staff and no head is an error; an *empty* headless
  department is a profile choice, not a defect.
- `tests/test_dept_head.py` (9), the doctor check driven through `doctor.run` in both directions.

### C-3 · the `hod` actor class — *shipped*

`hr hire`, `hr reassign`, `hr fire` were all `actor=chair`. Now `actor=hod`, with the **scope**
decided in `Org` and not in the CLI:

```python
def in_department(self, actor, dept) -> bool:
    if actor == CHAIR: return True          # the Chair acts anywhere
    ...  # "head" in roles AND e["dept"] == dept
```

**Three defects found by the tests, each a different way to get this wrong:**

1. **`is_head` is "is a head somewhere", not "is the head here".** The first cut let the head of
   `eng` act in `executive` — the exact cross-department escalation the class exists to prevent.
2. **A "same department" fallback would make every employee a head of their own department.** A
   maker could hire into their own team. The role is the whole rule, department-scoped.
3. **The guard was in the wrong place.** It went in the CLI first, which is one entry point; the
   Telegram adapter is the second and would have skipped it. Law: *"a grant of authority checked at
   the edge is a grant the next entry point forgets."*

Plus: a head may not **mint another head** (headship is the Chair's to give), and may not **retire**
a head (that would let a head rule by attrition).

- `tests/test_hod.py` (12), including `test_a_head_may_not_reach_another_departments`.

### C-2 · the `[conversational]` config block — *shipped*

Four keys in `DEFAULT_CONFIG`, documented in BYLAWS §6 (lint `bind.config` enforces it):

| key | default | why |
|---|---|---|
| `enabled` | `false` | separate from `agents` because an empty allowlist + `enabled: true` is a service that starts, passes its health check and refuses everyone |
| `agents` | `[]` | **the allowlist.** An employee added tomorrow is unreachable until someone adds them |
| `socket` | `""` | the agent-runtime socket |
| `max_sessions` | `8` | the ceiling; idle sessions evict oldest-first, a live one never does |

### Two pre-existing defects surfaced and fixed

Neither was mine; both blocked the shared suite.

1. **A test that mutates the real ledger left it corrupted.** `test_ref_guard` writes
   `test_this_guard_does_not_exist_anywhere` into `docs/REGRESSION.md` and restores it with
   `addCleanup` — but the peer's `git reset` killed the process mid-test, so the mutated text
   **stayed in the real file**. `ref.guard` failed, and the AD index refused to build.
2. **`ad.build` crashed on a row naming the same guard twice.** Round 140's Guard column read
   `` `A`, `B` `A`, `B` `` — a comma-less copy-paste — and the `PRIMARY KEY(finding_id, guard)`
   turned it into an `IntegrityError` that took the whole AD index down. Fixed in the index (dedupe
   rather than crash: hearing a claim twice does not make it truer) and the row repaired.

### Also corrected: AD-007's own frontmatter

The record used Title-Case keys (`ID:`, `Binding:`) where every other AD uses lowercase (`id:`,
`binding:`), so the linter read no binding at all and reported one it could not match. Fixed to the
house shape, with `binding: ""` and a comment naming the real mechanism (`Org.bind_topic`,
migration 0041, `tests/test_topics.py`) — because a binding the instance does not run reads as
"this law is enforced" when it is not.

### Verification

| gate | result |
|---|---|
| every affected suite | **363 tests**, 1 failure (below) |
| `holon lint --strict` | **0 errors** |
| the caller census | 8 of 8 mechanisms live (unchanged) |
| AD index | 8 tests, green (was 5 errors) |

**The one remaining failure is a peer's.** `tests.test_integrity.Lint
.test_the_distribution_passes_its_own_rubric` fails on **AD-008** (`binding: "agent-uid"`, a check
the live instance does not run) — an untracked overlay record with the same Title-Case defect
AD-007 had. It is not mine to edit: an AD is immutable once numbered.

### What is still not built

- **C-1, the bot split.** Conversational takes `@ip_holonc_bot`; the dashboard moves to
  `@ip_holon_bot`. Two restarts, and the only row that cannot be done without touching a live
  service.
- **C-5, the ACP client** (~600 lines) — the missing piece everything else waits on.
- **C-6, threads and `/as`**, and **C-7, recording every turn** — both need C-5's stream.

### What is still not true

The phone still cannot hold a conversation with an agent. `holon topic bind` exists, the `hod`
class exists, the config block exists — but nothing speaks ACP, so no thread has ever carried a
turn. **C-8/C-2/C-3 are the plumbing; C-5 is the conversation.**

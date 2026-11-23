---
status: proposed
date: 2026-11-24
description: "The execution plan after the 2026-11-23 rulings round: five Hydrogen verdicts, three Chair decisions, the ACP closure, and the four buildable items in the order the Chair set. Supersedes the open rows of the 2026-11-23 conversational-surface plan; references, never reopens, the 2026-10-22 channel plan it reverses."
tags: [plan, outline, telegram, agentic, hermes, acp, rulings]
---

# Outline plan — the agentic surface, after the rulings

**Status:** proposed · **Date:** 2026-11-24 · **Supersedes:** the open rows of
[`2026-11-23-the-conversational-surface-after-the-execution.md`](2026-11-23-the-conversational-surface-after-the-execution.md).

**What this is.** The 2026-11-23 plan asked four surface questions and got four rulings plus one it
had not asked (R5). The Chair then ruled on the three that were open. This record is the work list
that follows: what is buildable, in what order, and what each row must not break.

**Declared relationships** (because `genome lint` reads overlapping records as answering one
question):

- [`2026-10-22-the-chair-channel-plan.md`](2026-10-22-the-chair-channel-plan.md) owns the **channel
  topology**. Its §2 rejected "a Telegram thread per agent" as a topology. **This plan reverses that
  in one narrow, named way** (§AD-001 below) and says so loudly, because a port that does not name
  the reversal re-deviates for the third time.
- `2026-11-23-telegram-conversational-delta` and
  `2026-11-23-conversational-agentic-surface` own the **audits**. Their `VERIFICATION.md` and
  `E-1-ADDENDUM.md` are the evidence; this file is the work.

---

## §1 What the rulings settled

### 1.1 Hydrogen's five verdicts (`RESPONSE.md`, verified in `VERIFICATION.md`)

| ruling | verdict | rank | what it means for this plan |
|---|---|---|---|
| **R5** | SOUND | **1** | the bottleneck is the **authority gap**, not the phone. Build the screen that shows it first. |
| **R1** | NOT IN EVIDENCE | 2 | closed since by `E-1-ADDENDUM.md`: **≈240 lines, 0 kernel changes, 0 deps**. |
| **R2** | WRONG QUESTION | 3 | the supergroup shape is unsafe *as a shape*; the fix is kernel-bound identity, not better plumbing. |
| **R4** | WRONG QUESTION | 4 | a trajectory needs a **kernel** change: zero time buckets exist. |
| **R3** | WRONG QUESTION | 5 | direct answers need a `--mode ro` worker, not a model in the adapter. |

### 1.2 The Chair's three decisions

| # | decision | binds |
|---|---|---|
| **R10** | **port the 240 lines into `adapters/`**, not ACP | §3 T-3 |
| **R11** | **mint AD-001**: a topic is a *rendering* of kernel-bound identity | §AD-001, §3 T-2 |
| **R12** | **order: authority gap → AD → port → worker → history** | §4 |

### 1.3 The ACP question, closed

The operator asked to import hermes "like jcode, using ACP". Investigated and **answered no**, with
four claims verified in-tree:

| claim | evidence |
|---|---|
| hermes's `acp_adapter/` is a **server** for editors | `server.py:273` `class HermesACPAgent(…, acp.Agent)`; `entry.py:213` `await acp.run_agent(...)`; `entry.py:95` *"Run Hermes Agent as an ACP stdio server"* |
| holon has **zero** ACP code | `grep -rn acp holon/ adapters/` → **0** |
| the ACP toolset has **no messaging by design** | `toolsets.py:184-186` *"there is deliberately no agent-callable send_message tool"*; `:187` *"coding-focused tools without messaging, audio, or clarify UI"* |
| "like jcode" is the wrong template | `adapters/jcode/driver.toml:8` is one shell command; `drivers.py:379` spawns a one-shot subprocess. jcode **imports nothing**; its own `swarm` is disabled (`install.py:38-39`) |

**Consequence:** an ACP import would be a *resident client* under the supervisor protocol
(CONTRACT §12), 300–600 lines, plus a second resident daemon, plus a law-10 Chair-gated bridge — and
it still would not deliver the conversational capability, because that capability is deliberately
absent from the ACP toolset. **The 240-line port is both cheaper and better-governed.** Recorded so
nobody re-opens it.

---

## AD-001 · A topic is a rendering of kernel-bound identity

**Status:** proposed, awaiting Chair ratification · **Supersedes:** nothing · **Alters:** §2 of
`2026-10-22-the-chair-channel-plan.md` in one narrow way.

**The invariant.** A Telegram forum topic may exist per employee or HOD, but the mapping
`topic_id → emp:<id>` is **minted by the kernel at topic creation**. The adapter stores it; it never
derives identity from the topic, only looks up a mapping the kernel made.

**The falsifier.** A topic whose `emp:<id>` was inferred from the platform-side channel id rather
than minted by the kernel. If observed: identity has been re-derived from the platform, the
2026-10-22 rejection applies again, and the feature is refused.

**Why the reversal is narrow, not a repudiation.** The 2026-10-22 record rejected a thread that
*re-derives "who" from a platform-side channel id* — "builds a *second* identity beside the one the
kernel enforces". Its own accepted alternative was *"a thread per employee **rendered** by the
adapter from `messages.sender`, where identity stays in the kernel"*. AD-001 is exactly that
alternative, with `messages.sender` replaced by a kernel-minted mapping. The rejection's reasoning
is preserved whole; only the transport changed.

**What it does NOT permit:** a topic that answers as an employee, a topic that grants authority, or
any path where the platform decides who is speaking. `--as` stays refused for the Chair
(`test_the_chair_naming_itself_as_an_employee_is_refused`), and `emp:chair` stays rejected.

**Why it needs a record and not a comment.** Two dated records disagree, both the Chair's, and the
disagreement is load-bearing: it is the difference between a port and a third deviation.

---

## §2 The four buildable items, in the Chair's order

### T-1 · The authority-and-vacancy screen — *first, hours*

**Evidence:** `approvals.unreachable` 389 items (G2: 280 · G3: 107) against a G1 ceiling;
`slots.vacant` ×3; 10 `graph.unstaffed`; 5,098 of 5,831 dispatches refused in 24 h.

**What it shows:** one screen — `Holon · 389 can only reach you` — with the grade split, the three
vacant departments, and the authority ceiling. Every rate carries its `(n=…)`.

**What it offers:** `hr authority` and `hr hire` behind the existing two-tap confirm.

**Gate:** a fresh instance renders `0 can only reach you`; a fixture with a G2 queue renders the
split and the ceiling; the buttons reach the kernel verbs and nothing writes before the confirm.

**Why first:** it is the only item that changes the 389, and it is the one fact the Chair cannot see
from the current eight screens.

### T-2 · AD-001, then the topic model — *the reversal, then the plumbing*

**Evidence:** `self.pending: dict[int, dict]` keyed by chat id; `_nav_stack` same; **0** occurrences
of `message_thread_id` / `createForumTopic` in the adapter.

**What changes:** `pending` and `_nav_stack` become `dict[tuple[int, int], …]` (chat, topic);
`_send`/`_edit` take a thread; `deliver` gains a home; `poll_once` reads `message_thread_id`.

**Gate:** a confirm armed in topic A is not consumed by a message in topic B; a topic's `emp:<id>`
comes from the kernel mapping and a topic with no mapping renders the refusal, never a guess.

**Blocks:** T-3's surface.

### T-3 · The 240-line hermes port — *stdlib-only, adapters/, zero deps*

| component | hermes source | holon lines | note |
|---|---|---|---|
| thread → session key | `session.py:701-770`, `session_dm_threads.py` | ≈120 | the 70-line span is import-clean (verified) |
| per-session turn lease | `turn_lease.py` (179 L, `asyncio.Lock`) | **≈80 rewritten** | holon has **0** asyncio; `threading.Lock` + `Event.wait` |
| agent-selection rule | `profile_routing.py` (192 L) | **≈40** | against holon's `employees` + `departments.head_id` |

**Gate:** two concurrent turns in one topic do not interleave; a turn in topic A does not block
topic B; the lease times out fail-closed; `delegate_task` stays off (jcode precedent,
`install.py:38-39`).

**Law check:** laws 1 and 2 pass by construction (adapters/, stdlib only); **law 10 is the open
one** — hermes is stack B, so the port is a copy of *mechanism*, not an import of *runtime*, and
AD-001 is what makes that distinction reviewable.

### T-4 · The `--mode ro` answer worker — *after T-2/T-3*

**Evidence:** 6 reads-in-substance return rc=4 under `--mode ro` (`lifecycle list`, `census`,
`manifest list`, `variation list`, …); 93 MCP tools; **zero** time buckets.

**What it is:** a read-only, non-Chair-keyed worker under `adapters/` that queries the
non-mutating subset of `mcp.tools()` and answers from the kernel's own output.

**Gate:** the worker holds no Chair key; a mutating tool is unreachable from it; the 6 refused reads
either gain an honest read path or stay refused with a message naming why.

---

## §3 Explicitly not in this plan

| item | why |
|---|---|
| the trajectory screen | **kernel change first** — zero time buckets, no `--since`/`--until`. Scoping that is its own record. |
| "several agents at once" (hosted rooms) | ~3,800 L of hermes + a resident daemon; not what was asked |
| ACP anything | closed in §1.3 |
| `delegate_task` / sub-agents | agents outside the work graph; jcode's installer turns them off for exactly this |
| the 96-character list cap | still needs a device reading (D-T4, prior round) |
| bot split (D-T1) / BotFather rename (D-T3) | one operator action each, unchanged |

## §4 Order, and why

```
T-1 authority screen        (hours; changes the 389; needs no decision)
  └─> AD-001 ratified       (Chair; gates T-2)
        └─> T-2 topic model (the plumbing; gates everything conversational)
              └─> T-3 the 240-line port (the capability)
                    └─> T-4 the ro worker (the answers)
```

**Start at T-1.** It is the only row that changes a number the Chair can feel, it needs no ruling,
and it is the precondition for judging whether any of the rest is worth building.

## §5 The one-line version

The phone is 4% of the kernel and the kernel cannot drain its own queue; fix the queue's visibility
first, then make the phone a conversation, then make the conversation answer.

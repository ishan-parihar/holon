---
title: The community facilitator plane — one agentic operation instead of four lanes
date: 2026-11-16
status: proposed
description: "Re-proposes the Law of One community's agentic implementation as ONE steps-operation (free script gate → branch → agent body) on the kernel's existing step vocabulary, replacing the four per-lane wrappers, gates, schedulers and sent-markers with one state object, one decision, one door and one ledger. Supersedes the per-lane fix list as the plan of record; the measured gaps become its phases."
tags: [community, agentic, operations, steps, architecture, design]
refines: [2026-11-14-the-community-pulse-red-team.md, 2026-11-15-the-community-pulse-red-team-2.md]
---

# The community facilitator plane — one agentic operation instead of four lanes

**Status:** proposed. Nothing here is built. The "decisions requested" section is the ask.

**What this answers.** Two red-team passes measured the Law of One community's routines and found a
lane that has never completed a run, a lane that stopped firing three weeks ago, a notifier that
has never posted, and a quote lane that double-sends. This record does not re-list those defects: it
asks whether the *shape* that produced them is the thing to replace. It argues yes, and proposes the
replacement in the kernel's own vocabulary rather than a new subsystem.

## 1. The diagnosis: four lanes, one job

The community department runs four cadences. Two of them are not jobs at all, and the other two are
the same job at different times.

| Cadence | What it actually is | Agent needed? |
|---|---|---|
| Pulse (reactive reply) | read the room, compose one grounded message in the community's voice | **yes** |
| Curiosity spark (proactive theme) | read the room, compose one grounded message in the community's voice | **yes** — same job |
| Daily quotes | draw a line from a local corpus by `sha256(date+theme)` | no — deterministic |
| Calendar notifier | format the next calendar events as a digest | no — deterministic |

The pulse and the curiosity spark differ in exactly one input: whether a member's message triggered
the reading. Every other stage — read, ground, judge, draft, guard, send, record — is identical. The
decision record that created the spark (`LO-AD-004`) chose a separate lane for a defensible reason
(a second lane must not inherit the reactive fail-open posture), but the implementation carried that
separation all the way down into duplicated code, duplicated configuration and duplicated state.

That duplication is what the red-teams measured:

- **Two decision-model configurations, neither of them the kernel's.** Each gate carries its own
  endpoint table, its own credential file and its own model list, and the two lists disagree. The
  kernel meanwhile configures one classifier in `[classifier]` and documents the model the gates
  prefer as unusable on this account.
- **Four sent-markers, no shared answer.** `quote_sent.json`, the notifier's sent-state, the
  curiosity cap file and the served-ids set inside the pulse gate each answer a different fragment
  of "what has the community already seen". No one of them can answer it, which is why the quote
  lane double-sent while believing it was idempotent.
- **Three schedulers.** A kernel wake at one stage, a disabled kernel wake at another, a kernel
  recurrence that is disabled, and a systemd timer that owns the notifier. Ownership of a lane is not
  recorded anywhere, so it drifts.
- **The gate lives inside the agent run.** This is the expensive mistake. It makes a free decision
  cost a full agent session, and it makes the agent's own bootstrap and hand-back failures into the
  lane's failure. The measured consequence: **114 of 114 recorded community runs failed**, and the
  submit path (`EACCES` on the kernel CLI for the agent user) is upstream of every one of them.

The last point reframes the whole problem. A fail-open gate existed because a gate that crashed
inside an agent run could silently kill the community bot. Move the gate out of the run — make it a
free step the kernel executes — and that reason disappears. The posture collapses to one rule.

## 2. The target: one operation, three steps, one door

Express the facilitator as **one operation** whose declared steps are:

```
operation "the community facilitator cycle"        (dept: community-loo, lane: full)
  │
  ├─ 1. script   community_check.py   → free, no body, every cycle
  │       reads the state object, fetches only when the state is stale,
  │       asks ONE decision question (choice over a closed option set),
  │       writes the decision to the ledger, and emits a MANDATE (or NONE).
  │
  ├─ 2. branch_one  on "the script produced a mandate"
  │       no mandate → the operation ends here. No body, no tokens, no drift.
  │
  └─ 3. agent    the facilitator body
          reads the mandate, grounds it through the search CLI,
          drafts ONE message, sends it through the one door, files the outcome.
```

The kernel's step vocabulary already names this pattern, and names *why* it exists
(`holon/core/vocab.py`): a `branch_one` is the construct that lets an operation "run the free script
first, and wake a body only when the script came back empty". `_expand_step` creates a step's execute
stage when the node opens rather than when it is declared, precisely so a kernel-kind step can be
claimed by the script lane and a body only becomes claimable when the branch lets it through.

So the re-architecture is not a new subsystem. It is the deletion of four ad-hoc lanes in favour of
the primitive that was built for them.

### 2.1 The state object (the brain)

One document, one writer, owned by the department:

```
departments/community-loo/data/community_state.json
  last_read_at, last_message_id        # the read cursor
  stale_after_min                        # when a re-fetch is worth its cost
  candidates[]                           # unanswered member messages, with freshness
  themes_opened[]                        # what proactive already said, so it cannot repeat
  calendar_seen[]                        # what the notifier already digested
  last_action{}                          # kind → {at, ref} — the ONLY sent-marker
  missed_cycles                          # honesty counter: decisions that found nothing
```

Everything four files used to answer, answered once. The served-ids set, the curiosity cap, the
quote marker and the notifier marker all become reads of this object, and the agent no longer
re-derives "has this been answered?" by scanning the chat — a scan that could not see the bot's own
messages in the first place, which is why that logic had to be reconstructed from the ledger.

### 2.2 The decision (one question, the kernel's classifier)

Step 1 asks the kernel's own decision capability (`holon/capabilities/decisions.py`, configured in
`[classifier]`) a single **choice** question over a closed option set:

```
reply:<candidate_id> | open_theme | post_quote | notify_calendar | none
```

One call replaces four gates. It is cheaper, it is configurable in one place, and it removes the
duplicated endpoint/credential/model tables entirely.

The capability's own rule is what makes this safe: *a decision may only make the organization more
careful on its own; anything below `min_confidence` takes the safe default.* Here the safe default is
`none`, and a `none` is always correct for a community. A "yes" is not an authorization to post
either — it still has to clear the deterministic guard inside the door (isolation, voice register,
cooldown, strategy enum), exactly as today. The decision narrows; it never widens.

### 2.3 The body (one agent, one mandate)

The body receives the mandate as its brief — `reply to message X in topic Y`, or `open theme Z` —
not a shell transcript. It grounds through the search CLI (LO-AD-001), drafts one message, sends it
through `cli/loo`, and files one outcome row. Its acceptance is the rubric on the operation.

Because the mandate is data rather than a prompt assembled by a wrapper, the wrapper scripts
disappear, and with them the whole class of drift they caused (template ↔ gate ↔ prompt disagreement,
`sed`-injected timestamps, "STOP:" orders embedded in shell `echo` lines).

### 2.4 The door and the ledger (unchanged, and that is the point)

`cli/loo` stays the only sender: the isolation guard, the voice check, the cooldown, the strategy
enum and the audit row are applied inside it and cannot be bypassed by a caller. The outcomes ledger
becomes the single record: every read, every decision with its probability, every mandate, every
send, every refusal and every skip, one row per cycle with the cycle id. The per-gate audit logs
become redundant and fold into it.

## 3. The failure posture, unified

| Concern | Per-lane today | Under one plane |
|---|---|---|
| Decision error | pulse fail-open, curiosity fail-closed | **fail-closed + ledger row**, universally: an unusable classifier means "no action", which is always safe |
| Agent failure | run marked failed, task stuck at its stage | the body's stage fails and returns to the pool; the next cycle re-decides from the state, and a send that did not happen is simply not in `last_action` |
| Duplicate | four markers, three of them wrong | one `last_action`, checked inside the door |
| Missed cycle | invisible; the heartbeat stays green | `missed_cycles` is a first-class counter, and the retro stage reads it |
| Cost runaway | an agent run per cadence | no agent run at all unless the free step found something |

The one genuine loss is the fail-open guarantee for reactive replies. It is a deliberate trade: with
the gate outside the run, a crashed gate costs a cycle, not a bot. A dead bot was the failure that
posture existed to prevent.

## 4. Invariants this must keep

**Department law.** LO-AD-001 grounding through the search CLI; LO-AD-002 voice discipline and
originality; LO-AD-003 the CLI enforcement layer (the door is not bypassable); LO-AD-004 one
proactive theme a day, no replies, a missed theme acceptable and an over-triggered one not;
LO-RG-004/005/006/007/008/009/056–062 — in particular RG-060 (a proactive fire must be
self-sufficient) and RG-062 (a crashed gate must still log).

**Kernel law.** Stdlib only under `holon/`; no harness named under `holon/`; one writer per database
(the state object is the department's, the work graph is the kernel's); status changes through
`Work._set`; enumerations from `vocab.py`; schemas by new migration; tests first for anything
touching the graph, the contract, security or drivers.

**New invariant, stated once:** *one community-visible action per cycle.* The agent may send at most
one message per run, and the free step may produce at most one mandate. This is the single bound
that replaces the per-lane cadence arithmetic.

## 5. What is deleted, what stays

**Deleted:** the two gated wrapper scripts and the ungated one; both gate modules (their logic moves
into one checker); four sent-markers; the disabled kernel wakes; the systemd notifier timer (the
notifier becomes a step outcome, not a service).

**Stays:** `cli/loo`; `loo_paths` and the env loader; the Law of One skill tree (the grounding
corpus); the department, its employees and its authority; the outcomes ledger (promoted to the single
record); the doctor/smoke checks (repointed at the new entry point).

**New:** one checker library, one state object, one operation declaration, one event pattern
(`event:community:*`) if a future runtime ever needs to fire the plane without a cron.

## 6. What the measured gaps become

The red-team findings do not survive as a fix list; they become phases, because several of them are
symptoms of the shape being replaced.

| Finding | Under this plan |
|---|---|
| Runner hand-back `EACCES` (114/114 runs failed) | Phase 0 — upstream of everything; the body cannot file an outcome until the agent user can reach the kernel CLI |
| Curiosity has no schedule | Phase 1 — it stops being a lane and becomes an option in the one decision |
| Notifier never posts (keyring) | Phase 2 — deterministic step, no agent; its secret is the only operator input |
| Quote double-sends | Phase 2 — folded into the state object's `last_action`; the lane stops existing |
| Two decision-model configs | Phase 1 — deleted; the kernel's `[classifier]` is the only one |
| Three schedulers | Phase 1 — one operation, one schedule; the timers are retired |
| Heartbeat green while 100% of runs fail | Phase 3 — health reads run outcomes and `missed_cycles`, not the tick |

## 7. Decisions requested

1. **Approve the shape**: one steps-operation for the community facilitator, replacing the four
   lanes, with the kernel's own `script → branch_one → agent` pattern.
2. **Approve the trade**: reactive fail-open is retired; the universal posture is fail-closed with an
   audit row. A crashed checker costs a cycle, not the bot.
3. **Approve the state object as the single sent-marker**, and the retirement of the three others.
4. **Approve that quotes and the calendar digest are not agentic** — they become deterministic
   steps, which is a reduction in the agent's surface and therefore in its cost and its risk.
5. **Note the sequencing**: Phase 0 (the runner hand-back) is a kernel-side fix and is a
   precondition for every later phase; no lane work should be scheduled before it lands.

## 8. Consequences

**Easier.** One thing to operate instead of four. One config surface. One ledger that can answer
"what did the community see" without archaeology. A free step that means a quiet day costs nothing.
The agent runs only when it has something to say, which is the efficacy property the per-lane design
could not buy at any cadence.

**Harder.** A single plane is a single point of failure, so the state object's writer discipline and
the checker's logging carry more weight than any one lane's did. A quiet community now produces a
visible stream of `none` decisions rather than silence, and that stream has to be read as health
rather than noise. The one-action-per-cycle bound is a real constraint on a busy day: two openings
in one window means one is served now and the other next cycle, which is the correct behaviour for a
sacred space and must be stated to the operator as such rather than discovered.

**Generalizes.** The same three-step shape fits any department routine that is "read a world, decide
cheaply, occasionally wake a body": the career pipeline's scan, the opportunity recon cycle, the
freelance inbox. The community plane is the first instance of the pattern, not a special case of it.

## 9. Out of scope

The Law of One grounding corpus and the voice rules (owned by the department's skills, unchanged);
the Telegram surface and its credentials; the decision-model account and its credit; anything in the
operator's production venture runtime, which is a separate stack and shares only vocabulary with this
one.
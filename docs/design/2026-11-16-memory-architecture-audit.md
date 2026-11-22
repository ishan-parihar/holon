---
title: Memory architecture audit — reachability, decay and the parallel-agent write path
date: 2026-11-16
status: proposed
tags: [memory, architecture, concurrency, ranking, retention, audit]
---

# Memory architecture audit — reachability, decay and the parallel-agent write path

**What this audits:** whether `memory.db` is optimal and *operationalizable* for production-grade
workloads — many parallel agents running routines and automations — rather than for a single
operator reading it.

**Load assumed:** multiple concurrent agents, each running scheduled or triggered work, each
building a context bundle at dispatch and consolidating a result at submit, indefinitely.

**Coverage:** every number below was measured read-only on the live instance
(`capabilities/memory/memory.db` opened `immutable=1`, `holon_status`, `holon_tasks`) or read from
this checkout. Near-duplicate measurement was a brute-force pairwise pass over every live item
(577,814 pairs). No write was made to the instance. Single pass, not cross-checked.

---

## 1. What memory is actually for

Five jobs, and they fail differently. Naming them separately is the point of this record, because
the current design does four of them well and the fifth — *selection* — not at all.

| Job | Question it answers | Current mechanism |
|---|---|---|
| **Record** | what happened? | `consolidate` — deterministic, no LLM, every stage |
| **Converge** | is this already known? | fingerprint + Jaccard ≥ 0.85 near-duplicate supersession |
| **Select** | what should this agent see? | `live_items` (pinned/uses order) + `search` (bm25) |
| **Recall** | what did we learn that is relevant? | the context bundle + `holon recall` |
| **Decay** | what is no longer true? | **nothing** |

The audit's conclusion in one line: **the AOS built a good immune system for memory *content* and no
mechanism at all for memory *reachability*.**

---

## 2. Lenses applied

1. **Feedback control loop** — *causality-and-dynamics/cybernetics.*
   Move: write the four links and the delay, then ask what doubles if the gain doubles. Applied in
   M1: ranking by `uses DESC` while selection is the only thing that increments `uses` is a
   positive feedback loop with no decay term, and its measured consequence is a hard lock.
2. **Requisite variety (Ashby)** — *causality-and-dynamics/cybernetics.*
   Move: list the states memory can be in and name the response slot for each. Applied in M2 and
   M3: memory cannot represent "unread", "expired", or "never recalled" — so no mechanism can
   respond to them.
3. **Variation, Selection, Retention** — *causality-and-dynamics/evolutionary-frameworks.*
   Move: name what varies, what is selected, by whom, by what fitness function, what is retained.
   Applied in M1 and M9: memory *is* the retention organ, and its selection function is popularity,
   which is the one fitness function that guarantees the incumbent wins.

**Falsifier for this selection:** if a single mechanism already decays, de-staleifies or
redistributes memory reach, the framing is wrong. I searched for one (`review_by`, supersession,
promotion) and found the first is declared but never populated, the second only fires on
near-duplicates, and the third only widens scope without ever re-ranking.

---

## 3. The architecture as built

### 3.1 Storage and concurrency

| Property | Value | Assessment |
|---|---|---|
| Engine | SQLite, WAL, `busy_timeout=15000`, `BEGIN IMMEDIATE` for every write | sound |
| Writers | one process (`capabilities/memory.py` is the only writer of `memory.db`) | sound, law 3 |
| Agent access | the broker: `cli.main` in-process, **one request at a time**, 60 s connection timeout | **the ceiling** (M5) |
| Size today | 2.3 MB, 1,706 items, 167 episodes, 617 context logs | small |
| Growth | 124–352 items/day; 8–70 episodes/day; 2–66 bundles/day | **~20k items/year** |

### 3.2 The two paths a run takes

```
DISPATCH                          SUBMIT
  compile_context()                 work.submit_*()        ← result committed FIRST
    live_items(limit 25)            _consolidate()         ← memory write, UNGUARDED
    search(bm25, limit 10)            add_item × N             (each: write_txn + FTS search)
    search_episodes(limit 5)          promote_recurring
    search(bm25, limit 6, ALL scopes)
    mark_used()      ← UNGUARDED write
    log_context()    ← write
```

The ordering is right — the result lands before the lesson, so a memory failure costs the lesson and
not the work. **But neither memory write is error-isolated**, and both sit on a path whose failure
is visible to an agent as a failed command (M4).

### 3.3 What reaches an agent

Per stage, the bundle renders at most:

| Section | Source | Limit |
|---|---|---|
| Constraints / decisions / preferences | `live_items(scopes, kinds=STEERING, pinned, limit=25)` | **25**, ordered `pinned DESC, uses DESC, valid_from DESC` |
| Relevant memory | `search(title + intent, scopes, limit=10)` | 10, bm25 |
| Possibly relevant (other projects) | `search(title + intent, limit=6)` **unscoped** | 6, bm25 |
| Earlier runs | `episodes(task_id, limit=5)` | 5 |

So the **steering channel — the section an agent is told to "follow these" — is capped at 25 items
whose membership is decided by accumulated popularity.**

---

## 4. Findings

### M1 — The steering channel is capacity-locked, and the lock is self-reinforcing. (confirmed)

**The measurement.** `dept:executive` holds 1,025 live items, of which **268 are steering**
(constraint/decision/preference). `live_items` renders 25. The 25th item by
`(pinned DESC, uses DESC, valid_from DESC)` has **150 uses**. Any item below it — including every
item written today, which starts at `uses = 0` — cannot enter the section an agent is instructed to
obey.

| Scope | live items | steering | renderable | cutoff (uses) |
|---|---|---|---|---|
| `dept:executive` | 1,025 | 268 | **25** | **150** |
| `dept:tools` | 206 | 60 | **25** | — |
| all scopes | 1,694 | 385 | 25 per scope union | — |

**Why this compounds.** Selection is the only thing that increments `uses` (`mark_used` runs on
`b.used_items`). So rendering an item makes it more likely to be rendered again, and never
rendering it guarantees it stays out. This is a textbook positive feedback loop with no decay term:
the ranking variable is the loop's own output. The result is a **memory monoculture** — the
executive's brief is the same 25 constraints it was a month ago, and 243 steering items are
structurally mute.

**Second-order effect.** `mark_used` therefore also inflates the one counter the system would use to
decide what is valuable. The metric and the policy are the same variable.

### M2 — Memory cannot represent "expired", and the field that would say so is never populated. (confirmed)

`items.review_by` exists. **0 of 1,706 rows carry it.** Nothing writes it (`add_item` takes the
parameter, no caller passes it). So no item can age out, and no mechanism can ask "is this still
true?"

The only expiry that exists is supersession by near-duplicate (M6) and `retire_artifacts`. A
`fact` recorded in October about a service that was decommissioned in November is still live and
still eligible for selection, forever.

### M3 — The recall sensor is declared, and it measures almost nothing. (confirmed)

`log_recall`'s docstring states its purpose: "every recall records what it found, so cross-domain
recall misses become measurable — a stretch of zero-hit recalls is the trigger to revisit ranking."

**`recall_log` holds 3 rows. `context_log` holds 617.** `compile_context` — the path that performs
every real recall — never calls `log_recall`; only the `holon recall` CLI command does. So the one
sensor that would reveal a ranking defect is wired to the manual door and not to the automatic one.
This is the same class as F1 in the self-healing audit: a sensor whose actuator never fires.

### M4 — Both memory writes sit on the critical path with no error isolation. (confirmed)

- `compile_context` ends with `memory.mark_used(...)` and `memory.log_context(...)` — unguarded.
- `Kernel.submit` ends with `out["memory"] = self._consolidate(...)` — unguarded.

A memory failure at dispatch fails the *bundle*, so the stage cannot start. A memory failure at
submit returns an error to the agent for **work the kernel has already accepted** (`work.submit_*`
has already committed), which reads to the agent as "my result was rejected" and invites a retry of
a submission that already landed.

For an autonomous instance — the Chair's stated operating model — this is the highest-severity item
in the record. A memory problem must never be able to stop work.

### M5 — Every agent memory operation serializes through one broker loop. (confirmed)

`serve_broker` handles one connection at a time, by design ("`cli.main` swaps `sys.stdout`;
requests take milliseconds"). Requests do take milliseconds when they are a `msg send`. A
`recall` is an FTS join across items, episodes, skills, playbooks and gold, and it is the same door.

So for N parallel agents, the memory door is a **single-lane queue**, and the widest request
determines everyone's latency. The database is not the bottleneck (WAL, 15 s timeout, one writer);
the door in front of it is.

### M6 — Deduplication works, and that makes the reachability problem invisible. (confirmed)

Brute force over every live item, every pair within a scope (577,814 pairs):

| Check | Result |
|---|---|
| pairs at Jaccard ≥ 0.85 (the supersession threshold) that are both live | **1** |
| normalized-content groups with more than one live item | 4 groups (8 items, all cross-scope) |

The convergent-memory design is doing its job: memory is not accreting duplicates. **Which is
exactly why the growth in item count is not the problem, and why nobody noticed the reachability
ceiling** — the store looks healthy while its usable surface stays fixed.

### M7 — The read side of the scope fence is open. (confirmed)

The fence is real and it is *write-side*: an employee may write only their own `emp:` scope, their
own department's `dept:` scope, a `class:` scope their department performs, and a project scope
their department owns; steering kinds reach shared scopes only through consolidation or the Chair.

The **read** side has no such rule. The bundle's cross-project section is
`memory.search(text, limit=6)` with **no scope filter** — any live item, any kind, including
another department's `constraint` and `decision`. It is rendered under "Possibly relevant (other
projects)", which does not mark it as another department's binding law.

So the organisation's write-side isolation is not matched by a read-side one. Whether that is
intended is a Chair question, not a defect I can settle — but it is undecided, and it is the kind of
thing that becomes a problem the first time one department's constraint steers another's work.

### M8 — When the context budget binds, memory is the first thing cut. (confirmed)

This is the dispatch-time twin of M1, and it is the strongest evidence in the record that memory
reachability — not memory size — is the binding constraint.

`context_log` records, per compiled bundle, the character count, the budget, the sections kept and
what was degraded. **216 of 618 bundles (35%) are degraded.** The breakdown by section:

| Degradation | Bundles | Share of all 618 |
|---|---|---|
| `Relevant memory` **truncated** | **134** | **22%** |
| budget exhausted before `Precedent: what the organization already learned` | **176** | **28%** |
| budget exhausted before `Relevant memory` (absent entirely) | 19 | 3% |
| `Constraints, decisions, preferences` truncated or never reached | 19 | 3% |
| `Possibly relevant (other projects)` truncated | 9 | 1% |

The budget itself is 24,000 characters and the mean bundle is 12,978 — so **the budget is not
generally tight; it binds in 190 of 618 bundles (31%), and 189 of those 190 are degraded.** In other
words: when the budget binds, it binds on memory.

The mechanism is section order. The recall family is rendered sixth, after stage material (approved
plan, gold standard and its trajectory, capabilities, conversation, sibling work), so by the time it
is reached the remaining budget is often smaller than the section it must render. And the guard that
protects it is a *presence* guard, not a *content* guard:

```python
if floor and remaining <= floor and not title.startswith(RECALL_TITLES + PROTECTED_TITLES):
    b.degraded.append(f"reserved for recall before '{title}'")   # a NON-recall section is skipped
    continue
if len(block) > remaining:
    block = block[: remaining - 40] + "\n…[truncated to fit budget]\n"   # a recall section is CUT
```

So the 3,600-character floor guarantees that memory is *not skipped*; it does not guarantee that
memory is *whole*. The result measured above: in 134 dispatches the agent received a memory section
cut mid-content — which is worse than a shorter complete one, because half a constraint reads as a
whole one.

`Precedent` is the worst case because it is last in the recall family: 176 bundles exhausted the
budget before reaching it, so the section that exists specifically to carry "what the organization
already learned" is the one that most often renders nothing.

> **Observed in passing, different subsystem:** 6 bundles report `knowledge bases unavailable:
> holon/vendor/genome.py does not match its pinned checksum; re-vendor the release`. That is an
> integrity defect with a memory-shaped symptom (degraded context), and it is not this record's to
> close — but it is evidence that a vendored-checksum failure reaches the bundle.

### M9 — Promotion widens scope and never narrows it. (confirmed)

`promote_recurring` lifts a lesson that recurs in ≥ `promotion_threshold` (2) sibling scopes into the
department, and again into `org`. There is no reverse edge: nothing demotes an org-scope lesson that
stops recurring, and no `review_by` is set on promotion. Combined with M2, `org` is a one-way valve.

`org` currently holds 0 items, so this has not bitten yet — but it is the mechanism that will fill
the one scope every agent reads.

### M10 — Memory's own logs have no retention. (confirmed)

`gc` collects run directories, messages and dispatches. It does not know about `episodes`,
`recall_log`, or `context_log` — all three of which grow monotonically with every run. At the
measured rate, `episodes` adds ~1,500 rows/month and `context_log` ~600.

These are small rows and not an urgent storage problem. They are the *same shape* as F1 in the
self-healing audit — an unbounded log with no collection policy — and they will be a problem at the
same scale that makes M1 matter.

### M11 — Every write pays for a search while holding the write lock. (confirmed)

`add_item` opens `BEGIN IMMEDIATE`, then calls `_nearest`, which runs an FTS search, then inserts.
For a run with ten learnings, `consolidate` performs ten separate write transactions, each holding
the single write lock across a search. Under N parallel consolidations this is the only real
contention in the system, and it grows with both N and corpus size.

The fix is not architectural — batch the adds into one transaction, or do the near-duplicate search
before taking the lock — but it is the thing that will present as "the instance is slow" before
anything else does.

---

## 5. What is genuinely strong — do not flatten these

- **Convergent memory is real.** One near-duplicate in 577,814 pairs is an excellent number, and it
  comes from a simple, deterministic rule rather than a model.
- **Deterministic consolidation.** No LLM in the write path: `terrain`/`learnings`/`decisions`/
  `blockers` become items by rule, so memory cannot hallucinate and costs nothing to write.
- **Single writer plus WAL.** The one-writer law is what makes the concurrency story tractable at all.
- **The scope fence.** Write-side isolation between employees, departments and the Chair is precise
  and enforced at the CLI seam, with the steering-kind rule stated in one place.
- **The recall floor.** `recall_floor_chars` (3,600 live) reserves budget so large stage material
  cannot crowd memory out of the brief — the section a run most needs is the one protected from
  truncation.
- **Promotion ladder.** emp → dept → org with a Jaccard threshold is the right shape for collective
  intelligence, and it is measurable.
- **`uses` and `mark_used`.** The instrumentation exists and is live on 354 items. The problem in M1
  is the *ranking*, not the absence of signal.

---

## 6. Target architecture — five subsystems, each with an owner and a metric

The recommendation is not "improve recall". It is to make each of the five jobs in §1 a named
subsystem with its own sensor, its own bound, and its own counter-metric — because a job without a
bound is a job that silently degrades.

| Subsystem | Owns | Bound | Metric | Counter-metric |
|---|---|---|---|---|
| **Intake** | record every stage's learnings | one transaction per run (M10) | items per run | duplicate rate (must stay ≈ 0) |
| **Convergence** | dedup and supersede | Jaccard threshold | near-dup pairs live | items wrongly superseded |
| **Selection** | what reaches a brief | **the reachability budget** (§7) | fraction of live memory reachable in 90 days | items surfaced that were ignored |
| **Recall** | the bundle and the joined answer | recall floor, per-section caps | zero-hit recall rate (M3) | bundle size |
| **Decay** | expiry, demotion, promotion | `review_by` + a demotion pass | items past review and still live | items retired that were still true |

**Decay is the missing subsystem, and it is the one that makes autonomous operation safe.** An
autonomous instance cannot rely on a human noticing that a constraint is obsolete; it needs a
mechanism that ages memory out on a declared schedule and demotes rather than deletes.

---

## 7. The reachability budget (the load-bearing proposal)

The current design answers "what should this agent see?" with a fixed 25 and a popularity sort. The
proposal is to answer it with an explicit **allocation of slots**, the same way the context bundle
already allocates a character floor to recall.

Per stage, the steering section becomes a small portfolio instead of a single ranked list:

| Slot group | Allocation | Selection rule |
|---|---|---|
| **Pinned / ratified** | fixed | pinned items, then `constraint`/`decision` from the task's own scope |
| **Task-relevant** | the majority | bm25 against title + intent + task_class (not popularity) |
| **Recently changed** | a minority | `valid_from DESC` within the scope |
| **Never surfaced (novelty)** | **at least one slot** | items with `uses = 0`, oldest first |

The novelty slot is the whole point. It is the exploration term that keeps the loop from locking,
and it is exactly the immune/plasticity duality applied one layer down: the incumbent 25 are
defended, and one slot is always spent on something that has never been tried. **Without it, any
ranking that reads `uses` will converge to a monoculture; with it, every memory item is guaranteed
eventually to be seen at least once.**

That guarantee is what makes the fitness question from the previous record answerable: an item that
has been surfaced and ignored is evidence; an item that was never surfaced is not.

---

## 8. Autonomous operation — what the Chair sets up, what the system does

The Chair's constraint, recorded in the companion record, is the constitution for this section:

> The system operates autonomously on its routines and automations. The Chair architects —
> departments, profiles, budgets — and otherwise does not operate it.

That draws a line, and the line is a list rather than a feeling:

| The Chair sets (once) | The system does (always) |
|---|---|
| scopes and their owners | record, converge, select, recall, decay within them |
| `promotion_threshold`, `review_by` windows | promote and demote on those thresholds |
| the reachability budget's slot allocation | spend it, and report what it surfaced |
| the retention windows | collect, quarantine, and log every collection |
| which classes may auto-archive | archive, tombstone, and keep reversible |
| the counter-metric bounds | stop and escalate when one is breached |

And the test any new mechanism must pass before it is allowed to run unattended — four conditions,
all of which the kernel already has machinery for:

1. **Reversible.** A quarantine or a tombstone, never an unlink. (`keys gc` is the model.)
2. **Logged.** A hash-chained event naming the actor, the subject and the reason.
3. **Bounded.** A declared cap, defaulting to the file's existing `0 = no cap` convention.
4. **Observable.** A doctor check that fails when the mechanism stops running — because a loop that
   silently stops is the one failure no other sensor can see.

Memory currently passes (2) and can pass (3) and (4). It **fails (1)** for every decay action it
does not have, and it fails the spirit of all four for the M4 path, where a memory fault can stop
work.

---

## 9. Gap list

Each gap: what exists today · the mechanism that keeps it open · the least change that closes it ·
one guard · what is deliberately not built. Nothing below was implemented.

### Closable here

**M-1 — Isolate memory writes from both critical paths.** Today: `mark_used`/`log_context` in
`compile_context` and `_consolidate` in `submit` are unguarded (M4). Mechanism: no error boundary.
Least change: wrap both in `try/except`, write the failure as a `settings`-recorded counter plus an
event, and return `{"memory": {"error": …}}` so the stage proceeds.
Guard: a test that patches `Memory.add_item` to raise, submits a valid result, and asserts the work
is `done` and the memory error is recorded.
*Not built:* retrying the write. A failed consolidation is a lost lesson; retrying it inside submit
rejoins the failure to the result.

**M-2 — Log recall from the bundle, not only from the CLI.** Today: `recall_log` has 3 rows against
617 bundles (M3). Mechanism: `compile_context` does not call `log_recall`.
Least change: one `log_recall` call beside the existing `log_context`, with item/episode/skill counts
and a `source` column distinguishing bundle from CLI.
Guard: compile a bundle in a test and assert one `recall_log` row exists with the right counts.
*Not built:* alerting on the zero-hit rate. First collect for two weeks; a threshold set before
there is data is a guess.

**M-3 — Batch the write path.** Today: one `BEGIN IMMEDIATE` plus one FTS search per item (M10).
Mechanism: `add_item` is transaction-per-item.
Least change: add `add_items(list)` that opens one transaction and does the near-duplicate search
once per item inside it, with `consolidate` calling it once.
Guard: a test asserting N learnings produce one write transaction (count via a trace callback or a
`BEGIN`/`COMMIT` counter).
*Not built:* moving the search outside the lock. That trades a slower write for a correctness window
where two agents can both decide they are creating the same item.

**M-4 — Retention for memory's own logs.** Today: `gc` ignores `episodes`, `recall_log`,
`context_log` (M9). Mechanism: `gc.plan` reads three windows and no others.
Least change: add `[retention] episodes_days`, `recall_log_days`, `context_log_days`, defaulting to
`0 = keep`.
Guard: `holon gc` on a fixture with an old episode lists it under `plan` and leaves it under
`--dry-run`.
*Not built:* deleting episodes. They are the "earlier runs of this work" section; a window is a
Chair number, not an engineering default.

**M-8 — Give each memory section its own reserved slice, and render the family first.** Today: the
recall family is rendered sixth and shares one 3,600-character floor, so a binding budget truncates
`Relevant memory` in 134 of 618 bundles and never reaches `Precedent` in 176 (M8). Mechanism: a
single shared floor plus a section order that puts memory last.
Least change: (a) render the recall family before stage material, or (b) give each recall title its
own reserved slice so a truncated section cannot be cut below its floor.
Guard: a test with a budget that binds asserts that `Relevant memory` is complete and `Precedent` is
present, and that the *stage* material is what was truncated.
*Not built:* raising `budget_chars`. The mean bundle is 12,978 of 24,000 — the budget is not
generally tight, and raising it would hide an ordering defect.

### Chair-gated

**M-5 — The reachability budget.** The slot allocation in §7, including whether the novelty slot is
one item or a fraction. This is the single change that decides whether memory scales, and it is a
policy: how much of an agent's attention goes to what it already believes.
**Nothing to build until the allocation is named — the selection code is small, the policy is not.**

**M-6 — Read-side isolation.** Should the cross-project section be allowed to surface another
department's `constraint` and `decision` (M7)? Options: (a) exclude steering kinds from unscoped
search; (b) include them but label the owning department; (c) leave as is.
**This is a governance question, not a defect.** It becomes urgent the first time a department's
private constraint steers another department's work.

**M-7 — The decay window.** How long a `fact` or `open_question` may live without review before it
is demoted, and whether demotion is a `review_by` expiry or a use-count threshold. `review_by` is
the honest field (M2); the number is a judgment about how fast this organisation's world moves.

### Do not build

- **An LLM-written consolidation.** The determinism is the reason memory cannot hallucinate.
- **A second ranking model.** The novelty slot plus bm25 is enough; a learned ranker would need
  training data the instance does not have, and would make the fitness question unanswerable.
- **A vector index.** 1,700 items is 2.3 MB. FTS5 with bm25 is correct at this scale, and a
  second index is a second thing to keep true.

---

## 10. Size and sequence

| Unit | Files / surfaces touched | Size | Signal it worked |
|---|---|---|---|
| M-1 error isolation | `capabilities/context.py`, `execution/service.py` | S | a raising `add_item` does not stop a submit |
| M-2 recall logging | `capabilities/context.py`, one migration | S | `recall_log` rows ≈ `context_log` rows |
| M-3 batched writes | `capabilities/memory.py` | M | N learnings → 1 transaction |
| M-4 log retention | `integrity/gc.py`, `docs/BYLAWS.md` §6 | S | `gc plan` lists old episodes |
| M-8 section reservations | `capabilities/context.py` | S | a binding budget truncates stage material, not memory |
| M-5 reachability budget | `capabilities/context.py` | M | every live item is surfaced within N days |
| M-6 read isolation | `capabilities/context.py` | S | unscoped search excludes steering kinds (or labels them) |
| M-7 decay window | `capabilities/memory.py`, `integrity/gc.py` | M | `review_by` populated at write; past-due items demoted |

**Shortest chain to the whole thing live:** M-1 (memory can no longer stop work) → M-2 (the sensor
exists) → M-8 (memory is whole when it does render) → M-5 (the policy spends it) → M-7 (memory
ages) → M-3, M-4, M-6.

M-1 is first because it is the one that protects an autonomous instance: until memory is
off the critical path, every other improvement here is being done on a system where a memory bug is
an outage.

---

## 11. Falsifiers

1. **The framing is wrong** if one mechanism already decays, de-staleifies or redistributes reach.
   I looked for one and found `review_by` unpopulated (0/1,706), supersession firing only on
   near-duplicates (1 pair in 577,814), and promotion widening scope without ever re-ranking.
2. **M1's severity is wrong** if the 25-item steering section is not the section agents actually
   follow. Test: read a sample of bundles and check whether the rendered constraints are the same 25
   across unrelated executive tasks. If they differ, bm25 is doing more work than I think and M1 is
   a ceiling rather than a lock.
3. **The novelty slot is unnecessary** if the 1,352 never-used items are never-used because they are
   worthless rather than because they are unreachable. Test: force-surface 20 of them in a dry run
   and have a verifier judge how many were irrelevant. If most were worthless, the answer is
   pruning, not a novelty slot.
4. **M5 is not the real ceiling** if measured broker latency stays low with many concurrent
   requests. Test: fire N parallel `recall` calls and measure the p95 wait. I inferred serialization
   from the code; I did not measure it under load.
5. **M4's severity is wrong** if `submit` failures are already retried safely by the agent.
   Test: force a memory error in a submit and observe whether the agent retries and what the second
   attempt returns.

---

## 12. Not checked

- The instance's capability trees and their own memory usage.
- Load behaviour: no concurrent benchmark was run, so M5 and M10 are code-read findings, not
  measured latency.
- The `episodes` content quality — 167 rows were counted, not read.
- `skills.py` and `playbooks.py` ranking, except where the bundle calls them.
- Why `Precedent` is starved before `Relevant memory` when both are in the same family — the
  ordering is read from `compile_context`, but the per-section character cost was not measured.
- Anything about the B-side program.
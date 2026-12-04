---
status: executed
date: 2026-11-14
---

# Ponytail audit: the approval system of the Holon-AOS — 2026-11-14

**What this repo does:** Holon is the agentic operating system that runs the organization —
a kernel that owns the work graph, the departments, the drivers, the reach, the smoke gate and
the bound invariants. The approval system is the part that decides *who signs off* on a plan
before it runs: one approve stage per work item, one authority table (who may approve up to
which grade), one chain (the department head → the CEO → the Chair), and a holdout that
re-judges a sample of employee approvals.

**The load assumed:** one operator, ~30 agent bodies, ~60 works a day, one heartbeat every two
minutes. The question is not scale — it is why the operator is asked to approve work the
departments should sign off themselves.

**Evidence:** single-pass, hand-verified against the live instance (`work.db` opened read-only,
the code read at `holon/execution/org.py` and `service.py`, the authority table read live).
The working tree has the parallel agent's in-flight edits (5 dirty files); the findings cite
the committed revision `bbb41a8` unless a live row is named. No parallel reviewer.

## The map (the approval system's parts)

| Part | Owns | Where it lives |
|---|---|---|
| The approve stage | one task per work item at grade | `tasks` (`stage='approve'`), `service.decide/approve` |
| The authority table | who may approve which task class up to which grade | the `authority` table (rows: `chair/*=4`, the CEO `emp_…/*=1`) |
| The chain | the lowest authority whose ceiling covers the grade; nobody approves their own plan | `org.resolve_approver` |
| The policy | the per-department autonomy numbers (the sample rate, the promotion, the widening) | `autonomy.py`'s presets (`supervised` live), `org.policy(dept)` |
| The holdout | a sample of employee approvals re-judged by the Chair | `org.should_sample` → the `audit_samples` table |
| The Chair's key | the operator's direct acts (bypass) | `security.chair_key`, the `chair` role |

**The surface counts:** 1 approve stage kind, 3 grades of approver (the head, the CEO, the
Chair), 1 policy table, 1 holdout table, 82 decided approvals all-time, **1 pending**, **0
holdout samples**, **0 authority rows for the 7 department heads**.

## The findings

### Must fix

1. **The department heads have no authority, so every approval escalates to the CEO or you**
   (`authority` table: only `chair/*=4` and the CEO `emp_01M5DYT…/*=1`; `org.py:322`
   `authority_of` returns **-1** for a missing row)
   - **What this is:** the chain asks the department head first, but only if their authority
     covers the grade. A missing authority row reads as "no authority", which is -1.
   - **Problem:** the seven heads (Tess, Rook, CAR-lead, FRE-lead, OPP-lead, ARC-lead, Iris)
     have no row, so `-1 >= grade` is never true and the chain falls through to the CEO (Ava)
     and then to the Chair (you). The `loo-events-notify` operation's approver is Ava or you —
     never the LoO Lead. That is the approval request you are seeing.
   - **Fix:** the Chair sets each head's ceiling once — `set_authority(approver, "*", 2, …)` —
     and the departments sign their own grade-1/2 work. The kernel's own earned-authority loop
     does this for employees; the heads are simply never given their starting row.
   - **If we skip it:** every department's operations, plans and widenings land on your desk,
     and the departments never learn to judge their own work.

2. **The CLI has no surface to set an authority** (`holon emp` offers `list|show|card` only;
   `holon hr` offers `hire|reassign|fire|set-driver|pause|activate|review|key`)
   - **What this is:** the one write path (`set_authority`) exists in the kernel and is called
     by the earned-authority loop; no command exposes it to the Chair.
   - **Problem:** finding 1 cannot be fixed from the CLI — the operator must drop to Python or
     file a task. The authority is the approval system's only policy store, and its only editor
     is unreachable.
   - **Fix:** one subcommand (`holon hr authority <emp> <grade> --reason …`) that calls
     `set_authority` through the same gate the kernel uses (a widening above the cap goes to the
     approver the policy names). ~30 lines, the CLI already routes through `org`.
   - **If we skip it:** the authority table stays a two-row table forever, and finding 1 recurs
     for every new department.

### Should fix

3. **The approval request does not name the approver** (`operation add`'s output: "the
   operation goes to its approver"; `service.approve`'s note)
   - **What this is:** the CLI prints the routing rule, not the route.
   - **Problem:** a reader (you) cannot tell "an agent approves this" from "you approve this"
     — which is exactly the confusion that produced the question. The `approve` task's
     `approver` column has the answer; nothing prints it.
   - **Fix:** the `operation add`/`plan`/`task add` output gains one line: `approver: emp:…
     (Name)` from `resolve_approver`, and `holon operation list` shows a `pending <approver>`
     column. The data is already in the row.
   - **If we skip it:** every new operation reads as a request to the operator, and the
     operator approves things the departments should.

4. **A pending approval's age is unchecked** (the `approve` stages: 82 done, 7 cancelled, **1
   ready since 01:37** — 5.5 hours; the doctor's `graph.stuck` covers blocked *works*, not
   *approvals*)
   - **What this is:** an approval that nobody picks up is invisible to the health checks.
   - **Problem:** the work behind it is stalled, the requester waits, and the only signal is a
     number in `holon status`. The holdout's purpose (a sample re-judged) cannot run on an
     approval nobody decides.
   - **Fix:** a doctor check: an `approve` stage `ready` for more than N hours is a finding,
     naming the approver and the age. ~10 lines in `doctor.py`, beside `graph.approver`.
   - **If we skip it:** approvals rot silently, and the departments' work waits on a human who
     was never told.

5. **The `sampled()` rate's unit is a footgun** (`autonomy.py`: `% 1000 < round(rate * 1000)`;
   `should_sample` passes `permille / 1000`)
   - **What this is:** the selector takes a fraction (0.1) while the policy stores permille
     (100); the division lives at the call site, not in the function.
   - **Problem:** any second caller that passes the policy value directly gets 100% sampling
     (the expression is always true) — measured: 82 of 82 synthetic ids sampled at `rate=100`.
     Today the only caller divides, so the holdout is correct; the trap is one call away.
   - **Fix:** `sampled(key, permille)` takes permille and compares `% 1000 < permille` — one
     signature change, the call site drops its division, the docstring says the unit.
   - **If we skip it:** the first new caller silently turns the holdout into a tax on every
     approval.

### Nice to have

6. **The holdout has never sampled** (`audit_samples`: 0 rows against 82 decided approvals)
   - **What this is:** the holdout re-judges employee approvals; all 82 decided approvals are
     the Chair's or a recurring plan's, so the sample pool is empty — correct today, but it
     means the anti-rubber-stamp mechanism is unexercised: no employee has approved anything
     yet, so nobody knows whether the holdout works.
   - **Fix:** the first employee approval (once finding 1 lands) exercises it; the guard is a
     test that a sampled approval appears in `audit_samples` and the Chair's verdict writes
     back. No code change.
7. **`approver_track_record` and `earned_authority_change` are the promotion path and are
   unexercised** (no authority rows to promote from) — the same fix as finding 1.

---

**Verdict:** the approval system is *one* mechanism with the *right* shape — a single approve
stage, one authority table, one chain, one holdout — and it is **empty at its only policy
store**: the seven department heads have no authority row, so every approval escalates to the
CEO and then to you. Fix finding 1 (the Chair sets the heads' ceilings) and finding 2 (the CLI
surface to do it) first; findings 3 and 4 are the observability that keeps it that way.

**Lean: −0 lines** — the approval system has no redundancy to cut; the map is one stage, one
table, one chain. The only subtraction is the `sampled()` division (finding 5), which moves,
not adds.

**Not checked:** the per-department policy overrides (`org.policy(dept)` reads a department's
own numbers — the live departments' rows were not read); the `delegated`/`autonomous` presets
were read in code, not exercised; the holdout's write-back path (`service.py:844`) was read,
not run; the Chair's key path was not exercised; and the parallel agent's 5 in-flight edits
were excluded from the findings (they are another writer's work, not the system under audit).
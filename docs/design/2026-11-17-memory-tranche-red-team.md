---
title: Red team and lean audit of the memory tranche (M-1 … M-8) as shipped
date: 2026-11-17
status: executing
tags: [red-team, audit, memory, context, retention, redundancy]
---

# Red team and lean audit of the memory tranche as shipped

**What this audits:** the eight memory fixes that landed in `45cb12b`, `894936c` and `7fda462`,
read as *shipped code* rather than as the plan that described them — and the same code measured
for redundancy and operational gaps.

**Coverage.** Revision `59db8c5` on `main`. The tracked tree was clean at read time; five untracked
peer directories were excluded as another writer's work. All three of my commits are in the
history; **four peer commits touched my files afterwards**, so every claim below was re-derived from
`git show HEAD:` rather than carried forward. Single reader — no subagents were dispatched, so no
finding here has a second pair of eyes. Gates: strict lint **0 errors / 55 warnings**; the full
suite was run as a tracked job.

**Headline.** One of the eight fixes works, three are half-shipped, and one is **worse than the
defect it was written for** on live data. The cause is a single mis-sizing: M-5 reordered 25
steering items and M-8 then gave those 25 items absolute priority over the plan, the knowledge
bases and the gold standard. The brief now renders role + task + constraints + truncated memory
and nothing else.

---

## 0. Execution state (updated 2026-11-17)

| Finding | Batch | Commit | State |
|---|---|---|---|
| **R1** M-8 ineffective; live bundles got worse | 1 | `c4b0ba0` | fixed — steering section bounded in characters (`[memory] steering_chars`, 6000), pinned exempt |
| **R8** no guard for the shape that failed | 1 | `c4b0ba0` | fixed — two shapes added, both mutation-tested |
| **R4** failure notes went where nothing reads them | 2 | `6520ac9` | fixed — every note collected before the gap block renders |
| **R3** recall sensor hardcoded `gold=0` | 2 | `6520ac9` | fixed — counts what rendered; **corrected: one dead column, not two** |
| **R2** M-7 had a writer and no reader | 2 | `70a5d8d` | fixed — `Memory.due_for_review()` + `holon memory review` |
| **R5/L1** retention policy in three places | 3 | `2c3d6b6` | fixed — one `LOG_WINDOWS` tuple, imported by `gc` |
| **R6** defaults in three places | 3 | `2c3d6b6` | fixed — constants in `memory.py`, imported by `DEFAULT_CONFIG` |
| **L2** pinned fetched twice per bundle | 3 | `2c3d6b6` | fixed — one fetch, split two ways |
| **L4** plan/delete returned different shapes | 3 | `2c3d6b6` | fixed — one shape |
| **L3** one-use test helper | 3 | `2c3d6b6` | fixed — inlined |
| **R7** self-healing tranche G0–G13 untouched | 4 | — | **open** |

**Live confirmation is pending.** The instance's last bundle was written at `2026-11-16T20:00Z`,
before any of these commits, and nothing has dispatched since — so the before/after re-measure that
batch 1 exists for cannot be run yet. The fix is verified by test, by mutation, and by the
measurement that sized the cap (a live steering item renders at ~445 chars, so 25 slots was ~11,100
of a 24,000-char bundle). It is **not** yet verified on a post-fix bundle. That number is the first
thing to read when the next dispatch runs.

`recall_log` grew from 3 rows to 21 between the audit and this update, all from the bundle path —
M-2 is measurably doing what it was written for.

---

## 1. Red team — correctness of what shipped

### R1 · M-8 is ineffective, and on live data the bundles got worse. **(confirmed, critical)**

Measured on the live instance's own `context_log`, splitting at the moment the fix landed:

| | bundles | `Relevant memory` truncated | `Precedent` never rendered |
|---|---|---|---|
| before | 622 | 135 (**22%**) | 178 (**29%**) |
| after | 15 | 9 (**60%**) | 11 (**73%**) |

The post-fix sample is small, but the direction is consistent and the mechanism is not in doubt.
The nine failing bundles all look like this:

```
chars=24410/24000  kept=4
  ['Your role', 'Task', 'Constraints, decisions, preferences (follow these)', 'Relevant memory']
```

Everything else — knowledge bases, capabilities, conversation, messages, precedent — was dropped,
and memory was **still** truncated. So M-8 bounded the wrong quantity. It bounded *who competes*
for the budget; the binding constraint is *volume*:

> role + task + 25 steering items + 10 recall items already exceed 24,000 characters before any
> stage material is considered.

When the keep set alone exceeds the budget, reserving "the keep set's real size" reserves more than
exists: `other_allowance` collapses to zero, every non-keep section is dropped, and the keep
sections are truncated by `remaining` exactly as before.

**Why the test did not catch it.** The guard builds a bundle where the keep set is smaller than the
budget. The live case has the keep set larger than the budget. A guard calibrated on a fixture the
fix handles is a guard on the fixture, not on the defect.

**Where the repair belongs.** In the *volume*, not the order: cap the steering section's rendered
size (a character budget per item group, not only a slot count), then let the reservation work.
Until the keep set fits inside the budget, no ordering rule can save it.

**What M-5 and M-8 do together.** M-5 changed which 25 items render; M-8 then made those 25 items
the first claim on the budget. The combination is worse than either alone, and neither was measured
against the other.

### R2 · M-7 shipped the writer and not the reader. **(confirmed, high)**

`items.review_by` is written by `_review_by` and read by **nothing**. Grepping every consumer
outside `memory.py` returns only the migration that declares the column. There is no demotion pass,
no doctor check, no report that names what is due.

That is the exact shape this audit's own record warned about — *a control that only has a writer is
not a feature* — reproduced inside the fix written to prevent it. The audit record promised "a
`review_by` expiry **and a demotion pass**"; only the field landed.

**Repair:** one reader. Either a `holon memory review` listing (items past `review_by`, oldest
first, with scope and uses) or a demotion step in the existing collection pass. The reader is small;
the missing half is the whole value.

### R3 · The recall sensor records zeros on the automatic path. **(confirmed, high)**

`recall_log` has five count columns. The CLI passes real values for all of them; the bundle path —
which produced 99% of rows before M-2 and all of them after — hardcodes two:

```python
memory.log_recall(f"bundle:{stage} {task['title']}", items=len(b.used_items),
                  episodes=len(eps), skills=0, gold=0)
```

So `skills` and `gold` are permanently zero on the path that matters, and the sensor cannot show a
skill-recall or gold-standard miss — which is one of the two things it exists to measure. The
columns are written, so a reader sees a number rather than a gap, and the number is always zero.

**Repair:** count what the bundle already fetched. Both values are in scope at the call site.

### R4 · Two of the three M-1/M-2 failure notes go where nothing reads them. **(confirmed, medium)**

The comment above the guard says *"The failure goes in the gap block, which is the first thing the
agent reads."* For `mark_used` that is true — it runs before the block is rendered. For
`log_context` and `log_recall` it is false: both run after `md` is assembled, so their
`b.degraded.append(...)` reaches the returned `meta["degraded"]` and never the agent.

A guard whose only record is a list the caller may not read is a guard that reports success. The
fix is ordering — collect the three notes before assembly, or append them and re-render the gap
block.

### R5 · M-4's policy is written down three times. **(confirmed, medium)**

The three memory-log windows are enumerated independently in:

1. `Memory.prune_logs` — the delete,
2. `integrity/gc._memory_log_plan` — the count,
3. `integrity/gc.apply` — the `any(...)` guard that decides whether to call the delete.

Adding a fourth log table means three edits, and the plan and the delete can drift apart silently:
`gc` would report zero rows to collect while `prune_logs` deletes them.

**Repair:** one tuple of `(table, column, config_key)` owned by `memory.py`, imported by `gc`.

### R6 · Every new default is written in three places. **(confirmed, medium)**

`steering_slots` and `novelty_slots` each appear three times: as a `Memory.__init__` attribute, as
a `DEFAULT_CONFIG` value, and as a `getattr(..., default)` fallback at the read site. `review_days`
appears twice by the same pattern. Change one and the other two lie; a reader who trusts the
`getattr` fallback sees a default the config table contradicts.

### R7 · The plan is half executed, so "full-scale execution" is not achieved. **(confirmed, structural)**

The self-healing tranche is untouched: **G0–G13, all twelve substantive gaps** — the `retro`/`repair`
stage split, the census, lint-as-a-loop, status-vocabulary enforcement, the archive rule, redundancy
detection, the write-scan cap, the instance census, config-name resolution. The memory tranche is
complete in name; this audit shows it is not complete in effect.

### R8 · No guard covers the property that failed. **(confirmed, test design)**

There is no test that builds a bundle whose *keep set alone* exceeds the budget — the only shape in
which the measured defect occurs. Every memory-bundle test in the suite fits inside the budget. So
the suite is green on the exact class that is broken in production.

---

## 2. Lean audit — what to delete, merge or split

| # | Finding | Evidence | Action |
|---|---|---|---|
| **L1** | Two retention engines, three policy lists | R5 above | one table tuple in `memory.py`; `gc` imports it |
| **L2** | Pinned memory fetched twice per bundle | `context.py:54` and `context.py:455`, each with its own limit | one fetch, split into steering / non-steering in the caller |
| **L3** | `plan_full` test helper used once | `tests/test_core.py` | inline it; a one-use indirection is a reader's detour |
| **L4** | `prune_logs` return shape differs from the plan's | `{table: int}` vs `{table: {days, rows}}` | one shape, so `gc` can report plan and result together |

No dead code and no `shortcut:` debt were found in the tranche (`grep -rn 'shortcut:' holon/` → 0).

---

## 3. Surface, measured

| | at `59db8c5` |
|---|---|
| kernel | 53 modules, 31,418 lines |
| tests | 84 files |
| CLI commands | 160 |
| lint finding sites | 105 |
| doctor checks | 110 |
| documented config keys | 81 |
| memory tables | 6 |
| docs | 147 files, 304,298 words |
| design records | 116 |
| one-shot scripts in `tools/` | 88 |

The memory tranche added 6 config keys and 0 tables. It also added the first memory rows that
nothing reads (`review_by`) — the surface grew without a consumer, which is the failure mode the
count is here to expose.

---

## 4. Ranked remediation pass

Gated batches, in the order the evidence supports. Each is one commit with its own gate run.

**Batch 1 — make the fix work (R1, R8).** Cap the rendered size of the steering section, not only
its slot count: a per-group character allowance so the keep set provably fits inside the budget.
Then add the missing test — a bundle whose keep set alone exceeds the budget — and assert that
*stage material* is what gets cut. Gate: the new test plus the existing five suites. **Nothing else
in this list is worth doing until this one is measured on live bundles again.**

**Batch 2 — finish what shipped (R2, R3, R4).** A reader for `review_by`; real `skills`/`gold`
counts at the bundle call site; collect all three memory-failure notes before the gap block is
rendered. Each is small, and each has an obvious guard.

**Batch 3 — de-duplicate the policy (R5, R6, L1, L2, L4).** One window tuple; one default site per
key (keep `DEFAULT_CONFIG` authoritative and let `Memory` read it); one pinned fetch.

**Batch 4 — the self-healing tranche (R7).** Untouched, and large: G0 first, because until the
`retro`/`repair` split exists every other loop reads a queue it does not own.

**Verification for every batch:** the full suite, then strict lint at zero errors, then — for
batches 1 and 2 only — a re-measure of the live `context_log` split before/after. A batch that
cannot show the live number moving has not landed.

---

## 5. Falsifiers

1. **R1 is wrong** if the nine post-fix bundles are atypical — different departments or a
   pathological work item. Test: re-measure after batch 1 across a larger window; if truncation
   returns to the pre-fix 22% without a volume cap, the ordering explanation holds and my mechanism
   reading is wrong.
2. **R2 is wrong** if a reader exists outside `holon/` — an instance-side capability, a script, or
   a Notion surface. I grepped the distribution only.
3. **R3 is wrong** if the CLI path dominates `recall_log` volume. Measured before M-2: 3 CLI rows
   against 617 bundles, so the bundle path dominates by two orders of magnitude.
4. **The lean half is wrong** if `gc` and `memory.py` are deliberately separate owners of their
   halves. The split is real and worth keeping; the *duplicated tuple* is not.

---

## 6. Not checked

- No subagent review: single reader, so no finding here has been independently reproduced.
- The peer-touched files (`cli.py`, `lint.py`, `backup.py`, `doctor.py`) beyond the four commits
  that touched my own files.
- The instance's capability trees and the overlay repository.
- Load behaviour: the write-lock contention M-3 addresses was reasoned from code, not measured under
  concurrent agents.
- Whether `episodes` content quality justifies the retention window in R5's remediation.
- Anything about the B-side program.
---
status: proposed
date: 2026-11-23
description: "Eight kernel-side rows the day's gap outline does not carry (gates with no release path, a recurring firing with no dispatch row, workdir severity, sticky probed, an unbounded generator, five reviewer findings, the key-dir coupling, the law-9 gate default) plus one correction to that record's accepted-states list. A companion to 2026-11-23-remaining-gaps-outline-plan.md, not a rival to it."
tags: [plan, gaps, kernel, companion]
supersedes: none
companion-to: docs/design/2026-11-23-remaining-gaps-outline-plan.md
---

# 2026-11-23 (later): eight rows the gap outline does not carry

**Read this beside [`2026-11-23-remaining-gaps-outline-plan.md`](../design/2026-11-23-remaining-gaps-outline-plan.md),
not instead of it.** That record is the owner of "what is left to do" for this estate — its R3 says
so, and this file exists because appending to it would have collided with a peer who was editing it
at the same moment (its `service.py` mtime moved while I was writing).

**What this is.** Eight kernel-side rows measured after that record was written, plus one correction
to its §5. None of the eight appears in it — checked by grep for each named symbol — so this is
complementary, not duplicative.

**What this is not.** It is not a plan of record, it carries no Chair decision, and it does not
reopen anything that record's §5 lists as an accepted state except where §9 says so explicitly.

**Method.** Every row carries the measurement that found it, at `5a16d10` (0 dirty; lint 0 errors;
doctor 16 errors). A row without a measurement is not here.

**Owner key:** `kernel` = this repo, tests-first (law 9), guard + ledger row · `Chair` = a decision
that changes a contract, policy or person.

---

## 1. K1 — 17 gates nothing can release, and no surface that says so

**Owner: kernel.** `automation_gates` holds **17** rows at `state='gated'`, **0** with a
`check_id`, **0** that have ever been probed (`probe_at` NULL on all 37 rows). `[breaker]
class_checks` is **unset**. BYLAWS §6 documents the key and names the consequence in one sentence —
*"without this every operational gate could only be cleared by `holon lifecycle release`"* — and
**no surface carries that sentence**: `holon cli` never mentions `class_checks`, and neither does
`doctor`.

Each gate row is honest on its own: `holon lifecycle gates` prints *"re-arms when: the Chair
releases it"*. So the 17 read as 17 separate Chair decisions rather than one missing binding.

**Done when:** a doctor check reports once that gates exist with no `check_id` and no `class_checks`
binding, naming the count, the key and the failure classes that gate. Guard: silent when a binding
exists, fires when one is removed.

## 2. K2 — a recurring firing leaves no dispatch row, so every schedule-keyed reader is blind to it

**Owner: kernel.** `_fire_recurring` instantiates the template directly
(`holon/execution/service.py:4294`) instead of going through `_spawn_dispatch`. Measured:
`sch_01M6NG948Z1E13GVHAQPVKX78P` has **3 runs** (2 failed, 1 succeeded) and **8** `skipped:`
events and **0** rows in `dispatches`.

Every schedule-keyed reader — the breaker's `schedule:` subject, the doctor's skip window,
`_resolve_run_failure_incidents`' schedule branch — reads a population this writer never records.
This is the round-114 shape one level down: that round fixed the doctor's window; the missing row
is the cause.

**Done when:** either the firing writes the dispatch row, or those three readers are pointed at the
template population, and a test proves a schedule with runs but no dispatch row is visible to all
three.

## 3. K3 — `workdir.missing` is a warning, so an unverifiable work reaches nobody

**Owner: kernel.** `holon/integrity/doctor.py:1609` adds it as `"warning"`. A body that runs in its
run directory instead of the workdir the plan expects has none of the inputs the plan declares, and
the plan's own `reads_fingerprint` then describes a tree that was never read.

**Done when:** the severity matches the consequence (an error, so the heal loop can open an
incident), or the record says in writing why a missing workdir is not worth a human.

## 4. K4 — `probed=1` is sticky: a proved automation that later fails still reads as proved

**Owner: kernel.** `_sweep_dossiers(refresh_probed=True)` selects
`dossier IS NULL OR trim(dossier)='' OR probed = 0` (`service.py:2347`), so a row at `probed=1` is
never revisited.

Round 113 measured the estate at **35 proved, 0 currently provable, 143 never run** — so today the
flag is accurate and the defect is **latent**. It bites the moment a proved automation fails again:
nothing clears the flag, and the dossier that justified the flip goes stale in place.

**Done when:** a later failed run clears `probed` (or moves the row to a state that reads as
unproved), with a test proving the flip in both directions.

## 5. K5 — the recurring generator has no time bound

**Owner: kernel.** Round 117 measured the 84 open run-failure incidents by the age of the failure
behind each: **60** rested on a last failure **8+ days** old, 16 on 3–7 days, 4 on 1–2 days, **4**
on today. The query at `service.py:6717` has no `started_at` bound, so a job dead since 11-12
re-opens. Round 117 fixed the *escalation* deadlock; the generator's own window is still unbounded.

**Done when:** the generator counts only failures inside a stated window; a test proves an 11-day-old
cause does not open while a same-hour one does.

## 6. K6 — five smaller reviewer findings, re-verified against the tree

**Owner: kernel.** From the Hydrogen-venue review of 2026-11-23; each was re-checked this round and
each reproduces.

| id | finding | evidence |
|---|---|---|
| K6a | `subject_key_for` still returns **one** key, so an automation that is both a work and a template has one identity | `holon/execution/lifecycle.py:206` |
| K6b | `sweep_orphans` returns `len(gone)` after **two** DELETE loops, so the schedule and adopted sweeps are counted in neither | `holon/execution/breaker.py:340` |
| K6c | `incidents_by_class` groups by the column it filters on | the incidents roll-up |
| K6d | `record_success` deletes one `(subject, stage)`, so a `template:` gate survives a successful firing | `holon/execution/breaker.py:344` |
| K6e | `cmd_status` labels every non-CHAIR approver "awaiting CEO/HOD approval" | `holon/cli.py:750` |
| K6f | the approve row carries `grade` but not `floor` / `proposed` / `grade_reasons`; the CLI works around it by reading the plan stage | `work.py:420` vs `work.py:822` |

**Done when:** each row gets a guard, or a written reason it is correct as-is. **K6f is the
priority** — it is the only one with a live reader today (the workaround at `cli.py:551`).

## 7. K7 — two mechanisms fix the key directory differently

**Owner: kernel.** Round 108: `isolation apply` granted `setfacl -R -m u:<agent>:rwX` on
`~/.config/holon`; `keys secure` then stripped it. The two are now aligned (both strip + `chmod
0700`), but the coupling is implicit and nothing tests that they agree.

**Done when:** a test applies both in either order and asserts the directory ends at `0700` with no
agent entry.

## 8. K8 — `tools/tests_first_gate.py` checks the last commit, not the pending change

**Owner: kernel.** `--files` defaults to `None` with the help text *"explicit file list (default:
the last commit)"* (`tools/tests_first_gate.py:69-70`). Law 9 is about the change being made, so the
default answers a question nobody asked — and a green result from it reads as "law 9 satisfied".

**Done when:** the default is the pending change, or the tool refuses to answer without one; a test
pins it.

---

## 9. A correction to that record's §5.3 — and a correction to my own §9

§5.3 lists the suite's red profile as an accepted state. Six of those 20 findings were **not**
environmental and are now fixed, but **my first reading of them was wrong about half**: I grouped
all six as one cause (`allow_unisolated_exec`) when only four of them were. The two
`test_autonomy_and_skills` errors were a `LifecycleError` -- the fixture flips to `production`
without `probed`, which R5 made mandatory. Both fixes are one line, and both leave the rule
untouched; what was stale was the fixtures.

Recorded because the mis-grouping is the r112 shape again (one measurement that looks right for the
first member of a set, generalised to the set), and because a plan that corrects a record's
accepted-states list while getting that correction half wrong is worse than one that says nothing.

| module | was | actually | fix |
|---|---|---|---|
| `test_token_economy` | 4 errors | fixture's config omitted `allow_unisolated_exec`, so `run_checks` refused | add the flag |
| `test_autonomy_and_skills` | 2 errors | fixture flipped to `production` with no `probed` | pass `probed=True`, keep the rule |

Baseline after: 6 of 20 cleared. The remaining 14 do match §5.3's profile and stay on the accepted
list.

## 10. Order, and what closes this

These eight do not compete with that record's §6 — they slot in beside it:

1. **K8** — cheapest, and it makes law 9 answerable at all.
2. **K6f** — the only row with a live reader today.
3. **K1, K2** — a gate nothing can release, and a firing nothing can see.
4. **K3, K4, K5** — correctness with a measurable failure mode.
5. **K6a–e, K7** — consolidation.

This file closes when every `kernel` row has a guard or a written reason it is correct as-is, and
§9 is either accepted by the owner of the record it corrects or marked rejected with a reason. It
does not close on the human-intervention count: two of that number's three terms are that record's
§4.
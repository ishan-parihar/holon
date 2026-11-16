---
status: proposed
date: 2026-11-16
description: "The eight open gaps after red-team rounds 2-6, dependency-ordered into tranches. Nothing here is implemented: this file is the plan, and 'proceed' authorised writing it. Measured on 5b46911."
tags: [plan, gaps, red-team, execution]
---

# 2026-11-16: the open gaps, ordered by what unblocks what

**Status: nothing in this plan has been implemented.** It is the ledger the next
session executes from. Every row was re-derived against `5b46911` on 2026-11-16,
not carried forward from an earlier round.

## 1. Triage

| id | gap | owner | size | why it is still open |
|---|---|---|---|---|
| **G-H** | 2 lint errors in committed docs | here | S | `boundary.conflated` on a ventures design record; `genome.E104` needs `genome rec emit`. Nobody's, so nobody's. |
| **G-F1** | 17 deterministic test failures | here | M (6 defects) | Pre-existing since at least b371747; 5+ peer commits landed past them. |
| **G-F2** | the suite is not hermetic | here | M | ~6 tests pass alone and fail in the full run. The verdict rotates, so it cannot gate. |
| **G-B** | `code.dirty` errors on an untracked non-code file | here | S | **My own round-3 defect**, live right now. Its docstring promises not to cry wolf about a scratch file; the code raises an error anyway. |
| **G-A** | wake schedules bypass `max_body_firings_per_day` | here + one decision | M | The token dial governs `add_operation` only. 23 live wakes, 2,124 body-firing opportunities a day against a bound of 4. |
| **G-G** | `genome initiative` has no `axis`/`next_rung` | **Chair** | S once decided | A test asserts a design the schema never shipped. Fixing it is a product decision, not a code change. |
| **G-C** | 3 isolation errors | **Chair** (one command) | XS | `holon isolation apply --force` rewrites ACLs and creates the agent user. Not mine to run. |
| **G-D** | `smoke.critical` reads stack B | **Chair** | S | community-loo's CLI is A-side but reads `~/organism/.env` (0600). Cross-stack leak by law 10. |
| **G-E** | audit chain broken at event 1815 | **Chair** | S | Attested at 3584; rows after the break are accepted. Needs a re-link decision. |

## 2. The constraint every decision below cites

**No change in this repository can currently be verified.** The two gates are
both red:

- `python3 -m unittest discover -s tests -t .` → 1,491 tests, **23 failures**,
  of which ~6 move between runs.
- `python3 -m holon --home <scratch> lint --strict` → **2 errors**, 43 warnings.

A gate that is red for reasons unrelated to your change teaches the reader to
skim, and a gate whose verdict rotates cannot be used at all. That is why 5+ peer
commits landed past the repo's own law ("zero errors and zero warnings before you
commit"), and it is why **the gate is the first tranche, not the last**.

## 3. Decisions

| # | choice | rejected alternative | reopens when |
|---|---|---|---|
| D1 | G-H first: lint is the cheaper gate and unblocks it alone | fix the suite first — but the suite's own failures include lint assertions, so lint is upstream | never; ordering only |
| D2 | G-F2 (hermeticity) before G-F1 (the 17): a gate that moves cannot prove a fix | fix the 17 first, then discover which were never real | if a deterministic failure turns out to be order-dependent |
| D3 | G-A reports the exposure, does not refuse it | extend the bound into `Schedules.add` — that refuses 23 live schedules on the next tick | the Chair says the token ceiling is hard |
| D4 | G-B splits severity by cause, not by file count | treat any dirty tree as an error — that is the current behaviour and it is what cries wolf | never; the docstring already promises this |
| D5 | G-G is handed to the Chair with both shapes written out | pick the flat-field design unilaterally — `next_rung` exists nowhere in `genome/`, so the evidence points at the test being stale, but "a goal compounds an axis" is product intent | the Chair rules |

## 4. Ledger — dependency-ordered tranches

Each tranche is one commit. `done when` is an observable check, not a claim.

### T1 — G-H: the lint gate goes green
- **unit**: fix `boundary.conflated` in `docs/design/2026-11-12-the-ventures-migration-record.md`
  (the paragraph asserts one system across stacks A and B, against AGENTS.md law 10);
  run `genome rec emit` for the stale `records` zone in `docs/RECORDS.md`.
- **files**: those two docs, plus whatever `genome rec emit` rewrites.
- **done when**: `python3 -m holon --home <scratch> lint --strict` reports
  **0 errors**; warnings are unchanged or fewer.
- **rollback**: revert this commit; both docs are prose, nothing imports them.

### T2 — G-B: `code.dirty` stops crying wolf
- **unit**: in `holon/integrity/doctor.py`, `_code_dirty`, split severity by cause:
  tracked changes → error; untracked **inside `holon/`** (can shadow an import) →
  error; untracked **outside `holon/`** → not reported as dirty. The docstring at
  line 225 already specifies exactly this.
- **files**: `holon/integrity/doctor.py`, `tests/test_integrity.py`,
  `docs/REGRESSION.md`.
- **done when**: on a tree holding one untracked non-code file at the root, `holon doctor` reports **no** `code.dirty`; and with a modified tracked
  file it still reports `code.dirty` as an error. Both asserted in one guard, and
  mutation-verified both ways.
- **rollback**: revert this commit. It is one function.

### T3 — G-F1: the 17 deterministic failures
Six defects, one commit each (they share no seam):

| # | defect | done when |
|---|---|---|
| T3a | `doctor` reports `extstore.missing` ×2 on a **healthy** fixture — a check with no fixture | `test_a_healthy_instance_is_clean_once_the_chair_key_exists` passes |
| T3b | a stage whose runs keep failing never opens the incident (1 defect, 5 subclasses + 1 error) | all 6 `test_loops` rows pass |
| T3c | `'str' object has no attribute 'get'` in the audit holdout | `test_a_sampled_approval_is_recorded_and_judged` passes |
| T3d | an imported routine gets no playbook naming its skills | `test_the_imported_routine_gets_a_playbook_naming_its_skills` passes |
| T3e | `isolation apply` verification finds unapplied ACL work in the fixture | both `isolation_redteam.ApplyVerifies` rows pass |
| T3f | an unreadable key file never refuses the run | `test_an_unreadable_key_file_refuses_the_run_cleanly` passes |

- **files**: as each defect names; each gets a `docs/REGRESSION.md` row.
- **done when**: the full suite's failure count drops by 17 and names none of them.
- **rollback**: per defect, revert its own commit.

### T4 — G-F2: the suite becomes hermetic
- **unit**: find the shared state that makes ~6 tests pass alone and fail in the
  run (`test_operations` ×2, `test_isolation.Setup`, `test_mcp.OneFence` were all
  in this class; `test_operations` passes 24/24 alone today). Candidate carriers:
  `HOLON_CHAIR_KEY_FILE`, module-level caches, and `tests/helpers.py`'s env save/restore.
- **files**: `tests/helpers.py` first, then whichever module owns the leak.
- **done when**: two consecutive full-suite runs report the **same** failure set,
  and `python3 -m unittest tests.test_operations` alone and in the run agree.
- **rollback**: revert this commit; it touches only test infrastructure.

### T5 — G-A: the token dial sees the wakes
- **unit**: a doctor check that reports, per employee, the body-firing rate of its
  enabled wake schedules against `[lanes] max_body_firings_per_day`, naming the
  schedules and the arithmetic. **No refusal.** Add the BYLAWS sentence that says
  the dial governs operations, and that wakes are reported.
- **files**: `holon/integrity/doctor.py`, `tests/test_integrity.py`,
  `docs/BYLAWS.md`, `docs/REGRESSION.md`.
- **done when**: on the live instance the check names the 22 `*/15` wakes and the
  1 `*/2` wake with their per-day counts; and on a scratch instance a wake at a
  cron under the bound produces **no** finding (the negative case is the guard).
- **rollback**: revert this commit. Nothing is refused, so nothing changes at runtime.
- **why report and not refuse**: see D3. The refusal would change live behaviour;
  the report makes the exposure visible and leaves the decision where it belongs.

### T6 — G-G: the stage-goals design (Chair)
Hand over with both shapes written out:
- shipped: `[kinds.initiative] fields = { lifeos_key, horizon, area, capacity, note }`,
  with `compounds` → `axis` as a **relation edge**; the blueprint seeds
  `link = { compounds = "AX-004", moves = "VC-001" }`.
- asserted: `tests/test_stage_goals.py` expects flat `--set axis=… --set next_rung=…`.
  `next_rung` appears **nowhere** in `genome/` or `scripts/genome`.
- **done when**: the Chair rules; then either the test moves to the relation shape
  or the schema grows the fields — one commit, one guard.

### T7 — G-C, G-D, G-E: the Chair's instance actions
Not code. One command each, in this order:
1. `holon isolation apply --force` → clears 3 `isolation.*` errors.
2. community-loo's `loo` CLI: grant the agent user read on the file it opens in the other stack, or
   move that config into A → clears `smoke.critical`.
3. the audit chain at 1815: re-link or attest, and decide what the rows after it mean.

## 5. Acceptance set

- `python3 -m unittest discover -s tests -t .` → same failure set twice in a row, and
  that set is empty.
- `python3 -m holon --home "$(mktemp -d)" lint --strict` → 0 errors.
- `holon doctor` on the live instance → 0 errors after T7.
- `holon tick` → healthy before, during and after every tranche.

## 6. Gap → proof → evidence

| gap | check | evidence |
|---|---|---|
| G-H | `lint --strict` | `ERRO boundary.conflated …` / `ERRO genome.E104 …` |
| G-F1 | the named tests | 17 rows, each re-run individually at `5b46911` |
| G-F2 | alone vs in-run | `tests.test_operations` 24/24 OK alone |
| G-B | `holon doctor` | `ERRO code.dirty … 0 uncommitted changes and 1 untracked file` (the untracked file was a scratch artefact at the repo root) |
| G-A | `Schedules.add` grep + a scratch run | refusal on `operation add`; acceptance on `schedule add --kind wake` |
| G-G | `[kinds.initiative]` | `fields = { lifeos_key, horizon, area, capacity, note }` |
| G-C | `holon doctor` | 2 × `isolation.reach`, 1 × `isolation.secrets` |
| G-D | `holon smoke --dept community-loo` | `PermissionError … <the other stack>/.env` |
| G-E | `holon doctor` | `event 1815 breaks the hash chain … attested … 3584` |

## 7. Non-goals, open question, what changes

**Non-goals**: the round-4 backlog (F4 `backup.uncovered`, F9/F15 the price sensor,
F10 `_fires_often`, F16 grading recurrence, F17 per-day child cap, F18 law-4 wording);
the Group D leftovers (vocab SQL copies, stale skill exports, the Notion mirror);
and anything in stack B.

**Open question (one)**: for G-A, is `[lanes] max_body_firings_per_day` a hard
ceiling or an advisory bound? **Default if unanswered**: report only (T5 as written),
because a refusal would change live behaviour for 23 schedules.

**What changes when this is executed**: T1–T5 make the repository's own gate
green and trustworthy for the first time in six rounds, and make the token dial
visible on the live instance. T6–T7 need the Chair. **Nothing has changed yet.**

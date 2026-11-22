# OUTLINE-PLAN-11 — résumé/identity: what remains, and the false-green

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-22
**Predecessor:** `OUTLINE-PLAN-10.md`. Its P0 and P1a are closed; the engine re-run landed and then
**decayed within hours**, which is the finding that leads this plan.

Every row re-measured against live bytes today.

---

## The headline: `resume-figure-truth` is GREEN while figure truth is SKIPPED

Measured minutes apart:

```
$ lint_resumes.py --all
figure truth check: SKIPPED (5 repos moved since the engine measured them:
  holon, pioneer-qf, project-genome, memory-wire, ishanparihar-svelte)
11/11 resume sources pass the gate
$ echo $?
0

$ holon smoke --dept career-pipeline
ok   career-pipeline resume-figure-truth (1.91s)
```

**The gate reports green while checking nothing.** This is the exact defect class the whole
programme has been chasing, now present in the gate built to prevent it.

### Why it happened, in four steps

1. The engine (`federation/scripts/measure.py`) has **no schedule**. Nothing re-runs it.
2. Repos accumulate commits. Five had, within ~11 hours of the 2026-11-21 re-run.
3. The gate correctly detects that its reference is stale and refuses to claim a pass -- the
   `SKIPPED` is honest and deliberate.
4. **But it exits 0 anyway**, because "a skip is not a fail" was chosen so a stale engine could
   never block a render. Smoke reads the exit code. Green.

The design decision in step 4 is right *for the render path* and wrong *for a scheduled check*.
A skip that exits 0 is indistinguishable from a pass to every caller that only reads the code.

### The fix, two parts

**P-1a. A skip must be visible to a caller that only reads the exit code.**
Add a strict mode: `lint_resumes.py --all --strict` exits non-zero when figure truth is `SKIPPED`,
while the plain form keeps its current lenient behaviour for the render path. Smoke uses `--strict`.
**Do not** change the default -- the lenient behaviour is what lets a render proceed, and that was a
deliberate, documented choice.

**P-1b. Give the engine a schedule.** Re-running by hand is not a mechanism. A weekly
measure.py run, or a freshness check that reports staleness before the gate has to skip.

**P-1c. A guard test** asserting that `--strict` exits non-zero on a stale engine and zero on a
fresh one. Mutation-verified by backdating the engine file.

---

## P1b — the résumé rewrite (unchanged, still the largest item)

| fact | count |
|---|---|
| `project-genome` absent | **11 of 11** |
| `sourcehound` present (HTTP 404) | **11 of 11** |
| Design Aesthetics absent | **5 of 11** |

Blocked by nothing now: the engine is re-runnable, the renderer promotes on success, and the gates
are wired. **This is the item that changes what a recruiter sees.**

Per variant: remove `sourcehound`, add `project-genome` where `holon` appears, add Design Aesthetics
to the 5 that lack it, demote LOC to a supporting line.

Render → verify → promote. The renderer now guarantees a failed render cannot leave a bad PDF at the
canonical path, so a batch is safe to run.

---

## P2 — Consolidation (unchanged)

| redundancy | evidence |
|---|---|
| Two live density reporters, incompatible schemas | `lint_resumes.py:1161-1210` vs `page_density.py:441-492` |
| Duplicate gate callers, different env handling | `render_file:302-306` preserves env; `gate_source:244-264` strips it |
| Duplicate venv re-exec | `main:385-395` and `render_file:280-292` |
| `verify_pdf()` called twice outside the venv | `:357` and `:292` |

**Recommendation:** one reporter, one venv helper, one gate caller. Each duplication is a place a
future fix lands in one copy and not the other -- which is how the `fit-spec` and `smoke.yaml`
decoys both survived.

---

## P3 — Orphans and the schema defect that hides them (unchanged)

3 orphans: `AI_TRAINING_ENGINEER`, `RAG_BACKEND_ENGINEER`, `API_MICROSERVICES_ENGINEER`.

Cause: `resume_variant` is a **slash-joined string in all 7 families**, so no mechanical comparison
against a filename can match. Fix the schema to a list and the orphan check becomes a one-line
assertion inside the smoke suite.

`RAG_BACKEND` is separately non-compliant -- it asserts LangGraph/AWS/K8s depth that
`archetype-alignment.yaml`'s own `forbidden` block bans as unsourced.

---

## P4 — Small, verified, open

| item | measured |
|---|---|
| `populate_resumes.py` sets `RESUME_GATE="off"` for its own renders | still present (1) |
| `.venv-render` fallback candidates | still present (4 refs) |
| the decoy `smoke.yaml` carries 4 `resume-*` checks wired to nothing | still present |

The `RESUME_GATE="off"` one matters most now: it is a deliberate bypass of the gate P0 wired in, and
it sits in the script that builds the corpus. It needs a stated reason in the file or a removal.

---

## P5 — Needs the Chair (unchanged)

1. **G1 + G6** -- 40 minutes. The G6 rehearsal already found 3 unevidenced `submitted` rows in the
   live ledger; the live half (does a SIGKILL write a false success?) still needs you to close a
   browser.
2. **P5 interpreter boundary** -- renderer as sole entry point, or the linter self-sufficient?

---

## P6 — Carried

| item | state |
|---|---|
| evidence reachability | 0 of 966 paths readable |
| 99 -> 103 unconfirmed rows | one page load each |
| status vocabulary | legacy rows: 3 `sent` (not in `STATUSES`), 3 schema-null, 2 near-misses |
| kernel dirty | ~65 files, peer work |

---

## Order

1. **P-1a** -- `--strict` so a skip cannot read as a pass. Small, and nothing else can be trusted
   until a green means something.
2. **P-1c** -- the guard test, mutation-verified.
3. **P-1b** -- schedule the engine.
4. **P1b** -- the résumé rewrite.
5. **P2** -- consolidate the reporter / venv / gate caller.
6. **P3** -- schema fix, then orphans.
7. **P4** -- `RESUME_GATE`, the dead fallback, the decoy header.

---

## What I need from the Chair

1. **G1 + G6** -- 40 minutes.
2. Nothing else. P-1 and P1b-P4 are mine.
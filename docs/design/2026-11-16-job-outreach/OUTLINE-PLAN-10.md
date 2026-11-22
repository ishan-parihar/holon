# OUTLINE-PLAN-10 — résumé/identity: what remains after P0

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-21
**Predecessor:** `OUTLINE-PLAN-9.md`. Its **P0 is done and closed** — the gates are wired into live
smoke and pass. Everything else in plan 9 is re-measured below and still open.

---

## P0 — CLOSED. What it took, because it generalises

Three checks now run in `[smoke.dept.career-pipeline]`: `resume-corpus-agreement`,
`resume-figure-truth`, `resume-page-density`. Smoke went **79 → 82 ok, 0 fail**.

Getting there surfaced a defect class worth naming, because it will recur:

**The gates were correct and the environment was wrong.** The first live run failed all three, and
none of the causes were in the gates:

| symptom | real cause |
|---|---|
| `No module named pypdf` | pypdf lives in the operator's **user** site-packages; the agent user's interpreter never looks there. Every PDF read `unmeasurable`, so the density gate **passed vacuously** |
| engine `UNAVAILABLE` | the agent's `$HOME` is `/var/lib/<agent>`, so `expanduser("~")` resolved there |
| `deslop not found` | same cause |

**`~` is not a portable anchor when the caller's home is deliberately not the operator's.** All three
external paths in the identity tree now take an env override (`PORTFOLIO_ENGINE`, `DESLOP`,
`PYTHONPATH`), each smoke command carries its own env, and ACL grants were applied down each chain.

**And a decoy was confirmed:** `capabilities/identity/sub-systems/professional/smoke.yaml` is read
only by `venture import` as a template. I edited it first and smoke did not move. Same class as the
`fit-spec` decoy: a file that looks authoritative and is wired to nothing.

---

## P1 — The rewrite, and the two things blocking it

Corpus state, unchanged since plan 8:

| fact | count |
|---|---|
| `project-genome` absent | **11 of 11** |
| `sourcehound` present (HTTP 404) | **11 of 11** |
| Design Aesthetics absent | **5 of 11** |

### P1a — `render_file()` still writes in place (blocking)

`HTML(...).write_pdf(pdf_path)` at line 371 writes **directly to the target**. Verified this session,
twice, by accident:

- A `cp` of one variant made its PDF look stale and the gate correctly reported
  `older than its source — re-render`.
- The reviewer's scale finding stands: adding content overflows 5 variants past
  `ONE_PAGE_LIMIT=1`, and `verify_pdf()` catches it **after** the bad file is on disk with a fresh
  mtime.

A naive rewrite leaves **5 two-page PDFs that look current.** Promote-on-success (tmp → verify →
`os.replace`) closes the class.

### P1b — the engine is stale, so figure-truth is SKIPPED

**This is new and it matters.** `resume-figure-truth` passes 11/11 today, but the reason is:

```
figure truth check: SKIPPED (8 repos moved since the engine measured them:
  holon, pioneer-qf, project-genome, stage-diagnostics, operant, aportal (+2))
```

The engine (`federation/scripts/measure.py`, stdlib-only, writes
`docs/audit/portfolio-measurements.json`) last ran **2026-11-19T07:14Z**. Eight of the repos the
corpus cites have commits since.

So the check that would catch a fabricated figure is **not running**. It reports `SKIPPED` and the
gate treats a skip as a pass — correctly, because a gate that blocks on a stale engine forbids the
fix. But the consequence is that **figure truth is currently unenforced even though the check is
wired.**

**Re-run the engine, then the gate has teeth.** This must happen before P1b, or the rewrite ships
with no figure verification at all.

---

## P2 — Consolidation (unchanged, still open)

The reviewer refuted my claim that `populate_resumes.py` and `page_density.py` duplicate fitting
(the former imports the latter). The real duplications, all verified:

| redundancy | evidence |
|---|---|
| Two live density reporters, incompatible schemas | `lint_resumes.py:1161-1210` vs `page_density.py:441-492` |
| Duplicate gate callers, different env handling | `render_file:302-306` preserves env; `gate_source:244-264` strips it |
| Duplicate venv re-exec | `main:385-395` and `render_file:280-292` |
| `verify_pdf()` called twice outside the venv | `:357` and `:292` |
| Two venv candidate lists | found and fixed a second literal at `:409` after the first pass |

**Recommendation:** one reporter, one venv-resolution helper, one gate caller. Each duplication is a
place a future fix lands in one copy and not the other — which is exactly how the `fit-spec` decoy
survived two rounds.

**Also open:** `populate_resumes.py:main()` sets `RESUME_GATE="off"` (line 399) for its own renders.
That is a deliberate bypass of the gate P0 just wired in. It needs a stated reason in the file or it
reads as a loophole.

---

## P3 — Orphans and the schema defect that hides them (unchanged)

`AI_TRAINING_ENGINEER`, `RAG_BACKEND_ENGINEER`, `API_MICROSERVICES_ENGINEER` are named by no
`position_family` and no scorer role.

Cause: `resume_variant` is a **slash-joined string in all 7 families**
(`"MCP_PROTOCOL_ENGINEER / MCP_CONTRACT_ENGINEER"`), so no mechanical comparison against a filename
can match. Fix the schema to a list and the orphan check becomes a one-line assertion.

`RAG_BACKEND` is separately non-compliant — it asserts LangGraph/AWS/K8s depth that
`archetype-alignment.yaml`'s own `forbidden` block bans as unsourced.

---

## P4 — Small, verified, open

- `populate_resumes.py:one(keep=None)` at `:292`. The reviewer called it unreachable; measured, it
  **is** called at `:393` and `:421`, both with `keep=1`. So: an **unused default**, not dead code.
- The `.venv-render` fallback candidate is dead unless a deleted directory reappears.
- The decoy `smoke.yaml` still carries 4 of my checks and is wired to nothing. Either add a header
  saying it is a template, or drop the checks from it.

---

## P5 — Needs the Chair (unchanged from plan 9)

1. **Interpreter boundary.** Single-file calls outside the venv invoke `verify_pdf()` in the *outer*
   Python; standalone `lint_resumes.py --density` has no re-exec and hits broken system PIL.
   **Recommendation:** make the renderer the sole entry point; have `lint_resumes` refuse `--density`
   outside a venv that can import PIL, rather than silently measuring nothing.
2. **G1 + G6** — 40 minutes. Still the only thing gating production readiness.

---

## P6 — Carried

| item | state |
|---|---|
| evidence reachability | 0 of 966 paths readable |
| 99 unconfirmed rows | one page load each |
| status vocabulary | 9 rows, 7 ad-hoc statuses |
| `I-TRACTION.md` | generated, correct, feeds nothing |
| kernel dirty | ~60 files, peer work |

---

## Order

1. **P1b-engine** — re-run `measure.py`. Nothing about figure truth is enforced until this lands.
2. **P1a** — promote-on-success in the renderer. Blocks the rewrite.
3. **P1b** — the content rewrite.
4. **P2** — consolidate the duplicated reporter / venv / gate caller.
5. **P3** — schema fix, then orphans.
6. **P4** — the unused default, the dead fallback, the decoy header.
7. **P5** — the interpreter decision; G1/G6 when the Chair has 40 minutes.

---

## What I need from the Chair

1. **G1 + G6** — 40 minutes.
2. **P5** — confirm renderer-as-sole-entry-point.

Everything else is mine.
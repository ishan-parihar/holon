# OUTLINE-PLAN-9 — résumé/identity: remaining gaps, consolidation, upgrades

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-21
**Predecessor:** `OUTLINE-PLAN-8.md`. Supersedes its P1 (rewrite) ordering, because the renderer audit
found a defect that must be fixed *before* any rewrite can be safe.

Every row below was re-measured against live bytes today. Where an earlier plan's claim no longer
holds, that is stated rather than carried forward.

---

## The finding that reorders everything

**No automated check anywhere runs the résumé gates.**

Measured: `grep -rln 'lint_resumes|page_density|lint_corpus'` across every `smoke.yaml` in
`capabilities/` and `departments/` returns **nothing**. The `professional` unit's `smoke.yaml` has
**3** checks — profile parses, no contact duplication, corpus breadth ≥ 5 — and none of them lints a
résumé, measures density, or checks figure truth.

There is **no schedule** for the résumé/identity domain either (`schedules` table: zero rows matching
`%resume%`, `%identity%`, `%career%`).

So `lint_resumes.py` (59.8 KB), `lint_corpus_agreement.py` (10.9 KB) and `page_density.py` (22.2 KB)
run **only when a human types the command**. That is the context for everything else here: the gates
are good code that nothing invokes.

**This is the same shape as the density defect the reviewer found.** `is_blocking_problem()` said
"density stays a SHIP decision" and no ship decision existed. Here the gate *does* exist and no
scheduled caller does. A mechanism with no caller is not a mechanism.

---

## P0 — Wire the gates into a check that actually runs

Nothing else in this plan holds if the gates only run by hand. Concretely:

1. Add to the `professional` unit's `smoke.yaml`: `lint_resumes --all`, `lint_corpus_agreement`, and
   the new `page_density` gate. All three exist, all three are fast, all three currently exit
   non-zero on real defects.
2. **Fix the 3 hardcoded `/home/...` paths inside that same `smoke.yaml`** (law 11). It cannot be
   left non-portable while the files it invokes were just cleaned for the same reason.
3. Mutation-verify: reintroduce a retired figure in one variant, confirm the smoke check goes red.

**Effort:** small. **Value:** it converts three pieces of good code from decoration into enforcement.

---

## P1 — The résumé rewrite, but not before the renderer is safe

Corpus state today (measured):

| fact | count |
|---|---|
| `project-genome` absent | **11 of 11** |
| `sourcehound` present (HTTP 404) | **11 of 11** |
| Design Aesthetics absent | **5 of 11** |

All three are unchanged since plan 8 — the rewrite has not started.

### P1a — render to a temporary file, then promote (blocking)

`render_file()` calls `HTML(...).write_pdf(pdf_path)` **directly to the target** (line 371). The
reviewer's scale finding: adding Design Aesthetics + project-genome overflows 5 variants past
`ONE_PAGE_LIMIT=1`, and `verify_pdf()` catches it — **after** the bad PDF is already written with a
fresh mtime.

A naive rewrite therefore leaves **5 two-page PDFs on disk that look current.** Promote-on-success
(`.tmp` → verify → `os.replace`) removes the whole class.

### P1b — then the content edits

Demote LOC, remove `sourcehound` (11 files), add Design Aesthetics (5), add project-genome (11).
Render → verify → promote.

---

## P2 — Consolidation: the redundancies that are real

The reviewer refuted my claim that `populate_resumes.py` and `page_density.py` duplicate fitting
(the former *imports* the latter). The real ones, verified:

| redundancy | evidence |
|---|---|
| **Two live density reporters, incompatible schemas** | `lint_resumes.py:1161-1210` vs `page_density.py:441-492` |
| **Duplicate gate callers with different env handling** | `render_file:302-306` preserves env; `gate_source:244-264` strips it |
| **Duplicate venv re-exec** | `main:385-395` (for `--all`) and `render_file:280-292` |
| **`verify_pdf()` called twice** outside the venv | `:357` and `:292` |
| **Two venv candidate lists** | I found and fixed a second literal at `:409` after the first pass |

**Recommendation:** one reporter, one venv-resolution helper, one gate caller. Each duplication is a
place where a future fix lands in one copy and not the other — which is precisely how the
`fit-spec` decoy survived two rounds.

**Also:** `populate_resumes.py:main()` sets `RESUME_GATE="off"` (line 399) for its own renders. That
is a deliberate bypass of the very gate P0 is wiring in. It needs a stated reason in the file or it
will read as a loophole.

---

## P3 — The orphan roster and the schema defect that hides it

Unchanged since plan 8: `AI_TRAINING_ENGINEER`, `RAG_BACKEND_ENGINEER`,
`API_MICROSERVICES_ENGINEER` are named by no `position_family` and no scorer role.

The schema cause is also unchanged: `resume_variant` is a **slash-joined string in all 7 families**
(`"MCP_PROTOCOL_ENGINEER / MCP_CONTRACT_ENGINEER"`), so no mechanical comparison against a filename
can ever match. That is why the orphans are invisible to everything but a reader.

**Fix the schema (list, not string), then the orphan check becomes a one-line assertion in P0.**

`RAG_BACKEND` is separately non-compliant: it asserts LangGraph/AWS/K8s depth that
`archetype-alignment.yaml`'s own `forbidden` block bans as unsourced.

---

## P4 — Dead and unreachable code

- `populate_resumes.py:one(keep=None)` at `:292` — the reviewer called it unreachable from `main()`.
  Measured: it **is** called, at `:393` and `:421`, both with `keep=1`. The `keep=None` default is
  never exercised. So: not dead code, but a **default that no caller uses** — remove the parameter
  or use it.
- The `.venv-render` fallback candidate is dead unless a deleted directory reappears. Keep as a
  fallback or drop; say which.

---

## P5 — What the reviewer found that I have NOT fixed, deliberately

1. **Single-file calls outside the venv** invoke `verify_pdf()` (pypdf) in the *outer* Python.
2. **Standalone `lint_resumes.py --density`** has no venv re-exec, so it hits the broken system PIL.

Both are real. Neither is fixed, because each needs a decision about whether the linter should
self-re-exec (a big change to a 59.8 KB file) or whether callers must always go through the
renderer. **Recommendation:** make the renderer the only entry point and have `lint_resumes` refuse
to run `--density` outside a venv that can import PIL, rather than silently measuring nothing.

---

## P6 — Carried, unchanged

| item | state |
|---|---|
| **G1** supervised live submit | Chair; 1,103 attempts, **0 confirmed** |
| **G6** kill-browser drill | Chair; a crashed driver can record `submitted` |
| evidence reachability | **0 of 966 paths readable** |
| 99 unconfirmed rows | each needs one page load |
| status vocabulary | 9 rows, 7 ad-hoc statuses |
| `I-TRACTION.md` | generated, correct, **feeds nothing** |
| kernel dirty | ~70 files, peer work — launcher runs the working tree |

---

## Order

1. **P0** — wire the gates into smoke. Nothing else stays fixed without it.
2. **P1a** — promote-on-success in the renderer. Blocking for P1b.
3. **P1b** — the content rewrite.
4. **P2** — consolidate the duplicated density reporter / venv / gate caller.
5. **P3** — schema fix, then orphans.
6. **P4** — the unused default and the dead fallback.
7. **P5** — the interpreter decision.
8. **P6** — opportunistically; G1/G6 when the Chair has 40 minutes.

---

## What I need from the Chair

1. **G1 + G6** — 40 minutes. Still the only thing gating production readiness.
2. **P5** — confirm the renderer-as-sole-entry-point direction, or say you want the linter
   self-sufficient.
3. Nothing else. P0–P4 are mine to execute.
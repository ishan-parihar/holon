# OUTLINE-PLAN-17 — the remainder, and what closes

**Opened 2026-11-23.** Closes PLAN-16's execution. Short by design: the Chair asked
what is left, and the honest answer is **four items**, not a programme.

**What changed since PLAN-16.** Seven of its ten rows landed. The fork licence —
the one item with a legal dimension — is compliant. The résumé corpus is clean and
its gate is wired. Three items PLAN-16 listed turned out not to be defects at all;
they are closed below with the evidence, so nobody reopens them.

---

## Part 1 — real remaining work (4 items)

### R-1 · The profile disagrees with LinkedIn about your own employment `[BLOCKED ON CHAIR]`

| source | what it says |
|---|---|
| live LinkedIn | 3 positions, all nested under `Design Aesthetics \| Architecture and Interiors · Full-time · 7 yrs 4 mos` |
| `candidate-profile.yaml` | **1** role (`Business Development & Infrastructure Lead`, 2019-08 → null) + `current_employment: Self-Employed since 2023-07` |

The Mar 2023 (`Creative Technologist & Algorithmic Systems Developer`) and Mar 2024
(`Principal AI Agent Architect & Systems Engineer`) roles exist **only on LinkedIn**.
The file every screen reads as the authority omits the two roles that make the
tenure defensible.

**Blocked on one question:** were Mar 2023 – Present performed inside Design
Aesthetics, or as an independent practice?

Then, in order:

| step | what | gate |
|---|---|---|
| R-1.1 | Add both roles to `roles:` with real dates and titles | the profile matches the live record |
| R-1.2 | Recompute `years_as_infra_builder` from the record — **2.73** (Mar 2024) or **3.73** (Mar 2023), not the asserted 3.40 that matches no role date | no field asserts a date no role carries |
| R-1.3 | Strip `Principal` from LinkedIn and `Staff Engineer` from `STAFF_ENGINEER_IC.md` | L7, Hydrogen 2026-11-20 |
| R-1.4 | A test that fails when the profile's roles and the résumé corpus disagree on titles or dates | drift becomes red, not quarterly |

### R-2 · Per-repo figures have no provenance row `[REAL, RECURRING]`

The register covers **aggregate** figures (34,017 markers, 1,379 tools, 3,351,086
LOC). The per-repo figures the corpus prints — `604 tests`, `7,145`, `36,739`,
`99,451` — have **no row each**.

`render_resume.py` re-measures per-repo figures from live repos. When a repo moves,
the figure moves off the register and the render's authority gate fails. **This
happened mid-session**: `ishanparihar-svelte` drifted 604/99,451 → 489/99,082 and
the corpus had no row to be measured against either way.

| step | what |
|---|---|
| R-2.1 | One row per repo the corpus cites: name, loc, tests, mcp_tools, the engine's `measured_at`, and the population |
| R-2.2 | `sync_engine_figures.py --write` regenerates the rows from the engine instead of a hand-maintained list |
| R-2.3 | A test that every figure the corpus prints resolves to a row — the same shape as `test_shipped_loc_matches_engine`, extended from "matches the engine" to "has a row at all" |

R-2.3 is the guard that would have caught the `1,190` figure, the `31,102` figure
and the PyPI claim before a reviewer did.

### R-3 · TypeScript: claimed in the headline, unevidenced in the proof set `[BLOCKED ON CHAIR]`

The headline says `(Rust, Python, TypeScript)`. The verified green set is **100%
Rust**: operant, openscript, scorestrata, tdg-rust, deckmill, switchpost.
`holon` (Python) is green at HEAD as of 2026-11-23 but is not in the Featured three.
`mysterium` (SvelteKit/TS) has **no verification in the pack**.

| option | cost |
|---|---|
| verify `mysterium` (run its suite, pin a commit) | a few hours; gives a real TS proof |
| drop `TypeScript` from the headline and skills | costs the TS lane; the claim becomes honest |

Either is defensible. Leaving the claim unevidenced is not.

### R-4 · `portfolio-measure` approval `[BLOCKED ON CHAIR]`

`tsk_01M80F1WCYEQJD1WATPGB76C70`, status `ready`, daily 03:15, ~27 s, writes
`federation/docs/audit/portfolio-measurements.json` — the file `resume-figure-truth`
reads. **Last successful run 2026-11-16.**

Until it runs, the résumé corpus's figure check stays `SKIPPED` and
`lint_resumes.py --strict` correctly exits 1. R-2 depends on it: a register
regenerated from a stale engine is a stale register.

---

## Part 2 — closed, with evidence (do not reopen)

### C-1 · `RESUME_GATE="off"` in `populate_resumes.py:399` — **not a defect**

PLAN-14 listed this as a gate that cannot fire. Reading it: the script is a
**fitting loop**, not a ship path. It adds a bullet, renders to a temp PDF, measures
density, and restores `before` on every failure branch (lines 408, 416, 429, 437).
The gate would abort the probe on the first overfull candidate, which is the exact
condition the loop exists to measure. The 2026-10-30 incident that motivated the
restore logic is documented at line 380.

**Verdict:** deliberate, scoped to a temp directory, restore-on-every-path.
`RESUME_GATE` is still armed for the real render. No change.

### C-2 · The 4 `.venv-render` references — **already migrated**

All four are in `render_resume.py`, and all four describe the *completed* migration:
comments reading *"`data/.venv-render` was deleted"*, *"the old data…"*, plus two
`os.path.normpath` calls that resolve the **current** shared venv. There is no live
path to a deleted directory.

**Verdict:** cosmetic comments recording a finished move. No change.

### C-3 · Orphan résumé variants — **resolved**

`candidate-profile.yaml` `documents.resume_variants` maps **11** keys to **11**
absolute paths; the disk holds **11** `.md` files. No orphan, no missing target.

The PLAN-14 note described a `resume_variant` slash-joined string hiding orphans.
That field no longer exists in this form — the map replaced it.

**Verdict:** closed.

### C-4 · `holon` "red at HEAD" — **stale, corrected**

Was recorded as failing at `ec6f5ba`. Measured 2026-11-23: **843 commits later**,
`tests/test_bridge_m4.py` reads 3 passed / 8 skipped. Profile corrected with the
rule: *a red-at-a-pinned-commit note is a fact about that commit, not about HEAD.*

### C-5 · The fork licence — **compliant**

Apache-2.0 restored with both copyrights, `NOTICE` stating the five modifications per
§4(b), README attribution. 1400 tests pass. Detach is now *safe* to request but not
required, and remains the Chair's call.

---

## Part 3 — the kernel's one red test `[ENVIRONMENTAL]`

`tests/test_adapters.py::Conformance::test_a_compliant_harness_passes_every_clause`
fails 4/5 on the `execute` clause:

> *the isolation boundary is absent, so a `[checks]` command in an agent-authored
> workdir executes with the kernel's own privileges.*

`holon doctor` confirms: `isolation.reach` and `isolation.broker_stale` both error.

This is not a code defect and not mine — I touched no kernel file. The refusal is
correct behaviour. Closing it needs `holon isolation apply --force` on this host, or
an explicit acceptance that the clause stays red.

---

## Sequencing

```
Now, no Chair input needed
  R-2.1  the per-repo register rows
  R-2.2  sync_engine_figures.py --write regenerates them
  R-2.3  the "every figure has a row" test

Waiting on the Chair (one line each)
  R-1    Mar 2023 - Present: inside Design Aesthetics, or independent?
  R-3    verify mysterium, or drop TypeScript?
  R-4    approve portfolio-measure (27 s daily)
  P-3    holon isolation apply, or accept 1 red?

Also waiting
  -        a PyPI token, or publish instagram-lyr yourself (built, 368 tests green)
```

---

## What I would do next, if it were my call

**R-2 first**, because it needs nothing from anyone and it is the mechanism that
would have caught four of the five defects found this week. A register generated from
the engine cannot drift from the engine.

**Then stop.** PLAN-15's metric was applications sent, PLAN-16 restated it, and two
independent reviewers said the same thing in the same words: at zero applications
sent, every hour spent on this substrate yields zero interviews. The substrate is now
in good shape — the corpus passes its gate, the figures resolve, the licence is
compliant, and the profile's remaining defect is one question away from being fixed.

That question is the highest-value thing in this document, and only the Chair can
answer it.
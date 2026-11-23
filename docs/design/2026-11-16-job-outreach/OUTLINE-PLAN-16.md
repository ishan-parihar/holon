# OUTLINE-PLAN-16 — close the gaps, collapse the redundancy, upgrade the operation

**Opened 2026-11-23.** Supersedes nothing; continues PLAN-15's thesis that the
apply layer fills but cannot submit, and adds the body of work the LinkedIn rounds
exposed.

**The premise this plan is built on.** PLAN-15 asked for *applications sent*. Two
context-pack rounds and four audits later, the honest reading is that a second
body of work sits underneath it: **the profile surface and the source of truth have
drifted apart, and every drift is a claim that reads as verified because a file
states it, verified nowhere.** That is the same defect class as the `1,190` tools
figure, the `31,102` tests figure, and the PyPI claim that returns 404.

**What this plan does not do.** It does not change the salary floor (Chair), does
not re-arm `talent-*` lanes, and does not send anything outbound.

---

## Part 0 — the two decisions in the Chair's brief, and the evidence on each

### D-1 — Deploy `instagram-lyr` to PyPI ✅ approved, executable

The profile claimed `instagram-lyr` on PyPI with `uvx instagram-lyr`; PyPI returns
404 for every normalisation of the name. The retraction is already in
`candidate-profile.yaml` (commit `e02ee1e`), with the measurement recorded.

**State of the artefact:** `agentic-utility/interaction-surfaces/instagram-lyr/`,
`name = "instagram-lyr"`, `version = "0.1.1"`, an `egg-info` present. It is
publishable once the suite is green.

| step | what | gate |
|---|---|---|
| 0.1 | `pytest` → currently **11 errors** on the home tree; must be green | blocks the build |
| 0.2 | `python -m build` → wheel + sdist | — |
| 0.3 | `twine check dist/*` | — |
| 0.4 | `uv publish` with an API token held at `0600` outside the repo | irreversible |
| 0.5 | `curl https://pypi.org/pypi/instagram-lyr/json` → **200** | the retraction is reversed only on proof |
| 0.6 | re-add `published_packages` with the verified install string, and a test asserting it resolves | the guard |

**Note on ordering.** Do **not** restore the `published_packages` row until 0.5
returns 200. A row restored on the strength of an upload is the same defect as the
one just removed.

### D-2 — Remove the fork tag on `linkedin-lyr` ⚠️ **blocked, and not for a curation reason**

The Chair's reasoning is sound as far as it goes: the work has diverged, and the
Obscura backend and the AXI CLI surface are the Chair's. But the evidence does not
support "modified original work", and there is a blocker that outranks it.

**Divergence, measured 2026-11-23:**

| measure | value |
|---|---|
| commits by **Daniel Sticker** (upstream) | **904** |
| commits by `ishan-parihar` / `Ishan Parihar` | **129** |
| commits by bots (github-actions, renovate) | 124 |
| tracked files | 230 |
| Python LOC | 54,262 |
| local commits ahead of `origin/main` | **1** |

So the tree is roughly **87% upstream, 13% Chair**. That is a fork with a real
contribution layer, not a work whose original is unrecognisable. "More token
efficient" is a property of the *CLI surface* (AXI/TOON output), which is genuinely
the Chair's — but it does not describe the 904 commits underneath it.

**The blocker: the licence.**

| | licence |
|---|---|
| upstream `stickerdaniel/linkedin-mcp-server` | **Apache License 2.0** |
| this repo's `LICENSE` | **MIT License, Copyright (c) 2026 ishan-parihar** |

Apache 2.0 §4 requires a derivative to retain the original copyright, patent,
trademark and attribution notices and to carry a copy of that licence. This repo's
`LICENSE` replaces the notice with a single line naming the Chair and switches the
licence to MIT. **That is a licence violation, and it is live today** — every click
through from a public repo reaches it.

**This matters for the job search specifically.** A recruiter or engineer who
follows `github.com/ishan-parihar/linkedin-lyr` sees an Apache-licensed upstream
relicensed as MIT under one name. That is the kind of finding that ends a candidacy,
and it is discoverable in one click — the same one-click test the curation round
applied to Featured links.

**Detaching the fork makes it worse, not better.** A fork carries GitHub's own
attribution line ("forked from …"), which is honest by construction. Detaching
removes that line and presents the tree as original — while the licence file still
misattributes it. Detach without fixing the licence first and the only thing
changed is that the honest signal is gone.

**The sequence that works:**

| step | what | why it precedes detaching |
|---|---|---|
| D-2.1 | Restore the Apache 2.0 `LICENSE`, keep the original notice, add the Chair's own copyright **as a contributor line** | §4 compliance |
| D-2.2 | Add a `NOTICE` or `THIRD-PARTY` file naming the upstream project and commit, and stating what changed | §4(b) "state changes" |
| D-2.3 | Add a `README` section crediting `stickerdaniel/linkedin-mcp-server` and naming the divergence (AXI CLI, Obscura backend, vendored updater) | the honest claim |
| D-2.4 | Open a GitHub support request to detach the fork, **citing the above as done** | GitHub will ask |
| D-2.5 | Re-run the Featured test: one click from a public repo must not surface a licence problem | the gate |

**The alternative, if detaching is refused or slow:** leave the fork attached and
make the divergence legible. A fork with a clear README section stating "this is a
fork of X, diverged for A/B/C" is a *better* signal to an engineer than a detached
repo with a thin claim. Forks are normal. Relicensed forks are not.

---

## Part 1 — remaining implementation gaps

Carried from PLAN-15 and the audit register, unchanged in substance.

| # | gap | owner | status |
|---|---|---|---|
| 1.1 | **B19** — recompute the real receipt count from the single ledger; I have reported both 37 and 54 | agent | open, must settle before any funnel claim |
| 1.2 | **B2** — `lint_resumes.py --all --strict` exits non-zero on `SKIPPED`, so a skip reads as a pass | agent | open, small |
| 1.3 | **B1** — approve `portfolio-measure` (`tsk_01M80F1WCYEQJD1WATPGB76C70`, `ready`, daily 03:15, 27 s). It writes the file `resume-figure-truth` reads; last success 2026-11-16. Until it runs, figure-truth stays `SKIPPED` and every number in the résumé corpus is unverified | **Chair** | waiting |
| 1.4 | **Own week** — a daily sourcing sweep and a follow-up sweep (PLAN-15 §7) | agent | open |
| 1.5 | **B16** — 60 labelled Noida postings for the classifier | **Chair** | waiting |
| 1.6 | **B34** — G1 live submit, first throwaway posting | **Chair** | waiting |
| 1.7 | **B35** — interpreter boundary ruling | **Chair** | waiting |

**The one that gates everything else is 1.3.** A skipped figure-truth check means
the résumé corpus has no verification, and 1.0 below rewrites the profile the corpus
feeds.

---

## Part 2 — redundancy consolidation

### 2.1 The three-source drift

Three artefacts describe the same person, and they disagree:

| source | what it owns | current drift |
|---|---|---|
| `candidate-profile.yaml` | the source of truth | **1 role**; `current_employment` says Self-Employed since 2023-07; `published_packages` retracted 2026-11-23 |
| live LinkedIn | the public surface | **3 roles**, all nested under `Design Aesthetics · Full-time · 7 yrs 4 mos`; `Principal AI Agent Architect` since Mar 2024 |
| résumé corpus (11) | the PDF that ships | 1,190 → fixed to 1,379 on 2026-11-23; `STAFF_ENGINEER_IC.md` opens `Staff Engineer` |

**Consolidate by rule, not by hand:** one file is the source of truth, the others
are generated or verified against it. The profile already claims this role. Nothing
checks it.

| step | what | gate |
|---|---|---|
| 2.1.1 | **Settle the employer question** (Chair): were Mar 2023 – Present inside Design Aesthetics, or independent? LinkedIn says nested; the profile says independent | blocks 2.1.2 and 2.1.3 |
| 2.1.2 | Add the Mar 2023 and Mar 2024 roles to `candidate-profile.yaml` with real dates and titles | the profile matches the live record |
| 2.1.3 | Strip `Principal` from LinkedIn and `Staff` from `STAFF_ENGINEER_IC.md` | L7, Hydrogen 2026-11-20 |
| 2.1.4 | Recompute `years_as_infra_builder` from the record (2.73 or 3.73, not the asserted 3.40) | no field asserts a date no role carries |
| 2.1.5 | A test that fails when the profile's roles disagree with the résumé corpus on titles or dates | drift becomes a red test |

### 2.2 The figure registry

Four figures were found wrong in one week: `1,190` tools, `31,102` tests, `17`
servers, and the PyPI package. Each was a claim a file stated and nothing checked.

| step | what |
|---|---|
| 2.2.1 | One registry of every public figure, with its population, its basis and its verification command. The provenance register exists; it is not the only place figures live |
| 2.2.2 | Every résumé figure resolves against it; `lint_resumes.py --strict` fails on an unregistered figure |
| 2.2.3 | `31,102` is either sourced or deleted. It has zero hits in the profile and no register row |

### 2.3 Dead and duplicate mechanisms

From the PLAN-14 hygiene list, still open and still worth deleting:

| item | what | cost |
|---|---|---|
| 2.3.1 | `capabilities/identity/sub-systems/professional/smoke.yaml` is a **decoy** — read only by `venture import`, while the real checks live inline in `holon.toml` | two files, one authority |
| 2.3.2 | `populate_resumes.py:399 RESUME_GATE="off"` | a gate that cannot fire |
| 2.3.3 | 4 × `.venv-render` references | environment-specific paths in a portable tree |
| 2.3.4 | `resume_variant` slash-joined string hiding 3 orphan variants | a string pretending to be a set |
| 2.3.5 | duplicate venv re-exec / gate callers / `verify_pdf()` called twice | one path, three spellings |
| 2.3.6 | document or delete `exemption_for`; `I-TRACTION.md` feeds nothing | dead config, dead doc |
| 2.3.7 | evidence reachability 0/966 | the ledger's evidence column resolves to nothing |

### 2.4 The résumé itself

Hydrogen's verified finding: `sourcehound` is **11/11 HTTP 404** (private repo, dead
public link) and still cited; `project-genome` is **0/11** (missing entirely);
Design Aesthetics appears **5/11** when it should be everywhere; LOC is demoted
wrongly. Fix the corpus, then the LinkedIn Featured picks follow from it.

---

## Part 3 — feature and operational upgrades

| # | upgrade | why now |
|---|---|---|
| 3.1 | **A TypeScript proof repo.** The headline claims `(Rust, Python, TypeScript)`; the verified green set is 100% Rust. `mysterium` (SvelteKit) has no verification in the pack. Either verify one TS repo or drop TypeScript from headline and skills | the curation round's only open audit gate |
| 3.2 | **`holon` green at HEAD.** Currently `508 passed / 1 FAILED` at `ec6f5ba` — a mini-YAML reader stripping backslashes that are literal inside single-quoted scalars. One test. Then `holon` becomes pinnable | one of the three Featured candidates is blocked on this |
| 3.3 | **`linkedin-lyr` suite.** `1,277 passed / 83 failed / 32 errors` — 83 failures. A red suite cannot be Featured | same |
| 3.4 | **`tdg-rust` de-legacy or archive.** Marked "Legacy but working"; it is not in the Featured three and should either be revived or explicitly retired | a Legacy label in a proof set is a question |
| 3.5 | **A profile-vs-corpus gate in CI.** The drift between the three sources is the recurring defect; a gate makes it a red test instead of a quarterly audit | the cheapest permanent fix on this list |
| 3.6 | **Deploy `instagram-lyr`, then make it a Featured candidate** | a live installable package is the strongest single proof a non-CS candidate can offer |

---

## Sequencing

```
P0  (do now, this week)
  2.1.1  the Chair settles the employer question          <-- blocks 2.1
  0.x    instagram-lyr green -> build -> publish -> 200   <-- D-1
  2.2.3  31,102 sourced or deleted
  1.2    lint --strict fails on SKIPPED                   <-- small, unblocks 1.3

P1  (before any application batch)
  2.1.2-2.1.5  profile roles, Principal/Staff, the drift test
  2.4    the résumé corpus fix
  3.2    holon green at HEAD

P2  (the fork decision, in order)
  D-2.1  Apache LICENSE restored
  D-2.2  NOTICE + stated changes
  D-2.3  README credit
  D-2.4  detach request  (only after D-2.1..3)
  D-2.5  the Featured one-click test

P3  (hygiene, opportunistically)
  2.3.1-2.3.7   the dead and duplicate mechanisms
  3.3, 3.4, 3.5
```

---

## What I need from the Chair

1. **The employer question (2.1.1).** Were Mar 2023 – Present performed inside Design
   Aesthetics, or as an independent practice? LinkedIn and the profile disagree, and
   every Experience rewrite waits on it.
2. **The fork sequence (D-2).** I recommend the licence fix *before* detaching. If
   you want to detach regardless, say so and I will — but the licence violation is
   live today whether or not the fork is attached, and it is one click from your
   public profile.
3. **`portfolio-measure` approval (1.3).** A 27-second daily job. Without it the
   résumé corpus has no verified figure.
4. **TypeScript (3.1).** Verify `mysterium`, or drop TypeScript from the headline?

---

## The standing rule

PLAN-15's metric was applications sent. It still is. This plan is the substrate
that makes the applications convert — but it is not the objective, and the
reviewer's arithmetic from two independent rounds has not been answered: at zero
applications sent, every hour spent here yields zero interviews.

**Execute P0, then send the batch. P1 and P2 can run while the batch is out.**
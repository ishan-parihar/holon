# OUTLINE-PLAN-8 — career-pipeline + identity foundations

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-21
**Supersedes for these subjects:** `OUTLINE-PLAN-7.md` §P3 (the résumé premise changed twice since) and
`OUTREACH-AUTONOMY-PLAN-1.md` §P1/P3.

---

## What the last two rounds established

Two Hydrogen rounds (2026-11-20, 2026-11-21) audited the corpus. Both produced verified findings; the
ones that restructure this plan:

| finding | verdict |
|---|---|
| Staff/Founding targeting | **indefensible.** Landing band is mid-level (3–4 YOE eq.), or entry-Senior on the **23.7%** of postings that admit equivalents |
| "AI-augmented builder" | **reads as a euphemism.** The corpus asserts the capability and never evidences it |
| strongest under-sold true claim | **charter-governed deterministic verification** — already built, absent from the corpus |
| profile vs Chair rulings | the profile drifted; three consumers drifted with it, twice |

And one fact that re-based everything: **Design Aesthetics is real employment since 2019-08**, so
`years_total` is **7**, not 3. Round 1's "arithmetically impossible" was computed from a record that
was itself wrong.

---

## P0 — The defect that keeps recurring: consumers drift from the source

This is the plan's first item because it is the *reason* the others keep coming back.

**Measured, twice, in consecutive rounds.** Round 1: `fit-spec.yaml` carried pre-ruling compensation
against a Chair-ruled profile. Round 2: I corrected the profile and **three consumers stayed stale** —
`candidate-profile.yaml` vs `archetype-alignment.yaml` (still "3 years") vs `fit-spec.yaml` (still
`relocation_ok: true`, still listing "Staff Engineer").

Each round I verified the file I edited rather than the files that read it. The L4 rule is not "does
the profile parse" — it is **"does every reader of the profile agree with it"**.

**Work:**
1. Enumerate every reader of `candidate-profile.yaml`. Known today: `fit-spec.yaml`,
   `archetype-alignment.yaml`, `positioning-matrix.yaml`, `core/fit.py` (scorer), `core/outreach.py`
   (proof picker), `page_density.py`, and the résumé corpus itself. Verify by grep, not by memory.
2. One guard test that loads the profile and asserts each consumer's copy of a shared fact matches.
   Extend `tests/test_fit_spec_matches_profile.py` from one pair to all of them.
3. **Mutation-verify it**: reintroduce each drift in turn and confirm a test fails. A guard that
   cannot fail on the defect it exists for is decoration.

**Effort:** small. **Value:** it is the difference between fixing a defect and retiring a class.

---

## P1 — The résumé rewrite: stop leading with LOC

**The measurement, current bytes:**

| variant | Design Aesthetics | project-genome | holon | sourcehound | LOC-bearing lines |
|---|---|---|---|---|---|
| AI_INFRASTRUCTURE | ✓ | **0** | ✓ | **✓** | 10 |
| AI_TRAINING | ✓ | **0** | ✓ | **✓** | 11 |
| API_MICROSERVICES | **—** | **0** | ✓ | **✓** | 9 |
| FOUNDING | ✓ | **0** | ✓ | **✓** | 8 |
| MCP_CONTRACT | **—** | **0** | **—** | **✓** | 9 |
| MCP_PROTOCOL | **—** | **0** | **—** | **✓** | 7 |
| PLATFORM | ✓ | **0** | ✓ | **✓** | 8 |
| PYTHON_LLM | **—** | **0** | ✓ | **✓** | 12 |
| RAG_BACKEND | **—** | **0** | ✓ | **✓** | 6 |
| RUST_SYSTEMS | ✓ | **0** | ✓ | **✓** | 10 |
| STAFF_IC | ✓ | **0** | ✓ | **✓** | 10 |

Three facts fall out, none of them ambiguous:

1. **project-genome is in 0 of 11 variants** — the artefact Hydrogen named as half the strongest true
   claim in the portfolio.
2. **`sourcehound` is in 11 of 11** — and it is a **removed private repository**. Every résumé
   carries a dead proof link a stranger cannot open.
3. **Design Aesthetics is missing from 5 of 11** — including `MCP_PROTOCOL_ENGINEER`, which Hydrogen
   specifically flagged. Four of those five are also the variants that would be sent for the roles
   the evidence supports.

**Work, per variant:**
- Remove `sourcehound` as a proof link (11 files). Either replace it with a public artefact of equal
  weight or drop the line. Do not leave a 404.
- Lead the proof block with **bounded authority and deterministic replay**, not LOC. The claim to
  lead with is the one the artefacts already support: *charter-governed departments, measured test
  gates at pinned commits, byte-identical deterministic output.*
- Demote LOC to a supporting line. 593,080 lines reads as bloat to exactly the screener we need.
- Add Design Aesthetics to the 5 variants missing it — as employment with its 2019-08 start, never as
  a source of revenue or client figures nothing evidences.
- Add project-genome wherever holon already appears (10 variants).

**Effort:** the largest item here. **Value:** this is the only item that changes what a stranger sees.

---

## P2 — The variant roster: 11 is too many, and 3 are orphans

Measured last round: `AI_TRAINING`, `RAG_BACKEND` and `API_MICROSERVICES` are named by **no**
position_family and **no** scorer role. Two of the three are the variants the employer-POV screen
scored **NO**.

An orphaned variant is not a bookkeeping slip. It is a variant that reached the corpus without a
family ever agreeing to send it.

**Work:** delete or claim each orphan. `RAG_BACKEND` additionally asserts LangGraph/AWS/K8s depth that
`archetype-alignment.yaml`'s own `forbidden` block bans as unsourced — so it is not merely orphaned,
it is non-compliant.

**Effort:** small. **Value:** the corpus stops carrying documents nobody would send.

---

## P3 — The three-way role alignment, and the schema defect that hides it

The matrix joins variants with `" / "` inside a single string:
`resume_variant: "MCP_PROTOCOL_ENGINEER / MCP_CONTRACT_ENGINEER"`. No mechanical comparison can match
that against a filename, which is precisely why the orphan drift was invisible to anything but a
reader.

**Work:**
1. Make `resume_variant` a **list**, so the corpus, the matrix and the scorer can be diffed.
2. Reconcile the three role vocabularies — matrix families, `fit-spec.yaml` roles, résumé files —
   into one assertion in the P0 guard.
3. Drop `Founding Engineer` or justify it; the review found the $230k+ founding band overreaches, and
   a variant kept for a band we are not targeting is a document with no route.

**Effort:** small, but it must follow P0 or it has nothing to assert against.

---

## P4 — What the corpus cannot say, and must not fake

Hydrogen's legibility verdict has a corollary worth writing down: **the corpus has no failure modes,
no design trade-offs, no load decisions.** Those are exactly what separates an engineer from a
prompt-operator, and they are the one thing LOC cannot substitute for.

But they cannot be invented, and the traction numbers (1 external PR, 17 downloads, 0 dependents)
cannot be conjured either.

**So this item is a decision, not a task.** Options:
- **(a)** Write the trade-off and failure-mode content from material that genuinely exists — the
  pinned-commit gates, the tmpfs/gateway block that scoped operant to 5,537 binaries, the deterministic
  replay work. These are real and evidenced.
- **(b)** Leave the corpus as an honest span-of-work document and target only employers who screen on
  work samples rather than outcomes.
- **(c)** Both: (a) for the variants that carry it, (b) as the targeting rule.

**Recommendation: (c).** It is the only option that does not require a fact we do not have.

---

## P5 — The measurement loop is decorative

`I-TRACTION.md` is generated, correct, and **feeds nothing**. No résumé reads it, no scorer weights
it, no gate consults it. `page_density.py` lints prose at a path the corpus no longer lives at.

**Work:** either wire the traction figures into the proof block as a dated reading, or state plainly
in the matrix that adoption is unmeasured-because-absent and stop generating a file nothing reads.
The first is better if the numbers ever move; the second is honest now.

---

## P6 — Carried from earlier plans, still open

| item | state |
|---|---|
| **G1** supervised live submit | needs the Chair; 1,103 attempts, **0 confirmed** |
| **G6** kill-browser drill | needs the Chair; a crashed driver can record `submitted` |
| evidence reachability | **0 of 966 paths readable**; re-running is the only forensic path |
| 99 unconfirmed rows | all carry a `job_url`; one page load each |
| status vocabulary | 9 rows across 7 ad-hoc statuses; `submitted-unconfirmed` is a silent near-miss |
| second `professional/` tree | pre-correction figures (operant `503,009` vs `593,080`); archive, do not merge |
| 48 dirty kernel files | peer work; the launcher runs the working tree |

---

## Suggested order

1. **P0** — the consumer-drift guard. Nothing else stays fixed without it.
2. **P1** — the résumé rewrite. The only item that changes what a stranger sees.
3. **P2** — the orphan roster.
4. **P3** — the schema fix and the three-way assertion.
5. **P4** — the Chair's decision, then (a) or (c).
6. **P5** — wire or retire the traction file.
7. **P6** — opportunistically; G1/G6 when the Chair has 40 minutes.

---

## What I need from the Chair

1. **P4** — (a), (b), or (c). This is the only item that changes the *content* rather than the wiring.
2. **G1 + G6** — 40 minutes. Everything downstream inherits the confirmation gap until then.
3. **Confirmation on Design Aesthetics** — would a stranger telephoning the firm confirm your role and
   title? It is the last fact gating P1.
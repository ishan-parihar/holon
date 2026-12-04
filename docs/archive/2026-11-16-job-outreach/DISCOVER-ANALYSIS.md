# The `discover` Question — Answered from Data

**Date:** 2026-11-16 · **Source:** all 571 items in `career-pipeline/kb/items`, read
read-only via `kb.py --json list --domain job --limit 100000` (with the decision-log shim
fix applied in a scratch tree; see `PHASE-0-PATCHES.md`).

---

## TL;DR

`discover` returns 0 because its predicate demands `phase ∈ {0,1}`, and **no item in the
entire KB has ever been in phase 0 or 1**. The real distribution is `{2:346, 3:155, 4:68, 5:2}`.

This is not a plumbing bug — it is a **phase-model mismatch**. The data was written by a
producer that starts items at phase 2, while the FSM's entry gate expects phase 0.

**More importantly: the pipeline does not need `discover` to be useful right now.**
There are already **22 items that are new + have a draft + score ≥70** — fully written,
targeted, remote, AI-agent roles at 79–100 match score. They are blocked by bookkeeping,
not by quality. That is the highest-value work available and it requires no new sourcing.

**And (round 11) `discover` should not be "fixed" at all** — see §6. It is a deliberate
no-op in `engine_loop.py`, so changing its predicate moves a number and nothing else.
`discover: 0` is a correct report about a vestigial phase.

---

## 1. Why discover is 0 (the mechanism)

```python
"discover": {"required": [], "predicates": [
    lambda m: (m.get("phase") in (0, 1) or not m.get("phase")) and m.get("status") == "new"]},
```

- 65 items are `status == "new"`.
- Their phases: **45 at phase 3, 20 at phase 2**.
- Phase 0/1 count in the entire KB: **0**.

So the conjunction is unsatisfiable. `score` has the same defect in mirror image: it needs
`phase == 1 or phase is None`, and no item qualifies.

**Conclusion:** phases 0 and 1 are vestigial. The producer (`opportunity-recon`) writes
phase 2+; the consumer (FSM) reads phase 0/1.

---

## 2. What the data actually supports

Full predicate results over 571 items:

| phase | predicate | matches | verdict |
|---|---|---|---|
| discover | phase ∈ {0,1} + status new | **0** | unsatisfiable — no phase 0/1 exists |
| score | phase == 1 or None | **0** | unsatisfiable — same reason |
| enrich | match_score ≥ 70 | **209** | works (capped to 200 by default limit) |
| apply | draft + status/application_status/listing_type gates | **155** | works |
| track | contacted_date + no reply | **61** | works |
| outcome | offered+amount/url or rejection_reason | **42** | works |

### Phase × status matrix

| phase | statuses present |
|---|---|
| 5 | negotiating 1, closed-lost 1 |
| 4 | closed-lost 45, stale 10, applied 4, superseded 3, email-fallback 3, rejected 2, negotiating 1 |
| 3 | stale 61, **new 45**, applied 18, skipped 13, closed-lost 8, superseded 4, rejected 2, email-fallback 2, closed 1, archived 1 |
| 2 | stale 269, **new 20**, skipped 14, closed 13, closed-lost 9, email-fallback 8, rejected 7, superseded 3, archived 2, contacted 1 |

Note phase 2 is dominated by `stale` (269 of 346) — that is the graveyard, not a queue.

---

## 3. The opportunity: 22 items ready to apply *right now*

`status == new` **AND** draft non-empty **AND** `match_score ≥ 70`:

| score | role |
|---|---|
| 100 | Founding Engineer, Agent and Data Systems @ Tenor |
| 100 | Founding Engineer @ Limrun |
| 100 | Senior AI Engineer @ Harnham |
| 100 | Software Engineer 5 – Agent Platform, AI Platform @ Netflix |
| 93 | AI Engineer (US) @ Nexus Black |
| 93 | Applied AI Engineer @ WorkOS |
| 93 | Senior Staff Software Engineer, Agentic Systems @ Moveworks |
| 93 | Software Engineer, AI Agents @ People In AI |
| 89 | Senior Gen AI Engineer – 100% remote @ Motion Recruitment |
| 85 | Forward Deployed Engineer @ Linro |
| 85 | Senior AI Engineer, Agentic Systems @ AI Technology Partners |
| 83 | Forward Deployed Solution Engineer – Applied AI FDE @ ServiceNow |
| 83 | Staff Software Engineer @ Realtor.com |
| 80 | Applied AI Engineer, Beneficial Deployments @ Anthropic |
| 79 | Agent Engineer – US Remote @ TRM Labs |
| … | (22 total) |

**Geography check:** 22 of 22 are clear. A substring check for Indian cities in
title/location/client finds only 7 India-employer items in the whole KB, and **0 of them
are `status=new`** (see §7). None of the ready list is India-based.

**Recency:** 42 of the 65 `new` items were created in 2026-11, 23 in 2026-10. These are
weeks old, not years. Some postings will have closed; the first action is verification,
not blind send.

---

## 4. The real constraint: outreach quality, not volume

225 items carry a draft. Analysis of those drafts:

- **223 distinct drafts / 225** — so not a single repeated template. Good.
- **191 / 225** include the client name. Good.
- **168 / 225** are over 80 words. Good.

**But the 22 ready-to-apply items split sharply in two:**

| | count | shape |
|---|---|---|
| **Mail-merge** (<60 words) | **16** | identical skeleton, 29–42 words, two substitutions |
| **Genuinely tailored** (≥60 words) | **6** | 130–199 words, company-specific, evidence-led |

The mail-merge shape:

```
Subject: ai agent for the <title>

Hi, <Client>'s <title> caught my eye.
Most relevant proof: operant (…/operant); holon (…/holon)
Would a short conversation be useful?

- Ishan
```

That is ~35 words with two substitutions. It reads as mail-merge, and it is the single
thing most likely to be ignored — against a market that now asks for *"actually built and
shipped agents that perform real work."*

The six tailored drafts are the opposite, and they prove the capability exists in-house:

> Hi Linro team, — Most cloud-security tooling tells you what broke after the fact. Linro
> enforces intended state instead — MCP and pre-commit hooks, blast-radius simulation
> blocking bad changes pre-ship. When AI agents change infrastructure, guardrails must live
> in the agent's own path. … My proof is public: 67 public repos, 20+ MCP servers, 1,300+
> tools, 30,000+ tests.

That is the message that gets a reply. **The task is not "write more drafts" — it is
"make the short 16 as good as the long 6."** The prompt that produced the good ones should
be found and made the default.

(Note: 30,000+ tests in that draft vs. the 5,537 verified / 7,168 inherited figure in the
profile — the same claim-integrity problem the resume audit found. It appears in outreach
copy too.)

---

## 5. The funnel, stated honestly

From the 571 items:

| stage | count |
|---|---|
| ever contacted (`contacted_date` set) | **66** |
| ever applied (`application_status` in applied/submitted/sent) | **18** |
| offers | **0** |
| rejections recorded | **42** |

And from `acquisition_strategy.json`: ~3,123 leads → ~11 replies → **0 wins** across ~150
domains, last updated 2026-11-09.

So the honest read is **not** "the pipeline is broken and needs rebuilding." It is:

> The pipeline has produced 66 real contacts and 18 real applications, and 0 offers,
> from a corpus of 3,123 leads — with a mail-merge opener and a 0/42 offer-to-rejection
> record. The machinery works. The *message* and the *targeting* do not.

---

## 6. RETRACTED (2026-11-16, round 11) — do not "fix" discover

**The recommendation below is withdrawn.** It was wrong, and applying it would have
been a no-op with a side effect: the exact anti-pattern this audit documents.

`departments/career-pipeline/scripts/engine_loop.py:26-30`:

```python
def phase_discover(domain, items):
    """No-op pass: any 'new' item is in discover phase. P1 just records."""
    return "discover is source-agnostic; new items already enqueueable", 0
```

`phase_discover` **ignores its `items` argument entirely** and returns a constant. So
changing `EVIDENCE["discover"]` would alter what `fsm_phase_evidence` reports while
`engine_loop.py --phase discover` still returns 0. A changed number, unchanged behaviour.

### The phase model is legacy, not broken

| phase | implementation | live? |
|---|---|---|
| `discover` | deliberate no-op | vestigial |
| `score` | real (`score_lead.py`) | nothing to do — **571/571 items already carry `match_score`** |
| `enrich` | real (`enrich_drafts.build_plan`) | **the actual entry point** |
| `apply` | real | live |
| `track` | real | live |
| `outcome` | real | live |

Items reach the queue through `enrich_drafts.build_plan`, which reads `candidates()` and
briefs directly. It never consults `discover` or `score`.

So `discover: 0` and `score: 0` are **correct reports about vestigial phases**, not
evidence of a dead pipeline. The only real consequence is that a smoke check asserting
"discover must be non-zero" would be a false alarm — and none does.

### What is still worth doing

Leave the predicates alone. If the phase model is ever cleaned up, delete `discover` and
fold `score` into `enrich` rather than re-pointing them at data that no longer matches
their assumptions.

## 6b. SUPERSEDED — the original recommendation (kept for the record)

Three options, in the order I would take them:

**Option A — do nothing to `discover` this week (recommended).**
Work the 22 ready items by hand. This produces real signal (does a better message get
replies?) within days, without touching the FSM.

**Option B — redefine `discover` to match the producer.**
```python
"discover": {"required": [], "predicates": [
    lambda m: m.get("status") == "new" and not m.get("outreach_draft")]},
```
i.e. "new work that has not yet been drafted." That is what a discovery phase *means* in
this data model, and it yields 20 items today (65 new − 45 already drafted).

**Option C — renumber the phases.**
Map 2→0 and 3→1 across 571 items. Cleanest conceptually, but a 571-row data migration
with no transactional store (JSONL + markdown) and no lock. I would not do this before
the message problem is solved.

**Do not** simply relax the predicate to `status == "new"` alone — that would enqueue 65
items, 45 of which already have drafts, and re-enqueueing drafted work is exactly the
double-contact class the `apply` guard was written to prevent (JE-FSM, 2026-09-06).

---

## 7. Separate finding: scoring is not enforcing the geography filter

`fit-spec.yaml` declares `geography.excludes: [IN]` with `hard_filter: true`. The scorer
matches on keywords (`agentic-ai`, `remote`, `operator`) and never reads the location field
against the exclude list. A Chennai-based DevRev role scored **100** — higher than every
legitimate target.

**But I need to correct the severity I first assigned this.** Checking the 7 genuine
India-*employer* items (India city in title/location/client):

| score | status | role |
|---|---|---|
| 100 | email-fallback | Forward Deployed AI Strategist {Chennai} @ devrev |
| 85 | stale | Senior SWE, AI Framework Integrations @ MongoDB (Gurgaon) |
| 45 | stale | Senior Forward Deployed Engineer @ Databricks (Bengaluru) |
| 40 | stale | Principal SWE, Agentic Systems @ Zscaler |
| 40 | stale | Senior SWE, Atlas Agent Engine @ MongoDB (Gurugram) |
| 15 | stale | Agentic AI Engineer @ Elastic (Bangalore) |
| 15 | stale | Applied AI Architect @ Anthropic (Bangalore) |

**0 of 7 are `status=new`.** They are all already terminal (`email-fallback` or `stale`),
so they are *not* polluting the ready queue. The filter is genuinely broken — a 100 for a
Chennai role is indefensible — but it is a **latent** defect, not an active one, and it
should not be the first thing fixed.

(An earlier draft of this section claimed these were entering the queue. They are not. The
lesson is worth stating: a keyword match on "india" also catches "Remote India", which is
a *valid* target for this candidate — so the fix must key on the employer's location, not
on a substring of the row.)

---

## 8. What I still cannot do

All of the above is read-only analysis. Applying any of it requires write access to
`/home/ishanp/holon`, which I do not have. The patches are written and verified in
`PHASE-0-PATCHES.md`; the analysis above is ready to act on the moment that access exists.
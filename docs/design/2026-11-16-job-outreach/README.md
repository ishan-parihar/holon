# 2026-11-16 — the job-outreach pipeline audit

> **STATUS: REPAIRED AND APPLIED.** See `CONTEXT-REPORT.md` for the current state.
> The repair described here was applied to the live instance at 2026-11-16 ~11:40 IST;
> `phase-evidence --domain job --phase enrich` returns 209 (was 0).

Status: **diagnosed, repaired in rehearsal, awaiting the one write that applies it.**
The instance is `~/holon` (read-only to an agent shell); the fix is verified in
`apply.sh` against a copy of the real tree.

## Read in this order

| file | what it answers |
|---|---|
| `PHASE-0-PATCHES.md` | **the repair.** Four coupled defects, the exact diff, the proof, §7b the monitor patch, and §8 what the rehearsal did *not* prove. Start here. |
| `engine_lib.patch` | the repair diff (roots + caps), applies with `patch -p0` |
| `engine_lib-monitors.patch` | the optional monitor diff (honest exit codes + `check-schedule`) |
| `decision_log.py.new` | the import-safe shim, installed into both departments |
| `apply.sh` | applies, verifies, idempotent, prints its own rollback |
| `addressability.py` | the missing visa gate: `report` / `check` / `write` |
| `DISCOVER-ANALYSIS.md` | why `discover` and `score` stay 0 — and (round 11) **why they should be left alone**: a no-op phase's predicate moves a number, not behaviour. |
| `LIVE-VERIFICATION.md` | the 22-item "ready" queue checked against the live web: 16 open, 6 dead, and the visa filter that matters. |
| `SOURCING-AT-SCALE.md` | 31 jobs at scale: 2 will sponsor, 17 are US-citizen-only. Addressability, not volume. |
| `DRAFT-QUALITY-REGRESSION.md` | why drafts got worse on a date: the deterministic rewrite of Oct 2026. |
| **`CONTEXT-REPORT.md`** | **current state after the repair, plus the offers/negotiation/liveness gap audit.** |
| **`OPERATIONAL-CONTEXT.md`** | **THE HANDOFF. Everything live, everything broken, everything waiting on the Chair. Start here.** |
| **`POSITIONING.md`** | Grounded project briefs and the marketing/sales schema (mental-model-atlas). Corrects operant's crate and tool counts. |
| **`BROWSEROS-RED-TEAM.md`** | BrowserOS neo red-team, incl. the unauthenticated public-tunnel incident and its fix. |
| **`SALARY-FLOOR-RESEARCH.md`** | Verified H-1B prevailing-wage data by metro, and what the floor should be. |
| **`MODEL-LANE.md`** | d3-nano is the decision model; what changed and what was deliberately left. |
| **`IMPLEMENTATION-REPORT.md`** | **the four sub-departments: built, wired into CI/CD, verified — and the four alignment questions.** |
| `ADDRESSABLE-ROLES.md` | the three roles worth an application, with two drafts written to their actual requirements. |
| `RESUME-AI_INFRA-CORRECTED.md` | the resume with every figure re-derived from the profile; six stale claims removed. |

## Apply it

```sh
cd ~/holon   # or run against a copy first
D=docs/design/2026-11-16-job-outreach
$D/apply.sh --check                # verify, change nothing
$D/apply.sh                        # repair + verify   (expect: enrich 209)
$D/apply.sh --with-monitors        # + make the monitors able to fail
```

`apply.sh` is idempotent, backs up to `*.bak-phase0` once (pristine), and prints its own
rollback line. Acceptance is `phase-evidence --domain job --phase enrich` printing
**209 items**, not 0.

## The addressability gate

`visa_eligible` is born `True` in `kb/kb.py:121` and **nothing ever recomputes it** —
a grep for any assignment from a computation returns nothing. 563 of 571 items read
`true`, including US-only roles that publicly say "US citizen/visa only".

`capabilities/lead-score/score_lead.py` already computes the answer
(`SPONSOR_RE`, its negation guard, `US_ONLY_ONSITE_RE`) but only as a +10/-20 nudge
on the score, never written back. So the pipeline captures roles it cannot convert,
scores them highly, and spends human review time on them.

`addressability.py` computes the field and reports or writes it:

```sh
addressability.py report --min-score 70   # what the queue really looks like
addressability.py check --text "..."      # classify one posting
addressability.py write                   # persist (needs the repair first)
```

On the live queue today: **206 stored `true`, but only 39 have any evidence** —
169 are unsubstantiated, and the classifier caught `Axmed` ("No visa sponsorship")
sitting at `true`. Honest answer for those 169 is `unknown`, not `true`; the fix at
source is for recon to capture the structured `sponsorsVisa` field WorkAtAStartUp
publishes (see `SOURCING-AT-SCALE.md`).

## The one-line version

The pipeline was not short of leads. It was reading a directory the 2026-11-12 ventures
migration had emptied, through a shim that executed a CLI on import and killed the KB
before it could answer — so every FSM phase reported 0 while the invariants reported OK.
Four defects, one repair, verified end to end.

Three things remain outside the repair: `check-drift` is still a tautology that should
be repointed or retired, the outreach drafts regressed to a template in Oct 2026
(`DRAFT-QUALITY-REGRESSION.md`), and sending anything needs the Chair's approval.
`discover`/`score` need **nothing** — round 11 retracted that recommendation: they are
no-op phases, and changing their predicates would move a number and nothing else.
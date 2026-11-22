# VERIFICATION — every reviewer finding, re-checked against live evidence

Method: each finding was re-derived from the artefact it cites. The reviewer's four
pack-defects were checked first, because a pack defect invalidates the round.

## Verdict: the reviewer was right on all four pack defects. My D2 was wrong.

---

## V1 — D2 vs D3: the reviewer is RIGHT, my delta was WRONG `[RETRACTED]`

**What I claimed.** `hasExperience: false, hasEducation: false, hasSkills: false`,
from `##` heading extraction on the profile page.

**Why it was wrong.** I read the profile root, which lazy-loads its sections, and
concluded the sections were absent. The reviewer spotted the contradiction with D3:
the top-card current-position pill is foreign-keyed from an active Experience entry,
so it cannot render with zero Experience entries. It was right.

**What the live evidence shows.** `/details/experience/` carries **three** positions,
all at Design Aesthetics:

| position | dates | duration | mode |
|---|---|---|---|
| Principal AI Agent Architect & Systems Engineer | Mar 2024 – Present | 2 yrs 9 mos | Hybrid |
| Creative Technologist & Algorithmic Systems Developer | Mar 2023 – Mar 2024 | 1 yr 1 mo | On-site |
| Lead Spatial Systems Designer & Architectural Project Manager | Aug 2019 – Mar 2023 | 3 yrs 8 mos | On-site |

Company line: `Design Aesthetics | Architecture and Interiors · Full-time · 7 yrs 4 mos · Noida`.

`/details/education/` carries **three** entries: IGNOU (BA Psychology Honours,
Jul 2025 – Jun 2028), Sharda University (B.Arch, Jul 2016 – Aug 2018), Rainbow
English School (2003–2015).

`/details/skills/` carries at least nine: Artificial Intelligence, Rust, System
Architecture, Model Context Protocol, Multi-agent Systems, Agentic Workflows,
Cognitive Architecture, Prompt Engineering, Applied Machine Learning, LLM Evaluation.

**Consequence.** Sections 1, 5 and 6 of the reply are built on a false premise.
Their *recommendations* mostly survive — adding Featured links, an About section and
a Skills section is still right — but the claim "the profile does not appear in
Recruiter search because it has no structured sections" is **void**. The sections
exist and are indexed.

**Root cause in my method.** I ran a heading extraction against a lazy-loaded page
and reported absence from a viewport that had not loaded. Absence of evidence in a
partial read is not evidence of absence.

---

## V2 — the fourth numeric claim: the reviewer is RIGHT `[CONFIRMED]`

**What I claimed.** "Three numeric claims" in the headline: 48, 17, 1,190.

**What is there.** Four: 48 repos, 17 MCP servers, **1,190 tools, 31,102 tests**.

**Is 31,102 sourced?** No. `grep` for `31,102` across
`candidate-profile.yaml` returns **0 hits**. It appears in the résumé corpus
(`AI_INFRASTRUCTURE_ENGINEER.md` and others) but has no row in the provenance
register and no profile field.

The reviewer's arithmetic — summing the green per-repo counts in E-STATE to ~7,708,
against 31,102 asserted — is the right shape of objection even though its inputs came
from a slice I built. **Verdict: 31,102 is unsourced and violates L4.** My "three
claims" count was wrong because I transcribed the headline incompletely.

---

## V3 — the repo denominators: the reviewer is RIGHT `[CONFIRMED]`

`repos_public: 48` (non-fork, measured 2026-10-30). `mcp_servers_built: 21` over
"74 published repos". `mcp_tools_total: 1,379` over "21 of 76 repos".

A reviewer inspecting 48 public repos cannot verify an aggregate over 74 or 76. The
profile's own comment says a per-server count is the sharper claim. **Verdict:
confirmed — do not publish the 74/76-population aggregates as if they were
public-GitHub figures.**

---

## V4 — C-LAW's "9 NCR cities": the reviewer is RIGHT `[CONFIRMED]`

My C-LAW said "India + 9 NCR cities". The profile lists 6 NCR cities (Noida,
Greater Noida, Ghaziabad, Gurugram, Faridabad, Delhi) plus Bengaluru, Hyderabad and
Pune — which are **not** NCR. The count 9 is right; the label is wrong.

---

## V5 — the substantive recommendations, re-checked

| # | recommendation | verdict |
|---|---|---|
| 1 | Replace the headline | **adopt** — three of four figures are wrong or unsourced |
| 2 | Cut "AI-augmented" | **adopt** — reasoning holds independently of D2 |
| 3 | Invert the top-card current position | **adopt, with a correction** — see below |
| 4 | Add About, Featured links, Skills | **adopt** — but Skills and Experience already exist, so this is curation not creation |
| 5 | Remove `Prompt Engineer` from Open-to-Work | **adopt** — it down-levels |
| 6 | Don't publish 21/1,379 until the public subset is separated | **adopt** |

**The correction to #3.** The reviewer framed the fix as "add Experience and invert
the dropdown". Experience exists. What is actually wrong is different and worse:

**The profile already carries the title `Principal AI Agent Architect & Systems
Engineer` — which C-LAW L7 rules indefensible for this profile.** Hydrogen ruled
Staff/Principal indefensible on the 23.7% of postings admitting equivalents. The
live profile has claimed Principal since Mar 2024. That is a live violation of the
operator's own law, not a missing section.

**And the tenure arithmetic changes.** The AI-infrastructure line is `Mar 2024 –
Present` = 2 yrs 9 mos, not the 3.40 years `years_as_infra_builder` claims. The
`Creative Technologist` role (Mar 2023 – Mar 2024) is a bridge. So "3 years as an
infrastructure builder" is generous — the defensible figure is **2 yrs 9 mos** as an
AI agent architect, or 2 yrs 9 mos + 1 yr 1 mo if the creative-technologist year
counts as AI work.

---

## What the review got right that I did not ask it

It answered the meta-question first and said **yes, this is displacement** — with the
conversion arithmetic (`interviews = N_applied × P(screen | applied)`; at
`N_applied = 0` every hour spent lifting `P(screen)` yields zero), and the
avoidance trail: eight internal hygiene cycles inside the 40-day zero-send window.

It then imposed a stopping rule — **60 minutes, load-bearing fixes only, then ≥10
applications in 24 hours, and no more profile work until 20–30 are out** — and named
its own falsifier.

That is the most useful thing in the reply, and it is a rejection of the premise I
built the round on.

---

## V6 — the finding nobody asked for: two live law violations `[CONFIRMED]`

Verifying V5#3 surfaced something the round was not scoped to find.

**C-LAW L7 says** Staff/Principal titles are indefensible; the landing band is
mid-level, or entry-Senior on the 23.7% of postings admitting equivalents. That
matches Hydrogen's 2026-11-20/21 ruling verbatim (`OUTLINE-PLAN-8.md:17`).

**The live profile claims:**

```
Principal AI Agent Architect & Systems Engineer
Mar 2024 - Present · 2 yrs 9 mos · Hybrid
Design Aesthetics | Architecture and Interiors
```

That title has been live since Mar 2024. It violates the operator's own law, on the
surface every applicant sends recruiters to verify against.

**And a résumé variant does the same:** `STAFF_ENGINEER_IC.md` opens
`Staff Engineer · AI Infrastructure · Systems Architecture`. One of the 11 variants
carries a title the corpus ruled indefensible.

**Two further contradictions with `candidate-profile.yaml`:**

| field | profile says | LinkedIn says |
|---|---|---|
| title | `Independent AI Infrastructure Builder` | `Principal AI Agent Architect & Systems Engineer` |
| since | `2023-07` | `Mar 2024` (senior line); `Mar 2023` (first AI-adjacent line) |

**Tenure, recomputed.** `years_as_infra_builder: 3` (3.40 from 2023-07) is generous
against the live record:

- Principal AI Agent Architect, Mar 2024 – Present = **2 yrs 9 mos**
- Creative Technologist & Algorithmic Systems, Mar 2023 – Mar 2024 = **1 yr 1 mo**
- Lead Spatial Systems Designer, Aug 2019 – Mar 2023 = 3 yrs 8 mos (architecture, not AI)

So the defensible AI-infrastructure claim is **2 yrs 9 mos** as an AI agent architect,
or **3 yrs 10 mos** if the creative-technologist year counts. `years_total: 7` is
unaffected and confirmed (Aug 2019 – Present = 7 yrs 4 mos on LinkedIn's own
company line, against 7.31 computed from the profile).

**Verdict.** The round found a live violation of the operator's law that predates it
by 20 months, in the one place it does the most damage.

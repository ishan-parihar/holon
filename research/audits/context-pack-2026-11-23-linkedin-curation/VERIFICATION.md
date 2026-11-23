# VERIFICATION — the curation round, checked against live evidence

## Verdict: the reviewer caught three more defects in my pack. All confirmed.

---

## V1 — "nine are public and verified" was wrong `[RETRACTED]`

**What my prompt claimed:** "Twelve projects exist; nine are public and verified."

**What I had actually checked:** `curl` HTTP 200 on nine GitHub repos. That proves
**public**, not **verified**. I collapsed two different properties into one word.

**What the reviewer found auditing all 12 `key_projects`:**

| class | count | repos |
|---|---|---|
| green test suite, commit-pinned | **5** | operant, scorestrata, tdg-rust, deckmill, project-genome |
| verified non-test claim | **2** | openscript (113 MCP tools), switchpost (26 platforms) |
| **red at HEAD** | 1 | holon (`508 passed / 1 FAILED` at `ec6f5ba`) |
| **public fork, unpublished** | 1 | linkedin-lyr |
| **zero verification in pack** | 3 | mysterium, mindstrata, c-suite-agents |

Only **7** are non-fork with any verified claim. Only **5** have green suites, and
one of those (`tdg-rust`) is marked "Legacy but working".

---

## V2 — linkedin-lyr is a fork: CONFIRMED `[CERT]`

```
GET api.github.com/repos/ishan-parihar/linkedin-lyr
  fork=True   private=False   pushed=2026-11-04
```

A fork is not your work to present as your own. The reviewer's exclusion stands.

---

## V3 — a NEW defect: the profile claims a PyPI package that does not exist `[CONFIRMED]`

**`candidate-profile.yaml` `published_packages`:**

```yaml
published_packages:
  - name: "instagram-lyr"
    platform: "PyPI"
    install: "uvx instagram-lyr"
```

**Live check:**

| name | PyPI |
|---|---|
| `instagram-lyr` | **404** |
| `instagramlyr` | **404** |
| `ishan-instagram-lyr` | **404** |
| `linkedin-lyr` (reviewer's claim) | **404** |

`uvx instagram-lyr` cannot work. The profile — the source of truth every screen
reads — advertises a package nobody can install. This is the same class of defect as
the `1,190` tools figure: a claim that reads as verified because a file states it,
verified nowhere.

**Fix:** delete `published_packages`, or publish the package. Do not leave the claim.

---

## V4 — the employer structure is genuinely unreconciled `[CONFIRMED]`

Live LinkedIn nests all three positions under one employer line:

```
Design Aesthetics | Architecture and Interiors · Full-time · 7 yrs 4 mos · Noida
  ├─ Principal AI Agent Architect & Systems Engineer   Mar 2024 – Present
  ├─ Creative Technologist & Algorithmic Systems Dev   Mar 2023 – Mar 2024
  └─ Lead Spatial Systems Designer & Architectural PM  Aug 2019 – Mar 2023
```

`candidate-profile.yaml` says:

```yaml
current_employment: {status: self-employed, title: Independent AI Infrastructure
                     Builder, company: Self-Employed, since: 2023-07}
roles:
  - {title: Business Development & Infrastructure Lead, company: Design Aesthetics,
     start: 2019-08, end: null}
```

Two different stories. The reviewer is right that only the operator can settle which
is factually true — and that it blocks the Experience rewrite.

---

## V5 — zero verified public Python or TypeScript green repos `[PLAUSIBLE]`

Checking `key_projects`: every green non-fork suite is **Rust** (operant, openscript,
scorestrata, tdg-rust, deckmill; switchpost is Rust via a trait registry).
`holon` (Python) is red at HEAD. `linkedin-lyr` (Python) is a fork.
`mysterium` (SvelteKit/TS) has no verification in the pack.

**Consequence:** the headline claims `(Rust, Python, TypeScript)` and the profile
cannot evidence two of the three. The reviewer's audit gate — verify one clean public
TS repo or drop TypeScript from both headline and skills — is the right call.

---

## V6 — the six recommendations, assessed

| # | recommendation | verdict |
|---|---|---|
| 1 | **Drop all years figures from headline and About; Experience owns tenure** | **adopt.** The drift argument is decisive: `3.73 yrs` becomes `4.00` on 2027-03-01, and LinkedIn already renders `7 yrs 4 mos` and `3 yrs 9 mos` from dates with zero maintenance. A decaying integer I must hand-edit is a liability with a known expiry date. |
| 2 | **Featured (3) is the sole home for OSS repos; delete Projects; zero slugs in About/Experience** | **adopt.** Featured sits directly below About; duplicating a link within 150 vertical pixels buys nothing and creates a drift point. |
| 3 | **Strict functional partition with explicit forbidden lists** | **adopt.** Naming what each section may NOT say is what makes the split enforceable rather than aspirational. |
| 4 | **12 skills; cut 6; pin Rust / MCP / System Architecture** | **adopt.** The `"where did you use that?"` test is the right filter, and it kills `Applied Machine Learning` and `LLM Evaluation`, which have no backing in the profile. |
| 5 | **Redundancy table with one owner per fact** | **adopt.** This is the deliverable the round existed to produce. |
| 6 | **Accept failures 1/2/4/6; two moves only** | **adopt.** The TypeScript audit gate is the one open decision. |

**One correction to the reviewer's Featured three.** It picks `openscript` over
`tdg-rust`, which reverses my earlier list. Its reasons are sound: `tdg-rust` is
marked "Legacy", and `openscript` has 113 MCP tools verifiable via a runnable
`tool_definitions()`. I accept the swap.

---

## V7 — the single most important finding

> Every outbound application triggers an immediate résumé-to-LinkedIn cross-check. A
> `Principal AI Agent Architect` title sitting under `Design Aesthetics | Architecture
> and Interiors` — contradicting `candidate-profile.yaml` and violating L7 — breaks
> trust in under 5 seconds regardless of how clean the Headline or About copy is.

Correct, and it outranks every copy edit in this document.

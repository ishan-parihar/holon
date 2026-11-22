# DELTA — what the live LinkedIn profile actually contains, measured 2026-11-23

Read live from `linkedin.com/in/ishan-parihar/` while signed in as the owner, over
BrowserOS neo. Every line below is transcribed from the rendered page, not recalled.

## D1 — the headline, verbatim

```
Agentic AI Systems Engineer & Operator | I ship production agentic infrastructure via
AI-augmented architecture. | 48 public repos · 17 MCP servers · 1,190 tools ·
31,102 tests. | Outcomes over protocols.
```

Three numeric claims. Measured against `candidate-profile.yaml`:

| claim | headline | profile | verdict |
|---|---|---|---|
| public repos | 48 | `repos_public: 48` | **correct** |
| MCP servers | 17 | `mcp_servers_built: 21` | **understates by 4** |
| MCP tools | 1,190 | `mcp_tools_total: 1,379` | **stale** — superseded 2026-11-11 |

The 1,190 counted 17 repos' decorators on 2026-11-02. 1,379 is the published aggregate
over 21 of 76 repos. The same figure was found and fixed in all 11 résumé variants on
2026-11-23; the LinkedIn headline was not in that corpus and still carries it.

## D2 — the profile has no Experience, Education or Skills section

Measured by heading extraction on the rendered page. The complete list of `##`
headings on the profile is:

```
0 notifications
Activity
Profile language
Public profile & URL
0 notifications total
```

`hasExperience: false`, `hasEducation: false`, `hasSkills: false`. Confirmed by a
second read through the `overlay/about-this-profile/` route, which returns the same
33,719-character page.

**The only substantive content on the profile is one Activity post from ~5 months ago.**

## D3 — the current-position line contradicts the positioning

```
Design Aesthetics | Architecture and Interiors
```

That is the family architecture practice. The profile's own
`current_employment` reads:

```yaml
status: self-employed
title: Independent AI Infrastructure Builder
company: Self-Employed
since: 2023-07
```

A recruiter reading the profile sees an architecture-and-interiors practice as the
current position. The AI-infrastructure work appears nowhere except the headline.

## D4 — reach, measured

| metric | value |
|---|---|
| followers | 532 |
| connections | 469 |

## D5 — the "Open to work" signal is recruiter-only

```
Open to work · Recruiters only
Artificial Intelligence Engineer, Prompt Engineer, Machine Learning Engineer and
Software Engineer roles
```

Set to **recruiters only**, so it is invisible to everyone else — including the
hiring managers and founders the outreach pipeline targets.

## D6 — what the profile does NOT say

Verified absent from the rendered page:

- no visa / work-authorization statement
- no continent or region availability beyond "Noida, Uttar Pradesh, India"
- no remote-work statement
- no comp expectation (correct — comp is negotiated, never published)
- no MCP, agent or backend **project** entries with links

# DELTA — what changed since the 2026-11-23 profile round

## D1 — the prior round found three roles I had reported as absent `[LIVE]`

My first round claimed the profile had no Experience, Education or Skills section.
It was wrong: I read a lazy-loaded page. The prior reviewer caught the contradiction
and was right. The live `/details/` routes show:

| position | dates | duration | mode |
|---|---|---|---|
| Principal AI Agent Architect & Systems Engineer | Mar 2024 – Present | 2 yrs 9 mos | Hybrid |
| Creative Technologist & Algorithmic Systems Developer | Mar 2023 – Mar 2024 | 1 yr 1 mo | On-site |
| Lead Spatial Systems Designer & Architectural Project Manager | Aug 2019 – Mar 2023 | 3 yrs 8 mos | On-site |

Company line: `Design Aesthetics | Architecture and Interiors · Full-time · 7 yrs 4 mos · Noida`.

Education: IGNOU (BA Psychology Honours, Jul 2025 – Jun 2028), Sharda University
(B.Arch, Jul 2016 – Aug 2018), Rainbow English School (2003–2015).

Skills present: Artificial Intelligence, Rust, System Architecture, Model Context
Protocol, Multi-agent Systems, Agentic Workflows, Cognitive Architecture, Prompt
Engineering, Applied Machine Learning, LLM Evaluation.

## D2 — the tenure question, recomputed `[CERT]`

The operator challenged the 7-year claim: software work began in 2023, so 7 years
cannot be a software figure. That is correct.

| claim | anchor | elapsed to 2026-11-23 |
|---|---|---|
| professional practice (architecture + software) | 2019-08-01 | **7.31 yrs** |
| software / algorithmic development | 2023-03-01 | **3.73 yrs** |
| AI-titled agent work | 2024-03-01 | **2.73 yrs** |
| architecture-only span | 2019-08 → 2023-03 | **3.58 yrs** |

The profile records `years_total: 7` and `years_as_infra_builder: 3` — the latter
computed from 2023-07, which matches **no role date** on the live record.

## D3 — I published "7 yrs engineering" and it was wrong `[RETRACTED]`

After D2 I wrote `7 yrs engineering, 3 building agent systems` into the headline.
The operator objected: "engineering" reads as software engineering, so it imports
the exact confusion it was meant to avoid.

The headline now reads:

```
AI Infrastructure Engineer | Agent runtimes, MCP tooling & verifiable backend systems
(Rust, Python, TypeScript) | 3 yrs in software | Global Remote & Noida NCR
```

160 characters. The 7-year figure is deliberately **not** in the headline, because
LinkedIn already publishes it from the dates (`7 yrs 4 mos` on the company line) and
a headline claim that a visitor must reconcile against `2 yrs 9 mos` three lines
below is a liability.

## D4 — a live violation of the operator's own law `[CONFIRMED]`

The profile carries the title `Principal AI Agent Architect & Systems Engineer`,
live since Mar 2024. The operator's law L7, and Hydrogen's 2026-11-20 ruling, both
say Staff/Principal targeting is indefensible; the landing band is mid-level, or
entry-Senior on the 23.7% of postings admitting equivalents.

One résumé variant (`STAFF_ENGINEER_IC.md`) opens `Staff Engineer · AI
Infrastructure · Systems Architecture` — the same violation in the corpus.

## D5 — the source of truth is missing two roles `[CONFIRMED]`

`candidate-profile.yaml` `roles:` lists **one** role:

```yaml
- title: "Business Development & Infrastructure Lead"
  company: "Design Aesthetics"
  start: "2019-08"
  end: null
```

The live profile carries three. The Mar 2023 and Mar 2024 roles exist only on
LinkedIn, so the file every screen reads as the authority omits the two roles that
make the tenure defensible.

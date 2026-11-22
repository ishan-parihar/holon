# LAW — the binding constraints on any LinkedIn proposal

Verbatim from the operator's own rulings and the candidate profile. A proposal that
violates one of these is not a tradeoff, it is wrong.

## L1 — Remote-first; relocation is not on the table

Operator ruling, 2026-11-21. The profile records:

```yaml
eligibility:
  remote_only: true
  visa_sponsorship_relocation: false
  willing_to_relocate_developed: false
```

Any proposal that implies willingness to relocate is void.

## L2 — Two market lanes, and they want different things

From `candidate-profile.yaml` `markets`:

| | international | noida |
|---|---|---|
| currency | USD | INR |
| floor | 100,000/yr | 80,000/month (9.6 LPA) |
| anchor | 140,000/yr + equity | 150,000/month (18 LPA) |
| work modes | remote only | onsite, hybrid, remote |
| relocation | not available | domestic only |
| countries | US, UK, UAE, GE, CA, AU, SG | India + 9 NCR cities |

A profile that serves one lane will under-serve the other. Any proposal must say
which lane it is written for.

## L3 — Comp is never published

Operator ruling. A profile that states a salary expectation is not a stronger
profile, it is a weaker negotiating position. If a proposal writes a number, it is
wrong.

## L4 — Every figure must be true and sourced

Two headline claims are already wrong (17 servers vs 21; 1,190 tools vs 1,379). The
profile records `mcp_tools_total: 1,379` as the published aggregate over 21 of 76
repos, and says explicitly that a per-server count is the sharper claim where one
exists.

## L5 — No CS degree, and no claim of one

```yaml
education:
  highest: B.A. Psychology (Honours) — In Progress
```

The profile's own résumé guidance says "does not claim one". Any proposal that
implies a CS degree, or that hides the education gap rather than positioning around
it, is void.

## L6 — The résumé corpus is 1 page, all 11 variants

Operator ruling, 2026-11-22: one page for everything. The LinkedIn profile is a
different surface with a different length budget, but it must not contradict the
résumés.

## L7 — Do not re-open settled rulings

- Design Aesthetics **is** the operator's architecture practice, real, running since
  2019-08. It is not a placeholder.
- The years figure is 7 total / 3 as an infrastructure builder. Both correct.
  Verified 2026-11-23 against arithmetic and 8/8 posted ranges.
- Staff/Principal titles are indefensible for this profile. Mid-level or
  entry-Senior only.

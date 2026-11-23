# C-LAW — the rules any proposal must survive, verbatim

Each rule is quoted from the artefact that owns it, with its owner named. A proposal that
violates one of these is not a tradeoff, it is wrong.

---

## L1 · Remote-first; relocation is not on the table

Operator ruling, **2026-11-21**. From `candidate-profile.yaml` `eligibility`:

```yaml
remote_only: true                        # Prefers remote but open to relocation with sponsorship
visa_sponsorship_relocation: false       # Chair 2026-11-21: relocation NOT pursued
willing_to_relocate_developed: false     # Chair 2026-11-21: relocation NOT pursued
```

Any proposal that implies willingness to relocate is void.

## L2 · Two market lanes, and they want different things

From `candidate-profile.yaml` `markets`, verbatim:

| | `international` | `noida` |
|---|---|---|
| countries | US, UK, UAE, GE, CA, AU, SG | India |
| cities | — | Noida, Greater Noida, Ghaziabad, Gurugram, Faridabad, Delhi, Bengaluru, Hyderabad, Pune |
| work modes | remote only | onsite, hybrid, remote |
| relocation | `relocation_ok: false` | `relocation_ok: true` — **domestic NCR only, NOT international** |
| currency | USD | INR |
| floor | 100,000 / yr | 80,000 / month (₹9.6 LPA) |
| anchor | 140,000 / yr | 150,000 / month (₹18.0 LPA) |
| work week | — | 5 days |

*"Rs 18 LPA and $140k are different markets with different economics; converting one into the
other would be a silent judgement call."* Any proposal must say which lane it is written for.

## L3 · Compensation is never published

Operator ruling, 2026-08-15, recorded in `candidate-profile.yaml` `compensation`:

> *"All compensation discussed verbally. Resumes carry zero salary figures (removed 2026-08-15
> per user mandate)."*

The private reservation floor is **never stated aloud**. A proposal that writes a number into a
public surface is wrong.

## L4 · Every figure must be true and sourced

The profile's own rule, and the reason its comments are long:

> *"No measured number in this document is rounded, carried from a README, or invented outside
> that ledger. A commit is part of every proof claim."* — `federation/docs/OFFERINGS.md`

Two headline claims were already wrong once (17 servers vs 21; 1,190 tools vs 1,379). A
per-server count is **the sharper claim where one exists**; the aggregate is cited only with its
reporting count.

## L5 · No CS degree, and no claim of one

```yaml
education:
  highest: "B.A. Psychology (Honours) — In Progress"   # IGNOU, 2025–2028
```

Prior coursework: B.Arch, Sharda University, 2016–2018, `incomplete`. Any proposal that implies a
CS degree, or that hides the education gap rather than positioning around it, is void.

## L6 · One page, all eleven résumé variants

Operator ruling, 2026-11-22. The eleven variants are declared in `candidate-profile.yaml`
`documents.resume_variants`. A surface with a different length budget must not contradict them.

## L7 · Do not re-open settled rulings

Settled, per the profile and the 2026-11-23 round on the operator's public profile:

- **Design Aesthetics** *is* the operator's architecture practice — real, family firm, est. 1997,
  running since 2019-08, 25 years old, Delhi NCR + Aligarh. It is **not** a placeholder.
- The years figure is **7 total / 3 as an infrastructure builder**. Both correct.
- **Staff / Principal titles are indefensible** for this profile. Mid-level or entry-Senior only.
- **`relocation_ok` / `sponsorship_ok` / `remote_ok`** are settled: relocation not pursued.

## L8 · Nothing is deleted

The genome is append-only. Superseded entities are superseded, never removed; wrong figures are
dated, not erased. A proposal that requires deleting evidence is wrong.

---

## The hard constraints on the agent itself

From `docs/STATUS.md` §4, *Rules for anyone working on Holon*, verbatim:

> - Never print, log or commit a secret. Read keys from files into the environment or a 0600 file.
>   No agent ever gets the Chair key.
> - Never delete data that cannot be regenerated or is not backed up.
> - **Pilot tasks never send outreach, applications or email.**
> - **Anything outward-facing or hard to reverse (deploys, tunnels, DNS, enabling timers, changes
>   on the VPS) needs the Chair's approval first.**

And from `AGENTS.md`, the two laws that bind a trajectory proposal most directly:

> **Law 8 — Two stacks, never one system.** This repository — the `holon` kernel, this overlay and
> the `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip,
> ZeroClaw, the Hermes organism, the VPS) is **B**. They share vocabulary ("departments",
> "operations", "employees", "ventures") and **nothing else**. A finding about one is never
> evidence about the other.

> *"Nobody approves their own widening."* — `[autonomy].mode` stays the Chair's call; an agent
> widening its own authority is precisely what the policy forbids.
# LAW — what any proposal must survive

These are the operator's standing constraints. They are not negotiable by a reviewer and a proposal
that violates one is wrong regardless of its other merits.

## L1 — Acquisition only. No outbound without approval.

No application, message or email reaches an employer without the Chair's explicit approval. The
master switch is `capabilities/crm/_allowlist/outreach.yaml`, `allow_outbound: false`, and it governs
**every** department. Opening it for one lane opens it for all of them.

## L2 — The salary floor does not move without the Chair.

International: **floor $100,000**, **anchor $140,000+equity** (Chair, standing).
Noida: **floor ₹80,000/month = ₹9.6 LPA**, **anchor ₹1.5 LPM = ₹18.0 LPA**, 5 days a week
(Chair, 2026-11-22).

## L3 — Two lanes, one infrastructure, a separate tag.

The Chair's ruling: both lanes integrate with a **separate tag**, and the Noida lane's classifier must
reach the **correct relevance finding** — not inherit the international lane's judgement.

## L4 — One page résumé, reused across both lanes.

Chair, 2026-11-22. No second corpus, no second page limit.

## L5 — Every outreach message is grounded in per-target research.

Each outreach requires a separate research agent deployment; message synthesis happens only after that
context exists.

## L6 — Two stacks, never one system (kernel AGENTS.md law 10).

The Holon kernel is stack A. The Chair's production venture runtime is stack B. A finding about one is
never evidence about the other.

## L7 — One writer per database (kernel law 3).

Measured live violation: `departments/career-pipeline/scripts/bos_apply.py:1319-1321` writes the
application ledger directly with `open(APPS_LOG, "a")`, bypassing `application_log.append`. **164
ledger rows lack a `schema` key** as a result.

## L8 — No instance specifics in the repo (kernel law 11).

Hosts, paths, chat ids and keys live in `$HOLON_HOME`, never in code or docs.

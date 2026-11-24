# ASK — the open decision

The subject is a single-user agentic OS (Holon) whose self-healing loop, grading, and breaker
mechanisms were audited on 2026-11-24. Four findings are proposed as must-fix. The operator has
settled the *direction* of each; what is open is whether the **diagnosis** is right and whether the
**prescribed fix** is the smallest one that holds.

The four:

1. **M1 — the self-healing loop routes to a department that cannot repair.** `healing.incident_dept`
   is `executive`; `ops` (chartered "keep machines and services running") is referenced by no
   mechanism. `executive` has three staff, none holding `steward`, and `steward` is what performs
   `repair`. Proposed: re-route to `ops` and staff it.
2. **M2 — the novelty counter measures a signal script-lane work cannot produce.**
   `verified_in_class` counts `kind='execute' AND verified=1`; script-lane work has no execute
   stage. Proposed: count succeeded script runs.
3. **M3 — fifty gates can never re-arm** because `[breaker] class_checks` is unset and the five
   existing `[checks.class]` entries are tree invariants, not repair probes. Proposed: one probe
   per gating class, `permission` first.
4. **M4 — 390 approvals sit above every employee ceiling** (all heads hold G1; grades minted are
   G2/G3). Proposed: fix M2, re-grade, then widen all nine heads to G2.

**What the reviewer is asked:** whether each diagnosis is *correct*, whether each fix is *sufficient*,
and — most of all — **what the four share that the audit did not name**. A single structural cause
producing four symptoms is the hypothesis; the audit asserts it and does not prove it.

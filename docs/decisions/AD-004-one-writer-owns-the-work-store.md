---
id: AD-004
status: active
title: one writer owns the work store
binding: "single-writer"
subject: "~/holon/execution/runtime/work.db"
waiver: ""
falsifier: "the store's integrity check fails, or a foreign key is violated"
evidence: "the single-writer DB pattern (the organism's meta-governance, restated as an invariant)"
---

# AD-004 — one writer owns the work store

**The invariant.** the store's integrity check fails, or a foreign key is violated. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `single-writer` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon/execution/runtime/work.db`

**The evidence.** the single-writer DB pattern (the organism's meta-governance, restated as an invariant).

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

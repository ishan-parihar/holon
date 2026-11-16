---
id: AD-005
status: active
title: the heartbeat runs the chairs own checks
binding: ""
subject: "~/holon/holon.toml"
waiver: "enforced by the doctor's own guards.empty check: this record is the rule that the others must be bound, so it has no command of its own"
falsifier: "no [checks.class] entry exists, or the guard registry is empty while classes are declared"
evidence: "measured 2026-11-14: 0 classes, 0 guards — the K-2 mechanism was built and switched off"
---

# AD-005 — the heartbeat runs the chairs own checks

**The invariant.** no [checks.class] entry exists, or the guard registry is empty while classes are declared. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** NONE. This record is a meta-invariant: it is the *rule* that the other records must be bound, and its falsifier is checked by `holon doctor` (`guards.empty`).

**The subject.** `~/holon/holon.toml`

**The evidence.** measured 2026-11-14: 0 classes, 0 guards — the K-2 mechanism was built and switched off.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

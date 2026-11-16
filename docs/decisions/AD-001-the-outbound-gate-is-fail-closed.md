---
id: AD-001
status: active
title: the outbound gate is fail closed
binding: "gate-closed"
subject: "~/holon/capabilities/crm"
waiver: ""
falsifier: "a send path resolves outside the crm capability, or the canonical policy is missing or open"
evidence: "the migration's T3: the gate resolved a path that did not exist in the Holon home and was closed by accident"
---

# AD-001 — the outbound gate is fail closed

**The invariant.** a send path resolves outside the crm capability, or the canonical policy is missing or open. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `gate-closed` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon/capabilities/crm`

**The evidence.** the migration's T3: the gate resolved a path that did not exist in the Holon home and was closed by accident.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

---
id: AD-002
status: active
title: no live surface depends on the retired tree
binding: "no-organism-path"
subject: "~/holon"
waiver: ""
falsifier: "a live surface (a script, a manifest, a check) names ~/organism/organism outside a comment or trash"
evidence: "the migration: 57 references at the start of the deprecation, 0 in the live surfaces at the end of it"
---

# AD-002 — no live surface depends on the retired tree

**The invariant.** a live surface (a script, a manifest, a check) names ~/organism/organism outside a comment or trash. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `no-organism-path` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon`

**The evidence.** the migration: 57 references at the start of the deprecation, 0 in the live surfaces at the end of it.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

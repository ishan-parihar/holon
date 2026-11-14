---
id: AD-003
status: active
title: every capability answers its own contract
binding: "units-answer"
subject: "~/holon/bylaws/units"
waiver: ""
falsifier: "a capability's manifest probe exits non-zero"
evidence: "the 2026-11-14 probe audit: 4 of 46 red, 2 real copy defects, 2 probes that measured the world"
---

# AD-003 — every capability answers its own contract

**The invariant.** a capability's manifest probe exits non-zero. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `units-answer` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon/bylaws/units`

**The evidence.** the 2026-11-14 probe audit: 4 of 46 red, 2 real copy defects, 2 probes that measured the world.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

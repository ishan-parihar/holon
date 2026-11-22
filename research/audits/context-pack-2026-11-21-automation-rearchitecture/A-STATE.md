# A-STATE — the operator's settled rulings for this re-architecture

These are the Chair's own decisions, given in a grilling session on 2026-11-21, recorded here as the
frame the reviewer must work inside. They are **settled**: the round is not asked to re-open them,
only to recommend how to build them.

**R1 — Scope.** The subject is the whole kernel with the automation substrate as the first stratum.

**R2 — The objective.** Clear the refusal gate. Each automation must be created through a process that
validates its production-grade rigour, so that everything always operationalizes itself without
regressions. An automation must be able to execute for `[testing, production]`: unattended execution
runs in **testing** status until the operator reviews its quality, and fully autonomous execution is
then a **status flip**.

**R3 — Ceilings.** No run ceiling and no active budget enforcement. The infrastructure for ceilings
**remains in place**, but everything must be limitless and autonomous.

**R4 — The lifecycle.** Four states: `proposed`, `testing`, `production`, `retired`. Testing runs on
the **real** cadence against **real** work, because a dry run cannot prove an automation
operationalizes itself. Only the Chair flips `testing → production`. There is no shadow mode.

**R5 — The quality dossier.** One generated artefact per automation carrying seven things: its
declaration; its run history with failures **by class**; the checks it must pass and their latest
verdicts; **what it actually wrote, measured rather than declared**; rubric/judge verdicts; tokens
and cost per run; and a **regression probe** that runs the same automation against a fixed input
twice and compares the two outputs. The operator named the measured-writes item and the twice-run
probe as the load-bearing pair.

**R6 — Backoff.** Retained, alongside unlimited ceilings. The **condition** that triggers backoff is
the open question of this round. The operator's own framing: it must distinguish an agent failure,
an operational failure, an efficacy failure, and a rubric/validation failure.

**R7 — Population.** The lifecycle applies to all three classes — operations, wake schedules, and
adopted units — and **testing is the migration default**, because none of the existing rows has ever
been reviewed.

## What the operator is not asking for

- Not a new scheduler, and not a replacement for the two existing scheduling tiers.
- Not the removal of the ceiling *code* — R3 keeps it, disarmed.
- Not a relaxation of the kernel's laws (C-LAW); several of them bear directly on this design.
- Not a design that assumes failures are rare. The measured estate says otherwise (B-EVIDENCE).
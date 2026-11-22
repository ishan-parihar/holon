# pack.spec — the automation-specific architecture, red-teamed
#
# Run from the subject repo root:
#   python3 $CP build <round-dir> --spec pack.spec
# where $CP = ~/.agents/skills/context-pack-review/scripts/context_pack.py
#
# Slice by anchor, never by line range: an anchor names its content and survives an
# edit above it. The end anchor is EXCLUSIVE.

[A-DELTA] what changed since the last round on this subject, figures verbatim with owners
research/audits/context-pack-2026-11-20-automation-architecture/A-DELTA.md

[B-ASK] the seven questions plus the green-light gate this round must answer
research/audits/context-pack-2026-11-20-automation-architecture/B-ASK.md

[C-LAW] the law a proposal must survive, verbatim
research/audits/context-pack-2026-11-20-automation-architecture/C-LAW.md

[D-EVIDENCE] every figure with class, owner, population and basis
research/audits/context-pack-2026-11-20-automation-architecture/D-EVIDENCE.md

[E-HEARTBEAT] the tick body: what the heartbeat actually sweeps, in order
holon/execution/service.py "@def _tick_locked..@def _salvage"

[E-HEARTBEAT] the engine: how a recurring operation is fired, skipped or disabled
holon/execution/service.py "@THE COMMAND MUST STILL EXIST..@def _spawn_dispatch"

[E-CONTROL] the command-resolution pre-flight, and where it runs
holon/execution/service.py "@A module-level function, not a method, because the doctor runs it..@SCRIPT_WRITE_SCAN_DEPTH"

[E-DOCTOR] the schedule sensor set: stalled, missed, failing, dead, and the pre-flight
holon/integrity/doctor.py "@THE PRE-FLIGHT THE HEARTBEAT ONLY DOES..@WHY A RUN FAILED, AND WHETHER"

[E-MISSED] what a stage with no clock does, and the doctor's own answer
holon/integrity/doctor.py "@THE OTHER HALF, and it was missing..@A3 (2026-10-22 audit)"

[E-INCIDENT] the doctor→incident edge: a loop that stops running is the failure no sensor sees
holon/execution/service.py "@Each loop is contained now..@def _memory_expiry"

[E-EVOLUTION] the intake cadence and where the drive's front door reads it
holon/execution/service.py "@def _evolution_intake..@def _repair_in_flight"

[E-GATES] the promotion gate: what a graft must record before it may be made
holon/execution/variation/gates.py "@Gates 2 and 3 -- N independent successes..@Item #6"

[E-AUTOMATION] the adopted estate: how a foreign unit is observed on the same heartbeat
holon/execution/automations.py "@def reconcile_if_due..@def _parse_iso"
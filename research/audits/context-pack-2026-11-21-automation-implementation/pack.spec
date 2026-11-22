# Context pack — 2026-11-21 — does the implementation honour the recommendation?
#
# Build from the repo root:
#   python3 ~/.agents/skills/context-pack-review/scripts/context_pack.py build \
#     research/audits/context-pack-2026-11-21-automation-implementation --spec pack.spec
#
# Every slice is an ANCHOR, never a line range: a positional range silently redirects when the file
# moves above it and the pack carries the wrong bytes with every gate green.
#
# ORDER IS THE ARGUMENT: what was asked, what is measured, what is open, what each answer must show,
# then the code the verdicts must rest on.

[A-STATE] what is under review, the Chair's settled rulings, and what this round is not
research/audits/context-pack-2026-11-21-automation-implementation/A-STATE.md

[B-EVIDENCE] the live estate, the lifecycle already applied, and what the implementation changed
research/audits/context-pack-2026-11-21-automation-implementation/B-EVIDENCE.md

[D-ASK] the five questions, each answerable from the code slices below
research/audits/context-pack-2026-11-21-automation-implementation/D-ASK.md

[E-LENSES] what each answer must produce, and the output contract
research/audits/context-pack-2026-11-21-automation-implementation/E-LENSES.md

[F1-KEY] the subject key and the disposition table: what the breaker keys on and why
holon/execution/breaker.py "@def subject_key(kind: str, ref: str) -> str:..@class Breaker:"

[F2-STATE] the breaker's state machine: record, gate, probe, re-lock
holon/execution/breaker.py "@class Breaker:..@def subject_for(conn: sqlite3.Connection, task_id: str) -> tuple[str, str] | None:"

[F3-JOIN] the join from a task to its subject, and the claim-path exclusion
holon/execution/breaker.py "@def subject_for..@def gated_task_ids"

[F4-CLOSE] where a run ends: the class written, the breaker fed, the schedule's streak set
holon/execution/work.py "@def _close_run..@def classify_failures"

[F5-DISARM] the disarm switch, the spawn bound, and the three ceilings
holon/execution/service.py "@def unlimited(self) -> bool:..@def over_budget(self) -> list[str]:"

[F6-LIFECYCLE] the lifecycle table's rules: who may grant autonomy, and what may follow what
holon/execution/lifecycle.py "@class Lifecycle:..@def _now() -> str:"

[F7-DOSSIER] measured writes and the twice-run probe
holon/execution/dossier.py "@def measured_writes..@def build"

[F8-SURFACE] the operator's window: gates listed with a reason, and the release
holon/cli.py "@command(\"lifecycle gates\", \"any\",..@# ── communication ─────────────────────────────────────────────────────────"

[F9-MEASURED] the census behind every figure, so the reviewer can re-derive them
research/audits/context-pack-2026-11-21-automation-implementation/census.json
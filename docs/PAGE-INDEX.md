# Page index — every active doc, the question it owns

This index answers one question: which document holds the answer to what. Every row
below names a file and the single question that file owns, so a reader arriving with a
question can go straight to the one document that answers it instead of opening five and
guessing. A file that is not listed here is either new and unclassified, or deliberately
out of scope. When a document is superseded it moves to `docs/archive/` with a tombstone
at its old path, and this index is updated to point at the archive rather than keeping a
row for a file that no longer holds a live answer.

The distinction that matters most here is between a law and a record. `BYLAWS.md` and
`CONTRACT.md` state rules that are enforced by tooling; a `design/` record states what
was decided on a date and why, and is frozen once written. A dated record under
`design/` is never edited in place — it is superseded by a later dated record that names
the one it replaces, and the earlier record is left readable so the reasoning survives.

| File | Status | Owns | Not for |
|---|---|---|---|
| [`BYLAWS.md`](BYLAWS.md) | LIVE | Bylaws: roles, stages, profiles, skills, autonomy | — |
| [`COMMANDS.md`](COMMANDS.md) | LIVE | Every command the distribution registers, generated from the registry | — |
| [`CONTRACT.md`](CONTRACT.md) | LIVE | The harness contract | — |
| [`INTENT.md`](INTENT.md) | LIVE | Intent | — |
| [`REGRESSION.md`](REGRESSION.md) | LIVE | The regression ledger: every defect a real run found, with the guard that catches it again | — |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | LIVE | How the kernel fits together, for an agent changing it | — |
| [`lifeos/SCHEMA.md`](lifeos/SCHEMA.md) | LIVE | The Life-OS's eight databases: what each property is called, its type, its options, and where each relation points and what its twin is called | row contents — they belong to the store that owns them (canon R5) |
| [`lifeos/RELATIONS.md`](lifeos/RELATIONS.md) | LIVE | The Life-OS relation graph: dual vs one-way, what each twin is called, what each relation points at | — |
| [`lifeos/DEPARTMENT.md`](lifeos/DEPARTMENT.md) | PROPOSED | The `lifeos` department's mandate, shape, what it owns and does not, and the command that creates it | the owner's own rows until the department exists |
| [`plans/2026-11-27-remaining-gaps-outline.md`](plans/2026-11-27-remaining-gaps-outline.md) | LIVE | The remaining gaps: the red gate, the mirror's ledger, the four duplicate Life-OS stores, the superseded Axes canon, and which rows are the repo's versus the operator's | — |
| [`architecture/README.md`](architecture/README.md) | LIVE | The architecture map: which doc owns which question, and the whole system in one diagram | — |
| [`architecture/against-a-task-runner.md`](architecture/against-a-task-runner.md) | LIVE | Why this is an organization, not a task runner with agents | — |
| [`architecture/the-learning-organization.md`](architecture/the-learning-organization.md) | LIVE | The six feedback loops, joined into one system | — |
| [`architecture/security-and-trust-boundary.md`](architecture/security-and-trust-boundary.md) | LIVE | The trust boundary: why it is shaped so, and why it is off by default | — |
| [`2026-10-16-capability-layer-audit.md`](design/2026-10-16-capability-layer-audit.md) | LIVE | 2026-10-16: the capability-layer audit — a work list for this repository | — |
| [`2026-10-17-kb-architecture-audit.md`](design/2026-10-17-kb-architecture-audit.md) | LIVE | 2026-10-17: the knowledge-base audit — a work list for this repository | — |
| [`2026-10-19-holon-knowledge-layer.md`](plans/2026-10-19-holon-knowledge-layer.md) | LIVE | The knowledge layer: what a knowledge base is, and phases K1 to K4 | — |
| [`install-script-patterns-2026-10-17.md`](install-script-patterns-2026-10-17.md) | LIVE | Install Script Patterns — Compressed Findings | — |
| [`RECORDS.md`](RECORDS.md) | LIVE | Records — decisions (AD) and regressions (RG) — Generated zones below are written by genome rec emit; never hand-edit them. Topic → governing record… | — |
| [`ASKS.md`](kb/ASKS.md) | LIVE | Operator questions and rulings — genome q add "<question>" · genome q rule Q1 "<ruling>" --applied <owner path>. A ruling is done onl… | — |
| [`2026-10-26-two-repo-ponytail-audit.md`](design/2026-10-26-two-repo-ponytail-audit.md) | LIVE | 2026-10-26: the two-repo ponytail audit — the integration seam's defects, measured | — |
| [`2026-11-25-the-operational-thesis.md`](design/2026-11-25-the-operational-thesis.md) | EXECUTING | 2026-11-25: the Life-OS operational thesis — six use cases surveyed against the whole architecture, the five transit mechanisms, the waves that build them, and the execution record. Its §7.17 names the four empty relations that remain (Focus, Direction, Condenses Into, Areas.Charter) and §7.20 keeps the record self-consistent with its own retractions. | — |
| [`2026-11-05-the-command-center-red-team.md`](design/2026-11-05-the-command-center-red-team.md) | LIVE | 2026-11-05: the Command Center red-team — the defects found by a real run, and the gap list to a full operationalization | — |
| [`2026-11-05-the-command-center-management-surface.md`](design/2026-11-05-the-command-center-management-surface.md) | LIVE | 2026-11-05: the Command Center becomes a management surface — the registry-derived catalogue, the configuration command, and the fence that came with them | — |
| [`2026-11-05-the-command-center-entity-surface.md`](design/2026-11-05-the-command-center-entity-surface.md) | LIVE | 2026-11-05: the Command Center's objects carry the kernel's commands — the derived binding between an object and the commands that act on it, the honest catalogue, and the write token | — |
| [`2026-11-05-the-command-center-operating-surface.md`](design/2026-11-05-the-command-center-operating-surface.md) | LIVE | 2026-11-05: the Command Center's operating surface — the configuration panel in the kernel's own shape, the kernel's live choices, the free-form tail, the department drawer, the knowledge bases, and the Chair's widgets | — |
| `2026-11-18-onboarding-surface-audit.md` (overlay) | OVERLAY | 2026-11-18: the onboarding/first-run surface audit — five verified findings, the Nod-parity red-team, and the grounded `onboard` command plan (register H24–H28) | — |
| [`2026-11-16-open-gaps-grounded.md`](plans/2026-11-16-open-gaps-grounded.md) | PROPOSED | The same eight open gaps re-measured against `efff036`: nine root causes over 20 rows, the refusal-contract tests named as stale, and the two tranches the first pass got wrong. Supersedes the execution plan below on four points. Nothing implemented. | [`2026-11-16-open-gaps-execution-plan.md`](plans/2026-11-16-open-gaps-execution-plan.md) |
| [`2026-11-16-open-gaps-execution-plan.md`](plans/2026-11-16-open-gaps-execution-plan.md) | PROPOSED | The eight open gaps after red-team rounds 2-6, ordered by what unblocks what: the gate first, then the token dial's blind spot. Nothing implemented. | — |
| [`2026-10-27-gap-closure-and-architecture-library.md`](plans/2026-10-27-gap-closure-and-architecture-library.md) | LIVE | Closing the seam's gaps, then the architecture library that depicts the system | — |
| [`BASELINE.md`](BASELINE.md) | PROPOSED | The suite's red rows at a clean HEAD (`34c664e`): 44 rows, measured in a `git worktree` so a change can be told from the baseline. The rule it carries: a row may not add a red that is not on the list, and a row already there is unknown rather than new. | — |
| [`2026-11-25-remaining-gaps-ponytail-audit.md`](plans/2026-11-25-remaining-gaps-ponytail-audit.md) | LANDED | A four-angle ponytail-audit of the kernel: 32 rows, every one re-verified against current bytes — 8 that break something today (the failure sweep that holds the write lock past the busy timeout, the arbiter's floors key, `result_landed` gating a success, a fix overridden by its own duplicate, the backup stamp, `gc`'s terminal set, grafts landing in `@eng`, the dispatch reaper), 4 guards that cannot go red, 19 should-fix and one nice-to-have. Nothing implemented. | — |
| [`2026-11-26-remaining-gaps-third-pass.md`](design/2026-11-26-remaining-gaps-third-pass.md) | PROPOSED | The delta after the 32-row audit closed 26 and the red-team named the escalation engine: retired and superseded smoke checks still gating real work (10 of 125 measured, 3,570 refusals held), 0 repair paths behind 23 blocked approvals, one uncorroborated failure demoting four HODs, 90 wake rows where 33 would do, and a `schedule.skipping` message that asserts a cause it did not read. Also corrects two of the second pass's must-fix rows as already closed. Nothing implemented. | — |
| [`2026-11-26-remaining-gaps-ponytail-audit.md`](plans/2026-11-26-remaining-gaps-ponytail-audit.md) | PROPOSED | Second pass after that plan's 32 rows landed: what is left on bottlenecks, fragmentations/integrations and redundancy. 9 must-fix (the exploration-debt ledger is a 2026-11-18 snapshot nothing reconciles against a working sensor — 390 dead rows, 651 unrecorded, two of six sources never once produced; `retired` has a writer no command calls; four authority guards never run; a destructive cancel with a decorative constant; two guards that cannot fail; a test that writes to the operator's live instance; four duplicated test classes whose dead copy holds the only guard for the double-post rule; the Chair-only-widening rule enforced at the edge, which a conformance path already bypasses; a budget bound that can only loosen), 13 should-fix, 4 nice-to-have. Measured against the live instance read-only. Nothing implemented. | — |
| [`2026-11-23-kernel-rows-gap-outline-supplement.md`](plans/2026-11-23-kernel-rows-gap-outline-supplement.md) | PROPOSED | Eight kernel-side rows the day's gap outline does not carry — 17 gates with no release path, a recurring firing with no dispatch row, `workdir.missing`'s severity, the sticky `probed` flag, the unbounded incident generator, five reviewer findings, the key-dir coupling and the law-9 gate default — measured at `5a16d10`. A companion to `2026-11-23-remaining-gaps-outline-plan.md`, not a rival to it. | [`design/2026-11-23-remaining-gaps-outline-plan.md`](design/2026-11-23-remaining-gaps-outline-plan.md) |
| [`2026-10-31-remaining-gaps-outline.md`](plans/2026-10-31-remaining-gaps-outline.md) | ARCHIVED | The gaps outline, archived 2026-11-05. Its body is [`archive/2026-10-31-remaining-gaps-outline.md`](archive/2026-10-31-remaining-gaps-outline.md); its rows are closed or carried by the register, which is what holds an open item now | — |
| [`2026-10-30-remaining-implementation-gaps.md`](plans/2026-10-30-remaining-implementation-gaps.md) | ARCHIVED | The plan the 2026-10-31 outline superseded and re-measured row by row, archived with it. Its body is [`archive/2026-10-30-remaining-implementation-gaps.md`](archive/2026-10-30-remaining-implementation-gaps.md) | — |

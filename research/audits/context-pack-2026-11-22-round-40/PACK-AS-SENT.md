# CONTEXT PACK — context-pack-2026-11-22-round-40

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-STATE

# FILE: research/audits/context-pack-2026-11-22-round-40/FIXES.md (lines 1,86)

<!-- rounds 37-39: the third review's findings, all closed -->
## 5f. Round 37: the eighth instance, made by the fix for the seventh

The third review, recovered by re-sending the pack, answered its own first question -- is the
reader-vs-writer shape gone? -- with **no**, and named why:

    round 33:  gated_task_ids  widened to  template: OR work:,  ANY stage
               record_run_outcome still resolved ONE key, ONE stage, via subject_for

Reproduced both directions:

    a SUCCESS   -> record_success('template:T', 'execute')  -> 0 rows -> gate stands
                   a healthy automation stays blocked; the reverter re-locks it 15 min later
    a FAILED probe -> is_probing(primary, stage) misses the work: probe
                   -> record_failure opens a NEW retrying streak beside it
                   -> the probe row stays 'probing', which gated_task_ids ignores
                   -> broken work runs until the reverter catches it

The fix is `subject_keys_for`, which returns every `(key, stage)` the reader can match, and a writer
that acts on all of them.

### What this costs, stated plainly

Seven rounds of closing this shape produced an eighth instance, and the eighth was made by the fix
for the seventh. That is not bad luck; it is the shape. **Every fix is a new pair of readers and
writers, and a fix that widens one side without the other manufactures the next defect.**

The durable rule, which I should have written in round 20: when a key set widens on the read side,
the write side must widen in the same change -- and the test must drive BOTH, because a test that
only checks the reader passes with a broken writer.

## 5g. Round 38: the sweep that could not sweep, and a guard that encoded it

Finding 1B of the third review, and larger than reported.

    sweep_orphans asked:  does the tasks ROW exist?
    law 4 says:           status changes go through Work._set -- it sets 'cancelled'

A cancelled work keeps its row, so its gate was never swept. Worse than the review said: with round
33's join requiring a READY task, such a gate was also invisible to `gated_task_ids` -- neither
enforced nor cleaned. The sweep's own docstring says why that matters: *"a gate that outlives its
subject is the same defect class as a gate with no release: it accumulates."*

And the sweep examined `work:%` alone, so a gate on a DELETED schedule or adopted unit was
un-sweepable too.

    now:  tasks by status (cancelled/done swept, failed KEPT because Work.replan reopens by id)
          schedules by row
          adopted_automations by row
          template: never -- a standing operation's gate is about the operation

### The guard that encoded the defect

`test_the_schedule_refusal_is_sweepable_not_permanent` asserted a `schedule:` gate survives the sweep,
"because no schedules table row is required to keep this". That assertion WAS the accumulation, written
as a test, with a docstring and a green tick.

Its legitimate concern is real -- a gate on a LIVE schedule must survive, or a broken schedule keeps
dispatching -- so it is now two tests. **A guard that encodes a defect is harder to remove than a
missing guard**: it has a name, a rationale, and a passing run behind it.

## 5h. Round 39: strictness where a key is named, not where a question is asked

The residual the third review left. Rounds 30-34 made `subject_key_for` raise for a missing row, and
that was right: a key built from an id alone names nothing, and a wrong id must not look like a right
one.

But the readers inherited it. `Kernel.gated_subject_keys` calls `subject_key_for`, so:

    declare an operation  ->  lifecycle row keyed sch_x
    delete its schedule   ->  the lifecycle row REMAINS (declare does not verify; nothing cascades)
    is_gated('operation', 'sch_x')  ->  ValueError

`holon lifecycle list` prints the row fine -- and then any status surface that iterates
`Lifecycle.all()` and asks "is this one stopped?" crashes on it.

The rule, stated so it does not drift again:

    NAMING a key       ->  strict. An id that resolves to nothing is an error.
    ASKING about one   ->  lenient. "No such automation" and "not stopped" are the same answer.

That is the fourth refinement of this seam in nine rounds, and the first that generalises: the earlier
fixes each named a population (`adopted`, `wake`, `operation`) and this one names a *kind of call*.

With this, all of the third review's findings are closed -- 1A in round 37, 1B and the sweep
populations in round 38, 1C here.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-22-round-40/ASK.md (lines 1,43)

# What this round asks

Three prior rounds found eleven defects across these two files. All are closed. This is the fourth
round on the same code and the questions are narrower than before.

## 1. Read `breaker.py` and `lifecycle.py` end to end and answer one question

**Does any reader in these two files ask about a different set than its writer records?**

That is the whole shape. Eleven instances have been closed. If a twelfth exists, name it with file
and function. If none does, say so plainly — a clean answer is worth as much as a finding.

Specifically worth your attention, because each was a fix in the last three rounds and each widened
one side of a pair:

- `subject_keys_for` (new in round 37) returns every `(key, stage)` a task can be gated under, and
  `record_run_outcome` acts on all of them. `gated_task_ids` matches on the same set. Do the three
  agree in every case, including a task whose work is NOT recurring?
- `sweep_orphans` (round 38) now covers `tasks` by status, `schedules` by row, `adopted_automations`
  by row. `template:` is never swept. Is there a fourth population it should cover, or one it now
  wrongly covers?
- `gated_subject_keys` (round 39) returns `[]` for a ref that resolves to nothing. Does any caller
  need to distinguish "no such automation" from "not gated"?

## 2. The strictness rule from round 39

The rule adopted: **naming a key is strict; asking about one is lenient.** `subject_key_for` raises
for a missing row; `gated_subject_keys` and `is_gated` degrade to empty/false.

Is that the right split? Name a caller where it is wrong — where a lenient answer hides a real
problem, or a strict one crashes a path that should continue.

## 3. Rank what is left

Order by who it hurts: stops healthy work > lets broken work run > audit. The prior round's ordering
was accepted; challenge it if the last three fixes changed the balance.

## Rules

- Cite file and function. A finding without a locator cannot be verified.
- Label each `confirmed` (traced in the source in front of you) or `plausible`.
- Name what would falsify it.
- Say plainly if the shape is gone. That is a real answer and I will record it as one.

# SECTION C-LAW

# FILE: AGENTS.md (lines 52,78)

## Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 -- CI)

Measured 2026-11-19 (`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md`): nine of the
ten below have a *running* mechanism — a lint rule, a doctor check, or a test that carries them.
**Law 9 has none, and cannot have one in the kernel**: it is a property of the commit, not the tree.
It is enforced in CI by `tools/tests_first_gate.py`, which fails a change under `holon/`,
`adapters/`, `install.py` or `tools/` that brings no change under `tests/`.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".


# FILE: docs/BYLAWS.md (lines 124,124)

## 6. `holon.toml` reference

# SECTION D-EVIDENCE

# FILE: holon/execution/breaker.py (lines 1,544)

"""The breaker: a per-subject circuit breaker with a half-open probe.

WHY THIS EXISTS. The previous breaker derived its state from `runs` joined to `tasks`, grouped by
`(parent_id, stage)` -- a per-firing key. Recurring work gets a NEW work and a NEW `parent_id` on
every firing, so the count reset to zero each time and the breaker never engaged. Measured live on
2026-11-20: one template had **286 works and 151 failed runs** while its schedule read
`failure_streak=0`. That is the estate's worst offender, never once backed off.

Three further defects it fixes:

  * It filtered `status='failed'`, so the 47 timeout runs -- a harness stopped at its deadline --
    were invisible to it.
  * It keyed on nothing but `(work, stage)`, so there was no way to say "this OPERATION keeps
    failing" across its firings.
  * A time-based ladder re-arms a broken thing on a timer. The 10-minute doubling capped at a day
    still means a deterministically failing job gets a fresh chance every day, forever.

THE DESIGN (docs/design/2026-11-21-automation-rearchitecture.md §3):

  * the key is the SUBJECT (`template:`, `work:`, `employee:`, `schedule:`), which is stable across
    firings -- this is the actual fix;
  * the PRIMARY classification is the BOUNDARY (which step the kernel just ran), because it is
    populated on 100% of attempts while `runs.failure_class` is NULL or 'unknown' on 80% of them;
  * `FAILURE_CLASSES` demotes to mechanism metadata that selects a retry budget inside `execution`;
  * a gate releases through a HALF-OPEN probe -- `gated -> probing -> clear | gated` -- never on a
    clock, and a failed probe does not refund the retries already spent.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from holon.core import vocab

# The subject kinds a breaker row may name. A dispatch that failed before it claimed work has no
# work to key on, so the dispatch target is the subject -- which is why this is not simply
# "template or work".
# `adopted` names a unit the kernel WATCHES rather than runs -- a systemd timer or a crontab entry
# recorded in the adopted registry. It is here because R7 puts the lifecycle over adopted units too,
# and a lifecycle whose subjects cannot be keyed cannot be gated, measured or reported on.
SUBJECT_KINDS = ("template", "work", "employee", "schedule", "adopted")


def subject_key(kind: str, ref: str) -> str:
    """The stable name of the thing that keeps failing.

    `template:<task_id>` for a recurring operation is the load-bearing one: two firings of one
    operation are two works and ONE subject, so the streak accumulates across them instead of
    resetting. Keying on the work is what made the old breaker inert.
    """
    if kind not in SUBJECT_KINDS:
        raise ValueError(f"{kind!r} is not a breaker subject kind; it must be one of {SUBJECT_KINDS}")
    if not ref:
        raise ValueError("a breaker subject needs the id it is about")
    return f"{kind}:{ref}"


def disposition_for(boundary: str, failure_class: str | None) -> tuple[str, int]:
    """What to do about a failure, and how many attempts it gets first.

    Returns `(mode, retry_budget)`. The boundary decides the mode; the class only picks the budget
    inside `execution`, because the class is absent on most failures and the boundary never is.

    A boundary this build does not know is refused rather than guessed: a silent default here would
    put an unknown failure mode into the breaker's rows, and a row with a mode nothing reads is a
    failure nobody sees.
    """
    if boundary not in vocab.BREAKER_BOUNDARIES:
        raise ValueError(f"{boundary!r} is not a breaker boundary; it must be one of "
                         f"{vocab.BREAKER_BOUNDARIES}")
    if boundary == "dispatch":
        # A DISPATCH CRASH gets ONE retry, not zero. The distinction is what the failure IS: an
        # operational REFUSAL is a condition that will still hold on the next attempt (a spent
        # allowance, an active backoff), so spending an attempt on it buys nothing. A CRASH is an
        # event -- the process raised -- and a single crash is not a pattern. Measured live
        # 2026-11-21: exactly 6 crashes all-time on 3 schedules, all on one day, each a single
        # event; budget 0 would have gated all three permanently on the first crash, and nothing
        # would ever clear them because a gate must not open on a clock.
        #
        # One retry lets a transient crash pass while a schedule that crashes again is gated --
        # which is the shape the breaker is for. Note the recorder only routes CRASHES here; a
        # refusal is deliberately not recorded at all (see `Kernel.record_dispatch`).
        return "operational", 1
    if boundary == "contract_rubric":
        return "rubric", max(0, vocab.BREAKER_THRESHOLDS["rubric"] - 1)
    if boundary == "verification_efficacy":
        return "efficacy", 0
    # execution: the class chooses the budget.
    cls = failure_class or None
    if cls in ("permission", "missing_dependency", "invalid_configuration", "tools_refused"):
        return "operational", 0
    if cls == "command_error":
        # It ran, and reported failure. A second attempt is the same command failing the same way,
        # so this is efficacy: no retry, a rework.
        return "efficacy", 0
    if cls in ("route_timeout", "deadline", "no_output"):
        return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)
    # NULL and 'unknown': ONE retry, not zero. FOUND BY THE ROUND-32 REVIEW (S1): with zero, the
    # FIRST unclassified failure gates, and a NULL class has no `[breaker] class_checks` key, so
    # `check_id` is None and `enter_probing` refuses it -- the gate cannot auto-re-arm and only the
    # Chair's release clears it. That is 615 of 758 failed runs on this estate (81.1%) frozen by a
    # single hiccup the classifier could not name. The absence of a class is the classifier's
    # SILENCE, not evidence of a broken automation, so it gets the benefit of the doubt. Not three
    # either: a pattern of unclassified failures is still a pattern, and two in a row stops.
    if cls is None or cls == "unknown":
        return "agent", 1
    # Any OTHER class: a real, named cause the disposition above did not claim. It keeps the
    # class's own budget rather than a guess.
    return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Breaker:
    """The gate table, read and written through one object.

    Every method is a single transaction or a single statement, because this is consulted on the
    claim path: a breaker that takes a second lock is a breaker that stops the heartbeat.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def gate(self, subject: str, stage: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage)).fetchone()

    def streak(self, subject: str, stage: str) -> int:
        row = self.gate(subject, stage)
        return int(row["streak"]) if row else 0

    def is_gated(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "gated"

    def is_gated_at_any_stage(self, subject: str) -> bool:
        """Whether this subject is gated at ANY boundary, not just one named stage.

        A reader that names a stage cannot find a gate recorded at another: `schedule_gated` asked
        `is_gated("schedule:<id>", "execute")` while a dispatch CRASH is recorded at stage `dispatch`
        -- a BOUNDARY, not a task stage -- so a schedule the breaker had stopped kept firing. Same
        defect as round 11, one reader over.

        One indexed lookup on `(subject_key, state)`, and False when the breaker is off or has no
        gates at all.
        """
        return bool(self.conn.execute(
            "SELECT 1 FROM automation_gates WHERE subject_key=? AND state='gated' LIMIT 1",
            (subject,)).fetchone())

    def is_probing(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "probing"

    def gated_subjects(self) -> list[dict]:
        """Every OPEN gate: `gated`, and `probing` -- a gate whose one probe has not resolved.

        `state='gated'` alone hid a released gate whose probe never ran, because the probe may never
        run at all: the work was deleted, the dispatch crashed before creating a run, or the schedule
        was retired in the meantime. The row then vanished from `holon lifecycle gates` and
        `release()` refused it (`is_gated` is False), so there was no operator path back. That is the
        same defect as a gate with no release, one state over.

        A `probing` gate is NOT reported as blocking -- `is_gated` stays False and the claim path
        ignores it, correctly, because the whole point of releasing is to let one run through. It is
        reported so the operator can see the probe is outstanding and re-release it.
        """
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates WHERE state IN ('gated','probing') "
            "ORDER BY gated_at")]

    def list_gates(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates ORDER BY gated_at, subject_key")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def record_failure(self, subject: str, stage: str, mode: str, *, retry_after: int | None = None,
                       check_id: str | None = None, note: str | None = None) -> str:
        """Count a failure and gate the subject once it has spent its budget.

        Returns the resulting state: `'gated'`, `'probing'` or `'retrying'`. The streak is
        incremented on the row whether or not it gates, because the whole point is that it survives
        across firings -- that is the defect this class exists to fix.
        """
        if mode not in vocab.FAILURE_MODES:
            raise ValueError(f"{mode!r} is not a failure mode; it must be one of {vocab.FAILURE_MODES}")
        row = self.gate(subject, stage)
        n = (int(row["streak"]) if row else 0) + 1
        # THE BUDGET, NOT THE MODE, DECIDES. `disposition_for` computes how many attempts a
        # failure deserves (0 for a refused environment, 1 for an undiagnosed one, the agent
        # threshold for a transient route failure) and `retry_after` carries it here. Recomputing
        # it from `mode` alone applied the full agent budget to the 81% of failures that carry no
        # class at all -- the one group nobody has diagnosed.
        limit = vocab.BREAKER_THRESHOLDS[mode] if retry_after is None else max(0, int(retry_after)) + 1
        # A GATED SUBJECT STAYS GATED. Found by the round-26 review: with two runs of one subject
        # in flight -- which `unlimited` makes likely, since it drops the per-department concurrency
        # ceiling -- the first can close `operational` (limit 1, so it gates) and the second
        # `agent` (retry_after 3, so limit 4). `n = 2 < 4` then wrote `retrying` OVER the gate.
        # A second failure unlocked the gate. That inverts the breaker: a subject that has failed
        # twice is more proven broken, not less, and the mode with the larger budget must not
        # overwrite the mode that already gated it. Only a probe resolving or the Chair's release
        # opens a gate.
        already_gated = bool(row) and row["state"] in ("gated", "probing")
        gated = already_gated or n >= limit
        state = "gated" if gated else "retrying"
        # ...and the mode that gated is the mode that names the repair: `operational` means fix a
        # dependency, `efficacy` means the prompt or the criterion. Letting a later transient
        # failure relabel it `agent` -- "the body kept dying" -- sends the operator to the wrong
        # fix, which is the failure round 24 closed for refusals.
        if already_gated:
            mode = row["mode"]
        # A caller that named no check must not erase the binding that says what repairs this. Same
        # class of bug round 15 fixed for probes: `ON CONFLICT ... check_id=excluded.check_id`
        # wrote NULL over `unit.down`.
        bound = check_id if (check_id or "").strip() else (row["check_id"] if row else None)
        self.conn.execute(
            "INSERT INTO automation_gates "
            "(subject_key, stage, state, mode, streak, gated_at, check_id, note, probe_at) "
            "VALUES (?,?,?,?,?,?,?,?,NULL) "
            "ON CONFLICT(subject_key, stage) DO UPDATE SET "
            "state=excluded.state, mode=excluded.mode, streak=excluded.streak, "
            "gated_at=excluded.gated_at, check_id=excluded.check_id, note=excluded.note, "
            "probe_at=NULL",
            (subject, stage, state, mode, n,
             _now() if gated else (row["gated_at"] if row else None), bound, note))
        return state

    def revert_stale_probes(self, older_than_s: int = 900) -> int:
        """Return probes older than `older_than_s` to `gated`. Returns the count reverted.

        `probe_at` was written when a gate was released and cleared when it resolved, and nothing
        read it. This is the read: a probe opened fifteen minutes ago with no run behind it is not in
        flight, and a reader must not be told it is.

        Fifteen minutes because the heartbeat is two minutes: a probe that has not resolved in seven
        ticks was not going to. The row goes back to `gated`, which is the honest state -- it is
        visible in `lifecycle gates` and the Chair can release it again.

        Called from the heartbeat beside `sweep_orphans`, which does the same job for a gate whose
        subject went away.
        """
        # THE CUTOFF IS COMPUTED IN PYTHON, NOT BY SQLITE. `probe_at` is written by `_now()` as
        # `YYYY-MM-DDTHH:MM:SS.ffffffZ`; SQLite's `datetime('now', ?)` emits
        # `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- 'T' (0x54) against ' ' (0x20) --
        # so whenever both fall on the same UTC date the comparison asks `'T' < ' '`, which is
        # always False. A same-day probe never reverted: it stayed `probing`, which means
        # un-excluded, until the next UTC day -- 24 hours, not the fifteen minutes this method
        # promises. Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced
        # it here.
        cutoff = _utcnow() - timedelta(seconds=int(older_than_s))
        cut = cutoff.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        n = self.conn.execute(
            "SELECT count(*) FROM automation_gates WHERE state='probing' AND probe_at IS NOT NULL "
            "AND probe_at < ?", (cut,)).fetchone()[0]
        if not n:
            return 0
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE state='probing' AND probe_at IS NOT NULL AND probe_at < ?",
            (_now(), cut))
        return int(n)

    def sweep_orphans(self) -> int:
        """Drop gates whose subject has no work left to gate. Returns the count dropped.

        WHY A SWEEP. A `work:` gate is written when a one-off work fails, and a one-off work can be
        cancelled, replanned or garbage-collected. Nothing then clears its gate: `gated_task_ids()`
        finds no ready task to exclude, and the claim path stops consulting it — while
        `holon lifecycle gates` lists it forever, and a Chair release of it opens a probe run for
        work that does not exist.

        A gate that outlives its subject is the same defect class as a gate with no release: the
        mechanism stops something and then cannot be cleaned up, so it accumulates. Found while
        answering "can an automation get permanently stuck?" — it can, without ever having been
        gated in a way anyone sees.

        `template:` gates are kept unconditionally. A recurring operation may have no firing in
        flight at the moment of the sweep, and its gate is about the OPERATION, not one work:
        sweeping those would make the breaker inert exactly when the operation is between firings,
        which is the state the estate is in most of the time.

        Called from the heartbeat beside `sweep_leases`, which does the same job for runs whose work
        went away.
        """
        # A TERMINAL STATUS IS AS GONE AS A DELETED ROW. Law 4 sends status changes through
        # `Work._set`, which sets `status='cancelled'` -- it does not delete the task. So a sweep
        # that asked only "does the row exist" never dropped a cancelled work's gate, and
        # `holon lifecycle gates` listed it forever while a Chair release opened a probe run for work
        # that no longer exists. With round 33's join requiring a READY task, such a gate was also
        # invisible to `gated_task_ids` -- neither enforced nor cleaned. Found by the round-35 review.
        #
        # `failed` IS KEPT: `Work.replan` reopens a failed work BY ID, so its gate is about to matter
        # again. Sweeping it would drop the breaker's memory of the very work the Chair is retrying.
        gone = [r[0] for r in self.conn.execute(
            "SELECT g.subject_key FROM automation_gates g "
            "WHERE g.subject_key LIKE 'work:%' AND ("
            "  NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = substr(g.subject_key, 6))"
            "  OR EXISTS (SELECT 1 FROM tasks t WHERE t.id = substr(g.subject_key, 6) "
            "             AND t.status IN ('cancelled', 'done')))")]
        for key in gone:
            self.conn.execute("DELETE FROM automation_gates WHERE subject_key=?", (key,))
        # EVERY POPULATION THAT HAS A TABLE, not only `work:`. A gate on a deleted SCHEDULE or a
        # deleted ADOPTED unit was un-sweepable: listed forever, releasable, never enforced. Found
        # by the round-35 review. `template:` is deliberately absent -- a template is a standing
        # operation and its gate is about the operation, not a firing.
        # Each population is checked only if its table exists: a gate table can outlive a schema
        # that never had one, and a sweep that raises on a missing table would stop the heartbeat.
        for key, table, col, prefix, n in (
                ("schedule", "schedules", "id", "schedule:", 10),
                ("adopted", "adopted_automations", "id", "adopted:", 9)):
            try:
                rows = self.conn.execute(
                    f"SELECT g.subject_key FROM automation_gates g "
                    f"WHERE g.subject_key LIKE ? AND NOT EXISTS ("
                    f"  SELECT 1 FROM {table} t WHERE t.{col} = substr(g.subject_key, ?))",
                    (prefix + "%", n)).fetchall()
            except sqlite3.OperationalError:
                continue
            for r in rows:
                self.conn.execute("DELETE FROM automation_gates WHERE subject_key=?", (r[0],))
        return len(gone)

    def record_success(self, subject: str, stage: str) -> None:
        """A verified success clears the subject: the gate and the streak both go."""
        self.conn.execute("DELETE FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage))

    def enter_probing(self, subject: str, stage: str, *, check_passed: bool,
                      check: str | None = None) -> bool:
        """Half-open: release a gated subject to exactly one probe run.

        Refuses unless the subject is gated AND its bound check passed. Time is not a repair, which
        is the whole correction of the old ladder.

        `check` names WHICH check passed. When the gate names one, it must match: a gate that says
        "re-arms when unit.down passes" has not been repaired by unit.up passing, and ignoring the
        name would make the column decorative.
        """
        # STRICT: only a `gated` subject enters probing. A `probing` subject already has a probe in
        # flight, and `release()` -- not this -- is the operator's re-release path for one that
        # never ran. Widening both guards to the same text landed the fix on the wrong method once;
        # each keeps its own rule and its own comment.
        row = self.gate(subject, stage)
        if row is None or row["state"] != "gated":
            return False
        # NO CHECK BOUND, NO AUTOMATIC RE-ARM. `check_id` is the gate's own statement of what has
        # to be repaired. A subject gated with none has made no such statement, and opening it on a
        # passed check that was never named would be a gate that opens on nothing -- the old
        # ladder's failure in new clothing. The Chair's `release()` remains the only path for those.
        if not check_passed:
            return False
        bound = (row["check_id"] or "").strip()
        if not bound:
            return False
        # THE NAME MUST MATCH. A gate that says "re-arms when unit.down passes" has not been
        # repaired by unit.up passing; ignoring the name would make `check_id` decorative in the
        # one place it decides something.
        if check is not None and check != bound:
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=? WHERE subject_key=? AND stage=?",
            (_now(), subject, stage))
        return True

    def release(self, subject: str, stage: str, *, by: str = "chair") -> bool:
        """An operator release: the one way a gate opens without a check passing.

        `probing` is releasable too. A probe that never ran -- work deleted, dispatch crashed before
        it created a run, schedule retired meanwhile -- left the row in a state `is_gated` rejects,
        so the one escape from a gate was unavailable exactly when it was most needed.
        """
        row = self.gate(subject, stage)
        if row is None or row["state"] not in ("gated", "probing"):
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=?, note=coalesce(note,'')||' released by '||? "
            "WHERE subject_key=? AND stage=?", (_now(), by, subject, stage))
        return True

    def record_probe_failure(self, subject: str, stage: str) -> None:
        """A failed probe re-locks WITHOUT refunding the retries already spent.

        Handing the budget back is how a flapping automation gets three more chances every time it
        flaps. The streak is deliberately untouched.
        """
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE subject_key=? AND stage=?", (_now(), subject, stage))

# ── the join from a run to its subject ────────────────────────────────────────
#
# The breaker is keyed on what keeps failing, and a run does not know what that is: it knows its
# task, and the task knows its parent work, and the WORK knows whether it is a firing of a recurring
# operation. This is that join, in one place, so the claim path and the recording path cannot
# disagree about which subject a task belongs to.

def subject_for(conn: sqlite3.Connection, task_id: str) -> tuple[str, str] | None:
    """`(subject_key, stage)` for a task, or None when the task has no work to belong to.

    A task whose parent work was created by `_fire_recurring` carries
    `requested_by = 'recurring:<template_task_id>'`. That template id is the STABLE name of the
    operation, which is the whole fix: two firings are two works and one subject.
    """
    row = conn.execute(
        "SELECT t.stage AS stage, w.id AS work_id, w.requested_by AS requested_by "
        "FROM tasks t JOIN tasks w ON w.id = t.parent_id WHERE t.id=?", (task_id,)).fetchone()
    if row is None:
        return None
    stage = row["stage"]
    if not stage:
        return None
    req = row["requested_by"] or ""
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            return f"template:{template}", stage
    return f"work:{row['work_id']}", stage


def subject_keys_for(conn: sqlite3.Connection, task_id: str) -> list[tuple[str, str]]:
    """Every `(subject_key, stage)` this task's gate can be recorded under.

    THE WRITER MUST MATCH THE READER. `gated_task_ids` excludes a ready task when a gate matches
    EITHER `template:<id>` or `work:<id>`, at ANY stage -- that is what round 33 changed, to stop a
    gate on one stage holding the whole work. But `record_run_outcome` still resolved ONE key and ONE
    stage through `subject_for`, so a successful run cleared `(template:T, t.stage)` and left the
    `(work:w, ...)` or boundary-stage row untouched: the gate never opened, `revert_stale_probes`
    re-locked it fifteen minutes later, and a healthy automation was blocked again. A failed probe
    had the mirror defect -- `is_probing` asked one stage, missed the probe, and let broken work run.

    Found by the round-35 review, which named it the eighth instance of the reader-vs-writer shape
    and pointed out it was introduced by the fix for the seventh. That is the shape's real cost:
    every fix is a new pair of readers and writers to keep in agreement.

    Returns the primary key first, so a caller that wants one has a stable choice.
    """
    row = conn.execute(
        "SELECT t.stage AS stage, w.id AS work_id, w.requested_by AS requested_by "
        "FROM tasks t JOIN tasks w ON w.id = t.parent_id WHERE t.id=?", (task_id,)).fetchone()
    if row is None or not row["stage"]:
        return []
    stage = row["stage"]
    req = row["requested_by"] or ""
    out: list[tuple[str, str]] = []
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            out.append((f"template:{template}", stage))
    out.append((f"work:{row['work_id']}", stage))
    return out


def record_run_outcome(conn: sqlite3.Connection, task_id: str, status: str,
                       failure_class: str | None, check: str | None = None) -> str | None:
    """Feed a finished run to the breaker. Returns the resulting state, or None if not applicable.

    A run that SUCCEEDED clears its subject's streak for that stage -- a verified success is the
    only thing that may reset a breaker, because a run that merely completed without failing is
    exactly what a flapping automation also produces between flaps.

    A run that failed or timed out counts. Both, deliberately: a timeout is a harness stopped at its
    deadline, and the old breaker's `status='failed'` filter made 47 of them invisible.

    `check` names the `[checks.class]` entry whose passing repairs this class of failure, from
    `[breaker] class_checks`. The caller supplies it because this is a module function with no
    instance; the kernel invents nothing, so None is a normal value.
    """
    # EVERY KEY THE READER MATCHES, not the one `subject_for` happens to name first. Round 33
    # widened `gated_task_ids` to two keys and any stage; this writer still resolved one of each, so
    # a success cleared a row that did not exist and left the real gate standing. See
    # `subject_keys_for`.
    subjects = subject_keys_for(conn, task_id)
    if not subjects:
        return None
    key, stage = subjects[0]
    b = Breaker(conn)
    if status == "succeeded":
        for k, st in subjects:
            b.record_success(k, st)
        return "cleared"
    if status not in ("failed", "timeout"):
        return None
    # A FAILED PROBE RE-LOCKS; it does not start a new failure. The two are different events with
    # different correct handling, and routing them through one path cost the gate its repair
    # binding: `record_failure` overwrites `check_id` with the value it was given (None), so a
    # check-bound gate became a gate whose repair nothing could detect, the streak was handed a
    # fresh increment instead of keeping the one already spent, and `probe_at` was left set on a
    # row that was no longer probing.
    # A PROBE MAY BE IN FLIGHT AT ANY OF THE KEYS THIS TASK CAN BE GATED UNDER. Asking only the
    # primary one meant a probe on `work:<id>` or at a boundary stage was missed, `record_failure`
    # opened a NEW `retrying` streak beside it, and the probe row stayed `probing` -- which
    # `gated_task_ids` ignores -- so broken work ran until `revert_stale_probes` caught it.
    probing = [(k, st) for k, st in subjects if b.is_probing(k, st)]
    if probing:
        for k, st in probing:
            b.record_probe_failure(k, st)
        return "re-locked"
    mode, budget = disposition_for("execution", failure_class)
    # `check` is passed IN by the caller, which holds the kernel's config: this is a module function
    # with no instance and no business reading an instance's toml. Passing None is correct for a
    # class no `[breaker] class_checks` entry names, and `record_failure` keeps any binding already
    # on the row.
    # A FAILURE COUNTS AT EVERY KEY, for the same reason a success clears every key: the reader
    # excludes on any of them, so recording on one leaves the others free to claim.
    out = None
    for k, st in subjects:
        out = b.record_failure(k, st, mode, retry_after=budget, check_id=check,
                               note=f"{status}: {failure_class or 'unclassified'}")
    return out


def gated_task_ids(conn: sqlite3.Connection) -> list[str]:
    """Ready task ids whose subject is gated, for `claim`'s exclusion list.

    One query, because this runs on every claim: a breaker that costs a per-task round trip is a
    breaker that slows the common path, and L4 of the round that designed it says the common path
    must not pay for the uncommon one.
    """
    # A GATED SUBJECT STOPS THE WHOLE WORK, NOT THE ONE TASK AT ITS STAGE. The join used to require
    # `g.stage = t.stage`, so a gate on `execute` excluded the execute task and left `plan` and
    # `verify` of the same firing claimable -- the gate said "stopped" and two-thirds of the work ran
    # anyway. It also could not match a gate recorded at a BOUNDARY (`dispatch`), because a boundary
    # is not a task stage. Both found by the round-32 review, which noted that round 31 fixed
    # `schedule_gated` and walked past the function the original finding named.
    #
    # One subquery resolves each task to its SUBJECT; the gate test is then on the subject alone.
    sql = (
        "SELECT t.id FROM tasks t "
        "JOIN tasks w ON w.id = t.parent_id "
        "WHERE t.status='ready' AND EXISTS ("
        "  SELECT 1 FROM automation_gates g "
        "  WHERE g.state='gated' AND g.subject_key IN ("
        "    (CASE WHEN w.requested_by LIKE 'recurring:%' "
        "    THEN 'template:' || substr(w.requested_by, 11) "
        "    ELSE 'work:' || w.id END), 'work:' || w.id))"
    )
    return [r[0] for r in conn.execute(sql)]

# FILE: holon/execution/lifecycle.py (lines 1,232)

"""The automation lifecycle: autonomy is granted, not assumed.

WHY THIS EXISTS. An automation could be created, armed and left running with nothing recording
whether anyone had ever looked at it. The Chair asked for the opposite: every automation runs in
`testing` until its quality has been reviewed, and full autonomy is a deliberate flip
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.4).

THE RULES THIS MODULE HOLDS, and they are the whole design:

  * four states -- proposed, testing, production, retired -- declared in `vocab` (law 5);
  * testing is REAL work on the REAL cadence. A shadow mode would prove nothing, because "it
    operationalizes itself" is a claim about real runs;
  * **only the Chair may grant production.** The kernel may not, and neither may an employee. This
    is checked here rather than in the CLI, because a CLI check is one edit away from being
    bypassed and a transition function is not;
  * `retired -> production` is refused: a retired automation comes back through testing, so it
    cannot regain autonomy without being looked at again;
  * production may be DEMOTED to testing at any time, because a regression is exactly the case
    where autonomy should be withdrawn rather than defended.

Every change writes its actor, its time and its note, so "who trusted this, and when" is answerable
from the row rather than from a worklog.
"""

from __future__ import annotations

import sqlite3

from holon.core import vocab
from holon.execution import breaker

CHAIR = vocab.CHAIR

# The legal transitions. Anything not listed here is refused, including a "transition" to the state
# the row is already in -- re-stamping a row is how a record of who changed what stops meaning
# anything.
_ALLOWED: dict[str, tuple[str, ...]] = {
    "proposed": ("testing", "retired"),
    "testing": ("production", "retired", "testing"),
    "production": ("testing", "retired"),
    "retired": ("testing",),
}


class LifecycleError(RuntimeError):
    """A state change that would grant autonomy to the wrong actor, or skip a required state."""


def _check_kind(kind: str) -> None:
    if kind not in vocab.AUTOMATION_KINDS:
        raise ValueError(f"{kind!r} is not an automation kind; it must be one of "
                         f"{vocab.AUTOMATION_KINDS}")


def _check_state(state: str) -> None:
    if state not in vocab.AUTOMATION_STATES:
        raise ValueError(f"{state!r} is not an automation state; it must be one of "
                         f"{vocab.AUTOMATION_STATES}")


class Lifecycle:
    """The lifecycle table, read and written through one object.

    Deliberately small: every rule the Chair set is one `if` in `set_state`, in the one place a
    state can change. A second writer would be a second chance to get the flip wrong.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def row(self, kind: str, ref: str) -> sqlite3.Row | None:
        _check_kind(kind)
        return self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE kind=? AND ref=?", (kind, ref)).fetchone()

    def state_of(self, kind: str, ref: str) -> str | None:
        row = self.row(kind, ref)
        return row["state"] if row else None

    def is_production(self, kind: str, ref: str) -> bool:
        return self.state_of(kind, ref) == "production"

    def by_state(self, state: str) -> list[dict]:
        _check_state(state)
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE state=? ORDER BY kind, ref", (state,))]

    def all(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle ORDER BY kind, ref")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def declare(self, kind: str, ref: str, *, actor: str, note: str | None = None) -> str:
        """Record a newly-declared automation. It starts PROPOSED, never testing or production.

        Proposed rather than testing because a declaration is not evidence: until the thing has run,
        nobody knows whether it works. A caller that wants it running moves it to testing explicitly,
        which is the moment a human can see it happen.
        """
        _check_kind(kind)
        if not ref:
            raise ValueError("an automation lifecycle row needs the id it is about")
        if self.row(kind, ref) is not None:
            raise LifecycleError(f"{kind}:{ref} already has a lifecycle row")
        self.conn.execute(
            "INSERT INTO automation_lifecycle (kind, ref, state, since, changed_by, note) "
            "VALUES (?,?,?,?,?,?)",
            (kind, ref, "proposed", _now(), actor, note))
        return "proposed"

    def set_state(self, kind: str, ref: str, state: str, *, actor: str,
                  note: str | None = None, dossier: str | None = None) -> str:
        """Move a row to `state`, or refuse.

        The actor check for the flip lives HERE and not in the CLI: the grant of autonomy is the one
        transition worth protecting, and it must not depend on which command called this.
        """
        _check_kind(kind)
        _check_state(state)
        row = self.row(kind, ref)
        if row is None:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref} -- declare it first")
        current = row["state"]
        if current == state:
            raise LifecycleError(f"{kind}:{ref} is already {state}")
        if state not in _ALLOWED.get(current, ()):
            raise LifecycleError(
                f"{current} -> {state} is not a legal transition for {kind}:{ref}; "
                f"from {current} a row may go to {', '.join(_ALLOWED.get(current, ())) or 'nowhere'}")
        # THE FLIP. Only the Chair grants autonomy. `kernel` is not the Chair: the heartbeat runs
        # unattended, and a mechanism that can grant autonomy to itself on a timer is not a
        # mechanism with an owner.
        if (current, state) == vocab.LIFECYCLE_FLIP and actor != CHAIR:
            raise LifecycleError(
                f"only the Chair may move {kind}:{ref} from testing to production (tried as {actor!r})")
        # THE FLIP NEEDS THE EVIDENCE. R4 gives the Chair the grant; R5 exists to produce what the
        # grant should rest on. `set_dossier` has said so in its docstring since it was written --
        # "a Chair flipping to production with no dossier attached is a decision taken without the
        # evidence R5 exists to produce" -- and nothing enforced it. It was prose.
        #
        # Narrow on purpose: only `testing -> production`. Retiring, returning to testing and
        # declaring all remain open without one, because none of them grant autonomy and a rule
        # that blocked them would be an obstacle rather than a guard. A BLANK string does not
        # count -- `dossier=""` is the absence of evidence wearing evidence's clothes.
        if (current, state) == vocab.LIFECYCLE_FLIP:
            attached = (dossier or "").strip() or (row["dossier"] or "").strip()
            if not attached:
                raise LifecycleError(
                    f"{kind}:{ref} may not move from testing to production without a quality "
                    f"dossier: R5 exists to produce the evidence this grant rests on. Attach one "
                    f"with `holon lifecycle dossier {ref}` or pass dossier=<path>")
        # A BLANK `dossier` IS NOT AN INSTRUCTION TO ERASE THE POINTER. The guard above accepts a
        # stored path when the argument is blank -- right -- and then `COALESCE(?, dossier)` wrote
        # that blank over it, because SQLite returns the empty string rather than NULL. Promoting an
        # automation with `dossier=""` therefore produced a `production` row with no dossier, which
        # is the exact state the rule exists to prevent, reached through the command whose purpose
        # is to attach the evidence. Found by the round-26 review; the fix is to pass NULL when the
        # caller named nothing, so COALESCE keeps the stored value.
        self.conn.execute(
            "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, note=COALESCE(?, note), "
            "dossier=COALESCE(?, dossier) WHERE kind=? AND ref=?",
            (state, _now(), actor, note, (dossier or None), kind, ref))
        return state

    def set_dossier(self, kind: str, ref: str, path: str) -> None:
        """Attach the quality dossier's location, without changing state.

        Separated from `set_state` because a dossier is evidence, and evidence arriving is not a
        state change. A Chair flipping to production with no dossier attached is a decision taken
        without the evidence R5 exists to produce.
        """
        cur = self.conn.execute(
            "UPDATE automation_lifecycle SET dossier=? WHERE kind=? AND ref=?", (path, kind, ref))
        if cur.rowcount == 0:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref}")


def subject_key_for(conn, kind: str, ref: str) -> str:
    """The breaker/dossier subject key for a lifecycle row.

    ONE AUTOMATION, THREE IDENTITY SPACES. `automation_lifecycle` keys an operation by its SCHEDULE
    id (`sch_…`), because that is what an operator enables and disables. The breaker and the dossier
    key it by its TEMPLATE task id (`template:tsk_…`), because that is what is stable across
    firings. Adopted units are named by their unit, not by a row id. Left unjoined, a dossier asked
    for by schedule id reported zero runs for a live operation -- which reads as "this automation has
    never done anything" rather than as "I asked with the wrong id".

    This is the one place the three are translated, so no caller has to know which it holds.
    """
    if kind not in vocab.AUTOMATION_KINDS:
        raise ValueError(f"{kind!r} is not an automation kind; it must be one of "
                         f"{vocab.AUTOMATION_KINDS}")
    if kind == "operation":
        row = conn.execute("SELECT template_id FROM schedules WHERE id=?", (ref,)).fetchone()
        template = row["template_id"] if row else None
        if not template:
            raise ValueError(
                f"operation {ref!r} has no template: a recurring schedule without one has no stable "
                f"identity to key a gate or a dossier by")
        return breaker.subject_key("template", template)
    if kind == "wake":
        # AN UNKNOWN ID RAISES HERE TOO. This branch returned `schedule:<ref>` with no lookup at all,
        # so an id nothing held produced a key naming a schedule that does not exist -- the defect
        # round 30 fixed for `adopted`, in the branch one `if` above. Found by the round-32 review.
        # A wake IS a schedule, so the check is a schedules lookup.
        row = conn.execute("SELECT id FROM schedules WHERE id=?", (ref,)).fetchone()
        if row is None:
            raise ValueError(
                f"wake schedule {ref!r} is not in the schedules table: there is no row to name a "
                f"subject key by, and a key built from the id alone would name nothing")
        return breaker.subject_key("schedule", ref)
    # adopted: the unit name is the identity, because the row id is the kernel's bookkeeping.
    #
    # AN UNKNOWN ID RAISES, AS IT DOES FOR AN OPERATION. This read `row["unit"] if row else ref`, so
    # an id with no row returned `adopted:<the id>` -- a subject key naming an automation that does
    # not exist. Every consumer then described nothing and reported it as a live automation: the
    # dossier's measured writes said zero, the breaker gated a subject nobody runs, the window
    # counted a schedule that is not there. Found by the round-26 review and confirmed against the
    # live estate, where `adopted:auto_nope` came back without a word while `operation:sch_nope`
    # raised. A wrong id must not look like a right one.
    row = conn.execute("SELECT unit FROM adopted_automations WHERE id=?", (ref,)).fetchone()
    if row is None:
        raise ValueError(
            f"adopted automation {ref!r} is not in the registry: there is no row to name a subject "
            f"key by, and a key built from the id alone would name nothing")
    return breaker.subject_key("adopted", row["unit"])


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

# SECTION E-LEDGER

# FILE: research/audits/context-pack-2026-11-22-round-40/LEDGER-NEW.md (lines 1,6)

# Rounds 37-40

| Round 37, 2026-11-22 (the eighth instance: my fix for the seventh created it) | The round-35 review, recovered by re-sending the pack after the first reply proved unreachable, confirmed the shape is STILL present and named the cause: round 33 widened `gated_task_ids` to accept `template:` OR `work:`, at ANY stage -- but `record_run_outcome` still resolved ONE key and ONE stage through `subject_for`. Reproduced: with a `work:w1` gate on a recurring work, a SUCCESSFUL run called `record_success('template:tpl_1','execute')`, which deleted 0 rows and left the gate standing, so a healthy automation stayed blocked until `revert_stale_probes` re-locked it fifteen minutes later. The mirror defect: a probe opened at `work:<id>` was missed by `is_probing(primary_key, stage)`, so a failed probe opened a NEW `retrying` streak beside it and left the probe row `probing` -- which `gated_task_ids` ignores -- letting broken work run until the reverter caught it. `subject_keys_for` now returns every `(key, stage)` the reader can match and the writer acts on all of them: a success clears every key, a failure records at every key, a failed probe re-locks at every key. The general cost is the shape's own: every fix is a new pair of readers and writers to keep in agreement, and widening one without the other manufactures the next defect | `test_a_failure_records_at_every_key_the_reader_matches`, `test_a_success_clears_every_key`, `test_a_work_key_gate_is_cleared_by_a_success`, `test_a_failed_probe_relocks_at_every_key`, `test_the_check_binding_survives_the_relock`, `test_subject_keys_for_names_the_work_key_last` (`tests.test_breaker.py`) |
| Round 38, 2026-11-22 (gates on dead subjects could never be swept) | The round-35 review's Finding 1B, confirmed and larger than reported. `sweep_orphans` asked whether the tasks ROW still exists, but law 4 sends status changes through `Work._set`, which sets `status='cancelled'` -- it does not delete. So a cancelled or done work's gate was never swept: `holon lifecycle gates` listed it forever and a Chair release opened a probe run for work that no longer exists. Worse than the review said: with round 33's join requiring a READY task, such a gate was also invisible to `gated_task_ids` -- neither enforced nor cleaned, exactly the accumulation the sweep exists to prevent. The same sweep examined `work:%` alone, so a gate on a DELETED schedule or a deleted adopted unit was un-sweepable too. The sweep now covers every population that has a table to check (`tasks` by status, `schedules` by row, `adopted_automations` by row) and deliberately never sweeps `template:`, because a template is a standing operation whose gate is about the operation rather than one firing. Each check tolerates a missing table, since a gate table can outlive a schema that never had one and a raising sweep would stop the heartbeat | `test_a_cancelled_work_gate_is_swept`, `test_a_done_work_gate_is_swept`, `test_a_failed_work_gate_is_kept`, `test_an_open_work_gate_is_kept`, `test_a_deleted_work_gate_is_still_swept`, `test_a_deleted_schedule_gate_is_swept`, `test_a_deleted_adopted_gate_is_swept`, `test_a_live_schedule_gate_is_kept`, `test_a_live_adopted_gate_is_kept`, `test_a_template_gate_is_still_never_swept` (`tests.test_breaker.py`) |
| Round 38, 2026-11-22 (an old guard encoded the defect) | a guard named a test asserting the schedule case that a `schedule:` gate survives the orphan sweep, on the stated ground that "no schedules table row is required to keep this". That assertion IS the accumulation: a gate on a deleted schedule was then un-sweepable forever. The test's legitimate concern is real -- a gate on a LIVE schedule must survive, or a broken schedule keeps dispatching -- so it is now two tests: a live schedule keeps its gate (the fixture creates the row), a deleted one loses it. Recorded because a guard that encodes a defect is harder to remove than a missing guard: it has a name, a docstring, and a green tick | `test_a_LIVE_schedule_gate_survives_the_sweep`, `test_a_DELETED_schedule_gate_is_swept` (`tests.test_breaker.py`) |
| Round 39, 2026-11-22 (a deleted schedule crashed every status surface) | Closing the residual 1C of the round-35 review, confirmed by driving it. Rounds 30-34 made `subject_key_for` raise for a missing row -- right, because a key built from an id alone names nothing. But the READERS inherited that strictness: `Kernel.gated_subject_keys` calls it, so a lifecycle row whose schedule has been DELETED makes `is_gated` RAISE where it used to return False. Measured: declare an operation, delete its schedule row, and `is_gated('operation','sch_x')` raised `ValueError: operation 'sch_x' has no template`. `Lifecycle.declare` does not verify the schedule exists and nothing deletes lifecycle rows when a schedule goes, so the state is reachable -- and `holon lifecycle list` would be followed by any status surface that iterates `Lifecycle.all()` crashing on the stale row. The readers now degrade: a subject that no longer exists has no keys, so `gated_subject_keys` returns `[]` and `is_gated` returns False. The strictness stays where a key is NAMED; a reader asked "is this stopped?" answers "no such automation" and "not stopped" identically, because they are the same answer. The stale lifecycle row still lists, which is correct: it is audit history | `test_a_live_operation_is_not_gated`, `test_a_schedule_gate_is_visible_through_a_live_operation`, `test_a_deleted_schedule_does_not_raise`, `test_the_stale_lifecycle_row_still_lists`, `test_an_unknown_ref_is_not_gated_either` (`tests.test_lifecycle_behaviour.py`) |

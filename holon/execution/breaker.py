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

import os
import sqlite3
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import ago as db_ago, now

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
    if cls == "result_landed":
        # THE HARNESS REPORTED THAT THE RESULT WAS ALREADY THERE. The run was not a failure of the
        # work -- the work was done before the body ran, and the body found it done. There is
        # nothing to retry: a second attempt finds the same result and reports the same thing. It is
        # EFFICACY (a rework, not a fault), budget 0, and it gets its own arm because the
        # CATCH-ALL BELOW would have given it `agent` with the agent budget -- i.e. it would have
        # been treated as a body that might succeed next time, which is the opposite of what it is.
        #
        # NO PRODUCTION PATH REACHES HERE TODAY, and the class says so. `_close_run` closes a
        # `result_landed` run as `succeeded` (the previous plan's A3, `dbacca4`), and every reader
        # that classifies -- the sweep, the reaper, the brief's "Measured cause" -- selects
        # `status IN ('failed','timeout')`, so a succeeded run is excluded. The 154 historical rows
        # carry the class and are already closed. This arm is not closing a live danger; it makes
        # the table say what it means, so the coverage guard can tell a named arm from the default.
        return "efficacy", 0
    if cls in ("route_timeout", "deadline", "no_output", "rate_limit", "provider_error"):
        # A throttle or a mid-stream provider error is the provider's, not the work's: it gets
        # the transient budget and a retry, exactly like a timeout. Before `rate_limit` existed
        # these runs were classed
        # `command_error` and gated at efficacy with zero retries -- two design-aesthetics gates
        # were held for a 429 that had already passed (2026-11-23).
        return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)
    # NULL and 'unknown': ONE retry, not zero. FOUND BY THE ROUND-32 REVIEW (S1): with zero, the
    # FIRST unclassified failure gates, and a NULL class has no `[breaker] class_checks` key, so
    # `check_id` is None and `enter_probing` refuses it -- the gate cannot auto-re-arm and only the
    # Chair's release clears it. MEASURED 2026-11-20: 615 of 758 failed runs on this estate (81.1%)
    # frozen by a single hiccup the classifier could not name. RE-MEASURED 2026-11-24: 19 of 912
    # (2.1%) -- the classifier now names 97.9% of failures, so the population this guards is small
    # and the 81.1% is history, not a live property. Dated because a review round read the
    # undated figure as current and reported the 81.1% as an open defect. The absence of a class is the classifier's
    # SILENCE, not evidence of a broken automation, so it gets the benefit of the doubt. Not three
    # either: a pattern of unclassified failures is still a pattern, and two in a row stops.
    if cls is None or cls == "unknown":
        return "agent", 1
    # Any OTHER class: a real, named cause the disposition above did not claim. It keeps the
    # class's own budget rather than a guess.
    return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)



class Breaker:
    """The gate table, read and written through one object.

    Every method is a single transaction or a single statement, because this is consulted on the
    claim path: a breaker that takes a second lock is a breaker that stops the heartbeat.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        # A body lane thinks; a script lane runs. A probe in a body lane gets a window
        # sized for thinking, or a slow body can never clear its own gate -- which is
        # exactly what six design-aesthetics releases measured on 2026-11-25.
        self.body_window_s = getattr(vocab, "BODY_PROBE_WINDOW_S", 1800)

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
             now() if gated else (row["gated_at"] if row else None), bound, note))
        return state

    def revert_stale_probes(self, older_than_s: int = 900) -> int:
        """Return probes older than their lane's window to `gated`. Returns the count reverted.

        `probe_at` was written when a gate was released and cleared when it resolved, and nothing
        read it. This is the read: a probe opened fifteen minutes ago with no run behind it is not in
        flight, and a reader must not be told it is.

        THE WINDOW IS THE LANE'S, NOT ONE NUMBER. Measured live 2026-11-25: six design-aesthetics
        gates were released and ALL SIX reverted at exactly 900s. One probe had started a `full`-lane
        body run that was still running, 0-byte log, sixteen minutes in -- a body that thinks for
        longer than fifteen minutes can never clear its own gate, so the release was correct and the
        outcome was still nothing. The one gate that DID clear that day was a SCRIPT lane, which ran
        in seconds. A script that has not reported in fifteen minutes is wedged; a body that has not
        reported in fifteen minutes is thinking. One constant cannot tell those apart.

        `older_than_s` stays the DEFAULT (the script window) so existing callers and tests are
        unchanged; a row whose work is a body lane gets `body_window_s` instead.

        Called from the heartbeat beside `sweep_orphans`, which does the same job for a gate whose
        subject went away.
        """
        # THE CUTOFF IS COMPUTED IN PYTHON, NOT BY SQLITE. `probe_at` is written by `now()` as
        # `YYYY-MM-DDTHH:MM:SS.ffffffZ`; SQLite's `datetime('now', ?)` emits
        # `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- 'T' (0x54) against ' ' (0x20) --
        # so whenever both fall on the same UTC date the comparison asks `'T' < ' '`, which is
        # always False. A same-day probe never reverted: it stayed `probing`, which means
        # un-excluded, until the next UTC day -- 24 hours, not the fifteen minutes this method
        # promises. Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced
        # it here.
        moment = _utcnow()
        rows = self.conn.execute(
            "SELECT subject_key, stage, probe_at FROM automation_gates "
            "WHERE state='probing' AND probe_at IS NOT NULL").fetchall()
        stale = []
        for subject, stage, probe_at in rows:
            window = self.body_window_s if self._probe_lane(subject, stage) == "body" \
                else older_than_s
            # THROUGH `db.ago`, THE ONE COPY OF THE STORAGE-FORMAT CUTOFF. This line used to build the
            # string itself, which is the same helper inline -- and the reason `ago` now exists is that
            # six sites each rebuilt it while nothing told a QUERY author that a stored column compared
            # against `datetime('now', ...)` matches every row. The bug is not the arithmetic; it is
            # that the arithmetic lived in prose instead of in one importable place.
            cut = db_ago(int(window))
            if probe_at >= cut:
                continue
            # A BODY THAT IS WRITING IS ALIVE. Measured live 2026-11-25: three body probes
            # ran the full 1800s and were reverted as inconclusive while their logs held
            # 8KB, 129KB and 94KB. A longer leash is not the answer -- a body that has
            # written NOTHING in the whole window is indistinguishable from a hang, and one
            # that has written is not. So the log size decides, not the clock alone.
            if self._probe_is_silent(subject, stage):
                stale.append((subject, stage))
        if not stale:
            return 0
        # A NOTE THAT NAMES THE REAL CAUSE. The row used to keep its original failure class
        # (`failed: command_error released by chair`), so an operator read "it failed again"
        # when the truth was "the probe never reported". `record_probe_failure` is a different
        # event with a different meaning and must not be used here.
        for subject, stage in stale:
            self.conn.execute(
                "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=?, "
                "note=coalesce(note,'')||' | probe inconclusive: no result within the lane window' "
                "WHERE subject_key=? AND stage=?", (now(), subject, stage))
        return len(stale)

    def _probe_lane(self, subject: str, stage: str) -> str:
        """`body` when the gated work runs in a body lane, else `script`.

        A `schedule:`/`template:` subject has no work of its own to read a lane from, so it
        answers `script` and keeps the short window: those gates are about a FIRING, and a
        firing that does not happen in fifteen minutes is not coming.
        """
        wid = subject.split(":", 1)[1] if ":" in subject else ""
        if not wid:
            return "script"
        try:
            row = self.conn.execute(
                "SELECT t.lane FROM tasks t WHERE t.id=? OR t.parent_id=? LIMIT 1",
                (wid, wid)).fetchone()
        except sqlite3.OperationalError:
            return "script"          # a fixture without `tasks` keeps the old behaviour
        lane = (row[0] if row else None) or "script"
        return "script" if lane == "script" else "body"

    def _probe_is_silent(self, subject: str, stage: str,
                         probe_at: str | None = None) -> bool:
        """True when the probe's run has written NOTHING. A body that writes is alive.

        A missing log, an unreadable path, or a zero-byte file all count as silent: the
        question is whether the run has produced evidence, and none of those is evidence.
        A `schedule:`/`template:` subject has no run of its own, so it answers True and
        keeps the old behaviour.
        """
        wid = subject.split(":", 1)[1] if ":" in subject else ""
        if not wid:
            return True
        # ONLY A RUN THE PROBE PRODUCED COUNTS. The first version took the newest run for the
        # subject, whatever its date -- and on the live estate that read a run started THREE
        # HOURS BEFORE the release, with a 205-byte log, as "the body is writing". A run that
        # predates the probe is the FAILURE the gate recorded, not the probe. Measured
        # 2026-11-26: 27 probes sat 17 hours old and nothing reverted, because every one of
        # them had such a run.
        try:
            if probe_at is None:
                row_at = self.conn.execute(
                    "SELECT probe_at FROM automation_gates WHERE subject_key=? AND stage=?",
                    (subject, stage)).fetchone()
                probe_at = row_at[0] if row_at else None
            since = probe_at
            row = self.conn.execute(
                "SELECT r.log_path FROM runs r JOIN tasks t ON t.id = r.task_id "
                "WHERE (t.id=? OR t.parent_id=?) AND r.log_path IS NOT NULL "
                "AND r.started_at >= ? ORDER BY r.started_at DESC LIMIT 1",
                (wid, wid, since or "0")).fetchone()
        except sqlite3.OperationalError:
            return True          # a fixture without `runs` keeps the old behaviour
        if not row or not row[0]:
            return True
        try:
            return os.path.getsize(row[0]) == 0
        except OSError:
            return True

    def sweep_orphans(self) -> int:
        """Drop gates whose subject has no work left to gate. Returns the count dropped.

        THE RETURN IS THE WHOLE COUNT, NOT ONE ARM'S. Three DELETE loops run here -- `work:`,
        `schedule:` and `adopted:` -- and only the first was accumulated, so the method
        under-reported every schedule and adopted gate it dropped. Measured 2026-11-23: three
        orphan gates inserted (one per population) produced `sweep_orphans() == 1` while three
        rows were deleted. A count that describes one arm of a three-arm operation reads as the
        whole, which is the same reader-vs-writer shape as a probe that cannot reach its subject.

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
        #
        # THE COLUMN IS PART OF THE IDENTITY, NOT A DETAIL. An `adopted:` key is built from
        # `adopted_automations.UNIT`, because the unit is what survives the kernel re-adopting it --
        # `lifecycle.subject_key_for` says so explicitly and the row id is called "the kernel's
        # bookkeeping" there. Matching that key against `adopted_automations.ID` therefore asked
        # "does a row whose ID equals this unit exist?", which is false for every real row: measured
        # on the live estate, 37 of 37 adopted rows have `id != unit` (id `auto_01M7EVX…`, unit
        # `loo-events-notify.timer`). The sweep would have deleted the gate on EVERY adopted
        # automation on its first heartbeat -- the mechanism R2 exists to provide, removed by the
        # sweep meant to clean it up. Found by the round-40 review, which named it Instance 12 and
        # pointed out that round 38 introduced it.
        for key, table, col, prefix, n in (
                ("schedule", "schedules", "id", "schedule:", 10),
                ("adopted", "adopted_automations", "unit", "adopted:", 9)):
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
            gone.extend(r[0] for r in rows)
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
            (now(), subject, stage))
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
        # ONE STAMP PER RELEASE, NOT PER CALL. The note used to append unconditionally, so
        # three releases of the same gate read 'released by chair released by chair released
        # by chair' -- measured live 2026-11-25, the note became unreadable exactly when it
        # mattered. The stamp is replaced, and the original failure class in front of it is kept.
        note = row["note"] or ""
        head = note.split(" | released by ")[0]
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=?, note=? "
            "WHERE subject_key=? AND stage=?",
            (now(), f"{head} | released by {by}", subject, stage))
        return True

    def record_probe_failure(self, subject: str, stage: str) -> None:
        """A failed probe re-locks WITHOUT refunding the retries already spent.

        Handing the budget back is how a flapping automation gets three more chances every time it
        flaps. The streak is deliberately untouched.
        """
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE subject_key=? AND stage=?", (now(), subject, stage))

    # ── orphan gates: the unreleasable legacy population ─────────────────────────
    #
    # A gate recorded before `check_id` binding existed has `check_id IS NULL`, and
    # `enter_probing` refuses to open a gate that names no check -- correctly, because a gate that
    # opens on nothing is the old clock-ladder's failure in new clothing. So those gates could only
    # be opened by the Chair's `release()`, one subject at a time, forever: measured as 63
    # unreleasable gates on the live estate. Two deterministic paths clear them -- BIND a check by
    # subject kind so the normal probe path can release them, and RELEASE the whole legacy backlog
    # in bulk for the gates that predate binding and name no check at all.

    # The check whose passing re-arms a gate, by the KIND of subject it is about. A schedule gate
    # is about a schedule that stopped firing; an adopted gate is about a unit that is failing.
    ORPHAN_CHECK_BY_KIND = {"schedule": "schedule.stalled", "adopted": "unit.failed"}

    def bind_orphan_checks(self) -> int:
        """Bind a deterministic check to every open gate whose `check_id` is empty. Returns the count.

        Only kinds with a known re-arm check are bound (see `ORPHAN_CHECK_BY_KIND`); the rest are
        left for the bulk release, because inventing a check name for them would make `check_id`
        decorative -- the exact failure the column exists to prevent.
        """
        n = 0
        for row in self.gated_subjects():
            if (row.get("check_id") or "").strip():
                continue
            kind = row["subject_key"].split(":", 1)[0] if ":" in row["subject_key"] else ""
            check = self.ORPHAN_CHECK_BY_KIND.get(kind)
            if not check:
                continue
            self.conn.execute(
                "UPDATE automation_gates SET check_id=? "
                "WHERE subject_key=? AND stage=? AND (check_id IS NULL OR check_id='')",
                (check, row["subject_key"], row["stage"]))
            n += 1
        return n

    def release_orphans(self, *, by: str = "chair") -> list[str]:
        """Release EVERY open gate that names no check (the unreleasable legacy backlog) to one probe.

        Returns the subject keys released. Deterministic and idempotent: a gate with no `check_id`
        cannot be re-armed by a probe passing, so this is the clean-up path for gates recorded
        before binding existed -- the alternative was releasing them one `lifecycle release` at a
        time. A gate that DOES name a check is left alone: it has a repair, and the probe path owns
        it.
        """
        rows = self.conn.execute(
            "SELECT subject_key FROM automation_gates WHERE state IN ('gated','probing') "
            "AND (check_id IS NULL OR check_id='') ORDER BY subject_key").fetchall()
        for (subject,) in rows:
            self.conn.execute(
                "UPDATE automation_gates SET state='probing', probe_at=?, note=? "
                "WHERE subject_key=? AND (check_id IS NULL OR check_id='')",
                (now(), f"{by} bulk-released an orphan gate (no bound check)", subject))
        return [r[0] for r in rows]

    # ── bounded auto-probing: the unbound gate's way back ────────────────────────
    #
    # A gate with `check_id IS NULL` cannot re-arm on a verified repair, because no check was ever
    # bound to it -- and `enter_probing` refuses to open a gate that names no repair, which is
    # correct. What was missing is the OTHER honest exit: the probe IS the test. A subject whose
    # fault was transient (a route timeout, a crashed dispatch, a schedule that was paused) is
    # healthy again without anyone having written a check for it, and the only way to learn that
    # is to let one run through and watch. Measured live 2026-12-08: 129 gated rows with a NULL
    # `check_id` holding claimable work, every one waiting on a per-subject Chair release.
    #
    # So an unbound gate gets a BUDGET of automatic probes, not a clock-ladder: at most
    # `max_probes` releases, each only after `after_s` seconds in `gated` (measured from
    # `gated_at`, which a failed probe refreshes -- the cooldown restarts rather than refunding).
    # A successful probe clears the row through `record_success`; a failed one re-locks through
    # `record_probe_failure`; a probe that never runs reverts through `revert_stale_probes`. When
    # the budget is spent the gate stays gated and `doctor breaker.unreleasable` keeps naming it:
    # a subject that failed every probe is broken, not unlucky, and that is a Chair decision.

    def auto_probe_unbound(self, *, after_s: int = 900, max_probes: int = 3,
                           batch: int = 10) -> list[str]:
        """Release up to `batch` unbound gated rows to one probe each. Returns the subject keys.

        "Unbound" is `check_id IS NULL OR ''` -- the rows `enter_probing` can never open, because
        nothing was ever named as their repair. A bound gate is untouched: its check is the
        statement of what must be repaired, and probing it without that check passing would be
        the clock-ladder again.

        `gated_at` is the cooldown's clock, and it is refreshed by `record_probe_failure` and by
        `revert_stale_probes`, so a probe that failed or never ran waits the full `after_s` again
        before the next automatic try. `auto_probes` is the budget: incremented here, at the
        moment the probe is granted, so a probe that dies before it runs still spent one --
        otherwise a wedged subject would re-arm every cooldown forever.
        """
        if max_probes <= 0 or batch <= 0:
            return []
        cutoff = db_ago(int(after_s))
        rows = self.conn.execute(
            "SELECT subject_key, stage, auto_probes FROM automation_gates "
            "WHERE state='gated' AND (check_id IS NULL OR check_id='') "
            "AND auto_probes < ? AND gated_at IS NOT NULL AND gated_at <= ? "
            "ORDER BY gated_at LIMIT ?",
            (int(max_probes), cutoff, int(batch))).fetchall()
        out = []
        for r in rows:
            n = int(r["auto_probes"] or 0) + 1
            self.conn.execute(
                "UPDATE automation_gates SET state='probing', probe_at=?, auto_probes=?, "
                "note=coalesce(note,'')||? WHERE subject_key=? AND stage=?",
                (now(), n, f" | auto-probe {n} of {int(max_probes)} (no bound check)",
                 r["subject_key"], r["stage"]))
            out.append(r["subject_key"])
        return out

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
    if row is None:
        return []
    req = row["requested_by"] or ""
    keys: list[str] = []
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            keys.append(f"template:{template}")
    keys.append(f"work:{row['work_id']}")
    # EVERY STAGE THE READER MATCHES, NOT ONLY THIS TASK'S. `gated_task_ids` excludes a ready task
    # when a gate matches its subject at ANY stage, and a gate can sit at a BOUNDARY (`dispatch`,
    # `contract_rubric`, `verification_efficacy`) that is not a task stage at all. Emitting only
    # `t.stage` left two holes the round-40 review named: a probe opened at `execute` was missed by
    # a `plan` task's failure, which then opened a second `retrying` streak beside it; and a
    # boundary-stage gate could not be cleared by a success, so a healthy automation stayed blocked
    # until `revert_stale_probes` re-locked it.
    #
    # `plan` is deliberately included: a plan that fails while execute is being probed is evidence
    # the probe failed. It is NOT included in the success path, where a plan completing says nothing
    # about whether execute worked.
    # EVERY TASK STAGE OF THE WORK, not only this task's. A probe opened at `execute` must be found
    # by a `plan` task that fails while it is in flight -- round 40's Instance 13, where asking only
    # `t.stage` let the failure open a second `retrying` streak beside the live probe.
    stages = [r[0] for r in conn.execute(
        "SELECT stage FROM tasks WHERE parent_id=? AND stage IS NOT NULL AND status='ready'",
        (row["work_id"],))]
    if row["stage"] and row["stage"] not in stages:
        stages.append(row["stage"])
    out: list[tuple[str, str]] = [(k, st) for k in keys for st in stages]
    # A SCHEDULE IS A SUBJECT IN ITS OWN RIGHT, AND NOTHING HERE COULD REACH IT. Round 86 measured
    # it: the dispatch reaper records a crash under `schedule:<sid>` -- correctly, a wake that
    # dispatches into a crash is that SCHEDULE's failure -- and this function built only `template:`
    # and `work:` keys, because a task does not know which schedule woke it. So a schedule's gate
    # could be OPENED but never CLEARED: it dispatched runs that SUCCEEDED at 01:45 and 02:01 and
    # still sat `gated` at 02:05, its streak intact, because every success cleared `work:<task>`
    # and none of them cleared `schedule:<sid>`. The gate's only exit was the Chair's `release()`,
    # which makes a false positive permanent.
    #
    # The link is the run: `dispatches.run_id` names it, and the dispatch row names the schedule.
    # Measured live 2026-11-23: 10 dispatches spawned 11-21 15:46 were reaped 11-23 02:05 as
    # crashes, gating 5 schedules whose runs had succeeded in between.
    # DEFENSIVE ABOUT THE TABLE, because this helper is called from tests and tools that build a
    # minimal schema: twenty breaker tests failed with "no such table: dispatches" the moment the
    # join was unconditional. A subject-key helper that raises on a schema without dispatch rows is
    # a helper that cannot be used outside the full kernel.
    _sids: list[str] = []
    try:
        _has = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name IN ('dispatches','runs')"
        ).fetchall()
        if len(_has) == 2:
            _sids = [r[0] for r in conn.execute(
                "SELECT DISTINCT d.schedule_id FROM dispatches d JOIN runs r ON r.id = d.run_id "
                "WHERE r.task_id=? AND d.schedule_id IS NOT NULL", (task_id,))]
    except sqlite3.Error:
        _sids = []
    out.extend((f"schedule:{sid}", st) for sid in _sids for st in stages)
    # The boundaries are where a gate can SIT, so a probe must be looked for there -- but a failure
    # must not be RECORDED at all of them. An execution failure says nothing about the rubric, and
    # gating `contract_rubric` because `execute` failed would stop work for a reason nobody wrote.
    out.extend((k, bnd) for k in keys for bnd in vocab.BREAKER_BOUNDARIES)
    return out


def _stage_of(conn: sqlite3.Connection, task_id: str) -> str | None:
    row = conn.execute("SELECT stage FROM tasks WHERE id=?", (task_id,)).fetchone()
    return row["stage"] if row else None


def record_run_outcome(conn: sqlite3.Connection, task_id: str, status: str,
                       failure_class: str | None, check: str | None = None,
                       _subject_override: str | None = None,
                       _stage_override: str | None = None) -> str | None:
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
    # A CALLER THAT NAMES THE SUBJECT DIRECTLY -- a dispatch's own `schedule_id` -- is more
    # authoritative than the reconstruction: the row says which schedule fired, and a schedule
    # asks "am I gated?" through `schedule:<id>`. Used when the caller holds the fact.
    subjects = ([(_subject_override, _stage_of(conn, task_id) or "execute")]
                if _subject_override else subject_keys_for(conn, task_id))
    if not subjects:
        return None
    # The task's OWN stage, read fresh rather than taken from `subjects[0]`: that list is ordered by
    # the ready-task query, so its first stage is whichever stage the work happens to list first --
    # using it would clear a `plan` gate because `execute` succeeded.
    own = conn.execute("SELECT stage FROM tasks WHERE id=?", (task_id,)).fetchone()
    # The caller's stage wins when it holds one. `task_id` may not be a task at all -- the
    # `_subject_override` arm passes a SCHEDULE id, and a schedule's gate is at the schedule's own
    # stage (research, verify), not at the hardcoded `execute` the dispatch reaper used to write.
    # Writing at one stage and clearing at another is a gate that never meets its own repair.
    stage = _stage_override or (own["stage"] if own else subjects[0][1])
    key = subjects[0][0]
    b = Breaker(conn)
    if status == "succeeded":
        # A SUCCESS CLEARS THIS TASK'S OWN STAGE, NOT EVERY STAGE AND NOT A BOUNDARY. A plan
        # completing says nothing about whether execute worked, and a task succeeding does not prove
        # a rubric or verification verdict. Clearing broadly here would let one easy stage unlock a
        # gate a hard one is still failing.
        # `stage` is THIS task's own stage -- not `subjects[0][1]`, which is whichever ready stage
        # the query returned first. Clearing at the wrong stage left the gate standing.
        for k in {k for k, _st in subjects}:
            b.record_success(k, stage)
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
    # A FAILURE COUNTS AT EVERY KEY BUT ONLY AT THIS TASK'S OWN STAGE. Recording it at a boundary
    # too would gate `contract_rubric` because `execute` failed, which stops work for a reason nobody
    # wrote; the boundaries are in `subjects` so a PROBE can be found there, not so a failure can be
    # filed there.
    out = None
    own = [(k, st) for k, st in subjects if st == stage] or [(key, stage)]
    for k, st in own:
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
    #
    # THREE SUBJECT SPACES, BECAUSE THE WRITER USES THREE. Round 87 taught the reaper to record a
    # crash under `schedule:<sid>` -- correctly: a wake that dispatches into a crash is that
    # SCHEDULE's failure. But this reader matched only `template:` and `work:`, so a schedule-keyed
    # gate stopped the schedule from FIRING (`schedule_gated` reads it) while leaving the work it
    # had already created CLAIMABLE. Measured live 2026-11-23: `schedule:…PGZBC7DBACW28PV` was
    # `gated` at stage `verify`, the ready `verify` task of the work that schedule ran was NOT in
    # this list, and the class-blind ladder was the only thing stopping it -- 11 failures, 1,682
    # refusals, every one of them telling an operator to wait for a stop the breaker had already
    # made. That is the round-33/40 reader-vs-writer family once more: the writer writes a subject
    # this reader cannot reach.
    # DEFENSIVE ABOUT THE OTHER TABLES, because this helper is also used by tests and tools that
    # build a minimal schema: the schedule arm needs `dispatches` and `runs`, and a fixture holding
    # only `tasks` would raise "no such table" instead of answering the question it asked. The
    # template/work arms are the original contract and must keep working without them.
    _have_sched = conn.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' "
        "AND name IN ('dispatches','runs','automation_gates')").fetchone()[0] == 3
    sql = (
        "SELECT t.id FROM tasks t "
        "JOIN tasks w ON w.id = t.parent_id "
        "WHERE t.status='ready' AND ("
        "  EXISTS ("
        "    SELECT 1 FROM automation_gates g "
        "    WHERE g.state='gated' AND g.subject_key IN ("
        "      (CASE WHEN w.requested_by LIKE 'recurring:%' "
        "      THEN 'template:' || substr(w.requested_by, 11) "
        "      ELSE 'work:' || w.id END), 'work:' || w.id))"
        + ("  OR EXISTS ("
           "    SELECT 1 FROM automation_gates g "
           # A schedule gate follows the stage that schedule actually dispatched, not every
           # ready stage beneath the same root. The wider join let one wake's efficacy gate
           # hold later approve/plan stages that the schedule never ran (F-02).
           "    JOIN (SELECT DISTINCT d.schedule_id AS sid FROM dispatches d "
           "          JOIN runs r ON r.id = d.run_id "
           "          WHERE r.task_id = t.id AND d.schedule_id IS NOT NULL) s "
           "      ON g.subject_key = 'schedule:' || s.sid AND g.stage = t.stage "
           "    WHERE g.state='gated')" if _have_sched else "")
        + ")"
    )
    return [r[0] for r in conn.execute(sql)]

--- lines 310-341 ---
    def max_employee_grade(self, task_class: str | None = None) -> int:
        """The highest grade any active or probation employee can sign. -1 when nobody can sign.

        ONE DEFINITION, shared: `Work.propose` warns against this ceiling at mint time (G1(b) and
        `doctor`'s `approvals.unreachable` reports the same number, so the finding an operator reads
        and the warning a proposal emits cannot describe different worlds. Written as one constant
        on `Work` because `Work` owns this connection and holds no reference to `Org`; the SQL is
        `Org.authority_of(approver, task_class)` maxed, which prefers the per-class row and
        falls back to `*`.

        -1 rather than 0: a grade of 0 is signable by someone holding G0, and an empty roster holds
        nothing. 0 would make every proposal look signable by nobody in particular -- the quiet form
        of the exact bug this method exists to end.
        """
        # `approver_ref` is `emp:<employee_id>`, so the join is `substr(approver, 5)`, not a
        # `REPLACE`: stripping `'emp_'` leaves a leading colon and matches nobody, which reads as an
        # empty roster -- every proposal then "exceeds" a ceiling of -1 and the warning is noise.
        # Measured: that first version made all 6 guard tests wrong in the same direction at once.
        # AND `task_class` IS PASSED THROUGH, because the ceiling and the routing rule must read one
        # population. `Org.max_employee_grade` had the same hole: it read the `*` row only while
        # `authority_of` reads the per-class row first, so the CEO holding G3 `*` and G2
        # `improvement` was reported as a ceiling of 3 while 96 ready G3 approvals at that class sat
        # named to them, unsignable. Both twins take the class now; the SQL picks the per-class row
        # when one exists for that approver and falls back to `*` otherwise, exactly as
        # `authority_of` does.
        rows = self.conn.execute(
            "SELECT max(a.max_grade) FROM authority a JOIN employees e ON e.id = "
            "substr(a.approver, 5) WHERE a.approver LIKE 'emp:%' "
            "AND a.task_class = COALESCE("
            "  (SELECT a2.task_class FROM authority a2 WHERE a2.approver = a.approver "
            "   AND a2.task_class = ? LIMIT 1), '*') "
            "AND e.status IN ('active','probation')", (task_class or "*",)).fetchone()
--- lines 520-572 ---
    def claim(self, who: Claimant, stages: tuple[str, ...] | list[str] | None = None, driver: str | None = None,
              task_id: str | None = None, token_hash: str | None = None,
              exclude_depts: list[str] | None = None, max_running: int | None = None,
              exclude_tasks: list[str] | None = None, kernel: bool = False) -> tuple[dict, dict] | None:
        """Atomically claim the next ready stage this employee may do. A stale execute stage (its plan's
        written paths changed since approval) is cancelled and a fresh plan stage queued instead.
        `max_running`: refuse if the employee already has that many runs in flight (checked atomically).
        A script-lane execute stage is the kernel's alone (`kernel=True`): no agent ever runs a script."""
        stages = [s for s in (stages or who.stages) if s in who.stages]
        if not stages:
            return None
        while True:
            with write_txn(self.conn):
                if max_running is not None and who.id and self.conn.execute(
                        "SELECT count(*) FROM runs WHERE employee_id=? AND status='running'",
                        (who.id,)).fetchone()[0] >= max_running:
                    return None
                q = f"SELECT t.* FROM tasks t WHERE t.status='ready' AND t.stage IN ({','.join('?' * len(stages))})"
                # A stage whose WORK is closed is not work. The claim query never asked whether
                # the parent was still live, and the kernel's two incident-closure paths close a
                # work with `_set` -- which writes the work's status and touches no stage -- so a
                # closed incident left its `research` stage `ready` and claimable. Measured on the
                # live instance (2026-11-13): 746 claimable stages belonged to works that were
                # `done`, `failed` or `cancelled`, and the FIRST row this query returned (priority
                # 1, oldest first) was a stage on an incident closed eight days earlier. An agent
                # that woke spent a whole body session on work that was already over. The work's
                # own comment says it: "a stage left ready there is still claimable".
                # A retro is the one stage that CANNOT land, and exists to say so. `_finish`
                # preserves it on a `done` or `failed` work on purpose (below), so the review of a
                # failure survives the failure -- and then this guard, added by `cd8092e`, declared
                # `failed` dead and the orphan reaper cancelled the stage. Measured live
                # (2026-11-14): 8 failed works carried a retro child, every one cancelled, and zero
                # retro runs existed on any failed parent. The one stage that exists to learn from a
                # failure was the one stage that could never run. `cancelled` is still dead: that is
                # the Chair stopping the work, not a result to review.
                q += (" AND (EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id AND "
                      "w.status NOT IN ('done','failed','cancelled')) OR (t.stage='retro' AND "
                      "EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id AND "
                      "w.status<>'cancelled')))")
                q += " AND t.lane='script' AND t.stage='execute'" if kernel else \
                    " AND NOT (t.lane='script' AND t.stage='execute')"
                q += " AND NOT (t.stage='verify' AND coalesce(t.blocked_reason,'') IN (?,?))"
                args: list = list(stages) + [HELD, CHECKING]
                if who.id:
                    # The pool branch: work nobody is assigned to, that this employee may pick up.
                    # The task-class gate lives here and nowhere else: it narrows what an employee
                    # *chooses*, never what the Chair *directs*. A work assigned to this employee
                    # stays theirs — otherwise the gate would strand it, since no one else may
                    # claim assigned work.
                    pool = ("t.assignee IS NULL AND (t.dept_id=? OR (t.dept_id IS NULL AND ?) OR "
                            "(t.stage='verify' AND ?))")
                    if who.task_classes:
                        # the employee's record narrows them: they may pick up a stage whose work

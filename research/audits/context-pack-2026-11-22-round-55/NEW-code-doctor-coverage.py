# EXTRACT: holon/integrity/doctor.py :: _lifecycle_coverage (round 51, unreviewed)
def _lifecycle_coverage(k, add) -> None:
    """Every automation this instance runs has a lifecycle row -- and every row's ref resolves.

    MEASURED LIVE 2026-11-22: 125 lifecycle rows, all `testing`, and

        62 operation rows  keyed by SCHEDULE ids, of which 0 exist as tasks
        58 recurring tasks with no lifecycle row at all
         0 adopted automation undeclared

    So all 62 `operation` rows are individually valid -- a real schedule id, a real state, a real
    timestamp -- and not one of them governs anything. A recurring task asks for its state and gets
    `None`, which reads as "not governed", which is the pre-re-architecture behaviour. The
    re-architecture was applied and nothing noticed, because **nothing counted**.

    Every other check in this file validates an item; none could see a missing one, and this one went
    missing in bulk. That is the same blind spot the ledger guards were written for in round 50.

    A WARNING, not an error: the estate was in this state before this check existed and nothing broke.
    But objective 4 -- the lifecycle applied to all operations, wake schedules and adopted units -- is
    not currently true of the LIVE instance, only of the code, and the Chair should read that before
    enabling the flags in section 5o of the design record. An error would be read as a crash rather
    than as a migration that has not run.

    The message names the command, because the fix is mechanical once the gap is seen:
    `holon lifecycle testing <ref> --kind <kind>` declares when the row is absent and moves it to
    testing when it is not -- there is no separate `declare` verb, and naming one that does not
    exist sends the operator to --help for nothing.
    """
    conn = getattr(k, "wconn", None)
    if conn is None:
        return
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "automation_lifecycle" not in tables:
            return
        undeclared = 0
        # An OPERATION's ref is the recurring TASK's id -- `subject_key_for` resolves it to the
        # template through it. A row keyed by a schedule id names nothing, and a schedule id looks
        # exactly as much like an id as a task id does.
        undeclared += conn.execute(
            "SELECT count(*) FROM tasks t WHERE t.recurring=1 AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='operation' AND l.ref=t.id)").fetchone()[0]
        if "adopted_automations" in tables:
            undeclared += conn.execute(
                "SELECT count(*) FROM adopted_automations a WHERE NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='adopted' AND l.ref=a.id)").fetchone()[0]
        if "schedules" in tables:
            undeclared += conn.execute(
                "SELECT count(*) FROM schedules s WHERE s.kind='wake' AND NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='wake' AND l.ref=s.id)").fetchone()[0]
        orphaned = 0
        orphaned += conn.execute(
            "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='operation' "
            "AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id=l.ref)").fetchone()[0]
        if "schedules" in tables:
            orphaned += conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='wake' "
                "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)").fetchone()[0]
        if "adopted_automations" in tables:
            orphaned += conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='adopted' "
                "AND NOT EXISTS (SELECT 1 FROM adopted_automations a WHERE a.id=l.ref)"
                ).fetchone()[0]
    except Exception:
        return          # a read that cannot run is not this check's finding
    if undeclared or orphaned:
        add("warning", "lifecycle.coverage",
            f"{undeclared} automation{'s' if undeclared != 1 else ''} the kernel runs "
            f"ha{'ve' if undeclared != 1 else 's'} no lifecycle row"
            + (f", and {orphaned} row{'s' if orphaned != 1 else ''} name a subject that no longer "
               f"exists" if orphaned else "")
            + " -- the lifecycle governs code, not this instance. Declare them "
              "(`holon lifecycle testing <ref> --kind <kind>`) before enabling the flags "
              "in the design record")


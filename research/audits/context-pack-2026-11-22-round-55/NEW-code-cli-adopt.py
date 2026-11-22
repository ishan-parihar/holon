# EXTRACT: holon/cli.py :: lifecycle adopt (round 54, unreviewed)
@command("lifecycle adopt", "chair",
         "declare every automation the kernel runs that has no lifecycle row, and report the rows "
         "whose subject no longer exists. Dry-run unless --apply: declaring starts an automation at "
         "proposed, and a proposed automation does not fire",
         arg("--apply", action="store_true",
             help="actually declare (default reports only). Each declared automation lands at "
                  "proposed and will NOT fire until it is moved to testing"),
         arg("--then-testing", action="store_true",
             help="with --apply, move each newly declared automation straight to testing so nothing "
                  "stops firing. This is the only form that changes no behaviour"),
         arg("--prune-orphans", action="store_true",
             help="with --apply, delete lifecycle rows whose ref no longer resolves"))
def cmd_lifecycle_adopt(args, k):
    """R1/R4: the lifecycle governs what the kernel RUNS, and nothing counted.

    Round 51 measured the live estate: 58 recurring tasks with no lifecycle row, and 62 `operation`
    rows keyed by SCHEDULE ids where task ids belong -- each individually valid, none governing
    anything. `holon doctor` reports it as `lifecycle.coverage`; this is the repair.

    Dry-run by default because the naive form STOPS every declared automation: `declare()` starts at
    `proposed`, and a proposed automation does not fire. `--then-testing` is the form that makes R4
    true without an outage, and the help says so.
    """
    lc = _lifecycle(k)
    pending: list[tuple[str, str]] = []
    for r in k.wconn.execute(
            "SELECT t.id FROM tasks t WHERE t.recurring=1 AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='operation' AND l.ref=t.id) ORDER BY t.id"):
        pending.append(("operation", r[0]))
    for r in k.wconn.execute(
            "SELECT a.id FROM adopted_automations a WHERE NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='adopted' AND l.ref=a.id) ORDER BY a.id"):
        pending.append(("adopted", r[0]))
    for r in k.wconn.execute(
            "SELECT s.id FROM schedules s WHERE s.kind='wake' AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='wake' AND l.ref=s.id) ORDER BY s.id"):
        pending.append(("wake", r[0]))
    orphans = []
    for kind, table in (("operation", "tasks"), ("wake", "schedules"),
                        ("adopted", "adopted_automations")):
        for r in k.wconn.execute(
                f"SELECT l.ref FROM automation_lifecycle l WHERE l.kind=? AND NOT EXISTS ("
                f"  SELECT 1 FROM {table} t WHERE t.id=l.ref)", (kind,)):
            orphans.append((kind, r[0]))
    if not args.apply:
        _out(args, {"pending": [{"kind": kd, "ref": rf} for kd, rf in pending],
                    "orphans": [{"kind": kd, "ref": rf} for kd, rf in orphans],
                    "would_stop": len(pending) if not args.then_testing else 0},
             "\n".join(
                 [f"{len(pending)} automation(s) have no lifecycle row:"]
                 + [f"  {kd} {rf}" for kd, rf in pending]
                 + ([""] if pending else [])
                 + [f"{len(orphans)} lifecycle row(s) name a subject that no longer exists:"]
                 + [f"  {kd} {rf}" for kd, rf in orphans]
                 + ["", "Nothing was changed. --apply declares them; add --then-testing so they do "
                      "not stop firing; --prune-orphans removes the rows above."]))
        return
    declared = []
    for kd, rf in pending:
        try:
            state = lc.declare(kd, rf, actor=vocab.CHAIR,
                               note="adopted by lifecycle adopt (round 51 coverage repair)")
            if args.then_testing and state == "proposed":
                state = lc.set_state(kd, rf, "testing", actor=vocab.CHAIR)
            declared.append({"kind": kd, "ref": rf, "state": state})
        except Exception as e:
            declared.append({"kind": kd, "ref": rf, "error": str(e)})
    pruned = 0
    if args.prune_orphans:
        for kd, rf in orphans:
            k.wconn.execute("DELETE FROM automation_lifecycle WHERE kind=? AND ref=?", (kd, rf))
            pruned += 1
    _out(args, {"declared": declared, "pruned": pruned},
         f"declared {len(declared)} ({sum(1 for d in declared if d.get('state') == 'testing')} at "
         f"testing), pruned {pruned} orphan(s)"
         + ("" if args.then_testing else
            " -- they are at PROPOSED and will not fire until moved to testing"))



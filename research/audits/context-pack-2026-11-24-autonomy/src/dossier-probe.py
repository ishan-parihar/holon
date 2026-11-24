def probe_from_own_runs(k, subject: str, *, times: int = 2) -> dict | None:
    """The automation's OWN successful runs as the twice-run probe, when there is no command to run.

    WHY THIS EXISTS. Objective 2 asks for a dossier whose load-bearing parts are measured, not
    declared, and a twice-run regression probe. `regression_probe` supplies one by RUNNING a command
    twice -- which needs a command, and the heartbeat's sweep has none: re-running an operation's own
    command automatically could have side effects (a digest that sends, a posting that publishes), so
    the sweep is right to attach a dossier that says `{"ran": false, "reason": "no probe command was
    supplied"}`.

    But the flip gate refuses a dossier that was never proved, and `holon lifecycle dossier --probe`
    is the only producer of `probed=1` -- so with no automatic producer, EVERY automation stays in
    `testing` forever. Measured live 2026-11-23: 125 automations, 125 dossiers, **0 probed, 0 in
    production.** The gate was right and the estate was stuck, because nothing connected the two.

    The evidence was already there. A twice-run probe asks one question -- does this automation still
    work, and does it work the SAME way twice? -- and an automation that has run its own real work
    twice and succeeded has answered it with something stronger than a synthetic double-run: the real
    input, the real side effects, the real verdict. So when no command is supplied, read the runs.

    It is still MEASURED, not declared: the count comes from `runs`, the ids are recorded, and a
    failure or a timeout in the history is reported rather than hidden. `source` names which kind of
    probe this is, so a reader never mistakes an observed history for a commanded one.
    """
    pop = _population(subject)
    if pop is None:
        # An adopted unit: no kernel runs to read, and the reason names it. The message lives here
        # rather than at the call site so a reader cannot report a bare false for a unit it never
        # looked at.
        return {"ran": False, "reason": _NO_RUNS_NOTE}
    join, where, arg = pop
    conn = k.wconn
    rows = list(conn.execute(
        f"SELECT r.id AS id, r.started_at AS started_at, r.status AS status "
        f"{join} "
        f"WHERE {where} AND r.status = 'succeeded' ORDER BY r.started_at DESC LIMIT ?", (*arg, times)))
    if len(rows) < times:
        # "0 SUCCESSES" IS TWO DIFFERENT FINDINGS AND THIS USED TO COLLAPSE THEM. The query above
        # filters to `status = 'succeeded'`, so an automation that has NEVER RUN and one that has run
        # ten times and failed every one both arrived here with `len(rows) == 0` and both were told
        # "only 0 successful run(s) in its own history". The repairs are opposite: the first needs
        # its schedule looked at, the second needs its failures read. `measured_writes` states this
        # rule in its own docstring -- "it has never run" and "it ran and wrote nothing" are
        # different findings with different repairs, and a single zero collapses them -- and the
        # function next to it broke it.
        #
        # MEASURED LIVE 2026-11-24: 33 wakes have never run at all, and **7 have run and still have
        # fewer than two successes**. The seven are the interesting ones: something is failing them
        # repeatedly, and the dossier said only that they had not succeeded.
        total = conn.execute(
            f"SELECT count(*) {join} WHERE {where}", (*arg,)).fetchone()[0]
        if not total:
            return {"ran": False, "seen": 0, "succeeded": len(rows),
                    "reason": ("it has never run: no run at all is reachable for this automation, "
                               f"so a twice-run probe needs {times} and there is nothing to read")}
        return {"ran": False, "seen": total, "succeeded": len(rows),
                "reason": (f"it has run {total} time(s) but only {len(rows)} succeeded, and a "
                           f"twice-run probe needs {times}: this automation is FAILING, not "
                           f"unexercised -- read its failed runs rather than its schedule")}
    # THE TWO SUCCESSES MAY BE OLD AND THE AUTOMATION MAY HAVE REGRESSED SINCE. The query filters
    # `status='succeeded'` BEFORE the LIMIT, so an automation with two successes from January and a
    # failure an hour ago answered `ran: True, "succeeded twice"` -- reading identically to a healthy
    # one. The docstring above claims "a failure or a timeout in the history is reported rather than
    # hidden", and for any automation that has since failed that was false.
    #
    # MEASURED 2026-11-24 by a fresh-context reviewer of the autonomy pack, then reproduced
    # synthetically: two succeeded runs followed by a newer failed one returned "succeeded twice"
    # with no mention of the failure. The newest run is the one that answers "does it STILL work",
    # which is the question the flip gate asks, so it is read and reported.
    _newest = conn.execute(
        f"SELECT r.id AS id, r.status AS status, r.started_at AS started_at {join} "
        f"WHERE {where} ORDER BY r.started_at DESC LIMIT 1", (*arg,)).fetchone()
    _regressed = _newest is not None and _newest["status"] != "succeeded"
    return {
        "ran": True,
        "source": "own_runs",
        "times": len(rows),
        "runs": [{"run": r["id"], "at": r["started_at"]} for r in rows],
        # A Regressed subject is NOT proved: the twice-run evidence is real but stale, and a
        # boolean `probed=1` on it would tell the Chair a failing automation may be flipped.
        "verdict": ("regressed since: the newest run did not succeed" if _regressed
                    else "succeeded twice"),
        "regressed": _regressed,
        "newest": ({"run": _newest["id"], "at": _newest["started_at"],
                    "status": _newest["status"]} if _newest else None),
        "note": ("observed from the automation's own successful runs, not a commanded double-run: "
                 "the real input, the real side effects, and the kernel's own verdict on each"),
        # WHAT THIS DOES NOT ESTABLISH, stated rather than left to the reader. A commanded probe
        # compares two outputs and so speaks to DETERMINISM; an automation's own history says it
        # succeeded twice, on two different inputs, at two different times -- which is the question
        # the flip gate actually asks (does it still work?) and is not the same claim. A reader who
        # takes `probed=1` for "deterministic" would be over-reading it, so the limit travels with
        # the evidence.
        "limits": ("success on two real firings, not a determinism comparison: the two runs had "
                   "different inputs and no output equality was checked. Use "
                   "`holon lifecycle dossier <ref> --probe '<command>'` when a like-for-like "
                   "comparison matters"),
    }


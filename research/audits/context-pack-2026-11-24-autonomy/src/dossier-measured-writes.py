def measured_writes(k, subject: str) -> dict:
    """What this automation actually wrote, counted from `outputs`.

    `has_run` is separate from the count on purpose: "it has never run" and "it ran and wrote
    nothing" are different findings with different repairs, and a single zero collapses them.
    """
    pop = _population(subject)
    conn = k.wconn
    if pop is None:
        # An adopted unit: no runs, and the reason is stated rather than a zero being reported.
        return {"outputs": 0, "by_kind": {}, "has_run": False, "runs_seen": 0,
                "tokens": _token_summary(k, subject)}
    join, where, arg = pop
    # The outputs of the same population, counted through the same join. Two queries per reader
    # would let them drift apart the way the three copies of this join did.
    if where.startswith("d.schedule_id"):
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN runs r ON r.id = o.run_id JOIN dispatches d ON d.run_id = r.id "
            "WHERE d.schedule_id = ? GROUP BY o.kind", arg).fetchall()
    else:
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN runs r ON r.id = o.run_id " + join[len("FROM runs r "):]
            + "WHERE " + where + " GROUP BY o.kind", arg).fetchall()
    total_runs = conn.execute(
        "SELECT count(*) " + join + "WHERE " + where, arg).fetchone()[0]
    by_kind = {r["kind"]: r["n"] for r in rows}
    return {
        "outputs": sum(by_kind.values()),
        "by_kind": by_kind,
        "has_run": bool(total_runs),
        "runs_seen": total_runs,
        # The honest answer about cost: the kernel knows what a run cost only when the harness
        # reported a usage block, and on this estate that is 6 runs in 1,074.
        "tokens": _token_summary(k, subject),
    }



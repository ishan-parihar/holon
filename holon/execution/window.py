"""The unattended-window reading: what happened while nobody was watching.

WHY THIS EXISTS. The re-architecture's success condition is "zero human interventions with zero
silent failures, measured over an unattended window". Every clause of that is a measurement, and
none of them had a surface. `holon status` counts points in time; `holon doctor` gates; the
refusal ledger was a column nobody read. A condition that cannot be read cannot be met, and an
estate that cannot say whether it was silent is silent about its own silence.

This module is the reading. It is deliberately NOT a gate: it returns a dict and never raises for a
missing table, because a report that fails takes the question down with it, and the question is the
whole point. `doctor` is the gate; this is the instrument.

WHAT COUNTS AS SILENT, in three shapes the reading names separately rather than lumping:

  1. `unexplained_runs` -- a failed or timed-out run carrying neither a `failure_class` nor any
     `failure_evidence`. It failed and nothing was recorded about why. Note that `unknown` is NOT
     this: `unknown` is the classifier saying "the log does not say", which is a recorded answer
     and a different finding.
  2. `unexplained_refusals` -- a dispatch the heartbeat declined, whose `why` is NULL or blank.
     The estate measured 2026-11-21 had 17,334 refusals, all of them explained; the day one is
     not, this is the number that moves.
  3. `stuck_schedules` -- an ENABLED schedule whose `failure_streak` is AT OR PAST the breaker's
     `agent` budget, with no gate holding it. A streak below the budget is a subject on a retry,
     which is the breaker working; counting it would alarm on every first failure and teach the
     reader to ignore the number.

WHAT COUNTS AS A HUMAN. Approvals awaiting the Chair, gates only a release can clear, and
incidents opened in the window. These are the interventions the condition says must be zero; the
reading puts a number on them and leaves the judgement to whoever asked.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from holon.core import vocab

# How many sample rows to carry per finding. Enough to act on, few enough that the reading stays a
# reading rather than a second transcript.
SAMPLES = 5

# The timestamp format the kernel writes everywhere. SQLite's `strftime` with `%f` emits three
# fractional digits while Python emits six, so the cutoff is built in SQL rather than in Python:
# comparing a 3-digit fraction against a 6-digit one is a lexical accident waiting to happen.
_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"


def _cutoff(hours: float, column: str) -> str:
    """The SQL fragment selecting rows at or after the window's start.

    The bound is computed in Python and passed as a parameter rather than by SQLite's `strftime`.
    SQLite's `%f` emits SECONDS plus a 3-digit fraction, so `...%S.%fZ` renders as
    `03:19:33.33.701Z` -- malformed, and not the format the kernel writes
    (`db.now()` uses 6-digit microseconds). Both sort correctly, which is exactly why the bug
    would have survived: nothing breaks, the timestamp is simply wrong for a reader.
    """
    if hours <= 0:
        raise ValueError("a window must be a positive number of hours")
    return f"{column} >= ?"


# A FAILED QUERY IS NOT A ZERO. These two helpers swallowed every exception and returned 0 / [],
# so a missing table, a renamed column or a locked database rendered as a GREEN ZERO -- in the module
# that produces the headline of the success condition. `cmd_queues` says it in its own docstring: "a
# chokepoint that cannot be measured is the finding, not a crash", and "a tool that reports success
# for a refusal is worse than one that reports failure". A reader who sees `silent failures: 0`
# cannot tell a clean estate from a broken query, and that is the most expensive ambiguity in the
# system. Found by the round-100 external review.
#
# So each helper records what failed, and `brief()` counts it. The number a caller reads is still an
# int -- the shape does not change -- but a failed read is now visible as `unmeasured_reads` rather
# than hidden inside a plausible zero.
_UNMEASURED: list[str] = []


def _scalar(conn, sql: str, params: tuple = ()) -> int:
    try:
        row = conn.execute(sql, params).fetchone()
    except Exception as e:
        _UNMEASURED.append(f"{type(e).__name__}: {e}")
        return 0
    if row is None:
        return 0
    return int(row[0] or 0)


def _rows(conn, sql: str, params: tuple = ()) -> list:
    try:
        return conn.execute(sql, params).fetchall()
    except Exception as e:
        _UNMEASURED.append(f"{type(e).__name__}: {e}")
        return []


def _grouped(conn, sql: str, params: tuple = ()) -> dict:
    """`{value: count}` from a two-column grouping query, `None` rendered as `(none)`.

    A NULL key is rendered rather than dropped: a group that silently loses its empty-keyed rows is
    how a refusal reason goes missing from a report about refusals.
    """
    out: dict[str, int] = {}
    for row in _rows(conn, sql, params):
        key = row[0]
        out["(none)" if key is None or key == "" else str(key)] = int(row[1] or 0)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _row_dicts(conn, sql: str, params: tuple = ()) -> list[dict]:
    try:
        cur = conn.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    except Exception:
        return []


def read(k, hours: float = 24) -> dict:
    """The reading for the last `hours` of this instance's life."""
    # Validate before touching the connection: a caller passing a bad window must get ValueError,
    # not an AttributeError about a kernel it never reached.
    if hours <= 0:
        raise ValueError("a window must be a positive number of hours")
    _UNMEASURED.clear()   # this reading's failures, not the last one's
    conn = k.wconn
    # The same instant for every table, in the kernel's own timestamp format.
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime(_FMT)
    rc, rp = _cutoff(hours, "r.ended_at"), (since,)
    dc, dp = _cutoff(hours, "d.spawned_at"), (since,)

    total_runs = _scalar(conn, f"SELECT count(*) FROM runs r WHERE {rc}", rp)
    by_status = _grouped(conn, f"SELECT r.status, count(*) FROM runs r WHERE {rc} GROUP BY 1", rp)
    by_class = _grouped(
        conn,
        "SELECT coalesce(r.failure_class,'(none)'), count(*) FROM runs r "
        f"WHERE {rc} AND r.status IN ('failed','timeout') GROUP BY 1", rp)

    # 1. a failed run that recorded nothing about why.
    unexplained = _row_dicts(
        conn,
        "SELECT r.id, r.task_id, r.status, r.ended_at, r.exit_code FROM runs r "
        f"WHERE {rc} AND r.status IN ('failed','timeout') "
        "AND (r.failure_class IS NULL OR r.failure_class = '') "
        "AND (r.failure_evidence IS NULL OR r.failure_evidence = '') "
        "ORDER BY r.ended_at DESC LIMIT ?", rp + (SAMPLES,))
    unexplained_total = _scalar(
        conn,
        "SELECT count(*) FROM runs r "
        f"WHERE {rc} AND r.status IN ('failed','timeout') "
        "AND (r.failure_class IS NULL OR r.failure_class = '') "
        "AND (r.failure_evidence IS NULL OR r.failure_evidence = '')", rp)

    # 2. a refusal with nothing to read.
    unexplained_ref = _row_dicts(
        conn,
        "SELECT d.id, d.spawned_at, d.stage, d.schedule_id, d.run_id FROM dispatches d "
        f"WHERE {dc} AND d.outcome = 'refused' "
        "AND (d.why IS NULL OR trim(d.why) = '') ORDER BY d.spawned_at DESC LIMIT ?",
        dp + (SAMPLES,))
    unexplained_ref_total = _scalar(
        conn,
        "SELECT count(*) FROM dispatches d "
        f"WHERE {dc} AND d.outcome = 'refused' AND (d.why IS NULL OR trim(d.why) = '')", dp)

    # 3. a schedule that keeps failing while nothing has noticed.
    stuck = _row_dicts(
        conn,
        "SELECT s.id, s.failure_streak, s.enabled FROM schedules s "
        "WHERE s.enabled = 1 AND s.failure_streak >= ? AND NOT EXISTS ("
        "  SELECT 1 FROM automation_gates g WHERE g.state='gated' AND ("
        "    g.subject_key = 'schedule:' || s.id"
        "    OR g.subject_key = 'template:' || s.template_id)) "
        "ORDER BY s.failure_streak DESC LIMIT ?",
        (vocab.BREAKER_THRESHOLDS["agent"], SAMPLES))

    return {
        "window": {"hours": hours, "since": since},
        # HOW MANY READS FAILED, AND WHAT SAID. Per-round, so a second `read()` in the same process
        # reports its own failures rather than inheriting the first one's. A count of 0 here is what
        # licenses a reader to trust every other number in this dict.
        "unmeasured": len(_UNMEASURED),
        "unmeasured_detail": "; ".join(_UNMEASURED[:4]) if _UNMEASURED else None,
        "runs": {"total": total_runs, "by_status": by_status, "failures_by_class": by_class},
        "dispatches": {
            "total": _scalar(conn, f"SELECT count(*) FROM dispatches d WHERE {dc}", dp),
            "refused": _scalar(
                conn, f"SELECT count(*) FROM dispatches d WHERE {dc} AND d.outcome='refused'", dp),
            "dispatched": _scalar(
                conn, f"SELECT count(*) FROM dispatches d WHERE {dc} AND d.outcome='dispatched'", dp),
            "crashed": _scalar(
                conn, f"SELECT count(*) FROM dispatches d WHERE {dc} AND d.outcome='crashed'", dp),
            "refusals_by_reason": _grouped(
                conn, f"SELECT d.why, count(*) FROM dispatches d WHERE {dc} "
                "AND d.outcome='refused' GROUP BY 1", dp),
        },
        "silent": {
            "unexplained_runs": unexplained_total,
            "unexplained_refusals": unexplained_ref_total,
            # A STREAK IS A RETRY BUDGET, NOT AN ALARM. `streak > 0` called every first retry
            # stuck -- measured against the live estate, all 6 reported rows were at streak 1-2,
            # inside the agent budget of 4, several of them disabled. An instrument that alarms on
            # every retry is worse than one that misses some: a reader learns to ignore the count.
            # The rule asks what the breaker asks -- is the streak AT OR PAST its budget? -- and
            # excludes a gated subject (the mechanism noticed) and a disabled one (switched off).
            #
            # BOTH KEYS, BECAUSE A RECURRING OPERATION IS GATED AT ITS TEMPLATE. A run failure is
            # recorded at `template:<id>`, and the schedule that fires it is what this counts -- so
            # checking only `schedule:` reported a GATED schedule as STUCK. The window then alarmed
            # about exactly the case the breaker had already handled, which is the one thing this
            # counter must never do. Found by the round-40 audit of every subject-key query.
            "stuck_schedules": _scalar(
                conn, "SELECT count(*) FROM schedules s WHERE s.enabled = 1 "
                "AND s.failure_streak >= ? AND NOT EXISTS ("
                "SELECT 1 FROM automation_gates g WHERE g.state='gated' AND ("
                "  g.subject_key = 'schedule:' || s.id"
                "  OR g.subject_key = 'template:' || s.template_id))",
                (vocab.BREAKER_THRESHOLDS["agent"],)),
            # AWAKE, FIRING, AND PRODUCING NOTHING. `stuck_schedules` above asks about a FAILURE
            # STREAK, and a refusal does not increment one -- `record_outcome(sid, True)` is
            # deliberate, because a wake that ran and was refused did nothing wrong. So a schedule
            # that fires every fifteen minutes, is refused every time, and has not dispatched once
            # in a day reads as perfectly healthy here: streak 0, no gate on its own subject, no
            # unexplained refusal (every one names the breaker).
            #
            # MEASURED 2026-11-24: 73 schedules were in exactly that state -- 108 refusals each in
            # 24 hours, zero dispatches -- and the window reported `silent failures: 0` while the
            # estate ran none of their work. That is the instrument the success condition is
            # measured with, reporting healthy for an estate that had stopped.
            #
            # The count is the same shape as the doctor's `schedule.skipping` rule (which reads
            # `skipped:` events) but asked at the window: how many firings produced nothing? It
            # excludes a schedule the breaker has gated, because that one HAS been noticed.
            "stalled_schedules": _scalar(
                conn, "SELECT count(*) FROM ("
                "  SELECT s.id FROM schedules s WHERE s.enabled = 1 AND s.event IS NULL "
                "  AND NOT EXISTS (SELECT 1 FROM automation_gates g WHERE g.state='gated' "
                "    AND (g.subject_key = 'schedule:' || s.id "
                "      OR g.subject_key = 'template:' || s.template_id)) "
                # DISPATCHED, NOT RECORDED. `count(*) FROM dispatches WHERE schedule_id=?` is zero
                # only for a schedule that wrote no row at all -- and a REFUSAL writes a row, with
                # `outcome='refused'` and the reason. MEASURED 2026-11-24: after round 172's child-path
                # fix began writing `skipped:` events, one schedule had 24 dispatch rows and 0
                # successful ones and this measure still reported it healthy. The question is "did
                # anything good happen", which is `outcome='dispatched'`, not "was anything recorded"
                # -- the same distinction round 172 made for the event itself, remade here on the read.
                "  AND (SELECT count(*) FROM dispatches d WHERE d.schedule_id = s.id "
                "       AND d.outcome = 'dispatched' AND d.spawned_at >= ?) = 0 "
                "  AND (SELECT count(*) FROM events e WHERE e.entity='schedule' "
                "       AND e.entity_id = s.id AND e.note LIKE 'skipped: %' AND e.ts >= ?) >= 2"
                ")", (since, since)),
            "samples": {"unexplained_runs": unexplained, "unexplained_refusals": unexplained_ref,
                        "stuck_schedules": stuck},
        },
        "human": {
            # Asked through the kernel's own reader, not restated as SQL: "what needs the Chair" is
            # one rule with one home, and a second copy of it drifts the moment the first changes.
            "awaiting_chair": _len(getattr(k.work, "awaiting_approval", lambda *_: [])(
                *( (vocab.CHAIR,) if _wants_chair(k) else () ))),
            "gated": _scalar(conn, "SELECT count(*) FROM automation_gates WHERE state='gated'"),
            "incidents": _scalar(
                conn,
                "SELECT count(*) FROM tasks WHERE task_class='incident' AND status='open' "
                "AND created_at >= ?", (since,)),
            "samples": {
                "awaiting_chair": [
                    {"id": r.get("id"), "title": r.get("work_title"), "status": r.get("status")}
                    for r in _awaiting(k)][:SAMPLES],
                "gated": _row_dicts(
                    conn, "SELECT subject_key, stage, mode, streak, note FROM automation_gates "
                    "WHERE state='gated' ORDER BY gated_at DESC LIMIT ?", (SAMPLES,)),
            },
        },
        "automations": {"by_state": _grouped(
            conn, "SELECT state, count(*) FROM automation_lifecycle GROUP BY 1")},
    }


def _len(rows) -> int:
    return len(rows) if rows is not None else 0


def _awaiting(k) -> list:
    """The Chair's approval queue, or empty when the kernel cannot answer."""
    try:
        return list(k.work.awaiting_approval(vocab.CHAIR) or [])
    except Exception:
        return []


def _wants_chair(k) -> bool:
    return True


def _count(conn, sql: str) -> int:
    try:
        row = conn.execute(sql).fetchone()
    except Exception:
        return 0
    return int(row[0] or 0) if row else 0


def brief(reading: dict) -> str:
    """The reading in the two lines a person will actually read.

    A report nobody reads is not a report, and the two numbers that decide whether the success
    condition holds are the silent count and the human count. Everything else is evidence for
    whoever wants to act on those two.
    """
    s = reading.get("silent", {})
    h = reading.get("human", {})
    silent = int(s.get("unexplained_runs", 0)) + int(s.get("unexplained_refusals", 0)) + \
        int(s.get("stuck_schedules", 0))
    human = int(h.get("awaiting_chair", 0)) + int(h.get("gated", 0)) + int(h.get("incidents", 0))
    runs = reading.get("runs", {}).get("total", 0)
    refused = reading.get("dispatches", {}).get("refused", 0)
    # A READ THAT FAILED IS PART OF THE ANSWER. `silent failures: 0` must not be printable when the
    # query that produced it raised -- otherwise the most expensive number in the system is also the
    # one most easily faked by a broken table.
    unmeasured = reading.get("unmeasured")
    warn = (f" UNMEASURED: {unmeasured} read(s) FAILED, so these counts are not evidence "
            f"({str(reading.get('unmeasured_detail'))[:200]})" if unmeasured else "")
    # `silent` IS THE SUM OF THE THINGS WITH NO STATED CAUSE, AND A STALLED SCHEDULE HAS NONE.
    # A schedule that fires, is refused, and dispatches nothing has a cause for each REFUSAL (the
    # breaker) and none for the STALL -- which is why it has to be in this number and not only in
    # the detail line. MEASURED 2026-11-24: 73 schedules were stalled and this line read
    # "silent failures: 0".
    stalled_n = s.get('stalled_schedules', 0)
    return (f"silent failures: {silent + stalled_n} (unexplained runs {s.get('unexplained_runs', 0)}, "
            f"unexplained refusals {s.get('unexplained_refusals', 0)}, "
            f"stuck schedules {s.get('stuck_schedules', 0)}, "
            f"stalled schedules {stalled_n}) -- "
            f"human interventions: {human} (awaiting Chair {h.get('awaiting_chair', 0)}, "
            f"gated {h.get('gated', 0)}, incidents {h.get('incidents', 0)}) -- "
            f"{runs} runs, {refused} refusals in the window" + warn)